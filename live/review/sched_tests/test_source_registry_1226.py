# 12-26 source acquisition intelligence: one evidence-backed source register, its guards at ingestion AND dispatch, the TED
# pilot reader, partner intake with consent, metrics, scout cells. Synthetic data only, temp stores, temp logs.
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_source_registry as SR  # noqa: E402
import kino_demand as KD           # noqa: E402
import kino_hunt_mix as HM         # noqa: E402
import kino_match as KM            # noqa: E402
import kino_contact_find as CF     # noqa: E402

TMP = tempfile.mkdtemp(prefix="source_registry_")
for _m in (SR, KD, HM, KM, CF):
    if hasattr(_m, "LOG"):
        _m.LOG = os.path.join(TMP, _m.__name__ + ".log")
SR.STORE = os.path.join(TMP, "sr.json")
KM.STORE = os.path.join(TMP, "match.json")

N, fails = [0], []


def ok(c, m):
    N[0] += 1
    print(("ok   " if c else "FAIL ") + m)
    c or fails.append(m)


NOW = 1798300000.0
# 12-26 b: Bluesky / Mastodon / HN are research only since their own rules were re-read; the "approved lane" checks use a
# synthetic source whose (synthetic) evidence grants every operation
SR.SEED["t-approved"] = {"domains": ["approved.test"], "markets": ["*"], "languages": ["*"], "categories": ["*"],
                         "access": "public", "wired": True, "status": "live", "reason": "synthetic approved lane",
                         "evidence": [SR._ev("t-ev", "https://approved.test/terms", "2026-12-26", "synthetic: all granted")],
                         "permissions": SR._p(**{k: "yes" for k in SR.PERMS}), "costs": "", "recheck": "2027-01-25"}
R = SR.load()

# --- the register itself
ok(set(SR.STATUSES) >= {"discovered", "evidence_review", "pilot", "research_only", "permission_needed", "blocked", "live",
                        "degraded", "suspended"}, "all nine statuses exist")
ok(all(set(r["permissions"]) == set(SR.PERMS) for r in R.values()), "every record carries every per-operation permission")
ok(all(v in ("yes", "no", "unknown") for r in R.values() for v in r["permissions"].values()), "permissions are yes/no/unknown")
ok(all(r.get("evidence") for k, r in R.items() if r.get("status") in ("live", "pilot", "research_only")),
   "every usable source has dated evidence")
ok(not any(k in json.dumps(R).lower() for k in ("password", "token\":", "secret\":", "@gmail")), "no secrets or personal data")
ok(R["n8n"]["status"] == "research_only" and R["ted"]["status"] == "pilot" and R["freelancer"]["status"] == "permission_needed"
   and R["freelancer"].get("wired") is False, "n8n research only, TED pilot, Freelancer permission needed and unwired")
ok(R["leboncoin"]["status"] == "blocked" and R["allovoisins"]["status"] == "blocked", "owner blocks hold")
ok(HM.SOURCES["leboncoin"]["blocked"] and "n8n" in HM.SOURCES, "kino_hunt_mix.SOURCES is now the register's view")

# --- unknown permission blocks dispatch
u = {"url": "https://example-board.test/job/1", "where": "web", "src": "lead"}
ok(SR.resolve(u, R) == "unregistered" and SR.contact_block(u, "email", R), "an unregistered source: every door shut")
ok(SR.contact_block({"url": "https://community.n8n.io/t/x/1", "where": "n8n"}, "email", R),
   "n8n (contact permission unknown, replies closed) never a door")
ok(not SR.contact_block({"url": "https://approved.test/p/1", "where": "web"}, "public_reply", R),
   "an approved lane (synthetic, every permission written) stays open")
ok(SR.contact_block({"url": "at://did:plc:x/app.bsky.feed.post/1", "where": "bluesky"}, "bsky_reply", R)
   and SR.may_read("bluesky", R)[0], "12-26 b: Bluesky is read, never a door (its rules call automated replies spam)")
leads = {u["url"]: {"url": u["url"], "where": "web", "posted": NOW - 600, "found": NOW - 600, "klass": "confirmed_hot"}}
e = KM._eligible({"url": u["url"], "src": "lead", "where": "web", "side": "demand"}, leads, NOW)
ok(e[0] is False and "source register" in e[1], "dispatch: kino_match refuses a match from an unknown-permission source")
ok("source register" in KM.send_block(url="https://community.n8n.io/t/x/1", now=NOW, path=KM.STORE, leads={}),
   "dispatch: send_block stops a message to a research-only source at sending")

# --- revoked stops ingestion and dispatch
SR.revoke("bluesky", "synthetic: terms changed", NOW)
R2 = SR.load()
bp = {"url": "at://did:plc:x/app.bsky.feed.post/2", "where": "bluesky", "src": "demand_bsky", "text": "need a site"}
ok(R2["bluesky"]["status"] == "suspended" and SR.ingest_gate(dict(bp), R2), "revoked: ingestion stops")
ok(not SR.may_read("bluesky", R2)[0], "revoked: the reader is not run")
ok("source register" in KM.send_block(url=bp["url"], now=NOW, path=KM.STORE, leads={}), "revoked: dispatch stops")
os.remove(SR.STORE)
ok(SR.load()["bluesky"]["status"] == "research_only", "(clean store again)")

# --- blocked can't re-enter
R = SR.load()
ok(SR.resolve({"url": "https://www.leboncoin.fr/x", "radar_by": ["muse"]}, R) == "leboncoin"
   and SR.ingest_gate({"url": "https://www.leboncoin.fr/x", "radar_by": ["muse"], "where": "web"}, R),
   "a blocked source can't re-enter via the radar")
ok(SR.ingest_gate({"url": "https://x.test/a", "radar_url": "https://www.allovoisins.com/p/1", "radar_by": ["dot"]}, R),
   "nor via a radar entry whose original link is blocked")
ok(SR.discover("leboncoin_jobs", {"domains": ["leboncoin.fr"]}, NOW) is False and SR.discover("leboncoin", {}, NOW) is False,
   "nor via a scout's discovery")
json.dump({"records": {"leboncoin": {"status": "live", "reason": "edited"}}}, open(SR.STORE, "w"))
ok(SR.load()["leboncoin"]["status"] == "blocked", "nor via an edit of the store")
ok(SR.consent("allovoisins", "x", "msg-1", ["discover_read"], {"domains": ["allovoisins.com"]}, NOW) is False,
   "nor via a partner consent")
os.remove(SR.STORE)
R = SR.load()

# --- read-only can't become contact (ingestion + contact_find)
x = {"url": "https://community.n8n.io/t/x/2", "where": "n8n", "src": "demand_n8n", "channel": "email", "contact": "a@b.test"}
ok(SR.ingest_gate(x, R) == "" and x["research_only"] and x["contact"] is None and x["contact_route"] == "research_only",
   "ingestion: a read-only post is kept for research, its door emptied")
ok(CF.due({x["url"]: dict(x, found=NOW, klass="confirmed_hot")}, NOW) == [], "contact_find never researches its door")
_orig = CF._releasable
CF._releasable = lambda r, now, g=None: ("email", "a@b.test", "")
ok(CF.releasable({"url": x["url"], "where": "n8n"}, NOW) is None, "contact_find never releases it")
ok(CF.releasable({"url": "https://approved.test/p/3", "where": "web"}, NOW) is not None,
   "(an approved lane is still released)")
CF._releasable = _orig

# --- a source failure degrades and pivots, the others go on
for i in range(3):
    SR.note_read("t-approved", False, "read_error", 1.0, NOW + i)
ok(SR.load()["t-approved"]["status"] == "degraded", "3 failed reads in a row -> degraded (recheck)")
SR.note_read("t-approved", True, "", 1.0, NOW + 9)
ok(SR.load()["t-approved"]["status"] == "live", "the first good read restores it")


def boom():
    raise IOError("synthetic outage")


out = HM.run_parallel([(boom, {"platform": "ted"}), (lambda: [{"url": "u1"}], {"platform": "bluesky"})], wait_s=5)
ok(out[0][1] is None and out[0][2] and out[1][1] == [{"url": "u1"}], "a failing source never blocks the other lanes")
ok(callable(HM.pivot), "the planner's in-round pivot is the one reused")

# --- partner intake with synthetic consent
ok(SR.consent("overflow_clean_test", "synthetic agency", "", ["discover_read"], {}, NOW) is False
   and not SR.may_read("overflow_clean_test")[0], "no written consent -> permission needed, nothing read")
ok(SR.partner_posts("overflow_clean_test", [{"url": "https://p.test/1", "text": "need cleaning"}]) == [],
   "... and no partner post enters")
ok(SR.consent("overflow_clean_test", "synthetic agency", "bridge:test-consent-1", ["discover_read", "retain_commercial"],
              {"domains": ["p.test"], "markets": ["FR"]}, NOW), "a written yes -> pilot")
pp = SR.partner_posts("overflow_clean_test", [{"url": "https://p.test/1", "text": "need cleaning", "channel": "email",
                                               "contact": "c@p.test"}])
R = SR.load()
ok(len(pp) == 1 and SR.resolve(pp[0], R) == "overflow_clean_test", "its requests enter as standard posts of that source")
ok(SR.ingest_gate(dict(pp[0]), R) == "" and SR.contact_block(pp[0], "email", R),
   "read and judged, but contact was not granted -> no door (consent covers only what it says)")
SR.revoke("overflow_clean_test", "partner withdrew", NOW)
ok(SR.partner_posts("overflow_clean_test", [{"url": "https://p.test/2", "text": "x"}]) == [], "withdrawn -> intake stops")

# --- TED reader on a fixture (no network)
FIX = {"totalNoticeCount": 3, "notices": [
    {"publication-number": "900001-2026", "notice-title": {"eng": "Website redesign for a museum", "fra": "Refonte"},
     "buyer-name": {"eng": ["Synthetic City Museum"]}, "buyer-country": ["FRA"], "publication-date": "2026-12-24+01:00",
     "deadline-receipt-tender-date-lot": ["2027-01-20+01:00"], "classification-cpv": ["72413000"], "notice-type": "cn-standard"},
    {"publication-number": "900002-2026", "notice-title": {"deu": "Uebersetzung"}, "buyer-name": {"deu": ["Testamt"]},
     "buyer-country": ["DEU"], "publication-date": "2026-12-23+01:00", "deadline-receipt-tender-date-lot": None,
     "classification-cpv": ["79530000"], "notice-type": "cn-standard"},
    {"publication-number": "900003-2026", "notice-title": {"eng": "Closed one"}, "buyer-name": {"eng": ["Old"]},
     "buyer-country": ["POL"], "publication-date": "2026-12-01+01:00", "deadline-receipt-tender-date-lot": ["2026-12-10"],
     "classification-cpv": ["72212000"], "notice-type": "cn-standard"}]}
sent = []
tp = KD.read_ted(NOW, post=lambda url, body: (sent.append(body), FIX)[1])
ok(len(tp) == 2 and tp[0]["url"].endswith("/900001-2026") and tp[0]["where"] == "ted", "TED: open notices -> posts, closed skipped")
ok(sent[0]["limit"] <= KD.TED_LIMIT and "publication-date>=" in sent[0]["query"], "TED: one bounded, recent query")
ok(tp[0]["country"] == "FRA" and tp[0]["contact"] is None and tp[0]["channel"] == "" and "Synthetic City Museum" in tp[0]["text"],
   "TED: organisation + country kept, no contact")
g = dict(tp[0])
ok(SR.ingest_gate(g, SR.load()) == "" and g["source_id"] == "ted" and g["permission_evidence"] and g["research_only"],
   "TED: standard lead with source id + permission evidence id, research only")
ok(KD._ted_due({}, NOW) and not KD._ted_due({"ted": {"last": NOW - 60}}, NOW), "TED: at most one call per 6 h")

# --- metrics + scout cells
cst = {"web design|bluesky|US": {"attempts": 9, "fresh": 0, "qualified": 0},
       "plumbing|mastodon|DE": {"attempts": 4, "fresh": 1, "qualified": 0},
       "tutoring|bluesky|FR": {"attempts": 20, "fresh": 5, "qualified": 2}, "?|bluesky|?": {"attempts": 50}}
M = SR.metrics(cst, {}, {"profiles": {}, "matches": {}}, {}, NOW)
ok({"by_source", "discovery_pipeline", "registry"} <= set(M) and "ted" in M["by_source"], "metrics: per source + pipeline")
ok(all(M["by_source"][s]["paid"] == 0 for s in M["by_source"]), "metrics: no hit or approval is counted as paid")
cells = SR.scout_cells(cst, n=5)
ok(1 <= len(cells) <= 5 and cells[0]["category"] == "web design" and all(c["category"] != "?" for c in cells),
   "scout cells: bounded, weakest coverage first, never the '?' bucket")
got = []
r = SR.send_scouts(cells[:3], call=lambda m, route, body: got.append((m, route, body)) or {"ok": True})
ok(got and got[0][1] == "/messages" and got[0][2]["type"] == "research_request" and set(got[0][2]["to"]) == {"muse", "dot"}
   and "44d6a94f" in got[0][2]["body"], "scouts: one research_request to Muse and Dot, pointing at the spec")

# --- Dot review fb2656 of d89beae3
q = {"qualified": True, "where": "web", "url": "https://approved.test/p/9", "channel": "public_reply"}
ok(KD._door_ok(q) and not KD._door_ok(dict(q, qualified=False)), "pt1: contactable needs qualified + a permitted route")
ok(not KD._door_ok({"qualified": True, "where": "n8n", "url": "https://community.n8n.io/t/a/1", "channel": "email",
                    "contact": "a@b.test"}), "pt1: an address on a research-only source is not contactable")
ok(not KD._door_ok({"qualified": True, "where": "web", "url": "https://x.test/1", "channel": "email", "contact": "a@b.test"}),
   "pt1: an address on an unknown-permission source is not contactable")
ok(not KD._door_ok(dict(q, channel="email", contact="a@b.test", reach={"off_board_ok": False})),
   "pt1: off the platform where that was read as forbidden: not contactable")
# Dot 20111b pt 1: unknown is not yes - only an explicit True for this request opens an off-platform door
qe = dict(q, channel="email", contact="a@b.test")
ok(not KD._door_ok(dict(qe, reach={"off_board_ok": None})), "20111b: off_board_ok null -> not contactable")
ok(not KD._door_ok(qe) and not KD._door_ok(dict(qe, reach={})), "20111b: off_board_ok missing -> not contactable")
ok(not KD._door_ok(dict(qe, reach={"off_board_ok": "yes"})) and not KD._door_ok(dict(qe, reach={"off_board_ok": 1})),
   "20111b: an ambiguous reading ('yes', 1) -> not contactable")
_ob = SR.allowed("t-approved", "off_platform_contact")[0]
ok(KD._door_ok(dict(qe, reach={"off_board_ok": True})) == _ob,
   "20111b: explicit True opens it only where the register also permits off-platform contact (%s)" % _ob)
V = {}
HM.learn(V, {"category": "Drone Survey", "klass": "rejected_advice"}, "drone", NOW)
ok("drone survey" not in V, "pt2: a reject never creates a category")
HM.learn(V, {"category": "Drone Survey", "klass": "confirmed_hot", "qualified": True}, "drone pilot needed", NOW)
HM.learn(V, {"category": "Drone Survey", "klass": "rejected_seller"}, "drone", NOW)
v = V["drone survey"]
ok(v["requests"] == 1 and v["rejected"] == 1 and v["rejected_by"] == {"rejected_seller": 1} and v["queries"] == ["drone pilot needed"],
   "pt2: genuine and rejected counted apart, with their classes; only genuine words kept")
ok("1 genuine requests" in HM.vocab_lines(V) and "1 judged not genuine" in HM.vocab_lines(V), "pt2: the planner is told which is which")
_sb = KM.source_blocked
KM.source_blocked = lambda p: (_ for _ in ()).throw(RuntimeError("synthetic"))
ok(KD._blocked({"url": "https://x.test"}) is True, "pt3: a block check that fails is a block (fails closed)")
KM.source_blocked = _sb
W = [({"platform": "mastodon", "host": "a.social"}, None, "HTTP 422", 1), ({"platform": "mastodon", "host": "b.social"}, [], None, 1),
     ({"platform": "bluesky", "q": "x"}, None, "time_cap", 9), ({"platform": "bluesky", "q": "y"}, [], None, 1)]
bad, att = HM.failed_keys(W)
ok(bad == {"mastodon/a.social"} and att["bluesky"] == 2, "pt4: only the unit that failed every attempt is avoided")
res = [{"platform": "mastodon", "host": "a.social", "cat": "c"}, {"platform": "mastodon", "host": "b.social", "cat": "c"},
       {"platform": "bluesky", "cat": "c"}]
more, _ = HM.pivot(res, {"d|bluesky|?": {"fresh": 0}}, 5, bad)
ok(len(more) == 2 and all(HM.source_key(x) != "mastodon/a.social" for x in more),
   "pt4: other Mastodon servers and Bluesky stay in the pivot wave")

# --- live logs untouched
ok(all(_m.LOG.startswith(TMP) for _m in (SR, KD, HM, KM, CF) if hasattr(_m, "LOG")) and SR.STORE.startswith(TMP)
   and os.path.exists(SR.LOG), "every log and store written was a temp one")
# 12-26 Muse candidates: reported terms are kept as evidence, nothing opens
SR.discover("t-open-data", {"domains": ["opendata.example"], "reported": {"reading": "yes", "commercial_reuse": "yes",
            "contact": "no"}, "status": "live"})
r = SR.load()["t-open-data"]
ok(r["status"] == "discovered" and SR.may_read("t-open-data")[0] is False, "scout 'yes' + asked live -> discovered, unread")
ok(all(v == "unknown" for v in r["permissions"].values()), "reported terms never become permissions")
SR.discover("t-forum", {"reported": {"reading": "yes", "commercial_reuse": "no"}})
ok(SR.load()["t-forum"]["status"] == "permission_needed", "commercial reuse no -> permission_needed")
SR.discover("t-noai", {"reported": {"ai_agent_use": "no"}})
ok(SR.load()["t-noai"]["status"] == "blocked", "AI use no -> blocked")
ok(SR._store(None)["candidates"]["t-forum"]["reported"]["retain_commercial"] == "no", "reported ops kept under register names")
ok(SR.note_seed_evidence("freelancer", "blocked", "platform said no", "ref") and SR.load()["freelancer"]["status"] == "blocked",
   "new evidence can make a seed source stricter")
ok(not SR.note_seed_evidence("freelancer", "live", "x", "ref") and SR.load()["freelancer"]["status"] == "blocked",
   "evidence can never open a seed source")
ok(not SR.discover("t-lbc", {"domains": ["leboncoin.fr"], "reported": {"reading": "yes"}}), "owner block still refuses")

# Dot 20111b pt 3: revalidation - overdue evidence fails closed, candidates rechecked before any activation
T26 = time.mktime(time.strptime("2027-01-26", "%Y-%m-%d")) - time.timezone + 3600
ok(not SR.overdue(SR.load()["bluesky"], NOW) and SR.overdue(SR.load()["bluesky"], T26),
   "recheck date passed -> overdue (the due day itself still valid)")
ok(SR.overdue({"recheck": ""}, NOW) and SR.overdue({"recheck": "garbled"}, NOW) and not SR.overdue({"recheck": "never"}, NOW),
   "no / unreadable recheck date -> overdue; 'never' only for sources off for good")
_save_seed = SR.SEED["mastodon"]["recheck"]
SR.SEED["mastodon"]["recheck"] = "2026-01-01"
ok(SR.allowed("mastodon", "discover_read")[0] is False and "overdue" in SR.allowed("mastodon", "discover_read")[1],
   "an overdue source refuses every operation, before any worker ran")
due = SR.revalidate(NOW)
ok(any(x["id"] == "mastodon" for x in due) and SR.load()["mastodon"]["status"] == "evidence_review",
   "revalidate: overdue source held at evidence_review + queued")
ok(any(x["id"] == "t-open-data" for x in due), "revalidate: every scout candidate is queued for a recheck first")
ok("mastodon" in SR._store(None)["recheck_queue"] and "recheck_queue" in SR.metrics(now=NOW), "the queue is in the report")
ok(not any(x["id"] in ("leboncoin", "freelancer") for x in due), "blocked / owner-blocked sources are not queued")
SR.SEED["mastodon"]["recheck"] = _save_seed
SR.revalidate(NOW)
ok(SR.load()["mastodon"]["status"] != "evidence_review" and "mastodon" not in SR._store(None)["recheck_queue"],
   "a reviewed new date in code restores it and clears the queue")
ok(SR.consent("t-partner2", "synthetic partner", "msg-x", ["discover_read"], now=NOW) and
   SR.load()["t-partner2"]["recheck"] and not SR.overdue(SR.load()["t-partner2"], NOW),
   "a consenting partner gets a recheck date")
ok(open(SR.LOG, encoding="utf-8").read().count("RECHECK DUE") >= 1 and SR.LOG.startswith(TMP), "recheck logged to temp log")

# Dot 20111b pt 2: a category seen only in rejects is reported as such, never as a learned genuine request
d2 = {"plan": {"q": []}}
KD._cstats_add(d2, {}, {"u1": {"klass": "rejected", "category": "brand new thing", "where": "bluesky"}}, NOW)
ok(not d2.get("_new_cats") and d2.get("_reject_cats") == ["brand new thing"] and "brand new thing" not in d2["catvocab"],
   "20111b: reject-only category -> 'seen only in rejects', not learned")
KD._cstats_add(d2, {}, {"u2": {"klass": "confirmed_buyer", "category": "brand new thing", "where": "bluesky",
                               "ctx": {"genuine_buyer": True}}}, NOW)
ok(d2.get("_new_cats") == ["brand new thing"], "20111b: the first genuine request makes it a new category")
line = HM.coverage_line({"coverage": {"new_cats": ["a"], "reject_cats": ["b"]}})
ok("new categories (genuine requests) a" in line and "seen only in rejects b" in line, "COVERAGE labels genuine vs rejects")

# ===== 12-26 b: source diversity + commercial yield checkpoint
# pt 1: owner approval is not platform permission - the broad yeses were re-read against each platform's own rules
R3 = SR.load()
for sid in ("bluesky", "jetstream", "mastodon", "hn_freelance"):
    r = R3[sid]
    ok(r["status"] == "research_only" and SR.may_read(sid, R3)[0], "pt1: %s is read for research only" % sid)
    ok(r["permissions"]["retain_commercial"] != "yes" and r["permissions"]["ai_agent_use"] != "yes",
       "pt1: %s commercial reuse / AI use not granted by the platform -> not yes" % sid)
    ok(any("owner" in e.get("id", "") and "NOT a platform permission" in e.get("says", "") for e in r["evidence"])
       or sid == "jetstream", "pt1: %s the owner's lane is labelled as not a platform permission" % sid)
ok(R3["mastodon"]["permissions"]["ai_agent_use"] == "no", "pt1: mastodon.social rules (AI disclosure, not solely AI) -> no")
ok(SR.contact_block({"url": "https://mastodon.social/@x/1", "where": "mastodon"}, "masto_reply", R3),
   "pt1: a Mastodon reply is no longer a door")
ok(all(e.get("sha") for e in R3["bluesky"]["evidence"] if e["url"].startswith("http")), "pt2: reviewed pages carry a sha")
cfr = R3["gb-contracts-finder"]
ok(cfr["status"] == "research_only" and cfr["permissions"]["retain_commercial"] == "yes"
   and cfr["permissions"]["off_platform_contact"] == "no", "pt3: Contracts Finder: OGL commercial reuse, tender route only")

# pt 2: revalidation reads the evidence itself, never just moves a date
SR.STORE = os.path.join(TMP, "sr_ev.json")
EVR = {"t-ev": {"domains": ["ev.test"], "status": "live", "recheck": "2027-01-25", "permissions": SR._p(discover_read="yes"),
                "evidence": [SR._ev("t-ev-1", "https://ev.test/terms", "2026-12-26", "synthetic", sha=SR.page_sha("<p>Terms A</p>"))]}}
for k in ("t-ev",):
    EVR[k] = dict(SR.load()["t-approved"], **EVR[k])
page = {"v": "<html><script>x=1</script><p>Terms   A</p></html>"}
got = SR.check_evidence(NOW, lambda u: page["v"], regs=EVR)
ok(len(got) == 1 and got[0]["result"] == "unchanged", "pt2: same text (scripts / spacing ignored) -> unchanged")
ok(not SR.evidence_hold(EVR["t-ev"], SR._store(None)["evidence_checks"]), "pt2: unchanged -> not held")
ok(SR.check_evidence(NOW + 60, lambda u: page["v"], regs=EVR) == [], "pt2: a page is re-read at most once a day")
page["v"] = "<p>Terms B: no bots</p>"
got = SR.check_evidence(NOW + 86400 + 1, lambda u: page["v"], regs=EVR)
held = SR.evidence_hold(EVR["t-ev"], SR._store(None)["evidence_checks"])
ok(got[0]["result"] == "changed" and "changed since it was reviewed" in held, "pt2: changed terms -> held")
due = SR.revalidate(NOW + 86400 + 2, regs=EVR)
ok(any(x["id"] == "t-ev" and "changed" in x["why"] for x in due), "pt2: a changed page queues the source for review")
os.remove(SR.STORE)
def boom(u):
    raise IOError("synthetic down")
for i in range(3):
    SR.check_evidence(NOW + i * 3700, boom, regs=EVR)
ch = SR._store(None)["evidence_checks"]
ok(list(ch.values())[0]["fails"] == 3 and "unreadable 3 times" in SR.evidence_hold(EVR["t-ev"], ch),
   "pt2: unreadable 3 times in a row -> held")
SR.check_evidence(NOW + 4 * 3700, lambda u: "<p>Terms A</p>", regs=EVR)
ok(not SR.evidence_hold(EVR["t-ev"], SR._store(None)["evidence_checks"]), "pt2: read again unchanged -> hold lifts")
OV = {"t-ev": dict(EVR["t-ev"], recheck="2026-01-01")}
due = SR.revalidate(NOW + 4 * 3700 + 5, regs=OV)
ok(any(x["id"] == "t-ev" and "still held" in x["why"] for x in due) and OV["t-ev"]["recheck"] == "2026-01-01",
   "pt2: overdue + pages unchanged -> still held, the date is NOT moved")
ok(SR.LOG.startswith(TMP) and "EVIDENCE CHANGED" in open(SR.LOG, encoding="utf-8").read(), "pt2: evidence change logged (temp)")
SR.STORE = os.path.join(TMP, "sr.json")

# pt 3: the Contracts Finder reader, synthetic OCDS
def rel(i, cpv, amt, status="active", end="2026-12-30T12:00:00Z", rid=None):
    return {"id": rid or "ocds-x-%03d-1" % i, "date": "2026-12-20T10:00:00Z",
            "parties": [{"name": "Synthetic Council %d" % i, "roles": ["buyer"],
                         "contactPoint": {"name": "Jane Doe", "email": "jane@council.test"}}],
            "tender": {"status": status, "title": "Website %d" % i, "classification": {"id": cpv},
                       "description": "Write to buyer%d@council.test for details" % i,
                       "value": {"amount": amt, "currency": "GBP"} if amt is not None else {},
                       "tenderPeriod": {"endDate": end}, "datePublished": "2026-12-20T10:00:00Z",
                       "suitability": {"sme": True}}}
NOWCF = time.mktime(time.strptime("2026-12-24", "%Y-%m-%d")) - time.timezone
data = {"releases": [rel(1, "72413000", 20000), rel(2, "45000000", 5000), rel(3, "79341000", 250000),
                     rel(4, "72000000", None), rel(5, "48000000", 9000, status="complete"),
                     rel(6, "92111000", 8000, end="2026-12-01T00:00:00Z"), rel(7, "72413000", 21000, rid="ocds-x-001-2")]}
cfl = KD.read_cf(NOWCF, get=lambda u: data)
ok([x["name"] for x in cfl] == ["Synthetic Council 1", "Synthetic Council 4"],
   "pt3: CF keeps digital CPV, <= GBP 100k or unpriced, open, not closed; an amendment once")
blob = json.dumps(cfl)
ok("jane" not in blob.lower() and "@council.test" not in blob, "pt3: no buyer contact point, addresses removed")
ok(all(x["contact"] is None and x["where"] == "gb-contracts-finder" and x["url"].endswith("/ocds-x-00%s" % x["name"][-1])
       for x in cfl), "pt3: no door, notice URL = the tender's own page")
y = dict(cfl[0])
ok(SR.ingest_gate(y, R3) == "" and y["research_only"], "pt3: ingested as research only (no contact permission)")

# pt 4: the round's budget follows source yield
CSY = {"web|bluesky|US": {"attempts": 80, "fresh": 1, "genuine": 0, "coverage": 400},
       "web|mastodon|FR": {"attempts": 10, "fresh": 3, "genuine": 1},
       "web|ted|EU": {"attempts": 70, "fresh": 9, "genuine": 2, "genuine_research_only": 2}}
Y = HM.source_yield(CSY)
ok(Y["bluesky"]["attempts"] == 80 and Y["bluesky"]["read"] == 400 and HM.low_yield(Y["bluesky"])
   and not HM.low_yield(Y["mastodon"]) and not HM.low_yield(Y["ted"]), "pt4: low yield = tried 60+, nothing genuine, <2% fresh")
ch_ = [{"platform": "bluesky", "q": "b%d" % i} for i in range(8)] + [{"platform": "bluesky", "q": "m", "for": "x"},
                                                                     {"platform": "mastodon", "q": "m0"}]
rs_ = [{"platform": "bluesky", "q": "rb"}, {"platform": "mastodon", "q": "m1"}, {"platform": "ted", "q": "t1"}]
kc, kr, al = HM.cap_sources(ch_, rs_, CSY, 10)
nb = sum(1 for x in kc if x["platform"] == "bluesky" and not x.get("for"))
ok(nb == 4 and any(x.get("for") for x in kc), "pt4: a low-yield source keeps ceil(35%%) of the round; mandates kept (%d)" % nb)
ok(len(kc) == 8 and {"m1", "t1"} <= {x["q"] for x in kc} and not any(x["q"] == "rb" for x in kr),
   "pt4: freed slots go to the other sources (unfilled ones stay empty); the pivot cannot pull the capped source back")
ok(al["bluesky"]["dropped"] == 5 and al["bluesky"]["cap"] == 4, "pt4: the move is recorded")
ok(HM.cap_sources(ch_, rs_, {"web|bluesky|US": {"attempts": 20}}, 10)[0] == ch_, "pt4: too few searches -> no cap")
ln = HM.source_line(Y, al)
ok(ln.startswith("SOURCE YIELD bluesky 80 searches/400 read/1 fresh/0 genuine") and "capped 4, 5 searches moved" in ln
   and "ted 70 searches" in ln, "pt4: the report gives yield per source")

# pt 5: genuine demand on research-only sources counted apart, never released
d5 = {"plan": {"q": []}}
KD._cstats_add(d5, {}, {"u5": {"klass": "confirmed_buyer", "category": "web design", "where": "n8n", "research_only": True,
                               "ctx": {"genuine_buyer": True}, "url": "https://community.n8n.io/t/a/5"}}, NOW)
c5 = [v for k, v in d5.get("cstats", {}).items()]
ok(c5 and sum(v.get("genuine_research_only", 0) for v in c5) == 1 and sum(v.get("contactable", 0) for v in c5) == 0,
   "pt5: genuine research-only request counted, not contactable")
ok("genuine_research_only" in json.dumps(SR.metrics(now=NOW)), "pt5: the register's report carries the count")

print("\n%d checks, %d failed" % (N[0], len(fails)))
sys.exit(1 if fails else 0)
