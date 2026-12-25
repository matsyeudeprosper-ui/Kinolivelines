"""owner 12-23 pt 4: the provider's success fee - agreed commission, confirmed booking, verified completion, payment
request, payment confirmation, reconciliation. Synthetic deal in a temp store. Offline part: scripted checkout + payments.
--sandbox: a REAL Whop sandbox checkout (sandbox keys, test card 4242 via customer_e2e_whop_pay.mjs), then Whop's own
payment record settles the deal. No production money, no live deal store."""
import json, os, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "robots"))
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

P = F = 0


def check(name, cond):
    global P, F
    P, F = P + bool(cond), F + (not cond)
    print(("PASS " if cond else "FAIL ") + name)


d = tempfile.mkdtemp()
DP = os.path.join(d, "deals.json")
KB.LOG = os.path.join(d, "b.log")
KB.FLOOR = lambda eur, service=None, buyer=None: (True, 0)
T = 1_800_000_000.0
SPF = os.path.join(d, "sup.json")      # 12-24 fail closed: commission deals need classified registry suppliers
json.dump({"suppliers": {k: {"id": k, "status": "verified", "regulated": {"profession": "", "jurisdiction": "FR",
           "referral_fee": "unknown"}} for k in ("one.test", "two.test", "sbx.test")}}, open(SPF, "w", encoding="utf-8"))
AGR = {"supplier:one.test": {"provider": "supplier:one.test", "fee": {"kind": "percent", "value": 10.0, "currency": ""}}}


def deal(sup="one.test", lead="https://example.test/req/1"):
    did, why = KB.open_deal(lead, "matchmaking", "referral_commission", need="haircut", supplier=sup, buyer="fb:test",
                            now=T, path=DP, path_sup=SPF)
    assert did, why
    return did


calls = []


def fake_checkout(ref, amount, currency, title="", local=None, **k):
    calls.append((ref, amount, currency, dict(local or {})))
    return {"ok": True, "url": "https://sandbox.whop.com/checkout/fake-%d" % len(calls)}


# ---------------------------------------------------------------- gates before any payment request
a = deal()
r = KB.provider_fee_link(a, path=DP, checkout=fake_checkout, agr={})
check("no written agreement -> no fee request", not r["ok"] and "agreement" in r["err"])
r = KB.provider_fee_link(a, path=DP, checkout=fake_checkout, agr=AGR)
check("no confirmed booking -> no fee request", not r["ok"] and "booking" in r["err"])
KB.step(a, "provider_confirmed", now=T, path=DP, evidence="their reply", what="Saturday 10:00")
KB.step(a, "terms_agreed", now=T, path=DP, evidence="their reply", terms="10% of a completed booking")
KB.step(a, "converted", now=T, path=DP, evidence="their booking confirmation", amount_due=4.0, currency="EUR", price=40)
r = KB.provider_fee_link(a, path=DP, checkout=fake_checkout, agr=AGR)
check("no verified completion -> no fee request", not r["ok"] and "completion" in r["err"])
KB.step(a, "delivered", now=T, path=DP, evidence="customer said it was done")
b = deal(lead="https://example.test/req/2")
for s, ev in (("provider_confirmed", {"evidence": "x", "what": "y"}), ("terms_agreed", {"evidence": "x", "terms": "10%"}),
              ("converted", {"evidence": "x", "amount_due": 9.0, "currency": "EUR", "price": 40}),
              ("delivered", {"evidence": "x"})):
    KB.step(b, s, now=T, path=DP, **ev)
r = KB.provider_fee_link(b, path=DP, checkout=fake_checkout, agr=AGR)
check("amount above the agreed 10% is refused (never ask more)", not r["ok"] and "not the agreed fee" in r["err"])
check("no checkout was created by any refused request", calls == [])

# ---------------------------------------------------------------- the request
r = KB.provider_fee_link(a, path=DP, checkout=fake_checkout, agr=AGR, sandbox=True)
check("all four facts on record -> one payment link", r["ok"] and len(calls) == 1)
check("its own Whop ref, exactly the agreed fee", calls[0][0] == "deal:%s:pfee" % a and calls[0][1] == 4.0 and calls[0][2] == "eur")
pf = KB.load(DP)["deals"][a]["provider_fee"]
check("request recorded on the deal", pf["amount"] == 4.0 and pf["link"] and pf["env"] == "sandbox")

# ---------------------------------------------------------------- confirmation + reconciliation
pays = [{"id": "pay_x", "mission": "deal:%s:pfee" % a, "status": "open", "gross": 4.0, "currency": "eur"}]
st = dict(KB.reconcile_provider_fees(path=DP, payments=pays, now=T + 60))
check("unpaid -> asked, nothing settled", st[a] == "asked" and not KB.load(DP)["deals"][a]["steps"].get("settlements"))
pays = [{"id": "pay_s", "mission": "deal:%s:pfee" % a, "status": "paid", "gross": 2.0, "currency": "eur"}]
st = dict(KB.reconcile_provider_fees(path=DP, payments=pays, now=T + 90))
check("short payment -> short, not settled", st[a] == "short" and not KB.load(DP)["deals"][a]["steps"].get("settlements"))
pays = [{"id": "pay_1", "mission": "deal:%s:pfee" % a, "status": "paid", "gross": 4.0, "currency": "eur"},
        {"id": "pay_o", "mission": "deal:%s" % a, "status": "paid", "gross": 99.0, "currency": "eur"}]
st = dict(KB.reconcile_provider_fees(path=DP, payments=pays, now=T + 120))
x = KB.load(DP)["deals"][a]
check("Whop paid -> settled once with the Whop id", st[a] == "paid" and len(x["steps"]["settlements"]) == 1
      and "pay_1" in x["steps"]["settled"]["evidence"] and x["steps"]["settled"]["amount"] == 4.0)
check("a different mission's payment is not counted", x["provider_fee"]["received"] == 4.0)
check("deal completed after the fee is paid", x["status"] == "completed")
KB.reconcile_provider_fees(path=DP, payments=pays, now=T + 180)
check("reconciling again does not double count", len(KB.load(DP)["deals"][a]["steps"]["settlements"]) == 1)
r = KB.provider_fee_link(a, path=DP, checkout=fake_checkout, agr=AGR)
check("no second request once paid", not r["ok"] and len(calls) == 1)
c = KB.contribution(KB.load(DP)["deals"][a], payments=[], costs={}, acq=0)
check("revenue counts the settled fee once", abs(c["revenue_eur"] - 4.0) < 0.01)
pays[0]["refunded"] = 4.0
st = dict(KB.reconcile_provider_fees(path=DP, payments=pays, now=T + 240))
x = KB.load(DP)["deals"][a]
check("refund -> refunded and reversed in the book", st[a] == "refunded" and not x["provider_fee"].get("paid")
      and abs(sum(s["amount"] for s in x["steps"]["settlements"])) < 0.01)

# fixed fee via the agreement, and provider_pays fee_agreed
c2 = deal(sup="two.test", lead="https://example.test/req/3")
for s, ev in (("provider_confirmed", {"evidence": "x", "what": "y"}), ("terms_agreed", {"evidence": "x", "terms": "5 EUR"}),
              ("converted", {"evidence": "x", "amount_due": 5, "currency": "EUR"}), ("result_verified", {"evidence": "x", "what": "booking kept"})):
    KB.step(c2, s, now=T, path=DP, **ev)
r = KB.provider_fee_link(c2, path=DP, checkout=fake_checkout,
                         agr={"supplier:two.test": {"fee": {"kind": "fixed", "value": 5, "currency": "EUR"}}})
check("fixed fee + verified result -> link for 5 EUR", r["ok"] and calls[-1][1] == 5.0)
r = KB.act({"op": "provider_fee_link", "id": "nope"}, path=DP)
check("act op refuses an unknown deal in plain words", r.startswith("refused"))

# ---------------------------------------------------------------- real Whop sandbox
if "--sandbox" in sys.argv:
    import threading, kino_whop as KW
    # own store, own locks, own log: the real sandbox API, never the live files or the live app's locks
    KW._store = lambda env: os.path.join(d, "kino_payments_%s.json" % env)
    KW._LK, KW._CKLK, KW.LOG = threading.RLock(), threading.RLock(), os.path.join(d, "whop.log")
    e = deal(sup="sbx.test", lead="https://example.test/req/sbx-%d" % int(time.time()))
    for s, ev in (("provider_confirmed", {"evidence": "x", "what": "y"}), ("terms_agreed", {"evidence": "x", "terms": "10%"}),
                  ("converted", {"evidence": "x", "amount_due": 1.5, "currency": "USD", "price": 15}),
                  ("delivered", {"evidence": "x"})):
        KB.step(e, s, now=time.time(), path=DP, **ev)
    agr = {"supplier:sbx.test": {"fee": {"kind": "percent", "value": 10.0}}}
    r = KB.provider_fee_link(e, path=DP, agr=agr, sandbox=True)
    check("sandbox: a real Whop sandbox checkout", r.get("ok") and "sandbox.whop.com" in str(r.get("url")))
    if r.get("ok"):
        out = os.path.join(d, "pay")
        os.makedirs(out, exist_ok=True)
        p = subprocess.run(["node", os.path.join(HERE, "customer_e2e_whop_pay.mjs"), out, r["url"], "pfee", "pay", "pfee.%d@example.com" % int(time.time())],
                           capture_output=True, text=True, timeout=300)
        print(p.stdout[-800:], p.stderr[-400:])
        st = {}
        for i in range(12):
            KW._reconcile("sandbox")
            st = dict(KB.reconcile_provider_fees(path=DP, payments=KW._load("sandbox")["payments"]))
            if st.get(e) == "paid":
                break
            time.sleep(10)
        x = KB.load(DP)["deals"][e]
        check("sandbox: Whop confirmed the payment and the deal settled", st.get(e) == "paid" and x["steps"].get("settled"))
        check("sandbox: settled amount = the agreed fee", abs(float((x["steps"].get("settled") or {}).get("amount") or 0) - 1.5) < 0.01)
        print("sandbox deal", e, json.dumps(x.get("provider_fee"))[:300])
print("%d passed, %d failed" % (P, F))
sys.exit(1 if F else 0)
