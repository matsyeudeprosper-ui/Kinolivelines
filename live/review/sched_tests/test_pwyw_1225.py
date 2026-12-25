"""12-25 owner: pay what you want (his own fee only) + strict no debt. Synthetic deals in a temp book, fake Whop payments,
fake checkout - no live store, no network, no money."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_brokerage as KB

# 12-25 payment eligibility (fail closed): these synthetic deals have payers who said they pay from France
_od_1225 = KB.open_deal
def _open_fr_1225(*a, **k):
    did, why = _od_1225(*a, **k)
    if did:
        KB._mut(lambda D: D["deals"][did].setdefault("payer_country", {"buyer": {"country": "FR", "evidence": "test"},
                                                                      "provider": {"country": "FR", "evidence": "test"}})
                if did in D["deals"] else None, k.get("path"))
    return did, why
KB.open_deal = _open_fr_1225

import kino_spend as KSp

fails = []
def ok(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

T = tempfile.mkdtemp(prefix="pwyw_")
KB.LOG = os.path.join(T, "kb.log")
BOOK = os.path.join(T, "book.json")
links = []
def fake_checkout(ref, amount, cur, title=""):
    links.append((ref, amount, cur))
    return {"ok": True, "url": "https://whop.test/c/%d" % len(links), "id": "ck_%d" % len(links)}
def ckof(did):
    return KB.load(BOOK)["deals"][did]["fee"]["checkout"]

def new_deal(lead):
    did, why = KB.open_deal(lead, "local", "coordination_fee", need="cleaning 3x/week", path=BOOK)
    assert did, why
    return did

# --- the happy path: intro -> one invite -> amount -> link -> paid ------------------------------------------------
d1 = new_deal("https://example.test/ad/1")
ok("refused" in KB.act({"op": "step", "id": d1, "step": "pwyw_invited", "evidence": "msg 1", "text": "..."}, BOOK) or
   KB.step(d1, "pwyw_invited", path=BOOK, evidence="m", text="t") != "", "no invitation before delivery")
ok(KB.step(d1, "provider_confirmed", path=BOOK, evidence="provider msg", what="free Monday 13h") == "", "provider confirmed")
ok(KB.step(d1, "buyer_agreed", path=BOOK, evidence="buyer msg") == "", "buyer agreed to the intro")
ok(KB.step(d1, "referred", path=BOOK, evidence="intro sent, both said yes") == "", "introduced")
ok("set by the customer" in KB.step(d1, "fee_agreed", path=BOOK, evidence="x", amount=5, currency="EUR", basis="pwyw"),
   "fee_agreed basis pwyw cannot bypass the invitation")
ok(KB.step(d1, "pwyw_invited", path=BOOK, evidence="msg 2", text="libre de choisir") == "", "one invitation after delivery")
ok("never ask again" in KB.step(d1, "pwyw_invited", path=BOOK, evidence="msg 3", text="again?"), "a second ask is refused")
ok(KB.fee_link(d1, 5, "EUR", path=BOOK, checkout=fake_checkout).get("ok") is False, "no link before they chose")
ok("below" in KB.step(d1, "pwyw_chosen", path=BOOK, evidence="m", words="0,50", amount=0.5, currency="EUR"), "under 1 EUR refused")
ok("owner looks first" in KB.step(d1, "pwyw_chosen", path=BOOK, evidence="m", words="500", amount=500, currency="EUR"), "over cap -> owner")
ok(KB.step(d1, "pwyw_chosen", path=BOOK, evidence="msg 4", words="je vous donne 7 euros", amount=7, currency="EUR") == "",
   "their amount recorded with their words")
D = KB.load(BOOK)["deals"][d1]
ok(D["steps"]["fee_agreed"]["basis"] == "pwyw" and D["steps"]["fee_agreed"]["amount"] == 7, "their amount is the agreed fee")
ok(KB.fee_link(d1, 9, "EUR", path=BOOK, checkout=fake_checkout).get("ok") is False, "link must be exactly their amount")
r = KB.fee_link(d1, 7, "EUR", path=BOOK, checkout=fake_checkout)
ok(r.get("ok") and links[-1] == ("deal:" + d1, 7.0, "eur"), "link for 7 EUR, own ref, no floor check")
ok(KB.board(BOOK)[0].get("pay_what_you_want") == "chosen", "board shows the state")
# pending / failed -> nothing
pend = [{"id": "pay_p", "mission": "deal:" + d1, "checkout": ckof(d1), "status": "pending", "gross": 7.0, "tax": 0, "after_fees": 6.5, "currency": "eur"},
        {"id": "pay_f", "mission": "deal:" + d1, "checkout": ckof(d1), "status": "failed", "gross": 7.0, "tax": 0, "currency": "eur"}]
ok(KB.reconcile_own_fees(BOOK, payments=pend) == [], "pending / failed payment is not money")
ok(KB.load(BOOK)["deals"][d1]["status"] != "completed", "deal not completed on pending money")
paid = pend + [{"id": "pay_1", "mission": "deal:" + d1, "checkout": ckof(d1), "status": "paid", "gross": 7.0, "tax": 1.17, "after_fees": 5.2, "currency": "eur"}]
ok(KB.reconcile_own_fees(BOOK, payments=paid) == [(d1, "paid")], "Whop-confirmed payment settles")
ok(abs(KB.load(BOOK)["deals"][d1]["fee"]["received_net"] - 5.2) < 0.01, "net = charge - tax - fees")
ok(KB.reconcile_own_fees(BOOK, payments=paid) == [], "duplicate event / second reconcile does nothing")
D = KB.load(BOOK)["deals"][d1]
ok(D["status"] == "completed" and D["pwyw"] == "paid" and len(D["steps"]["settlements"]) == 1, "completed once")
ok(abs(D["steps"]["settled"]["amount"] - 5.83) < 0.01, "revenue excludes tax (voluntary money is still taxed)")
ok(abs(D["steps"]["settled"]["fees"] - 0.63) < 0.01, "payment fees recorded")
_c = KB.contribution(D, payments=paid, costs=[], acq=0)
ok(abs(_c["revenue_eur"] - 5.83) < 0.01 and abs(_c["costs"]["payment_fee"] - 0.63) < 0.01, "revenue counted once, fees as cost")
ok("already paid" in KB.step(d1, "pwyw_chosen", path=BOOK, evidence="m", words="10", amount=10, currency="EUR") or
   "completed" in KB.step(d1, "pwyw_chosen", path=BOOK, evidence="m", words="10", amount=10, currency="EUR"), "no change after payment")
part = [dict(paid[-1], refunded=2.0)]
ok(KB.reconcile_own_fees(BOOK, payments=part) == [(d1, "refunded 2.00")], "partial refund reversed")
ok(KB.reconcile_own_fees(BOOK, payments=part) == [], "same partial not reversed twice")
ok(KB.load(BOOK)["deals"][d1]["pwyw"] == "paid", "partly refunded stays paid")
full = [dict(paid[-1], refunded=7.0)]
ok(KB.reconcile_own_fees(BOOK, payments=full) == [(d1, "refunded 5.00")], "later increment reversed (cumulative)")
D = KB.load(BOOK)["deals"][d1]
ok(D["pwyw"] == "refunded" and sum(x["amount"] for x in D["steps"]["settlements"]) == round(5.83 - 7.0, 2), "full refund state")

def paid_deal(lead, amt):
    did = new_deal(lead)
    for st, ev in (("provider_confirmed", {"evidence": "p", "what": "ok"}), ("buyer_agreed", {"evidence": "b"}),
                   ("referred", {"evidence": "intro"}), ("pwyw_invited", {"evidence": "i", "text": "libre"}),
                   ("pwyw_chosen", {"evidence": "c", "words": "x", "amount": amt, "currency": "EUR"})):
        assert KB.step(did, st, path=BOOK, **ev) == "", st
    assert KB.fee_link(did, amt, "EUR", path=BOOK, checkout=fake_checkout)["ok"]
    return did
d5 = paid_deal("https://example.test/ad/5", 10)
ok(KB.reconcile_own_fees(BOOK, payments=[{"id": "s1", "mission": "deal:" + d5, "checkout": ckof(d5), "status": "paid", "gross": 4.0, "currency": "eur"}])
   == [(d5, "short")] and KB.load(BOOK)["deals"][d5]["status"] != "completed", "short payment never settles")
d6 = paid_deal("https://example.test/ad/6", 10)
ok(KB.reconcile_own_fees(BOOK, payments=[{"id": "w1", "mission": "deal:" + d6, "checkout": ckof(d6), "status": "paid", "gross": 10.0, "currency": "usd"}])
   == [(d6, "wrong_currency")] and not KB.load(BOOK)["deals"][d6]["steps"].get("settlements"), "wrong currency never settles")
d7 = paid_deal("https://example.test/ad/7", 10)
ok(KB.reconcile_own_fees(BOOK, payments=[{"id": "r1", "mission": "deal:" + d7, "checkout": ckof(d7), "status": "refunded", "gross": 10.0, "refunded": 10.0,
   "currency": "eur"}]) == [(d7, "refunded_before_settle")] and KB.load(BOOK)["deals"][d7]["status"] != "completed",
   "already refunded payment never settles")
d8 = paid_deal("https://example.test/ad/8", 10)
dup = [{"id": "x1", "mission": "deal:" + d8, "checkout": ckof(d8), "status": "paid", "gross": 10.0, "currency": "eur"}] * 2
ok(KB.reconcile_own_fees(BOOK, payments=dup) == [(d8, "paid")] and
   len(KB.load(BOOK)["deals"][d8]["steps"]["settlements"]) == 1, "same payment id twice -> booked once")
ok(KB.reconcile_own_fees(BOOK, payments=[{"id": "q1", "mission": "deal:" + d8 + ":pfee", "status": "paid", "gross": 10.0,
   "currency": "eur"}]) == [], "a provider-fee payment is never his own fee")

# --- zero: thanked, closed, no link -----------------------------------------------------------------------------------
d2 = new_deal("https://example.test/ad/2")
for st, ev in (("provider_confirmed", {"evidence": "p", "what": "ok"}), ("buyer_agreed", {"evidence": "b"}),
               ("referred", {"evidence": "intro"}), ("pwyw_invited", {"evidence": "i", "text": "libre"})):
    assert KB.step(d2, st, path=BOOK, **ev) == "", st
ok(KB.step(d2, "pwyw_chosen", path=BOOK, evidence="m", words="merci, rien pour l'instant", amount=0, currency="EUR") == "", "zero accepted")
ok(KB.load(BOOK)["deals"][d2]["pwyw"] == "zero_said" and KB.load(BOOK)["deals"][d2]["status"] != "completed", "first zero: not closed yet")
ok(KB.step(d2, "pwyw_min_offered", path=BOOK, evidence="m2", text="même 1 € serait apprécié") == "", "one gentle 1 EUR reply")
ok("only once" in KB.step(d2, "pwyw_min_offered", path=BOOK, evidence="m3", text="again"), "the 1 EUR reply never twice")
ok(KB.step(d2, "pwyw_chosen", path=BOOK, evidence="m4", words="non merci", amount=0, currency="EUR") == "", "second zero closes")
D2 = KB.load(BOOK)["deals"][d2]
ok(D2["status"] == "completed" and D2["pwyw"] == "zero" and "fee_agreed" not in D2["steps"], "zero closes, no fee")
n = len(links)
ok(KB.fee_link(d2, 1, "EUR", path=BOOK, checkout=fake_checkout).get("ok") is False and len(links) == n, "zero -> no link ever")
ok(KB.contribution(D2, payments=[], costs=[], acq=0)["revenue_eur"] == 0, "zero brings no revenue")

# --- a fixed fee already agreed -> no PWYW on top; referral commission -> no PWYW ------------------------------------
KB.FLOOR = lambda eur, svc: (True, 3.99)
d3 = new_deal("https://example.test/ad/3")
for st, ev in (("provider_confirmed", {"evidence": "p", "what": "ok"}), ("buyer_agreed", {"evidence": "b"}),
               ("fee_agreed", {"evidence": "f", "amount": 9.99, "currency": "EUR", "basis": "on_result"}),
               ("referred", {"evidence": "intro"})):
    assert KB.step(d3, st, path=BOOK, **ev) == "", st
ok("already agreed" in KB.step(d3, "pwyw_invited", path=BOOK, evidence="i", text="t"), "no second charge on a fixed fee")
d4 = new_deal("https://example.test/ad/4")
KB._mut(lambda D: D["deals"][d4].update(method="referral_commission"), BOOK)
KB.step(d4, "provider_confirmed", path=BOOK, evidence="p", what="ok")
ok( "only for your own fee" in KB.step(d4, "pwyw_invited", path=BOOK, evidence="i", text="t"), "PWYW only on his own fee")

# --- 12-25 Dot review 2: exact checkout total, one checkout, one payment ------------------------------------------
d10 = paid_deal("https://example.test/ad/10", 10)
ok(KB.reconcile_own_fees(BOOK, payments=[{"id": "e1", "mission": "deal:" + d10, "checkout": ckof(d10), "status": "paid",
   "gross": 12.0, "tax": 2.0, "currency": "eur"}]) == [(d10, "over")] and not KB.load(BOOK)["deals"][d10]["steps"].get("settlements"),
   "gross - tax == due is NOT paid: only the exact tax-inclusive total")
d11 = paid_deal("https://example.test/ad/11", 10)
ok(KB.reconcile_own_fees(BOOK, payments=[{"id": "o1", "mission": "deal:" + d11, "checkout": "ck_other", "status": "paid",
   "gross": 10.0, "currency": "eur"}]) == [(d11, "wrong_checkout")] and KB.load(BOOK)["deals"][d11]["status"] != "completed",
   "a payment from another checkout never settles")
d12 = paid_deal("https://example.test/ad/12", 10)
two = [{"id": "t1", "mission": "deal:" + d12, "checkout": ckof(d12), "status": "paid", "gross": 10.0, "tax": 1.67,
        "after_fees": 7.9, "currency": "eur"},
       {"id": "t2", "mission": "deal:" + d12, "checkout": ckof(d12), "status": "paid", "gross": 10.0, "tax": 1.67,
        "after_fees": 7.9, "currency": "eur"}]
ok(KB.reconcile_own_fees(BOOK, payments=two) == [(d12, "paid"), (d12, "duplicate_payment")], "2nd payment id = duplicate")
D12 = KB.load(BOOK)["deals"][d12]
ok(len(D12["steps"]["settlements"]) == 1 and abs(D12["fee"]["received_net"] - 7.9) < 0.01 and "duplicate" in D12["fee"]["review"],
   "duplicate adds no revenue, flagged for review")
ok(KB.reconcile_own_fees(BOOK, payments=two) == [], "duplicate not re-flagged / re-booked")
_c12 = KB.contribution(D12, payments=two, costs=[], acq=0)
ok(abs(_c12["revenue_eur"] - 8.33) < 0.01, "contribution counts one payment only")
d13 = paid_deal("https://example.test/ad/13", 1)
ok(KB.reconcile_own_fees(BOOK, payments=[{"id": "z1", "mission": "deal:" + d13, "checkout": ckof(d13), "status": "paid",
   "gross": 1.0, "tax": 0.17, "after_fees": 0.0, "fees": 0.83, "currency": "eur"}]) == [(d13, "paid")], "1 EUR paid")
D13 = KB.load(BOOK)["deals"][d13]
ok(abs(D13["fee"]["received_net"]) < 0.01 and D13["pwyw"] == "paid" and "withdrawn" not in json.dumps(D13),
   "zero net still recorded truthfully; paid is never 'withdrawn'")

# --- no debt: client money only from a verified, prepaid, unrefunded budget -----------------------------------------
import kino_missions as KMi
KSp.STORE = os.path.join(T, "spend.json")
KSp.OFF = os.path.join(T, "spend_off")
M = {"m-paid": {"paid": True, "budget_eur": 40.0, "status": "open"}, "m-pend": {"paid": False, "budget_eur": 40.0},
     "m-ref": {"paid": True, "budget_eur": 40.0, "status": "refunded"}}
_g = KMi.get
KMi.get = lambda mid: M.get(mid)
try:
    ok(KSp._check(10, "client_job", "the cleaner's first visit", "m-pend")[0] is False, "pending money is never funds")
    ok(KSp._check(10, "client_job", "the cleaner's first visit", "m-ref")[0] is False, "refunded money is never funds")
    ok(KSp._check(10, "client_job", "the cleaner's first visit", "m-paid")[0] is True, "verified prepaid budget can be spent")
    ok(KSp._check(45, "client_job", "price went up to 45", "m-paid")[0] is False, "over the accepted budget (price change) -> stop")
    ok(KSp._check(10, "client_job", "x", "nope")[0] is False, "no mission -> nothing")
finally:
    KMi.get = _g

# --- first zero, gentle 1 EUR reply, then they give 1 EUR ----------------------------------------------------------
d9 = new_deal("https://example.test/ad/9")
for st, ev in (("provider_confirmed", {"evidence": "p", "what": "ok"}), ("buyer_agreed", {"evidence": "b"}),
               ("referred", {"evidence": "intro"}), ("pwyw_invited", {"evidence": "i", "text": "libre"})):
    assert KB.step(d9, st, path=BOOK, **ev) == "", st
ok("only after" in KB.step(d9, "pwyw_min_offered", path=BOOK, evidence="m", text="1 €"), "no 1 EUR mention before a zero")
KB.step(d9, "pwyw_chosen", path=BOOK, evidence="m", words="rien", amount=0, currency="EUR")
KB.step(d9, "pwyw_min_offered", path=BOOK, evidence="m", text="1 €")
ok(KB.step(d9, "pwyw_chosen", path=BOOK, evidence="m", words="d'accord, 1 €", amount=1, currency="EUR") == "" and
   KB.fee_link(d9, 1, "EUR", path=BOOK, checkout=fake_checkout)["ok"], "1 EUR after the gentle reply -> link")
print("ALL OK" if not fails else "FAILED %d" % len(fails))
