"""12-25 kino_comreport: integrated commercial report + HOT latency + delivery block.
Synthetic data only: every source injected, no store read, no network."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_comreport as R

fails = []
def ok(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

NOW = 2_000_000_000.0
T0 = NOW - 3600
U1, U2, U3 = "https://example.test/req/1", "https://example.test/req/2", "https://example.test/req/3"
match = {"profiles": {
    "p1": {"id": "p1", "side": "demand", "fresh": "hot", "url": U1, "found": T0, "first": T0 + 50, "matched_at": T0 + 80},
    "p2": {"id": "p2", "side": "demand", "fresh": "warm", "url": U2, "found": T0, "first": T0 + 30, "matched_at": T0 + 2000},
    "p3": {"id": "p3", "side": "demand", "fresh": "hot", "url": U3, "found": T0, "first": T0 + 40,
           "closed": {"why": "ruled out: contact not welcome"}},
    "old": {"id": "old", "side": "demand", "fresh": "hot", "url": "https://example.test/old", "found": NOW - 30 * 86400},
    "cold": {"id": "cold", "side": "demand", "fresh": "cold", "url": "https://example.test/cold", "found": T0},
    "s1": {"id": "s1", "side": "supply", "fresh": "hot", "url": "https://example.test/pro", "found": T0}},
    "matches": {
    "m1": {"demand": "p1", "supply": "s1", "found": T0 + 80, "offered": T0 + 100, "sent": T0 + 200, "replied": T0 + 900},
    "m1b": {"demand": "p1", "supply": "s1", "found": T0 + 90, "offered": T0 + 150, "sent": T0 + 400},   # same person: first send
    "m2": {"demand": "p2", "supply": "s1", "found": T0 + 2000, "offered": T0 + 2600}},
    "outbox": {"o1": {"state": "accepted"}, "o2": {"state": "processed"}, "o3": {"state": "dead"}}}
leads = {U1: {"klass_t": T0 + 20, "klass": "confirmed_hot", "radar_by": ["muse"], "found": T0, "qualified": True, "opp": "a1"},
         U2: {"klass_t": T0 + 25, "klass": "confirmed_warm", "radar_by": ["muse", "dot"], "found": T0},
         U3: {"klass": "rejected", "radar_by": ["dot"], "found": T0},
         "https://example.test/x": {"klass": "uncertain", "found": T0}}               # not a radar lead
opps = {"a1": {"applied": T0 + 200, "status": "answered"}}
book = {"d1": {"id": "d1", "buyer": "b1", "opened": T0, "status": "provider_confirmed", "mode": "matchmaking",
               "steps": {"fee_agreed": {"evidence": "written yes", "amount": 15, "currency": "eur"},
                         "buyer_agreed": {"evidence": "chat: ok"}}, "own_payments": {"x": {"state": "invited"}}},
        "d2": {"id": "d2", "buyer": "b1", "opened": T0, "status": "provider_confirmed",
               "steps": {"fee_agreed": {"evidence": "yes", "amount": 5, "currency": "EUR"}}},           # same buyer
        "d3": {"id": "d3", "buyer": "b3", "opened": T0, "status": "void", "steps": {"fee_agreed": {"evidence": "y", "amount": 99}}},
        "d4": {"id": "d4", "buyer": "b4", "opened": NOW - 40 * 86400, "status": "completed",
               "steps": {"settled": {"evidence": "old"}}},
        "d5": {"id": "d5", "buyer": "b5", "opened": T0, "status": "provider_confirmed",
               "steps": {"buyer_agreed": {"evidence": ""}}}}                                        # no evidence = not reached
lines = [{"t": T0, "usd": 1.0, "src": "kino_demand:x", "m": "sonnet"},
         {"t": T0, "usd": 2.0, "src": "kino_match:y", "m": "sonnet"},
         {"t": T0, "usd": 0.5, "src": "kino_work:_step", "job": "agenda:customer:lead:1", "m": "sonnet"},
         {"t": T0, "usd": 0.25, "src": "kino_work:_step", "job": "com:public_requests", "m": "sonnet"},
         {"t": T0, "usd": 3.0, "src": "kino_one:talk", "m": "sonnet"},
         {"t": NOW - 9 * 86400, "usd": 50.0, "src": "kino_demand:x", "m": "sonnet"},              # outside the window
         {"t": T0, "usd": 0, "src": "kino_match:y"}]
whop = ({"EUR": 12.5, "USD": 3.0}, {"USD": 0.53}, 4, set())
promo = {"services": {"svc_t": {"status": "active", "orders": []}}, "paid": []}
ops = {"a": {"kind": "email", "state": "succeeded", "t": T0}, "b": {"kind": "email", "state": "uncertain", "t": T0},
       "c": {"kind": "skeet", "state": "failed", "t": T0}, "z": {"kind": "email", "state": "succeeded", "t": NOW - 30 * 86400}}

b = R.build(NOW, match=match, leads=leads, opps=opps, book=book, lines=lines, whop=whop, promo=promo,
            people={"messaged": 0}, search={"by_geography": {}}, ops=ops)
ok(json.loads(json.dumps(b, default=str)) is not None, "report is plain JSON")

H = b["hot_latency"]
ok(H["hot_requests"] == 3, "HOT = hot/warm demand in the window (old, cold, supply left out): %s" % H["hot_requests"])
ok(H["sent"] == 1 and H["sent_within_target"] == 1, "p1 sent within 5 min, counted once")
S = H["stages"]
ok(S["found_to_sent_s"]["median_s"] == 200.0 and S["found_to_sent_s"]["n"] == 1, "found->sent = first send (200 s)")
ok(S["found_to_assessed_s"]["n"] == 2 and S["found_to_assessed_s"]["median_s"] in (20.0, 22.5), "assessed from klass_t")
ok(S["door_offered_to_sent_s"]["median_s"] == 100.0, "offered->sent uses the earliest offer and send")
ok(S["matched_to_door_offered_s"]["n"] == 2, "matched->offered for both matched requests")
ok(H["slowest_stage"] == "matching_to_matched_s", "slowest stage by median: %s" % H["slowest_stage"])
ok(H["target_met"] is True, "target met on the one sent")
ok(H["not_sent_why"].get("offer not sent") == 1 and any(k.startswith("closed:") for k in H["not_sent_why"]),
   "unsent reasons: offer not sent + closed: %s" % H["not_sent_why"])
H0 = R.hot_latency({"profiles": {}, "matches": {}}, {}, NOW)
ok(H0["hot_requests"] == 0 and H0["target_met"] is None and H0["slowest_stage"] is None
   and H0["stages"]["found_to_sent_s"] == {"n": 0, "median_s": None, "p90_s": None}, "no case -> n=0, nothing invented")
Hc = R.hot_latency(match, leads, NOW, since=T0 + 1)
ok(Hc["hot_requests"] == 0, "cohort cutoff applies")

Ra = b["radar"]
ok(set(Ra) == {"muse", "dot"} and Ra["muse"]["found"] == 2 and Ra["dot"]["found"] == 2, "radar per finder, plain lead left out")
ok(Ra["muse"]["contacted"] == 1 and Ra["muse"]["answered"] == 1 and Ra["muse"]["qualified"] == 1, "muse contacted/answered")
ok(Ra["dot"]["in_matching"] == 2 and Ra["dot"]["classes"].get("rejected") == 1, "dot: in matching + classes")

D = b["deals"]
ok(D["opened"] == 4 and D["void"] == 1, "deals in window (old one out)")
ok(D["unique_buyers"]["quoted"] == 1, "two quotes to one buyer = 1 person, void not counted")
ok(D["unique_buyers"]["buyer_agreed"] == 1, "buyer_agreed needs evidence (d5 empty not counted)")
ok(D["unique_buyers"]["settled"] == 0 and D["unique_buyers"]["booked_verified"] == 0, "zero shown as zero")
ok(D["fees_agreed"] == {"EUR": 20.0}, "fees per currency, void left out: %s" % D["fees_agreed"])

Sp = b["spend"]
st = Sp["by_stage"]
ok(st["search + assessment"]["plan_estimate_usd"] + st["search + assessment"]["cash_usd"] == 1.0, "search spend, old line out")
ok("matching" in st and "outreach + conversation" in st and "acquisition (commercial machine)" in st, "stages split")
ok(st["other (not commercial)"]["calls"] == 1, "talk = other")
ok(abs(Sp["commercial_cash_usd"] + Sp["commercial_plan_estimate_usd"] - 3.75) < 1e-9, "commercial total excludes other")

P = b["payments"]
ok(P["whop_money_received"] == {"EUR": 12.5, "USD": 3.0}, "money per currency, never summed across")
ok(P["whop_owner_tests_not_counted"] == {"USD": 0.53} and P["whop_sandbox_ignored"] == 4, "tests/sandbox apart")
ok(P["promotedby"]["orders"] == 0 and P["promotedby"]["listings"] == {"svc_t": "active"}, "promotedby: zero orders shown")
ok(P["own_fee_payments_by_state"] == {"invited": 1}, "own fee states")

Dl = b["delivery"]
ok(Dl["outside_actions_by_kind"]["email"] == {"succeeded": 1, "uncertain": 1}, "email ledger states, old out")
ok(Dl["team_outbox_by_state"] == {"accepted": 1, "processed": 1, "dead": 1}, "team outbox states")

# cost reader: incremental, keeps src, skips a half-written last line
with tempfile.TemporaryDirectory() as td:
    p = os.path.join(td, "costs.jsonl")
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"t": T0, "usd": 1, "src": "kino_match:a"}) + "\n" + '{"t": 1, "usd"')
    R._CL.update(path=None, off=0, rows=[])
    r1 = R._cost_lines(NOW - 86400, p)
    ok(len(r1) == 1 and r1[0]["src"] == "kino_match:a", "reads src")
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        f.write(': 2, "src": "kino_demand:b", "t2": 0}\n'.replace('"t2": 0', '"x": 0'))
        f.write(json.dumps({"t": T0 + 5, "usd": 2, "src": "kino_demand:c"}) + "\n")
    r2 = R._cost_lines(NOW - 86400, p)
    ok(len(r2) == 2 and r2[-1]["src"] == "kino_demand:c", "next read only takes new complete lines: %d" % len(r2))
    R._CL.update(path=None, off=0, rows=[])

print("%d failed" % len(fails) if fails else "ALL OK")
sys.exit(1 if fails else 0)
