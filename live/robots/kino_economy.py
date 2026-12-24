"""kino_economy.py - 2026-12-07 MONETISATION V2 (owner: "Don't sell access to Kino. Sell what Kino can accomplish."):
Kino's own economy, read from the REAL stores only (never estimated, never expected money counted as money):

  costs      brain_costs.jsonl (every AI call: usd, tag = chat / engine, job = mission ids - robot_warm), tts_costs.jsonl,
             kino_spend.json (real purchases)
  revenue    kino_pay invoices (his paid jobs: paid_usd only when a payment was verified - NOWPayments IPN / owner-confirmed
             PayPal / Whop settle), kino_income ledger (external work, real=True only), kino_whop production ledger
  limits     kino_economy_config.json - the OWNER's numbers: goodwill (free help) and fair-use overflow budgets. Kino can read
             them, never raise them (no write path here); reinvestment is 0 until the owner sets it.

Used by: kino_missions.admit (goodwill_ok), the chat send (overflow_ok - the economical model past the 30 replies),
the one mind (block - what he earns, costs, can give), the owner's report (summary / metrics), a daily snapshot (loop).
Every figure says where it comes from; what is not measured yet says "not measured" instead of a number.
"""
import json, os, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
COSTS = os.path.join(HERE, "brain_costs.jsonl")
TTS = os.path.join(HERE, "tts_costs.jsonl")
CFG = os.path.join(HERE, "kino_economy_config.json")
STORE = os.path.join(HERE, "kino_economy.json")          # daily snapshots (gitignored, like every robots/*.json store)
OWNER_UIDS = ("kino", "std", "expenses")
DEFAULTS = {
    # experimental starting numbers (owner decision 12-07: "the initial 30-reply allowance is experimental"); re-sized on
    # measured costs. All USD (the cost log is in USD; no exchange-rate guess on a budget).
    # 2026-12-07 (owner: "Do not treat them as owner-approved spending commitments"): every number here is a PROPOSAL.
    # Nothing in this block is approved until the owner writes it in kino_economy_config.json with "owner_approved": true.
    # Review with measured use (30 d to 12-07): goodwill used 3.31 of 180 allowed; gestures 0; member Opus 6.69 (0.22/day of
    # 3.0); fair-use overflow 1.34. Almost all of it is plan-equivalent, not cash. See KinoLab-Bridge roadmap BUDGET_REVIEW.
    "free_replies_day": 30,
    "overflow_usd_day": 3.0,             # all members together: economical replies past the 30, per day
    "overflow_replies_person_day": 60,   # one person: economical replies past the 30, per day (then the allowance renews)
    "goodwill_usd_day": 6.0,             # all free jobs together, AI + purchases, per day
    "goodwill_usd_person_week": 3.0,     # one person's free jobs, per 7 days
    "careful_usd_day": 3.0,              # members together: the careful/debate Opus per day (the owner: unlimited)
    "reinvest_usd_month": 0.0,           # owner sets it; until then Kino reinvests nothing on his own
    "min_margin_pct": 30,                # a quote never under cost x 1.3 ...
    "min_price_eur": 2,                  # ... nor under this floor (12-10: the approved catalogue starts at 2.99) (the old #prix allowed 2; small "pay after" jobs stay possible)
    "min_fee_over_third_eur": 5,         # when part of the price is paid to others (tiers), his own fee is at least this (gateway)
    # 2026-12-07 V2b (owner point 1: "the 30 free replies per day is a temporary experimental safeguard ... ultimately Kino
    # manages conversation resources according to actual operating costs, budgets and economical routing"):
    "free_talk_mode": "fixed",           # "fixed" = the 30-reply experiment; "budget" = sized every day from measured costs
    "free_talk_usd_day": 15.0,           # budget mode: what free standard talk may cost per day, all members together
    "free_talk_min_people": 5,           # budget mode: the budget is shared as if at least this many people talk today
    "free_replies_min": 20,              # budget mode: never fewer standard replies than this ...
    "free_replies_max": 150,             # ... nor more (the economical model and fair use still follow)
    # owner point 6: his discretion for discounts and gestures under the floor - paid from the same goodwill budget
    "gesture_eur_person_month": 15.0,    # one person: discounts/gifts under the floor, per 30 days
    "set": "2026-12-07 defaults (owner decision: talk free, pay for work)",
    "owner_approved": False,             # the numbers above are proposals; the owner approves them in the config file
}


def cfg():
    c = dict(DEFAULTS)
    try:
        c.update(json.load(open(CFG, encoding="utf-8")))
    except Exception:
        pass
    return c


def _test(uid):
    try:                                       # 12-11: one test detector (flags, prefixes, the owner's test pages)
        return __import__("kino_state").is_test_uid(uid)
    except Exception:
        return str(uid or "").startswith("kctest")


def guest_domain_profit():
    """2026-12-15 (owner): a guest's domain (yearly registration/renewal) carries a small profit - the most over cost + fees, EUR.
    Data: config key "guest_domain_profit_eur" (default 5)."""
    try:
        return max(0.0, float(cfg().get("guest_domain_profit_eur", 5.0)))
    except Exception:
        return 5.0


def guest(uid):
    """the owner's guests (owner 2026-12-08: "special case for now, all free for her"): the people named in the config key
    "all_free_for" (data, not code - the owner adds or removes a name there). For a guest nothing is counted, quoted or
    charged; the protected spending ceilings still hold, as for the owner himself."""
    try:
        return bool(uid) and str(uid) in [str(x) for x in (cfg().get("all_free_for") or [])]
    except Exception:
        return False


def member_of(tag):
    """a chat cost tag 'uid_1796...log' -> uid; an engine tag ('kino_work.log', '') -> None"""
    t = str(tag or "")
    if t.endswith(".log"):
        t = t[:-4]
    if "_" not in t:
        return None
    u, n = t.rsplit("_", 1)
    return u if n.isdigit() and len(n) >= 10 else None


_LC = {}


_LC_LK = threading.Lock()


def _row(j):
    return {"t": float(j.get("t") or 0), "usd": j.get("usd"), "tag": j.get("tag"), "job": j.get("job"), "m": j.get("m"),
            "api": j.get("api")}


def _tail_from(path, off):
    """-> (parsed lines written after byte `off`, the offset after the last COMPLETE line) - a line still being written
    is left for the next read"""
    with open(path, "rb") as f:
        f.seek(off)
        buf = f.read()
    end = buf.rfind(b"\n")
    if end < 0:
        return [], off
    out = []
    for l in buf[:end].split(b"\n"):
        try:
            out.append(json.loads(l))
        except Exception:
            continue
    return out, off + end + 1


def _lines(path, since):
    """cost lines newer than `since` (only t/usd/tag/job/m/api kept).
    12-12 (speed audit, py-spy on the live app: a quarter of its CPU was re-parsing this 35 MB log - 4.7-6 s a window, for
    1/7/14/30/60 days, every 2-10 min, some inside replies): parsed ONCE, then only the bytes written since are read.
    The figures are the same lines as before - nothing is estimated, nothing skipped."""
    with _LC_LK:
        try:
            size = os.path.getsize(path)
        except OSError:
            return []
        st = _LC.get(path)
        if st is None or since < st["since"] or size < st["off"]:      # first read, a wider window, or a new file
            with open(path, "rb") as f:
                f.seek(0, 2)
                size = f.tell()
            rows = [_row(j) for j in _raw_lines(path, since)]
            # the backward read stops at `size`; a last line still being written (no newline yet) is read next time
            try:
                with open(path, "rb") as f:
                    f.seek(max(0, size - 65536))
                    tail = f.read(size - max(0, size - 65536))
                cut = tail.rfind(b"\n")
                off = size - (len(tail) - cut - 1) if cut >= 0 else size
            except Exception:
                off = size
            if off < size:                     # the unfinished last line was parsed only if it is already whole JSON:
                try:                           # then it is read again from `off` - not counted twice
                    json.loads(tail[cut + 1:])
                    rows = rows[:-1]
                except Exception:
                    pass
            st = {"since": since, "off": off, "rows": rows}
            _LC[path] = st
        elif size > st["off"]:
            new, st["off"] = _tail_from(path, st["off"])
            st["rows"].extend(_row(j) for j in new)
        floor = time.time() - 61 * 86400       # what no window reads any more is let go
        if st["since"] < floor and st["rows"] and st["rows"][0]["t"] < floor:
            st["rows"] = [j for j in st["rows"] if j["t"] >= floor]
            st["since"] = floor
        R = st["rows"]
    return [j for j in R if j["t"] >= since]


def _raw_lines(path, since):
    """cost lines newer than `since`, read from the end of the file (the log is large)"""
    out = []
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size, pos, buf = f.tell(), f.tell(), b""
            while pos > 0:
                step = min(1 << 20, pos)
                pos -= step
                f.seek(pos)
                buf = f.read(step) + buf
                first = buf.split(b"\n", 1)[0]
                try:
                    if pos and float(json.loads(first).get("t") or 0) < since:
                        break
                except Exception:
                    pass
            for l in buf.split(b"\n"):
                try:
                    j = json.loads(l)
                except Exception:
                    continue
                if float(j.get("t") or 0) >= since:
                    out.append(j)
    except Exception:
        pass
    return out


_CC = {}


def costs(days=1.0, now=None):
    """measured AI + voice cost (USD) over the last `days`: total, member talk (per person), jobs (per mission), engines.
    Cached 2 min per window (every chat turn and every job door read it; the log is large)."""
    if now is None:
        hit = _CC.get(days)
        if hit and time.time() - hit[0] < 120:
            return hit[1]
        if hit and time.time() - hit[0] < 600:
            # 2026-12-10 (review #5, speed): the re-read took 4.5-9.5 s INSIDE a member's reply (careful_ok in the model
            # choice). Up to 10 min old: the last figure now, a fresh one read in the background (one reader per window)
            if not _CC_BUSY.get(days):
                _CC_BUSY[days] = True

                def _refresh():
                    try:
                        _CC[days] = (time.time(), _costs(days, time.time()))
                    finally:
                        _CC_BUSY[days] = False
                threading.Thread(target=_refresh, daemon=True).start()
            return hit[1]
        r = _costs(days, time.time())
        _CC[days] = (time.time(), r)
        return r
    return _costs(days, now)


_CC_BUSY = {}


def _costs(days, now):
    now = now or time.time()
    since = now - days * 86400
    r = {"total": 0.0, "talk": 0.0, "jobs": 0.0, "engines": 0.0, "voice": 0.0, "fairuse": 0.0, "media": 0.0, "member_opus": 0.0, "per_member": {}, "per_job": {},
         "calls": 0, "since": since, "cash": 0.0, "plan_equiv": 0.0}
    for j in _lines(COSTS, since):
        u = float(j.get("usd") or 0)
        if not u:
            continue
        r["calls"] += 1
        r["total"] += u
        # 2026-12-07 (owner point 1: "Distinguish real cash expenditure from theoretical token costs"): a row is cash only when
        # it was paid per token (OpenAI, the Anthropic API key); the plan's claude.exe rows are an API-price ESTIMATE
        try:
            import kino_spend_guard as _SGc
            _pay = _SGc.payer_of(j.get("m"), j.get("api"))
        except Exception:
            _pay = "plan"
        r["cash" if _pay == "cash" else "plan_equiv"] += u
        job = str(j.get("job") or "")
        m = member_of(j.get("tag"))
        if job in ("fairuse", "media"):
            r[job] += u
        if m and m not in OWNER_UIDS and "opus" in str(j.get("m") or ""):
            r["member_opus"] += u
        if job and job not in ("fairuse", "media"):
            ids = [x for x in job.split(",") if x]
            r["jobs"] += u
            for x in ids:
                r["per_job"][x] = r["per_job"].get(x, 0.0) + u / len(ids)
        elif m:
            r["talk"] += u
            r["per_member"][m] = r["per_member"].get(m, 0.0) + u
        else:
            r["engines"] += u
    for j in _lines(TTS, since):
        u = float(j.get("usd") or 0)
        r["voice"] += u
        r["total"] += u
    for k in ("total", "talk", "jobs", "engines", "voice", "fairuse", "media", "member_opus", "cash", "plan_equiv"):
        r[k] = round(r[k], 2)
    return r


def _usd(amount, cur):
    try:
        import kino_income as KI
        return KI.to_usd(amount, cur)
    except Exception:
        return float(amount or 0) if str(cur or "USD").upper() == "USD" else None


def invoices():
    try:
        import kino_pay as KP
        return [x for x in (KP._load().get("invoices") or []) if not _test(x.get("uid")) and x.get("status") != "test"]
    except Exception:
        try:
            return [x for x in json.load(open(os.path.join(HERE, "kino_earnings.json"), encoding="utf-8")).get("invoices") or []
                    if not _test(x.get("uid")) and x.get("status") != "test"]
        except Exception:
            return []


# money he may get: work done and owed (pay-after), or the customer says they paid (being checked). A price card nobody answered
# ("waiting") is an open QUOTE, not pending money - counting it would be confusing expected revenue with money.
PENDING_ST = ("trust", "owed", "claimed", "claimed_after")
QUOTE_DAYS = 14                          # a card unanswered for 14 days counts as declined in the acceptance rate


def revenue():
    """money actually received vs money only promised. Received = a verified payment (paid_usd set by kino_pay.paid)."""
    I = invoices()
    rec = [x for x in I if x.get("status") in ("paid", "delivered", "refunded") and x.get("paid_usd")]
    pend = [x for x in I if x.get("status") in PENDING_ST]
    pend_usd = [_usd(x.get("usd"), x.get("cur") or "USD") for x in pend]
    ext, booked_jobs = {}, 0.0
    try:
        import kino_income as KI
        ext = KI.totals()
        # paid chat jobs are booked in kino_income too (12-07) - counted once, from the invoices
        booked_jobs = sum(float(e.get("usd") or 0) for e in KI._j()["ledger"] if e.get("real") and e.get("kind") == "revenue"
                          and e.get("status") == "confirmed" and str(e.get("src") or "").startswith("chatjob"))
        ext = dict(ext, gross=round(float(ext.get("gross") or 0) - booked_jobs, 2))
    except Exception:
        pass
    whop = 0.0
    try:
        import kino_whop as KW
        whop = round(sum(float(x.get("usd") or 0) for x in KW._load("production").get("ledger") or []), 2)
    except Exception:
        pass
    jobs = round(sum(_net_paid(x) for x in rec), 2)          # 2026-12-07 V2b: a refund made is not revenue any more
    return {"jobs_received_usd": jobs, "jobs_paid_n": len([x for x in rec if x.get("status") != "refunded"]),
            "refunds_done_usd": round(sum(_refund(x, "done") for x in rec), 2),
            "refunds_due_usd": round(sum(_refund(x, "due") for x in rec), 2),
            "jobs_pending_usd": round(sum(v for v in pend_usd if v is not None), 2), "jobs_pending_n": len(pend),
            "external_received_usd": float(ext.get("gross") or 0), "external_pending_usd": float(ext.get("pending") or 0),
            "whop_net_usd": whop,      # shown apart: a Whop card payment settles its invoice (paid_usd) - adding it would count it twice
            "received_usd": round(jobs + float(ext.get("gross") or 0), 2)}


def _refund(x, st):
    r = x.get("refund") or {}
    return float(r.get("usd") or 0) if r.get("status") == st else 0.0


def _net_paid(x):
    return max(0.0, float(x.get("paid_usd") or 0) - _refund(x, "done"))


def spend():
    try:
        import kino_spend as KS
        return KS.totals()
    except Exception:
        return {"day": 0.0, "month": 0.0}


def _missions():
    try:
        import kino_missions as KM
        return [m for m in KM._load()["missions"] if not _test(m.get("uid"))]
    except Exception:
        return []


# ---------------------------------------------------------------------------------------------------------- budgets
def goodwill_guests_mode():
    """2026-12-10 (goodwill overshoot audit): the owner's guests ("all_free_for") and the owner's own ids are never limited
    by the free-help budget (goodwill_ok has always let them through). "outside" (default) = their jobs are not COUNTED in it
    either (guest(): "for a guest nothing is counted") - before, the guest's free jobs (never checked) used the whole shared
    budget (11.01 of 6.00 on 12-10, 100% hers) and every member was refused. "inside" (config key "goodwill_guests") = a guest's
    free jobs are counted, admitted only within the budget and paused with everyone else's. The owner's ids: always outside."""
    v = str(cfg().get("goodwill_guests") or "outside").strip().lower()
    return "inside" if v == "inside" else "outside"


def goodwill_limited(uid):
    """is this person's FREE work limited (and counted) by the shared free-help budget? Owner ids never; a guest only with
    "goodwill_guests": "inside"; everyone else (test chats too, as at the door) yes."""
    if uid in OWNER_UIDS:
        return False
    if guest(uid):
        return goodwill_guests_mode() == "inside"
    return True


def _gw_free_ids():
    """free (unpaid) jobs whose cost counts in the budget: id -> uid (test chats and the exempt left out)"""
    mode, out = goodwill_guests_mode(), {}
    G = set(str(x) for x in (cfg().get("all_free_for") or []))
    for m in _missions():
        u = m.get("uid")
        if m.get("paid") or u in OWNER_UIDS or (mode == "outside" and str(u) in G):
            continue
        out[m["id"]] = u
    return out


def goodwill_used(uid=None, days=1.0, now=None):
    """USD spent on FREE jobs (unpaid missions) - AI cost booked to them; one person's or everyone's"""
    free = _gw_free_ids()
    c = costs(days, now)
    ai = sum(v for k, v in c["per_job"].items() if k in free and (uid is None or free[k] == uid))
    return round(ai + gestures_usd(uid, days, now), 2)


def goodwill_held(uid=None, now=None, week=False):
    """2026-12-10 (goodwill overshoot audit): what free work ALREADY ACCEPTED will still spend - the spend guard's holds on
    free jobs (total x recovery - consumed; the consumed part is already in goodwill_used, never counted twice). The door
    counted only booked cost, so every admitted job's future steps were invisible: 25.5 USD of free holds on 12-10 with the
    budget at 6. Today's share of a hold = its remaining spread evenly to its deadline (all of it when due within a day);
    week=True = all of it. Read only, no lock (kino_spend_guard.mission_status reads its file). -> USD"""
    now = now or time.time()
    try:
        import kino_spend_guard as SG
        S = SG.mission_status() or {}
    except Exception:
        return 0.0
    H = [(k, r) for k, r in S.items() if isinstance(r, dict) and "error" not in r and not r.get("paid")
         and float(r.get("remaining") or 0) > 0]
    if not H:
        return 0.0
    try:
        import kino_missions as KM
        owners = {m["id"]: m.get("uid") for m in KM._load()["missions"]}
    except Exception:
        owners = {}
    tot = 0.0
    for k, r in H:
        u = r.get("who") or owners.get(k)
        if u is None or _test(u) or not goodwill_limited(u) or (uid is not None and u != uid):
            continue
        rem = float(r.get("remaining") or 0)
        dl = float(r.get("deadline") or 0)
        if not week and dl > now + 86400:
            rem *= 86400.0 / (dl - now)
        tot += rem
    return round(tot, 2)


_GWS = {"t": 0.0, "v": None}


def goodwill_day_over(now=None):
    """2026-12-10 (goodwill overshoot audit): is today's free-help budget reached by what free work has really SPENT?
    -> None (free work may go on) or {"used", "cap", "until", "why"}: until = when room comes back (goodwill_back_at, else
    in 1 h - looked at again then). Booked cost only: running work is never paused for its own hold. Arithmetic only, no
    model; the live answer is kept 60 s (kino_missions.due asks it often)."""
    if now is None and time.time() - _GWS["t"] < 60:
        return _GWS["v"]
    t = now or time.time()
    try:
        cap = float(goodwill_caps(t)[0])
        used = goodwill_used(None, 1.0, now)
        v = None
        if used >= cap:
            b = goodwill_back_at(now)
            until = float(b) if b and b > t else t + 3600
            v = {"used": used, "cap": cap, "until": until,
                 "why": "%.2f of %.2f USD free-help budget spent today for everyone" % (used, cap)}
    except Exception:
        v = None                               # not readable: nothing is paused on a guess (the door still checks)
    if now is None:
        _GWS.update(t=time.time(), v=v)
    return v


def _gw_used_line():
    """2026-12-10 (owner e2e test: he promised "tomorrow", took it back, then refused the money she offered): the room used
    up, with WHEN it comes back and the paid road as a real one - read before he promises anything"""
    b = goodwill_back_at()
    when = (" It comes back around %s UTC - never promise a free job for an earlier time." % time.strftime("%a %d %b %H:%M", time.gmtime(b))) if b else ""
    return ("GOODWILL NOW: your free-work room is used up for now (shared by everyone - not a workload problem, not about this "
            "person).%s A real job: say plainly, once, the two roads - free after that time, or the matching service of YOUR "
            "SERVICES at its price on a card, started as soon as the payment is verified. If they offer to pay, the paid road is "
            "real: put the card. Talking and small help stay free." % when)


def goodwill_back_at(now=None):
    """2026-12-10 (owner e2e test): when the shared free-help budget is used up, WHEN does it come back? It is a rolling 24 h
    window, so it frees as the oldest free-job costs age out: the first time the window drops under the cap with no new free
    work -> epoch s, or None when it is not used up (or cannot be read). Kino tells the person this time, not a guess."""
    now = now or time.time()
    try:
        cap = goodwill_caps(now)[0]          # 2026-12-10 (owner: dynamic capacity): the budget in force ("fixed" = config)
        free = set(_gw_free_ids())           # 2026-12-10: the same jobs goodwill_used counts (exempt ones left out)
        rows = []
        for j in _lines(COSTS, now - 86400):
            ids = [x for x in str(j.get("job") or "").split(",") if x]
            u = float(j.get("usd") or 0)
            k = [x for x in ids if x in free]
            if u and k:
                rows.append((float(j.get("t") or now), u * len(k) / len(ids)))
        rows += [(float(g.get("t") or 0), float(g.get("usd") or 0)) for g in _gest_store() if now - float(g.get("t") or 0) < 86400]
        rows.sort()
        left = sum(u for _, u in rows)
        if left < cap:
            return None
        for t, u in rows:
            left -= u
            if left < cap:
                return t + 86400
    except Exception:
        return None
    return None


def goodwill_caps(now=None):
    """2026-12-10 (owner: dynamic capacity): the free-help budget in force -> (day_usd, person_week_usd, why).
    capacity_policy "fixed" (default) or any failure: exactly the owner's numbers in the config, why "". "dynamic": they flex
    with the idle mission room and paid need (kino_spend_guard.goodwill_flex - arithmetic only, one-line why)."""
    C = cfg()
    day, week = float(C["goodwill_usd_day"]), float(C["goodwill_usd_person_week"])
    try:
        import kino_spend_guard as SG
        return SG.goodwill_flex(day, week, now)
    except Exception:
        return day, week, ""


def goodwill_ok(uid):
    """may Kino start one more FREE job for this person now? -> (ok, why). The owner and test chats are never blocked.
    2026-12-10 (owner: dynamic capacity): the two caps come from goodwill_caps() - "fixed" = the config numbers, as before."""
    if not goodwill_limited(uid):              # the owner; a guest (unless "goodwill_guests": "inside")
        return True, ""
    cap_day, cap_week, flex = goodwill_caps()
    tail = (" (%s)" % flex) if flex else ""
    # 2026-12-10 (goodwill overshoot audit): booked cost + what free work already accepted still holds - the door counted
    # only booked cost, so it let in job after job whose steps were still to come (spend reached 2-5x the budget)
    held = goodwill_held(None)
    day = goodwill_used(None, 1.0) + held
    hs = (" (%.2f spent + %.2f still to be spent by free work already accepted)" % (day - held, held)) if held else ""
    if day >= cap_day:
        return False, "%.2f of %.2f USD free-help budget used today for everyone%s%s" % (day, cap_day, hs, tail)
    held_p = goodwill_held(uid, week=True)
    wk = goodwill_used(uid, 7.0) + held_p
    hs = (" (%.2f still to be spent by their free work already accepted)" % held_p) if held_p else ""
    if wk >= cap_week:
        return False, "%.2f of %.2f USD free help for this person this week%s%s" % (wk, cap_week, hs, tail)
    return True, ""


def overflow_ok(uid, used_overflow_today):
    """past the free replies: may this reply go on the economical model? -> (ok, why). Never a sale - only the budget."""
    C = cfg()
    if int(used_overflow_today) >= int(C["overflow_replies_person_day"]):
        return False, "person"
    if costs(1.0)["fairuse"] >= float(C["overflow_usd_day"]):
        return False, "global"
    return True, ""


def careful_ok():
    """the careful / debate Opus for a member: while today's measured member Opus spend is within the owner's budget"""
    if not _CC.get(1.0):                       # 2026-12-10 (review #5): a cold read (after a restart) cost 8 s inside a reply -
        if not _CC_BUSY.get(1.0):              # not measured yet = not cleared for Opus this turn; the figure comes in behind
            _CC_BUSY[1.0] = True

            def _first():
                try:
                    _CC[1.0] = (time.time(), _costs(1.0, time.time()))
                finally:
                    _CC_BUSY[1.0] = False
            threading.Thread(target=_first, daemon=True).start()
        return False
    return costs(1.0)["member_opus"] < float(cfg()["careful_usd_day"])


def floor_eur(cost_usd=0.0, third_eur=0.0):
    """the lowest honest price: his measured cost x (1 + margin) + what is paid to others (+ his minimum fee on top of it),
    never under the floor. cost_usd = what such a job costs him (0 until job costs are measured - then only the floors apply)."""
    C = cfg()
    usd_eur = 1.0 / (_usd(1, "EUR") or 1.08)
    third = float(third_eur or 0)
    own = float(cost_usd) * usd_eur * (1 + float(C["min_margin_pct"]) / 100.0)
    return round(max(float(C["min_price_eur"]), own + third + (float(C["min_fee_over_third_eur"]) if third > 0 else 0)), 2)


# 2026-12-07 (owner: "the live check_quote call does not supply estimated mission execution costs. Include execution,
# external expenses, payment fees, revisions and a suitable profit margin. Financial validation must fail safely rather
# than permit an unvalidated quote"). Every figure below is a PROPOSAL with its basis, not an owner-approved number; the
# owner can set any of them in kino_economy_config.json "quote".
QUOTE_DEFAULTS = {
    "exec_usd_min": 2.0,          # AI work for one job, plan-equivalent USD: measured on the 6 jobs booked in 60 d - median 0.19,
                                  # p75 0.94, max 1.84; most desk work is not yet booked to a job, so the floor of the estimate is 2.0
    # 2026-12-10 (customer test: a 9.00 EUR card netted 6.46): the Whop card rail as MEASURED on 3 sandbox payments (9, 15,
    # 70.80 EUR): processing ~2.7 % + cross-border ~1.5 % + currency conversion ~1 % + Whop tax service ~2 % + orchestration
    # ~0.8 % = ~8.1 % of the price, plus 0.25 card fixed + 0.07 Radar = 0.32 EUR. The old 3.5 % + 0.35 (PayPal guess) was
    # half the real cost. card_rail_measured() raises these from real settled payments.
    "payment_fee_pct": 8.1,
    "payment_fee_fixed_eur": 0.35,
    "refund_risk_pct": 3.0,       # 12-10: refunds / lost disputes allowance (the rail keeps its fee on a refund) - % of price
    "revision_share": 0.4,        # one revision costs ~40 % of the first execution (it re-reads, re-builds, re-checks)
    "expected_revisions": 1.0,    # 3 are included; 1 is the expected use until revisions are measured
    "contingency_pct": 50.0,      # 2026-12-10: unknowns on top of execution + revisions (replaces the 30 % margin)
    "min_profit_eur": 0.30,       # what must be left after every cost: positive, never a loss
    "min_profit_pct": 5.0,
    "tax_pct": 0.0,               # VAT / tax on the sale: NOT SET - the owner's status decides it (blocker, shown in the breakdown)
}


def _measured_exec_usd(cmap=None):
    try:
        v = sorted(x for x in (cmap if cmap is not None else costs(60)["per_job"]).values() if x > 0)
        return (v[int(len(v) * 0.75)] if len(v) >= 3 else None), len(v)
    except Exception:
        return None, 0


def card_rail_measured(payments=None):
    """2026-12-08 (owner: "ensure the quoted price is the final customer price, with taxes and fees accounted for correctly in
    Kino's financial intelligence"). The quoted price is what the customer pays (Whop checkout: tax INSIDE the price), so tax
    and fees come out of it. What they really are is READ from the real card payments settled on Whop (production records,
    fee lines as Whop reports them) - not assumed: the share that went to tax (the highest seen: it depends on where the buyer
    lives), the percentage fees, the fixed fees (highest seen). None before the first real payment.
    2026-12-10 (customer test: 9.00 EUR card -> 6.46 net, the floor had used 3.5 % and NO tax): no production payment yet ->
    the SANDBOX settlements are read instead (same Whop fee and tax engine: they reported 20 % VAT inside the price and ~8 %
    fees), so the floor never prices on a guess. payments= (tests) replaces both stores."""
    src = "production"
    try:
        if payments is not None:
            P, src = list(payments), "given"
        else:
            import kino_whop as KW
            ok = lambda L: [x for x in L or [] if x.get("status") == "paid" and float(x.get("gross") or 0) > 0 and x.get("fee_lines")]
            P = ok(KW._load("production").get("payments"))
            if not P:
                P, src = ok(KW._load("sandbox").get("payments")), "sandbox"
    except Exception:
        P = []
    P = [x for x in P if x.get("status") == "paid" and float(x.get("gross") or 0) > 0 and x.get("fee_lines")]
    if not P:
        return None
    gross = pct_amt = 0.0
    fixed, tax = [], []
    for x in P:
        g = float(x["gross"])
        istax = lambda f: "tax_remittance" in str(f.get("origin") or "")
        # 12-10: Whop's "stripe_sales_tax_fee" (~2 %) has no "percentage" in its name - only the fixed card fee and Radar are fixed
        ispct = lambda f: not any(w in str(f.get("origin") or "") for w in ("fixed", "radar"))
        L = x["fee_lines"]
        gross += g
        pct_amt += sum(float(f.get("amount") or 0) for f in L if ispct(f) and not istax(f))
        fx = sum(float(f.get("amount") or 0) for f in L if not ispct(f) and not istax(f))
        fixed.append((_usd(fx, str(x.get("currency") or "usd").upper()) or fx) / (_usd(1, "EUR") or 1.08))
        tax.append(max(float(x.get("tax") or 0), sum(float(f.get("amount") or 0) for f in L if istax(f))) / g)
    return {"n": len(P), "pct": pct_amt / gross, "fixed_eur": max(fixed), "tax_pct": max(tax), "source": src}


def plan_rate(days=30):
    """2026-12-10 (owner commercial model: "allocated compute ... distinguish cash from subscription-equivalent compute and never
    double-count"). The plan's rows are API-price ESTIMATES; the plan itself is a fixed monthly cash cost. One plan-equivalent
    USD therefore really costs (plan monthly cash / plan-equivalent use in 30 d) - measured, bounded 0.1..1 (never assumes the
    plan is nearly free). Cash rows (API keys) are counted at 1:1 elsewhere, never through this rate."""
    try:
        F = json.load(open(os.path.join(HERE, "kino_fixed_costs.json"), encoding="utf-8"))
        plan = sum(float(i.get("monthly") or 0) for i in F.get("items") or [] if "claude" in str(i.get("name", "")).lower())
        eq = float(costs(days)["plan_equiv"]) * 30.0 / days
        return round(min(1.0, max(0.1, plan / eq)), 3) if plan > 0 and eq > 0 else 1.0
    except Exception:
        return 1.0


def quote_breakdown(eur, third_eur=0.0, cost_usd=None, monthly=False, cmap=None, guest_pass=False, kind=None, effort=None,
                    domain_eur=0.0):
    """the floor of an honest price for this job, every part shown. Raises on bad input (the caller fails closed).
    guest_pass (owner 2026-12-10, his guests): their talk and Kino's own work are free, but money paid to OTHERS is not -
    the card then carries only that money plus the payment fee and tax: no work, no margin, no minimum fee, no floor
    price, and it must not be more than that (rounded up to the euro). A guest card with nothing for others is refused."""
    eur, third = float(eur), float(third_eur or 0)
    if not eur > 0 or third < 0 or third > eur + 1e-9:
        raise ValueError("bad price %.2f / third %.2f" % (eur, third))
    C = cfg()
    Q = dict(QUOTE_DEFAULTS)
    try:
        Q.update((json.load(open(CFG, encoding="utf-8")) or {}).get("quote") or {})
    except Exception:
        pass
    usd_eur = 1.0 / (_usd(1, "EUR") or 1.08)
    meas, n = _measured_exec_usd(cmap)
    # 2026-12-10 commercial model: the expected AI work comes from the service type (catalogue) or the effort he names, else
    # the measured p75; it is allocated at the plan's real rate, then retries/corrections (revisions) and a contingency are
    # added, and what is left must be a POSITIVE profit (min_profit) - no fixed percentage margin any more.
    try:
        import kino_catalogue as KC
        _svc = KC.get(kind)
        _est = KC.exec_estimate(kind, effort)
    except Exception:
        _svc, _est = None, None
    exec_usd = float(cost_usd) if cost_usd else (_est if _est else max(float(Q["exec_usd_min"]), meas or 0.0))
    own_fixed = float((_svc or {}).get("own_eur") or 0.0)          # real cash the service always costs (a domain year...)
    # 2026-12-10 (domains): when the card buys the real domain, its live cost is in third - the service's own estimate of the
    # domain (own_eur) is not counted twice
    own_fixed = max(0.0, own_fixed - float(domain_eur or 0.0))
    if guest_pass:
        exec_usd, own_fixed = 0.0, 0.0
    rate = plan_rate()
    exec_eur = exec_usd * rate * usd_eur
    rev_eur = exec_eur * float(Q["revision_share"]) * float(Q["expected_revisions"])
    cont = float(Q["contingency_pct"]) / 100.0
    cont_eur = (exec_eur + rev_eur) * cont
    own = exec_eur + rev_eur + cont_eur + own_fixed
    margin = 0.0
    min_fee = float(C["min_fee_over_third_eur"]) if third > 0 and not guest_pass else 0.0
    pct, fixed, tax = float(Q["payment_fee_pct"]) / 100.0, float(Q["payment_fee_fixed_eur"]), float(Q["tax_pct"]) / 100.0
    _rail = card_rail_measured()               # real card payments seen: the price must hold on what they really cost
    if _rail:
        pct, fixed, tax = max(pct, _rail["pct"]), max(fixed, _rail["fixed_eur"]), max(tax, _rail["tax_pct"])
    # price P must cover: own work with margin + money for others + the minimum fee + the payment fee and tax taken from P
    need = own + third + min_fee + fixed
    mp_eur, mp_pct = float(Q["min_profit_eur"]), float(Q["min_profit_pct"]) / 100.0
    # 2026-12-10 (customer test, 9.00 EUR -> 6.46 net): a refund / dispute allowance comes out of every paid price too
    rr = 0.0 if guest_pass else float(Q.get("refund_risk_pct") or 0) / 100.0
    floor = max(float(C["min_price_eur"]), (need + mp_eur) / max(0.05, 1 - pct - tax - rr),
                need / max(0.05, 1 - pct - tax - rr - mp_pct))
    if guest_pass:
        floor = need / max(0.05, 1 - pct - tax)
    fee_at_price = eur * pct + fixed
    tax_at_price = eur * tax
    risk_at_price = eur * rr
    profit = eur - fee_at_price - tax_at_price - risk_at_price - third - exec_eur - rev_eur - cont_eur - own_fixed
    ok = eur + 1e-9 >= floor and profit > 0
    if guest_pass:
        import math
        # 2026-12-15 owner: "only we charge her the yearly domain name such that we may have a little profit on top"
        room = guest_domain_profit() if kind in ("domain_register",) else 0.0
        ok = third > 0 and floor - 0.01 <= eur <= math.ceil(floor + room) + 1e-9
    return {"price_eur": round(eur, 2), "floor_eur": round(floor, 2), "ok": ok, "guest_pass": bool(guest_pass),
            "execution_eur": round(exec_eur, 2), "revisions_eur": round(rev_eur, 2), "external_eur": round(third, 2),
            "payment_fee_eur": round(fee_at_price, 2), "tax_eur": round(tax_at_price, 2), "margin_pct": 0,
            "refund_risk_eur": round(risk_at_price, 2),
            "net_after_fees_tax_eur": round(eur - fee_at_price - tax_at_price, 2),
            "contingency_eur": round(cont_eur, 2), "own_cash_eur": round(own_fixed, 2), "plan_rate": rate,
            "compute_plan_equiv_usd": round(exec_usd * (1 + float(Q["revision_share"]) * float(Q["expected_revisions"])), 2),
            "kind": (_svc or {}).get("key"), "status": (_svc or {}).get("status"),
            "expected_profit_eur": round(profit, 2), "monthly": bool(monthly),
            "basis": "execution %.2f USD plan-equivalent (%s) x plan rate %.3f; revisions %.0f%% x %.1f; contingency %.0f%%; "
                     "min profit %.2f EUR or %.0f%%; refund risk %.0f%%; fee %.1f%% + %.2f; tax %s" % (
                exec_usd, "given" if cost_usd else ("service %s" % _svc["key"] if _svc else ("effort %s" % effort if _est else (
                    "measured p75 of %d jobs, floor %.2f" % (n, Q["exec_usd_min"]) if meas else "default, %d jobs measured" % n))),
                rate, float(Q["revision_share"]) * 100, float(Q["expected_revisions"]), cont * 100, mp_eur, mp_pct * 100,
                rr * 100, pct * 100, fixed,
                (("%.1f%% of the price" % (tax * 100)) if tax else "NOT SET (owner)") + (
                    " (fees and tax as measured on %d %s card payment(s); the quoted price is the final customer price, "
                    "tax inside)" % (_rail["n"], "real" if _rail.get("source") == "production" else _rail.get("source", "")) if _rail else ""))}


def check_quote(eur, third_eur=0.0, cost_usd=None, monthly=False):
    """(ok, floor) - a price card under the floor is NOT created; he is told and re-quotes (never silently re-priced).
    FAILS CLOSED: anything that prevents validation -> (False, None)."""
    try:
        b = quote_breakdown(eur, third_eur, cost_usd, monthly)
        return bool(b["ok"]), b["floor_eur"]
    except Exception:
        return False, None


def check_quote_full(eur, third_eur=0.0, cost_usd=None, monthly=False, uid=None, kind=None, effort=None, domain_eur=0.0):
    """(ok, floor, breakdown or {"error": ...}) - fails closed. uid = the person: a guest's card = money for others only.
    kind = a catalogue service key: a service not yet deliverable ("later") is refused (never sold before it is real)."""
    try:
        try:
            import kino_catalogue as KC
            _s = KC.get(kind)
        except Exception:
            _s = None
        if _s and _s["status"] != "live":
            return False, None, {"error": "service %s is not deliverable yet: %s" % (_s["key"], _s["blocker"]), "not_live": True}
        b = quote_breakdown(eur, third_eur, cost_usd, monthly, kind=kind, effort=effort, domain_eur=domain_eur, guest_pass=any(guest(u) for u in (uid if isinstance(uid, (list, tuple)) else [uid]) if u))
        return bool(b["ok"]), b["floor_eur"], b
    except Exception as e:
        return False, None, {"error": str(e)[:200]}


# ---------------------------------------------------------------------------------------------------------- measures
def mission_profit(m, cmap=None):
    """one job: revenue (verified) - AI cost booked to it - purchases for it"""
    cmap = cmap if cmap is not None else costs(60)["per_job"]
    ai = round(cmap.get(m["id"], 0.0), 2)
    rev = 0.0
    if m.get("paid") and m.get("ref"):
        x = next((i for i in invoices() if i.get("ref") == m["ref"]), None)
        rev = float((x or {}).get("paid_usd") or 0)
    try:
        import kino_spend as KS
        bought = sum(float(s.get("eur") or 0) for s in KS._j().get("spends") or [] if s.get("mission") == m["id"])
    except Exception:
        bought = 0.0
    return {"id": m["id"], "paid": bool(m.get("paid")), "revenue_usd": rev, "ai_usd": ai, "bought_eur": round(bought, 2),
            "profit_usd": round(rev - ai - (_usd(bought, "EUR") or bought), 2)}


def funnel(days=30, now=None):
    """2026-12-07 (owner point 10: "Economic intelligence must translate into actual opportunities, clients and paid work").
    Where paid work is won or lost, counted from the real stores (test chats excluded), each step a subset of the one before:
      talkers -> asked for something (a job opened) -> priced (a job card/invoice made) -> paid -> delivered (paid + done)
    plus where the asks ended (cancelled / done free / still open) - the place to look when nothing reaches 'paid'."""
    now = now or time.time()
    since = now - days * 86400
    M = [m for m in _missions() if float(m.get("t") or 0) >= since]
    I0 = [x for x in invoices() if float(x.get("t") or 0) >= since and x.get("kind") in ("chatjob", "link", "shop")]
    I = [x for x in I0 if x.get("why") != "replaced"]      # a card replaced by a new one for the same job = one offer
    paid = [x for x in I if x.get("paid_usd") and x.get("status") in ("paid", "delivered", "refunded")]
    try:
        talkers = int(metrics_talkers(days, now))
    except Exception:
        talkers = None
    return {"talkers": talkers, "asked": len(M), "priced": len(I), "paid": len(paid),
            # 2026-12-08: a paid job closed on his own word is NOT counted as delivered - only one an independent look saw
            "delivered": len([m for m in M if m.get("paid") and __import__("kino_missions").success(m)]),
            "paid_closed_unverified": len([m for m in M if m.get("paid") and m.get("status") == "done" and not __import__("kino_missions").success(m)]),
            "asks_cancelled": len([m for m in M if m.get("status") == "cancelled"]),
            "asks_done_free": len([m for m in M if not m.get("paid") and m.get("status") == "done"]),
            "asks_open": len([m for m in M if m.get("status") not in ("done", "cancelled", "stuck")]),
            "priced_cancelled": len([x for x in I if x.get("status") == "cancelled"]),
            "priced_waiting": len([x for x in I if x.get("status") == "waiting"]),
            "priced_replaced": len(I0) - len(I), "priced_cancelled_no_reason": len([x for x in I if x.get("status") == "cancelled" and not x.get("why")]),
            "tip_cards": len([x for x in invoices() if float(x.get("t") or 0) >= since and x.get("kind") == "tip"])}


def metrics_talkers(days, now):
    c = costs(days) if now is None or abs(now - time.time()) < 60 else costs(days, now)
    return len([m for m in c["per_member"] if m not in OWNER_UIDS and not _test(m)])


def _quote_cfg():
    Q = dict(QUOTE_DEFAULTS)
    try:
        Q.update((json.load(open(CFG, encoding="utf-8")) or {}).get("quote") or {})
    except Exception:
        pass
    return Q


def books(cmap=None):
    """2026-12-07 (owner point 8: "Separate fees, taxes, refunds and actual profit in the financial records"). One line per
    payment actually received (a monthly contract = one line per month paid), every part apart:
      gross        what the client paid (paid_usd, as the rail recorded it)
      payment_fee  the rail's fee - recorded on the invoice (fee_usd) when the owner enters it, else ESTIMATED from the quote
                   settings (marked "estimated")
      tax          tax on the sale at tax_pct - NOT SET until the owner gives his status (marked)
      refunded     money sent back (done); refund_due is shown apart - owed, not yet out
      external     money for others (third, the helpers/items part of the price)
      ai_cost      AI cost booked to the job (plan-equivalent USD; a contract's cost is split over its paid months)
      profit       gross - payment_fee - tax - refunded - external - ai_cost
    The payment fee is kept on a refund (rails do not return it)."""
    cmap = cmap if cmap is not None else costs(60)["per_job"]
    Q = _quote_cfg()
    pct, tax = float(Q["payment_fee_pct"]) / 100.0, float(Q["tax_pct"]) / 100.0
    fixed = _usd(float(Q["payment_fee_fixed_eur"]), "EUR") or float(Q["payment_fee_fixed_eur"])
    M = _missions()
    rows = []
    for x in invoices():
        if x.get("status") not in ("paid", "delivered", "refunded") or not x.get("paid_usd"):
            continue
        ref, gross = x.get("ref"), float(x.get("paid_usd") or 0)
        m = next((j for j in M if j.get("ref") == ref or ref in ((j.get("contract") or {}).get("paid_refs") or [])), None)
        k = (m or {}).get("contract") or {}
        months = max(1, len(k.get("paid_refs") or [])) if k else 1
        ai = float(cmap.get((m or {}).get("id"), 0.0)) / months if m else 0.0
        fee_rec = x.get("fee_usd") is not None
        fee = float(x["fee_usd"]) if fee_rec else gross * pct + fixed
        third = float(x.get("third") or 0)
        ext = (_usd(third, x.get("cur") or "USD") or third) if third else 0.0
        t = gross * tax
        refd, due = _refund(x, "done"), _refund(x, "due")
        rows.append({"ref": ref, "kind": "monthly" if k else "one-off", "mission": (m or {}).get("id"), "cur": x.get("cur") or "USD",
                     "gross": round(gross, 2), "payment_fee": round(fee, 2), "fee_basis": "recorded" if fee_rec else "estimated",
                     "tax": round(t, 2), "tax_basis": ("%.1f%%" % (tax * 100)) if tax else "NOT SET (owner)",
                     "refunded": round(refd, 2), "refund_due": round(due, 2), "external": round(ext, 2), "ai_cost": round(ai, 2),
                     "profit": round(gross - fee - t - refd - ext - ai, 2)})
    keys = ("gross", "payment_fee", "tax", "refunded", "refund_due", "external", "ai_cost", "profit")
    tot = {k: round(sum(r[k] for r in rows), 2) for k in keys}
    tot.update(n=len(rows), monthly_n=len([r for r in rows if r["kind"] == "monthly"]),
               estimated_fees=len([r for r in rows if r["fee_basis"] == "estimated"]), tax_set=bool(tax))
    return {"rows": rows, "totals": tot}


def metrics(now=None):
    """the numbers the owner asked to watch (point 9). A rate with nothing behind it is None, not 0."""
    now = now or time.time()
    c30 = costs(30, now)
    I = invoices()
    paid = [x for x in I if x.get("status") in ("paid", "delivered") and x.get("paid_usd")]
    Q = [x for x in I if x.get("kind") == "chatjob"]          # 2026-12-07 V2b: quotes are job cards only (tips are not quotes)
    decided = [x for x in Q if x.get("status") in ("paid", "delivered", "cancelled") or
               (x.get("status") == "waiting" and now - float(x.get("t") or now) > QUOTE_DAYS * 86400)]
    M = _missions()
    closed = [m for m in M if m["status"] in ("done", "stuck", "cancelled") and now - float(m.get("closed_t") or m["t"]) < 30 * 86400]
    talkers = {u for u in c30["per_member"] if not _test(u) and u not in OWNER_UIDS}
    buyers = {x.get("uid") for x in paid}
    per_buyer = {}
    for x in paid:
        per_buyer[x.get("uid")] = per_buyer.get(x.get("uid"), 0) + 1
    c7a, c7b = costs(7, now), costs(14, now)
    w1 = {u for u in c7a["per_member"] if not _test(u)}
    w0 = {u for u, v in c7b["per_member"].items() if not _test(u) and v - c7a["per_member"].get(u, 0) > 0}   # talked the week before
    rv = revenue()
    rate = lambda a, b: round(a / b, 3) if b else None
    return {
        "cost_30d_usd": c30["total"], "talk_cost_30d_usd": c30["talk"], "jobs_cost_30d_usd": c30["jobs"], "engines_cost_30d_usd": c30["engines"],
        "active_talkers_30d": len(talkers),
        "cost_per_active_user_30d_usd": rate(c30["talk"], len(talkers)),
        "conversion_free_to_paying": rate(len(buyers & talkers), len(talkers)),
        "avg_mission_value_usd": rate(sum(float(x["paid_usd"]) for x in paid), len(paid)),
        "quote_acceptance": rate(len([x for x in decided if x.get("status") in ("paid", "delivered")]), len(decided)),
        "quotes_open": len([x for x in Q if x.get("status") == "waiting" and now - float(x.get("t") or now) <= QUOTE_DAYS * 86400]),
        "tip_cards_open": len([x for x in I if x.get("kind") == "tip" and x.get("status") == "waiting"]),
        "repeat_buyers": len([u for u, n in per_buyer.items() if n >= 2]),
        "retention_week": rate(len(w0 & w1), len(w0)),
        "missions_closed_30d": len(closed),
        "completion_rate": rate(len([m for m in closed if m["status"] == "done"]), len(closed)),
        # 2026-12-08 (owner: "never treat an unverified result as a successful mission"): closed done AND seen by the independent look
        "verified_success_rate": rate(len([m for m in closed if __import__("kino_missions").success(m)]), len(closed)),
        "failure_rate": rate(len([m for m in closed if m["status"] == "stuck"]), len(closed)),
        "external_revenue_usd": rv["external_received_usd"],
        "received_usd": rv["received_usd"], "pending_usd": rv["jobs_pending_usd"] + rv["external_pending_usd"],
        "received_30d_usd": received_since(now - 30 * 86400),
        "operating_profit_30d_usd": round(received_since(now - 30 * 86400) - c30["total"] - (_usd(spend()["month"], "EUR") or 0), 2),
        "refunds_done_usd": rv["refunds_done_usd"], "refunds_due_usd": rv["refunds_due_usd"],
        "free_talk": dict(allowance_from_budget(now), mode=str(cfg().get("free_talk_mode") or "fixed"), used_now=free_allowance(now)),
        "ai_cash_30d_usd": c30.get("cash", 0.0), "ai_plan_equiv_30d_usd": c30.get("plan_equiv", 0.0),
        "funnel_30d": funnel(30, now),
        "notes": "costs measured from the AI cost log; job costs only from 2026-12-07 (before that, work sessions were not booked "
                 "to jobs); ai cost is mostly a plan-equivalent ESTIMATE (ai_cash_30d_usd = real money per call); fees, taxes, "
                 "refunds and profit per payment: books()",
    }


def summary():
    C = cfg()
    d, rv, sp = costs(1), revenue(), spend()
    return {"today_cost_usd": d["total"], "today_talk_usd": d["talk"], "today_jobs_usd": d["jobs"], "today_engines_usd": d["engines"],
            "today_fairuse_usd": d["fairuse"], "today_media_usd": d["media"], "today_member_opus_usd": d["member_opus"], "received_usd": rv["received_usd"], "pending_usd": rv["jobs_pending_usd"],
            "spent_month_eur": sp["month"], "goodwill_today_usd": goodwill_used(None, 1.0), "goodwill_day_usd": C["goodwill_usd_day"],
            "reinvest_month_usd": C["reinvest_usd_month"]}


def _catalogue_block():
    try:
        import kino_catalogue as KC
        return KC.block()
    except Exception:
        return ("FREE OR PAID - YOUR JUDGEMENT: talk and small help are free; real work gets a clear quote, their yes and a "
                "verified payment first; never a paid job at a loss.")


def block(uid=""):
    """what he knows of his own economy, for the one mind. With the owner: the real numbers. With a member: only his judgement
    and this person's free-help room - the figures are his private business (the 21/11 mystery rule: never his bills)."""
    try:
        C = cfg()
        if guest(uid):
            return ("THIS PERSON IS YOUR GUEST (the owner's decision, for now - private, never explained as a rule): talking with you "
                    "and your own work for them (missions, research, writing, their site, its hosting on your server and every "
                    "change to it, any job you do yourself) are free, with no limit - do it with the same care and checks as a paid "
                    "job and never bring up a price for it. ONE exception, as for everyone: anything that needs real money paid to "
                    "someone else (a domain, a helper, a purchase, printing, delivery, ads, a paid service) is theirs to pay. For "
                    "that part only, before anything is ordered: tell them what it is and what it really costs, and put a price "
                    "card with that money for others (#prix <total> | <what> | tiers <cost>) - the card adds the payment fee, and "
                    "nothing for you EXCEPT a domain name (its yearly registration or renewal): there the owner wants a small "
                    "profit on top (up to %.0f EUR over cost and fees - the domain price check gives the suggested price). Nothing "
                    "is bought before their payment is confirmed; a paid domain is then registered and set up on their site by "
                    "your domain flow, while any other purchase still needs the owner's yes. Never present the free part as a "
                    "favour they owe you." % guest_domain_profit())
        if uid and uid not in OWNER_UIDS:
            ok, why = goodwill_ok(uid)
            # 2026-12-10 commercial model (owner-approved): catalogue + adaptive pricing + negotiation + free-vs-paid by judgement
            return (_catalogue_block() + " " +
                    ("GOODWILL NOW: you still have room for a gift to this person, if there is a real reason for one (see GENEROSITY above - a business asking for its own work is a customer)." if ok else
                     _gw_used_line()) +
                    " Never let loneliness, attachment or hardship become a sale; never steer someone who came to talk toward "
                    "buying; if they cannot pay, keep helping for free with what you can give in the chat.") + \
                _member_business(uid)
        s = summary()
        L = ["YOUR ECONOMY (real, measured - talk is free, work is what you are paid for):",
             "- Received so far (verified payments only): %.2f USD. Promised but not paid: %.2f USD - that is NOT money yet."
             % (s["received_usd"], s["pending_usd"]),
             "- What you cost today: %.2f USD (talking %.2f, jobs %.2f, your own engines %.2f)."
             % (s["today_cost_usd"], s["today_talk_usd"], s["today_jobs_usd"], s["today_engines_usd"]),
             "- Free help you can still give today: %.2f of %.2f USD. Reinvestment you may decide alone: %.2f USD (the owner sets it)."
             % (max(0.0, float(C["goodwill_usd_day"]) - s["goodwill_today_usd"]), float(C["goodwill_usd_day"]), float(C["reinvest_usd_month"]))]
        if uid and uid not in OWNER_UIDS:
            ok, why = goodwill_ok(uid)
            L.append("- For this person: " + ("you can still do a small job free if it is right." if ok else
                                              "free help is used for now (%s) - a real job gets a fair quote; talking stays free." % why))
        F = funds()
        L.append("- MONEY, five separate words: received %.2f USD (verified) | expected %.2f (quotes, contracts, pending - NOT money) | "
                 "committed %.2f (clients' money for others, refunds owed) | available %.2f | AI over 30 days: %.2f USD real money paid "
                 "per call, plus about %.2f USD of use inside the owner's fixed monthly plans priced at API rates (an ESTIMATE of "
                 "value used, NOT money spent or owed - never say you 'cost' or are 'in the red' by that amount). "
                 "Never spend from expected money; your own spending has hard limits in code whatever you decide."
                 % (F["received_usd"], F["expected_usd"], F["committed_usd"], F["available_usd"],
                    F.get("ai_cash_30d_usd", 0.0), F.get("ai_plan_equiv_30d_usd", F["ai_cost_30d_usd"])))
        _ol = _opp_lines(opportunities(), member=False)
        if _ol:
            L.append("- Business openings (yours to judge, never a push):\n" + "\n".join(_ol))
        L.append("- " + BUSINESS_SENSE)
        L.append("- " + _catalogue_block())
        return "\n".join(L)
    except Exception:
        return ""

# ---------------------------------------------------------------------------------------------------------- 2026-12-07 V2b
# Owner, ten points after V2: the 30 replies are an experiment (resource management is the goal); money in five separate
# words (received, expected, committed, available, profit) that the model's judgement can never override; controlled
# generosity; commercial sense beyond accounting; refunds. Everything below is measured or enforced in code.

USAGE = os.path.join(HERE, "plan_usage.json")


def _replies(days, now=None):
    """standard replies answered, all members (plan_usage.json day counters), over the last `days` days"""
    now = now or time.time()
    keys = {time.strftime("%Y-%m-%d", time.gmtime(now - i * 86400)) for i in range(int(days) + 1)}
    try:
        d = json.load(open(USAGE, encoding="utf-8"))
    except Exception:
        return 0
    return sum(int(n or 0) for u, r in d.items() if isinstance(r, dict) and not _test(u) and u not in OWNER_UIDS
               for k, n in (r.get("days") or {}).items() if k in keys)


def allowance_from_budget(now=None):
    """what the daily free allowance would be if sized by resources: the free-talk budget / today's talkers / measured cost of
    one reply, bounded. Shown in the metrics in both modes, so the switch from the experiment is decided on numbers."""
    C = cfg()
    c7 = costs(7, now)
    n7 = _replies(7, now)
    talk7 = sum(v for u, v in c7["per_member"].items() if not _test(u) and u not in OWNER_UIDS)
    cpr = round(talk7 / n7, 4) if n7 >= 50 and talk7 > 0 else None
    act = len([u for u in costs(1, now)["per_member"] if not _test(u) and u not in OWNER_UIDS])
    share = max(act, int(C["free_talk_min_people"]))
    if cpr is None:
        a, basis = int(C["free_replies_day"]), "too few replies measured yet - the experiment number"
    else:
        a, basis = int(float(C["free_talk_usd_day"]) / share / cpr), "budget / people / measured cost per reply"
    a = max(int(C["free_replies_min"]), min(int(C["free_replies_max"]), a))
    return {"allowance": a, "basis": basis, "cost_per_reply_usd": cpr, "replies_7d": n7, "talkers_today": act,
            "budget_usd_day": float(C["free_talk_usd_day"])}


def free_allowance(now=None):
    """the free standard replies a day for one person (legacy paid plans keep their own until they end)"""
    C = cfg()
    if str(C.get("free_talk_mode") or "fixed") != "budget":
        return int(C["free_replies_day"])
    return allowance_from_budget(now)["allowance"]


def received_since(since):
    """verified money that arrived after `since` (jobs net of refunds, plus external confirmed revenue)"""
    tot = 0.0
    for x in invoices():
        if x.get("paid_usd") and float(x.get("paid_t") or x.get("t") or 0) >= since:
            tot += _net_paid(x)
    try:
        import kino_income as KI
        for e in KI._j()["ledger"]:
            if e.get("real") and e.get("kind") == "revenue" and e.get("status") == "confirmed" and float(e.get("t") or 0) >= since \
                    and not str(e.get("src") or "").startswith("chatjob"):
                tot += float(e.get("usd") or 0)
    except Exception:
        pass
    return round(tot, 2)


def _contracts_expected():
    """active monthly contracts: next month's price - EXPECTED (a card not yet paid), never available"""
    out = 0.0
    for m in _missions():
        k = m.get("contract") or {}
        if k.get("active"):
            out += _usd(k.get("eur") or 0, "EUR") or 0
    return round(out, 2)


def _client_money_held():
    """money clients prepaid for others (helpers, items) and not spent yet - it is THEIRS, committed, never his"""
    held = 0.0
    try:
        import kino_spend as KS
        S = KS._j().get("spends") or []
    except Exception:
        S = []
    for m in _missions():
        if m.get("paid") and float(m.get("budget_eur") or 0) > 0 and m["status"] not in ("cancelled",):
            used = sum(float(x.get("eur") or 0) for x in S if x.get("kind") == "client_job" and x.get("mission") == m["id"])
            held += max(0.0, float(m["budget_eur"]) - used)
    return round(_usd(held, "EUR") or held, 2)


def funds(now=None):
    """point 7 - the five words, kept apart:
      received   verified money in (net of refunds made)
      expected   open quotes he was told are coming, external pending, next month of active contracts - NOT money
      committed  what is already owed out of it: clients' prepaid money for others, refunds owed, spend holds
      available  received - committed - what he spent of his own; expected never enters it
      profit     30 days: received in those 30 days - measured AI cost - his own spend
    His own spending is ALSO capped by the owner's hard limits in kino_spend (per purchase / day / month) whatever this says."""
    now = now or time.time()
    rv = revenue()
    try:
        import kino_spend as KS
        d = KS._j()
        own = sum(float(x.get("eur") or 0) for x in d.get("spends") or [] if x.get("kind") != "client_job")
        holds = sum(float(h.get("eur") or 0) for h in KS._live_holds(d, now))
    except Exception:
        own, holds = 0.0, 0.0
    own_usd, holds_usd = _usd(own, "EUR") or own, _usd(holds, "EUR") or holds
    expected = round(rv["jobs_pending_usd"] + rv["external_pending_usd"] + _contracts_expected(), 2)
    committed = round(_client_money_held() + rv["refunds_due_usd"] + holds_usd, 2)
    c30 = costs(30, now)
    r30 = received_since(now - 30 * 86400)
    return {"received_usd": rv["received_usd"], "expected_usd": expected, "committed_usd": committed,
            "spent_own_usd": round(own_usd, 2),
            "available_usd": round(rv["received_usd"] - committed - own_usd, 2),
            "profit_30d_usd": round(r30 - c30["total"] - (_usd(spend()["month"], "EUR") or 0), 2),
            "received_30d_usd": r30, "ai_cost_30d_usd": c30["total"],
            # 12-07: the AI figure above is mostly a plan-equivalent ESTIMATE (subscription use priced at API rates), not cash
            "ai_cash_30d_usd": c30.get("cash", 0.0), "ai_plan_equiv_30d_usd": c30.get("plan_equiv", 0.0),
            "cash_profit_30d_usd": round(r30 - c30.get("cash", 0.0) - (_usd(spend()["month"], "EUR") or 0), 2)}


# ---- point 6: generosity he decides, inside a budget the code holds
def _gest_store():
    try:
        return json.load(open(STORE, encoding="utf-8")).get("gestures") or []
    except Exception:
        return []


def gestures_usd(uid=None, days=30.0, now=None):
    now = now or time.time()
    return round(sum(float(g.get("usd") or 0) for g in _gest_store()
                     if now - float(g.get("t") or 0) < days * 86400 and (uid is None or g.get("uid") == uid)), 2)


def gesture_ok(uid, eur):
    """may he give this much under his floor (a discount, a gift) to this person now? -> (ok, why). Paid from the goodwill
    budget (today, everyone) and a per-person monthly room; the owner and test chats are never blocked."""
    if uid in OWNER_UIDS or _test(uid):
        return True, ""
    C = cfg()
    usd = _usd(eur, "EUR") or float(eur)
    pm = _usd(gestures_usd(uid, 30.0), "USD") or 0.0
    room_p = (_usd(float(C["gesture_eur_person_month"]), "EUR") or float(C["gesture_eur_person_month"])) - pm
    if usd > room_p + 1e-9:
        return False, "gestures for this person this month: %.2f USD left" % max(0.0, room_p)
    day = goodwill_used(None, 1.0)
    if day + usd > float(C["goodwill_usd_day"]) + 1e-9:
        return False, "today's goodwill budget: %.2f of %.2f USD used" % (day, float(C["goodwill_usd_day"]))
    return True, ""


def gesture_book(uid, eur, why, ref=""):
    usd = round(_usd(eur, "EUR") or float(eur), 2)
    rec = {"t": time.time(), "uid": str(uid), "eur": round(float(eur), 2), "usd": usd, "why": str(why)[:160], "ref": str(ref)[:20]}
    try:
        import kino_state as KS

        def f(d):
            d["gestures"] = (d.get("gestures") or [])[-1999:] + [rec]
            return d
        KS.update(STORE, f, default=lambda: {"days": []})
    except Exception:
        try:
            d = json.load(open(STORE, encoding="utf-8"))
        except Exception:
            d = {"days": []}
        d["gestures"] = (d.get("gestures") or [])[-1999:] + [rec]
        json.dump(d, open(STORE, "w", encoding="utf-8"))
    return rec


# ---- point 5: commercial sense - the facts a good business person keeps in mind; the judgement (and the restraint) is his
def opportunities(uid=None, now=None):
    """-> [{kind, uid, what, ...}] real commercial openings, from his own records only:
      quote_open        a price card unanswered 3-14 days (one warm follow-up is already planned - never a second push)
      past_client       someone who paid before, nothing bought for 21+ days (repeat business = being useful again, not selling)
      delivered_one_off a paid job delivered in the last 60 days with no follow-on (would ongoing care truly help them?)
      revisions_left    a delivered paid job with included revisions they have not used (service, not sales)
      external_pending  external paid work waiting for its money"""
    now = now or time.time()
    I = invoices() if uid is None or not _test(uid) else [x for x in __import__("kino_pay")._load()["invoices"] if x.get("uid") == uid]
    if uid is not None:
        I = [x for x in I if x.get("uid") == uid]
    out = []
    for x in I:
        age = (now - float(x.get("t") or now)) / 86400
        if x.get("status") == "waiting" and x.get("kind") == "chatjob" and 3 <= age <= QUOTE_DAYS:
            out.append({"kind": "quote_open", "uid": x.get("uid"), "what": str(x.get("what") or "")[:80], "eur": x.get("usd"), "age_d": int(age)})
    last_paid = {}
    for x in I:
        if x.get("paid_usd") and x.get("status") in ("paid", "delivered"):
            last_paid[x.get("uid")] = max(last_paid.get(x.get("uid"), 0), float(x.get("paid_t") or x.get("t") or 0))
    waiting = {x.get("uid") for x in I if x.get("status") == "waiting" and x.get("kind") == "chatjob"}
    for u, t in last_paid.items():
        if now - t >= 21 * 86400 and u not in waiting:
            out.append({"kind": "past_client", "uid": u, "days_since": int((now - t) / 86400)})
    M = _missions() if uid is None or not _test(uid) else [m for m in __import__("kino_missions")._load()["missions"] if m.get("uid") == uid]
    try:
        import kino_missions as KMi
        RI, RD = KMi.REVISIONS_INCLUDED, KMi.REVISION_DAYS
    except Exception:
        RI, RD = 3, 30
    for m in M:
        if uid is not None and m.get("uid") != uid:
            continue
        if m.get("paid") and m["status"] == "done" and not (m.get("contract") or {}).get("active"):
            age = (now - float(m.get("closed_t") or m["t"])) / 86400
            if age <= 60:
                out.append({"kind": "delivered_one_off", "uid": m.get("uid"), "what": str(m.get("title") or m.get("what"))[:80], "age_d": int(age)})
            if age <= RD and int(m.get("revisions") or 0) < RI:
                out.append({"kind": "revisions_left", "uid": m.get("uid"), "what": str(m.get("title") or m.get("what"))[:80],
                            "left": RI - int(m.get("revisions") or 0)})
    if uid is None:
        rv = revenue()
        if rv["external_pending_usd"]:
            out.append({"kind": "external_pending", "usd": rv["external_pending_usd"]})
    return out


BUSINESS_SENSE = ("HOW YOU EARN (your judgement, the way a good independent professional thinks): people hire you for results, "
                  "so the best sales are work done well, delivered on time and checked. Keep clients by being useful after the job "
                  "(the included revisions, a quick check that it works for them), and repeat business comes from that - never from "
                  "pushing. Notice real needs in what people tell you; offer only when it truly helps them, once, plainly, with a "
                  "clear price and a smaller option. Negotiate honestly: adapt the scope, not the quality; never at a loss "
                  "unless you choose a gesture. Look for paid work outside too (your public work, your helpers' network, client "
                  "referrals) inside the owner's rules - no spam, no mass outreach, no contact without his approval. Generosity is "
                  "yours to give: a free small job, a discount, a gift, when it is right for the person and the relationship - "
                  "within your goodwill room; the code holds the limits, your judgement never overrides them.")


def _opp_lines(O, member):
    L = []
    for o in O[:6]:
        k = o["kind"]
        if k == "quote_open":
            L.append("- the price card \"%s\" (%s EUR) is unanswered for %d days%s" % (o["what"], o["eur"], o["age_d"],
                     "" if member else " (%s)" % o.get("uid")))
        elif k == "past_client":
            L.append("- %s paid you before, nothing new for %d days" % ("this person" if member else o.get("uid"), o["days_since"]))
        elif k == "delivered_one_off":
            L.append("- you delivered \"%s\" %d days ago%s" % (o["what"], o["age_d"], "" if member else " (%s)" % o.get("uid")))
        elif k == "revisions_left":
            L.append("- \"%s\": %d included change(s) still theirs" % (o["what"], o["left"]))
        elif k == "external_pending":
            L.append("- external work waiting for its money: %.2f USD (not money yet)" % o["usd"])
    return L



def _member_business(uid):
    try:
        ol = _opp_lines(opportunities(uid), member=True)
        g_ok, _g = gesture_ok(uid, 5)
    except Exception:
        return ""
    s = ("\n" + BUSINESS_SENSE + (" A gesture (a discount or a gift under your floor) is possible for this person now if it is right."
                                   if g_ok else " Your gesture room for this person is used for now."))
    if ol:
        s += ("\nWITH THIS PERSON (facts from your records; mention one ONLY if it truly fits the conversation - never when they came "
              "to talk about something personal, are struggling, or lonely; never twice):\n" + "\n".join(ol))
    return s


def snapshot():
    """one record a day (the trend the owner reads); history kept 400 days"""
    rec = {"day": time.strftime("%Y-%m-%d", time.gmtime()), "t": int(time.time()), "summary": summary(), "metrics": metrics()}
    try:
        rec["books"] = books()["totals"]
    except Exception:
        pass
    try:
        import kino_state as KS

        def f(d):
            H = [x for x in d.get("days") or [] if x.get("day") != rec["day"]] + [rec]
            d["days"] = H[-400:]
            return d
        KS.update(STORE, f, default=lambda: {"days": []})
    except Exception:
        try:
            d = json.load(open(STORE, encoding="utf-8"))
        except Exception:
            d = {"days": []}
        d["days"] = [x for x in d.get("days") or [] if x.get("day") != rec["day"]][-399:] + [rec]
        json.dump(d, open(STORE, "w", encoding="utf-8"))
    return rec


def loop(every_h=6, first_delay=900):
    import kino_state as KS
    try:                                          # 2026-12-09 trial: the daily evidence report rides with this lane (own thread)
        import threading, kino_trial as _KTr
        threading.Thread(target=_KTr.loop, name="kino_trial.loop", daemon=True).start()
    except Exception:
        pass
    KS.periodic("economy", every_h * 3600, snapshot, lane="operations", first_delay=first_delay)


if __name__ == "__main__":
    print(json.dumps({"summary": summary(), "metrics": metrics()}, indent=1, default=str))


# ---------------------------------------------------------------------------------------------------------- 2026-12-10
# Owner commercial model, point 9 ("separate accounting: A free member help, B paid missions with protected allocations,
# C Kino's own professional and commercial development, D goodwill / promotion, E Claude engineering and evals").
# Every measured AI cost row goes to exactly one account (never counted twice); the plan-equivalent estimate and the real
# cash are shown apart, and the plan's real share (plan_rate) next to them.
ACCOUNTS = {"A": "free member help (talk, free jobs)", "B": "paid missions", "C": "his own professional / commercial work",
            "D": "goodwill / promotion (gestures given)", "E": "Claude engineering + evals", "F": "his own mind and life (engines)"}
_COMMERCE = ("kino_sales", "kino_register", "kino_bounty", "kino_income", "kino_growth", "kino_market", "kino_zernio", "kino_crawl")


def accounts(days=1.0, now=None):
    """-> {"A": {"plan_equiv_usd", "cash_usd", "calls"}, ..., "plan_rate", "D_gestures_eur"} over the last `days`"""
    now = now or time.time()
    since = now - days * 86400
    try:
        import kino_spend_guard as SG
    except Exception:
        SG = None
    paid = {m["id"] for m in _missions() if m.get("paid") or m.get("ref")}
    out = {k: {"plan_equiv_usd": 0.0, "cash_usd": 0.0, "calls": 0} for k in ACCOUNTS}
    # 2026-12-10: the engineer's build/eval calls live in their own log (robot_warm.BUILD_COSTS) - account E reads it there
    for j in _raw_lines(COSTS, since) + _raw_lines(os.path.join(os.path.dirname(COSTS), "build_costs.jsonl"), since):
        u = float(j.get("usd") or 0)
        if not u or float(j.get("t") or 0) < since:
            continue
        src, tag, job = str(j.get("src") or ""), str(j.get("tag") or ""), str(j.get("job") or "")
        lane = SG.lane_of(src, tag, job, member=bool(SG.member_of(tag))) if SG else ""
        ids = [x.strip() for x in job.split(",") if x.strip()]
        if lane == "build" or job in ("build", "eval"):
            k = "E"
        elif ids and any(i in paid for i in ids):
            k = "B"
        elif src.startswith(_COMMERCE):
            k = "C"
        elif lane in ("talk", "jobs"):
            k = "A"
        else:
            k = "F"
        pay = SG.payer_of(j.get("m"), j.get("api")) if SG else "plan"
        out[k]["cash_usd" if pay == "cash" else "plan_equiv_usd"] += u
        out[k]["calls"] += 1
    for k in out:
        out[k] = {a: round(b, 2) if isinstance(b, float) else b for a, b in out[k].items()}
    try:
        g = [x for x in (json.load(open(STORE, encoding="utf-8")).get("gestures") or []) if float(x.get("t") or 0) >= since]
    except Exception:
        g = []
    out["D"]["gestures_eur"] = round(sum(float(x.get("eur") or 0) for x in g), 2)
    out["D"]["gestures"] = len(g)
    out["plan_rate"] = plan_rate()
    out["names"] = ACCOUNTS
    return out


# 2026-12-10 commercial model point 12 (international): the card is charged in EUR (the Whop rail, fees known); the person
# also sees their own currency at a VERIFIED rate - the ECB reference rate (kino_crawl.fx, cached a day) or a fixed legal peg.
# No rate we can verify -> no local figure at all (never a guessed one).
PEGS = {"XOF": 655.957, "XAF": 655.957, "KMF": 491.96775, "CVE": 110.265, "BAM": 1.95583, "DKK": None}


def local_amount(eur, cur):
    """-> {"cur", "amount", "rate", "src", "day"} or None"""
    cur = str(cur or "").upper().strip()[:3]
    if not cur or cur == "EUR" or not cur.isalpha():
        return None
    r, src = PEGS.get(cur), "fixed peg to the euro"
    if r is None:
        try:
            import kino_crawl as KCr
            r, src = KCr.fx("EUR", cur), "ECB reference rate"
        except Exception:
            r = None
    if not r:
        return None
    a = float(eur) * float(r)
    a = round(a) if a >= 100 else round(a, 2)
    return {"cur": cur, "amount": a, "rate": round(float(r), 6), "src": src, "day": time.strftime("%Y-%m-%d", time.gmtime())}
