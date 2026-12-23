# Installed as site-packages/sitecustomize.py (2026-12-23, owner: mandatory test isolation). Every python process runs
# this at start; it only acts when the program is a Kino test (test_*.py or KINO_TEST=1) - then kino_testguard refuses any
# change to live data. Source of truth: C:\Projects\KinoliveLines\live\robots\sitecustomize_kino.py
import os as _os, sys as _sys
try:
    _a = getattr(_sys, "orig_argv", None) or _sys.argv or []
    if _os.environ.get("KINO_TEST") == "1" or any(_os.path.basename(str(_x)).lower().startswith("test_")
                                                   and str(_x).lower().endswith(".py") for _x in _a[:4]):
        _sys.path.insert(0, r"C:\Projects\KinoliveLines\live\robots")
        import kino_testguard as _kg
        _kg.install(force=True)
        _sys.path.remove(r"C:\Projects\KinoliveLines\live\robots")
except Exception as _e:                     # a broken guard must be visible, never silently off
    _sys.stderr.write("kino_testguard not installed: %s\n" % _e)
