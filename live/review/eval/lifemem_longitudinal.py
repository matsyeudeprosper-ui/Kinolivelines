"""Longitudinal relationship-memory evaluation, retrieval level (2026-12-09, roadmap S6 first slice). Synthetic people only,
temp store, local bge-m3 embeddings through Ollama with this run's own cache (no live store, no live cache, no paid call).

Compares, on the SAME simulated life of one person:
  NEW    kino_lifemem: every situation kept, attention (top 5) chosen by meaning + time + importance + history
  OLD    the kino_human3 rules before 12-09 evening: 12 threads (newest touched), let go after 30 days, resolved = deleted,
         12 upcoming events, a due one shown for 7 days; the prompt block = top 5 by kind and age (no meaning)
  MODEL  the answering model alone: sees the recent chat only (assumed: the last ~2 days of an active member's messages)

Probes at the end of the span:
  cued        weeks or months later they mention the subject in OTHER words -> is the right situation among the 5 in mind?
              (top-1 too: is it the FIRST one - several relatives can have health matters)
  prospective an expected development has come due (no cue at all, an unrelated moment) -> is it in mind?
  resolved    a settled matter is mentioned again -> still remembered (resolved is not forgotten)?
  false       with an unrelated moment, share of the 5 slots taken by settled matters (should stay low)
  isolation   another person's cue never returns this person's situations (scoped by construction - checked anyway)
  latency     attention() time per call at that store size
Output: review/eval/results/lifemem_longitudinal_<date>.json + a printed table.
"""
import json
import os
import pickle
import random
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
sys.path.insert(0, HERE)
import kino_lifemem as LM
import lifemem_corpus as C

T = tempfile.mkdtemp(prefix="lifemem_eval_")
LM.DB = os.path.join(T, "lm.sqlite")
LM.LOG = os.path.join(T, "lm.log")
LM.CONFIG = os.path.join(T, "none.json")
CACHE_F = os.path.join(HERE, "results", "lifemem_embed_cache.pkl")     # synthetic texts only
os.makedirs(os.path.dirname(CACHE_F), exist_ok=True)
try:
    CACHE = pickle.load(open(CACHE_F, "rb"))
except Exception:
    CACHE = {}


def _ollama(texts):
    req = urllib.request.Request("http://127.0.0.1:11434/api/embed", data=json.dumps({"model": "bge-m3", "input": texts}).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=600))["embeddings"]


def embed(texts):
    miss = [t for t in dict.fromkeys(texts) if t not in CACHE]
    for i in range(0, len(miss), 64):
        for t, v in zip(miss[i:i + 64], _ollama(miss[i:i + 64])):
            CACHE[t] = v
    return [CACHE[t] for t in texts]


LM.EMBED = embed
DAY = 86400.0


def old_block(items_state, now):
    """the pre-12-09 kino_human3 rules on the same life -> the ids shown in the prompt block (top 5) and the ids still held"""
    th = [x for x in items_state if x["kind"] != "event" and x["sig"] and not x["resolved_t"] and now - x["last"] < 30 * DAY]
    th.sort(key=lambda x: -x["last"])
    th = th[:12]
    up = [x for x in items_state if x["expect_t"] and x["sig"]]
    up.sort(key=lambda x: x["t0"])
    up = up[-12:]
    R = []
    for t in th:
        s = 0.55 + 0.45 * min(1.0, (now - t["last"]) / (4 * DAY))
        R.append((s, t["id"]))
    for u in up:
        if u["expect_t"] <= now < u["expect_t"] + 7 * DAY:
            late = (now - u["expect_t"]) / DAY
            R.append(((0.7 + 0.3 * min(1.0, late)) * max(0.45, 1.0 - max(0.0, late - 3) / 8.0), u["id"]))
    R.sort(key=lambda r: -r[0])
    return set(i for s, i in R[:5]), set(x["id"] for x in th) | set(x["id"] for x in up)


def run(span_d, n, seed, lang):
    person = "synth_%d_%d_%d_%s" % (span_d, n, seed, lang)
    rng = random.Random(seed * 7 + n)
    t_start = time.time() - span_d * DAY
    now = time.time()
    TL = C.timeline(seed, lang, n, span_d)
    state = []
    seen = {}
    for day, it in TL:
        t = t_start + day * DAY
        et = (t + it["expect_d"] * DAY) if it["expect_d"] else 0
        if it["what"] in seen:                          # the same situation again: the reading updates it, never doubles it
            x = seen[it["what"]]
            LM.develop(person, x["id"], "spoke of it again", t=t, expect_t=et or None)
            x["last"] = max(x["last"], t)
            x["expect_t"] = et or x["expect_t"]
            continue
        sid = LM.add(person, it["what"], kind=it["kind"], importance=it["importance"], sensitive=it["sensitive"], t=t,
                     expect_t=et, expect_what="how it went" if et else "")
        state.append({"id": sid, "kind": it["kind"], "sig": it["arch"] >= 0, "t0": t, "last": t, "expect_t": et,
                      "resolved_t": 0, "it": it})
        seen[it["what"]] = state[-1]
    for x in state:                                     # later mentions and settlements, the same for every architecture
        if not x["sig"]:
            continue
        for _ in range(rng.randrange(0, 3)):
            tm = rng.uniform(x["t0"], now - 3 * DAY)
            LM.develop(person, x["id"], "spoke of it again", t=tm)
            x["last"] = max(x["last"], tm)
        if rng.random() < 0.2:
            tr = rng.uniform(x["last"], now - 2 * DAY)
            LM.develop(person, x["id"], "it is settled", status="resolved", t=tr)
            x["resolved_t"] = tr
            x["last"] = max(x["last"], tr)
    sig = [x for x in state if x["sig"] and x["it"]["cues"]]
    old_top, old_held = old_block(state, now)
    res = {"span_d": span_d, "n": n, "significant": len(sig), "lang": lang}

    # cued recall, spread over ages (old matters are the point)
    P = rng.sample(sig, min(40, len(sig)))
    hit_new = hit1_new = hit_old = held_old = hit_model = hit_mean = 0
    allx = [x for x in LM.all_for(person)]
    lat = []
    for x in P:
        cue = rng.choice(x["it"]["cues"])
        t0 = time.time()
        A = LM.attention(person, cue, now=now)
        lat.append(time.time() - t0)
        ids = [a[1]["sid"] for a in A]
        hit_new += x["id"] in ids
        hit1_new += bool(ids) and ids[0] == x["id"]
        hit_old += x["id"] in old_top
        held_old += x["id"] in old_held
        hit_model += now - x["last"] < 2 * DAY
        S = LM._sims(cue, [y["what"] for y in allx])          # meaning only, no time / importance / status
        top = sorted(S, key=lambda i: -S[i])[:5]
        hit_mean += x["id"] in [allx[i]["sid"] for i in top]
    k = float(len(P) or 1)
    res["cued"] = {"probes": len(P), "new_top5": hit_new / k, "new_top1": hit1_new / k, "old_top5": hit_old / k,
                   "old_still_held": held_old / k, "model_alone": hit_model / k, "meaning_only_top5": hit_mean / k,
                   "median_age_d": sorted((now - x["t0"]) / DAY for x in P)[len(P) // 2] if P else 0}
    # prospective: due in the last 10 days, never touched since it came due, no cue
    D = [x for x in state if x["sig"] and x["expect_t"] and now - 10 * DAY <= x["expect_t"] <= now and x["last"] < x["expect_t"]
         and not x["resolved_t"]]
    unrelated = "il fait beau aujourd'hui, rien de spécial" if lang == "fr" else "nice weather today, nothing special"
    A = LM.attention(person, unrelated, now=now)
    ids = set(a[1]["sid"] for a in A)
    res["prospective"] = {"due": len(D), "new_in_mind": (sum(x["id"] in ids for x in D) / float(len(D))) if D else None,
                          "old_in_mind": (sum(x["id"] in old_top for x in D) / float(len(D))) if D else None,
                          "note": "at most 5 places: with more due items than places the ceiling is 5/due"}
    # resolved then mentioned again
    Rz = [x for x in sig if x["resolved_t"]][:15]
    hr = 0
    for x in Rz:
        hr += x["id"] in [a[1]["sid"] for a in LM.attention(person, rng.choice(x["it"]["cues"]), now=now)]
    res["resolved_recall"] = {"probes": len(Rz), "new": (hr / float(len(Rz))) if Rz else None, "old": 0.0 if Rz else None}
    st = {x["id"]: x for x in state}
    res["false_settled_share"] = sum(1 for a in A if st[a[1]["sid"]]["resolved_t"]) / float(len(A) or 1)
    res["latency_ms"] = {"median": 1000 * sorted(lat)[len(lat) // 2] if lat else 0, "max": 1000 * max(lat) if lat else 0}
    return person, res


def main():
    sizes = [(30, 100), (180, 500), (365, 1000), (1095, 1000), (1095, 2000)]
    if "--quick" in sys.argv:
        sizes = [(30, 100), (365, 500)]
    out = []
    persons = []
    for i, (span, n) in enumerate(sizes):
        for lang in ("fr", "en"):
            p, r = run(span, n, 100 + i, lang)
            persons.append(p)
            out.append(r)
            print("%5dd %5d %s | cued new top5 %.2f top1 %.2f | meaning-only %.2f | old top5 %.2f held %.2f | model %.2f | prosp new %s old %s | "
                  "resolved new %s | false %.2f | %.0f ms" % (
                      span, n, lang, r["cued"]["new_top5"], r["cued"]["new_top1"], r["cued"]["meaning_only_top5"], r["cued"]["old_top5"],
                      r["cued"]["old_still_held"], r["cued"]["model_alone"],
                      "-" if r["prospective"]["new_in_mind"] is None else "%.2f" % r["prospective"]["new_in_mind"],
                      "-" if r["prospective"]["old_in_mind"] is None else "%.2f" % r["prospective"]["old_in_mind"],
                      "-" if r["resolved_recall"]["new"] is None else "%.2f" % r["resolved_recall"]["new"],
                      r["false_settled_share"], r["latency_ms"]["median"]), flush=True)
            pickle.dump(CACHE, open(CACHE_F, "wb"))
    # isolation: every other person's cues against the first person's store
    leak = 0
    for p in persons[1:]:
        for sc, x, why, H in LM.attention(persons[0], "j'ai accompagné ta mère à son rendez-vous", now=time.time()):
            leak += x["person"] != persons[0]
    iso = {"cross_person_results": leak}
    print("isolation: cross-person results %d" % leak)
    R = {"date": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "embedding": "bge-m3 (local Ollama)", "runs": out,
         "isolation": iso, "assumptions": {"model_alone": "sees the last ~2 days of chat",
                                           "old": "kino_human3 rules before 2026-12-09 evening (12 threads, 30 days, top 5 by kind/age)"}}
    f = os.path.join(HERE, "results", "lifemem_longitudinal_%s.json" % time.strftime("%Y%m%d_%H%M"))
    json.dump(R, open(f, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("saved", f)


if __name__ == "__main__":
    main()
