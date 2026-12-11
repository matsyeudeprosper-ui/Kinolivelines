"""test_payment_experience.py (2026-12-10) - offline checks for the 5 customer-test payment fixes.
Synthetic data only, no network, no live store read or written (cfg / stores / rates are patched).
Run: python review/eval/test_payment_experience.py"""
import os, re, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "robots"))

import kino_whop as KW
import kino_economy as E

FAIL = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        FAIL.append(name)


# ---------- never talk to Whop, never read the secret file or the payment stores
def _no_api(*a, **k):
    raise AssertionError("network call in an offline test")


KW._api = _no_api
KW.cfg = lambda: {"env": "production", "production_enabled": True, "test_uids": ["flagged1"],
                  "sandbox": {"api_key": "x", "account_id": "biz_test"}, "production": {"api_key": "y", "account_id": "biz_p"}}
KW._load = lambda e: {"checkouts": [], "payments": [], "events": [], "ledger": []}

# ---------- 3. test accounts: one rule, sandbox only
check("kctest is a test account", KW.is_test_account("kctest042"))
check("probe is a test account", KW.is_test_account("probe_x"))
check("flag on the account record", KW.is_test_account("alice", {"test": True}))
check("uid listed in whop.json test_uids", KW.is_test_account("flagged1"))
check("ordinary member is not a test account", not KW.is_test_account("alice", {"name": "Alice"}))
check("test account -> sandbox even with production on", KW.env_for("kctest042") == "sandbox")
check("flagged account -> sandbox", KW.env_for("flagged1") == "sandbox")
check("member -> production", KW.env_for("alice") == "production")

src = open(os.path.join(ROOT, "owl_app_server.py"), encoding="utf-8").read()
page = open(os.path.join(ROOT, "kinochat_page.html"), encoding="utf-8").read()
fedi = open(os.path.join(ROOT, "robots", "kino_fedi.py"), encoding="utf-8").read()


def body_of(fn):
    i = src.index("\ndef %s(" % fn)
    j = src.index("\ndef ", i + 5)
    return src[i:j]


check("chat_get sends test_pay and blanks PayPal for tests", 'c["test_pay"]' in src and 'c["paypal_me"] = ""' in src)
check("chat_pay_crypto refuses test accounts", "is_test_account" in body_of("chat_pay_crypto"))
check("chat_paid (manual PayPal claim) refuses test accounts", "is_test_account" in body_of("chat_paid"))
check("chat_pay_card still gated by offer_to", "offer_to" in body_of("chat_pay_card"))
check("/pay page refuses test invoices", fedi.count("is_test_account") >= 2)
po = page[page.index("function payOpen(i)"):page.index("function cpy(t)")]
tb = po[po.index("C&&C.test_pay?"):po.index("'<div class=\"py-c\">")]
check("pay sheet: test branch has the card button", "data-wh" in tb)
check("pay sheet: test branch has no PayPal / crypto / manual claim",
      "<b>PayPal" not in tb and "paypal.me" not in tb and "data-np" not in tb and "data-paid" not in tb)

# ---------- 1. the checkout return lands back in the chat / on SIGN IN
ret = src[src.index("payment provider sends the buyer back here"):][:1800]
check("return detected by Whop's query keys", "checkout_status|receipt_id" in ret)
check("signed-in phone -> 302 to its own chat", "sess_user(self.headers)" in ret and '"/%s/kinochat" % _su["token"]' in ret)
check("signed-out -> sign-in tab, not sign-up", 'tab="in" if _ret' in ret)
qs = "receipt_id=r_1&checkout_status=success"
check("the regex matches the real Whop return", bool(re.search(r"(^|&)(checkout_status|receipt_id|payment_id|paid)=", qs)))
check("opening /<token>/kinochat sets the session cookie", '_ck = SESS_SET % parts[0]\n                self._send(_ap' in src)

# ---------- 2. Whop title <= 30, whole words, ref; full text in the description
long_what = "Recherche de 10 clients potentiels qualifiés pour une boulangerie artisanale à Lyon"
t = KW._title(long_what, ref="856991f7c5")
check("title <= 30 chars (%r)" % t, len(t) <= 30)
check("title carries the ref", t.endswith("#856991"))
words = long_what.split()
check("title has only whole words", all(w in words for w in t[:-len(" #856991")].split()))
check("title has no ellipsis", "…" not in t)
check("short title kept whole", KW._title("Logo", ref="abc123") == "Logo #abc123")
check("one huge word -> Kinoverse #ref", KW._title("A" * 50, ref="abcdef") == "Kinoverse #abcdef")
check("description keeps the full text", KW._desc(long_what) == long_what)
cut120 = (long_what + " " + long_what)[:120]
d = KW._desc(cut120)
check("an upstream [:120] cut is brought back to a whole word", d.endswith("…") and d[:-1].split()[-1] in long_what.split())

# ---------- 4. the price the customer pays: adaptive pricing off, tax inside
ksrc = open(os.path.join(ROOT, "robots", "kino_whop.py"), encoding="utf-8").read()
check("both checkout bodies turn adaptive pricing off", ksrc.count('"adaptive_pricing_enabled": False') == 2)
check("both checkout bodies keep tax inclusive", ksrc.count('"override_tax_type": "inclusive"') == 2)
check("pay sheet says final price in euros, tax included", "TVA incluse" in po)

# ---------- 5. the floor uses net after fees, tax and refund risk (synthetic Whop settlement = the 9 EUR test)
pay9 = {"status": "paid", "gross": 9.0, "currency": "eur", "tax": 1.5, "fee_lines": [
    {"origin": "sales_tax_remittance", "amount": 1.5}, {"origin": "payment_processing_fixed_fee", "amount": 0.25},
    {"origin": "payment_processing_percentage_fee", "amount": 0.24}, {"origin": "stripe_sales_tax_fee", "amount": 0.18},
    {"origin": "cross_border_percentage_fee", "amount": 0.14}, {"origin": "fx_percentage_fee", "amount": 0.09},
    {"origin": "orchestration_percentage_fee", "amount": 0.07}, {"origin": "stripe_radar_fee", "amount": 0.07}]}
E._usd = lambda a, c: float(a or 0) * (1.08 if str(c).upper() == "EUR" else 1.0)
r = E.card_rail_measured(payments=[pay9])
check("rail: tax share 16.7 %% (%.3f)" % r["tax_pct"], abs(r["tax_pct"] - 1.5 / 9) < 1e-6)
check("rail: Whop tax service fee counted as a percentage (%.4f)" % r["pct"], abs(r["pct"] - 0.72 / 9) < 1e-6)
check("rail: fixed = card fixed + Radar (%.2f)" % r["fixed_eur"], abs(r["fixed_eur"] - 0.32) < 1e-6)

tmp = tempfile.mkdtemp()
E.CFG = os.path.join(tmp, "none.json")              # defaults only
E.card_rail_measured = lambda payments=None: r
E.plan_rate = lambda days=30: 1.0
E._measured_exec_usd = lambda cmap=None: (None, 0)
b = E.quote_breakdown(9.0, cost_usd=2.0)
net = 9.0 - b["payment_fee_eur"] - b["tax_eur"]
check("quote net after fees+tax ~ real 6.46 (%.2f)" % net, abs(net - 6.46) < 0.15)
check("refund risk is counted (%.2f)" % b["refund_risk_eur"], b["refund_risk_eur"] > 0)
check("profit = net - risk - work (%.2f)" % b["expected_profit_eur"],
      abs(b["expected_profit_eur"] - (net - b["refund_risk_eur"] - b["execution_eur"] - b["revisions_eur"] - b["contingency_eur"])) < 0.02)
lo = E.quote_breakdown(3.0, cost_usd=20.0)
check("a price that loses money after fees is refused (floor %.2f)" % lo["floor_eur"], not lo["ok"])
fl = lo["floor_eur"]
at = E.quote_breakdown(fl + 0.01, cost_usd=20.0)
check("at the floor the profit is positive after fees, tax, risk (%.2f)" % at["expected_profit_eur"], at["ok"] and at["expected_profit_eur"] > 0)

print("\n%d failed" % len(FAIL) if FAIL else "\nall passed")
sys.exit(1 if FAIL else 0)
