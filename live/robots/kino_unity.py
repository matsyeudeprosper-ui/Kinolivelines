"""kino_unity.py - read-only register of discontinuities (step 2 of the plan).

First family: memory gaps. Periods where Kino was active but wrote no
memory entry for a long stretch. This module only reads: it calls no model,
touches no network and writes to no other module's store.
Time off (no activity at all) is not reported here: it belongs to kino_alive.

Asked by Kino, 2026-11-28.
"""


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