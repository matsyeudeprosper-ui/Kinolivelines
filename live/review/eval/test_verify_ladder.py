"""test_verify_ladder.py (2026-12-09, owner: "HTTP 200 proves accessible, not that the site fulfils the customer's requirements").
Offline: temp deal store + temp income store, own locks, fake eyes / finger / requirement split / independent review / test
runner / brain. Synthetic data only; no network, no browser, no real model (robot_warm is replaced by one that refuses).
1. ladder rules: each stage only with its own kind of evidence, on top of the stages it needs
2. deals: 200 -> accessible only; model down -> unset; broken finger -> not tested; partial requirements -> not met with the
   concrete gaps; incomplete review -> fail closed; scope hash mismatch -> fail closed; all met -> completed (verified)
3. customer words after delivery -> delivered / requirements met / accepted by the customer; fresh verification re-used
4. bounties: change type by files, behaviour code needs real tests, docs/config a syntax check, a new test proven
   (fails on the unchanged code, passes with the change), partial / unsure blocked with gaps, the bounty ladder
5. desk text"""
import json, os, sys, tempfile, threading, time, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))


def _no_model(*a, **k):
    raise RuntimeError("no real model in tests")


sys.modules["robot_warm"] = types.SimpleNamespace(ask_json=_no_model)
import kino_register as R
import kino_income as I
import kino_bounty as KB

OK = FAIL = 0


def check(name, cond):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name)


d = tempfile.mkdtemp()
R.DEALS, R._LK, R._PAYLK, R.HERE = os.path.join(d, "deals.json"), threading.RLock(), threading.RLock(), d
R.PAYOUTS = os.path.join(d, "payouts.json")
I.STORE, I.LOG = os.path.join(d, "inc.json"), os.path.join(d, "inc.log")
KB.LOG = os.path.join(d, "b.log")
R.URL_CHECK = lambda url: (200, url) if "live" in url else (404, url)
R.JUDGE = lambda kind, words, terms: True
CALLS = {"split": 0, "review": 0, "eyes": 0, "touch": 0}
SCOPE = "One-page site for a bakery: opening hours, a contact form that sends, a map, readable on a phone."
REQS = {"requirements": [{"text": "opening hours shown", "check": "content"}, {"text": "contact form sends", "check": "touch"},
                         {"text": "map shown", "check": "look"}, {"text": "readable on a phone", "check": "mobile"}]}
MODE = {"split": "ok", "eyes": "ok", "touch": "ok", "review": "all"}


def f_split(scope, msg):
    CALLS["split"] += 1
    return REQS if MODE["split"] == "ok" else None


def f_eyes(url, q):
    CALLS["eyes"] += 1
    if MODE["eyes"] == "down":
        return "could not look: browser missing", None
    return "phone: hours, form, map visible. computer: same.", {"answered": True, "defects": []}


def f_touch(url, expect):
    CALLS["touch"] += 1
    S = {"tried": 6, "effect": 6, "nothing": [], "broken": [], "meant_ok": [], "meant_bad": [], "defects": []}
    if MODE["touch"] == "broken":
        S.update(effect=5, nothing=["Send"], defects=['"Send" does not work'])
    if MODE["touch"] == "script":
        S.update(defects=["script error: x is undefined"])
    return "tapped 6 things", S


def f_review(scope, reqs, ev):
    CALLS["review"] += 1
    if MODE["review"] == "down":
        return None
    V = [{"id": q["id"], "met": True, "seen": "seen on the phone"} for q in reqs]
    if MODE["review"] == "partial":
        V[1] = {"id": "r2", "met": False, "seen": "", "gap": "the form shows no confirmation and nothing is sent"}
    if MODE["review"] == "incomplete":
        V = V[:2]
    return {"verdicts": V}


R.SPLIT, R.EYES, R.TOUCH, R.REVIEW = f_split, f_eyes, f_touch, f_review


def new_deal(n, work="delivered", hash_ok=True):
    did = R.deal("Synthetic Bakery %d" % n, SCOPE, 150, ref="buyer%d@example.invalid" % n)["id"]
    D = R._deals()
    x = R._find(D, did)
    h = R.scope_hash(SCOPE)
    D.setdefault("offers", []).append({"id": "of%d" % n, "v": 1, "key": did, "deal": did, "price": 150, "currency": "EUR",
                                       "scope_hash": h, "scope": SCOPE, "sent_t": 1000, "msg": "mail:1000", "channel": "email"})
    x["acceptance"] = {"t": 1100, "offer": "of%d" % n, "v": 1, "scope_hash": h if hash_ok else "0" * 16, "scope": SCOPE,
                       "price": 150, "currency": "EUR"}
    x["status"] = "accepted"
    x["work"] = work
    x["history"] += [[1100, "proposed", "accepted"]] + ([[int(time.time()) - 60, "work", "delivered"]] if work == "delivered" else [])
    R._w(R.DEALS, D)
    return did


def lad(did):
    return R._find(R._deals(), did).get("ladder") or {}


print("1. ladder rules")
x = {}
check("accessible cannot be set before produced", "needs produced" in R._ladder_put(x, "accessible", "http", "code", {}))
check("requirements met cannot be set with http evidence", "cannot be set" in R._ladder_put(x, "requirements_met", "http", "code", {}))
check("accepted needs delivered first", "needs" in R._ladder_put(x, "accepted", "customer", "customer", {}))
check("tested cannot be set by the customer", "cannot be set" in R._ladder_put(x, "tested", "customer", "customer", {}))
check("produced with an artifact is fine", R._ladder_put(x, "produced", "artifact", "code", {}) == "" and "produced" in x["ladder"])
R._ladder_put(x, "accessible", "http", "code", {})
R._ladder_drop(x, "produced", "gone")
check("a dropped stage takes the later ones with it", x["ladder"] == {})

print("2. deals")
did = new_deal(1)
r = R.verify_delivery(did, url="https://example.invalid/dead")
check("a dead address: nothing set, not ok", r["ok"] is False and lad(did) == {})
MODE["split"] = "down"
r = R.verify_delivery(did, url="https://example.invalid/live")
check("HTTP 200 with the model down -> accessible only (fail closed)", r["ok"] is False and set(lad(did)) == {"produced", "accessible"})
check("...the accessible stage says it proves only that it opens", "not that it does" in lad(did)["accessible"]["evidence"]["note"])
check("...and 200 alone never completes", R.complete(did, url="https://example.invalid/live")["ok"] is False
      and R._find(R._deals(), did)["work"] == "delivered")
MODE["split"] = "ok"
MODE["eyes"] = "down"
r = R.verify_delivery(did, url="https://example.invalid/live")
check("eyes cannot look -> not tested, not assumed", r["ok"] is False and "tested" not in lad(did) and "accessible" in lad(did))
MODE["eyes"] = "ok"
MODE["touch"] = "broken"
r = R.verify_delivery(did, url="https://example.invalid/live")
check("the finger finds a dead button -> not tested, the gap named", "tested" not in lad(did) and any("Send" in g for g in r["gaps"]))
MODE["touch"] = "script"
MODE["review"] = "partial"
n_split = CALLS["split"]
r = R.verify_delivery(did, url="https://example.invalid/live")
check("a script error alone does not block 'tested'", "tested" in lad(did))
check("partial requirements -> requirements met unset", r["ok"] is False and "requirements_met" not in lad(did))
check("...with the concrete gap of the unmet requirement", any("r2" in g and "confirmation" in g for g in r["gaps"]))
check("the requirement checklist is re-used for the same agreed scope (no second split)", CALLS["split"] == n_split)
c = R.complete(did, url="https://example.invalid/live")
check("complete() refuses with what to fix", c["ok"] is False and "To fix" in c["why"] and "r2" in c["why"])
MODE["touch"] = "ok"
MODE["review"] = "incomplete"
r = R.verify_delivery(did, url="https://example.invalid/live")
check("an incomplete independent answer -> fail closed", r["ok"] is False and "requirements_met" not in lad(did))
MODE["review"] = "down"
check("the independent check down -> fail closed", R.verify_delivery(did, url="https://example.invalid/live")["ok"] is False)
MODE["review"] = "all"
c = R.complete(did, url="https://example.invalid/live")
y = R._find(R._deals(), did)
check("all requirements met by the independent check -> completed (verified)", c["ok"] and y["work"] == "completed"
      and y["completed"]["how"] == "verified")
check("...requirements met judged by the independent model check, delivered = handover",
      lad(did)["requirements_met"]["judge"] == "independent model check" and lad(did)["delivered"]["kind"] == "handover")
check("...each requirement kept with its evidence", len(lad(did)["requirements_met"]["evidence"]["requirements"]) == 4)
check("...not 'accepted' until the customer says so", "accepted" not in lad(did))
d2 = new_deal(2, hash_ok=False)
r = R.verify_delivery(d2, url="https://example.invalid/live")
check("scope text not matching the accepted hash -> nothing checked", r["ok"] is False and "hash" in r["why"] and lad(d2) == {})
d3 = new_deal(3, work="accepted")
check("verified before the handover -> requirements met, not delivered",
      R.verify_delivery(d3, url="https://example.invalid/live")["ok"] and "delivered" not in lad(d3))
D = R._deals()
R._find(D, d3)["work"] = "delivered"
R._find(D, d3)["history"].append([int(time.time()), "work", "delivered"])
R._w(R.DEALS, D)
n_rev = CALLS["review"]
c = R.complete(d3)
check("a fresh verification on record completes it after the handover (no second review)", c["ok"] and CALLS["review"] == n_rev
      and "delivered" in lad(d3))

print("3. the customer's words")
d4 = new_deal(4)
json.dump({"received": [{"id": "<m4@example.invalid>", "from": "buyer4@example.invalid", "subject": "site",
                         "text": "All good, the site is perfect, thanks", "date": time.strftime("%a, %d %b %Y %H:%M:%S +0000", time.gmtime())}]},
          open(os.path.join(d, "kino_mail.json"), "w"))
c = R.complete(d4, quote="the site is perfect", ref="<m4@example.invalid>")
L = lad(d4)
check("their own words after the delivery -> completed", c["ok"] and R._find(R._deals(), d4)["work"] == "completed")
check("...delivered, requirements met and accepted judged by the customer",
      all(L.get(s, {}).get("kind") == "customer" for s in ("delivered", "requirements_met", "accepted")))
check("...nothing code/model-judged invented", "tested" not in L and "accessible" not in L)
c = R.complete(did, quote="the site is perfect", ref="<m4@example.invalid>")
check("another customer's words do not accept this deal", c["ok"] is False and "accepted" not in lad(did))

print("4. bounties")
check("change type: code -> behaviour", KB.change_type(["src/lib.py"]) == "behaviour")
check("change type: docs", KB.change_type(["README.md", "docs/guide.html"]) == "docs")
check("change type: config", KB.change_type(["settings.yaml", ".gitignore"]) == "config")
check("change type: mixed -> behaviour, unknown -> behaviour", KB.change_type(["a.md", "b.go"]) == "behaviour"
      and KB.change_type(["x.weird"]) == "behaviour")
O = {"id": "github:v1", "bounty": {"facts": {"issue": 1, "repo": "synthetic/repo", "issue_title": "t", "issue_body": "b"}}}
YES = {"requirements": "met", "correct": "yes", "tests": "adequate", "security": "ok", "quality": "good", "text_honest": "yes",
       "ship": "yes", "change_type": "behaviour", "gaps": []}
chk = {"status": "checks_only", "runs": [{"kind": "check", "cmd": "python -m py_compile 'lib.py'", "rc": 0, "s": 0.1, "out": ""}]}
ok, v = KB.verify(O, "+x = 1\n", ["lib.py"], [], chk, "text", brain=lambda s, u: dict(YES))
check("behaviour code with only a syntax check -> blocked", ok is False and "real tests" in v["fix"])
ok, v = KB.verify(O, "+word\n", ["README.md"], [], chk, "text", brain=lambda s, u: dict(YES, change_type="docs"))
check("a docs change with a syntax check -> ok", ok is True and v["level"]["enough"])
ok, v = KB.verify(O, "-# teh\n+# the\n", ["lib.py"], [], chk, "text", brain=lambda s, u: dict(YES, change_type="typo"))
check("a typo in a code file (reviewer, small diff) -> a syntax check is enough", ok is True and v["level"]["change_type"] == "typo")
ok, v = KB.verify(O, "+x\n", ["lib.py"], [], dict(chk, status="passed"), "text",
                  brain=lambda s, u: dict(YES, requirements="partial", correct="unsure", gaps=["the second case is not handled"]))
check("partial / unsure -> blocked, the gaps named", ok is False and "second case" in v["fix"] and "requirements: partial" in v["fix"]
      and "unsure" in v["fix"])
ok, v = KB.verify(O, "+x\n", ["lib.py"], [], dict(chk, status="passed"), "text", brain=lambda s, u: {})
check("no answer from the checker -> blocked", ok is False)
work, base = os.path.join(d, "job"), os.path.join(d, "base1")
for p_ in (work, base):
    os.makedirs(p_)
    open(os.path.join(p_, "lib.py"), "w").write("x = 1\n")
open(os.path.join(work, "test_fix.py"), "w").write("def test_x(): pass\n")
BEFORE = {"rc": 1}


def hands(cmd, timeout):
    if cmd.startswith("if (Get-Command"):
        return {"code": 0, "out": ""}
    if "import pytest" in cmd:
        return {"code": 0, "out": ""}
    if "_before" in cmd and "test_fix" in cmd:
        return {"code": BEFORE["rc"], "out": "1 failed", "s": 0.2}
    return {"code": 0, "out": "1 passed", "s": 0.2}


KB.HANDS = hands
rec = KB.run_tests(work, ["lib.py", "test_fix.py"], base=base)
check("a new test that fails before and passes after is proven", rec["new_tests"] and rec["new_tests"][0]["proven"]
      and rec["level"] == "new_test_proven")
check("...the unchanged copy is cleaned up", not os.path.exists(work + "_before"))
check("...and said in the PR's tests section", "fails, as it should" in KB.tests_section(rec))
BEFORE["rc"] = 0
rec = KB.run_tests(work, ["lib.py", "test_fix.py"], base=base)
check("a new test that already passes before proves nothing", rec["new_tests"][0]["proven"] is False)
I._mut(lambda dd: dd["opps"].update({"github:v1": {"id": "github:v1", "title": "Synthetic issue", "status": "taken", "bounty": {}}}))
KB._bl_write("github:v1", [("produced", "code", {"diff_sha": "a1"}), ("accessible", "code", {"diff_sha": "a1"}),
                           ("tested", "code", {"level": "checks_only"})], ("requirements_met", "the second case is not handled"), "a1")
I._mut(lambda dd: dd["opps"]["github:v1"]["bounty"].update(verify={"ok": False, "verdict": {"gaps": ["the second case is not handled"]}}))
o = I._j()["opps"]["github:v1"]
bl = KB.bounty_ladder(o)
check("bounty ladder: tested reached, requirements met missing", bl["tested"] and not bl["requirements_met"])
lines = KB.ladder_lines()
check("bounty line names the missing stage and the gap", lines and "MISSING: requirements met" in lines[0] and "second case" in lines[0])
KB._bl_write("github:v1", [("produced", "code", {"diff_sha": "b2"})], None, "b2")
check("a new change starts the ladder again", list(k for k, v_ in KB.bounty_ladder(I._j()["opps"]["github:v1"]).items() if v_) == ["produced"])
KB._bl_write("github:v1", [("delivered", "code", {})])
check("delivered cannot skip the stages before it", not KB.bounty_ladder(I._j()["opps"]["github:v1"])["delivered"])
for st in ("accessible", "tested", "requirements_met", "delivered"):
    KB._bl_write("github:v1", [(st, "code", {})])
I._mut(lambda dd: dd["opps"]["github:v1"].update(status="merged"))
check("merged by the maintainers -> accepted", KB.bounty_ladder(I._j()["opps"]["github:v1"])["accepted"]["judge"].startswith("maintainers"))

print("5. desk text")
t = R.ladder_text()
check("the desk text has the ladder header", t.startswith("VERIFICATION LADDER"))
check("an open deal shows what is missing and the next step", "deal %s" % d2 in t and "MISSING" in t and "NEXT:" in t)
check("a completed + accepted deal is not listed", "deal %s " % d4 not in t)
check("bounties are shown under the deals", "bounty github:v1" in t)
check("no emojis", all(ord(ch) < 0x2000 for ch in t))

print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)
