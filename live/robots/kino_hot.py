"""kino_hot.py (2026-12-23 night, owner pt 7: "Seven restarts in one day is excessive; investigate how commercial modules can
be safely updated with less interruption").

fresh(name) -> the module, reloaded first when its file changed on disk since it was loaded (one stat per call).

Only for LEAF commercial modules: they hold no lock object, thread or open connection that other modules keep a reference
to, so a reload cannot split one lock into two. Today: kino_form (the form hand), kino_route (the contact router), the
answer texts of kino_agenda are NOT here (kino_agenda holds the agenda lock). A module not in LEAF is returned as it is.
A reload that fails (a syntax error in a half-written file) keeps the old module and logs it - the app never stops on it.
"""
import importlib
import os
import sys
import threading

LEAF = ("kino_form", "kino_route")
_SEEN = {}
_LK = threading.Lock()


def fresh(name):
    m = sys.modules.get(name) or importlib.import_module(name)
    if name not in LEAF:
        return m
    try:
        t = os.path.getmtime(m.__file__)
    except Exception:
        return m
    with _LK:
        if name not in _SEEN:
            _SEEN[name] = t
        elif t != _SEEN[name]:
            try:
                m = importlib.reload(m)
                _SEEN[name] = t
            except Exception as e:
                _SEEN[name] = t                  # not retried until the file changes again
                try:
                    open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "kino_hot.log"), "a",
                         encoding="utf-8").write("reload %s failed: %s\n" % (name, str(e)[:200]))
                except Exception:
                    pass
    return m
