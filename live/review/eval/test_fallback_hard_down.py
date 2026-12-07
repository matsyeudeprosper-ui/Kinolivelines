"""Master evaluation 2026-12-07, fallback reliability: a backup brain that fails for a lasting reason (bad key, no credit,
plan quota) is set aside for hours; a timeout is not; a changed key file brings it back. No network, temp files only.

    python review/eval/test_fallback_hard_down.py
"""
import json, os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots"))
import robot_warm as W

tmp = tempfile.mkdtemp()
W._COSTS = os.path.join(tmp, "brain_costs.jsonl")
key = os.path.join(tmp, "key.txt")
open(key, "w").write("x")
W.KEY_FILES = {"claude_api": key}
fails = 0


def row(**k):
    k.setdefault("t", int(time.time()))
    open(W._COSTS, "a").write(json.dumps(k) + "\n")


def check(name, cond):
    global fails
    print(("PASS " if cond else "FAIL ") + name)
    fails += 0 if cond else 1


t0 = time.time()
row(m="sonnet", api=True, err="Error code: 401 - {'type': 'error', 'error': {'type': 'authentication_error'}}")
check("401 on the API sets it aside", W._note_fail("claude_api", t0) and W.hard_down("claude_api"))
row(m="free", err="freellmapi: timed out")
check("a timeout does not", not W._note_fail("free", t0) and not W.hard_down("free"))
row(m="ollama", err="ollama: HTTP Error 402: Payment Required")
check("402 sets ollama aside", W._note_fail("ollama", t0) and W.hard_down("ollama"))
row(m="openai:gpt-5.1", err="{'error': {'message': 'You have no credits remaining', 'code': 'insufficient_quota'}}")
check("no credit sets openai aside", W._note_fail("openai", t0) and W.hard_down("openai"))
check("an old error is not blamed on a new call", not W._note_fail("codex", time.time() + 5))
time.sleep(1.1)
open(key, "w").write("new key")
os.utime(key, (time.time() + 2, time.time() + 2))
check("a changed key file brings the API back", not W.hard_down("claude_api"))
W._HARD["ollama"]["until"] = time.time() - 1
check("after HARD_DOWN_S it is tried again", not W.hard_down("ollama"))
print("RESULT", "OK" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
