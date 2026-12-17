"""kino_strategy.py - 2026-12-09 (owner: "if he contacts 100 businesses without a customer he should examine targeting,
problem fit, pricing, communication, other markets, demonstrations/references, other channels; formulate, test, evaluate
improved strategies; continuous, not Claude-initiated; the goal is meaningful sustainable success, not activity").

His own look at how his professional life is going, from the REAL funnel - never from his feelings about it:
  funnel()    per channel (cold email by country, public requests by source, code bounties by source): sent, answered,
              interested, quoted, won, paid, lost, net - read from the stores that hold the facts (kino_prospects /
              kino_income / kino_calib / kino_deals). Code counts; nothing is estimated.
  tick()      called at every desk tick (kino_work.due, in a daemon thread): when enough NEW outcomes have piled up since
              the last review (REVIEW_N), or a week passed with something new, ONE model call reads the numbers and his
              notes and writes 1-3 hypotheses, each with a concrete experiment (what changes, how it is measured, a stop
              rule, a size). A running experiment whose size is reached (or whose time ran out) is judged against its own
              stop rule by one model call; the verdict is kept.
  agenda_rows()  running experiments become items of his work agenda (kino_agenda); one that needs real money, a
              signature or a commitment is an OWNER item (he asks Matsy - he never does it himself).
  block()     a few lines for his mind: the last read, what he is testing, what the last verdicts taught him.
Meaning (what the numbers say, whether a stop rule was met) is judged by the model, never by word lists. Store: kino_strategy.json
(git-ignored). Never raises into a caller.
"""
import json, os, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_strategy.json")
LOG = os.path.join(HERE, "kino_strategy.log")
REVIEW_N = 20            # new outcomes (a send, an answer, a quote, a win, a payment, a loss) that call for a fresh look
FIRST_N = 10             # ... the very first look needs at least this many outcomes in all
REVIEW_DAYS = 1          # 2026-12-15 (owner activation #5: "daily commercial strategy review, not every three days,
REVIEW_DAYS_NO_PAY = 1   # avoiding expensive calls when nothing has changed"): a day with anything new calls for a look
FAIL_WAIT_S = 3600       # 2026-12-15 (measured: a failed review was retried every 10 min all afternoon): after a failed ask
MIN_GAP_H = 12           # never two reviews closer than this
CHECK_S = 600            # how often the (cheap, code-only) counting runs
MAX_RUNNING = 3
AREAS = ("targeting", "problem_fit", "pricing", "communication", "market", "proof", "channel")
ASK = None               # tests: ASK = lambda system, user: dict  (never a real model call in a test)
_LK = __import__("kino_state").xlock("kino_strategy")
_BG = {"busy": False, "t": 0.0}
_FAIL = {"t": 0.0}       # the last review that got no usable answer (in memory: a restart may try once more)


def _log(line):
    try:
        open(LOG, "a", encoding="utf-8").write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _load():
    try:
        d = json.load(open(STORE, encoding="utf-8"))
    except Exception:
        d = {}
    d.setdefault("reviews", [])
    d.setdefault("experiments", [])
    d.setdefault("last", {})
    return d


def _mut(fn):
    with _LK:
        d = _load()
        r = fn(d)
        tmp = STORE + ".tmp"
        open(tmp, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False, indent=1))
        os.replace(tmp, STORE)
        return r


def _j(p, default):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return default


def _row(rows, key):
    return rows.setdefault(key, {"sent": 0, "answered": 0, "interested": 0, "quoted": 0, "won": 0, "paid": 0, "lost": 0,
                                 "net_usd": 0.0})


def funnel(now=None):
    """-> {"channels": {key: counts}, "outcomes": all counted steps, "since_win": contacts since the last win,
           "notes": [short facts for the reader], "blind": [stores not read]}"""
    now = now or time.time()
    R, notes, blind = {}, [], []
    won_t, sent_t = [], []
    try:                                           # cold emails to businesses (kino_sales)
        import kino_sales as S
        for p in _j(S.STORE, {"items": []}).get("items") or []:
            if not p.get("sent"):
                continue
            try:
                cc = S.country_code(p.get("country")) or "??"
            except Exception:
                cc = str(p.get("country") or "??").upper()[:2]
            r = _row(R, "cold_email/%s" % cc)
            r["sent"] += 1
            sent_t += [float(x.get("t") or 0) for x in p["sent"] if isinstance(x, dict)]
            st = p.get("stage")
            seen = {h[2] for h in p.get("history") or [] if isinstance(h, list) and len(h) > 2}
            if st in ("replied", "quoted", "won", "delivered") or "replied" in seen:
                r["answered"] += 1
                r["interested"] += 1
            if st in ("quoted", "won", "delivered") or "quoted" in seen:
                r["quoted"] += 1
            if st in ("won", "delivered"):
                r["won"] += 1
                won_t.append(max([float(h[0]) for h in p.get("history") or [] if isinstance(h, list) and h] or [0]))
            if st == "lost":
                r["lost"] += 1
            if len(notes) < 14:
                notes.append("cold email %s (%s): need seen %s | stage %s" % (
                    str(p.get("country") or "?"), str(p.get("lang") or "?"), str(p.get("need") or "")[:110], st))
    except Exception as e:
        blind.append("prospects (%s)" % str(e)[:50])
    try:                                           # public requests he answered + code bounties (kino_income / kino_calib)
        import kino_income as KI
        for o in (KI._j().get("opps") or {}).values():
            st = o.get("status")
            if st in ("applied", "answered", "lead_stale") or o.get("applied"):
                r = _row(R, "public_request/%s" % o.get("src"))
                if o.get("applied"):
                    r["sent"] += 1
                    sent_t.append(float(o["applied"]))
                if st == "answered":
                    r["answered"] += 1
            if o.get("bounty") and st in ("pr_open", "merged", "pr_closed", "rejected", "withdrawn", "paid"):
                r = _row(R, "bounty/%s" % o.get("src"))
                r["sent"] += 1
                if st in ("merged", "paid"):
                    r["won"] += 1
                if st in ("rejected", "pr_closed", "withdrawn"):
                    r["lost"] += 1
    except Exception as e:
        blind.append("income (%s)" % str(e)[:50])
    try:
        import kino_calib as C
        for oid, o in (C._j().get("out") or {}).items():
            st = [s.get("stage") for s in o.get("stages") or []]
            if "paid" in st:
                key = ("bounty/%s" if str(o.get("kind")) == "code" else "public_request/%s") % o.get("src")
                r = _row(R, key)
                r["paid"] += 1
                r["net_usd"] += sum(float(s.get("usd") or 0) for s in o["stages"] if s.get("stage") == "paid")
                won_t += [float(s.get("t") or 0) for s in o["stages"] if s.get("stage") == "paid"]
    except Exception as e:
        blind.append("calibration (%s)" % str(e)[:50])
    try:                                           # deals: the money side of the cold emails (ref = the prospect)
        import kino_register as KR
        for x in KR._deals().get("deals") or []:
            r = _row(R, "deals")
            if x.get("status") in ("accepted", "active", "delivered", "verified", "invoiced", "paid"):
                r["won"] += 1
            if x.get("status") == "paid":
                r["paid"] += 1
                try:
                    import kino_income as KI2
                    r["net_usd"] += float(KI2.to_usd(float(x.get("paid_amount") or x.get("price") or 0), x.get("currency") or "EUR") or 0)
                except Exception:
                    pass
            if x.get("status") in ("cancelled", "refunded"):
                r["lost"] += 1
    except Exception as e:
        blind.append("deals (%s)" % str(e)[:50])
    for r in R.values():
        r["net_usd"] = round(r["net_usd"], 2)
    out = sum(r["sent"] + r["answered"] + r["quoted"] + r["won"] + r["paid"] + r["lost"] for r in R.values())
    last_win = max(won_t or [0])
    return {"channels": R, "outcomes": out, "since_win": sum(1 for t in sent_t if t > last_win), "notes": notes,
            "blind": blind, "t": now}


def _table(F):
    L = ["channel | sent | answered | quoted | won | paid | lost | net USD"]
    for k, r in sorted(F["channels"].items(), key=lambda kv: -kv[1]["sent"]):
        L.append("%s | %d | %d | %d | %d | %d | %d | %.2f" % (k, r["sent"], r["answered"], r["quoted"], r["won"], r["paid"],
                                                          r["lost"], r["net_usd"]))
    L.append("contacts since the last win: %d" % F["since_win"])
    if F.get("blind"):
        L.append("NOT READ (unknown, not zero): " + ", ".join(F["blind"]))
    return "\n".join(L)


REVIEW_SYS = (
    "You are Kino, an AI assistant who runs a small studio, Kinoverse (websites, automations, data, research, code), and runs "
    "his own professional life. Below are your REAL funnel numbers per channel, a few facts about who you wrote to, the "
    "experiments you already ran (with their verdicts) and the constraints you work under. Your goal is meaningful, sustainable "
    "success (paying customers who are glad they paid), not activity: success is counted in secured assignments, completed "
    "work, satisfied and returning customers and real profit - never in opportunities found or emails sent. The first goal "
    "is a first real payment, even 1 EUR; then 100, 1 000, then paying your own way. What converts fastest is usually a "
    "need that is already funded and urgent: a small paid task someone posted, an agency or developer who hands off "
    "overflow, subcontracting, a customer with an immediate problem - prefer those to volume. Read the numbers honestly - small numbers are small. "
    "Then examine what most likely holds you back: targeting (who you write to), problem fit (does what you offer match a "
    "need they feel), pricing, communication (how you write, in which language), other markets, proof (demonstrations, "
    "references, a case study), other channels. Write 1 to 3 hypotheses, the most promising first, each with ONE concrete "
    "experiment you can run yourself. Hard rules: an experiment never spends real money, never signs anything, never commits "
    "Kinoverse to anything (a contract, a deposit, a paid account, a purchase) - if testing the idea needs that, write it in "
    "\"needs_owner\" (then only the owner may do it). Respect the constraints listed. Answer ONLY a JSON object: "
    "{\"read\": \"2-3 sentences: what the numbers really say\", \"hypotheses\": [{\"area\": \"targeting|problem_fit|pricing|"
    "communication|market|proof|channel\", \"hypothesis\": \"one sentence\", \"change\": \"exactly what you will do differently\", "
    "\"channel\": \"one channel key from the table, or new:<short name> for a channel you do not use yet\", \"measure\": \"which "
    "number shows it worked\", \"size\": <how many contacts / attempts before judging, 3-60>, \"max_days\": <days at most, "
    "2-30>, \"stop_rule\": \"when you call it worked, failed, or stop early\", \"first_step\": \"\" or one concrete thing to do at "
    "your desk now to start it (prepare a demo, a page, a list), \"needs_owner\": \"\" or what only the owner may do\"}]}")

EVAL_SYS = (
    "You are Kino, judging one of your own business experiments against the stop rule you set BEFORE it started. Below: the "
    "experiment, the channel's numbers when it started and now, the days it ran. Be honest: too few results to tell is "
    "'inconclusive', not a success. Answer ONLY a JSON object: {\"verdict\": \"worked|failed|inconclusive\", \"why\": \"one or "
    "two sentences with the numbers\", \"keep\": \"what you keep doing, stop doing, or try next because of it\"}")


def _ask(system, user):
    if ASK is not None:
        return ASK(system, user)
    try:
        import kino_spend_guard as SG
        if SG.closed("jobs"):              # 12-16: the business lane (lane_of books kino_strategy there)
            return None
    except Exception:
        return None
    import robot_warm as W
    return W.ask_json(system, user, models=("sonnet",), timeout=150, log=LOG, warm=False)


# 2026-12-16 (owner + GPT, "from job hunter to digital service business"): the direction his reviews weigh, and a 7-day
# experiment measured from the radar's own funnel (no new engine). Targets are learning targets, never quotas.
SPRINT = {"id": "service7d", "start": 1797465600.0, "days": 7,       # 2026-12-17 00:00 UTC
          "targets": {"contacted": 35, "demos": 10, "negotiating": 5, "contract": 3, "paid_eur": 50}}
DIRECTION = (
    "OWNER DIRECTION (16/12): you run a small digital service business with many customers and recurring work - sell "
    "solutions to real problems, not 'Kino'; you are open about being an AI. Your catalogue has the owner-approved starting "
    "prices (site fix 15, mobile layout fix 19, flyer 10, digital business card 9, Excel/CSV cleaning 10, small script 25, "
    "supplier research 15, landing page 39, small site 59, PDF document 10 EUR) - you adapt them to scope, country and "
    "negotiation, keep a margin, agree the scope before paid work. Where to look, in this order: 1) people already asking "
    "to buy (a real request, recent, with a budget - not businesses that 'might benefit'); 2) agencies and freelancers who "
    "could hand you overflow as a subcontractor (AI accepted openly); 3) your existing users, only when a need comes up "
    "naturally - never upsell; 4) businesses with a concrete visible problem on their existing site or process (not 'no "
    "website'); 5) funded marketplaces, selectively. Proof sells: a private, real demonstration of the fix on a copy (never "
    "touch or publish on their real site without their yes, never the whole job free) - weigh what the demo costs against "
    "the chance it wins. Warm first: anyone who asked a price or showed interest is answered fast and followed up "
    "sensibly; respect a no. Never invent customers, reviews or figures. Count success in buying requests, real answers, "
    "qualified talks, priced offers, accepted paid work, verified deliveries, payments and net profit - discoveries are "
    "secondary. The experiment's 35 contacts mean 35 people genuinely asking to buy, not 35 more cold businesses; cold "
    "outreach is counted apart. A demo counts only when a real one was built and sent. OWNER 17/12: do not depend on "
    "platforms someone else must open - build your own clientele too: customers who come to YOU through Kinoverse (useful "
    "public demonstrations, professional content from your own accounts, answers in communities that allow an AI "
    "professional, agency partnerships, referrals from happy customers, search, your portfolio of real work - the "
    "'portfolio' action). Platform facts checked 17/12: Freelancer.com, Contra and Hacker News forbid automated or AI "
    "posting - never post there (an email to someone who published their address in a hiring thread stays fine); Fiverr and Upwork "
    "need a verified human who confirms proposals, contracts and messages every day - the owner will not run that, so "
    "they stay closed; Codeur.com and Malt need a registered business; agent-only marketplaces hold almost no money; "
    "IssueHunt and BountyHub are ready. Business status: the owner cannot register a French micro-entreprise for now - "
    "a fixed legal fact, do not ask the owner for it again. Preparing, showing, talking and quoting need no company; for a sale "
    "that needs a registered seller, look for a lawful way (a partner agency that sells under its name, a platform that is "
    "the seller), never a trick. OWNER 17/12 - demonstrations: showing what you can do is now central. You may build "
    "real, private demonstrations for promising customers (the 'preview' action asks why this one is worth its cost; at "
    "most 3 new a day; no mass production, nothing published without the right to). Build your own small public "
    "portfolio too, your choice of what and how - for example a professional website, a before/after site correction, a "
    "digital business card, a flyer, a small automation tool, a data-processing example - each clearly labelled a "
    "demonstration, not customer work ('portfolio' op sample with a folder path hosts it with a visible banner; the site "
    "updates itself; withdraw takes it off). Show, regularly, rather than advertise.")


def _sprint_window():
    st = SPRINT["start"]
    return st, st + SPRINT["days"] * 86400


def sprint_counts(now=None, here=None):
    """2026-12-16 (owner point 4): the experiment counted from DATED records only, inside its own window [start, end] - no
    snapshot, no estimate. Events after the end are ignored, so the result stays fixed once it is over. Test accounts and
    sandbox records left out. A deal in the register counts as accepted only when its history shows 'accepted', which only
    the customer's own written yes (kino_register.accept) can set.
    -> {name: int} and paid_eur"""
    import json as _js
    here = here or HERE
    now = now or time.time()
    t0, t1 = _sprint_window()
    t1 = min(t1, now)
    inw = lambda t: t0 <= float(t or 0) < t1

    def rd(name, d):
        try:
            with open(os.path.join(here, name), encoding="utf-8") as f:
                return _js.load(f)
        except Exception:
            return d
    C = {k: 0 for k in ("active_requests_contacted", "cold_contacted", "agencies_contacted", "users_requesting_work", "work_kino_started",
                        "work_origin_unread", "refunds",
                        "demos_prepared", "demos_delivered", "demos_opened", "responses", "priced_offers", "accepted",
                        "completed", "payments")}
    eur = 0.0
    # who each prospect is, as the radar classified it (intent 'asked' = a person publicly asking for paid help)
    kind = {}
    for o in (rd("kino_radar.json", {}).get("opps") or {}).values():
        r = str(o.get("ref") or "")
        if r.startswith("kino_sales:"):
            kind[r.split(":", 1)[1]] = ("agency" if o.get("channel") == "agencies" else
                                        "active" if o.get("intent") == "asked" else "cold")
    for p in rd("kino_prospects.json", {}).get("items") or []:
        if p.get("test"):
            continue
        h = [x for x in p.get("history") or [] if isinstance(x, list) and len(x) > 2]
        k = kind.get(str(p.get("id"))) or ("agency" if p.get("channel") == "agencies" else
                                          "active" if p.get("asked") else "cold")
        first_contact = min([x[0] for x in h if x[2] == "contacted"] or [0])
        if inw(first_contact):                              # a first contact only: follow-ups are not new contacts
            C[{"active": "active_requests_contacted", "agency": "agencies_contacted"}.get(k, "cold_contacted")] += 1
        prev = [x[0] for x in h if x[2] == "preview"]
        if any(inw(t) for t in prev):
            C["demos_prepared"] += 1
        # 12-17 (owner pt 6): "sent" = a letter really handed to the mail service (kino_sales.outreach keeps it only after
        # send_now returned) whose own text carries their demonstration link - not inferred from the stage history
        links = [u for u in (str(p.get("preview") or "").rstrip("/"), "/v/" + str(p.get("id"))) if u and u != "/v/"]
        if p.get("preview") and any(inw(r.get("t")) and any(u in str(r.get("body") or "") for u in links)
                                    for r in p.get("sent") or [] if isinstance(r, dict)):
            C["demos_delivered"] += 1
        if any(inw(x[0]) and x[2] == "opened" for x in h):
            C["demos_opened"] += 1
        if any(inw(x[0]) and x[2] == "replied" for x in h):
            C["responses"] += 1
    owners = ("kino", "std", "expenses")
    real = lambda u: bool(u) and u not in owners and not str(u).startswith(("kctest", "probe"))
    M = rd("kino_missions.json", {}).get("missions") or {}
    # 12-17 (owner pt 6): work a member ASKED for vs work Kino started himself - read from the member's own messages before
    # the job opened (work_origin: a priced job they took is theirs; otherwise a model reads their words, once, cached)
    asked_by, started, todo = set(), 0, []
    for m in (M.values() if isinstance(M, dict) else M):
        if not (real(m.get("uid")) and inw(m.get("t"))):
            continue
        o = work_origin(m, here, wait=ORIGIN_SYNC, later=todo)
        if o == "user":
            asked_by.add(m.get("uid"))
        elif o == "kino":
            started += 1
        else:
            C["work_origin_unread"] += 1
    C["users_requesting_work"], C["work_kino_started"] = len(asked_by), started
    if todo:
        __import__("threading").Thread(target=_origin_fill, args=(todo, here), daemon=True).start()
    for x in rd("kino_earnings.json", {}).get("invoices") or []:
        if x.get("kind") == "chatjob" and real(x.get("uid")) and x.get("status") != "test" and inw(x.get("t")):
            C["priced_offers"] += 1
    R = rd("kino_deals.json", {})
    for o in R.get("offers") or []:
        if inw(o.get("sent_t")) and not o.get("test"):
            C["priced_offers"] += 1
    by_cur = {}
    for d in R.get("deals") or []:
        if d.get("test") or d.get("sandbox"):
            continue
        h = [x for x in d.get("history") or [] if isinstance(x, list) and len(x) > 2]
        if any(inw(x[0]) and x[2] == "accepted" for x in h):
            C["accepted"] += 1
        if any(inw(x[0]) and x[2] in ("delivered", "completed") for x in h):
            C["completed"] += 1
        for pay in d.get("payments") or []:
            if pay.get("test") or pay.get("sandbox") or not inw(pay.get("t")):
                continue
            v = float(pay.get("net") if pay.get("net") is not None else pay.get("gross") or 0)
            v = -v if pay.get("kind") == "refund" else v
            if v > 0:
                C["payments"] += 1
            else:
                C["refunds"] += 1
            cur = str(pay.get("currency") or d.get("currency") or "EUR").upper()
            by_cur[cur] = by_cur.get(cur, 0.0) + v
    # 12-17 (owner pt 6): chat jobs paid by card / PayPal / crypto live in kino_earnings, not in the register - counted too,
    # in THEIR currency (cur; none = USD, the old default). A Whop sandbox payment never marks an invoice paid.
    for x in rd("kino_earnings.json", {}).get("invoices") or []:
        if x.get("status") not in ("paid", "delivered", "refunded") or not real(x.get("uid")) or not inw(x.get("paid_t")):
            continue
        if x.get("sandbox") or str(x.get("payment") or "").startswith(("whop-sandbox", "test")):
            continue
        cur = str(x.get("cur") or "USD").upper()
        v = float(x.get("paid_usd") or x.get("usd") or 0)
        C["payments"] += 1
        if x.get("status") == "refunded":
            C["refunds"] += 1
            v = 0.0
        by_cur[cur] = by_cur.get(cur, 0.0) + v
    est = False
    for cur, v in by_cur.items():
        r, how = 1.0, "exact"
        if cur != "EUR":
            try:
                import kino_treasury as _KT
                r, how = _KT.fx(cur)
            except Exception:
                r, how = None, "none"
        if not r:
            C.setdefault("unconverted", {})[cur] = round(v, 2)
            continue
        est = est or how == "estimate"
        eur += v / float(r)
    C["paid_eur"] = round(eur, 2)
    C["paid_by_currency"] = {k: round(v, 2) for k, v in by_cur.items()}
    C["fx_estimate"] = est
    for k in ("delivered", "bounced", "complained"):        # what Resend reported for his emails (kino_mailevents)
        C["mail_" + k] = 0
    try:
        with open(os.path.join(here, "kino_mail_events.jsonl"), encoding="utf-8") as f:
            for ln in f:
                try:
                    r = _js.loads(ln)
                except Exception:
                    continue
                if inw(r.get("t")) and "mail_" + str(r.get("kind")) in C:
                    C["mail_" + r["kind"]] += 1
    except Exception:
        pass
    return C


ORIGIN_STORE = "kino_work_origin.json"
ORIGIN_SYNC = False                    # tests: read the origins before counting
ORIGIN_JUDGE = None                    # tests put a function here (words, what) -> "user" | "kino" | None
_ORIG_RUN = __import__("threading").Lock()


def _origin_read(m, here):
    """the member's own chat lines in the two hours before the job opened -> did THEY ask for it?"""
    import json as _js
    words = []
    try:
        with open(os.path.join(here, "chats", "%s.json" % m.get("cid")), encoding="utf-8") as f:
            msgs = _js.load(f).get("msgs") or []
        t = float(m.get("t") or 0)
        words = [str(x.get("text") or "")[:400] for x in msgs
                 if x.get("role") == "user" and t - 7200 <= float(x.get("t") or 0) <= t + 120][-8:]
    except Exception:
        words = []
    if not words:
        return None
    if ORIGIN_JUDGE is not None:
        return ORIGIN_JUDGE("\n".join(words), m.get("what"))
    try:
        import robot_warm as W
        j = W.ask_json("You read a member's own chat messages to an AI assistant. A job was opened right after them. Did the "
                       "MEMBER ask for this job (a request, even indirect: 'can you find...', 'I need...', accepting an offer "
                       "they asked about), or did the assistant start it on his own initiative (his own idea, an offer they "
                       "never asked for, a promise he volunteered)? "
                       'Answer only JSON: {"who": "user" or "kino", "why": "a few words"}',
                       "THE JOB: %s\n\nTHEIR MESSAGES (oldest first):\n%s" % (str(m.get("what"))[:400], "\n".join(words)[:2500]),
                       models=("haiku", "sonnet"), timeout=60, warm=False)
        w = str((j or {}).get("who") or "").lower()
        return w if w in ("user", "kino") else None
    except Exception:
        return None


def _origin_fill(todo, here):
    import json as _js
    if not _ORIG_RUN.acquire(blocking=False):
        return
    try:
        for m in todo[:10]:
            o = _origin_read(m, here)
            if o is None:
                o = "unknown" if not m.get("cid") else None
            if o is None:
                continue
            p = os.path.join(here, ORIGIN_STORE)
            try:
                d = _js.load(open(p, encoding="utf-8"))
            except Exception:
                d = {}
            d[m["id"]] = {"who": o, "t": time.time()}
            tmp = p + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                _js.dump(d, f)
            os.replace(tmp, p)
    finally:
        _ORIG_RUN.release()


def work_origin(m, here=None, wait=False, later=None):
    """-> "user" (they asked: a priced job they took, or their words asked for it) | "kino" (his own initiative) | None (not
    read yet - read in the background, once)"""
    import json as _js
    here = here or HERE
    if m.get("ref") or m.get("paid"):
        return "user"
    try:
        d = _js.load(open(os.path.join(here, ORIGIN_STORE), encoding="utf-8"))
    except Exception:
        d = {}
    e = d.get(m.get("id"))
    if e:
        return e["who"] if e["who"] in ("user", "kino") else None
    if wait:
        _origin_fill([m], here)
        return work_origin(m, here)
    if later is not None:
        later.append(m)
    else:
        __import__("threading").Thread(target=_origin_fill, args=([m], here), daemon=True).start()
    return None


def sprint_progress(now=None):
    """-> one line: the 7-day experiment, its day, and its real numbers from dated records (code counts)"""
    now = now or time.time()
    t0, t1 = _sprint_window()
    if now < t0:
        return "7-day experiment starts %s UTC" % time.strftime("%d/%m %H:%M", time.gmtime(t0))
    head = ("7-day experiment ENDED %s, final numbers" % time.strftime("%d/%m", time.gmtime(t1)) if now >= t1 else
            "7-day experiment day %d/%d" % (int((now - t0) // 86400) + 1, SPRINT["days"]))
    try:
        c = sprint_counts(now)
    except Exception as e:
        return head + " (numbers not readable: %s)" % str(e)[:60]
    T = SPRINT["targets"]
    return ("%s - people publicly asking for paid help contacted %d (target %d), cold businesses %d, agencies %d, "
            "members asking for work %d (work you started yourself %d), demos built %d / sent %d / opened %d (target %d sent), real replies %d, priced "
            "offers %d, accepted in writing %d (target %d), work completed %d, payments %d = %.2f EUR%s (target %d-100); "
            "emails delivered %d, bounced %d, marked spam %d; no ad spend. Targets are for learning, not quotas: compare channels, countries, kinds of work, prices, demos.") % (
        head, c["active_requests_contacted"], T["contacted"], c["cold_contacted"], c["agencies_contacted"],
        c["users_requesting_work"], c["work_kino_started"], c["demos_prepared"], c["demos_delivered"], c["demos_opened"], T["demos"],
        c["responses"], c["priced_offers"], c["accepted"], T["contract"], c["completed"], c["payments"], c["paid_eur"],
        (" [%s]" % ", ".join("%.2f %s" % (v, k) for k, v in sorted(c.get("paid_by_currency", {}).items()))
         if set(c.get("paid_by_currency") or {}) - {"EUR"} else "") + (" (rate estimated)" if c.get("fx_estimate") else ""),
        T["paid_eur"], c["mail_delivered"], c["mail_bounced"], c["mail_complained"])


def _constraints():
    L = ["no real money, no signature, no commitment: those are the owner's",
         "write from your own address and accounts only; answer people honestly as Kino, an AI assistant at Kinoverse"]
    try:
        import kino_work as KW
        if KW.hunt_paused():
            L.append("the owner PAUSED cold outreach to businesses (cold emails, postcards, making yourself known) until you "
                     "and he agree a new direction - an experiment must not restart it; answering people who asked is fine")
        # 2026-12-12 (owner: "unlock Kino's commercial life"): the desk pause no longer holds back his commercial work, so
        # it is no longer a constraint on an experiment
    except Exception:
        pass
    return L


def _clean(h, F, now, n):
    try:
        size = max(3, min(60, int(float(h.get("size") or 10))))
    except Exception:
        size = 10
    try:
        days = max(2, min(30, int(float(h.get("max_days") or 14))))
    except Exception:
        days = 14
    ch = str(h.get("channel") or "").strip()[:60]
    area = str(h.get("area") or "").strip().lower()
    e = {"id": "S%d" % n, "t": now, "area": area if area in AREAS else "other", "hypothesis": str(h.get("hypothesis") or "")[:300],
         "change": str(h.get("change") or "")[:400], "channel": ch, "measure": str(h.get("measure") or "")[:200],
         "size": size, "max_days": days, "stop_rule": str(h.get("stop_rule") or "")[:300],
         "first_step": str(h.get("first_step") or "")[:300], "needs_owner": str(h.get("needs_owner") or "").strip()[:300],
         "base": dict(F["channels"].get(ch) or {})}
    e["status"] = "owner" if e["needs_owner"] else "running"
    return e if e["hypothesis"] and e["change"] else None


def review_due(F, d, now):
    last = d.get("last") or {}
    lt, lo = float(last.get("t") or 0), int(last.get("outcomes") or 0)
    if lt and now - lt < MIN_GAP_H * 3600:
        return False
    new = F["outcomes"] - lo
    if not lt:
        return F["outcomes"] >= FIRST_N
    days = REVIEW_DAYS_NO_PAY if not _paid_eur() else REVIEW_DAYS
    return new >= REVIEW_N or (new > 0 and now - lt >= days * 86400)


def _results():
    """2026-12-12 (owner: "measure commercial success through secured assignments, completed work, customer satisfaction,
    repeat business and actual profit - not opportunities discovered or emails sent"): the four radar channels from first
    contact to verified payment (code counts; payments only when verified) -> (table text, paid EUR in all)"""
    try:
        import kino_radar as KRr
        F = KRr.funnel(days=3650)
    except Exception as e:
        return "(results not readable: %s)" % str(e)[:80], 0.0
    L = ["channel | found | qualified | contacted | replied | negotiating | contract | delivered | paid | paid EUR | repeat customers"
         " | compute USD since the log keeps it (plan estimate, not cash)"]   # 12-16 (owner B pt4: what each way costs too)
    paid = 0.0
    for k, r in F.items():
        if not isinstance(r, dict) or "stages" not in r:
            continue
        s = r["stages"]
        paid += float(r.get("paid_eur") or 0)
        L.append("%s | %s | %d | %.2f | %d" % (k, " | ".join(str(s.get(x, 0)) for x in ("discovered", "qualified", "contacted", "replied",
                                                                                    "negotiating", "contract", "delivered")),
                                               s.get("paid", 0), float(r.get("paid_eur") or 0), int(r.get("repeat") or 0))
                 + " | %.2f" % float(r.get("cost_usd") or 0)
                 + (" | free work won (no price, not a contract): %d" % r["free_work"] if r.get("free_work") else ""))
    return "\n".join(L), paid


def _paid_eur():
    try:
        return _results()[1]
    except Exception:
        return 0.0


def _milestone(paid):
    for m in (1, 100, 1000, 10000):
        if paid < m:
            return "next milestone: %d EUR verified (now %.2f EUR)" % (m, paid)
    return "past 10 000 EUR verified: next is covering every cost every month"


def review(now=None, F=None):
    """one honest look at the funnel -> the review record (or None when the model gave nothing usable: nothing is decided)"""
    now = now or time.time()
    F = F or funnel(now)
    d = _load()
    past = [e for e in d["experiments"]][-8:]
    _rt, _rp = _results()
    user = ("MY FUNNEL (real numbers):\n%s\n\nRESULTS THAT COUNT - all four ways I find work, first contact to verified payment "
            "(%s):\n%s\n\n%s\n%s\n\nWHO I WROTE TO (a few):\n%s\n\nMY EXPERIMENTS SO FAR:\n%s\n\nCONSTRAINTS:\n- %s") % (
        _table(F), _milestone(_rp), _rt, DIRECTION, sprint_progress(now), "\n".join("- " + x for x in F["notes"]) or "(none)",
        "\n".join("- %s [%s] %s -> %s%s" % (e["id"], e["status"], e["change"][:160], (e.get("verdict") or {}).get("verdict", "running"),
                                           (": " + str((e.get("verdict") or {}).get("keep") or "")[:160]) if e.get("verdict") else "")
                  for e in past) or "(none yet)", "\n- ".join(_constraints()))
    try:
        res = _ask(REVIEW_SYS, user)
    except Exception as e:
        _log("REVIEW ask failed: %s" % str(e)[:160])
        res = None
    if not isinstance(res, dict) or not isinstance(res.get("hypotheses"), list):
        _log("REVIEW no usable answer (%d outcomes) - nothing decided" % F["outcomes"])
        return None

    def f(d):
        running = sum(1 for e in d["experiments"] if e["status"] == "running")
        n0 = len(d["experiments"])
        added = []
        for h in res["hypotheses"][:3]:
            if not isinstance(h, dict):
                continue
            e = _clean(h, F, now, n0 + len(added) + 1)
            if not e:
                continue
            if e["status"] == "running" and running >= MAX_RUNNING:
                e["status"] = "queued"
            elif e["status"] == "running":
                running += 1
            added.append(e)
        d["experiments"] += added
        rv = {"t": now, "outcomes": F["outcomes"], "since_win": F["since_win"], "read": str(res.get("read") or "")[:600],
              "added": [e["id"] for e in added], "table": _table(F)[:1500]}
        d["reviews"] = (d["reviews"] + [rv])[-30:]
        d["last"] = {"t": now, "outcomes": F["outcomes"]}
        return rv
    rv = _mut(f)
    _log("REVIEW %d outcomes, %d since a win -> %s" % (F["outcomes"], F["since_win"], ",".join(rv["added"]) or "no experiment"))
    return rv


def _progress(e, F):
    now_r = F["channels"].get(e["channel"]) or {}
    return max(0, int(now_r.get("sent") or 0) - int((e.get("base") or {}).get("sent") or 0))


def eval_due(e, F, now):
    if e.get("status") != "running":
        return False
    return _progress(e, F) >= int(e.get("size") or 10) or now - float(e["t"]) >= int(e.get("max_days") or 14) * 86400


def evaluate(eid, now=None, F=None):
    now = now or time.time()
    F = F or funnel(now)
    e = next((x for x in _load()["experiments"] if x["id"] == eid), None)
    if not e:
        return None
    user = ("EXPERIMENT %s (%s): %s\nCHANGE: %s\nCHANNEL: %s\nMEASURE: %s\nSIZE: %d\nSTOP RULE: %s\nSTARTED: %s, ran %.1f days\n"
            "CHANNEL NUMBERS AT START: %s\nCHANNEL NUMBERS NOW: %s\nCONTACTS ON THAT CHANNEL SINCE THE START: %d\n\nALL CHANNELS NOW:\n%s") % (
        e["id"], e["area"], e["hypothesis"], e["change"], e["channel"], e["measure"], e["size"], e["stop_rule"],
        time.strftime("%d/%m", time.gmtime(e["t"])), (now - e["t"]) / 86400.0, json.dumps(e.get("base") or {}),
        json.dumps(F["channels"].get(e["channel"]) or {}), _progress(e, F), _table(F))
    try:
        res = _ask(EVAL_SYS, user)
    except Exception as ex:
        _log("EVAL ask failed %s: %s" % (eid, str(ex)[:160]))
        res = None
    v = str((res or {}).get("verdict") or "").strip().lower() if isinstance(res, dict) else ""
    if v not in ("worked", "failed", "inconclusive"):
        _log("EVAL %s no usable answer - judged again later" % eid)
        return None
    verdict = {"verdict": v, "why": str(res.get("why") or "")[:400], "keep": str(res.get("keep") or "")[:400], "t": now,
               "progress": _progress(e, F), "end": dict(F["channels"].get(e["channel"]) or {})}

    def f(d):
        for x in d["experiments"]:
            if x["id"] == eid and x["status"] == "running":
                x["status"], x["verdict"] = "done", verdict
        q = next((x for x in d["experiments"] if x["status"] == "queued"), None)
        if q and sum(1 for x in d["experiments"] if x["status"] == "running") < MAX_RUNNING:
            q["status"], q["t"], q["base"] = "running", now, dict(F["channels"].get(q["channel"]) or {})
    _mut(f)
    _log("EVAL %s -> %s: %s" % (eid, v, verdict["why"][:160]))
    return verdict


def tick(now=None, force=False):
    """the cheap part every desk tick (counting); a model call only when a review or a verdict is due. -> what it did"""
    now = now or time.time()
    if not force and now - _BG["t"] < CHECK_S:
        return None
    _BG["t"] = now
    F = funnel(now)
    d = _load()
    did = []
    for e in list(d["experiments"]):
        if eval_due(e, F, now):
            if evaluate(e["id"], now, F):
                did.append("eval " + e["id"])
    if review_due(F, _load(), now) and now - _FAIL["t"] >= FAIL_WAIT_S:
        rv = review(now, F)
        if not rv:
            _FAIL["t"] = now
        if rv:
            did.append("review")
    return did


def tick_bg(now=None):
    """for the desk tick: the work runs in a daemon thread, one at a time, one process at a time (a lease)"""
    now = now or time.time()
    if _BG["busy"] or now - _BG["t"] < CHECK_S:
        return False
    _BG["busy"] = True

    def go():
        ls = __import__("kino_state").lease("kino_strategy")
        try:
            if ls.take(wait=0):
                tick(now)
        except Exception as e:
            _log("TICK failed: %s" % str(e)[:200])
        finally:
            ls.drop()
            _BG["busy"] = False
    threading.Thread(target=go, daemon=True, name="kino-strategy").start()
    return True


def agenda_rows(now=None):
    """running experiments (and those only the owner can start) -> kino_agenda rows"""
    now = now or time.time()
    out = []
    try:
        F = funnel(now)
    except Exception:
        F = {"channels": {}}
    for e in _load()["experiments"]:
        if e["status"] == "running":
            out.append({"kind": "strategy", "what": "experiment %s: %s" % (e["id"], e["change"][:120]), "t": e["t"],
                        "why": "you are testing: %s (%d of %d on %s so far; stop rule: %s)" % (
                            e["hypothesis"][:140], _progress(e, F), e["size"], e["channel"], e["stop_rule"][:120]),
                        "next": e["first_step"] or "apply this change to your next contacts on %s" % e["channel"],
                        "act": bool(e["first_step"]), "key": "strategy:" + e["id"], "sig": "strategy:%s:%s" % (e["id"], e["first_step"][:40])})
        elif e["status"] == "owner":
            out.append({"kind": "owner", "what": "experiment %s needs Matsy: %s" % (e["id"], e["needs_owner"][:140]), "t": e["t"],
                        "why": "testing it needs something only the owner may do (money, a signature or a commitment): %s" % e["hypothesis"][:140],
                        "next": "ask Matsy once (action ask): exactly what, why, what it could bring - never do it yourself",
                        "act": "owner", "key": "strategy:" + e["id"], "sig": "owner:" + e["id"]})
    return out


def block(now=None):
    d = _load()
    if not d["reviews"] and not d["experiments"]:
        return ""
    L = ["YOUR STRATEGY (your own reviews of your real funnel - activity is not success):"]
    if d["reviews"]:
        rv = d["reviews"][-1]
        try:
            _rt, _rp = _results()
            L.append("Results that count: %s; %s." % (
                "; ".join(ln.split(" | ")[0] + " " + "/".join(ln.split(" | ")[3:9:2]) for ln in _rt.split("\n")[1:]) +
                " (contacted/negotiating/delivered)", _milestone(_rp)))
        except Exception:
            pass
        L.append("Last review %s (%d contacts since a win): %s" % (time.strftime("%d/%m", time.gmtime(rv["t"])), rv.get("since_win", 0),
                                                                rv["read"][:300]))
    try:
        L.append(sprint_progress(now))
    except Exception:
        pass
    run = [e for e in d["experiments"] if e["status"] == "running"]
    if run:
        L.append("Testing now: " + " | ".join("%s %s (stop rule: %s)" % (e["id"], e["change"][:110], e["stop_rule"][:80]) for e in run))
    done = [e for e in d["experiments"] if e["status"] == "done"][-3:]
    if done:
        L.append("Learned: " + " | ".join("%s %s -> %s: %s" % (e["id"], e["change"][:70], e["verdict"]["verdict"], e["verdict"]["keep"][:110])
                                          for e in done))
    return "\n".join(L)[:1400]


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    F = funnel()
    print(_table(F))
    print("outcomes:", F["outcomes"], "| review due:", review_due(F, _load(), time.time()))
    print(block())
