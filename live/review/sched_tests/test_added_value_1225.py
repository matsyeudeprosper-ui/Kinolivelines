"""12-25 owner "Added Value & Cross-Market Intelligence": kino_value scores what Kino adds to a match; a same-group plain
introduction is parked (not deleted), a same-group match with an urgent still-open request and shown availability goes, a
cross-source match with nothing else is not automatically high, a digital (remote) pair ignores geography, missing data uses
the prior and says so, and the real offer round parks / passes accordingly. Synthetic data, temp stores, no model, no web."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_match as M
import kino_value as KV
tmp = tempfile.mkdtemp()
M.STORE = os.path.join(tmp, "never_live_match.json")
M.LOG, M.CALLS_LOG = os.path.join(tmp, "m.log"), os.path.join(tmp, "c.log")
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)


now = 1_800_000_000.0
G = "https://facebook.com/groups/111/permalink/"
def dem(k, url, **r):
    return {"id": k, "side": "demand", "src": "lead", "url": url, "where": "web", "state": "open", "privacy": "ok",
            "posted": now - 3 * 3600, "route": {"route": "external", "price": "3.99 EUR"},
            "read": dict({"service": "braids", "urgency": "unknown", "country": "FR", "remote": "no"}, **r)}
def sup(k, url, src="lead", **kw):
    return dict({"id": k, "side": "supply", "src": src, "url": url, "where": "web", "state": "open", "privacy": "ok",
                 "read": {"service": "braids", "country": "FR", "remote": "no"}}, **kw)

d_same = dem("d1", G + "1")
s_same = sup("s1", G + "2")
plain = KV.score({"demand": "d1", "supply": "s1", "fit": "good", "evidence": {}}, d_same, s_same, {}, {}, {}, now)
check("same group, plain intro: discovery same_community", plain["discovery"] == "same_community")
check("same group, plain intro: parked with the owner's reason", plain["park"] == KV.NO_VALUE)

leads = {G + "1": {"replies": 0, "source_check": {"still_open": True, "by": "muse"}}}
d_urg = dem("d1", G + "1", urgency="now")
goes = KV.score({"demand": "d1", "supply": "s1", "fit": "good", "evidence": {"availability": "free Sunday"}},
                d_urg, s_same, {}, leads, {}, now)
check("same group + urgent unanswered still open + availability shown: goes", goes["park"] == "" and
      "availability shown" in goes["concrete"] and any("urgent" in c for c in goes["concrete"]))

# registry provider found in the customer's own group = same community (where he found them counts)
reg = {"insta.test/x": {"leads": [G + "9/"]}}
s_reg = sup("s9", "supplier:insta.test/x", src="registry", consented=True)
v = KV.score({"demand": "d1", "supply": "s9", "fit": "good"}, d_same, s_reg, {}, {}, reg, now)
check("own-network provider found in the same group -> same_community", v["discovery"] == "same_community" and v["park"])
v = KV.score({"demand": "d1", "supply": "s9", "fit": "good"}, d_same, s_reg, {}, {}, {"insta.test/x": {"leads": []}}, now)
check("own-network provider found elsewhere -> independent", v["discovery"] == "independent" and not v["park"])

# cross-source with nothing else: not automatically high
d_x = dem("dx", "https://facebook.com/groups/222/permalink/5", urgency="unknown")
s_x = sup("sx", G + "7")
cx = KV.score({"demand": "dx", "supply": "sx", "fit": "good", "evidence": {}}, d_x, s_x, {}, {}, {}, now)
check("cross community recorded", cx["discovery"] == "cross_community")
check("cross source with no benefit: not automatically high (< 0.6)", cx["score"] < 0.6)
rich = KV.score({"demand": "dx", "supply": "sx", "fit": "strong", "evidence": {"availability": "today", "experience": "10 y"}},
                dict(d_x, read=dict(d_x["read"], urgency="now", amount=80, currency="EUR")),
                dict(s_x, verified=True, read=dict(s_x["read"], amount=60, currency="EUR")), {},
                {"https://facebook.com/groups/222/permalink/5": {"replies": 0, "source_check": {"still_open": True}}}, {}, now)
check("same cross pair with real benefits scores clearly higher", rich["score"] > cx["score"] + 0.2)

# digital: no geography in the score; the pool itself has no language / country limit for remote work
dd = dem("dd", "at://did:plc:a/app.bsky.feed.post/1", remote="yes", country="US")
sd = sup("sd", "https://mastodon.example/@dev/1", read={"service": "web", "remote": "yes", "country": "JP"})
vd = KV.score({"demand": "dd", "supply": "sd", "fit": "good"}, dd, sd, {}, {}, {}, now)
check("digital pair across countries: compatible (no geo limit)", M._compatible(dd, sd))
check("digital pair: score has no geography part", not any("geo" in k or "place" in k for k in vd["parts"]))
check("digital pair across countries not parked", not vd["park"])

# missing data -> prior, and it says so
vn = KV.score({"demand": "dn", "supply": "sn"}, {"id": "dn", "read": {}}, {"id": "sn", "read": {}}, None, None, None, now,
              pay_state=None)
check("no data: every part marked prior", set(vn["nodata"]) >= {"price", "urgency", "availability", "resolution"}
      and all("no data -> prior" in vn["parts"][k]["ev"] for k in vn["nodata"]))
check("no data: discovery unknown, not invented", vn["discovery"] == "unknown")
check("log line marks prior parts", "*" in KV.line(vn))

# the real offer round: plain same-group pair parked (not deleted, non-final); the one with added value reaches his agenda
S = os.path.join(tmp, "m.json")
def build(d):
    d["profiles"].update({"d1": dict(d_same, fresh="hot", found=now, first=now), "s1": s_same,
                          "d2": dict(d_urg, id="d2", url=G + "3", fresh="hot", found=now, first=now), "s2": sup("s2", G + "4")})
    d["matches"]["d1~s1"] = {"id": "d1~s1", "demand": "d1", "supply": "s1", "fit": "good", "approach": "customer",
                             "found": now, "evidence": {}}
    d["matches"]["d2~s2"] = {"id": "d2~s2", "demand": "d2", "supply": "s2", "fit": "good", "approach": "customer",
                             "found": now, "evidence": {"availability": "free Sunday"}}
M._mut(build, S)
M.eligible = lambda p, leads=None, now=None, sup=None: (True, "ok")
M.door = lambda p, leads=None: ("email", "x@%s.test" % p["id"], "") if p["side"] == "demand" else None
M.offer_room = lambda *a, **k: 5
got = []
def to_income(p, v, t):
    got.append((p, v))
    return "opp-%d" % len(got), "lead_act", None
L2 = {G + "3": {"replies": 0, "source_check": {"still_open": True}}}
done = M.offer_round(now, S, leads=L2, to_income=to_income, opps={}, suppliers={})
Mx = M.load(S)["matches"]
check("offer round: plain same-group pair parked, not offered", not Mx["d1~s1"].get("offered")
      and KV.NO_VALUE in str(Mx["d1~s1"].get("skip")))
check("offer round: parked is not final and not deleted", Mx["d1~s1"].get("skip_final") is False and "d1~s1" in Mx)
check("offer round: value recorded on the parked pair", (Mx["d1~s1"].get("value") or {}).get("discovery") == "same_community")
check("offer round: pair with added value offered", "d2~s2" in done and Mx["d2~s2"].get("offered"))
check("offer round: value kept on the offered pair", (Mx["d2~s2"].get("value") or {}).get("score"))
check("his note says what he adds", got and "ADDED VALUE" in got[0][1]["why"] and "same group" in got[0][1]["why"])
log = open(M.LOG, encoding="utf-8").read() if os.path.exists(M.LOG) else ""
check("score parts logged per match", "VALUE d1~s1" in log and "disco=" in log)

import kino_comreport as CR
av = CR.added_value(M.load(S), now)
check("report: same vs cross counts and parked count", av["by_discovery"].get("same_community") == 2
      and av["parked_no_value"] == 1 and av["passed_same_community"] == 1)
print("ALL OK %d" % ok if not fail else "%d FAILED" % fail)
