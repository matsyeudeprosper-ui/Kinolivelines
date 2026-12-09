"""test_payments.py (2026-12-09, owner point 5: financial and payment reliability) - offline: temp stores, own locks, fake
Whop API, synthetic kctest data. No network, no money, no email.
1. one checkout per deal under concurrent calls (register level AND kino_whop level)
2. payment must match the agreed amount + currency (held otherwise, never income)
3. refunds / partial refunds / lost disputes / chargebacks reverse once in kino_income; open dispute flagged only
4. one payment reference = one revenue line (Whop sync and manual paid(), whichever first)
5. paid is not completed: the work is still owed until delivery + the customer's confirmation
6. real expenses per deal and its net"""
import json, os, sys, tempfile, threading, time, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_sales as K
import kino_register as R
import kino_income as I
import kino_whop as W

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
R.JUDGE = lambda kind, words, terms: True     # meaning reader faked; identity / time / version stay real code
R.URL_CHECK = lambda url: (200, url) if "live" in url else (404, url)
I.STORE, I.LOG = os.path.join(d, "inc.json"), os.path.join(d, "inc.log")
sys.modules["kino_story"] = types.SimpleNamespace(milestone=lambda *a, **k: None)
sys.modules["kino_chatapp"] = types.SimpleNamespace(invite_link=lambda k: "https://example.invalid/kinochat?k=T")

A, B, C, E = ("kctest98%d@example.invalid" % i for i in range(4))
now = time.time()
json.dump({"items": [{"id": n, "key": n, "name": "Synth " + n, "email": a, "stage": "replied", "country": "FR",
                      "history": [[now - 9e4, "contacted", "replied"]]} for n, a in (("pa", A), ("pb", B), ("pc", C), ("pe", E))]},
          open(K.STORE, "w"))
json.dump({"received": [{"id": "<y%s@example.invalid>" % a[9], "from": a, "subject": "Re: offer", "t": now - 600,
                         "text": "Yes, agreed for 80 EUR, please start"} for a in (A, B, C, E)],
           "sent": [{"to": a, "t": now - 3600, "subject": "offer", "text": "one-page site, 80 EUR"} for a in (A, B, C, E)]},
          open(os.path.join(d, "kino_mail.json"), "w"))


def agreed(ref):
    K.job(ref, scope="one-page site", price="80", currency="EUR", status="agreed")
    R.sync_jobs()
    x = [y for y in R._deals()["deals"] if y["ref"] == ref][0]
    r = R.accept(x["id"], "Yes, agreed for 80 EUR")
    assert r["ok"], r
    return x["id"]


# ---------------------------------------------------------------- 1. one checkout
print("1. one checkout per deal, concurrent calls")
calls = []
fw = types.ModuleType("kino_whop")


def fake_checkout_ref(ref, amt, ccy, **k):
    calls.append(ref)
    time.sleep(0.3)                                   # a slow Whop: the race window
    return {"ok": True, "url": "https://example.invalid/pay/%d" % len(calls), "id": "ch_%d" % len(calls)}


fw.checkout_ref = fake_checkout_ref
WSTORE = {"checkouts": [], "payments": []}
fw._load = lambda e: WSTORE
sys.modules["kino_whop"] = fw
da = agreed("pa")
out = []
ts = [threading.Thread(target=lambda: out.append(R.pay_link("pa"))) for _ in range(5)]
[t.start() for t in ts]
[t.join() for t in ts]
check("5 calls at once -> 1 checkout created (%d)" % len(calls), len(calls) == 1)
check("all 5 got the same link", len({o.get("url") for o in out}) == 1 and all(o["ok"] for o in out))

# kino_whop itself: the real checkout_ref with a fake API, temp store
W._store = lambda e: os.path.join(d, "whop_%s.json" % e)
W.env = lambda: "sandbox"
W.allowed = lambda uid, admin=False: True
W.mission_paid = lambda mid: None
W._over_cap = lambda a, c: False
W._log = lambda t: None
W._CKLK = threading.RLock()
W._LK = threading.RLock()
api_calls = []


def fake_api(e, method, path, body=None, params=None, timeout=30):
    api_calls.append(path)
    time.sleep(0.3)
    return {"purchase_url": "https://example.invalid/w/%d" % len(api_calls), "id": "wch_%d" % len(api_calls)}


W._api = fake_api
W._creds = lambda e: {"account_id": "biz_x"}
wout = []
ts = [threading.Thread(target=lambda: wout.append(W.checkout_ref("deal:dX", 80, "eur"))) for _ in range(4)]
[t.start() for t in ts]
[t.join() for t in ts]
check("kino_whop: 4 concurrent checkout_ref -> 1 Whop checkout (%d)" % len(api_calls), len(api_calls) == 1)
check("kino_whop: the others reuse it", sum(1 for o in wout if o.get("reused")) == 3)

# ---------------------------------------------------------------- 2. amount / currency must match
print("2. amount and currency match")
db = agreed("pb")
check("a free-text payment reference is refused, not even held", R.paid(db, "PAYPAL-777", amount=80)["ok"] is False
      and not R._find(R._deals(), db).get("payment_issue"))
r = R.owner_paid(db, "PAYPAL-777", 60, "EUR")
check("60 paid on an 80 deal (owner-confirmed): held, not income (%s)" % r.get("why"), not r["ok"] and R.money()["received_usd"] == 0)
check("the held payment is visible", R.money()["held_payments_usd"] > 0 and "PAYMENT PROBLEM" in R.block())
r = R.owner_paid(db, "PAYPAL-778", 80, "USD")
check("right number, wrong currency: held", not r["ok"] and R.money()["received_usd"] == 0)
WSTORE["payments"].append({"id": "pay_mm", "mission": "deal:" + da, "status": "mismatch", "gross": 50.0, "currency": "eur"})
R.sync_payments()
x = R._find(R._deals(), da)
check("a Whop mismatch is held on the deal, not paid", x["status"] != "paid" and x.get("payment_issue"))
WSTORE["payments"].clear()

# ---------------------------------------------------------------- 4. one payment reference, one line
print("4. no double revenue")
check("a Whop id Whop does not have is refused", R.paid(db, "whop:pay_b1", amount=80)["ok"] is False)
rev = lambda: [e for e in I._j()["ledger"] if e["kind"] == "revenue"]
WSTORE["payments"].append({"id": "pay_b1", "mission": "deal:" + db, "status": "paid", "gross": 80.0, "currency": "eur", "fees": 3.0, "tax": 0})
check("paid with a Whop record of this deal is received", R.paid(db, "whop:pay_b1", amount=80)["ok"])
R.sync_payments()
R.sync_payments()
check("the same payment through Whop sync books nothing more (%d line)" % len(rev()), len(rev()) == 1)
dc = agreed("pc")
check("one payment reference cannot pay a second deal", R.paid(dc, "whop:pay_b1", amount=80)["ok"] is False)
WSTORE["payments"].clear()

# ---------------------------------------------------------------- 3. refunds / disputes
print("3. refunds, disputes, chargebacks")
WSTORE["payments"].append({"id": "pay_c1", "mission": "deal:" + dc, "status": "paid", "substatus": "succeeded", "gross": 80.0,
                           "currency": "eur", "fees": 3.0, "tax": 0, "refunded": 0})
R.sync_payments()
got = lambda: round(sum(float(e["amount"]) for e in rev() if str(e["ref"]).startswith("deal:" + dc)), 2)
check("Whop payment books 80 once", got() == 80.0)
WSTORE["payments"][-1].update(substatus="partially_refunded", refunded=30.0)
R.sync_payments()
R.sync_payments()
check("partial refund 30 -> 50 kept, once (%s)" % got(), got() == 50.0)
WSTORE["payments"][-1].update(substatus="dispute_warning")
R.sync_payments()
x = R._find(R._deals(), dc)
check("open dispute: flagged, money not yet reversed", x.get("disputed") and got() == 50.0 and R.money()["disputed_usd"] > 0)
WSTORE["payments"][-1].update(substatus="dispute_lost")
R.sync_payments()
R.sync_payments()
x = R._find(R._deals(), dc)
check("lost dispute / chargeback -> 0 kept, deal refunded (%s)" % got(), got() == 0.0 and x["status"] == "refunded")
tot = I.totals()["gross"]
check("kino_income gross agrees: only deal b counts (%s USD)" % tot, abs(tot - I.to_usd(80, "EUR")) < 0.02)
WSTORE["payments"].clear()

# ---------------------------------------------------------------- 5. paid is not completed
print("5. paid != delivered != completed")
x = R._find(R._deals(), db)
check("paid deal: work not completed, listed as still owed", x["work"] != "completed" and "work still owed" in R.block()
      and any(r.get("deal") == db for r in R.register()["active"]))
check("completed before delivery is refused", R.complete(db, "client said thanks")["ok"] is False)
check("after payment, the work moves (delivered) while money stays paid",
      R.move(db, "delivered")["ok"] and R._find(R._deals(), db)["status"] == "paid" and R._find(R._deals(), db)["work"] == "delivered")
check("completed needs evidence: nothing / words they never wrote / a dead address are refused",
      R.complete(db, "")["ok"] is False and R.complete(db, "<ok@example.invalid> 'perfect, thanks'")["ok"] is False
      and R.complete(db, url="https://example.invalid/dead")["ok"] is False)
check("their 'yes' written before the delivery cannot confirm it", R.complete(db, quote="Yes, agreed for 80 EUR")["ok"] is False)
M = json.load(open(os.path.join(d, "kino_mail.json")))
M["received"].append({"id": "<ok@example.invalid>", "from": B, "subject": "Re: site", "t": time.time() + 5, "text": "Perfect, thanks, all good"})
json.dump(M, open(os.path.join(d, "kino_mail.json"), "w"))
check("their confirmation written after the delivery completes it", R.complete(db, quote="Perfect, thanks", ref="<ok@example.invalid>")["ok"])
check("then it is completed", any(r.get("deal") == db for r in R.register()["completed"]) and R.money()["paid_work_not_completed"] == 0)

# ---------------------------------------------------------------- 6. expenses and net
print("6. expenses and net")
R.expense(db, "hosting", 5.0, "EUR", proof="INV-H1")
json.dump({"t": time.time(), "m": "openai:gpt", "usd": 0.4, "job": db}, open(os.path.join(d, "brain_costs.jsonl"), "w"))
open(os.path.join(d, "brain_costs.jsonl"), "a").write("\n" + json.dumps({"t": time.time(), "m": "sonnet", "usd": 1.2, "job": db}) + "\n")
check("compute: 0.4 cash, 1.2 plan estimate", R.compute_cost(db) == {"cash_usd": 0.4, "plan_usd": 1.2, "lines": 2})
check("cash compute booked once", R.book_compute(db) == 0.4 and R.book_compute(db) == 0.0)
n = R.deal_net(db)
want = round(I.to_usd(80, "EUR") - I.to_usd(3, "EUR") - I.to_usd(5, "EUR") - 0.4, 2)
check("deal net = 80 - fee 3 - hosting 5 - compute 0.40 (EUR->USD) = %s (%s)" % (want, n["net_usd"]), abs(n["net_usd"] - want) < 0.02)
check("plan estimate shown apart, not booked", n["compute_plan_estimate_usd"] == 1.2)
print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)
