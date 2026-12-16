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


# ---- 2026-12-05 (worker split, step B): one lock object per engine that holds across processes.
# Every engine does `with _LK: d = _load(); ...change...; _save(d)`. Swapping its `_LK = threading.Lock()` for
# `_LK = kino_state.xlock("kino_psyche")` makes that whole step exclusive between the app AND the workers, with no change
# to the engine's own logic. Re-entrant in one thread (a plain Lock would have frozen there anyway, so no code relied on it).
LOCK_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".locks")
XLOCK_WAIT = 180                              # longer than any engine holds its lock today (a brain call inside one)
_XLOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kino_state.log")


def _xlog(line):
    try:
        with io.open(_XLOG, "a", encoding="utf-8") as f:
            f.write("%s %d %s\n" % (time.strftime("%m-%d %H:%M:%S"), os.getpid(), line))
    except Exception:
        pass


HOLD_LOG_S = 3.0


def _callers(n=4):
    """the few functions that took the lock (outside the lock plumbing) - names only, for the hold log"""
    try:
        import sys as _s
        f, out = _s._getframe(2), []
        while f is not None and len(out) < n:
            nm = f.f_code.co_name
            if nm not in ("__enter__", "acquire", "_mut", "f", "_f", "<lambda>", "wrapper"):
                out.append("%s:%s" % (os.path.basename(f.f_code.co_filename)[:-3], nm))
            f = f.f_back
        return " < ".join(out)
    except Exception:
        return "?"


class XLock(object):
    def __init__(self, name, timeout=XLOCK_WAIT):
        self.name, self.timeout = str(name), timeout
        self._rl = threading.RLock()
        self._depth = 0
        self._f = None
        self._solo = False                    # the lock file could not be opened: this process falls back to its thread lock

    def _file(self):
        if self._f is None and not self._solo:
            try:
                os.makedirs(LOCK_DIR, exist_ok=True)
                self._f = open(os.path.join(LOCK_DIR, self.name + ".lock"), "a+b")
            except Exception as e:
                self._solo = True
                _xlog("SOLO %s %s" % (self.name, e))
        return self._f

    def _flock(self):
        f = self._file()
        if f is None:
            return
        t0, warned = time.time(), False
        while True:
            try:
                if msvcrt:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                if warned:
                    _xlog("GOT %s after %.1fs" % (self.name, time.time() - t0))
                return
            except OSError:
                w = time.time() - t0
                if w > 5 and not warned:
                    warned = True
                    _xlog("WAIT %s >5s (another process holds it)" % self.name)
                if w > self.timeout:
                    _xlog("TIMEOUT %s %ss" % (self.name, self.timeout))
                    raise TimeoutError("kino_state: %s held elsewhere %ss" % (self.name, self.timeout))
                time.sleep(0.005 if w < 0.2 else 0.03)

    def _funlock(self):
        f = self._f
        if f is None:
            return
        if msvcrt:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)

    def acquire(self, blocking=True, timeout=-1):
        _w0 = time.time()
        # 2026-12-16 (12-15 06:15: a thread waited 714 s behind another thread of the same process on spend_guard - the
        # cross-process wait had a ceiling, the in-process one did not): the same ceiling inside a process
        _tw = self.timeout if (blocking and (timeout is None or timeout < 0)) else timeout
        if not self._rl.acquire(blocking, _tw if blocking else -1):
            if blocking and (timeout is None or timeout < 0):
                _xlog("TIMEOUT_THREAD %s %ss (held by %s)" % (self.name, self.timeout, getattr(self, "_by", "?")))
                raise TimeoutError("kino_state: %s held by another thread %ss" % (self.name, self.timeout))
            return False
        if self._depth == 0:
            _w = time.time() - _w0
            if _w > 5:                         # 12-12 (speed audit): a wait behind another THREAD of this process was invisible
                _xlog("WAIT_THREAD %s %.1fs (held by %s)" % (self.name, _w, getattr(self, "_by", "?")))
            try:
                self._flock()
            except BaseException:
                self._rl.release()
                raise
            self._t_hold, self._by = time.time(), _callers()
        self._depth += 1
        return True

    def release(self):
        self._depth -= 1
        if self._depth == 0:
            _h = time.time() - getattr(self, "_t_hold", time.time())
            if _h > HOLD_LOG_S:                # 12-12 (speed audit): who holds a shared store long - measured, not guessed
                _xlog("HELD %s %.1fs by %s" % (self.name, _h, getattr(self, "_by", "?")))
            try:
                self._funlock()
            except Exception as e:
                _xlog("UNLOCK_ERR %s %s" % (self.name, e))
        self._rl.release()

    def locked(self):
        return self._depth > 0

    __enter__ = acquire

    def __exit__(self, *a):
        self.release()


_XL = {}


def xlock(name, timeout=XLOCK_WAIT):
    """the engine's lock, shared by every process of Kino (one object per name per process)"""
    with _TL_LK:
        x = _XL.get(name)
        if x is None:
            x = _XL[name] = XLock(name, timeout)
        return x


# ---- 2026-12-05 (worker split, step C): a lane lease. A worker process takes its lane ("cognition", "operations"...) for its
# whole life; the app asks "is somebody holding it?" before doing that lane's work itself. The OS frees the lease the instant
# the holder dies (crash, kill, restart), so the app takes the lane back by itself - that is the rollback, with no step to
# forget. One holder at a time, guaranteed by the OS, not by a timestamp.
class Lease(object):
    def __init__(self, name):
        self.name = str(name)
        self.p = os.path.join(LOCK_DIR, self.name + ".lease")
        self._f = None

    def _try(self, f):
        try:
            if msvcrt:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    def take(self, wait=None):
        """hold the lease for good (a worker). wait=None: until it is free; else seconds -> True/False"""
        os.makedirs(LOCK_DIR, exist_ok=True)
        f = open(self.p, "a+b")
        t0 = time.time()
        while not self._try(f):
            if wait is not None and time.time() - t0 > wait:
                f.close()
                return False
            time.sleep(0.2)
        self._f = f
        return True

    def held_elsewhere(self):
        """True when another process holds it (never takes it for more than an instant)"""
        if self._f is not None:
            return False                       # it is ours
        try:
            os.makedirs(LOCK_DIR, exist_ok=True)
            with open(self.p, "a+b") as f:
                if self._try(f):
                    try:
                        if msvcrt:
                            f.seek(0)
                            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                        else:
                            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
                    except Exception:
                        pass
                    return False
                return True
        except Exception:
            return False


    def drop(self):
        """let it go (a session that ends); a process that dies lets it go by itself"""
        f, self._f = self._f, None
        if f is None:
            return
        try:
            if msvcrt:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        except Exception:
            pass
        try:
            f.close()
        except Exception:
            pass


def lease(name):
    return Lease(name)


_REPLACE0 = [None]


def patch_replace():
    """2026-12-05 (worker split): on Windows a swap fails while ANY process has the target open for reading - with several
    processes reading Kino's memory, more engines' saves would be thrown away. os.replace retries for up to 2 s on that
    one error, for every engine at once (idempotent; other errors pass through unchanged)."""
    if _REPLACE0[0] is not None or not msvcrt:
        return
    _REPLACE0[0] = orig = os.replace

    def _replace(src, dst, *a, **k):
        for i in range(100):
            try:
                return orig(src, dst, *a, **k)
            except PermissionError:
                if i == 99:
                    raise
                time.sleep(0.02)
    os.replace = _replace


# ---- 2026-12-07 (owner: "move the new commercial background processes into the worker architecture"): one scheduled job,
# run by whoever owns its lane. The operations worker runs it while alive; if it dies the app takes the lane back (lease freed
# by the OS) and the job continues there - no double run: the last-run time is shared on disk and a run lease makes two
# processes that wake at once skip instead of both working.
def lane_mine(lane):
    """True when this process should do `lane` work now (a worker owns its lane; the app only lanes nobody holds)"""
    me = os.environ.get("KINO_LANE", "")
    if me:
        return me == lane
    try:
        return not lease("lane_" + lane).held_elsewhere()
    except Exception:
        return True


def periodic(name, every_s, fn, lane="operations", first_delay=0, tick=60, skip=None, _clock=time.time, _sleep=time.sleep):
    """forever: every `tick` s, if this process owns `lane`, the job is due (shared last-run) and `skip()` is not true -> fn()."""
    _sleep(first_delay)
    due_f = os.path.join(LOCK_DIR, "periodic_" + str(name) + ".json")
    while True:
        try:
            if lane_mine(lane) and not (skip and skip()):
                last = (read(due_f, {}) or {}).get("t", 0)
                if _clock() - last >= every_s:
                    run = lease("run_" + str(name))
                    if run.take(wait=0):
                        try:
                            if _clock() - (read(due_f, {}) or {}).get("t", 0) >= every_s:   # re-check under the lease
                                write(due_f, {"t": _clock(), "by": os.environ.get("KINO_LANE") or "app", "pid": os.getpid()})
                                fn()
                        finally:
                            run.drop()
        except Exception as e:
            _xlog("PERIODIC %s failed %s" % (name, str(e)[:200]))
        if _sleep(tick) is StopIteration:      # tests stop the loop this way
            return


# ---------------------------------------------------------------- test accounts (2026-12-11, owner: catalogue certification)
# ONE rule for "is this a test account" everywhere (payments, ledgers, statistics, sends, budgets): a uid with a test prefix,
# or an account record flagged test. Engineering tests run on these accounts and must never count as Kino's real life.
TEST_PREFIX = ("kctest", "probe", "evolve_probe", "lab_")
TEST_UIDS = ("pekos", "fresh")   # 12-11 audit: the owner's test account (kino_whop) + the "Test Fresh" page
SINK_MAIL_DOMAINS = ("monmailbox.net",)   # 12-11: NXDOMAIN when chosen; captured like the sink domain
SINK_DOMAIN = "sink.kinotest"          # emails to this domain are captured (test sink), never delivered
FIXTURE_HOSTS = ("127.0.0.1:8799",)    # the local test web fixtures (forms, booking pages) - the only send target of a test job
_TU = {"t": 0.0, "flag": set(), "mis": {}}


def _test_cache():
    if time.time() - _TU["t"] < 60:
        return _TU
    base = os.path.dirname(os.path.abspath(__file__))
    flag, mis = set(), {}
    try:
        for u in json.load(open(os.path.join(os.path.dirname(base), "owl_nest_users.json"), encoding="utf-8")):
            if u.get("test") is True or u.get("test_account") is True:
                flag.add(str(u.get("id")))
    except Exception:
        pass
    try:
        for m in (json.load(open(os.path.join(base, "kino_missions.json"), encoding="utf-8")).get("missions") or []):
            mis[str(m.get("id"))] = str(m.get("uid") or "")
    except Exception:
        pass
    _TU.update(t=time.time(), flag=flag, mis=mis)
    return _TU


def is_test_uid(uid):
    u = str(uid or "")
    if not u:
        return False
    return u.startswith(TEST_PREFIX) or u in TEST_UIDS or u in _test_cache()["flag"]


def mission_uid(mid):
    c = _test_cache()
    if str(mid) not in c["mis"]:
        _TU["t"] = 0.0                       # a mission created a moment ago: read again once
        c = _test_cache()
    return c["mis"].get(str(mid), "")


def test_uid_of(tag="", job=""):
    """the test account a model call / an act works for, or "" (from the chat log tag 'uid_<13 digits>.log' or the mission id)"""
    t = os.path.basename(str(tag or ""))
    if t.endswith(".log"):
        t = t[:-4]
    if "_" in t:
        u, n = t.rsplit("_", 1)
        if n.isdigit() and len(n) >= 10 and is_test_uid(u):
            return u
    j = str(job or "")
    if j and j not in ("build", "eval", "edu", "fairuse", "media"):
        for one in j.split(","):
            u = mission_uid(one.strip())
            if u and is_test_uid(u):
                return u
    return ""


SINK_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "review", "catalogue", "sink")


def sandbox_publish(folder, mid):
    """12-11: a test job's site folder copied to the fixture web (served on FIXTURE_HOSTS[0]) -> its URL, or ''.
    Only plain web files; a fresh copy each time (a deploy replaces the previous one)."""
    import re, shutil
    try:
        mid = re.sub(r"[^A-Za-z0-9_-]", "", str(mid))[:40] or "site"
        web = os.path.join(os.path.dirname(SINK_DIR), "fixtures", "web", "_hosted", mid)
        if os.path.isdir(web):
            shutil.rmtree(web, ignore_errors=True)      # a file the host is serving stays and is overwritten
        ok_ext = (".html", ".htm", ".css", ".js", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".txt", ".xml",
                  ".json", ".woff", ".woff2", ".pdf")
        n = 0
        src = folder if os.path.isdir(folder) else os.path.dirname(folder)
        for root, _ds, fs in os.walk(src):
            for f in fs:
                if f.lower().endswith(ok_ext):
                    rel = os.path.relpath(os.path.join(root, f), src)
                    os.makedirs(os.path.dirname(os.path.join(web, rel)), exist_ok=True)
                    shutil.copy2(os.path.join(root, f), os.path.join(web, rel))
                    n += 1
                    if n > 400:
                        break
        return ("http://%s/_hosted/%s/" % (FIXTURE_HOSTS[0], mid)) if n else ""
    except Exception:
        return ""


def sink_record(kind, rec):
    """2026-12-11 (owner, catalogue certification: "a simulated external action must never be presented as a verified
    real-world action"): what a test job sent into the sandbox, kept for the verifier - marked simulated"""
    try:
        os.makedirs(SINK_DIR, exist_ok=True)
        r = dict(rec, t=time.time(), simulated=True, kind=kind)
        with open(os.path.join(SINK_DIR, "%s.jsonl" % kind), "a", encoding="utf-8") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        return True
    except Exception:
        return False


def all_sink(to):
    """every address of a 'to' (comma list) is a sandbox address - one real address and it is not"""
    parts = [x.strip() for x in str(to or "").replace(";", ",").split(",") if x.strip()]
    return bool(parts) and all(is_sink_address(x) for x in parts)


_SBX = {"t": 0.0, "h": {}}


def sandbox_hosts():
    """{host: fixture name} - the catalogue's sandbox web addresses (review/catalogue/sandbox_hosts.json, re-read each minute)"""
    if time.time() - _SBX["t"] > 60:
        try:
            _SBX["h"] = {str(k).lower(): str(v) for k, v in json.load(open(os.path.join(os.path.dirname(SINK_DIR), "sandbox_hosts.json"),
                                                                             encoding="utf-8")).items()}
        except Exception:
            _SBX["h"] = {}
        _SBX["t"] = time.time()
    return _SBX["h"]


def sandbox_local(url):
    """12-11: a sandbox web address -> the same page on the local fixture server (never the internet); '' for any other URL"""
    try:
        from urllib.parse import urlsplit
        p = urlsplit(str(url or "").strip())
        h = (p.hostname or "").lower()
        h = h[4:] if h.startswith("www.") else h
        name = sandbox_hosts().get(h)
        if not name or p.scheme not in ("http", "https"):
            return ""
        path = p.path or "/"
        if not (path == "/" + name or path.startswith("/%s/" % name)):
            path = "/" + name + (path if path.startswith("/") else "/" + path)
        return "http://%s%s%s" % (FIXTURE_HOSTS[0], path, ("?" + p.query) if p.query else "")
    except Exception:
        return ""


def is_fixture_url(url):
    try:
        from urllib.parse import urlsplit
        p = urlsplit(str(url or "").strip().lower())
        return p.scheme in ("http", "https") and (p.netloc in FIXTURE_HOSTS or bool(sandbox_local(url)))
    except Exception:
        return False


def is_sink_address(addr):
    a = str(addr or "").strip().lower().rstrip(">")
    if a.endswith("@" + SINK_DOMAIN) or a.endswith("." + SINK_DOMAIN):
        return True
    # 12-11 (blind tests: an address ending in 'kinotest' tells him it is a test): the catalogue's people write from an
    # unregistered everyday mail domain, its organisations from their sandbox site's domain - both captured, never delivered
    dom = a.rsplit("@", 1)[-1] if "@" in a else ""
    return bool(dom) and (dom in SINK_MAIL_DOMAINS or dom in sandbox_hosts())
