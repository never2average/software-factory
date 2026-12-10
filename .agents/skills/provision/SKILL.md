---
name: provision
description: Check and deploy a stamped application to its target. Use after intake, or when asked whether an app can deploy, or to deploy it.
---
# provision

```
python3 .claude/scripts/provision.py <app_id>                     # check, READ-ONLY: what exists, what a deploy will create, which secrets to set
python3 .claude/scripts/provision.py <app_id> --set-secret NAME   # type one credential at a hidden prompt (human terminal only); creates the three empty projects if absent
python3 .claude/scripts/provision.py <app_id> --generate-secret NAME [--rotate]   # a key the app's profile needs (APP_LEDGER_SIGNING_KEY with audit.sign): made here, written to the target, only its public half printed; ASK FIRST
python3 .claude/scripts/provision.py <app_id> --deploy            # prints the plan, refuses before creating if a secret is missing, else creates + deploys
python3 .claude/scripts/provision.py <app_id> --verify-db         # the database half of --deploy (vercel: creates projects + datastores, bootstraps Neon; vm: a private local Postgres)
python3 .claude/scripts/provision.py <app_id> --verify-rls [--no-repair]   # re-prove isolation on what runs now; writes rls_verified
python3 .claude/scripts/provision.py <app_id> --rollback          # every project back to its previous production deployment (Vercel)
python3 .claude/scripts/provision.py <app_id> --smoke             # the post-deploy chat check alone, against what serves now (Vercel or its own server); then the Google sign-in check
python3 .claude/scripts/provision.py <app_id> --google-signin     # does "Continue with Google" work there: directly, through a hub, or NOT (with the steps); reads only
python3 .claude/scripts/provision.py <app_id> --sign-in-check     # mold_v0: every sign-in's return address (Clerk, Google, the GitHub App, connections, AI clients) at its provider: pass / fail / unknown, the exact address, where to click; reads only
python3 .claude/scripts/provision.py <app_id> --check-ai          # mold_v0: AI readiness: each AI feature on has a model provider that answers now (key, Account ID, a tiny live call) and runs get a sandbox; reads only, safe without asking; exit 0 ready, 3 the operator adds a key / Account ID / credit (needs, click by click), 1 it could not tell
python3 .claude/scripts/provision.py <app_id> --google-hub <other_app>|off [--dry-run]   # let an app whose Google sign-in works do the Google part for this one; state only, deploys nothing
python3 .claude/scripts/provision.py <app_id> --operator <script> --dry-run -- <args>   # one of the mold's operator:* scripts: the exact command, nothing run
python3 .claude/scripts/lib/deploy_gate.py <mold_id>              # did the mold source's CI pass for the pinned commit? read-only
python3 .claude/scripts/provision.py <app_id> --deploy --dry-run  # the plan, the mold CI gate and whether a redeploy needs a sign-in; read-only
python3 .claude/scripts/provision.py <app_id> --fix-addresses [--dry-run]          # read each project's address back from Vercel, record it, rewrite the URL env
python3 .claude/scripts/provision.py <app_id> --rename-projects NEW [--dry-run]    # NEW, NEW-api, NEW-workflow when nobody holds those *.vercel.app names; nothing deleted
python3 .claude/scripts/lib/vercel_addr.py <project> --scope <team>                # a project's production address, verified as ours; read-only
```

## Addresses are read, never made from a name (mold_v1-239)

A `*.vercel.app` name is global across every Vercel account: when `<project>.vercel.app` is someone else's, Vercel
gives our project another one (on 2026-10-12, example-compliance got `example-compliance-neon.vercel.app` because another
account's product held `example-compliance.vercel.app`). So the factory never derives an address from a project
name (`lib/vercel_addr.py`):

- **Before a first deploy**, a new app whose `<project>`, `<project>-api` or `<project>-workflow` name is served by
  anyone else (an anonymous GET; Vercel answers `DEPLOYMENT_NOT_FOUND` for a free name) gets its three projects under
  the first free name: `<name_prefix or customer_id>-<project>`, then `<project>-<first word of the team>`, then
  `<project>-<4 hex>`, recorded in `infrastructure.json` `vercel.project` and `vercel.name_history`. The check prints
  it as `NAMES: ...`. A project with no domain yet gets `<project>.vercel.app` claimed only when it is free.
- **After each deploy** the address is read back: the project's own domains (`GET /v9/projects/<id>/domains`) that
  the new deployment's alias list carries, preferring `<project>.vercel.app`, and confirmed by the alias record
  (`GET /v4/aliases/<host>` names our project id). No such address stops the deploy with nothing sent anywhere.
- **The ownership guard** (`vercel_addr.guard_app`): the health checks, the smoke test, the pre-deploy sign-in probe,
  `mint.py code-request` / `code` and `lanes.py` send nothing to an address Vercel does not file under this app's
  projects. They refuse with `refusing to send anything to <host>: ... Nothing was sent.`
- **An app whose name was taken after the fact**: `--rename-projects NEW` renames the same three projects (ids,
  deployments, env, database, Blob store and their old domains stay; nothing is deleted), attaches
  `NEW*.vercel.app`, then does what `--fix-addresses` does: records the addresses read back and rewrites
  `WEB_ORIGIN`, `NEXT_PUBLIC_EVE_API_URL`, `TASK_WORKFLOW_SERVICE_URL` and `VERCEL_FRONTEND_PROJECT` from them. A
  running deployment keeps the env it was built with, so the next `--deploy` puts them in front of traffic.

For an application on `target: vm_remote` (a server of the customer's own, over SSH) the commands are different; see "A server
of its own" at the end.

Launch the `provisioner` subagent for the check; a human runs `--set-secret` and `--deploy` (the agent runtime
may not handle secret values). Missing secrets are the user's to set; report names, never collect values.

## The sequence, and what each command creates (mold_v1-041)

1. **`provision.py <app>`** (same as `--check`) is **read-only on every target**. On `target: vercel` it runs exactly
   five kinds of read: `GET /v9/projects/<proj>`, `/<proj>-api`, `/<proj>-workflow`; `vercel integration list --all
   --json`; `GET /v1/storage/stores`; and `vercel env ls production --project <proj>` only if `<proj>` exists. It also reads each existing project's domain list
   (`GET /v9/projects/<id>/domains`, plus `GET /v4/aliases/<host>`) and, for a new app, looks anonymously at whether
   `<name>.vercel.app` is served by anyone (mold_v1-239). It prints
   each project as `exists` / `does not exist`, then `a deploy will create:` — every step the deploy performs, in the order it happens, so nothing it writes or rotates is a surprise (mold_v1-056): `build/<app_id>/`, a branded copy of the mold to build from (branded apps only; local files); the projects to create; the Neon action (adopt one of N named unattached resources if one is empty, else provision `<app-id-dashed>` on the free plan, each candidate inspected through a temporary `sf-neon-inspect-*` project created and deleted in the same run); the Blob store `<app-id-dashed>` (create, or connect if the team already has one); the env it mints (`CRON_SECRET`, `OPS_SECRETS_KEY`, `AUTH_JWT_PRIVATE_KEY`, `AUTH_JWT_PUBLIC_KEY`, `TASK_WORKFLOW_SERVICE_TOKEN`); the four build-time flags rewritten on `<project>` and `<project>-api` on every deploy (`MODEL_PROVIDER`, `ENABLE_WEB_SEARCH`, `ENABLE_BROWSER`, `OPS_MULTI_TENANT`); the database step — every org-scoped table held closed to `app_rw` by a temporary restrictive guard from before the schema step until coverage passes, re-applied after the journal and after the drift step so a table either creates is guarded too, with `app_rw`'s default grant on new tables withheld meanwhile (mold_v1-143; each hold and the release take a lock on every org-scoped table with a 10 s lock timeout and up to 4 attempts, so on a busy database one of them can stall the app's queries on a table for up to ~40 s in the worst case), schema (a full `drizzle-kit push --force` only on an empty database), migration journal, then on a live database any schema drift the journal did not cover, planned by a read-only dry run and applied in one transaction with nothing that drops a policy or disables RLS — a plan that would delete data (truncate, DROP TABLE/COLUMN/SCHEMA/MATERIALIZED VIEW) or drop an index other than the mold's own `workflow_definitions_one_default_idx` stops the deploy with the statements named, because that change belongs in a migration, the RLS + `app_rw` bootstrap, which ROTATES the `app_rw` password unless the `DATABASE_URL` already deployed is `app_rw`'s own — the check reads names, not values, so it cannot tell in advance (a rotation means every build made against the older password stops connecting until it is rebuilt), the task-workflow migration, the RLS coverage pass, the isolation proof, and only after that proof `DATABASE_URL` on all three projects; then the three production deployments in order — `<project>-workflow` (env copied from `<project>`, framework PATCHed to `nextjs`, i.e. the project's framework setting is changed by an API call, then `TASK_WORKFLOW_SERVICE_URL` written), `<project>-api` (API env copied, framework PATCHed to `eve`, a prebuilt deployment, then `NEXT_PUBLIC_EVE_API_URL` written) and `<project>` itself (`WEB_ORIGIN` written on web and api, rewritten if the deployment's URL differs), each git-disconnected again if the deploy re-linked it; and last, reads only (the three health endpoints) and the state files it updates. A `shared_with_live` app lists `build/<app_id>/vercel.nocron.json` (the snapshot path when unbranded) — `vercel.json` with its crons stripped — in place of the database, workflow and api steps. Then `secrets present: n/N`, one `--set-secret NAME` line per missing operator secret, `secrets a deploy will mint (not yours to set): <derived names>` (a different, shorter line: the names only), `set during --deploy: <deploy-time names>`, a `--verify-rls` reminder
   while nothing has measured isolation, and the closing line `check only, read-only: nothing was created. Set the secret(s)
   above, then run: ... --deploy` (exit 1) or `... Ready: ... --deploy` (exit 0). It never creates, deletes or writes
   anything remote, never sweeps `sf-neon-inspect-*` projects, and does not write `infrastructure.json`. On
   `target: vm` it only regenerates `infra/vm/apps/<app>/` (local files).
2. **`--set-secret NAME`** for each name listed. On a vercel app whose three projects do not exist, this command
   creates them first — three empty, free projects, no deployment, git-disconnected immediately — and prints
   `creating the Vercel project(s) ... to hold NAME` before doing so. That is the one creation `--set-secret` performs.
3. **`--deploy`** prints the same plan as `about to create:`, then, if any operator secret is missing, exits with
   `refusing to deploy: N secret(s) above are not set, so NOTHING was created` (only the five reads ran). Otherwise it
   creates the projects, database, Blob store and minted env, then runs schema, the app_rw + RLS gate, the three
   deploys and the health checks.
4. **`--verify-db`** on a vercel app is a **writer** (the database half of `--deploy`): it prints `about to create:`
   then creates projects + datastores and bootstraps the database; it does not gate on operator secrets. On vm it is
   local only (`localpg.py down <app>` removes the container).

## Only what passed, and only what answers

- **Mold CI gate** (`lib/deploy_gate.py`), before `--deploy` and `--deploy-remote`: the mold commit the build is made
  from (`state/factory.json` `molds[].source.commit`) must have passed every job of the mold source's `ci.yml` for
  exactly that commit; for mold_v0 (in-tree) every job of this repository's `.github/workflows/mold-v0.yml` for the
  commit being deployed (HEAD). Red, still running, missing or unknown refuses with one sentence naming the check. To deploy
  anyway, the operator gives a reason: `--allow-unverified-mold "<reason>"`; it is kept in `infrastructure.json`
  `deploy_gate.override`. Every verdict is recorded in `deploy_gate`.
- **Rollback on Vercel**: before the three deploys, the deployment serving each project is recorded
  (`vercel.release.before`). After them, the health gate (all three endpoints 200) and the smoke test
  (`lib/smoke.py`: one chat as the operator, in the operator's own workspace, answered within 150 s). If either
  fails, every project is pointed back at its recorded deployment, health is read again, and the deploy ends
  failed, "rolled back" (`vercel.rollback`, status `reverted`). It is safe because the database only changes
  additively before the deploy (the drift dry run refuses data loss) and each old deployment keeps the environment
  it was built with. After a rollback Vercel stops promoting new deployments by itself, so the next deploy promotes
  its own.
- **A sign-in is needed**: a redeploy refuses to start without the operator's session on hand (exit 3, nothing
  deployed). A first deploy ends exit 3 "needs a sign-in", deployed and healthy; once the operator has signed in
  (`mint.py <app> code-request` / `code`), `--smoke` settles it, and `mint.py <app> run` does that by itself.

- **Google sign-in** (`lib/google_signin.py`): Google signs people in only at an address written by hand on the OAuth
  client's page (no API adds one), and one client is reused across an operator's apps, so every new address starts
  unlisted. After every deploy, and in `--smoke` and `--google-signin`, the factory asks Google whether it lists the
  app's address and asks the app what its page shows, and says one of three things, recorded in
  `infrastructure.json` `google_sign_in.check` and shown by `mint.py <app>` and the factory board:
  - **works directly**: Google lists the address;
  - **works through the hub**: the app signs in through another app Google does list (the mold's sign-in hub);
  - **NOT WORKING**, with the two ways to fix it written out for the operator: one command
    (`--google-hub <other_app>`, offered when another app with the same client works), or the click-by-click steps
    in Google Cloud Console. People can still sign in with an emailed code meanwhile.
  A first NOT WORKING is a warning in the result. A **regression** (it worked at the last check and does not now)
  ends the deploy or `--smoke` with exit 1; nothing is rolled back for it. "Could not be checked" is never read
  as broken. `--google-hub` and `mint.py <app> reuse-keys` only write state (`google_sign_in.hub` on the app,
  `google_sign_in.answers_for` on the hub app): each app takes it up at its **own next deploy**
  (`AUTH_GOOGLE_HUB_ORIGIN`, `AUTH_GOOGLE_HUB_ALLOWED_RETURNS`), so the hub, a live app, must be deployed once
  after an app is added to it. Say so, and never deploy a live app without its own yes.

There is no separate provision step: "deploy prints, then creates" with the refusal-before-creation gate is the
whole safety, chosen because the operator is non-technical. `factory.py validate` and `lanes.py <app> --list` are
the other read-only views.

## What it deletes, and when

Only ever Vercel projects named `sf-neon-inspect-<8 hex>` — the exact pattern `^sf-neon-inspect-[0-9a-f]{8}$`
(`SCRATCH_RE` in `provision.py`), which is the only name this file mints. Never the app's projects, never a Neon
resource or Blob store, never the live projects (named in `state/factory.local.json` → `live_projects`). A `--check` deletes nothing: it only names the
inspection in its plan.

- **When:** during a `--deploy` or `--verify-db` of a **vercel** app with `postgres.scope: fresh`, `provider: neon`,
  and no `DATABASE_URL_UNPOOLED` on its project yet (i.e. the database is not provisioned).
- **Per probe:** to see whether a candidate Neon resource is empty it is connected (`development` env only) to a
  throwaway `sf-neon-inspect-*` project the run just created; the table count is read, the resource is
  disconnected, and that project is deleted with `vercel api /v9/projects/<id> -X DELETE
  --dangerously-skip-permissions`. That flag is Vercel's name for "the confirmation was deliberate"; it is the
  one project deletion that works unattended on CLI 59.11.7 (`project rm` has no `--yes`). A newly created
  resource is created into such a project and read the same way.
- **The sweep:** before creating one, every team project matching `SCRATCH_RE` whose `createdAt` is older than
  **30 minutes** (`SCRATCH_STALE_S`) is deleted the same way — a leftover from an interrupted run holds a database
  URL. Younger matches are left alone and named on stdout; a match whose age cannot be read is left alone silently (unknown is not stale).
- **Honesty:** a project counts as deleted only after Vercel answers `Project not found. (404)` for it; any other
  lookup failure prints a NOTE with the dashboard path (`Projects -> <name> -> Settings -> Delete`).

## Other refusals worth knowing

`self_hosted` + `target: vercel` is refused (a Vercel function cannot reach a private docker network). A second
app on a Vercel project another active app uses is refused (one project is one env namespace and one `app_rw`
password). A project reconnected to git is refused before any deploy. `--deploy` on a vm app refuses and points at
`--verify-db`. Every refusal is one sentence with the file or command to fix it.

## Branding

When the app carries `surface.branding`, `--deploy` first builds a branded copy of the mold under `build/<app_id>/`
(`branding.py <app> prepare`) and deploys that: the mold snapshot is never edited. `branding.py <app> show` prints
the resolved brand and palette; `check` verifies a prepared copy. `molds/<mold_id>/branding/rules.json` says which
files carry the product name, tagline, icon and palette, and every rule must match or the deploy is refused.
On mold_v0 a brand may also bring its own share image (the picture a shared link shows; without one the console draws
it from the app's words and brand): `branding.py <app> share-image brands/<name>/share-image.png` (a 1200x630 PNG)
records it with its hash, touching nothing else of the brand, and `prepare` copies it into the build byte for byte.

## The application's own agent package

Every stamped application publishes its own variant of the mold's agent CLI: the package a coding agent installs
to reach this app, with the address, brand, the pack's `agent-kit/` skills and the data-room description baked in.
`infrastructure.json` `agent_cli` names it (`package`, `access`, `token_ref`).

```
python3 .claude/scripts/agent_cli.py <app_id> status     # what state names, what the registry has, who npm thinks we are
python3 .claude/scripts/agent_cli.py <app_id> build      # build/<app_id>.agent-cli/, the mold's safety gate + the factory's file allowlist
python3 .claude/scripts/agent_cli.py <app_id> publish    # only with the operator present; records agent_cli.published
```

Publishing signs in with the token NAMED by `token_ref` if the environment has it, otherwise with the machine's own
`npm login` (which prints a link the operator opens — the friendlier path). The value is never printed, written or
put on a command line. A public package never carries credentials or operator material such as a rulebook.

## The application's own web address

`python3 .claude/scripts/domain.py <app_id> status | attach <domain> | verify | switch` (`--json` for one result).
`attach` adds the domain to the Vercel project through Vercel's project API and records it only when Vercel holds it
there (a refusal records nothing, exit 1), then prints the one DNS record its owner must create; nothing users see
changes. When Vercel first wants proof the team owns the domain (common for a name under an apex another Vercel
account uses), `attach` exits 3, needs_human, naming the TXT record (host `_vercel` at the registrar, and its value):
pass that ask to the operator as written, wait, then run `verify`, which asks Vercel to check again. `verify` and
`status` say whether the domain is on the project and verified; the certificate follows within a minute of it. `switch` runs only
once the domain serves the app: it moves `production_url` and `WEB_ORIGIN` (emailed links, the MCP origin check) and
lists what follows — a redeploy, the Google sign-in origin, and a new version of the app's agent package, which has
the address baked in. A deploy keeps a switched domain as the front door. The `*.vercel.app` address keeps working.
For a single-service mold (mold_v0: the console project and the `-api` project) the domain is the console's: `verify`
reads the mold's health path (`/healthz`) through the console on the domain and wants the API's `{"ok": true}`, and
`switch` (once Vercel files the domain under the console project) writes `OCTILLION_CONSOLE_URL` on the API project
instead of `WEB_ORIGIN` (sign-in codes, invitations, emailed links and Clerk's accepted sign-in origins are built on
it), moves `production_url`, and says a redeploy is needed for the API to read it.
Before it switches anything, `switch` prints every sign-in return address made of the front door that changes, old and
new, and where each is registered (`switch --dry-run` prints only that): give the operator those addresses first.
After the switch it asks each provider about the new addresses (lib/sign_in_check.py, mold_v0-270); one still missing
ends the run as needs_human (exit 3) with the plain ask. The same reading is printed by the check and after every
deploy (exit 3 when one fails; the deploy stands), and `provision.py <app_id> --sign-in-check` gives the steps again.
After every deploy of a mold_v0 app that stands, the deploy also runs **the AI readiness check** (mold_v0-356,
lib/ai_check.py): the app's own `GET /api/cron/ai-readiness` (Vercel: with the api project's `CRON_SECRET`, never
printed; a server: inside the app's container with its worker token). Per model provider in the app's Key vault
(Anthropic, Cloudflare Workers AI, OpenAI, Vertex AI) it says whether a key is there, whether what it needs beside the
key is (Cloudflare's Account ID, Vertex's project and region), and how one tiny live call went: ok, 401 bad key, 429
rate-limited or out of credit, missing Account ID, timeout. Then the runs' sandbox provider (Freestyle, boat.dev, the
server's Docker: key and a reachability read, nothing created), and each AI feature on (Ask AI, the workspace agent,
cloud runs, the acceptance judge): works, or not and why. A failure is printed in a banner and recorded in
`infrastructure.json` `ai_readiness`; it never rolls the deploy back. When only the operator can fix it the deploy ends
as needs_human (exit 3) and `needs` gives the first fix click by click (Admin › Key vault, or the provider's billing
page); never ask for the key in chat. `provision.py <app_id> --check-ai` runs it alone, read-only, any time; mint's `ai`
station and a product's `released` stage wait for it to pass after the last deploy.
After every deploy of a mold_v0 app the deploy also ensures **the platform account** (mold_v0-276): it calls the app's
`POST /api/cron/platform-account` (Vercel: with the api project's `CRON_SECRET`, never printed; a server: inside the
app's container with its worker token), which makes the account the platform's staff use the portal in and makes every
platform admin who has signed in before an owner of it, so the operator can open `/app` right away. It prints one line
(counts only) and records it in `infrastructure.json` `platform_account`; it never fails a deploy. An admin who signs in
later is put in the account by the app itself.

**Keys the app's profile needs (mold_v0-227; `lib/ledger_key.py`, `mold.json` `profile_secrets`).** With
`audit.sign` on in the app's profile (chain and sign, mold_v0-195), the app needs `APP_LEDGER_SIGNING_KEY`, an Ed25519
key the database never sees. Nobody holds it in an account, so it is never typed: the check lists it as required
(`required by this app's profile (audit.sign is on)`), prints `provision.py <app_id> --generate-secret
APP_LEDGER_SIGNING_KEY` while it is missing and exits 1, the keys station asks for that line, and a Vercel deploy
stops (exit 3) before creating anything. Off, nothing mentions it.

- `--generate-secret NAME` makes the key on this machine (Python's `cryptography`, else Node's crypto, as the mold's
  `scripts/ledger-keygen.ts`), writes it to the `-api` project (or, on a server of its own, to its env file on stdin),
  records only the public key in `infrastructure.json` `ledger_keys` and prints the public key and its key id. The key
  is never printed, logged, stored here or put on a command line. It writes a secret, so **ask the operator first**
  (`.claude/settings.json` asks too); `--dry-run` says what it would do. A redeploy applies it.
- An existing key is never overwritten: a second run refuses and names `--rotate`. `--rotate` first writes every earlier
  public key (state's record and the app's `/.well-known/ledger-keys.json`) to `APP_LEDGER_PUBLIC_KEYS`, so checkpoints
  signed before still verify, then the new key; it refuses when the current key's public half cannot be found.
- On `compose_remote` the first deploy makes the key itself when the server lacks it (the env file exists only from
  then), says its public half and records it; it never replaces one the server holds.

**Platform administrators (mold_v0).** The shell lets in only a company account's members and its platform
administrators. `application.json` `platform_admins` (addresses or `*@domain`, asked by intake) is written as a plain
setting at every deploy wherever `molds/mold_v0/mold.json` puts `{platform_admins}`: `APP_PLATFORM_ADMINS` on the
`-api` project (and `OCTILLION_PLATFORM_ADMINS` too, with the same value, when the project already holds that old
spelling: `env_names`, as for `APP_CONSOLE_URL`), or in the server's env file. With none recorded, the check reads the
API project's variable NAMES (never values): if it already holds either spelling,
it is kept and the check says so; if not, the check and the deploy stop with exit 3, needs_human, asking for the
address before anything is created. Nothing ever removes an administrator variable a project holds.

**Clerk is required for every mold_v0 deploy (mold_v0-265; `mold.json` `sign_in_required`, `lib/single_service.py`
`sign_in_missing`).** The built-in sign-in (an emailed code, and Google) is for the lanes, local runs and tests only;
an app on the internet signs people in with Clerk. State still lists Clerk's names as optional (the lanes need none);
what is read is the deploy target itself:

- **Vercel:** the check, `--deploy` and mint.py's keys station stop with exit 3 (needs_human) until `CLERK_SECRET_KEY`
  is on both projects and `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` on the console (`CLERK_PUBLISHABLE_KEY` on the API is
  copied from the console's key at every deploy, so it is never typed). Nothing is created or deployed first, and the
  app is not marked reverted.
- **A server of its own (`compose_remote`):** the check is offline, so it lists `CLERK_SECRET_KEY` and
  `CLERK_PUBLISHABLE_KEY` among the values the deploy asks for at a hidden prompt (the console gets
  the publishable key under its browser name from the compose file). A deploy with nobody at a terminal stops with
  exit 3 before the release or the env file changes.
- The ask is in plain words, in the output and in each `needs` entry: open https://dashboard.clerk.com (create a
  Clerk application for the app if it has none), click **Configure**, then **API keys**, copy the named value, and run
  `python3 .claude/scripts/provision.py <app_id> --set-secret NAME` (on a server: `--deploy-remote`) in a separate
  terminal. Pass it to the operator as written, one key at a time, and wait.
- **Never ask for Clerk's PEM public key (`CLERK_JWT_KEY`; mold_v0-269).** The app verifies session tokens against
  Clerk's JWKS, fetched with the secret key and cached (`codebase/src/clerk.ts`), so a first deploy needs only the
  secret and publishable keys. `CLERK_JWT_KEY` stays an optional override (it skips the JWKS fetch): anyone who wants it
  sets it with `--set-secret CLERK_JWT_KEY`, and the hidden prompt reads a pasted PEM block to its END line and keeps it
  as one line. Nothing asks for it, and nothing stops without it.

**AI clients signing in on `/mcp` with Clerk (mold_v0-116; `lib/clerk_mcp.py`, `mold.json` `mcp_sign_in`).** When
the `-api` project is on Clerk (`CLERK_SECRET_KEY` set, `AUTH_PROVIDER` not `builtin`):

- The deploy copies the console's `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` onto the `-api` project as
  `CLERK_PUBLISHABLE_KEY` before the API deploys, so the API finds Clerk's sign-in server (without it
  `/.well-known/oauth-protected-resource` answers "OAuth is not configured"). The key is public by design and is
  never printed. A `CLERK_FRONTEND_API_URL` the operator set (a Clerk proxy) is kept and wins.
- The check reads Clerk's own `/.well-known/oauth-authorization-server`. With no `registration_endpoint` and no
  `client_id_metadata_document_supported`, no AI client can register itself: the check prints the Clerk dashboard
  steps (Configure, OAuth applications, Settings, turn on Dynamic client registration and Client ID Metadata
  Documents). It stops with exit 3 (needs_human) only when member API keys are off (`profile.member_keys: false`),
  since then nothing else lets a client connect. Otherwise it is a warning, and a deploy says it at the end. If Clerk
  cannot be read, the check says so and goes on.
- With member keys off and no publishable key anywhere, the check and the deploy ask for
  `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` (`--set-secret`) before anything deploys. `factory.py validate` refuses
  `member_keys: false` for a mold whose codebase has no sign-in for `/mcp` (`branding/rules.json`
  `profile.member_keys_off`).

## A server of its own (`target: vm_remote`)

```
python3 .claude/scripts/provision.py <app_id>                              # check: OFFLINE, connects to nothing
python3 .claude/scripts/provision.py <app_id> --set-remote host=<address> domain=<name>   # the operator's two values (not secrets)
python3 .claude/scripts/provision.py <app_id> --remote-key                 # make the key pair named by ssh_key_ref; prints the PUBLIC half only
python3 .claude/scripts/provision.py <app_id> --qualify-remote             # logs in, read-only: /dev/kvm, 8 GB / 4 vCPU, disk, Ubuntu 24.04, no Docker
python3 .claude/scripts/provision.py <app_id> --deploy-remote --dry-run    # every local command, remote command and generated file; runs none
python3 .claude/scripts/provision.py <app_id> --deploy-remote              # a human, at a terminal: it asks for values at a hidden prompt
python3 .claude/scripts/provision.py <app_id> --verify-rls [--no-repair]   # measured on the server, where the database URLs live
python3 .claude/scripts/provision.py --self-test-remote                    # offline tests of all of the above
```

The agent may run the check, `--set-remote`, `--remote-key`, `--qualify-remote` and the dry run. The deploy is the operator's:
it asks for the customer credentials at a hidden prompt and sends them to the server on stdin, so no value reaches the chat,
the repo or a command line. `--deploy`, `--set-secret` and `--verify-db` answer with the vm_remote command to use instead.

The deploy qualifies the host first and refuses in plain words; then packages, firewall (the SSH port, 80, 443; fail2ban; no
Docker rule), Postgres on loopback with TLS, a master env file and one env file per service split from it (all mode 600; the
agent's never holds the sign-in private key), the SOURCE copied and built in place, the same database chain as the Vercel path
run ON the server, three systemd services (the API as a non-root user in group kvm, with the mold's `npm run sandbox:prewarm`
before start), one cron timer per `vercel.json` cron, Caddy, and the same `/api/ops/health` gate. It refuses outright while the mold lacks the three
off-Vercel switches (`SANDBOX_BACKEND`, `STORAGE_DRIVER`, `SERVICE_AUTH`) or the `sandbox:prewarm` script; the check and the
dry run name them. With files on the server's disk (`storage.driver: fs`) the sandbox must reach the app's public address, so
validate, `--qualify-remote` and the deploy refuse a sandbox deny list that holds it. When asking the operator for the server or the DNS record, use `docs/RUNBOOK.md` §9, one step at a time.
Each service runs as its own user (`sfweb`, `sfapp` for the agent API, `sfwork`; the code is `sfbuild`'s), and the health step
tries, as the agent's user, the web app's env file, its process, another service's code and the server's own SSH port: any that
works fails the deploy.
`--workspace-remote` writes the brief's workspace, its people and its companies (and every seed under `seed/orgs/`) into the
server's database, on the server, through the app role; `--dry-run` prints it first. If the server already has a workspace under
another id it refuses rather than make a second one: tell the user which two ids disagree and ask which is right.
After the application's own workspace the same command writes the application's surface from `application.surface`: the default
agent profile, the per-subagent configs, workflow definitions and workflow scripts (what `clone.py configure` writes on Vercel).
State is the source: a default profile or a subagent's instructions edited in the app are replaced by what state says, so read the
`--dry-run` list first when people already use the workspace.
`--prune-sandboxes` lists what the server's nightly sandbox prune would remove and the space (read-only; `--apply` removes it now).

## Builds sized to the machine (mold_v1-232)

Every heavy build step, on the server (`build.sh`: npm ci, the eve build, next build, the task-workflow build) and here
(the Vercel path's eve build), runs through `lib/buildfit.py`. Just before each step it measures free memory, CPUs, load
and any cgroup limit, and sizes the step to them: V8's heap, Next's worker count (`BUILD_CPUS`, `BUILD_MEMORY_MIB`, read
by the mold's `next.config.ts`), and the rolldown and Turbopack thread pools. It keeps headroom for the release that
serves, runs at nice 19 and idle IO in a scope with a CPU weight, and makes the build the kernel's first choice if memory
runs out. If memory is short it waits (at most 10 minutes, saying what is using it). Then, only on a machine with no swap at
all, it adds a temporary swap file for that step, says so, and removes it afterwards. If the kernel kills the step anyway, it
retries once with tight settings. If even that cannot fit, the deploy stops at the build with nothing switched and exits 3:
it names the measured numbers and gives the same request for a bigger server that `--capacity` gives. Ask the operator for
that one thing. If the server was only busy, running the deploy again later may be enough.

## Is the server big enough? (`--capacity`, mold_v1-195)

The operator's decision (2026-10-06): the self-hosted server is scalable by default, and the factory asks for a bigger one when
it is reaching its limits. Every limit follows the server's own size, so a resize needs only a redeploy and no edit: the sandbox
guard reads the server's CPUs and memory every time the agent starts (sandboxes at once, boots at once, memory headroom; the
mold's `npm run sandbox:limits` prints them), and the deploy sizes Postgres from the server (`conf.d/software-factory-size.conf`)
and records what it saw in `vm_remote.health.box`. Run this after a busy day, after a load check, and whenever someone says the
agent was slow; there is no scheduler on the factory machine, so it runs when asked or when you run it:

```
python3 .claude/scripts/provision.py <app_id> --capacity             # the last 24 h; --hours 1..168; --no-task; --dry-run
```

It only reads the server (the guard's own lines, out-of-memory kills, sysstat's load and memory history, each sandbox's guest
kernel log, the disk), leaves out each deploy and each recorded `--sandbox-load`, and judges against `THRESHOLDS` in
`lib/vm_capacity.py`. `ok` and `watch` ask nothing. `needs a bigger box` prints the request for the operator (one DigitalOcean
plan with its monthly price, why in one sentence, the resize clicks) and files one factory task, or refreshes the open one. Send
the request as printed. When they write "resized": `--deploy-remote`, then `--capacity` again, and close the task with that output.
Prices are approximate: `DO_PLANS` in `lib/vm_capacity.py` is the one table, dated `PRICES_CHECKED`, and the operator is told
"about $X a month" and that the Resize page shows the exact price. Re-check it with `python3 .claude/scripts/lib/vm_capacity.py
--check-prices` (it reads DigitalOcean's product data and changes nothing). UNVERIFIED: that DigitalOcean will not resize a
server onto a plan with a smaller disk. The check assumes so, and only asks for plans with at least the current disk.

## The starter library, and what an older version left behind

New workspaces get no starter workflows or recipes unless state says `surface.custom_workflow_builder.library.install: "all"`
(the mold's account-delivery library; `"none"` is the default). A deploy puts that choice into the build (`library.py`, run by
`packs.py apply` and `branding.py prepare`). It never changes a workspace that already exists. For any deployed app, on Vercel or
on its own server:

```
python3 .claude/scripts/provision.py <app_id> --library-cleanup                  # a dry run: per workspace, what would go, what stays and why
python3 .claude/scripts/provision.py <app_id> --library-cleanup --org <id>       # one workspace
python3 .claude/scripts/provision.py <app_id> --library-cleanup --apply          # remove exactly the rows listed as removable
```

Always show the operator the dry run first and let them say yes before `--apply`. Only rows nobody edited, ran or built on are
ever removed; everything else is kept and listed with the reason. It runs through the app role (row-level security in force) and
the database address is never printed. If it says the running code does not match state, deploy first: the cleanup decides what
is a leftover from the library the deployed code was built with.

Its twin gives a workspace that ALREADY exists the starter apps of the running build's library (a pack's own library included);
a new workspace is made with them, an old one only gets them this way:

```
python3 .claude/scripts/provision.py <app_id> --library-apply                    # a dry run: per workspace, "would add: app ..." and what is left alone and why
python3 .claude/scripts/provision.py <app_id> --library-apply --org <id>         # one workspace
python3 .claude/scripts/provision.py <app_id> --library-apply --org <id> --apply # add exactly what the dry run listed
```

Same rules: dry run first, the operator says yes, then `--apply`, which adds only what that dry run listed, one workspace at a
time. Nothing is generated: each app is written by its specialist the first time someone opens it. An app deployed before the
mold had this command is refused in a sentence: deploy it first.
## The mold's operator scripts: a workspace, a team member, a company (mold_v1-230)

The mold ships `operator:*` scripts of its own (`operator:new-org`, `operator:onboard-self`, `operator:new-customer`, ...;
docs/RUNBOOK.md §6a says what each writes). One command runs any of them against a deployed app, on Vercel or on its own server,
with the script's own arguments after `--`:

```
python3 .claude/scripts/provision.py <app_id> --operator new-org --dry-run -- --name "<Name>" --id <id> --owner <email>   # the exact command; nothing run, nothing contacted
python3 .claude/scripts/provision.py <app_id> --operator new-org -- --name "<Name>" --id <id> --owner <email>             # exit 3: needs the person's yes; nothing run
python3 .claude/scripts/provision.py <app_id> --operator new-org --yes -- --name "<Name>" --id <id> --owner <email>       # runs it (only after that yes)
```

- **Only the build's own `operator:*` scripts run**, read from the package.json of the app's build copy; any other name is exit 2
  with the list. A script whose line is not a plain `node scripts/operator/<file>` is never run.
- **Own server:** the script runs there, as the web app's user (`sfweb`), in the serving release (`current`), with `web.env` as
  its environment (the app role, row-level security on) — the way `--library-cleanup` runs. Its arguments travel on stdin, and
  every value of `web.env` is removed from what it prints. The server checks the name again against the serving release.
- **Vercel:** it runs here, from `build/<app_id>/`, with the web project's production environment pulled for the run and handed
  to the script through an allow-list (mold_v1-237): the app role's `DATABASE_URL` and the file store's settings the mold's
  `lib/storage` reads (`docs/STORAGE.md`): `BLOB_READ_WRITE_TOKEN` on Vercel Blob (`STORAGE_DRIVER` unset, the default),
  `STORAGE_DRIVER` + `STORAGE_S3_*` on s3. So a script's data-room writes (onboard-self's `People/<you>/`, new-customer's
  `context.md`) reach the live store. Nothing else of the project's environment reaches the script, and of this machine's only
  `PATH`, `HOME`, `LANG` and the like (`BASE_ENV` in `lib/operator_run.py`). No value is printed, logged or in the JSON. On the
  **filesystem** driver the files are on a disk the factory cannot reach: nothing of the store is passed, the output says file
  writes are not possible from the factory and why, and only the database rows are written. With no readable token (missing, or
  marked Sensitive on Vercel) the output says so too.
- **A yes first.** `--dry-run` is safe to run any time: it prints the exact command, the database address, the file store's token
  (`BLOB_READ_WRITE_TOKEN=<hidden …>` on Vercel), the env file's values and any argument after a flag named like a password,
  token, secret or key masked. It pulls nothing, so it names what each file-store driver would get. Without `--dry-run` the script writes to a
  live app: show the dry run, ask the person in plain words ("This adds a workspace called X owned by Y to <app>. Shall I?"), and
  only on a plain yes rerun it with `--yes`. Without `--yes` it stops with exit 3 and a `needs` entry of kind `approval`.
- `--json` (before `--`) prints one result: `details.operator` has the script, the target, the masked arguments and command, `env`
  (the names handed to the script, never values; on Vercel), and the script's exit code. Exit 0 the script finished with 0, 1 it failed or the app could not be reached, 2 bad input, 3 a yes is needed.
- **A mold_v0 app on Vercel** (mold_v0-173) takes the same path: from its build copy (or the mold's codebase), with `DATABASE_URL`
  and `APP_RUN_SANDBOX` read from its API project (`<project>-api`) for the run only, and no file store. Its
  `operator:vault-status` is **read-only**: it says which keys the app's Key vault holds (set or not, when last changed, never a
  value), which providers the packs' run kinds need and which are missing, and why queued runs wait. It still asks for the yes,
  because it connects to the live database; the dry run and the request say it only reads. `provision.py <app_id>` (the check)
  names the providers the run kinds need and this command:

  ```
  python3 .claude/scripts/provision.py <app_id> --operator vault-status --dry-run          # what would run; nothing contacted
  python3 .claude/scripts/provision.py <app_id> --operator vault-status --yes [-- --json] # only after the person's yes
  ```

- **Freestyle sandboxes** (mold_v0-274): an app whose runs' sandboxes are Freestyle VMs (`run_sandbox = freestyle` in its
  brief's `## Profile`, or `Run keys: sandbox = freestyle`) needs Freestyle's API key, and the check says so. It is a **Key vault**
  key, not a deploy secret: a platform owner adds it in the app's own console (Admin › Key vault, the Freestyle row, Add a key),
  never `--set-secret`. Ask for it as for any key the person holds in an account: their Freestyle dashboard's API keys page, then
  the app's Key vault page. Health says it in plain words while it is missing.

`--tunnel-remote --dry-run` prints the private administration tunnel's whole plan (WireGuard, SSH on the tunnel only, public port 22
closed behind a lockout guard) without connecting; the real run, `--tunnel-remote --factory-apply`, installs one package on this
machine and is the user's to approve. If the tunnel is ever down, give the user `docs/RUNBOOK.md` §9, "If the factory cannot reach the
server", one step at a time.

Details and what is still unproven on a real server: `infra/vm_remote/README.md`.
