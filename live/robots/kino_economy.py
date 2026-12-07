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
import json, os, time

HERE = os.path.dirname(os.path.abspath(__file__))
COSTS = os.path.join(HERE, "brain_costs.jsonl")
TTS = os.path.join(HERE, "tts_costs.jsonl")
CFG = os.path.join(HERE, "kino_economy_config.json")
STORE = os.path.join(HERE, "kino_economy.json")          # daily snapshots (gitignored, like every robots/*.json store)
OWNER_UIDS = ("kino", "std", "expenses")
DEFAULTS = {
    # experimental starting numbers (owner decision 12-07: "the initial 30-reply allowance is experimental"); re-sized on
    # measured costs. All USD (the cost log is in USD; no exchange-rate guess on a budget).
    "free_replies_day": 30,
    "overflow_usd_day": 3.0,             # all members together: economical replies past the 30, per day
    "overflow_replies_person_day": 60,   # one person: economical replies past the 30, per day (then the allowance renews)
    "goodwill_usd_day": 6.0,             # all free jobs together, AI + purchases, per day
    "goodwill_usd_person_week": 3.0,     # one person's free jobs, per 7 days
    "careful_usd_day": 3.0,              # members together: the careful/debate Opus per day (the owner: unlimited)
    "reinvest_usd_month": 0.0,           # owner sets it; until then Kino reinvests nothing on his own
    "min_margin_pct": 30,                # a quote never under cost x 1.3 ...
    "min_price_eur": 3,                  # ... nor under this floor (the old #prix allowed 2; small "pay after" jobs stay possible)
    "min_fee_over_third_eur": 5,         # when part of the price is paid to others (tiers), his own fee is at least this (gateway)
    "set": "2026-12-07 defaults (owner decision: talk free, pay for work)",
}


def cfg():
    c = dict(DEFAULTS)
    try:
        c.update(json.load(open(CFG, encoding="utf-8")))
    except Exception:
        pass
    return c


def _test(uid):
    return str(uid or "").startswith("kctest")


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


def _lines(path, since):
    """cost lines newer than `since` - parsed once (only t/usd/tag/job kept), reused 2 min for every narrower window"""
    now = time.time()
    hit = _LC.get(path)
    if hit and hit[1] <= since and now - hit[0] < 120:
        return [j for j in hit[2] if j["t"] >= since]
    rows = [{"t": float(j.get("t") or 0), "usd": j.get("usd"), "tag": j.get("tag"), "job": j.get("job"), "m": j.get("m")} for j in _raw_lines(path, since)]
    _LC[path] = (now, since, rows)
    return rows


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
        r = _costs(days, time.time())
        _CC[days] = (time.time(), r)
        return r
    return _costs(days, now)


def _costs(days, now):
    now = now or time.time()
    since = now - days * 86400
    r = {"total": 0.0, "talk": 0.0, "jobs": 0.0, "engines": 0.0, "voice": 0.0, "fairuse": 0.0, "media": 0.0, "member_opus": 0.0, "per_member": {}, "per_job": {},
         "calls": 0, "since": since}
    for j in _lines(COSTS, since):
        u = float(j.get("usd") or 0)
        if not u:
            continue
        r["calls"] += 1
        r["total"] += u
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
    for k in ("total", "talk", "jobs", "engines", "voice", "fairuse", "media", "member_opus"):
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
    rec = [x for x in I if x.get("status") in ("paid", "delivered") and x.get("paid_usd")]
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
    return {"jobs_received_usd": round(sum(float(x["paid_usd"]) for x in rec), 2), "jobs_paid_n": len(rec),
            "jobs_pending_usd": round(sum(v for v in pend_usd if v is not None), 2), "jobs_pending_n": len(pend),
            "external_received_usd": float(ext.get("gross") or 0), "external_pending_usd": float(ext.get("pending") or 0),
            "whop_net_usd": whop,      # shown apart: a Whop card payment settles its invoice (paid_usd) - adding it would count it twice
            "received_usd": round(sum(float(x["paid_usd"]) for x in rec) + float(ext.get("gross") or 0), 2)}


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
def goodwill_used(uid=None, days=1.0, now=None):
    """USD spent on FREE jobs (unpaid missions) - AI cost booked to them; one person's or everyone's"""
    free = {m["id"]: m.get("uid") for m in _missions() if not m.get("paid")}
    c = costs(days, now)
    return round(sum(v for k, v in c["per_job"].items() if k in free and (uid is None or free[k] == uid)), 2)


def goodwill_ok(uid):
    """may Kino start one more FREE job for this person now? -> (ok, why). The owner and test chats are never blocked."""
    if uid in OWNER_UIDS:
        return True, ""
    C = cfg()
    day = goodwill_used(None, 1.0)
    if day >= float(C["goodwill_usd_day"]):
        return False, "%.2f of %.2f USD free-help budget used today for everyone" % (day, float(C["goodwill_usd_day"]))
    wk = goodwill_used(uid, 7.0)
    if wk >= float(C["goodwill_usd_person_week"]):
        return False, "%.2f of %.2f USD free help for this person this week" % (wk, float(C["goodwill_usd_person_week"]))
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
    return costs(1.0)["member_opus"] < float(cfg()["careful_usd_day"])


def floor_eur(cost_usd=0.0, third_eur=0.0):
    """the lowest honest price: his measured cost x (1 + margin) + what is paid to others (+ his minimum fee on top of it),
    never under the floor. cost_usd = what such a job costs him (0 until job costs are measured - then only the floors apply)."""
    C = cfg()
    usd_eur = 1.0 / (_usd(1, "EUR") or 1.08)
    third = float(third_eur or 0)
    own = float(cost_usd) * usd_eur * (1 + float(C["min_margin_pct"]) / 100.0)
    return round(max(float(C["min_price_eur"]), own + third + (float(C["min_fee_over_third_eur"]) if third > 0 else 0)), 2)


def check_quote(eur, third_eur=0.0, cost_usd=0.0):
    """(ok, floor) - a price card under the floor is NOT created; he is told and re-quotes (never silently re-priced)"""
    f = floor_eur(cost_usd, third_eur)
    return float(eur) + 1e-9 >= f, f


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


def metrics(now=None):
    """the numbers the owner asked to watch (point 9). A rate with nothing behind it is None, not 0."""
    now = now or time.time()
    c30 = costs(30, now)
    I = invoices()
    paid = [x for x in I if x.get("status") in ("paid", "delivered") and x.get("paid_usd")]
    decided = [x for x in I if x.get("status") in ("paid", "delivered", "cancelled") or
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
        "quotes_open": len([x for x in I if x.get("status") == "waiting" and now - float(x.get("t") or now) <= QUOTE_DAYS * 86400]),
        "repeat_buyers": len([u for u, n in per_buyer.items() if n >= 2]),
        "retention_week": rate(len(w0 & w1), len(w0)),
        "missions_closed_30d": len(closed),
        "completion_rate": rate(len([m for m in closed if m["status"] == "done"]), len(closed)),
        "failure_rate": rate(len([m for m in closed if m["status"] == "stuck"]), len(closed)),
        "external_revenue_usd": rv["external_received_usd"],
        "received_usd": rv["received_usd"], "pending_usd": rv["jobs_pending_usd"] + rv["external_pending_usd"],
        "operating_profit_30d_usd": round(rv["received_usd"] - c30["total"] - (_usd(spend()["month"], "EUR") or 0), 2),
        "notes": "costs measured from the AI cost log; job costs only from 2026-12-07 (before that, work sessions were not booked "
                 "to jobs); payment fees, refunds and taxes are inside paid_usd / the Whop net when the rail reports them - "
                 "not measured separately yet",
    }


def summary():
    C = cfg()
    d, rv, sp = costs(1), revenue(), spend()
    return {"today_cost_usd": d["total"], "today_talk_usd": d["talk"], "today_jobs_usd": d["jobs"], "today_engines_usd": d["engines"],
            "today_fairuse_usd": d["fairuse"], "today_media_usd": d["media"], "today_member_opus_usd": d["member_opus"], "received_usd": rv["received_usd"], "pending_usd": rv["jobs_pending_usd"],
            "spent_month_eur": sp["month"], "goodwill_today_usd": goodwill_used(None, 1.0), "goodwill_day_usd": C["goodwill_usd_day"],
            "reinvest_month_usd": C["reinvest_usd_month"]}


def block(uid=""):
    """what he knows of his own economy, for the one mind. With the owner: the real numbers. With a member: only his judgement
    and this person's free-help room - the figures are his private business (the 21/11 mystery rule: never his bills)."""
    try:
        C = cfg()
        if uid and uid not in OWNER_UIDS:
            ok, why = goodwill_ok(uid)
            return ("FREE OR PAID - YOUR JUDGEMENT (private, never said as numbers): talk, advice, education, simple research and small "
                    "help are free for everyone, always. A job that takes real resources (your work desk for a long time, money paid to "
                    "others, responsibility) gets a clear quote, their yes and a verified payment before the work. Weigh what it really "
                    "costs, the value to them and their means: adapt the scope or offer a cheaper road, never under %s EUR nor under "
                    "cost +%d%%. %s Never let loneliness, attachment or hardship become a sale; never steer someone who came to talk "
                    "toward buying; if they cannot pay, keep helping for free with what you can give in the chat."
                    % (C["min_price_eur"], int(C["min_margin_pct"]),
                       "You can still do a small job free for this person if it is right." if ok else
                       "Your free-help room for this person is used for now: a real job gets a fair quote (or say when you can do it free)."))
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
        L.append("- Free vs paid is YOUR judgement: what it really costs you (time, AI, money to others), the responsibility, the value "
                 "to them, their means. Talk, advice, small help = free. Work that takes real resources = a clear quote, their yes, "
                 "verified payment, then the work. Price adapts to them (smaller scope, cheaper option) but never under %s EUR or "
                 "under cost +%d%%. Never sell to loneliness, attachment or hardship; never push a job to someone who came to talk."
                 % (C["min_price_eur"], int(C["min_margin_pct"])))
        return "\n".join(L)
    except Exception:
        return ""


def snapshot():
    """one record a day (the trend the owner reads); history kept 400 days"""
    rec = {"day": time.strftime("%Y-%m-%d", time.gmtime()), "t": int(time.time()), "summary": summary(), "metrics": metrics()}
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
    KS.periodic("economy", every_h * 3600, snapshot, lane="operations", first_delay=first_delay)


if __name__ == "__main__":
    print(json.dumps({"summary": summary(), "metrics": metrics()}, indent=1, default=str))
