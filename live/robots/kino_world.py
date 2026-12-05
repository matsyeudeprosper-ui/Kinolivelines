"""kino_world.py (2026-11-29, KINO V7 - an internal model of the world and its causes; owner: "a deeper internal representation of
the world... causal relationships").

His predictions (kino_expect) are causal experience: "in THIS situation, I expected THAT" - and then what really came. Until now
nothing learned from them (29/11: sure at 64 %, right 42 %). Here every resolved prediction becomes a CASE in meaning-space
(bge-m3): the situation and the guess, whether it held, and what actually followed. Two uses, no model call, no word list:

- calibrate(about, guess, conf): a new prediction meets the real record of similar past ones - its confidence moves toward how
  often such guesses actually held (at most 70 % of the way, only as far as the evidence is dense). Measured by replaying his
  own history in time order (each guess judged only by what came before it): see __main__ / study note in the roadmap.
- lessons(n): "in situations like X, what actually came was Y" - the strongest cause->effect links he has lived, for his mind.

Store robots/kino_world.json (cases with vectors). Learned on every resolution (kino_expect._outcome), seeded from his history.
"""
import json, math, os, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_world.json")
_LK = __import__("kino_state").xlock("kino_world")
NEAR = 0.50            # bge-m3: a past case this close in meaning is evidence about this one
MAX_PULL = 0.70        # never replace his own judgement entirely
FULL_AT = 4.0          # evidence weight at which the record pulls fully (MAX_PULL)


def _load():
    try:
        return json.load(open(STORE, encoding="utf-8"))
    except Exception:
        return {"cases": []}


def _save(d):
    tmp = STORE + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"))
    os.replace(tmp, STORE)


def _cos(a, b):
    s = sum(x * y for x, y in zip(a, b))
    return s / ((math.sqrt(sum(x * x for x in a)) or 1) * (math.sqrt(sum(y * y for y in b)) or 1))


def _vec(text, timeout=4):
    try:
        import kino_recall as R
        m = R.backend()
        if not m:
            return None
        _, v = R.embed([str(text)[:500]], model=m, timeout=timeout)
        return list(v[0]) if v and v[0] else None
    except Exception:
        return None


def _key(about, guess):
    return ("%s -> %s" % (str(about or "").strip(), str(guess or "").strip()))[:500]


def learn(rec):
    """a resolved prediction (kino_expect record) becomes a case"""
    if rec.get("outcome") not in ("as_expected", "different", "opposite"):
        return None
    v = _vec(_key(rec.get("about"), rec.get("guess")), timeout=20)
    if not v:
        return None
    with _LK:
        d = _load()
        if any(c.get("id") == rec.get("id") for c in d["cases"]):
            return None
        d["cases"].append({"id": rec.get("id"), "t": float(rec.get("t") or time.time()), "kind": rec.get("kind"),
                           "about": str(rec.get("about") or "")[:160], "guess": str(rec.get("guess") or "")[:200],
                           "came": str(rec.get("came") or "")[:200], "hit": 1 if rec["outcome"] == "as_expected" else 0,
                           "conf": rec.get("conf"), "vec": [round(x, 5) for x in v]})
        d["cases"] = d["cases"][-600:]
        _save(d)
    return True


def _evidence(v, cases):
    num = den = 0.0
    for c in cases:
        s = _cos(v, c["vec"])
        if s >= NEAR:
            w = (s - NEAR) / (1 - NEAR)
            num += w * c["hit"]
            den += w
    return num, den


def calibrate(about, guess, conf, vec=None, cases=None):
    """-> (new_conf, evidence) - the confidence moved toward how often similar guesses really held"""
    try:
        conf = float(conf)
    except Exception:
        return conf, 0.0
    v = vec or _vec(_key(about, guess))
    C = cases if cases is not None else _load()["cases"]
    if not v or not C:
        return conf, 0.0
    num, den = _evidence(v, C)
    if den <= 0:
        return conf, 0.0
    rate = num / den
    k = MAX_PULL * min(den, FULL_AT) / FULL_AT
    return round(conf * (1 - k) + rate * k, 2), round(den, 2)


def recalibrate_open(limit=5):
    """the app's loop: open predictions made before their meaning was known get calibrated now (they resolve hours later)"""
    import kino_expect as X
    todo = []
    with X._LK:
        for x in X._load().get("open") or []:
            if not x.get("cal") and len(todo) < limit:
                todo.append(dict(x))
    done = 0
    for x in todo:
        own = x.get("conf_own", x.get("conf"))
        new, ev = calibrate(x.get("about"), x.get("guess"), own)
        with X._LK:
            d = X._load()
            for y in d.get("open") or []:
                if y["id"] == x["id"]:
                    y["conf"], y["cal"], y["cal_ev"] = new, True, ev
            X._save(d)
        done += 1
    return done


def person_record(person, n=3):
    """29/11 (imagination grounded in lived experience): how right his picturing of THIS person has been, and the last times -
    what he expected of them, and what actually came (their own record only - never another person's)"""
    if not person:
        return ""
    try:
        import kino_expect as X
        D = [x for x in X._load().get("done") or [] if x.get("person") == person]
    except Exception:
        return ""
    if not D:
        return ""
    hit = sum(1 for x in D if x.get("outcome") == "as_expected")
    last = " | ".join("tu attendais « %s » - est venu : « %s »" % (str(x.get("guess"))[:90], str(x.get("came"))[:90]) for x in D[-n:])
    return "Ce que tu as imaginé de lui avant s'est vérifié %d fois sur %d. Les dernières fois : %s" % (hit, len(D), last)


def lessons(n=4, kind=None):
    """the strongest lived links, for his mind: what actually followed in situations like these"""
    C = [c for c in _load()["cases"] if (kind is None or c.get("kind") == kind) and c.get("came")]
    C = sorted(C, key=lambda c: -float(c["t"]))[:n]
    return " | ".join("quand « %s », tu attendais « %s » - ce qui est venu : « %s »" % (c["about"][:80], c["guess"][:80], c["came"][:100])
                      for c in C)


def replay():
    """his own history in time order, each guess calibrated ONLY by the cases before it -> Brier before/after"""
    C = sorted(_load()["cases"], key=lambda c: c["t"])
    b0 = b1 = 0.0
    n = moved = 0
    for i, c in enumerate(C):
        if not isinstance(c.get("conf"), (int, float)):
            continue
        new, ev = calibrate(c["about"], c["guess"], c["conf"], vec=c["vec"], cases=C[:i])
        b0 += (c["conf"] - c["hit"]) ** 2
        b1 += (new - c["hit"]) ** 2
        n += 1
        moved += 1 if ev > 0 else 0
    return {"n": n, "brier_his": round(b0 / n, 4) if n else None, "brier_calibrated": round(b1 / n, 4) if n else None,
            "calibrated_cases": moved}


if __name__ == "__main__":
    import sys
    if "--seed" in sys.argv:
        import kino_expect as X
        k = sum(1 for r in X._load().get("done") or [] if learn(r))
        print("seeded", k, "cases")
    print("cases:", len(_load()["cases"]), "| replay:", replay())
