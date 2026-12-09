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
