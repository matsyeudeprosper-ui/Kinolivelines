"""2026-12-23 (owner: "introduce project-wide mandatory test isolation ... so no test can modify production data again").

When the program running is a test (its script is test_*.py, or KINO_TEST=1), every write, rename or delete of a file in
Kino's live data is refused (PermissionError) - the books and logs in live/robots, the other live stores, the backups,
the secrets and the Bridge repo - and so is any git command touching the Bridge or pushing. Temp folders are untouched,
so a test that sets its stores to tempfile paths runs as before; a test that forgets one fails loudly instead of
changing production.

Installed for every python on this machine by sitecustomize.py (site-packages) calling install(); the app itself is not
a test, so nothing changes for it. KINO_TESTGUARD=warn only logs (to the temp folder) instead of refusing."""
import os, sys, tempfile

LIVE = os.path.normcase(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")))
PROTECTED = [LIVE,
             os.path.normcase(os.path.abspath(r"C:\Projects\KinoLab-Bridge")),
             os.path.normcase(os.path.abspath(r"C:\ProgramData\kino_secret"))]
ALLOWED = [os.path.normcase(os.path.join(LIVE, "review")),          # the tests' own folder and reports
           ]
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
LOG = os.path.join(tempfile.gettempdir(), "kino_testguard.log")
_on = {"mode": None}


def is_test(argv=None):
    if os.environ.get("KINO_TEST") == "1":
        return True
    a = argv if argv is not None else (getattr(sys, "orig_argv", None) or sys.argv)
    for x in a[:4]:
        b = os.path.basename(str(x)).lower()
        if b.startswith("test_") and b.endswith(".py"):
            return True
    return False


def protected(path):
    try:
        p = os.path.normcase(os.path.abspath(os.fsdecode(path)))
    except Exception:
        return False
    if "__pycache__" in p:
        return False
    if any(p == a or p.startswith(a + os.sep) for a in ALLOWED):
        return False
    return any(p == r or p.startswith(r + os.sep) for r in PROTECTED)


def _writes(mode, flags):
    if isinstance(mode, str) and any(c in mode for c in "wax+"):
        return True
    return isinstance(flags, int) and bool(flags & WRITE_FLAGS)


def _deny(what):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (os.path.basename(str((getattr(sys, "orig_argv", None) or sys.argv)[-1])), what))
    except Exception:
        pass
    if _on["mode"] != "warn":
        raise PermissionError("kino_testguard: a test may not change live data (%s) - use a temp path" % what)


def _hook(event, args):
    try:
        if event == "open":
            path, mode, flags = (list(args) + [None, None, None])[:3]
            if isinstance(path, (str, bytes, os.PathLike)) and _writes(mode, flags) and protected(path):
                _deny("open %s %s" % (mode or flags, path))
        elif event in ("os.remove", "os.unlink", "os.rmdir", "shutil.rmtree", "os.truncate"):
            if args and protected(args[0]):
                _deny("%s %s" % (event, args[0]))
        elif event in ("os.rename", "os.replace"):
            if any(protected(a) for a in args[:2] if isinstance(a, (str, bytes, os.PathLike))):
                _deny("%s %s -> %s" % (event, args[0], args[1]))
        elif event == "subprocess.Popen":
            exe, argl = args[0], args[1]
            s = " ".join(str(x) for x in (argl if isinstance(argl, (list, tuple)) else [argl]))
            cwd = args[2] if len(args) > 2 else None
            if "git" in s.lower() and ("kinolab-bridge" in s.lower() or (cwd and protected(cwd) and "Bridge" in str(cwd))
                                       or " push" in s):
                _deny("git %s" % s[:160])
    except PermissionError:
        raise
    except Exception:
        pass


def install(force=False):
    """-> True when the guard is on for this process"""
    if _on["mode"] is not None:
        return True
    if not (force or is_test()):
        return False
    _on["mode"] = "warn" if os.environ.get("KINO_TESTGUARD") == "warn" else "block"
    sys.addaudithook(_hook)
    return True
