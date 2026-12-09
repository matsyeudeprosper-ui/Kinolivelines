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

Safety, by structure (not by meaning):
  - critical (the server says so: a finished/paid job, an order, a payment, a turn with actions, a correction it marks as
    such) is never held or dropped - only sent, rewritten or merged; it waits at most the short critical window;
  - owed (a member is waiting for it) may be dropped only when their newest message already has an answer after it, and is
    held at most OWED_HOLD_MAX_S;
  - the model can mark "matters_now" (something they are about to use or do): such a draft is never held or dropped;
  - any error, missing answer or unreadable answer = today's behaviour: the draft (and every draft merged into this bundle)
    goes out as written. A member-critical message is never lost here.

Switch: kino_economy_config.json "voice_gate": absent/off = off (nothing changes, no call) | "shadow" = judged and logged,
sent as today | "on". Model: "voice_gate_models" (default ["haiku", "sonnet"]; engine_models["kino_voice_gate:decide"] also
works). Windows: "voice_gate_window_s" (default 20), "voice_gate_critical_window_s" (default 4).
Log: kino_voice_gate.jsonl - kinds, numbers, hashed ids, never member text or his words.
"""
import hashlib
import io
import json
import os
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "kino_economy_config.json")
LOG = os.path.join(HERE, "kino_voice_gate.jsonl")
MISSIONS = os.path.join(HERE, "kino_missions.json")

ACTIONS = ("send", "rewrite", "merge", "hold", "drop")
REASONS = ("fits", "stale", "emotional_moment", "busy_with_task", "conversation_ended", "redundant", "superseded",
           "not_worth_it", "better_later", "correction", "merged", "other")
OWED_HOLD_MAX_S = 300
HOLD_MIN_S, HOLD_MAX_S, HOLD_DEFAULT_S = 60, 6 * 3600, 1200
MAX_HOLD_AGE_S = 6 * 3600          # an own idea held longer than this is obsolete
OPEN_MISSION = ("open", "new", "running", "doing", "waiting", "accepted", "planned", "paused", "stuck", "quoted")

# clock + sleep are module attributes so a test can drive them; time.time itself is never patched
_now = time.time
_sleep = time.sleep

_LK = threading.RLock()
_Q = {}          # cid -> drafts settling together [{id, seq, text, origin, t, arr, critical, owed}]
_SEQ = [0]
_SAID = {}       # cid -> [(t, text)] what this gate let out (the chat file may not show it yet)
_HOLD = {}       # (cid, key) -> until (a held job report is not judged again before then)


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


def models():
    m = _cfg().get("voice_gate_models")
    if isinstance(m, (list, tuple)) and m:
        return tuple(str(x) for x in m)
    return ("haiku", "sonnet")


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


def held_until(cid, key, now=None):
    """True while a held job report should not be judged again (it goes back to its outbox meanwhile)"""
    with _LK:
        u = _HOLD.get((cid, str(key)))
    return bool(u and (now or _now()) < u)


def _hold_set(cid, key, until):
    if key:
        with _LK:
            _HOLD[(cid, str(key))] = until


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
            "- %s [%s%s, %d min old]: %s" % (p["id"], kind(p.get("origin")), ", must reach them" if p.get("critical") else "",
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


def decide(W, uid, cid, draft, origin, composed_at, chat, critical=False, owed=False, pending=None, read=None,
           missions=None, log=None, timeout=25, gate_mode=None):
    """one judgement, no waiting. pending: [{"id", "text", "origin", "t", "critical", "owed"}] - other drafts that may be
    folded. -> {"action", "text", "fold", "recheck_s", "reason", "matters_now", "fallback", "model_action"}"""
    now = _now()
    t0 = time.perf_counter()
    pending = [dict(p, id=str(p.get("id"))) for p in (pending or []) if str(p.get("text") or "").strip()]
    chat = chat or {}
    M = chat.get("msgs") or []
    said = _said_recent(cid, M, now)
    if read is None:
        read = _read_of(uid, cid)
    if missions is None:
        missions = _missions_of(cid)
    bundle_critical = bool(critical) or any(p.get("critical") for p in pending)
    out = {"action": "send", "text": str(draft or ""), "fold": [], "recheck_s": 0, "reason": "fits", "matters_now": False,
           "fallback": False, "model_action": None}
    err = None
    j = None
    try:
        j = W.ask_json(SYSTEM, _prompt(draft, origin, composed_at, chat, read, missions, pending, critical, owed, said, now),
                       models=models(), timeout=timeout, log=log)
    except Exception as e:
        err = type(e).__name__
    if not isinstance(j, dict) or str(j.get("action") or "").strip().lower() not in ACTIONS:
        # today's behaviour: the draft goes; every pending draft that must reach them goes with it (never lost here)
        must = [p for p in pending if p.get("critical") or p.get("owed")]
        out.update(fallback=True, err=err or ("no_answer" if j is None else "bad_answer"),
                   text="\n\n".join([str(draft or "")] + [str(p["text"]) for p in must]).strip(),
                   fold=[p["id"] for p in must])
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
        if a == "drop" and owed and not _answered_latest(M, said):
            out["refused"] = "drop"                    # their newest message has no answer yet: this may be it
            a = "send"
        if a == "hold" and now - float(composed_at or now) > MAX_HOLD_AGE_S and not owed:
            a, out["reason"] = "drop", "stale"
        if a == "hold":
            rs = hm * 60 if hm > 0 else HOLD_DEFAULT_S
            rs = max(HOLD_MIN_S, min(HOLD_MAX_S, rs))
            if owed:
                rs = min(rs, OWED_HOLD_MAX_S)
            out["recheck_s"] = int(rs)
        out["action"] = a
        if a in ("rewrite", "merge"):
            out["text"] = txt
        elif a == "send":
            out["text"] = str(draft or "")
        else:
            out["text"] = ""
        out["fold"] = fold if a == "merge" else []
        if a in ("send", "rewrite", "merge"):          # a pending draft that must reach them and was not carried rides along
            carried = set(out["fold"])
            extra = [p for p in pending if (p.get("critical") or p.get("owed")) and p["id"] not in carried]
            if extra:
                out["text"] = "\n\n".join([out["text"]] + [str(p["text"]) for p in extra]).strip()
                out["fold"] = out["fold"] + [p["id"] for p in extra]
    rec = {"t": int(now), "mode": gate_mode or mode(), "cid": _h(cid), "uid": _h(uid), "origin": kind(origin),
           "critical": bool(critical), "owed": bool(owed), "age_s": int(max(0, now - float(composed_at or now))),
           "after_n": sum(1 for m in M if m.get("role") in MEMBER_ROLES and composed_at and _ts(m) > float(composed_at)),
           "pending_n": len(pending), "model_action": out.get("model_action"), "action": out["action"],
           "reason": out["reason"], "matters_now": out["matters_now"], "recheck_s": out["recheck_s"],
           "fold_n": len(out["fold"]), "refused": out.get("refused"), "fallback": out["fallback"], "err": out.get("err"),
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


def before_speaking(W, uid, cid, draft, origin, composed_at, load_chat, critical=False, owed=False, read=None,
                    missions=None, log=None, timeout=25):
    """the server's event turn calls this with its finished words, just before posting them.
    load_chat() -> the chat as it is now (read again after the settle window).
    -> {"action": send|rewrite|merge|hold|drop|folded, "text", "recheck_s", "fold_held": [t of chat["held"] entries carried],
        "held_texts": [texts to keep held when action is hold], "mode"}"""
    m = mode()
    base = {"action": "send", "text": str(draft or ""), "recheck_s": 0, "fold_held": [], "held_texts": [], "mode": m}
    if not m or not str(draft or "").strip():
        return base
    try:
        if m == "shadow":
            chat = load_chat() or {}
            d = decide(W, uid, cid, draft, origin, composed_at, chat, critical, owed, _held_pending(chat), read, missions,
                       log, timeout, gate_mode="shadow")
            return dict(base, would=d["action"])
        window = _num("voice_gate_window_s", 20)
        crit_window = _num("voice_gate_critical_window_s", 4)
        item = {"text": str(draft), "origin": str(origin or ""), "t": float(composed_at or _now()),
                "critical": bool(critical), "owed": bool(owed)}
        role, others = _settle(cid, item, window, crit_window, max_wait=window * 3 + crit_window)
        if role == "folded":
            _log({"t": int(_now()), "mode": "on", "cid": _h(cid), "uid": _h(uid), "origin": kind(origin), "action": "folded"})
            return dict(base, action="folded", text="")
        chat = load_chat() or {}
        pend = _held_pending(chat)
        for i, o in enumerate(others):
            pend.append({"id": "q%d" % i, "text": o["text"], "origin": o["origin"], "t": o["t"],
                         "critical": o["critical"], "owed": o["owed"]})
        d = decide(W, uid, cid, draft, origin, composed_at, chat, critical or any(o["critical"] for o in others),
                   owed or any(o["owed"] for o in others), pend, read, missions, log, timeout, gate_mode="on")
        held_t = {p["id"]: p["t"] for p in pend if p["id"].startswith("h")}
        out = dict(base, action=d["action"], text=d["text"], recheck_s=d["recheck_s"],
                   fold_held=[held_t[i] for i in d["fold"] if i in held_t], reason=d["reason"], fallback=d["fallback"])
        if d["action"] == "hold":                       # what was queued with it waits with it (never silently lost)
            out["held_texts"] = [str(draft)] + [o["text"] for o in others]
        if d["action"] in ("send", "rewrite", "merge") and out["text"]:
            note_said(cid, out["text"])
        return out
    except Exception as e:
        _log({"t": int(_now()), "mode": m, "cid": _h(cid), "origin": kind(origin), "action": "send", "fallback": True,
              "err": type(e).__name__})
        return base


def _held_pending(chat):
    """what the server's outbox holds back for this chat (chat["held"]) - as pending drafts the judgement may fold"""
    out = []
    for i, h in enumerate((chat or {}).get("held") or []):
        if str(h.get("say") or "").strip():
            out.append({"id": "h%d" % i, "text": h.get("say"), "origin": h.get("ev"), "t": float(h.get("t") or 0),
                        "critical": False, "owed": bool(h.get("owed"))})
    return out


def before_posting_report(W, uid, cid, key, draft, composed_at, chat, critical=False, pending=None, log=None, timeout=20):
    """a job report from the desk outbox (no event turn, raw words): judged on the spot, no waiting (the drain thread also
    delivers reminders). pending = other text-only reports for the same chat in this drain.
    -> {"action", "text", "fold": [keys carried], "recheck_s", "mode"}; hold also remembers held_until(cid, key)"""
    m = mode()
    base = {"action": "send", "text": str(draft or ""), "fold": [], "recheck_s": 0, "mode": m}
    if not m or not str(draft or "").strip():
        return base
    try:
        pend = [{"id": str(p.get("id")), "text": p.get("text"), "origin": "MISSION REPORT", "t": p.get("t"),
                 "critical": False, "owed": False} for p in (pending or [])]
        d = decide(W, uid, cid, draft, "MISSION REPORT - a report from your work on a job in this chat", composed_at,
                   chat, critical, False, pend, None, None, log, timeout, gate_mode=m)
        if m == "shadow":
            return dict(base, would=d["action"])
        if d["action"] == "hold":
            _hold_set(cid, key, _now() + d["recheck_s"])
        if d["action"] in ("send", "rewrite", "merge") and d["text"]:
            note_said(cid, d["text"])
        return dict(base, action=d["action"], text=d["text"], fold=d["fold"], recheck_s=d["recheck_s"])
    except Exception as e:
        _log({"t": int(_now()), "mode": m, "cid": _h(cid), "origin": "MISSION REPORT", "action": "send", "fallback": True,
              "err": type(e).__name__})
        return base
