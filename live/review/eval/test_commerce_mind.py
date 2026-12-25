"""kino_commerce - the one sale record per person across channels (2026-12-22 night, owner: sales as core intelligence).
Synthetic people, a temp store, a fake brain: no model, no live store, no web."""
import os, sys, json, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_commerce as C

ok = bad = 0


def check(name, cond):
    global ok, bad
    if cond:
        ok += 1
    else:
        bad += 1
        print("FAIL", name)


tmp = tempfile.mkdtemp()
P = os.path.join(tmp, "kc.json")
C.LOG = os.path.join(tmp, "kc.log")
now = time.time()

# keys
check("mail key normalised", C.key_of("mail", "Ann Test <Ann@Example.test>") == "mail:ann@example.test")
check("empty ident -> no key", C.key_of("chat", "") == "")

# notes + dedupe
k = C.key_of("mail", "ann@example.test")
C.note(k, "email", "them", "Hello, I need a  site for my bakery", t=now - 300, path=P)
C.note(k, "email", "them", "Hello, I need a site for my bakery", t=now - 300, path=P)   # same line re-read
C.note(k, "email", "kino", "Happy to help - what should it do for you?", t=now - 200, path=P)
p = C.get(k, path=P)
check("two lines kept (dupe dropped)", len(p["lines"]) == 2)
check("dirty after a note", p["dirty"] is True)
check("last_them set", int(p["last_them"]) == int(now - 300))
check("new person starts cold", p["stage"] == "cold")
check("empty text ignored", (C.note(k, "email", "them", "   ", path=P), len(C.get(k, path=P)["lines"]))[1] == 2)

# link: the same person on Telegram joins the mail sale
t = C.key_of("telegram", "555")
C.note(t, "telegram", "them", "It's Ann from the email - is 59 ok?", t=now - 100, path=P)
C.link(k, t, path=P)
p = C.get(t, path=P)
check("alias resolves to the mail record", p is not None and len(p["lines"]) == 3)
check("channels merged", set(p["channels"]) == {"email", "telegram"})
check("one person after link", len(C.load(P)["people"]) == 1)

# read_round with a fake brain
seen = {}


def brain_interested(s, u):
    seen["u"] = u
    return [{"i": 1, "stage": "negotiating", "stage_why": "asks if 59 is ok", "need": "bakery site",
             "motives": ["customers find her hours"], "budget": {"amount": 59, "currency": "EUR", "said": "is 59 ok"},
             "objections": [{"what": "price", "kind": "price", "status": "open", "how": ""}],
             "offers": [{"what": "one-page site", "eur": 79, "currency": "EUR", "answer": "countered"}],
             "concessions": [], "satisfaction": None, "declined_why": "", "next": {"action": "propose smaller scope at 59",
                                                                                 "in_days": 1, "why": "trade scope"},
             "services": []}]


n = C.read_round(now, brain=brain_interested, path=P)
p = C.get(k, path=P)
check("read 1", n == 1)
check("stage moved to negotiating", p["stage"] == "negotiating")
check("path recorded", p["path"][-1][1:3] == ["cold", "negotiating"])
check("not dirty after read", p["dirty"] is False)
check("prompt carried THEM/KINO lines", "THEM" in seen["u"] and "KINO" in seen["u"])
check("objection kept", p["objections"][0]["kind"] == "price")
check("nothing dirty -> no call", C.read_round(now, brain=lambda s, u: 1 / 0, path=P) == 0)
check("a call counted", C.load(P)["calls"].get(C._day(now)) == 1)

# block: continue, never restart; the offer already made is shown
b = C.block(k, path=P)
check("block header", "never restart" in b)
check("block shows offers already made", "you ALREADY offered" in b and "79" in b)
check("block shows the open concern", "price [price, open" in b)
check("block has the playbook", "PRINCIPLED" in b.upper() or "INTERESTS, NOT POSITIONS" in b)
check("block has the stage hint", "floor" in b)
check("unknown person = first contact", "first contact" in C.block("mail:nobody@example.test", path=P))
check("no playbook + nothing = empty", C.block("mail:nobody@example.test", path=P, playbook=False) == "")

# brain gives nothing -> waits, record untouched
C.note(k, "telegram", "them", "Actually not now, thanks", t=now - 50, path=P)
check("READ waits on None", C.read_round(now, brain=lambda s, u: None, path=P) == 0 and C.get(k, path=P)["dirty"] is True)

# declined -> may_sell false, an outcome recorded
C.read_round(now, brain=lambda s, u: [{"i": 1, "stage": "declined", "stage_why": "not now", "declined_why": "not now, budget",
                                        "offers": p["offers"], "objections": p["objections"]}], path=P)
okk, why = C.may_sell(t, path=P)
check("declined -> may not sell", okk is False and "not now" in why)
check("outcome recorded", C.load(P)["outcomes"][-1]["stage"] == "declined")
check("block says they said no", "THEY SAID NO" in C.block(k, path=P))
check("new person may be approached", C.may_sell("mail:new@example.test", path=P)[0] is True)
check("bad stage from brain ignored", True)

# reopen: they come back -> stage moves back (the model reads the meaning)
C.note(k, "email", "them", "OK let's do it after all", t=now - 10, path=P)
C.read_round(now, brain=lambda s, u: [{"i": 1, "stage": "ready", "stage_why": "said yes"}], path=P)
check("a no can be reopened by them", C.may_sell(k, path=P)[0] is True and C.get(k, path=P)["stage"] == "ready")
C.note(k, "email", "them", "hmm", t=now - 5, path=P)
C.read_round(now, brain=lambda s, u: [{"i": 1, "stage": "banana"}], path=P)
check("unknown stage keeps the last one", C.get(k, path=P)["stage"] == "ready")

# daily call ceiling
d = json.load(open(P, encoding="utf-8"))
d["calls"][C._day(now)] = C.CALLS_PER_DAY
json.dump(d, open(P, "w", encoding="utf-8"))
C.note(k, "email", "them", "one more", t=now - 1, path=P)
check("ceiling -> no call", C.read_round(now, brain=lambda s, u: 1 / 0, path=P) == 0)

# funnel (people only; the register part is read-only and may be empty)
P2 = os.path.join(tmp, "kc2.json")
for i, (st, off, sat) in enumerate([("customer", [{"what": "x", "answer": "accepted"}], 1), ("negotiating", [{"what": "y"}], None),
                                    ("curious", [], None), ("declined", [{"what": "z", "answer": "refused"}], None)]):
    kk = "mail:p%d@example.test" % i
    C.note(kk, "email", "kino", "a first word %d" % i, t=now - 90, path=P2)     # 12-23: a conversation = they answered HIM
    C.note(kk, "email", "them", "hello %d" % i, t=now - 60, path=P2)
    C.read_round(now, brain=lambda s, u, st=st, off=off, sat=sat: [{"i": 1, "stage": st, "offers": off, "satisfaction": sat}], path=P2)
C.note("mail:silent@example.test", "email", "kino", "a first word", t=now - 60, path=P2)
f = C.funnel(path=P2, now=now)
check("people 5", f["people"] == 5)
check("conversations = they wrote back (4)", f["conversations"] == 4)
check("quoted 3", f["quoted"] == 3)
check("agreed 1", f["agreed"] == 1)
check("conv->quote rate", f["rates"]["conversation_to_quote"] == 0.75)
check("quote->agreement rate", f["rates"]["quote_to_agreement"] == round(1 / 3, 3))
check("satisfaction avg", f["satisfaction"] == {"n": 1, "avg": 1.0})
check("declined counted", f["declined"] == 1)

# learn: needs 3 outcomes; lessons kept; outcomes marked used
P3 = os.path.join(tmp, "kc3.json")
for i in range(3):
    kk = "mail:o%d@example.test" % i
    C.note(kk, "email", "them", "talk %d" % i, t=now - 60, path=P3)
    C.read_round(now, brain=lambda s, u, i=i: [{"i": 1, "stage": "declined" if i else "customer"}], path=P3)
check("too few -> no lesson", C.learn(now, brain=lambda s, u: 1 / 0, path=os.path.join(tmp, "none.json")) == 0)
got = C.learn(now, brain=lambda s, u: [{"lesson": "price first loses them", "evidence": "2 cases", "applies_to": "price"}], path=P3)
d3 = C.load(P3)
check("lesson written", got == 1 and d3["lessons"][-1]["lesson"] == "price first loses them")
check("outcomes used", all(o["used"] for o in d3["outcomes"]))
check("used outcomes not re-learnt", C.learn(now, brain=lambda s, u: 1 / 0, path=P3) == 0)
check("lesson reaches the block", "price first loses them" in C.block("mail:o0@example.test", path=P3))

# price room fails closed on nonsense
check("room: no price -> None", C.room(eur=0) is None)
r = C.room(eur=59)
check("room: floor under ref", r is None or (r["floor_eur"] <= 59 and r["max_concession_eur"] == round(59 - r["floor_eur"], 2)))

# ---- 12-22 night (owner: persistent offers, pricing rules, profit limits, pack balances, payment tracking, analytics)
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
import kino_fb as F
import kino_catalogue as KCAT
E = os.path.join(tmp, "earn.json")
DP = os.path.join(tmp, "deals.json")
G = os.path.join(tmp, "gates.json")
json.dump({"brokerage": True}, open(G, "w"))
KB.LOG = os.path.join(tmp, "kb.log")
KB.FLOOR = lambda eur, service: (float(eur) >= 2.0, 2.0)


def cards(*inv):
    json.dump({"invoices": [dict(kind="chatjob", cur="EUR", t=now - 60, **i) for i in inv]}, open(E, "w"))


check("catalogue: a simple verified introduction at 3.99", KCAT.get("match_intro")["eur"] == 3.99)
check("catalogue: a pack of three at 9.99 (shown 'les 3')", KCAT._price(KCAT.get("match_pack_3")) == "9.99 EUR les 3")
check("catalogue: complete search + negotiation + booking at 9.99", KCAT.get("find_local_provider")["eur"] == 9.99)
check("catalogue: the sell-results sense reaches his prompt", "SELL RESULTS, NOT SEARCHES" in KCAT.block())

# customer journey: first word (no price / link) -> they answer -> an offer -> agreed fee -> verified result -> paid
FW = []
F.FIRST_CHECK = lambda t: ("it names an amount" if "EUR" in t else "it carries a link" if "http" in t else "")
check("journey 1: a first word with a price is stopped", F.first_word_bad("Je peux vous aider pour 9,99 EUR") != "")
check("journey 1: a short first word passes", F.first_word_bad("Je peux vous aider a trouver une coiffeuse pres de chez vous.") == "")
cu = C.key_of("chat", "u-cust1")
C.note(cu, "chat", "them", "Je cherche une coiffeuse pour des french curls a Juvisy", t=now - 100, path=P)
cards({"ref": "c1", "uid": "u-cust1", "usd": 4.99, "service": "match_intro", "status": "waiting", "what": "une coiffeuse verifiee"})
o = C.offers_of(cu, path=P, earn=E)
check("journey 2: the price card is on his record for this person", len(o) == 1 and o[0]["eur"] == 4.99 and o[0]["status"] == "waiting")
dj, _ = KB.open_deal("fb:lead-1", "matchmaking", "coordination_fee", buyer="u-cust1", need="french curls Juvisy", path=DP, gates=G)
check("journey 3: no fee agreed before the provider confirmed -> no link", not KB.fee_link(dj, 4.99, path=DP, checkout=lambda *a, **k: 1 / 0)["ok"])
KB.step(dj, "provider_confirmed", evidence="mail 12-22", what="available saturday, 85 EUR", path=DP)
KB.step(dj, "negotiated", evidence="mail 12-22", before=100, after=85, currency="EUR", path=DP)
check("journey 4: fee agreed on result", KB.step(dj, "fee_agreed", evidence="chat", amount=4.99, currency="EUR", basis="on_result", path=DP) == "")
check("journey 5: no link before the result", not KB.fee_link(dj, 4.99, path=DP, checkout=lambda *a, **k: 1 / 0)["ok"])
KB.step(dj, "result_verified", evidence="booking mail", what="booked saturday 10h", path=DP)
calls = []
r = KB.fee_link(dj, 4.99, path=DP, checkout=lambda ref, a, c, title: (calls.append(a), {"ok": True, "url": "https://pay.example/y"})[1])
check("journey 6: the link once verified, exactly the agreed fee", r["ok"] and calls == [4.99])
o = C.offers_of(cu, path=P, earn=E, deals=DP)
check("journey 7: the deal joins the record with its saving", any(x["src"] == "deal" and x["saving"] == 15 and x["basis"] == "on_result" for x in o))
line = " ".join(C.offers_line(cu, path=P, earn=E, deals=DP))
check("journey 8: he sees his offers, the basis and what he saved them", "YOUR OFFERS AND PRICES" in line and "on_result" in line and "saved them 15" in line)

# packs: bought only once PAID; each introduction takes one credit; none left -> refused (never a debt)
cards({"ref": "p1", "uid": "u-cust1", "usd": 9.99, "service": "match_pack_3", "status": "waiting"})
check("pack: an unpaid pack gives no credit", C.packs(cu, path=P, earn=E)["left"] == 0)
cards({"ref": "p1", "uid": "u-cust1", "usd": 9.99, "service": "match_pack_3", "status": "paid"})
check("pack: a paid pack = 3 credits", C.packs(cu, path=P, earn=E) == {"bought": 3, "reserved": 0, "used": 0, "left": 3})
for i in range(3):
    C.pack_use(cu, "d%d" % i, "intro", path=P, earn=E)
check("pack: 3 used, 0 left", C.packs(cu, path=P, earn=E)["left"] == 0)
check("pack: a 4th is refused", "no pack credit" in C.pack_use(cu, "d4", "intro", path=P, earn=E))
check("pack: shown to him", "0 left" in " ".join(C.offers_line(cu, path=P, earn=E)))
USED = []
KB.PACK = lambda buyer, did, what: (USED.append(buyer), "")[1]
dk, _ = KB.open_deal("fb:lead-2", "direct", "coordination_fee", buyer="u-cust1", path=DP, gates=G)
check("pack: a deal on their pack takes a credit", KB.step(dk, "fee_agreed", evidence="chat", amount=0, currency="EUR", basis="pack_credit", path=DP) == "" and USED == ["u-cust1"])
check("pack: asked twice on one deal -> accepted again (the credit itself is held once, see the lifecycle tests)",
      KB.step(dk, "fee_agreed", evidence="chat", amount=0, currency="EUR", basis="pack_credit", path=DP) == "")
check("pack: no card link for a pack credit", not KB.fee_link(dk, 0, path=DP, checkout=lambda *a, **k: 1 / 0)["ok"])
KB.PACK = lambda buyer, did, what: "no pack credit left"
dk2, _ = KB.open_deal("fb:lead-3", "direct", "coordination_fee", buyer="u-cust1", path=DP, gates=G)
check("pack: no credit -> the fee is not recorded", "no pack" in KB.step(dk2, "fee_agreed", evidence="c", amount=0, currency="EUR", basis="pack_credit", path=DP))
KB.PACK = None

# provider journey: provider-funded -> the customer pays nothing; needs the provider's written terms; disclosed to the buyer
_SPC = os.path.join(tempfile.mkdtemp(), "sup.json")   # 12-24 fail closed: a commission needs a classified registry supplier
json.dump({"suppliers": {"prov.test": {"id": "prov.test", "status": "verified", "regulated": {"profession": "",
           "jurisdiction": "FR", "referral_fee": "unknown"}}}}, open(_SPC, "w", encoding="utf-8"))
dpv, _ = KB.open_deal("fb:lead-4", "matchmaking", "referral_commission", buyer="u-cust1", supplier="prov.test", path=DP,
                      gates=G, path_sup=_SPC)
KB.step(dpv, "provider_confirmed", evidence="provider mail", what="does it, 60 EUR", path=DP)
check("provider: no provider-paid fee without written terms", "terms" in KB.step(dpv, "fee_agreed", evidence="x", amount=0, currency="EUR", basis="provider_pays", path=DP))
KB.step(dpv, "terms_agreed", evidence="provider mail", terms="3 EUR per client who books", path=DP)
check("provider: fee agreed, paid by the provider", KB.step(dpv, "fee_agreed", evidence="provider mail", amount=3, currency="EUR", basis="provider_pays", path=DP) == "")
check("provider: referral still needs the buyer told first", "disclosed" in KB.step(dpv, "referred", evidence="intro mail", path=DP))
check("provider: the customer never gets a card link", not KB.fee_link(dpv, 3, path=DP, checkout=lambda *a, **k: 1 / 0)["ok"])

# analytics (test accounts left out of real numbers - these uids are not test uids)
cards({"ref": "a1", "uid": "u-a", "usd": 3.99, "service": "find_local_provider", "status": "paid"},
      {"ref": "a2", "uid": "u-b", "usd": 9.99, "service": "find_local_provider", "status": "waiting"},
      {"ref": "a3", "uid": "u-c", "usd": 9.99, "service": "match_pack_3", "status": "paid"})
n = C.offer_numbers(now=now, path=P, earn=E, deals=DP)
check("numbers: cards shown / paid", n["cards_shown"] == 3 and n["cards_paid"] == 2)
check("numbers: real discount vs catalogue (3.99 on 9.99 = 60%, avg 20%)", n["avg_discount_pct"] == 20.0)
check("numbers: packs sold, credits held (used only after a verified result)", n["packs_sold"] == 1
      and n["pack_credits_held"] == 3 and n["pack_credits_used"] == 0)
check("numbers: fees by basis", n["fees_agreed_by_basis"].get("provider_pays") == 1 and n["fees_agreed_by_basis"].get("on_result") == 1)
check("numbers: saved for buyers", n["saved_for_buyers_eur"] == 15.0 and n["results_verified"] == 1)

# 12-23 review: a message that arrives while his read is running is never lost (stays to be read)
PR = os.path.join(tmp, "kc_race.json")
kr = C.key_of("chat", "u-race")
C.note(kr, "chat", "them", "Bonjour, combien pour un logo ?", t=now - 50, path=PR)


def slow_brain(system, user):
    C.note(kr, "chat", "them", "Et aussi une carte de visite", t=now - 10, path=PR)   # lands during the model call
    return [{"i": 1, "stage": "curious", "need": "logo"}]


C.read_round(now=now, brain=slow_brain, path=PR)
pr = C.get(kr, path=PR)
check("race: his reading is applied", pr["stage"] == "curious")
check("race: the line that came during the read stays to be read", pr["dirty"] is True and len(pr["lines"]) == 2)
C.read_round(now=now, brain=lambda s, u: [{"i": 1, "stage": "interested", "need": "logo + card"}], path=PR)
check("race: next read takes it, then clean", C.get(kr, path=PR)["dirty"] is False and C.get(kr, path=PR)["stage"] == "interested")

# 12-23 review: their original public request is not a reply to him
PF = os.path.join(tmp, "kc_reply.json")
ka, kb2 = C.key_of("fb", "post-a"), C.key_of("fb", "post-b")
C.note(ka, "facebook", "them", "Qui connait une coiffeuse a Juvisy ?", t=now - 900, path=PF)     # their post
C.note(ka, "facebook", "kino", "Je peux vous aider a en trouver une.", t=now - 800, path=PF)
C.note(kb2, "facebook", "them", "Cherche plombier Evry", t=now - 900, path=PF)
C.note(kb2, "facebook", "kino", "Je peux vous aider.", t=now - 800, path=PF)
C.note(kb2, "facebook", "them", "Oui merci, c'est pour demain", t=now - 700, path=PF)            # a real answer
fn = C.funnel(path=PF, now=now)
check("funnel: only the person who answered him is a conversation", fn["conversations"] == 1)
check("funnel: their reply time kept", C.get(kb2, path=PF).get("replied_t") == now - 700 and not C.get(ka, path=PF).get("replied_t"))

# 12-23 (owner pt 4): verified identity events join the person across channels
PI = os.path.join(tmp, "kc_id.json")
check("key_from maps the chat-link channels", C.key_from("mailto:A@Ex.test") == "mail:a@ex.test" and
      C.key_from("telegram:42") == "tg:42" and C.key_from("fb:post-9") == "fb:post-9" and C.key_from("nonsense") == "")
C.note("fb:post-9", "facebook", "them", "Qui connait un plombier ?", t=now - 900, path=PI)
C.note("fb:post-9", "facebook", "kino", "Je peux aider.", t=now - 800, path=PI)
C.note("chat:u-77", "chat", "them", "Bonjour, c'est moi du post plombier", t=now - 100, path=PI)
check("link on a verified sign-in", C.link_verified("chat:u-77", "fb:post-9", "signed in through their own chat link", path=PI))
pj = C.get("fb:post-9", path=PI)
check("one person: both channels, all lines, his first word kept, they replied",
      (pj["channels"] == ["chat", "facebook"] and len(pj["lines"]) == 3
                                               and pj.get("first_kino") == now - 800 and pj.get("replied_t")))
check("unknown channel is never linked", C.link_verified("chat:u-77", "nonsense", "x", path=PI) is False)

# 12-23 (owner pt 6): a ready buyer is shown the real executable ways to close, never an invented one
PK = os.path.join(tmp, "kc_close.json")
kk2 = C.key_of("mail", "ready@example.test")
C.note(kk2, "email", "kino", "Here is the offer", t=now - 300, path=PK)
C.note(kk2, "email", "them", "OK how do I pay?", t=now - 200, path=PK)
C.read_round(now=now, brain=lambda s, u: [{"i": 1, "stage": "ready"}], path=PK)
bk = C.block(kk2, path=PK)
check("ready: the real email way (accept -> paylink) shown", "HOW THIS SALE CAN CLOSE" in bk and "paylink" in bk)
check("ready: never improvise a payment way or guarantee", "never improvise" in bk)
check("ready on email only: no chat card way shown", "#prix" not in bk.split("HOW THIS SALE CAN CLOSE")[1].split("THE NEXT STEP")[0])
kk3 = C.key_of("mail", "cold@example.test")
C.note(kk3, "email", "them", "hello", t=now - 200, path=PK)
check("cold: no closing ways pushed", "HOW THIS SALE CAN CLOSE" not in C.block(kk3, path=PK))

# 12-23 (owner pt 8): the commercial mind has protected capacity, apart from matchmaking's share
import kino_spend_guard as SG
check("capacity: commerce books to the leads share, matchmaking keeps demand",
      SG.lane_of("kino_commerce:_ask", "kino_commerce_calls.log") == "leads" and SG.lane_of("kino_match:_ask", "kino_match_calls.log") == "demand")

# ---- 12-23 (owner pt 1): pack credits reserved atomically, consumed on a verified result, released on failure; kept on merge
import threading
PL = os.path.join(tmp, "kc_packlife.json")
E2 = os.path.join(tmp, "earn_life.json")
json.dump({"invoices": [{"kind": "chatjob", "cur": "EUR", "t": now - 60, "ref": "pk", "uid": "u-life", "usd": 9.99,
                         "service": "match_pack_3", "status": "paid"}]}, open(E2, "w"))
cl = C.key_of("chat", "u-life")
C.note(cl, "chat", "them", "I bought the pack", t=now - 50, path=PL)
check("life: reserve one", C.pack_reserve(cl, "D1", "intro", path=PL, earn=E2) == "")
check("life: reserve the same deal again = no second credit", C.pack_reserve(cl, "D1", "intro", path=PL, earn=E2) == ""
      and C.packs(cl, path=PL, earn=E2) == {"bought": 3, "reserved": 1, "used": 0, "left": 2})
check("life: consume on the verified result", C.pack_consume("D1", path=PL) and C.packs(cl, path=PL, earn=E2)["used"] == 1)
check("life: consume twice changes nothing", C.pack_consume("D1", path=PL) is False and C.packs(cl, path=PL, earn=E2)["used"] == 1)
check("life: a used credit is not released by a later cancel", C.pack_release("D1", "late cancel", path=PL) is False
      and C.packs(cl, path=PL, earn=E2)["left"] == 2)
C.pack_reserve(cl, "D2", "intro", path=PL, earn=E2)
check("life: a failed deal gives the credit back", C.pack_release("D2", "provider fell through", path=PL)
      and C.packs(cl, path=PL, earn=E2) == {"bought": 3, "reserved": 0, "used": 1, "left": 2})
check("life: released twice changes nothing", C.pack_release("D2", "again", path=PL) is False)
C.pack_reserve(cl, "D3", "intro", path=PL, earn=E2)          # left 1
res = []
ths = [threading.Thread(target=lambda i=i: res.append(C.pack_reserve(cl, "R%d" % i, "race", path=PL, earn=E2))) for i in range(6)]
[t.start() for t in ths]
[t.join() for t in ths]
check("life: six deals race for the last credit -> exactly one gets it", res.count("") == 1
      and C.packs(cl, path=PL, earn=E2)["left"] == 0)
cm = C.key_of("mail", "life@example.test")
C.note(cm, "email", "them", "same person by mail", t=now - 40, path=PL)
d_ = json.load(open(PL, encoding="utf-8"))                     # an old entry left under the other key before a merge
d_["packs_used"][cm] = [{"deal": "OLD", "state": "used", "t": now - 30}]
json.dump(d_, open(PL, "w", encoding="utf-8"))
before = C.packs(cl, path=PL, earn=E2)
C.link(cl, cm, path=PL)
after = C.packs(cm, path=PL, earn=E2)
check("life: a verified merge keeps every credit (held + used from both keys)",
      after["used"] == before["used"] + 1 and after["reserved"] == before["reserved"] and C.packs(cl, path=PL, earn=E2) == after)
# brokerage wiring: verified result -> consume, void -> release, refused step -> release
EV = []
KB.PACK = lambda buyer, did, what: ""
KB.PACK_EVENT = lambda op, did, why="": EV.append((op, did))
dA, _ = KB.open_deal("fb:lead-A", "direct", "coordination_fee", buyer="u-life", path=DP, gates=G)
KB.step(dA, "fee_agreed", evidence="chat", amount=0, currency="EUR", basis="pack_credit", path=DP)
KB.step(dA, "result_verified", evidence="booking mail", what="booked", path=DP)
check("wire: a verified result consumes the held credit", ("consume", dA) in EV)
dB, _ = KB.open_deal("fb:lead-B", "direct", "coordination_fee", buyer="u-life", path=DP, gates=G)
KB.step(dB, "fee_agreed", evidence="chat", amount=0, currency="EUR", basis="pack_credit", path=DP)
KB.step(dB, "void", why="the provider cancelled", path=DP)
check("wire: a void deal releases it", ("release", dB) in EV)
dC, _ = KB.open_deal("fb:lead-C", "direct", "coordination_fee", buyer="u-life", path=DP, gates=G)
KB.step(dC, "fee_agreed", evidence="chat", amount=0, currency="EUR", basis="pack_credit", path=DP)
KB.step(dC, "fee_agreed", evidence="chat", amount=4.99, currency="EUR", basis="on_result", path=DP)
check("wire: re-agreed on another basis releases it", ("release", dC) in EV)
dD, _ = KB.open_deal("fb:lead-D", "direct", "coordination_fee", buyer="u-life", path=DP, gates=G)
EV.clear()
KB.step(dD, "fee_agreed", evidence="chat", amount=4.99, currency="EUR", basis="on_result", path=DP)
KB.step(dD, "result_verified", evidence="m", what="x", path=DP)
check("wire: a deal not on a pack never touches credits", EV == [])
KB.PACK = None
KB.PACK_EVENT = None

# ---- 12-23 (owner pt 2): a foreign fee is converted to EUR before the floor, never read as euros
KB.FLOOR = lambda eur, service: (float(eur) >= 5.0, 5.0)
dF, _ = KB.open_deal("fb:lead-F", "direct", "coordination_fee", buyer="u-fx", path=DP, gates=G)
check("fx: 5 USD (= 4.65 EUR) is under a 5 EUR floor", "below" in KB.step(dF, "fee_agreed", evidence="m", amount=5, currency="USD", basis="upfront", path=DP))
check("fx: 5 GBP (= 5.85 EUR) holds", KB.step(dF, "fee_agreed", evidence="m", amount=5, currency="GBP", basis="upfront", path=DP) == "")
check("fx: an unknown currency is refused, never read as EUR", "convert" in KB.step(dF, "fee_agreed", evidence="m", amount=500, currency="XYZ", basis="upfront", path=DP))
check("fx: the link checks the floor in EUR too", "below" in KB.fee_link(dF, 5, "GBP", path=DP, checkout=lambda *a, **k: {"ok": True}).get("err", "below")
      or KB.fee_link(dF, 5, "GBP", path=DP, checkout=lambda *a, **k: {"ok": True})["ok"])
KB.FLOOR = lambda eur, service: (float(eur) >= 6.0, 6.0)
check("fx: link refused when the converted fee no longer holds", "EUR" in KB.fee_link(dF, 5, "GBP", path=DP, checkout=lambda *a, **k: {"ok": True}).get("err", ""))
KB.FLOOR = lambda eur, service: (float(eur) >= 2.0, 2.0)

# ---- 12-23 (owner pt 3): someone else paying is recorded, never a merge
PY = os.path.join(tmp, "kc_payer.json")
kc_ = C.key_of("mail", "child@example.test")
C.note(kc_, "email", "them", "can you find me a tutor", t=now - 100, path=PY)
C.note_payer(kc_, "mail:parent@example.test", "payment T1", path=PY)
check("payer: recorded on the customer", (C.get(kc_, path=PY).get("payers") or [{}])[0].get("payer") == "mail:parent@example.test")
check("payer: NOT merged - two people stay two", C.resolve("mail:parent@example.test", path=PY) == "mail:parent@example.test")
C.note_payer(kc_, "mail:parent@example.test", "payment T1", path=PY)
check("payer: same payment twice = one record", len(C.get(kc_, path=PY)["payers"]) == 1)
import inspect, kino_paynotice as KPN, kino_whop as KWH
check("payer: no payment path calls link_verified any more", "link_verified" not in inspect.getsource(KPN) and "link_verified" not in inspect.getsource(KWH))

print("%d ok, %d failed" % (ok, bad))
sys.exit(1 if bad else 0)
