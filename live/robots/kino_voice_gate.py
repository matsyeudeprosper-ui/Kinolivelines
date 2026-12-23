"""kino_voice_gate - one voice: before Kino speaks ON HIS OWN, he looks at the conversation as it is NOW (2026-12-09).

Owner review 12-09, points 4 and 7. In a real conversation his own gold research landed in the middle of an emotional dream
talk and then again in the middle of an administrative document; a look came back after the talk had moved on; the same link
went out three times; corrections came in several separate bubbles; an important correction came after the member had already
sent the document. Every one of those messages came from a different path (desk report, look result, promise keeper, inner
voice, missed-message catch-up), and each path decided alone, with counters, and never re-read the chat as a whole.

This module is the one place where a message he did NOT write as a direct answer is weighed before it goes out:
  - it re-reads the CURRENT chat (what was said after the draft was written, his last messages, what is held back),
    the member's moment (kino_person read: mood, moment, register, what they reach for), his open jobs in this chat;
  - ONE cheap model call judges it like a person would: send now / rewrite it to fit the present (fold a correction in,
    speak to the present, not the past) / merge it with what else is waiting / hold it for a better moment (with a
    re-check time) / drop it as obsolete or already said. No regex, no word list: the meaning is the model's.
  - several drafts for the same chat within a short window settle into ONE message (debounce).
Spontaneity stays: his own news is not banned, it is timed and judged.

Safety, by structure (not by meaning) - owner 12-09: "an important message must never disappear because it was incorrectly
classified, merged or postponed":
  - critical (the server says so: a finished/paid job, an order, a payment, a turn with actions, a correction it marks as
    such) is never held or dropped - only sent, rewritten or merged; it waits at most the short critical window;
  - owed (a member is waiting for it - a look, work, a missed answer, every job report) is never dropped unless it is
    VERIFIED already said (contained in his recent messages); it is held at most OWED_HOLD_MAX_S per hold, at most
    OWED_MAX_HOLDS times / OWED_HOLD_SPAN_S in all, then it goes;
  - the model can mark "matters_now" (something they are about to use or do): such a draft is never held or dropped;
  - a merged or folded item is VERIFIED contained in the text that goes out (contained(): the item's facts - links,
    addresses, numbers - are all there, and the multilingual embedding finds the item in the text); an item that is not
    there is added to the message as written (sent, not lost); a critical/owed draft rewritten without its content goes as
    he wrote it;
  - any error, missing answer or unreadable answer = today's behaviour: the draft and every draft queued with it go out.
  - what waits survives a restart: the debounce queue, the report holds and their counters live in kino_voice_gate_state.json
    (recover_queued() hands queued drafts back at start); what is dropped is archived there 7 days (dropped()).
Cost: the model is skipped when the answer is plainly "send" (_trivial: nothing pending, nothing new from them since the
draft, a quiet chat, no repeated link/number, no emotional moment in the EXISTING kino_person read - no new read is made).
In shadow mode the judgement runs in the background: nothing waits for it.

Switch: kino_economy_config.json "voice_gate": absent/off = off (nothing changes, no call) | "shadow" = judged and logged,
sent as today | "on". Model: "voice_gate_models" (default ["haiku", "sonnet"]; engine_models["kino_voice_gate:decide"] also
works). Windows: "voice_gate_window_s" (default 20), "voice_gate_critical_window_s" (default 4). "voice_gate_skip_trivial"
(default true).
Log: kino_voice_gate.jsonl - kinds, numbers, hashed ids, never member text or his words.
"""
import hashlib
import io
import json
import os
import re
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "kino_economy_config.json")
LOG = os.path.join(HERE, "kino_voice_gate.jsonl")
MISSIONS = os.path.join(HERE, "kino_missions.json")
STATE = os.path.join(HERE, "kino_voice_gate_state.json")   # queued drafts + holds + dropped archive (his words: private, like chats)

ACTIONS = ("send", "rewrite", "merge", "hold", "drop")
REASONS = ("fits", "stale", "emotional_moment", "busy_with_task", "conversation_ended", "redundant", "superseded",
           "not_worth_it", "better_later", "correction", "merged", "other")
OWED_HOLD_MAX_S = 300
OWED_MAX_HOLDS = 2                 # an owed item held twice already goes on the third look
OWED_HOLD_SPAN_S = 1800            # ... or once it has been waiting 30 min since its first hold
OWN_MAX_HOLDS = 6                  # an own idea held this many times is let go (archived)
HOLD_MIN_S, HOLD_MAX_S, HOLD_DEFAULT_S = 60, 6 * 3600, 1200
MAX_HOLD_AGE_S = 6 * 3600          # an own idea held longer than this is obsolete
OPEN_MISSION = ("open", "new", "running", "doing", "waiting", "accepted", "planned", "paused", "stuck", "quoted")
CONTAIN_BAR = 0.75                 # bge-m3, 12-09 calibration: carried 0.86-0.94, not carried 0.46-0.58
RECENT_S = 900                     # a chat where someone spoke in the last 15 min is never "trivially send"
EMO_VALENCE, EMO_WEIGHT = -0.35, 0.5
DROPPED_KEEP, DROPPED_AGE_S = 60, 7 * 86400
HELD_EV = "YOUR FINDINGS WAITING"  # the server's event constant for held findings coming back

# clock + sleep are module attributes so a test can drive them; time.time itself is never patched
_now = time.time
_sleep = time.sleep

_LK = threading.RLock()
_SLK = threading.Lock()            # the state file
_Q = {}          # cid -> drafts settling together [{qid, seq, text, origin, t, arr, critical, owed}]
_SEQ = [0]
_SAID = {}       # cid -> [(t, text)] what this gate let out (the chat file may not show it yet)


def _spawn(fn, *a, **k):
    """shadow judgements run off the speaking path (a test replaces this with a direct call)"""
    threading.Thread(target=fn, args=a, kwargs=k, daemon=True).start()


# ------------------------------------------------------------------ config
def _cfg():
    try:
        return json.load(io.open(CONFIG, encoding="utf-8")) or {}
    except Exception:
        return {}


def mode():
    """"on" / "shadow" / None (off)"""
    v = _cfg().get("voice_gate")
    if v is True:
        return "on"
    v = str(v or "").strip().lower()
    return v if v in ("on", "shadow") else None


def _num(key, default):
    try:
        return float(_cfg().get(key, default))
    except Exception:
        return float(default)


def _skip_on():
    return _cfg().get("voice_gate_skip_trivial", True) is not False


def models():
    m = _cfg().get("voice_gate_models")
    if isinstance(m, (list, tuple)) and m:
        return tuple(str(x) for x in m)
    return ("haiku", "sonnet")


# ------------------------------------------------------------------ state that survives a restart
def _state_load():
    try:
        d = json.load(io.open(STATE, encoding="utf-8"))
    except Exception:
        d = {}
    if not isinstance(d, dict):
        d = {}
    for k in ("queue", "holds"):
        if not isinstance(d.get(k), dict):
            d[k] = {}
    if not isinstance(d.get("dropped"), list):
        d["dropped"] = []
    return d


def _state_mut(f):
    with _SLK:
        d = _state_load()
        r = f(d)
        tmp = "%s.%d.tmp" % (STATE, threading.get_ident())
        for i in range(4):
            try:
                with io.open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(d, fh, ensure_ascii=False)
                os.replace(tmp, STATE)
                break
            except Exception:
                time.sleep(0.05 * (i + 1))
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass
        return r


def _q_put(cid, uid, item):
    def f(d):
        d["queue"][item["qid"]] = {"cid": cid, "uid": uid, "text": item["text"], "origin": item["origin"][:400],
                                   "t": item["t"], "critical": item["critical"], "owed": item["owed"], "at": _now()}
    _state_mut(f)


def _q_done(qids):
    qids = [q for q in qids if q]
    if qids:
        _state_mut(lambda d: [d["queue"].pop(q, None) for q in qids])


def recover_queued():
    """call ONCE at server start: drafts that were settling when the process stopped -> [{cid, uid, text, origin, t,
    critical, owed}] (taken out of the state; the server puts them in chat["held"] with held_entry())"""
    def f(d):
        L = list(d["queue"].values())
        d["queue"] = {}
        return L
    try:
        return _state_mut(f)
    except Exception:
        return []


def held_entry(item, now=None):
    """the chat["held"] entry for a draft that must wait (same shape as the server's _held_add, plus critical)"""
    crit = bool(item.get("critical"))
    return {"t": float(now or _now()), "ev": str(item.get("origin") or "")[:160], "say": str(item.get("text") or ""),
            "owed": bool(item.get("owed")) or crit, "critical": crit}


def _hk(cid, key):
    return "%s|%s" % (cid, key)


def _hold_rec(cid, key):
    if not key:
        return {}
    try:
        return _state_load()["holds"].get(_hk(cid, key)) or {}
    except Exception:
        return {}


def _hold_note(cid, key, until, now):
    if not key:
        return

    def f(d):
        H = d["holds"]
        for k in [k for k, v in H.items() if now - float((v or {}).get("first") or 0) > 2 * 86400]:
            H.pop(k, None)
        r = H.get(_hk(cid, key)) or {"n": 0, "first": now}
        r.update(n=int(r.get("n") or 0) + 1, until=until)
        H[_hk(cid, key)] = r
    _state_mut(f)


def held_until(cid, key, now=None):
    """True while a held job report should not be judged again (it goes back to its outbox meanwhile) - survives a restart"""
    u = float(_hold_rec(cid, str(key)).get("until") or 0)
    return bool(u and (now or _now()) < u)


def _archive_drop(cid, uid, origin, text, reason, now):
    def f(d):
        L = [x for x in d["dropped"] if now - float(x.get("t") or 0) < DROPPED_AGE_S]
        L.append({"t": now, "cid": cid, "uid": uid, "origin": kind(origin), "reason": reason, "text": str(text or "")})
        d["dropped"] = L[-DROPPED_KEEP:]
    try:
        _state_mut(f)
    except Exception:
        pass


def dropped(cid=None):
    """what the gate let go in the last 7 days (to look back at, or to recover by hand)"""
    return [x for x in _state_load()["dropped"] if cid is None or x.get("cid") == cid]


# ------------------------------------------------------------------ small helpers
def _h(x):
    return hashlib.sha1(str(x or "").encode("utf-8")).hexdigest()[:12]


def kind(origin):
    """the head of our own event constant ("YOUR LOOK CAME BACK", "MISSION REPORT") - never what follows it"""
    s = str(origin or "").strip()
    for sep in (" - ", "(", ":", "\n", "."):
        s = s.split(sep)[0]
    return s.strip()[:40] or "?"


def _ts(m):
    try:
        t = float(m.get("t") or 0)
    except Exception:
        return 0.0
    return t / 1000.0 if t > 1e12 else t


MEMBER_ROLES = ("user", "show", "image", "doc", "file")


def _line(m, now, composed_at):
    r = m.get("role")
    who = "THEM" if r in MEMBER_ROLES else "KINO"
    txt = " ".join(str(m.get("text") or "").split())
    if r in ("image", "show"):
        txt = "[a picture]" + ((" " + txt) if txt else "")
    elif r in ("doc", "file"):
        txt = "[a document]" + ((" " + txt) if txt else "")
    if r == "ai" and m.get("mission"):
        who = "KINO (job report)"
    elif r == "ai" and m.get("event"):
        who = "KINO (on his own)"
    ago = max(0, int((now - _ts(m)) / 60))
    new = "  <- NEW since the draft was written" if composed_at and _ts(m) > composed_at else ""
    return "[%s min ago] %s: %s%s" % (ago, who, txt[:500], new)


def _transcript(M, now, composed_at, n=16):
    L = [m for m in M if m.get("role") in MEMBER_ROLES + ("ai",) and (m.get("text") or m.get("role") in ("image", "doc", "file"))]
    return "\n".join(_line(m, now, composed_at) for m in L[-n:]) or "(nothing yet)"


def _answered_latest(M, said=()):
    """their newest message already has a message of his after it (structure only)"""
    lu = max([_ts(m) for m in M if m.get("role") in MEMBER_ROLES] or [0])
    if not lu:
        return True
    return any(m.get("role") == "ai" and str(m.get("text") or "").strip() and _ts(m) > lu for m in M) or \
        any(t > lu for t, _ in said)


def _read_of(uid, cid):
    """the member read kino_person ALREADY holds (made by kino_read on their messages) - no new call"""
    try:
        import kino_person as KP
        return ((KP._load_ro().get(uid) or {}).get("read") or {}).get(cid) or {}
    except Exception:
        return {}


def _missions_of(cid):
    try:
        d = json.load(io.open(MISSIONS, encoding="utf-8"))
    except Exception:
        return []
    L = d if isinstance(d, list) else (d.get("missions") if isinstance(d, dict) and isinstance(d.get("missions"), list)
                                       else list(d.values()) if isinstance(d, dict) else [])
    out = []
    for m in L:
        if isinstance(m, dict) and m.get("cid") == cid and str(m.get("status") or "").lower() in OPEN_MISSION:
            out.append({"title": m.get("title") or m.get("what"), "stage": m.get("stage"), "status": m.get("status")})
    return out[-6:]


def _moment_text(r):
    keys = ("moment", "register", "mood", "valence", "energy", "engaged", "reaching_for", "on_his_mind", "calls", "nature")
    return "; ".join("%s: %s" % (k, " ".join(str(r.get(k)).split())[:160]) for k in keys if r.get(k) not in (None, "", [])) or "(no read)"


def _said_recent(cid, M, now):
    lt = max([_ts(m) for m in M if m.get("role") == "ai"] or [0])
    with _LK:
        S = [(t, x) for t, x in _SAID.get(cid, []) if now - t < 3600]
        _SAID[cid] = S
    return [(t, x) for t, x in S if t > lt]


def note_said(cid, text, now=None):
    """the server (or this gate) records a message that just went out on this chat"""
    if not text:
        return
    with _LK:
        _SAID.setdefault(cid, []).append(((now or _now()), str(text)[:600]))
        _SAID[cid] = _SAID[cid][-12:]


# ------------------------------------------------------------------ is it really in there? (structure + embedding, no word list)
# The facts a message hands over - links, e-mail addresses, numbers (prices, times, dates, amounts) - are shapes, not meaning:
# they must survive a rewrite character for character. Whether the rest of the item is carried is the multilingual
# embedding's call (kino_recall.similar). When the embedding does not answer, nothing is assumed carried.
_FACT_RX = re.compile(r"https?://[^\s<>\"]+|[\w.+-]+@[\w-]+\.[\w.-]+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}(?:/[^\s<>\"]*)?|\d+",
                      re.I)


def _facts(s):
    out = set()
    for x in _FACT_RX.findall(str(s or "")):
        x = x.rstrip(".,;:!?)]}'\"").lower()
        for pre in ("https://", "http://", "www."):    # one link, however it is written
            if x.startswith(pre):
                x = x[len(pre):]
        x = x.rstrip("/")
        if x.isdigit():
            x = x.lstrip("0") or "0"
        if x:
            out.add(x)
    return out


def _norm(s):
    return " ".join(str(s or "").lower().split())


def _parts(text):
    P = []
    for ln in str(text or "").split("\n"):
        ln = ln.strip()
        if not ln:
            continue
        P.append(ln)
        S = [x.strip() for x in re.split(r"(?<=[.!?])\s+", ln) if x.strip()]
        if len(S) > 1:
            P += S + [S[i] + " " + S[i + 1] for i in range(len(S) - 1)]
    return P[:60]


def _similar(a, B, timeout=4.0):
    import kino_recall as KR
    return KR.similar(a, B, timeout=timeout)


def contained(item, text, timeout=4.0):
    """is what `item` hands over still in `text`? True / False (False when it cannot be verified)"""
    return bool(contained3(item, text, timeout))


def contained3(item, text, timeout=4.0):
    """2026-12-23 (watch: a merged note went out with the old draft glued under it - the same blocker said twice - because
    bge-m3 timed out at that second and "cannot verify" read as "not carried"): True / False / None = the meaning model did
    not answer, even after one longer retry. Callers that would otherwise say a thing twice treat None on its own."""
    a, b = _norm(item), _norm(text)
    if not a:
        return True
    if not b:
        return False
    if a in b:
        return True
    fa = _facts(item)
    if fa and not fa <= _facts(text):
        return False
    sim = None
    try:
        import kino_recall as _KRu                        # 12-23 night: an outgoing message's check goes before background work
        _KRu.URGENT.on = True
    except Exception:
        _KRu = None
    try:
        for t in (timeout, max(float(timeout or 0), 10.0)):   # one longer retry: the backend is often just busy
            try:
                sim = _similar(str(item), [str(text)] + _parts(text), t)
            except Exception:
                sim = None
            if sim:
                break
    finally:
        if _KRu is not None:
            _KRu.URGENT.on = False
    if not sim:
        return None
    try:
        return max(float(x) for x in sim) >= CONTAIN_BAR
    except Exception:
        return None


SUPERSEDE_BAR = 0.80               # 12-16: same deliverable (old card vs newer full card) 0.83-0.95; other deliverable, same shop 0.73;
                                   # unrelated 0.49-0.61 - and the model must have said drop too


def _superseded(draft, M, composed_at, now, span=6 * 3600):
    """2026-12-16 (owner ONE KINO V2 point 7, florist test: his chat handed over the finished Google listing with her real
    address and hours; 10 min later the job's own older version - placeholders, asking for the same facts - went out too.
    The gate judged it "redundant" but could not let it go: its old facts (a postcode, a link written another way) were
    not in the newer text, because the newer text had replaced them). Structural test, no words: one of HIS messages
    written AFTER this draft was composed, as a whole, is the same thing by meaning (multilingual embedding)."""
    try:
        t0 = float(composed_at or 0)
    except Exception:
        t0 = 0.0
    if not t0:
        return False
    newer = [str(m.get("text") or "") for m in M if m.get("role") == "ai" and str(m.get("text") or "").strip()
             and t0 < _ts(m) and now - _ts(m) < span][-6:]
    if not newer:
        return False
    try:
        sim = _similar(str(draft), newer, 6.0)
        return bool(sim) and max(float(x) for x in sim) >= SUPERSEDE_BAR
    except Exception:
        return False


def _his_recent(M, said, now, span=6 * 3600, n=10):
    L = [str(m.get("text") or "") for m in M if m.get("role") == "ai" and str(m.get("text") or "").strip()
         and now - _ts(m) < span][-n:]
    return L + [x for _, x in said]


# ------------------------------------------------------------------ plainly "send": no model call
def _emotional(read, now):
    """the EXISTING read says this is a moment to tread softly (its own numbers and labels, not the member's words)"""
    if not read:
        return False
    try:
        if now - float(read.get("t") or 0) > 3 * 3600:
            return False
    except Exception:
        return False
    try:
        v = float(read.get("valence"))
    except Exception:
        v = 0.0
    try:
        w = float(read.get("weight"))
    except Exception:
        w = 0.0
    return v <= EMO_VALENCE or w >= EMO_WEIGHT or str(read.get("move") or "").strip() == "just_be_there" or \
        str(read.get("engaged") or "").strip().lower() == "intense"


def _trivial(draft, chat, said, pending, composed_at, read, critical, now):
    """why the answer is plainly "send" ("" = the model must look)"""
    if pending:
        return ""
    M = (chat or {}).get("msgs") or []
    ca = float(composed_at or now)
    if any(m.get("role") in MEMBER_ROLES and _ts(m) > ca for m in M):
        return ""                                       # they wrote after the draft: the moment may have changed
    if critical:
        return "critical_unchanged"                     # it must go, nothing changed, nothing to fold
    lu = max([_ts(m) for m in M if m.get("role") in MEMBER_ROLES] or [0])
    his = [m for m in M if m.get("role") == "ai" and str(m.get("text") or "").strip()]
    la = max([_ts(m) for m in his] + [t for t, _ in said] + [0])
    if now - la < RECENT_S or (lu and now - lu < RECENT_S):
        return ""                                       # a live exchange, or he just spoke: repeats and timing matter
    if sum(1 for m in his if _ts(m) > lu) + sum(1 for t, _ in said if t > lu) >= 2:
        return ""                                       # he is already ahead of them
    fd = {x for x in _facts(draft) if len(x) >= 2}
    if fd and fd & _facts(" ".join(_his_recent(M, said, now))):
        return ""                                       # the same link / number went out lately: maybe a repeat
    if lu and now - lu < 3 * 3600 and _emotional(read, now):
        return ""
    return "quiet"


# ------------------------------------------------------------------ the judgement
SYSTEM = """You are Kino's social judgement in the moment before he sends a message he was NOT asked for right now: his own
news, a job report, a result coming back from a search, a promise he is keeping, a thought that came back, a correction of
something he said, an answer to a message he had missed. Kino is one person: everything he says to this member must sound
like one coherent friend who follows the conversation, not several processes talking over each other.

Look at the conversation AS IT IS NOW (messages marked NEW were written after the draft), at the member's moment, at what
Kino already said, and at the other drafts waiting to go out. Then decide, like a thoughtful friend would:
- "send": the draft fits this moment as it is.
- "rewrite": the content is still worth saying but the draft no longer fits (the talk moved on, it answers something
  already settled, it repeats part of what he said, it reads like an old message): write it again for THIS moment - speak
  to the present, keep only what is new and useful, fold a correction in naturally (no "correction:" headline, no list of
  his own mistakes).
- "merge": other drafts are waiting (listed as PENDING): write ONE message that carries what is still worth saying from the
  draft and from the pending items you name in "fold".
- "hold": worth saying, but not now (they are in an emotional moment and this is not about it, they are busy with a
  practical task this would interrupt, the talk just ended, he has already sent several messages in a row): say when to
  look again, in minutes.
- "drop": no longer worth saying: obsolete (events overtook it), redundant (already said, or the member already has it),
  superseded by something newer, or simply not worth their attention.

Rules of judgement:
- His own interests and work are welcome in a conversation when there is room for them - not while the member is
  processing something emotional, not in the middle of a task the member is doing with him, unless it is about it.
- A correction or a fact that matters for something the member is about to use, send or do goes out NOW (set
  "matters_now": true) - merged and natural, never held, never dropped.
- If the member is waiting for this (an answer they asked for), do not hold it long and do not drop it unless the
  conversation shows they no longer need it.
- When you carry a pending item, keep its facts exactly (links, addresses, prices, times, numbers).
- Never add facts, promises, numbers or links that are not in the draft or the pending items. Keep Kino's own voice,
  his language (the member's language), his warmth, his length - usually shorter. No meta talk about drafts or timing.
Answer ONE JSON object only:
{"action": "send|rewrite|merge|hold|drop", "text": "the message to send for rewrite/merge, else empty",
 "fold": ["ids of PENDING items carried by your message"], "hold_min": minutes before looking again (for hold),
 "reason": "fits|stale|emotional_moment|busy_with_task|conversation_ended|redundant|superseded|not_worth_it|better_later|correction|merged|other",
 "matters_now": true|false}"""


def _prompt(draft, origin, composed_at, chat, read, missions, pending, critical, owed, said, now):
    M = chat.get("msgs") or []
    P = ["WHY HE WANTS TO SPEAK (%s): %s" % (kind(origin), " ".join(str(origin or "").split())[:700]),
         "THE DRAFT (written %d min ago%s%s):\n<<<\n%s\n>>>" % (
             max(0, int((now - float(composed_at or now)) / 60)), ", the member is waiting for it" if owed else "",
             ", it carries something that must reach them" if critical else "", str(draft or "")[:2500]),
         "THE MEMBER'S MOMENT (his intuition's read, may be wrong): " + _moment_text(read or {}),
         "THE CONVERSATION (UTC, oldest first):\n" + _transcript(M, now, composed_at)]
    if said:
        P.append("ALSO JUST SENT BY HIM (not shown above yet):\n" + "\n".join("- " + " ".join(x.split())[:400] for _, x in said))
    if missions:
        P.append("HIS OPEN JOBS IN THIS CHAT: " + "; ".join("%s (%s)" % (m.get("title"), m.get("stage") or m.get("status")) for m in missions))
    if pending:
        P.append("PENDING (other drafts waiting to go out to this member):\n" + "\n".join(
            "- %s [%s%s, %d min old]: %s" % (p["id"], kind(p.get("origin")), ", must reach them" if (p.get("critical") or p.get("owed")) else "",
                                             max(0, int((now - float(p.get("t") or now)) / 60)), " ".join(str(p.get("text") or "").split())[:600])
            for p in pending))
    try:
        lu = max([_ts(m) for m in M if m.get("role") in MEMBER_ROLES] or [0])
        P.append("THEIR LAST MESSAGE: %s min ago. HIS MESSAGES SINCE THEN: %d." % (
            int((now - lu) / 60) if lu else "-", sum(1 for m in M if m.get("role") == "ai" and _ts(m) > lu) + len(said)))
    except Exception:
        pass
    P.append("JSON only.")
    return "\n\n".join(P)


def _log(rec):
    try:
        with io.open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _default_hold_key(origin, composed_at, chat):
    if str(origin or "").startswith(HELD_EV):          # held findings coming back: the oldest held entry names the wait
        T = [float(h.get("t") or 0) for h in (chat or {}).get("held") or [] if str(h.get("say") or "").strip()]
        if T:
            return "held:%d" % int(min(T))
    return "%s:%d" % (kind(origin), int(float(composed_at or 0)))


def decide(W, uid, cid, draft, origin, composed_at, chat, critical=False, owed=False, pending=None, read=None,
           missions=None, log=None, timeout=25, gate_mode=None, hold_key=None):
    """one judgement, no waiting. pending: [{"id", "text", "origin", "t", "critical", "owed", "queued"}] - other drafts that
    may be folded ("queued" = a draft of the debounce queue, which is otherwise not in any store).
    -> {"action", "text", "fold": [ids verified carried], "recheck_s", "reason", "matters_now", "fallback", "model_action",
        "skip", "appended", "contain_fail", "verified", "refused"}"""
    now = _now()
    t0 = time.perf_counter()
    gm = gate_mode or mode()
    pending = [dict(p, id=str(p.get("id"))) for p in (pending or []) if str(p.get("text") or "").strip()]
    chat = chat or {}
    M = chat.get("msgs") or []
    said = _said_recent(cid, M, now)
    if read is None:
        read = _read_of(uid, cid)
    bundle_critical = bool(critical) or any(p.get("critical") for p in pending)
    out = {"action": "send", "text": str(draft or ""), "fold": [], "recheck_s": 0, "reason": "fits", "matters_now": False,
           "fallback": False, "model_action": None, "skip": None, "appended": 0, "contain_fail": 0, "verified": None}
    err = None
    j = None
    fold = []
    triv = _trivial(draft, chat, said, pending, composed_at, read, critical, now) if _skip_on() else ""
    if triv:
        out["skip"] = triv
    else:
        if missions is None:
            missions = _missions_of(cid)
        try:
            j = W.ask_json(SYSTEM, _prompt(draft, origin, composed_at, chat, read, missions, pending, critical, owed, said, now),
                           models=models(), timeout=timeout, log=log)
        except Exception as e:
            err = type(e).__name__
    if triv:
        pass
    elif not isinstance(j, dict) or str(j.get("action") or "").strip().lower() not in ACTIONS:
        # today's behaviour: the draft goes, and so does every queued draft (each would have gone) and every one owed
        out.update(fallback=True, err=err or ("no_answer" if j is None else "bad_answer"))
    else:
        a = str(j.get("action")).strip().lower()
        out["model_action"] = a
        txt = str(j.get("text") or "").strip()
        ids = {p["id"] for p in pending}
        fold = [str(x) for x in (j.get("fold") or []) if str(x) in ids] if isinstance(j.get("fold"), list) else []
        reason = str(j.get("reason") or "").strip().lower()
        out["reason"] = reason if reason in REASONS else "other"
        out["matters_now"] = j.get("matters_now") is True or str(j.get("matters_now")).lower() == "true"
        try:
            hm = float(j.get("hold_min") or 0)
        except Exception:
            hm = 0.0
        if a in ("rewrite", "merge") and not txt:
            a, fold = "send", []                       # nothing usable written: the draft as it is
        if a == "merge" and not fold:
            a = "rewrite"
        if a in ("hold", "drop") and (bundle_critical or out["matters_now"]):
            out["refused"] = a                         # it must reach them: it goes now, as he wrote it
            a, txt, fold = "send", "", []
        if a == "drop" and owed:                       # owed: let go only when it is VERIFIED already in what he said
            his = _his_recent(M, said, now)
            if _answered_latest(M, said) and his and contained(draft, "\n".join(his)):
                out["verified"] = "redundant"
            elif _superseded(draft, M, composed_at, now):
                out["verified"] = "superseded"
            else:
                out["refused"] = "drop"
                a = "send"
        hk = hold_key or _default_hold_key(origin, composed_at, chat)
        if a == "hold":
            hr = _hold_rec(cid, hk)
            n, first = int(hr.get("n") or 0), float(hr.get("first") or now)
            if owed and (n >= OWED_MAX_HOLDS or now - first >= OWED_HOLD_SPAN_S):
                out["refused"] = "hold_cap"            # it has waited enough: it goes now
                a = "send"
            elif not owed and (now - float(composed_at or now) > MAX_HOLD_AGE_S or n >= OWN_MAX_HOLDS):
                a, out["reason"] = "drop", "stale"
        if a == "drop" and gm == "on":
            _archive_drop(cid, uid, origin, draft, out["reason"], now)   # let go, but kept 7 days (dropped())
        if a == "drop" and any((p.get("critical") or p.get("owed")) and p.get("queued") for p in pending):
            a, txt, fold = "rewrite", "", []           # the draft goes away, what is owed with it does not (added below)
        if a == "hold":
            rs = hm * 60 if hm > 0 else HOLD_DEFAULT_S
            rs = max(HOLD_MIN_S, min(HOLD_MAX_S, rs))
            if owed:
                rs = min(rs, OWED_HOLD_MAX_S)
            out["recheck_s"] = int(rs)
            if gm == "on":
                _hold_note(cid, hk, now + rs, now)
        out["action"] = a
        if a in ("rewrite", "merge"):
            out["text"] = txt
        elif a == "send":
            out["text"] = str(draft or "")
        else:
            out["text"] = ""
        _cv = contained3(draft, txt) if a in ("rewrite", "merge") and txt and (critical or owed or out["matters_now"]) else True
        if not _cv:
            out["contain_fail"] += 1                   # what had to reach them is not in the new words
            if a == "rewrite" or _cv is None:          # unverifiable: the draft as written, never new words + the draft
                out["unverified"] = (_cv is None) or None
                out["action"], out["text"], out["kept_draft"] = "send", str(draft or ""), True
            else:
                out["text"] = (txt + "\n\n" + str(draft or "")).strip()
                out["appended"] += 1
    a = out["action"]
    if a in ("send", "rewrite", "merge"):              # every pending item is either verified in the text, added, or left
        carried = []                                   # where it is (held entry / caller re-holds a queued one)
        mf = set(fold) if a in ("rewrite", "merge") else set()
        text = out["text"]
        for p in pending:
            must = p.get("critical") or p.get("owed") or (out["fallback"] and p.get("queued"))
            if p["id"] in mf:
                if contained(p["text"], text):
                    carried.append(p["id"])
                    continue
                out["contain_fail"] += 1
            elif not must:
                if text.strip() and contained(p["text"], text):
                    carried.append(p["id"])            # said anyway: a held one is cleared, a queued one not held again
                continue
            elif text.strip() and contained(p["text"], text):
                carried.append(p["id"])                # already in there (a gathered message): not said twice
                continue
            text = (text + "\n\n" + str(p["text"])).strip()
            out["appended"] += 1
            carried.append(p["id"])
        out["text"], out["fold"] = text, carried
        if out["action"] == "send" and text != str(draft or ""):
            out["action"] = "merge"                    # callers post the gate's words only for rewrite/merge: added items reach them
    else:
        out["fold"] = []
    rec = {"t": int(now), "mode": gm, "cid": _h(cid), "uid": _h(uid), "origin": kind(origin),
           "critical": bool(critical), "owed": bool(owed), "age_s": int(max(0, now - float(composed_at or now))),
           "after_n": sum(1 for m in M if m.get("role") in MEMBER_ROLES and composed_at and _ts(m) > float(composed_at)),
           "pending_n": len(pending), "model_action": out.get("model_action"), "action": out["action"],
           "reason": out["reason"], "matters_now": out["matters_now"], "recheck_s": out["recheck_s"],
           "fold_n": len(out["fold"]), "refused": out.get("refused"), "fallback": out["fallback"], "err": out.get("err"),
           "skip": out["skip"], "appended": out["appended"], "contain_fail": out["contain_fail"], "unverified": out.get("unverified"), "verified": out["verified"],
           "len_draft": len(str(draft or "")), "len_text": len(out["text"]), "ms": int((time.perf_counter() - t0) * 1000)}
    _log(rec)
    return out


# ------------------------------------------------------------------ debounce: drafts of one chat settle into one
def _settle(cid, item, window, crit_window, max_wait, step=0.05):
    """-> ("lead", [other drafts taken with it]) or ("folded", []) when a newer draft took this one"""
    with _LK:
        _SEQ[0] += 1
        item["seq"] = _SEQ[0]
        item["arr"] = _now()
        _Q.setdefault(cid, []).append(item)
    start = item["arr"]
    while True:
        with _LK:
            Q = _Q.get(cid, [])
            if not any(x is item for x in Q):
                return "folded", []
            newest = max(x["seq"] for x in Q)
            last_arr = max(x["arr"] for x in Q)
            now = _now()
            go = False
            if item.get("critical") and now - start >= crit_window:
                go = True                               # a critical draft never waits for the others
            elif newest == item["seq"] and now - last_arr >= window:
                go = True
            elif now - start >= max_wait:
                go = True                               # the newer one never came to take it
            if go:
                take = [x for x in Q]
                _Q[cid] = []
                return "lead", [x for x in take if x is not item]
        _sleep(step)


def _held_item(x):
    return {"text": x["text"], "origin": x["origin"], "t": x["t"], "critical": bool(x.get("critical")), "owed": bool(x.get("owed"))}


def before_speaking(W, uid, cid, draft, origin, composed_at, load_chat, critical=False, owed=False, read=None,
                    missions=None, log=None, timeout=25):
    """the server's event turn calls this with its finished words, just before posting them.
    load_chat() -> the chat as it is now (read again after the settle window).
    -> {"action": send|rewrite|merge|hold|drop|folded, "text", "recheck_s", "fold_held": [t of chat["held"] entries carried],
        "held_items": [{text, origin, t, critical, owed}] drafts that must wait in chat["held"] (ANY action - a queued draft
        the message did not carry; on hold the draft itself too), "held_texts" (= their texts, older callers), "mode"}"""
    m = mode()
    base = {"action": "send", "text": str(draft or ""), "recheck_s": 0, "fold_held": [], "held_texts": [], "held_items": [],
            "mode": m}
    if not m or not str(draft or "").strip():
        return base
    if m == "shadow":
        try:
            chat = load_chat() or {}
            _spawn(_shadow_decide, W, uid, cid, draft, origin, composed_at, chat, critical, owed, read, missions, log, timeout)
        except Exception as e:
            _log({"t": int(_now()), "mode": m, "cid": _h(cid), "origin": kind(origin), "action": "send", "fallback": True,
                  "err": type(e).__name__})
        return dict(base, would="pending")
    item = {"qid": "%s.%d.%d" % (_h(cid), int(_now() * 1000), threading.get_ident()), "text": str(draft),
            "origin": str(origin or ""), "t": float(composed_at or _now()), "critical": bool(critical), "owed": bool(owed)}
    others = []
    try:
        _q_put(cid, uid, item)                          # a restart while it settles does not lose it (recover_queued)
        window = _num("voice_gate_window_s", 20)
        crit_window = _num("voice_gate_critical_window_s", 4)
        role, others = _settle(cid, item, window, crit_window, max_wait=window * 3 + crit_window)
        if role == "folded":                            # the leader removes it from the state once it is decided
            _log({"t": int(_now()), "mode": "on", "cid": _h(cid), "uid": _h(uid), "origin": kind(origin), "action": "folded"})
            return dict(base, action="folded", text="")
        chat = load_chat() or {}
        pend = _held_pending(chat)
        qmap = {}
        for i, o in enumerate(others):
            qmap["q%d" % i] = o
            pend.append({"id": "q%d" % i, "text": o["text"], "origin": o["origin"], "t": o["t"],
                         "critical": o["critical"], "owed": o["owed"], "queued": True})
        d = decide(W, uid, cid, draft, origin, composed_at, chat, critical or any(o["critical"] for o in others),
                   owed or any(o["owed"] for o in others), pend, read, missions, log, timeout, gate_mode="on")
        held_t = {p["id"]: p["t"] for p in pend if p["id"].startswith("h")}
        out = dict(base, action=d["action"], text=d["text"], recheck_s=d["recheck_s"],
                   fold_held=[held_t[i] for i in d["fold"] if i in held_t], reason=d["reason"], fallback=d["fallback"])
        if d["action"] == "hold":                       # what was queued with it waits with it (never silently lost)
            wait = [item] + others
        else:                                           # a queued draft the message does not carry waits in chat["held"]
            wait = [o for k, o in qmap.items() if k not in d["fold"]]
        out["held_items"] = [_held_item(x) for x in wait]
        out["held_texts"] = [x["text"] for x in out["held_items"]]
        if d["action"] in ("send", "rewrite", "merge") and out["text"]:
            note_said(cid, out["text"])
        _q_done([item["qid"]] + [o.get("qid") for o in others])
        return out
    except Exception as e:
        _log({"t": int(_now()), "mode": m, "cid": _h(cid), "origin": kind(origin), "action": "send", "fallback": True,
              "err": type(e).__name__})
        try:                                            # today's behaviour: every draft taken with it goes too
            _q_done([item["qid"]] + [o.get("qid") for o in others])
        except Exception:
            pass
        txt = "\n\n".join([str(draft)] + [str(o["text"]) for o in others]).strip()
        return dict(base, action="merge" if others else "send", text=txt)   # merge: the caller posts all of them


def _shadow_decide(W, uid, cid, draft, origin, composed_at, chat, critical, owed, read, missions, log, timeout):
    try:
        decide(W, uid, cid, draft, origin, composed_at, chat, critical, owed, _held_pending(chat), read, missions,
               log, timeout, gate_mode="shadow")
    except Exception as e:
        _log({"t": int(_now()), "mode": "shadow", "cid": _h(cid), "origin": kind(origin), "action": "send", "fallback": True,
              "err": type(e).__name__})


def _held_pending(chat):
    """what the server's outbox holds back for this chat (chat["held"]) - as pending drafts the judgement may fold"""
    out = []
    for i, h in enumerate((chat or {}).get("held") or []):
        if str(h.get("say") or "").strip():
            out.append({"id": "h%d" % i, "text": h.get("say"), "origin": h.get("ev"), "t": float(h.get("t") or 0),
                        "critical": bool(h.get("critical")), "owed": bool(h.get("owed"))})
    return out


def uncarried_held(held, say, owed_only=True):
    """for a reply turn that clears chat["held"] once he speaks: the t of held entries (owed/critical ones by default) that
    his words do NOT carry - they should stay held instead of being cleared (verified with contained())"""
    out = []
    for h in held or []:
        if owed_only and not (h.get("owed") or h.get("critical")):
            continue
        if str(h.get("say") or "").strip() and not contained(h.get("say"), say):
            out.append(float(h.get("t") or 0))
    return out


def before_posting_report(W, uid, cid, key, draft, composed_at, chat, critical=False, pending=None, log=None, timeout=20):
    """a job report from the desk outbox (no event turn, raw words): judged on the spot, no waiting (the drain thread also
    delivers reminders). pending = other text-only reports for the same chat in this drain. A job report is always OWED (the
    member asked for the job): never dropped unless verified already said, held only briefly.
    -> {"action", "text", "fold": [keys verified carried], "recheck_s", "mode"}; hold also remembers held_until(cid, key)"""
    m = mode()
    base = {"action": "send", "text": str(draft or ""), "fold": [], "recheck_s": 0, "mode": m}
    if not m or not str(draft or "").strip():
        return base
    pend = [{"id": str(p.get("id")), "text": p.get("text"), "origin": "MISSION REPORT", "t": p.get("t"),
             "critical": False, "owed": False} for p in (pending or [])]
    why = "MISSION REPORT - a report from your work on a job in this chat"
    if m == "shadow":
        _spawn(_shadow_report, W, uid, cid, key, draft, why, composed_at, chat, critical, pend, log, timeout)
        return dict(base, would="pending")
    try:
        d = decide(W, uid, cid, draft, why, composed_at, chat, critical, True, pend, None, None, log, timeout,
                   gate_mode=m, hold_key=key)
        if d["action"] in ("send", "rewrite", "merge") and d["text"]:
            note_said(cid, d["text"])
        return dict(base, action=d["action"], text=d["text"], fold=d["fold"], recheck_s=d["recheck_s"])
    except Exception as e:
        _log({"t": int(_now()), "mode": m, "cid": _h(cid), "origin": "MISSION REPORT", "action": "send", "fallback": True,
              "err": type(e).__name__})
        return base


def _shadow_report(W, uid, cid, key, draft, why, composed_at, chat, critical, pend, log, timeout):
    try:
        decide(W, uid, cid, draft, why, composed_at, chat, critical, True, pend, None, None, log, timeout,
               gate_mode="shadow", hold_key=key)
    except Exception as e:
        _log({"t": int(_now()), "mode": "shadow", "cid": _h(cid), "origin": "MISSION REPORT", "action": "send",
              "fallback": True, "err": type(e).__name__})


# ------------------------------------------------------------------ 2026-12-12 COMMUNICATION PROGRAMME (owner + review of 81b69d26)
# One place decides HOW a job report reaches a person; the words and the judgement ("now", "later", what to say on their
# return) stay his. Software here only coordinates: what kind of report it is (facts), their hours and their own wishes
# (confirmed = they set it or told him; inferred = measured from when they use the app), and a safeguard against his "now"
# becoming a habit. No model call.
_JOB_OPEN = ("open", "working", "waiting", "watching")
NOW_PUSH_PER_DAY = 3               # his "now" rings their phone at most this often in 24 h; past it, it still lands, silently
REACH_KEYS = {"updates": ("all", "milestones", "finished"), "night_urgent": ("yes", "no")}


def report_class(q, m, now=None):
    """what a job report is, from facts only"""
    now = now or time.time()
    if q.get("give") or q.get("ref") or q.get("status") in ("done", "stuck", "cancelled"):
        return "deliverable"           # the work itself, its end, money - never withheld
    if q.get("now"):
        return "urgent"                # his judgement: it must reach them now
    _by = float((m or {}).get("by") or 0)
    if _by and _by - now < 3 * 3600 and (m or {}).get("status") in _JOB_OPEN:
        return "time"                  # a time he gave them is near or passed
    if q.get("status") == "waiting" or q.get("cards"):
        return "needs_them"            # a question, a choice - it waits on them
    if q.get("covers"):
        return "owed"                  # his message bringing owed words together
    return "ordinary"


def delivery_plan(q, m, quiet=False, busy=False, unseen=False, updates="all", night_urgent=None, morning_in_s=0,
                  now_count=0, now=None, silent=0, repeat_give=False):
    """-> {"act": "go" | "wait" | "owe", "push": bool, "cls", "why"}
    go = lands in their chat now; wait = stays in the outbox (a question waits for their morning);
    owe = ordinary progress becomes words owed on the job, told together when they are back (kino_missions.hold_at_delivery).
    Unrelated pacing never blocks what is consequential: busy (2+ of his unanswered in 30 min) only paces ordinary words."""
    now = now or time.time()
    cls = report_class(q, m, now)
    # 2026-12-16 (owner review of a member's night: 4 job messages - 3 asks and a photo awaiting her yes - landed one after
    # another while she had not opened the chat since the first; each job asked on its own): ONE ASK AT A TIME. While they
    # have not seen his last message, a job that waits on THEM (a question, a file to approve) waits too, and lands once they
    # have seen the previous one. Not held: his own "now", a time given to them that is near or passed, a payment card.
    _by = float((m or {}).get("by") or 0)
    # 2026-12-17 (owner: "lots of messages he is sending even when no replies" - a client read but did not answer for two
    # days and got 12 messages from three jobs, at 01:13 and 05:37 too, the same photo four times): "unseen" only knew whether
    # she OPENED the chat. silent = his messages since her last word, every job and the chat together. From 3 on she is not
    # in the conversation: new work still lands (without ringing); a file she already has, a question, a "done", progress
    # wait for her to write. Not held: his own "now", a payment, a time told to her that is near or passed.
    if silent >= 3 and not q.get("now") and not q.get("ref") and cls not in ("time", "urgent"):
        if cls == "deliverable" and q.get("give") and not repeat_give:
            return {"act": "go", "push": False, "cls": cls, "why": "new work lands silently - %d of his messages unanswered" % silent}
        return {"act": "owe" if cls == "ordinary" else "wait", "push": False, "cls": cls,
                "why": "%d of his messages since their last word - this waits until they write" % silent}
    if unseen and q.get("status") == "waiting" and not q.get("now") and not q.get("ref") \
            and not (_by and _by - now < 3 * 3600):
        return {"act": "wait", "push": False, "cls": cls,
                "why": "they have not seen his last message yet - one ask at a time, this one lands after they have"}
    if cls == "ordinary":
        if updates == "finished":
            return {"act": "owe", "push": False, "cls": cls, "why": "they want to hear when work is finished"}
        if quiet:
            return {"act": "owe", "push": False, "cls": cls, "why": "their quiet hours - kept for their return"}
        if unseen:
            return {"act": "owe", "push": False, "cls": cls, "why": "they have not opened the chat since his last message"}
        if busy:
            return {"act": "wait", "push": False, "cls": cls, "why": "2+ of his messages unanswered in 30 min"}
        return {"act": "go", "push": updates != "milestones", "cls": cls, "why": ""}
    if cls == "owed":
        if quiet or busy:
            return {"act": "wait", "push": False, "cls": cls, "why": "their quiet hours" if quiet else "paced"}
        return {"act": "go", "push": True, "cls": cls, "why": ""}
    if cls == "needs_them":
        if quiet:
            return {"act": "wait", "push": False, "cls": cls, "why": "a question waits for their morning"}
        return {"act": "go", "push": True, "cls": cls, "why": ""}
    if cls in ("deliverable", "time"):
        return {"act": "go", "push": not quiet, "cls": cls, "why": "lands silently in their quiet hours" if quiet else ""}
    # urgent - his own "now"
    _by = float((m or {}).get("by") or 0)
    _before_morning = bool(_by) and _by - now < max(0, morning_in_s)
    if now_count >= NOW_PUSH_PER_DAY:
        return {"act": "go", "push": False, "cls": cls, "why": "his 'now' was used %d times in 24 h - lands without ringing" % now_count}
    if not quiet:
        return {"act": "go", "push": True, "cls": cls, "why": ""}
    if night_urgent == "yes" or (_before_morning and night_urgent != "no"):
        return {"act": "go", "push": True, "cls": cls, "why": "urgent in their quiet hours (%s)" % (
            "they said urgent news may wake them" if night_urgent == "yes" else "it cannot wait for their morning")}
    return {"act": "go", "push": False, "cls": cls, "why": "urgent, lands silently in their quiet hours"}


def _mem_path(uid):
    return os.path.join(HERE, "chat_memory", re.sub(r"[^A-Za-z0-9_]", "", uid or "u") + ".json")


def reach_prefs(uid):
    """how they want to hear from him: {"updates", "night_urgent", "quiet", "src": {key: "set in the app" | "told you" ...}}"""
    try:
        P = (json.load(open(_mem_path(uid), encoding="utf-8")).get("prefs") or {})
    except Exception:
        P = {}
    src = dict(P.get("reach_src") or {})
    if P.get("quiet") and "quiet" not in src:
        src["quiet"] = "set in the app"
    return {"updates": P.get("updates") or "all", "night_urgent": P.get("night_urgent"), "quiet": P.get("quiet"), "src": src}


def parse_reach(spec):
    """his own record, written as key=value (his structured words, not a reading of theirs): updates=all|milestones|finished,
    night_urgent=yes|no, quiet=22-8 | quiet=off"""
    out = {}
    for tok in str(spec or "").replace(",", " ").replace(";", " ").split():
        if "=" not in tok:
            continue
        k, v = tok.split("=", 1)
        k, v = k.strip().lower(), v.strip().lower()
        if k in REACH_KEYS and v in REACH_KEYS[k]:
            out[k] = v
        elif k == "quiet":
            if v in ("off", "none", "no"):
                out["quiet"] = None
            elif "-" in v:
                try:
                    a, b = v.split("-", 1)
                    out["quiet"] = [int(a.split(":")[0]) % 24, int(b.split(":")[0]) % 24]
                except Exception:
                    pass
    return out


def reach_text(uid, hours_line=""):
    """one line for his prompts: what is CONFIRMED (they set it / told him) and what is only assumed"""
    R = reach_prefs(uid)
    src = R["src"]

    def _k(k, val):
        return "%s (%s)" % (val, ("CONFIRMED - " + src[k]) if src.get(k) else "assumed - nobody said")
    L = ["updates: " + _k("updates", {"all": "progress news welcome", "milestones": "milestones only, no ringing for small news",
                                      "finished": "only when work is finished, a question or a problem"}.get(R["updates"], R["updates"])),
         "quiet hours: " + (_k("quiet", "%02dh-%02dh" % tuple(R["quiet"])) if R["quiet"] else "none set (their hours below are measured, "
                                                                                              "not told)"),
         "urgent news at night: " + _k("night_urgent", {"yes": "may wake them", "no": "never wake them"}.get(
             R["night_urgent"] or "", "only what cannot wait for their morning"))]
    return ("HOW THEY LIKE TO HEAR FROM YOU: " + "; ".join(L) + ". Opening the app is not reading everything; being quiet is "
            "not being unavailable. When they tell you how they want to hear from you, record it on its own line: #joindre "
            "updates=all|milestones|finished night_urgent=yes|no quiet=22-8|off (only what they said)." + (
                (" " + hours_line) if hours_line else ""))
