"""validate_leads.py - how good is Kino's lead judgement? (12-19, owner point 7)

  python -X utf8 validate_leads.py --set          the synthetic multilingual set (leads_validation.json): the live local
                                                  filters (exact weights + threshold the stream runs with) and his model
                                                  chain (cheap read -> careful read -> context check -> class)
  python -X utf8 validate_leads.py --discards 120 real posts the local filters THREW AWAY (random sample the stream keeps,
                                                  local only) through his model chain: what we miss

Precision = of what he would answer, how much is a real paying customer. Missed = real customers he would not answer.
Writes aggregates to VALIDATION.md (public: no real post text, no author); per-post detail for real posts stays in
robots/kino_jetstream_audit.json (local). Model calls ride the protected demand lane (spend guard), no paid API."""
import argparse
import json
import os
import random
import sys
import tempfile
import time
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROBOTS = os.path.normpath(os.path.join(HERE, "..", "..", "..", "robots"))
sys.path.insert(0, ROBOTS)
import kino_demand as KD          # noqa: E402

KD.LOG = os.path.join(tempfile.gettempdir(), "kino_validate.log")   # never the live demand log
SET = os.path.join(HERE, "leads_validation.json")
LAST = os.path.join(HERE, "last_set_run.json")
REPORT = os.path.join(HERE, "VALIDATION.md")
AUDIT = os.path.join(ROBOTS, "kino_jetstream_audit.json")


# ------------------------------------------------------------------------------------------------ local filters
def local_scores(texts):
    """the live stream's own classifiers -> [(s1, pass1, s2, pass2)] or None when no saved model yet"""
    import kino_jetstream as KS
    if not os.path.exists(KS.MODEL):
        return None
    import numpy as np
    z = np.load(KS.MODEL)
    st = KS.Static()
    Xs = st.enc(texts)
    lr = lambda X, w, b: 1.0 / (1.0 + np.exp(-np.clip(X @ w + b, -30, 30)))   # noqa: E731
    s1 = lr(Xs, z["ws"], float(z["bs"][0])) if "ws" in z else None
    thr, mf = float(z["thr"][0]), float(z["min_fine"][0])
    s2 = None
    if "wf" in z:
        fi = KS.Fine()
        s2 = lr(fi.enc(texts), z["wf"], float(z["bf"][0]))
    out = []
    for i in range(len(texts)):
        a = float(s1[i]) if s1 is not None else None
        b = float(s2[i]) if s2 is not None else None
        out.append((a, a is not None and a >= thr, b, (b >= mf) if b is not None else None))   # None = stage 2 not trained yet
    return out, {"thr": thr, "min_fine": mf, "saved": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(float(z["t"][0])))}


# ------------------------------------------------------------------------------------------------ his model chain
def chain(posts, ctx_of):
    """posts (dicts with text, where, url, ...) -> {k: (class, why, verdict)} through his real reads, in batches"""
    res, maybe = {}, []
    for i in range(0, len(posts), 25):
        B = posts[i:i + 25]
        sv = KD.scan(B) or {}
        for k, p in enumerate(B):
            v = sv.get(k + 1) or {}
            if v.get("level") in ("help", "pay") and not v.get("seller"):
                maybe.append(i + k)
            else:
                res[i + k] = ("noncommercial" if not v.get("seller") else "rejected", "cheap read: %s" % (v.get("level") or "?"), v)
    judged = []
    for i in range(0, len(maybe), 12):
        idx = maybe[i:i + 12]
        qv = KD.qualify([posts[j] for j in idx]) or {}
        for k, j in enumerate(idx):
            v = qv.get(k + 1)
            if not isinstance(v, dict):
                res[j] = ("uncertain", "careful read refused", {})
                continue
            judged.append((j, v))
    cand = [(j, v) for j, v in judged if KD.classify(v, {"genuine_buyer": True, "still_open": True, "contact_ok": True},
                                                       "hot", posts[j].get("channel", "bsky_reply"), "")[0].startswith("confirmed")]
    cv = {}
    for i in range(0, len(cand), 10):
        part = cand[i:i + 10]
        got = KD.check_context([(posts[j], ctx_of(posts[j])) for j, v in part]) or {}
        for k, (j, v) in enumerate(part):
            if isinstance(got.get(k + 1), dict):
                cv[j] = got[k + 1]
    for j, v in judged:
        kl, why = KD.classify(v, cv.get(j), "hot", posts[j].get("channel", "bsky_reply"), "")
        res[j] = (kl, why, dict(v, _ctx=cv.get(j)))
    return res


def as_post(x, k):
    return {"text": x["text"], "where": "bluesky", "age": "10 min old", "replies": len(x.get("ctx", {}).get("replies") or []),
            "url": "at://synthetic/%s" % x.get("id", k), "channel": "bsky_reply"}


# ------------------------------------------------------------------------------------------------ reports
def metrics(rows):
    """rows: (gold, predicted) -> precision / recall of 'confirmed' (= what he would answer)"""
    tp = sum(1 for g, p in rows if g == "confirmed" and p.startswith("confirmed"))
    fp = sum(1 for g, p in rows if g != "confirmed" and p.startswith("confirmed"))
    fn = sum(1 for g, p in rows if g == "confirmed" and not p.startswith("confirmed"))
    return {"tp": tp, "fp": fp, "fn": fn, "precision": round(tp / (tp + fp), 3) if tp + fp else None,
            "recall": round(tp / (tp + fn), 3) if tp + fn else None}


def run_set():
    S = json.load(open(SET, encoding="utf-8"))
    t0 = time.time()
    loc = local_scores([x["text"] for x in S])
    posts = [as_post(x, k) for k, x in enumerate(S)]
    ctx = {p["url"]: x["ctx"] for p, x in zip(posts, S)}
    R = chain(posts, lambda p: ctx.get(p["url"]))
    rows, per = [], []
    for k, x in enumerate(S):
        kl, why, v = R.get(k, ("uncertain", "no answer", {}))
        lp = loc[0][k] if loc else (None, None, None, None)
        per.append({"id": x["id"], "gold": x["gold"], "cat": x["cat"], "lang": x["lang"], "pred": kl, "why": why,
                    "intent": v.get("intent"), "can_pay": v.get("can_pay"), "asks": v.get("asks"), "ctx": v.get("_ctx"),
                    "s1": lp[0], "pass1": lp[1], "s2": lp[2], "pass2": lp[3]})
        rows.append((x["gold"], kl))
    model = metrics(rows)
    out = {"t": time.time(), "secs": round(time.time() - t0), "n": len(S), "model": model,
           "confusion": dict(Counter("%s -> %s" % (g, p) for g, p in rows)), "per": per}
    if loc:
        out["local"] = loc[1]
        lp_rows = [(x["gold"], "confirmed" if (p["pass1"] and p["pass2"]) else "dropped") for x, p in zip(S, per)]
        out["local_metrics"] = metrics(lp_rows)
        out["full"] = metrics([(x["gold"], p["pred"] if (p["pass1"] and p["pass2"]) else "dropped") for x, p in zip(S, per)])
        out["local_pass_by_gold"] = {g: "%d/%d" % (sum(1 for x, p in zip(S, per) if x["gold"] == g and p["pass1"] and p["pass2"]),
                                                   sum(1 for x in S if x["gold"] == g)) for g in ("confirmed", "uncertain", "noncommercial", "rejected")}
    by_lang = defaultdict(lambda: [0, 0])
    for p in per:
        if p["gold"] == "confirmed":
            by_lang[p["lang"]][1] += 1
            by_lang[p["lang"]][0] += p["pred"].startswith("confirmed")
    out["recall_by_lang"] = {k: "%d/%d" % tuple(v) for k, v in sorted(by_lang.items())}
    out["false_pos_by_cat"] = dict(Counter(p["cat"] for p in per if p["gold"] != "confirmed" and p["pred"].startswith("confirmed")))
    out["missed_by_why"] = dict(Counter(p["why"] for p in per if p["gold"] == "confirmed" and not p["pred"].startswith("confirmed")))
    json.dump(out, open(LAST, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out


def run_discards(n):
    import kino_jetstream as KS
    d = json.load(open(KS.SAMPLE, encoding="utf-8")) if os.path.exists(KS.SAMPLE) else {}
    pool = [dict(x, kind="stage1_drop") for x in d.get("rand") or [] if x.get("pass1") is False and x.get("thr") is not None]
    pool += [dict(x, kind="stage2_drop") for x in d.get("s2_drop") or []]
    random.seed(int(time.time()))
    pick = random.sample(pool, min(n, len(pool)))
    posts = [{"text": x["text"], "where": "bluesky", "age": "", "replies": 0, "url": x.get("url"), "channel": "bsky_reply"}
             for x in pick]
    R = chain(posts, KD.context_of)
    by = defaultdict(Counter)
    for k, x in enumerate(pick):
        by[x["kind"]][R.get(k, ("uncertain",))[0]] += 1
    out = {"t": time.time(), "n": len(pick), "pool": len(pool), "by_kind": {k: dict(v) for k, v in by.items()},
           "sample_rate": {"stage1_drop": KS.SAMPLE_P, "stage2_drop": KS.SAMPLE_P2}}
    det = [{"url": x.get("url"), "kind": x["kind"], "class": R.get(k, ("?", "", {}))[0], "why": R.get(k, ("", "?", {}))[1]}
           for k, x in enumerate(pick) if R.get(k, ("",))[0] in ("confirmed_hot", "confirmed_warm", "uncertain")]
    json.dump({"last": out, "found": det}, open(AUDIT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out


def write_report(st=None, di=None):
    old = {}
    js = os.path.join(HERE, "validation_state.json")
    if os.path.exists(js):
        old = json.load(open(js, encoding="utf-8"))
    if st:
        old["set"] = {k: v for k, v in st.items() if k != "per"}
    if di:
        old["discards"] = di
    json.dump(old, open(js, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    L = ["# Lead judgement - validation", "",
         "Synthetic set: `leads_validation.json` (written by hand, %s; no real person). Real discarded posts: aggregates only." % "18 languages", ""]
    s = old.get("set")
    if s:
        m = s["model"]
        L += ["## Synthetic set (%d posts) - run %s" % (s["n"], time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(s["t"]))), "",
              "| stage | precision | recall (real customers kept) | wrongly answered | missed |", "|---|---|---|---|---|",
              "| his model chain alone | %s | %s | %d | %d |" % (m["precision"], m["recall"], m["fp"], m["fn"])]
        if s.get("full"):
            f, lm = s["full"], s["local_metrics"]
            L += ["| local filters alone (pass both stages) | %s | %s | %d | %d |" % (lm["precision"], lm["recall"], lm["fp"], lm["fn"]),
                  "| full chain (filters, then model) | %s | %s | %d | %d |" % (f["precision"], f["recall"], f["fp"], f["fn"]), "",
                  "Local filters (live weights saved %s, stage-1 threshold %.3f, stage-2 min %.2f) let through: %s" % (
                      s["local"]["saved"], s["local"]["thr"], s["local"]["min_fine"],
                      ", ".join("%s %s" % (k, v) for k, v in s["local_pass_by_gold"].items()))]
        else:
            L += ["", "Local filters: no saved live model yet (the stream saves it after its next training)."]
        L += ["", "Confusion (gold -> his class): " + "; ".join("%s: %d" % kv for kv in sorted(s["confusion"].items())),
              "", "Real customers found, by language: " + ", ".join("%s %s" % kv for kv in s["recall_by_lang"].items()),
              "", "Wrongly answered, by kind: " + (", ".join("%s %d" % kv for kv in s["false_pos_by_cat"].items()) or "none"),
              "", "Missed, by reason: " + (", ".join("%s %d" % kv for kv in s["missed_by_why"].items()) or "none"), ""]
    d = old.get("discards")
    if d:
        L += ["## Real posts the local filters threw away - run %s" % time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(d["t"])), "",
              "%d sampled (of %d kept locally) through his full judgement:" % (d["n"], d["pool"]), ""]
        for k, v in d["by_kind"].items():
            c = sum(v.values())
            hit = v.get("confirmed_hot", 0) + v.get("confirmed_warm", 0)
            ub = (3.0 / c) if (c and not hit) else None
            L.append("- %s: %d read -> %s%s" % (k, c, ", ".join("%s %d" % kv for kv in sorted(v.items())),
                                                 (" (0 confirmed: true miss rate < %.1f%% at 95%%)" % (100 * ub)) if ub else ""))
        L.append("")
    open(REPORT, "w", encoding="utf-8").write("\n".join(L))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", action="store_true")
    ap.add_argument("--discards", type=int, default=0)
    a = ap.parse_args()
    st = run_set() if a.set else None
    di = run_discards(a.discards) if a.discards else None
    write_report(st, di)
    print(open(REPORT, encoding="utf-8").read())
