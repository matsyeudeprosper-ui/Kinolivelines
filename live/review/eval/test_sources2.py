"""test_sources2.py (2026-12-09, owner points 4 + 5) - offline, synthetic, temp stores, fake feeds, fake brain, no network.
1. demand feeds (kino_feeds): HN 'Who is hiring?' posts with an email only; fediverse tag posts fresh, no reblogs/bots
2. commercial judgement (kino_calib): real cash vs plan-equivalent, strategic value bounded / decaying / off when a kind
   loses money / never for unpaid work; cash EV
3. leads judged by the (fake) model -> lead_act / lead_skip / lead_owner; one contact written to once
4. act, don't only record: the agenda shows the best fresh requests with their channel; his mailbox marks them applied
5. evaluate: a task the old plan-cost net declined becomes worth it on real-cash EV; the kind of work is kept"""
import json, os, sys, tempfile, time, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_income as I
import kino_calib as C
import kino_feeds as F

T = tempfile.mkdtemp()
I.STORE, I.LOG, I.MAIL = os.path.join(T, "income.json"), os.path.join(T, "income.log"), os.path.join(T, "mail.json")
I.REVIEW = os.path.join(T, "review.json")
C.STORE = os.path.join(T, "calib.json")


def _no_net(*a, **k):
    raise RuntimeError("network is not allowed in tests")


F._get = _no_net
I._get = _no_net
I._brain = I._brain_json = _no_net
NOW = 1_800_000_000.0
ISO = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t))
OK = FAIL = 0


def check(name, cond):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name)


print("1. demand feeds")
th = {"hits": [{"objectID": "900", "title": "Ask HN: Who is hiring? (May 2027)", "created_at_i": NOW - 3 * 86400}]}
kids = {"children": [
    {"id": 1, "author": "a", "created_at": "x", "text": "Synthco | Contract | Remote<p>Need a data pipeline. Write to jobs&#x40;synth.example"},
    {"id": 2, "author": "b", "text": "Synthbig | Full-time | Onsite<p>Apply on our site"},
    {"id": 3, "author": "c", "text": "Synthdup | Contract<p>mail hire@synth.example"}]}
hg = lambda url: th if "search_by_date" in url else kids
L = F.from_hn_hiring(get=hg, now=NOW)
check("only posts with a published email become leads", [o["id"] for o in L] == ["hnh:1", "hnh:3"])
check("HTML entity email decoded, channel email, kind lead", L[0]["extra"]["contact"] == "jobs@synth.example"
      and L[0]["extra"]["channel"] == "email" and L[0]["kind"] == "lead" and L[0]["src"] == "hn_hiring")
check("an old thread gives nothing", F.from_hn_hiring(get=hg, now=NOW + 60 * 86400) == [])
post = lambda i, t, **k: dict({"url": "https://fedi.example/@p/%d" % i, "created_at": ISO(t), "content": "<p>post %d</p>" % i,
                               "account": {"acct": "p%d" % i, "bot": False}, "reblog": None}, **k)
FED = [post(1, NOW - 3600, content="<p>Need a small website for my bakery, mail me at bake@synth.example</p>"),
       post(2, NOW - 7200), post(3, NOW - 20 * 86400), post(4, NOW - 60, reblog={"x": 1}),
       post(5, NOW - 60, account={"acct": "jobbot", "bot": True})]
fg = lambda url: FED
G = F.from_fedi(get=fg, now=NOW, servers=("a.example", "b.example"), tags=("freelance",))
ids = [o["id"] for o in G]
check("fresh original posts only (no old, reblog, self-declared bot)", sorted(ids) == ["fedi:https://fedi.example/@p/1", "fedi:https://fedi.example/@p/2"])
check("same post on two servers counted once", len(ids) == len(set(ids)))
by = {o["id"]: o for o in G}
check("email in post -> email channel, else reply from his own server",
      by["fedi:https://fedi.example/@p/1"]["extra"]["channel"] == "email" and by["fedi:https://fedi.example/@p/2"]["extra"]["channel"] == "fedi_reply")
check("a lead never enters the bounty money screen", I._screen(G[0])[0] is False)

print("2. commercial judgement")
c = C.cash_cost(minutes=60)
check("plan-equivalent is not cash: 106 steps -> 5.30 plan, 0.53 cash", c == {"steps": 106, "plan_equiv_usd": 5.3, "cash_usd": 0.53})
check("outside charges are cash", C.cash_cost(minutes=60, external_usd=12)["cash_usd"] == 12.53)
sv = C.strategic_value({"src": "newsrc"}, kind="website", cost_usd=0.5, p=1.0, recurring=True)
check("strategic value never above min(6, 3 x max(cost, 1))", sv["usd_equiv"] == 3.0 and sv["cap"] == 3.0 and any("capped" in r for r in sv["reasons"]))
check("reasons are written down", any(r.startswith("first_reference") for r in sv["reasons"]))
check("absolute cap holds for a costly job", C.strategic_value({"src": "z"}, "website", cost_usd=50, p=1, recurring=True)["usd_equiv"] <= C.STRAT_ABS_CAP)
before = C.strategic_value({"src": "s1"}, kind="data", cost_usd=10, p=1.0)["usd_equiv"]
for i in range(2):
    C.record_prediction("w%d" % i, "s1", "data")
    C.record_outcome("w%d" % i, "applied")
    C.record_outcome("w%d" % i, "paid", usd=40, cost=1, ref="SYN-%d" % i)
after = C.strategic_value({"src": "s1"}, kind="data", cost_usd=10, p=1.0)
check("decays once he holds references in the kind", after["usd_equiv"] < before and after["history"]["refs"] == 2)
for i in range(5):
    C.record_prediction("l%d" % i, "s2", "design")
    C.record_outcome("l%d" % i, "applied")
    C.record_outcome("l%d" % i, "rejected", cost=3)
z = C.strategic_value({"src": "s2"}, kind="design", cost_usd=1, p=1.0)
check("a kind that lost money over 5 finished jobs gets no bonus", z["usd_equiv"] == 0.0 and "lost money" in z["reasons"][0])
e = C.cash_ev(20, 0.1, minutes=60, opp={"src": "newsrc"}, kind="research")
check("small job: p x net < plan cost, but positive on real cash + bounded strategic",
      e["money_ev_usd"] == round(0.1 * 20 - 0.53, 2) and e["ev_usd"] > e["money_ev_usd"] and e["plan_equiv_usd"] == 5.3
      and 2.0 - 5.3 < 0)
w = C.cash_ev(9.5, 0.245, 600, {"src": "fresh"}, steps=970, step_usd=0.05, kind="code")
check("bonus never above the job's own expected payout: 10 USD promised for 10 h stays a no",
      w["strategic_usd"] <= round(0.245 * 9.5, 2) and w["ev_usd"] < 0)
check("unpaid work: no strategic bonus", C.cash_ev(0, 0.5, minutes=30, opp={"src": "q"}, kind="website")["strategic_usd"] == 0.0)
check("bounty-style call (steps + step price from the spend guard) works",
      C.cash_ev(36.0, 0.21, 90, {"src": "bountyhub"}, steps=154, step_usd=0.05)["plan_equiv_usd"] == 7.7)

print("3. leads judged by the model")
mk = lambda i, contact, ch="email", src="hn_hiring": dict(F._lead("syn:%d" % i, src, "t", "Synthetic request %d" % i,
                                                                  "https://ex.example/%d" % i, "synthetic text %d" % i, contact, ch, ""),
                                                           first=NOW - 3600, status="lead", seen=NOW)
LEADS = [mk(1, "a@synth.example"), mk(2, "b@synth.example"), mk(3, "c@synth.example"), mk(4, "d@synth.example"),
         mk(5, "a@synth.example"), mk(6, "", "fedi_reply", "fedi"), mk(7, "g@synth.example")]
I._mut(lambda d: d["opps"].update({o["id"]: o for o in LEADS}))
V = {1: dict(genuine=True, fit="contract", kind="data", can_do=True, ai_ok="unknown", budget_usd=400, minutes=180, odds="medium",
             recurring=True, owner_needed="", why="real pipeline job"),
     2: dict(genuine=True, fit="employment", kind="code", can_do=True, ai_ok="unknown", odds="low", why="wants an employee"),
     3: dict(genuine=True, fit="contract", kind="website", can_do=True, ai_ok="yes", budget_usd=300, odds="high",
             owner_needed="a signed contract", why="needs a contract"),
     4: dict(genuine=True, fit="contract", kind="research", can_do=True, ai_ok="no", odds="high", why="no agencies or AI"),
     5: dict(genuine=True, fit="contract", kind="data", can_do=True, ai_ok="unknown", budget_usd=500, odds="high", why="same contact"),
     6: dict(genuine=True, fit="contract", kind="website", can_do=True, ai_ok="unknown", budget_usd=None, odds="medium", why="bakery site")}
calls = []


def brain(system, user):
    calls.append(user)
    n = user.count("POST ")
    out = []
    for k in range(1, n + 1):
        oid = int(user.split("POST %d" % k)[1].split("synthetic text ")[1].split()[0])
        if oid in V:
            out.append(dict(V[oid], i=k))
    return out


n = I.judge_leads(brain=brain, now=NOW, batch=10)
st = {k: o["status"] for k, o in I._j()["opps"].items()}
check("one model call for the whole batch", len(calls) == 1)
check("genuine contract request -> act", st["syn:1"] == "lead_act")
check("employment -> skipped", st["syn:2"] == "lead_skip")
check("needs a contract -> owner list", st["syn:3"] == "lead_owner" and I.owner_leads()[0]["id"] == "syn:3")
check("AI / agencies refused -> skipped", st["syn:4"] == "lead_skip")
check("same contact written to once", (st["syn:1"], st["syn:5"]).count("lead_act") == 1)
check("fediverse reply channel works without an email, default budget used",
      st["syn:6"] == "lead_act" and I._j()["opps"]["syn:6"]["cash_ev"]["budget_usd"] == I.LEAD_DEFAULT_USD)
check("no verdict for a post = nothing decided (stays a lead)", st["syn:7"] == "lead" and n == 6)
check("kind kept for calibration", I._j()["opps"]["syn:1"]["work_kind"] == "data" and C._j()["pred"]["syn:1"]["kind"] == "data")
check("no answer from the model = no decision", I.judge_leads(brain=lambda s, u: None, now=NOW) == 0 and I._j()["opps"]["syn:7"]["status"] == "lead")

print("4. act, don't only record")
A = I.act_items(now=NOW)
check("best fresh requests listed with their channel", {a["id"] for a in A} == {"syn:1", "syn:6"}
      and {a["channel"] for a in A} == {"email", "fedi_reply"})
for m in ("kino_register", "kino_commit", "kino_missions", "kino_bounty"):
    sys.modules[m] = types.ModuleType(m)                   # the agenda's other stores: absent here (never the live ones)
sys.modules["kino_bounty"].agenda = lambda: []
import kino_agenda as KAG
KAG.DATES = os.path.join(T, "dates.json")
R, blind = KAG.items(NOW)
ap = [r for r in R if r["kind"] == "apply"]
check("agenda shows them as action items", len(ap) == 2)
check("email row names the address and says he is an AI assistant", any("email to a@synth.example" in r["next"] and "AI assistant" in r["next"] for r in ap))
check("fediverse row says toot with the post url", any('toot with "url" = https://ex.example/6' in r["next"] for r in ap))
json.dump({"sent": [{"to": "Someone <a@synth.example>", "t": NOW + 60}], "received": []}, open(I.MAIL, "w"))
r = I.sync_applied(now=NOW + 120)
check("his sent mail marks the lead applied (+ calibration outcome)", r["applied"] == 1 and I._j()["opps"]["syn:1"]["status"] == "applied"
      and C._j()["out"]["syn:1"]["stages"][0]["stage"] == "applied")
check("an applied lead leaves the action list", "syn:1" not in {a["id"] for a in I.act_items(now=NOW + 120)})
json.dump({"sent": [{"to": "a@synth.example", "t": NOW + 60}], "received": [{"from": "A <a@synth.example>", "t": NOW + 600}]}, open(I.MAIL, "w"))
check("their answer -> answered", I.sync_applied(now=NOW + 700)["answered"] == 1 and I._j()["opps"]["syn:1"]["status"] == "answered")
check("untouched past 10 days -> stale", I.sync_applied(now=NOW + 11 * 86400)["stale"] == 1 and I._j()["opps"]["syn:6"]["status"] == "lead_stale")
I._mut(lambda d: d["opps"].update({"syn:8": dict(mk(8, "h@synth.example"), status="lead_act", first=NOW, cash_ev={"ev_usd": 5})}))
I._mut(lambda d: [d["opps"].__setitem__("done%d" % i, {"id": "done%d" % i, "src": "x", "status": "applied", "applied": NOW})
                  for i in range(I.APPLY_PER_DAY)])
check("at most APPLY_PER_DAY offers a day", I.act_items(now=NOW + 60) == [])

print("5. evaluate on real cash")  # 12-11: amount high enough to pass kino_income.econ (the code gate)
I.set_account("synthboard", "ready", "synthetic")
task = {"id": "t1", "src": "synthboard", "via": "x", "title": "Synthetic CSV clean-up", "url": "https://ex.example/t1", "text": "x",
        "tags": [], "amount": 80.0, "currency": "USD", "rail": "paypal", "pay_state": "escrowed", "grade": "B", "lane": "agent",
        "accept": "human-review", "claims_open": True, "status": "eligible", "first": NOW}
I._mut(lambda d: d["opps"].__setitem__("t1", task))
fake = lambda s, u: {"can_do": True, "why": "easy", "minutes": 5000, "risk": "low", "ai_allowed": "yes", "looks_real": True,
                     "plan": "do it", "kind": "data", "recurring": False}
I.evaluate(n=3, brain=fake)
o = I._j()["opps"]["t1"]
check("old net (plan minutes as money) is negative", o["net"] < 0)
check("real-cash EV keeps it: ready to apply", o["status"] == "ready_to_apply" and o["eval"]["cash_ev"]["ev_usd"] > 0)
check("kind of work stored", o["work_kind"] == "data")
check("live stores untouched (temp paths only)", I.STORE.startswith(T) and C.STORE.startswith(T) and I.MAIL.startswith(T))
print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)
