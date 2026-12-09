"""kino_spend_guard.py - 2026-12-07 (owner: "Implement enforceable global spending limits with atomic reservations before
expensive operations. The minimum reply allowance must not override a hard financial ceiling.")

ONE ledger for every process of Kino (app + workers), per UTC day:

  spent     every cost line written to brain_costs.jsonl is ACCOUNTED here at the moment it is written (robot_warm._cost_write,
            robot_anthropic, robot_openai call account()) - so the ledger is exact, not re-estimated
  reserved  before a model call, reserve(lane, model, cash) books an ESTIMATE; the call runs only if
            spent + reserved + estimate stays under every ceiling that applies; release() frees it when the call ends
            (the actual cost has been accounted by then). A crashed caller's reservation expires after RES_TTL seconds.

Both steps run under kino_state.xlock("spend_guard") - an OS file lock shared by all processes, so two calls can never both
take the last dollar.

Lanes (what the money is for):  talk (a member's reply), analysers (reading/simulating that run because a member wrote),
inner (autonomous inner life), desk (work/build/post lanes), jobs (calls booked on a mission).
Payers:  cash (Anthropic API key, OpenAI API - real money per call), plan (Claude Max through claude.exe - an API-price
estimate that spends the plan limit), free (Codex / Ollama / free models - 0 per call).

Ceilings (kino_economy_config.json "ceilings", USD per UTC day; the defaults below are PROPOSALS sized on the measured
30 days, not owner-approved spending - they only ever LIMIT spending):
  cash_usd_day      every real-money call together. HARD: nothing passes it, the member's free replies included.
  total_usd_day     everything priced (cash + plan estimate) - protects the plan limit that degraded 59 % of turns in 11/2026.
  lane ceilings     analysers / inner / desk per day.
A refused call says why; robot_warm then sends a member's reply down the zero-cost backup chain (Codex, Ollama) instead of
leaving them without an answer, and lets a background engine skip its turn (the engines already handle "no answer").
"""
import json, os, re, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "kino_spend_guard.json")
CFG = os.path.join(HERE, "kino_economy_config.json")
RES_TTL = 300
OWNER = ("kino", "std", "expenses")

DEFAULT_CEILINGS = {
    "cash_usd_day": 2.0,         # measured: 17.11 USD real money in 30 d (0.57/day), 0 today (API key out of credit)
    "total_usd_day": 80.0,       # measured: 626 USD in 30 d (21/day avg, 83 on 12-07): a SAFETY ceiling, the lanes do the daily work
    "talk_reserve_usd": 20.0,    # the last 20 USD under total_usd_day are for members' replies only - engines stop before it
    "analysers_usd_day": 18.0,   # measured 12-07: 25 USD with the readers on Opus; ~13 expected after the tiering
    "inner_usd_day": 14.0,       # measured 12-07: 18.5 USD; ~11 expected after the tiering
    "desk_usd_day": 20.0,        # measured 12-07: 19 USD; 30 d avg 9.8
    # 2026-12-08 (owner review, point 3: "Education must receive meaningful, protected capacity within the existing authorised
    # resources"; measured: 0 experiences - study only ran when the WHOLE day had room, and the day was full by 09:39 UTC).
    # Education's own share, TAKEN OUT of the inner lane (inner may use inner_usd_day minus this): no ceiling is raised.
    "edu_usd_day": 2.0,
    # 2026-12-08 (owner, after a member's gallery promised "before 18 h" sat blocked at the ceiling): "A promise must be
    # done, don't let the ceiling break that rule for any user." Work a member is waiting for (the jobs lane) may go this
    # far past the point where the engines stop. Members' replies keep their own reserve ABOVE it (they never pay for it).
    "promise_usd_day": 20.0,
}
# 2026-12-09 (owner: "Prioritise urgent customer requests and existing commitments over optional activities"): these lanes
# wait while the work owed to people (whole missions incl. verification, + a recovery margin, due in the next 36 h) would
# no longer fit. talk (a member's reply), analysers (run because a member wrote) and jobs (the owed work itself) never wait.
OPTIONAL_LANES = ("inner", "edu", "desk")
STEP_USD = 0.05                  # a work step, measured (720 steps, 3 days: median 0.052)
# a call's ESTIMATE before it runs (median measured cost per call, 7 days, 12-07); the ledger then books the real figure
DEFAULT_EST = {
    "talk": {"opus": 0.14, "sonnet": 0.08, "haiku": 0.01},
    "other": {"opus": 0.04, "sonnet": 0.03, "haiku": 0.003},
}


def cfg():
    c = {"ceilings": dict(DEFAULT_CEILINGS), "est": DEFAULT_EST, "enabled": True}
    try:
        j = json.load(open(CFG, encoding="utf-8"))
        c["ceilings"].update(j.get("ceilings") or {})
        if j.get("guard_enabled") is False:
            c["enabled"] = False
    except Exception:
        pass
    return c


def member_of(tag):
    t = str(tag or "")
    if t.endswith(".log"):
        t = t[:-4]
    if "_" not in t:
        return None
    u, n = t.rsplit("_", 1)
    return u if n.isdigit() and len(n) >= 10 else None


ANALYSERS = ("kino_read", "kino_depth", "kino_introspect", "kino_beliefs", "kino_said", "kino_commit", "kino_witness:watch",
             "kino_psyche", "kino_ways", "kino_expect", "kino_episodes")
DESK = ("kino_work", "kino_build", "kino_team", "kino_sales", "kino_post", "kino_material", "kino_probe", "kino_income",
        "kino_exec", "kino_growth", "kino_cases")


# 2026-12-07: what he remembers of a conversation (promises, what he said, the day's episodes, member portraits) - measured
# 0.92 USD in 30 days for all of it; refusing it at a lane cap would make him forget, so it rides the talk lane (hard total
# still applies)
MEMORY = ("kino_commit:", "kino_said:", "kino_episodes:", "kino_life:story", "kino_mind:member_portrait",
          # ... and the two readers that run INSIDE a reply (meaning, feeling): ~0.80 USD/day together; capping them would make
          # him misread a person mid-conversation
          "kino_read:", "kino_psyche:appraise")


def lane_of(src="", tag="", job="", member=False):
    src, tag, job = str(src or ""), str(tag or ""), str(job or "")
    if job == "edu":
        return "edu"            # 2026-12-08: his education has its own protected share (it was booked as work for people)
    if job and job not in ("fairuse", "media"):
        return "jobs"
    if any(src.startswith(a) for a in MEMORY):
        return "talk"           # his memory of a conversation is part of the conversation (owner: never sacrifice memory)
    if any(src.startswith(a) for a in ANALYSERS):
        return "analysers"
    # 2026-12-07: a homepage visitor's reply (kino_meet) is talk too - small model, its own hard caps in kino_meet
    if src.startswith(("kino_one:turn", "robot_chat", "kino_meet:")) or (member and member_of(tag)):
        return "talk"
    # 2026-12-08 (owner screenshot: a job card said only "Ta demande / Reçue, je m'y mets" for hours): naming a job, its plan,
    # its stage and its language were booked as his inner life - that share was used up, so every new card stayed blank.
    # They are work for the person: the jobs lane (same total ceiling, no increase of any cap).
    if src.startswith("kino_missions:"):
        return "jobs"
    # 2026-12-09 (owner: "Commercial replies and warm opportunities must take priority"): customer business (sales replies,
    # offers, the register; judging a paid bounty) is work that earns - it never waits behind his optional desk work. Same total ceiling.
    if src.startswith(("kino_sales", "kino_register", "kino_bounty", "kino_income")):
        return "jobs"
    if src.split(":")[0] in DESK or tag[:-4] in DESK:
        return "desk"
    if member_of(tag):
        return "talk"
    return "inner"


def payer_of(model="", api=False):
    m = str(model or "")
    if api or m.startswith("openai:"):
        return "cash"
    if m in ("sonnet", "opus", "haiku"):
        return "plan"
    return "free"


def _day(t=None):
    return time.strftime("%Y-%m-%d", time.gmtime(t or time.time()))


def _lock():
    try:
        import kino_state
        return kino_state.xlock("spend_guard")
    except Exception:
        import threading
        return _LOCAL


try:
    import threading as _th
    _LOCAL = _th.RLock()
except Exception:
    _LOCAL = None


# 2026-12-09 (owner, Operation First Revenue #2: "Professional work must not wait for midnight ... Investigate rolling
# resource accounting"): the ceilings now cover the LAST 24 HOURS (hour buckets), not the UTC calendar day. The same
# amounts, never raised - a rolling window is even stricter (the calendar day let up to two ceilings pass around
# midnight) - but room comes back hour by hour as old spending ages out, so a customer's work no longer waits for 00:00.
WINDOW = 86400
HOUR = 3600


def _hour(t):
    return str(int(float(t) // HOUR * HOUR))


def _blank(day):
    return {"v": 2, "day": day, "hours": {}, "spent": {}, "res": {}, "built": False}


def _window_start(now=None):
    return (now or time.time()) - WINDOW


def _sum_window(st, now=None):
    """spent per key over the last 24 h; an hour bucket that is partly inside still counts whole (never under-counts)"""
    w0 = _window_start(now)
    S = {}
    for h, row in (st.get("hours") or {}).items():
        if int(h) + HOUR > w0:
            for k, u in row.items():
                S[k] = round(S.get(k, 0.0) + float(u), 6)
    return S


def _rows(line):
    """2026-12-09 (measured: two cost rows written at the same instant share one line) - every JSON object on the line,
    so a glued row is still counted, never silently missing"""
    out, i, dec = [], 0, json.JSONDecoder()
    line = line.strip()
    while i < len(line):
        try:
            j, n = dec.raw_decode(line, i)
        except Exception:
            k = line.find("{", i + 1)
            if k < 0:
                break
            i = k
            continue
        if isinstance(j, dict):
            out.append(j)
        i = n
        while i < len(line) and line[i] in " 	,":
            i += 1
    return out


def _rebuild(st):
    """first use (or the state file lost / old format): the last 24 hours of spending from the cost log itself"""
    try:
        d0 = _window_start()
        p = os.path.join(HERE, "brain_costs.jsonl")
        with open(p, "rb") as f:
            f.seek(max(0, os.path.getsize(p) - 12000000))
            for raw in f:
                for j in _rows(raw.decode("utf-8", "replace")):
                    try:
                        if float(j.get("t") or 0) >= d0 and j.get("usd"):
                            _add(st, j)
                    except Exception:
                        continue
    except FileNotFoundError:
        pass                                 # no cost log at all = nothing was ever spent (a fresh install, a test)
    except Exception as e:
        # 2026-12-09 (owner: "fail-open path ... Financial protection must remain reliable even when the accounting system
        # fails"): a log that cannot be read is not an empty one - refuse until it reads, retry at the next look
        st["blind"] = "cost log unreadable: %s" % str(e)[:80]
        return
    st.pop("blind", None)
    st["built"] = True


def _add(st, j):
    u = float(j.get("usd") or 0)
    if not u:
        return
    ln = lane_of(j.get("src"), j.get("tag"), j.get("job"))
    py = payer_of(j.get("m"), j.get("api"))
    S = st.setdefault("hours", {}).setdefault(_hour(j.get("t") or time.time()), {})
    for k in (ln, py, "total" if py != "free" else None):
        if k:
            S[k] = round(float(S.get(k, 0.0)) + u, 6)
    st["spent"] = _sum_window(st)


def _load():
    day = _day()
    try:
        st = json.load(open(STATE, encoding="utf-8"))
        if st.get("v") != 2:
            st = _blank(day)
    except Exception:
        st = _blank(day)
    if not st.get("built"):
        _rebuild(st)
    now = time.time()
    st["day"] = day
    st["hours"] = {h: r for h, r in (st.get("hours") or {}).items() if int(h) + HOUR > _window_start(now)}
    st["spent"] = _sum_window(st, now)
    st["res"] = {k: v for k, v in (st.get("res") or {}).items() if now - float(v.get("t") or 0) < RES_TTL}
    return st


def _save(st):
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f)
    os.replace(tmp, STATE)


def account(line):
    """a cost line just written (dict or json text) -> booked in today's ledger. Never raises."""
    try:
        j = json.loads(line) if isinstance(line, str) else dict(line)
        sig = limit_of(j)                    # 2026-12-09 (owner #1): the provider's own "limit" words, kept with their reset time
        ok_plan = provider_of(j.get("m"), j.get("api")) if float(j.get("usd") or 0) and not j.get("err") else None
        if sig or ok_plan:
            try:
                _cap_account(j, sig, ok_plan)
            except Exception:
                pass
        if not float(j.get("usd") or 0):
            return
        with _lock():
            st = _load()
            if float(j.get("t") or time.time()) >= _window_start():
                _add(st, j)
            _save(st)
    except Exception:
        try:                                 # 2026-12-09: the line is in brain_costs.jsonl - the next look rebuilds from it
            os.remove(STATE)
        except Exception:
            pass


def _applies(lane, payer):
    keys = []                    # (ceiling key, how much of it this lane may use)
    C = cfg()["ceilings"]
    if payer == "cash":
        keys.append(("cash_usd_day", float(C.get("cash_usd_day") or 0)))
    if payer != "free":
        tot = float(C.get("total_usd_day") or 0)
        pro = float(C.get("promise_usd_day") or 0)
        eng = max(0.0, tot - float(C.get("talk_reserve_usd") or 0))       # where the engines stop
        edu = float(C.get("edu_usd_day") or 0)
        # education's share is PROTECTED: a busy day of other engines cannot use it up before he has studied - it runs to
        # the same line as work for people; its own small ceiling, and owed work first (reserve), keep it in its place
        keys.append(("total_usd_day", 0.0 if not tot else tot + pro if lane == "talk" else eng + pro if lane in ("jobs", "edu") else eng))
        if lane in ("analysers", "inner", "desk"):
            keys.append((lane + "_usd_day", max(0.0, float(C.get(lane + "_usd_day") or 0) - (edu if lane == "inner" else 0.0))))
        if lane == "edu":
            keys.append(("edu_usd_day", edu))
    return keys


def _used(st, key):
    k = key[:-len("_usd_day")]
    spent = float(st["spent"].get(k, 0.0))
    res = 0.0
    for v in st["res"].values():
        if k == "total" and v["payer"] != "free" or k == "cash" and v["payer"] == "cash" or k == v["lane"] and v["payer"] != "free":
            res += float(v["usd"])
    return spent + res


def estimate(lane, model):
    E = cfg()["est"]
    return float((E["talk"] if lane == "talk" else E["other"]).get(str(model), 0.03))


def reserve(lane, model, api=False, usd=None, job=None):
    """-> (reservation id, None) when the call may run, (None, reason) when a ceiling would be passed.
    Free payers always pass (0 per call). Never raises. 2026-12-09 (owner): FAIL-CLOSED - a broken guard refuses
    (robot_warm then answers a waiting member through the zero-cost chain; a background engine skips its turn).
    2026-12-09 (owner #1/#2): capacity_mode "shadow" logs what the new ledgers would decide next to this one (this one
    still decides); "on" lets the new ledgers decide (cash ceiling + provider capacity + mission reservations)."""
    payer = payer_of(model, api)
    if payer == "free":
        return "free", None
    C = cfg()
    if not C["enabled"]:
        return "off", None
    est = float(usd if usd is not None else estimate(lane, model))
    mode = capacity_mode()
    if mode == "on":
        return _reserve_new(lane, model, payer, est, job)
    rid, why = _reserve_old(lane, payer, est)
    if mode == "shadow":
        try:
            n_ok, n_why = decide_new(lane, payer, est, job)
            _shadow_log(lane, payer, est, rid is not None, why, n_ok, n_why)
        except Exception:
            pass
    return rid, why


def _reserve_old(lane, payer, est):
    try:
        with _lock():
            st = _load()
            if st.get("blind"):
                return None, "ledger blind (%s)" % st["blind"]
            for key, cap in _applies(lane, payer):
                if cap and _used(st, key) + est > cap:
                    _save(st)
                    return None, "%s %.2f/%.2f" % (key, _used(st, key), cap)
            if lane in OPTIONAL_LANES:
                # 2026-12-08 (owner review, point 6: "accepted commitments must receive priority over optional internal
                # activities"): his own inner activity waits while the work he owes people today would no longer fit behind it
                try:
                    owed = __import__("kino_commit").owed_steps() * STEP_USD
                    jcap = dict(_applies("jobs", "plan")).get("total_usd_day") or 0.0
                    if owed and jcap and _used(st, "total_usd_day") + est + owed > jcap:
                        _save(st)
                        return None, "owed work first (%.2f owed, %.2f room)" % (owed, jcap - _used(st, "total_usd_day"))
                except Exception as e:
                    _save(st)                # the owed book unknown: optional activity waits (never spends owed room)
                    return None, "owed work unknown (%s)" % str(e)[:60]
            rid = uuid.uuid4().hex[:12]
            st["res"][rid] = {"t": time.time(), "lane": lane, "payer": payer, "usd": est, "pid": os.getpid()}
            _save(st)
            return rid, None
    except Exception as e:
        return None, "guard error (%s)" % str(e)[:80]


def release(rid):
    if not rid or rid in ("free", "off", "error"):
        return
    try:
        with _lock():
            st = _load()
            st["res"].pop(rid, None)
            _save(st)
    except Exception:
        pass


def status():
    C = cfg()
    try:
        with _lock():
            st = _load()
            _save(st)
    except Exception:
        st = _load()
    out = {"day": st["day"], "window": "last 24 h", "spent": {k: round(v, 2) for k, v in st["spent"].items()}, "reserved": len(st["res"]), "ceilings": {}}
    for key, cap in C["ceilings"].items():
        if key.endswith("_usd_day"):
            out["ceilings"][key] = {"cap": cap, "used": round(_used(st, key), 2)}
    try:
        if capacity_mode() != "off":         # never a cost (log scan, learning) while the switch is off
            out["capacity"] = capacity_status(st)
    except Exception as e:
        out["capacity"] = {"error": str(e)[:80]}
    return out


def work_room():
    """how much work for people he can still do today, so he knows BEFORE he promises:
    {"usd": room left for the jobs lane, "steps": about that many work steps, "back_s": seconds until the day starts again}"""
    try:
        if capacity_mode() == "on" and cfg()["enabled"]:
            return _work_room_new()
        st = _load()
        cap = dict(_applies("jobs", "plan")).get("total_usd_day") or 0.0
        if not cap or not cfg()["enabled"]:
            return {"usd": 999.0, "steps": 999, "back_s": 0}
        room = max(0.0, cap - _used(st, "total_usd_day"))
        if st.get("blind"):
            return {"usd": 0.0, "steps": 0, "back_s": 600, "blind": st["blind"]}
        return {"usd": round(room, 2), "steps": int(room / STEP_USD), "back_s": _back_s(st, cap, room)}
    except Exception:
        return {"usd": 0.0, "steps": 0, "back_s": 600, "blind": "guard error"}


def _back_s(st, cap, room, want=None):
    """rolling window: seconds until about 20 work steps of room are back (old hours age out one by one) - 0 when the
    room is already there. A day's worth at most."""
    want = float(want if want is not None else 20 * STEP_USD)
    if room >= want:
        return 0
    now = time.time()
    got = room
    for h in sorted(int(x) for x in (st.get("hours") or {})):
        got += float((st["hours"][str(h)]).get("total", 0.0))
        if got >= want:
            return max(0, int(h + HOUR + WINDOW - now))
    return WINDOW


def work_room_full():
    """the work steps a whole new day holds for people's jobs (for the book's look ahead)"""
    try:
        cap = dict(_applies("jobs", "plan")).get("total_usd_day") or 0.0
        return int(cap / STEP_USD) if cap and cfg()["enabled"] else 999
    except Exception:
        return 0


def closed(lane, payer="plan"):
    """is this lane's room for the day already used? (a look, no reservation - so an engine does not gather a whole
    context for a call that will be refused). Not known -> False: the reservation itself still decides."""
    try:
        if not cfg()["enabled"]:
            return False
        if capacity_mode() == "on":
            return not decide_new(lane, payer, 0.0, None)[0]
        st = _load()
        return any(cap and _used(st, key) >= cap for key, cap in _applies(lane, payer))
    except Exception:
        return False


def headroom(key="total_usd_day"):
    s = status()["ceilings"].get(key) or {}
    return round(float(s.get("cap") or 0) - float(s.get("used") or 0), 2)


# =====================================================================================================================
# 2026-12-09 (owner, points 1 + 2): THREE LEDGERS and PER-MISSION RESERVATIONS.
#
#   CASH          real money (API keys, outside services): cash_usd_day above - unchanged, never raised, fail-closed.
#   CAPACITY      plan calls (claude.exe on the Max plan): gated on the PROVIDER's real availability, not on dollars:
#                 - its own "limit" words ("You've hit your 5-hour limit - resets 8:50pm") are kept with their reset time
#                   (account() sees every cost line) and stop plan calls until then - for every lane;
#                 - the plan-equivalent use that came before past limits is LEARNED from the cost log (median of the last
#                   episodes, rolling 5 h / 24 h / 7 d) and a safety margin is kept under it: optional lanes (inner, edu,
#                   desk) stop first, analysers next, owed work (jobs) may use the margin's edge, members' replies (talk)
#                   are never stopped by an estimate - only by the provider's own limit (then robot_warm's zero-cost chain).
#   EFFICIENCY    plan-equivalent USD is a METRIC (efficiency()); its only cap left is a loose RUNAWAY guard:
#                 runaway_x (3) x the observed normal 24 h (median day of the last learn_days).
#   MISSIONS      mission_reserve(): an accepted mission holds execution + dependencies + verification + recovery margin
#                 until its deadline, in whatever is scarce for it (plan capacity or cash). No other lane or mission may
#                 use what is held (only its own calls - job field - may); re-estimate by calling it again; released on
#                 completion / cancellation, or lapsed lapse_grace_s after the deadline.
#
# The switch: kino_economy_config.json "capacity_mode": "off" (default: nothing changes) | "shadow" (the new decision is
# computed next to the old one and written to kino_capacity_shadow.jsonl; the old one decides) | "on" (the new one decides).
# Learning never blocks a call (refreshed in a background thread, every 30 min); while it is unknown the old ceilings
# stand in for it (fail-safe: never looser than before).
# =====================================================================================================================
# paths: None = next to HERE at the moment of use (a test that moves HERE moves them all; it may also set one directly)
LIMITS_FILE = None                   # kino_provider_limits.json   live limit signals per provider
RES_FILE = None                      # kino_reservations.json      per-mission reservations
CAP_FILE = None                      # kino_capacity.json          learned capacity (a cache, rebuilt from the cost log)
SHADOW_LOG = None                    # kino_capacity_shadow.jsonl
COSTS = None                         # brain_costs.jsonl
_NAMES = {"LIMITS_FILE": "kino_provider_limits.json", "RES_FILE": "kino_reservations.json", "CAP_FILE": "kino_capacity.json",
          "SHADOW_LOG": "kino_capacity_shadow.jsonl", "COSTS": "brain_costs.jsonl"}


def _f(name):
    return globals().get(name) or os.path.join(HERE, _NAMES[name])
CAP_DEFAULTS = {
    "margin": 0.20,            # kept free under the learned max-before-limit (unexpected exhaustion, the owner's own use)
    "optional_frac": 0.75,     # inner / desk stop at this share of the allowance
    "analysers_frac": 0.90,    # analysers and education
    "runaway_x": 3.0,          # runaway guard = this x the normal 24 h of plan-equivalent USD
    "learn_days": 14,          # history the learning reads
    "learn_last": 8,           # median of the last this-many limit episodes
    "min_episodes": 3,         # fewer than this: the old ceiling stands in
    "mission_share": 0.70,     # missions together may hold this share of a day's allowance (the rest: replies, engines)
    "lapse_grace_s": 21600,    # a reservation lapses this long after its deadline
    "learn_every_s": 1800,
}
_W = {"5h": 5 * 3600, "24h": 86400, "7d": 7 * 86400}
_HOLD = {"5h": 1800, "7d": 3 * 3600, "usage": 1800, "rate": 300}     # no readable reset time: look again after this
_LIM_RE = re.compile(r"hit your (?:(\d+)-hour|(weekly)|usage) limit|usage limit|rate.?limit|\b429\b|too many requests", re.I)
_RESET_RE = re.compile(r"resets\s+(?:([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2}),?\s+(?:at\s+)?)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)\s*(?:\(([^)]+)\))?", re.I)
_MON = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}


def capacity_mode():
    try:
        m = str(json.load(open(CFG, encoding="utf-8")).get("capacity_mode") or "off").lower()
        return m if m in ("off", "shadow", "on") else "off"
    except Exception:
        return "off"


def capcfg():
    c = dict(CAP_DEFAULTS)
    try:
        c.update(json.load(open(CFG, encoding="utf-8")).get("capacity") or {})
    except Exception:
        pass
    return c


def provider_of(model="", api=False):
    m = str(model or "")
    if m.startswith("openai:"):
        return "openai_api"
    if m in ("sonnet", "opus", "haiku"):
        return "claude_api" if api else "claude_plan"
    if m.startswith("codex"):
        return "codex"
    return ""


def reset_at(err, t):
    """'... resets 8:50pm (America/Chicago)' / 'resets Dec 9, 10am (...)' -> epoch seconds, or None"""
    try:
        m = _RESET_RE.search(str(err or ""))
        if not m:
            return None
        mon, day, hh, mm, ap, tz = m.groups()
        import datetime as D
        try:
            from zoneinfo import ZoneInfo
            Z = ZoneInfo((tz or "America/Chicago").strip())
        except Exception:
            Z = D.timezone(D.timedelta(hours=-6))
        base = D.datetime.fromtimestamp(float(t), Z)
        h = int(hh) % 12 + (12 if ap.lower() == "pm" else 0)
        c = base.replace(hour=h, minute=int(mm or 0), second=0, microsecond=0)
        if mon:
            c = c.replace(month=_MON[mon.lower()[:3]], day=int(day))
            if c.timestamp() < float(t) - 86400:
                c = c.replace(year=c.year + 1)
        elif c.timestamp() <= float(t):
            c = c + D.timedelta(days=1)
        r = c.timestamp()
        return r if float(t) < r < float(t) + 8 * 86400 else None
    except Exception:
        return None


def limit_of(j):
    """a cost line -> (provider, kind, until) when it carries the provider's own limit words, else None"""
    try:
        e = str(j.get("err") or "")
        if not e:
            return None
        m = _LIM_RE.search(e)
        if not m:
            return None
        pv = provider_of(j.get("m"), j.get("api")) or "other"
        kind = "5h" if m.group(1) else "7d" if m.group(2) else "rate" if re.search(r"rate|429|too many", m.group(0), re.I) else "usage"
        t = float(j.get("t") or time.time())
        return pv, kind, (reset_at(e, t) or t + _HOLD[kind]), t
    except Exception:
        return None


def _jload(p, empty):
    try:
        return json.load(open(p, encoding="utf-8"))
    except FileNotFoundError:
        return empty
    # anything else (a broken file) raises: the caller fails closed


def _jsave(p, d):
    tmp = "%s.%d.tmp" % (p, os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(tmp, p)


def _miss_load(now=None):
    now = now or time.time()
    d = _jload(_f("RES_FILE"), {"m": {}, "closed": []})
    d.setdefault("m", {})
    d.setdefault("closed", [])
    g = float(capcfg()["lapse_grace_s"])
    for mid, r in list(d["m"].items()):
        if r.get("deadline") and now > float(r["deadline"]) + g:
            _miss_close(d, mid, "lapsed", now)
    return d


def _miss_close(d, mid, why, now=None):
    r = d["m"].pop(mid, None)
    if r:
        r.update(closed=why, closed_t=int(now or time.time()))
        d["closed"] = (d.get("closed") or [])[-49:] + [r]
    return r


def _remaining(r):
    return max(0.0, float(r.get("total") or 0) - float(r.get("consumed") or 0))


def _cap_account(j, sig, ok_provider):
    mids = [x.strip() for x in str(j.get("job") or "").split(",") if x.strip()]
    if not sig:                              # cheap look first: most successful calls have nothing to clear or book
        try:
            clear = ok_provider in _jload(_f("LIMITS_FILE"), {})
        except Exception:
            clear = False
        if not clear and not (mids and float(j.get("usd") or 0) and os.path.exists(_f("RES_FILE"))):
            return
    with _lock():
        if sig:
            pv, kind, until, t = sig
            L = _jload(_f("LIMITS_FILE"), {})
            cur = L.get(pv) or {}
            if float(cur.get("until") or 0) < until or float(cur.get("t") or 0) < t:
                L[pv] = {"t": t, "until": until, "kind": kind, "why": str(j.get("err"))[:120]}
                _jsave(_f("LIMITS_FILE"), L)
        elif ok_provider:
            L = _jload(_f("LIMITS_FILE"), {})
            cur = L.get(ok_provider)
            if cur and float(j.get("t") or 0) > float(cur.get("t") or 0):
                L.pop(ok_provider, None)     # a call just went through after the signal: the provider has room again
                _jsave(_f("LIMITS_FILE"), L)
        u = float(j.get("usd") or 0)
        if u and mids and os.path.exists(_f("RES_FILE")):
            d = _miss_load()
            py = payer_of(j.get("m"), j.get("api"))
            hit = [m for m in mids if m in d["m"] and d["m"][m].get("payer") == py]
            for m in hit:
                d["m"][m]["consumed"] = round(float(d["m"][m].get("consumed") or 0) + u / len(hit), 6)
            if hit:
                _jsave(_f("RES_FILE"), d)


def _active_limit(pv="claude_plan", now=None):
    now = now or time.time()
    r = _jload(_f("LIMITS_FILE"), {}).get(pv)
    return r if r and float(r.get("until") or 0) > now else None


# ---------------------------------------------------------------- learning (from the cost log, never blocking a call)
def _fast_rows(raw):
    try:
        j = json.loads(raw)
        return [j] if isinstance(j, dict) else []
    except Exception:
        return _rows(raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw)


def _tail_rows(seconds, path=None):
    p = path or _f("COSTS")
    size = os.path.getsize(p)
    want = int(2000000 * (seconds / 86400.0 + 1))
    out = []
    t0 = time.time() - seconds
    with open(p, "rb") as f:
        f.seek(max(0, size - want))
        if size > want:
            f.readline()
        for raw in f:
            for j in _fast_rows(raw):
                try:
                    if float(j.get("t") or 0) >= t0:
                        out.append(j)
                except Exception:
                    pass
    out.sort(key=lambda j: float(j.get("t") or 0))
    return out


def _old_total():
    return float(cfg()["ceilings"].get("total_usd_day") or 80.0)


def _med(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2] if len(xs) % 2 else (xs[len(xs) // 2 - 1] + xs[len(xs) // 2]) / 2.0


class _Use(object):
    """plan-equivalent USD of successful plan calls, any window ending at t (sorted arrays + prefix sums)"""
    def __init__(self, rows):
        import bisect
        self._b = bisect
        pts = sorted((float(j.get("t") or 0), float(j.get("usd") or 0)) for j in rows
                     if provider_of(j.get("m"), j.get("api")) == "claude_plan" and float(j.get("usd") or 0) > 0 and not j.get("err"))
        self.ts = [p[0] for p in pts]
        self.cum = [0.0]
        for p in pts:
            self.cum.append(self.cum[-1] + p[1])

    def win(self, t, w):
        i = self._b.bisect_left(self.ts, t - w)
        k = self._b.bisect_left(self.ts, t)
        return self.cum[k] - self.cum[i]


def _learn_from(rows, now, C=None, U=None):
    """pure: the learned capacity at 'now' from cost rows (only rows before 'now' are used).
    The provider's real windows are 5 h and 7 d (its limit words say which). For each:
      - the plan-equivalent use in that window at the start of each recent limit episode (median of the last few)
        = the observed max-before-limit;
      - but if, since the latest such limit, the plan has DELIVERED more than that without a new limit (a reset, a plan
        change, less use by the owner's own sessions), those episodes are stale: the level is then 1.25 x what was proven,
        never under the old ceiling's equivalent;
      - no episode at all: the same (proven x 1.25, never under the old ceiling's equivalent).
    24 h is not a provider window: it paces the week (7 d level / 3.5 = two even days), never under the old day ceiling."""
    C = C or capcfg()
    d0 = now - float(C["learn_days"]) * 86400
    U = U or _Use([j for j in rows if float(j.get("t") or 0) < now])
    hits = []
    for j in rows:
        t = float(j.get("t") or 0)
        if d0 <= t < now:
            s = limit_of(j)
            if s and s[0] == "claude_plan":
                hits.append((t, s[1]))
    hits.sort()
    eps, last, lastk = {"5h": [], "7d": [], "any": []}, {}, {}
    for t, k in hits:
        for key in (["5h"] if k == "5h" else ["7d"] if k == "7d" else []) + ["any"]:
            if t - last.get(key, -1e18) > 2 * 3600:
                eps[key].append(t)
            last[key] = t
    n = int(C["learn_last"])
    tot = _old_total()
    L = {"t": now, "n": {}, "src": {}, "proven": {}}
    for w, base in (("5h", tot * 5 / 24.0), ("7d", tot * 7)):
        W = _W[w]
        v = [x for x in (U.win(t, W) for t in eps[w][-n:]) if x > 0]
        lh = last.get(w)
        if w == "7d":
            proven = U.win(now, min(W, now - lh)) if lh else U.win(now, W)
        else:
            proven, t = 0.0, max(lh or d0, d0) + W
            while t <= now:
                proven = max(proven, U.win(t, W))
                t += 900
            proven = max(proven, U.win(now, min(W, now - (lh or d0))))
        L["n"][w], L["proven"][w] = len(v), round(proven, 2)
        if len(v) >= int(C["min_episodes"]) and proven <= _med(v):
            L[w], L["src"][w] = round(_med(v), 2), "learned from %d limit episodes" % len(v)
        elif proven * 1.25 > base:
            L[w], L["src"][w] = round(proven * 1.25, 2), "proven since the last limit x1.25"
        else:
            L[w], L["src"][w] = round(base, 2), "old ceiling"
    L["24h"] = round(max(tot, L["7d"] / 3.5), 2)
    L["src"]["24h"] = "paces the week (7 d / 3.5)" if L["7d"] / 3.5 > tot else "old ceiling"
    days = []
    day0 = now - now % 86400
    for k in range(1, int(C["learn_days"]) + 1):
        u = U.win(day0 - (k - 1) * 86400, 86400)
        if u > 0:
            days.append(u)
    L["normal_24h"] = round(_med(days), 2) if len(days) >= 3 else None
    L["runaway"] = round(float(C["runaway_x"]) * L["normal_24h"], 2) if L["normal_24h"] else round(tot, 2)
    L["u7_at"] = round(U.win(now, _W["7d"]), 4)
    L["last_limit"] = [int(hits[-1][0]), hits[-1][1]] if hits else None
    return L


_LEARN = {"busy": False, "mem": None}


def _learn_now():
    try:
        C = capcfg()
        rows = _tail_rows((float(C["learn_days"]) + 7) * 86400)
        L = _learn_from(rows, time.time(), C)
        _jsave(_f("CAP_FILE"), L)
        _LEARN["mem"] = L
    except Exception:
        pass
    finally:
        _LEARN["busy"] = False


def learned(block=False):
    """the learned capacity; stale -> refreshed in the background (the call never waits); unknown -> the old ceilings"""
    C = capcfg()
    L = _LEARN["mem"]
    if not L or time.time() - float(L.get("t") or 0) > float(C["learn_every_s"]):
        try:
            L = json.load(open(_f("CAP_FILE"), encoding="utf-8"))
            _LEARN["mem"] = L
        except Exception:
            L = None
        if not L or time.time() - float(L.get("t") or 0) > float(C["learn_every_s"]):
            if block:
                _learn_now()
                L = _LEARN["mem"] or L
            elif not _LEARN["busy"]:
                _LEARN["busy"] = True
                import threading
                threading.Thread(target=_learn_now, daemon=True).start()
    if not L or time.time() - float(L.get("t") or 0) > 6 * 3600:
        tot = _old_total()                   # unknown or too old: the old ceilings stand in (never looser than before)
        return {"t": time.time(), "5h": tot * 5 / 24.0, "24h": tot, "7d": tot * 7, "runaway": tot, "normal_24h": None,
                "u7_at": None, "n": {}, "src": {"all": "old ceiling (learning unknown)"}}
    return L


# ---------------------------------------------------------------- the new decision
def _hhmm(t):
    return time.strftime("%m-%d %H:%M UTC", time.gmtime(t))


def _ctx(st, now, mids, lane):
    C = capcfg()
    L = learned()
    hours = st.get("hours") or {}
    res_plan = sum(float(v["usd"]) for v in (st.get("res") or {}).values() if v.get("payer") == "plan")
    u5 = sum(float(r.get("plan", 0)) for h, r in hours.items() if int(h) + HOUR > now - _W["5h"]) + res_plan
    u24 = float((st.get("spent") or {}).get("plan", 0.0)) + res_plan
    if L.get("u7_at") is not None:
        h0 = float(L["t"]) - float(L["t"]) % HOUR
        u7 = float(L["u7_at"]) + sum(float(r.get("plan", 0)) for h, r in hours.items() if int(h) >= h0) + res_plan
    else:
        u7 = u24 * 7
    u7 = max(u7, u24)
    d = _miss_load(now)
    own = {"plan": 0.0, "cash": 0.0}
    other = {"5h": 0.0, "24h": 0.0, "7d": 0.0, "cash": 0.0}
    miss_total = 0.0
    for mid, r in d["m"].items():
        rem = _remaining(r)
        py = r.get("payer", "plan")
        if mid in mids:
            own[py] = own.get(py, 0.0) + rem
            continue
        if py == "cash":
            other["cash"] += rem
        else:
            miss_total += rem
            left = max(1.0, float(r.get("deadline") or now + 86400) - now)
            for w in ("5h", "24h", "7d"):
                other[w] += rem * min(1.0, _W[w] / max(_W[w], left))
    owed = 0.0
    if lane in OPTIONAL_LANES:
        try:
            owed = __import__("kino_commit").owed_steps() * STEP_USD
        except Exception:
            owed = None
    return {"C": C, "L": L, "u5h": u5, "u24h": u24, "u7d": u7, "lim": _active_limit("claude_plan", now), "own": own,
            "other": other, "miss_total": miss_total, "owed": owed,
            "cash_used": _used(st, "cash_usd_day"), "cash_cap": float(cfg()["ceilings"].get("cash_usd_day") or 0)}


def _decide(lane, payer, est, X):
    """pure: (may run, why not). X = _ctx(...) or a replayed one."""
    if payer == "free":
        return True, None
    if payer == "cash":
        cap = X["cash_cap"]
        held = X["other"]["cash"]
        if cap and X["cash_used"] + est + held > cap:
            return False, "cash_usd_day %.2f/%.2f%s" % (X["cash_used"], cap, (" (%.2f held for missions)" % held) if held else "")
        return True, None
    C, L = X["C"], X["L"]
    if X.get("lim"):
        return False, "provider limit (%s) until %s" % (X["lim"]["kind"], _hhmm(float(X["lim"]["until"])))
    if X["u24h"] + est > L["runaway"]:
        return False, "runaway guard %.2f/%.2f (%sx normal day)" % (X["u24h"], L["runaway"], C["runaway_x"])
    if lane == "talk":
        return True, None                    # members' replies: only the provider's own limit and the runaway guard stop them
    if X["own"].get("plan", 0.0) >= est > 0:
        return True, None                    # paid for by its own mission's reservation
    m = 1.0 - float(C["margin"])
    frac = 1.0 / m if lane == "jobs" else float(C["analysers_frac"]) if lane in ("analysers", "edu") else float(C["optional_frac"])
    for w in ("5h", "24h", "7d"):
        line = float(L[w]) * m * frac
        held = X["other"][w]
        if X["u" + w] + est + held > line:
            return False, "capacity %s %.2f/%.2f%s" % (w, X["u" + w], line, (" (%.2f held for missions)" % held) if held else "")
    if lane in OPTIONAL_LANES:
        if X["owed"] is None:
            return False, "owed work unknown"
        owed = max(0.0, X["owed"] - X["miss_total"])
        line = float(L["24h"]) * m
        if owed and X["u24h"] + est + X["other"]["24h"] + owed > line:
            return False, "owed work first (%.2f owed, %.2f room)" % (owed, line - X["u24h"] - X["other"]["24h"])
    return True, None


def _mids(job):
    return [x.strip() for x in str(job or "").split(",") if x.strip()]


def decide_new(lane, payer, est, job=None, now=None):
    """read-only: what the new ledgers would decide now (for the shadow and closed())"""
    now = now or time.time()
    try:
        st = _load()
        if st.get("blind"):
            return False, "ledger blind (%s)" % st["blind"]
        return _decide(lane, payer, est, _ctx(st, now, _mids(job), lane))
    except Exception as e:
        return False, "guard error (%s)" % str(e)[:80]


def _reserve_new(lane, model, payer, est, job):
    try:
        with _lock():
            st = _load()
            if st.get("blind"):
                return None, "ledger blind (%s)" % st["blind"]
            ok, why = _decide(lane, payer, est, _ctx(st, time.time(), _mids(job), lane))
            if not ok:
                _save(st)
                return None, why
            rid = uuid.uuid4().hex[:12]
            st["res"][rid] = {"t": time.time(), "lane": lane, "payer": payer, "usd": est, "pid": os.getpid()}
            _save(st)
            return rid, None
    except Exception as e:
        return None, "guard error (%s)" % str(e)[:80]


def _shadow_log(lane, payer, est, old_ok, old_why, new_ok, new_why):
    try:
        with open(_f("SHADOW_LOG"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": int(time.time()), "lane": lane, "payer": payer, "est": round(est, 4), "old": int(bool(old_ok)),
                                "new": int(bool(new_ok)), "wo": old_why, "wn": new_why}) + "\n")
    except Exception:
        pass


# ---------------------------------------------------------------- per-mission reservations (API)
def mission_reserve(mid, exec_usd, verify_usd=0.0, deps_usd=0.0, recovery=0.3, deadline=None, payer="plan", lane="jobs", note=""):
    """hold what an accepted mission needs until its deadline. Calling it again for the same mission RE-ESTIMATES (what is
    already consumed stays). -> (True, record) or (False, why). With capacity_mode not "on" the record is kept and the
    answer is always True (a refusal it would give is in record["would_refuse"])."""
    mid = str(mid)
    if payer not in ("plan", "cash"):
        return False, "payer must be plan or cash"
    total = round((float(exec_usd) + float(deps_usd) + float(verify_usd)) * (1.0 + float(recovery)), 4)
    now = time.time()
    try:
        with _lock():
            st = _load()
            d = _miss_load(now)
            C = capcfg()
            others = sum(_remaining(r) for k, r in d["m"].items() if k != mid and r.get("payer", "plan") == payer)
            days = max(1.0, (float(deadline) - now) / 86400.0) if deadline else 1.0
            cur = d["m"].get(mid) or {}
            need = max(0.0, total - float(cur.get("consumed") or 0))
            why = None
            if payer == "plan":
                L = learned()
                lim = _active_limit("claude_plan", now)
                if lim and deadline and float(deadline) <= float(lim["until"]):
                    why = "the plan is resting until %s - after this deadline" % _hhmm(float(lim["until"]))
                cap = float(L["24h"]) * (1.0 - float(C["margin"])) * float(C["mission_share"]) * days
            else:
                cc = float(cfg()["ceilings"].get("cash_usd_day") or 0)
                cap = (cc * days - _used(st, "cash_usd_day")) if cc else 1e9
            if not why and others + need > cap:
                why = "no room before the deadline: %.2f held for other missions + %.2f asked > %.2f" % (others, need, cap)
            if why and capacity_mode() == "on":
                return False, why
            rec = dict(cur)
            rec.update(mid=mid, payer=payer, lane=lane, exec=float(exec_usd), deps=float(deps_usd), verify=float(verify_usd),
                       recovery=float(recovery), total=total, deadline=float(deadline) if deadline else None, note=str(note)[:80],
                       t=rec.get("t") or now, updated=now, estimates=int(rec.get("estimates") or 0) + 1)
            rec.setdefault("consumed", 0.0)
            if why:
                rec["would_refuse"] = why
            else:
                rec.pop("would_refuse", None)
            d["m"][mid] = rec
            _jsave(_f("RES_FILE"), d)
            return True, dict(rec, remaining=round(_remaining(rec), 4))
    except Exception as e:
        return False, "guard error (%s)" % str(e)[:80]


def mission_consume(mid, usd):
    """book capacity a mission used outside the cost log (calls with its id in "job" are booked automatically)"""
    try:
        with _lock():
            d = _miss_load()
            r = d["m"].get(str(mid))
            if not r:
                return False
            r["consumed"] = round(float(r.get("consumed") or 0) + float(usd), 6)
            _jsave(_f("RES_FILE"), d)
            return True
    except Exception:
        return False


def mission_release(mid, why="done"):
    """completion, cancellation: what is still held goes back to everyone"""
    try:
        with _lock():
            d = _miss_load()
            r = _miss_close(d, str(mid), why)
            _jsave(_f("RES_FILE"), d)
            return bool(r)
    except Exception:
        return False


def mission_status(mid=None):
    try:
        d = _miss_load()
        out = {k: dict(r, remaining=round(_remaining(r), 4)) for k, r in d["m"].items() if mid is None or k == str(mid)}
        return out.get(str(mid)) if mid is not None else out
    except Exception as e:
        return {"error": str(e)[:80]}


# ---------------------------------------------------------------- status, work room, efficiency, shadow report
def capacity_status(st=None):
    st = st or _load()
    now = time.time()
    X = _ctx(st, now, [], "talk")
    L, C = X["L"], X["C"]
    m = 1.0 - float(C["margin"])
    return {"mode": capacity_mode(),
            "learned": {k: L.get(k) for k in ("5h", "24h", "7d", "normal_24h", "runaway", "n", "src")},
            "use": {w: round(X["u" + w], 2) for w in ("5h", "24h", "7d")},
            "lines": {cls: {w: round(float(L[w]) * m * f, 2) for w in ("5h", "24h", "7d")}
                      for cls, f in (("optional", float(C["optional_frac"])), ("analysers_edu", float(C["analysers_frac"])),
                                     ("jobs", 1.0 / m))},
            "limit_now": X["lim"], "held_for_missions": {k: round(v, 2) for k, v in X["other"].items()},
            "missions": len(_miss_load(now)["m"])}


def _work_room_new():
    try:
        st = _load()
        if st.get("blind"):
            return {"usd": 0.0, "steps": 0, "back_s": 600, "blind": st["blind"]}
        now = time.time()
        X = _ctx(st, now, [], "jobs")
        if X["lim"]:
            return {"usd": 0.0, "steps": 0, "back_s": max(60, int(float(X["lim"]["until"]) - now)), "why": "provider limit"}
        room, back = 1e9, 0
        want = 20 * STEP_USD
        for w in ("5h", "24h", "7d"):
            r = max(0.0, float(X["L"][w]) - X["u" + w] - X["other"][w])
            if r < room:
                room = r
                back = 0 if r >= want else (_W[w] if w == "7d" else _back_w(st, _W[w], r, want, now))
        return {"usd": round(room, 2), "steps": int(room / STEP_USD), "back_s": back}
    except Exception:
        return {"usd": 0.0, "steps": 0, "back_s": 600, "blind": "guard error"}


def _back_w(st, win, room, want, now):
    got = room
    for h in sorted(int(x) for x in (st.get("hours") or {}) if int(x) + HOUR > now - win):
        got += float(st["hours"][str(h)].get("plan", 0.0))
        if got >= want:
            return max(0, int(h + HOUR + win - now))
    return win


def efficiency(hours=24, rows=None):
    """plan-equivalent USD as a METRIC: per lane and per job - cost, calls, failures, wasted calls, latency, repeats"""
    rows = rows if rows is not None else _tail_rows(hours * 3600)
    lanes, jobs, runs = {}, {}, {}
    for j in rows:
        ln = j.get("lane") or lane_of(j.get("src"), j.get("tag"), j.get("job"))
        a = lanes.setdefault(ln, {"usd": 0.0, "calls": 0, "fails": 0, "refused": 0, "wasted_usd": 0.0, "ms": [], "repeat_fails": 0})
        if j.get("skip"):
            a["refused"] += 1
            continue
        u = float(j.get("usd") or 0)
        a["calls"] += 1
        a["usd"] += u
        if j.get("ms"):
            a["ms"].append(float(j["ms"]))
        src = str(j.get("src") or "")
        if j.get("err"):
            a["fails"] += 1
            a["wasted_usd"] += u
            k = (src, str(j["err"])[:60])
            runs[src] = (k, runs.get(src, (None, 0))[1] + 1) if runs.get(src, (None, 0))[0] == k else (k, 1)
            if runs[src][1] == 3:
                a["repeat_fails"] += 1
        else:
            runs.pop(src, None)
        for mid in _mids(j.get("job")) or ["-"]:
            b = jobs.setdefault(mid, {"usd": 0.0, "calls": 0, "fails": 0})
            b["usd"] += u / max(1, len(_mids(j.get("job"))))
            b["calls"] += 1
            b["fails"] += bool(j.get("err"))
    for a in lanes.values():
        a["ms_median"] = int(_med(a["ms"])) if a["ms"] else None
        del a["ms"]
        a["usd"], a["wasted_usd"] = round(a["usd"], 2), round(a["wasted_usd"], 2)
    top = sorted(jobs.items(), key=lambda kv: -kv[1]["usd"])[:10]
    return {"hours": hours, "lanes": lanes, "top_jobs": {k: dict(v, usd=round(v["usd"], 2)) for k, v in top}}


def shadow_report(hours=24):
    out = {}
    t0 = time.time() - hours * 3600
    try:
        for raw in open(_f("SHADOW_LOG"), "rb"):
            for j in _fast_rows(raw):
                if float(j.get("t") or 0) < t0:
                    continue
                a = out.setdefault(j["lane"], {"old_refused": 0, "new_allows": 0, "still_refused": 0, "old_allowed": 0, "new_refuses": 0})
                if not j["old"]:
                    a["old_refused"] += 1
                    a["new_allows" if j["new"] else "still_refused"] += 1
                else:
                    a["old_allowed"] += 1
                    a["new_refuses"] += 0 if j["new"] else 1
    except FileNotFoundError:
        pass
    return out


def replay(hours=24, counterfactual=False, rows=None, owed_usd=None, now=None):
    """READ-ONLY offline shadow on the real cost log: every guarded call of the last 'hours' -> what the old guard did
    (row written: allowed; skip=ceiling: refused) and what the new ledgers would have decided at that moment (learning,
    limit signals and usage rebuilt from the rows before it). No mission existed yet; owed work = today's count."""
    now = now or time.time()
    C = capcfg()
    rows = rows if rows is not None else _tail_rows((float(C["learn_days"]) + 8) * 86400 + hours * 3600)
    if owed_usd is None:
        try:
            owed_usd = __import__("kino_commit").owed_steps() * STEP_USD
        except Exception:
            owed_usd = 0.0
    import bisect
    U = _Use(rows)
    cash_pts = sorted((float(j.get("t") or 0), float(j.get("usd") or 0)) for j in rows
                      if payer_of(j.get("m"), j.get("api")) == "cash" and float(j.get("usd") or 0) > 0)
    cts = [p[0] for p in cash_pts]
    ccum = [0.0]
    for p in cash_pts:
        ccum.append(ccum[-1] + p[1])
    sig = []                                 # (t, until, kind) plan signals, and the success times that clear them
    for j in rows:
        s = limit_of(j)
        if s and s[0] == "claude_plan":
            sig.append((s[3], s[2], s[1]))
    sig.sort()
    sts = U.ts
    extra_t, extra_u = [], []
    cash_cap = float(cfg()["ceilings"].get("cash_usd_day") or 0)
    Lc = {}
    res = {}
    t0 = now - hours * 3600
    for j in rows:
        t = float(j.get("t") or 0)
        if t < t0 or t >= now:
            continue
        payer = payer_of(j.get("m"), j.get("api"))
        if payer == "free" or j.get("skip") not in (None, "ceiling"):
            continue
        lane = j.get("lane") or lane_of(j.get("src"), j.get("tag"), j.get("job"))
        old_ok = j.get("skip") is None
        est = float(j.get("usd") or 0) or estimate(lane, j.get("m"))
        hk = int(t // HOUR)
        if hk not in Lc:
            Lc[hk] = _learn_from(rows, hk * HOUR, C, U=U)
        L = Lc[hk]
        lim = None
        k = bisect.bisect_left(sig, (t,)) - 1
        while k >= 0 and lim is None:
            st_, un_, kd_ = sig[k]
            if un_ > t:
                # cleared by a successful plan call after the signal?
                if bisect.bisect_right(sts, t - 1e-6) - bisect.bisect_right(sts, st_) <= 0:
                    lim = {"kind": kd_, "until": un_}
            break
        xe = lambda w: sum(u for tt, u in zip(extra_t, extra_u) if t - w <= tt < t) if extra_t else 0.0
        X = {"C": C, "L": L, "u5h": U.win(t, _W["5h"]) + xe(_W["5h"]), "u24h": U.win(t, _W["24h"]) + xe(_W["24h"]),
             "u7d": U.win(t, _W["7d"]) + xe(_W["7d"]), "lim": lim, "own": {"plan": 0.0, "cash": 0.0},
             "other": {"5h": 0.0, "24h": 0.0, "7d": 0.0, "cash": 0.0}, "miss_total": 0.0, "owed": owed_usd,
             "cash_used": ccum[bisect.bisect_left(cts, t)] - ccum[bisect.bisect_left(cts, t - 86400)], "cash_cap": cash_cap}
        new_ok, why = _decide(lane, payer, est, X)
        a = res.setdefault(lane, {"old_refused": 0, "new_allows": 0, "still_refused": 0, "old_allowed": 0, "new_refuses": 0,
                                  "why_still": {}, "why_new_refuses": {}, "new_allows_distinct": set()})
        if not old_ok:
            a["old_refused"] += 1
            if new_ok:
                a["new_allows"] += 1
                a["new_allows_distinct"].add((str(j.get("src")), int(t // 600)))
                if counterfactual and payer == "plan":
                    extra_t.append(t)
                    extra_u.append(est)
            else:
                a["still_refused"] += 1
                r = why.split(" ")[0] + " " + (why.split(" ")[1] if why.startswith(("capacity", "provider")) else "")
                a["why_still"][r.strip()] = a["why_still"].get(r.strip(), 0) + 1
        else:
            a["old_allowed"] += 1
            if not new_ok:
                a["new_refuses"] += 1
                r = why.split(" ")[0] + " " + (why.split(" ")[1] if why.startswith(("capacity", "provider")) else "")
                a["why_new_refuses"][r.strip()] = a["why_new_refuses"].get(r.strip(), 0) + 1
    for a in res.values():
        a["new_allows_distinct"] = len(a["new_allows_distinct"])
    last = Lc[max(Lc)] if Lc else None
    return {"hours": hours, "counterfactual": counterfactual, "owed_usd": round(owed_usd, 2), "lanes": res,
            "learned_at_end": {k: last.get(k) for k in ("5h", "24h", "7d", "normal_24h", "runaway", "n", "src")} if last else None}


if __name__ == "__main__":
    import sys
    a = sys.argv[1:]
    if a[:1] == ["replay"]:
        print(json.dumps(replay(float(a[1]) if len(a) > 1 else 24, counterfactual="cf" in a), indent=1))
    elif a[:1] == ["shadow"]:
        print(json.dumps(shadow_report(float(a[1]) if len(a) > 1 else 24), indent=1))
    elif a[:1] == ["efficiency"]:
        print(json.dumps(efficiency(float(a[1]) if len(a) > 1 else 24), indent=1))
    elif a[:1] == ["learn"]:
        _learn_now()
        print(json.dumps(_LEARN["mem"], indent=1))
    else:
        print(json.dumps(status(), indent=1))

