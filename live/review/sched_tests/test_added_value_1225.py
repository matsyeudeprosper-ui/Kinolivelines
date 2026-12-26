"""12-25 owner "Added Value & Cross-Market Intelligence": kino_value scores what Kino adds to a match; a same-group plain
introduction is parked (not deleted), a same-group match with an urgent still-open request and shown availability goes, a
cross-source match with nothing else is not automatically high, a digital (remote) pair ignores geography, missing data uses
the prior and says so, and the real offer round parks / passes accordingly. Synthetic data, temp stores, no model, no web."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
__import__("kino_source_registry").__dict__.update(STORE=__import__("os").path.join(__import__("tempfile").mkdtemp(), "sr.json"), LOG=__import__("os").path.join(__import__("tempfile").gettempdir(), "kino_sr_test.log"))   # 12-26: never the live source register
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
goes = KV.score({"demand": "d1", "supply": "s1", "fit": "good", "found": now - 600,
                 "evidence": {"availability": "free Sunday", "avail": "confirmed_for_request"}},
                d_urg, s_same, {}, leads, {}, now)
check("same group + urgent unanswered still open + availability shown: goes", goes["park"] == "" and
      any("availability" in c for c in goes["concrete"]) and any("urgent" in c for c in goes["concrete"]))

# registry provider found in the customer's own group = same community (where he found them counts)
reg = {"insta.test/x": {"leads": [G + "9/"]}}
s_reg = sup("s9", "supplier:insta.test/x", src="registry", consented=True)
v = KV.score({"demand": "d1", "supply": "s9", "fit": "good"}, d_same, s_reg, {}, {}, reg, now)
check("own-network provider found in the same group -> same_community", v["discovery"] == "same_community" and v["park"])
v = KV.score({"demand": "d1", "supply": "s9", "fit": "good"}, d_same, s_reg, {}, {}, {"insta.test/x": {"leads": []}}, now)
check("own-network provider found elsewhere -> own_network (not same group)", v["discovery"] == "own_network" and not v["park"])

# cross-source with nothing else: not automatically high
d_x = dem("dx", "https://facebook.com/groups/222/permalink/5", urgency="unknown")
s_x = sup("sx", G + "7")
cx = KV.score({"demand": "dx", "supply": "sx", "fit": "good", "evidence": {}}, d_x, s_x, {}, {}, {}, now)
check("cross community recorded", cx["discovery"] == "cross_community")
check("cross source with no benefit: not automatically high (< 0.6)", cx["score"] < 0.6)
rich = KV.score({"demand": "dx", "supply": "sx", "fit": "strong", "found": now - 600,
                 "evidence": {"availability": "today", "avail": "confirmed_for_request", "experience": "10 y"}},
                dict(d_x, read=dict(d_x["read"], urgency="now", amount=80, currency="EUR", amount_unit="job")),
                dict(s_x, verified=True, read=dict(s_x["read"], amount=60, currency="EUR", amount_unit="job")), {},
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
                             "found": now, "evidence": {"availability": "free Sunday", "avail": "confirmed_for_request"}}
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

# ---- 12-25 eve, Dot's review of 6fd494a0: typed fresh evidence only, usable alternatives, comparable prices, fail closed
def avs(ev, found=now - 600, **kw):
    return KV.score(dict({"demand": "d1", "supply": "s1", "fit": "good", "found": found, "evidence": ev}),
                    d_same, s_same, {}, {}, {}, now, **kw)
v = avs({"availability": "sorry, fully booked", "avail": "not_available"})
check("availability not_available: no claim, low, parked", v["parts"]["availability"]["v"] <= 0.1
      and not any("availability" in c for c in v["concrete"]) and v["park"] == KV.NO_VALUE)
v = avs({"availability": "free Sunday", "avail": "confirmed_for_request"}, found=now - 72 * 3600)
check("availability stale (72 h): prior, research priority, parked", v["parts"]["availability"]["prior"]
      and v["research"] and v["park"] == KV.NO_VALUE)
v = avs({"availability": "open Mon-Sat 9-18"})
check("free-text hours only (no typed verdict): unknown, no unlock", v["parts"]["availability"]["prior"]
      and v["park"] == KV.NO_VALUE)
v = avs({"avail": "open_now"})
check("open_now (not this date/scope): counts a little, never unlocks same group", not v["parts"]["availability"]["prior"]
      and v["park"] == KV.NO_VALUE)
DL = {"deal1": {"steps": {"provider_confirmed": {"evidence": "yes Sunday 10h", "at": now - 3600}}}}
v = KV.score({"demand": "d1", "supply": "s1", "fit": "good", "deal": "deal1", "evidence": {}}, d_same, s_same, {}, {}, {},
             now, deals=DL)
check("provider confirmed on the deal: unlocks", any("confirmed by the provider" in c for c in v["concrete"]) and not v["park"])

# alternatives: usable only
s_alt_out = sup("s5", "https://salon.example/booking", verified=True)
s_alt_in = sup("s6", G + "8", verified=True)
PR = {"d1": d_same, "s1": s_same, "s5": s_alt_out, "s6": s_alt_in}
def alt_ms(avail_alt, found=now - 600, skip=None):
    return {"d1~s1": {"id": "d1~s1", "demand": "d1", "supply": "s1", "fit": "good"},
            "d1~s5": {"id": "d1~s5", "demand": "d1", "supply": "s5", "fit": "good", "found": found, "skip": skip,
                      "evidence": {"avail": avail_alt}},
            "d1~s6": {"id": "d1~s6", "demand": "d1", "supply": "s6", "fit": "good", "found": found,
                      "evidence": {"avail": "open_now"}}}
v = KV.score({"demand": "d1", "supply": "s1", "fit": "good", "evidence": {}}, d_same, s_same, alt_ms("not_available"),
             {}, {}, now, profiles=PR)
check("same group, only alternative unavailable (other one in the same group): 0 usable, parked",
      v["park"] == KV.NO_VALUE and not any("alternative" in c for c in v["concrete"]))
v = KV.score({"demand": "d1", "supply": "s1", "fit": "good", "evidence": {}}, d_same, s_same, alt_ms("open_now"),
             {}, {}, now, profiles=PR)
check("same group + verified independent available alternative: 1 usable, goes",
      "1 alternative provider(s)" in v["concrete"] and not v["park"])
v = KV.score({"demand": "d1", "supply": "s1", "fit": "good", "evidence": {}}, d_same, s_same,
             alt_ms("open_now", skip="not eligible (supply): no public page"), {}, {}, now, profiles=PR)
check("alternative not eligible: not usable", v["park"] == KV.NO_VALUE)
PR2 = dict(PR, s5=dict(s_alt_out, verified=False))
v = KV.score({"demand": "d1", "supply": "s1", "fit": "good", "evidence": {}}, d_same, s_same, alt_ms("open_now"),
             {}, {}, now, profiles=PR2)
check("alternative not verified: not usable", v["park"] == KV.NO_VALUE)
v = KV.score({"demand": "d1", "supply": "s1", "fit": "good", "evidence": {}}, d_same, s_same, alt_ms("open_now"),
             {}, {}, now)
check("no profiles given: alternatives are no data, never a claim", v["parts"]["alternatives"]["prior"] and v["park"])

# price: same currency and same unit only
def pz(dr, sr):
    return KV.score({"demand": "dx", "supply": "sx", "fit": "good", "evidence": {}}, dict(d_x, read=dict(d_x["read"], **dr)),
                    dict(s_x, read=dict(s_x["read"], **sr)), {}, {}, {}, now)["parts"]["price"]
check("price EUR vs USD: not compared", pz({"amount": 80, "currency": "EUR", "amount_unit": "job"},
                                           {"amount": 60, "currency": "USD", "amount_unit": "job"})["prior"])
check("price per job vs per hour: not compared", pz({"amount": 80, "currency": "EUR", "amount_unit": "job"},
                                                    {"amount": 30, "currency": "EUR", "amount_unit": "hour"})["prior"])
check("price blank currencies: not compared", pz({"amount": 80}, {"amount": 60})["prior"])
check("price same currency + unit: compared", not pz({"amount": 80, "currency": "EUR", "amount_unit": "job"},
                                                     {"amount": 60, "currency": "EUR", "amount_unit": "job"})["prior"])

# fee currency: converted at a stored rate, never read as EUR; blocked payer beats a budget
d_usd = dict(d_x, route={"route": "external", "price": "10 USD"})
v = KV.score({"demand": "dx", "supply": "sx", "evidence": {}}, d_usd, s_x, {}, {}, {}, now, fx=lambda c: 1.25 if c == "USD" else None)
check("fee 10 USD at 1.25/EUR = 8 EUR", abs(v["parts"]["profit"]["v"] - (8 - KV.COST_EUR) / KV.FEE_FULL_EUR) < 0.01)
v = KV.score({"demand": "dx", "supply": "sx", "evidence": {}}, dict(d_x, route={"price": "10 GBP"}), s_x, {}, {}, {}, now,
             fx=lambda c: None)
check("fee in GBP with no stored rate: no data, not read as EUR", v["parts"]["profit"]["prior"]
      and "no stored rate" in v["parts"]["profit"]["ev"])
v = KV.score({"demand": "dx", "supply": "sx", "evidence": {}}, dict(d_x, read=dict(d_x["read"], amount=80, currency="EUR")),
             s_x, {}, {}, {}, now, pay_state=False)
check("blocked payer: a stated budget does not override it", v["parts"]["pay"]["v"] <= 0.05 and v["parts"]["profit"]["v"] == 0)

# offer round: scorer exception -> deferred, never sent; HOT ahead of value
S2 = os.path.join(tmp, "m2.json")
def build2(d):
    d["profiles"].update({
        "h1": dem("h1", "https://facebook.com/groups/301/permalink/1", urgency="flexible") | {"fresh": "hot", "found": now, "first": now},
        "hs": sup("hs", "https://facebook.com/groups/302/permalink/1"),
        "c1": dem("c1", "https://facebook.com/groups/303/permalink/1", urgency="now") | {"fresh": "", "found": now - 9 * 86400,
                                                                                         "first": now - 9 * 86400},
        "cs": sup("cs", "https://studio.example/x", verified=True, consented=True)})
    d["matches"]["h1~hs"] = {"id": "h1~hs", "demand": "h1", "supply": "hs", "fit": "good", "approach": "customer",
                             "found": now, "evidence": {}}
    d["matches"]["c1~cs"] = {"id": "c1~cs", "demand": "c1", "supply": "cs", "fit": "good", "approach": "customer",
                             "found": now, "evidence": {"avail": "confirmed_for_request"}}
M._mut(build2, S2)
L3 = {"https://facebook.com/groups/303/permalink/1": {"replies": 0, "source_check": {"still_open": True}}}
vh = KV.score(M.load(S2)["matches"]["h1~hs"], M.load(S2)["profiles"]["h1"], M.load(S2)["profiles"]["hs"], {}, L3, {}, now)
vc = KV.score(M.load(S2)["matches"]["c1~cs"], M.load(S2)["profiles"]["c1"], M.load(S2)["profiles"]["cs"], {}, L3, {}, now)
got.clear()
done2 = M.offer_round(now, S2, leads=L3, to_income=to_income, opps={}, suppliers={})
order = [{"https://facebook.com/groups/301/permalink/1": "h1"}.get(p.get("url"), p.get("url")) for p, _ in got]
check("HOT ahead of higher value (value %.2f hot vs %.2f not hot)" % (vh["score"], vc["score"]),
      vc["score"] > vh["score"] and order[:1] == ["h1"])
real_score = KV.score
def boom(*a, **k):
    raise RuntimeError("synthetic failure")
KV.score = boom
S3 = os.path.join(tmp, "m3.json")
M._mut(build2, S3)
got.clear()
done3 = M.offer_round(now, S3, leads=L3, to_income=to_income, opps={}, suppliers={})
KV.score = real_score
M3 = M.load(S3)["matches"]
check("scorer exception: nothing offered, pair deferred with the reason, not final",
      not got and not done3 and all("value check could not run" in str(M3[k].get("skip")) and M3[k].get("skip_final") is False
                                    for k in ("h1~hs", "c1~cs")))
log = open(M.LOG, encoding="utf-8").read()
check("scorer exception logged", "failed (deferred)" in log)

# 12-25 20:18 (ChatGPT: all 22 scored matches "independent"): a kino_fb post (fb:<entry>, keyed by group NAME) and a provider
# found in that same group (numeric id from its address) are the same community - read from the post's own address
d_fb = dict(dem("fb1", "fb:fb-x-post-55", ), src="fb", where="facebook", who="Some Group Name",
            post_url="https://facebook.com/groups/777/permalink/55/")
reg_fb = {"salon.test": {"leads": ["fb:fb-x-post-55", "https://facebook.com/groups/777/permalink/55/"]}}
s_fb = sup("sfb", "supplier:salon.test", src="registry", verified=True)
v = KV.score({"demand": "fb1", "supply": "sfb", "fit": "good", "evidence": {}}, d_fb, s_fb, {}, {}, reg_fb, now)
check("fb post + provider found in the same group by id -> same_community, parked", v["discovery"] == "same_community"
      and v["park"] == KV.NO_VALUE and "777" in v["discovery_why"])
reg_fb2 = {"salon.test": {"leads": ["https://facebook.com/groups/888/permalink/9/"]}}
v = KV.score({"demand": "fb1", "supply": "sfb", "fit": "good", "evidence": {}}, d_fb, s_fb, {}, {}, reg_fb2, now)
check("verified provider found in ANOTHER group -> own_network, says where", v["discovery"] == "own_network"
      and "888" in v["discovery_why"] and v["sources"]["supply"])
d_fb_noid = dict(d_fb, post_url="")
v = KV.score({"demand": "fb1", "supply": "sfb", "fit": "good", "evidence": {}}, d_fb_noid, s_fb, {}, {}, reg_fb, now)
check("fb post with no address: group-name key only, no false same_community", v["discovery"] == "own_network")

# the report: prior-only parts are never shown as added value; provenance re-checked from the stored sources
import kino_comreport as R
mm = {"profiles": {"fb1": d_fb, "sfb": s_fb},
      "matches": {"fb1~sfb": {"id": "fb1~sfb", "demand": "fb1", "supply": "sfb",
                              "value": {"score": 0.6, "discovery": "independent", "concrete": [], "t": now, "park": "",
                                        "nodata": ["time_saved", "price", "urgency", "availability", "alternatives",
                                                   "reliability", "resolution", "pay", "profit"],
                                        "parts": {"discovery": 0.9, "time_saved": 0.5, "price": 0.5, "urgency": 0.5,
                                                  "availability": 0.4, "alternatives": 0.3, "reliability": 0.5,
                                                  "resolution": 0.5, "pay": 0.5, "profit": 0.5}}}}}
av = R.added_value(mm, now + 60, sup_reg=reg_fb)
check("report: stored 'independent' re-checked as same_community", av["provenance_recheck"]["changes"]
      == {"independent -> same_community": 1})
check("report: score resting on priors (+ same-group discovery) counted prior-only, not added value",
      av["prior_only_score"] == 1 and av["with_evidence_value"] == 0 and av["prior_only_parts"].get("price") == 1)
mm["matches"]["fb1~sfb"]["value"]["nodata"].remove("alternatives")
mm["matches"]["fb1~sfb"]["value"]["parts"]["alternatives"] = 1.0
av = R.added_value(mm, now + 60, sup_reg=reg_fb)
check("report: one evidence-based part above its prior -> with_evidence_value", av["with_evidence_value"] == 1)

print("ALL OK %d" % ok if not fail else "%d FAILED" % fail)
