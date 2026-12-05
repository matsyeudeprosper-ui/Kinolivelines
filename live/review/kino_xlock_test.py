"""Concurrency test for kino_state.xlock (worker split step B): the engines' own pattern
`with _LK: d = _load(); change; _save(d)` (plain json + fixed .tmp name, like kino_psyche) from 4 processes x 4 threads,
plus nested (re-entrant) use. Pass = no lost update, the file always parses, no error."""
import json, multiprocessing as mp, os, sys, tempfile, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "robots"))
import kino_state as KS

N_PROC, N_THR, N_ADD = 4, 4, 150


def _load(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return {}


def _save(p, d):
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f)
    for i in range(100):
        try:
            os.replace(tmp, p)
            return
        except PermissionError:
            time.sleep(0.01)
    os.replace(tmp, p)


def work(path, pid, errs):
    LK = threading.RLock() if "control" in sys.argv else KS.xlock("xlock_test_" + os.path.basename(os.path.dirname(path)))

    def th(t):
        for i in range(N_ADD):
            try:
                with LK:
                    with LK:                     # re-entrant, as an engine helper calling another helper
                        d = _load(path)
                    d.setdefault("seen", []).append("%d-%d-%d" % (pid, t, i))
                    _save(path, d)
            except Exception as e:
                errs.value += 1
                print("ERR", e)
    T = [threading.Thread(target=th, args=(t,)) for t in range(N_THR)]
    [x.start() for x in T]
    [x.join() for x in T]


if __name__ == "__main__":
    path = os.path.join(tempfile.mkdtemp(), "engine.json")
    errs = mp.Value("i", 0)
    t0 = time.time()
    P = [mp.Process(target=work, args=(path, p, errs)) for p in range(N_PROC)]
    [p.start() for p in P]
    [p.join() for p in P]
    seen = _load(path).get("seen", [])
    want = N_PROC * N_THR * N_ADD
    if "control" in sys.argv:
        print("CONTROL (thread locks only, expected to lose updates):", len(set(seen)), "/", want)
    ok = len(seen) == want and len(set(seen)) == want and errs.value == 0
    print("xlock: %d/%d updates kept, %d errors, %.1f s (%.2f ms/step) -> %s" % (
        len(set(seen)), want, errs.value, time.time() - t0, 1000 * (time.time() - t0) / want, "PASS" if ok else "FAIL"))
    sys.exit(0 if ok else 1)
