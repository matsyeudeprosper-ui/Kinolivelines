"""kino_speed_stats.py (2026-12-05, worker split: measure before/after) - reply speed from robots/kino_one.log TURN lines.

    python review/kino_speed_stats.py [--since "12-05 14:00"] [--until "12-05 18:00"] [--members]

first = seconds to the first words on screen, total = full reply. Member turns only (ev=-), proactive turns separately.
"""
import io, os, re, sys

LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "robots", "kino_one.log")


def arg(k, d=None):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


def pct(L, p):
    if not L:
        return None
    L = sorted(L)
    return L[min(len(L) - 1, int(round(p / 100.0 * (len(L) - 1))))]


since, until, members = arg("--since", "00-00 00:00"), arg("--until", "99-99 99:99"), "--members" in sys.argv
R = {"member": ([], []), "event": ([], [])}
fails = 0
for ln in io.open(LOG, encoding="utf-8", errors="replace"):
    ts = ln[:14]
    if not (since <= ts <= until):
        continue
    p = ln.split(" ", 4)
    if len(p) < 4:
        continue
    if members and p[2].startswith(("kctest", "std_", "-")):
        continue
    if p[3] == "FAIL":
        fails += 1
    if p[3] != "TURN":
        continue
    m = re.search(r"ev=(\S+) first=([\d.]+|None) total=([\d.]+)", ln)
    if not m:
        continue
    k = "member" if m.group(1) == "-" else "event"
    if m.group(2) != "None":
        R[k][0].append(float(m.group(2)))
    R[k][1].append(float(m.group(3)))
print("window %s .. %s%s" % (since, until, " (real members only)" if members else ""))
for k, (F, T) in R.items():
    print("  %-6s n=%-4d first p50=%s p95=%s | full p50=%s p95=%s" % (k, len(T), pct(F, 50), pct(F, 95), pct(T, 50), pct(T, 95)))
print("  FAIL lines: %d" % fails)
