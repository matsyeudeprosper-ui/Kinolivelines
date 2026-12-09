"""
kino_calib.py (2026-12-09, owner points 5 + 8: "calibrate profitability and success-probability estimates against actual
outcomes rather than permanently relying on arbitrary assumptions"; "learn which sources produce actual income and
allocate attention accordingly").

A small ledger: what Kino PREDICTED when he judged an opportunity (odds, expected value, minutes) and what really HAPPENED
(declined by him, applied, accepted, merged, paid - amount, real minutes, real cost). From it, by code, no judgement:
- yield(src)       checked / qualified / applied / won / paid USD / cost per source (also read from the opportunity store)
- prior(src, kind) the chance of being paid once he applies - Beta(2, 3) prior (0.40, mildly optimistic so he still tries)
                   moved by real outcomes; "learned" once 5+ outcomes exist for that source (or task kind)
- attention()      a weight per source: producing sources are scanned more often, sources that never produce less
- calibration()    Brier score of his stated odds against what happened (lower = better calibrated)

Income is never recorded here on his own word: "paid" comes only from the register / platform reconciliation (callers pass
the platform reference). This file is evidence, not a cash book (the cash book is kino_register).
Store: kino_calib.json
"""
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_calib.json")
PRIOR_A, PRIOR_B = 2.0, 3.0          # mean 0.40: mildly optimistic until real outcomes exist
LEARNED_N = 5                        # outcomes needed before the prior is called "learned"
ODDS_P = {"low": 0.2, "medium": 0.5, "high": 0.8}
STAGES = ("checked", "declined_by_us", "qualified", "applied", "accepted", "merged", "paid", "rejected", "withdrawn",
          "abandoned")
WIN = ("paid",)                      # only money actually received counts as a win
LOSS = ("rejected", "withdrawn", "abandoned")


def _st():
    return __import__("kino_state")


def _blank(d):
    for k, v in (("pred", {}), ("out", {})):
        d.setdefault(k, v)
    return d


def _j():
    return _blank(_st().read(STORE, default=dict) or {})


def _mut(fn):
    box = []

    def f(d):
        box.append(fn(_blank(d)))
    _st().update(STORE, f, default=dict)
    return box[0] if box else None


def _p(odds):
    """'low'/'medium'/'high' or a number -> probability 0..1 (None when unknown)"""
    if isinstance(odds, (int, float)):
        return max(0.0, min(1.0, float(odds)))
    return ODDS_P.get(str(odds or "").strip().lower())


def record_prediction(oid, src, kind="code", odds=None, ev_usd=None, minutes=None, amount_usd=None, t=None):
    """at qualify time: what he expects (kept even when he declines - that is the calibration of 'no')"""
    row = {"src": str(src or "?"), "kind": str(kind or "code"), "odds": odds, "p": _p(odds), "ev": ev_usd,
           "minutes": minutes, "amount": amount_usd, "t": t or time.time()}
    _mut(lambda d: d["pred"].__setitem__(str(oid), row))
    return row


def record_outcome(oid, stage, usd=None, minutes=None, cost=None, ref="", src=None, kind=None, t=None):
    """a real step. stage in STAGES. 'paid' needs a platform/register reference (never his own assertion)."""
    if stage not in STAGES:
        return "bad stage"
    if stage == "paid" and not str(ref or "").strip():
        return "paid needs the platform or register reference"

    def f(d):
        o = d["out"].setdefault(str(oid), {"stages": [], "src": src or (d["pred"].get(str(oid)) or {}).get("src"),
                                           "kind": kind or (d["pred"].get(str(oid)) or {}).get("kind")})
        if stage == "paid" and any(s["stage"] == "paid" and s.get("ref") == ref for s in o["stages"]):
            return "already recorded"             # the same payment twice is one payment
        o["stages"].append({"stage": stage, "t": t or time.time(), "usd": usd, "minutes": minutes, "cost": cost,
                            "ref": ref})
        return "ok"
    return _mut(f)


def _final(o):
    """-> 'win' | 'loss' | None (still open / never applied)"""
    st = [s["stage"] for s in o.get("stages") or []]
    if any(s in WIN for s in st):
        return "win"
    if "applied" in st and any(s in LOSS for s in st):
        return "loss"
    return None


def prior(src=None, kind=None, d=None):
    """chance of being PAID once he applies, for this source (falls back to the task kind, then everyone)"""
    d = d or _j()

    def count(match):
        w = l = 0
        for oid, o in d["out"].items():
            if match(o):
                r = _final(o)
                w, l = w + (r == "win"), l + (r == "loss")
        return w, l
    for label, match in (("source", lambda o: src and o.get("src") == src),
                         ("kind", lambda o: kind and o.get("kind") == kind),
                         ("all", lambda o: True)):
        w, l = count(match)
        if w + l >= LEARNED_N:
            return {"p": round((w + PRIOR_A) / (w + l + PRIOR_A + PRIOR_B), 3), "n": w + l, "wins": w,
                    "basis": "learned (%s)" % label}
    w, l = count(lambda o: src and o.get("src") == src)
    return {"p": round((w + PRIOR_A) / (w + l + PRIOR_A + PRIOR_B), 3), "n": w + l, "wins": w, "basis": "prior"}


def _opps_store():
    try:
        import kino_income as I
        return I._j().get("opps") or {}
    except Exception:
        return {}


QUALIFIED = ("qualified", "taken", "pr_open", "pr_closed", "merged", "ready_to_apply", "needs_assignment")


def yields(opps=None, d=None):
    """per source: checked, qualified, applied, won, paid_usd, cost_usd - the store's judgements + the ledger's outcomes"""
    opps = _opps_store() if opps is None else opps
    d = d or _j()
    out = {}
    for o in opps.values():
        y = out.setdefault(o.get("src") or "?", {"checked": 0, "qualified": 0, "applied": 0, "won": 0, "paid_usd": 0.0,
                                                 "cost_usd": 0.0})
        b = o.get("bounty") or {}
        if b.get("checked") or o.get("evaluated"):
            y["checked"] += 1
        if o.get("status") in QUALIFIED:
            y["qualified"] += 1
    for oid, o in d["out"].items():
        y = out.setdefault(o.get("src") or "?", {"checked": 0, "qualified": 0, "applied": 0, "won": 0, "paid_usd": 0.0,
                                                 "cost_usd": 0.0})
        st = o.get("stages") or []
        y["applied"] += any(s["stage"] == "applied" for s in st)
        y["won"] += _final(o) == "win"
        y["paid_usd"] += sum(float(s.get("usd") or 0) for s in st if s["stage"] == "paid")
        y["cost_usd"] += sum(float(s.get("cost") or 0) for s in st)
    for y in out.values():
        y["paid_usd"], y["cost_usd"] = round(y["paid_usd"], 2), round(y["cost_usd"], 2)
    return out


def attention(opps=None, d=None):
    """-> {src: weight}. 1.0 = normal. A source checked 30+ times with nothing qualified drops to 0.15 (still looked at,
    rarely - a source can come back to life); one that qualified something or paid rises (up to 3.0)."""
    out = {}
    for src, y in yields(opps, d).items():
        if y["paid_usd"] > 0:
            w = 3.0
        elif y["won"] or y["applied"]:
            w = 2.0
        elif y["checked"] >= 30 and y["qualified"] == 0:
            w = 0.15
        elif y["checked"] >= 10:
            w = max(0.3, min(2.0, 0.3 + 10.0 * y["qualified"] / y["checked"]))
        else:
            w = 1.0                      # too little seen to judge: normal attention
        out[src] = round(w, 2)
    return out


def calibration(d=None):
    """Brier score of stated odds vs what happened, over opportunities he applied to and that ended (lower = better)"""
    d = d or _j()
    xs = []
    for oid, o in d["out"].items():
        r = _final(o)
        p = (d["pred"].get(oid) or {}).get("p")
        if r and p is not None:
            xs.append((p - (1.0 if r == "win" else 0.0)) ** 2)
    return {"n": len(xs), "brier": round(sum(xs) / len(xs), 3) if xs else None}


def block(opps=None):
    """a few lines for his desk mind: where income really came from, and what his odds are worth"""
    y = yields(opps)
    a = attention(opps)
    rows = sorted(y.items(), key=lambda kv: (-kv[1]["paid_usd"], -kv[1]["qualified"], kv[0]))[:8]
    lines = ["Where work really comes from (checked / good / applied / paid):"]
    for src, v in rows:
        lines.append("- %s: %d / %d / %d / %.2f USD (attention x%.2f)" % (src, v["checked"], v["qualified"], v["applied"],
                                                                         v["paid_usd"], a.get(src, 1.0)))
    c = calibration()
    p = prior()
    lines.append("My odds once I apply: %.0f%% (%s, %d finished)%s" % (
        100 * p["p"], p["basis"], p["n"], "" if c["brier"] is None else "; calibration Brier %.2f" % c["brier"]))
    return "\n".join(lines)



# ------------------------------------------------------------------------------------------------ commercial judgement
# 2026-12-09 (owner point 5: "not excessively conservative. Distinguish real cash cost from plan-equivalent compute
# estimates ... A small job can be worth it for: first reference, experience, reusable capability, long-term customer,
# access to future work, credibility - value these explicitly but bounded ... calibrate through measured outcomes").
#
# CASH  = money that really leaves: API calls paid per token (the share of work steps that fall back to a cash payer) and
#         outside charges named on the job (a domain, a paid API). Plan use (Claude Max / Codex subscription) is NOT cash -
#         it is capacity, already guarded by kino_spend_guard.work_room(); it is reported beside, never subtracted as money.
# VALUE = p x net payout - cash + strategic value (bounded, decaying, switched off when a kind has proved unprofitable).
STEP_USD = 0.05                      # plan-equivalent USD per work step (kino_spend_guard.STEP_USD, measured)
CASH_SHARE = 0.10                    # share of work steps paid in cash (API fallback). Measured 30 d to 12-07: 17 USD cash for
                                     # everything Kino did, the desk almost all on plan - 0.10 is the prudent side
STRAT = {                            # USD-equivalent of each strategic reason at FULL strength (first time in that kind)
    "first_reference": 3.0,          # a first paid, delivered job in this kind = a reference he can show
    "new_capability": 1.5,           # first job of a kind he has never done: a reusable capability
    "repeat_customer": 2.5,          # the judge saw ongoing / recurring work (x the odds)
    "new_source": 1.0,               # first win on a source opens its future work
    "public_credibility": 1.0,       # public, visible proof (a merged pull request, a public site)
}
STRAT_ABS_CAP = 6.0                  # never more than this in total, whatever the job
STRAT_MULT = 3.0                     # ... and never more than this x the job's own cost (cash, with a 1 USD floor)
STRAT_FLOOR = 1.0
STRAT_HALF = 1                       # each reference already held in the kind halves the reference/capability value
PUBLIC_KINDS = ("code", "website")


def cash_cost(minutes=None, steps=None, external_usd=0.0, cash_share=None, step_usd=None):
    """-> {cash_usd, plan_equiv_usd, steps}. steps default: ~1 a minute +60 % (self-review, tests, one recovery) +10"""
    st = int(steps) if steps is not None else int(max(5, float(minutes or 60)) * 1.6) + 10
    su = STEP_USD if step_usd is None else float(step_usd)
    sh = CASH_SHARE if cash_share is None else float(cash_share)
    plan = round(st * su, 2)
    return {"steps": st, "plan_equiv_usd": plan, "cash_usd": round(plan * sh + max(0.0, float(external_usd or 0)), 2)}


def kind_history(kind, src=None, d=None):
    """facts about past work of this kind (and source): refs = paid jobs, applied, finished, realised net (paid - cost)"""
    d = d or _j()
    h = {"refs": 0, "applied": 0, "finished": 0, "net": 0.0, "src_wins": 0}
    for o in d["out"].values():
        st = o.get("stages") or []
        r = _final(o)
        if src and o.get("src") == src and r == "win":
            h["src_wins"] += 1
        if o.get("kind") != kind:
            continue
        h["refs"] += r == "win"
        h["applied"] += any(s["stage"] == "applied" for s in st)
        h["finished"] += r is not None
        h["net"] += sum(float(s.get("usd") or 0) for s in st if s["stage"] == "paid") - sum(float(s.get("cost") or 0) for s in st)
    h["net"] = round(h["net"], 2)
    return h


def strategic_value(opp, kind=None, cost_usd=0.0, p=None, d=None, recurring=None, money_usd=None):
    """-> {usd_equiv, reasons, cap}. Bounded by min(STRAT_ABS_CAP, STRAT_MULT x max(cost, STRAT_FLOOR), money_usd = the job's
    own expected payout p x net, when given - the bonus can at most double what the job is expected to pay); decays with every
    reference already held in the kind; ZERO once 5+ finished jobs of the kind lost money overall (never a habit of
    unprofitable work). 'recurring' is the judge's reading of the post (model), never a word match."""
    opp = opp or {}
    kind = str(kind or opp.get("work_kind") or "code")
    h = kind_history(kind, opp.get("src"), d)
    cap = round(min(STRAT_ABS_CAP, STRAT_MULT * max(float(cost_usd or 0), STRAT_FLOOR),
                    float("inf") if money_usd is None else max(0.0, float(money_usd))), 2)
    if h["finished"] >= LEARNED_N and h["net"] < 0:
        return {"usd_equiv": 0.0, "reasons": ["%s work has lost money over %d finished jobs - no strategic bonus" % (
            kind, h["finished"])], "cap": cap, "history": h}
    decay = 0.5 ** (h["refs"] / float(STRAT_HALF))
    p = 0.4 if p is None else max(0.0, min(1.0, float(p)))
    if recurring is None:
        recurring = bool(((opp.get("lj") or opp.get("eval") or {}).get("recurring")))
    parts = []
    if h["refs"] < 3:
        parts.append(("first_reference" if h["refs"] == 0 else "more references", STRAT["first_reference"] * decay * p))
    if h["applied"] == 0:
        parts.append(("new_capability", STRAT["new_capability"]))
    if recurring:
        parts.append(("repeat_customer", STRAT["repeat_customer"] * p))
    if h["src_wins"] == 0:
        parts.append(("new_source", STRAT["new_source"] * p))
    if kind in PUBLIC_KINDS and h["refs"] < 3:
        parts.append(("public_credibility", STRAT["public_credibility"] * decay * p))
    raw = sum(v for _, v in parts)
    val = round(min(raw, cap), 2)
    reasons = ["%s ~%.2f" % (k, v) for k, v in parts if v > 0.005]
    if raw > cap:
        reasons.append("capped at %.2f" % cap)
    return {"usd_equiv": val, "reasons": reasons, "cap": cap, "history": h}


def cash_ev(net_usd, p, minutes=None, opp=None, steps=None, step_usd=None, external_usd=0.0, kind=None, cash_share=None,
            recurring=None, d=None):
    """expected value in REAL money: p x net payout - cash cost + strategic value (bounded). Plan-equivalent compute is
    returned beside it (capacity, checked by the work room) and never subtracted as money.
    -> {ev_usd, money_ev_usd, cash_usd, plan_equiv_usd, strategic_usd, strategic_why, p}"""
    opp = opp or {}
    ext = external_usd or float(((opp.get("lj") or {}).get("external_usd")) or 0)
    c = cash_cost(minutes, steps, ext, cash_share, step_usd)
    p = max(0.0, min(1.0, float(p or 0)))
    money = round(p * float(net_usd or 0) - c["cash_usd"], 2)
    sv = strategic_value(opp, kind, c["cash_usd"], p, d, recurring, money_usd=p * float(net_usd or 0))
    if float(net_usd or 0) <= 0:                      # unpaid work earns no strategic bonus: small yes, free no
        sv = {"usd_equiv": 0.0, "reasons": ["no payout - no strategic bonus"]}
    return {"ev_usd": round(money + sv["usd_equiv"], 2), "money_ev_usd": money, "cash_usd": c["cash_usd"],
            "plan_equiv_usd": c["plan_equiv_usd"], "steps": c["steps"], "strategic_usd": sv["usd_equiv"],
            "strategic_why": sv["reasons"], "p": round(p, 3)}
