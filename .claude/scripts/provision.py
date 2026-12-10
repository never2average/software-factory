#!/usr/bin/env python3
"""Provision: validated application state -> running deployment.

  provision.py <app_id> [--check] [--deploy] [--set-secret NAME] [--verify-db] [--verify-rls]   [--json]
  provision.py <app_id> --generate-secret NAME [--rotate] [--dry-run]   a key the app's profile needs (mold.json
                                                           profile_secrets; APP_LEDGER_SIGNING_KEY with audit.sign): made
                                                           here, written to the app's target, only its public half printed
                                                           (lib/ledger_key.py, mold_v0-227). Writes a secret: ask first
  provision.py <app_id> --deploy --background [--json]     start the deploy detached; returns at once (also --deploy-remote)
  provision.py <app_id> --deploy [--allow-unverified-mold "<reason>"]   deploy a mold commit whose CI is not green (recorded)
  provision.py <app_id> --rollback [--json]                every project back to its previous production deployment (Vercel)
  provision.py <app_id> --smoke [--json]                   the post-deploy chat check on its own, against what serves now
                                                           (Vercel or the app's own server; recorded as <target>.smoke)
  provision.py <app_id> --google-signin [--json]           does "Continue with Google" work on what serves now: directly,
                                                           through a sign-in hub, or NOT (then the steps to fix it). Reads
                                                           only; recorded as google_sign_in.check. Also run by --smoke and
                                                           after every deploy (lib/google_signin.py, mold_v1-242)
  provision.py <app_id> --sign-in-check [--json]          every sign-in's return address (Clerk and its social sign-ins, the
                                                           built-in Google, the platform GitHub App, credential connections,
                                                           AI clients) against the app's front door, asked of each provider:
                                                           pass / fail / unknown, the exact address and where to click. Reads
                                                           only; recorded as sign_in_redirects. Also said by the check and
                                                           after every deploy (exit 3 when one fails; never blocks a deploy)
                                                           and by domain.py switch (lib/sign_in_check.py, mold_v0-270)
  provision.py <app_id> --check-ai [--json]               AI readiness (mold_v0-356; a mold_v0 app): does every AI feature on
                                                           (Ask AI, the workspace agent, cloud runs, the judge) have a model
                                                           provider that answers now, and runs a sandbox? Asks the live app
                                                           (its /api/cron/ai-readiness, the cron secret or worker token; never
                                                           a key shown). Read-only, safe without asking. Exit 0 ready, 3 the
                                                           operator must add a key / Account ID in Admin › Key vault or credit
                                                           at the provider (`needs`, click by click), 1 it could not tell.
                                                           Also run at the end of every deploy that stands (said prominently,
                                                           never a rollback); recorded as ai_readiness; mint's ai station and
                                                           a product's released stage wait for it (lib/ai_check.py)
  provision.py <app_id> --google-hub <other_app>|off [--dry-run]   let <other_app>, whose Google sign-in works, do the
                                                           Google part for this app (the mold's sign-in hub). State only:
                                                           it takes effect at each app's next deploy and deploys nothing
  provision.py <app_id> status [--json]                    the latest deploy: still running (and how far), or its result
  provision.py <app_id> --deploy --dry-run                 the plan, the mold CI gate and the sign-in a redeploy needs; read-only
  provision.py <app_id> --fix-addresses [--dry-run]        read each project's address back from Vercel, verify it is ours,
                                                           record it and rewrite the URL env from it (mold_v1-239)
  provision.py <app_id> --rename-projects NEW [--dry-run]  rename the three projects to NEW, NEW-api, NEW-workflow when nobody
                                                           holds NEW*.vercel.app; same projects, nothing deleted (mold_v1-239)
  provision.py --self-test   offline checks of the deadlines, deploy watch and VM-headroom logic
  provision.py --self-test-remote   offline checks of the vm_remote target (same as lib/vm_remote.py --self-test)
  provision.py <app_id> [--set-remote host=.. domain=..] [--remote-key] [--qualify-remote]
                        [--deploy-remote [--dry-run [--out DIR]]]      target=vm_remote only; see below
                        [--rollback-remote [--dry-run]]                 back to the release that served before (mold_v1-222)
                        [--prune-sandboxes [--apply]] [--tunnel-remote [--dry-run] [--factory-apply] [--off]] [--tunnel-factory [--apply]]
                        [--workspace-remote [seed.json] [--new-workspace] [--dry-run]]
                        [--sandbox-load [--turns 3] [--per-turn 3] [--steps 2] [--specialists a,b] [--token-file F] [--dry-run]]
                        [--capacity [--hours 24] [--no-task] [--dry-run]]   is the server big enough? read-only (lib/vm_capacity.py)
                                                                       target=vm_remote only; lib/vm_remote.py and lib/vm_tunnel.py
  provision.py <app_id> --library-cleanup [--apply] [--org <id>]       a deployed app, on Vercel or on its own server; see below
  provision.py <app_id> --library-apply [--apply] [--org <id>]         the same; see below
  provision.py <app_id> --rehearse-migrations [--dry-run] [--yes] [--codebase DIR] [--json]   the next release's database
                        migrations applied to a temporary copy of the app's live database (a Neon branch), measured
                        (pending, applied or adopted, DDL, rows, check:rls) and deleted; the live database is only read.
                        A yes first (exit 3 without --yes). lib/migration_rehearsal.py (mold_v0-142)
  provision.py <app_id> --operator <script> [--dry-run] [--yes] -- <args>   one of the build's own operator:* scripts against
                        the deployed app (Vercel or its own server); see below and lib/operator_run.py (mold_v1-230)

ADDRESSES (mold_v1-239). A *.vercel.app name is global across Vercel accounts, so no address is ever made from a
  project name. Each one is read back from Vercel after a deploy (the project's domains on that deployment's aliases,
  lib/vercel_addr.py), <project>.vercel.app is claimed before a first deploy only when nobody serves it, and a new app
  whose name is someone else's gets its projects under a free name (recorded in vercel.name_history). The health
  checks, the smoke test, the pre-deploy sign-in probe, mint.py code-request / code and the lanes send nothing to an
  address Vercel does not file under this app's projects.
--check (default): READ-ONLY. On target=vercel it creates NOTHING remote: it reads which of the three
  projects exist (GET /v9/projects), which secret names are set on <proj> (`vercel env ls`), which spare
  Neon resources and Blob store the team has (list calls), whether a project is still git-linked, and
  prints (a) what is missing, (b) the secrets the operator must set, and (c) exactly what a deploy WILL
  create. No project, database, Blob store, scratch project or env var is created, deleted or written
  (mold_v1-041: it used to call ensure_projects and provision_datastores before counting a secret, so a
  "check" built real, billable, team-visible resources). Exit 0 = ready for --deploy, 1 = the operator
  still has to set a secret. On target=vm it regenerates infra/vm/apps/<app_id>/ (local files only).
AGENT INTERFACE. --json prints one result ({"ok","status","summary","next","needs","log","details"}; lib/agent_result.py)
  and sends everything else to the log it names. Exit 0 done, 1 failed, 3 a person is needed (a missing secret: `needs`
  names it and says how the person sets it), 4 another deploy of this app holds its lock (who, since when, and the
  status command). A deploy takes the app's deploy lock, foreground or --background; a lock left by a dead process
  is taken over.
--set-secret NAME: type one credential at a hidden prompt; written encrypted to all three projects. ONLY at a
  terminal: a value piped on stdin is refused (an agent must never handle one), except from the factory's own
  trusted caller, which sets FACTORY_SECRET_FROM_STDIN=1 (mint.py reuse-keys, copying values it read in memory).
  On a vercel app whose projects do not exist yet, it CREATES them first (three empty, free projects
  with no deployment — the value needs somewhere to live) and says so before it does.
--generate-secret NAME: for a key nobody holds in an account (today APP_LEDGER_SIGNING_KEY, required while the app's
  profile has audit.sign on). The key is made on this machine and goes straight to the deploy target (Vercel's API
  project, or the server's env file on stdin); it is never printed, logged, stored in state or put on a command line.
  An existing key is never overwritten without --rotate; a rotation first publishes every earlier public key under
  APP_LEDGER_PUBLIC_KEYS, so older checkpoints still verify. A compose_remote deploy makes it itself when the server
  lacks it.
--deploy: prints the plan — EVERYTHING the run creates, writes or rotates, in the order it happens: the
  projects, the database resource, the Blob store, the minted env, the build-time env writes, the
  TASK_WORKFLOW_SERVICE_TOKEN mint, the schema bring-up with its app_rw password rotation, the three
  production deployments with their framework PATCHes and URL env writes, and the state files
  (mold_v1-056: it used to name the first four only) — then, if every operator-set secret is present,
  does them. If one is missing it refuses BEFORE creating anything and lists the --set-secret commands.
  --check prints the same list as `a deploy will create:`. Resource creation lives here and in
  --verify-db only; the check never creates.
--verify-db: stand up this app's LOCAL database (private docker network, no host port) and run
  the whole mold chain against it — push, migrate, RLS + app_rw bootstrap, task-workflow — then
  cover every org-scoped table and PROVE the resulting URL cannot read another workspace's rows.
  Touches nothing remote. Rotates the app_rw password, so it is not a read-only check.
--library-cleanup: per workspace, list the starter workflows and recipes an EARLIER version of the app put there that
  this app does not use (library.py; the mold's own `operator:library-cleanup`). A DRY RUN: it says what would be
  removed and what is kept and why, and changes nothing. With --apply it removes exactly the rows listed as
  removable: ones nobody edited, ran or built on. --org <id> looks at one workspace. It reads and writes through the
  app role (row-level security in force); the database address is read from the app's own production environment
  for the length of the run (Vercel), or never leaves the server (an app on its own server), and is never printed.
--library-apply: its twin (the mold's own `operator:library-apply`, upstream #115). Per workspace that ALREADY
  exists, list the starter apps of the running build's library it does not have yet ("would add: app ... (written by
  <specialist> the first time someone opens it)") and the ones left alone and why. A DRY RUN; with --apply it adds
  exactly what that dry run listed, one workspace at a time; nothing is generated until someone opens the app.
  --org <id> looks at one workspace. Same app role, same secrecy. An app deployed before #115 is refused plainly.
--operator <script>: one of the mold's own `operator:*` package scripts (new-org, onboard-self, new-customer, ...; the list
  is read from the build copy's package.json, nothing else runs) against the deployed app, with the script's own
  arguments after `--`. On its own server: run there as the web app's user, from the serving release, with web.env (as
  --library-cleanup). On Vercel: run here from the build copy with the app role's DATABASE_URL and the file store's settings
  (BLOB_READ_WRITE_TOKEN; STORAGE_DRIVER + STORAGE_S3_* on s3; an allow-list, mold_v1-237) pulled for the run and never
  printed; on the filesystem driver it says file writes are not possible from the factory. --dry-run prints the exact command, secrets masked, and runs nothing. Anything else writes to a live
  app, so it runs only with --yes (passed once the person said yes); without it: exit 3, `needs` asks for the yes.
  A mold_v0 app on Vercel (mold_v0-173) runs them the same way from its build copy, with DATABASE_URL (and APP_RUN_SANDBOX)
  from its <project>-api project; its READ-ONLY operator:vault-status (which keys the Key vault holds, never a value)
  still asks for the yes, and says it only reads.
--verify-rls: prove tenant isolation on whatever this app is running RIGHT NOW, and record the
  result in datastores.postgres.rls_verified. Repairs coverage first (add --no-repair to only
  measure). No build, no deploy, no password rotation. Run it after any restore or migration.

ONLY WHAT PASSED, AND ONLY WHAT ANSWERS. Before any deploy (--deploy and --deploy-remote) lib/deploy_gate.py checks that
the mold commit the build is made from (state/factory.json molds[].source.commit) passed every job of the mold source's
ci.yml, for exactly that commit; red, still running or unknown refuses with one plain sentence naming the check, unless
--allow-unverified-mold "<reason>" (kept in infrastructure.json deploy_gate.override). An IN-TREE mold (authored in this
repository; today mold_v0, mold_v0-040) is judged on THIS repository's checks for the commit being deployed (HEAD, with
its codebase exactly that commit): the workflow its mold.json names, or until one is named at least one GitHub Actions
check of this repository that succeeded and nothing failed or running (outside apps' checks can only refuse). On Vercel the deploy then records
which deployment serves each project, and after the three deploys runs the health gate and the smoke test
(lib/smoke.py: one chat as the operator, in the operator's own workspace, answered in time). Either failing points
every project back at its recorded deployment, reads health again and ends failed, "rolled back" (see RELEASES below:
the database only ever changed additively, so the old code runs on it). A redeploy needs the operator's sign-in on
hand before it starts (exit 3 otherwise, nothing deployed); a first deploy ends exit 3 "needs a sign-in" after it,
deployed and healthy, and `--smoke` settles it once they have signed in.

NOTHING WAITS FOREVER, AND A BUSY VM IS WAITED OUT (mold_v1-106, -109). Every vercel call has a deadline
and runs in its own process group, killed whole on timeout or on an interrupt. Each `vercel deploy` is
watched on the API: a deployment stuck in QUEUED/INITIALIZING (PROVISION_DEPLOY_STALL_S, 600) or past
PROVISION_DEPLOY_TIMEOUT_S (2400) is CANCELLED on Vercel and the run fails saying how long it waited.
--deploy first waits (PROVISION_HEADROOM_WAIT_S, 900) for load <= PROVISION_MAX_LOAD (CPU count) and
MemAvailable >= PROVISION_MIN_FREE_MB (3072), naming the busiest processes, and refuses before touching
anything if the box stays busy. The eve build runs under `nice` with a V8 heap ceiling and, if the kernel
kills it for memory (exit 137), waits and retries once. SIGTERM/SIGHUP unwind into the revert record, which
says which services this run actually replaced and which still serve their previous deployment.

TENANT ISOLATION IS A GATE, NOT A LABEL. datastores.postgres.rls says what the application asked
for: "fail_closed" and "on" are enforced — the deploy stops and the app is recorded `reverted`
rather than `stamped` if a workspace can read another workspace's rows — while "off" is measured
and recorded but never enforced. DATABASE_URL is written in exactly one place, after the proof.

ONE COMMITTED DEPLOY TARGET: vercel. `target: vm` is a LOCAL VERIFICATION target — it generates
the app's datastore artifact and runs the lanes against it; it does not serve the application.
See infra/vm/README.md for why (three deployables, four crons and a Vercel-injected OIDC identity
the mold cannot get off Vercel without a fork, which HARD RULE 1 forbids). A vm app therefore ENDS at
--verify-db, and --deploy says so immediately; it requires postgres.provider self_hosted, because the
only artifact this lane builds is that local database and the artifact must match the state.

TARGET vm_remote (mold_v1-075..077) is a server reached over SSH that DOES serve the application: three
systemd units behind Caddy, its own Postgres on loopback, a rootless KVM microVM sandbox. Everything for it
lives in lib/vm_remote.py, which main() hands over to before any Vercel or local-database code runs:
--check is offline (it connects to nothing); --deploy-remote --dry-run prints every local and remote
command and every generated file without connecting; --deploy-remote qualifies the host first and refuses
in plain words, then runs the SAME database chain as below ON the server (SCHEMA_CHAIN through _run_chain,
with the URLs read from the server's own env file) and the same /api/ops/health gate. Values only the
operator holds are typed at a hidden prompt and reach the server on stdin, never a command line.

A SINGLE-SERVICE MOLD (molds/<mold_id>/mold.json "shape": "single_service"; today mold_v0, mold_v0-028) is handed to
lib/single_service.py right after state is read, for every flag: target compose_remote is a server
of the app's own running the mold's OWN compose stack under the project sf-<app id> (vm_remote's host probe, SSH,
DNS check, key pair, hidden prompt, env file and firewall rules, reused), and target vercel is TWO projects: <project>-api
(the API function, with the app's own database) and <project> (the web console, pointed at the API) (mold_v0-029). The same
CI gate applies to its deploys. When its mold.json declares "rls" (mold_v0 since mold_v0-031), the deploy also runs the
product's own row-level security check against the deployed database and records datastores.postgres.rls_verified
(mold_v0-051); a failure is a failed health check. It adds --lane-key [--dry-run] [--yes] (an organisation of the app's own for the
lanes' MCP check). An app of it with packs or a brand is deployed from build/<app_id>/, made afresh for every deploy by
branding.py prepare and packs.py apply/verify under the mold's own rules (mold_v0-024). Its --help: python3 .claude/scripts/lib/single_service.py --help

DATABASE: the free path is Neon on the Vercel Marketplace. Supabase's free tier is exhausted;
Neon's is not, and an unattached Neon resource already sits on this team, so app #2 costs nothing.
`self_hosted` means a Postgres on a PRIVATE docker network with no host port — never a public one.
"""
import base64, json, os, re, shlex, sys, subprocess, datetime, shutil, tempfile, urllib.parse, time, signal
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import agent_result as AR   # the one --json result shape, exit codes 0/1/3/4 (lib/agent_result.py)
import runs                 # one lock per app and step, background runs and their status (lib/runs.py)
import services             # FACTORY_REHEARSAL / FACTORY_CALL_LOG (lib/services.py); nothing changes when unset
import deploy_gate          # only deploy a mold commit whose CI passed (lib/deploy_gate.py)
import buildfit             # a heavy build sized to this machine, now (lib/buildfit.py, mold_v1-232)
import asr                  # the app's speech model for dictation, carried as ASR_* (lib/asr.py)
import vercel_addr          # which addresses are this app's own on Vercel: read, verified, never derived (mold_v1-239)
import google_signin        # does "Continue with Google" work at the app's address; the sign-in hub's settings (mold_v1-242)
import org_one              # org #1 (DEFAULT_ORG_ID / DEFAULT_ORG_DOMAIN) for a mold that reads it from the environment
import single_service       # a mold that ships as one service with its own compose stack (mold_v0-028)
from ai_check import NEED as AI_NEED   # the AI readiness check's `needs` entries (lib/ai_check.py, mold_v0-356)
ST = os.path.join(ROOT, "state")
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
def load(p): return json.load(open(p))
def save(p, o): json.dump(o, open(p, "w"), indent=2); open(p, "a").write("\n")
def sh(cmd, cwd=None, check=True):
    r = vrun(cmd, shell=True, cwd=cwd)
    if check and r.returncode: sys.exit(f"$ {cmd}\n{r.stdout}{r.stderr}")
    return r.stdout

# ---- every external call has a deadline (mold_v1-106) ------------------------------------------------
# A `vercel deploy` whose deployment sat at UNKNOWN on Vercel made the CLI wait 2h14m (2026-09-23), with
# application.json parked at `stamping` until the process was force-killed. subprocess.run(timeout=) alone
# does not fix that: it kills the SHELL, and `communicate()` then waits on pipes the node grandchild still
# holds open. So every call runs in its own process group, and a timeout (or an interrupt of provision.py
# itself) kills the whole group. Limits are seconds and overridable by environment for a slow day.
VERCEL_CALL_TIMEOUT_S = int(os.environ.get("PROVISION_VERCEL_CALL_TIMEOUT_S") or 300)   # api / env / project calls
DEPLOY_TIMEOUT_S = int(os.environ.get("PROVISION_DEPLOY_TIMEOUT_S") or 2400)           # one `vercel deploy`, end to end
DEPLOY_STALL_S = int(os.environ.get("PROVISION_DEPLOY_STALL_S") or 600)                # QUEUED/INITIALIZING/UNKNOWN unchanged this long = stuck
DEPLOY_POLL_S = float(os.environ.get("PROVISION_DEPLOY_POLL_S") or 20)
BUILD_TIMEOUT_S = int(os.environ.get("PROVISION_BUILD_TIMEOUT_S") or 2400)             # the local eve build
SHIPPED = []   # (deployable, url) replaced in production by THIS run, in order: what an interrupted deploy really changed

def _fmt_s(s):
    m, s = divmod(int(s), 60)
    return f"{m}m{s:02d}s" if m else f"{s}s"

def _kill_tree(p):
    try: os.killpg(p.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError): pass

def _label(cmd):
    s = cmd if isinstance(cmd, str) else " ".join(map(str, cmd))
    return re.sub(r"://[^@\s/]+@", "://***@", s)[:160]

def vrun(cmd, shell=None, cwd=None, env=None, input=None, capture_output=True, text=True, timeout=None, what=None):
    """subprocess.run with a deadline that holds: own process group, the whole group killed on timeout or
    on any interrupt of this process. A timeout is a clear SystemExit naming the call and the elapsed time."""
    shell = isinstance(cmd, str) if shell is None else shell
    timeout = VERCEL_CALL_TIMEOUT_S if timeout is None else timeout
    t0 = time.monotonic()
    pipe = subprocess.PIPE if capture_output else None
    p = subprocess.Popen(cmd, shell=shell, cwd=cwd, env=env, text=text, start_new_session=True,
                         stdin=subprocess.PIPE if input is not None else None, stdout=pipe, stderr=pipe)
    try:
        out, err = p.communicate(input=input, timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(p)
        try: p.communicate(timeout=10)
        except Exception: pass
        sys.exit(f"{what or _label(cmd)} did not finish: timed out after {_fmt_s(time.monotonic() - t0)} "
                 f"(limit {_fmt_s(timeout)}) and was killed. Nothing after it ran.")
    except BaseException:
        _kill_tree(p); raise
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)

def _deployment_state(host, cwd):
    """(readyState, id) of one deployment, read from the API; (None, None) when the read itself fails."""
    try:
        r = vrun(f"vercel api /v13/deployments/{host} --raw", cwd=cwd, timeout=60)
        d = json.loads(r.stdout or "{}")
        return (d.get("readyState") or d.get("status")), d.get("id")
    except (SystemExit, ValueError):
        return None, None

def _cancel_deployment(ref, cwd):
    """Cancel a deployment that will not finish, so it cannot go live later behind a `reverted` record."""
    dep_id = ref if str(ref).startswith("dpl_") else _deployment_state(ref, cwd)[1]
    if not dep_id: return f"Could not look up {ref} to cancel it; cancel it by hand in the Vercel dashboard (Deployments -> ... -> Cancel)."
    try: r = vrun(f"vercel api /v12/deployments/{dep_id}/cancel -X PATCH --raw", cwd=cwd, timeout=60)
    except SystemExit as e: return f"Cancelling {dep_id} did not answer ({e}); cancel it by hand in the Vercel dashboard."
    if r.returncode or '"error"' in (r.stdout or ""):
        return f"Cancelling {dep_id} was refused: {(r.stdout + r.stderr).strip()[-200:]}"
    return f"Cancelled {dep_id} on Vercel, so it cannot go live later."

WAITING_STATES = (None, "UNKNOWN", "QUEUED", "INITIALIZING")
class _DeployStopped(SystemExit):
    """The watcher's own verdict (already killed and cancelled), as distinct from a SIGTERM's SystemExit."""
def vercel_deploy(cmd, cwd, label, env=None, timeout=None, stall=None, poll=None, quiet=False):
    """One `vercel deploy`, watched: the deployment it creates is polled on the API, a deployment that sits
    in a waiting state for `stall` seconds or runs past `timeout` is cancelled and the CLI killed, and an
    ERROR/CANCELED one ends the wait at once. Returns the CLI's output (stdout+stderr) on success."""
    timeout = timeout or DEPLOY_TIMEOUT_S; stall = stall or DEPLOY_STALL_S; poll = poll or DEPLOY_POLL_S
    t0 = time.monotonic()
    log = tempfile.TemporaryFile(mode="w+")
    p = subprocess.Popen(cmd, shell=True, cwd=cwd, env=env, text=True, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    host = dep_id = state = None; since = last_note = t0
    def output():
        log.seek(0); return log.read()
    def stop(why, cancel=True):
        _kill_tree(p)
        note = _cancel_deployment(dep_id or host, cwd) if cancel and (dep_id or host) else ""
        return _DeployStopped(f"{label} failed after {_fmt_s(time.monotonic() - t0)}: {why}. {note}\n" + output().strip()[-1500:])
    try:
        while True:
            try:
                p.wait(timeout=poll); break
            except subprocess.TimeoutExpired: pass
            now = time.monotonic()
            if not host:
                m = re.search(r"https://([a-z0-9.-]+\.vercel\.app)", output())   # the CLI prints the new deployment's URL first
                if m: host = m.group(1)
            if host:
                st, did = _deployment_state(host, cwd)
                dep_id = did or dep_id
                if st and st != state: state, since = st, now
                if state in ("ERROR", "CANCELED"): raise stop(f"Vercel reports the deployment {host} as {state}", cancel=False)
            # Stuck = the API itself reports a waiting state that has not moved, or the CLI never named a
            # deployment at all (given twice as long: an upload of the prebuilt eve output is slow). A host
            # whose state cannot be READ is not evidence of anything and is bounded by `timeout` alone.
            if host and state in WAITING_STATES and state is not None and now - since > stall:
                raise stop(f"the deployment {host} sat at {state} for {_fmt_s(now - since)} without moving (limit {_fmt_s(stall)})")
            if not host and now - t0 > 2 * stall:
                raise stop(f"the CLI named no deployment (not created yet) in {_fmt_s(now - t0)} (limit {_fmt_s(2 * stall)})")
            if now - t0 > timeout:
                raise stop(f"no result within {_fmt_s(timeout)} (deployment {host or 'not created'}, last state {state or 'UNKNOWN'})")
            if not quiet and now - last_note >= 60:
                print(f"  {label}: {_fmt_s(now - t0)} elapsed, deployment {state or 'not reported yet'}", flush=True); last_note = now
    except _DeployStopped:
        raise
    except BaseException:
        # Ctrl-C / SIGTERM (a SystemExit from _on_signal) of provision.py mid-deploy: do not leave a --prod deployment running that could
        # go live after the app is recorded reverted.
        _kill_tree(p)
        if dep_id or host: print("  " + _cancel_deployment(dep_id or host, cwd), flush=True)
        raise
    out = output()
    if p.returncode: raise SystemExit(f"{label} failed after {_fmt_s(time.monotonic() - t0)}:\n" + out.strip()[-1500:])
    return out

# ---- a busy VM is waited out, not crashed into (mold_v1-109) ------------------------------------------
# `npm run build:eve` (vercel build of the eve API, the one build that runs HERE) was SIGKILLed by the
# kernel (exit 137) at load 5.8 with 2GB free, three agents building on the same 4-vCPU box. So: before a
# deploy starts, and again before that build, wait (bounded, with progress naming what is using the box)
# for the load and available memory to come under thresholds; run the build under `nice` with a V8 heap
# ceiling; and treat exit 137 as the machine's fault, not the app's: wait again and retry once.
HEADROOM_LOAD = float(os.environ.get("PROVISION_MAX_LOAD") or (os.cpu_count() or 4))
HEADROOM_MEM_MB = int(os.environ.get("PROVISION_MIN_FREE_MB") or 3072)
HEADROOM_WAIT_S = int(os.environ.get("PROVISION_HEADROOM_WAIT_S") or 900)

def _vm_stat_available_mb(text):
    """Available memory in MB from macOS `vm_stat` output, or None when it cannot be read: free + inactive +
    speculative + purgeable pages, the pages the kernel hands out without swapping (what MemAvailable means
    on Linux)."""
    m = re.search(r"page size of (\d+) bytes", text)
    if not m: return None
    pages = 0
    for key in ("Pages free", "Pages inactive", "Pages speculative", "Pages purgeable"):
        n = re.search(rf"^{key}:\s+(\d+)\.?\s*$", text, re.M)
        if n: pages += int(n.group(1))
    return pages * int(m.group(1)) // (1024 * 1024)

def _machine():
    """(1-minute load, available memory in MB). Memory is MemAvailable from /proc/meminfo on Linux and the
    `vm_stat` equivalent on macOS. None means this OS gave no reading: /proc/meminfo exists only on Linux, and
    reading it as 0 used to make every deploy from a Mac wait out the whole headroom window and then refuse."""
    load1 = os.getloadavg()[0]
    avail = None
    try:
        for l in open("/proc/meminfo"):
            if l.startswith("MemAvailable:"): avail = int(l.split()[1]) // 1024; break
    except OSError:
        if sys.platform == "darwin":
            try: avail = _vm_stat_available_mb(subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=10).stdout)
            except (OSError, subprocess.SubprocessError): pass
    return load1, avail

def _busiest(n=3):
    """The top memory users, for the progress line. Command lines are shortened and scrubbed: another
    process's argv can carry a connection string, and this line is printed."""
    try:
        # Sorted here, not with `--sort=-rss`: that flag is procps (Linux) only, and BSD/macOS `ps` rejects it.
        out = subprocess.run(["ps", "-eo", "rss=,args="], capture_output=True, text=True, timeout=10).stdout
    except Exception: return "unknown"
    procs = [l.strip().partition(" ") for l in out.splitlines() if l.strip()]
    procs = sorted((p for p in procs if p[0].isdigit()), key=lambda p: -int(p[0]))
    rows = []
    for rss, _, args in procs[:n]:
        args = re.sub(r"://[^@\s/]+@", "://***@", args)
        args = re.sub(r"[A-Za-z0-9_\-+/=]{32,}", "…", args)[:70]
        rows.append(f"{args} ({int(rss) // 1024}MB)")
    return "; ".join(rows) or "unknown"

def wait_for_headroom(label, deadline_s=None, probe=_machine, sleep=time.sleep, every=30):
    """Block until load <= HEADROOM_LOAD and available memory >= HEADROOM_MEM_MB, or the deadline passes.
    Returns (ok, 'load X, Y MB available'). Prints a line every `every` seconds while it waits."""
    deadline_s = HEADROOM_WAIT_S if deadline_s is None else deadline_s
    waited = 0
    while True:
        load1, avail = probe()
        # No memory reading on this OS: the load still gates, memory is reported as not measured, never as 0MB.
        mem = f"{avail}MB available (need {HEADROOM_MEM_MB}MB)" if avail is not None else "memory not measured on this OS"
        now = f"load {load1:.1f} (limit {HEADROOM_LOAD:g}), {mem}"
        if load1 <= HEADROOM_LOAD and (avail is None or avail >= HEADROOM_MEM_MB): return True, now
        if waited >= deadline_s: return False, now
        if waited % max(every, 1) == 0:
            print(f"  waiting for the VM before {label}: {now}; {_fmt_s(waited)} of {_fmt_s(deadline_s)}. "
                  f"Busiest: {_busiest()}", flush=True)
        step = min(every, max(deadline_s - waited, 1)); sleep(step); waited += step

def build_out_path(app_id, label):
    """Where a local build's whole output is kept: beside this deploy's log (same name, .<label>.out), secrets hidden."""
    log = os.environ.get("FACTORY_RUN_LOG") or ""
    base = log[:-4] if log.endswith(".log") else os.path.join(AR.runs_dir(ROOT), app_id or "_factory", "deploy",
                                                               time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + f"-{os.getpid()}")
    return f"{base}.{re.sub(r'[^a-z0-9]+', '-', label.lower()).strip('-') or 'build'}.out"

def factory_box_ask(app_id, short, box=None):
    """A local build that this machine cannot fit even with all of its memory and swap (mold_v1-247): the request for a
    bigger factory machine, asked of the operator as an approval (the deploy exits 3 and waits). Returns the text."""
    import vm_capacity, socket
    if box is None:
        try: v = os.statvfs("/"); disk_gb = round(v.f_blocks * v.f_frsize / (1 << 30))
        except OSError: disk_gb = None
        box = {"vcpu": os.cpu_count(), "mem_mb": short.get("total_mb"), "disk_gb": disk_gb, "hostname": socket.gethostname()}
    box["plan"] = vm_capacity.current_plan(box)
    plan, resizable, _ = vm_capacity.choose(box, ["memory"])
    cur = box.get("plan")
    numbers = (f"it needs {short.get('need_mb')} MB of memory ({short.get('floor_mb')} MB at the very least), and the most this machine can give it, "
               f"counting all {short.get('total_mb')} MB of its memory and its swap, is {short.get('most_mb')} MB")
    if not plan or not resizable:
        return (f"The factory's own machine is too small to build {app_id}: {numbers}. No DigitalOcean size in the factory's table that a resize "
                f"reaches fits; this needs a different machine, planned first. Nothing was deployed.")
    ask = "\n".join([
        f"I need you to move the factory's own machine to a bigger size on DigitalOcean. It is too small to build {app_id}: {numbers}.",
        "",
        f"The size: {vm_capacity.plan_label(plan)}" + (f" (today it is ${cur['price']} a month)" if cur else "") + ". The Resize page shows the exact price before you confirm.",
        "It takes about 10 minutes. This machine is off for about 5 of them, so this chat and anything running here stop and come back after.",
        "",
        "1. Open https://cloud.digitalocean.com/droplets and sign in.",
        f"2. Click the server named `{box.get('hostname') or 'the factory machine'}`.",
        "3. At the top right, click the switch that says \"ON\", then click \"Turn off\" to confirm. Wait until the switch says \"OFF\" (about a minute).",
        "4. In the menu on the left, click \"Resize\".",
        "5. Choose \"CPU and RAM only\".",
        f"6. Under the plans, click \"{plan['family']}\"" + (f", then \"{plan['kind']}\"" if plan["kind"] else "") +
        f", then click the box that shows {plan['vcpu']} CPUs and {plan['mem_gb']} GB memory (about ${plan['price']} a month; check the price it shows before the next step).",
        "7. Click the \"Resize Droplet\" button at the bottom and wait until it finishes (a few minutes).",
        "8. Click the switch at the top right again so it says \"ON\".",
        "9. Open the chat again and write:",
        "",
        "```",
        "resized",
        "```",
        "",
        f"What happens next: the factory runs the deploy of {app_id} again, and sizes every build to the new machine by itself.",
        "Nothing on the machine is erased. \"CPU and RAM only\" keeps the disk as it is, so it can go back to the smaller size later. DigitalOcean bills the new price from the resize on.",
    ])
    AR.need("approval", "a bigger factory machine", ask)
    return ask

def heavy_build(cmd, cwd, label, env=None, wait=wait_for_headroom, runner=None, timeout=None, step="eve", produces=(), who=None,
                out_file=None, **fit):
    """Run a build that can exhaust this VM (mold_v1-109, mold_v1-232, mold_v1-247): after waiting for the load to drop,
    one heavy build at a time on this machine, sized by lib/buildfit.py to the memory and CPUs free right now and to the
    app (V8's heap, Next's workers, the native thread pools), at a low CPU and IO priority, waited for when memory is
    short, with swap for what is missing, and retried once tight if the kernel killed it or one of its processes.
    `produces` (paths under cwd) is what the build is for: a build that exits 0 without it has FAILED. On a failure the
    last lines of the build's own output are printed (secrets hidden) and the whole of it is kept in `out_file`.
    Returns a CompletedProcess whose exit is never 0 for a build that did not finish; when even the step's smallest
    settings cannot fit, it is buildfit.CAPACITY_RC and stderr says what was measured (and, when the machine itself is
    too small, asks for a bigger one). `fit` passes buildfit.run's stand-ins (probe, kills, sleep, swap, watch, lock)."""
    runner = runner or (lambda c, e: vrun(c, shell=True, cwd=cwd, env=e, timeout=timeout or BUILD_TIMEOUT_S, what=label))
    who = who or os.path.basename(os.path.normpath(cwd or "")) or label
    ok, now = wait(label)
    if not ok: print(f"  WARNING: building anyway, the VM is still busy after the wait ({now})", flush=True)
    got, said = {}, []
    def one(argv, e, _cwd):
        got["r"] = r = runner(shlex.join(argv), e)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    def say(line): said.append(line); print("  " + line, flush=True)
    rc = buildfit.run(step, ["bash", "-c", cmd], label=label, env=dict(os.environ if env is None else env), runner=one, say=say, cwd=cwd,
                      produces=produces, who=who, out_file=out_file, hide=lambda t: AR.scrub(buildfit.redact(t)), **fit)
    kept = f" The build's whole output: {out_file}." if out_file and os.path.exists(out_file) else ""
    if rc == buildfit.CAPACITY_RC:
        short = buildfit.parse_short("\n".join(said))
        if buildfit.too_small(short):
            ask = factory_box_ask(who, short)
            return subprocess.CompletedProcess(cmd, rc, "\n".join(said), f"{label} cannot run on this machine: {buildfit.short_words(short)} "
                                               f"Nothing was deployed.{kept}\n\n{ask}")
        if not got or not (short or {}).get("killed"):
            why = buildfit.short_words(short) if short else "\n".join(said)[-600:]
            return subprocess.CompletedProcess(cmd, rc, "\n".join(said), f"{label} could not run on this machine: {why} Nothing was deployed. "
                                               "This is the factory's own machine being too busy or too small, not the app: run the deploy again when it is quieter.")
        r = got["r"]                                                 # killed twice, the second time tight
        return subprocess.CompletedProcess(r.args, rc, r.stdout, (r.stderr or "") + f"\n{label} was killed for lack of memory twice, the second "
                                           f"time at its smallest settings: the machine, not the app. {buildfit.short_words(short) if short else ''} "
                                           f"Run the deploy again when the VM is quieter.{kept}")
    if not got:                                                      # never started (another app's build held the machine past the wait)
        return subprocess.CompletedProcess(cmd, rc or 1, "\n".join(said), "\n".join(l for l in said if "was not started" in l) or f"{label} was not started")
    r = got["r"]
    if rc != r.returncode:       # the build tool's own exit hid it (exit 0 with no product, or after a child was killed)
        why = "\n".join(l for l in said if "FAILED" in l) or f"{label} did not finish (buildfit exit {rc})"
        return subprocess.CompletedProcess(r.args, rc or 1, r.stdout, (r.stderr or "") + f"\n{why}{kept}")
    if rc and kept: return subprocess.CompletedProcess(r.args, rc, r.stdout, (r.stderr or "") + "\n" + kept.strip())
    return r

def vercel_env_names(cwd, project):
    out = sh(f"NO_COLOR=1 FORCE_COLOR=0 vercel env ls production --project {project} 2>/dev/null", cwd=cwd, check=False)
    # Strip ANSI anyway: under FORCE_COLOR the CLI wraps each name in bold codes, whose trailing 'm' made
    # isupper() false for EVERY name, so a project with all its secrets set read as "0 present" (2026-09-19).
    out = re.sub(r"\x1b\[[0-9;]*m", "", out)
    return {l.split()[0] for l in out.splitlines() if l.strip() and l.split()[0].isupper()}

GENERATED = {  # app-internal secrets the factory may mint itself (never external credentials)
  "CRON_SECRET": "openssl rand -hex 32",
  "OPS_SECRETS_KEY": "openssl rand -hex 32",
}
REDACTED = "[SENSITIVE]"   # what `vercel env pull` writes for a write-only variable
def _env_api(project, path, method, body, cwd):
    """Vercel API call with the body on stdin, so secret values never reach argv or a file."""
    return vrun(["vercel", "api", path, "-X", method, "--input", "-", "--raw"], cwd=cwd,
                          input=json.dumps(body), capture_output=True, text=True)

def _env_entries(project, cwd):
    r = vrun(f"vercel api /v9/projects/{project}/env --raw", shell=True, cwd=cwd, capture_output=True, text=True)
    try: return json.loads(r.stdout).get("envs", [])
    except Exception: return []

def _set_env(name, value, cwd, project=None):
    """Create or replace a production value, as `encrypted`.

    Two platform behaviours force this shape. A variable the CLI's `env add` creates is `sensitive`:
    write-only, so `env pull` returns the literal [SENSITIVE] and any later copy of it is garbage.
    And PATCHing a sensitive entry succeeds while changing nothing, which once left DATABASE_URL and
    TASK_WORKFLOW_SERVICE_URL pointing at the wrong place through an entire deploy. Encrypted entries
    can be read back, so a later run can verify them."""
    if value is None or value == "" or value == REDACTED:
        sys.exit(f"refusing to write {name} on {project}: value is empty or redacted")
    project = project or load(os.path.join(cwd, ".vercel/project.json"))["projectId"]
    vrun(f"vercel env rm {name} production --project {project} --yes", shell=True, cwd=cwd, capture_output=True, text=True)   # API DELETE refuses without a confirmation flag
    r = _env_api(project, f"/v10/projects/{project}/env", "POST", {"key": name, "value": value, "type": "encrypted", "target": ["production"]}, cwd)
    if '"error"' in r.stdout or r.returncode: sys.exit(f"could not set {name} on {project}: {(r.stdout + r.stderr).replace(value, '<hidden>').strip()[-200:]}")
    got = [e for e in _env_entries(project, cwd) if e.get("key") == name and "production" in (e.get("target") or [])]
    if not got: sys.exit(f"could not set {name} on {project}: it is absent on readback")
    if any(e.get("type") == "sensitive" for e in got):
        sys.exit(f"could not set {name} on {project}: stored as `sensitive`, so it can never be read back. "
                 "Turn off Team Settings -> Environment Variables -> Sensitive Environment Variables, then rerun.")

def _add_env(name, value, cwd, project):
    """Set only when absent (mints and derived defaults)."""
    if name in vercel_env_names(cwd, project): return
    _set_env(name, value, cwd, project=project)

# The env var whose presence means "this app already has a database".
# This used to be the literal "SUPABASE_URL" for every app — a name that appears NOWHERE in the mold
# codebase (grep over ts/tsx/mjs/js finds nothing), yet intake wrote it into secrets_derived and
# main() blocked the deploy on it. A non-Supabase app could therefore never satisfy the gate and
# could never deploy. The sentinel is now whatever that provider actually injects.
DB_SENTINEL = {"supabase": "SUPABASE_URL", "neon": "DATABASE_URL_UNPOOLED",
               "rds": "DATABASE_URL", "self_hosted": "POSTGRES_ADMIN_URL"}
# THE ADMIN URL IS THE ONE THE APP'S STATE NAMES, AND NO OTHER. This used to be a chain that preferred
# Supabase's name over Neon's over self-hosted's; a project migrating providers keeps the old provider's
# variables around, and the chain then did every deploy's schema push, bootstrap and coverage on the
# RETIRED database while the isolation proof ran against the new, empty one — four times, on
# 2026-09-13, each failing "password authentication failed" for a role that never existed there.
# main() narrows this to datastores.postgres.admin_url_ref (or the provider's own name) before any
# writer runs; an absent value fails closed as "no usable admin database URL" rather than borrowing.
PROVIDER_ADMIN = {"supabase": "SUPABASE_POSTGRES_URL_NON_POOLING", "neon": "DATABASE_URL_UNPOOLED", "self_hosted": "POSTGRES_ADMIN_URL", "rds": "POSTGRES_ADMIN_URL"}
ADMIN_KEYS = tuple(PROVIDER_ADMIN.values())   # narrowed to ONE name in main(); this default only serves callers that never reach main()

def admin_url(vals):
    """The URL that owns the schema, whichever provider named it.

    DATABASE_URL is deliberately last: after bootstrap_database it is app_rw, which owns no table and
    cannot run DDL. Two copies of this chain used to be hardcoded (run_migrations, deploy_vercel) and
    both knew only Supabase's name for it."""
    return next((vals[k] for k in ADMIN_KEYS if vals.get(k)), "")

def _link_dir(project, mold_dir):
    """A throwaway directory linked to `project`, for CLI commands that act on 'the current project'.
    The mold directory is shared by every agent and is linked to a DIFFERENT app; relinking it would
    point another step at the wrong project, and `vercel integration add` has no --project flag."""
    meta = _project_meta(project, mold_dir)
    if not meta.get("id"): return None
    d = tempfile.mkdtemp(prefix="vercel-link-"); os.makedirs(os.path.join(d, ".vercel"))
    json.dump({"projectId": meta["id"], "orgId": meta.get("accountId"), "projectName": project},
              open(os.path.join(d, ".vercel/project.json"), "w"))
    return d

def name_prefix(app_id, infra):
    """The word put in front of a taken project name: infrastructure.vercel.name_prefix, else the app's customer."""
    v = (infra or {}).get("vercel") or {}
    if v.get("name_prefix"): return v["name_prefix"]
    try: cust = load(os.path.join(ST, "application", app_id, "application.json")).get("customer_id")
    except Exception: cust = None
    return cust if cust and cust not in ("internal",) else None

def choose_project_base(app_id, proj, infra, mold_dir, api=None, probe=None):
    """(base, note) for three projects that do not exist yet: `proj` when <proj>, <proj>-api and <proj>-workflow are
    free on vercel.app and in this team, else the first free alternative (lib/vercel_addr.py alternatives). Read-only.
    (None, why) when no name is free."""
    api = api or _addr_api(mold_dir, infra); probe = probe or _addr_probe()
    alts = vercel_addr.alternatives(proj, prefix=name_prefix(app_id, infra), team=(infra.get("vercel") or {}).get("team"))
    base, report = vercel_addr.free_base(api, probe, proj, alts)
    taken = "; ".join(w for b_, why in report if b_ == proj for w in why)
    if base == proj: return base, ""
    if base: return base, f"{taken}, so the projects are named {base}, {base}-api, {base}-workflow"
    return None, "no free name: " + " | ".join(f"{b_}: {'; '.join(why)}" for b_, why in report)

def ensure_projects(proj, mold_dir, infra=None, app_id=None):
    """Create this app's three Vercel projects before anything writes to them. Returns the base name they have.

    deploy_vercel's first act is _set_env(..., project=f'{proj}-api'), and the API answers 404 for a
    project that does not exist — so a first deploy of a NEW app could never start. The two projects
    that exist today were created by other means, which is why nobody had hit this.

    mold_v1-239: a *.vercel.app name is global across Vercel accounts. When none of the three exists yet and
    <proj>.vercel.app (or -api / -workflow) is someone else's, the three are created under the first free name
    instead, recorded in infrastructure.json (vercel.project, vercel.name_history) before anything else is written."""
    missing = [p for p in (proj, f"{proj}-api", f"{proj}-workflow") if not _project_meta(p, mold_dir).get("id")]
    if len(missing) == 3 and infra is not None:
        base, note = choose_project_base(app_id, proj, infra, mold_dir)
        if not base: sys.exit(f"refusing to create {proj}'s projects: {note}. Set infrastructure.json vercel.project to a free name and rerun. Nothing was created.")
        if base != proj:
            print(f"  {note}")
            infra["vercel"].setdefault("name_history", []).append({"at": NOW, "from": proj, "to": base, "why": note[:300]})
            infra["vercel"]["project"] = base; proj = base
            if app_id: save(os.path.join(ST, "application", app_id, "infrastructure.json"), infra)
    elif missing and len(missing) < 3:
        print(f"  NOTE: {', '.join(missing)} are created next to existing projects; if a name is taken on vercel.app, "
              f"Vercel names the address itself and the deploy reads it back")
    for p in (proj, f"{proj}-api", f"{proj}-workflow"):
        if _project_meta(p, mold_dir).get("id"): continue
        r = vrun(f"vercel project add {p}", shell=True, cwd=mold_dir, capture_output=True, text=True)
        if not _project_meta(p, mold_dir).get("id"):
            sys.exit(f"could not create the Vercel project {p}: " + (r.stdout + r.stderr).strip()[-200:])
        print(f"  created Vercel project {p}")
        # `project add` runs inside the factory checkout and the CLI may auto-connect the new project to
        # that repo; every push would then build the factory root as this app. Unlink it in the same
        # breath it was created, not after the first deploy.
        disconnect_git(p, mold_dir)
    return proj

def _neon_spares(mold_dir):
    """Every Neon resource on this team that is available and attached to no project."""
    r = vrun("vercel integration list --all --json", shell=True, cwd=mold_dir, capture_output=True, text=True)
    try: res = json.loads(r.stdout[r.stdout.index("{"):]).get("resources", [])
    except Exception: res = []
    return [x["name"] for x in res if x.get("product") == "Neon" and x.get("status") == "available" and not x.get("projects")]

def _db_stat(mold_dir, proj, key="DATABASE_URL_UNPOOLED", environment="production"):
    """{tables, policies, size} of the database a project's env points at, or None."""
    vals = pull_env(mold_dir, proj, environment=environment, required=False)
    url = vals.get(key) or vals.get("DATABASE_URL")
    if not url: return None
    r = _node_lib(os.path.join(ROOT, ".claude/scripts/lib/db-tables.mjs"), {"DB_URL": url}, mold_dir)
    try: return json.loads((r.stdout.strip().splitlines() or ["{}"])[-1])
    except Exception: return None

def _scratch_project(mold_dir):
    """A throwaway Vercel project with no deployment, no domain and no traffic, whose only job is to
    hold a candidate database's connection string long enough to LOOK at it. Returns its name or None."""
    name = f"sf-neon-inspect-{os.urandom(4).hex()}"
    r = vrun(f"vercel project add {name}", shell=True, cwd=mold_dir, capture_output=True, text=True)
    if _project_meta(name, mold_dir).get("id"): return name
    print("  could not create a temporary inspection project: " + _cli_err(r.stdout + r.stderr)[:160]); return None

SCRATCH_RE = re.compile(r"^sf-neon-inspect-[0-9a-f]{8}$")   # exactly what _scratch_project mints, nothing else
SCRATCH_STALE_S = 30 * 60   # a probe takes seconds; anything this old is a leak, not a run in flight
def _project_gone(project, mold_dir):
    """True ONLY when Vercel says the project does not exist. A lookup that fails for any other reason
    (no network, an expired token -> `Not authorized (403)`, a rate limit) returns False, so the caller
    treats "unknown" as "still there" and says so, rather than reading a blind spot as a deletion."""
    r = vrun(f"vercel api /v9/projects/{project} --raw", shell=True, cwd=mold_dir, capture_output=True, text=True)
    if r.returncode == 0:
        try:
            if json.loads(r.stdout).get("id"): return False
        except Exception: pass
    # The 404 form only. A bare "not found" also matches `/bin/sh: vercel: not found` (no CLI on PATH)
    # and `command not found`, and the measured result of those was True — "deleted" read off a shell
    # error. Vercel's own answer is `Error: Project not found. (404)`; unknown stays "still there".
    return "not found. (404)" in (r.stdout + r.stderr).lower()

def _rm_scratch_project(name, mold_dir):
    """Remove it — and SAY SO if it survives. A leftover inspection project is a leftover database URL.

    Vercel CLI 59.11.7 offers no unattended `project rm`: `--yes` is "unknown or unexpected option",
    `--non-interactive` still prints the `Are you sure? (y/N)` prompt and waits, and piping `yes` into
    it re-asks the question forever on a non-tty. The REST call is refused too unless it is told the
    confirmation was deliberate — `--dangerously-skip-permissions` is Vercel's name for that flag on
    `vercel api`, and it is the ONE deletion that works from a subprocess (measured: a project created
    and deleted this way is gone from `vercel project ls` in the same run). Deleted by name, then by id
    if the name lookup and the delete disagree. Returns True only on a confirmed 404 afterwards: a
    lookup that merely FAILED is not a deletion, and the operator gets the dashboard note instead."""
    for ref in (name, _project_meta(name, mold_dir).get("id") or name):
        vrun(f"vercel api /v9/projects/{ref} -X DELETE --raw --dangerously-skip-permissions",
                       shell=True, cwd=mold_dir, capture_output=True, text=True)
        if _project_gone(name, mold_dir): return True
    print(f"  NOTE: the temporary inspection project {name} could not be confirmed deleted. Check the Vercel "
          f"dashboard (Projects -> {name} -> Settings -> Delete); it holds a database URL and nothing else.")
    return False

def _sweep_scratch_projects(mold_dir):
    """Delete STALE sf-neon-inspect-* projects on the team BEFORE creating another.

    A probe that dies between `project add` and `_rm_scratch_project` (Ctrl-C, OOM, a CLI that could
    not delete — mold_v1-042) leaves a project holding a database URL. Each run pays that debt first,
    so a leak lasts one run, not forever. Only names this file mints (SCRATCH_RE) are touched, and
    only ones older than SCRATCH_STALE_S: this factory fans provisioning out to parallel agents, and a
    sweep that took every match would delete a concurrent run's project mid-probe — with a Neon
    resource still connected to it, and that run then buying a fresh database it did not need. A
    project whose age cannot be read is left alone for the same reason: unknown is not stale."""
    r = vrun('vercel api "/v9/projects?search=sf-neon-inspect-&limit=100" --raw',
                       shell=True, cwd=mold_dir, capture_output=True, text=True)
    try: projects = json.loads(r.stdout).get("projects", [])
    except Exception: projects = []
    now_ms = datetime.datetime.now(datetime.timezone.utc).timestamp() * 1000
    for p in projects:
        n, created = p.get("name", ""), p.get("createdAt")
        if not SCRATCH_RE.match(n) or not isinstance(created, (int, float)): continue
        age = (now_ms - created) / 1000
        if age < SCRATCH_STALE_S:
            print(f"  leaving the inspection project {n} alone: {int(age)}s old, another run may still be using it"); continue
        print(f"  removing the leftover inspection project {n} from an earlier run ({int(age // 60)} min old)")
        _rm_scratch_project(n, mold_dir)

def _neon_probe(name, mold_dir):
    """Is this Neon resource EMPTY? Answered with the app's own project connected to NOTHING.

    Vercel publishes no connection string for a resource attached to no project — `vercel
    integration-resource inspect <name>` returns status, plan and a dashboard link and no credential —
    so the only way to see inside a candidate is to connect it somewhere. It must not be somewhere that
    matters. This connects it to a project created for the purpose, on `development` ONLY (never any
    production environment, and never the app's), reads the table count, disconnects, and deletes the
    project whatever happens. Returns (stat or None, reason)."""
    scratch = _scratch_project(mold_dir)
    if not scratch: return None, "no temporary project to inspect it in"
    try:
        c = vrun(f"vercel integration-resource connect {name} {scratch} -e development --yes",
                           shell=True, cwd=mold_dir, capture_output=True, text=True)
        if c.returncode: return None, _cli_err(c.stdout + c.stderr)[:160]
        try:
            st = _db_stat(mold_dir, scratch, environment="development")
            return st, ("" if st else "connecting it injected no database URL")
        finally:
            vrun(f"vercel integration-resource disconnect {name} {scratch} --yes",
                           shell=True, cwd=mold_dir, capture_output=True, text=True)
    finally:
        _rm_scratch_project(scratch, mold_dir)

def adopt_or_create_neon(app_id, mold_dir, infra, proj):
    """A free Postgres for this app, with no checkout page.

    Vercel keeps a Marketplace resource on its plan whether or not a project uses it, so the cheapest
    database is one the team already owns and nothing is attached to. Adopt that first; only ask the
    Marketplace for a new one when there is none. This is the whole reason a second app is free:
    Supabase's free tier is exhausted, Neon's is not.

    UNATTACHED IS NOT EMPTY. The first spare on this team held 15 MB and 54 tables of an older copy of
    this very schema; pushing onto it made drizzle-kit ask an interactive rename question and abort.
    `scope: fresh` means fresh, so a candidate is INSPECTED before it is adopted.

    INSPECT FIRST, CONNECT SECOND. That inspection used to run on the app's OWN project: connect with
    -e production -e preview -e development, pull the env, count the tables, disconnect if it turned
    out to hold data. Between those two steps a DATABASE_URL for a stranger's database sat in the
    production environment of a project that may already be serving traffic, and any build started in
    that window — a redeploy, a cron, another agent — would have picked it up. Worse, every failure
    after the connect (the CLI dies, the table read fails, the run is interrupted, the "not empty"
    exit on the create path) left the resource attached. The app's project is now connected to exactly
    one thing: a database already proven empty. Everything before that happens in a project created
    for the inspection and deleted after it."""
    def clear_stale_db_env():
        """Vercel refuses to connect a Marketplace database over an existing DATABASE_URL — and this
        function only runs when no Neon is attached, so any DATABASE_URL here is a leftover of a database
        this app no longer uses (the replica's was the Supabase-era superuser URL, task mold_v1-026). The
        deploy rewrites DATABASE_URL after the isolation proof anyway; clearing it first is the only way
        the connect can succeed. Measured 2026-09-13: both an adoption and a fresh provision were refused
        with "env var DATABASE_URL already exists on project", and the fall-through then provisioned a
        second resource with the same name."""
        for key in ("DATABASE_URL", "DATABASE_URL_UNPOOLED"):
            for env_ in ("production", "preview", "development"):
                vrun(f"vercel env rm {key} {env_} --project {proj} --yes", shell=True, cwd=mold_dir,
                               capture_output=True, text=True)
        print(f"  cleared the stale DATABASE_URL on {proj} (a leftover of a database this app no longer uses)")

    def attach(name):
        """Connect a database already PROVEN empty to the app's project, and confirm what landed.
        Anything unexpected disconnects again: the failure path leaves nothing attached."""
        clear_stale_db_env()
        c = vrun(f"vercel integration-resource connect {name} {proj} -e production -e preview -e development --yes",
                           shell=True, cwd=mold_dir, capture_output=True, text=True)
        if c.returncode:
            err = _cli_err(c.stdout + c.stderr)
            print("  could not connect it: " + err[:160])
            if "already exists on project" in err:
                # The project, not the resource, is what refused. Provisioning another resource would
                # be refused the same way and leave a duplicate behind (it did, once).
                sys.exit(f"{proj} still refuses a database connection ({err[:120]}). Nothing was provisioned. "
                         f"Remove the conflicting variable in the Vercel dashboard (Settings -> Environment "
                         f"Variables on {proj}) and rerun: python3 .claude/scripts/provision.py {app_id} --deploy")
            return False
        st = _db_stat(mold_dir, proj)
        if st and st.get("tables") == 0:
            infra.setdefault("datastores", {})["neon_resource"] = name; return True
        print(f"  {name} is not usable on {proj} after connecting "
              f"({(st or {}).get('tables', 'no database URL was injected')}); disconnecting it again")
        vrun(f"vercel integration-resource disconnect {name} {proj} --yes",
                       shell=True, cwd=mold_dir, capture_output=True, text=True)
        return False

    _sweep_scratch_projects(mold_dir)
    for name in _neon_spares(mold_dir):
        print(f"inspecting the free Neon database '{name}' (attached to no project) ...")
        st, why = _neon_probe(name, mold_dir)
        if st is None:
            print(f"  could not read it: {why} — leaving it alone ({proj} was not connected to it)"); continue
        if st.get("tables"):
            print(f"  {name} already holds {st['tables']} table(s) ({st.get('size','?')}) — not overwriting it; "
                  f"{proj} was never connected to it"); continue
        print(f"  {name} is empty; connecting it to {proj}")
        if attach(name):
            print(f"  adopted {name}: empty database, free plan, no checkout"); return
    print(f"provisioning a fresh Neon database '{app_id}' via Vercel Marketplace (Free plan) ...")
    urls = os.path.expanduser("~/.factory-open-urls"); open(urls, "w").close()   # the xdg-open shim (infra/vm/provision.sh) records links a CLI tried to open
    res_name = app_id.replace("_", "-")                                          # resource names are dns-ish
    # Created INTO the inspection project, not into the app's. `integration add` connects the new
    # resource to the project linked in its cwd, and a resource the Marketplace hands back is not
    # automatically empty either (a re-used name, a restored branch) — it gets the same read as a spare.
    scratch = _scratch_project(mold_dir)
    if not scratch:
        sys.exit(f"could not create a temporary Vercel project to provision {res_name} into, so nothing was "
                 f"provisioned and {proj} was not touched.\n  Run: python3 .claude/scripts/provision.py {app_id} --check")
    d = _link_dir(scratch, mold_dir)
    try:
        if not d: sys.exit(f"the temporary project {scratch} could not be linked; nothing was provisioned.")
        r = vrun(f"vercel integration add neon -n {res_name} --no-claim --no-env-pull -e development --cwd {d}",
                           shell=True, cwd=mold_dir, capture_output=True, text=True)
        out = r.stdout + r.stderr; link_ = next((l.strip() for l in open(urls) if l.strip()), None)
        if "Additional setup required" in out or link_:
            sys.exit("ONE-TIME STEP: open this link in a browser, accept the Neon FREE plan for this project, then run the same command again:\n  "
                     + (link_ or f"https://vercel.com/{infra['vercel']['team']}/~/integrations/checkout/neon?productSlug=neon&defaultResourceName={res_name}&source=cli&projectSlug={proj}"))
        if r.returncode:
            msg = [l for l in out.splitlines() if l.strip() and not l.lstrip().startswith("at ")]
            sys.exit("neon provisioning failed: " + " | ".join(msg[-3:]))
        print("  " + next((l for l in out.splitlines() if "provisioned" in l), "provisioned").strip()[:160])
        vrun(f"vercel integration-resource connect {res_name} {scratch} -e development --yes",
                       shell=True, cwd=mold_dir, capture_output=True, text=True)   # explicit: `add` connects via its cwd
        st = _db_stat(mold_dir, scratch, environment="development")
        vrun(f"vercel integration-resource disconnect {res_name} {scratch} --yes",
                       shell=True, cwd=mold_dir, capture_output=True, text=True)
    finally:
        if d: shutil.rmtree(d, ignore_errors=True)
        _rm_scratch_project(scratch, mold_dir)
    if not st:
        sys.exit(f"the new Neon resource {res_name} produced no database URL, so nothing could check whether it is "
                 f"empty and it was NOT connected to {proj}. Connect it in the Vercel dashboard "
                 f"(Storage -> {res_name} -> Connect Project -> {proj}) and rerun: "
                 f"python3 .claude/scripts/provision.py {app_id} --check")
    if st.get("tables"):
        sys.exit(f"the new Neon database {res_name} is not empty ({st['tables']} tables) — refusing to write over "
                 f"it. Nothing was connected to {proj}. Delete that resource in the Vercel dashboard "
                 f"(Storage -> {res_name} -> Delete) and rerun: python3 .claude/scripts/provision.py {app_id} --check")
    if not attach(res_name):
        sys.exit(f"{res_name} is empty but could not be connected to {proj}. Connect it in the Vercel dashboard "
                 f"(Storage -> {res_name} -> Connect Project -> {proj}) and rerun.")
    print(f"  provisioned {res_name}: empty database, free plan, connected to {proj}")

def _blob_store(name, mold_dir):
    """The team's Blob store of this name, with the projects it is connected to, or None."""
    r = vrun("vercel api /v1/storage/stores --raw", shell=True, cwd=mold_dir, capture_output=True, text=True)
    try: st = json.loads(r.stdout).get("stores", [])
    except Exception: st = []
    return next((x for x in st if x.get("type") == "blob" and x.get("name") == name), None)

def _connect_store(store_id, project_id, mold_dir):
    """Attach an existing store to a project, which is what injects its token into that project's env.
    Same endpoint the CLI's own create path uses (connectResourceToProject in the Vercel CLI)."""
    return vrun(["vercel", "api", f"/v1/storage/stores/{store_id}/connections", "-X", "POST", "--input", "-", "--raw"],
                          cwd=mold_dir, capture_output=True, text=True,
                          input=json.dumps({"envVarEnvironments": ["production", "preview", "development"],
                                            "projectId": project_id, "type": "integration"}))

def _cli_err(out):
    """The line a human needs out of a CLI transcript: its `Error:` line, else the last thing it said."""
    return next((l.strip() for l in out.splitlines() if l.strip().startswith("Error")),
                (out.strip().splitlines() or ["the CLI reported nothing"])[-1].strip())

def ensure_blob_store(app_id, mold_dir, infra, proj):
    """A private Blob store CONNECTED TO THIS APP'S PROJECT — the connection is what injects
    BLOB_READ_WRITE_TOKEN, and nothing else in the factory can supply that name.

    `vercel blob create-store` attaches the new store to the project linked in its WORKING DIRECTORY.
    This ran in the mold directory, which is linked to a different app, so the store was created
    attached to nothing, the app's project never received BLOB_READ_WRITE_TOKEN, and --deploy refused
    for ever on a derived secret that no command could produce — the same dead end as the phantom
    SUPABASE_URL gate, one function away from the fix Neon already uses. So: run it in a throwaway link
    dir of THIS app's project, and never leave the run unverified.

    Re-running is idempotent: a second create answers `A blob store named "x" already exists. (409)`
    and still EXITS 0, so the returncode says nothing — the store is looked up by name and connected."""
    name = app_id.replace("_", "-")
    print(f"creating Vercel Blob store '{name}' and connecting it to {proj} ...")
    meta = _project_meta(proj, mold_dir)
    if not meta.get("id"): sys.exit(f"the Vercel project {proj} does not exist yet; rerun --check")
    d = _link_dir(proj, mold_dir)
    try:
        r = vrun(f"vercel blob create-store {name} --access private -e production -e preview -e development --yes --cwd {d}",
                           shell=True, cwd=mold_dir, capture_output=True, text=True)
        out = r.stdout + r.stderr
    finally:
        shutil.rmtree(d, ignore_errors=True)   # `create-store` pulls env into its cwd; it must not be the mold
    if "already exists" in out:
        st = _blob_store(name, mold_dir)
        if not st: sys.exit(f"a Blob store named {name} exists on this team but could not be read back; delete it in the dashboard and rerun")
        # `projectId` is the project; `id` on a connection entry is the connection's own id, not the project's
        if any(c.get("projectId") == meta["id"] for c in (st.get("projectsMetadata") or [])):
            print(f"  {name} was already connected to {proj}")
        else:
            c = _connect_store(st["id"], meta["id"], mold_dir)
            bad = '"error"' in c.stdout or c.returncode
            print("  " + (_cli_err(c.stdout + c.stderr)[:160] if bad else f"connected the existing store {name} to {proj}"))
    elif "Success" in out: print("  " + next((l.strip() for l in out.splitlines() if "created" in l.lower()), "created")[:160])
    else: print("  " + _cli_err(out)[:160])                    # neither created nor pre-existing
    infra.setdefault("datastores", {})["blob_store"] = name
    if "BLOB_READ_WRITE_TOKEN" not in vercel_env_names(mold_dir, proj):
        st = _blob_store(name, mold_dir)
        if not st:
            sys.exit(f"could not create the Blob store {name}: {_cli_err(out)[:200]}\n"
                     f"Fix that and rerun: python3 .claude/scripts/provision.py {app_id} --check")
        sys.exit(f"the Blob store {name} exists but {proj} still has no BLOB_READ_WRITE_TOKEN. Run this one command, then rerun:\n"
                 f"  vercel api /v1/storage/stores/{(st or {}).get('id','<store id>')}/connections -X POST --raw "
                 f"""--input - <<< '{{"envVarEnvironments":["production","preview","development"],"projectId":"{meta['id']}","type":"integration"}}'""")
    print(f"  BLOB_READ_WRITE_TOKEN injected into {proj}")

def mint_jwt_pair():
    """The app's ES256 sign-in key pair (lib/auth-session.ts), as (private, public): base64 of PKCS8 / SPKI PEM.
    ONE generator for both stores: provision_datastores writes it to the Vercel env, verify_db to
    infra/vm/apps/<app_id>/.env, so lib/session.py can sign a session for a vm app the same way it does
    for a vercel one (mold_v1-040). Never printed; the values go straight to the store."""
    js = ("const{generateKeyPairSync}=require('crypto');const{publicKey:a,privateKey:b}=generateKeyPairSync('ec',{namedCurve:'P-256'});"
          "console.log(Buffer.from(b.export({type:'pkcs8',format:'pem'})).toString('base64'));console.log(Buffer.from(a.export({type:'spki',format:'pem'})).toString('base64'))")
    priv, pub = subprocess.check_output(["node", "-e", js], text=True).split()
    return priv, pub

def mint_vapid_pair():
    """The app's Web Push (VAPID) key pair, as (public, private): base64url of the 65-byte uncompressed P-256
    point and of the 32-byte private scalar, the shapes agent/lib/web-push.ts reads. Minted ONCE per app and
    kept: a new pair orphans every device already subscribed. Never printed; the values go straight to the store."""
    js = ("const{createECDH}=require('crypto');const e=createECDH('prime256v1');e.generateKeys();"
          "console.log(e.getPublicKey().toString('base64url'));console.log(e.getPrivateKey().toString('base64url'))")
    pub, priv = subprocess.check_output(["node", "-e", js], text=True).split()
    return pub, priv

def owner_email(app_id):
    """The first workspace owner's email in the app's state: the contact push services may use (VAPID_SUBJECT)."""
    try: app = json.load(open(os.path.join(ROOT, "state/application", app_id, "application.json")))
    except Exception: return None
    stack = [app]
    while stack:
        x = stack.pop()
        if isinstance(x, dict):
            if x.get("role") == "owner" and "@" in str(x.get("email", "")): return x["email"]
            stack.extend(x.values())
        elif isinstance(x, list): stack.extend(x)
    return None

# ---- ADDRESSES: read from Vercel and verified as ours, never derived from a project name (mold_v1-239) -------------------
# A *.vercel.app name is global across every Vercel account. This file used to assume a project named X answers at
# https://X.vercel.app (stable_url). On 2026-10-12 example-compliance.vercel.app and example-compliance-api.vercel.app were
# someone else's: Vercel had given our projects example-compliance-neon / example-compliance-api-ten instead, the health checks
# read the stranger's site, WEB_ORIGIN and NEXT_PUBLIC_EVE_API_URL were written with the stranger's address, and had
# health passed the smoke test would have sent the operator's session there. Now every address is read back from
# Vercel (the project's domains on the deployment's alias list, lib/vercel_addr.py) and every request that carries a
# credential asks vercel_addr.guard_app first.
ADDRESS_WAIT_S = float(os.environ.get("PROVISION_ADDRESS_WAIT_S") or 90)    # Vercel assigns aliases just after READY
ADDRESS_POLL_S = float(os.environ.get("PROVISION_ADDRESS_POLL_S") or 5)

def _addr_api(mold_dir, infra=None):
    team = ((infra or {}).get("vercel") or {}).get("team") or None
    return vercel_addr.cli_api(cwd=mold_dir, scope=team)

def _addr_probe():
    return vercel_addr.curl_probe()

def _deployed_address(project, cli_output, mold_dir, infra):
    """The production address of `project` after `vercel deploy --prod` printed `cli_output`: the deployment it made
    (a host in the output that Vercel's deployment record files under THIS project), then that deployment's aliases
    that are also the project's own domains. Polls briefly while Vercel assigns them. A project held on an earlier
    rollback gets no aliases until promote_new() promotes it: then the project's own domain list answers (Vercel files
    those domains under this project, so they are ours). Never derived from the name: an address no record vouches
    for stops the deploy here, before anything is sent to it."""
    api = _addr_api(mold_dir, infra)
    hosts = list(dict.fromkeys(re.findall(r"https://([a-z0-9.-]+)", cli_output or "")))
    meta = vercel_addr.project(api, project) or {}
    ours = [h for h in hosts if meta.get("id") and api(f"/v13/deployments/{h}")[1].get("projectId") == meta["id"]]
    held = meta.get("autoAssignCustomDomains") is False
    deadline = time.monotonic() + (0 if held else ADDRESS_WAIT_S); why = "the deploy's output named no deployment of this project"
    while ours:
        for h in ours:
            url, why = vercel_addr.production_address(api, project, deployment=h)
            if url: return url
        if time.monotonic() > deadline: break
        time.sleep(ADDRESS_POLL_S)
    if ours:
        url, why2 = vercel_addr.current_address(api, project)
        if url:
            print(f"  {project}: " + ("held on an earlier rollback, so the new deployment is promoted after the deploy; "
                                      if held else "the new deployment carries no production domain yet; ")
                  + f"its address is the project's own domain {url}")
            return url
        why = f"{why}; {why2}"
    sys.exit(f"{project}: deployed, but no address Vercel files under this project could be read ({why}). Nothing was "
             f"sent to any address. Read it with: python3 .claude/scripts/lib/vercel_addr.py {project} --scope "
             f"{(infra.get('vercel') or {}).get('team') or '<team>'}")

def _front_door(infra, url, mold_dir):
    """The web app's address to record: its own domain once `domain.py switch` made it the front door AND Vercel files
    it under this project; else the verified *.vercel.app address."""
    v = infra.get("vercel") or {}; dom = v.get("custom_domain")
    if dom and (v.get("production_url") or "") == f"https://{dom}":
        ok, why = vercel_addr.guard_app(infra, f"https://{dom}", api=_addr_api(mold_dir, infra), roles=("",))
        if ok: return f"https://{dom}"
        print(f"  NOTE: {why}; keeping the verified address {url}")
    return url

def _guard(infra, url, role, mold_dir=None):
    """(ok, why) for sending anything to `url` as the app's `role` project ("web" | "api" | "workflow")."""
    suffix = {"web": "", "api": "-api", "workflow": "-workflow"}[role]
    return vercel_addr.guard_app(infra, url, api=_addr_api(mold_dir, infra), roles=(suffix,))

def addresses_now(infra, mold_dir):
    """{role: (url or None, why)} read now from each project's own domain list. Read-only."""
    proj = infra["vercel"]["project"]; api = _addr_api(mold_dir, infra)
    return {role: vercel_addr.current_address(api, p) for role, p in _role_projects(proj).items()}

def provision_datastores(app_id, ds, mold_dir, present, infra, proj):
    """Fresh datastores via Vercel Marketplace, inside the app's own project. Returns names now present."""
    if services.REHEARSAL: return services.rehearsal_provision_datastores(sys.modules[__name__], app_id, ds, mold_dir, present, infra, proj)
    pg, blob = ds.get("postgres", {}), ds.get("blob", {})
    prov = pg.get("provider", "supabase")
    if pg.get("scope") == "fresh" and prov == "neon" and DB_SENTINEL["neon"] not in present:
        adopt_or_create_neon(app_id, mold_dir, infra, proj)
    elif pg.get("scope") == "fresh" and prov not in ("supabase", "neon"):
        sys.exit(f"datastores.postgres.provider={prov!r} has no provisioner for target=vercel. "
                 f'Set it to "neon" (free) in state/application/{app_id}/datastores.json and rerun.')
    if pg.get("scope") == "fresh" and prov == "supabase" and DB_SENTINEL["supabase"] not in present:
        print(f"provisioning fresh Supabase project '{app_id}' via Vercel Marketplace ...")
        urls = os.path.expanduser("~/.factory-open-urls"); open(urls, "w").close()   # the xdg-open shim (infra/vm/provision.sh) records links a CLI tried to open
        r = vrun(f"vercel integration add supabase -n {app_id} --prefix SUPABASE_ --no-claim --no-env-pull -e production -e preview -e development", shell=True, cwd=mold_dir, capture_output=True, text=True)
        out = r.stdout + r.stderr; link_ = next((l.strip() for l in open(urls) if l.strip()), None)
        if "Additional setup required" in out or link_:
            sys.exit("ONE-TIME STEP: open this link in a browser, accept the Supabase plan for this project, then run the same command again:\n  " + (link_ or f"https://vercel.com/{infra['vercel']['team']}/~/integrations/checkout/supabase?productSlug=supabase&defaultResourceName={app_id}&source=cli&projectSlug={infra['vercel']['project']}"))
        if r.returncode:
            msg = [l for l in out.splitlines() if l.strip() and not l.lstrip().startswith("at ")]
            sys.exit("supabase provisioning failed: " + " | ".join(msg[-3:]))
        print("  " + (out.strip().splitlines() or ["ok"])[-1])
        infra.setdefault("datastores", {})["supabase_resource"] = app_id
    if blob.get("provider") == "vercel_blob" and "BLOB_READ_WRITE_TOKEN" not in present:
        ensure_blob_store(app_id, mold_dir, infra, proj)
    present = vercel_env_names(mold_dir, proj)
    for name, cmd in GENERATED.items():
        if name not in present:
            _add_env(name, subprocess.check_output(cmd, shell=True, text=True).strip(), mold_dir, proj); print(f"generated {name}")
    # The pair must be READABLE on the main project: the api project verifies sessions with the public half
    # and gets it by copy at every deploy. A write-only (Sensitive) pair cannot be copied, so the api kept
    # whatever it held — and on 2026-09-14 that was a key the web's sessions were not signed with: every
    # /eve/v1 call as a signed-in person answered 401 while /api/ops/* worked. An unreadable pair is
    # re-minted as encrypted entries (that signs everyone out once; sessions last seven days anyway).
    readable = pull_env(mold_dir, proj, required=False)
    if "AUTH_JWT_PRIVATE_KEY" not in present or not readable.get("AUTH_JWT_PRIVATE_KEY") or not readable.get("AUTH_JWT_PUBLIC_KEY"):
        priv, pub = mint_jwt_pair()
        _set_env("AUTH_JWT_PRIVATE_KEY", priv, mold_dir, project=proj); _set_env("AUTH_JWT_PUBLIC_KEY", pub, mold_dir, project=proj)
        print("generated AUTH_JWT key pair" + ("" if "AUTH_JWT_PRIVATE_KEY" not in present else " (the previous pair was write-only, so it could never reach the api project; every session signed with it is now invalid)"))
    # Web Push keys, only for a mold that sends push (upstream #63): minted once, never rotated here.
    if os.path.exists(os.path.join(mold_dir, "agent/lib/web-push.ts")) and not {"VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY"} <= present:
        pub, priv = mint_vapid_pair()
        _set_env("VAPID_PUBLIC_KEY", pub, mold_dir, project=proj); _set_env("VAPID_PRIVATE_KEY", priv, mold_dir, project=proj)
        print("generated VAPID key pair (desktop notifications)")
    if os.path.exists(os.path.join(mold_dir, "agent/lib/web-push.ts")) and "VAPID_SUBJECT" not in present and owner_email(app_id):
        _set_env("VAPID_SUBJECT", "mailto:" + owner_email(app_id), mold_dir, project=proj); print("set VAPID_SUBJECT to the workspace owner's contact")
    present = vercel_env_names(mold_dir, proj)
    if "POSTGRES_ADMIN_URL" not in present and "SUPABASE_POSTGRES_URL" in present:
        # NOT DATABASE_URL. This line used to copy SUPABASE_POSTGRES_URL — the pooled URL whose user is
        # `postgres.<ref>`, a BYPASSRLS superuser — into DATABASE_URL, and nothing ever replaced it: three
        # exits sit between here and bootstrap_database (a git-linked project, `--check`, missing secrets),
        # so a run could legitimately leave a SUPERUSER connection string as the app's runtime credential
        # on all three projects and stop. That is precisely how the live app came to report
        # `role postgres — WARNING: BYPASSRLS, row-level security is NOT enforced`.
        # DATABASE_URL is now written in exactly ONE place — bring_up_schema, after the isolation gate
        # passes — so a project that has never been bootstrapped has no DATABASE_URL at all. That fails
        # closed (the app cannot reach the database) instead of failing open (it reaches it as root).
        tmp = os.path.join(mold_dir, ".env.provision")
        vrun(f"vercel env pull --yes --environment=production --project {proj} {tmp}", shell=True, cwd=mold_dir, capture_output=True)
        val = next((l.split("=",1)[1].strip().strip('"') for l in open(tmp) if l.startswith("SUPABASE_POSTGRES_URL=")), "")
        os.remove(tmp)
        if val: _add_env("POSTGRES_ADMIN_URL", val, mold_dir, proj); print("derived POSTGRES_ADMIN_URL (admin only; DATABASE_URL is written by the RLS gate)")
    return vercel_env_names(mold_dir, proj)

# Set during --deploy, so `--check` must not report them missing. DATABASE_URL belongs here now that
# nothing else may write it: bring_up_schema mints it from the app_rw bootstrap once the gate passes.
DEPLOY_TIME = ["TASK_WORKFLOW_SERVICE_TOKEN", "TASK_WORKFLOW_SERVICE_URL", "NEXT_PUBLIC_EVE_API_URL", "MODEL_PROVIDER", "DATABASE_URL"]
# Everything the eve API process (agent/lib/model.ts runs there) may read, for BOTH inference providers.
# The gateway names were absent (mold_v1-051): MODEL_PROVIDER=gateway hands a bare model id to the AI SDK,
# whose gateway provider (@ai-sdk/gateway 4.0.12, dist/index.js:2656) authenticates with AI_GATEWAY_API_KEY,
# and model.ts:114-115 reads GATEWAY_MODEL_ORCHESTRATOR / GATEWAY_MODEL_SPECIALIST (default
# anthropic/claude-sonnet-5) and agentReasoning() GATEWAY_REASONING_EFFORT. Without the key here a gateway
# app passed --check and ran without a credential. intake.py reads this list to refuse a provider whose
# secret is not forwarded; sync_env reports a missing name only when THIS app declares it.
API_ENV = ["AUTH_JWT_PUBLIC_KEY", "BLOB_READ_WRITE_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN", "AI_GATEWAY_API_KEY",
           "GATEWAY_MODEL_ORCHESTRATOR", "GATEWAY_MODEL_SPECIALIST", "GATEWAY_REASONING_EFFORT", "CRON_SECRET", "DATABASE_URL", "OPS_MULTI_TENANT",
           "MODEL_PROVIDER", "OPS_SECRETS_KEY", "TASK_WORKFLOW_SERVICE_TOKEN", "TASK_WORKFLOW_SERVICE_URL", "EXA_API_KEY", "BROWSERBASE_API_KEY",
           "ENABLE_WEB_SEARCH", "ENABLE_BROWSER", "GOOGLE_CLIENT_ID", "CLOUDFLARE_MODEL_ORCHESTRATOR", "CLOUDFLARE_MODEL_SPECIALIST",
           "VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY", "VAPID_SUBJECT"]
# Absent means "feature off" or "the mold's default", never a broken deploy.
OPTIONAL_ENV = ("EXA_API_KEY", "BROWSERBASE_API_KEY", "GATEWAY_MODEL_ORCHESTRATOR", "GATEWAY_MODEL_SPECIALIST", "GATEWAY_REASONING_EFFORT",
                "CLOUDFLARE_MODEL_ORCHESTRATOR", "CLOUDFLARE_MODEL_SPECIALIST",
                "VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY", "VAPID_SUBJECT")
WORKFLOW_ENV = ["DATABASE_URL"]   # TASK_WORKFLOW_SERVICE_TOKEN is minted onto both projects directly, never copied

def vercel_plan(app_id, app, infra, ds, mold_dir, proj, mode="deploy"):
    """What EXISTS for this app on Vercel and EVERYTHING a writer would create, write or rotate, in the
    order it happens. Built from GET and list calls only — this is the whole of what --check may do
    remotely — and --deploy / --verify-db print it before doing any of it. `mode` names the writer whose
    steps are listed: "deploy" (also what --check reports, as `a deploy will create:`) or "verify-db".

    mold_v1-056: this used to stop after the minted env, while the same --deploy went on to write four
    build-time flags to two projects, mint TASK_WORKFLOW_SERVICE_TOKEN, rotate the app_rw password, PATCH
    two projects' framework, create three production deployments and write four URL/env values — none of
    it announced. Every step below is read off deploy_vercel / bring_up_schema / provision_datastores in
    their own order; nothing here calls them."""
    projects = {p: bool(_project_meta(p, mold_dir).get("id")) for p in (proj, f"{proj}-api", f"{proj}-workflow")}
    present = vercel_env_names(mold_dir, proj) if projects[proj] else set()
    pg, blob = ds.get("postgres", {}), ds.get("blob", {}); prov = pg.get("provider", "supabase")
    shared = pg.get("scope") == "shared_with_live"; api, wf = f"{proj}-api", f"{proj}-workflow"
    create = []
    if mode == "deploy" and app.get("surface", {}).get("branding"):
        create.append(f"build/{app_id}/: a branded copy of the mold to build from (local files only; the snapshot is never edited)")
    elif mode == "deploy" and _wants_library(app):
        create.append(f"build/{app_id}/: a copy of the mold with the account-delivery starter library named in its profile (local files only; the snapshot is never edited)")
    missing = [p for p, ok in projects.items() if not ok]
    if len(missing) == 3:
        # mold_v1-239: a *.vercel.app name is global across accounts; read (anonymously) whether ours are free
        base, note = choose_project_base(app_id, proj, infra, mold_dir)
        if base and base != proj:
            missing = [base, f"{base}-api", f"{base}-workflow"]; proj, api, wf = base, f"{base}-api", f"{base}-workflow"
            create.append(f"NAMES: {note}; recorded in infrastructure.json vercel.project and vercel.name_history")
        elif not base:
            create.append(f"NOTHING: the deploy refuses before creating anything, because {note}")
    if missing: create.append(f"Vercel project(s) {', '.join(missing)} — empty, free, no deployment, git integration disconnected (also created by --set-secret, which needs them)")
    # The addresses, read now from each existing project's own domain list (never made from a name).
    addr = {}
    for role, p_ in _role_projects(proj).items():
        if projects.get(p_): addr[role] = vercel_addr.current_address(_addr_api(mold_dir, infra), p_)[0]
    if addr:
        create.append("addresses Vercel files under the projects now (each read from its domain list): "
                      + ", ".join(f"{role} {u or 'none yet'}" for role, u in addr.items()))
    if pg.get("scope") == "fresh" and prov in DB_SENTINEL and DB_SENTINEL[prov] not in present:
        if prov == "neon":
            spares = _neon_spares(mold_dir)
            create.append(f"a Neon database: clear the stale DATABASE_URL on the project, then adopt one of the team's {len(spares)} unattached resource(s) ({', '.join(spares) or 'none'}) "
                          f"if it is empty, else provision a fresh '{app_id.replace('_', '-')}' on the Marketplace free plan; each candidate is "
                          f"inspected through a temporary sf-neon-inspect-* project, created and deleted in the same run")
        elif prov == "supabase": create.append(f"a Supabase project '{app_id}' on the Marketplace")
        else: create.append(f"nothing for postgres.provider={prov!r}: it has no provisioner on target=vercel and the deploy will refuse")
    if blob.get("provider") == "vercel_blob" and "BLOB_READ_WRITE_TOKEN" not in present:
        name = app_id.replace("_", "-")
        create.append(f"connect the team's existing Blob store '{name}' to {proj}" if _blob_store(name, mold_dir)
                      else f"a private Blob store '{name}', connected to {proj}")
    minted = [n for n in (*GENERATED, "AUTH_JWT_PRIVATE_KEY", "AUTH_JWT_PUBLIC_KEY") if n not in present]
    if minted: create.append(f"env on {proj}: {', '.join(minted)} (minted locally; never an external credential)")
    if prov == "supabase" and "POSTGRES_ADMIN_URL" not in present:
        create.append(f"env on {proj}: POSTGRES_ADMIN_URL (copied from SUPABASE_POSTGRES_URL; admin only)")
    if mode == "deploy":
        cfg = {"MODEL_PROVIDER": app.get("model", {}).get("provider", "?"),
               "ENABLE_WEB_SEARCH": str(app.get("capabilities", {}).get("web_search", "?")).lower(),
               "ENABLE_BROWSER": str(app.get("capabilities", {}).get("browser", "?")).lower(),
               "OPS_MULTI_TENANT": infra.get("runtime_env", {}).get("OPS_MULTI_TENANT", "1")}
        try: cfg.update(asr.env_pairs(app, mold_dir))
        except SystemExit as x: create.append(f"NOTHING: the deploy stops before writing anything, because {x}")
        hub_cfg = google_signin.env_pairs(infra, mold_dir)
        org1 = org_one.env_pairs(infra, mold_dir)
        if org1: create.append(f"env on {proj} (and {api} for {', '.join(sorted(org_one.api_pairs(org1)))}), rewritten on every deploy (org #1, lib/org_one.py): {', '.join(sorted(org1))}")
        if hub_cfg: create.append(f"env on {proj}, rewritten on every deploy (the Google sign-in hub): " + ", ".join(f"{k}={v}" for k, v in hub_cfg.items()))
        create.append(f"env on {proj} and {api}, rewritten on every deploy: " + ", ".join(f"{k}={v}" for k, v in cfg.items())
                      + "; PLATFORM_NOTIFY_FROM's display name set to this app's product name on all three projects")
        if not shared:
            create.append(f"env on {proj} and {proj}-workflow: TASK_WORKFLOW_SERVICE_TOKEN (minted fresh on every deploy, one value on both ends)")
    if mode == "verify-db" or not shared:
        # bootstrap_database reuses the password ONLY when the DATABASE_URL already deployed on the main
        # project is app_rw's own (it matches postgres://app_rw...); any other value there — an admin URL, a
        # stranger's — is ignored and the password rotates. The check reads names, never values, so it
        # cannot tell those apart: the safe statement is the rotation, with the one condition that averts it.
        rot = ("ROTATES the app_rw password unless the DATABASE_URL already on the project is app_rw's own (then it is "
               "reused; --check reads names, not values, so it cannot tell) — a rotation stops every build made against the older one"
               if "DATABASE_URL" in present
               else "ROTATES the app_rw password: every build made against an older one stops connecting")
        create.append(f"the database, with every org-scoped table held closed to app_rw throughout: schema (a full push only on an empty database), migration journal, "
                      f"then on a live database the schema drift the journal did not cover (a read-only dry run; anything that would delete data or drop an index stops the deploy instead), "
                      f"RLS + app_rw bootstrap ({rot}), task-workflow "
                      f"migration, the RLS coverage pass, then the isolation proof; ONLY after the proof passes, env "
                      f"DATABASE_URL (app_rw) on {proj}, {api}, {wf}")
    if mode == "deploy":
        if not shared:
            create.append(f"{wf}: env {', '.join(WORKFLOW_ENV)} copied from {proj}; framework PATCHed to nextjs; a PRODUCTION "
                          f"deployment of services/task-workflow; git disconnected if the deploy re-linked it; then env "
                          f"TASK_WORKFLOW_SERVICE_URL on {proj}")
            create.append(f"{api}: every API_ENV name {proj} holds copied over ({', '.join(API_ENV)}); framework PATCHed to eve; "
                          f"env TASK_WORKFLOW_SERVICE_URL; a PRODUCTION build and deployment of the eve API; git disconnected "
                          f"if the deploy re-linked it; then env NEXT_PUBLIC_EVE_API_URL on {proj}")
        else:
            # deploy_vercel writes this file into the directory it BUILDS from, which for a branded app is
            # build/<app_id>/ (main() swaps mold_dir after this plan is printed), so name that directory here
            # rather than the snapshot the run never touches.
            bdir = f"build/{app_id}" if app.get("surface", {}).get("branding") or _wants_library(app) else os.path.relpath(mold_dir, ROOT)
            create.append(f"{bdir}/vercel.nocron.json: vercel.json with its crons stripped "
                          f"(shared_with_live: the crons stay with the live app); no schema, no app_rw, no isolation proof")
        origin = addr.get("web") or f"the address Vercel files under {proj}, read back after its deploy"
        create.append(f"addresses: <project>.vercel.app is claimed for a project that has none yet, only when nobody serves that name; "
                      f"after each deploy the address is read back from Vercel (the project's domains on that deployment's aliases) "
                      f"and used for every URL written below; the health checks, the smoke test and the sign-in go only to an "
                      f"address Vercel files under this app's projects, otherwise refused with nothing sent")
        create.append(f"env WEB_ORIGIN={origin} on {proj} and {api}; a PRODUCTION deployment of the web app on {proj}; git "
                      f"disconnected if the deploy re-linked it; WEB_ORIGIN rewritten on both if the address read back differs")
        create.append(f"then reads only (three health endpoints), and state: state/application/{app_id}/application.json status "
                      f"stamping -> stamped (or reverted, with the reason), infrastructure.json (the three URLs, deployed_at), "
                      f"datastores.json postgres.rls_verified")
    elif mode == "verify-db":
        create.append(f"state: state/application/{app_id}/datastores.json postgres.rls_verified — nothing is built or deployed, "
                      f"and the RUNNING app keeps the DATABASE_URL of its last build")
    links = {p: git_link(p, mold_dir) for p, ok in projects.items() if ok}
    return {"projects": projects, "present": present, "create": create, "git_links": {p: l for p, l in links.items() if l}}

def print_plan(plan, heading):
    for p, ok in plan["projects"].items(): print(f"  project {p}: {'exists' if ok else 'does not exist'}")
    if not plan["create"]: return print("  nothing remote left to create")
    print(heading)
    for c in plan["create"]: print(f"  - {c}")

def pull_env(mold_dir, project, environment="production", required=True):
    """This app's env values. `required=False` returns {} instead of exiting: the candidate-database
    inspection reads a throwaway project that may legitimately hold nothing, and an exit there would
    skip the cleanup that removes it."""
    tmp = os.path.join(mold_dir, f".env.provision.{project}")
    vrun(f"vercel env pull --yes --environment={environment} --project {project} {tmp}", shell=True, cwd=mold_dir, capture_output=True)
    vals, unreadable = {}, []
    for l in (open(tmp) if os.path.exists(tmp) else []):
        if "=" in l and not l.startswith("#"):
            k, v = l.split("=", 1); k, v = k.strip(), v.strip().strip('"')
            if v == REDACTED: unreadable.append(k); continue    # Sensitive: unreadable, never a value
            vals[k] = v
    if os.path.exists(tmp): os.remove(tmp)
    if not vals and not required: return {}
    if not vals: sys.exit(f"could not pull the {environment} environment of {project}")
    if unreadable: print(f"  {project}: {len(unreadable)} sensitive var(s) unreadable: {', '.join(sorted(unreadable))}")
    return vals


def set_framework(project, framework, mold_dir):
    """The eve API and the task-workflow service need different presets (eve / nextjs); auto-detection
    picks Next.js for both and then rejects the eve build output. Verified through the API, whose value
    is the slug (`nextjs`), not the console's display name (`Next.js`)."""
    vrun(f"vercel api /v9/projects/{project} -X PATCH -F framework={framework} --raw", shell=True, cwd=mold_dir, capture_output=True, text=True)
    r = vrun(f"vercel api /v9/projects/{project} --raw", shell=True, cwd=mold_dir, capture_output=True, text=True)
    try: got = json.loads(r.stdout).get("framework")
    except Exception: got = None
    if got != framework: sys.exit(f"could not set framework={framework} on {project} (reads {got!r})")

def _project_meta(project, mold_dir):
    r = vrun(f"vercel api /v9/projects/{project} --raw", shell=True, cwd=mold_dir, capture_output=True, text=True)
    try: return json.loads(r.stdout)
    except Exception: return {}

def git_link(project, mold_dir):
    """Which git provider, if any, auto-deploys this project. None when nothing does."""
    return (_project_meta(project, mold_dir).get("link") or {}).get("type")

GIT_LINK_MSG = ("{project} is still connected to git ({link}); every push would deploy the factory repo over this app. "
                "Disconnect it (Settings -> Git -> Disconnect) and rerun.")

def disconnect_git(project, mold_dir):
    """A project the CLI creates from inside a git checkout is auto-connected to that repo.
    The mold lives inside the factory repo, so example-web-api/-workflow were linked to
    never2average/software-factory and every push started a PRODUCTION build of the factory
    root: `eve: command not found` (eve preset) / `No Next.js version detected` (nextjs preset).
    14 ERROR production deployments each, and the workflow build overwrites the build cache the
    next CLI deploy restores. Only provision.py may create deployments for a stamped app.

    `vercel git disconnect` acts on the project linked in its working directory, so it runs in a
    throwaway link dir: the mold directory is shared by every agent and must never be relinked."""
    meta = _project_meta(project, mold_dir)
    if not (meta.get("link") or {}).get("type"): return
    d = tempfile.mkdtemp(prefix="vercel-unlink-")
    try:
        os.makedirs(os.path.join(d, ".vercel"))
        json.dump({"projectId": meta.get("id"), "orgId": meta.get("accountId"), "projectName": project},
                  open(os.path.join(d, ".vercel/project.json"), "w"))
        vrun(f"vercel git disconnect --cwd {d}", shell=True, cwd=mold_dir,
                       input="y\n", capture_output=True, text=True)   # the CLI confirms interactively
    finally:
        shutil.rmtree(d, ignore_errors=True)
    link = git_link(project, mold_dir)
    if link: sys.exit(GIT_LINK_MSG.format(project=project, link=link))
    print(f"  {project}: git integration disconnected")

def sync_env(names, vals, project, mold_dir, declared=None):
    """Copy `names` from the main project's values onto `project`. `declared` (infrastructure.secrets)
    limits the "set once by hand" report to names THIS app uses: API_ENV carries both providers'
    credentials, and the other provider's name is unused, not unreadable."""
    have = vercel_env_names(mold_dir, project); n = 0
    # with pull_env dropping [SENSITIVE], vals.get(k) is None for anything unreadable at the source
    blocked = [k for k in names if k not in have and not vals.get(k)]
    if any(k in ("DATABASE_URL", "TASK_WORKFLOW_SERVICE_TOKEN", "TASK_WORKFLOW_SERVICE_URL") for k in blocked):
        sys.exit(f"{project}: cannot set {', '.join(blocked)} — unreadable (Sensitive) on the source. Recreate as Encrypted and rerun.")
    for k in names:
        if k in have or not vals.get(k): continue
        _set_env(k, vals[k], mold_dir, project=project); n += 1
    blocked = [k for k in blocked if k not in OPTIONAL_ENV and (declared is None or k in declared)]
    print(f"  {project}: synced {n} env var(s)" + (f"; unreadable at the source, set once by hand: {', '.join(blocked)}" if blocked else ""))

def _node_lib(script, env, mold_dir):
    """Run one of .claude/scripts/lib/*.mjs against the mold's node_modules WITHOUT putting a file
    inside the mold (HARD RULE 1): ESM resolves a bare import from the script's own directory
    upward, so a temp directory holding a node_modules symlink is enough.

    EVERY .mjs in lib/ is copied, not just the one being run: verify-apprw.mjs and rls-cover.mjs share
    lib/rls-policy.mjs (the pass that executes each policy instead of reading it), and a relative import
    resolves beside the script. The vm runner mounts the whole directory for the same reason."""
    d = tempfile.mkdtemp(prefix="factory-lib-")
    try:
        # abspath: a relative mold_dir would make this symlink dangle, and a dangling node_modules is
        # ERR_MODULE_NOT_FOUND — a Node stack trace where a diagnosis belongs.
        os.symlink(os.path.join(os.path.abspath(mold_dir), "node_modules"), os.path.join(d, "node_modules"))
        src = os.path.dirname(os.path.abspath(script))
        for f in os.listdir(src):
            if f.endswith(".mjs"): shutil.copy(os.path.join(src, f), os.path.join(d, f))
        return subprocess.run(["node", os.path.join(d, os.path.basename(script))], cwd=d,
                              env=dict(os.environ, **env), capture_output=True, text=True)
    finally: shutil.rmtree(d, ignore_errors=True)

def rls_mode(ds):
    """What the application ASKED for, in datastores.postgres.rls.

    `fail_closed` and `on` are GATES: the coverage pass runs, the isolation probe runs, and a failure
    stops the deploy. `off` is an application saying it does not want tenant isolation — the role and
    the wire are still measured and recorded, but nothing is enforced and nothing is applied. The
    factory still points DATABASE_URL at the NOBYPASSRLS app role in every mode: which role the app
    runs as is not the application's choice to make."""
    return ds.get("postgres", {}).get("rls", "fail_closed")

def _lib_runner(mold_dir):
    """How to run .claude/scripts/lib/*.mjs against the MANAGED backend: on this box, against the
    mold's node_modules, with the secret in the environment."""
    return lambda script, env: _node_lib(os.path.join(ROOT, ".claude/scripts/lib", script), env, mold_dir)

NODE_NOISE = re.compile(r"^(at\s|node:internal|Node\.js v|\^+$|\}\)?;?$|\)+;?$|throw |Emitted \'error\'|"
                        r"Run \'docker .*--help\'|See \'docker .*--help\'|\[Symbol|\s*$)")

def _node_err(r, fallback="no output"):
    """One human sentence out of a Node (or docker) process — never its version banner.

    verify-apprw.mjs and rls-cover.mjs each print ONE line and exit 3 when they could not run at all,
    but anything that kills the process outside their own try/catch — a docker network that is gone, an
    ESM resolution failure, an OOM — still arrives as a stack trace, and its LAST line is always
    `Node.js v24.20.0`. Taking the last line is how "refusing to deploy this DATABASE_URL: Node.js
    v24.20.0" became a permanent revert reason in application.json. run_migrations and the vm chain
    already filter this; the RLS gate was the one place that did not."""
    keep = [l.strip() for l in (r.stderr or "").splitlines() if l.strip() and not NODE_NOISE.match(l.strip())]
    if not keep: keep = [l.strip() for l in (r.stdout or "").splitlines() if l.strip() and not l.strip().startswith("{")]
    return (" / ".join(keep[-3:]))[:300] or fallback

def _unprovable(r, hint, what):
    """The proof did not RUN. That is not the same fact as "isolation is broken", and the operator gets
    the difference plus the one command that fixes it — never a stack trace (HARD RULE 4)."""
    # The scripts say "<x> could not be measured — <reason>" themselves; keep the reason, drop the echo.
    det = re.sub(r"^[a-z\- ]+could not be measured (—|--) ", "", _node_err(r))
    return (f"{what} could not be measured, so nothing was proven: {det}.\n"
            f"  Nothing was changed. Run: {hint}")

def _rls_cover(run, admin, mode, hint):
    """Close the coverage gap the mold's hardcoded 13-name SCOPED list leaves behind — factory-side,
    because molds/*/codebase is immutable (HARD RULE 1).

    Runs AFTER the mold's own bootstrap and AFTER the task-workflow migration, on BOTH backends, so a
    table either of them creates is covered too. `rls-cover.mjs` reads the org-scoped table set from the
    catalog rather than from a list — a list is how 37 of 52 tables came to have no policy at all."""
    if mode == "off": return None
    r = run("rls-cover.mjs", {"ADMIN_URL": admin, "RLS_MODE": mode})
    line = (r.stdout.strip().splitlines() or [""])[-1]
    if line.startswith("{"): print("  rls coverage: " + line[:260])
    # exit 3 = could not connect, exit 2 = pointed at the wrong role, and any non-zero exit with no
    # JSON line means the pass never reached its own verdict. None of those is evidence of anything.
    if r.returncode and (r.returncode != 1 or not line.startswith("{")):
        sys.exit(_unprovable(r, hint, "row-level security coverage"))
    if r.returncode:
        sys.exit("row-level security coverage failed, so tenant isolation cannot be claimed: " + _node_err(r))
    try: return json.loads(line)
    except Exception: return None

def _verify_app_rw(run, url, mode, backend, source, hint):
    """PROVE, on the exact string that is about to become DATABASE_URL, that another workspace's rows
    are unreachable — then return the evidence so state can record it.

    provision.py used to trust the mold's own self-test and deploy a URL it had never opened: that is
    how the live app came to report `role postgres — WARNING: BYPASSRLS, row-level security is NOT
    enforced`. The first gate that replaced it asked only `count(pg_policies) > 0`, which passes on a
    database where 37 of 52 org-scoped tables have no policy — a gate that certifies the broken state.
    verify-apprw.mjs now ends by reading, and writing, across a workspace boundary and failing.

    The URL travels in the environment, never in argv: /proc/<pid>/cmdline is world-readable. Nothing
    printed here contains a credential — only role names, flags and counts."""
    # A POOLED endpoint can lag a password rotation: the bootstrap tests app_rw on the direct host,
    # this proof is the first connection through the pooler seconds later, and the mold's own bootstrap
    # retries exactly that lag for Supavisor. Retry that ONE error class, bounded, on the exact URL that
    # will be deployed; anything else fails at once. (The 2026-09-13 "password authentication failed"
    # was NOT lag — it was ADMIN_KEYS bootstrapping the retired Supabase database, see above — and the
    # retry correctly did not save it: six attempts, same refusal.)
    for attempt in range(7):
        r = run("verify-apprw.mjs", {"APP_RW_URL": url, "RLS_MODE": mode})
        lagging = r.returncode and re.search(r"password authentication failed|28P01", r.stdout + r.stderr)
        if not lagging or attempt == 6: break
        print(f"  the pooled endpoint has not accepted the rotated password yet; retrying in 12s ({attempt + 1}/6)")
        time.sleep(12)
    line = (r.stdout.strip().splitlines() or [""])[-1]
    if line.startswith("{"): print("  isolation proof: " + line[:400])
    if r.returncode and (r.returncode != 1 or not line.startswith("{")):
        sys.exit(_unprovable(r, hint, "tenant isolation"))
    if r.returncode:
        sys.exit("refusing to deploy this DATABASE_URL: " + _node_err(r, "verification failed"))
    try: out = json.loads(line)
    except Exception: sys.exit("the isolation proof printed nothing readable; refusing to deploy")
    # Everything the gate can now see goes into the record. `protected/unprotected` alone would let
    # state read "52/52, unprotected []" over a database with a `USING (true)` policy beside every
    # org_isolation, which is the exact shape of the defect this file exists to stop — and
    # `open_policies` alone would still read clean over a policy that says org_id and means `OR true`,
    # so what each policy DID when it was executed is recorded too.
    return {"at": NOW, "backend": backend, "mode": mode, "source": source, "role": out.get("role"),
            "superuser": out.get("superuser"), "bypassrls": out.get("bypassrls"),
            "org_scoped_tables": out.get("tables_org_scoped"), "protected": out.get("protected"),
            "unprotected": out.get("unprotected") or [], "open_policies": out.get("open_policies") or [],
            "leaking_policies": out.get("leaking_policies") or [], "policies_executed": out.get("policies_executed"),
            "policies_unverified": out.get("policies_unverified") or [], "unmeasured": out.get("unmeasured") or [],
            "probe_table": out.get("probe_table"), "probe_tables": out.get("probe_tables"),
            "probe_skipped": out.get("probe_skipped") or [],
            "foreign_rows_readable": out.get("foreign_rows"), "leaking_tables": out.get("leaking_tables") or [],
            "cross_org_write": out.get("cross_org_write"), "cross_org_writable": out.get("cross_org_writable") or [],
            "unset_org_rows": out.get("unset_org_rows"), "open_with_no_org": out.get("open_with_no_org") or []}

def record_rls(adir, ds, ev):
    """datastores.postgres.rls stops being a claim the moment this is written beside it.

    `factory.py validate` refuses `rls: fail_closed` (or `on`) on an app that says it is deployed
    without a matching evidence block, so the field can no longer be a string nothing tested."""
    if not ev: return
    # REPLACE, never merge: rls_verified is one measurement of one database at one instant, and a
    # running_app verdict carried over from an older block would be a verdict about an older build. So
    # every block carries its own — a caller that measured nothing in front of traffic writes the safe
    # token, not nothing: `unmeasured` fails validate, absence also fails validate, and neither can be
    # mistaken for the affirmative (datastores.schema.json: rls_verified.running_app).
    if ev.get("running_app") not in RLS_TOKENS:
        ev["running_app"], ev["running_app_detail"] = "unmeasured", "nothing read the app in front of traffic in this step"
    ds.setdefault("postgres", {})["rls_verified"] = ev
    save(os.path.join(adir, "datastores.json"), ds)
    # .get, not [] — a `not verified:` record (scope=shared_with_live) carries no counts, and a
    # KeyError here is not a SystemExit, so main()'s revert handler would not have fired: the deploy
    # died mid-flight and left the app recorded as `stamping`, which factory.py validate does not audit.
    if str(ev.get("source", "")).startswith("not verified"):
        print(f"  recorded datastores.postgres.rls_verified: NOT verified — {ev.get('source')[:160]}")
    else:
        print(f"  recorded datastores.postgres.rls_verified ({ev.get('mode')} on {ev.get('backend')}, "
              f"{ev.get('protected')}/{ev.get('org_scoped_tables')} org-scoped tables protected, "
              f"{len(ev.get('open_policies') or [])} open policy/policies, "
              f"{ev.get('policies_executed')} policy/policies executed, "
              f"{ev.get('probe_tables')} table(s) probed across the workspace boundary)")

def record_running_app(adir, ds, running):
    """Put the reading of the PROCESS IN FRONT OF TRAFFIC into the evidence, not just on the screen.

    --deploy measures this at the end of deploy_vercel and used to only RETURN it: record_rls had
    already written rls_verified several minutes earlier (before the build existed to read), so a
    successful deploy left `running_app` absent from state. factory.py validate reads that field, so
    every deployed app answered "nothing read the app in front of traffic — run --verify-rls", and
    --verify-rls then re-measured the very reading the deploy had already taken and thrown away: an
    instruction loop for the operator who cannot read their way out of it (HARD RULE 4). The deploy
    measured it; the deploy records it.

    Recorded for every outcome, `not_enforced` and `unmeasured` included — main() reverts the app on
    those, and the reason it reverted is exactly what the next person needs to see in state.
    `running` is the (token, detail) pair from _rls_from_doc: the token is the verdict factory.py
    compares, the detail is the sentence the operator reads."""
    ev = ds.get("postgres", {}).get("rls_verified")
    if not ev: return                       # rls_verified is written before this on every path that reaches it
    ev["running_app"], ev["running_app_detail"] = running
    save(os.path.join(adir, "datastores.json"), ds)

def _retarget(app_url, runtime_url):
    """Put the app_rw URL back on the host:port that actually answers, and force TLS.

    .bootstrap-supabase.mjs:206 does `appUrl.port = "6543"` unconditionally — Supavisor's port and
    nobody else's. It is right for Supabase and wrong for Neon, RDS and any self-hosted server, so
    the script writes an unreachable DATABASE_URL and then dies on its own connection test, AFTER
    doing 100% of the security work. Forking the mold is forbidden and bending every provider onto
    port 6543 means publishing a Postgres port, so instead take host:port back from the URL that
    already works. Provider-independent: one seam unblocks neon, rds and self_hosted at once."""
    a, b = urllib.parse.urlsplit(app_url), urllib.parse.urlsplit(runtime_url)
    q = dict(urllib.parse.parse_qsl(a.query)); q["sslmode"] = "require"
    userinfo = a.netloc.rsplit("@", 1)[0] if "@" in a.netloc else ""
    host = b.netloc.rsplit("@", 1)[-1]
    return urllib.parse.urlunsplit((a.scheme, f"{userinfo}@{host}" if userinfo else host, a.path, urllib.parse.urlencode(q), a.fragment))

def _seed_env_local(envloc):
    """.bootstrap-supabase.mjs READS .env.local (readFileSync, line 219) before it writes the app_rw URL into
    it, and the mold snapshot ships without one (gitignored, excluded by MOLD.md), so on a fresh checkout
    both lanes died with `ENOENT: open '.env.local'` after the RLS work had already been done. An empty,
    0600 file is enough; the caller's `finally` removes it again when there was none before."""
    if os.path.exists(envloc): return
    old = os.umask(0o077)
    try: open(envloc, "w").close()
    finally: os.umask(old)

def bootstrap_database(mold_dir, admin, projects, provider="supabase", runtime_url=""):
    """A fresh Postgres needs what Drizzle does not model: row-level security and the app_rw
    login role (NOBYPASSRLS). The mold ships .bootstrap-supabase.mjs for exactly this; it reads
    .env.supabase, verifies the schema, applies RLS, creates app_rw and writes the app_rw
    connection string into .env.local. Without it the app runs as a BYPASSRLS superuser and the
    task-workflow migration fails on the missing role. Idempotent: re-running rotates the password.

    EVERY provider runs this same script. The tempting alternative for Neon, .setup-app-role.mjs,
    creates the role and grants DML and applies ZERO policies — `grep -n 'ROW LEVEL SECURITY|CREATE
    POLICY' .setup-app-role.mjs` returns nothing — so app #2 would ship with a correctly-restricted
    role guarding an empty policy set: every log line green, no tenant isolation at all.

    Returns the app_rw URL. It is NOT written anywhere here: the coverage pass and the isolation
    proof run first, in bring_up_schema, and only then does DATABASE_URL get set. Writing it here meant
    the credential was live on three projects before anything had checked what it could reach, and the
    task-workflow migration — which creates three more org-scoped tables — had not even run yet."""
    envsup = os.path.join(mold_dir, ".env.supabase"); envloc = os.path.join(mold_dir, ".env.local")
    saved = open(envloc).read() if os.path.exists(envloc) else None
    # Reuse the existing app_rw password when one is already deployed. The bootstrap rotates on every
    # run, and a rotation invalidates every deployment built against the old value until it is rebuilt.
    env = dict(os.environ)
    cur = pull_env(mold_dir, projects[0]).get("DATABASE_URL", "")
    m0 = re.match(r"postgres(?:ql)?://app_rw[^:]*:([^@]+)@", cur)
    if m0: env["APP_RW_PASSWORD"] = urllib.parse.unquote(m0.group(1)); print("  reusing the deployed app_rw password (no rotation)")
    try:
        # Seeded INSIDE the try, after pull_env: that call sys.exits when the production env cannot be
        # pulled, and a seed placed before it was never removed on that exit (the finally below is what
        # removes it), leaving a stray .env.local in build/<app_id>/ or in the mold snapshot. verify_db
        # seeds at the same point for the same reason.
        _seed_env_local(envloc)
        with open(envsup, "w") as f: f.write(f"SUPABASE_POSTGRES_URL_NON_POOLING={admin}\n")
        os.chmod(envsup, 0o600)
        r = subprocess.run("node .bootstrap-supabase.mjs", shell=True, cwd=mold_dir, env=env, capture_output=True, text=True)
        raw = r.stdout + r.stderr
        out = [l for l in raw.splitlines() if l.strip() and not l.lstrip().startswith("at ")]
        for l in out:
            if l.startswith(("✓", "✗", "app_rw", "policies", "tables app_rw")): print("  " + l[:150])
        m = re.search(r'^DATABASE_URL="?([^"\n]+)"?', open(envloc).read(), re.M) if os.path.exists(envloc) else None
        # THE SEAM. The script PERSISTS the app_rw URL before it self-tests — its own comment says
        # "PERSIST BEFORE VERIFYING", because the generated password exists nowhere else. Its self-test
        # then connects to the port it just forced to 6543, so on any provider but Supabase it can only
        # fail there, after every piece of real work has already succeeded. Treat that one shape as a
        # success and re-verify independently below; anything else still exits exactly as before.
        did_work = bool(m) and "DATABASE_URL now points at" in raw
        if r.returncode and not did_work: sys.exit("database bootstrap failed:\n" + "\n".join(out[-12:]))
        if not m: sys.exit("bootstrap did not write an app_rw DATABASE_URL into .env.local")
        app_url = m.group(1)
        if provider != "supabase":
            # Supabase is the one provider that genuinely fronts a different port for runtime pooling.
            app_url = _retarget(app_url, runtime_url or admin)
            if r.returncode: print(f"  bootstrap's own test hit the hardcoded port 6543; retargeted to the {provider} endpoint")
        return app_url
    finally:
        if os.path.exists(envsup): os.remove(envsup)
        if saved is None:
            if os.path.exists(envloc): os.remove(envloc)
        else:
            open(envloc, "w").write(saved)      # the mold snapshot's own .env.local is restored

# THE DEPLOY WINDOW (mold_v1-143). Every name below is a step of the one chain bring_up_schema and
# verify_db both run, in this order, and the order is what --self-test replays against a model of the
# database. The chain used to be push, migrate, bootstrap, task-workflow, cover: measured on a
# postgres:16 set up like the isolation lane, `drizzle-kit push --force` on a LIVE database emitted
# nothing but `DISABLE ROW LEVEL SECURITY` on all 58 org-scoped tables and `DROP POLICY` on all 60
# policies (schema.ts models no policy), and the serving app_rw, scoped to workspace A, read workspace
# B's rows from 58/58 tables until rls-cover ran. With push gone the bootstrap still rewrites its 13
# tables (and the task-workflow migration its 3) to "permissive when app.org_id is unset", which let an
# unscoped app_rw query read every workspace's rows from 16 tables until rls-cover. So:
#   hold     lib/deploy-window.mjs puts a RESTRICTIVE `factory_deploy_guard` on every org-scoped table
#            first, with the predicate rls-cover converges to (both import it from lib/rls-policy.mjs);
#            nothing in the chain drops that name. It also withholds app_rw's default grant on NEW
#            tables, and it runs again after the journal and after the drift apply (it is idempotent), so
#            a table either of them creates — possibly backfilled from existing rows — is never readable
#            by the serving app before it is guarded; the bootstrap grants it later, under the guard.
#   push     `push --force` ONLY on a database with no public table (nothing there to expose).
#   migrate  the journal, as before. On a live database it now runs BEFORE any schema.ts drift: that is
#            the mold's own Makefile path (`migrate-production`, no push), which its migrations are
#            written for — e.g. a primary-key change a migration performs its own way, where drizzle's
#            naive plan for the same change could fail.
#   drift    on a live database, a read-only `push --strict --verbose` dry run says what push would still
#            do. What drops a policy, disables RLS, or drops the ONE index the mold makes outside
#            schema.ts is set aside; anything that deletes data (truncate, DROP TABLE/COLUMN/SCHEMA/
#            MATERIALIZED VIEW, or drizzle's own "Found data-loss statements") or drops any other index
#            STOPS the deploy — that belongs in a migration; the rest (usually nothing) is applied in one
#            transaction.
#   release  only after rls-cover exited 0, i.e. once the permissive policies are strict again.
SCHEMA_CHAIN = ("hold", "push", "migrate", "hold", "drift", "hold", "bootstrap", "task-workflow", "cover", "release",
                "prove", "publish")

# What drizzle-kit push would do to things schema.ts does not model. Kept OUT of every apply: they are
# not schema drift, they are the database's security — and the one index the mold creates outside
# schema.ts (.migrate-task-workflow-service.mjs), which that migration would only recreate a second later
# (a unique index dropped in between is a uniqueness window of its own). Any OTHER index drop is refused.
OUT_OF_BAND_INDEXES = ("workflow_definitions_one_default_idx",)
SET_ASIDE = re.compile(r"^\s*(DROP\s+POLICY\b|ALTER\s+POLICY\b|"
                       r"DROP\s+INDEX\s+(IF\s+EXISTS\s+)?\"?(" + "|".join(OUT_OF_BAND_INDEXES) + r")\"?\s*;|"
                       r"ALTER\s+TABLE\b.*\b(DISABLE|NO\s+FORCE)\s+ROW\s+LEVEL\s+SECURITY)", re.I | re.S)
# What must never be applied from a plan on a live database: it deletes rows, or drops an index nobody
# declared gone. drizzle adds `truncate table "x" cascade;` on its own for a type change or a NOT NULL
# column without a default on a table with rows — measured, and applied it would empty the table.
DATA_LOSS = re.compile(r"^\s*truncate\b|\bDROP\s+(TABLE|COLUMN|SCHEMA|MATERIALIZED\s+VIEW)\b", re.I)
DROPS_INDEX = re.compile(r"^\s*DROP\s+INDEX\b", re.I)
DRY_RUN_HEAD = "You are about to execute current statements:"
# A statement drizzle prints starts at column 0 with one of these; everything else (tab-indented columns,
# `);`, a DO block's body) continues the one before. Its PK drop is printed WITHOUT a trailing `;`.
SQL_START = re.compile(r"^(CREATE|ALTER|DROP|TRUNCATE|COMMENT|DO|GRANT|REVOKE|INSERT|UPDATE|DELETE|SELECT|WITH|SET|REFRESH)\b", re.I)
PLAN_END = re.compile(r"^\s*(Warning\b|Error:|THIS ACTION\b|Do you still want\b|\[.\]|·)")

class DryRunError(Exception):
    """The schema check could not produce a plan it is safe to act on. The message is for the operator."""

def _read_only(url):
    """The admin URL with every transaction read-only, so the dry run CANNOT write whatever drizzle-kit
    decides to do. Merged into an existing `options` (Neon's endpoint id travels there on some URLs)."""
    a = urllib.parse.urlsplit(url); qs = urllib.parse.parse_qsl(a.query, keep_blank_values=True)
    opt = " ".join(v for k, v in qs if k == "options")
    qs = [(k, v) for k, v in qs if k != "options"] + [("options", (opt + " -c default_transaction_read_only=on").strip())]
    return urllib.parse.urlunsplit((a.scheme, a.netloc, a.path, urllib.parse.urlencode(qs, quote_via=urllib.parse.quote), a.fragment))

def _split_statements(block):
    """drizzle's printed plan -> one string per statement, every line accounted for.

    Printed statements are joined by newlines; some span lines (CREATE TABLE, a DO block), some end in a
    blank line, and the primary-key drop has no `;` at all — reading `;` as the boundary glued that one
    to the next statement and discarded it when it came last. So a statement starts where a line opens
    with an SQL verb at column 0 outside a $$ body. A non-blank line that belongs to no statement, or a
    $$ body left open, raises: a plan this cannot read whole is not a plan to act on."""
    out, cur, dollars = [], [], 0
    for line in block.splitlines():
        if not line.strip() and dollars % 2 == 0: continue
        if SQL_START.match(line) and dollars % 2 == 0:
            if cur: out.append("\n".join(cur))
            cur = [line]
        elif cur: cur.append(line)
        else: raise DryRunError(f"the schema check printed a line that is not part of any statement: {line.strip()[:120]!r}")
        dollars += line.count("$$")
    if dollars % 2: raise DryRunError("the schema check printed a $$ block that never closes")
    if cur: out.append("\n".join(cur))
    return [x.strip() if x.strip().endswith(";") else x.strip() + ";" for x in out]

def _push_plan(raw, rc=0):
    """(statements, data_loss_notes) from a `drizzle-kit push --strict --verbose` dry run.

    With stdout not a TTY the approval prompt rejects BEFORE anything executes (and the connection is
    read-only besides). ([], []) for "No changes detected". Raises DryRunError, with a sentence for the
    operator, for everything else: no plan because it could not connect (drizzle exits 1 and prints
    nothing), a question it asked BEFORE planning (a rename, or a unique constraint on a table with rows),
    or output that claims it applied something."""
    text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", raw).replace("\r", "\n")
    if "Changes applied" in text: raise DryRunError("the schema dry run reports it APPLIED changes; stopping before anything else touches this database")
    if DRY_RUN_HEAD not in text:
        if "No changes detected" in text: return [], []
        if "Interactive prompts require a TTY" in text:
            uq = re.search(r"add (\S+) unique constraint to the table, which contains (\d+) items", text)
            if uq: raise DryRunError(f"schema.ts adds the unique constraint {uq.group(1)} to a table that already holds "
                                     f"{uq.group(2)} row(s), and drizzle-kit would ask whether to TRUNCATE it. Add it in a "
                                     f"migration under drizzle/ (removing duplicates first); nothing was changed")
            raise DryRunError("drizzle-kit stopped to ask a question before it could plan the schema — almost always "
                              "whether a table or column is new or was RENAMED. A rename has to be written as a migration "
                              "under drizzle/; nothing was changed")
        if rc: raise DryRunError(f"could not connect to the database for the schema check (drizzle-kit exited {rc} "
                                 "without a plan); nothing was changed")
        raise DryRunError("the schema check ended without a plan or a reason; nothing was changed")
    head, tail = text.split(DRY_RUN_HEAD, 1)
    lines = tail.splitlines(); cut = next((i for i, l in enumerate(lines) if PLAN_END.match(l)), len(lines))
    notes = []
    if "Found data-loss statements" in tail:
        after = tail.split("Found data-loss statements", 1)[1].splitlines()
        notes = [l.strip().lstrip("·").strip() for l in after if l.strip().startswith("·")]
        notes = notes or ["drizzle-kit reported data-loss statements"]
    return _split_statements("\n".join(lines[:cut])), notes

def _split_push(stmts):
    """(apply, set_aside): schema drift to apply, and what push would do to unmodelled security."""
    return [x for x in stmts if not SET_ASIDE.match(x)], [x for x in stmts if SET_ASIDE.match(x)]

_PK_DROP = re.compile(r'^\s*ALTER\s+TABLE\s+"([^"]+)"\s+DROP\s+CONSTRAINT\s+"([^"]+)"', re.I)
_PK_ADD = re.compile(r'^\s*ALTER\s+TABLE\s+"([^"]+)"\s+ADD\s+CONSTRAINT\s+"([^"]+)"\s+PRIMARY\s+KEY\s*\(([^)]*)\)', re.I)

def _unchanged_pks(todo, pks):
    """Split out drizzle-kit's re-emitted primary keys: a DROP CONSTRAINT "n" followed by ADD CONSTRAINT "n"
    PRIMARY KEY(...) on the same table, where the live key "n" already has exactly those columns in that order.
    push --force used to apply these pairs silently on every deploy; once a key has dependants (upstream
    #84's two-column foreign keys to customers) the DROP is refused (2BP01) and the deploy stops. A pair
    whose columns differ from the live key is a real change and stays in the plan. Returns (todo, unchanged)."""
    keep, same, i = [], [], 0
    while i < len(todo):
        d, a = _PK_DROP.match(todo[i]), (_PK_ADD.match(todo[i + 1]) if i + 1 < len(todo) else None)
        if d and a and d.group(1) == a.group(1) and d.group(2) == a.group(2):
            cols = [c.strip().strip('"') for c in a.group(3).split(",") if c.strip()]
            live = (pks or {}).get(d.group(2))
            if live and live.get("table") == d.group(1) and list(live.get("cols") or []) == cols:
                same += [todo[i], todo[i + 1]]; i += 2; continue
        keep.append(todo[i]); i += 1
    return keep, same

def _refused(todo, notes):
    """The plan's statements that must not be applied on a live database, as one plain sentence, or ""."""
    loss = [x for x in todo if DATA_LOSS.search(x)]
    idx = [x for x in todo if DROPS_INDEX.match(x)]
    one = lambda x: re.sub(r"\s+", " ", x)[:140]
    why = []
    if loss or notes:
        why.append("schema.ts asks for changes that would DELETE data on the live database"
                   + (f": {'; '.join(one(x) for x in loss[:6])}" if loss else "")
                   + (f" (drizzle-kit: {'; '.join(notes[:4])})" if notes else "")
                   + ". Make that change in a migration under drizzle/ — it runs in the journal step, before this check")
    if idx:
        why.append(f"drizzle-kit would drop {', '.join(one(x) for x in idx[:4])}, which schema.ts no longer declares; an "
                   "index is not dropped automatically on a live database — drop it in a migration, or declare it in schema.ts")
    return ". ".join(why)

def _window(run, action, admin, mode, hint, **extra):
    """One lib/deploy-window.mjs call; its JSON line, or the deploy stops with the reason."""
    r = run("deploy-window.mjs", dict({"ACTION": action, "ADMIN_URL": admin, "RLS_MODE": mode}, **extra))
    line = (r.stdout.strip().splitlines() or [""])[-1]
    if r.returncode == 1: sys.exit(f"deploy window {action} failed: " + _node_err(r))   # the script says what, if anything, committed
    if r.returncode or not line.startswith("{"): sys.exit(_unprovable(r, hint, f"the deploy window ({action})"))
    return json.loads(line)

def push_schema(sh, run, url, mode, hint):
    """`drizzle-kit push --force` FIRST, then the journal — on an EMPTY database only (no public table).

    The mold says so ("ORDER MATTERS") and the journal alone is two tables behind schema.ts
    (login_codes, inbox_items), which is why provision.py stopped running migrate first there. Nothing
    to expose: no workspace has a row and no app role has connected. A database WITH tables is a live
    one, and `push --force` there IS the exposure window (it disables RLS and drops every policy), so it
    is never run: apply_drift covers that database after the journal. Returns True if it pushed."""
    if _window(run, "probe", url, mode, hint)["public_tables"]:
        print("  schema: this database already has tables, so no push --force; the journal first, then any drift")
        return False
    r = sh("npx drizzle-kit push --force", {"DATABASE_URL": url})
    raw = r.stdout + r.stderr
    msg = [l for l in raw.strip().splitlines() if l.strip() and not l.lstrip().startswith("at ")]
    print("  schema push (empty database): " + (msg[-1][:160] if msg else "ok"))
    # drizzle-kit exits 0 after this one, so returncode alone reads a dead push as a success and the
    # bootstrap then reports `Schema INCOMPLETE`.
    if "Interactive prompts require a TTY" in raw:
        sys.exit("drizzle-kit push needs an interactive rename decision, which means this database is NOT empty. "
                 "A `scope: fresh` app must get an empty database; point datastores.postgres at a new one and rerun.")
    if r.returncode: sys.exit("drizzle-kit push failed:\n" + "\n".join(msg[-12:]))
    return True

def apply_drift(sh, run, url, mode, hint):
    """What schema.ts still has that the journal did not make, applied WITHOUT opening anything.

    First the read-only connection itself is proven (deploy-window `probe` through the same URL, which
    must report read-only), so "could not connect" and "the provider refuses the read-only option" are
    each said plainly rather than read as drift. Then a `push --strict --verbose` dry run prints the plan
    and stops at its own prompt; _split_push sets aside what push would do to the database's security;
    _refused stops the deploy on anything that deletes data or drops an undeclared index; the rest is
    applied by lib/deploy-window.mjs `apply` in one transaction that also ENABLEs and FORCEs RLS on any
    org-scoped table it creates. On a current database the rest is nothing. Returns (applied, set_aside)."""
    ro = _read_only(url)
    p = run("deploy-window.mjs", {"ACTION": "probe", "ADMIN_URL": ro, "RLS_MODE": mode})
    line = (p.stdout.strip().splitlines() or [""])[-1]
    if p.returncode or not line.startswith("{"):
        plain = run("deploy-window.mjs", {"ACTION": "probe", "ADMIN_URL": url, "RLS_MODE": mode})
        if plain.returncode == 0:
            sys.exit("the database refused the read-only connection option the schema check needs "
                     "(options=-c default_transaction_read_only=on), so schema drift cannot be planned safely here; "
                     f"nothing was changed. It said: {_node_err(p)}")
        sys.exit(f"could not connect to the database for the schema check; nothing was changed. It said: {_node_err(p)}")
    probe = json.loads(line)
    if not probe.get("read_only"):
        sys.exit("the database accepted the read-only connection option but did not apply it (a pooler that drops "
                 "startup options?), so the schema check could write; nothing was changed. Use the direct admin URL.")
    r = sh("npx drizzle-kit push --strict --verbose", {"DATABASE_URL": ro})
    try: plan, notes = _push_plan(r.stdout + r.stderr, r.returncode)
    except DryRunError as e: sys.exit(str(e) + ".")
    todo, aside = _split_push(plan)
    todo, same = _unchanged_pks(todo, probe.get("pks"))
    if same: print(f"  schema drift: {len(same) // 2} primary key(s) drizzle re-emits unchanged (same name, same columns as live) set aside")
    refused = _refused(todo, notes)
    if refused: sys.exit(refused + ". The deploy stopped before applying any of it; nothing was changed by this step.")
    drops = sum(1 for x in aside if re.match(r"\s*DROP\s+POLICY", x, re.I))
    offs = sum(1 for x in aside if re.search(r"DISABLE\s+ROW", x, re.I))
    print(f"  schema drift: {len(todo)} statement(s) to apply; set aside what push --force would have done to "
          f"security ({drops} policies dropped, RLS disabled on {offs} tables)")
    if todo:
        out = _window(run, "apply", url, mode, hint, SCHEMA_SQL=base64.b64encode(json.dumps(todo).encode()).decode())
        print(f"  schema drift applied in one transaction: {out.get('applied')} statement(s)")
    return len(todo), len(aside)

def run_migrations(mold_dir, vals):
    url = admin_url(vals)
    if not url or not re.match(r"^postgres(?:ql)?://", url):
        sys.exit("no usable admin database URL: none of " + "/".join(ADMIN_KEYS) + " is set, or it is stored "
                 "Sensitive (unreadable). Recreate it as Encrypted, then rerun.")
    # both names: migrate-production.mjs falls back through a chain, and a stale unpooled value in the
    # ambient environment would otherwise decide which database is migrated.
    env = dict(os.environ, DATABASE_URL=url, DATABASE_URL_UNPOOLED=url)
    r = subprocess.run("node scripts/migrate-production.mjs", shell=True, cwd=mold_dir, env=env, capture_output=True, text=True)
    msg = [l for l in (r.stdout + r.stderr).strip().splitlines() if l.strip() and not l.lstrip().startswith("at ")]
    print("  migrations:\n    " + "\n    ".join(msg[-6:] or ["ok"]))   # a Node crash must never read as its version banner
    if r.returncode: sys.exit("migration failed:\n" + "\n".join(msg[-12:]))

def _run_chain(steps):
    """Run SCHEMA_CHAIN, in order, from a dict of step name -> callable. One order for both backends,
    and the one --self-test replays: a step missing here is a chain that is not the tested one."""
    missing = [k for k in SCHEMA_CHAIN if k not in steps]
    if missing: raise KeyError(f"schema chain steps not provided: {missing}")
    for k in SCHEMA_CHAIN: steps[k]()

def bring_up_schema(app_id, mold_dir, ds, proj, projects):
    """Empty database -> a schema, a migration journal, RLS, app_rw, and a DATABASE_URL proven to be
    all four. Separated from deploy_vercel so it can be run — and audited — on its own with
    `--verify-db`, without building or deploying anything.

    Order is SCHEMA_CHAIN: hold, push (empty database only), migrate, drift (live database only),
    bootstrap, task-workflow, COVER, release, PROVE, publish. push-then-migrate-then-bootstrap is what the mold itself says ("ORDER MATTERS: push the
    schema first, then this"); hold and release bracket everything that can loosen a policy on a LIVE
    database (mold_v1-143, see SCHEMA_CHAIN); cover, prove and publish are why `rls: fail_closed` is a
    measurement. Returns (env values, evidence)."""
    vals = pull_env(mold_dir, proj)
    url = admin_url(vals)
    # Neon injects the POOLED endpoint as DATABASE_URL and the direct one as DATABASE_URL_UNPOOLED.
    # Migrations belong on the direct endpoint; the runtime belongs on the pooled one, because the mold
    # opens 10 agent + 5 ops backends per serverless instance and the pool size cannot be capped from
    # the URL (`?max=3` still opened 10). RLS survives transaction pooling: withOrgRls sets app.org_id
    # through set_config(..., true), which is transaction-LOCAL, and both clients run prepare:false —
    # verify-apprw.mjs asserts that round trip on the exact URL about to be deployed.
    runtime = vals.get("DATABASE_URL") or url
    mode = rls_mode(ds); run = _lib_runner(mold_dir)
    hint = f"python3 .claude/scripts/provision.py {app_id} --check"
    sh = lambda cmd, env: subprocess.run(cmd, shell=True, cwd=mold_dir, env=dict(os.environ, **env),
                                         stdin=subprocess.DEVNULL, capture_output=True, text=True)
    got = {}

    def hold():
        if mode == "off": return
        g = _window(run, "hold", url, mode, hint)
        print("  deploy window: " + (f"guard on {g['tables']} org-scoped table(s) until coverage passes" if g.get("held")
                                     else f"nothing to hold ({g.get('reason')})"))
    def push():
        print("the schema, then the migration journal"); got["pushed"] = push_schema(sh, run, url, mode, hint)
    def drift():
        if not got["pushed"]: apply_drift(sh, run, url, mode, hint)
    def bootstrap():
        print("bootstrapping row-level security and the app_rw role")
        got["app_url"] = bootstrap_database(mold_dir, url, projects,
                                            provider=ds.get("postgres", {}).get("provider", "supabase"), runtime_url=runtime)
    def task_workflow():
        # .migrate-task-workflow-service.mjs reads its admin URL from .env.supabase, never from the environment.
        # Write it transiently (gitignored inside the mold) and remove it whatever happens.
        envsup = os.path.join(mold_dir, ".env.supabase")
        try:
            with open(envsup, "w") as f: f.write(f"SUPABASE_POSTGRES_URL_NON_POOLING={url}\n")
            os.chmod(envsup, 0o600)
            r = subprocess.run("npm run db:migrate:task-workflows", shell=True, cwd=mold_dir, capture_output=True, text=True)   # admin url: it grants to app_rw
        finally:
            if os.path.exists(envsup): os.remove(envsup)
        msg = [l for l in (r.stdout + r.stderr).strip().splitlines() if l.strip() and not l.lstrip().startswith("at ")]
        print("  task-workflow migrations: " + (msg[-1][:160] if msg else "ok"))
        if r.returncode: sys.exit("task-workflow migration failed:\n" + "\n".join(msg[-12:]))
    def release():
        if mode == "off": return
        print(f"  deploy window: guard released from {_window(run, 'release', url, mode, hint)['released']} table(s)")
    def prove():
        got["ev"] = _verify_app_rw(run, got["app_url"], mode, ds.get("postgres", {}).get("provider", "supabase"),
                                   "provision.py bring_up_schema", hint)
    def publish():
        for pr_ in projects: _set_env("DATABASE_URL", got["app_url"], mold_dir, project=pr_)
        print(f"  DATABASE_URL now points at app_rw on {len(projects)} project(s)")
    # cover runs AFTER the task-workflow migration, not before: it creates three more org-scoped tables,
    # and the mold policies them from its own fixed list. Cover, release, prove — and only then publish.
    _run_chain({"hold": hold, "push": push, "migrate": lambda: run_migrations(mold_dir, vals), "drift": drift, "bootstrap": bootstrap,
                "task-workflow": task_workflow, "cover": lambda: _rls_cover(run, url, mode, hint), "release": release,
                "prove": prove, "publish": publish})
    vals["DATABASE_URL"] = got["app_url"]        # sync_env must never push the PRE-bootstrap admin URL onward
    return vals, got["ev"]

def deploy_vercel(app_id, app, infra, ds, mold_dir, adir):
    """Mirror of the mold's Makefile `deploy` target: migrate, workflow service (services/task-workflow, Next.js),
    Eve API (vercel build with experimental frameworks + --prebuilt), web dashboard, then health verification."""
    if services.REHEARSAL: return services.rehearsal_deploy_vercel(sys.modules[__name__], app_id, app, infra, ds, mold_dir, adir)
    proj = infra["vercel"]["project"]; team = infra["vercel"].get("team", ""); scope = f"--scope {team}" if team else ""
    shared = ds.get("postgres", {}).get("scope") == "shared_with_live"
    have = vercel_env_names(mold_dir, proj)
    cfg = {"MODEL_PROVIDER": app["model"]["provider"], "ENABLE_WEB_SEARCH": str(app["capabilities"]["web_search"]).lower(), "ENABLE_BROWSER": str(app["capabilities"]["browser"]).lower(),
           "OPS_MULTI_TENANT": infra.get("runtime_env", {}).get("OPS_MULTI_TENANT", "1")}
    # Per-role models (application.model.roles). Written on every deploy like the flags above, so the running app
    # can never disagree with its state; the mold falls back to CLOUDFLARE_MODEL, then its default, for a role
    # the application does not name.
    if app["model"].get("provider") == "cloudflare":
        for role, env_name in (("orchestrator", "CLOUDFLARE_MODEL_ORCHESTRATOR"), ("specialist", "CLOUDFLARE_MODEL_SPECIALIST")):
            v = (app["model"].get("roles") or {}).get(role)
            if v: cfg[env_name] = v
    # The speech model behind the microphone (application.asr), the same way: ASR_MODEL / ASR_LANGUAGE / ASR_ENABLED,
    # written on every deploy. A choice this build's mold cannot carry stops the deploy HERE, before anything is written.
    cfg.update(asr.env_pairs(app, mold_dir))
    for k, v in cfg.items(): _set_env(k, v, mold_dir, project=proj)
    for k, v in cfg.items(): _set_env(k, v, mold_dir, project=f"{proj}-api")   # build-time flags of the eve bundle: the API must agree with the web door
    # Org #1 (lib/org_one.py): the id and hosted domain the app's data was written under, on the web door and the agent
    # API; the operator tooling's company on the web door, whose environment the operator:* scripts run with. Written
    # from state on every deploy, only for a mold that reads them; a name nothing sets is left to the mold's placeholder.
    _org1 = org_one.env_pairs(infra, mold_dir)
    for k, v in _org1.items(): _set_env(k, v, mold_dir, project=proj)
    for k, v in org_one.api_pairs(_org1).items(): _set_env(k, v, mold_dir, project=f"{proj}-api")
    if _org1: print(f"  org #1 set from state on {proj} and {proj}-api: {', '.join(sorted(_org1))}")
    # The Google sign-in hub (lib/google_signin.py, mold_v1-242): which app does the Google part for this one, and
    # which addresses this app does it for. The web door alone reads them; written from state on every deploy and
    # removed when state no longer says them, and only for a mold that has the hub.
    for k, v in google_signin.env_pairs(infra, mold_dir).items():
        _set_env(k, v, mold_dir, project=proj); print(f"  {k} set from state on {proj}")
    for k in google_signin.env_stale(infra, mold_dir):
        if k in have:
            vrun(f"vercel env rm {k} production --project {proj} --yes", shell=True, cwd=mold_dir, capture_output=True, text=True)
            print(f"  {k} removed from {proj}: state no longer sets it")
    # The sender's display name is this app's brand, re-derived on every deploy so it cannot drift from
    # the product name the overlay writes into the email text (the operator only ever supplies the address).
    cur = pull_env(mold_dir, proj).get("PLATFORM_NOTIFY_FROM", "")
    if cur and cur != REDACTED:
        want = brand_sender(app, cur)
        if want != cur:
            for p_ in (proj, f"{proj}-api", f"{proj}-workflow"): _set_env("PLATFORM_NOTIFY_FROM", want, mold_dir, project=p_)
            print(f"  PLATFORM_NOTIFY_FROM display name set from this app's branding: {want.split(' <')[0]}")
    SHIPPED.clear()
    def run(cmd, env=None, label="", kind="deploy", produces=()):
        # deploy: watched on the API, cancelled if stuck, bounded end to end (vercel_deploy).
        # build: the local eve build, one at a time on this machine, sized to it and to the app, watched for a kill of
        # any of its processes, checked for what it must produce, retried once on an OOM kill (heavy_build).
        if kind == "deploy":
            out = vercel_deploy(cmd, mold_dir, label or cmd, env=env)
        else:
            r = heavy_build(cmd, mold_dir, label or cmd, env=env, produces=produces, who=app_id, out_file=build_out_path(app_id, label or "build"))
            out = (r.stdout or "") + (r.stderr or "")
            if r.returncode: sys.exit(f"{label or cmd} failed:\n" + out.strip()[-1500:])
        return out
    # THE ADDRESSES, before anything is written (mold_v1-239): each project's own production domain, read from Vercel.
    # A project with none yet gets <project>.vercel.app claimed for it, only when nobody serves that name; a taken
    # name is left to Vercel, which names the address itself at the deploy, and it is read back from the deployment.
    api_ = _addr_api(mold_dir, infra); probe_ = _addr_probe(); known = {}
    for role, p_ in _role_projects(proj).items():
        if shared and role != "web": continue
        u_, why_ = vercel_addr.claim(api_, probe_, p_)
        known[role] = u_
        print(f"  address of {p_}: {u_ + ' (Vercel files it under this project)' if u_ else 'not known yet: ' + why_}")
    if not shared:
        # Minted on EVERY deploy and written to both ends at once. It used to be minted only when the main
        # project had no copy, then copied to the workflow project by reading the main project's value back;
        # a write-only (sensitive) copy read back as [SENSITIVE], the copy was refused, and the two projects
        # ran with different tokens: every builder request answered 401 Unauthorized while /api/ops/* worked,
        # and the signed-in lanes measured "the workflow builder did not render" (2026-09-14). Both projects
        # are deployed in this same run, so a fresh value has no window in which one end is stale.
        _wf_tok = subprocess.check_output("openssl rand -hex 32", shell=True, text=True).strip()
        for p_ in (proj, f"{proj}-workflow"): _set_env("TASK_WORKFLOW_SERVICE_TOKEN", _wf_tok, mold_dir, project=p_)
        del _wf_tok; print("minted TASK_WORKFLOW_SERVICE_TOKEN (same value on the web and workflow projects)")
        vals, ev = bring_up_schema(app_id, mold_dir, ds, proj, [proj, f"{proj}-api", f"{proj}-workflow"])
        record_rls(adir, ds, ev)
        # workflow service: its own Next.js app under services/task-workflow
        print("deploying workflow service (services/task-workflow)"); sync_env(WORKFLOW_ENV, vals, f"{proj}-workflow", mold_dir); set_framework(f"{proj}-workflow", "nextjs", mold_dir)
        wf_url = _deployed_address(f"{proj}-workflow", run(f"vercel deploy services/task-workflow --prod --yes --project {proj}-workflow {scope}", label="workflow deploy"), mold_dir, infra)
        SHIPPED.append(("workflow", wf_url))
        disconnect_git(f"{proj}-workflow", mold_dir)
        infra["vercel"]["workflow_url"] = wf_url; print(f"  {wf_url}")
        _set_env("TASK_WORKFLOW_SERVICE_URL", wf_url, mold_dir, project=proj)
        vals = pull_env(mold_dir, proj)
        # eve api: build here with the experimental framework, ship prebuilt
        print("deploying eve api (vercel build --prebuilt)"); sync_env(API_ENV, vals, f"{proj}-api", mold_dir, declared=infra.get("secrets")); set_framework(f"{proj}-api", "eve", mold_dir)
        # sync_env copies only names the api does not hold yet; the public key is the one value that must
        # MATCH the main project's, not merely exist, so it is written every deploy.
        if vals.get("AUTH_JWT_PUBLIC_KEY"): _set_env("AUTH_JWT_PUBLIC_KEY", vals["AUTH_JWT_PUBLIC_KEY"], mold_dir, project=f"{proj}-api"); print(f"  {proj}-api: AUTH_JWT_PUBLIC_KEY set to the main project's current public key")
        _set_env("TASK_WORKFLOW_SERVICE_URL", wf_url, mold_dir, project=f"{proj}-api")
        # The agent trusts the web app's Vercel OIDC token as the platform's service identity only for the web project
        # these settings name (upstream #118: no deployment is hard-coded in the base any more). A function sees only
        # the environment its deployment was BUILT with, so they, and WEB_ORIGIN, go in before the api build.
        _set_env("VERCEL_FRONTEND_TEAM_SLUG", infra["vercel"]["team"], mold_dir, project=f"{proj}-api")
        _set_env("VERCEL_FRONTEND_PROJECT", proj, mold_dir, project=f"{proj}-api")
        if known.get("web"): _set_env("WEB_ORIGIN", _front_door(infra, known["web"], mold_dir), mold_dir, project=f"{proj}-api")
        else: print(f"  {proj}-api: WEB_ORIGIN is written after the web deploy, once Vercel has named the web address")
        print(f"  {proj}-api: trusts {infra['vercel']['team']}/{proj} (production) as the service identity")
        subprocess.run("rm -rf .eve/sandbox-cache/template-locks/vercel .vercel/output", shell=True, cwd=mold_dir)
        env = dict(os.environ, VERCEL_USE_EXPERIMENTAL_FRAMEWORKS="1")
        run(f"vercel build --prod --yes --project {proj}-api {scope} --local-config vercel.eve.json", env=env, label="eve api build", kind="build",
            produces=(".vercel/output/config.json",))     # what `vercel deploy --prebuilt` uploads: without it the build did not finish (mold_v1-247)
        api_url = _deployed_address(f"{proj}-api", run(f"vercel deploy --prebuilt --prod --yes --project {proj}-api {scope}", label="eve api deploy"), mold_dir, infra)
        SHIPPED.append(("api", api_url))
        disconnect_git(f"{proj}-api", mold_dir)
        infra["vercel"]["api_url"] = api_url; print(f"  {api_url}")
        _set_env("NEXT_PUBLIC_EVE_API_URL", api_url, mold_dir, project=proj)
        cfg_main = "vercel.json"
    else:
        # bring_up_schema — and with it the app_rw bootstrap, the coverage pass and the isolation proof —
        # is inside `if not shared`. main() refuses shared_with_live for a multi_org app for exactly that
        # reason; a single_org app on a shared database gets an honest record instead of a silent claim.
        record_rls(adir, ds, {"at": NOW, "backend": ds.get("postgres", {}).get("provider", "supabase"),
                              "mode": rls_mode(ds), "source": "not verified: scope=shared_with_live, the database "
                              "belongs to another application and this deploy neither bootstraps nor gates it"})
        v = load(os.path.join(mold_dir, "vercel.json")); v.pop("crons", None)
        cfg_main = "vercel.nocron.json"; save(os.path.join(mold_dir, cfg_main), v); infra["vercel"]["crons"] = "stripped (shared_with_live)"
    # WEB_ORIGIN has no default in the base (upstream #118); the agent got it before its build above.
    # Point it at this app's own front door: the address Vercel files under the web project (read above), never one
    # made from the project's name. Unknown before a first deploy whose name was taken: written after it, below.
    web_origin = _front_door(infra, known["web"], mold_dir) if known.get("web") else None
    if web_origin:
        for p_ in (proj, f"{proj}-api"): _set_env("WEB_ORIGIN", web_origin, mold_dir, project=p_)
    print("deploying web app")
    # the eve prebuilt output and the build-time env `vercel build` wrote are the api's, not the web app's
    subprocess.run("rm -rf .vercel/output .vercel/static-build .vercel/.env.production.local", shell=True, cwd=mold_dir)
    url = _deployed_address(proj, run(f"vercel deploy . --prod --yes --project {proj} {scope} --local-config {cfg_main}", label="web deploy"), mold_dir, infra)
    SHIPPED.append(("web", url))
    disconnect_git(proj, mold_dir)
    # An app with its own domain (domain.py attach/switch) keeps it as its front door, once Vercel files it under this
    # project: recording the *.vercel.app address would send WEB_ORIGIN, emailed links and the app's agent package
    # back to the old address on every deploy.
    url = _front_door(infra, url, mold_dir)
    infra["vercel"]["production_url"] = url; print(f"  {url}")
    if url != web_origin:
        for p_ in (proj, f"{proj}-api"): _set_env("WEB_ORIGIN", url, mold_dir, project=p_)
        print(f"  WEB_ORIGIN corrected to {url} (takes effect on the next deploy)")
    # verify-production, as the Makefile does
    checks = [("workflow", f"{infra['vercel'].get('workflow_url','')}/api/health"), ("api", f"{infra['vercel'].get('api_url','')}/eve/v1/health"), ("web", f"{url}/api/ops/health")]
    health = {}; running = ("unmeasured", "the web app was not health-checked")
    for name, u in checks:
        if not u.startswith("http"): continue
        mine, why_not = _guard(infra, u, name, mold_dir)
        if not mine:
            health[name] = "not ours"; print(f"  health {name}: NOT READ: {why_not}"); continue
        code, doc, why = _read_health(u)
        health[name] = code or "no answer"; print(f"  health {name}: {health[name]} {u}")
        # READ THE BODY, NOT THE STATUS CODE — and only a body that IS this app's health document.
        # The mold's checkDb returns the BYPASSRLS warning as a `detail` string with ok:true, so the
        # aggregate ok, and the HTTP status, are unaffected: the endpoint answers 200 while announcing
        # that row-level security is not enforced. The status code is structurally incapable of carrying
        # this, which is why a lane report once printed `health.db | pass` next to the warning. The
        # converse matters just as much: a 404/401/500 carries no warning either, and reading that as
        # "no warning" is how an app whose deploy failed could be recorded as isolated.
        if name == "web": running = _rls_from_doc(code, doc, why)
    infra["vercel"]["health"] = health
    if any(v != "200" for v in health.values()): print("WARNING: a health check is not 200; see infrastructure.json vercel.health")
    record_running_app(adir, ds, running)
    print(f"  row-level security, as reported by the app now serving traffic: {running[0]} ({running[1][:160]})")
    return running

# ---- RELEASES: what served before a deploy, the gate after it, and putting it back (Vercel) --------------------------
# Before the three deploys, release_before() records which deployment serves each project's production. After them,
# verify_release() runs the health gate (the three health endpoints deploy_vercel read) and then the smoke test
# (lib/smoke.py: one chat as the operator, in the operator's own workspace). If either fails, rollback_vercel() points
# every project back at its recorded deployment, reads health again, and the deploy ends failed, "rolled back".
#
# WHY ROLLING THE CODE BACK IS SAFE. The database changes BEFORE any deployment, and only additively: bring_up_schema
# applies the migration journal, then plans schema drift with a READ-ONLY dry run that stops the deploy on anything
# that would delete data or drop an index (apply_drift -> _refused), so a live database only ever gains tables,
# columns, indexes and policies, all of which the previous build simply does not read. bootstrap_database reuses the
# deployed app_rw password (no rotation on a redeploy), and a Vercel deployment keeps the environment it was BUILT
# with, so a previous deployment comes back with the DATABASE_URL and the TASK_WORKFLOW_SERVICE_TOKEN pair it was
# built with: the three old deployments agree with each other and with the database. A migration that is not
# additive belongs in the mold as expand-then-contract over two releases, never in one deploy.
#
# AFTER A ROLLBACK Vercel stops promoting new production deployments by itself (autoAssignCustomDomains goes false)
# until one is promoted. A deploy into such a project would build, then answer health from the OLD deployment and
# be recorded live, so promote_new() promotes each project this run deployed whose production did not move.
RELEASE_ROLES = ("workflow", "api", "web")
ROLLBACK_ORDER = ("web", "api", "workflow")      # the front door first
ROLLBACK_WAIT_S = int(os.environ.get("PROVISION_ROLLBACK_WAIT_S") or 180)
ROLLBACK_POLL_S = float(os.environ.get("PROVISION_ROLLBACK_POLL_S") or 5)
RELEASE = {"before": None, "rollback": None}     # this run's record (read by the revert handler in _main)
PREFLIGHT_SESSION_LIFE = 2 * 3600                # a session must outlive the deploy it will check

def _role_projects(proj): return {"workflow": f"{proj}-workflow", "api": f"{proj}-api", "web": proj}

def _vapi(path, mold_dir, method="GET", timeout=60):
    """(returncode, JSON dict, one-line error) from `vercel api`. An answer carrying {"error": ...} is a failure."""
    r = vrun(["vercel", "api", path, "-X", method, "--raw"], cwd=mold_dir, timeout=timeout)
    try: doc = json.loads(r.stdout) if (r.stdout or "").strip() else {}
    except ValueError: doc = {}
    doc = doc if isinstance(doc, dict) else {}
    err = (doc.get("error") or {}).get("message") if isinstance(doc.get("error"), dict) else doc.get("error")
    last = ((r.stderr or r.stdout or "").strip().splitlines() or [""])[-1][:200]
    return (r.returncode or (1 if err else 0)), doc, (err or last)

def production_of(project, mold_dir):
    """What serves `project`'s production right now: {project, project_id, id, created, auto_assign}, or None when
    the project does not exist. id is None for a project with no production deployment yet. Read-only."""
    rc, doc, _ = _vapi(f"/v9/projects/{project}", mold_dir)
    if rc or not doc.get("id"): return None
    t = (doc.get("targets") or {}).get("production") or {}
    return {"project": project, "project_id": doc["id"], "id": t.get("id"), "created": t.get("createdAt") or 0,
            "auto_assign": doc.get("autoAssignCustomDomains") is not False}

def release_before(proj, mold_dir):
    """The deployment serving each of the three projects BEFORE this deploy: what a rollback returns to."""
    return {"at": NOW, "projects": {role: production_of(p, mold_dir) for role, p in _role_projects(proj).items()}}

def _production_deployments(project_id, mold_dir, limit=20):
    """READY production deployments of a project, newest first."""
    _, doc, _ = _vapi(f"/v6/deployments?projectId={project_id}&target=production&state=READY&limit={limit}", mold_dir)
    ds_ = [d for d in doc.get("deployments") or [] if (d.get("state") or d.get("readyState")) == "READY"]
    return sorted(ds_, key=lambda d: d.get("created") or d.get("createdAt") or 0, reverse=True)

def _point_production(rec, dep_id, mold_dir, how):
    """Point one project's production at dep_id (how: rollback | promote) and wait until Vercel says it serves it."""
    path = (f"/v1/projects/{rec['project_id']}/rollback/{dep_id}" if how == "rollback"
            else f"/v10/projects/{rec['project_id']}/promote/{dep_id}")
    rc, _, err = _vapi(path, mold_dir, method="POST", timeout=120)
    if rc: return False, f"Vercel refused the {how}: {err or 'no answer'}"
    deadline = time.monotonic() + ROLLBACK_WAIT_S
    while True:
        now = production_of(rec["project"], mold_dir)
        if now and now.get("id") == dep_id: return True, f"{how} to {dep_id} confirmed"
        if time.monotonic() > deadline:
            return False, f"after {_fmt_s(ROLLBACK_WAIT_S)} production still serves {(now or {}).get('id') or 'nothing readable'}"
        time.sleep(ROLLBACK_POLL_S)

def promote_new(before, mold_dir, shipped):
    """Each project this run deployed must now serve a deployment NEWER than the one recorded before it. After an
    earlier rollback Vercel does not promote by itself: promote the newest READY production deployment and confirm."""
    for role in shipped:
        rec = (before.get("projects") or {}).get(role)
        if not rec or not rec.get("id"): continue           # a first deploy: Vercel promotes it by itself
        now = production_of(rec["project"], mold_dir)
        if now and now.get("id") and now["id"] != rec["id"]: continue
        newer = [d for d in _production_deployments(rec["project_id"], mold_dir)
                 if (d.get("created") or d.get("createdAt") or 0) > (rec.get("created") or 0) and d.get("uid") != rec["id"]]
        if not newer:
            sys.exit(f"{rec['project']}: the deploy finished but no newer production deployment exists, so it is not serving.")
        ok, why = _point_production(rec, newer[0]["uid"], mold_dir, "promote")
        print(f"  {rec['project']}: production was held on an earlier rollback; {why}")
        if not ok: sys.exit(f"{rec['project']}: the new deployment could not be put in front of traffic: {why}")

def _health_checks(infra):
    v = infra.get("vercel") or {}
    return [("workflow", f"{v.get('workflow_url', '')}/api/health"), ("api", f"{v.get('api_url', '')}/eve/v1/health"),
            ("web", f"{v.get('production_url', '')}{HEALTH_PATH}")]

def read_health_now(infra):
    """{name: "200" | other code | "no answer"} for the endpoints this app has addresses for. Read-only."""
    out = {}
    for name, u in _health_checks(infra):
        if not u.startswith("http"): continue
        if infra.get("target") == "vercel" and not _guard(infra, u, name)[0]: out[name] = "not ours"; continue
        code, _, _ = _read_health(u); out[name] = code or "no answer"
    return out

def rollback_vercel(app_id, infra, before, mold_dir, why, roles=None, by="the deploy's own gate"):
    """Point every project (or `roles`) back at the deployment recorded before this run, front door first, then read
    health again. Returns the record, also kept in infrastructure.json vercel.rollback. Never raises SystemExit
    itself (a vrun deadline is caught and recorded): the caller decides how the run ends."""
    rec = {"at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "by": by, "why": why[:300], "projects": {}}
    print(f"rolling back ({why[:160]})")
    for role in ROLLBACK_ORDER:
        if roles is not None and role not in roles: continue
        b = (before.get("projects") or {}).get(role)
        if not b or not b.get("id"):
            rec["projects"][role] = "nothing to roll back to: no production deployment before this one"; continue
        try:
            now = production_of(b["project"], mold_dir)
            if now and now.get("id") == b["id"]: rec["projects"][role] = f"already serving {b['id']}"; continue
            ok, detail = _point_production(b, b["id"], mold_dir, "rollback")
        except SystemExit as e: ok, detail = False, str(e)[:200]
        rec["projects"][role] = f"rolled back to {b['id']}" if ok else f"NOT rolled back: {detail}"
        print(f"  {b['project']}: {rec['projects'][role]}")
    rec["health"] = read_health_now(infra)
    for k, v in rec["health"].items(): print(f"  health after rollback {k}: {v}")
    moved = [v for v in rec["projects"].values() if v.startswith(("rolled back", "already serving"))]
    broken = [k for k, v in rec["projects"].items() if v.startswith("NOT")]
    rec["result"] = ("rolled back" if moved and not broken and all(v == "200" for v in rec["health"].values())
                     else "rolled back, but health is not all 200" if moved and not broken
                     else "nothing to roll back to" if not moved and not broken else "rollback FAILED")
    infra.setdefault("vercel", {})["rollback"] = rec
    RELEASE["rollback"] = rec
    return rec

def _smoke_record(res):
    return {k: res.get(k) for k in ("result", "detail", "at", "seconds", "workspace_list", "cleanup") if res.get(k) is not None}

def google_signin_now(app_id, app, infra, adir, quiet=False):
    """Does "Continue with Google" work on what serves now (lib/google_signin.py, mold_v1-242)? One reading, recorded
    in infrastructure.json google_sign_in.check, printed as one of three results: works directly, works through the
    hub, or NOT WORKING with the steps to fix it. -> (result dict, regressed). `regressed`: it worked at the last
    reading that said either way and does not now; the caller fails on that. A first NOT WORKING is a warning, and
    a reading that could not be made is neither. Reads only: public GETs to the app, its hub and Google.

    Before the reading, an app that signs in through a hub has its address put on that hub's list in state
    (sync_return): the address is only known once the app has deployed. That changes the HUB app's state file and
    nothing that runs; the hub starts answering at its own next deploy, which is never started from here."""
    said = []
    hub_id = ((infra.get("google_sign_in") or {}).get("hub") or {}).get("app_id")
    if hub_id and hub_id != app_id and google_signin.app_address(infra):
        hub_path = os.path.join(ST, "application", hub_id, "infrastructure.json")
        if os.path.isfile(hub_path):
            hub_infra = load(hub_path); before = json.dumps(hub_infra.get("google_sign_in"), sort_keys=True)
            lines = google_signin.sync_return(app_id, infra, hub_id, hub_infra, app=app, now=NOW)
            if json.dumps(hub_infra.get("google_sign_in"), sort_keys=True) != before:
                save(hub_path, hub_infra); said = lines
    res = google_signin.check(app_id, infra, hub_candidate=google_signin.hub_candidate(app_id, infra, os.path.join(ST, "application")))
    regressed = google_signin.record(infra, res)
    save(os.path.join(adir, "infrastructure.json"), infra)
    AR.detail("google_sign_in", dict(infra["google_sign_in"]["check"], regressed=regressed, next=res.get("next") or []))
    if not quiet:
        bang = res["result"] == "not_working"
        print(("\n" + "!" * 100 + "\n" if bang else "") + google_signin.line(res)
              + ("\n  REGRESSION: it worked when it was last checked" if regressed else ""))
        for l in said + (res.get("next") or []): print("  " + l)
        if bang: print("!" * 100)
    return res, regressed

def google_signin_tail(app_id, res, regressed):
    """The words a summary carries about Google sign-in, and the exit a regression forces."""
    words = google_signin.line(res)
    if regressed: words += " REGRESSION: it worked when it was last checked."
    how = f"python3 .claude/scripts/provision.py {app_id} --google-signin"
    return words, (f" To see the steps again: {how}" if res.get("result") == "not_working" else "")

def smoke_now(app_id, app, infra, adir, key):
    """`provision.py <app> --smoke`: lib/smoke.py once, against what serves now at infra[key].production_url (key is
    "vercel" or "vm_remote"); the result is recorded in infrastructure.json <key>.smoke and nothing is ever rolled back.
    Then the Google sign-in check (google_signin_now), on every outcome of the chat.
    Exit 0 pass, 1 fail (the chat failed, or Google sign-in REGRESSED: it worked at the last check and does not now),
    3 (stop_for_human, `needs` names the sign-in code and how to get it) needs a sign-in."""
    import smoke
    url = (infra.get(key) or {}).get("production_url")
    res = smoke.check(app_id, app, infra, url=url)
    infra.setdefault(key, {})["smoke"] = _smoke_record(res); save(os.path.join(adir, "infrastructure.json"), infra)
    print(f"smoke {res['result']}: {res['detail']}")
    AR.detail("smoke", infra[key]["smoke"])
    g, regressed = google_signin_now(app_id, app, infra, adir)
    gwords, ghow = google_signin_tail(app_id, g, regressed)
    if res["result"] == "needs_sign_in":
        AR.need("code", "one-time sign-in code", smoke.sign_in_how(app_id)); stop_for_human(f"{app_id}: needs a sign-in: {res['detail']}\n  {gwords}{ghow}")
    AR.note(summary=f"{app_id}: smoke {res['result']}: {res['detail'][:200]}. {gwords}", **({"next": ghow.strip()} if ghow else {}))
    return 0 if res["result"] == "pass" and not regressed else 1

def verify_release(app_id, app, infra, ds, adir, mold_dir, before):
    """After the three deploys, before anything is recorded stamped: the health gate, then the smoke test. A failure of
    either rolls every project back and ends the run with SystemExit("... rolled back ..."). Returns the smoke result
    (pass, or needs_sign_in when no session is on hand: the caller finishes with exit 3)."""
    import smoke
    promote_new(before, mold_dir, [n for n, _ in SHIPPED])
    health = infra.get("vercel", {}).get("health") or {}
    bad = [f"{k} answered {v}" for k, v in health.items() if v != "200"] or ([] if health else ["no health endpoint was read"])
    if bad:
        why = "the health check failed (" + ", ".join(bad) + ")"
    else:
        print("smoke test: one chat as the operator, in the operator's own workspace")
        res = smoke.check(app_id, app, infra)
        infra["vercel"]["smoke"] = _smoke_record(res)
        print(f"  smoke {res['result']}: {res['detail'][:200]}")
        if res["result"] != "fail": return res
        why = f"the smoke test failed ({res['detail'][:200]})"
    rb = rollback_vercel(app_id, infra, before, mold_dir, why)
    save(os.path.join(adir, "infrastructure.json"), infra)
    back = "; ".join(f"{k}: {v}" for k, v in rb["projects"].items())
    sys.exit(f"{app_id}: the deploy failed and was {rb['result']}: {why}. {back}. Health now: "
             + ", ".join(f"{k} {v}" for k, v in rb["health"].items())
             + f".\n  The previous version is serving again. Fix the cause, then: python3 .claude/scripts/provision.py {app_id} --deploy")

def rollback_by_hand(app_id, app, infra, adir, mold_dir):
    """--rollback: every project back to its PREVIOUS production deployment, front door first, health read again, the
    app recorded `reverted` so the next deploy is asked for. Previous = what served before the last deploy started
    (infrastructure.json vercel.release.before), when that is still a READY deployment other than the current one;
    otherwise the newest READY production deployment older than the current one. The record comes first because a
    deploy the gate rolled back was in production for a moment, and "the newest older one" would be that broken one."""
    proj = infra["vercel"]["project"]; before = {"projects": {}}
    recorded = (infra["vercel"].get("release") or {}).get("before") or {}
    for role, p in _role_projects(proj).items():
        cur = production_of(p, mold_dir)
        if not cur or not cur.get("id"): continue
        ready = _production_deployments(cur["project_id"], mold_dir)
        pick = next((d for d in ready if d.get("uid") == recorded.get(role) and d.get("uid") != cur["id"]), None)
        pick = pick or next((d for d in ready if d.get("uid") != cur["id"]
                             and (d.get("created") or d.get("createdAt") or 0) < (cur.get("created") or 0)), None)
        if pick: before["projects"][role] = dict(cur, id=pick["uid"], created=pick.get("created") or 0)
        else: print(f"  {p}: no earlier production deployment to roll back to; left as it is")
    if not before["projects"]:
        sys.exit(f"{app_id}: none of its projects has an earlier production deployment, so there is nothing to roll back to. Nothing was changed.")
    rb = rollback_vercel(app_id, infra, before, mold_dir, "rolled back by hand (provision.py --rollback)", by="the operator (--rollback)")
    save(os.path.join(adir, "infrastructure.json"), infra)
    if rb["result"] != "rollback FAILED":
        _revert(adir, app, f"rolled back by hand to the previous production deployment ({rb['result']}); redeploy once the cause is fixed")
    print(f"{app_id}: {rb['result']}. " + "; ".join(f"{k}: {v}" for k, v in rb["projects"].items()))
    AR.detail("rollback", rb)
    AR.note(summary=f"{app_id}: {rb['result']} to the previous production deployment.",
            next=f"Fix the cause, then redeploy: python3 .claude/scripts/provision.py {app_id} --deploy")
    return 0 if rb["result"] == "rolled back" else 1

def google_signin_cli(app_id, a, app, infra, adir, dry):
    """--google-signin: the check on its own (exit 0 works or could not be checked, 1 NOT working).
    --google-hub <other_app>|off: set or clear this app's sign-in hub in state. Deploys nothing, touches no running
    app: each side takes it up at its own next deploy, and it says which deploys those are."""
    if "--google-hub" in a:
        i = a.index("--google-hub")
        hub_id = a[i + 1] if i + 1 < len(a) and not a[i + 1].startswith("-") else ""
        if not hub_id: sys.exit(f"--google-hub needs the app that will do the Google part, e.g. --google-hub <other_app_id>, or `off`")
        cur = ((infra.get("google_sign_in") or {}).get("hub") or {}).get("app_id")
        other_id = cur if hub_id == "off" else hub_id
        other_path = os.path.join(ST, "application", other_id, "infrastructure.json") if other_id else ""
        if hub_id != "off" and not os.path.isfile(other_path):
            sys.exit(f"{hub_id}: no such application. Registered: {', '.join(sorted(x for x in os.listdir(os.path.join(ST, 'application')) if x != 'app_id'))}")
        other = load(other_path) if other_path and os.path.isfile(other_path) else None
        if hub_id == "off": good, said = True, google_signin.clear_hub(app_id, infra, other)
        else: good, said = google_signin.set_hub(app_id, infra, hub_id, other, app=app, now=NOW)
        for l in said: print(l)
        if not good:
            AR.note(summary=f"{app_id}: the sign-in hub was not set: {said[0][:300]}"); return 1
        if dry: print("dry run: nothing was written."); return 0
        save(os.path.join(adir, "infrastructure.json"), infra)
        if other is not None: save(other_path, other)
        AR.detail("google_sign_in", infra.get("google_sign_in"))
        AR.note(summary=f"{app_id}: " + " ".join(said)[:600])
        return 0
    res, regressed = google_signin_now(app_id, app, infra, adir)
    words, how = google_signin_tail(app_id, res, regressed)
    AR.note(summary=f"{app_id}: {words}", **({"next": "\n".join(res.get("next") or [])} if res.get("next") else {}))
    return 1 if res["result"] == "not_working" else 0

def smoke_how(app_id):
    import smoke
    return smoke.sign_in_how(app_id)

def smoke_preflight(app_id, app, infra, before):
    """Before a REDEPLOY (something serves already): a session must be on hand, with life enough to outlive the deploy,
    and the app now serving must accept it. Otherwise stop here, exit 3, nothing deployed. A first deploy has no app
    to sign in to yet; its smoke test asks for the sign-in after it (exit 3, the app deployed and healthy)."""
    import smoke
    if not any((r or {}).get("id") for r in before["projects"].values()): return
    # An app that never finished a deploy (not `stamped`: a first deploy that failed, reverted) serves nobody yet, so
    # it is treated as a first deploy: deploy, then ask for the sign-in after it (exit 3, deployed and healthy).
    # Only an app that is live (stamped) needs the sign-in before it is redeployed (2026-10-12, example_compliance).
    if app.get("status") != "stamped":
        print(f"  sign-in: not needed before this deploy ({app_id} is {app.get('status') or 'not stamped'}, not live); "
              f"the smoke test after it asks for one if none is on hand"); return
    tok, _, why = smoke.session_for(app_id, app.get("mold_id"), min_life=PREFLIGHT_SESSION_LIFE)
    url = smoke.app_url(infra)
    if tok and not url: return
    if tok and infra.get("target") == "vercel":
        mine, why_not = _guard(infra, url, "web")
        if not mine: sys.exit(f"{app_id}: {why_not}. Nothing was deployed.")
    if tok:
        state, why2, _ = smoke.workspaces(url, tok, smoke.operator_workspace(app))
        if state == "ok": print(f"  smoke test ready: {why2}"); return
        if state == "fail": print(f"  note: the app serving now did not list workspaces ({why2}); deploying, and the smoke test after it decides"); return
        why = why2
    AR.need("code", "one-time sign-in code", smoke.sign_in_how(app_id))
    stop_for_human(f"{app_id}: needs a sign-in before it is redeployed: {why}. After the deploy the factory opens the app "
                   f"as you and asks one question, and rolls back if it does not answer; that needs your sign-in. "
                   f"Nothing was deployed.\n  {smoke.sign_in_how(app_id)}\n  Then: python3 .claude/scripts/provision.py {app_id} --deploy")

def dry_run_gates(app_id, app, infra, proj, mold_dir):
    """What `--deploy` decides before it starts, read now and changing nothing: the mold CI gate and the sign-in a
    redeploy needs (`--deploy --dry-run`)."""
    import smoke
    try: v = deploy_gate.check(app.get("mold_id"))
    except SystemExit as e: v = {"ok": False, "message": str(e)}
    print(f"  mold checks (read now): {v.get('message')}" + ("" if v.get("ok") else
          ' -> a real --deploy refuses unless the operator gives --allow-unverified-mold "<reason>" again (an earlier '
          'override stays on record and is never reused)'))
    before = release_before(proj, mold_dir)
    serving = [r for r, x in before["projects"].items() if (x or {}).get("id")]
    if not serving: return print("  a first deploy: the operator's sign-in for the smoke test is asked for after it")
    tok, where, why = smoke.session_for(app_id, app.get("mold_id"), min_life=PREFLIGHT_SESSION_LIFE)
    print(f"  a redeploy ({', '.join(serving)} serve now): " + (f"the operator's sign-in is on hand ({where})" if tok else
          f"needs the operator's sign-in first ({why}); --deploy stops with exit 3 before deploying anything"))

def rename_projects(app_id, infra, adir, mold_dir, new, dry):
    """`--rename-projects NEW [--dry-run]` (mold_v1-239): the app's three projects renamed to NEW, NEW-api, NEW-workflow
    when those names are free on vercel.app and in this team, and NEW*.vercel.app attached to them. A rename keeps the
    project (id, deployments, env, database, Blob store, the domains it had); nothing is deleted. Then state and the
    URL-valued env are rewritten from the addresses READ BACK from Vercel; they reach traffic with the next deploy."""
    new = vercel_addr.slug(new); old = infra["vercel"]["project"]
    if new == old: sys.exit(f"{app_id}: its projects are already named {old}. Nothing was changed.")
    olds, news = _role_projects(old), _role_projects(new)
    if set(news.values()) & set(LIVE_PROJECTS): sys.exit(f"{new} is a live project's name. Nothing was changed.")
    api = _addr_api(mold_dir, infra); probe = _addr_probe()
    metas = {r: vercel_addr.project(api, p) for r, p in olds.items()}
    gone = [olds[r] for r, m in metas.items() if not m]
    if gone: sys.exit(f"{app_id}: {', '.join(gone)} could not be read in this team, so nothing is renamed. Nothing was changed.")
    base, report = vercel_addr.free_base(api, probe, new, [])
    if not base: sys.exit(f"{app_id}: refusing to rename to {new}: {'; '.join(report[0][1])}. Nothing was changed.")
    print(("--rename-projects --dry-run, would do:" if dry else "about to do:"))
    for r in RELEASE_ROLES: print(f"  - rename {olds[r]} -> {news[r]} (the same project {metas[r]['id']}: deployments, env, database and domains stay)")
    print(f"  - attach {', '.join(n + vercel_addr.suffix() for n in news.values())} (nobody serves those names now); the addresses they have now stay attached")
    print("  - state: infrastructure.json vercel.project and vercel.name_history, and the three URLs, read back from Vercel")
    print("  - env on the projects, from the addresses read back: WEB_ORIGIN (web, api), NEXT_PUBLIC_EVE_API_URL (web), "
          "TASK_WORKFLOW_SERVICE_URL (web, api), VERCEL_FRONTEND_PROJECT (api); the next deploy puts them in front of traffic")
    if dry: print("dry run: nothing was changed."); return 0
    for r in RELEASE_ROLES:
        rc, doc = api(f"/v9/projects/{metas[r]['id']}", "PATCH", {"name": news[r]})
        got = vercel_addr.project(api, news[r])
        if rc or not got or got.get("id") != metas[r]["id"]:
            sys.exit(f"{app_id}: renaming {olds[r]} to {news[r]} did not take ({doc.get('error') or 'no answer'}). Renamed so far: see "
                     f"vercel.name_history; state still names {infra['vercel']['project']}.")
        print(f"  renamed {olds[r]} -> {news[r]}")
    infra["vercel"]["project"] = new
    infra["vercel"].setdefault("name_history", []).append({"at": NOW, "from": old, "to": new, "why": (
        f"{old}.vercel.app / {old}-api.vercel.app answered another account's site; the projects were renamed to names nobody holds")})
    save(os.path.join(adir, "infrastructure.json"), infra)
    for r in RELEASE_ROLES:
        host = news[r] + vercel_addr.suffix()
        if host in (vercel_addr.project_domains(api, metas[r]["id"]) or []): continue
        rc, doc = api(f"/v10/projects/{metas[r]['id']}/domains", "POST", {"name": host})
        print(f"  {news[r]}: " + (f"{host} attached" if not rc else f"{host} NOT attached: {doc.get('error')}"))
    record_addresses(app_id, infra, adir, mold_dir)
    print(f"{app_id}: projects renamed to {new}; addresses read back from Vercel and recorded. Next: python3 .claude/scripts/provision.py {app_id} --deploy --dry-run")
    return 0

def record_addresses(app_id, infra, adir, mold_dir, wait=None):
    """`--fix-addresses` (and the end of --rename-projects), mold_v1-239: each project's production address read back
    from Vercel and verified as ours, recorded in infrastructure.json, and the URL-valued env rewritten from them on the
    app's own projects (WEB_ORIGIN, NEXT_PUBLIC_EVE_API_URL, TASK_WORKFLOW_SERVICE_URL, VERCEL_FRONTEND_PROJECT). An
    address that cannot be verified is removed from state and its env left alone. The next deploy puts the env in
    front of traffic (a deployment keeps the env it was built with)."""
    new = infra["vercel"]["project"]; news = _role_projects(new); api = _addr_api(mold_dir, infra)
    got, deadline = {}, time.monotonic() + (ADDRESS_WAIT_S if wait is None else wait)
    while True:
        for r in RELEASE_ROLES:
            if got.get(r): continue
            u, _ = vercel_addr.production_address(api, news[r])
            if u: got[r] = u
        if len(got) == 3 or time.monotonic() > deadline: break
        time.sleep(ADDRESS_POLL_S)
    for r in RELEASE_ROLES: print(f"  address of {news[r]}: {got.get(r) or 'NOT verified yet (the next deploy reads it back)'}")
    v = infra["vercel"]
    for r, k in (("workflow", "workflow_url"), ("api", "api_url"), ("web", "production_url")):
        if got.get(r):
            if not (r == "web" and v.get("custom_domain") and v.get("production_url") == f"https://{v['custom_domain']}"): v[k] = got[r]
        else: v.pop(k, None)
    save(os.path.join(adir, "infrastructure.json"), infra)
    web, apiu, wf = v.get("production_url"), v.get("api_url"), v.get("workflow_url")
    for name, val, where in (("WEB_ORIGIN", web, ("web", "api")), ("NEXT_PUBLIC_EVE_API_URL", apiu, ("web",)),
                             ("TASK_WORKFLOW_SERVICE_URL", wf, ("web", "api")), ("VERCEL_FRONTEND_PROJECT", new, ("api",))):
        if not val: print(f"  {name}: not written (its address is not verified yet)"); continue
        for r in where: _set_env(name, val, mold_dir, project=news[r])
        print(f"  {name} = {val} on {', '.join(news[r] for r in where)}")
    AR.detail("addresses", got)
    return got

ARTIFACT_HEADER = """# GENERATED by .claude/scripts/provision.py from state/application/{app_id}/*.json.
# REGENERATED ON EVERY RUN (--check and --verify-db alike) — edit this file and your edit is gone.
# The one sanctioned hand-edit seam is docker-compose.override.yml, which is never generated. Compose
# merges it AUTOMATICALLY ONLY when you run compose from this directory, so that is how the factory
# runs it too (`localpg.up` shells out to `docker compose up -d` with cwd here): an override written
# beside this file governs the database `--verify-db` brings up, not just manual runs. An explicit
# `docker compose -f <this file>` silently drops the override — do not use that form.
#
# WHAT THIS IS: {app_id}'s LOCAL database, for the five testing lanes and for schema rehearsals on
# this box. WHAT IT IS NOT: a deployment of the application. mold_v1 is three deployables plus four
# cron schedules plus a Vercel-injected OIDC identity that durable-workflow auto-resume needs, and
# giving the VM a non-Vercel identity means editing the mold, which HARD RULE 1 forbids. The one
# committed deploy target is vercel — see infra/vm/README.md.
#
# NO HOST PORT, EVER. Postgres listens on {port} INSIDE the container, on the private network
# {net}, which is also what makes .bootstrap-supabase.mjs's hardcoded port 6543 a no-op.
# This droplet has no firewall (ufw inactive, iptables -P INPUT ACCEPT); a published port here is on
# the public internet within minutes.
"""

GENERATED_FILES = ("docker-compose.yml", ".env.example", "README.md")
def generate_local_artifact(app_id, mold_dir, secrets, ds, infra):
    """Rewrite THESE THREE FILES from state on every run: docker-compose.yml, .env.example, README.md.

    They used to be written only `if not os.path.exists(...)`, so from the first write onward the factory
    stopped describing the app: a hand-edited compose survived a re-run byte-identical, and — worse —
    the frozen build context meant a BRANDED app silently rebuilt the unbranded mold. Nothing about
    those three is conditional now; drift is impossible by construction.

    WHAT IS NOT GENERATED, AND MUST NEVER BE. `.pg-admin` (the cluster superuser password) and
    `pg/server.{crt,key}` also live in this directory, and they are NOT derivable from state: Postgres
    stores the password inside the data directory at initdb time, so that file is the only copy of the
    credential that opens the volume. Calling the whole directory "pure generated output" is what made
    it look safe to clear or recreate — and losing .pg-admin used to be SILENT: ensure_local_secrets
    minted a fresh password, this function reported success, and the running database then refused every
    connection. localpg._pw now refuses to mint a second password over an existing volume, and the
    self-signed TLS pair is regenerated as a pair (it is derivable, so losing it costs nothing)."""
    sys.path.insert(0, os.path.join(ROOT, ".claude/scripts/lib")); import localpg
    pg = ds.get("postgres", {})
    if pg.get("provider") != "self_hosted":
        # This artifact IS a self_hosted database. Writing one for an app whose state names a managed
        # provider would describe a database the application does not have. main() gates this too; the
        # refusal lives here as well because the artifact and the state are one fact.
        sys.exit(f'{app_id}: refusing to generate a local Postgres artifact for an app whose '
                 f'datastores.postgres.provider is "{pg.get("provider")}". Set it to "self_hosted" to verify '
                 f'locally, or set infrastructure.target to "vercel" to run it on {pg.get("provider")}.')
    d = localpg.appdir(app_id)          # creates the directory AND its .gitignore, in that order
    hdr = ARTIFACT_HEADER.format(app_id=app_id, port=localpg.PORT, net=localpg.net(app_id))
    open(os.path.join(d, "docker-compose.yml"), "w").write(hdr + f"""
name: {localpg.net(app_id)}
services:
  db:
    image: {localpg.IMAGE}
    container_name: {localpg.cont(app_id)}
    command: ["-c","port={localpg.PORT}","-c","ssl=on","-c","hba_file=/certs/pg_hba.conf","-c","ssl_cert_file=/certs/server.crt","-c","ssl_key_file=/certs/server.key","-c","password_encryption=scram-sha-256","-c","max_connections=200"]
    environment:
      POSTGRES_DB: {localpg.dbname(app_id)}
      POSTGRES_PASSWORD_FILE: /run/secrets/pg-admin
    secrets: [pg-admin]
    volumes:
      - {localpg.vol(app_id)}:/var/lib/postgresql/data
      - ./pg:/certs:ro
    networks:
      default: {{aliases: [db]}}
    restart: unless-stopped
    healthcheck:
      test: ["CMD","pg_isready","-p","{localpg.PORT}","-U","postgres"]
      interval: 5s
      timeout: 3s
      retries: 30
secrets:
  pg-admin:
    file: ./.pg-admin
volumes:
  {localpg.vol(app_id)}:
    name: {localpg.vol(app_id)}      # pin it: compose would otherwise prefix the project name and
                                     # `localpg.py up` and `docker compose up` would use two different data dirs
networks:
  default:
    name: {localpg.net(app_id)}
""")
    open(os.path.join(d, ".env.example"), "w").write(
        f"# secret NAMES only — values are generated or read from your terminal, never typed into this file\n"
        f"# provider: {pg.get('provider','?')}   scope: {pg.get('scope','?')}   deploy target: {infra.get('target','?')}\n"
        + "".join(f"{s}=\n" for s in secrets))
    localpg.ensure_local_secrets(app_id)   # .pg-admin + pg/server.{crt,key}: the compose file's own inputs,
                                           # without which `docker compose up` fails on a bind-mount that
                                           # does not exist. The artifact is runnable the moment it exists.
    open(os.path.join(d, "README.md"), "w").write(f"""<!-- GENERATED; see infra/vm/README.md -->
# {app_id} — local database artifact

    python3 .claude/scripts/provision.py {app_id} --verify-db   # up, full mold chain, app_rw proof
    (cd infra/vm/apps/{app_id} && docker compose up -d)         # the database alone, nothing else
    python3 .claude/scripts/lib/localpg.py down {app_id}

Provider `{pg.get('provider','?')}`. No host port: `docker port {localpg.cont(app_id)}` is empty by
design. Hand edits go in `docker-compose.override.yml` here, and both commands above honour it —
`docker compose -f <file>` from elsewhere would silently ignore it, so run compose from this directory.
GENERATED, REWRITTEN ON EVERY RUN: docker-compose.yml, .env.example, README.md. Edit those and the
edit is gone. NOT generated and NOT derivable from state: `.pg-admin` (this cluster's superuser
password) and `pg/server.key` (TLS private key) — both ignored by this directory's .gitignore and by
the root one, never committed, and never rewritten by a regeneration. `.pg-admin` is the ONLY copy of
the password baked into volume {localpg.vol(app_id)}: lose it and nothing can open that volume again, so provisioning
refuses rather than quietly mint a second one. Rebuild from scratch with
`python3 .claude/scripts/lib/localpg.py down {app_id}` (deletes the data) then `--verify-db`.
""")
    return d

def _vm_env(app_id, pairs):
    """Write values into the app's own gitignored env file, 0600. This is the vm_env_file secret store:
    the same contract as Vercel env, on a box the factory owns. Values never enter state or the repo."""
    f = os.path.join(ROOT, "infra/vm/apps", app_id, ".env"); os.makedirs(os.path.dirname(f), exist_ok=True)
    keep = [l for l in (open(f).read().splitlines() if os.path.exists(f) else []) if l.split("=")[0] not in pairs]
    old = os.umask(0o077)
    try: open(f, "w").write("\n".join(keep + [f"{k}={v}" for k, v in pairs.items()]) + "\n")
    finally: os.umask(old)
    os.chmod(f, 0o600)

def _vm_runner(app_id, mold_dir):
    """How to run .claude/scripts/lib/*.mjs against the SELF_HOSTED backend: inside node:24 on the app's
    private docker network, with the mold's node_modules mounted read-only beside the script. Node
    resolves a bare import from the script's own directory upward, so /node_modules serves /factory-lib
    without writing anything into the mold (HARD RULE 1). Same scripts, same checks, both backends."""
    sys.path.insert(0, os.path.join(ROOT, ".claude/scripts/lib")); import localpg
    return lambda script, env: localpg.run(app_id, f"node /factory-lib/{script}", mold_dir, env,
        extra=["-v", f"{os.path.join(ROOT, '.claude/scripts/lib')}:/factory-lib:ro",
               "-v", f"{os.path.join(mold_dir, 'node_modules')}:/node_modules:ro"])

def verify_db(app_id, mold_dir, ds, adir, infra):
    """Stand up the app's LOCAL Postgres and run the whole mold chain against it, then prove the URL.

    This is what `target: vm` buys: a real database the lanes can run against, on a private network,
    with no credential of the user's involved anywhere."""
    sys.path.insert(0, os.path.join(ROOT, ".claude/scripts/lib")); import localpg
    prov = ds.get("postgres", {}).get("provider")
    if prov != "self_hosted":
        # --verify-db brings up a local container and writes ITS url as this app's DATABASE_URL. Doing
        # that for an app whose state names a managed provider hands the app a database its own state
        # does not describe, and records an isolation proof measured on the wrong backend.
        sys.exit(f'{app_id}: --verify-db verifies a LOCAL database, but datastores.postgres.provider is '
                 f'"{prov}". Nothing was started. Set it to "self_hosted" to verify locally, or run this app '
                 f'on {prov} with infrastructure.target "vercel".')
    localpg.up(app_id); adm = localpg.url(app_id)
    envloc = os.path.join(mold_dir, ".env.local"); saved = open(envloc).read() if os.path.exists(envloc) else None
    envsup = os.path.join(mold_dir, ".env.supabase")
    try:
        _seed_env_local(envloc)
        with open(envsup, "w") as f: f.write(f"SUPABASE_POSTGRES_URL_NON_POOLING={adm}\n")
        os.chmod(envsup, 0o600)
        # The same chain, in the same order (SCHEMA_CHAIN), as the managed lane: a VM database the lanes
        # run against while a previous build still serves is just as live as a Neon one.
        mode = rls_mode(ds); run = _vm_runner(app_id, mold_dir)
        hint = f"python3 .claude/scripts/provision.py {app_id} --verify-db"
        sh = lambda cmd, env: localpg.run(app_id, cmd, mold_dir, env)
        got = {}
        def mold(label, cmd, env):
            def step():
                r = sh(cmd, env)
                msg = [l for l in (r.stdout + r.stderr).splitlines() if l.strip() and not l.lstrip().startswith("at ") and not l.startswith("npm notice")]
                print(f"  {label}: " + (msg[-1][:150] if msg else "ok"))
                if r.returncode: sys.exit(f"{label} failed:\n" + "\n".join(msg[-12:]))
            return step
        def bootstrap():
            mold("rls + app_rw", "node .bootstrap-supabase.mjs", {})()
            m = re.search(r'^DATABASE_URL="?([^"\n]+)"?', open(envloc).read(), re.M)
            if not m: sys.exit("bootstrap did not write an app_rw DATABASE_URL into .env.local")
            got["app_url"] = m.group(1)
        def hold():
            if mode != "off": print("  deploy window: " + json.dumps(_window(run, "hold", adm, mode, hint))[:160])
        def release():
            if mode != "off": _window(run, "release", adm, mode, hint)
        def prove():
            got["ev"] = _verify_app_rw(run, got["app_url"], mode, "self_hosted", "provision.py --verify-db", hint)
        def push(): got["pushed"] = push_schema(sh, run, adm, mode, hint)
        def drift():
            if not got["pushed"]: apply_drift(sh, run, adm, mode, hint)
        _run_chain({"hold": hold, "push": push, "drift": drift,
                    "migrate": mold("migration journal", "node scripts/migrate-production.mjs", {"DATABASE_URL": adm, "DATABASE_URL_UNPOOLED": adm}),
                    "bootstrap": bootstrap, "task-workflow": mold("task-workflow", "npm run db:migrate:task-workflows", {}),
                    "cover": lambda: _rls_cover(run, adm, mode, hint), "release": release, "prove": prove,
                    "publish": lambda: None})      # published below, into infra/vm/apps/<id>/.env
        ev = got["ev"]
        # The same reading the vercel lane takes: a vm app serves nothing, so this records `unmeasured`
        # with the reason — the honest verdict, and the one the schema and validate expect to find here.
        ev["running_app"], ev["running_app_detail"] = _health_rls(infra)
        record_rls(adir, ds, ev)
        _vm_env(app_id, {"POSTGRES_ADMIN_URL": adm, "DATABASE_URL": got["app_url"]})
        envf = os.path.join(ROOT, "infra/vm/apps", app_id, ".env")
        have = {l.split("=", 1)[0] for l in open(envf) if "=" in l and l.split("=", 1)[1].strip()}
        halves = {"AUTH_JWT_PRIVATE_KEY", "AUTH_JWT_PUBLIC_KEY"} & have
        if len(halves) < 2:
            # The same pair the vercel lane mints (provision_datastores), kept across re-runs like .pg-admin:
            # a re-mint would orphan every session the lanes signed with the old key. It is what lets
            # lib/session.py sign in as this app's own operator identity on this box (mold_v1-040). Kept only as a PAIR:
            # a file holding one half (a partial write, a hand edit) gets BOTH re-minted, because a private
            # key without its public half signs sessions the mold can never verify, and keeping it would
            # print "key pair" for a file that has none.
            priv, pub = mint_jwt_pair()
            _vm_env(app_id, {"AUTH_JWT_PRIVATE_KEY": priv, "AUTH_JWT_PUBLIC_KEY": pub})
            print("generated AUTH_JWT key pair" + (f" (re-minted both: only {halves.pop()} was present)" if halves else ""))
        print(f"verified: {app_id}'s local database is ready (no host port; `docker port {localpg.cont(app_id)}` is empty)")
        print(f"  DATABASE_URL, POSTGRES_ADMIN_URL and the AUTH_JWT key pair written to infra/vm/apps/{app_id}/.env — 0600, and ignored by\n"
              f"  both infra/vm/apps/{app_id}/.gitignore and the root .gitignore, as are .pg-admin and pg/server.key")
    finally:
        if os.path.exists(envsup): os.remove(envsup)
        if saved is None:
            if os.path.exists(envloc): os.remove(envloc)
        else: open(envloc, "w").write(saved)

VM_NOT_A_DEPLOY_TARGET = (
  '{app_id}: target "vm" is a LOCAL VERIFICATION target, not a deploy target (infra/vm/README.md: mold_v1 is\n'
  'three deployables, four cron schedules and a Vercel-injected OIDC identity that durable-workflow resume\n'
  'needs — giving the VM a non-Vercel identity means editing the mold, which is forbidden). Nothing on this\n'
  'box can deploy it, and nothing in this factory creates the Vercel-only secrets a deploy would need, so\n'
  'there is no list of missing things to work through here.\n'
  '  To verify this app on this box:  python3 .claude/scripts/provision.py {app_id} --verify-db\n'
  '  To put it in front of users:     set "target": "vercel" in state/application/{app_id}/infrastructure.json,\n'
  '                                   then: python3 .claude/scripts/provision.py {app_id} --check')

VM_PRODUCED = ("POSTGRES_ADMIN_URL", "DATABASE_URL", "AUTH_JWT_PRIVATE_KEY", "AUTH_JWT_PUBLIC_KEY")   # all the vm lane creates (--verify-db)
VM_STATUSES = ("planned", "reverted", "retired")        # the only statuses a vm app can hold (factory.py:VM_STATUSES)

def vm_report(app_id, d, infra, ds):
    """How a `target: vm` run ends: with ONE next command that exists.

    The vercel tail below this is the wrong report for a vm app. It counts every derived secret as
    something "the provisioner still has to create" — but the provisioner that creates them
    (provision_datastores) only runs for target=vercel, so on a vm app that line names work nobody can
    do, and then points at --deploy, which vm has no answer for. This says what the vm lane actually
    produces, what it cannot, and stops."""
    envf = os.path.join(d, ".env")
    present = {l.split("=")[0].strip() for l in (open(envf) if os.path.exists(envf) else [])
               if "=" in l and not l.startswith("#") and l.split("=", 1)[1].strip()}
    names = infra.get("secrets", [])
    print(f"secrets present in {os.path.relpath(envf, ROOT)}: {len([x for x in names if x in present])}/{len(names)}")
    missing_user = [x for x in infra.get("secrets_user", names) if x not in present]
    if missing_user:
        ask_nicely_for(app_id, missing_user)
    pending = [x for x in VM_PRODUCED if x not in present]
    if pending: print(f"--verify-db writes: {', '.join(pending)}")
    orphan = [x for x in infra.get("secrets_derived", []) if x not in present and x not in VM_PRODUCED]
    if orphan:
        print(f"not produced on this target: {', '.join(orphan)}")
        print("  those are minted by the vercel deploy path, which target=vm never runs. The local database "
              "does not need them, and nothing here is waiting on them.")
    ev = ds.get("postgres", {}).get("rls_verified")
    unproven = rls_mode(ds) != "off" and (not ev or str(ev.get("source", "")).startswith("not verified"))
    if pending or unproven:
        print(f"Next: python3 .claude/scripts/provision.py {app_id} --verify-db"
              "   (brings the local database up and proves tenant isolation on it)")
    else:
        print(f"tenant isolation last proven {ev['at']} on {ev['backend']} "
              f"({ev.get('protected')}/{ev.get('org_scoped_tables')} org-scoped tables protected)")
        print(f"This app is fully verified on this box, and target=vm ends here — it does not serve traffic, so its "
              f"status stays planned (factory.py validate refuses a deployed status on a vm app). "
              f"To put it in front of users, set \"target\": \"vercel\" in "
              f"state/application/{app_id}/infrastructure.json and rerun --check.")
    sys.exit(1 if (missing_user or pending) else 0)

# WHERE EACH OPERATOR CREDENTIAL COMES FROM, derived from what the mold does with it — printed at the
# moment the operator is asked, because the hard part of `--set-secret` was never the command; it was
# the browser tab. `permission` is the LEAST the value needs: the token only ever reaches
# accounts/<id>/ai/v1 (agent/lib/model.ts), and the sign-in code is one POST to api.resend.com/emails
# with PLATFORM_NOTIFY_FROM as the sender verbatim (lib/platform-notify.ts). `shape` is checked before
# the value is written, so a pasted-in-the-wrong-box mistake fails here in a sentence, not in a deploy.
GUIDE = {
  "CLOUDFLARE_ACCOUNT_ID": {
    "what": "your Cloudflare account id (an identifier, not a secret)",
    "where": "dash.cloudflare.com -> Workers & Pages -> the right-hand column shows 'Account ID' with a copy button",
    "why": "GLM 5.2 runs on Workers AI under this account; the app calls api.cloudflare.com/client/v4/accounts/<this>/ai/v1",
    "shape": (r"^[0-9a-f]{32}$", "32 hex characters"),
  },
  "CLOUDFLARE_API_TOKEN": {
    "what": "a Cloudflare API token that may run Workers AI",
    "where": "dash.cloudflare.com -> My Profile (top right) -> API Tokens -> Create Token -> 'Workers AI' template "
             "(or Custom with permission Account / Workers AI / Read) -> Continue -> Create Token -> copy it once",
    "why": "this is the model. Without it the app has no inference at all. Workers AI Read is the ONLY permission it needs; do not grant more",
    "shape": (r"^[A-Za-z0-9_\-]{30,}$", "a single token, 30+ characters, no spaces"),
  },
  "RESEND_API_KEY": {
    "what": "a Resend API key with sending permission",
    "where": "resend.com -> API Keys -> Create API Key -> permission 'Sending access' -> copy it once",
    "why": "sign-in is a six-digit code sent by email, with NO fallback by design: without this key nobody can log in, including you",
    "shape": (r"^re_[A-Za-z0-9_\-]{10,}$", "starts with re_"),
  },
  "LOG_DRAIN_SECRET": {
    "what": "the signature secret of the hosting provider's log drain that sends this app its request logs (for its Analytics page and its A/B comparisons)",
    "where": "vercel.com -> Team Settings -> Drains -> the drain that sends to this app -> Edit -> 'Signature Verification Secret' -> copy it "
             "(when adding the drain, it is filled in for you on the Add Drain form: copy it before you press Create Drain)",
    "why": "the app accepts a delivery of request logs only when it is signed with this secret, so nobody else can send it made-up numbers. "
           "Only an app whose pack declares a Vercel log drain with secret_env LOG_DRAIN_SECRET reads it",
    "shape": (r"^\S{16,}$", "one value, 16 characters or more, no spaces"),
  },
  "PLATFORM_NOTIFY_FROM": {
    "what": "the address the sign-in emails come FROM",
    "where": "resend.com -> Domains -> Add Domain -> add the DNS records it shows at your registrar -> wait for 'Verified'. "
             "Then give ONLY the address at that domain, e.g. signin@yourdomain.com — the display name is this app's own "
             "brand and is filled in for you",
    "why": "Resend rejects a sender whose domain it has not verified, so every login code would bounce",
    "shape": (r"^(?:[^<>@]*[^<>@\s]\s*<)?[^<>@\s]+@[^<>@\s]+\.[A-Za-z]{2,}>?$", "an email address, optionally as Name <address>"),   # the display name may contain spaces: brand_sender writes "Acme Research <…>"
  },
  "GOOGLE_CLIENT_ID": {
    "what": "the Google client id for the 'Continue with Google' button (an identifier, public by construction — it ships in the browser bundle)",
    "where": "open console.cloud.google.com/apis/credentials and sign in with the Google account that owns the app's login -> "
             "at the top, pick the project the app belongs to (if you see only one, that is it) -> "
             "under 'OAuth 2.0 Client IDs', click the entry of type 'Web application' -> "
             "in 'Authorised JavaScript origins' click 'Add URI' and paste this app's web address, e.g. https://<project>.vercel.app, with no slash at the end -> "
             "scroll to 'Authorised redirect URIs', click 'Add URI' and paste the very same address again -> "
             "click Save at the bottom (Google can take up to five minutes to apply it) -> "
             "copy the 'Client ID' shown at the top right; it ends in .apps.googleusercontent.com",
    "why": "Google sign-in is the product's front door; without the id the page shows 'Google sign-in is not configured'. The two Google-side entries are not optional: "
           "One Tap needs the origin listed and the button's redirect needs the redirect URI listed; Google refuses with origin_mismatch / redirect_uri_mismatch otherwise. "
           "This one value is written under both names the app reads (GOOGLE_CLIENT_ID for the server, NEXT_PUBLIC_GOOGLE_CLIENT_ID for the browser; the latter is baked in at build, so a --deploy follows)",
    "shape": (r"^[0-9]{6,20}-[a-z0-9]{10,64}\.apps\.googleusercontent\.com$", "a Google web client id ending in .apps.googleusercontent.com"),
  },
  "NEXT_PUBLIC_GOOGLE_CLIENT_ID": {
    "what": "the same Google OAuth client id, under the name the browser bundle reads",
    "where": "set GOOGLE_CLIENT_ID instead; the factory writes this name from it",
    "why": "one value, two names; setting them separately is how they drift",
    "shape": (r"^[0-9]{6,20}-[a-z0-9]{10,64}\.apps\.googleusercontent\.com$", "a Google web client id ending in .apps.googleusercontent.com"),
  },
  "AI_GATEWAY_API_KEY": {
    "what": "a Vercel AI Gateway key",
    "where": "vercel.com -> your team -> AI Gateway -> API Keys -> Create",
    "why": "the model for a vercel_ai_gateway app is served through this key instead of Cloudflare",
    "shape": (r"^\S{20,}$", "a single key, no spaces"),
  },
  "EXA_API_KEY": {"what": "an Exa search key", "where": "dashboard.exa.ai -> API Keys", "why": "web search is on for this app", "shape": (r"^\S{16,}$", "a single key")},
  "BROWSERBASE_API_KEY": {"what": "a Browserbase key", "where": "browserbase.com -> Settings -> API Keys", "why": "the browser is on for this app", "shape": (r"^\S{16,}$", "a single key")},
}

def brand_sender(app, value):
    """PLATFORM_NOTIFY_FROM with THIS app's product name as the display name, whatever was typed.

    The name a person sees on a sign-in email is a brand, and the brand belongs to the application
    (surface.branding.product_name, copied from its product at stamp time) — the same value the
    branding overlay writes into the email text itself. It is never typed by hand, so an app stamped
    from a different product cannot be sent out under another product's name. The operator supplies
    only the address; a display name they typed is replaced, not kept."""
    m = re.fullmatch(r"\s*(?:[^<>]*<)?\s*([^<>\s]+@[^<>\s]+)\s*>?\s*", value or "")
    if not m: return value
    name = ((app.get("surface") or {}).get("branding") or {}).get("product_name") or \
           ((app.get("workspace") or {}).get("org") or {}).get("name") or ""
    name = re.sub(r'[<>"\r\n]', "", name).strip()
    return f"{name} <{m.group(1)}>" if name else m.group(1)

def explain(name):
    """A friendly walk-through, printed before the hidden prompt, for someone who does not work in terminals
    or dashboards every day: what the thing is, why the app needs it, then the clicks as numbered steps
    (GUIDE['where'] is written as 'A -> B -> C'; each arrow becomes one step)."""
    g = GUIDE.get(name)
    if not g: return
    steps = [x.strip() for x in g["where"].split("->") if x.strip()]
    print(f"\nHi! One thing is needed before this app can run: {g['what']}.")
    print(f"Why it matters: {g['why']}.")
    if len(steps) > 1:
        print("Here is how to get it, one click at a time:")
        for i, st in enumerate(steps, 1): print(f"  {i}. {st}")
    else:
        print(f"Where to find it: {steps[0] if steps else g['where']}")
    print("When you have it, paste it at the prompt below. The screen stays blank while you paste; that is on purpose,")
    print("so the value is never shown, saved here, or sent to chat. Then press Enter. Take your time.\n")

def ask_nicely_for(app_id, missing):
    """The one message a non-technical operator sees when secrets are missing. Names what is needed in plain
    words, one command per item, and promises what happens next."""
    # One client id feeds both Google names, so the browser-side name is not a separate thing to fetch.
    if "GOOGLE_CLIENT_ID" in missing: missing = [m for m in missing if m != "NEXT_PUBLIC_GOOGLE_CLIENT_ID"]
    n = len(missing)
    print(f"\nAlmost there. {n} thing{'s' if n != 1 else ''} still need{'s' if n == 1 else ''} to come from you, "
          "because only you can log in to those accounts:")
    for m in missing:
        g = GUIDE.get(m, {})
        print(f"  - {m}: {g.get('what', 'a credential')}")
    print("Run each line below, one at a time. Each one explains where to find the value and then asks you to paste it "
          "(hidden, never stored here or shown in chat):")
    for m in missing: print(f"  python3 .claude/scripts/provision.py {app_id} --set-secret {m}")
    print("Run them in a separate terminal on this machine (a second SSH session), not in a chat window: what you type "
          "there stays out of any conversation.")
    print("After the last one, run the check again and it will say Ready.")
    for m in missing: AR.need("secret", m, AR.secret_how(app_id, m))

def check_shape(name, value):
    g = GUIDE.get(name)
    if not g: return
    pat, human = g["shape"]
    if not re.fullmatch(pat, value):
        sys.exit(f"{name}: that does not look like {human}, so it was not written. Nothing was stored. "
                 f"Check the value against 'where' above and rerun.")

def stop_for_human(msg):
    """Stop because only a person can do the next thing: the message on stderr, exit 3 (lib/agent_result.py)."""
    print(msg, file=sys.stderr); sys.exit(AR.EXIT["needs_human"])

def trusted_stdin():
    """A value on stdin is accepted only from the factory's own caller: FACTORY_SECRET_FROM_STDIN=1, set by mint.py
    reuse-keys, AND (where /proc can say) a parent process that is mint.py."""
    if os.environ.get("FACTORY_SECRET_FROM_STDIN") != "1": return False
    try: parent = open(f"/proc/{os.getppid()}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="replace")
    except OSError: return True
    return "mint.py" in parent


def strip_pasted_name(name, value, say=print):
    """A whole env line pasted at the prompt (NAME=value, maybe quoted) keeps only the value; says so, never shows it."""
    v = value.strip()
    if v.startswith(name + "="):
        v = v[len(name) + 1:].strip(); say(f"  (you pasted the whole line {name}=...; kept only the part after '=')")
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"": v = v[1:-1]
    return v

def set_secret(app_id, name, infra, mold_dir):
    """Prompt for one credential and write it where this app's secrets live.
    The value is read from the terminal, never passed on a command line and never stored here.

    `infra["vercel"]` used to be read unconditionally, so this — the ONE command a non-technical
    operator is ever told to run — died with KeyError: 'vercel' on any app that is not on Vercel."""
    import getpass
    declared = list(infra.get("secrets_user") or []) + list(infra.get("secrets") or [])
    if name not in declared and name not in GUIDE:
        # The operator pasted the VALUE where the NAME goes (2026-09-19). Say so; never echo it back, never store it.
        ask = [n for n in (infra.get("secrets_user") or []) if n in GUIDE]
        sys.exit("That does not look like the NAME of a credential; it looks like the value itself. The name goes on the "
                 "command line and the value is asked for afterwards. Names this app needs: " + ", ".join(ask) +
                 f".\nExample: python3 .claude/scripts/provision.py {app_id} --set-secret {ask[0] if ask else 'NAME'}")
    if sys.stdin.isatty():
        explain(name)
        value = getpass.getpass(f"{name} (input hidden): ").strip()
        value = strip_pasted_name(name, value)
    elif trusted_stdin():
        # The factory's own caller (mint.py reuse-keys), handing over a value it read in memory from another of the
        # operator's apps. Nobody typed it, and it is never printed.
        value = sys.stdin.readline().strip()
    else:
        # No terminal to hide typing in: a pipe, a script, or an agent's shell (whose output goes into a chat). A value
        # piped here used to be accepted, which made `echo <value> | provision.py ...` the easiest way for an agent to
        # handle a secret. It is refused WITHOUT READING stdin, so a value sent here is never read, stored or shown.
        where = (f"https://vercel.com/{infra['vercel']['team']}/{infra['vercel']['project']}/settings/environment-variables"
                 if infra.get("target") == "vercel" else "a terminal on the machine (not the chat)")
        services.log_call("provision.py", ["--set-secret", name], action="set-secret", secret_written=False, refused="no terminal")
        AR.need("secret", name, AR.secret_how(app_id, name))
        AR.note(summary=f"{name} was not set: this command only takes a value typed at a hidden prompt in a terminal, by the operator.")
        stop_for_human(f"\nThis window cannot hide what you type, so nothing was read and nothing was saved. A value piped or pasted "
                       f"here is refused on purpose: only the operator types a secret, at a hidden prompt.\n"
                       f"The operator runs this themselves, in a separate terminal on this machine (not in a chat window):\n"
                       f"  python3 .claude/scripts/provision.py {app_id} --set-secret {name}\n"
                       f"Or enters {name} in the web form instead: {where}\n"
                       f"  Key: {name}   Value: (paste)   Environment: Production   Sensitive: OFF   then Save.")
    AR.forbid(value)
    if not value: sys.exit("nothing entered")
    if name == "PLATFORM_NOTIFY_FROM":
        app = load(os.path.join(ST, "application", app_id, "application.json"))
        value = brand_sender(app, value)
        print(f"  display name taken from this app's branding: {value.split(' <')[0] if ' <' in value else '(none)'}")
    check_shape(name, value)
    names = [name]
    if name in ("GOOGLE_CLIENT_ID", "NEXT_PUBLIC_GOOGLE_CLIENT_ID"):
        names = ["GOOGLE_CLIENT_ID", "NEXT_PUBLIC_GOOGLE_CLIENT_ID"]   # one client id, both names the app reads
        print("  written under both names the app reads (server and browser); NEXT_PUBLIC_ is baked in at build, so run --deploy after")
    if infra.get("target") == "vercel":
        proj = infra["vercel"]["project"]; projects = [proj, f"{proj}-api", f"{proj}-workflow"]
        absent = [p for p in projects if not _project_meta(p, mold_dir).get("id")]
        if absent:
            # The value needs somewhere to live and the API answers 404 for a project that does not exist.
            # --check never creates these (mold_v1-041); this writer does, and says so first.
            print(f"creating the Vercel project(s) {', '.join(absent)} to hold {name} (empty, free, no deployment) ...")
            proj = ensure_projects(proj, mold_dir, infra, app_id); projects = [proj, f"{proj}-api", f"{proj}-workflow"]
        for n_ in names:
            for p in projects: _set_env(n_, value, mold_dir, project=p)
        where = f"{len(projects)} project(s)"
    else:
        f = os.path.join(ROOT, "infra/vm/apps", app_id, ".env")
        os.makedirs(os.path.dirname(f), exist_ok=True)
        lines = [l for l in (open(f).read().splitlines() if os.path.exists(f) else []) if not l.startswith(f"{name}=")]
        old = os.umask(0o077)
        try: open(f, "w").write("\n".join(lines + [f"{name}={value}"]) + "\n")
        finally: os.umask(old)
        os.chmod(f, 0o600); where = os.path.relpath(f, ROOT)
    print(f"{name} set on {where}.")
    services.log_call("provision.py", ["--set-secret", name], action="set-secret", secret_written=True)
    AR.note(summary=f"{name} set on {where} (the value was never shown or stored here).")
    if name in ("GOOGLE_CLIENT_ID", "NEXT_PUBLIC_GOOGLE_CLIENT_ID"):
        # The client id's numeric prefix IS the Google Cloud project number, so the app's Google project is
        # recorded from the value itself: an identifier, public by construction, never a secret. Every app
        # carries its own, so two apps in this factory may sit in two different Google projects.
        ip = os.path.join(ST, "application", app_id, "infrastructure.json"); doc = load(ip)
        doc["google"] = {"project_number": value.split("-", 1)[0], "client_id": value, "set_at": NOW}
        save(ip, doc)
        print(f"  this app's Google project is number {doc['google']['project_number']} (recorded in infrastructure.google; other apps may use other projects)")

HEALTH_PATH = "/api/ops/health"
# The mold's ONE affirmative health sentence, and the only thing that may score `enforced` below.
RLS_ENFORCED_DETAIL = re.compile(r"role\s+(\S+)\s+\(RLS enforced\)")
RLS_TOKENS = ("enforced", "not_enforced", "unmeasured")   # datastores.schema.json: rls_verified.running_app
def _read_health(url):
    """(http status, parsed JSON body or None, one-line reason it is not readable). Read-only."""
    r = subprocess.run(f"curl --silent --show-error --max-time 20 -w '\\n%{{http_code}}' {url}",
                       shell=True, capture_output=True, text=True)
    body, _, code = r.stdout.rpartition("\n"); code = code.strip()
    if r.returncode or not code:
        return "", None, "nothing answered: " + (((r.stderr or "").strip().splitlines() or ["no response"])[-1])[:120]
    try: doc = json.loads(body)
    except Exception: doc = None
    if not isinstance(doc, dict):
        return code, None, f"HTTP {code}, and the body is not a health document ({body.strip()[:60]!r})"
    return code, doc, ""

def _rls_from_doc(code, doc, why):
    """What the app IN FRONT OF TRAFFIC says about row-level security — or `unmeasured`, never an
    affirmative it did not earn.

    THIS VALUE IS RECORDED as datastores.postgres.rls_verified.running_app and printed to the operator,
    and it is the only reading that covers the process actually serving requests. It used to be a regex
    for a warning string over whatever came back, so a 404 DEPLOYMENT_NOT_FOUND page, a 401 Vercel
    protection wall and a 500 crash — none of which contain the word BYPASSRLS — all scored as the
    affirmative "no BYPASSRLS warning on /api/ops/health". An endpoint is unreadable exactly when a
    deploy has gone wrong, which is exactly when that reading was consulted.

    READ THE BODY, NOT THE STATUS CODE, and only THIS body: the mold's checkDb reports the warning as
    `db.detail` with ok:true, so the endpoint answers 200 while announcing that RLS is off. A response
    that carries no db check is not this app's health endpoint and proves nothing about it.

    RETURNS (token, detail). The token is one of RLS_TOKENS — the enum datastores.schema.json fixes for
    rls_verified.running_app — and it is the ONLY thing anyone compares: provision.py's two gates
    (verify_rls, and the --deploy gate before status becomes `stamped`) and factory.py:_rls_claim all
    test `== "enforced"`. The detail is the db.detail sentence or the reason nothing could be read,
    recorded beside it as running_app_detail and printed, never parsed. The old shape was one string
    ("enforced — ...") that both files prefix-matched, so a rewording on either side changed verdicts."""
    if doc is None: return "unmeasured", why
    db = doc.get("db") if isinstance(doc.get("db"), dict) else {}
    det = db.get("detail")
    if not isinstance(det, str) or not det:
        return "unmeasured", f"HTTP {code} answered, but the body carries no db check — this is not {HEALTH_PATH}"
    if re.search(r"BYPASSRLS|row-level security is NOT enforced", det, re.I): return "not_enforced", det[:180]
    if not db.get("ok"): return "unmeasured", f"the app could not reach its database — {det[:160]}"
    # POSITIVE MATCH, NOT ABSENCE — the same mistake one level in. Scoring "enforced" because the
    # warning is missing means every db.detail this factory does not recognise is read as good news:
    # an older build, a forked health route, a `detail` that only says "SELECT 1 ok" all earned the
    # affirmative while nothing had reported a role at all. The mold emits exactly one affirmative
    # sentence (app/api/ops/health/route.ts:94, `SELECT 1 ok · role ${role} (RLS enforced)`) and it is
    # printed ONLY when pg_roles.rolbypassrls came back false for the role the serving process is
    # connected as. Match that, or record that nothing was measured.
    if not RLS_ENFORCED_DETAIL.search(det):
        return "unmeasured", (f"HTTP {code} answered and the db check reads {det[:110]!r}, which is not this "
                              f"mold's `role <name> (RLS enforced)` sentence, so it names no role and settles nothing")
    return "enforced", det[:180]

def _rls_from_health(origin):
    return _rls_from_doc(*_read_health(origin.rstrip("/") + HEALTH_PATH))

VM_NO_PROCESS = ("target vm serves nothing: no web, API or workflow process is ever started on this lane, so no "
                 "process holds DATABASE_URL in front of traffic; the lane ends at --verify-db and the app stays planned")
def _health_rls(infra):
    if infra.get("target") == "vm":
        # Never read vm.production_url. Nothing on this lane starts the application (infra/vm/README.md),
        # so a URL sitting in that field was typed in, and whatever answers it is not a process this
        # factory deployed — reading `enforced` off it would grade a stranger's endpoint as this app's.
        # The safe value is the constant one: unmeasured, with the reason (mold_v1-047).
        return "unmeasured", VM_NO_PROCESS
    u = (infra.get("vercel") or {}).get("production_url") or ""
    if not u.startswith("http"): return "unmeasured", "this app has no production URL yet"
    return _rls_from_health(u)

def verify_rls(app_id, app, infra, ds, adir, mold_dir, repair=True):
    """Prove tenant isolation on an app that is ALREADY deployed, and record the result.

    Self-discovering, because the operator is not technical (HARD RULE 4): the admin URL and the app
    URL come from wherever this app's secrets live — Vercel production env for a vercel app, the app's
    own 0600 `.env` for a vm one — and nothing is ever asked for on the command line. Neither URL is
    printed. On failure it prints ONE instruction.

    `repair` runs the coverage pass first, which is what makes this safe to run after a clone restore
    or after any migration: pg_restore --clean drops every policy, and a migration adds tables that
    inherit app_rw's DML grant with no policy at all."""
    mode = rls_mode(ds); prov = ds.get("postgres", {}).get("provider", "supabase")
    if ds.get("postgres", {}).get("scope") == "shared_with_live" and repair:
        # scope shared_with_live means this app borrows the LIVE database. Measuring it is fine; applying
        # DDL to it from here is not, whatever the app declares.
        repair = False; print("  scope is shared_with_live: measuring only, no coverage pass (that database belongs to another application)")
    if mode == "off":
        return print(f'{app_id}: datastores.postgres.rls is "off" — this application did not ask for tenant '
                     f"isolation, so there is nothing to prove. Set it to \"fail_closed\" to turn the gate on.")
    if infra.get("target") == "vercel":
        proj = infra["vercel"]["project"]; vals = pull_env(mold_dir, proj)
        adm, appurl, run = admin_url(vals), vals.get("DATABASE_URL", ""), _lib_runner(mold_dir)
        hint = f"python3 .claude/scripts/provision.py {app_id} --check"
        if not appurl:
            sys.exit(f"{app_id}: {proj} has no readable DATABASE_URL, so there is nothing to prove yet.\n"
                     f"  Run: python3 .claude/scripts/provision.py {app_id} --verify-db")
        if repair and not adm:
            sys.exit(f"{app_id}: no admin database URL on {proj} (none of {'/'.join(ADMIN_KEYS)}), so the coverage "
                     f"pass cannot run.\n  Run: {hint}")
    else:
        envf = os.path.join(ROOT, "infra/vm/apps", app_id, ".env")
        vals = {l.split("=", 1)[0].strip(): l.split("=", 1)[1].strip() for l in (open(envf).read().splitlines() if os.path.exists(envf) else []) if "=" in l and not l.startswith("#")}
        adm, appurl, run = vals.get("POSTGRES_ADMIN_URL", ""), vals.get("DATABASE_URL", ""), _vm_runner(app_id, mold_dir)
        hint = f"python3 .claude/scripts/provision.py {app_id} --verify-db"
        if not appurl:
            sys.exit(f"{app_id}: this app's local database has not been brought up yet.\n  Run: {hint}")
        # Same guard as the vercel branch: an .env holding DATABASE_URL but no POSTGRES_ADMIN_URL (an
        # older artifact, a hand-edited file) otherwise reached rls-cover.mjs with ADMIN_URL= and died
        # on "ADMIN_URL is not set" — true, and useless to the person reading it.
        if repair and not adm:
            sys.exit(f"{app_id}: infra/vm/apps/{app_id}/.env has no POSTGRES_ADMIN_URL, so the coverage pass "
                     f"cannot run.\n  Run: {hint}")
    if repair: _rls_cover(run, adm, mode, hint)
    ev = _verify_app_rw(run, appurl, mode, prov, "provision.py --verify-rls", hint)
    # What the RUNNING app uses is a different fact from what the stored credential proves: a Vercel env
    # change only takes effect on the NEXT build. Read the app's own health endpoint and say which of the
    # two this evidence covers — `--verify-db` printed that caveat and this command printed none, so
    # `--verify-rls` -> `factory.py validate` could end green while the live process still ran as postgres.
    ev["running_app"], ev["running_app_detail"] = _health_rls(infra)
    record_rls(adir, ds, ev)
    print(f"{app_id}: tenant isolation PROVEN on the stored DATABASE_URL — {ev['protected']}/{ev['org_scoped_tables']} "
          f"org-scoped tables enabled+forced+scoped, {len(ev['open_policies'])} policy/policies that do not scope by "
          f"org_id, {ev['policies_executed']} policy/policies executed with {len(ev['leaking_policies'])} handing over "
          f"another workspace's rows, {ev['foreign_rows_readable']} foreign row(s) readable as {ev['role']} across "
          f"{ev['probe_tables']} probed table(s), cross-workspace write refused with {ev['cross_org_write']}")
    if infra.get("target") == "vm":
        # THE VM LANE ENDS HERE, and says so instead of pointing at --deploy (which refuses a vm app). The
        # stored credential is proven; a serving process is not, because none exists on this lane — that
        # is recorded as `unmeasured` above, and factory.py validate refuses any deployed status on a vm
        # app, so this app's status stays `planned` and nothing here is left for a later command.
        return print(f"  no serving process was measured — {VM_NO_PROCESS}. This app's status stays planned.")
    if ev["running_app"] == "not_enforced":
        sys.exit(f"{app_id}: but the app SERVING TRAFFIC still says row-level security is not enforced "
                 f'("{ev["running_app_detail"][:160]}"). A Vercel env change only reaches the app on its next build.\n'
                 f"  Run: python3 .claude/scripts/provision.py {app_id} --deploy")
    if ev["running_app"] != "enforced":
        # `unmeasured` is not a pass. The stored credential is proven; the process in front of traffic is
        # not, and it is recorded that way rather than as the affirmative this used to print.
        sys.exit(f"{app_id}: the stored DATABASE_URL is proven, but NOTHING could be read from the app serving "
                 f"traffic, so what that process runs as is unknown and has been recorded unmeasured "
                 f'("{ev["running_app_detail"][:160]}").\n'
                 f"  Run: python3 .claude/scripts/provision.py {app_id} --deploy")
    print(f"  the running app reports: enforced ({ev['running_app_detail']})")

def _revert(adir, app, reason, note=""):
    """A deploy that could not prove isolation is not a deploy. Record it as reverted, with the reason,
    instead of leaving the app in `stamping` or — as before — writing `stamped` regardless. `note` (what
    this run actually replaced in production) is kept whole, after the truncated reason."""
    app["status"] = "reverted"
    app["revert"] = {"reason": (reason[:400] + (" " + note if note else "")).strip(), "lane": "functional", "at": NOW}
    save(os.path.join(adir, "application.json"), app)
    print(f"  status set to reverted: {reason[:200]}")

# Read-only by the factory's founding rule. The live source deployment's project names are this machine's own
# (state/factory.local.json -> live_projects), never the repository's.
sys.path.insert(0, os.path.join(ROOT, ".claude/scripts/lib")); from factory_local import live_projects as _live_projects
LIVE_PROJECTS = tuple(_live_projects().values())

def _refuse_live_or_shared_project(app_id, infra):
    """Two refusals that every Vercel writer must pass, --set-secret first of all.

    The live projects are read-only to this factory (AGENTS.md); until today nothing in provision.py
    checked the name, so an infrastructure.json pointing vercel.project at the live web project would have been
    written to. And --set-secret returned before the "others already deploy to this project" check,
    so a value could land in another app's environment namespace. Both found by the round-4 critic."""
    proj = (infra.get("vercel") or {}).get("project", "")
    mine = {proj, f"{proj}-api", f"{proj}-workflow"}
    if mine & set(LIVE_PROJECTS) or proj in LIVE_PROJECTS:
        sys.exit(f"{app_id}: vercel.project is {proj!r}, one of the LIVE projects this factory never writes to "
                 f"({', '.join(LIVE_PROJECTS)}). Give the app its own project name in state/application/{app_id}/"
                 f"infrastructure.json and rerun. Nothing was written.")
    others = []
    for o in sorted(os.listdir(os.path.join(ST, "application"))):
        if o in (app_id, "app_id"): continue
        f = os.path.join(ST, "application", o, "infrastructure.json")
        try:
            op = (load(f).get("vercel") or {}).get("project", "")
            ost = load(os.path.join(ST, "application", o, "application.json")).get("status")
        except Exception: continue
        if ost in ("retired", "dropped"): continue   # it deploys nothing, so it shares nothing (example_internal)
        if op and op == proj: others.append(o)
    if others:
        sys.exit(f"{app_id}: {', '.join(others)} already deploy to the Vercel project {proj}. One project is one "
                 f"environment namespace and one app_rw password, so writing this app's secrets or resources there "
                 f"would land in that app's environment. Give this app its own project in state/application/{app_id}/"
                 f"infrastructure.json (vercel.project) and rerun. Nothing was written.")

FAKE_VERCEL = r'''#!/bin/sh
# a stand-in for the vercel CLI, driven by FAKE_MODE; writes what it was asked to cancel to $FAKE_DIR/cancelled
case "$1 $2" in
  "deploy "*|"deploy")
    case "$FAKE_MODE" in
      nourl) sleep 30 ;;
      ready) echo "Production: https://fake-abc123.vercel.app [1s]"; sleep 1; echo "Aliased: https://fake.vercel.app"; exit 0 ;;
      *) echo "Production: https://fake-abc123.vercel.app [1s]"; sleep 30 ;;
    esac ;;
  "api /v13/deployments/"*)
    case "$FAKE_MODE" in
      error) echo '{"id":"dpl_fake","readyState":"ERROR"}' ;;
      building) echo '{"id":"dpl_fake","readyState":"BUILDING"}' ;;
      unreadable) echo 'Error: not authorized' >&2; exit 1 ;;
      ready) echo '{"id":"dpl_fake","readyState":"BUILDING"}' ;;
      *) echo '{"id":"dpl_fake","readyState":"QUEUED"}' ;;
    esac ;;
  "api /v12/deployments/"*) echo "$2" >> "$FAKE_DIR/cancelled"; echo '{}' ;;
  *) echo "unexpected: $*" >&2; exit 2 ;;
esac
'''

# A model of the database the schema chain runs against, for --self-test: enough of Postgres's RLS
# semantics (permissive policies OR, restrictive ones AND, RLS off means no policy applies, no grant means
# no read at all) to replay SCHEMA_CHAIN step by step, statement by statement, and ask after EVERY one
# whether the serving app role could read another workspace's row. The tables stand for the ways the
# chain treats one: the bootstrap's own list (customers), coverage only (chat_threads), the task-workflow
# migration's (task_workflow_instances), the control plane (orgs, readable before a workspace is known),
# and one the JOURNAL creates mid-chain and backfills from existing rows (journal_new).
WINDOW_TABLES = {"customers": "bootstrap", "chat_threads": "cover", "task_workflow_instances": "task-workflow", "orgs": "control"}

def _window_model(chain, split=None, mode="fail_closed", old_hold=False):
    """Replay `chain` against a covered LIVE database; return the exposures seen, [] if none.

    `push` is a no-op here (it only runs on an empty database); `drift` treats drizzle-kit's plan with
    `split` (_split_push in the chain as it is); `push --force` is the chain as it was. `old_hold` is the
    first cut of hold, which guarded tables but left app_rw's default grant on new ones in place."""
    admits = {"strict": lambda g, o: g == o, "open": lambda g, o: g in (None, "") or g == o}
    kind = dict(WINDOW_TABLES)
    cover = lambda t: "open" if kind[t] == "control" or mode == "on" else "strict"
    db = {t: {"rls": True, "perm": {"org_isolation": cover(t)}, "restr": {}, "grant": True} for t in kind}
    state = {"default_grant": True}
    seen = []
    def look(step):
        for t, st in db.items():
            for who, g in (("scoped to A", "A"), ("unscoped", None)):
                if who == "unscoped" and (kind[t] == "control" or mode == "on"): continue   # open by design
                if not st["grant"]: ok = False
                elif not st["rls"]: ok = True
                else: ok = any(admits[p](g, "B") for p in st["perm"].values()) and all(admits[p](g, "B") for p in st["restr"].values())
                if ok: seen.append(f"{step}: app_rw {who} reads workspace B on {t}")
    def ddl(stmt):
        m = re.match(r'ALTER TABLE "(\w+)" DISABLE ROW LEVEL SECURITY', stmt)
        if m: db[m.group(1)]["rls"] = False
        m = re.match(r'DROP POLICY "(\w+)" ON "(\w+)"', stmt)
        if m: db[m.group(2)]["perm"].pop(m.group(1), None); db[m.group(2)]["restr"].pop(m.group(1), None)
    def plan():
        # What drizzle-kit push --strict --verbose prints for this database: schema.ts models no policy
        # and no RLS, so every one of them is "drift"; plus the mold's out-of-band index. Fed through the
        # REAL parser, so a change in how the dry run is read is a change this test sees.
        body = "\n".join([f'ALTER TABLE "{t}" DISABLE ROW LEVEL SECURITY;' for t, st in db.items() if st["rls"]] +
                         [f'DROP POLICY "{p}" ON "{t}" CASCADE;' for t, st in db.items() for p in {**st["perm"], **st["restr"]}] +
                         ['DROP INDEX "workflow_definitions_one_default_idx";'])
        return _push_plan(f"Using 'postgres' driver\n\n Warning  {DRY_RUN_HEAD}\n\n{body}\n\nError: Interactive prompts require a TTY terminal")[0]
    def step(name):
        if name == "hold":
            if not old_hold: state["default_grant"] = False
            for t in db: db[t]["rls"] = True; db[t]["restr"]["factory_deploy_guard"] = cover(t)
            look(name)
        elif name == "push --force":          # the chain as it was: every statement, one at a time
            for x in plan(): ddl(x); look(f"push --force: {x[:40]}")
        elif name == "migrate":               # a journal entry that creates an org-scoped table and backfills it
            if "journal_new" not in db:
                kind["journal_new"] = "journal"
                db["journal_new"] = {"rls": False, "perm": {}, "restr": {}, "grant": state["default_grant"]}
            look(name)
        elif name == "drift":
            todo, _ = split(plan())
            for x in todo: ddl(x)              # one transaction: nobody sees in between
            look(name)
        elif name in ("bootstrap", "task-workflow"):
            if name == "bootstrap":            # GRANT ... ON ALL TABLES, and the default grant, to app_rw
                state["default_grant"] = True
                for t in db: db[t]["grant"] = True
                look("bootstrap: grants")
            for t in db:
                if kind[t] == name:
                    db[t]["rls"] = True; db[t]["perm"].pop("org_isolation", None); look(f"{name}: drop org_isolation on {t}")
                    db[t]["perm"]["org_isolation"] = "open"; look(f"{name}: create permissive org_isolation on {t}")
        elif name == "cover":
            for t in db: db[t]["rls"] = True; db[t]["perm"]["org_isolation"] = cover(t); look(f"cover: {t}")
        elif name == "release":
            state["default_grant"] = True
            for t in db: db[t]["restr"].pop("factory_deploy_guard", None)
            look(name)
        else: look(name)
    for name in chain: step(name)
    return seen

def self_test():
    """Offline checks of the deadline, deploy-watch and headroom logic. No network, no state, no Vercel."""
    fails, n = [], [0]
    def check(name, cond, detail=""):
        n[0] += 1
        if not cond: fails.append(f"{name}{': ' + str(detail) if detail else ''}")
    # 1. a call past its deadline is killed with its whole process group and says how long it ran
    t0 = time.monotonic()
    try: vrun("sh -c 'sleep 30 & sleep 30'", timeout=1); check("vrun timeout", False, "no exit")
    except SystemExit as e: check("vrun timeout names the elapsed time", "timed out after" in str(e) and "limit 1s" in str(e), e)
    check("vrun timeout does not wait on a grandchild's pipe", time.monotonic() - t0 < 6, f"{time.monotonic() - t0:.1f}s")
    r = vrun("echo hi; exit 3")
    check("vrun passes output and exit code through", r.stdout.strip() == "hi" and r.returncode == 3, r)
    check("vrun scrubs credentials from the label", "***@" in _label("psql postgres://u:pw@h/db") and "pw" not in _label("psql postgres://u:pw@h/db"))
    # 2. `vercel deploy` watched against a fake CLI
    d = tempfile.mkdtemp(prefix="provision-selftest-")
    try:
        fake = os.path.join(d, "vercel"); open(fake, "w").write(FAKE_VERCEL); os.chmod(fake, 0o755)
        def deploy(mode, **kw):
            env = dict(os.environ, PATH=f"{d}:{os.environ['PATH']}", FAKE_MODE=mode, FAKE_DIR=d)
            try: os.remove(os.path.join(d, "cancelled"))
            except FileNotFoundError: pass
            old = os.environ.copy(); os.environ.update(env)   # the watcher's own `vercel api` polls find the fake too
            try: return vercel_deploy("vercel deploy --prod --yes", d, f"{mode} deploy", env=env, quiet=True, **kw), None
            except SystemExit as e: return None, str(e)
            finally: os.environ.clear(); os.environ.update(old)
        cancelled = lambda: open(os.path.join(d, "cancelled")).read() if os.path.exists(os.path.join(d, "cancelled")) else ""
        t0 = time.monotonic(); out, err = deploy("stuck", stall=1.5, poll=0.3, timeout=20)
        check("a deployment stuck in QUEUED is given up on", err and "sat at QUEUED" in err, err)
        check("  ...within the stall limit, not the CLI's forever", time.monotonic() - t0 < 10, f"{time.monotonic() - t0:.1f}s")
        check("  ...and cancelled on Vercel", "dpl_fake" in cancelled() and "Cancelled dpl_fake" in (err or ""), cancelled())
        out, err = deploy("ready", stall=5, poll=0.3, timeout=20)
        check("a deployment that finishes returns its output", out and "fake.vercel.app" in out and not err, err)
        check("  ...and is not cancelled", not cancelled())
        out, err = deploy("error", stall=5, poll=0.3, timeout=20)
        check("an ERROR deployment ends the wait at once", err and "as ERROR" in err, err)
        check("  ...without a cancel", not cancelled())
        out, err = deploy("nourl", stall=0.5, poll=0.3, timeout=20)
        check("a deploy that never creates a deployment is given up on", err and "(not created yet)" in err, err)
        out, err = deploy("unreadable", stall=0.5, poll=0.3, timeout=2)
        check("a state the API cannot report is bounded by the timeout, not called stuck", err and "no result within 2s" in err and "last state UNKNOWN" in err, err)
        prev = signal.signal(signal.SIGALRM, _on_signal); signal.setitimer(signal.ITIMER_REAL, 1.0)
        t0 = time.monotonic(); out, err = deploy("stuck", stall=60, poll=0.3, timeout=60)
        signal.signal(signal.SIGALRM, prev)
        check("a signal mid-deploy stops the watch at once", err and "SIGALRM" in err and time.monotonic() - t0 < 5, err)
        check("  ...and cancels the deployment it started", "dpl_fake" in cancelled(), cancelled())
        out, err = deploy("building", stall=1, poll=0.3, timeout=2)
        check("BUILDING is bounded by the overall timeout, not the stall", err and "no result within 2s" in err and "BUILDING" in err, err)
        check("  ...and cancelled", "dpl_fake" in cancelled())
    finally:
        shutil.rmtree(d, ignore_errors=True)
    # 3. headroom: waits with progress, gives up at the deadline, never sleeps for real here
    seq = iter([(9.0, 500), (6.0, 4000), (1.0, 5000)]); slept = []
    ok, now = wait_for_headroom("x", deadline_s=600, probe=lambda: next(seq), sleep=slept.append, every=30)
    check("headroom waits until load and memory are both under the limits", ok and len(slept) == 2 and "load 1.0" in now, (ok, slept, now))
    slept = []
    ok, now = wait_for_headroom("x", deadline_s=90, probe=lambda: (12.0, 100), sleep=slept.append, every=30)
    check("headroom gives up at its deadline", not ok and sum(slept) == 90, (ok, slept))
    # 3b. macOS: vm_stat is read, and an OS with no reading is gated on load alone, never on "0MB"
    vm_stat = ("Mach Virtual Memory Statistics: (page size of 4096 bytes)\nPages free:                              182038.\n"
               "Pages active:                           1313718.\nPages inactive:                         1305969.\n"
               "Pages speculative:                        12000.\nPages purgeable:                          2000.\n")
    check("vm_stat: free + inactive + speculative + purgeable pages, in MB",
          _vm_stat_available_mb(vm_stat) == (182038 + 1305969 + 12000 + 2000) * 4096 // (1024 * 1024), _vm_stat_available_mb(vm_stat))
    check("vm_stat output without a page size is no reading", _vm_stat_available_mb("garbage") is None)
    slept = []
    ok, now = wait_for_headroom("x", deadline_s=600, probe=lambda: (1.0, None), sleep=slept.append, every=30)
    check("no memory reading: a quiet machine passes at once", ok and not slept and "not measured" in now, (ok, slept, now))
    slept = []
    ok, now = wait_for_headroom("x", deadline_s=60, probe=lambda: (99.0, None), sleep=slept.append, every=30)
    check("no memory reading: a busy machine still waits on load", not ok and sum(slept) == 60, (ok, slept))
    check("the machine reading works on this OS", isinstance(_machine()[0], float) and (_machine()[1] is None or _machine()[1] >= 0))
    check("busiest processes are listed without procps-only flags", _busiest() != "unknown", _busiest())
    # 4. the heavy build (mold_v1-232): sized by lib/buildfit.py, at a low priority, one retry TIGHT on an OOM kill only,
    #    and a clear capacity exit when it is killed again or cannot fit at all
    CP = subprocess.CompletedProcess
    def quietly(fn, *a, **k):
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()): return fn(*a, **k)
    idle8 = {"mem_total_mb": 7941, "mem_avail_mb": 6000, "swap_total_mb": 0, "swap_free_mb": 0, "cg_room_mb": None, "cg_limit_mb": None,
             "cpus": 4, "host_cpus": 4, "load1": 0.2, "disk_free_mb": 50000}
    # nothing of this machine's: no machine lock, no watcher, no peaks file
    fit = dict(probe=lambda: dict(idle8), kills=lambda: None, sleep=lambda s: None, swap=(lambda mb, say: False, lambda say: None),
               watch=None, lock=None, peaks=False)
    for codes, want_calls, want_rc in (([137, 0], 2, 0), ([137, 137], 2, buildfit.CAPACITY_RC), ([1, 0], 1, 1), ([0], 1, 0)):
        calls, it = [], iter(codes)
        def runner(c, e): calls.append((c, e.get("NODE_OPTIONS", ""), e.get("BUILD_CPUS"))); return CP(c, next(it), "", "")
        r = quietly(heavy_build, "vercel build", "/", "eve api build", env={}, wait=lambda l: (True, "quiet"), runner=runner, **fit)
        check(f"heavy build exits {codes}: {want_calls} call(s), rc {want_rc}", len(calls) == want_calls and r.returncode == want_rc, (calls, r.returncode))
        check(f"  ...at a low priority with a heap ceiling", all("vercel build" in c and ("--nice=" in c or c.startswith("nice -n")) and "max-old-space-size" in o for c, o, _ in calls), calls)
        if len(calls) == 2: check("  ...and the second try is tight: one worker", calls[1][2] == "1" and calls[0][2] != "1", calls)
        if codes == [137, 137]:
            check("  ...killed twice says so, and that it is the machine, not the app", "killed for lack of memory twice" in (r.stderr or "") and "not the app" in r.stderr, r.stderr)
    small = dict(fit, probe=lambda: dict(idle8, mem_avail_mb=900), sleep=lambda s: None)
    calls = []
    r = quietly(heavy_build, "vercel build", "/", "eve api build", env={}, wait=lambda l: (True, "quiet"), runner=lambda c, e: calls.append(c) or CP(c, 0, "", ""), **small)
    check("a machine that cannot fit the eve build: nothing run, the capacity exit, the measured numbers in words",
          not calls and r.returncode == buildfit.CAPACITY_RC and "900 MB of memory available" in r.stderr and "not the app" in r.stderr, (calls, r.returncode, r.stderr))
    # mold_v1-247: `vercel build` exited 0 after the kernel killed its child, "finished" was logged and an output
    # holding only builds.json was uploaded. A build has finished only when it left what the deploy uploads.
    import contextlib as _cl, io as _io
    work = tempfile.mkdtemp(prefix="provision-selftest-build-")
    try:
        prod = ".vercel/output/config.json"; outf = os.path.join(work, "runs", "20261013T185245Z-1.eve-api-build.out")
        def builds(leave, text="ok\n"):
            def runner(c, e):
                if leave: os.makedirs(os.path.join(work, ".vercel/output"), exist_ok=True); open(os.path.join(work, prod), "w").write("{}")
                return CP(c, 0, text, "")
            return runner
        buf = _io.StringIO()
        with _cl.redirect_stdout(buf):
            r = heavy_build("vercel build", work, "eve api build", env={}, wait=lambda l: (True, "quiet"), produces=(prod,), out_file=outf,
                            runner=builds(False, "".join(f"step {i}\n" for i in range(80)) + "Bearer abcdefgh12345678\nBuild Completed in .vercel/output\n"), **fit)
        logged = buf.getvalue()
        check("a build that exits 0 without .vercel/output/config.json is a FAILED build: a non-zero exit, the missing file named, never `finished`",
              r.returncode == 1 and "did not leave " + prod in r.stderr and " finished in " not in logged, (r.returncode, r.stderr[-300:]))
        check("  ...its last 60 lines are in the deploy log, secrets hidden, and the whole of it in a file beside the log",
              logged.count("\n    | ") == 60 and "| Build Completed in .vercel/output" in logged and "abcdefgh12345678" not in logged and outf in logged and outf in r.stderr
              and "step 0\n" in open(outf).read() and "abcdefgh12345678" not in open(outf).read(), logged[-400:])
        check("  ...the file sits beside the deploy's log, named after it and the build",
              build_out_path("demo", "eve api build").endswith(".eve-api-build.out") and os.path.join("demo", "deploy") in build_out_path("demo", "eve api build"))
        r = quietly(heavy_build, "vercel build", work, "eve api build", env={}, wait=lambda l: (True, "quiet"), produces=(prod,), runner=builds(True), **fit)
        check("  ...and the build that leaves it is the one that finished", r.returncode == 0, r.returncode)
        seen = iter([{"peak_mb": 4700, "oom_kills": 1, "killed": [{"pid": 7, "name": "MainThread", "anon_mb": 4753}]}, {"peak_mb": 3000, "oom_kills": 0, "killed": []}])
        class Eye:
            def __init__(self, unit=None): self.got = next(seen)
            def stop(self): return self.got
        calls = []
        def runner(c, e): calls.append(e.get("BUILD_CPUS")); return builds(True)(c, e)
        buf = _io.StringIO()
        with _cl.redirect_stdout(buf):
            r = heavy_build("vercel build", work, "eve api build", env={}, wait=lambda l: (True, "quiet"), produces=(prod,), runner=runner, **dict(fit, watch=Eye))
        check("a build whose child the kernel killed while the tool exited 0: said (`killed ... at 4753 MB`), then built once more, tight",
              r.returncode == 0 and len(calls) == 2 and calls[1] == "1" and "at 4753 MB" in buf.getvalue() and buf.getvalue().count(" finished in ") == 1, (calls, buf.getvalue()[-500:]))
        # an app too big for the machine whatever leaves: stop before building, and ask for a bigger machine
        for i in range(60): os.makedirs(os.path.join(work, "agent", "subagents", f"s{i}")); open(os.path.join(work, "agent", "subagents", f"s{i}", "agent.ts"), "w").write("")
        calls = []; AR.NOTES.update({"needs": []})
        r = quietly(heavy_build, "vercel build", work, "eve api build", env={}, wait=lambda l: (True, "quiet"), who="bigapp", produces=(prod,),
                    runner=lambda c, e: calls.append(c) or CP(c, 0, "", ""), **dict(fit, probe=lambda: dict(idle8, disk_free_mb=1000)))
        asked = [n for n in AR.NOTES["needs"] if n["kind"] == "approval" and "bigger factory machine" in n["name"]]
        check("an app whose build needs more than all of this machine's memory and swap: nothing built, the capacity exit, the numbers, and the request for a "
              "bigger machine as an approval only the operator gives", not calls and r.returncode == buildfit.CAPACITY_RC and "60 subagents" in r.stderr and len(asked) == 1
              and "Resize" in asked[0]["how"] and "bigapp" in asked[0]["how"] and "16 GB memory" in asked[0]["how"], (calls, r.returncode, r.stderr[:500]))
        AR.NOTES.update({"needs": []})
    finally: shutil.rmtree(work, ignore_errors=True)
    check("an OOM reported only in the output counts", buildfit.killed(1, 'Error: Command "npm run build:eve" exited with 137', None, None) == "kernel")
    check("an ordinary failure does not", buildfit.killed(1, "Type error: foo", None, None) is None)
    # 5. the record a stopped deploy leaves
    SHIPPED.clear()
    check("nothing shipped says the old deployment still serves", "still serving" in shipped_note())
    SHIPPED.append(("workflow", "https://w.vercel.app"))
    check("a partial deploy names what it replaced and what it did not", "Replaced in production before it stopped: workflow" in shipped_note() and "api, web" in shipped_note(), shipped_note())
    d = tempfile.mkdtemp(prefix="provision-selftest-")
    try:
        app = {"status": "stamping"}
        _revert(d, app, "x" * 1000, shipped_note())
        got = load(os.path.join(d, "application.json"))
        check("revert keeps the whole note after a long reason", got["status"] == "reverted" and got["revert"]["reason"].endswith(shipped_note()), got)
    finally:
        shutil.rmtree(d, ignore_errors=True); SHIPPED.clear()
    # 6. SIGTERM becomes a SystemExit the revert handler catches
    prev = signal.signal(signal.SIGTERM, _on_signal)
    try:
        os.kill(os.getpid(), signal.SIGTERM); time.sleep(1); check("SIGTERM unwinds", False, "no exception")
    except SystemExit as e: check("SIGTERM unwinds as SystemExit naming the signal", "SIGTERM" in str(e), e)
    finally: signal.signal(signal.SIGTERM, prev)
    # 7. the deploy window (mold_v1-143): no step of SCHEMA_CHAIN lets app_rw read another workspace
    for mode in ("fail_closed", "on"):
        seen = _window_model(SCHEMA_CHAIN, split=_split_push, mode=mode)
        check(f"[{mode}] no step of the schema chain opens a workspace to another", not seen, seen[:4])
    before = _window_model(("push --force", "migrate", "bootstrap", "task-workflow", "cover", "prove", "publish"))
    check("the model catches the chain as it was (push --force, then bootstrap, before cover)",
          any(x.startswith("push") for x in before) and any(x.startswith("bootstrap") for x in before), before[:4])
    check("  ...and hold alone does not hide push --force (it disables RLS under the guard)",
          any(x.startswith("push") for x in _window_model(("hold", "push --force") + SCHEMA_CHAIN[2:], split=_split_push)))
    check("  ...and neither does a drift step that applies the whole plan",
          _window_model(SCHEMA_CHAIN, split=lambda st: (st, [])) != [])
    # item 5: a table the journal creates mid-chain (and backfills) is never readable before it is guarded
    first_cut = ("hold", "push", "migrate", "drift", "bootstrap", "task-workflow", "cover", "release", "prove", "publish")
    fc = _window_model(first_cut, split=_split_push, old_hold=True)
    check("the model catches a journal-created table under the first cut (one hold, default grant kept)",
          any("journal_new" in x for x in fc), fc[:3])
    check("  ...and re-holding alone is not enough while app_rw keeps its default grant on new tables",
          any("journal_new" in x for x in _window_model(SCHEMA_CHAIN, split=_split_push, old_hold=True)))
    pos = lambda k, after=-1: next((i for i, x in enumerate(SCHEMA_CHAIN) if x == k and i > after), -1)
    ok_order = (0 <= pos("hold") < pos("push") < pos("migrate") < pos("hold", pos("migrate")) < pos("drift")
                < pos("hold", pos("drift")) < pos("bootstrap") < pos("cover") < pos("release") < pos("prove") < pos("publish"))
    check("SCHEMA_CHAIN holds first, again after the journal and after drift, and releases only after cover", ok_order, SCHEMA_CHAIN)
    # item 6: the guard and rls-cover read their predicates from ONE module
    lib = os.path.join(ROOT, ".claude/scripts/lib")
    src = {f: open(os.path.join(lib, f)).read() for f in ("rls-policy.mjs", "rls-cover.mjs", "deploy-window.mjs", "verify-apprw.mjs")}
    check("rls-policy.mjs defines CONTROL_PLANE, STRICT, OPEN and orgPredicate",
          all(re.search(rf"export const {k}\b", src["rls-policy.mjs"]) for k in ("CONTROL_PLANE", "STRICT", "OPEN", "orgPredicate")))
    for f in ("rls-cover.mjs", "deploy-window.mjs"):
        check(f"{f} imports orgPredicate from rls-policy.mjs and defines no predicate of its own",
              re.search(r"import \{[^}]*\borgPredicate\b[^}]*\} from \"\./rls-policy\.mjs\"", src[f]) is not None
              and not re.search(r"const (STRICT|OPEN|CONTROL_PLANE)\s*=\s*(new Set|`|\[)", src[f]), f)
    check("verify-apprw.mjs takes its control plane from rls-policy.mjs",
          "CONTROL_PLANE as CONTROL_SET" in src["verify-apprw.mjs"] and '["orgs", "org_members", "org_invites"]' not in src["verify-apprw.mjs"])
    # item 2: the printed plan is read whole — measured drizzle-kit 0.31 output, PK drop without `;`
    DL = ("No config path provided, using default 'drizzle.config.ts'\nUsing 'postgres' driver for database querying\n\n"
          "\x1b[48;5;244m\x1b[38;5;16m Warning \x1b[39m\x1b[49m You are about to execute current statements:\n\n"
          'CREATE TABLE "t4" (\n\t"id" text PRIMARY KEY NOT NULL,\n\t"org_id" text NOT NULL\n);\n\n'
          'ALTER TABLE "t1" ALTER COLUMN "n" SET DATA TYPE integer;\nALTER TABLE "t2" DROP CONSTRAINT "t2_a_pk"\n'
          'ALTER TABLE "t2" ALTER COLUMN "a" DROP NOT NULL;\nALTER TABLE "t2" ADD CONSTRAINT "t2_a_b_pk" PRIMARY KEY("a","b");\n'
          'truncate table "t1" cascade;\nALTER TABLE "t1" ADD COLUMN "m" text NOT NULL;\n\n'
          " Warning  Found data-loss statements:\n· You're about to change t2 primary key. This statements may fail and you table may left without primary key\n"
          "· You're about to add not-null m column without default value, which contains 1 items\n\n"
          "THIS ACTION WILL CAUSE DATA LOSS AND CANNOT BE REVERTED\n\nDo you still want to push changes?\n"
          "Error: Interactive prompts require a TTY terminal (process.stdin.isTTY or process.stdout.isTTY is false).\n")
    st, notes = _push_plan(DL)
    check("every printed statement is its own statement, the PK drop without `;` included",
          len(st) == 7 and 'ALTER TABLE "t2" DROP CONSTRAINT "t2_a_pk";' in st and st[0].endswith(");"), st)
    st2, _ = _push_plan(f" Warning  {DRY_RUN_HEAD}\n\nALTER TABLE \"a\" ADD COLUMN \"z\" text;\nALTER TABLE \"t2\" DROP CONSTRAINT \"t2_a_pk\"\n\nError: Interactive prompts require a TTY")
    check("  ...and a last statement without `;` is kept, not discarded", st2[-1:] == ['ALTER TABLE "t2" DROP CONSTRAINT "t2_a_pk";'], st2)
    st3, _ = _push_plan(f" Warning  {DRY_RUN_HEAD}\n\nDO $$ BEGIN\n ALTER TABLE \"a\" ADD CONSTRAINT \"f\" FOREIGN KEY (\"x\") REFERENCES \"b\"(\"x\");\n"
                        "EXCEPTION\n WHEN duplicate_object THEN null;\nEND $$;\nALTER TABLE \"a\" ADD COLUMN \"z\" text;\n\nError: x")
    check("  ...and a DO block stays one statement", len(st3) == 2 and st3[0].startswith("DO $$") and st3[0].endswith("END $$;"), st3)
    for bad in ("  stray text", "DO $$ BEGIN\n SELECT 1;"):
        try: _push_plan(f" Warning  {DRY_RUN_HEAD}\n{bad}\nError: x"); check(f"  ...and unreadable output raises ({bad[:12]!r})", False)
        except DryRunError: check(f"  ...and unreadable output raises ({bad[:12]!r})", True)
    # item 1 (and 3, 4): drift refuses data loss and undeclared index drops, and says why a check could not run
    CP = subprocess.CompletedProcess
    def drift(out, rc=0, probe_ro=(0, '{"action":"probe","read_only":true}'), probe_plain=(0, "{}")):
        calls = []
        def run(script, env):
            calls.append(env["ACTION"])
            if env["ACTION"] == "probe":
                code, line = probe_ro if "read_only" in env["ADMIN_URL"] else probe_plain
                return CP(script, code, line, "" if code == 0 else "deploy window probe could not be measured — cannot reach the database")
            return CP(script, 0, '{"action":"apply","applied":1}', "")
        try: apply_drift(lambda c, e: CP(c, rc, out, ""), run, "postgresql://u:p@h/db", "fail_closed", "hint"); return None, calls
        except SystemExit as e: return str(e), calls
    err, calls = drift(DL)
    check("a plan that would truncate or drop data stops the deploy and applies nothing",
          err and "DELETE data" in err and "truncate" in err and "apply" not in calls, (err, calls))
    err, calls = drift(f" Warning  {DRY_RUN_HEAD}\n\nALTER TABLE \"t\" DROP COLUMN \"c\";\n\nError: x")
    check("  ...DROP COLUMN too, even without drizzle's own data-loss notice", err and "DROP COLUMN" in err and "apply" not in calls, err)
    err, calls = drift(f" Warning  {DRY_RUN_HEAD}\n\nDROP INDEX \"x_idx\";\nDROP INDEX \"workflow_definitions_one_default_idx\";\n\nError: x")
    check("an undeclared index drop is named and refused; the mold's own out-of-band index is only set aside",
          err and '"x_idx"' in err and "workflow_definitions" not in err and "apply" not in calls, err)
    err, calls = drift(f" Warning  {DRY_RUN_HEAD}\n\nDROP INDEX \"workflow_definitions_one_default_idx\";\nALTER TABLE \"a\" ADD COLUMN \"z\" text;\n\nError: x")
    check("  ...and plain drift beside it is applied", err is None and calls[-1] == "apply", (err, calls))
    err, _ = drift("", rc=1)
    check("a dry run that exits 1 with no output is 'could not connect', never drift", err and "could not connect to the database for the schema check" in err, err)
    err, _ = drift("", probe_ro=(3, ""), probe_plain=(3, ""))
    check("  ...said before drizzle-kit even runs, when the database cannot be reached", err and "could not connect" in err, err)
    err, _ = drift("", probe_ro=(3, ""), probe_plain=(0, "{}"))
    check("a provider that refuses the read-only option gets its own sentence", err and "refused the read-only connection option" in err, err)
    err, _ = drift("", probe_ro=(0, '{"read_only":false}'))
    check("  ...and one that silently ignores it is refused", err and "did not apply it" in err, err)
    err, _ = drift("· You're about to add t1_org_id_unique unique constraint to the table, which contains 1 items. Do you want to truncate t1 table?\n\nError: Interactive prompts require a TTY terminal")
    check("a new unique constraint on a table with rows is named, not read as drift", err and "t1_org_id_unique" in err and "migration" in err, err)
    err, _ = drift("Error: Interactive prompts require a TTY terminal\nError: Interactive prompts require a TTY terminal")
    check("a rename question says rename", err and "RENAMED" in err, err)
    check("an up-to-date database plans nothing", _push_plan("[i] No changes detected") == ([], []))
    try: _push_plan("[✓] Changes applied"); check("a dry run that applied something stops the deploy", False)
    except DryRunError: check("a dry run that applied something stops the deploy", True)
    ro = _read_only("postgresql://u:p@h/db?sslmode=require&options=endpoint%3Dep-x")
    check("the dry run's URL is read-only and keeps an existing options value",
          "default_transaction_read_only%3Don" in ro and "endpoint%3Dep-x" in ro and "sslmode=require" in ro, ro)
    self_test_agent(check)
    # mold_v1-239: the address after a deploy is READ from Vercel, against the 2026-10-12 world (someone else holds
    # example-compliance.vercel.app; Vercel gave our project example-compliance-neon). The old stable_url() answered the stranger's.
    V = vercel_addr.FakeVercel(); V.strangers = {"example-compliance.vercel.app": "someone else's product"}
    V.add("example-compliance", ["example-compliance-neon.vercel.app"]); V.add("other-app", ["other-app.vercel.app"])
    _saved = globals()["_addr_api"]; globals()["_addr_api"] = lambda *a_, **k_: V.api
    _env = os.environ.pop("FACTORY_REHEARSAL", None)
    try:
        cli = "Production: https://example-compliance-abc123-team.vercel.app [2m]\nAliased: https://example-compliance.vercel.app [3s]"
        check("alias reading: after the deploy the address is the one Vercel files under the project, not <project>.vercel.app",
              _deployed_address("example-compliance", cli, None, {"vercel": {"team": "t"}}) == "https://example-compliance-neon.vercel.app")
        try: got = _deployed_address("example-compliance", "Production: https://other-app-abc123-team.vercel.app", None, {"vercel": {"team": "t"}}); check("a deployment of another project is never read as ours", False, got)
        except SystemExit as e: check("a deployment of another project is never read as ours (stops, nothing sent)", "Nothing was sent" in str(e), e)
        check("the guard refuses the stranger's address for the web project", not _guard({"target": "vercel", "vercel": {"team": "t", "project": "example-compliance"}}, "https://example-compliance.vercel.app", "web")[0])
        check("the front door is the verified address when no own domain was switched to", _front_door({"vercel": {"project": "example-compliance"}}, "https://example-compliance-neon.vercel.app", None) == "https://example-compliance-neon.vercel.app")
        check("  ...and an own domain Vercel does not file under the project is not the front door",
              _front_door({"target": "vercel", "vercel": {"project": "example-compliance", "custom_domain": "compliance.example.com", "production_url": "https://compliance.example.com"}},
                          "https://example-compliance-neon.vercel.app", None) == "https://example-compliance-neon.vercel.app")
    finally:
        globals()["_addr_api"] = _saved
        if _env is not None: os.environ["FACTORY_REHEARSAL"] = _env
    self_test_release(check)
    import operator_run; operator_run.self_test(check)   # --operator (mold_v1-230): parsing, allow-list, masking, both targets
    org_one.self_test(check)                             # org #1 for a mold that reads it (DEFAULT_ORG_ID / DEFAULT_ORG_DOMAIN)
    self_test_single(check)                              # a single-service mold (mold_v0-028): the hand-off and its own module
    self_test_build_caches(check)                        # a typecheck's build cache never refuses an in-tree deploy (mold_v0-153)
    self_test_ledger_key(check)                          # --generate-secret and the profile's keys (mold_v0-227)
    import migration_rehearsal                           # --rehearse-migrations (mold_v0-142): a stand-in Neon API and runner
    check("lib/migration_rehearsal.py --self-test passes (copy, rehearse, delete; plan, yes, key, lock, failures)", migration_rehearsal.self_test() == 0)
    if fails:
        sys.exit("self-test FAILED:\n  " + "\n  ".join(fails))
    print(f"self-test ok: {n[0]} checks (deadlines, deploy watch, headroom, OOM retry, honest revert, signals, deploy window; "
          f"--json, exit codes, the deploy lock, --background and status, a piped secret refused; "
          f"release: the mold CI gate, rollback on a failed health check or smoke test, promote after a rollback, --rollback; "
          f"a single-service mold's hand-off and lib/single_service.py)")

def self_test_ledger_key(check):
    """mold_v0-227: APP_LEDGER_SIGNING_KEY is required while audit.sign is on, made by --generate-secret (never printed),
    and refused for a mold that declares none. The Vercel and server paths are in lib/single_service_selftest.py."""
    import ledger_key
    check("lib/ledger_key.py --self-test passes (the profile switch, the key, never printed, no overwrite, rotation)", ledger_key.self_test() == 0)
    check("--generate-secret is its own action in the run log", _action(["x", "--generate-secret", "APP_LEDGER_SIGNING_KEY"]) == "generate-secret")
    src = open(os.path.abspath(__file__)).read()
    check("--generate-secret on a mold that declares no generated key is refused before --set-secret's writer",
          src.index('if "--generate-secret" in a:\n        # mold_v0-227') < src.index('    if "--set-secret" in a:\n        return set_secret('))
    st = json.load(open(os.path.join(ROOT, ".claude", "settings.json")))
    check("--generate-secret asks first in .claude/settings.json, like --set-secret (it writes a secret)",
          all(f"Bash(python3 {d}/scripts/provision.py * --generate-secret*)" in st["permissions"]["ask"] for d in (".claude", ".agents")))

def self_test_build_caches(check):
    """mold_v0-153: `npm run typecheck` writes web/tsconfig.tsbuildinfo inside an in-tree mold's codebase. That cache (and
    the other build caches in intree.BUILD_CACHES), ignored or untracked, never makes the deploy gate say the codebase is
    "not exactly commit X"; a real edit, an untracked source file and an ignored file the deploy would carry still do."""
    import intree
    t = tempfile.mkdtemp(prefix="provision-selftest-caches-")
    try:
        cb = os.path.join(t, "molds", "m0", "codebase"); os.makedirs(os.path.join(cb, "web"))
        open(os.path.join(cb, "web", "a.ts"), "w").write("a\n"); open(os.path.join(cb, ".gitignore"), "w").write("node_modules/\ndist/\n")
        open(os.path.join(cb, "web", ".gitignore"), "w").write("*.tsbuildinfo\n/.next/\n")
        def g(*argv): return subprocess.run(["git", "-C", t, "-c", "user.name=t", "-c", "user.email=t@example.com", *argv], capture_output=True, text=True).returncode
        if g("init", "-q") or g("add", "-A") or g("commit", "-qm", "base"): check("build caches: a scratch git repository", False); return
        def dirty(): return intree.uncommitted("m0", t, ["node_modules"])
        open(os.path.join(cb, "web", "tsconfig.tsbuildinfo"), "w").write("{}\n")               # ignored by web/.gitignore
        open(os.path.join(cb, "tsconfig.tsbuildinfo"), "w").write("{}\n")                      # no rule covers it: untracked
        os.makedirs(os.path.join(cb, "web", ".next", "cache")); open(os.path.join(cb, "web", ".next", "cache", "x"), "w").write("1\n")
        os.makedirs(os.path.join(cb, "node_modules", "p")); open(os.path.join(cb, "node_modules", "p", "i.js"), "w").write("1\n")
        check("build caches: tsconfig.tsbuildinfo (ignored or untracked) and .next do not make the codebase 'not exactly HEAD'", dirty() == [], dirty())
        open(os.path.join(cb, "web", "a.ts"), "w").write("edited\n")
        check("  ...an edit to a tracked file still counts", any(d.endswith("web/a.ts") for d in (dirty() or [])), dirty())
        g("checkout", "--", "molds/m0/codebase/web/a.ts"); open(os.path.join(cb, "web", "b.ts"), "w").write("b\n")
        check("  ...an untracked source file still counts", any(d.endswith("web/b.ts") for d in (dirty() or [])), dirty())
        os.remove(os.path.join(cb, "web", "b.ts")); os.makedirs(os.path.join(cb, "dist")); open(os.path.join(cb, "dist", "x.js"), "w").write("1\n")
        check("  ...an ignored file the deploy would carry (dist) still counts", any("dist" in d for d in (dirty() or [])), dirty())
    finally:
        shutil.rmtree(t, ignore_errors=True)
    rule = subprocess.run(["git", "-C", ROOT, "check-ignore", "-q", "molds/mold_v0/codebase/tsconfig.tsbuildinfo"], capture_output=True)
    check("this repository git-ignores *.tsbuildinfo inside a mold's codebase", rule.returncode in (0, 128), rule.returncode)

def self_test_single(check):
    """mold_v0-028: a single-service app is handed to lib/single_service.py before any mold_v1 path, a compose_remote
    deploy is under the deploy lock and the CI gate like every deploy, and that module's own offline checks pass."""
    check("mold_v0 is a single-service mold, mold_v1 is not", single_service.applies({"mold_id": "mold_v0"}) and not single_service.applies({"mold_id": "mold_v1"}))
    src = open(os.path.abspath(__file__)).read()
    hand, op, vr = (src.index(x) for x in ('if single_service.applies(app) or target == "compose_remote":', 'if "--operator" in (a[:a.index("--")]', 'if target == "vm_remote":\n'))
    check("the hand-off comes before --operator and the vm_remote, Vercel and local paths", hand < op < vr)
    check("--deploy-remote of a compose_remote app takes the deploy lock", "--deploy-remote" in DEPLOY_FLAGS and _action(["x", "--deploy-remote"]) == "deploy")
    r = subprocess.run([sys.executable, os.path.join(ROOT, ".claude/scripts/lib/single_service_selftest.py")], capture_output=True, text=True, timeout=600)
    check("lib/single_service_selftest.py passes", r.returncode == 0, (r.stdout + r.stderr).strip()[-600:])
    if r.returncode == 0: print("  " + r.stdout.strip().splitlines()[-1])

def self_test_agent(check):
    """The agent interface, end to end in a throwaway factory with a refusing stand-in `vercel` first on PATH: one JSON
    result, exit 3 with the missing names, a piped secret refused unread, the deploy lock (exit 4), --background and
    status. Nothing here reaches Vercel."""
    here = os.path.dirname(os.path.abspath(__file__))
    t = tempfile.mkdtemp(prefix="provision-agent-selftest-")
    try:
        shutil.copytree(here, os.path.join(t, ".claude", "scripts"), ignore=shutil.ignore_patterns("__pycache__", "fixtures"))
        a = os.path.join(t, "state", "application", "app1"); os.makedirs(a); os.makedirs(os.path.join(t, "molds", "m1", "codebase"))
        json.dump({"molds": [{"mold_id": "m1", "status": "active"}]}, open(os.path.join(t, "state", "factory.json"), "w"))
        json.dump({"app_id": "app1", "mold_id": "m1", "status": "planned"}, open(os.path.join(a, "application.json"), "w"))
        json.dump({"target": "vercel", "secret_store": "vercel_env", "vercel": {"team": "t", "project": "app-one"}, "secrets": ["RESEND_API_KEY"],
                   "secrets_user": ["RESEND_API_KEY"]}, open(os.path.join(a, "infrastructure.json"), "w"))
        json.dump({"postgres": {"provider": "neon", "scope": "fresh", "rls": "off"}, "blob": {"provider": "vercel_blob"}}, open(os.path.join(a, "datastores.json"), "w"))
        b = os.path.join(t, "bin"); os.makedirs(b)
        open(os.path.join(b, "vercel"), "w").write("#!/bin/sh\nsleep 1\necho 'Error: Project not found. (404)' >&2\nexit 1\n"); os.chmod(os.path.join(b, "vercel"), 0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith("FACTORY_")}
        env.update(PATH=b + os.pathsep + env.get("PATH", ""), PROVISION_MIN_FREE_MB="0", PROVISION_MAX_LOAD="100000", PROVISION_HEADROOM_WAIT_S="0")
        P = os.path.join(t, ".claude", "scripts", "provision.py")
        def go(*args, inp=None, extra=None):
            r = subprocess.run([sys.executable, P, "app1", *args], cwd=t, env=dict(env, **(extra or {})), capture_output=True, text=True, input=inp)
            try: d = json.loads(r.stdout)
            except ValueError: d = {}
            return r.returncode, d, r
        code, d, r = go("--json")
        check("--json: one result with the seven keys", set(d) == {"ok", "status", "summary", "next", "needs", "log", "details"}, r.stdout[-300:])
        check("  ...a missing key is needs_human, exit 3, named in needs with the separate-terminal hidden-prompt instruction",
              code == 3 and d.get("status") == "needs_human" and d["needs"][0]["name"] == "RESEND_API_KEY" and d["needs"][0]["kind"] == "secret"
              and "separate terminal" in d["needs"][0]["how"] and "--set-secret RESEND_API_KEY" in d["needs"][0]["how"], d)
        check("  ...and the long output is in the log, not on stdout", "Almost there" in open(d.get("log") or os.devnull).read() and "Almost there" not in r.stdout)
        code, _, r = go()
        check("without --json the check prints as before and exits 3 for the operator's key", code == 3 and "--set-secret RESEND_API_KEY" in r.stdout, r.stdout[-200:])
        v = "re_SELFTEST_never_read_12345"
        code, d, r = go("--set-secret", "RESEND_API_KEY", "--json", inp=v + "\n")
        check("a piped secret is refused: exit 3, needs_human, nothing written", code == 3 and d.get("status") == "needs_human" and d["needs"][0]["name"] == "RESEND_API_KEY", r.stdout[-300:])
        check("  ...and the value is in no output and no log", v not in r.stdout + r.stderr and v not in open(d.get("log") or os.devnull).read())
        code, d, r = go("--set-secret", "RESEND_API_KEY", inp=v + "\n", extra={"FACTORY_SECRET_FROM_STDIN": "1"})
        check("  ...even with FACTORY_SECRET_FROM_STDIN=1 when the caller is not mint.py", code == 3 and "refused on purpose" in r.stderr, r.stderr[-200:])
        sys.path.insert(0, os.path.join(here, "lib")); import runs as R
        lk = R.Lock(t, "app1", "deploy"); lk.acquire(["provision.py", "app1", "--deploy"])
        code, d, r = go("--deploy", "--json")
        check("a second deploy while the lock is held: exit 4, the holder's pid and the status command",
              code == 4 and d.get("details", {}).get("holder", {}).get("pid") == os.getpid() and "status" in d.get("next", ""), r.stdout[-300:])
        lk.release()
        code, d, r = go("--deploy", "--background", "--json")
        check("--background: returns at once, status running, exit 0, with the status command", code == 0 and d.get("status") == "running" and "provision.py app1 status" in d.get("next", ""), r.stdout[-300:])
        code2, d2, _ = go("--deploy", "--background", "--json")
        check("  ...a second background start while it runs: exit 4", code2 == 4 and d2.get("status") == "running", d2)
        code, d, r = go("status", "--json")
        check("status while it runs: running", d.get("status") == "running", d)
        for _ in range(150):
            code, d, r = go("status", "--json")
            if d.get("status") != "running": break
            time.sleep(0.2)
        check("status after it ends: the deploy's own result (needs_human, the key, exit 3)", code == 3 and d.get("status") == "needs_human" and d["needs"][0]["name"] == "RESEND_API_KEY", d)
    finally:
        shutil.rmtree(t, ignore_errors=True)

def self_test_release(check):
    """Only what passed, and only what answers, end to end: `provision.py --deploy`, `--smoke`, `--rollback` and
    `--deploy-remote` as subprocesses in a throwaway factory, in a REHEARSAL (FACTORY_REHEARSAL, lib/services.py) whose
    vercel, curl, http and gh are fixtures/release/fake.py. Nothing real is called: any other outside name refuses."""
    here = os.path.dirname(os.path.abspath(__file__))
    fake = os.path.join(here, "fixtures", "release", "fake.py")
    if not os.path.isfile(fake): return check("the release fixture is present (fixtures/release/fake.py)", False, fake)
    t = tempfile.mkdtemp(prefix="provision-release-selftest-")
    try:
        shutil.copytree(here, os.path.join(t, ".claude", "scripts"), ignore=shutil.ignore_patterns("__pycache__", "fixtures"))
        sha = "c0ffee" + "0" * 34
        os.makedirs(os.path.join(t, "state", "application"))
        json.dump({"molds": [{"mold_id": "m1", "status": "active", "source": {"commit": sha}}]}, open(os.path.join(t, "state", "factory.json"), "w"))
        os.makedirs(os.path.join(t, "molds", "m1", "codebase"))
        local = os.path.join(t, "local.json"); json.dump({"mold_sources": {"m1": "https://github.com/acme/base.git"}}, open(local, "w"))
        def mkapp(app_id, infra):
            a = os.path.join(t, "state", "application", app_id); os.makedirs(a)
            json.dump({"app_id": app_id, "mold_id": "m1", "status": "planned", "model": {"provider": "cloudflare"},
                       "capabilities": {"web_search": False, "browser": False}, "workspace": {"org": {"org_id": "org_own"}}},
                      open(os.path.join(a, "application.json"), "w"))
            json.dump(infra, open(os.path.join(a, "infrastructure.json"), "w"))
            json.dump({"postgres": {"provider": "neon", "scope": "fresh", "rls": "off"}, "blob": {}}, open(os.path.join(a, "datastores.json"), "w"))
            return a
        a = mkapp("app1", {"target": "vercel", "secret_store": "vercel_env", "vercel": {"team": "t", "project": "app-one"},
                           "secrets": [], "secrets_user": [], "secrets_derived": []})
        mkapp("app2", {"target": "vm_remote", "secret_store": "vm_env_file", "vm_remote": {}, "secrets": [], "secrets_user": []})
        reh = os.path.join(t, ".reh"); b = os.path.join(reh, "bin"); priv = os.path.join(t, ".private"); os.makedirs(b); os.makedirs(priv)
        shutil.copy(fake, os.path.join(b, "fake.py")); os.chmod(os.path.join(b, "fake.py"), 0o755)
        for nm in ("vercel", "curl", "http", "gh"): os.symlink("fake.py", os.path.join(b, nm))
        W = os.path.join(reh, "world.json")
        def world(**kw):
            w = json.load(open(W)) if os.path.exists(W) else {"projects": {}, "token": "tok-operator", "memberships": [{"orgId": "customer_a"}, {"orgId": "org_own", "role": "owner"}]}
            w.update(kw); json.dump(w, open(W, "w"))
            return w
        world(ci="green")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FACTORY_", "MOLD_V1_SESSION"))}
        env.update(FACTORY_REHEARSAL=reh, FACTORY_PRIVATE_DIR=priv, FACTORY_LOCAL=local, PROVISION_MIN_FREE_MB="0", PROVISION_MAX_LOAD="100000",
                   PROVISION_HEADROOM_WAIT_S="0", PROVISION_ROLLBACK_POLL_S="0.05", PROVISION_ROLLBACK_WAIT_S="5", PYTHONDONTWRITEBYTECODE="1")
        P = os.path.join(t, ".claude", "scripts", "provision.py")
        def go(app_id, *args):
            r = subprocess.run([sys.executable, P, app_id, *args], cwd=t, env=env, capture_output=True, text=True, timeout=300)
            return r.returncode, r.stdout + r.stderr
        st = lambda: load(os.path.join(a, "application.json")); inf = lambda: load(os.path.join(a, "infrastructure.json"))
        prod = lambda: {n: p.get("prod") for n, p in json.load(open(W))["projects"].items()}
        ndeps = lambda: sum(len(p["deps"]) for p in json.load(open(W))["projects"].values())
        calls = lambda: open(W + ".calls").read() if os.path.exists(W + ".calls") else ""
        session = os.path.join(priv, "app1.session.json")
        # the gate: red, then still running, both refused before anything is created or deployed
        world(ci="red")
        code, out = go("app1", "--deploy")
        check("red mold CI: --deploy refuses, naming the check, before anything is deployed",
              code == 1 and "not deploying" in out and "build (failure)" in out and ndeps() == 0 and st()["status"] == "planned", out[-600:])
        check("  ...and the verdict is in state", inf().get("deploy_gate", {}).get("verdict") == "red", inf().get("deploy_gate"))
        world(ci="pending")
        code, out = go("app1", "--deploy")
        check("pending mold CI: --deploy refuses, saying it is still running", code == 1 and "still running" in out and ndeps() == 0, out[-400:])
        code, out = go("app2", "--deploy-remote")
        check("  ...and so does --deploy-remote, before the server is contacted", code == 1 and "not deploying" in out and "ssh" not in calls(), out[-400:])
        code, out = go("app1", "--deploy", "--allow-unverified-mold", "rehearsal: CI is down")
        g = inf().get("deploy_gate", {})
        check("--allow-unverified-mold with a reason deploys anyway and records the reason",
              g.get("override", {}).get("reason") == "rehearsal: CI is down" and "deploying anyway" in out and ndeps() == 3, (g, out[-400:]))
        # a first deploy: green gate, deployed and healthy, then the smoke test asks for a sign-in (exit 3)
        world(ci="green")
        check("a first deploy with no sign-in on hand: deployed, healthy, then exit 3 'needs a sign-in'",
              code == 3 and "needs a sign-in" in out and st()["status"] == "stamped" and inf()["vercel"]["smoke"]["result"] == "needs_sign_in", out[-600:])
        json.dump({"token": "tok-operator", "expires_at": int(time.time()) + 7 * 86400}, open(session, "w"))
        code, out = go("app1", "--smoke")
        check("--smoke once signed in: one chat answered in the operator's workspace, recorded",
              code == 0 and inf()["vercel"]["smoke"]["result"] == "pass" and '"org": "org_own"' in calls() and '"org": "customer_a"' not in calls(), out[-400:])
        # mold_v1-242: Google sign-in is checked after a deploy and in --smoke (lib/google_signin.py). A rehearsal asks
        # nobody; FACTORY_GOOGLE_SIGNIN says what the reading is, through the real recorder and the real exits.
        check("mold_v1-242: every deploy and --smoke records a Google sign-in reading (in a rehearsal: could not be checked, never a failure)",
              (inf().get("google_sign_in") or {}).get("check", {}).get("result") == "unknown" and "Google sign-in: could not be checked" in out, out[-400:])
        def go_g(reading, *args):
            r = subprocess.run([sys.executable, P, "app1", *args], cwd=t, env=dict(env, FACTORY_GOOGLE_SIGNIN=json.dumps(reading)), capture_output=True, text=True, timeout=300)
            return r.returncode, r.stdout + r.stderr
        gs = lambda: inf()["google_sign_in"]["check"]
        code, out = go_g({"result": "not_working", "detail": "Google does not list this address"}, "--smoke")
        check("  ...a first NOT WORKING is a warning: --smoke still exits 0 on a passing chat, says it in capitals with the numbered steps, and records it",
              code == 0 and gs()["result"] == "not_working" and "Google sign-in: NOT WORKING" in out and "Authorised redirect URIs" in out and '"Save"' in out
              and "https://app-one.rehearsal.invalid" in out and "REGRESSION" not in out and "next" not in gs(), out[-900:])
        rj = subprocess.run([sys.executable, P, "app1", "--google-signin", "--json"], cwd=t, env=dict(env, FACTORY_GOOGLE_SIGNIN='{"result": "not_working"}'), capture_output=True, text=True, timeout=300)
        code, out = rj.returncode, rj.stdout + rj.stderr
        try: dj = json.loads(rj.stdout)
        except ValueError: dj = {}
        check("  ...--google-signin on its own: exit 1 when it does not work, one JSON result whose summary says so and whose next holds the steps",
              code == 1 and "NOT WORKING" in dj.get("summary", "") and "console.cloud.google.com" in dj.get("next", "") and (dj.get("details") or {}).get("google_sign_in", {}).get("result") == "not_working", (code, out[-500:]))
        code, out = go_g({"result": "direct", "detail": "Google lists it"}, "--google-signin")
        check("  ...once it works: exit 0, 'works directly', recorded", code == 0 and gs()["result"] == "direct" and "Google sign-in: works directly" in out, out[-300:])
        code, out = go_g({"result": "unknown"}, "--smoke")
        check("  ...a reading that could not be made is no regression; what was last known is kept", code == 0 and gs()["result"] == "unknown" and gs()["last_known"]["result"] == "direct", (code, out[-300:]))
        code, out = go_g({"result": "not_working", "detail": "Google no longer lists this address"}, "--smoke")
        check("  ...a REGRESSION fails --smoke (exit 1) even though the chat passed, and says it worked before",
              code == 1 and inf()["vercel"]["smoke"]["result"] == "pass" and "REGRESSION: it worked when it was last checked" in out and st()["status"] == "stamped", (code, out[-500:]))
        code, out = go_g({"result": "hub", "detail": "signs in through https://hub.rehearsal.invalid"}, "--smoke")
        check("  ...through the hub is the third result, and working", code == 0 and gs()["result"] == "hub" and "Google sign-in: works through the hub" in out, out[-300:])
        n_before = ndeps(); p_before = prod()
        code, out = go_g({"result": "not_working", "detail": "the hub no longer answers for this address"}, "--deploy")
        check("  ...a REGRESSION fails the DEPLOY's result (exit 1) with the steps, after the app deployed healthy: stamped, promoted, nothing rolled back",
              code == 1 and "Google sign-in REGRESSED" in out and "Nothing was rolled back" in out and st()["status"] == "stamped" and ndeps() == n_before + 3
              and prod() != p_before and "rollback" not in inf()["vercel"], (code, st().get("status"), ndeps() - n_before, "rollback" in inf()["vercel"], out[:600]))
        code, out = go_g({"result": "not_working"}, "--deploy")
        check("  ...the deploy after it, still not working, is the warning again (exit 0): a failure is reported once, not on every deploy",
              code == 0 and "NOT WORKING" in out and "REGRESS" not in out and st()["status"] == "stamped", (code, out[-500:]))
        code, out = go_g({"result": "direct"}, "--smoke")
        check("  ...and it is working again for what follows", code == 0 and gs()["result"] == "direct", out[-300:])
        # --google-hub: state on both apps, nothing deployed, nothing sent anywhere
        a3 = mkapp("app3", {"target": "vercel", "secret_store": "vercel_env", "vercel": {"team": "t", "project": "hub-app", "production_url": "https://hub-app.rehearsal.invalid"},
                            "secrets": [], "secrets_user": [], "secrets_derived": []})
        inf3 = lambda: load(os.path.join(a3, "infrastructure.json"))
        n_before = ndeps(); calls_before = calls()
        code, out = go("app1", "--google-hub", "app3", "--dry-run")
        check("--google-hub --dry-run says what it would do and writes nothing", code == 0 and "will sign in with Google through app3" in out and "nothing was written" in out
              and "hub" not in inf()["google_sign_in"] and "google_sign_in" not in inf3(), out[-500:])
        code, out = go("app1", "--google-hub", "app3")
        check("--google-hub: the hub is recorded on the app and the app's address on the hub's list, and it says each takes effect at its next deploy",
              code == 0 and inf()["google_sign_in"]["hub"]["origin"] == "https://hub-app.rehearsal.invalid" and inf()["google_sign_in"]["hub"]["app_id"] == "app3"
              and [(e["origin"], e["app_id"]) for e in inf3()["google_sign_in"]["answers_for"]] == [("https://app-one.rehearsal.invalid", "app1")]
              and "takes effect when each app is next deployed" in out and "only when you say so" in out, out[-700:])
        check("  ...and it deployed nothing and called nothing outside", ndeps() == n_before and calls() == calls_before, calls()[len(calls_before):][-300:])
        code, out = go_g({"result": "hub", "detail": "signs in through the hub"}, "--smoke")
        check("  ...a later check leaves the hub's list as it is (the address is already on it)", code == 0 and len(inf3()["google_sign_in"]["answers_for"]) == 1 and inf()["google_sign_in"]["check"]["result"] == "hub", out[-300:])
        code, out = go("app1", "--google-hub", "nope")
        check("--google-hub with an app that does not exist refuses and changes nothing", code != 0 and "no such application" in out and inf()["google_sign_in"]["hub"]["app_id"] == "app3", out[-300:])
        code, out = go("app1", "--google-hub", "app1")
        check("--google-hub refuses an app as its own hub", code == 1 and "cannot be its own sign-in hub" in out and inf()["google_sign_in"]["hub"]["app_id"] == "app3", out[-300:])
        code, out = go("app1", "--google-hub", "off")
        check("--google-hub off removes both halves", code == 0 and "hub" not in inf()["google_sign_in"] and inf3()["google_sign_in"]["answers_for"] == [], out[-300:])
        shutil.rmtree(a3)
        # mold_v1-236: --smoke on an app on its own server runs the same check at vm_remote.production_url (it used to
        # print the offline check, "check only ... Ready", and never open a chat)
        a2 = os.path.join(t, "state", "application", "app2"); inf2 = lambda: load(os.path.join(a2, "infrastructure.json"))
        i2 = inf2(); i2["vm_remote"] = {"production_url": "https://app-one.rehearsal.invalid"}; i2["deployed_at"] = "2026-10-12T00:00:00+00:00"
        json.dump(i2, open(os.path.join(a2, "infrastructure.json"), "w"))
        def go_json(app_id, *args):
            r = subprocess.run([sys.executable, P, app_id, "--json", *args], cwd=t, env=env, capture_output=True, text=True, timeout=300)
            try: doc = json.loads(r.stdout)
            except ValueError: doc = {}
            log_ = open(doc["log"]).read() if doc.get("log") and os.path.isfile(doc["log"]) else ""
            return r.returncode, doc, r.stdout + r.stderr + log_
        if os.path.exists(W + ".calls"): os.remove(W + ".calls")
        code, d2, out = go_json("app2", "--smoke")
        check("vm_remote --smoke with no sign-in on hand: needs_human, exit 3, needs names the code and the code-request line",
              code == 3 and d2.get("status") == "needs_human" and d2.get("needs", [{}])[0].get("kind") == "code" and "code-request" in d2["needs"][0].get("how", "")
              and (inf2()["vm_remote"].get("smoke") or {}).get("result") == "needs_sign_in" and "check only" not in out, out[-600:])
        json.dump({"token": "tok-operator", "expires_at": int(time.time()) + 7 * 86400}, open(os.path.join(priv, "app2.session.json"), "w"))
        code, d2, out = go_json("app2", "--smoke")
        check("vm_remote --smoke once signed in: one chat at the server's address in the operator's workspace, pass, exit 0, recorded as vm_remote.smoke",
              code == 0 and d2.get("status") == "done" and (d2.get("details") or {}).get("smoke", {}).get("result") == "pass"
              and (inf2()["vm_remote"].get("smoke") or {}).get("result") == "pass" and "app-one.rehearsal.invalid/eve/v1/session" in calls()
              and '"org": "org_own"' in calls() and '"org": "customer_a"' not in calls() and "tok-operator" not in out, out[-600:])
        check("  ...the same record the Vercel path writes, and no chat is left behind", set(inf2()["vm_remote"].get("smoke") or {"none"}) == set(inf()["vercel"]["smoke"])
              and '"method": "DELETE"' in calls(), (inf2()["vm_remote"].get("smoke"), inf()["vercel"]["smoke"]))
        i2 = inf2(); i2["vm_remote"]["production_url"] = "https://app-gone.rehearsal.invalid"; json.dump(i2, open(os.path.join(a2, "infrastructure.json"), "w"))
        code, d2, out = go_json("app2", "--smoke")
        check("vm_remote --smoke against an address that does not answer: fail, exit 1, recorded", code == 1 and d2.get("status") == "failed"
              and (inf2()["vm_remote"].get("smoke") or {}).get("result") == "fail", out[-400:])
        # mold_v1-230: --operator through provision.py itself: the script's own arguments after -- (even --json and
        # --dry-run) are the script's, a dry run connects to nothing, and without --yes it is exit 3 asking for the yes
        json.dump({"scripts": {"build": "x", "operator:new-org": "node --env-file=.env.local scripts/operator/new-org.mjs"}},
                  open(os.path.join(t, "molds", "m1", "codebase", "package.json"), "w"))
        i2 = inf2(); i2["vm_remote"].update(host="203.0.113.7", domain="app-two.example.com", production_url="https://app-two.example.com")
        json.dump(i2, open(os.path.join(a2, "infrastructure.json"), "w"))
        if os.path.exists(W + ".calls"): os.remove(W + ".calls")
        code, d2, out = go_json("app2", "--operator", "new-org", "--dry-run", "--", "--name", "Acme", "--json", "--password", "hunter2hunter2")
        check("--operator --dry-run through provision.py: one JSON result, exit 0, the node line with the script's own --json kept and its password masked",
              code == 0 and d2.get("status") == "done" and "scripts/operator/new-org.mjs --name Acme --json --password '***'" in (d2.get("details") or {}).get("operator", {}).get("command", "")
              and "hunter2" not in out and not calls(), (code, d2, out[-500:]))
        code, d2, out = go_json("app2", "--operator", "new-org", "--", "--name", "Acme", "--dry-run")
        check("--operator without --yes (a --dry-run after -- is the script's): needs_human, exit 3, an approval in needs, nothing contacted",
              code == 3 and d2.get("status") == "needs_human" and (d2.get("needs") or [{}])[0].get("kind") == "approval" and not calls(), (code, d2))
        code, d2, out = go_json("app2", "--operator", "build", "--dry-run")
        check("--operator with a package script that is not operator:*: exit 2, nothing run", code == 2 and d2.get("status") == "failed", (code, d2))
        first = prod()
        # health fails after a redeploy: every project rolled back to what served before
        world(fault={"app-one-api": "health"})
        code, out = go("app1", "--deploy")
        rb = inf()["vercel"].get("rollback") or {}
        check("a failed health check after a redeploy rolls every project back, exit 1 'rolled back'",
              code == 1 and "rolled back" in out and prod() == first and rb.get("result") == "rolled back" and st()["status"] == "reverted", (out[-700:], rb, prod(), first))
        check("  ...health read again after it, all 200", set(rb.get("health", {}).values()) == {"200"}, rb.get("health"))
        check("  ...and the record says the rollback, not 'replaced in production'", "rolled back" in st()["revert"]["reason"] and "Replaced in production" not in st()["revert"]["reason"], st().get("revert"))
        # after a rollback Vercel stops promoting by itself: the next good deploy is promoted, and is what serves
        code, out = go("app1", "--deploy")
        now = prod()
        check("the next deploy after a rollback is promoted and serves (no stale 'healthy' from the old one)",
              code == 0 and all(now[k] != first[k] for k in first) and "held on an earlier rollback" in out and st()["status"] == "stamped", (out[-600:], now))
        good = prod()
        # the smoke test fails after a redeploy: rolled back
        world(fault={"app-one": "chat"})
        code, out = go("app1", "--deploy")
        check("a failed smoke test (the chat errors) rolls every project back, exit 1 'rolled back'",
              code == 1 and "smoke test failed" in out and "rolled back" in out and prod() == good and st()["status"] == "reverted", (out[-600:], prod(), good))
        # --rollback by hand: the previous production deployment of each project
        code, out = go("app1", "--deploy")
        latest = prod()
        code, out = go("app1", "--rollback")
        check("--rollback: every project back to its previous production deployment, health read, app reverted",
              code == 0 and prod() == good and prod() != latest and st()["status"] == "reverted" and inf()["vercel"]["rollback"]["by"].startswith("the operator"),
              (out[-600:], prod(), good, latest))
        # an app that is not live (reverted just above) with no sign-in on hand deploys like a first deploy, and asks
        # for the sign-in after it (2026-10-12, example_compliance)
        os.remove(session); n0 = ndeps()
        code, out = go("app1", "--deploy")
        check("a redeploy of an app that is not live, no sign-in on hand: deployed, then exit 3 asking for the sign-in",
              code == 3 and "not needed before this deploy" in out and ndeps() > n0 and "Nothing was deployed" not in out, out[-500:])
        # a LIVE app (stamped) with no sign-in on hand stops BEFORE deploying
        s1 = st(); s1["status"] = "stamped"; json.dump(s1, open(os.path.join(a, "application.json"), "w"), indent=2); n0 = ndeps()
        code, out = go("app1", "--deploy")
        check("a redeploy of a live app with no sign-in on hand: exit 3 before anything is deployed", code == 3 and "Nothing was deployed" in out and ndeps() == n0, out[-500:])
        # ---- mold_v1-239: addresses are read from Vercel and verified, never made from a project name ----------------------
        world(ci="green", strangers=["taken-app", "cos", "cos-api"])
        # the stranger's site may see the factory's anonymous "is this name free?" GET of / and nothing else
        stranger_hits = lambda: [h for h in (json.loads(l) for l in calls().splitlines() if '"stranger"' in l)
                                 if h.get("authorization") or not h["url"].endswith(".invalid/")]
        # name collision: none of the three exists and <name>.rehearsal.invalid is someone else's -> a free name, recorded
        a3 = mkapp("app3", {"target": "vercel", "secret_store": "vercel_env", "vercel": {"team": "t", "project": "taken-app"},
                            "secrets": [], "secrets_user": [], "secrets_derived": []})
        i3 = lambda: load(os.path.join(a3, "infrastructure.json"))
        n0 = ndeps(); code, out = go("app3", "--deploy", "--dry-run")
        check("--deploy --dry-run: the plan names the free name it would use, and nothing is created or deployed",
              code == 0 and "taken-app-t" in out and "dry run, read-only" in out and ndeps() == n0 and "taken-app-t" not in json.load(open(W))["projects"]
              and i3()["vercel"]["project"] == "taken-app", out[-900:])
        code, out = go("app3", "--deploy")
        w_ = json.load(open(W))["projects"]
        check("name collision: taken-app.rehearsal.invalid is a stranger's, so the projects are created as taken-app-t and recorded",
              i3()["vercel"]["project"] == "taken-app-t" and (i3()["vercel"].get("name_history") or [{}])[-1].get("from") == "taken-app"
              and {"taken-app-t", "taken-app-t-api", "taken-app-t-workflow"} <= set(w_) and "taken-app" not in w_, (out[-900:], i3()["vercel"]))
        check("  ...and its addresses are its own, read back from Vercel", i3()["vercel"].get("production_url") == "https://taken-app-t.rehearsal.invalid"
              and i3()["vercel"].get("api_url") == "https://taken-app-t-api.rehearsal.invalid", i3()["vercel"])
        # alias reading: the 2026-10-12 world. The three projects exist; cos and cos-api's names are a stranger's.
        for nm in ("cos", "cos-api", "cos-workflow"):
            w_ = json.load(open(W)); w_["projects"][nm] = {"id": "prj_" + nm, "auto": True, "prod": None, "env": {}, "deps": []}; json.dump(w_, open(W, "w"))
        a4 = mkapp("app4", {"target": "vercel", "secret_store": "vercel_env", "vercel": {"team": "t", "project": "cos"},
                            "secrets": [], "secrets_user": [], "secrets_derived": []})
        i4 = lambda: load(os.path.join(a4, "infrastructure.json"))
        json.dump({"token": "tok-operator", "expires_at": int(time.time()) + 7 * 86400}, open(os.path.join(priv, "app4.session.json"), "w"))
        code, out = go("app4", "--deploy")
        v4 = i4()["vercel"]
        check("alias reading: the addresses recorded are the ones Vercel gave (cos-x7, cos-api-x7), not <project>.rehearsal.invalid",
              v4.get("production_url") == "https://cos-x7.rehearsal.invalid" and v4.get("api_url") == "https://cos-api-x7.rehearsal.invalid"
              and v4.get("workflow_url") == "https://cos-workflow.rehearsal.invalid" and code == 0, (out[-900:], v4))
        check("  ...health and the smoke test went to our addresses, and the stranger's site got nothing", not stranger_hits()
              and set(v4.get("health", {}).values()) == {"200"} and (v4.get("smoke") or {}).get("result") == "pass", (stranger_hits(), v4.get("health"), v4.get("smoke")))
        # the ownership guard: state pointing at the stranger's address never receives the session
        bad = i4(); bad["vercel"]["production_url"] = "https://cos.rehearsal.invalid"; json.dump(bad, open(os.path.join(a4, "infrastructure.json"), "w"))
        code, out = go("app4", "--smoke")
        check("ownership guard: --smoke refuses an address Vercel does not file under the app, and sends no token there",
              code == 1 and "refusing to send anything to cos.rehearsal.invalid" in out and not stranger_hits(), (out[-600:], stranger_hits()))
        n0 = ndeps(); code, out = go("app4", "--deploy")
        check("  ...and a redeploy whose recorded address is the stranger's stops before deploying, nothing sent",
              code == 1 and "refusing to send anything" in out and ndeps() == n0 and not stranger_hits(), (out[-600:], stranger_hits()))
        # --rename-projects: the same projects under a free name, the addresses read back and recorded
        bad["vercel"]["production_url"] = v4["production_url"]; json.dump(bad, open(os.path.join(a4, "infrastructure.json"), "w"))
        code, out = go("app4", "--rename-projects", "acme-cos", "--dry-run")
        check("--rename-projects --dry-run changes nothing", code == 0 and "nothing was changed" in out and "cos" in json.load(open(W))["projects"], out[-500:])
        code, out = go("app4", "--rename-projects", "taken-app")
        check("--rename-projects refuses a name someone else holds", code == 1 and "someone else" in out and i4()["vercel"]["project"] == "cos", out[-500:])
        code, out = go("app4", "--rename-projects", "acme-cos")
        v4 = i4()["vercel"]; w_ = json.load(open(W))["projects"]
        check("--rename-projects: same project ids under the new names, the new addresses verified and recorded",
              code == 0 and w_.get("acme-cos", {}).get("id") == "prj_cos" and "cos" not in w_ and v4["project"] == "acme-cos"
              and v4.get("production_url") == "https://acme-cos.rehearsal.invalid" and v4.get("api_url") == "https://acme-cos-api.rehearsal.invalid"
              and (v4.get("name_history") or [{}])[-1].get("to") == "acme-cos", (out[-900:], v4))
    finally:
        shutil.rmtree(t, ignore_errors=True)

def shipped_note():
    """What a stopped deploy really changed in production (mold_v1-106/109). A deploy that died in the eve
    build replaced nothing the web app serves, and the record should say so rather than read as an outage."""
    done = [n for n, _ in SHIPPED]
    rest = [n for n in ("workflow", "api", "web") if n not in done]
    rb = RELEASE.get("rollback")
    if rb:   # the gate or the revert handler put the previous deployments back: say what serves NOW
        return (f"Then {rb['result']}: " + "; ".join(f"{k} {v}" for k, v in rb["projects"].items())
                + ". Health after it: " + (", ".join(f"{k} {v}" for k, v in (rb.get("health") or {}).items()) or "not read") + ".")
    if not done:
        return "Nothing was replaced in production: the previous deployment of every service is still serving."
    return (f"Replaced in production before it stopped: {', '.join(done)}. "
            + (f"Still serving their previous deployment: {', '.join(rest)}." if rest else ""))

def _on_signal(signum, _frame):
    # SIGTERM (a `kill`, a timeout wrapper, systemd) and SIGHUP (a closed terminal) used to end the process
    # without unwinding, so the handler below never ran and the app stayed `stamping` (mold_v1-106). As a
    # SystemExit they land in that handler like any other stop. SIGKILL cannot be caught by anything.
    raise SystemExit(f"the deploy was stopped by {signal.Signals(signum).name} before it finished")

def repo_auto(app_id, adir, reason):
    """After a deploy that finished: one commit to the app's own repository, ONLY if the operator asked for a repository
    AND turned auto_push on (infrastructure.json repository.auto_push; default false). Otherwise nothing runs at all.
    A push that fails says so and never fails the deploy."""
    rec = load(os.path.join(adir, "infrastructure.json")).get("repository")
    if isinstance(rec, dict) and rec.get("auto_push") is True:
        subprocess.run([sys.executable, os.path.join(ROOT, ".claude/scripts/repo.py"), app_id, "auto", "--reason", reason])

def _library():
    s = os.path.join(ROOT, ".claude/scripts")
    if s not in sys.path: sys.path.insert(0, s)
    import library
    return library
def _wants_library(app): return _library().install(app) == "all"

def _main(a):
    if a and a[0] == "--self-test": return self_test()
    if a and a[0] == "--self-test-remote":
        sys.path.insert(0, os.path.join(ROOT, ".claude/scripts/lib")); import vm_remote
        return sys.exit(vm_remote.cli(["--self-test"]))
    if not a or a[0].startswith("-"): sys.exit(__doc__)   # `--help`, or a flag where the app id goes
    # `--deploy --dry-run` is the plan only (mold_v1-239): it used to be read as --deploy, a real deploy with no lock.
    app_id = a[0]; dry = "--dry-run" in a; dry_deploy = "--deploy" in a and dry; deploy = "--deploy" in a and not dry
    adir = os.path.join(ST, "application", app_id)
    if not os.path.isfile(os.path.join(adir, "application.json")):
        sys.exit(f"{app_id}: no such application (state/application/{app_id}/application.json does not exist). "
                 f"Registered: {', '.join(sorted(os.listdir(os.path.join(ST, 'application'))) or ['none'])}. "
                 f"Stamp one first: python3 .claude/scripts/intake.py briefs/{app_id}.md --app {app_id}")
    app = load(os.path.join(adir, "application.json")); infra = load(os.path.join(adir, "infrastructure.json"))
    mold_dir = os.path.join(ROOT, "molds", app["mold_id"], "codebase")   # a branded build dir replaces this after the plan is printed
    secrets = infra.get("secrets", []); target = infra["target"]; store = infra.get("secret_store")
    ds = load(os.path.join(adir, "datastores.json")); prov = ds.get("postgres", {}).get("provider", "supabase")
    global ADMIN_KEYS
    ADMIN_KEYS = (ds.get("postgres", {}).get("admin_url_ref") or PROVIDER_ADMIN.get(prov, "POSTGRES_ADMIN_URL"),)
    print(f"{app_id}: target={target} store={store} postgres={prov} secrets={len(secrets)}")
    if "--rehearse-migrations" in a:
        # mold_v0-142: the next release's migrations on a temporary copy of the live database (a Neon branch), measured
        # and deleted (lib/migration_rehearsal.py). --dry-run is the plan; without --yes it asks for the yes (exit 3).
        import migration_rehearsal
        sys.exit(migration_rehearsal.main_for(app_id, a, app, infra, ds, adir))
    if single_service.applies(app) or target == "compose_remote":
        # A single-service mold (molds/<mold_id>/mold.json; today mold_v0, mold_v0-028): its own compose stack on a
        # server of its own (target compose_remote) or two Vercel projects, its API and its console (mold_v0-029).
        # Nothing below this line applies to it: no mold_v1 projects, no schema chain, no RLS bootstrap, no
        # workspaces. One module owns it (lib/single_service.py).
        head = a[:a.index("--")] if "--" in a else a   # what follows `--` is an operator script's (--operator)
        real = ("--deploy-remote" in head or "--deploy" in head) and not dry and "--operator" not in head
        if real and single_service.applies(app): deploy_gate.require(app_id, app, infra, adir, a, save=save)   # only deploy what passed CI
        rc = single_service.main_for(app_id, a, app, infra, ds, adir, sys.modules[__name__])
        # A deploy that stands while a sign-in (mold_v0-270) or its AI (mold_v0-356) needs the operator ends as needs_human
        # (3): still a deploy.
        stood = rc == 0 or (rc == 3 and AR.NOTES["needs"] and all(n["name"] == "sign-in return addresses" or n["name"].startswith(AI_NEED) for n in AR.NOTES["needs"]))
        if stood and real: repo_auto(app_id, adir, "a deploy")
        sys.exit(AR.EXIT["needs_human"] if rc and AR.NOTES["needs"] else rc)
    if "--check-ai" in a:
        print(f"{app_id}: the AI readiness check is a mold_v0 app's (its /api/cron/ai-readiness, mold_v0-356); {app['mold_id']} has none. "
              f"Its deploy proves its model with the chat smoke test instead: python3 .claude/scripts/provision.py {app_id} --smoke")
        sys.exit(0)
    if "--operator" in (a[:a.index("--")] if "--" in a else a):
        # One of the mold's operator:* scripts against the deployed app (lib/operator_run.py, mold_v1-230): a dry run
        # with --dry-run, exit 3 for a yes without --yes; on the server as the web app's user, or here with the pulled
        # DATABASE_URL. Ahead of every other flag: the script's own arguments (after --) are never read as provision's.
        import operator_run
        sys.exit(operator_run.main_for(app_id, a, app, infra, ds, P=sys.modules[__name__]))
    if "--google-signin" in a or "--google-hub" in a:
        # Google sign-in (mold_v1-242), for every target: both read or write the factory's state and nothing else.
        sys.exit(google_signin_cli(app_id, a, app, infra, adir, dry))
    if target == "vm_remote":
        # A server over SSH that serves the app (mold_v1-075/076). Nothing below this line applies to it: no
        # Vercel project, no local docker database, and --check must not reach for either. One module owns it.
        sys.path.insert(0, os.path.join(ROOT, ".claude/scripts/lib")); import vm_remote
        if "--deploy-remote" in a and "--dry-run" not in a: deploy_gate.require(app_id, app, infra, adir, a, save=save)   # only deploy what passed CI
        rc = vm_remote.main_for(app_id, a, app, infra, ds, adir, sys.modules[__name__])
        if rc == 0 and "--deploy-remote" in a and "--dry-run" not in a: repo_auto(app_id, adir, "a deploy")
        sys.exit(AR.EXIT["needs_human"] if rc and AR.NOTES["needs"] else rc)   # a value only the operator holds: exit 3
    if target == "vm" and not deploy and app.get("status") not in VM_STATUSES:
        # The same refusal factory.py validate makes (_vm_status), at the writer: a vm app never serves
        # traffic, and this lane never writes a status that says it does, so one that says so was set
        # by hand. It sits BEFORE every writer — --set-secret, --verify-rls, --check, --verify-db — because
        # each of them would record something beside a status the record cannot support (--verify-rls used
        # to run and write rls_verified under a `stamped` vm app). --deploy keeps its own refusal below.
        sys.exit(f"{app_id}: status is {app.get('status')!r} but target is \"vm\", which never serves traffic and "
                 f"never reaches that status. Set \"status\": \"planned\" in state/application/{app_id}/"
                 f"application.json and rerun, or set \"target\": \"vercel\" to deploy it for real.")
    if "--library-cleanup" in a:
        # A dry run unless --apply; through the app role, from the app's own build copy (library.py).
        sys.exit(_library().cleanup_local(app_id, app, infra, a))
    if "--library-apply" in a:
        # Its twin: a dry run unless --apply; the same app role, the same build copy (library.py).
        sys.exit(_library().apply_local(app_id, app, infra, a))
    if dry:
        for f in ("--verify-db", "--rollback", "--set-secret", "--smoke", "--verify-rls"):
            if f in a: sys.exit(f"{app_id}: {f} has no dry run, so nothing was done. The plan of a deploy, read-only: "
                                f"python3 .claude/scripts/provision.py {app_id} --deploy --dry-run")
    if target == "vercel":
        _refuse_live_or_shared_project(app_id, infra)   # ahead of --set-secret: it writes env into the project
        if "--rename-projects" in a:
            # mold_v1-239: give the three projects a name nobody else holds on vercel.app, keeping them (a rename).
            i_ = a.index("--rename-projects")
            if i_ + 1 >= len(a) or a[i_ + 1].startswith("-"): sys.exit("--rename-projects needs the new name, e.g. --rename-projects acme-app [--dry-run]")
            return rename_projects(app_id, infra, adir, mold_dir, a[i_ + 1], dry)
        if "--fix-addresses" in a:
            if dry:
                for role, (u, why) in addresses_now(infra, mold_dir).items(): print(f"  {role}: {u or 'none: ' + why}")
                return print("dry run: nothing was changed.")
            record_addresses(app_id, infra, adir, mold_dir); return 0
        if "--rollback" in a:
            # By hand: every project back to its previous production deployment (rollback_by_hand). Under the deploy lock.
            return rollback_by_hand(app_id, app, infra, adir, mold_dir)
        if "--smoke" in a:
            # The post-deploy check on its own, against what serves now (a first deploy's check, once the operator
            # has signed in). The same function serves an app on its own server (lib/vm_remote.py main_for).
            sys.exit(smoke_now(app_id, app, infra, adir, "vercel"))   # exit 0 pass, 1 fail (its docstring); a bare return exited 0
    elif "--rollback" in a or "--smoke" in a:
        sys.exit(f"{app_id}: --rollback and --smoke are for an app that serves traffic (Vercel, or its own server); this one's target is {target!r}.")
    if "--generate-secret" in a:
        # mold_v0-227: only a mold that declares profile-generated keys (mold.json profile_secrets) has any; today mold_v0,
        # whose apps were handed to lib/single_service.py above.
        sys.exit(f"{app_id}: the {app['mold_id']} mold declares no key the factory makes (mold.json profile_secrets), so nothing was made or "
                 f"written. A value only you hold is set with: python3 .claude/scripts/provision.py {app_id} --set-secret NAME")
    if "--set-secret" in a:
        return set_secret(app_id, a[a.index("--set-secret") + 1], infra, mold_dir)
    if "--verify-rls" in a:
        # The gate on its own, against whatever is deployed right now. Nothing is built, nothing is
        # deployed, no password is rotated — `--verify-db` rotates app_rw, this does not.
        return verify_rls(app_id, app, infra, ds, adir, mold_dir, repair="--no-repair" not in a)
    # NO POSTGRES PORT IS EVER OPENED TO THE INTERNET. That refusal is code, not a comment.
    # A self_hosted database here lives on a private docker network with no host port, which a Vercel
    # function cannot reach. Making it reachable would mean `hostssl ... 0.0.0.0/0` — the team is on
    # Vercel Pro, which has no static egress IP, so there is no narrower rule — with sslmode=require
    # and no server authentication (verify-full needs `ssl:{ca}` in agent/lib/db/index.ts, a mold edit
    # HARD RULE 1 forbids), on a droplet with ufw inactive and ~1100 SSH credential attempts a day.
    if prov == "self_hosted" and target == "vercel":
        sys.exit(f'{app_id}: postgres.provider "self_hosted" is a LOCAL database on this box (private docker '
                 f'network, no host port) and a Vercel deployment cannot reach it — and this factory never opens '
                 f'a Postgres port to the internet. Set "provider": "neon" in state/application/{app_id}/'
                 f'datastores.json (Neon\'s free tier is available) and rerun. To use it locally: '
                 f'python3 .claude/scripts/provision.py {app_id} --verify-db')
    if target != "vercel" and prov != "self_hosted":
        # THE ARTIFACT MUST MATCH THE STATE. target=vm builds exactly one thing — a local postgres:17 on
        # a private docker network — and --verify-db then brings that container up and writes ITS url as
        # this app's DATABASE_URL. Neither function ever read postgres.provider, so an app whose state
        # says `neon` got a self_hosted database anyway: an .env.example headed `provider: neon` above a
        # postgres:17 compose file, a DATABASE_URL pointing at a container instead of at Neon, and an
        # rls_verified block stamped `backend: neon` from a measurement taken on the wrong database
        # (factory.py validate compares those two, which is how it would surface much later).
        sys.exit(f'{app_id}: target "vm" builds one artifact — a local Postgres on a private docker network — '
                 f'but datastores.postgres.provider is "{prov}", so there is nothing here to generate for it '
                 f'and nothing was written.\n'
                 f'  To verify this app locally: set "provider": "self_hosted" in state/application/{app_id}/datastores.json\n'
                 f'  To run it on {prov}:        set "target": "vercel" in state/application/{app_id}/infrastructure.json')
    pg = ds.get("postgres", {})
    if pg.get("scope") == "shared_with_live" and pg.get("tenancy") == "multi_org":
        # The `shared` branch of deploy_vercel skips bring_up_schema entirely — no app_rw, no coverage
        # pass, no isolation proof — and then records the app as stamped. A multi-tenant application on
        # a database this deploy neither bootstraps nor gates cannot honestly claim isolation.
        sys.exit(f'{app_id}: datastores.postgres pairs scope "shared_with_live" with tenancy "multi_org". '
                 f"That deploy borrows another application's database, so it never creates app_rw and never "
                 f"proves tenant isolation, yet multi_org means the app serves more than one workspace. Set "
                 f'"scope": "fresh" in state/application/{app_id}/datastores.json (the app gets its own '
                 f'database) or "tenancy": "single_org" if it really serves one workspace.')
    if target == "vercel":
        proj = infra["vercel"]["project"]
        others = []
        for other in sorted(os.listdir(os.path.join(ST, "application"))):
            if other in (app_id, "app_id"): continue
            f = os.path.join(ST, "application", other, "infrastructure.json")
            g = os.path.join(ST, "application", other, "application.json")
            if not (os.path.exists(f) and os.path.exists(g)): continue
            if load(g).get("status") in ("retired", "reverted", "planned"): continue
            if load(f).get("vercel", {}).get("project") == proj: others.append(other)
        if others:
            # One Vercel project is ONE env namespace and app_rw is a CLUSTER-GLOBAL role, so provisioning
            # the second app rewrites the first app's DATABASE_URL and rotates the password out from under
            # its running build. intake.py already refuses this shape for self_hosted; there is no reason
            # it is safe here. (example_internal and example_replica were both configured
            # onto example-web; internal is retired, which is why only one of them is live.)
            sys.exit(f"{app_id}: {', '.join(others)} already deploy to the Vercel project {proj}. One project is one "
                     f"environment namespace and one app_rw password, so provisioning this app would rewrite that "
                     f"app's DATABASE_URL and rotate its database password. Give this app its own project in "
                     f"state/application/{app_id}/infrastructure.json (vercel.project) and rerun.")
        # A CHECK IS READ-ONLY (mold_v1-041). Everything below up to `writer` is GETs and list calls; the
        # plan says what a writer would create, and only --deploy / --verify-db go on to create it.
        writer = deploy or "--verify-db" in a
        plan = vercel_plan(app_id, app, infra, ds, mold_dir, proj, "verify-db" if "--verify-db" in a else "deploy")
        print_plan(plan, "about to create:" if writer else "--deploy --dry-run: a deploy would do, in this order:" if dry_deploy else "a deploy will create:")
        if dry_deploy: dry_run_gates(app_id, app, infra, proj, mold_dir)
        present = plan["present"]
        # report a reconnected project before anyone deploys: a git-sourced build of the factory repo
        # overwrites this app's production deployment and its build cache.
        for p_, link in plan["git_links"].items(): sys.exit(GIT_LINK_MSG.format(project=p_, link=link))
        if deploy and app.get("surface", {}).get("branding"):
            # Build from a branded copy of the mold. branding.py refuses if any rule stopped matching, so a
            # half-branded app can never ship; the snapshot itself is never edited. AFTER the plan, which
            # names build/<app_id>/ as its first step: nothing is written before the plan is printed.
            r = subprocess.run([sys.executable, os.path.join(ROOT, ".claude/scripts/branding.py"), app_id, "prepare"], capture_output=True, text=True)
            print((r.stdout + r.stderr).strip().splitlines()[-1] if (r.stdout + r.stderr).strip() else "")
            if r.returncode: sys.exit("branding failed; not deploying")
            mold_dir = os.path.join(ROOT, "build", app_id)
        if deploy and (app.get("packs") or _wants_library(app)):
            # The application's own code (subagent packs) goes into the same build copy, after the brand. The mold
            # is a general-purpose checkpoint and is never edited or forked for an application (packs.py).
            # The same step names the starter library state asks for in the copy's profile (library.install "all";
            # library.py), so an app with no packs that asks for the library goes through it too.
            r = subprocess.run([sys.executable, os.path.join(ROOT, ".claude/scripts/packs.py"), "apply", app_id], capture_output=True, text=True)
            print((r.stdout + r.stderr).strip())
            if r.returncode: sys.exit("packs failed; not deploying")
            if app.get("packs"):
                r = subprocess.run([sys.executable, os.path.join(ROOT, ".claude/scripts/packs.py"), "verify", app_id], capture_output=True, text=True)
                print("\n".join((r.stdout + r.stderr).strip().splitlines()[-3:]))
                if r.returncode: sys.exit("a pack's subagents do not pass the mold's own checks; not deploying")
            mold_dir = os.path.join(ROOT, "build", app_id)
        if writer:
            # Refuse BEFORE creating, for BOTH writers: a database and a Blob store bought for an app the
            # operator has not finished configuring is exactly the "check created things" shape, one flag
            # over — and --verify-db used to skip this gate, so it could buy resources --deploy would have
            # refused to (found by the round-4 critic).
            missing_user = [x for x in infra.get("secrets_user", secrets) if x not in present]
            if missing_user:
                verb = "--deploy" if deploy else "--verify-db"
                ask_nicely_for(app_id, missing_user)
                stop_for_human(f"refusing {verb}: {len(missing_user)} secret(s) above are not set, so NOTHING was created. "
                               f"Set them, then rerun: python3 .claude/scripts/provision.py {app_id} {verb}")
            if deploy:
                # ONLY DEPLOY WHAT PASSED: the mold commit this build is made from must be green on the mold source's
                # CI (lib/deploy_gate.py), or the operator said why not with --allow-unverified-mold "<reason>".
                deploy_gate.require(app_id, app, infra, adir, a, save=save)
                # What serves each project now: what a failed health gate or smoke test rolls back to. A redeploy also
                # needs the operator's sign-in on hand BEFORE it starts, for the smoke test after it.
                RELEASE["before"] = release_before(proj, mold_dir)
                infra["vercel"]["release"] = {"at": NOW, "before": {r: (v or {}).get("id") for r, v in RELEASE["before"]["projects"].items()}}
                smoke_preflight(app_id, app, infra, RELEASE["before"])
                # A deploy on a saturated VM is an OOM waiting to happen (mold_v1-109). Wait for room first,
                # bounded; if it never comes, stop HERE, before anything is created or the status moves.
                ok, now = wait_for_headroom("the deploy")
                if not ok:
                    sys.exit(f"refusing --deploy: the VM stayed busy for {_fmt_s(HEADROOM_WAIT_S)} ({now}). Busiest: "
                             f"{_busiest()}. NOTHING was created and {app_id}'s status is unchanged; the running "
                             f"app is untouched. Rerun when that work has finished: python3 .claude/scripts/provision.py {app_id} --deploy")
                print(f"  VM headroom ok: {now}")
            proj = ensure_projects(proj, mold_dir, infra, app_id)   # before ANY env or resource is written to them
            present = provision_datastores(app_id, ds, mold_dir, present, infra, proj)
            save(os.path.join(adir, "infrastructure.json"), infra)
        if "--verify-db" in a:
            # the database half of --deploy, on its own: no build, no deployment, no service touched
            _, ev = bring_up_schema(app_id, mold_dir, ds, proj, [proj, f"{proj}-api", f"{proj}-workflow"])
            ev["running_app"], ev["running_app_detail"] = _health_rls(infra)   # what the CURRENT build says, read now
            record_rls(adir, ds, ev)
            print(f"{app_id}: database ready and verified on {prov}")
            return print("  the RUNNING app still uses the DATABASE_URL of its last build; Vercel env changes take "
                         "effect on the NEXT one. Re-run with --deploy to put this credential in front of traffic.")
    else:
        # THE VM LANE TERMINATES HERE. This exit used to sit at the very END of main(), two lines behind
        # `refusing to deploy with missing secrets` — so it was unreachable dead code: the names a vm app
        # is missing (BLOB_READ_WRITE_TOKEN, CRON_SECRET, OPS_SECRETS_KEY, AUTH_JWT_PRIVATE_KEY,
        # AUTH_JWT_PUBLIC_KEY and the provider's own) are minted by provision_datastores, which runs
        # ONLY on the vercel branch. --check ended by saying "run --deploy", --deploy answered "refusing
        # to deploy with missing secrets", and no command in this factory could ever produce them: a
        # closed loop with no terminating step, for the one operator who cannot read their way out of it.
        if deploy: sys.exit(VM_NOT_A_DEPLOY_TARGET.format(app_id=app_id))
        # EVERY vm run regenerates the artifact, --verify-db included. --verify-db used to return before
        # this line, so the compose file and README could be missing while state still named them, and —
        # worse — the run that creates .pg-admin and pg/server.key was the one run that never wrote the
        # .gitignore protecting them. (localpg.appdir now writes it first, and the root .gitignore
        # carries the same rules; this ordering means the artifact simply cannot lag the database.)
        d = generate_local_artifact(app_id, mold_dir, secrets, ds, infra)
        if "--verify-db" in a: return verify_db(app_id, mold_dir, ds, adir, infra)
        print(f"local artifact regenerated: {os.path.relpath(d, ROOT)}/ ({', '.join(GENERATED_FILES)})")
        return vm_report(app_id, d, infra, ds)
    user_s = infra.get("secrets_user", secrets); derived_s = infra.get("secrets_derived", [])
    missing_user = [x for x in user_s if x not in present]
    # No copy-from-live path: Vercel marks these `sensitive` (write-only), so a pull of the source
    # project returns [SENSITIVE] and copying it would write that literal string as the credential.
    missing_derived = [x for x in derived_s if x not in present and x not in DEPLOY_TIME]
    print(f"secrets present: {len([x for x in secrets if x in present])}/{len(secrets)}")
    g = infra.get("google")
    if g: print(f"Google project for 'Continue with Google': number {g['project_number']} (this app's own; each app may use a different one)")
    if missing_user:
        ask_nicely_for(app_id, missing_user)
    if missing_derived:
        # Not the plan above (that is `a deploy will create:`, every step in order); this is the shorter list of
        # derived secret NAMES the deploy mints, kept apart so the two lines cannot be read as one.
        print(("secrets a deploy will mint (not yours to set): " if not deploy else "the provisioner did not produce: ") + ", ".join(missing_derived))
    pending_deploy = [x for x in DEPLOY_TIME if x not in present]
    if pending_deploy: print(f"set during --deploy: {', '.join(pending_deploy)}")
    ev = ds.get("postgres", {}).get("rls_verified")
    if rls_mode(ds) != "off" and (not ev or str(ev.get("source", "")).startswith("not verified")):
        # `--check` regenerates the artifact and counts secrets and never once looked at the database.
        # An app can therefore sit here for weeks claiming fail_closed with nothing having measured it.
        print(f'datastores.postgres.rls says "{rls_mode(ds)}" but nothing has measured it yet.')
        print(f"  python3 .claude/scripts/provision.py {app_id} --verify-rls")
    elif ev: print(f"tenant isolation last proven {ev['at']} on {ev['backend']} ({ev.get('protected')}/{ev.get('org_scoped_tables')} org-scoped tables protected)")
    if not deploy:
        # Exit 1 only for something the OPERATOR must do; derived names are the deploy's job and were
        # listed above as what it will create.
        print(("dry run, read-only: nothing was created, written or deployed. " if dry_deploy else "check only, read-only: nothing was created. ")
              + (f"Set the secret(s) above, then run:" if missing_user else "Ready:")
              + f" python3 .claude/scripts/provision.py {app_id} --deploy")
        AR.detail("secrets_present", len([x for x in secrets if x in present])); AR.detail("secrets_total", len(secrets))
        AR.detail("missing", missing_user); AR.detail("will_create", plan["create"])
        if missing_user:
            AR.note(summary=f"{app_id} cannot deploy yet: {len(missing_user)} key(s) only the operator holds are not set ({', '.join(missing_user)}).")
        else:
            AR.note(summary=f"{app_id} is ready to deploy; nothing was created.",
                    next=f"Ask the operator for a yes, then: python3 .claude/scripts/provision.py {app_id} --deploy --background --json")
        # Exit 3 = a person is needed (only the operator can set a secret); 0 = ready.
        sys.exit(3 if missing_user else 0)
    if missing_user: stop_for_human("refusing to deploy with missing secrets")
    if missing_derived: sys.exit("refusing to deploy with missing secrets")
    for sig in (signal.SIGTERM, signal.SIGHUP): signal.signal(sig, _on_signal)
    app["status"] = "stamping"; save(os.path.join(adir, "application.json"), app)
    try:
        running = deploy_vercel(app_id, app, infra, ds, mold_dir, adir)
        # The health gate, then the smoke test; either failing rolls all three projects back (verify_release).
        smoked = verify_release(app_id, app, infra, ds, adir, mold_dir, RELEASE["before"] or {"projects": {}})
    except BaseException as e:
        # "deployed" and "isolated" are the same state or the app is not deployed. Every exit inside
        # deploy_vercel — the coverage pass, the isolation proof, a failed build — lands here, so the
        # app can never be left recorded as shipped after a gate said no.
        #
        # BaseException, not SystemExit: an unexpected fault (a KeyError in a record helper, a Ctrl-C,
        # an OOM) is not a SystemExit, so it used to fly straight past this handler and leave the app
        # parked in `stamping` — a status factory.py validate's DEPLOYED tuple does not audit, i.e. a
        # half-deployed app that no gate ever looks at again. An unknown failure is the LEAST safe
        # moment to skip the revert. The exception is re-raised untouched, so the traceback (and the
        # exit code) still reach the operator.
        for sig in (signal.SIGTERM, signal.SIGHUP): signal.signal(sig, signal.SIG_IGN)   # the record below must land
        if (isinstance(e, SystemExit) and SHIPPED and not RELEASE["rollback"] and RELEASE["before"]
                and "stopped by SIG" not in str(e.code)):
            # A deploy that stopped after replacing some services (a later build failed) leaves a mix of new and old
            # code in front of traffic: put the ones it replaced back on what served before (see RELEASES above).
            try: rollback_vercel(app_id, infra, RELEASE["before"], mold_dir, f"the deploy stopped part-way: {str(e.code)[:200]}",
                                 roles=[n for n, _ in SHIPPED])
            except Exception as rb_e: print(f"  the rollback itself failed: {type(rb_e).__name__}: {str(rb_e)[:200]}")
        save(os.path.join(adir, "infrastructure.json"), infra)
        note = shipped_note()
        if isinstance(e, SystemExit): _revert(adir, app, str(e) if e.code else "deploy stopped", note)
        elif isinstance(e, KeyboardInterrupt): _revert(adir, app, "the deploy was interrupted before it finished", note)
        else: _revert(adir, app, f"the deploy stopped on an unexpected {type(e).__name__}: {str(e)[:200]}. "
                                 f"Nothing about this app is proven; re-run: python3 .claude/scripts/provision.py {app_id} --deploy", note)
        raise
    # An INSTANT, not a day (infrastructure.schema.json: deployed_at), and the SAME instant as the
    # rls_verified.at this run wrote: NOW is taken once per process, so the proof, the running_app reading
    # and the deploy are one record of one run. factory.py orders rls_verified.at against this exactly —
    # a clock read here, minutes after the proof, would make every successful deploy read as stale, and a
    # bare date is a schema error there.
    infra["deployed_at"] = NOW
    save(os.path.join(adir, "infrastructure.json"), infra)
    verdict, detail = running
    if rls_mode(ds) != "off" and verdict != "enforced":
        # The stored DATABASE_URL passing the gate is not the same fact as the RUNNING app using it:
        # a Vercel env change only takes effect on the next build, and this is the only reading that
        # covers the process actually serving traffic. `unmeasured` lands here too — an app whose health
        # endpoint cannot be read has not been shown to be anything, and "not shown" is not "fine".
        if verdict == "not_enforced":
            _revert(adir, app, f"the deployed app reports row-level security is not enforced: {detail}")
            sys.exit(f"{app_id}: the app deployed, but its own health endpoint says row-level security is NOT enforced "
                     f'("{detail}") while datastores.postgres.rls claims "{rls_mode(ds)}". The build in front of traffic '
                     f"is still using an older DATABASE_URL.\n  Run: python3 .claude/scripts/provision.py {app_id} --deploy")
        _revert(adir, app, f"nothing could be read from the deployed app, so the process serving traffic is "
                           f"unproven: {detail}")
        sys.exit(f"{app_id}: the deploy finished, but its own health endpoint could not be read "
                 f'("{detail}"), so nothing shows which database role the running app uses while '
                 f'datastores.postgres.rls claims "{rls_mode(ds)}".\n'
                 f"  Open {infra.get('vercel', {}).get('production_url', 'the app URL')}{HEALTH_PATH} in a browser. If it asks "
                 f"for a login, turn off Vercel Deployment Protection for this project, then run: "
                 f"python3 .claude/scripts/provision.py {app_id} --deploy")
    # A deploy that reached three healthy endpoints supersedes the revert a failed one recorded; leaving
    # that block beside status "stamped" is the self-contradictory state a critic caught once already.
    app.pop("revert", None)
    # What is now in front of traffic: mint.py compares this with the mold's snapshot to know a redeploy is due.
    shipped = next(((m.get("source") or {}).get("commit") for m in load(os.path.join(ROOT, "state", "factory.json")).get("molds", []) if m.get("mold_id") == app.get("mold_id")), None)
    if shipped: app["mold_commit"] = shipped
    app["status"] = "stamped"; save(os.path.join(adir, "application.json"), app)
    print(f"deployed: {infra.get('vercel',infra.get('vm',{})).get('production_url')}")
    AR.detail("production_url", infra.get('vercel', {}).get('production_url')); AR.detail("deployed_at", NOW)
    # Google sign-in on what now serves (mold_v1-242): directly, through the hub, or NOT WORKING with the steps. A
    # first NOT WORKING is a warning in the summary; a REGRESSION (it worked at the last check) fails the deploy's
    # result below. Nothing is rolled back for it: the cause is on Google's page or in a hub's settings as often as
    # in this build, and the app deployed and answered. A fault in the check itself never fails a deploy.
    try: g, g_regressed = google_signin_now(app_id, app, infra, adir)
    except Exception as e:
        g, g_regressed = {"result": "unknown", "detail": f"the check itself stopped on {type(e).__name__}: {str(e)[:160]}", "next": []}, False
        print(google_signin.line(g))
    gwords, ghow = google_signin_tail(app_id, g, g_regressed)
    if smoked.get("result") == "needs_sign_in":
        # Deployed and healthy, but the chat check could not run: no sign-in was on hand (a first deploy has had no app
        # to sign in to). Said, not skipped: exit 3 with the one thing to do, then `--smoke` settles it.
        AR.need("code", "one-time sign-in code", smoke_how(app_id))
        repo_auto(app_id, adir, "a deploy")
        stop_for_human(f"{app_id} is deployed and healthy at {infra.get('vercel', {}).get('production_url')}, but the "
                       f"post-deploy chat check needs a sign-in: {smoked.get('detail')}.\n  {smoke_how(app_id)}\n"
                       f"  Then: python3 .claude/scripts/provision.py {app_id} --smoke\n  {gwords}{ghow}")
    AR.detail("smoke", infra.get("vercel", {}).get("smoke"))
    AR.note(summary=f"{app_id} deployed: {infra.get('vercel', {}).get('production_url')}, tenant isolation proven on the app serving traffic. {gwords}",
            next=f"Run the five testing lanes: python3 .claude/scripts/lanes.py {app_id} --background --json" + ghow)
    repo_auto(app_id, adir, "a deploy")
    if g_regressed:
        sys.exit(f"{app_id} deployed and is healthy, but Google sign-in REGRESSED: it worked when it was last checked and does not now. "
                 f"{g.get('detail')}. Nothing was rolled back.\n  " + "\n  ".join(g.get("next") or [f"See: python3 .claude/scripts/provision.py {app_id} --google-signin"]))
# ---- the agent interface: --json, --background, status, the deploy lock (lib/agent_result.py, lib/runs.py) ----------
DEPLOY_FLAGS = ("--deploy", "--deploy-remote", "--rollback", "--rollback-remote")   # each under the app's deploy lock
def _action(a):
    a = a[:a.index("--")] if "--" in a else a
    for f, act in (("--operator", "operator"), ("--set-secret", "set-secret"), ("--generate-secret", "generate-secret"), ("--deploy-remote", "deploy"), ("--deploy", "deploy"), ("--rollback-remote", "rollback"), ("--rollback", "rollback"),
                   ("--verify-db", "verify-db"), ("--verify-rls", "verify-rls"), ("--smoke", "smoke"),
                   ("--google-hub", "google-hub"), ("--google-signin", "google-signin"), ("--sign-in-check", "sign-in-check"), ("--check-ai", "check-ai"), ("--rehearse-migrations", "rehearse-migrations")):
        if f in a: return act + ("-dry-run" if "--dry-run" in a else "")
    return "status" if a[1:2] == ["status"] else "check"

def _call(fn, argv):
    """fn(argv) -> its exit code, with sys.exit("message") printed to stderr as Python would."""
    try:
        rc = fn(argv); return rc if isinstance(rc, int) else 0
    except SystemExit as e:
        if e.code is None or isinstance(e.code, int): return e.code or 0
        print(e.code, file=sys.stderr); return 1

def _say(res):
    """A result for a person at a terminal (no --json)."""
    print(res["summary"])
    if res["next"]: print(f"next: {res['next']}")
    if res.get("log"): print(f"log: {res['log']}")

def main(a):
    if a and a[0] in ("--self-test", "--self-test-remote"): return _main(a)
    # Everything after the first `--` belongs to an operator script (--operator, mold_v1-230): never read as ours,
    # --json included.
    tail = a[a.index("--"):] if "--" in a else []
    as_json, a = AR.wants_json(a[:len(a) - len(tail)])
    a = a + tail
    if not a or a[0].startswith("-"): return _main(a)
    app_id = a[0]
    services.script_start("provision.py", a, action=_action(a))
    flag = "--deploy-remote" if "--deploy-remote" in a else "--rollback" if "--rollback" in a else "--deploy"
    start = f"python3 .claude/scripts/provision.py {app_id} {flag} --background --json"
    if a[1:2] == ["status"]:
        res = runs.status(ROOT, "provision.py", app_id, "deploy", start)
        if as_json: sys.exit(AR.emit(res))
        _say(res); sys.exit(AR.exit_code(res))
    head = a[:len(a) - len(tail)]
    deploying = any(f in head for f in DEPLOY_FLAGS) and "--dry-run" not in head and "--operator" not in head
    if "--background" in a:
        if not deploying:
            sys.exit(f"--background goes with --deploy or --deploy-remote (the long step); everything else here answers at once. "
                     f"Example: python3 .claude/scripts/provision.py {app_id} --deploy --background --json")
        res, code = runs.start_background(ROOT, "provision.py", app_id, "deploy", [x for x in a if x != "--background"], start)
        if as_json: sys.exit(AR.emit(res, locked=code == AR.LOCKED))
        _say(res); sys.exit(code)
    if not deploying:
        if as_json: sys.exit(AR.run_json(_main, a, root=ROOT, app=app_id, step=_action(a)))
        return _main(a)
    # A deploy: under the app's deploy lock, with a run record, foreground or as a background child.
    log = AR.new_log(ROOT, app_id, "deploy") if as_json else ""
    if as_json: os.environ["FACTORY_RUN_LOG"] = log
    held = runs.Held(ROOT, app_id, "deploy", "provision.py", a, log=log).__enter__()
    if held.locked:
        res = runs.locked_result("provision.py", app_id, "deploy", held.lock.held_by)
        if as_json: sys.exit(AR.emit(res, locked=True))
        print(res["summary"] + f"\n  Check on it: {res['next']}", file=sys.stderr); sys.exit(AR.LOCKED)
    try:
        code = AR.run_json(_main, a, root=ROOT, app=app_id, step="deploy") if as_json else _call(_main, a)
        if not as_json: runs.finish_record(held.record, code)
    finally:
        held.__exit__(None, None, None)
    sys.exit(code)

if __name__ == "__main__": main(sys.argv[1:])
