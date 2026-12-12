"""12-11 GPT review point 3: per-person spacing of missions sittings (synthetic, no store touched)"""
import sys, os, time, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_work as W

now = time.time()
ok = True


def chk(name, cond):
    global ok
    ok = ok and cond
    print(("PASS " if cond else "FAIL ") + name)


def fake(nextp, moved=False):
    K = types.SimpleNamespace()
    K._order = lambda D, n: D
    K._pick = lambda D: nextp
    K._who = lambda m: m["uid"]
    K.last_sitting_moved = lambda: moved
    return K


D = [{"id": "a", "uid": "p1", "t": now - 9999}, {"id": "b", "uid": "p2", "t": now - 9999}]
S = [{"t": now - 200, "s": 100, "src": "p1"}]                     # p1's sitting ended 100 s ago
chk("same person, nothing new, 100 s after -> waits", W._spacing_ok(fake("p1"), D, S, now) is False)
chk("other person waiting -> goes", W._spacing_ok(fake("p2"), D, S, now) is True)
chk("same person, moving job, 100 s -> waits (120)", W._spacing_ok(fake("p1", True), D, S, now) is False)
chk("same person, moving job, 130 s -> goes", W._spacing_ok(fake("p1", True), D, [{"t": now - 230, "s": 100, "src": "p1"}], now) is True)
D2 = [dict(D[0], woke_t=now - 50), D[1]]
chk("same person, a request woke their job after the sitting -> goes", W._spacing_ok(fake("p1"), D2, S, now) is True)
chk("anyone, 10 s after the last sitting -> waits (30 s floor)",
    W._spacing_ok(fake("p2"), D, [{"t": now - 20, "s": 10, "src": "p1"}], now) is False)
chk("same person after 600 s -> goes", W._spacing_ok(fake("p1"), D, [{"t": now - 800, "s": 100, "src": "p1"}], now) is True)
print("ALL OK" if ok else "SOME FAILED")
