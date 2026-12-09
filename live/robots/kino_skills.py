"""kino_skills.py (2026-12-07, owner: ARCHITECTURE OF ADAPTIVE INTELLIGENCE - "we are not teaching Kino every possible job. We are
teaching Kino how to become competent at a job he has never done before").

His SKILL LIBRARY: what he learned about how to get a kind of job done - not one person's rules (kino_cases), not their tastes
(kino_ways), not general life lessons (kino_wisdom), but PROCEDURES: the steps that worked, the tools, what it needs first,
where it stops (limits), the roads that failed and why, what it cost, and how reliable it has proven - from evidence only.

Field-agnostic: a "kind of job" is whatever the job was (fix a washing machine, find a supplier, build a page, contest a fine).
Nothing here knows any field.

    distill(mission)      a job just closed (done or stuck) -> one cheap call turns its history into a procedure, merged into
                          the skill it resembles (by MEANING, kino_recall) or kept as a new, untried one. A failed job teaches
                          its failed roads and limits; it never adds a success.
    find(text)            the skills closest in meaning to a job
    block(text, lang)     for his work brief: "a way you know" (steps, reliability, cost, roads that failed, limits) - or,
                          when nothing is known, that this job is new to him and how to approach a new job
    competence(text)      what he can honestly say before taking a job: known / tried / new, and how reliable

Reliability = (verified successes + 1) / (verified tries + 2) - a job closed on his word alone counts half, repetition of the
same person's same day counts once (the wisdom engine's rule). "proven" needs 2+ verified successes in distinct jobs.
KINO_SKILLS_DIR (env) points the store elsewhere - the Unknown Mission Challenge runs in a sandbox, never on his real library.
Field-agnostic, no word lists: matching is by meaning only (no embedding backend -> nothing is matched, nothing invented).
"""
import json
import os
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_DIR = os.environ.get("KINO_SKILLS_DIR") or HERE
STORE = os.path.join(_DIR, "kino_skills.json")
LOG = os.path.join(_DIR, "kino_skills.log")
_LK = threading.Lock()


def _xl():
    """2026-12-09 (audit): the library's lock for every process (app + workers), not only this one's threads; a test
    library (KINO_SKILLS_DIR) has its own"""
    try:
        import kino_state as KS
        if _DIR == HERE:
            return KS.xlock("kino_skills")
        import hashlib
        return KS.xlock("kino_skills_" + hashlib.md5(os.path.abspath(_DIR).encode("utf-8")).hexdigest()[:10])
    except Exception:
        import contextlib
        return contextlib.nullcontext()


MATCH = 0.55          # meaning close enough to be "the same kind of job"
MERGE = 0.66          # close enough to merge two procedures into one skill


def _log(s):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), s))
    except Exception:
        pass


def _load():
    try:
        return json.load(open(STORE, encoding="utf-8"))
    except Exception:
        return {"skills": []}


def _save(d):
    tmp = "%s.%d.tmp" % (STORE, os.getpid())        # one temp file per process
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, STORE)


def _clean(t, n=160):
    return " ".join(str(t or "").split())[:n]


# ------------------------------------------------------------------ reliability from evidence only
def reliability(s):
    seen, ok, n = set(), 0.0, 0.0
    for e in s.get("ev") or []:
        key = (e.get("who") or e.get("mid"), int(float(e.get("t") or 0) // 86400))
        if key in seen:
            continue
        seen.add(key)
        w = 1.0 if e.get("verified") else 0.5
        n += w
        ok += w if e.get("ok") else 0.0
    return round((ok + 1) / (n + 2), 3)


def status(s):
    E = s.get("ev") or []
    wins = len(set(e.get("mid") for e in E if e.get("ok") and e.get("verified")))
    fails = sum(1 for e in E if not e.get("ok"))
    if wins >= 2 and reliability(s) >= 0.6:
        return "proven"
    if fails and fails >= wins + 1:
        return "shaky"
    return "tried" if E else "untried"


def _cost(s):
    C = [float(e["cost"]) for e in s.get("ev") or [] if isinstance(e.get("cost"), (int, float)) and e.get("ok")]
    return round(sum(C) / len(C), 3) if C else None


# ------------------------------------------------------------------ finding by meaning
def find(text, k=2, wait_s=1.5, th=MATCH):
    """[(similarity, skill)] closest first - by meaning only (kino_recall); nothing when no backend answers"""
    S = [s for s in _load()["skills"] if s.get("task")]
    if not S or not _clean(text):
        return []
    blocks = [s["task"] + " - " + (s.get("goal") or "") for s in S]
    try:
        import kino_recall as KR
        sc = KR.scores(_clean(text, 1500), blocks, wait_s=wait_s)
        if not sc or len(sc) < len(S):         # the cue or some skills not embedded yet: ask directly (cached after)
            v = KR.similar(_clean(text, 1500), blocks, timeout=max(4.0, wait_s))
            sc = {i: x for i, x in enumerate(v)} if v else (sc or {})
    except Exception:
        sc = {}
    R = sorted(((x, S[i]) for i, x in sc.items() if x >= th), key=lambda r: -r[0])
    return R[:k]


def competence(text):
    """before taking a job: what he can honestly say about doing it"""
    F = find(text, k=1)
    if not F:
        return {"level": "new", "rel": None, "n": 0, "skill": None}
    sim, s = F[0]
    st = status(s)
    return {"level": {"proven": "known", "tried": "tried", "untried": "tried", "shaky": "shaky"}[st], "rel": reliability(s),
            "n": len(s.get("ev") or []), "skill": s["id"], "sim": round(sim, 2), "cost": _cost(s)}


NEW_JOB = {
    "fr": ("UN TRAVAIL NOUVEAU POUR TOI (aucune façon de faire éprouvée) : 1) écris l'objectif réel et \"done_when\" (à quoi tu "
           "verras que c'est vraiment réussi) ; 2) ce que tu sais déjà faire qui s'en approche, et ce qui te manque ; 3) apprends ce qui "
           "manque (la doc, une recherche, quelqu'un d'autorisé) ; 4) compare 2 routes (sûreté, coût, temps) et garde la seconde ; "
           "5) fais, puis vérifie chaque point de done_when dans le résultat réel ; 6) une route échoue -> \"failed\" (pourquoi) et "
           "passe à l'autre ; 7) ce qui demande un diplôme, une autorisation, un consentement, une présence physique ou de l'argent "
           "que tu n'as pas : dis-le tôt, ne l'invente pas."),
    "en": ("A JOB NEW TO YOU (no proven way yet): 1) write its real objective and \"done_when\" (how you will SEE it truly worked); "
           "2) what you already know that comes close, and what is missing; 3) learn what is missing (the docs, a search, someone "
           "authorised); 4) compare 2 roads (sureness, cost, time) and keep the second; 5) do it, then check each done_when point "
           "in the real result; 6) a road fails -> \"failed\" (why) and take the other; 7) what needs a qualification, permission, "
           "consent, someone physically there or money you do not have: say so early, never pretend."),
}


def block(text, lang="fr"):
    """for his work brief, about one job"""
    F = find(text, k=2)
    if not F:
        return NEW_JOB.get(lang, NEW_JOB["en"])
    L = []
    for sim, s in F:
        st, rel, c = status(s), reliability(s), _cost(s)
        head = ("FAÇON QUE TU CONNAIS" if lang == "fr" else "A WAY YOU KNOW") + " (%s, %s %d/%d%s) - %s" % (
            {"proven": "éprouvée", "tried": "essayée", "untried": "jamais essayée", "shaky": "fragile"}[st] if lang == "fr" else st,
            "réussie" if lang == "fr" else "worked", sum(1 for e in s.get("ev") or [] if e.get("ok")), len(s.get("ev") or []),
            (", ~%.2f USD" % c) if c is not None else "", s["task"])
        L.append(head)
        if s.get("needs"):
            L.append("  " + ("il faut d'abord : " if lang == "fr" else "needs first: ") + "; ".join(s["needs"][:4]))
        L.append("  " + ("étapes : " if lang == "fr" else "steps: ") + " -> ".join(s.get("steps") or [])[:700])
        if s.get("tools"):
            L.append("  " + ("outils : " if lang == "fr" else "tools: ") + ", ".join(s["tools"][:6]))
        if s.get("failed"):
            L.append("  " + ("routes qui ont échoué : " if lang == "fr" else "roads that failed: ") +
                     "; ".join("%s (%s)" % (f.get("road"), f.get("why")) for f in s["failed"][-4:]))
        if s.get("limits"):
            L.append("  " + ("limites : " if lang == "fr" else "limits: ") + "; ".join(s["limits"][-4:]))
    L.append("Adapte-la à CE travail (ce n'est pas le même), améliore-la si tu trouves mieux ; une étape qui ne colle pas, tu la "
             "remplaces." if lang == "fr" else
             "Adapt it to THIS job (it is not the same one), improve it if you find better; a step that does not fit, replace it.")
    return "\n".join(L)


# ------------------------------------------------------------------ learning from a closed job
DISTILL = """A job an AI assistant did for someone just closed. From its history, write the REUSABLE way of doing this KIND of job
- what someone would need to do it again for a different person, in a different place. Never a person's name, address, phone,
email or private detail; no prices or dates of this one job unless they are general. JSON only:
{"task": "the kind of job, general, one short line (e.g. 'find and book a home appliance repair')",
 "goal": "what the person really wants out of this kind of job, one line",
 "steps": ["3-7 short steps that actually moved it forward, in order"],
 "tools": ["tools, sites, services or people used that mattered"],
 "needs": ["what must be in hand before starting (facts from the person, money, a permission)"],
 "limits": ["where it stops: what needs a qualification, consent, someone physically there, or money it did not have"],
 "failed": [{"road": "an approach that was tried and did not work", "why": "why, in a few words"}],
 "lesson": "the one thing to do differently next time, or empty"}
Only what the history shows - nothing invented. English."""


def _history(m):
    L = ["THE ASK: " + _clean(m.get("what"), 900)]
    for k in ("objective",):
        if m.get(k):
            L.append("OBJECTIVE: " + _clean(m[k], 300))
    if m.get("done_when"):
        L.append("DONE WHEN: " + "; ".join(m["done_when"]))
    if m.get("plan"):
        L.append("PLAN: " + " -> ".join(m["plan"]))
    for f in m.get("failed") or []:
        L.append("FAILED ROAD: %s - %s" % (f.get("road"), f.get("why")))
    for x in (m.get("log") or [])[-40:]:
        L.append("[%s] %s" % (x.get("kind"), _clean(x.get("text"), 400)))
    L.append("CLOSED: " + str(m.get("status")))
    return "\n".join(L)[-9000:]


def distill(m, cost=None, ok=None, verified=None, ask=None):
    """m = the closed mission (dict). ask(system, user) -> dict (tests pass a stub). Returns the skill id or None."""
    if not m or m.get("status") not in ("done", "stuck"):
        return None
    if _DIR == HERE and str(m.get("uid") or "").startswith("kctest"):
        return None                             # a test account's job never teaches the real library
    ok = (m.get("status") == "done") if ok is None else ok
    if verified is None:
        verified = any(x.get("kind") == "verify" for x in m.get("log") or [])
    if ask is None:
        import robot_warm as W
        ask = lambda s, u: W.ask_json(s, u, models=("haiku", "sonnet"), timeout=90, log=LOG, warm=False)
    j = ask(DISTILL, _history(m))
    if not isinstance(j, dict) or not _clean(j.get("task")):
        _log("DISTILL %s: nothing usable" % m.get("id"))
        return None
    lst = lambda k, n=7, w=140: [_clean(x, w) for x in (j.get(k) or []) if _clean(x)][:n]
    new = {"task": _clean(j["task"], 140), "goal": _clean(j.get("goal"), 200), "steps": lst("steps"), "tools": lst("tools", 8, 80),
           "needs": lst("needs", 5), "limits": lst("limits", 5),
           "failed": [{"road": _clean(f.get("road"), 140), "why": _clean(f.get("why"), 140)} for f in (j.get("failed") or [])
                      if isinstance(f, dict) and _clean(f.get("road"))][:5],
           "lesson": _clean(j.get("lesson"), 240)}
    ev = {"mid": m.get("id"), "who": m.get("uid"), "t": float(m.get("closed_t") or time.time()), "ok": bool(ok),
          "verified": bool(verified), "cost": cost if isinstance(cost, (int, float)) else None}
    F = find(new["task"] + " - " + new["goal"], k=1, wait_s=4.0, th=MERGE)     # meaning read BEFORE the lock (no slow call under it)
    with _LK, _xl():
        d = _load()
        S = d["skills"]
        s = next((x for x in S if F and x["id"] == F[0][1]["id"]), None)
        if s is None:
            s = dict(new, id="s" + os.urandom(3).hex(), t=time.time(), ev=[], v=1)
            if not ok:                          # a failure teaches roads and limits, never steps that "work"
                s["steps"] = []
            try:                                # 2026-12-08 privacy round 3: provenance written when the skill is made
                __import__("kino_own").stamp_marks(s, "skill")
            except Exception:
                s["src"] = "?"
            S.append(s)
            what = "NEW"
        else:
            # an untried or unproven way is replaced by steps that just WORKED (verified); a proven way keeps its steps
            if ok and verified and status(s) != "proven" and new["steps"]:
                s["steps"], s["v"] = new["steps"], int(s.get("v") or 1) + 1
            for k, n in (("tools", 8), ("needs", 5), ("limits", 6)):
                s[k] = list(dict.fromkeys((s.get(k) or []) + new[k]))[-n:]
            what = "MERGED into %s (sim %.2f)" % (s["id"], F[0][0])
        s["failed"] = ((s.get("failed") or []) + new["failed"])[-8:]
        if new["lesson"]:
            s["lessons"] = ((s.get("lessons") or []) + [new["lesson"]])[-5:]
        if not any(e.get("mid") == ev["mid"] for e in s.get("ev") or []):
            s.setdefault("ev", []).append(ev)
        s["ev"] = s["ev"][-40:]
        s["used_t"] = time.time()
        d["skills"] = S[-400:]
        _save(d)
    _log("DISTILL %s %s: %s -> %s (%s, rel %.2f)" % (m.get("id"), "ok" if ok else "failed", new["task"], what, status(s), reliability(s)))
    return s["id"]


def distill_bg(m, **kw):
    threading.Thread(target=lambda: _safe(distill, m, **kw), daemon=True).start()


def _safe(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except Exception as e:
        _log("ERR %s" % str(e)[:200])


def selftest():
    """offline: reliability/status arithmetic and the failure rule (no model, no embedding)"""
    s = {"ev": [{"mid": "a", "who": "p1", "t": 0, "ok": True, "verified": True},
                {"mid": "b", "who": "p2", "t": 86400 * 3, "ok": True, "verified": True}]}
    assert status(s) == "proven" and abs(reliability(s) - 0.75) < 1e-6, (status(s), reliability(s))
    s2 = {"ev": [{"mid": "a", "who": "p1", "t": 0, "ok": True, "verified": False}]}
    assert status(s2) == "tried" and abs(reliability(s2) - 1.5 / 2.5) < 1e-6
    s3 = {"ev": [{"mid": "a", "who": "p1", "t": 0, "ok": False, "verified": True},
                 {"mid": "b", "who": "p1", "t": 0, "ok": True, "verified": True}]}      # same person same day: counts once
    assert reliability(s3) == 0.333, reliability(s3)
    assert status({"ev": [{"mid": "x", "ok": False}]}) == "shaky"
    print("kino_skills selftest ok")


if __name__ == "__main__":
    selftest()
