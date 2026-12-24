"""12-24: a provider's written yes -> a registry record (consented vs match-ready), matching, Instagram door. Synthetic only."""
import importlib, json, os, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_suppliers as S
import kino_match as M
import kino_route as R

T = tempfile.mkdtemp()
SP = os.path.join(T, "sup.json")
calls = []


def ask(system, user):
    calls.append(user)
    reply = user.split("THEIR REPLY", 1)[1]
    st = {"YES-WORDS": "yes", "MAYBE-WORDS": "ambiguous", "NO-WORDS": "no", "STOP-WORDS": "revoked"}
    for k, v in st.items():
        if k in reply:
            return {"state": v, "scope": "receive requests", "conditions": "", "why": "test"}
    return None


S.CONSENT_ASK = ask
ok = fail = 0


def check(name, cond):
    global ok, fail
    if cond:
        ok += 1
    else:
        fail += 1
        print("FAIL", name)


FACTS = {"services": {"value": ["braids"], "source": "own_public_profile", "evidence": "profile captions"},
         "coverage": {"value": ["Area 99"], "source": "own_words", "evidence": "their post 'free in 99'"}}
base = {"name": "Test Braider", "profile": "https://www.instagram.com/test_braider_x", "channel": "instagram_dm",
        "handle": "@test_braider_x", "at": "2026-12-24T07:01:00Z", "quote": "YES-WORDS send me the requests",
        "asked": "may I send you requests?", "evidence": "team message t-1", "facts": FACTS}

# positive -> record, match-ready, unknowns listed
r = S.consent(dict(base), by="muse", path=SP, now=1000)
s = S.load(SP)["suppliers"][r["id"]]
check("positive state", r["state"] == "yes" and r["ready"])
check("status consented, not verified", s["status"] == "consented")
check("unknown fields named", set(s["unknown"]) == {"price_for_buyer", "availability"})
check("usable", S.usable(s))
check("id keeps the profile path", r["id"] == "instagram.com/test_braider_x")
check("approach carries their words", s["approach"]["ok"] and "YES-WORDS" in s["approach"]["quote"])
# same reply again (restart / re-sent file): no new model read
n = len(calls)
r2 = S.consent(dict(base), by="muse", path=SP, now=2000)
check("duplicate not read again", len(calls) == n and r2["why"] == "already on record")
# restart: module reloaded, store persists
importlib.reload(S); S.CONSENT_ASK = ask
check("restart keeps record", S.usable(S.load(SP)["suppliers"][r["id"]]))
# missing data: no service/area -> consented but not match-ready
r3 = S.consent(dict(base, profile="https://instagram.com/other_one_y", handle="@other_one_y", facts={}), path=SP, now=1000)
check("missing data not ready", r3["state"] == "yes" and not r3["ready"] and "services" in r3["why"])
# teammate guess alone is not enough
r4 = S.consent(dict(base, profile="https://instagram.com/guess_z", facts={
    "services": {"value": ["x"], "source": "teammate_seen"}, "coverage": {"value": ["y"], "source": "teammate_seen"}}), path=SP, now=1000)
check("teammate guess not ready", not r4["ready"])
# ambiguous / negative
r5 = S.consent(dict(base, profile="https://instagram.com/amb_q", quote="MAYBE-WORDS what is it?"), path=SP, now=1000)
check("ambiguous not ready", r5["state"] == "ambiguous" and not r5["ready"] and not S.usable(S.load(SP)["suppliers"][r5["id"]]))
r6 = S.consent(dict(base, profile="https://instagram.com/neg_q", quote="NO-WORDS no thanks"), path=SP, now=1000)
check("negative not usable", r6["state"] == "no" and not S.usable(S.load(SP)["suppliers"][r6["id"]]))
# revoked later -> closed for matching
r7 = S.consent(dict(base, at="2026-12-25T07:01:00Z", quote="STOP-WORDS please stop"), path=SP, now=3000)
s7 = S.load(SP)["suppliers"][r["id"]]
check("revoked closes", r7["state"] == "revoked" and not S.usable(s7) and not s7["approach"]["ok"])
check("history kept", len(s7["consents"]) == 2)
# a later yes (newest wins) reopens
S.consent(dict(base, at="2026-12-26T07:01:00Z", quote="YES-WORDS ok again"), path=SP, now=4000)
check("newest answer wins", S.usable(S.load(SP)["suppliers"][r["id"]]))
# dedupe across channels by exact identity: same profile via another url spelling -> same record
r8 = S.consent(dict(base, profile="https://instagram.com/test_braider_x/", at="2026-12-27T07:00:00Z",
                    quote="YES-WORDS still yes"), path=SP, now=5000)
check("same profile = same record", r8["id"] == r["id"])
# a different provider on the same social host stays separate
check("other profile separate", r3["id"] != r["id"])
# refusals
check("no words refused", "error" in S.consent(dict(base, quote=""), path=SP))
check("no evidence refused", "error" in S.consent(dict(base, evidence=""), path=SP))
check("unread answer kept for later", "error" in S.consent(dict(base, profile="https://instagram.com/blank_w", quote="??"), path=SP))
# verified business keeps its verified facts; consent adds a channel
d = S.load(SP)
S._mut(lambda dd: dd["suppliers"].update({"salon.example": {"id": "salon.example", "name": "Salon", "website": "https://salon.example",
       "status": "verified", "services": ["cuts"], "coverage": ["Town"], "contact": {"channel": "email", "detail": "a@salon.example", "url": "https://salon.example"}}}), SP)
r9 = S.consent(dict(base, profile="https://salon.example", channel="email", handle="a@salon.example", facts={
    "services": {"value": ["other"], "source": "own_words"}}), path=SP, now=6000)
s9 = S.load(SP)["suppliers"]["salon.example"]
check("verified keeps services", s9["services"] == ["cuts"] and s9["status"] == "verified" and S.usable(s9))
# matching sees the consented provider (intake), not the unready ones
new_ids = []
MP = os.path.join(T, "match.json")
M.intake(10000, leads={}, suppliers=S.load(SP)["suppliers"], path=MP)
P = M.load(MP)["profiles"]
urls = {p["url"] for p in P.values()}
check("intake includes ready consent", "supplier:" + r["id"] in urls)
check("intake skips unready", "supplier:" + r3["id"] not in urls and "supplier:" + r5["id"] not in urls)
pp = P[M.pid("supplier:" + r["id"])]
check("profile text says agreed + unknowns", "AGREED IN WRITING" in pp["text"] and "price_for_buyer" in pp["text"])
check("eligible", M._eligible(pp, leads={}, now=10000, sup=S.load(SP)["suppliers"])[0])
# eligible closes after revoke
S.consent(dict(base, at="2026-12-28T07:01:00Z", quote="STOP-WORDS stop now"), path=SP, now=11000)
e = M._eligible(pp, leads={}, now=11000, sup=S.load(SP)["suppliers"])
check("eligible closed after revoke", e[0] is False and e[1].startswith("closed"))
# route: Instagram channel open only when a teammate declares instagram_dm
S.consent(dict(base, at="2026-12-29T07:01:00Z", quote="YES-WORDS yes again"), path=SP, now=12000)
M.intake(12500, leads={}, suppliers=S.load(SP)["suppliers"], path=MP)
pp = M.load(MP)["profiles"][M.pid("supplier:" + r["id"])]
R.TEAM_OPEN = {}
check("ig closed without teammate", M.door(pp, leads={}) is None)
R.TEAM_OPEN = {"instagram_dm": ["muse"]}
dr = M.door(pp, leads={})
check("ig door open with teammate", dr is not None and dr[0] == "ig_dm" and "test_braider_x" in dr[1])
R.TEAM_OPEN = None
# Instagram order shape (kino_fb.provider_order, temp store)
import kino_fb as F
FP = os.path.join(T, "fb.json")
res = F.provider_order("m1", "opp1", "https://www.instagram.com/test_braider_x", "A real request: braids in Area 99 on 9 Jan. "
                       "Are you free, and what is your price?", path=FP, via="ig_dm", now=13000)
o = F.load(FP)["orders"][-1]
check("ig order made", res == "" and o["sent_as"] == "instagram" and o["profile_url"].endswith("test_braider_x")
      and o["kind"] == "provider_request")
check("one order per match until sent", F.provider_order("m1", "opp1", "https://www.instagram.com/test_braider_x", "again",
                                                         path=FP, via="ig_dm", now=13100) != "")
print("%d ok, %d failed" % (ok, fail))
