"""test_mission_estimates.py (2026-12-09, owner: the three weaknesses of mission commitments) - offline, synthetic members,
temp stores, own locks, a fake brain, the spend guard's files in a temp folder. Never the live json files.
  1. each job is sized by its real nature (kind, complexity, dependencies, verification) - not one generic number
  2. its real deadline (the person's date, the time already given, else a stated default for its kind)
  3. the reservation is checked BEFORE the yes: with capacity_mode "on" a job that does not fit is not opened and a
     counter-offer comes back; in shadow it is only logged
  + progress re-estimates upward and re-reserves, consumed stays, the close releases, a late deadline is told once
  + spoken work promises become jobs (by meaning), playful ones are closed as not work; the desk sees owed work."""
import json, os, sys, tempfile, time, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
T = tempfile.mkdtemp(prefix="kmest_")
GD = os.path.join(T, "g")
os.makedirs(GD)
_X = __import__("kino_state").xlock
import kino_spend_guard as G
import kino_commit as KC
import kino_missions as KM

G.HERE, G.STATE, G.CFG = GD, os.path.join(GD, "g.json"), os.path.join(GD, "cfg.json")
for n in ("LIMITS_FILE", "RES_FILE", "CAP_FILE", "SHADOW_LOG", "COSTS"):
    setattr(G, n, None)
G._lock = lambda: G._LOCAL
KM._LK = _X("kctest_mest_m")
KM.HERE, KM.STORE, KM.OUTBOX = T, os.path.join(T, "kino_missions.json"), os.path.join(T, "out.json")
KC._LOCK = _X("kctest_mest_c")
KC.HERE, KC.LEDGER, KC.WORK_LOG = T, os.path.join(T, "kino_commitments.json"), os.path.join(T, "w.log")
FB = []
KM.feedback = lambda uid, text: FB.append((uid, text))
KM._know_it = lambda *a, **k: None
KM._name_it = lambda *a, **k: None
KM._alike = lambda a, b, bar: a == b
KC._same = lambda a, b: a == b

OK = [0]


def ok(c, what):
    OK[0] += 1
    print(("  ok    " if c else "  FAIL  ") + what)
    if not c:
        sys.exit(1)


def setup(mode, day_usd):
    for f in os.listdir(GD):
        os.remove(os.path.join(GD, f))
    json.dump({"capacity_mode": mode, "capacity": {"learn_every_s": 10 ** 7}}, open(G.CFG, "w"))
    G._LEARN["mem"] = None
    json.dump({"t": time.time(), "5h": 1.0, "24h": day_usd, "7d": day_usd * 7, "runaway": 99.0, "normal_24h": 1.0, "u7_at": 0.0,
               "n": {}, "src": {}}, open(G._f("CAP_FILE"), "w"))
    json.dump({"missions": []}, open(KM.STORE, "w"))
    KM._HIST["t"] = 0
    KM._OFFERS.clear()
    del FB[:]
    try:
        os.remove(os.path.join(T, "kino_missions.log"))
    except Exception:
        pass


# the fake brain: what the cheap reading would say about each synthetic request
READ = {"WEATHER": {"kind": "quick", "complexity": 0.5, "deps": 0, "verify": "light"},
        "SITE": {"kind": "website", "complexity": 0.5, "deps": 0, "verify": "strict"},
        "BRIDGE": {"kind": "integration", "complexity": 1.0, "deps": 2, "verify": "strict"},
        "FRIDAY": {"kind": "research", "complexity": 0.5, "deps": 1, "verify": "normal", "deadline_h": 30},
        "DAYLONG": {"kind": "quick", "complexity": 0.5, "deps": 0, "verify": "light", "deadline_h": 72},
        "RUSH": {"kind": "creative", "complexity": 0.5, "deps": 0, "verify": "normal", "urgent": True}}


def brain(s, u):
    for k, v in READ.items():
        if k in u:
            return dict(v)
    raise RuntimeError("model down")


def wait(cond, s=5.0):
    t = time.time() + s
    while time.time() < t:
        if cond():
            return True
        time.sleep(0.05)
    return cond()


ok(KM._guard_ok() and G._f("RES_FILE").startswith(GD), "the guard writes only in the temp folder (and the temp job store may use it)")
setup("shadow", 100.0)
now = time.time()
print("1. sized by its nature")
q, w, i = (KM.estimate(x, ask=brain, now=now) for x in ("WEATHER in Lyon today", "SITE: rebuild my salon's website", "BRIDGE my shop to the stock API"))
ok(q["kind"] == "quick" and w["kind"] == "website" and i["kind"] == "integration", "three kinds read")
ok(q["steps"] < w["steps"] < i["steps"], "a quick look < a website < an integration (%d / %d / %d steps)" % (q["steps"], w["steps"], i["steps"]))
ok(q["verify_steps"] < w["verify_steps"] and i["deps"] == 2, "verification and dependencies follow the job (%d / %d verify)" % (q["verify_steps"], w["verify_steps"]))
ok(i["steps"] == int(round(120 * 1.25)), "complexity 1 = +25 % on the kind's table")
qu, wu, iu = (sum(KM._usd(e)) for e in (q, w, i))
ok(qu * 5 < wu and wu < iu, "and so do the dollars held (%.2f / %.2f / %.2f)" % (qu, wu, iu))
print("2. its real deadline")
ok(abs(q["deadline"] - (now + 4 * 3600)) < 2 and "default for quick" in q["deadline_basis"], "no date: the stated default of its kind (quick 4 h)")
ok(abs(i["deadline"] - (now + 168 * 3600)) < 2, "an integration: a week")
f = KM.estimate("FRIDAY: find three venues", ask=brain, now=now)
ok(abs(f["deadline"] - (now + 30 * 3600)) < 2 and f["deadline_basis"] == "asked by the person", "the person's own date wins over the default")
r = KM.estimate("RUSH: a poster", ask=brain, now=now)
ok(abs(r["deadline"] - (now + 24 * 3600)) < 2, "urgent with no time: half its default")
g = KM.estimate("FRIDAY: find three venues", ask=brain, deadline=now + 5 * 3600, now=now)
ok(g["deadline"] == round(now + 5 * 3600) and g["deadline_basis"] == "the time already given", "a time already given (a promise's due) wins")
d = KM.estimate("anything", ask=brain, now=now)
ok(d["kind"] == "unknown" and d["steps"] >= 60 and d["read"] is False, "model down: a conservative LARGE job, not a refusal")
print("   measured history replaces the table")
json.dump({"missions": [{"id": "m0000000%d" % k, "uid": "kctest991", "cid": "c1", "what": "x", "status": "done", "t": now, "next_t": now,
                         "log": [], "cap": {"kind": "quick", "done_steps": s}} for k, s in enumerate([3, 4, 30])]}, open(KM.STORE, "w"))
KM._HIST["t"] = 0
h = KM.estimate("WEATHER in Lyon today", ask=brain, now=now)
ok(h["steps"] == 4 and "median of finished quick jobs" in h["basis"], "3 finished quick jobs (3, 4, 30 steps) -> their median, 4")

print("3. enforced BEFORE the yes")
J0 = lambda u, c, t: None
GW = lambda u: (True, "")
setup("on", 0.5)                        # 0.28 USD a day for missions: a quick job (0.59) needs about 2 days
a = KM.admit("kctest991", "c1", "WEATHER in Lyon today", judge=J0, goodwill=GW, ask=brain)
ok(not a["ok"] and a["mid"] is None and not KM._load()["missions"], "mode on, it does not fit: NO job is opened")
o = a.get("offer") or {}
ok(o.get("later_by") and o["later_by"] > now + 86400, "a later time it fits is offered (%s)" % (o.get("later_by") and KM._hhmm(o["later_by"])))
# 12-23: quick jobs default to 4 h now - under a fifth of it fits, and a part that small is never offered as a "first delivery"
ok(o.get("first_part") == 0.0 and "smaller first delivery" not in a["why"], "4 h: too little fits -> no first part offered")
ok(FB and "fits if it is ready by" in FB[-1][1] and "never say yes to the original time" in FB[-1][1], "his journal holds the facts of the counter-offer")
ok(not G.mission_status(), "nothing reserved")
a2 = KM.admit("kctest991", "c1", "WEATHER in Lyon today", judge=J0, goodwill=GW, ask=brain)
m2 = KM.get(a2.get("mid")) if a2.get("ok") else {}
ok(a2["ok"] and m2["cap"]["deadline"] == round(o["later_by"]) and m2["cap"]["deadline_basis"] == "the later time offered to them",
   "he brings it back (their yes): opened with the LATER time")
rs = G.mission_status(a2["mid"])
ok(rs and abs(rs["deadline"] - o["later_by"]) < 2 and not rs.get("would_refuse"), "its room is held until that time")
setup("on", 100.0)
a = KM.admit("kctest992", "c2", "SITE: rebuild my salon's website", judge=J0, goodwill=GW, ask=brain)
m = KM.get(a["mid"])
rs = G.mission_status(a["mid"])
e, v, dp = KM._usd(m["cap"])
ok(a["ok"] and m["cap"]["kind"] == "website", "it fits: the job opens, sized")
ok(rs and abs(rs["total"] - (e + v + dp) * 1.3) < 1e-6 and abs(rs["deadline"] - m["cap"]["deadline"]) < 2,
   "reserved from ITS estimate and ITS deadline (%.2f USD until %s)" % (rs["total"], KM._hhmm(rs["deadline"])))
print("   existing jobs are protected")
setup("on", 1.2)                        # 0.67 a day: the quick job (0.59) alone fits
G.mission_reserve("mkctestbig", exec_usd=0.4, deadline=now + 6 * 3600)        # another job holds 0.52
a = KM.admit("kctest993", "c3", "WEATHER in Lyon today", judge=J0, goodwill=GW, ask=brain)
ok(not a["ok"] and G.mission_status("mkctestbig")["remaining"] > 0.5, "the room another job holds is not given away")
G.mission_release("mkctestbig", "test")
ok(KM.admit("kctest993", "c3", "WEATHER in Lyon today", judge=J0, goodwill=GW, ask=brain)["ok"], "released: the same job fits")
print("   shadow: only logged")
setup("shadow", 0.5)
a = KM.admit("kctest991", "c1", "WEATHER in Lyon today", judge=J0, goodwill=GW, ask=brain)
lg = open(os.path.join(T, "kino_missions.log"), encoding="utf-8").read()
ok(a["ok"] and a["mid"], "shadow: the job opens as before")
ok("WOULD_REFUSE (shadow)" in lg and "later_by" in lg, "and what would have happened is logged with its counter-offer")
ok(G.mission_status(a["mid"]).get("would_refuse"), "the guard's record carries the would-be refusal")
ok(not FB, "nothing reaches his journal in shadow")
setup("off", 0.5)
a = KM.admit("kctest991", "c1", "WEATHER in Lyon today", judge=J0, goodwill=GW, ask=brain)
ok(a["ok"] and not os.path.exists(os.path.join(T, "kino_missions.log")), "off: no check at all")

print("4. as the work goes")
setup("shadow", 100.0)
KC._PACE.update(t=time.time(), step_s=18.0, gap_s=1620.0)
KC._SIT.update(t=time.time(), all=10, by={})
a = KM.admit("kctest991", "c1", "FRIDAY: find three venues", judge=J0, goodwill=GW, ask=brain)
mid = a["mid"]
c0 = KM.get(mid)["cap"]
G.mission_consume(mid, 0.3)
KM.progress([mid], 5)
c1 = KM.get(mid)["cap"]
ok(c1["done_steps"] == 5 and c1["steps"] == c0["steps"] and not c1.get("revisions"), "a sitting is counted on the job (5 of %d)" % c0["steps"])
ok(abs(G.mission_status(mid)["consumed"] - 0.3) < 1e-9 and G.mission_status(mid)["estimates"] >= 2, "re-reserved, what was consumed stays")
KM.progress([mid], 15)
c2 = KM.get(mid)["cap"]
rs = G.mission_status(mid)
ok(c2["steps"] > c0["steps"] and c2["revisions"][-1]["from"] == c0["steps"], "past 80 %% and still open: the plan grows (%d -> %d)" % (c0["steps"], c2["steps"]))
ok(abs(rs["exec"] - c2["steps"] * G.STEP_USD) < 1e-9 and abs(rs["consumed"] - 0.3) < 1e-9, "and the room grows with it, consumed kept")
ok(not FB, "30 h ahead with ~%d steps left: no alarm" % (c2["steps"] + c2["verify_steps"] - c2["done_steps"]))
KM.promised_by(mid, now + 1800)
ok(wait(lambda: abs(float(G.mission_status(mid)["deadline"]) - (now + 1800)) < 2), "a time he gives becomes the reservation's deadline")
KM.progress([mid], 1)
ok(len(FB) == 1 and "bigger than planned" in FB[0][1] and "real time" in FB[0][1], "the deadline can no longer be met: he is told early")
KM.progress([mid], 1)
ok(len(FB) == 1, "once a day, not every sitting")
KM.update(mid, status="done", note="delivered")
ok(wait(lambda: not G.mission_status(mid)), "closed: the unused room is released")
print("   a job made without admit (a paid card, a promise) is sized in the background")
_orig = KM.estimate
KM.estimate = lambda what, kind=None, ask=None, paid=False, deadline=None, now=None: _orig(what, kind, brain, paid, deadline, now)
pm = KM.create("kctest992", "c2", "SITE: change the colours", ref="pkctest1", eur=40, paid=True)
ok(wait(lambda: bool(G.mission_status(pm))) and KM.get(pm)["cap"]["kind"] == "website" and KM.get(pm)["cap"]["verify_steps"] >= 2,
   "a paid job: sized and reserved")
KM.estimate = _orig

print("5. spoken work promises get an executor")
setup("shadow", 100.0)
json.dump({"items": [], "n": 0}, open(KC.LEDGER, "w"))
KC.add("kctest991", "c1", [{"what": "put the new prices online with the loyalty card", "kind": "other", "minutes": 600}], said="I'll put them online tonight")
KC.add("kctest992", "c2", [{"what": "give the original bubble tonight", "kind": "other", "minutes": 120}], said="Tonight you get the original bubble, haha")
KC.add("kctest993", "c3", [{"what": "look at the three quotes", "kind": "check", "minutes": 60}], said="I'll look at them")
KC.add("kino", "c0", [{"what": "check the owner's thing", "kind": "check", "minutes": 30}], said="checking")
I = {x["what"]: x for x in KC._load()["items"]}
JUDGE = {"put the new prices": {"work": True, "why": "a site change"}, "original bubble": {"work": False, "why": "a joke"}}


def judge(s, u):
    for k, v in JUDGE.items():
        if k in u:
            return v
    raise RuntimeError("model down")


AD = []


def fake_admit(uid, cid, what, name="", lang="fr", deadline=None):
    AD.append((uid, what, deadline))
    return {"ok": True, "mid": "mkctest0001", "joined": False, "why": "new"}


ok(KC.link_words(now=time.time(), ask=judge, admit=fake_admit) == [], "a promise just said waits for the reply's own path")
t1 = max(x["t"] for x in I.values()) + 200
R = dict(KC.link_words(now=t1, ask=judge, admit=fake_admit, limit=5))
L2 = {x["what"]: x for x in KC._load()["items"]}
w0 = I["put the new prices online with the loyalty card"]
ok(R.get(w0["id"]) == "mkctest0001" and AD == [("kctest991", w0["what"], w0["due"])], "real work -> a job through admit, its due as the deadline")
ok(L2[w0["what"]]["status"] == "open" and (L2[w0["what"]].get("exec") or {}) .get("id") == "mkctest0001",
   "linked (exec job) so the job's close settles it (job_outcome)")
ok(L2["give the original bubble tonight"]["status"] == "released" and "not a commitment" in L2["give the original bubble tonight"]["how"],
   "a playful promise is closed as not work")
ok("NOT WORK" in open(os.path.join(T, "kino_commit.log"), encoding="utf-8").read(), "with a log line")
ok(L2["look at the three quotes"]["status"] == "open" and L2["look at the three quotes"]["link_tries"] == 1, "no reading: stays open, tried again later")
ok(L2["check the owner's thing"]["status"] == "open" and not L2["check the owner's thing"].get("link_tries"), "the owner's own chat is left as it is")
ok(KC.link_words(now=t1 + 60, ask=judge, admit=fake_admit, limit=5) == [], "not read again before its retry time")
n = KC.job_outcome("mkctest0001", "kept", "done")
ok(n == 1 and {x["what"]: x for x in KC._load()["items"]}[w0["what"]]["status"] == "kept", "the job done -> the promise kept")
print("   with the real admit (mode on, no room): the counter-offer, the word stays open")
setup("on", 0.5)
KC.add("kctest994", "c4", [{"what": "WEATHER report for the market", "kind": "other", "minutes": 60}], said="I'll send it")
x4 = [x for x in KC._load()["items"] if x["uid"] == "kctest994"][0]
R = dict(KC.link_words(now=x4["t"] + 200, ask=lambda s, u: {"work": True, "why": "a report"},
                       admit=lambda *a, **k: KM.admit(*a, judge=J0, goodwill=GW, ask=brain, **k)))
x4b = [x for x in KC._load()["items"] if x["uid"] == "kctest994"][0]
ok(R[x4["id"]] == "refused" and x4b["status"] == "open" and x4b["link"] == "refused", "not opened, not dropped: the word stays owed")
ok(FB and "never say yes to the original time" in FB[-1][1], "and he has the counter-offer to tell them")

print("6. the desk sees owed work no job carries")
import kino_work as KW
ow = KW.owed_words()
# 12-15 (First Cash audit): a TEST account's promise is not his owed work (one stale list restarted 104 empty sittings)
ok("check the owner's thing" in ow and "WEATHER report for the market" not in ow, "owed: the owner's own; a test account's is not")
import kino_state as KSt
_itu = KSt.is_test_uid
KSt.is_test_uid = lambda u: False                 # the same refused word, as if a real person's
ow2 = KW.owed_words()
KSt.is_test_uid = _itu
ok("WEATHER report for the market" in ow2, "a real person's refused one stays owed at the desk")
ok("put the new prices online with the loyalty card" not in ow, "a promise a job carries is the missions lane's")
print("3b. a part that fits is offered (a 3-day job)")
setup("on", 0.5)
ad = KM.admit("kctest991", "c1", "DAYLONG weather report for the week", judge=J0, goodwill=GW, ask=brain)
od = ad.get("offer") or {}
ok(not ad["ok"] and 0.2 <= od.get("first_part", 0) < 1, "3 days: a smaller first delivery is offered (%.0f %%)" % (100 * od.get("first_part", 0)))
ok("no work room for it in time" in ad["why"] and "smaller first delivery" in ad["why"], "the reply rewrite gets them too (admit's why)")
print("MISSION ESTIMATES: OK (%d checks)" % OK[0])
