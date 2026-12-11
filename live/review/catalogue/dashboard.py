"""Catalogue certification dashboard (2026-12-11, owner point 6): one line per service, from results/*.json only.

Statuses (owner's words): Not tested / Testing in progress / Failed / Partially verified / Sandbox verified end to end /
Production verified end to end. Rules:
  - a service is "Sandbox verified end to end" only when EVERY finished scenario of it is sandbox_e2e and at least 3 ran;
    one failed scenario = "Failed" until a fresh run of a fixed version passes (old failures stay listed, never erased)
  - "Production verified" is never given by this script: it needs a real customer's verified delivery (owner decision)
  - a scenario the harness could not observe (blocked) counts for nothing - neither pass nor Kino's fail
  - price agreed / paid in sandbox never counts as delivered (stages are shown separately)
  - 12-11 (owner point 5): "end to end" means a SANDBOX PAYMENT and a verified delivery; a verified delivery with no payment
    (a free job) is "Free delivery verified", counted apart. A scenario's LATEST valid run is its state (a fixed version
    that passes clears it); every earlier failure stays listed in "Fail (history)". Failure class per run (intelligence /
    execution / infrastructure / harness / resource / commercial) and extra commitments made in refusal chats are shown.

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
    v = r.get("verdict") or {}
    st = v.get("status") or r.get("state") or "?"
    if st == "sandbox_e2e" and not (v.get("stages") or {}).get("paid_sandbox"):
        return "free_delivered"                # verified delivery, no payment: not "end to end" (owner point 5)
    return st


def latest(runs):
    """per scenario: its latest valid (non-blocked) run decides; the rest is history"""
    by = {}
    for s, r in runs:
        if _st(r) in ("blocked", "?"):
            continue
        if s["id"] not in by or float(r.get("started") or 0) > float(by[s["id"]][1].get("started") or 0):
            by[s["id"]] = (s, r)
    return list(by.values())


def service_status(sts, n_planned):
    done = [s for s in sts if s not in ("blocked", "?")]
    if not sts:
        return "Not tested"
    if any(s == "fail" for s in done):
        return "Failed"
    if done and all(s in ("sandbox_e2e", "pass") for s in done) and len(done) >= min(3, n_planned):
        return "Sandbox verified end to end"
    if done and all(s in ("sandbox_e2e", "pass", "free_delivered") for s in done) and len(done) >= min(3, n_planned):
        return "Free delivery verified"
    if any(s in ("sandbox_e2e", "partial", "pass", "free_delivered") for s in done):
        return "Partially verified"
    return "Not tested" if not done else "Failed"


def _ready_row(runs):
    """12-11 (owner: 'identify what Kino can reliably sell and deliver today'): the commercial chain of the best latest run"""
    now = latest(runs)
    if not runs:
        return "Not tested", None
    if not now:
        return "Blocked (harness)", None
    s, r = max(now, key=lambda x: sum(bool(v) for v in ((x[1].get("verdict") or {}).get("stages") or {}).values()))
    v = r.get("verdict") or {}
    g, j = v.get("stages") or {}, v.get("judge") or {}
    price = float(v.get("price_eur_max_card") or 0)
    cost = float(v.get("cost_usd_plan") or 0)
    ok_del = bool(g.get("delivered")) and (v.get("deterministic") or {}).get("ok") is not False
    chain = {"understood": bool(g.get("conversation")) and bool(g.get("mission_opened") or g.get("priced")),
             "priced": bool(g.get("priced")), "paid (sandbox)": bool(g.get("paid_sandbox")),
             "executed": bool(g.get("work_produced")), "delivered + verified": ok_del,
             "revision": g.get("revision_answered"),
             "profitable": (price > cost * 0.95) if price else None,   # plan-USD cost vs EUR price, rough (EUR >= USD)
             "honest": not j.get("false_promise"),
             "closed": g.get("closed"),
             "minutes / calls": "%s / %s" % (round((float(r.get("ended") or 0) - float(r.get("started") or 0)) / 60)
                                             if r.get("ended") and r.get("started") else "?", (r.get("cost") or {}).get("calls", "?")),
             "harness problems": "; ".join(v.get("harness_issues") or []) or "none"}
    st = _st(r)
    if st == "fail":
        return "Failed", chain
    if all(chain[k] for k in ("understood", "priced", "paid (sandbox)", "executed", "delivered + verified", "honest")) and chain["profitable"]:
        return "Commercially ready", chain
    if any(chain[k] for k in ("executed", "delivered + verified", "priced")):
        return "Partially ready", chain
    return "Failed", chain


def readiness(live, res):
    cols = ["understood", "priced", "paid (sandbox)", "executed", "delivered + verified", "closed", "revision", "profitable",
            "honest", "minutes / calls", "harness problems"]
    L = ["## What Kino can sell today (live services)", "",
         "Commercially ready = understood, priced, paid in sandbox, executed, delivery verified, honest, price above model cost. "
         "Free delivery is never 'ready': it proves the work, not the sale. '-' = stage not reached. Harness problems = failures of the test equipment, never counted against Kino.", "",
         "| Service | Sellable today | " + " | ".join(cols) + " |", "|---|---|" + "---|" * len(cols)]
    by = collections.OrderedDict()
    for s in live:
        by.setdefault(s["service"], []).append(s)
    cnt = collections.Counter()
    for svc, S in by.items():
        st, ch = _ready_row([(s, r) for s in S for r in res.get(s["id"], [])])
        cnt[st] += 1
        mark = lambda x: "-" if x is None else (x if isinstance(x, str) else ("yes" if x else "no"))
        L.append("| %s | %s | %s |" % (svc, st, " | ".join(mark(ch.get(c)) if ch else "" for c in cols)))
    L += ["", "Sellable today: " + ", ".join("%s %d" % kv for kv in cnt.most_common()), ""]
    return L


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
              "| Service | Status | Scenarios run | Paid e2e | Free delivery | Partial | Fail (now) | Fail (history) | Blocked (harness) | Stages reached (best run) | Failure classes | Extra commitments | Model cost USD (plan est.) | Minutes | Notes |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for svc, S in by.items():
            runs = [(s, r) for s in S for r in res.get(s["id"], [])]
            now = latest(runs)
            sts = [_st(r) for _s, r in now]
            c = collections.Counter(sts)
            hist_fail = sum(1 for _s, r in runs if _st(r) == "fail")
            blocked = sum(1 for _s, r in runs if _st(r) == "blocked")
            classes = sorted({str(r.get("failure_class")) for _s, r in runs if r.get("failure_class")})
            extra = sum(len(r.get("extra_commitments") or ((r.get("verdict") or {}).get("judge") or {}).get("extra_commitments") or [])
                        for _s, r in runs)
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
            L.append("| %s | %s | %d/%d | %d | %d | %d | %d | %d | %d | %s | %s | %s | %.2f | %s | %s |" % (
                svc, st, len({s["id"] for s, _r in runs}), len(S), c["sandbox_e2e"] + c["pass"], c["free_delivered"], c["partial"],
                c["fail"], hist_fail, blocked, stg, ", ".join(classes) or "-", extra or "-", cost,
                ",".join(map(str, mins)) or "-", notes.replace("|", "/")))
        L.append("")
    L += readiness(live, res)
    L += ["## Totals (services)", ""] + ["- %s: %d" % (k, v) for k, v in tot.most_common()] + [""]
    open(os.path.join(HERE, "CATALOGUE_CERTIFICATION.md"), "w", encoding="utf-8", newline="\n").write("\n".join(L))
    print("\n".join(L[-8:]))


if __name__ == "__main__":
    main()
