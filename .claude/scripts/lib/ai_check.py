#!/usr/bin/env python3
"""ai_check: the AI readiness check, after every deploy and before a launch (mold_v0-356).

An app can deploy healthy and still answer every question with "AI summary unavailable": its model key answers 429
(rate-limited or out of credit), a Cloudflare Workers AI key has no Account ID beside it, the runs' sandbox provider
(Freestyle) has no key. Nothing said so until a person complained. This asks the app itself, with the factory's own
credential, and says in plain words which AI feature works and which does not, and why.

THE APP'S SIDE (molds/mold_v0/codebase/src/ai-readiness.ts): GET /api/cron/ai-readiness, opened only by the cron secret
(Vercel) or the worker token (from inside a server's container). Per model provider (Anthropic, Cloudflare Workers AI,
OpenAI, Vertex AI): key present, what it needs beside the key (Cloudflare's Account ID, Vertex's project and region),
and one tiny live call made as the app makes it (a few tokens, metered as usage); the runs' sandbox provider resolved
and asked how much room it has (nothing created); then each AI feature on (Ask AI, the workspace agent, the packs'
cloud runs, the acceptance judge): works, or not and why. Never a key in it. Kept 5 minutes; a refresh at most once a
minute.

WHERE THE FACTORY CALLS IT (mold.json "ai_readiness"; applies while the codebase's src/http.ts serves the path):
  vercel          from this machine, with the api project's CRON_SECRET (pulled, held in memory, never printed)
  compose_remote  inside the app's running container, over SSH, with the worker token the container already holds

  provision.py <app> --check-ai [--json]   read-only, safe without asking. Exit 0 every AI feature on has a provider
                                           that answers; 3 something only the operator can fix (a key or Account ID
                                           in Admin › Key vault, credit at the provider): `needs` says it click by
                                           click, never asking for a value in chat; 1 the check could not run or a
                                           provider failed in a way the operator cannot fix (a timeout, a 5xx)
  provision.py <app> --deploy / --deploy-remote   run it at the end of every deploy that stands; a failure is said
                                           prominently and recorded, and ends the deploy as needs_human (3) when the
                                           operator can fix it. It never rolls the deploy back
  mint.py <app>                            the "ai" station: done only when the last check, after the last deploy,
                                           passed; mint is not "finished" while it fails
  factory.py close                         a product does not reach `released` while an app of it fails the check

The result is recorded in infrastructure.json ai_readiness (outcomes and plain words only).

  python3 .claude/scripts/lib/ai_check.py --self-test     offline checks (mocked answers)
"""
import datetime, json, os, re, shlex, sys

SAID = "AI READINESS:"
NEED = "AI readiness"     # the name of every `needs` entry this check adds (provision.py reads it: the deploy stood)
# What only the operator can fix: a key, an Account ID or a setting in Admin › Key vault, credit at the provider.
OPERATOR = ("missing_account_id", "off", "missing_key", "bad_key", "missing_setting", "no_credit", "rate_limited")
ORDER = {o: i for i, o in enumerate(OPERATOR)}   # the quickest fix first: one we ask for before the others


def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def spec(cb, man):
    """mold.json "ai_readiness" when the codebase's src/http.ts really serves its path, else None (an older build)."""
    sp = (man or {}).get("ai_readiness")
    if not isinstance(sp, dict) or not sp.get("path"): return None
    try: served = sp["path"] in open(os.path.join(cb, "src", "http.ts")).read()
    except OSError: return None
    return dict(sp, said_text=sp.get("said") or SAID) if served else None


# ---- reading it -----------------------------------------------------------------------------------------------------------

def server_cmd(S, F, sp):
    """On the server: the app's own endpoint, called from inside its running container with the worker token the container
    holds (never on a command line, never sent here). Prints one `<said> HTTP <status> <body>` line."""
    port = re.sub(r"\D", "", str(F.get("port") or "")) or "3333"
    js = ("const t=process.env.APP_WORKER_TOKEN||process.env.CRON_SECRET;if(!t){console.log(%s+' HTTP 0 {\"error\":\"no worker token in the container\"}');process.exit(1)}"
          "fetch('http://127.0.0.1:'+(process.env.PORT||%s)+%s,{headers:{authorization:'Bearer '+t},signal:AbortSignal.timeout(90000)})"
          ".then(async r=>{console.log(%s+' HTTP '+r.status+' '+(await r.text()).replace(/\\s+/g,' ').slice(0,40000));process.exit(0)})"
          ".catch(e=>{console.log(%s+' HTTP 0 '+JSON.stringify({error:String(e&&e.message||e)}));process.exit(1)})"
          ) % (json.dumps(sp["said_text"]), port, json.dumps(sp["path"] + "?refresh=1"), json.dumps(sp["said_text"]), json.dumps(sp["said_text"]))
    return (f"{S['sudo']}docker compose -p {shlex.quote(S['project'])} -f {S['current']}/{S['compose_file']} --env-file {shlex.quote(S['env_file'])} "
            f"exec -T {shlex.quote(F['service'])} node -e {shlex.quote(js)}")


def parse_server(out, sp):
    """(status, body) from the server step's output line; (0, '') when it printed none."""
    m = re.search(re.escape((sp or {}).get("said_text") or SAID) + r" HTTP (\d+) (.*)", out or "")
    return (int(m.group(1)), m.group(2).strip()) if m else (0, "")


def from_vercel(P, cb, api, api_url, sp, http=None):
    """Vercel: GET <api>/<path>?refresh=1 with the api project's CRON_SECRET (pulled, held in memory, never printed).
    -> (status, body, why). Never raises."""
    try:
        name = sp.get("vercel_secret") or "CRON_SECRET"
        sec = P.pull_env(cb, api, required=False).get(name)
        if not sec or sec == "[SENSITIVE]": return 0, "", f"{name} could not be read back from {api}"
        if http is None:
            import sign_in_check as SIC
            http = SIC.real_http
        a = http(api_url.rstrip("/") + sp["path"] + "?refresh=1", headers={"authorization": f"Bearer {sec}", "accept": "application/json"}, timeout=90)
        return a.get("status") or 0, a.get("body") or "", "" if a.get("status") else "the app did not answer"
    except Exception as e:
        return 0, "", f"the check could not run ({type(e).__name__})"


# ---- judging it -----------------------------------------------------------------------------------------------------------

def judge(status, body, why=""):
    """The result from the app's answer: ready, not_ready, not_built (an older build), error. Keeps only outcomes and words."""
    base = {"at": now(), "http": status, "features": [], "providers": [], "sandbox": None, "fixes": [], "errors": []}
    try: j = json.loads(body or "")
    except (ValueError, TypeError): j = None
    if status == 404:
        return dict(base, result="not_built", ok=False, said="the app's build has no AI readiness check yet (it is older than mold_v0-356); the next deploy brings it")
    if status != 200 or not isinstance(j, dict) or not isinstance(j.get("features"), list):
        w = why or (f"the app answered HTTP {status}" if status else "the app did not answer")
        if status == 401: w = "the app refused the factory's credential (401): the api project's CRON_SECRET (or the server's worker token) is not the one the app reads"
        return dict(base, result="error", ok=False, said=f"the AI readiness check could not run: {w}")
    keep = lambda d, ks: {k: d.get(k) for k in ks if k in d}
    feats = [keep(f, ("id", "label", "on", "ok", "via", "said", "models", "sandbox")) for f in j["features"] if isinstance(f, dict)]
    provs = [keep(p, ("slug", "name", "key", "route", "extras", "probe", "outcome", "status", "ms", "model", "said")) for p in j.get("providers") or [] if isinstance(p, dict)]
    sb = j.get("sandbox") if isinstance(j.get("sandbox"), dict) else None
    sb = keep(sb, ("mode", "provider", "name", "key", "outcome", "status", "ms", "room", "said")) if sb else None
    by = {p.get("slug"): p for p in provs}
    fixes, errors = {}, []
    for f in feats:
        if not f.get("on") or f.get("ok"): continue
        rule = ((f.get("models") or {}).get("rule")) or "all"
        causes = [by[s] for s in ((f.get("models") or {}).get("providers") or []) if s in by and by[s].get("outcome") != "ok"]
        if f.get("sandbox") and (not sb or sb.get("outcome") != "ok"):
            causes.append({"slug": (sb or {}).get("provider") or (sb or {}).get("mode") or "sandbox", "name": (sb or {}).get("name") or "the runs' sandbox provider",
                           "outcome": (sb or {}).get("outcome") or "error", "status": (sb or {}).get("status"), "said": (sb or {}).get("said") or "no sandbox provider could be checked", "sandbox": True})
        for c in causes:
            if c.get("outcome") in OPERATOR:
                k = (c.get("slug"), c.get("outcome"))
                fx = fixes.setdefault(k, {"slug": c.get("slug"), "name": c.get("name"), "outcome": c.get("outcome"), "status": c.get("status"),
                                          "said": c.get("said"), "sandbox": bool(c.get("sandbox")), "for": [], "any": False})
                fx["for"].append(f.get("label")); fx["any"] = fx["any"] or (rule == "any" and len(causes) > 1)
            else:
                errors.append(f"{f.get('label')}: {c.get('said')}")
    fixes = sorted(fixes.values(), key=lambda x: ORDER.get(x["outcome"], 99))
    ok = bool(j.get("ok")) and all(f.get("ok") for f in feats if f.get("on"))
    on = [f for f in feats if f.get("on")]
    said = (f"every AI feature on works ({', '.join(f.get('label', '?') for f in on)})" if ok else
            "NOT READY: " + "; ".join(f.get("said", "") for f in on if not f.get("ok")))
    return dict(base, result="ready" if ok else "not_ready", ok=ok, features=feats, providers=provs, sandbox=sb, fixes=fixes,
                errors=sorted(set(errors)), said=said, checked_at=j.get("checked_at"), cached=bool(j.get("cached")))


def exit_code(res):
    """0 ready; 3 something only the operator can fix; 1 anything else (the check could not run, a timeout, a 5xx)."""
    if res.get("ok"): return 0
    return 3 if res.get("fixes") else 1


# ---- saying it ------------------------------------------------------------------------------------------------------------

MARK = {"ok": "ok     ", "not_called": "-      "}


def lines(res, indent="  "):
    """What the check prints: the verdict, each AI feature, then each provider and the sandbox."""
    out = [f"{indent}AI readiness: {'READY' if res.get('ok') else 'NOT READY' if res.get('result') == 'not_ready' else res.get('result', '?').upper().replace('_', ' ')}"
           + (f" (checked {str(res.get('checked_at') or res.get('at'))[:16].replace('T', ' ')} UTC)" if res.get("features") else "")]
    if not res.get("features"):
        out.append(f"{indent}  {res.get('said')}"); return out
    for f in res["features"]:
        if f.get("on"): out.append(f"{indent}  {'works  ' if f.get('ok') else 'FAILS  '}  {f.get('said')}")
    off = [f.get("label") for f in res["features"] if not f.get("on")]
    if off: out.append(f"{indent}  off      {', '.join(off)} (not on in this app)")
    out.append(f"{indent}  providers:")
    for p in res.get("providers") or []:
        ex = ", ".join(f"{x.get('name')} {'set' if x.get('set') else 'MISSING'}" for x in p.get("extras") or [])
        out.append(f"{indent}    {MARK.get(p.get('outcome'), 'PROBLEM')}  {p.get('said')}" + (f"  [{ex}]" if ex else "")
                   + (f"  (model {p['model']})" if p.get("model") and p.get("outcome") == "ok" else ""))
    sb = res.get("sandbox")
    if sb: out.append(f"{indent}  sandbox:\n{indent}    {MARK.get(sb.get('outcome'), 'PROBLEM')}  {sb.get('said')} (mode {sb.get('mode')})")
    return out


CONSOLE_KEYS = "/admin/keys"
SOURCE = {
    "anthropic": ["Open https://console.anthropic.com/settings/keys and sign in to the Anthropic account the app should use.",
                  "Click \"Create Key\", give it a name (for example the app's name), and click \"Add\".",
                  "Click the copy button next to the new key. It is shown only once."],
    "cloudflare": ["Open https://dash.cloudflare.com and sign in.",
                   "Click your profile icon (top right), then \"My Profile\", then \"API Tokens\".",
                   "Click \"Create Token\", choose the \"Workers AI\" template, then \"Continue to summary\" and \"Create Token\".",
                   "Click the copy button next to the token. It is shown only once."],
    "openai": ["Open https://platform.openai.com/api-keys and sign in.",
               "Click \"Create new secret key\", name it, and click \"Create secret key\".",
               "Click \"Copy\". It is shown only once."],
    "vertex": ["Open https://console.cloud.google.com/iam-admin/serviceaccounts and pick the project the app should use.",
               "Click the service account that may call Vertex AI, then the \"Keys\" tab.",
               "Click \"Add key\", then \"Create new key\", choose \"JSON\" and click \"Create\": a file downloads."],
    "freestyle": ["Open https://freestyle.sh, sign in, and open your dashboard.",
                  "Open its API keys page and create a new key.",
                  "Copy the key. It is shown only once."],
    "boat": ["Open https://boat.dev, sign in, and open your dashboard.",
             "Open its API keys page and create a new key.",
             "Copy the key. It is shown only once."],
}
BILLING = {
    "anthropic": ["Open https://console.anthropic.com/settings/billing and sign in to the account whose key the app uses.",
                  "Look at \"Credit balance\". If it is low or zero, click \"Buy credits\" (or turn on auto-reload).",
                  "Then open https://console.anthropic.com/settings/limits and check the rate limits there."],
    "cloudflare": ["Open https://dash.cloudflare.com and sign in.",
                   "In the left menu click \"AI\", then \"Workers AI\", and look at the usage for today.",
                   "If the free daily allowance is used up, open \"Billing\" and add a payment method (Workers Paid)."],
    "openai": ["Open https://platform.openai.com/settings/organization/billing and sign in.",
               "Look at the credit balance. If it is low, click \"Add to credit balance\".",
               "Then open https://platform.openai.com/settings/organization/limits and check the limits there."],
    "vertex": ["Open https://console.cloud.google.com/billing and check that the project has an active billing account.",
               "Then open https://console.cloud.google.com/iam-admin/quotas and look for Vertex AI quotas at their limit."],
}
SAFE_KEY = ("Why this is safe: the key goes from your browser straight into the app's encrypted Key vault. It never passes "
            "through this chat or the factory machine, and afterwards the page shows only its last few characters. "
            "Please do not paste the key here in the chat.")


def _steps(app_id, fx, console):
    """(headline, steps, safe-line) for one fix, click by click (AGENTS.md "Asking the operator")."""
    name, slug, o = fx.get("name") or fx.get("slug"), fx.get("slug"), fx.get("outcome")
    keys = f"{console.rstrip('/')}{CONSOLE_KEYS}" if console else f"the app's console address followed by {CONSOLE_KEYS}"
    feats = " and ".join(x for x in fx.get("for") or [] if x)
    open_vault = [f"Open {keys} and sign in as a platform owner.", f"Find the row \"{name}\" and click it, or open its ⋯ menu on the right."]
    if o == "missing_account_id":
        return (f"{feats} cannot use {name}: its key is in the Key vault, but the Cloudflare Account ID next to it is not.",
                ["Open https://dash.cloudflare.com and sign in.", "Click \"Account home\". The \"Account ID\" is in the right-hand column, with a copy button: click it.",
                 *open_vault, "Click \"Add Account ID…\", paste it into \"Account ID\", and click \"Save\"."],
                "The Account ID is not a secret (it is part of every Workers AI address), so it is fine to see it on screen. It takes about two minutes.")
    if o in ("missing_key", "bad_key"):
        head = (f"{feats} cannot use {name}: there is no {name} key in the app's Key vault." if o == "missing_key" else
                f"{feats} cannot use {name}: {name} refused the key in the app's Key vault ({fx.get('status') or 401}), so it is wrong, revoked or expired.")
        src = SOURCE.get(slug) or [f"Open {name}'s dashboard, sign in, and create a new API key.", "Copy it. It is shown only once."]
        tail = (["Click \"Add a key…\". Choose the JSON file you downloaded" + (" and leave \"Label\" as it is, so it replaces the old key." if o == "bad_key" else ".")]
                if slug == "vertex" else
                ["Click \"Add a key…\". Paste the key into the key field" + (" and leave \"Label\" as it is, so it replaces the old key." if o == "bad_key" else ".")])
        extra = ["Cloudflare also needs its Account ID in the same form: on https://dash.cloudflare.com click \"Account home\" and copy \"Account ID\", then paste it into \"Account ID\"."] if slug == "cloudflare" else []
        return head, [*src, *open_vault, *tail, *extra, "Click \"Save key\"."], SAFE_KEY + " It takes about five minutes."
    if o in ("no_credit", "rate_limited"):
        head = (f"{feats} cannot use {name}: {fx.get('said') or name + ' refused for credit or limits'}." +
                (" This usually means the account is out of credit or at its limit; sometimes it is only a short burst." if o == "rate_limited" else ""))
        steps = BILLING.get(slug) or [f"Open {name}'s dashboard and sign in.", "Open its billing page and check the credit balance and limits."]
        return head, steps, ("Adding credit spends money, so only you decide it. Nothing secret is typed. If the balance and limits look fine, "
                             "just tell me: a short burst clears by itself and I run the check again in a few minutes.")
    if o == "off":
        return (f"{feats} cannot use {name}: {name} is turned off in the app's Key vault.",
                [*open_vault, f"Turn {name} back on (its on/off switch, or \"Enable\" in its ⋯ menu)."], "Nothing secret is typed. It takes about a minute.")
    # missing_setting (Vertex AI's project or region)
    return (f"{feats} cannot use {name}: {fx.get('said') or 'a setting it needs is missing'}.",
            [f"Open {console.rstrip('/') if console else 'the app console'}/admin and sign in as a platform owner.",
             "Open \"Agent configuration\" and check \"Vertex AI region\" is filled in (for example us-east5).",
             "If the region is there, the Vertex AI key has no project in it: create a new JSON key for a service account in the right Google Cloud project and add it as above."],
            "Nothing secret is shown. It takes about three minutes.")


def ask(app_id, res, console=""):
    """The plain request for the operator: the first fix, click by click; the rest counted, to be done one at a time."""
    fx = res.get("fixes") or []
    if not fx: return ""
    head, steps, safe = _steps(app_id, fx[0], console)
    any_note = (f"Fixing this one alone is enough for {' and '.join(fx[0]['for'])}." if fx[0].get("any") else "")
    rest = len(fx) - 1
    return "\n".join([head + (" " + any_note if any_note else ""), "Here is how, one click at a time:",
                      *[f"  {i}. {s}" for i, s in enumerate(steps, 1)], safe,
                      f"Then tell me it is done, and I run the check again (it only reads): python3 .claude/scripts/provision.py {app_id} --check-ai",
                      *([f"After that, {rest} more thing{'s' if rest > 1 else ''} the check found; I will walk you through {'each' if rest > 1 else 'it'} once this one is done."] if rest else [])])


def note_needs(app_id, res, console=""):
    """The `needs` of a failing check (lib/agent_result.py): the first fix's full ask, then one line for each other."""
    import agent_result as AR
    fx = res.get("fixes") or []
    for i, f in enumerate(fx):
        how = ask(app_id, res, console) if i == 0 else f"After the first one: {_steps(app_id, f, console)[0]} (I give the steps when it is this one's turn.)"
        AR.need("approval", f"{NEED}: {f.get('name')} ({f.get('outcome')})", how)


def say_result(app_id, res, say=print, console="", prominent=False):
    """Print the reading (a banner when `prominent`: after a deploy); the ask when the operator is needed. -> exit code."""
    rc = exit_code(res)
    if prominent and rc:
        say("  " + "!" * 100)
        say(f"  !! {app_id}: deployed, but its AI is NOT READY: people asking it something get no AI answer. Nothing was rolled back.")
        say("  " + "!" * 100)
    for l in lines(res): say(l)
    for e in res.get("errors") or []: say(f"  problem the operator cannot fix from a dashboard: {e}")
    if rc == 3:
        a = ask(app_id, res, console)
        say("  " + a.replace("\n", "\n  "))
        note_needs(app_id, res, console)
    elif rc and res.get("result") == "not_built":
        say(f"  Redeploy to bring the check: python3 .claude/scripts/provision.py {app_id} --deploy (with the operator's yes)")
    elif rc:
        say(f"  Run it again in a few minutes: python3 .claude/scripts/provision.py {app_id} --check-ai")
    return rc


# ---- recording it, and the launch gate --------------------------------------------------------------------------------------

def record(infra, res, deployed_at=None):
    """infrastructure.json ai_readiness: the verdict, each feature and provider in words (no key, no account id)."""
    infra["ai_readiness"] = {"at": res["at"], "result": res["result"], "ok": bool(res.get("ok")), "deployed_at": deployed_at if deployed_at is not None else infra.get("deployed_at"),
                             "said": res.get("said"),
                             "features": [{k: f.get(k) for k in ("id", "label", "on", "ok", "said")} for f in res.get("features") or []],
                             "providers": [{k: p.get(k) for k in ("slug", "name", "outcome", "status", "said")} for p in res.get("providers") or []],
                             "sandbox": {k: res["sandbox"].get(k) for k in ("name", "mode", "outcome", "said")} if res.get("sandbox") else None,
                             "fixes": [{k: f.get(k) for k in ("slug", "name", "outcome", "status", "said", "for", "any", "sandbox")} for f in res.get("fixes") or []],
                             "errors": res.get("errors") or []}


def gate(infra):
    """Whether a launch may pass: (True, why) when the last check after the last deploy passed, (False, why) otherwise."""
    r = (infra or {}).get("ai_readiness") or {}
    dep = (infra or {}).get("deployed_at") or ""
    if not r: return False, "the AI readiness check has not run on this deploy"
    if dep and (r.get("deployed_at") or r.get("at") or "") < dep: return False, "the AI readiness check ran before the last deploy"
    if r.get("ok"): return True, f"every AI feature on works (checked {str(r.get('at'))[:16]})"
    return False, f"AI readiness failed ({str(r.get('at'))[:16]}): {r.get('said')}"


def recorded_line(infra):
    r = (infra or {}).get("ai_readiness") or {}
    if not r: return ""
    return f"AI readiness ({str(r.get('at'))[:16]}): " + ("ready" if r.get("ok") else str(r.get("said") or r.get("result")))


# ---- self-test ---------------------------------------------------------------------------------------------------------------

def self_test():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import agent_result as AR
    n = [0]
    def ok(c, what):
        n[0] += 1
        if not c: print(f"FAIL: {what}"); sys.exit(1)
    prov = lambda slug, name, outcome, said, **k: dict({"slug": slug, "name": name, "key": outcome != "missing_key", "outcome": outcome, "said": said, "status": None}, **k)
    feat = lambda id, label, on, ok_, said, rule="any", ps=(), sandbox=False: {"id": id, "label": label, "on": on, "ok": ok_, "said": said, "models": {"rule": rule, "providers": list(ps)}, "sandbox": sandbox}
    CF_NO_ID = prov("cloudflare", "Cloudflare Workers AI", "missing_account_id", "Cloudflare Workers AI's key is there but its Account ID is not")
    ANT_429 = prov("anthropic", "Anthropic", "rate_limited", "Anthropic answered 429: rate-limited or out of credit", status=429)
    FS_NONE = {"mode": "freestyle", "provider": "freestyle", "name": "Freestyle", "key": False, "outcome": "missing_key", "said": "Freestyle has no key in Admin › Key vault"}
    body = lambda ok_, feats, provs, sb=None, secret="": json.dumps({"ok": ok_, "checked_at": "2026-12-10T08:00:00.000Z", "cached": False, "features": feats, "providers": provs, "sandbox": sb, "x": secret})

    # 1. the incident: Ask AI with Cloudflare missing its Account ID and Anthropic answering 429; runs without a Freestyle key
    b = body(False, [feat("ask_ai", "Ask AI", True, False, "Ask AI: NOT WORKING: ...", "any", ["cloudflare", "anthropic"]),
                     feat("runs", "Cloud runs (2 run kinds)", True, False, "Cloud runs: NOT WORKING", "all", ["anthropic"], True),
                     feat("judge", "The acceptance judge (programs)", False, True, "off")],
             [CF_NO_ID, ANT_429], FS_NONE)
    r = judge(200, b)
    ok(r["result"] == "not_ready" and not r["ok"] and exit_code(r) == 3, "the incident is not ready, and the operator is needed (exit 3)")
    ok([(f["slug"], f["outcome"]) for f in r["fixes"]] == [("cloudflare", "missing_account_id"), ("freestyle", "missing_key"), ("anthropic", "rate_limited")],
       f"the fixes, quickest first, deduplicated across features: {[(f['slug'], f['outcome']) for f in r['fixes']]}")
    ok(r["fixes"][0]["any"] and r["fixes"][0]["for"] == ["Ask AI"], "Cloudflare's Account ID alone is enough for Ask AI")
    a = ask("example_app", r, "https://console.example.com")
    ok(a.startswith("Ask AI cannot use Cloudflare Workers AI: its key is in the Key vault, but the Cloudflare Account ID next to it is not."), a[:200])
    ok("  1. Open https://dash.cloudflare.com and sign in." in a and "https://console.example.com/admin/keys" in a and "\"Add Account ID…\"" in a, "click by click, from the address to open")
    ok("Fixing this one alone is enough for Ask AI." in a and "After that, 2 more things" in a, "one thing at a time: the others counted, not listed")
    ok("--check-ai" in a and "not a secret" in a, "what happens next, and why it is safe")
    ok("Freestyle" not in a.split("After that")[0].split("\n", 1)[0], "the first ask names only the first fix")
    AR.reset(); note_needs("example_app", r, "https://console.example.com")
    ok(len(AR.NOTES["needs"]) == 3 and all(x["name"].startswith(NEED + ":") for x in AR.NOTES["needs"]) and AR.NOTES["needs"][0]["how"] == a,
       "a `needs` entry per fix, the first carrying the full ask")
    fs = _steps("example_app", r["fixes"][1], "https://console.example.com")
    ok("no Freestyle key" in fs[0] and "\"Add a key…\"" in "\n".join(fs[1]) and "do not paste the key here in the chat" in fs[2], "a missing key: where to get it, where to add it, never in the chat")
    cr = _steps("example_app", r["fixes"][2], "")
    ok("console.anthropic.com/settings/billing" in "\n".join(cr[1]) and "spends money, so only you decide" in cr[2], "429: the provider's billing page, and the money is theirs to decide")
    txt = "\n".join(lines(r))
    ok("NOT READY" in txt and "Anthropic answered 429" in txt and "Freestyle has no key" in txt and "off      The acceptance judge" in txt, txt)

    # 2. a secret in the body never reaches the record (only named fields are kept)
    r2 = judge(200, body(False, [feat("ask_ai", "Ask AI", True, False, "x", "any", ["anthropic"])], [ANT_429], None, secret="sk-ant-should-never-be-kept"))
    infra = {"deployed_at": "2026-12-10T07:00:00+00:00"}; record(infra, r2)
    ok("sk-ant-should-never-be-kept" not in json.dumps(infra), "only outcomes and words are recorded")
    ok(gate(infra)[0] is False and "AI readiness failed" in gate(infra)[1], "a failing check holds the launch")

    # 3. ready
    r3 = judge(200, body(True, [feat("ask_ai", "Ask AI", True, True, "Ask AI: works (Cloudflare Workers AI answers)", "any", ["cloudflare", "anthropic"])],
                         [prov("cloudflare", "Cloudflare Workers AI", "ok", "Cloudflare Workers AI answered (300 ms)"), ANT_429]))
    ok(r3["ok"] and exit_code(r3) == 0 and r3["fixes"] == [], "one provider answering is enough: ready, nothing asked")
    record(infra, r3)
    ok(gate(infra)[0] is True, "a passing check after the deploy lets the launch pass")
    infra["deployed_at"] = "2026-12-10T09:00:00+00:00"
    ok(gate(infra)[0] is False and "before the last deploy" in gate(infra)[1], "a check older than the last deploy does not count")
    ok(gate({})[0] is False, "no check: the launch waits")

    # 4. errors the operator cannot fix, an older build, a refusal, no answer
    r4 = judge(200, body(False, [feat("ask_ai", "Ask AI", True, False, "x", "any", ["anthropic"])], [prov("anthropic", "Anthropic", "timeout", "Anthropic did not answer within 20 seconds")]))
    ok(exit_code(r4) == 1 and r4["errors"] == ["Ask AI: Anthropic did not answer within 20 seconds"], "a timeout is not the operator's: exit 1, said")
    ok(judge(404, "")["result"] == "not_built" and exit_code(judge(404, "")) == 1, "an older build: exit 1, redeploy")
    ok("refused the factory's credential" in judge(401, '{"error":"unauthorized"}')["said"], "401: the credential is named, never its value")
    ok(judge(0, "", "CRON_SECRET could not be read back from x-api")["result"] == "error", "no answer: error")

    # 5. the server step's line, and the Vercel call (the secret pulled, sent as a bearer, never printed)
    S = {"sudo": "sudo ", "project": "sf-example-app", "current": "/opt/x/current", "compose_file": "deploy/docker-compose.prod.yml", "env_file": "/opt/x/web.env"}
    sp = {"path": "/api/cron/ai-readiness", "said_text": SAID}
    cmd = server_cmd(S, {"port": "3333", "service": "app"}, sp)
    ok("exec -T app node -e" in cmd and "/api/cron/ai-readiness?refresh=1" in cmd and "APP_WORKER_TOKEN" in cmd and "Bearer" in cmd, cmd[:200])
    ok(parse_server(f"noise\n{SAID} HTTP 200 {b}\n", sp) == (200, b), "the server's line read back")
    ok(parse_server("nothing", sp) == (0, ""), "no line: nothing answered")
    class P:
        @staticmethod
        def pull_env(cb, project, required=False): return {"CRON_SECRET": "cron-value-1"}
    seen = {}
    def http(url, headers=None, timeout=0, **k): seen.update(url=url, auth=(headers or {}).get("authorization")); return {"status": 200, "body": b}
    st, bd, why = from_vercel(P, "/cb", "example-api", "https://example-api.vercel.app", sp, http=http)
    ok(st == 200 and bd == b and seen == {"url": "https://example-api.vercel.app/api/cron/ai-readiness?refresh=1", "auth": "Bearer cron-value-1"}, f"the Vercel call: {seen}")
    class Q:
        @staticmethod
        def pull_env(cb, project, required=False): return {}
    ok(from_vercel(Q, "/cb", "example-api", "https://x", sp, http=http)[2] == "CRON_SECRET could not be read back from example-api", "no secret: said, nothing sent")
    out = []
    rc = say_result("example_app", r, say=out.append, console="https://console.example.com", prominent=True)
    ok(rc == 3 and "deployed, but its AI is NOT READY" in "\n".join(out) and "Nothing was rolled back" in "\n".join(out), "after a deploy: a banner, the deploy stands")
    print(f"ai_check self-test: {n[0]} checks passed")
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--self-test"]: sys.exit(self_test())
    print(__doc__); sys.exit(2)
