import os, sys, tempfile, json
sys.path.insert(0, r"C:\Projects\KinoliveLines\live\robots")
sys.stdout.reconfigure(encoding="utf-8")
import kino_income as I
tmp = tempfile.mkdtemp(prefix="inc_"); I.STORE = os.path.join(tmp, "inc.json"); I.LOG = os.path.join(tmp, "inc.log")
F = []
def ck(n, c, i=""):
    print(("PASS " if c else "FAIL ") + n + ("" if c else "  <- %s" % i)); c or F.append(n)
r = I.discover(); ck("discover lists", r["listed"] > 100, r)
d = I._j(); st = {}
for o in d["opps"].values(): st[o["status"]] = st.get(o["status"], 0) + 1
print(st)
ck("human lane rejected", all(o["status"] == "rejected" for o in d["opps"].values() if o["lane"] == "human"))
ck("token rail rejected", all(o["status"] == "rejected" for o in d["opps"].values() if o["rail"].startswith("openwork")))
ck("rediscover no dupes", I.discover()["new"] == 0)
fake = lambda s, u: {"can_do": True, "why": "fine", "minutes": 30, "risk": "low", "ai_allowed": "yes", "looks_real": True, "plan": "x"}
ck("evaluate", I.evaluate(3, brain=fake) == 3)
ck("blocked until owner account", all(o["status"] == "blocked_account" for o in I.best(10)), [o["status"] for o in I.best(10)])
ck("kino can't set account", I.set_account("algora", "ready", by="kino") != "ok")
ck("book virtual not counted", I.book("revenue", 5, real=False, ref="v1") == "ok" and I.totals()["gross"] == 0)
ck("book real", I.book("revenue", 1.5, ref="r1") == "ok" and I.totals()["gross"] == 1.5)
ck("dup ref once", I.book("revenue", 1.5, ref="r1") == "already booked" and I.totals()["gross"] == 1.5)
I.book("expense", 0.2, ref="e1"); I.book("revenue", 3, ref="p1", status="pending")
t = I.totals(); ck("totals", t == {"gross": 1.5, "expenses": 0.2, "net": 1.3, "pending": 3.0, "withdrawn": 0.0, "available": 1.3}, t)
ck("store still a dict", isinstance(json.load(open(I.STORE, encoding="utf-8")), dict))
print(I.block()[:600])
print("\nALL PASS" if not F else "%d FAIL" % len(F)); sys.exit(1 if F else 0)
