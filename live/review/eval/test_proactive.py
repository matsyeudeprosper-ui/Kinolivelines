"""test_proactive.py (2026-12-10, owner: proactive intelligence + real capability awareness) - offline, no model, no money.
Temp stores, own locks, synthetic data only.
  1. capability truth: one live list (kino_catalogue.abilities), every tier present, flags change it, the system prompt carries
     it LAST with its precedence line, and the old overclaims (Kinoverse's own card, calls, "never says I can't") are gone
  2. plans on the board: goal + steps with dependencies; a Kino step outside his abilities is blocked with its other road; a
     step that needs money / their name waits for their yes; the planner can never mark a step done; next steps follow the
     dependencies; #avance <id>.<n> needs proof in the chat; their yes opens consent points; all steps done -> result
  3. quiet thinking: think_due timing; think() with a fake model updates the board and hands at most one 'say'
  4. intentions: kino_intent.add stores it once, with the same ripening and the same 'already said' guard
    python -X utf8 review/eval/test_proactive.py
"""
import os, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_catalogue as KC
import kino_board as KB
import kino_intent as KI

OK = FAIL = 0


def check(name, cond, info=""):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name + ("" if cond else "   <- %s" % (info,)))


D = tempfile.mkdtemp(prefix="proactive_")
KB.BOARD = os.path.join(D, "board.json")
KI.STORE, KI.LOG = os.path.join(D, "intents.json"), os.path.join(D, "intents.log")
KI._LK = threading.RLock()
import kino_recall
kino_recall.close = lambda t, B, bar=0.6, timeout=8.0: [str(t).strip().lower() == str(b).strip().lower() for b in B]

# ---- 1. capability truth
A = KC.abilities(fresh=True)
tiers = {a["tier"] for a in A}
check("every ability has a tier from the list", all(a["tier"] in KC.TIERS for a in A), [a for a in A if a["tier"] not in KC.TIERS])
check("immediate, authorised, provider and impossible tiers all present", {"now", "authorised", "provider", "no"} <= tiers, tiers)
check("phone and paying for others are 'no'", KC.can("phone") == "no" and KC.can("pay_for_them") == "no")
check("a helper only through a provider", KC.can("helpers") in ("provider", "paused"))
check("every closed road carries another road", all(a["alt"] for a in A if a["tier"] == "no"), [a["key"] for a in A if a["tier"] == "no" and not a["alt"]])
check("domain buying is honest: no real registration claimed", KC._real_domains() > 0 or "NO real registration" in KC.capability_block())
_here = KC.HERE
KC.HERE = D
open(os.path.join(D, "kino_domains_off"), "w").close()
check("a flag changes the truth (domains off -> paused)", KC.can("domain_buy") == "paused" or KC.abilities(fresh=True) and KC.can("domain_buy") == "paused")
KC.HERE = _here
KC.abilities(fresh=True)
import kino_one as KO
KO._SYS_CACHE = {} if hasattr(KO, "_SYS_CACHE") else None
sysp = KO.system("fr")
check("the system prompt carries the capability truth", "YOUR REAL CAPABILITIES" in sysp)
# 12-19 (cd503795) / 12-22 (e6fc3977): kino_one.system appends his team (#equipe, "THE TEAM STAYS INTERNAL") to the same
# truth section, after the capability block - so the capability block ends the prompt, or is followed only by the team block
_tail = sysp[sysp.find("never a 'no' to their goal.", sysp.rfind("YOUR REAL CAPABILITIES")) + len("never a 'no' to their goal."):]
check("...LAST, after the personality and know-how (it is the word that stands)",
      sysp.rfind("YOUR REAL CAPABILITIES") > sysp.rfind("THE OFFER") and "never a 'no' to their goal." in sysp
      and (not _tail.strip() or _tail.lstrip().startswith("YOUR TEAM")), _tail[:80])
check("...with its precedence line", "OVERRIDES every other line" in sysp)
for bad in ("KINOVERSE's own account and card", "a concierge never says 'I can't'", "a helper's call", "je peux te la réserver",
            "you provide it (your prepaid card", "Calls, emails, forms"):
    check("old overclaim gone: %r" % bad[:40], bad not in sysp and bad not in KO._KNOW_TEXT)
check("catalogue's own NOT SOLD line points to the live truth", "YOUR REAL CAPABILITIES" in KC.block("en"))

# ---- 2. plans on the board
U = "kctest_plan1"
bid = KB.note(U, {"key": "find-a-job", "need": "out of work since the shop closed", "goal": "a stable income again",
                  "could": "find 5 offers", "road": "now_free"})
check("a need with its goal", KB.items(U)[0].get("goal") == "a stable income again")
plan = [{"step": "write the CV from what they told", "by": "kino", "uses": "write"},
        {"step": "find 10 offers near them", "by": "kino", "uses": "search"},
        {"step": "call the employers", "by": "kino", "uses": "phone", "after": [2]},
        {"step": "send the applications by email for them", "by": "kino", "uses": "email", "after": [1, 2]},
        {"step": "they pick which offers", "by": "them", "after": [2]},
        {"step": "pretend done", "by": "kino", "uses": "write", "status": "done"}]
KB.apply_think(U, {"items": [{"id": bid, "goal": "a stable income again", "plan": plan,
                              "ahead": ["unemployment registration deadline", "x"]}]})
it = KB.items(U)[0]
P = {s["n"]: s for s in it["plan"]}
check("plan stored with dependencies", P[4]["after"] == [1, 2] and P[3]["after"] == [2], it["plan"])
check("a Kino step outside his abilities is blocked, with its other road", P[3]["status"] == "blocked" and "other road" in P[3].get("why", ""), P[3])
check("a step that sends in their name waits for their yes", P[4]["status"] == "needs_yes", P[4])
check("the planner cannot mark a step done", P[6]["status"] == "todo", P[6])
check("'ahead' keeps real points, drops scraps", it["ahead"] == ["unemployment registration deadline"], it["ahead"])
nx = [s["n"] for s in KB.next_steps(it)]
check("next steps follow dependencies (1, 2, 6 now; 4 and 5 wait)", nx == [1, 2, 6], nx)
r = KB.move(U, bid + ".1", "done", "CV written", chat={"msgs": []}, by="kino")
check("step done without proof in the chat -> stays doing", r == (bid + ".1", "doing"), r)
chat = {"msgs": [{"role": "ai", "t": time.time(), "text": "voilà", "file": "cv.pdf"}]}
r = KB.move(U, bid + ".1", "done", "CV PDF sent", chat=chat, by="kino")
check("step done with a file in the chat -> done", r == (bid + ".1", "done"), r)
check("the item moves to 'mission running'", KB.items(U)[0]["status"] == "doing")
r = KB.move(U, bid + ".4", "doing", "", chat=chat, by="kino")
check("Kino cannot open a consent point himself", r == (bid + ".4", "needs_yes"), r)
KB.move(U, bid, "accepted", "their words", by="them")
check("their yes to the plan opens its consent points", next(s for s in KB.items(U)[0]["plan"] if s["n"] == 4)["status"] == "todo")
KB.apply_think(U, {"items": [{"id": bid, "plan": plan}]})
P = {s["n"]: s for s in KB.items(U)[0]["plan"]}
check("a re-plan keeps a proven step done and a given yes", P[1]["status"] == "done" and P[4].get("yes") and P[4]["status"] == "todo", P)
blk = KB.block(U, "en")
check("the mind sees the goal, the NEXT step and how to hold a plan", "really after" in blk and "NEXT" in blk and "PLANS:" in blk, blk[-600:])
check("levels are named (idea / recommendation / agreed plan / mission / result)", "mission running" in blk or "agreed plan" in blk)
for n in (2, 3, 4, 5, 6):
    KB.move(U, "%s.%d" % (bid, n), "done" if n != 3 else "skipped", "https://example.org/x", chat=chat, by="kino" if n != 5 else "them")
check("every step proven -> the item's result is delivered", KB.items(U)[0]["status"] == "done", KB.items(U)[0])
check("only the person verifies", KB.move(U, bid, "verified", "https://x.org", chat=chat, by="kino") == (bid, "done"))

# ---- 3. quiet thinking
U2 = "kctest_plan2"
check("nothing on the board -> no thinking", not KB.think_due(U2))
b2 = KB.note(U2, {"key": "move-flat", "need": "moving flat next month with two kids", "road": "ask_first"})
check("an open item -> thinking due", KB.think_due(U2))


class FakeW:
    calls = []

    def ask_json(self, system, msg, **k):
        FakeW.calls.append(msg)
        return {"items": [{"id": b2, "goal": "a calm move without losing the deposit",
                           "plan": [{"step": "checklist of the move with dates", "by": "kino", "uses": "write"},
                                    {"step": "book the van for them", "by": "kino", "uses": "pay_for_them", "after": [1]}],
                           "ahead": ["school transfer for the kids", "notice letter to the landlord: 1 month in a tense zone"]}],
                "new": None,
                "say": {"kind": "offer", "text": "I thought about your move: the notice letter has a deadline - I can draft it.",
                        "why": "their move next month", "after_h": 3, "look_up": "notice period rules"}}


say = KB.think(FakeW(), U2, about="two kids", last_talk="we move next month", now=time.time())
it2 = KB.items(U2)[0]
check("think() gives the planner the capability truth", "YOUR REAL CAPABILITIES" in FakeW.calls[0])
check("think() stores goal, plan and what lies ahead", it2.get("goal") and len(it2.get("plan") or []) == 2 and len(it2.get("ahead") or []) == 2)
check("...and blocks the van booking it cannot pay (other road)", it2["plan"][1]["status"] == "blocked", it2["plan"][1])
check("think() returns the one thing it chose to bring", say and say["kind"] == "offer")
check("just thought -> not due again", not KB.think_due(U2))
check("silence is a valid answer", KB.think(type("W", (), {"ask_json": lambda s, *a, **k: {"items": [], "say": None}})(), U2) is None)
check("a model failure never raises, says False, retries in about 1 h", KB.think(type("W", (), {"ask_json": lambda s, *a, **k: 1 / 0})(), U2) is False and not KB.think_due(U2) and KB.think_due(U2, time.time() + 3700))

# ---- 4. intentions
P2 = "kctest_person2"
x = KI.add(P2, "offer", say["text"], say["why"], say["after_h"], born="plan")
check("intention stored, born from his planning, ripening later", x and x["born"] == "plan" and x["ripe_t"] > time.time() + 2 * 3600)
check("the same thing is not stored twice", KI.add(P2, "offer", say["text"], "", 0) is None)
check("not ripe before its time", KI.ripe(P2) == [])
check("ripe when its moment comes", [y["text"] for y in KI.ripe(P2, now=time.time() + 4 * 3600)] == [say["text"]])
check("the planner sees what he already intends", say["text"] in KI.intends_text(P2))

print("-- the engineer's tests never touch Kino's budget (owner 12-10)")
import json as _json
import robot_warm as W
_bc, _bb = W._COSTS, W.BUILD_COSTS
W._COSTS, W.BUILD_COSTS = os.path.join(D, "brain_costs.jsonl"), os.path.join(D, "build_costs.jsonl")
try:
    open(W._COSTS, "w").close()
    W._cost_write(_json.dumps({"t": int(time.time()), "m": "sonnet", "usd": 5.0, "job": "build", "src": "test"}) + "\n")
    W._cost_write(_json.dumps({"t": int(time.time()), "m": "sonnet", "usd": 5.0, "job": "eval", "src": "test"}) + "\n")
    check("a build/eval call is written to its own log", len(open(W.BUILD_COSTS).read().splitlines()) == 2)
    check("Kino's cost log never sees it", open(W._COSTS).read() == "")
    W._BGSHARED["t"] = 0
    check("his background day ignores build lines", W._bg_spent_today() == float(W._BGDAY.get(time.strftime("%Y-%m-%d", time.gmtime()), 0.0)))
    _pj = getattr(W._TL, "job", None)
    W._TL.job = "build"
    _cap = W._bg_usd_cap
    W._bg_usd_cap = lambda: -1.0                # his day "full": a build call still is not refused by it
    check("a build call is never refused by his background day", W._budget_ok())
    W._bg_usd_cap = _cap
    W._TL.job = _pj
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    import eval_allowance as EA
    EA.enter()
    check("eval threads always run as build (never Kino's jobs lane)", W._TL.job == "build")
    import kino_spend_guard as SG
    check("the spending guard's build lane is outside Kino's ceilings", SG.lane_of("x", "", "build") == "build")
finally:
    W._COSTS, W.BUILD_COSTS = _bc, _bb
    W._TL.job = None

print("\n%d ok, %d failed  (temp %s)" % (OK, FAIL, D))
sys.exit(1 if FAIL else 0)
