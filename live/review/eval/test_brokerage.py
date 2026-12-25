"""synthetic tests: kino_brokerage (deal book) + kino_suppliers (registry) + kino_contact_find intermediary release.
Temp stores only, fake model / fetch / payments / costs - no network, no live store, no live lock."""
import json, os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots"))
import kino_brokerage as KB, kino_suppliers as KS, kino_contact_find as CF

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
DP, SP, G = os.path.join(d, "deals.json"), os.path.join(d, "sup.json"), os.path.join(d, "gates.json")
KB.LOG, KS.LOG, CF.LOG = os.path.join(d, "b.log"), os.path.join(d, "s.log"), os.path.join(d, "c.log")
json.dump({}, open(G, "w"))
T = 1_800_000_000.0

# ---------------------------------------------------------------- suppliers
page = ("Acme Movers - removals across Lyon and Paris. Contact: hello@acme-movers.example. Partner programme: we pay 10% "
        "of the first job to any referrer, paid 30 days after the move.")
fetch = lambda url: {"status": "ok", "text": page, "final": url}
check("supplier without website refused", KS.add({"name": "No Site"}, path=SP) is None)
check("supplier added as candidate", KS.add({"name": "Acme Movers", "website": "https://acme-movers.example",
                                              "services": ["removals"], "lead_id": "L1"}, by="muse", now=T, path=SP) is True)
check("same supplier again keeps one record", KS.add({"name": "Acme", "website": "https://www.acme-movers.example/x"},
                                                     by="dot", now=T, path=SP) is False)
S = KS.load(SP)["suppliers"]
check("one id per host, claims per partner", list(S) == ["acme-movers.example"] and set(S["acme-movers.example"]["claims"]) == {"muse", "dot"})
good = {"exists": True, "name": "Acme Movers", "services": ["removals"], "coverage": ["Lyon", "Paris"], "availability": "unknown",
        "price_for_buyer": "unknown", "terms": [{"type": "referral", "detail": "10% of first job", "quote": "we pay 10% of the first job to any referrer", "url": "https://acme-movers.example"},
                                                {"type": "wholesale", "detail": "20% off", "quote": "twenty percent wholesale discount", "url": "https://acme-movers.example"}],
        "contact": {"channel": "email", "detail": "hello@acme-movers.example", "url": "https://acme-movers.example"},
        "quality": {"score": 3, "evidence": "site"}, "concerns": "", "why": "real firm",
        "regulated": {"profession": "", "jurisdiction": "FR", "referral_fee": "unknown", "why": "movers"}}
KS.round_(T + 10, path=SP, ask=lambda s, u: good, fetch=fetch)
s = KS.load(SP)["suppliers"]["acme-movers.example"]
check("verified after its own page check", s.get("status") == "verified")
vt = [t for t in s.get("terms") or [] if t.get("verified")]
check("only the term quoted on the page counts", len(vt) == 1 and vt[0]["type"] == "referral")
check("contact kept only as printed", s["contact"]["detail"] == "hello@acme-movers.example")
seen = []
m = KS.match("I need movers in Lyon", ask=lambda sy, u: (seen.append(u), {"ranked": [{"id": "acme-movers.example", "fit": 4, "why": "Lyon"}]})[1], path=SP)
check("match is blind to commission", "10%" not in seen[0] and "referr" not in seen[0].lower())
check("match result carries terms + disclosure", m["ranked"] and "say so to the buyer" in m["ranked"][0]["disclose"])
check("empty registry -> no model call", KS.match("x", ask=lambda *a: 1 / 0, path=os.path.join(d, "empty.json"))["ranked"] == [])
KS.add({"name": "Ghost", "website": "https://ghost.example"}, now=T, path=SP)
for i in range(4):
    KS.round_(T + 100 + i * 7 * 3600, path=SP, ask=lambda s, u: {"exists": False, "why": "no such firm"}, fetch=fetch)
g = KS.load(SP)["suppliers"]["ghost.example"]
check("failed checks stop after TRIES", int(g.get("tries") or 0) <= KS.TRIES and g.get("status") != "verified")

# ---------------------------------------------------------------- deals
check("bad mode refused", KB.open_deal("L1", "broker", "coordination_fee", path=DP, gates=G)[0] is None)
check("margin refused while separate payments are preferred",
      "separate payments" in KB.open_deal("L1", "managed", "subcontract_margin", path=DP, gates=G)[1])
check("direct_fee needs own work", KB.open_deal("L1", "matchmaking", "direct_fee", path=DP, gates=G)[0] is None)
did, why = KB.open_deal("L1", "matchmaking", "referral_commission", supplier="acme-movers.example", now=T, path=DP, gates=G, path_sup=SP)
check("deal opened", did and why == "")
check("same lead+supplier -> same deal", KB.open_deal("L1", "matchmaking", "referral_commission", supplier="acme-movers.example", path=DP, gates=G, path_sup=SP)[0] == did)
check("no promise before supplier confirms", not KB.can_promise(KB.load(DP)["deals"][did]))
check("buyer_agreed refused before provider_confirmed", "supplier" in KB.step(did, "buyer_agreed", evidence="mail 1", path=DP))
check("step without evidence refused", "missing" in KB.step(did, "provider_confirmed", path=DP))
check("provider confirmed", KB.step(did, "provider_confirmed", evidence="their mail 12-20", what="free on 01-05, 400 EUR", path=DP) == "")
check("can promise now", KB.can_promise(KB.load(DP)["deals"][did]))
check("refer refused before disclosure", "earn" in KB.step(did, "referred", evidence="intro mail", path=DP, path_sup=SP))
KB.step(did, "disclosed", text="I get 10% of the first job from Acme", path=DP)
check("12-24 fail closed: commission from a supplier not in the registry -> refused at open",
      KB.open_deal("L2", "matchmaking", "referral_commission", supplier="unknown-firm", path=DP, gates=G, path_sup=SP)[0] is None)
KS._mut(lambda dd: dd["suppliers"].update({"noterms.example": {"id": "noterms.example", "status": "verified", "terms": [],
        "regulated": {"profession": "", "jurisdiction": "FR", "referral_fee": "unknown"}}}), SP)
did2, _ = KB.open_deal("L2", "matchmaking", "referral_commission", supplier="noterms.example", path=DP, gates=G, path_sup=SP)
KB.step(did2, "provider_confirmed", evidence="m", what="ok", path=DP)
KB.step(did2, "disclosed", text="I get a commission", path=DP)
check("commission never assumed without written terms", "written" in KB.step(did2, "referred", evidence="intro", path=DP, path_sup=SP))
check("refer allowed with verified registry terms", KB.step(did, "referred", evidence="intro mail", path=DP, path_sup=SP) == "")
KB.step(did, "converted", evidence="Acme mail: job booked", amount_due=40, currency="EUR", path=DP)
c = KB.contribution(KB.load(DP)["deals"][did], payments=[], costs={}, acq=0)
check("expected commission is not revenue", c["revenue_eur"] == 0 and c["expected_not_counted_eur"] == 40)
check("settled needs a positive amount", "amount" in KB.step(did, "settled", evidence="bank", amount=0, currency="EUR", path=DP))
KB.step(did, "delivered", evidence="buyer: moved fine", path=DP)
KB.step(did, "settled", evidence="bank line 01-30", amount=40, currency="EUR", path=DP)
KB.cost(did, "supplier", 5, "gift card", path=DP)
x = KB.load(DP)["deals"][did]
c = KB.contribution(x, payments=[], costs={"deal:" + did: 2.0}, acq=3.0)
check("completed after delivery + settlement", x["status"] == "completed")
check("contribution = settled - AI - acquisition - supplier", c["revenue_eur"] == 40 and abs(c["contribution_eur"] - (40 - 1.86 - 3 - 5)) < 0.01)
# own fee through Whop
did3, _ = KB.open_deal("L3", "direct", "direct_fee", now=T, path=DP, gates=G)
calls = []
CO = lambda ref, a, c, title: (calls.append((ref, a, c)), {"ok": True, "url": "https://pay.example/x"})[1]
KB.FLOOR = lambda eur, service: (float(eur) >= 2.0, 2.0)          # scripted honest floor (no economy read)
check("12-22: no card link before the fee is agreed", not KB.fee_link(did3, 90, "EUR", path=DP, checkout=CO)["ok"] and not calls)
check("12-22: fee_agreed below the floor is refused", "floor" in KB.step(did3, "fee_agreed", evidence="mail 1", amount=1, currency="EUR",
                                                                        basis="upfront", path=DP))
check("12-22: fee_agreed needs a known basis", "basis" in KB.step(did3, "fee_agreed", evidence="m", amount=90, currency="EUR", basis="x", path=DP))
check("12-22: fee agreed upfront", KB.step(did3, "fee_agreed", evidence="mail 2", amount=90, currency="EUR", basis="upfront", path=DP) == "")
check("12-22: a link for another amount than agreed is refused", not KB.fee_link(did3, 80, "EUR", path=DP, checkout=CO)["ok"])
r = KB.fee_link(did3, 90, "EUR", path=DP, checkout=CO)
check("fee link for own fee, ref deal:<id>", r["ok"] and calls == [("deal:" + did3, 90.0, "eur")])
# on result: the link only after the result is verified; provider-funded: the customer never gets a link
dr, _ = KB.open_deal("L3r", "direct", "coordination_fee", now=T, path=DP, gates=G)
KB.step(dr, "fee_agreed", evidence="chat", amount=4.99, currency="EUR", basis="on_result", path=DP)
check("12-22: on_result -> no link before result_verified", "verified" in KB.fee_link(dr, 4.99, "EUR", path=DP, checkout=CO)["err"])
check("12-22: negotiated needs a real lower price", "lower" in KB.step(dr, "negotiated", evidence="sms", before=85, after=100, currency="EUR", path=DP))
check("12-22: negotiated 100 -> 85 recorded", KB.step(dr, "negotiated", evidence="sms", before=100, after=85, currency="EUR", path=DP) == "")
KB.step(dr, "result_verified", evidence="booking mail", what="appointment confirmed", path=DP)
check("12-22: on_result -> link once verified", KB.fee_link(dr, None, "EUR", path=DP, checkout=CO)["ok"])
dp, _ = KB.open_deal("L3p", "direct", "coordination_fee", now=T, path=DP, gates=G)
check("12-22: provider_pays needs their written terms", "terms" in KB.step(dp, "fee_agreed", evidence="x", amount=0, currency="EUR",
                                                                          basis="provider_pays", path=DP))
KB.step(dp, "terms_agreed", evidence="provider mail", terms="5 EUR per booked client", path=DP)
KB.step(dp, "fee_agreed", evidence="provider mail", amount=0, currency="EUR", basis="provider_pays", path=DP)
check("12-22: provider-funded -> no card link to the customer", "provider pays" in KB.fee_link(dp, 0, "EUR", path=DP, checkout=CO)["err"])
check("no card link for a commission deal", not KB.fee_link(did, 10, path=DP, checkout=lambda *a, **k: 1 / 0)["ok"])
pay = [{"mission": "deal:" + did3, "status": "paid", "gross": 108.0, "tax": 18.0, "after_fees": 86.5, "refunded": 0, "currency": "eur"}]
KB.step(did3, "delivered", evidence="client ok", path=DP)
c3 = KB.contribution(KB.load(DP)["deals"][did3], payments=pay, costs={}, acq=0)
check("Whop fee: revenue excl. tax, payment fee counted", c3["revenue_eur"] == 90 and c3["costs"]["payment_fee"] == 3.5)
m = KB.milestone(DP, payments=pay, costs={}, missions=[], acq=0)
check("milestone counts profitable completed deals (Whop-paid one too)", m["profitable"] == 2 and m["goal"] == 10)
did4, _ = KB.open_deal("L4", "direct", "direct_fee", path=DP, gates=G)
KB.step(did4, "delivered", evidence="x", path=DP)
check("delivered but unpaid is not in the milestone", did4 not in [y["id"] for y in KB.milestone(DP, payments=pay, costs={}, missions=[], acq=0)["deals"]])
check("published deal book has no buyer", all("buyer" not in y for y in KB.published(DP)))
check("act: open via action", "open" in KB.act({"op": "open", "lead": "L5", "mode": "local", "method": "coordination_fee"}, path=DP))

# ---------------------------------------------------------------- contact_find: intermediary leads enter the pipeline
now = T
hot = {"klass": "confirmed_hot", "found": now - 60}
im = {"klass": "rejected", "klass_why": "nothing he sells fits", "found": now - 60, "posted": now - 3600,   # 12-22 gate audit: a release needs the post date
      "intermediary": {"viable": True, "mode": "local", "provider_needed": "movers in Lyon", "margin_view": "coordination fee"}}
no = dict(im, intermediary={"viable": False, "mode": "none"})
check("intermediary lead is wanted", CF.wanted(im) and not CF.wanted(no))
order = [u for u, r in CF.due({"a": no, "b": im, "c": hot}, now)]
check("due: hot first, then intermediary, non-viable out", order == ["c", "b"])
gs = {"release": True, "partner_release": True, "off_board_with_email": False}
imc = dict(im, reach={"state": "discovered", "channel": "email", "detail": "boss@firm.example", "off_board_ok": True})
check("intermediary lead with a verified door is releasable", CF.releasable(imc, now, gs) == ("email", "boss@firm.example", ""))
check("non-viable reject never releasable", CF.releasable(dict(no, reach=imc["reach"]), now, gs) is None)
ST = os.path.join(d, "demand.json")
json.dump({"leads": {"https://x.example/p1": dict(imc, text="need movers Lyon", where="reddit", via="search")}}, open(ST, "w"))
got = []
CF.release(now=now, store=ST, to_income=lambda p, v, t: (got.append(v), ("demand:x", "lead_act", 5.0))[1],
           match=lambda text, where="": {"ranked": [{"name": "Acme", "id": "acme", "why": "Lyon", "disclose": "Kino would earn 10%"}]})
check("release: intermediary goes as service 'intermediary' with the supplier shortlist and disclosure",
      got and got[0]["service"] == "intermediary" and "Acme" in got[0]["why"] and "earn 10%" in got[0]["why"]
      and got[0]["_klass"] == "intermediary_local")
import kino_demand as KD
check("release recorded on the lead", KD._j(ST)["leads"]["https://x.example/p1"].get("opp") == "demand:x")
# 12-19: contacts printed past what the model reads (footer) still count; a wordy answer keeps only the printed address
import kino_suppliers as SUP, kino_source_check as SCK
_pg = "<html><body><p>Partner programme 10%.</p>" + "x " * 6000 + "<footer><a href='mailto:hello@acme.example'>hello@acme.example</a></footer><form></form></body></html>"
check("page_contacts reads the whole page", SCK.page_contacts(_pg, "") == {"emails": ["hello@acme.example"], "forms": 1, "facebook": []})
_ff = lambda u: {"status": "ok", "text": "Partner programme 10%.", "final": u, "facts": {"contacts": SCK.page_contacts(_pg, "")}}
_ans = lambda c: (lambda a, b: {"exists": True, "name": "Acme", "contact": c, "terms": []})
_v = SUP.verify_one({"website": "https://acme.example/p"}, _ans({"channel": "email", "detail": "hello@acme.example (also a phone)", "url": "https://acme.example/p"}), _ff)
check("footer email kept, words around it dropped", _v["contact"]["detail"] == "hello@acme.example")
_v = SUP.verify_one({"website": "https://acme.example/p"}, _ans({"channel": "email", "detail": "boss@acme.example", "url": ""}), _ff)
check("an address not printed anywhere is still refused", _v["contact"]["channel"] == "none")
_v = SUP.verify_one({"website": "https://acme.example/p"}, _ans({"channel": "form", "detail": "partner form", "url": "https://acme.example/p"}), _ff)
check("a form on a page he read counts", _v["contact"]["channel"] == "form")
_v = SUP.verify_one({"website": "https://acme.example/p"}, _ans({"channel": "form", "detail": "partner form", "url": "https://other.example/f"}), _ff)
check("a form on a page he did not read does not", _v["contact"]["channel"] == "none")
# 12-22 night (owner pt 4): a published address alone is not permission - the page must invite it, in words he read
_apa = lambda ap: (lambda a, b: {"exists": True, "name": "Acme", "contact": {"channel": "email", "detail": "hello@acme.example"}, "terms": [], "approach": ap})
check("approach: an invitation quoted from the page counts", SUP.verify_one({"website": "https://acme.example/p"}, _apa({"ok": True, "quote": "Partner programme 10%."}), _ff)["approach"]["ok"] is True)
check("approach: an invitation not on the page does not", SUP.verify_one({"website": "https://acme.example/p"}, _apa({"ok": True, "quote": "Write to us anytime"}), _ff)["approach"]["ok"] is False)
check("approach: no answer = no permission", SUP.verify_one({"website": "https://acme.example/p"}, _ans({"channel": "email", "detail": "hello@acme.example"}), _ff)["approach"]["ok"] is False)
check("a record verified before the approach question is read again", SUP._due({"status": "verified", "verified_at": 1e9}, 1e9 + 60)
      and not SUP._due({"status": "verified", "verified_at": 1e9, "approach": {"ok": False}, "route": {"type": "true_supplier"},
                              "regulated": None}, 1e9 + 60)
      and SUP._due({"status": "verified", "verified_at": 1e9, "approach": {"ok": False}, "route": {"type": "true_supplier"}}, 1e9 + 60))
# 12-23 dispatcher: a booking platform / directory holds many providers - a second page there is a new candidate
check("platform page = its own provider", KS.add({"name": "Salon A", "website": "https://booking.example/salon-a"}, path=SP) is True
      and KS.add({"name": "Salon B", "website": "https://booking.example/salon-b"}, path=SP) is True
      and KS.add({"name": "Salon B", "website": "https://www.booking.example/salon-b/"}, path=SP) is False)
check("own site's other page = same business", KS.add({"name": "Acme", "website": "https://acme-movers.example/contact"}, path=SP) is False)
print("%d passed, %d failed" % (P, F))
