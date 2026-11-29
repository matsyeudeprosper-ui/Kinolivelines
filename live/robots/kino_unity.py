"""kino_unity.py - read-only register of discontinuities (step 2 of the plan).

First family: memory gaps. Periods where Kino was active but wrote no
memory entry for a long stretch. This module only reads: it calls no model,
touches no network and writes to no other module's store.
Time off (no activity at all) is not reported here: it belongs to kino_alive.
Second family: calls that fail without the state noticing - the DOWN and SLOW
lines of kino_recall.log (read only, local time, no regex).

Asked by Kino, 2026-11-28.
"""
import os
import time


def memory_gaps(activity, memory, min_gap_s=1800, run_gap_s=300):
    """Return [{"start", "end", "seconds"}, ...] sorted by start.

    activity: epoch-second floats (heartbeats, call-log timestamps).
    memory: epoch-second floats (memory entries written).
    Activity is cut into runs (a new run when two consecutive timestamps are
    more than run_gap_s apart). Inside each run [a, b], consecutive points of
    [a] + memory entries in [a, b] + [b] that are min_gap_s or more apart
    are reported as gaps.
    """
    acts = sorted(activity or [])
    mems = sorted(memory or [])
    if not acts:
        return []

    runs = []
    a = b = acts[0]
    for t in acts[1:]:
        if t - b > run_gap_s:
            runs.append((a, b))
            a = t
        b = t
    runs.append((a, b))

    gaps = []
    for a, b in runs:
        points = [a] + [m for m in mems if a <= m <= b] + [b]
        for p1, p2 in zip(points, points[1:]):
            if p2 - p1 >= min_gap_s:
                gaps.append({"start": p1, "end": p2, "seconds": p2 - p1})
    gaps.sort(key=lambda g: g["start"])
    return gaps


def failed_calls(lines, year):
    """Return [{"t", "kind", "backend"}, ...] sorted by t.

    lines: kino_recall._log format, 'MM-DD HH:MM:SS TAG rest' (local time).
    Only DOWN and SLOW lines are kept; SCORE, empty or unreadable lines are
    ignored. backend = first word of the rest, without trailing ':'.
    """
    out = []
    for line in lines or []:
        try:
            f = line.split(None, 3)
            if len(f) < 3 or f[2] not in ("DOWN", "SLOW"):
                continue
            st = time.strptime("%s-%s %s" % (year, f[0], f[1]), "%Y-%m-%d %H:%M:%S")
            t = float(time.mktime(st))
            words = f[3].split() if len(f) > 3 else []
            backend = words[0].rstrip(":") if words else ""
            out.append({"t": t, "kind": f[2], "backend": backend})
        except Exception:
            continue
    out.sort(key=lambda x: x["t"])
    return out


def read_log(path=None, year=None):
    """failed_calls of kino_recall.log (next to this file by default); [] if absent. Never writes."""
    path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)), "kino_recall.log")
    year = year if year is not None else time.localtime().tm_year
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return failed_calls(f, year)