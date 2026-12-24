"""2026-12-24: background calls of other processes wait while a reply is written. Temp dir only, no brain is called."""
import os, sys, time, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import robot_warm as W
W.REPLY_DIR = tempfile.mkdtemp(prefix="kreply_")
W.REPLY_WAIT_S = 1.2
ok = fail = 0
def check(n, c):
    global ok, fail
    ok, fail = ok + bool(c), fail + (not c)
    if not c: print("FAIL", n)
def timed():
    t = time.time(); W._wait_focus(None); return time.time() - t
check("nothing -> no wait", timed() < 0.3)
W.reply_begin("chatA")
check("own process reply -> no wait", not W.replies_elsewhere() and timed() < 0.3)
W.reply_end("chatA")
check("end removes file", not os.listdir(W.REPLY_DIR))
other = os.path.join(W.REPLY_DIR, "999999_abc")
open(other, "w").close()
check("other process seen", W.replies_elsewhere())
check("background waits, bounded", 1.0 < timed() < 2.5)
W._TL.member = True
check("member turn never waits", timed() < 0.3)
W._TL.member = False
W._TL.hot = True
check("hot lane never waits", timed() < 0.3)
W._TL.hot = False
check("chat log never waits", (lambda t: (W._wait_focus(os.path.join("x", "chats", "c.log")), time.time() - t)[1])(time.time()) < 0.3)
old = time.time() - 400
os.utime(other, (old, old))
check("stale file ignored + removed", not W.replies_elsewhere() and not os.path.exists(other))
print("%d/%d" % (ok, ok + fail)); sys.exit(1 if fail else 0)
