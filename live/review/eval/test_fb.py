"""test_fb.py - 2026-12-20: kino_fb (Kino finds Facebook customers for a member; Muse posts his words). Offline: temp store,
temp gates, temp Bridge folder, scripted model, synthetic member (kctest)."""
import json, os, sys, tempfile

ROB = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots")
sys.path.insert(0, ROB)
import kino_fb as KF

OK = [0, 0]


def check(name, cond):
    OK[0 if cond else 1] += 1
    print(("PASS " if cond else "FAIL ") + name)


tmp = tempfile.mkdtemp()
store, gates, repo = os.path.join(tmp, "fb.json"), os.path.join(tmp, "gates.json"), os.path.join(tmp, "bridge")
os.makedirs(os.path.join(repo, "radar"))
check("the live rule: a test account's yes never sends Muse out", KF.tap("nokey", "kctestfb1", True, store).get("err", "").startswith("test account"))
check("the live rule: test accounts are not members to find customers for", all(not KF._is_test(u) for u in KF.members()))
_real_is_test = KF._is_test
KF._is_test = lambda uid: False           # 2026-12-22: the synthetic kctest members below stand for real members
KF.PERSON = lambda uid: {"kctestfb1": "kctestfb1", "kctestother": "kctestother"}.get(uid, uid)
KF.MEM = os.path.join(tmp, "mem")
KF.LOG = os.path.join(tmp, "fb.log")                # never the live log
os.makedirs(KF.MEM)
json.dump({"notes": ["Braids and locs at home in Testville or mobile up to 15 km.", "Prices from 25 EUR.",
                     "Public page https://example.test/booking", "Her phone is 0600000000 (private)."]},
          open(os.path.join(KF.MEM, "kctestfb1.json"), "w"))
T = [1_800_000_000.0]
KF.CLOCK = lambda: T[0]
CALLS = []
NEXT = {}


def ask(system, user):
    CALLS.append((system[:30], user))
    if system == KF.BRIEF_SYS:
        return {"service": "braids and locs", "area": "Testville", "radius_km": 15, "prices": "from 25 EUR",
                "public_page": "https://example.test/booking", "languages": ["fr"], "good_customer": "x", "search_for": "y",
                "not_for": "z"}
    return dict(NEXT)


KF.ASK = ask
KF.FIRST_CHECK = lambda t: ("it names an amount" if "EUR" in t or "€" in t else
                            "it carries a link" if "http" in t else "")   # 12-22 first-word gate, scripted (no model)
KF.CHATLINK = lambda eid: "https://chat.example.test/kinochat?k=T" + eid    # never the live links file


def sent(orders):
    """orders that put words or a state out (a wait verdict only tells Muse why nothing is sent)"""
    return [o for o in orders if o.get("action") != "wait"]


def rnd():
    T[0] += KF.ROUND_EVERY_S + 1
    return KF.round_(repo, T[0], path=store, gates_path=gates)


def muse(entries):
    json.dump({"entries": entries}, open(os.path.join(repo, KF.MUSE_FILE), "w"))


# switch off -> nothing
json.dump({"facebook_outreach": "off", "facebook_clients": ["kctestfb1"]}, open(gates, "w"))
check("owner switch off: nothing happens", rnd() == ([], []) and not CALLS)

json.dump({"facebook_outreach": "on", "facebook_clients": ["kctestfb1"]}, open(gates, "w"))
paths, msgs = rnd()
d = KF.load(store)
check("first round: a consent card for the member", any(c["kind"] == "consent" for c in d["cards"].values()))
check("first round: a brief message for Muse", len(msgs) == 1 and msgs[0][0] == "research_request")
cid = KF._cid("kctestfb1")
check("the brief carries an anonymous id, no name, no public page link, no phone",
      cid in msgs[0][2] and "kctestfb1" not in msgs[0][2] and "example.test" not in msgs[0][2] and "0600" not in msgs[0][2])
check("briefs file published", KF.BRIEFS in paths and cid in json.load(open(os.path.join(repo, KF.BRIEFS)))["clients"])
check("undelivered: the consent card waits for the app", len(KF.undelivered(store)) == 1)

# a prospect before her yes -> he waits (does not name her business)
muse([{"id": "fb1", "client": cid, "state": "REPORTED_TO_KINO", "next_action_owner": "kino", "post_text": "Qui fait des tresses vers Testville ?",
       "last_activity_at": "2026-12-20T01:00:00Z"}])
NEXT.update(action="reply", text="Bonjour ! Je suis Kino, assistant IA...", sent_as="page", why="asked publicly")
rnd()
check("before the member's yes: no order goes out", not sent(KF.load(store)["orders"]))
check("a held step still tells Muse why (wait verdict, no text)", any(o.get("action") == "wait" and not o.get("text") and
      o.get("why") for o in KF.load(store)["orders"]))

# 12-22 night (owner pt 2): every WAIT carries a concrete blocker, a next action and a review time; no re-deciding meanwhile
w = [o for o in KF.load(store)["orders"] if o.get("action") == "wait"][-1]
check("wait: a concrete blocker (her missing yes), a next action, a review time",
      "not said yes" in w.get("blocker", "") and w.get("next") and w.get("review_at") and "blocker" in w["why"])
check("wait: the hold is kept for the entry", "not said yes" in (KF.load(store).get("holds") or {}).get("fb1", {}).get("blocker", ""))
check("wait before her yes: no model call wasted on it", not [c for c in CALLS if "fb1" in c[1]])
nw = len([o for o in KF.load(store)["orders"] if o.get("action") == "wait"])
muse([{"id": "fb1", "client": cid, "state": "REPORTED_TO_KINO", "next_action_owner": "kino", "post_text": "Qui fait des tresses vers Testville ?",
       "last_activity_at": "2026-12-20T01:30:00Z"}])
rnd()
check("same blocker, nothing new from her: no second WAIT order", len([o for o in KF.load(store)["orders"] if o.get("action") == "wait"]) == nw)

# another person cannot answer her card
key = next(k for k, c in KF.load(store)["cards"].items() if c["kind"] == "consent")
check("someone else's tap is refused", KF.tap(key, "kctestother", True, store).get("err") == "not yours")
check("her own tap: yes", KF.tap(key, "kctestfb1", True, store).get("kind") == "consent")
check("her yes is recorded", KF.load(store)["clients"]["kctestfb1"]["consent"] == "yes")

paths, _ = rnd()
check("her yes reopens the prospect held before it", len(sent(KF.load(store)["orders"])) == 1)
KF._mut(lambda d: d.__setitem__("orders", []), store)
# same entry, same activity -> not decided again; new activity -> decided
n0 = len(CALLS)
rnd()
check("an entry already seen at that activity is not decided again", len(CALLS) == n0)
muse([{"id": "fb1", "client": cid, "state": "REPORTED_TO_KINO", "next_action_owner": "kino", "post_text": "Qui fait des tresses ?",
       "last_activity_at": "2026-12-20T01:05:00Z"}])
paths, _ = rnd()
o = KF.load(store)["orders"]
check("after her yes: his reply becomes an order for Muse", len(o) == 1 and o[0]["action"] == "reply" and o[0]["entry"] == "fb1")
check("orders file published", KF.ORDERS in paths and json.load(open(os.path.join(repo, KF.ORDERS)))["orders"][0]["text"].startswith("Bonjour"))

# the model cannot confirm before she accepted
muse([{"id": "fb1", "client": cid, "state": "REPLIED", "next_action_owner": "kino", "replies": [{"text": "Samedi 14h ?"}],
       "last_activity_at": "2026-12-20T02:00:00Z"}])
NEXT.clear()
NEXT.update(action="confirm", text="C'est bon pour samedi !", why="x")
rnd()
check("confirm without her accept -> held (no order)", len(sent(KF.load(store)["orders"])) == 1)

# propose -> a card for her; her accept -> confirm goes out
muse([{"id": "fb1", "client": cid, "state": "REPLIED", "next_action_owner": "kino", "replies": [{"text": "Samedi 14h, boho braids ?"}],
       "last_activity_at": "2026-12-20T02:10:00Z"}])
NEXT.update(action="propose", summary="boho braids, samedi 14h, Testville", text="Je vérifie et je reviens vers vous.")
rnd()
d = KF.load(store)
card = next((k for k, c in d["cards"].items() if c["kind"] == "client"), None)
check("propose: a customer card for her + a holding reply", card and d["props"]["fb1"]["status"] == "wait" and len(sent(d["orders"])) == 2)
NEXT.update(action="propose")
T[0] += 1
muse([{"id": "fb1", "client": cid, "state": "REPLIED", "next_action_owner": "kino", "last_activity_at": "2026-12-20T02:20:00Z"}])
rnd()
check("no second card for the same prospect", sum(1 for c in KF.load(store)["cards"].values() if c["kind"] == "client") == 1)
check("her accept on the card", KF.tap(card, "kctestfb1", True, store).get("status") == "yes")
NEXT.clear()
NEXT.update(action="confirm", text="C'est bon ! Réservez ici : https://example.test/booking", why="she accepted")
rnd()
o = KF.load(store)["orders"]
check("after her accept: the confirmation is ordered", o[-1]["action"] == "confirm")
# 12-20 Ryder: a second order for the same post while the first still waited -> it replaces it, and he saw it first
first = o[-1]["id"]
muse([{"id": "fb1", "client": cid, "state": "REPLIED", "next_action_owner": "kino", "last_activity_at": "2026-12-20T02:30:00Z"}])
NEXT.update(action="follow_up", text="Petit rappel : le lien pour réserver est toujours là.", why="new fact")
rnd()
o = KF.load(store)["orders"]
check("his prompt shows the unsent order for this post", first in CALLS[-1][1] and "NOT SENT YET" in CALLS[-1][1])
check("the new order replaces the unsent one (void, replaces=id)",
      o[-1]["replaces"] == first and next(x for x in o if x["id"] == first).get("void") is True)
check("only one standing order for the post", len(KF._open_orders(o, {"id": "fb1"})) == 1)
check("an order Muse only holds (kino_order, no send logged) is still open",
      len(KF._open_orders(o, {"id": "fb1", "kino_order": o[-1]["id"]})) == 1)
muse([{"id": "fb1", "client": cid, "state": "SENT", "kino_order": o[-1]["id"], "sent_at": "2026-12-20T02:39:00Z", "next_action_owner": "kino",
       "last_activity_at": "2026-12-20T02:40:00Z"}])
NEXT.update(action="follow_up", text="Merci !", why="after sent")
rnd()
check("an order Muse logged as sent is not voided by the next one", not KF.load(store)["orders"][-1]["replaces"])
# 12-20 owner: "if the user comes to the Kino chat, will he recognise him?" - a personal link per Facebook person
check("12-22: no link offered before they answered", "kinochat?k=Tfb1" not in CALLS[-1][1])
muse([{"id": "fb1", "client": cid, "state": "REPLIED", "next_action_owner": "kino", "post_text": "Qui fait des tresses ?",
       "last_activity_at": "2026-12-20T02:50:00Z"}])
NEXT.update(action="follow_up", text="On en parle ici : https://chat.example.test/kinochat?k=Tfb1", channel="comment", why="x")
rnd()
o = KF.load(store)["orders"]
check("an order giving the link is marked chat_link", o[-1].get("chat_link") is True)
th = KF.thread_for("fb1", store)
check("Kino Chat: the thread is known, with what he wrote", "Qui fait des tresses" in th and "kinochat?k=Tfb1" in th)
check("Kino Chat: link from a public comment -> probably them, check gently", "PUBLIC comment" in th)
KF._mut(lambda d: d["orders"][-1].update(channel="message"), store)
check("Kino Chat: link from a private message -> this is that person", "private message: this is that person" in KF.thread_for("fb1", store))
check("Kino Chat: an unknown Facebook entry gives nothing", KF.thread_for("nope", store) == "")
NEXT.update(channel="")
check("mine(): her conversation knows the prospect and her answer", "yes" in KF.mine("kctestfb1", store) and "fb1" in KF.mine("kctestfb1", store))
check("mine(): another member sees nothing", KF.mine("kctestother", store) == "")

# Kino spots on his own who needs customers (several clients at once)
KF.USERS = os.path.join(tmp, "users.json")
json.dump([{"id": "kctestfb1"}, {"id": "memberbaker"}, {"id": "memberchat"}, {"id": "kino"}, {"id": "kctestzzz"}], open(KF.USERS, "w"))
KF.PERSON = lambda uid: uid
for who, notes in (("memberbaker", ["Bakes wedding cakes at home, sells to order.", "Wants more orders this winter.", "Area: Testtown."]),
                   ("memberchat", ["Likes films.", "Talks about her cat.", "Works as a nurse in a hospital."])):
    json.dump({"notes": notes}, open(os.path.join(KF.MEM, who + ".json"), "w"))
_ist, KF._is_test = KF._is_test, _real_is_test        # the live rule for this check
check("members(): never tests, the owner or system chats", sorted(KF.members()) == ["memberbaker", "memberchat"])
KF._is_test = _ist
JUDGED = []


def ask2(system, user):
    if system == KF.DETECT_SYS:
        JUDGED.append(user)
        return {"needs": "cakes" in user, "why": "sells cakes to order" if "cakes" in user else "no business"}
    return ask(system, user)


KF.ASK = ask2
paths, msgs = rnd()
d = KF.load(store)
check("he judged both members himself", len(JUDGED) == 2)
check("the baker is taken on by Kino (nobody asked)", d["clients"].get("memberbaker", {}).get("by") == "kino")
check("the baker gets her consent card", any(c["kind"] == "consent" and c["who"] == "memberbaker" for c in d["cards"].values()))
check("the nurse who only chats is left alone", "memberchat" not in d["clients"])
check("a second brief goes to Muse under its own id", any(KF._cid("memberbaker") in m[2] for m in msgs))
check("both clients in the briefs file", {KF._cid("kctestfb1"), KF._cid("memberbaker")} <= set(json.load(open(os.path.join(repo, KF.BRIEFS)))["clients"]))
rnd()
check("same notes: not judged again", len(JUDGED) == 2)
json.dump({"notes": ["Likes films.", "Talks about her cat.", "Works as a nurse.", "Starting to sell her cakes too."]},
          open(os.path.join(KF.MEM, "memberchat.json"), "w"))
T[0] += KF.DETECT_EVERY_S
rnd()
check("notes changed + a day later: judged again, and now taken on", len(JUDGED) == 3 and KF.load(store)["clients"]["memberchat"]["by"] == "kino")
bk = next(k for k, c in KF.load(store)["cards"].items() if c["kind"] == "consent" and c["who"] == "memberbaker")
KF.tap(bk, "memberbaker", False, store)
T[0] += KF.DETECT_EVERY_S
paths, msgs = rnd()
check("her no is final: no new card, no brief", sum(1 for c in KF.load(store)["cards"].values() if c["who"] == "memberbaker") == 1
      and KF._cid("memberbaker") not in json.load(open(os.path.join(repo, KF.BRIEFS)))["clients"])
# a prospect tagged for one client is decided with THAT client's facts
muse([{"id": "fb9", "client": KF._cid("memberchat"), "state": "REPORTED_TO_KINO", "next_action_owner": "kino", "last_activity_at": "x"}])
KF._mut(lambda d: d["clients"]["memberchat"].update(consent="yes", brief={"service": "cakes"}), store)
NEXT.clear(); NEXT.update(action="reply", text="Bonjour, je suis Kino...", why="x")
n0 = len(CALLS)
rnd()
check("each prospect is matched to its own client", '"cakes"' in CALLS[-1][1] and "braids" not in CALLS[-1][1])

# 2026-12-20 (owner): Kino knows his cards; an answer in words counts; a card can be shown again
T[0] += 1
KF._mut(lambda d: d["clients"].__setitem__("memberwords", {"uid": "memberwords", "consent": "asked"}), store)
KF._mut(lambda d: d["cards"].__setitem__("fbcwords1", {"kind": "consent", "uid": "memberwords", "who": "memberwords", "fr": "Je peux te trouver des clients ?",
                                                      "en": "x", "t": T[0] - 7200, "delivered": T[0], "status": "wait"}), store)
m = KF.mine("memberwords", store)
check("mine(): he sees the card, its words and that it waits", "fbcwords1" in m and "Je peux te trouver des clients" in m and "WAITING" in m)
check("mine(): he is told how to record a spoken answer and re-show the card", "#clients reponse" in m and "#clients carte" in m)
check("card(): a waiting card of theirs can be shown again", (KF.card("fbcwords1", "memberwords", store) or {}).get("key") == "fbcwords1")
check("card(): never someone else's card", KF.card("fbcwords1", "memberbaker", store) is None)
r = KF.tap("fbcwords1", "memberwords", True, store, via="words")
check("an answer in words counts like the button", r.get("status") == "yes" and KF.load(store)["clients"]["memberwords"]["consent"] == "yes")
check("mine(): the answer shows as given by words", "by words" in KF.mine("memberwords", store))
check("card(): an answered card is not shown again", KF.card("fbcwords1", "memberwords", store) is None)

# 2026-12-20 (owner): Kinoverse itself is a client - warm leads for its own services and for anything a provider can do
KF.CATALOGUE = lambda: "YOUR SERVICES: website 59 EUR; flyer 10 EUR"
KF.PERSON = lambda uid: {"kctestfb1": "kctestfb1", "kctestother": "kctestother", "kino": "kino"}.get(uid, uid)
HB = []
_old_ask = ask


def ask_h(system, user):
    if system == KF.HOUSE_BRIEF_SYS:
        HB.append(user)
        return {"service": "websites, flyers, and a provider for other needs", "area": "worldwide", "prices": "site 59 EUR",
                "languages": ["fr", "en"], "good_customer": "x", "search_for": "y", "not_for": "z"}
    return _old_ask(system, user)


KF.ASK = ask_h
g = json.load(open(gates))
json.dump(dict(g, facebook_outreach="on", facebook_house="off"), open(gates, "w"))
rnd()
check("house: off by default, no Kinoverse client", "kinoverse" not in KF.load(store)["clients"])
json.dump(dict(g, facebook_outreach="on", facebook_house="on"), open(gates, "w"))
paths, msgs = rnd()
hc = KF.load(store)["clients"].get("kinoverse") or {}
hid = KF._cid("kinoverse")
check("house: the owner's go = yes, no consent card", hc.get("consent") == "yes" and hc.get("house") and
      not any(c.get("who") == "kinoverse" for c in KF.load(store)["cards"].values()))
check("house: brief built from the catalogue, with the public site", HB and "website 59 EUR" in HB[0] and
      hc.get("brief", {}).get("public_page") == "https://kinoverseai.com")
check("house: Muse gets the Kinoverse brief (warm only, any provider)", any(hid in m[2] and "No cold messages" in m[2] for m in msgs))
check("house: the brief file carries it", hid in json.load(open(os.path.join(repo, KF.BRIEFS), encoding="utf-8"))["clients"])
muse([{"id": "fb-h-1", "client": hid, "state": "REPORTED_TO_KINO", "post_text": "Who can make me a logo and a site?",
       "last_activity_at": "a1"}])
NEXT.clear(); NEXT.update(action="propose", text="Hello, I am Kino...", summary="wants a logo and a site, budget 100", why="hot")
rnd()
d = KF.load(store)
check("house: a hot lead is kept as a lead, no member card", (d["props"].get("fb-h-1") or {}).get("status") == "lead" and
      not any(c.get("entry") == "fb-h-1" for c in d["cards"].values()))
check("house: his words go out", any(o.get("entry") == "fb-h-1" and o.get("text") for o in d["orders"]))
check("house: the lead shows in the owner's chat context", "wants a logo and a site" in KF.mine("kino", store))
check("house: a member never sees Kinoverse's leads", "logo" not in KF.mine("kctestfb1", store))
muse([{"id": "fb-h-2", "client": hid, "state": "REPORTED_TO_KINO", "post_text": "x", "last_activity_at": "a1"}])
NEXT.clear(); NEXT.update(action="confirm", text="booked!", why="x")
rnd()
check("house: confirm/decline do not exist for Kinoverse (no member tap)",
      not any(o.get("entry") == "fb-h-2" for o in sent(KF.load(store)["orders"])))
check("house: its own system prompt", any(c[0] == KF.HOUSE_SYS[:30] for c in CALLS))

# 12-23 (owner: initial contact != transaction; complete the Facebook workflow): her request, still without her yes, is
# answered by Kino as Kinoverse the matchmaker once the house is on - never naming her; her own card/consent untouched
g2 = json.load(open(gates))
json.dump(dict(g2, facebook_clients=["kctestfb1", "kctestother"]), open(gates, "w"))
json.dump({"notes": ["Nails at home in Otherville.", "Public page https://example.test/othernails"]},
          open(os.path.join(KF.MEM, "kctestother.json"), "w"))
muse([])
rnd()                                                   # her consent card goes out; no yes yet
cid2 = KF._cid("kctestother")
muse([{"id": "fbo1", "client": cid2, "state": "REPORTED_TO_KINO", "next_action_owner": "kino", "post_text": "Qui fait des ongles vers Otherville ?",
       "last_activity_at": "2026-12-20T01:30:00Z"}])
NEXT.clear(); NEXT.update(action="reply", text="Bonjour, je suis Kino de Kinoverse : je peux vous trouver une tresseuse.", why="asked publicly")
n0 = len(CALLS)
rnd()
d = KF.load(store)
fc = [c for c in CALLS[n0:] if "Qui fait des ongles" in c[1]]
check("fallback: a held member request is decided as Kinoverse (house prompt)", fc and any(c[0] == KF.HOUSE_SYS[:30] for c in CALLS[n0:]))
check("fallback: the prompt says never name the member, nothing promised",
      fc and "Never name, describe or hint at that member" in fc[-1][1] and "othernails" not in fc[-1][1] and "Nails at home" not in fc[-1][1])
check("fallback: his first honest answer goes out", any(o.get("entry") == "fbo1" and o.get("text") for o in sent(d["orders"])))
check("fallback: no hold left on it", "fbo1" not in (d.get("holds") or {}))
check("fallback: her consent is unchanged (still asked)", d["clients"]["kctestother"].get("consent") == "asked")
n0 = len(CALLS)
rnd()
check("fallback: decided once, not again without news", not [c for c in CALLS[n0:] if "Qui fait des ongles" in c[1]])

# businesses in the threads (owner 12-20): off unless facebook_business on; then one private message, members shown to him
BIZ = {"id": "fb-b-1", "client": hid, "kind": "business", "state": "REPORTED_TO_KINO", "offer_words": "Dispo lundi",
       "business_page": "https://example.test/salon", "last_activity_at": "b1"}
muse([BIZ])
NEXT.clear(); NEXT.update(action="reply", text="Hello, Kino here...", channel="", why="x")
n0 = len(CALLS)
rnd()
check("business: switch off -> no model call, no order", len(CALLS) == n0 and
      not any(o.get("entry") == "fb-b-1" for o in sent(KF.load(store)["orders"])))
json.dump(dict(g, facebook_outreach="on", facebook_house="on", facebook_business="on"), open(gates, "w"))
muse([dict(BIZ, last_activity_at="b2")])
rnd()
o = [o for o in KF.load(store)["orders"] if o.get("entry") == "fb-b-1"]
check("business: switch on -> his message goes as a private message", o and o[-1].get("channel") == "message")
check("business: he sees his members (service, area) to protect them", "braids and locs | Testville" in CALLS[-1][1])
check("business: the prompt allows a public comment only under their own post when a DM cannot reach them",
      "THEIR OWN post" in CALLS[-1][1])
muse([dict(BIZ, last_activity_at="b2c", next_action="DM cannot be delivered")])
NEXT.update(channel="comment", text="Nice offer - Kino here")
rnd()
o = [o for o in KF.load(store)["orders"] if o.get("entry") == "fb-b-1"]
check("business: his chosen public comment stays a comment (owner 12-20 Ryder)", o[-1].get("channel") == "comment")
NEXT.update(channel="")
check("business: the house prompt knows partners and members first", "win-win partnership" in KF.HOUSE_SYS and
      "YOUR MEMBERS" in KF.HOUSE_SYS)
check("business: Muse is asked to log sellers in threads", any("kind=business" in m[2] for m in msgs))

# the partnership pipeline (owner 12-20): investigate via Muse/Dot, judge again on evidence, registry + deal book reused
class FakeDL:
    TERMINAL = ("done", "failed", "rejected", "cancelled", "expired")
    def __init__(self):
        self.st, self.sent = {"jobs": {}}, []
    def _load(self, path=None):
        return self.st
    def capabilities(self, repo, now=None, path=None):
        return {"muse": {}, "dot": {}}
    def route(self, tt, caps, st, now=None, prefer=None, deadline_h=None):
        return {"to": "local", "why": "x", "options": [{"to": "local", "score": 0.9}, {"to": "dot", "score": 0.5},
                                                       {"to": "muse", "score": 0.6}]}
    def submit(self, repo, sp, caps, now=None, path=None, fit=None):
        jid = "job-kino-t-%d" % len(self.sent)
        self.sent.append(sp)
        self.st["jobs"][jid] = {"to": sp["to"], "type": sp["task_type"], "status": "submitted", "lead_id": sp["lead_id"]}
        return {"job": {"job_id": jid}, "rel": "radar/coordination/jobs/kino/%s.json" % jid, "to": sp["to"], "why": "x"}


FD = FakeDL()
KF.DL = FD
KF.SUP_PATH = os.path.join(tmp, "sup.json")
KF.DEAL_PATH = os.path.join(tmp, "deals.json")
import kino_suppliers as KS, kino_brokerage as BR
KS.LOG, BR.LOG = os.path.join(tmp, "sup.log"), os.path.join(tmp, "br.log")
P = {"id": "fb-p-1", "client": hid, "kind": "business", "state": "REPORTED_TO_KINO", "offer_words": "Sites web pas chers",
     "business": "Studio Test", "business_page": "https://facebook.com/studiotest", "last_activity_at": "p1"}
muse([P])
NEXT.clear(); NEXT.update(action="wait", track="partner", stage="investigating", research="is their work good, what do they charge?",
                          why="unknown quality, could take overflow")
paths, _ = rnd()
pr = KF.load(store)["partners"].get("fb-p-1") or {}
check("pipeline: an unknown seller is kept, investigating, not dropped", pr.get("stage") == "investigating" and pr.get("track") == "partner")
check("pipeline: his question goes to a teammate (never his own queue), linked to the business",
      FD.sent and FD.sent[-1]["to"] == "muse" and FD.sent[-1]["lead_id"] == "fbp:fb-p-1" and "what do they charge" in FD.sent[-1]["brief"])
check("pipeline: the job file is committed with his round", any("jobs/kino" in x for x in paths))
check("pipeline: Muse sees it on his partners board", any(x["entry"] == "fb-p-1" and x["stage"] == "investigating" for x in
      json.load(open(os.path.join(repo, KF.PARTNERS), encoding="utf-8"))["partners"]))
n0 = len(CALLS)
rnd()
check("pipeline: no new judgement while his question is out", len(CALLS) == n0)
jid = list(FD.st["jobs"])[-1]
FD.st["jobs"][jid].update(status="done", result={"summary": "good portfolio, 20 sites, prices 300-600 EUR, no own leads",
                                                  "findings": [{"claim": "12 reviews 4.8", "source": "https://x.test"}]})
NEXT.clear(); NEXT.update(action="wait", track="partner", stage="qualified", website="https://studiotest.example",
                          why="solid work, needs clients: partner for overflow")
rnd()
pr = KF.load(store)["partners"]["fb-p-1"]
check("pipeline: the research result comes back to him and he judges again", "20 sites" in CALLS[-1][1] and
      pr.get("stage") == "qualified" and not pr.get("due"))
check("pipeline: he sees his own past verdicts", "unknown quality" in CALLS[-1][1])
check("pipeline: qualified with its own site -> supplier registry (checked at source there)",
      pr.get("supplier_id") == "studiotest.example" and
      (KS.load(KF.SUP_PATH)["suppliers"].get("studiotest.example") or {}).get("status") == "candidate")
muse([dict(P, last_activity_at="p2", replies=["Oui intéressé, on en parle"])])
NEXT.clear(); NEXT.update(action="propose", track="partner", stage="contact", text="Super, voici...", summary="partner: overflow sites, share to agree",
                          why="interested")
rnd()
pr = KF.load(store)["partners"]["fb-p-1"]
dl = BR.load(KF.DEAL_PATH)["deals"].get(pr.get("deal") or "") or {}
check("pipeline: interest -> one deal in his deal book, commission still to agree", dl.get("lead") == "fbp:fb-p-1" and
      dl.get("method") == "referral_commission" and dl.get("supplier") == "studiotest.example" and not dl.get("steps"))
check("pipeline: the house prompt says commission agreed first, Whop, no pretending", "agreed by both BEFORE" in KF.HOUSE_SYS and
      "Whop" in KF.HOUSE_SYS and "never pretend you have one" in KF.HOUSE_SYS)
# a second business: research budget used up -> watch, rechecked later, not every round
P2 = dict(P, id="fb-p-2", business_page="https://facebook.com/other", last_activity_at="q1")
muse([P2])
KF._mut(lambda x: x["partners"].__setitem__("fb-p-2", {"research_n": KF.RESEARCH_MAX, "verdicts": [], "evidence": []}), store)
NEXT.clear(); NEXT.update(action="wait", track="supplier", stage="investigating", research="more?", recheck_days=5, why="x")
k0 = len(FD.sent)
rnd()
pr2 = KF.load(store)["partners"]["fb-p-2"]
check("pipeline: research capped -> watch with a recheck date", len(FD.sent) == k0 and pr2.get("stage") == "watch" and
      abs(pr2.get("next_look", 0) - (T[0] + 5 * 86400)) < 5)
n0 = len(CALLS)
rnd()
check("pipeline: a watch is not judged again before its date", len(CALLS) == n0)
T[0] += 6 * 86400
rnd()
check("pipeline: after the date he looks again", any("fb-p-2" in c[1] for c in CALLS[n0:]))
# a seller Muse did not tag: his own reading (a road + a stage) puts it in the pipeline; a plain lead never
muse([{"id": "fb-p-3", "client": hid, "state": "REPORTED_TO_KINO", "post_text": "I build sites", "last_activity_at": "r1"},
      {"id": "fb-p-4", "client": hid, "state": "REPORTED_TO_KINO", "post_text": "need a logo", "last_activity_at": "r1"}])
NEXT.clear(); NEXT.update(action="wait", track="partner", stage="watch", recheck_days=3, why="a seller, later")
rnd()
check("pipeline: his own reading of an untagged seller counts", (KF.load(store)["partners"].get("fb-p-3") or {}).get("stage") == "watch")
KF.DL = None

# 12-22 (owner: a 9.99 EUR + link first comment): the first word is checked before Muse can post it; one rewrite
SEQ = []


def ask_seq(system, user):
    CALLS.append((system[:30], user))
    return dict(SEQ.pop(0)) if SEQ else {"action": "wait", "why": "x"}


E1 = {"id": "fg1", "state": "REPORTED_TO_KINO", "post_text": "Qui pose des french curls vers Juvisy ?"}
HC = {"house": True, "consent": "yes", "brief": {}}
SEQ[:] = [{"action": "reply", "text": "Ma recherche coute 9,99 EUR : https://x.test", "why": "a"},
          {"action": "reply", "text": "Bonjour ! Je peux vous aider a trouver une coiffeuse, dites-moi si ca vous interesse.", "why": "b"}]
n0 = len(CALLS)
r = KF._decide(E1, HC, None, ask_seq, link="https://chat.example.test/kinochat?k=Tfg1")
check("first word with a price: not sent, he rewrites it once himself", len(CALLS) - n0 == 2 and "YOUR TEXT WAS NOT SENT" in CALLS[-1][1])
check("first word: his rewrite (short, no price, no link) goes", r["action"] == "reply" and "9,99" not in r["text"])
check("first word: no chat link offered before they answered", "kinochat?k=Tfg1" not in CALLS[n0][1])
SEQ[:] = [{"action": "reply", "text": "Prix 9,99 EUR", "why": "a"}, {"action": "reply", "text": "voir https://x.test", "why": "b"}]
r = KF._decide(E1, HC, None, ask_seq)
check("first word still unfit after the rewrite -> wait with the reason, nothing sent", r["action"] == "wait" and not r["text"].strip()
      or r["action"] == "wait" and "first word" in (r.get("hold") or {}).get("blocker", ""))
SEQ[:] = [{"action": "reply", "text": "x" * 400, "why": "a"}, {"action": "wait", "why": "later"}]
r = KF._decide(E1, HC, None, ask_seq)
check("first word too long -> rewrite asked", "too long" in CALLS[-1][1] and r["action"] == "wait")
SEQ[:] = [{"action": "follow_up", "text": "Voici le lien : https://chat.example.test/kinochat?k=Tfg1 - 3,99 EUR", "why": "a"}]
n0 = len(CALLS)
r = KF._decide(dict(E1, state="REPLIED", replies=[{"text": "oui ca m'interesse"}]), HC, None, ask_seq,
               link="https://chat.example.test/kinochat?k=Tfg1")
check("once they answered: link offered and price allowed, no rewrite", len(CALLS) - n0 == 1 and r["action"] == "follow_up"
      and "kinochat?k=Tfg1" in CALLS[-1][1])

# 12-23 (owner pt 3): a void order goes out without its text; one standing order per entry; a void send is caught
O = [{"id": "o1", "entry": "e1", "action": "reply", "text": "old text", "void": True},
     {"id": "o2", "entry": "e1", "action": "reply", "text": "new text", "replaces": "o1"},
     {"id": "o3", "entry": "e2", "action": "reply", "text": "other"}]
X = [KF._export_order(o) for o in O]
check("void order exported without its text", "text" not in X[0] and X[0]["void"] is True and X[1]["text"] == "new text")
check("standing = the latest valid order per entry", KF.standing_orders(O) == {"e1": "o2", "e2": "o3"})
check("a send logged on a void order is caught",
      KF.void_sends(O, [{"id": "e1", "kino_order": "o1", "sent_at": "x"}, {"id": "e2", "kino_order": "o3", "sent_at": "x"}])
      == [("e1", "o1")])
check("a held (unsent) void order is not a void send", KF.void_sends(O, [{"id": "e1", "kino_order": "o1"}]) == [])

# lane: his Facebook talk is the leads share
import kino_spend_guard as SG
check("lane: kino_fb = leads", SG.lane_of("kino_fb:_ask", "kino_fb.log") == "leads")
# 12-23 dispatcher (owner pt 6): a provider confirmed -> Kino decides his words for the poster, Muse posts them
json.dump({"facebook_outreach": "on", "facebook_clients": ["kctestfb1"]}, open(gates, "w"))
KF._mut(lambda d: d["clients"].setdefault("kctestfb1", {}).update(consent="yes"), store)
NOTE = "A PROVIDER CONFIRMED FOR THIS REQUEST (dispatcher): braids (Testville)"
KF.INTROS = {"fbi": ("dem~sup-c", NOTE)}
muse([{"id": "fbi", "client": cid, "state": "WAITING", "next_action_owner": "muse", "post_text": "Tresses samedi ?",
       "last_activity_at": "2026-12-20T05:00:00Z"}])
KF._mut(lambda d: d["seen"].update(fbi="2026-12-20T05:00:00Z"), store)      # nothing new from the poster herself
NEXT.clear(); NEXT.update(action="reply", text="Bonne nouvelle, une coiffeuse peut vous recevoir samedi.", sent_as="page",
                          why="provider confirmed")
n0 = len(CALLS)
rnd()
d = KF.load(store)
it = (d.get("intros") or {}).get("dem~sup-c") or {}
check("intro: a confirmed provider makes the entry his move again", len(CALLS) > n0 and NOTE in CALLS[-1][1])
check("intro: his words become an order for Muse, linked to the introduction", it.get("order") and
      any(o["id"] == it["order"] and o["entry"] == "fbi" for o in d["orders"]))
check("intro: not sent until Muse logs it", not it.get("sent"))
KF.INTROS = {}
muse([{"id": "fbi", "client": cid, "state": "SENT", "kino_order": it.get("order"), "sent_at": "2026-12-20T06:00:00Z",
       "exact_text_sent": "x", "last_activity_at": "2026-12-20T06:00:00Z"}])
rnd()
check("intro: Muse's send log marks it sent", (KF.load(store)["intros"]["dem~sup-c"]).get("sent"))

print("\n%d passed, %d failed" % tuple(OK))
sys.exit(1 if OK[1] else 0)
