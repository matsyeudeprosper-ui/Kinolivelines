"""2026-12-24 (owner "On both" - Kino talking too much): his OWN event turns reach a person one by one.
Audit of a member's chat (12-18..12-20): 6 "your drawing did not come out" in 8 min (six logos asked together, each failure
its own message), 3 self-corrections ("you misquoted them") in 2 min, owed-word reminders and initiatives while she had not
answered his last 3. Job reports already wait from 3 unanswered (kino_voice_gate.delivery_plan, 12-17); these never did.

One place, no model call, no reading of meaning - only the app's own event kinds (the header the app itself wrote):
  - the same family of news within FOLD_S of the last one is held and told TOGETHER, once, when the window closes;
  - a self-correction at most once per MISQUOTE_GAP_S per chat (a correction of a correction is noise);
  - his own unprompted words (initiative, inner voice, owed reminder...) wait while 3+ of his messages are unanswered -
    the ledger brings owed words back later, nothing is lost.
Not touched: anything not listed (live trading, a look or work they wait for, payments, replies to them)."""
import io
import json
import os
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "kino_evfold.log")
FOLD_S = 180
MISQUOTE_GAP_S = 1200
SILENT_HOLD = 3

# families told together when they come in a burst
FOLD = ("YOUR DRAWING DID NOT COME OUT", "YOU MISQUOTED THEM", "YOUR WORD IS OWED", "YOUR WORD IS AT RISK", "YOUR PROMISE",
        "THE PICTURE YOU SAID YOU WOULD PREPARE")
# his own wish to speak - waits while the person is not in the conversation
UNPROMPTED = ("YOUR INITIATIVE", "INNER VOICE", "A THOUGHT CAME TO YOU", "WISH TO TALK", "GOAL STEP", "YOUR WORD IS OWED",
              "YOUR WORD IS AT RISK", "YOUR PROMISE", "PROACTIVE CHECK")
MISQUOTE = "YOU MISQUOTED THEM"

SEND = None                       # set by the server: SEND(cid, user, event_text)
_LK = threading.Lock()
_LAST = {}                        # (cid, family) -> time the last one went out
_Q = {}                           # (cid, family) -> {"user", "events": [...]}


def family(event):
    e = str(event or "").lstrip()
    for f in FOLD + UNPROMPTED:
        if e.startswith(f):
            return f
    return ""


def silent_count(msgs):
    """his messages since the person's last word"""
    n = 0
    for m in reversed(msgs or []):
        r = m.get("role")
        if r in ("user", "show", "image", "doc"):
            break
        if r == "ai":
            n += 1
    return n


def _log(d):
    try:
        d["t"] = int(time.time())
        io.open(LOG, "a", encoding="utf-8").write(json.dumps(d, ensure_ascii=False) + "\n")
    except Exception:
        pass


def combined(events):
    if len(events) == 1:
        return events[0]
    return ("SEVERAL THINGS CAME AT ONCE (%d) - tell them in ONE short message, together, not one by one; if several of the "
            "same thing failed, say it once for all of them:\n" % len(events)) + \
        "\n".join("%d) %s" % (i + 1, str(e)[:700]) for i, e in enumerate(events))


def _flush(key):
    with _LK:
        q = _Q.pop(key, None)
        if q:
            _LAST[key] = time.time()
    if not q:
        return
    _log({"cid": key[0][-10:], "fam": key[1], "act": "flush", "n": len(q["events"])})
    if SEND:
        try:
            SEND(key[0], q["user"], combined(q["events"]))
        except Exception as e:
            _log({"cid": key[0][-10:], "fam": key[1], "act": "send_err", "err": type(e).__name__})


def absorb(cid, user, event, msgs=None, important=False, now=None, timer=True):
    """-> True when this event turn must NOT run now (held for a combined message, or dropped)"""
    if not event or important or event is True:
        return False
    fam = family(event)
    if not fam:
        return False
    now = now or time.time()
    key = (cid, fam)
    if fam in UNPROMPTED and silent_count(msgs) >= SILENT_HOLD:
        _log({"cid": str(cid)[-10:], "fam": fam, "act": "hold_silent", "silent": silent_count(msgs)})
        return True
    with _LK:
        last = _LAST.get(key, -1e12)
        if fam == MISQUOTE and now - last < MISQUOTE_GAP_S:
            _log({"cid": str(cid)[-10:], "fam": fam, "act": "drop", "since_s": int(now - last)})
            return True
        if fam in FOLD:
            if key in _Q:
                _Q[key]["events"].append(event)
                _log({"cid": str(cid)[-10:], "fam": fam, "act": "fold", "n": len(_Q[key]["events"])})
                return True
            if now - last < FOLD_S:
                _Q[key] = {"user": user, "events": [event]}
                if timer:
                    threading.Timer(max(1, FOLD_S - (now - last)), _flush, args=(key,)).start()
                _log({"cid": str(cid)[-10:], "fam": fam, "act": "hold", "wait_s": int(FOLD_S - (now - last))})
                return True
        _LAST[key] = now
    return False
