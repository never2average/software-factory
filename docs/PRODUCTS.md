# Products: what the factory ships

A **mold** is a codebase snapshot plus its five test lanes. A **product** is a mold under a brand, with stage
gates. An **application** is one stamped, deployable instance of a product. `state/products.json` (this factory machine's own and git-ignored since mold_v0-198; `state/products.example.json` shows the shape; schema
`state/products.schema.json`) is the only list of products; `factory.py validate` checks it.

## A product is

| Field | Meaning |
|---|---|
| `product_id`, `name`, `tagline` | identity. `tagline` is the line under the sign-in wordmark |
| `mold_id` | the codebase it is stamped from. Several products may share one mold (`delivered`, `dover` and `example_research` all sit on mold_v1) and they share that mold's backlog `state/tasks/<mold_id>.jsonl`; a gate task names its product (`factory.py add ... --product <id> --advances <stage>`) and only moves that product |
| `stage` | `defined` → `stamped` → `lanes_passing` → `deployed` → `released`. Written only by `factory.py close` when every task carrying that `advances_stage` is done; never by hand |
| `gates` | the plain-English conditions for each stage, the checklist the `productize` skill turns into tasks |
| `app_ids` | the applications stamped from it (intake appends; a retired or reverted app stays listed with its status in its own state) |
| `deploy_targets` | `vercel`, `vm` (local verification only) and/or `vm_remote` (a server of the customer's own over SSH, `docs/RUNBOOK.md` §9; in production since 2026-10-04 as `example_vm` on a DigitalOcean `s-4vcpu-8gb`, mold_v1-150) |
| `target_model` | the model the product's apps actually run, in words (each app's exact ids are in its `application.model`) |
| `vercel_project` | project name for the product's first app; later apps get `<project>-<suffix>` |
| `packs` | the packs every application of the product gets (`packs/<pack_id>/`, mold_v0 ids use letters, digits and underscores; mold_v1's lowercase letters, digits and hyphens). Products on one mold differ by pack and brand, never by a fork |
| `gate_evidence` | optional: per stage, each gate with the evidence that exists today and what closes an open one (below) |
| `brand` | the visual identity. Set it from three inputs and let the rest derive: `python3 .claude/scripts/branding.py --product <id> set --name "Acme Ops" --color #1F6F5C --logo brands/acme/logo.png` (optional `--tagline`). The stored block also carries the derived fields (`description`, `neutral_chroma`, `radius`, `icon_bg`/`icon_fg`, the inlined `icon_svg`, optional `tokens` pins) for a designer who wants an exact value |

## What an application carries

At stamp time `intake.py` copies the product's identity **into** `state/application/<app_id>/`, so an app is
self-contained and editing the product later does not change an app that already exists:

- `application.product_id`, and `application.surface.branding` = a full copy of `brand` (icon inline).
- The **surface** — one block per item of the factory's service surface (`state/factory.json`): `dm.md` (the data
  room folders), `browser` and `web_search` (on/off), `primary_context` (the corpus the agent knows),
  `multiplayer_context` (the team's processes), `custom_workflow_builder` (the app's own workflow scripts and definitions, and whether new workspaces get the account-delivery starter library). Field-by-field
  mapping to the mold: `docs/STATE.md`.
- `workspace`: the org, the operator identity, members and roles, the roster.
- `infrastructure.json`: target, Vercel projects, secret **names** (`secrets_user` the customer supplies,
  `secrets_derived` the factory mints), the runtime env flags. `datastores.json`: Postgres provider, scope, the
  RLS ask and its evidence. `datainfra.json`: where the data room physically lives.

How the brand reaches the build: mold_v1 has no theme system, so `branding.py <app> prepare` copies the snapshot
to `build/<app_id>/` and rewrites product name, tagline, description, icon, sign-in mark and palette there;
`provision.py --deploy` builds that copy. `molds/mold_v1/branding/rules.json` pins where each surface lives, and a
rule that stops matching refuses the deploy rather than shipping half-branded. Outgoing emails (invites, sign-in
codes) carry the product name too.

## What ships, concretely (mold_v1)

Three Vercel deployments per application — the web dashboard (Next.js), the eve agent API, the task-workflow
service — on the projects `<project>`, `<project>-api`, `<project>-workflow`; one free Neon Postgres with an
`app_rw` role and row-level security proven before `DATABASE_URL` is written; one private Vercel Blob store;
the crons in `vercel.json`; and one inference provider chosen at intake (`infrastructure.inference.provider`):

| `inference_provider` | model the app runs (`application.model`) | credential the customer brings | `MODEL_PROVIDER` |
|---|---|---|---|
| `cloudflare_workers_ai` (default) | `@cf/zai-org/glm-5.2` (GLM 5.2), context window 262144; `factory.defaults.inference_model` can override the id | `CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_API_TOKEN` | `cloudflare` |
| `vercel_ai_gateway` | `anthropic/claude-sonnet-5` (Claude Sonnet 5, the mold's free-tier-safe default; the gateway's free tier refuses Opus); no context window recorded, the gateway looks it up | `AI_GATEWAY_API_KEY` | `gateway` |

Everything else — projects, database, Blob, crons, RLS gate, branding — is the same for both. On `vm_remote` the same
three services run as systemd units on the customer's server instead, with Postgres and file storage on its own disk,
six scheduled jobs, and microVM sandboxes (`docs/RUNBOOK.md` §9). The customer also
brings `RESEND_API_KEY`, `PLATFORM_NOTIFY_FROM` and the Google OAuth client id `GOOGLE_CLIENT_ID` (one
`--set-secret` writes it under both names the app reads), and `EXA_API_KEY` / `BROWSERBASE_API_KEY` when web search /
the browser are on: five credentials on Cloudflare, four on the gateway (`docs/RUNBOOK.md` §0, `intake.py`
`secrets_user`). Per role, a Cloudflare app may name its own models in `application.model.roles`; the deploy writes
them as `CLOUDFLARE_MODEL_ORCHESTRATOR` / `CLOUDFLARE_MODEL_SPECIALIST`. Inference cost
per workspace: `docs/COST_MODEL.md` (Cloudflare path only; the gateway path is not costed yet).

## Where each product stands

`stage` in `state/products.json`, moved only by `factory.py close`. The gate text per stage is in the same file;
`factory.py tasks <mold_id> --all` lists the task per gate with its evidence. A product may also carry `gate_evidence`
(optional, `products.schema.json`): per stage, each gate with the evidence that exists today and, for an open one,
exactly what closes it. It is a record, not a switch: `stage` still moves only through `factory.py close`.

| Product | Mold | Stage | Apps | Deploy targets |
|---|---|---|---|---|
| `delivered` | mold_v1 | released | example_internal, example_replica, sf_gateway_probe | vercel |
| `dover` | mold_v1 | released | none | vercel |
| `example_research` | mold_v1 | released | example_app (Vercel), example_vm (own server) | vercel, vm_remote |
| `example_compliance` | mold_v1 | deployed | example_compliance | vercel |
| `mcp_product_shell` | mold_v0 | stamped (gates and their evidence: `gate_evidence` in `state/products.json`) | octillion, audit_app | vercel, compose_remote |
| `example_platform` | mold_v0 | deployed (released needs mold_v0-308, -309, -310; below) | example_platform | vercel |
| `example_consent` | mold_v0 | defined | example_consent (planned, not deployed) | vercel |
| `governed_web` | mold_v2 | defined | none | vercel, vm |
| `research_web` | mold_v3 | defined | none | vercel, vm |

This repository is public, so products and applications whose real ids would identify the organisation running the
factory appear here under neutral words (`example_*`); `factory.py status` on the factory machine shows the real ids.

`example_research` runs on Cloudflare Workers AI with a model per role: GLM 5.3 for both roles on
`example_app`; Kimi K2.6 orchestrating and GLM 5.3 as specialist on `example_vm`. Its pricing and
packaging are not decided yet (a `released` gate, mold_v1-211; the options and a recommendation are in
`docs/customer-notes/pricing-options.md`); what it costs to run, per turn, per specialist run, per person and per
workspace, is in `docs/COST_MODEL.md` §2b, §2c and §7.

## What ships, concretely (mold_v0)

`mcp_product_shell` is the MCP product shell (`molds/mold_v0/MOLD.md`): an API and MCP server with a web console in
front of it, on Vercel as two projects (`<project>-api`, the function, with the app's own free Neon Postgres;
`<project>`, the Next.js console, which people open and which carries the API's paths) or as one Docker Compose stack
with HTTPS on a server of the app's own (`compose_remote`). Every app gets the same shell: accounts (each a workspace,
under row-level security), sign-in (Clerk, or the built-in emailed code and Google), install pages for every MCP client
(`/install`), a key vault, an inference gateway that meters every model call, sandboxed runs with an egress allowlist,
record areas, schedules, onboarding steps, usage, billing and email, and a staff console (`/admin`). What an app is,
it gets from **a pack** (`packs/<pack_id>/`: one `pack.json` declaring its records, runs, credentials, schedules,
onboarding, words, charts, landing page and customer guide; config only, no code) and **a brand**. Two apps today: the
re-mint of the first product (`octillion`, its host pack, live with users) and an audit product made from a pack and a
brand only (`audit_app`). The operator's path, brief to first customer: `docs/RUNBOOK.md` §11.

Customer-facing documentation is part of the build, never a separate site: the public install pages (`/install`, one
per client, and `/install/tools`, every tool with its inputs), the customer guide in the console (`/app/docs`: the
pack's own pages, then the pages the console writes from the pack's declarations: getting started and connecting a
client, the console, the records, the runs, the MCP tools, the account; plus the on-premises runner when a run kind may
need a private network), the staff guide (`/admin/docs`) and the data-flow statement each build writes (`DATA-MAP.md`).
A pack's guide pages are `pack.json` `guide.markdown`.

## mold_v0: packaging and pricing

**Pricing: running as option A (allowance only) since 2026-11-01; the price itself is the operator's, invoiced outside the app.** Nothing is charged in the app today. No price below is a proposal: this lists what the
shell can already do, so the decision is one choice plus its numbers. What is fixed today, from the app's state:

| Today (audit_app) | Value | Where it is set |
|---|---|---|
| ceiling on one audit's model spend | US$40 | `application.json` `profile.limits.runs.budget_usd_max` (brief, `## Budgets`, operator 2026-10-22); the shell's default is 25 and the most an app may set is 200 (`molds/mold_v0/branding/rules.json` `profile.app_limits_max`) |
| ceiling per audit kind, per company, per month | US$500 | `profile.limits.runs.kind_month_budget_usd` (same); default 200, at most 2000 |
| what one audit actually costs | measured 2026-10-30 to 11-01, one application, first audit: about US$86 of model spend (seed_company 1.21, refresh_soc 16.13, refresh_apps 4.89, probe_cicd_env 16.63, probe_iac 6.16, probe_agent_graph 17.78, report_audit_findings 11.60; plus small retries). Setup steps (seed, refresh_soc) do not repeat on a re-audit | the console's **Overview** (Audit cost) and **FinOps** show it per run; the factory board's Analytics tab shows spend against each account's allowance |
| a company's monthly allowance for model spend | none set: a company with no plan and no allowance has US$0 and cannot start an audit (unless the API project sets a default, `APP_ORG_MONTHLY_BUDGET_USD`) | staff set it per company (below) |

The options, each already built in the shell (`molds/mold_v0/codebase/docs/accounts.md`, `src/billing.ts`,
`src/run-charges.ts`, `src/entitlements.ts`):

| Option | What the customer pays for | What it takes |
|---|---|---|
| **A. Allowance only** (pilot, or invoiced outside the app) | nothing in the app; a monthly cap on model spend per company | staff set it on the account (**Set monthly allowance…**, or the staff MCP tool `set_account_allowance`). No Stripe |
| **B. Prepaid plans** | a monthly or yearly fee that includes a model-spend allowance; optionally usage pricing in tiers above it, a trial, and pricing experiments with weights | `provision.py <app> --set-secret STRIPE_SECRET_KEY`, then plans made in **FinOps › Plans › New plan** (or `create_plan`, dry run first); plans are invite-only per account (`allow_prepaid_plans`). `APP_REQUIRE_SUBSCRIPTION=1` makes a live plan required to start runs |
| **C. Price per audit** | each finished audit: a fixed amount, and/or its metered model cost plus a percent; failed and cancelled audits free unless allowed | the shell's price per run (mold_v0-019, built, off by default): the app's profile `billing` and a `price` on each job kind in the pack; charged once per run through a Stripe meter, or kept in a ledger without Stripe. **Needs one reviewed factory change first**: `billing` is not a profile field an app may set yet (`docs/INTAKE.md`) |
| **D. Plans with audits included or charged** | B, with each plan saying which features it unlocks (runs, schedules) and whether its audits are included or charged as in C | plan entitlements (mold_v0-083, built) and limits per plan (`profile.limits.plans.<plan>`, which an app may set). Entitlements need the same factory change as C |

Inside a company, its own admins split the allowance (shared pool, even split or caps per person, team budgets) on
**Limits**, whatever the option. To decide: pick A, B, C or D, and give the numbers it needs (the allowance; or each
plan's name, fee, interval and included allowance; or the fixed amount or percent per audit). The agent then writes
them where the table says.

Packaging, decided by how the shell is built rather than by price: one company per workspace; hosted on Vercel or on
a server of the customer's own (`compose_remote`); audits of systems inside a private network through the on-premises
runner when such audits are offered (`molds/mold_v0/codebase/docs/on-premises-runner.md`).

## The agent platform (`example_platform`, mold_v0)

**What it is.** The same MCP product shell (above) with one pack and a brand: a workspace composes applications from
building blocks (a mold, a system of record, compute, storage, network, a harness, workflow and rule engines, a design
system), and its workspace agent builds and deploys them. Platform staff keep the shared catalog of building blocks in
the staff console; each workspace connects its own accounts for them in place (`docs/RUNBOOK.md` §11.12). The model is
whatever the inference gateway serves to sandboxed harness runs, metered per run (`target_model`). It ships as the
two Vercel projects of any mold_v0 app with its own Neon Postgres; `deploy_targets` is `vercel` only.

What the pack adds on top of the shell: twelve agent profiles (building an application, and the self-improvement chain:
incident triage, problem discovery and formalization, research, analytics scan, A/B comparison, learning review,
release check, benchmark builder, regression check, recipe author), one schedule (**Weekly analytics scan**, Mondays
06:00 UTC, a 7-day window), and the record areas and tabs for applications, environments, tenants, builds,
deployments, their traffic reports and A/B comparisons, problems and learnings, and the building blocks. Customer documentation is the shell's (`/install`, `/app/docs`, `/admin/docs`).

**Where it stands (stage `deployed`).** Deployed on Vercel (last on 2026-11-28); the five lanes passed on 2026-11-28
(functional 5/5, context 3/3, load 1/1, accessibility 1/1, responsiveness 2/2). Because that deploy came after the lane
run, the *tests* station wants the lanes run again after the next deploy. `released` has three gates, each a ticket:

| Gate (`state/products.json`) | Ticket | Open on 2026-11-30 because |
|---|---|---|
| "the second app (an audit-agent pack) minted from the same shell with no shell change: deployed, lanes passing, a first run end to end" | mold_v0-308 | the ticket is `todo`; it closes with that app deployed, its lanes passing and a first run end to end, recorded as the ticket's evidence |
| "onboarding works end to end for a new workspace from pack-declared steps" | mold_v0-309 | the ticket is `todo`; it closes when a new workspace is taken through the pack's own onboarding steps end to end and that run is recorded as its evidence |
| "docs, pricing/packaging and the operator runbook written" | mold_v0-310 | this file, `docs/RUNBOOK.md` §11 and `docs/COST_MODEL.md` §9; it closes when they are reviewed and merged. The price itself is still the operator's to set (below) |

`stage` moves to `released` only when `factory.py close` closes the last of the three.

**Packaging and pricing.** The shell's options A to D (previous section) all apply unchanged. What is set today, from
the app's state and its own database (read-only, 2026-11-29):

| Today | Value | Where it is set |
|---|---|---|
| ceiling on one run's model spend | US$20 | `application.json` `profile.limits.runs.budget_usd_max` |
| ceiling per run kind, per workspace, per month | US$400 | `profile.limits.runs.kind_month_budget_usd` |
| runs at once / live runs per workspace | 6 / 20 | `profile.limits.runs.concurrency_per_workspace`, `live_per_workspace` |
| Upgrade plan (seats and this month's limit, set by the workspace) | on | `profile.features.plan_upgrade` (`docs/RUNBOOK.md` §11.11) |
| how workspaces are limited now | allowance only: of three workspaces, one has a staff-set monthly allowance of US$200, two have none (US$0, no runs) | `app_usage.py <app_id> --json`, `spend.accounts` (`source: override` / `default`) |
| the price a customer pays | PLACEHOLDER: not decided. Until it is, run as option A (allowance only) and invoice outside the app | the operator picks A, B, C or D and the numbers each needs |
| what it costs to run | `docs/COST_MODEL.md` §9 (measured run costs, the database plan, hosting) | |

## What a product is not

Not a tenant: one application can serve many workspaces (`multi_tenant`, RLS `fail_closed`). Not a customer:
`customer_id` is a field on the app. Not a fork: a product that needs different code is a new mold (`mold_v2`,
`mold_v3` are scope, not status — no codebase, nothing stamped).
