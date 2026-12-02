"""kino_wisdom.py (2026-11-03, owner: "experience from many people"). What many people taught him, with nobody in it.

After many people, a person builds an intuition: "people who start out often do X", "most people want a short answer when
a trade is open". It comes from the same thing happening with DIFFERENT people - one person's story stays theirs.

Here: every time he settles a resolve in a quiet moment (kino_rumination), it is held against the resolves he settled with
OTHER people; when two people taught him the same kind of thing, a small pass writes it as one general lesson in plain
words - no names, no amounts, no details of anyone's life - checked against every member's name before it is kept. He reads
the few that bear on the talk at hand. Any field of life.
"""
import io, json, os, re, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
STORE = os.path.join(HERE, "kino_wisdom.json")
_LOCK = threading.Lock()

SYSTEM = """Two different people taught Kino something similar (below, each as a resolve he made with one of them). Write the GENERAL
lesson it shows about people - one plain line, no names, no amounts, no dates, nothing that could identify anyone - or
'' if the two are not really the same lesson. JSON only: {"lesson": "...", "about": "a few words: the kind of situation"}"""


def _stems(t):
    return set(w[:6] for w in re.findall(r"[a-zà-ÿ]{4,}", str(t).lower()))


def _load():
    try:
        return json.load(io.open(STORE, encoding="utf-8"))
    except Exception:
        return {"lessons": []}


def offer(W, person, resolve_text, names=(), log=None):
    """Private resolutions are not approved input to collective learning.

    A future independent review/consent boundary must supply generalized,
    permitted lessons. Name removal and shared vocabulary are not sufficient
    to anonymize a person's experiences. Keep legacy records for review.
    """
    return None


def block(talk_text):
    """Do not surface unreviewed historical collective lessons."""
    return ""
