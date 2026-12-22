"""lead_latency.py - owner 12-22 point 5: how fast does a teammate's lead really move?
For every lead a teammate put in the Bridge (radar/leads-<who>.json), from git history and his ledger:
  published (the post's own time) -> verified (teammate) -> in Bridge (first commit holding its URL) -> judged by Kino (found)
  -> door found (reach.at) -> on his agenda (released)
Read-only. Prints a table + medians. Usage: python lead_latency.py [--days 4]"""
import json
import os
import statistics
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "robots"))
import kino_partner_leads as PL  # noqa: E402

BRIDGE = PL.BRIDGE
LEDGER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "robots", "kino_demand.json")


def _git(*a):
    return subprocess.run(["git", "-C", BRIDGE] + list(a), capture_output=True, text=True, encoding="utf-8",
                          errors="replace").stdout


def arrivals(days):
    """url -> (first commit time, teammate)"""
    out = {}
    for fn in sorted(os.listdir(os.path.join(BRIDGE, "radar"))):
        if not (fn.startswith("leads-") and fn.endswith(".json")):
            continue
        who = fn[6:-5]
        log = _git("log", "--reverse", "--since=%d days ago" % days, "--format=%H %ct", "--", "radar/" + fn).split("\n")
        for ln in filter(None, log):
            h, ct = ln.split()
            try:
                L = json.loads(_git("show", "%s:radar/%s" % (h, fn)) or "[]")
            except Exception:
                continue
            for x in (L if isinstance(L, list) else L.get("leads") or []):
                u = PL._norm(x.get("source_url") or x.get("url") or "") if hasattr(PL, "_norm") else (x.get("source_url") or "")
                if u and u not in out:
                    out[u] = (float(ct), who, x)
    return out


def main():
    a = sys.argv[1:]
    days = int(a[a.index("--days") + 1]) if "--days" in a else 4
    A = arrivals(days)
    led = (json.load(open(LEDGER, encoding="utf-8")).get("leads") or {}) if os.path.isfile(LEDGER) else {}
    by_url = {}
    for k, r in led.items():
        for u in (k, r.get("radar_url"), r.get("url")):
            if u:
                by_url[PL._norm(u) if hasattr(PL, "_norm") else u] = r
    rows, gaps = [], {"bridge_to_judged": [], "verified_to_bridge": [], "judged_to_door": [], "judged_to_agenda": []}
    for u, (ct, who, x) in sorted(A.items(), key=lambda z: z[1][0]):
        p = PL.to_post(who, x)
        r = by_url.get(p["url"]) or by_url.get(u)
        ver = PL._ts(x.get("verified_at"))
        found = float(r.get("first_found") or r.get("found") or 0) if r else None
        door = float((r.get("reach") or {}).get("at") or 0) or None if r else None
        rel = float(r.get("released") or 0) or None if r else None
        if ver:
            gaps["verified_to_bridge"].append(ct - ver)
        if found:
            gaps["bridge_to_judged"].append(found - ct)
        if found and door:
            gaps["judged_to_door"].append(door - found)
        if found and rel:
            gaps["judged_to_agenda"].append(rel - found)
        rows.append((time.strftime("%m-%d %H:%M", time.gmtime(ct)), who, str(x.get("warmth") or x.get("priority") or "")[:10],
                     _m(ct - ver) if ver else "?", _m(found - ct) if found else "NOT JUDGED",
                     (r or {}).get("klass") or "-", ((r or {}).get("reach") or {}).get("state") or "-",
                     _m(rel - found) if (found and rel) else "-", p["url"][-48:]))
    print("arrived(UTC)  who   warmth     ver->bridge  bridge->judged  class            door         ->agenda  url")
    for x in rows:
        print("%-13s %-5s %-10s %-12s %-15s %-16s %-12s %-8s %s" % x)
    print()
    for k, v in gaps.items():
        if v:
            print("%-20s n=%-3d median %s  max %s" % (k, len(v), _m(statistics.median(v)), _m(max(v))))
    nj = sum(1 for x in rows if x[4] == "NOT JUDGED")
    print("leads in Bridge: %d, judged: %d, not judged: %d" % (len(rows), len(rows) - nj, nj))


def _m(s):
    s = float(s)
    return ("%dm" % (s / 60)) if abs(s) < 5400 else ("%.1fh" % (s / 3600))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
