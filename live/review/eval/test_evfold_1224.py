"""kino_evfold: bursts of his own news told together; synthetic only, own temp log"""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_evfold as K
K.LOG = os.path.join(tempfile.mkdtemp(), "evfold.log")
sent = []
K.SEND = lambda c, u, e: sent.append((c, e))
ok = 0
def check(name, cond):
    global ok
    print(("ok   " if cond else "FAIL ") + name); ok += bool(cond)
    if not cond: sys.exit(1)

def reset():
    K._LAST.clear(); K._Q.clear(); sent.clear()

U = {"id": "u_test"}
D = 'YOUR DRAWING DID NOT COME OUT (err) - the picture of "logo %d" failed.'
user_last = [{"role": "user", "text": "x"}, {"role": "ai", "text": "y"}]
reset(); t = 1000.0
check("first drawing failure goes now", not K.absorb("c1", U, D % 1, user_last, now=t, timer=False))
check("second within window is held", K.absorb("c1", U, D % 2, user_last, now=t + 30, timer=False))
check("third folds in", K.absorb("c1", U, D % 3, user_last, now=t + 50, timer=False))
K._flush(("c1", "YOUR DRAWING DID NOT COME OUT"))
check("one combined message for the held two", len(sent) == 1 and "SEVERAL THINGS CAME AT ONCE (2)" in sent[0][1]
      and "logo 2" in sent[0][1] and "logo 3" in sent[0][1])
check("combined text is not itself folded", K.family(sent[0][1]) == "")
check("other chat not affected", not K.absorb("c2", U, D % 9, user_last, now=t + 40, timer=False))
reset()
M = "YOU MISQUOTED THEM - in the message you just sent you restated (a)"
check("first self-correction goes", not K.absorb("c1", U, M, user_last, now=t, timer=False))
check("second within 20 min dropped", K.absorb("c1", U, M, user_last, now=t + 300, timer=False) and not K._Q)
check("after 20 min allowed", not K.absorb("c1", U, M, user_last, now=t + 1300, timer=False))
reset()
silent = [{"role": "user", "text": "x"}] + [{"role": "ai", "text": "y"}] * 3
check("initiative held at 3 unanswered", K.absorb("c1", U, "YOUR INITIATIVE - you start", silent, now=t, timer=False))
check("initiative goes at 2 unanswered", not K.absorb("c1", U, "YOUR INITIATIVE - you start", silent[:-1], now=t, timer=False))
check("look they wait for never held", not K.absorb("c1", U, "YOUR LOOK CAME BACK - a moment ago", silent, now=t, timer=False))
check("important never held", not K.absorb("c1", U, "INNER VOICE - quiet", silent, important=True, now=t, timer=False))
check("member reply (no event) untouched", not K.absorb("c1", U, None, silent, now=t, timer=False))
check("silent count stops at their word", K.silent_count([{"role": "ai"}, {"role": "image"}, {"role": "ai"}]) == 1)
print("%d/%d" % (ok, 15))
