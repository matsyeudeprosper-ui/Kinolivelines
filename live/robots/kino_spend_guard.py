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
import json, os, time, uuid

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


def reserve(lane, model, api=False, usd=None):
    """-> (reservation id, None) when the call may run, (None, reason) when a ceiling would be passed.
    Free payers always pass (0 per call). Never raises. 2026-12-09 (owner): FAIL-CLOSED - a broken guard refuses
    (robot_warm then answers a waiting member through the zero-cost chain; a background engine skips its turn)."""
    payer = payer_of(model, api)
    if payer == "free":
        return "free", None
    C = cfg()
    if not C["enabled"]:
        return "off", None
    est = float(usd if usd is not None else estimate(lane, model))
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
    return out


def work_room():
    """how much work for people he can still do today, so he knows BEFORE he promises:
    {"usd": room left for the jobs lane, "steps": about that many work steps, "back_s": seconds until the day starts again}"""
    try:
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
        st = _load()
        return any(cap and _used(st, key) >= cap for key, cap in _applies(lane, payer))
    except Exception:
        return False


def headroom(key="total_usd_day"):
    s = status()["ceilings"].get(key) or {}
    return round(float(s.get("cap") or 0) - float(s.get("used") or 0), 2)


if __name__ == "__main__":
    print(json.dumps(status(), indent=1))
