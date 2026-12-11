"""Breadth-first certification (owner 12-11): one natural scenario per untested live service, several at once.

  - order: services that can earn now first (sites, domains, automation, research), then the rest
  - a service that already has ANY result is skipped (breadth before depth); --only to choose
  - N runs side by side (default 3); each run is the unchanged run_scenario.py (same rules: no coaching, live members first,
    it starts only when Kino's work room holds a whole run, failures kept as they are)
  - a cheap preflight first (no model call): app up, sandbox web up, the scenario's files present

    python run_batch.py [--parallel 3] [--max-wall-min 90] [--only a,b] [--dry]
"""
import argparse, json, os, subprocess, sys, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
PRIORITY = ["site_create", "site_modify", "domain_register", "automation", "leads_10", "competitors", "find_suppliers",
            "tenders_find", "opportunities", "site_fix", "hosting_renewal", "domain_setup", "leads_50", "leads_100",
            "tender_application", "find_local_provider", "chase_response", "complaint", "online_form", "admin_procedure",
            "find_accommodation", "job_apply_5"]


def tested():
    out = set()
    for f in os.listdir(os.path.join(HERE, "results")):
        if f.endswith(".json") and not f.startswith("mech_"):
            out.add(f.split("-")[0])
    return out


def preflight(sc):
    bad = []
    for url, name in (("http://127.0.0.1:8787/", "app"), ("http://127.0.0.1:8799/", "sandbox web")):
        try:
            urllib.request.urlopen(url, timeout=10)
        except Exception as e:
            if getattr(e, "code", None) is None:
                bad.append("%s down" % name)
    for m in sc.get("materials") or []:
        if not os.path.exists(os.path.join(HERE, m["file"])):
            bad.append("missing " + m["file"])
    fx = (sc.get("verify") or {}).get("fixture")
    if fx and not os.path.exists(os.path.join(HERE, fx)):
        bad.append("missing fixture " + fx)
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--max-wall-min", type=int, default=90)
    ap.add_argument("--only", default="")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    S = {s["id"]: s for s in json.load(open(os.path.join(HERE, "scenarios_live.json"), encoding="utf-8"))}
    done = tested()
    want = [x for x in a.only.split(",") if x] or [s for s in PRIORITY if s not in done]
    queue = [s + "-1" for s in want if s + "-1" in S]
    log = open(os.path.join(HERE, "results", "batch.log"), "a", encoding="utf-8")

    def say(t):
        line = time.strftime("%m-%d %H:%M:%S ", time.gmtime()) + t
        print(line, flush=True)
        log.write(line + "\n"); log.flush()

    say("batch: %d scenario(s), %d at once: %s" % (len(queue), a.parallel, ", ".join(queue)))
    if a.dry:
        for q in queue:
            say("%s preflight: %s" % (q, preflight(S[q]) or "ok"))
        return
    running = {}
    while queue or running:
        for q, p in list(running.items()):
            if p.poll() is not None:
                say("%s finished (exit %s)" % (q, p.returncode))
                running.pop(q)
        while queue and len(running) < a.parallel:
            q = queue.pop(0)
            pf = preflight(S[q])
            if pf:
                say("%s NOT started - preflight: %s (harness defect, not Kino's)" % (q, "; ".join(pf)))
                continue
            out = open(os.path.join(HERE, "results", "batch_%s.out" % q), "a", encoding="utf-8")
            running[q] = subprocess.Popen([sys.executable, "-X", "utf8", os.path.join(HERE, "run_scenario.py"), q,
                                           "--max-wall-min", str(a.max_wall_min)], stdout=out, stderr=subprocess.STDOUT, cwd=HERE)
            say("%s started (pid %d)" % (q, running[q].pid))
            time.sleep(90)                     # staggered: their first replies do not all land in the same minute
        time.sleep(30)
    say("batch over")


if __name__ == "__main__":
    main()
