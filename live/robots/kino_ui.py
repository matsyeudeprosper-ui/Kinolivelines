# -*- coding: utf-8 -*-
"""kino_ui.py (2026-12-08, owner: the approved interface - sliding panels beside the conversation).

What the panels show comes from what really happened, never from a wish to look alive:
  now     - is he at work on THIS person's job (the live line the desk writes), at work on some job (no detail: another
            person's matter is never named), or in a sitting of his school (the school's own lock, still fresh)
  learn   - the school's ledger as it is: lived, proposed, checked by an independent eye, kept, applied, confirmed
  jobs    - this person's own jobs, every chat of theirs, with the steps really done
Nothing here writes. Nothing here calls a model. One person's read never contains another person's record:
jobs are taken by uid from the job book; the ledger and the "at work" fact carry no person at all.
"""
import json, os, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
_LK = threading.Lock()
_CACHE = {"t": 0.0, "learn": None}
LIVE_S = 240            # the desk's live line is fresh for this long (same bar as the job card in the chat)
STUDY_S = 240           # a sitting touches its lock while it runs


def _doing(path=None):
    try:
        with open(path or os.path.join(HERE, "kino_doing.json"), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def now(cid, doing=None, study_lock=None, t=None):
    """-> {"act": "work_you" | "work" | "study" | None, ...}. None = nothing of these is happening: the page then shows
    what the conversation itself says (writing, listening, his mood) and never a made-up activity."""
    t = t or time.time()
    D = _doing() if doing is None else doing
    mine, other = None, False
    for k, v in D.items():
        try:
            fresh = isinstance(v, dict) and v.get("text") and t - float(v.get("t") or 0) < LIVE_S
        except Exception:
            fresh = False
        if not fresh:
            continue
        if str(k) == str(cid):
            mine = v
        else:
            other = True
    if mine:
        return {"act": "work_you", "text": str(mine.get("text") or "")[:160], "mid": mine.get("mid") or "",
                "since": int(float(mine.get("since") or mine.get("t") or t))}
    if other:
        return {"act": "work"}
    try:
        lk = study_lock or os.path.join(HERE, "university", "study.lock")
        if t - os.path.getmtime(lk) < STUDY_S:
            return {"act": "study"}
    except Exception:
        pass
    return {"act": None}


def learn(status=None):
    """the school's ledger, as counted there. Proposed and validated stay two numbers."""
    try:
        if status is None:
            with _LK:
                if _CACHE["learn"] is not None and time.time() - _CACHE["t"] < 120:
                    return _CACHE["learn"]
            import kino_university as U
            status = U.status()
        g = status.get("ledger") or {}
        ap = g.get("applied") or {}
        out = {"ok": True, "lived": int(g.get("lived") or 0), "goal": 100, "proposed": int(g.get("proposed") or 0),
               "validated": int(g.get("validated") or 0), "integrated": int(g.get("integrated") or 0),
               "applied": int(ap.get("lessons_that_came_back_in_work") or 0), "confirmed": int(g.get("confirmed") or 0),
               "areas": {str(k): int(v) for k, v in (g.get("areas_lived") or {}).items()},
               "thin": str(g.get("thinnest_area") or ""), "sittings": int(status.get("sittings") or 0)}
        with _LK:
            _CACHE.update(t=time.time(), learn=out)
        return out
    except Exception:
        return {"ok": False}


def jobs(uid, rows=None):
    """this person's jobs only (the job book is asked by uid). The steps are the plan he wrote and the step he reached."""
    rows_given = rows is not None              # (tests pass their own rows: no live store read)
    try:
        if rows is None:
            import kino_missions as M
            rows = M.for_uid(uid)
        out = []
        for m in rows:
            if str(m.get("uid")) != str(uid):
                continue
            plan = [str(p)[:140] for p in (m.get("plan") or []) if isinstance(p, str)][:12]
            st = str(m.get("status") or "")
            out.append({"id": m.get("id"), "cid": m.get("cid") or "", "title": str(m.get("title") or m.get("what") or "")[:120],
                        "stage": str(m.get("stage") or "")[:200], "status": st, "plan": plan,
                        "step": min(int(m.get("step") or 0), len(plan)) if plan else 0,
                        "started": bool(m.get("log")), "eta": int(float(m.get("next_t") or 0)),
                        "end": int(float(m.get("closed_t") or 0)), "t": int(float(m.get("t") or 0)),
                        "eur": float(m.get("eur") or 0), "paid": bool(m.get("paid")), "watch": bool(m.get("repeat_h"))})
        # 2026-12-10 (owner e2e test): a job waiting for its time to be confirmed showed nowhere - the panel said "no job in
        # progress" while he had promised it. A waiting job is "coming" (never started, no plan, no percentage).
        try:
            import kino_missions as M
            for p in (M.pending_for(uid) if rows_given is False else []):
                if str(p.get("uid")) != str(uid):
                    continue
                out.append({"id": p.get("key"), "cid": p.get("cid") or "", "title": str(p.get("name") or p.get("what") or "")[:120],
                            "stage": "", "status": "waiting", "plan": [], "step": 0, "started": False, "pending": True,
                            "eta": int(float(p.get("safe_by") or 0)), "end": 0, "t": int(float(p.get("t") or 0)),
                            "eur": 0.0, "paid": False, "watch": False})
        except Exception:
            pass
        out.sort(key=lambda x: -x["t"])
        return out[:40]
    except Exception:
        return None


def own_cid(uid, cid, chat):
    """the chat id this person may ask about: theirs, or none. An administrator gets no pass here - the panels are a
    person's own view, never a window into someone else's conversation."""
    if not uid or not cid or not isinstance(chat, dict) or str(chat.get("uid")) != str(uid):
        return ""
    return str(cid)


def panels(uid, cid, want=("now", "learn", "jobs")):
    out = {"ok": True, "t": int(time.time())}
    if "now" in want:
        out["now"] = now(cid)
    if "learn" in want:
        out["learn"] = learn()
    if "jobs" in want:
        j = jobs(uid)
        out["jobs"] = j if j is not None else []
        out["jobs_ok"] = j is not None
    return out


def test():
    ok = []
    t = 1000000.0
    D = {"c1": {"text": "reading the page", "t": t - 10, "mid": "m1", "since": t - 100},
         "c2": {"text": "SECRET-OTHER", "t": t - 10, "mid": "m2"}}
    a = now("c1", D, "nolock", t)
    ok.append(a["act"] == "work_you" and a["text"] == "reading the page" and "SECRET" not in json.dumps(a))
    b = now("c3", D, "nolock", t)
    ok.append(b == {"act": "work"})                                   # another person's job: a fact with no detail
    ok.append(now("c1", {"c1": {"text": "x", "t": t - 999}}, "nolock", t) == {"act": None})       # stale = not happening
    L = learn({"ledger": {"lived": 12, "proposed": 2, "validated": 0, "applied": {}, "areas_lived": {"wisdom": 1}}, "sittings": 3})
    ok.append(L["lived"] == 12 and L["proposed"] == 2 and L["validated"] == 0 and L["areas"] == {"wisdom": 1})
    R = [{"id": "a", "uid": "kctest991", "what": "mine", "status": "waiting", "plan": ["p1", "p2"], "step": 5, "t": 5},
         {"id": "b", "uid": "kctest992", "what": "NOT-MINE", "status": "waiting", "t": 6}]
    J = jobs("kctest991", R)
    ok.append(len(J) == 1 and J[0]["title"] == "mine" and J[0]["step"] == 2 and "NOT-MINE" not in json.dumps(J))
    ok.append(jobs("kctest993", R) == [])
    ok.append(own_cid("kctest991", "c1", {"uid": "kctest991"}) == "c1")
    ok.append(own_cid("kctest991", "c2", {"uid": "kctest992"}) == "" and own_cid("kctest991", "c2", None) == "")
    P = panels("kctest993", own_cid("kctest993", "c1", {"uid": "kctest991"}), ("now",))
    ok.append(P["now"].get("act") in (None, "work", "study") and "text" not in P["now"])     # not theirs: never a detail
    src = open(os.path.join(os.path.dirname(HERE), "owl_app_server.py"), encoding="utf-8").read()
    ok.append("_KU.own_cid(user.get(\"id\"), cid, c)" in src)                                   # the server asks this gate
    print("kino_ui: %d ok, %d fail" % (sum(ok), len(ok) - sum(ok)))
    return all(ok)


if __name__ == "__main__":
    sys.exit(0 if test() else 1)
