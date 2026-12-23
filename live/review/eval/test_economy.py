"""test_economy.py - MONETISATION V2 offline: kino_economy (costs, goodwill, fair use, floor, revenue never = promises),
the quality gate, revisions, monthly contracts and the reply door (owl_plans). Temp stores only; no AI, no chat, no payment rail.
    python review/eval/test_economy.py
"""
import os, sys, json, time, tempfile
H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(H, "..", "..", "robots"))
sys.path.insert(0, os.path.join(H, "..", ".."))
import kino_economy as E
import kino_missions as M
import kino_life as KL
import owl_plans as PL

tmp = tempfile.mkdtemp()
E.COSTS = os.path.join(tmp, "costs.jsonl")
E.TTS = os.path.join(tmp, "tts.jsonl")
E.CFG = os.path.join(tmp, "cfg.json")
E.STORE = os.path.join(tmp, "eco.json")
M.STORE = os.path.join(tmp, "missions.json")
M.OUTBOX = os.path.join(tmp, "outbox.json")
PL.USAGE = os.path.join(tmp, "usage.json")
notes = []
KL.add_entry = lambda text, kind, uid=None, data=None: notes.append((uid, text)) or True
M.wake = lambda mid: None
import kino_verify as KV                  # 2026-12-09: the close now has an independent second look (kino_verify.review, a model
KV.LOG = os.path.join(tmp, "verify.log")  # call) - scripted here, as in test_economy_v2b: offline, never a real model
KV.review = lambda *a, **k: {"ok": True, "ran": True, "level": "verified", "points": [], "missing": [], "untried": ""}
import kino_wisdom as _KWis              # a passed close now records what was learned (kino_wisdom) - in temp, own lock
_KWis.STORE, _KWis.LOG = os.path.join(tmp, "wisdom.json"), os.path.join(tmp, "wisdom.log")
_KWis._LOCK = __import__("kino_state").xlock("kctest_economy_wisdom")
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok += bool(cond)
    fail += not cond
    print(("  ok    " if cond else "  FAIL  ") + name)


def fresh():
    E._CC.clear()
    E._LC.clear()


now = time.time()
U, C = "kctest993", "kctest993_c1"
json.dump({"missions": [
    {"id": "mfree", "uid": "alice", "cid": "alice_c", "what": "logo", "status": "working", "t": now - 3600, "log": [], "paid": False, "ref": ""},
    {"id": "mpaid", "uid": "bob", "cid": "bob_c", "what": "site", "status": "working", "t": now - 3600, "log": [], "paid": True, "ref": "r1"},
]}, open(M.STORE, "w"))
with open(E.COSTS, "w") as f:
    for j in ({"t": now - 60, "usd": 0.10, "tag": "alice_1796000000000.log", "m": "sonnet"},
              {"t": now - 60, "usd": 0.30, "tag": "alice_1796000000000.log", "m": "opus"},
              {"t": now - 50, "usd": 0.02, "tag": "alice_1796000000000.log", "m": "haiku", "job": "fairuse"},
              {"t": now - 50, "usd": 0.05, "tag": "alice_1796000000000.log", "m": "sonnet", "job": "media"},
              {"t": now - 40, "usd": 1.00, "tag": "kino_work.log", "m": "sonnet", "job": "mfree"},
              {"t": now - 40, "usd": 2.00, "tag": "kino_work.log", "m": "sonnet", "job": "mfree,mpaid"},
              {"t": now - 30, "usd": 0.50, "tag": "kino_dream.log", "m": "sonnet"},
              {"t": now - 3 * 86400, "usd": 9.0, "tag": "kino_work.log", "m": "sonnet"}):
        f.write(json.dumps(j) + "\n")
fresh()
c = E.costs(1)
check("costs today = only today's lines (4.0 + 0.47 = %.2f)" % c["total"], abs(c["total"] - 3.97) < 0.01)
check("talk vs jobs vs engines split (talk %.2f jobs %.2f engines %.2f)" % (c["talk"], c["jobs"], c["engines"]),
      abs(c["talk"] - 0.47) < 0.01 and abs(c["jobs"] - 3.0) < 0.01 and abs(c["engines"] - 0.5) < 0.01)
check("a shared session is split between its jobs (mfree 2.0, mpaid 1.0)",
      abs(c["per_job"]["mfree"] - 2.0) < 0.01 and abs(c["per_job"]["mpaid"] - 1.0) < 0.01)
check("fair-use and image costs tracked apart (%.2f / %.2f)" % (c["fairuse"], c["media"]), abs(c["fairuse"] - .02) < 1e-6 and abs(c["media"] - .05) < 1e-6)
check("member Opus measured (%.2f)" % c["member_opus"], abs(c["member_opus"] - 0.30) < 1e-6)
check("goodwill counts only FREE jobs (alice 2.0, bob's paid job not)", E.goodwill_used("alice") == 2.0 and E.goodwill_used("bob") == 0)

json.dump({"goodwill_usd_person_week": 1.5, "goodwill_usd_day": 100}, open(E.CFG, "w"))
g1 = E.goodwill_ok("alice")
check("free help per person: over the owner's limit -> no (%s)" % g1[1], not g1[0] and "this person" in g1[1])
check("...another person still can", E.goodwill_ok("carol")[0])
check("the owner is never blocked", E.goodwill_ok("kino")[0])
json.dump({"goodwill_usd_day": 1.0}, open(E.CFG, "w"))
check("global free-help day budget -> no for everyone", not E.goodwill_ok("carol")[0])

json.dump({"overflow_replies_person_day": 2, "overflow_usd_day": 1.0}, open(E.CFG, "w"))
check("fair use: room left -> economical reply allowed", E.overflow_ok("alice", 1)[0])
check("fair use: person's economical room used -> no", E.overflow_ok("alice", 2) == (False, "person"))
json.dump({"overflow_usd_day": 0.01}, open(E.CFG, "w"))
check("fair use: global budget spent (measured) -> no", E.overflow_ok("alice", 0) == (False, "global"))
json.dump({"careful_usd_day": 0.2}, open(E.CFG, "w"))
check("careful Opus for members stops when today's member Opus spend passes the budget", not E.careful_ok())
os.remove(E.CFG)
check("careful Opus allowed under the default budget", E.careful_ok())

# 2026-12-07 (owner: the quote check includes execution, revisions, payment fee and margin): 3 EUR now loses money
# (execution ~1.85 + revision 0.74 + fee 0.45 > 3) -> refused; ~3.86 is the floor; 55 for 50 tiers left 0.13 EUR -> refused
# 12-10 (commercial model): the floor now also carries contingency, refund risk, a minimum profit and the tax inside the price,
# with fees/tax as MEASURED on real card payments - so the exact floor moves with the measurements (~6.3 EUR, ~88 for 50
# tiers on 12-22). The test checks the rule, not a frozen number: under the floor refused, just above it accepted.
_fl, _fl50 = E.check_quote(3)[1], E.check_quote(55, 50)[1]
check("floor: 3 EUR refused (loses money), just above the floor (%.2f) ok" % (_fl or 0),
      not E.check_quote(3)[0] and _fl and not E.check_quote(_fl - 0.5)[0] and E.check_quote(_fl + 0.5)[0])
check("floor with money for others: 55 for 50 tiers refused, just above the floor (%.2f) ok" % (_fl50 or 0),
      not E.check_quote(55, 50)[0] and _fl50 and _fl50 > 50 and E.check_quote(_fl50 + 0.5, 50)[0])
check("quote check fails closed on bad input", E.check_quote("x") == (False, None) and E.check_quote(10, 20) == (False, None))
_b = E.check_quote_full(29)[2]
check("breakdown has execution, revisions, others, fee, tax, profit", all(k in _b for k in (
    "execution_eur", "revisions_eur", "external_eur", "payment_fee_eur", "tax_eur", "expected_profit_eur")))
check("floor with a measured cost: 10 USD cost -> floor above 12 EUR", E.floor_eur(10) > 12)

E.invoices = lambda: [{"ref": "a", "uid": "x", "status": "paid", "paid_usd": 59.0, "usd": 59, "cur": "EUR", "kind": "chatjob"},
                      {"ref": "b", "uid": "y", "status": "waiting", "usd": 120, "cur": "EUR", "t": now, "kind": "chatjob"},
                      {"ref": "c", "uid": "y", "status": "claimed", "usd": 30, "cur": "USD", "kind": "chatjob"},
                      {"ref": "d", "uid": "z", "status": "cancelled", "usd": 40, "cur": "EUR", "kind": "chatjob"},
                      {"ref": "e", "uid": "w", "status": "waiting", "usd": 5, "cur": "EUR", "t": now, "kind": "tip"}]   # V2b: a tip is no quote
rv = E.revenue()
check("received = verified payments only (59.0, not the 120 quote)", rv["jobs_received_usd"] == 59.0)
check("an unanswered quote is not pending money; a 'claimed' payment is (30)", rv["jobs_pending_usd"] == 30.0)
mt = E.metrics()
check("quote acceptance from decided quotes (1 paid / 2 decided = 0.5)", mt["quote_acceptance"] == 0.5)
check("a rate with nothing behind it is None, not 0", E.metrics()["avg_mission_value_usd"] == 59.0 and mt["repeat_buyers"] == 0)
# the member block now carries the catalogue and the currency rule ("XOF, USD, GBP...") - the owner's money stays out of it
_mb = E.block("alice")
check("member block hides the numbers", "Received so far" not in _mb and "NOT money" not in _mb
      and not __import__("re").search(r"\d USD", _mb) and "quote" in _mb)
check("owner block has the real numbers", "Received so far" in E.block("kino") and "NOT money" in E.block("kino"))

# quality gate + revisions + contracts
json.dump({"missions": [{"id": "mq", "uid": U, "cid": C, "what": "website", "status": "working", "t": now - 7200, "log": [],
                         "paid": True, "ref": "rq", "name": "T", "lang": "en"}]}, open(M.STORE, "w"))
r = M.update("mq", status="done")
check("a PAID job without its quality check is NOT closed (%s)" % M.get("mq")["status"], M.get("mq")["status"] == "working" and "NOT closed" in r)
M.update("mq", status="done", verified="opened the page: logo top, 3 colours, contact form sends")
check("with the check it closes, and the check stays in its history", M.get("mq")["status"] == "done"
      and any(x["kind"] == "verify" for x in M.get("mq")["log"]))
for i in range(3):
    ra = M.admit(U, C, "change the colour %d" % i, judge=lambda u, c, t: "mq", goodwill=lambda u: (True, ""))
    M.update("mq", status="done", verified="checked change %d" % i) if i < 2 else None
check("changes to a delivered paid job = included revisions (reopened, %s)" % ra["why"], ra["ok"] and ra["joined"] and M.get("mq")["revisions"] == 3)
r2 = M.update("mq", status="done")
check("after a revision the quality check is needed again", M.get("mq")["status"] == "open" and "NOT closed" in r2)
M.update("mq", status="done", verified="checked")
rb = M.admit(U, C, "one more change", judge=lambda u, c, t: "mq", goodwill=lambda u: (True, ""))
check("a 4th change: not started, he is told to agree scope + quote", not rb["ok"] and "quote" in notes[-1][1])

M.contract_open("mq", 29, "site management", "rq")
check("monthly contract opened, nothing due yet", M.get("mq")["contract"]["active"] and not M.contracts_due())
check("after 30 days the month is due -> bill", [a for m, a in M.contracts_due(now + 31 * 86400)] == ["bill"])
M.contract_billed("mq")
M._mut(lambda d: [x["contract"].update(bill_t=now + 31 * 86400) for x in d["missions"] if x["id"] == "mq"])   # billed on its due day
check("billed -> not billed twice", not M.contracts_due(now + 32 * 86400))
M.contract_paid("mq", "rq2")
k = M.get("mq")["contract"]
check("month paid -> next month in 30 more days", k["bill_t"] == 0 and k["next_t"] > now + 59 * 86400 and "rq2" in k["paid_refs"])
M.contract_billed("mq")
check("a month's card unpaid past 14 days -> end", [a for m, a in M.contracts_due(time.time() + 15 * 86400)] == ["end"])
M.contract_end("mq", "unpaid 14 days")
check("ended contract: he is told, nothing more billed", not M.get("mq")["contract"]["active"] and "ended" in notes[-1][1]
      and not M.contracts_due(now + 99 * 86400))

# the reply door counters (owl_plans)
check("30 free replies for everyone", PL.kino_left("p1", PL.plan_of({"created": now - 99 * 86400}, {})) == 30)
for _ in range(30):
    PL.note_reply("p1", 0, "decouverte")
check("after 30: standard room 0, economical room counted apart", PL.kino_left("p1", "decouverte") == 0 and PL.overflow_today("p1") == 0
      and PL.note_overflow("p1") == 1)
PL.add_extra("p2", 7)
check("credits already owned are kept (30 + 7)", PL.kino_left("p2", "decouverte") == 37)
PL.note_media("p1")
check("an image is not a reply", PL.media_today("p1") == 1 and PL.replies_today("p1") == 30)
check("no plan is sold any more", PL.SOLD == ())

print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
sys.exit(1 if fail else 0)
