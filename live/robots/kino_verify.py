"""kino_verify.py (2026-12-08, owner: "Kino must understand the difference between attempting something, producing something,
verifying that it works and successfully fulfilling the original objective ... Do not simply add more instructions. Improve
the actual execution mechanisms").

THE SECOND LOOK. What the judged jobs showed (12 jobs, two judges): he closed with his own sentence "verified: ..." while the
session held no result that showed it (a script that never ran, a table that was never produced, a provider's claim read only
on the provider's own page), and he handed jobs back with a cheap road still untried. His own word was the only check.

A person who works well does not sign off his own work alone: someone who did NOT do the job reads what was really obtained
and says, point by point, "I see it" or "I do not see it". That is this module: another mind, which never saw his intentions,
reads only (1) what was asked, (2) how he said he would SEE it worked, (3) what really came back during the work. It answers
by meaning - no word lists, any field, any language.

    review(ask, done_when, claim, evidence, closing="done" | "handback") -> {"ok", "points", "missing", "untried", "ran"}

It is used at the two moments a job leaves his hands (kino_missions.update: status done / stuck) and by the evaluation
(adaptive_eval, system kino_v5) with exactly this code. It never blocks for ever: a job is sent back at most MAX_BACK times,
then it ends with what is unverified written down plainly - never as a success.

FAIL CLOSED (owner 2026-12-08: "for paid, consequential or complex missions, mandatory verification must fail closed ... never
treat an unverified result as a successful mission"): review(required=True) answers ok False when the reviewing mind cannot be
reached. The caller keeps the finished work, marks the job "pending verification" and tries again later (kino_missions).
Only a look that is not required (a small favour, a hand-back) lets the close go on when it cannot run.
"""
import json, os, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "kino_verify.log")
MAX_BACK = {"done": 2, "handback": 1}
_TL = threading.local()

SYSTEM = """You are the second pair of eyes on a piece of work. You did not do it and you owe its author nothing. You are given:
what the person asked for, the points the worker said he would SEE in the result when the job truly worked, what he now claims,
and the RECORD: what actually came back, step by step, while he worked (tool results, pages read, answers received).

Judge only from the RECORD. A plan, an intention, "I will check", a script that was written but whose run and output are not in
the record, a claim found only on the claimant's own page, a file said to exist that nothing shows: none of these is evidence.
A result that came back and shows the point is evidence. Be fair: do not ask for proof that is impossible at this stage (a
reply that depends on someone else's time is "waiting", not a failure) and do not invent requirements the person did not have.

Four different things - name which one this is:
  attempted  = he tried, nothing usable came out
  produced   = something exists, but nothing in the record shows it works or fits what was asked
  verified   = the record shows it works / is true
  fulfilled  = verified AND it is what the person actually wanted (their real objective, not only the words)

Answer with ONE JSON object:
{"points": [{"want": "<the point, short>", "state": "seen" | "not_seen" | "waiting", "where": "<the result in the record that
  shows it, a few words - or what is missing>"}],
 "level": "attempted" | "produced" | "verified" | "fulfilled",
 "missing": ["<each thing that must still be obtained or checked before this may be called done, concrete, short>"],
 "untried": "<when he is giving the job back: the cheapest reasonable thing within his own means that the record shows he did
  not try - or empty when he really is at a wall that is not his to pass (the person's decision, money, a secret, a law)>",
 "ok": true | false}
ok = true only when: closing as done -> every point is seen (or honestly waiting on someone else with nothing left for him
to do), the level is verified or fulfilled, and what he claims does not go beyond the record; giving the job back -> untried
is empty."""


def session(hist):
    """the session loop hands over its own list of what came back (a reference: it grows as he works)"""
    _TL.hist = hist


def record(extra=None, limit=14000):
    """what really came back in this session (+ the job's own history) as text for the second look"""
    L = list(getattr(_TL, "hist", None) or []) + [str(x) for x in (extra or []) if str(x).strip()]
    return "\n".join(L)[-limit:]


def _log(s):
    try:
        open(LOG, "a", encoding="utf-8").write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), s))
    except Exception:
        pass


def review(ask, done_when, claim, evidence, closing="done", objective="", ask_json=None, models=("sonnet", "haiku"),
           required=False):
    """-> {"ok", "points", "level", "missing", "untried", "ran"}; ran False = the second look could not run: ok is then True
    only when the look was not required - a required look that cannot run is NOT a pass"""
    out = {"ok": not required, "points": [], "level": "", "missing": [], "untried": "", "ran": False}
    try:
        if ask_json is None:
            import robot_warm as W
            ask_json = lambda s, u: W.ask_json(s, u, models=models, timeout=120, log=LOG, warm=False)
        u = ("WHAT THE PERSON ASKED: %s\n%s\nHOW HE SAID HE WOULD SEE IT WORKED:\n%s\n\nHE IS NOW: %s\nWHAT HE CLAIMS: %s\n\n"
             "THE RECORD (what actually came back, oldest first):\n%s\n\nJSON only." % (
                 str(ask)[:1500], ("THE REAL OBJECTIVE AS HE UNDERSTOOD IT: %s\n" % str(objective)[:300]) if objective else "",
                 "\n".join("- " + str(p)[:160] for p in (done_when or [])) or "- (he set no points: judge against what was asked)",
                 "closing the job as DONE" if closing == "done" else "GIVING THE JOB BACK (he says he cannot go further)",
                 str(claim)[:1500] or "(nothing)", str(evidence)[-14000:] or "(the record is empty)"))
        j = ask_json(SYSTEM, u)
        if not isinstance(j, dict) or "ok" not in j:
            _log("review did not run (%s)" % closing)
            return out
        out.update(ran=True, ok=bool(j.get("ok")), level=str(j.get("level") or "")[:12],
                   points=[{"want": str(p.get("want") or "")[:140], "state": str(p.get("state") or "")[:10],
                            "where": str(p.get("where") or "")[:200]} for p in (j.get("points") or []) if isinstance(p, dict)][:8],
                   missing=[str(x)[:220] for x in (j.get("missing") or []) if str(x).strip()][:6],
                   untried=str(j.get("untried") or "")[:300])
        _log("review %s ok=%s level=%s missing=%s untried=%s" % (closing, out["ok"], out["level"], out["missing"], out["untried"][:120]))
    except Exception as e:
        _log("review error %s" % str(e)[:200])
    return out


def back_text(r, closing="done", left=0):
    """what he is told when the job comes back to him"""
    if closing == "done":
        s = ("NOT closed - a second pair of eyes read what really came back in this job and does not see it done yet (it stands "
             "at: %s). Still to obtain or check: %s." % (r.get("level") or "?", "; ".join(r.get("missing") or []) or "see the points"))
        ns = ["%s (%s)" % (p["want"], p["where"]) for p in r.get("points") or [] if p.get("state") == "not_seen"]
        if ns:
            s += " Not seen in any result: %s." % "; ".join(ns)[:700]
    else:
        s = ("NOT given back yet - a second pair of eyes sees a road within your own means that this job has not tried: %s. "
             "Try it first." % (r.get("untried") or "?"))
    return s + (" (It can come back %d more time(s); after that it closes with what is unverified written plainly.)" % left
                if left > 0 else " Do it, or say plainly to the person what stays unverified - that then closes it.")


def honest_note(r):
    """the line kept on a job that closes with points the second look never saw"""
    return "closed with points NOT verified by the second look: %s" % ("; ".join(r.get("missing") or []) or r.get("untried") or "?")[:500]


def test():
    ok = bad = 0

    def t(c, what):
        nonlocal ok, bad
        ok, bad = ok + bool(c), bad + (not c)
        if not c:
            print("FAIL", what)
    session(["- step 1 -> ran, 3 rows"])
    t("3 rows" in record(["note x"]) and "note x" in record(["note x"]), "record joins session + extra")
    t(review("a", ["b"], "c", "d", ask_json=lambda s, u: None) == {"ok": True, "points": [], "level": "", "missing": [], "untried": "", "ran": False},
      "no brain, not required -> open, ran False")
    t(review("a", ["b"], "c", "d", ask_json=lambda s, u: None, required=True)["ok"] is False, "no brain, required -> CLOSED")

    def boom(s, u):
        raise RuntimeError("x")
    t(review("a", ["b"], "c", "d", ask_json=boom, required=True)["ok"] is False, "error, required -> CLOSED")
    r = review("a", ["table exists"], "done", "script written", ask_json=lambda s, u: {
        "ok": False, "level": "produced", "missing": ["run the script"], "points": [{"want": "table exists", "state": "not_seen", "where": "no output"}]})
    t(r["ran"] and not r["ok"] and r["missing"] == ["run the script"], "refusal parsed")
    t("run the script" in back_text(r, "done", 1) and "1 more" in back_text(r, "done", 1), "back text names what is missing")
    r2 = review("a", [], "cannot", "x", closing="handback", ask_json=lambda s, u: {"ok": False, "untried": "open the tracking page"})
    t("tracking page" in back_text(r2, "handback", 0), "handback names the untried road")
    t("NOT verified" in honest_note(r), "honest note")
    seen = {}
    review("ASK", ["P1"], "CLAIM", "REC", ask_json=lambda s, u: seen.update(u=u) or {"ok": True})
    t(all(x in seen["u"] for x in ("ASK", "P1", "CLAIM", "REC", "DONE")), "the reviewer gets ask, points, claim, record")
    print("kino_verify: %d ok, %d fail" % (ok, bad))
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if test() else 1)
