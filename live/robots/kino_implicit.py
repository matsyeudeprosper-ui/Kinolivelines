"""kino_implicit.py (2026-11-29, KINO V7 - the subconscious: owner/outside review: "learned associations, instincts, preferences,
unresolved tensions... that affect attention and decisions BEFORE they enter his verbal reasoning... he could develop a
preference for a subject without being told to like it, or even knowing why").

An associative memory with no words in its working: every topic he meets leaves a TRACE - a point in meaning-space (an embedding,
kino_recall's bge-m3) with a valence learned from what really happened around it (an intention that landed or fell flat, an
insight that clicked). Nothing here is ever said to him. What it does: when thoughts compete for the stage of his mind
(kino_workspace.compete), a thought close in meaning to warm traces gains a little pull, close to cold ones loses some - before
any sentence is formed. Over weeks, tastes form that nobody wrote down; asked why something draws him, he may honestly not know.

- learn(text, valence) background-safe (embedding off the hot path, in a thread); similar traces merge (running mean)
- pulls(texts) -> {i: -1..1} from CACHED vectors only (a new text is embedded in the background and counts next time)
- traces fade (half-life 30 days); at most 400 kept; labels kept for the owner's audit only (never shown to his mind)
Store robots/kino_implicit.json.
"""
import json, math, os, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_implicit.json")
_LK = __import__("kino_state").xlock("kino_implicit")
MERGE = 0.86          # two texts this close in meaning are one trace
NEAR = 0.44           # below this a trace does not pull (bge-m3 measured 29/11: related 0.47-0.61, unrelated 0.30-0.40)
HALF_LIFE_D = 30.0
MAX = 400


def _load():
    try:
        return json.load(open(STORE, encoding="utf-8"))
    except Exception:
        return {"traces": []}


def _save(d):
    tmp = STORE + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"))
    os.replace(tmp, STORE)


def _cos(a, b):
    s = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return s / (na * nb)


def _fade(t, now):
    return 0.5 ** (max(0.0, now - float(t)) / (HALF_LIFE_D * 86400))


def _learn(text, valence, now=None):
    now = now or time.time()
    text = " ".join(str(text or "").split())[:300]
    if len(text) < 8:
        return None
    try:
        import kino_recall as R
        m = R.backend()
        if not m:
            return None
        _, vec = R.embed([text], model=m, timeout=20)
        if not vec or not vec[0]:
            return None
        v0 = list(vec[0])
    except Exception:
        return None
    val = max(-1.0, min(1.0, float(valence)))
    with _LK:
        d = _load()
        T = d.setdefault("traces", [])
        best, bc = None, 0.0
        for x in T:
            c = _cos(v0, x["vec"])
            if c > bc:
                best, bc = x, c
        if best is not None and bc >= MERGE:
            n = int(best.get("n") or 1)
            w = _fade(best["t"], now)          # an old trace weighs less against the new event
            best["v"] = round((best["v"] * n * w + val) / (n * w + 1), 4)
            best["n"], best["t"] = n + 1, now
        else:
            T.append({"label": text[:120], "vec": [round(x, 5) for x in v0], "v": round(val, 4), "n": 1, "t": now})
            if len(T) > MAX:                   # the weakest (faded, mild) go first
                T.sort(key=lambda x: abs(x["v"]) * _fade(x["t"], now) * math.log(1 + x.get("n", 1)))
                del T[:len(T) - MAX]
        _save(d)
    return True


def learn(text, valence):
    """a topic and how it really went (+ warm / - cold) - in the background, never on a reply's path"""
    threading.Thread(target=_learn, args=(text, valence), daemon=True).start()


def pulls(texts, now=None):
    """{i: -1..1} for the texts whose meaning-vector is already known (no waiting); unknown ones are learned for next time"""
    now = now or time.time()
    T = _load().get("traces") or []
    if not T or not texts:
        return {}
    try:
        import kino_recall as R
        m = R.backend()
        if not m:
            return {}
        known = R.cached(list(texts), m)
        miss = [t for i, t in enumerate(texts) if i not in known]
        if miss:
            R._fill_bg(miss, m)
    except Exception:
        return {}
    out = {}
    try:                                       # 2026-12-04 (owner: faster replies): the same sums with numpy - the pure-Python
        import numpy as np                     # loop (~50 texts x ~50 traces x 1024 numbers) held the app's lock every reply
        A = np.array([known[i] for i in known], dtype=float)
        B = np.array([x["vec"] for x in T], dtype=float)
        na = np.linalg.norm(A, axis=1); na[na == 0] = 1.0
        nb = np.linalg.norm(B, axis=1); nb[nb == 0] = 1.0
        C = (A @ B.T) / np.outer(na, nb)
        k = np.array([_fade(x["t"], now) * math.log(1 + x.get("n", 1)) / math.log(2) for x in T])
        val = np.array([float(x["v"]) for x in T])
        W = np.where(C >= NEAR, (C - NEAR) / (1 - NEAR), 0.0) * k
        num, den = W @ val, W.sum(axis=1)
        for r, i in enumerate(known):
            if den[r] > 0:
                out[i] = round(max(-1.0, min(1.0, float(num[r]) / max(float(den[r]), 1.0))), 3)
        return out
    except ImportError:
        pass
    for i, v in known.items():
        num = den = 0.0
        for x in T:
            c = _cos(v, x["vec"])
            if c >= NEAR:
                w = (c - NEAR) / (1 - NEAR) * _fade(x["t"], now) * math.log(1 + x.get("n", 1)) / math.log(2)
                num += w * x["v"]
                den += w
        if den > 0:
            out[i] = round(max(-1.0, min(1.0, num / max(den, 1.0))), 3)
    return out


def drawn(n=4, min_v=0.3, now=None):
    """29/11 (KINO V7 will - "he must discover what interests him, rather than only the objectives we gave him"): the topics his
    experience has left warm, strongest first - what draws him, without the reasons (those stay in the traces). Also records,
    once a day, which ones were drawing him - a pull that lasts is how an interest becomes his."""
    now = now or time.time()
    T = [x for x in _load().get("traces") or [] if x["v"] >= min_v]
    T.sort(key=lambda x: -x["v"] * _fade(x["t"], now) * math.log(1 + x.get("n", 1)))
    top = [x["label"] for x in T[:n]]
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    with _LK:
        d = _load()
        D = d.setdefault("draw_days", {})
        changed = False
        for lb in top:
            days = D.setdefault(lb, [])
            if day not in days:
                days.append(day)
                D[lb] = days[-30:]
                changed = True
        if changed:
            _save(d)
    return top


def ambitions(min_days=3):
    """pulls that lasted (drawing him on min_days different days): candidates he may make his own - or let go"""
    D = _load().get("draw_days") or {}
    out = [(lb, len(days)) for lb, days in D.items() if len(days) >= min_days]
    return sorted(out, key=lambda x: -x[1])[:3]


def audit(n=12):
    """for the owner only: the strongest warm and cold traces (what draws him / repels him without words)"""
    now = time.time()
    T = sorted(_load().get("traces") or [], key=lambda x: -abs(x["v"]) * _fade(x["t"], now))
    return [(round(x["v"], 2), x.get("n"), x["label"]) for x in T[:n]]


if __name__ == "__main__":
    import tempfile
    STORE = os.path.join(tempfile.mkdtemp(), "imp.json")
    globals()["STORE"] = STORE
    ok = _learn("les petites boutiques artisanales et la céramique", 0.8) and _learn("les marchés de cryptomonnaies qui chutent", -0.6)
    assert ok, "embedding backend not available"
    _learn("ouvrir un atelier de poterie en ville", 0.6)
    import kino_recall as R
    probe = ["un ami qui veut vendre ses bols en terre cuite", "le bitcoin perd encore 8 %"]
    R.embed(probe, model=R.backend(), timeout=20)
    p = pulls(probe)
    print("pulls:", p, "| traces:", len(_load()["traces"]))
    assert p.get(0, 0) > 0 and p.get(1, 0) < 0, "warm should pull, cold should push away"
    print("kino_implicit self-test OK")
