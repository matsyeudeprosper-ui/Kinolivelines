# 12-26: owner operations page (kino_opsdash) - every section renders with empty and with filled books, the 24 h / 7 d
# windows differ where they should, one broken book never blanks the page, and no email / phone / handle / link leaks.
# Synthetic data only: no live store is read or written (build() is pure; inputs are made here).
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_opsdash as O  # noqa: E402

N, fails = [0], []


def ok(c, m):
    N[0] += 1
    print(("ok   " if c else "FAIL ") + m)
    c or fails.append(m)


NOW = 1798300000.0
H = 3600.0
SECS = ("ladder", "world", "categories", "matchmaking", "providers", "jobs", "speed")


def filled():
    leads = {
        "https://example.test/p/1": {"found": NOW - 2 * H, "where": "bluesky", "source_id": "bluesky", "lang": "en",
                                     "country": "CA", "klass": "confirmed_hot", "qualified": True, "channel": "bsky_reply",
                                     "category": "website fix", "who": "@someone.example.test",
                                     "text": "call me +33 6 12 34 56 78 or mail jane.doe@example.test",
                                     "contact": "jane.doe@example.test"},
        "https://example.test/p/2": {"found": NOW - 3 * 86400, "where": "mastodon", "source_id": "mastodon", "lang": "ja",
                                     "market": "JP", "ctx": {"genuine_buyer": True}, "category": "new thing",
                                     "who": "@x@mastodon.example", "text": "secret words"},
        "https://example.test/p/3": {"found": NOW - 5 * H, "where": "ted", "lang": "fr", "country": "FR"},
    }
    demand = {
        "leads": leads,
        "rounds": [{"t": NOW - H, "src": "search", "searches": 40, "read": 300, "fresh": 3, "qualified": 1},
                   {"t": NOW - 4 * 86400, "src": "search", "searches": 10, "read": 50, "fresh": 1, "qualified": 0}],
        "funnel": {"2026-12-26": {"demand_bsky|CA|en|10": [5, 1, 1]}, "2026-12-20": {"demand_fedi|JP|ja|03": [7, 0, 0]}},
        "cstats": {"website fix|bluesky|CA": {"attempts": 9, "coverage": 80, "fresh": 3, "genuine": 1, "qualified": 1},
                   "cleaning|bluesky|FR": {"attempts": 4, "coverage": 20}},
        "catvocab": {"new thing": {"first": NOW - 3 * 86400, "origin": "evidence", "requests": 1, "markets": {"JP": 1},
                                   "langs": {"ja": 1}},
                     "plan label": {"first": NOW - H, "origin": "plan"}},
        "plan": {"q": [{"cat": "website fix"}, {"cat": "cleaning"}]},
        "pending_cats": {"new thing": {}},
    }
    match = {"profiles": {"d1": {"side": "demand", "state": "open", "fresh": "hot", "who": "@a@b.example",
                                 "url": "https://example.test/p/1"},
                          "s1": {"side": "supply", "state": "open", "who": "Provider Name"}},
             "matches": {"d1~s1": {"demand": "d1", "supply": "s1", "found": NOW - H, "offered": NOW - H + 60,
                                   "sent": NOW - H + 120, "replied": NOW - 600, "sector": "Web development",
                                   "value": {"score": 0.62, "park": ""}},
                         "d1~s2": {"demand": "d1", "supply": "s2", "found": NOW - 2 * 86400, "skip": "no permitted door",
                                   "value": {"score": 0.41, "park": "nothing extra to offer"}}},
             "outbox": {"k": {"to": "x@example.test"}}}
    regs = {"bluesky": {"status": "research_only", "recheck": "2027-01-25", "markets": ["*"],
                        "permissions": {"discover_read": "yes", "contact_method": "yes", "fees": "unknown"}},
            "radar": {"status": "live", "recheck": "2027-06-01", "permissions": {"discover_read": "yes"}},
            "leboncoin": {"status": "blocked", "recheck": "never", "permissions": {"discover_read": "no"}}}
    return {
        "demand": demand, "match": match, "regs": regs,
        "adapters": {"bluesky": {"kind": "query", "eligible": True, "contact": False, "per_round": 48},
                     "radar": {"kind": "intake", "eligible": True, "contact": True, "per_round": 0}},
        "source_metrics": {"by_source": {"bluesky": {"attempted": 9, "read": 80, "fresh": 3, "genuine": 1, "qualified": 1}},
                           "recheck_queue": {"x": {}}},
        "suppliers": {"a": {"id": "supplier:name.example", "status": "consented", "consent": {"at": NOW - H},
                            "services": ["website fix"], "name": "Real Name", "contact": "a@b.example"},
                      "b": {"status": "verified", "first": NOW - 10 * 86400, "services": ["Hairdressing"]}},
        "gaps": {"cleaning|lang:fr": {"kind": "cleaning", "market": "lang:fr", "requests": 3,
                                      "scouts": [{"results": 8, "picked": 0, "query": "words"}], "first": NOW - H}},
        "hunt": {"people": 24, "last_muse": {"market": "GB"}},
        "dispatch": {"demands": {"x": {"state": "recruiting"}, "y": {"state": "accepted"}},
                     "events": [{"demand": "x", "kind": "recruiting", "t": NOW - 30, "provider": "supplier:name.example"}]},
        "missions": [{"status": "working", "name": "Client Name"}, {"status": "done", "paid": True}],
        "opps": {"o1": {"status": "applied", "first": NOW - H}, "o2": {"status": "rejected", "first": NOW - 9 * 86400}},
        "book": {"k1": {"status": "void"}},
        "deals_summary": {"unique_buyers": {"quoted": 1}, "fees_agreed": {}},
        "people": {"messaged": 13, "replied": 1, "in_conversation": 39, "quoted": 16, "agreed": 9, "served": 0,
                   "paid_orders": 0, "money_received": {"USD": 25.0}},
        "latency": {1: {"chat": {"first_reply": {"n": 3, "p50_s": 12.0, "p95_s": 40.0}}}, 7: {}},
        "first_contact": {1: {"target_s": 300, "contactable_found": 1,
                              "found_to_first_draft": {"n": 1, "p50_s": 60, "p95_s": 60},
                              "found_to_first_send": {"n": 1, "p50_s": 120, "p95_s": 120, "within_target": 1}}},
        "category_learning": {"cases": [{"category": "new thing", "acted_on": True}]},
        "door_ok": lambda l: bool(l.get("qualified")) and l.get("channel") == "bsky_reply",
        "is_hot": lambda p, n: p.get("side") == "demand" and p.get("fresh") == "hot",
    }


LEAK = [re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), re.compile(r"\+33 6 12"), re.compile(r"https?://"),
        re.compile(r"secret words"), re.compile(r"Real Name|Client Name|Provider Name"), re.compile(r"name\.example")]


def leaks(o):
    s = json.dumps(o, ensure_ascii=False, default=str)
    return [p.pattern for p in LEAK if p.search(s)]


# ---- empty books: every section present, honest "no data", nothing invented
E = O.build({}, NOW)
for w in ("24h", "7d"):
    for s in SECS:
        sec = E["windows"][w].get(s) or {}
        ok("error" not in sec and sec.get("has_data") is False and sec.get("updated"), "empty %s %s renders as no data" % (w, s))
ok(E["sources"]["has_data"] is False and E["activity"]["has_data"] is False, "empty sources / activity = no data")
st = E["windows"]["7d"]["ladder"]["steps"]
ok(all(x["value"] in (0, None) for x in st), "empty ladder invents no number")
ok([x["state"] for x in st if x["key"] == "paid"] == ["no data"], "an absent people book shows 'no data', not zero")
ok(E["windows"]["24h"]["ladder"]["revenue"] == {}, "empty revenue is empty")

# ---- filled books
F = O.build(filled(), NOW)
for w in ("24h", "7d"):
    for s in SECS:
        sec = F["windows"][w].get(s) or {}
        want = not (w == "7d" and s == "speed")          # no 7 d latency / first-contact book given -> no data
        ok("error" not in sec and sec.get("has_data") is want, "filled %s %s has data = %s" % (w, s, want))
ok(F["sources"]["has_data"] and F["activity"]["has_data"], "filled sources / activity have data")
L1 = {x["key"]: x for x in F["windows"]["24h"]["ladder"]["steps"]}
L7 = {x["key"]: x for x in F["windows"]["7d"]["ladder"]["steps"]}
ok(L1["found"]["value"] == 2 and L7["found"]["value"] == 3, "found counts the window (2 in 24 h, 3 in 7 d)")
ok(L1["genuine"]["value"] == 1 and L7["genuine"]["value"] == 2, "genuine = confirmed class or genuine buyer")
ok(L1["contactable"]["value"] == 1 and L1["contactable"]["state"] == "real", "contactable via the door rule")
ok(L1["contacted"]["scope"] == "all time" and L1["contacted"]["value"] == 13, "people steps labelled all time")
ok(L1["served"]["state"] == "zero" and L1["paid"]["state"] == "zero", "zero steps marked zero")
ok(F["windows"]["24h"]["ladder"]["revenue"] == {"USD": 25.0}, "revenue per currency, as booked")
ok(F["windows"]["24h"]["ladder"]["volume"]["searches"] == 40 and F["windows"]["7d"]["ladder"]["volume"]["searches"] == 50,
   "volume respects the window")
rows = {r["id"]: r for r in F["sources"]["rows"]}
ok(rows["bluesky"]["status_label"] == "research only" and rows["bluesky"]["recheck_soon"], "recheck 2027-01-25 highlighted")
ok(not rows["radar"]["recheck_soon"] and rows["radar"]["contact_allowed"], "far recheck not highlighted; intake contact")
ok(rows["leboncoin"]["status_label"] == "blocked", "blocked source shown blocked")
ok(rows["bluesky"]["yield_genuine_pct"] == 1.25 and rows["bluesky"]["quota_share_pct"] == 100.0, "yield and quota share")
ok(rows["bluesky"]["permitted"] == ["contact_method", "discover_read"], "permitted = written yes only")
Wd = F["windows"]["7d"]["world"]
ok({r["key"] for r in Wd["countries"]} == {"CA", "JP", "FR"} and len(Wd["regions_now"]) == 11, "countries + region clocks")
ok(F["windows"]["24h"]["world"]["markets_read"].get("CA") == 5, "markets read from the search funnel")
C7 = F["windows"]["7d"]["categories"]
ok(C7["learned_total"] == 1 and C7["learned"][0]["category"] == "new thing" and C7["learned"][0]["acted_on"],
   "learned = evidence only (plan label excluded)")
ok(F["windows"]["24h"]["categories"]["learned_in_window"] == 0 and C7["learned_in_window"] == 1, "learned window")
M1, M7 = F["windows"]["24h"]["matchmaking"], F["windows"]["7d"]["matchmaking"]
ok(M1["matches"] == 1 and M7["matches"] == 2 and M7["hot_now"] == 1, "matches per window, HOT now")
ok(M7["value_buckets"] == {"0.4": 1, "0.6": 1} and M7["value_parked"] == 1, "value score buckets and parked")
P7 = F["windows"]["7d"]["providers"]
ok(P7["consented"] == 1 and P7["consented_new_in_window"] == 1 and P7["gaps"][0]["requests"] == 3, "providers + gaps")
J = F["windows"]["7d"]["jobs"]
ok(J["missions"]["in_progress"] == 1 and J["missions"]["delivered"] == 1 and J["missions"]["paid"] == 1, "missions")
ok(J["direct_jobs"]["new_in_window"] == {"applied": 1}, "direct jobs new in window")
S1 = F["windows"]["24h"]["speed"]
ok(S1["reply_latency"][0]["p50_s"] == 12.0 and S1["first_contact"]["to_first_send"]["within_target"] == 1, "speed 24 h")
ok(F["windows"]["7d"]["speed"]["first_contact"] is None, "speed 7 d without a measure = none, not invented")
ev = F["activity"]["events"]
ok(len(ev) <= 30 and ev[0]["at"] >= ev[-1]["at"], "activity newest first, capped")
ok(any(e["kind"] == "provider" for e in ev) and any(e["kind"] == "learned" for e in ev), "activity mixes event kinds")

# ---- privacy
ok(leaks(E) == [], "no leak in the empty build")
ok(leaks(F) == [], "no email / phone / handle / link / name / text in the filled build: %s" % leaks(F))
ok(O.scrub({"a@b.example": "+44 20 7946 0958 x@y.example https://x.example @handle"}) ==
   {"[email]": "[phone] [email] [link] [handle]"}, "scrub catches keys and values")
ok(O.scrub("2026-12-26T00:50Z 300 s") == "2026-12-26T00:50Z 300 s", "scrub leaves dates and numbers alone")

# ---- one broken book never blanks the page
bad = filled()
bad["match"] = {"profiles": "broken", "matches": {}}
B = O.build(bad, NOW)
ok("error" in B["windows"]["7d"]["matchmaking"] and B["windows"]["7d"]["ladder"]["has_data"], "broken match book isolated")
ok(B["sources"]["has_data"] and B["windows"]["7d"]["providers"]["has_data"], "other sections still render")
ok(json.dumps(B) and True, "broken build still serialises")

# ---- payload cache: a cached build is served at once; a stale one is refreshed in the background
O._C.update(t=NOW, data={"updated": "x", "windows": {}}, busy=False)
import time as _t  # noqa: E402
O._C["t"] = _t.time()
p = O.payload()
ok(p.get("updated") == "x" and "age_s" in p and not p.get("refreshing"), "fresh cache served without a rebuild")
O._C.update(t=0.0, data=None, busy=True)
ok(O.payload().get("warming") is True, "nothing cached + a refresh in flight -> warming, no second build")
O._C.update(busy=False)

print("\n%d checks, %d failed" % (N[0], len(fails)))
sys.exit(1 if fails else 0)
