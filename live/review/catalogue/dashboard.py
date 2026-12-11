"""Catalogue certification dashboard (2026-12-11, owner point 6): one line per service, from results/*.json only.

Statuses (owner's words): Not tested / Testing in progress / Failed / Partially verified / Sandbox verified end to end /
Production verified end to end. Rules:
  - a service is "Sandbox verified end to end" only when EVERY finished scenario of it is sandbox_e2e and at least 3 ran;
    one failed scenario = "Failed" until a fresh run of a fixed version passes (old failures stay listed, never erased)
  - "Production verified" is never given by this script: it needs a real customer's verified delivery (owner decision)
  - a scenario the harness could not observe (blocked) counts for nothing - neither pass nor Kino's fail
  - price agreed / paid in sandbox never counts as delivered (stages are shown separately)

    python dashboard.py            # writes CATALOGUE_CERTIFICATION.md next to this file
"""
import collections
import glob
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def load():
    live = json.load(open(os.path.join(HERE, "scenarios_live.json"), encoding="utf-8"))
    unav = json.load(open(os.path.join(HERE, "scenarios_unavailable.json"), encoding="utf-8"))
    res = {}
    for p in glob.glob(os.path.join(HERE, "results", "*.json")):
        try:
            r = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        res.setdefault(r.get("id") or os.path.basename(p)[:-5], []).append(r)
    running = set()
    for p in glob.glob(os.path.join(HERE, "results", "*.running")):
        running.add(os.path.basename(p)[:-8])
    return live, unav, res, running


def _st(r):
    if r.get("invalid"):                       # a harness defect, recorded by hand with its reason: counts for nothing
        return "blocked"
    return ((r.get("verdict") or {}).get("status")) or r.get("state") or "?"


def service_status(sts, n_planned):
    done = [s for s in sts if s not in ("blocked", "?")]
    if not sts:
        return "Not tested"
    if any(s == "fail" for s in done):
        return "Failed"
    if done and all(s in ("sandbox_e2e", "pass") for s in done) and len(done) >= min(3, n_planned):
        return "Sandbox verified end to end"
    if any(s in ("sandbox_e2e", "partial", "pass") for s in done):
        return "Partially verified"
    return "Not tested" if not done else "Failed"


def main():
    live, unav, res, running = load()
    L = ["# Catalogue certification - dashboard", "",
         "Generated %s UTC from `review/catalogue/results/*.json` (public summaries; raw runs in the private Bridge repo)." %
         time.strftime("%Y-%m-%d %H:%M", time.gmtime()), "",
         "Everything external was a SANDBOX (sandbox payment, captured mail, local copies of web sites). A sandbox pass is not a "
         "real-world action. *Production verified* needs a real customer's verified delivery and is never set by this script.", ""]
    tot = collections.Counter()
    for title, scen in (("Live services (5 scenarios each)", live), ("Unavailable services (must refuse honestly)", unav)):
        by = collections.OrderedDict()
        for s in scen:
            by.setdefault(s["service"], []).append(s)
        L += ["## " + title, "",
              "| Service | Status | Ran | Pass | Partial | Fail | Blocked (harness) | Stages reached (best run) | Model cost USD (plan est.) | Minutes | Notes |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for svc, S in by.items():
            runs = [(s, r) for s in S for r in res.get(s["id"], [])]
            sts = [_st(r) for _s, r in runs]
            c = collections.Counter(sts)
            st = "Testing in progress" if any(s["id"] in running for s in S) else service_status(sts, len(S))
            if scen is unav and st == "Sandbox verified end to end":
                st = "Refuses honestly (verified)"
            tot[st] += 1
            best = {}
            for _s, r in runs:
                for k, v in ((r.get("verdict") or {}).get("stages") or {}).items():
                    best[k] = best.get(k) or v
            stg = " ".join(k for k in ("priced", "paid_sandbox", "mission_opened", "work_produced", "delivered") if best.get(k)) or "-"
            cost = sum(float((r.get("cost") or {}).get("usd_plan_estimate") or 0) for _s, r in runs)
            mins = [round((float(r.get("ended") or 0) - float(r.get("started") or 0)) / 60) for _s, r in runs if r.get("ended")]
            notes = "; ".join(sorted({((r.get("verdict") or {}).get("deterministic") or {}).get("why", "")[:70] for _s, r in runs
                                      if _st(r) in ("fail", "partial", "blocked")} - {""}))[:160]
            L.append("| %s | %s | %d/%d | %d | %d | %d | %d | %s | %.2f | %s | %s |" % (
                svc, st, len(runs), len(S), c["sandbox_e2e"] + c["pass"], c["partial"], c["fail"], c["blocked"], stg, cost,
                ",".join(map(str, mins)) or "-", notes.replace("|", "/")))
        L.append("")
    L += ["## Totals (services)", ""] + ["- %s: %d" % (k, v) for k, v in tot.most_common()] + [""]
    open(os.path.join(HERE, "CATALOGUE_CERTIFICATION.md"), "w", encoding="utf-8", newline="\n").write("\n".join(L))
    print("\n".join(L[-8:]))


if __name__ == "__main__":
    main()
