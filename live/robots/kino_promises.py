"""kino_promises.py (2026-11-04, owner list 10 items 3 and 4). Two things a person learns about their own word.

  promises   "From now on I'll only say it's in once the tool accepts it" - said once, a promise is then KEPT, and the
             keeping speaks; saying it in every message is noise. Each of his messages is read for standing promises
             (a policy about how he will act from now on, not a one-off to-do - those are kino_commit); a promise he states
             again is counted. He reads which promises he has already made to this person and how often he has repeated
             them - whether to say it again is his to feel (after breaking one, saying it again is owning it).
  estimates  the quick number he gives before the facts (the risk before the fill) against the real one after; over time he
             knows how far off his quick estimates run with this kind of number, the way a person learns "my guesses
             run low" - and can say "roughly", or wait for the real number.
Any field: a promise is any "from now on" about how he acts; an estimate is any number later measured.
"""
import io, json, os, re, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
STORE = os.path.join(HERE, "kino_promises.json")
_LOCK = __import__("kino_state").xlock("kino_promises")


def _load():
    try:
        return json.load(io.open(STORE, encoding="utf-8"))
    except Exception:
        return {}


def _mut(fn):
    with _LOCK:
        d = _load()
        out = fn(d)
        tmp = STORE + ".tmp"
        json.dump(d, io.open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        os.replace(tmp, STORE)
        return out


def person_of(uid):
    """one person = one record, whatever login they write from (persons.json)"""
    try:
        return (json.load(io.open(os.path.join(HERE, "persons.json"), encoding="utf-8")) or {}).get(uid) or uid
    except Exception:
        return uid


def _close(a, B, bar=0.78):
    """index of the text of B that MEANS the same as a, or None. Meaning comes from the multilingual embedding
    (kino_recall.similar); when it does not answer, only the very same sentence counts - words are never matched."""
    if not B:
        return None
    na = " ".join(str(a).lower().split())
    for i, b in enumerate(B):
        if " ".join(str(b).lower().split()) == na:
            return i
    try:
        sim = __import__("kino_recall").similar(a, B)
    except Exception:
        sim = None
    if not sim:
        return None
    i = max(range(len(sim)), key=lambda k: sim[k])
    return i if sim[i] >= bar else None


def note_standing(person, texts, t=None):
    """the standing promises a reading found in one of his messages (kino_commit.extract_read): new, or said again"""
    found = [" ".join(str(x).split())[:200] for x in (texts or []) if str(x or "").strip()]
    if not found:
        return

    def f(d):
        P = d.setdefault(person, {})
        L = P.setdefault("promises", [])
        for s in found:
            i = _close(s, [x["text"] for x in L])
            if i is not None:
                L[i]["n"] += 1
                L[i]["last"] = float(t or time.time())
            else:
                L.append({"text": s, "t": float(t or time.time()), "last": float(t or time.time()), "n": 1})
        P["promises"] = L[-20:]
    _mut(f)


def promises_line(person):
    now = time.time()
    L = [x for x in (_load().get(person) or {}).get("promises") or [] if now - x["last"] < 7 * 86400]
    if not L:
        return ""
    L.sort(key=lambda x: -x["n"])
    return ("Standing promises you have already made him (said once, a promise is then kept - the keeping speaks): %s."
            % " | ".join("\"%s\" (said %d time%s, first %s UTC)" % (x["text"][:120], x["n"], "" if x["n"] == 1 else "s",
                                                                 time.strftime("%d/%m %H:%M", time.gmtime(x["t"]))) for x in L[:4]))


# ---- estimates -------------------------------------------------------------------------------------------------------
MONEY = re.compile(r"(?:\$\s?(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?)\s?(?:\$|dollars?))", re.I)


def note_estimate(person, kind, said_text, real):
    """the first money figure in what he said before, against the real one measured after"""
    m = MONEY.search(str(said_text or ""))
    if not m or real is None:
        return None
    try:
        est = float((m.group(1) or m.group(2)).replace(",", "."))
        real = float(real)
    except Exception:
        return None

    def f(d):
        P = d.setdefault(person, {})
        E = P.setdefault("estimates", {}).setdefault(kind, [])
        E.append({"t": time.time(), "said": est, "real": real})
        P["estimates"][kind] = E[-30:]
    _mut(f)
    return est, real


def estimates_line(person):
    E = (_load().get(person) or {}).get("estimates") or {}
    out = []
    for kind, L0 in E.items():
        L = L0[-12:]
        if len(L) < 3:
            continue
        rel = [abs(x["said"] - x["real"]) / max(0.01, abs(x["real"])) for x in L]
        low = sum(1 for x in L if x["said"] < x["real"] - 1e-9)
        # 2026-11-04 (list 14 item 3): knowing it should change what he does - his own correction factor, and whether his
        # error has actually come down since he knew (the last 4 against the 8 before)
        ratios = sorted(x["real"] / x["said"] for x in L if x["said"] > 0)
        fac = ratios[len(ratios) // 2] if ratios else 1.0
        tr = ""
        if len(L0) >= 8:
            e_new = sum(abs(x["said"] - x["real"]) / max(0.01, abs(x["real"])) for x in L0[-4:]) / 4
            e_old = sum(abs(x["said"] - x["real"]) / max(0.01, abs(x["real"])) for x in L0[-12:-4]) / len(L0[-12:-4])
            tr = "; since you knew it your error went from %d%% to %d%%" % (round(100 * e_old), round(100 * e_new))
        out.append("%s: off by %d%% on average over the last %d (%d too low, %d too high; last: said %.2f, was %.2f) - your own "
                   "correction: multiply your quick number by about %.1f%s"
                   % (kind, round(100 * sum(rel) / len(rel)), len(L), low, len(L) - low, L[-1]["said"], L[-1]["real"], fac, tr))
    if not out:
        return ""
    return "How your quick estimates compare with the real numbers measured after: " + "; ".join(out) + "."



def insights_line(person, ai_texts):
    """2026-11-04 (owner list 13 item 3): a solid pattern he found in himself and has not told the person - a person who finds
    one often says it once, in passing, at a calm moment; it builds trust and lets the other check it"""
    D = _load().get(person) or {}
    told = D.get("told") or {}
    said = [str(x) for x in ai_texts[-3:] if str(x or "").strip()]
    found = []
    for kind, L in (D.get("estimates") or {}).items():
        L = L[-12:]
        if len(L) >= 4:
            err = sum(abs(x["said"] - x["real"]) / max(0.01, abs(x["real"])) for x in L) / len(L)
            low = sum(1 for x in L if x["said"] < x["real"])
            if err >= 0.25:
                found.append(("est:" + kind, "your %s are off by about %d%% (%s)" % (kind, round(100 * err),
                                                                                  "mostly too low" if low > len(L) / 2 else "mostly too high")))
    for x in D.get("promises") or []:
        if x["n"] >= 5:
            found.append(("prom:" + x["text"][:40], "you repeated the same promise %d times (\"%s\")" % (x["n"], x["text"][:80])))
    out = []
    for key, txt in found:
        if key in told:
            continue
        if _close(txt, said, bar=0.72) is not None:   # he just said it (by meaning) - told
            _mut(lambda d, key=key: d.setdefault(person, {}).setdefault("told", {}).__setitem__(key, time.time()))
            continue
        out.append(txt)
    if not out:
        return ""
    return ("Something you have found out about yourself with him and not told him: %s. People who notice a pattern in themselves "
            "often say it once, in passing, when the moment is calm - and what they will do about it." % "; ".join(out[:2]))
