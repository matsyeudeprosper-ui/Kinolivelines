"""test_fbpage_1223.py - 2026-12-23 (owner: "Yes I allow" - Muse sends Kino's exact first message to a provider's Facebook
business page). The page must be the one the provider's OWN site links; the route opens only while Muse's own capability
document declares provider_first_contact; one first message per match, a daily cap, the first-word gate; it counts as SENT
only when Muse logs it. Synthetic data, temp stores, no model, no web, never the live books."""
import os, sys, tempfile
ROB = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots")
sys.path.insert(0, ROB)
import kino_source_check as SC
import kino_suppliers as KS
import kino_match as M
import kino_fb as KF
import kino_agenda as KA
import kino_work as KW

tmp = tempfile.mkdtemp()
KF.STORE = os.path.join(tmp, "never_live_fb.json")
KF.LOG = os.path.join(tmp, "fb.log")
M.STORE = os.path.join(tmp, "never_live_match.json")
M.LOG = os.path.join(tmp, "m.log")
KS.STORE = os.path.join(tmp, "never_live_sup.json")
KS.LOG = os.path.join(tmp, "s.log")
FBS = os.path.join(tmp, "fb.json")

ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)

now = 1_800_000_000.0

# 1. the page their own site links (link shape only)
h = ('<a href="https://www.facebook.com/SalonTest/">fb</a><a href="https://www.facebook.com/sharer/sharer.php?u=x">s</a>'
     '<a href="https://m.facebook.com/SalonTest?ref=footer">fb2</a><a href="https://facebook.com/groups/123">g</a>')
pc = SC.page_contacts(h, "")
check("site links: their page found once, share button and group skipped", pc.get("facebook") == ["https://www.facebook.com/SalonTest"])
check("fb_norm: one spelling", KS.fb_norm("https://m.facebook.com/SalonTest/?x=1") == "https://www.facebook.com/salontest")
check("fb_norm: not facebook -> empty", KS.fb_norm("https://salon.test/") == "")

# 2. verification: a facebook_page contact is kept only when their own site links it
def fetch_with(html):
    return lambda u: {"status": "ok", "text": "Salon Test - prenez rendez-vous, contactez-nous pour toute demande",
                      "final": u, "facts": {"contacts": SC.page_contacts(html, "")}}
def ask_contact(url):
    return lambda sys_, user: {"exists": True, "name": "Salon Test", "services": ["coiffure"], "coverage": ["Paris"],
                               "contact": {"channel": "facebook_page", "detail": url, "url": url},
                               "approach": {"ok": True, "quote": "contactez-nous pour toute demande", "why": "invites"}}
s = {"website": "https://salon.test/", "claims": {}}
r = KS.verify_one(s, ask_contact("https://www.facebook.com/SalonTest"), fetch=fetch_with(h))
check("verify: the linked page is kept as facebook_page", r["contact"] == {"channel": "facebook_page",
      "detail": "https://www.facebook.com/salontest", "url": "https://www.facebook.com/salontest"})
r = KS.verify_one(s, ask_contact("https://www.facebook.com/SomeoneElse"), fetch=fetch_with(h))
check("verify: a page their site does not link is dropped (never a guess)", r["contact"]["channel"] == "none")
r = KS.verify_one(s, ask_contact("https://www.facebook.com/SalonTest"), fetch=fetch_with("<p>no links</p>"))
check("verify: no link on their site -> no Facebook door", r["contact"]["channel"] == "none")

# 3. the door: only while Muse declares the route, only with their invitation, never an opted-out page
M._opted = lambda a: a == "https://www.facebook.com/optedout"
p = {"src": "registry", "contact": {"channel": "facebook_page", "detail": "https://www.facebook.com/salontest",
                                    "url": "https://www.facebook.com/salontest"},
     "approach": {"ok": True, "quote": "contactez-nous"}}
M.FB_PAGE_OPEN = True
dr = M.door(p)
check("door: fb_page to their page when the route is open", dr and dr[0] == "fb_page" and dr[1] == "https://www.facebook.com/salontest")
M.FB_PAGE_OPEN = False
check("door: closed while Muse has not declared it", M.door(p) is None)
M.FB_PAGE_OPEN = True
check("door: no invitation on their site -> none", M.door(dict(p, approach={"ok": False})) is None)
check("door: an opted-out page -> none", M.door(dict(p, contact={"channel": "facebook_page",
      "url": "https://www.facebook.com/optedout", "detail": ""})) is None)
check("door: email still works as before", M.door(dict(p, contact={"channel": "email", "detail": "a@salon.test"}))[0] == "email")

# 4. Muse's capability decides (structure: the declared job type)
import kino_delegate as D
import kino_coordination as KC
M.FB_PAGE_OPEN = None
real_caps, real_bridge = D.capabilities, KC._bridge
KC._bridge = lambda: tmp
D.capabilities = lambda repo, now=None, path=None: {"muse": {"task_types": [{"type": "provider_first_contact"}]}}
M._FBP[:] = [0.0, False]
check("route open when Muse's document declares provider_first_contact", M.fb_page_open(now) is True)
D.capabilities = lambda repo, now=None, path=None: {"muse": {"task_types": [{"type": "contact_discovery"}]}}
M._FBP[:] = [0.0, False]
check("route closed without the declaration", M.fb_page_open(now) is False)
D.capabilities = lambda repo, now=None, path=None: (_ for _ in ()).throw(OSError("no bridge"))
M._FBP[:] = [0.0, False]
check("route closed when the Bridge cannot be read (fail closed)", M.fb_page_open(now) is False)
D.capabilities, KC._bridge = real_caps, real_bridge
M.FB_PAGE_OPEN = True

# 5. the order: first-word gate, one per match, daily cap, fields
KF.FIRST_CHECK = lambda t: "it names an amount or a percentage" if "%" in t else ""
r = KF.provider_order("m1", "demand:a1", "https://www.facebook.com/salontest", "Bonjour, ici Kino (IA, Kinoverse): "
                      "une personne a Paris cherche une coiffeuse pour une perruque. Vous prenez ce genre de demande ?",
                      "fits", now, FBS)
d = KF.load(FBS)
o = d["orders"][-1] if d["orders"] else {}
check("order written", r == "" and o.get("kind") == "provider_first_contact")
check("order: page message from his page to their page", o.get("channel") == "message" and o.get("sent_as") == "page"
      and o.get("page_url") == "https://www.facebook.com/salontest" and o.get("entry") == "prov-m1")
check("order: standing for Muse", KF.standing_orders(d["orders"]).get("prov-m1") == o.get("id"))
check("one first message per match", "already ordered" in KF.provider_order("m1", "demand:a1", "https://www.facebook.com/salontest",
                                                                           "Bonjour encore", "", now, FBS))
check("first-word gate applies", KF.provider_order("m2", "demand:a2", "https://www.facebook.com/x", "Bonjour, 20% pour vous",
                                                   "", now, FBS).startswith("not sent"))
check("empty text refused", KF.provider_order("m2", "demand:a2", "https://www.facebook.com/x", "  ", "", now, FBS) == "no text")
KF.provider_order("m3", "demand:a3", "https://www.facebook.com/b", "Bonjour, une demande pour vous ?", "", now, FBS)
KF.provider_order("m4", "demand:a4", "https://www.facebook.com/c", "Bonjour, une demande pour vous ?", "", now, FBS)
check("daily cap", "today already" in KF.provider_order("m5", "demand:a5", "https://www.facebook.com/d", "Bonjour ?", "", now, FBS))
check("next day open again", KF.provider_order("m5", "demand:a5", "https://www.facebook.com/d", "Bonjour ?", "", now + 86400, FBS) == "")

# 6. sent only when Muse logs it; their reply -> answered
marks = []
oid1 = KF.load(FBS)["prov"]["m1"]["order"]
KF.provider_sync([{"id": "prov-m1", "kino_order": oid1, "state": "HELD"}], now, FBS, mark=lambda a, v: marks.append((a, dict(v))))
check("held by Muse (no sent_at) -> not sent", not KF.load(FBS)["prov"]["m1"].get("sent"))
KF.provider_sync([{"id": "prov-m1", "kino_order": oid1, "sent_at": "2027-01-01T10:00:00Z", "exact_text_sent": "Bonjour..."}],
                 now + 60, FBS, mark=lambda a, v: marks.append((a, dict(v))))
check("Muse logged it -> sent", KF.load(FBS)["prov"]["m1"].get("sent") == now + 60)
check("the lead is marked with his agenda id", marks and marks[-1][0] == "demand:a1" and marks[-1][1].get("sent"))
KF.provider_sync([{"id": "prov-m1", "kino_order": oid1, "sent_at": "x", "exact_text_sent": "B", "replies": [{"text": "oui"}]}],
                 now + 120, FBS, mark=lambda a, v: marks.append((a, dict(v))))
check("their reply -> answered", KF.load(FBS)["prov"]["m1"].get("answered") == now + 120)
v1 = KF.load(FBS)["prov"]["m1"]
check("their words are kept for his agenda", v1.get("replies") == ["oui"] and v1.get("n_replies") == 1)
check("held order: no second message before Muse sent the first",
      "not sent it yet" in KF.provider_order("m3", "demand:a3", "https://www.facebook.com/b", "Encore ?", "", now + 200, FBS))
r = KF.provider_order("m1", "demand:a1", "https://www.facebook.com/salontest", "Merci ! Je vous envoie le detail: perruque, "
                      "Paris, cette semaine. Notre commission: 10% du montant, convenue par ecrit avant toute mise en relation.",
                      "they said yes", now + 300, FBS)
v1 = KF.load(FBS)["prov"]["m1"]
check("after their answer: his reply is ordered in the same conversation (first-word gate not applied to a reply)",
      r == "" and len(v1["orders"]) == 2 and KF.load(FBS)["orders"][-1]["kind"] == "provider_reply")
check("no second reply until they answer again", "only when they answer" in KF.provider_order(
      "m1", "demand:a1", "https://www.facebook.com/salontest", "Et alors ?", "", now + 400, FBS))
KF.provider_sync([{"id": "prov-m1", "kino_order": v1["orders"][-1], "sent_at": "x", "exact_text_sent": "M",
                   "replies": [{"text": "oui"}, {"text": "d'accord pour 10%"}]}], now + 500, FBS, mark=lambda a, v: None)
check("their second answer is seen through the newer order", KF.load(FBS)["prov"]["m1"].get("n_replies") == 2)
check("a provider entry never goes to a member's Facebook decide loop",
      'if eid.startswith("prov-"):' in open(os.path.join(ROB, "kino_fb.py"), encoding="utf-8").read())
check("an unrelated entry changes nothing", KF.provider_sync([{"id": "x", "kino_order": "ko-other", "sent_at": "x"}], now, FBS, mark=lambda a, v: None) == [])

# 7. his action
OP = {"demand:z1": {"id": "demand:z1", "status": "lead_act", "extra": {"channel": "fb_page", "contact": "https://www.facebook.com/salontest",
                                                                      "match": {"match": "mz1"}}},
      "demand:z2": {"id": "demand:z2", "status": "lead_act", "extra": {"channel": "email", "contact": "a@b.test"}}}
got = []
order = lambda mid, ag, page, tx, why="": got.append((mid, ag, page, tx)) or ""
r = KW.fbpage_action({"id": "demand:z1", "url": "https://www.facebook.com/SalonTest/", "text": "Bonjour"}, OP, lambda: True, order)
check("action: ordered for the right match and page", r.startswith("ordered") and got[-1][:3] == ("mz1", "demand:z1", "https://www.facebook.com/salontest"))
check("action: an email lead is refused", "nothing sent" in KW.fbpage_action({"id": "demand:z2", "text": "x"}, OP, lambda: True, order))
check("action: another page is refused", "not the page" in KW.fbpage_action({"id": "demand:z1", "url": "https://www.facebook.com/other",
                                                                            "text": "x"}, OP, lambda: True, order))
check("action: route closed -> nothing sent", "closed" in KW.fbpage_action({"id": "demand:z1", "text": "x"}, OP, lambda: False, order))
check("action: found by page when no id", KW.fbpage_action({"url": "https://www.facebook.com/salontest", "text": "B"}, OP, lambda: True, order).startswith("ordered"))
OP["demand:z1"]["status"] = "answered"
check("action: an answered lead can be replied to", KW.fbpage_action({"id": "demand:z1", "text": "Merci"}, OP, lambda: True, order).startswith("ordered"))
OP["demand:z1"]["status"] = "lead_lost"
check("action: a closed lead is refused", "nothing sent" in KW.fbpage_action({"id": "demand:z1", "text": "x"}, OP, lambda: True, order))
check("action is in the gate table", KW.GATES.get("fbpage") == "authority" and "fbpage" in KW.ON_BEHALF)

# 8. his agenda line
line = KA._apply_next({"id": "demand:z1", "channel": "fb_page", "contact": "https://www.facebook.com/salontest", "url": "supplier:x",
                       "match": {"role": "provider", "other": "a wig (Paris)", "why": "fits", "earn": "referral"}})
check("agenda: tells him the fbpage action with id and page", "fbpage" in line and "demand:z1" in line and "facebook.com/salontest" in line)

# 9. the offer loop lets a provider's page door through (email-only before)
src = open(os.path.join(ROB, "kino_match.py"), encoding="utf-8").read()
# 12-23 eve: the provider-channel lists are gone - the universal router (kino_route) decides
check("offer loop: no channel list for providers any more", 'dr[0] not in ("email", "fb_page")' not in src)
check("eligibility recheck: no channel list for providers any more", 'm.get("channel") not in ("email", "fb_page")' not in src)

print("\n%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
