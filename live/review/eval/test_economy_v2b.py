"""test_economy_v2b.py - MONETISATION V2b offline (owner's 10 points, 2026-12-07):
the whole paid-job lifecycle (quote -> verified payment -> job -> quality gate -> revisions -> failure -> refund owed -> refund
recorded -> revenue net), the five money words kept apart, gestures inside a budget, the free allowance by resources,
separate projects, admission before a promise, discontinued plans never invite a renewal.
Temp stores only; no AI, no chat, no payment rail, no push, no mail - nobody real can be reached.
    python review/eval/test_economy_v2b.py
"""
import os, sys, json, time, types, tempfile
H = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.join(H, "..", "..")
sys.path.insert(0, os.path.join(LIVE, "robots"))
sys.path.insert(0, LIVE)

# stubs BEFORE anything imports them: owner pushes, urges, wallet, work diary and the spend store never touch real files
pushed, urged = [], []
sys.modules["kino_urge"] = types.SimpleNamespace(add=lambda who, line: urged.append(line))
sys.modules["kino_wallet"] = types.SimpleNamespace(income=lambda usd, what, ref: 0.0)
sys.modules["kino_work"] = types.SimpleNamespace(diary=lambda line: None)
sys.modules["kino_spend"] = types.SimpleNamespace(_j=lambda: {"spends": []}, _live_holds=lambda d, now: [],
                                                 totals=lambda: {"day": 0.0, "month": 0.0})
ask_log = []
sys.modules["robot_warm"] = types.SimpleNamespace(ask_text=lambda sys_, user, **k: ask_log.append((sys_, user)) or '{"id": null}')

import kino_economy as E
import kino_missions as M
import kino_pay as P
import kino_income as I
import kino_life as KL

tmp = tempfile.mkdtemp()
E.COSTS = os.path.join(tmp, "costs.jsonl")
E.TTS = os.path.join(tmp, "tts.jsonl")
E.CFG = os.path.join(tmp, "cfg.json")
E.STORE = os.path.join(tmp, "eco.json")
E.USAGE = os.path.join(tmp, "usage.json")
M.STORE = os.path.join(tmp, "missions.json")
import kino_recall as _KR, kino_spend_guard as _SG     # 12-23 test isolation: the recall hold and the guard's
_KR.HOLD_FILE = os.path.join(tmp, "recall_hold.txt")     # reservations / capacity files in temp, the guard on its own lock
for _n in ("RES_FILE", "CAP_FILE", "LIMITS_FILE"):
    setattr(_SG, _n, os.path.join(tmp, _SG._NAMES[_n]))
_SG._lock = lambda _x=__import__("kino_state").xlock("kctest_economy_v2b_sg"): _x
__import__("kino_missions")._guard_ok = lambda: False    # as before the move: this temp job book never holds room
M.OUTBOX = os.path.join(tmp, "outbox.json")
P.STORE = os.path.join(tmp, "earnings.json")
I.STORE = os.path.join(tmp, "income.json")
I.LOG = os.path.join(tmp, "income.log")
json.dump({"invoices": []}, open(P.STORE, "w"))
json.dump({"missions": []}, open(M.STORE, "w"))
P.NOTIFY = lambda line: pushed.append(line)
notes = []
KL.add_entry = lambda text, kind, uid=None, data=None: notes.append((uid, text)) or True
M.wake = lambda mid: None
import kino_verify as KV                  # 2026-12-09: the close now has an independent second look (kino_verify.review)
KV.LOG = os.path.join(tmp, "verify.log")  # never the live log
KV.review = lambda *a, **k: {"ok": True, "ran": True, "level": "verified", "points": [], "missing": [], "untried": ""}
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok += bool(cond)
    fail += not cond
    print(("  ok    " if cond else "  FAIL  ") + name)


def fresh():
    E._CC.clear()
    E._LC.clear()


U, C = "client_a", "client_a_c1"          # a non-test uid so the economy counts it - every outward channel is stubbed above
paid_cb, refund_cb = [], []
P.ON_PAID[:] = [lambda x: paid_cb.append(x["ref"])]
P.ON_REFUND[:] = [lambda x: refund_cb.append((x["ref"], x["status"]))]

print("point 10 - the paid-job lifecycle")
ref = P.manual(40, "logo for the bakery", kind="chatjob", method="paypal", cur="EUR", uid=U, cid=C, third=0)
fresh()
check("a quote is not money: received 0 while the card waits", E.revenue()["received_usd"] == 0)
check("an unpaid quote cannot be refunded", not P.refund_due(ref)["ok"])
check("verified payment -> paid + ON_PAID fired", P.paid("kino|earn-%s|x" % ref, 40, "pp-1") and paid_cb == [ref])
fresh()
check("received = 40 after the verified payment", abs(E.revenue()["received_usd"] - 40) < 0.01)
mid = M.create(U, C, "logo for the bakery", ref=ref, eur=40, paid=True)
M.update(mid, status="done", tell="here it is")
check("quality gate: a paid job does NOT close without 'verified'", M.get(mid)["status"] != "done")
M.update(mid, status="done", tell="here it is", verified="opened the PNG: 3 colours, name readable at 64 px")
check("quality gate: closes with what was checked", M.get(mid)["status"] == "done")
for n in range(1, 4):
    r = M.admit(U, C, "make the blue darker %d" % n, judge=lambda u, c, t: mid)
    check("revision %d included (joined the same job)" % n, r["ok"] and r["joined"] and M.get(mid).get("revisions") == n)
    M.update(mid, status="done", verified="checked revision %d" % n)
r = M.admit(U, C, "another change", judge=lambda u, c, t: mid)
check("a 4th change is refused: new scope = a new quote", not r["ok"] and r["why"] == "revisions used")
pushed.clear()
M.update(mid, status="cancelled", note="client unhappy after delivery")
check("a DELIVERED paid job closed later is not auto-refunded", not (P._load()["invoices"][0].get("refund")) and not pushed)

ref2 = P.manual(60, "website for the shop", kind="chatjob", method="paypal", cur="EUR", uid=U, cid=C)
P.paid("kino|earn-%s|x" % ref2, 60, "pp-2")
mid2 = M.create(U, C, "website for the shop", ref=ref2, eur=60, paid=True)
notes.clear()
M.update(mid2, status="stuck", note="hosting provider refused the account")
inv2 = next(x for x in P._load()["invoices"] if x["ref"] == ref2)
check("failure before delivery -> full refund OWED (not done)", (inv2.get("refund") or {}).get("status") == "due"
      and abs(inv2["refund"]["usd"] - 60) < 0.01 and inv2["status"] == "paid")
check("the owner is told (push) and Kino is told never to say 'refunded' yet",
      any("REFUND OWED" in p for p in pushed) and any("never say it is refunded" in t for u, t in notes))
check("refund_due is idempotent", P.refund_due(ref2).get("again"))
fresh()
f = E.funds()
check("funds: a refund owed is COMMITTED, not yet out of received (committed %.2f)" % f["committed_usd"], abs(f["committed_usd"] - 60) < 0.01)
check("funds: available = received - committed - own spend (%.2f)" % f["available_usd"],
      abs(f["available_usd"] - (f["received_usd"] - f["committed_usd"] - f["spent_own_usd"])) < 0.01)
r = P.refund_done(ref2, note="sent back on PayPal")
inv2 = next(x for x in P._load()["invoices"] if x["ref"] == ref2)
check("refund recorded by the owner -> status refunded + ON_REFUND fired", r["ok"] and inv2["status"] == "refunded"
      and refund_cb == [(ref2, "refunded")])
check("refund_done is idempotent", P.refund_done(ref2).get("again") and len(refund_cb) == 1)
check("refund booked once as an expense in the one ledger",
      len([e for e in I._j()["ledger"] if e["kind"] == "expense" and e["ref"] == "refund-" + ref2]) == 1)
fresh()
rv = E.revenue()
check("revenue nets the refund: received 40 (100 paid - 60 back), refunds_done 60",
      abs(rv["received_usd"] - 40) < 0.01 and abs(rv["refunds_done_usd"] - 60) < 0.01 and rv["refunds_due_usd"] == 0)
ref3 = P.manual(30, "flyer", kind="chatjob", method="paypal", cur="EUR", uid=U, cid=C)
P.paid("kino|earn-%s|x" % ref3, 30, "pp-3")
P.refund_due(ref3, 10, why="one page missing")
P.refund_done(ref3)
inv3 = next(x for x in P._load()["invoices"] if x["ref"] == ref3)
fresh()
check("a partial refund keeps the order paid and nets 10 out", inv3["status"] == "paid" and abs(E.revenue()["received_usd"] - 60) < 0.01)
tref = P.manual(5, "flyer", kind="chatjob", method="paypal", cur="EUR", uid="kctest994", cid="kctest994_c")
P.paid("kino|earn-%s|x" % tref, 5, "pp-t")
pushed.clear(); urged.clear()
P.refund_due(tref)
check("a test chat's refund never reaches the owner's phone", not pushed and not urged)

print("point 7 - five money words")
P.manual(25, "a tip for Kino", kind="tip", method="paypal", uid=U, cid=C)
P.manual(80, "menu design", kind="chatjob", method="paypal", cur="EUR", uid=U, cid=C)
fresh()
f = E.funds()
check("a waiting quote or tip is never expected money (expected %.2f)" % f["expected_usd"], f["expected_usd"] == 0)
m = E.metrics()
check("tips are not quotes: quotes_open counts the job card only", m["quotes_open"] == 1 and m["tip_cards_open"] == 1)
check("five words present", all(k in f for k in ("received_usd", "expected_usd", "committed_usd", "available_usd", "profit_30d_usd")))

print("point 6 - gestures inside a budget")
fresh()
ok1, _ = E.gesture_ok(U, 4)
E.gesture_book(U, 4, "first job discount", "rX")
ok2, why2 = E.gesture_ok(U, 12)
okd, whyd = E.gesture_ok("client_z", 9)
check("a 4 EUR gesture is allowed", ok1)
check("then 12 more this month is refused (15 EUR/person/month): %s" % why2, not ok2)
check("one gesture bigger than the day's goodwill room is refused: %s" % whyd, not okd)
check("the owner's and test chats are never blocked", E.gesture_ok("kctest991", 500)[0])
check("goodwill_used counts gestures", E.goodwill_used(U, 30) >= 4)

print("point 1 - free allowance by resources")
fresh()
check("fixed mode (the experiment) = 30", E.free_allowance() == 30)
day = time.strftime("%Y-%m-%d", time.gmtime())
json.dump({"p%d" % i: {"days": {day: 30}} for i in range(10)}, open(E.USAGE, "w"))      # 300 replies
with open(E.COSTS, "w") as fh:
    for i in range(10):
        fh.write(json.dumps({"t": time.time() - 60, "usd": 3.0, "tag": "p%d_1796000000000.log" % i, "m": "sonnet"}) + "\n")
    fh.write(json.dumps({"t": time.time() - 60, "usd": 50.0, "tag": "kino_dream.log", "m": "opus"}) + "\n")   # engines: not talk
json.dump({"free_talk_mode": "budget", "free_talk_usd_day": 30.0}, open(E.CFG, "w"))
fresh()
a = E.allowance_from_budget()
check("cost per reply = members' talk / replies = 0.10 (engines excluded): %s" % a["cost_per_reply_usd"], a["cost_per_reply_usd"] == 0.1)
check("budget mode: 30 USD / 10 people / 0.10 = 30 replies -> %s" % E.free_allowance(), E.free_allowance() == 30)
json.dump({"free_talk_mode": "budget", "free_talk_usd_day": 1.0}, open(E.CFG, "w"))
check("never under the floor of 20 when the budget is tight", E.free_allowance() == 20)
json.dump({"free_talk_mode": "budget", "free_talk_usd_day": 1000.0}, open(E.CFG, "w"))
check("never over the ceiling of 150", E.free_allowance() == 150)
os.remove(E.CFG)

print("point 3 - separate projects")
json.dump({"missions": []}, open(M.STORE, "w"))
g = lambda u: (True, "")
r1 = M.admit("client_b", "client_b_c", "logo for my perfume brand", goodwill=g)
r2 = M.admit("client_b", "client_b_c", "design the bottle label", goodwill=g)
check("a logo and a bottle in the same chat stay two jobs", r1["ok"] and r2["ok"] and r1["mid"] != r2["mid"] and not r2["joined"])
# 12-11 (6888642d "one outcome = one job"): "When unsure, it is separate" was replaced on purpose - the steps of ONE
# outcome are one job, separate only for a genuinely different result
check("the project judge is told: different deliverable = separate, the steps of one outcome = one job",
      any("DIFFERENT deliverable is a separate project" in q and "the steps of ONE outcome are one job" in q
          and "Separate only for a genuinely different result" in q for q, _ in ask_log))

print("point 9 / 2 - admission before a promise")
notes.clear()
r = M.admit("client_c", "client_c_c", "find me a flat", goodwill=lambda u: (False, "today's free room used"))
check("goodwill spent -> refused, no job, and Kino's journal says never claim it", not r["ok"] and not M.for_uid("client_c")
      and any("never say I am working on it" in t for u, t in notes))
json.dump({"missions": [{"id": "m%07d" % i, "uid": "client_d", "cid": "cd", "what": "job %d" % i, "status": "working",
                         "t": time.time(), "log": []} for i in range(M.MAX_OPEN_PER_PERSON)]}, open(M.STORE, "w"))
r = M.admit("client_d", "cd", "one more", judge=lambda u, c, t: None, goodwill=g)
check("the technical workload limit stays (%d active)" % M.MAX_OPEN_PER_PERSON, not r["ok"] and "workload" in r["why"])
src = open(os.path.join(LIVE, "owl_app_server.py"), encoding="utf-8").read()
check("server: no commercial 3-free-jobs cap left in #mission", "len(_free) < 3" not in src and "plusieurs tâches gratuites" not in src)
i_pre, i_held, i_loop = src.find("_pre_ad = {}"), src.find("_outbox_hold(cid, event)\n"), src.find("_ad = _pre_ad.get((k, v))")
check("server: admission runs before the outbox/send step and the marker loop reuses it", 0 < i_pre < i_held < i_loop)
check("server: free plans take their room from kino_economy.free_allowance()", "_KEa.free_allowance()" in src)

print("point 4 - a paid job's follow-up passes ordinary limits")
check("server: the cap falls back to the paid-job care window", 'if _paid_job_care(user, _pu, c.get("id")) and _paid_talk_ok(user, _pu, c, care=True):' in src)   # 12-07: + relevance
check("server: media of a paid job pass the daily media limit (flood guard kept)", src.count("MEDIA_PAID_DAY or not _paid_job_care") == 2)

print("point 8 - discontinued plans")
check("app: the renew banner has no Renew/buy button any more", "b.onclick=()=>buyPkg(best.k)" not in src)
check("app: the plan card says nothing is charged", "Nothing is charged, nothing to cancel" in src)
push = open(os.path.join(LIVE, "owl_push_notifier.py"), encoding="utf-8").read()
check("pushes: no 'Renew in Settings' left for discontinued plans", "Renew in Settings" not in push and "Renouvelez dans R" not in push)

print("\n%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
