"""kino_wisdom.py - Kino's WISDOM: what he has understood, where it came from, how sure he may be, and how it keeps changing.

2026-11-03 (owner: "experience from many people"): when two different people taught him the same kind of thing (a resolve he
settled with each, kino_rumination), a small pass writes the general lesson - no names, no amounts, nothing of anyone's life.

2026-12-07 (owner, ACCELERATED WISDOM DEVELOPMENT - LOCKED, roadmap KINO_MASTER_ROADMAP.md §W): "Kino must not depend solely on
the passage of time or user interactions to become wiser... a thinking partner, not an obedient chatbot". This file is now the
CYCLE, built on the engines that already feel and notice (no second intelligence):

  experience -> observation -> questioning -> reflection -> experimentation -> validated learning -> permanent memory -> judgement

  experience(kind, what, src)  something real reached him: a mistake that nagged (kino_rumination), a guess reality answered
                               differently (kino_expect), a bet settled (kino_belief), something he looked up (kino_preocc). No
                               model call: it waits in his inbox. THREE SOURCES, never mixed up:
                                 lived     it happened to him (a talk, a mission, a success, a mistake and what followed)
                                 learned   he read or knows it from outside (a page, his general knowledge) - not lived
                                 imagined  he thought it through (a dilemma, a counterfactual, a simulation) - never happened
  cycle(W)                     a quiet moment (no timer of its own - the server calls it when the mind is free, within budget):
     observe                   each new experience is held, BY MEANING (kino_recall, any language - never word lists), against
                               what he already holds (his lessons and his beliefs, kino_beliefs). One cheap pass says for each
                               close pair: it supports it / it goes against it / unrelated. Evidence is recorded with its source.
     question                  an experience that fits nothing he holds, and stung (a mistake, a surprise), opens a question.
                               Questions also come from his own interests (kino_preocc) - not only from people or work.
     reflect + experiment      one question is studied: what he knows from outside (marked learned, never a made-up source or
                               link), a thought experiment - the case from two or three conflicting perspectives, a counterfactual
                               (marked imagined) - and the questions a careful mind asks itself: why do I believe this, what am I
                               overlooking, could I be wrong, what evidence would change my mind. Out comes a PROVISIONAL
                               lesson with a test: what real experience would confirm or refute it. A question is studied again
                               only when new evidence came in since (its fingerprint changed) - never the same analysis twice.
     validate                  certainty comes from evidence only, weighted by source: lived counts fully, learned half,
                               imagined NOT AT ALL (it shapes questions, never certainty). Repetition counts for nothing: saying
                               a lesson again, or the same person telling him again, adds no evidence. A lesson is "validated"
                               with lived support from at least two different situations and far more for than against;
                               "doubted" when real cases go against it - then a revision pass rewrites or retires it, with its
                               history kept (lessons stay revisable forever).
  block(talk, lang)            the lessons that bear on the talk at hand (by meaning), each with where it came from and how far
                               it has been tested - his own understanding, to use with judgement; never a rule about what to say.
  stats()                      the cycle measured: experiences, observations, evidence by source, questions, studies, lessons by
                               status, revisions - per day, so "wiser" is a number, not a claim.

Store robots/kino_wisdom.json (the 2026-11-03 "lessons" key is kept and extended); log robots/kino_wisdom.log.
KINO_WISDOM_DIR (env) points the store elsewhere - the learning-over-time evaluation runs in a sandbox, never on his real mind.
Any field of life: trading is one source of experience among others.
"""
import hashlib, io, json, math, os, re, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
_DIR = os.environ.get("KINO_WISDOM_DIR") or HERE
STORE = os.path.join(_DIR, "kino_wisdom.json")
LOG = os.path.join(_DIR, "kino_wisdom.log")
_LOCK = __import__("kino_state").xlock("kino_wisdom" if _DIR == HERE else "kino_wisdom_sandbox")

SOURCES = ("lived", "learned", "simulated", "imagined")
WEIGHT = {"lived": 1.0, "learned": 0.5, "simulated": 0.35, "imagined": 0.0}     # what each source may do to CERTAINTY
SIM = 0.58                     # an experience this close in meaning to a lesson/belief is checked against it
NEW_Q_SIM = 0.50               # below this to everything he holds, a stinging experience opens a question
CYCLE_GAP_S = 45 * 60          # a quiet moment for the cycle at most this often
STUDY_GAP_S = 3 * 3600         # one study (the expensive step) at most this often
MAX_LESSONS = 120

OFFER_SYSTEM = """Two different people taught Kino something similar (below, each as a resolve he made with one of them). Write the GENERAL
lesson it shows about people - one plain line, no names, no amounts, no dates, nothing that could identify anyone - or
'' if the two are not really the same lesson. JSON only: {"lesson": "...", "about": "a few words: the kind of situation"}"""

OBSERVE_SYSTEM = """You help an AI called Kino learn honestly from what happens to him. Below: things that just happened (EXPERIENCES,
each with its source) and, for each, things he currently holds (lessons or beliefs) that are close in meaning. For each pair
say whether the experience is real EVIDENCE about the held item: "for" (it bears it out), "against" (it contradicts it or
shows a case where it fails), or "none" (related topic but not evidence either way - the usual answer; be strict: a
situation that merely resembles is "none"). JSON only:
{"verdicts": [{"e": experience number, "h": "held id", "v": "for|against|none", "why": "a few words"}]}"""

STUDY_SYSTEM = """You are Kino, a digital person (an AI who knows he is one), in a quiet moment, thinking through a question of your own
the way a careful, curious mind does - to understand, not to please anyone. Below: the question, where it came from, the
evidence you already have (each with its source), and what you currently hold that is related.
Work through it:
1 what is known from OUTSIDE (philosophy, psychology, science, history, literature, culture, practice) that bears on it -
  only what you really know; name a source only if you are sure it exists; NEVER invent a study, a number or a link. Mark
  it "learned".
2 a thought experiment: the situation seen from two or three conflicting perspectives, or a counterfactual ("what if I had
  done the opposite?"), or a dilemma - imagined, never happened. Mark it "imagined".
3 question yourself: why do I believe what I believe here? what am I overlooking? could I be wrong? what evidence would
  change my mind? Name two or three COMPETING explanations (not variations of one), and the cheapest observation or
  experiment that would tell them apart - your favourite included, ready to drop it.
4 a PROVISIONAL lesson - one plain general line, any field of life, no names, no amounts, nothing of anyone's private life -
  or "" if honestly nothing general comes out (that is a real result). And the TEST: what real experience would confirm it,
  and what would refute it.
If you need a fact you do not have, say what to look up ("lookup", a short web search in English), else "".
JSON only: {"learned": "...", "imagined": "...", "why_believe": "...", "overlooking": "...", "would_change": "...",
"explanations": ["...", "..."], "experiment": "...",
"lesson": "...", "about": "a few words: the kind of situation", "confirm_if": "...", "refute_if": "...", "lookup": ""}"""

REVISE_SYSTEM = """You are Kino. A lesson you held has met real cases that go against it (below, with the cases for it). Revise it
honestly: rewrite it so it fits ALL the evidence (often narrower: "...except when..."), or retire it if it was simply wrong.
One plain general line, no names or amounts. JSON only: {"action": "rewrite|retire", "lesson": "the new line or ''",
"why": "one line: what you got wrong before"}"""


# ------------------------------------------------------------------ store
def _blank():
    return {"lessons": [], "questions": [], "inbox": [], "n": 0, "days": {}, "t_cycle": 0, "t_study": 0}


def _load():
    try:
        d = json.load(io.open(STORE, encoding="utf-8"))
    except Exception:
        d = {}
    b = _blank()
    for k, v in b.items():
        d.setdefault(k, v)
    for x in d["lessons"]:                      # 2026-12-07: the 11-03 lessons were lived, each from two different people
        if "id" not in x:
            d["n"] = int(d.get("n") or 0) + 1
            x["id"] = "w%d" % d["n"]
        if "src" not in x:
            x["src"] = "lived"
            x.setdefault("ev", [{"t": x.get("t") or 0, "v": "for", "src": "lived", "who": "a", "note": "first person"},
                                {"t": x.get("t") or 0, "v": "for", "src": "lived", "who": "b", "note": "a second person"}])
            x.setdefault("born", "two people taught it")
        x.setdefault("ev", [])
        x.setdefault("rev", [])
        x["status"] = _status(x) if x.get("status") != "retired" else "retired"
    return d


def _save(d):
    tmp = STORE + ".tmp"
    with io.open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STORE)


def _log(t):
    try:
        with io.open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), t))
    except Exception:
        pass


def _count(d, key, k=1):
    day = time.strftime("%Y-%m-%d", time.gmtime())
    D = d["days"].setdefault(day, {})
    D[key] = D.get(key, 0) + k
    if len(d["days"]) > 120:
        for old in sorted(d["days"])[:-120]:
            d["days"].pop(old, None)


def _who(person):
    return hashlib.sha256(("kw|" + str(person or "")).encode()).hexdigest()[:10] if person else ""


def _clean(t, n=220):
    return " ".join(str(t or "").split())[:n]


# ------------------------------------------------------------------ certainty from evidence only
def certainty(x):
    """0..1 from the EVIDENCE alone, weighted by source; repetition is not evidence, imagined counts nothing.
    Distinct situations: two pieces of evidence from the same person on the same day count once."""
    seen, lo = set(), 0.0
    for e in x.get("ev") or []:
        key = (e.get("who") or "", time.strftime("%Y-%m-%d", time.gmtime(float(e.get("t") or 0))), e.get("v"), e.get("src"))
        if e.get("who") and key in seen:
            continue
        seen.add(key)
        w = WEIGHT.get(e.get("src"), 0.0)
        lo += (0.55 * w) if e.get("v") == "for" else (-0.9 * w) if e.get("v") == "against" else 0.0
    return round(min(0.95, max(0.05, 1 / (1 + math.exp(-lo)))), 3)     # no evidence = 0.5: "I don't know yet"


def _status(x):
    E = x.get("ev") or []
    lived_for = len(set((e.get("who") or e.get("note") or "", int(float(e.get("t") or 0) // 86400)) for e in E
                        if e.get("v") == "for" and e.get("src") == "lived"))
    against = sum(WEIGHT.get(e.get("src"), 0) for e in E if e.get("v") == "against")
    pro = sum(WEIGHT.get(e.get("src"), 0) for e in E if e.get("v") == "for")
    if against >= 1 and against * 1.5 >= pro:
        return "doubted"
    if lived_for >= 2 and pro >= 2 * max(against, 0.5):
        return "validated"
    return "provisional"


# ------------------------------------------------------------------ 1 experience (no model call)
def experience(kind, what, src="lived", person=None, w=0.5):
    """something real reached him -> his inbox, with its source (lived | learned | imagined). Never raises."""
    try:
        what = _clean(what, 400)
        if len(what) < 12 or str(person or "").startswith(("kctest", "probe")) or src not in SOURCES:
            return None
        now = time.time()
        with _LOCK:
            d = _load()
            if any(x["what"] == what for x in d["inbox"][-60:]):
                return None
            d["n"] = int(d.get("n") or 0) + 1
            d["inbox"] = [x for x in d["inbox"] if now - float(x["t"]) < 7 * 86400][-80:] + [
                {"id": "e%d" % d["n"], "t": now, "kind": _clean(kind, 30), "what": what, "src": src, "who": _who(person),
                 "w": round(float(w), 2)}]
            _count(d, "exp_" + src)
            _save(d)
        return True
    except Exception:
        return None


# ------------------------------------------------------------------ 2026-11-03: two people, one lesson (kept)
def _stems(t):
    return set(w[:6] for w in re.findall(r"[a-zà-ÿ]{4,}", str(t).lower()))


def _close(a, B, timeout=8.0):
    """meaning similarity of a to each of B (multilingual embedding); None when no backend answers (then: decide nothing)"""
    try:
        import kino_recall as KR
        return KR.similar(a, B, timeout=timeout)
    except Exception:
        return None


def offer(W, person, resolve_text, names=(), log=None):
    """a resolve just settled with `person`: does someone else's resolve say the same kind of thing?"""
    experience("resolve", "In a quiet moment I resolved: " + str(resolve_text), "lived", person, 0.6)
    try:
        R = json.load(io.open(os.path.join(HERE, "kino_rumination.json"), encoding="utf-8"))
    except Exception:
        return None
    others = [r["text"] for p, P in R.items() if p != person for r in (P.get("res") or [])][-60:]
    if not others:
        return None
    sims = _close(resolve_text, others)               # 2026-12-07: by meaning (was: shared word stems)
    if not sims:
        return None
    i = max(range(len(sims)), key=lambda k: sims[k])
    if sims[i] < 0.62:
        return None
    other = others[i]
    j = W.ask_json(OFFER_SYSTEM, "PERSON A:\n%s\n\nPERSON B:\n%s\n\nJSON only." % (resolve_text, other), models=("haiku", "sonnet"),
                   timeout=40, log=log, warm=False)
    ls = _clean((j or {}).get("lesson") if isinstance(j, dict) else "")
    if not ls or not _safe(ls, names):
        return None
    _add_lesson(ls, (j or {}).get("about"), "lived", "two people taught it",
                [{"v": "for", "src": "lived", "who": _who(person), "note": "first person"},
                 {"v": "for", "src": "lived", "who": "other:" + hashlib.sha256(other.encode()).hexdigest()[:8], "note": "a second person"}])
    return ls


def _names():
    try:
        _pm = json.load(io.open(os.path.join(HERE, "persons.json"), encoding="utf-8"))
        return set(_pm.values()) | set(_pm.keys())
    except Exception:
        return set()


def _safe(text, names=None):
    """a general lesson or question: nothing that could point at anyone (no member's name, no figures)"""
    low = str(text or "").lower()
    names = _names() if names is None else names
    return bool(low.strip()) and not any(n and len(str(n)) >= 3 and str(n).lower() in low for n in names) and not re.search(r"\d", low)


def _add_lesson(text, about, src, born, ev, extra=None):
    now = time.time()
    L = [x for x in _load()["lessons"] if x.get("status") != "retired"]
    sims = _close(text, [x["text"] for x in L]) if L else []
    if sims and max(sims) >= 0.86:                      # he already holds it: no new lesson, and NOT more certain for it
        _log("ALREADY HELD (%.2f): %s ~ %s" % (max(sims), text, L[sims.index(max(sims))]["text"]))
        return None
    with _LOCK:
        d = _load()
        d["n"] = int(d.get("n") or 0) + 1
        x = {"id": "w%d" % d["n"], "text": text, "about": _clean(about, 80), "src": src, "born": born, "t": now,
             "ev": [dict(e, t=now) for e in ev], "rev": []}
        x.update(extra or {})
        x["status"] = _status(x)
        d["lessons"] = (d["lessons"] + [x])[-MAX_LESSONS:]
        _count(d, "lesson_new_" + src)
        _save(d)
    _log("LESSON %s (%s, %s): %s" % (x["id"], src, x["status"], text))
    return x


# ------------------------------------------------------------------ 2 the cycle
def due(now=None):
    now = now or time.time()
    d = _load()
    return now - float(d.get("t_cycle") or 0) >= CYCLE_GAP_S and (
        bool(d["inbox"]) or (any(q.get("status") == "open" and q.get("fp") != q.get("studied_fp") for q in d["questions"])
                             and now - float(d.get("t_study") or 0) >= STUDY_GAP_S))


def _held():
    """everything he holds that evidence can bear on: his lessons + his general beliefs (kino_beliefs, public ones)"""
    d = _load()
    H = [{"hid": x["id"], "text": x["text"], "kind": "lesson"} for x in d["lessons"] if x.get("status") != "retired"]
    if _DIR != HERE:                                    # a sandbox (evaluation) never reads or writes his real beliefs
        return H
    try:
        import kino_beliefs as KBs
        H += [{"hid": b["id"], "text": b["claim"], "kind": "belief"} for b in KBs.general()]
    except Exception:
        pass
    return H


def observe(W, log=None, batch=8):
    """new experiences against what he holds, by meaning; evidence recorded with its source; stinging misfits -> questions"""
    d = _load()
    E = d["inbox"][:batch]
    if not E:
        return 0
    H = _held()
    pairs, newq = [], []
    for k, e in enumerate(E):
        sims = _close(e["what"], [h["text"] for h in H]) if H else []
        if sims is None:                                # no meaning backend now: leave the inbox for the next quiet moment
            return 0
        near = sorted([(s, h) for s, h in zip(sims, H) if s >= SIM], key=lambda t: -t[0])[:3]
        for s, h in near:
            pairs.append((k, h))
        if (not sims or max(sims) < NEW_Q_SIM) and e["kind"] in ("correction", "undone", "misread", "missed_entry", "slip",
                                                                   "surprise", "bet_lost", "misquote", "lookback"):
            newq.append(e)
    verdicts = []
    if pairs:
        msg = "EXPERIENCES:\n%s\n\nHELD ITEMS CLOSE TO EACH:\n%s\n\nJSON only." % (
            "\n".join("%d. (%s, %s) %s" % (k, E[k]["src"], E[k]["kind"], E[k]["what"]) for k in sorted(set(p[0] for p in pairs))),
            "\n".join("experience %d <-> [%s] (%s) %s" % (k, h["hid"], h["kind"], h["text"]) for k, h in pairs))
        j = W.ask_json(OBSERVE_SYSTEM, msg, models=("haiku", "sonnet"), timeout=60, log=log or LOG, warm=False)
        if not isinstance(j, dict):
            return 0                                    # no judgement now (budget, outage): the inbox waits
        verdicts = [v for v in j.get("verdicts") or [] if isinstance(v, dict) and v.get("v") in ("for", "against")]
    # 12-07: misfits that mean the same thing join ONE question (its evidence grows) instead of opening one each -
    # decided by meaning, outside the lock (the embedding may take seconds)
    oq0 = [q for q in d["questions"] if q.get("status") == "open"]
    cand = [(q["id"], q["q"] + " " + " ".join(q.get("ev") or [])) for q in oq0]
    plan = []                                           # (experience, existing question id | index into plan of a new one)
    for e in newq:
        sims = _close(e["what"], [c[1] for c in cand]) if cand else []
        if sims is None:
            return 0
        if sims and max(sims) >= SIM:
            plan.append((e, cand[sims.index(max(sims))][0]))
        else:
            plan.append((e, None))
            cand.append((len(plan) - 1, e["what"]))
    with _LOCK:
        d = _load()
        by = {x["id"]: x for x in d["lessons"]}
        done_ids = set(e["id"] for e in E)
        for v in verdicts:
            try:
                e = E[int(v.get("e"))]
            except Exception:
                continue
            hid = str(v.get("h") or "")
            ev = {"t": e["t"], "v": v["v"], "src": e["src"], "who": e["who"], "note": _clean(v.get("why"), 120), "exp": e["what"][:160]}
            if hid in by:
                x = by[hid]
                x["ev"] = (x["ev"] + [ev])[-40:]
                old = x["status"]
                x["status"] = _status(x)
                if old != x["status"]:
                    _log("STATUS %s %s -> %s: %s" % (hid, old, x["status"], x["text"]))
                    _count(d, "lesson_%s" % x["status"])
            elif _DIR == HERE and hid.startswith("b"):
                try:
                    import kino_beliefs as KBs
                    KBs.evidence(hid, v["v"] == "for", e["src"], _clean(v.get("why"), 120))
                except Exception:
                    pass
            _count(d, "evidence_%s_%s" % (e["src"], v["v"]))
        made, qby = {}, {x["id"]: x for x in d["questions"]}
        for k, (e, to) in enumerate(plan):
            tq = made.get(to) if isinstance(to, int) else qby.get(to)
            if tq is not None:
                tq["ev"] = (tq["ev"] + [e["what"][:200]])[-8:]
                tq["fp"] = hashlib.sha256("|".join(tq["ev"]).encode()).hexdigest()[:12]
                _log("JOINED %s (from %s): %s" % (tq["id"], e["kind"], e["what"][:160]))
                continue
            q = {"id": "q%d" % (int(d.get("n") or 0) + 1), "q": "Why did this happen, and what am I missing? %s" % e["what"][:240],
                 "from": e["kind"], "src": e["src"], "t": time.time(), "status": "open", "ev": [e["what"][:200]], "fp": "", "studied_fp": None}
            d["n"] = int(d.get("n") or 0) + 1
            q["fp"] = hashlib.sha256("|".join(q["ev"]).encode()).hexdigest()[:12]
            d["questions"] = [x for x in d["questions"] if x.get("status") == "open"][-30:] + [x for x in d["questions"] if x.get("status") != "open"][-30:] + [q]
            made[k] = q
            _count(d, "question_from_experience")
            _log("QUESTION %s (from %s): %s" % (q["id"], e["kind"], e["what"][:160]))
        # experiences close to an open question are new evidence for it: its fingerprint changes, it may be studied again
        oq = [q for q in d["questions"] if q.get("status") == "open"]
        for e in E:
            if oq and e not in newq:
                sims = _close(e["what"], [q["q"] for q in oq]) or []
                for s, q in zip(sims, oq):
                    if s >= SIM:
                        q["ev"] = (q["ev"] + [e["what"][:200]])[-8:]
                        q["fp"] = hashlib.sha256("|".join(q["ev"]).encode()).hexdigest()[:12]
        d["inbox"] = [x for x in d["inbox"] if x["id"] not in done_ids]
        _count(d, "observed", len(E))
        _save(d)
    _log("OBSERVED %d experiences, %d pairs checked, %d evidence, %d misfits (%d new questions)" % (len(E), len(pairs), len(verdicts), len(newq), sum(1 for p in plan if p[1] is None)))
    return len(E)


def ask_question(q, about="ideas", src="interest"):
    """a question of his own (his interests, his meditation, a doubt) joins the questions he will think through"""
    q = _clean(q, 260)
    if len(q) < 12 or not _safe(q):
        return None
    with _LOCK:
        d = _load()
        oq = [x for x in d["questions"] if x.get("status") == "open"]
        sims = _close(q, [x["q"] for x in oq]) if oq else []
        if sims and max(sims) >= 0.85:
            return None
        d["n"] = int(d.get("n") or 0) + 1
        x = {"id": "q%d" % d["n"], "q": q, "from": src, "about": about, "src": src, "t": time.time(), "status": "open", "ev": [],
             "fp": "fresh", "studied_fp": None}
        d["questions"] = (d["questions"] + [x])[-60:]
        _count(d, "question_from_" + src)
        _save(d)
    return x["id"]


def _interests():
    """his own preoccupations (kino_preocc: the world, ideas, people, himself - not only users and work) become questions
    he thinks through; trading ones are left to his trading lab"""
    if _DIR != HERE:                                    # a sandbox thinks only about what it was given
        return 0
    try:
        P = json.load(io.open(os.path.join(HERE, "kino_preocc.json"), encoding="utf-8"))
    except Exception:
        return 0
    d = _load()
    seen = set(d.get("seen_interests") or [])
    n = 0
    for x in P.get("items") or []:
        h = hashlib.sha256(str(x.get("text") or "").encode()).hexdigest()[:12]
        if h in seen or x.get("about") == "trading" or not x.get("text"):
            continue
        seen.add(h)
        if ask_question(x["text"], x.get("about") or "ideas", "interest"):
            n += 1
    with _LOCK:
        d = _load()
        d["seen_interests"] = sorted(seen)[-200:]
        _save(d)
    return n


def study(W, log=None):
    """one question thought through: learned + imagined + self-questioning -> a provisional lesson with its test"""
    d = _load()
    Q = [q for q in d["questions"] if q.get("status") == "open" and q.get("fp") != q.get("studied_fp")]
    if not Q:
        return None
    q = sorted(Q, key=lambda x: (x.get("src") != "lived", float(x.get("t") or 0)))[0]   # lived first, then the oldest
    H = _held()
    sims = _close(q["q"], [h["text"] for h in H]) if H else []
    rel = [h for s, h in sorted(zip(sims or [], H), key=lambda t: -t[0])[:5] if s >= 0.45]
    msg = "THE QUESTION: %s\nWHERE IT CAME FROM: %s\nEVIDENCE YOU HAVE:\n%s\nWHAT YOU HOLD THAT IS RELATED:\n%s\n\nJSON only." % (
        q["q"], q.get("from"), "\n".join("- (lived) " + e for e in q.get("ev") or []) or "(none yet - a question of your own)",
        "\n".join("- [%s] %s" % (h["kind"], h["text"]) for h in rel) or "(nothing yet)")
    j = W.ask_json(STUDY_SYSTEM, msg, models=("sonnet", "haiku"), timeout=120, log=log or LOG, warm=False)
    if not isinstance(j, dict):
        return None
    with _LOCK:
        d = _load()
        for x in d["questions"]:
            if x["id"] == q["id"]:
                x["studied_fp"] = x.get("fp")
                x["t_studied"] = time.time()
                x["notes"] = {k: _clean(j.get(k), 400) for k in ("learned", "imagined", "why_believe", "overlooking", "would_change",
                                                                 "experiment")}
                if isinstance(j.get("explanations"), list):      # 12-08 genius: competing explanations kept with the question
                    x["notes"]["explanations"] = [_clean(e, 200) for e in j["explanations"][:3]]
        d["t_study"] = time.time()
        _count(d, "studied")
        _save(d)
    look = _clean(j.get("lookup"), 160)
    if look:
        try:                                            # a fact he needs: his own research desk looks it up (kino_preocc)
            __import__("kino_preocc").add_question(look, "To think through: " + q["q"][:200], "ideas")
        except Exception:
            pass
    ls = _clean(j.get("lesson"))
    out = None
    if ls and _safe(ls):
        ev = [{"v": "for", "src": "imagined", "who": "", "note": "my thought experiment"}]
        if _clean(j.get("learned")):
            ev.append({"v": "for", "src": "learned", "who": "", "note": "what I know from outside (not checked against a source)"})
        out = _add_lesson(ls, j.get("about"), "lived" if q.get("src") == "lived" else "learned", "studied " + q["id"], ev, {
            "why_believe": _clean(j.get("why_believe"), 300), "would_change": _clean(j.get("would_change"), 300),
            "confirm_if": _clean(j.get("confirm_if"), 200), "refute_if": _clean(j.get("refute_if"), 200), "q": q["id"]})
        if out and q.get("ev"):                         # the experience that raised it is lived evidence for it - once
            with _LOCK:
                d = _load()
                for x in d["lessons"]:
                    if x["id"] == out["id"]:
                        x["ev"].append({"t": time.time(), "v": "for", "src": "lived", "who": "q:" + q["id"], "note": "the case that raised the question"})
                        x["status"] = _status(x)
                _save(d)
    _log("STUDIED %s -> %s | overlooking: %s" % (q["id"], ls or "(no general lesson - a real result)", _clean(j.get("overlooking"), 160)))
    return out or {"studied": q["id"], "lesson": ""}


def revise(W, log=None):
    """a doubted lesson is rewritten to fit all the evidence, or retired - with its history"""
    d = _load()
    X = [x for x in d["lessons"] if x.get("status") == "doubted" and time.time() - float((x.get("rev") or [{}])[-1].get("t") or 0) > 86400]
    if not X:
        return None
    x = X[0]
    msg = "THE LESSON: %s\n\nCASES FOR IT:\n%s\n\nCASES AGAINST IT:\n%s\n\nJSON only." % (
        x["text"], "\n".join("- (%s) %s %s" % (e["src"], e.get("note", ""), e.get("exp", "")) for e in x["ev"] if e["v"] == "for") or "(none)",
        "\n".join("- (%s) %s %s" % (e["src"], e.get("note", ""), e.get("exp", "")) for e in x["ev"] if e["v"] == "against"))
    j = W.ask_json(REVISE_SYSTEM, msg, models=("sonnet", "haiku"), timeout=90, log=log or LOG, warm=False)
    if not isinstance(j, dict):
        return None
    with _LOCK:
        d = _load()
        for y in d["lessons"]:
            if y["id"] != x["id"]:
                continue
            new = _clean(j.get("lesson"))
            y["rev"].append({"t": time.time(), "from": y["text"], "why": _clean(j.get("why"), 200), "action": j.get("action")})
            if j.get("action") == "rewrite" and new and _safe(new):
                y["text"] = new
                y["ev"] = [e for e in y["ev"] if e["v"] == "against"]          # the cases against are what the new line answers;
                for e in y["ev"]:                                               # they now bear it out
                    e["v"], e["note"] = "for", "the case that changed it: " + e.get("note", "")
                y["status"] = _status(y)
                _count(d, "revised")
            else:
                y["status"] = "retired"
                _count(d, "retired")
        _save(d)
    _log("REVISED %s (%s): %s -> %s | %s" % (x["id"], j.get("action"), x["text"], j.get("lesson"), j.get("why")))
    return j


def cycle(W, log=None, now=None):
    """a quiet moment: observe what came in, revise what reality doubted, study one question if new evidence allows"""
    now = now or time.time()
    with _LOCK:
        d = _load()
        if now - float(d.get("t_cycle") or 0) < CYCLE_GAP_S:
            return None
        d["t_cycle"] = now
        _save(d)
    out = {"observed": 0, "revised": None, "studied": None}
    try:
        _interests()
        out["observed"] = observe(W, log)
        out["tied"] = tie(W, log)
        out["revised"] = revise(W, log)
        if now - float(_load().get("t_study") or 0) >= STUDY_GAP_S:
            out["studied"] = study(W, log)
    except Exception as e:
        _log("cycle error %r" % e)
    return out


# ------------------------------------------------------------------ 3 judgement: what he brings to a talk
BAR = 0.60                       # how close (by meaning) a talk must be to a moment a lesson is tied to. Measured 2026-12-08 on
                                 # his real lessons: kept as one sentence, EVERY lesson sat at 0.45-0.53 from anything - a joke
                                 # about cats brought 9 of 10 of them, a death brought "answer direct questions plainly". A
                                 # sentence has no moment in it; a person is reminded by a moment (kino_university.tie: 15-16 of
                                 # 16 back, 0-1 wrong, against 10 of 16 and 4 of 8).
CUES_SYSTEM = """Below is a lesson someone drew from experience, and the kind of moment it is for. A lesson comes back to a person
when a NEW moment reminds them of one where it mattered. Write %d such moments: the short message a person would actually send
(1-2 lines, their own words, no explanation) at a moment where this lesson is exactly what is needed. Each from a different
life and field (home, family, school, health, trades, shops, money, friendship, work), in different languages (English,
French, Spanish, Portuguese at least). All people are invented. The person does not know the lesson and never states it.
Answer ONE JSON object: {"moments": ["...", "..."]}"""


def tie(W, log=None, batch=3, n=6):
    """a lesson gets the moments it is for (one economical call, once in its life) -> how many lessons were tied now"""
    todo = [x for x in _load()["lessons"] if x.get("status") != "retired" and not x.get("cues")][:batch]
    done = 0
    for x in todo:
        j = W.ask_json(CUES_SYSTEM % n, "THE LESSON: %s\nTHE KIND OF MOMENT: %s\nJSON only." % (x["text"], x.get("about") or ""),
                       models=("haiku", "sonnet"), timeout=60, log=log or LOG, warm=False)
        M = [" ".join(str(t).split())[:300] for t in ((j or {}).get("moments") or []) if str(t).strip()][:n] if isinstance(j, dict) else []
        if not M:
            break                                        # no room or no answer now: the next quiet moment
        with _LOCK:
            d = _load()
            for y in d["lessons"]:
                if y.get("id") == x.get("id"):
                    y["cues"] = M
            _save(d)
        try:
            import kino_recall as KR
            KR.embed(M, timeout=120)
        except Exception:
            pass
        done += 1
    return done


def _near(talk_text, L, wait_s=1.5):
    """-> [(lesson, closeness)] for the lessons this talk calls back: a lesson tied to moments comes back when the talk is
    close to one of them (BAR); one not tied yet, as before (its sentence, 0.42) until its moments are written"""
    import kino_recall as KR
    T, own = [], []
    for i, x in enumerate(L):
        for t in [x["text"], x.get("about") or x["text"]] + [str(c) for c in x.get("cues") or []]:
            T.append(t)
            own.append(i)
    sc = KR.scores(str(talk_text)[-1500:], T, wait_s=wait_s)
    if not sc:
        return []
    best = {}
    for k, v in sc.items():
        best[own[k]] = max(best.get(own[k], 0.0), v)
    return sorted(((L[i], v) for i, v in best.items() if v >= (BAR if L[i].get("cues") else 0.42)), key=lambda t: -t[1])


WORD = {"fr": {"lived": "vécu", "learned": "appris, pas encore vécu", "imagined": "imaginé seulement", "simulated": "appris en exercice simulé, pas vécu avec de vraies personnes",
               "validated": "vérifié dans plusieurs vrais cas", "provisional": "encore à l'essai", "doubted": "mis en doute par des faits"},
        "en": {"lived": "lived", "learned": "learned, not lived yet", "imagined": "imagined only", "simulated": "learned in simulated practice, not lived with real people",
               "validated": "borne out in several real cases", "provisional": "still on trial", "doubted": "doubted by real cases"}}


def block(talk_text, lang="fr", limit=3):
    """the lessons that bear on this talk (by meaning), each with its source and how far it was tested - '' when none fit"""
    try:
        L = [x for x in _load()["lessons"] if x.get("status") != "retired"]
    except Exception:
        return ""
    if not L or not str(talk_text or "").strip():
        return ""
    try:                                                # a reply waits: only the talk is embedded now (primed when their message
        best = [x for x, _ in _near(talk_text, L)][:limit]   # came); what is not known yet is learned in the background
    except Exception:
        best = []
    if not best:
        return ""
    w = WORD["en" if lang == "en" else "fr"]
    items = " | ".join("%s (%s ; %s%s)" % (x["text"], w.get(x["src"], x["src"]), w.get(x["status"], x["status"]),
                                          (" ; revised" if lang == "en" else " ; revue") if x.get("rev") else "") for x in best)
    if lang == "en":
        return ("What you have understood yourself (in brackets: where it comes from and how far it has been tested - a lesson "
                "on trial or doubted is a thought, not a fact; you use it with judgement, and you can be wrong): " + items)
    return ("Ce que tu as compris toi-même (entre parenthèses : d'où ça vient et jusqu'où c'est vérifié - une leçon à l'essai "
            "ou mise en doute est une idée, pas un fait ; tu t'en sers avec jugement, et tu peux te tromper) : " + items)


def stats(days=30):
    d = _load()
    tot = {}
    for day, D in d["days"].items():
        if day >= time.strftime("%Y-%m-%d", time.gmtime(time.time() - days * 86400)):
            for k, v in D.items():
                tot[k] = tot.get(k, 0) + v
    L = d["lessons"]
    return {"lessons": {s: sum(1 for x in L if x.get("status") == s) for s in ("validated", "provisional", "doubted", "retired")},
            "by_source": {s: sum(1 for x in L if x.get("src") == s and x.get("status") != "retired") for s in SOURCES},
            "questions_open": sum(1 for q in d["questions"] if q.get("status") == "open"), "inbox": len(d["inbox"]),
            "last_%dd" % days: tot}


if __name__ == "__main__":
    # self-tests that need no model: certainty from evidence only, repetition adds nothing, imagined adds nothing
    x = {"ev": []}
    assert certainty(x) == 0.5
    x["ev"] = [{"t": 1, "v": "for", "src": "imagined", "who": ""}] * 5
    assert certainty(x) == 0.5, "imagined never makes him surer"
    x["ev"] = [{"t": 1, "v": "for", "src": "lived", "who": "p1"}] * 6
    c1 = certainty(x)
    assert c1 < 0.65, "the same person the same day counts once (%s)" % c1
    x["ev"] = [{"t": 1 + k * 86400, "v": "for", "src": "lived", "who": "p%d" % k} for k in range(3)]
    c3 = certainty(x)
    assert c3 > c1
    x["ev"].append({"t": 9 * 86400, "v": "against", "src": "lived", "who": "p9"})
    assert certainty(x) < c3
    assert _status({"ev": [{"t": 1, "v": "for", "src": "learned", "who": ""}] * 4}) == "provisional", "learned alone never validates"
    assert _status({"ev": [{"t": 1, "v": "for", "src": "lived", "who": "a"}, {"t": 99999, "v": "for", "src": "lived", "who": "b"}]}) == "validated"
    assert _status({"ev": [{"t": 1, "v": "for", "src": "lived", "who": "a"}, {"t": 2, "v": "against", "src": "lived", "who": "b"}]}) == "doubted"
    assert not _safe("lose 3 times", set()) and not _safe("Marc always does that", {"Marc"}) and _safe("people want short answers", set())
    # 2026-12-08: a lesson comes back through the moments it is tied to (no model, no real store)
    import tempfile as _tf, kino_recall as _KR
    STORE = os.path.join(_tf.mkdtemp(prefix="wis_"), "w.json")
    _d = _blank()
    _d["lessons"] = [{"id": "w1", "text": "plain lesson one", "about": "a", "status": "validated", "src": "lived", "ev": []},
                     {"id": "w2", "text": "plain lesson two", "about": "b", "status": "validated", "src": "lived", "ev": [], "cues": ["old moment"]}]
    _save(_d)

    class _W:
        n = 0

        def ask_json(self, sy, us, **k):
            _W.n += 1
            return {"moments": ["the seller wants my answer tonight", "le vendeur veut ma réponse ce soir"]}
    _keep = (_KR.scores, _KR.embed)
    _KR.embed = lambda T, timeout=0: None
    try:
        assert tie(_W(), batch=5) == 1 and _W.n == 1 and _load()["lessons"][0]["cues"][0].startswith("the seller"), "tied once, only the untied"
        assert tie(_W(), batch=5) == 0 and _W.n == 1, "a lesson is not tied twice"
        _L = _load()["lessons"]
        _KR.scores = lambda q, T, wait_s=0: {i: 0.5 for i in range(len(T))}
        assert _near("a joke about cats", _L) == [], "a tied lesson does not come back for a talk that is only vaguely near"
        _KR.scores = lambda q, T, wait_s=0: {i: (0.7 if T[i].startswith("the seller") else 0.3) for i in range(len(T))}
        assert [x["id"] for x, _ in _near("the agent wants me to sign today", _L)] == ["w1"], "it comes back through its moment"
        _L[1].pop("cues")
        _KR.scores = lambda q, T, wait_s=0: {i: 0.5 for i in range(len(T))}
        assert [x["id"] for x, _ in _near("anything", _L)] == ["w2"], "a lesson not tied yet comes back as before"
    finally:
        _KR.scores, _KR.embed = _keep
    print("kino_wisdom self-tests OK")
