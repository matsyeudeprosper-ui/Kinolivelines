# -*- coding: utf-8 -*-
"""intelligence_audit.py (2026-12-08, owner: "establish whether each of Kino's intelligence architectures genuinely improves
his overall competence or introduces unnecessary cognitive overhead").

FREE and reproducible: it reads only what Kino already logs (no model call, nothing written but its own result file).
    python -X utf8 review/intelligence_audit.py [days]      -> prints, writes review/intelligence_audit_last.json

What it measures, per mechanism (the "src" each model call carries):
  calls, plan-equivalent USD, share of all AI spending, USD per call, median and slow (p90) seconds, input size
and, for the whole mind:
  - how many model calls one moment of conversation takes (bursts of kino_one:turn)
  - how Kino's own read weighs his moments (stakes / move / weight) - the signal Cognitive Orchestration routes on
  - what the after-thoughts were worth at each weight (kino_effort: run / spared / found something)
What it does NOT measure: quality. That needs the judged ablations (review/adaptive_eval, run_round6.sh) and the weekly
real-chat judge; a cheap mechanism that finds nothing and an expensive one that changes the answer look the same here only
in cost. Evaluation calls (adaptive_eval, wisdom_eval ...) are left out: they are not his mind at work.
"""
import collections, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROB = os.path.join(os.path.dirname(HERE), "robots")
sys.path.insert(0, ROB)
NOT_HIS_MIND = ("adaptive_eval", "wisdom_eval", "kino_vs_base", "kino_quality", "<string>", "fallback for")
# which of the owner's eleven faculties each mechanism mostly serves (a reading aid; one mechanism can serve several)
FACULTY = {
    "kino_read": "deep understanding + cognitive orchestration", "kino_one": "the reply itself", "kino_work": "executive (work steps)",
    "kino_missions": "executive + adaptive + genius (depth_of, deep_block)", "kino_verify": "verification", "kino_conflict": "verification (misquote)",
    "kino_introspect": "verification of what he says about himself", "kino_depth": "wisdom (how it will land)", "kino_witness": "experiential learning (what the moment did to him)",
    "kino_beliefs": "experiential learning (what he now believes)", "kino_wisdom": "wisdom (lessons)", "kino_university": "experiential learning (practice)",
    "kino_toolbox": "delegation + resource orchestration", "kino_gateway": "delegation (helpers)", "kino_recall": "memory retrieval", "kino_focus": "memory retrieval (what is in focus)",
    "kino_social": "memory retrieval (what is in focus)", "kino_debate": "wisdom (second opinion)", "kino_psyche": "heart (appraisal)", "kino_mind": "inner life",
    "kino_stream": "inner life", "kino_genius": "genius", "kino_skills": "applied intelligence (skills)", "kino_evolve": "adaptive (self-evolution)",
}


def _pct(v, q):
    v = sorted(v)
    return round(v[min(len(v) - 1, int(q * len(v)))] / 1000.0, 1) if v else None


def costs(days):
    t0, M, total, turns = time.time() - days * 86400, {}, 0.0, collections.defaultdict(list)
    for l in open(os.path.join(ROB, "brain_costs.jsonl"), encoding="utf-8", errors="replace"):
        try:
            r = json.loads(l)
        except Exception:
            continue
        src = str(r.get("src") or "")
        if float(r.get("t") or 0) < t0 or r.get("skip") or not src or any(src.startswith(x) for x in NOT_HIS_MIND):
            continue
        m = M.setdefault(src, {"calls": 0, "usd": 0.0, "ms": [], "tin": []})
        m["calls"] += 1
        m["usd"] += float(r.get("usd") or 0)
        total += float(r.get("usd") or 0)
        if r.get("ms"):
            m["ms"].append(float(r["ms"]))
        m["tin"].append(sum(float(r.get(k) or 0) for k in ("tin", "tcw", "tcr")))
        if src == "kino_one:turn":
            turns[str(r.get("tag") or "")].append(float(r["t"]))
    rows = []
    for src, m in M.items():
        rows.append({"src": src, "serves": FACULTY.get(src.split(":")[0], ""), "calls": m["calls"], "usd": round(m["usd"], 2),
                     "share": round(100 * m["usd"] / total, 1) if total else 0, "usd_call": round(m["usd"] / m["calls"], 4),
                     "s_median": _pct(m["ms"], 0.5), "s_p90": _pct(m["ms"], 0.9),
                     "tokens_in_median": int(sorted(m["tin"])[len(m["tin"]) // 2]) if m["tin"] else 0})
    rows.sort(key=lambda x: -x["usd"])
    bursts = collections.Counter()                       # one moment = his turn calls in one chat less than 90 s apart
    for tag, T in turns.items():
        T.sort()
        n = 1
        for a, b in zip(T, T[1:]):
            if b - a < 90:
                n += 1
            else:
                bursts[min(n, 4)] += 1
                n = 1
        bursts[min(n, 4)] += 1
    nb = sum(bursts.values()) or 1
    return {"total_usd": round(total, 2), "by_mechanism": rows,
            "calls_per_moment": {("%d" % k if k < 4 else "4+"): round(100 * v / nb, 1) for k, v in sorted(bursts.items())}}


def reads():
    """how his own read weighs the moments he has in memory now (one read kept per chat)"""
    try:
        import kino_person as KP
        D = KP._load_ro()
    except Exception as e:
        return {"error": repr(e)}
    st, mv, W = collections.Counter(), collections.Counter(), []
    for u in D.values():
        for r in ((u or {}).get("read") or {}).values() if isinstance(u, dict) else []:
            if not isinstance(r, dict) or not (r.get("move") or r.get("next_move")):
                continue
            st[str(r.get("stakes") or "?")] += 1
            mv[str(r.get("move") or r.get("next_move"))] += 1
            if isinstance(r.get("weight"), (int, float)):
                W.append(float(r["weight"]))
    W.sort()
    return {"reads": sum(st.values()), "stakes": dict(st), "moves": dict(mv.most_common()),
            "weight": {"n": len(W), "median": W[len(W) // 2] if W else None, "under_0.3": sum(w < 0.3 for w in W), "0.6_and_over": sum(w >= 0.6 for w in W)}}


def run(days=7.0):
    out = {"t": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "days": days}
    out.update(costs(days))
    out["his_read_of_moments"] = reads()
    try:
        import kino_effort as KE
        out["after_thoughts_on_demand"] = KE.report(days)
    except Exception as e:
        out["after_thoughts_on_demand"] = {"error": repr(e)}
    return out


if __name__ == "__main__":
    o = run(float(sys.argv[1]) if len(sys.argv) > 1 else 7.0)
    json.dump(o, open(os.path.join(HERE, "intelligence_audit_last.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("%s - last %g days - %.2f USD plan-equivalent (evaluations left out)" % (o["t"], o["days"], o["total_usd"]))
    print("%-34s %6s %8s %6s %8s %6s %6s %8s  %s" % ("mechanism", "calls", "usd", "share", "usd/call", "s med", "s p90", "tok in", "serves"))
    for r in o["by_mechanism"][:28]:
        print("%-34s %6d %8.2f %5.1f%% %8.4f %6s %6s %8d  %s" % (r["src"][:34], r["calls"], r["usd"], r["share"], r["usd_call"],
                                                              r["s_median"], r["s_p90"], r["tokens_in_median"], r["serves"]))
    print("model calls for one reply moment (%):", o["calls_per_moment"])
    print("his read of moments:", json.dumps(o["his_read_of_moments"], ensure_ascii=False))
    print("after-thoughts on demand:", json.dumps(o["after_thoughts_on_demand"], ensure_ascii=False))
