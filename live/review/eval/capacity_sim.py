"""capacity_sim.py (2026-12-10, owner: dynamic capacity) - discrete-event simulation: the fixed 30 % paid slice vs
capacity_policy "dynamic" (kino_spend_guard.dyn_protect, the REAL function), same seeded arrivals for both.
Offline: reads the history files read-only for calibration, writes only review/eval/results/capacity_sim_20261210/.
No model call, no live store touched.

What is modelled (mirrors kino_spend_guard.mission_reserve + kino_missions.fit/_order):
  - mission room = learned 24h x (1 - margin) x mission_share per day, x max(1, days to the deadline) - every hold counts
  - paid ask -> price-card pre-check (paid fit) -> hold for up to 48 h -> pays (prob) or walks away (hold released)
    refused -> a later time offered (12 h steps, up to 3 days); the payer takes it with a fixed probability
  - free ask -> fit with the free slice (fixed: 70 % of the room; dynamic: room - dyn_protect cut, + one person's cap)
    refused -> later time offered, the person takes it with a fixed probability, else lost
  - max 8 active jobs per person (MAX_OPEN_PER_PERSON) in both policies
  - execution: the mission share of the plan rate per hour, at most 1.2 USD/h per job, order = due within 24 h first
    (soonest), then paid, then oldest; a job's real cost = its estimate x a measured ratio; a hold grows when passed
  - outage: throughput down to 10 %, the provider limit refuses deadlines before it ends, 30 % of the work is retries
  - 2026-12-10 (coordinator review) goodwill, as kino_economy.goodwill_ok: a free job starts only while the REAL cost booked
    to free jobs in the last 24 h (everyone) is under goodwill_usd_day and this person's last 7 days under
    goodwill_usd_person_week (checked before the room; a job may overshoot - as live). Refused -> told when it comes back
    (the rolling window, as goodwill_back_at); the person asks again then with the free-later probability, else lost.
    Policies: fixed (30 % slice, owner's goodwill numbers), dynamic (dynamic room, owner's goodwill numbers),
    dyn_gw (dynamic room + kino_spend_guard.goodwill_caps - the live "dynamic" value runs THIS one)
Run: python -X utf8 review/eval/capacity_sim.py [--seeds 40] [--days 14]"""
import argparse, json, math, os, random, statistics as ST, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROBOTS = os.path.join(HERE, "..", "..", "robots")
sys.path.insert(0, ROBOTS)
import kino_spend_guard as G                 # only the PURE dyn_protect / capcfg defaults are used (no file of the guard written)

OUT = os.path.join(HERE, "results", "capacity_sim_20261210")
H = 3600.0
DAY = 86400.0
STEP = 0.25 * H
STEP_USD = G.STEP_USD


# ------------------------------------------------------------------ calibration (read only)
def calibrate():
    """job sizes, real/estimate ratio, quick share, arrival hours, learned room - from the history files"""
    cal = {"src": {}}
    try:
        M = json.load(open(os.path.join(ROBOTS, "kino_missions.json"), encoding="utf-8"))["missions"]
    except Exception:
        M = []
    caps = [m["cap"] for m in M if m.get("cap") and m["cap"].get("steps")]
    cal["sizes"] = [(int(c["steps"]), int(c.get("verify_steps") or 0)) for c in caps] or [(60, 4)]
    cal["src"]["sizes"] = "%d sized jobs in kino_missions.json (steps %s)" % (len(caps), sorted(s for s, _ in cal["sizes"]))
    hrs = [time.gmtime(float(m["t"])).tm_hour for m in M if m.get("t")]
    prof = [1.0] * 24
    for h in hrs:
        prof[h] += 1
    cal["hours"] = [p / sum(prof) for p in prof]
    cal["src"]["hours"] = "hour-of-day of %d job creations (UTC), +1 smoothing" % len(hrs)
    # real cost of jobs vs their estimate (brain_costs.jsonl rows carrying the job id)
    ids = {m["id"]: m for m in M if m.get("cap")}
    per = {}
    try:
        for line in open(os.path.join(ROBOTS, "brain_costs.jsonl"), encoding="utf-8", errors="replace"):
            if '"job"' not in line:
                continue
            try:
                j = json.loads(line)
            except Exception:
                continue
            for k in str(j.get("job") or "").split(","):
                if k in ids:
                    per[k] = per.get(k, 0.0) + float(j.get("usd") or 0)
    except Exception:
        pass
    ratios = []
    for k, u in per.items():
        c = ids[k]["cap"]
        est = (c["steps"] + (c.get("verify_steps") or 0)) * STEP_USD
        if est > 0 and u > 0.2:
            ratios.append(u / est)
    if len(ratios) >= 4:
        lr = [math.log(r) for r in ratios]
        cal["ratio_mu"], cal["ratio_sd"] = ST.median(lr), max(0.5, ST.pstdev(lr))
    else:
        cal["ratio_mu"], cal["ratio_sd"] = math.log(0.8), 0.7
    cal["src"]["ratio"] = "real/estimate on %d jobs with booked costs: %s -> lognormal median %.2f, sd(log) %.2f" % (
        len(ratios), [round(r, 2) for r in sorted(ratios)], math.exp(cal["ratio_mu"]), cal["ratio_sd"])
    # quick share from the reservations (open + closed)
    try:
        R = json.load(open(os.path.join(ROBOTS, "kino_reservations.json"), encoding="utf-8"))
        notes = [str(r.get("note") or "") for r in list(R.get("m", {}).values()) + list(R.get("closed") or [])]
        q = sum(1 for n in notes if n.startswith("quick"))
        cal["quick"] = q / len(notes) if notes else 0.3
        cal["src"]["quick"] = "%d of %d holds in kino_reservations.json were quick jobs (7-8 + 1 steps)" % (q, len(notes))
    except Exception:
        cal["quick"] = 0.3
    try:
        L = json.load(open(os.path.join(ROBOTS, "kino_capacity.json"), encoding="utf-8"))
        cal["L24"] = float(L["24h"])
        cal["src"]["room"] = "learned 24h = %.1f USD (kino_capacity.json)" % cal["L24"]
    except Exception:
        cal["L24"] = 160.0
    C = G.CAP_DEFAULTS
    cal["daycap"] = cal["L24"] * (1 - C["margin"]) * C["mission_share"]
    cal["src"]["room"] = cal["src"].get("room", "") + " -> mission room %.1f USD/day (x0.8 margin x0.7 mission share)" % cal["daycap"]
    paid = [m for m in M if m.get("paid") or m.get("ref")]
    cal["src"]["demand"] = ("real paid demand so far: %d paid jobs in %d days (%s EUR) - too few to fit a rate; the scenarios "
                            "below set rates by hand, the 'now' scenario uses the measured one") % (
        len(paid), int((max([m["t"] for m in M] or [0]) - min([m["t"] for m in M] or [0])) / DAY), [m.get("eur") for m in paid])
    cal["src"]["price"] = "price = 3 x the held estimate, 5-60 EUR (history: 5, 9, 15 EUR for 3-4 USD jobs)"
    return cal


# ------------------------------------------------------------------ scenarios (asks per day)
SCEN = {
    "now":        dict(paid=0.06, free=3.0, desc="measured today: ~0.06 paid/day, ~3 free/day"),
    "low":        dict(paid=0.2, free=14.0, desc="low paid demand, plenty of free asks"),
    "normal":     dict(paid=2.0, free=10.0, desc="2 paid + 10 free asks a day"),
    "surge":      dict(paid=1.0, free=10.0, surge=(5, 8, 10.0), desc="1 paid/day, then 10 paid/day on days 5-8"),
    "heavy_free": dict(paid=1.5, free=30.0, desc="30 free asks a day"),
    "crunch":     dict(paid=4.0, free=12.0, paid_dl=(6, 18), desc="4 paid/day due in 6-18 h + 12 free"),
    "outage":     dict(paid=2.0, free=10.0, outages=((3.0, 12), (9.0, 10)), desc="normal + 2 provider outages (12 h, 10 h)"),
    "abuse":      dict(paid=2.0, free=10.0, spam=40.0, desc="normal + one person sending 40 free asks a day"),
    "tight_room": dict(paid=2.0, free=14.0, room_x=0.5, desc="normal demand, provider room halved (e.g. a weekly limit near)"),
    "surge_cold": dict(paid=0.1, free=14.0, surge=(5, 8, 10.0), desc="almost no paid history, then 10 paid/day on days 5-8"),
}
P_CONV = 0.6            # a price card is paid
P_LATER_PAID = 0.3      # a payer takes a later time
P_LATER_FREE = 0.6      # a free asker takes a later time
MAX_OPEN = 8
JOB_RATE = 1.2          # USD/h one job can use (one work session at a time)
N_FREE_PEOPLE = 30
EDF = "--no-edf" not in sys.argv     # 2026-12-10 v1 of the policy had no deadline check (kept for the record: --no-edf)
POLICIES = ("fixed", "dynamic", "dyn_gw")
GW = "--no-goodwill" not in sys.argv  # v1/v2 ran without goodwill (kept for the record)


def _gw_numbers():
    """the owner's goodwill numbers (read only)"""
    d, w = 6.0, 3.0
    try:
        j = json.load(open(os.path.join(ROBOTS, "kino_economy_config.json"), encoding="utf-8"))
        d, w = float(j.get("goodwill_usd_day", d)), float(j.get("goodwill_usd_person_week", w))
    except Exception:
        pass
    return d, w


GW_DAY, GW_WEEK = _gw_numbers()
FREE_W = [1.0 / (i + 1) ** 0.8 for i in range(N_FREE_PEOPLE)]     # a few people ask more often (the first ~12 % of asks)


def arrivals(sc, cal, seed, days):
    """the SAME asks for both policies: (t, kind, uid, steps, verify, dl_h, ratio, u_conv, conv_delay, u_later)"""
    r = random.Random(seed)
    out = []

    def rate(kind, t):
        if kind == "paid" and sc.get("surge") and sc["surge"][0] * DAY <= t < sc["surge"][1] * DAY:
            return sc["surge"][2]
        return sc[kind]

    def job(kind, uid, t):
        quick = r.random() < cal["quick"]
        if quick:
            s, v, dl = r.randint(7, 8), 1, 4.0
        else:
            s, v = r.choice(cal["sizes"])
            s, v = max(5, int(s * r.uniform(0.7, 1.3))), v
            dl = r.choice((24.0, 48.0, 72.0))
        if kind == "paid" and sc.get("paid_dl"):
            dl = r.uniform(*sc["paid_dl"])
        ratio = min(3.0, math.exp(r.gauss(cal["ratio_mu"], cal["ratio_sd"])))
        return (t, kind, uid, s, v, dl, ratio, r.random(), r.expovariate(1 / 3.0) * H, r.random(), r.uniform(2, 48) * H)

    t = 0.0
    while t < days * DAY:
        hp = cal["hours"][int(t // H) % 24] * 24
        for kind in ("paid", "free"):
            lam = rate(kind, t) * hp * STEP / DAY
            for _ in range(_pois(r, lam)):
                uid = ("payer%d" % r.randint(0, 10 ** 6)) if kind == "paid" else ("f%d" % r.choices(range(N_FREE_PEOPLE), FREE_W)[0])
                out.append(job(kind, uid, t + r.uniform(0, STEP)))
        if sc.get("spam"):
            for _ in range(_pois(r, sc["spam"] * STEP / DAY)):
                out.append(job("free", "spammer", t + r.uniform(0, STEP)))
        t += STEP
    out.sort(key=lambda a: a[0])
    # paid history before the run (what the dynamic policy would have seen): the scenario's base paid rate, 14 days
    hist = [-r.uniform(0, 14 * DAY) for _ in range(_pois(r, sc["paid"] * 14))]          # paid ASKS (as the guard keeps them)
    hsz = []
    for _ in range(int(len(hist) * P_CONV)):
        s, v = r.choice(cal["sizes"])
        hsz.append((s + v) * STEP_USD * 1.3)
    return out, hist, hsz


def _pois(r, lam):
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= r.random()
        if p < L:
            return k
        k += 1


# ------------------------------------------------------------------ one run
def run(policy, sc, cal, seed, days, drain_days=5):
    asks, hist, hsz = arrivals(sc, cal, seed, days)
    C = dict(G.CAP_DEFAULTS)
    DC = cal["daycap"] * sc.get("room_x", 1.0)
    thr_h = DC / 24.0
    holds = {}            # mid -> {"payer","paid","total","consumed","deadline","who","t","expires"}
    jobs = {}             # mid -> job state
    pending_conv = []     # (t_pay_or_walk, mid, pays)
    paid_times, paid_sizes = list(hist), list(hsz)
    prev = None
    outs = [(a * DAY, a * DAY + h * H) for a, h in sc.get("outages", ())]
    m = dict(paid_asks=0, paid_accepted=0, revenue_eur=0.0, paid_refused=0, paid_lost=0, paid_later=0, quotes_walked=0,
             free_asks=0, free_admitted=0, free_refused=0, free_later=0, free_lost=0, spam_admitted=0,
             paid_done=0, paid_late=0, paid_undone=0, free_done=0, free_late=0, free_undone=0, free_usd=0.0, paid_usd=0.0,
             spam_done=0, spam_late=0, spam_undone=0, spam_usd=0.0,
             cost_usd=0.0, waste_usd=0.0, breaches=0, used_win=0.0, thr_win=0.0, shares=[], person_blocks=0,
             gw_refused=0, gw_retry=0, retry_broken=0, gw_day_stop=0, gw_week_stop=0, gw_caps=[])
    nid = [0]

    def lim_until(t):
        for a, b in outs:
            if a <= t < b:
                return b
        return None

    def others(ex=None):
        return sum(max(0.0, h["total"] - h["consumed"]) for k, h in holds.items() if k != ex)

    gwlog = []            # (t, uid, usd) real cost booked to free jobs
    retries = []          # (t, ask) free asks coming back when the goodwill room is back

    def trouble(now):
        return any(a <= now and now - b < C["dyn_recent_limit_s"] for a, b in outs)

    def gw_caps(now):
        if policy != "dyn_gw":
            return GW_DAY, GW_WEEK
        d, w, _, _ = G.goodwill_caps(GW_DAY, GW_WEEK, DC, holds, now, paid_times, paid_sizes, C, trouble=trouble(now), prev=prev)
        return d, w

    def gw_block(uid, now):
        """None = may start; else the time the room is back (rolling windows, as goodwill_back_at)"""
        cd, cw = gw_caps(now)
        back = None
        rows = [(t0, u) for t0, w0, u in gwlog if now - t0 < DAY]
        if sum(u for _, u in rows) >= cd:
            left = sum(u for _, u in rows)
            for t0, u in rows:
                left -= u
                if left < cd:
                    back = t0 + DAY
                    break
            m["gw_day_stop"] += 1
        mine = [(t0, u) for t0, w0, u in gwlog if w0 == uid and now - t0 < 7 * DAY]
        if sum(u for _, u in mine) >= cw:
            left = sum(u for _, u in mine)
            for t0, u in mine:
                left -= u
                if left < cw:
                    back = max(back or 0, t0 + 7 * DAY)
                    break
            m["gw_week_stop"] += 1
        return back

    def free_slice(cap, dl, now, who):
        nonlocal prev
        if policy == "fixed":
            return cap * (1 - C["paid_share"]), None, None
        tr = trouble(now)
        P = G.dyn_protect(cap, (dl - now) / DAY, holds, now, paid_times, paid_sizes, C, trouble=tr, prev=prev)
        mine = sum(max(0.0, h["total"] - h["consumed"]) for h in holds.values() if h.get("who") == who and not h["paid"])
        pr = (C["dyn_person_frac"] * P["free_cap"] - mine) if mine > 0 else 1e9
        if EDF:
            pr = min(pr, G.edf_room(holds, dl, now, DC, P["cut"]))
        return P["free_cap"], pr, P

    def fits(need, dl, now, paid, who):
        lu = lim_until(now)
        if lu and dl <= lu:
            return False, None
        cap = DC * max(1.0, (dl - now) / DAY)
        pr = None
        P = None
        if not paid:
            cap, pr, P = free_slice(cap, dl, now, who)
        ok = others() + need <= cap + 1e-9 and (pr is None or need <= pr + 1e-9)
        if not ok and pr is not None and others() + need <= cap + 1e-9:
            m["person_blocks"] += 1
        return ok, P

    def hold(mid, a, paid, dl, now, expires=None):
        t, kind, uid, s, v = a[:5]
        total = (s + v) * STEP_USD * 1.3
        holds[mid] = {"payer": "plan", "paid": paid, "total": total, "consumed": 0.0, "deadline": dl, "who": uid, "t": now}
        if expires:
            holds[mid]["expires"] = expires
        if others() > DC * max(1.0, (dl - now) / DAY) + 1e-6:
            m["breaches"] += 1
        return total

    def open_job(mid, a, paid, dl, now, eur=0.0):
        t, kind, uid, s, v, dlh, ratio = a[:7]
        real = (s + v) * STEP_USD * ratio
        jobs[mid] = {"uid": uid, "paid": paid, "dl": dl, "real": real, "done": 0.0, "t": now, "eur": eur, "end": None}

    def active_n(uid):
        return sum(1 for j in jobs.values() if j["uid"] == uid and j["end"] is None)

    def try_later(a, paid, now):
        t, kind, uid, s, v, dlh = a[:6]
        need = (s + v) * STEP_USD * 1.3
        for i in range(1, 7):
            dl = now + dlh * H + i * 12 * H
            ok, _ = fits(need, dl, now, paid, uid)
            if ok:
                return dl
        return None

    ai = 0
    t = 0.0
    end = (days + drain_days) * DAY
    while t < end:
        # asks in this step
        batch = []
        while ai < len(asks) and asks[ai][0] < t + STEP:
            batch.append((asks[ai], False))
            ai += 1
        batch += [(r_, True) for r_ in retries if r_[0] < t + STEP]
        retries[:] = [r_ for r_ in retries if r_[0] >= t + STEP]
        batch.sort(key=lambda x: x[0][0])
        for a, again in batch:
            now = a[0]
            _, kind, uid, s, v, dlh, ratio, u_conv, conv_delay, u_later, walk = a
            need = (s + v) * STEP_USD * 1.3
            dl = now + dlh * H
            nid[0] += 1
            mid = "m%d" % nid[0]
            if kind == "paid":
                m["paid_asks"] += 1
                paid_times.append(now)                         # mission_reserve remembers every new paid ask
                ok, _ = fits(need, dl, now, True, uid)
                if not ok:
                    m["paid_refused"] += 1
                    later = try_later(a, True, now)
                    if later and u_later < P_LATER_PAID:
                        dl, ok = later, True
                        m["paid_later"] += 1
                    else:
                        m["paid_lost"] += 1
                if ok:
                    hold("pre_" + mid, a, True, dl, now, expires=now + 48 * H)
                    pays = u_conv < P_CONV
                    pending_conv.append((now + (min(conv_delay, 47 * H) if pays else min(walk, 47 * H)), mid, pays, a, dl))
            else:
                if not again:
                    m["free_asks"] += 1
                if active_n(uid) >= MAX_OPEN:
                    m["free_refused"] += 1
                    m["free_lost"] += 1
                    continue
                back = gw_block(uid, now) if GW else None
                if back is not None:
                    m["gw_refused"] += 1
                    if again:
                        m["retry_broken"] += 1             # told "free again at T", came back at T, refused again
                    if not again and u_later < P_LATER_FREE and back - now <= 3 * DAY:
                        retries.append((back + 60.0,) + tuple(a[1:]))
                        m["gw_retry"] += 1
                    else:
                        m["free_lost"] += 1
                    continue
                ok, P = fits(need, dl, now, False, uid)
                if not ok:
                    m["free_refused"] += 1
                    later = try_later(a, False, now)
                    if later and u_later < P_LATER_FREE:
                        dl, ok = later, True
                        m["free_later"] += 1
                    else:
                        m["free_lost"] += 1
                if ok:
                    if P:
                        prev = {"t": now, "rate": P["rate"]}
                    hold(mid, a, False, dl, now)
                    open_job(mid, a, False, dl, now)
                    m["free_admitted"] += 1
                    if uid == "spammer":
                        m["spam_admitted"] += 1
        # quotes: paid or walked
        keep = []
        for pc in pending_conv:
            tp, mid, pays, a, dl = pc
            if tp >= t + STEP:
                keep.append(pc)
                continue
            h = holds.pop("pre_" + mid, None)
            if pays and h is not None:
                h.pop("expires", None)
                holds[mid] = h
                eur = min(60.0, max(5.0, 3.0 * h["total"]))
                dl = dl + (tp - a[0])                          # the agreed time runs from the payment
                h["deadline"] = dl
                open_job(mid, a, True, dl, tp, eur)
                m["paid_accepted"] += 1
                m["revenue_eur"] += eur
                paid_sizes.append(h["total"])
            else:
                m["quotes_walked"] += 1
        pending_conv = keep
        # execution
        lu = lim_until(t)
        cap_step = thr_h * STEP / H * (0.1 if lu else 1.0)
        waste = 0.3 if lu else 0.0
        if t < days * DAY:
            m["thr_win"] += thr_h * STEP / H
        act = [(k, j) for k, j in jobs.items() if j["end"] is None]
        soon = lambda j: j["dl"] - t < DAY
        act.sort(key=lambda kj: (not soon(kj[1]), kj[1]["dl"] if soon(kj[1]) else 0, not kj[1]["paid"], kj[1]["t"]))
        left = cap_step
        for k, j in act:
            if left <= 1e-9:
                break
            use = min(left, JOB_RATE * STEP / H, (j["real"] - j["done"]) / (1 - waste))
            left -= use
            j["done"] += use * (1 - waste)
            m["cost_usd"] += use
            m["waste_usd"] += use * waste
            if t < days * DAY:
                m["used_win"] += use
            if not j["paid"]:
                gwlog.append((t, j["uid"], use))
            h = holds.get(k)
            if h:
                h["consumed"] += use
                if h["consumed"] >= h["total"]:
                    h["total"] = h["consumed"] * 1.3          # re-estimated upward (progress), the job continues
            if j["done"] >= j["real"] - 1e-9:
                j["end"] = t + STEP
                holds.pop(k, None)
        # share log (what is protected right now for a 1-day free job)
        if int(t / STEP) % 16 == 0 and t < days * DAY:
            m["gw_caps"].append(gw_caps(t)[0])
            if policy == "fixed":
                m["shares"].append(C["paid_share"])
            else:
                P = G.dyn_protect(DC, 1.0, holds, t, paid_times, paid_sizes, C, prev=prev)
                m["shares"].append(P["cut"] / DC)
        t += STEP
    for k, j in jobs.items():
        pre = "paid" if j["paid"] else "spam" if j["uid"] == "spammer" else "free"
        if j["end"] is None:
            m[pre + "_undone"] += 1
        else:
            m[pre + "_done"] += 1
            m[pre + "_usd"] += j["real"]
            if j["end"] > j["dl"]:
                m[pre + "_late"] += 1
    m["util"] = m["used_win"] / m["thr_win"] if m["thr_win"] else 0
    m["share_mean"] = ST.mean(m["shares"]) if m["shares"] else 0
    m["paid_missed"] = m["paid_late"] + m["paid_undone"]
    m["free_missed"] = m["free_late"] + m["free_undone"]
    m["gw_cap_mean"] = ST.mean(m["gw_caps"]) if m["gw_caps"] else 0
    m["free_usd_day"] = m["free_usd"] / days
    del m["shares"], m["used_win"], m["thr_win"], m["gw_caps"]
    return m


KEYS = [("paid_asks", "paid asks"), ("paid_accepted", "paid jobs won"), ("revenue_eur", "revenue EUR"),
        ("paid_lost", "paid asks lost (no room)"), ("paid_missed", "paid deadlines missed"), ("paid_undone", "paid never delivered"),
        ("free_asks", "free asks (incl. spammer)"), ("free_done", "free jobs delivered (not spammer)"), ("free_usd", "free help USD (not spammer)"),
        ("free_lost", "free asks lost"), ("free_missed", "free deadlines missed"), ("spam_admitted", "spammer jobs admitted"), ("spam_usd", "spammer work USD"),
        ("person_blocks", "free asks stopped by person cap or deadline check"),
        ("gw_refused", "free asks stopped by the goodwill budget"), ("free_usd_day", "free help USD per day (not spammer)"),
        ("gw_cap_mean", "mean daily goodwill budget USD"),
        ("gw_retry", "told a goodwill time and came back then"), ("retry_broken", "...and refused again at that time (broken promise)"),
        ("gw_day_stop", "goodwill checks over the daily budget"), ("gw_week_stop", "goodwill checks over the person-week budget"),
        ("util", "room used (14 d)"), ("cost_usd", "operating cost USD"), ("share_mean", "mean share kept for paid"),
        ("breaches", "ceiling breaches")]


def summarize(R):
    """per metric: mean/sd of each policy; paired diff vs fixed (95 % CI) and seeds higher/lower, for each other policy"""
    out = {}
    for k, _ in KEYS:
        f = [x[k] for x in R["fixed"]]
        row = {"fixed": ST.mean(f), "fixed_sd": ST.pstdev(f)}
        for pol in POLICIES[1:]:
            d = [x[k] for x in R[pol]]
            diff = [b - a for a, b in zip(f, d)]
            sd = ST.pstdev(diff) if len(diff) > 1 else 0
            row.update({pol: ST.mean(d), pol + "_sd": ST.pstdev(d), pol + "_diff": ST.mean(diff),
                        pol + "_ci95": 1.96 * sd / math.sqrt(len(diff)), pol + "_hi": sum(1 for x in diff if x > 1e-9),
                        pol + "_lo": sum(1 for x in diff if x < -1e-9)})
        out[k] = row
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=40)
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--only", default="")
    ap.add_argument("--no-edf", action="store_true")
    ap.add_argument("--no-goodwill", action="store_true")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    cal = calibrate()
    os.makedirs(OUT, exist_ok=True)
    raw, summ = {"calibration": {k: v for k, v in cal.items() if k != "hours"}, "goodwill": [GW, GW_DAY, GW_WEEK], "runs": {}}, {}
    for name, sc in SCEN.items():
        if a.only and name not in a.only.split(","):
            continue
        R = {p: [] for p in POLICIES}
        for s in range(a.seeds):
            for pol in POLICIES:
                R[pol].append(run(pol, sc, cal, 1000 + s, a.days))
        raw["runs"][name] = R
        summ[name] = summarize(R)
        S = summ[name]
        g = lambda k: "/".join(("%.2f" if k in ("util", "share_mean", "paid_missed") else "%.1f") % S[k][p] for p in POLICIES)
        print("%-11s won %s  rev %s  paidmiss %s  free %s  free$/d %s  freemiss %s  gwstop %s  gwcap %s" % (
            name, g("paid_accepted"), g("revenue_eur"), g("paid_missed"), g("free_done"), g("free_usd_day"), g("free_missed"),
            g("gw_refused"), g("gw_cap_mean")), flush=True)
    raw["summary"] = summ
    json.dump(raw, open(os.path.join(OUT, "raw%s.json" % a.tag), "w"), indent=1)
    write_md(summ, cal, a)


def write_md(summ, cal, a):
    L = ["# Capacity simulation 2026-12-10 (v3, with goodwill): fixed vs dynamic vs dynamic+goodwill", "",
         "Generated by `review/eval/capacity_sim.py --seeds %d --days %d%s` (+5 drain days). Same seeded asks for all policies."
         " fixed = 30 %% paid slice + the owner's goodwill (%.1f USD/day, %.1f USD/person/week); dynamic = the real"
         " `dyn_protect` + deadline check, same goodwill; dyn_gw = dynamic + the real `goodwill_caps` (what the live value"
         " \"dynamic\" now runs). Mean (sd) over seeds; diff vs fixed, paired, with 95 %% CI; hi/lo = seeds where the policy"
         " is higher/lower than fixed (for misses, losses and breaches lower is better)." % (
             a.seeds, a.days, "" if GW else " --no-goodwill", GW_DAY, GW_WEEK), "",
         "## Calibration (read-only from the history files)", ""]
    L += ["- " + v for v in cal["src"].values()]
    L += ["- assumptions (same for all): card paid %d %%; payer takes a later time %d %%; free asker %d %% (also comes back"
          " when told the goodwill time, if within 3 days); %d jobs max per person; one job uses at most %.1f USD/h; outage = 10 %%"
          " throughput + 30 %% retries + provider limit; guests (all_free_for) are not modelled - every free asker counts" % (
              P_CONV * 100, P_LATER_PAID * 100, P_LATER_FREE * 100, MAX_OPEN, JOB_RATE), ""]
    for name, S in summ.items():
        L += ["## %s - %s" % (name, SCEN[name]["desc"]), "",
              "| metric | fixed | dynamic | dyn_gw | dynamic - fixed | dyn_gw - fixed |", "|---|---|---|---|---|---|"]
        for k, lab in KEYS:
            x = S[k]
            fmt = "%.3f" if k in ("util", "share_mean") else "%.1f"
            dfm = "%+.3f" if k in ("util", "share_mean") else "%+.2f"
            cells = [lab, "%s (%s)" % (fmt % x["fixed"], fmt % x["fixed_sd"])]
            cells += ["%s (%s)" % (fmt % x[p], fmt % x[p + "_sd"]) for p in POLICIES[1:]]
            cells += ["%s +/- %s [%d/%d]" % (dfm % x[p + "_diff"], fmt % x[p + "_ci95"], x[p + "_hi"], x[p + "_lo"]) for p in POLICIES[1:]]
            L.append("| " + " | ".join(cells) + " |")
        L.append("")
    open(os.path.join(OUT, "RESULTS%s.md" % a.tag), "w", encoding="utf-8").write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
