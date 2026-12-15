"""2026-12-15 owner: while the Claude plan is out, a small backup brain may chat but does no work and says when he is back.
kino_one.turn with a fake brain (synthetic chat, no store, no network, no live lock)."""
import os, sys, time, types, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_one as K

K._log = lambda *a, **k: None                      # never write the live log
seen = []
W = types.SimpleNamespace(_TL=threading.local())


def ask(sysp, msg, model="sonnet", timeout=90, log=None, on_text=None, warm=True):
    seen.append(msg)
    W._TL.served_by = W.who
    return W.answer
W.ask_text = ask
chat = {"id": "kctest_rest_synthetic", "msgs": [{"role": "user", "text": "Peux-tu refaire ma page d'accueil ?", "t": time.time()}]}
ok = True


def chk(name, cond):
    global ok
    print(("OK  " if cond else "BAD ") + name)
    ok = ok and bool(cond)


def run(rest, who, answer, event=None):
    seen.clear()
    K.plan_rest = (lambda now=None: rest)
    W.who, W.answer = who, answer
    return K.turn(W, chat, "", "", "now", event, "fr")

ACT = "#mission refaire la page d'accueil\n#message Je m'en occupe."
r = run(time.time() + 7200, "free", ACT)
chk("plan out: the brain is told to do no work + when he is back", seen and "SE REPOSE" in seen[0] and "UTC" in seen[0])
chk("plan out: no act is run", r is not None and r["acts"] == [])
r = run(time.time() + 7200, "free", ACT, event="QUIET PLANNER: something to start?")
chk("plan out: his own initiative turn is skipped (no call)", r["say"] == "" and not seen)
r = run(None, "free", ACT)
chk("plan up but a backup answered: asked again with the rest note", len(seen) == 2 and "SE REPOSE" in seen[1])
chk("plan up but a backup answered: no act is run", r["acts"] == [])
r = run(None, None, ACT)
chk("Claude answered: no rest note, his act runs", len(seen) == 1 and "SE REPOSE" not in seen[0] and r["acts"])
import tempfile, kino_rough as R
R.FILE = os.path.join(tempfile.mkdtemp(), "rough.json")
r = run(time.time() + 7200, "free", "#message Salut, ça va ?")
chk("a backup turn is remembered as a rough patch", R._load().get(chat["id"]))
r = run(None, None, "#retour\n#message Je te dois une vraie explication pour hier.")
chk("#retour closes it and is never run as an act", r["acts"] == [] and all(p.get("told") for p in R._load()[chat["id"]]))
print("ALL OK" if ok else "FAILED")
