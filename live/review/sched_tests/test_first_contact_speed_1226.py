"""12-26 Directive C (first-contact speed): a hot/warm request past its 6-h fast lane is looked at every 15 min inside its
first-word window (not hourly), every gate still decides; the first draft time survives a route failure; the day's few
contact checks go to hot/warm requests first; the report measures per stage and before / after the fix.
Synthetic data, temp stores, no model, no web, never the live books."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_match as M
import kino_comreport as CR
tmp = tempfile.mkdtemp(prefix="fc_speed_")
M.STORE = os.path.join(tmp, "never_live_match.json")
M.LOG, M.CALLS_LOG = os.path.join(tmp, "m.log"), os.path.join(tmp, "c.log")
ROB = os.path.dirname(M.__file__)
LIVE = {n: os.path.getmtime(os.path.join(ROB, n)) for n in ("kino_match.json", "kino_match.log") if os.path.exists(os.path.join(ROB, n))}

ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)

now = 1_800_000_000.0
H = 3600
def prof(k, **kw):
    return dict({"id": k, "url": k, "state": "open", "privacy": "ok", "route": {"route": "external"}}, **kw)

# 1. recheck cadence
check("hot request inside its 6-h fast lane: 4 min", M.recheck_s(prof("a", side="demand", fresh="hot", first=now - H), now) == M.HOT_RECHECK_S)
check("warm request 10 h old (fast lane over, first-word window open): 15 min",
      M.recheck_s(prof("b", side="demand", fresh="warm", first=now - 10 * H), now) == M.WARM_RECHECK_S == 900)
check("warm request 4 days old: hourly as before", M.recheck_s(prof("c", side="demand", fresh="warm", first=now - 96 * H), now) == M.DOOR_RECHECK_S)
check("an 'open' (not urgent) request: hourly as before", M.recheck_s(prof("d", side="demand", fresh="open", first=now - H), now) == M.DOOR_RECHECK_S)
check("a closed warm request: hourly (not in the window)",
      M.recheck_s(prof("e", side="demand", fresh="warm", first=now - 10 * H, closed={"why": "x"}), now) == M.DOOR_RECHECK_S)

# 2. the first draft time survives a route failure
S = os.path.join(tmp, "m.json")
def build(d):
    d["profiles"]["dem"] = prof("dem", side="demand", src="lead", url="https://req.test/1", fresh="warm", found=now, first=now)
    d["profiles"]["sup"] = prof("sup", side="supply", src="registry", url="supplier:s.test")
    d["matches"]["dem~sup"] = {"id": "dem~sup", "demand": "dem", "supply": "sup", "fit": "strong", "found": now,
                               "offered": now + 120, "first_offered": now + 120, "to": "provider", "channel": "form"}
M._mut(build, S)
check("route failure re-opens the match", M.route_failed("dem~sup", "form", "https://s.test/c", "no form", now + 300, S))
m = M.load(S)["matches"]["dem~sup"]
check("... offered cleared (next permitted channel), first_offered kept", m.get("offered") is None and m.get("first_offered") == now + 120)
check("... the skip is not final (the gate looks again)", m.get("skip_final") is False and m.get("checked") == 0)

# 3. the day's contact checks go to the hot / warm request first
S3 = os.path.join(tmp, "m3.json")
SUP = {"a.test": {"id": "a.test", "name": "A", "website": "https://a.test", "status": "verified"},
       "b.test": {"id": "b.test", "name": "B", "website": "https://b.test", "status": "verified"}}
def build3(d):
    d["profiles"].update({
        "old_warm": prof("old_warm", side="demand", src="fb", url="fb:1", fresh="warm", first=now - 20 * H, found=now - 20 * H,
                         read={"service": "braids"}),
        "new_open": prof("new_open", side="demand", src="fb", url="fb:2", fresh="open", first=now - H, found=now - H,
                         read={"service": "website"}),
        "pa": prof("pa", side="supply", src="registry", url="supplier:a.test", verified=True),
        "pb": prof("pb", side="supply", src="registry", url="supplier:b.test", verified=True)})
    d["matches"]["old_warm~pa"] = {"id": "old_warm~pa", "demand": "old_warm", "supply": "pa", "fit": "strong", "found": now - 19 * H}
    d["matches"]["new_open~pb"] = {"id": "new_open~pb", "demand": "new_open", "supply": "pb", "fit": "strong", "found": now - 30}
M._mut(build3, S3)
sent = []
post = lambda to, subj, body, lead, t: sent.append((to, subj, body)) or "msg-%d" % len(sent)
_max = M.DOOR_ASK_MAX
M.DOOR_ASK_MAX = 1
try:
    out = M.door_round(now, S3, post=post, live={"old_warm", "new_open"}, suppliers=SUP)
finally:
    M.DOOR_ASK_MAX = _max
check("one check left today -> it goes to the warm request's provider, not the newer open one", [o[0] for o in out] == ["a.test"])
check("the day's cap still holds (one ask)", len(sent) == 1)

# 4. report: per stage + before / after, a route-failed draft and an early first contact both count
F = now - 2 * H
match = {"profiles": {
    "p_old": prof("p_old", side="demand", found=now - 50 * H, first=now - 50 * H, matched_at=now - 30 * H),
    "p_rf": prof("p_rf", side="demand", found=now - H, first=now - H, matched_at=now - H + 60),
    "p_early": prof("p_early", side="demand", found=now - H, first=now - H, early={"t": now - H + 90}),
    "p_none": prof("p_none", side="demand", found=now - H, first=now - H)},
    "matches": {
    "o": {"id": "o", "demand": "p_old", "found": now - 30 * H, "offered": now - 10 * H, "first_offered": now - 20 * H,
          "sent": now - 19 * H},
    "r": {"id": "r", "demand": "p_rf", "found": now - H + 60, "offered": None, "first_offered": now - H + 200},
    "n": {"id": "n", "demand": "p_none", "found": now - H + 60}}}
fc = CR.first_contact(match, now, fix_t=F)
check("contactable = 3 (route-failed draft and early first contact count; no-door one does not)", fc["contactable_found"] == 3)
check("first draft uses the kept first_offered (20 h before the re-offer)",
      fc["before_fix"]["found_to_first_draft"]["p50_s"] == 30 * H)
check("after-fix cohort: 2 requests, draft p50 within the 5-min target",
      fc["after_fix"]["contactable_found"] == 2 and fc["after_fix"]["found_to_first_draft"]["within_target"] == 2)
check("stages reported: found->matched, matched->draft, draft->send",
      set(fc["stages"]) == {"found_to_matched", "matched_to_first_draft", "first_draft_to_send"}
      and fc["stages"]["first_draft_to_send"]["n"] == 1)
check("not sent yet counted", fc["found_to_first_send"]["not_sent_yet"] == 2)
check("no fix time -> no before/after split", "after_fix" not in CR.first_contact(match, now, fix_t=0))
check("ids only - no names or texts in the report", "who" not in str(fc) and "text" not in str(fc))

# 5. share tight: warm requests in their first-word window are still matched (no new profiles otherwise)
d5 = {"profiles": {
    "w": prof("w", side="demand", src="lead", fresh="warm", first=now - 10 * H, found=now - 10 * H),
    "w_matched": prof("w_matched", side="demand", src="lead", fresh="warm", first=now - 10 * H, matched_at=now - H),
    "w_old": prof("w_old", side="demand", src="lead", fresh="warm", first=now - 96 * H),
    "o": prof("o", side="demand", src="lead", fresh="open", first=now - H),
    "w_priv": prof("w_priv", side="demand", src="lead", fresh="hot", first=now - 7 * H, privacy=None),
    "w_mand": prof("w_mand", side="demand", src="fb", fresh="warm", first=now - 7 * H, mandate={"member": "m1"}),
    "s": prof("s", side="supply", src="registry", fresh="warm", first=now - H)}, "matches": {}}
wu = M.warm_unmatched(d5, now)
check("tight share: the unmatched warm request in its window is matched", "w" in wu)
check("... not one already matched, too old, not urgent, not privacy-checked, mandated, or a provider",
      not ({"w_matched", "w_old", "o", "w_priv", "w_mand", "s"} & wu))
_lm = M.LIVE_MAX
M.LIVE_MAX = 2
d6 = {"profiles": {"w%d" % i: prof("w%d" % i, side="demand", src="lead", fresh="warm", first=now - 8 * H, found=now - i)
                   for i in range(5)}, "matches": {}}
check("bounded: at most LIVE_MAX a round, newest first", M.warm_unmatched(d6, now) == {"w0", "w1"})
M.LIVE_MAX = _lm
src = open(M.__file__, encoding="utf-8").read()
check("used only in the tight-share branch (the fast lanes' last tenth stays theirs)",
      src.count("_live_round(now, ask, path, R, warm=True)") == 1 and src.count("_live_round(now, ask, path, R)") >= 1)

check("live kino_match.json / log untouched", all(os.path.getmtime(os.path.join(ROB, n)) == t for n, t in LIVE.items()))
print("%s %d" % ("ALL OK" if not fail else "%d FAILED of" % fail, ok + fail))
sys.exit(1 if fail else 0)
