"""kino_state.py (2026-12-05, owner: "one Kino, one mind, shared memory, several independent workers" - the worker split, step A).

Today every engine keeps its own json file and guards it with a threading.Lock - safe only while ALL of Kino runs in ONE
process. Once the conversation, cognition, operations and trading workers are separate processes, two of them can read the
same file, both change it, and the second write silently erases the first (a lost memory). This module is the one safe way
to change a shared file from any process:

    kino_state.update(path, lambda d: d.setdefault("x", []).append(1), default={})

  - a lock that holds across processes (a sidecar <file>.lock, OS byte-range lock) AND across threads of one process
  - read -> change -> write in one locked step, written to a temp file then swapped in (os.replace): a crash mid-write never
    leaves half a file, and a reader never sees one
  - read(path) needs no lock (the swap is atomic)

Engines move to it one by one (SHARED_STATE_AUDIT.md lists the order); the old in-process locks keep working meanwhile.
"""
import io, json, os, threading, time

try:
    import msvcrt
except ImportError:                          # not Windows
    msvcrt = None
    import fcntl

_TL = {}
_TL_LK = threading.Lock()


def _tlock(path):
    with _TL_LK:
        lk = _TL.get(path)
        if lk is None:
            lk = _TL[path] = threading.RLock()
        return lk


class _FileLock:
    def __init__(self, path, timeout):
        self.p, self.timeout, self.f = path + ".lock", timeout, None

    def __enter__(self):
        t0 = time.time()
        self.f = open(self.p, "a+b")
        while True:
            try:
                if msvcrt:
                    self.f.seek(0)
                    msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError:
                if time.time() - t0 > self.timeout:
                    self.f.close()
                    raise TimeoutError("kino_state: %s stayed locked %ss" % (self.p, self.timeout))
                time.sleep(0.01)

    def __exit__(self, *a):
        try:
            if msvcrt:
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(self.f.fileno(), fcntl.LOCK_UN)
        finally:
            self.f.close()


def locked(path, timeout=20):
    """with kino_state.locked(path): ... - the file is yours, across threads and processes"""
    path = os.path.abspath(path)
    tl = _tlock(path)

    class _Both:
        def __enter__(s):
            tl.acquire()
            try:
                s.fl = _FileLock(path, timeout).__enter__()
            except BaseException:
                tl.release()
                raise
            return s

        def __exit__(s, *a):
            try:
                s.fl.__exit__(*a)
            finally:
                tl.release()
    return _Both()


def read(path, default=None):
    """no lock needed. Windows: the instant of a swap can refuse the open (PermissionError) - retried; an old-style writer
    caught mid-write (bad json) - retried too"""
    for i in range(100):
        try:
            with io.open(path, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return default() if callable(default) else default
        except (PermissionError, ValueError):
            time.sleep(0.01 if i < 50 else 0.05)
    return default() if callable(default) else default


def write(path, data):
    """atomic: temp file, then swap (call inside locked() when others may write too)"""
    tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
    with io.open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    for i in range(50):                       # Windows: a reader holding the file open makes the swap fail for a moment
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.02)
    os.replace(tmp, path)


def update(path, fn, default=dict, timeout=20):
    """read -> fn(d) -> write, as one step no other thread or process can split. fn changes d in place or returns a new
    value (None = keep d). Returns the saved value."""
    with locked(path, timeout):
        d = read(path, default)
        r = fn(d)
        d = d if r is None else r
        write(path, d)
        return d


def append_line(path, obj):
    """one json line added to a .jsonl log - whole lines, never interleaved, from any process"""
    with locked(path):
        with io.open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")
