"""2026-12-09 retrieval v2 evaluation (owner review points 1, 2, 6) - the LIVE kino_lifemem.attention / block code on the
synthetic corpus v2 (lifemem_corpus_v2.py), temp store, local bge-m3 vectors (cached; misses embedded in pieces of 8 that wait
for any live reply's hold). No model call, no cost, nothing written to live stores.

Methods compared on the same stores and probes:
  v1          meaning of the cue against the situation's wording only (the old attention)
  v2_meaning  meaning against wording + title AND the latest development (the best of the two)
  v2_people   v2_meaning + the people the moment is about (given only when the cue names someone - as the reading gives
              'mentioned'; oblique and field cues get no people)
Metrics per method: exact top-5 hit (the gold situation is among the 5 in mind), twin-tolerant hit (or a situation of the same
shape with the same people - indistinguishable from the cue), chain hit (gold or a situation of its chain), false association
(the first one in mind is unrelated to the gold and is there because "the moment touches it"), attention latency (vectors
known), block size in characters.
  python -X utf8 review/eval/lifemem_retrieval_v2.py [--seeds 200,201,202] [--sizes 100,500,1000,2000] [--probes 100]
"""
import argparse, json, os, pickle, statistics, sys, tempfile, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROB = os.path.join(HERE, "..", "..", "robots")
sys.path.insert(0, HERE)
sys.path.insert(0, ROB)
import lifemem_corpus_v2 as C
import kino_lifemem as LM

CF = os.path.join(HERE, "results", "lifemem_v2_embed_cache.pkl")      # git-ignored (vectors of synthetic text only)
HOLD = os.path.join(ROB, "workers", "recall_hold.txt")
CACHE = pickle.load(open(CF, "rb")) if os.path.exists(CF) else {}
NEW = [0]


def _held():
    try:
        return float(open(HOLD).read().strip() or 0) > time.time()
    except Exception:
        return False


def fetch(texts):
    miss = [t for t in dict.fromkeys(texts) if t not in CACHE]
    for i in range(0, len(miss), 8):
        w = time.time()
        while _held() and time.time() - w < 120:          # a live reply is being prepared: it goes first
            time.sleep(0.5)
        part = miss[i:i + 8]
        rq = urllib.request.Request("http://127.0.0.1:11434/api/embed", data=json.dumps({"model": "bge-m3", "input": part}).encode(),
                                    headers={"Content-Type": "application/json"})
        for t, v in zip(part, json.load(urllib.request.urlopen(rq, timeout=600))["embeddings"]):
            CACHE[t] = v
            NEW[0] += 1
        if NEW[0] and NEW[0] % 200 < 8:
            save()
            print("  embedded %d new" % NEW[0], flush=True)


def save():
    os.makedirs(os.path.dirname(CF), exist_ok=True)
    pickle.dump(CACHE, open(CF + ".tmp", "wb"))
    os.replace(CF + ".tmp", CF)


def EMBED(texts):
    fetch(texts)
    return [CACHE[t] for t in texts]


def build(person, sits, now):
    """the store as the reading would have filled it by `now`"""
    sid_of = {}
    for x in sits:
        if x["t0"] > now:
            continue
        sid = LM.add(person, x["what"], kind="ongoing", importance=x["imp"], t=x["t0"], title=x["title"], nature=x["nature"])
        sid_of[x["i"]] = sid
        for t, d in x["devs"]:
            if t <= now:
                LM.develop(person, sid, d, t=t)
        if not x["noise"] and x["end_t"] < now - 30 * C.D:
            LM.develop(person, sid, "", status="resolved", t=x["end_t"])
        if x["people"]:
            LM.people(person, sid, x["people"], x["t0"])
    for x in sits:
        for c in x["chain"]:
            if x["i"] in sid_of and c in sid_of:
                LM.link(person, sid_of[x["i"]], sid_of[c], "leads to")
    return sid_of


# 2026-12-10 recall at scale: the RECALL settings each method runs with (all with the people of the cue)
V3 = {"v3_mix": {"fold": "mix"}, "v3_top2": {"fold": "top2"}}
METHODS = ["v1", "v2_meaning", "v2_people"]


def run(seed, n, m):
    sits = C.life(seed, n)
    P, now = C.probes(sits, seed, m)
    # all texts first (so latency below is the scoring, not the model)
    T = []
    for x in sits:
        T.append((x["title"] + ": " + x["what"]) if x["title"] else x["what"])
        T.append(x["what"])
        T += [d for t, d in x["devs"]]
    T += [p["cue"] for p in P]
    fetch(T)
    person = "kctest_v2_%d_%d" % (seed, n)
    sid_of = build(person, sits, now)
    gold_sid = {i: s for i, s in sid_of.items()}
    sit_by_sid = {s: sits[i] for i, s in sid_of.items()}
    res = {}
    orig_news, orig_mtext = LM._latest_news, LM._mtext
    for meth in METHODS:
        LM.RECALL.update({"fold": "max", "dev_cap": 4}, **V3.get(meth, {}))
        if meth == "v1":
            LM._latest_news = lambda person, X: {}
            LM._mtext = lambda x: x.get("what") or ""
        else:
            LM._latest_news, LM._mtext = orig_news, orig_mtext
        hit = twin = chainh = false = 0
        lat, chars = [], []
        by_form, by_age = {}, {}
        for p in P:
            g = gold_sid.get(p["gold"])
            if not g:
                continue
            ents = p["cue_people"] if meth == "v2_people" or meth in V3 else None
            t0 = time.perf_counter()
            A = LM.attention(person, p["cue"], now, LM.ATTN_CAP, ents=ents or ["__none__"])
            lat.append(time.perf_counter() - t0)
            top = [x["sid"] for sc, x, why, H in A]
            gx = sits[p["gold"]]
            tw = set(s for s, y in sit_by_sid.items() if y["shape"] == gx["shape"] and y["people"] == gx["people"])
            ch = set(gold_sid[c] for c in p["chain"] if c in gold_sid) | {g}
            h = g in top
            hit += h
            twin += bool(set(top) & tw)
            chainh += bool(set(top) & ch)
            if A:
                f0 = A[0]
                if f0[1]["sid"] not in (tw | ch) and "the moment touches it" in f0[2]:
                    false += 1
            by_form.setdefault(p["form"], []).append(h)
            by_age.setdefault("recent" if p["recent"] else "older", []).append(h)
            if meth != "v1" and len(chars) < 20:
                chars.append(len(LM.block(person, p["cue"], now, ents=ents or ["__none__"])))
        k = float(len(lat)) or 1.0
        res[meth] = {"exact_top5": round(hit / k, 3), "twin_tolerant_top5": round(twin / k, 3), "chain_top5": round(chainh / k, 3),
                     "false_assoc_top1": round(false / k, 3),
                     "by_form": {f: round(sum(v) / len(v), 3) for f, v in by_form.items()},
                     "by_age": {a: round(sum(v) / len(v), 3) for a, v in by_age.items()},
                     "latency_ms_p50": round(1000 * statistics.median(lat), 1) if lat else None,
                     "latency_ms_p95": round(1000 * sorted(lat)[int(0.95 * (len(lat) - 1))], 1) if lat else None,
                     "block_chars_median": int(statistics.median(chars)) if chars else None, "n": len(lat)}
    LM._latest_news, LM._mtext = orig_news, orig_mtext
    LM.RECALL.update({"fold": "max", "dev_cap": 4})
    return {"seed": seed, "size": n, "stored": len(sid_of), "noise": sum(1 for x in sits if x["noise"]), "methods": res}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="200,201,202")
    ap.add_argument("--sizes", default="100,500,1000,2000")
    ap.add_argument("--probes", type=int, default=100)
    ap.add_argument("--methods", default=",".join(METHODS))
    a = ap.parse_args()
    METHODS[:] = a.methods.split(",")
    tmp = tempfile.mkdtemp(prefix="lmv2_")
    LM.DB, LM.LOG, LM.CONFIG = os.path.join(tmp, "lm.sqlite"), os.path.join(tmp, "lm.log"), os.path.join(tmp, "none.json")
    LM.EMBED = EMBED
    out = []
    for n in [int(x) for x in a.sizes.split(",")]:
        for seed in [int(x) for x in a.seeds.split(",")]:
            r = run(seed, n, a.probes)
            out.append(r)
            print(json.dumps({"seed": seed, "size": n, **{m: (v["exact_top5"], v["twin_tolerant_top5"], v["chain_top5"],
                                                               v["false_assoc_top1"], v["latency_ms_p50"])
                                                           for m, v in r["methods"].items()}}), flush=True)
    save()
    path = os.path.join(HERE, "results", "lifemem_retrieval_v2_%s.json" % time.strftime("%Y%m%d_%H%M"))
    json.dump({"t": time.time(), "seeds": a.seeds, "sizes": a.sizes, "probes": a.probes, "runs": out}, open(path, "w"), indent=1)
    print("WROTE", path)


if __name__ == "__main__":
    main()
