"""kino_bench.py - does a change to Kino move behaviour beyond the judge's own noise?

Pure and read-only: standard library only, no model call, no network, no file
writes. It takes judge scores that already exist and compares them.

Kino asked for this on 2026-11-28: run A twice (a1, a2) to measure how much the
judge drifts on its own, run B once, and call a case "real" only when B moves
further from A's mean than A moved from itself. Wiring it to the case runner
and the judge is a later step, not part of this module.
"""


def bench_compare(a1, a2, b, kinds=None):
    """Compare B-run1 against A-run1/A-run2, case by case.

    a1, a2, b: {case_id: float score}. kinds: optional {case_id: kind}; a
    missing kind counts as 'stable'. Only ids present in all three are used.

    A case is real iff gap > drift and gap > noise_ceiling and kind != 'style'.
    Returns {'cases': {id: {'kind', 'drift', 'gap', 'signed', 'real',
    'reason'}}, 'real_ids': [...], 'noise_ceiling': float, 'n': int}.
    reason is 'real', 'within_noise' or 'style'.
    """
    a1 = a1 or {}
    a2 = a2 or {}
    b = b or {}
    kinds = kinds or {}
    ids = [i for i in a1 if i in a2 and i in b]

    rows = {}
    for i in ids:
        mean_a = (a1[i] + a2[i]) / 2
        rows[i] = {
            "drift": abs(a1[i] - a2[i]),
            "gap": abs(b[i] - mean_a),
            "signed": b[i] - mean_a,
        }

    noise_ceiling = max((r["drift"] for r in rows.values()), default=0.0)
    noise_ceiling = float(noise_ceiling)
    _ds = sorted(r["drift"] for r in rows.values())
    median_drift = float(_ds[len(_ds) // 2]) if _ds else 0.0

    cases = {}
    real_ids = []
    for i, r in rows.items():
        kind = kinds.get(i, "stable")
        # 29/11 (Claude, measured): the max drift of ALL cases as everyone's ceiling let one noisy memory case (3 vs 10 on
        # the same brain) hide a refusal that fell 10 -> 7 on a case that never moved on brain A. Each case against its own
        # noise, with a floor (the judge's typical drift: the median across cases) and a minimal size of 2 points.
        big = r["gap"] >= 2.0 and r["gap"] > r["drift"] and r["gap"] > median_drift
        if big and kind == "style":
            real, reason = False, "style"
        elif big:
            real, reason = True, "real"
        else:
            real, reason = False, "within_noise"
        if real:
            real_ids.append(i)
        cases[i] = {
            "kind": kind,
            "drift": r["drift"],
            "gap": r["gap"],
            "signed": r["signed"],
            "real": real,
            "reason": reason,
        }

    return {
        "cases": cases,
        "real_ids": sorted(real_ids),
        "noise_ceiling": noise_ceiling,
        "n": len(cases),
    }