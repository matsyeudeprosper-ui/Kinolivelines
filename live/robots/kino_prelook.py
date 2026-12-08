# -*- coding: utf-8 -*-
"""kino_prelook.py (2026-12-08, owner, second review, point 3: "Proceed with the economical preliminary assessment before
launching an expensive full turn. However, Kino's autonomous existence, initiative, curiosity and inner development remain
essential ... Measure both the resources saved and the valuable initiatives potentially missed.")

Measured first (kino_one.log, 4 days): of about 330 turns he started by himself, about 205 ended with nothing said and
nothing done - each one a full prompt of ~70,000 characters. By kind: a goal step 18 of 18, a close look 12 of 13, a headline
5 of 5, his initiative 40 of 45, "came back" 51 of 73, an inner voice 22 of 32.

Here: a SMALL look at the same moment (what came up in him + the end of the talk, a small model) says whether the full
moment will lead him to write or act. SHADOW: it runs beside the full turn and decides nothing. Each case is written with what
the small look said and what the full turn really did, so that both numbers the owner asked for exist before anything is
switched on:
    saved  = the small look said "no" and the full turn was silent      (a full turn that could have been spared)
    missed = the small look said "no" and the full turn spoke or acted  (an initiative that would have been lost)
Nothing is cut here. Turning it into a gate is a later, separate decision, kind by kind, on these numbers.
No text is stored: kind, the two answers, the size of the full prompt. Test accounts are not measured.
Off: a file kino_prelook_off beside this one.
"""
import io, json, os, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
LOG = os.path.join(HERE, "kino_prelook.jsonl")
OFF = os.path.join(HERE, "kino_prelook_off")
_LK = threading.Lock()

LOOK = """You are a quick first look for Kino, an AI friend who talks with a person every day. Nobody wrote to him just now:
something came up in him by itself (below), and below it is the end of their talk. In a moment he will take the whole
situation in and decide for himself. Your only question: will that full moment lead him to WRITE to this person now, or to DO
something now - or will he, having looked, stay quiet?
He stays quiet when nothing new would be said, when it is their night or they said they are busy, when he already wrote
without an answer, when the thing can wait for them. He writes when something real is ready for them, when he promised it for
now, when a thought of his truly adds something. When you cannot tell, say "unsure" - never guess "no".
JSON only: {"act": "yes|no|unsure", "why": "a few words"}"""


def _write(row):
    try:
        with _LK:
            with io.open(LOG, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _finish(tok):
    """the row is written once, when both the small look and the full turn are known"""
    with tok["lk"]:
        if tok["done"] or tok["pred"] is None or tok["out"] is None:
            return
        tok["done"] = True
    _write({"t": int(tok["t"]), "kind": tok["kind"], "pred": tok["pred"], "spoke": tok["out"][0], "acted": tok["out"][1],
            "chars": tok["out"][2], "look_s": tok["look_s"]})


def start(W, chat, event, lang="fr"):
    """beside a turn he starts by himself: the small look, in its own thread -> a token for done(), or None (not measured)"""
    try:
        uid = str(chat.get("uid") or "")
        if not event or not uid or uid.startswith("kctest") or os.path.exists(OFF):
            return None
        now = time.time()
        L = []
        for m in (chat.get("msgs") or [])[-8:]:
            L.append("%s (%d min ago): %s" % ("THEY" if m.get("role") == "user" else "KINO", max(0, (now - float(m.get("t") or now)) / 60),
                                             " ".join(str(m.get("text") or "").split())[:220]))
        tok = {"t": now, "kind": str(event)[:20].replace(" ", "_"), "pred": None, "out": None, "done": False, "look_s": None,
               "lk": threading.Lock()}
        ctx = "WHAT CAME UP IN HIM:\n%s\n\nTHE END OF THEIR TALK (oldest first):\n%s\nJSON only." % (
            str(event)[:900], "\n".join(L) or "(nothing yet)")

        def run():
            p = "none"
            try:
                j = W.ask_json(LOOK, ctx, models=("haiku", "sonnet"), timeout=40, warm=False)
                a = str((j or {}).get("act") or "").strip().lower() if isinstance(j, dict) else ""
                p = a if a in ("yes", "no", "unsure") else "none"
            except Exception:
                p = "none"
            tok["look_s"] = round(time.time() - now, 1)
            tok["pred"] = p
            _finish(tok)
        threading.Thread(target=run, daemon=True, name="kino-prelook").start()
        return tok
    except Exception:
        return None


def done(tok, say, acts, chars=0):
    """what the full turn really did"""
    try:
        if tok is None:
            return
        tok["out"] = (bool(str(say or "").strip()), bool(acts), int(chars or 0))
        _finish(tok)
    except Exception:
        pass


def report(days=7.0, path=None):
    """-> per kind: cases, full turns silent, and what a gate on "no" WOULD have done: saved (silent turns spared) and
    missed (turns that spoke or acted and would have been lost). "none" = the small look gave no answer (not counted as no)."""
    R, since = {}, time.time() - days * 86400
    try:
        for ln in io.open(path or LOG, encoding="utf-8"):
            try:
                r = json.loads(ln)
            except Exception:
                continue
            if r.get("t", 0) < since:
                continue
            k = R.setdefault(r["kind"], {"cases": 0, "silent": 0, "no": 0, "saved": 0, "missed": 0, "unsure": 0, "none": 0, "chars_saved": 0})
            live = bool(r.get("spoke") or r.get("acted"))
            k["cases"] += 1
            k["silent"] += 0 if live else 1
            if r["pred"] == "no":
                k["no"] += 1
                k["missed" if live else "saved"] += 1
                k["chars_saved"] += 0 if live else int(r.get("chars") or 0)
            elif r["pred"] in ("unsure", "none"):
                k[r["pred"]] += 1
    except Exception:
        pass
    return R


def test():
    import tempfile
    global LOG
    keep, LOG = LOG, os.path.join(tempfile.mkdtemp(prefix="kprelook_"), "p.jsonl")
    ok = []

    class Wf:
        def __init__(self, a):
            self.a, self.n = a, 0

        def ask_json(self, s, m, **k):
            self.n += 1
            return {"act": self.a}
    try:
        w = Wf("no")
        ok.append(start(w, {"uid": "kctest991", "msgs": []}, "GOAL STEP") is None and w.n == 0)          # test accounts: not measured
        ok.append(start(w, {"uid": "zz_person", "msgs": []}, None) is None)                              # a person is waiting: not his own start
        for a, say, acts in (("no", "", []), ("no", "hello", []), ("yes", "", []), ("unsure", "", ["x"])):
            tk = start(Wf(a), {"uid": "zz_person", "msgs": [{"role": "user", "t": time.time() - 600, "text": "ok"}]}, "GOAL STEP - x")
            done(tk, say, acts, 1000)
            for _ in range(40):
                if tk["done"]:
                    break
                time.sleep(0.05)
        R = report(1).get("GOAL_STEP_-_x") or {}
        ok.append(R.get("cases") == 4 and R.get("no") == 2 and R.get("saved") == 1 and R.get("missed") == 1 and R.get("silent") == 2)
        ok.append(R.get("chars_saved") == 1000 and R.get("unsure") == 1)
        ok.append("zz_person" not in io.open(LOG, encoding="utf-8").read() and "hello" not in io.open(LOG, encoding="utf-8").read())
    finally:
        LOG = keep
    print("kino_prelook: %d ok, %d fail%s" % (sum(ok), len(ok) - sum(ok), "" if all(ok) else " " + str([i for i, x in enumerate(ok) if not x])))
    return all(ok)


if __name__ == "__main__":
    if sys.argv[1:2] == ["test"]:
        sys.exit(0 if test() else 1)
    print(json.dumps(report(float(sys.argv[1]) if sys.argv[1:] else 7.0), indent=1))
