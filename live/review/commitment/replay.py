"""Owner 12-11 point 7: old vs commitment-driven allocation, replayed on real history (ids only, no names).

What changed (12-11):
  A. an ACCEPTED free job is never paused by the shared free-help budget (it only gates admission)
  B. a job that wakes from waiting is weighed against the whole mission room, not its pool's slice
  C. a job waiting on its person costs nothing: their message wakes it; otherwise it looks again at most every 12 h

Replay (C), the one with measurable history: every brain call tagged with a job (brain_costs.jsonl, field job) is
grouped into sittings (calls < 15 min apart); a sitting on a job that was in status "waiting" at that moment is
KEPT under the new rule when a message of that person arrived since the job's previous sitting, or 12 h have passed
since the previous kept sitting; else it is SAVED. A sitting that also served a non-waiting job is always kept.
(A) and (B) are counted from the logs: free jobs paused after acceptance, wake-ups refused room.

    python replay.py [--days 7] [--out results/replay_YYYYMMDD.json]
"""
import argparse, glob, io, json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROB = os.path.abspath(os.path.join(HERE, "..", "..", "robots"))
FLOOR = 12 * 3600
GAP = 900


def jl(p):
    for ln in io.open(p, encoding="utf-8", errors="ignore"):
        try:
            yield json.loads(ln)
        except Exception:
            pass


def status_at(m, t):
    st = None
    for x in m.get("log") or []:
        if x.get("kind") == "status" and float(x.get("t") or 0) <= t:
            st = str(x.get("text") or "").split()[0] if x.get("text") else st
    return st


def person_msgs(uid):
    T = []
    for p in glob.glob(os.path.join(ROB, "chats", uid + "_*.json")):
        try:
            c = json.load(io.open(p, encoding="utf-8"))
        except Exception:
            continue
        T += [float(x["t"]) for x in c.get("msgs") or [] if x.get("role") == "user" and x.get("t")]
    return sorted(T)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=7)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    now = time.time()
    t0 = now - a.days * 86400
    M = {m["id"]: m for m in json.load(io.open(os.path.join(ROB, "kino_missions.json"), encoding="utf-8"))["missions"]}
    calls = [x for x in jl(os.path.join(ROB, "brain_costs.jsonl")) if float(x.get("t") or 0) >= t0 and x.get("job")]
    calls.sort(key=lambda x: x["t"])
    # sittings: per job-set, calls < GAP apart
    sit = []
    for x in calls:
        J = tuple(sorted(j for j in str(x["job"]).split(",") if j in M))
        if not J:
            continue
        if sit and sit[-1]["J"] == J and x["t"] - sit[-1]["t1"] < GAP:
            s = sit[-1]
            s["t1"] = x["t"]; s["n"] += 1; s["usd"] += float(x.get("usd") or 0)
        else:
            sit.append({"J": J, "t0": x["t"], "t1": x["t"], "n": 1, "usd": float(x.get("usd") or 0)})
    msgs = {}
    last_sit, last_kept = {}, {}
    old = {"sittings": 0, "calls": 0, "usd": 0.0}
    new = {"sittings": 0, "calls": 0, "usd": 0.0}
    saved_by_job = {}
    for s in sit:
        old["sittings"] += 1; old["calls"] += s["n"]; old["usd"] += s["usd"]
        keep = False
        for j in s["J"]:
            m = M[j]
            if status_at(m, s["t0"]) != "waiting":
                keep = True; break
            uid = m.get("uid")
            if uid not in msgs:
                msgs[uid] = person_msgs(uid)
            prev = last_sit.get(j, 0)
            if any(prev < t <= s["t0"] for t in msgs[uid]) or s["t0"] - last_kept.get(j, 0) >= FLOOR:
                keep = True; break
        for j in s["J"]:
            last_sit[j] = s["t1"]
            if keep:
                last_kept[j] = s["t1"]
        if keep:
            new["sittings"] += 1; new["calls"] += s["n"]; new["usd"] += s["usd"]
        else:
            for j in s["J"]:
                saved_by_job[j] = round(saved_by_job.get(j, 0) + s["usd"] / len(s["J"]), 3)
    # A: accepted free jobs paused by goodwill (old rule) within the window
    paused = sum(1 for m in M.values() for x in m.get("log") or [] if float(x.get("t") or 0) >= t0
                 and "PAUSED, not dropped" in str(x.get("text") or ""))
    refusals = 0
    for p in glob.glob(os.path.join(ROB, "*.log")):
        for ln in io.open(p, encoding="utf-8", errors="ignore"):
            if "no room to wake" in ln:
                refusals += 1
    for d in (old, new):
        d["usd"] = round(d["usd"], 2)
    out = {"t": now, "days": a.days, "rule_C_waiting_floor_h": FLOOR / 3600, "old": old, "new": new,
           "saved_usd": round(old["usd"] - new["usd"], 2), "saved_calls": old["calls"] - new["calls"],
           "saved_by_job": dict(sorted(saved_by_job.items(), key=lambda z: -z[1])),
           "rule_A_accepted_free_jobs_paused_in_window": paused, "rule_B_wake_refusals_logged": refusals,
           "note": "plan-estimate USD (not cash). Saved sittings were on jobs waiting on their person with no new message "
                   "from them and less than 12 h since the last look."}
    print(json.dumps(out, indent=1))
    if a.out:
        json.dump(out, io.open(a.out, "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
