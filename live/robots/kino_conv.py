"""kino_conv.py (2026-12-26, owner: "One Kino. One person. One memory. One experience. Every permitted private channel.")

ONE conversation core for every private channel (Kino Chat app, Telegram, WhatsApp, Instagram DM, Messenger, email, and the
next ones). A channel is a transport, never a separate Kino.

  ingest     every message in or out, in order, durable (SQLite), idempotent on the channel's own message id (a replayed
             webhook or a re-sent thread is one message). A new message from them cancels any unsent draft written before it.
  person     channel identities stay channel-scoped ("telegram:123", "instagram:handle"). They join one canonical person only
             on recorded evidence: the Kino Chat link they claimed themselves (kino_chatapp) or a verified commerce link
             (kino_commerce.link_verified). Never by a similar name. Ambiguous -> separate.
  context    before any reply: the exact recent transcript across that person's channels (both directions, with
             delivery state), whether the history is complete / partial / MISSING (missing is never "empty": no
             first-meeting talk), their current turn (everything since his last words - a burst is one turn), opt-outs.
  turn       per-person serialization (one reply at a time), burst coalescing (a short quiet wait; a newer message makes
             the older call step aside), stale-draft check before anything leaves.
  hands      Muse / Dot (Team API) bring a channel thread with message ids, directions and times -> same store; Kino's exact
             approved words go to an outbox for that hand; the hand reports sent / failed / delivered -> same history.
  proactive  events for a person (a result ready, an agreed reminder, a promised follow-up) go through ONE ledger: one
             permitted channel per event, chosen from their preference / latest channel, opt-outs, the channel's messaging
             window, quiet hours, a rate limit and the basis (answering a DM is NOT consent for unrelated outreach). The
             same event never goes out on two channels. A mission counts as delivered only on a sent/delivered record or a
             named blocker.
  latency    each stage (receive->ingest, context, model, dispatch, delivery) per channel -> p50 / p95 for the report.

Nothing here decides what Kino says: his words come from his own reply core; every existing gate (review of outside
messages, consent, one touch, spend, voice gate) stays where it is. Store: robots/kino_conv.db (git-ignored).
"""
import hashlib
import json
import os
import sqlite3
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "kino_conv.db")
LOG = os.path.join(HERE, "kino_conv.log")

BURST_QUIET_S = 4.0          # a burst of short messages: wait this long after the last one before answering the whole turn
BURST_MAX_S = 12.0           # ...but never longer than this from the first
PROACTIVE_GAP_S = 12 * 3600  # one proactive event per person per 12 h (urgent ones excepted)
QUIET_FROM, QUIET_TO = 21, 8 # their local hours with no proactive message (unless urgent)
TRANSCRIPT_N = 30

# what each channel can carry today (the honest matrix; "transport" = how messages move)
CHANNELS = {
    "app":       {"transport": "native (Kino Chat / trading app)", "realtime": True, "proactive": "push + in-app",
                  "window_h": None, "attachments": True, "voice": True, "target_p95_s": 30},
    "telegram":  {"transport": "native bot (@Kino_owl_bot, long-poll daemon)", "realtime": True,
                  "proactive": "allowed once they started the bot", "window_h": None, "attachments": False,
                  "voice": "call link", "target_p95_s": 30},
    "whatsapp":  {"transport": "Zernio inbox poll 20 s (sandbox test number)", "realtime": True,
                  "proactive": "free text inside 24 h of their last message; after that an approved template only",
                  "window_h": 23.5, "attachments": False, "voice": "call link", "target_p95_s": 60,
                  "limit": "Meta: business use only on WhatsApp Business; sandbox = one test phone, 50 messages a day"},
    "instagram": {"transport": "hand (Muse relays the thread and sends Kino's exact words)", "realtime": False,
                  "proactive": "only inside 24 h of their last message, only for what they asked", "window_h": 24,
                  "attachments": False, "voice": False, "target_p95_s": None,
                  "limit": "no API connected; minutes, not seconds, while a hand relays"},
    "messenger": {"transport": "hand (Muse, from the Kinoverse page)", "realtime": False,
                  "proactive": "only inside 24 h of their last message", "window_h": 24, "attachments": False,
                  "voice": False, "target_p95_s": None, "limit": "no API connected"},
    "email":     {"transport": "native (his own mailbox)", "realtime": False, "proactive": "his mail rules (1 per 48 h)",
                  "window_h": None, "attachments": True, "voice": False, "target_p95_s": None},
}
HAND_CHANNELS = ("instagram", "messenger")
STAGES = ("ingest", "context", "model", "dispatch", "delivery", "total")

_TL = threading.Lock()
_PLOCKS = {}
_CFG = {"db": None, "log": None, "uid_of": None, "resolve": None, "keys_of": None, "on_cancel": None, "review": None}


def _log(line):
    try:
        with open(_CFG["log"] or LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + str(line).replace("\n", " ")[:600] + "\n")
    except Exception:
        pass


def _db(path=None):
    c = sqlite3.connect(path or _CFG["db"] or DB, timeout=20, isolation_level=None)
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript("""
    CREATE TABLE IF NOT EXISTS msgs(seq INTEGER PRIMARY KEY AUTOINCREMENT, ckey TEXT, channel TEXT, ext_id TEXT,
        dir TEXT, text TEXT, t REAL, ingest_t REAL, status TEXT, via TEXT, meta TEXT, UNIQUE(ckey, ext_id));
    CREATE INDEX IF NOT EXISTS msgs_ck ON msgs(ckey, seq);
    CREATE TABLE IF NOT EXISTS drafts(id INTEGER PRIMARY KEY AUTOINCREMENT, ckey TEXT, person TEXT, channel TEXT, text TEXT,
        based_on INTEGER, status TEXT, hand TEXT, kind TEXT, event_key TEXT, created REAL, updated REAL, why TEXT,
        attempts INTEGER DEFAULT 0, ext_id TEXT);
    CREATE TABLE IF NOT EXISTS history(ckey TEXT PRIMARY KEY, state TEXT, note TEXT, t REAL);
    CREATE TABLE IF NOT EXISTS optout(ckey TEXT, scope TEXT, why TEXT, t REAL, PRIMARY KEY(ckey, scope));
    CREATE TABLE IF NOT EXISTS prefs(person TEXT PRIMARY KEY, channel TEXT, tz_off_min INTEGER, t REAL);
    CREATE TABLE IF NOT EXISTS events(person TEXT, event_key TEXT, kind TEXT, basis TEXT, text TEXT, urgent INTEGER,
        status TEXT, channel TEXT, ckey TEXT, why TEXT, draft INTEGER, t REAL, updated REAL, PRIMARY KEY(person, event_key));
    CREATE TABLE IF NOT EXISTS lat(id INTEGER PRIMARY KEY AUTOINCREMENT, channel TEXT, ckey TEXT, stage TEXT, ms REAL, t REAL);
    """)
    return c


def configure(db=None, log=None, uid_of=None, resolve=None, keys_of=None, on_cancel=None, review=None):
    """tests: a temp store, a temp log and fake identity sources (never the live ones)"""
    _CFG.update(db=db, log=log, uid_of=uid_of, resolve=resolve, keys_of=keys_of, on_cancel=on_cancel, review=review)


# ------------------------------------------------------------------------------------------------ identities
def ckey_of(channel, ident):
    ch = str(channel or "").strip().lower()
    return "%s:%s" % (ch, str(ident or "").strip().lower().lstrip("@") if ch in ("instagram", "email") else str(ident or "").strip())


def channel_of(ckey):
    return str(ckey or "").split(":", 1)[0]


def _legacy_key(ckey):
    """the keys the older modules use for the same identity (kino_chatapp / kino_commerce)"""
    ch, _, ident = str(ckey).partition(":")
    return {"email": "mailto:" + ident, "instagram": "ig:" + ident, "messenger": "fb:" + ident}.get(ch, ckey)


def person_of(ckey, uid_of=None, resolve=None):
    """the canonical person: their own Kino Chat link (they claimed it) or a verified commerce link; else the channel id"""
    if channel_of(ckey) == "app":
        return ckey
    lk = _legacy_key(ckey)
    uid_of = uid_of or _CFG["uid_of"]
    resolve = resolve or _CFG["resolve"]
    try:
        uid = (uid_of or __import__("kino_chatapp").uid_of)(lk)
    except Exception:
        uid = ""
    if uid:
        return "app:" + str(uid)
    try:
        r = (resolve or _commerce_resolve)(ckey)
    except Exception:
        r = ""
    return r or ckey


def _commerce_resolve(ckey, d=None):
    """a verified commerce link (kino_commerce.link / link_verified record an alias) -> 'person:<canonical key>'"""
    import kino_commerce as KC
    k = KC.key_from(_legacy_key(ckey))
    if not k:
        return ""
    d = d or KC.load()
    al = d.get("aliases") or {}
    canon = KC.resolve(k, d=d)
    if canon != k or k in set(al.values()):
        return "person:" + canon
    return ""


def identities(person, keys_of=None, path=None, uid_of=None, resolve=None):
    """every channel identity known to be this person (only recorded links; never guessed)"""
    out = []
    keys_of = keys_of or _CFG["keys_of"]
    if str(person).startswith("app:"):
        out.append(person)
        try:
            for k in (keys_of or __import__("kino_chatapp").keys_of)(person[4:]) or []:
                ch = k.split(":", 1)[0]
                ident = k.split(":", 1)[1] if ":" in k else k
                ch = {"mailto": "email", "ig": "instagram", "fb": "messenger"}.get(ch, ch)
                out.append(ckey_of(ch, ident))
        except Exception:
            pass
    else:
        out.append(person)
    c = _db(path)
    try:                                    # identities this store holds that resolve to the same person (recorded links)
        known = [r[0] for r in c.execute("SELECT DISTINCT ckey FROM msgs")]
    finally:
        c.close()
    if not str(person).startswith(("app:", "person:")):
        return out
    resolve = resolve or _CFG["resolve"]
    d = None
    if not resolve:
        try:
            import kino_commerce as KC
            d = KC.load()
        except Exception:
            d = None
    for ck in known:
        if ck in out:
            continue
        try:
            if person_of(ck, uid_of=uid_of, resolve=resolve or (lambda x: _commerce_resolve(x, d))) == person:
                out.append(ck)
        except Exception:
            pass
    return out


# ------------------------------------------------------------------------------------------------ ingest / history
def _ext(ext_id, ckey, dir_, text, t):
    if ext_id:
        return str(ext_id)[:200]
    return "local-" + hashlib.sha1(("%s|%s|%s|%.3f" % (ckey, dir_, text, t)).encode("utf-8", "replace")).hexdigest()[:20]


def ingest(channel, ident, text, ext_id=None, t=None, direction="in", via="self", status=None, meta=None, path=None,
           recv_t=None, cancel_stale=True):
    """one message -> (seq, duplicate). Inbound cancels unsent drafts written before it was SAID (stale): a draft written
    after the message (on it) stands. cancel_stale=False when the message's own time is unknown."""
    now = time.time()
    ck = ckey_of(channel, ident)
    t = float(t or now)
    d = "in" if direction in ("in", "them", "inbound", "incoming") else "out"
    st = status or ("received" if d == "in" else "sent")
    eid = _ext(ext_id, ck, d, text, t)
    c = _db(path)
    try:
        r = c.execute("SELECT seq, status FROM msgs WHERE ckey=? AND ext_id=?", (ck, eid)).fetchone()
        if r:
            if d == "out" and status and status != r[1]:
                c.execute("UPDATE msgs SET status=? WHERE seq=?", (status, r[0]))
            return r[0], True
        cur = c.execute("INSERT INTO msgs(ckey,channel,ext_id,dir,text,t,ingest_t,status,via,meta) VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (ck, channel_of(ck), eid, d, str(text or "")[:8000], t, now, st, via,
                         json.dumps(meta or {}, ensure_ascii=False)))
        seq = cur.lastrowid
        gone = []
        if d == "in" and cancel_stale:
            gone = c.execute("SELECT id, kind FROM drafts WHERE ckey=? AND status IN ('draft','approved','queued') "
                             "AND based_on < ? AND created <= ?", (ck, seq, t + 1)).fetchall()
            for did, _k in gone:
                c.execute("UPDATE drafts SET status='cancelled', why='newer message from them', updated=? WHERE id=?", (now, did))
            if gone:
                _log("STALE %s: %d unsent draft(s) cancelled by message %s" % (ck, len(gone), seq))
    finally:
        c.close()
    for did, k in gone:
        _on_cancel(did, k, "a newer message from them arrived before it was sent")
    if d == "in" and recv_t:
        lat(channel_of(ck), ck, "ingest", (now - float(recv_t)) * 1000, path=path)
    return seq, False


def _on_cancel(did, kind, why):
    """a cancelled hand draft that mirrors a Facebook/Instagram order -> that order is void too (never sent stale)"""
    hook = _CFG.get("on_cancel")
    try:
        if hook:
            return hook(did, kind, why)
        if str(kind or "").startswith("fb_order:") and not _CFG["db"]:
            __import__("kino_fb").void_order(kind.split(":", 1)[1], why)
    except Exception as e:
        _log("cancel hook error %s" % str(e)[:150])


def mark_history(ckey, state, note="", path=None):
    """complete | partial | missing (a fetch failed: never treat it as 'no history')"""
    c = _db(path)
    try:
        c.execute("INSERT OR REPLACE INTO history(ckey,state,note,t) VALUES(?,?,?,?)", (ckey, state, str(note)[:300], time.time()))
    finally:
        c.close()


def history_state(ckey, path=None):
    c = _db(path)
    try:
        r = c.execute("SELECT state, note FROM history WHERE ckey=?", (ckey,)).fetchone()
        n = c.execute("SELECT COUNT(*) FROM msgs WHERE ckey=?", (ckey,)).fetchone()[0]
    finally:
        c.close()
    if r:
        return r[0], r[1]
    return ("partial", "") if n else ("unknown", "")


def messages(ckeys, n=TRANSCRIPT_N, path=None):
    if not ckeys:
        return []
    c = _db(path)
    try:
        q = "SELECT seq,ckey,channel,ext_id,dir,text,t,status,via FROM msgs WHERE ckey IN (%s) ORDER BY t DESC, seq DESC LIMIT ?" % (
            ",".join("?" * len(ckeys)))
        R = c.execute(q, list(ckeys) + [int(n)]).fetchall()
    finally:
        c.close()
    keys = ("seq", "ckey", "channel", "ext_id", "dir", "text", "t", "status", "via")
    return [dict(zip(keys, r)) for r in reversed(R)]


def current_turn(ckey, path=None):
    """their messages since his last sent words on this identity (a burst = one turn), oldest first"""
    c = _db(path)
    try:
        last = c.execute("SELECT MAX(seq) FROM msgs WHERE ckey=? AND dir='out' AND status IN ('sent','delivered')",
                         (ckey,)).fetchone()[0] or 0
        R = c.execute("SELECT seq,text,t FROM msgs WHERE ckey=? AND dir='in' AND seq>? ORDER BY seq", (ckey, last)).fetchall()
    finally:
        c.close()
    return [{"seq": r[0], "text": r[1], "t": r[2]} for r in R]


def last_seq(ckey, direction="in", path=None):
    c = _db(path)
    try:
        return c.execute("SELECT MAX(seq) FROM msgs WHERE ckey=? AND dir=?", (ckey, direction)).fetchone()[0] or 0
    finally:
        c.close()


def opt_out(ckey, scope="all", why="", path=None):
    c = _db(path)
    try:
        c.execute("INSERT OR REPLACE INTO optout(ckey,scope,why,t) VALUES(?,?,?,?)", (ckey, scope, str(why)[:200], time.time()))
    finally:
        c.close()
    _log("OPT-OUT %s (%s)" % (ckey, scope))


def opted_out(ckey, scope="all", path=None):
    c = _db(path)
    try:
        R = {r[0] for r in c.execute("SELECT scope FROM optout WHERE ckey=?", (ckey,))}
    finally:
        c.close()
    return "all" in R or scope in R


def set_pref(person, channel=None, tz_off_min=None, path=None):
    c = _db(path)
    try:
        r = c.execute("SELECT channel, tz_off_min FROM prefs WHERE person=?", (person,)).fetchone() or (None, None)
        c.execute("INSERT OR REPLACE INTO prefs(person,channel,tz_off_min,t) VALUES(?,?,?,?)",
                  (person, channel or r[0], r[1] if tz_off_min is None else int(tz_off_min), time.time()))
    finally:
        c.close()


def pref(person, path=None):
    c = _db(path)
    try:
        r = c.execute("SELECT channel, tz_off_min FROM prefs WHERE person=?", (person,)).fetchone()
    finally:
        c.close()
    return {"channel": r[0], "tz_off_min": r[1]} if r else {"channel": None, "tz_off_min": None}


# ------------------------------------------------------------------------------------------------ context
def context(ckey, n=TRANSCRIPT_N, path=None, uid_of=None, resolve=None, keys_of=None):
    """everything his reply core needs about this person, whichever channel they write on"""
    t0 = time.time()
    person = person_of(ckey, uid_of=uid_of, resolve=resolve)
    ids = identities(person, keys_of=keys_of, path=path, uid_of=uid_of, resolve=resolve)
    if ckey not in ids:
        ids.append(ckey)
    M = messages(ids, n, path)
    hs, hnote = history_state(ckey, path)
    turn = current_turn(ckey, path)
    out = {"person": person, "ckey": ckey, "channel": channel_of(ckey), "identities": ids, "transcript": M,
           "history": hs, "history_note": hnote, "turn": turn, "opted_out": opted_out(ckey, path=path),
           "known": bool(M) or hs in ("partial", "missing") or str(person).startswith("app:")}
    lat(channel_of(ckey), ckey, "context", (time.time() - t0) * 1000, path=path)
    return out


def _hm(t):
    return time.strftime("%d/%m %H:%M", time.gmtime(float(t or 0)))


def block(ctx, budget=9000):
    """the context as plain facts for his prompt (no style rules: those are his own)"""
    L = []
    if ctx["identities"] and len(ctx["identities"]) > 1:
        L.append("THIS PERSON ON OTHER CHANNELS TOO (linked on evidence): %s" % ", ".join(
            channel_of(k) for k in ctx["identities"] if k != ctx["ckey"]))
    if ctx["history"] == "missing":
        L.append("HISTORY NOT AVAILABLE RIGHT NOW (%s): you HAVE talked with them before - this is not a first meeting. Do "
                 "not introduce yourself again or re-ask what they may have told you; work from what is below and say "
                 "plainly you are picking the thread back up if you need a detail." % (ctx["history_note"] or "fetch failed"))
    elif ctx["history"] == "partial" and not ctx["transcript"]:
        L.append("ONLY PART OF YOUR HISTORY WITH THEM IS HERE - do not treat this as a first meeting.")
    if ctx["transcript"]:
        rows = []
        for m in ctx["transcript"]:
            st = "" if m["status"] in ("received", "sent", "delivered") else " [%s]" % m["status"]
            rows.append("[%s %s] %s%s: %s" % (_hm(m["t"]), m["channel"], "them" if m["dir"] == "in" else "you", st,
                                              " ".join(str(m["text"]).split())[:600]))
        txt = "\n".join(rows)
        while len(txt) > budget and len(rows) > 4:
            rows = rows[1:]
            txt = "\n".join(rows)
        L.append("YOUR CONVERSATION WITH THEM, ALL CHANNELS (UTC, newest last; failed or unsent lines are marked):\n" + txt)
    if len(ctx["turn"]) > 1:
        L.append("THEIR CURRENT TURN IS %d MESSAGES IN A ROW (above, after your last words): answer the whole turn as one "
                 "reply, their latest question first." % len(ctx["turn"]))
    return "\n\n".join(L)


def waiting_block(hours=72, n=6, channels=HAND_CHANNELS, path=None, now=None, budget=9000):
    """for his coordination round: the private threads a hand relays where THEY wrote last (waiting for him), each the
    whole thread - so he answers a person with everything they said, never a fragment"""
    now = now or time.time()
    if not os.path.exists(path or _CFG["db"] or DB):      # nothing ingested yet (and a read never creates the store)
        return ""
    c = _db(path)
    try:
        R = c.execute("SELECT ckey, MAX(seq), MAX(t) FROM msgs WHERE channel IN (%s) AND t>? GROUP BY ckey ORDER BY MAX(t) DESC"
                      % ",".join("?" * len(channels)), list(channels) + [now - hours * 3600]).fetchall()
    finally:
        c.close()
    L = []
    for ck, mx, _t in R:
        turn = current_turn(ck, path)
        if not turn:
            continue
        ctx = context(ck, path=path)
        L.append("--- %s (%d message(s) from them since your last words)\n%s" % (ck, len(turn), block(ctx, budget // max(1, n))))
        if len(L) >= n:
            break
    if not L:
        return ""
    return ("\nPRIVATE CONVERSATIONS WAITING FOR YOU (Instagram / Messenger threads a hand relays; the whole thread, both "
            "sides; answer the person through the hand's usual order, as one reply to everything they said since your last "
            "words):\n" + "\n".join(L) + "\n")


# ------------------------------------------------------------------------------------------------ the turn
def _plock(person):
    with _TL:
        return _PLOCKS.setdefault(person, threading.RLock())


def coalesce(ckey, my_seq, path=None, quiet_s=None, max_s=None, sleep=time.sleep, clock=time.time):
    """wait for the burst to settle. -> True if THIS call answers the turn; False if a newer message arrived (its own call
    will answer the whole turn, this one steps aside)."""
    q = BURST_QUIET_S if quiet_s is None else quiet_s
    mx = BURST_MAX_S if max_s is None else max_s
    t0 = clock()
    while True:
        if last_seq(ckey, "in", path) > my_seq:
            return False
        c = _db(path)
        try:
            lt = c.execute("SELECT ingest_t FROM msgs WHERE seq=?", (my_seq,)).fetchone()
        finally:
            c.close()
        if not lt or clock() - float(lt[0]) >= q or clock() - t0 >= mx:
            return last_seq(ckey, "in", path) <= my_seq
        sleep(0.25)


def answered(ckey, seq, path=None):
    """his words already went out after this message (a replay of an answered message must not get a second reply)"""
    c = _db(path)
    try:
        return bool(c.execute("SELECT 1 FROM msgs WHERE ckey=? AND dir='out' AND seq>? AND status IN ('sent','delivered') "
                              "LIMIT 1", (ckey, int(seq))).fetchone())
    finally:
        c.close()


def still_fresh(ckey, based_on, path=None):
    """nothing newer from them since the reply was written on based_on"""
    return last_seq(ckey, "in", path) <= int(based_on or 0)


def run_turn(channel, ident, compose, my_seq, path=None, quiet_s=None, max_s=None, uid_of=None, resolve=None, keys_of=None,
             sleep=time.sleep, clock=time.time):
    """the one reply path: coalesce -> per-person lock -> context -> his own compose(ctx) -> fresh? -> words or ''.
    compose(ctx) -> his text. Returns {"say", "ctx", "why"}; say='' means nothing must be sent from this call."""
    ck = ckey_of(channel, ident)
    t0 = clock()
    if not coalesce(ck, my_seq, path, quiet_s, max_s, sleep=sleep, clock=clock):
        return {"say": "", "ctx": None, "why": "newer message: answered by the later call"}
    person = person_of(ck, uid_of=uid_of, resolve=resolve)
    with _plock(person):
        if last_seq(ck, "in", path) > my_seq:
            return {"say": "", "ctx": None, "why": "newer message: answered by the later call"}
        if answered(ck, my_seq, path):
            return {"say": "", "ctx": None, "why": "already answered (a replayed or doubled message)"}
        based = last_seq(ck, "in", path)
        ctx = context(ck, path=path, uid_of=uid_of, resolve=resolve, keys_of=keys_of)
        if ctx["opted_out"]:
            return {"say": "", "ctx": ctx, "why": "opted out"}
        tm = time.time()
        say = compose(ctx) or ""
        lat(channel_of(ck), ck, "model", (time.time() - tm) * 1000, path=path)
        if not still_fresh(ck, based, path):
            _log("STALE %s: reply written on %s dropped, newer message arrived" % (ck, based))
            return {"say": "", "ctx": ctx, "why": "stale: newer message arrived while writing"}
        if say:
            ingest(channel, ident, say, direction="out", via="self", status="sent", path=path,
                   meta={"based_on": based, "person": person if person != ck else None})
            lat(channel_of(ck), ck, "total", (clock() - t0) * 1000, path=path)
        return {"say": say, "ctx": ctx, "why": ""}


# ------------------------------------------------------------------------------------------------ hands (Muse / Dot)
def sync_thread(agent, channel, ident, msgs, complete=False, path=None, now=None):
    """a hand brings the thread as the channel shows it: [{id, dir: in|out, t (epoch or ISO), text}] -> counts.
    Same ids twice = one message. A failed fetch is sent as complete=false + error -> history 'missing'."""
    now = now or time.time()
    ch = str(channel or "").lower()
    if ch not in CHANNELS:
        return {"error": "unknown channel %s (one of %s)" % (ch, ", ".join(CHANNELS))}
    new = dup = 0
    for m in msgs or []:
        if not isinstance(m, dict) or not str(m.get("text") or "").strip() or not m.get("id"):
            continue
        t = _when(m.get("t") or m.get("time") or m.get("created"))
        _s, d = ingest(ch, ident, m["text"], ext_id=m["id"], t=t, direction=m.get("dir") or "in", via=agent,
                       status=m.get("status"), path=path, recv_t=now if (m.get("dir") or "in") == "in" else None)
        dup += d
        new += (not d)
    ck = ckey_of(ch, ident)
    mark_history(ck, "complete" if complete else "partial", "synced by %s" % agent, path=path)
    _log("SYNC %s by %s: %d new, %d already known" % (ck, agent, new, dup))
    turn = current_turn(ck, path)
    if new and turn and ON_INBOUND.get("fn"):
        # 2026-12-26 (owner: the full Kino on every channel): new words from them on a hand channel -> the app's one-mind
        # turn answers in the background; its words become a draft for the hands (claim + review at send time)
        threading.Thread(target=_inbound, args=(ON_INBOUND["fn"], agent, ch, ident, turn), daemon=True).start()
    return {"ckey": ck, "new": new, "duplicates": dup, "unanswered": len(turn)}


ON_INBOUND = {"fn": None}       # set by the app (owl_app_server.outside_hand_turn); None in tests unless a test sets it


def _inbound(fn, agent, ch, ident, turn):
    try:
        fn(agent, ch, ident, turn)
    except Exception as e:
        _log("INBOUND TURN ERROR %s:%s %r" % (ch, ident, e))


def history_failed(agent, channel, ident, why, path=None):
    ck = ckey_of(channel, ident)
    mark_history(ck, "missing", "%s could not fetch it: %s" % (agent, str(why)[:200]), path=path)
    return {"ckey": ck, "history": "missing"}


def _when(x):
    if isinstance(x, (int, float)):
        return float(x)
    try:
        import calendar
        s = str(x).replace("Z", "").split(".")[0]
        return float(calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")))
    except Exception:
        return time.time()


def sha(text):
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()


def draft_for_hand(channel, ident, text, hand="muse", based_on=None, kind="reply", event_key=None, why="", path=None,
                   supersede=True):
    """Kino's EXACT approved words for a hand to send -> draft id (status approved). based_on = the last inbound seen.
    2026-12-26 (production crossing 2986c869: an approved older text went out after a newer one replaced it): a new draft
    for the same person SUPERSEDES every earlier unsent one (approved / claimed) - those can never be claimed or sent."""
    ck = ckey_of(channel, ident)
    b = last_seq(ck, "in", path) if based_on is None else int(based_on)
    now = time.time()
    c = _db(path)
    try:
        dup = c.execute("SELECT id FROM drafts WHERE ckey=? AND text=? AND status IN ('approved','claimed','sent','delivered')",
                        (ck, text)).fetchone()
        if dup:
            return dup[0]
        old = []
        if supersede:
            old = c.execute("SELECT id, kind FROM drafts WHERE ckey=? AND status IN ('draft','approved','held','claimed')",
                            (ck,)).fetchall()
        cur = c.execute("INSERT INTO drafts(ckey,person,channel,text,based_on,status,hand,kind,event_key,created,updated,why) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (ck, person_of(ck), channel_of(ck), text, b, "approved", hand, kind,
                                                           event_key, now, now, str(why)[:300]))
        did = cur.lastrowid
        for oid, _k in old:
            c.execute("UPDATE drafts SET status='superseded', why=?, updated=? WHERE id=?",
                      ("replaced by draft %d" % did, now, oid))
    finally:
        c.close()
    for oid, k in old:
        _log("SUPERSEDED %s: draft %d replaced by %d" % (ck, oid, did))
        _on_cancel(oid, k, "replaced by a newer text (draft %d)" % did)
    return did


def latest_draft(ckey, path=None):
    c = _db(path)
    try:
        r = c.execute("SELECT id FROM drafts WHERE ckey=? AND status IN ('approved','claimed','held') ORDER BY id DESC LIMIT 1",
                      (ckey,)).fetchone()
    finally:
        c.close()
    return r[0] if r else None


CLAIM_MAX_AGE_S = 24 * 3600


def claim(hand, did, digest, path=None, now=None, review=None):
    """the hand, IMMEDIATELY before sending: may I send draft <id> with text hash <digest>? -> (200, {text}) once, or
    (409, why + the latest draft). Compare-and-swap on: the exact text (hash), still the latest draft for that person, not
    cancelled / superseded / already claimed, nothing newer from them since it was written, not too old, review passed."""
    now = now or time.time()
    c = _db(path)
    try:
        r = c.execute("SELECT ckey,text,status,hand,based_on,created,kind FROM drafts WHERE id=?", (int(did),)).fetchone()
    finally:
        c.close()
    if not r:
        return 404, {"error": "no such draft"}
    ck, text, st, h, based, created, kind = r
    if h != hand:
        return 403, {"error": "this draft is not yours"}
    latest = latest_draft(ck, path)

    def no(why):
        _log("CLAIM REFUSED %s draft %s by %s: %s" % (ck, did, hand, why))
        return 409, {"error": why, "send": False, "latest_draft": latest if latest != int(did) else None}
    if str(digest or "") != sha(text):
        return no("the text hash does not match this draft - send only the exact current text")
    if st == "superseded":
        return no("superseded by a newer text - do NOT send this one")
    if st == "cancelled":
        return no("cancelled (a newer message from them, or replaced) - do NOT send")
    if st == "claimed":
        return no("already claimed once - one send per draft; report its result")
    if st in ("sent", "delivered", "failed"):
        return no("already %s" % st)
    if latest and latest != int(did):
        return no("a newer draft exists for this person - do NOT send this one")
    if not still_fresh(ck, based, path):
        _cancel(int(did), "newer message from them", path)
        _on_cancel(int(did), kind, "a newer message from them arrived before it was sent")
        return no("they wrote again after this text was written - it is stale; Kino answers the whole new turn")
    if now - float(created) > CLAIM_MAX_AGE_S:
        return no("older than 24 h - ask Kino for a fresh text")
    try:
        rv = review or _CFG.get("review") or (lambda **k: __import__("importlib").reload(__import__("kino_review")).gate(**k))
        verdict, note = rv(to=ck, subject="", body=text, why="hand send (%s)" % hand, channel=channel_of(ck))
    except Exception as e:
        verdict, note = "held", "review unavailable: %s" % str(e)[:120]
    if verdict != "go":
        return 409, {"error": "held by review: %s" % str(note)[:300], "send": False, "retry_later": True}
    c = _db(path)
    try:                                       # the swap: only one claim can win
        n = c.execute("UPDATE drafts SET status='claimed', updated=? WHERE id=? AND status='approved'", (now, int(did))).rowcount
    finally:
        c.close()
    if not n:
        return no("changed while checking - fetch again")
    _log("CLAIMED %s draft %s by %s" % (ck, did, hand))
    return 200, {"send": True, "id": int(did), "channel": channel_of(ck), "ident": ck.split(":", 1)[1], "text": text,
                 "rule": "send exactly this, once, now; then POST conv/outbox/%s/result" % did}


def mark_kind(kind, status, path=None):
    """a draft known by its source (fb_order:<id>) went out by the old path -> its state here too"""
    c = _db(path)
    try:
        return c.execute("UPDATE drafts SET status=?, updated=? WHERE kind=? AND status IN ('draft','approved','queued','claimed')",
                         (status, time.time(), kind)).rowcount
    finally:
        c.close()


def outbox(hand, path=None):
    """what this hand may send now: approved, still fresh (nothing newer from them since), oldest first"""
    c = _db(path)
    try:
        R = c.execute("SELECT id,ckey,channel,text,based_on,kind,created FROM drafts WHERE hand=? AND status='approved' "
                      "AND COALESCE(kind,'') NOT LIKE 'fb_order:%' ORDER BY id", (hand,)).fetchall()   # those go by her orders file
    finally:
        c.close()
    out = []
    for r in R:
        if not still_fresh(r[1], r[4], path):
            _cancel(r[0], "newer message from them", path)
            continue
        out.append({"id": r[0], "ckey": r[1], "channel": r[2], "ident": r[1].split(":", 1)[1], "text": r[3],
                    "based_on": r[4], "kind": r[5], "created": r[6], "sha256": sha(r[3]),
                    "rule": "right before sending POST conv/drafts/%d/claim {sha256}; send only on 200, exactly once; then "
                            "POST conv/outbox/%d/result" % (r[0], r[0])})
    return out


def _cancel(did, why, path=None):
    c = _db(path)
    try:
        c.execute("UPDATE drafts SET status='cancelled', why=?, updated=? WHERE id=?", (why, time.time(), did))
    finally:
        c.close()


def hand_result(hand, did, status, ext_id=None, error="", path=None, now=None):
    """the hand reports: sent | delivered | failed -> the same history (and the event ledger)"""
    now = now or time.time()
    c = _db(path)
    try:
        r = c.execute("SELECT ckey,text,status,hand,attempts,event_key,person,created FROM drafts WHERE id=?", (did,)).fetchone()
        if not r:
            return 404, {"error": "no such draft"}
        if r[3] != hand:
            return 403, {"error": "this draft is not yours"}
        st = {"sent": "sent", "delivered": "delivered", "failed": "failed"}.get(str(status))
        if not st:
            return 400, {"error": "status: sent | delivered | failed"}
        if r[2] in ("cancelled", "superseded"):
            if st == "failed":
                return 409, {"error": "%s before sending - do not send it" % r[2]}
            crossing = True                    # it WENT OUT although void: the history must say so (a defect, never hidden)
        else:
            crossing = False
        att = int(r[4] or 0) + (st == "failed")
        nst = st if st != "failed" else ("approved" if att < 3 else "failed")
        if crossing:
            nst = "sent_void"
        c.execute("UPDATE drafts SET status=?, attempts=?, ext_id=COALESCE(?,ext_id), why=?, updated=? WHERE id=?",
                  (nst, att, ext_id, str(error)[:300], now, did))
    finally:
        c.close()
    ch, ident = r[0].split(":", 1)
    ingest(ch, ident, r[1], ext_id=ext_id or "draft-%d" % did, direction="out", via=hand,
           status={"sent": "sent", "delivered": "delivered"}.get(st, "failed" if nst == "failed" else "retry"), path=path,
           meta={"draft": did, "crossing": True} if crossing else {"draft": did})
    if crossing:
        _log("CROSSING %s: draft %d was %s but %s reports it %s - recorded as sent (void)" % (r[0], did, r[2], hand, st))
        return 200, {"id": did, "status": "sent_void", "warning": "this text had been %s - it is recorded as sent; claim "
                                                                    "every text right before sending" % r[2]}
    if st != "failed":
        lat(ch, r[0], "delivery", (now - float(r[7])) * 1000, path=path)
    if r[5]:
        ledger_update(r[6], r[5], {"sent": "sent", "delivered": "delivered"}.get(st, "retry" if nst == "approved" else "blocked"),
                      why=error or "", path=path)
    return 200, {"id": did, "status": nst, "attempts": att}


# ------------------------------------------------------------------------------------------------ proactive
BASES = ("requested", "agreed_reminder", "consented", "delivery")   # what makes a proactive message theirs to receive


def _paris_off(now):
    """Paris offset in minutes (CET/CEST: last Sunday of March / October, 01:00 UTC)"""
    y = time.gmtime(now).tm_year
    import calendar

    def last_sun(m):
        d = max(w for w in range(1, 32) if _valid(y, m, w) and calendar.weekday(y, m, w) == 6)
        return calendar.timegm((y, m, d, 1, 0, 0))
    return 120 if last_sun(3) <= now < last_sun(10) else 60


def _valid(y, m, d):
    try:
        time.strptime("%d-%d-%d" % (y, m, d), "%Y-%m-%d")
        return True
    except ValueError:
        return False


def _local_hour(off_min, now):
    return int(time.gmtime(now + int(off_min) * 60).tm_hour)


def _window_ok(ck, now, path=None):
    w = CHANNELS.get(channel_of(ck), {}).get("window_h")
    if not w:
        return True
    c = _db(path)
    try:
        lt = c.execute("SELECT MAX(t) FROM msgs WHERE ckey=? AND dir='in'", (ck,)).fetchone()[0]
    finally:
        c.close()
    return bool(lt) and now - float(lt) < w * 3600


def choose_channel(person, urgent=False, now=None, path=None, keys_of=None):
    """-> (ckey, '') or (None, why). One channel: their preference, else the one they used last; filtered by opt-outs and
    the channel's own window."""
    now = now or time.time()
    ids = identities(person, keys_of=keys_of, path=path)
    p = pref(person, path)
    c = _db(path)
    try:
        last = {ck: (c.execute("SELECT MAX(t) FROM msgs WHERE ckey=? AND dir='in'", (ck,)).fetchone()[0] or 0) for ck in ids}
    finally:
        c.close()
    order = sorted(ids, key=lambda k: (channel_of(k) != (p["channel"] or ""), -float(last.get(k) or 0)))
    whys = []
    for ck in order:
        if opted_out(ck, "proactive", path):
            whys.append("%s: opted out" % channel_of(ck))
            continue
        if not last.get(ck) and channel_of(ck) != "app":
            whys.append("%s: they never wrote there" % channel_of(ck))
            continue
        if not _window_ok(ck, now, path):
            whys.append("%s: outside its messaging window" % channel_of(ck))
            continue
        return ck, ""
    return None, "; ".join(whys) or "no channel for this person"


def notify(person, event_key, text, basis, kind="update", urgent=False, now=None, path=None, keys_of=None, send=None):
    """a proactive event for a person -> the ledger decides once: sent / queued for a hand / held (with the reason).
    The same event_key twice = the first decision (never a second channel)."""
    now = now or time.time()
    c = _db(path)
    try:
        r = c.execute("SELECT status, channel, why FROM events WHERE person=? AND event_key=?", (person, event_key)).fetchone()
    finally:
        c.close()
    if r and r[0] not in ("held",):
        return {"status": r[0], "channel": r[1], "why": r[2], "duplicate": True}
    if basis not in BASES:
        return _ledger(person, event_key, kind, basis, text, urgent, "held", None, None,
                       "no basis: answering their messages is not consent for unrelated outreach", now, path)
    ck, why = choose_channel(person, urgent, now, path, keys_of)
    if not ck:
        return _ledger(person, event_key, kind, basis, text, urgent, "held", None, None, why, now, path)
    if not urgent:
        off = pref(person, path)["tz_off_min"]
        known = off is not None
        h = _local_hour(off if known else _paris_off(now), now)
        if h >= QUIET_FROM or h < QUIET_TO:
            return _ledger(person, event_key, kind, basis, text, urgent, "held", channel_of(ck), ck,
                           ("their quiet hours (%02d h local)" % h) if known else
                           "quiet hours (%02d h Paris time - where they live is unknown, so Paris is assumed)" % h, now, path)
        c = _db(path)
        try:
            recent = c.execute("SELECT COUNT(*) FROM events WHERE person=? AND status IN ('sent','delivered','queued') AND t>?",
                               (person, now - PROACTIVE_GAP_S)).fetchone()[0]
        finally:
            c.close()
        if recent:
            return _ledger(person, event_key, kind, basis, text, urgent, "held", channel_of(ck), ck,
                           "one proactive message per 12 h", now, path)
    ch, ident = ck.split(":", 1)
    if ch != "app":                            # an outside message he starts himself: the universal review, as every other
        try:
            rv = _CFG.get("review") or (lambda **k: __import__("importlib").reload(__import__("kino_review")).gate(**k))
            verdict, rnote = rv(to=ck, subject="", body=text, why="%s (%s)" % (kind, basis), channel=ch)
        except Exception as e:
            verdict, rnote = "held", "review unavailable: %s" % str(e)[:120]
        if verdict != "go":
            return _ledger(person, event_key, kind, basis, text, urgent, "held", ch, ck, "review: " + str(rnote)[:200], now,
                           path)
    if ch in HAND_CHANNELS:
        did = draft_for_hand(ch, ident, text, hand="muse", kind="proactive", event_key=event_key, path=path)
        return _ledger(person, event_key, kind, basis, text, urgent, "queued", ch, ck, "a hand sends it", now, path, did)
    ok, err = (send or _send_native)(ck, text)
    if ok:
        ingest(ch, ident, text, direction="out", via="self", status="sent", path=path, meta={"event": event_key})
    return _ledger(person, event_key, kind, basis, text, urgent, "sent" if ok else "blocked", ch, ck,
                   "" if ok else str(err)[:200], now, path)


def _ledger(person, ek, kind, basis, text, urgent, status, ch, ck, why, now, path, draft=None):
    c = _db(path)
    try:
        c.execute("INSERT OR REPLACE INTO events(person,event_key,kind,basis,text,urgent,status,channel,ckey,why,draft,t,updated) "
                  "VALUES(?,?,?,?,?,?,?,?,?,?,?,COALESCE((SELECT t FROM events WHERE person=? AND event_key=?),?),?)",
                  (person, ek, kind, basis, str(text)[:4000], int(bool(urgent)), status, ch, ck, why, draft, person, ek, now, now))
    finally:
        c.close()
    _log("EVENT %s %s -> %s %s %s" % (person, ek, status, ch or "-", why))
    return {"status": status, "channel": ch, "why": why, "duplicate": False}


def ledger_update(person, event_key, status, why="", path=None):
    c = _db(path)
    try:
        c.execute("UPDATE events SET status=?, why=?, updated=? WHERE person=? AND event_key=?",
                  (status, why, time.time(), person, event_key))
    finally:
        c.close()


def delivered(person, event_key, path=None):
    """a mission counts as done for them only on: 'delivered' / 'sent' (with the record) or a named blocker"""
    c = _db(path)
    try:
        r = c.execute("SELECT status, why FROM events WHERE person=? AND event_key=?", (person, event_key)).fetchone()
    finally:
        c.close()
    if not r:
        return {"done": False, "state": "not planned"}
    if r[0] in ("sent", "delivered"):
        return {"done": True, "state": r[0]}
    if r[0] == "blocked":
        return {"done": True, "state": "blocked", "blocker": r[1]}
    return {"done": False, "state": r[0], "why": r[1]}


def _send_native(ck, text):
    ch, ident = ck.split(":", 1)
    if ch == "telegram":
        return __import__("kino_clients")._send(ident, text)
    if ch == "whatsapp":
        return __import__("kino_clients")._send("wa:" + ident, text)
    return False, "%s: proactive sending goes through that channel's own path" % ch


def send_failed(channel, ident, text, err="", path=None):
    """the channel refused his reply: the history says failed (never 'sent'), the retry round tries again"""
    ck = ckey_of(channel, ident)
    c = _db(path)
    try:
        r = c.execute("SELECT seq, meta FROM msgs WHERE ckey=? AND dir='out' AND text=? ORDER BY seq DESC LIMIT 1",
                      (ck, str(text)[:8000])).fetchone()
        if r:
            m = json.loads(r[1] or "{}")
            m.update(error=str(err)[:200], attempts=int(m.get("attempts") or 0) + 1)
            c.execute("UPDATE msgs SET status='failed', meta=? WHERE seq=?", (json.dumps(m, ensure_ascii=False), r[0]))
    finally:
        c.close()
    _log("SEND FAILED %s: %s" % (ck, str(err)[:200]))
    return bool(r)


def retry_round(now=None, path=None, send=None, max_attempts=3):
    """failed replies on native channels, younger than an hour, still the last word (nothing newer from them) -> again"""
    now = now or time.time()
    c = _db(path)
    try:
        R = c.execute("SELECT seq, ckey, text, meta FROM msgs WHERE dir='out' AND status='failed' AND t>?",
                      (now - 3600,)).fetchall()
    finally:
        c.close()
    n = 0
    for seq, ck, text, meta in R:
        m = json.loads(meta or "{}")
        if channel_of(ck) in HAND_CHANNELS or int(m.get("attempts") or 0) >= max_attempts or last_seq(ck, "in", path) > seq:
            continue
        ok, err = (send or _send_native)(ck, text)
        m.update(attempts=int(m.get("attempts") or 0) + (0 if ok else 1), error="" if ok else str(err)[:200])
        c = _db(path)
        try:
            c.execute("UPDATE msgs SET status=?, meta=? WHERE seq=?", ("sent" if ok else "failed", json.dumps(m), seq))
        finally:
            c.close()
        n += bool(ok)
        _log("RETRY %s -> %s" % (ck, "sent" if ok else err))
    return n


def held_round(now=None, path=None, keys_of=None, send=None):
    """held events are tried again when their reason may have passed (quiet hours, rate limit, window)"""
    now = now or time.time()
    c = _db(path)
    try:
        R = c.execute("SELECT person,event_key,text,basis,kind,urgent,why FROM events WHERE status='held' AND updated<? "
                      "AND t>?", (now - 900, now - 7 * 86400)).fetchall()
    finally:
        c.close()
    n = 0
    for p, ek, tx, b, k, u, why in R:
        if str(why).startswith("no basis"):
            continue
        n += notify(p, ek, tx, b, k, bool(u), now, path, keys_of, send)["status"] in ("sent", "queued")
    return n


# ------------------------------------------------------------------------------------------------ latency
def lat(channel, ckey, stage, ms, path=None):
    try:
        c = _db(path)
        try:
            c.execute("INSERT INTO lat(channel,ckey,stage,ms,t) VALUES(?,?,?,?,?)", (channel, ckey, stage, float(ms), time.time()))
        finally:
            c.close()
    except Exception:
        pass


def _pct(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    i = min(len(xs) - 1, max(0, int(round(p / 100.0 * (len(xs) - 1)))))
    return round(xs[i] / 1000.0, 2)


def latency(days=7, path=None, now=None, skip_test=True):
    """{channel: {stage: {n, p50_s, p95_s}}} - measured, never estimated"""
    now = now or time.time()
    c = _db(path)
    try:
        R = c.execute("SELECT channel, stage, ms, ckey FROM lat WHERE t>?", (now - days * 86400,)).fetchall()
    finally:
        c.close()
    out = {}
    for ch, st, ms, ck in R:
        if skip_test and ("test" in str(ck).lower() or "example" in str(ck).lower()):
            continue
        out.setdefault(ch, {}).setdefault(st, []).append(ms)
    return {ch: {st: {"n": len(v), "p50_s": _pct(v, 50), "p95_s": _pct(v, 95)} for st, v in S.items()} for ch, S in out.items()}


def report(days=7, path=None, now=None):
    """for kino_comreport: per channel - conversations, messages in/out, failed sends, stale drafts, held/sent events,
    latency; plus the capability matrix"""
    now = now or time.time()
    since = now - days * 86400
    if not os.path.exists(path or _CFG["db"] or DB):
        return {"days": days, "channels": {}, "proactive_events": {}, "history_states": {}, "latency": {},
                "capabilities": CHANNELS, "note": "no conversation stored yet"}
    c = _db(path)
    try:
        M = c.execute("SELECT channel, dir, status, COUNT(*), COUNT(DISTINCT ckey) FROM msgs WHERE t>? GROUP BY channel, dir, status",
                      (since,)).fetchall()
        D = c.execute("SELECT channel, status, COUNT(*) FROM drafts WHERE created>? GROUP BY channel, status", (since,)).fetchall()
        E = c.execute("SELECT status, COUNT(*) FROM events WHERE t>? GROUP BY status", (since,)).fetchall()
        H = c.execute("SELECT state, COUNT(*) FROM history GROUP BY state").fetchall()
    finally:
        c.close()
    per = {}
    for ch, d, st, n, nk in M:
        x = per.setdefault(ch, {"in": 0, "out": 0, "failed": 0, "people": 0})
        x["in" if d == "in" else "out"] += n
        x["failed"] += n if st in ("failed", "retry") else 0
        x["people"] = max(x["people"], nk)
    for ch, st, n in D:
        per.setdefault(ch, {"in": 0, "out": 0, "failed": 0, "people": 0}).setdefault("drafts", {})[st] = n
    return {"days": days, "channels": per, "proactive_events": dict(E), "history_states": dict(H),
            "latency": latency(days, path, now), "capabilities": CHANNELS}


# ------------------------------------------------------------------------------------------------ loop (in the app)
_RUN = {"on": False}


def start():
    """idempotent: the app's conversation lane calls it; failed replies retried every 2 min, held proactive events every 10"""
    with _TL:
        if _RUN["on"]:
            return
        _RUN["on"] = True

    def loop():
        while True:
            time.sleep(120)
            try:
                retry_round()
            except Exception as e:
                _log("retry round error %s" % str(e)[:200])
            if int(time.time() / 120) % 5:
                continue
            try:
                held_round()
            except Exception as e:
                _log("held round error %s" % str(e)[:200])
    threading.Thread(target=loop, daemon=True, name="kino_conv").start()
