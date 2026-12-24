"""12-23 e (owner review of df59b5c7, 7 points): persistent next actions per lane, contact before research, member
mandates visible, protected model capacity that is really there, reply stages, channel scoreboard.
Synthetic data, temp stores, temp logs - never the live books, locks or the web."""
import json, os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_match as M
tmp = tempfile.mkdtemp()
M.STORE = os.path.join(tmp, "never_live.json")
M.LOG = os.path.join(tmp, "m.log"); M.CALLS_LOG = os.path.join(tmp, "c.log"); M.FAST = os.path.join(tmp, "fast.json")
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)


now = time.time()
S = os.path.join(tmp, "m.json")


def prof(i, **k):
    p = {"id": "p%d" % i, "side": "demand", "state": "open", "fresh": "hot", "first": now - 120, "fp": "f%d" % i,
         "url": "https://bsky.test/%d" % i, "privacy": "ok", "route": {"route": "external", "fp": "f%d" % i}}
    p.update(k)
    return p


def book(*ps, matches=None):
    d = {"profiles": {p["id"]: p for p in ps}, "matches": matches or {}, "calls": {}, "asks": {}}
    json.dump(d, open(S, "w"))
    return M.load(S)


# ---- pt 1: every open request has a next action, per lane
d = book(prof(0, state="unread"), prof(1, privacy=None), prof(2, privacy="refuse"), prof(3, route={}),
         prof(4, route={"route": "self", "fp": "f4"}), prof(5), prof(6, matched_at=now - 30, last_match={"n": 0},
                                                                     hunt={"tries": 0, "t": 0}),
         prof(7, early={"t": now}, matched_at=now - 30, last_match={"n": 0}, hunt={"tries": 9}, asked={"t": now}),
         prof(8, mandate={"provider": "s1"}, route={"route": "external", "fp": "f8", "by": "mandate"}),
         prof(9, matched_at=now - 30, last_match={"n": 1}),
         matches={"mx": {"id": "mx", "demand": "p9", "supply": "s1", "found": now}})
na = {k: M.next_action(p, d, now) for k, p in d["profiles"].items()}
check("unread -> read first", na["p0"]["contact"] == "read")
check("privacy not checked -> privacy, nothing else", na["p1"]["contact"] == "privacy" and not na["p1"]["research"])
check("privacy refused -> no step at all, the reason kept", not na["p2"]["contact"] and "refused" in na["p2"]["why"])
check("route stale -> route", na["p3"]["contact"] == "route")
check("his own job -> own", na["p4"]["contact"] == "own")
check("external, never matched -> first contact AND matching, both lanes", na["p5"]["contact"] == "early"
      and na["p5"]["research"] == "match")
check("matched unsuccessfully (n=0) -> still first contact + the provider search (never disappears)",
      na["p6"]["contact"] == "early" and na["p6"]["research"] == "hunt")
check("in conversation, search done -> no step, but a visible reason", not na["p7"]["contact"] and not na["p7"]["research"]
      and "waiting" in na["p7"]["why"])
check("a provider's mandate -> paired with that provider first (contact lane)", na["p8"]["contact"] == "match_mandate")
check("a provider found, not offered -> the introduction", na["p9"]["contact"] == "offer")
check("the hot lanes see them all", set(M.hot_work(d, now, "contact")) >= {"p0", "p1", "p3", "p4", "p5", "p6", "p8", "p9"}
      and set(M.hot_work(d, now, "research")) == {"p5", "p6"})
check("the background leaves out only hot ids with a step", "p7" not in M.fast_ids(d, now) and "p2" not in M.fast_ids(d, now)
      and "p6" in M.fast_ids(d, now))

# research: a new provider read after the last matching -> matched again (after REMATCH_S/4)
d6 = dict(d["profiles"]["p6"], matched_at=now - M.REMATCH_S)
check("a provider read elsewhere, none compatible -> no phantom 'match' step",
      M.next_action(d6, d, now, sup_read=now - 10)["research"] != "match")
dS = dict(d, profiles=dict(d["profiles"], s9={"id": "s9", "side": "supply", "state": "open", "privacy": "ok",
                                             "read_at": now - 10, "read": {"remote": "yes", "country": "FR"}}))
d6r = dict(d6, read=dict(d6.get("read") or {}, remote="yes"))
check("a new compatible provider since the last matching -> match again",
      M.next_action(d6r, dS, now, sup_read=now - 10)["research"] == "match")

# ---- persistence + backoff
soon = M.note_next(S, now, set(), "contact")
P = M.load(S)["profiles"]
check("persisted: step, since, tries 0, due now", P["p5"]["next"]["contact"]["step"] == "early"
      and P["p5"]["next"]["contact"]["tries"] == 0 and P["p5"]["next"]["contact"]["due"] == now and soon <= now)
check("a no-step request keeps its reason", P["p7"]["next"]["why"] and P["p7"]["next"]["contact"] == {})
M.note_next(S, now + 1, {"p5"}, "contact")
M.note_next(S, now + 2, {"p5"}, "contact")
x = M.load(S)["profiles"]["p5"]["next"]["contact"]
check("worked twice without moving -> tries 2, waits 60 s (30 s doubling)", x["tries"] == 2 and abs(x["due"] - (now + 2 + 60)) < 1)
check("not due -> left out of the lane until then", "p5" not in M.hot_work(M.load(S), now + 3, "contact"))
check("due again -> back in the lane", M.hot_work(M.load(S), now + 70, "contact").get("p5") == "early")
for i in range(12):
    M.note_next(S, now + 10 + i, {"p5"}, "contact")
x = M.load(S)["profiles"]["p5"]["next"]["contact"]
check("the wait never grows past 10 min", x["due"] - (now + 21) <= 600)
M.note_next(S, now + 30, set(), "research")
P = M.load(S)["profiles"]
check("the two lanes are kept apart", P["p5"]["next"]["research"]["step"] == "match" and P["p5"]["next"]["contact"]["step"] == "early")

# ---- pt 4: a member's customers show where they are in the member's workflow
M.FB_STATE = {"E1": {"state": "SENT", "owner": "muse", "next": "wait"}, "E2": {"state": "AWAITING_KINO_TEXT", "owner": "kino"},
              "E3": {"state": "CLOSED_LOST"}, "_consent": {"kA": "asked", "kB": "yes"}}
mem = lambda e, c: prof(20, url="fb:" + e, mandate={"member": c}, route={"route": "external", "fp": "f20", "by": "mandate"})
check("consent not given -> member_wait, the reason says so", M._member_next(mem("E2", "kA"))[0] == "member_wait"
      and "not said yes" in M._member_next(mem("E2", "kA"))[1])
check("consent yes, comment sent -> waiting for her reply", M._member_next(mem("E1", "kB"))[0] == "wait_reply")
check("consent yes, Kino to decide -> kino_decides", M._member_next(mem("E2", "kB"))[0] == "kino_decides")
check("closed -> closed", M._member_next(mem("E3", "kB"))[0] == "closed")
dm = book(mem("E2", "kA"))
n0 = M.next_action(dm["profiles"]["p20"], dm, now)
check("a member's customer: no lane step (their own workflow), the member step visible", not n0["contact"]
      and n0["member"] == "member_wait")
M.note_next(S, now, set(), "contact")
check("member step persisted", M.load(S)["profiles"]["p20"]["next"]["member"] == "member_wait")
M.FB_STATE = None

# ---- pt 2: fast_skip wakes at once
M._FAST_ST.update(src=None, due=0)
check("first look -> runs", M.fast_skip("contact", now, S) is False)
M._FAST_ST["due"] = now + 300
check("nothing new, nothing due -> sleeps", M.fast_skip("contact", now, S) is True)
M.wake_fast()
check("woken (a lead assessed, a provider found) -> runs at once", M.fast_skip("contact", now, S) is False)
check("the wake is used once", M.fast_skip("contact", now, S) is True)
os.utime(S, (now + 5, now + 5))
check("the book changed -> runs", M.fast_skip("contact", now, S) is False)
check("step due -> runs", M.fast_skip("contact", now + 301, S) is False)

# ---- pt 6: capacity really there
d = M.load(S)
d["calls"] = {M._day(now): M.CALLS_PER_DAY - M.HOT_CALLS_KEEP}
M._SCOPE.v = ("bg", set(), set())
check("background: the day's last calls are not its own", M._calls_left(d, now) == 0)
M._SCOPE.v = ("fast", set())
check("fast lanes: those calls are there", M._calls_left(d, now) == M.HOT_CALLS_KEEP)
M._SCOPE.v = None
import robot_warm as W
seen = {}
W_ask0 = W.ask_text
W.ask_text = lambda *a, **k: seen.setdefault("hot", getattr(W._TL, "hot", None)) and None or "x"
M._SCOPE.v = ("fast", set())
try:
    M._ask("hello", "t")
except Exception:
    pass
M._SCOPE.v = None
check("a fast-lane call is marked hot for the model quota", seen.get("hot") is True and not getattr(W._TL, "hot", False))
W.ask_text = W_ask0
H0, cap0, sp0 = list(W._HIST), W._capacity_on, W._bg_spent_today
W._capacity_on = lambda: True
t = time.time()
W._HIST[:] = [(t, True, False, "match")] * W.BG_MATCH_RESERVE
W._TL.hot = False
check("background matching slice full -> background refused", W._budget_ok("x/kino_match_calls.log") is False)
W._TL.hot = True
check("... but a hot request still gets its call (own slice)", W._budget_ok("x/kino_match_calls.log") is True)
W._HIST[:] = [(t, True, False, "match")] * W.BG_MATCH_RESERVE + [(t, True, False, "match_hot")] * W.BG_HOT_RESERVE
check("both slices full -> refused (no unbounded spend)", W._budget_ok("x/kino_match_calls.log") is False)
W._TL.hot = False
W._HIST[:] = H0
W._capacity_on, W._bg_spent_today = cap0, sp0

# ---- pt 3 + 5: reply stages and channels (kino_speed)
import kino_speed as KSp
online = {"people": {"a@x.test": {"where": "email", "said": [
    {"t": now - 900, "dir": "out", "kind": "reply", "text": "t"},
    {"t": now - 600, "dir": "in", "kind": "reply", "text": "t", "url": "mail:1"},
    {"t": now - 300, "dir": "out", "kind": "reply", "text": "t"}]}}}
mail = {"received": [{"id": "1", "date": time.strftime("%a, %d %b %Y %H:%M:%S +0000", time.gmtime(now - 660))}]}
rp = KSp.replies(now, 86400, mail, online)
check("an older email note: arrival from the mailbox Date header", abs(rp["arrival_to_detect_s"]["median_s"] - 60) < 1.1
      and rp["detect_to_response_s"]["median_s"] == 300.0)
leads = {"https://bsky.test/q1": {"where": "bluesky", "found": now - 500, "klass": "confirmed_hot", "contact": "@q"},
         "https://bsky.test/q2": {"where": "bluesky", "found": now - 500, "klass": "confirmed_warm"},
         "https://bsky.test/q3": {"where": "bluesky", "found": now - 500},
         "https://m.test/q4": {"where": "mastodon", "found": now - 500, "klass": "confirmed_hot", "contact": "@m"}}
opps = {"o1": {"url": "https://bsky.test/q1", "status": "won", "applied": now - 400, "answered_at": now - 300, "earned": 20},
        "o2": {"url": "https://bsky.test/q2", "status": "lead_skip"}}
C = KSp.channels(now, 86400, leads, {"profiles": {}}, opps)
b = C["bluesky"]
check("per channel: found, qualified, reachable, contacted, replied, bookings, revenue", b["found"] == 3 and b["qualified"] == 2
      and b["qualified_reachable"] == 1 and b["contacted"] == 1 and b["replied"] == 1 and b["bookings"] == 1
      and b["revenue"] == 20.0)
check("qualification accuracy: one of two qualified dropped later -> 0.5", b["qualification_accuracy"] == 0.5)
check("a channel with qualified but no outcome yet -> accuracy kept honest", C["mastodon"]["qualification_accuracy"] == 1.0
      and C["mastodon"]["contacted"] == 0)

# ---- live finding after 8afc8cb9: with the share tight, recent requests are still routed (one batch), old ones wait
d = book(prof(30, route={}, first=now - 3600, read={"service": "x"}), prof(31, route={}, first=now - 3 * 86400, read={"service": "y"}))
asked_r = []
def ask_r(sys_, user):
    asked_r.append(user)
    return {"items": [{"n": n, "route": "external", "model": "referral", "why": "x"} for n in range(1, user.count("\n\n") + 2)]}
rr = M.route_round(now, ask=ask_r, path=S, opps={}, know="x", pending_only=True)
check("share tight: a request from the last hour is still routed", "p30" in rr)
check("share tight: a 3-day-old one waits for room", "p31" not in rr)

# ---- live finding: the agenda never offers a public reply the send gate will refuse (unconfirmed request)
import kino_income as KI, kino_demand as KD
_ad = KD.asked_lead
KD.asked_lead = lambda url, store=None: ("@a", "bluesky") if url == "at://ok" else None
try:
    check("door shut: an unconfirmed Bluesky lead is not his next action",
          KI._door_open({"url": "at://no", "extra": {"channel": "bsky_reply"}}) is False)
    check("door open: a confirmed one is", KI._door_open({"url": "at://ok", "extra": {"channel": "bsky_reply"}}) is True)
    check("email leads are not touched by this", KI._door_open({"url": "x", "extra": {"channel": "email"}}) is True)
finally:
    KD.asked_lead = _ad

# ---- kino_online.when: platform times
import kino_online as KO
check("platform time: ISO with Z", abs(KO.when("2026-12-23T02:00:00.000Z") - 1797991200.0) < 1)
check("platform time: email Date header", abs(KO.when("Wed, 23 Dec 2026 02:00:00 +0000") - 1797991200.0) < 1)
check("platform time: junk -> None", KO.when("soon") is None and KO.when("") is None)

print("%d ok, %d failed" % (ok, fail))
