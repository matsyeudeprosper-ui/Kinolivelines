"""test_capacity.py (2026-12-09, owner points 1 + 2) - offline, synthetic rows, temp stores, own lock, no model, no network.
Three ledgers (cash hard ceiling / provider capacity / efficiency metric + runaway guard), the shadow switch, and
per-mission reservations that no other lane or mission can use."""
import json, os, sys, tempfile, time, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_spend_guard as G

OK = FAIL = 0


def check(name, cond):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name)


d = tempfile.mkdtemp()
G.HERE, G.STATE, G.CFG = d, os.path.join(d, "g.json"), os.path.join(d, "cfg.json")
for n in ("LIMITS_FILE", "RES_FILE", "CAP_FILE", "SHADOW_LOG", "COSTS"):
    setattr(G, n, None)                      # all next to the temp HERE
G._lock = lambda: G._LOCAL                   # own lock, never the live one
OWED = [0]
sys.modules["kino_commit"] = types.SimpleNamespace(owed_steps=lambda: OWED[0])     # synthetic owed book
CAPS = {"cash_usd_day": 2.0, "total_usd_day": 80.0, "talk_reserve_usd": 20.0, "analysers_usd_day": 18.0,
        "inner_usd_day": 14.0, "desk_usd_day": 20.0, "edu_usd_day": 2.0, "promise_usd_day": 20.0}
NOW = time.time()


def setup(mode, learned=None):
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    json.dump({"ceilings": CAPS, "capacity_mode": mode, "capacity": {"learn_every_s": 10 ** 7}}, open(G.CFG, "w"))
    G._LEARN["mem"] = None
    if learned is not None:
        L = {"t": time.time(), "5h": 20.0, "24h": 100.0, "7d": 600.0, "runaway": 150.0, "normal_24h": 50.0, "u7_at": 0.0,
             "n": {}, "src": {}}
        L.update(learned)
        json.dump(L, open(G._f("CAP_FILE"), "w"))


def spend(usd, src, ago_h=0.0, m="sonnet", job=None, api=False):
    G.account(dict({"t": NOW - ago_h * 3600, "usd": usd, "src": src, "m": m, "api": api}, **({"job": job} if job else {})))


check("all new stores live in the temp folder", all(G._f(n).startswith(d) for n in G._NAMES))

print("reading the provider's own limit words")
t0 = 1796698179                              # 12-08 (a real moment of the log's shape, synthetic text)
r = G.reset_at("You've hit your 5-hour limit · resets 8:50pm (America/Chicago)", t0)
check("'resets 8:50pm (America/Chicago)' -> the next 20:50 Chicago (%s)" % (r and time.strftime("%m-%d %H:%M", time.gmtime(r))),
      r is not None and time.strftime("%H:%M", time.gmtime(r)) == "02:50" and 0 < r - t0 < 86400)
r = G.reset_at("You've hit your weekly limit · resets Dec 10, 10am (America/Chicago)", t0)
check("'resets Dec 10, 10am' -> that day 16:00 UTC", r is not None and time.strftime("%m-%d %H:%M", time.gmtime(r)) == "12-10 16:00")
check("no reset time -> None", G.reset_at("boom", t0) is None)
s = G.limit_of({"t": t0, "m": "opus", "err": "You've hit your 5-hour limit · resets 8:50pm (America/Chicago)"})
check("5-hour words on a plan model -> claude_plan / 5h", s and s[0] == "claude_plan" and s[1] == "5h")
s = G.limit_of({"t": t0, "m": "sonnet", "err": "You've hit your weekly limit · resets 10am (America/Chicago)"})
check("weekly words -> 7d", s and s[1] == "7d")
s = G.limit_of({"t": t0, "m": "codex", "err": "empty: ERROR: You’ve hit your usage limit. Upgrade"})
check("Codex usage limit -> codex, held 30 min without a time", s and s[0] == "codex" and s[2] == t0 + 1800)
check("429 -> rate, 5 min", (G.limit_of({"t": t0, "m": "sonnet", "api": True, "err": "Error code: 429"}) or [0, 0])[1] == "rate")
check("an ordinary error is no limit", G.limit_of({"t": t0, "m": "sonnet", "err": "timed out"}) is None)

print("switch OFF (default): the old guard alone, nothing new written")
setup("off")
spend(59.9, "kino_mind", ago_h=6)            # inner: past its 12 USD lane, total near the engine line
rid, why = G.reserve("inner", "sonnet")
check("old decision stands (%s)" % why, rid is None and "usd_day" in why)
check("no shadow file, no learning", not os.path.exists(G._f("SHADOW_LOG")) and not os.path.exists(G._f("CAP_FILE")))
check("status has no capacity section while off", "capacity" not in G.status())
json.dump({"ceilings": CAPS}, open(G.CFG, "w"))
check("no key at all = off", G.capacity_mode() == "off")

print("SHADOW: old decides, the new decision is logged next to it")
setup("shadow", {})
spend(59.9, "kino_mind", ago_h=6)
rid, why = G.reserve("inner", "sonnet")
row = json.loads(open(G._f("SHADOW_LOG")).read().splitlines()[-1])
check("the old guard still refuses (%s)" % why, rid is None)
check("the shadow says the new one would allow it (%s)" % row, row["old"] == 0 and row["new"] == 1 and row["lane"] == "inner")
check("the report counts it", G.shadow_report()["inner"]["new_allows"] == 1)

print("ON - cash ledger: hard, unchanged")
setup("on", {})
spend(1.95, "kino_one:turn", m="sonnet", api=True)
rid, why = G.reserve("talk", "sonnet", api=True)
check("a member's reply on real money past the cash ceiling is refused (%s)" % why, rid is None and "cash_usd_day" in why)
rid2, why2 = G.reserve("talk", "sonnet", api=False)
check("the same reply on the plan runs (plan is not cash)", rid2 is not None)
G.release(rid2)

print("ON - plan capacity instead of plan dollars")
setup("on", {"24h": 200.0})
spend(70.0, "kino_one:turn", ago_h=10)       # 70 USD plan-equivalent in 24 h: old engines' line (60) passed
rid, why = G.reserve("desk", "sonnet")
check("70 of a learned 200 (24 h), nothing in the last 5 h: desk runs (%s)" % why, rid is not None)
G.release(rid)
spend(12.5, "kino_mind", ago_h=1)            # 5 h use 12.5: optional line 20*0.8*0.75 = 12
rid, why = G.reserve("inner", "sonnet")
check("optional lanes throttle first (%s)" % why, rid is None and "capacity 5h" in why)
rid, why = G.reserve("analysers", "sonnet")
check("analysers still run (line 14.4)", rid is not None)
G.release(rid)
spend(3.0, "kino_depth", ago_h=0.5)          # 15.5 in 5 h
check("analysers stop at theirs", G.reserve("analysers", "sonnet")[0] is None)
rid, why = G.reserve("jobs", "sonnet")
check("owed work still runs (line = the learned 20)", rid is not None)
G.release(rid)
spend(5.0, "x", ago_h=0.2, job="m_other")    # 20.5 in 5 h: past the learned max
check("past the learned max: owed work waits too", G.reserve("jobs", "sonnet")[0] is None)
rid, why = G.reserve("talk", "sonnet")
check("members' replies are never stopped by an estimate", rid is not None)
G.release(rid)

print("ON - the provider's own limit")
setup("on", {})
G.account({"t": time.time(), "m": "sonnet", "usd": 0, "src": "kino_mind", "err": "You've hit your 5-hour limit · resets 11:59pm (America/Chicago)"})
rid, why = G.reserve("talk", "sonnet")
check("limit seen -> even a reply waits for the plan (zero-cost chain answers) (%s)" % why, rid is None and "provider limit" in why)
check("work room says 0 and when it comes back", G.work_room()["steps"] == 0 and G.work_room()["back_s"] > 0)
check("a cash call is not stopped by the plan's limit", G.reserve("talk", "sonnet", api=True)[0] is not None)
G.account({"t": time.time() + 1, "m": "haiku", "usd": 0.01, "src": "kino_one:turn"})
check("a call that went through afterwards clears it", G.reserve("talk", "sonnet")[0] is not None)

print("ON - runaway guard (the only dollar cap on the plan)")
setup("on", {"runaway": 30.0, "24h": 1000.0, "5h": 1000.0, "7d": 9000.0})
spend(29.99, "kino_one:turn", ago_h=8)
rid, why = G.reserve("talk", "sonnet")
check("3x a normal day reached: everything on the plan stops (%s)" % why, rid is None and "runaway" in why)

print("ON - owed work first")
setup("on", {})
spend(50.0, "kino_one:turn", ago_h=10)
check("without owed work the desk runs", G.reserve("desk", "sonnet")[0] is not None)
OWED[0] = 800                                # 40 USD owed; 24 h line 80: 50 + 40 > 80
check("optional waits while owed work would not fit", "owed work first" in (G.reserve("desk", "sonnet")[1] or ""))
OWED[0] = 0

print("per-mission reservations")
setup("on", {})
ok, rec = G.mission_reserve("mA", exec_usd=10.0, verify_usd=2.0, deps_usd=0.5, recovery=0.3, deadline=time.time() + 4 * 3600)
check("mission A holds execution + deps + verification + 30 %% (%s)" % (rec if not ok else rec["total"]), ok and abs(rec["total"] - 16.25) < 1e-6)
spend(10.0, "x", ago_h=0.5, job="m_other")  # 5 h use 10; A holds 16.25 over 4 h (whole, inside 5 h)
rid, why = G.reserve("jobs", "sonnet")
check("another job cannot use A's hold (%s)" % why, rid is None and "held for missions" in why)
rid, why = G.reserve("jobs", "sonnet", job="mA")
check("A's own call uses it", rid is not None)
G.release(rid)
spend(4.0, "x", ago_h=0.1, job="mA")
check("A's calls are booked against its hold", abs(G.mission_status("mA")["consumed"] - 4.0) < 1e-6)
ok, rec = G.mission_reserve("mA", exec_usd=6.0, verify_usd=2.0, recovery=0.25)
check("re-estimate keeps what was consumed (remaining %.2f)" % rec["remaining"], ok and abs(rec["remaining"] - 6.0) < 1e-6)
ok, why = G.mission_reserve("mB", exec_usd=60.0, deadline=time.time() + 3600)
check("a mission that does not fit before its deadline is refused (%s)" % why, not ok and "no room" in why)
check("A released -> others may run", G.mission_release("mA", "done") and G.reserve("jobs", "sonnet")[0] is not None)
G.mission_reserve("mOld", exec_usd=1.0, deadline=time.time() - 10 * 3600)
check("a reservation lapses after its deadline + grace", "mOld" not in G.mission_status())
ok, rec = G.mission_reserve("mC", exec_usd=1.2, payer="cash", deadline=time.time() + 3600)
check("cash mission holds cash", ok)
spend(0.75, "kino_one:turn", api=True)       # 0.75 spent + 1.2 held + 0.08 > 2.0
rid, why = G.reserve("talk", "sonnet", api=True)
check("another cash call cannot take it (%s)" % why, rid is None and "held for missions" in why)
check("its own cash call can", G.reserve("jobs", "sonnet", api=True, job="mC")[0] is not None)
setup("shadow", {})
ok, rec = G.mission_reserve("mBig", exec_usd=500.0, deadline=time.time() + 3600)
check("in shadow the record is kept, the refusal it would give is noted", ok and "would_refuse" in rec)

print("fail-closed")
setup("on", {})
open(G._f("RES_FILE"), "w").write("{broken")
rid, why = G.reserve("jobs", "sonnet")
check("reservations unreadable -> refused (%s)" % why, rid is None and "guard error" in why)
setup("on", {})
sys.modules["kino_commit"] = types.SimpleNamespace(owed_steps=lambda: 1 / 0)
check("owed book unknown -> optional waits", G.reserve("inner", "sonnet")[1] == "owed work unknown")
sys.modules["kino_commit"] = types.SimpleNamespace(owed_steps=lambda: OWED[0])
setup("on")                                  # no learning yet: the old ceilings stand in, the call never waits
t1 = time.time()
L = G.learned()
check("learning unknown -> old ceilings (24 h %.0f), no wait" % L["24h"], L["24h"] == 80.0 and time.time() - t1 < 1.0)

print("learning from the log (pure)")
rows = []
base = NOW - 5 * 86400
for k in range(4):                           # 4 episodes: 10 USD in the 5 h before each 5-hour limit
    te = base + k * 86400
    rows += [{"t": te - 3600 * (i + 1) / 2.0, "m": "sonnet", "usd": 2.0} for i in range(5)]
    rows.append({"t": te, "m": "sonnet", "usd": 0, "err": "You've hit your 5-hour limit · resets 9pm (America/Chicago)"})
L = G._learn_from(rows, NOW)
check("learned 5 h max = 10 from 4 episodes (%s)" % L["5h"], abs(L["5h"] - 10.0) < 1e-6 and L["src"]["5h"].startswith("learned"))
rows3 = rows + [{"t": NOW - 86400 - 1800 * i, "m": "sonnet", "usd": 4.0} for i in range(5)]
L3 = G._learn_from(rows3, NOW)
check("the plan delivered 20 in 5 h after the last limit: old episodes are stale -> 25 (%s, %s)" % (L3["5h"], L3["src"]["5h"]),
      abs(L3["5h"] - 25.0) < 1e-6 and L3["src"]["5h"].startswith("proven"))
check("24 h paces the week, never under the old day ceiling", L3["24h"] >= 80.0)
check("no weekly episodes -> old ceiling for 7 d", L["src"]["7d"] == "old ceiling")
L2 = G._learn_from(rows[:13], NOW)
check("2 episodes are not enough -> old ceiling", L2["src"]["5h"] == "old ceiling")

print("offline replay (read-only)")
setup("on")
rr = [{"t": NOW - 7200, "m": "sonnet", "usd": 0, "skip": "ceiling", "lane": "inner", "src": "kino_mind", "why": "total_usd_day"},
      {"t": NOW - 3600, "m": "sonnet", "usd": 0.05, "src": "kino_one:turn"}]
out = G.replay(24, rows=rr, owed_usd=0.0, now=NOW)
check("a past refusal the new ledgers would allow is counted", out["lanes"]["inner"]["new_allows"] == 1)
check("an allowed reply stays allowed", out["lanes"]["talk"]["new_refuses"] == 0)
# ===================================================================================== 2026-12-09: per provider, staged rollout
print("per provider: Codex's own reset time")
def codex_words(t):
    lt = time.localtime(t)
    h12 = lt.tm_hour % 12 or 12
    return ("empty: ERROR: You\u2019ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit "
            "https://chatgpt.com/settings/usage to purchase more credits or try again at %s %dth, %d %d:%02d %s." % (
                time.strftime("%b", lt), lt.tm_mday, lt.tm_year, h12, lt.tm_min, "PM" if lt.tm_hour >= 12 else "AM"))
tc = time.mktime((2026, 12, 9, 12, 0, 0, 0, 0, -1))
r = G.reset_at("... or try again at Dec 11th, 2026 8:14 PM.", tc)
check("'try again at Dec 11th, 2026 8:14 PM' -> that moment, this machine's time", r == time.mktime((2026, 12, 11, 20, 14, 0, 0, 0, -1)))
check("a 'try again' more than 8 days away is not trusted", G.reset_at("try again at Dec 30th, 2026 8:14 PM.", tc) is None)
s = G.limit_of({"t": tc, "m": "codex", "err": "empty: ERROR: You\u2019ve hit your usage limit. try again at Dec 11th, 2026 8:14 PM."})
check("Codex limit keeps its real reset (not 30 min)", s and s[0] == "codex" and s[2] == r)
check("ollama / free are providers of their own", G.provider_of("ollama") == "ollama" and G.provider_of("free:groq/x") == "free"
      and G.provider_of("sonnet") == "claude_plan" and G.provider_of("sonnet", True) == "claude_api" and G.provider_of("openai:gpt-5.1") == "openai_api")

print("per provider: independent limit windows (switch ON)")
setup("on", {})
def events():
    try:
        return [json.loads(x) for x in open(G._f("EVENTS_LOG"), encoding="utf-8").read().splitlines()]
    except FileNotFoundError:
        return []
tn = time.time()
for k in range(3):                           # three failing Codex calls = ONE episode
    G.account({"t": tn + k, "m": "codex", "usd": 0, "src": "fallback for sonnet", "err": codex_words(tn + 2 * 86400)})
check("Codex is inside its own window, until its real reset", G.provider_limited("codex") and
      abs(float(G.provider_limited("codex")["until"]) - (tn + 2 * 86400)) < 61)
check("Codex at its limit never blocks the Claude plan", G.reserve("talk", "sonnet")[0] is not None and G.reserve("desk", "sonnet")[0] is not None
      and not G.provider_limited("claude_plan"))
ev = events()
check("one event line for the episode, not one per call (%d)" % len(ev), len(ev) == 1 and ev[0]["ev"] == "limit" and ev[0]["pv"] == "codex")
G.account({"t": tn + 5, "m": "sonnet", "usd": 0, "src": "kino_mind", "err": "You've hit your 5-hour limit · resets 11:59pm (America/Chicago)"})
check("the plan's limit is the plan's alone", G.provider_limited("claude_plan") and G.provider_limited("codex"))
rid, why = G.reserve("inner", "sonnet")
check("optional lane pauses until the plan's reset, and says so (%s)" % why, rid is None and why.startswith("provider limit (claude_plan 5h) until"))
G.account({"t": tn + 6, "m": "codex", "usd": 0, "out": 12, "src": "fallback for probe"})
check("a Codex answer clears Codex only - the plan stays out", not G.provider_limited("codex") and G.provider_limited("claude_plan"))
ev = events()
check("events: codex limit, plan limit, codex recovered (%s)" % [(e["ev"], e["pv"]) for e in ev],
      [(e["ev"], e["pv"]) for e in ev] == [("limit", "codex"), ("limit", "claude_plan"), ("recovered", "codex")])
check("the plan's event says what pauses and what goes on", "optional lanes" in ev[1]["then"] and "owed mission work" in ev[1]["then"])
G.account({"t": tn + 7, "m": "openai:gpt-5.1", "usd": 0, "src": "kino_one:turn", "err": "Error code: 429 - too many requests"})
rid, why = G.reserve("talk", "sonnet", api=True, provider="openai_api")
check("a cash provider in its window: real-money route refused (%s)" % why, rid is None and "openai_api" in why)
check("... the Anthropic key is another provider", G.reserve("talk", "sonnet", api=True)[0] is not None)
check("cash stays capped whatever the windows say", G.cfg()["ceilings"]["cash_usd_day"] == 2.0)

print("recovery in robot_warm: owed work and replies go on, optional pauses (stubs, no model, no cost log)")
import robot_warm as R
R._cost_write = lambda line: None            # never the live cost log / its lock
R._ask_text_core = lambda *a, **k: "CORE"    # never a real model
CALLS = []
R._backup = lambda *a, **k: CALLS.append(1) or "BACKUP"
check("robot_warm sees the same guard module (temp stores)", sys.modules["kino_spend_guard"] is G)
R._TL.job = "m_owed"
check("owed mission work under the plan's limit -> zero-cost chain", R.ask_text("s", "u", "sonnet") == "BACKUP" and len(CALLS) == 1)
R._TL.job = ""
check("an optional engine under the plan's limit pauses (no backup)", R.ask_text("s", "u2", "sonnet") is None and len(CALLS) == 1)
R._TL.member = True
check("a member's reply under the plan's limit -> zero-cost chain", R.ask_text("s", "u3", "sonnet") == "BACKUP" and len(CALLS) == 2)
R._TL.member = False
G.account({"t": tn + 8, "m": "codex", "usd": 0, "src": "x", "err": codex_words(tn + 86400)})
check("routing skips a backup inside its own window (switch on)", R._limited("codex") and not R._limited("claude_api"))
json.dump({"ceilings": CAPS, "capacity_mode": "shadow"}, open(G.CFG, "w"))
check("... and not in shadow (the old routing)", not R._limited("codex"))
setup("on", {"5h": 0.01})
R._TL.job = "m_owed"
check("owed work refused by an ESTIMATE (not the provider's limit) skips as before, no backup",
      R.ask_text("s", "u4", "sonnet") is None and len(CALLS) == 2)
R._TL.job = ""

print("repeat guard: the same prompt again and again (optional lanes only)")
setup("on", {})
G._REP["k"].clear(); G._REP["told"].clear()
ok4 = []
for k in range(4):
    rid, why = G.reserve("inner", "sonnet", purpose="kino_mind:abc")
    ok4.append(rid is not None)
    G.release(rid)
rid, why = G.reserve("inner", "sonnet", purpose="kino_mind:abc")
check("4 identical calls run, the 5th waits (%s)" % why, all(ok4) and rid is None and why.startswith("repeat guard"))
G.reserve("inner", "sonnet", purpose="kino_mind:abc")
check("one event line per looping caller", len([e for e in events() if e["ev"] == "repeat"]) == 1)
check("another prompt from the same engine runs", G.reserve("inner", "sonnet", purpose="kino_mind:def")[0] is not None)
for k in range(6):
    G.reserve("talk", "sonnet", purpose="kino_one:same")
check("a member's reply is never stopped by it", G.reserve("talk", "sonnet", purpose="kino_one:same")[0] is not None)
setup("shadow", {})
G._REP["k"].clear()
for k in range(5):
    rid, _ = G.reserve("desk", "sonnet", purpose="kino_post:p")
    G.release(rid)
row = json.loads(open(G._f("SHADOW_LOG")).read().splitlines()[-1])
check("shadow: the old guard lets the 5th run, the log says the new one would stop it (%s)" % row.get("wn"),
      rid is not None and row["old"] == 1 and row["new"] == 0 and "repeat guard" in row["wn"] and row["by"] == "old")

print("staged rollout: capacity_lanes")
LRN = {"24h": 200.0, "5h": 1000.0, "7d": 9000.0}
setup("on", LRN)
G._REP["k"].clear()
cfgj = json.load(open(G.CFG))
cfgj["capacity_lanes"] = ["inner"]
json.dump(cfgj, open(G.CFG, "w"))
spend(60.0, "kino_mind", ago_h=6)           # old: inner lane cap 12 passed and the engines' 60 reached; new (24 h 200): room
check("switch reads mode + lanes", G.capacity_switch() == ("on", ("inner",)))
check("capacity_on per lane", G.capacity_on("inner") and not G.capacity_on("desk") and not G.capacity_on())
rid, why = G.reserve("inner", "sonnet")
row = json.loads(open(G._f("SHADOW_LOG")).read().splitlines()[-1])
check("a lane in the list: the new ledgers decide (%s)" % why, rid is not None and row["by"] == "new" and row["old"] == 0 and row["new"] == 1)
G.release(rid)
rid, why = G.reserve("desk", "sonnet")
row = json.loads(open(G._f("SHADOW_LOG")).read().splitlines()[-1])
check("a lane outside it: the old guard decides, the new one is still logged (%s)" % why,
      rid is None and row["by"] == "old" and row["old"] == 0 and row["new"] == 1)
check("closed() follows the same split", not G.closed("inner") and G.closed("desk"))
cfgj["capacity_lanes"] = "all"
json.dump(cfgj, open(G.CFG, "w"))
check("'all' = every lane", G.capacity_switch()[1] is None and G.capacity_on())
cfgj["capacity_lanes"] = ["inner", "nonsense"]
json.dump(cfgj, open(G.CFG, "w"))
check("unknown lane names are ignored", G.capacity_switch()[1] == ("inner",))
cfgj["capacity_mode"] = "shadow"
json.dump(cfgj, open(G.CFG, "w"))
check("rollback: mode back to shadow takes effect at the very next call (no cache, no restart)", G.reserve("inner", "sonnet")[0] is None)
cfgj["capacity_mode"] = "off"
json.dump(cfgj, open(G.CFG, "w"))
nlog = len(open(G._f("SHADOW_LOG")).read().splitlines())
check("rollback to off: old guard, nothing new logged", G.reserve("inner", "sonnet")[0] is None and not G.capacity_on("inner")
      and len(open(G._f("SHADOW_LOG")).read().splitlines()) == nlog)

print("learning per provider (pure)")
rows = []
for k in range(4):
    te = NOW - (4 - k) * 86400
    rows += [{"t": te - 3600 * (i + 1) / 2.0, "m": "sonnet", "usd": 2.0} for i in range(5)]
    rows.append({"t": te, "m": "sonnet", "usd": 0, "err": "You've hit your 5-hour limit · resets 9pm (America/Chicago)"})
base5 = G._learn_from(rows, NOW)["5h"]
cx = [{"t": NOW - 3 * 86400 - 60 * i, "m": "codex", "usd": 0, "out": 10} for i in range(1, 31)]
cx += [{"t": NOW - 3 * 86400, "m": "codex", "usd": 0, "err": "empty: ERROR: You\u2019ve hit your usage limit."},
       {"t": NOW - 3 * 86400 + 600, "m": "codex", "usd": 0, "err": "empty: ERROR: You\u2019ve hit your usage limit."}]
cx += [{"t": NOW - 86400 - 60 * i, "m": "codex", "usd": 0, "out": 10} for i in range(1, 11)]
cx.append({"t": NOW - 86400, "m": "codex", "usd": 0, "err": "empty: ERROR: You\u2019ve hit your usage limit."})
Lp = G._learn_from(rows + cx, NOW)
pc = Lp["providers"]["codex"]
check("Codex: 2 episodes, its own level in calls (median of 30 and 10 = 20) (%s)" % pc,
      pc["episodes"] == 2 and pc["calls_24h_before_limit"] == 20 and pc["last_limit"][1] == "usage")
check("Codex's history leaves the plan's learned level alone", Lp["5h"] == base5 and Lp["providers"]["claude_plan"]["episodes"] == 4)

print("rollout health (read-only)")
setup("shadow", {})
G._REP["k"].clear()
spend(59.9, "kino_mind", ago_h=6)
G.reserve("inner", "sonnet")                 # old refuses, new allows
G.release(G.reserve("talk", "sonnet")[0])    # both allow
G.account({"t": time.time(), "m": "codex", "usd": 0, "src": "x", "err": codex_words(time.time() + 86400)})
before = sorted((f, os.path.getmtime(os.path.join(d, f))) for f in os.listdir(d))
Ro = G.rollout(24, learn=False)
check("per lane agreement and what the new ledgers would allow (%s)" % Ro["total"],
      Ro["total"]["n"] == 2 and Ro["lanes"]["inner"]["new_allows"] == 1 and Ro["lanes"]["talk"]["agree_pct"] == 100.0)
check("every provider's state is shown", Ro["providers"]["codex"]["limit_now"] and Ro["events"] and Ro["events"][0]["ev"] == "limit")
check("cash vs its hard cap", Ro["cash"]["cap"] == 2.0 and Ro["cash"]["used_24h"] == 0.0)
check("the rollout look writes nothing", sorted((f, os.path.getmtime(os.path.join(d, f))) for f in os.listdir(d)) == before)
import io, contextlib
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    G._print_rollout(Ro)
check("the printed form names the switch, lanes, providers and cash", all(x in buf.getvalue() for x in ("capacity switch", "inner", "codex", "cash")))
print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)
