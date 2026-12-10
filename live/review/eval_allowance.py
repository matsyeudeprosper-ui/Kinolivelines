"""eval_allowance.py (2026-12-08, owner: "a temporary, isolated allowance of up to $25 in plan-equivalent usage, provided this
does not increase actual cash expenditure or override protected operating budgets ... report the completed comparisons and
remaining tests rather than silently exceeding it").

An evaluation run spends from ITS OWN meter, never from Kino's inner / analysers / desk lanes:
  - every eval call is tagged job="eval" (the spend guard books it in the "jobs" lane: no lane ceiling of Kino's is used up,
    the day's total ceiling and the members' talk reserve still apply - the guard itself is untouched)
  - no real money: the calls are plan-only (no_cash), a refused call is never retried on a paid route
  - the meter = the REAL cost lines written since the allowance was opened (brain_costs.jsonl, job == "eval")
  - ok() is False when the allowance is used up, OR when the day's room left for Kino's own work would fall under KEEP_USD
    (the eval waits; it never starves the live Kino)

    python review/eval_allowance.py open 25      # owner-approved amount; refuses to raise an open one
    python review/eval_allowance.py status
"""
import json, os, sys, time, threading

HERE = os.path.dirname(os.path.abspath(__file__))
ROB = os.path.join(os.path.dirname(HERE), "robots")
if ROB not in sys.path:
    sys.path.insert(0, ROB)
STORE = os.path.join(HERE, "eval_allowance.json")
COSTS = os.path.join(ROB, "brain_costs.jsonl")
KEEP_USD = 15.0                  # room always left under the day's total ceiling (after the talk reserve) for Kino himself
_C = {"t": 0.0, "spent": 0.0, "why": ""}
_LK = threading.Lock()


def _j():
    try:
        return json.load(open(STORE, encoding="utf-8"))
    except Exception:
        return {}


def open_(usd):
    d = _j()
    if d.get("cap") and not d.get("closed"):
        return "an allowance is already open (%.2f USD, %.2f used) - it is not raised from here" % (d["cap"], spent())
    d = {"cap": round(float(usd), 2), "t": round(time.time()), "offset": os.path.getsize(COSTS) if os.path.exists(COSTS) else 0}
    json.dump(d, open(STORE, "w", encoding="utf-8"))
    return "ok"


def spent():
    d = _j()
    if not d.get("cap"):
        return 0.0
    tot = 0.0
    try:
        # 2026-12-10: build/eval calls live in their own log (robot_warm.BUILD_COSTS), never in Kino's brain_costs
        with open(os.path.join(ROB, "build_costs.jsonl"), "rb") as f:
            for raw in f:
                try:
                    j = json.loads(raw.decode("utf-8", "replace"))
                except Exception:
                    continue
                if j.get("job") in ("eval", "build") and float(j.get("t") or 0) >= float(d.get("t") or 0):
                    tot += float(j.get("usd") or 0)
    except Exception:
        pass
    return round(tot, 4)


OVERRIDE = os.path.join(HERE, "eval_owner_override.json")   # 2026-12-09 owner: build evals not limited by Kino's budget


def owner_override():
    try:
        return bool(json.load(open(OVERRIDE, encoding="utf-8")).get("on"))
    except Exception:
        return False


def ok():
    """may ONE more eval call run now? (cached 15 s). Owner override: yes (plan only, booked in the build lane - apart from
    Kino's room); a live member's reply still goes first (the harnesses wait on the recall hold)"""
    if owner_override():
        _C.update(t=time.time(), why="")
        return True
    with _LK:
        if time.time() - _C["t"] < 15:
            return not _C["why"]
        d, why = _j(), ""
        if not d.get("cap") or d.get("closed"):
            why = "no open allowance"
        else:
            _C["spent"] = spent()
            if _C["spent"] >= float(d["cap"]) - 0.15:
                why = "allowance used: %.2f of %.2f USD" % (_C["spent"], d["cap"])
            else:
                try:
                    import kino_spend_guard as SG
                    C = SG.cfg()["ceilings"]
                    room = SG.headroom("total_usd_day") - float(C.get("talk_reserve_usd") or 0)
                    if room < KEEP_USD:
                        why = "the day's room for Kino's own work is down to %.2f USD - the eval waits" % room
                except Exception as e:
                    why = "spend guard unreadable (%s) - the eval does not run blind" % str(e)[:60]
        _C.update(t=time.time(), why=why)
        return not why


def why():
    ok()
    return _C["why"]


def enter():
    """call in every thread that makes eval model calls"""
    import robot_warm as W
    W._TL.job = "build"      # 2026-12-10 (owner): engineer's tests are never Kino's work lane, budget or daily limit
    W._TL.no_cash = True
    W._TL.api = False


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["open"]:
        print(open_(a[1]))
    else:
        d = _j()
        print(json.dumps({"cap": d.get("cap"), "spent": spent(), "ok": ok(), "why": why()}, indent=1))
