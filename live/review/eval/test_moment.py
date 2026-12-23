"""test_moment.py (2026-12-08) - work stays at the back of his mind when the moment is not about work.
Isolated stores, no model call.   python review/eval/test_moment.py"""
import os, sys, time, tempfile, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "robots"))
tmp = tempfile.mkdtemp(prefix="moment_")
import kino_one as K1, kino_person as KP, kino_missions as KM, kino_board as KB
KM.STORE, KM.OUTBOX = os.path.join(tmp, "m.json"), os.path.join(tmp, "o.json")
import kino_recall as _KR, kino_spend_guard as _SG     # 12-23 test isolation: the recall hold and the guard's
_KR.HOLD_FILE = os.path.join(tmp, "recall_hold.txt")     # reservations / capacity files in temp, the guard on its own lock
for _n in ("RES_FILE", "CAP_FILE", "LIMITS_FILE"):
    setattr(_SG, _n, os.path.join(tmp, _SG._NAMES[_n]))
_SG._lock = lambda _x=__import__("kino_state").xlock("kctest_moment_sg"): _x
__import__("kino_missions")._guard_ok = lambda: False    # as before the move: this temp job book never holds room
KM._name_it = lambda *a, **k: None
STATE = {}
KP._load = lambda: STATE
KB.has_open = lambda uid: False
ok = fail = 0


def check(name, cond, info=""):
    global ok, fail
    ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
    print(("  ok    " if cond else "  FAIL  ") + name + ("" if cond else "   <- %s" % (info,)))


now = time.time()
UID, CID = "kctest992", "kctest992_1"
KM.create(UID, CID, "write the CV", name="T", lang="en")
chat = {"uid": UID, "id": CID, "app": "kinochat", "msgs": [{"role": "user", "text": "I had a strange dream", "t": now - 60}]}


def read(**k):
    STATE.clear()
    STATE[UID] = {"read": {CID: dict({"t": now - 30, "mood": "calm"}, **k)}}


STATE.clear()
check("open job, no read -> the desk is in front (as before)", K1.work_in_air(chat) is True)
read(moment="personal", wants_done="")
check("personal moment, fresh read -> work at the back", K1.work_in_air(chat) is False)
read(moment="personal", wants_done="finish the CV")
check("personal words but she wants it done -> front", K1.work_in_air(chat) is True)
read(moment="work", wants_done="")
check("work moment -> front", K1.work_in_air(chat) is True)
read(moment="personal", wants_done="", t=now - 120)
check("read older than her last message -> does not decide (front)", K1.work_in_air(chat) is True)
read(moment="play", wants_done="")
check("news on a job arrives in a playful moment -> front", K1.work_in_air(chat, "MISSION update") is True)
read(moment="ideas", wants_done="")
p = K1.prompt(chat, "-", "", "now", lang="en")
check("prompt: missions said as back of the mind", "AT THE BACK OF YOUR MIND (work you carry" in p and "YOUR MISSIONS FOR THEM" not in p, p[:400])
check("prompt: no job-in-the-air cue", K1._KNOW_CUE not in p)
read(moment="work", wants_done="the CV")
p = K1.prompt(chat, "-", "", "now", lang="en")
check("prompt in a work moment: missions in front + cue", "YOUR MISSIONS FOR THEM" in p and K1._KNOW_CUE in p)
read(moment="personal", kino_did="advised, asked-to-move-a-task, brought-up-a-task")
STATE[UID]["read"][CID]["t"] = time.time()
KP.score = lambda uid: (0, 0)
KP.signals = lambda uid, cid: {}
try:
    ln = KP.block_one(UID, CID) or ""
except Exception as e:
    ln = "ERR %r" % e
check("he hears what his messages did", "brought-up-a-task" in ln and "personal" in ln, ln[:300])
print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
sys.exit(1 if fail else 0)
