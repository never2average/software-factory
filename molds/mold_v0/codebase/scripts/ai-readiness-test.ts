// AI readiness (mold_v0-356; src/ai-readiness.ts, GET /api/cron/ai-readiness), offline: an embedded database and one
// stand-in for Anthropic, Cloudflare Workers AI, OpenAI and Freestyle, each answering what the test says.
//   npm run test:ai-readiness
//
// Proves:
//   1. a fresh vault: nothing is called; every provider says it has no key; Ask AI does not work, and the report says so
//   2. the failures the factory must tell apart, in plain words: a Cloudflare key without its Account ID (no call made),
//      Anthropic answering 429 (rate-limited or out of credit), 401 (the key refused), 400 "credit balance is too low"
//      (out of credit), a provider that does not answer in time (timeout)
//   3. Ask AI works as soon as ONE of its providers answers (Cloudflare with its Account ID, Anthropic still 429)
//   4. each probe is a few tokens and metered in gateway_model_usage like any call (an error counts as one)
//   5. the workspace agent (agent_harness) needs its provider AND a sandbox: Freestyle without a key is named; with one,
//      Freestyle is asked how much room it has (one GET of one VM) and no VM is ever created
//   6. the endpoint: 401 without the cron secret or the worker token; 200 with either; never a key, a hint or the account
//      id in it; kept 5 minutes (cached), a refresh at most once a minute (throttled)
import { cleanup, startHttp } from "./lib/test-world.js";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";

for (const k of ["CLOUDFLARE_ACCOUNT_ID", "CF_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN", "CF_API_TOKEN", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "CODEX_API_KEY", "FREESTYLE_API_KEY"]) delete process.env[k];
process.env.CRON_SECRET = "cron-secret-for-test-0001";
process.env.APP_RUN_SANDBOX = "freestyle";
process.env.PUBLIC_URL = "https://app.example.com";
process.env.ORCHESTRATOR_PROVIDER = "anthropic"; // Ask AI: Cloudflare, then Claude (OpenAI only when it is the orchestrator's)

// The stand-in: what each provider answers, set per step; every call recorded (path, method, body's max tokens).
const answer: Record<string, { status: number; body: unknown; delayMs?: number }> = {
  anthropic: { status: 200, body: { content: [{ type: "text", text: "OK" }], usage: { input_tokens: 9, output_tokens: 1 } } },
  cloudflare: { status: 200, body: { choices: [{ message: { content: "OK" } }], usage: { prompt_tokens: 12, completion_tokens: 3 } } },
  openai: { status: 200, body: { choices: [{ message: { content: "OK" } }], usage: { prompt_tokens: 7, completion_tokens: 2 } } },
  freestyle: { status: 200, body: { vms: [], totalCount: 0, runningCount: 2, startingCount: 0, pausingCount: 0 } },
};
const calls: { who: string; method: string; path: string; max_tokens: number | null; auth: string }[] = [];
const who = (p: string) => (p.startsWith("/client/v4/") ? "cloudflare" : p.startsWith("/v1/messages") ? "anthropic" : p.startsWith("/v1/chat") ? "openai" : p.startsWith("/v5/") ? "freestyle" : "?");
const mock = createServer((req, res) => {
  let body = "";
  req.on("data", (c) => (body += c));
  req.on("end", () => {
    const w = who(req.url ?? "");
    let j: { max_tokens?: number; max_completion_tokens?: number } = {};
    try { j = JSON.parse(body || "{}"); } catch { /* not JSON */ }
    calls.push({ who: w, method: req.method ?? "", path: req.url ?? "", max_tokens: j.max_tokens ?? j.max_completion_tokens ?? null, auth: String(req.headers.authorization ?? req.headers["x-api-key"] ?? "") });
    const a = answer[w] ?? { status: 404, body: { error: "unknown" } };
    setTimeout(() => { res.statusCode = a.status; res.setHeader("content-type", "application/json"); res.end(JSON.stringify(a.body)); }, a.delayMs ?? 0);
  });
}).listen(0, "127.0.0.1");
await new Promise((r) => mock.once("listening", r));
const MOCK = `http://127.0.0.1:${(mock.address() as AddressInfo).port}`;
process.env.CLOUDFLARE_API_URL = MOCK;
process.env.FREESTYLE_API_URL = MOCK;

const ID = "0123456789abcdef0123456789abcdef";
const KEYS = { anthropic: "sk-ant-test-secret-0001", cloudflare: "cf-test-secret-0001", freestyle: "fs-test-secret-0001" };
try {
  const { getDb } = await import("../src/db.js");
  const db = await getDb();
  const kv = await import("../src/keyvault.js");
  const flags = await import("../src/feature-flags.js");
  const ai = await import("../src/ai-readiness.js");
  flags.setFeatureForTest("agent_harness", false);
  flags.setFeatureForTest("nested_runs", false);
  const read = () => ai.readiness();
  const prov = (r: Awaited<ReturnType<typeof read>>, slug: string) => r.providers.find((p) => p.slug === slug);
  const feat = (r: Awaited<ReturnType<typeof read>>, id: string) => r.features.find((f) => f.id === id)!;
  // Both stand-ins answer at the mock: Anthropic's and OpenAI's addresses are their provider rows' (the gateway's too).
  await kv.upsertProvider({ slug: "anthropic", upstream_url: MOCK });
  await kv.upsertProvider({ slug: "openai", upstream_url: MOCK });

  // ---------- 1. a fresh vault ----------
  let r = await read();
  assert.equal(r.ok, false, "nothing answers: not ready");
  assert.deepEqual([prov(r, "anthropic")?.outcome, prov(r, "cloudflare")?.outcome], ["missing_key", "missing_key"]);
  assert.equal(calls.length, 0, "a provider without a key is never called");
  assert.match(feat(r, "ask_ai").said, /^Ask AI .*NOT WORKING: .*Cloudflare Workers AI has no key in Admin › Key vault/);
  assert.equal(r.sandbox, null, "nothing on needs a sandbox: none checked");
  console.log("✓ a fresh vault: nothing called, every provider without a key, Ask AI not working");

  // ---------- 2. the failures in words ----------
  await kv.setCredential("cloudflare", KEYS.cloudflare, { label: "default" });
  await kv.setCredential("anthropic", KEYS.anthropic, { label: "default" });
  answer.anthropic = { status: 429, body: { type: "error", error: { type: "rate_limit_error", message: "Number of requests has exceeded your rate limit" } } };
  r = await read();
  assert.deepEqual([prov(r, "cloudflare")?.outcome, prov(r, "cloudflare")?.extras], ["missing_account_id", [{ name: "Account ID", set: false }]]);
  assert.ok(!calls.some((c) => c.who === "cloudflare"), "no Account ID: Cloudflare is not called");
  assert.deepEqual([prov(r, "anthropic")?.outcome, prov(r, "anthropic")?.status, prov(r, "anthropic")?.probe], ["rate_limited", 429, "messages"]);
  assert.equal(prov(r, "anthropic")?.said, "Anthropic answered 429: rate-limited or out of credit");
  assert.equal(calls.filter((c) => c.who === "anthropic").at(-1)?.max_tokens, 4, "the probe asks for a few tokens");
  assert.equal(calls.filter((c) => c.who === "anthropic").at(-1)?.auth, KEYS.anthropic, "made as askModel makes it: the vault's key");
  assert.equal(r.ok, false);
  assert.match(feat(r, "ask_ai").said, /Account ID is not .*; Anthropic answered 429/);
  answer.anthropic = { status: 401, body: { type: "error", error: { type: "authentication_error", message: "invalid x-api-key" } } };
  assert.equal(prov(await read(), "anthropic")?.outcome, "bad_key");
  answer.anthropic = { status: 400, body: { type: "error", error: { type: "invalid_request_error", message: "Your credit balance is too low to access the Anthropic API." } } };
  const credit = prov(await read(), "anthropic");
  assert.deepEqual([credit?.outcome, credit?.said], ["no_credit", "Anthropic says the account is out of credit or quota (400)"]);
  answer.anthropic = { status: 200, body: { content: [{ type: "text", text: "OK" }], usage: { input_tokens: 9, output_tokens: 1 } }, delayMs: 2500 };
  process.env.APP_AI_READINESS_TIMEOUT_MS = "1000";
  const slow = prov(await read(), "anthropic");
  assert.deepEqual([slow?.outcome, slow?.said], ["timeout", "Anthropic did not answer within 1 second"]);
  delete process.env.APP_AI_READINESS_TIMEOUT_MS;
  console.log("✓ no Account ID (not called), 429, 401, out of credit and a timeout each said in plain words");

  // ---------- 3. one provider answering is enough for Ask AI ----------
  answer.anthropic = { status: 429, body: { type: "error", error: { type: "rate_limit_error", message: "slow down" } } };
  process.env.CLOUDFLARE_ACCOUNT_ID = ID;
  r = await read();
  assert.equal(prov(r, "cloudflare")?.outcome, "ok");
  assert.equal(calls.filter((c) => c.who === "cloudflare").at(-1)?.path, `/client/v4/accounts/${ID}/ai/v1/chat/completions`);
  assert.equal(calls.filter((c) => c.who === "cloudflare").at(-1)?.max_tokens, 16);
  assert.equal(feat(r, "ask_ai").ok, true);
  assert.equal(feat(r, "ask_ai").via, "Cloudflare Workers AI");
  assert.match(feat(r, "ask_ai").said, /^Ask AI .*: works \(Cloudflare Workers AI answers\)$/);
  console.log("✓ Ask AI works when one of its providers answers (Cloudflare), whatever the others say");

  // ---------- 4. metered like any call ----------
  await new Promise((res) => setTimeout(res, 300)); // the meter writes after the answer returns
  const metered = await db.query<{ provider: string; requests: string; errors: string }>(
    "SELECT provider, sum(requests)::text AS requests, sum(errors)::text AS errors FROM gateway_model_usage GROUP BY provider ORDER BY provider");
  const m = Object.fromEntries(metered.map((x) => [x.provider, [Number(x.requests), Number(x.errors)]]));
  assert.ok(m.cloudflare?.[0] >= 1 && m.cloudflare?.[1] === 0, `Cloudflare's probe metered: ${JSON.stringify(m)}`);
  assert.ok(m.anthropic?.[1] >= 3, `Anthropic's failed probes counted as errors: ${JSON.stringify(m)}`);
  console.log("✓ every probe metered in gateway_model_usage (errors counted)");

  // ---------- 5. the workspace agent: its provider and a sandbox; nothing created ----------
  answer.anthropic = { status: 200, body: { content: [{ type: "text", text: "OK" }], usage: { input_tokens: 9, output_tokens: 1 } } };
  flags.setFeatureForTest("agent_harness", true);
  r = await read();
  assert.equal(feat(r, "workspace_agent").on, true);
  assert.deepEqual([r.sandbox?.mode, r.sandbox?.outcome, r.sandbox?.name], ["freestyle", "missing_key", "Freestyle"]);
  assert.equal(feat(r, "workspace_agent").ok, false);
  assert.match(feat(r, "workspace_agent").said, /^The workspace agent: NOT WORKING: Freestyle has no key in Admin › Key vault$/);
  assert.equal(r.ok, false, "one feature on not working: not ready");
  await kv.setCredential("freestyle", KEYS.freestyle, { label: "default" });
  (await import("../src/run-sandboxes.js")).forgetFreestyleKey();
  r = await read();
  assert.deepEqual([r.sandbox?.outcome, r.sandbox?.room], ["ok", 8]);
  assert.equal(feat(r, "workspace_agent").ok, true, feat(r, "workspace_agent").said);
  assert.match(feat(r, "workspace_agent").said, /works \(Anthropic answers; runs get a sandbox from Freestyle\)/);
  const fsCalls = calls.filter((c) => c.who === "freestyle");
  assert.ok(fsCalls.length >= 1 && fsCalls.every((c) => c.method === "GET" && /^\/v5\/vms\?limit=1/.test(c.path)), `only a one-VM list: ${JSON.stringify(fsCalls)}`);
  answer.freestyle = { status: 401, body: { code: "UNAUTHORIZED", message: "bad key" } };
  r = await read();
  assert.deepEqual([r.sandbox?.outcome, feat(r, "workspace_agent").ok], ["bad_key", false]);
  answer.freestyle = { status: 200, body: { vms: [], totalCount: 0, runningCount: 2 } };
  assert.ok(!calls.some((c) => c.who === "freestyle" && c.method !== "GET"), "no VM created, ever");
  if (feat(r, "runs").on) assert.deepEqual(feat(r, "runs").models.rule, "all", "the fixture's run kinds need every model they name");
  console.log("✓ the workspace agent needs its provider and a sandbox: Freestyle without a key named; with one, only a one-VM list, no VM created");

  // ---------- 6. the endpoint ----------
  const http = await startHttp();
  try {
    ai.forgetAiReadiness();
    const get = async (q = "", auth?: string) => {
      const res = await http.req("GET", `/api/cron/ai-readiness${q}`, auth ? { authorization: `Bearer ${auth}` } : {});
      const text = await res.text();
      return { status: res.status, text, body: text ? JSON.parse(text) : null };
    };
    assert.equal((await get()).status, 401, "no credential");
    assert.equal((await get("", "not-the-secret")).status, 401, "a wrong one");
    const admin = await http.adminToken("owner");
    assert.equal((await get("", admin)).status, 401, "not a staff token either: the cron secret or the worker token only");
    const a = await get("", process.env.CRON_SECRET);
    assert.equal(a.status, 200, a.text);
    assert.equal(a.body.cached, false);
    assert.equal(a.body.ok, true, a.text);
    assert.ok(Array.isArray(a.body.features) && a.body.features.some((f: { id: string }) => f.id === "ask_ai"));
    for (const secret of [...Object.values(KEYS), ID, process.env.CRON_SECRET!, process.env.APP_WORKER_TOKEN!])
      assert.ok(!a.text.includes(secret), "no key, account id or secret in the report");
    const b = await get("", process.env.APP_WORKER_TOKEN);
    assert.deepEqual([b.status, b.body.cached, b.body.checked_at], [200, true, a.body.checked_at], "the worker token opens it too; kept 5 minutes");
    const n = calls.length;
    const c = await get("?refresh=1", process.env.CRON_SECRET);
    assert.deepEqual([c.body.cached, c.body.throttled, calls.length], [true, true, n], "a refresh within a minute: the last round, nothing called");
  } finally {
    await http.close();
  }
  console.log("✓ the endpoint: the cron secret or the worker token only; no secret in it; cached 5 minutes, a refresh at most once a minute");

  flags.setFeatureForTest("agent_harness", null);
  flags.setFeatureForTest("nested_runs", null);
  await new Promise((res) => setTimeout(res, 300));
  await db.close();
  console.log("AI READINESS TEST PASS");
} finally {
  mock.close();
  cleanup();
}
