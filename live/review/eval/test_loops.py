"""test_loops.py (2026-12-09, Operation First Revenue #2) - offline, synthetic, temp files, no model, no network.
Loops and repeated failures are caught early: a session going round in circles stops; a provider that cannot heal is set
aside for every process; a cost row glued to another on one line is still counted."""
import os, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_work as K
import kino_spend_guard as G
import robot_warm as R

OK = FAIL = 0


def check(name, cond):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name)


s = lambda a, d, r: {"action": a, "detail": d, "seen": r}
check("two identical steps are not a loop yet", K.loop_seen([s("read", "a", "x")] * 2) == "")
check("three identical steps with identical results = loop", "same step" in K.loop_seen([s("read", "a", "x"), s("cmd", "b", "y"), s("read", "a", "x"), s("read", "a", "x")]))
check("same step, new result each time = progress, not a loop", K.loop_seen([s("cmd", "ls", str(i)) for i in range(6)]) == "")
check("four failures in a row = stuck", "failed steps" in K.loop_seen([s("cmd", str(i), "error: boom") for i in range(4)]))
check("three failures then a success = fine", K.loop_seen([s("cmd", str(i), "error: x") for i in range(3)] + [s("cmd", "z", "ok")]) == "")
check("varied normal reading is never a loop", K.loop_seen([s("read", str(i), "The file says %d" % i) for i in range(8)]) == "")

print("cost log rows")
check("two rows glued on one line are both counted", [j["usd"] for j in G._rows('{"t":1,"usd":0.5}{"t":2,"usd":0.25}')] == [0.5, 0.25])
check("garbage around a row keeps the row", G._rows('xx {"t":3,"usd":1} yy') == [{"t": 3, "usd": 1}])
check("a non-object line is nothing", G._rows("5") == [] and G._rows("") == [])

print("set-aside providers shared between processes")
d = tempfile.mkdtemp()
R._HARD_FILE = os.path.join(d, "hard.json")
R._HARD.clear()
R._HARD["claude_api"] = {"until": time.time() + 100, "why": "401", "key_mtime": R._key_mtime("claude_api")}
R._hard_save()
R._HARD.clear()
R._HARD_SEEN["t"] = 0
check("another process learns the broken key from the shared file", R.hard_down("claude_api"))
check("a provider not set aside stays usable", not R.hard_down("codex"))
R._HARD["claude_api"]["until"] = time.time() - 1
check("the set-aside ends on time", not R.hard_down("claude_api"))
print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)
