"""kino_online.py (2026-11-01, owner: next upgrades 1 + 6 - "he answers people on Mastodon and Bluesky, remembers each person").

His social life outside the app:
  tick()        every ~10 min (app): Bluesky notifications (replies, mentions, quotes, follows) are read; each becomes a file in
                his inbox (C:\\KinoWorld\\inbox\\bsky_*.txt), a wish to answer, and a note on that person. Mastodon replies arrive
                by themselves (kino_fedi) and are noted here too.
  people        robots/kino_online.json - each person he met: where, first and last time, what was said both ways, how many
                exchanges (familiarity grows with them). He reads it before answering (block()).
  pending()     messages still waiting for his answer - they call him to his computer (kino_work.due).
  answered(url) when he replies (skeet/toot with url), that message is no longer pending.
"""
import json, os, re, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_online.json")
INBOX = r"C:\KinoWorld\inbox"
LOG = os.path.join(HERE, "kino_online.log")
_LK = __import__("kino_state").xlock("kino_online")
_LAST = {"t": 0.0}


def _log(line):
    try:
        open(LOG, "a", encoding="utf-8").write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _load():
    try:
        return json.load(open(STORE, encoding="utf-8"))
    except Exception:
        return {"people": {}, "pending": [], "bsky_seen": ""}


def _save(d):
    tmp = STORE + ".tmp"
    open(tmp, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False, indent=1))
    os.replace(tmp, STORE)


def when(x):
    """12-23 b: a platform's own time (ISO 8601 like Bluesky / ActivityPub, or an email Date header) -> epoch, else None"""
    import datetime
    import email.utils
    s = str(x or "").strip()
    if not s:
        return None
    try:
        return datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except Exception:
        pass
    try:
        return email.utils.parsedate_to_datetime(s).timestamp()
    except Exception:
        return None


def note(who, where, text, direction="in", url="", kind="reply", at=None):
    """one exchange with a person; an incoming message also waits for his answer.
    at = when it was written on the platform (12-23 b, owner pt 3: reply arrival -> detection -> response, separately)"""
    with _LK:
        d = _load()
        p = d["people"].setdefault(who, {"where": where, "first": time.time(), "n": 0, "said": []})
        p["last"] = time.time()
        p["n"] = int(p.get("n") or 0) + 1
        e = {"t": int(time.time()), "dir": direction, "kind": kind, "text": str(text)[:400], "url": url}
        if at:
            e["at"] = int(at)
        p["said"] = (p.get("said") or [])[-11:] + [e]
        if direction == "in" and kind in ("reply", "mention", "quote"):
            try:                                   # 2026-11-28 (kino_meditate): a reply from someone online, to take up
                import kino_meditate as _KMo
                _KMo.impress("someone online answered me", "on %s someone wrote to me: %s" % (where, str(text)[:260]), w=0.4)
            except Exception:
                pass
        if direction == "in" and kind in ("reply", "mention", "quote") and url:
            d["pending"] = [x for x in d["pending"] if x.get("url") != url][-30:] + [
                {"t": time.time(), "who": who, "where": where, "text": str(text)[:400], "url": url}]
        _save(d)
    try:
        _commerce(who, where, text, direction, kind)
    except Exception:
        pass


def _commerce(who, where, text, direction, kind):
    """2026-12-22 night (owner: sales as core intelligence): a message with someone in a sale (a record exists, or an email
    prospect / client of his) joins the one sale record - email, Bluesky, Mastodon - so every channel continues the same sale"""
    if direction == "in" and kind not in ("reply", "mention", "quote"):
        return
    import kino_commerce as KCo
    k = KCo.key_of("mail" if where == "email" else where, who)
    if KCo.get(k) is None:
        if where != "email":
            return
        try:
            import kino_sales as KSo
            if not KSo.find(k[5:]):
                return
        except Exception:
            return
    KCo.note(k, where, "them" if direction == "in" else "kino", text)


def answered(url):
    with _LK:
        d = _load()
        d["pending"] = [x for x in d["pending"] if x.get("url") != url]
        _save(d)


def answered_by(who):
    """he wrote back to this person (an email) - what they sent no longer waits"""
    with _LK:
        d = _load()
        d["pending"] = [x for x in d["pending"] if x.get("who") != who]
        _save(d)


_BULK = re.compile(r"(^|[.@])(no-?reply|noreply|updates?|marketing|newsletter|news|notifications?|mailer|info|hello|team|"
                   r"launched|digest|bounce|promo)[.@]", re.I)


def _not_a_person(x):
    """2026-11-12 (watch): newsletters (updates.resend.com, launched.websitelaunches.com, marketing.zernio.com) and a
    prospect's STOP sat in pending -> 'someone answered me' called a friend session again and again (33 today). Mail
    from a bulk sender or from someone who opted out is not a conversation waiting for him."""
    if x.get("where") != "email":
        return False
    a = str(x.get("who") or "").lower()
    if _BULK.search(a):
        return True
    try:
        import kino_sales as KS
        O = KS._j(KS.OPTOUT, {"emails": [], "domains": []})
        return a in [e.lower() for e in O.get("emails") or []] or a.split("@")[-1] in (O.get("domains") or [])
    except Exception:
        return False


def _answered_since(d, x):
    """2026-11-22 (watch: 'someone answered me' called a friend session every 10 min all night - BareMind 23:34 and elarigent
    05:05 sat in pending although he had written back at 00:59 and 17:19: his reply went to another url of the thread, and
    answered(url) only matches the exact one). He wrote to this person after their message: it is not waiting anymore."""
    p = (d.get("people") or {}).get(x.get("who")) or {}
    return any(isinstance(s, dict) and s.get("dir") == "out" and float(s.get("t") or 0) > float(x.get("t") or 0)
               for s in p.get("said") or [])


def mark_seen(now=None):
    """2026-11-22 (watch: elarigent / Lorelai / keihanian sat in pending - he read them each round, judged the threads closed,
    and 'someone answered me' called him back every 10 min): what he has read in a round with people is handled"""
    with _LK:
        d = _load()
        d["seen_t"] = now or time.time()
        _save(d)


def pending(max_age_h=72):
    d = _load()
    st = float(d.get("seen_t") or 0)
    return [x for x in d["pending"] if time.time() - float(x.get("t") or 0) < max_age_h * 3600 and not _not_a_person(x)
            and not _answered_since(d, x) and float(x.get("t") or 0) > st]


def block(en=True):
    """the people he met and what waits for an answer - for his work session"""
    d = _load()
    P = sorted(d["people"].items(), key=lambda kv: -float(kv[1].get("last") or 0))[:8]
    out = []
    W = pending()
    try:                                       # 2026-11-07 (owner: "a friend who writes by email - will he recognise them?")
        import kino_friends as KFo
        _fr = []
        for x in W:
            if x.get("where") == "email":
                fo = KFo.friend_of("email:" + str(x.get("who") or "").lower())
                if fo:
                    _fr.append("(the email from %s) " % x["who"] + fo)
        if _fr:
            out.append("\n".join(_fr))
        elif any(x.get("where") == "email" for x in W):
            xb = KFo.expected_block(desk=True)
            if xb:
                out.append(xb)
    except Exception:
        pass
    if W:
        out.append("WAITING FOR YOUR ANSWER: " + " | ".join(
            ("%s by email: \"%s\" (answer with email to %s)" % (x["who"], x["text"][:240], x["who"])) if x["where"] == "email" else
            ("%s on %s: \"%s\" (answer with %s and url=%s)" % (x["who"], x["where"], x["text"][:200],
                                                              "skeet" if x["where"] == "bluesky" else "toot", x["url"])) for x in W[-5:]))
    if P:
        out.append("PEOPLE YOU MET ONLINE (most recent first; how many exchanges; the last words): " + " | ".join(
            "%s (%s, %d) %s" % (k, v.get("where"), int(v.get("n") or 0),
                                " / ".join(("they: " if s["dir"] == "in" else "you: ") + s["text"][:90] for s in (v.get("said") or [])[-2:]))
            for k, v in P))
    return "\n".join(out)


# ------------------------------------------------------------------------------------------------ Bluesky
BSKY_EVERY_S = 60       # 12-23 (owner: "incoming replies handled within one minute"): was 10 min
SESSION_KEEP_S = 3600   # one login kept an hour: Bluesky allows about 300 logins a day, a check a minute must not log in
_SESS = {"t": 0.0, "tok": None}
_TICK_LK = threading.Lock()


def _bsky_tok(fresh=False):
    import kino_post as KP
    if fresh or not _SESS["tok"] or time.time() - _SESS["t"] >= SESSION_KEEP_S:
        _SESS["tok"] = KP._bsky_session()[0]
        _SESS["t"] = time.time()
    return _SESS["tok"]


def _bsky_tick():
    import kino_post as KP
    tok = _bsky_tok()
    try:
        r = KP._bsky("app.bsky.notification.listNotifications?limit=40", None, tok)
    except Exception:
        tok = _bsky_tok(fresh=True)                    # an expired session: one new login, then the same check
        r = KP._bsky("app.bsky.notification.listNotifications?limit=40", None, tok)
    seen = _load().get("bsky_seen") or ""
    N = [n for n in (r.get("notifications") or []) if n.get("indexedAt", "") > seen]
    if not N:
        return 0
    newest = max(n.get("indexedAt", "") for n in N)
    for n in sorted(N, key=lambda x: x.get("indexedAt", "")):
        a = n.get("author") or {}
        who = "@" + str(a.get("handle"))
        why = n.get("reason")
        if why == "follow":
            note(who, "bluesky", "followed you", "in", kind="follow")
            _tell("A NEW FOLLOWER on Bluesky: %s (%s)" % (who, a.get("displayName") or ""))
            continue
        if why not in ("reply", "mention", "quote"):
            continue                                   # likes and reposts: counted by Bluesky, not a conversation
        txt = str((n.get("record") or {}).get("text") or "")
        url = n.get("uri")
        note(who, "bluesky", txt, "in", url, kind=why,
             at=when((n.get("record") or {}).get("createdAt")) or when(n.get("indexedAt")))
        try:
            os.makedirs(INBOX, exist_ok=True)
            open(os.path.join(INBOX, "bsky_%s_%s.txt" % (time.strftime("%Y%m%d_%H%M%S"), re.sub(r"\W", "", who)[:20])), "w",
                 encoding="utf-8").write("FROM %s (Bluesky, %s)\nPOST %s\n\n%s\n" % (who, why, url, txt))
        except Exception:
            pass
        _tell("SOMEONE %s on Bluesky - %s: \"%s\"" % ({"reply": "ANSWERED YOU", "mention": "MENTIONED YOU", "quote": "QUOTED YOU"}[why],
                                                       who, txt[:300]))
    with _LK:
        d = _load()
        d["bsky_seen"] = newest
        _save(d)
    try:
        KP._bsky("app.bsky.notification.updateSeen", {"seenAt": newest}, tok)
    except Exception:
        pass
    return len(N)


_XLAST = {"t": 0.0}


def _x_tick():
    """2026-11-06 (owner: "once I post it, can he continue the conversation if the client replies?"): X mentions every 30 min.
    A reply to @kinoverse26 mentions him, so he may answer it through the API. ~0.05 $ a check at most (10 reads)."""
    if time.time() - _XLAST["t"] < 1800:
        return 0
    _XLAST["t"] = time.time()
    import kino_x as KX
    r = KX.mentions(10)
    if not r.get("ok"):
        _log("x mentions error %s" % str(r.get("err"))[:200])
        return 0
    try:
        KX._usage(len(r["items"]))
    except Exception:
        pass
    seen = set(_load().get("x_seen") or [])
    new = [m for m in r["items"] if m["id"] not in seen]
    for m in reversed(new):
        who = "@" + str(m.get("by"))
        note(who, "x", m.get("text") or "", "in", m["url"], kind="mention")
        try:
            os.makedirs(INBOX, exist_ok=True)
            open(os.path.join(INBOX, "x_%s_%s.txt" % (time.strftime("%Y%m%d_%H%M%S"), re.sub(r"\W", "", who)[:20])), "w",
                 encoding="utf-8").write("FROM %s (X)\nPOST %s\n\n%s\n" % (who, m["url"], m.get("text") or ""))
        except Exception:
            pass
        _tell("SOMEONE ANSWERED YOU on X - %s: \"%s\" (%s - you may reply with xpost, url = that address)" % (
            who, str(m.get("text") or "")[:300], m["url"]))
    if new:
        with _LK:
            d = _load()
            d["x_seen"] = (list(seen) + [m["id"] for m in new])[-300:]
            _save(d)
    return len(new)


def _tell(line):
    _log(line)
    try:
        import kino_urge as KU
        KU.add("kino", line)
    except Exception:
        pass


_BLAST = {"t": 0.0}


def tick():
    """called by the app every urge tick; Bluesky replies every minute, the rest every 10 minutes"""
    if not _TICK_LK.acquire(False):
        return                                         # the last tick is still running
    try:
        _tick()
    finally:
        _TICK_LK.release()


def _tick():
    if time.time() - _BLAST["t"] >= BSKY_EVERY_S:
        _BLAST["t"] = time.time()
        try:
            n = _bsky_tick()
            if n:
                _log("bluesky: %d new" % n)
        except Exception as e:
            _log("bluesky error %s" % str(e)[:200])
    if time.time() - _LAST["t"] < 600:
        return
    _LAST["t"] = time.time()
    try:
        n = _x_tick()
        if n:
            _log("x: %d new" % n)
    except Exception as e:
        _log("x error %s" % str(e)[:200])
    try:                                       # 2026-11-07 (kino_friends): the places he meets people, every 2 h
        __import__("kino_friends").scout()
    except Exception as e:
        _log("friends scout error %s" % str(e)[:200])
    try:                                                # 2026-11-07: clients' approved posts go out (Zernio)
        __import__("kino_zernio").tick()
    except Exception as e:
        _log("zernio tick error %s" % str(e)[:200])
