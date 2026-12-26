"""2026-12-26 (owner: "same way Kino chats in its app he should do the same in all other message systems ... his proactive
capability, his inner thinking etc, the full Kino awareness").

An outside person (someone who writes to him on Telegram / WhatsApp / Instagram / Messenger and is not a Kino Chat member)
gets an app thread of their own, run by the SAME one-mind turn as a member (owl_app_server._one_turn: psyche, life memory,
beliefs, promises, deeds and #actions, imagine-check, voice gate, his wish to talk). This module only keeps:
  - the registry: one identity (channel, ident) -> one outside "uid" (x<hash>), never a login, never in users.json;
  - the channel facts the turn reads (what the transport allows - plain words only, WhatsApp's business-only rule);
  - the outside-contact gates for his OWN messages (opt-out, one touch, WhatsApp 24 h window, hand channels via the
    reviewed draft + claim path) and their delivery.
A known member keeps their own thread (same person, same Kino): this registry is only for people without a login.
"""
import hashlib
import json
import os
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REG = os.path.join(HERE, "kino_outside.json")
LOG = os.path.join(HERE, "kino_outside.log")
CHANNELS = ("telegram", "whatsapp", "instagram", "messenger")
HAND = ("instagram", "messenger")
_LK = threading.RLock()
_CFG = {"reg": None, "log": None}


def configure(reg=None, log=None):
    _CFG.update(reg=reg, log=log)


def _log(line):
    try:
        with open(_CFG["log"] or LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), line))
    except Exception:
        pass


def _load():
    try:
        return json.load(open(_CFG["reg"] or REG, encoding="utf-8")) or {}
    except Exception:
        return {}


def _save(d):
    p = _CFG["reg"] or REG
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, p)


def ckey(channel, ident):
    return "%s:%s" % (channel, str(ident))


def uid_for(channel, ident, name="", lang="", now=None):
    """the outside uid of this identity (created on first contact) -> 'x' + 12 hex"""
    if channel not in CHANNELS or not str(ident or "").strip():
        return ""
    k = ckey(channel, ident)
    with _LK:
        d = _load()
        r = d.get(k)
        ch = not r
        if not r:
            r = d[k] = {"uid": "x" + hashlib.sha256(k.encode("utf-8")).hexdigest()[:12], "channel": channel,
                        "ident": str(ident), "t": now or time.time()}
        for f, v in (("name", name), ("lang", lang)):
            if v and r.get(f) != v:
                r[f], ch = v, True
        if ch:
            _save(d)
        return r["uid"]


def of_uid(uid):
    """registry record of an outside uid, or None"""
    if not str(uid or "").startswith("x"):
        return None
    return next((r for r in _load().values() if r.get("uid") == uid), None)


def all_users():
    """synthetic user dicts for his own-life loops (wish to talk) - outside people are part of his world too"""
    return [user_of(r) for r in _load().values() if r.get("uid")]


def user_of(r):
    if not r:
        return None
    return {"id": r["uid"], "name": r.get("name") or "", "lang": r.get("lang") or "", "kino": True,
            "outside": {"channel": r["channel"], "ident": r["ident"]}}


def user(uid):
    return user_of(of_uid(uid))


def channel_facts(u, lang="fr"):
    """plain facts about where this conversation happens (no instructions on what to think - only what the line allows)"""
    o = (u or {}).get("outside") or {}
    ch = o.get("channel")
    if not ch:
        return ""
    nm = {"telegram": "Telegram", "whatsapp": "WhatsApp", "instagram": "Instagram", "messenger": "Messenger"}.get(ch, ch)
    s = ("THIS CONVERSATION IS ON %s, not in Kino Chat: this person has no Kino Chat account. They see only your words "
         "(plain text): no cards, buttons, charts, app pages or screen of yours. Everything else about you is the same - "
         "your memory of them, your thoughts, your promises, your work for them." % nm)
    if ch == "whatsapp":
        s += (" Meta allows business use only on WhatsApp: talk about their project and your work; small talk is fine. If "
              "they want a long talk about something else, say plainly that WhatsApp limits you to work there and that you "
              "can talk freely on Telegram or in Kino Chat if they like - their choice.")
    if ch in HAND:
        s += (" Your words to them are carried by a teammate's hands (your exact text, reviewed before it leaves), so a reply "
              "can take some minutes to reach them.")
    return s


def may_reach(u, msgs, now=None):
    """his OWN message (not a reply) to an outside person -> (ok, why). Structural gates only: they said stop, one touch
    (his last own words unanswered), WhatsApp's 24 h window."""
    now = now or time.time()
    o = (u or {}).get("outside") or {}
    ch, ident = o.get("channel"), o.get("ident")
    if not ch:
        return False, "not outside"
    try:
        import kino_conv as KCV
        if KCV.opted_out(KCV.ckey_of(ch, ident), "proactive"):
            return False, "they asked for no messages"
    except Exception:
        pass
    M = msgs or []
    lu = max([float(m.get("t") or 0) for m in M if m.get("role") == "user"] or [0])
    lu = lu / 1000 if lu > 1e12 else lu
    own = [float(m.get("t") or 0) for m in M if m.get("role") == "ai" and str(m.get("text") or "").strip()]
    own = [t / 1000 if t > 1e12 else t for t in own]
    if not lu:
        return False, "they never wrote to him"
    if any(t > lu for t in own[:-1]) or (own and own[-1] > lu and own[-1] != max(own)):
        return False, "one touch: his last words are unanswered"
    if ch == "whatsapp" and now - lu > 86400 - 300:
        return False, "WhatsApp 24 h window closed"
    return True, ""


def deliver(u, text, own=True, now=None, send=None, draft=None):
    """his words to an outside person through their channel -> 'sent' | 'draft' | '' (not delivered).
    Telegram / WhatsApp: kino_clients.send (it records the words in the one conversation core).
    Instagram / Messenger: a draft for the hands (claim = latest version + universal review at send time)."""
    o = (u or {}).get("outside") or {}
    ch, ident = o.get("channel"), o.get("ident")
    text = str(text or "").strip()
    if not ch or not text:
        return ""
    if ch in HAND:
        try:
            import kino_conv as KCV
            (draft or KCV.draft_for_hand)(ch, ident, text, hand="muse", kind="own" if own else "reply",
                                          why="his own words (one mind)" if own else "his reply (one mind)")
            _log("DRAFT %s %s %d chars" % (ch, u.get("id"), len(text)))
            return "draft"
        except Exception as e:
            _log("DRAFT FAIL %s %s %r" % (ch, u.get("id"), e))
            return ""
    tg = ("wa:" + ident) if ch == "whatsapp" else ident
    try:
        ok, err = (send or __import__("kino_clients").send)(tg, text)
    except Exception as e:
        ok, err = False, repr(e)[:150]
    _log("%s %s %s %s" % ("SENT" if ok else "FAIL", ch, u.get("id"), "" if ok else err))
    return "sent" if ok else ""


def set_cid(uid, cid):
    """the app thread of this outside person (their one conversation with him)"""
    with _LK:
        d = _load()
        for r in d.values():
            if r.get("uid") == uid:
                r["cid"] = cid
                _save(d)
                return True
    return False
