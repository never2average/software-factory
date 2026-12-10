---
name: productize
description: Advance a product through defined → stamped → lanes_passing → deployed → released. Use when asked to ship, release, package, or check what stands between a mold and a sellable product.
---
# productize

Products live in `state/products.json` (what a product is: `docs/PRODUCTS.md`). Each has `gates` per stage. To advance:

1. Read the gates for the next stage. For every gate without a matching task, `add` one with `advances_stage` set.
2. Work tasks via the `task` skill. `close` auto-advances the stage once every task marked with that `advances_stage` is done.
3. Never edit `stage` by hand. Never edit a gate to make it pass; edit it only when it names something that is no longer true, and say so in the commit.

Stage meaning: stamped = an app exists and builds. lanes_passing = five lanes pass. deployed = reachable in production with secrets by name and the app's inference provider live (GLM 5.2 on Workers AI, or Claude Sonnet 5 on the Vercel AI Gateway). released = onboarding, docs and cost model done; a customer can be onboarded without the operator.

For a mold_v0 product, `released` also waits on **the AI readiness check** (mold_v0-356): `factory.py close` does not
move the product to `released` while any deployed app in its `app_ids` lacks a passing `provision.py <app_id> --check-ai`
run after its last deploy (each AI feature on has a model provider that answers, and runs a sandbox). It prints "stage
released waits on the AI readiness check" with the app and the command; fix what the check names (the operator adds a
key, Account ID or credit; see the mint skill's **ai** station), run the check again, then close the task again.

## The `released` deliverables (mold_v1-012)

Documentation, not mold code. Each file must match the scripts as they are — a runbook that names a flag that does not exist is worse than none, so read `.claude/scripts/*.py` docstrings before touching them.

| Deliverable | File | Test |
|---|---|---|
| Onboarding runbook | `docs/RUNBOOK.md` | every command in it exists; the credentials it asks for are the ones `intake.py` puts in `secrets_user` for each inference provider (four on Cloudflare, three on the gateway) |
| Packaging | `docs/PRODUCTS.md` | matches `state/products.json` and `products.schema.json`; stage-gate text in the JSON is currently true |
| Cost model | `docs/COST_MODEL.md` | every number is measured, fetched with a URL and date, or marked `PLACEHOLDER`; nothing invented |

The `product-packager` agent owns these; `WebFetch` is for prices, never for secrets.
