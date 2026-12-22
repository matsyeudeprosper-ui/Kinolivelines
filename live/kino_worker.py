"""Kino worker process - 2026-12-05 (owner: "Conversation, Cognition, Operations and Trading as independent processes, with
one shared memory ... genuine parallel operation, not pausing").

    python kino_worker.py cognition|operations|trading

Started and restarted by the app's supervisor (owl_app_server._lane_supervisor) while robots/workers/<lane>.on exists.
It imports the app as a library (no web server: that lives under the app's __main__), holds the lane's lease for its whole
life, and runs the same loops the app ran - each loop does only this lane's part (_lane_mine). Memory is the same files,
under kino_state's cross-process locks.

  - what Kino wants to SAY goes to robots/workers/outbox.json; the app speaks it (one place streams and owns the page)
  - who is in a chat right now comes from robots/workers/app_state.json (the app writes it every 2 s)
  - robots/workers/<lane>.health.json every 10 s: pid, memory, loops alive, errors
  - it exits by itself when: <lane>.stop appears (switch removed), the app code changed (the supervisor starts the new
    code), the app stopped publishing for 10 min (no one to speak for it), or memory passes 2.5 GB
"""
import os
import sys
import time
import json
import uuid
import threading
import traceback
import ctypes

LANE = (sys.argv[1] if len(sys.argv) > 1 else "").strip().lower()
if LANE not in ("cognition", "operations", "trading"):
    print("usage: kino_worker.py cognition|operations|trading")
    sys.exit(2)
os.environ["KINO_LANE"] = LANE

DIR = os.path.dirname(os.path.abspath(__file__))
ROB = os.path.join(DIR, "robots")
WD = os.path.join(ROB, "workers")
os.makedirs(WD, exist_ok=True)
for _p in (DIR, ROB):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import kino_state as K   # noqa: E402

STOP_F = os.path.join(WD, LANE + ".stop")
HEALTH_F = os.path.join(WD, LANE + ".health.json")
OUTBOX_F = os.path.join(WD, "outbox.jsonl")
STATE_F = os.path.join(WD, "app_state.json")
APP_F = os.path.join(DIR, "owl_app_server.py")
T0 = time.time()
ERR = {"n": 0, "last": ""}
SENT = {"n": 0}


def log(line):
    try:
        with open(os.path.join(WD, "workers.log"), "a", encoding="utf-8") as f:
            f.write("%s %s[%d] %s\n" % (time.strftime("%m-%d %H:%M:%S"), LANE, os.getpid(), line))
    except Exception:
        pass


def rss_mb():
    try:
        class PMC(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong), ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                        ("PeakPagefileUsage", ctypes.c_size_t)]
        c = PMC()
        c.cb = ctypes.sizeof(PMC)
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
        ctypes.windll.psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb)
        return round(c.WorkingSetSize / 1048576.0, 1)
    except Exception:
        return None


def bye(why, code=0):
    log("EXIT %s (up %.0f s, sent %d)" % (why, time.time() - T0, SENT["n"]))
    try:
        K.write(HEALTH_F, {"lane": LANE, "pid": os.getpid(), "t": time.time(), "exited": why})
    except Exception:
        pass
    os._exit(code)


# ---- the lease first: one worker per lane, guaranteed by the OS
LEASE = K.lease("lane_" + LANE)
if not LEASE.take(wait=5):
    log("lane already held by another process - leaving")
    sys.exit(0)
try:
    os.remove(STOP_F)
except Exception:
    pass
APP_MTIME = os.path.getmtime(APP_F)
log("START lease held, importing the app")

import owl_app_server as A   # noqa: E402

A.KINO_LANE = LANE


def _say(cid, user, event=None, notify=False, important=False):
    """in place of the app's _chat_quick: Kino's words are spoken by the app, from the outbox (taken once, in order)"""
    it = {"id": uuid.uuid4().hex, "t": time.time(), "lane": LANE, "cid": cid, "uid": (user or {}).get("id"),
          "event": event, "notify": bool(notify), "important": bool(important)}
    t0 = time.time()
    with K.xlock("worker_outbox"):
        with open(OUTBOX_F, "a", encoding="utf-8") as f:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
    if time.time() - t0 > 1:
        log("OUTBOX_SLOW %.1fs" % (time.time() - t0))
    SENT["n"] += 1
    log("OUTBOX_PUT %s %s" % (cid, str(event or "(listen)")[:100]))
    # the caller counted this chat busy for a turn that, here, is only handed over: the app counts its own
    try:
        A._CHAT_Q[cid] = max(0, A._CHAT_Q.get(cid, 1) - 1)
    except Exception:
        pass


A._chat_quick = _say
A._chat_quick0 = _say


def _mirror():
    """the app's live view of the chats, every 2 s - read by the same names the loops used inside the app"""
    last = 0.0
    while True:
        try:
            st = K.read(STATE_F, {}) or {}
            t = float(st.get("t") or 0)
            if t and t != last:
                last = t
                A._CHAT_Q = dict(st.get("CHAT_Q") or {})
                A._CHAT_B = set(st.get("CHAT_B") or [])
                A._CHAT_WAIT = set(st.get("CHAT_WAIT") or [])
                A._CHAT_SEEN = {k: tuple(v) if isinstance(v, list) else v for k, v in (st.get("CHAT_SEEN") or {}).items()}
                A._LAST_SEEN = dict(st.get("LAST_SEEN") or {})
                A._CHART_SEEN = dict(st.get("CHART_SEEN") or {})
            if t and time.time() - t > 600:
                bye("the app has not published for %.0f s" % (time.time() - t))
        except Exception as e:
            ERR["n"] += 1
            ERR["last"] = "mirror %s" % e
        time.sleep(2)


def _health():
    while True:
        try:
            if os.path.exists(STOP_F):
                bye("switched off")
            if os.path.getmtime(APP_F) != APP_MTIME:
                bye("app code changed - the supervisor restarts me on the new code")
            r = rss_mb()
            if r and r > 2500:
                bye("memory %s MB" % r, 3)
            now = time.time()
            K.write(HEALTH_F, {"lane": LANE, "pid": os.getpid(), "t": now, "up": int(now - T0), "rss_mb": r,
                               "threads": threading.active_count(), "sent": SENT["n"], "errors": ERR["n"],
                               "last_error": ERR["last"][:300],
                               "beats": {k: int(now - v) for k, v in dict(A._LANE_BEATS).items()}})
        except Exception as e:
            ERR["n"] += 1
            ERR["last"] = "health %s" % e
        time.sleep(10)


def _run(fn):
    def go():
        try:
            fn()
        except Exception:
            ERR["n"] += 1
            ERR["last"] = traceback.format_exc()[-300:]
            log("LOOP_DIED %s %s" % (fn.__name__, ERR["last"]))
    threading.Thread(target=go, daemon=True, name=fn.__name__).start()


def _hooks():
    """the callbacks the app wires up at start, that the lane's engines call (they speak through _say above)"""
    try:
        A._hook_steps()
    except Exception as e:
        log("hook_steps %s" % e)
    try:
        import kino_helpers as _KHg
        _KHg.ON_OFFER = A._gig_post
        _KHg.ON_GIG_UPDATE = A._gig_update
    except Exception:
        pass
    try:
        A._ops_hooks()
    except Exception:
        pass
    try:
        import kino_pay as _KPh0
        if A._chat_job_paid not in _KPh0.ON_PAID:
            _KPh0.ON_PAID.append(A._chat_job_paid)
    except Exception:
        pass


threading.Thread(target=_mirror, daemon=True, name="mirror").start()
threading.Thread(target=_health, daemon=True, name="health").start()
_hooks()
def _biz(mod):
    """12-07: commercial background engines (income discovery, Opportunity Radar) live in the operations lane"""
    def f():
        __import__(mod).loop()
    f.__name__ = mod + ".loop"
    return f


LOOPS = {"cognition": [A._companion_loop, A._inner_clock_loop, A._inner_engine_loop, A._commit_loop],
         "operations": [A._ops_loop, A._reminder_tick, _biz("kino_income"), _biz("kino_radar"), _biz("kino_100k"), _biz("kino_economy"), _biz("kino_demand"), _biz("kino_match")],
         "trading": [A._companion_loop, A._inner_clock_loop, A._auto_watch_loop]}[LANE]
A._REMIND_ON = True          # the urge tick must not start a second reminder loop here (reminders = the operations lane)
for fn in LOOPS:
    _run(fn)
log("RUNNING loops: %s" % ", ".join(f.__name__ for f in LOOPS))
while True:
    time.sleep(3600)
