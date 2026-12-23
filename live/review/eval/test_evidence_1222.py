"""test_evidence_1222.py - owner 12-22 (second message): a teammate's verified evidence is kept and used end to end.
The StoryFlex shape, with synthetic names and addresses: Muse reads a Facebook post Kino cannot open, writes the door as a
sentence ("email published in the post itself: ..."), marks it contactable. Checked: the address survives to_post, the
source check (teammate_verified + contact), his reach step (contactable, no page research on a login wall), the release
(email door, intermediary note); a WhatsApp-only door is HELD with its reason; a re-verified same URL is judged again in
place (no duplicate) and wakes him; unknown comment counts and missing dates are never treated as zero / now; the four sides.
Synthetic data, temp files only - no network, no model, no live store."""
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots"))
import kino_contact_find as CF    # noqa: E402
import kino_coordination as KC    # noqa: E402
import kino_demand as KD          # noqa: E402
import kino_partner_leads as PL   # noqa: E402
import kino_source_check as SC    # noqa: E402

T = tempfile.mkdtemp(prefix="evidtest_")
CF.LOG, KD.LOG, SC.LOG, PL.LOG = (os.path.join(T, x) for x in ("cf.log", "kd.log", "sc.log", "pl.log"))
STORE = os.path.join(T, "kino_demand.json")
ok = bad = 0


def t(name, cond):
    global ok, bad
    ok += bool(cond)
    bad += not cond
    print(("PASS " if cond else "FAIL ") + name)


now = time.time()


def iso(x):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(x))


URL = "https://www.facebook.com/groups/111/permalink/222/"
MUSE = {"source_url": URL, "exact_request": "Looking for a short-form video editor; send 3 edits by email.",
        "requester": "Test Studio", "published_at": iso(now - 7 * 3600), "lang": "en",
        "permitted_contact": "email published in the post itself: editor.jobs@example.org",
        "open_evidence": "re-read: still visible, 1 comment, no closed note", "verified_at": iso(now - 600),
        "priority": "STILL_OPEN", "contact_status": "IMMEDIATELY_CONTACTABLE", "contact_verified_at": iso(now - 600),
        "contact_evidence": "post invites email applications", "comment_count": 1, "closed": False, "warmth": "WARM"}

# ---- 1. to_post keeps the evidence
p = PL.to_post("muse", dict(MUSE))
t("address taken out of Muse's sentence", p["contact"] == "editor.jobs@example.org" and p["channel"] == "email")
t("comment count kept (1), open check time kept", p["replies"] == 1 and abs(p["open_checked_at"] - (now - 600)) < 2)
t("publication date is the post's own", abs(p["posted"] - (now - 7 * 3600)) < 2)
q = PL.to_post("muse", dict(MUSE, published_at=None, comment_count=None))
t("no publication date -> stays unknown (never the discovery time)", q["posted"] is None)
t("no comment count -> unknown, not zero", q["replies"] is None)
t("two different addresses in the sentence -> none picked", PL.to_post("muse", dict(MUSE, permitted_contact="a@x.org or b@y.org"))
  .get("contact") is None)

# ---- 2. the source check on a login page uses Muse's reading, door included
SC.fetch, _f = (lambda u, o=None: {"status": "blocked", "why": "login"}), SC.fetch
rd, se = SC.check([dict(p)], now=now)
sc = rd[0]["source_check"] if rd else {}
t("login page read by Muse -> teammate_verified, judged at once", len(rd) == 1 and not se and sc.get("status") == "teammate_verified")
t("door kept: email + exact address + contactable + by whom", sc.get("contact_method") == "email"
  and sc.get("contact_detail") == "editor.jobs@example.org" and sc.get("contact_ok") is True and sc.get("contact_by") == "muse")
wa = PL.to_post("muse", dict(MUSE, source_url=URL + "wa", permitted_contact="WhatsApp link published in the post: https://wa.me/message/TEST1"))
rd2, _ = SC.check([wa], now=now)
t("a WhatsApp link is its own method (not an apply link)", rd2 and rd2[0]["source_check"]["contact_method"] == "whatsapp")
SC.fetch = _f

# ---- 3. his ledger: rejected-for-scope but workable in between (the StoryFlex record), WhatsApp one, one judged long ago
base = {"via": "radar", "radar_by": ["muse"], "where": "web", "who": "Test Studio", "text": p["text"], "posted": p["posted"],
        "found": now - 300, "klass": "rejected", "klass_why": "nothing he sells fits", "service": "", "fresh": "warm_ext",
        "replies": 1, "open_board": True, "open_checked_at": now - 600, "channel": "email", "contact": p["contact"],
        "intermediary": {"viable": True, "mode": "managed", "provider_needed": "a short-form video editor"}}
led = {URL: dict(base, radar_url=URL, source_check=sc, radar_fp=p["radar_fp"]),
       URL + "wa": dict(base, radar_url=URL + "wa", source_check=rd2[0]["source_check"], channel="", contact=None)}
KD._mut(lambda d: d["leads"].update(json.loads(json.dumps(led))), STORE)
researched = []
_res = CF.research
CF.research = lambda r, *a, **k: researched.append(r.get("url")) or {"state": "unreachable", "why": "x"}
CF.round_(now=now, store=STORE)
CF.research = _res
L = KD._j(STORE)["leads"]
t("email door Muse verified -> contactable (not 'unreachable')", L[URL]["reach"]["state"] == "contactable"
  and L[URL]["reach"]["detail"] == "editor.jobs@example.org" and L[URL]["reach"]["by"] == "muse")
t("WhatsApp-only door -> HELD with its reason (no WhatsApp line)", L[URL + "wa"]["reach"]["state"] == "held"
  and "WhatsApp" in L[URL + "wa"]["reach"]["why"])
t("no page research wasted on the login wall", researched == [])
g = {"release": True, "partner_release": True, "off_board_with_email": False}
t("released to his agenda by email (intermediary)", CF.releasable(L[URL], now, g) == ("email", "editor.jobs@example.org", ""))
t("held lead is not released", CF.releasable(L[URL + "wa"], now, g) is None)
o30 = dict(L[URL], posted=now - 30 * 3600)
t("30 h old, seen open lately, 1 comment -> still released (extended)", CF.releasable(o30, now, g) is not None)
# 12-23 night (owner pt 4: freshness is a priority, not an expiry): seen open 9 h ago is still workable; a stale check is not
t("seen open 9 h ago -> still workable (owner pt 4)", CF.releasable(dict(o30, open_checked_at=now - 9 * 3600), now, g) is not None)
t("extended warm needs a recent open check at release too", CF.releasable(dict(o30, open_checked_at=now - 60 * 3600), now, g) is None)
t("extended warm with unknown comments and no recent open check not released", CF.releasable(dict(o30, replies=None, open_checked_at=now - 60 * 3600), now, g) is None)
t("platform gate stays hard: partner release off -> nothing", CF.releasable(L[URL], now, dict(g, partner_release=False)) is None)

# ---- 4. the four sides + what his feedback says
t("side: intermediary (not 'rejected')", KD.opportunity(L[URL]) == "intermediary")
t("side: direct", KD.opportunity({"klass": "confirmed_warm", "service": "website"}) == "direct")
t("side: customer seeking a supplier", KD.opportunity({"klass": "rejected", "klass_why": "nothing he sells fits"}) == "customer_seeking_supplier")
t("side: supplier seeking customers", KD.opportunity({"klass": "provider"}) == "supplier_seeking_customers")
fb = {f["lead_id"]: f for f in KC.feedback(L)}
_L2 = {k: dict(v, released=now - 600, replied=now - 300, shortlist="Suppliers on record: YASH EDITS [x]") for k, v in L.items()}
_f2 = KC.feedback(_L2)[0]
t("feedback tells the teammate when he wrote and which suppliers he holds (StoryFlex)",
  _f2.get("wrote_to_buyer_at") and _f2.get("handed_to_agenda_at") and "YASH" in (_f2.get("suppliers_in_hand") or ""))
t("feedback: intermediary class, contactable by Muse's door, evidence named", fb[URL]["kino_class"] == "intermediary"
  and fb[URL]["side"] == "intermediary" and fb[URL]["contact"]["state"] == "contactable"
  and fb[URL]["evidence_used"]["read_by"] == "muse" and fb[URL]["evidence_used"]["contact_by"] == "muse")
t("feedback: held lead says why", fb[URL + "wa"]["contact"]["state"] == "held" and fb[URL + "wa"]["category"] == "contact")
hl = KC._needs_help(L, now)
t("he is told the held one plainly", any(h["need"].startswith("held:") and "WhatsApp" in h["need"] for h in hl))
sb = KC.scoreboard(L, {})
t("scoreboard counts sides", sb["muse"]["intermediary"] == 2)

# ---- 5. re-verification of the SAME url: judged again in place, wakes him
URL = p["url"]                                  # the ledger key is the normalised URL
old = {URL: dict(base, found=now - 4 * 3600, radar_fp="old", source_check={"status": "teammate_verified"})}
p2 = PL.to_post("muse", dict(MUSE, verified_at=iso(now - 120), comment_count=2))
t("new evidence verified after his judgement -> due again", PL._due(p2, old, now) is True)
t("same evidence -> not due", PL._due(dict(p2, radar_fp="old"), old, now) is False)
t("already on his agenda -> not re-judged", PL._due(p2, {URL: dict(old[URL], released=now - 60)}, now) is False)
t("evidence verified BEFORE his judgement -> not due", PL._due(PL.to_post("muse", dict(MUSE, verified_at=iso(now - 5 * 3600),
  contact_verified_at=iso(now - 5 * 3600), comment_count=3)), old, now) is False)
_pre = PL.to_post("muse", dict(MUSE, verified_at=iso(now - 5 * 3600), contact_verified_at=iso(now - 5 * 3600), comment_count=3))
_leg = {URL: {k: v for k, v in old[URL].items() if k != "radar_fp"}}
t("judged before fingerprints existed (StoryFlex 05:49): recent evidence read once", PL._due(_pre, _leg, now) is True)
t("... but not old evidence (> 6 h)", PL._due(PL.to_post("muse", dict(MUSE, verified_at=iso(now - 7 * 3600),
  contact_verified_at=iso(now - 7 * 3600), comment_count=3)), _leg, now) is False)
R = os.path.join(T, "repo")
os.makedirs(os.path.join(R, "radar"))
json.dump([MUSE], open(os.path.join(R, "radar", "leads-muse.json"), "w"))
s1 = KC.radar_sig(R)
json.dump([dict(MUSE, comment_count=2, verified_at=iso(now))], open(os.path.join(R, "radar", "leads-muse.json"), "w"))
t("wake signature changes when only the evidence changes (same URL)", KC.radar_sig(R) != s1)


# re-judged in place: the hunt keeps one record, its history and intermediary reading
def brain(system, user, model=None):
    if "genuine_buyer" in system:
        return [{"i": 1, "genuine_buyer": True, "still_open": True, "contact_ok": True, "why": "x"}]
    if "level" in system and "seller" in system:
        return [{"i": 1, "level": "pay", "seller": False}]
    return [{"i": 1, "asks": True, "intent": "hire", "can_pay": "likely", "buyer": "business", "service": "", "why": "x",
             "unresolved": True}]


KD._mut(lambda d: d["leads"].update({URL: dict(old[URL])}), STORE)
pp = dict(p2)
pp["source_check"] = sc
pp["_ctx"] = {"closed": False}
try:
    KD.hunt(now=now, readers=[(lambda: [pp], {"platform": "radar", "lang": "", "q": "radar"})], brain=brain, store=STORE,
            tag="radar", context=lambda x: {"closed": False})
except Exception as e:
    print("hunt:", e)
L2 = KD._j(STORE)["leads"]
t("re-judged in place: one record, first seen kept, rejudged counted, intermediary kept",
  sum(1 for u in L2 if u == URL) == 1 and abs(float(L2[URL].get("first_found") or 0) - (now - 4 * 3600)) < 2
  and L2[URL].get("rejudged") == 1 and (L2[URL].get("intermediary") or {}).get("viable") is True
  and L2[URL].get("radar_fp") == p2["radar_fp"])

# ---- 6. every channel holds a test account back (owner point 4) - one rule, all prefixes (lab_ was missed by 4 copies)
import kino_domains as KDo, kino_fb as KF, kino_gateway as KG, kino_mail as KM, kino_network as KN, kino_relations as KR, kino_whop as KW  # noqa: E402
for u in ("kctestx1", "lab_x1", "evolve_probe_x1"):
    t("%s: whop sandbox, simulated domains, lab helpers, no self-mail" % u, KW.is_test_account(u) and KDo._test(u) and KG.is_test(u)
      and KM.member_can(u) == ("", "test account"))
    t("%s: never in the network, shared projects or Facebook customers" % u,
      str(KN.propose_join(u, "cakes to order", "more orders", "yes").get("err", "")).startswith("test account")
      and str(KN.propose_intro(u, "o1").get("err", "")).startswith("test account")
      and str(KR.propose_start(u, "X").get("err", "")).startswith("test account") and KR.invite_open("c", u).get("err") == "test account"
      and str(KF.tap("k", u, True).get("err", "")).startswith("test account"))
t("a real member is not a test", not KW.is_test_account("u123456") and not KG.is_test("u123456"))
import kino_delegate as DL  # noqa: E402
_sub = DL.submit
seen = []
DL.submit = lambda repo, sp, caps, now, path: seen.append(sp) or {"to": None, "why": "stub"}
DL.submit_mission(T, {"task_type": "web_research_synthesis", "brief": "3 painters in a city, compare"}, {}, "m1", "kctestx1")
DL.submit_mission(T, {"task_type": "web_research_synthesis", "brief": "same"}, {}, "m2", "u123456")
DL.submit_chat(T, {"task_type": "web_research_synthesis", "brief": "x"}, {}, "c1", "kctestx1")
DL.submit = _sub
t("a test job to Muse/Dot says REHEARSAL: contact, book, buy, pay nothing outside", "REHEARSAL" in seen[0]["inputs"].get("rehearsal", "")
  and "REHEARSAL" in seen[2]["inputs"].get("rehearsal", "") and "rehearsal" not in seen[1]["inputs"])

print("%d/%d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
