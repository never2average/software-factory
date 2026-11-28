// mold_v0-350: a sign-in (Clerk OAuth token) on /mcp acts for the person's oldest membership that is an account of the
// app, not just their oldest membership; a good sign-in with no account gets a 403 that says so, never a 401 loop.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { firstAccount } from "../src/auth.js";

const m = (id: string | null) => ({ organization: id ? { id } : null });
const accounts: Record<string, string> = { org_b: "Account B", org_c: "Account C" };
const orgFor = async (id: string) => accounts[id] ?? null;

assert.equal(await firstAccount([], orgFor), null, "no memberships: none");
assert.equal(await firstAccount([m("org_x")], orgFor), null, "a membership that is no account: none");
const p = await firstAccount([m("org_x"), m(null), m("org_b"), m("org_c")], orgFor);
assert.equal(p?.org, "Account B", "the first membership that is an account, skipping a Clerk-only organization");
assert.equal(p?.membership.organization?.id, "org_b", "with its own membership (its role)");
console.log("✓ firstAccount: the oldest membership that is an account, skipping ones that are not");

const auth = readFileSync(new URL("../src/auth.ts", import.meta.url), "utf8");
assert.match(auth, /const pick = await firstAccount\(ms, \(id\) => orgForClerk\(id\)\)/, "resolveUserToken uses firstAccount");
assert.match(auth, /opts\.onRefused\?\.\("no_workspace"\)/, "a sign-in with no account is reported as such");
const http = readFileSync(new URL("../src/http.ts", import.meta.url), "utf8");
assert.match(http, /refused === "no_workspace" \? void res\.status\(403\)/, "/mcp answers 403 with words for a sign-in with no account");
console.log("✓ /mcp: a sign-in with no account gets a 403 that says so");
console.log("mcp token account: ok");
