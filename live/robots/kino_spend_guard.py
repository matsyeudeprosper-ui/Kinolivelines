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
import json, math, os, re, threading, time, uuid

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
    "desk_usd_day": 15.0,        # 12-22 night: 5 of it moved to matchmaking (desk measured 7.7 USD in the last 24 h)        # measured 12-07: 19 USD; 30 d avg 9.8
    # 2026-12-08 (owner review, point 3: "Education must receive meaningful, protected capacity within the existing authorised
    # resources"; measured: 0 experiences - study only ran when the WHOLE day had room, and the day was full by 09:39 UTC).
    # Education's own share, TAKEN OUT of the inner lane (inner may use inner_usd_day minus this): no ceiling is raised.
    "edu_usd_day": 2.0,
    # 2026-12-16 (owner ONE KINO #6 "close the gap between thinking and doing"; 12-15 tests: 18 turns of his planner - the
    # place where he decides to prepare something for a person - were refused because idle rumination had used the inner
    # lane first). The planner's own protected share, TAKEN OUT of the inner lane like education: no ceiling is raised.
    # Measured: 204 planner calls = 1.96 USD in 7 days.
    "planner_usd_day": 1.0,
    # 2026-12-18 (owner yes, after the 24 h report: "no lessons saved"): his LEARNING from what he lived - insights, ways that
    # work, field knowledge, lessons from people, reflection - was refused 205 times in 24 h (the day was full before it ran;
    # last insight saved 16/12). Its own small protected share, TAKEN OUT of the inner lane; measured 0.2-2.2 USD/day (14 d,
    # median ~0.7). It does not wait for the day's total (that is what starved it) - only its own ceiling + the cash one.
    "learn_usd_day": 1.5,
    # 2026-12-18 (owner: "a protected $1/day plan-equivalent reading budget for the 48-hour demand acquisition test, within
    # our existing overall budget"): kino_demand reads public requests every 15 min - its own share, taken OUT of inner.
    "demand_usd_day": 18.0,        # 12-24 eve owner "everything goes higher": match part 8 -> 12        # 12-24 owner: match part 7 -> 8        # 12-22 night: + the matchmaking part (5.0), taken from desk_usd_day (20 -> 15): rebalanced, no total raised         # 12-18 owner: "go strong" - more reading so more leads are found (was 1)
    # 2026-12-19 (owner: "Split please. And more budget to finding demand"): one activity of the hunt can no longer eat the
    # others' room (the search hunt + contact research spent 2.7 of 3.0 and the live stream stopped judging from 13:00 UTC).
    # Each part has its own ceiling inside demand_usd_day (= their sum, raised from 3.0). Which part = demand_part(caller).
    "demand_stream_usd_day": 0.5,      # 12-23 b: 1.0 -> 0.5 for the commerce part (used 0.22)      # 12-23 (owner pt 5: reallocate from underused shares, total unchanged): 2.5 -> 1.0 (used 0.22 on 12-22)      # the live Bluesky stream's judgement of its best posts
    "demand_hunt_usd_day": 1.0,        # 12-23 b: 1.5 -> 1.0 for the commerce part (used 0.22)        # 12-23: 2.5 -> 1.5 (used 0.22 on 12-22)        # the search hunt (plan, scan, qualify, context) - finding customers
    # 12-23 b (owner pt 7: "give commercial decisions and outbound execution genuinely protected model capacity"): his
    # decisions on teammates' opportunities (the commercial inbox, the Bridge round) were booked to "contacts" and refused
    # at 2.51/2.50 with 10 opportunities waiting. Their own part (stream -0.5, hunt -0.5, match -0.5); sum of parts still 13.0.
    "demand_commerce_usd_day": 1.5,
    "demand_contacts_usd_day": 2.5,    # 12-23: 2.0 -> 2.5 (full on 12-22: 1.98 of 2.0)    # 12-23: 2.0 -> 2.5 (full on 12-22: 1.98 of 2.0)    # checking a lead's source page and finding its public contact
    "demand_suppliers_usd_day": 0.5,   # 12-23: 1.0 -> 0.5 (used 0.02 on 12-22)
    "demand_match_usd_day": 12.0,      # 12-24 eve owner: "Yes everything goes higher" (8 -> 12)      # 12-24 owner: "Raise to $8" (6.00 of 7.00 used by 14:45 UTC; demand total 13 -> 14)      # 12-23 b: 7.5 -> 7.0 for the commerce part (6.09 used in 24 h)       # 12-23 (owner pt 5): 5.0 -> 7.5 (4.99 of 5.0 on 12-22); sum of parts still 13.0       # 12-22 night: matchmaking (read, match, context, research answers) - measured 0.93 USD/24 h
                                       # while starved by the hourly quota; 5 = room for the 300-profile backlog + 24/7 rounds   # supplier development: verifying suppliers, their terms and contacts
    # 2026-12-18 (owner: "Answering leads should be highest priority right now. So allocate enough budget for it, dedicated
    # budget even so we are not interrupted at all"): the sittings where he answers a public request (agenda apply:) and
    # carries on with a lead who answered (lead:) - their own ceiling, NOT waiting for the day's total or the jobs room.
    # Measured: a work sitting ~0.5-1.5 USD; 10 USD = 7+ sittings a day, far above the 3 offers/day he may send.
    "leads_usd_day": 30.0,         # 12-18 owner: "as many as possible" - 30 offers/day at ~1 USD a sitting (was 10)
    # 2026-12-08 (owner, after a member's gallery promised "before 18 h" sat blocked at the ceiling): "A promise must be
    # done, don't let the ceiling break that rule for any user." Work a member is waiting for (the jobs lane) may go this
    # far past the point where the engines stop. Members' replies keep their own reserve ABOVE it (they never pay for it).
    "promise_usd_day": 20.0,
}
# 2026-12-09 (owner: "Prioritise urgent customer requests and existing commitments over optional activities"): these lanes
# wait while the work owed to people (whole missions incl. verification, + a recovery margin, due in the next 36 h) would
# no longer fit. talk (a member's reply), analysers (run because a member wrote) and jobs (the owed work itself) never wait.
OPTIONAL_LANES = ("inner", "edu", "desk", "planner")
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
LEARN = ("kino_three:settle", "kino_ways:learn", "kino_fields:learn", "kino_social:lessons_night", "kino_mind:reflect",
         # 2026-12-18 (owner testing demand-finding): his reading of the people he scouts (who asks for help) - refused 40 of 41
         # times on 17-18/12 by the day total, so nobody new was ever met; costs under 0.05 USD a day, rides in this small share
         "kino_friends:sense")
MEMORY = ("kino_commit:", "kino_said:", "kino_episodes:", "kino_life:story", "kino_mind:member_portrait",
          # ... and the two readers that run INSIDE a reply (meaning, feeling): ~0.80 USD/day together; capping them would make
          # him misread a person mid-conversation
          "kino_read:", "kino_psyche:appraise")


DEMAND_PARTS = (("stream", ("kino_jetstream:",)), ("suppliers", ("kino_suppliers:",)),
                # 12-22 night (owner: "give matchmaking its own protected allocation ... hunting, matching, verification and
                # commercial conversations cannot exhaust each other's"): it was booked as "hunt" and shared its 2.5 USD
                ("match", ("kino_match:",)),
                ("commerce", ("kino_inbox:", "kino_coordination:")),   # 12-23 b: his decisions on teammates' opportunities
                ("contacts", ("kino_contact_find:", "kino_partner_leads:", "kino_source_check:")))


def demand_part(src):
    """which part of the demand lane a call belongs to, by its caller (file:function) -> stream|suppliers|contacts|hunt"""
    src = str(src or "")
    for part, pre in DEMAND_PARTS:
        if src.startswith(pre):
            return part
    return "hunt"


def lane_of(src="", tag="", job="", member=False):
    src, tag, job = str(src or ""), str(tag or ""), str(job or "")
    if job == "build":
        return "build"          # 2026-12-09 (owner: "we are building, we should not be limited by that - it's Kino who should"):
                                # the engineer's evals - plan only, booked apart, never counted in Kino's room (nor limited by it)
    if tag == "kino_validate.log":
        return "build"          # 2026-12-19: the engineer's lead-validation runs (review/stream/validation) - they were booked to
                                # "demand" and ate the live stream's paced share (stream silent 47 min); an eval is build
    if job == "edu":
        return "edu"
    if src.startswith("kino_board:think"):
        return "planner"           # 2026-12-16: his planner for people's needs - its own share (see planner_usd_day; "plan" is the payer name)            # 2026-12-08: his education has its own protected share (it was booked as work for people)
    if str(job or "").startswith(("agenda:apply:apply:", "agenda:customer:lead:", "agenda:follow:lead:")):
        return "leads"             # 2026-12-18: answering leads - its own dedicated share (leads_usd_day)
    if job and job not in ("fairuse", "media"):
        return "jobs"
    if src.startswith("kino_commerce:"):
        return "leads"             # 2026-12-23 (owner pt 8: "sufficient protected model capacity without starving matchmaking"):
                                   # reading a real person's sale was booked "inner" and refused when the day filled; it is
                                   # the same work as answering leads (30 USD share, ~2 used/day) - never the matchmaking share
    if src.startswith("kino_fb:"):
        return "leads"             # 2026-12-20 (owner: Kino talks with Facebook prospects himself): answering a prospect = the leads share
    if src.startswith("kino_delegate:_fit_ask"):
        return "talk"              # 2026-12-20 (owner went with the recommendation): the check of a helper's own rules before a job
                                   # is part of answering - in the inner lane it was refused whenever the day was full, and then failed open
    if src.startswith("kino_suppliers:_sup_ask_live"):
        return "leads"             # 2026-12-23 b (owner pt 6): checking a provider FOR a request in progress = in-progress
                                   # commercial work, same share as _ask_live below (never the 0.5 USD registry part)
    if src.startswith("kino_coordination:_ask_urgent"):
        return "leads"             # 2026-12-23 night (owner pt 5): his decision on a teammate's message / a live deal - never
                                   # refused because background scans spent the commerce part (3 Bridge messages retried 4x)
    if src.startswith("kino_form:"):
        return "leads"             # 2026-12-23 night (owner: "Approved ... contact-form sending"): filling one business's enquiry
                                   # form for a request in progress = sending an offer, same share as answering leads
    if src.startswith("kino_match:_ask_live"):
        return "leads"             # 2026-12-23 dispatcher (owner pt 7: "do not allow the remaining budget threshold to freeze
                                   # genuine commercial opportunities already in progress. Reserve sufficient capacity for
                                   # dispatch, provider recruitment, negotiations and conversions"): a request already being
                                   # worked on is the same work as answering leads (30 USD share, ~2 used/day); new profiles
                                   # stay on the matchmaking share. Same total ceiling.
    if src.startswith(("kino_demand:", "kino_jetstream:", "kino_partner_leads:", "kino_source_check:", "kino_contact_find:",
                       "kino_suppliers:", "kino_match:", "kino_inbox:", "kino_coordination:")):   # 12-22: matchmaking is the same commercial hunt (its own _ask now)
        # 12-19: the live stream, the radar source check and contact research are the same hunt, same share (owner yes 12-19:
        # they were booked as inner life and refused all day behind the full total, so Muse's hot leads were never researched)
        return "demand"            # 2026-12-18: the commercial demand hunt - its own protected share (demand_usd_day)
    if src.startswith(LEARN):
        return "learn"             # 2026-12-18: his learning from what he lived - its own protected share (learn_usd_day)
    if any(src.startswith(a) for a in MEMORY):
        return "talk"           # his memory of a conversation is part of the conversation (owner: never sacrifice memory)
    if any(src.startswith(a) for a in ANALYSERS):
        return "analysers"
    # 2026-12-07: a homepage visitor's reply (kino_meet) is talk too - small model, its own hard caps in kino_meet
    # 2026-12-19 (owner screenshot: "draw it now" -> nothing; kino_draw was booked as inner life and refused behind the full
    # total since 12-18 - 6 drawings promised to people never came): a picture a person asked for is part of the conversation
    if src.startswith(("kino_one:turn", "robot_chat", "kino_meet:", "kino_mail:_check_asked", "kino_draw:")) or (member and member_of(tag)):
        return "talk"
    # 2026-12-08 (owner screenshot: a job card said only "Ta demande / Reçue, je m'y mets" for hours): naming a job, its plan,
    # its stage and its language were booked as his inner life - that share was used up, so every new card stayed blank.
    # They are work for the person: the jobs lane (same total ceiling, no increase of any cap).
    # 2026-12-10 (owner e2e test): the one small reading that SIZES a new job (haiku, ~0.002 USD) was booked to the jobs lane;
    # with that lane full of money held for running missions, every new request stayed "the job's size could not be read" and
    # the person got a promise with no job behind it. Sizing is how he answers the person: the conversation lane.
    if src.startswith("kino_missions:_estimate_read"):
        return "talk"
    if src.startswith("kino_missions:"):
        return "jobs"
    # 2026-12-09 (owner: "Commercial replies and warm opportunities must take priority"): customer business (sales replies,
    # offers, the register; judging a paid bounty) is work that earns - it never waits behind his optional desk work. Same total ceiling.
    # 12-16 (owner: digital service business, 7-day experiment): his once-a-day commercial strategy review (~0.03 USD) is part
    # of the business, not optional inner life - it was skipped all night behind the closed inner share
    if src.startswith(("kino_sales", "kino_register", "kino_bounty", "kino_income", "kino_mail", "kino_strategy")):   # 12-10: + his mails to people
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
    for k in (ln, py if ln != "build" else None, "total" if py != "free" and ln != "build" else None,
              "demand_" + demand_part(j.get("src")) if ln == "demand" else None):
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
        # 2026-12-09 (per provider): a successful call of ANY provider clears that provider's own limit - Codex / free
        # backups cost 0, so "it answered" (out > 0) counts as well as a priced call
        ok_plan = provider_of(j.get("m"), j.get("api")) if (float(j.get("usd") or 0) or int(j.get("out") or 0) > 0) \
            and not j.get("err") and not j.get("skip") else None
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


def account_test(line):
    """2026-12-11 (catalogue certification): a test account's call - its job's own consumption and the provider's limit
    words are booked (the plan is shared, a limit is real), the day's ledger and Kino's budget never"""
    try:
        j = json.loads(line) if isinstance(line, str) else dict(line)
        j = dict(j, job=j.get("for_job") or "")
        sig = limit_of(j)
        ok_plan = provider_of(j.get("m"), j.get("api")) if (float(j.get("usd") or 0) or int(j.get("out") or 0) > 0)             and not j.get("err") and not j.get("skip") else None
        _cap_account(j, sig, ok_plan)
    except Exception:
        pass


def _applies(lane, payer, part=None):
    keys = []                    # (ceiling key, how much of it this lane may use)
    C = cfg()["ceilings"]
    if payer == "cash":
        keys.append(("cash_usd_day", float(C.get("cash_usd_day") or 0)))
    if payer != "free":
        tot = float(C.get("total_usd_day") or 0)
        pro = float(C.get("promise_usd_day") or 0)
        eng = max(0.0, tot - float(C.get("talk_reserve_usd") or 0))       # where the engines stop
        edu = float(C.get("edu_usd_day") or 0) + float(C.get("planner_usd_day", 1.0) or 0) + float(C.get("learn_usd_day", 1.5) or 0) + min(1.0, float(C.get("demand_usd_day", 1.0) or 0))   # these shares come out of inner
        if lane == "learn":      # 2026-12-18: its own ceiling only (see learn_usd_day) - the day's total is what starved it
            keys.append(("learn_usd_day", float(C.get("learn_usd_day", 1.5) or 0)))
            return keys
        if lane == "leads":      # 2026-12-18: owner's dedicated budget for answering leads - its own ceiling only
            keys.append(("leads_usd_day", float(C.get("leads_usd_day", 30.0) or 0)))
            return keys
        if lane == "demand":     # 2026-12-18: same rule - its own ceiling only (+ the cash one), the owner's protected 1 USD/day
            keys.append(("demand_usd_day", float(C.get("demand_usd_day", 3.0) or 0)))   # 12-18: 1 USD of it from inner, the rest on top
            if part and C.get("demand_%s_usd_day" % part):          # 12-19: and its own part's ceiling
                keys.append(("demand_%s_usd_day" % part, float(C["demand_%s_usd_day" % part])))
            return keys
        # education's share is PROTECTED: a busy day of other engines cannot use it up before he has studied - it runs to
        # the same line as work for people; its own small ceiling, and owed work first (reserve), keep it in its place
        keys.append(("total_usd_day", 0.0 if not tot else tot + pro if lane == "talk" else eng + pro if lane in ("jobs", "edu", "planner") else eng))
        if lane in ("analysers", "inner", "desk"):
            keys.append((lane + "_usd_day", max(0.0, float(C.get(lane + "_usd_day") or 0) - (edu if lane == "inner" else 0.0))))
        if lane == "edu":
            keys.append(("edu_usd_day", float(C.get("edu_usd_day") or 0)))
        if lane == "planner":
            keys.append(("planner_usd_day", float(C.get("planner_usd_day", 1.0) or 0)))
    return keys


def _used(st, key):
    k = key[:-len("_usd_day")]
    spent = float(st["spent"].get(k, 0.0))
    res = 0.0
    for v in st["res"].values():
        if k == "total" and v["payer"] != "free" or k == "cash" and v["payer"] == "cash" or k == v["lane"] and v["payer"] != "free" \
                or v.get("part") and k == "demand_" + v["part"] and v["payer"] != "free":
            res += float(v["usd"])
    return spent + res


def estimate(lane, model):
    E = cfg()["est"]
    return float((E["talk"] if lane == "talk" else E["other"]).get(str(model), 0.03))


TALK_WAIT_S = 3.0      # 2026-12-15 night (owner #3): a member's turn on the PLAN never waits longer than this on the guard


def _log_unguarded(line):
    try:
        with open(os.path.join(HERE, "kino_spend_guard.log"), "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), line))
    except Exception:
        pass


def reserve(lane, model, api=False, usd=None, job=None, provider=None, purpose=None):
    """2026-12-15 night (owner #3: "Fix the 13-15 min reply delays"): on 12-15 12:03-12:15 UTC the disk froze and one
    release held this guard's lock 682 s - every member's turn queued behind it. A talk turn on the plan (no real money)
    now waits at most TALK_WAIT_S: past that it goes ahead, logged UNGUARDED (the plan's own limit still holds it; real money
    and background lanes keep the fail-closed wait-or-skip). The late reservation, when it lands, is released at once."""
    if lane != "talk" or payer_of(model, api) != "plan":
        return _reserve(lane, model, api, usd, job, provider, purpose)
    import threading as _th
    box = {}

    def _go():
        box["r"] = _reserve(lane, model, api, usd, job, provider, purpose)
        if box.get("late") and box["r"][0] not in (None, "free", "off", "error"):
            release(box["r"][0], wait=False)
    t = _th.Thread(target=_go, daemon=True, name="sg_reserve")
    t.start()
    t.join(TALK_WAIT_S)
    if "r" in box:
        return box["r"]
    box["late"] = True
    if "r" in box:                         # it landed between the join and the flag: the normal answer
        return box["r"]
    _log_unguarded("UNGUARDED talk %s - the guard did not answer in %.0fs, the turn goes ahead on the plan" % (model, TALK_WAIT_S))
    return "unguarded", None


def _reserve(lane, model, api=False, usd=None, job=None, provider=None, purpose=None):
    """-> (reservation id, None) when the call may run, (None, reason) when a ceiling would be passed.
    Free payers always pass (0 per call). Never raises. 2026-12-09 (owner): FAIL-CLOSED - a broken guard refuses
    (robot_warm then answers a waiting member through the zero-cost chain; a background engine skips its turn).
    2026-12-09 (owner #1/#2): capacity_mode "shadow" logs what the new ledgers would decide next to this one (this one
    still decides); "on" lets the new ledgers decide (cash ceiling + provider capacity + mission reservations).
    2026-12-09 (owner: controlled rollout): "on" + "capacity_lanes": [...] - the new ledgers decide only those lanes, the
    old guard the rest; both decisions are logged for every lane. provider: who really serves the call (default from the
    model: claude_plan / claude_api; robot_warm says openai_api) - each provider's own limit window is its own.
    purpose: what the call is for (caller + a hash of its prompt) - the repeat guard of the new ledgers."""
    payer = payer_of(model, api)
    if payer == "free":
        return "free", None
    if lane == "build":                      # the engineer's evals: never real money, never Kino's ceilings
        return ("build", None) if payer == "plan" else (None, "build evals never use a paid route")
    C = cfg()
    if not C["enabled"]:
        return "off", None
    est = float(usd if usd is not None else estimate(lane, model))
    pv = provider or provider_of(model, api)
    mode, lanes = capacity_switch()
    if mode == "on" and (lanes is None or lane in lanes):
        rid, why = _reserve_new(lane, model, payer, est, job, pv, purpose)
        try:
            o_why = _old_check(lane, payer, est)
            _shadow_log(lane, payer, est, o_why is None, o_why, rid is not None, why, "new", pv)
        except Exception:
            pass
        return rid, why
    # 12-19: a demand call's part, from its caller (robot_warm's purpose = "file:function:hash")
    rid, why = _reserve_old(lane, payer, est, demand_part(purpose) if lane == "demand" and purpose else None)
    if mode in ("shadow", "on"):
        try:
            n_ok, n_why = decide_new(lane, payer, est, job, provider=pv, purpose=purpose)
            _shadow_log(lane, payer, est, rid is not None, why, n_ok, n_why, "old", pv)
        except Exception:
            pass
    if rid is not None:
        _repeat_note(lane, purpose)          # counted after the shadow look: a call never counts against itself
    return rid, why


def _old_why(st, lane, payer, est, part=None):
    """the old guard's decision on a loaded ledger -> None (may run) or why not. Pure (saves nothing)."""
    if st.get("blind"):
        return "ledger blind (%s)" % st["blind"]
    for key, cap in _applies(lane, payer, part):
        if cap and _used(st, key) + est > cap:
            # 2026-12-11 (watch: he read "62.64/60.00" and told the owner "it resets at 1am" - it is a rolling 24 h window and
            # room came back 30 min later): the why carries WHEN room is back, measured, so nobody guesses a reset time
            try:
                back = _back_s(st, cap, max(0.0, cap - _used(st, key)), want=est + STEP_USD)
                when = "; rolling 24 h, room back around %s UTC" % time.strftime("%H:%M", time.gmtime(time.time() + back))
            except Exception:
                when = "; rolling 24 h"
            return "%s %.2f/%.2f%s" % (key, _used(st, key), cap, when)
    if lane in OPTIONAL_LANES:
        # 2026-12-08 (owner review, point 6: "accepted commitments must receive priority over optional internal
        # activities"): his own inner activity waits while the work he owes people today would no longer fit behind it
        try:
            owed = __import__("kino_commit").owed_steps() * STEP_USD
            jcap = dict(_applies("jobs", "plan")).get("total_usd_day") or 0.0
            if owed and jcap and _used(st, "total_usd_day") + est + owed > jcap:
                return "owed work first (%.2f owed, %.2f room)" % (owed, jcap - _used(st, "total_usd_day"))
        except Exception as e:
            return "owed work unknown (%s)" % str(e)[:60]     # the owed book unknown: optional activity waits
    return None


def _old_check(lane, payer, est):
    """read-only: what the old guard would decide now (logged next to the new one when the new one decides)"""
    try:
        return _old_why(_load(), lane, payer, est)
    except Exception as e:
        return "guard error (%s)" % str(e)[:80]


def _reserve_old(lane, payer, est, part=None):
    try:
        with _lock():
            st = _load()
            why = _old_why(st, lane, payer, est, part)
            if why:
                if not st.get("blind"):
                    _save(st)
                return None, why
            rid = uuid.uuid4().hex[:12]
            st["res"][rid] = {"t": time.time(), "lane": lane, "payer": payer, "usd": est, "pid": os.getpid(),
                              **({"part": part} if part else {})}
            _save(st)
            return rid, None
    except Exception as e:
        return None, "guard error (%s)" % str(e)[:80]


def release(rid, wait=True):
    """2026-12-15 night (owner #3): off the turn's path - the reply is not held while the guard writes its file (a stuck
    disk held one release 682 s) - robot_warm passes wait=False. A late clear is safe: a reservation expires by itself after RES_TTL."""
    if not rid or rid in ("free", "off", "error", "unguarded", "build"):
        return
    if not wait:
        import threading as _th
        _th.Thread(target=release, args=(rid, True), daemon=True, name="sg_release").start()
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
        if capacity_on("jobs") and cfg()["enabled"]:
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
        if capacity_on(lane):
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
EVENTS_LOG = None                    # kino_capacity_events.jsonl  one line per provider limit / recovery / repeat episode
HARD_FILE = None                     # brain_hard_down.json        robot_warm's set-aside providers (read only here)
MISSIONS_FILE = None                 # kino_missions.json          paid-demand history for capacity_policy "dynamic" (read only)
_NAMES = {"LIMITS_FILE": "kino_provider_limits.json", "RES_FILE": "kino_reservations.json", "CAP_FILE": "kino_capacity.json",
          "SHADOW_LOG": "kino_capacity_shadow.jsonl", "COSTS": "brain_costs.jsonl", "EVENTS_LOG": "kino_capacity_events.jsonl",
          "HARD_FILE": "brain_hard_down.json", "MISSIONS_FILE": "kino_missions.json"}


def _f(name):
    return globals().get(name) or os.path.join(HERE, _NAMES[name])
CAP_DEFAULTS = {
    "pool_business": 0.20, "pool_guest": 0.15,   # 2026-12-11 (owner): free room split - prospecting / guests / members (rest)
    "margin": 0.20,            # kept free under the learned max-before-limit (unexpected exhaustion, the owner's own use)
    "optional_frac": 0.75,     # inner / desk stop at this share of the allowance
    "analysers_frac": 0.90,    # analysers and education
    "runaway_x": 3.0,          # runaway guard = this x the normal 24 h of plan-equivalent USD
    "learn_days": 14,          # history the learning reads
    "learn_last": 8,           # median of the last this-many limit episodes
    "min_episodes": 3,         # fewer than this: the old ceiling stands in
    "mission_share": 0.70,     # missions together may hold this share of a day's allowance (the rest: replies, engines)
    "paid_share": 0.30,        # 12-10: of that, kept for paid work - free missions stop before it (owner commercial model)
    # 2026-12-10 (owner: dynamic capacity) - used only when "capacity_policy" is "dynamic" (see dyn_protect below).
    # "fixed" (the default) keeps paid_share above exactly as it was. Rollback = set "capacity_policy" back to "fixed".
    "dyn_floor_jobs": 1,       # always keep room for at least this many typical paid jobs (a surprise payer)
    "dyn_floor_frac": 0.03,    # ... and never less than this share of the mission room
    "dyn_max_frac": 0.50,      # room kept for paid work NOT yet asked for never passes this share (held paid jobs: no limit)
    "dyn_q": 0.90,             # keep room for the 90th-percentile count of paid asks expected in the window
    "dyn_halflife_d": 3.0,     # paid-demand memory: an ask 3 days old counts half
    "dyn_history_d": 30,       # paid asks older than this are not read
    "dyn_quote_weight": 0.5,   # each open price card (a live negotiation) adds this many expected paid asks per day
    "dyn_recovery": 0.15,      # extra room over what held paid jobs still need (retries, under-estimates) ...
    "dyn_recovery_hit": 0.40,  # ... raised to this after a provider limit or a paid job that ran past its hold
    "dyn_recent_limit_s": 21600,  # a provider limit seen this recently counts as "recent trouble"
    "dyn_fall_halflife_s": 7200,  # demand may rise at once but falls slowly (half every 2 h): no flapping
    "dyn_person_frac": 0.25,   # one person's free jobs may hold at most this share of the free room (a first job always fits)
    "dyn_default_job_usd": 4.16,  # a typical paid job before there is history: 60+4 steps x 0.05 x 1.3
    "dyn_window_min_d": 0.25,  # the window paid asks are counted over = the free job's own time, at least 6 h ...
    "dyn_window_max_d": 3.0,   # ... at most 3 days
    # 2026-12-10 (owner: dynamic capacity) - the free-help budget (kino_economy goodwill) flexes with "dynamic" too:
    "gw_max_x": 2.0,           # the daily free-help budget may grow up to 2x when the room is idle and paid need is low
    "gw_min_x": 0.5,           # ... and shrink down to half when paid work holds or needs much of the room
    "gw_idle_lo": 0.5,         # growth starts when more than half of a day's room is neither held nor kept for paid
    "gw_idle_span": 0.3,       # ... and is full at 80 % idle
    "gw_share_lo": 0.25,       # growth only while paid work (held + kept) is under 25 % of the room, fading out by 40 %
    "gw_share_hi": 0.40,       # shrinking starts above 40 % for paid ...
    "gw_share_span": 0.30,     # ... and is full at 70 %
    "gw_person_grow": 0.5,     # one person's weekly free help grows at most +50 % (it stays the abuse guard; never shrinks)
    "lapse_grace_s": 21600,    # a reservation lapses this long after its deadline
    "learn_every_s": 1800,
    # 2026-12-09 (owner: "excessive or unproductive computation controlled"): the same caller sending the SAME prompt again
    # and again (an engine retrying a call whose answer it already threw away) - optional lanes and analysers only; a work
    # session's own loops are caught by kino_work.loop_seen, members' replies and owed work are never stopped by it
    "repeat_max": 4,           # this many identical calls ...
    "repeat_window_s": 1800,   # ... inside this window: the next ones wait until the oldest ages out
}
REPEAT_LANES = ("inner", "edu", "desk", "analysers")
LANES = ("talk", "analysers", "jobs", "inner", "edu", "desk", "planner", "learn", "demand", "leads")
_W = {"5h": 5 * 3600, "24h": 86400, "7d": 7 * 86400}
_HOLD = {"5h": 1800, "7d": 3 * 3600, "usage": 1800, "rate": 300}     # no readable reset time: look again after this
# 2026-12-09 (per provider, measured): Codex says "try again at Dec 11th, 2026 8:14 PM." (this machine's local time) - read
# as a real reset time instead of retrying it every 30 min for two days
_TRY_RE = re.compile(r"try again at\s+([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(?:(\d{4}),?\s+)?(?:at\s+)?(\d{1,2}):(\d{2})\s*([AaPp][Mm])", re.I)
_LIM_RE = re.compile(r"hit your (?:(\d+)-hour|(weekly)|usage) limit|usage limit|rate.?limit|\b429\b|too many requests", re.I)
_RESET_RE = re.compile(r"resets\s+(?:([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2}),?\s+(?:at\s+)?)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)\s*(?:\(([^)]+)\))?", re.I)
_MON = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}


def capacity_mode():
    return capacity_switch()[0]


def capacity_switch():
    """-> (mode, lanes). Read from kino_economy_config.json at EVERY call (no cache): a rollback ("capacity_mode": "shadow"
    or "off") takes effect at the next call of every process. lanes: None = every lane; a list = the new ledgers decide only
    those lanes when mode is "on" (unknown names ignored; an empty list = none)."""
    try:
        j = json.load(open(CFG, encoding="utf-8"))
        m = str(j.get("capacity_mode") or "off").lower()
        m = m if m in ("off", "shadow", "on") else "off"
        ln = j.get("capacity_lanes")
        if isinstance(ln, str):
            ln = None if ln.strip().lower() in ("", "all") else [ln]
        lanes = None if not isinstance(ln, list) else tuple(str(x) for x in ln if str(x) in LANES)
        return m, lanes
    except Exception:
        return "off", None


def capacity_on(lane=None):
    """do the new ledgers decide this lane now? lane None: only when they decide EVERY lane (for gates that do not know
    their lane, e.g. robot_warm's background day-dollar budget - kept while the rollout is partial)"""
    m, lanes = capacity_switch()
    if m != "on":
        return False
    if lanes is None:
        return True
    return lane is not None and lane in lanes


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
    if m == "ollama" or m.startswith("ollama:"):
        return "ollama"
    if m == "free" or m.startswith("free:"):
        return "free"
    return ""


def reset_at(err, t):
    """'... resets 8:50pm (America/Chicago)' / 'resets Dec 9, 10am (...)' -> epoch seconds, or None"""
    try:
        m2 = _TRY_RE.search(str(err or ""))
        if m2:
            mon, day, yr, hh, mm, ap = m2.groups()
            lt = time.localtime(float(t))
            h = int(hh) % 12 + (12 if ap.lower() == "pm" else 0)
            y = int(yr) if yr else lt.tm_year
            r = time.mktime((y, _MON[mon.lower()[:3]], int(day), h, int(mm), 0, 0, 0, -1))
            if not yr and r < float(t) - 86400:
                r = time.mktime((y + 1, _MON[mon.lower()[:3]], int(day), h, int(mm), 0, 0, 0, -1))
            return r if float(t) < r < float(t) + 8 * 86400 else None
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
        elif r.get("expires") and now > float(r["expires"]):      # 2026-12-09: a pre-check hold nobody took up
            _miss_close(d, mid, "expired", now)
    return d


def _miss_close(d, mid, why, now=None):
    r = d["m"].pop(mid, None)
    if r:
        r.update(closed=why, closed_t=int(now or time.time()))
        d["closed"] = (d.get("closed") or [])[-49:] + [r]
    return r


_VIEW = threading.local()


def _test_mid(mid):
    try:
        import kino_state as _KSt
        return _KSt.is_test_uid(_KSt.mission_uid(str(mid or "")))
    except Exception:
        return False


class _as_viewer(object):
    """2026-12-11 (owner, catalogue certification): a TEST account's job sees the real room (its test is authentic), but a
    real job never sees a test job's hold - inside this block the caller's own kind decides what is counted"""
    def __init__(self, mid):
        self.t = _test_mid(mid)

    def __enter__(self):
        self.prev = getattr(_VIEW, "test", False)
        _VIEW.test = self.t
        return self

    def __exit__(self, *a):
        _VIEW.test = self.prev


def _remaining(r):
    # 2026-12-11 (owner: "reserve room for prospecting"; 29 USD of room sat in one guest's jobs that were only WAITING on
    # her): a job waiting on its person (kino_missions sets "paused") holds nothing until it moves again - it keeps its
    # record, its total and its consumed; the hold comes back by itself when the job works again
    if r.get("paused"):
        return 0.0
    if not getattr(_VIEW, "test", False) and r.get("mid") and _test_mid(r.get("mid")):
        return 0.0                           # 12-11: a test account's hold never takes room from real work
    return max(0.0, float(r.get("total") or 0) - float(r.get("consumed") or 0))


def pool_of(who):
    """2026-12-11 (owner): whose room a FREE job uses - "business" (Kino's own prospecting and work for the owner),
    "guest" (the owner's guests, all free - their own room, they never take members' or prospecting's), or "members"."""
    w = str(who or "")
    try:
        import kino_economy as _E
        if w in _E.OWNER_UIDS:
            return "business"
        if _E.guest(w):
            return "guest"
    except Exception:
        pass
    return "members"


def pool_share(pool, C=None):
    """the share of the whole mission room a pool of FREE work may hold (paid work keeps paid_share and may use all)"""
    C = C or capcfg()
    free = 1.0 - float(C.get("paid_share") or 0.0)
    b, g = float(C.get("pool_business") or 0.0), float(C.get("pool_guest") or 0.0)
    return {"business": b, "guest": g}.get(pool, max(0.0, free - b - g))


def _wake_room(d, mid, r, now, C):
    """2026-12-11 (owner point 6: "when several waiting assignments reactivate simultaneously, their reservations must be
    restored through proper capacity checks"): None = the hold fits again; else why not. Same arithmetic as
    mission_reserve, against the holds that are active NOW (called under the guard lock, never re-takes it)."""
    with _as_viewer(mid):
        return _wake_room_core(d, mid, r, now, C)


def _wake_room_core(d, mid, r, now, C):
    payer = r.get("payer", "plan")
    if payer != "plan":
        return None
    need = _remaining(dict(r, paused=False))
    if need <= 0:
        return None
    dl = r.get("deadline")
    days = max(1.0, (float(dl) - now) / 86400.0) if dl else 1.0
    cap = float(learned()["24h"]) * (1.0 - float(C["margin"])) * float(C["mission_share"]) * days
    # 2026-12-11 (owner: once accepted, a job's resources are protected; free is not disposable): the pools (business /
    # guest / members) and the paid slice shape ADMISSION only - a job already accepted that wakes is weighed against the
    # whole mission room, paid ones first (set_paused sorts them), never against its pool's slice
    others = sum(_remaining(x) for k, x in d["m"].items() if k != mid and x.get("payer", "plan") == "plan")
    if others + need > cap:
        return "no room to wake: %.2f held by active jobs + %.2f for this one > %.2f before its deadline" % (others, need, cap)
    return None


def set_paused(mids_waiting, now=None):
    """kino_missions tells which holds wait on their person; one write, only when something changed. A hold that wakes
    (its job left 'waiting') gets its room back only through the capacity check, earliest deadline first, paid before
    free; one that does not fit stays without room and is marked "squeezed" (why) - its job must agree a new time."""
    W = set(str(x) for x in mids_waiting)
    now = now or time.time()
    try:
        with _lock():
            d = _miss_load()
            ch = False
            wake = []
            for k, r in d["m"].items():
                if k in W:
                    if not r.get("paused") or r.get("squeezed"):
                        r["paused"] = True
                        r.pop("squeezed", None)
                        ch = True
                elif r.get("paused"):
                    wake.append(k)
            if wake:
                C = capcfg()
                wake.sort(key=lambda k: (not d["m"][k].get("paid", True), float(d["m"][k].get("deadline") or 9e12)))
                for k in wake:
                    r = d["m"][k]
                    why = _wake_room(d, k, r, now, C) if capacity_mode() == "on" else None
                    if why:
                        if r.get("squeezed") != why:
                            r["squeezed"] = why
                            ch = True
                    else:
                        r.pop("paused", None)
                        r.pop("squeezed", None)
                        ch = True
            if ch:
                _jsave(_f("RES_FILE"), d)
            return ch
    except Exception:
        return False


def squeezed(mid):
    """why a woken job has no room (None = it has its room)"""
    try:
        r = (_miss_load().get("m") or {}).get(str(mid)) or {}
        return r.get("squeezed") if r.get("paused") else None
    except Exception:
        return None


def set_who(pairs):
    """backfill whose job a hold is (older holds had none)"""
    with _lock():
        d = _miss_load()
        n = 0
        for k, w in pairs.items():
            r = d["m"].get(k)
            if r is not None and w and not r.get("who"):
                r["who"] = str(w)
                n += 1
        if n:
            _jsave(_f("RES_FILE"), d)
        return n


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
                if float(cur.get("until") or 0) <= t:    # a NEW episode (none active before): one line, not one per call
                    L[pv]["since"] = t
                    _event("limit", pv, kind=kind, until=int(until), why=str(j.get("err"))[:120],
                           then=_RECOVERY.get(pv, "calls to it go to the next provider in the chain"))
                else:
                    L[pv]["since"] = cur.get("since") or cur.get("t")
                _jsave(_f("LIMITS_FILE"), L)
        elif ok_provider:
            L = _jload(_f("LIMITS_FILE"), {})
            cur = L.get(ok_provider)
            if cur and float(j.get("t") or 0) > float(cur.get("t") or 0):
                L.pop(ok_provider, None)     # a call just went through after the signal: the provider has room again
                _jsave(_f("LIMITS_FILE"), L)
                _event("recovered", ok_provider, kind=cur.get("kind"), was_until=int(float(cur.get("until") or 0)),
                       early_s=int(float(cur.get("until") or 0) - float(j.get("t") or 0)))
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


def provider_limited(pv, now=None):
    """for robot_warm's routing: is this provider inside its own limit window? -> the limit record or None. Never raises
    (a broken file = not known = the old routing)."""
    try:
        return _active_limit(pv, now)
    except Exception:
        return None


# 2026-12-09 (owner: "unexpected provider exhaustion triggers intelligent recovery"): what happens while each one is out
_RECOVERY = {"claude_plan": "members' replies and owed mission work go down the zero-cost chain (Codex, free); optional lanes "
                            "(inner, edu, desk) and analysers pause until the reset",
             "codex": "skipped in the backup chain and the desk offload until the reset (or its first success)",
             "claude_api": "real-money route refused: the same call runs on the plan instead",
             "openai_api": "real-money route refused: the same call runs on the plan instead",
             "ollama": "skipped in the backup chain until the reset", "free": "skipped in the backup chain until the reset"}


def _event(ev, pv, **kw):
    try:
        with open(_f("EVENTS_LOG"), "a", encoding="utf-8") as f:
            f.write(json.dumps(dict({"t": int(time.time()), "ev": ev, "pv": pv}, **kw)) + "\n")
    except Exception:
        pass


# ---------------------------------------------------------------- repeat guard (in-process; an engine loops in its own process)
_REP = {"k": {}, "told": set()}


def _repeat_why(lane, purpose, now=None):
    if not purpose or lane not in REPEAT_LANES:
        return None
    now = now or time.time()
    C = capcfg()
    w, n = float(C["repeat_window_s"]), int(C["repeat_max"])
    ts = [t for t in _REP["k"].get((lane, purpose), ()) if t > now - w]
    if len(ts) < n:
        return None
    return "repeat guard (%d identical %s calls in %d min, %s)" % (len(ts), lane, int(w // 60), str(purpose)[:60])


def _repeat_note(lane, purpose, now=None):
    if not purpose or lane not in REPEAT_LANES:
        return
    try:
        now = now or time.time()
        w = float(capcfg()["repeat_window_s"])
        K = _REP["k"]
        if len(K) > 3000:
            for k in [k for k, v in K.items() if not v or v[-1] < now - w]:
                K.pop(k, None)
        K[(lane, purpose)] = [t for t in K.get((lane, purpose), ()) if t > now - w][-20:] + [now]
    except Exception:
        pass


def _repeat_tell(lane, purpose, why):
    """one event line per looping caller (not per refused call)"""
    k = (lane, purpose)
    if k not in _REP["told"]:
        _REP["told"].add(k)
        if len(_REP["told"]) > 3000:
            _REP["told"].clear()
        _event("repeat", "-", lane=lane, purpose=str(purpose)[:80], why=why)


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
    ph, okt = {}, {}                         # 2026-12-09 (per provider): every provider's own limit episodes and successes
    for j in rows:
        t = float(j.get("t") or 0)
        if d0 - 86400 <= t < now and not j.get("err") and (float(j.get("usd") or 0) or int(j.get("out") or 0) > 0):
            okt.setdefault(provider_of(j.get("m"), j.get("api")) or "other", []).append(t)
        if d0 <= t < now:
            s = limit_of(j)
            if s and s[0] == "claude_plan":
                hits.append((t, s[1]))
            if s:
                ph.setdefault(s[0], []).append((t, s[1], s[2]))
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
    L["providers"] = _per_provider(ph, okt, now)
    # 12-15: the plan's week restarts at its reset - use from before a passed 7 d reset no longer counts against the week
    # (it kept every lane but talk shut for 7 more days after the real reset: capacity 7d 247/136 the morning of the reset)
    ll = ((L["providers"].get("claude_plan") or {}).get("last_limit")) or None
    if ll and ll[1] == "7d" and ll[2] <= now < ll[2] + _W["7d"]:
        L["u7_at"] = round(U.win(now, max(0.0, now - ll[2])), 4)
        L["u7_since"] = int(ll[2])
    return L


def _per_provider(ph, okt, now):
    """each provider on its own: limit episodes (2 h apart = a new one), the successful calls it gave in the 24 h before
    each episode (median of the last few = its learned level, in calls - Codex and the free brains cost 0, so no dollars),
    the latest limit and its reset"""
    import bisect
    out = {}
    for pv in sorted(set(ph) | set(k for k in okt if k in ("claude_plan", "codex", "claude_api", "openai_api", "ollama", "free"))):
        hs = sorted(ph.get(pv) or [])
        ts = sorted(okt.get(pv) or [])
        eps, last = [], -1e18
        for t, k, u in hs:
            if t - last > 2 * 3600:
                eps.append(t)
            last = t
        before = [bisect.bisect_left(ts, t) - bisect.bisect_left(ts, t - 86400) for t in eps[-8:]]
        out[pv] = {"episodes": len(eps), "calls_24h_before_limit": int(_med(before)) if before else None,
                   "calls_24h_now": bisect.bisect_left(ts, now) - bisect.bisect_left(ts, now - 86400),
                   "last_limit": [int(hs[-1][0]), hs[-1][1], int(hs[-1][2])] if hs else None}
    return out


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


def _ctx(st, now, mids, lane, pv="claude_plan"):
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
    return {"C": C, "L": L, "u5h": u5, "u24h": u24, "u7d": u7, "lim": _active_limit(pv, now) if pv else None, "pv": pv, "own": own,
            "other": other, "miss_total": miss_total, "owed": owed,
            "cash_used": _used(st, "cash_usd_day"), "cash_cap": float(cfg()["ceilings"].get("cash_usd_day") or 0)}


def _decide(lane, payer, est, X):
    """pure: (may run, why not). X = _ctx(...) or a replayed one."""
    if payer == "free":
        return True, None
    if X.get("lim"):                         # this provider's own limit window (each provider independent of the others)
        return False, "provider limit (%s %s) until %s" % (X.get("pv") or "claude_plan", X["lim"]["kind"], _hhmm(float(X["lim"]["until"])))
    if payer == "cash":
        cap = X["cash_cap"]
        held = X["other"]["cash"]
        if cap and X["cash_used"] + est + held > cap:
            return False, "cash_usd_day %.2f/%.2f%s" % (X["cash_used"], cap, (" (%.2f held for missions)" % held) if held else "")
        return True, None
    C, L = X["C"], X["L"]
    if X["u24h"] + est > L["runaway"]:
        return False, "runaway guard %.2f/%.2f (%sx normal day)" % (X["u24h"], L["runaway"], C["runaway_x"])
    if lane == "talk":
        return True, None                    # members' replies: only the provider's own limit and the runaway guard stop them
    if X["own"].get("plan", 0.0) >= est > 0:
        return True, None                    # paid for by its own mission's reservation
    m = 1.0 - float(C["margin"])
    frac = 1.0 / m if lane in ("jobs", "leads") else float(C["analysers_frac"]) if lane in ("analysers", "edu", "planner", "learn", "demand") else float(C["optional_frac"])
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


def _pv_for(payer, provider):
    return provider or ("claude_plan" if payer == "plan" else "claude_api" if payer == "cash" else "")


def decide_new(lane, payer, est, job=None, now=None, provider=None, purpose=None):
    """read-only: what the new ledgers would decide now (for the shadow and closed())"""
    now = now or time.time()
    try:
        st = _load()
        if st.get("blind"):
            return False, "ledger blind (%s)" % st["blind"]
        ok, why = _decide(lane, payer, est, _ctx(st, now, _mids(job), lane, _pv_for(payer, provider)))
        rw = _repeat_why(lane, purpose, now) if ok and purpose else None
        return (False, rw) if rw else (ok, why)
    except Exception as e:
        return False, "guard error (%s)" % str(e)[:80]


def _reserve_new(lane, model, payer, est, job, provider=None, purpose=None):
    try:
        rw = _repeat_why(lane, purpose)
        if rw:
            _repeat_tell(lane, purpose, rw)
            return None, rw
        with _lock():
            st = _load()
            if st.get("blind"):
                return None, "ledger blind (%s)" % st["blind"]
            ok, why = _decide(lane, payer, est, _ctx(st, time.time(), _mids(job), lane, _pv_for(payer, provider)))
            if not ok:
                _save(st)
                return None, why
            _repeat_note(lane, purpose)
            rid = uuid.uuid4().hex[:12]
            st["res"][rid] = {"t": time.time(), "lane": lane, "payer": payer, "usd": est, "pid": os.getpid()}
            _save(st)
            return rid, None
    except Exception as e:
        return None, "guard error (%s)" % str(e)[:80]


def _shadow_log(lane, payer, est, old_ok, old_why, new_ok, new_why, by="old", pv=""):
    try:
        with open(_f("SHADOW_LOG"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": int(time.time()), "lane": lane, "payer": payer, "est": round(est, 4), "old": int(bool(old_ok)),
                                "new": int(bool(new_ok)), "wo": old_why, "wn": new_why, "by": by, "pv": pv}) + "\n")
    except Exception:
        pass


# ---------------------------------------------------------------- dynamic room for paid work
# 2026-12-10 (owner: dynamic capacity): "Replace the fixed 30% reservation for paid missions with an intelligent, dynamic
# capacity allocation system." The switch: kino_economy_config.json "capacity_policy": "fixed" (default: paid_share as
# before) | "dynamic". Read at every call (no cache): a rollback to "fixed" takes effect at the next call of every process.
# Plain words: free work may fill the mission room except a slice kept for paid work. That slice =
#   (A) room for paid asks not yet made: the 90th-percentile count of paid asks expected while the free job holds its
#       room (recent paid demand, newest counts most, + open price cards), x a typical paid job; at least one job
#       (a surprise payer), never more than half the room;
#   (B) recovery room over what held paid jobs still need (15 %, 40 % after a provider limit or a paid job past its hold).
# Paid jobs already held are never touched (they are holds); a paid job may always use the whole room, as before.
# The total room (cap) is never raised: the slice only decides what a FREE job may take. No model call - arithmetic only.
_DEMAND = {"t": 0.0, "path": None, "rows": []}


def capacity_policy():
    """-> "fixed" | "dynamic". Top-level "capacity_policy" in kino_economy_config.json (or in its "capacity" block);
    anything else, a missing key or an unreadable file -> "fixed"."""
    try:
        j = json.load(open(CFG, encoding="utf-8"))
        p = j.get("capacity_policy") or (j.get("capacity") or {}).get("capacity_policy") or "fixed"
        p = str(p).lower()
        return p if p in ("fixed", "dynamic") else "fixed"
    except Exception:
        return "fixed"


def _poisson_q(lam, q):
    """smallest n with P(N <= n) >= q for N ~ Poisson(lam) (lam small: a plain sum is exact enough)"""
    lam = max(0.0, float(lam))
    if lam <= 0:
        return 0
    p = cum = math.exp(-lam)
    n = 0
    while cum < q and n < 500:
        n += 1
        p *= lam / n
        cum += p
    return n


def demand_rate(paid_times, now, C=None):
    """paid asks per day, newest counts most (exponential memory, half-life dyn_halflife_d), over dyn_history_d days"""
    C = C or capcfg()
    hl = max(0.1, float(C["dyn_halflife_d"]))
    H = max(1.0, float(C["dyn_history_d"]))
    w = sum(0.5 ** ((now - float(t)) / 86400.0 / hl) for t in paid_times if 0 <= now - float(t) <= H * 86400)
    norm = hl / math.log(2) * (1.0 - 0.5 ** (H / hl))     # the weight a steady 1 ask/day would give
    return w / norm


def dyn_protect(cap, window_d, holds, now, paid_times=(), paid_sizes=(), C=None, trouble=False, prev=None, exclude=None):
    """PURE (no file, no lock): the slice of `cap` a FREE job may not take. cap: the mission room up to that job's deadline
    (USD); window_d: days the free job would hold its room; holds: the reservations {mid: record}; paid_times: epochs of
    past paid asks; paid_sizes: USD of past paid holds; trouble: a provider limit seen recently; prev: {"t", "rate"} the
    last smoothed demand. -> {"cut", "free_cap", "share", "why", "rate", "ahead", "recov", "paid_held", "quotes", ...}"""
    C = C or capcfg()
    cap = max(0.0, float(cap))
    paid_held, quotes, over = 0.0, 0, False
    for k, r in (holds or {}).items():
        if k == exclude or r.get("payer", "plan") != "plan" or not r.get("paid", True):
            continue
        paid_held += _remaining(r)
        if str(k).startswith("pre_"):
            quotes += 1
        elif float(r.get("consumed") or 0) > float(r.get("total") or 0) > 0:
            over = True
    w = min(float(C["dyn_window_max_d"]), max(float(C["dyn_window_min_d"]), float(window_d)))
    rate = demand_rate(paid_times, now, C) + float(C["dyn_quote_weight"]) * quotes
    if prev and prev.get("rate") is not None and prev.get("t"):
        fall = 0.5 ** (max(0.0, now - float(prev["t"])) / max(1.0, float(C["dyn_fall_halflife_s"])))
        rate = max(rate, float(prev["rate"]) * fall)                  # rises at once, falls slowly
    S = sorted(float(x) for x in paid_sizes if float(x) > 0)
    size = S[len(S) // 2] if S else float(C["dyn_default_job_usd"])
    n = max(int(C["dyn_floor_jobs"]), _poisson_q(rate * w, float(C["dyn_q"])))
    ahead = max(n * size, float(C["dyn_floor_frac"]) * cap)
    ahead = min(ahead, float(C["dyn_max_frac"]) * cap)
    rf = float(C["dyn_recovery_hit"]) if (trouble or over) else float(C["dyn_recovery"])
    recov = rf * paid_held
    cut = min(cap, ahead + recov)
    share = min(1.0, (paid_held + cut) / cap) if cap > 0 else 1.0
    lvl = "low" if rate < 0.5 else "normal" if rate < 3 else "high"
    held_n = sum(1 for k, r in (holds or {}).items() if k != exclude and r.get("paid", True) and not str(k).startswith("pre_")
                 and r.get("payer", "plan") == "plan" and _remaining(r) > 0)
    why = "protected %d%% for paid: %d paid job%s held, %d quote%s open, demand %s (%.1f/day)%s" % (
        round(100 * share), held_n, "" if held_n == 1 else "s", quotes, "" if quotes == 1 else "s", lvl, rate,
        ", recovery room up (recent trouble)" if rf > float(C["dyn_recovery"]) else "")
    return {"cut": round(cut, 4), "free_cap": round(max(0.0, cap - cut), 4), "share": round(share, 4), "why": why,
            "rate": round(rate, 4), "ahead": round(ahead, 4), "recov": round(recov, 4), "paid_held": round(paid_held, 4),
            "quotes": quotes, "n_ahead": n, "size": round(size, 4), "window_d": round(w, 3)}


def edf_room(holds, deadline, now, daycap, cut, exclude=None):
    """PURE: 2026-12-10 (owner: "never let free work push paid commitments past deadline"): the most a NEW free job due at
    `deadline` may need so that, at its deadline and at every later deadline already held, all work due by then still
    fits the mission room of the time left (daycap per day) with `cut` kept aside for paid. Work due earlier is not
    changed by a later job, so only those points are read. Held work with no deadline counts as due in a day."""
    dl = float(deadline) if deadline else now + 86400.0
    rows = []
    for k, r in (holds or {}).items():
        if k == exclude or r.get("payer", "plan") != "plan":
            continue
        rem = _remaining(r)
        if rem > 0:
            rows.append((float(r.get("deadline") or now + 86400.0), rem))
    pts = sorted({dl} | {t for t, _ in rows if t > dl})
    room = 1e9
    for D in pts:
        due = sum(u for t, u in rows if t <= D)
        room = min(room, float(daycap) * max(0.0, D - now) / 86400.0 - float(cut) - due)
    return room


def _paid_history(d, now, C):
    """(paid ask epochs, paid hold sizes) - read only. Asks: the paid asks the guard remembered (d["asks"]) and, before the
    first of them, kino_missions.json jobs with paid/ref (cached 10 min) + paid holds not in it; sizes: paid holds open and
    closed (not price cards)."""
    p = _f("MISSIONS_FILE")
    if _DEMAND["path"] != p or now - _DEMAND["t"] > 600:
        rows = []
        try:
            for m in (json.load(open(p, encoding="utf-8")).get("missions") or []):
                if (m.get("paid") or m.get("ref")) and m.get("t"):
                    rows.append((str(m.get("id")), float(m["t"])))
        except Exception:
            rows = []
        _DEMAND.update(t=now, path=p, rows=rows)
    asks = [a for a in ((d or {}).get("asks") or []) if isinstance(a, list) and len(a) == 2]
    if asks:                                     # asks remembered since 2026-12-10; sold jobs only before the first one
        t0 = min(float(a[0]) for a in asks)
        times = [float(a[0]) for a in asks] + [t for _, t in _DEMAND["rows"] if t < t0]
        seen = None
    else:
        seen = {k for k, _ in _DEMAND["rows"]}
        times = [t for _, t in _DEMAND["rows"]]
    sizes = []
    for r in list((d or {}).get("m", {}).values()) + list((d or {}).get("closed") or []):
        k = str(r.get("mid") or "")
        if r.get("paid") and r.get("payer", "plan") == "plan" and not k.startswith("pre_"):
            sizes.append(float(r.get("total") or 0))
            if seen is not None and k not in seen and r.get("t"):
                times.append(float(r["t"]))
                seen.add(k)
    return times, sizes


def _trouble(now, C):
    try:
        lim = _jload(_f("LIMITS_FILE"), {})
        rs = float(C["dyn_recent_limit_s"])
        return any(isinstance(r, dict) and float(r.get("until") or 0) > now - rs for r in lim.values())
    except Exception:
        return False


def free_cap(cap, deadline, now=None, d=None, C=None, who=None, exclude=None, write=False):
    """the part of `cap` (the mission room up to `deadline`) a FREE job may hold. -> (free_cap, info). info["person_room"]:
    with "dynamic", the most THIS free job may need: this person's share of the free room and the deadline-by-deadline
    check (edf_room) - None = no such limit ("fixed"). d: the reservations dict
    (_miss_load) - pass it when already under the guard lock (never re-taken here). write: keep the smoothed demand in d.
    "fixed" (default): exactly cap x (1 - paid_share), as before 2026-12-10."""
    now = now or time.time()
    C = C or capcfg()
    fixed = cap * (1.0 - float(C.get("paid_share") or 0.0))
    if capacity_policy() != "dynamic":
        pr = None
        if who:                                  # 2026-12-11 (owner): each pool of free work keeps to its own share
            try:
                pool = pool_of(who)
                d = d if d is not None else _miss_load(now)
                held = sum(_remaining(r) for k, r in (d.get("m") or {}).items()
                           if k != exclude and not r.get("paid", True) and r.get("payer", "plan") == "plan"
                           and pool_of(r.get("who")) == pool)
                pr = cap * pool_share(pool, C) - held
            except Exception:
                pr = None
        return fixed, {"policy": "fixed", "why": "fixed: %d%% kept for paid work" % round(100 * float(C.get("paid_share") or 0)),
                       "person_room": pr, "person_only": pr, "pool": pool_of(who) if who else None}
    try:
        d = d if d is not None else _miss_load(now)
        times, sizes = _paid_history(d, now, C)
        win = ((float(deadline) - now) / 86400.0) if deadline else 1.0
        P = dyn_protect(cap, win, d.get("m") or {}, now, times, sizes, C, trouble=_trouble(now, C), prev=d.get("dyn"),
                        exclude=exclude)
        if write:
            d["dyn"] = {"t": now, "rate": P["rate"]}
        pr = 1e9
        if who:
            mine = sum(_remaining(r) for k, r in (d.get("m") or {}).items()
                       if k != exclude and r.get("who") == who and not r.get("paid", True))
            pr = (float(C["dyn_person_frac"]) * P["free_cap"] - mine) if mine > 0 else 1e9     # a first job: only the room
        # the room of the time left, deadline by deadline (cap / its days = one day of mission room)
        er = edf_room(d.get("m") or {}, deadline, now, cap / max(1.0, win), P["cut"], exclude=exclude)
        return P["free_cap"], dict(P, policy="dynamic", person_room=min(pr, er), edf_room=round(er, 4),
                                   person_only=(pr if pr < 1e9 else None))
    except Exception as e:                       # fail-safe: the old fixed slice
        return fixed, {"policy": "fixed (dynamic failed: %s)" % str(e)[:60], "why": "fixed (fallback)", "person_room": None}


def paid_protect_line(now=None):
    """one short line for his facts: what is kept for paid work now and why"""
    try:
        now = now or time.time()
        C, L = capcfg(), learned()
        cap = float(L["24h"]) * (1.0 - float(C["margin"])) * float(C["mission_share"])
        return free_cap(cap, now + 86400, now, C=C)[1]["why"]
    except Exception as e:
        return "paid room unknown (%s)" % str(e)[:60]


def goodwill_caps(base_day, base_week, daycap, holds, now, paid_times=(), paid_sizes=(), C=None, trouble=False, prev=None):
    """PURE: 2026-12-10 (owner: dynamic capacity): the free-help budget (kino_economy goodwill) for "dynamic". Plain words:
    when most of today's mission room is free of paid work and little is kept for paid work, free help may grow (up to gw_max_x times
    the owner's daily number, never past the idle room itself); when paid work holds or needs much of the room, it shrinks
    (down to gw_min_x times). Between the two it is exactly the owner's number. One person's weekly budget grows a little
    with the daily one and never shrinks (it stays the abuse guard). -> (day_usd, week_usd, why, info)"""
    C = C or capcfg()
    base_day, base_week, daycap = float(base_day), float(base_week), max(1e-9, float(daycap))
    P = dyn_protect(daycap, 1.0, holds, now, paid_times, paid_sizes, C, trouble=trouble, prev=prev)
    # "idle" = the part of a day's room neither held by PAID work nor kept for it. Free holds are not counted: the budget
    # must not fall because of the free work it already let in (in the simulation that loop made it swing - a burst of
    # free jobs, then a lower budget than the cost already booked, and "free again at T" times that broke). The room check
    # (mission_reserve) still stops free work that does not fit.
    held = sum(_remaining(r) for r in (holds or {}).values() if r.get("payer", "plan") == "plan" and r.get("paid", True))
    idle = max(0.0, 1.0 - (held + P["cut"]) / daycap)
    pres = P["share"]

    def clamp(x):
        return min(1.0, max(0.0, x))
    grow = clamp((idle - float(C["gw_idle_lo"])) / max(1e-9, float(C["gw_idle_span"])))
    grow *= clamp((float(C["gw_share_hi"]) - pres) / max(1e-9, float(C["gw_share_hi"]) - float(C["gw_share_lo"])))
    shrink = clamp((pres - float(C["gw_share_hi"])) / max(1e-9, float(C["gw_share_span"])))
    x = 1.0 + (float(C["gw_max_x"]) - 1.0) * grow - (1.0 - float(C["gw_min_x"])) * shrink
    day = base_day * x
    if x > 1.0:                                  # growth never past the idle room itself
        day = max(base_day, min(day, base_day + idle * daycap))
    week = base_week * (1.0 + float(C["gw_person_grow"]) * grow)
    if x > 1.0 + 1e-9:
        why = "free-help budget today %.2f USD (owner's %.2f): %d%% of the room idle, paid work %d%% (demand %.1f/day)" % (
            day, base_day, round(100 * idle), round(100 * pres), P["rate"])
    elif x < 1.0 - 1e-9:
        why = "free-help budget today %.2f USD (owner's %.2f): paid work holds or needs %d%% of the room" % (
            day, base_day, round(100 * pres))
    else:
        why = "free-help budget today %.2f USD (the owner's number): room %d%% idle, paid work %d%%" % (
            day, round(100 * idle), round(100 * pres))
    return round(day, 4), round(week, 4), why, {"x": round(x, 4), "idle": round(idle, 4), "paid_share": pres,
                                                "grow": round(grow, 4), "shrink": round(shrink, 4)}


def goodwill_flex(base_day, base_week, now=None):
    """the free-help budget for kino_economy.goodwill_ok -> (day_usd, week_usd, why). "fixed" (default) or any failure:
    exactly the owner's numbers. Reads the stores without the guard lock (a read, like paid_protect_line)."""
    if capacity_policy() != "dynamic":
        return float(base_day), float(base_week), ""
    try:
        now = now or time.time()
        C, L = capcfg(), learned()
        daycap = float(L["24h"]) * (1.0 - float(C["margin"])) * float(C["mission_share"])
        d = _miss_load(now)
        times, sizes = _paid_history(d, now, C)
        day, week, why, _ = goodwill_caps(base_day, base_week, daycap, d.get("m") or {}, now, times, sizes, C,
                                          trouble=_trouble(now, C), prev=d.get("dyn"))
        return day, week, why
    except Exception:
        return float(base_day), float(base_week), ""


# ---------------------------------------------------------------- per-mission reservations (API)
def mission_reserve(mid, exec_usd, verify_usd=0.0, deps_usd=0.0, recovery=0.3, deadline=None, payer="plan", lane="jobs", note="",
                    expires=None, paid=True, who=None):
    """hold what an accepted mission needs until its deadline. Calling it again for the same mission RE-ESTIMATES (what is
    already consumed stays). -> (True, record) or (False, why). With capacity_mode not "on" the record is kept and the
    answer is always True (a refusal it would give is in record["would_refuse"])."""
    mid = str(mid)
    with _as_viewer(mid):
        return _mission_reserve_core(mid, exec_usd, verify_usd, deps_usd, recovery, deadline, payer, lane, note, expires, paid, who)


def _mission_reserve_core(mid, exec_usd, verify_usd, deps_usd, recovery, deadline, payer, lane, note, expires, paid, who):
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
            # 2026-12-10 commercial model (owner: "prospecting and free tasks must not exhaust resources needed for paid
            # commitments"): a free mission may use the mission share only up to (1 - paid_share); the rest is kept for paid
            # work (a held price card counts as paid). Only a paid commitment reaches into that protected slice.
            # 2026-12-10 (owner: dynamic capacity): the slice comes from free_cap() - "fixed" = the line above, unchanged;
            # "dynamic" = sized from paid work held, open quotes, recent paid demand and recent trouble (+ one person's cap)
            pinfo = None
            if not paid and payer == "plan":
                cap, pinfo = free_cap(cap, deadline, now, d=d, C=C, who=who, exclude=mid, write=True)
            elif not paid:
                cap = cap * (1.0 - float(C.get("paid_share") or 0.0))
            if not why and others + need > cap:
                dyn = (pinfo or {}).get("policy") == "dynamic"
                why = "no room before the deadline: %.2f held for other missions + %.2f asked > %.2f%s" % (
                    others, need, cap, "" if paid else (" (the rest is kept for paid work: %s)" % pinfo["why"]) if dyn
                    else " (the rest is kept for paid work)")
            if not why and pinfo and pinfo.get("person_only") is not None and need > pinfo["person_only"]:
                why = ("the %s share of the free room is held by its other jobs (%.2f left, %.2f asked)" % (
                    pinfo["pool"], max(0.0, pinfo["person_only"]), need)) if pinfo.get("pool") else \
                    "this person's free jobs already hold their share of the free room (%.2f left, %.2f asked)" % (
                    max(0.0, pinfo["person_only"]), need)
            if not why and pinfo and pinfo.get("edf_room") is not None and need > pinfo["edf_room"]:
                why = ("free work due by then would not all fit before its deadlines with room kept for paid work "
                       "(%.2f fits, %.2f asked: a later time fits better)" % (max(0.0, pinfo["edf_room"]), need))
            # 2026-12-10 (owner: dynamic capacity): every NEW paid ask (a price card's hold, a paid job without one, or a
            # paid ask refused for room) is remembered as paid demand - asks, not only sales: a refused ask is demand too
            if paid and not cur and payer == "plan":
                A = [a for a in (d.get("asks") or []) if isinstance(a, list) and len(a) == 2 and now - float(a[0]) < 45 * 86400]
                if not any(a[1] == mid for a in A):
                    d["asks"] = (A + [[round(now), mid]])[-400:]
            if why and capacity_mode() == "on":
                if d.get("asks") and d["asks"][-1][1] == mid:
                    _jsave(_f("RES_FILE"), d)
                return False, why
            rec = dict(cur)
            if who:                            # 2026-12-10 (owner: dynamic capacity): whose job (one person's free share)
                rec["who"] = str(who)
            rec.update(mid=mid, payer=payer, lane=lane, paid=bool(paid), exec=float(exec_usd), deps=float(deps_usd), verify=float(verify_usd),
                       recovery=float(recovery), total=total, deadline=float(deadline) if deadline else None, note=str(note)[:80],
                       t=rec.get("t") or now, updated=now, estimates=int(rec.get("estimates") or 0) + 1)
            rec.setdefault("consumed", 0.0)
            if expires:                        # 2026-12-09 (review #3): a hold taken BEFORE the yes - it goes by itself
                rec["expires"] = float(expires)
            else:
                rec.pop("expires", None)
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


def mission_rename(old, new, expires=False):
    """2026-12-09 (review #3): a hold taken by a pre-check (before the yes) becomes the mission's own hold once the
    mission exists - same capacity, no second reservation. `expires` False keeps it, None clears it, a number sets it."""
    try:
        with _lock():
            d = _miss_load()
            r = d["m"].pop(str(old), None)
            if not r:
                return False
            r["mid"] = str(new)
            if expires is None:
                r.pop("expires", None)
            elif expires is not False:
                r["expires"] = float(expires)
            d["m"][str(new)] = r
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
    mode, lanes = capacity_switch()
    try:
        limits = {pv: dict(r, active=float(r.get("until") or 0) > now) for pv, r in _jload(_f("LIMITS_FILE"), {}).items()}
    except Exception as e:
        limits = {"error": str(e)[:80]}
    return {"mode": mode, "lanes": list(lanes) if lanes is not None else "all", "limits": limits,
            "learned": {k: L.get(k) for k in ("5h", "24h", "7d", "normal_24h", "runaway", "n", "src", "providers")},
            "use": {w: round(X["u" + w], 2) for w in ("5h", "24h", "7d")},
            "lines": {cls: {w: round(float(L[w]) * m * f, 2) for w in ("5h", "24h", "7d")}
                      for cls, f in (("optional", float(C["optional_frac"])), ("analysers_edu", float(C["analysers_frac"])),
                                     ("jobs", 1.0 / m))},
            "limit_now": X["lim"], "held_for_missions": {k: round(v, 2) for k, v in X["other"].items()},
            "missions": len(_miss_load(now)["m"]),
            # 2026-12-10 (owner: dynamic capacity): what is kept for paid work now, in one line, and which policy decides
            "policy": capacity_policy(), "paid_protect": paid_protect_line(now)}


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
        k = bisect.bisect_left(sig, (t,)) - 1 if payer == "plan" else -1
        while k >= 0 and lim is None:
            st_, un_, kd_ = sig[k]
            if un_ > t:
                # cleared by a successful plan call after the signal?
                if bisect.bisect_right(sts, t - 1e-6) - bisect.bisect_right(sts, st_) <= 0:
                    lim = {"kind": kd_, "until": un_}
            break
        xe = lambda w: sum(u for tt, u in zip(extra_t, extra_u) if t - w <= tt < t) if extra_t else 0.0
        X = {"C": C, "L": L, "u5h": U.win(t, _W["5h"]) + xe(_W["5h"]), "u24h": U.win(t, _W["24h"]) + xe(_W["24h"]),
             "u7d": U.win(t, _W["7d"]) + xe(_W["7d"]), "lim": lim, "pv": "claude_plan", "own": {"plan": 0.0, "cash": 0.0},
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


def rollout(hours=24, now=None, learn=True):
    """READ-ONLY health for the activation decision: the last 'hours' of the shadow log per lane (agreement, what the new
    ledgers would allow / refuse that the old one did not), every provider's state (limit window, reset, learned level,
    set-aside), the events, and real cash in the last 24 h against its hard cap. Writes nothing."""
    now = now or time.time()
    t0 = now - hours * 3600
    mode, lanes = capacity_switch()
    per = {}
    try:
        for raw in open(_f("SHADOW_LOG"), "rb"):
            for j in _fast_rows(raw):
                t = float(j.get("t") or 0)
                if t < t0 or t > now:
                    continue
                ln = str(j.get("lane") or "?")
                a = per.setdefault(ln, {"n": 0, "agree": 0, "both_allow": 0, "both_refuse": 0, "new_allows": 0, "new_refuses": 0,
                                        "decided_by_new": 0, "why_new_refuses": {}, "why_both_refuse": {}})
                o, nw = int(j.get("old") or 0), int(j.get("new") or 0)
                a["n"] += 1
                a["decided_by_new"] += j.get("by") == "new"
                if o == nw:
                    a["agree"] += 1
                    a["both_allow" if o else "both_refuse"] += 1
                    if not o:
                        r = " ".join(str(j.get("wn") or "?").split(" ")[:2])
                        a["why_both_refuse"][r] = a["why_both_refuse"].get(r, 0) + 1
                elif nw:
                    a["new_allows"] += 1
                else:
                    a["new_refuses"] += 1
                    r = " ".join(str(j.get("wn") or "?").split(" ")[:2])
                    a["why_new_refuses"][r] = a["why_new_refuses"].get(r, 0) + 1
    except FileNotFoundError:
        pass
    tot = {"n": sum(a["n"] for a in per.values()), "agree": sum(a["agree"] for a in per.values()),
           "new_allows": sum(a["new_allows"] for a in per.values()), "new_refuses": sum(a["new_refuses"] for a in per.values())}
    for a in list(per.values()) + [tot]:
        a["agree_pct"] = round(100.0 * a["agree"] / a["n"], 1) if a["n"] else None
    try:
        lim = _jload(_f("LIMITS_FILE"), {})
    except Exception as e:
        lim = {"error": {"why": str(e)[:80]}}
    try:
        hard = json.load(open(_f("HARD_FILE"), encoding="utf-8"))
    except Exception:
        hard = {}
    L = None
    if learn:
        try:
            C = capcfg()
            L = _learn_from(_tail_rows((float(C["learn_days"]) + 7) * 86400), now, C)     # in memory, never saved
        except Exception as e:
            L = {"error": str(e)[:80]}
    pvs = {}
    names = set(lim) | set({"openai": "openai_api"}.get(k, k) for k in hard) | set(((L or {}).get("providers") or {}))
    for pv in sorted(n for n in names if n != "error"):
        r = lim.get(pv) or {}
        h = hard.get({"openai_api": "openai"}.get(pv, pv)) or {}
        p = {"limit_now": bool(r and float(r.get("until") or 0) > now)}
        if r:
            p.update(kind=r.get("kind"), until=_hhmm(float(r.get("until") or 0)), since=_hhmm(float(r.get("since") or r.get("t") or 0)),
                     why=str(r.get("why") or "")[:90])
        if h and float(h.get("until") or 0) > now:
            p["set_aside_until"] = _hhmm(float(h["until"]))
            p["set_aside_why"] = str(h.get("why") or "")[:90]
        lp = ((L or {}).get("providers") or {}).get(pv)
        if lp:
            p["learned"] = lp
        if pv == "claude_plan" and L and "5h" in L:
            p["learned_usd"] = {k: L.get(k) for k in ("5h", "24h", "7d", "normal_24h", "runaway")}
            p["learned_src"] = L.get("src")
        pvs[pv] = p
    ev = []
    try:
        for raw in open(_f("EVENTS_LOG"), "rb"):
            for j in _fast_rows(raw):
                if float(j.get("t") or 0) >= t0:
                    ev.append(dict(j, t=_hhmm(float(j["t"]))))
    except FileNotFoundError:
        pass
    try:
        st = _load()
        cap = float(cfg()["ceilings"].get("cash_usd_day") or 0)
        cash = {"used_24h": round(_used(st, "cash_usd_day"), 2), "cap": cap, "blind": st.get("blind")}
        plan = {"plan_usd_24h": round(float(st["spent"].get("plan", 0.0)), 2)}
    except Exception as e:
        cash, plan = {"error": str(e)[:80]}, {}
    risk = []
    for ln in ("talk", "jobs"):
        if (per.get(ln) or {}).get("new_refuses"):
            risk.append("new would refuse %d %s calls the old allowed" % (per[ln]["new_refuses"], ln))
    if cash.get("cap") and cash.get("used_24h", 0) >= cash["cap"]:
        risk.append("cash cap reached")
    return {"hours": hours, "switch": {"mode": mode, "lanes": list(lanes) if lanes is not None else "all"}, "total": tot,
            "lanes": per, "providers": pvs, "events": ev[-30:], "cash": cash, "plan": plan,
            "watch": risk or ["nothing: talk and jobs are never refused more by the new ledgers in this window"]}


def _print_rollout(R):
    p = print
    s = R["switch"]
    p("capacity switch: mode=%s lanes=%s   (window: last %s h of the shadow log)" % (s["mode"], s["lanes"], R["hours"]))
    t = R["total"]
    p("all lanes: %d decisions, agree %s%%, new would ALLOW %d the old refused, new would REFUSE %d the old allowed" % (
        t["n"], t["agree_pct"], t["new_allows"], t["new_refuses"]))
    p("%-10s %6s %7s %9s %9s %10s %10s %7s" % ("lane", "n", "agree%", "both_ok", "both_no", "new_allows", "new_refuse", "by_new"))
    for ln in sorted(R["lanes"]):
        a = R["lanes"][ln]
        p("%-10s %6d %7s %9d %9d %10d %10d %7d" % (ln, a["n"], a["agree_pct"], a["both_allow"], a["both_refuse"], a["new_allows"],
                                                   a["new_refuses"], a["decided_by_new"]))
        for k in ("why_new_refuses", "why_both_refuse"):
            if a[k]:
                p("           %s: %s" % (k, ", ".join("%s x%d" % kv for kv in sorted(a[k].items(), key=lambda kv: -kv[1])[:4])))
    p("providers:")
    for pv, q in R["providers"].items():
        line = "  %-12s %s" % (pv, ("LIMIT %s until %s (since %s)" % (q.get("kind"), q.get("until"), q.get("since"))) if q["limit_now"] else "available")
        if q.get("set_aside_until"):
            line += " | set aside until %s: %s" % (q["set_aside_until"], q.get("set_aside_why", "")[:60])
        p(line)
        lp = q.get("learned")
        if lp:
            p("               episodes %s, calls/24h before a limit %s, calls last 24h %s, last limit %s" % (
                lp["episodes"], lp["calls_24h_before_limit"], lp["calls_24h_now"],
                ("%s %s reset %s" % (_hhmm(lp["last_limit"][0]), lp["last_limit"][1], _hhmm(lp["last_limit"][2]))) if lp["last_limit"] else "-"))
        if q.get("learned_usd"):
            p("               learned plan-equivalent USD: %s" % json.dumps(q["learned_usd"]))
            p("               sources: %s" % json.dumps(q.get("learned_src")))
    p("events (%d):" % len(R["events"]))
    for e in R["events"]:
        p("  %s %s %s %s" % (e["t"], e["ev"], e.get("pv"), {k: v for k, v in e.items() if k not in ("t", "ev", "pv")}))
    c = R["cash"]
    p("cash (real money, rolling 24 h): %s / %s USD hard cap%s   plan-equivalent 24 h: %s USD" % (
        c.get("used_24h"), c.get("cap"), ("  BLIND: %s" % c["blind"]) if c.get("blind") else "", R["plan"].get("plan_usd_24h")))
    p("watch: " + "; ".join(R["watch"]))


if __name__ == "__main__":
    import sys
    a = sys.argv[1:]
    if a[:1] == ["rollout"]:
        _R = rollout(float(a[1]) if len(a) > 1 and a[1].replace(".", "").isdigit() else 24)
        print(json.dumps(_R, indent=1)) if "json" in a else _print_rollout(_R)
    elif a[:1] == ["replay"]:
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

