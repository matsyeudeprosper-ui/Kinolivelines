"""12-25 21:18 (ChatGPT HOT checkpoint): an ISOLATED dry run of the production HOT path on synthetic data.
The real kino_match functions run in order (intake -> read -> privacy -> route -> match -> offer -> value-at-send gate),
on a temp store, temp logs, its own locks, a fake model and a captured income writer: nothing is sent, posted or written
to any live file. Writes a trace JSON (stage, wall time, result) and the list of timers on the HOT path.
Run: python review/dryrun_hot_1225.py [out.json]"""
import os, sys, json, time, tempfile, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "robots"))
import kino_state as KS
import kino_match as M
import kino_review as RV

tmp = tempfile.mkdtemp(prefix="dryrun_hot_")
LIVE = {k: getattr(M, k) for k in ("STORE", "LOG", "CALLS_LOG", "FAST", "WAKE", "FUNNEL", "FOUND_LEADS", "HOLD_FLAG")}
for k in LIVE:
    setattr(M, k, os.path.join(tmp, os.path.basename(LIVE[k])))


class _St:                                     # own lock names: a dry run never waits on, or holds, a live lock
    def __getattr__(self, a):
        return getattr(KS, a)

    def xlock(self, name, t=None):
        return KS.xlock("dryrun-%d-%s" % (os.getpid(), name), t or 60)


M._st = lambda: _St()
S = os.path.join(tmp, "match.json")
now = time.time()
calls = []


def ask(sys_, user):
    """a fake model: says yes where a real one would on this clear synthetic case"""
    calls.append((round(time.time() - T0, 3), sys_[:60].replace("\n", " ")))
    n = user.count("\n\n") + 1
    it = {"ok": True, "verdict": "ok", "privacy": "ok", "commercial": True, "service": "wedding photography",
          "sector": "events", "city": "Lyon", "region": "", "remote": False, "country": "FR", "route": "external",
          "model": "introduction", "service_key": "photo", "why": "a provider in the same city does this work",
          "fit": "strong", "intent": "hire", "asks": True}
    out = {"items": [dict(it, n=i, side=("demand" if i == 1 else "supply")) for i in range(1, n + 1)]}
    import re
    ids = re.findall(r"\[([0-9a-f]{12})\]", user.split("OTHER SIDE:")[-1]) if "OTHER SIDE:" in user else []          # the candidate ids his prompt lists (synthetic store only)
    out["matches"] = [{"id": i, "fit": "strong", "why": "same service, same city, free that day", "capability":
                       "wedding photography", "place_ok": "Lyon", "availability": "free on 9 Jan"} for i in ids[:1]]
    out.update(approach="customer", earn="a finder's fee from the provider (synthetic)", missing="")
    return out


T0 = time.time()
UD, US = "https://bsky.test/dry-hot-demand", "https://registry.test/dry-photographer"
leads = {UD: {"where": "bluesky", "who": "@dry.test", "text": "Looking for a wedding photographer in Lyon on 9 Jan, who is free?",
              "posted": now - 90, "found": now - 30, "fresh": "hot", "lang": "en", "klass": "lead", "klass_t": now - 20,
              "asks": True, "intent": "hire", "can_pay": "likely", "buyer": "person", "country": "FR",
              "ctx": {"contact_ok": True, "still_open": True, "genuine_buyer": True}}}
trace = []


def stage(name, fn):
    t = time.time()
    try:
        r = fn()
        err = None
    except Exception as e:
        r, err = None, "%s: %s" % (type(e).__name__, str(e)[:200])
    d = M.load(S)
    trace.append({"stage": name, "start_s": round(t - T0, 3), "took_s": round(time.time() - t, 3),
                  "result": r if isinstance(r, (dict, int, str, list, type(None))) else (len(r) if hasattr(r, "__len__") else str(r)),
                  "error": err,
                  "profiles": {k: {x: v.get(x) for x in ("side", "state", "privacy", "fresh")} for k, v in d["profiles"].items()},
                  "matches": {k: {x: v.get(x) for x in ("fit", "offered", "skip", "queued", "channel", "to")} for k, v in d["matches"].items()}})
    return r


SUP = {"dry-photo": {"name": "Dry Test Photo (synthetic)", "status": "verified", "verified_at": now - 7200, "services": "wedding photography",
                     "coverage": "Lyon, FR", "availability": "free on 9 Jan (synthetic)", "price_for_buyer": "",
                     "first": now - 86400, "consent": {"state": "yes", "at": now - 3600, "channel": "email"},
                     "contact": {"channel": "email", "detail": "photo@example.test"},
                     "approach": {"ok": True, "why": "synthetic: invites new work"}}}
import kino_suppliers as KSu
KSu.load = lambda *a, **k: {"suppliers": SUP}        # in this process only: the synthetic provider is the registry
stage("intake", lambda: M.intake(now, leads=leads, suppliers=SUP, path=S))
stage("read", lambda: M.read_round(now, ask, S))
stage("privacy", lambda: M.privacy_round(now, ask, S))
stage("route", lambda: len(M.route_round(now, ask, S, opps={}, know="YOUR SERVICES: none in photography")))
captured = []
stage("match", lambda: len(M.match_round(now, ask, S)))
stage("offer", lambda: len(M.offer_round(now, S, leads=leads, opps={}, to_income=lambda *a, **k: captured.append(a) or "dry",
                                         suppliers=SUP, deals={})))
d = M.load(S)
for m in d["matches"].values():
    stage("value_at_send %s" % m["id"], lambda m=m: M._value_at_send(m, d["profiles"], d["matches"], leads, now, S, SUP, {}))
RV.LOG, RV.CASES = os.path.join(tmp, "kino_review.log"), os.path.join(tmp, "kino_review_cases.jsonl")
RV.on = lambda: True
RP = os.path.join(tmp, "review.json")
TXT = "Hi! A wedding photographer in Lyon says they are free on 9 Jan - want me to pass your request on? (synthetic)"
hot_now = RV._hot_to("photo@example.test", now, d) or M.is_hot(d["profiles"].get(M.pid(UD)), now)
stage("review_gate (Dot away: Claude reviews at once)", lambda: list(RV.gate(
    "bsky:" + UD, "", TXT, "dry run", now=now, path=RP, channel="bsky_reply", fresh=False, hot=hot_now,
    review=lambda sy, us: {"verdict": "pass", "notes": []})))
posted = []
stage("review_gate (Dot active: queued for her)", lambda: list(RV.gate(
    "photo@example.test", "Your request", TXT, "dry run", now=now, path=RP, fresh=True, hot=hot_now,
    post=posted.append)))
stage("send_block at the moment it leaves", lambda: M.send_block(url=UD, now=now, path=S, leads=leads, bound=True) or "may go")
H = {"FAST_POLL_S": M.FAST_POLL_S, "FAST_TICK_S": M.FAST_TICK_S, "HOT_RECHECK_S": M.HOT_RECHECK_S,
     "review HOT_WAIT_S (Dot, then Claude)": RV.HOT_WAIT_S, "review WAIT_S (non-HOT)": RV.WAIT_S,
     "coordination poll (settle)": 120, "WAKE_BACKLOG_S (background, not HOT)": M.WAKE_BACKLOG_S,
     "WAKE_IDLE_S (background floor, not HOT)": M.WAKE_IDLE_S, "OUT_BACKOFF_S (team outbox retry)": M.OUT_BACKOFF_S}
out = {"run_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "isolated": True, "temp_dir": tmp,
       "model_calls": calls, "income_writes_captured": len(captured), "trace": trace,
       "total_wall_s": round(time.time() - T0, 3), "hot_path_timers_s": H, "hot_detected": hot_now,
       "worst_case_wait_s_excluding_model": {"Dot active": M.FAST_POLL_S + RV.HOT_WAIT_S + 120,
                                             "Dot away": M.FAST_POLL_S},
       "means": "machinery wall time with an instant fake model; real model calls (read, route, match, writing, review) "
                "add their own seconds. Dot active: her 2 min + the 2-min coordination poll at most.",
       "over_300s_on_hot_path": {k: v for k, v in H.items() if v > 300 and "not HOT" not in k and "non-HOT" not in k},
       "live_paths_redirected": all(getattr(M, k).startswith(tmp) for k in LIVE),
       "note": "live Kino keeps writing its own files meanwhile; this run only ever had temp paths, own locks, no sender"}
p = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tmp, "trace.json")
json.dump(out, open(p, "w", encoding="utf-8"), indent=1, default=str)
print(json.dumps({k: out[k] for k in ("total_wall_s", "income_writes_captured", "over_300s_on_hot_path", "live_paths_redirected")}))
for s in trace:
    print("%-28s %6.3fs  %s  %s" % (s["stage"], s["took_s"], str(s["result"])[:60], s["error"] or ""))
print("->", p)
