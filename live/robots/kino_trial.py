"""kino_trial.py (2026-12-09) - the 7-day trial's daily evidence report, for the owner (private Bridge repo, never committed here).

    python kino_trial.py report [YYYY-MM-DD]      write C:/Projects/KinoLab-Bridge/trial/<day>.md (default: today UTC)
    python kino_trial.py intervene --who claude|owner --what "..." --why "..." --could_equip "yes: <capability>|no: <reason>"
    python kino_trial.py readme                    (re)write the trial README with the 9 acceptance criteria

    python kino_trial.py deploy --commit <sha> --capability ".." --reason ".." --expected ".." [--epoch] [--human ".."]
    python kino_trial.py measured --commit <sha> --result ".."
    python kino_trial.py publish [YYYY-MM-DD]     commit + push that day's report in the Bridge repo (the loop does it daily)

Read-only on Kino's live stores: it opens files and reads them, it never writes a robots/*.json. It appends only to its own
git-ignored files: kino_interventions.jsonl (the logged human interventions), kino_deploys.jsonl (the deployment ledger),
kino_trial_watch.jsonl (process starts, config / flag changes seen), kino_trial.log; kino_fixed_costs.json is the owner's.
Every line of the report carries ONE honesty tag, so nothing reads as more than it is:
    [mechanism]  implemented mechanism - the code exists and can do it, nothing more is claimed
    [test]       offline test - shown on synthetic data in a test, not in the real world
    [live]       live demo - really happened on live data, but no money / no paying customer is involved
    [commercial] genuine commercial outcome - real customer, real agreement or real money, with its evidence
Daily: loop() (KS.periodic, operations lane) calls maybe_daily(): yesterday's report is finished once, today's is refreshed."""
import io, json, os, sys, time
from collections import Counter

HERE = os.environ.get("KINO_TRIAL_HOME") or os.path.dirname(os.path.abspath(__file__))   # (an offline test's temp folder)
LIVE = os.path.dirname(HERE)
OUT = os.environ.get("KINO_TRIAL_DIR") or r"C:\Projects\KinoLab-Bridge\trial"
INTERVENTIONS = os.path.join(HERE, "kino_interventions.jsonl")
START = "2026-12-09"
DAYS = 7
MECH, TEST, LIVE_T, REAL = "[mechanism]", "[test]", "[live]", "[commercial]"
CRITERIA = (
    ("Identify a viable paid assignment", "Opportunities + Customer conversations sections; kino_income.json opps, kino_prospects.json"),
    ("Agree scope, price and delivery", "Assignments secured; kino_deals.json offers (versioned) + acceptance quote"),
    ("Execute autonomously", "Active / completed work; kino_missions.json logs, kino_work.json sessions, Human interventions"),
    ("Verify against the requirements", "Active / completed work: verification ladder (produced > ... > accepted) per deal"),
    ("Deliver", "Ladder stage 'delivered' with handover evidence (kino_register.ladder)"),
    ("Receive and reconcile genuine payment", "Verified payments; deal payment lines with message id / txn (kino_paynotice, kino_register)"),
    ("Actual net profit", "Cash expenses and net profit; kino_register.deal_net (real cash only, plan estimate apart)"),
    ("Learn", "Lessons; kino_calib.json outcomes, kino_episodes.json, kino_strategy.json"),
    ("A second assignment", "Assignments secured + Verified payments for a second, different customer"),
)


# ------------------------------------------------------------------------------------------------ safe readers (read-only)
def _j(name, default=None):
    try:
        with io.open(os.path.join(HERE, name), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default if default is not None else {}


def _vals(x):
    return list(x.values()) if isinstance(x, dict) else list(x or [])


def _day_of(t):
    try:
        return time.strftime("%Y-%m-%d", time.gmtime(float(t)))
    except Exception:
        return ""


def _hm(t):
    try:
        return time.strftime("%H:%M", time.gmtime(float(t)))
    except Exception:
        return "?"


def _lines(path, starts=None, contains=None, limit=200000):
    """lines of a log that start with `starts` (and hold `contains`); a big log is read from its end (last ~6 MB)"""
    out = []
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            if size > 6000000:
                f.seek(size - 6000000)
                f.readline()
            for raw in f:
                s = raw.decode("utf-8", "replace").rstrip("\r\n")
                if starts and not s.startswith(starts):
                    continue
                if contains and contains not in s:
                    continue
                out.append(s)
                if len(out) >= limit:
                    break
    except Exception:
        pass
    return out


def _jsonl(path, day):
    out = []
    try:
        with open(path, "rb") as f:
            for raw in f:
                try:
                    j = json.loads(raw.decode("utf-8", "replace"))
                except Exception:
                    continue
                if _day_of(j.get("t")) == day:
                    out.append(j)
    except Exception:
        pass
    return out


def _cut(s, n=110):
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[:n - 3] + "..."


# ------------------------------------------------------------------------------------------------ interventions ledger
def intervene(who, what, why, could_equip, t=None):
    """one human step into Kino's work. could_equip = 'yes: <the capability that would have avoided it>' or 'no: <why not>'"""
    who = str(who or "").strip().lower()
    if who not in ("claude", "owner"):
        return {"ok": False, "why": "who must be claude or owner"}
    ce = str(could_equip or "").strip()
    if not (ce.lower().startswith("yes:") or ce.lower().startswith("no:")):
        return {"ok": False, "why": "could_equip must start with 'yes: <capability>' or 'no: <reason>'"}
    if not str(what or "").strip() or not str(why or "").strip():
        return {"ok": False, "why": "what and why are both needed"}
    rec = {"t": round(t or time.time(), 1), "day": _day_of(t or time.time()), "who": who, "what": str(what).strip()[:600],
           "why": str(why).strip()[:600], "could_equip": ce[:400]}
    import kino_state as KS
    with KS.xlock("kino_interventions"):
        with io.open(INTERVENTIONS, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return {"ok": True, "rec": rec}


def interventions(day=None):
    out = []
    try:
        with io.open(INTERVENTIONS, encoding="utf-8") as f:
            for s in f:
                try:
                    j = json.loads(s)
                except Exception:
                    continue
                if day is None or j.get("day") == day:
                    out.append(j)
    except Exception:
        pass
    return out


# ------------------------------------------------------------------------------------------------ sections
# 2026-12-09 (owner point 7): commercial effectiveness, not discovery volume. One funnel over every source, each opportunity
# counted once per stage it REACHED (so Discovered >= Evaluated >= Qualified >= Contacted ...), Rejected apart. "Actively
# pursued" = Kino took a genuine action toward securing it (contacted or further) - an unread lead or a judged-and-skipped
# hiring post is NOT pursued.
FUNNEL = ("discovered", "evaluated", "qualified", "contacted", "negotiating", "secured", "in_execution", "submitted",
          "completed", "paid")
_OPP_REACH = {          # kino_income opps: status -> the furthest funnel stage that status proves
    "new": "discovered", "lead": "discovered", "": "discovered", None: "discovered",
    "rejected": "evaluated", "declined": "evaluated", "lead_skip": "evaluated", "lead_stale": "evaluated",
    "needs_rules": "evaluated", "gone": "discovered",
    "eligible": "qualified", "parked": "qualified", "blocked_account": "qualified", "lead_act": "qualified",
    "applied": "contacted", "answered": "negotiating", "claimed": "secured", "working": "in_execution",
    "submitted": "submitted", "done": "completed", "completed": "completed", "paid": "paid"}
_OPP_REJECT = ("rejected", "declined", "lead_skip", "lead_stale")
_SALES_REACH = {"found": "discovered", "checked": "evaluated", "preview": "qualified", "contacted": "contacted",
                "opened": "contacted", "followed_up": "contacted", "replied": "negotiating", "quoted": "negotiating",
                "won": "secured", "delivered": "completed", "lost": "evaluated"}
_DEAL_REACH = {"proposed": "negotiating", "accepted": "secured", "active": "in_execution", "delivered": "submitted",
               "verified": "submitted", "invoiced": "completed", "completed": "completed", "paid": "paid",
               "refunded": "paid", "cancelled": "negotiating"}


def funnel(day=None):
    """-> {"total": {stage: n}, "today": {stage: n}, "rejected": n, "rejected_today": n, "other": {...}, "pursued": n,
    "by_source": {src: {stage: n}}}. today = reached that stage on this UTC day (when the store records the time)."""
    tot, tod, by = {k: 0 for k in FUNNEL}, {k: 0 for k in FUNNEL}, {}
    rej = rej_d = 0
    other = {"parked (could do, held)": 0, "blocked (needs an owner account)": 0, "closed before any action": 0}

    def reach(src, stage, t=None):
        i = FUNNEL.index(stage)
        b = by.setdefault(src, {k: 0 for k in FUNNEL})
        for k in FUNNEL[:i + 1]:
            tot[k] += 1
            b[k] += 1
        return i
    inc = _j("kino_income.json") or {}
    for o in _vals(inc.get("opps")):
        st = o.get("status")
        stage = _OPP_REACH.get(st, "evaluated")
        if st == "lead" and o.get("lj"):
            stage = "evaluated"
        reach("platforms + leads", stage)
        if day:
            if _day_of(o.get("first")) == day:
                tod["discovered"] += 1
            if FUNNEL.index(stage) >= 1 and st != "gone" and _day_of(o.get("evaluated") or o.get("judged") or o.get("first")) == day:
                tod["evaluated"] += 1          # an intake verdict (rules) is judged when found
                tod["qualified"] += FUNNEL.index(stage) >= 2
            if FUNNEL.index(stage) >= 3 and _day_of(o.get("applied")) == day:
                tod["contacted"] += 1
        if st in _OPP_REJECT:
            rej += 1
            rej_d += bool(day and _day_of(o.get("evaluated") or o.get("judged") or o.get("first")) == day)
        other["parked (could do, held)"] += st == "parked"
        other["blocked (needs an owner account)"] += st == "blocked_account"
        other["closed before any action"] += st == "gone"
    for p in _vals((_j("kino_prospects.json") or {}).get("items")):
        seen = [p.get("stage")] + [e[2] for e in (p.get("history") or []) if isinstance(e, (list, tuple)) and len(e) >= 3]
        best = max((FUNNEL.index(_SALES_REACH.get(x, "discovered")) for x in seen), default=0)
        reach("direct sales", FUNNEL[best])
        if day:
            tod["discovered"] += _day_of(p.get("t")) == day
            for e in p.get("history") or []:
                if isinstance(e, (list, tuple)) and len(e) >= 3 and _day_of(e[0]) == day and e[2] in _SALES_REACH:
                    k = _SALES_REACH[e[2]]
                    if k != "discovered" and e[2] != "lost":
                        tod[k] += 1
        if p.get("stage") == "lost":
            rej += 1
            rej_d += bool(day and any(isinstance(e, (list, tuple)) and len(e) >= 3 and e[2] == "lost" and _day_of(e[0]) == day
                                      for e in p.get("history") or []))
    for d in _vals((_deals() or {}).get("deals")):
        stage = _DEAL_REACH.get(d.get("status"), "negotiating")
        if d.get("status") == "paid" or d.get("paid_t"):
            stage = "paid"
        reach("agreed deals", stage)
    return {"total": tot, "today": tod, "rejected": rej, "rejected_today": rej_d, "other": other,
            "pursued": tot["contacted"], "by_source": by}


def _funnel_lines(day):
    """2026-12-16 (owner review C pt4: "the sales radar and the trial report contain different totals ... one coherent
    understanding"): the commercial funnel is the radar's - the same numbers his strategy review and channel mix use - with
    free work, test work, priced offers, contracts, deliveries and money held apart. funnel() above stays for the old
    per-store view only."""
    try:
        import kino_radar as _R
        F = _R.funnel()
        RS = _R.STAGES
        dd = (_deals() or {}).get("deals") or []
        dd = list(dd.values()) if isinstance(dd, dict) else dd
        live = [x for x in dd if not (x.get("test") or x.get("sandbox"))]
        n_test = sum(1 for o in _R._j()["opps"].values() if o.get("test"))
    except Exception as e:
        return ["- Commercial funnel unavailable (%s)" % str(e)[:120]]
    lab = {"discovered": "Discovered", "qualified": "Qualified", "contacted": "Contacted", "replied": "Replied",
           "negotiating": "Negotiating", "contract": "Contract", "delivered": "Delivered", "paid": "Paid"}
    L = ["- Commercial funnel, one count for him and for this report (the sales radar; each opportunity counted at every stage "
         "it reached, all time) %s:" % LIVE_T]
    for k in RS:
        L.append("  - %-12s %5d   %s" % (lab[k], sum(b["stages"][k] for b in F.values()),
                                       "  ".join("%s %d" % (c, b["stages"][k]) for c, b in F.items() if b["stages"][k])))
    pq = sum(1 for x in live if x.get("status") in ("proposed",))
    acc = sum(1 for x in live if x.get("status") in ("accepted", "active", "delivered", "verified", "invoiced", "completed", "paid"))
    done = sum(1 for x in live if x.get("status") in ("delivered", "verified", "invoiced", "completed", "paid"))
    L.append("- Kept apart %s: free work won (no price) %d; test opportunities (not counted above) %d; speculative leads "
             "(found, never qualified) %d; priced offers waiting %d; accepted contracts %d; delivered %d; money received "
             "%.2f EUR from %d payer(s)" % (
                 LIVE_T, sum(b.get("free_work", 0) for b in F.values()), n_test,
                 sum(b["stages"]["discovered"] - b["stages"]["qualified"] for b in F.values()), pq, acc, done,
                 sum(b["paid_eur"] for b in F.values()), sum(b["payers"] for b in F.values())))
    L.append("- ACTIVELY PURSUED (contacted or further): %d %s" % (sum(b["stages"]["contacted"] for b in F.values()), LIVE_T))
    return L


def _opportunities(day):
    inc = _j("kino_income.json")
    O = _vals(inc.get("opps"))
    new = [o for o in O if _day_of(o.get("first")) == day]
    ev = [o for o in O if _day_of(o.get("evaluated")) == day]
    pursued = [o for o in O if FUNNEL.index(_OPP_REACH.get(o.get("status"), "evaluated")) >= FUNNEL.index("contacted")]
    elig = sorted([o for o in O if o.get("status") == "eligible"], key=lambda o: -(o.get("net") or o.get("amount") or 0))
    L = ["## 1. Opportunities discovered and pursued", ""]
    by = Counter(o.get("src") for o in new)
    L.append("- %d found today, %d judged today. By source: %s %s" % (
        len(new), len(ev), ", ".join("%s %d" % kv for kv in by.most_common()) or "none", LIVE_T))
    dd = (inc.get("days") or {}).get(day) or {}
    if dd:
        L.append("- Income engine day counts: %s %s" % (", ".join("%s %s" % kv for kv in sorted(dd.items())), LIVE_T))
    st = Counter(o.get("status") for o in O)
    L.append("- Whole pipeline now (%d): %s %s" % (len(O), ", ".join("%s %d" % kv for kv in st.most_common()), LIVE_T))
    L += _funnel_lines(day)
    for o in pursued[:5]:
        L.append("  - %s | %s | %s %s | %s %s" % (o.get("src"), _cut(o.get("title"), 70), o.get("amount"), o.get("currency") or "",
                                                o.get("status"), LIVE_T))
    if elig:
        L.append("- Top eligible (could be taken, not yet): %s" % LIVE_T)
        for o in elig[:5]:
            L.append("  - %s | %s | %s %s | %s %s" % (o.get("src"), _cut(o.get("title"), 70), o.get("amount"), o.get("currency") or "",
                                                    _cut((o.get("eval") or {}).get("why") or "grade %s, %s" % (o.get("grade") or "?", o.get("lane") or "?"), 80), LIVE_T))
    P = _vals((_j("kino_prospects.json") or {}).get("items"))
    moves = Counter()
    for p in P:
        h = p.get("history") or []
        for e in h if isinstance(h, list) else []:
            if isinstance(e, (list, tuple)) and len(e) >= 3 and _day_of(e[0]) == day:
                moves[e[2]] += 1
        if _day_of(p.get("t")) == day and not any(isinstance(e, (list, tuple)) and len(e) >= 3 and _day_of(e[0]) == day for e in h or []):
            moves["found"] += 1
    L.append("- Businesses (direct sales) moved today: %s; all prospects by stage: %s %s" % (
        ", ".join("%s %d" % kv for kv in moves.most_common()) or "none",
        ", ".join("%s %d" % kv for kv in Counter(p.get("stage") for p in P).most_common()), LIVE_T))
    return L


def _addr(s):
    s = str(s or "")
    if "<" in s and ">" in s:
        s = s[s.index("<") + 1:s.index(">")]
    return s.strip().lower()


def _conversations(day):
    import kino_paynotice as KPN
    mail = _j("kino_mail.json")
    P = _vals((_j("kino_prospects.json") or {}).get("items"))
    name = {str(p.get("email") or "").lower(): p.get("name") for p in P if p.get("email")}
    try:
        import kino_mail as KM
        owner = str(KM.OWNER_EMAIL).lower()
    except Exception:
        owner = ""
    last = {}
    rec_today = sent_today = 0
    replies = []
    for m in mail.get("received") or []:
        a = _addr(m.get("from"))
        dom = a.rsplit("@", 1)[-1]
        if any(KPN._in(dom, ds) for ds in KPN.PROVIDERS.values()) or a == owner or a not in name:
            continue                               # only people Kino is talking business with
        t = float(m.get("t") or 0)
        if t > last.get(a, (0,))[0]:
            last[a] = (t, "them", m.get("subject"))
        if _day_of(t) == day:
            rec_today += 1
            replies.append((t, a, m.get("subject")))
    for m in mail.get("sent") or []:
        a = _addr(m.get("to"))
        t = float(m.get("t") or 0)
        if _day_of(t) == day:
            sent_today += 1
        if a in last and t > last[a][0]:
            last[a] = (t, "kino", m.get("subject"))
    L = ["## 2. Customer conversations", ""]
    L.append("- Emails sent today: %d; replies from businesses today: %d %s" % (sent_today, rec_today, LIVE_T))
    for t, a, s in sorted(replies)[-8:]:
        L.append("  - %s %s (%s): %s %s" % (_hm(t), name.get(a) or a, a, _cut(s, 70), LIVE_T))
    def _oo(a):                                    # 12-10: a "no thanks" is an answer, not a wait (Kino rightly stays silent)
        try:
            return bool(__import__("kino_sales").opted_out(a))
        except Exception:
            return False
    wk = [(v[0], a, v[2]) for a, v in last.items() if v[1] == "them" and not _oo(a)]
    _no = [a for a, v in last.items() if v[1] == "them" and _oo(a)]
    wt = [(v[0], a, v[2]) for a, v in last.items() if v[1] == "kino"]
    L.append("- Waiting on Kino (they wrote last): %d %s" % (len(wk), LIVE_T))
    for t, a, s in sorted(wk, reverse=True)[:8]:
        L.append("  - %s since %s %s: %s %s" % (name.get(a) or a, _day_of(t), _hm(t), _cut(s, 60), LIVE_T))
    if _no:
        L.append("- Said no thanks (opted out, nothing more goes to them): %d %s" % (len(_no), LIVE_T))
    L.append("- Waiting on them (Kino answered last): %d %s" % (len(wt), LIVE_T))
    for t, a, s in sorted(wt, reverse=True)[:5]:
        L.append("  - %s since %s %s %s" % (name.get(a) or a, _day_of(t), _hm(t), LIVE_T))
    try:
        import kino_register as KR
        c = KR.counts()
        L.append("- Register buckets: %s %s" % (", ".join("%s %d" % kv for kv in c.items() if kv[1]), LIVE_T))
    except Exception as e:
        L.append("- Register buckets: unavailable (%s) %s" % (_cut(e, 60), MECH))
    M = _vals((_j("kino_missions.json") or {}).get("missions"))
    wm = [m for m in M if m.get("status") == "waiting"]
    if wm:
        L.append("- Client missions waiting on the client: %d %s" % (len(wm), LIVE_T))
        for m in wm[:5]:
            L.append("  - %s: %s (%s) %s" % (m.get("name"), _cut(m.get("title") or m.get("what"), 60), _cut(m.get("stage"), 50), LIVE_T))
    return L


def _deals():
    return (_j("kino_deals.json") or {})


def _assignments(day):
    D = _deals()
    deals, offers = D.get("deals") or [], D.get("offers") or []
    L = ["## 3. Assignments secured", ""]
    acc = [x for x in deals if x.get("acceptance")]
    acc_today = [x for x in acc if _day_of((x.get("acceptance") or {}).get("t")) == day]
    L.append("- Paid deals agreed (customer's own yes recorded): %d in all, %d today %s" % (
        len(acc), len(acc_today), REAL if acc else LIVE_T))
    for x in acc[-6:]:
        a = x.get("acceptance") or {}
        L.append("  - %s | %s %s | accepted %s | evidence: %s %s" % (x.get("name"), x.get("price"), x.get("currency"), _day_of(a.get("t")),
                                                               _cut(a.get("quote") or a.get("msg") or a.get("ref"), 60), REAL))
    of = [o for o in offers if _day_of(o.get("sent_t") or o.get("recorded_t")) == day]
    L.append("- Priced offers sent today: %d (all offers on record: %d, none counts until a yes) %s" % (len(of), len(offers), LIVE_T))
    for o in of[:5]:
        L.append("  - v%s %s %s to %s via %s %s" % (o.get("v"), o.get("price"), o.get("currency"), o.get("to"), o.get("channel"), LIVE_T))
    M = _real_missions()
    nm = [m for m in M if _day_of(m.get("t")) == day]
    L.append("- Client missions opened today: %d (paid: %d) %s" % (len(nm), sum(1 for m in nm if m.get("paid")), LIVE_T))
    for m in nm[:6]:
        L.append("  - %s: %s | %s EUR | %s %s" % (m.get("name"), _cut(m.get("title") or m.get("what"), 60), m.get("eur"),
                                               m.get("status"), REAL if m.get("paid") else LIVE_T))
    return L


def _real_missions(test=False):
    """2026-12-11 (owner, catalogue certification): engineering test accounts' missions are never business"""
    import kino_state as _KSt
    return [m for m in _vals((_j("kino_missions.json") or {}).get("missions"))
            if bool(_KSt.is_test_uid(m.get("uid"))) == bool(test)]


def _work(day):
    M = _real_missions()
    st = Counter(m.get("status") for m in M)
    L = ["## 4. Active and completed work", ""]
    _tm = _real_missions(test=True)
    if _tm:
        L.append("- (engineering test accounts, NOT business, not counted below: %d missions, %d touched today) %s" % (
            len(_tm), sum(1 for m in _tm if any(_day_of(e.get("t")) == day for e in m.get("log") or [])), TEST))
    L.append("- Missions by status: %s %s" % (", ".join("%s %d" % kv for kv in st.most_common()), LIVE_T))
    touched = [m for m in M if any(_day_of(e.get("t")) == day for e in m.get("log") or [])]
    done = [m for m in touched if m.get("status") in ("done", "completed", "delivered")]
    L.append("- Worked on today: %d; finished today: %d %s" % (len(touched), len(done), LIVE_T))
    for m in touched[:8]:
        L.append("  - %s: %s | %s | %s | stage: %s %s" % (m.get("name"), _cut(m.get("title") or m.get("what"), 55), m.get("status"),
                                                       "paid" if m.get("paid") else "free", _cut(m.get("stage"), 50),
                                                       REAL if m.get("paid") else LIVE_T))
    _dc = ((_j("kino_work.json") or {}).get("day_count") or {}).get(day)
    if _dc:                                    # 2026-12-15: the day's own counter (care/ran|empty), not the trimmed buffer
        L.append("- Work sessions today: %d (by care; ran = at least one step done, noroom = refused by the hourly call quota before any step, :test = for test accounts only): %s %s" % (sum(_dc.values()), ", ".join(
            "%s %d" % kv for kv in sorted(_dc.items(), key=lambda kv: -kv[1])), LIVE_T))
    else:
        W = _vals((_j("kino_work.json") or {}).get("sessions"))
        ws = [w for w in W if w.get("day") == day]
        L.append("- Work sessions today: %d (by care: %s; from the last-60 buffer, may undercount) %s" % (len(ws), ", ".join(
            "%s %d" % kv for kv in Counter(w.get("care") for w in ws).most_common()) or "none", LIVE_T))
    deals = _deals().get("deals") or []
    if deals:
        import kino_register as KR
        L.append("- Deals on the verification ladder (produced > accessible > tested > requirements met > delivered > accepted):")
        for x in deals[-8:]:
            lad = KR.ladder(x["id"]) or {}
            L.append("  - %s | %s | work %s | reached: %s | missing: %s %s" % (
                x.get("name"), x.get("status"), x.get("work") or "-", lad.get("reached") or "nothing yet",
                ", ".join(lad.get("missing") or []) or "-", REAL if x.get("acceptance") else LIVE_T))
    else:
        L.append("- Deals on the verification ladder: none yet %s" % MECH)
    return L


def _payments(day):
    import kino_register as KR
    deals = _deals().get("deals") or []
    L = ["## 5. Verified payments (reconciled, genuine money only)", ""]
    rows = []
    for x in deals:
        for p in x.get("payments") or []:
            ev = p.get("evidence") or {}
            rows.append((p.get("t"), "%s | %s %s %s | fee %s | net %s | by %s | message %s | txn %s" % (
                x.get("name"), p.get("kind"), p.get("gross"), p.get("currency"), "unknown" if p.get("fee") is None else p.get("fee"),
                p.get("net"), ev.get("verified_by"), _cut(ev.get("message_id"), 40), ev.get("txn") or "-"), KR.money_state(x)))
    try:
        P = KR.payouts()
    except Exception:
        P = []
    for p in P:
        if p.get("status") == "paid":
            rows.append((p.get("paid_t"), "payout %s/%s | %s %s | fees %s | net %s | by %s | record %s" % (
                p.get("platform"), p.get("ref"), p.get("gross"), p.get("currency"), p.get("fees"), p.get("net"), p.get("verified_by"),
                _cut(p.get("record"), 40)), "paid"))
    today = [r for r in rows if _day_of(r[0]) == day]
    L.append("- Payments recorded today: %d; in all since the start: %d %s" % (len(today), len(rows), REAL if rows else MECH))
    for t, s, ms in today:
        L.append("  - %s %s [state %s] %s" % (_hm(t), s, ms, REAL))
    if not rows:
        L.append("- No genuine payment yet. The matcher (kino_paynotice: DKIM/DMARC check, match by reference/payer + amount + "
                 "currency, unclear -> a check, never a guess) is in place and passed its offline test %s %s" % (MECH, TEST))
    try:
        N = (_j("kino_paynotices.json") or {}).get("notices") or []
        nd = [n for n in N if _day_of(n.get("t")) == day]
        if nd:
            L.append("- Payment notices seen today: %s %s" % (", ".join("%s %d" % kv for kv in Counter(n.get("state") for n in nd).most_common()),
                                                         LIVE_T))
    except Exception:
        pass
    return L


def _money(day):
    import kino_register as KR
    L = ["## 6. Actual cash expenses and net profit", ""]
    led = (_j("kino_income.json") or {}).get("ledger") or []
    exp = [e for e in led if e.get("kind") == "expense" and e.get("real") and _day_of(e.get("t")) == day]
    L.append("- Real cash expenses booked today: %d lines, %.2f (ledger currency mixed: %s) %s" % (
        len(exp), sum(float(e.get("amount") or 0) for e in exp), ", ".join(sorted({str(e.get("currency")) for e in exp})) or "-",
        REAL if exp else LIVE_T))
    cash = plan = 0.0
    refused = Counter()                        # 2026-12-16 (owner B pt3): calls refused by the hourly quota, by who they were for
    try:
        with open(os.path.join(HERE, "brain_costs.jsonl"), "rb") as f:
            size = os.path.getsize(f.name)
            if size > 12000000:
                f.seek(size - 12000000)
                f.readline()
            for raw in f:
                try:
                    j = json.loads(raw.decode("utf-8", "replace"))
                except Exception:
                    continue
                if _day_of(j.get("t")) != day:
                    continue
                if j.get("skip") == "budget":
                    refused[j.get("cls") or "unclassified"] += 1
                u = float(j.get("usd") or 0)
                if j.get("api") or str(j.get("m") or "").startswith("openai:"):
                    cash += u
                elif str(j.get("m") or "") in ("sonnet", "opus", "haiku"):
                    plan += u
    except Exception:
        pass
    L.append("- Calls refused by the hourly quota today (work = a desk sitting, a job or a real person; inner = his own engines "
             "and the engineer's builds; test = test accounts): %s %s" % (", ".join("%s %d" % kv for kv in refused.most_common()) or "none", LIVE_T))
    L.append("- Model API cash today (paid per call): %.2f USD %s" % (cash, LIVE_T))
    L.append("- PLAN-EQUIVALENT compute today (subscription estimate, NOT cash, never subtracted): %.2f USD %s" % (plan, LIVE_T))
    t = KR.money()
    L.append("- Net profit so far (confirmed revenue - real cash expenses): %.2f USD (received %.2f, expenses %.2f) %s" % (
        t["net_usd"], t["received_usd"], t["expenses_usd"], REAL if t["received_usd"] else LIVE_T))
    for x in (_deals().get("deals") or [])[-6:]:
        n = KR.deal_net(x["id"]) or {}
        L.append("  - deal %s: received %s, fees %s, expenses %s, API compute %s -> net %s USD; plan estimate apart %s %s" % (
            x.get("name"), n.get("received_usd"), n.get("fees_usd"), n.get("expenses_usd"), n.get("compute_cash_usd"), n.get("net_usd"),
            n.get("compute_plan_estimate_usd"), REAL if n.get("received_usd") else LIVE_T))
    L.append("- Fixed subscriptions (plan, VPS, domains) are not per deal: see section 12 for the net after fixed costs %s" % MECH)
    return L


def _revenue(day):
    import kino_register as KR
    t = KR.money()
    L = ["## 7. Revenue promised / invoiced / received", ""]
    L.append("- Promised (accepted, not yet asked): %.2f USD %s" % (t["promised_usd"], REAL if t["promised_usd"] else LIVE_T))
    L.append("- Invoiced / payment asked: %.2f USD %s" % (t["invoiced_usd"], REAL if t["invoiced_usd"] else LIVE_T))
    L.append("- Partly received: %.2f USD %s" % (t["partially_received_usd"], REAL if t["partially_received_usd"] else LIVE_T))
    L.append("- Received (confirmed): %.2f USD; held for a check: %.2f USD; disputed: %.2f USD %s" % (
        t["received_usd"], t["held_payments_usd"], t["disputed_usd"], REAL if t["received_usd"] else LIVE_T))
    L.append("- Deals by money state: %s %s" % (", ".join("%s %d" % kv for kv in t["states"].items()) or "none", LIVE_T))
    try:
        due = KR.money_due()
        L.append("- Money to chase (kino_register.money_due): %d %s" % (len(due), LIVE_T))
        for r in due[:8]:
            L.append("  - %s: %s %s" % (r.get("sub"), _cut(r.get("what"), 100), LIVE_T))
    except Exception as e:
        L.append("- money_due unavailable: %s %s" % (_cut(e, 80), MECH))
    return L


def _problems(day):
    md = day[5:]
    L = ["## 8. Problems encountered", ""]
    loops = _lines(os.path.join(HERE, "kino_loops.log"), starts=md)
    stops = _lines(os.path.join(HERE, "kino_work.log"), starts=md, contains="LOOP STOP")
    L.append("- Work loops stopped (repeating itself): %d (kino_loops.log %d, LOOP STOP in kino_work.log %d) %s" % (
        max(len(loops), len(stops)), len(loops), len(stops), LIVE_T))
    for s in (stops or loops)[-4:]:
        L.append("  - %s %s" % (_cut(s, 150), LIVE_T))
    cap = _jsonl(os.path.join(HERE, "kino_capacity_events.jsonl"), day)
    L.append("- Model capacity events: %s %s" % (", ".join("%s %d" % kv for kv in Counter(
        "%s/%s" % (e.get("ev"), e.get("pv")) for e in cap).most_common()) or "none", LIVE_T))
    ce = _lines(os.path.join(HERE, "chat_errors.log"), starts=day)
    ae = _lines(os.path.join(LIVE, "owl_app_errors.log"), starts=day + "T")
    L.append("- Errors: chat %d, app %d %s" % (len(ce), len(ae), LIVE_T))
    for s in Counter(_cut(" ".join(s.split()[3:]), 90) for s in ce).most_common(4):
        L.append("  - chat x%d: %s %s" % (s[1], s[0], LIVE_T))
    hands = _lines(os.path.join(HERE, "kino_hands.log"), starts=md, contains=" RUN code=")
    bad = [s for s in hands if " RUN code=0 " not in s]
    L.append("- Hands commands: %d run, %d failed %s" % (len(hands), len(bad), LIVE_T))
    M = _vals((_j("kino_missions.json") or {}).get("missions"))
    ref = [m for m in M if ((m.get("cap") or {}).get("reserved") or {}).get("would_refuse") and _day_of(m.get("t")) == day]
    stuck = [m for m in M if m.get("status") in ("stuck", "failed", "blocked")]
    L.append("- Capacity check would have refused: %d mission(s); missions stuck/failed/blocked now: %d %s" % (len(ref), len(stuck), LIVE_T))
    for m in stuck[:4]:
        L.append("  - %s: %s (%s) %s" % (m.get("name"), _cut(m.get("title") or m.get("what"), 60), m.get("status"), LIVE_T))
    N = (_j("kino_paynotices.json") or {}).get("notices") or []
    odd = [n for n in N if _day_of(n.get("t")) == day and n.get("state") in ("unauthenticated", "check", "unmatched", "held", "unreadable")]
    if odd:
        L.append("- Payment notices not counted (fake sender, unclear, no match): %d %s" % (len(odd), LIVE_T))
    return L


def _resolved(day):
    L = ["## 9. Problems resolved independently", ""]
    cap = [e for e in _jsonl(os.path.join(HERE, "kino_capacity_events.jsonl"), day) if e.get("ev") == "recovered"]
    L.append("- Model limits recovered without help (switched provider, came back): %d %s" % (len(cap), LIVE_T))
    M = _vals((_j("kino_missions.json") or {}).get("missions"))
    back = []
    for m in M:
        for e in m.get("log") or []:
            if e.get("kind") == "status" and _day_of(e.get("t")) == day and e.get("from") in ("stuck", "failed", "blocked") \
                    and e.get("text") not in ("stuck", "failed", "blocked", "cancelled"):
                back.append((m, e))
    L.append("- Missions brought back from stuck/failed by Kino: %d %s" % (len(back), LIVE_T))
    for m, e in back[:4]:
        L.append("  - %s: %s -> %s %s" % (_cut(m.get("title") or m.get("what"), 60), e.get("from"), e.get("text"), LIVE_T))
    hands = _lines(os.path.join(HERE, "kino_hands.log"), starts=day[5:], contains=" RUN code=")
    fixed = sum(1 for i, s in enumerate(hands) if " RUN code=0 " not in s and any(" RUN code=0 " in x for x in hands[i + 1:i + 4]))
    L.append("- Failed commands followed by a working one within 3 tries: %d %s" % (fixed, LIVE_T))
    N = (_j("kino_paynotices.json") or {}).get("notices") or []
    rk = [n for n in N if (n.get("resolved") or {}).get("by") == "kino" and _day_of((n.get("resolved") or {}).get("t")) == day]
    if rk:
        L.append("- Unclear payment notices Kino settled himself (after asking): %d %s" % (len(rk), LIVE_T))
    return L


def _lessons(day):
    L = ["## 10. Lessons", ""]
    c = _j("kino_calib.json")
    outs = _vals(c.get("out"))
    od = [o for o in outs if isinstance(o, dict) and _day_of(o.get("t")) == day]
    L.append("- Predictions checked against the outcome today: %d (all time: %d of %d predictions) %s" % (
        len(od), len(outs), len(_vals(c.get("pred"))), LIVE_T if outs else MECH))
    for o in od[:4]:
        L.append("  - %s %s" % (_cut(json.dumps(o, ensure_ascii=False, default=str), 140), LIVE_T))
    s = _j("kino_strategy.json", None)
    if s:
        L.append("- Strategy store: %s %s" % (_cut(json.dumps(s, ensure_ascii=False, default=str), 160), LIVE_T))
    else:
        L.append("- Strategy store (kino_strategy.json): nothing stored yet %s" % MECH)
    E = ((_j("kino_episodes.json") or {}).get("kino") or {}).get("episodes") or []
    ed = [e for e in E if e.get("day") == day]
    L.append("- Lived episodes remembered today: %d %s" % (len(ed), LIVE_T))
    for e in ed[:4]:
        L.append("  - %s -> %s %s" % (_cut(e.get("what"), 90), _cut(e.get("outcome"), 60), LIVE_T))
    return L


def _human(day):
    I = interventions(day)
    L = ["## 11. Human interventions (fewer is better)", ""]
    L.append("- Today: %d (claude %d, owner %d); since the start: %d %s" % (
        len(I), sum(1 for i in I if i["who"] == "claude"), sum(1 for i in I if i["who"] == "owner"),
        len([i for i in interventions() if i.get("day", "") >= START]), LIVE_T))
    for i in I:
        L.append("  - %s %s: %s | why: %s | could Kino be equipped: %s %s" % (
            _hm(i["t"]), i["who"], _cut(i["what"], 90), _cut(i["why"], 70), _cut(i["could_equip"], 70), LIVE_T))
    if not I:
        L.append("- None logged. Log each one: python kino_trial.py intervene --who claude|owner --what ... --why ... "
                 "--could_equip \"yes: <capability>|no: <reason>\" %s" % MECH)
    return L


# ------------------------------------------------------------------------------------------------ 2026-12-09 review #4-#7
# Files of this module, all git-ignored, none a robots/*.json store of Kino's:
FIXED = os.path.join(HERE, "kino_fixed_costs.json")     # fixed monthly costs (placeholders until the owner confirms)
WATCH = os.path.join(HERE, "kino_trial_watch.jsonl")    # what the watch saw: boots, config / flag changes, snapshots
DEPLOYS = os.path.join(HERE, "kino_deploys.jsonl")      # the deployment ledger (append-only: deploys + measured results)
PROV = "kino_provenance.jsonl"                          # writes made for Kino by a process that is not his (stamp())
TLOG = os.path.join(HERE, "kino_trial.log")
REPO = os.path.dirname(LIVE)                            # C:/Projects/KinoliveLines - read with git, NEVER committed into
BRIDGE = os.environ.get("KINO_TRIAL_REPO") or os.path.dirname(OUT)
GIT_ID = ("-c", "user.name=Prosper", "-c", "user.email=matsyeudeprosper@gmail.com")
KINO_PROCS = ("owl_app_server.py", "kino_worker.py", "owl_telegram.py", "owl_push_notifier.py", "owl_mode_switch.py")
WATCHED = ("robots/kino_economy_config.json", "robots/kino_agenda_dates.json", "robots/kino_fixed_costs.json")
APP_BOOT = "PIN warm process pinned at start"           # owl_app_server writes it to kino_one.log at every start


def _tlog(line):
    try:
        with io.open(TLOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S", time.gmtime()), str(line)[:600]))
    except Exception:
        pass


def _append(path, rec):
    try:
        import kino_state as KS
        import hashlib
        lk = KS.xlock("ktrial_" + hashlib.md5(os.path.normcase(os.path.abspath(path)).encode()).hexdigest()[:10])   # per file
    except Exception:
        lk = None
    try:
        if lk:
            lk.__enter__()
        with io.open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    finally:
        if lk:
            lk.__exit__(None, None, None)


def _all(path):
    out = []
    try:
        with io.open(path, encoding="utf-8") as f:
            for s in f:
                try:
                    out.append(json.loads(s))
                except Exception:
                    continue
    except Exception:
        pass
    return out


def _git(args, repo, timeout=60):
    import subprocess
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    p = subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True, timeout=timeout, env=env,
                       encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()


def head(repo=None):
    try:
        rc, out, _ = _git(["rev-parse", "HEAD"], repo or REPO, timeout=15)
        return out if rc == 0 else ""
    except Exception:
        return ""


# ---- provenance: who made a write for Kino (his own processes, or a person running something by hand)
def provenance():
    a0 = os.path.basename(str(sys.argv[0] if sys.argv else "") or "") or "interactive"
    by = []
    try:
        f = sys._getframe(1)
        while f is not None and len(by) < 4:
            m = os.path.basename(f.f_code.co_filename)
            if m not in ("kino_trial.py",):
                by.append("%s:%s" % (m.replace(".py", ""), f.f_code.co_name))
            f = f.f_back
    except Exception:
        pass
    return {"proc": a0, "lane": os.environ.get("KINO_LANE", ""), "pid": os.getpid(), "by": " < ".join(by),
            "user": str(os.environ.get("USERNAME") or "")[:40]}


def kino_proc(proc):
    return str(proc or "") in KINO_PROCS


def kino_owned(p):
    """one of his processes, a child of a background worker (KINO_LANE is inherited), or his own Windows account (kino)"""
    p = p or {}
    return kino_proc(p.get("proc")) or bool(p.get("lane")) or str(p.get("user") or "").lower() == "kino"


def stamp(kind, detail, where=None):
    """a write made for Kino (a deal edited, ...) by a process that is NOT one of his own -> one line in kino_provenance.jsonl
    beside the store written (`where` = its folder). Kino's own processes are not stamped (nothing to see)."""
    try:
        p = provenance()
        if kino_owned(p):
            return False
        _append(os.path.join(where or HERE, PROV), dict(p, t=round(time.time(), 1), kind=str(kind)[:40], detail=str(detail)[:300]))
        return True
    except Exception:
        return False


# ---- review #4: fixed costs
FIXED_DEFAULT = {
    "_note": "Fixed monthly costs for the trial report. Every value is a PLACEHOLDER until the owner sets the real figure and "
             "\"confirmed\": true. Per-call costs (model API, SocialCrawl, payment fees) are variable and are NOT listed here.",
    "currency": "USD",
    "items": [
        {"name": "Claude subscription plan", "monthly": 200.0, "placeholder": True, "confirmed": False,
         "note": "guess: the Max plan price; real tier and price not found in any file"},
        {"name": "VPS (Windows server running Kino)", "monthly": 40.0, "placeholder": True, "confirmed": False,
         "note": "guess: host and price not found in any file"},
        {"name": "Domain kinoverseai.com", "monthly": 1.25, "placeholder": True, "confirmed": False,
         "note": "guess: about 15 USD a year"},
        {"name": "Zernio (social posting)", "monthly": 0.0, "placeholder": True, "confirmed": False,
         "note": "unknown: plan price not found"},
        {"name": "Email sending (Resend)", "monthly": 0.0, "placeholder": True, "confirmed": False,
         "note": "guess: free tier"},
    ],
}


def fixed_costs():
    """-> {"items": [...], "monthly", "daily", "unconfirmed": [names], "missing": bool}"""
    d = None
    try:
        with io.open(FIXED, encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        d = None
    items = [i for i in ((d or FIXED_DEFAULT).get("items") or []) if isinstance(i, dict)]
    mo = sum(float(i.get("monthly") or 0) for i in items)
    unc = [str(i.get("name")) for i in items if i.get("placeholder") or not i.get("confirmed")]
    return {"items": items, "monthly": round(mo, 2), "daily": round(mo / 30.0, 2), "unconfirmed": unc, "missing": d is None,
            "currency": (d or FIXED_DEFAULT).get("currency") or "USD"}


def _brain_by_day():
    """{day: [api_cash_usd, plan_equivalent_usd]} from brain_costs.jsonl (its last ~12 MB)"""
    out = {}
    try:
        with open(os.path.join(HERE, "brain_costs.jsonl"), "rb") as f:
            size = os.path.getsize(f.name)
            if size > 12000000:
                f.seek(size - 12000000)
                f.readline()
            for raw in f:
                try:
                    j = json.loads(raw.decode("utf-8", "replace"))
                except Exception:
                    continue
                dd = _day_of(j.get("t"))
                if dd < START:
                    continue
                u = float(j.get("usd") or 0)
                r = out.setdefault(dd, [0.0, 0.0])
                if j.get("api") or str(j.get("m") or "").startswith("openai:"):
                    r[0] += u
                elif str(j.get("m") or "") in ("sonnet", "opus", "haiku"):
                    r[1] += u
    except Exception:
        pass
    return out


def _usd(amount, cur):
    try:
        import kino_income as KI
        return KI.to_usd(amount, cur)
    except Exception:
        return None


def _received_by_day():
    """{day: usd} genuine money received: deal payment lines (refunds negative) + paid platform payouts"""
    out = {}
    for x in _deals().get("deals") or []:
        for p in x.get("payments") or []:
            v = _usd(p.get("net") if p.get("net") is not None else p.get("gross"), p.get("currency") or x.get("currency"))
            if v is None:
                continue
            dd = _day_of(p.get("t"))
            out[dd] = out.get(dd, 0.0) + (-v if p.get("kind") == "refund" else v)
    try:
        import kino_register as KR
        for p in KR.payouts():
            if p.get("status") == "paid":
                v = _usd(p.get("net") if p.get("net") is not None else p.get("gross"), p.get("currency"))
                if v is not None:
                    dd = _day_of(p.get("paid_t"))
                    out[dd] = out.get(dd, 0.0) + v
    except Exception:
        pass
    return out


def _expenses_by_day():
    out = {}
    for e in (_j("kino_income.json") or {}).get("ledger") or []:
        if e.get("kind") == "expense" and e.get("real"):
            v = _usd(e.get("amount"), e.get("currency"))
            if v is not None:
                out[_day_of(e.get("t"))] = out.get(_day_of(e.get("t")), 0.0) + v
    return out


def net_view(day):
    """the day and the trial so far: received, variable real cash, allocated fixed cost, net before / after fixed"""
    B, R, E, FX = _brain_by_day(), _received_by_day(), _expenses_by_day(), fixed_costs()
    days = [d for d in sorted(set(list(B) + list(R) + list(E) + [day])) if START <= d <= day]
    try:
        n_days = int(round((time.mktime(time.strptime(day, "%Y-%m-%d")) - time.mktime(time.strptime(START, "%Y-%m-%d"))) / 86400)) + 1
    except Exception:
        n_days = len(days)

    def one(ds, nd):
        rec = sum(R.get(d, 0.0) for d in ds)
        var = sum(B.get(d, [0, 0])[0] + E.get(d, 0.0) for d in ds)
        fix = FX["daily"] * nd
        return {"received": round(rec, 2), "variable": round(var, 2), "fixed": round(fix, 2),
                "net_before_fixed": round(rec - var, 2), "net_after_fixed": round(rec - var - fix, 2),
                "plan_equivalent": round(sum(B.get(d, [0, 0])[1] for d in ds), 2)}
    return {"day": one([day], 1), "trial": one(days, max(1, n_days)), "fixed": FX, "n_days": max(1, n_days)}


def _net(day):
    V = net_view(day)
    FX = V["fixed"]
    unc = bool(FX["unconfirmed"])
    tag = " (UNCONFIRMED placeholders)" if unc else ""
    L = ["## 12. Net result with fixed costs", ""]
    for lab, x in (("Today", V["day"]), ("Trial so far (%d days)" % V["n_days"], V["trial"])):
        L.append("- %s: revenue received %.2f USD | variable real cash %.2f USD (model API + real ledger expenses) | allocated "
                 "fixed %.2f USD%s | net before fixed %.2f USD | net after fixed %.2f USD %s" % (
                     lab, x["received"], x["variable"], x["fixed"], tag, x["net_before_fixed"], x["net_after_fixed"],
                     REAL if x["received"] else LIVE_T))
    L.append("- Fixed costs: %.2f %s a month = %.2f a day (monthly / 30)%s %s" % (
        FX["monthly"], FX["currency"], FX["daily"], " - file kino_fixed_costs.json missing, built-in placeholders used" if FX["missing"] else "", MECH))
    for i in FX["items"]:
        L.append("  - %s: %.2f a month%s%s" % (i.get("name"), float(i.get("monthly") or 0),
                                              " UNCONFIRMED" if (i.get("placeholder") or not i.get("confirmed")) else " confirmed",
                                              (" (%s)" % _cut(i.get("note"), 80)) if i.get("note") else ""))
    if unc:
        L.append("- FOR THE OWNER: please confirm or correct these fixed costs in live/robots/kino_fixed_costs.json "
                 "(set \"confirmed\": true): %s %s" % ("; ".join(FX["unconfirmed"]), MECH))
    L.append("- Plan-equivalent compute (subscription use, NOT cash, already inside the plan's fixed cost): today %.2f, trial %.2f USD %s" % (
        V["day"]["plan_equivalent"], V["trial"]["plan_equivalent"], LIVE_T))
    return L


# ---- review #5: automatic intervention detection
def _watched_files():
    out = [os.path.join(REPO, "live", *w.split("/")) for w in WATCHED]
    for d in (LIVE, HERE):
        try:
            out += [os.path.join(d, n) for n in sorted(os.listdir(d)) if n.endswith(".flag")]
        except Exception:
            pass
    return out


def _hash(p):
    import hashlib
    try:
        with open(p, "rb") as f:
            return hashlib.md5(f.read()).hexdigest()
    except Exception:
        return None


def _rel(p):
    try:
        return os.path.relpath(p, REPO).replace("\\", "/")
    except Exception:
        return p


def watch_tick(now=None):
    """compare the watched config / flag files with the last snapshot -> change events (time = the file's mtime) + a new
    snapshot. A first run only takes the snapshot. -> [events written]"""
    now = now or time.time()
    W = _all(WATCH)
    last = next((w for w in reversed(W) if w.get("ev") == "snap"), None)
    cur = {}
    for p in _watched_files():
        h = _hash(p)
        if h:
            try:
                m = os.path.getmtime(p)
            except Exception:
                m = now
            cur[_rel(p)] = {"h": h, "m": round(m, 1)}
    evs = []
    if last is not None:
        old = last.get("files") or {}
        for f in sorted(set(old) | set(cur)):
            a, b = old.get(f), cur.get(f)
            if a and b and a.get("h") == b.get("h"):
                continue
            what = "created" if not a else ("removed" if not b else "edited")
            evs.append({"ev": "config", "t": (b or {}).get("m") or now, "seen_t": round(now, 1), "file": f, "what": what})
    for e in evs:
        _append(WATCH, e)
    if last is None or evs or now - float(last.get("t") or 0) > 86400:
        _append(WATCH, {"ev": "snap", "t": round(now, 1), "files": cur})
    return evs


def note_boot(now=None):
    """this process started (kino_trial.loop runs at the start of the process that owns the operations lane)"""
    p = provenance()
    rec = {"ev": "boot", "t": round(now or time.time(), 1), "proc": p["proc"], "lane": p["lane"], "pid": p["pid"], "head": head()}
    _append(WATCH, rec)
    return rec


def boots(day=None):
    """process starts: the app's (its PIN line in kino_one.log) + the ones note_boot() saw -> [{t, who, head}]"""
    out = []
    yr = time.gmtime().tm_year
    for s in _lines(os.path.join(HERE, "kino_one.log"), contains=APP_BOOT):
        try:
            t = time.mktime(time.strptime("%d-%s" % (yr, s[:14]), "%Y-%m-%d %H:%M:%S")) - time.timezone
        except Exception:
            continue
        if t > time.time() + 86400:
            t = time.mktime(time.strptime("%d-%s" % (yr - 1, s[:14]), "%Y-%m-%d %H:%M:%S")) - time.timezone
        out.append({"t": t, "who": "app (owl_app_server)", "head": ""})
    for w in _all(WATCH):
        if w.get("ev") == "boot":
            out.append({"t": float(w["t"]), "who": "%s %s" % (w.get("proc"), w.get("lane") or ""), "head": w.get("head") or ""})
    out = [b for b in out if day is None or _day_of(b["t"]) == day]
    return sorted(out, key=lambda b: b["t"])


def commits(day=None, since=None):
    """commits in KinoliveLines (read with git log, never written) -> [{sha, t, author, subject}] oldest first"""
    try:
        args = ["log", "--format=%H|%ct|%an|%s"]
        if day:
            t0 = time.mktime(time.strptime(day, "%Y-%m-%d")) - time.timezone
            args += ["--since=@%d" % int(t0), "--until=@%d" % int(t0 + 86400)]
        elif since:
            args += ["--since=@%d" % int(since)]
        else:
            args += ["-200"]
        rc, out, _ = _git(args, REPO, timeout=30)
        if rc != 0:
            return []
        R = []
        for s in out.splitlines():
            sha, ct, an, subj = (s.split("|", 3) + ["", "", "", ""])[:4]
            R.append({"sha": sha, "t": float(ct or 0), "author": an, "subject": subj})
        return sorted(R, key=lambda c: c["t"])
    except Exception:
        return []


def _mail_explained(m, sessions, sales, reqs=()):
    """is a sent email explained by his own action logs? -> (True/False, why)"""
    if m.get("proc"):
        return (True, "sent by his own process %s" % m["proc"]) if kino_owned(m) else (False, "sent by %s (%s)" % (m["proc"], _cut(m.get("by"), 60)))
    t, to, subj = float(m.get("t") or 0), str(m.get("to") or "").lower(), str(m.get("subject") or "")[:30]
    for s in sessions:
        st = float(s.get("t") or 0)
        if st - 120 <= t <= st + 4 * 3600:
            j = json.dumps(s.get("steps") or [], ensure_ascii=False).lower()
            if (to and to in j) or (subj and subj.lower() in j):
                return True, "his work session %s" % _hm(st)
    for s in sales:
        if to and to in s.lower():
            return True, "his outreach log"
    for r in reqs:                                 # a mail he drafted, sent when the owner said yes on its card
        if r.get("kind") == "email" and to and to in str(r.get("command") or "").lower() and                 abs(float(r.get("done_t") or r.get("decided_t") or 0) - t) < 900:
            return True, "his own email card, approved"
    return False, "no session, outreach line or process stamp explains it"


def auto_interventions(day):
    """-> {"engineering": [...], "professional": [...]} for the day - all auto-detected, unconfirmed"""
    eng, pro = [], []
    for c in commits(day):
        eng.append((c["t"], "git commit %s in KinoliveLines by %s: %s" % (c["sha"][:8], c["author"], _cut(c["subject"], 80))))
    for b in boots(day):
        eng.append((b["t"], "restart: %s%s" % (b["who"], (" at %s" % b["head"][:8]) if b.get("head") else "")))
    for w in _all(WATCH):
        if w.get("ev") == "config" and _day_of(w.get("t")) == day:
            eng.append((float(w["t"]), "config %s: %s" % (w.get("what"), w.get("file"))))
    mail = _j("kino_mail.json")
    sent = [m for m in mail.get("sent") or [] if _day_of(m.get("t")) == day]
    if sent:
        S = [s for s in ((_j("kino_work.json") or {}).get("sessions") or []) if _day_of(s.get("t")) in (day, _day_of(time.mktime(time.strptime(day, "%Y-%m-%d")) - time.timezone - 3600))]
        sales = _lines(os.path.join(HERE, "kino_sales.log"), contains="SENT")
        sales = [s for s in sales if s[:5] == day[5:]]
        rq = [r for r in (_j("kino_requests.json", []) or []) if isinstance(r, dict) and r.get("kind") == "email"]
        for m in sent:
            ok, why = _mail_explained(m, S, sales, rq)
            if not ok:
                pro.append((float(m["t"]), "email to %s \"%s\" - %s" % (_cut(m.get("to"), 40), _cut(m.get("subject"), 60), why)))
    for p in _all(os.path.join(HERE, PROV)):
        if _day_of(p.get("t")) == day and p.get("kind") != "email":     # emails: counted from the sent list above
            pro.append((float(p["t"]), "%s by %s (%s): %s" % (p.get("kind"), p.get("proc"), _cut(p.get("by"), 50), _cut(p.get("detail"), 80))))
    return {"engineering": sorted(eng), "professional": sorted(pro)}


def _auto(day):
    A = auto_interventions(day)
    L = ["## 13. Interventions found automatically (auto-detected, unconfirmed)", ""]
    days = [d for d in _trial_days(day)]
    trend = []
    for d in days:
        try:
            trend.append("%s %d" % (d[5:], len(auto_interventions(d)["professional"]) if d != day else len(A["professional"])))
        except Exception:
            pass
    L.append("- KPI - professional work done FOR Kino by a person (an email sent, a customer deal edited, a commercial message): "
             "today %d; by day: %s. This number must go to zero. %s" % (len(A["professional"]), ", ".join(trend) or "-", LIVE_T))
    for t, s in A["professional"]:
        L.append("  - %s %s (auto-detected, unconfirmed) %s" % (_hm(t), s, LIVE_T))
    L.append("- Engineering interventions (commits, restarts, config / flag changes) today: %d %s" % (len(A["engineering"]), LIVE_T))
    for t, s in A["engineering"][:40]:
        L.append("  - %s %s (auto-detected, unconfirmed) %s" % (_hm(t), s, LIVE_T))
    if len(A["engineering"]) > 40:
        L.append("  - ... and %d more" % (len(A["engineering"]) - 40))
    L.append("- How: git log of KinoliveLines, app starts (kino_one.log) and process starts (kino_trial_watch.jsonl), config / "
             "flag files by hash, emails without a session / outreach line / own-process stamp, writes stamped by a process "
             "that is not Kino's (kino_provenance.jsonl). The logged list (section 11) stays the confirmed one. %s" % MECH)
    return L


def _trial_days(day):
    out = []
    try:
        t = time.mktime(time.strptime(START, "%Y-%m-%d"))
        while True:
            d = time.strftime("%Y-%m-%d", time.localtime(t))
            if d > day:
                break
            out.append(d)
            t += 86400
    except Exception:
        pass
    return out[-14:]


# ---- review #7: deployment ledger
def _open_work():
    """active assignments right now: open jobs and live deals -> (bool, "which")"""
    M = [m for m in ((_j("kino_missions.json") or {}).get("missions") or []) if m.get("status") in ("open", "working", "waiting", "watching")]
    D = [x for x in (_deals().get("deals") or []) if x.get("status") not in ("paid", "refunded", "cancelled", "proposed")
         or (x.get("status") == "paid" and x.get("work") != "completed")]
    which = ["job %s%s" % (m["id"], " (paid)" if m.get("paid") else "") for m in M[:12]] + ["deal %s (%s)" % (x["id"], x.get("status")) for x in D[:6]]
    if len(M) > 12:
        which.append("+%d more jobs" % (len(M) - 12))
    return bool(M or D), ", ".join(which)


def deploy(commit, capability, reason, expected, epoch=False, intervention="", t=None):
    if not str(commit or "").strip() or not str(capability or "").strip():
        return {"ok": False, "why": "--commit and --capability are needed"}
    aff, which = _open_work()
    rec = {"ev": "deploy", "t": round(t or time.time(), 1), "commit": str(commit).strip()[:40], "capability": str(capability)[:200],
           "reason": str(reason or "")[:300], "expected": str(expected or "")[:300], "measured": None,
           "affected": aff, "affected_which": which[:400], "human_needed": str(intervention or "no")[:200], "epoch": bool(epoch)}
    _append(DEPLOYS, rec)
    return {"ok": True, "rec": rec}


def measured(commit, result, t=None):
    c = str(commit or "").strip()
    if not c or not str(result or "").strip():
        return {"ok": False, "why": "--commit and --result are needed"}
    if not any(d.get("ev") == "deploy" and (d["commit"].startswith(c) or c.startswith(d["commit"])) for d in _all(DEPLOYS)):
        return {"ok": False, "why": "no deploy of %s in the ledger" % c}
    rec = {"ev": "measured", "t": round(t or time.time(), 1), "commit": c[:40], "result": str(result)[:400]}
    _append(DEPLOYS, rec)
    return {"ok": True, "rec": rec}


def deploys():
    """the ledger: deploy records with their latest measured result filled in"""
    out = []
    for r in _all(DEPLOYS):
        if r.get("ev") == "deploy":
            out.append(dict(r))
        elif r.get("ev") == "measured":
            for d in out:
                if d["commit"].startswith(r["commit"]) or r["commit"].startswith(d["commit"]):
                    d["measured"], d["measured_t"] = r.get("result"), r.get("t")
    return out


def _same_sha(a, b):
    a, b = str(a or ""), str(b or "")
    return bool(a and b) and (a.startswith(b) or b.startswith(a))


def unlogged_deploys(day=None):
    """restarts that put a commit live that the ledger does not hold -> [{t, commit, who}]"""
    L = deploys()
    C = commits(since=time.mktime(time.strptime(START, "%Y-%m-%d")) - time.timezone - 7 * 86400)
    seen, out = set(), []
    for b in boots():
        sha = b.get("head") or next((c["sha"] for c in reversed(C) if c["t"] <= b["t"]), "")
        if not sha or sha in seen:
            continue
        seen.add(sha)
        ct = next((c["t"] for c in C if c["sha"] == sha), 0)
        if ct and _day_of(ct) < START:
            continue                                   # live before the trial: not a trial deploy
        if not any(_same_sha(sha, d["commit"]) for d in L):
            if day is None or _day_of(b["t"]) == day:
                out.append({"t": b["t"], "commit": sha, "who": b["who"]})
    return out


def epoch_of(day):
    E = [d for d in deploys() if d.get("epoch") and _day_of(d["t"]) <= day]
    return E[-1] if E else None


def _deploys(day):
    D = deploys()
    L = ["## 14. Deployments", ""]
    ep = epoch_of(day)
    L.append("- Current epoch: %s %s" % (("since %s %s - %s (%s)" % (_day_of(ep["t"]), _hm(ep["t"]), ep["capability"], ep["commit"][:8]))
                                         if ep else "none marked (the trial start)", LIVE_T))
    today = [d for d in D if _day_of(d["t"]) == day]
    L.append("- Deploys logged today: %d; in all: %d %s" % (len(today), len(D), LIVE_T))
    for d in today:
        L.append("  - %s%s %s | %s | why: %s | expected: %s | measured: %s | active work affected: %s%s | human needed: %s %s" % (
            "EPOCH START " if d.get("epoch") else "", _hm(d["t"]), d["commit"][:8], _cut(d["capability"], 70), _cut(d["reason"], 70),
            _cut(d["expected"], 70), _cut(d.get("measured") or "not yet", 70), "yes" if d.get("affected") else "no",
            (" (%s)" % _cut(d.get("affected_which"), 120)) if d.get("affected") else "", d.get("human_needed") or "no", LIVE_T))
    late = [d for d in D if not d.get("measured") and _day_of(d["t"]) < day]
    if late:
        L.append("- Deploys still without a measured result: %s %s" % (", ".join("%s (%s)" % (d["commit"][:8], _cut(d["capability"], 40)) for d in late[:10]), LIVE_T))
    U = unlogged_deploys(day)
    for u in U:
        L.append("  - %s UNLOGGED DEPLOY: %s started on %s, not in the ledger (auto-detected, unconfirmed) %s" % (
            _hm(u["t"]), u["who"], u["commit"][:8], LIVE_T))
    L.append("- Log one: python kino_trial.py deploy --commit <sha> --capability \"..\" --reason \"..\" --expected \"..\" [--epoch]; "
             "later: python kino_trial.py measured --commit <sha> --result \"..\" %s" % MECH)
    return L


# ---- review #6: publish the report to the private Bridge repo
def publish(day, repo=None, out=None):
    """git add + commit + push trial/<day>.md and trial/README.md in the Bridge repo - only those paths, never force, nothing
    when nothing changed, never into KinoliveLines. -> "pushed" | "nothing" | "error: ..." (errors also in kino_trial.log)"""
    repo = repo or BRIDGE
    out = out or OUT
    try:
        rc, top, err = _git(["rev-parse", "--show-toplevel"], repo, timeout=20)
        if rc != 0:
            raise RuntimeError("not a git repo: %s" % (err or repo))
        nt = os.path.normcase(os.path.realpath(top))
        if nt == os.path.normcase(os.path.realpath(REPO)) or os.path.basename(nt).lower() == "kinolivelines":
            raise RuntimeError("refused: %s is the KinoliveLines repo" % top)
        paths = []
        for n in (day + ".md", "README.md"):
            p = os.path.join(out, n)
            if os.path.exists(p):
                rp = os.path.relpath(os.path.realpath(p), os.path.realpath(top)).replace("\\", "/")
                if rp.startswith(".."):
                    raise RuntimeError("%s is outside the repo" % p)
                paths.append(rp)
        if not paths:
            return "nothing"
        rc, st, err = _git(["status", "--porcelain", "--"] + paths, top)
        if rc != 0:
            raise RuntimeError("status: %s" % err[:200])
        if not st.strip():
            return "nothing"
        rc, _, err = _git(["add", "--"] + paths, top)
        if rc != 0:
            raise RuntimeError("add: %s" % err[:200])
        rc, o, err = _git(list(GIT_ID) + ["commit", "-m", "trial: daily report %s (auto)" % day, "--"] + paths, top)
        if rc != 0:
            raise RuntimeError("commit: %s" % (err or o)[:200])
        rc, o, err = _git(["push"], top, timeout=120)
        if rc != 0:
            raise RuntimeError("push: %s" % (err or o)[:200])
        _tlog("PUBLISHED %s (%s)" % (day, ", ".join(paths)))
        return "pushed"
    except Exception as e:
        _tlog("PUBLISH FAILED %s: %s" % (day, str(e)[:300]))
        return "error: %s" % str(e)[:200]


def _first_cash(day):
    """2026-12-15 (owner OPERATION FIRST CASH #8-9): milestones on REAL money only, and the day's commercial pipeline.
    Excluded: sandbox, owner-funded, virtual credits, promised rewards, unverified earnings."""
    import kino_register as KR
    L = ["## 0. OPERATION FIRST CASH - milestones and today's pipeline", ""]
    t = KR.money()
    led = [e for e in (_j("kino_income.json") or {}).get("ledger") or [] if e.get("kind") == "revenue" and e.get("real")
           and e.get("status") == "confirmed"]
    got = float(t.get("received_usd") or 0) + sum(float(e.get("amount") or 0) for e in led if str(e.get("currency") or "USD") == "USD")
    fx = fixed_costs()
    month = time.strftime("%Y-%m", time.gmtime())
    got_m = sum(float(e.get("amount") or 0) for e in led if _day_of(e.get("t"))[:7] == month)
    deals = _deals().get("deals") or []
    _pay = {}
    for x in deals:
        if KR.money_state(x) in ("received", "reconciled"):
            _pay[x.get("name")] = _pay.get(x.get("name"), 0) + 1
    returning = sum(1 for v in _pay.values() if v >= 2)
    for lim, name in ((1, "first $1"), (10, "first $10"), (100, "first $100")):
        L.append("- %s: %s %s" % (name, "REACHED" if got >= lim else "not yet (%.2f USD verified)" % got, REAL if got >= lim else LIVE_T))
    L.append("- first returning customer: %s %s" % ("REACHED (%d)" % returning if returning else "not yet", REAL if returning else LIVE_T))
    L.append("- cover fixed costs (%.2f USD/month): this month's verified marketplace income %.2f USD %s" % (fx["monthly"], got_m, LIVE_T))
    I = _j("kino_income.json") or {}
    O = list((I.get("opps") or {}).values())
    newd = [o for o in O if _day_of(o.get("first")) == day]
    L.append("- discovered today: %d new (by source: %s) %s" % (len(newd), ", ".join("%s %d" % kv for kv in Counter(
        o.get("src") for o in newd).most_common(8)) or "none", LIVE_T))
    st = Counter(o.get("status") for o in O)
    L.append("- open pipeline: %s %s" % (", ".join("%s %d" % (k, st[k]) for k in ("eligible", "ready_to_apply", "qualified", "taken",
                                                                                   "pr_open", "merged", "lead_act", "applied") if st.get(k)) or "nothing", LIVE_T))
    pb = _j("kino_promotedby.json") or {}
    subs = list((pb.get("subs") or {}).values())
    L.append("- promotedby: %d checks today, %d submissions today, decisions %s, payouts booked %d %s" % (
        sum(1 for c in pb.get("checks") or [] if _day_of(c.get("t")) == day), sum(1 for r in subs if _day_of(r.get("t")) == day),
        ", ".join("%s %d" % kv for kv in Counter(r.get("status") for r in subs).most_common()) or "none",
        len(pb.get("paid") or {}), REAL if pb.get("paid") else LIVE_T))
    for x in (pb.get("lessons") or [])[-3:]:
        L.append("  - lesson: %s %s" % (_cut(x.get("text"), 160), LIVE_T))
    try:
        import kino_sources as KSo
        sc = KSo.source_counts() if hasattr(KSo, "source_counts") else None
    except Exception:
        sc = None
    if sc is None:
        try:
            import kino_income as KIn
            sc = KIn.source_counts(7)
        except Exception:
            sc = None
    if isinstance(sc, dict) and sc:
        L.append("- sources, last 7 days (listed/new): %s %s" % ("; ".join("%s %s/%s" % (k, (v or {}).get("listed", 0), (v or {}).get("new", 0))
                                                              for k, v in list(sc.items())[:12]), LIVE_T))
    return L


SECTIONS = (_first_cash, _opportunities, _conversations, _assignments, _work, _payments, _money, _revenue, _problems, _resolved, _lessons, _human,
            _net, _auto, _deploys)


def build(day=None):
    day = day or time.strftime("%Y-%m-%d", time.gmtime())
    try:
        n = (time.mktime(time.strptime(day, "%Y-%m-%d")) - time.mktime(time.strptime(START, "%Y-%m-%d"))) / 86400
        dn = "day %d of %d" % (int(round(n)) + 1, DAYS)
    except Exception:
        dn = "?"
    final = day < time.strftime("%Y-%m-%d", time.gmtime())
    L = ["# Kino 7-day trial - %s (%s)" % (day, dn), "",
         "%s. Written %s UTC by kino_trial.py, read-only from Kino's live stores." % (
             "Final (the day is over)" if final else "So far today", time.strftime("%Y-%m-%d %H:%M", time.gmtime())),
         "Tags: [mechanism] the code can do it | [test] offline test only | [live] real, no money involved | "
         "[commercial] real customer / agreement / money, with evidence.", ""]
    try:
        _ep = epoch_of(day)
        if _ep:
            L[-1:-1] = ["EPOCH: results from %s %s UTC on come after \"%s\" (deploy %s) - compare with care across it." % (
                _day_of(_ep["t"]), _hm(_ep["t"]), _cut(_ep["capability"], 80), _ep["commit"][:8])]
    except Exception:
        pass
    for f in SECTIONS:
        try:
            L += f(day)
        except Exception as e:
            L += ["## %s" % f.__name__.strip("_"), "", "- section failed to read: %s %s" % (_cut(e, 120), MECH)]
        L.append("")
    return "\n".join(L)


def readme():
    L = ["# Kino 7-day trial", "", "Start date: %s (UTC). Length: %d days. One report per day: YYYY-MM-DD.md, written by "
         "live/robots/kino_trial.py (python kino_trial.py report [day])." % (START, DAYS), "",
         "Honesty tags on every claim: [mechanism] implemented mechanism, [test] offline test, [live] live demo, "
         "[commercial] genuine commercial outcome.", "", "## Acceptance criteria", "",
         "| # | Criterion | Status | Where the evidence will be |", "|---|---|---|---|"]
    for i, (c, w) in enumerate(CRITERIA, 1):
        L.append("| %d | %s | not yet | %s |" % (i, c, w))
    L += ["", "Human interventions are logged in live/robots/kino_interventions.jsonl (not in git) and counted per day in each report."]
    return "\n".join(L) + "\n"


def write(day=None):
    day = day or time.strftime("%Y-%m-%d", time.gmtime())
    os.makedirs(OUT, exist_ok=True)
    rp = os.path.join(OUT, "README.md")
    if not os.path.exists(rp):
        with io.open(rp, "w", encoding="utf-8", newline="\n") as f:
            f.write(readme())
    txt = build(day)
    p = os.path.join(OUT, day + ".md")
    with io.open(p + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write(txt)
    os.replace(p + ".tmp", p)
    return p, txt


def maybe_daily(now=None):
    """yesterday's report finished once (it says 'Final'), today's refreshed - called every few hours by loop()"""
    now = now or time.time()
    y = time.strftime("%Y-%m-%d", time.gmtime(now - 86400))
    done = []
    if y >= START:
        p = os.path.join(OUT, y + ".md")
        try:
            final = io.open(p, encoding="utf-8").read(600).find("Final (the day is over)") >= 0
        except Exception:
            final = False
        if not final:
            done.append(write(y)[0])
            publish(y)
    try:
        watch_tick(now)
    except Exception as e:
        _tlog("WATCH failed %s" % str(e)[:200])
    td = time.strftime("%Y-%m-%d", time.gmtime(now))
    done.append(write(td)[0])
    publish(td)                                # review #6: to the private Bridge repo; a failure is logged, never raised
    return done


def loop(every_h=6, first_delay=240):            # 12-09: 1200 s never elapsed between restarts - the report never auto-published
    import kino_state as KS, threading
    try:
        note_boot()                            # review #5/#7: this process started (restarts, unlogged deploys)
    except Exception as e:
        _tlog("BOOT note failed %s" % str(e)[:200])
    threading.Thread(target=lambda: KS.periodic("trial_watch", 900, watch_tick, lane="operations", first_delay=120),
                     daemon=True, name="kino-trial-watch").start()
    KS.periodic("trial_report", every_h * 3600, maybe_daily, lane="operations", first_delay=first_delay)


def _arg(a, k):
    return a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else None


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else "report"
    if cmd == "report":
        p, txt = write(a[1] if len(a) > 1 else None)
        print(txt)
        print("written", p)
    elif cmd == "intervene":
        print(json.dumps(intervene(_arg(a, "--who"), _arg(a, "--what"), _arg(a, "--why"), _arg(a, "--could_equip")),
                         ensure_ascii=False))
    elif cmd == "deploy":
        print(json.dumps(deploy(_arg(a, "--commit"), _arg(a, "--capability"), _arg(a, "--reason"), _arg(a, "--expected"),
                                epoch="--epoch" in a, intervention=_arg(a, "--human") or ""), ensure_ascii=False))
    elif cmd == "measured":
        print(json.dumps(measured(_arg(a, "--commit"), _arg(a, "--result")), ensure_ascii=False))
    elif cmd == "publish":
        print(publish(a[1] if len(a) > 1 else time.strftime("%Y-%m-%d", time.gmtime())))
    elif cmd == "readme":
        os.makedirs(OUT, exist_ok=True)
        with io.open(os.path.join(OUT, "README.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write(readme())
        print("written", os.path.join(OUT, "README.md"))
    else:
        print(__doc__)
