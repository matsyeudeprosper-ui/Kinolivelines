"""Offline, objective paired scorer. No model calls, no live stores, no network.

Usage: python live/review/kino_eval.py manifest.json results.json
Inputs must be synthetic or separately authorized; do not commit private fixtures.
This measures structured outcomes, not subjective consciousness or general intelligence.
"""
import argparse
import hashlib
import json
import math
from collections import Counter

MODES = ("base", "memory_only", "kino")
SCHEMA = 1


def fingerprint(obj):
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False,
                     separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _number(x, name):
    if (isinstance(x, bool) or not isinstance(x, (int, float))
            or not math.isfinite(x) or x < 0):
        raise ValueError("Invalid nonnegative number: " + name)
    return float(x)


def _token(x, name):
    if not isinstance(x, str) or not x.strip():
        raise ValueError("Invalid identifier: " + name)
    return x


def _manifest(m):
    if m.get("schema") != SCHEMA:
        raise ValueError("Unsupported manifest schema")
    tasks = m.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("Manifest needs tasks")
    repeats = m.get("repeats")
    if isinstance(repeats, bool) or not isinstance(repeats, int) or repeats < 1:
        raise ValueError("Invalid repeats")
    by_id = {}
    for t in tasks:
        tid = _token(t.get("id"), "task")
        if tid in by_id:
            raise ValueError("Duplicate task ID")
        _token(t.get("domain"), "domain")
        _token(t.get("language"), "language")
        _token(t.get("input_sha256"), "input digest")
        if len(t["input_sha256"]) != 64 or any(c not in "0123456789abcdef" for c in t["input_sha256"]):
            raise ValueError("Input must have a SHA-256 digest")
        answers = t.get("accepted")
        if not isinstance(answers, list) or not answers:
            raise ValueError("Missing independently defined expected outcome")
        for a in answers:
            _token(a, "accepted outcome")
        by_id[tid] = t
    return by_id, repeats


def evaluate(manifest, report):
    tasks, repeats = _manifest(manifest)
    if report.get("manifest_sha256") != fingerprint(manifest):
        raise ValueError("Results refer to a different task manifest")
    _token(report.get("revision"), "revision")
    _token(report.get("model"), "fixed foundation model")
    _token(report.get("settings_sha256"), "fixed model settings")
    settings = report["settings_sha256"]
    if len(settings) != 64 or any(c not in "0123456789abcdef" for c in settings):
        raise ValueError("Settings must have a SHA-256 digest")
    rows = report.get("results")
    if not isinstance(rows, list):
        raise ValueError("Missing results")
    seen = {}
    for r in rows:
        mode = r.get("mode")
        tid = r.get("task")
        trial = r.get("trial")
        if (mode not in MODES or tid not in tasks or isinstance(trial, bool)
                or not isinstance(trial, int) or not 1 <= trial <= repeats):
            raise ValueError("Unknown task, mode or trial")
        key = (tid, trial, mode)
        if key in seen:
            raise ValueError("Duplicate trial")
        if r.get("model") != report["model"] or r.get("settings_sha256") != settings:
            raise ValueError("Foundation model/settings changed during comparison")
        if r.get("input_sha256") != tasks[tid]["input_sha256"]:
            raise ValueError("Trial input differs from manifest")
        status = r.get("status")
        if status not in ("answered", "abstained", "error"):
            raise ValueError("Invalid trial status")
        answer = r.get("answer")
        if status == "answered":
            _token(answer, "structured outcome")
        elif answer is not None:
            raise ValueError("Non-answer cannot carry an outcome")
        # No natural-language keyword grading: answers are opaque IDs defined
        # by an independent fixture or an independently verified action outcome.
        seen[key] = {"correct": int(status == "answered" and answer in tasks[tid]["accepted"]),
                     "status": status, "seconds": _number(r.get("seconds"), "seconds"),
                     "cost": _number(r.get("cost"), "cost")}

    expected = [(tid, trial, mode) for tid in tasks for trial in range(1, repeats + 1)
                for mode in MODES]
    missing = [key for key in expected if key not in seen]
    if missing:
        # Incomplete evaluation must never masquerade as an improvement.
        return {"complete": False, "expected": len(expected), "observed": len(seen),
                "missing": [list(key) for key in missing]}

    def summarize(keys):
        data = [seen[k] for k in keys]
        n = len(data)
        counts = Counter(r["status"] for r in data)
        return {"n": n, "correct": sum(r["correct"] for r in data),
                "accuracy": sum(r["correct"] for r in data) / n,
                "abstained": counts["abstained"], "errors": counts["error"],
                "answered": counts["answered"],
                "total_cost": sum(r["cost"] for r in data),
                "mean_seconds": sum(r["seconds"] for r in data) / n}

    by_mode = {mode: summarize([k for k in expected if k[2] == mode]) for mode in MODES}
    groups = {}
    for dimension in ("domain", "language"):
        groups[dimension] = {}
        for label in sorted({t[dimension] for t in tasks.values()}):
            groups[dimension][label] = {
                mode: summarize([k for k in expected if k[2] == mode and tasks[k[0]][dimension] == label])
                for mode in MODES}
    paired = {}
    for comparator in ("base", "memory_only"):
        deltas = [seen[(tid, trial, "kino")]["correct"] - seen[(tid, trial, comparator)]["correct"]
                  for tid in tasks for trial in range(1, repeats + 1)]
        paired[comparator] = {"wins": deltas.count(1), "ties": deltas.count(0),
                              "losses": deltas.count(-1),
                              "accuracy_delta": sum(deltas) / len(deltas)}
    return {"complete": True, "manifest_sha256": report["manifest_sha256"],
            "revision": report["revision"], "model": report["model"],
            "settings_sha256": settings, "tasks": len(tasks), "repeats": repeats,
            "modes": by_mode, "groups": groups, "paired": paired,
            "interpretation": "Descriptive paired results only; no automatic release or intelligence claim."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest")
    parser.add_argument("results")
    args = parser.parse_args()
    with open(args.manifest, encoding="utf-8") as f:
        manifest = json.load(f)
    with open(args.results, encoding="utf-8") as f:
        report = json.load(f)
    result = evaluate(manifest, report)
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    return 0 if result["complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
