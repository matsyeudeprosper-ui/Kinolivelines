"""test_reconcile.py (2026-12-09, 7-day trial, job 1: reliable payment reconciliation) - offline: temp stores, own locks,
fake reader / matcher (no model), fake Whop / kino_pay, synthetic kctest data. No network, no money, no email.
a. a payment notice counts only when the provider's own signature passed (DKIM / DMARC in the mailbox's first verdict)
b. matched by reference / payer + amount + currency, recorded with evidence; ambiguous -> a check, never a guess
c. states: promised -> requested -> partially_received -> received -> reconciled; partial payments, refunds, fee later
d. overdue: requested and not received by its date -> money_due() with days late
e. net per deal = received net - real cash expenses; plan-equivalent compute shown apart, never subtracted
f. platform payout by PayPal, kino_pay orders (shown, not booked), Whop notices only corroborate, duplicates once"""
import json, os, sys, tempfile, threading, time, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
MODEL_CALLS = []
sys.modules["robot_warm"] = types.SimpleNamespace(ask_json=lambda *a, **k: MODEL_CALLS.append(a) or None)
import kino_sales as K
import kino_register as R
import kino_income as I
import kino_paynotice as N

OK = FAIL = 0


def check(name, cond):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name)


d = tempfile.mkdtemp()
K.OPTOUT, K.STORE, K.LOG = [os.path.join(d, n) for n in ("o.json", "p.json", "l.log")]
K._LK = threading.Lock()
R.DEALS, R._LK, R._PAYLK, R.HERE = os.path.join(d, "deals.json"), threading.RLock(), threading.RLock(), d
R.PAYOUTS, R._POLK = os.path.join(d, "payouts.json"), threading.RLock()
I.STORE, I.LOG = os.path.join(d, "inc.json"), os.path.join(d, "inc.log")
N.STORE, N.LOG, N._LK = os.path.join(d, "notices.json"), os.path.join(d, "n.log"), threading.RLock()
WSTORE = {"checkouts": [], "payments": [{"id": "pay_W77abc", "status": "paid", "mission": "deal:dX", "gross": 10}]}
fw = types.ModuleType("kino_whop")
fw._load = lambda e: WSTORE
sys.modules["kino_whop"] = fw
PSTORE = {"invoices": [{"ref": "a1b2c3d4e5", "usd": 25.0, "cur": "EUR", "status": "waiting", "what": "synthetic order", "payer": ""}]}
sys.modules["kino_pay"] = types.SimpleNamespace(_load=lambda: PSTORE)
sys.modules["kino_mail"] = types.SimpleNamespace(OWNER_EMAIL="owner-kctest@example.invalid")
for p in (R.DEALS, R.PAYOUTS, I.STORE, N.STORE):
    assert p.startswith(d)

A, B, C2, E = ("kctest97%d@example.invalid" % i for i in range(4))
json.dump({"items": []}, open(K.STORE, "w"))
json.dump({"received": [], "sent": []}, open(os.path.join(d, "kino_mail.json"), "w"))
PP_OK = ("mx.google.com; dkim=pass header.i=@paypal.com header.s=pp-dkim1 header.b=abc; spf=pass (google.com: domain of "
         "service@paypal.com designates 1.2.3.4 as permitted sender) smtp.mailfrom=service@paypal.com; dmarc=pass (p=REJECT "
         "sp=REJECT dis=NONE) header.from=paypal.com")
PP_FORGED = ("mx.google.com; dkim=fail header.i=@paypal.com; spf=fail smtp.mailfrom=evil.example; dmarc=fail (p=REJECT) "
             "header.from=paypal.com")


def mk_deal(name, price, ccy, who):
    r = R.deal(name, "synthetic one-page site", price, ccy, ref=who)
    assert r["ok"], r
    with R._LK:
        D = R._deals()
        x = R._find(D, r["id"])
        x["acceptance"] = {"t": time.time(), "quote": "yes", "synthetic": True}
        x["status"] = "accepted"
        R._w(R.DEALS, D)
    return r["id"]


SEQ = [0]


def notice(text, frm="service@paypal.com", auth=PP_OK, subject="You've got money"):
    SEQ[0] += 1
    item = {"id": "<n%d@synthetic.invalid>" % SEQ[0], "from": "PayPal <%s>" % frm, "subject": subject,
            "date": "Wed, 09 Dec 2026 10:00:00 +0000", "text": text, "text_lines": text, "t": time.time(), "auth": auth,
            "auth_gmail": False}
    return N.on_mail(item)


READING = {}
N.READ = lambda n: READING.get(n["id"], {"payment_notice": False, "event": "other"})
N.WHICH = lambda n, r, C: WHICH_ANS.get("v")
WHICH_ANS = {}


def rd(nid, **k):
    j = {"payment_notice": True, "event": "received", "currency": "EUR", "provider": "paypal"}
    j.update(k)
    READING[nid] = j


def state(nid):
    return next(x for x in N._load()["notices"] if x["id"] == nid)


def rev(prefix):
    return round(sum(e["amount"] for e in I._j()["ledger"] if e["kind"] == "revenue" and str(e["ref"]).startswith(prefix)), 2)


# ---------------------------------------------------------------- a. authentication
print("a. only a genuine provider notice counts")
pv, vb, _ = N.authenticate({"from": "service@paypal.com", "auth": PP_OK})
check("genuine PayPal (DKIM + DMARC pass) -> mail-verified", (pv, vb) == ("paypal", "mail"))
pv, vb, why = N.authenticate({"from": "service@paypal.com", "auth": PP_FORGED})
check("forged PayPal sender (DMARC fail) -> counts as nothing", pv == "paypal" and vb is None)
check("no mailbox verdict -> counts as nothing", N.authenticate({"from": "service@paypal.com", "auth": ""})[1] is None)
check("a verdict not written by the mailbox -> nothing",
      N.authenticate({"from": "service@paypal.com", "auth": "spoof.example; dmarc=pass header.from=paypal.com"})[1] is None)
check("look-alike domain paypal.com.evil.example -> not a provider",
      N.authenticate({"from": "service@paypal.com.evil.example", "auth": PP_OK})[0] is None)
check("DKIM pass for another domain -> nothing",
      N.authenticate({"from": "service@paypal.com", "auth": "mx.google.com; dkim=pass header.i=@evil.example; dmarc=fail header.from=paypal.com"})[1] is None)
check("intl.paypal.com subdomain with its own DMARC pass -> verified",
      N.authenticate({"from": "service@intl.paypal.com", "auth": "mx.google.com; dmarc=pass (p=REJECT) header.from=intl.paypal.com"})[1] == "mail")
check("owner forward from his verified Gmail -> owner",
      N.authenticate({"from": "owner-kctest@example.invalid", "auth_gmail": True})[:2] == ("owner", "owner"))
check("owner address without Gmail's DMARC pass -> nothing",
      N.authenticate({"from": "owner-kctest@example.invalid", "auth_gmail": False})[1] is None)
check("an ordinary customer mail is not a notice", N.on_mail({"id": "<c1@x>", "from": A, "text": "paid 80 EUR", "auth": PP_OK}) is None)
check("the owner's mail with no money figure is not kept",
      N.on_mail({"id": "<o1@x>", "from": "owner-kctest@example.invalid", "auth_gmail": True, "text": "hello"}) is None)

dA = mk_deal("Synth A", 80, "EUR", A)
fake = notice("You received 80.00 EUR from %s. Note: %s" % (A, dA), auth=PP_FORGED)
rd(fake, amount="80.00", txn="", payer_email=A)
N.process()
check("forged notice kept as 'unauthenticated', never read, no money",
      state(fake)["state"] == "unauthenticated" and R._find(R._deals(), dA)["status"] == "accepted" and rev("deal:") == 0)

# ---------------------------------------------------------------- c/d. states and overdue
print("c/d. states, request with a due date, overdue")
check("accepted deal -> promised", R.money_state(R._find(R._deals(), dA)) == "promised")
r = R.request_payment(dA, due_t=time.time() - 3 * 86400 - 60, channel="paypal", link="https://example.invalid/pp")
check("request_payment -> requested, due date kept", r["ok"] and R.money_state(R._find(R._deals(), dA)) == "requested")
md = [x for x in R.money_due() if x.get("deal") == dA]
check("past its due date -> overdue in money_due with 3 days late",
      md and md[0]["sub"] == "overdue" and md[0]["days_late"] == 3 and md[0]["amount"] == 80.0)
dB = mk_deal("Synth B", 120, "EUR", B)
R.request_payment(dB, due_days=5)
check("asked but not yet due -> not overdue", not [x for x in R.money_due() if x.get("deal") == dB])
check("request on an unaccepted deal refused", not R.request_payment(R.deal("Synth Z", "x", 10, "EUR", ref=E)["id"])["ok"])

# ---------------------------------------------------------------- b. matching with evidence, partial, fee later
print("b/c. partial payment by reference, then the rest by payer address; fee known later")
n1 = notice("You received a payment of 30.00 EUR from Synth A (%s). Transaction ID: 7AB12345CD. Note: deposit %s" % (A, dA))
rd(n1, amount="30.00", txn="7AB12345CD", payer_email=A, memo="deposit " + dA)
N.process()
x = R._find(R._deals(), dA)
check("partial payment matched by the deal reference -> partially_received",
      state(n1)["state"] == "matched" and R.money_state(x) == "partially_received" and x["paid_amount"] == 30.0)
ev = x["payments"][0]["evidence"]
check("evidence recorded: message id, provider, transaction, date, verified_by mail",
      ev["message_id"] == n1 and ev["provider"] == "paypal" and ev["txn"] == "7AB12345CD" and ev["verified_by"] == "mail" and ev["date"])
check("30 EUR booked as confirmed revenue", rev("deal:%s" % dA) == 30.0)
md = [x for x in R.money_due() if x.get("deal") == dA]
check("still overdue for the 50 EUR left", md and md[0]["amount"] == 50.0)
n2 = notice("You received 50,00 EUR from %s. Fee: 1,95 EUR. Net amount: 48,05 EUR. Transaction ID: 9ZZ55555XY" % A)
rd(n2, amount="50,00", fee="1,95", net="48,05", txn="9ZZ55555XY", payer_email=A)
N.process()
x = R._find(R._deals(), dA)
check("rest matched by the payer's address -> paid, received (first fee unknown)",
      state(n2)["state"] == "matched" and x["status"] == "paid" and R.money_state(x) == "received")
check("fee and net of the 2nd payment read (1.95 / 48.05)", x["payments"][1]["fee"] == 1.95 and x["payments"][1]["net"] == 48.05)
check("no longer overdue once paid", not [y for y in R.money_due() if y.get("deal") == dA and y["sub"] == "overdue"])
k1 = x["payments"][0]["key"]
check("payment_fee: the first fee known -> reconciled", R.payment_fee(dA, k1, 1.17)["ok"] and R.money_state(R._find(R._deals(), dA)) == "reconciled")
check("a fee is not set twice", not R.payment_fee(dA, k1, 2)["ok"])
fees = round(sum(e["amount"] for e in I._j()["ledger"] if e["kind"] == "expense" and str(e["ref"]).startswith("fee:%s" % dA)), 2)
check("fees booked once as real expenses (3.12)", fees == 3.12)

print("b. duplicates, invented figures, mismatches")
n3 = notice("Reminder: you received 50,00 EUR from %s. Transaction ID: 9ZZ55555XY" % A, subject="Receipt")
rd(n3, amount="50,00", txn="9ZZ55555XY", payer_email=A)
N.process()
check("same transaction in another mail -> no second revenue line", rev("deal:%s" % dA) == 80.0 and state(n3)["state"] in ("duplicate", "held", "check"))
dC = mk_deal("Synth C", 60, "EUR", C2)
n4 = notice("You received money from %s. Transaction ID: 1QQ11111QQ" % C2)
rd(n4, amount="60.00", txn="1QQ11111QQ", payer_email=C2)
N.process()
check("an amount the reader gave that is not written in the mail -> check, no money",
      state(n4)["state"] == "check" and rev("deal:%s" % dC) == 0)
n5 = notice("You received 60.00 USD from %s. Transaction ID: 2QQ22222QQ" % C2)
rd(n5, amount="60.00", currency="USD", txn="2QQ22222QQ", payer_email=C2)
N.process()
check("right payer, wrong currency -> check, no money", state(n5)["state"] == "check" and rev("deal:%s" % dC) == 0)
n6 = notice("You received 90.00 EUR from %s. Transaction ID: 3QQ33333QQ. Note: %s" % (C2, dC))
rd(n6, amount="90.00", txn="3QQ33333QQ", payer_email=C2)
N.process()
check("more than outstanding -> not counted, waits as a check", state(n6)["state"] == "check" and rev("deal:%s" % dC) == 0)

print("b. ambiguous: two open deals of the same amount, no reference")
dD = mk_deal("Synth D", 45, "EUR", "kctest9791@example.invalid")
dE = mk_deal("Synth E", 45, "EUR", "kctest9792@example.invalid")
n7 = notice("You received 45.00 EUR from J. Doe. Transaction ID: 4QQ44444QQ")
rd(n7, amount="45.00", txn="4QQ44444QQ", payer_name="J. Doe")
WHICH_ANS["v"] = {"id": dD, "sure": False, "why": "could be either"}
N.process()
check("not sure which -> 'check', nothing booked", state(n7)["state"] == "check" and rev("deal:%s" % dD) == 0 and rev("deal:%s" % dE) == 0)
mc = [y for y in R.money_due() if y["sub"] == "notice_check" and y["notice"] == n7]
check("visible in money_due as notice_check", bool(mc) and "45.0" in mc[0]["what"])
check("resolve to the right deal after asking -> matched, booked once",
      N.resolve(n7, "deal:" + dE, "the customer confirmed by email")["ok"] and rev("deal:%s" % dE) == 45.0 and state(n7)["state"] == "matched")
check("resolve again refused", not N.resolve(n7, "deal:" + dD)["ok"])
n8 = notice("You received 45.00 EUR from Synth D shop. Transaction ID: 5QQ55555QQ")
rd(n8, amount="45.00", txn="5QQ55555QQ", payer_name="Synth D shop")
WHICH_ANS["v"] = {"id": dD, "sure": True, "why": "payer is Synth D"}
N.process()
check("one fitting deal and the reader is sure + exact amount -> matched", state(n8)["state"] == "matched" and rev("deal:%s" % dD) == 45.0)

print("b. refund, test transactions, not payments")
n9 = notice("You sent a refund of 20.00 EUR to %s. Original transaction 7AB12345CD. Refund ID: 6RR66666RR" % A, subject="Refund")
rd(n9, event="refund_sent", amount="20.00", txn="6RR66666RR", original_txn="7AB12345CD", payer_email=A)
N.process()
x = R._find(R._deals(), dA)
check("refund matched to the original payment -> revenue down to 60", state(n9)["state"] == "matched" and rev("deal:%s" % dA) == 60.0
      and x["refunded"] == 20.0 and x["status"] == "paid")
n10 = notice("Sandbox: you received 45.00 EUR. Transaction ID: 8TT88888TT")
rd(n10, amount="45.00", txn="8TT88888TT", test=True)
N.process()
check("a sandbox / test notice -> counts as nothing", state(n10)["state"] == "test")
n11 = notice("Your security code is 123456", subject="Security code")
N.process()
check("not a payment notice -> not_payment", state(n11)["state"] == "not_payment")

print("f. platform payout by PayPal, kino_pay order, Whop, owner forward")
R.payout("bountyhub", "bh777", "pending", gross=100, currency="USD", note="claim accepted")
n12 = notice("You received 95.00 USD from BountyHub. Transaction ID: 9PP99999PP", subject="You've got money")
rd(n12, amount="95.00", currency="USD", txn="9PP99999PP", payer_name="BountyHub")
WHICH_ANS["v"] = {"id": "payout:bountyhub:bh777", "sure": True, "why": "payer is BountyHub"}
N.process()
p = R.payouts("bountyhub")[0]
check("BountyHub payout paid by PayPal -> payout paid (verified by mail), fee 5, net 95",
      state(n12)["state"] == "matched" and p["status"] == "paid" and p["verified_by"] == "mail" and p["fees"] == 5.0 and p["net"] == 95.0)
check("payout revenue booked once (100 gross, 5 fee expense)", rev("payout:bountyhub:bh777") == 100.0)
n13 = notice("You received 25.00 EUR from a buyer. Note: KINO-A1B2C3D4E5. Transaction ID: 0OO00000OO")
rd(n13, amount="25.00", txn="0OO00000OO", memo="KINO-A1B2C3D4E5")
N.process()
check("kino_pay order code -> matched_order (shown for its own confirmation, not booked here)",
      state(n13)["state"] == "matched_order" and rev("order") == 0 and any(y.get("notice") == n13 for y in R.money_due()))
WH_AUTH = "mx.google.com; dkim=pass header.i=@whop.com; dmarc=pass (p=REJECT) header.from=businesses.whop.com"
n14 = notice("Order confirmation: 10.00 USD paid. Payment pay_W77abc", frm="no-reply@businesses.whop.com", auth=WH_AUTH, subject="Order")
rd(n14, amount="10.00", currency="USD", txn="pay_W77abc", provider="whop")
N.process()
check("Whop notice of a payment Whop's record has -> corroborates, never booked twice", state(n14)["state"] == "corroborates")
n15 = N.on_mail({"id": "<fw1@x>", "from": "owner-kctest@example.invalid", "auth_gmail": True, "subject": "Fwd: you've got money",
                 "text": "---------- Forwarded ---------- You received 120.00 EUR from %s. Transaction ID: 3FF33333FF" % B, "t": time.time()})
rd(n15, amount="120.00", txn="3FF33333FF", payer_email=B, provider="paypal")
N.process()
x = R._find(R._deals(), dB)
check("owner-forwarded notice -> deal paid, owner-confirmed",
      state(n15)["state"] == "matched" and x["status"] == "paid" and x["payments"][0]["evidence"]["verified_by"] == "owner")
check("unknown sender figure without a fitting deal -> unmatched",
      (lambda nid: (rd(nid, amount="999.00", txn="ZZ99999ZZ"), N.process(), state(nid)["state"])[2])(
          notice("You received 999.00 EUR. Transaction ID: ZZ99999ZZ")) == "unmatched")

# ---------------------------------------------------------------- e. net per deal
print("e. net profit per deal: real cash only, plan estimate apart")
R.expense(dA, "hosting", 5.0, "EUR", proof="synthetic-invoice-1")
with open(os.path.join(d, "brain_costs.jsonl"), "w") as f:
    f.write(json.dumps({"job": dA, "m": "sonnet", "usd": 2.5}) + "\n")
    f.write(json.dumps({"job": dA, "m": "openai:gpt", "usd": 0.4, "api": True}) + "\n")
nt = R.deal_net(dA)
u = lambda v: round(I.to_usd(v, "EUR"), 2)
check("received = 60 EUR kept after the refund", nt["received_usd"] == u(60))
check("plan-equivalent compute shown (2.5) and NOT subtracted",
      nt["compute_plan_estimate_usd"] == 2.5 and abs(nt["net_usd"] - round(u(60) - u(3.12) - u(5) - 0.4, 2)) <= 0.02)
check("money_state reported in the deal net", nt["money_state"] == "reconciled" and nt["fee_known"])
m = R.money()
check("money(): states counted", m["states"].get("reconciled", 0) >= 1)

check("no model was called in this test (fakes only)", not MODEL_CALLS)
check("nothing written outside the temp folder", all(p.startswith(d) for p in (R.DEALS, R.PAYOUTS, I.STORE, N.STORE)))
print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)
