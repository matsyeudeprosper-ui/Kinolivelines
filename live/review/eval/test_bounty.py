"""test_bounty.py (2026-12-09, Operation First Revenue #1) - offline: temp income store, fake GitHub, fake BountyHub list,
fake brain, fake work room. Synthetic data only, no network, no live lock, no PR.
1. the live BountyHub list: open -> live candidate, exclusive -> needs assignment, claimed -> gone
2. ranking: a fresh funded bounty before a 2019 listing
3. qualify: no brain answer = retry (never a 'no'); a yes = qualified WITH its business case; negative value = declined;
   no work room = later
4. agenda: reviewer waiting first, then the bounty in hand, payout due, ready ones"""
import json, os, sys, tempfile, threading, time, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_income as I
import kino_bounty as KB

OK = FAIL = 0


def check(name, cond):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name)


d = tempfile.mkdtemp()
I.STORE, I.LOG = os.path.join(d, "inc.json"), os.path.join(d, "inc.log")
KB.LOG = os.path.join(d, "b.log")
import kino_calib as KC
KC.STORE = os.path.join(d, "calib.json")          # 2026-12-09: the calibration ledger too (was the live one)
I.set_account("bountyhub", "ready", "synthetic")
ROOM = {"steps": 400}
KB._room = lambda: (dict(ROOM), 0.05)
now = time.time()
fresh = time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime(now - 5 * 86400))


def bh(i, **k):
    x = {"id": "syn%d" % i, "title": "Synthetic bug %d" % i, "htmlURL": "https://github.com/synth/repo%d/issues/%d" % (i, i),
         "repositoryFullName": "synth/repo%d" % i, "issueNumber": i, "issueState": "open", "claimed": False, "solved": False,
         "retracted": False, "isFrozen": False, "deletedAt": None, "amount": "40.00", "totalAmount": "40.00",
         "paymentStatus": "PAID", "assignmentType": "open", "createdAt": fresh, "language": "Python", "body": "synthetic"}
    x.update(k)
    return x


LIST = [bh(1), bh(2, assignmentType="exclusive"), bh(3, claimed=True), bh(4, paymentStatus="PROMISED", amount="10.00",
                                                                          totalAmount="10.00")]
pages = lambda u: {"data": LIST, "hasNextPage": False}

print("1. live list")
r = KB.refresh_bountyhub(fetch=pages)
O = I._j()["opps"]
check("open bounty is a live candidate", O["bountyhub:syn1"]["status"] == "eligible" and O["bountyhub:syn1"]["live"])
check("escrow (PAID) read as funded", O["bountyhub:syn1"]["pay_state"] == "escrowed")
check("exclusive is checked on GitHub first (stays a candidate, marked exclusive)", O["bountyhub:syn2"]["status"] == "eligible" and O["bountyhub:syn2"]["extra"]["assignment"] == "exclusive")
check("claimed one never enters", "bountyhub:syn3" not in O)
LIST[0]["claimed"] = True
KB.refresh_bountyhub(fetch=pages)
check("claimed later -> gone", I._j()["opps"]["bountyhub:syn1"]["status"] == "gone")
LIST[0]["claimed"] = False
I._mut(lambda dd: dd["opps"]["bountyhub:syn1"].update(status="eligible"))

print("2. ranking")
old = {"posted": "2019-03-01", "pay_state": "escrowed", "amount": 40}
check("fresh funded live first", KB._rank(I._j()["opps"]["bountyhub:syn1"]) > KB._rank(old))

print("3. qualify")
GH = {"/repos/synth/repo1": {"default_branch": "main", "language": "Python"},
      "/repos/synth/repo1/issues/1": {"state": "open", "title": "Synthetic bug 1", "body": "x"},
      "/repos/synth/repo4": {"default_branch": "main", "language": "Python"},
      "/repos/synth/repo4/issues/4": {"state": "open", "title": "Synthetic bug 4", "body": "x"}}


def fake_gh(method, path, default=None, **k):
    if path.startswith("/search/issues") and "is%3Amerged" in path:
        return {"total_count": 12}
    if path.startswith("/search/issues"):
        return {"total_count": 0}
    if "/comments" in path:
        return []
    if "/contents/" in path:
        return None
    return GH.get(path, default)


KB._gh_or = fake_gh
YES = {"ai_allowed": "yes", "why": "nothing against AI", "cla": False, "doable": True, "minutes": 60, "odds": "high",
       "plan": "fix + test", "win": "a test proving the fix", "risks": "maintainer slow"}
st, f = KB.qualify(I._j()["opps"]["bountyhub:syn1"], brain=lambda s, u: None)
check("no brain answer = retry, not declined (%s)" % st, st == "retry")
n = KB.qualify_some(n=5, brain=lambda s, u: None)
check("a retry is not marked checked", not (I._j()["opps"]["bountyhub:syn1"].get("bounty") or {}).get("checked"))
st, f = KB.qualify(I._j()["opps"]["bountyhub:syn1"], brain=lambda s, u: dict(YES))
c = f.get("case") or {}
check("a yes is qualified (%s)" % st, st == "qualified")
check("the case is written: eligible, AI, capable, win, profit, odds, honour", all(k in c for k in (
    "eligible", "ai_allowed", "capable", "win", "net_usd", "compute_usd", "p_paid", "expected_usd", "plan", "can_honour")))
check("expected value positive for 40 USD escrow (%s)" % c.get("expected_usd"), c.get("expected_usd", 0) > 0)
st, f = KB.qualify(I._j()["opps"]["bountyhub:syn4"], brain=lambda s, u: dict(YES, minutes=600, odds="medium"))
check("10 USD promised for 10 h of work = declined as not worth it (%s)" % f.get("why"), st == "declined" and "worth" in f["why"])
ROOM["steps"] = 5
st, f = KB.qualify(I._j()["opps"]["bountyhub:syn1"], brain=lambda s, u: dict(YES))
check("no work room -> later, not taken (%s)" % st, st == "later")
ROOM["steps"] = 400
KB.qualify_some(n=5, brain=lambda s, u: dict(YES))
check("qualify_some stores the case", (I._j()["opps"]["bountyhub:syn1"].get("bounty") or {}).get("case", {}).get("expected_usd"))

print("4. agenda")


def mk(dd):
    dd["opps"]["x:rev"] = {"id": "x:rev", "src": "bountyhub", "title": "rev", "status": "pr_open", "amount": 5,
                           "currency": "USD", "bounty": {"review_new": True, "pr_url": "https://example.invalid/pr/1"}}
    dd["opps"]["x:hand"] = {"id": "x:hand", "src": "bountyhub", "title": "hand", "status": "taken", "amount": 5,
                            "currency": "USD", "bounty": {"taken": now}}
    dd["opps"]["x:paid"] = {"id": "x:paid", "src": "bountyhub", "title": "merged", "status": "merged", "amount": 5,
                            "currency": "USD", "bounty": {}}


I._mut(mk)
A = KB.agenda()
kinds = [a["kind"] for a in A]
check("order: review, in hand, payout due, ready (%s)" % kinds, kinds[:3] == ["review", "in_hand", "payout_due"] and "ready" in kinds)
check("every row has a next step", all(a.get("next_step") for a in A))
print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)
