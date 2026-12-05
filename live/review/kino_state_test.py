"""Concurrency test for robots/kino_state.py: 4 processes x 4 threads each add 200 numbers to one shared file.
Pass = every one of the 3200 additions is in the file (no lost update), and the file always parses."""
import multiprocessing as mp, os, sys, tempfile, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "robots"))
import kino_state as KS

N_PROC, N_THR, N_ADD = 4, 4, 200


def work(path, pid):
    def th(t):
        for i in range(N_ADD):
            KS.update(path, lambda d, k="%d-%d-%d" % (pid, t, i): d.setdefault("seen", []).append(k))
    T = [threading.Thread(target=th, args=(t,)) for t in range(N_THR)]
    [x.start() for x in T]
    [x.join() for x in T]


def reader(path, stop, bad):
    while not stop.is_set():
        d = KS.read(path, None)
        if d is not None and not isinstance(d, dict):
            bad.value += 1


if __name__ == "__main__":
    path = os.path.join(tempfile.mkdtemp(), "shared.json")
    stop, bad = mp.Event(), mp.Value("i", 0)
    rd = mp.Process(target=reader, args=(path, stop, bad))
    rd.start()
    t0 = time.time()
    P = [mp.Process(target=work, args=(path, p)) for p in range(N_PROC)]
    [p.start() for p in P]
    [p.join() for p in P]
    stop.set()
    rd.join()
    seen = KS.read(path, {}).get("seen", [])
    want = N_PROC * N_THR * N_ADD
    ok = len(seen) == want and len(set(seen)) == want and bad.value == 0
    print("kino_state: %d/%d updates kept, %d bad reads, %.1f s -> %s" % (len(set(seen)), want, bad.value, time.time() - t0,
                                                                         "PASS" if ok else "FAIL"))
    sys.exit(0 if ok else 1)
