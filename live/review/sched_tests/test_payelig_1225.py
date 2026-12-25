"""12-25 country-level payment eligibility, fail closed. Synthetic deals in a temp book, fake checkout - no live store,
no network, no money."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_payelig as KP
import kino_brokerage as KB

fails = []
def ok(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

# the table
ok(KP.eligible("FR")[0] is True, "France can pay on Whop")
ok(KP.eligible("us", "promotedby")[0] is True, "US can pay on Promotedby (code case ignored)")
ok(KP.eligible("")[0] is None and "country_needed" in KP.eligible("")[1], "unknown country -> country_needed, never a guess")
ok(KP.eligible("France")[0] is None, "a country NAME is not guessed into a code")
ok(KP.eligible("IR")[0] is False and KP.eligible("RU")[0] is False and KP.eligible("KP")[0] is False, "sanctioned -> refused")
ok(KP.eligible("CU", "promotedby")[0] is False, "sanctioned on every rail")
ok(KP.eligible("UA")[0] is None, "Ukraine without region -> region needed")
ok(KP.eligible("UA", region="Crimea")[0] is False and KP.eligible("UA", region="Kyiv")[0] is True, "Ukraine by region")
ok(KP.eligible("FR", "stripe")[0] is False and "Stripe" in KP.eligible("FR", "stripe")[1], "never Stripe")
ok(KP.eligible("FR", "paypal-ish")[0] is False, "unknown rail refused")
ok(KP.norm("uk") == "GB", "UK -> GB")
ok(KP.rails("DE")["rails"] == ["whop", "promotedby"] and KP.rails("SY")["rails"] == [], "rails list")
ok(KP.state("") == "country_needed" and KP.state("YE") == "unsupported" and KP.state("JP") == "ok", "states")

# the deal book
T = tempfile.mkdtemp(prefix="payelig_")
KB.LOG = os.path.join(T, "kb.log")
BOOK = os.path.join(T, "book.json")
links = []
def fake_checkout(ref, amount, cur, title="", local=None):
    links.append(ref)
    return {"ok": True, "url": "https://whop.example/c/%d" % len(links), "id": "ck_%d" % len(links)}
KB.FLOOR = lambda eur, service=None, uid=None: (eur >= 2.0, 2.0)

did, why = KB.open_deal("https://example.test/req/pay1", "direct", "direct_fee", need="site check", path=BOOK)
ok(bool(did), "deal opened " + str(why))
ok(KB.step(did, "fee_agreed", path=BOOK, evidence="msg 1", amount=20, currency="EUR", basis="upfront") == "", "fee agreed")
r = KB.fee_link(did, 20, "EUR", path=BOOK, checkout=fake_checkout)
ok(not r["ok"] and "country_needed" in r["err"] and r.get("state") == "country_needed" and not links,
   "no country on record -> no link, country_needed")
ok((KB.load(BOOK)["deals"][did].get("pay_state") or {}).get("buyer") == "country_needed", "deal pay_state recorded")
ok("two-letter" in KB.step(did, "payer_country", path=BOOK, evidence="msg 2", who="buyer", country="Iran"), "a name is refused")
ok("buyer or provider" in KB.step(did, "payer_country", path=BOOK, evidence="msg 2", who="cousin", country="IR"), "who checked")
ok(KB.step(did, "payer_country", path=BOOK, evidence="msg 2 'I am in Tehran'", who="buyer", country="ir") == "", "IR recorded")
r = KB.fee_link(did, 20, "EUR", path=BOOK, checkout=fake_checkout)
ok(not r["ok"] and "Iran" in r["err"] and r.get("state") == "unsupported" and not links, "sanctioned buyer -> no link")
ok(KB.step(did, "payer_country", path=BOOK, evidence="msg 3 'actually I pay from Canada'", who="buyer", country="CA") == "",
   "their own correction recorded")
r = KB.fee_link(did, 20, "EUR", path=BOOK, checkout=fake_checkout)
ok(r["ok"] and len(links) == 1, "known served country -> the link")
ok((KB.load(BOOK)["deals"][did].get("pay_state") or {}).get("buyer") == "link_created", "pay_state link_created (Whop answered)")

# 12-25 c: a country gate is not currency / method / merchant / service eligibility
w = KP.eligible("FR")[1]
ok("country check" in w and "card" in w and "currency" in w and "only a link" in w, "a passed country says it is only a country check")
ok("can pay on" not in w, "never 'X can pay' from a country alone")
did2, _ = KB.open_deal("https://example.test/req/pay2", "direct", "direct_fee", need="logo", path=BOOK)
KB.step(did2, "fee_agreed", path=BOOK, evidence="msg 1", amount=15, currency="EUR", basis="upfront")
KB.step(did2, "payer_country", path=BOOK, evidence="msg 2 'I am in Lyon'", who="buyer", country="FR")
ok(KB.pay_gate(KB.load(BOOK)["deals"][did2], "buyer", "whop", BOOK) == "", "FR passes the country gate")
ok((KB.load(BOOK)["deals"][did2].get("pay_state") or {}).get("buyer") == "country_ok", "state is country_ok, not 'ok'")
def fail_checkout(ref, amount, cur, title="", local=None):
    return {"ok": False, "err": "currency not enabled for this company"}
r = KB.fee_link(did2, 15, "EUR", path=BOOK, checkout=fail_checkout)
ok(not r["ok"] and r.get("state") == "link_failed" and "Do not tell them" in r.get("say", ""), "Whop refuses -> link_failed + what not to say")
ok((KB.load(BOOK)["deals"][did2].get("pay_state") or {}).get("buyer") == "link_failed", "link_failed recorded")
ok(not (KB.load(BOOK)["deals"][did2].get("fee") or {}).get("url"), "no url stored when Whop refused")
r = KB.fee_link(did2, 15, "EUR", path=BOOK, checkout=lambda *a, **k: {"ok": True})
ok(not r["ok"] and r.get("state") == "link_failed", "ok without a url is not a link")
r = KB.fee_link(did2, 15, "EUR", path=BOOK, checkout=fake_checkout)
ok(r["ok"] and r.get("url") and (KB.load(BOOK)["deals"][did2].get("pay_state") or {}).get("buyer") == "link_created",
   "retry that Whop accepts -> link_created")
ok("only after provider_fee_link answered ok" in KB.NEXT["commission_due"] and "promise nothing" in KB.PWYW_NEXT["chosen"],
   "his next-step notes wait for the link")

# 12-25 20:18 (ChatGPT, Whop local-payment-methods docs): a created link is not proof a local method works
ok("local method" in w and "currency, amount, pricing type, checkout surface" in w and "merchant's activation" in w
   and "never that a named method will work" in w and KP.LOCAL_METHODS_SOURCE in w,
   "country note: a link is not proof the buyer's local method is open")
ok("may say a payment link is ready" in r.get("say", "") and "Never promise a particular local method" in r.get("say", ""),
   "link_created -> he may say ready, never promise a local method")
did3, _ = KB.open_deal("https://example.test/req/pay3", "direct", "direct_fee", need="logo", path=BOOK)
KB.step(did3, "fee_agreed", path=BOOK, evidence="msg 1", amount=15, currency="EUR", basis="upfront")
KB.step(did3, "payer_country", path=BOOK, evidence="msg 2", who="buyer", country="FR")
_real = KB.fee_link
KB.fee_link = lambda *a, **k: _real(*a, **dict(k, checkout=fake_checkout))
txt = KB.act({"op": "fee_link", "id": did3, "amount": 15}, path=BOOK)
KB.fee_link = _real
ok(txt.startswith("card link for your fee: ") and "Never promise a particular local method" in txt,
   "what he sees back after fee_link carries the local-method caution")
print("ALL OK" if not fails else "FAILED %d" % len(fails))
sys.exit(1 if fails else 0)
