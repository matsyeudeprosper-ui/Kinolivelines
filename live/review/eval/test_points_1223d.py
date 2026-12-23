"""12-23 owner's 6 points after e6fc3977 + the fast-machine pieces outside kino_match: mandates at candidate selection,
protected capacity for both businesses, delegation truth, mass-change alarm, stage timing, stream and reply cadence.
Synthetic data, temp stores, fakes for every outside call."""
import json, os, sys, tempfile, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)
T = tempfile.mkdtemp()

# ---- 1. mandate at candidate selection
import kino_match as M
M.STORE = os.path.join(T, "never_live.json"); M.LOG = os.path.join(T, "m.log"); M.CALLS_LOG = os.path.join(T, "c.log")
check("a provider's mandated customer: only that provider", M.mandate_pair_ok({"mandate": {"provider": "s1"}}, {"id": "s1"})
      and not M.mandate_pair_ok({"mandate": {"provider": "s1"}}, {"id": "s2"}))
check("a member's customer is never pooled", not M.mandate_pair_ok({"mandate": {"member": "u1"}}, {"id": "s1"}))
check("no mandate: anyone may be a candidate", M.mandate_pair_ok({}, {"id": "s9"}))

# ---- 2. both businesses keep their room
import kino_income as KI
KI.STORE = os.path.join(T, "income.json"); KI.LOG = os.path.join(T, "i.log")
now = time.time()
def opp(i, intro, ev=10):
    return {"id": i, "status": "lead_act", "first": now - 60, "posted": now - 60, "title": i, "cash_ev": {"ev_usd": ev},
            "extra": {"klass": "match_customer" if intro else "own_self", "contact": i + "@x.test"}}
O = {("o%d" % k): opp("o%d" % k, False, 50) for k in range(40)}
O.update({("i%d" % k): opp("i%d" % k, True, 5) for k in range(15)})
json.dump({"opps": O}, open(KI.STORE, "w"))
A = KI.act_items(now=now)
n_i = sum(1 for a in A if a["id"].startswith("i"))
check("30 a day: introductions keep their floor even when his own offers are worth more", len(A) == 30 and n_i >= KI.INTRO_FLOOR)
check("his own offers keep theirs", len(A) - n_i >= KI.OWN_FLOOR)
check("interleaved: an introduction within the first three", any(a["id"].startswith("i") for a in A[:3]))
json.dump({"opps": {k: v for k, v in O.items() if k.startswith("o")}}, open(KI.STORE, "w"))
check("nothing to introduce: the room goes to his own work", len(KI.act_items(now=now)) == 30)

# ---- 3. delegation truth
import kino_one as KO
import kino_coordination as KCo
KO._log = lambda *a, **k: None
calls = []
def job_ok(spec, cid, uid):
    calls.append(spec); return {"ok": True, "to": "dot", "job_id": "J1"}
KCo.chat_job = job_ok
r = KO.team_dispatch("c1", "u1", "research | find three bakeries")
check("dispatch ok -> job id known", r.get("ok") and r["job_id"] == "J1")
r2 = KO.team_dispatch("c1", "u1", "research |  find three   bakeries")
check("the same task again within 15 min is not sent twice", r2 == r and len(calls) == 1)
KCo.chat_job = lambda spec, cid, uid: {"ok": False, "why": "nobody offers it"}
check("refused -> the truth, not a claim", KO.team_dispatch("c1", "u1", "x | y")["ok"] is False)
check("malformed -> refused", KO.team_dispatch("c1", "u1", "no bar here")["ok"] is False)

class W:
    asked = []
    @staticmethod
    def ask_text(sysp, user, **k):
        W.asked.append(user); return "REWRITTEN honest words"
KO.parse = lambda raw: (raw, [], None)
ident = lambda *a: a[-1] if a else ""
say, acts, retry = KO._team_before_words(W, "S", "U", "my teammate is on it", [("equipe", "x | y")], False, "c1",
                                         {"uid": "u1"}, "en", None, lambda: "", lambda sh: "", lambda sh, s: s)
check("refused job: his words are rewritten before they go", say == "REWRITTEN honest words" and retry
      and "did NOT go out" in W.asked[-1])
check("refused job: no #equipe left for the app to resend", not any(k == "equipe" for k, _ in acts))
KCo.chat_job = job_ok
W.asked.clear()
say, acts, retry = KO._team_before_words(W, "S", "U", "I asked my team", [("equipe", "research | other task")], False, "c2",
                                         {"uid": "u1"}, "en", None, lambda: "", lambda sh, s="": "", lambda sh, s: s)
check("sent job: his words stand, the job id is recorded", say == "I asked my team" and ("equipe_sent", "J1") in acts
      and not W.asked)
gate = threading.Event()
def job_slow(spec, cid, uid):
    gate.wait(5); return {"ok": True, "to": "dot", "job_id": "J2"}
KCo.chat_job = job_slow
KO.TEAM_WAIT_S = 0.2
say, acts, retry = KO._team_before_words(W, "S", "U", "it is being done", [("equipe", "research | slow one")], False, "c3",
                                         {"uid": "u1"}, "en", None, lambda: "", lambda sh: "", lambda sh, s: s)
check("slow job: words rewritten to 'on it', the app watches it", "still being sent" in W.asked[-1]
      and any(k == "equipe_wait" for k, _ in acts))
gate.set(); time.sleep(0.3)
tok = [v for k, v in acts if k == "equipe_wait"][0]
check("slow job: its result is known once sent", (KO.dispatch_result(tok) or {}).get("job_id") == "J2")

import kino_delegate as KDg
subs = []
def fake_submit(repo, sp, caps, now, path):
    subs.append(sp)
    return {"to": None, "why": "nobody offers " + sp["task_type"]} if len(subs) == 1 else {"rel": "jobs/x.json", "to": sp["to"], "job": {"job_id": "J9"}}
KDg.submit = fake_submit; KDg.PICK_ANY = lambda s, u: {"pick": "muse/web_research"}
KDg._log = lambda *a: None
_mut0 = KDg._mut; KDg._mut = lambda f, path=None: None
caps = {"muse": {"task_types": [{"type": "web_research"}]}}
r = KDg.submit_chat(T, {"task_type": "bakery_hunt", "brief": "find bakeries"}, caps, "c9", "u9", path=os.path.join(T, "d.json"))
check("a type nobody offers: one intelligent retry to a teammate who does", r.get("rel") and subs[-1]["to"] == "muse"
      and subs[-1]["task_type"] == "web_research" and "retried" in r)
KDg._mut = _mut0
DP = os.path.join(T, "dg.json")
json.dump({"jobs": {"J5": {"chat": {"cid": "c5"}, "status": "sent", "t": now - 600, "brief": "b"},
                    "J6": {"chat": {"cid": "c5"}, "status": "sent", "t": now - 600, "brief": "b2", "ack_t": now - 120}}},
          open(DP, "w"))
KDg._load = (lambda f: lambda path=None: f(path) if path != DP else json.load(open(DP)))(KDg._load)
KDg.OPEN = tuple(set(getattr(KDg, "OPEN", ())) | {"sent"})
st = {x["job"]: x for x in KDg.chat_state("c5", path=DP, now=now)}
check("sent and acknowledged are tracked apart", st["J5"]["ack_min"] is None and st["J6"]["ack_min"] == 2
      and st["J5"]["sent_min"] == 10)

# ---- 6. mass status change alarm
import kino_backup as B
prof = {"p%d" % i: {"state": "open"} for i in range(300)}
mt = {"m%d" % i: {"demand": "p1"} for i in range(40)}
old = json.dumps({"profiles": prof, "matches": mt})
bad = json.dumps({"profiles": prof, "matches": {k: dict(v, cancelled={"t": 1}) for k, v in mt.items()}})
check("all matches marked cancelled (not deleted) -> alarm, even beside a bigger collection",
      B.mass_change(old, bad).startswith("matches: 40 of 40"))
few = json.dumps({"profiles": prof, "matches": {k: (dict(v, cancelled={"t": 1}) if k in ("m1", "m2", "m3") else v)
                                                for k, v in mt.items()}})
check("a few normal cancellations -> no alarm", B.mass_change(old, few) == "")
mixed = {k: dict(v, status=["a", "b", "c", "d", "e"][i % 5]) for i, (k, v) in enumerate(mt.items())}
check("many records moving different ways (normal work) -> no alarm",
      B.mass_change(json.dumps({"x": {k: dict(v, status="new") for k, v in mt.items()}}), json.dumps({"x": mixed})) == "")
check("broken json -> no crash", B.mass_change("{", "{") == "")

# ---- 10. stage timing
import kino_speed as KSp
leads = {"https://bsky.app/profile/did:plc:a/post/1": {"posted": now - 400, "found": now - 300, "klass_t": now - 270}}
match = {"profiles": {"P": {"id": "P", "side": "demand", "url": "at://did:plc:a/app.bsky.feed.post/1", "first": now - 290,
                            "read_at": now - 280, "route": {"t": now - 275}, "matched_at": now - 260}},
         "matches": {"X": {"id": "X", "demand": "P", "offered": now - 250}}}
opps = {"o": {"url": "", "extra": {"match": "X"}, "applied": now - 200, "answered_at": now - 150}}
# 12-23 b (owner pt 3): reply arrival -> detection -> his response, separately, from the conversation notes
online = {"people": {"@x.test": {"where": "bluesky", "said": [
    {"t": now - 200, "dir": "out", "kind": "reply", "text": "t"},
    {"t": now - 100, "at": now - 130, "dir": "in", "kind": "reply", "text": "t"},
    {"t": now - 40, "dir": "out", "kind": "reply", "text": "t"}]},
    "@first.test": {"where": "bluesky", "said": [{"t": now - 90, "at": now - 95, "dir": "in", "kind": "mention", "text": "t"}]}}}
S = KSp.build(now=now, leads=leads, match=match, opps=opps, people={"messaged": 1}, fast={}, mail={}, online=online)
st = S["stages"]
check("every stage timed (at:// and bsky.app are one request)", st["assess_s"]["median_s"] == 30.0
      and st["to_match_s"]["median_s"] == 10.0 and st["match_s"]["median_s"] == 30.0 and st["offer_s"]["median_s"] == 50.0
      and st["first_contact_s"]["median_s"] == 100.0)
check("reply: arrival -> detection, detection -> his response, and the whole, apart", st["reply_detect_s"]["median_s"] == 30.0
      and st["reply_response_s"]["median_s"] == 60.0 and st["reply_arrival_to_response_s"]["median_s"] == 90.0)
check("someone writing first is not counted as a reply", S["replies"]["replies"] == 1 and S["replies"]["not_answered_yet"] == 0)
check("reply detection target judged", st["reply_detect_s"]["met"] is True)
check("targets judged", st["assess_s"]["met"] is True and st["first_contact_s"]["met"] is True)
check("no text, no names in the report", "bsky" not in json.dumps(S))
check("write once, clock-only change -> no commit", KSp.write(bridge=T, data=S) == KSp.OUT
      and KSp.write(bridge=T, data=dict(S, updated="later")) is None)

# ---- 7/9. stream and replies: no fixed long waits
import kino_jetstream as J
t = 1e9
P24 = [(-0.5, i, {"posted": t - 30}) for i in range(J.FORWARD_MAX)]
check("stream: a full fresh batch goes after a minute, not five", J.forward_due(t, t - 61, P24)
      and not J.forward_due(t, t - 30, P24))
check("stream: a thin queue waits for the longest wait only", not J.forward_due(t, t - 61, P24[:3])
      and J.forward_due(t, t - 301, P24[:3]))
import kino_online as KON
logins = []
class KP:
    @staticmethod
    def _bsky_session():
        logins.append(1); return ("tok%d" % len(logins), "did", "h")
    @staticmethod
    def _bsky(path, body, tok):
        return {"notifications": []}
sys.modules["kino_post"] = KP
KON._SESS.update(t=0.0, tok=None)
for _ in range(30):
    KON._bsky_tick()
check("replies checked every minute with ONE login kept (Bluesky allows ~300 logins a day)", len(logins) == 1
      and KON.BSKY_EVERY_S <= 60)
class KP2(KP):
    n = [0]
    @staticmethod
    def _bsky(path, body, tok):
        KP2.n[0] += 1
        if tok == "tok1":
            raise RuntimeError("ExpiredToken")
        return {"notifications": []}
sys.modules["kino_post"] = KP2
KON._bsky_tick()
check("an expired session: one new login, then the same check", len(logins) == 2 and KP2.n[0] == 2)
print("%d ok, %d failed" % (ok, fail))
