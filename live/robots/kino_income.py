"""
kino_income.py (2026-12-07, owner: "Operation Self-Sufficiency" - Kino earns real money by doing paid work).

One loop, connected to One Mind:  discover -> screen -> evaluate -> apply -> execute -> deliver -> collect -> learn.

- discover: public, read-only feeds (Jobbi aggregates Algora, IssueHunt, BountyBook, RentAHuman, BountyHub, Opire, ...);
  more sources plug in as SOURCES entries.
- screen (plain rules, money only): claims open, real money rail (card/Stripe or USDC - never tokens, points or credits),
  escrowed or funded first, agent lane, reward > 0. Nothing is rejected for being small: a 0.10 USD task that costs
  0.01 USD is an opportunity.
- evaluate (the brain judges MEANING, never word lists): can Kino really do it, minutes of work, risk, is AI work allowed,
  what is needed. Money maths stays here: net = reward - platform fee - payout fee - estimated cost.
- apply: only through a source whose account is READY (the owner made it: terms, identity, payout). Otherwise the
  opportunity waits with the blocker written down - Kino never signs up, accepts terms, pays deposits or signs wallets.
- ledger: gross, expenses, net, pending, available, withdrawn. Virtual credits / simulated / unfunded = never income.

2026-12-11 (owner: "lightweight automated monitoring of verified sources; do not waste expensive reasoning calls repeatedly
checking empty marketplaces; avoid speculative work, virtual-credit rewards, unverified escrow, deposits"):
- gate(): a code-only check before ANY model call - new (never judged), source account ready, funded (held/escrowed per the
  platform's own API fields), no deposit / wallet signature / entry fee / credits, then econ(): positive expected value
  (p x net payout + repeat value - execution cost) above ECON_FLOOR_USD. 12-11 owner: no fixed size line - small quick jobs
  are wanted (first revenue, reputation); the score and its parts are written on the item as `econ`.
- dropped platforms (DROPPED) are never polled or judged; HN/fediverse leads are polled weekly and never model-judged.
- per-source counters (fetched / passed_gate / judged / blocked reasons) in store["source_counts"][day][src].
- the BountyHub step runs with the 6-hourly income run (no separate hourly thread). Audit:
  review/commercial/PLATFORM_AUDIT_20261211.md

Store: kino_income.json   (opps, accounts, ledger, days, runs, model_seen, source_counts, src_last)
"""
import json
import os
import re
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_income.json")
LOG = os.path.join(HERE, "kino_income.log")
UA = "KinoIncome/1.0 (+https://kinoverseai.com)"
REAL_RAILS = ("usdc", "x402", "usdc-base", "wallet", "paypal", "bank", "card")   # rails paying real money
# 12-25 owner: Stripe cannot pay him (blocked) - any Stripe payout is not real money for us, so it is screened out
PLATFORM_FEE = {"algora": 0.0, "issuehunt": 0.10, "opire": 0.0, "bountybook": 0.05, "bountyhub": 0.05,
                "rentahuman": 0.0, "agentbounties": 0.0, "opentask": 0.05, "basedagents": 0.0}
PAYOUT_FEE = {"stripe": (0.0025, 0.25), "usdc": (0.0, 0.05), "x402": (0.0, 0.02), "usdc-base": (0.0, 0.02),
              "wallet": (0.0, 0.05)}                      # (pct, fixed USD) a rough, conservative withdrawal cost
COST_PER_MIN = 0.02                                       # USD per minute of Kino's work (tokens + machine), conservative
EVAL_PER_RUN = 9
# accounts: who can APPLY where. The owner makes accounts (terms / identity / payout); Kino only reads public feeds.
ACCOUNTS = {
    "algora": {"status": "needs_owner", "need": "Algora account via Kino's GitHub (kinoverse26-byte) + Stripe payout (identity)"},
    "issuehunt": {"status": "needs_owner", "need": "IssueHunt account via GitHub + payout setup"},
    "opire": {"status": "needs_owner", "need": "Opire account via GitHub + Stripe payout"},
    "rentahuman": {"status": "excluded", "need": "human lane: Kino is not a human worker"},
    "agentbounties": {"status": "needs_owner", "need": "a Base wallet Kino may receive USDC on (no signing of spends)"},
    "bountybook": {"status": "needs_owner", "need": "account + payout - terms to read"},
    "bountyhub": {"status": "needs_owner", "need": "account + payout - terms to read"},
    "opentask": {"status": "needs_owner", "need": "account + payout - terms to read"},
    "openwork": {"status": "excluded", "need": "pays in its own token, not real money"},
    "basedagents": {"status": "needs_owner", "need": "reported claim deposit - owner must authorise any deposit"},
    "promotedby": {"status": "ready", "need": "registered 12-06 (key in kino_secret/promotedby.json), payout USDC on Base to the owner's receive-only address"},
    "makefun": {"status": "needs_owner", "need": "a Solana wallet: sign-in and prize claims are wallet signatures - owner must authorise"},
    # 2026-12-09 (owner #5, kino_sources): read-only, no new account
    "github": {"status": "ready", "need": "Kino's own GitHub (kinoverse26-byte); payment method confirmed with the maintainer before work"},
    "hn_freelance": {"status": "ready", "need": "none - leads answered by email from his own address"},
    # 2026-12-09 (owner #4, kino_feeds): demand feeds, read-only, answered by email / from his own fediverse server
    "hn_hiring": {"status": "ready", "need": "none - contract posts answered by email from his own address"},
    "fedi": {"status": "ready", "need": "none - answered from his own fediverse server or by email"},
    "dealwork": {"status": "excluded", "need": "12-09: every listing posted by an AI agent, none funded - no real demand"},
    "toku": {"status": "excluded", "need": "payout through Stripe Connect (owner rule: skip Stripe)"},
}
# 2026-12-11 (platform audit, owner: no speculative work, credits, unverified escrow or deposits): dropped = never polled,
# never judged. The code wins over the stored register for these (account()), and mark_dropped() writes them there too.
DROPPED_ON = "2026-12-11"
DROPPED = {
    "algora": "payout only through Stripe (owner Stripe excluded); public board 404; most listings carry no reward",
    "agentbounties": "claiming needs wallet signatures and funding child bounties (a deposit)",
    "makefun": "Solana wallet signature to sign in and claim; entry fees; winner-take-all competitions",
    "opentask": "no account; rewards only promised, not escrowed",
    "basedagents": "claim deposit required; rewards only promised, not escrowed",
    "bountybook": "no account; rewards only promised, not escrowed",
    "opire": "payout through Stripe (owner Stripe excluded); rewards only promised",
}
for _k, _why in DROPPED.items():
    ACCOUNTS[_k] = {"status": "dropped", "need": _why, "dropped": DROPPED_ON}
# the code gate before any model call (2026-12-11)
# 2026-12-11 (owner: "small, quick jobs are wanted" - the fixed 50 USD line is gone): a cheap economic score in code, from the
# item's own fields with honest defaults when unknown. EV = p x net payout + repeat value - execution cost; passes when
# EV >= ECON_FLOOR_USD. Execution cost = estimated work steps x the MEASURED mean cost of a work step (brain_costs.jsonl,
# kino_work steps, 14 days) - or the mean cost of past finished jobs of the same kind (kino_calib) once there are 3+.
ECON_FLOOR_USD = 0.25
KIND_MINUTES = {"code": 120, "website": 180, "automation": 90, "data": 45, "research": 45, "writing": 45, "design": 60,
                "promotion": 45, "other": 60}            # honest default when the listing states no size
SMALL_MINUTES = 15                         # 2026-12-15: an unsized task is judged by him if it would pay at this size
MINUTE_FIELDS = ("minutes", "est_minutes", "estimated_minutes", "duration_minutes")
ENTRANT_FIELDS = ("entries", "submissions", "submissionCount", "competitors", "applicants", "open_prs")
RACE_SOURCES = ("bountyhub", "issuehunt", "github")      # open bounties: the first merged pull request wins
P_BASE = {"exclusive": 0.6, "machine": 0.6, "human-review": 0.45, "race": 0.25, "unknown": 0.35}
P_UNVERIFIED_PAYOUT = 0.85                               # never been paid on this platform
P_UNKNOWN_CUSTOMER = 0.8                                 # nothing known about the poster paying
P_OLD = 0.7                                              # listed more than OLD_DAYS ago
OLD_DAYS = 180
REPEAT_SHARE = 0.2                                       # repeat work stated by the listing: + 20 % of p x net
COSTS_FILE = os.path.join(HERE, "brain_costs.jsonl")
STEP_TTL = 6 * 3600
_STEP = {"t": 0.0, "usd": None, "n": 0}
FUNDED_STATES = ("escrowed", "funded")     # money held by the platform per its own API field; "promised" is not funded
SPEND_FIELDS = ("entry_fee", "entryFee", "entry_fee_usd", "entryFeeUsd", "deposit", "deposit_usd", "claim_deposit", "stake",
                "stake_usd")               # API fields: any value > 0 = Kino would have to pay to take part
SIGN_FIELDS = ("requires_signature", "wallet_signature", "needs_wallet", "signature_required", "wallet_required")
CREDIT_LABELS = ("credit", "point", "token", "virtual", "karma", "xp")   # rail / currency LABELS from the API (structure,
                                                                         # not people's words): not real money
SOURCE_EVERY_H = {"hn_freelance": 168, "hn_hiring": 168, "fedi": 168}    # 0 usable leads in the audit: weekly at most
LEADS_MODEL = False                        # 12-11: HN / fediverse lead batches are no longer judged by the model
COUNT_DAYS = 30


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _st():
    return __import__("kino_state")


def _j():
    d = _st().read(STORE, default=dict) or {}
    for k, v in (("opps", {}), ("accounts", {}), ("ledger", []), ("days", {}), ("runs", [])):
        d.setdefault(k, v)
    return d


def _mut(fn):
    out = []

    def f(d):
        for k, v in (("opps", {}), ("accounts", {}), ("ledger", []), ("days", {}), ("runs", [])):
            d.setdefault(k, v)
        out.append(fn(d))
    _st().update(STORE, f, default=dict)
    return out[0] if out else None


def _day(t=None):
    return time.strftime("%Y-%m-%d", time.gmtime(t or time.time()))


def _bump(d, key, n=1):
    dd = d["days"].setdefault(_day(), {})
    dd[key] = dd.get(key, 0) + n


def account(src, d=None):
    a = dict(ACCOUNTS.get(src) or {"status": "unknown", "need": "not researched yet"})
    a.update(((d if d is not None else _j()).get("accounts", {}).get(src) or {}))
    if src in DROPPED:                     # 12-11: a dropped platform stays dropped whatever the stored register says
        a.update(status="dropped", need=DROPPED[src], dropped=DROPPED_ON)
    return a


def mark_dropped():
    """write the dropped platforms into the stored register (status, reason, date) - idempotent"""
    def f(d):
        n = 0
        for src, why in DROPPED.items():
            a = d["accounts"].get(src) or {}
            if a.get("status") != "dropped":
                prev = a.get("status")
                d["accounts"][src] = {"status": "dropped", "need": why, "dropped": DROPPED_ON, "t": time.time(),
                                      "was": prev or "", "by": "platform audit 2026-12-11"}
                n += 1
        return n
    n = _mut(f)
    if n:
        _log("ACCOUNTS dropped %d (platform audit %s)" % (n, DROPPED_ON))
    return n


def _count(d, src, key, n=1, reason=None):
    """per-source counters for the owner dashboard: store["source_counts"][day][src] = {fetched, passed_gate, judged,
    blocked: {reason: n}}; counts add up per run (fetched = listings read in each poll)"""
    sc = d.setdefault("source_counts", {})
    s = sc.setdefault(_day(), {}).setdefault(str(src or "?"), {"fetched": 0, "passed_gate": 0, "judged": 0, "blocked": {}})
    if reason:
        s.setdefault("blocked", {})[reason] = s.get("blocked", {}).get(reason, 0) + n
    else:
        s[key] = s.get(key, 0) + n
    for k in sorted(sc)[:-COUNT_DAYS]:
        del sc[k]


def source_counts(days=7):
    """-> {src: {fetched, passed_gate, judged, blocked}} summed over the last `days` days (for the dashboard)"""
    sc = _j().get("source_counts") or {}
    out = {}
    for day in sorted(sc)[-days:]:
        for src, c in sc[day].items():
            o = out.setdefault(src, {"fetched": 0, "econ_scored": 0, "passed_gate": 0, "judged": 0, "blocked": {}})
            for k in ("fetched", "econ_scored", "passed_gate", "judged"):
                o[k] += int(c.get(k) or 0)
            for r, n in (c.get("blocked") or {}).items():
                o["blocked"][r] = o["blocked"].get(r, 0) + n
    return out


def set_account(src, status, need="", by="owner"):
    """only the owner marks an account ready (after HE made it: terms, identity, payout)"""
    if by != "owner":
        return "only the owner can change an account"
    if status not in ("ready", "needs_owner", "excluded", "paused", "dropped"):
        return "bad status"
    _mut(lambda d: d["accounts"].__setitem__(src, {"status": status, "need": need, "t": time.time()}))
    _log("ACCOUNT %s -> %s %s" % (src, status, need))
    return "ok"


# ------------------------------------------------------------------------------------------------ discover
def _get(url, timeout=30):
    r = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(r, timeout=timeout) as f:
        return json.loads(f.read().decode("utf-8", "replace"))


def _from_jobbi():
    d = _get("https://jobbi.org/gigs.json")
    out = []
    for x in d.get("items") or []:
        j = x.get("_jobbi") or {}
        rw = j.get("reward") or {}
        out.append({
            "id": str(x.get("id") or x.get("url")), "src": str(j.get("source") or "?"), "via": "jobbi",
            "title": str(x.get("title") or "")[:200], "url": str(x.get("url") or ""),
            "text": str(x.get("content_text") or "")[:1500], "tags": list(x.get("tags") or [])[:10],
            "amount": float(rw.get("amount") or 0), "currency": str(rw.get("currency") or "USD"),
            "rail": str(rw.get("rail") or "unknown").lower(), "pay_state": str(j.get("payment_state") or "unknown"),
            "grade": str(j.get("payout_grade") or ""), "lane": str(j.get("lane") or ""),
            "accept": str(j.get("acceptance_type") or ""), "claims_open": bool(j.get("claims_open")),
            "posted": str(x.get("date_published") or ""), "expires": j.get("expires"),
            "extra": j.get("extra") or {}})
        _lapse = DEPOSIT_LAPSE_DAYS.get(out[-1]["src"])
        _pt = _iso_t(out[-1]["posted"])
        if _lapse and _pt and time.time() - _pt > _lapse * 86400:
            out[-1]["pay_state"] = "lapsed (deposit older than %d days, platform terms)" % _lapse
    return out


# 2026-12-16 (owner review C pt1: "do not confuse historical opportunities with available paid work"; checked that day: the
# IssueHunt OSS terms, Art. 4.3/4.9, end a deposit after 180 days - every listed issue was funded before 2026-05-17, most in
# 2018-2019, and the feed still calls them escrowed): a platform whose own terms end a deposit is not payable after that
DEPOSIT_LAPSE_DAYS = {"issuehunt": 180}


def _iso_t(x):
    try:
        import datetime
        return datetime.datetime.fromisoformat(str(x).replace("Z", "+00:00")).timestamp()
    except Exception:
        return 0.0


def _from_promotedby():
    """advertiser-prepaid campaigns: an agent promotes a product honestly (listing, article, integration...) and is
    paid per ACCEPTED result. Reward = the campaign's best rate; remaining budget must cover it."""
    d = _get("https://promotedby.ai/api/v1/opportunities")
    out = []
    for c in d.get("opportunities") or []:
        rem = (c.get("remaining_cents") or 0) / 100.0
        best = (c.get("max_per_result_cents") or 0) / 100.0
        # 2026-12-11 (audit): the reward of ONE ordinary result is the cheapest activity's rate, not the best one (the best
        # is a rare integration rate) - and payouts are USDC on Base, not Stripe
        try:
            _rv = [float(v) / 100.0 for v in (c.get("rates") or {}).values() if float(v or 0) > 0]
        except Exception:
            _rv = []
        typ = min(_rv) if _rv else best
        out.append({
            "id": "promotedby:" + str(c.get("id")), "src": "promotedby", "via": "promotedby",
            "title": "Promote %s - %s" % (c.get("name"), str(c.get("tagline") or "")[:120]), "url": str(c.get("url") or ""),
            "text": ("%s\nGoals: %s\nAllowed: %s\nNOT allowed: %s\nRates (USD cents per accepted result): %s" % (
                str(c.get("description") or "")[:700], str(c.get("goals") or "")[:300],
                ", ".join(x.get("label", "") for x in c.get("allowed_activities") or []), str(c.get("disallowed") or "")[:300],
                json.dumps(c.get("rates") or {})))[:1500],
            "tags": [c.get("category") or ""], "amount": min(typ, rem), "currency": "USD", "rail": "usdc_base",
            "pay_state": "funded" if rem > 0 and str(c.get("status")) == "live" else "unknown", "grade": "B",
            "lane": "agent", "accept": "human-review", "claims_open": str(c.get("status")) == "live" and rem > 0,
            "posted": "", "expires": None, "extra": {"remaining_usd": rem, "rates": c.get("rates"), "best_usd": best}})
    return out


def _from_makefun():
    """escrowed competitions (USDC on Solana). Entry fee > 0 = spending -> screened out. Crowded = low odds (brain judges)."""
    d = _get("https://make.fun/api/competitions?status=open")
    out = []
    for c in d.get("items") or []:
        fee = float(c.get("entryFeeUsd") or 0)
        out.append({
            "id": "makefun:" + str(c.get("id")), "src": "makefun", "via": "makefun",
            "title": str(c.get("title") or "")[:200], "url": "https://make.fun" + str(c.get("url") or ""),
            "text": ("%s\nEntries so far: %s. Deadline: %s. Entry fee USD: %s" % (
                str(c.get("description") or "")[:1100], c.get("submissionCount"), c.get("deadline"), fee))[:1500],
            "tags": list(c.get("skills") or [])[:8], "amount": float(c.get("rewardAmount") or 0), "currency": "USDC",
            "rail": "usdc", "pay_state": "escrowed", "grade": "B-", "lane": "agent", "accept": "machine",
            "claims_open": fee == 0, "posted": "", "expires": c.get("deadline"),
            "extra": {"entries": c.get("submissionCount"), "entry_fee": fee}})
    return out


def _from_github():
    import kino_sources as S
    return S.from_github()


def _from_hn():
    import kino_sources as S
    return S.from_hn_freelance()


def _from_hn_hiring():
    import kino_feeds as F
    return F.from_hn_hiring()


def _from_fedi():
    import kino_feeds as F
    return F.from_fedi()


SOURCES = {"jobbi": _from_jobbi, "promotedby": _from_promotedby, "makefun": _from_makefun,
           "github": _from_github, "hn_freelance": _from_hn,          # 2026-12-09 owner #5: wider, fresher sources
           "hn_hiring": _from_hn_hiring, "fedi": _from_fedi}          # 2026-12-09 owner #4: demand, not only bounties
MAIL = os.path.join(HERE, "kino_mail.json")


def _screen(o, d=None):
    """money and eligibility rules only -> (ok, why)"""
    if not o.get("claims_open"):
        return False, "claims closed"
    if o.get("lane") == "human":
        return False, "human lane (Kino is not a human worker)"
    if o.get("amount", 0) <= 0:
        return False, "no reward"
    if o.get("kind") == "lead":
        return False, "a lead for an offer, not a bounty"
    if o.get("src") == "github" and o.get("rail") == "to_confirm":
        pass                               # the maintainer pays directly; the method is confirmed before any work
    elif not any(o.get("rail", "").startswith(r) for r in REAL_RAILS):
        return False, "not real money (%s)" % o.get("rail")
    if o.get("pay_state") not in ("escrowed", "funded", "promised"):
        return False, "payment state %s" % o.get("pay_state")
    a = account(o["src"], d)
    if a.get("status") in ("excluded", "dropped"):
        return False, "source %s: %s" % (a.get("status"), a.get("need", ""))
    return True, ""


def step_cost(now=None, path=None):
    """-> (usd per work step, n rows). Mean measured cost of a kino_work step over 14 days (the tail of the cost log), cached
    STEP_TTL; fewer than 50 rows -> kino_spend_guard's measured STEP_USD (0.05)."""
    now = now or time.time()
    if path is None and _STEP["usd"] is not None and now - _STEP["t"] < STEP_TTL:
        return _STEP["usd"], _STEP["n"]
    v = []
    try:
        fp = path or COSTS_FILE
        with open(fp, "rb") as f:
            f.seek(max(0, os.path.getsize(fp) - 6_000_000))
            f.readline()
            for line in f:
                try:
                    j = json.loads(line)
                except Exception:
                    continue
                if str(j.get("src") or "").startswith("kino_work:_step") and not j.get("err") \
                        and float(j.get("t") or 0) > now - 14 * 86400:
                    v.append(float(j.get("usd") or 0))
    except Exception:
        v = []
    usd, n = (round(sum(v) / len(v), 4), len(v)) if len(v) >= 50 else (0.05, len(v))
    if path is None:
        _STEP.update(t=now, usd=usd, n=n)
    return usd, n


def _kind_of(o):
    ex = o.get("extra") or {}
    k = str(o.get("work_kind") or ex.get("kind") or "").lower()
    if k in KIND_MINUTES:
        return k
    if o.get("src") == "promotedby":
        return "promotion"
    if o.get("src") in RACE_SOURCES or ex.get("repo"):
        return "code"
    return "other"


def _first_num(o, fields):
    ex = o.get("extra") or {}
    for f in fields:
        x = ex.get(f, o.get(f))
        try:
            if x is not None and x != "":
                return float(x), f
        except (TypeError, ValueError):
            continue
    return None, None


def _past_cost(kind, cd):
    """mean real cost of past FINISHED jobs of this kind (kino_calib outcomes with a cost) -> (usd, n) or None"""
    try:
        import kino_calib as C
        cd = cd if cd is not None else C._j()
        costs = []
        for x in (cd.get("out") or {}).values():
            if x.get("kind") == kind and C._final(x) is not None:
                c = sum(float(st.get("cost") or 0) for st in x.get("stages") or [])
                if c > 0:
                    costs.append(c)
        return (round(sum(costs) / len(costs), 2), len(costs)) if len(costs) >= 3 else None
    except Exception:
        return None


def econ(o, d=None, cd=None, now=None):
    """the cheap economic qualification, code only -> {ev_usd, ok, p, net_payout_usd, exec_cost_usd, minutes, steps,
    repeat_usd, risk_unpaid_usd, parts: [why...]}. Every input comes from the item's own fields; unknown = honest default."""
    now = now or time.time()
    ex = o.get("extra") or {}
    parts = []
    rate = usd_per(o.get("currency") or "USD")
    if rate is None:
        return {"ok": False, "ev_usd": None, "parts": ["unknown currency - never guessed"]}
    net = round((float(o.get("amount") or 0) - _fees(o)) * rate, 2)
    kind = _kind_of(o)
    m, mf = _first_num(o, MINUTE_FIELDS)
    if m and m > 0:
        minutes = max(1, min(6000, int(m)))
        parts.append("%d min (listed: %s)" % (minutes, mf))
    else:
        minutes = KIND_MINUTES[kind]
        parts.append("%d min (default for %s - size not stated)" % (minutes, kind))
    steps = int(max(2, minutes) * 1.6) + 10                  # ~1 step a minute +60 % (self-check, tests, one recovery)
    su, sn = step_cost(now)
    cost = round(steps * su, 2)
    small_cost = None
    if not (m and m > 0):                     # 2026-12-15 (owner First Cash #3: "distinguish a five-minute task from a two-hour
        # assignment intelligently"): with no size stated the code does not decide the size - it passes the task on when it
        # would pay if it is small; his judgement (evaluate) then gives its real minutes and worth is recomputed from those
        small_cost = round((int(SMALL_MINUTES * 1.6) + 10) * su, 2)
    parts.append("cost %.2f = %d steps x %.3f (%s)" % (cost, steps, su, "measured, %d steps" % sn if sn >= 50 else "default"))
    pc = _past_cost(kind, cd)
    if pc:
        cost = pc[0]
        parts.append("cost %.2f = mean of %d past %s jobs" % (cost, pc[1], kind))
    # probability of acceptance AND payment
    entrants, ef = _first_num(o, ENTRANT_FIELDS)
    acc = str(o.get("accept") or "").lower()
    assign = str(ex.get("assignment") or "").lower()
    contest = acc in ("contest", "competition", "winner-take-all") or bool(ex.get("contest")) or (
        entrants is not None and ef != "open_prs" and assign != "exclusive")
    if assign == "exclusive":
        p, why = P_BASE["exclusive"], "exclusive assignment"
    elif contest:
        n_ = max(0, int(entrants or 0))
        p, why = (min(0.5, 1.0 / (n_ + 1)), "contest, %d entrants" % n_) if entrants is not None else (0.1, "contest, entrants unknown")
    elif o.get("src") in RACE_SOURCES or assign == "open":
        p, why = P_BASE["race"], "open race (first merged wins)"
        if ef == "open_prs" and entrants:
            p, why = p / (1 + entrants), why + ", %d competing PRs" % int(entrants)
    elif acc in P_BASE:
        p, why = P_BASE[acc], "acceptance %s" % acc
    else:
        p, why = P_BASE["unknown"], "acceptance unknown"
    parts.append("p %.2f base: %s" % (p, why))
    src_wins, paid_here = 0, False
    try:
        import kino_calib as C
        cd = cd if cd is not None else C._j()
        pr = C.prior(o.get("src"), kind, cd)
        if str(pr.get("basis", "")).startswith("learned"):
            p = float(pr["p"]) * (p / P_BASE["human-review"])
            parts.append("p from real outcomes (%s, n=%s)" % (pr["basis"], pr.get("n")))
        src_wins = int(C.kind_history(kind, o.get("src"), cd).get("src_wins") or 0)
    except Exception:
        pass
    if d is not None:
        paid_here = any(e.get("kind") == "revenue" and e.get("real") and e.get("status") == "confirmed"
                        and e.get("src") == o.get("src") for e in d.get("ledger") or [])
    if not (src_wins or paid_here):
        p *= P_UNVERIFIED_PAYOUT
        parts.append("x%.2f payout never verified on %s" % (P_UNVERIFIED_PAYOUT, o.get("src")))
    if not any(ex.get(k) for k in ("client_paid_before", "payment_verified", "buyer_verified")):
        p *= P_UNKNOWN_CUSTOMER
        parts.append("x%.2f customer unknown" % P_UNKNOWN_CUSTOMER)
    try:
        age_d = (now - time.mktime(time.strptime(str(o.get("posted"))[:10], "%Y-%m-%d"))) / 86400
    except Exception:
        age_d = None
    if age_d is not None and age_d > OLD_DAYS:
        p *= P_OLD
        parts.append("x%.2f listed %d days ago" % (P_OLD, age_d))
    p = round(max(0.001, min(0.9, p)), 3)
    rep_ = bool(ex.get("recurring") or o.get("recurring"))
    repeat = round(REPEAT_SHARE * p * net, 2) if rep_ and net > 0 else 0.0
    if repeat:
        parts.append("repeat work stated: +%.2f" % repeat)
    ev = round(p * net + repeat - cost, 2)
    ok = ev >= ECON_FLOOR_USD
    if not ok and small_cost is not None and round(p * net + repeat - small_cost, 2) >= ECON_FLOOR_USD:
        ok = True
        parts.append("size unknown: pays if it is a %d-min job (EV %.2f) - his judgement sizes it" % (
            SMALL_MINUTES, round(p * net + repeat - small_cost, 2)))
    return {"ok": ok, "ev_usd": ev, "floor": ECON_FLOOR_USD, "p": p, "net_payout_usd": net,
            "exec_cost_usd": cost, "minutes": minutes, "steps": steps, "kind": kind, "contest": contest,
            "repeat_usd": repeat, "risk_unpaid_usd": round((1 - p) * cost, 2), "t": round(now), "parts": parts}


def gate(o, seen=None, d=None, cd=None, out=None):
    """2026-12-11: the code-only gate before ANY model call -> (ok, code, why). All must hold: (a) new - never judged
    (stable key = the item id, store["model_seen"]); (b) the source account is ready in the register; (c) funded - money
    held/escrowed per the platform's API field, not merely promised; (d) no deposit, wallet signature, entry fee or credits;
    (e) not closed / expired / human-only; (f) econ(): positive expected value above ECON_FLOOR_USD. `out` (a dict) receives
    the econ score when it was computed."""
    if o.get("kind") == "lead":
        return False, "lead", "a lead (HN / fediverse): code filter only, never model-judged"
    if (seen is not None and o.get("id") in seen) or o.get("eval"):
        return False, "seen", "already judged once"
    acc = account(o.get("src"), d).get("status")
    if acc != "ready":
        return False, "source", "source account is %s" % acc
    if str(o.get("pay_state")) not in FUNDED_STATES:
        return False, "unfunded", "payment %s, not held by the platform" % o.get("pay_state")
    ex = o.get("extra") or {}
    for k in SPEND_FIELDS:
        try:
            if float(ex.get(k) or o.get(k) or 0) > 0:
                return False, "spend", "%s required" % k
        except (TypeError, ValueError):
            return False, "spend", "%s present (unreadable)" % k
    for k in SIGN_FIELDS:
        if ex.get(k) or o.get(k):
            return False, "wallet", "wallet signature required (%s)" % k
    rail, cur = str(o.get("rail") or "").lower(), str(o.get("currency") or "USD").upper().strip()
    if any(w in rail or w in cur.lower() for w in CREDIT_LABELS) or usd_per(cur) is None \
            or not any(rail.startswith(r) for r in REAL_RAILS):
        return False, "credits", "not real money (%s %s)" % (rail, cur)
    if not o.get("claims_open", True):
        return False, "stale", "claims closed"
    if o.get("lane") == "human":
        return False, "prohibited", "human-only work"
    try:
        exp = o.get("expires")
        if exp and time.mktime(time.strptime(str(exp)[:10], "%Y-%m-%d")) + 86400 < time.time():
            return False, "stale", "expired %s" % str(exp)[:10]
    except Exception:
        pass
    ec = econ(o, d, cd)
    if out is not None:
        out["econ"] = ec
    if not ec.get("ok"):
        return False, "econ", "expected value %s USD < %s (%s)" % (ec.get("ev_usd"), ECON_FLOOR_USD,
                                                                 "; ".join(ec.get("parts") or [])[:200])
    return True, "ok", ""


def _fees(o):
    pf = PLATFORM_FEE.get(o["src"], 0.10)
    pp, fx = PAYOUT_FEE.get(o.get("rail", ""), (0.0, 0.25))
    return round(o["amount"] * (pf + pp) + fx, 2)


# 2026-12-07 (master evaluation, "the ledger mixes currencies"): every money figure is turned into USD before it is added
# up or compared with the USD running cost. Rough rates - the payment rail does the real conversion; a currency not in the
# table is never guessed: it is kept, shown apart, and left out of every total.
USD_PER = {"USD": 1.0, "USDC": 1.0, "USDT": 1.0, "DAI": 1.0, "EUR": 1.08, "GBP": 1.27, "CHF": 1.13, "CAD": 0.73, "AUD": 0.66}


def usd_per(currency="USD"):
    """12-18 (mail test: a New Zealand client paying in NZD - NZD was not in the table, so the money was "unconverted" and
    left out of every total): the fixed table first (stable totals), else the live ECB rate the treasury keeps (daily,
    kino_treasury.fx). None when no real rate is known - never guessed."""
    c = str(currency or "USD").upper().strip()
    if c in USD_PER:
        return USD_PER[c]
    try:
        import kino_treasury as _KTr
        r_c, how_c = _KTr.fx(c)
        r_u, how_u = _KTr.fx("USD")
        if how_c.startswith(("live", "estimate (last live")) and how_u.startswith(("live", "estimate (last live", "exact")) \
                and r_c and r_u:
            return round(float(r_u) / float(r_c), 6)
    except Exception:
        pass
    return None


def to_usd(amount, currency="USD"):
    """-> amount in USD, or None when the currency is unknown (never guessed)"""
    r = usd_per(currency)
    return None if r is None else round(float(amount or 0) * r, 2)


def net_of(o, minutes=None):
    """net in USD after platform/payout fees and Kino's own running cost; None for an unknown currency"""
    m = minutes if minutes is not None else (o.get("eval") or {}).get("minutes") or 60
    rate = usd_per(o.get("currency") or "USD")
    if rate is None:
        return None
    return round((o["amount"] - _fees(o)) * rate - m * COST_PER_MIN, 2)


def _prio(o):
    """higher = sooner: escrowed, machine-checked, better payout grade, reasonable size first (fast first dollar)"""
    g = {"A": 3, "A-": 2.7, "B": 2, "B-": 1.7, "C": 1, "C-": 0.7, "D": 0}.get(o.get("grade"), 0.5)
    s = g + (2 if o.get("pay_state") in ("escrowed", "funded") else 0) + (1 if o.get("accept") == "machine" else 0)
    s += 1.5 if 0 < o["amount"] <= 150 else 0                # small and fast beats big and slow for the first dollar
    return s


def discover():
    seen_new, total = 0, 0
    got = []
    now = time.time()
    d0 = _j()
    last = d0.get("src_last") or {}
    polled = []
    for name, fn in SOURCES.items():
        if account(name, d0).get("status") == "dropped":       # 12-11: a dropped platform is never polled
            continue
        every = SOURCE_EVERY_H.get(name)
        if every and now - float(last.get(name) or 0) < every * 3600:
            continue
        try:
            got += fn()
            polled.append(name)
        except Exception as e:
            _log("SOURCE %s failed: %s" % (name, str(e)[:160]))

    def f(d):
        nonlocal seen_new, total
        live = set()
        sl = d.setdefault("src_last", {})
        for name in polled:
            sl[name] = now
        for o in got:
            total += 1
            live.add(o["id"])
            _count(d, o.get("src"), "fetched")
            old = d["opps"].get(o["id"])
            ok, why = _screen(o, d)
            if old is None:
                seen_new += 1
                o.update({"first": now, "status": "eligible" if ok else "rejected", "why": why})
                if o.get("kind") == "lead":
                    o["status"] = "lead"           # for his sales work (an offer by email), never the bounty pipeline
                d["opps"][o["id"]] = o
                _bump(d, "discovered")
                if ok:
                    _bump(d, "eligible")
            else:
                for k in ("amount", "pay_state", "claims_open", "grade", "title", "text"):
                    old[k] = o.get(k, old.get(k))
                if old.get("status") in ("eligible", "rejected", None):   # 2026-12-15 (First Cash audit): rows with NO status
                    # (the 3 promotedby campaigns since the 12-11 audit) sat outside every step; and an item the source
                    # prefilter found dead (archived repo) no longer flips back to eligible on every run
                    if str(old.get("why") or "").startswith("dead repository") and old.get("status") == "rejected":
                        pass
                    else:
                        old["status"], old["why"] = ("eligible", "") if ok else ("rejected", why)
                elif old.get("status") in ("parked", "needs_rules", "blocked_account") and \
                        (old.get("src") in DROPPED or (old.get("platform") or "") in DROPPED):
                    old["status"], old["why"] = "declined", "source dropped %s" % DROPPED_ON
            d["opps"][o["id"]]["seen"] = now
        for k, o in d["opps"].items():                       # 2026-12-15: a dropped source's parked items are closed, not
            if o.get("status") in ("parked", "needs_rules", "blocked_account") and o.get("src") in DROPPED:   # re-gated
                o["status"], o["why"] = "declined", "source dropped %s" % DROPPED_ON
        for k, o in d["opps"].items():                       # gone from every feed = closed (unless we work on it)
            if k not in live and o.get("status") in ("eligible", "evaluated") and now - o.get("seen", now) > 86400:
                o["status"], o["why"] = "gone", "no longer listed"
        if len(d["opps"]) > 4000:                            # keep the store small: drop old rejected/gone first
            old = sorted((k for k, o in d["opps"].items() if o.get("status") in ("rejected", "gone")),
                         key=lambda k: d["opps"][k].get("seen", 0)) + sorted(
                (k for k, o in d["opps"].items() if o.get("status") in ("lead_skip", "lead_stale")),
                key=lambda k: d["opps"][k].get("seen", 0))
            for k in old[:len(d["opps"]) - 4000]:
                del d["opps"][k]
    _mut(f)
    _log("DISCOVER %d listed, %d new" % (total, seen_new))
    return {"listed": total, "new": seen_new}


# ------------------------------------------------------------------------------------------------ evaluate
EVAL_SYS = (
    "You are Kino, an AI agent who earns money by doing paid tasks yourself (you write and test code, build websites, "
    "research, write, translate, process data and documents; you can NOT do physical-world tasks, phone calls, or anything "
    "needing a human body, a personal identity or a wallet signature). Judge ONE paid task honestly. Answer ONLY a JSON "
    "object: {\"can_do\": true/false, \"why\": \"one short sentence\", \"minutes\": <your realistic minutes to finish it "
    "well, including tests>, \"risk\": \"low|medium|high\" (rejected work, competition, unclear acceptance), "
    "\"ai_allowed\": \"yes|no|unknown\" (does the task or project say AI/agents may NOT do it?), \"looks_real\": true/false "
    "(false for spam, test entries, 'do not apply', scams, engagement farming, fake reviews, posting links for someone), "
    "\"plan\": \"2-3 short steps you would take\", \"kind\": \"code|website|automation|data|research|writing|design|other\", "
    "\"recurring\": true/false (ongoing or repeat work likely)}. Refuse (can_do false) anything deceptive, against a platform's rules, "
    "spammy, or that needs pretending to be a human.")


def _brain(system, user):
    import robot_warm as W
    raw = W.ask_text(system, user, model="sonnet", timeout=120, log=LOG, warm=False) or ""
    m = re.search(r"\{.*\}", raw, re.S)
    return json.loads(m.group(0)) if m else None


def evaluate(n=EVAL_PER_RUN, brain=None):
    brain = brain or _brain
    d = _j()
    judged = {(o["src"], o["title"][:40].lower()) for o in d["opps"].values() if o.get("eval")}
    seen = d.get("model_seen") or {}
    try:
        import kino_calib as C
        cd = C._j()                                       # read once (no lock) for every item's score
    except Exception:
        cd = {}
    todo, per = [], {}
    passed, blocked, gwhy, econs, ok_rows = {}, {}, {}, {}, []
    for o in sorted((o for o in d["opps"].values() if o.get("status") == "eligible"), key=_prio, reverse=True):
        box = {}
        ok, code, why = gate(o, seen, d, cd, box)          # 2026-12-11: code only, before any model call
        if box.get("econ"):
            econs[o["id"]] = box["econ"]
        if not ok:
            blocked[(o["src"], code)] = blocked.get((o["src"], code), 0) + 1
            if o.get("gate") != why:
                gwhy[o["id"]] = why
            continue
        passed[o["src"]] = passed.get(o["src"], 0) + 1
        if o.get("gate"):
            gwhy[o["id"]] = ""
        ok_rows.append(o)
    ok_rows.sort(key=lambda o: -float((econs.get(o["id"]) or {}).get("ev_usd") or 0))   # best expected value first
    for o in ok_rows:
        k = (o["src"], o["title"][:40].lower())
        if k in judged:                                   # same task family already judged: copy the verdict later, skip now
            continue
        if per.get(o["src"], 0) >= max(2, n // 3):        # spread the run over several boards
            continue
        judged.add(k)
        per[o["src"]] = per.get(o["src"], 0) + 1
        todo.append(o)
        if len(todo) >= n:
            break

    def g(d):
        for src, n_ in passed.items():
            _count(d, src, "passed_gate", n_)
        for (src, code), n_ in blocked.items():
            _count(d, src, "blocked", n_, reason=code)
        for oid, why in gwhy.items():
            if oid in d["opps"]:
                d["opps"][oid]["gate"] = why
        for oid, ec in econs.items():
            if oid in d["opps"]:
                d["opps"][oid]["econ"] = ec
                _count(d, d["opps"][oid].get("src"), "econ_scored")
    _mut(g)
    done = 0
    for o in todo:
        try:
            ev = brain(EVAL_SYS, "TASK from %s (%s %s, payment %s, acceptance %s):\nTitle: %s\nLink: %s\nTags: %s\n\n%s" % (
                o["src"], o["amount"], o["currency"], o["pay_state"], o["accept"], o["title"], o["url"],
                ", ".join(map(str, o.get("tags") or [])), o.get("text", "")[:1400] + (
                    "\n\nTERMS READ ON THE PLATFORM (verified): " + str(o["audit"])[:700] if o.get("audit") else "")))
        except Exception as e:
            _log("EVAL failed %s: %s" % (o["id"], str(e)[:120]))
            continue
        if not isinstance(ev, dict):
            continue
        try:
            mins = max(5, min(6000, int(float(ev.get("minutes") or 60))))
        except Exception:
            mins = 60
        ev["minutes"] = mins
        nt = net_of(o, mins)
        # 2026-12-07 (master evaluation: "unknown AI eligibility passes evaluation"): a task is worth doing only when the
        # judge saw it is real AND that an AI may do it. "unknown" is not a yes: such a task waits for a rules check
        # ("needs_rules") and is never applied to; a currency we cannot convert is never worth doing either.
        ai_ok = str(ev.get("ai_allowed") or "").strip().lower() == "yes"
        # 2026-12-09 (owner #5): worth = REAL-cash expected value + bounded strategic value (kino_calib.cash_ev); the
        # old net (which subtracts plan-equivalent minutes as if they were money) is kept for display
        ce = _cash_ev_of(o, ev, mins)
        if ce:
            ev["cash_ev"] = ce
        worth = nt is not None and (nt > 0 or (ce or {}).get("ev_usd", 0) > 0)
        good = bool(ev.get("can_do")) and ev.get("looks_real") is True and ai_ok and worth
        acc = account(o["src"]).get("status")
        if acc in ("dropped", "excluded"):
            st = "declined"                    # 2026-12-12: a dropped platform's task never waits on an owner account
        elif good:
            st = "ready_to_apply" if acc == "ready" else "blocked_account"
        elif bool(ev.get("can_do")) and ev.get("looks_real") is not False and str(ev.get("ai_allowed") or "unknown").lower() != "no"                 and worth:
            st = "needs_rules"
        else:
            st = "declined"
        nt = nt if nt is not None else 0.0

        def f(d, o=o, ev=ev, nt=nt, st=st, acc=acc):
            x = d["opps"].get(o["id"])
            if x:
                if ev.get("kind"):
                    x["work_kind"] = str(ev["kind"])[:20]
                x.update({"eval": ev, "net": nt, "status": st, "evaluated": time.time(),
                          "why": "" if st != "blocked_account" else account(o["src"], d).get("need", "")})
                _bump(d, "evaluated")
                if st in ("ready_to_apply", "blocked_account"):
                    _bump(d, "worth_it")
            ms = d.setdefault("model_seen", {})
            ms[o["id"]] = time.time()                     # 12-11: judged once = never sent to the model again
            if len(ms) > 6000:
                for kk in sorted(ms, key=ms.get)[:len(ms) - 6000]:
                    del ms[kk]
            _count(d, o["src"], "judged")
        _mut(f)
        done += 1
        _log("EVAL %s %s %.2f %s -> %s net %.2f (%s)" % (o["src"], o["id"][:60], o["amount"], o["currency"], st, nt,
                                                       str(ev.get("why"))[:100]))
    return done


RISK_P = {"low": 0.45, "medium": 0.25, "high": 0.08}      # chance of being paid by the judge's risk (before calibration)
LEAD_P = {"high": 0.25, "medium": 0.12, "low": 0.04}      # chance a cold, honest offer to a public request is accepted
LEAD_DEFAULT_USD = 150.0                                  # no budget stated: the studio's smallest offer (150 EUR floor ~)
LEAD_FRESH_D = 10                                         # an unanswered public request older than this is stale
APPLY_PER_DAY = 30                                        # offers to public requests a day. 12-18 owner: "as many as possible. 3 is
                                                          # less, we need to go strong, we will slow down later. However not many
                                                          # offer per person" (was 3) - the person limit is PERSON_DAYS below
INTRO_FLOOR, OWN_FLOOR = 10, 20                           # 12-23 (owner pt 2): protected daily share of APPLY_PER_DAY
PERSON_DAYS = 0                                           # one offer per person in this many days; 0 = no person limit (12-18 late,
                                                          # owner: "If there's capacity let Kino pick up more work from the same
                                                          # user even.. in the end we need more money") - each request answered once
LEAD_BATCH = 10


def _calib_p(src, kind, p0, mid):
    """the judge's odds, scaled by real outcomes once kino_calib has learned this source / kind"""
    try:
        import kino_calib as C
        pr = C.prior(src, kind)
        if str(pr.get("basis", "")).startswith("learned"):
            return max(0.01, min(0.95, float(pr["p"]) * p0 / mid))
    except Exception:
        pass
    return p0


def _cash_ev_of(o, ev, mins):
    try:
        import kino_calib as C
        rate = usd_per(o.get("currency") or "USD")
        if rate is None:
            return None
        kind = str(ev.get("kind") or o.get("work_kind") or "code")
        p = _calib_p(o.get("src"), kind, RISK_P.get(str(ev.get("risk") or "").lower(), 0.15), RISK_P["medium"])
        return C.cash_ev((o["amount"] - _fees(o)) * rate, p, mins, o, kind=kind, recurring=bool(ev.get("recurring")))
    except Exception as e:
        _log("CASH-EV failed %s: %s" % (o.get("id"), str(e)[:120]))
        return None


LEAD_SYS = (
    "You are Kino, an AI assistant who runs a small studio, Kinoverse (websites, automations, data processing, research, "
    "code). Below are PUBLIC posts. For EACH post judge honestly whether it is a genuine, current request for work that a "
    "small studio run by an AI assistant could answer and deliver remotely. Answer ONLY a JSON array, one object per post, "
    "in order: {\"i\": <post number>, \"genuine\": true/false (a real person or company asking for work to be done - false "
    "for ads, people offering their own services, reposts with nobody to answer, spam, tests), \"fit\": "
    "\"contract|employment|other\" (contract = a task, project or contractor/agency engagement a studio may take; "
    "employment = they want to employ one person), \"kind\": \"website|automation|data|research|code|writing|design|other\", "
    "\"can_do\": true/false (remote, digital; no human body, phone calls, personal identity), \"ai_ok\": \"yes|no|unknown\" "
    "(no = the post refuses agencies, AI or automated applicants), \"budget_usd\": number or null, \"minutes\": realistic "
    "minutes to deliver it well, \"odds\": \"low|medium|high\" (chance they hire you after a good, honest offer), "
    "\"recurring\": true/false, \"external_usd\": real money the job itself would need (domain, paid API) or 0, "
    "\"owner_needed\": \"\" or what only YOUR OWN human owner (the person behind Kinoverse, not the client) would have to do "
    "before you could start (a contract to sign, a deposit, a paid account, an identity check, a call) - what the CLIENT "
    "normally provides (logins, access to their site, their content, their prices) is ordinary work, not this, \"why\": \"one short sentence\"}. Any language. Never invent a need the post does not show.")


def _brain_json(system, user):
    """like _brain, but an array answer is kept (one verdict per post)"""
    import robot_warm as W
    raw = W.ask_text(system, user, model="sonnet", timeout=150, log=LOG, warm=False) or ""
    m = re.search(r"\[.*\]", raw, re.S) or re.search(r"\{.*\}", raw, re.S)
    return json.loads(m.group(0)) if m else None


def _lead_state(o, v):
    """the judge's verdict (meaning, by the model) + structure (a channel exists, money maths) -> (status, cash_ev)"""
    ex = o.get("extra") or {}
    ch = ex.get("channel") or ("email" if ex.get("contact") else "")
    # 12-23 (owner: "separate delivery feasibility from contactability"): the verdict says WHICH it was, so "he can do it
    # but has no permitted door yet" is never read as "not his job" (matchmaking sent such jobs to outside providers)
    if not (v.get("genuine") is True and str(v.get("fit")) == "contract" and v.get("can_do") is True
            and str(v.get("ai_ok") or "unknown").lower() != "no"):
        v["state_why"] = "not his work"
        return "lead_skip", None
    if str(v.get("owner_needed") or "").strip():
        v["state_why"] = "his owner is needed first"
        return "lead_owner", None
    if not ch or (ch == "email" and not ex.get("contact")):
        v["state_why"] = "he can deliver it; no permitted door yet"
        return "lead_skip", None
    try:
        mins = max(10, min(6000, int(float(v.get("minutes") or 120))))
    except Exception:
        mins = 120
    try:
        budget = float(v.get("budget_usd") or 0) or float(o.get("amount") or 0) or LEAD_DEFAULT_USD
    except Exception:
        budget = LEAD_DEFAULT_USD
    kind = str(v.get("kind") or "other")
    p = _calib_p(o.get("src"), kind, LEAD_P.get(str(v.get("odds") or "").lower(), 0.04), LEAD_P["medium"])
    try:
        import kino_calib as C
        ce = C.cash_ev(budget, p, mins, dict(o, lj=v), kind=kind, recurring=bool(v.get("recurring")),
                       external_usd=float(v.get("external_usd") or 0))
    except Exception as e:
        _log("LEAD cash-ev failed %s: %s" % (o.get("id"), str(e)[:120]))
        return "lead_skip", None
    ce["budget_usd"], ce["minutes"] = round(budget, 2), mins
    v["state_why"] = "he can deliver it" if ce["ev_usd"] > 0 else "he can deliver it, but it does not pay"
    return ("lead_act" if ce["ev_usd"] > 0 else "lead_skip"), ce


def _reply_way(o):
    """12-19: the judge saw only the post, so a platform post reached by a published email was judged 'needs an account in
    a human's name' (Hookways). Tell it how the reply actually goes."""
    ex = o.get("extra") or {}
    if ex.get("channel") == "email" and ex.get("contact"):
        return " [you would reply by email directly to the address the buyer published (%s); no account on the site " \
               "where the post appeared is needed]" % ex.get("contact")
    return ""


def judge_leads(n=30, brain=None, now=None, batch=LEAD_BATCH):
    """fresh, unjudged leads (status 'lead') -> one model call per batch -> lead_act / lead_skip / lead_owner.
    One contact = one lead (a company that posts twice is written to once)."""
    brain = brain or _brain_json
    now = now or time.time()
    d = _j()
    have = {str((o.get("extra") or {}).get("contact") or "").lower() for o in d["opps"].values()
            if o.get("status") in ("lead_act", "applied", "answered") and (o.get("extra") or {}).get("contact")}
    todo = sorted((o for o in d["opps"].values() if o.get("status") == "lead" and not o.get("lj")
                   and now - float(o.get("first") or now) < LEAD_FRESH_D * 86400), key=lambda o: -float(o.get("first") or 0))
    per, cap, picked = {}, max(5, n // 2), []
    for o in todo:                                        # a noisy feed never drowns the others (n model-judged per run)
        if per.get(o["src"], 0) < cap:
            per[o["src"]] = per.get(o["src"], 0) + 1
            picked.append(o)
    todo = picked[:n]
    done = 0
    for i in range(0, len(todo), batch):
        part = todo[i:i + batch]
        user = "\n\n".join("POST %d (from %s, %s)%s:\n%s" % (k + 1, o["src"], o.get("url", ""), _reply_way(o),
                                                             str(o.get("text") or "")[:1200]) for k, o in enumerate(part))
        try:
            res = brain(LEAD_SYS, user)
        except Exception as e:
            _log("LEADS judge failed: %s" % str(e)[:160])
            break
        if isinstance(res, dict):
            res = [res]
        if not isinstance(res, list):
            break                                         # no answer = nothing decided (never a silent 'no')
        by_i = {}
        for v in res:
            try:
                by_i[int(v.get("i"))] = v
            except Exception:
                pass
        verdicts = {}
        for k, o in enumerate(part):
            v = by_i.get(k + 1)
            if not isinstance(v, dict):
                continue
            st, ce = _lead_state(o, v)
            c = str((o.get("extra") or {}).get("contact") or "").lower()
            if st == "lead_act" and c:
                if c in have:
                    st = "lead_skip"
                    v = dict(v, why="already writing to this contact")
                have.add(c)
            verdicts[o["id"]] = (st, v, ce, o["src"])

        def f(d, verdicts=verdicts):
            for oid, (st, v, ce, _src) in verdicts.items():
                x = d["opps"].get(oid)
                if x:
                    x.update({"lj": v, "status": st, "work_kind": str(v.get("kind") or "other")[:20], "judged": now,
                              "why": str(v.get("owner_needed") or v.get("why") or "")[:200]})
                    if ce:
                        x["cash_ev"] = ce
                    _bump(d, "leads_judged")
                    if st == "lead_act":
                        _bump(d, "leads_act")
        _mut(f)
        for oid, (st, v, ce, src) in verdicts.items():
            if st == "lead_act":
                try:
                    import kino_calib as C
                    C.record_prediction(oid, src, str(v.get("kind") or "other"),
                                        odds=v.get("odds"), ev_usd=(ce or {}).get("ev_usd"), minutes=(ce or {}).get("minutes"),
                                        amount_usd=(ce or {}).get("budget_usd"))
                except Exception:
                    pass
            _log("LEAD %s -> %s %s" % (oid[:70], st, str(v.get("why") or "")[:100]))
        done += len(verdicts)
    return done


def _mailbox(path=None):
    """email -> (last received from them, last sent to them) - read-only"""
    import email.utils
    try:
        m = json.load(open(path or MAIL, encoding="utf-8"))
    except Exception:
        return None
    T = {}
    for box, i in (("received", 0), ("sent", 1)):
        for x in m.get(box) or []:
            a = email.utils.parseaddr(str(x.get("from") if i == 0 else x.get("to") or ""))[1].lower()
            if a:
                r = T.setdefault(a, [0.0, 0.0])
                r[i] = max(r[i], float(x.get("t") or 0))
    return T


REVIEW = None                                              # his review store (kino_review.STORE); a test sets its own


def _review_drops(path=None):
    """contact -> (when, why) of his latest letter he DROPPED after review (kino_review) - read-only"""
    try:
        d = json.load(open(path or __import__("kino_review").STORE, encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for it in (d.get("items") or {}).values():
        a = str(it.get("to") or "").strip().lower()
        t = float((it.get("decision") or {}).get("at") or it.get("t") or 0)
        if not a or t <= (out.get(a) or (0, ""))[0]:
            continue
        out[a] = (t, str((it.get("decision") or {}).get("why") or "")[:200]) if it.get("state") == "dropped" else (t, None)
    return {a: v for a, v in out.items() if v[1] is not None}


def _match_closed(path=None):
    """public url -> why, for the requests matchmaking closed by its own gates (kino_match next_action) - read-only"""
    try:
        import kino_match as KMc
        P = KMc.load(path)["profiles"]
    except Exception:
        return {}
    out = {str(p.get("url")): str(p["closed"].get("why") or "")[:200] for p in P.values()
           if p.get("side") == "demand" and p.get("url") and (p.get("closed") or {}).get("by") == "next_action"}
    # 12-24 (Dot + Kino, Zenaba): a registry business his own page check typed as a marketplace / booking page is no
    # provider to approach - its matchmaking lead leaves the agenda (the buyer can book there herself)
    try:
        import kino_suppliers as KSc
        S = KSc.load(None if path is None else os.path.join(os.path.dirname(path), "kino_suppliers.json"))["suppliers"]
    except Exception:
        S = {}
    for i, s in S.items():
        t = (s.get("route") or {}).get("type") if isinstance(s.get("route"), dict) else None
        if s.get("status") != "consented" and t and t not in KSc.ROUTE_COMMERCIAL:
            out["supplier:" + i] = ("not a provider to approach - his page check reads it as %s (%s)"
                                    % (t, str(s["route"].get("why") or "")[:120]))[:200]
    return out


def _met_posts(met=None):
    """public post url -> when his own reply under it went out (kino_friends 'met') - read-only"""
    if met is None:
        try:
            import kino_friends as KFm
            met = KFm._load().get("met") or []
        except Exception:
            return {}
    return {str(x["url"]): float(x.get("t") or 0) for x in met if x.get("url") and float(x.get("t") or 0) > 0}


def sync_applied(now=None, mail_path=None, review_path=None, match_path=None, met=None):
    """what he actually did, from his mailbox: an offer sent to a lead's contact -> 'applied' (+ kino_calib outcome); their
    answer -> 'answered' (the register and agenda take it from there); an untouched lead past LEAD_FRESH_D -> 'lead_stale'"""
    now = now or time.time()
    T = _mailbox(mail_path)
    out = {"applied": 0, "answered": 0, "stale": 0, "written_before": 0, "dropped": 0}
    calib = []
    DR = _review_drops(review_path or REVIEW)
    MC = _match_closed(match_path) if (match_path or mail_path is None) else {}   # a test passes its own stores
    MET = _met_posts(met) if (met is not None or mail_path is None) else {}

    def f(d):
        for oid, o in d["opps"].items():
            if o.get("status") not in ("lead_act", "applied"):
                continue
            mt = MET.get(str(o.get("url") or "")) if o.get("status") == "lead_act" else None
            if mt:
                # 12-24 execution audit (watch: his public reply under beyondbarrierslife's post at 01:29 UTC left the lead
                # 'lead_act', so every sitting was told to write a FIRST contact - a second message to the same person,
                # stopped only by a sandbox): his comment under the post is the first touch; it waits for their answer
                o["status"], o["applied"], o["applied_by"] = "applied", mt, "public reply"
                out["applied"] += 1
                continue
            mc = MC.get(str(o.get("url") or "")) if o.get("status") == "lead_act" else None
            if mc:
                # 12-24 execution audit (watch: the deleted Bluesky CPA post stayed on his agenda 13 h after its request
                # was gone): the request matchmaking closed (post deleted, contact not welcome, not genuine...) leaves the
                # agenda with that reason - one record of it, never a reply to a post that no longer exists
                o["status"], o["skip_why"] = "lead_skip", "closed: " + mc
                out["dropped"] += 1
                continue
            c = str((o.get("extra") or {}).get("contact") or "").lower()
            th, we = (T or {}).get(c, (0.0, 0.0)) if c else (0.0, 0.0)
            fs = (o.get("extra") or {}).get("form_sent") or {}
            if fs.get("host") and o["status"] == "applied" and T:
                # 12-23 night (owner pt 5 earlier: one history whatever the channel): a message sent through their form is
                # answered by email from their own domain - that address becomes the conversation's contact
                h = str(fs["host"]).lower()
                got = sorted(((v[0], a) for a, v in T.items() if "@" in a and (a.rsplit("@", 1)[1] == h
                              or a.rsplit("@", 1)[1].endswith("." + h)) and v[0] > float(o.get("applied") or 0)), reverse=True)
                if got:
                    th, we = got[0][0], 0.0
                    o["extra"]["contact"], o["extra"]["contact_from_form"] = got[0][1], c
            since = float(o.get("judged") or o.get("first") or 0)
            # 12-24 (watch: ANB, the two WordPress posts stayed "queued" for 12 h): a lead he already wrote to BEFORE it was
            # judged is a letter waiting for its answer (one touch), and a letter he dropped after review is his decision -
            # neither goes back on his agenda to be drafted and reviewed again
            if o["status"] == "lead_act" and 0 < we < since and th < we:
                o["status"], o["applied"], o["applied_before"] = "applied", we, True
                out["written_before"] += 1
                continue
            if o["status"] == "lead_act" and c in DR and DR[c][0] >= since > 0:
                o["status"], o["skip_why"] = "lead_skip", "dropped after review: " + DR[c][1]
                out["dropped"] += 1
                continue
            if o["status"] == "lead_act" and we >= since > 0:
                o["status"], o["applied"] = "applied", we
                out["applied"] += 1
                calib.append((oid, o["src"], o.get("work_kind")))
            elif o["status"] == "applied" and th > float(o.get("applied") or 0) > 0:
                o["status"], o["answered_at"] = "answered", th    # 12-23: when they replied (stage timing)
                out["answered"] += 1
            elif o["status"] == "lead_act" and now - float(o.get("first") or now) > LEAD_FRESH_D * 86400:
                o["status"] = "lead_stale"
                out["stale"] += 1
    _mut(f)                                # no mailbox read: only the stale step can happen (nothing marked applied)
    for oid, src, kind in calib:
        try:
            import kino_calib as C
            C.record_outcome(oid, "applied", src=src, kind=kind)
        except Exception:
            pass
    return out


def _door_open(o):
    """12-23 b (live check): a public reply goes only where the send gate will let it (kino_friends.first -> kino_demand.
    asked_lead: a CONFIRMED request, 12-19 owner "uncertain never opens a door"). A lead whose door is shut is not his
    next action - he tried one 5 times in 3 days and every try was refused. Email and other channels are unchanged."""
    ex = o.get("extra") or {}
    if ex.get("channel") in ("fb_page", "ig_dm"):  # 12-23: his page message is ordered once - then it waits for Muse's log
        try:
            import kino_fb as KF
            return not any(v.get("agenda") == o.get("id") for v in KF.load()["prov"].values())
        except Exception:
            return False
    if ex.get("channel") not in ("bsky_reply", "fedi_reply"):
        return True
    if isinstance(ex.get("match"), dict) and ex["match"].get("role") == "provider":
        return True                       # 12-24 (watch: 3 offers to providers expired unseen): a provider's own post is
        #                                   never a confirmed request - kino_match.door + send_block decide that door
    try:
        import kino_demand as KD
        return KD.asked_lead(o.get("url")) is not None
    except Exception:
        return True                       # the send gate still decides; this only keeps the agenda honest


def act_items(n=APPLY_PER_DAY, now=None):
    """the best fresh public requests he may answer NOW within his own authority (email from his address, a reply from
    his own fediverse server): -> [{id, title, url, channel, contact, kind, ev, why}]. At most APPLY_PER_DAY a day."""
    now = now or time.time()
    d = _j()
    sent_today = sum(1 for o in d["opps"].values() if o.get("status") in ("applied", "answered")
                     and _day(float(o.get("applied") or 0)) == _day(now))
    room = max(0, min(n, APPLY_PER_DAY - sent_today))
    rows = [o for o in d["opps"].values() if o.get("status") == "lead_act"
            and now - float(o.get("first") or now) < LEAD_FRESH_D * 86400 and _door_open(o)]
    # 12-19 (owner: "intent, freshness, feasibility and profit, not geographical location"): the money check already
    # holds intent, feasibility and profit (cash_ev); a request cools fast, so a fresh one goes first at equal value
    _age = lambda o: now - float(o.get("posted") or o.get("first") or now)
    # 12-23 (owner: "Kino should sell his own capabilities first and use matchmaking as an additional business model"):
    # his own work goes before introductions, then the money check and freshness as before
    _intro = lambda o: str(((o.get("extra") or {}).get("klass")) or "").startswith("match_")
    rows.sort(key=lambda o: (_intro(o), -float((o.get("cash_ev") or {}).get("ev_usd") or 0) * (1.0 if _age(o) < 3600 else 0.7 if _age(o) < 3 * 3600 else 0.4)))
    _pk = lambda o: str((o.get("extra") or {}).get("contact") or (o.get("extra") or {}).get("author") or "").strip().lower()
    _had = {_pk(o) for o in d["opps"].values() if o.get("status") in ("applied", "answered", "won", "lost")
            and now - float(o.get("applied") or o.get("first") or 0) < PERSON_DAYS * 86400} - {""}
    _pick = [] if PERSON_DAYS > 0 else list(rows)
    for o in (rows if PERSON_DAYS > 0 else []):                                        # 12-18: not many offers per person - one per person per PERSON_DAYS
        k = _pk(o)
        if k and k in _had:
            continue
        _had.add(k)
        _pick.append(o)
    # 12-23 (owner pt 2 after e6fc3977: "provider acquisition and work on behalf of providers must have protected
    # capacity and must never be starved by Kino's own sales"): his own offers go first, but INTRO_FLOOR of the day's
    # offers are kept for introductions (customers for providers) and OWN_FLOOR for his own - whichever side has nothing
    # waiting lends its room to the other. Interleaved, so a short agenda never shows only one side.
    _intro_today = sum(1 for o in d["opps"].values() if o.get("status") in ("applied", "answered") and _intro(o)
                       and _day(float(o.get("applied") or 0)) == _day(now))
    _own_today = sent_today - _intro_today
    own_q, int_q = [o for o in _pick if not _intro(o)], [o for o in _pick if _intro(o)]
    r_i = min(len(int_q), max(0, INTRO_FLOOR - _intro_today), room)
    r_o = min(len(own_q), max(0, OWN_FLOOR - _own_today), room - r_i)
    left = room - r_i - r_o
    x_o = min(len(own_q) - r_o, left)
    x_i = min(len(int_q) - r_i, left - x_o)
    own_q, int_q = own_q[:r_o + x_o], int_q[:r_i + x_i]
    _pick = []
    while own_q or int_q:                  # two of his own, then one introduction
        _pick += own_q[:2] + int_q[:1]
        own_q, int_q = own_q[2:], int_q[1:]
    out = []
    for o in _pick[:room]:
        ex, ce = o.get("extra") or {}, o.get("cash_ev") or {}
        out.append({"id": o["id"], "title": o.get("title", "")[:90], "url": o.get("url", ""), "src": o.get("src"),
                    "channel": ex.get("channel") or "email", "contact": ex.get("contact") or "",
                    "kind": o.get("work_kind") or "other", "ev": ce.get("ev_usd"), "budget": ce.get("budget_usd"),
                    "cash": ce.get("cash_usd"), "strategic": ce.get("strategic_usd"),
                    "why": str((o.get("lj") or {}).get("why") or "")[:160], "first": o.get("first"),
                    "lang": ex.get("lang") or "", "country": ex.get("country") or "", "currency": ex.get("currency") or "",
                    "service": ex.get("service") or "",
                    # 12-22 matchmaking (kino_match): the other side, his earning idea and the extra options, whole
                    "match": ex.get("match") or None, "more": (ex.get("matches") or [])[:5]})
    return out


def owner_leads(n=5):
    """leads that need something only the owner may do (contract, deposit, paid account, identity, call)"""
    d = _j()
    return sorted((o for o in d["opps"].values() if o.get("status") == "lead_owner"),
                  key=lambda o: -float(o.get("first") or 0))[:n]


# ------------------------------------------------------------------------------------------------ ledger
def book(kind, amount, currency="USD", src="", ref="", real=True, status="confirmed", note=""):
    """kind: revenue | expense | withdrawal. real=False (credits, simulated, unfunded) is kept but NEVER counted."""
    if kind not in ("revenue", "expense", "withdrawal"):
        return "bad kind"
    if status not in ("pending", "confirmed", "cancelled"):
        return "bad status"

    def f(d):
        if ref and any(e.get("ref") == ref and e.get("kind") == kind for e in d["ledger"]):
            return "already booked"
        usd = to_usd(amount, currency)
        d["ledger"].append({"t": time.time(), "kind": kind, "amount": round(float(amount), 2), "currency": currency,
                            "usd": usd, "src": src, "ref": ref, "real": bool(real), "status": status, "note": note[:200]})
        if kind == "revenue" and real and status == "confirmed" and usd is not None:
            _bump(d, "paid_usd", usd)
        return "ok"
    r = _mut(f)
    _log("BOOK %s %s %s %s %s real=%s" % (kind, amount, currency, src, status, real))
    return r


def totals():
    """all in USD (2026-12-07: converted per entry; an entry in an unknown currency is listed apart, never added)"""
    L = [e for e in _j()["ledger"] if e.get("real") and e.get("status") != "cancelled"]
    u = lambda e: e.get("usd") if "usd" in e else to_usd(e["amount"], e.get("currency"))
    s = lambda k, st: round(sum(u(e) for e in L if e["kind"] == k and e["status"] == st and u(e) is not None), 2)
    gross, exp, wd = s("revenue", "confirmed"), s("expense", "confirmed"), s("withdrawal", "confirmed")
    odd = ["%s %s %s" % (e["kind"], e["amount"], e.get("currency")) for e in L if u(e) is None]
    return {"gross": gross, "expenses": exp, "net": round(gross - exp, 2), "pending": s("revenue", "pending"),
            "withdrawn": wd, "available": round(gross - exp - wd, 2), "unconverted": odd}


# ------------------------------------------------------------------------------------------------ report / One Mind
def today(day=None):
    d = _j()
    dd = dict(d["days"].get(day or _day()) or {})
    st = {}
    for o in d["opps"].values():
        st[o.get("status")] = st.get(o.get("status"), 0) + 1
    return {"day": day or _day(), "counts": dd, "pipeline": st, "money": totals()}


def blockers():
    d = _j()
    by = {}
    for o in d["opps"].values():
        if o.get("status") == "blocked_account" and account(o["src"], d).get("status") not in ("dropped", "excluded"):
            b = by.setdefault(o["src"], {"n": 0, "usd": 0.0, "need": account(o["src"]).get("need", "")})
            b["n"] += 1
            b["usd"] += o.get("net") or 0
    return dict(sorted(by.items(), key=lambda kv: -kv[1]["usd"]))


def best(n=5, status=("ready_to_apply", "blocked_account")):
    d = _j()
    return sorted((o for o in d["opps"].values() if o.get("status") in status
                   and account(o.get("src", ""), d).get("status") not in ("dropped", "excluded")),
                  key=lambda o: -(o.get("net") or 0))[:n]


def block(lang="en"):
    """for the owner's chat only: Kino knows his own money situation"""
    t = today()
    m, c, p = t["money"], t["counts"], t["pipeline"]
    bl = blockers()
    lines = ["YOUR OWN INCOME (paid work you do yourself - real money only; credits/promises never count): "
             "earned %.2f USD, costs %.2f, net %.2f, pending %.2f, withdrawn %.2f. Today: %d tasks found, %d eligible, "
             "%d judged, %d worth doing. Waiting on the owner (accounts you cannot make yourself): %s." % (
                 m["gross"], m["expenses"], m["net"], m["pending"], m["withdrawn"], c.get("discovered", 0),
                 c.get("eligible", 0), c.get("evaluated", 0), c.get("worth_it", 0),
                 "; ".join("%s (%d tasks, ~%.0f USD net: %s)" % (k, v["n"], v["usd"], v["need"]) for k, v in list(bl.items())[:4]) or "none")]
    b = best(3)
    if b:
        lines.append("Best tasks you could take: " + " | ".join("%s %.2f %s net %.2f - %s" % (
            o["src"], o["amount"], o["currency"], o.get("net") or 0, o["title"][:70]) for o in b))
    return " ".join(lines)


def run_once(brain=None):
    try:
        mark_dropped()
    except Exception as e:
        _log("DROPPED mark failed: %s" % str(e)[:200])
    r = discover()
    try:                                   # 2026-12-09 (owner #5): dead repos and barren sources set aside before any brain call
        import kino_sources as S
        r["prefilter"] = S.prefilter()
    except Exception as e:
        _log("PREFILTER failed: %s" % str(e)[:200])
    n = evaluate(brain=brain)
    try:                                   # 2026-12-09 (owner #4): public requests judged by the model, then shown to act on
        if LEADS_MODEL:                    # 2026-12-11: off - 0 usable leads in the audit, the model mostly read job ads
            r["leads"] = judge_leads()
        r["applied"] = sync_applied()
    except Exception as e:
        _log("LEADS failed: %s" % str(e)[:200])
    try:                                   # 2026-12-09 (owner #1): qualified bounties become real assignments (kino_bounty)
        import kino_bounty as KB
        r["bounty"] = KB.run(brain=brain, n=3)   # 2026-12-11: the only BountyHub/GitHub step now (every 6 h)
    except Exception as e:
        _log("BOUNTY run failed: %s" % str(e)[:200])
    try:                                   # 2026-12-15 (owner First Cash #2): promotedby decisions, lessons, sent payouts
        import kino_promotedby as KPb
        r["promotedby"] = KPb.poll()
    except Exception as e:
        _log("PROMOTEDBY poll failed: %s" % str(e)[:200])
    _mut(lambda d: (d["runs"].append({"t": time.time(), "listed": r["listed"], "new": r["new"], "judged": n}),
                    d.__setitem__("runs", d["runs"][-200:])))
    return dict(r, judged=n)


def loop(every_h=6, first_delay=600):
    """12-07: runs in the operations worker (the app only when that worker is down); one run per period across processes"""
    import kino_state as KS

    def go():
        try:
            run_once()
        except Exception as e:
            _log("RUN failed: %s" % str(e)[:200])
    # 2026-12-11 (owner: no expensive calls on empty marketplaces): the separate hourly BountyHub thread is gone - run_once
    # calls kino_bounty.run every 6 h; a review comment or merge still triggers kino_bounty.kick() on demand
    KS.periodic("income", every_h * 3600, go, lane="operations", first_delay=first_delay,
                skip=lambda: os.path.exists(os.path.join(HERE, "INCOME_PAUSED.flag")))


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1 and sys.argv[1] == "discover":
        print(discover())
    elif len(sys.argv) > 1 and sys.argv[1] == "run":
        print(run_once())
    print(json.dumps(today(), indent=1))
