#!/usr/bin/env node
// The pack registry generator (mold_v0-038; molds/mold_v0/MOLD.md "Pack and record-area contract"). Reads every
// packs/<id>/pack.json in this build copy and profile.json, checks them, and writes what the server and the console
// import, so nothing in the shell names a pack:
//
//   src/packs.generated.ts               each pack's manifest and its entry module (definePack), in pack order
//   src/pack-migrations.generated.ts     the ordered list of pack migration directories (no pack code imported)
//   src/run-tools.generated.json         the run tools the packs' agent kinds need (mold_v0-072), installed in the runner image
//   src/profile.generated.ts             the profile: product name, MCP server name, console title, email sender
//   src/email-pitch.generated.ts         the landing block's hero subheadline, the welcome email's pitch (mold_v0-101)
//   src/legal.generated.ts               profile.json `legal` (mold_v0-109, src/legal.ts), checked; null without one
//   web/src/config/legal.generated.ts    the same, for the console's /terms, /privacy, footers and sitemap
//   src/client-skill.generated.ts        the client skill's config (mold_v0-144, src/client-skill-config.ts): a pack's
//                                        pack.json `client_skill`, the app's profile.json one over it; null without
//   src/access-request.generated.ts      the access-request form's own fields (mold_v0-102, src/access-request.ts): the
//                                        packs' pack.json access_request, or the app's profile.json one; [] without
//   web/src/config/access-request.generated.ts  the same, for the request form and the staff console's Requests page
//   web/src/lib/access-request.generated.ts     a copy of src/access-request.ts, so the console runs the server's rules
//   web/src/config/pack-nav.generated.ts the packs' console pages and their sidebar entries (/app and /admin), and the
//                                        record areas they declare (mold_v0-047) with their list pages' sidebar entries
//   web/src/config/profile.generated.ts  the profile, for the console
//   web/src/config/features.generated.ts which capabilities are on (mold_v0-219, src/features.json)
//   web/src/config/agent-prompts.generated.ts  the workspace agent's greeting, examples and quick commands (mold_v0-316)
//   web/src/lib/shell-texts.generated.ts a copy of src/shell-texts.ts, the shell's texts a pack may write (mold_v0-141)
//   src/hosts.generated.ts               the host packs' server entries (mold_v0-039; src/host.ts), imported by src/hosts.ts,
//                                        their pack.json engine.config (mold_v0-137) when one declares it, and every pack's
//                                        server config (PACK_CONFIG, mold_v0-140: settings, admin_mcp, setup,
//                                        mcp.error_hints, account_stages; texts, mold_v0-141) when one declares any
//   web/src/config/pack-host-nav.generated.ts  the host packs' sidebar entries and the shell components they serve
//                                        (pack.json console.nav, console.components; mold_v0-140)
//   web/src/config/pack-web.generated.ts the host packs' console code (web/src/packs/<id>/index.ts)
//   web/src/config/pack-guides.generated.ts  the customer guide: a host pack's whole guide (pack.json guide, mold_v0-139),
//                                        else the packs' own guide pages (pack.json guide) and the facts its generated
//                                        pages are written from (mold_v0-106)
//   orchestrator/packs.generated.ts      the host packs' orchestrator entries (orchestrator/packs/<id>/main.ts)
//   src/deploy-facts.generated.ts        the deploy facts the factory wrote into this build copy (deploy-facts.json at the
//                                        codebase root, mold_v0-050): names, places and providers, never a value; null
//                                        without the file. Read by src/data-map.ts (DATA-MAP.md)
//
// Host packs (mold_v0-039): a pack whose pack.json has `host` (an entry with defineHost, src/host.ts) is the product's
// own surface: tools, routes and hooks at the shell's fixed points, console pages (web/src/packs/<id>/), an orchestrator
// extension (orchestrator/packs/<id>/) and operator scripts (`host.scripts`). Only a pack the build's profile.json lists
// in `host_packs` may be one. Its server code may import its own files, src/pack-api.ts and src/pack-host.ts (the shell
// services it may use) and the server's packages, nothing else of the shell; its console code its own files, the
// console's shared code (@/components, @/lib, @/hooks, @/types, @/config, @/features) and the console's packages; its
// orchestrator code its own files and the orchestrator's (never src/); its scripts anything (they are never loaded by
// the server: server code may not import them).
//
// It refuses (exit 1, every problem listed) a pack whose files would get past the seam:
//   - pack.json: unknown fields, an id that is not the directory's, a missing entry, badly named or numbered migrations
//   - code: the pack has two kinds (mold_v0-054), told apart by pack.json `runner`, a directory inside the pack:
//       server code  (everything outside `runner`: the entry, its tools and routes, loaded into the server) may import
//                    its own files (never the runner's) and src/pack-api.ts, and nothing that starts processes or
//                    reaches a database: no process API, no driver
//       runner code  (the files under `runner`: a job kind's programs, run by the workspace harness as the run's own
//                    user with node, src/run-harness.ts) may also start processes and use the file system
//                    (node:child_process, node:fs, node:os, ...), and imports only its own runner files and node's
//                    built-ins: never src/pack-api.ts, the server code or any other shell module; .js or .mjs only
//     neither may mention asPlatform, SET/RESET ROLE, set_config or the tenant setting (leaving the workspace's scope),
//     nor load a module outside a plain import (require, createRequire, a computed dynamic import, eval)
//   - SQL: a table, index or statement outside the pack's own `<id>_` names; GRANT, REVOKE, policies, roles, DO blocks,
//     functions, views, triggers, rules, SECURITY DEFINER, extensions, default privileges, disabling row-level
//     security; and any table created without row-level security: each CREATE TABLE must be followed, in the pack's
//     migrations, by SELECT shell_pack_tenant_table('<table>') (a workspace table: org_id NOT NULL, a policy that
//     limits the tenant role to its own workspace, fails closed) or shell_pack_private_table('<table>') (no tenant
//     access at all). src/migrate.ts checks the same again in the database when it applies them.
//     A host pack whose tables keep the names they had in the shell's base schema (mold_v0-049) declares them in
//     pack.json host.schema (tables, functions, adopts); its migrations may also name those tables, define those
//     functions and run DO blocks, GRANT, REVOKE and policies, which only the database can check: src/migrate.ts
//     refuses any change outside the pack's own tables and functions, and any of its tables without row-level security.
//
// Engine packs and their config packs (mold_v0-145): a host pack may be an engine, reusable code and migrations with no
// product's words, that an app runs through a config pack of its own: a pack.json alone (a declarative pack) whose
// `engine.pack` names the engine. Its `engine.config` is the engine's config (engine.config, read by the engine's code),
// `engine.profile` and `engine.labels` are the engine's host.profile and host.schema.labels, every other declaration is
// the engine's (mcp, landing, guide, settings, console ...), and its name, version and description are the build's
// pack's. It is folded into the engine here, before anything else reads the packs: the build has one pack, under the
// engine's id, exactly as if the engine's pack.json said all of it, and the engine's own pack.json says only its code
// (host entry, scripts, migrations, host.schema). `engine.migrations_recorded_as` names the pack id a database recorded
// the engine's migrations under before the split (the product's own host pack, whose files they were): written as the
// engine's `formerly` in src/pack-migrations.generated.ts, where src/migrate.ts reads those rows as the engine's.
//
// The sidebars (mold_v0-279): both resolved as the console builds them, before anything is written; refused, a heading
// that is also the name of one of its entries (case aside); warned, a group of more than 7 entries and a child area's
// list tab beside its parent's (a required reference to an area with a sidebar entry of its own) instead of inside one
// sections tab with it. --sidebar prints the resolved trees.
//
// Record areas are declared in code (definePack({ recordAreas })), so once every check above passes, each pack's entry
// is loaded once (through tsx, as the server loads it) to read them; with no packs nothing is loaded.
//
//   node scripts/gen-packs.mjs            write the files (npm run gen:packs)
//   node scripts/gen-packs.mjs --check    exit 1 when a written file differs from what the packs say (npm run check:packs)
//   node scripts/gen-packs.mjs --sidebar  print the resolved /app and /admin sidebars (headings, entries, in-page tabs) as
//                                         plain text after every check, and write nothing (mold_v0-279; the factory's
//                                         packs.py check and provision.py print it for the operator's agreed plan)
//   --packs <dir> --out <dir> --profile <file> --facts <file>   another packs directory, output root, profile or deploy
//                                                facts file (tests)
//   --share-image <file>                         another brand share image than brand/share-image.png (tests)
import { spawnSync } from "node:child_process";
import { createHash, randomBytes } from "node:crypto";
import { existsSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
/** The features registry (mold_v0-219): every optional capability's flag, its default and what asks for it. */
const FEATURE_REGISTRY = JSON.parse(readFileSync(path.join(HERE, "..", "src", "features.json"), "utf8")).flags;
// The words engine (mold_v0-100): plain TypeScript node runs as it is (types stripped), shared with the server and the console.
const WORDS_ENGINE = path.join(HERE, "..", "src", "words.ts");
const { BASE_WORDS, WORD_KEYS, fillWith, resolveWords, unknownPlaceholders, wordProblem } = await import(pathToFileURL(WORDS_ENGINE).href);
// The shell's texts a pack may write in its product's words (mold_v0-141): plain TypeScript with no imports, as the words engine.
const { SHELL_TEXTS } = await import(pathToFileURL(path.join(HERE, "..", "src", "shell-texts.ts")).href);
// The legal pages' rules (mold_v0-109): plain TypeScript with no imports, as the words engine.
const { legalProblems, legalOf } = await import(pathToFileURL(path.join(HERE, "..", "src", "legal.ts")).href);
// The client skill's rules (mold_v0-144): plain TypeScript with no imports, as the words engine.
const { connectPageProblems } = await import(pathToFileURL(path.join(HERE, "..", "src", "connect-page-config.ts")).href);
const { clientSkillProblems, mergeClientSkill } = await import(pathToFileURL(path.join(HERE, "..", "src", "client-skill-config.ts")).href);
// The shell pages a build hides from its customer console (mold_v0-130): plain TypeScript with no imports, as the words engine.
const { ADMIN_RECORDS_PAGES, adminRecordsEntries, adminRecordsMembers, billingEntries, CONSOLE_PAGES, consoleProblems, hiddenPages, hiddenRedirects, isHiddenUrl, shownSections, SIDEBAR_SHELL_PAGES, sidebarShellPage, TAB_KIND_PAGE } = await import(pathToFileURL(path.join(HERE, "..", "src", "console-pages.ts")).href);
// The admin MCP's shell tool names (mold_v0-067) and its skills' texts (mold_v0-140): plain TypeScript with no imports, as
// the words engine, so a pack's admin_mcp words are checked against them here.
const { ADMIN_SHELL_TOOL_NAMES } = await import(pathToFileURL(path.join(HERE, "..", "src", "shell-tools.ts")).href);
const { ADMIN_SKILL_TEXTS } = await import(pathToFileURL(path.join(HERE, "..", "src", "admin-skills.ts")).href);
const { templateNames, templateProblems } = await import(pathToFileURL(path.join(HERE, "..", "src", "text-template.ts")).href);
// The access-request form's own fields (mold_v0-102): plain TypeScript with no imports, as the words engine.
const ACCESS_REQUEST = path.join(HERE, "..", "src", "access-request.ts");
const { joinAccessFields } = await import(pathToFileURL(ACCESS_REQUEST).href);
// The account context and memory component's lists and words (mold_v0-142): plain TypeScript with no imports.
const { CONTEXT_SECTIONS, MEMORY_WORDS, WEB_WORDS } = await import(pathToFileURL(path.join(HERE, "..", "src", "account-context-words.ts")).href);
// The journeys and tips components' words (mold_v0-143): plain TypeScript with no imports.
const { JOURNEY_WEB_WORDS, TIP_WEB_WORDS } = await import(pathToFileURL(path.join(HERE, "..", "src", "journeys-words.ts")).href);
// The developer surface's catalog and build checks (mold_v0-193): plain TypeScript with no imports.
const { developerSurfaceProblems, developerSurfaceDefaults, hasWebhooksOut, LATEST_API_VERSION } = await import(pathToFileURL(path.join(HERE, "..", "src", "developer-config.ts")).href);
const { developerGuidePages } = await import(pathToFileURL(path.join(HERE, "..", "src", "developer-docs.ts")).href);
// Each record area's one icon (mold_v0-242): its own, its customer tab's, else a distinct one from its name.
const { recordAreaIcons, recordIconDuplicates } = await import(pathToFileURL(path.join(HERE, "..", "src", "record-icons.ts")).href);
const argv = process.argv.slice(2);
const opt = (name) => { const i = argv.indexOf(name); return i >= 0 ? argv[i + 1] : undefined; };
const ROOT = path.resolve(HERE, "..");
const PACKS_DIR = path.resolve(opt("--packs") ?? path.join(ROOT, "packs"));
const OUT = path.resolve(opt("--out") ?? ROOT);
const PROFILE_FILE = path.resolve(opt("--profile") ?? path.join(ROOT, "profile.json"));
const FACTS_FILE = path.resolve(opt("--facts") ?? path.join(ROOT, "deploy-facts.json"));
const CHECK = argv.includes("--check");
const PACK_API = path.join(ROOT, "src", "pack-api.ts");
const PACK_HOST = path.join(ROOT, "src", "pack-host.ts");

/**
 * The neutral profile: what a build with no profile.json shows. No product's words. Its `words` (mold_v0-100) are the
 * neutral BASE of src/words.ts ({run} is "run", {member} "member"...), never written into the profile modules: they go to
 * src/vocabulary.generated.ts and the console's web/src/config/vocabulary.generated.ts, under the packs' and the profile's.
 */
export const DEFAULT_PROFILE = {
  name: "Workspace",
  mcp_server_name: "workspace",
  console_title: "Workspace",
  console_description: "Your workspace: connect your agent, run work and read the results.",
  short_description: "Connect your agent, run work and read the results.",
  email_sender_name: "Workspace",
  email_from_address: "no-reply@example.com",
};
const PROFILE_KEYS = Object.keys(DEFAULT_PROFILE);

const ID = /^[a-z][a-z0-9_]{1,30}$/;
const PAGE_ID = /^[a-z][a-z0-9-]{0,40}$/;
const DATA_PATH = /^\/[a-z0-9_\-/]*$/i;
const MIGRATION = /^(\d{4})_([a-z0-9_]+)\.sql$/;
const MANIFEST_KEYS = new Set(["$schema", "$comment", "id", "name", "version", "description", "entry", "migrations", "pages", "words", "upstream", "runner", "host",
  // a host pack's engine settings (mold_v0-137: engine.config, read by its own code through src/pack-host.ts engineConfig)
  "engine",
  // the declarations (mold_v0-057; src/pack-manifest.ts checks them, and refuses the keys reserved for later tickets)
  "record_areas", "job_kinds", "credentials", "oauth_providers", "operator_credentials", "schedules", "onboarding", "metrics", "repositories", "run_results", "tabs", "mcp", "charts", "programs",
  // workspace recipes the app declares, inline (mold_v0-303, src/agent-profile-spec.ts PackRecipeSchema; src/recipes.ts brings them in)
  "recipes",
  // a workspace's own object storage: the area its owners keep their bucket in (mold_v0-305, src/pack-api.ts ObjectStorageDeclSchema)
  "object_storage",
  // the app's landing page (mold_v0-091, src/landing.ts), the customer guide's own pages (mold_v0-106, src/pack-guide.ts),
  // the shell pages the customer console hides (mold_v0-130, src/console-pages.ts), the access-request form's own fields
  // (mold_v0-102, src/access-request.ts), the staff docs (mold_v0-139, src/staff-docs.ts)
  "landing", "guide", "staff_docs", "console", "access_request",
  // the client skill's own words and files (mold_v0-144, src/client-skill-config.ts)
  "client_skill",
  // the public connect guide at an address of its own (mold_v0-171, src/connect-page-config.ts; PACK_CONFIG)
  "connect_page",
  // global settings (pure data), the admin MCP's words and the Setup page's steps and workflow (mold_v0-140: src/settings.ts,
  // src/admin-mcp.ts, src/app.ts; carried to the server as src/hosts.generated.ts PACK_CONFIG)
  "settings", "admin_mcp", "setup",
  // the company's own email: a workspace's sender and mailbox intake (mold_v0-192, src/company-email-config.ts)
  "email",
  // document previews: the hosts a field's URL documents may be fetched from (mold_v0-220, src/record-files-config.ts)
  "documents",
  // the session engine's account stages in the words of the host pack that owns its tables (mold_v0-121)
  "account_stages",
  // the account context and memory component, turned on (mold_v0-142, src/account-context.ts; PACK_CONFIG and CONTEXT_MEMORY)
  "memory",
  // the journeys and in-chat tips components, turned on (mold_v0-143, src/journeys.ts, src/tips.ts; PACK_CONFIG, JOURNEYS and TIPS)
  "journeys", "tips",
  // the shell's texts in the product's words (mold_v0-141: src/shell-texts.ts)
  "texts",
  // the developer surface of an embedded app (mold_v0-193, src/developer-config.ts; PACK_CONFIG and the guide's Developers pages)
  "developer_surface",
  // declarative yes/no checks answered from the records (mold_v0-196, src/check-spec.ts; src/pack-manifest.ts compiles them).
  // Missing here until mold_v0-223, so a pack.json declaring checks was refused at build ("unknown field checks").
  "checks",
  // the workspace agent's profiles the pack brings (mold_v0-261, src/agent-profile-spec.ts; src/pack-manifest.ts compiles them)
  "agent_profiles",
  // a workspace's team roles in the pack's words (mold_v0-262, src/teams.ts); the app's profile.json team_roles wins
  "team_roles",
  // the workspace agent's greeting, example prompts and global quick commands (mold_v0-316, src/pack-api.ts AgentDefaultsSchema)
  "agent_defaults"]);
/**
 * mold_v0-262: a workspace's team roles in the app's words (profile.json or a pack's pack.json `team_roles`; src/teams.ts):
 * 2 to 6 roles, each an id, a label and the level it stands for (lead: also changes who sees the team's records;
 * member: sees them), with at least one of each; ids and labels each once. -> what is wrong, or "".
 */
function teamRolesProblem(v) {
  if (!Array.isArray(v) || v.length < 2 || v.length > 6) return "a list of 2 to 6 roles, each {id, label, level: lead|member}";
  for (const r of v) {
    if (!r || typeof r !== "object" || Array.isArray(r)) return "each role is {id, label, level}";
    const extra = Object.keys(r).filter((k) => !["id", "label", "level", "$comment"].includes(k));
    if (extra.length) return `a role has no ${extra[0]} (it is {id, label, level})`;
    if (typeof r.id !== "string" || !/^[a-z][a-z0-9_]{0,23}$/.test(r.id)) return `role id ${JSON.stringify(r.id)}: lowercase letters, digits and _, up to 24, starting with a letter`;
    if (typeof r.label !== "string" || !r.label.trim() || r.label.length > 40 || /[<>{}\r\n]/.test(r.label)) return `role ${r.id}: its label is one line of plain text, up to 40 characters`;
    if (r.level !== "lead" && r.level !== "member") return `role ${r.id}: level is lead or member`;
  }
  if (new Set(v.map((r) => r.id)).size !== v.length) return "a role id is listed twice";
  if (new Set(v.map((r) => r.label.trim().toLowerCase())).size !== v.length) return "two roles have one label";
  if (!v.some((r) => r.level === "lead") || !v.some((r) => r.level === "member")) return "at least one role of each level (lead and member)";
  return "";
}
let profileTeamRoles = null;
/** pack.json `engine`: a host pack's `config` (mold_v0-137); a config pack's engine and what it says of it (mold_v0-145). */
const ENGINE_KEYS = new Set(["$comment", "config", "pack", "profile", "labels", "migrations_recorded_as"]);
/** What an engine pack's own pack.json may say when a config pack configures it (mold_v0-145): its code, never a product's words. */
const ENGINE_OWN_KEYS = new Set(["$schema", "$comment", "id", "name", "version", "description", "migrations", "host"]);
const PAGE_KEYS = new Set(["id", "area", "title", "description", "data", "columns", "nav_group", "icon"]);
/** What a pack's code may import besides its own files and src/pack-api.ts. */
const ALLOWED_BARE = new Set(["zod", "node:crypto", "node:path", "node:url", "node:util", "node:buffer", "node:events", "node:fs", "node:fs/promises",
  "@modelcontextprotocol/sdk/types.js"]);
/**
 * What a pack's runner code (pack.json `runner`, mold_v0-054) may import: node's built-ins a run program needs, starting
 * processes and the file system included. Never a shell module (src/pack-api.ts included) or a package: a program runs
 * from its own copy of the pack, as the run's user, with nothing of the server's.
 */
const RUNNER_BARE = new Set(["node:child_process", "node:fs", "node:fs/promises", "node:path", "node:url", "node:util", "node:buffer", "node:events",
  "node:crypto", "node:os", "node:stream", "node:stream/promises", "node:readline", "node:timers", "node:timers/promises", "node:zlib", "node:string_decoder"]);

/**
 * What a host pack's server code (mold_v0-039) may import besides its own files, src/pack-api.ts and src/pack-host.ts:
 * node's built-ins and the server's own packages (package.json dependencies). Never another shell module: everything
 * of the shell a host pack uses is named in src/pack-host.ts.
 */
const SERVER_DEPS = (() => { try { const j = JSON.parse(readFileSync(path.join(ROOT, "package.json"), "utf8")); return new Set([...Object.keys(j.dependencies ?? {}), ...Object.keys(j.devDependencies ?? {})]); } catch { return new Set(); } })();
const packageOf = (spec) => spec.startsWith("@") ? spec.split("/").slice(0, 2).join("/") : spec.split("/")[0];
const hostBare = (spec) => spec.startsWith("node:") || SERVER_DEPS.has(packageOf(spec));
/** The text bans a host pack's server code is held to (it may leave a workspace's scope and read the environment: it is the product's reviewed code). */
const HOST_BANNED = (re) => /workspace_records|SESSION|eval|createRequire/.test(String(re));
/** The packs the build's profile.json allows to be host packs (mold_v0-039): `host_packs`, a list of ids. */
const HOST_PACKS = (() => {
  try { const v = JSON.parse(readFileSync(PROFILE_FILE, "utf8"))?.host_packs; return Array.isArray(v) ? new Set(v.filter((x) => typeof x === "string")) : new Set(); }
  catch { return new Set(); }
})();

const problems = [];
const fail = (where, what) => problems.push(`${where}: ${what}`);
const rel = (p) => path.relative(ROOT, p).split(path.sep).join("/");
const posix = (p) => p.split(path.sep).join("/");

function readJson(file, where) {
  try { return JSON.parse(readFileSync(file, "utf8")); }
  catch (e) { fail(where, `not valid JSON (${e.message})`); return null; }
}

/** Every entry under a pack, dot files and directories included: nothing a loader could reach is skipped. */
function walk(dir) {
  const out = [];
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isSymbolicLink()) out.push({ p, link: true });
    else if (e.isDirectory()) { out.push({ p, dir: true }); out.push(...walk(p)); }
    else out.push({ p });
  }
  return out;
}

/** The files a pack may carry: code (.ts, .mts, .js, .mjs, checked) and data a loader never runs. */
const CODE_FILE = /\.(ts|mts|js|mjs)$/;
/**
 * Why a file other than pack.json is refused in a declarative pack (mold_v0-124), and the declaration to use instead.
 * Shared with the factory's packs.py check, which says the same for an app's pack.
 */
function declarativeOnly(rel) {
  const say = /\.(ts|tsx|mts|cts|js|jsx|mjs|cjs)$/i.test(rel)
    ? "code: rows from the workspace's files or an upstream are repositories.<name>.map in pack.json (fields with value paths, list items a[0] and a[], only, matches, max_length, any; where; retires; only_latest), runs are job_kinds, the MCP tools are generated from the declarations (mcp)"
    : /\.md$/i.test(rel) ? "the customer guide's pages are pack.json guide.markdown (one page per ## heading)"
    : /\.sql$/i.test(rel) ? "rows live in the shell's tables: declare record_areas in pack.json"
    : /^assets\//.test(rel) ? "assets/ holds the landing page's images only (<name>.svg or .png, one folder deep) and their sources.json (mold_v0-164)"
    : /\.(svg|png)$/i.test(rel) ? "a landing page's image goes under assets/ (assets/<name>.svg or .png, mold_v0-164)"
    : "everything a declarative pack says is in its pack.json";
  return `a declarative pack (no entry, migrations or runner) is its pack.json alone, so this file is never read; ${say} (MOLD.md "Declared row maps")`;
}
/**
 * A declarative pack's images (mold_v0-164): the landing page's logos (src/landing.ts `logos`), under assets/, with the
 * sources.json that says where each came from. Data a loader never runs; gen-packs checks each one a page names.
 */
const PACK_ASSET = /^assets\/(?:[a-z0-9][a-z0-9-]{0,39}\/)?(?:[a-z0-9][a-z0-9-]{0,59}\.(?:svg|png)|sources\.json)$/;
const DATA_FILE = /\.(json|sql|md|txt|csv|ya?ml|html|css|svg|png|jpe?g|gif|webp|pdf)$/i;

// ---------- code: the import boundary ----------

const SPECIFIERS = /\b(?:import|export)\s+(?:type\s+)?(?:[^"'`;]*?\sfrom\s*)?["']([^"']+)["']|\bimport\s*\(\s*["']([^"']+)["']\s*\)|\brequire\s*\(\s*["']([^"']+)["']\s*\)/g;
const BANNED_CODE = [
  [/\basPlatform\b/, "asPlatform (leaves the workspace's scope)"],
  [/\b(SET|RESET)\s+(LOCAL\s+|SESSION\s+)?ROLE\b/i, "SET/RESET ROLE (leaves the tenant role)"],
  [/\bset_config\b/i, "set_config (changes the tenant setting)"],
  [/\b(?:app|octillion)\.org_id\b/, "the tenant setting (app.org_id, or its name before mold_v0-097)"],
  // mold_v0-259: who reads the workspace's records (the visibility policy's viewer); src/tenant-scope.ts sets it.
  [/\bapp\.viewer\b/, "the viewer setting (app.viewer: whose records the workspace's queries may see)"],
  // The record tables are the shell's record store's (mold_v0-057): a pack reaches records through ctx.records, which
  // checks fields, states and permissions; a raw query would write past them.
  [/\b(workspace_records|platform_records)\b/i, "the record tables (use ctx.records: it checks fields, states and permissions)"],
  [/\bSESSION\s+AUTHORIZATION\b/i, "SET SESSION AUTHORIZATION"],
  // Ways to load a module the import list below cannot see.
  [/\brequire\b/, "require (a pack is an ES module: use import)"],
  [/\bcreateRequire\b|\bgetBuiltinModule\b|\bprocess\s*(\.|\[)\s*["'`]?(binding|_linkedBinding|dlopen|mainModule)\b/, "a module loader outside import"],
  [/\beval\s*\(|\bFunction\s*\(|\bnew\s+Function\b|\bglobalThis\b|\bReflect\b|\bimport\.meta\.resolve\b/, "eval, Function, globalThis or Reflect"],
];
/** Every dynamic import must be a single string literal: import("…"). */
const DYNAMIC_IMPORT = /\bimport\s*\(/g;
const LITERAL_IMPORT = /^import\s*\(\s*(["'])[^"'`$]*\1\s*\)/;

const within = (dir, p) => { const r = path.relative(dir, p); return r === "" || (!r.startsWith("..") && !path.isAbsolute(r)); };

/**
 * The import boundary: server code everywhere but `runnerDir`, runner code under it (mold_v0-054). `host` (mold_v0-039)
 * is null for an ordinary pack, else { scriptsDir }: its server code may also import src/pack-host.ts and the server's
 * packages, and the files under scriptsDir are operator scripts, never loaded by the server.
 */
function checkCode(packDir, id, runnerDir, host = null) {
  const code = [];
  for (const e of walk(packDir)) {
    const where = `pack ${id}: ${posix(path.relative(packDir, e.p))}`;
    // A link could make a pack file be a shell module (or a runner file be server code): packs carry plain files only.
    if (e.link) fail(where, "a symbolic link: a pack carries plain files only");
    else if (e.dir) { if (path.basename(e.p) === "node_modules") fail(where, "a node_modules directory: a pack carries its own files only, never packages"); }
    else if (CODE_FILE.test(e.p)) code.push(e.p);
    // A host pack (mold_v0-039) may also carry its downloads (a .zip under public/) and Python data tools (never loaded by node).
    else if (!DATA_FILE.test(e.p) && !(host && ((/\.zip$/i.test(e.p) && within(path.join(packDir, "public"), e.p)) || /\.py$/i.test(e.p)))) fail(where, "a file a pack may not carry (code is .ts, .mts, .js or .mjs; data .json, .sql, .md, .txt, .csv, .yaml, .html, .css or an image)");
  }
  const scriptsDir = host?.scriptsDir ?? null;
  const isScript = (f) => scriptsDir !== null && within(scriptsDir, f);
  graphJobs.push({ packDir, id, runnerDir, code: code.filter((f) => !isScript(f)), host, scriptsDir });
  for (const file of code) {
    const where = `pack ${id}: ${posix(path.relative(packDir, file))}`;
    // A host pack's operator scripts (mold_v0-039) are run by hand with tsx, never loaded by the server: no import rule.
    if (isScript(file)) continue;
    const runner = runnerDir !== null && within(runnerDir, file);
    const src = readFileSync(file, "utf8");
    if (runner && !/\.m?js$/.test(file)) fail(where, "runner code runs with node as it is: a .js or .mjs file");
    for (const [re, what] of BANNED_CODE) if ((!host || runner || HOST_BANNED(re)) && re.test(src)) fail(where, `uses ${what}`);
    // Server code runs in the server's process: no process object at all, so it can neither read the server's
    // environment nor change the limits read from it (mold_v0-018, src/rate-limits.ts). Runner code has its own process.
    // A host pack's server code is the product's own (mold_v0-039) and reads its settings from the environment.
    if (!runner && !host && /\bprocess\b/.test(src)) fail(where, "uses process (server code may not read or change the server's environment)");
    for (const m of src.matchAll(DYNAMIC_IMPORT)) if (!LITERAL_IMPORT.test(src.slice(m.index))) fail(where, "a dynamic import of anything but one string literal");
    for (const m of src.matchAll(SPECIFIERS)) {
      const spec = m[1] ?? m[2] ?? m[3];
      if (runner) {
        if (spec.startsWith(".")) {
          if (!within(runnerDir, path.resolve(path.dirname(file), spec))) fail(where, `imports ${spec}: runner code may import its own runner files and node's built-ins only (never src/pack-api.ts, the pack's server code or the shell)`);
        } else if (!RUNNER_BARE.has(spec)) fail(where, `imports ${spec}: not allowed in runner code (allowed: ${[...RUNNER_BARE].join(", ")}, its own runner files)`);
        continue;
      }
      if (spec.startsWith(".")) {
        const raw = path.resolve(path.dirname(file), spec);
        const target = raw.replace(/\.js$/, ".ts");
        if (target === PACK_API) continue;
        if (host && target === PACK_HOST) continue;
        const inside = path.relative(packDir, target);
        if (inside.startsWith("..") || path.isAbsolute(inside)) fail(where, `imports ${spec}: a pack may import its own files and src/pack-api.ts only${host ? " (a host pack also src/pack-host.ts)" : ""}`);
        else if (runnerDir !== null && (within(runnerDir, raw) || within(runnerDir, target))) fail(where, `imports ${spec}: server code may not import the runner's code (it may start processes)`);
        else if (isScript(raw) || isScript(target)) fail(where, `imports ${spec}: server code may not import the pack's operator scripts`);
      } else if (host ? !hostBare(spec) : !ALLOWED_BARE.has(spec)) fail(where, host ? `imports ${spec}: a host pack's server code may import node's built-ins and the server's packages only` : `imports ${spec}: not allowed in a pack's server code (allowed: ${[...ALLOWED_BARE].join(", ")}, src/pack-api.ts, its own files${runnerDir !== null ? "; a run program that needs more goes under the pack's runner directory" : ""})`);
    }
  }
}

/**
 * The import graph, as a loader resolves it (esbuild, which tsx itself uses): every code file of the pack is an entry,
 * and every import it makes (static, re-export, dynamic) is resolved, extensionless and index files included. A file
 * outside the pack, a server file reaching the runner's code, a runner file reaching anything but its own runner files
 * and the built-ins it may use, or a package or built-in outside the lists is refused. The text checks above stay as a
 * second layer (computed imports, require, the scope-leaving words).
 */
const graphJobs = [];
async function checkGraphs() {
  if (!graphJobs.length) return;
  let esbuild;
  try { esbuild = createRequire(path.join(ROOT, "package.json"))("esbuild"); }
  catch { fail("packs", "checking the packs' imports needs esbuild (a dependency of tsx): run npm ci"); return; }
  for (const { packDir, id, runnerDir, code, host, scriptsDir } of graphJobs) {
    if (!code.length) continue;
    const API = "pack-api:", HOSTAPI = "pack-host:";
    const plugin = { name: "pack-boundary", setup(b) {
      b.onResolve({ filter: /.*/ }, (a) => {
        if (a.kind === "entry-point") return undefined;
        if (!a.path.startsWith(".") && !a.path.startsWith("/")) return { path: a.path, external: true };
        const abs = path.resolve(a.resolveDir, a.path);
        if (abs === PACK_API || abs.replace(/\.js$/, ".ts") === PACK_API) return { path: API, external: true };
        if (host && (abs === PACK_HOST || abs.replace(/\.js$/, ".ts") === PACK_HOST)) return { path: HOSTAPI, external: true };
        return undefined;
      });
    } };
    let meta;
    try {
      const r = await esbuild.build({ entryPoints: code, bundle: true, write: false, metafile: true, platform: "node", format: "esm", outdir: path.join(tmpdir(), "gen-packs-graph"),
        absWorkingDir: packDir, logLevel: "silent", plugins: [plugin], loader: { ".json": "json" } });
      meta = r.metafile;
    } catch (e) {
      const first = e?.errors?.[0];
      fail(`pack ${id}`, `its code does not resolve: ${first ? `${first.location?.file ?? ""}: ${first.text}` : String(e?.message ?? e).slice(0, 300)}`);
      continue;
    }
    for (const [input, info] of Object.entries(meta.inputs)) {
      const file = path.resolve(packDir, input);
      const where = `pack ${id}: ${posix(input)}`;
      if (!within(packDir, file)) { fail(where, "a file outside the pack is loaded: a pack may import its own files and src/pack-api.ts only"); continue; }
      if (scriptsDir !== null && within(scriptsDir, file)) { fail(where, "the pack's operator scripts are loaded by its server code: server code may not import them"); continue; }
      const runner = runnerDir !== null && within(runnerDir, file);
      for (const imp of info.imports ?? []) {
        const target = imp.external ? null : path.resolve(packDir, imp.path);
        if (runner) {
          if (imp.path === API && imp.external) fail(where, "imports src/pack-api.ts: runner code may import its own runner files and node's built-ins only");
          else if (imp.external && !RUNNER_BARE.has(imp.path)) fail(where, `imports ${imp.path}: not allowed in runner code`);
          else if (target && !within(runnerDir, target)) fail(where, `imports ${posix(imp.path)}: runner code may import its own runner files and node's built-ins only (never src/pack-api.ts, the pack's server code or the shell)`);
        } else {
          if (imp.external && imp.path !== API && !(host && imp.path === HOSTAPI) && !(host ? hostBare(imp.path) : ALLOWED_BARE.has(imp.path))) fail(where, `imports ${imp.path}: not allowed in a pack's server code`);
          else if (target && runnerDir !== null && within(runnerDir, target)) fail(where, `imports ${posix(imp.path)}: server code may not import the runner's code (it may start processes)`);
          else if (target && !within(packDir, target)) fail(where, `imports ${posix(imp.path)}: a pack may import its own files and src/pack-api.ts only`);
        }
      }
    }
  }
}

// ---------- SQL: names, statements, row-level security ----------

/**
 * Lex a migration the way Postgres does, so nothing can hide from the checks below: -- and (nested) block comments
 * become a space, the text inside '…' and "…" is kept for the statement checks but blanked for the banned-word scan
 * (so a quote can neither hide a comment marker nor carry a banned word). Escape-string (E'…'), Unicode (U&'…') and
 * dollar quoting are refused outright. Returns null (and records why) when the text cannot be lexed safely.
 */
function lex(sql, where, host = false) {
  let code = "", blank = "", i = 0;
  const n = sql.length;
  while (i < n) {
    const ch = sql[i], next = sql[i + 1];
    if (ch === "-" && next === "-") { while (i < n && sql[i] !== "\n") i++; code += " "; blank += " "; continue; }
    if (ch === "/" && next === "*") {
      let depth = 0;
      do {
        if (sql[i] === "/" && sql[i + 1] === "*") { depth++; i += 2; }
        else if (sql[i] === "*" && sql[i + 1] === "/") { depth--; i += 2; }
        else i++;
      } while (depth > 0 && i < n);
      if (depth > 0) { fail(where, "an unterminated /* comment"); return null; }
      code += " "; blank += " "; continue;
    }
    if (ch === "$" && /^\$[a-z_0-9]*\$/i.test(sql.slice(i)) && !/[a-z0-9_$]/i.test(sql[i - 1] ?? "")) {
      // A host pack's schema (mold_v0-049) carries DO blocks and its declared functions: the body stays in the text the
      // banned-word scan reads (so nothing banned hides in it) and is one opaque token for the statement checks.
      if (!host) { fail(where, "uses dollar-quoted bodies (DO blocks, functions): not allowed in a pack migration"); return null; }
      const tag = /^\$[a-z_0-9]*\$/i.exec(sql.slice(i))[0];
      const end = sql.indexOf(tag, i + tag.length);
      if (end < 0) { fail(where, `an unterminated ${tag} body`); return null; }
      code += `${tag} BODY ${tag}`; blank += ` ${sql.slice(i + tag.length, end)} `; i = end + tag.length; continue;
    }
    if (ch === "'" || ch === '"') {
      // E'…' interprets backslash escapes (E'\'' is a quote inside the string); U&'…' has escapes too: refuse both.
      if (ch === "'" && /(^|[^a-z0-9_$])(e|u&)$/i.test(sql.slice(Math.max(0, i - 3), i))) {
        fail(where, "escape (E'…') and Unicode (U&'…') strings are not allowed in a pack migration"); return null;
      }
      let j = i + 1, body = "";
      for (;;) {
        if (j >= n) { fail(where, `an unterminated ${ch} quote`); return null; }
        if (sql[j] === ch) { if (sql[j + 1] === ch) { body += ch + ch; j += 2; continue; } break; }
        body += sql[j++];
      }
      code += ch + body + ch; blank += ch + " ".repeat(body.length) + ch; i = j + 1; continue;
    }
    code += ch; blank += ch; i++;
  }
  return { code, blank };
}

/** Statements split on ; outside quotes, from lexed text (comments already gone). */
function statements(code) {
  const out = [];
  let cur = "", q = null;
  for (const ch of code) {
    if (q) { cur += ch; if (ch === q) q = null; continue; }
    if (ch === "'" || ch === '"') { q = ch; cur += ch; continue; }
    if (ch === ";") { if (cur.trim()) out.push(cur.trim()); cur = ""; continue; }
    cur += ch;
  }
  if (cur.trim()) out.push(cur.trim());
  return out.map((x) => x.replace(/\s+/g, " "));
}

const BANNED_SQL = [
  [/\$[a-z_0-9]*\$/i, "dollar-quoted bodies (DO blocks, functions)"],
  [/\bGRANT\b/i, "GRANT"], [/\bREVOKE\b/i, "REVOKE"],
  [/\bPOLICY\b/i, "policies (the shell's helpers write them)"],
  [/\b(SET|RESET)\s+(LOCAL\s+|SESSION\s+)?ROLE\b/i, "SET/RESET ROLE"], [/\bSESSION\s+AUTHORIZATION\b/i, "SESSION AUTHORIZATION"],
  [/\bSECURITY\s+DEFINER\b/i, "SECURITY DEFINER"], [/\bset_config\b/i, "set_config"],
  [/\bDISABLE\s+ROW\s+LEVEL\s+SECURITY\b/i, "DISABLE ROW LEVEL SECURITY"], [/\bNO\s+FORCE\s+ROW\s+LEVEL\b/i, "NO FORCE ROW LEVEL SECURITY"],
  [/\bOWNER\s+TO\b/i, "OWNER TO"], [/\bINHERITS\b/i, "INHERITS"], [/\bPARTITION\s+OF\b/i, "PARTITION OF"],
];

/**
 * A host pack's schema (mold_v0-049) may grant, revoke, write policies and run DO blocks on its own tables (the database
 * holds it to that: src/migrate.ts securitySnapshot); never the rest of BANNED_SQL, nor objects that act outside a table.
 */
const HOST_ALLOWED = new Set(["GRANT", "REVOKE", "policies (the shell's helpers write them)", "dollar-quoted bodies (DO blocks, functions)"]);
const HOST_BANNED_SQL = [
  [/\b(CREATE|ALTER|DROP)\s+(ROLE|USER|GROUP)\b/i, "roles"], [/\bDEFAULT\s+PRIVILEGES\b/i, "default privileges"],
  [/\b(CREATE|ALTER)\s+(OR\s+REPLACE\s+)?(TRIGGER|RULE|VIEW|EXTENSION|EVENT\s+TRIGGER|PUBLICATION|SCHEMA|AGGREGATE|OPERATOR|CAST)\b/i, "triggers, rules, views, extensions, schemas or operators"],
  [/\bLANGUAGE\s+(c|internal|plpython\w*|plperl\w*|pltcl\w*)\b/i, "an untrusted function language"],
  [/\bCOPY\b/i, "COPY"], [/\bpg_read_|\blo_import\b|\blo_export\b|\bdblink\b/i, "server file or connection functions"],
];

const NAME = String.raw`"?([a-z_][a-z0-9_]*)"?`;
const unq = (s) => s.replace(/"/g, "").toLowerCase();

function checkMigrations(dir, id, where, schema = null) {
  const files = readdirSync(dir).filter((f) => f.endsWith(".sql")).sort();
  const prefix = `${id}_`;
  // A host pack's declared tables (mold_v0-049) are its own too, under their names.
  const declared = new Set(schema?.tables ?? []);
  const fns = new Set(schema?.functions ?? []);
  const own = (t) => { const n = unq(t).replace(/^public\./, ""); return n.startsWith(prefix) || declared.has(n); };
  const createdNames = new Set();
  const definedFns = new Set();
  const created = []; // [table, file]
  const secured = new Map(); // table -> "tenant" | "private"
  const order = [];
  files.forEach((f, i) => {
    const m = MIGRATION.exec(f);
    if (!m) return fail(`${where}/${f}`, "name it NNNN_lowercase_words.sql");
    if (Number(m[1]) !== i + 1) fail(`${where}/${f}`, `expected version ${String(i + 1).padStart(4, "0")} (no gaps or duplicates)`);
    const sql = readFileSync(path.join(dir, f), "utf8");
    const lexed = lex(sql, `${where}/${f}`, !!schema);
    if (!lexed) return;
    for (const [re, what] of BANNED_SQL) if (re.test(lexed.blank) && !(schema && HOST_ALLOWED.has(what))) fail(`${where}/${f}`, `uses ${what}: not allowed in a pack migration`);
    if (schema) for (const [re, what] of HOST_BANNED_SQL) if (re.test(lexed.blank)) fail(`${where}/${f}`, `uses ${what}: not allowed in a pack migration`);
    for (const st of statements(lexed.code)) {
      const at = `${where}/${f}: ${st.slice(0, 80)}`;
      let x;
      if (schema && /^DO (\$[a-z_0-9]*\$) BODY \1$/i.test(st)) continue; // checked in the database (src/migrate.ts)
      if (schema && (x = new RegExp(String.raw`^CREATE (?:OR REPLACE )?FUNCTION (?:public\.)?${NAME} ?\(`, "i").exec(st))) {
        if (!fns.has(unq(x[1]))) fail(at, `defines function ${unq(x[1])}, which pack.json host.schema.functions does not declare`);
        else definedFns.add(unq(x[1]));
        if (/\bSECURITY\s+DEFINER\b/i.test(st)) fail(at, "SECURITY DEFINER");
        continue;
      }
      if ((x = new RegExp(String.raw`^CREATE (?:UNLOGGED )?TABLE (?:IF NOT EXISTS )?(?:public\.)?${NAME} ?\((.*)\)$`, "i").exec(st))) {
        const t = unq(x[1]);
        if (!own(t)) { fail(at, `table ${t} must be named ${prefix}…${schema ? " or declared in pack.json host.schema.tables" : ""}`); continue; }
        createdNames.add(t);
        // A declared table is secured by the pack's own policies, which the database checks (src/migrate.ts).
        if (declared.has(t)) continue;
        created.push({ t, f, body: x[2], i: order.length });
        order.push({ kind: "create", t });
      } else if ((x = new RegExp(String.raw`^CREATE (?:UNIQUE )?INDEX (?:CONCURRENTLY )?(?:IF NOT EXISTS )?(?:${NAME} )?ON (?:ONLY )?(?:public\.)?${NAME}\b`, "i").exec(st))) {
        if (x[1] && !own(x[1]) && !declared.has(unq(x[2]))) fail(at, `index ${unq(x[1])} must be named ${prefix}…`);
        if (!own(x[2])) fail(at, `an index on ${unq(x[2])}, which is not this pack's table`);
      } else if ((x = new RegExp(String.raw`^ALTER TABLE (?:IF EXISTS )?(?:ONLY )?(?:public\.)?${NAME} (.*)$`, "i").exec(st))) {
        if (!own(x[1])) fail(at, `alters ${unq(x[1])}, which is not this pack's table`);
        if (/\bRENAME\s+TO\b/i.test(x[2])) fail(at, "renames a table: create the new one instead");
        // Only column and constraint changes: never INHERIT, ATTACH/DETACH PARTITION, OF, SET SCHEMA, rules, triggers.
        else if (!/^(ADD|DROP|ALTER|RENAME)\b/i.test(x[2]) || /\b(INHERIT|ATTACH|DETACH|OF|SCHEMA|RULE|TRIGGER|REPLICA|CLUSTER|TABLESPACE|LOGGED|UNLOGGED|ACCESS\s+METHOD|OIDS)\b/i.test(x[2].replace(/'[^']*'/g, "''")))
          fail(at, "ALTER TABLE may only add, drop, alter or rename columns and constraints");
      } else if ((x = new RegExp(String.raw`^DROP (TABLE|INDEX) (?:IF EXISTS )?(.*?)(?: CASCADE| RESTRICT)?$`, "i").exec(st))) {
        for (const n of x[2].split(",")) if (!own(n.trim())) fail(at, `drops ${unq(n.trim())}, which is not this pack's`);
        if (/CASCADE/i.test(st)) fail(at, "DROP … CASCADE can reach shell objects");
      } else if ((x = new RegExp(String.raw`^(?:INSERT INTO|UPDATE|DELETE FROM) (?:ONLY )?(?:public\.)?${NAME}\b`, "i").exec(st))) {
        if (!own(x[1])) fail(at, `writes ${unq(x[1])}, which is not this pack's table`);
      } else if ((x = /^COMMENT ON (TABLE|COLUMN|INDEX) (?:public\.)?("?)([a-z_][a-z0-9_]*)\2/i.exec(st))) {
        if (!own(x[3])) fail(at, `comments on ${unq(x[3])}, which is not this pack's`);
      } else if ((x = /^SELECT shell_pack_(tenant|private)_table\('([a-z_][a-z0-9_]*)'\)$/i.exec(st))) {
        const t = x[2].toLowerCase();
        if (!own(t)) fail(at, `secures ${t}, which is not this pack's table`);
        secured.set(t, x[1].toLowerCase());
        order.push({ kind: "secure", t, how: x[1].toLowerCase() });
      } else fail(at, "not a statement a pack migration may run (CREATE TABLE/INDEX, ALTER/DROP its own tables, seed rows, COMMENT, SELECT shell_pack_*_table)");
    }
  });
  // A declared table (mold_v0-049) must be one this pack's migrations create, and a declared function one they define.
  for (const t of declared) if (!createdNames.has(t)) fail(where, `pack.json host.schema.tables names ${t}, which no migration here creates`);
  for (const fn of fns) if (!definedFns.has(fn)) fail(where, `pack.json host.schema.functions names ${fn}, which no migration here defines`);
  // Every table created must be secured after its (last) creation, and a workspace table must carry org_id NOT NULL.
  for (const c of created) {
    const later = order.slice(c.i + 1).find((o) => o.t === c.t);
    if (!later || later.kind !== "secure")
      fail(`${where}/${c.f}`, `table ${c.t} has no row-level security: add SELECT shell_pack_tenant_table('${c.t}') (a workspace table) or shell_pack_private_table('${c.t}') (no tenant access) after it`);
    // Deleting a workspace is one DELETE of its organizations row (src/tenancy.ts): its pack rows must go with it.
    else if (later.how === "tenant" && !/(^|,)\s*org_id\s+(INT|INTEGER|BIGINT)\b[^,]*\bNOT NULL\b[^,]*\bREFERENCES\s+organizations\b[^,]*\bON DELETE CASCADE\b/i.test(c.body))
      fail(`${where}/${c.f}`, `workspace table ${c.t} needs org_id INT NOT NULL REFERENCES organizations (id) ON DELETE CASCADE`);
  }
  return files.length;
}

// ---------- packs ----------

/**
 * pack.json host.schema (mold_v0-049), or null. Only a host pack of this build may declare one; its tables are not the
 * shell's (checked once the shell's tables are known, below) and its names are plain identifiers.
 */
function hostSchemaOf(m, dirName, where) {
  const sc = m?.host && typeof m.host === "object" ? m.host.schema : undefined;
  if (sc === undefined) return null;
  const IDENT = /^[a-z][a-z0-9_]{1,62}$/;
  if (!HOST_PACKS.has(dirName)) { fail(where, "host.schema: only a host pack of this build may declare its own tables"); return null; }
  if (!sc || typeof sc !== "object" || Array.isArray(sc)) { fail(where, "host.schema must be an object {tables, functions?, adopts?}"); return null; }
  for (const k of Object.keys(sc)) if (!["tables", "functions", "adopts", "platform_read", "references", "labels", "split"].includes(k)) fail(where, `host.schema: unknown field ${k}`);
  const list = (v, what) => Array.isArray(v) && v.every((x) => typeof x === "string" && IDENT.test(x)) && new Set(v).size === v.length ? v : (fail(where, `host.schema.${what} must be a list of distinct lowercase names`), []);
  const tables = list(sc.tables, "tables");
  if (!tables.length) fail(where, "host.schema.tables names no table");
  const functions = sc.functions === undefined ? [] : list(sc.functions, "functions");
  for (const fn of functions) if (fn.startsWith("shell_pack_")) fail(where, `host.schema.functions: ${fn} is the shell's`);
  const platformRead = sc.platform_read === undefined ? [] : list(sc.platform_read, "platform_read");
  for (const t of platformRead) if (!tables.includes(t)) fail(where, `host.schema.platform_read: ${t} is not one of host.schema.tables`);
  const adopts = {};
  if (sc.adopts !== undefined) {
    if (!sc.adopts || typeof sc.adopts !== "object" || Array.isArray(sc.adopts)) fail(where, "host.schema.adopts must be an object of pack migration -> shell migration");
    else for (const [k, v] of Object.entries(sc.adopts)) {
      if (!/^\d{4}_[a-z0-9_]+$/.test(k) || typeof v !== "string" || !/^\d{4}_[a-z0-9_]+$/.test(v)) fail(where, `host.schema.adopts.${k}: NNNN_name -> NNNN_name (file names without .sql)`);
      else adopts[k] = v;
    }
  }
  const references = {};
  if (sc.references !== undefined) {
    if (!sc.references || typeof sc.references !== "object" || Array.isArray(sc.references)) fail(where, "host.schema.references must be an object of shell table.column -> its table");
    else for (const [k, v] of Object.entries(sc.references)) {
      if (!/^[a-z][a-z0-9_]{1,62}\.[a-z][a-z0-9_]{1,62}$/.test(k) || typeof v !== "string" || !tables.includes(v)) fail(where, `host.schema.references.${k}: a shell table.column -> one of host.schema.tables`);
      else references[k] = v;
    }
  }
  // Its migrations rewritten when tables they made became the shell's (mold_v0-142, mold_v0-143): file name -> the
  // earlier file's sha256, or each earlier version's (a list).
  const split = {};
  if (sc.split !== undefined) {
    if (!sc.split || typeof sc.split !== "object" || Array.isArray(sc.split)) fail(where, "host.schema.split must be an object of pack migration -> its earlier checksum (sha256), or a list of them");
    else for (const [k, v] of Object.entries(sc.split)) {
      const sums = typeof v === "string" ? [v] : v;
      if (!/^\d{4}_[a-z0-9_]+$/.test(k) || !Array.isArray(sums) || !sums.length || !sums.every((x) => typeof x === "string" && /^[0-9a-f]{64}$/.test(x)) || new Set(sums).size !== sums.length)
        fail(where, `host.schema.split.${k}: NNNN_name -> the earlier file's sha256 (64 hex), or a list of distinct ones`);
      else split[k] = v;
    }
  }
  // Each table's label in the product's words (mold_v0-141: the Storage page's names for them, src/host-tables.ts
  // hostTableLabel), apart from the schema: words, not storage.
  const labels = {};
  if (sc.labels !== undefined) {
    if (!sc.labels || typeof sc.labels !== "object" || Array.isArray(sc.labels)) fail(where, "host.schema.labels must be an object of table -> label");
    else for (const [k, v] of Object.entries(sc.labels)) {
      if (!tables.includes(k)) fail(where, `host.schema.labels.${k}: not one of host.schema.tables`);
      else if (typeof v !== "string" || !v.trim() || v.length > 60 || /[<>{}"`\\\r\n]/.test(v)) fail(where, `host.schema.labels.${k}: a label of 1 to 60 characters, no markup, braces, quotes or line breaks`);
      else labels[k] = v.trim();
    }
  }
  hostTableLabels.push(...Object.entries(labels));
  return { tables, functions, adopts, platform_read: platformRead, references, ...(Object.keys(split).length ? { split } : {}) };
}
/** The host packs' table labels (host.schema.labels, mold_v0-141), in pack order. */
const hostTableLabels = [];

function loadPack(dirName) {
  const dir = path.join(PACKS_DIR, dirName);
  const where = `packs/${dirName}/pack.json`;
  const file = path.join(dir, "pack.json");
  if (!existsSync(file)) return null;
  const m = readJson(file, where);
  if (!m || typeof m !== "object" || Array.isArray(m)) { if (m) fail(where, "must be an object"); return null; }
  for (const k of Object.keys(m)) if (!MANIFEST_KEYS.has(k)) fail(where, `unknown field ${k}`);
  if (typeof m.id !== "string" || !ID.test(m.id)) fail(where, "id: 2-31 lowercase letters, digits or _, starting with a letter");
  else if (m.id !== dirName) fail(where, `id ${m.id} must be the directory's name (${dirName})`);
  const id = m.id;
  if (typeof m.name !== "string" || !m.name.trim()) fail(where, "name is required");
  if (typeof m.version !== "string" || !m.version.trim()) fail(where, "version is required");
  // The code entry is optional (mold_v0-057): a pack.json alone is a whole pack. Without `entry`, index.ts is the entry
  // when there is one (as before), else the pack has no code entry and its definition is its declarations.
  const entry = m.entry ?? (existsSync(path.join(dir, "index.ts")) ? "index.ts" : null);
  if (entry !== null && (typeof entry !== "string" || !/^[a-z0-9_\-/]+\.ts$/i.test(entry) || entry.includes(".."))) fail(where, "entry must be a .ts file inside the pack");
  else if (entry !== null && !existsSync(path.join(dir, entry))) fail(where, `entry ${entry} does not exist`);
  // A host pack's schema (mold_v0-049): its tables under their own names, its functions, the migrations it adopts.
  const schema = hostSchemaOf(m, dirName, where);
  let migrations = null;
  if (m.migrations !== undefined) {
    if (typeof m.migrations !== "string" || !/^[a-z0-9_\-/]+$/i.test(m.migrations) || m.migrations.includes("..")) fail(where, "migrations must be a directory inside the pack");
    else if (!existsSync(path.join(dir, m.migrations)) || !statSync(path.join(dir, m.migrations)).isDirectory()) fail(where, `migrations directory ${m.migrations} does not exist`);
    else if (checkMigrations(path.join(dir, m.migrations), id, `packs/${dirName}/${m.migrations}`, schema) === 0) fail(where, `migrations directory ${m.migrations} has no .sql files`);
    else migrations = m.migrations;
  }
  if (schema) {
    if (!migrations) fail(where, "host.schema needs the pack's migrations (pack.json migrations), which create those tables");
    else {
      for (const [mine, shell] of Object.entries(schema.adopts ?? {}))
        if (!existsSync(path.join(dir, m.migrations, `${mine}.sql`))) fail(where, `host.schema.adopts names ${mine}, which is not one of its migrations`);
        else if (!existsSync(path.join(ROOT, "sql", "migrations", `${shell}.sql`))) fail(where, `host.schema.adopts maps ${mine} to ${shell}, which is not a shell migration`);
      for (const mine of Object.keys(schema.split ?? {}))
        if (!existsSync(path.join(dir, m.migrations, `${mine}.sql`))) fail(where, `host.schema.split names ${mine}, which is not one of its migrations`);
    }
  }
  const pages = [];
  if (m.pages !== undefined && !Array.isArray(m.pages)) fail(where, "pages must be a list");
  const seen = new Set();
  for (const [i, pg] of (Array.isArray(m.pages) ? m.pages : []).entries()) {
    const at = `${where} pages[${i}]`;
    if (!pg || typeof pg !== "object") { fail(at, "must be an object"); continue; }
    for (const k of Object.keys(pg)) if (!PAGE_KEYS.has(k)) fail(at, `unknown field ${k}`);
    if (typeof pg.id !== "string" || !PAGE_ID.test(pg.id)) fail(at, "id: lowercase letters, digits and -");
    if (pg.area !== "app" && pg.area !== "admin") fail(at, 'area must be "app" (a workspace\'s people) or "admin" (platform staff)');
    if (typeof pg.title !== "string" || !pg.title.trim()) fail(at, "title is required");
    if (typeof pg.data !== "string" || !DATA_PATH.test(pg.data)) fail(at, "data must be a path under the pack's own API, starting with /");
    if (pg.columns !== undefined && (!Array.isArray(pg.columns) || pg.columns.some((c) => !c || typeof c.key !== "string" || typeof c.label !== "string")))
      fail(at, "columns must be a list of {key, label}");
    for (const k of ["description", "nav_group", "icon"]) if (pg[k] !== undefined && typeof pg[k] !== "string") fail(at, `${k} must be text`);
    const key = `${pg.area} ${pg.id}`;
    if (seen.has(key)) fail(at, `page ${pg.id} is declared twice in ${pg.area}`);
    seen.add(key);
    pages.push({ pack: id, id: pg.id, area: pg.area, title: pg.title, description: pg.description ?? null, data: pg.data,
      columns: pg.columns ?? [], nav_group: pg.nav_group ?? m.name, icon: pg.icon ?? null });
  }
  const words = {};
  if (m.words !== undefined) {
    if (!m.words || typeof m.words !== "object" || Array.isArray(m.words)) fail(where, "words must be an object of shell word -> the pack's word");
    else for (const [k, v] of Object.entries(m.words)) {
      if (!/^[a-z][a-z_]{1,30}$/.test(k) || typeof v !== "string" || !v.trim() || v.length > 40) fail(where, `words.${k}: a lowercase shell word mapped to a word of up to 40 characters`);
      else words[k] = v;
    }
  }
  // The runner directory (mold_v0-054): a job kind's programs, held to the runner rules instead of the server's.
  let runnerDir = null;
  if (m.runner !== undefined) {
    if (typeof m.runner !== "string" || !/^[a-z0-9_\-/]+$/i.test(m.runner) || m.runner.includes("..") || m.runner.startsWith("/")) fail(where, "runner must be a directory inside the pack");
    else if (!existsSync(path.join(dir, m.runner)) || !statSync(path.join(dir, m.runner)).isDirectory()) fail(where, `runner directory ${m.runner} does not exist`);
    else {
      runnerDir = path.join(dir, m.runner);
      if (runnerDir === path.resolve(dir)) fail(where, "runner must be a directory under the pack, not the pack itself");
      if (typeof entry === "string" && within(runnerDir, path.join(dir, entry))) fail(where, `entry ${entry} is inside the runner directory: the server's entry is server code`);
      if (typeof m.migrations === "string" && within(runnerDir, path.join(dir, m.migrations))) fail(where, "migrations may not be inside the runner directory");
    }
  }
  // A host pack (mold_v0-039): `host` names its server entry (defineHost, src/host.ts), optionally its operator scripts'
  // directory and the profile it brings (under the build's profile.json). Only a pack profile.json lists in host_packs.
  let host = null;
  if (m.host !== undefined) {
    const h = m.host;
    const HOST_KEYS = new Set(["entry", "scripts", "profile", "schema"]);
    if (!h || typeof h !== "object" || Array.isArray(h)) fail(where, "host must be an object {entry, scripts?, profile?}");
    else {
      for (const k of Object.keys(h)) if (!HOST_KEYS.has(k)) fail(where, `host: unknown field ${k}`);
      if (!HOST_PACKS.has(dirName)) fail(where, `host: pack ${dirName} is not a host pack of this build (profile.json host_packs does not list it)`);
      if (typeof h.entry !== "string" || !/^[a-z0-9_\-/]+\.ts$/i.test(h.entry) || h.entry.includes("..")) fail(where, "host.entry must be a .ts file inside the pack");
      else if (!existsSync(path.join(dir, h.entry))) fail(where, `host.entry ${h.entry} does not exist`);
      let scriptsDir = null;
      if (h.scripts !== undefined) {
        if (typeof h.scripts !== "string" || !/^[a-z0-9_\-/]+$/i.test(h.scripts) || h.scripts.includes("..")) fail(where, "host.scripts must be a directory inside the pack");
        else if (!existsSync(path.join(dir, h.scripts))) fail(where, `host.scripts directory ${h.scripts} does not exist`);
        else scriptsDir = path.join(dir, h.scripts);
      }
      if (scriptsDir && typeof h.entry === "string" && within(scriptsDir, path.join(dir, h.entry))) fail(where, "host.entry may not be inside host.scripts");
      if (h.profile !== undefined && (!h.profile || typeof h.profile !== "object" || Array.isArray(h.profile))) fail(where, "host.profile must be an object of profile fields");
      host = { entry: typeof h.entry === "string" ? h.entry : null, scriptsDir, profile: h.profile ?? null };
    }
  }
  if (id && ID.test(id)) checkCode(dir, id, runnerDir, host ? { scriptsDir: host.scriptsDir } : null);
  // A pack with no entry is its pack.json alone (mold_v0-057): server code it carries would never load, so say so (a
  // host pack's server code loads from its host entry). A declarative pack (mold_v0-124: no entry, migrations or runner)
  // holds nothing but its pack.json: nothing else of it is ever read, so any other file is refused, naming the
  // declaration that says it instead.
  const declarative = entry === null && !host && m.migrations === undefined && m.runner === undefined;
  if (entry === null && !host) for (const e of walk(dir)) {
    if (e.dir) continue;
    const rel = posix(path.relative(dir, e.p));
    if (declarative) { if (rel !== "pack.json" && !PACK_ASSET.test(rel)) fail(where, `${rel}: ${declarativeOnly(rel)}`); }
    else if (!e.link && CODE_FILE.test(e.p) && !(runnerDir !== null && within(runnerDir, e.p)))
      fail(where, `${rel} is server code but the pack has no entry (name it in pack.json \`entry\`, or move a run program under \`runner\`)`);
  }
  if (host && entry !== null && entry === host.entry) fail(where, "host.entry and entry must be different files (definePack and defineHost)");
  // Its upstream pin (mold_v0-050), checked with the rest of pack.json below (src/pack-manifest.ts): the source offer's.
  const upstream = m.upstream && typeof m.upstream === "object" && !Array.isArray(m.upstream) ? m.upstream : null;
  // The customer guide's own pages (mold_v0-106, src/pack-guide.ts): inline in pack.json (guide.markdown; guide.dir is gone,
  // mold_v0-124), checked below. A host pack's is the whole guide (mold_v0-139; it was its code, web/src/packs/<id>/guide.ts):
  // nothing is generated beside it, so `generated` says nothing there.
  // A config pack (mold_v0-145): pack.json engine.pack names its engine, a host pack of this build whose code runs it.
  const eng = m.engine !== undefined && m.engine && typeof m.engine === "object" && !Array.isArray(m.engine) ? m.engine : null;
  if (m.engine !== undefined && !eng) fail(where, "engine must be an object");
  for (const k of Object.keys(eng ?? {})) if (!ENGINE_KEYS.has(k)) fail(where, `engine: unknown field ${k} (known: ${[...ENGINE_KEYS].join(", ")})`);
  const engineOf = eng && eng.pack !== undefined ? eng.pack : null;
  if (engineOf !== null) {
    if (typeof engineOf !== "string" || !ID.test(engineOf) || engineOf === dirName) fail(where, "engine.pack: the id of the engine pack this pack configures (another pack of this build, a host pack)");
    if (host || entry !== null || m.migrations !== undefined || m.runner !== undefined)
      fail(where, "engine.pack: a pack that names its engine is config only (no host, entry, migrations or runner): the engine pack carries the code");
  } else for (const k of ["profile", "labels", "migrations_recorded_as"])
    if (eng?.[k] !== undefined) fail(where, `engine.${k}: only a config pack (engine.pack) says it; a host pack says it in ${k === "profile" ? "host.profile" : k === "labels" ? "host.schema.labels" : "nothing (its migrations are recorded under its own id)"}`);
  if ((host || engineOf !== null) && m.guide && typeof m.guide === "object" && m.guide.generated !== undefined)
    fail(where, "guide.generated: a host pack's guide is the whole guide (its pages, its MCP tools page): nothing is generated beside it");
  // Its staff docs are pack.json staff_docs (mold_v0-139), not files: packs/<id>/docs/*.md is no longer read.
  if (host && existsSync(path.join(dir, "docs"))) for (const e of walk(path.join(dir, "docs")))
    if (!e.dir && /\.md$/i.test(e.p)) fail(where, `${posix(path.relative(dir, e.p))}: staff docs are pack.json staff_docs [{ path, title, markdown }] (mold_v0-139): this file is never read`);
  // A host pack's engine settings (mold_v0-137): read by its own code only (src/pack-host.ts engineConfig), so only a
  // host pack may have them; their shape is checked below (src/pack-manifest.ts) and against the host entry's schema when
  // the server starts (src/host.ts registerHosts).
  if (eng && !host && engineOf === null) fail(where, "engine: only a host pack's own code reads engine.config (a declarative pack says everything in its declarations, or names the engine pack it configures: engine.pack)");
  const engineConfig = (host || engineOf !== null) && eng?.config && typeof eng.config === "object" && !Array.isArray(eng.config) ? eng.config : null;
  if (eng && eng.config !== undefined && !engineConfig) fail(where, "engine.config must be an object");
  return { id, dir, json: m, host, schema, engineConfig, engineOf: typeof engineOf === "string" ? engineOf : null, migrationsDir: migrations && posix(path.relative(ROOT, path.join(dir, migrations))), manifest: { id, name: m.name, version: m.version, entry, migrations, words, dir: posix(path.relative(ROOT, dir)), ...(upstream ? { upstream } : {}) }, pages };
}

// ---------- a host pack's console and orchestrator code (mold_v0-039) ----------

const WEB_PACKS = path.join(ROOT, "web", "src", "packs");
const ORCH_PACKS = path.join(ROOT, "orchestrator", "packs");
const WEB_DEPS = (() => { try { const j = JSON.parse(readFileSync(path.join(ROOT, "web", "package.json"), "utf8")); return new Set([...Object.keys(j.dependencies ?? {}), ...Object.keys(j.devDependencies ?? {})]); } catch { return new Set(); } })();
const ORCH_DEPS = (() => { try { const j = JSON.parse(readFileSync(path.join(ROOT, "orchestrator", "package.json"), "utf8")); return new Set([...Object.keys(j.dependencies ?? {}), ...Object.keys(j.devDependencies ?? {})]); } catch { return new Set(); } })();
const ORCH_LOCKED = (() => { try { return new Set(Object.keys(JSON.parse(readFileSync(path.join(ROOT, "orchestrator", "package-lock.json"), "utf8")).packages ?? {}).filter((k) => k.startsWith("node_modules/")).map((k) => k.slice("node_modules/".length))); } catch { return new Set(); } })();
/** The console's shared code a host pack's pages may import (never another pack's pages, never the shell's own pages). */
const WEB_SHARED = /^@\/(components|lib|hooks|types|config|features|styles|constants)(\/|$)/;
const WEB_FILE = /\.(ts|tsx|css|json|md|svg|png|jpe?g|webp|gif|txt)$/i;
const ORCH_FILE = /\.(ts|mts|js|mjs|json|md|txt|ya?ml|sh|toml|py|go|rs|java|kt|xml|gradle|properties|html|css|tsx|jsx|dart|swift|cmake|cpp|hpp|h|c|lock|gitignore|env|example)$|(^|\/)(Dockerfile|Makefile|CMakeLists\.txt|Cargo\.toml|go\.mod|go\.sum|Gemfile|Podfile|gradlew|\.gitignore|\.env\.example)$/i;
function checkSideCode(base, kind, ids) {
  if (!existsSync(base)) return [];
  const found = [];
  for (const e of readdirSync(base, { withFileTypes: true })) {
    if (e.name === "README.md" || (kind === "orchestrator" && e.name === "packs.generated.ts")) continue;
    const at = `${posix(path.relative(ROOT, base))}/${e.name}`;
    if (!e.isDirectory() || e.isSymbolicLink()) { fail(at, "only one directory per host pack lives here"); continue; }
    if (!ids.has(e.name)) { fail(at, `no host pack ${e.name} in this build (a pack's ${kind} code is a host pack's only)`); continue; }
    found.push(e.name);
    const own = path.join(base, e.name);
    for (const f of walk(own)) {
      const where = `${posix(path.relative(ROOT, f.p))}`;
      if (f.link) { fail(where, "a symbolic link: a pack carries plain files only"); continue; }
      if (f.dir) { if (path.basename(f.p) === "node_modules") fail(where, "a node_modules directory"); continue; }
      if (kind === "web" && !WEB_FILE.test(f.p)) { fail(where, "a file a pack's console code may not carry"); continue; }
      if (!/\.(ts|tsx|mts|js|mjs)$/.test(f.p)) continue;
      // An orchestrator pack's starter workspaces (workspaces/: projects agents work in) and its tests (test/: run by hand,
      // never uploaded to a sandbox, orchestrator/deploy/boat-lib.ts) are never loaded by the orchestrator.
      if (kind === "orchestrator" && (within(path.join(own, "workspaces"), f.p) || within(path.join(own, "test"), f.p))) continue;
      const src = readFileSync(f.p, "utf8");
      if (/\beval\s*\(|\bnew\s+Function\b|\bcreateRequire\b/.test(src)) fail(where, "uses eval, Function or createRequire");
      if (kind === "web" && /process\.env\.(?!NEXT_PUBLIC_|NODE_ENV\b)/.test(src)) fail(where, "reads the server's environment (a console page may read NEXT_PUBLIC_ names only)");
      for (const m of src.matchAll(SPECIFIERS)) {
        const spec = m[1] ?? m[2] ?? m[3];
        if (spec.startsWith(".")) {
          const t = path.resolve(path.dirname(f.p), spec);
          if (kind === "web" && !within(own, t)) fail(where, `imports ${spec}: a console pack imports its own files, the console's shared code (@/components, @/lib, …) and packages only`);
          if (kind === "orchestrator" && !within(path.join(ROOT, "orchestrator"), t)) fail(where, `imports ${spec}: orchestrator code imports the orchestrator's own files only (never the server's src/)`);
          if (kind === "orchestrator" && within(ORCH_PACKS, t) && !within(own, t)) fail(where, `imports ${spec}: another pack's orchestrator code`);
        } else if (kind === "web" && spec.startsWith("@/")) {
          if (spec === `@/packs/${e.name}` || spec.startsWith(`@/packs/${e.name}/`)) continue;
          if (!WEB_SHARED.test(spec)) fail(where, `imports ${spec}: a console pack may import the console's shared code only (@/components, @/lib, @/hooks, @/types, @/config, @/features, @/styles)`);
        } else if (!spec.startsWith("node:") && !(kind === "web" ? WEB_DEPS : ORCH_DEPS).has(packageOf(spec))
          // The orchestrator's packages' own packages (Pi's model layer, installed with it: its package-lock) count as its packages.
          && !(kind === "orchestrator" && ORCH_LOCKED.has(packageOf(spec))))
          fail(where, `imports ${spec}: not a package of the ${kind === "web" ? "console" : "orchestrator"}`);
      }
    }
  }
  return found;
}

const packDirs = existsSync(PACKS_DIR) ? readdirSync(PACKS_DIR, { withFileTypes: true }).filter((e) => e.isDirectory()).map((e) => e.name).sort() : [];
const packs = [];
for (const d of packDirs) {
  if (!existsSync(path.join(PACKS_DIR, d, "pack.json"))) { fail(`packs/${d}`, "a pack directory needs a pack.json"); continue; }
  const p = loadPack(d);
  if (p) packs.push(p);
}
// ---------- config packs, folded into their engine (mold_v0-145) ----------
for (const c of packs.filter((p) => p.engineOf)) {
  const at = `packs/${c.id}/pack.json`;
  const e = packs.find((p) => p.id === c.engineOf);
  if (!e || !e.host) { fail(at, `engine.pack: ${c.engineOf} is not a host pack of this build${e ? "" : " (the app names its engine pack too, and its mold lets it be a host pack)"}`); continue; }
  const others = packs.filter((p) => p.engineOf === e.id && p !== c);
  if (others.length) { fail(at, `engine.pack: ${e.id} is configured by ${[c, ...others].map((p) => p.id).join(" and ")}: one config pack per engine`); continue; }
  const ew = `packs/${e.id}/pack.json`;
  // The engine's own pack.json says its code; every word, page and declaration is its config pack's.
  const own = Object.keys(e.json).filter((k) => !ENGINE_OWN_KEYS.has(k));
  if (own.length) fail(ew, `${own.join(", ")}: an engine pack (configured by ${c.id}) declares nothing of a product's: its config pack says it (engine.config, mcp, landing, ...)`);
  if (e.host.profile) fail(ew, `host.profile: an engine pack's profile is its config pack's engine.profile (${c.id})`);
  if (e.json.host?.schema?.labels !== undefined) fail(ew, `host.schema.labels: an engine pack's table labels are its config pack's engine.labels (${c.id})`);
  const eng = c.json.engine;
  if (eng.profile !== undefined && (!eng.profile || typeof eng.profile !== "object" || Array.isArray(eng.profile))) fail(at, "engine.profile must be an object of profile fields");
  // Its tables' labels, in the product's words (as host.schema.labels: hostSchemaOf).
  const labels = {};
  if (eng.labels !== undefined) {
    if (!eng.labels || typeof eng.labels !== "object" || Array.isArray(eng.labels)) fail(at, "engine.labels must be an object of table -> label");
    else for (const [k, v] of Object.entries(eng.labels)) {
      if (!(e.schema?.tables ?? []).includes(k)) fail(at, `engine.labels.${k}: not one of engine ${e.id}'s tables (host.schema.tables)`);
      else if (typeof v !== "string" || !v.trim() || v.length > 60 || /[<>{}"`\\\r\n]/.test(v)) fail(at, `engine.labels.${k}: a label of 1 to 60 characters, no markup, braces, quotes or line breaks`);
      else labels[k] = v.trim();
    }
  }
  hostTableLabels.push(...Object.entries(labels));
  // The id a database recorded the engine's migrations under before (its product's own host pack, whose files they were).
  let formerly = [];
  if (eng.migrations_recorded_as !== undefined) {
    const v = typeof eng.migrations_recorded_as === "string" ? [eng.migrations_recorded_as] : eng.migrations_recorded_as;
    if (!Array.isArray(v) || !v.length || !v.every((x) => typeof x === "string" && ID.test(x)) || new Set(v).size !== v.length)
      fail(at, "engine.migrations_recorded_as: the pack id (or a list of them) a database recorded the engine's migrations under before");
    else if (!e.migrationsDir) fail(at, `engine.migrations_recorded_as: engine ${e.id} has no migrations`);
    else for (const x of v) {
      if (x === e.id) fail(at, `engine.migrations_recorded_as: ${x} is the engine's own id`);
      else if (packs.some((p) => p.id === x && p !== c && p.migrationsDir)) fail(at, `engine.migrations_recorded_as: ${x} is a pack of this build with migrations of its own`);
      else formerly.push(x);
    }
  }
  // Folded: the engine's code (its host entry, scripts, migrations, schema) with everything its config pack says, in
  // the config pack's order (the engine's migrations and host where its description ends), under the engine's id.
  const folded = {};
  for (const [k, v] of Object.entries(c.json)) {
    if (k === "id") folded.id = e.id;
    else if (k === "engine") { if (c.engineConfig) folded.engine = { config: c.engineConfig }; }
    else folded[k] = v;
    if (k === "description" || (k === "version" && c.json.description === undefined)) {
      if (e.json.migrations !== undefined) folded.migrations = e.json.migrations;
      folded.host = { ...e.json.host, ...(eng.profile ? { profile: eng.profile } : {}),
        ...(e.json.host.schema ? { schema: { ...e.json.host.schema, ...(Object.keys(labels).length ? { labels } : {}) } } : {}) };
    }
  }
  e.json = folded;
  e.host = { ...e.host, profile: eng.profile && typeof eng.profile === "object" && !Array.isArray(eng.profile) ? eng.profile : null };
  e.engineConfig = c.engineConfig;
  e.formerly = formerly;
  e.configPack = c.id;
  e.manifest = { ...e.manifest, name: c.manifest.name, version: c.manifest.version, words: c.manifest.words };
  e.pages = c.pages.map((pg) => ({ ...pg, pack: e.id }));
  packs.splice(packs.indexOf(c), 1);
}
const hostIds = new Set(packs.filter((p) => p.host).map((p) => p.id));
const webPacks = !opt("--packs") ? checkSideCode(WEB_PACKS, "web", hostIds) : [];
const orchPacks = !opt("--packs") ? checkSideCode(ORCH_PACKS, "orchestrator", hostIds) : [];
for (const id of webPacks) if (!existsSync(path.join(WEB_PACKS, id, "index.ts"))) fail(`web/src/packs/${id}`, "a console pack's entry is index.ts (its pages, nav and landing)");
// A host pack's customer guide is its pack.json guide (mold_v0-139): guide.ts is no longer read.
for (const id of webPacks) if (existsSync(path.join(WEB_PACKS, id, "guide.ts"))) fail(`web/src/packs/${id}/guide.ts`, "the customer guide is pack.json guide (mold_v0-139): markdown (one page per ## heading), groups, and tool_groups for the MCP tools page; this file is never read");
// Its sidebar entries, the shell components it serves and its sign-up subtitle are config (mold_v0-140): nav.ts is no longer read.
for (const id of webPacks) if (existsSync(path.join(WEB_PACKS, id, "nav.ts"))) fail(`web/src/packs/${id}/nav.ts`, "the sidebar entries are pack.json console.nav ({app, admin}: groups and entries placed among the shell's), the shell components its routes serve console.components, and the sign-up subtitle host.profile.sign_up_subtitle (mold_v0-140); this file is never read");
for (const id of orchPacks) if (!existsSync(path.join(ORCH_PACKS, id, "main.ts"))) fail(`orchestrator/packs/${id}`, "an orchestrator pack's entry is main.ts");

// Nor may it name a shell table: pack "api" would own api_keys, and its migrations could then alter or re-secure it.
const SHELL_TABLES = new Set(["pack_schema_migrations", "schema_migrations"]);
for (const f of existsSync(path.join(ROOT, "sql", "migrations")) ? readdirSync(path.join(ROOT, "sql", "migrations")).filter((x) => x.endsWith(".sql")) : [])
  for (const m of readFileSync(path.join(ROOT, "sql", "migrations", f), "utf8").matchAll(/CREATE\s+(?:UNLOGGED\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:public\.)?"?([a-z_][a-z0-9_]*)/gi))
    SHELL_TABLES.add(m[1].toLowerCase());
// The shell's own functions (its migrations define them): no host pack may declare one (mold_v0-049).
const SHELL_FUNCTIONS = new Set();
for (const f of existsSync(path.join(ROOT, "sql", "migrations")) ? readdirSync(path.join(ROOT, "sql", "migrations")).filter((x) => x.endsWith(".sql")) : [])
  for (const m of readFileSync(path.join(ROOT, "sql", "migrations", f), "utf8").matchAll(/CREATE\s+(?:OR\s+REPLACE\s+)?FUNCTION\s+(?:public\.)?"?([a-z_][a-z0-9_]*)/gi))
    SHELL_FUNCTIONS.add(m[1].toLowerCase());
for (const p of packs) {
  const clash = [...SHELL_TABLES].filter((t) => t.startsWith(`${p.id}_`));
  if (clash.length) fail(`packs/${p.id}`, `its table prefix ${p.id}_ is taken by the shell's ${clash.join(", ")}: choose another id`);
  for (const t of p.schema?.tables ?? []) {
    if (SHELL_TABLES.has(t)) fail(`packs/${p.id}/pack.json`, `host.schema.tables: ${t} is a shell table`);
    for (const q of packs) if (`${t}`.startsWith(`${q.id}_`) && q !== p) fail(`packs/${p.id}/pack.json`, `host.schema.tables: ${t} is named with pack ${q.id}'s prefix`);
    for (const q of packs) if (q !== p && q.schema?.tables.includes(t)) fail(`packs/${p.id}/pack.json`, `host.schema.tables: ${t} is also pack ${q.id}'s`);
  }
  for (const fn of p.schema?.functions ?? []) if (SHELL_FUNCTIONS.has(fn)) fail(`packs/${p.id}/pack.json`, `host.schema.functions: ${fn} is a shell function`);
}
// One pack's table prefix may not be another's (pack "a" would own "a_b_…", pack "a_b"'s tables).
for (const a of packs) for (const b of packs) if (a !== b && `${b.id}_`.startsWith(`${a.id}_`)) fail(`packs/${b.id}`, `its id starts with pack ${a.id}'s table prefix ${a.id}_`);

/**
 * The profile's optional `limits` (mold_v0-018, src/rate-limits.ts): sections mcp, endpoints and runs of positive
 * numbers, and plans.<plan name> with the same sections. Only the names the shell knows; checked here so a typo fails
 * the build rather than silently keeping a default.
 */
const LIMIT_KEYS = {
  mcp: ["per_key_per_minute", "per_member_per_minute", "per_workspace_per_minute", "per_ip_per_minute", "concurrent_per_workspace", "max_request_bytes", "max_response_bytes"],
  endpoints: ["signup_per_hour_per_ip", "invites_per_hour_per_workspace", "keys_per_hour_per_workspace",
    "signin_per_hour_per_ip", "signin_checks_per_hour_per_ip", "signin_codes_per_hour_per_address"],
  runs: ["budget_usd_max", "concurrency_per_workspace", "kind_month_budget_usd", "live_per_workspace"],
};
function limitsProblem(v, plans = true) {
  if (!v || typeof v !== "object" || Array.isArray(v)) return "must be an object";
  for (const [section, body] of Object.entries(v)) {
    if (section === "plans" && plans) {
      if (!body || typeof body !== "object" || Array.isArray(body)) return "plans must be an object of plan name -> limits";
      for (const [name, p] of Object.entries(body)) { const bad = limitsProblem(p, false); if (bad) return `plans.${name}: ${bad}`; }
      continue;
    }
    if (!LIMIT_KEYS[section]) return `unknown section ${section} (known: ${Object.keys(LIMIT_KEYS).join(", ")}${plans ? ", plans" : ""})`;
    if (!body || typeof body !== "object" || Array.isArray(body)) return `${section} must be an object`;
    for (const [k, n] of Object.entries(body)) {
      if (!LIMIT_KEYS[section].includes(k)) return `${section}.${k} is not a limit (known: ${LIMIT_KEYS[section].join(", ")})`;
      if (typeof n !== "number" || !Number.isFinite(n) || n <= 0) return `${section}.${k} must be a positive number`;
    }
  }
  return null;
}

/** profile.json `source_offer` (mold_v0-050): null when it is well formed, else what is wrong. */
const SPDX = /^(?=.{1,80}$)\(?[A-Za-z0-9][A-Za-z0-9.+-]*\)?( (AND|OR|WITH) \(?[A-Za-z0-9][A-Za-z0-9.+-]*\)?)*$/;
function sourceOfferProblem(v) {
  if (!v || typeof v !== "object" || Array.isArray(v)) return "must be an object {app, upstreams}";
  for (const k of Object.keys(v)) if (k !== "app" && k !== "upstreams" && k !== "$comment") return `unknown field ${k} (known: app, upstreams)`;
  // The packs whose pinned upstream is the licensor's own project (mold_v0-099): {"<pack id>": "licensor_owned"}, each a
  // pack of this build that pins an upstream (an id that is not would hide nothing, or something later added by mistake).
  if (v.upstreams !== undefined) {
    const u = v.upstreams;
    if (!u || typeof u !== "object" || Array.isArray(u) || !Object.keys(u).length) return 'upstreams must be an object {"<pack id>": "licensor_owned"}';
    for (const [id, how] of Object.entries(u)) {
      if (how !== "licensor_owned") return `upstreams.${String(id).slice(0, 40)} must be "licensor_owned"`;
      const pk = packs.find((p) => p.id === id);
      if (!pk) return `upstreams names ${String(id).slice(0, 40)}, which is not a pack of this build`;
      if (!pk.manifest.upstream) return `upstreams names ${id}, whose pack.json pins no upstream`;
    }
  }
  const a = v.app;
  if (a === undefined || a === "licensor_exception") return null;
  if (!a || typeof a !== "object" || Array.isArray(a)) return 'app must be "licensor_exception" or {url, license}';
  for (const k of Object.keys(a)) if (k !== "url" && k !== "license") return `app: unknown field ${k} (known: url, license)`;
  if (typeof a.url !== "string" || !/^https:\/\/[A-Za-z0-9.-]+(:\d{1,5})?(\/[A-Za-z0-9._~%/+=-]*)?$/.test(a.url) || a.url.length > 300) return "app.url must be an https:// address of the source (no query, no user or password)";
  if (typeof a.license !== "string" || !SPDX.test(a.license)) return "app.license must be an SPDX licence id or expression";
  return null;
}

/**
 * deploy-facts.json (mold_v0-050): what the factory knows from the app's state about where this build is deployed, written
 * into the build copy before the generators run (.claude/scripts/packs.py). Names, places and providers only: every value
 * is a short word, a name, a host or an https:// address without a user, password or query, and each secret is a NAME.
 * Anything else is refused, so a value can never be carried into the build by this file. -> the facts or null.
 */
function readFacts() {
  if (!existsSync(FACTS_FILE)) return null;
  const where = rel(FACTS_FILE);
  const f = readJson(FACTS_FILE, where);
  if (!f) return null;
  const WORD = /^[A-Za-z0-9][A-Za-z0-9._ -]{0,79}$/, HOST = /^[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$/, URL_ = /^https:\/\/[a-z0-9.-]+(:\d{1,5})?\/?$/, SECRET = /^[A-Z][A-Z0-9_]{1,62}$/;
  const SOURCE = /^[A-Za-z0-9 .,_:/()<>'-]{1,300}$/;
  const shape = {
    $comment: "text", app_id: "id", target: ["vercel", "compose_remote"], source: "source",
    vercel: { team: "word", api_project: "word", web_project: "word", production_url: "url", api_url: "url", function_region: "word" },
    server: { provider: "word", host: "host", domain: "host", region: "word", compose_project: "word" },
    database: { provider: "word", exposure: "word", resource: "word", region: "word" },
    object_store: { provider: "word", bucket: "word", region: "word" },
    secret_store: "word", secrets: { required: "names", optional: "names" },
  };
  const ok = {
    text: (x) => typeof x === "string" && x.length <= 2000, id: (x) => typeof x === "string" && ID.test(x), word: (x) => x === null || (typeof x === "string" && WORD.test(x)),
    host: (x) => x === null || (typeof x === "string" && HOST.test(x)), url: (x) => x === null || (typeof x === "string" && URL_.test(x)),
    source: (x) => typeof x === "string" && SOURCE.test(x), names: (x) => Array.isArray(x) && x.length <= 200 && x.every((n) => typeof n === "string" && SECRET.test(n)),
  };
  const walkFacts = (obj, spec, at) => {
    if (!obj || typeof obj !== "object" || Array.isArray(obj)) return fail(where, `${at || "the file"} must be an object`);
    for (const [k, v] of Object.entries(obj)) {
      const s = spec[k], here = at ? `${at}.${k}` : k;
      if (s === undefined) fail(where, `unknown field ${here}: deploy facts carry names, places and providers only`);
      else if (Array.isArray(s)) { if (!s.includes(v)) fail(where, `${here} must be one of ${s.join(", ")}`); }
      else if (typeof s === "object") walkFacts(v, s, here);
      else if (!ok[s](v)) fail(where, `${here} is not a ${s === "names" ? "list of secret NAMES (A-Z, 0-9, _)" : s === "url" ? "an https:// address with no path, user or query" : s} (a deploy fact is never a value)`);
    }
  };
  walkFacts(f, shape, "");
  for (const k of ["app_id", "target", "source", "database", "object_store", "secret_store", "secrets"]) if (f[k] === undefined) fail(where, `${k} is required`);
  return f;
}
const deployFacts = readFacts();

/**
 * The profile's optional `billing` (mold_v0-019, src/run-charges.ts): price per run, off unless `enabled` is true.
 * Only the app's own profile.json may set it (a host pack's profile may not: a pack never turns billing on or widens
 * its rules). Checked here so a typo fails the build rather than billing differently than written.
 */
const BILLING_KEYS = ["$comment", "enabled", "currency", "max_fixed", "max_cost_plus_percent", "charge_failed_runs", "charge_cancelled_runs", "stripe_meter"];
/** profile.json `audit` (mold_v0-197, src/audit-trail.ts): the two trails' toggles and how long each keeps its entries; sign and checkpoint_minutes (mold_v0-195, src/ledger.ts). */
function auditProblem(v) {
  if (!v || typeof v !== "object" || Array.isArray(v)) return "an object: {\"data\": true or false, \"platform\": true or false, \"retention_days\": days}";
  for (const [k, x] of Object.entries(v)) {
    if (k === "data" || k === "platform" || k === "sign") { if (typeof x !== "boolean") return `${k}: true or false`; }
    else if (k === "checkpoint_minutes") { if (!Number.isInteger(x) || x < 5 || x > 1440) return `${k}: a whole number of minutes, 5 to 1440`; }
    else if (k === "retention_days" || k === "platform_retention_days") { if (!Number.isInteger(x) || x < 1 || x > 3650) return `${k}: a whole number of days, 1 to 3650`; }
    else return `${k}: not a setting (known: data, platform, retention_days, platform_retention_days, sign, checkpoint_minutes)`;
  }
  return null;
}
function billingProblem(v) {
  if (!v || typeof v !== "object" || Array.isArray(v)) return "must be an object";
  for (const k of Object.keys(v)) if (!BILLING_KEYS.includes(k)) return `${k} is not a billing setting (known: ${BILLING_KEYS.slice(1).join(", ")})`;
  if (typeof v.enabled !== "boolean") return "enabled must be true or false";
  if (v.currency !== undefined && (typeof v.currency !== "string" || !/^[a-z]{3}$/.test(v.currency))) return "currency must be a currency code in lower case, e.g. usd";
  for (const k of ["max_fixed", "max_cost_plus_percent"])
    if (v[k] !== undefined && (typeof v[k] !== "number" || !Number.isFinite(v[k]) || v[k] < 0 || v[k] > (k === "max_fixed" ? 1_000_000 : 10_000))) return `${k} must be a number from 0 to ${k === "max_fixed" ? "1000000" : "10000"}`;
  for (const k of ["charge_failed_runs", "charge_cancelled_runs"]) if (v[k] !== undefined && typeof v[k] !== "boolean") return `${k} must be true or false`;
  if (v.stripe_meter !== undefined && (typeof v.stripe_meter !== "string" || !/^[a-z0-9_]{3,100}$/.test(v.stripe_meter))) return "stripe_meter must be an event name of lower-case letters, digits and underscores";
  return null;
}

/** The keys of an `export const NAME = { key: ..., ... }` block in a shell file: the one list both sides read. */
const blockKeys = (file, name) => {
  const m = new RegExp(`export const ${name} = \\{([\\s\\S]*?)\\n\\}`).exec(readFileSync(path.join(ROOT, "src", file), "utf8"));
  return m ? [...m[1].matchAll(/^\s{2}([a-z_]+):/gm)].map((x) => x[1]) : [];
};

/**
 * The profile's optional `email` (mold_v0-083, src/email.ts): `provider` (resend, test or none) and `notifications`
 * (the groups that are on besides sign-in codes and invitations, from src/email.ts NOTIFICATION_GROUPS, each once).
 */
function emailProblem(v) {
  if (!v || typeof v !== "object" || Array.isArray(v)) return "must be an object";
  for (const k of Object.keys(v)) if (!["$comment", "provider", "notifications", "pitch", "library_nouns"].includes(k)) return `${k} is not an email setting (known: provider, notifications, pitch, library_nouns)`;
  // What a library item of each kind is called (mold_v0-101): kind -> a word of the build's.
  if (v.library_nouns !== undefined) {
    if (!v.library_nouns || typeof v.library_nouns !== "object" || Array.isArray(v.library_nouns)) return "library_nouns: an object of kind -> words";
    for (const [k, x] of Object.entries(v.library_nouns)) if (!/^[a-z][a-z_]{0,30}$/.test(k) || wordProblem(x)) return `library_nouns.${k.slice(0, 40)}: a kind (lowercase) -> ${wordProblem(x) ?? "words"}`;
  }
  // The welcome email's pitch (mold_v0-101, src/email.ts): plain text on one line; placeholders are filled from the words.
  if (v.pitch !== undefined && (typeof v.pitch !== "string" || !v.pitch.trim() || v.pitch.length > 400 || /[\u0000-\u001f\u007f<>]/.test(v.pitch))) return "pitch: plain text on one line, up to 400 characters, no < or >";
  if (v.provider !== undefined && !["resend", "test", "none"].includes(v.provider)) return "provider must be resend, test or none";
  const groups = blockKeys("email.ts", "NOTIFICATION_GROUPS");
  if (v.notifications !== undefined) {
    if (!Array.isArray(v.notifications) || new Set(v.notifications).size !== v.notifications.length) return "notifications must be a list of groups, each once";
    const bad = v.notifications.filter((g) => !groups.includes(g));
    if (bad.length) return `notifications: ${bad.map(String).join(", ").slice(0, 120)} ${bad.length === 1 ? "is not a group" : "are not groups"} (known: ${groups.join(", ")})`;
  }
  return null;
}

/**
 * The profile's optional `entitlements` (mold_v0-083, src/entitlements.ts): `plans` (name -> {features, run_charges?})
 * and `without_plan` (one of them). Features from src/entitlements.ts FEATURES, each once. Every plan `limits.plans`
 * names must be declared here too (else its limits could never apply). Only the app's own profile.json sets it.
 */
const PLAN_NAME = /^[A-Za-z0-9][A-Za-z0-9 _.-]{0,59}$/;
function entitlementsProblem(v, limits) {
  if (!v || typeof v !== "object" || Array.isArray(v)) return "must be an object";
  for (const k of Object.keys(v)) if (!["$comment", "plans", "without_plan"].includes(k)) return `${k} is not an entitlements setting (known: plans, without_plan)`;
  if (!v.plans || typeof v.plans !== "object" || Array.isArray(v.plans) || !Object.keys(v.plans).length) return "plans must be an object of plan name -> {features, run_charges}";
  const features = blockKeys("entitlements.ts", "FEATURES");
  for (const [name, p] of Object.entries(v.plans)) {
    if (!PLAN_NAME.test(name) || name === "__proto__") return `plans: ${JSON.stringify(name.slice(0, 60))} is not a plan name (letters, digits, space, _ . -; up to 60)`;
    if (!p || typeof p !== "object" || Array.isArray(p)) return `plans.${name} must be an object {features, run_charges}`;
    for (const k of Object.keys(p)) if (!["features", "run_charges"].includes(k)) return `plans.${name}.${k} is not a plan setting (known: features, run_charges)`;
    if (!Array.isArray(p.features) || new Set(p.features).size !== p.features.length) return `plans.${name}.features must be a list of features, each once`;
    const bad = p.features.filter((f) => !features.includes(f));
    if (bad.length) return `plans.${name}.features: ${bad.map(String).join(", ").slice(0, 120)} (known: ${features.join(", ")})`;
    if (p.run_charges !== undefined && !["charged", "included"].includes(p.run_charges)) return `plans.${name}.run_charges must be charged or included`;
  }
  if (typeof v.without_plan !== "string" || !Object.hasOwn(v.plans, v.without_plan)) return "without_plan must name one of the plans (the plan of a workspace with no live subscription)";
  const undeclared = Object.keys(limits?.plans ?? {}).filter((n) => !Object.hasOwn(v.plans, n));
  if (undeclared.length) return `limits.plans names ${undeclared.join(", ").slice(0, 120)}, which entitlements.plans does not declare (its limits would never apply)`;
  return null;
}

let profile = { ...DEFAULT_PROFILE };
/** The profile's own `words` (mold_v0-100): profile.json `words` (the app's) and a host pack's `host.profile.words` (its engine's). */
const appWords = {}, hostWords = {};
/** profile.json `landing` (mold_v0-091): the app's own landing block, over a pack's; checked and written below, never part of the profile modules. */
let profileLanding;
/** profile.json `legal` (mold_v0-109, src/legal.ts): the app's legal pages; checked here, never part of the profile modules. */
let profileLegal = null;
/** profile.json `client_skill` (mold_v0-144, src/client-skill-config.ts): the app's own, over a pack's; never part of the profile modules. */
let profileSkill = null;
/** profile.json `console` (mold_v0-130, src/console-pages.ts): the shell pages the app hides, joined with its packs'. */
let profileConsole;
/** profile.json `access_request` (mold_v0-102, src/access-request.ts): the app's own request fields, which replace the packs'. */
let profileAccess;
// A host pack's own profile (mold_v0-039) comes under profile.json: the product's names when the build has no brand of
// its own, the brand's (written to profile.json by the factory) when it has one. At most one host pack brings one.
const hostProfiles = packs.filter((p) => p.host?.profile);
if (hostProfiles.length > 1) fail("profile", `host packs ${hostProfiles.map((p) => p.id).join(" and ")} both bring a profile`);
{
  const filePf = existsSync(PROFILE_FILE) ? readJson(PROFILE_FILE, rel(PROFILE_FILE)) : null;
  const pf = { ...(hostProfiles[0]?.host.profile ?? {}), ...(filePf && typeof filePf === "object" && !Array.isArray(filePf) ? filePf : {}) };
  if (filePf && (typeof filePf !== "object" || Array.isArray(filePf))) fail(rel(PROFILE_FILE), "must be an object");
  if (hostProfiles[0]?.host.profile?.billing !== undefined) fail(`packs/${hostProfiles[0].id}`, "host.profile may not set billing: only the app's own profile.json turns billing on");
  if (hostProfiles[0]?.host.profile?.legal !== undefined) fail(`packs/${hostProfiles[0].id}`, "host.profile may not set legal: only the app's own profile.json names the company behind it (mold_v0-109)");
  if (hostProfiles[0]?.host.profile?.access_request !== undefined) fail(`packs/${hostProfiles[0].id}`, "host.profile may not set access_request: a pack declares its request fields in pack.json `access_request` (mold_v0-102)");
  if (hostProfiles[0]?.host.profile?.client_skill !== undefined) fail(`packs/${hostProfiles[0].id}`, "host.profile may not set client_skill: a pack declares its client skill in pack.json `client_skill` (mold_v0-144)");
  if (hostProfiles[0]?.host.profile?.landing !== undefined) fail(`packs/${hostProfiles[0].id}`, "host.profile may not set landing: a pack declares its landing page in pack.json `landing` (mold_v0-091)");
  if (hostProfiles[0]?.host.profile?.source_offer?.upstreams !== undefined) fail(`packs/${hostProfiles[0].id}`, "host.profile may not set source_offer.upstreams: only the app's own profile.json says an upstream is its licensor's own (mold_v0-099)");
  if (hostProfiles[0]?.host.profile?.entitlements !== undefined) fail(`packs/${hostProfiles[0].id}`, "host.profile may not set entitlements: only the app's own profile.json says what each plan unlocks");
  {
    for (const [k, v] of Object.entries(pf)) {
      if (k === "$comment") continue;
      // The app's words (mold_v0-100, src/words.ts): the shell's word keys (and their plurals) -> the app's word.
      if (k === "words") {
        const known = new Set([...WORD_KEYS, ...WORD_KEYS.map((w) => `${w}s`)]);
        for (const [where, layer, into] of [[`packs/${hostProfiles[0]?.id}: host.profile`, hostProfiles[0]?.host.profile?.words, hostWords], [rel(PROFILE_FILE), filePf?.words, appWords]]) {
          if (layer === undefined) continue;
          if (!layer || typeof layer !== "object" || Array.isArray(layer)) { fail(where, "words: an object of shell word -> the app's word"); continue; }
          for (const [w, x] of Object.entries(layer)) {
            if (!known.has(w)) fail(where, `words.${w}: not a shell word (known: ${[...known].join(", ")})`);
            else if (wordProblem(x)) fail(where, `words.${w}: ${wordProblem(x)}`);
            else into[w] = x.trim();
          }
        }
        continue;
      }
      // Which packs may be host packs (read above, before the packs): a list of pack ids, never shown.
      if (k === "host_packs") { if (!Array.isArray(v) || v.some((x) => typeof x !== "string" || !ID.test(x))) fail(rel(PROFILE_FILE), "host_packs: a list of pack ids"); continue; }
      if (k === "limits") { const bad = limitsProblem(v); if (bad) fail(rel(PROFILE_FILE), `limits: ${bad}`); else profile.limits = v; continue; }
      if (k === "billing") { const bad = billingProblem(v); if (bad) fail(rel(PROFILE_FILE), `billing: ${bad}`); else profile.billing = v; continue; }
      // The email adapter (mold_v0-083): a host pack's profile may set it (the product's notifications), the app's wins.
      if (k === "email") { const bad = emailProblem(v); if (bad) fail(rel(PROFILE_FILE), `email: ${bad}`); else profile.email = v; continue; }
      if (k === "entitlements") { const bad = entitlementsProblem(v, pf.limits); if (bad) fail(rel(PROFILE_FILE), `entitlements: ${bad}`); else profile.entitlements = v; continue; }
      // The customer MCP server's own version and instructions (mold_v0-060), optional: absent, the shell's.
      if (k === "mcp_server_version") { if (typeof v !== "string" || !/^\d{1,6}\.\d{1,6}\.\d{1,6}([-+][0-9A-Za-z.-]{1,40})?$/.test(v)) fail(rel(PROFILE_FILE), "mcp_server_version: a version like 1.2.3"); else profile[k] = v; continue; }
      // The sign-up form's subtitle (mold_v0-140; it was a host pack's nav.ts signUpSubtitle), optional: absent, short_description.
      if (k === "sign_up_subtitle") { if (typeof v !== "string" || !v.trim() || v.length > 160 || /[<>{}\r\n]/.test(v)) fail(rel(PROFILE_FILE), "sign_up_subtitle: one line of plain text, up to 160 characters"); else profile[k] = v; continue; }
      if (k === "mcp_instructions") {
        if (typeof v !== "string" || !v.trim() || v.length > 4000 || /[\u0000-\u0008\u000b-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2066-\u2069\u{E0000}-\u{E007F}\u{FE00}-\u{FE0F}\u{E0100}-\u{E01EF}]/u.test(v)) fail(rel(PROFILE_FILE), "mcp_instructions: plain text of up to 4000 characters");
        else profile[k] = v;
        continue;
      }
      // Where the build's own source is offered (mold_v0-050, src/source-offer.ts), optional: {app: {url, license}} or
      // {app: "licensor_exception"} (the licensor's additional permission applies to this deployment, and it says so).
      if (k === "source_offer") { const bad = sourceOfferProblem(v); if (bad) fail(rel(PROFILE_FILE), `source_offer: ${bad}`); else profile[k] = v; continue; }
      // The audit trails (mold_v0-197, src/audit-trail.ts): {data, platform: true or false, retention_days, platform_retention_days: 1 to 3650}.
      if (k === "audit") { const bad = auditProblem(v); if (bad) fail(rel(PROFILE_FILE), `audit: ${bad}`); else profile[k] = v; continue; }
      // On-premises runners (mold_v0-205, src/onprem-runners.ts): true turns them on; absent or false, none (no route, page or tab).
      if (k === "onprem_runners") { if (typeof v !== "boolean") fail(rel(PROFILE_FILE), "onprem_runners: true or false (true: workspaces may install on-premises runners for the kinds that need their private network; default false)"); else profile[k] = v; continue; }
      // Where the packs' runs and the workspace agent's wakes get their sandbox by default (mold_v0-274, src/run-sandboxes.ts):
      // the platform setting APP_RUN_SANDBOX's default (a staff member's choice, then the server's environment, win over it).
      if (k === "run_sandbox") { if (!["auto", "boat", "docker", "freestyle"].includes(v)) fail(rel(PROFILE_FILE), "run_sandbox: auto, boat, docker or freestyle (where each run's sandbox comes from; default auto)"); else profile[k] = v; continue; }
      // A workspace agent session's short number (mold_v0-290): its prefix, AGI when absent, so the shell carries no product word.
      if (k === "agent_session_prefix") { if (typeof v !== "string" || !/^[A-Z][A-Z0-9]{0,9}$/.test(v)) fail(rel(PROFILE_FILE), "agent_session_prefix: capital letters and digits, 1 to 10, starting with a letter (a session then reads AGI-001)"); else profile[k] = v; continue; }
      // The capability flags (mold_v0-219, src/features.json): {"<flag>": true|false}, checked with the packs below.
      if (k === "features") {
        const known = FEATURE_REGISTRY.map((f) => f.id);
        if (!v || typeof v !== "object" || Array.isArray(v) || !Object.keys(v).length) fail(rel(PROFILE_FILE), `features: an object of flags, {"<flag>": true|false} (flags: ${known.join(", ")})`);
        else {
          const bad = Object.entries(v).filter(([f, x]) => !known.includes(f) || typeof x !== "boolean");
          // mold_v0-283: the private catalogs' flag went with the upstream catalogs; said in plain words.
          for (const [f, x] of bad) fail(rel(PROFILE_FILE), known.includes(f) ? `features.${f}: true or false (got ${JSON.stringify(x)})`
            : f === "private_catalogs" ? "features.private_catalogs: removed with upstream catalogs (mold_v0-283): shared lists are staff-kept platform records (New, Edit, Import); take the flag out"
            : `features.${f}: not a flag (flags: ${known.join(", ")})`);
          if (!bad.length) profile[k] = v;
        }
        continue;
      }
      // The workspace agent's own icon (mold_v0-252): written by the factory's branding step (molds/mold_v0/branding/rules.json
      // agent_icon) with its files under web/public/agent-icon/; into the console's profile module only (below).
      if (k === "agent_icon") {
        if (hostProfiles[0]?.host.profile?.agent_icon !== undefined) { fail(`packs/${hostProfiles[0].id}`, "host.profile may not set agent_icon: it is the app's brand (branding.py set --agent-icon)"); continue; }
        const bad = agentIconProblem(v); if (bad) fail(rel(PROFILE_FILE), `agent_icon: ${bad}`); else profile[k] = v;
        continue;
      }
      // The avatar colours (mold_v0-275): written by the factory's branding step (molds/mold_v0/branding/rules.json
      // avatar_palette); the colours the console draws people and organisations without a picture in. Console module only.
      if (k === "avatar_palette") {
        if (hostProfiles[0]?.host.profile?.avatar_palette !== undefined) { fail(`packs/${hostProfiles[0].id}`, "host.profile may not set avatar_palette: it is the app's brand (branding.py set --avatar-colors)"); continue; }
        const bad = avatarPaletteProblem(v); if (bad) fail(rel(PROFILE_FILE), `avatar_palette: ${bad}`); else profile[k] = v.map((c) => c.toUpperCase());
        continue;
      }
      // Per-member API keys (mold_v0-099, src/member-keys.ts): false turns them off; absent or true, as before.
      if (k === "member_keys") { if (typeof v !== "boolean") fail(rel(PROFILE_FILE), "member_keys: true or false (false: no member API keys; clients sign in)"); else profile[k] = v; continue; }
      // The app's landing page (mold_v0-091, src/landing.ts): checked with the packs' blocks below.
      if (k === "landing") { profileLanding = v; continue; }
      // The shell pages the customer console hides (mold_v0-130, src/console-pages.ts): joined with the packs' below.
      if (k === "console") { const bad = consoleProblems(v, "profile.json"); if (bad.length) for (const b of bad) fail(rel(PROFILE_FILE), b); else profileConsole = v; continue; }
      // The access-request form's own fields (mold_v0-102, src/access-request.ts): checked with the packs' below.
      if (k === "access_request") { profileAccess = v; continue; }
      // The app's legal pages (mold_v0-109, src/legal.ts): written to legal.generated.ts below, never to the profile modules.
      if (k === "legal") { const bad = legalProblems(v); if (bad.length) for (const b of bad) fail(rel(PROFILE_FILE), b); else profileLegal = legalOf(v); continue; }
      // The client skill (mold_v0-144, src/client-skill-config.ts): over a pack's, written to client-skill.generated.ts below.
      if (k === "client_skill") { const bad = clientSkillProblems(v); if (bad.length) for (const b of bad) fail(rel(PROFILE_FILE), b); else profileSkill = v; continue; }
      // The clients the install pages offer (mold_v0-010), optional: absent, every client src/connect-catalog.ts lists.
      if (k === "install_clients") {
        const known = [...readFileSync(path.join(ROOT, "src", "connect-catalog.ts"), "utf8").matchAll(/\{ id: "([a-z0-9-]+)"/g)].map((m) => m[1]).filter((id) => id !== "header");
        const bad = Array.isArray(v) ? v.filter((x) => !known.includes(x)) : null;
        if (!Array.isArray(v) || !v.length || new Set(v).size !== v.length || bad.length)
          fail(rel(PROFILE_FILE), `install_clients: a list of client ids, each once, from ${known.join(", ")}${bad?.length ? ` (not one: ${bad.map(String).join(", ").slice(0, 200)})` : ""}`);
        else profile[k] = v;
        continue;
      }
      // mold_v0-262: a workspace's team roles in the app's words (src/teams.ts), over a pack's; only while teams is on (below).
      if (k === "team_roles") { const bad = teamRolesProblem(v); if (bad) fail(rel(PROFILE_FILE), `team_roles: ${bad}`); else profileTeamRoles = v; continue; }
      if (!PROFILE_KEYS.includes(k)) fail(rel(PROFILE_FILE), `unknown field ${k} (known: ${PROFILE_KEYS.join(", ")}, team_roles, limits, billing, email, entitlements, mcp_server_version, mcp_instructions, sign_up_subtitle, install_clients, source_offer, member_keys, onprem_runners, run_sandbox, agent_session_prefix, audit, features, agent_icon, avatar_palette, landing, legal, console, access_request, client_skill, words)`);
      else if (typeof v !== "string" || !v.trim()) fail(rel(PROFILE_FILE), `${k} must be text`);
      else profile[k] = v;
    }
  }
}
if (!/^[a-z0-9][a-z0-9-]{0,62}$/.test(profile.mcp_server_name)) fail("profile", "mcp_server_name: lowercase letters, digits and -");
if (/[<>"\r\n]/.test(profile.email_sender_name)) fail("profile", "email_sender_name may not contain < > \" or line breaks");
if (!/^[^\s@<>]+@[^\s@<>]+$/.test(profile.email_from_address)) fail("profile", "email_from_address must be an address");

await checkGraphs();

const refuse = () => {
  if (!problems.length) return;
  console.error(`gen-packs: refused (${problems.length} problem${problems.length === 1 ? "" : "s"}):\n  ${problems.join("\n  ")}`);
  process.exit(1);
};
refuse();

/**
 * The titles of the customer guide's pages the console writes from the packs' declarations (mold_v0-106;
 * web/src/content/customer-guide.ts reads them from pack-guides.generated.ts), in the build's words: a pack's own guide
 * page may not take one.
 */
const GUIDE_TITLES = Object.fromEntries(Object.entries({ start: "Getting started", console: "Your console", records: "Records", runs: "{Runs}", tools: "MCP tools", account: "Your account" })
  .map(([k, t]) => [k, fillWith(resolveWords([appWords, hostWords, ...packs.map((p) => p.manifest.words)]), profile.name, t)]));

// ---------- each pack's definition: its pack.json's declarations (mold_v0-057) extended by its code entry ----------
// Record areas (mold_v0-047), credentials (mold_v0-034) and onboarding (mold_v0-011) are read from it for the console.

/**
 * Each pack's pack.json checked against its schema (src/pack-manifest.ts) and compiled into definePack fields, its
 * entry (when it has one) loaded once through tsx as the server loads it, the two merged and checked as the server will
 * (src/pack-api.ts validatePack): what the console needs, and the compiled declarations for the registry.
 */
function readDefinitions() {
  if (!packs.length) return {};
  const tsx = path.join(ROOT, "node_modules", ".bin", "tsx");
  if (!existsSync(tsx)) { fail("packs", `reading the packs' definitions needs tsx (${rel(tsx)}): run npm ci`); return {}; }
  const dir = mkdtempSync(path.join(tmpdir(), "gen-packs-"));
  try {
    const script = path.join(dir, "definitions.mts");
    writeFileSync(script, `import { pathToFileURL } from "node:url";
import { readFileSync } from "node:fs";
const [api, manifestApi, specApi, entries, pages, catalogApi, shellToolsApi, offerApi, wordsApi, words, product, guideApi, guideTitles, staffApi, checkSpecApi] = JSON.parse(readFileSync(process.argv[2], "utf8"));
const MARK = process.argv[3];
const { RecordAreaSchema, CredentialSchema, OnboardingStepSchema, validatePack, sourceColumnId } = await import(pathToFileURL(api).href);
const { compileDeclarations, mergePack, PackJsonError } = await import(pathToFileURL(manifestApi).href);
const { checkViews, viewsOf, tabRoles, tabLabel, tabEmpty, tabAction, areaListAction, tabAreas, tabColumns, metricRoles, metricUnit } = await import(pathToFileURL(specApi).href);
const { fillWith } = await import(pathToFileURL(wordsApi).href);
const { upstreamProblems } = await import(pathToFileURL(offerApi).href);
const { compileGuide } = await import(pathToFileURL(guideApi).href);
const { staffDocProblems } = await import(pathToFileURL(staffApi).href);
const out = {};
const loaded = [];
for (const [id, json, file] of entries) {
  let declared;
  try { declared = compileDeclarations(json); }
  catch (e) { out[id] = { json: e instanceof PackJsonError ? e.problems : [String(e?.message ?? e)] }; continue; }
  try {
    let code = null;
    if (file) { const m = await import(pathToFileURL(file).href); code = m.default?.default ?? m.default ?? null; }
    const def = validatePack(mergePack(id, declared, code));
    if (def.id !== id) throw new Error(\`its entry defines pack \${JSON.stringify(def.id)}; the ids must match\`);
    // The source offer names the commit that runs (mold_v0-050): an agent kind on the upstream's repository runs its pin.
    const offerProblems = upstreamProblems([{ id, manifest: { name: json.name, upstream: json.upstream }, definition: def }]);
    if (offerProblems.length) throw new Error(offerProblems.join("; "));
    loaded.push({ id, name: json.name, words: json.words ?? {}, definition: def });
    out[id] = { declared, areas: (def.recordAreas ?? []).map((a) => RecordAreaSchema.parse(a)),
      // mold_v0-260: what asks for credential_sets (a tenant binding, labelled values), only when it is there.
      credentials: (def.credentials ?? []).map((c) => CredentialSchema.parse(c)).map((c) => ({ name: c.name, label: c.label, ...(c.bound_to === "tenant" ? { bound_to: "tenant" } : {}), ...(c.entries ? { entries: true } : {}),
        // mold_v0-348: which Settings › Credentials parts it mounts (an OAuth connection, the GitHub connection)
        ...(c.oauth ? { oauth: true } : {}), ...(c.github_app ? { github_app: true } : {}) })),
      onboarding: (def.onboarding ?? []).map((st) => OnboardingStepSchema.parse(st)).map((st) => ({ id: st.id })),
      metrics: (def.metrics ?? []).map((x) => ({ name: x.name, over: x.over })),
      argRefs: [...(def.jobKinds ?? []), ...(def.agentJobKinds ?? [])].flatMap((k) => (k.args ?? []).filter((a) => a.type === "reference").map((a) => ({ kind: k.name, arg: a.name, to: a.to }))),
      store: (def.agentJobKinds ?? []).length > 0 || (def.jobKinds ?? []).some((k) => k.workspace === true),
      // mold_v0-303: its schedules that start an agent session or a program (the Schedules page lists them).
      sessionSchedules: (def.schedules ?? []).filter((x) => x?.start_agent || x?.start_program).length,
      resultChecks: def.runResults?.check ?? [],
      // Its declarative checks' names (mold_v0-224: a client session's checks:<name> names one).
      checks: (def.checks ?? []).map((c) => String(c?.name)),
      kinds: [...(def.jobKinds ?? []), ...(def.agentJobKinds ?? [])].map((k) => ({ name: k.name, label: k.label ?? null, runner: k.runner, entry: k.entry ?? null, validator: k.validator ?? null, tools: k.agent?.tools ?? [],
        private_network: k.private_network === true, on_premises: k.private_network === true || k.on_premises === true })),
      // The customer guide (mold_v0-106): the pack's own pages (pack.json guide, checked: src/pack-guide.ts) and what the
      // console's generated pages say of it, in its declared words.
      // A host pack's is the whole guide (mold_v0-139): no generated page beside it, so no title is reserved.
      guide: json.guide === undefined ? null : compileGuide(json.guide, json.host ? [] : guideTitles),
      // Its staff docs (mold_v0-139, src/staff-docs.ts), their shape checked with the rest of pack.json.
      staff: json.staff_docs === undefined ? [] : staffDocProblems(json.staff_docs),
      facts: {
        name: json.name, description: json.description ?? null,
        onboarding: (def.onboarding ?? []).map((st) => OnboardingStepSchema.parse(st)).map((st) => ({ id: st.id, label: st.label, help: st.help ?? null, prompt: st.prompt ?? null })),
        kinds: [...(def.jobKinds ?? []), ...(def.agentJobKinds ?? [])].map((k) => ({ name: k.name, label: k.label ?? null, description: k.description ?? null,
          credentials: k.credentials ?? [], report: k.report ? (k.report.label ?? "") : null, approval: k.approval ? k.approval.preview : null })),
        credentials: (def.credentials ?? []).map((c) => CredentialSchema.parse(c)).map((c) => ({ name: c.name, label: c.label, help: c.help ?? null, bound_to: c.bound_to, area: c.area ?? null })),
        schedules: (def.schedules ?? []).map((x) => ({ name: x.name, label: x.label ?? null, job_kind: x.job_kind, cron: x.cron, area: x.assets?.area ?? null, enabled: x.enabled !== false })),
      } };
  } catch (e) { out[id] = { error: String(e?.message ?? e).slice(0, 3000) }; }
}
// Metrics, charts and tabs across the build (mold_v0-063, 058): checked together once every pack loaded.
let views = { problems: [], metrics: [], charts: [], tabs: [] };
let b = null;
if (loaded.length === entries.length) {
  b = viewsOf(loaded, pages);
  const problems = checkViews(b);
  const over = (m) => b.areas.find((a) => a.name === m.over) ?? m.over;
  views = { problems,
    metrics: b.metrics.map((m) => ({ pack: m.pack, name: m.name, label: m.label, unit: metricUnit(m, over(m)), roles: metricRoles(m, b.areas) })),
    charts: b.charts.map((c) => ({ pack: c.pack, name: c.name, title: c.title, description: c.description ?? null, type: c.type, metrics: c.metrics, palette: c.palette })),
    // An area tab's columns, resolved; a merged tab (mold_v0-135) also by its own area (the first) and its areas, each
    // with its rows and source word.
    tabs: problems.length ? [] : b.tabs.map((t) => ({ ...t, label: tabLabel(t, b), roles: tabRoles(t, b),
      ...(t.kind === "area" ? { columns: tabColumns(t, b.areas) } : {}), ...(t.areas ? { area: tabAreas(t)[0].area, areas: tabAreas(t) } : {}),
      // mold_v0-256: columns computed from related records (their place among the tab's columns), read by the console's table.
      ...(t.kind === "area" && (t.columns ?? []).some((c) => c && typeof c === "object" && "related" in c)
        ? { related_columns: t.columns.map((c, at) => (c && typeof c === "object" && "related" in c ? { ...c, at } : null)).filter(Boolean) } : {}),
      // mold_v0-336: a merged tab's columns of a field per source area (their ids are among the columns, in place).
      ...(t.kind === "area" && (t.columns ?? []).some((c) => c && typeof c === "object" && "by_source" in c)
        ? { source_columns: t.columns.filter((c) => c && typeof c === "object" && "by_source" in c).map((c) => ({ id: sourceColumnId(c), label: c.label, by_source: c.by_source })) } : {}) })) };
}
// The MCP tools generated from the declarations (mold_v0-060, src/mcp-catalog.ts), across the build's packs: each
// pack's mcp settings name real tools, names fit, no two take one name, and none takes a name of the shell's own tools
// (src/shell-tools.ts, mold_v0-067: refused here at build, not only when the server starts). The tools the settings
// withhold (exclude, admin_only) also withhold their console tabs (below).
const { generateCatalog } = await import(pathToFileURL(catalogApi).href);
const { SHELL_TOOL_NAMES, RECORD_TOOL_NAMES, CLOCK_TOOL_NAMES = [], INTAKE_TOOL_NAMES, ADMIN_SHELL_TOOL_NAMES } = await import(pathToFileURL(shellToolsApi).href);
const mcp = { problems: [], withheld: [], tools: [], records: [] };
if (loaded.length === entries.length) {
  const shell = [...SHELL_TOOL_NAMES, ...RECORD_TOOL_NAMES, ...CLOCK_TOOL_NAMES, ...INTAKE_TOOL_NAMES];
  const own = new Map();
  // The audit trails' tools (mold_v0-197) are reserved whether a trail is on or not: turning one on never clashes.
  const { AUDIT_TOOL_NAMES = [], ADMIN_AUDIT_TOOL_NAMES = [], AGENT_TOOL_NAMES = [], ADMIN_AGENT_TOOL_NAMES = [], USAGE_TOOL_NAMES = [] } = await import(pathToFileURL(shellToolsApi).href);
  // mold_v0-260: get_usage (flag usage_tool) is reserved the same way: turning it on never clashes with a pack's tool.
  shell.push(...USAGE_TOOL_NAMES);
  shell.push(...AUDIT_TOOL_NAMES);
  // The workspace agent's tools (mold_v0-243) are reserved the same way: turning it on never clashes with a pack's.
  shell.push(...AGENT_TOOL_NAMES);
  // Declarative checks (mold_v0-196, src/check-spec.ts): each against the build's areas (unknown fields, type mismatches,
  // unbounded scans refused here), names unique, and its tool (check_<name>) a name no other tool takes.
  const { checksProblems, checkToolName } = await import(pathToFileURL(checkSpecApi).href);
  const checkAreas = loaded.flatMap((p) => (p.definition.recordAreas ?? []).map((a) => ({ name: a.name, scope: a.scope, fields: a.fields, sealed: a.sealed === true || a.role === "asset",
    live: !!a.repository && p.definition.repositories?.[a.repository]?.kind === "http_api" })));
  mcp.problems.push(...checksProblems(loaded.map((p) => ({ id: p.id, checks: p.definition.checks ?? [] })), checkAreas));
  for (const p of loaded) for (const c of p.definition.checks ?? []) {
    const t = checkToolName(String(c?.name));
    if (shell.includes(t)) mcp.problems.push(\`pack \${p.id}: check \${c.name}'s tool \${t} is already a shell tool\`);
    else shell.push(t);
  }
  for (const p of loaded) for (const t of p.definition.tools ?? []) {
    if (!t || typeof t.name !== "string") continue;
    if (shell.includes(t.name)) mcp.problems.push(\`pack \${p.id}: tool \${t.name} is already a shell tool\`);
    else if (own.has(t.name)) mcp.problems.push(\`pack \${p.id}: tool \${t.name} is already pack \${own.get(t.name)}'s\`);
    else own.set(t.name, p.id);
  }
  const catalog = generateCatalog(loaded, { customer: shell, admin: [...ADMIN_SHELL_TOOL_NAMES, ...ADMIN_AUDIT_TOOL_NAMES, ...ADMIN_AGENT_TOOL_NAMES] });
  mcp.problems.push(...catalog.problems);
  // The packs' declared slash commands (mold_v0-137, pack.json mcp.prompts): one name, one pack.
  const promptOwner = new Map();
  for (const p of loaded) for (const pr of p.definition.mcp?.prompts ?? []) {
    if (promptOwner.has(pr.name)) mcp.problems.push(\`pack \${p.id}: prompt \${pr.name} is already pack \${promptOwner.get(pr.name)}'s\`);
    else promptOwner.set(pr.name, p.id);
  }
  mcp.withheld = catalog.withheld;
  // Each tab's empty state (mold_v0-107), in the build's words: an area is addable when its create tool is on the customer MCP.
  const addable = new Set(catalog.tools.filter((t) => t.op === "create" && t.door === "workspace" && !t.admin_only).map((t) => t.area));
  if (b) views.tabs = views.tabs.map((t) => ({ ...t, empty: tabEmpty(t, b, { addable: (a) => addable.has(a), fill: (x) => fillWith(words, product, x) }) }));
  // Each list tab's primary action (mold_v0-213), resolved: the pack's own, the shell's default from what the tab shows
  // (a kind is startable when its start tool is on the customer MCP), or none with its reason (listed as a warning).
  const startable = new Set(catalog.tools.filter((t) => t.op === "start" && t.door === "workspace" && !t.admin_only).map((t) => \`\${t.pack}/\${t.kind}\`));
  if (b) views.tabs = views.tabs.map((t) => {
    const r = tabAction(t, b, { creatable: (a) => addable.has(a), startable: (pk, k) => startable.has(\`\${pk}/\${k}\`), fill: (x) => fillWith(words, product, x) });
    const { action: _declared, reason: _why, ...rest } = t;
    return { ...rest, ...(r.action ? { action: r.action } : {}), ...(r.reason ? { no_action: { reason: r.reason, declared: r.declared } } : {}) };
  });
  // Each area's own lists' primary action (mold_v0-237): its Settings tab and its Records page (no tab declares theirs).
  if (b) views.areaActions = Object.fromEntries(b.areas.map((a) => {
    const r = areaListAction(a, (x) => addable.has(x));
    return [a.name, { ...(r.action ? { action: { kind: r.action.kind, label: r.action.label ?? null, area: r.action.area } } : {}), ...(r.reason ? { no_action: { reason: r.reason, declared: r.declared } } : {}) }];
  }));
  // The generated tools a workspace's client sees (mold_v0-106: the guide groups the tools by what they reach).
  mcp.tools = catalog.tools.filter((t) => t.door === "workspace" && !t.admin_only).map((t) => ({ name: t.name, pack: t.pack, op: t.op, area: t.area ?? null, kind: t.kind ?? null }));
  mcp.records = [...RECORD_TOOL_NAMES];
}
// mold_v0-303: recipes, programs a person or a schedule starts, and acceptance tests that run a recipe, across the build:
// a recipe's id is one pack's; a test's recipe is one the build declares (its cases among its files); a start_program
// action or schedule names a declared program people may start (src/program-start.ts personStart says the same).
if (loaded.length === entries.length) {
  // mold_v0-305: one pack of the build says where a workspace keeps its own object storage (each pack's declaration is
  // checked against its own areas by src/pack-api.ts validatePack).
  const storageDecls = loaded.filter((p) => p.definition.objectStorage);
  if (storageDecls.length > 1) views.problems.push("packs " + storageDecls.map((p) => p.id).join(" and ") + " both declare object_storage: a workspace's storage is kept in one area (declare it once)");
  const recipeOwner = new Map();
  for (const p of loaded) for (const r of p.definition.recipes ?? []) {
    if (recipeOwner.has(r.id)) views.problems.push("pack " + p.id + ": recipe " + r.id + " is already pack " + recipeOwner.get(r.id).pack + "'s");
    else recipeOwner.set(r.id, { pack: p.id, files: (r.files ?? []).map((f) => f.path) });
  }
  const programOf = new Map();
  for (const p of loaded) for (const pr of p.definition.programs ?? []) programOf.set(pr.id, pr.config ?? {});
  for (const p of loaded) for (const pr of p.definition.programs ?? []) {
    const t = pr.config?.acceptance?.test;
    if (!t || typeof t !== "object" || t.recipe === undefined) continue;
    const rid = typeof t.recipe === "string" ? t.recipe : t.recipe?.id;
    const rec = recipeOwner.get(rid);
    if (!rec) views.problems.push("pack " + p.id + ": program " + pr.id + ": acceptance.test.recipe " + JSON.stringify(rid) + " is not a recipe the build's packs declare (recipes)");
    else if (typeof t.cases_path === "string" && !rec.files.includes(t.cases_path)) views.problems.push("pack " + p.id + ": program " + pr.id + ": acceptance.test.cases_path " + t.cases_path + " is not a file of recipe " + rid);
  }
  const peopleStart = (id) => {
    const c = programOf.get(id);
    if (!c) return "is not a program the build's packs declare (programs)";
    // mold_v0-303: a program with steps only people start (spawned_by []) runs in a session permitted to spawn exactly it.
    return null;
  };
  for (const p of loaded) {
    for (const ar of p.definition.recordAreas ?? []) for (const x of ar?.detail?.actions ?? []) {
      if (x?.kind !== "start_program") continue;
      const why = peopleStart(x.program);
      if (why) views.problems.push("pack " + p.id + ": record area " + ar.name + "'s page: action start_program: program " + x.program + " " + why);
    }
    for (const sc of p.definition.schedules ?? []) if (sc?.start_program) {
      const why = peopleStart(sc.start_program.program);
      if (why) views.problems.push("pack " + p.id + ": schedule " + sc.name + ": start_program: program " + sc.start_program.program + " " + why);
    }
  }
}
process.stdout.write("\\n" + MARK + " " + JSON.stringify({ packs: out, views, mcp }) + "\\n");
`);
    // The packs' pack.json files go in a file (an argument is limited to 128 KiB); the answer comes back on a line marked
    // with a one-time word, so nothing a pack's entry prints while it loads can stand in for it.
    const input = path.join(dir, "input.json"), mark = `PACK_DEFINITIONS_${randomBytes(12).toString("hex")}`;
    writeFileSync(input, JSON.stringify([PACK_API, path.join(ROOT, "src", "pack-manifest.ts"), path.join(ROOT, "src", "metric-spec.ts"),
      packs.map((p) => [p.id, p.json, p.manifest.entry === null ? null : path.join(p.dir, p.manifest.entry)]),
      Object.fromEntries(packs.map((p) => [p.id, p.pages.filter((pg) => pg.area === "app").map((pg) => pg.id)])),
      path.join(ROOT, "src", "mcp-catalog.ts"), path.join(ROOT, "src", "shell-tools.ts"), path.join(ROOT, "src", "source-offer.ts"),
      WORDS_ENGINE, resolveWords([appWords, hostWords, ...packs.map((p) => p.manifest.words)]), profile.name, path.join(ROOT, "src", "pack-guide.ts"), Object.values(GUIDE_TITLES), path.join(ROOT, "src", "staff-docs.ts"), path.join(ROOT, "src", "check-spec.ts")]));
    const r = spawnSync(tsx, [script, input, mark], { cwd: ROOT, encoding: "utf8", timeout: 120_000, maxBuffer: 64 * 1024 * 1024 });
    const line = (r.stdout ?? "").split("\n").findLast((l) => l.startsWith(`${mark} `));
    if (r.status !== 0 || !line) { fail("packs", `loading the packs' definitions failed: ${r.error ? `${r.error.code ?? ""} ${r.error.message} ` : ""}${((r.stderr ?? "") + (r.stdout ?? "")).trim().split("\n").slice(-6).join(" | ").slice(0, 1200)}`); return {}; }
    const { packs: got, views, mcp } = JSON.parse(line.slice(mark.length + 1));
    for (const pr of views.problems) fail("packs", pr);
    for (const pr of mcp.problems) fail("packs", pr);
    packViews = views;
    withheld = mcp.withheld;
    guideTools = { tools: mcp.tools, records: mcp.records };
    const empty = { declared: {}, areas: [], credentials: [], onboarding: [], metrics: [], argRefs: [], kinds: [], checks: [], guide: null, facts: null };
    for (const [id, v] of Object.entries(got)) {
      if (v.json !== undefined) { for (const pr of v.json) fail(`packs/${id}/pack.json`, pr); got[id] = empty; }
      else if (v.error !== undefined) { fail(`packs/${id}`, `its definition does not load: ${v.error}`); got[id] = empty; }
      else for (const pr of [...(v.guide?.problems ?? []), ...(v.staff ?? [])]) fail(`packs/${id}/pack.json`, pr);
    }
    // A declared kind's programs are files of the pack (a workspace-harness kind's entry and validator).
    for (const p of packs) for (const k of got[p.id]?.kinds ?? []) for (const f of [k.entry, k.validator])
      if (f && !existsSync(path.join(p.dir, f))) fail(`packs/${p.id}`, `job kind ${k.name}: ${f} is not a file of the pack`);
    return got;
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}
/**
 * mold_v0-325: what the console shows of the log drains (src/log-drain-health.ts): the areas they fill and the tabs that
 * read one (an overview whose charts' metrics are over one, an area tab over one), which show the drain's state above
 * them. Nothing when the build has no log-drain receiver (the generated file is as before).
 */
function drainConsole() {
  const areas = [...new Set((developerFacts?.webhooks_in ?? []).filter((r) => r.log_drain).flatMap((r) => [r.area, ...(r.log_drain.compare?.area ? [r.log_drain.compare.area] : [])]))];
  if (!areas.length) return {};
  const over = new Map((packViews.metrics ?? []).map((m) => [`${m.pack}/${m.name}`, m.over]));
  const chartAreas = (pack, names) => (names ?? []).flatMap((n) => (packViews.charts ?? []).find((c) => c.pack === pack && c.name === n)?.metrics ?? []).map((m) => over.get(`${pack}/${m}`));
  const tabs = (packViews.tabs ?? []).filter((t) => (t.kind === "overview" && !(t.include ?? []).length && chartAreas(t.pack, t.charts).some((a) => areas.includes(a)))
    || (t.kind === "area" && (areas.includes(t.area) || (t.areas ?? []).some((a) => areas.includes(a.area))))).map((t) => `${t.pack}/${t.id}`);
  // mold_v0-347: a drain set up in a connect tab's panels: the notices send people to that tab, by its label.
  const linked = [...LINKED_RECEIVERS.values()].find((l) => l.drain);
  const tab = linked ? shownTabs().find((t) => t.pack === linked.pack && t.id === linked.tab) : null;
  return { drains: { areas, tabs, ...(tab ? { setup: { href: tabUrl(tab), label: [sectionParent(tab)?.label, tab.label].filter(Boolean).join(" › ") } } : {}) } };
}
/** The build's metrics, charts and tabs (mold_v0-063, 058), as checked across every pack by src/metric-spec.ts. */
let packViews = { problems: [], metrics: [], charts: [], tabs: [] };
/**
 * The generated MCP tools the packs' mcp settings withhold (mold_v0-067, src/mcp-catalog.ts WithheldTool): their
 * console tabs are left out of the sidebar, as their routes answer 404 (src/mcp-withheld.ts). An area whose list tool
 * is withheld has no Records entry and no area tab; a pack whose runs list is withheld has no runs tab.
 */
let withheld = [];
/** The generated tools a workspace's client sees, and the shell's record tools (mold_v0-106: the guide's MCP tools page). */
let guideTools = { tools: [], records: [] };
const listWithheld = (area, op = "list") => withheld.some((w) => w.area === area && w.op === op);
/**
 * The console's view of an area's contract (mold_v0-234, mold_v0-235; the server decides, src/record-areas.ts
 * exportRoles and importRoles): who may export it (the contract's export roles that may read it) and who may import a
 * file into it (the contract's import roles that may add and change its records). Only when the area declares a
 * contract: an area without one keeps today's (export as read, no import) and adds nothing here.
 */
const ROLES_ORDER = ["viewer", "member", "billing", "owner"], WRITERS = ["member", "billing", "owner"];
function contractRoles(a) {
  const g = a.contract?.actions;
  if (!g) return {};
  const p = a.permissions ?? {};
  const of = (x) => (Array.isArray(x) ? ROLES_ORDER.filter((r) => x.includes(r)) : []);
  const read = of(p.read ?? ROLES_ORDER);
  const create = of(p.create ?? WRITERS).filter((r) => r !== "viewer"), update = of(p.update ?? WRITERS).filter((r) => r !== "viewer");
  const imp = a.scope === "workspace" ? of(g.import).filter((r) => create.includes(r) && update.includes(r)) : [];
  return { export_roles: of(g.export).filter((r) => read.includes(r)), ...(imp.length ? { import_roles: imp } : {}) };
}
const runsWithheld = (pack) => withheld.some((w) => w.pack === pack && w.op === "list_runs");
const defsByPack = readDefinitions();
/**
 * The build's workspace_files repositories (mold_v0-283: files an agent writes into a workspace, turned into rows), as
 * <pack>/<name>: the admin console's Data repositories page (/admin/repositories) and its sidebar entry exist only with
 * one. Shared lists are staff-kept platform records, never a repository's.
 */
const workspaceFilesRepositories = packs.flatMap((p) => Object.entries(p.json?.repositories ?? defsByPack[p.id]?.repositories ?? {})
  .filter(([, r]) => r?.kind === "workspace_files").map(([n]) => `${p.id}/${n}`));
// A tab's primary action (mold_v0-208) never offers what the pack withholds from a workspace (its mcp settings): a job
// kind whose start tool is withheld, a record area whose create tool is. The console would only hide the button.
for (const t of packViews.tabs ?? []) {
  const a = t.action;
  if (!a) continue;
  const kinds = a.kind === "start_run" ? [...(a.job_kind ? [a.job_kind] : []), ...(a.job_kinds ?? [])] : [];
  for (const k of kinds) if (withheld.some((w) => w.pack === t.pack && w.op === "start" && w.kind === k))
    fail("packs", `pack ${t.pack}: tab ${t.id}: action start_run: job kind ${k}'s start tool is withheld (mcp): a workspace cannot start it`);
  if (a.kind === "create_record" && listWithheld(a.area, "create"))
    fail("packs", `pack ${t.pack}: tab ${t.id}: action create_record: ${a.area}'s create tool is withheld (mcp): a workspace cannot add to it`);
}
/**
 * The features registry (mold_v0-219, src/features.json; the server's src/features.ts reads the same): each flag's
 * setting (profile.json `features`, else its legacy key, else the default), whether the packs ask for it (the same
 * signals as the server's featureRequested and the factory's lib/features.py) and whether it is on. The console's pages,
 * sidebar entries and Settings tabs below read FEATURE_ON; web/src/config/features.generated.ts carries it.
 */
const FEATURE_SETTING = {}, FEATURE_REQUESTED = {}, FEATURE_ON = {};
{
  const legacy = (path_) => path_.split(".").reduce((v, k) => (v && typeof v === "object" ? v[k] : undefined), profile);
  const jsons = packs.map((p) => p.json ?? {});
  // A pack's declarations as the build reads them (its pack.json, or a code pack's definePack: defsByPack).
  const areas = packs.flatMap((p) => defsByPack[p.id]?.areas ?? p.json?.record_areas ?? []);
  const kinds = [...jsons.flatMap((j) => [...(j.job_kinds ?? []), ...(j.agent_job_kinds ?? [])]), ...packs.flatMap((p) => defsByPack[p.id]?.kinds ?? [])];
  const creds = packs.flatMap((p) => defsByPack[p.id]?.credentials ?? p.json?.credentials ?? []);
  const owned = new Set(jsons.flatMap((j) => j.host?.schema?.tables ?? []));
  for (const f of FEATURE_REGISTRY) {
    const fromFeatures = profile.features?.[f.id];
    const fromLegacy = f.legacy ? legacy(f.legacy) : undefined;
    if (typeof fromFeatures === "boolean" && typeof fromLegacy === "boolean" && fromFeatures !== fromLegacy)
      fail(rel(PROFILE_FILE), `features.${f.id} is ${fromFeatures} but ${f.legacy} says ${fromLegacy}: say it once (features.${f.id})`);
    FEATURE_SETTING[f.id] = typeof fromFeatures === "boolean" ? fromFeatures : typeof fromLegacy === "boolean" ? fromLegacy : f.default;
  }
  const asks = {
    always: () => true,
    // mold_v0-271: the staff Records group lists the recipes page (a pack's or the profile's console.admin_records);
    // mold_v0-327: or a pack declares recipes of its own (src/features.ts and lib/features.py say the same).
    recipes: () => adminRecordsMembers(declaredAdminRecords().entries).includes("recipes") || packs.some((p) => (defsByPack[p.id]?.recipes ?? p.json?.recipes ?? []).length > 0),
    // mold_v0-282: a shared area declares a repository or a database field (src/features.ts and lib/features.py say the same).
    resources: () => areas.some((a) => a.scope === "platform" && (a.fields ?? []).some((x) => x.type === "repository" || x.type === "database")),
    // mold_v0-305: a pack declares object_storage (src/features.ts and lib/features.py say the same).
    workspace_storage: () => jsons.some((j) => j.object_storage !== undefined),
    // mold_v0-316: asked for wherever the workspace agent is on (src/features.ts and lib/features.py say the same).
    agent: () => FEATURE_ON.agent_harness === true,
    credentials: () => creds.length > 0,
    email: () => jsons.some((j) => !!j.email && (j.email.sender?.allow === true || !!j.email.intake)),
    clocks: () => areas.some((a) => a.scope === "workspace" && (a.clocks ?? []).length > 0),
    alerts: () => areas.some((a) => !!a.due) || (FEATURE_SETTING.record_clocks && asks.clocks()),
    private_network: () => kinds.some((k) => k.private_network === true || k.on_premises === true),
    developer_surface: () => jsons.some((j) => j.developer_surface !== undefined),
    checks: () => jsons.some((j) => (j.checks ?? []).length > 0),
    encrypted: () => areas.some((a) => (a.fields ?? []).some((x) => x.encrypted === true)),
    no_engine: () => !["products", "scenarios", "simulations", "agent_sessions"].every((t) => owned.has(t)),
    documents: () => areas.some((a) => (a.fields ?? []).some((x) => x.type === "file" || x.preview === "document")),
    // mold_v0-256: also a tab column computed from related records, or an area whose Key follows its Title.
    layouts: () => areas.some((a) => !!a.detail || a.key_from_title === true || (a.fields ?? []).some((x) => x.copyable === true || x.display === "chips"))
      || jsons.some((j) => (j.tabs ?? []).some((t) => (t.columns ?? []).some((c) => c && typeof c === "object" && "related" in c))),
    // mold_v0-260 (src/features.ts gapAsks says the same for the server, lib/features.py for the factory).
    record_inputs: () => kinds.some((k) => !!k.input_from_record),
    wide_lists: () => areas.some((a) => (a.list_columns?.length ?? 0) > 8) || jsons.some((j) => (j.tabs ?? []).some((t) => (t.columns?.length ?? 0) > 8)),
    record_rules: () => areas.some((a) => (a.on_save?.length ?? 0) > 0 || (a.fields ?? []).some((x) => !!x.where)) || kinds.some((k) => (k.args ?? []).some((x) => !!x.where)),
    credential_sets: () => creds.some((c) => !!c.entries || c.bound_to === "tenant"),
    home_cards: () => jsons.some((j) => (j.tabs ?? []).some((t) => t.kind === "overview" && (t.include ?? []).includes("setup")
      && ((t.sparklines?.length ?? 0) > 4 || (t.rail ?? []).some((x) => x === "recent_runs" || x === "attention")))),
  };
  for (const f of FEATURE_REGISTRY) {
    FEATURE_REQUESTED[f.id] = asks[f.requested_by]();
    FEATURE_ON[f.id] = FEATURE_SETTING[f.id] && FEATURE_REQUESTED[f.id];
  }
  // mold_v0-262: the team roles (the app's profile.json, else the one pack that declares them), only while teams is on.
  {
    const declaring = jsons.filter((j) => j.team_roles !== undefined);
    if (declaring.length > 1 && !profileTeamRoles) fail("packs", `team_roles: ${declaring.map((j) => j.id).join(" and ")} both declare them: declare them once (a pack, or the app's profile.json)`);
    for (const j of declaring) { const bad = teamRolesProblem(j.team_roles); if (bad) fail(`packs/${j.id}`, `team_roles: ${bad}`); }
    const roles = profileTeamRoles ?? declaring[0]?.team_roles ?? null;
    if (roles && FEATURE_ON.teams && !teamRolesProblem(roles)) profile.team_roles = roles.map((r) => ({ id: r.id, label: r.label.trim(), level: r.level }));
  }
  // What a flag may not do (the factory's lib/features.py says the same before a build).
  // mold_v0-260: a list past 8 columns, a reference's where or a check on save, a credential's entries or a tenant
  // binding need their flag: none of them is quietly dropped.
  for (const [id, what] of [["wide_lists", "a list with more than 8 columns"], ["record_rules", "a reference field's where or an area's on_save"], ["credential_sets", "a credential with entries or bound to a tenant"]])
    if (!FEATURE_SETTING[id] && FEATURE_REQUESTED[id]) fail(rel(PROFILE_FILE), `features.${id} is off but a pack declares ${what}: turn it on (features.${id} = true) or take the declaration out`);
  // mold_v0-260: a home tab's rail past 2 cards, its recent_runs and attention cards and a fifth headline number are
  // overview_cards' (the pack schema takes them): while it is off they are refused as they always were.
  if (!FEATURE_SETTING.overview_cards) for (const p of packs) for (const [i, t] of (p.json?.tabs ?? []).entries()) {
    if (!t || t.kind !== "overview" || !(t.include ?? []).includes("setup")) continue;
    const at = `packs/${p.id}/pack.json`;
    if ((t.rail ?? []).length > 2) fail(at, `tabs[${i}].rail: Too big: a home tab's rail takes at most 2 cards (4 with features.overview_cards)`);
    else for (const x of t.rail ?? []) if (x === "recent_runs" || x === "attention") fail(at, `tabs[${i}].rail: ${x} is a card of features.overview_cards, which is off`);
    if ((t.sparklines ?? []).length > 4) fail(at, `tabs[${i}].sparklines: 1 to 4 metric names on a list tab (its cards), up to 4 on a home tab (5 with features.overview_cards)`);
  }
  // mold_v0-282: a repository or database field with record_resources off would be a field nothing checks or creates.
  if (!FEATURE_SETTING.record_resources && FEATURE_REQUESTED.record_resources)
    fail(rel(PROFILE_FILE), "features.record_resources is off but a pack declares a repository or database field: turn it on (features.record_resources = true) or take the field out");
  if (!FEATURE_SETTING.encrypted_fields && FEATURE_REQUESTED.encrypted_fields)
    fail(rel(PROFILE_FILE), "features.encrypted_fields is false but a pack declares an encrypted field: turning it off would store those values in the clear (take encrypted: true off the field first)");
  if (!FEATURE_SETTING.customer_key_vault) {
    const need = jsons.flatMap((j) => (j.job_kinds ?? []).concat(j.agent_job_kinds ?? []).flatMap((k) => (k.credentials ?? [])
      .filter((c) => !(j.credentials ?? []).some((x) => x.name === c && x.optional)).map((c) => `${j.id}.${c}`)));
    if (need.length) fail(rel(PROFILE_FILE), `features.customer_key_vault is false but job kinds need the workspace credentials ${[...new Set(need)].slice(0, 5).join(", ")}: nobody could give them`);
  }
  if (!FEATURE_ON.record_clocks) for (const j of jsons) {
    const uses = JSON.stringify([j.metrics ?? [], j.charts ?? [], j.tabs ?? []]).match(/"clock"\s*:/);
    if (uses && FEATURE_REQUESTED.record_clocks) fail(`packs/${j.id}`, "a metric, chart or tab counts by a clock, but features.record_clocks is false: take it out, or leave the clocks on");
  }
  if (FEATURE_ON["audit.sign"] && !FEATURE_ON["audit.data"] && !FEATURE_ON["audit.platform"])
    fail(rel(PROFILE_FILE), "features audit.sign is on with neither audit trail: chain and sign signs audit.data or audit.platform, so turn one on");
}
const recordAreas = packs.flatMap((p) => (defsByPack[p.id]?.areas ?? []).map((a) => ({ pack: p.id, ...a })));
/** The credential fields the packs declare (mold_v0-034): the console's Settings › Credentials tab appears when there is one (and customer_key_vault is on, mold_v0-219). */
const credentialFields = !FEATURE_ON.customer_key_vault ? [] : packs.flatMap((p) => (defsByPack[p.id]?.credentials ?? []).map((c) => ({ pack: p.id, ...c })));
/** The onboarding steps the packs declare (mold_v0-011): the console's Setup page asks for them only when there is one. */
const onboardingSteps = packs.flatMap((p) => (defsByPack[p.id]?.onboarding ?? []).map((st) => ({ pack: p.id, ...st })));
/** Every reference an area makes: its links and its reference fields (mold_v0-057). */
const linksOf = (a) => [...(a.links ?? []), ...a.fields.filter((f) => f.type === "reference" && !(a.links ?? []).some((l) => l.field === f.name)).map((f) => ({ field: f.name, area: f.to }))];
/** Job kinds (mold_v0-041) and due-date areas (mold_v0-035): the console's Schedules and Notices pages appear with one. */
const jobKindCount = packs.reduce((n, p) => n + (defsByPack[p.id]?.kinds ?? []).filter((k) => k.runner === "workspace-harness").length, 0);
/** mold_v0-303: the packs' schedules that start an agent session or a program: the Schedules page appears with one too. */
const sessionScheduleCount = packs.reduce((n, p) => n + (defsByPack[p.id]?.sessionSchedules ?? 0), 0);
// due dates and clocks (mold_v0-191) post notices: the scheduled_alerts flag's (mold_v0-219)
const dueAreaCount = !FEATURE_ON.scheduled_alerts ? 0 : recordAreas.filter((a) => a.due || (FEATURE_ON.record_clocks && a.clocks?.length)).length;
/**
 * Kinds that may need a workspace's private network (mold_v0-036), or declare on_premises (mold_v0-354): Settings ›
 * Credentials then shows the on-premises runner.
 * Counted only where the app's profile turns on-premises runners on (mold_v0-205, profile.json `onprem_runners: true`;
 * off by default): off, no runner section, admin tab, guide page or Credentials entry for them.
 */
const privateNetworkKindCount = !FEATURE_ON.onprem_runners ? 0
  : packs.reduce((n, p) => n + (defsByPack[p.id]?.kinds ?? []).filter((k) => k.on_premises).length, 0);
/**
 * The shell pages this build's customer console hides (mold_v0-130, src/console-pages.ts): the packs' pack.json `console`
 * and the app's profile.json `console`, joined. Each leaves the /app sidebar (below, the tabs, nav-config.ts) and redirects
 * to /app (pack-routes.generated.json).
 */
for (const p of packs) if (p.json?.console !== undefined) for (const b of consoleProblems(p.json.console, "pack.json")) fail(`packs/${p.id}`, b);
const HIDDEN = hiddenPages([...packs.map((p) => p.json?.console), profileConsole]);
/**
 * mold_v0-340: Billing's in-page tabs as one pack's console.billing names them (src/console-pages.ts BILLING_TABS), resolved
 * against the build: Alerts only with scheduled_alerts on, Settings' Teams only with teams on. null: Billing as it was.
 */
const BILLING = (() => {
  const by = packs.filter((p) => p.json?.console?.billing !== undefined);
  if (!by.length) return null;
  if (by.length > 1) fail("packs", `console.billing: packs ${by.map((p) => p.id).join(" and ")} both declare Billing's tabs: declare them once`);
  const tabs = billingEntries(by[0].json.console.billing)
    .filter((t) => t.id !== "alerts" || FEATURE_ON.scheduled_alerts)
    .map((t) => ({ id: t.id, ...(t.label ? { label: t.label } : {}), ...(t.settings_teams && FEATURE_ON.teams ? { settings_teams: true } : {}),
      ...(t.with_alerts && FEATURE_ON.scheduled_alerts ? { with_alerts: true } : {}) }));
  return { pack: by[0].id, tabs };
})();
const billingHas = (id) => !!BILLING?.tabs.some((t) => t.id === id);
/** mold_v0-340: the Settings tabs that live in Billing instead (their id -> Billing's address for them). */
// mold_v0-346: the alerts below the budget rules (with_alerts) leave Settings for Billing's rules tab.
const MOVED_SETTINGS = { ...(billingHas("alerts") ? { alerts: "/app/billing?tab=alerts" } : BILLING?.tabs.some((t) => t.with_alerts) ? { alerts: "/app/billing?tab=rules" } : {}), ...(BILLING?.tabs.some((t) => t.settings_teams) ? { teams: "/app/billing?tab=teams" } : {}) };
/**
 * The staff sidebar's Records group as declared (mold_v0-271, src/console-pages.ts ADMIN_RECORDS_PAGES): the profile's
 * console.admin_records, else the one pack's that says it; null when none does (the group lists every shared area, as
 * before). Resolved against the build where the sidebar is written (recordAdminNav).
 */
function declaredAdminRecords() {
  if (profileConsole?.admin_records) return { at: `${rel(PROFILE_FILE)} console.admin_records`, entries: adminRecordsEntries(profileConsole.admin_records) };
  const by = packs.filter((p) => p.json?.console?.admin_records !== undefined);
  if (!by.length) return { at: null, entries: [] };
  return { at: `packs/${by[0].id}/pack.json console.admin_records`, entries: adminRecordsEntries(by[0].json.console.admin_records), packs: by.map((p) => p.id) };
}
{
  const d = declaredAdminRecords();
  if ((d.packs?.length ?? 0) > 1) fail("packs", `console.admin_records: packs ${d.packs.join(" and ")} both declare the staff Records group: declare it once (one pack, or the app's profile.json)`);
  // The server reads which staff pages the group lists (src/features.ts: workspace_recipes is asked for by it): every
  // list it names, an entry of in-page tabs (mold_v0-281) by its members.
  if (d.at) profile.admin_records = { show: adminRecordsMembers(d.entries) };
}
/** The shell's console sections shown from the start (mold_v0-171, src/console-pages.ts SHOWABLE_SECTIONS): `console.show`, joined. */
const SHOWN_SECTIONS = shownSections([...packs.map((p) => p.json?.console), profileConsole]);
/**
 * The access-request form's own fields (mold_v0-102, src/access-request.ts): the packs' pack.json `access_request` in pack
 * order (a key once in a build), or the app's profile.json `access_request` in their place. [] asks the shell's own only.
 */
const ACCESS_JOINED = (() => {
  const r = joinAccessFields(packs.map((p) => ({ id: p.id, spec: p.json?.access_request })), profileAccess);
  for (const pr of r.problems) { const i = pr.indexOf(": "); fail(pr.slice(0, i), pr.slice(i + 2)); }
  return r;
})();
const ACCESS_FIELDS = ACCESS_JOINED.fields;
const workspaceItems = [
  // Credentials (mold_v0-034) is Settings › Credentials since mold_v0-218: the Settings entry below Overview (settingsPage).
  ...(jobKindCount || sessionScheduleCount ? [{ title: "Schedules", url: "/app/schedules", icon: "calendar", items: [] }] : []),
  ...(dueAreaCount ? [{ title: "Notices", url: "/app/notices", icon: "notification", items: [] }] : []),
  // The workspace store's file viewer (mold_v0-056) when a pack has a workspace store.
  ...(packs.some((p) => defsByPack[p.id]?.store) ? [{ title: "Files", url: "/app/files", icon: "page", items: [] }] : []),
].filter((x) => !isHiddenUrl(x.url, HIDDEN));
{
  const owner = new Map();
  for (const a of recordAreas) {
    if (owner.has(a.name)) fail(`packs/${a.pack}`, `record area ${a.name} is already pack ${owner.get(a.name)}'s (area names are unique in a build)`);
    else owner.set(a.name, a.pack);
  }
  for (const a of recordAreas) for (const l of linksOf(a)) {
    if (!owner.has(l.area)) fail(`packs/${a.pack}`, `record area ${a.name} links field ${l.field} to area ${l.area}, which no pack declares`);
    // A shared row is every workspace's: it may not point at one workspace's records (mold_v0-057).
    else if (a.scope === "platform" && recordAreas.find((x) => x.name === l.area)?.scope === "workspace")
      fail(`packs/${a.pack}`, `record area ${a.name} is shared (platform) and its field ${l.field} refers to ${l.area}, a workspace's own area: a shared area may refer to shared areas only`);
  }
  // A job kind's reference argument names an area of this build (mold_v0-057).
  for (const p of packs) for (const x of defsByPack[p.id]?.argRefs ?? [])
    if (!owner.has(x.to)) fail(`packs/${p.id}`, `job kind ${x.kind}'s argument ${x.arg} refers to area ${x.to}, which no pack declares`);
  // The run-results mapping (mold_v0-061) names the record areas a result's check is in.
  for (const p of packs) for (const c of defsByPack[p.id]?.resultChecks ?? [])
    if (!owner.has(c)) fail(`packs/${p.id}`, `run_results.check names ${c}, which is not a record area of this build`);
  // Metrics, charts and tabs were checked across the build with the definitions (src/metric-spec.ts checkViews).
}
refuse();

// ---------- the landing page (mold_v0-091) ----------

/**
 * The landing block the console's / shows (src/landing.ts): a pack's pack.json `landing` with the app's profile.json
 * `landing` over it section by section, and the source offer's footer items (src/source-offer.ts offerFooterItems: the
 * same sentences the install pages' footer says). Both are read through tsx, as the packs' definitions are, and only when
 * there is something to read: with no block, no upstream and no source_offer the page is the neutral one and its footer
 * offers nothing. A pack's own block was checked with its pack.json (src/pack-manifest.ts); the profile's is checked here.
 */
function readLanding() {
  const declaring = packs.filter((p) => p.json && p.json.landing !== undefined);
  if (declaring.length > 1) fail("packs", `packs ${declaring.map((p) => p.id).join(" and ")} both declare a landing block: at most one pack of a build declares one (the app's profile.json landing changes it)`);
  const fromPack = declaring.length === 1 ? declaring[0].json.landing : null;
  const offerPacks = packs.filter((p) => p.manifest.upstream).map((p) => ({ id: p.id, manifest: { name: p.manifest.name, upstream: p.manifest.upstream }, definition: {} }));
  if (fromPack === null && profileLanding === undefined && !offerPacks.length && profile.source_offer === undefined) return { landing: null, offer: [] };
  const tsx = path.join(ROOT, "node_modules", ".bin", "tsx");
  if (!existsSync(tsx)) { fail("landing", `reading the landing block and the source offer needs tsx (${rel(tsx)}): run npm ci`); return { landing: null, offer: [] }; }
  const dir = mkdtempSync(path.join(tmpdir(), "gen-packs-landing-"));
  try {
    const script = path.join(dir, "landing.mts");
    writeFileSync(script, `import { pathToFileURL } from "node:url";
import { readFileSync } from "node:fs";
const [landingApi, offerApi, input] = JSON.parse(readFileSync(process.argv[2], "utf8"));
const { landingProblems, mergeLanding, firstScreenProblems } = await import(pathToFileURL(landingApi).href);
const { sourceOffer, offerFooterItems } = await import(pathToFileURL(offerApi).href);
const packBad = input.pack !== null && landingProblems(input.pack).length > 0;
const profileProblems = input.profile === null ? [] : landingProblems(input.profile);
const landing = packBad || profileProblems.length ? null : mergeLanding(input.pack, input.profile);
// The page the build shows, the pack's block with the profile's over it, is held to the first screen's rule too (mold_v0-164).
if (input.profile !== null) profileProblems.push(...firstScreenProblems(landing));
const offer = offerFooterItems(sourceOffer(input.packs, input.setting ?? undefined));
process.stdout.write("\\n" + process.argv[3] + " " + JSON.stringify({ profileProblems, landing, offer }) + "\\n");
`);
    const inputFile = path.join(dir, "input.json"), mark = `LANDING_${randomBytes(12).toString("hex")}`;
    writeFileSync(inputFile, JSON.stringify([path.join(ROOT, "src", "landing.ts"), path.join(ROOT, "src", "source-offer.ts"),
      { pack: fromPack, profile: profileLanding === undefined ? null : profileLanding, packs: offerPacks, setting: profile.source_offer ?? null }]));
    const r = spawnSync(tsx, [script, inputFile, mark], { cwd: ROOT, encoding: "utf8", timeout: 60_000, maxBuffer: 16 * 1024 * 1024 });
    const line = (r.stdout ?? "").split("\n").findLast((l) => l.startsWith(`${mark} `));
    if (r.status !== 0 || !line) { fail("landing", `reading the landing block failed: ${((r.stderr ?? "") + (r.stdout ?? "")).trim().split("\n").slice(-6).join(" | ").slice(0, 1200)}`); return { landing: null, offer: [] }; }
    const got = JSON.parse(line.slice(mark.length + 1));
    for (const pr of got.profileProblems) fail(rel(PROFILE_FILE), pr);
    return { landing: got.landing, offer: got.offer };
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}
const landingPage = readLanding();
// The client skill (mold_v0-144, src/client-skill-config.ts): at most one pack declares one; checked here, written below.
const skillPacks = packs.filter((p) => p.json?.client_skill !== undefined);
if (skillPacks.length > 1) fail("packs", `packs ${skillPacks.map((p) => p.id).join(" and ")} both declare a client_skill: at most one pack of a build declares one (the app's profile.json client_skill changes it)`);
for (const p of skillPacks) for (const b of clientSkillProblems(p.json.client_skill)) fail(`packs/${p.id}/pack.json`, b);
const clientSkill = mergeClientSkill(skillPacks.length === 1 ? skillPacks[0].json.client_skill : null, profileSkill);
// The request page's form (mold_v0-138, src/landing.ts request_page.form) asks the build's access_request fields by key:
// each a declared one, and every required one asked (else no request it sends could be stored).
{
  const form = landingPage.landing?.request_page?.form ?? {};
  const keys = ACCESS_FIELDS.map((f) => f.key);
  for (const [where, list] of [["request_page.form.fields", form.fields ?? []], ["request_page.form.more.fields", form.more?.fields ?? []]])
    for (const k of list) if (!keys.includes(k)) fail("landing", `${where}: ${k} is not one of the build's access_request fields (${keys.join(", ") || "none declared"})`);
  if (landingPage.landing?.request_page && form.fields) {
    const asked = new Set([...form.fields, ...(form.more?.fields ?? [])]);
    for (const f of ACCESS_FIELDS) if (f.required && !asked.has(f.key)) fail("landing", `request_page.form: ${f.key} is a required access_request field: ask it (fields or more.fields)`);
  }
}

/**
 * The agents the landing page may show (mold_v0-122: the hero's strip of logos, where_you_work): those the build's
 * install pages offer (src/connect-catalog.ts, narrowed by profile.json install_clients), in the catalog's order, each
 * with its short name ("Claude (web & desktop)" -> "Claude"). A where_you_work section that names a client the install
 * pages do not offer is refused: the page would send people to steps that are not there.
 */
const landingClients = [...readFileSync(path.join(ROOT, "src", "connect-catalog.ts"), "utf8").matchAll(/\{ id: "([a-z0-9-]+)", client: "([^"]+)", group: "(chat|agent|editor)"/g)]
  .filter((m) => m[1] !== "header" && (!profile.install_clients || profile.install_clients.includes(m[1])))
  .map((m) => ({ id: m[1], name: m[2].replace(/\s*\([^)]*\)\s*$/, ""), group: m[3] }));
for (const [i, s] of (landingPage.landing?.sections ?? []).entries()) {
  const off = (s.type === "where_you_work" ? s.clients ?? [] : []).filter((c) => !landingClients.some((k) => k.id === c));
  if (off.length) fail("landing", `sections[${i}] (where_you_work).clients: ${off.join(", ")} ${off.length > 1 ? "are" : "is"} not offered by this build's install pages (${landingClients.map((k) => k.id).join(", ")}; profile.json install_clients narrows them)`);
}
/**
 * The landing page's logos (mold_v0-164, src/landing.ts `logos`): each item's `logo` is an image file of the pack that
 * declares the block (packs/<id>/assets/...), an SVG or a PNG of at most LOGO_MAX_BYTES. It is checked (a PNG by its
 * signature; an SVG holds no script, event handler, foreign object, entity, or link to anything but itself, so it is a
 * picture and nothing else, even opened on its own), measured (the page reserves its box, so the row never shifts) and
 * copied to the console's public files under its content's hash (web/public/landing/<sha>.<ext>); the generated block
 * names it there as `image` {src, width, height}. Files there that no logo names are removed (--check: stale).
 */
const LOGO_DIR = path.join(OUT, "web", "public", "landing");
const LOGO_MAX = 30 * 1024;
const logoFiles = new Map();
/**
 * profile.json `agent_icon` (mold_v0-252): {light, dark, mask}, each address a file the branding step wrote under
 * web/public/agent-icon/ (light|dark .svg|.png, ?v= the first 12 hex of its sha256); mask (painted in the text colour)
 * only for two SVGs. An SVG there is a plain picture (svgProblem), a PNG at most 64 px a side.
 */
function agentIconProblem(v) {
  if (!v || typeof v !== "object" || Array.isArray(v) || Object.keys(v).sort().join() !== "dark,light,mask" || typeof v.mask !== "boolean")
    return "{light, dark, mask}, as the factory's branding step writes it (branding.py set --agent-icon)";
  for (const theme of ["light", "dark"]) {
    const m = /^\/agent-icon\/(light|dark)\.(svg|png)\?v=([0-9a-f]{12})$/.exec(String(v[theme]));
    if (!m || m[1] !== theme) return `${theme}: an address /agent-icon/${theme}.svg|png?v=<hash>`;
    if (v.mask && m[2] !== "svg") return "mask is for an icon drawn in currentColor, an SVG in both themes";
    const file = path.join(ROOT, "web", "public", "agent-icon", `${theme}.${m[2]}`), st = lstatOr(file);
    if (!st || !st.isFile()) return `${theme}: web/public/agent-icon/${theme}.${m[2]} is not in the build (run the factory's branding step)`;
    const buf = readFileSync(file);
    if (createHash("sha256").update(buf).digest("hex").slice(0, 12) !== m[3]) return `${theme}: web/public/agent-icon/${theme}.${m[2]} is not the file the profile names (run the branding step again)`;
    if (buf.length > 64 * 1024) return `${theme}: the icon is over 64 KB`;
    if (m[2] === "svg") { const bad = svgProblem(buf.toString("utf8")); if (bad) return `${theme}: ${bad}`; }
    else if (!(buf.length > 24 && buf.subarray(1, 4).toString("latin1") === "PNG" && buf.readUInt32BE(16) <= 64 && buf.readUInt32BE(20) <= 64)) return `${theme}: not a PNG of at most 64 px a side`;
  }
  return null;
}
/**
 * profile.json `avatar_palette` (mold_v0-275): 3 to 8 colours #RRGGBB, each once, each dark enough for white initials
 * (WCAG 4.5:1, as branding.py derives and checks them).
 */
function avatarPaletteProblem(v) {
  if (!Array.isArray(v) || v.length < 3 || v.length > 8) return "a list of 3 to 8 colours #RRGGBB, as the factory's branding step writes it (branding.py set --avatar-colors)";
  const bad = v.filter((c) => typeof c !== "string" || !/^#[0-9A-Fa-f]{6}$/.test(c));
  if (bad.length) return `each colour is #RRGGBB (not ${bad.map((c) => JSON.stringify(c)).join(", ").slice(0, 120)})`;
  if (new Set(v.map((c) => c.toUpperCase())).size !== v.length) return "each colour once";
  const lum = (c) => { const [r, g, b] = [1, 3, 5].map((i) => { const x = parseInt(c.slice(i, i + 2), 16) / 255; return x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const light = v.filter((c) => 1.05 / (lum(c) + 0.05) < 4.5);
  if (light.length) return `white initials must read at 4.5:1 on every colour; too light: ${light.join(", ")}`;
  return null;
}
function svgProblem(text) {
  if (/<script\b|<foreignObject\b|<!ENTITY|<!DOCTYPE|<\?xml-stylesheet/i.test(text)) return "an SVG with a script, a foreign object, a doctype or an entity is not a picture: save it as a plain SVG";
  if (/\son[a-z]+\s*=/i.test(text)) return "an SVG with an event handler (on...=) is not a picture";
  if (/(?:xlink:)?href\s*=\s*["']\s*(?!#)/i.test(text) || /url\(\s*["']?\s*(?!#)/i.test(text)) return "an SVG that links or loads anything but its own parts (href, url()) is refused: embed nothing, link nothing";
  if (!/<svg\b/i.test(text)) return "not an SVG";
  return null;
}
function svgSize(text) {
  const root = /<svg\b[^>]*>/i.exec(text)?.[0] ?? "";
  const attr = (k) => new RegExp(`\\s${k}\\s*=\\s*["']([^"']*)["']`, "i").exec(root)?.[1];
  const vb = attr("viewBox")?.trim().split(/[\s,]+/).map(Number);
  if (vb && vb.length === 4 && vb[2] > 0 && vb[3] > 0) return { width: vb[2], height: vb[3] };
  const num = (v) => (v && /^\d+(\.\d+)?(px)?$/.test(v.trim()) ? parseFloat(v) : NaN);
  const w = num(attr("width")), h = num(attr("height"));
  return w > 0 && h > 0 ? { width: w, height: h } : null;
}
{
  const declaringPack = packs.find((p) => p.json && p.json.landing !== undefined) ?? null;
  for (const [i, s] of (landingPage.landing?.sections ?? []).entries()) {
    if (s.type !== "logos") continue;
    s.items = s.items.map((it, k) => {
      const { logo, ...rest } = it;
      if (!logo) return rest;
      const at = `sections[${i}] (logos).items[${k}].logo`;
      if (!declaringPack) { fail("landing", `${at}: a logo is a file of the pack that declares the landing block (packs/<id>/assets/), and no pack of this build declares one`); return rest; }
      const file = path.join(declaringPack.dir, logo), where = `packs/${declaringPack.id}/${logo}`;
      const st = lstatOr(file);
      if (!st || !st.isFile()) { fail("landing", `${at}: ${where} is not a file of the pack`); return rest; }
      if (st.size > LOGO_MAX) { fail("landing", `${at}: ${where} is ${Math.ceil(st.size / 1024)} KB: at most ${LOGO_MAX / 1024} KB (optimise it, or save a PNG about 96 px high)`); return rest; }
      const buf = readFileSync(file);
      let size = null;
      if (logo.endsWith(".png")) {
        const ok = buf.length > 24 && buf.subarray(0, 8).equals(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])) && buf.subarray(12, 16).toString("latin1") === "IHDR";
        if (!ok) { fail("landing", `${at}: ${where} is not a PNG`); return rest; }
        size = { width: buf.readUInt32BE(16), height: buf.readUInt32BE(20) };
      } else {
        const text = buf.toString("utf8");
        const bad = svgProblem(text);
        if (bad) { fail("landing", `${at}: ${where}: ${bad}`); return rest; }
        size = svgSize(text);
        if (!size) { fail("landing", `${at}: ${where}: its <svg> needs a viewBox (or a width and a height in px), so the page can reserve its box`); return rest; }
      }
      const name = `${createHash("sha256").update(buf).digest("hex").slice(0, 16)}${path.extname(logo)}`;
      logoFiles.set(name, buf);
      return { ...rest, image: { src: `/landing/${name}`, width: Math.round(size.width * 100) / 100, height: Math.round(size.height * 100) / 100 } };
    });
  }
}
/** The hero section of the build's block, if it picks one (the welcome email's pitch is its subheadline). */
const landingHero = (landingPage.landing?.sections ?? []).find((s) => s.type === "hero") ?? null;
refuse();

// ---------- the share image (mold_v0-093) ----------

/**
 * What a shared link to this build shows (web/src/features/site/share-image.tsx draws it): the landing page's own words
 * (the hero's headline, else the profile's tagline; its sub-headline, else the console's description unless it only
 * repeats the headline: as web/src/features/site/landing.tsx resolves them) beside the profile's name, and an alternative
 * text in the same words. A brand that has its own picture (the factory's branding step copies it to brand/share-image.png:
 * a 1200x630 PNG of at most 1 MB) is served as it is instead, with the console's description as its alternative text.
 */
function readShareImage() {
  // The hero: the block's own (a block of ordered sections names it by its type).
  const block = landingPage.landing ?? {};
  const hero = block.hero ?? (Array.isArray(block.sections) ? block.sections.find((x) => x?.type === "hero") : null) ?? {};
  // The whole headline as the page shows it: its highlighted end too (mold_v0-138).
  const headline = [hero.headline ?? profile.short_description, hero.headline_highlight].filter(Boolean).join(" ").trim();
  const sub = hero.subheadline ?? (profile.console_description.toLowerCase().includes(headline.toLowerCase()) ? null : profile.console_description);
  const sentence = (t) => /[.!?…]$/.test(t) ? t : `${t}.`;
  const drawnAlt = [headline.toLowerCase().startsWith(profile.name.toLowerCase()) ? headline : `${profile.name}: ${headline}`, sub].filter(Boolean).map(sentence).join(" ");
  const spec = { alt: drawnAlt, name: profile.name, headline, subheadline: sub ?? null, brand: null };
  const file = path.resolve(opt("--share-image") ?? path.join(ROOT, "brand", "share-image.png"));
  const st = lstatOr(file), where = rel(file);
  if (!st) return spec;
  if (!st.isFile()) { fail(where, "the brand's share image must be a file (not a link or a directory)"); return spec; }
  if (st.size > 1024 * 1024) { fail(where, `the brand's share image is ${Math.ceil(st.size / 1024)} KB: at most 1024 KB`); return spec; }
  const png = readFileSync(file);
  const isPng = png.length > 24 && png.subarray(0, 8).equals(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])) && png.subarray(12, 16).toString("latin1") === "IHDR";
  if (!isPng) { fail(where, "the brand's share image must be a PNG"); return spec; }
  const [w, h] = [png.readUInt32BE(16), png.readUInt32BE(20)];
  if (w !== 1200 || h !== 630) { fail(where, `the brand's share image is ${w}x${h}: it must be 1200x630`); return spec; }
  return { ...spec, alt: profile.console_description, brand: { png: png.toString("base64"), sha256: createHash("sha256").update(png).digest("hex") } };
}
function lstatOr(file) { try { return lstatSync(file); } catch { return null; } }
const shareImage = readShareImage();
refuse();

// ---------- output ----------

const HEADER = "// Generated by scripts/gen-packs.mjs from packs/*/pack.json and profile.json. Do not edit: run `npm run gen:packs`.\n";
const json = (v) => JSON.stringify(v, null, 2);
const importPath = (from, to) => { let r = posix(path.relative(path.dirname(from), to)).replace(/\.ts$/, ".js"); if (!r.startsWith(".")) r = `./${r}`; return r; };

const srcPacks = path.join(OUT, "src", "packs.generated.ts");
const files = new Map();
files.set(srcPacks, HEADER +
  packs.map((p, i) => p.manifest.entry === null ? "" : `import pack${i} from ${JSON.stringify(importPath(srcPacks, path.join(p.dir, p.manifest.entry)))};\n`).join("") +
  `\n/**\n * Every pack in this build, in pack order (by id): its pack.json, the definePack fields its declarations compile to\n` +
  ` * (mold_v0-057; null for none) and its code entry's definePack export (null for a pack.json alone). src/packs.ts merges and checks them.\n */\n` +
  `export const PACKS: readonly { readonly manifest: { id: string; name: string; version: string; entry: string | null; migrations: string | null; words: Record<string, string>; dir: string; upstream?: { repo: string; commit: string; license?: string } }; readonly declared: unknown; readonly definition: unknown }[] = [` +
  (packs.length ? `\n${packs.map((p, i) => `  { manifest: ${JSON.stringify(p.manifest)}, declared: ${Object.keys(defsByPack[p.id]?.declared ?? {}).length ? JSON.stringify(defsByPack[p.id].declared) : "null"}, definition: ${p.manifest.entry === null ? "null" : `pack${i}`} },`).join("\n")}\n` : "") + "];\n");
// The run tools the packs' agent kinds need (mold_v0-072; src/run-tools.ts): the runner image is built with exactly
// these (scripts/install-run-tools.ts, the Dockerfile), each at its pinned version and checksum.
files.set(path.join(OUT, "src", "run-tools.generated.json"), json({
  $comment: "Generated by scripts/gen-packs.mjs from the packs' agent job kinds (agent.tools). Do not edit: run npm run gen:packs. The runner image installs these (scripts/install-run-tools.ts).",
  // The workspace agent (mold_v0-243, src/agent-harness-config.ts) runs its harness's CLI, a pinned run tool, when its flag is on.
  tools: [...new Set([...packs.flatMap((p) => (defsByPack[p.id]?.kinds ?? []).flatMap((k) => k.tools ?? [])), ...(FEATURE_ON.agent_harness ? ["claude-code"] : [])])].sort(),
}) + "\n");
files.set(path.join(OUT, "src", "pack-migrations.generated.ts"), HEADER +
  "/** A host pack's own schema (mold_v0-049): its tables under their own names, its functions, the shell migrations it adopts. */\n" +
  "export interface HostSchema { readonly tables: readonly string[]; readonly functions: readonly string[]; readonly adopts: Readonly<Record<string, string>>; readonly platform_read: readonly string[]; readonly references: Readonly<Record<string, string>>; readonly split?: Readonly<Record<string, string | readonly string[]>> }\n" +
  "/** Pack migration directories (relative to the codebase root), applied after the shell's in this order (src/migrate.ts). */\n" +
  "/** `formerly` (mold_v0-145): the pack ids a database recorded a pack's migrations under before (its config pack's engine.migrations_recorded_as). */\n" +
  `export const PACK_MIGRATION_DIRS: readonly { readonly pack: string; readonly dir: string; readonly schema?: HostSchema; readonly formerly?: readonly string[] }[] = ${json(packs.filter((p) => p.migrationsDir).map((p) => ({ pack: p.id, dir: p.migrationsDir, ...(p.schema ? { schema: p.schema } : {}), ...(p.formerly?.length ? { formerly: p.formerly } : {}) })))};\n` +
  // Their tables' labels (mold_v0-141: host.schema.labels), only when one names any (a build without writes what it did).
  (hostTableLabels.length ? "/** A host pack's tables' labels in its product's words (pack.json host.schema.labels): the Storage page's names for them (src/host-tables.ts). */\n" +
    `export const HOST_TABLE_LABELS: Readonly<Record<string, string>> = ${json(Object.fromEntries(hostTableLabels))};\n` : ""));
// What the admin console's shared pages show for this build (mold_v0-104): the host pack's own tables (the console's
// copy of src/host-tables.ts reads them, so the session engine's sections show only in a build that has its tables)
// and every job kind the packs declare, with its label (the pack's runs, in its words, where those sections were).
files.set(path.join(OUT, "web", "src", "config", "build-facts.generated.ts"), HEADER +
  "/** A host pack's own tables (pack.json host.schema.tables), as src/pack-migrations.generated.ts lists them; none with zero packs. */\n" +
  `export const HOST_TABLES: readonly string[] = ${json(packs.flatMap((p) => p.schema?.tables ?? []))};\n` +
  "/** The packs' job kinds (jobKinds and agentJobKinds): the pack, the kind's name and its label (null: the name). */\n" +
  `export const JOB_KINDS: readonly { pack: string; name: string; label: string | null }[] = ${json(packs.flatMap((p) => (defsByPack[p.id]?.kinds ?? []).map((k) => ({ pack: p.id, name: k.name, label: k.label ?? null }))))};\n`);
/**
 * Every pack's server config from its pack.json (mold_v0-140; src/host.ts PackConfig), checked here for what its shape
 * cannot say, in pack order: `settings` (a group or a key once across the packs, never one of the shell's groups; a
 * setting in a group the shell or a pack has), `admin_mcp` (a shell tool or skill it names, a summary template that
 * parses, each skill passage it replaces still in the skill's text as the earlier packs leave it), `setup` and
 * `mcp.error_hints` (a host pack's: setupConfigOf). Written only when a pack declares one, so a build without writes what
 * it did.
 */
// The shell's Setup steps and the session engine's stages a host pack's setup.steps may name (src/app.ts, src/admin.ts).
const SHELL_SETUP_STEPS = ["joined", "connected", "tools", "first_call"];
const ENGINE_STAGE_IDS = ["onboarded", "simulated", "reported"];
let setupOwner = null;
/** mold_v0-300: which pack words each of the shell's setup steps (setup.shell_steps), once checked. */
const shellStepOwner = new Map();
/** The session engine's account-stage words (mold_v0-121), for the console's build facts; null without the engine. */
let engineWords = null;
/** The account context and memory component's pages and words for the console (mold_v0-142); null when it is off. */
let memoryFacts = null;
/** The journeys and tips components' facts for the console (mold_v0-143); each null when it is off. */
let journeyFacts = null, tipFacts = null;
/** The shell's console texts the packs write (mold_v0-141: pack.json texts), and which pack writes each text. */
const consoleTexts = {}, textOwner = new Map();
const packConfig = [];
/** The pack that declares the connect guide (mold_v0-171), once checked. */
let connectOwner = null;
/** The pack that declares the developer surface (mold_v0-193) and its declaration, once checked; null: off. */
let developerOwner = null, developerFacts = null;
{
  const SHELL_GROUPS = [...readFileSync(path.join(ROOT, "src", "settings.ts"), "utf8").matchAll(/\{ id: "([a-z_]+)", label: "[^"]+" \}/g)].map((m) => m[1]);
  const groups = new Map(SHELL_GROUPS.map((g) => [g, "the shell"])), keys = new Map(), reworded = new Map();
  const skillText = Object.fromEntries(Object.entries(ADMIN_SKILL_TEXTS).map(([n, f]) => [n, f(profile.name, {})]));
  for (const p of packs) {
    const at = `packs/${p.id}/pack.json`, j = p.json ?? {};
    const c = { pack: p.id };
    if (j.settings) {
      for (const g of j.settings.groups ?? []) {
        if (groups.has(g.id)) fail(at, `settings.groups ${g.id}: ${groups.get(g.id)} has a group ${g.id}`);
        else groups.set(g.id, `pack ${p.id}`);
      }
      for (const d of j.settings.defs ?? []) {
        if (keys.has(d.key)) fail(at, `settings.defs ${d.key}: pack ${keys.get(d.key)} has that setting`);
        else keys.set(d.key, p.id);
        if (!groups.has(d.group)) fail(at, `settings.defs ${d.key}: group ${d.group} is not one of the build's (${[...groups.keys()].join(", ")})`);
      }
      const { $comment: _c, ...rest } = j.settings;
      c.settings = rest;
    }
    if (j.admin_mcp) {
      for (const [tool, w] of Object.entries(j.admin_mcp.reword ?? {})) {
        if (!ADMIN_SHELL_TOOL_NAMES.includes(tool)) { fail(at, `admin_mcp.reword ${tool}: not one of the shell's admin tools (${ADMIN_SHELL_TOOL_NAMES.join(", ")})`); continue; }
        if (reworded.has(tool)) fail(at, `admin_mcp.reword ${tool}: pack ${reworded.get(tool)} rewords it too: one pack's words`);
        reworded.set(tool, p.id);
        if (w.summary_template !== undefined) for (const b of templateProblems(w.summary_template, templateNames(w.summary_template))) fail(at, `admin_mcp.reword ${tool}.summary_template: ${b}`);
      }
      for (const [skill, steps] of Object.entries(j.admin_mcp.skills ?? {})) {
        if (!(skill in skillText)) { fail(at, `admin_mcp.skills ${skill}: not one of the shell's admin skills (${Object.keys(skillText).join(", ")})`); continue; }
        for (const [i, st] of steps.entries()) {
          if (!skillText[skill].includes(st.from)) { fail(at, `admin_mcp.skills ${skill}[${i}].from: the shell's skill no longer reads "${st.from.slice(0, 80)}${st.from.length > 80 ? "…" : ""}" (src/admin-skills.ts): write the step as it reads now`); continue; }
          skillText[skill] = skillText[skill].replace(st.from, () => st.to);
        }
      }
      const { $comment: _c, ...rest } = j.admin_mcp;
      c.admin_mcp = rest;
    }
    Object.assign(c, setupConfigOf(p));
    // The session engine's account stages (mold_v0-121): the words of the host pack that owns its tables, required then.
    const ownsEngine = ["products", "scenarios", "simulations", "agent_sessions"].every((t) => (p.schema?.tables ?? []).includes(t));
    if (j.account_stages && !ownsEngine) fail(at, "account_stages: the session engine's stages are the words of the host pack that owns its tables (host.schema: products, scenarios, simulations, agent_sessions)");
    else if (ownsEngine && !j.account_stages) fail(at, "account_stages: this pack owns the session engine's tables, so it names the engine's account stages (each stage's label, next step and funnel label, the next step after the first tool call, the attention messages)");
    else if (j.account_stages) { const { $comment: _c, ...rest } = j.account_stages; c.account_stages = rest; engineWords = rest; }
    // The account context and memory component (mold_v0-142): one pack's per build; its pages' aliases are not its pages.
    if (j.memory) {
      if (memoryFacts) fail(at, `memory: pack ${memoryFacts.pack} turns the account context and memory component on too: one pack's`);
      else {
        const { $comment: _c, ...rest } = j.memory;
        const sections = rest.scopes.map((sc) => ({ scope: sc, section: CONTEXT_SECTIONS[sc].section, path: `/app/context/${CONTEXT_SECTIONS[sc].section}`,
          title: rest.pages?.titles?.[CONTEXT_SECTIONS[sc].section] ?? CONTEXT_SECTIONS[sc].title, icon: CONTEXT_SECTIONS[sc].icon }));
        for (const [alias, to] of Object.entries(rest.pages?.aliases ?? {})) {
          if (sections.some((x) => x.section === alias)) fail(at, `memory.pages.aliases ${alias}: it is one of the pages`);
          if (!sections.some((x) => x.section === to)) fail(at, `memory.pages.aliases ${alias}: ${to} is not one of the pages (memory.scopes: ${rest.scopes.join(", ")})`);
        }
        if (rest.tool_words && !rest.tools) fail(at, "memory.tool_words: name the tools (memory.tools {save, search}) they are the words of");
        c.memory = rest;
        memoryFacts = { pack: p.id, sections, aliases: rest.pages?.aliases ?? {},
          words: Object.fromEntries(WEB_WORDS.map((k) => [k, rest.words?.[k] ?? MEMORY_WORDS[k]])) };
      }
    }
    // The journeys and in-chat tips components (mold_v0-143): each one pack's per build. The server reads its config
    // (PACK_CONFIG); the console its pages' facts (JOURNEYS, TIPS): the built-in templates' ids, the tools and Setup
    // groups that start work, and the few words a product says in its own terms.
    if (j.journeys) {
      if (journeyFacts) fail(at, `journeys: pack ${journeyFacts.pack} turns the journeys component on too: one pack's`);
      else {
        const { $comment: _c, ...rest } = j.journeys;
        c.journeys = rest;
        // The placeholders its templates' stages use, in order of first use: the editor offers them.
        const tokens = [...new Set((rest.templates ?? []).flatMap((t) => t.stages.flatMap((st) => [st.prompt, st.why, st.expect]))
          .flatMap((x) => [...String(x ?? "").matchAll(/\{([a-z_]+)\}/g)].map((m) => `{${m[1]}}`)))];
        journeyFacts = { pack: p.id, built_in: (rest.templates ?? []).map((t) => t.id), launch: { tools: rest.launch?.tools ?? [], groups: rest.launch?.groups ?? [] }, tokens,
          words: Object.fromEntries(Object.keys(JOURNEY_WEB_WORDS).map((k) => [k, rest.words?.[k] ?? JOURNEY_WEB_WORDS[k]])) };
      }
    }
    if (j.tips) {
      if (tipFacts) fail(at, `tips: pack ${tipFacts.pack} turns the in-chat tips component on too: one pack's`);
      else {
        const { $comment: _c, ...rest } = j.tips;
        c.tips = rest;
        tipFacts = { pack: p.id, words: Object.fromEntries(Object.keys(TIP_WEB_WORDS).map((k) => [k, rest.words?.[k] ?? TIP_WEB_WORDS[k]])) };
      }
    }
    // The shell's texts in the product's words (mold_v0-141; src/shell-texts.ts): one pack's per text, placeholders the
    // shell's; the server's go in its config, the console's in its build facts (consoleTexts, below).
    if (j.texts) {
      const server = {};
      for (const [tid, text] of Object.entries(j.texts)) {
        if (tid === "$comment") continue;
        const def = SHELL_TEXTS[tid];
        if (!def) { fail(at, `texts ${tid}: not one of the shell's texts (${Object.keys(SHELL_TEXTS).join(", ")})`); continue; }
        if (textOwner.has(tid)) { fail(at, `texts ${tid}: pack ${textOwner.get(tid)} writes it too: one pack's words`); continue; }
        textOwner.set(tid, p.id);
        const unknown = unknownPlaceholders(text);
        if (unknown.length) fail(at, `texts ${tid}: ${unknown.map((u) => `{${u}}`).join(", ")} is not a placeholder of the build's words (src/words.ts)`);
        if (def.side !== "console") server[tid] = text;
        if (def.side !== "server") consoleTexts[tid] = text;
      }
      if (Object.keys(server).length) c.texts = server;
    }
    // The public connect guide (mold_v0-171, src/connect-page-config.ts): one pack's per build, at an address of its own.
    if (j.connect_page !== undefined) {
      const bad = connectPageProblems(j.connect_page);
      for (const b of bad) fail(at, b);
      if (connectOwner) fail(at, `connect_page: pack ${connectOwner} declares the connect guide too: one pack's`);
      else if (!bad.length) {
        connectOwner = p.id;
        const { $comment: _c, ...rest } = j.connect_page;
        c.connect_page = rest;
      }
    }
    // The developer surface of an embedded app (mold_v0-193, src/developer-config.ts): one pack's per build, checked
    // against the build's record areas.
    if (j.developer_surface !== undefined && FEATURE_ON.developer_surface) { // off (mold_v0-219): as if not declared
      const { $comment: _c, ...rest } = j.developer_surface;
      // mold_v0-347: events, SDKs and client sessions may be left out (a surface of receivers alone): filled in as none.
      const cfg = developerSurfaceDefaults(rest);
      const bad = developerSurfaceProblems(cfg, recordAreas.map((a) => ({ name: a.name, scope: a.scope, fields: (a.fields ?? []).map((f) => f.name), sealed: a.sealed === true,
        enums: Object.fromEntries((a.fields ?? []).filter((f) => f.type === "enum" && Array.isArray(f.options)).map((f) => [f.name, f.options.map((o) => (typeof o === "string" ? o : o.value))])),
        refs: Object.fromEntries((a.fields ?? []).filter((f) => f.type === "reference" && typeof f.to === "string").map((f) => [f.name, f.to])) })),
        packs.flatMap((x) => defsByPack[x.id]?.checks ?? []), packs.flatMap((x) => (defsByPack[x.id]?.kinds ?? []).map((k) => k.name)));
      for (const b of bad) fail(at, `developer_surface.${b}`);
      if (developerOwner) fail(at, `developer_surface: pack ${developerOwner} declares the developer surface too: one pack's`);
      else if (!bad.length) { developerOwner = p.id; developerFacts = cfg; c.developer_surface = cfg; }
    }
    if (Object.keys(c).length > 1) packConfig.push(c);
  }
  // mold_v0-300: the server reads one pack's setup (src/host.ts setupConfig: the first that has one), so every pack's
  // shell_steps join into one: the host pack's that declares the Setup page, else the first pack that words a step.
  const worded = packConfig.filter((c) => c.setup);
  if (worded.length > 1) {
    const into = worded.find((c) => c.pack === setupOwner) ?? worded[0];
    into.setup = { ...into.setup, shell_steps: Object.assign({}, ...worded.map((c) => c.setup.shell_steps ?? {})) };
    for (const c of worded) if (c !== into) delete c.setup;
    for (let i = packConfig.length - 1; i >= 0; i--) if (Object.keys(packConfig[i]).length <= 1) packConfig.splice(i, 1);
  }
  refuse();
}
// ---------- mold_v0-347: a receiver set up where its service is connected ----------
/**
 * A connect tab's service may name one of the developer surface's receivers (`tabs[].connect.services.<key>.receiver`:
 * {name, label?, how?, feeds?}): once the service is connected, its panel sets up that receiver's source (the inbound
 * sources' own routes) and shows its state, and Settings › Inbound webhooks no longer lists it. Receiver name -> the
 * tab that links it (one tab a receiver). With the developer surface off, a link is ignored as the surface is.
 */
const LINKED_RECEIVERS = new Map();
for (const p of packs) for (const t of p.json?.tabs ?? []) for (const [k, svc] of Object.entries(t.connect?.services ?? {})) {
  const rc = svc?.receiver;
  if (!rc || !developerFacts) continue;
  const at = `packs/${p.id}/pack.json`, where = `tab ${t.id}: connect.services.${k}.receiver`;
  const decl = (developerFacts.webhooks_in ?? []).find((r) => r.name === rc.name);
  if (!decl) { fail(at, `${where}: ${rc.name} is not one of the developer surface's receivers (developer_surface.webhooks_in: ${(developerFacts.webhooks_in ?? []).map((r) => r.name).join(", ") || "none"})`); continue; }
  const prior = LINKED_RECEIVERS.get(rc.name);
  if (prior && !(prior.pack === p.id && prior.tab === t.id)) { fail(at, `${where}: ${rc.name} is set up from tab ${prior.tab} of pack ${prior.pack} already: one tab a receiver`); continue; }
  LINKED_RECEIVERS.set(rc.name, { pack: p.id, tab: t.id, drain: !!decl.log_drain });
}
refuse();
/** A linked receiver as the console's panel takes it: its label (a log drain's "Request logs"), and whether it is a drain. */
const receiverForConsole = (rc) => {
  if (!rc || !developerFacts || !LINKED_RECEIVERS.has(rc.name)) return undefined;
  const drain = LINKED_RECEIVERS.get(rc.name).drain;
  return { name: rc.name, label: rc.label ?? (drain ? "Request logs" : "Inbound webhooks"), ...(rc.how ? { how: rc.how } : {}), ...(rc.feeds ? { feeds: rc.feeds } : {}), drain };
};
// ---------- Settings, from the features registry (mold_v0-219) ----------
const SETTINGS_GROUPS = ["access", "connections", "automation", "data_trust"];
const SETTINGS_TABS = (() => {
  const shell = [
    { id: "credentials", label: "Credentials", group: "access", kind: "credentials", on: (credentialFields.length > 0 || privateNetworkKindCount > 0 || FEATURE_ON.agent_harness) && !HIDDEN.includes("credentials") },
    { id: "api_keys", label: "API keys", group: "access", kind: "api_keys", on: !!developerFacts },
    { id: "allowed_origins", label: "Allowed origins", group: "access", kind: "allowed_origins", on: !!developerFacts },
    { id: "email", label: "Email", group: "connections", kind: "email", on: FEATURE_ON.company_email },
    // mold_v0-347: webhooks out only when the surface declares an event; Inbound webhooks only while a receiver is set up
    // here (one a connect tab's service links is set up in that service's panel instead).
    { id: "webhooks", label: "Webhooks", group: "connections", kind: "webhooks", on: hasWebhooksOut(developerFacts) },
    { id: "integrations", label: "Inbound webhooks", group: "connections", kind: "integrations", on: (developerFacts?.webhooks_in ?? []).some((r) => !LINKED_RECEIVERS.has(r.name)) },
    // mold_v0-340: unless a pack's console.billing puts it in Billing (read only there).
    { id: "alerts", label: "Alerts", group: "automation", kind: "alerts", on: FEATURE_ON.scheduled_alerts && !MOVED_SETTINGS.alerts },
    // mold_v0-252: the workspace agent's icon, a workspace owner's own over the app's (src/agent-icon.ts)
    // mold_v0-259: a workspace's teams (src/team-routes.ts), in Access after its shell tabs' credentials
    // mold_v0-340: unless Billing's teams tab takes it in (console.billing settings_teams).
    { id: "teams", label: "Teams", group: "access", kind: "teams", on: !!FEATURE_ON.teams && !MOVED_SETTINGS.teams },
    { id: "signing", label: "Signing", group: "data_trust", kind: "signing", on: FEATURE_ON["audit.sign"] },
  ].filter((t) => t.on).map(({ on: _o, ...t }) => t);
  const taken = new Set(shell.map((t) => t.id));
  // mold_v0-280: a pack's team or keys tab declared `inside: "settings"`: the shell's page as a tab of Access, after the
  // shell's own, under the tab's label, for the roles its tab is (listed only when narrower than every role).
  const inside = [];
  for (const t of insideTabs()) {
    if (taken.has(t.id)) { fail(`packs/${t.pack}/pack.json`, `tab ${t.id}: its Settings tab would have the address of the Settings tab ${t.id} (/app/settings?tab=${t.id}): give it another id`); continue; }
    const twice = inside.find((x) => x.kind === t.kind);
    if (twice) { fail(`packs/${t.pack}/pack.json`, `tab ${t.id}: tab ${twice.id} of pack ${twice.pack} already puts the /app/${t.kind} page inside Settings: one tab holds a page`); continue; }
    const opener = shownTabs().find((x) => x.kind === t.kind && x.inside !== "settings");
    if (opener) { fail(`packs/${t.pack}/pack.json`, `tab ${t.id}: the /app/${t.kind} page is inside Settings, yet tab ${opener.id} of pack ${opener.pack} opens it from the sidebar: drop that tab, or this one's inside`); continue; }
    taken.add(t.id);
    inside.push({ id: t.id, label: t.label, group: "access", kind: t.kind, pack: t.pack, ...(t.roles && t.roles.length < 4 ? { roles: t.roles } : {}) });
  }
  const areas = [];
  for (const a of recordAreas.filter((x) => x.settings)) {
    if (a.scope !== "workspace") { fail(`packs/${a.pack}`, `record area ${a.name}: settings is for a workspace's own area (scope workspace), not a shared one`); continue; }
    if (taken.has(a.name)) { fail(`packs/${a.pack}`, `record area ${a.name}: its Settings tab would have the address of the shell's ${a.name} tab; rename the area`); continue; }
    taken.add(a.name);
    areas.push({ id: a.name, label: a.settings.label ?? a.label, group: a.settings.group, kind: "area", area: a.name, pack: a.pack });
  }
  return SETTINGS_GROUPS.flatMap((g) => [...shell.filter((t) => t.group === g), ...inside.filter((t) => t.group === g), ...areas.filter((t) => t.group === g)]);
})();
for (const t of packs.flatMap((p) => (p.json?.tabs ?? []).map((x) => ({ ...x, pack: p.id }))))
  if (t.kind === "area" && SETTINGS_TABS.some((x) => x.kind === "area" && x.area === t.area)) fail(`packs/${t.pack}`, `tab ${t.id}: record area ${t.area} is a Settings tab (its settings); it cannot also be a sidebar tab`);
/** Settings › Alerts' rows (mold_v0-219): every due date and clock step, who it tells and when. */
const ALERT_RULES = !FEATURE_ON.scheduled_alerts ? [] : recordAreas.flatMap((a) => {
  const rows = [];
  if (a.due) rows.push({ area: a.name, area_label: a.label, source: "due", step: "Due date", when: `Daily, from ${a.due.within_days ?? 7} day(s) before ${a.fields.find((f) => f.name === a.due.field)?.label ?? a.due.field}`, who: a.due.notify ?? ["owner"] });
  if (FEATURE_ON.record_clocks && a.scope === "workspace") for (const c of a.clocks ?? []) {
    const base = c.notify ?? ["owner"];
    (c.remind ?? []).forEach((r, i) => rows.push({ area: a.name, area_label: a.label, source: "clock", clock: c.label ?? c.name, step: `Reminder ${i + 1}`, when: /^0+[smhdw]?$/.test(String(r.before)) ? "At the deadline" : `${r.before} before the deadline`, who: r.notify ?? base }));
    (c.escalate ?? []).forEach((e, i) => rows.push({ area: a.name, area_label: a.label, source: "clock", clock: c.label ?? c.name, step: e.label ?? `Escalation ${i + 1}`, when: /^0+[smhdw]?$/.test(String(e.after)) ? "As soon as it is overdue" : `${e.after} overdue`, who: e.notify ?? base,
      ...(e.reassign || e.raise ? { does: [e.reassign ? `reassigns ${e.reassign.field}` : "", e.raise ? `raises ${e.raise.field}${e.raise.to ? ` to ${e.raise.to}` : ""}` : ""].filter(Boolean).join(", ") } : {}) }));
  }
  return rows;
});

// The account context and memory component's pages, old addresses and words for the console (mold_v0-142), only when it is on.
if (memoryFacts) {
  const bf = path.join(OUT, "web", "src", "config", "build-facts.generated.ts");
  files.set(bf, files.get(bf) + "/** The account context and memory component (mold_v0-142: pack.json memory): its /app/context pages, their old addresses and its words. */\n" +
    `export const CONTEXT_MEMORY = ${json(memoryFacts)};\n`);
}
// The shell's console sections shown from the start (mold_v0-171: console.show), only when a pack or the profile shows one.
if (SHOWN_SECTIONS.length) {
  const bf = path.join(OUT, "web", "src", "config", "build-facts.generated.ts");
  files.set(bf, files.get(bf) + "/** The shell's console sections shown from the start, not only once they hold something (mold_v0-171: console.show). */\n" +
    `export const SHOWN_SECTIONS: readonly string[] = ${json(SHOWN_SECTIONS)};\n`);
}
// The journeys and tips components' facts for the console (mold_v0-143), only when each is on.
if (journeyFacts || tipFacts) {
  const bf = path.join(OUT, "web", "src", "config", "build-facts.generated.ts");
  files.set(bf, files.get(bf) + (journeyFacts ? "/** The journeys component (mold_v0-143: pack.json journeys): its built-in templates' ids, what starts work and its words. */\n" +
    `export const JOURNEYS = ${json(journeyFacts)};\n` : "") + (tipFacts ? "/** The in-chat tips component (mold_v0-143: pack.json tips): its words. */\n" +
    `export const TIPS = ${json(tipFacts)};\n` : ""));
}
// The shell's console texts in the packs' words (mold_v0-141: pack.json texts; web/src/lib/texts.ts fills them, else the
// shell's own from src/shell-texts.ts), only when a pack writes one: a build without writes what it did.
if (Object.keys(consoleTexts).length) {
  const bf = path.join(OUT, "web", "src", "config", "build-facts.generated.ts");
  files.set(bf, files.get(bf) + "/** The shell's console texts the packs write in their product's words (mold_v0-141: pack.json texts), as templates of the build's words. */\n" +
    `export const TEXTS: Readonly<Record<string, string>> = ${json(consoleTexts)};\n`);
}
// The session engine's account-stage words for the console's Accounts pages (mold_v0-121), only in a build with the engine.
if (engineWords) {
  const bf = path.join(OUT, "web", "src", "config", "build-facts.generated.ts");
  files.set(bf, files.get(bf) + "/** The session engine's account-stage words (mold_v0-121: its host pack's pack.json account_stages), as templates of the build's words. */\n" +
    `export const ENGINE_WORDS = ${json(engineWords)};\n`);
}
/**
 * A pack's `setup` and `mcp.error_hints` for the server (mold_v0-140), checked; {} when it declares neither. `setup` is a
 * host pack's, one per build (a pack's own checklist steps are pack.json onboarding), except `setup.shell_steps`, any
 * pack's (mold_v0-300: each step one pack's words): its steps' ids are new, each placed
 * after a step there is, a `stage:` step only in a build with the session engine (its host tables), a `launch` step only
 * with a viewer_note; its workflow's group ids and tools are each once.
 */
function setupConfigOf(p) {
  const at = `packs/${p.id}/pack.json`, out = {};
  const hints = p.json?.mcp?.error_hints;
  if (hints?.length) out.error_hints = hints;
  const st = p.json?.setup;
  if (!st) return out;
  // mold_v0-300: the shell's steps in a pack's words (setup.shell_steps: words, connection steps optional) are any pack's,
  // a config pack's too (a product used mostly in the console marks the connection optional); each step one pack's words.
  for (const id of Object.keys(st.shell_steps ?? {})) {
    if (shellStepOwner.has(id)) fail(at, `setup.shell_steps ${id}: pack ${shellStepOwner.get(id)} words it too: one pack's words`);
    else shellStepOwner.set(id, p.id);
  }
  if (!p.host) {
    const other = Object.keys(st).filter((k) => k !== "$comment" && k !== "shell_steps");
    if (other.length) { fail(at, `setup ${other.join(", ")}: a config pack's setup is shell_steps only (the shell's steps in its words); the Setup page's own steps and workflow are a host pack's, a pack's own checklist steps are pack.json onboarding`); return out; }
    if (st.shell_steps) out.setup = { shell_steps: st.shell_steps };
    return out;
  }
  if (setupOwner) { fail(at, `setup: host pack ${setupOwner} declares the Setup page too: one pack's`); return out; }
  setupOwner = p.id;
  const engine = ["products", "scenarios", "simulations", "agent_sessions"].every((t) => packs.some((x) => (x.schema?.tables ?? []).includes(t)));
  const ids = new Set(SHELL_SETUP_STEPS);
  for (const [i, s] of (st.steps ?? []).entries()) {
    const w = `${at} setup.steps[${i}] ${s.id}`;
    if (ids.has(s.id)) fail(w, SHELL_SETUP_STEPS.includes(s.id) ? "is one of the shell's steps: give its words in setup.shell_steps" : "is there twice");
    if (s.after !== undefined && !ids.has(s.after)) fail(w, `after: ${s.after} is not a step before it (${[...ids].join(", ")})`);
    ids.add(s.id);
    if (s.done_when.startsWith("stage:")) {
      const stage = s.done_when.slice("stage:".length);
      if (!engine) fail(w, "done_when stage: the build has no session engine (its tables in a host pack's host.schema): a pack's own steps are pack.json onboarding");
      else if (!ENGINE_STAGE_IDS.includes(stage)) fail(w, `done_when ${s.done_when}: not one of the session engine's stages (${ENGINE_STAGE_IDS.join(", ")})`);
    }
    if (s.launch && st.viewer_note === undefined) fail(w, "launch: give setup.viewer_note, what someone who may not launch reads in its place");
  }
  const groups = new Set(), tools = new Map();
  for (const g of st.workflow ?? []) {
    if (groups.has(g.id)) fail(at, `setup.workflow ${g.id}: there twice`);
    groups.add(g.id);
    for (const t of g.tools) { if (tools.has(t)) fail(at, `setup.workflow ${g.id}: tool ${t} is in group ${tools.get(t)} too`); else tools.set(t, g.id); }
  }
  const strip = (o) => Object.fromEntries(Object.entries(o).filter(([k]) => k !== "$comment"));
  out.setup = { ...strip(st), ...(st.steps ? { steps: st.steps.map(strip) } : {}) };
  return out;
}

// The host packs (mold_v0-039): their server entries, registered by src/hosts.ts (which a process's entry imports first).
const srcHosts = path.join(OUT, "src", "hosts.generated.ts");
const hostPacks = packs.filter((p) => p.host && p.host.entry);
files.set(srcHosts, HEADER +
  // First, before any host pack's module runs: the shell's env names under their old spelling too (src/host-env.ts).
  (hostPacks.length ? `import "./host-env.js";\n` : "") +
  hostPacks.map((p, i) => `import host${i} from ${JSON.stringify(importPath(srcHosts, path.join(p.dir, p.host.entry)))};\n`).join("") +
  (hostPacks.length ? "\n" : "") +
  "/** The host packs of this build (src/host.ts), in pack order; none with zero packs. */\n" +
  `export const HOSTS: readonly unknown[] = [${hostPacks.map((_p, i) => `host${i}`).join(", ")}];\n` +
  // Their pack.json engine.config (mold_v0-137), only when one declares it (a build without one writes what it did).
  (hostPacks.some((p) => p.engineConfig) ? "\n/** Each host pack's pack.json `engine.config` (mold_v0-137), by pack id: checked against its host entry's schema when it registers (src/host.ts). */\n" +
    `export const HOST_ENGINE_CONFIG: Readonly<Record<string, unknown>> = ${JSON.stringify(Object.fromEntries(hostPacks.filter((p) => p.engineConfig).map((p) => [p.id, p.engineConfig])), null, 2)};\n` : "") +
  // Every pack's server config (mold_v0-140), only when one declares it.
  (packConfig.length ? "\n/** Each pack's server config from its pack.json (mold_v0-140; src/host.ts PackConfig): settings, admin_mcp, setup, mcp.error_hints, account_stages, in pack order. */\n" +
    `export const PACK_CONFIG: readonly unknown[] = ${json(packConfig)};\n` : ""));
// Their console code (web/src/packs/<id>/index.ts) and orchestrator entries (orchestrator/packs/<id>/main.ts).
files.set(path.join(OUT, "web", "src", "config", "pack-web.generated.ts"), HEADER +
  "import type { HostWeb } from '@/features/packs/host-web';\n" +
  webPacks.map((id, i) => `import * as web${i} from '@/packs/${id}';\n`).join("") +
  "\n/** The host packs' console code (mold_v0-039): pages at their own URLs, sidebar entries, the landing page; none with zero packs. */\n" +
  `export const HOST_WEB: readonly HostWeb[] = [${webPacks.map((_id, i) => `web${i}.default`).join(", ")}];\n`);
// Their sidebar entries and the shell components their routes serve (mold_v0-140: pack.json console.nav and
// console.components; they were web/src/packs/<id>/nav.ts), as data apart from their pages so the sidebar's bundle never
// carries the pages. Each entry names one of the pack's own console pages (its routes.json), in the console it is in.
/** The icons of the host packs' sidebar entries in each console (mold_v0-242: a record area's fallback icon avoids them). */
const hostNavIcons = { app: [], admin: [] };
{
  const navs = [];
  for (const p of packs) {
    const c = p.json?.console ?? {};
    if (c.nav === undefined && c.components === undefined) continue;
    const at = `packs/${p.id}/pack.json`;
    if (!p.host || !webPacks.includes(p.id)) { fail(at, "console.nav and console.components are a host pack's (its own console pages, web/src/packs/<id>/, and routes)"); continue; }
    const file = path.join(WEB_PACKS, p.id, "routes.json");
    const r = existsSync(file) ? readJson(file, `web/src/packs/${p.id}/routes.json`) : {};
    const entry = { pack: p.id };
    for (const area of ["app", "admin"]) {
      const placements = c.nav?.[area];
      if (placements === undefined) continue;
      // Its own pages, the account context pages where it turns that component on (mold_v0-142), and the journeys pages
      // where it turns journeys (/app and /admin) or tips (/admin) on (mold_v0-143).
      const own = new Set([...(Array.isArray(r?.[area]) ? r[area] : []).map((x) => `/${area}/${x}`),
        ...(area === "app" && memoryFacts?.pack === p.id ? memoryFacts.sections.map((x) => x.path) : []),
        ...(journeyFacts?.pack === p.id || (area === "admin" && tipFacts?.pack === p.id) ? [`/${area}/journeys`] : [])]);
      const keys = new Map();
      for (const [i, pl] of placements.entries()) for (const [j, it] of pl.items.entries()) {
        const w = `${at} console.nav.${area}[${i}].items[${j}]`;
        if (!own.has(it.url)) fail(w, `${it.url} is not one of the pack's own /${area} pages (web/src/packs/${p.id}/routes.json ${area}: ${[...own].join(", ") || "none"})`);
        const k = it.shortcut?.join(" ");
        if (k && keys.has(k)) fail(w, `shortcut ${k} is ${keys.get(k)}'s too: each entry its own`);
        else if (k) keys.set(k, it.url);
      }
      // As the sidebar's own entries are written: {title, url, icon, shortcut?, items: []} (web/src/features/packs/host-nav.ts).
      entry[area] = placements.map(({ $comment: _c, ...pl }) => pl);
    }
    for (const f of ["tips", "journeys"]) if (c.components?.includes(f))
      fail(at, `console.components ${f}: the ${f === "tips" ? "in-chat tips" : "journeys"} component is the shell's since mold_v0-143, turned on by pack.json ${f}`);
    if (c.components?.length) entry.components = c.components;
    navs.push(entry);
  }
  // The journeys pages in the sidebar (mold_v0-143): where no pack's console.nav places them, an Engagement group of their own.
  const placed = (area) => navs.some((n) => (n[area] ?? []).some((pl) => pl.items.some((it) => it.url === `/${area}/journeys`)));
  const journeyNoun = (() => { const t = consoleTexts["journeys.many"] ?? SHELL_TEXTS["journeys.many"].text; return t.charAt(0).toUpperCase() + t.slice(1); })();
  if (journeyFacts && !placed("app")) navs.push({ pack: journeyFacts.pack, app: [{ label: "Engagement", items: [{ title: journeyNoun, url: "/app/journeys", icon: "route" }] }] });
  if ((journeyFacts || tipFacts) && !placed("admin")) navs.push({ pack: (journeyFacts ?? tipFacts).pack, admin: [{ label: "Engagement", items: [{ title: journeyFacts ? journeyNoun : "Tips", url: "/admin/journeys", icon: "route" }] }] });
  // The account context pages in the sidebar (mold_v0-142): where no pack's console.nav places them, a Context group of
  // their own, after the shell's groups.
  if (memoryFacts && !navs.some((n) => (n.app ?? []).some((pl) => pl.items.some((it) => it.url.startsWith("/app/context/")))))
    navs.push({ pack: memoryFacts.pack, app: [{ label: "Context", items: memoryFacts.sections.map((x) => ({ title: x.title.split(" · ")[0], url: x.path, icon: x.icon })) }] });
  refuse();
  for (const area of ["app", "admin"]) hostNavIcons[area] = navs.flatMap((n) => (n[area] ?? []).flatMap((pl) => pl.items.map((it) => it.icon)));
  files.set(path.join(OUT, "web", "src", "config", "pack-host-nav.generated.ts"), HEADER +
    "\n/** The host packs' sidebar entries and console features (mold_v0-039; features/packs/host-nav.ts); none with zero packs. */\n" +
    `export const HOST_NAV: readonly unknown[] = ${navs.length ? json(navs) : "[]"};\n`);
}
// The customer guide (mold_v0-106, mold_v0-139): a host pack's pack.json guide is the whole guide (HOST_GUIDE: its pages
// in its groups, its MCP tools page's tool groups); else the packs' own pages (pack.json guide) and the facts the console
// writes its generated pages from (PACK_GUIDE), or null with zero packs (the shell's own guide).
{
  const hostGuides = packs.filter((p) => p.host && defsByPack[p.id]?.guide);
  if (hostGuides.length > 1) fail("packs", `two host packs declare the customer guide (${hostGuides.map((p) => p.id).join(", ")}): one guide replaces the shell's`);
  const hg = hostGuides[0] ?? null;
  if (hg) for (const p of packs) if (p !== hg && defsByPack[p.id]?.guide)
    fail(`packs/${p.id}/pack.json`, `guide: host pack ${hg.id}'s guide is the whole customer guide (mold_v0-139), so this one would never show: write its pages there`);
  const hostGuide = hg ? { pack: hg.id, tools_title: GUIDE_TITLES.tools, groups: defsByPack[hg.id].guide.groups, pages: defsByPack[hg.id].guide.pages,
    tool_groups: defsByPack[hg.id].guide.tool_groups, prompts_intro: defsByPack[hg.id].guide.prompts_intro } : null;
  const packGuide = hg ? null : packGuideData();
  refuse();
  files.set(path.join(OUT, "web", "src", "config", "pack-guides.generated.ts"), HEADER +
    "/**\n * A host pack's customer guide (mold_v0-139; src/pack-guide.ts, web/src/content/customer-guide.ts HostGuideData): the whole\n" +
    " * guide, from its pack.json `guide`: its pages in its groups, and the groups of its MCP tools page; null: no host pack's.\n */\n" +
    `export const HOST_GUIDE: unknown = ${json(hostGuide)};\n\n` +
    "/**\n * The packs' customer guide (mold_v0-106; src/pack-guide.ts, web/src/content/customer-guide.ts PackGuideData): their own\n" +
    " * pages from pack.json `guide` and what the pages generated from their declarations say; null: no pack, or a host pack's guide.\n */\n" +
    `export const PACK_GUIDE: unknown = ${json(packGuide)};\n\n` +
    "/** Whether a kind may need a workspace's private network (mold_v0-036): the guide then has its On-premises runner page. */\n" +
    `export const ONPREM_GUIDE = ${privateNetworkKindCount > 0};\n`);
}
// Staff docs (mold_v0-139, src/staff-docs.ts): each pack's pack.json staff_docs joins the shell's docs/ on /admin/docs
// (web/scripts/sync-docs.mjs) and in the docs answers' corpus (scripts/sync-docs-corpus.ts), so no two at one path.
{
  const DOCS = path.join(ROOT, "docs");
  const shellDocs = new Set(existsSync(DOCS) ? walk(DOCS).filter((e) => !e.dir && e.p.endsWith(".md")).map((e) => posix(path.relative(DOCS, e.p))) : []);
  const owner = new Map();
  for (const p of packs) for (const d of Array.isArray(p.json.staff_docs) ? p.json.staff_docs : []) {
    if (!d || typeof d.path !== "string") continue;
    if (shellDocs.has(d.path)) fail(`packs/${p.id}/pack.json`, `staff_docs[${d.path}]: the shell's docs/ has a doc at that path`);
    else if (owner.has(d.path) && owner.get(d.path) !== p.id) fail(`packs/${p.id}/pack.json`, `staff_docs[${d.path}]: pack ${owner.get(d.path)} has a doc at that path`);
    else owner.set(d.path, p.id);
  }
  refuse();
}
/**
 * Flat console URLs (mold_v0-132): a pack's customer page and each tab with a page of its own (overview, area, runs,
 * reports) is at /app/<id> (web/src/app/app/[page]), not /app/packs/<pack>/<id>. So an id is refused when it is a shell
 * page's (a folder of web/src/app/app: activity, billing, records...), a host pack's own page (its routes.json), or
 * another pack's page or tab. The old nested address redirects to the flat one (below).
 */
const SHELL_APP_DIR = path.join(ROOT, "web", "src", "app", "app");
const SHELL_APP_SEGMENTS = new Set(existsSync(SHELL_APP_DIR) ? readdirSync(SHELL_APP_DIR, { withFileTypes: true })
  .filter((e) => e.isDirectory() && !/^[[(@_]/.test(e.name)).map((e) => e.name) : []);
// The nested addresses of before (they redirect) and the host page route stay the shell's.
for (const x of ["packs", "host"]) SHELL_APP_SEGMENTS.add(x);
/**
 * A capability's own pages (mold_v0-243: the workspace agent's; mold_v0-256: a run's page; mold_v0-259: a team's page;
 * mold_v0-260: run analytics) are pages of the build only while its flag is on: off, they are left out of the routes (so
 * the proxy answers them not found) and the list is what the build wrote before them.
 */
// mold_v0-261: Admin › Agent profiles (one page since mold_v0-267: a profile opens in its modal), agent_harness's too
// (since mold_v0-284 Agent configuration's Profiles tab, its own address leading there, unless the Records group lists it).
const FEATURE_PAGES = { nested_runs: ["/app/agent/runs", "/app/agent/runs/[id]"], agent_harness: ["/app/agent", "/admin/agent", "/admin/agent-profiles"], record_pages: ["/app/runs/[id]"], teams: ["/app/settings/teams/[id]"], run_analytics: ["/app/run-analytics", "/admin/run-analytics"] };
// mold_v0-352: pages that need every one of several flags (each calls notFound() unless all are on): off when any is.
const FEATURE_PAGES_ALL = [
  { flags: ["nested_runs", "agent_harness"], pages: ["/admin/programs"] },
  { flags: ["workspace_recipes", "agent_harness"], pages: ["/admin/recipes", "/admin/recipes/[id]"] },
];
const OFF_PAGES = [...Object.entries(FEATURE_PAGES).filter(([id]) => !FEATURE_ON[id]).flatMap(([, list]) => list),
  ...FEATURE_PAGES_ALL.filter((x) => x.flags.some((f) => !FEATURE_ON[f])).flatMap((x) => x.pages),
  // mold_v0-283: Data repositories, a page of the build only with a workspace_files repository.
  ...(workspaceFilesRepositories.length ? [] : ["/admin/repositories"])];
{
  // A shell segment whose every page is such a page, with its flag off, is not the shell's in this build: a pack's tab or
  // page may take its address (mold_v0-260: a pack's tab `runs`, while record_pages is off). On, it stays refused.
  const pagesUnder = (dir, url) => existsSync(dir) ? readdirSync(dir, { withFileTypes: true }).flatMap((e) => e.isDirectory() ? pagesUnder(path.join(dir, e.name), `${url}/${e.name}`)
    : /^page\.(tsx|ts|jsx|js)$/.test(e.name) ? [url] : []) : [];
  for (const seg of [...SHELL_APP_SEGMENTS]) {
    const pages = pagesUnder(path.join(SHELL_APP_DIR, seg), `/app/${seg}`);
    if (pages.length && pages.every((pg) => OFF_PAGES.includes(pg))) SHELL_APP_SEGMENTS.delete(seg);
  }
}
/** The shell's own /admin pages (mold_v0-143: /admin/journeys is the journeys and tips components'): a pack's route never claims one. */
const SHELL_ADMIN_DIR = path.join(ROOT, "web", "src", "app", "admin");
const SHELL_ADMIN_SEGMENTS = new Set(existsSync(SHELL_ADMIN_DIR) ? readdirSync(SHELL_ADMIN_DIR, { withFileTypes: true })
  .filter((e) => e.isDirectory() && !/^[[(@_]/.test(e.name) && e.name !== "host").map((e) => e.name) : []);
/** The flat address of a pack's customer page or tab page: /app/<id>. */
const appPageUrl = (id) => `/app/${id}`;
/** A home tab (mold_v0-134): an overview that includes the Setup page's checklist, the build's home page. */
const isHomeTab = (t) => t.kind === "overview" && (t.include ?? []).includes("setup");
/** The shell's page a tab of each kind opens (the sidebar's entry for it). */
const SHELL_PAGES = { credentials: "/app/settings", usage: "/app/activity", schedules: "/app/schedules", notices: "/app/notices", setup: "/app", billing: "/app/billing", profile: "/app/profile", team: "/app/team", keys: "/app/keys", agent: "/app/agent", agent_runs: "/app/agent/runs",
  "connected-apps": "/app/connected-apps" };
/** mold_v0-280: the shown tabs that sit inside Settings (a team or keys tab declared `inside: "settings"`), not in the sidebar. */
function insideTabs() { return shownTabs().filter((t) => t.inside === "settings"); }
/** The sections tab that shows a tab as one of its in-page tabs (mold_v0-175), or null. */
const sectionParent = (t) => packViews.tabs.find((x) => x.kind === "sections" && x.pack === t.pack && (x.sections ?? []).includes(t.id)) ?? null;
/**
 * A tab's own page: /app/<id>; but the home tab's is /app itself, and an in-page tab's its sections tab's with ?tab=<id>
 * (mold_v0-175: each one's old /app/<id> redirects there).
 */
const tabUrl = (t) => { const parent = sectionParent(t); return isHomeTab(t) ? "/app" : parent ? `${appPageUrl(parent.id)}?tab=${t.id}` : appPageUrl(t.id); };
/** Every flat customer page of the build: the packs' app pages, then the shown tabs with a page of their own. */
function flatAppPages() {
  return [...packs.flatMap((p) => p.pages.filter((pg) => pg.area === "app").map((pg) => ({ pack: pg.pack, id: pg.id, url: appPageUrl(pg.id), what: `app page ${pg.id}` }))),
    ...shownTabs().filter((t) => TAB_OWN_PAGE.has(t.kind)).map((t) => ({ pack: t.pack, id: t.id, url: tabUrl(t), what: `tab ${t.id}` }))];
}
const TAB_OWN_PAGE = new Set(["overview", "area", "runs", "reports", "sections"]);
{
  const hostSegments = new Map();
  for (const id of webPacks) {
    const file = path.join(WEB_PACKS, id, "routes.json");
    const r = existsSync(file) ? readJson(file, `web/src/packs/${id}/routes.json`) : {};
    for (const x of Array.isArray(r?.app) ? r.app : []) if (typeof x === "string") hostSegments.set(x.split("/")[0], id);
  }
  const owner = new Map();
  for (const f of flatAppPages()) {
    const at = `packs/${f.pack}/pack.json`, url = appPageUrl(f.id);
    if (SHELL_APP_SEGMENTS.has(f.id)) fail(at, `${f.what} would be at ${url}, which is the shell's own page: give it another id`);
    else if (hostSegments.has(f.id)) fail(at, `${f.what} would be at ${url}, which host pack ${hostSegments.get(f.id)}'s page is at: give it another id`);
    else if (owner.has(f.id) && owner.get(f.id).pack !== f.pack) fail(at, `${f.what} would be at ${url}, which pack ${owner.get(f.id).pack}'s ${owner.get(f.id).what} is at: give it another id`);
    else if (!owner.has(f.id)) owner.set(f.id, f);
  }
  refuse();
}
/**
 * The whole /app sidebar from the app's profile (mold_v0-133): profile.json `console.sidebar` (its shape checked with the
 * profile, src/console-pages.ts), resolved here. Each item is a shown tab of a pack (by id, or `<pack>/<id>` when two
 * packs have that id) or a shell page by its kind. Refused: an item that is neither, one listed twice, a tab left out
 * (the sidebar is the whole of it), a shell page the build lacks or hides, a shell page a pack's tab already opens.
 * null: no declared sidebar (the tabs' groups, else the shell's own sidebar).
 */
const SHELL_SIDEBAR = { setup: { label: "Setup", icon: "rocket" }, usage: { label: "Activity", icon: "chartLine" }, billing: { label: "Billing", icon: "billing" },
  profile: { label: "Profile", icon: "account" }, team: { label: "Team", icon: "teams" }, keys: { label: "API keys", icon: "lock" },
  credentials: { label: "Settings", icon: "settings" }, schedules: { label: "Schedules", icon: "calendar" }, notices: { label: "Notices", icon: "notification" },
  "connected-apps": { label: "Connected agents", icon: "plug" } };
{
  // API keys need member keys (mold_v0-133). (Two packs' tabs that open one shell page are one sidebar entry: below.)
  for (const t of shownTabs())
    if (t.kind === "keys" && profile.member_keys === false) fail(`packs/${t.pack}/pack.json`, `tab ${t.id}: member API keys are off (profile.json member_keys), so there is no API keys page`);
  refuse();
}
const profileSidebar = (() => {
  const declared = profileConsole?.sidebar;
  if (!declared) return null;
  const at = `${rel(PROFILE_FILE)} console.sidebar`;
  // mold_v0-280: a tab inside Settings is not a sidebar entry (Settings joins the declared sidebar on its own).
  const tabs = shownTabs().filter((t) => t.inside !== "settings"), listed = new Set(), out = [];
  const homeSetup = tabs.some((t) => t.kind === "overview" && (t.include ?? []).includes("setup"));
  const lacks = { credentials: !credentialFields.length && !privateNetworkKindCount && !FEATURE_ON.company_email && "the build declares no credential field and no company email", schedules: !jobKindCount && !sessionScheduleCount && "the build has no job kind to schedule",
    notices: !dueAreaCount && "the build has no due dates", setup: homeSetup && "a home tab includes the Setup page's checklist (/app leads there): list that tab",
    keys: profile.member_keys === false && "member API keys are off (profile.json member_keys)" };
  declared.forEach((g, i) => {
    const items = [];
    for (const [j, x] of g.items.entries()) {
      const w = `${at}[${i}].items[${j}] ${JSON.stringify(x)}`;
      const [pk, id] = x.includes("/") ? x.split("/") : [null, x];
      const found = tabs.filter((t) => t.id === id && (pk === null || t.pack === pk));
      if (found.length > 1) { fail(w, `packs ${found.map((t) => t.pack).join(" and ")} both have a tab ${id}: name it as <pack>/${id}`); continue; }
      let item;
      const inside = insideTabs().find((t) => (t.id === id && (pk === null || t.pack === pk)) || (pk === null && t.kind === id));
      if (!found.length && inside) { fail(w, `tab ${inside.id} of pack ${inside.pack} puts that page inside Settings (inside: settings): it is a Settings tab, not a sidebar entry`); continue; }
      if (found.length === 1) item = { tab: found[0] };
      else if (pk === null && SIDEBAR_SHELL_PAGES.includes(id)) {
        const opener = tabs.find((t) => t.kind === id);
        if (opener) { fail(w, `tab ${opener.id} of pack ${opener.pack} opens that page: list the tab (${opener.pack}/${opener.id})`); continue; }
        if (lacks[id]) { fail(w, `${lacks[id]}, so there is no ${SHELL_SIDEBAR[id].label} page to list`); continue; }
        if (sidebarShellPage(id) && HIDDEN.includes(sidebarShellPage(id))) { fail(w, `the build hides that page (console.hide)`); continue; }
        item = { shell: id };
      } else {
        const hiddenTab = packViews.tabs.find((t) => t.id === id && (pk === null || t.pack === pk));
        fail(w, hiddenTab ? `tab ${id} of pack ${hiddenTab.pack} is not shown in this build (its list tool is withheld, or the page it opens is hidden)` : `no pack has a tab ${id}, and it is not a shell page (${SIDEBAR_SHELL_PAGES.join(", ")})`);
        continue;
      }
      const key = item.tab ? `${item.tab.pack}/${item.tab.id}` : `shell:${item.shell}`;
      if (listed.has(key)) { fail(w, "listed twice: each entry is in the sidebar once"); continue; }
      listed.add(key);
      items.push(item);
    }
    out.push({ label: g.label, items });
  });
  for (const t of tabs) if (!listed.has(`${t.pack}/${t.id}`)) fail(at, `tab ${t.id} of pack ${t.pack} is not in it: the declared sidebar is the whole sidebar, so list it in a group`);
  refuse();
  return out;
})();
/**
 * mold_v0-340: pack.json console.sidebar_end, resolved: the pack's shown tabs with no group (each {tab}) and Settings
 * ({settings: true}), in order. A tab it names is refused when it has a group, sits inside a page or Settings, or is not the
 * pack's; with a declared sidebar (profile.json console.sidebar) the key is refused, the profile ordering everything.
 */
const SIDEBAR_END = (() => {
  const out = [];
  for (const p of packs.filter((x) => x.json?.console?.sidebar_end !== undefined)) {
    const at = `packs/${p.id}/pack.json`;
    if (profileConsole?.sidebar) { fail(at, "console.sidebar_end: the app's profile.json declares the whole sidebar (console.sidebar): order it there"); continue; }
    for (const id of p.json.console.sidebar_end) {
      if (id === "settings") { if (out.some((x) => x.settings)) fail(at, "console.sidebar_end: settings is named by another pack too"); else out.push({ settings: true }); continue; }
      const t = packViews.tabs.find((x) => x.pack === p.id && x.id === id);
      if (!t) { fail(at, `console.sidebar_end: ${id} is not one of the pack's tabs`); continue; }
      if (t.group) { fail(at, `console.sidebar_end: tab ${id} has a group (${t.group}): the foot of the sidebar has no heading; drop its group`); continue; }
      if (sectionParent(t) || t.inside) { fail(at, `console.sidebar_end: tab ${id} is ${t.inside ? "inside Settings" : "an in-page tab"}, not a sidebar entry`); continue; }
      if (shownTabs().some((x) => x.pack === p.id && x.id === id)) out.push({ tab: { pack: p.id, id } });
    }
  }
  return out;
})();
/**
 * mold_v0-341: pack.json console.sidebar_end_label: the foot group's heading ("" with none, as before). Refused when it is
 * another sidebar group's heading (a pack tab's group), any case, or when packs name two.
 */
const SIDEBAR_END_LABEL = (() => {
  let out = "";
  if (profileSidebar) return out;
  for (const p of packs.filter((x) => x.json?.console?.sidebar_end_label !== undefined && x.json?.console?.sidebar_end !== undefined)) {
    const at = `packs/${p.id}/pack.json`, label = p.json.console.sidebar_end_label;
    if (out && out !== label) { fail(at, `console.sidebar_end_label: another pack names the foot's heading (${out})`); continue; }
    const same = packViews.tabs.find((t) => t.group && t.group.toLowerCase() === label.toLowerCase());
    if (same) { fail(at, `console.sidebar_end_label: ${label} is already a group's heading (tab ${same.id} of pack ${same.pack}): name the foot otherwise`); continue; }
    out = label;
  }
  return out;
})();
function isEndTab(t) { return !profileSidebar && SIDEBAR_END.some((x) => x.tab && x.tab.pack === t.pack && x.tab.id === t.id); }
function sidebarEndUrls() {
  if (profileSidebar) return [];
  return SIDEBAR_END.map((x) => (x.settings ? "/app/settings" : (() => { const t = shownTabs().find((y) => y.pack === x.tab.pack && y.id === x.tab.id); return t.kind === "page" ? appPageUrl(t.page) : SHELL_PAGES[t.kind] ?? tabUrl(t); })()));
}

// Their console URLs (web/src/packs/<id>/routes.json): each rewritten to the shell's host page route, and their redirects.
const PACK_ROUTES = { rewrites: [], redirects: [], declared: [] };
{
  const rewrites = [], redirects = [], seenUrl = new Set();
  const ROUTE_PATH = /^[a-z0-9][a-z0-9-]*(\/[a-z0-9][a-z0-9-]*)*$/;
  for (const id of webPacks) {
    const file = path.join(WEB_PACKS, id, "routes.json");
    const r = existsSync(file) ? readJson(file, `web/src/packs/${id}/routes.json`) : {};
    if (!r || typeof r !== "object") continue;
    for (const [area, prefix, to] of [["app", "/app/", `/app/host/${id}/`], ["admin", "/admin/", `/admin/host/${id}/`], ["site", "/", `/host/${id}/`]]) {
      for (const p of Array.isArray(r[area]) ? r[area] : []) {
        if (typeof p !== "string" || !ROUTE_PATH.test(p) || p.startsWith("host/") || p === "host") { fail(`web/src/packs/${id}/routes.json`, `${area}: ${JSON.stringify(p)} is not a page path`); continue; }
      // The shell's own pages win over a rewrite (mold_v0-142: /app/context is the account context component's).
      if (area === "app" && SHELL_APP_SEGMENTS.has(p.split("/")[0])) { fail(`web/src/packs/${id}/routes.json`, `app: ${p} is under the shell's own /app/${p.split("/")[0]}${p.split("/")[0] === "context" ? " (the account context and memory pages: pack.json memory turns them on, mold_v0-142)" : p.split("/")[0] === "journeys" ? " (the journeys component's page: pack.json journeys turns it on, mold_v0-143)" : ""}`); continue; }
      if (area === "admin" && SHELL_ADMIN_SEGMENTS.has(p.split("/")[0])) { fail(`web/src/packs/${id}/routes.json`, `admin: ${p} is under the shell's own /admin/${p.split("/")[0]}${p.split("/")[0] === "journeys" ? " (the journeys and tips components' page: pack.json journeys and tips turn it on, mold_v0-143)" : ""}`); continue; }
        const source = prefix + p;
        if (seenUrl.has(source)) fail(`web/src/packs/${id}/routes.json`, `${source} is claimed twice`);
        seenUrl.add(source);
        rewrites.push({ source, destination: to + p });
      }
    }
    if (r.redirects !== undefined) fail(`web/src/packs/${id}/routes.json`, "redirects are pack.json console.redirects (mold_v0-140): [{source, destination, permanent}]; this list is never read");
  }
  // Each pack's old addresses kept working (mold_v0-140: pack.json console.redirects, checked by src/pack-manifest.ts), in pack order.
  for (const p of packs) for (const x of p.json?.console?.redirects ?? []) {
    if (seenUrl.has(x.source)) fail(`packs/${p.id}/pack.json`, `console.redirects: ${x.source} is a page of the build (a host pack's routes.json): it cannot redirect`);
    redirects.push({ source: x.source, destination: x.destination, permanent: x.permanent !== false });
  }
  // A page the build declares (mold_v0-138): the landing block's request_page at its own path, rewritten to the shell's
  // route for it (web/src/app/(site)/declared/[page]); the lanes read `declared` to visit it (testing/console/surface.mts).
  const declared = [];
  const requestPage = landingPage.landing?.request_page;
  if (requestPage) {
    const owner = profileLanding?.request_page !== undefined ? "app" : packs.find((p) => p.json?.landing?.request_page !== undefined)?.id ?? "app";
    if (seenUrl.has(requestPage.path)) fail("landing", `request_page.path: ${requestPage.path} is a host pack's page (its routes.json): give the request page another path, or drop the other`);
    seenUrl.add(requestPage.path);
    rewrites.push({ source: requestPage.path, destination: "/declared/request" });
    declared.push({ path: requestPage.path, page: "request", pack: owner });
  }
  // A home tab (mold_v0-134): an overview that includes the Setup page's checklist or the notices is where /app or
  // /app/notices (and every address under it) now leads; a hidden page (mold_v0-130) leads to the console's home. The
  // one that includes the checklist is /app itself (mold_v0-175), its own /app/<id> of before leading there.
  // The notices lead to a home tab only when it shows them (mold_v0-216): a home tab draws them as its rail's notices
  // card, never as a section below the checklist; else /app/notices stays its own page (the notices emails link there).
  const home = Object.fromEntries(["setup", "notices"].map((x) => {
    const t = shownTabs().find((y) => y.kind === "overview" && (y.include ?? []).includes(x)
      && (x !== "notices" || !(y.include ?? []).includes("setup") || (y.rail ?? []).includes("notices")));
    return [x, t ? tabUrl(t) : null];
  }));
  // The nested addresses pack pages and tabs had before mold_v0-132 lead to their flat ones (bookmarks, old links).
  for (const f of flatAppPages()) redirects.push({ source: `/app/packs/${f.pack}/${f.id}`, destination: f.url, permanent: false });
  const homeTab = shownTabs().find(isHomeTab);
  if (homeTab) redirects.push({ source: appPageUrl(homeTab.id), destination: "/app", permanent: false });
  // An in-page tab of a sections tab (mold_v0-175): its own address of before leads to that tab of the page.
  for (const t of shownTabs()) if (sectionParent(t)) redirects.push({ source: SHELL_PAGES[t.kind] ?? appPageUrl(t.id), destination: tabUrl(t), permanent: false });
  // A team or keys tab inside Settings (mold_v0-280): the shell's page of before leads to its Settings tab.
  for (const t of insideTabs()) redirects.push({ source: SHELL_PAGES[t.kind], destination: `/app/settings?tab=${t.id}`, permanent: false });
  // mold_v0-340: Spending is Billing's tab (the Activity page's body): the Activity and Usage pages lead there; Alerts too,
  // and its Settings group's page when nothing else is left in it.
  for (const t of shownTabs()) if (billingHas("spending") && t.kind === "usage") fail(`packs/${t.pack}/pack.json`, `tab ${t.id}: the Activity page is Billing's Spending tab (console.billing names spending): drop this tab, or spending`);
  if (billingHas("spending")) for (const source of ["/app/activity", "/app/usage"]) redirects.push({ source, destination: "/app/billing?tab=spending", permanent: false });
  // mold_v0-347: receivers set up in a connect tab's panels: Inbound webhooks' old address leads to that tab; so do
  // Webhooks' (when there are none out) and the Connections group's page when nothing is left in it.
  {
    const first = [...LINKED_RECEIVERS.values()][0];
    const linked = first ? shownTabs().find((t) => t.pack === first.pack && t.id === first.tab) : null;
    if (first && !linked) fail(`packs/${first.pack}/pack.json`, `tab ${first.tab}: it sets up a receiver (connect.services.*.receiver) yet is not shown in this build`);
    if (linked && !SETTINGS_TABS.some((t) => t.id === "integrations")) {
      const url = tabUrl(linked);
      MOVED_SETTINGS.integrations = url;
      if (!SETTINGS_TABS.some((t) => t.id === "webhooks")) MOVED_SETTINGS.webhooks = url;
      if (!SETTINGS_TABS.some((t) => t.group === "connections")) redirects.push({ source: "/app/settings/connections", destination: url, permanent: false });
    }
  }
  if (MOVED_SETTINGS.alerts && !SETTINGS_TABS.some((t) => t.group === "automation")) redirects.push({ source: "/app/settings/automation", destination: MOVED_SETTINGS.alerts, permanent: false });
  if (home.notices) redirects.push(...["/app/notices", "/app/notices/:path*"].map((source) => ({ source, destination: home.notices, permanent: false })));
  redirects.push(...hiddenRedirects(HIDDEN.filter((h) => !(h === "notices" && home.notices)), home.setup ?? "/app"));
  refuse();
  // Written once the staff Records group is resolved (below): its entries of in-page tabs add their members' redirects.
  PACK_ROUTES.rewrites = rewrites; PACK_ROUTES.redirects = redirects; PACK_ROUTES.declared = declared;
}
// Every page route of the console's app directory (mold_v0-155), as Next names them (route groups left out): with the
// build's declared pages, tabs, record areas, docs and the routes above, web/src/lib/console-routes.ts tells which
// addresses are pages of this build, and web/src/proxy.ts answers any other under /app, /admin and /auth with the area's
// not-found page drawn on the server, a 404 (a thrown notFound() is drawn in the browser only). Left out: each area's
// [...missing] catch-all (it is what an unknown address meets without the proxy) and the console-status pages
// themselves (opened directly they are a 404 too).
{
  const APP_DIR = path.join(ROOT, "web", "src", "app");
  const pages = [];
  const walk = (dir, segs) => {
    for (const e of readdirSync(dir, { withFileTypes: true }).sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0))) {
      if (e.isDirectory()) {
        if (/^[_@]/.test(e.name)) continue;
        walk(path.join(dir, e.name), /^\(.+\)$/.test(e.name) ? segs : [...segs, e.name]);
      } else if (/^page\.(tsx|ts|jsx|js|mdx)$/.test(e.name)) pages.push(`/${segs.join("/")}`);
    }
  };
  if (existsSync(APP_DIR)) walk(APP_DIR, []);
  const statusPages = pages.filter((r) => r.split("/").includes("console-status"));
  // A capability's own pages (mold_v0-243: the workspace agent's) are pages of the build only while its flag is on: off,
  // they are not in the list (so the proxy answers them not found) and the list is what the build wrote before them.
  // mold_v0-256: a run's own page, a page of the build only while record_pages is on.
  const off = OFF_PAGES;
  const routes = pages.filter((r) => !statusPages.includes(r) && !/\/\[\.\.\.missing\]$/.test(r) && !off.includes(r));
  if (existsSync(APP_DIR)) files.set(path.join(OUT, "web", "src", "config", "console-routes.generated.json"), JSON.stringify({
    $comment: "Generated by scripts/gen-packs.mjs from web/src/app (mold_v0-155): the console's page routes, read by web/src/lib/console-routes.ts. Do not edit: run npm run gen:packs.",
    routes: [...new Set(routes)].sort(), status_pages: [...new Set(statusPages)].sort(),
  }, null, 2) + "\n");
}
if (existsSync(path.join(OUT, "orchestrator")))
  files.set(path.join(OUT, "orchestrator", "packs.generated.ts"), HEADER +
    "/** The host packs' orchestrator entries (mold_v0-039), relative to orchestrator/: main.ts runs the first, else the deterministic worker. */\n" +
    `export const ORCHESTRATOR_ENTRIES: readonly string[] = ${JSON.stringify(orchPacks.map((id) => `./packs/${id}/main.ts`))};\n`);
files.set(path.join(OUT, "src", "deploy-facts.generated.ts"), HEADER +
  "/** The deploy facts the factory wrote into this build copy (deploy-facts.json, mold_v0-050), read by src/data-map.ts; null without them. */\n" +
  `export const DEPLOY_FACTS: unknown = ${deployFacts ? json(deployFacts) : "null"};\n`);
// The build's words (mold_v0-100): the profile's own layer for the server (which lays it over the packs it loads,
// src/vocabulary.ts), the resolved words for the console, and the engine's own source for the console to run.
const buildWords = resolveWords([appWords, hostWords, ...packs.map((p) => p.manifest.words)]);
files.set(path.join(OUT, "src", "vocabulary.generated.ts"), HEADER +
  "/** The app's own words (profile.json `words`), laid over the host pack's and the packs' by src/vocabulary.ts. */\n" +
  `export const PROFILE_WORDS: Readonly<Record<string, string>> = ${json(appWords)};\n` +
  "/** A host pack's words for its own engine (host.profile.words): the shared copy's, never the generic run engine's pages'. */\n" +
  `export const HOST_WORDS: Readonly<Record<string, string>> = ${json(hostWords)};\n`);
files.set(path.join(OUT, "web", "src", "config", "vocabulary.generated.ts"), HEADER +
  "/** The build's words (src/words.ts: the neutral BASE, under the packs' pack.json words, under the profile's), for the console. */\n" +
  `export const WORDS = ${json(buildWords)} as const;\n`);
files.set(path.join(OUT, "web", "src", "lib", "words.generated.ts"),
  HEADER.replace("from packs/*/pack.json and profile.json", "from src/words.ts (a copy, so the console runs the server's words engine)") + readFileSync(WORDS_ENGINE, "utf8"));
// The shell's texts (mold_v0-141): the console's copy of their list and neutral words, as the words engine's.
files.set(path.join(OUT, "web", "src", "lib", "shell-texts.generated.ts"),
  HEADER.replace("from packs/*/pack.json and profile.json", "from src/shell-texts.ts (a copy, so the console has the shell's texts)") + readFileSync(path.join(HERE, "..", "src", "shell-texts.ts"), "utf8"));
files.set(path.join(OUT, "src", "profile.generated.ts"), HEADER +
  "/** The profile (profile.json over the neutral default): the names the shell shows. Read through src/profile.ts. */\n" +
  `export const GENERATED_PROFILE = ${json((({ agent_icon: _ai, avatar_palette: _ap, ...p }) => p)(profile))} as const;\n`);
// The emails' pitch (mold_v0-101): the landing block's hero subheadline, in a module of its own so the landing block
// never reaches the profile modules (the MCP surface and the console's names).
files.set(path.join(OUT, "src", "email-pitch.generated.ts"), HEADER +
  "/** The landing block's hero subheadline (mold_v0-101): the welcome email's pitch when the profile has no email.pitch (src/email.ts); null without one. */\n" +
  `export const GENERATED_EMAIL_PITCH: string | null = ${JSON.stringify(landingHero?.subheadline ?? null)};\n`);

const nav = (area) => {
  const groups = new Map();
  for (const p of packs) for (const pg of p.pages.filter((x) => x.area === area)) {
    if (!groups.has(pg.nav_group)) groups.set(pg.nav_group, []);
    groups.get(pg.nav_group).push({ title: pg.title, url: packPageUrl(pg), ...(pg.icon ? { icon: pg.icon } : {}), items: [] });
  }
  return [...groups].map(([label, items]) => ({ label, items }));
};
const allPages = packs.flatMap((p) => p.pages);
/** A tab's icon when it declares none, by kind (the sidebar's entry for it). */
const DEFAULT_ICONS = { agent_runs: "play", overview: "dashboard", area: "kanban", runs: "play", reports: "page", credentials: "settings", usage: "chartLine", schedules: "calendar", notices: "notification", setup: "rocket", billing: "billing", profile: "account", team: "teams", keys: "lock", page: "page", files: "page", agent: "code",
  // mold_v0-335: a sections tab without an icon of its own (its entry had none, and the console's type requires one).
  sections: "dashboard" };
/**
 * Each record area's icon (mold_v0-242; src/record-icons.ts): its own `icon`; else the icon of the customer tab that
 * shows it (the sidebar entry of the first shown tab over it alone, else of one that merges it: the tab itself, or the
 * sections tab it is an in-page tab of), when that entry declares one; else one from its name that no other Records entry
 * has and no other staff sidebar entry shows (the shell's, read from web/src/config/nav-config.ts adminNav, the host
 * packs', the packs' admin pages), nor, while one is left, any customer sidebar entry.
 */
const areaIcons = (() => {
  const shown = shownTabs();
  const entryIcon = (t) => (sectionParent(t) ?? t).icon ?? null;
  const tabIcons = {};
  for (const a of recordAreas) {
    const over = shown.filter((t) => t.kind === "area" && t.area === a.name);
    const merged = shown.filter((t) => t.kind === "area" && t.area !== a.name && (t.areas ?? []).some((x) => x.area === a.name));
    const icon = [...over, ...merged].map(entryIcon).find(Boolean);
    if (icon) tabIcons[a.name] = icon;
  }
  // The shell's own entries of each sidebar, as nav-config.ts writes them (test:console-sidebar holds the result to the
  // sidebars the console builds).
  const navConfig = readFileSync(path.join(HERE, "..", "web", "src", "config", "nav-config.ts"), "utf8");
  const block = (start, end) => { const i = navConfig.indexOf(start); const j = navConfig.indexOf(end, i + 1); return i < 0 ? "" : navConfig.slice(i, j < 0 ? undefined : j); };
  const iconsIn = (text) => [...text.matchAll(/icon:\s*'([A-Za-z]+)'/g)].map((m) => m[1]);
  const shellAdmin = iconsIn(block("export const adminNav", "export function mergeNav"));
  const shellApp = iconsIn(block("const shellPortalNav", "export function withSettings"));
  const pageIcons = (area) => allPages.filter((pg) => pg.area === area && pg.icon).map((pg) => pg.icon);
  const staffIcons = [...shellAdmin, ...hostNavIcons.admin, ...pageIcons("admin"), ...(journeyFacts || tipFacts ? ["route"] : [])];
  const avoidIcons = [...shellApp, ...hostNavIcons.app, ...pageIcons("app"), ...workspaceItems.map((x) => x.icon), "chartLine", "settings",
    ...shown.filter((t) => !sectionParent(t)).map((t) => t.icon ?? DEFAULT_ICONS[t.kind])];
  return recordAreaIcons(recordAreas.map((a) => ({ name: a.name, scope: a.scope, icon: a.icon ?? null })), { tabIcons, staffIcons, avoidIcons });
})();
// Two areas that declare one icon keep it (their entries then look alike): a warning, not a refusal (mold_v0-242).
{
  const twice = recordIconDuplicates(recordAreas.map((a) => ({ name: a.name, icon: a.icon ?? null })));
  if (twice.length) console.log(`gen-packs: warning: ${twice.length} icon(s) declared by more than one record area (their Records entries look alike):\n  ${twice.map((d) =>
    `${d.icon}: ${d.areas.map((n) => `${recordAreas.find((a) => a.name === n).pack}/${n}`).join(", ")}`).join("\n  ")}`);
}
/**
 * The staff sidebar's Records group (mold_v0-271): every shared area the staff console lists (its admin list not
 * withheld), in pack order; or, when the profile or a pack declares console.admin_records, exactly its entries in its
 * order: shared areas by name and the shell's staff pages by id (each at its own address, which then leaves its own
 * group: web/src/config/nav-config.ts). An area left out keeps its page, its API and its MCP tools.
 */
const recordAdminItems = (() => {
  const staffAreas = recordAreas.filter((a) => a.scope === "platform" && !listWithheld(a.name, "admin_list"));
  const d = declaredAdminRecords();
  if (!d.at) return staffAreas.map((a) => ({ title: a.label, url: `/admin/records/${a.name}`, icon: areaIcons[a.name], items: [] }));
  const journeyNoun = (() => { const t = consoleTexts["journeys.many"] ?? SHELL_TEXTS["journeys.many"].text; return t.charAt(0).toUpperCase() + t.slice(1); })();
  // The shell's staff pages the group may hold, each where the build has it (else: why there is none).
  const PAGES = {
    journeys: journeyFacts || tipFacts ? { title: journeyFacts ? journeyNoun : "Tips", url: "/admin/journeys", icon: "route" } : "no pack turns journeys or tips on (pack.json journeys, tips)",
    recipes: FEATURE_ON.workspace_recipes && FEATURE_ON.agent_harness ? { title: "Recipes", url: "/admin/recipes", icon: "sparkles" }
      : !FEATURE_SETTING.workspace_recipes ? "features.workspace_recipes is false" : "the workspace agent is off (features.agent_harness = true turns it on; recipes are its profiles' workspaces)",
    "agent-profiles": FEATURE_ON.agent_harness ? { title: "Agent profiles", url: "/admin/agent-profiles", icon: "userPen" } : "the workspace agent is off (features.agent_harness)",
    repositories: workspaceFilesRepositories.length ? { title: "Data repositories", url: "/admin/repositories", icon: "book" } : "no pack declares a workspace_files repository",
    // mold_v0-291: the Programs page (flag nested_runs with agent_harness).
    programs: FEATURE_ON.nested_runs && FEATURE_ON.agent_harness ? { title: "Programs", url: "/admin/programs", icon: "sparkles" }
      : !FEATURE_SETTING.nested_runs ? "features.nested_runs is false" : "the workspace agent is off (features.agent_harness = true turns it on; programs are what its sessions spawn)",
  };
  /** One list the group names (a plain entry, or an in-page tab of one that holds several): its entry, or null (refused). */
  const listItem = (e, w) => {
    const area = recordAreas.find((a) => a.name === e.id);
    const page = Object.hasOwn(PAGES, e.id) ? PAGES[e.id] : undefined;
    if (area && page !== undefined) { fail(w, `is both a record area and a staff page: rename the area`); return null; }
    if (area) {
      if (area.scope !== "platform") { fail(w, `holds each workspace's own records: the staff Records group lists shared (platform-scope) areas only`); return null; }
      if (listWithheld(area.name, "admin_list")) { fail(w, `its staff list is withheld (pack.json mcp withheld admin_list): there is no page to list`); return null; }
      return { title: e.label ?? area.label, url: `/admin/records/${area.name}`, icon: areaIcons[area.name], area: area.name };
    }
    if (page !== undefined) {
      if (typeof page === "string") { fail(w, `${page}, so there is no such page to list`); return null; }
      return { ...page, title: e.label ?? page.title };
    }
    fail(w, `no shared record area is named ${e.id} (${staffAreas.map((a) => a.name).join(", ") || "none"}) and it is not a staff page (${ADMIN_RECORDS_PAGES.join(", ")})`);
    return null;
  };
  const items = [];
  d.entries.forEach((e, i) => {
    const w = `${d.at}.show[${i}] ${e.id}`;
    if (!e.tabs) {
      const x = listItem(e, w);
      if (x) { const { area: _a, ...item } = x; items.push({ ...item, items: [] }); }
      return;
    }
    // mold_v0-281: one entry, its lists as in-page tabs on /admin/records-group/<id>?tab=<member> (web/src/app/admin/
    // records-group/[group]); its id names no list of its own (that address would be two things).
    if (recordAreas.some((a) => a.name === e.id)) { fail(w, `is a record area's name: an entry of in-page tabs has an id of its own`); return; }
    const tabs = e.tabs.map((t, j) => [t, listItem(t, `${d.at}.show[${i}].tabs[${j}] ${t.id}`)]).filter(([, x]) => x)
      .map(([t, x]) => ({ id: t.id, label: x.title, url: x.url, ...(x.area ? { area: x.area } : {}) }));
    if (tabs.length !== e.tabs.length) return;
    items.push({ title: e.label, url: `/admin/records-group/${e.id}`, icon: areaIcons[tabs[0].area] ?? PAGES[tabs[0].id]?.icon, items: [], inPageTabs: tabs });
  });
  // One icon per entry, as in every Records group (mold_v0-242): two alike is a warning, not a refusal.
  const twice = [...new Set(items.map((x) => x.icon).filter((x, i, xs) => xs.indexOf(x) !== i))];
  if (twice.length) console.log(`gen-packs: warning: the staff Records group shows ${twice.join(", ")} on more than one entry (${d.at})`);
  refuse();
  return items;
})();
// mold_v0-281: an entry of in-page tabs: each member's own list address of before leads to its tab (its records' own
// pages, /admin/records/<area>/<key>, and a recipe's, /admin/recipes/<id>, stay where they are).
for (const g of recordAdminItems) for (const t of g.inPageTabs ?? [])
  PACK_ROUTES.redirects.push({ source: t.url, destination: `${g.url}?tab=${t.id}`, permanent: false });
// mold_v0-284: with agent_harness on, the staff Agent profiles page is Agent configuration's Profiles tab
// (web/src/config/nav-config.ts agentConfigTabs): its address leads there, its query (?profile=<id>) kept. Not when the
// staff Records group lists it (console.admin_records agent-profiles): it stays there, as a plain entry or a tab of one.
if (FEATURE_ON.agent_harness && !recordAdminItems.some((i) => i.url === "/admin/agent-profiles" || i.inPageTabs?.some((t) => t.url === "/admin/agent-profiles")))
  PACK_ROUTES.redirects.push({ source: "/admin/agent-profiles", destination: "/admin/configuration?tab=profiles", permanent: false });
files.set(path.join(OUT, "web", "src", "config", "pack-routes.generated.json"), JSON.stringify({ $comment: "Generated by scripts/gen-packs.mjs from web/src/packs/*/routes.json (mold_v0-039). Do not edit: run npm run gen:packs.", rewrites: PACK_ROUTES.rewrites, redirects: PACK_ROUTES.redirects, ...(PACK_ROUTES.declared.length ? { declared: PACK_ROUTES.declared } : {}) }, null, 2) + "\n");
/** A pack page's address: flat in the customer console (mold_v0-132), /admin/packs/<pack>/<id> in the admin console. */
function packPageUrl(pg) { return pg.area === "app" ? appPageUrl(pg.id) : `/admin/packs/${pg.pack}/${pg.id}`; }
files.set(path.join(OUT, "web", "src", "config", "pack-nav.generated.ts"), HEADER +
  "import type { NavGroup, NavItem } from '@/types';\n\n" +
  "/**\n * A pack's console page: the shell's generic page (app/app/[page], flat since mold_v0-132; app/admin/packs/[pack]/[page])\n" +
  " * shows the rows its data route returns.\n */\n" +
  "export interface PackPage {\n  pack: string;\n  id: string;\n  area: 'app' | 'admin';\n  /** Its address: /app/<id>, or /admin/packs/<pack>/<id>. */\n  url: string;\n  title: string;\n  description: string | null;\n  data: string;\n  columns: { key: string; label: string }[];\n}\n\n" +
  `export const packPages: PackPage[] = ${json(allPages.map(({ nav_group: _g, icon: _i, ...pg }) => ({ ...pg, url: packPageUrl(pg) })))};\n\n` +
  "/** Sidebar groups the packs add to /app (after the shell's own). */\n" +
  `export const packPortalNav: NavGroup[] = ${json(nav("app"))};\n\n` +
  "/** Sidebar groups the packs add to /admin (after the shell's own). */\n" +
  `export const packAdminNav: NavGroup[] = ${json(nav("admin"))};\n\n` +
  "/** A record area a pack declares (mold_v0-047): the shell's generic list and detail pages (app/{app,admin}/records/[area]). */\n" +
  "export interface RecordAreaSpec {\n  pack: string;\n  name: string;\n  label: string;\n  description: string | null;\n" +
  "  /** Its icon wherever it shows (mold_v0-242; src/record-icons.ts): its own, its customer tab's, else one picked from its name. */\n  icon: NonNullable<NavItem['icon']>;\n" +
  "  role: 'source' | 'check' | 'asset';\n" +
  "  /** mold_v0-336: what its records are called, plural (a list's footer counts with it); absent: records. */\n  plural?: string;\n" +
  "  scope: 'platform' | 'workspace';\n  fields: RecordFieldSpec[];\n  list_columns: string[];\n  links: { field: string; area: string }[];\n" +
  "  lifecycle: { field: string; initial: string; transitions: { from: '*' | string[]; to: string; label?: string; roles?: string[] }[]; supersedes?: { scope_fields: string[]; when_enters: string; previous_to: string } } | null;\n" +
  "  /** Its clocks (mold_v0-191): each record's deadline, shown as a column and filtered by its status. */\n  clocks?: { name: string; label: string }[];\n" +
  "  /** Who may export it, when its contract says (mold_v0-235; else every role that may read it). */\n  export_roles?: string[];\n" +
  "  /** Who may import a file into it, when its contract grants import (mold_v0-234; else nobody). */\n  import_roles?: string[];\n" +
  "  /** Its own lists' primary action (mold_v0-237: its Settings tab, its Records page; src/metric-spec.ts areaListAction). */\n" +
  "  action?: { kind: 'create_record'; label: string | null; area: string };\n" +
  // mold_v0-253: a record page's layout, only while record_pages is on (off, this file is what it was before the flag).
  (FEATURE_ON.record_pages ? "  /** Its record page's layout (mold_v0-253, flag record_pages; web/src/features/records/detail-layout.ts). */\n  detail?: import('@/features/records/detail-layout').DetailLayout;\n" : "") +
  // mold_v0-259: who may see its records, only while teams is on (off, this file is what it was before the flag).
  (FEATURE_ON.teams ? "  /** Who sees each record (mold_v0-259, flag teams): the modes it takes, a new record's, and whether it names collaborators. */\n  visibility?: { modes: ('workspace' | 'team' | 'private')[]; default: 'workspace' | 'team' | 'private'; collaborators?: boolean } | { inherit: string };\n" : "") +
  "}\n\n" +
  "/** A field of a record area (typed by mold_v0-057). */\n" +
  "export interface RecordFieldSpec {\n  name: string;\n  label: string;\n  type: string;\n  help?: string;\n  required?: boolean;\n" +
  "  options?: (string | { value: string; label?: string })[];\n  to?: string;\n  multiple?: boolean;\n  min?: number;\n  max?: number;\n  max_length?: number;\n" +
  "  /** Encrypted at rest (mold_v0-194): every read shows \"[encrypted]\"; an explicit reveal returns the value. */\n  encrypted?: boolean;\n  reveal_roles?: string[];\n  searchable?: 'equality';\n  /** A URL whose document the record's card previews (mold_v0-220). */\n  preview?: 'document';\n  /** mold_v0-289: the unit a number reads with (usd, s, min, %). */\n  unit?: string;\n  /** mold_v0-289: a chips field's values in plain words. */\n  chip_words?: boolean;\n  /** mold_v0-309: a text field's known values in words. */\n  labels?: Record<string, string>;\n  /** mold_v0-309: set only by the app's actions (never in a form). */\n  set_by?: 'action';\n" +
  (FEATURE_ON.record_pages ? "  /** A copy button beside its value on the record's page (mold_v0-253). */\n  copyable?: boolean;\n  /** mold_v0-262: a json list of strings shown as chips. */\n  display?: 'chips';\n" : "") +
  (FEATURE_ON.record_rules ? "  /** mold_v0-260: a reference's condition on the records it may name. */\n  where?: unknown;\n  /** mold_v0-334: the where applies to new picks only; a record keeps a value retired since. */\n  filter_new_only?: boolean;\n" : "") +
  (FEATURE_ON.record_resources ? "  /** mold_v0-285: a database field's provider: core, a schema of its own in the app's database. */\n  provider?: 'core';\n" : "") + "}\n\n" +
  `export const recordAreas: RecordAreaSpec[] = ${json(recordAreas.map((a) => ({ pack: a.pack, name: a.name, label: a.label, description: a.description ?? null, icon: areaIcons[a.name], ...(a.plural ? { plural: a.plural } : {}), role: a.role,
    // mold_v0-253: copyable and the page's layout reach the console only while record_pages is on.
    scope: a.scope, fields: FEATURE_ON.record_pages ? a.fields : a.fields.map(({ copyable: _c, display: _d, ...f }) => f), list_columns: a.list_columns ?? a.fields.slice(0, 4).map((f) => f.name), links: linksOf(a), lifecycle: a.lifecycle ?? null,
    ...(FEATURE_ON.record_clocks && a.clocks?.length ? { clocks: a.clocks.map((c) => ({ name: c.name, label: c.label })) } : {}),
    // The action of its own lists (mold_v0-237); a reason for none is shown nowhere (listed below for a Settings tab).
    ...(packViews.areaActions?.[a.name]?.action ? { action: packViews.areaActions[a.name].action } : {}), ...contractRoles(a),
    // mold_v0-312: a test_connection action's probe (the call it makes) is the server's: the console gets the action only.
    ...(FEATURE_ON.record_pages && a.detail ? { detail: a.detail.actions?.some((x) => x?.probe) ? { ...a.detail, actions: a.detail.actions.map(({ probe: _p, ...x }) => x) } : a.detail } : {}),
    ...(FEATURE_ON.teams && a.visibility && a.scope === "workspace" ? { visibility: typeof a.visibility.inherit === "string" ? { inherit: a.visibility.inherit } : { modes: a.visibility.modes, default: a.visibility.default, ...(a.visibility.collaborators ? { collaborators: true } : {}) } } : {}) })))};\n\n` +
  "/** The /app sidebar's Records group: every area (a workspace reads shared areas and its own). */\n" +
  `export const recordPortalNav: NavGroup[] = ${json(recordAreas.some((a) => !listWithheld(a.name) && !a.settings) ? [{ label: "Records", items: recordAreas.filter((a) => !listWithheld(a.name) && !a.settings).map((a) => ({ title: a.label, url: `/app/records/${a.name}`, icon: areaIcons[a.name], items: [] })) }] : [])};\n\n` +
  "/** The areas whose export_<area> tool a pack withholds (mold_v0-108, mold_v0-067): their console pages offer no Export CSV. */\n" +
  `export const exportWithheldAreas: string[] = ${json(recordAreas.filter((a) => listWithheld(a.name, "export")).map((a) => a.name))};\n\n` +
  // mold_v0-271: or exactly the entries console.admin_records lists (recordAdminItems); mold_v0-281: an entry of
  // in-page tabs carries them (inPageTabs: each member's id, label, its own address and its area).
  "/** The /admin sidebar's Records group: the platform-scope areas staff maintain. */\n" +
  `export const recordAdminNav: NavGroup[] = ${json(recordAdminItems.length ? [{ label: "Records", items: recordAdminItems }] : [])};\n\n` +
  "/** The /app sidebar's Workspace group: Credentials (mold_v0-034) when a pack declares a credential field, Schedules\n" +
  " * (mold_v0-035) when the build has a job kind, Notices when a check area declares due dates, Files (mold_v0-056)\n" +
  " * when a pack has a workspace store. */\n" +
  `export const workspacePortalNav: NavGroup[] = ${json(workspaceItems.length ? [{ label: "Workspace", items: workspaceItems }] : [])};\n\n` +
  "/** How many onboarding steps the packs declare (mold_v0-011): 0 leaves the Setup page exactly as the shell's. */\n" +
  `export const packOnboardingSteps = ${onboardingSteps.length};\n\n` +
  "/** How many workspace_files repositories the packs declare (mold_v0-129, mold_v0-283): the admin console's Data repositories page shows with one. */\n" +
  `export const repositoryCount = ${workspaceFilesRepositories.length};\n\n` +
  "/** Whether a kind of this build may need a workspace's private network (mold_v0-036): Settings › Credentials and the guide\n" +
  " * then show the on-premises runner. */\n" +
  `export const onPremRunners = ${privateNetworkKindCount > 0};\n\n` +
  "/** The shell's customer pages this build hides (mold_v0-130, src/console-pages.ts): left out of the sidebar, redirected to /app. */\n" +
  `export const hiddenConsoleUrls: string[] = ${json(HIDDEN.map((h) => CONSOLE_PAGES[h]))};\n` +
  // Settings (mold_v0-218, assembled from the features registry since mold_v0-219): the tabs each capability that is on
  // contributes, in four fixed groups, and the record areas a pack declares as settings (web/src/config/settings.ts lays
  // them out: none, one table, one strip, or a sidebar group per group past 5 tabs).
  "\n/** Settings (mold_v0-218): whether its Credentials and Email tabs show (kept for the pages that ask only that). */\n" +
  `export const settingsPage = ${json({ credentials: SETTINGS_TABS.some((t) => t.id === "credentials"), email: SETTINGS_TABS.some((t) => t.id === "email") })};\n` +
  // mold_v0-348: which parts of Settings › Credentials this build mounts (src/credential-routes.ts, src/oauth-routes.ts,
  // src/github-app-routes.ts, the runners): the tab asks only those (a part not mounted answers 404), and a tab whose only
  // part is the GitHub connection shows once the platform's GitHub App is set up (web/src/features/settings).
  "\n/** Settings › Credentials (mold_v0-348): the parts this build mounts: the vault's fields, OAuth connections, the GitHub connection, runners. */\n" +
  `export const credentialsTabParts = ${json({ vault: credentialFields.length > 0, oauth: credentialFields.some((c) => !!c.oauth), github: credentialFields.some((c) => !!c.github_app) || FEATURE_ON.agent_harness === true, runners: privateNetworkKindCount > 0 })};\n` +
  "\n/** A Settings tab (mold_v0-219): a shell tab a capability contributes, or a pack's record area declared as settings. */\n" +
  "export interface SettingsTabSpec {\n  id: string;\n  label: string;\n  group: 'access' | 'connections' | 'automation' | 'data_trust';\n" +
  // 'agent' (mold_v0-252) only while agent_harness is on: a quiet_off flag leaves the file as it was while off.
  `  kind: 'credentials' | 'api_keys' | 'allowed_origins' | 'email' | 'webhooks' | 'integrations' | 'alerts' | 'signing' | ${FEATURE_ON.agent_harness ? "'agent' | " : ""}${FEATURE_ON.teams ? "'teams' | " : ""}${SETTINGS_TABS.filter((t) => t.kind === "team" || t.kind === "keys").map((t) => `'${t.kind}' | `).join("")}'area';\n  /** The record area (kind area). */\n  area?: string;\n  pack?: string;\n` +
  // mold_v0-280: who sees a team or keys tab inside Settings, when its pack's tab narrows it (only then, so every other build's file is as it was).
  (SETTINGS_TABS.some((t) => t.roles) ? "  /** The account roles that see the tab (every role when absent). */\n  roles?: string[];\n" : "") + "}\n" +
  "/** Settings' tabs, in group order (Access, Connections, Automation, Data & trust), each group's shell tabs first. */\n" +
  `export const settingsTabs: SettingsTabSpec[] = ${json(SETTINGS_TABS)};\n` +
  "\n/** Settings › Alerts (mold_v0-219): who is told, and when, by the due dates and the clocks' reminders and escalation steps. */\n" +
  "export interface AlertRule { area: string; area_label: string; source: 'due' | 'clock'; clock?: string; step: string; when: string; who: string[]; does?: string }\n" +
  `export const alertRules: AlertRule[] = ${json(ALERT_RULES)};\n` +
  "\n/** mold_v0-340: Billing's in-page tabs as a pack names them (console.billing), in order; null: Billing's own. */\n" +
  "export interface BillingTabSpec { id: 'spending' | 'people' | 'teams' | 'rules' | 'alerts' | 'access-log'; label?: string; settings_teams?: boolean; with_alerts?: boolean }\n" +
  `export const billingTabs: BillingTabSpec[] | null = ${json(BILLING?.tabs ?? null)};\n` +
  "/** mold_v0-340: Settings tabs that live in Billing instead: their id -> their address there (an old ?tab= leads on). */\n" +
  `export const movedSettingsTabs: Record<string, string> = ${json(MOVED_SETTINGS)};\n` +
  "/** mold_v0-340: the foot of the /app sidebar (console.sidebar_end): its entries' addresses, /app/settings for Settings. */\n" +
  `export const sidebarEnd: string[] = ${json(sidebarEndUrls())};\n` +
  "/** mold_v0-341: the foot's heading (console.sidebar_end_label); '' for none. */\n" +
  `export const sidebarEndLabel: string = ${json(SIDEBAR_END_LABEL)};\n` +
  "/** What the developer console shows (mold_v0-201): on, and whether the app takes webhooks in (an Inbound tab). */\n" +
  `export const developerConsole = ${json({ on: !!developerFacts, inbound: !!developerFacts?.webhooks_in?.length, ...(developerFacts && !hasWebhooksOut(developerFacts) ? { webhooks_out: false } : {}), ...(LINKED_RECEIVERS.size ? { linked: [...LINKED_RECEIVERS.keys()] } : {}), ...drainConsole() })};\n` +
  // The workspace's neutral Activity page (mold_v0-008): tool calls and run spend per member and run, once a pack adds
  // tools or runs. With zero packs the sidebar is the shell's own; a build may hide it (mold_v0-130). The staff's
  // every-workspace Activity page is gone (mold_v0-211). A host pack's mcp block (mold_v0-137: its server instructions
  // and slash commands) adds no tool or run, so it alone does not count.
  // Under the shell's Insights heading, beside Usage (mold_v0-279: a heading "Activity" over its one entry Activity is refused).
  (packs.some((p) => p.manifest.entry !== null || Object.keys(defsByPack[p.id]?.declared ?? {}).some((k) => !(p.host && k === "mcp"))) ? "\n/** The workspace's Activity page (mold_v0-008): in the sidebar when the build has a pack (a pack with tools or declarations: a host pack's own pages are its own). */\n" +
    `export const usagePortalNav: NavGroup[] = ${json(HIDDEN.includes("activity") || billingHas("spending") ? [] : [{ label: "Insights", items: [{ title: "Activity", url: "/app/activity", icon: "chartLine", items: [] }] }])};\n`
    : "\n/** The workspace's Activity page (mold_v0-008): in the sidebar when the build has a pack (a pack with tools or declarations: a host pack's own pages are its own). */\nexport const usagePortalNav: NavGroup[] = [];\n") +
  viewsModule());
// The share image (mold_v0-093; web/src/features/site/share-image.tsx): its words and alternative text, or the brand's own picture.
files.set(path.join(OUT, "web", "src", "config", "share-image.generated.ts"), HEADER +
  "import type { ShareImageSpec } from '@/features/site/share-image-types';\n\n" +
  "/** The share image (mold_v0-093): drawn from these words and the build's brand, or the brand's own picture (brand/share-image.png). */\n" +
  `export const shareImage: ShareImageSpec = ${json(shareImage)};\n`);
files.set(path.join(OUT, "web", "src", "config", "landing.generated.ts"), HEADER +
  "import type { LandingBlock, LandingClient, OfferFooterItem } from '@/features/site/landing-types';\n\n" +
  "/** The landing block (mold_v0-091, mold_v0-122; src/landing.ts): a pack's pack.json `landing` with profile.json `landing` over it, as sections; null: the neutral page. */\n" +
  `export const landing: LandingBlock | null = ${json(landingPage.landing)};\n\n` +
  "/** The agents the install pages offer (src/connect-catalog.ts, profile.json install_clients), for the landing page's logos (mold_v0-122). */\n" +
  `export const landingClients: readonly LandingClient[] = ${json(landingClients)};\n\n` +
  "/** The source offer's footer items (src/source-offer.ts offerFooterItems), as the install pages say them; [] when nothing is offered. */\n" +
  `export const sourceOfferItems: readonly OfferFooterItem[] = ${json(landingPage.offer)};\n`);
// The access-request form's own fields (mold_v0-102, src/access-request.ts), checked above; []: the shell's own fields only.
files.set(path.join(OUT, "src", "access-request.generated.ts"), HEADER +
  "import type { AccessField, AccessFormConfig } from \"./access-request.js\";\n\n" +
  "/** The access-request form's own fields (mold_v0-102): the packs' pack.json access_request, or profile.json's; [] without. */\n" +
  `export const GENERATED_ACCESS_FIELDS: readonly AccessField[] = ${json(ACCESS_FIELDS)};\n` +
  "/** A whole form declared in access_request (mold_v0-289), null when only the fields are. */\n" +
  `export const GENERATED_ACCESS_FORM: AccessFormConfig | null = ${json(ACCESS_JOINED.form)};\n`);
files.set(path.join(OUT, "web", "src", "config", "access-request.generated.ts"), HEADER +
  "import type { AccessField, AccessFormConfig } from '@/lib/access-request.generated';\n\n" +
  "/** The access-request form's own fields (mold_v0-102, src/access-request.ts): the request form asks them, /admin/requests labels them. */\n" +
  `export const accessFields: readonly AccessField[] = ${json(ACCESS_FIELDS)};\n` +
  "/** A whole form declared in access_request (mold_v0-289), null when only the fields are. */\n" +
  `export const accessForm: AccessFormConfig | null = ${json(ACCESS_JOINED.form)};\n`);
files.set(path.join(OUT, "web", "src", "lib", "access-request.generated.ts"),
  HEADER.replace("from packs/*/pack.json and profile.json", "from src/access-request.ts (a copy, so the console runs the server's rules)") + readFileSync(ACCESS_REQUEST, "utf8"));
// The client skill (mold_v0-144, src/client-skill-config.ts): at most one pack's pack.json `client_skill`, the app's
// profile.json one over it; null: the skill is generated from the profile and the server alone.
files.set(path.join(OUT, "src", "client-skill.generated.ts"), HEADER +
  "import type { ClientSkillConfig } from \"./client-skill-config.js\";\n\n" +
  "/** The client skill's config (mold_v0-144, src/client-skill-config.ts): a pack's pack.json client_skill with the app's profile.json one over it; null: generated from the profile and the server alone. */\n" +
  `export const GENERATED_CLIENT_SKILL: ClientSkillConfig | null = ${json(clientSkill)};\n`);
// The legal pages (mold_v0-109, src/legal.ts): the app's own `legal`, checked above; null: no legal pages, no links.
files.set(path.join(OUT, "src", "legal.generated.ts"), HEADER +
  "import type { Legal } from \"./legal.js\";\n\n" +
  "/** profile.json `legal` (mold_v0-109, src/legal.ts): the install pages' footer links; null: no legal pages. */\n" +
  `export const GENERATED_LEGAL: Legal | null = ${json(profileLegal)};\n`);
files.set(path.join(OUT, "web", "src", "config", "legal.generated.ts"), HEADER +
  "import type { Legal } from '@/features/site/legal-types';\n\n" +
  "/** profile.json `legal` (mold_v0-109, src/legal.ts): /terms, /privacy, their links and the sitemap; null: no legal pages. */\n" +
  `export const legal: Legal | null = ${json(profileLegal)};\n`);
// mold_v0-316 (flag agent_quick_commands): the workspace agent's blank screen and "/" menu, as the packs declare them
// (pack.json agent_defaults, tabs[].agent; src/pack-api.ts AgentDefaultsSchema, TabAgentSchema): the app's defaults and
// each shown tab's own, by tab id. Always written (the console imports it); empty while the flag is off.
{
  const declaring = packs.filter((p) => p.json?.agent_defaults !== undefined);
  if (declaring.length > 1) fail("packs", `agent_defaults: ${declaring.map((p) => p.id).join(" and ")} both declare them: declare them once (one pack's pack.json)`);
  const on = FEATURE_ON.agent_quick_commands === true;
  const strip = (v) => JSON.parse(JSON.stringify(v, (k, x) => (k === "$comment" ? undefined : x)));
  const tabs = {};
  if (on) for (const t of shownTabs()) if (t.agent) {
    if (tabs[t.id]) fail("packs", `tabs ${t.id}: two packs' tabs of that id both declare agent: give one of them its own id`);
    tabs[t.id] = strip(t.agent);
  }
  // An in-page tab of a sections tab (mold_v0-175) takes its page's: its own greeting and examples, else the page's; its own commands,
  // then the page's, one per name. A record opened from it (its area's tab) gets the same.
  if (on) for (const t of shownTabs()) {
    const parent = sectionParent(t), up = parent ? tabs[parent.id] : null;
    if (!up || parent.pack !== t.pack) continue;
    const own = tabs[t.id] ?? {}, names = new Set((own.commands ?? []).map((c) => c.name));
    const commands = [...(own.commands ?? []), ...(up.commands ?? []).filter((c) => !names.has(c.name))];
    const examples = own.examples ?? up.examples, greeting = own.greeting ?? up.greeting;
    tabs[t.id] = { ...(greeting ? { greeting } : {}), ...(examples ? { examples } : {}), ...(commands.length ? { commands } : {}) };
  }
  if (!on && (declaring.length || packViews.tabs.some((t) => t.agent))) console.warn("gen-packs: agent_defaults and tabs[].agent are declared but features.agent_quick_commands is off (or agent_harness is): the console shows none of them");
  files.set(path.join(OUT, "web", "src", "config", "agent-prompts.generated.ts"), HEADER +
    "import type { AgentPromptsRegistry } from '@/features/agent/composer/quick-commands';\n\n" +
    "/** The workspace agent's greeting, example prompts and quick commands (mold_v0-316): the app's defaults and each tab's own. */\n" +
    `export const agentPrompts: AgentPromptsRegistry = ${json({ defaults: on && declaring[0] ? strip(declaring[0].json.agent_defaults) : null, tabs })};\n`);
}
// The features registry (mold_v0-219, src/features.json): which capabilities are on in this build, for the console's
// pages, sidebar and Settings tabs (web/src/config/features.ts).
files.set(path.join(OUT, "web", "src", "config", "features.generated.ts"), HEADER +
  "/** Each capability flag of src/features.json: on (asked for by the packs, or always, and not turned off by profile.json `features`). */\n" +
  // A quiet_off flag (mold_v0-243) is left out while off: an app that never turns it on builds the file it built before.
  `export const features: Readonly<Record<string, boolean>> = ${json(Object.fromEntries(Object.entries(FEATURE_ON).filter(([id, on]) => on || !FEATURE_REGISTRY.find((f) => f.id === id)?.quiet_off)))};\n`);
files.set(path.join(OUT, "web", "src", "config", "profile.generated.ts"), HEADER +
  "/** The profile (profile.json over the neutral default), for the console's title and descriptions. */\n" +
  // agent_icon (mold_v0-252), the brand's agent icon, is here only when the app has one: the console's default otherwise.
  // avatar_palette (mold_v0-275), the brand's avatar colours, likewise: the theme's --avatar-* shades otherwise.
  `export const profile = ${json((({ limits: _l, billing: _b, email: _e, entitlements: _n, ...p }) => p)(profile))} as const;\n`);

/**
 * The customer guide of a build whose packs bring no guide code (mold_v0-106): each pack's own pages (pack.json guide,
 * checked by src/pack-guide.ts) and the facts web/src/content/customer-guide.ts writes the generated pages from: what
 * the app is, its onboarding steps, the console's tabs, its record areas, the job kinds a workspace may start, its
 * credentials and schedules, and the generated MCP tools by what they reach. Only what a workspace is offered: an area
 * whose list tool, a kind whose start tool the pack withholds (mcp exclude, admin_only) is left out, with its schedules
 * and the credentials only such kinds use. Null with zero packs (the shell's own guide).
 */
function packGuideData() {
  if (!packs.length) return null;
  const facts = packs.map((p) => ({ p, f: defsByPack[p.id]?.facts ?? null, g: defsByPack[p.id]?.guide ?? null }));
  const pages = [], groups = [], seen = new Map();
  for (const { p, g } of facts) {
    for (const grp of g?.groups ?? []) if (!groups.includes(grp)) groups.push(grp);
    for (const pg of g?.pages ?? []) {
      if (seen.has(pg.slug)) { fail(`packs/${p.id}/pack.json`, `guide page ${JSON.stringify(pg.title)}: pack ${seen.get(pg.slug)} has a page at the same address (/app/docs/${pg.slug})`); continue; }
      seen.set(pg.slug, p.id);
      pages.push(pg);
    }
  }
  const areaLabel = (name) => recordAreas.find((a) => a.name === name)?.label ?? name;
  const tools = guideTools.tools;
  const startOf = (pack, kind) => tools.find((t) => t.pack === pack && t.op === "start" && t.kind === kind)?.name ?? null;
  const kinds = facts.flatMap(({ p, f }) => (f?.kinds ?? []).map((k) => ({ pack: p.id, ...k, start: startOf(p.id, k.name) })));
  const offered = kinds.filter((k) => k.start);
  // The developer surface's pages (mold_v0-193, src/developer-docs.ts), group Developers: only when a pack declares it.
  if (developerFacts) for (const pg of developerGuidePages(developerFacts, recordAreas.filter((a) => !listWithheld(a.name)), kinds, developerFacts.api_version ?? LATEST_API_VERSION)) {
    if (seen.has(pg.slug)) { fail(`packs/${developerOwner}/pack.json`, `developer_surface: the guide page ${JSON.stringify(pg.title)} is at the same address as pack ${seen.get(pg.slug)}'s (/app/docs/${pg.slug})`); continue; }
    seen.set(pg.slug, developerOwner);
    pages.push(pg);
  }
  const credentialLabel = (pack, name) => facts.find((x) => x.p.id === pack)?.f?.credentials.find((c) => c.name === name)?.label ?? name;
  const kindLabel = (k) => k.label ?? k.name.replace(/_/g, " ");
  const label = (s) => s.charAt(0).toUpperCase() + s.slice(1);
  const chartTitle = (name) => packViews.charts.find((c) => c.name === name)?.title ?? name;
  const optionOf = (o) => (typeof o === "string" ? { value: o, label: o } : { value: o.value, label: o.label ?? o.value });
  return {
    titles: GUIDE_TITLES,
    generated: !facts.some(({ g }) => g && g.generated === false),
    // The packs' own groups of the MCP tools page (mold_v0-139, guide.tool_groups), in pack order (a tool in two packs'
    // groups stays in the first), and the first pack's line before the slash commands (guide.prompts_intro); each left
    // out when no pack says one, so a build without them writes what it wrote before.
    ...(facts.some(({ g }) => g?.tool_groups?.length) ? { tool_groups: facts.flatMap(({ g }) => g?.tool_groups ?? []) } : {}),
    ...(facts.some(({ g }) => g?.prompts_intro) ? { prompts_intro: facts.map(({ g }) => g?.prompts_intro ?? null).find((x) => x) } : {}),
    groups,
    pages,
    packs: facts.map(({ p, f }) => ({ id: p.id, name: f?.name ?? p.manifest.name, description: f?.description ?? null })),
    onboarding: facts.flatMap(({ f }) => (f?.onboarding ?? []).map((st) => ({ label: st.label, help: st.help, prompt: st.prompt }))),
    get_started: tools.filter((t) => t.op === "get_started").map((t) => t.name),
    tabs: shownTabs().map((t) => ({ group: t.group ?? "", label: t.label, kind: t.kind, description: t.description ?? null,
      // A list tab draws no charts (mold_v0-208: its four cards, the search row, the table): only an overview's are said.
      ...(t.kind === "area" ? { area: t.area } : {}), charts: (t.kind === "overview" ? t.charts ?? [] : []).map(chartTitle), ...(t.include?.length ? { include: t.include } : {}),
      // A sections tab's in-page tabs, by their labels (mold_v0-175).
      ...(t.kind === "sections" ? { sections: (t.sections ?? []).map((id) => shownTabs().find((x) => x.pack === t.pack && x.id === id)?.label).filter(Boolean) } : {}) })),
    areas: recordAreas.filter((a) => !listWithheld(a.name)).map((a) => {
      const opts = (fl) => (fl?.options ?? []).map(optionOf);
      const lc = a.lifecycle, lcField = lc ? a.fields.find((fl) => fl.name === lc.field) : null;
      const state = (v) => opts(lcField).find((o) => o.value === v)?.label ?? v;
      return {
        name: a.name, label: a.label, description: a.description ?? null, scope: a.scope, role: a.role, sealed: a.sealed === true || a.role === "asset",
        fields: a.fields.map((fl) => ({ label: fl.label, type: fl.type, help: fl.help ?? null, required: fl.required === true,
          options: opts(fl).map((o) => o.label), to: fl.to ? areaLabel(fl.to) : linksOf(a).some((l) => l.field === fl.name) ? areaLabel(linksOf(a).find((l) => l.field === fl.name).area) : null, multiple: fl.multiple === true })),
        lifecycle: lc ? { field: lcField?.label ?? lc.field, initial: state(lc.initial), states: opts(lcField).map((o) => o.label),
          moves: lc.transitions.map((tr) => ({ label: tr.label ?? null, from: tr.from === "*" ? "*" : tr.from.map(state), to: state(tr.to) })) } : null,
        due: a.due ? { field: a.fields.find((fl) => fl.name === a.due.field)?.label ?? a.due.field, within_days: a.due.within_days ?? 7 } : null,
        tools: tools.filter((t) => t.area === a.name).map((t) => t.name),
      };
    }),
    kinds: offered.map((k) => ({ label: label(kindLabel(k)), description: k.description, credentials: k.credentials.map((c) => credentialLabel(k.pack, c)),
      report: k.report, start: k.start, approval: k.approval ? label(kindLabel(kinds.find((x) => x.pack === k.pack && x.name === k.approval) ?? { name: k.approval })) : null })),
    credentials: facts.flatMap(({ p, f }) => (f?.credentials ?? []).filter((c) => {
      const users = kinds.filter((k) => k.pack === p.id && k.credentials.includes(c.name));
      return !users.length || users.some((k) => k.start);
    }).map((c) => ({ label: c.label, help: c.help, bound_to: c.bound_to, area: c.area ? areaLabel(c.area) : null }))),
    schedules: facts.flatMap(({ p, f }) => (f?.schedules ?? []).flatMap((x) => {
      const k = offered.find((y) => y.pack === p.id && y.name === x.job_kind);
      return k ? [{ label: x.label ?? label(kindLabel(k)), kind: label(kindLabel(k)), cron: x.cron, area: x.area ? areaLabel(x.area) : null, enabled: x.enabled }] : [];
    })),
    tools: tools.map((t) => ({ name: t.name, op: t.op, area: t.area ? areaLabel(t.area) : null })),
    record_tools: guideTools.records,
  };
}

/** The declared tabs a workspace is shown: not one over an area or runs whose list tool the pack withholds (mold_v0-067). */
function shownTabs() {
  const shown = shownTabsAlone();
  // A sections tab (mold_v0-175) is shown while one of its in-page tabs is.
  return shown.filter((t) => t.kind !== "sections" || (t.sections ?? []).some((id) => shown.some((x) => x.pack === t.pack && x.id === id)));
}
function shownTabsAlone() {
  return packViews.tabs.filter((t) => !(t.kind === "area" && (t.areas ?? [{ area: t.area }]).some((a) => listWithheld(a.area))) && !(t.kind === "runs" && runsWithheld(t.pack))
    // nor one that opens a shell page the build hides (mold_v0-130)
    && !(TAB_KIND_PAGE[t.kind] && HIDDEN.includes(TAB_KIND_PAGE[t.kind]))
    // nor the workspace agent's entry while the agent is off (features.agent_harness): it simply leaves the sidebar
    && !(t.kind === "agent" && !FEATURE_ON.agent_harness)
    // nor Active runs while nested runs are off (mold_v0-292)
    && !(t.kind === "agent_runs" && !(FEATURE_ON.nested_runs && FEATURE_ON.agent_harness)));
}

/**
 * The packs' metrics, charts and tabs for the console (mold_v0-063, 058): what each chart shows, and the declared tabs
 * as the /app sidebar (exactly those, in order, grouped) with each tab's page. With no tabs the sidebar is the shell's.
 */
function viewsModule() {
  // A tab over an area whose list tool, or over runs whose list tool, the pack withholds is not shown (mold_v0-067).
  const shown = shownTabs();
  const tabs = shown.map((t) => ({
    pack: t.pack, id: t.id, kind: t.kind, label: t.label, description: t.description ?? null, icon: t.icon ?? DEFAULT_ICONS[t.kind],
    url: t.kind === "files" ? `/app/files?store=${t.pack}` : t.inside === "settings" ? `/app/settings?tab=${t.id}` : sectionParent(t) ? tabUrl(t) : SHELL_PAGES[t.kind] ?? (t.kind === "page" ? appPageUrl(t.page) : tabUrl(t)), roles: t.roles,
    ...(t.kind === "area" ? { area: t.area, views: t.views ?? ["table", "detail"], board_by: t.board_by ?? (t.areas ? null : recordAreas.find((a) => a.name === t.area)?.lifecycle?.field ?? null), timeline_by: t.timeline_by ?? "updated",
      columns: t.columns, ...(t.areas ? { areas: t.areas.map((a) => ({ area: a.area, rows: a.rows, source: a.source ?? null })) } : {}),
      // mold_v0-336: a column of a field per source area; what the tab's rows are called (its footer's count).
      ...(t.source_columns?.length ? { source_columns: t.source_columns } : {}), ...(t.plural ? { plural: t.plural } : {}),
      // mold_v0-344: a catalog tab whose services a workspace connects in place: what its panels' Connect form needs (never
      // its condition: the server says which rows may be connected).
      ...(t.connect ? { connect: { area: t.connect.area, via: t.connect.via, ...(t.connect.fields ? { fields: t.connect.fields } : {}), ...(t.connect.more ? { more: t.connect.more } : {}),
        ...(t.connect.flag ? { flag: t.connect.flag } : {}), ...(t.connect.others ? { others: true } : {}),
        ...(t.connect.services ? { services: Object.fromEntries(Object.entries(t.connect.services).map(([k, v]) => [k, Object.fromEntries(Object.entries(v).filter(([x]) => x !== "$comment" && x !== "receiver")
          .concat(receiverForConsole(v.receiver) ? [["receiver", receiverForConsole(v.receiver)]] : []))])) } : {}) } } : {}),
      // mold_v0-256 (flag record_pages): a column computed from related records: its id, heading, area and what it shows.
      ...(FEATURE_ON.record_pages && t.related_columns?.length ? { related_columns: t.related_columns.map((c) => {
        const r = recordAreas.find((a) => a.name === c.related.area), fn = c.show.startsWith("latest:") ? c.show.slice(7) : null;
        const fl = fn ? r?.fields.find((f) => f.name === fn)?.label ?? fn : null;
        // mold_v0-333: a column's own id (when two read the same area and show); "latest" is the record itself (a pointer).
        return { id: c.id ? `rel_${c.id}` : `rel_${c.related.area}_${c.show.replace(":", "_")}`, at: c.at, area: c.related.area, show: c.show,
          label: c.label ?? (fl ? `Latest ${fl.charAt(0).toLowerCase()}${fl.slice(1)}` : c.show === "latest" ? `Latest ${(r?.label ?? c.related.area).toLowerCase()}` : r?.label ?? c.related.area) };
      }) } : {}) } : {}),
    // mold_v0-208: a list tab is its four cards, the search row and the table: an area tab's charts are not drawn.
    charts: t.kind === "area" ? [] : t.charts ?? [],
    ...(t.include?.length ? { include: t.include } : {}),
    ...(t.rail?.length ? { rail: t.rail } : {}),
    ...(t.charts_title ? { charts_title: t.charts_title } : {}),
    // A home tab's headline row (mold_v0-203): its declared cards' metrics, so the page draws the row and leaves those
    // numbers out of its number charts below; the cards' own numbers come from the server, as a list tab's.
    ...(t.kind === "overview" && (t.include ?? []).includes("setup") && t.sparklines?.length ? { headline: t.sparklines } : {}),
    // mold_v0-309: a runs or reports tab's job kinds (its filter); an area tab's rows read narrowed by the server.
    ...(t.filter && (t.kind === "runs" || t.kind === "reports") ? { run_kinds: typeof t.filter.kind === "string" ? [t.filter.kind] : t.filter.kind.in } : t.filter ? { filtered: true } : {}),
    ...(t.kind === "sections" ? { sections: (t.sections ?? []).filter((id) => shown.some((x) => x.pack === t.pack && x.id === id)) } : {}),
    ...(t.empty ? { empty: t.empty } : {}),
    // The tab's primary action (mold_v0-208): what its button says and opens (the server says who may use it).
    // mold_v0-213: every list tab's, resolved (the pack's own or the shell's default from what the tab shows), labelled.
    ...(t.action ? { action: { kind: t.action.kind, label: t.action.label ?? null, ...(t.action.job_kind ? { job_kind: t.action.job_kind } : {}), ...(t.action.area ? { area: t.action.area } : {}), ...(t.action.href ? { href: t.action.href } : {}),
      // mold_v0-261: a start_agent action's profile and first message (the Start a session dialog opens with them).
      ...(t.action.profile ? { profile: t.action.profile } : {}), ...(t.action.first_message ? { first_message: t.action.first_message } : {}) } } : {}),
  }));
  // mold_v0-261: the action's type names start_agent only in a build that declares one, so every other build's file is as it was.
  const agentAction = tabs.some((t) => t.action?.kind === "start_agent");
  const groups = [];
  // A declared sidebar (mold_v0-133): exactly its groups and entries, in order.
  if (profileSidebar) for (const g of profileSidebar) groups.push({ label: g.label, items: g.items.map((x) => {
    if (x.shell) return { title: SHELL_SIDEBAR[x.shell].label, url: SHELL_PAGES[x.shell], icon: SHELL_SIDEBAR[x.shell].icon, items: [], roles: ["viewer", "member", "billing", "owner"] };
    const t = tabs.find((y) => y.pack === x.tab.pack && y.id === x.tab.id);
    return { title: t.label, url: t.url, icon: t.icon, items: [], roles: t.roles };
  }) });
  // A page is in the sidebar once (mold_v0-133): packs written apart may each open the same shell page (Activity,
  // Billing); the first tab that opens it keeps its entry, a later one is left out of the sidebar.
  // An in-page tab of a sections tab (mold_v0-175) is that page's, not the sidebar's; a tab inside Settings
  // (mold_v0-280) is Settings' (its entry, web/src/config/nav-config.ts withSettings).
  else for (const t of tabs.filter((x, i) => tabs.findIndex((y) => y.url === x.url) === i && !sectionParent(x) && !x.url.startsWith("/app/settings?tab=") && !isEndTab(x))) {
    const label = packViews.tabs.find((x) => x.pack === t.pack && x.id === t.id).group ?? "";
    // A group is one sidebar section: tabs of several packs naming it join it, in order of first appearance.
    let g = groups.find((x) => x.label === label);
    if (!g) { g = { label, items: [] }; groups.push(g); }
    g.items.push({ title: t.label, url: t.url, icon: t.icon, items: [], roles: t.roles });
  }
  // mold_v0-340: console.sidebar_end's tabs: one group after every other, in its order, under no heading or (mold_v0-341)
  // console.sidebar_end_label's (Settings joins it there: web/src/config/nav-config.ts withSettings).
  if (!profileSidebar) {
    const end = SIDEBAR_END.map((x) => (x.tab ? tabs.find((t) => t.pack === x.tab.pack && t.id === x.tab.id) : null)).filter(Boolean);
    if (end.length) groups.push({ label: SIDEBAR_END_LABEL, items: end.map((t) => ({ title: t.label, url: t.url, icon: t.icon, items: [], roles: t.roles })) });
  }
  return "\n/** A metric a pack declares (mold_v0-063): the console asks /api/metrics for its numbers. */\n" +
    "export interface PackMetricSpec {\n  pack: string;\n  name: string;\n  label: string;\n  unit: 'count' | 'number' | 'usd' | 'percent' | 'percent_100' | 'days' | 'hours' | 'ms';\n  roles: string[];\n}\n" +
    `export const packMetrics: PackMetricSpec[] = ${json(packViews.metrics)};\n\n` +
    "/** A chart of a pack's metrics (mold_v0-063), drawn by web/src/features/tabs/charts.tsx. */\n" +
    "export interface PackChartSpec {\n  pack: string;\n  name: string;\n  title: string;\n  description: string | null;\n  type: 'bar' | 'stacked_bar' | 'line' | 'area' | 'number' | 'table';\n  metrics: string[];\n  palette: 'categorical' | 'ordinal';\n}\n" +
    `export const packCharts: PackChartSpec[] = ${json(packViews.charts)};\n\n` +
    "/** A console tab a pack declares (mold_v0-058): its sidebar entry and its page (web/src/features/tabs/tab-page.tsx). */\n" +
    "export interface PackTabSpec {\n  pack: string;\n  id: string;\n  kind: 'overview' | 'area' | 'runs' | 'reports' | 'credentials' | 'usage' | 'schedules' | 'notices' | 'setup' | 'billing' | 'profile' | 'team' | 'keys' | 'page' | 'files' | 'sections' | 'agent' | 'agent_runs';\n" +
    "  label: string;\n  description: string | null;\n  icon: string;\n  url: string;\n  roles: string[];\n  area?: string;\n  views?: ('table' | 'board' | 'timeline' | 'detail')[];\n" +
    "  /** An area tab's table columns: fields of its areas (a merged tab: also source). */\n  columns?: string[];\n" +
    (FEATURE_ON.record_pages ? "  /** Columns computed from related records (mold_v0-256): each one's place among the columns, heading, area and what it shows. */\n  related_columns?: { id: string; at: number; area: string; show: string; label: string }[];\n" : "") +
    "  /** mold_v0-336: a merged tab's columns of a field per source area (each id is among `columns`): its heading and, per area, the field it shows. */\n" +
    "  source_columns?: { id: string; label: string; by_source: Record<string, string> }[];\n" +
    "  /** mold_v0-336: what the tab's rows are called, plural (its footer's count). */\n  plural?: string;\n" +
    "  /** mold_v0-344: a catalog tab whose services a workspace connects in place (src/pack-api.ts TabConnectSchema): the connections' area, its reference to the\n" +
    "   *  service, the form's order, the flag builds read, each service's fixed and default values, its Get a key link and its hints. */\n" +
    "  connect?: { area: string; via: string; fields?: string[]; more?: string[]; flag?: string; others?: boolean;\n" +
    "    services?: Record<string, { set?: Record<string, string | number | boolean>; defaults?: Record<string, string | number | boolean>; get_key?: { href: string; label?: string; scopes?: string }; hints?: Record<string, string>;\n" +
    "      /** mold_v0-347: the developer surface's receiver this service's panel sets up once connected (its label, the provider's how, what it feeds). */\n" +
    "      receiver?: { name: string; label: string; how?: string; feeds?: string; drain: boolean } }> };\n" +
    "  /** A merged tab's areas (mold_v0-135), its own first: rows by key from each, fields from the first with a value. */\n" +
    "  areas?: { area: string; rows: 'all' | 'matched'; source: string | null }[];\n" +
    "  board_by?: string | null;\n  timeline_by?: string;\n  charts: string[];\n" +
    "  /** The shell's sections an overview shows above its charts, in order (mold_v0-134): the Setup page's checklist, the notices. */\n" +
    "  include?: ('setup' | 'notices')[];\n" +
    "  /** A home tab's right-column cards below the connection card, in order (mold_v0-172): journeys, notices, chart:<name>. */\n" +
    "  rail?: string[];\n" +
    "  /** A home tab's heading above its charts (mold_v0-175). */\n" +
    "  charts_title?: string;\n" +
    "  /** A home tab's headline row above its columns (mold_v0-203): the metrics of its cards, in order (1 to 4). */\n" +
    "  headline?: string[];\n" +
    "  /** An area tab whose rows its declared filter narrows (mold_v0-175): read from /api/records/tabs/<pack>/<tab>. */\n" +
    "  filtered?: boolean;\n" +
    "  /** A runs or reports tab's job kinds (mold_v0-309: its filter): only their runs are listed. */\n  run_kinds?: string[];\n" +
    "  /** A sections tab's in-page tabs (mold_v0-175): the ids of the pack's tabs it shows, in order. */\n" +
    "  sections?: string[];\n" +
    "  /** What the tab shows while it has nothing to show (mold_v0-107; src/metric-spec.ts tabEmpty): area, runs and reports tabs. */\n" +
    "  empty?: { title: string; text: string; cta: { label: string; href: string } | null };\n" +
    "  /** The tab's primary action (mold_v0-208; web/src/features/tabs/tab-action.tsx, the search row's last control): a run, a schedule, a record or a link;\n   *  every list tab's by default (mold_v0-213: the shell's, from what the tab shows), unless the pack says none. */\n" +
    `  action?: { kind: 'start_run' | 'new_schedule' | 'create_record' | 'link'${agentAction ? " | 'start_agent'" : ""}; label: string | null; job_kind?: string; area?: string; href?: string${agentAction ? "; profile?: string; first_message?: string" : ""} };\n}\n` +
    `export const packTabs: PackTabSpec[] = ${json(tabs)};\n\n` +
    "/** The /app sidebar when packs declare tabs, or the profile the sidebar (mold_v0-133): exactly those, in order (empty: the shell's own sidebar). */\n" +
    `export const tabPortalNav: NavGroup[] = ${json(groups)};\n`;
}

/**
 * The resolved sidebars (mold_v0-279): /app and /admin exactly as the console builds them (web/src/config/nav-config.ts:
 * the shell's entries, a host pack's, the packs' tabs or pages, the Records and Workspace groups, Settings joined below
 * Overview), from the files above before anything is written: the console's own navigation code bundled with esbuild,
 * each generated file it imports read from this run instead of the disk. null: a build copy without the console's code.
 * Each /app entry carries its in-page tabs (a sections tab's, mold_v0-175).
 */
async function resolvedSidebars() {
  const navFile = path.join(ROOT, "web", "src", "config", "nav-config.ts");
  if (!existsSync(navFile)) return null;
  let esbuild;
  try { esbuild = createRequire(path.join(ROOT, "package.json"))("esbuild"); }
  catch { return { error: "resolving the sidebars needs esbuild (a dependency of tsx): run npm ci" }; }
  const WEB = path.join(ROOT, "web");
  const generated = { name: "generated-in-memory", setup(b) {
    b.onLoad({ filter: /\.generated\.ts$/ }, (a) => {
      const key = path.join(OUT, path.relative(ROOT, a.path));
      return files.has(key) && !Buffer.isBuffer(files.get(key)) ? { contents: files.get(key), loader: "ts", resolveDir: path.dirname(a.path) } : undefined;
    });
  } };
  // mold_v0-280: Settings' own tabs too (its page, or past 5 tabs each group's page), printed as its in-page tabs (a strip: 2 or more).
  const entry = "import { portalNav, adminNav } from '@/config/nav-config';\nimport { packTabs } from '@/config/pack-nav.generated';\nimport { pageTabs, settingsGroups, SETTINGS_URL } from '@/config/settings';\n" +
    "export default { app: portalNav, admin: adminNav, tabs: packTabs.map((t) => ({ pack: t.pack, id: t.id, kind: t.kind, label: t.label, url: t.url, sections: t.sections ?? null })),\n" +
    "  settings: [[SETTINGS_URL, pageTabs(null)], ...settingsGroups().map((g) => [g.url, g.tabs])].map(([u, ts]) => [u, ts.length > 1 ? ts.map((t) => t.label) : []]) };\n";
  const dir = mkdtempSync(path.join(tmpdir(), "gen-packs-sidebar-"));
  try {
    const r = await esbuild.build({ stdin: { contents: entry, resolveDir: WEB, sourcefile: "sidebar-probe.ts", loader: "ts" }, bundle: true, write: false, platform: "node", format: "esm",
      absWorkingDir: WEB, tsconfig: path.join(WEB, "tsconfig.json"), logLevel: "silent", plugins: [generated], packages: "external" });
    const file = path.join(dir, "sidebar.mjs");
    writeFileSync(file, r.outputFiles[0].text);
    const m = (await import(pathToFileURL(file).href)).default;
    const inPage = (url) => {
      const own = (m.settings ?? []).find(([u]) => u === url);
      if (own) return own[1];
      const t = m.tabs.find((x) => x.kind === "sections" && x.url === url);
      return t ? (t.sections ?? []).map((id) => m.tabs.find((x) => x.pack === t.pack && x.id === id)?.label).filter(Boolean) : [];
    };
    // mold_v0-281: a staff Records entry of in-page tabs carries its own.
    const shape = (groups) => groups.map((g) => ({ label: g.label ?? "", items: g.items.map((i) => ({ title: i.title, url: i.url,
      ...(i.items?.length ? { items: i.items.map((x) => ({ title: x.title, url: x.url, tabs: inPage(x.url) })) } : {}), tabs: i.inPageTabs?.length ? i.inPageTabs.map((t) => t.label) : inPage(i.url) })) }));
    return { app: shape(m.app), admin: shape(m.admin) };
  } catch (e) {
    const first = e?.errors?.[0];
    return { error: `the console's sidebar code does not resolve: ${first ? `${first.location?.file ?? ""}: ${first.text}` : String(e?.message ?? e).slice(0, 300)}` };
  } finally { rmSync(dir, { recursive: true, force: true }); }
}
/** The sidebar tree in plain text (headings, entries, their sub-entries and in-page tabs), for `--sidebar` and the factory. */
function sidebarTree(name, groups) {
  const out = [`${name} sidebar:`];
  for (const g of groups) {
    out.push(`  ${g.label ? g.label : "(no heading)"}`);
    for (const i of g.items) {
      out.push(`    ${i.title}  ${i.url}`);
      for (const x of i.items ?? []) {
        out.push(`      › ${x.title}  ${x.url}`);
        if (x.tabs?.length) out.push(`        in-page tabs: ${x.tabs.join(", ")}`);
      }
      if (i.tabs.length) out.push(`      in-page tabs: ${i.tabs.join(", ")}`);
    }
  }
  return out.join("\n");
}
const SIDEBAR_MODE = argv.includes("--sidebar");
const sidebars = await resolvedSidebars();
if (SIDEBAR_MODE && !sidebars) fail("console sidebar", "this copy has no console (web/src/config/nav-config.ts): no sidebar to print");
if (sidebars?.error) { if (SIDEBAR_MODE) fail("console sidebar", sidebars.error); else console.log(`gen-packs: warning: the sidebars were not checked: ${sidebars.error}`); }
/** Where an entry of a resolved sidebar comes from, for a refusal or a warning: the pack tab, page or declared sidebar that puts it there. */
function entrySource(area, url) {
  if (area === "app" && profileSidebar) return `${rel(PROFILE_FILE)} console.sidebar`;
  const tab = area === "app" ? shownTabs().find((t) => !sectionParent(t) && (t.kind === "files" ? `/app/files?store=${t.pack}` : SHELL_PAGES[t.kind] ?? (t.kind === "page" ? appPageUrl(t.page) : tabUrl(t))) === url) : null;
  if (tab) return `packs/${tab.pack}/pack.json tab ${tab.id}${tab.group ? ` (group ${JSON.stringify(tab.group)})` : ""}`;
  const page = allPages.find((pg) => pg.area === area && packPageUrl(pg) === url);
  if (page) return `packs/${page.pack}/pack.json page ${page.id} (nav_group ${JSON.stringify(page.nav_group)})`;
  return `the console's own /${area} sidebar (web/src/config/nav-config.ts)`;
}
if (sidebars && !sidebars.error) {
  // Refused: a heading that is also the name of one of its entries ("Overview" over Overview): the heading says nothing
  // the entry does not, and the console then hides it (web/src/components/layout/app-sidebar.tsx) or shows it twice.
  for (const [area, groups] of [["app", sidebars.app], ["admin", sidebars.admin]])
    for (const g of groups) {
      const same = g.label.trim() ? g.items.find((i) => i.title.trim().toLowerCase() === g.label.trim().toLowerCase()) : null;
      if (same) fail(`console sidebar /${area}`, `the heading ${JSON.stringify(g.label)} is also the name of its entry ${same.title} (${same.url}, from ${entrySource(area, same.url)}): rename the heading, or the entry, or put the entry in another group`);
    }
  // Warned: a group of more than 7 entries (hard to scan: split it, or move related pages into a sections tab).
  const MAX_ENTRIES = 7;
  const long = [["app", sidebars.app], ["admin", sidebars.admin]].flatMap(([area, groups]) => groups.filter((g) => g.items.length > MAX_ENTRIES)
    .map((g) => `/${area} ${g.label ? JSON.stringify(g.label) : "(no heading)"}: ${g.items.length} entries (${g.items.map((i) => i.title).join(", ")})`));
  if (long.length) console.log(`gen-packs: warning: ${long.length} sidebar group(s) with more than ${MAX_ENTRIES} entries (split the group, or put related pages in a sections tab):\n  ${long.join("\n  ")}`);
  // Warned: a child area's list tab beside its parent's in the sidebar. An area whose records each belong to a record of
  // another area (a required reference to it) is that area's part: its tab belongs inside a sections tab with the
  // parent's tab (mold_v0-175), not as a sidebar entry of its own next to it.
  const entryUrls = new Set(sidebars.app.flatMap((g) => g.items.map((i) => i.url)));
  const shown = shownTabs();
  const children = [];
  for (const t of shown.filter((x) => x.kind === "area" && !sectionParent(x) && entryUrls.has(tabUrl(x)))) {
    const a = recordAreas.find((x) => x.name === t.area);
    if (!a) continue;
    const parents = linksOf(a).filter((l) => l.area !== a.name && a.fields.find((f) => f.name === l.field)?.required === true);
    for (const l of parents) {
      const parentTab = shown.find((x) => x.kind === "area" && x.area === l.area && (sectionParent(x) ? entryUrls.has(tabUrl(sectionParent(x))) : entryUrls.has(tabUrl(x))));
      if (!parentTab) continue;
      const where = sectionParent(parentTab) ?? parentTab;
      children.push(`${t.pack}/${t.id} (${t.label}): each ${a.name} record belongs to one of ${l.area} (its required field ${l.field}), yet it is a sidebar entry of its own beside ${where.pack}/${where.id} (${where.label}): ` +
        (sectionParent(parentTab) ? `add ${t.id} to sections tab ${where.id}'s sections` : `put ${parentTab.id} and ${t.id} in one sections tab`));
      break;
    }
  }
  if (children.length) console.log(`gen-packs: warning: ${children.length} child area tab(s) beside their parent's in the sidebar (each belongs inside a sections tab with the parent):\n  ${children.join("\n  ")}`);
  // Warned (mold_v0-329): an in-page tab named like the sidebar entry it sits in ("Audits" inside Audits): the tab strip
  // repeats the sidebar right above it. Name it by what it lists ("History", "All", "Published").
  const echoes = shown.filter((t) => sectionParent(t) && String(t.label ?? "").trim().toLowerCase() === String(sectionParent(t).label ?? "").trim().toLowerCase())
    .map((t) => `${t.pack}/${t.id} (${JSON.stringify(t.label)}) inside ${sectionParent(t).pack}/${sectionParent(t).id}`);
  if (echoes.length) console.log(`gen-packs: warning: ${echoes.length} in-page tab(s) named like the sidebar entry they sit in (name each by what it lists):\n  ${echoes.join("\n  ")}`);
}
refuse();
// --sidebar (mold_v0-279): the resolved sidebars only, as plain text, for the operator's agreed plan; nothing is written.
if (SIDEBAR_MODE) {
  console.log(`${sidebarTree("/app", sidebars.app)}\n${sidebarTree("/admin", sidebars.admin)}`);
  process.exit(0);
}

// The landing page's logos (above): written beside the text files, byte for byte; any other file there is stale.
for (const [name, buf] of logoFiles) files.set(path.join(LOGO_DIR, name), buf);
let stale = 0;
for (const name of existsSync(LOGO_DIR) ? readdirSync(LOGO_DIR) : []) {
  if (logoFiles.has(name)) continue;
  if (CHECK) { stale++; console.error(`stale: ${posix(path.relative(OUT, path.join(LOGO_DIR, name)))} (no logo names it)`); continue; }
  rmSync(path.join(LOGO_DIR, name), { recursive: true, force: true });
  console.log(`removed ${posix(path.relative(OUT, path.join(LOGO_DIR, name)))}`);
}
for (const [file, text] of files) {
  const now = existsSync(file) ? (Buffer.isBuffer(text) ? readFileSync(file) : readFileSync(file, "utf8")) : null;
  if (Buffer.isBuffer(text) ? now !== null && text.equals(now) : now === text) continue;
  if (CHECK) { stale++; console.error(`stale: ${posix(path.relative(OUT, file))}`); continue; }
  mkdirSync(path.dirname(file), { recursive: true });
  writeFileSync(file, text);
  console.log(`wrote ${posix(path.relative(OUT, file))}`);
}
if (CHECK && stale) { console.error(`gen-packs: ${stale} generated file(s) differ from the packs and profile: run npm run gen:packs`); process.exit(1); }
console.log(`gen-packs: ${packs.length} pack(s)${packs.length ? ` (${packs.map((p) => p.id).join(", ")})` : ""}, ${allPages.length} page(s), ${recordAreas.length} record area(s), ${credentialFields.length} credential(s), ${onboardingSteps.length} onboarding step(s), ` +
  `${packs.filter((p) => p.manifest.migrations).length} with migrations${packViews.metrics.length + packViews.charts.length + packViews.tabs.length ? `, ${packViews.metrics.length} metric(s), ${packViews.charts.length} chart(s), ${packViews.tabs.length} tab(s)` : ""}; profile "${profile.name}"${CHECK ? "; generated files are current" : ""}`);
// Every list tab without a primary action (mold_v0-213), and why: the pack's own action: false and its reason, or what
// kept the shell's default away. A warning, not a refusal: each is a page a person reaches with nothing to press.
{
  const without = shownTabs().filter((t) => t.no_action);
  if (without.length) console.log(`gen-packs: warning: ${without.length} list tab(s) without a primary action:\n  ${without.map((t) =>
    `${t.pack}/${t.id} (${t.label}): ${t.no_action.declared ? "action: false: " : ""}${t.no_action.reason}`).join("\n  ")}`);
  // A Settings tab of a record area (mold_v0-237) with none that its area does not say (action: false, action_reason).
  const settingsWithout = SETTINGS_TABS.filter((t) => t.kind === "area" && packViews.areaActions?.[t.area]?.no_action && !packViews.areaActions[t.area].no_action.declared);
  if (settingsWithout.length) console.log(`gen-packs: warning: ${settingsWithout.length} Settings tab(s) without a primary action:\n  ${settingsWithout.map((t) =>
    `${t.pack}/${t.area} (Settings › ${t.label}): ${packViews.areaActions[t.area].no_action.reason}: declare action: false with its action_reason`).join("\n  ")}`);
}
// A pack's link to a customer page that is gone (mold_v0-218: Credentials and Email are Settings' in-page tabs; their
// old pages answer 404, with no redirect): a warning naming the address to link instead.
{
  const GONE = [[/^\/app\/credentials(\/|\?|#|$)/, "/app/settings?tab=credentials"], [/^\/app\/settings\/email(\/|\?|#|$)/, "/app/settings?tab=email"]];
  const dead = packViews.tabs.flatMap((t) => [t.action?.href, t.empty?.cta?.href].filter((h) => typeof h === "string")
    .flatMap((h) => GONE.filter(([re]) => re.test(h)).map(([, to]) => `${t.pack}/${t.id}: ${h} is gone (mold_v0-218): link ${to}`)));
  if (dead.length) console.log(`gen-packs: warning: ${dead.length} link(s) to a page that is gone:\n  ${dead.join("\n  ")}`);
}
