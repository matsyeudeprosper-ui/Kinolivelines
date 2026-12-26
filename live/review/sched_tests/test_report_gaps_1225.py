"""12-25 acceptance gaps: HOT funnel denominators, door + review stages, earliest match time, per-place refusal cap.
Synthetic only: in-memory match/leads/reviews/ops, no live store is read or written."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
__import__("kino_source_registry").__dict__.update(STORE=__import__("os").path.join(__import__("tempfile").mkdtemp(), "sr.json"), LOG=__import__("os").path.join(__import__("tempfile").gettempdir(), "kino_sr_test.log"))   # 12-26: never the live source register
import kino_comreport as R
import kino_ops as O
ok = 0
def chk(c, m):
    global ok
    if not c:
        print("FAIL", m); sys.exit(1)
    ok += 1
now = 1_800_000_000.0
f0 = now - 3600
prof = {
    "d1": {"id": "d1", "side": "demand", "fresh": "hot", "found": f0, "first": f0 + 2, "url": "https://x.test/1",
           "matched_at": f0 + 3000},                         # re-stamped after the send: must not be used
    "d2": {"id": "d2", "side": "demand", "fresh": "hot", "found": f0, "first": f0 + 2, "url": "https://x.test/2",
           "closed": {"why": "ruled out: contact not welcome"}},
    "d3": {"id": "d3", "side": "demand", "fresh": "warm", "found": f0, "first": f0 + 2, "url": "https://x.test/3"},
    "d4": {"id": "d4", "side": "demand", "fresh": "cold", "found": f0, "first": f0 + 2, "url": "https://x.test/4"},
}
match = {"profiles": prof, "matches": {
    "m1": {"demand": "d1", "found": f0 + 60, "checked": f0 + 100, "offered": f0 + 160, "sent": f0 + 900,
           "contact": "Shop@Example.test"},
    "m3": {"demand": "d3", "found": f0 + 60, "offered": f0 + 200, "contact": "b@example.test"}}}
leads = {"https://x.test/1": {"klass_t": f0 + 1}}
reviews = {"shop@example.test": [(f0 + 400, f0 + 700, "send")]}
h = R.hot_latency(match, leads, now, reviews=reviews)
chk(h["funnel"]["found"] == 3, "cold is not HOT %s" % h["funnel"])
chk(h["funnel"]["eligible"] == 2 and h["funnel"]["contactable"] == 2 and h["funnel"]["sent"] == 1, "funnel %s" % h["funnel"])
S = {k: v["median_s"] for k, v in h["stages"].items()}
chk(S["matched_to_channel_accepted_s"] == 840.0, "earliest match time, not the re-stamp: %s" % S)
chk(S["matched_to_door_checked_s"] == 40.0 and S["door_checked_to_offered_s"] == 60.0, "door stage %s" % S)
chk(S["offered_to_review_asked_s"] == 240.0 and S["review_asked_to_decided_s"] == 300.0
    and S["review_decided_to_sent_s"] == 200.0, "review stage %s" % S)
chk(h["slowest_stage"] in ("door_offered_to_sent_s", "matched_to_door_offered_s", "found_to_assessed_s",
                           "assessed_to_matching_s", "matching_to_matched_s"), "slowest from main stages only")
chk(R.hot_latency(match, leads, now, since=f0 + 10, reviews=reviews)["funnel"]["found"] == 0, "cohort cut by since")
# 12-25 20:18 (ChatGPT: fresh cohort eligible 0 but contactable 2): counted at EVENT time, contactable within eligible
p2 = {"e1": {"id": "e1", "side": "demand", "fresh": "hot", "found": f0, "first": f0 + 2, "url": "https://x.test/e1",
             "closed": {"why": "the owner took a source off the radar - source blocked", "at": f0 + 600}},   # door, then closed
      "e2": {"id": "e2", "side": "demand", "fresh": "hot", "found": f0, "first": f0 + 2, "url": "https://x.test/e2",
             "closed": {"why": "ruled out: contact not welcome", "t": f0 + 20}},                            # closed first
      "e3": {"id": "e3", "side": "demand", "fresh": "hot", "found": f0, "first": f0 + 2, "url": "https://x.test/e3"}}
m2 = {"profiles": p2, "matches": {
    "x1": {"demand": "e1", "found": f0 + 60, "offered": f0 + 300, "contact": "a@example.test"},
    "x2": {"demand": "e2", "found": f0 + 3000, "skip": "not eligible (demand): closed", "skip_final": True},  # after close
    "x3": {"demand": "e3", "found": f0 + 30}}}
h2 = R.hot_latency(m2, {}, now)
F = h2["funnel"]
chk(F["found"] == 3 and F["eligible"] == 2 and F["contactable"] == 1 and F["matched"] == 2 and F["sent"] == 0,
    "event-time funnel %s" % F)
chk(F["contactable"] <= F["eligible"] and F["matched"] <= F["eligible"], "contactable/matched within eligible")
chk(F["eligible_now"] == 1, "current state shown apart: only e3 still open now %s" % F)
chk(F["excluded_before_eligible"] == {"ruled out: contact not welcome": 1}
    and list(F["closed_after_door_not_sent"].values()) == [1], "exclusions per stage %s" % F)
chk(h2["stages"]["matching_to_matched_s"]["n"] == 2, "a match made after the request closed is not its match %s"
    % h2["stages"]["matching_to_matched_s"])
# 12-25 21:18 (ChatGPT): SLA block = eligible-at-the-time only; excluded candidates only in the labelled diagnostic
p3 = {"z1": {"id": "z1", "side": "demand", "fresh": "hot", "found": f0, "first": f0 + 2, "url": "https://x.test/z1",
             "matched_at": f0 + 9000, "closed": {"why": "ruled out: context unclear", "t": f0 + 50}},
      "z2": {"id": "z2", "side": "demand", "fresh": "hot", "found": f0, "first": f0 + 2, "url": "https://x.test/z2",
             "matched_at": f0 + 9500, "closed": {"why": "ruled out: contact not welcome", "t": f0 + 60}}}
h3 = R.hot_latency({"profiles": p3, "matches": {}}, {}, now)
chk(h3["funnel"]["eligible"] == 0 and h3["stages"]["matching_to_matched_s"]["n"] == 0,
    "excluded cases are not in the SLA stages %s" % h3["stages"]["matching_to_matched_s"])
chk(h3["diagnostic_all_candidates"]["stages"]["matching_to_matched_s"]["n"] == 2, "but they are in the diagnostic")
chk(h3["sla"]["denominator_eligible"] == 0 and h3["sla"]["met"] is None, "no eligible sent -> None, not pass/fail %s" % h3["sla"])
# per-place refusal cap (read only over a given ops dict)
U = "at://did:plc:test/app.bsky.feed.post/abc"
ops = {"o%d" % i: {"kind": "skeet", "state": "failed", "t": now - 100 * i, "params": {"url": U}} for i in range(3)}
ops["old"] = {"kind": "skeet", "state": "failed", "t": now - 3 * 86400, "params": {"url": U}}
ops["ok"] = {"kind": "skeet", "state": "succeeded", "t": now, "params": {"url": U}}
ops["toot"] = {"kind": "toot", "state": "failed", "t": now, "params": {"url": U}}
chk(O.place_refusals("skeet", U, now=now, ops=ops) == 3, "3 recent failures counted, old/success/other kind not")
chk(O.place_refusals("skeet", U, now=now, ops=ops) >= O.PLACE_CAP, "cap reached")
chk(O.place_refusals("skeet", "", now=now, ops=ops) == 0 and O.place_refusals("toot", U, now=now, ops=ops) == 1, "no url / kind")
# geography: country joined from the lead record, never from the language
import json, tempfile, kino_match as M
td = tempfile.mkdtemp()
mp, dp = os.path.join(td, "m.json"), os.path.join(td, "d.json")
json.dump({"profiles": {"a": {"id": "a", "side": "demand", "lang": "en", "url": "https://x.test/jp"},
                        "b": {"id": "b", "side": "demand", "lang": "en", "url": "https://x.test/none"}},
           "matches": {"ma": {"demand": "a", "found": now - 60, "sent": now - 30}, "mb": {"demand": "b", "found": now - 60}}},
          open(mp, "w"))
json.dump({"leads": {"https://x.test/jp": {"country": "JP"}}, "funnel": {}}, open(dp, "w"))
g = M.geo_funnel(path=mp, demand_store=dp, now=now)
chk(g["match_country"]["known"] == 1 and g["match_country"]["unknown"] == 1, "country join %s" % g["match_country"])
chk(g["by_region"].get("Asia", {}).get("sent") == 1 and "unknown country" in g["by_region"], "region %s" % g["by_region"])
chk("JP" in g["by_geography"] and "lang:en" in g["by_geography"], "english speaker in JP is JP, other stays lang:en")
print("ALL OK", ok)
