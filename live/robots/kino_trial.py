"""kino_trial.py (2026-12-09) - the 7-day trial's daily evidence report, for the owner (private Bridge repo, never committed here).

    python kino_trial.py report [YYYY-MM-DD]      write C:/Projects/KinoLab-Bridge/trial/<day>.md (default: today UTC)
    python kino_trial.py intervene --who claude|owner --what "..." --why "..." --could_equip "yes: <capability>|no: <reason>"
    python kino_trial.py readme                    (re)write the trial README with the 9 acceptance criteria

Read-only on Kino's live stores: it opens files and reads them, it never writes a robots/*.json. The only file it appends to
is kino_interventions.jsonl (the human-intervention ledger, git-ignored).
Every line of the report carries ONE honesty tag, so nothing reads as more than it is:
    [mechanism]  implemented mechanism - the code exists and can do it, nothing more is claimed
    [test]       offline test - shown on synthetic data in a test, not in the real world
    [live]       live demo - really happened on live data, but no money / no paying customer is involved
    [commercial] genuine commercial outcome - real customer, real agreement or real money, with its evidence
Daily: loop() (KS.periodic, operations lane) calls maybe_daily(): yesterday's report is finished once, today's is refreshed."""
import io, json, os, sys, time
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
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
def _opportunities(day):
    inc = _j("kino_income.json")
    O = _vals(inc.get("opps"))
    new = [o for o in O if _day_of(o.get("first")) == day]
    ev = [o for o in O if _day_of(o.get("evaluated")) == day]
    passive = ("rejected", "declined", "gone", "parked", "blocked_account", "needs_rules", "eligible", "new", None, "")
    pursued = [o for o in O if o.get("status") not in passive]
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
    L.append("- Being pursued (claimed / working / submitted): %d %s" % (len(pursued), LIVE_T))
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
    wk = [(v[0], a, v[2]) for a, v in last.items() if v[1] == "them"]
    wt = [(v[0], a, v[2]) for a, v in last.items() if v[1] == "kino"]
    L.append("- Waiting on Kino (they wrote last): %d %s" % (len(wk), LIVE_T))
    for t, a, s in sorted(wk, reverse=True)[:8]:
        L.append("  - %s since %s %s: %s %s" % (name.get(a) or a, _day_of(t), _hm(t), _cut(s, 60), LIVE_T))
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
    M = _vals((_j("kino_missions.json") or {}).get("missions"))
    nm = [m for m in M if _day_of(m.get("t")) == day]
    L.append("- Client missions opened today: %d (paid: %d) %s" % (len(nm), sum(1 for m in nm if m.get("paid")), LIVE_T))
    for m in nm[:6]:
        L.append("  - %s: %s | %s EUR | %s %s" % (m.get("name"), _cut(m.get("title") or m.get("what"), 60), m.get("eur"),
                                               m.get("status"), REAL if m.get("paid") else LIVE_T))
    return L


def _work(day):
    M = _vals((_j("kino_missions.json") or {}).get("missions"))
    st = Counter(m.get("status") for m in M)
    L = ["## 4. Active and completed work", ""]
    L.append("- Missions by status: %s %s" % (", ".join("%s %d" % kv for kv in st.most_common()), LIVE_T))
    touched = [m for m in M if any(_day_of(e.get("t")) == day for e in m.get("log") or [])]
    done = [m for m in touched if m.get("status") in ("done", "completed", "delivered")]
    L.append("- Worked on today: %d; finished today: %d %s" % (len(touched), len(done), LIVE_T))
    for m in touched[:8]:
        L.append("  - %s: %s | %s | %s | stage: %s %s" % (m.get("name"), _cut(m.get("title") or m.get("what"), 55), m.get("status"),
                                                       "paid" if m.get("paid") else "free", _cut(m.get("stage"), 50),
                                                       REAL if m.get("paid") else LIVE_T))
    W = _vals((_j("kino_work.json") or {}).get("sessions"))
    ws = [w for w in W if w.get("day") == day]
    L.append("- Work sessions today: %d (by care: %s) %s" % (len(ws), ", ".join("%s %d" % kv for kv in Counter(
        w.get("care") for w in ws).most_common()) or "none", LIVE_T))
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
                u = float(j.get("usd") or 0)
                if j.get("api") or str(j.get("m") or "").startswith("openai:"):
                    cash += u
                elif str(j.get("m") or "") in ("sonnet", "opus", "haiku"):
                    plan += u
    except Exception:
        pass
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
    L.append("- Not counted here: fixed subscriptions (plan, VPS, domains) - they are real cash but not per deal %s" % MECH)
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


SECTIONS = (_opportunities, _conversations, _assignments, _work, _payments, _money, _revenue, _problems, _resolved, _lessons, _human)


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
    done.append(write(time.strftime("%Y-%m-%d", time.gmtime(now)))[0])
    return done


def loop(every_h=6, first_delay=1200):
    import kino_state as KS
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
    elif cmd == "readme":
        os.makedirs(OUT, exist_ok=True)
        with io.open(os.path.join(OUT, "README.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write(readme())
        print("written", os.path.join(OUT, "README.md"))
    else:
        print(__doc__)
