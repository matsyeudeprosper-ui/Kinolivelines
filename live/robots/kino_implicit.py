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
_LK = threading.Lock()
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


def _valid_vector(v):
    return (isinstance(v, (list, tuple)) and bool(v)
            and all(isinstance(x, (int, float)) and not isinstance(x, bool)
                    and math.isfinite(x) for x in v)
            and any(v))


def _cos(a, b):
    # Different dimensions or malformed vectors are not comparable.
    if not _valid_vector(a) or not _valid_vector(b) or len(a) != len(b):
        return None
    na, nb = math.hypot(*a), math.hypot(*b)
    if not na or not nb or not math.isfinite(na) or not math.isfinite(nb):
        return None
    return max(-1.0, min(1.0, sum((x / na) * (y / nb) for x, y in zip(a, b))))


def _fade(t, now):
    return 0.5 ** (max(0.0, now - float(t)) / (HALF_LIFE_D * 86400))


def _learn(text, valence, now=None):
    now = now or time.time()
    text = " ".join(str(text or "").split())[:300]
    if not text:
        return None
    try:
        import kino_recall as R
        m = R.backend()
        if not m:
            return None
        actual_model, vec = R.embed([text], model=m, timeout=20)
        if actual_model != m or not vec or not _valid_vector(vec[0]):
            return None
        v0 = list(vec[0])
    except Exception:
        return None
    try:
        val = float(valence)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(val):
        return None
    val = max(-1.0, min(1.0, val))
    with _LK:
        d = _load()
        T = d.setdefault("traces", [])
        best, bc = None, 0.0
        for x in T:
            # Unknown legacy provenance cannot be inferred from dimension
            # alone. Keep the record, but do not merge incompatible spaces.
            if x.get("model") != actual_model:
                continue
            c = _cos(v0, x.get("vec"))
            if c is not None and c > bc:
                best, bc = x, c
        if best is not None and bc >= MERGE:
            n = int(best.get("n") or 1)
            w = _fade(best["t"], now)          # an old trace weighs less against the new event
            best["v"] = round((best["v"] * n * w + val) / (n * w + 1), 4)
            best["n"], best["t"] = n + 1, now
        else:
            T.append({"label": text[:120], "model": actual_model, "vec": v0,
                      "v": round(val, 4), "n": 1, "t": now})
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
    for i, v in known.items():
        num = den = 0.0
        for x in T:
            if x.get("model") != m:
                continue
            c = _cos(v, x.get("vec"))
            if c is not None and c >= NEAR:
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
