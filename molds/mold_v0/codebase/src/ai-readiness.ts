/**
 * AI readiness (mold_v0-356): does every AI feature this app has on have a model provider that answers NOW, and can its
 * runs get a sandbox? Read by the factory after every deploy and before a launch (GET /api/cron/ai-readiness with the
 * cron secret on Vercel, the worker token from inside a server's container; .claude/scripts/lib/ai_check.py), so an app
 * whose Ask AI would only ever say "AI summary unavailable" (a key answering 429, a Cloudflare key without its Account
 * ID, no Freestyle key for the cloud runs) is caught before a person finds it.
 *
 * WHAT IS CHECKED
 *   providers  each model provider the shell calls (src/ask-model.ts, the inference gateway): Anthropic (its own key, or
 *              Claude on Vertex AI with the vault's service-account key), Cloudflare Workers AI (key and Account ID),
 *              OpenAI (the orchestrator's model), Vertex AI (the service-account key, its project and region). Whether a
 *              key is in the Key vault, whether what it needs beside the key is set, then one tiny live call made exactly
 *              as askModel makes it (src/ask-model.ts probeModel: a few tokens, metered in gateway_model_usage like any
 *              call) or, for Vertex AI, Google's token exchange (no model call). A provider without a key is not called.
 *   sandbox    where runs get their sandbox (src/run-sandboxes.ts runSandboxMode: Freestyle, boat.dev, this server's
 *              Docker, off): resolved as a run's launch resolves it (key in the vault, the API's HTTPS address), then the
 *              provider's own read of how much room its plan has (Freestyle lists one VM, boat.dev reads its limits):
 *              nothing is created.
 *   features   Ask AI (the docs and list answers: any one of Cloudflare, Anthropic, or OpenAI when it is the
 *              orchestrator's), the workspace agent (agent_harness: its provider through the gateway, and a sandbox), the
 *              packs' cloud runs (every model provider their run kinds name, and a sandbox), the acceptance judge
 *              (nested_runs: no model, a sandbox of its own). Each one on says works / does not, and why.
 *
 * OUTCOMES, in plain words: ok, missing_key, missing_account_id, missing_setting, bad_key (401/403), rate_limited (429:
 *   rate-limited or out of credit), no_credit (402, or the provider's own words say credit or quota), model_not_found
 *   (404), provider_error (another HTTP answer), timeout, unreachable, off, not_called (a key is there but nothing on in
 *   this app uses the provider, so no tokens are spent on it), error.
 *
 * NEVER A SECRET: the report names providers, outcomes, HTTP statuses, timings, model ids and counts. No key, hint,
 * account id or provider error text is in it (that text is only matched against). Results are kept 5 minutes; a
 * refresh (?refresh=1) is taken at most once a minute; concurrent callers share one round of probes.
 */
import { ModelHttpError, probeModel } from "./ask-model.js";
import { cloudflareAccountId, NO_ACCOUNT_ID } from "./cloudflare-account.js";
import { ENV } from "./env-names.js";
import { featureSetting } from "./feature-flags.js";
import { orchestratorBrain } from "./gateway.js";
import * as kv from "./keyvault.js";
import { freshSettings, settingText } from "./settings.js";
import { asPlatform } from "./tenant-scope.js";
import { providerName } from "./vault-providers.js";
import { vertexAccessToken, vertexConfig, type VertexConfig } from "./vertex.js";

export type Outcome = "ok" | "missing_key" | "missing_account_id" | "missing_setting" | "bad_key" | "rate_limited" | "no_credit"
  | "model_not_found" | "provider_error" | "timeout" | "unreachable" | "off" | "not_called" | "error";
export type ModelProvider = "anthropic" | "cloudflare" | "openai" | "vertex";
export const MODEL_PROVIDERS: readonly ModelProvider[] = ["anthropic", "cloudflare", "openai", "vertex"];

export interface ProviderCheck {
  slug: ModelProvider; name: string;
  /** A key the provider would use is in the Key vault (turned on, provider on). */
  key: boolean;
  /** "direct" (its own key) or "vertex" (Claude on Vertex AI). */
  route: "direct" | "vertex";
  /** What the provider needs beside its key: each named, set or not (never its value). */
  extras: { name: string; set: boolean }[];
  /** "messages" / "chat" (a tiny model call), "token" (Google's token exchange), "none" (not called). */
  probe: "messages" | "chat" | "token" | "none";
  outcome: Outcome; status: number | null; ms: number | null; model: string | null;
  said: string;
}
export interface SandboxCheck {
  mode: string; provider: string | null; name: string; key: boolean | null;
  outcome: Outcome; status: number | null; ms: number | null; room: number | null; said: string;
}
export interface FeatureCheck {
  id: "ask_ai" | "workspace_agent" | "runs" | "judge"; label: string; on: boolean;
  /** Model providers it can use: `any` one answering is enough (Ask AI's fallbacks), `all` must answer (run kinds). */
  models: { rule: "any" | "all"; providers: ModelProvider[] };
  sandbox: boolean;
  ok: boolean; via: string | null; said: string;
}
export interface AiReadiness {
  ok: boolean; checked_at: string; next_check_at: string; cached: boolean; throttled?: boolean;
  providers: ProviderCheck[]; sandbox: SandboxCheck | null; features: FeatureCheck[];
}

const PROBE_MS = () => Math.max(1000, Number(ENV.APP_AI_READINESS_TIMEOUT_MS ?? 20_000));
const FRESH_MS = 5 * 60_000, REFRESH_MIN_MS = 60_000;

/** The plain words for an outcome, about one provider (`name`). */
export function outcomeWords(o: Outcome, name: string, status: number | null = null, ms: number | null = null): string {
  const secs = Math.round(PROBE_MS() / 1000);
  switch (o) {
    case "ok": return `${name} answered${ms != null ? ` (${ms} ms)` : ""}`;
    case "missing_key": return `${name} has no key in Admin › Key vault`;
    case "missing_account_id": return `${name}'s key is there but its Account ID is not (Admin › Key vault, next to the Cloudflare key)`;
    case "missing_setting": return `${name} is missing a setting it needs beside its key`;
    case "bad_key": return `${name} refused the key (${status ?? "401"}): it is wrong, revoked or expired`;
    case "rate_limited": return `${name} answered 429: rate-limited or out of credit`;
    case "no_credit": return `${name} says the account is out of credit or quota${status ? ` (${status})` : ""}`;
    case "model_not_found": return `${name} does not know the model asked for (404)`;
    case "provider_error": return `${name} answered with an error (${status ?? "?"})`;
    case "timeout": return `${name} did not answer within ${secs} second${secs === 1 ? "" : "s"}`;
    case "unreachable": return `${name} could not be reached`;
    case "off": return `${name} is turned off`;
    case "not_called": return `${name} has a key; nothing on in this app uses it, so it was not called`;
    default: return `${name} could not be checked`;
  }
}

const CREDIT = /credit|billing|quota|insufficient|payment|balance/i;
/** What a failed call means, from its error (status and the provider's words, never shown). */
export function classify(e: unknown): { outcome: Outcome; status: number | null } {
  const err = e as Error & { status?: number; code?: string; name?: string };
  const msg = String(err?.message ?? e);
  if (e instanceof ModelHttpError) {
    const s = e.status;
    if (s === 401 || s === 403) return { outcome: "bad_key", status: s };
    if (s === 402) return { outcome: "no_credit", status: s };
    if (s === 429) return { outcome: CREDIT.test(e.detail) ? "no_credit" : "rate_limited", status: s };
    if (s === 404) return { outcome: "model_not_found", status: s };
    if (s === 400 && CREDIT.test(e.detail)) return { outcome: "no_credit", status: s };
    return { outcome: "provider_error", status: s };
  }
  // Freestyle's and boat.dev's own errors carry a status of theirs (0: the network).
  const st = typeof err?.status === "number" && err.status > 0 && !/token exchange/i.test(msg) ? err.status : Number(msg.match(/\b(?:answered|failed|status|HTTP)\D{0,4}([1-5]\d\d)\b/i)?.[1] ?? 0) || null;
  if (msg.includes(NO_ACCOUNT_ID)) return { outcome: "missing_account_id", status: null };
  if (/no .*key in the vault|No Vertex service-account key|not in the vault|no enabled|no .*credential/i.test(msg)) return { outcome: "missing_key", status: null };
  if (/project_id/i.test(msg)) return { outcome: "missing_setting", status: null };
  if (/service-account JSON key|missing client_email or private_key/i.test(msg)) return { outcome: "bad_key", status: null };
  if (err?.name === "TimeoutError" || err?.name === "AbortError" || /timed? ?out|aborted/i.test(msg)) return { outcome: "timeout", status: null };
  if (/token exchange failed \((4\d\d)\)/i.test(msg)) return { outcome: "bad_key", status: Number(msg.match(/\((4\d\d)\)/)![1]) };
  if (st === 401 || st === 403) return { outcome: "bad_key", status: st };
  if (st === 402) return { outcome: "no_credit", status: st };
  if (st === 429) return { outcome: CREDIT.test(msg) ? "no_credit" : "rate_limited", status: st };
  if (st) return { outcome: "provider_error", status: st };
  if (/fetch failed|ECONNREFUSED|ENOTFOUND|EAI_AGAIN|ECONNRESET|NETWORK|socket/i.test(msg)) return { outcome: "unreachable", status: null };
  return { outcome: "error", status: null };
}

/** A promise that gives up after the probe's time (the call's own timeout is the same; this covers a hung lookup). */
const withTimeout = <T>(p: Promise<T>, ms = PROBE_MS() + 2000) => Promise.race([p,
  new Promise<never>((_, reject) => setTimeout(() => reject(Object.assign(new Error("timed out"), { name: "TimeoutError" })), ms).unref?.())]);

interface Cred { provider: string; label: string; enabled: boolean }
interface VaultView { providers: Map<string, kv.ProviderRow>; creds: Cred[] }
const on = (v: VaultView, slug: string, label?: string, notLabel?: string) =>
  v.creds.some((c) => c.provider === slug && c.enabled && (label === undefined || c.label === label) && (notLabel === undefined || c.label !== notLabel));

/** How Claude would be reached: its own key, else Vertex AI (the gateway's and askModel's rule), and whether a key is there. */
function anthropicRoute(v: VaultView): { route: "direct" | "vertex"; key: boolean; enabled: boolean } {
  const p = v.providers.get("anthropic");
  if (!p) return { route: "direct", key: false, enabled: false };
  const viaVertex = (cfg?: VertexConfig) => (cfg?.credential_provider && cfg.credential_provider !== "vertex" ? on(v, cfg.credential_provider, kv.VERTEX_LABEL) : on(v, "anthropic", kv.VERTEX_LABEL) || on(v, "vertex"));
  if (p.enabled && p.backend === "vertex") return { route: "vertex", key: viaVertex(p.backend_config as VertexConfig), enabled: true };
  if (p.enabled && p.upstream_url && on(v, "anthropic", undefined, kv.VERTEX_LABEL)) return { route: "direct", key: true, enabled: true };
  if (viaVertex()) return { route: "vertex", key: true, enabled: p.enabled };
  return { route: "direct", key: false, enabled: p.enabled };
}

async function check(slug: ModelProvider, v: VaultView, wanted: boolean): Promise<ProviderCheck> {
  const name = providerName(slug);
  const p = v.providers.get(slug);
  const base = { slug, name, extras: [] as { name: string; set: boolean }[], status: null as number | null, ms: null as number | null, model: null as string | null };
  const done = (c: Omit<ProviderCheck, "said">): ProviderCheck => ({ ...c, said: outcomeWords(c.outcome, name, c.status, c.ms) });
  const call = async (probe: ProviderCheck["probe"], key: boolean, route: ProviderCheck["route"], extras: ProviderCheck["extras"], fn: () => Promise<{ model: string | null }>) => {
    const t0 = Date.now();
    try {
      const r = await withTimeout(fn());
      return done({ ...base, key, route, extras, probe, outcome: "ok", ms: Date.now() - t0, model: r.model });
    } catch (e) {
      return done({ ...base, key, route, extras, probe, ...classify(e), ms: Date.now() - t0 });
    }
  };
  if (slug === "anthropic") {
    const r = anthropicRoute(v);
    const extras = r.route === "vertex" ? await vertexExtras(v, p?.backend === "vertex" ? (p.backend_config as VertexConfig) : undefined) : [];
    if (!r.key) return done({ ...base, key: false, route: r.route, extras, probe: "none", outcome: p && !p.enabled ? "off" : "missing_key" });
    if (extras.some((x) => !x.set)) return done({ ...base, key: true, route: r.route, extras, probe: "none", outcome: "missing_setting" });
    if (!wanted) return done({ ...base, key: true, route: r.route, extras, probe: "none", outcome: "not_called" });
    return call("messages", true, r.route, extras, () => probeModel("anthropic", { timeoutMs: PROBE_MS() }));
  }
  if (slug === "cloudflare") {
    // askModel reads the Cloudflare key whether or not the provider row is on for the gateway (src/ask-model.ts).
    const key = on(v, "cloudflare");
    const account = Boolean(await cloudflareAccountId().catch(() => null));
    const extras = [{ name: "Account ID", set: account }];
    if (!key) return done({ ...base, key: false, route: "direct", extras, probe: "none", outcome: "missing_key" });
    if (!account) return done({ ...base, key: true, route: "direct", extras, probe: "none", outcome: "missing_account_id" });
    if (!wanted) return done({ ...base, key: true, route: "direct", extras, probe: "none", outcome: "not_called" });
    return call("chat", true, "direct", extras, () => probeModel("cloudflare", { timeoutMs: PROBE_MS() }));
  }
  if (slug === "openai") {
    const key = Boolean(p?.enabled) && on(v, "openai", undefined, kv.VERTEX_LABEL);
    if (!key) return done({ ...base, key: false, route: "direct", extras: [], probe: "none", outcome: p && !p.enabled && on(v, "openai") ? "off" : "missing_key" });
    // Called only when something on uses it (Ask AI's fallback when the orchestrator's model is OpenAI): a key no
    // feature reads is reported, not spent on.
    if (!wanted) return done({ ...base, key: true, route: "direct", extras: [], probe: "none", outcome: "not_called" });
    return call("chat", true, "direct", [], () => probeModel("openai", { timeoutMs: PROBE_MS() }));
  }
  // vertex: the service-account key, its project and the region; Google's token exchange proves the key.
  const extras = await vertexExtras(v, undefined);
  const key = on(v, "vertex") || on(v, "anthropic", kv.VERTEX_LABEL);
  if (!key) return done({ ...base, key: false, route: "vertex", extras, probe: "none", outcome: "missing_key" });
  if (extras.some((x) => !x.set)) return done({ ...base, key: true, route: "vertex", extras, probe: "none", outcome: "missing_setting" });
  return call("token", true, "vertex", extras, async () => {
    const cred = await kv.useVertexCredential("anthropic");
    await vertexAccessToken(cred.id, cred.secret);
    return { model: null };
  });
}

/** Vertex AI's project (backend_config, else the service-account key's) and region (backend_config, else the setting). */
async function vertexExtras(v: VaultView, cfg: VertexConfig | undefined): Promise<{ name: string; set: boolean }[]> {
  if (!(on(v, "vertex") || on(v, "anthropic", kv.VERTEX_LABEL) || cfg?.credential_provider)) return [{ name: "Vertex project", set: false }, { name: "Vertex region", set: Boolean(cfg?.region || settingText("VERTEX_REGION")) }];
  let project = Boolean(cfg?.project_id);
  if (!project) {
    // The key's own project_id: read from the key in memory, only whether it is there is kept.
    const cred = await kv.useVertexCredential("anthropic", cfg?.credential_provider).catch(() => null);
    project = Boolean(cred && vertexConfig(cfg, cred.secret, "").project_id);
  }
  return [{ name: "Vertex project", set: project }, { name: "Vertex region", set: Boolean(cfg?.region || settingText("VERTEX_REGION")) }];
}

/** Where runs get their sandbox, resolved as a launch resolves it, then the provider's read of its room. Nothing is created. */
async function checkSandbox(): Promise<SandboxCheck> {
  const rs = await import("./run-sandboxes.js");
  const mode = rs.RUN_SANDBOXES.mode();
  const t0 = Date.now();
  const keyOf = async (slug: string) => (await asPlatform(() => kv.listCredentials()) as unknown as Cred[]).some((c) => c.provider === slug && c.enabled);
  const named = (p: string | null) => (p && rs.SANDBOX_PROVIDER_NAME[p]) || "The runs' sandbox provider";
  const key = mode === "freestyle" ? await keyOf("freestyle") : mode === "boat" ? await keyOf("boat") : null;
  const done = (c: Omit<SandboxCheck, "said">, said?: string): SandboxCheck => ({ ...c, said: said ?? outcomeWords(c.outcome, c.name, c.status, c.ms) });
  if (mode === "off") return done({ mode, provider: null, name: "Run sandboxes", key: null, outcome: "off", status: null, ms: null, room: null }, "Run sandboxes are turned off on this deployment (APP_RUN_SANDBOX=off)");
  let r: Awaited<ReturnType<typeof rs.resolveRunProvider>>;
  try { r = await withTimeout(rs.resolveRunProvider()); }
  catch (e) { const c = classify(e); return done({ mode, provider: null, name: named(mode), key, ...c, ms: Date.now() - t0, room: null }); }
  if (!r.provider) {
    const missing = /key is not in the vault|no sandbox provider is configured/i.test(r.why);
    const name = named(mode);
    return done({ mode, provider: mode === "auto" ? null : mode, name, key, outcome: missing ? "missing_key" : "error", status: null, ms: Date.now() - t0, room: null },
      missing ? (mode === "auto" ? "No sandbox provider is set up for runs (no boat.dev key, and no Docker here)" : outcomeWords("missing_key", name)) : `${name}: ${r.why.slice(0, 200)}`);
  }
  const p = r.provider, name = named(p.name);
  try {
    const room = await withTimeout(p.free());
    const ms = Date.now() - t0;
    return done({ mode, provider: p.name, name, key: p.name === "freestyle" || p.name === "boat" ? true : null, outcome: "ok", status: null, ms, room },
      `${name} answered (${ms} ms${room != null ? `; room for ${room} more sandbox${room === 1 ? "" : "es"}` : ""})`);
  } catch (e) {
    return done({ mode, provider: p.name, name, key: p.name === "freestyle" || p.name === "boat" ? true : null, ...classify(e), ms: Date.now() - t0, room: null });
  }
}

/** The AI features this build has on, and what each needs. */
async function features(): Promise<Omit<FeatureCheck, "ok" | "via" | "said">[]> {
  const brain = orchestratorBrain();
  const agentOn = featureSetting("agent_harness");
  const { jobKinds } = await import("./runs.js");
  const kinds = jobKinds();
  const runModels = [...new Set(kinds.flatMap((k) => k.providers ?? []).filter((s): s is ModelProvider => (MODEL_PROVIDERS as readonly string[]).includes(s)))].sort();
  const agentProvider = agentOn ? (await import("./agent-harness-config.js")).currentPolicy().provider : "anthropic";
  const asModel = (s: string): ModelProvider[] => ((MODEL_PROVIDERS as readonly string[]).includes(s) ? [s as ModelProvider] : []);
  return [
    { id: "ask_ai", label: "Ask AI (answers from the docs and lists)", on: true,
      models: { rule: "any", providers: ["cloudflare", "anthropic", ...(brain.provider === "openai" ? ["openai" as const] : [])] }, sandbox: false },
    { id: "workspace_agent", label: "The workspace agent", on: agentOn, models: { rule: "all", providers: asModel(agentProvider) }, sandbox: true },
    { id: "runs", label: `Cloud runs (${kinds.length} run kind${kinds.length === 1 ? "" : "s"})`, on: kinds.length > 0, models: { rule: "all", providers: runModels }, sandbox: true },
    { id: "judge", label: "The acceptance judge (programs)", on: agentOn && featureSetting("nested_runs"), models: { rule: "all", providers: [] }, sandbox: true },
  ];
}

/** Judge each feature on from the providers' and the sandbox's results. */
export function judge(fs: Omit<FeatureCheck, "ok" | "via" | "said">[], providers: ProviderCheck[], sandbox: SandboxCheck | null): FeatureCheck[] {
  const by = new Map(providers.map((p) => [p.slug, p]));
  return fs.map((f) => {
    if (!f.on) return { ...f, ok: true, via: null, said: `${f.label}: off in this app` };
    const ps = f.models.providers.map((s) => by.get(s)).filter((p): p is ProviderCheck => Boolean(p));
    const answering = ps.filter((p) => p.outcome === "ok");
    const modelsOk = f.models.rule === "any" ? (ps.length === 0 || answering.length > 0) : answering.length === ps.length;
    const sandboxOk = !f.sandbox || sandbox?.outcome === "ok";
    const ok = modelsOk && sandboxOk;
    const why: string[] = [];
    if (!modelsOk) why.push(...ps.filter((p) => p.outcome !== "ok").map((p) => p.said));
    if (!sandboxOk) why.push(sandbox ? sandbox.said : "no sandbox provider could be checked");
    const via = f.models.rule === "any" ? (answering[0]?.name ?? null) : answering.map((p) => p.name).join(" and ") || null;
    const parts = [via ? `${via} answer${f.models.rule === "any" || answering.length === 1 ? "s" : ""}` : "", f.sandbox && sandboxOk && sandbox ? `runs get a sandbox from ${sandbox.name}` : ""].filter(Boolean);
    return { ...f, ok, via, said: ok ? `${f.label}: works${parts.length ? ` (${parts.join("; ")})` : ""}` : `${f.label}: NOT WORKING: ${why.join("; ")}` };
  });
}

/** One round of checks: the vault read once, the providers and the sandbox probed side by side. */
export async function readiness(): Promise<AiReadiness> {
  await freshSettings().catch(() => {});
  const [providers, creds] = await Promise.all([asPlatform(() => kv.listProviders()), asPlatform(() => kv.listCredentials())]);
  const v: VaultView = { providers: new Map(providers.map((p) => [p.slug, p])), creds: (creds as unknown as Cred[]).map((c) => ({ provider: c.provider, label: c.label, enabled: Boolean(c.enabled) })) };
  const fs = await features();
  const wanted = new Set(fs.filter((f) => f.on).flatMap((f) => f.models.providers));
  const needSandbox = fs.some((f) => f.on && f.sandbox);
  const [checks, sandbox] = await Promise.all([
    Promise.all(MODEL_PROVIDERS.map((s) => check(s, v, wanted.has(s)))),
    needSandbox ? checkSandbox() : Promise.resolve(null),
  ]);
  // A provider nothing on needs and that holds no key is left out (the vault page lists it); Vertex AI stays while it holds one.
  const shown = checks.filter((c) => wanted.has(c.slug) || c.key);
  const judged = judge(fs, shown, sandbox);
  const at = new Date();
  return { ok: judged.every((f) => f.ok), checked_at: at.toISOString(), next_check_at: new Date(at.getTime() + FRESH_MS).toISOString(), cached: false,
           providers: shown, sandbox, features: judged };
}

let last: { at: number; report: AiReadiness } | null = null;
let running: Promise<AiReadiness> | null = null;
/**
 * The report for the factory's call: at most 5 minutes old; `refresh` asks again unless the last round is under a
 * minute old (then that one, throttled). One round at a time: concurrent callers wait for the same one.
 */
export async function aiReadiness(opts: { refresh?: boolean } = {}): Promise<AiReadiness> {
  const age = last ? Date.now() - last.at : Infinity;
  if (last && (age < (opts.refresh ? REFRESH_MIN_MS : FRESH_MS))) return { ...last.report, cached: true, ...(opts.refresh ? { throttled: true } : {}) };
  running ??= readiness().then((r) => { last = { at: Date.now(), report: r }; return r; }).finally(() => { running = null; });
  return running;
}
/** For tests: forget the last round. */
export const forgetAiReadiness = () => { last = null; };
