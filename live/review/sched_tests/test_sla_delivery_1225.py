"""12-25 22:20: the owner SLA = eligible HOT match -> VERIFIED delivery (provider 'delivered' receipt / teammate-logged post).
A send, a review PASS or 'accepted by the mail service' is never delivery. Synthetic stores, no live log read or written."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_comreport as R
n = [0]
def chk(c, w):
    n[0] += 1
    if not c:
        print("FAIL", w); sys.exit(1)
now = time.time(); f = now - 3600
P = {}; Mt = {}
def case(i, **m):
    P["d%d" % i] = {"id": "d%d" % i, "side": "demand", "fresh": "hot", "found": f, "first": f + 10,
                    **m.pop("prof", {})}
    Mt["m%d" % i] = dict({"demand": "d%d" % i, "found": f + 20, "contact": "p%d@example.test" % i}, **m)
case(1, offered=f + 30, sent=f + 60)                       # delivered 100 s after the match
case(2, offered=f + 30, sent=f + 60)                       # accepted by the mail service only
case(3, offered=f + 30, sent=f + 60)                       # bounced
case(4, offered=f + 30)                                    # offered, nothing sent
case(5, prof={"closed": {"why": "ruled out", "t": f + 25}})   # closed before any door
case(6, offered=f + 30, sent=f + 900, fb_intro=True, contact="")   # Muse logged the post, 880 s after the match
case(7, offered=f + 30, sent=f + 60)                       # marked sent, no evidence at all
rows = [{"t": f + 120, "kind": "delivered", "id": "re_1", "to": ["p1@example.test"]},
        {"t": f + 61, "kind": "sent", "id": "re_2", "to": ["p2@example.test"]},
        {"t": f + 70, "kind": "bounced", "bounce": "permanent", "id": "re_3", "to": ["p3@example.test"]},
        {"t": f - 999, "kind": "delivered", "id": "old", "to": ["p4@example.test"]}]   # before the offer: not this letter
h = R.hot_latency({"profiles": P, "matches": Mt}, {}, now, reviews={}, mail_rows=rows)
x = h["sla_match_to_verified_delivery"]
C = {c["demand"]: c for c in x["cases"]}
chk(C["d1"]["status"] == "delivered" and C["d1"]["match_to_delivery_s"] == 100.0 and C["d1"]["provider_id"], "receipt = delivered %s" % C["d1"])
chk(C["d2"]["status"] == "pending" and "no delivered receipt" in C["d2"]["why"], "accepted only = pending")
chk(C["d3"]["status"] == "failed", "bounce = failed")
chk(C["d4"]["status"] == "pending" and "not sent" in C["d4"]["why"], "offered not sent = pending")
chk(C["d5"]["status"] == "excluded" and not C["d5"]["eligible_at_time"], "closed before door = excluded")
chk(C["d6"]["status"] == "delivered" and "teammate" in C["d6"]["evidence"] and not C["d6"]["provider_id"], "logged post = channel receipt")
chk(C["d7"]["status"] == "pending" and "no delivery evidence" in C["d7"]["why"], "sent flag alone is not delivery")
chk(x["eligible_matched"] == 6 and x["delivered"] == 2 and x["delivered_within_target"] == 1, "counts %s" % {k: x[k] for k in ("eligible_matched", "delivered", "delivered_within_target")})
chk(x["time"]["n"] == 2 and x["time"]["median_s"] == 490.0, "p50 over delivered only %s" % x["time"])
chk(x["by_status"] == {"delivered": 2, "pending": 3, "failed": 1, "excluded": 1}, "by status %s" % x["by_status"])
chk(h["discovery_to_channel_accepted"]["of_sent"] == 5, "discovery->send kept separate")
chk("@" not in str(x["cases"]), "no addresses in the report")
e = R.hot_latency({"profiles": {}, "matches": {}}, {}, now, reviews={}, mail_rows=[])["sla_match_to_verified_delivery"]
chk(e["eligible_matched"] == 0 and e["time"]["median_s"] is None, "empty = zero, not a pass")
print("ALL OK", n[0])
