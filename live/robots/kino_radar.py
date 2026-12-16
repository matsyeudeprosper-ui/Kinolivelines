"""
kino_radar.py (2026-12-07, roadmap 2.3 "Opportunity Radar"). ONE reservoir over the engines that already find work - it
does not replace them and does not contact anyone.

  feeders  : kino_income (funded tasks), kino_growth (a member's business leads), kino_sales (studio prospects) are read
             as they are; one new feeder looks for people who openly ASK for help (public web search, read-only), only
             when business hunting is not paused.
  record   : source, url, times, evidence, expiry, money (budget, funding, payout, fees), eligibility, may-contact + why,
             intent (asked / inferred / noise / fraud), chance, cost, minutes, expected net, uncertainty, status, next step.
  rank     : expected net = chance x net - cost to pursue. Chance is learned per source and per division from real outcomes
             (wins+1)/(tries+2); intent scales it (an inferred need is worth far less than a person asking). Never volume.
  hygiene  : dedup by key, expiry, stale when a feeder stops listing it, revalidation each sync, backoff per source.
  learn    : outcome(oid, "won"/"lost"/"rejected"/"completed"/"refunded", net) -> source and division quality.
  safety   : contact is never done here. may_contact says yes only when the source engine says yes, nobody opted out,
             hunting is not paused and the record is not a test account's. Paid entry / deposit = suspicious.

Store: kino_radar.json  {opps, sources, stats, outcomes, runs}
"""
import hashlib
import json
import math
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_radar.json")
LOG = os.path.join(HERE, "kino_radar.log")
HUNT_PAUSE = os.path.join(HERE, "BUSINESS_HUNT_PAUSED.flag")
TEST_UIDS = tuple("kctest99%d" % i for i in range(1, 8))
DIVISIONS = {
    "funded_work": "immediate funded work (money already escrowed or posted)",
    "asked_help": "a person or business openly asking for help",
    "business_problem": "a real problem a business has (seen, not guessed)",
    "partnership": "partnership or subcontracting",
    "product_demand": "demand for a product Kino could make",
    "emerging": "an emerging market or new platform",
    "customer": "an opportunity of a consenting existing customer",
}
INTENT_WEIGHT = {"asked": 1.0, "inferred": 0.25, "noise": 0.0, "fraud": 0.0}
CLOSED = ("won", "lost", "rejected", "completed", "refunded", "expired", "stale", "gone")
PURSUE_MIN = {"funded_work": 10, "asked_help": 15, "business_problem": 30, "partnership": 45, "product_demand": 60,
              "emerging": 30, "customer": 20}           # minutes of Kino's time to qualify + reach out, before the work
COST_PER_MIN = 0.02
# honest starting odds before any real outcome (pseudo wins, pseudo losses): an open bounty is a contest most entrants lose;
# a person who asked is far likelier; a guessed need almost never converts. Real outcomes move these quickly.
PRIOR = {"funded_work": (1, 19), "asked_help": (1, 9), "business_problem": (1, 29), "partnership": (1, 9),
         "product_demand": (1, 19), "emerging": (1, 19), "customer": (1, 4)}
STALE_S = 3 * 86400


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _st():
    return {"opps": {}, "sources": {}, "stats": {}, "outcomes": [], "runs": []}


def _j():
    try:
        d = json.load(open(STORE, encoding="utf-8"))
        for k, v in _st().items():
            d.setdefault(k, v)
        return d
    except Exception:
        return _st()


try:
    _LK = __import__("kino_state").xlock("kino_radar")
except Exception:
    import threading
    _LK = threading.RLock()


def _mut(fn):
    with _LK:
        d = _j()
        r = fn(d)
        tmp = STORE + ".tmp"
        json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
        os.replace(tmp, STORE)
        return r


def key(source, url="", text=""):
    base = (url or "").strip().lower().split("#")[0].split("?")[0].rstrip("/") or " ".join(str(text).lower().split())[:300]
    return hashlib.sha1(("%s|%s" % ("" if url else source, base)).encode("utf-8")).hexdigest()[:16]


def _ts(x):
    """ISO date / epoch / '' -> epoch or 0"""
    if not x:
        return 0.0
    try:
        return float(x)
    except Exception:
        pass
    import datetime
    try:
        return datetime.datetime.fromisoformat(str(x).replace("Z", "+00:00")).timestamp()
    except Exception:
        return 0.0


# ------------------------------------------------------------------------------------------------ feeders (read-only)
def feed_income():
    import kino_income as I
    d = I._j()
    out = []
    for o in d.get("opps", {}).values():
        st = o.get("status")
        if st not in ("eligible", "evaluated", "ready_to_apply", "blocked_account", "needs_rules", "declined", "gone"):
            continue
        acc = I.account(o.get("src", ""))
        if acc.get("status") in ("dropped", "excluded"):
            # 2026-12-12 (owner: "review the opportunities blocked by account requirements"): a platform the 12-11 audit
            # dropped (rewards only promised, wallet signatures, deposits, Stripe-only payout) is not an opportunity
            # waiting on the owner - its items close here instead of showing as "best now" with "wait: account"
            st = "declined"
        ex = (o.get("extra") or {})
        fee = float(ex.get("entry_fee") or 0)
        ev = o.get("eval") or {}
        out.append({
            "source": "income:" + str(o.get("src")), "url": o.get("url", ""), "title": o.get("title", ""),
            "division": "funded_work", "intent": "fraud" if fee > 0 else ("noise" if ev.get("looks_real") is False else "asked"),
            "evidence": "listed on %s, pay state %s" % (o.get("via") or o.get("src"), o.get("pay_state") or "?"),
            "budget": I.to_usd(o.get("amount") or 0, o.get("currency") or "USD"), "funding": o.get("pay_state") or "",
            "payout": o.get("rail") or "", "net": o.get("net"), "minutes": ev.get("minutes"),
            "feasible": ev.get("can_do"), "competition": ex.get("entries"),
            "expires": _ts(o.get("expires")), "posted": _ts(o.get("posted")) or o.get("first"),
            "eligible": st in ("eligible", "evaluated", "ready_to_apply", "blocked_account") and fee <= 0,
            "src_status": st, "contact": "apply on the platform",
            "may": acc.get("status") == "ready", "may_why": "" if acc.get("status") == "ready" else acc.get("need", ""),
            "ref": "kino_income:" + o["id"], "test": False,
            "suspicious": "entry fee %.2f" % fee if fee > 0 else "",
        })
    return out


def feed_growth():
    import kino_growth as G
    d = G._j()
    out = []
    for bid, leads in (d.get("leads") or {}).items():
        b = d["biz"].get(bid) or {}
        test = str(b.get("owner_uid") or "") in TEST_UIDS or __import__("kino_state").is_test_uid(b.get("owner_uid"))
        for lid, x in leads.items():
            ok, why = G.may_contact(bid, lid)
            out.append({
                "source": "growth:" + str(x.get("source")), "url": x.get("url", ""), "title": str(x.get("text", ""))[:120],
                "division": "customer", "intent": "asked" if x.get("kind") == "A" else "inferred",
                "evidence": x.get("evidence", ""), "budget": None, "funding": "", "payout": "", "net": None,
                "expires": 0, "posted": x.get("first_seen"), "eligible": x.get("status") not in ("lost", "opted_out"),
                "src_status": x.get("status"), "contact": "for the business %s, inside the platform" % bid,
                "may": ok and not test, "may_why": "test account" if test else why,
                "ref": "kino_growth:%s:%s" % (bid, lid), "test": test, "suspicious": "",
            })
    return out


def feed_sales():
    import kino_sales as S
    try:
        items = json.load(open(S.STORE, encoding="utf-8")).get("items") or []
    except Exception:
        items = []
    out = []
    for p in (items.values() if isinstance(items, dict) else items):
        stage = p.get("stage") or "found"
        last = max([float(h[0]) for h in p.get("history") or [] if h] + [float(p.get("t") or 0)])
        if stage in ("contacted", "opened", "followed_up") and time.time() - last > 45 * 86400:
            stage = "lost"                        # written to 45+ days ago, no reply: not a live opportunity
        em = p.get("email") or ""
        opted = bool(em) and S.opted_out(em)
        out.append({
            "source": "sales:prospects", "url": p.get("url", ""), "title": p.get("name", ""),
            "division": "business_problem", "intent": "asked" if p.get("asked") else "inferred",
            "evidence": str(p.get("need") or "")[:300], "budget": None, "funding": "", "payout": "", "net": None,
            "expires": 0, "posted": p.get("t"), "eligible": stage not in ("lost",) and not opted,
            "src_status": stage, "contact": "email" if em else "none found",
            "may": False if opted else None, "may_why": "opted out" if opted else "",
            "ref": "kino_sales:" + str(p.get("id")), "test": False, "suspicious": "",
            "channel": p.get("channel") or ("public_requests" if p.get("asked") else "direct"),
        })
    # 2026-12-16 (owner review C pt4, measured: 57 businesses have two prospect records with no web address and the same
    # name - one contacted, one a later preview - so they share one key here and the LAST row won: 53 contacted businesses
    # showed as never contacted, 76 contacted here against 130 in the trial report): one row per key, the furthest stage
    def _rank(r):
        st = str(r.get("src_status") or "")
        return (STAGES.index(_ST_STAGE[st]) if st in _ST_STAGE else STAGES.index("contacted") if st == "lost" else -1,
                st != "lost")
    best = {}
    for r in out:
        k = key(r["source"], r.get("url", ""), r.get("title", ""))
        if k not in best or _rank(r) > _rank(best[k]):
            best[k] = r
    return list(best.values())


def feed_100k():
    """12-07: Project 100K research records (search only - owner never cleared anyone: may stays False)"""
    import kino_100k as H
    out = []
    for k, it in (H._j().get("items") or {}).items():
        if it.get("research") not in ("qualified", "candidate"):
            continue
        out.append({
            "source": "100k:research", "url": it.get("site", ""), "title": "%s (%s)" % (it.get("sector") or "business", it.get("country") or "?"),
            "division": "business_problem", "intent": "inferred", "evidence": str(it.get("opportunity") or "")[:300],
            "budget": None, "funding": "", "payout": "", "net": None, "expires": 0, "posted": it.get("found_t"),
            "eligible": True, "src_status": "found", "contact": "none (research only)",
            "may": False, "may_why": "research only - nobody cleared to contact", "ref": "kino_100k:" + k, "test": False,
            "suspicious": "",
        })
    return out


FEEDERS = {"income": feed_income, "growth": feed_growth, "sales": feed_sales, "100k": feed_100k}

DEMAND_SYS = (
    "You read public search results for Kino, an AI who does digital work himself (code, websites, research, writing, "
    "translation, data, documents) and can coordinate approved human helpers for physical tasks. For EACH result decide "
    "what it really is. Answer ONLY JSON: {\"items\": [{\"i\": <index>, \"intent\": \"asked|inferred|noise|fraud\", "
    "\"division\": \"asked_help|business_problem|partnership|product_demand|emerging\", \"need\": \"one sentence: who "
    "needs what\", \"budget_usd\": <number or null, only if stated>, \"can_do\": true/false, \"minutes\": <realistic>, "
    "\"contact\": \"where a reply is allowed (the thread, a form, a platform) or none\", \"pays\": \"yes|maybe|no\"}]}. "
    "'pays' (2026-12-15, owner First Cash: identifiable customer, realistic budget): yes = they offer or clearly expect to "
    "pay a provider (a job post, a request for quotes, a budget); maybe = a business need where hiring is plausible; no = "
    "someone wanting a free answer (a Q&A or help forum question, homework, a how-to) - helpful, but not paid work. 'asked' only when a person or "
    "business explicitly asks for help or a provider; 'inferred' when you only guess a need; 'noise' for articles, ads, "
    "listings of providers, old posts; 'fraud' for upfront fees, deposits, crypto 'activation', fake jobs. A site that "
    "blocks robots, uses free hosting, has an old copyright line or old HTML is NOT a business need.")


def _brain(system, user):
    import robot_warm as W
    raw = W.ask_text(system, user, model="sonnet", timeout=120, log=LOG, warm=False) or ""
    m = re.search(r"\{.*\}", raw, re.S)
    return json.loads(m.group(0)) if m else None


def feed_demand(queries, brain=None, search=None):
    """people who openly ask for help, found by public search; queries come from the caller (his mind / learned yield)"""
    brain = brain or _brain
    if search is None:
        import kino_web
        search = kino_web.search
    rows = []
    for q in queries[:4]:
        try:
            rows += [dict(r, q=q) for r in (search(q, 8) or [])]
        except Exception as e:
            _log("DEMAND search failed %s" % type(e).__name__)
    if not rows:
        return []
    seen, uniq = set(), []
    for r in rows:
        k = key("demand", r.get("url", ""), r.get("title", ""))
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    uniq = uniq[:20]
    listing = "\n".join("%d. %s | %s | %s" % (i, r.get("title", "")[:120], r.get("url", ""), r.get("snippet", "")[:260])
                        for i, r in enumerate(uniq))
    try:
        j = brain(DEMAND_SYS, "TODAY %s\n%s" % (time.strftime("%Y-%m-%d"), listing)) or {}
    except Exception as e:
        _log("DEMAND brain failed %s" % type(e).__name__)
        return []
    out = []
    for it in j.get("items") or []:
        try:
            r = uniq[int(it.get("i"))]
        except Exception:
            continue
        intent = it.get("intent") if it.get("intent") in INTENT_WEIGHT else "noise"
        div = it.get("division") if it.get("division") in DIVISIONS else "asked_help"
        b = it.get("budget_usd")
        out.append({
            "source": "demand:web", "url": r.get("url", ""), "title": str(it.get("need") or r.get("title", ""))[:160],
            "division": div, "intent": intent, "evidence": r.get("snippet", "")[:300], "query": r.get("q"),
            "budget": float(b) if isinstance(b, (int, float)) else None, "funding": "stated" if b else "",
            "payout": "", "net": float(b) if isinstance(b, (int, float)) else None, "minutes": it.get("minutes"),
            "feasible": it.get("can_do"), "expires": time.time() + 14 * 86400, "posted": time.time(),
            "eligible": intent == "asked" and it.get("can_do") is not False and it.get("pays") != "no", "src_status": "found",
            "pays": it.get("pays") if it.get("pays") in ("yes", "maybe", "no") else None,
            "contact": it.get("contact") or "none", "may": None, "may_why": "", "ref": "", "test": False,
            "suspicious": "fraud signs" if intent == "fraud" else "",
        })
    return out


# ------------------------------------------------------------------------------------------------ channels (2026-12-11)
# Owner + ChatGPT, "Kino Global Revenue Engine": hunt where paid work is, by four channels with starting priorities that
# the results move (conversion, acquisition cost, money collected) - priorities of his attention, never an extra budget.
CHANNELS = {"public_requests": 0.45, "agencies": 0.25, "direct": 0.20, "marketplaces": 0.10}
CH_WORDS = {"public_requests": "explicit public requests for paid work", "agencies": "agency partnerships and subcontracting",
            "direct": "direct business acquisition", "marketplaces": "AI-agent marketplaces and funded bounties"}
STAGES = ("discovered", "qualified", "contacted", "replied", "negotiating", "contract", "delivered", "paid")
_ST_STAGE = {"found": "discovered", "new": "discovered", "needs_rules": "discovered", "blocked_account": "discovered",
             "eligible": "qualified", "checked": "qualified", "preview": "qualified", "qualified": "qualified",
             "contacted": "contacted", "opened": "contacted", "followed_up": "contacted", "applied": "contacted",
             "submitted": "contacted", "tried": "contacted", "replied": "replied", "enquiry": "replied",
             "quoted": "negotiating", "negotiating": "negotiating", "won": "contract", "booked": "contract",
             "accepted": "contract", "contract": "contract", "delivered": "delivered", "completed": "delivered", "paid": "paid"}
MIX_MIN_TRIES = 10            # a channel keeps its starting priority until it has this many real contacts
MIX_CLIP = (0.5, 2.0)         # results can halve or double a priority, never zero it (a floor keeps every channel looked at)
MIX_FLOOR = 0.05


def channel_of(o):
    ch = o.get("channel")
    if ch in CHANNELS:
        return ch
    if o.get("feeder") in ("income", "bounty") or o.get("division") == "funded_work":
        return "marketplaces"
    if o.get("division") == "partnership":
        return "agencies"
    if o.get("feeder") == "demand":
        return "public_requests"
    return "direct"


def stage_of(o):
    return _ST_STAGE.get(str(o.get("src_status") or ""))


_COST = {"t": 0.0, "days": 0, "by": {}}


def _cost_channel(src, job):
    job, src = str(job or ""), str(src or "")
    if job.startswith("com:") and job[4:] in CHANNELS:
        return job[4:]
    if src.startswith(("kino_income", "kino_bounty")):
        return "marketplaces"
    if src.startswith("kino_radar"):
        return "public_requests"
    if src.startswith(("kino_sales", "kino_growth", "kino_100k")):
        return "direct"
    return None


def channel_costs(days=7, now=None):
    """USD (plan-equivalent) the model calls of each channel cost over the last days; cached 10 minutes"""
    now = now or time.time()
    if now - _COST["t"] < 600 and _COST["days"] == days:
        return dict(_COST["by"])
    by = {k: 0.0 for k in CHANNELS}
    cut = now - days * 86400
    p = os.path.join(HERE, "brain_costs.jsonl")
    try:
        sz = os.path.getsize(p)
        with open(p, "rb") as f:
            f.seek(max(0, sz - 12 * 1024 * 1024))    # ~a week of lines; older ones are not needed
            for ln in f:
                if b'"kino_' not in ln and b'"com:' not in ln:
                    continue
                try:
                    r = json.loads(ln)
                except Exception:
                    continue
                if float(r.get("t") or 0) < cut:
                    continue
                ch = _cost_channel(r.get("src"), r.get("job"))
                if ch:
                    by[ch] += float(r.get("usd") or 0)
    except Exception:
        pass
    by = {k: round(v, 2) for k, v in by.items()}
    _COST.update(t=now, days=days, by=by)
    return dict(by)


def _deal_money():
    """real money collected per channel, from the register (deal payments, refunds negative); deals reach a channel through
    their prospect (ref kino_sales:<id>) or their own channel field"""
    out = {k: {"paid_eur": 0.0, "contracts": 0, "delivered": 0, "customers": {}} for k in CHANNELS}
    try:
        import kino_sales as S
        pch = {str(p.get("id")): p.get("channel") or ("public_requests" if p.get("asked") else "direct")
               for p in json.load(open(S.STORE, encoding="utf-8")).get("items") or []}
        dd = json.load(open(os.path.join(HERE, "kino_deals.json"), encoding="utf-8")).get("deals") or []
    except Exception:
        return out
    for x in dd:
        if x.get("test") or x.get("sandbox"):
            continue
        ref = str(x.get("ref") or x.get("key") or "")
        ch = x.get("channel") if x.get("channel") in CHANNELS else pch.get(ref.split(":")[-1], "direct")
        b = out[ch]
        b["contracts"] += 1
        b["delivered"] += str(x.get("status")) in ("delivered", "verified", "invoiced", "completed", "paid")
        got = 0.0
        for p in x.get("payments") or []:
            if p.get("test") or p.get("sandbox"):
                continue
            v = float(p.get("net") if p.get("net") is not None else p.get("gross") or 0)
            got += -v if p.get("kind") == "refund" else v
        b["paid_eur"] += got
        if got > 0:
            who = str(x.get("to") or x.get("name") or ref)
            b["customers"][who] = b["customers"].get(who, 0) + 1
    return out


def funnel(days=7, now=None):
    """per channel: how many opportunities reached each stage (all time), new ones in the window, cost of the window,
    real money collected, paying and returning customers, acquisition cost per paying customer"""
    now = now or time.time()
    d = _j()
    cost = channel_costs(days, now)
    money = _deal_money()
    F = {}
    for ch in CHANNELS:
        F[ch] = {"stages": {s: 0 for s in STAGES}, "new": 0, "lost": 0, "cost_usd": cost.get(ch, 0.0),
                 "paid_eur": round(money[ch]["paid_eur"], 2), "contracts_register": money[ch]["contracts"],
                 "payers": sum(1 for v in money[ch]["customers"].values() if v >= 1),
                 "repeat": sum(1 for v in money[ch]["customers"].values() if v >= 2)}
    try:                                         # 2026-12-16 (owner review B pt4, seen: his own strategy review read two FREE
        dl = json.load(open(os.path.join(HERE, "kino_deals.json"), encoding="utf-8")).get("deals") or []   # jobs as won
        priced = {str(x.get("ref") or x.get("key") or "").split(":")[-1] for x in dl     # contracts - "the nearest euro is in
                  if not (x.get("test") or x.get("sandbox"))}                        # work already won"): a contract is a
    except Exception:                                                                # deal in the register; free work won
        priced = set()                                                               # is counted apart
    for o in d["opps"].values():
        if o.get("test"):
            continue
        ch = channel_of(o)
        b = F[ch]
        i = STAGES.index(o.get("stage_max") or stage_of(o) or "discovered")
        if i >= STAGES.index("contract") and str(o.get("ref") or "").split(":")[-1] not in priced:
            i = STAGES.index("negotiating")
            b["free_work"] = b.get("free_work", 0) + 1
        for s in STAGES[:i + 1]:
            b["stages"][s] += 1
        b["new"] += float(o.get("first") or 0) >= now - days * 86400
        b["lost"] += o.get("status") in ("lost", "gone", "rejected")
    for ch, b in F.items():
        b["stages"]["contract"] = max(b["stages"]["contract"], b["contracts_register"])
        b["cac_usd"] = round(b["cost_usd"] / b["payers"], 2) if b["payers"] else None
    return F


def mix(days=14, now=None, F=None):
    """the four priorities now: the owner's starting ones, moved by results once a channel has real contacts - money and
    signed work per dollar of hunting there, relative to the other learned channels; clipped and floored"""
    F = F or funnel(days, now)
    score = {}
    for ch in CHANNELS:
        b = F[ch]
        if b["stages"]["contacted"] >= MIX_MIN_TRIES:
            val = b["paid_eur"] + 30.0 * b["stages"]["contract"] + 5.0 * b["stages"]["replied"]
            score[ch] = (val + 5.0) / (b["cost_usd"] + 5.0)
    w = dict(CHANNELS)
    if len(score) >= 2:
        mean = sum(score.values()) / len(score)
        for ch, sc in score.items():
            w[ch] = CHANNELS[ch] * min(MIX_CLIP[1], max(MIX_CLIP[0], sc / mean if mean else 1.0))
    w = {k: max(MIX_FLOOR, v) for k, v in w.items()}
    t = sum(w.values())
    return {k: round(v / t, 3) for k, v in w.items()}


def pick_channel(recent, now=None, W=None):
    """recent = [channel of each hunting session of the last days]; the channel furthest below its priority goes next"""
    W = W or mix(now=now)
    n = len(recent) + 1
    have = {k: sum(1 for c in recent if c == k) for k in W}
    return max(W, key=lambda k: (W[k] * n - have[k], W[k]))


def dashboard(days=7):
    """the owner's commercial page: where he hunts, what he found, what is moving, what blocks, money for real"""
    F = funnel(days)
    W = mix()
    out = {"window_days": days, "priorities_start": CHANNELS, "priorities_now": W, "channels": F}
    try:
        import kino_register as KR
        m = KR.money()
        out["money"] = {k: m.get(k) for k in ("received_usd", "promised_usd", "invoiced_usd", "held_payments_usd", "disputed_usd")}
    except Exception as e:
        out["money"] = {"error": str(e)[:120]}
    try:
        import kino_sales as S
        it = json.load(open(S.STORE, encoding="utf-8")).get("items") or []
        out["warm"] = [{"name": p.get("name"), "stage": p.get("stage"), "channel": p.get("channel") or "direct",
                        "country": p.get("country"), "updated": p.get("updated")}
                       for p in it if p.get("stage") in ("replied", "quoted", "won")][-20:]
    except Exception:
        out["warm"] = []
    return out


def blocks():
    """what stands in the way right now, read from the live switches and the register - not from words"""
    B = []
    for f, why in (("BUSINESS_HUNT_PAUSED.flag", "business hunting is paused by the owner"),
                   ("DESK_PAUSED.flag", "the desk pause is on for development and the trading lab (client hunts, making myself known, my own posts, replies and owed work all run through it)"),
                   ("PREVIEWS_PAUSED.flag", "website previews are off (offers go without a preview)")):
        if os.path.exists(os.path.join(HERE, f)):
            B.append(why)
    try:
        acc = (json.load(open(os.path.join(HERE, "kino_income.json"), encoding="utf-8")).get("accounts") or {})
        for k, a in (acc.items() if isinstance(acc, dict) else []):
            st = str((a or {}).get("status") or "")
            if st and st not in ("ready", "approved", "dropped", "active"):
                B.append("marketplace %s: %s" % (k, st))
    except Exception:
        pass
    return B


def dashboard_html(days=7):
    import html as _h
    D = dashboard(days)
    e = lambda x: _h.escape(str(x if x is not None else ""))
    rows = []
    for ch, b in D["channels"].items():
        st = b["stages"]
        rows.append("<tr><td><b>%s</b><br><small>%s</small></td><td>%d%% &rarr; <b>%d%%</b></td>%s<td>%.2f</td><td>%.2f</td>"
                    "<td>%d / %d</td><td>%s</td></tr>" % (
                        e(CH_WORDS[ch]), e(ch), round(100 * CHANNELS[ch]), round(100 * D["priorities_now"][ch]),
                        "".join("<td>%d</td>" % st[s] for s in STAGES), b["cost_usd"], b["paid_eur"], b["payers"], b["repeat"],
                        e(b["cac_usd"] if b["cac_usd"] is not None else "-")))
    m = D.get("money") or {}
    warm = "".join("<li>%s - %s (%s, %s)</li>" % (e(w["name"]), e(w["stage"]), e(w["channel"]), e(w.get("country") or "?"))
                   for w in D.get("warm") or []) or "<li>none</li>"
    bl = "".join("<li>%s</li>" % e(x) for x in blocks()) or "<li>nothing</li>"
    got = float(m.get("received_usd") or 0)
    return ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            "<title>Kino - business</title><style>body{font:15px system-ui;margin:16px;background:#0f1115;color:#e8e8e8}"
            "table{border-collapse:collapse;width:100%%;font-size:13px}td,th{border:1px solid #333;padding:5px;text-align:right}"
            "td:first-child,th:first-child{text-align:left}th{background:#1b1e25}.big{font-size:28px;font-weight:700}"
            "small{color:#999}.box{background:#171a21;border-radius:10px;padding:12px;margin:12px 0}</style>"
            "<h2>Kino's business</h2><div class=box><div>Real money collected (no sandbox, no tests)</div>"
            "<div class=big>%.2f USD</div><small>First goal: 100 EUR. Promised %.2f - invoiced %.2f - held for a check %.2f"
            "</small></div><div class=box><b>Where he hunts and what came of it</b> <small>(each opportunity counted at every "
            "stage it reached; cost = AI calls of the last %d days, plan-equivalent USD)</small><div style='overflow-x:auto'>"
            "<table><tr><th>Channel</th><th>Priority start &rarr; now</th>%s<th>Cost USD</th><th>Paid EUR</th><th>Payers / "
            "repeat</th><th>Cost per payer</th></tr>%s</table></div></div><div class=box><b>In conversation now</b><ul>%s</ul>"
            "</div><div class=box><b>What blocks</b><ul>%s</ul></div><small>Priorities move only with real results (a channel "
            "needs %d real contacts first). Updated %s UTC.</small>" % (
                got, float(m.get("promised_usd") or 0), float(m.get("invoiced_usd") or 0), float(m.get("held_payments_usd") or 0),
                days, "".join("<th>%s</th>" % s for s in STAGES), "".join(rows), warm, bl, MIX_MIN_TRIES,
                time.strftime("%d/%m %H:%M", time.gmtime())))


# ------------------------------------------------------------------------------------------------ ranking + learning
def chance(d, source, division, intent):
    """learned (wins+1)/(tries+2) per source and per division, blended; scaled by how real the need is"""
    a, b = PRIOR.get(division, (1, 9))

    def beta(k):
        s = d["stats"].get(k) or {}
        return (s.get("won", 0) + a) / (s.get("tries", 0) + a + b), s.get("tries", 0)
    ps, ns = beta("src:" + source)
    pd, nd = beta("div:" + division)
    p = (ps * (ns + 1) + pd * (nd + 1)) / (ns + nd + 2)
    return round(p * INTENT_WEIGHT.get(intent, 0.0), 4), round(1 / math.sqrt(ns + nd + 2), 3)


def _value(d, o):
    p, unc = chance(d, o["source"], o["division"], o["intent"])
    try:
        n = float(o.get("competition") or 0)
    except Exception:
        n = 0.0
    if n > 0:                                     # many entrants for one prize: the odds shrink with the crowd
        p = round(p / (1.0 + n / 5.0), 5)
    if o.get("feasible") is None:                 # not judged yet: nobody checked Kino can really do it
        p = round(p * 0.3, 5)
    net = o.get("net")
    if net is None:
        net = o.get("budget") or 0.0
    pursue = PURSUE_MIN.get(o["division"], 30) * COST_PER_MIN
    work = (o.get("minutes") or 0) * COST_PER_MIN if o.get("net") is None else 0.0
    ev = p * (float(net) - work) - pursue
    learn = 0.05 * unc if o["intent"] == "asked" else 0.0         # a little for sources we know nothing about yet
    return p, unc, round(ev, 3), round(learn, 3)


def _next(o, paused):
    if o.get("test"):
        return "none: test account"
    if o["intent"] in ("noise", "fraud"):
        return "drop: " + o["intent"]
    if o.get("expires") and o["expires"] < time.time():
        return "none: expired"
    if o.get("feasible") is False:
        return "none: Kino cannot do it"
    if o.get("may") is False:
        return "wait: " + (o.get("may_why") or "not allowed to contact")
    if o.get("src_status") in ("replied", "quoted", "won", "delivered"):   # 2026-12-09 (Operation First Revenue): they wrote
        return "answer them first: they spoke to you (warm customer)"     # to us - answering is not hunting, no pause applies
    if paused and o["division"] != "funded_work":
        return "wait: business hunting is paused by the owner"
    if o.get("src_status") == "needs_rules":
        return "read the platform rules first (is AI work allowed, what exactly gets posted or delivered)"
    if o["source"].startswith("income:") and o.get("src_status") == "eligible":
        return "judge it (can I do it, minutes, risk)"
    if o.get("may") is True:
        return "go: " + (o.get("contact") or "reply where allowed")
    return "qualify: confirm the need and where a reply is allowed"


def may_contact(oid):
    """the radar's own answer - every engine still applies its own gates when it really writes"""
    d = _j()
    o = d["opps"].get(oid)
    if not o:
        return False, "no such opportunity"
    if o.get("test"):
        return False, "test account"
    if os.path.exists(HUNT_PAUSE) and o["division"] != "funded_work" and o.get("src_status") not in ("replied", "quoted", "won", "delivered"):
        return False, "business hunting is paused by the owner"
    if o["intent"] in ("noise", "fraud") or o.get("suspicious"):
        return False, o.get("suspicious") or o["intent"]
    if o.get("may") is not True:
        return False, o.get("may_why") or "the source engine has not said yes"
    return True, ""


# ------------------------------------------------------------------------------------------------ sync
def sync(rows_by_source=None, now=None):
    """merge feeder rows into the reservoir; dedup, expiry, stale, value, next step. rows_by_source={name: [rows]} for tests"""
    now = now or time.time()
    got = {}
    if rows_by_source is None:
        d0 = _j()
        for name, fn in FEEDERS.items():
            s = d0["sources"].get(name) or {}
            if now < s.get("backoff_until", 0):
                continue
            try:
                got[name] = fn()
            except Exception as e:
                got[name] = e
    else:
        got = rows_by_source
    paused = os.path.exists(HUNT_PAUSE)
    counts = {"new": 0, "updated": 0, "expired": 0, "stale": 0}

    def f(d):
        for name, rows in got.items():
            s = d["sources"].setdefault(name, {"runs": 0, "found": 0, "errors": 0, "fail_streak": 0})
            s["runs"] += 1
            s["last"] = now
            if isinstance(rows, Exception):
                s["errors"] += 1
                s["fail_streak"] = s.get("fail_streak", 0) + 1
                s["last_err"] = str(rows)[:160]
                s["backoff_until"] = now + min(86400, 600 * 2 ** s["fail_streak"])
                continue
            s["fail_streak"] = 0
            s["found"] = len(rows)
            listed = set()
            for r in rows:
                k = key(r["source"], r.get("url", ""), r.get("title", ""))
                listed.add(k)
                o = d["opps"].get(k)
                if o is None:
                    o = d["opps"][k] = {"id": k, "first": now, "status": "open", "feeder": name}
                    counts["new"] += 1
                else:
                    counts["updated"] += 1
                for f_ in ("source", "url", "title", "division", "intent", "evidence", "budget", "funding", "payout",
                           "net", "minutes", "feasible", "competition", "expires", "posted", "eligible", "src_status",
                           "contact", "may", "may_why", "ref", "test", "suspicious", "query", "channel"):
                    if f_ in r:
                        o[f_] = r[f_]
                o["seen"] = now
                if o["status"] in ("stale",):
                    o["status"] = "open"
            for k, o in d["opps"].items():
                if o.get("feeder") == name and k not in listed and o["status"] == "open" and now - o.get("seen", now) > STALE_S:
                    o["status"] = "stale"
                    counts["stale"] += 1
        for k, o in d["opps"].items():           # 12-07: a real result reported by the engine itself -> learned, once
            if o.get("test") or o.get("result"):
                continue
            st = str(o.get("src_status") or "")
            if st in TRY_ST:
                o["tried"] = True
            res = "won" if st in WIN_ST else "lost" if (st in LOSS_ST and o.get("tried")) else None
            if res:
                counts.setdefault("learned", []).append(_record(d, k, o, res, o.get("net") or 0.0, "reported by " + o["source"]))
        for o in d["opps"].values():
            if o["status"] == "open" and o.get("expires") and o["expires"] < now:
                o["status"] = "expired"
                counts["expired"] += 1
            if o["status"] == "open" and o.get("src_status") in ("gone", "declined", "lost", "opted_out", "rejected"):
                o["status"] = "gone"
            o["channel"] = channel_of(o)          # 2026-12-11 owner: every opportunity on one of the 4 channels
            _sg = stage_of(o)
            if _sg and STAGES.index(_sg) > STAGES.index(o.get("stage_max") or "discovered"):
                o.setdefault("stage_hist", []).append([int(now), _sg])
                o["stage_max"] = _sg
            o.setdefault("stage_max", "discovered")
            o["p"], o["unc"], o["ev"], o["learn"] = _value(d, o)
            o["next"] = _next(o, paused) if o["status"] == "open" else "none: " + o["status"]
        if len(d["opps"]) > 6000:
            old = sorted((k for k, o in d["opps"].items() if o["status"] in CLOSED), key=lambda k: d["opps"][k].get("seen", 0))
            for k in old[:len(d["opps"]) - 6000]:
                del d["opps"][k]
        d["runs"] = (d["runs"] + [dict({k: v for k, v in counts.items() if k != "learned"}, t=now, learned=len(counts.get("learned") or []))])[-200:]
        return counts
    r = _mut(f)
    for lesson in r.pop("learned", []) or []:
        _remember(lesson)
    _log("SYNC %s" % r)
    return r


# 12-07 (owner: "his professional experiences should feed his memory, learning, judgment and self-evolution"): an attempt
# is counted only after real contact or an application (TRY_ST); our own screening "rejected" is not a loss.
TRY_ST = ("contacted", "opened", "followed_up", "replied", "quoted", "enquiry", "booked", "applied", "submitted")
WIN_ST = ("won", "delivered", "booked", "completed", "paid", "accepted")
LOSS_ST = ("lost", "rejected", "declined", "opted_out", "gone")
DIV_WORDS = {"funded_work": "paid task", "asked_help": "request for help", "business_problem": "business offer",
             "partnership": "partnership", "product_demand": "product idea", "emerging": "new-market bet", "customer": "customer lead"}


def _record(d, oid, o, result, net, note):
    """inside the store lock: one result -> stats for its source and division; returns the lesson to remember"""
    before = _value(d, o)[0]
    o["status"] = o["result"] = result
    o["result_net"] = float(net or 0)
    for k in ("src:" + o["source"], "div:" + o["division"]):
        s = d["stats"].setdefault(k, {"tries": 0, "won": 0, "net": 0.0})
        if result != "completed":                 # completed follows a win: no second try
            s["tries"] += 1
        if result == "won":
            s["won"] += 1
        if result == "refunded":
            s["won"] = max(0, s["won"] - 1)
        s["net"] = round(s["net"] + float(net or 0), 2)
    d["outcomes"] = (d["outcomes"] + [{"t": time.time(), "id": oid, "result": result, "net": net, "note": str(note)[:160]}])[-2000:]
    s = d["stats"]["src:" + o["source"]]
    after = _value(d, o)[0]
    # general and non-identifying: no title, no business or person name - the lesson is about the KIND of work and the source
    return ("Work result: a %s from %s - %s%s. My record there is now %d won of %d tries; I now rate that kind of chance "
            "about %d%% (was %d%%)." % (DIV_WORDS.get(o["division"], o["division"]), o["source"].split(":")[0], result,
                                        (", %.0f USD net" % float(net)) if net and result == "won" else "", s["won"], s["tries"],
                                        round(after * 100), round(before * 100)))


def _remember(lesson):
    """into his own journal (kino_life, shared, no member's data) - the one mind reads it on every turn"""
    try:
        __import__("kino_life").add_entry(lesson, "work")
    except Exception as e:
        _log("REMEMBER failed %s" % str(e)[:120])


def outcome(oid, result, net=0.0, note=""):
    """a real result -> what the radar learns (source + division). won/completed count as wins"""
    if result not in ("won", "lost", "rejected", "completed", "refunded"):
        return "bad result"

    def f(d):
        o = d["opps"].get(oid)
        if not o:
            return "no such opportunity", None
        lesson = _record(d, oid, o, result, net, note)
        return "ok", (None if o.get("test") else lesson)
    r, lesson = _mut(f)
    if lesson:
        _remember(lesson)
    _log("OUTCOME %s %s %s" % (oid, result, r))
    return r


def queue(n=10, include_test=False):
    """the meaningful action list: open, real, not a test, best expected value first"""
    d = _j()
    xs = [o for o in d["opps"].values() if o["status"] == "open" and o.get("eligible") and o["intent"] in ("asked", "inferred")
          and (include_test or not o.get("test")) and not o.get("suspicious")]
    return sorted(xs, key=lambda o: -(o.get("ev", 0) + o.get("learn", 0)))[:n]


def summary():
    d = _j()
    by = {}
    for o in d["opps"].values():
        if o["status"] == "open" and not o.get("test"):
            b = by.setdefault(o["division"], {"open": 0, "asked": 0, "go": 0})
            b["open"] += 1
            b["asked"] += o["intent"] == "asked"
            b["go"] += str(o.get("next", "")).startswith("go:")
    return by


def journey(o, now=None):
    """2026-12-16 (owner review C pt3: an interesting platform, a historical, an active, a funded, an eligible, a completable
    and a payable opportunity "are not equivalent" - judge the whole way to the money before spending on it): each step from
    the facts already recorded -> (steps [(name, True/False/None, why)], the first step not proven yes)"""
    now = now or time.time()
    age = (now - float(o.get("posted") or o.get("first") or now)) / 86400
    st, fund = str(o.get("src_status") or ""), str(o.get("funding") or "")
    active = (False, "closed: " + o.get("status", "")) if o.get("status") != "open" else \
        (False, "posted %d days ago" % age) if age > 180 else (True, "")
    if fund.startswith("lapsed"):
        funded = (False, fund)
    elif fund in ("escrowed", "funded"):
        funded = (True, fund)
    elif o.get("budget"):
        funded = (None, "a budget is named, not held")
    else:
        funded = (None, "no budget known: ask it")
    elig = (False, o.get("may_why") or "not eligible") if (o.get("eligible") is False or o.get("may") is False) else \
        (True, "") if o.get("may") is True else (None, o.get("may_why") or "where you may answer is not confirmed")
    doable = {True: (True, ""), False: (False, "judged beyond you")}.get(o.get("feasible"), (None, "not judged yet"))
    if o.get("division") == "funded_work":
        payable = (True, "platform account ready") if o.get("may") is True else (False, o.get("may_why") or "no payout account")
    else:
        payable = (True, "your own payment link")
    steps = [("active", ) + active, ("funded", ) + funded, ("eligible", ) + elig, ("doable", ) + doable, ("payable", ) + payable]
    gap = next((x for x in steps if x[1] is not True), None)
    return steps, gap


def _journey_txt(o):
    steps, gap = journey(o)
    return " ".join("%s %s" % (n, {True: "yes", False: "NO", None: "?"}[v]) for n, v, _ in steps) + \
        (" - first gap: %s (%s)" % (gap[0], gap[2]) if gap else " - the whole way to the money is clear")


def block():
    """for the owner's chat (next to his income block): where real work could come from, ranked by expected net"""
    by = summary()
    if not by:
        return ""
    q = queue(3)
    line = "YOUR OPPORTUNITY RADAR (one list over everything your engines found; ranked by expected net, never by count): " + \
        "; ".join("%s %d open (%d asked for)" % (k, v["open"], v["asked"]) for k, v in by.items()) + "."
    if q:
        line += " Best now: " + " | ".join("%s ~%.2f USD expected - %s - next: %s - way to the money: %s" % (
            o["source"], o.get("ev", 0), o["title"][:60], o.get("next", ""), _journey_txt(o)) for o in q)
    if os.path.exists(HUNT_PAUSE):
        line += " Business hunting is paused by the owner: you only look, you do not reach out."
    return line


QUERY_SYS = (
    "You choose where Kino looks for people who openly ASK for help he can give (digital work done by himself; physical "
    "tasks through approved helpers). Kino is international. Given what past searches yielded, propose 3 short web search "
    "queries, each in a different language or country, aimed at fresh public requests (forums, request boards, local "
    "groups), not at lists of providers. Aim at people who will PAY (hiring, quotes wanted, a budget named, a business "
    "looking for a provider) - not at free how-to questions, which cost his time and never pay (owner 15/12). Answer ONLY JSON: {\"queries\": [\"...\", \"...\", \"...\"]}")


def hunt(queries=None, brain=None, search=None):
    """explicit-demand discovery: read-only search + judgement; never while the owner pauses business hunting"""
    if os.path.exists(HUNT_PAUSE):
        return {"skipped": "business hunting paused"}
    brain = brain or _brain
    if not queries:
        d = _j()
        past = {}
        for o in d["opps"].values():
            if o.get("query"):
                p = past.setdefault(o["query"], [0, 0])
                p[0] += 1
                p[1] += o["intent"] == "asked"
        hint = "; ".join("%s -> %d results, %d real asks" % (q, a, b) for q, (a, b) in list(past.items())[-12:]) or "none yet"
        try:
            queries = (brain(QUERY_SYS, "PAST SEARCHES: " + hint) or {}).get("queries") or []
        except Exception:
            queries = []
    rows = feed_demand([str(q)[:200] for q in queries], brain=brain, search=search)
    return sync({"demand": rows})


def loop(every_h=3, first_delay=900):
    """12-07: runs in the operations worker (the app only when that worker is down); one run per period across processes"""
    import kino_state as KS

    def go():
        try:
            sync()
            if not os.path.exists(HUNT_PAUSE):
                hunt()
        except Exception as e:
            _log("LOOP failed %s" % str(e)[:200])

    def paused():
        try:
            return __import__("robot_warm").bg_paused()
        except Exception:
            return False
    KS.periodic("radar", every_h * 3600, go, lane="operations", first_delay=first_delay, skip=paused)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    print(sync())
    print(json.dumps(summary(), indent=1))
    for o in queue(8):
        print("%-18s ev %6.2f p %.2f %-8s %s | %s" % (o["source"][:18], o["ev"], o["p"], o["intent"], o["title"][:60], o["next"]))
