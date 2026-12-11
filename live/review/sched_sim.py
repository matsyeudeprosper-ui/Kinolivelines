"""Scheduler simulation bench (owner 12-11, scheduler point 10) - SIMULATED NUMBERS, NOT MEASURED PRODUCTION.

Replays the desk's scheduling rules on synthetic customers (1 / 5 / 20 / 100) and compares three policies:
  before  - rules until 12-11: one missions sitting at a time, 600 s spacing, every still-due job of the served person pushed
            +1 h after each sitting, paid jobs always first, a waiting job sleeps until its timer (12 h) after the reply
  now     - rules live 12-11 evening: progress-aware end of sitting (moved -> ready, idle -> 5/10/20/40/60 min backoff of that
            job only), 120 s spacing after a sitting that moved, paid-first with 30 min aging, a reply wakes the job,
            the quick lane runs beside the missions lane for jobs read as simple at admission
  now+2   - "now" with 2 missions sittings at once, each claiming a different person (needs the owner's go - more plan usage)

Inputs: a step takes STEP_S (median ~40 s measured 12-11 from the desk's sittings); a sitting is up to 12 steps. Everything
else (job mix, how many sittings a job needs, reply delays) is a synthetic assumption written below - change it and re-run.
Deterministic (seeded). Usage: python sched_sim.py [--seed 1]
"""
import argparse
import random
import statistics

STEP_S = 40
SIT_STEPS = 12
SIT_S = STEP_S * SIT_STEPS
QUICK_STEPS = 12
TICK = 10
HORIZON = 48 * 3600


def make_jobs(n, rng):
    """synthetic mix per customer: simple 40% (1 sitting, half read quick), medium 35% (3 sittings), needs-an-answer 15%
    (1 sitting, asks, the reply comes 5-60 min later, 1 more sitting), stuck 10% (never moves: 6 idle sittings then stuck)"""
    J = []
    for i in range(n):
        r = rng.random()
        arrive = rng.uniform(0, 3600) if n > 1 else 0
        kind = "simple" if r < .40 else "medium" if r < .75 else "answer" if r < .90 else "stuck"
        J.append(dict(id=i, who=i, kind=kind, paid=rng.random() < .5, arrive=arrive, next_t=arrive,
                      need={"simple": 1, "medium": 3, "answer": 2, "stuck": 99}[kind],
                      quick=(kind == "simple" and rng.random() < .5), reply_in=rng.uniform(300, 3600),
                      done=None, first=None, idle=0, status="open", sittings=0))
    return J


def run(policy, n, seed):
    rng = random.Random(seed)
    J = make_jobs(n, rng)
    lanes = {"mis": [None] * (2 if policy == "now+2" else 1), "quick": [None]}
    last_end = [-1e9]
    moved_last = [False]
    t = 0.0
    while t < HORIZON and any(j["done"] is None and j["status"] != "stuck" for j in J):
        for j in J:                                   # replies arrive
            if j["status"] == "waiting" and t >= j["reply_at"]:
                if policy == "before":
                    j["status"], j["next_t"] = "open", max(j["next_t"], j["asked_t"] + 12 * 3600)
                else:
                    j["status"], j["next_t"] = "open", t
        for kind, slots in lanes.items():             # sittings end
            for k, s in enumerate(slots):
                if s and t >= s["end"]:
                    for j in s["jobs"]:
                        j["sittings"] += 1
                        if j["kind"] == "stuck":
                            j["idle"] += 1
                            if j["idle"] >= 6:
                                j["status"] = "stuck"
                            elif policy != "before":
                                j["next_t"] = t + (300, 600, 1200, 2400, 3600)[min(j["idle"], 5) - 1]
                            else:
                                j["next_t"] = t + 3600
                            continue
                        j["need"] -= 1
                        if j["kind"] == "answer" and j["need"] == 1 and not j.get("asked_t"):
                            j["status"], j["asked_t"], j["reply_at"] = "waiting", t, t + j["reply_in"]
                            continue
                        if j["need"] <= 0:
                            j["done"] = t
                        elif policy == "before":
                            j["next_t"] = t + 3600
                        else:
                            j["next_t"] = t
                    if kind == "mis":
                        last_end[0] = t
                        moved_last[0] = any(j["kind"] != "stuck" for j in s["jobs"])
                    slots[k] = None
        busy = set(j["who"] for s in lanes["mis"] + lanes["quick"] if s for j in s["jobs"])
        if policy != "before" and lanes["quick"][0] is None:      # quick lane: one quick job, its own sitting
            q = [j for j in J if j["quick"] and j["done"] is None and j["status"] == "open" and j["next_t"] <= t
                 and j["who"] not in busy]
            if q:
                j = min(q, key=lambda x: x["next_t"])
                j["quick"] = False                    # one quick try; afterwards the missions lane
                j["first"] = j["first"] if j["first"] is not None else t
                lanes["quick"][0] = {"end": t + QUICK_STEPS * STEP_S, "jobs": [j]}
                busy.add(j["who"])
        gap = 600 if policy == "before" else (120 if moved_last[0] else 600)
        for k, s in enumerate(lanes["mis"]):
            if s is not None or t - last_end[0] < gap and k == 0:
                continue
            D = [j for j in J if j["done"] is None and j["status"] == "open" and j["next_t"] <= t and j["who"] not in busy
                 and not (policy != "before" and j["quick"])]
            if not D:
                continue
            if policy == "before":
                D.sort(key=lambda j: (not j["paid"], j["next_t"]))
            else:
                D.sort(key=lambda j: (not (j["paid"] or t - j["next_t"] >= 1800), j["next_t"]))
            who = D[0]["who"]
            mine = [j for j in D if j["who"] == who]
            for j in mine:
                j["first"] = j["first"] if j["first"] is not None else t
            lanes["mis"][k] = {"end": t + SIT_S, "jobs": mine}
            busy.add(who)
        t += TICK
    return J


def summary(J):
    def pct(v, p):
        v = sorted(v)
        return v[min(len(v) - 1, int(round(p * (len(v) - 1))))] if v else None
    fin = [(j["done"] - j["arrive"]) / 60 for j in J if j["done"] is not None and j["kind"] != "stuck"]
    first = [(j["first"] - j["arrive"]) / 60 for j in J if j["first"] is not None]
    simple = [(j["done"] - j["arrive"]) / 60 for j in J if j["done"] is not None and j["kind"] == "simple"]
    alive = [j for j in J if j["kind"] != "stuck"]
    return {"delivered": "%d/%d" % (len(fin), len(alive)),
            "first_work_min_med": round(statistics.median(first), 1) if first else None,
            "first_work_min_p90": round(pct(first, .9), 1) if first else None,
            "done_min_med": round(statistics.median(fin), 1) if fin else None,
            "done_min_p90": round(pct(fin, .9), 1) if fin else None,
            "simple_done_min_med": round(statistics.median(simple), 1) if simple else None}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    print("SIMULATED - not measured production. Step %d s (measured median), sitting <= %d steps; job mix synthetic.\n" % (STEP_S, SIT_STEPS))
    print("%-5s %-7s %-9s %-14s %-14s %-14s %-14s %s" % ("cust", "policy", "delivered", "1st work med", "1st work p90",
                                                       "done med", "done p90", "simple done med (min)"))
    for n in (1, 5, 20, 100):
        for pol in ("before", "now", "now+2"):
            s = summary(run(pol, n, a.seed))
            print("%-5d %-7s %-9s %-14s %-14s %-14s %-14s %s" % (n, pol, s["delivered"], s["first_work_min_med"], s["first_work_min_p90"],
                                                               s["done_min_med"], s["done_min_p90"], s["simple_done_min_med"]))
