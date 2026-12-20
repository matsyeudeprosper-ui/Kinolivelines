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
KF.PERSON = lambda uid: {"kctestfb1": "kctestfb1", "kctestother": "kctestother"}.get(uid, uid)
KF.MEM = os.path.join(tmp, "mem")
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
check("before the member's yes: no order goes out", not KF.load(store)["orders"])

# another person cannot answer her card
key = next(k for k, c in KF.load(store)["cards"].items() if c["kind"] == "consent")
check("someone else's tap is refused", KF.tap(key, "kctestother", True, store).get("err") == "not yours")
check("her own tap: yes", KF.tap(key, "kctestfb1", True, store).get("kind") == "consent")
check("her yes is recorded", KF.load(store)["clients"]["kctestfb1"]["consent"] == "yes")

paths, _ = rnd()
check("her yes reopens the prospect held before it", len(KF.load(store)["orders"]) == 1)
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
check("confirm without her accept -> held (no order)", len(KF.load(store)["orders"]) == 1)

# propose -> a card for her; her accept -> confirm goes out
muse([{"id": "fb1", "client": cid, "state": "REPLIED", "next_action_owner": "kino", "replies": [{"text": "Samedi 14h, boho braids ?"}],
       "last_activity_at": "2026-12-20T02:10:00Z"}])
NEXT.update(action="propose", summary="boho braids, samedi 14h, Testville", text="Je vérifie et je reviens vers vous.")
rnd()
d = KF.load(store)
card = next((k for k, c in d["cards"].items() if c["kind"] == "client"), None)
check("propose: a customer card for her + a holding reply", card and d["props"]["fb1"]["status"] == "wait" and len(d["orders"]) == 2)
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
check("mine(): her conversation knows the prospect and her answer", "yes" in KF.mine("kctestfb1", store) and "fb1" in KF.mine("kctestfb1", store))
check("mine(): another member sees nothing", KF.mine("kctestother", store) == "")

# lane: his Facebook talk is the leads share
import kino_spend_guard as SG
check("lane: kino_fb = leads", SG.lane_of("kino_fb:_ask", "kino_fb.log") == "leads")
print("\n%d passed, %d failed" % tuple(OK))
sys.exit(1 if OK[1] else 0)
