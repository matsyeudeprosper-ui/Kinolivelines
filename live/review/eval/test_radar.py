"""test_radar.py - Opportunity Radar (kino_radar) offline: temp store, fake feeders, fake brain/search. No network, no contact.
    python review/eval/test_radar.py
"""
import os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_radar as R

tmp = tempfile.mkdtemp()
R.STORE = os.path.join(tmp, "radar.json")
R.LOG = os.path.join(tmp, "radar.log")
R.HUNT_PAUSE = os.path.join(tmp, "PAUSE.flag")
import kino_life as _KL                    # 12-23 test isolation: his journal (radar._remember) in temp, with its own lock
_KL.F = os.path.join(tmp, "life_before.json")
_KL._LOCK = __import__("kino_state").xlock("kctest_radar_life")
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok += bool(cond)
    fail += not cond
    print(("  ok    " if cond else "  FAIL  ") + name)


def row(**k):
    base = {"source": "income:x", "url": "https://a.example/1", "title": "t", "division": "funded_work", "intent": "asked",
            "evidence": "", "budget": 100.0, "net": 90.0, "minutes": 60, "feasible": True, "expires": 0, "eligible": True,
            "src_status": "evaluated", "contact": "apply", "may": True, "may_why": "", "test": False, "suspicious": ""}
    base.update(k)
    return base


now = time.time()
R.sync({"income": [row(), row(url="https://a.example/1/?utm=x"), row(url="https://a.example/2", net=900.0),
                   row(url="https://a.example/3", expires=now - 60),
                   row(url="https://a.example/4", intent="fraud", suspicious="entry fee 5.00")],
        "growth": [row(source="growth:radar", url="https://b.example/1", division="customer", test=True, net=None, budget=None)]})
d = R._j()
check("dedup: same url with query string = one record", len([o for o in d["opps"].values() if "a.example/1" in o["url"]]) == 1)
check("expiry: past deadline -> expired", any(o["status"] == "expired" for o in d["opps"].values()))
q = R.queue(10)
check("queue: fraud and test records left out", all(o["intent"] != "fraud" and not o.get("test") for o in q))
check("rank by expected net, not order found", q and "a.example/2" in q[0]["url"])
tid = [k for k, o in d["opps"].items() if o.get("test")][0]
check("test account record can never be contacted", R.may_contact(tid) == (False, "test account"))
fid = [k for k, o in d["opps"].items() if o["intent"] == "fraud"][0]
check("fraud record can never be contacted", R.may_contact(fid)[0] is False)

# pause: non-funded work cannot be contacted while hunting is paused; hunt() does not search
R.sync({"sales": [row(source="sales:prospects", url="https://c.example", division="business_problem", may=True)]})
cid = R.key("sales:prospects", "https://c.example")
open(R.HUNT_PAUSE, "w").close()
check("pause blocks contact", R.may_contact(cid)[0] is False)
called = []
check("hunt skipped while paused", R.hunt(["q"], brain=lambda s, u: {}, search=lambda q, n: called.append(q) or [])
      .get("skipped") and not called)
os.remove(R.HUNT_PAUSE)
check("contact allowed again after pause when the source says yes", R.may_contact(cid)[0] is True)

# stale: a feeder stops listing a record for > 3 days
R.sync({"sales": []}, now=now + 4 * 86400)
check("stale after the feeder stops listing it", R._j()["opps"][cid]["status"] == "stale")

# backoff: a feeder that fails is set aside, longer each time
R.sync({"growth": RuntimeError("down")})
b1 = R._j()["sources"]["growth"]["backoff_until"]
R.sync({"growth": RuntimeError("down")})
b2 = R._j()["sources"]["growth"]["backoff_until"]
check("backoff grows on repeated failure", b2 > b1 > time.time())

# learning: real outcomes move the odds for that source
iid = R.key("income:x", "https://a.example/2")
p0 = R._j()["opps"][iid]["p"]
for i in range(3):
    R.sync({"income": [row(url="https://w.example/%d" % i)]})
    R.outcome(R.key("income:x", "https://w.example/%d" % i), "won", 50)
R.sync({"income": [row(url="https://a.example/2", net=900.0)]})
p1 = R._j()["opps"][iid]["p"]
check("3 real wins raise the odds of that source (%.3f -> %.3f)" % (p0, p1), p1 > p0)
check("competition shrinks the odds", R._value(R._j(), row(competition=5000))[0] < R._value(R._j(), row())[0])
check("an unjudged task is worth less than a judged one", R._value(R._j(), row(feasible=None))[2] < R._value(R._j(), row())[2])

# explicit-demand: the brain separates a real ask from noise and fraud; blocked-site guesses never become needs
fake_search = lambda q, n: [{"title": "Need someone to translate my CV to English", "url": "https://f.example/1", "snippet": "budget 40"},
                            {"title": "Top 10 translation agencies", "url": "https://f.example/2", "snippet": "list"},
                            {"title": "Pay 20 USDT to activate your translator job", "url": "https://f.example/3", "snippet": "fee"}]
fake_brain = lambda s, u: {"items": [{"i": 0, "intent": "asked", "division": "asked_help", "need": "translate a CV", "budget_usd": 40,
                                      "can_do": True, "minutes": 30, "contact": "reply in the thread"},
                                     {"i": 1, "intent": "noise", "division": "asked_help", "need": "list"},
                                     {"i": 2, "intent": "fraud", "division": "asked_help", "need": "fee scam"}]}
R.hunt(["translate cv"], brain=fake_brain, search=fake_search)
d = R._j()
by = {o["url"]: o for o in d["opps"].values() if "f.example" in o["url"]}
check("demand: a real ask is kept and queued", by["https://f.example/1"]["intent"] == "asked" and
      any(o["url"] == "https://f.example/1" for o in R.queue(20)))
check("demand: noise and fraud never queued", not any(o["url"] in ("https://f.example/2", "https://f.example/3") for o in R.queue(50)))
check("demand: a real ask still needs qualifying before contact (radar never says go on a guess)",
      by["https://f.example/1"]["next"].startswith("qualify"))
check("owner block mentions the pause rule only when paused", "paused" not in R.block())

# work feeds the mind: a real result reported by the engine becomes a general lesson in Kino's own journal, once
import kino_life as KL
KL.F = os.path.join(tmp, "life.json")
srow = lambda st: row(source="sales:prospects", url="https://g.example", division="business_problem", title="Boulangerie Dupont",
                      src_status=st, net=59.0)
R.sync({"sales": [srow("found")]})
check("our own screening is not an attempt (no lesson)", not KL.journal())
R.sync({"sales": [srow("contacted")]})
R.sync({"sales": [srow("won")]})
J = KL.journal()
check("a real win becomes a lesson in Kino's journal", len(J) == 1 and J[0]["kind"] == "work" and "won" in J[0]["text"])
check("the lesson names no business or person", "Dupont" not in J[0]["text"] and "Boulangerie" not in J[0]["text"])
R.sync({"sales": [srow("won")]})
check("the same result is learned once", len(KL.journal(n=20)) == 1)
R.sync({"sales": [row(source="sales:prospects", url="https://h.example", division="business_problem", src_status="lost")]})
check("a 'lost' never contacted is not a lesson", len(KL.journal(n=20)) == 1)
R.sync({"growth": [row(source="growth:x", url="https://t.example", division="customer", test=True, src_status="booked")]})
check("test-account results never reach his memory", len(KL.journal(n=20)) == 1)

print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
sys.exit(1 if fail else 0)
