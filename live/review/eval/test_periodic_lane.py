"""test_periodic_lane.py - kino_state.periodic: a scheduled job runs in its lane's owner only, once per period, never twice.
    python review/eval/test_periodic_lane.py
Offline: temp lock dir, fake clock, no engine called.
"""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_state as KS

KS.LOCK_DIR = tempfile.mkdtemp()
os.environ.pop("KINO_LANE", None)
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok += bool(cond)
    fail += not cond
    print(("  ok    " if cond else "  FAIL  ") + name)


def run(ticks, every=100, step=30, lane="testlane", name="job", skip=None, before_tick=None):
    """drive periodic with a fake clock: each tick moves time by `step`; returns the times fn ran"""
    clock = {"t": 1000.0, "n": 0}
    calls = []

    def sleep(s):
        if s == 0:
            return None
        clock["n"] += 1
        clock["t"] += step
        if before_tick:
            before_tick(clock["n"])
        return StopIteration if clock["n"] >= ticks else None
    KS.periodic(name, every, lambda: calls.append(clock["t"]), lane=lane, tick=step, skip=skip,
                _clock=lambda: clock["t"], _sleep=sleep)
    return calls


c = run(10)
check("runs once per period, not every tick (10 ticks x 30 s, period 100 s -> 3-4 runs): %d" % len(c), 3 <= len(c) <= 4)
check("runs are a full period apart", all(b - a >= 100 for a, b in zip(c, c[1:])))

worker = KS.lease("lane_testlane2")
worker.take()                                   # a worker process holds the lane (separate OS handle)
c = run(6, lane="testlane2", name="job2")
check("app does nothing while the worker holds the lane", c == [])
worker.drop()                                   # worker dies: the OS frees the lease
c = run(6, lane="testlane2", name="job2")
check("app takes the job back when the worker is gone", len(c) >= 1)

busy = KS.lease("run_job3")
busy.take()                                     # another process is in the middle of a run
c = run(6, name="job3")
check("no second run while one is in progress elsewhere", c == [])
busy.drop()

c = run(6, name="job4", skip=lambda: True)
check("pause flag (skip) stops the job", c == [])

run(2, name="job5")
c = run(2, name="job5")                         # a second process waking right after: shared last-run says not due
check("shared last-run: a restart does not run the job again early", c == [])

os.environ["KINO_LANE"] = "operations"
check("a worker owns only its own lane", KS.lane_mine("operations") and not KS.lane_mine("cognition"))
os.environ.pop("KINO_LANE")

print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
sys.exit(1 if fail else 0)
