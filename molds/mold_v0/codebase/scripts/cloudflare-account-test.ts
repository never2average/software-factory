// The Cloudflare Account ID beside its key on Admin › Key vault (mold_v0-355; src/cloudflare-account.ts,
// src/platform-keys.ts setCloudflareAccount, src/ask-model.ts), offline: an embedded database and a Workers AI stand-in.
//   npm run test:cloudflare-account
//
// Proves:
//   1. the field is checked: 32 hexadecimal characters (spaces dropped, capitals taken); anything else refused in words
//      naming where to find it; an address that already names an account keeps its form, with the account swapped
//   2. without an account id anywhere, the answer fails saying to add the Account ID next to the Cloudflare key in
//      Admin › Key vault; CLOUDFLARE_ACCOUNT_ID still works as the fallback
//   3. only a platform owner saves it (a viewer and an operator: 403; a bad id: 400, nothing saved); saved, it is in the
//      cloudflare provider's upstream_url (the inference gateway's address), shown on the Key vault (GET /compute/keys)
//      and audited
//   4. askModel and askModelStream then call Workers AI at /accounts/<that id>/ai/..., the vault's id winning over the
//      environment's
import { cleanup, startHttp } from "./lib/test-world.js";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";

for (const k of ["CLOUDFLARE_ACCOUNT_ID", "CF_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN", "CF_API_TOKEN", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "CODEX_API_KEY"]) delete process.env[k];

const printed: string[] = [];
for (const m of ["log", "error", "warn", "info"] as const) {
  const orig = console[m].bind(console);
  console[m] = (...a: unknown[]) => { printed.push(a.map((x) => (typeof x === "string" ? x : JSON.stringify(x))).join(" ")); orig(...a); };
}

// Workers AI stand-in: records each call's path and key, answers in OpenAI's shape.
const calls: { path: string; auth: string; stream: boolean }[] = [];
const cf = createServer((req, res) => {
  let body = "";
  req.on("data", (c) => (body += c));
  req.on("end", () => {
    const stream = Boolean(JSON.parse(body || "{}").stream);
    calls.push({ path: req.url ?? "", auth: String(req.headers.authorization ?? ""), stream });
    res.setHeader("content-type", "application/json");
    res.end(JSON.stringify({ choices: [{ message: { content: "hello from workers ai" } }], usage: { prompt_tokens: 3, completion_tokens: 4 } }));
  });
}).listen(0, "127.0.0.1");
await new Promise((r) => cf.once("listening", r));
process.env.CLOUDFLARE_API_URL = `http://127.0.0.1:${(cf.address() as AddressInfo).port}`;

const ID = "0123456789abcdef0123456789abcdef", ENV_ID = "fedcba9876543210fedcba9876543210", KEY = "cf-test-token-0001";
try {
  const { getDb } = await import("../src/db.js");
  const db = await getDb();
  const kv = await import("../src/keyvault.js");
  const acct = await import("../src/cloudflare-account.js");
  const { askModel, askModelStream } = await import("../src/ask-model.js");

  // ---------- 1. the field's check ----------
  assert.equal(acct.checkAccountId(`  ${ID.toUpperCase()} `), ID, "spaces dropped, capitals taken");
  for (const bad of ["", "   ", "abc", `${ID}0`, ID.replace("a", "g"), "0123456789abcdef-0123456789abcdef", 42]) {
    assert.throws(() => acct.checkAccountId(bad), /Account ID.*Cloudflare dashboard › Account home › Account ID/, `refused: ${String(bad)}`);
  }
  assert.equal(acct.upstreamWithAccount(null, ID), `https://api.cloudflare.com/client/v4/accounts/${ID}/ai`);
  assert.equal(acct.upstreamWithAccount("https://proxy.example.com/client/v4/accounts/old/ai", ID), `https://proxy.example.com/client/v4/accounts/${ID}/ai`, "an address naming an account keeps its form");
  assert.equal(acct.accountInUrl(`https://api.cloudflare.com/client/v4/accounts/${ID}/ai`), ID);
  console.log("✓ the Account ID is checked (32 hexadecimal characters) and placed in the provider's address");

  // ---------- 2. no account id: the error points at the field; the environment is the fallback ----------
  await kv.setCredential("cloudflare", KEY, { label: "default" });
  assert.equal(acct.accountInUrl((await kv.getProvider("cloudflare"))?.upstream_url), null, "a fresh vault: no account on the provider");
  const ask = () => askModel("system", "user", { parse: (t) => t });
  await assert.rejects(ask(), (e: Error) => /no Cloudflare account ID: add the Account ID next to the Cloudflare key in Admin › Key vault/.test(e.message), "the error names the field");
  assert.equal(calls.length, 0, "nothing sent without an account");
  process.env.CLOUDFLARE_ACCOUNT_ID = ENV_ID;
  const viaEnv = await ask();
  assert.equal(viaEnv.provider, "cloudflare");
  assert.equal(calls.at(-1)?.path, `/client/v4/accounts/${ENV_ID}/ai/v1/chat/completions`, "the environment's account, as before");
  assert.equal(calls.at(-1)?.auth, `Bearer ${KEY}`);
  delete process.env.CLOUDFLARE_ACCOUNT_ID;
  console.log("✓ without an account id the answer says where to add it; CLOUDFLARE_ACCOUNT_ID still works");

  // ---------- 3. only a platform owner saves it; shown and audited ----------
  const http = await startHttp();
  try {
    const owner = { authorization: `Bearer ${await http.adminToken("owner")}` };
    const operator = { authorization: `Bearer ${await http.adminToken("operator")}` };
    const viewer = { authorization: `Bearer ${await http.adminToken("viewer")}` };
    const B = "/api/admin/onboarding";
    const call = async (m: string, p: string, h: Record<string, string>, body?: unknown) => {
      const r = await http.req(m, `${B}${p}`, h, body);
      const t = await r.text();
      return { status: r.status, body: t ? JSON.parse(t) : null };
    };
    const SAVE = "/compute/providers/cloudflare/account";
    assert.equal((await call("POST", SAVE, viewer, { account_id: ID })).status, 403, "a viewer cannot save it");
    assert.equal((await call("POST", SAVE, operator, { account_id: ID })).status, 403, "nor an operator: key vault writes are an owner's");
    const bad = await call("POST", SAVE, owner, { account_id: "not-an-account" });
    assert.equal(bad.status, 400); assert.match(bad.body.error, /Account ID: 32 letters and digits/);
    assert.equal(acct.accountInUrl((await kv.getProvider("cloudflare"))?.upstream_url), null, "refused: nothing saved");
    const saved = await call("POST", SAVE, owner, { account_id: ` ${ID.toUpperCase()} ` });
    assert.equal(saved.status, 200, JSON.stringify(saved.body));
    assert.deepEqual(saved.body, { account_id: ID });
    assert.equal((await kv.getProvider("cloudflare"))?.upstream_url, `https://api.cloudflare.com/client/v4/accounts/${ID}/ai`, "kept as the provider's (and the gateway's) address");
    const keys = await call("GET", "/compute/keys", viewer);
    const row = keys.body.providers.find((p: { slug: string }) => p.slug === "cloudflare");
    assert.deepEqual([row?.account_id, row?.account_env], [ID, false], "the Key vault shows it (it is not a secret)");
    assert.ok(!JSON.stringify(keys.body).includes(KEY), "the key itself never");
    assert.ok(printed.some((l) => l.includes("model_provider.cloudflare_account") && l.includes(ID)), "audited: the console's log names the action and the account");
    await new Promise((r) => setTimeout(r, 200)); // the staff access log is written as each response finishes
    const access = await db.query<{ status: number }>("SELECT status FROM admin_access_log WHERE path = $1 ORDER BY id", [`${B}${SAVE}`]);
    assert.deepEqual(access.map((x) => Number(x.status)), [403, 403, 400, 200], "every attempt in the staff access log");
    console.log("✓ only an owner saves it (viewer, operator: 403; a bad id: 400); kept in the provider's upstream URL, shown, audited");
  } finally {
    await http.close();
  }

  // ---------- 4. askModel and askModelStream use the saved id, ahead of the environment's ----------
  process.env.CLOUDFLARE_ACCOUNT_ID = ENV_ID;
  const a = await ask();
  assert.equal(a.text, "hello from workers ai");
  assert.equal(calls.at(-1)?.path, `/client/v4/accounts/${ID}/ai/v1/chat/completions`, "askModel: the Key vault's account wins");
  const deltas: string[] = [];
  const s = await askModelStream("system", "user", { onDelta: (t) => deltas.push(t) });
  assert.equal(s.provider, "cloudflare");
  assert.deepEqual([calls.at(-1)?.path, calls.at(-1)?.stream], [`/client/v4/accounts/${ID}/ai/v1/chat/completions`, true], "askModelStream too");
  assert.equal(deltas.join(""), "hello from workers ai");
  delete process.env.CLOUDFLARE_ACCOUNT_ID;
  console.log("✓ askModel and askModelStream call Workers AI with the saved Account ID");

  await new Promise((r) => setTimeout(r, 300)); // the usage meter writes after the answer returns
  await db.close();
  console.log("CLOUDFLARE ACCOUNT TEST PASS");
} finally {
  cf.close();
  cleanup();
}
