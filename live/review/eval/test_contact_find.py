"""test_contact_find.py - kino_contact_find offline (2026-12-19): synthetic ledger + synthetic pages via a fake opener, a fake
search and a scripted model (no network, no model, no live store). Checks the three buckets, hot first, research size by
stakes, every door proven printed on a fetched page (never a guessed email), DMs refused, robots.txt obeyed, nothing sent."""
import json
import os
import sys
import tempfile
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots"))
__import__("kino_source_registry").__dict__.update(STORE=__import__("os").path.join(__import__("tempfile").mkdtemp(), "sr.json"), LOG=__import__("os").path.join(__import__("tempfile").gettempdir(), "kino_sr_test.log"))   # 12-26: never the live source register
import kino_contact_find as CF    # noqa: E402
# 12-26 b: the real Bluesky record is research only (its own rules call automated replies spam; checked in
# sched_tests/test_source_registry_1226.py). This pipeline test exercises an approved reply lane, so its Bluesky is SYNTHETIC:
_SRm = __import__("kino_source_registry")
_SRm.SEED["bluesky"] = dict(_SRm.SEED["bluesky"], status="live", permissions=_SRm._p(**{k: "yes" for k in _SRm.PERMS}),
                            reason="SYNTHETIC test lane - not the platform's terms")
import kino_demand as KD          # noqa: E402
import kino_source_check as SC    # noqa: E402

T = tempfile.mkdtemp(prefix="reachtest_")
CF.LOG, KD.LOG, SC.LOG = (os.path.join(T, x) for x in ("cf.log", "kd.log", "sc.log"))
SC.HOST_GAP_S = 0
STORE = os.path.join(T, "kino_demand.json")
NOW = 1_900_000_000.0
ok = fail = 0
sent = []
KD._to_income = lambda *a: sent.append(a)


def check(name, cond):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name)
    ok, fail = ok + bool(cond), fail + (not cond)


def L(url, **kw):
    r = {"url": url, "where": "web", "who": "x", "text": "need a website, paying", "found": NOW - 600, "posted": NOW - 1200, "via": "radar",
         "klass": "confirmed_warm", "catalogue_eur": 59}
    r.update(kw)
    return r


LEADS = {
    "at://did:plc:a/app.bsky.feed.post/1": L("at://did:plc:a/app.bsky.feed.post/1", where="bluesky", channel="bsky_reply",
                                             ctx={"contact_ok": True}, via="stream"),
    "https://jobs.example/p/1": L("https://jobs.example/p/1", source_check={"status": "ok", "contact_ok": True,
                                  "contact_method": "email", "contact_detail": "jobs@bakery.example"}),
    "https://jobs.example/p/2": L("https://jobs.example/p/2", klass="confirmed_hot", budget_stated=500, who="Rosa Bakery"),
    "https://jobs.example/p/3": L("https://jobs.example/p/3", who="Guess Co"),
    "https://jobs.example/p/4": L("https://jobs.example/p/4", who="DM Co"),
    "https://jobs.example/p/5": L("https://jobs.example/p/5", who="Hidden Co"),
    "https://jobs.example/p/6": L("https://jobs.example/p/6", klass="uncertain"),
    # 12-26: posted 5 days ago too - the 12-23 owner rule (freshness is a priority, not an expiry) keeps a lead whose
    # POST is recent alive however long ago it was found, so the old fixture (found old, posted 20 min ago) was alive
    "https://jobs.example/p/7": L("https://jobs.example/p/7", found=NOW - 5 * 86400, posted=NOW - 5 * 86400),
}
KD._mut(lambda d: d["leads"].update(json.loads(json.dumps(LEADS))), STORE)

PAGES = {
    "https://jobs.example/robots.txt": (404, ""), "https://rosa.example/robots.txt": (404, ""), "https://guess.example/robots.txt": (404, ""),
    "https://hidden.example/robots.txt": (200, "User-agent: *\nDisallow: /\n"),
    "https://jobs.example/p/2": (200, '<p>Rosa Bakery needs a new site</p><a href="https://rosa.example/">our site</a>'),
    "https://rosa.example/": (200, '<p>Rosa Bakery, Lyon</p><a href="/contact">Contact</a>'),
    "https://rosa.example/contact": (200, '<p>Business enquiries: <a href="mailto:hello@rosa.example">hello@rosa.example</a></p>'),
    "https://jobs.example/p/3": (200, '<p>Guess Co needs a site</p><a href="https://guess.example/">site</a>'),
    "https://guess.example/": (200, "<p>Guess Co. No contact details here.</p>"),
    "https://jobs.example/p/4": (200, "<p>DM Co needs a site, message me</p>"),
    "https://jobs.example/p/5": (200, '<p>Hidden Co</p><a href="https://hidden.example/contact">x</a>'),
}
fetched, searched, asked = [], [], {}


def opener(url, **kw):
    fetched.append(url)
    st, body = PAGES.get(url, (404, ""))
    if st != 200:
        raise urllib.error.HTTPError(url, st, "x", {}, None)
    return body, "text/plain" if url.endswith(".txt") else "text/html", url


def search(q, n=8):
    searched.append(q)
    return [{"title": "Rosa Bakery Lyon", "url": "https://rosa.example/", "snippet": "bakery"}]


def ask(system, user):
    req = user.split("REQUEST")[1][:200]
    step = int(user.split("STEP ")[1].split(" ")[0])
    key = next(k for k in ("Rosa", "Guess", "DM Co", "Hidden") if k in user.split("WHAT WAS KNOWN")[0] or k in req) \
        if any(k in user for k in ("Rosa", "Guess", "DM Co", "Hidden")) else "?"
    asked[key] = asked.get(key, 0) + 1
    if key == "Rosa":
        if step == 1:
            return {"next": {"fetch": ["https://rosa.example/"], "search": ["Rosa Bakery Lyon"]}}
        if step == 2:
            return {"next": {"fetch": ["https://rosa.example/contact"]}}
        return {"done": {"found": True, "channel": "email", "detail": "hello@rosa.example", "printed_on": "https://rosa.example/contact",
                         "business": "Rosa Bakery", "same_buyer": True, "same_buyer_evidence": "linked from the request", "appropriate": True}}
    if key == "Guess":
        if step == 1:
            return {"next": {"fetch": ["https://guess.example/"]}}
        return {"done": {"found": True, "channel": "email", "detail": "contact@guess.example", "printed_on": "https://guess.example/",
                         "business": "Guess Co", "same_buyer": True, "appropriate": True}}
    if key == "DM Co":
        return {"done": {"found": True, "channel": "dm", "detail": "@dmco", "printed_on": "https://jobs.example/p/4",
                         "same_buyer": True, "appropriate": True}}
    if key == "Hidden":
        if step == 1:
            return {"next": {"fetch": ["https://hidden.example/contact"]}}
        return {"done": {"found": False, "why": "nothing readable"}}
    return {"done": {"found": False}}


R = CF.round_(now=NOW, store=STORE, ask=ask, opener=opener, search=search, per_round=10)
D = KD._j(STORE)["leads"]
rc = lambda u: D[u].get("reach") or {}   # noqa: E731
check("Bluesky lead with a welcome public reply -> immediately contactable, no research",
      rc("at://did:plc:a/app.bsky.feed.post/1").get("state") == "contactable" and rc("at://did:plc:a/app.bsky.feed.post/1").get("steps") is None)
check("email printed on the checked source page -> immediately contactable",
      rc("https://jobs.example/p/1").get("state") == "contactable" and rc("https://jobs.example/p/1").get("detail") == "jobs@bakery.example")
r2 = rc("https://jobs.example/p/2")
check("hot lead: researched official site -> contact discovered and verified (printed on the contact page)",
      r2.get("state") == "discovered" and r2.get("detail") == "hello@rosa.example" and r2.get("printed_on") == "https://rosa.example/contact")
check("research size follows the stakes (hot 500 EUR: 5 steps; warm 59 EUR: 2)",
      CF.steps_for(D["https://jobs.example/p/2"]) == 5 and CF.steps_for(D["https://jobs.example/p/3"]) == 2)
check("guessed email (not printed anywhere) -> refused, unreachable",
      rc("https://jobs.example/p/3").get("state") == "unreachable" and "never guessed" in rc("https://jobs.example/p/3").get("why", ""))
check("a private/direct message is never a door", rc("https://jobs.example/p/4").get("state") == "unreachable")
check("robots.txt forbids -> that page never fetched, unreachable",
      "https://hidden.example/contact" not in fetched and rc("https://jobs.example/p/5").get("state") == "unreachable")
check("not confirmed / too old -> not researched", not rc("https://jobs.example/p/6") and not rc("https://jobs.example/p/7"))
check("hot lead researched first", CF.due(json.loads(json.dumps(LEADS)), NOW)[0][0] in ("https://jobs.example/p/2",))
check("three buckets counted", CF.summary(D, NOW) == {"contactable": 2, "discovered": 1, "unreachable": 4, "waiting": 0, "held": 0})
check("nothing sent to anyone", not sent)
n0 = dict(asked)
CF.round_(now=NOW + 60, store=STORE, ask=ask, opener=opener, search=search, per_round=10)
check("no re-research within a day", asked == n0)
CF.round_(now=NOW + 25 * 3600, store=STORE, ask=ask, opener=opener, search=search, per_round=10)
CF.round_(now=NOW + 50 * 3600, store=STORE, ask=ask, opener=opener, search=search, per_round=10)
D = KD._j(STORE)["leads"]
check("unreachable retried at most twice", int(D["https://jobs.example/p/3"]["reach"]["tries"]) == 2)
check("per-round cap respected", CF.round_(now=NOW, store=os.path.join(T, "empty.json"), ask=ask, opener=opener)["researched"] == 0)
check("a radar's email (not seen on the page by him) is never 'contactable'", CF.immediate(L("u", radar_by=["muse"], channel="email",
      contact="a@b.example", source_check={"status": "ok", "contact_ok": True, "contact_method": "apply_link",
                                           "contact_detail": "Login to your account and send a proposal"})) is None)
check("his own find with the email in the post stays contactable", CF.immediate(L("u", channel="email", contact="a@b.example"))
      == ("email", "a@b.example"))
check("the board's own apply page (needs an account there) is not 'contactable'", CF.immediate(L("https://jobs.example/p/9",
      radar_url="https://www.jobs.example/p/9", source_check={"status": "ok", "contact_ok": True, "contact_method": "apply_link",
                                                              "contact_detail": "https://jobs.example/p/9"})) is None)
D0 = {"https://jobs.example/p/10": L("https://jobs.example/p/10", klass="confirmed_hot")}
S2 = os.path.join(T, "s2.json")
KD._mut(lambda d: d["leads"].update(D0), S2)
CF.round_(now=NOW, store=S2, ask=lambda s, u: None, opener=opener, search=search)
check("a refused reading leaves no verdict: retried next round", not KD._j(S2)["leads"]["https://jobs.example/p/10"].get("reach")
      and CF.due(KD._j(S2)["leads"], NOW + 60))
# ---- release (12-19 owner yes): hot + verified door -> ONE offer on his agenda, 5/day, never a job board's client off it
def H(u, **kw):
    return L(u, klass="confirmed_hot", **kw)
DISC = lambda ok: {"state": "discovered", "channel": "email", "detail": "hi@shop.example", "off_board_ok": ok}   # noqa: E731
REL = {"https://r.example/ok": H("https://r.example/ok", reach=DISC(True)),
       "https://r.example/board": H("https://r.example/board", reach=DISC(False)),
       "https://r.example/unknown": H("https://r.example/unknown", reach=DISC(None)),
       "https://r.example/warm": L("https://r.example/warm", reach=DISC(True)),
       "https://r.example/form": H("https://r.example/form", reach={"state": "discovered", "channel": "form",
                                                                    "detail": "https://shop.example/contact", "off_board_ok": True}),
       "https://r.example/page": H("https://r.example/page", reach={"state": "contactable", "channel": "email", "detail": "jobs@x.example"},
                                   source_check={"status": "ok", "contact_ok": True, "contact_method": "email", "contact_detail": "jobs@x.example"}),
       "https://r.example/stale": H("https://r.example/stale", radar_by=["muse"], channel="email", contact="m@x.example",
                                    reach={"state": "contactable", "channel": "email", "detail": "m@x.example"}),
       "at://did:plc:h/app.bsky.feed.post/9": H("at://did:plc:h/app.bsky.feed.post/9", where="bluesky", who="h.bsky.social", ctx={"contact_ok": True},
                                                reach={"state": "contactable", "channel": "public_reply"}),
       "https://r.example/old": H("https://r.example/old", found=NOW - 4 * 86400, reach=DISC(True))}
for i in range(5):
    REL["https://r.example/more%d" % i] = H("https://r.example/more%d" % i, reach=DISC(True), found=NOW - 900 - i)
CF.GATES = os.path.join(T, "gates.json")
json.dump({"release": True, "partner_release": True, "off_board_with_email": False}, open(CF.GATES, "w"))
S3 = os.path.join(T, "s3.json")
KD._mut(lambda d: d["leads"].update(json.loads(json.dumps(REL))), S3)
offers = []
inc = lambda p, v, now: (offers.append((p, v)) or ("demand:" + p["url"][-20:], "lead_act", 3.0))   # noqa: E731
r1 = CF.release(now=NOW, store=S3, to_income=inc)
got = {p["url"]: p for p, v in offers}
check("release: at most 5 new contacts a day", r1["released"] == 5 and len(offers) == 5)
check("release: a job board's client is never reached off the board (off_board_ok False / unknown)",
      not any(u in got for u in ("https://r.example/board", "https://r.example/unknown")))
check("release: a form and a stale lead never released (warm may go since 12-22, owner)", not any(u in got for u in (
      "https://r.example/form", "https://r.example/old")))
check("release: an old 'contactable' mark on a radar's own email is re-checked and refused",
      "https://r.example/stale" not in [p["url"] for p, v in offers])
E = KD._j(S3)["leads"]
check("release: the ledger records it (qualified, released, opp)", all(E[u].get("qualified") and E[u].get("released") == NOW
      and E[u].get("opp") for u in got))
r2 = CF.release(now=NOW + 3600, store=S3, to_income=inc)
check("release: nothing more the same day", r2["released"] == 0 and len(offers) == 5)
_age, CF.RELEASE_AGE_S = CF.RELEASE_AGE_S, 3 * 86400    # 12-22: the day cap rollover, apart from the age rule (test_gates_1222)
CF.release(now=NOW + 25 * 3600 - 86400 + 86400, store=S3, to_income=inc)
CF.RELEASE_AGE_S = _age
allu = [p["url"] for p, v in offers]
check("release: next day the rest go, each lead offered once only", len(allu) == len(set(allu)) == 9   # 12-22: + the warm one (owner)
      and "https://r.example/stale" not in allu)
got = {p["url"]: p for p, v in offers}
check("release: a public reply where he has an account -> bsky_reply; an email printed on the page -> email",
      got["at://did:plc:h/app.bsky.feed.post/9"]["channel"] == "bsky_reply"
      and got["https://r.example/page"]["channel"] == "email" and got["https://r.example/page"]["contact"] == "jobs@x.example")
check("research records his reading of the board's rules", CF.verify({"found": True, "channel": "email", "detail": "hello@rosa.example",
      "printed_on": "https://rosa.example/contact", "same_buyer": True, "appropriate": True, "off_board_ok": False},
      [{"ok": True, "url": "https://rosa.example/contact", "raw": "hello@rosa.example", "links": []}], 3, []).get("off_board_ok") is False)
import kino_spend_guard as SG     # noqa: E402
check("radar check + contact research are booked to the hunt's own budget",
      all(SG.lane_of(s) == "demand" for s in ("kino_contact_find:_ask", "kino_source_check:read_pages", "kino_partner_leads:round_")))
import kino_agenda as KA         # noqa: E402
check("a cold email offer carries the 'reply stop' line", "reply stop" in KA._apply_next({"channel": "email", "contact": "a@b.example",
                                                                                          "url": "https://x.example"}))
# ---- the owner's switches (file, read every round)
S4 = os.path.join(T, "s4.json")
G4 = {"https://r.example/b2": H("https://r.example/b2", radar_url="https://www.board.example/p/2",
                                reach=dict(DISC(None), printed_on="https://shop.example/contact")),   # 12-22: board rules unread;
                                # where they were read as forbidding it (False) the owner's switch no longer overrides them
      "https://own.example/q": H("https://own.example/q", via="search", where="bluesky", reach=DISC(True))}
# 12-26: his own lead comes from a registered, approved source (an unregistered one has no door at all - source register)
KD._mut(lambda d: d["leads"].update(json.loads(json.dumps(G4))), S4)
json.dump({"release": True, "partner_release": False, "off_board_with_email": False}, open(CF.GATES, "w"))
o4 = []
inc4 = lambda p, v, now: (o4.append((p, v)) or ("demand:x" + p["url"][-6:], "lead_act", 1.0))   # noqa: E731
CF.release(now=NOW, store=S4, to_income=inc4)
check("gates: partner leads not offered while partner_release is off (his own lead still is)",
      [p["url"] for p, v in o4] == ["https://own.example/q"])
json.dump({"release": True, "partner_release": True, "off_board_with_email": True}, open(CF.GATES, "w"))
CF.release(now=NOW + 60, store=S4, to_income=inc4)
b2 = [v for p, v in o4 if p["url"] == "https://www.board.example/p/2"]
check("gates: owner's off-board rule on -> the board lead is offered at the email from their own site, and he is told",
      len(b2) == 1 and "board.example" in b2[0]["why"] and "login platform" in b2[0]["why"])
json.dump({"release": False, "partner_release": True, "off_board_with_email": True}, open(CF.GATES, "w"))
check("gates: release off -> nothing offered", CF.releasable(H("z", reach=DISC(True)), NOW) is None)
print("%d passed, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
