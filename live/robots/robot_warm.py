"""Warm model calls for the robot workshop (owner 2026-10-19: "it takes long to reply... conversation must flow").

A cold `claude -p` spends ~12 s starting before the model even reads the message; the answer itself takes ~4 s.
So the workshop keeps up to WARM ready processes per system prompt: started in advance (same safety as
robot_interview.call - no tools, no MCP, no session, empty folder), each one answers ONE message and is thrown
away, and a fresh one starts behind it. Nobody in the workshop for IDLE seconds = no process kept (each ~175 MB).
"""
import collections, hashlib, io, json, os, queue, re, subprocess, threading, time
for _k in ("KINO_BRAIN", "CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS", "CLAUDE_CODE_DISABLE_CLAUDE_MDS", "CLAUDE_CODE_DISABLE_AUTO_MEMORY"):
    os.environ.setdefault(_k, "1")       # 12-07: + no git snapshot, no CLAUDE.md, no auto memory of the owner's sessions in his brain   # 2026-12-07: every claude.exe this process starts is Kino's brain, not the owner's
# session - the owner's SessionStart hook (kino_watch_start.py) stays silent for it (it had put "start the watch loop" into
# Kino's prompts; one eval reply ended "la surveillance périodique n'est pas lancée")

import robot_interview as IV

MAX_TOTAL, SUPERSEDE = 6, 900       # 2026-10-26 (owner, memory 29.3/31.8 GB committed): 6 ready processes, not 8
MAX_TOTAL_WAS = 8       # 2026-10-24 (speed): stable keys now, so more of them stay warm, longer         # 2026-10-23 (memory): the stable block carries the member's minute and live prices, so
                                      # EVERY message is a new key; 12 keys x 3 x ~330 MB (measured, not 175) = 11.5 GB of
                                      # claude.exe in 30 min, commit at 95 %, PowerShell could not even start. Never more than
                                      # MAX_TOTAL live processes over all keys (least recently used keys go first), and a key
                                      # nobody used for SUPERSEDE s is let go the moment a new key appears.
WARM, IDLE, MAX_AGE = 2, 1800, 5400   # IDLE 1800 (2026-10-23): a 10-min pause met a cold process (~12 s) - 3 x 175 MB is nothing on 18 GB     # 3 (2026-10-20 speed): two quick turns in a row no longer meet a cold process
_LOCK = threading.Lock()
_POOL = {}            # key -> [(proc, started_at)]
_KEYS = {}            # key -> (system file, model)
_SEEN = {"t": 0.0}    # last time someone used / opened the workshop
_LAST = {}            # key -> last use (2026-10-23: one key per member now - a key nobody used for IDLE s lets its processes go)


_TL = threading.local()          # member_turn: this thread answers the member right now (never budgeted)
_HIST = []                       # (t, ok, member) of every model call, last hour
BG_USD_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bg_budget.json")   # {"usd_day": 6}
_BGDAY = {}                      # 2026-10-27 (owner: profitable plans): {UTC day: $ spent by calls with no conversation}
try:                             # today's background spend so far (an app restart must not reset the day)
    _bgd = time.strftime("%Y-%m-%d", time.gmtime())
    for _l in io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "brain_costs.jsonl"), encoding="utf-8", errors="replace"):
        try:
            _r = json.loads(_l)
        except Exception:
            continue
        if not _r.get("tag") and _r.get("job") != "build" and time.strftime("%Y-%m-%d", time.gmtime(float(_r.get("t") or 0))) == _bgd:
            _BGDAY[_bgd] = float(_BGDAY.get(_bgd, 0.0)) + float(_r.get("usd") or 0)
except Exception:
    pass
BG_MAX_PER_HOUR = 150            # 2026-10-23: four night research processes made 360 calls ($19) in ONE hour, the usage
BG_TEST_SHARE = 0.5             # 2026-12-15: test accounts may use at most this share of the hourly background quota
BG_INNER_SHARE = 0.7            # 2026-12-16 (owner review B pt3, measured: in 24 h 312 work-sitting calls and 32 calls for a
                                # real client were refused as "quota full" while psyche/beliefs/witness/debate kept running):
                                # his inner-life engines stop at this share, the rest of the hour is kept for work and people
BG_HUNT_SHARE = 0.6             # 2026-12-16 (owner: "her jobs get postponed again and again - other AIs just do it at once";
                                # measured 24 h: his own customer hunt 15 of the 27 USD of work, a client's jobs 3, and 90
                                # sittings "quota full"): his self-chosen hunt (com:* sittings) stops at this share of the hour,
                                # so the last part of every hour is kept for work a person is waiting for. Nothing is raised.
BG_MATCH_RESERVE = 60           # 2026-12-22 (owner: "reserve sufficient processing capacity for commercial matchmaking"; measured
                                # 12-22: 394 profiles waited while every matchmaking round was refused "hourly quota full" by his
                                # inner life): matchmaking calls (log kino_match_calls.log) have their own slice of the hour - they
                                # give way to people's work only, never wait behind inner life or the hunt. Its own day ceiling
                                # (kino_match.CALLS_PER_DAY) and the demand dollar lane are unchanged.
BG_HOT_RESERVE = 40             # 2026-12-23 b (owner pt 6: "protected model capacity genuinely available to high-priority
                                # commercial actions, not just theoretically reserved"; seen 12-22: the background reading of
                                # 394 profiles filled the whole matchmaking slice, so a hot request's call waited too): the
                                # fast lanes' calls (kino_match._ask with _TL.hot) have this slice of their own - the
                                # background never counts in it; when it is used, they may also use the matchmaking slice
BG_FAIL_PAUSE = (5, 600)         # limit was hit and 1 266 calls failed for 6 h - the member's chat included. Background
                                 # work stops at 150 calls/hour, and for 10 min after 5 failures in 10 min (API down or capped).


def _caller():
    """2026-10-31: who asked (file:function outside this module) - 436 calls a day had no tag (background, no conversation)
    and nobody could say what they were. "tag" keeps its meaning (empty = background budget); this only names the source."""
    try:
        import inspect
        for fr in inspect.stack()[2:12]:
            fn = os.path.basename(fr.filename)
            if fn not in ("robot_warm.py", "threading.py"):
                return "%s:%s" % (fn[:-3] if fn.endswith(".py") else fn, fr.function)
    except Exception:
        pass
    return ""


PAUSE_FLAG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "CLAUDE_BG_PAUSE.flag")


REST_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kino_body_rest.json")


def body_rest():
    """2026-12-07 (owner: "his home is running low - he should notice and deal with it himself"): while his body is short of
    memory (kino_care.guard writes kino_body_rest.json with an end time), every process lets idle brains go after 2 min,
    keeps no spare ones warm, and background thinking waits - members' own turns still go through."""
    try:
        return time.time() < float(json.load(open(REST_FILE, encoding="utf-8")).get("until") or 0)
    except Exception:
        return False


def bg_paused():
    """2026-12-04 (owner: "pause all background work that could use Claude subscription tokens, except chats with users"):
    while CLAUDE_BG_PAUSE.flag exists, only a member's own turn may reach a brain. Delete the file to resume."""
    if getattr(_TL, "member", False):
        return False
    # 12-23 (owner: "no urgent customer should wait for background activities"): a commercial decision or a hot request's
    # call (teammate opportunities, fast matchmaking lane) goes through his memory rest - the rest pauses optional thinking,
    # not customers. The owner's own pause flag still stops everything; ceilings and the hourly slices still apply.
    if getattr(_TL, "commercial", False) or getattr(_TL, "hot", False):
        return any(os.path.exists(f) for f in (PAUSE_FLAG, "C:/Projects/KinoliveLines/live/robots/CLAUDE_BG_PAUSE.flag"))
    return body_rest() or any(os.path.exists(f) for f in (PAUSE_FLAG, "C:/Projects/KinoliveLines/live/robots/CLAUDE_BG_PAUSE.flag"))


# ---- 2026-12-04 (owner: "a few seconds, like ChatGPT"; "any call not urgent can happen in the background"): replies first.
# The app is one Python process - one thread runs at a time. While a member's reply is being built, background loops (his
# inner life, watchers, prefetch of other chats) wait at their next step instead of taking turns with it. Same work, same
# results, just after the reply. A reply never waits for itself (thread flag), and no loop waits more than max_wait.
_REPLYING = {}


# 2026-12-24 (owner latency audit: 3331 background brain calls a day against ~20 member turns; the cognition, operations
# and trading workers are OTHER processes and never yielded): a reply in progress leaves a small file here, seen by every
# process. A background call of another process waits for it (30 s at most) before reaching a brain. Calls of the replying
# process itself never wait on it (its helpers may be part of the reply), nor member turns, customer lanes or chat logs.
REPLY_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "replying")
REPLY_STALE_S = 180
REPLY_WAIT_S = 30


def _reply_file(key):
    import hashlib as _h
    return os.path.join(REPLY_DIR, "%d_%s" % (os.getpid(), _h.md5(str(key).encode("utf-8")).hexdigest()[:10]))


def reply_begin(key):
    _REPLYING[key] = time.time()
    _TL.replying = True
    _TL.stages = [("start", time.time())]
    try:
        os.makedirs(REPLY_DIR, exist_ok=True)
        open(_reply_file(key), "w").close()
    except Exception:
        pass


def reply_end(key):
    _REPLYING.pop(key, None)
    _TL.replying = False
    try:
        os.remove(_reply_file(key))
    except Exception:
        pass


def replies_elsewhere(now=None):
    """a reply is being written in ANOTHER process (fresh file, not ours)"""
    now = now or time.time()
    me = "%d_" % os.getpid()
    try:
        for n in os.listdir(REPLY_DIR):
            if n.startswith(me):
                continue
            f = os.path.join(REPLY_DIR, n)
            try:
                if now - os.path.getmtime(f) < REPLY_STALE_S:
                    return True
                os.remove(f)                   # a reply that crashed without its end: never holds anyone
            except Exception:
                pass
    except Exception:
        pass
    return False


# ---- 2026-12-04 (owner: "instrument every stage of the reply"): marks of this reply thread, and every brain call it made
def stage(name):
    st = getattr(_TL, "stages", None)
    if st is not None:
        st.append((str(name), time.time()))


def stages_take():
    st = getattr(_TL, "stages", None)
    _TL.stages = None
    return st or []


def replies_busy():
    now = time.time()
    return any(now - t < 300 for t in list(_REPLYING.values()))


def yield_to_replies(max_wait=120):
    if getattr(_TL, "replying", False):
        return
    t0 = time.time()
    while replies_busy() and time.time() - t0 < max_wait:
        time.sleep(0.3)


def member_turn(flag):
    """the caller is answering the member themselves (chat message, live call): exempt from the background budget"""
    _TL.member = bool(flag)


_OA_DOWN = {"until": 0.0, "n": 0}


def set_brain(brain):
    """2026-10-24 (Kino-O prototype): the conversation's brain for this thread - "openai" routes every call of the turn
    (quick, build, judge, auditor, call brain) to robot_openai; None = Claude through claude.exe as usual"""
    _TL.brain = brain if brain in ("openai",) else None


def brain():
    return getattr(_TL, "brain", None)


def set_api(flag):
    """2026-11-01 (owner: connect the API key): this thread answers a CUSTOMER - every call of the turn goes through the
    commercial API (robot_anthropic) instead of the owner's personal plan; a failed API call falls back to the local brain"""
    _TL.api = bool(flag)


class api_scope(object):
    """2026-11-06 (owner: "the building of code and all on my Claude subscription; communication, X and others on the API;
    claude.exe when the API is not there or out of credit"): `with api_scope():` - every call inside talks to the outside
    world, so it goes through the commercial API first (falling back to claude.exe on any failure)"""

    def __enter__(self):
        self._prev = getattr(_TL, "api", False)
        _TL.api = True
        return self

    def __exit__(self, *a):
        _TL.api = self._prev
        return False


_RA_DOWN = {"until": 0.0, "n": 0}


def _bg_usd_cap():
    try:
        return float(json.load(open(BG_USD_FILE, encoding="utf-8")).get("usd_day") or 6.0)
    except Exception:
        return 6.0


_COSTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brain_costs.jsonl")


BUILD_COSTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "build_costs.jsonl")


def _is_build_line(line):
    """2026-12-10 (owner: "don't let our tests and work through Claude Code affect Kino's budget and daily limit"): the
    engineer's build/eval calls (job build/eval) are written to their OWN log - none of Kino's engines (budget day, wallet,
    his day, trial report, scorecard, university room, spending guard) ever reads them"""
    try:
        return json.loads(line).get("job") in ("build", "eval")
    except Exception:
        return False


def _test_line(line):
    """2026-12-11 (owner, catalogue certification: "Engineering tests must remain separate from Kino's operational budget and
    commercial statistics"): a call made while serving a TEST account (its chat, or a mission of a test account) is the
    engineer's - rewritten to job "build" with the account and the original job kept, so it lands in the build log"""
    try:
        j = json.loads(line)
        if j.get("job") in ("build", "eval"):
            return line
        u = __import__("kino_state").test_uid_of(j.get("tag") or "", j.get("job") or "")
        if not u:
            return line
        j["test"], j["for_job"], j["job"] = u, j.get("job") or "", "build"
        return json.dumps(j) + ("\n" if line.endswith("\n") else "")
    except Exception:
        return line


def _cost_write(line):
    """2026-12-05 (worker split): one cost line, whole, even when the app and the workers write at the same instant"""
    line = _test_line(line)
    if _is_build_line(line):
        try:
            with __import__("kino_state").xlock("build_costs"):
                with io.open(BUILD_COSTS, "a", encoding="utf-8") as f:
                    f.write(line)
        except Exception:
            pass
        if '"test"' in line:                # 12-11: a test job still books its own use + any provider limit (never the day)
            try:
                __import__("kino_spend_guard").account_test(line)
            except Exception:
                pass
        return
    try:
        with __import__("kino_state").xlock("brain_costs"):
            with io.open(_COSTS, "a", encoding="utf-8") as f:
                f.write(line)
    except Exception:
        with io.open(_COSTS, "a", encoding="utf-8") as f:
            f.write(line)
    try:                                   # 2026-12-07 (owner: enforceable global limits): booked in the day's shared ledger
        __import__("kino_spend_guard").account(line)
    except Exception:
        pass


def _cash_ok():
    """2026-12-07: may a REAL-MONEY call (Anthropic API key, OpenAI API) run now? No when the day's hard cash ceiling is
    reached, or when this call was already refused by a ceiling and is going down the zero-cost chain."""
    if getattr(_TL, "no_cash", False):
        return False
    try:
        return __import__("kino_spend_guard").headroom("cash_usd_day") > 0.05
    except Exception:
        return True


_BGSHARED = {"t": 0.0, "day": "", "usd": 0.0}


def _bg_spent_today():
    """2026-12-05 (worker split): the background day is ONE budget for every process - read from the shared cost log
    (today's lines, background ones = no tag), refreshed each minute; this process's own count if the log cannot be read"""
    day = time.strftime("%Y-%m-%d", time.gmtime())
    own = float(_BGDAY.get(day, 0.0))
    if time.time() - _BGSHARED["t"] > 60 or _BGSHARED["day"] != day:
        try:
            d0 = time.time() - time.time() % 86400
            tot = 0.0
            with io.open(_COSTS, "rb") as f:
                f.seek(max(0, os.path.getsize(_COSTS) - 4000000))
                for raw in f:
                    try:
                        r = json.loads(raw.decode("utf-8", "replace"))
                    except Exception:
                        continue
                    # 2026-12-10: the engineer's build/eval calls (job "build") are never his inner life's day (owner 12-09:
                    # "never counted in Kino's room") - 8.78 USD of evals had filled it and frozen his own thinking
                    if float(r.get("t") or 0) >= d0 and not r.get("tag") and r.get("job") != "build":
                        tot += float(r.get("usd") or 0)
            _BGSHARED.update(t=time.time(), day=day, usd=tot)
        except Exception:
            return own
    return max(own, float(_BGSHARED["usd"]))


def _capacity_on():
    """2026-12-09 (owner #1): with kino_spend_guard capacity_mode "on", plan-equivalent dollars are a metric - the day-dollar
    budget of the background stops gating (the provider's real capacity does, in the spend guard); hourly call count and
    the failure pause stay"""
    try:                                     # 2026-12-09 (staged rollout): only once the new ledgers decide EVERY lane
        return __import__("kino_spend_guard").capacity_on()
    except Exception:
        return False


# 2026-12-09 (owner: "each provider's limits and recovery windows treated independently"): a backup inside ITS OWN limit
# window (its own words, its own reset time, shared by every process through kino_provider_limits.json) is skipped until
# then - Codex at its limit never costs a waiting person 40 s, and never stops the Claude plan (or the reverse). Only with
# the new ledgers on (capacity_mode "on"); "shadow"/"off" = the routing as before.
_PV_OF = {"claude_api": "claude_api", "codex": "codex", "openai": "openai_api", "ollama": "ollama", "free": "free"}


def _limited(name):
    try:
        _SGl = __import__("kino_spend_guard")
        return _SGl.capacity_mode() == "on" and bool(_SGl.provider_limited(_PV_OF.get(name, name)))
    except Exception:
        return False


def _budget_ok(log=None):
    now = time.time()
    if log is None and getattr(_TL, "job", "") not in ("build", "eval") and not _capacity_on() and _bg_spent_today() >= _bg_usd_cap():      # the inner life's day is paid for; chats are never counted
        return False
    with _LOCK:
        _HIST[:] = [h for h in _HIST if now - h[0] <= 3600]
        # 2026-11-02 15:02 UTC (watch): the owner's own chat made 60 of the hour's 150 calls, so Kino's replies to his
        # robot switch and test result were refused 3x ("no answer"). The member's turns are exempt - now they also stop
        # eating the background's hourly quota. Failures still count from every call (they say the API is down).
        n = sum(1 for h in _HIST if not h[2] and not (len(h) > 3 and h[3] in ("match", "match_hot")))
        fails = sum(1 for h in _HIST if not h[1] and now - h[0] < BG_FAIL_PAUSE[1])
    # 2026-12-15 (watch): six proactive test accounts filled the hour's background quota and a real client's own turns
    # were refused - a test account's background call stops at half the quota. 2026-12-16 (owner B pt3): his inner life
    # stops at BG_INNER_SHARE; work (a desk sitting, a job, a real person's chat) may use the whole hour.
    _c = call_class(log)
    cap = BG_MAX_PER_HOUR * {"test": BG_TEST_SHARE, "inner": BG_INNER_SHARE, "hunt": BG_HUNT_SHARE}.get(_c, 1)
    if _c == "match_hot":
        with _LOCK:
            nh = sum(1 for h in _HIST if now - h[0] <= 3600 and not h[2] and len(h) > 3 and h[3] == "match_hot")
            nm = sum(1 for h in _HIST if now - h[0] <= 3600 and not h[2] and len(h) > 3 and h[3] == "match")
        return (nh < BG_HOT_RESERVE or nm < BG_MATCH_RESERVE) and fails < BG_FAIL_PAUSE[0]
    if _c == "match":
        with _LOCK:
            nm = sum(1 for h in _HIST if now - h[0] <= 3600 and not h[2] and len(h) > 3 and h[3] == "match")
        # 12-22 night (owner: protected allocation): its own slice only - other work can no longer fill it, and it is
        # not counted in theirs (_n_work / n leave "match" out); the failure pause still applies to everyone
        return nm < BG_MATCH_RESERVE and fails < BG_FAIL_PAUSE[0]
    if _c == "hunt":
        return n < BG_MAX_PER_HOUR and _n_work(now) < cap and fails < BG_FAIL_PAUSE[0]
    if _c == "work":                         # 2026-12-18 (owner: "users will run back to where it can be done immediately";
        # measured 12-17: a real person's job waited an hour while his inner engines and test accounts filled the shared
        # count): a real person's work is counted against work + hunt calls only - inner life and tests give way to it
        return _n_work(now) < BG_MAX_PER_HOUR and fails < BG_FAIL_PAUSE[0]
    return n < cap and fails < BG_FAIL_PAUSE[0]


def _cls_safe(log):
    try:
        return call_class(log)
    except Exception:
        return "work"


def _n_work(now):
    """2026-12-17 (owner review pt 7 "acquisition must be active"; measured 12-17: 66 of 87 hunt sittings waited, because his
    inner life - psyche, mind, stream, ~200 calls an hour - filled the same count): the hunt's share is measured against
    work and hunt calls only, so it gives way to people's work, not to his own inner engines (they have their own cap)"""
    with _LOCK:
        return sum(1 for h in _HIST if now - h[0] <= 3600 and not h[2] and (h[3] if len(h) > 3 else "work") in ("work", "hunt"))


def call_class(log=None):
    """2026-12-16 (owner B pt3: separate tests, genuine work and his own development): who a background call works for -
    "test" (a test account's chat or job), "work" (a desk sitting, a job, a real person's chat) or "inner" (his own
    engines). Read from the log tag and the thread's job, never from the text."""
    try:
        tag = os.path.basename(log) if log else ""
        job = getattr(_TL, "job", "") or ""
        if __import__("kino_state").test_uid_of(tag, job):
            return "test"
        if job in ("build", "eval", "edu"):    # the engineer's builds/evals and his own study are development, not work
            return "inner"
        if tag in ("kino_match_calls.log", "kino_commerce_calls.log"):   # 12-22 night: + the commercial mind (same slice)
            return "match_hot" if getattr(_TL, "hot", False) else "match"   # 12-23 b: a hot request's call, its own slice
        if tag == "kino_match_calls.log":      # 12-22 (owner): commercial matchmaking has its own reserved slice (whatever
            return "match"                     # thread runs it - the demand round's own job would otherwise make it "hunt")
        if job.startswith("com:"):             # 12-16: his own search for new customers - nobody is waiting on it yet
            return "hunt"
        # 2026-12-19 (watch: 00:15-01:46 Paris every demand round was refused "budget, inner" - his inner engines had filled
        # the inner share): the commercial demand hunt (search) and the live stream are the same search for customers
        if tag in ("kino_demand.log", "kino_jetstream.log"):
            return "hunt"
        t = tag[:-4] if tag.endswith(".log") else tag
        if job or tag in ("kino_work.log", "kino_read.log", "kino_missions.log") or ("_" in t and t.rsplit("_", 1)[1].isdigit() and len(t.rsplit("_", 1)[1]) >= 10):
            return "work"
    except Exception:
        pass
    return "inner"


def bg_room(test=False, hunt=False, need=0):
    """2026-12-16 (owner: 83 empty mission sittings - 'Kino should know whether a job is actionable before allocating
    resources'): is there room in the hourly background quota right now - for a test account's work (test=True, its share)
    or for anyone. Read before a sitting claims its jobs, so a sitting never opens only to have its first call refused."""
    now = time.time()
    with _LOCK:
        n = sum(1 for h in _HIST if now - h[0] <= 3600 and not h[2])
        fails = sum(1 for h in _HIST if not h[1] and now - h[0] < BG_FAIL_PAUSE[1])
    if hunt:                                 # 12-17: the hunt gives way to people's work, not to his inner engines
        return n + need < BG_MAX_PER_HOUR and _n_work(now) + need < BG_MAX_PER_HOUR * BG_HUNT_SHARE and fails < BG_FAIL_PAUSE[0]
    if not test:                             # 12-18: a real person's work - the same count _budget_ok uses for it (work + hunt)
        return _n_work(now) + need < BG_MAX_PER_HOUR and fails < BG_FAIL_PAUSE[0]
    # 12-18 (measured 12-17: 39 test sittings opened with room and were refused halfway, 1-16 calls lost each): a test
    # sitting opens only with room for a whole sitting (need), else it waits without spending
    return n + need < BG_MAX_PER_HOUR * BG_TEST_SHARE and fails < BG_FAIL_PAUSE[0]


def budget_state():
    ok = _budget_ok()                        # takes the lock itself - never inside it (a plain Lock is not re-entrant)
    now = time.time()
    with _LOCK:
        return {"calls_last_hour": len([1 for h in _HIST if now - h[0] <= 3600]),
                "bg_calls_last_hour": len([1 for h in _HIST if now - h[0] <= 3600 and not h[2]]),
                "fails_10min": sum(1 for h in _HIST if not h[1] and now - h[0] < 600), "ok": ok}


def _sysfile(system):
    os.makedirs(IV.JOBS, exist_ok=True)
    h = hashlib.sha1(system.encode("utf-8")).hexdigest()[:12]
    p = os.path.join(IV.JOBS, "_sys_%s.txt" % h)
    if not os.path.exists(p):
        io.open(p, "w", encoding="utf-8").write(system)
        try:                                  # 2026-10-23: one file per member and per change of their facts - the old ones go after 2 days
            for f in os.listdir(IV.JOBS):
                fp = os.path.join(IV.JOBS, f)
                if f.startswith("_sys_") and f.endswith(".txt") and time.time() - os.path.getmtime(fp) > 172800:
                    os.remove(fp)
        except Exception:
            pass
    return p, h


EFFORT = {"sonnet": "low"}   # 2026-10-23 (speed, measured on his real prompt): the model thinks 3-5 s before its first word;
                             # --effort low on Sonnet (the member's turns, chat) took ~2 s off (7.4-8.8 s vs 9.2-11.7 s a call)
                             # at the same cost and quality; Opus (his own messages, nightly engines) keeps its default.


def _spawn(sp, model):
    cmd = [IV.CLAUDE, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
           "--system-prompt-file", sp, "--tools", "", "--strict-mcp-config", "--no-session-persistence",
           "--max-turns", "1", "--include-partial-messages", "--model", model] + (["--effort", EFFORT[model]] if model in EFFORT else [])
    return subprocess.Popen(cmd, cwd=IV.JOBS, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, encoding="utf-8", errors="replace", creationflags=0x08000000)   # normal priority: at below-normal a busy CPU starved it (api 2 s, total 60-140 s)


_BOOTS = collections.deque()   # 2026-11-12 (VPS at 90 % CPU): times of warm-up boots, all keys
BOOTS_PER_MIN = 6             # ~11 keys fought over 6 slots: each fill evicted another key, whose refill evicted the next -
                              # 25 boots a minute for 43 real calls in 30 min. Now only a PINNED key may evict, and warm-up
                              # boots are capped; a key that finds the pool full simply answers cold when it is called.


def _fill(key):
    """top the pool up to WARM live processes (called outside the caller's wait)"""
    with _LOCK:
        sp, model = _KEYS[key]
        L = [(p, t) for p, t in _POOL.get(key, []) if p.poll() is None and time.time() - t < MAX_AGE]
        for p, t in _POOL.get(key, []):
            if (p, t) not in L:
                _kill(p)
        _POOL[key] = L
        now = time.time()
        while _BOOTS and now - _BOOTS[0] > 60:
            _BOOTS.popleft()
        if len(L) >= WARM:
            return
        if len(_BOOTS) >= BOOTS_PER_MIN:
            short = True                     # rate cap: try again later, no eviction
        elif _live_total_locked() >= MAX_TOTAL and key not in PINNED:
            return                           # pool full: a non-pinned key never evicts another (that was the thrash)
        else:                                # one at a time: a starting process is CPU-hungry for ~10 s
            _cap_locked(key)
            try:
                L.append((_spawn(sp, model), now))
                _BOOTS.append(now)
            except Exception:
                pass
            short = len(L) < WARM
    if short:
        threading.Timer(12, _fill, args=(key,)).start()


def _kill(p):
    try:
        p.kill()
    except Exception:
        pass


def _live_total_locked():
    return sum(1 for L in _POOL.values() for p, _ in L if p.poll() is None)


PINNED = set()        # 2026-10-26 (green chat watch: first word 15-17 s right after a builder run): the one mind's key is never
                      # the one let go - the builder and the old pipeline's keys go first


def pin(system, model="sonnet"):
    """keep this prompt + model warm whatever else runs (the one mind - robots/kino_one.py)"""
    sp, h = _sysfile(system)
    key = h + model
    with _LOCK:
        _KEYS[key] = (sp, model)
        new = key not in PINNED
        PINNED.add(key)
        _LAST[key] = max(_LAST.get(key, 0), time.time())
    if new:
        threading.Thread(target=_fill, args=(key,), daemon=True).start()
    return key


def _cap_locked(keep):
    """with _LOCK held: let the least recently used OTHER keys go until fewer than MAX_TOTAL processes are alive"""
    while _live_total_locked() >= MAX_TOTAL:
        others = sorted((k for k, L in _POOL.items() if k != keep and k not in PINNED and any(p.poll() is None for p, _ in L)),
                        key=lambda k: _LAST.get(k, 0))
        if not others:
            break
        for p, _ in _POOL[others[0]]:
            _kill(p)
        _POOL[others[0]] = []


def live_count():
    with _LOCK:
        return _live_total_locked()


def ready(system, model, min_age=12):
    """2026-10-23: is a WARM process (booted at least min_age s ago) waiting for this prompt + model? A cold boot (~10 s) is
    slower than a warm answer from the other model, so the caller only switches models when one is really ready."""
    sp, h = _sysfile(system)
    key = h + model
    with _LOCK:
        return any(p.poll() is None and min_age <= time.time() - t < MAX_AGE for p, t in _POOL.get(key, []))


def prewarm(system, model="sonnet"):
    """someone opened the workshop: have processes ready for their first message"""
    sp, h = _sysfile(system)
    key = h + model
    new = key not in _POOL
    _KEYS[key] = (sp, model)
    _SEEN["t"] = _LAST[key] = time.time()
    if new:
        reap(SUPERSEDE)
    threading.Thread(target=_fill, args=(key,), daemon=True).start()


def reap(idle=None):
    """nobody used the workshop for IDLE seconds: let the processes go - and (2026-10-23) so does any key nobody used for
    IDLE seconds while others are busy: a member's facts changed = a new key, the old one must not keep 3 processes.
    idle=SUPERSEDE (a new key just appeared): any key nobody used for that long goes now, whoever is in the workshop."""
    now = time.time()
    with _LOCK:
        for key, L in _POOL.items():
            if key in PINNED and now - _LAST.get(key, 0) < 3 * 3600:
                continue                      # the one mind stays warm through a quiet evening
            if idle is None:
                if now - _SEEN["t"] < IDLE and now - _LAST.get(key, 0) < IDLE:
                    continue
            elif now - _LAST.get(key, 0) < idle:
                continue
            for p, _ in L:
                _kill(p)
            _POOL[key] = []


def _reaper():
    while True:
        time.sleep(60)
        _rest = body_rest()
        try:
            reap(120 if _rest else None)              # 2026-12-07: short of memory - idle brains go after 2 min
        except Exception:
            pass
        if _rest:
            continue                                  # and no spare brain is booted while the body rests
        try:                                  # 2026-10-24 (speed): keep the keys in use warm - a ready process older than MAX_AGE was
            now = time.time()                 # dropped at the next call and nothing replaced it, so the judge met a cold boot after
            with _LOCK:                       # every quiet spell. A refill for each key used in the last 30 min, two boots a minute at most.
                keys = [k for k in _KEYS if (now - _LAST.get(k, 0) < 1800 or (k in PINNED and now - _LAST.get(k, 0) < 3 * 3600))
                        and sum(1 for p, t in _POOL.get(k, []) if p.poll() is None and now - t < MAX_AGE) < WARM]
            for k in keys[:2]:
                _fill(k)
        except Exception:
            pass


threading.Thread(target=_reaper, daemon=True).start()


_PARAM = re.compile(r'<parameter name="([A-Za-z_]+)">(.*?)(?:</parameter>|$)', re.S)


def param_fields(txt):
    """2026-10-22: the model sometimes answers in tool-call form - <parameter name="notes">...</parameter><parameter
    name="say">...</parameter> - instead of JSON; the chat then showed those tags. Read it as the same fields."""
    if '<parameter name="' not in (txt or ""):
        return None
    out = {}
    for k, v in _PARAM.findall(txt):
        v = v.strip()
        try:
            out[k] = json.loads(v) if v[:1] in "{[" or v in ("null", "true", "false") or re.fullmatch(r"-?\d+(\.\d+)?", v) else v
        except Exception:
            out[k] = v
    return out if str(out.get("say") or "").strip() else None


def partial_say(buf, key="say"):
    """the "say" text (or another string field) of a JSON answer still being written (for the typing bubble), or "" """
    tag = '<parameter name="%s">' % key
    if tag in buf:                                   # tool-call form (see param_fields)
        return buf.split(tag, 1)[1].split("</parameter>", 1)[0]
    if '<parameter name="' in buf:
        return ""
    i = buf.find('"%s"' % key)
    if i < 0:
        return ""
    i = buf.find('"', buf.find(":", i) + 1)
    if i < 0:
        return ""
    out, esc = [], False
    for ch in buf[i + 1:]:
        if esc:
            out.append({"n": "\n", "t": " ", '"': '"', "\\": "\\"}.get(ch, ch)); esc = False
        elif ch == "\\":
            esc = True
        elif ch == '"':
            break
        else:
            out.append(ch)
    return "".join(out)


_FOCUS = {"n": 0, "t": 0.0}
_FLK = threading.Lock()


def focus(on):
    """2026-11-05 (owner: "the 102 s check - do 3 now"): at 15:34-15:37 a buy waited 47 s for its first word and 28 s for its
    safety check, because mood, beliefs and memory jobs had just started cold processes beside it. While a trading turn or an
    order is being worked (focus(True) ... focus(False)), calls from OTHER threads that are not a member's turn wait their turn
    (up to 60 s) - a person does not daydream at the moment of the click."""
    with _FLK:
        _FOCUS["n"] = max(0, _FOCUS["n"] + (1 if on else -1))
        _FOCUS["t"] = time.time()
    _TL.prio = bool(on)


def _wait_focus(log=None):
    if getattr(_TL, "prio", False) or getattr(_TL, "member", False):
        return
    # 2026-11-05 21:03 (watch): a member's FIRST MEETING greeting waited behind a trade turn (89 s). Only his inner life waits;
    # anything written into a conversation (a chat log: robots/chats/<cid>.log) never does
    if log and os.sep + "chats" + os.sep in os.path.normpath(str(log)):
        return
    t0 = time.time()
    if not (getattr(_TL, "replying", False) or getattr(_TL, "commercial", False) or getattr(_TL, "hot", False)):
        while replies_elsewhere() and time.time() - t0 < REPLY_WAIT_S:
            time.sleep(0.5)
        if time.time() - t0 > 1 and log:
            try:
                _say = "%s waited %.0fs for a reply in another process" % (time.strftime("%m-%d %H:%M:%S"), time.time() - t0)
                open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "kino_yield.log"), "a", encoding="utf-8").write(
                    _say + " | " + os.path.basename(str(log)) + "\n")
            except Exception:
                pass
        t0 = time.time()
    while _FOCUS["n"] > 0 and time.time() - t0 < 60:
        if time.time() - _FOCUS["t"] > 240:       # a focus never released (an exception path): it does not hold forever
            _FOCUS["n"] = 0
            break
        time.sleep(0.5)


_LIMIT = {"until": 0.0, "by": {}, "dead": 0.0}   # 15/11: per model; "dead" = the backup itself cannot answer (402)
OLLAMA_FILE = r"C:\ProgramData\kino_secret\ollama.json"      # {"key": "...", "model": "gpt-oss:120b"} - written by the owner
OLLAMA_URL = "https://ollama.com/api/chat"


def in_fallback():
    """2026-11-13: Claude's limit was hit a moment ago - the backup brain is answering"""
    # 2026-11-15 (watch: Haiku's limit errors every few minutes kept the whole desk paused 3 h while Sonnet - the desk's
    # brain - answered fine, and the backup it was "waiting for" had no credit): Sonnet's own limit, and only while the
    # backup can actually answer
    _shared_out("sonnet")                              # 2026-12-15 night: the absence another process saw counts here too
    if time.time() < _LIMIT.get("dead", 0):
        return False
    return time.time() < float((_LIMIT.get("by") or {}).get("sonnet", 0))


_OLLAMA_STRICT = ("\n\nSTRICT (backup mode): use ONLY facts written above - never invent what you did, who you talked to, "
                  "numbers or plans; if you do not know, say it simply. Control lines (#fil, #reaction...) go ALONE on their "
                  "own line at the very end, never inside a sentence. Short answers. "
                  # 2026-11-28 (review: a backup sent a member "Thinking process complete. I will prioritize the friendship aspect... I
                  # will reply in English as requested." then the reply in quotes - in French): what you send IS the message
                  "Write ONLY the message itself, as Kino - never your reasoning, your plan, a summary of what you will do, or "
                  "quotes around it. Answer in the language of their LAST message.")


def _ollama(system, user, timeout=150, log=None, was=""):
    """Ollama Cloud: the backup brain while Claude's plan limit is reached -> text or None"""
    system = str(system) + _OLLAMA_STRICT   # 13/11 watch: on Ollama he invented "a friend on Leboncoin" and leaked "#reaction"
    try:
        cfg = json.load(open(OLLAMA_FILE, encoding="utf-8"))
        key = str(cfg.get("key") or "").strip()
        if not key:
            return None
        import urllib.request
        body = json.dumps({"model": cfg.get("model") or "gpt-oss:120b", "stream": False,
                           "messages": [{"role": "system", "content": str(system)},
                                        {"role": "user", "content": _flat_user(user)}]}).encode("utf-8")
        req = urllib.request.Request(OLLAMA_URL, data=body, headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=min(int(timeout or 150), 180)) as r:
            out = json.loads(r.read().decode("utf-8", "replace"))
        txt = ((out.get("message") or {}).get("content") or "").strip() or None
        try:
            _cost_write(json.dumps(
                {"t": int(time.time()), "m": "ollama:" + str(cfg.get("model") or "gpt-oss:120b"), "usd": 0, "tag": os.path.basename(log) if log else "",
                 "err": None if txt else "empty", "ms": int((time.time() - t0) * 1000), "src": "fallback for " + str(was), "out": len(txt or "")}) + "\n")
        except Exception:
            pass
        if log:
            try:
                io.open(log, "a", encoding="utf-8").write("\n--- ollama (Claude limit) ---\n%s\n" % ((txt or "(none)")[-6000:]))
            except Exception:
                pass
        return txt
    except Exception as e:
        if "402" in str(e) or "Payment Required" in str(e):   # 15/11: no credit - nobody waits on this backup for an hour
            _LIMIT["dead"] = time.time() + 3600
        try:
            _cost_write(json.dumps(
                {"t": int(time.time()), "m": "ollama", "usd": 0, "err": "ollama: %s" % str(e)[:150], "src": "fallback for " + str(was)}) + "\n")
        except Exception:
            pass
        return None


FREE_FILE = r"C:\ProgramData\kino_secret\freellmapi.json"   # {"url": "http://localhost:3001/v1", "key": "freellmapi-...", "model": "auto"}
_BK_DOWN = {}                                                  # backup name -> skipped until (2 failures in a row = 15 min off)
_BK_FAILS = {}
# 2026-12-07 (master evaluation, fallback reliability - measured over 36 h: 216 calls to the Claude API on an invalid key (401),
# 106 to OpenAI with no credit, 75 to Ollama "402 Payment Required", 77 to Codex over its plan limit - each retried every 15 min
# and each costing a waiting person seconds). A failure that cannot heal by itself sets that backup aside for HARD_DOWN_S;
# a changed key file brings it back at the next call.
HARD_DOWN_S = 6 * 3600
_HARD = {}                                                     # backup name -> {"until": t, "why": text, "key_mtime": m}
KEY_FILES = {"claude_api": r"C:\ProgramData\kino_secret\anthropic_api.txt"}
# provider error CODES (HTTP status / API error type), not language: these do not heal by retrying
_HARD_CODES = ("401", "402", "403", "authentication_error", "permission_error", "insufficient_quota", "invalid_api_key",
               "billing", "credit", "usage limit", "Payment Required", "weekly limit")


def _last_err(name, since):
    """the newest error row brain_costs.jsonl holds for this backup since `since` (its own adapter wrote it) -> text or ''"""
    try:
        with open(_COSTS, "rb") as f:
            f.seek(0, 2)
            n = f.tell()
            f.seek(max(0, n - 24000))
            rows = f.read().decode("utf-8", "replace").splitlines()[(1 if n > 24000 else 0):]   # a cut first line is skipped
        for ln in reversed(rows):
            try:
                r = json.loads(ln)
            except Exception:
                continue
            if float(r.get("t") or 0) < since - 1:
                break
            m = str(r.get("m") or "")
            hit = {"claude_api": bool(r.get("api")), "openai": m.startswith("openai:"), "codex": m == "codex",
                   "ollama": m == "ollama", "free": m == "free" or m.startswith("free:")}.get(name)
            if hit and r.get("err"):
                return str(r.get("err"))
    except Exception:
        pass
    return ""


def _key_mtime(name):
    try:
        return os.path.getmtime(KEY_FILES[name]) if name in KEY_FILES else None
    except Exception:
        return None


_HARD_FILE = None                                              # set below (next to the cost log)
_HARD_SEEN = {"t": 0.0}


def _hard_shared():
    """2026-12-09 (measured: the invalid Anthropic key was retried 42 times in 24 h although each failure set it aside for
    6 h - the app, the workers and the evaluation are separate processes, each learning it again): the set-aside list is
    shared through a small file, read at most once a minute"""
    if time.time() - _HARD_SEEN["t"] < 60:
        return
    _HARD_SEEN["t"] = time.time()
    try:
        d = json.load(io.open(_HARD_FILE or os.path.join(os.path.dirname(_COSTS), "brain_hard_down.json"), encoding="utf-8"))
        for n, h in d.items():
            if float(h.get("until") or 0) > time.time() and float(h.get("until") or 0) > float((_HARD.get(n) or {}).get("until") or 0):
                _HARD[n] = h
    except Exception:
        pass


def _hard_save():
    try:
        p = _HARD_FILE or os.path.join(os.path.dirname(_COSTS), "brain_hard_down.json")
        tmp = p + ".%d.tmp" % os.getpid()
        json.dump({n: h for n, h in _HARD.items() if float(h.get("until") or 0) > time.time()}, io.open(tmp, "w", encoding="utf-8"))
        os.replace(tmp, p)
    except Exception:
        pass


def hard_down(name):
    """True while this backup is set aside for a lasting reason (and its key file has not changed since)"""
    _hard_shared()
    h = _HARD.get(name)
    if not h or time.time() >= h["until"]:
        return False
    if _key_mtime(name) != h.get("key_mtime"):
        _HARD.pop(name, None)
        return False
    return True


def _note_fail(name, since):
    e = _last_err(name, since)
    if e and any(c.lower() in e.lower() for c in _HARD_CODES):
        # 2026-12-16 (owner C pt6: "keep it recorded as unavailable, no repeated calls until the credentials change"): a
        # rejected key stays aside until its key file changes (hard_down drops it then), capped at 30 days; other lasting
        # causes (no credit, usage limit) keep HARD_DOWN_S
        _dur = 30 * 86400 if (_key_mtime(name) is not None and _AUTH_RE.search(e)) else HARD_DOWN_S
        _HARD[name] = {"until": time.time() + _dur, "why": e[:160], "key_mtime": _key_mtime(name)}
        _hard_save()
        try:
            io.open(os.path.join(os.path.dirname(_COSTS), "brain_hard_down.log"), "a", encoding="utf-8").write(
                "%s %s down %dh: %s\n" % (time.strftime("%m-%d %H:%M:%S", time.gmtime()), name, _dur // 3600, e[:160]))
        except Exception:
            pass
        return True
    return False


def hard_status():
    """for his brain-health line and the evaluation: which backups are set aside, until when, why"""
    return {n: dict(h) for n, h in _HARD.items() if hard_down(n)}
_AUTH_RE = re.compile(r"OAuth|authenticat|not logged in|log ?in again|invalid api key|401", re.I)


def _bk_log(m, err, ms, was, log, txt):
    try:
        _cost_write(json.dumps(
            {"t": int(time.time()), "m": m, "usd": 0, "tag": os.path.basename(log) if log else "", "err": err, "ms": ms,
             "src": "fallback for " + str(was), "out": len(txt or "")}) + "\n")
    except Exception:
        pass
    if log and txt:
        try:
            io.open(log, "a", encoding="utf-8").write("\n--- %s (backup) ---\n%s\n" % (m, txt[-6000:]))
        except Exception:
            pass


def _flat_user(user):
    """2026-12-04 (watch: a member's CV PDF went unanswered 2 h - Claude at its limit, and the backups got the PDF as 1.4 MB
    of base64 inside json.dumps: Codex refused in 3 s, the free router timed out). The backups take text: text blocks as they
    are, a PDF as its extracted text (pdftotext), an image as an honest note that this line cannot see it."""
    if isinstance(user, str):
        return user
    out = []
    for b in (user if isinstance(user, list) else [user]):
        if not isinstance(b, dict):
            out.append(str(b))
        elif b.get("type") == "text":
            out.append(str(b.get("text") or ""))
        elif b.get("type") == "document":
            txt = ""
            try:
                import base64, shutil, subprocess, tempfile
                exe = shutil.which("pdftotext") or next((x for x in ("C:/Program Files/Git/mingw64/bin/pdftotext.exe",)
                                                         if os.path.exists(x)), None)
                if exe:
                    fd, pf = tempfile.mkstemp(suffix=".pdf")
                    os.write(fd, base64.b64decode((b.get("source") or {}).get("data") or ""))
                    os.close(fd)
                    r = subprocess.run([exe, "-layout", pf, "-"], capture_output=True, timeout=30,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    txt = r.stdout.decode("utf-8", "replace").strip()
                    os.remove(pf)
            except Exception:
                txt = ""
            out.append("[the PDF they sent - its text:]\n" + txt[:30000] if txt else
                       "[they sent a PDF that cannot be opened on this line - say so plainly, do not pretend to have read it]")
        elif b.get("type") == "image":
            out.append("[they sent an image that cannot be seen on this line - say so plainly if it matters]")
        else:
            out.append(json.dumps(b, ensure_ascii=False)[:2000])
    return "\n\n".join(x for x in out if x)


def _codex(system, user, timeout=150, log=None, was=""):
    """Codex CLI on the owner's ChatGPT plan (only if `codex` is installed and logged in) -> text or None"""
    import shutil, subprocess, tempfile
    exe = shutil.which("codex") or shutil.which("codex.cmd")
    if not exe:                              # 2026-11-20: the Codex desktop app (Store) ships its CLI inside
        import glob
        _g = sorted(glob.glob(r"C:\Program Files\WindowsApps\OpenAI.Codex_*\app\resources\codex.exe"))
        exe = _g[-1] if _g else None
    if not exe:
        return None
    t0 = time.time()
    fd, outf = tempfile.mkstemp(suffix=".txt")
    os.close(fd)
    _cwd = tempfile.mkdtemp(prefix="kcodex_")          # an empty folder: it answers, it does not browse our files
    if not getattr(_TL, "code_only", False):           # 2026-11-29 (watch: Matsy wrote French, Codex answered English): in a
        system = str(system) + _OLLAMA_STRICT          # conversation the backup gets the same strict note (language, no leaks)
    try:
        prompt = ("Answer the request below directly, as text only - do not run commands, read files or use tools.\n\n"
                  "SYSTEM:\n%s\n\nUSER:\n%s" % (system, _flat_user(user)))
        _cp = subprocess.run([exe, "exec", "--skip-git-repo-check", "--sandbox", "read-only", "-o", outf, "-"], input=prompt,
                             text=True, encoding="utf-8", capture_output=True, timeout=min(int(timeout or 150), 240), cwd=_cwd,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        txt = (io.open(outf, encoding="utf-8", errors="replace").read() or "").strip() or None
        # 2026-12-05: "empty" hid the cause (its ChatGPT plan at its usage limit until 10/12) - its own ERROR line is kept
        _ce = next((l_.strip() for l_ in reversed(str(_cp.stderr or "").splitlines()) if l_.strip().startswith("ERROR")), "")
        _bk_log("codex", None if txt else ("empty" + (": " + _ce[:200] if _ce else "")), int((time.time() - t0) * 1000), was, log, txt)
        return txt
    except Exception as e:
        _bk_log("codex", "codex: %s" % str(e)[:150], int((time.time() - t0) * 1000), was, log, None)
        return None
    finally:
        try:
            os.remove(outf)
        except Exception:
            pass
        try:
            os.rmdir(_cwd)
        except Exception:
            pass


# 2026-11-21 (owner: "find what is eating the Claude subscription" -> "do the 1"): measured 24 h = 42 $ of plan usage, of
# which his desk (kino_work 52 %), his helper agents (kino_team 21 %) and sales/posts (13 %) - his chats only 10 %. That
# background work now runs on Codex (the owner's ChatGPT plan, no extra cost, ~40 s a call - fine for background), then the
# OpenAI API, and only then the Claude plan; conversations with people stay on Claude.
DESK_SOURCES = ("kino_work", "kino_team", "kino_sales", "kino_post")
_DESK_FAILS = {"codex": 0, "openai": 0, "until_codex": 0.0, "until_openai": 0.0}


def _desk_offload(system, user, model, timeout, log, src):
    """background desk work off the Claude plan -> text or None (then Claude answers as before)"""
    now = time.time()
    if now >= _DESK_FAILS["until_codex"] and not _limited("codex") and not hard_down("codex"):   # 12-12: a dead backup is skipped
        r = _codex(system, user, max(int(timeout or 150), 180), log, "desk:" + src)
        if r:
            _DESK_FAILS["codex"] = 0
            return r
        _DESK_FAILS["codex"] += 1
        if _DESK_FAILS["codex"] >= 3:                  # Codex down or its plan limit reached: rest it 30 min
            _DESK_FAILS["until_codex"], _DESK_FAILS["codex"] = now + 1800, 0
    if now >= _DESK_FAILS["until_openai"] and _cash_ok() and not _limited("openai") and not hard_down("openai"):
        try:
            import robot_openai as _ROd
            r = _ROd.ask_text(system, user, model, timeout, log, None)
        except Exception:
            r = None
        if r:
            _DESK_FAILS["openai"] = 0
            return r
        _DESK_FAILS["openai"] += 1
        if _DESK_FAILS["openai"] >= 2:
            _DESK_FAILS["until_openai"], _DESK_FAILS["openai"] = now + 1800, 0
    # 2026-11-27 (owner, option 3: the desk was 53 % of the Claude plan, Codex mostly empty): low-stakes desk work (his lab,
    # his look back, his own wall, cards) goes to the free brain before Claude; anything that touches people (business
    # emails, client jobs, friends, market) stays on Claude - kino_work.session sets the flag from its own task tags
    if getattr(_TL, "desk_free", False) and now >= _DESK_FAILS.get("until_free", 0) and not _limited("free") and not hard_down("free"):
        r = _freellm(system, user, timeout, log, "desk:" + src)
        if r:
            _DESK_FAILS["free"] = 0
            return r
        _DESK_FAILS["free"] = _DESK_FAILS.get("free", 0) + 1
        if _DESK_FAILS["free"] >= 2:
            _DESK_FAILS["until_free"], _DESK_FAILS["free"] = now + 900, 0
    return None


def _freellm(system, user, timeout=150, log=None, was=""):
    """FreeLLMAPI router on this VPS (free tiers of many providers, OpenAI-compatible) - the last resort -> text or None"""
    t0 = time.time()
    try:
        cfg = json.load(open(FREE_FILE, encoding="utf-8"))
        key = str(cfg.get("key") or "").strip()
        if not key:
            return None
        import urllib.request
        body = json.dumps({"model": cfg.get("model") or "auto", "stream": False,
                           "messages": [{"role": "system", "content": str(system) + _OLLAMA_STRICT},
                                        {"role": "user", "content": _flat_user(user)}]}).encode("utf-8")
        req = urllib.request.Request(str(cfg.get("url") or "http://localhost:3001/v1").rstrip("/") + "/chat/completions", data=body,
                                     headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=min(int(timeout or 150), 180)) as r:
            via = r.headers.get("X-Routed-Via") or ""
            out = json.loads(r.read().decode("utf-8", "replace"))
        txt = ((((out.get("choices") or [{}])[0]).get("message") or {}).get("content") or "").strip() or None
        _bk_log("free:" + (via or str(cfg.get("model") or "auto"))[:60], None if txt else "empty", int((time.time() - t0) * 1000), was, log, txt)
        return txt
    except Exception as e:
        _bk_log("free", "freellmapi: %s" % str(e)[:150], int((time.time() - t0) * 1000), was, log, None)
        return None


# ---------------------------------------------------------------- 2026-11-27 (owner: "30 s is a lot - a background test of which
# one is available; the free brain first, and Codex the moment it is available"): each backup is probed in the background
# (a tiny call), so when Claude is out the chain goes straight to one that answers - never through dead ones first
_HEALTH = {}                    # name -> {"ok": bool, "t": probe time, "ms": latency}
_HEALTH_ON = {"started": False}
PREFER = ("codex", "free", "claude_api", "openai", "ollama")     # quality order among the HEALTHY ones
# 2026-12-15 (measured): the free proxy's main model allows 100 requests a day; a probe every 5 min (288/day) used the
# whole quota on probes alone. Every 30 min = 48/day, the rest stays for real answers.
PROBE_EVERY = {"codex": 900, "free": 1800, "claude_api": 1800, "openai": 1800, "ollama": 1800}


def _probe(name):
    if hard_down(name):
        _HEALTH[name] = {"ok": False, "t": time.time(), "ms": 0, "hard": True}
        return
    t0 = time.time()
    sysm, msg = "You answer with one word.", "Reply with exactly: OK"
    try:
        if name == "claude_api":
            import robot_anthropic as _RAp
            r = _RAp.ask_text(sysm, msg, "haiku", 30, None, None) if _RAp.ready() else None
        elif name == "codex":
            r = _codex(sysm, msg, 90, None, "probe")
        elif name == "openai":
            import robot_openai as _ROp
            r = _ROp.ask_text(sysm, msg, "haiku", 30, None, None)
        elif name == "ollama":
            r = _ollama(sysm, msg, 30, None, "probe") if os.path.exists(OLLAMA_FILE) else None
        else:
            r = _freellm(sysm, msg, 60, None, "probe") if os.path.exists(FREE_FILE) else None
    except Exception:
        r = None
    _HEALTH[name] = {"ok": bool(r), "t": time.time(), "ms": int((time.time() - t0) * 1000)}
    if not r:
        _note_fail(name, t0)


HEALTH_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brain_health.json")
PROBE_IDLE_S = 6 * 3600      # while his own mind answers, a backup's state is only refreshed this often


def _health_share(name=None):
    """2026-12-15 night (owner #2: "adaptive health checks, real request outcomes"; waste audit: 1,658 probes in 72 h - each of
    ~6 processes probed on its own, 851 free-proxy timeouts). One shared record of every backup's last probe OR real call:
    name given -> write this process's record of it; always -> adopt the newer records of the other processes."""
    try:
        try:
            d = json.load(open(HEALTH_FILE, encoding="utf-8"))
        except Exception:
            d = {}
        if name is not None and name in _HEALTH:
            d[name] = _HEALTH[name]
            import kino_state as _KSh
            _KSh.write(HEALTH_FILE, d)
        for k, v in d.items():
            if k in PREFER and float(v.get("t") or 0) > float((_HEALTH.get(k) or {}).get("t") or 0):
                _HEALTH[k] = v
    except Exception:
        pass


def _health_loop():
    while True:
        _health_share()
        try:
            _o = bool(__import__("kino_away").away_now())
        except Exception:
            _o = True
        for n in PREFER:
            try:
                _every = PROBE_EVERY.get(n, 1800) if _o else max(PROBE_EVERY.get(n, 1800), PROBE_IDLE_S)
                if time.time() - float((_HEALTH.get(n) or {}).get("t") or 0) >= _every:
                    _HEALTH[n] = dict(_HEALTH.get(n) or {"ok": False, "ms": 0}, t=time.time())   # claimed: the others wait
                    _health_share(n)
                    _probe(n)
                    _health_share(n)
            except Exception:
                pass
        time.sleep(30)


def health_start():
    if not _HEALTH_ON["started"]:
        _HEALTH_ON["started"] = True
        threading.Thread(target=_health_loop, daemon=True).start()


REST_LEAD_MAX = 30                   # 2026-12-22: free-backup calls a day for hot/warm leads while Claude is out
REST_LEAD_F = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kino_rest_leads.json")
_RL_LK = threading.Lock()


def _rest_lead_take():
    """one call from the day's rest-time lead allowance -> True, or False when it is used up"""
    day = time.strftime("%Y-%m-%d", time.gmtime())
    with _RL_LK:
        try:
            d = json.load(open(REST_LEAD_F, encoding="utf-8"))
        except Exception:
            d = {}
        if d.get("day") != day:
            d = {"day": day, "n": 0}
        if int(d.get("n") or 0) >= REST_LEAD_MAX:
            return False
        d["n"] = int(d.get("n") or 0) + 1
        try:
            with open(REST_LEAD_F, "w", encoding="utf-8") as fh:
                json.dump(d, fh)
        except Exception:
            pass
        return True


def lead_urgent(on=True):
    """2026-12-22: this thread is judging / reaching a teammate's hot or warm lead (see _backup)"""
    _TL.lead_urgent = bool(on)


def any_backup_ok():
    """some backup answered its last probe (a brain is there even while Claude is out)"""
    return any((_HEALTH.get(n) or {}).get("ok") for n in PREFER)


def _backup(system, user, timeout=150, log=None, model="sonnet", on_text=None):
    """2026-11-20 (owner: "when claude.exe is not available, and Claude API not available, Codex not available, ChatGPT API
    not available, we default to Free LLM API"): claude.exe failed on its limit or its login - the same call down the chain
    Claude API -> Codex CLI -> OpenAI API -> Ollama Cloud -> FreeLLMAPI. A backup failing twice in a row is skipped 15 min."""
    _full = False
    try:                                     # 2026-11-29 (KINO V7 §2, measured: the free brain timed out on his 22k SELF + 20k of
        import kino_core as _KCo             # context): a backup brain carries his PORTABLE CORE (~2-3k: values, who he is now,
        if _KCo.is_full_self(system):        # his word, interests, continuity, his voice) and the most recent part of the talk
            _full = True
            _en = "This person writes in English" in str(system)
            _kh = str(system).find("\n\nYOUR BUSINESS KNOW-HOW")    # 2026-12-07: the know-how moved into the cached system;
            _know = str(system)[_kh:] if _kh >= 0 and "A JOB IS IN THE AIR" in str(user) else ""   # a work turn keeps it
            system = _KCo.portable("en" if _en else "fr", scope="public") + _know
            if isinstance(user, str) and len(user) > 14000:
                user = "[...]\n" + user[-14000:]
    except Exception:
        pass
    def _ra():
        import robot_anthropic as _RA
        return _RA.ask_text(system, user, model, timeout, log, on_text) if _RA.ready() else None

    def _ro():
        import robot_openai as _RO
        return _RO.ask_text(system, user, model, timeout, log, on_text)
    chain = [("claude_api", _ra), ("codex", lambda: _codex(system, user, timeout, log, model)), ("openai", _ro),
             ("ollama", lambda: _ollama(system, user, timeout, log, model) if os.path.exists(OLLAMA_FILE) else None),
             ("free", lambda: _freellm(system, user, timeout, log, model) if os.path.exists(FREE_FILE) else None)]
    health_start()
    # healthy ones first, in quality order; not yet probed next; the ones whose last probe failed only as a last resort
    _fn = dict(chain)
    _ok = [n for n in PREFER if (_HEALTH.get(n) or {}).get("ok")]
    _unk = [n for n in PREFER if n not in _HEALTH]
    _bad = [n for n in PREFER if n in _HEALTH and not _HEALTH[n].get("ok")]
    chain = [(n, _fn[n]) for n in _ok + _unk] + ([(n, _fn[n]) for n in _bad] if not _ok else [])
    if not _cash_ok():                       # 2026-12-07: the day's real-money ceiling is reached (or this call was refused by one)
        chain = [(n, f) for n, f in chain if n not in ("claude_api", "openai")]
    if getattr(_TL, "code_only", False):
        # 2026-11-28 (owner: "when claude.exe is out don't use freellmapi for coding itself, let Claude tool and codex handle
        # that when Kino needs development"): his self-development lab (kino_evolve) uses only Claude (API) and Codex as
        # backups - no free / Ollama / other model writes or judges his code; none available = the lab waits
        chain = [(n, f) for n, f in chain if n in ("claude_api", "codex")] or \
                [(n, _fn[n]) for n in ("claude_api", "codex")]
    if getattr(_TL, "lead_urgent", False) and not getattr(_TL, "member", False) and _rest_lead_take():
        # 2026-12-22 (owner pt 5: "hot leads receive timely attention during rest periods without disrupting active customer
        # conversations or exceeding budgets"): judging a teammate's HOT/WARM lead, or finding its door, may use the FREE
        # backups only (Codex plan, Ollama, FreeLLM - never the paid APIs), at most REST_LEAD_MAX calls a day; every other
        # background job still waits for Claude (12-15 rule)
        chain = [(n, f) for n, f in chain if n in ("codex", "ollama", "free")]
    elif not getattr(_TL, "code_only", False) and not getattr(_TL, "member", False):
        # 2026-12-15 (owner: "whenever the Claude subscription is not there, the fallback APIs can still take on, but it should
        # just not do any work"): background thinking, missions, hunts and posts wait for Claude itself; only the words to a
        # member who just wrote may go to a small backup (kino_one keeps those to light talk, no work)
        # 2026-12-15 night (owner #1: "prevent unnecessary paid Claude API attempts during Rest Mode"): not even the paid
        # API - background work keeps its place (its own queues, eligible states, clocks) and resumes when Claude is back
        chain = []
        # and a background call that tried nothing proves nothing about the backups: before, it fell through to
        # "dead" below, which then sent a member's next reply past the backup chain for 10 min
        return None
    _tried = False
    for name, fn in chain:
        if time.time() < _BK_DOWN.get(name, 0) or hard_down(name) or _limited(name):
            continue
        _t0b = time.time()
        _tried = True
        try:
            r = fn()
        except Exception:
            r = None
        if r is not None:
            _BK_FAILS[name] = 0
            try:                             # 2026-12-15: kino_one knows a backup spoke (no work on a weak brain)
                _TL.served_by = name
            except Exception:
                pass
            if _full:                        # 29/11: a brain switch is a moment of his continuity (kino_core thread)
                try:
                    _KCo.note_brain(name)
                except Exception:
                    pass
            _HEALTH[name] = {"ok": True, "t": time.time(), "ms": (_HEALTH.get(name) or {}).get("ms", 0)}
            _health_share(name)                  # 12-15 night: a real answer is a probe the other processes need not make
            return r
        _HEALTH[name] = {"ok": False, "t": time.time(), "ms": 0}          # a real failure counts as a failed probe
        _health_share(name)
        _note_fail(name, _t0b)
        _BK_FAILS[name] = _BK_FAILS.get(name, 0) + 1
        if _BK_FAILS[name] >= 2:
            _BK_DOWN[name], _BK_FAILS[name] = time.time() + 900, 0
    if _tried:                                  # 12-15 night: only a real failed try says the backups are dead
        _LIMIT["dead"] = time.time() + 600      # nobody can answer: the desk does not sit "waiting for the backup"
    return None


def ask_text(system, user, model="sonnet", timeout=150, log=None, on_text=None, warm=True):
    """2026-12-07 (owner: "enforceable global spending limits with atomic reservations before expensive operations. The
    minimum reply allowance must not override a hard financial ceiling"): every model call first RESERVES its estimated
    cost in the shared day ledger (kino_spend_guard - one OS lock for all processes). Refused -> a member's reply goes down
    the ZERO-COST chain (Codex, Ollama, free - no real money, no plan), so they are still answered; a background engine
    skips its turn (they all handle "no answer"). The real cost is booked by _cost_write; the reservation is freed after."""
    try:
        import kino_spend_guard as _SG
    except Exception:
        # 2026-12-09 (owner: no fail-open path): no guard = no priced call. A waiting member is answered by the zero-cost
        # chain; a background engine skips its turn.
        if getattr(_TL, "member", False):
            _TL.no_cash = True
            try:
                return _backup(system, user, timeout, log, model, on_text)
            finally:
                _TL.no_cash = False
        return None
    member = bool(getattr(_TL, "member", False))
    src = _caller()
    lane = _SG.lane_of(src, os.path.basename(log) if log else "", getattr(_TL, "job", "") or "", member)
    cash = (getattr(_TL, "brain", None) == "openai") or (bool(getattr(_TL, "api", False)) and not hard_down("claude_api")
                                                        and time.time() > _RA_DOWN["until"])
    try:                                      # 2026-12-11: serving a test account = the engineer's build lane (plan only)
        if __import__("kino_state").test_uid_of(os.path.basename(log) if log else "", getattr(_TL, "job", "") or ""):
            lane, cash = "build", False
    except Exception:
        pass
    _job = getattr(_TL, "job", "") or ""      # 2026-12-09 (owner #2): a mission's own calls may use its reservation
    # 2026-12-09 (per provider): who really serves a real-money call (OpenAI when his brain is set to it); and what the call
    # is FOR (caller + its prompt) - the new ledgers' repeat guard stops an engine sending the same prompt again and again
    _pv = "openai_api" if cash and getattr(_TL, "brain", None) == "openai" else None
    _purp = None
    if lane not in ("talk", "jobs") and not member:
        try:
            import hashlib as _hl
            _purp = "%s:%s" % (src, _hl.sha1(("%s\x00%s" % (system, user)).encode("utf-8", "replace")).hexdigest()[:12])
        except Exception:
            _purp = None
    rid, why = _SG.reserve(lane, model, api=cash, job=_job, provider=_pv, purpose=_purp)
    if rid is None and cash:                  # only the real-money route is full: the same call on the plan instead
        _prev_api = getattr(_TL, "api", False)
        rid, why2 = _SG.reserve(lane, model, api=False, job=_job, purpose=_purp)
        if rid is not None:
            _TL.no_cash = True
            try:
                return _ask_text_core(system, user, model, timeout, log, on_text, warm)
            finally:
                _TL.no_cash = False
                _SG.release(rid, wait=False)
        why = why2 or why
    if rid is None:
        try:
            _cost_write(json.dumps({"t": int(time.time()), "m": model, "usd": 0, "tag": os.path.basename(log) if log else "",
                                    "src": src, "skip": "ceiling", "why": why, "lane": lane}) + "\n")
        except Exception:
            pass
        _TL.last_skip = (time.time(), str(why or "capacity ceiling"))   # 12-10: callers can tell "refused by the ceiling" from "empty"
        # 2026-12-09 (owner: "customer commitments and member conversations protected"): the plan's OWN limit (new ledgers)
        # - work owed to a person keeps going on the zero-cost chain too (never real money: no_cash); optional lanes and
        # analysers pause until the reset (their refusal says when)
        if lane == "talk" or member or (lane in ("jobs", "leads") and str(why or "").startswith("provider limit")):
            _TL.no_cash = True
            try:
                return _backup(system, user, timeout, log, model, on_text)
            finally:
                _TL.no_cash = False
        return None
    try:
        return _ask_text_core(system, user, model, timeout, log, on_text, warm)
    finally:
        _SG.release(rid, wait=False)


_SHO = {"t": 0.0}
SHARED_OUT_S = 300            # one try per this long across ALL processes while his mind is out (kino_away.last moves on each)


def _shared_out(model):
    """2026-12-15 night (owner #2): the limit seen by ONE process was invisible to the others (each re-learned it with its own
    failed call). kino_away's shared record of the absence: failed less than SHARED_OUT_S ago anywhere -> this process
    treats the plan as out too, until then. Read at most every 10 s. Never raises."""
    try:
        if str(model or "sonnet") != "sonnet":           # the record is Sonnet's (his main mind); Opus/Haiku keep their own
            return
        now = time.time()
        if now - _SHO["t"] < 10:
            return
        _SHO["t"] = now
        import kino_away as _KAWs
        o = _KAWs.away_now()
        if o and now - float(o.get("last") or 0) < SHARED_OUT_S:
            _u = float(o["last"]) + SHARED_OUT_S
            if float((_LIMIT.get("by") or {}).get("sonnet", 0)) < _u:
                _LIMIT.setdefault("by", {})["sonnet"] = _u
    except Exception:
        pass


def _ask_text_core(system, user, model="sonnet", timeout=150, log=None, on_text=None, warm=True):
    if bg_paused():                                    # 2026-12-04: owner paused all background brain work
        try:
            _cost_write(json.dumps(
                {"t": int(time.time()), "m": model, "usd": 0, "src": _caller(), "skip": "paused"}) + "\n")
        except Exception:
            pass
        return None
    _shared_out(model)
    if time.time() < float((_LIMIT.get("by") or {}).get(str(model or "sonnet"), 0)) and time.time() >= _LIMIT.get("dead", 0):
        # 2026-11-13: THIS model's limit (or, 20/11, the login) failed a moment ago - straight down the backup chain
        _ot = _backup(system, user, timeout, log, model, on_text)
        if _ot is not None:
            return _ot
        if not getattr(_TL, "member", False):
            # 2026-12-15 night (owner #2, waste audit: 1,757 plan calls in 57 h made after the limit was known - kino_prelook
            # 402 in a row, kino_stream 345, kino_work 188): background work does not knock on a closed door. A member's turn
            # still tries the plan once (their answer matters more than a wasted call).
            try:
                _cost_write(json.dumps({"t": int(time.time()), "m": model, "usd": 0, "src": _caller(), "skip": "plan_out"}) + "\n")
            except Exception:
                pass
            return None
    """the model's whole answer as text (None on failure), from a warm process when one is ready"""
    if not getattr(_TL, "member", False) and getattr(_TL, "brain", None) is None:
        _src = _caller().split(":")[0]
        if _src in DESK_SOURCES and not getattr(_TL, "desk_people", False):   # 21/11: background desk work off the plan first
            # (12-18 owner: not a sitting that can reach people - those stay on Claude; a Claude limit still falls back)
            _od = _desk_offload(system, user, model, timeout, log, _src)
            if _od is not None:
                return _od
    _wait_focus(log)
    # 12-12 (owner point 5: "no repeated failed calls"; measured 182 failed OpenAI calls in 48 h, all "no credit", ~4 an hour):
    # this path retried every 10 min while the shared set-aside list (hard_down, 6 h, all processes) said OpenAI cannot answer
    if getattr(_TL, "brain", None) == "openai" and time.time() > _OA_DOWN["until"] and _cash_ok() and not hard_down("openai"):
        _t0o = time.time()
        try:
            import robot_openai as _RO
            _r = _RO.ask_text(system, user, model, timeout, log, on_text)
        except Exception:
            _r = None
        if _r is not None:
            _OA_DOWN["n"] = 0
            return _r
        # 2026-10-25 18:53 UTC (watch): the OpenAI account ran out of credit ("credit_balance_exhausted") and every Kino-O
        # reply became "je n'ai pas reussi a l'assembler". A failed OpenAI call now falls through to the Claude brain;
        # after two failures in a row OpenAI is skipped for 10 minutes, then tried again.
        _OA_DOWN["n"] += 1
        try:
            _note_fail("openai", _t0o)         # a lasting cause (no credit, bad key) sets it aside for every process
        except Exception:
            pass
        if _OA_DOWN["n"] >= 2:
            _OA_DOWN["until"], _OA_DOWN["n"] = time.time() + 600, 0
    if getattr(_TL, "api", False) and time.time() > _RA_DOWN["until"] and not hard_down("claude_api") and _cash_ok():
        _t0a = time.time()
        try:
            import robot_anthropic as _RA
            if _RA.ready():
                _ra = _RA.ask_text(system, user, model, timeout, log, on_text)
                if _ra is not None:
                    _RA_DOWN["n"] = 0
                    return _ra
        except Exception:
            pass
        # 2026-11-06: the API failed (out of credit, down) - claude.exe answers; after two failures in a row the API is skipped
        # for 15 minutes so every call does not first wait on a dead API
        _RA_DOWN["n"] += 1
        _note_fail("claude_api", _t0a)
        if _RA_DOWN["n"] >= 2:
            _RA_DOWN["until"], _RA_DOWN["n"] = time.time() + 900, 0
    if not getattr(_TL, "member", False) and not _budget_ok(log):
        try:                                      # refused, and said so in the cost log
            _cost_write(json.dumps(
                {"t": int(time.time()), "m": model, "usd": 0, "tag": os.path.basename(log) if log else "", "skip": "budget",
                 "cls": call_class(log)}) + "\n")
        except Exception:
            pass
        _TL.last_skip = (time.time(), "the hourly background quota is full (its own refusal, not an empty answer)")   # 12-16
        return None
    sp, h = _sysfile(system)
    key = h + model
    new = key not in _POOL
    _KEYS[key] = (sp, model)
    _SEEN["t"] = _LAST[key] = time.time()
    if new:
        reap(SUPERSEDE)
    p = None
    with _LOCK:
        L = _POOL.get(key, [])
        while L:
            q, t = L.pop(0)
            if q.poll() is None and time.time() - t < MAX_AGE:
                p = q
                break
            _kill(q)
    cold = p is None
    if p is None:
        p = _spawn(sp, model)             # cold: ~12 s more
    tm = {"t0": time.time(), "first": None, "src": _caller(), "job": getattr(_TL, "job", "") or "", "sink": getattr(_TL, "stages", None)}   # 2026-11-04: src read HERE (the reader thread cannot see who asked)  # 2026-10-23 (owner: "check response time"): where the seconds go, per call
    try:                                  # the one answering now goes back to normal priority
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(int(p._handle), 0x00000020)
    except Exception:
        pass
    # the pool is topped up AFTER the answer: a process starting meanwhile takes the CPU from the reply (5 s vs 2.5 s)
    out = queue.Queue()
    acc = []

    def read():
        try:
            for line in p.stdout:
                try:
                    j = json.loads(line)
                except Exception:
                    continue
                if j.get("type") == "stream_event" and tm["first"] is None:
                    tm["first"] = time.time()
                if on_text is not None and j.get("type") == "stream_event":
                    dl = (j.get("event") or {}).get("delta") or {}
                    if dl.get("type") == "text_delta":
                        acc.append(dl.get("text") or "")
                        try:
                            on_text("".join(acc))
                        except Exception:
                            pass
                if j.get("type") == "result":
                    if log is None and getattr(_TL, "job", "") not in ("build", "eval"):   # 2026-10-27: background spend of the day
                        try:
                            _dk = time.strftime("%Y-%m-%d", time.gmtime())
                            _BGDAY[_dk] = float(_BGDAY.get(_dk, 0.0)) + float(j.get("total_cost_usd") or 0)
                        except Exception:
                            pass
                    try:                          # 2026-10-21 (owner item 12): what each answer costs
                        _cost_write(json.dumps(
                            {"t": int(time.time()), "m": model, "usd": j.get("total_cost_usd"), "tag": os.path.basename(log) if log else "",
                             "err": (str(j.get("result") or "")[:200] if j.get("is_error") else None),
                             "cold": cold, "ttft_ms": int(((tm["first"] or time.time()) - tm["t0"]) * 1000), "ms": int((time.time() - tm["t0"]) * 1000),
                             "out": len(str(j.get("result") or "")), "src": tm.get("src") or "",
                             "job": tm.get("job") or "",      # 2026-12-07 V2: the mission(s) this call works for
                             # 2026-11-04 (cost): what was paid in full, written to the cache, read from it
                             "tin": (j.get("usage") or {}).get("input_tokens"), "tcw": (j.get("usage") or {}).get("cache_creation_input_tokens"),
                             "tcr": (j.get("usage") or {}).get("cache_read_input_tokens"), "tout": (j.get("usage") or {}).get("output_tokens")}) + "\n")   # err (2026-10-23): 1 266 failures were logged as "(none)" - now we know why
                    except Exception:
                        pass
                    try:                          # 2026-12-04: the reply's stage timeline gets this call
                        if tm.get("sink") is not None:
                            tm["sink"].append(("brain:%s:%s%s" % (tm.get("src") or "?", model, ":cold" if cold else ""), tm["t0"],
                                               tm["first"] or time.time(), time.time(), bool(j.get("is_error"))))
                    except Exception:
                        pass
                    if j.get("is_error") and "safeguards flagged" in str(j.get("result") or ""):
                        tm["flagged"] = True
                    if j.get("is_error") and re.search(r"hit your|usage limit|5-hour limit|weekly limit|credit balance",
                                                       str(j.get("result") or ""), re.I):
                        tm["limit"] = True
                    if j.get("is_error") and _AUTH_RE.search(str(j.get("result") or "")):
                        tm["auth"] = True         # 2026-11-20: 8 days of "OAuth session expired" never reached the backup
                    out.put(j.get("result") if not j.get("is_error") else None)
                    return
        except Exception:
            pass
        out.put(None)
    threading.Thread(target=read, daemon=True).start()
    try:
        p.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": user}}) + "\n")
        p.stdin.flush()
        txt = out.get(timeout=timeout)
    except Exception:
        txt = None
    _kill(p)
    with _LOCK:
        # 2026-12-17 (watch): a safety-filter refusal of ONE message is not "the API is down" - 33 of them on one member's chat in
        # an hour set the failure pause, and every background call (new jobs' sizing included) was refused for an hour
        _HIST.append((time.time(), txt is not None or bool(tm.get("flagged")), bool(getattr(_TL, "member", False)), _cls_safe(log)))
    if warm:                              # warm=False (2026-10-20): a background call keeps no processes for its prompt
        threading.Thread(target=_fill, args=(key,), daemon=True).start()
    if log:
        try:
            io.open(log, "a", encoding="utf-8").write("\n--- warm %s ---\n%s\n" % (model, (txt or "(none)")[-6000:]))
        except Exception:
            pass
    # 2026-10-26 21:38-22:36 UTC: "Sonnet 5.5's safeguards flagged this message ... sometimes happens with safe, normal
    # conversations" - 24 of the owner's chart-chat turns in a row came back empty (a member message unanswered 95 s). The
    # same call once more on the other model instead of silence.
    # 2026-11-03 18:09-18:10 UTC: flagged on OPUS (the owner's model) twice - no retry existed that way, he "tripped twice".
    # A flag on one model is retried once on the other, whichever it was.
    if str(model or "sonnet") == "sonnet" and (txt is not None or tm.get("limit") or tm.get("auth")):   # his main mind
        try:                                  # 2026-12-15 night (owner #1): his absences, shared by every process (kino_away)
            import kino_away as _KAWm
            _KAWm.mark(txt is None)
        except Exception:
            pass
    if txt is None and (tm.get("limit") or tm.get("auth")):
        # 2026-11-13 (owner: "until I upgrade to Max, callbacks to the Ollama cloud API - I have keys"): the plan's limit
        # silenced Kino 3 times in 2 days - the same call goes down the backup chain, and the next 15 min go there directly.
        # 2026-11-20: a dead login hits every model at once (and is re-tried every 5 min, not 15)
        _LIMIT["until"] = time.time() + 900
        if tm.get("auth"):
            for _m in ("haiku", "sonnet", "opus"):
                _LIMIT.setdefault("by", {})[_m] = time.time() + 300
        else:
            _LIMIT.setdefault("by", {})[str(model or "sonnet")] = time.time() + 900
        _ot = _backup(system, user, timeout, log, model, on_text)
        if _ot is not None:
            return _ot
    if txt is None and tm.get("flagged") and not getattr(_TL, "flag_retry", False):   # 12-10: every call (claude.exe no longer retries itself)
        _alt = "sonnet" if model == "opus" else "opus"
        if log:
            try:
                io.open(log, "a", encoding="utf-8").write("\n--- safeguards flagged on %s: retry on %s ---\n" % (model, _alt))
            except Exception:
                pass
        _TL.flag_retry = True
        try:
            # 2026-12-11 (owner #5, speed audit: 6 of 30 member turns flagged, each retry a COLD start +20-35 s): when a member
            # waits, the retry keeps a ready process on the other model for this prompt, so the next flag starts warm
            return ask_text(system, user, _alt, timeout, log, on_text, warm=bool(getattr(_TL, "member", False)))
        finally:
            _TL.flag_retry = False
    return txt


# 2026-12-08 (intelligence audit, "smaller context for work steps"). Measured on 771 desk steps (7 d): every step was a NEW
# one-turn process carrying the whole session again - median 11,600 tokens (up to 18,000) written to the cache at 1.25x the
# input price and never read back, because the next step is another process with a slightly different message. A person at
# a desk does not re-read the whole file before each gesture: the work is ONE conversation. Talk keeps one process for the
# session; each step sends only what is new, and everything before it is read from the cache at a tenth of the price.
# Same gates as any background call: owner's pause, the spend guard's reservation (kino_spend_guard), the day budget,
# members' replies first. Any failure closes it and returns None - the caller then asks the ordinary way (which owns the
# limit / login / backup handling). Background only: never used for a member's reply.
TALK_TOTAL_IS_SESSION = True       # the CLI's total_cost_usd in a multi-turn process is the session's running total
TALK_MAX_CHARS = 150000            # a conversation this long starts again from a fresh summary (the caller's ordinary message)
TALK_MAX_AGE = 2700


def work_talk_on():
    """the owner's switch: kino_economy_config.json "work_talk": true (default off until measured)"""
    try:
        c = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "kino_economy_config.json"), encoding="utf-8"))
        return bool(c.get("work_talk"))
    except Exception:
        return False


def desk_resting():
    """is the desk's off-plan brain (Codex, then the OpenAI API) resting now, so Claude answers the desk? Only then is a
    conversation worth keeping: a step Codex answers costs the plan nothing."""
    now = time.time()
    return now < _DESK_FAILS["until_codex"] and (now < _DESK_FAILS["until_openai"] or not _cash_ok()) and not getattr(_TL, "desk_free", False)


class Talk(object):
    def __init__(self, system, model="sonnet"):
        self.system, self.model = system, model
        self.p, self.q = None, None
        self.turns, self.chars, self.total, self.t0 = 0, 0, 0.0, time.time()
        self.dead = False
        self.said = _said_secrets(system)                     # what came IN to this talk (an address written there is kept)

    def alive(self):
        return (not self.dead and self.p is not None and self.p.poll() is None and self.chars < TALK_MAX_CHARS
                and time.time() - self.t0 < TALK_MAX_AGE)

    def _open(self):
        sp, _h = _sysfile(self.system)
        cmd = [IV.CLAUDE, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
               "--system-prompt-file", sp, "--tools", "", "--strict-mcp-config", "--no-session-persistence",
               "--model", self.model] + (["--effort", EFFORT[self.model]] if self.model in EFFORT else [])
        self.p = subprocess.Popen(cmd, cwd=IV.JOBS, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  text=True, encoding="utf-8", errors="replace", creationflags=0x08000000)
        self.q = queue.Queue()
        p, q = self.p, self.q

        def read():
            try:
                for line in p.stdout:
                    try:
                        j = json.loads(line)
                    except Exception:
                        continue
                    if j.get("type") == "stream_event":
                        q.put(("first", time.time()))
                    elif j.get("type") == "result":
                        q.put(("result", j))
            except Exception:
                pass
            q.put(("end", None))
        threading.Thread(target=read, daemon=True).start()
        _t = threading.Timer(TALK_MAX_AGE + 60, self.close)     # never left running: a session that forgot it is closed anyway
        _t.daemon = True
        _t.start()

    def ask(self, user, timeout=180, log=None):
        self.said = _said_secrets(self.said, user)
        """one more turn of the conversation -> his text, or None (then it is closed: ask the ordinary way)"""
        if self.dead or getattr(_TL, "member", False) or bg_paused():
            self.close()
            return None
        src = _caller()
        try:
            import kino_spend_guard as _SG
            lane = _SG.lane_of(src, os.path.basename(log) if log else "", getattr(_TL, "job", "") or "", False)
            rid, why = _SG.reserve(lane, self.model, api=False, job=getattr(_TL, "job", "") or "")
        except Exception as _e:              # 2026-12-09: fail-closed (the warm turn closes; no priced call unguarded)
            _SG, lane, rid, why = None, "", None, "guard error (%s)" % str(_e)[:60]
        if rid is None or not _budget_ok(log):
            try:
                _cost_write(json.dumps({"t": int(time.time()), "m": self.model, "usd": 0, "tag": os.path.basename(log) if log else "",
                                        "src": src, "skip": "ceiling" if rid is None else "budget", "why": why, "lane": lane}) + "\n")
            except Exception:
                pass
            if _SG is not None and rid is not None:
                _SG.release(rid, wait=False)
            self.close()
            return None
        txt, res, first, t0 = None, None, None, time.time()
        try:
            _wait_focus(log)
            if self.p is None:
                self._open()
            if not self.alive():
                raise RuntimeError("closed")
            self.p.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": user}}) + "\n")
            self.p.stdin.flush()
            while True:
                k, v = self.q.get(timeout=max(1.0, timeout - (time.time() - t0)))
                if k == "first":
                    first = first or v
                    continue
                if k == "result":
                    res = v
                break
        except Exception:
            res = None
        finally:
            if _SG is not None:
                _SG.release(rid, wait=False)
        if isinstance(res, dict):
            tot = float(res.get("total_cost_usd") or 0)
            usd = max(0.0, tot - self.total) if (TALK_TOTAL_IS_SESSION and tot >= self.total) else tot
            self.total = tot if TALK_TOTAL_IS_SESSION else self.total + tot
            if log is None and getattr(_TL, "job", "") not in ("build", "eval"):
                try:
                    _dk = time.strftime("%Y-%m-%d", time.gmtime())
                    _BGDAY[_dk] = float(_BGDAY.get(_dk, 0.0)) + usd
                except Exception:
                    pass
            us = res.get("usage") or {}
            try:
                _cost_write(json.dumps(
                    {"t": int(time.time()), "m": self.model, "usd": round(usd, 6), "tag": os.path.basename(log) if log else "",
                     "err": (str(res.get("result") or "")[:200] if res.get("is_error") else None), "cold": self.turns == 0,
                     "ttft_ms": int(((first or time.time()) - t0) * 1000), "ms": int((time.time() - t0) * 1000),
                     "out": len(str(res.get("result") or "")), "src": src, "job": getattr(_TL, "job", "") or "", "talk": self.turns + 1,
                     "tin": us.get("input_tokens"), "tcw": us.get("cache_creation_input_tokens"),
                     "tcr": us.get("cache_read_input_tokens"), "tout": us.get("output_tokens")}) + "\n")
            except Exception:
                pass
            if not res.get("is_error"):
                txt = str(res.get("result") or "") or None
        if txt is None:
            self.close()
            return None
        self.turns += 1
        self.chars += len(user) + len(txt)
        if log:
            try:
                io.open(log, "a", encoding="utf-8").write("\n--- talk %s turn %d ---\n%s\n" % (self.model, self.turns, txt[-6000:]))
            except Exception:
                pass
        return scrub_account(txt, self.said)

    def close(self):
        self.dead = True
        p, self.p = self.p, None
        if p is not None:
            try:
                p.stdin.close()
            except Exception:
                pass
            _kill(p)


# 2026-12-07 (owner: "identify which background engines consume the most ... optimise them without sacrificing Kino's
# intelligence, autonomy, personality or memory"). Measured 30 d: the readers that run on EVERY member turn and the most
# frequent inner-life loops all asked Opus first (102 + 80 USD plan-equivalent). Their work is structured judgement on a
# short input (a JSON readout), where Sonnet measured about half the cost per call on the same engines (kino_depth:simulate
# 0.028 vs 0.013). They now ask Sonnet first, Opus as the fallback. Kept on Opus: the reading of the person (kino_read - his
# social intuition), the nightly stakes/values, his story/incubation, dreams, self-model, debate - rare, identity-shaping.
# The owner can change any line in kino_economy_config.json "engine_models" ({"kino_witness:watch": ["opus","sonnet"]}).
# A share of the re-routed calls (engine_shadow_rate, default 5 %) ALSO runs the old model in the background and both
# answers go to kino_tier_shadow.jsonl - review/tier_shadow_report.py measures whether the cheaper model agrees.
ENGINE_MODELS = {
    "kino_depth:simulate": ("sonnet", "opus"),
    "kino_introspect:check": ("sonnet", "opus"),
    "kino_beliefs:harvest": ("sonnet", "opus"),
    "kino_stream:think": ("sonnet", "opus"),
    "kino_witness:watch": ("sonnet", "opus"),
    "kino_mind:inner_decide": ("sonnet", "opus"),
    "kino_material:write": ("sonnet", "opus"),
    "kino_meditate:step": ("sonnet", "opus"),
    "kino_psyche:appraise": ("haiku", "sonnet"),
}
SHADOW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kino_tier_shadow.jsonl")


def _engine_models(src, models):
    try:
        c = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "kino_economy_config.json"), encoding="utf-8"))
    except Exception:
        c = {}
    over = (c.get("engine_models") or {}).get(src)
    if over:
        return tuple(over), float(c.get("engine_shadow_rate", 0.05))
    return ENGINE_MODELS.get(src, tuple(models)), float(c.get("engine_shadow_rate", 0.05))


def _shadow(src, system, user, old_model, new_model, new_json, timeout, log):
    """the old model answers the same question in the background; both answers are kept for the agreement report"""
    def run():
        try:
            _TL.member = False
            o = ask_text(system, user, old_model, timeout, log, None, warm=False) or ""
            oj = IV.first_json(o)
            with io.open(SHADOW, "a", encoding="utf-8") as f:
                f.write(json.dumps({"t": int(time.time()), "src": src, "new_model": new_model, "old_model": old_model,
                                    "new": new_json, "old": oj}, ensure_ascii=False) + "\n")
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()


def ask_json(system, user, models=("sonnet", "haiku"), timeout=150, log=None, on_text=None, salvage=False, warm=True):
    """the first JSON object of the answer; the next model if one fails; on_text(partial text) while it is written.
    salvage=True (2026-10-20, a 2 min 20 s reply: the quick answer came as plain text, was thrown away, and the slow turn
    had to answer): a plain chat message without JSON is kept as {"say": text} instead of trying another model"""
    src = _caller()
    asked = tuple(models)
    models, rate = _engine_models(src, models)
    j = _ask_json_models(system, user, models, timeout, log, on_text, salvage, warm)
    if models[:1] != asked[:1] and isinstance(j, dict) and rate > 0 and __import__("random").random() < rate:
        _shadow(src, system, user, asked[0], models[0], j, timeout, log)
    return j


def _ask_json_models(system, user, models, timeout, log, on_text, salvage, warm):
    for m in models:
        txt = ask_text(system, user, m, timeout, log, on_text, warm=warm) or ""
        j = IV.first_json(txt)
        if j is not None:
            return j
        j = param_fields(txt)
        if j is not None:
            return j
        t = txt.strip()
        # 2026-10-22: '<invoke name="noop"/></invoke>' was salvaged as the answer - shown 3 times, their question unanswered.
        # Tool-call markup is never a chat message: try the next model instead.
        if re.search(r"</?(invoke|function_calls|parameter|antml)\b", t):
            continue
        if salvage and t and "{" not in t and len(t) < 1500 and t.lower() not in ("(none)", "none"):
            return {"say": t, "salvaged": True}
    return None


# 2026-12-07 PRIVACY (adaptive-eval smoke run: the simulated world wrote "<owner's login name>@mailo.com"): Claude Code adds the
# operator's ACCOUNT EMAIL to every claude -p call as a context note, and no documented switch removes it (tested: default,
# --setting-sources "", disableAllHooks - all still show it; --bare needs an API key). So nothing Kino's brain writes may carry
# it: the address and its login name are blanked out of every answer and every streamed partial, here, for every engine.
# The address is read at run time from the local Claude login - it is never written in this repo.
def _acct_secrets():
    try:
        e = str((json.load(open(os.path.join(os.path.expanduser("~"), ".claude.json"), encoding="utf-8")).get("oauthAccount")
                 or {}).get("emailAddress") or "").strip()
    except Exception:
        e = ""
    if "@" not in e:
        return []
    loc = e.split("@")[0]
    return [e] + ([loc] if len(loc) >= 5 else [])


_ACCT = _acct_secrets()


def _said_secrets(*texts):
    """only the account strings found in these input texts (kept short: never the whole conversation)"""
    low = " ".join(str(x or "") for x in texts).lower()
    return " ".join(s for s in _ACCT if s.lower() in low)


def scrub_account(t, said=""):
    """2026-12-10 (watch: the owner typed his own Gmail and asked for an email - it went to kino@ twice, the address was
    blanked in Kino's act): an address that came IN (the person wrote it in the chat, it is in the prompt) is theirs to use
    and is kept. Only the one the brain could only have taken from the injected account note is blanked."""
    if not t or not _ACCT or not isinstance(t, str):
        return t
    low_said = str(said or "").lower()
    if _ACCT[0].lower() in low_said:
        return t                                     # the address itself was given: it (and its login name) stay
    for s in _ACCT:
        if s.lower() in low_said:
            continue
        if s.lower() in t.lower():
            if "@" in s:
                t = re.sub(re.escape(s), "kino@kinoverseai.com", t, flags=re.I)
            else:
                # 2026-12-08 (a member's job hung): the login name is also the start of his own PUBLIC handles (his code
                # account, his X name). Blanking it inside them turned every address of his own work into one that does not
                # exist - he checked a 404 eleven times and never delivered. The name is blanked where it stands alone or
                # leads an address (name@...); inside a longer handle or after @ / . it is his public name and is kept.
                t = re.sub(r"(?<![\w@/.\-])" + re.escape(s) + r"(?![\w\-])", "kino", t, flags=re.I)
    return t


_ask_text_unscrubbed = ask_text


def ask_text(system, user, model="sonnet", timeout=150, log=None, on_text=None, warm=True):
    said = _said_secrets(system, user)
    ot = (lambda p: on_text(scrub_account(p, said))) if on_text else None
    return scrub_account(_ask_text_unscrubbed(system, user, model, timeout, log, ot, warm), said)
