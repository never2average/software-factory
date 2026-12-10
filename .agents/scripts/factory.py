#!/usr/bin/env python3
"""Factory CLI. No dependencies beyond the stdlib.

  factory.py doctor [--json]             is this machine ready? tools (python, node 24, git, gh, vercel), sign-ins
                                         (gh, vercel), state/factory.local.json present and filled, each active mold
                                         fetched and IDENTICAL to its pin (mold.py check), disk space. Each item passes
                                         or names its plain fix. Exit 0 ready, 1 something to install, 3 a person is needed
  factory.py status                      products, stage, open/done task counts per mold
  factory.py status <app_id> [--json]    the app's latest deploy and lane run (provision.py / lanes.py <app> status)
  factory.py tasks [mold] [--all]        open tasks (default: todo/in_progress/blocked), priority order
  factory.py next [mold] [--json]        the highest-priority unblocked todo task
  factory.py --self-test
  factory.py selftests [--list] [--json] [-j N] [name ...]
                                         run every self-test under .claude/scripts (each script's --self-test and
                                         lib/*_selftest.py) on a copy of what git would commit, with none of this
                                         machine's state (no app, products.json or factory.local.json): what a fresh
                                         clone runs. Exit 0 all passed, 1 one failed (mold_v0-244)
  factory.py add <mold> "<title>" --type build [--pri 2] [--owner fable] [--lane x] [--dep id ...]
                 [--product <product_id>] [--advances <stage>] [--accept "<criterion>" ...]
                                         --product defaults to the mold's first product; --advances sets
                                         advances_stage (a gate task for that product's stage)
  factory.py set <task_id> <field> <value>   e.g. set mold_v1-001 status done
  factory.py close <task_id> "<evidence>"    marks done and appends evidence; bumps product stage if advances_stage
                                         (never to `released` while an app of the product fails its AI readiness check,
                                         provision.py <app> --check-ai, mold_v0-356)
  factory.py validate                    every state/*.json[l] file and every molds/*/testing/*/lane.json
                                         checks its required fields + enums; and no tracked file holds one of this
                                         machine's private values (leakcheck.py scan, mold_v0-198)
  factory.py validate --app-dir <dir>    only the four application files in <dir> (a fixture outside state/),
                                         against the same schemas and the same rules
                                         (validate also fails when schemas/<mold>.app.schema.json is stale, mold_v0-190)
  factory.py spec check <file> [--json] [--records]
                                         is this app spec complete for its mold? plain "missing / not supported / wrong
                                         value" lines; exit 0 complete, 1 not yet, 2 could not check (app_spec.py);
                                         mold_v0: each record area's contract (docs/RECORDS.md), printed with --records
  factory.py spec generate [--check]     regenerate schemas/<mold>.app.schema.json (--check: say if stale, write nothing)
  factory.py spec apps [--json]          every application's state read as a spec: what each still lacks (read-only)
"""
import json, sys, os, datetime, re, fcntl, contextlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import legacy   # an older application's pre-rename state keys, where this machine names them (lib/legacy.py)
import agent_result as AR   # the one --json result shape (lib/agent_result.py)
import services             # FACTORY_CALL_LOG and the rehearsal switch (lib/services.py)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ST = os.path.join(ROOT, "state")
TODAY = datetime.date.today().isoformat()
STAGES = ["defined","stamped","lanes_passing","deployed","released"]
def load(p):
    with open(p) as f: return json.load(f)
def tasks_path(m): return os.path.join(ST, "tasks", f"{m}.jsonl")
def molds(): return [m["mold_id"] for m in load(os.path.join(ST,"factory.json"))["molds"]]
def read_tasks(m):
    p = tasks_path(m)
    return [json.loads(l) for l in open(p) if l.strip()] if os.path.exists(p) else []
def write_tasks(m, ts):
    # whole file to a temporary name, then renamed: a reader never sees half a backlog. state/tasks/ is this machine's
    # own (git-ignored since mold_v0-198), so a fresh checkout makes it on the first write.
    os.makedirs(os.path.dirname(tasks_path(m)), exist_ok=True)
    tmp = tasks_path(m) + ".tmp"
    with open(tmp, "w") as f:
        for t in ts: f.write(json.dumps(t)+"\n")
    os.replace(tmp, tasks_path(m))
_HELD = {}
@contextlib.contextmanager
def tasks_lock(m):
    """One writer at a time per backlog. add/set/close read, change and rewrite the whole file, so two at once (an agent
    and the board's usage check) would lose one change. Re-entrant within a process; the lock file is under .runs/."""
    if _HELD.get(m):
        _HELD[m] += 1
        try: yield
        finally: _HELD[m] -= 1
        return
    d = os.path.join(os.path.dirname(os.path.abspath(ST)), ".runs"); os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f"tasks-{m}.lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX); _HELD[m] = 1
        try: yield
        finally: _HELD[m] = 0
def all_tasks(): return {t["task_id"]: t for m in molds() for t in read_tasks(m)}
def blocked_by(t, idx):
    return [d for d in t.get("depends_on", []) if idx.get(d, {}).get("status") != "done"]
def products():
    """state/products.json: this machine's own (git-ignored since mold_v0-198). A fresh checkout reads the example
    until its first write (or until the operator copies it), so status and validate still run."""
    p = os.path.join(ST, "products.json")
    return load(p if os.path.exists(p) else os.path.join(ST, "products.example.json"))
def cmd_status(a):
    """One row per product. A mold can carry several (same codebase, different brand), and they share
    that mold's backlog, so the task counts repeat across its products. With an app id: its runs (cmd_app_status)."""
    if a and not a[0].startswith("-"): return cmd_app_status(a)
    print(f"{'mold':9} {'product':26} {'stage':14} {'apps':>4} {'todo':>4} {'wip':>4} {'done':>4}")
    for m in molds():
        ts = read_tasks(m); c = lambda s: sum(1 for t in ts if t["status"] == s)
        ps = [p for p in products()["products"] if p["mold_id"] == m] or [{}]
        for p in ps:
            print(f"{m:9} {p.get('product_id','-'):26} {p.get('stage','-'):14} "
                  f"{len(p.get('app_ids', [])):>4} {c('todo'):>4} {c('in_progress'):>4} {c('done'):>4}")

def cmd_tasks(a):
    ms = [a[0]] if a and not a[0].startswith("--") else molds()
    show_all = "--all" in a; idx = all_tasks()
    for m in ms:
        for t in sorted(read_tasks(m), key=lambda t:(t["priority"], t["task_id"])):
            if not show_all and t["status"] in ("done","dropped","parked"): continue
            b = blocked_by(t, idx); flag = f" [blocked by {','.join(b)}]" if b and t["status"]=="todo" else ""
            print(f"{t['task_id']:13} P{t['priority']} {t['status']:11} {t['owner']:6} {t['type']:10} {t['title']}{flag}")
def next_tasks(ms):
    idx = all_tasks(); out = []
    for m in ms:
        c = [t for t in read_tasks(m) if t["status"]=="todo" and not blocked_by(t, idx)]
        out.append((m, min(c, key=lambda t:(t["priority"], t["task_id"])) if c else None))
    return out
def cmd_next(a):
    as_json = "--json" in a; a = [x for x in a if x != "--json"]
    if as_json:
        found = next_tasks([a[0]] if a else molds())
        hit = [(m, t) for m, t in found if t]
        if hit:
            m, t = hit[0]
            res = AR.result(True, "done", f"{t['task_id']}  {t['title']}", f"python3 .claude/scripts/factory.py set {t['task_id']} status in_progress "
                            f"(only when you start it)", [], "", {"mold": m, "task": t, "next_per_mold": {m_: (t_ or {}).get("task_id") for m_, t_ in found}})
        else:
            res = AR.result(True, "done", "Nothing unblocked on " + ", ".join(m for m, _ in found) + ".", "", [], "",
                            {"next_per_mold": {m_: None for m_, _ in found}})
        sys.exit(AR.emit(res))
    ms = [a[0]] if a else molds(); idx = all_tasks()
    for m in ms:
        c = [t for t in read_tasks(m) if t["status"]=="todo" and not blocked_by(t, idx)]
        if c:
            t = min(c, key=lambda t:(t["priority"], t["task_id"]))
            print(f"{t['task_id']}  {t['title']}"); 
            for x in t.get("acceptance", []): print(f"    accept: {x}")
        else: print(f"{m}: nothing unblocked")
def cmd_add(a):
    with tasks_lock(a[0]): _add(a)
def _add(a):
    m, title = a[0], a[1]; opts = a[2:]
    def opt(k, d=None):
        return opts[opts.index(k)+1] if k in opts else d
    ts = read_tasks(m); n = max([int(t["task_id"].split("-")[1]) for t in ts] + [0]) + 1
    pids = [p["product_id"] for p in products()["products"] if p["mold_id"]==m]
    pid = opt("--product", pids[0])
    if pid not in pids: sys.exit(f"no product {pid} on {m}: {', '.join(pids)}")
    t = {"task_id": f"{m}-{n:03d}", "mold_id": m, "product_id": pid, "title": title, "type": opt("--type","build"),
         "status":"todo","priority": int(opt("--pri",2)), "owner": opt("--owner","fable"), "created": TODAY, "updated": TODAY}
    if opt("--lane"): t["lane"] = opt("--lane")
    if opt("--advances"):
        if opt("--advances") not in STAGES[1:]: sys.exit(f"--advances must be one of {', '.join(STAGES[1:])}")
        t["advances_stage"] = opt("--advances")
    acc = [opts[i+1] for i,x in enumerate(opts) if x=="--accept"]
    if acc: t["acceptance"] = acc
    deps = [opts[i+1] for i,x in enumerate(opts) if x=="--dep"]
    if deps: t["depends_on"] = deps
    ts.append(t); write_tasks(m, ts); print(t["task_id"])
def _find(tid):
    m = tid.rsplit("-",1)[0]; ts = read_tasks(m)
    for t in ts:
        if t["task_id"]==tid: return m, ts, t
    sys.exit(f"no task {tid}")
def cmd_set(a):
    with tasks_lock(a[0].rsplit("-",1)[0]): _set(a)
def _set(a):
    tid, k, v = a[0], a[1], a[2]; m, ts, t = _find(tid)
    if k in ("depends_on", "acceptance", "evidence"):   # list fields: a JSON list, or comma-separated ids
        v = json.loads(v) if v.strip().startswith("[") else [x.strip() for x in v.split(",") if x.strip()]
    t[k] = int(v) if k=="priority" else v; t["updated"] = TODAY; write_tasks(m, ts); print(f"{tid}.{k} = {v}")
def cmd_close(a):
    with tasks_lock(a[0].rsplit("-",1)[0]): _close(a)
def _close(a):
    tid = a[0]; ev = a[1] if len(a)>1 else None; m, ts, t = _find(tid)
    t["status"]="done"; t["updated"]=TODAY
    if ev: t.setdefault("evidence", []).append(ev)
    write_tasks(m, ts); print(f"{tid} done")
    if t.get("advances_stage"):
        P = products(); order = STAGES; tp = t.get("product_id")
        if tp:
            # Only the task's own product moves, on its own tasks: products share a mold's backlog, and a gate closed
            # for one product is no evidence for another. A stage is reached only through every stage before it: from
            # the current stage, step up while the next stage has tasks for this product and all of them are done.
            p = next((x for x in P["products"] if x["product_id"]==tp and x["mold_id"]==m), None)
            if p is None: return
            start = p["stage"]
            for nxt in order[order.index(start)+1:]:
                mine = [x for x in ts if x.get("product_id")==tp and x.get("advances_stage")==nxt]
                left = [x["task_id"] for x in mine if x["status"]!="done"]
                if not mine or left:
                    if nxt == t["advances_stage"] or order.index(nxt) <= order.index(t["advances_stage"]):
                        print(f"stage {nxt} waits on {', '.join(left) or 'a task for it (none filed)'}")
                    break
                held = ai_hold(p) if nxt == "released" else []
                if held:
                    print(f"stage released waits on the AI readiness check: " + "; ".join(held)); break
                p["stage"] = nxt
            if p["stage"] != start:
                json.dump(P, open(os.path.join(ST,"products.json"),"w"), indent=2); print(f"{tp} -> {p['stage']}")
            return
        for p in P["products"]:    # a task with no product_id: the old mold-wide rule
            if p["mold_id"]==m and order.index(t["advances_stage"]) > order.index(p["stage"]):
                remaining = [x for x in ts if x.get("advances_stage")==t["advances_stage"] and x["status"]!="done"]
                held = ai_hold(p) if t["advances_stage"] == "released" else []
                if held: print(f"stage released waits on the AI readiness check: " + "; ".join(held))
                elif not remaining:
                    p["stage"]=t["advances_stage"]; json.dump(P, open(os.path.join(ST,"products.json"),"w"), indent=2)
                    print(f"{p['product_id']} -> {p['stage']}")
                else: print(f"stage {t['advances_stage']} waits on {', '.join(x['task_id'] for x in remaining)}")
def ai_hold(p):
    """mold_v0-356: why a product may not be released yet: each deployed app of it (app_ids) whose mold has the AI readiness
    check and whose last check, after its last deploy, did not pass (lib/ai_check.py gate). [] lets it through."""
    import ai_check, single_service
    out = []
    for app_id in p.get("app_ids") or []:
        d = os.path.join(ST, "application", app_id)
        try: app = load(os.path.join(d, "application.json")); infra = load(os.path.join(d, "infrastructure.json"))
        except (OSError, ValueError): continue
        if not single_service.applies(app, ROOT) or not infra.get("deployed_at"): continue
        if not ai_check.spec(single_service.codebase(app["mold_id"], ROOT), single_service.manifest(app["mold_id"], ROOT)): continue
        passed, why = ai_check.gate(infra)
        if not passed: out.append(f"{app_id}: {why} (python3 .claude/scripts/provision.py {app_id} --check-ai)")
    return out
TYPES = {"string": str, "boolean": bool, "integer": int, "number": (int, float), "array": list, "object": dict}
def _check(obj, schema, where, root=None):
    """Recursive subset of JSON Schema: type, required, properties, additionalProperties, items, enum, const,
    pattern, and $ref when the whole document is passed as `root` (lane.schema.json names one $def twice, and
    factory.schema.json refs its mold $def — an unresolved $ref used to mean that subtree went UNCHECKED,
    which is the same permissive default as grading an unmeasured row `pass`)."""
    errs = []
    if root is not None and isinstance(schema, dict) and "$ref" in schema:
        n = root
        try:
            for k in schema["$ref"].split("/")[1:]: n = n[k]
        except (KeyError, TypeError, IndexError):
            return [f"{where}: schema $ref {schema['$ref']!r} does not resolve"]
        return _check(obj, n, where, root)
    t = schema.get("type"); ts = [x for x in (t if isinstance(t, list) else [t]) if x in TYPES] if t else []
    if ts:
        ok = any(isinstance(obj, TYPES[x]) and not (x in ("integer", "number") and isinstance(obj, bool)) for x in ts) or ("null" in (t if isinstance(t, list) else [t]) and obj is None)
        if not ok: return [f"{where}: expected {'/'.join(map(str, t if isinstance(t, list) else [t]))}, got {type(obj).__name__}"]
    if "enum" in schema and obj not in schema["enum"]: errs.append(f"{where}: {obj!r} not in {schema['enum']}")
    if "const" in schema and obj != schema["const"]: errs.append(f"{where}: {obj!r} != {schema['const']!r}")
    if "pattern" in schema and isinstance(obj, str) and not re.match(schema["pattern"], obj):
        # A timestamp's pattern is the offset rule _ts enforces; say that, not "fails pattern" (HARD RULE 4).
        errs.append(f"{where}: {obj!r} is not {TS_FORM}" if schema.get("format") == "date-time" else f"{where}: {obj!r} fails pattern")
    if isinstance(obj, dict):
        for r in schema.get("required", []):
            if r not in obj: errs.append(f"{where}: missing {r}")
        props = schema.get("properties", {})
        for k, v in obj.items():
            if k == "$schema": continue
            if k in props: errs += _check(v, props[k], f"{where}.{k}", root)
            elif schema.get("additionalProperties") is False: errs.append(f"{where}.{k}: not allowed")
            elif isinstance(schema.get("additionalProperties"), dict): errs += _check(v, schema["additionalProperties"], f"{where}.{k}", root)
    if isinstance(obj, list) and isinstance(schema.get("items"), dict):
        for i, x in enumerate(obj): errs += _check(x, schema["items"], f"{where}[{i}]", root)
    return errs
TS_FORM = "a date-time with an explicit UTC offset (e.g. 2026-09-09T14:03:27+00:00)"
def _ts(s):
    """RFC 3339 date-time WITH offset -> an aware datetime, or None if it cannot be ordered.

    These used to be compared as raw strings, which is only correct while every writer uses the same
    offset: "2026-09-09T01:00:00+09:00" sorts AFTER "2026-09-08T18:00:00+00:00" as text and is the
    EARLIER instant. Unparseable returns None and is reported by the caller, never silently skipped —
    a comparison that cannot run is not a comparison that passed.

    NO OFFSET IS NOT UTC. This used to read "2026-09-06T00:00:00" as midnight UTC "because every
    timestamp this factory writes is UTC" — but a value this factory wrote carries its offset (NOW is
    timezone-aware), so an offset-less one was written by something else, and guessing its zone is
    a guess of up to 14 hours in either direction on a comparison that decides whether a proof
    predates a deploy. The schema pattern already refused it for deployed_at; the reader now refuses
    it for every timestamp it orders, so the two agree (mold_v1-048). A bare date parses as a naive
    midnight and is refused by the same rule."""
    try: d = datetime.datetime.fromisoformat(str(s).strip().replace("Z", "+00:00"))
    except ValueError: return None
    return d if d.tzinfo else None
# An app that says it is deployed is making its claims in the present tense.
DEPLOYED = ("stamped", "testing", "serviceable")
# The only statuses a vm app can honestly hold. `stamping` and every DEPLOYED status are written by
# provision.py --deploy alone, which refuses a vm app before it writes anything (VM_NOT_A_DEPLOY_TARGET).
VM_STATUSES = ("planned", "reverted", "retired")
def _vm_status(app_id, docs):
    """A `target: vm` app never serves traffic, so it can never be in a status that says it does.

    The vm lane is LOCAL VERIFICATION (provision.py's header, infra/vm/README.md): --verify-db brings up
    a private Postgres, runs the mold's schema chain and proves app_rw cannot read another workspace,
    and the lane ENDS there — no web build, no API, no workflow service is ever started, so no process
    holds DATABASE_URL in front of anyone. Nothing in this factory advances a vm app past `planned`
    (intake writes planned, lanes.py writes only reverted, --deploy refuses vm before it touches status).

    So a vm app in a DEPLOYED status got there by hand, and the honest reading is not "audit its
    evidence" — every evidence field it could carry is about a database, and the one field the gate
    needs, running_app, is about a serving process that does not exist. --verify-db records it
    `unmeasured` by construction, _rls_claim fails `unmeasured` on every DEPLOYED status, and the
    instruction it prints (--verify-rls) re-records `unmeasured`: a red line no command could clear
    (mold_v1-047). The two alternatives were both refused: exempting vm apps from the running_app
    gate is a permissive default, and calling the app_rw isolation proof "the health reading" would
    grade a credential as a process. The status itself is the error, and this says so in one sentence."""
    st = (docs.get("application") or {}).get("status")
    if (docs.get("infrastructure") or {}).get("target") != "vm" or st in VM_STATUSES or st is None: return []
    return [f"{app_id}/application.json: status is {st!r} but infrastructure.target is 'vm', which never serves "
            f"traffic (provision.py --deploy refuses it, so nothing in this factory writes that status for a vm "
            f"app) — set status back to 'planned' in state/application/{app_id}/application.json, or set target "
            f"to 'vercel' and run: python3 .claude/scripts/provision.py {app_id} --deploy"]
def _vm_url(app_id, docs):
    """infrastructure.vm.production_url is REFUSED, not merely dropped from the schema (mold_v1-053).

    Nothing writes it: --deploy refuses a vm app before it starts anything (VM_NO_PROCESS), so a URL in
    that field was typed in and names a server this factory did not deploy. Nothing this factory trusts
    reads it either — _health_rls returns `unmeasured` by construction — but lanes.py still takes it as
    the lane URL when vercel has none, so a stranger's endpoint could be graded as this app. Removing the
    key from the schema alone let it validate silently while the vm object was open; the object is now closed
    (additionalProperties false) AND this names it, and _target_objects closes the other door — the same URL
    typed under `vercel` on a vm app, which lanes.py read first."""
    vm = (docs.get("infrastructure") or {}).get("vm") or {}
    if "production_url" not in vm: return []
    return [f"{app_id}/infrastructure.json: vm.production_url is set, but nothing on the vm lane starts a web process "
            f"(provision.py --deploy refuses target vm), so that URL names a server this factory did not deploy — "
            f"delete the vm.production_url line from state/application/{app_id}/infrastructure.json"]
# The object each target owns; the other must be absent (lane-url.py reads vercel.production_url whatever the target;
# nothing reads vm.production_url any more, so a URL typed under `vercel` on a vm app is the only door left, and this closes it).
TARGET_OBJECT = {"vercel": "vercel", "vm": "vm", "vm_remote": "vm_remote", "compose_remote": "compose_remote"}
def _target_objects(app_id, docs):
    """A target=vm app must carry no `vercel` object, a target=vercel app no `vm` object (mold_v1-053).

    _vm_url refuses vm.production_url by name, but nothing tied the `vercel` object to target=vercel: a vm
    app with `"vercel": {"production_url": "http://127.0.0.1:3123"}` validated ok, and the lanes' lane-url.py
    prints vercel.production_url whenever it is set (nothing reads vm.production_url, which the schema
    forbids), so that app was graded against whatever server was typed there — the exact bypass the name-only refusal claimed to close. The schema cannot say
    "vercel only when target is vercel" (this validator has no if/then), so the rule is here, and it is
    the whole object, not just the URL keys: workflow_url, api_url and project all feed provision.py's
    vercel path, and a vm app has no vercel path. The lanes group's dry run wanted a local URL for a vm
    app; the honest home for that is a named field the schema documents and lanes.py reads on purpose,
    never a key that a different target's deploy is supposed to write."""
    infra = docs.get("infrastructure") or {}; target = infra.get("target")
    if target not in TARGET_OBJECT: return []           # an unknown target is already a schema enum error
    out = []
    for other in (o for t, o in TARGET_OBJECT.items() if t != target):
        if other not in infra: continue
        keys = ", ".join(sorted(infra[other])) if isinstance(infra[other], dict) and infra[other] else "empty"
        if target == "vm" and other == "vercel":
            out.append(f"{app_id}/infrastructure.json: target is 'vm' but a vercel object is present ({keys}), and lanes.py grades "
                f"vercel.production_url as this app's URL while nothing on the vm lane deploys one, so whatever server is typed "
                f"there would be graded as this app — delete the whole \"vercel\" object from "
                f"state/application/{app_id}/infrastructure.json, or set target to 'vercel' and run: "
                f"python3 .claude/scripts/provision.py {app_id} --deploy")
        elif target == "vercel" and other == "vm":
            out.append(f"{app_id}/infrastructure.json: target is 'vercel' but a vm object is present ({keys}); the vm object describes the "
                f"local-verification host of a vm app, which this app is not, so nothing here reads it and a host typed there is a "
                f"dead claim — delete the whole \"vm\" object from state/application/{app_id}/infrastructure.json, or set target "
                f"to 'vm' if this app is meant for local verification only")
        else:
            # vm_remote (mold_v1-075): the same one-object-per-target rule, in one sentence for every other pairing.
            out.append(f"{app_id}/infrastructure.json: target is {target!r} but a {other} object is present ({keys}); each target owns "
                f"exactly one of the vercel / vm / vm_remote objects and nothing reads another target's, so a URL or host typed there "
                f"is either a dead claim or a server this factory did not deploy — delete the whole \"{other}\" object from "
                f"state/application/{app_id}/infrastructure.json, or set target to '{other}' if that is where this app runs")
    return out
# The networks agent-run code must never reach from a vm_remote sandbox (reports/vm-spike-mold_v1-072.md: under eve's
# default policy the sandbox reached the cloud metadata address and the host's private bridges).
VM_REMOTE_DENY = ("169.254.0.0/16", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")
def _ip_in(address, cidrs):
    """The first of `cidrs` holding `address` (an IP literal), else None. A host name is never inside anything here."""
    import ipaddress
    try: ip = ipaddress.ip_address(address)
    except ValueError: return None
    for c in cidrs:
        try:
            if ip in ipaddress.ip_network(c, strict=False): return c
        except ValueError: continue
    return None
KEY_MATERIAL = re.compile(r"-----BEGIN|^ssh-(rsa|ed25519|dss)\s|^ecdsa-sha2-|AAAA[0-9A-Za-z+/]{24,}|://[^/\s:@]+:[^/\s@]+@")
def _vm_remote(app_id, docs):
    """What the schema cannot say about a `target: vm_remote` app (mold_v1-075).

    The schema fixes the shape (closed object, names by pattern); these are the cross-field rules, each a
    sentence naming the file and the value to write. Unlike `vm`, a vm_remote app SERVES, so it may hold a
    deployed status — but then it must carry what only a deploy writes (host, domain, production_url,
    deployed_at), and production_url is refused without deployed_at for the reason vm.production_url is
    refused outright: a URL nobody deployed would be graded by lanes.py as this app."""
    infra = docs.get("infrastructure") or {}
    if infra.get("target") != "vm_remote": return []
    f = f"{app_id}/infrastructure.json"; fix = f"state/application/{app_id}/infrastructure.json"
    vr = infra.get("vm_remote")
    if not isinstance(vr, dict):
        return [f"{f}: target is 'vm_remote' but there is no vm_remote object, so nothing says which server, key name or sandbox "
                f"this app uses — add it to {fix} (state/application/app_id/infrastructure.schema.json lists the keys)"]
    out = []; ds = docs.get("datastores") or {}; pg = ds.get("postgres") or {}; st = (docs.get("application") or {}).get("status")
    want = f"/opt/software-factory/{app_id}"
    if vr.get("install_path") != want:
        out.append(f"{f}: vm_remote.install_path is {vr.get('install_path')!r} but it is fixed at {want!r} (the build embeds "
                   f"absolute paths, so the app is built where it runs) — set it to that in {fix}")
    if infra.get("secret_store") != "vm_remote_env_file":
        out.append(f"{f}: secret_store is {infra.get('secret_store')!r} but a vm_remote app keeps its values in env files on its "
                   f"own server — set \"secret_store\": \"vm_remote_env_file\" in {fix}")
    if (infra.get("sandbox") or {}).get("provider") != "microsandbox":
        out.append(f"{f}: sandbox.provider is {(infra.get('sandbox') or {}).get('provider')!r} but off Vercel the only sandbox that "
                   f"runs without root or a Docker socket is the KVM microVM — set sandbox.provider to \"microsandbox\" in {fix}")
    sb = vr.get("sandbox") if isinstance(vr.get("sandbox"), dict) else {}
    lack = [n for n in VM_REMOTE_DENY if n not in (sb.get("deny_subnets") or [])]
    if lack:
        out.append(f"{f}: vm_remote.sandbox.deny_subnets lacks {', '.join(lack)}, so code the agent runs could reach the cloud "
                   f"metadata address or a private network — add them in {fix}")
    # This validator reads type, enum and pattern; a number's floor is a rule, so it is here (the schema states the same).
    for key, floor, why in (("cpus", 2, "with 1 the sandbox froze in 5 of 12 runs"), ("memory_mib", 1024, "the document libraries need that much")):
        v = sb.get(key)
        if isinstance(v, int) and not isinstance(v, bool) and v < floor:
            out.append(f"{f}: vm_remote.sandbox.{key} is {v} but must be at least {floor} ({why}) — raise it in {fix}")
    port = vr.get("ssh_port")
    if isinstance(port, int) and not isinstance(port, bool) and not 1 <= port <= 65535:
        out.append(f"{f}: vm_remote.ssh_port is {port}, which is not a port number (1-65535); 22 unless the server's SSH was moved — fix it in {fix}")
    allow = vr.get("ssh_allow_from")
    if allow is not None:
        if str(allow).startswith("0.0.0.0"):
            out.append(f"{f}: vm_remote.ssh_allow_from is {allow!r}, which is every address; to leave SSH open to all, delete the line from {fix}")
        elif not vr.get("ssh_host"):
            out.append(f"{f}: vm_remote.ssh_allow_from limits who may reach SSH, but there is no ssh_host saying which address the deploy "
                       f"itself logs in to, so the firewall could close the door the deploy uses — add ssh_host (the server's address on "
                       f"that private network) in {fix}, or delete ssh_allow_from")
    # Sandbox disk (mold_v1-153): the two optional numbers the nightly prune and the health step read.
    for key, lo, hi, why in (("retention_days", 1, 365, "days a stopped session's sandbox is kept; 0 would remove a chat's files the night it was used"),
                             ("disk_alarm_percent", 50, 94, "the percentage at which health warns; it fails at 95 whatever this says")):
        v = sb.get(key)
        if isinstance(v, int) and not isinstance(v, bool) and not lo <= v <= hi:
            out.append(f"{f}: vm_remote.sandbox.{key} is {v} but must be between {lo} and {hi} ({why}) — fix it in {fix}, or delete the line for the default")
    out += _vm_tunnel(app_id, vr, f, fix)
    sg = vr.get("storage") if isinstance(vr.get("storage"), dict) else {}
    blob = (ds.get("blob") or {}).get("provider")
    if sg.get("driver") == "fs":
        sd = f"/var/lib/software-factory/{app_id}/storage"
        if sg.get("dir") != sd:
            out.append(f"{f}: vm_remote.storage.dir is {sg.get('dir')!r} but files live at {sd!r}, outside the build directory so a "
                       f"redeploy keeps them — set it to that in {fix}")
        # The filesystem driver's file links point at the web app's public address, which the agent's sandbox downloads
        # from (the mold's docs/self-hosting/SANDBOX.md); that address must not be one the sandbox is denied.
        hit = _ip_in(vr.get("host") or "", (sb.get("deny_subnets") or []) + list(VM_REMOTE_DENY))
        if hit:
            out.append(f"{f}: vm_remote.host {vr.get('host')} is inside vm_remote.sandbox.deny_subnets ({hit}), but with storage.driver "
                       f"'fs' the agent's sandbox downloads data-room files from that address, so every fetch would fail — "
                       + (f"remove {hit} from deny_subnets (the server's services are loopback-only behind Caddy, so its "
                          f"public address needs no block)" if hit not in VM_REMOTE_DENY else
                          f"give the app a server with a public address, or set storage.driver to 's3'") + f" in {fix}")
    elif sg.get("driver") == "s3":
        for k in ("bucket", "endpoint", "access_key_ref", "secret_key_ref"):
            if not sg.get(k): out.append(f"{f}: vm_remote.storage.driver is 's3' but storage.{k} is missing — add it in {fix}"
                                         + (" (the NAME of the env value, never the value)" if k.endswith("_ref") else ""))
        for k in ("access_key_ref", "secret_key_ref"):
            if sg.get(k) and sg[k] not in (infra.get("secrets_user") or []):
                out.append(f"{f}: vm_remote.storage.{k} names {sg[k]} but secrets_user does not list it, so the deploy would never "
                           f"ask for it — add {sg[k]} to secrets and secrets_user in {fix}")
    if sg.get("driver") and blob != sg.get("driver"):
        out.append(f"{app_id}/datastores.json: blob.provider is {blob!r} but infrastructure.vm_remote.storage.driver is "
                   f"{sg.get('driver')!r}; the two describe one file store — set blob.provider to {sg.get('driver')!r} in "
                   f"state/application/{app_id}/datastores.json")
    dfix = f"state/application/{app_id}/datastores.json"
    if pg.get("provider") != "self_hosted" or pg.get("exposure") != "remote_loopback" or pg.get("host") not in ("127.0.0.1", "localhost"):
        out.append(f"{app_id}/datastores.json: a vm_remote app runs its own Postgres on its server, on loopback only, but postgres "
                   f"says provider {pg.get('provider')!r}, exposure {pg.get('exposure')!r}, host {pg.get('host')!r} — set provider "
                   f"\"self_hosted\", exposure \"remote_loopback\" and host \"127.0.0.1\" in {dfix}")
    vp = vr.get("postgres") if isinstance(vr.get("postgres"), dict) else {}
    if vp.get("tls") == "migration_switch" and not vp.get("migration_switch_env"):
        out.append(f"{f}: vm_remote.postgres.tls is 'migration_switch' but migration_switch_env does not name the switch — name it "
                   f"in {fix}, or set tls to \"on\" (Postgres on the server then answers TLS, which needs no code change)")
    sslmode = {"on": "require", "migration_switch": "disable"}.get(vp.get("tls"))
    if sslmode and pg.get("sslmode") != sslmode:
        out.append(f"{app_id}/datastores.json: postgres.sslmode is {pg.get('sslmode')!r} but infrastructure.vm_remote.postgres.tls is "
                   f"{vp.get('tls')!r}, which means sslmode {sslmode!r} — set it in {dfix}")
    dom = vr.get("domain"); purl = vr.get("production_url")
    if purl is not None:
        if not dom or purl != f"https://{dom}":
            out.append(f"{f}: vm_remote.production_url is {purl!r} but this app's address is https://<vm_remote.domain> "
                       f"({('https://' + dom) if dom else 'no domain is set'}); lanes.py grades production_url, so anything else "
                       f"would grade another server as this app — delete the production_url line from {fix}; the deploy writes it")
        if not _ts(str(infra.get("deployed_at") or "")):
            out.append(f"{f}: vm_remote.production_url is set but there is no deployed_at, so nothing deployed that address and "
                       f"lanes.py would grade a server this factory did not deploy — delete the production_url line from {fix}, "
                       f"then run: python3 .claude/scripts/provision.py {app_id} --deploy-remote")
    if st in DEPLOYED + ("stamping",):
        lack = [k for k in ("host", "domain", "production_url") if not vr.get(k)]
        if lack:
            out.append(f"{app_id}/application.json: status is {st!r} but infrastructure.vm_remote has no {', '.join(lack)}, which only "
                       f"a deploy to a real server writes — set status back to 'planned' in state/application/{app_id}/"
                       f"application.json, or run: python3 .claude/scripts/provision.py {app_id} --deploy-remote")
    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items(): yield from walk(v, f"{path}.{k}")
        elif isinstance(o, list):
            for i, v in enumerate(o): yield from walk(v, f"{path}[{i}]")
        elif isinstance(o, str): yield path, o
    for path, v in walk(vr, "vm_remote"):
        if path == "vm_remote.production_url": continue
        # The tunnel's two PUBLIC keys are public by design and have their own shape rule (_vm_tunnel).
        if path in ("vm_remote.tunnel.server_public_key", "vm_remote.tunnel.factory_public_key"): continue
        if KEY_MATERIAL.search(v):
            out.append(f"{f}: {path} looks like a key, a password or a URL with a password in it; this file holds NAMES only "
                       f"(the value lives on the server) — replace it with the name in {fix} and treat the value as exposed")
    return out
def _vm_tunnel(app_id, vr, f, fix):
    """The private administration tunnel's cross-field rules (mold_v1-156). The one that matters most: state may say
    the tunnel is on only in the shape `provision.py --tunnel-remote` leaves it, because every later deploy takes its
    firewall rules and its SSH address from here, and a half-true state would close the door the deploy uses."""
    import ipaddress
    t = vr.get("tunnel")
    if t is None: return []
    if not isinstance(t, dict): return []          # the schema already said so
    out = []; on = t.get("enabled") is True
    how = f"python3 .claude/scripts/provision.py {app_id} --tunnel-remote"
    net = fa = sa = None
    try: net = ipaddress.ip_network(str(t.get("network")), strict=True)
    except ValueError: out.append(f"{f}: vm_remote.tunnel.network {t.get('network')!r} is not a network address (for example 192.168.156.0/30) — fix it in {fix}")
    for k in ("factory_address", "server_address"):
        try: v = ipaddress.ip_address(str(t.get(k)))
        except ValueError: out.append(f"{f}: vm_remote.tunnel.{k} {t.get(k)!r} is not an IPv4 address — fix it in {fix}"); continue
        if k == "factory_address": fa = v
        else: sa = v
    if net is not None:
        if net.prefixlen not in (30, 31) or not net.is_private:
            out.append(f"{f}: vm_remote.tunnel.network {net} must be a PRIVATE /30 or /31 that holds only the two machines — choose one inside 192.168.0.0/16 in {fix}")
        # Asked of the network, never listed: set(net) of a wrong /8 was 16 million addresses, 2 GB, and the self-test
        # that feeds one was killed for lack of memory beside the other agents' builds (mold_v1-232).
        usable = lambda v: v in net and (net.prefixlen != 30 or v not in (net.network_address, net.broadcast_address))
        for k, v in (("factory_address", fa), ("server_address", sa)):
            if v is not None and not usable(v):
                out.append(f"{f}: vm_remote.tunnel.{k} {v} is not a usable address of {net} — fix it in {fix}")
        if _ip_in(vr.get("host") or "", [str(net)]):
            out.append(f"{f}: vm_remote.tunnel.network {net} holds the server's public address {vr.get('host')}; the tunnel needs a private network of its own — change it in {fix}")
    if fa is not None and fa == sa:
        out.append(f"{f}: vm_remote.tunnel.factory_address and server_address are both {fa}; each machine needs its own — fix it in {fix}")
    port = t.get("listen_port")
    if isinstance(port, int) and not isinstance(port, bool) and not 1 <= port <= 65535:
        out.append(f"{f}: vm_remote.tunnel.listen_port is {port}, which is not a port number (1-65535); 51820 is WireGuard's usual one — fix it in {fix}")
    if on:
        lack = [k for k in ("server_public_key", "factory_public_key", "factory_public_address") if not t.get(k)]
        if lack:
            out.append(f"{f}: vm_remote.tunnel.enabled is true but {', '.join(lack)} {'is' if len(lack) == 1 else 'are'} missing, which only a completed run writes — "
                       f"set enabled to false in {fix} and run: {how}")
        if vr.get("ssh_host") != t.get("server_address"):
            out.append(f"{f}: vm_remote.tunnel.enabled is true, so SSH is closed on the public address, but ssh_host is {vr.get('ssh_host')!r} and not the server's tunnel "
                       f"address {t.get('server_address')!r}: every deploy would knock on a closed door — set ssh_host to {t.get('server_address')!r} in {fix}, or if the tunnel "
                       f"is not really on, set enabled to false and run: {how}")
        if vr.get("ssh_allow_from") is not None:
            out.append(f"{f}: vm_remote.tunnel.enabled is true and ssh_allow_from is set; they are two ways of limiting SSH and the firewall follows the tunnel — delete "
                       f"the ssh_allow_from line from {fix}")
        if not vr.get("host"):
            out.append(f"{f}: vm_remote.tunnel.enabled is true but there is no vm_remote.host, the public address the tunnel itself connects to — set enabled to false in {fix}")
    elif vr.get("ssh_host") is not None and vr.get("ssh_host") == t.get("server_address"):
        out.append(f"{f}: vm_remote.ssh_host is the tunnel address {vr.get('ssh_host')} but vm_remote.tunnel.enabled is not true, so the deploy would log in over a tunnel "
                   f"state says is off — delete the ssh_host line from {fix}, or turn the tunnel on: {how}")
    return out

def _vm_remote_hosts(apps):
    """One server is one Caddyfile, one env file layout and one cluster-global app_rw role (docs/STATE.md), so two
    live vm_remote apps on one host would overwrite each other. `apps` is {app_id: docs}."""
    seen = {}; out = []
    for app_id in sorted(apps):
        docs = apps[app_id]; infra = docs.get("infrastructure") or {}
        if infra.get("target") != "vm_remote" or (docs.get("application") or {}).get("status") in ("retired",): continue
        vr = infra.get("vm_remote") if isinstance(infra.get("vm_remote"), dict) else {}
        for k in ("host", "domain"):
            v = (vr.get(k) or "").lower()
            if not v: continue
            if (k, v) in seen:
                out.append(f"{app_id}/infrastructure.json: vm_remote.{k} {v!r} is also {seen[(k, v)]}'s; one server serves one "
                           f"application (one Caddy site, one app_rw role) — give this app its own server and domain in "
                           f"state/application/{app_id}/infrastructure.json")
            else: seen[(k, v)] = app_id
        # Every tunnel ends on the one factory machine: two apps cannot share an interface name or overlap a network there.
        t = vr.get("tunnel") if isinstance(vr.get("tunnel"), dict) else {}
        if t.get("interface"):
            k = ("tunnel interface", t["interface"])
            if k in seen: out.append(f"{app_id}/infrastructure.json: vm_remote.tunnel.interface {t['interface']!r} is also {seen[k]}'s; both end on the factory machine, "
                                     f"where an interface name is used once — change it in state/application/{app_id}/infrastructure.json")
            else: seen[k] = app_id
        try:
            import ipaddress
            net = ipaddress.ip_network(str(t.get("network")), strict=False) if t.get("network") else None
        except ValueError: net = None
        if net is not None:
            for (kind, other), owner in list(seen.items()):
                if kind == "tunnel network" and other.overlaps(net):
                    out.append(f"{app_id}/infrastructure.json: vm_remote.tunnel.network {net} overlaps {owner}'s {other}; both end on the factory machine — "
                               f"choose another private /30 in state/application/{app_id}/infrastructure.json")
            seen[("tunnel network", net)] = app_id
    return out
def _rls_claim_single(app_id, docs, want, ev):
    """A single-service app (mold_v0, mold_v0-051) proves row-level security with the PRODUCT'S OWN check (npm run
    check:rls: its catalog check and a live two-organisation probe, rolled back), run by every deploy against the
    deployed database and recorded by lib/single_service.py (record_rls). The evidence is that check's verdict, not
    mold_v1's field-by-field measurement, so this reads what it writes: the source is that check, the mode and the
    backend match, the app serving traffic was not read as failing, and the proof is not older than the deploy.
    running_app `unmeasured` is accepted here and only here: on Vercel the factory cannot run anything inside the
    function, the check ran against the database the just-built deployment reads, and the function's own probe
    (cron, hourly) is recorded as it said; validate never turns that into `enforced`."""
    import single_service
    infra = docs.get("infrastructure") or {}; pg = (docs.get("datastores") or {}).get("postgres") or {}
    w = f"{app_id}/datastores.json: postgres.rls is {want!r}"
    fix = f"Run: python3 .claude/scripts/provision.py {app_id} --verify-rls"
    redeploy = f"Run: python3 .claude/scripts/provision.py {app_id} " + ("--deploy-remote" if infra.get("target") == "compose_remote" else "--deploy")
    t = infra.get("target")
    if not ((infra.get("compose_remote") or {}).get("production_url") if t == "compose_remote" else (infra.get("vercel") or {}).get("api_url")):
        return []   # never deployed on the target it has now (a target switch): the first deploy there measures it
    if not ev: return [f"{w} on a deployed app but nothing has measured it. {fix}"]
    out = []
    if not str(ev.get("source", "")).startswith(single_service.RLS_SOURCE):
        out.append(f"{w} but the evidence is not the product's own check ({str(ev.get('source'))[:80]!r}). {fix}")
    if ev.get("mode") != want: out.append(f"{w} but the evidence records mode {ev.get('mode')!r}" + (" (the check failed)" if "FAILED" in str(ev.get("source")) else "") + f". {fix}")
    if ev.get("backend") and pg.get("provider") and ev["backend"] != pg["provider"]:
        out.append(f"{w} but the evidence was measured on backend {ev['backend']!r} while postgres.provider is {pg['provider']!r}. {fix}")
    ra = ev.get("running_app")
    if ra == "not_enforced": out.append(f"{w} but the app serving traffic was read as failing it ({str(ev.get('running_app_detail'))[:160]}). {redeploy}")
    elif ra == "unmeasured" and t != "vercel":
        out.append(f"{w} but rls_verified.running_app is 'unmeasured', which only a Vercel function can be (its own server's check runs with the serving image). {fix}")
    elif ra not in ("enforced", "unmeasured"): out.append(f"{w} but rls_verified.running_app is {ra!r}. {fix}")
    at = str(ev.get("at") or ""); atd = _ts(at); dep = str(infra.get("deployed_at") or "")
    if not atd: out.append(f"{w} but rls_verified.at is {at[:60]!r}, which is not {TS_FORM}. {fix}")
    elif _ts(dep) and atd < _ts(dep): out.append(f"{w} but the evidence was measured {at} and this app was deployed {dep}. {fix}")
    return out
def _rls_claim(app_id, docs):
    """`"rls": "fail_closed"` used to be a string literal that nothing in the factory ever read: intake
    stamped it into every app regardless of provider, scope or tenancy, validate checked it against a
    JSON-schema enum, and the deployed app meanwhile reported `role postgres — WARNING: BYPASSRLS`.
    A value that cannot be false is not a claim, it is decoration.

    So an app that says it is deployed must carry the evidence beside the claim. The evidence is
    written only by a live measurement (provision.py --verify-db / --verify-rls / --deploy, clone.py),
    never by hand, and this compares the two: same mode, a non-superuser non-BYPASSRLS role, zero
    unprotected org-scoped tables, zero foreign rows readable, and a cross-workspace write that
    Postgres refused with 42501. `rls: off` asks for nothing and is asked nothing."""
    ds = docs.get("datastores") or {}; st = (docs.get("application") or {}).get("status")
    pg = ds.get("postgres", {}); want = pg.get("rls"); ev = pg.get("rls_verified") or {}
    if want in (None, "off") or st not in DEPLOYED: return []
    import single_service
    if single_service.applies(docs.get("application") or {}, ROOT): return _rls_claim_single(app_id, docs, want, ev)
    # A vm app in a DEPLOYED status is reported by _vm_status as exactly that — the status is the error.
    # Every line below would add an instruction (--verify-rls, --deploy) that the vm lane cannot act on,
    # so it says nothing here; this is not an exemption, the app already failed validate one line up.
    if (docs.get("infrastructure") or {}).get("target") == "vm": return []
    w = f"{app_id}/datastores.json: postgres.rls is {want!r}"
    fix = f"Run: python3 .claude/scripts/provision.py {app_id} --verify-rls"
    # --deploy is the ONLY thing that replaces the build in front of traffic.
    redeploy = f"Run: python3 .claude/scripts/provision.py {app_id} --deploy"
    if (docs.get("infrastructure") or {}).get("target") == "vm_remote": redeploy += "-remote"   # the only deploy a vm_remote app has
    if not ev or str(ev.get("source", "")).startswith("not verified"):
        return [f"{w} on a {st} app but nothing has measured it" + (f" ({ev.get('source')})" if ev else "") + f". {fix}"]
    out = []
    if ev.get("mode") != want: out.append(f"{w} but the evidence records mode {ev.get('mode')!r}. {fix}")
    # A proof against the local self_hosted database is not a proof about a Neon one. provision.py
    # itself tells operators to switch provider when a Vercel deploy cannot reach a private network,
    # and the proof written before that switch would otherwise stand as evidence for the new backend.
    if ev.get("backend") and pg.get("provider") and ev["backend"] != pg["provider"]:
        out.append(f"{w} but the evidence was measured on backend {ev['backend']!r} while postgres.provider is now "
                   f"{pg['provider']!r} — that proof is about a different database. {fix}")
    if ev.get("bypassrls") is not False or ev.get("superuser") is not False:
        out.append(f"{w} but it was measured as role {ev.get('role')!r} with superuser={ev.get('superuser')} "
                   f"bypassrls={ev.get('bypassrls')} — either one ignores every policy. {fix}")
    if ev.get("open_policies"): out.append(f"{w} but {len(ev['open_policies'])} permissive policy/policies do not scope "
        f"by org_id, and Postgres OR's them, so each reopens its whole table: {', '.join(ev['open_policies'][:6])}. {fix}")
    if ev.get("leaking_policies"): out.append(f"{w} but {len(ev['leaking_policies'])} permissive policy/policies were "
        f"EXECUTED and handed over another workspace's rows: {', '.join(ev['leaking_policies'][:4])}. {fix}")
    if ev.get("unmeasured"): out.append(f"{w} but {len(ev['unmeasured'])} org-scoped table(s) were never measured at all: "
        f"{', '.join(ev['unmeasured'][:6])} — an unmeasured table is not an isolated one. {fix}")
    if ev.get("policies_unverified"): out.append(f"{w} but {len(ev['policies_unverified'])} policy/policies could not be "
        f"executed, so nothing measured what they do: {', '.join(ev['policies_unverified'][:4])}. {fix}")
    if ev.get("unprotected"): out.append(f"{w} but {len(ev['unprotected'])} of {ev.get('org_scoped_tables')} org-scoped "
                                         f"tables had no enforced policy: {', '.join(ev['unprotected'][:6])}. {fix}")
    if ev.get("foreign_rows_readable"): out.append(f"{w} but {ev['foreign_rows_readable']} row(s) of another workspace "
                                                   f"were readable from {ev.get('probe_table')}. {fix}")
    if ev.get("cross_org_write") != "42501": out.append(f"{w} but a cross-workspace INSERT was not refused by RLS "
                                                        f"(got {ev.get('cross_org_write')!r}, expected 42501). {fix}")
    if want == "fail_closed" and ev.get("unset_org_rows"): out.append(f"{w} but with no workspace in scope "
        f"{ev.get('probe_table')} still returned {ev['unset_org_rows']} row(s) — that is failing OPEN. {fix}")
    # The stored DATABASE_URL passing the gate and the PROCESS IN FRONT OF TRAFFIC using it are two
    # different facts: a Vercel env change only reaches the app on its next build. provision.py reads
    # /api/ops/health and records the verdict here; validate used to read every other field of the
    # evidence and not this one, so an app whose own record said the live build is not enforcing RLS
    # validated green forever after.
    #
    # AN ENUM, NOT A SENTENCE. running_app was free text and this function prefix-matched the sentence
    # provision.py happened to write ("enforced — ...", "NOT enforced — ...", "UNMEASURED: ..."), so the
    # two files could drift silently: a rewording on the writer's side turned into a validate failure
    # here, and a rewording here into a green light for whatever the writer emitted. The schema
    # (datastores.schema.json: rls_verified.running_app) now fixes the three tokens and their meaning;
    # the sentence lives in running_app_detail and is printed, never parsed. Equality against the one
    # affirmative token is the whole test: `unmeasured` fails because unmeasured is not measured-good,
    # and anything outside the enum is a schema error _check already reported, so it fails too.
    ra = ev.get("running_app"); rd = str(ev.get("running_app_detail") or "").strip()
    rd = f" ({rd[:160]})" if rd else ""
    if ra is None or ra == "":
        out.append(f"{w} and the stored credential was measured, but nothing read the app in front of traffic "
                   f"(rls_verified.running_app is absent) — the running build may still hold an older "
                   f"DATABASE_URL. {fix}")
    elif ra == "not_enforced":
        # A definitive reading of the wrong DATABASE_URL; only a new build replaces it (provision.py says the same).
        out.append(f"{w} but the app SERVING TRAFFIC reports that row-level security is not enforced on "
                   f"/api/ops/health{rd} — the process answering requests holds a credential that ignores every "
                   f"policy. {redeploy}")
    elif ra != "enforced":
        # `unmeasured`, or a spelling the schema rejects. Re-reading the endpoint is the cheaper first step:
        # --verify-rls re-measures and, if it still cannot read it, prints provision.py's own next
        # instruction with the reason (no production URL / deployment protection).
        out.append(f"{w} but nothing usable was read from the app SERVING TRAFFIC (rls_verified.running_app is "
                   f"{ra!r}){rd} — the process answering requests is not known to be enforcing it. {fix}")
    # Evidence is a photograph of one database at one instant, and two ordinary events invalidate it
    # without changing a single field of it: a deploy (the build, and the DATABASE_URL it holds, changed
    # after the measurement) and a snapshot restore (pg_restore --clean drops every policy — clone.py
    # makes the same comparison before it will call a replica isolated).
    at = str(ev.get("at") or ""); atd = _ts(at)
    dep = str((docs.get("infrastructure") or {}).get("deployed_at") or "")
    snap = str((pg.get("snapshot") or {}).get("taken_at") or "")
    if not at:
        out.append(f"{w} but the evidence carries no `at`, so nothing can tell whether it predates the deploy "
                   f"that replaced the database it measured. {fix}")
    elif not atd:
        # _ts refuses a naive time (no offset) as well as garbage. The schema pattern on rls_verified.at
        # now refuses the same spellings (mold_v1-053); this stays so the reader never trusts the schema alone.
        out.append(f"{w} but datastores.postgres.rls_verified.at is {at[:60]!r}, which is not {TS_FORM}, so "
                   f"nothing can order this proof against the deploy or the restore that would invalidate it. {fix}")
    # Only --deploy records a deploy date, and only the vercel lane reaches --deploy; a vm app never gets
    # this far (it returned above, and _vm_status already refused its status).
    if atd and not dep:
        # An app in this state was deployed by something, and an undated deploy cannot be compared: the
        # convenient reading is "then it is not stale", which is how evidence from 2020 passed. --deploy
        # stamps deployed_at, so this instruction resolves it.
        out.append(f"{w} but infrastructure.json records no deployed_at, so nothing can tell whether this proof "
                   f"predates the build serving traffic. {redeploy}")
    elif atd and not _ts(dep):
        # A bare date or an offset-less time is refused here as well as by the schema pattern (mold_v1-048):
        # _ts used to read "2026-09-06T00:00:00" as midnight UTC and pass it, so the reader's guarantee was
        # narrower than the schema's — a state file that skipped the schema check validated on a guess.
        out.append(f"{w} but infrastructure.deployed_at is {dep[:60]!r}, which is not {TS_FORM}, so nothing can "
                   f"order this proof against the deploy to the hour it happened. {redeploy}")
    # Both are instants now (infrastructure.schema.json: deployed_at is a date-time, written from the same
    # UTC clock as rls_verified.at), so this is the exact comparison. It used to be by calendar day, and
    # a redeploy hours after a measurement read fresh; a measurement even one second before the deploy
    # is about the build that was replaced.
    elif atd and atd < _ts(dep):
        out.append(f"{w} but the evidence was measured {at} and this app was deployed {dep} — that proof is about "
                   f"the build before the one serving traffic. {fix}")
    if atd and snap:
        sd = _ts(snap)
        if not sd:
            out.append(f"{w} but datastores.postgres.snapshot.taken_at is {snap[:60]!r}, which is not {TS_FORM}, so "
                       f"nothing can tell whether the restore came after the proof. {fix}")
        elif atd < sd:
            out.append(f"{w} but the evidence was measured {at} and the database was restored from a snapshot taken "
                       f"{snap} — a restore drops every policy the proof measured. {fix}")
    return out

LANE_FIX = "Fix that file, then re-run: python3 .claude/scripts/factory.py validate"
def _lane_specs():
    """Every molds/<mold>/testing/<lane>/lane.json against that mold's lane.schema.json.

    lanes.py validates the declaration too, but only for the five lanes it knows and only at the moment
    someone runs them, exiting 2 — so a lane.json in the wrong folder, a sixth lane folder, or a typo'd
    key sat in the repo looking healthy until a run stopped dead on it. Same _check as every other
    schema in the factory: the schema uses $ref, which is why _check learned to resolve one."""
    errs = []; md = os.path.join(ROOT, "molds")
    for mold in sorted(os.listdir(md) if os.path.isdir(md) else []):
        tdir = os.path.join(md, mold, "testing")
        if not os.path.isdir(tdir): continue
        # A mold may carry its own lane.schema.json; mold_v1's is the fallback, exactly as lanes.py picks it.
        sp = next((x for x in (os.path.join(tdir, "lane.schema.json"),
                               os.path.join(md, "mold_v1", "testing", "lane.schema.json")) if os.path.exists(x)), None)
        for lane in sorted(os.listdir(tdir)):
            f = os.path.join(tdir, lane, "lane.json")
            if not os.path.isfile(f): continue            # no lane.json is legal: that lane is `skipped`, never `pass`
            rel = os.path.relpath(f, ROOT)
            try: spec = load(f)
            except Exception as x: errs.append(f"{rel}: not valid JSON ({x}). {LANE_FIX}"); continue
            if not sp:
                errs.append(f"{rel}: there is no molds/{mold}/testing/lane.schema.json (nor the mold_v1 fallback) "
                            f"to check it against, so nothing knows what this lane declares. Restore that schema, "
                            f"then re-run: python3 .claude/scripts/factory.py validate"); continue
            sch = load(sp); se = _check(spec, sch, rel, sch)
            # One instruction after the machine detail, never a bare type error on its own (HARD RULE 4).
            if se: errs += se + [f"{rel} does not match {os.path.relpath(sp, ROOT)}; the {len(se)} line(s) above "
                                 f"name the key. {LANE_FIX}"]
            if spec.get("lane") != lane:
                errs.append(f"{rel}: declares lane {spec.get('lane')!r} but sits in the {lane}/ folder — lanes.py "
                            f"reads the folder, so this declaration would never run. {LANE_FIX}")
            names = [c.get("name") for c in spec.get("checks", []) if isinstance(c, dict)]
            dup = sorted({str(n) for n in names if names.count(n) > 1})
            if dup: errs.append(f"{rel}: two checks are both named {', '.join(dup)} — one report row would hide "
                                f"the other's result. {LANE_FIX}")
    return errs

def _operator_identity(app_id, docs):
    """workspace.operator_self names who the app was stamped for. Its pre-rename spelling, where this machine names one
    (lib/legacy.py), is still accepted, so the schema requires neither and this requires exactly one of the two."""
    ws = (docs.get("application") or {}).get("workspace")
    if not isinstance(ws, dict): return []
    have = [k for k in legacy.spellings("operator_self") if k in ws]
    if not have: return [f"{app_id}/application.json.workspace: missing operator_self"]
    if len(have) == 2: return [f"{app_id}/application.json.workspace: carries both operator_self and its pre-rename spelling {have[1]}; keep operator_self only"]
    return []
def _current_names(name, doc):
    """A copy of one state file with this machine's pre-rename spellings (lib/legacy.py) under their current names, so
    the schema, which knows only the current ones, judges what the readers read."""
    if not isinstance(doc, dict) or not legacy.old_name("operator_self") and not legacy.old_name("live_source_agent"): return doc
    doc = json.loads(json.dumps(doc))
    ws = doc.get("workspace") if name == "application" else None
    old = legacy.has_old(ws, "operator_self")
    if old and "operator_self" not in ws: ws["operator_self"] = ws.pop(old)
    for k in (("postgres", "blob") if name == "datastores" else ()):
        snap = (doc.get(k) or {}).get("snapshot") if isinstance(doc.get(k), dict) else None
        if isinstance(snap, dict) and legacy.is_value(snap.get("source"), "live_source_agent"): snap["source"] = "live_source_agent"
    return doc
def _repository(app_id, docs):
    """What the schema cannot say about infrastructure.repository (mold_v1-177). It is optional and absent unless the
    operator asked for a repository; when present it is a note of WHERE, never a credential, and it must be the one
    address repo.py pushes to."""
    rec = (docs.get("infrastructure") or {}).get("repository")
    if not isinstance(rec, dict): return []           # absent is the normal case; a wrong type is a schema error
    f = f"{app_id}/infrastructure.json"; fix = f"state/application/{app_id}/infrastructure.json"; out = []
    undo = f"python3 .claude/scripts/repo.py {app_id} unlink"
    want = f"https://{rec.get('host')}/{rec.get('owner')}/{rec.get('name')}"
    if rec.get("url") != want:
        out.append(f"{f}: repository.url is {str(rec.get('url'))[:80]!r} but host, owner and name say {want!r}; repo.py pushes to the "
                   f"address built from those three, so the two must agree — correct the url in {fix}, or forget the link: {undo}")
    if rec.get("provider") == "github" and rec.get("host") != "github.com":
        out.append(f"{f}: repository.provider is 'github' but host is {rec.get('host')!r}; the one shared GitHub sign-in is for "
                   f"github.com — set host to \"github.com\" in {fix}, or use provider \"gitlab\" for a company's own server")
    for k, v in rec.items():
        if isinstance(v, str) and KEY_MATERIAL.search(v):
            out.append(f"{f}: repository.{k} looks like a key, a token or an address with a password in it; this object records where "
                       f"the repository is and nothing else — remove it from {fix} and treat the value as exposed")
    if rec.get("auto_push") is True and not rec.get("last_commit"):
        out.append(f"{f}: repository.auto_push is true but nothing was ever pushed (no last_commit), so a deploy would be the first "
                   f"thing to write to it — set auto_push to false in {fix}, then: python3 .claude/scripts/repo.py {app_id} push")
    return out
def _repositories(apps):
    """One repository per application: two apps recording the same one would overwrite each other's code on every push."""
    seen = {}; out = []
    for app_id in sorted(apps):
        rec = (apps[app_id].get("infrastructure") or {}).get("repository")
        if not isinstance(rec, dict): continue
        k = tuple(str(rec.get(x, "")).lower() for x in ("host", "owner", "name"))
        if k in seen:
            out.append(f"{app_id}/infrastructure.json: repository {'/'.join(k)} is also {seen[k]}'s; each application has its own — "
                       f"forget this one (python3 .claude/scripts/repo.py {app_id} unlink) and publish under another name")
        else: seen[k] = app_id
    return out
def _agent_keys(app_id, docs):
    """Which subagents exist differs per application (its mold plus its packs), so the schema only checks the
    key's shape. A key is real only if the app's mold, or one of its packs, has agent/subagents/<key>/agent.ts;
    and every pack the app names must exist."""
    app = docs.get("application") or {}
    mold = app.get("mold_id"); base = os.path.join(ROOT, "molds", str(mold), "codebase", "agent", "subagents")
    subs = (((app.get("surface") or {}).get("primary_context") or {}).get("instructions") or {}).get("subagents") or []
    errs = []; packs = app.get("packs") or []
    for p in packs:
        if not os.path.exists(os.path.join(ROOT, "packs", str(p), "pack.json")):
            errs.append(f"{app_id}/application.json: pack '{p}' does not exist (no packs/{p}/pack.json)")
    def has(k):
        return os.path.exists(os.path.join(base, k, "agent.ts")) or any(
            os.path.exists(os.path.join(ROOT, "packs", str(p), "files", "agent", "subagents", k, "agent.ts")) for p in packs)
    for s in subs:
        k = s.get("agent_key") if isinstance(s, dict) else None
        if k and not has(k):
            errs.append(f"{app_id}/application.json: subagent '{k}' exists neither in {mold} nor in this application's packs "
                        f"({', '.join(packs) or 'none'}), so its instructions would reach nothing")
    return errs
def _library(app_id, docs):
    """The starter library choice (library.py): "listed" has no equivalent in the mold any more, and the schema's own
    "not one of" does not say what to write instead."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path: sys.path.insert(0, here)
    import library
    return library.problems(app_id, docs.get("application") or {})
def _asr(app_id, docs):
    """The speech-model choice (lib/asr.py): a language the model cannot take, and a choice the app's mold cannot carry
    (it would run the mold's own model while state says another)."""
    a = docs.get("application") or {}
    if not isinstance(a, dict) or not isinstance(a.get("asr"), dict): return []
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib")
    if here not in sys.path: sys.path.insert(0, here)
    import asr
    return asr.problems(app_id, a, os.path.join(ROOT, "molds", str(a.get("mold_id") or ""), "codebase"), ROOT)
def _app_profile(app_id, docs, brief_root=None, answers=None):
    """The app's own profile settings (application.json `profile`, mold_v0-090; lib/app_profile.py): only fields its mold
    lets an app set (molds/<mold>/branding/rules.json profile.app_settable), never a brand word, host_packs,
    source_offer.app, billing or entitlements, and each value checked as the mold's own build checks it (limits: known
    names, positive numbers; member_keys: true or false; source_offer.upstreams: the app's own pack ids, licensor_owned)."""
    a = docs.get("application") or {}
    if not isinstance(a, dict): return []
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib")
    if here not in sys.path: sys.path.insert(0, here)
    import app_profile
    errs = [f"{app_id}/application.json: {e}" for e in app_profile.problems(a.get("profile"), a.get("mold_id"), ROOT,
            packs=a.get("packs") if isinstance(a.get("packs"), list) else None)] if "profile" in a else []
    if app_profile.spec(a.get("mold_id"), ROOT) is None: return errs   # a mold that takes none: nothing to compare with a brief
    # The brief is where they are set (intake writes them from it): a value edited in state alone is a value the operator
    # never wrote down, so it is refused until intake is re-run on the brief.
    bp = os.path.join(brief_root or ROOT, a["brief"]) if isinstance(a.get("brief"), str) and not os.path.isabs(a["brief"]) and ".." not in a["brief"].split("/") else None
    if not errs and bp and os.path.isfile(bp):
        want, perrs, _ = app_profile.from_brief(open(bp, encoding="utf-8", errors="replace").read())
        # The sender may also be an intake answer (mold_v0-101: asked when the machine has no notify_domain and the brief
        # names none), recorded in the app's answers.json beside its state.
        if answers is None:
            ap = os.path.join(ROOT, "state", "application", str(app_id), "answers.json")
            try: answers = json.load(open(ap)) if os.path.isfile(ap) else {}
            except (OSError, ValueError): answers = {}
        said = str((answers or {}).get("email_from_address") or "").strip()
        if not perrs and said and not (want or {}).get("email_from_address") and (a.get("profile") or {}).get("email_from_address") == said:
            want = dict(want or {}, email_from_address=said)
        # On-premises runners (mold_v0-230): a description that mentions on-prem is asked (intake's prose.onprem), and a yes
        # turns them on as the brief's `onprem_runners = true` would.
        if not perrs and str((answers or {}).get("prose.onprem") or "").strip().lower() in ("yes", "y", "true") \
                and "onprem_runners" not in (want or {}) and (a.get("profile") or {}).get("onprem_runners") is True:
            want = dict(want or {}, onprem_runners=True)
        # The legal pages (mold_v0-109): the company may be an intake answer (answers.json, as the sender), and intake dates
        # a brief's legal lines that name no effective_date (the date first recorded for that company and address).
        have = (a.get("profile") or {}).get("legal")
        if not perrs and isinstance(have, dict):
            bl = (want or {}).get("legal")
            if bl is None and (answers or {}).get("legal") == have: want = dict(want or {}, legal=have)
            elif isinstance(bl, dict) and "effective_date" not in bl and dict(bl, effective_date=have.get("effective_date")) == have: want = dict(want, legal=have)
        if not perrs and want != (a.get("profile") or None):
            errs.append(f"{app_id}/application.json: profile ({app_profile.describe(a.get('profile'))}) is not what its brief {a['brief']} says "
                        f"({app_profile.describe(want)}); the brief is where profile settings are set: re-run intake on it")
    return errs
def _branding(app_id, docs):
    """surface.branding (mold_v0-150): a brand names the product, unless the block holds only the brand's own share image
    (`branding.py <app> share-image`, mold_v0-093), which changes nothing else: the app keeps the names its host pack or
    mold gives it. The schema cannot say "product_name unless share_image alone", so it is said here."""
    b = ((docs.get("application") or {}).get("surface") or {}).get("branding")
    if not isinstance(b, dict) or b.get("product_name"): return []
    if not b: return [f"{app_id}/application.json: surface.branding is empty: remove it, or set a brand with branding.py {app_id} set --name ..."]
    other = sorted(k for k in b if k != "share_image")
    if other: return [f"{app_id}/application.json: surface.branding: missing product_name ({', '.join(other)} need a brand name; "
                      f"a block without one may hold only share_image): branding.py {app_id} set --name ..."]
    return []

def _single_service(app_id, docs):
    """A single-service mold (molds/<mold_id>/mold.json, today mold_v0) and the compose_remote target it alone may use
    (mold_v0-028): its targets, its fixed install path and compose project, its database on the compose network, and
    production_url only once a deploy recorded it (lib/single_service.py problems)."""
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib")
    if here not in sys.path: sys.path.insert(0, here)
    import single_service
    return single_service.problems(app_id, docs, ROOT)
def _app_errors(app, adir):
    """(errors, docs) for one application directory: the four files against their schemas, then every rule the
    schemas cannot express. One function for state/application/<app_id>/ and for a fixture named with --app-dir."""
    errs = []; docs = {}; sdir = os.path.join(ST, "application", "app_id")
    for name in ["application","infrastructure","datastores","datainfra"]:
        f = os.path.join(adir, f"{name}.json")
        if os.path.exists(f):
            docs[name] = load(f); errs += _check(_current_names(name, docs[name]), load(os.path.join(sdir, f"{name}.schema.json")), f"{app}/{name}.json")
        else: errs.append(f"{app}: missing {name}.json")
    errs += (_vm_status(app, docs) + _vm_url(app, docs) + _target_objects(app, docs) + _vm_remote(app, docs) + _rls_claim(app, docs)
             + _agent_keys(app, docs) + _operator_identity(app, docs) + _repository(app, docs) + _library(app, docs) + _asr(app, docs)
             + _single_service(app, docs) + _app_profile(app, docs) + _branding(app, docs) + _spec_fields(app, docs))
    return errs, docs
def _spec_fields(app_id, docs):
    """mold_v0-228: the app spec's kind, run_keys and developer_surface as application.json records them (all optional:
    an app minted before them has none): a known kind, run keys only on a mold with job runs, a developer surface only
    and always with kind embedded, in the spec schema's shape (lib/spec_fields.py problems)."""
    a = docs.get("application") or {}
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib")
    if here not in sys.path: sys.path.insert(0, here)
    import spec_fields
    return [f"{app_id}/application.json: {e}" for e in spec_fields.problems(a, a.get("mold_id"), ROOT)]
def _spec_schemas():
    """mold_v0-190: the app-spec schemas are generated from the molds and the factory's schemas; a stale one is a finding."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path: sys.path.insert(0, here)
    import app_spec
    return app_spec.stale(ROOT)
def cmd_spec(a):
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path: sys.path.insert(0, here)
    import app_spec
    if not a or a[0] not in ("check", "generate", "apps"): sys.exit(__doc__)
    sys.exit(app_spec.main(a))
def cmd_validate(a):
    if "--app-dir" in a:
        d = os.path.abspath(a[a.index("--app-dir") + 1]) if a.index("--app-dir") + 1 < len(a) else sys.exit(__doc__)
        if not os.path.isdir(d): sys.exit(f"{d} is not a directory, so there is no application there to check.")
        errs, _ = _app_errors(os.path.basename(d.rstrip("/")), d)
        for e in errs: print(e)
        print("ok" if not errs else f"{len(errs)} problem(s)"); sys.exit(1 if errs else 0)
    errs = []
    fs = load(os.path.join(ST,"factory.schema.json")); fj = load(os.path.join(ST,"factory.json"))
    errs += _check(fj, fs, "factory.json", fs)
    if any(not isinstance(m, dict) or "mold_id" not in m for m in fj.get("molds", [])):
        # Every audit below walks the mold list. A mold entry with no mold_id used to reach it and raise
        # a KeyError mid-run: a traceback instead of a finding (HARD RULE 4). Report and stop here.
        for e in errs: print(e)
        sys.exit(f"{len(errs)} problem(s). Fix state/factory.json first: every entry under \"molds\" needs a "
                 f"\"mold_id\" before the rest of the factory can be checked.")
    ps = load(os.path.join(ST,"products.schema.json"))["properties"]["products"]["items"]
    for p in products()["products"]: errs += _check(p, ps, f"products.json[{p.get('product_id')}]")
    tsch = load(os.path.join(ST,"tasks.schema.json")); idx = all_tasks()
    for m in molds():
        for t in read_tasks(m):
            errs += _check(t, tsch, t.get("task_id","?"))
            for d in t.get("depends_on", []):
                if d not in idx: errs.append(f"{t['task_id']}: depends on unknown {d}")
    appdir = os.path.join(ST,"application"); apps = {}
    for app in os.listdir(appdir):
        if app=="app_id": continue
        e, apps[app] = _app_errors(app, os.path.join(appdir, app))
        errs += e
    errs += _vm_remote_hosts(apps)
    errs += _repositories(apps)
    errs += _lane_specs()
    errs += _spec_schemas()
    errs += _leaks()
    errs += _selftest_skips()
    for e in errs: print(e)
    print("ok" if not errs else f"{len(errs)} problem(s)"); sys.exit(1 if errs else 0)

def _leaks():
    """mold_v0-198: this machine's private values (state/factory.local.json, state/leak-denylist.txt, its application
    ids) in any tracked file, by .claude/scripts/leakcheck.py. A finding names `local value #n`, never the value; a
    machine with no local values has nothing to look for."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import leakcheck
    return leakcheck.validate_errors(ROOT)

# ---- doctor: is this machine ready to run the factory? ------------------------------------------------------------
PLACEHOLDER = re.compile(r"your-|yourcompany|you@|example\.com$|^<|^$", re.I)
def _run(argv, timeout=30):
    import subprocess
    try: r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, cwd=ROOT)
    except FileNotFoundError: return None
    except Exception as e: return type("R", (), {"returncode": 1, "stdout": "", "stderr": str(e)})()
    return r
def doctor_items():
    """[{name, ok, kind: tool|login|value|mold|disk, fix}] — every check, in the order a person would fix them."""
    import shutil
    items = []
    def add(name, ok, kind, fix=""): items.append({"name": name, "ok": bool(ok), "kind": kind, "fix": "" if ok else fix})
    v = sys.version_info
    add(f"python {v.major}.{v.minor}", v >= (3, 10), "tool", "Install Python 3.10 or later (Ubuntu: sudo apt install python3).")
    r = _run(["node", "--version"])
    nv = (r.stdout.strip() if r and r.returncode == 0 else "")
    add(f"node {nv or 'not installed'} (24 wanted)", nv.startswith("v24."), "tool",
        "Install Node.js 24: curl -fsSL https://deb.nodesource.com/setup_24.x | sudo -E bash - && sudo apt-get install -y nodejs")
    for tool, fix in (("git", "Install git: sudo apt install git"),
                      ("gh", "Install the GitHub CLI: https://cli.github.com (Ubuntu: sudo apt install gh)"),
                      ("vercel", "Install the Vercel CLI: npm i -g vercel")):
        add(f"{tool} installed", shutil.which(tool), "tool", fix)
    if shutil.which("gh"):
        r = _run(["gh", "auth", "status"])
        add("gh signed in", r and r.returncode == 0, "login",
            "The operator signs in to GitHub once, in a terminal on this machine: gh auth login (choose GitHub.com, then 'Login with a web browser'; it shows a code to type at https://github.com/login/device).")
    if shutil.which("vercel"):
        r = _run(["vercel", "whoami"], timeout=60)
        add("vercel signed in" + (f" ({r.stdout.strip().splitlines()[-1]})" if r and r.returncode == 0 and r.stdout.strip() else ""),
            r and r.returncode == 0, "login",
            "The operator signs in to Vercel once, in a terminal on this machine: vercel login (it prints a link to open and confirm).")
    loc = os.environ.get("FACTORY_LOCAL") or os.path.join(ST, "factory.local.json")
    rel = os.path.relpath(loc, ROOT) if loc.startswith(ROOT) else loc
    if not os.path.exists(loc):
        add(f"{rel} present", False, "value", f"Copy state/factory.local.example.json to {rel} and fill in the operator's own email, "
            f"sending domain, Vercel team and each mold's source address (the operator knows them; the file is never committed).")
    else:
        try: L = load(loc)
        except ValueError as e: L = None; add(f"{rel} readable", False, "value", f"{rel} is not valid JSON ({e}); fix it.")
        if L is not None:
            d = L.get("defaults") or {}
            want = {"defaults.operator_email": d.get("operator_email"), "defaults.notify_domain": d.get("notify_domain"),
                    "defaults.vercel_team": d.get("vercel_team")}
            for m in [m for m in load(os.path.join(ST, "factory.json"))["molds"] if m.get("status") == "active" and not _in_tree(m["mold_id"])]:
                want[f"mold_sources.{m['mold_id']}"] = (L.get("mold_sources") or {}).get(m["mold_id"])   # an in-tree mold has no source
            blank = [k for k, x in want.items() if not isinstance(x, str) or PLACEHOLDER.search(x.strip())]
            add(f"{rel} filled", not blank, "value", f"{rel} still lacks the operator's own value for {', '.join(blank)} "
                f"(state/factory.local.example.json shows each one). Ask the operator for them, one at a time.")
    if os.path.isdir(os.path.join(ROOT, ".git")):   # mold_v0-198: this machine's private values never reach a commit or a push
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import leakcheck
        add("leak check hooks installed (pre-commit, commit-msg, pre-push)", leakcheck.hook_installed(ROOT), "tool",
            "Install them once in this checkout: python3 .claude/scripts/leakcheck.py install-hook")
    add("state/products.json present", os.path.exists(os.path.join(ST, "products.json")), "value",
        "This machine's product records are its own (never committed). On a new factory machine: "
        "cp state/products.example.json state/products.json, then define the products there (docs/PRODUCTS.md).")
    for m in [m for m in load(os.path.join(ST, "factory.json"))["molds"] if m.get("status") == "active" or _in_tree(m["mold_id"])]:
        mid = m["mold_id"]; cb = os.path.join(ROOT, "molds", mid, "codebase")
        if _in_tree(mid):
            # authored in this repository (lib/intree.py, mold_v0-040): nothing to fetch or compare; it comes with the checkout
            here = os.path.isdir(cb) and bool(os.listdir(cb))
            add(f"{mid} in-tree (authored in this repository)", here, "mold",
                f"molds/{mid}/codebase is missing from this checkout: git checkout -- molds/{mid}/codebase (or pull). mold.py never fetches an in-tree mold.")
            continue
        if not os.path.isdir(cb) or not os.listdir(cb):
            add(f"{mid} fetched", False, "mold", f"Fetch it: python3 .claude/scripts/mold.py fetch {mid}"); continue
        if services.REHEARSAL:
            add(f"{mid} fetched (rehearsal mold)", True, "mold"); continue
        # Its private paths (molds/<mid>/mold.json, lib/mold_private.py): never tracked, so a pull that untracks them or a
        # fresh clone leaves them absent; the migration chain needs every one on disk (the originals, or the neutral
        # replacements on a machine without the source).
        import mold_private
        try: _priv = mold_private.private_paths(ROOT, mid); _absent = [p for p, st in mold_private.states(ROOT, mid) if st == "absent"]
        except mold_private.Problem as e: _priv, _absent = [], []; add(f"{mid} mold.json readable", False, "mold", str(e))
        if _priv:
            from factory_local import mold_source
            add(f"{mid} private paths on disk ({len(_priv)}, never tracked)", not _absent, "mold",
                (f"{len(_absent)} absent. This machine has the source: python3 .claude/scripts/mold.py fetch {mid} puts the originals back."
                 if mold_source(mid, ST) else
                 f"{len(_absent)} absent. Put the neutral replacements in place: python3 .claude/scripts/mold.py public {mid}"))
        r = _run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "mold.py"), "check", mid], timeout=600)
        out = ((r.stdout or "") + (r.stderr or "")) if r else ""
        add(f"{mid} fetched and IDENTICAL to its pin", r and r.returncode == 0, "mold",
            (f"Put the pinned commit back: python3 .claude/scripts/mold.py fetch {mid}" if r and r.returncode == 1 else
             (out.strip().splitlines() or [f"python3 .claude/scripts/mold.py check {mid} could not run"])[-1][:300]))
    du = shutil.disk_usage(ROOT); free = du.free // (1024 ** 3)
    add(f"disk: {free} GB free", free >= 5, "disk", f"Only {free} GB is free on this machine's disk; a deploy needs about 5 GB. "
        f"Remove old build copies (rm -rf build/*) or ask the operator for a bigger disk.")
    return items
def _in_tree(mold_id):
    """lib/intree.py: True for a mold authored in this repository; an unreadable mold.json counts as in-tree here, so
    doctor never sends anyone to fetch over it (mold.py itself refuses and says why)."""
    import intree
    try: return intree.is_in_tree(mold_id, ROOT)
    except intree.Unreadable: return True
def cmd_doctor(a):
    as_json = "--json" in a
    items = doctor_items()
    human = [i for i in items if not i["ok"] and i["kind"] in ("login", "value")]
    bad = [i for i in items if not i["ok"]]
    needs = [{"kind": "login" if i["kind"] == "login" else "approval", "name": i["name"], "how": i["fix"]} for i in human]
    status = "needs_human" if human else "failed" if bad else "done"
    summary = ("This machine is ready." if not bad else
               f"{len(bad)} of {len(items)} checks need attention: " + "; ".join(i["name"] for i in bad) + ".")
    nxt = (human[0]["fix"] if human else bad[0]["fix"] if bad else "python3 .claude/scripts/mint.py list --json")
    res = AR.result(not bad, status, summary, nxt, needs, "", {"checks": items})
    if as_json: sys.exit(AR.emit(res))
    for i in items: print(f"  {'ok     ' if i['ok'] else 'MISSING'} {i['name']}" + ("" if i["ok"] else f"\n          fix: {i['fix']}"))
    print("\n" + summary + ("" if not bad else f"\nnext: {nxt}"))
    sys.exit(AR.exit_code(res))
def cmd_app_status(a):
    """factory.py status <app_id>: the latest deploy and lane run, the same as provision.py / lanes.py <app> status."""
    import runs
    app = a[0]; as_json = "--json" in a
    dep = runs.status(ROOT, "provision.py", app, "deploy", f"python3 .claude/scripts/provision.py {app} --deploy --background --json")
    ln = runs.status(ROOT, "lanes.py", app, "lanes", f"python3 .claude/scripts/lanes.py {app} --background --json")
    st = "running" if "running" in (dep["status"], ln["status"]) else "needs_human" if "needs_human" in (dep["status"], ln["status"]) \
         else "failed" if "failed" in (dep["status"], ln["status"]) else "done"
    res = AR.result(st in ("done", "running"), st, f"deploy: {dep['summary']} lanes: {ln['summary']}",
                    next((x["next"] for x in (dep, ln) if x["status"] == st and x["next"]), ""), dep["needs"] + ln["needs"], "",
                    {"deploy": dep, "lanes": ln})
    if as_json: sys.exit(AR.emit(res))
    print(f"{app}\n  deploy: {dep['summary']}\n  lanes:  {ln['summary']}" + (f"\nnext: {res['next']}" if res["next"] else ""))
    sys.exit(AR.exit_code(res))

# ---- the factory's own self-tests, on what the repository tracks (mold_v0-244) ------------------------------------
# intake.py --self-test and lib/brief_pack_selftest.py read this machine's own state (a deployed app, products.json,
# factory.local.json's sending domain), git-ignored since the open-source split: they passed here and failed on every
# fresh clone, and nothing ran them anywhere else, so nobody saw. `factory.py selftests` runs every self-test in a copy
# of what git would commit (tracked files and new ones it does not ignore; molds linked read-only), with no
# FACTORY_* variable, so a self-test that leans on this machine fails here first.
SELFTEST_TIMEOUT = 1200
# A self-test `selftests` does not run, and why (a tool or a server this run does not have). validate refuses an entry
# here that names no self-test, so the list cannot outlive what it excuses.
SELFTEST_SKIP = {}
# A self-test that needs a tool installed on this machine first: run when it is there, else listed as not run (with
# what to install), never failed for it. {name: (path under the repository root, what it is)}
SELFTEST_NEEDS = {"branding": ("molds/mold_v0/codebase/node_modules/.bin/tsx", "mold_v0's node_modules (npm ci in molds/mold_v0/codebase): its profile generator runs with tsx")}
def selftest_entries(scripts=None):
    """Every self-test entry point under .claude/scripts, in a stable order: [(name, argv after python3)], the name its
    path without .py. A script that takes --self-test (a top-level one, or a lib module that runs as __main__), and each
    lib/*_selftest.py that runs as __main__ (one that does not is run by its script's own --self-test)."""
    scripts = scripts or os.path.dirname(os.path.abspath(__file__))
    out = []
    for rel in sorted(os.listdir(scripts)) + sorted("lib/" + f for f in os.listdir(os.path.join(scripts, "lib"))):
        p = os.path.join(scripts, rel)
        if not rel.endswith(".py") or not os.path.isfile(p): continue
        src = open(p).read()
        if "/" in rel and "__main__" not in src: continue   # a lib module its script's own --self-test runs
        if rel.startswith("lib/") and not rel.endswith("_selftest.py") and os.path.isfile(p[:-3] + "_selftest.py") \
                and "__main__" in open(p[:-3] + "_selftest.py").read(): continue   # lib/x.py --self-test runs lib/x_selftest.py: once
        if rel.endswith("_selftest.py"): out.append((rel[:-3], [rel]))
        elif '"--self-test"' in src: out.append((rel[:-3], [rel, "--self-test"]))
    return out
def selftest_tree(dst):
    """A copy of what git would commit from this checkout (tracked files, and new ones it does not ignore), molds linked
    read-only; none of this machine's own state. Returns the list of copied paths."""
    import subprocess, shutil
    r = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True)
    if r.returncode: sys.exit(f"selftests: `git ls-files` failed here ({r.stderr.strip()}): it needs this repository's git checkout.")
    files = [f for f in r.stdout.split("\0") if f and not f.startswith("molds/") and os.path.lexists(os.path.join(ROOT, f))]
    for f in files:
        os.makedirs(os.path.dirname(os.path.join(dst, f)) or dst, exist_ok=True)
        src = os.path.join(ROOT, f)
        if os.path.islink(src): os.symlink(os.readlink(src), os.path.join(dst, f))
        else: shutil.copy2(src, os.path.join(dst, f))
    os.symlink(os.path.join(ROOT, "molds"), os.path.join(dst, "molds"))
    return files
def cmd_selftests(a):
    """factory.py selftests [--list] [--json] [-j N] [name ...]: run the factory's self-tests in a copy of what git would
    commit (selftest_tree), none of this machine's state. Exit 0 every one passed, 1 one failed."""
    import subprocess, tempfile, shutil, concurrent.futures
    as_json = "--json" in a; a = [x for x in a if x != "--json"]
    jobs = 2
    if "-j" in a:
        i = a.index("-j"); jobs = int(a[i + 1]) if i + 1 < len(a) and a[i + 1].isdigit() else sys.exit(__doc__); del a[i:i + 2]
    entries = selftest_entries()
    if "--list" in a:
        for nm, argv in entries: print(f"{nm:24} python3 .claude/scripts/{' '.join(argv)}" + (f"   (skipped: {SELFTEST_SKIP[nm]})" if nm in SELFTEST_SKIP else "")
                                       + (f"   (needs {SELFTEST_NEEDS[nm][1]})" if nm in SELFTEST_NEEDS else ""))
        return
    names = {nm for nm, _ in entries}
    if [x for x in a if x not in names]: sys.exit(f"no self-test named {', '.join(x for x in a if x not in names)}; `factory.py selftests --list` names them")
    run = [(nm, argv) for nm, argv in entries if (nm in a if a else nm not in SELFTEST_SKIP)]
    unmet = {nm: SELFTEST_NEEDS[nm][1] for nm, _ in run if nm in SELFTEST_NEEDS and not os.path.exists(os.path.join(ROOT, SELFTEST_NEEDS[nm][0]))}
    run = [e for e in run if e[0] not in unmet]
    for nm, what in unmet.items():
        if not as_json: print(f"skip  {nm:24}       needs {what}", flush=True)
    T = tempfile.mkdtemp(prefix="factory-selftests-")
    try:
        selftest_tree(T)
        env = {k: v for k, v in os.environ.items() if not k.startswith("FACTORY_") and k not in ("INTAKE_SELFTEST_APP",)}
        def one(e):
            nm, argv = e; t0 = datetime.datetime.now()
            try:
                r = subprocess.run([sys.executable, os.path.join(T, ".claude", "scripts", argv[0]), *argv[1:]], cwd=T, env=env,
                                   capture_output=True, text=True, timeout=SELFTEST_TIMEOUT)
                rc, out = r.returncode, (r.stdout + r.stderr).strip()
            except subprocess.TimeoutExpired: rc, out = 1, f"did not finish within {SELFTEST_TIMEOUT} s"
            secs = int((datetime.datetime.now() - t0).total_seconds())
            if not as_json: print(f"{'pass' if rc == 0 else 'FAIL'}  {nm:24} {secs:4d}s" + ("" if rc == 0 else "\n      " + out[-1500:].replace("\n", "\n      ")), flush=True)
            return {"name": nm, "ok": rc == 0, "seconds": secs, "tail": out[-1500:]}
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, jobs)) as ex: res = list(ex.map(one, run))
    finally:
        shutil.rmtree(T, ignore_errors=True)
    bad = [x["name"] for x in res if not x["ok"]]
    summary = f"{len(res) - len(bad)} of {len(res)} self-tests passed on a copy of what git would commit" + (f"; failed: {', '.join(bad)}" if bad else "") \
        + (f"; not run: {', '.join(sorted(set(SELFTEST_SKIP) - set(a) | set(unmet)))}" if (SELFTEST_SKIP and not a) or unmet else "")
    if as_json: sys.exit(AR.emit(AR.result(not bad, "failed" if bad else "done", summary, "fix the failed self-tests" if bad else "", [], "",
                                           {"results": res, "not_run": {**{k: v for k, v in SELFTEST_SKIP.items() if not a}, **unmet}})))
    print(summary); sys.exit(1 if bad else 0)
def _selftest_skips():
    """validate: every SELFTEST_SKIP and SELFTEST_NEEDS entry names a self-test there is; a skip gives its reason (mold_v0-244)."""
    names = {nm for nm, _ in selftest_entries()}
    return [f"factory.py {lst} names {nm!r}, which is no self-test under .claude/scripts (`factory.py selftests --list`): drop it"
            for lst, d in (("SELFTEST_SKIP", SELFTEST_SKIP), ("SELFTEST_NEEDS", SELFTEST_NEEDS)) for nm in d if nm not in names] + \
           [f"factory.py SELFTEST_SKIP {nm!r} gives no reason" for nm, why in SELFTEST_SKIP.items() if not str(why).strip()]

def self_test():
    import tempfile, shutil, subprocess, io, contextlib
    checks = []
    def ok(c, what): checks.append(what); assert c, what
    here = os.path.dirname(os.path.abspath(__file__))
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(os.path.join(t, ".claude")); shutil.copytree(here, os.path.join(t, ".claude", "scripts"), ignore=shutil.ignore_patterns("__pycache__", "fixtures"))
        os.makedirs(os.path.join(t, "state", "tasks")); os.makedirs(os.path.join(t, "bin"))
        json.dump({"molds": [{"mold_id": "m1", "status": "active"}]}, open(os.path.join(t, "state", "factory.json"), "w"))
        json.dump({"products": [{"product_id": "p", "mold_id": "m1", "stage": "defined"}]}, open(os.path.join(t, "state", "products.json"), "w"))
        with open(os.path.join(t, "state", "tasks", "m1.jsonl"), "w") as f:
            for tid, st, pri, dep in (("m1-001", "todo", 1, ["m1-003"]), ("m1-002", "todo", 2, []), ("m1-003", "in_progress", 1, [])):
                f.write(json.dumps({"task_id": tid, "mold_id": "m1", "title": f"task {tid}", "status": st, "priority": pri, "owner": "x", "type": "build", "depends_on": dep}) + "\n")
        F = os.path.join(t, ".claude", "scripts", "factory.py")
        for n, body in (("node", "echo v24.1.0"), ("gh", "[ \"$1\" = auth ] && exit 1; exit 0"), ("vercel", "echo team-x")):
            open(os.path.join(t, "bin", n), "w").write(f"#!/bin/sh\n{body}\n"); os.chmod(os.path.join(t, "bin", n), 0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith("FACTORY_")}
        env["PATH"] = os.path.join(t, "bin") + os.pathsep + env.get("PATH", "")
        r = subprocess.run([sys.executable, F, "next", "m1", "--json"], capture_output=True, text=True, env=env)
        d = json.loads(r.stdout)
        ok(r.returncode == 0 and d["details"]["task"]["task_id"] == "m1-002" and d["status"] == "done" and set(d) == {"ok", "status", "summary", "next", "needs", "log", "details"},
           "next --json: the unblocked task (m1-001 waits on m1-003), in the one result shape")
        r = subprocess.run([sys.executable, F, "next", "m1"], capture_output=True, text=True, env=env)
        ok(r.stdout.startswith("m1-002  task m1-002"), "next without --json prints as it always did")
        r = subprocess.run([sys.executable, F, "doctor", "--json"], capture_output=True, text=True, env=env)
        d = json.loads(r.stdout); names = {i["name"]: i for i in d["details"]["checks"]}
        ok(r.returncode == 3 and d["status"] == "needs_human", "doctor: a missing sign-in and a missing local file need the human: exit 3")
        ok(not names["gh signed in"]["ok"] and "gh auth login" in names["gh signed in"]["fix"] and names["vercel signed in (team-x)"]["ok"], "doctor: each sign-in passes or names the plain fix")
        ok(any(n["kind"] == "login" and n["name"] == "gh signed in" for n in d["needs"]) and names["node v24.1.0 (24 wanted)"]["ok"], "doctor: the sign-in is in needs; node 24 passes")
        ok(not names["state/factory.local.json present"]["ok"] and not names["m1 fetched"]["ok"] and "mold.py fetch m1" in names["m1 fetched"]["fix"], "doctor: no local file and no mold: both named with the fix")
        json.dump({"defaults": {"operator_email": "you@yourcompany.com", "notify_domain": "real.test", "vercel_team": "t"}, "mold_sources": {"m1": "https://git.test/m.git"}},
                  open(os.path.join(t, "state", "factory.local.json"), "w"))
        r = subprocess.run([sys.executable, F, "doctor", "--json"], capture_output=True, text=True, env=env)
        names = {i["name"]: i for i in json.loads(r.stdout)["details"]["checks"]}
        ok(not names["state/factory.local.json filled"]["ok"] and "defaults.operator_email" in names["state/factory.local.json filled"]["fix"], "doctor: a placeholder value left from the example is named")
        # mold_v0-040: an in-tree mold (any status) is reported as such: never "fetch it", never a mold_sources entry asked for
        json.dump({"molds": [{"mold_id": "m1", "status": "active"}, {"mold_id": "m0", "status": "wip"}, {"mold_id": "m2", "status": "active", "source": {"in_tree": True}}]},
                  open(os.path.join(t, "state", "factory.json"), "w"))
        os.makedirs(os.path.join(t, "molds", "m0", "codebase", "src")); open(os.path.join(t, "molds", "m0", "codebase", "src", "a.ts"), "w").write("a\n")
        json.dump({"mold_id": "m0", "source": {"in_tree": True, "since": "f" * 40}}, open(os.path.join(t, "molds", "m0", "mold.json"), "w"))
        r = subprocess.run([sys.executable, F, "doctor", "--json"], capture_output=True, text=True, env=env)
        names = {i["name"]: i for i in json.loads(r.stdout)["details"]["checks"]}
        ok(names["m0 in-tree (authored in this repository)"]["ok"] and not any(n.startswith("m0 fetched") for n in names)
           and not names["m2 in-tree (authored in this repository)"]["ok"] and "git checkout" in names["m2 in-tree (authored in this repository)"]["fix"]
           and "mold_sources.m2" not in names["state/factory.local.json filled"]["fix"] and "m1 fetched" in names,
           "doctor: an in-tree mold is present-or-not in the checkout, never fetched, never asked a source for; a sourced mold beside it unchanged")
        json.dump({"molds": [{"mold_id": "m1", "status": "active"}]}, open(os.path.join(t, "state", "factory.json"), "w"))
        r = subprocess.run([sys.executable, F, "status", "app1", "--json"], capture_output=True, text=True, env=env)
        d = json.loads(r.stdout)
        ok(r.returncode == 0 and "No deploy" in d["details"]["deploy"]["summary"] and "--background" in d["details"]["lanes"]["next"], "status <app>: nothing run yet says so, with the start commands")
        r = subprocess.run([sys.executable, F, "status"], capture_output=True, text=True, env=env)
        ok(r.returncode == 0 and r.stdout.startswith("mold "), "status with no app: the products table as before")
        # 16 writers at once (agents and the board's usage check): every add lands, each with its own number
        procs = [subprocess.Popen([sys.executable, F, "add", "m1", f"race {i}"], stdout=subprocess.DEVNULL, env=env) for i in range(16)]
        procs += [subprocess.Popen([sys.executable, F, "set", "m1-002", "owner", f"o{i}"], stdout=subprocess.DEVNULL, env=env) for i in range(4)]
        for p_ in procs: p_.wait()
        rows = [json.loads(l) for l in open(os.path.join(t, "state", "tasks", "m1.jsonl")) if l.strip()]
        ok(sorted(x["title"] for x in rows if x["title"].startswith("race ")) == sorted(f"race {i}" for i in range(16))
           and len({x["task_id"] for x in rows}) == len(rows) == 19, "concurrent add/set: no write is lost and no number is used twice")
    # mold_v0-150: a branding block may hold only the brand's own share image (the names stay the host pack's or mold's);
    # anything else in it needs a product name. The schema checks the image's shape.
    si = {"file": "brands/x/share-image.png", "sha256": "a" * 64}
    sch = load(os.path.join(ST, "application", "app_id", "application.schema.json"))["properties"]["surface"]["properties"]["branding"]
    ok(_branding("x", {"application": {"surface": {"branding": {"share_image": si}}}}) == [] and _check({"share_image": si}, sch, "b") == [],
       "validate: a branding block holding only share_image is valid (mold_v0-150)")
    ok(any("missing product_name" in e for e in _branding("x", {"application": {"surface": {"branding": {"share_image": si, "brand_color": "#123456"}}}})),
       "validate: any other branding field without a product name is refused")
    ok(_branding("x", {"application": {"surface": {"branding": {"product_name": "Acme", "share_image": si}}}}) == [] and _branding("x", {"application": {}}) == []
       and _branding("x", {"application": {"surface": {"branding": {}}}}), "validate: a named brand, or none, as before; an empty block is refused")
    ok(_check({"share_image": {"file": "/etc/x.png", "sha256": "z"}}, sch, "b") and _check({"share_image": {"file": "a.png"}}, sch, "b"),
       "validate: a share image's path, hash and both fields are checked by the schema")
    # mold_v0-028: compose_remote belongs to a single-service mold, and owns its object like every target
    cr = {"compose_remote": {"ssh_user": "root", "ssh_port": 22, "ssh_key_ref": "sf_x", "install_path": "/opt/software-factory/x", "compose": {"project": "sf-x", "file": "f"}}}
    ok(_single_service("x", {"application": {"mold_id": "mold_v1"}, "infrastructure": dict(cr, target="compose_remote")}),
       "validate: target compose_remote on a mold that is not single-service is refused")
    ok(_target_objects("x", {"infrastructure": dict(cr, target="compose_remote", vercel={"project": "p"})}),
       "validate: a compose_remote app carrying a vercel object is refused (one object per target)")
    ok(_single_service("x", {"application": {"mold_id": "mold_v0"}, "infrastructure": dict(cr, target="vm_remote")}),
       "validate: mold_v0 on a target its mold.json does not name is refused")
    # mold_v0-090: an app's own profile settings: only what its mold lets an app set, each checked as the mold's build checks it
    pa = lambda prof, mold="mold_v0": _app_profile("x", {"application": {"mold_id": mold, "profile": prof}})
    ok(pa({"limits": {"runs": {"budget_usd_max": 40, "kind_month_budget_usd": 500}, "plans": {"pro": {"mcp": {"per_key_per_minute": 600}}}}}) == [],
       "validate: a mold_v0 app's limits (known names, positive numbers, a plan's own) validate")
    for bad, why in (({"host_packs": ["x"]}, "host_packs"), ({"source_offer": {"app": "licensor_exception"}}, "source_offer"), ({"name": "X"}, "a brand word"),
                     ({"billing": {"enabled": True}}, "billing"), ({"entitlements": {}}, "entitlements"), ({"vault_key": "s3cret"}, "an unknown field (a secret)"),
                     ({"limits": {"runs": {"budget_usd_max": 0}}}, "a zero limit"), ({"limits": {"runs": {"budget_usd_max": "40"}}}, "a limit as text"),
                     ({"limits": {"runs": {"budget_usd_max": True}}}, "a limit as true"), ({"limits": {"runs": {"budget": 40}}}, "an unknown limit"),
                     ({"limits": {"cpu": {"x": 1}}}, "an unknown section"), ({"limits": {"plans": {"__proto__": {"runs": {"budget_usd_max": 9}}}}}, "a __proto__ plan"),
                     ({}, "an empty profile"), ([], "a list")):
        ok(pa(bad), f"validate: a profile with {why} is refused")
    ok(pa({"limits": {"runs": {"budget_usd_max": 40}}}, "mold_v1") and "takes no profile settings" in pa({"limits": {}}, "mold_v1")[0], "validate: a mold with no app_settable rules (mold_v1) takes no app profile")
    ok(_app_profile("x", {"application": {"mold_id": "mold_v0"}}) == [], "validate: no profile, nothing to say")
    ok(pa({"limits": {"runs": {"budget_usd_max": 201}}}) and "ceiling" in pa({"limits": {"plans": {"pro": {"runs": {"kind_month_budget_usd": 1e6}}}}})[0],
       "validate: a spending ceiling above the factory's (rules.json app_limits_max), a plan's own too, is refused")
    ok(pa({"limits": {"runs": {"live_per_workspace": 2.5}}}), "validate: a limit that counts things is a whole number")
    # mold_v0-099: member_keys and the app's part of source_offer (upstreams it owns), for its own packs only
    pk = lambda prof, packs=("example_app",): _app_profile("x", {"application": {"mold_id": "mold_v0", "packs": list(packs), "profile": prof}})
    ok(pk({"member_keys": False, "source_offer": {"upstreams": {"example_app": "licensor_owned"}}}) == [], "validate: member_keys false and an upstream the licensor owns validate")
    for bad, why in (({"member_keys": "false"}, "member_keys as text"), ({"source_offer": {"upstreams": {"other": "licensor_owned"}}}, "a pack the app does not have"),
                     ({"source_offer": {"upstreams": {"example_app": True}}}, "a value other than licensor_owned"), ({"source_offer": {"upstreams": {}}}, "no upstream named"),
                     ({"source_offer": {"app": "licensor_exception", "upstreams": {"example_app": "licensor_owned"}}}, "source_offer.app beside it")):
        ok(pk(bad), f"validate: a profile with {why} is refused")
    with tempfile.TemporaryDirectory() as bt:
        os.makedirs(os.path.join(bt, "briefs")); open(os.path.join(bt, "briefs", "b.md"), "w").write("## Budgets\nlimits.runs.budget_usd_max = 40\n")
        ab = lambda prof: _app_profile("x", {"application": {"mold_id": "mold_v0", "brief": "briefs/b.md", **({"profile": prof} if prof else {})}}, brief_root=bt)
        ok(ab({"limits": {"runs": {"budget_usd_max": 40}}}) == [] and ab({"limits": {"runs": {"budget_usd_max": 90}}}) and ab(None),
           "validate: state profile settings that are not what the brief says (a hand edit, or a brief changed without intake) are refused")
        # mold_v0-101: the sender and the notifications are profile settings too; the sender may come from an intake answer
        sx = {"limits": {"runs": {"budget_usd_max": 40}}, "email_from_address": "hello@brand.example.test"}
        aa = lambda prof, ans: _app_profile("x", {"application": {"mold_id": "mold_v0", "brief": "briefs/b.md", "profile": prof}}, brief_root=bt, answers=ans)
        ok(aa(sx, {"email_from_address": "hello@brand.example.test"}) == [] and aa(sx, {}) and aa(sx, {"email_from_address": "other@brand.example.test"}),
           "validate: a sender in state is accepted when intake recorded it as an answer, refused as a hand edit")
        ok(pa({"email_from_address": "hello@brand.example.test", "email": {"notifications": ["access_requests", "due_dates"]}}) == []
           and pa({"email": {"notifications": ["nope"]}}) and pa({"email_from_address": "nope"}), "validate: email settings are checked (known groups, one address)")
        open(os.path.join(bt, "briefs", "b.md"), "w").write("## Profile\nmember_keys = false\nsource_offer.upstreams.example_app = licensor_owned\n")
        own = {"member_keys": False, "source_offer": {"upstreams": {"example_app": "licensor_owned"}}}
        ok(ab(own) == [] and ab({"member_keys": False}), "validate: member_keys and source_offer.upstreams are read from the brief and must match it")
    # mold_v0-051: a single-service app's RLS claim is read against the product's own check, as lib/single_service.py records it
    ds = lambda ev: {"postgres": {"provider": "self_hosted", "rls": "fail_closed", **({"rls_verified": ev} if ev else {})}}
    good = {"at": "2026-10-21T10:00:00+00:00", "backend": "self_hosted", "mode": "fail_closed", "running_app": "enforced",
            "source": "check:rls (npm run check:rls, the product's own: catalog + live probe, rolled back), by provision.py --deploy-remote"}
    app0 = {"mold_id": "mold_v0", "status": "stamped"}
    inf0 = {"target": "compose_remote", "deployed_at": "2026-10-21T09:59:00+00:00", "compose_remote": {"production_url": "https://a.example.org"}}
    claim = lambda ev: _rls_claim("x", {"application": app0, "infrastructure": inf0, "datastores": ds(ev)})
    ok(claim(good) == [], "validate: a mold_v0 app with the product's own RLS check passed after its deploy validates")
    ok(claim(dict(good, running_app="unmeasured")), "  ...unmeasured on its own server (where the check runs with the serving image) is refused")
    ok(_rls_claim("x", {"application": app0, "infrastructure": {"target": "vercel", "deployed_at": inf0["deployed_at"], "vercel": {"api_url": "https://a-api.example.org"}},
                        "datastores": {"postgres": {"provider": "neon", "rls": "fail_closed", "rls_verified": dict(good, backend="neon", running_app="unmeasured")}}}) == [],
       "  ...on Vercel unmeasured (the function's own probe not run yet) is accepted, never turned into enforced")
    ok(claim(None) and "--verify-rls" in claim(None)[0], "validate: fail_closed with no evidence: refused, with --verify-rls")
    ok(claim(dict(good, mode="off", running_app="not_enforced", source=good["source"] + "; FAILED: x")), "validate: a failed check: refused")
    ok(claim(dict(good, source="provision.py --verify-rls (mold_v1)")), "validate: evidence that is not the product's own check: refused")
    ok(claim(dict(good, at="2026-10-21T09:00:00+00:00")), "validate: evidence older than the deploy: refused")
    ok(claim(dict(good, backend="neon")), "validate: evidence from another backend: refused")
    ok(_rls_claim("x", {"application": app0, "infrastructure": inf0, "datastores": {"postgres": {"provider": "self_hosted", "rls": "off"}}}) == [], "validate: rls off asks for nothing")
    ok(_rls_claim("x", {"application": app0, "infrastructure": {"target": "vercel", "deployed_at": inf0["deployed_at"]}, "datastores": ds(None)}) == [],
       "validate: an app never deployed on the target it has now (a switch) is asked for evidence by its first deploy there, not here")
    # mold_v0-356: a product is not released while a deployed app of it fails its AI readiness check (lib/ai_check.py gate)
    with tempfile.TemporaryDirectory() as t:
        here = os.path.dirname(os.path.abspath(__file__))
        os.makedirs(os.path.join(t, ".claude")); shutil.copytree(here, os.path.join(t, ".claude", "scripts"), ignore=shutil.ignore_patterns("__pycache__", "fixtures"))
        os.makedirs(os.path.join(t, "state", "tasks")); os.makedirs(os.path.join(t, "state", "application", "a1"))
        os.makedirs(os.path.join(t, "molds", "mv", "codebase", "src"))
        json.dump({"mold_id": "mv", "shape": "single_service", "ai_readiness": {"path": "/api/cron/ai-readiness"}}, open(os.path.join(t, "molds", "mv", "mold.json"), "w"))
        open(os.path.join(t, "molds", "mv", "codebase", "src", "http.ts"), "w").write('app.get("/api/cron/ai-readiness", h);\n')
        json.dump({"molds": [{"mold_id": "mv", "status": "active"}]}, open(os.path.join(t, "state", "factory.json"), "w"))
        json.dump({"products": [{"product_id": "q", "mold_id": "mv", "stage": "deployed", "app_ids": ["a1"]}]}, open(os.path.join(t, "state", "products.json"), "w"))
        json.dump({"app_id": "a1", "mold_id": "mv"}, open(os.path.join(t, "state", "application", "a1", "application.json"), "w"))
        dep = "2026-12-10T07:00:00+00:00"
        bad = {"at": "2026-12-10T07:05:00+00:00", "result": "not_ready", "ok": False, "deployed_at": dep, "said": "NOT READY: Ask AI: NOT WORKING"}
        json.dump({"target": "vercel", "deployed_at": dep, "ai_readiness": bad}, open(os.path.join(t, "state", "application", "a1", "infrastructure.json"), "w"))
        with open(os.path.join(t, "state", "tasks", "mv.jsonl"), "w") as f:
            for tid in ("mv-001", "mv-002"):
                f.write(json.dumps({"task_id": tid, "mold_id": "mv", "title": tid, "status": "todo", "priority": 1, "owner": "x", "type": "build", "depends_on": [],
                                    "product_id": "q", "advances_stage": "released"}) + "\n")
        F = os.path.join(t, ".claude", "scripts", "factory.py")
        env = {k: v for k, v in os.environ.items() if not k.startswith("FACTORY_")}
        stage = lambda: json.load(open(os.path.join(t, "state", "products.json")))["products"][0]["stage"]
        subprocess.run([sys.executable, F, "close", "mv-001", "x"], capture_output=True, text=True, env=env)
        r = subprocess.run([sys.executable, F, "close", "mv-002", "x"], capture_output=True, text=True, env=env)
        ok(stage() == "deployed" and "stage released waits on the AI readiness check: a1: AI readiness failed" in r.stdout and "--check-ai" in r.stdout,
           f"close: every released task done, but an app fails its AI readiness check: the product stays deployed, saying why: {r.stdout[-300:]} {r.stderr[-300:]}")
        json.dump({"target": "vercel", "deployed_at": dep, "ai_readiness": dict(bad, result="ready", ok=True, said="every AI feature on works")},
                  open(os.path.join(t, "state", "application", "a1", "infrastructure.json"), "w"))
        r = subprocess.run([sys.executable, F, "close", "mv-002", "x"], capture_output=True, text=True, env=env)
        ok(stage() == "released" and "q -> released" in r.stdout, f"close: once the check passed after the deploy, the product is released: {r.stdout[-300:]} {r.stderr[-300:]}")
    # mold_v0-244: `selftests` finds every self-test itself, so a new one is run without being listed anywhere
    es = dict(selftest_entries())
    ok(es.get("intake") == ["intake.py", "--self-test"] and es.get("lib/brief_pack_selftest") == ["lib/brief_pack_selftest.py"] and es.get("factory") == ["factory.py", "--self-test"]
       and "lib/library_selftest" not in es and "lib/selftest_tree" not in es and len(es) == len(selftest_entries()),
       "selftests: each script's --self-test and each lib/*_selftest.py that runs on its own, one name each; a lib module its script runs is not run twice")
    ok(_selftest_skips() == [], "validate: every self-test SELFTEST_SKIP or SELFTEST_NEEDS names is one there is")
    global SELFTEST_SKIP
    was = SELFTEST_SKIP; SELFTEST_SKIP = {"gone": "x", "intake": " "}
    try: ok(len(_selftest_skips()) == 2, "validate: a skip naming no self-test, or one with no reason, is refused")
    finally: SELFTEST_SKIP = was
    print(f"factory: {len(checks)} checks passed")
    return 0

if __name__ == "__main__":
    cmds = {"status":cmd_status,"tasks":cmd_tasks,"next":cmd_next,"add":cmd_add,"set":cmd_set,"close":cmd_close,"validate":cmd_validate,
            "doctor":cmd_doctor,"spec":cmd_spec,"selftests":cmd_selftests}
    if sys.argv[1:2] == ["--self-test"]: sys.exit(self_test())
    if len(sys.argv)<2 or sys.argv[1] not in cmds: sys.exit(__doc__)
    services.script_start("factory.py", sys.argv[1:])
    cmds[sys.argv[1]](sys.argv[2:])
