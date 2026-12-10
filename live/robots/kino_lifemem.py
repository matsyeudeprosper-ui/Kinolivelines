"""kino_lifemem.py (2026-12-09, owner amendment "Long-Term Relationship Continuity and Reciprocal Life Awareness" - roadmap
KINO_MASTER_ROADMAP.md, step S1). STORAGE IS NOT ATTENTION.

Before: what a friend carries about someone's life lived in kino_human3 with caps - 12 life threads, 30 days and gone, resolved
= deleted, 12 upcoming events asked once within 7 days. A member who shares hundreds of situations over years would lose the
important ones to the twelve newest. Here every significant situation is KEPT (no count cap, no expiry) and only a few are
brought into his attention each turn, chosen by meaning, time, importance and history - not by recency of insertion.

  situation   one per significant thing, any field of life: owner = them (the member's life) | kino (his own life) | us (the
              relationship). kind, status (active | dormant | resolved | recurring | superseded), sensitive, importance 1-5,
              certainty, source (said | inferred | verified), feeling, dated history of developments, the next development
              expected (prospective memory), when he last brought it up and how often, who he told (his own life, S3),
              member-forgotten flag (S5: a person can make him forget; the record is erased, a tombstone keeps the id).
  capture     from the paths that already read every message (kino_human3.from_read <- kino_read 'life_threads' / 'upcoming'):
              no extra model call. new -> a situation; update -> a dated development; resolved -> status resolved (kept).
  attention   attention(person, cue) -> the few situations worth having in mind NOW: meaning of the moment (kino_recall
              embeddings, local bge-m3), an expected development that is due, an important situation left untouched a long
              time, importance; something brought up in the last day sinks. Each comes with its history as INFORMATION
              ("you last brought it up on 12/03, they did not pick it up") - whether to mention it stays his judgement.
  dormancy    computed, never a deletion: an active situation nobody touched for DORMANT_D days reads as dormant; it comes back
              by meaning when the moment touches it.
  privacy     every read is scoped to ONE person id before anything is scored; nothing here joins two people (cross-person
              links live only in kino_relations, by consent). Sensitive situations are marked so in their own chat only.

UNIVERSAL THREADS (2026-12-09 owner amendment "Universal Thread Intelligence", roadmap T1-T8): a thread IS a situation here,
in any field (life, learning, research, debate, work, code, creation, Kino's own life) - same store, same attention, same
privacy scope. A title and a nature (free words, judged by the reading - no category list), TYPED history entries (ENTRY_KINDS:
a fact is never stored as an opinion; a revised position keeps the old one and the reason), links thread<->thread and
thread<->mission (missions stay in kino_missions, linked by meaning, never copied), status archived, the member's permissions
(ext.proactive False = only when they bring it up), progress only when a real count was reported. card() derives what the
thread holds from its history (no model call, no full-history pass at chat time); focus() = "Continue with Kino".
Kino's own threads live under person KINO_P; each entry carries ref = the person it was said with, so a member sees only
what was said with them or what is Kino's own verified life (ref "self") - never another member's conversation.

Switch kino_economy_config.json "life_memory": on | shadow | off (absent = shadow: captured and logged, the old block shown).
Store robots/kino_lifemem.sqlite (WAL, git-ignored). Log robots/kino_lifemem.log: ids and counts only, never the words.
"""
import io
import json
import os
import re
import sqlite3
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "kino_lifemem.sqlite")
LOG = os.path.join(HERE, "kino_lifemem.log")
CONFIG = os.path.join(HERE, "kino_economy_config.json")
HEAD = "THEIR LIFE, WHAT YOU CARRY FOR THEM"         # the same head kino_social.memfocus / kino_focus reserve a place for
DORMANT_D = 60                                        # untouched this long -> reads as dormant (still there, still findable)
ATTN_CAP = 5                                          # situations in mind at once (attention), whatever the store holds
KINDS = ("experience", "ongoing", "ambition", "family", "emotion", "decision", "difficulty", "milestone", "question",
         "interest", "shared", "work", "event")
STATUSES = ("active", "dormant", "resolved", "recurring", "superseded", "archived")
# typed entries of a thread's history (who = them | kino, kept on each entry). The kinds a reading may write:
ENTRY_KINDS = ("development", "milestone", "decision", "idea", "discovery", "fact", "position", "hypothesis", "unverified",
               "contradiction", "revised", "question", "answered", "demonstrated", "discussed", "mistake", "source", "stop",
               "next", "told", "purpose")
KINO_P = "__kino__"                                  # Kino's own threads (his interests, ambitions, discoveries, difficulties)
_LK = threading.RLock()
EMBED = None                                          # tests: a function texts -> list of vectors (or None)
DAY = 86400.0


def mode():
    try:
        v = json.load(io.open(CONFIG, encoding="utf-8")).get("life_memory", "shadow")
    except Exception:
        return "shadow"
    if v is False:
        return "off"
    v = str("shadow" if v is None else v).strip().lower()
    return v if v in ("on", "off", "shadow") else "shadow"


def _log(line):
    try:
        io.open(LOG, "a", encoding="utf-8").write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), line))
    except Exception:
        pass


def _db():
    c = sqlite3.connect(DB, timeout=15)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA busy_timeout=15000")
    c.execute("""CREATE TABLE IF NOT EXISTS sit (id TEXT PRIMARY KEY, person TEXT NOT NULL, owner TEXT NOT NULL DEFAULT 'them',
        kind TEXT, what TEXT, status TEXT NOT NULL DEFAULT 'active', sensitive INTEGER DEFAULT 0, importance REAL DEFAULT 3,
        certainty REAL DEFAULT 0.8, source TEXT DEFAULT 'said', feel TEXT DEFAULT '', t0 REAL, t REAL, expect_t REAL DEFAULT 0,
        expect_what TEXT DEFAULT '', raised_t REAL DEFAULT 0, raised_n INTEGER DEFAULT 0, ext TEXT DEFAULT '',
        forgotten INTEGER DEFAULT 0)""")
    c.execute("CREATE INDEX IF NOT EXISTS sit_p ON sit(person, forgotten, status)")
    c.execute("""CREATE TABLE IF NOT EXISTS hist (sid TEXT NOT NULL, t REAL NOT NULL, kind TEXT NOT NULL, text TEXT DEFAULT '')""")
    c.execute("CREATE INDEX IF NOT EXISTS hist_s ON hist(sid, t)")
    c.execute("""CREATE TABLE IF NOT EXISTS told (sid TEXT NOT NULL, person TEXT NOT NULL, t REAL NOT NULL, how TEXT DEFAULT '')""")
    c.execute("CREATE INDEX IF NOT EXISTS told_s ON told(sid, person)")
    c.execute("""CREATE TABLE IF NOT EXISTS link (a TEXT NOT NULL, b TEXT NOT NULL, kind TEXT DEFAULT '', t REAL)""")
    c.execute("CREATE INDEX IF NOT EXISTS link_a ON link(a)")
    c.execute("""CREATE TABLE IF NOT EXISTS focus (person TEXT PRIMARY KEY, sid TEXT, t REAL)""")
    # 2026-12-09 retrieval v2 (owner review point 1): the people a situation involves (canonical labels the reading gives:
    # an English role 'mother' and/or a first name 'marie'), and the people the conversation is about right now
    c.execute("""CREATE TABLE IF NOT EXISTS ent (sid TEXT NOT NULL, person TEXT NOT NULL, label TEXT NOT NULL, t REAL)""")
    c.execute("CREATE INDEX IF NOT EXISTS ent_p ON ent(person, label)")
    c.execute("CREATE INDEX IF NOT EXISTS ent_s ON ent(sid)")
    c.execute("""CREATE TABLE IF NOT EXISTS ment (person TEXT PRIMARY KEY, labels TEXT, t REAL)""")
    _cols(c, "sit", (("title", "TEXT DEFAULT ''"), ("nature", "TEXT DEFAULT ''")))
    _cols(c, "hist", (("who", "TEXT DEFAULT ''"), ("ref", "TEXT DEFAULT ''")))
    return c


def _cols(c, table, want):
    have = set(r[1] for r in c.execute("PRAGMA table_info(%s)" % table))
    for name, decl in want:
        if name not in have:
            c.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, name, decl))


def _row(r):
    k = ("id", "person", "owner", "kind", "what", "status", "sensitive", "importance", "certainty", "source", "feel", "t0", "t",
         "expect_t", "expect_what", "raised_t", "raised_n", "ext", "forgotten", "title", "nature")
    return dict(zip(k, r))


_COLS = "id, person, owner, kind, what, status, sensitive, importance, certainty, source, feel, t0, t, expect_t, expect_what, " \
        "raised_t, raised_n, ext, forgotten, title, nature"


def _new_id(c, person):
    n = c.execute("SELECT COUNT(*) FROM sit WHERE person=?", (person,)).fetchone()[0] + 1
    while True:
        sid = "s%d" % n
        if not c.execute("SELECT 1 FROM sit WHERE person=? AND id=?", (person, _gid(person, sid))).fetchone():
            return sid
        n += 1


def _gid(person, sid):
    """the stored key: one id space per person (the short id 's12' is what the reading sees, never another person's)"""
    return "%s/%s" % (person, sid)


def _short(gid):
    return gid.split("/", 1)[1] if "/" in gid else gid


def _clamp(v, lo, hi, d):
    try:
        return max(lo, min(hi, float(v)))
    except Exception:
        return d


# ------------------------------------------------------------------ writes
def add(person, what, kind="ongoing", owner="them", importance=3, sensitive=False, certainty=0.8, source="said", feel="",
        expect_t=0, expect_what="", t=None, status="active", ext=None, title="", nature=""):
    """a new situation / thread -> its short id"""
    t = float(t or time.time())
    what = " ".join(str(what or "").split())[:400]
    if not person or len(what) < 3:
        return ""
    kind = kind if kind in KINDS else "ongoing"
    status = status if status in STATUSES else "active"
    with _LK:
        c = _db()
        try:
            sid = _new_id(c, person)
            c.execute("INSERT INTO sit (" + _COLS + ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (_gid(person, sid), person, owner if owner in ("them", "kino", "us") else "them", kind, what, status,
                       1 if sensitive else 0, _clamp(importance, 1, 5, 3), _clamp(certainty, 0, 1, 0.8), str(source or "said")[:20],
                       str(feel or "")[:40], t, t, float(expect_t or 0), str(expect_what or "")[:200], 0.0, 0,
                       json.dumps(ext or {}, ensure_ascii=False), 0, " ".join(str(title or "").split())[:120],
                       " ".join(str(nature or "").split())[:120]))
            c.execute("INSERT INTO hist (sid, t, kind, text) VALUES (?,?,?,?)", (_gid(person, sid), t, "new", what))
            c.commit()
        finally:
            c.close()
    _log("NEW %s %s %s" % (person, sid, kind))
    _learn([(" ".join(str(title or "").split())[:120] + ": " + what) if title else what])
    return sid


def develop(person, sid, news="", status=None, t=None, importance=None, expect_t=None, expect_what=None, sensitive=None):
    """something about a situation changed or was spoken of again -> True if the situation exists (status resolved keeps it)"""
    t = float(t or time.time())
    g = _gid(person, sid)
    with _LK:
        c = _db()
        try:
            r = c.execute("SELECT status FROM sit WHERE id=? AND person=? AND forgotten=0", (g, person)).fetchone()
            if not r:
                return False
            sets, vals = ["t=MAX(t, ?)"], [t]
            if status in STATUSES and status != r[0]:
                sets.append("status=?")
                vals.append(status)
                c.execute("INSERT INTO hist (sid, t, kind, text) VALUES (?,?,?,?)", (g, t, "status", status))
            elif r[0] == "dormant" and status is None:
                sets.append("status='active'")           # spoken of again: awake
            if importance is not None:
                sets.append("importance=?")
                vals.append(_clamp(importance, 1, 5, 3))
            if expect_t is not None:
                sets.append("expect_t=?")
                vals.append(float(expect_t or 0))
            if expect_what is not None:
                sets.append("expect_what=?")
                vals.append(str(expect_what or "")[:200])
            if sensitive is not None:
                sets.append("sensitive=?")
                vals.append(1 if sensitive else 0)
            c.execute("UPDATE sit SET %s WHERE id=?" % ", ".join(sets), vals + [g])
            news = " ".join(str(news or "").split())[:300]
            if news:
                last = c.execute("SELECT text FROM hist WHERE sid=? AND kind='news' ORDER BY t DESC LIMIT 1", (g,)).fetchone()
                if not last or last[0] != news:
                    c.execute("INSERT INTO hist (sid, t, kind, text) VALUES (?,?,?,?)", (g, t, "news", news))
            c.commit()
        finally:
            c.close()
    _log("DEV %s %s %s" % (person, sid, status or "-"))
    _learn([news])
    return True


def raised(person, sids, t=None, how=""):
    """he brought these up in his reply (seen by meaning after the reply, kino_human3.note_said)"""
    t = float(t or time.time())
    with _LK:
        c = _db()
        try:
            for sid in sids:
                g = _gid(person, sid)
                c.execute("UPDATE sit SET raised_t=?, raised_n=raised_n+1 WHERE id=? AND person=?", (t, g, person))
                c.execute("INSERT INTO hist (sid, t, kind, text) VALUES (?,?,?,?)", (g, t, "raised", str(how or "")[:120]))
            c.commit()
        finally:
            c.close()
    for sid in sids:
        _log("RAISED %s %s" % (person, sid))


def forget(person, sid, by="member"):
    """the member (or the owner's privacy tools) asks him to forget it: the words are erased everywhere here, a tombstone keeps
    the id so nothing re-creates it from an old copy"""
    g = _gid(person, sid)
    with _LK:
        c = _db()
        try:
            words = [w for r in c.execute("SELECT what, title FROM sit WHERE id=? AND person=?", (g, person))  # 12-09: the
                     for w in (r[0], (r[1] + ": " + r[0]) if r[1] else "")] + \
                [r[0] for r in c.execute("SELECT text FROM hist WHERE sid=?", (g,))]
            n = c.execute("UPDATE sit SET what='', title='', nature='', expect_what='', feel='', ext='', forgotten=1 "
                          "WHERE id=? AND person=?",
                          (g, person)).rowcount
            c.execute("DELETE FROM hist WHERE sid=?", (g,))
            c.execute("DELETE FROM told WHERE sid=?", (g,))
            c.execute("DELETE FROM link WHERE a=? OR b=?", (g, g))
            c.execute("DELETE FROM ent WHERE sid=?", (g,))
            c.execute("DELETE FROM focus WHERE person=? AND sid=?", (person, sid))
            c.execute("INSERT INTO hist (sid, t, kind, text) VALUES (?,?,?,?)", (g, time.time(), "forgotten", by[:20]))
            c.commit()
        finally:
            c.close()
    _log("FORGOT %s %s by %s" % (person, sid, by))
    _purge_vectors(words)
    return bool(n)


def correct(person, sid, what):
    """the member corrects how it is held: the new wording becomes current, the old one stays in its history"""
    g = _gid(person, sid)
    what = " ".join(str(what or "").split())[:400]
    if len(what) < 3:
        return False
    with _LK:
        c = _db()
        try:
            r = c.execute("SELECT what FROM sit WHERE id=? AND person=? AND forgotten=0", (g, person)).fetchone()
            if not r:
                return False
            c.execute("INSERT INTO hist (sid, t, kind, text) VALUES (?,?,?,?)", (g, time.time(), "corrected", r[0]))
            c.execute("UPDATE sit SET what=?, t=MAX(t, ?) WHERE id=?", (what, time.time(), g))
            c.commit()
        finally:
            c.close()
    _log("CORRECTED %s %s" % (person, sid))
    return True


# ------------------------------------------------------------------ people (retrieval v2, 2026-12-09)
def _labels(v):
    """the reading's people ['mother:Marie', 'boss', 'Paul'] -> canonical labels {'mother', 'marie', 'boss', 'paul'}. The
    reading already gave the canonical form (an English role, a first name) - this only splits and lowercases, it judges
    no meaning"""
    out = []
    for p in (v if isinstance(v, list) else [v] if v else [])[:8]:
        for part in str(p or "").replace(";", ":").split(":")[:2]:
            w = " ".join(part.split()).strip(" .,'\"").lower()[:40]
            if 2 <= len(w) and w not in ("them", "kino", "they", "user", "the member", "none", "-") and w not in out:
                out.append(w)
    return out


def people(person, sid, labels, t=None):
    """the people this situation involves (added to, never replaced: a situation gathers the people it touches)"""
    L = _labels(labels)
    if not L:
        return 0
    g = _gid(person, sid)
    with _LK:
        c = _db()
        try:
            if not c.execute("SELECT 1 FROM sit WHERE id=? AND person=? AND forgotten=0", (g, person)).fetchone():
                return 0
            have = set(r[0] for r in c.execute("SELECT label FROM ent WHERE sid=?", (g,)))
            for lb in L:
                if lb not in have:
                    c.execute("INSERT INTO ent VALUES (?,?,?,?)", (g, person, lb, float(t or time.time())))
            c.commit()
        finally:
            c.close()
    return len(L)


def people_of(person):
    """-> {short sid: [labels]} for this person's situations"""
    with _LK:
        c = _db()
        try:
            R = c.execute("SELECT sid, label FROM ent WHERE person=?", (person,)).fetchall()
        finally:
            c.close()
    out = {}
    for g, lb in R:
        out.setdefault(_short(g), []).append(lb)
    return out


def mentioned(person, labels, t=None):
    """the people their last message was about (from the reading) - the conversation's people for the next turns"""
    L = _labels(labels)
    with _LK:
        c = _db()
        try:
            c.execute("INSERT OR REPLACE INTO ment VALUES (?,?,?)", (person, json.dumps(L), float(t or time.time())))
            c.commit()
        finally:
            c.close()


MENT_S = 1800                                         # the conversation's people stay "in the room" this long


def in_talk(person, now=None):
    now = now or time.time()
    with _LK:
        c = _db()
        try:
            r = c.execute("SELECT labels, t FROM ment WHERE person=?", (person,)).fetchone()
        finally:
            c.close()
    if not r or now - float(r[1] or 0) > MENT_S:
        return []
    try:
        return list(json.loads(r[0] or "[]"))
    except Exception:
        return []


_LQ = {"q": [], "busy": False}


def _learn(texts):
    """2026-12-09 (owner review point 2; measured: 17-21% of a reply's memory blocks had no vector yet, so they could not
    be found that turn): the meaning of a situation is learned when it is WRITTEN, in the background, small pieces, behind
    any reply (kino_recall's hold) - not at the first reply that needs it"""
    T = [t for t in texts if t and len(t) >= 3]
    if not T or EMBED is not None:
        return
    with _LK:
        _LQ["q"] += T
        if _LQ["busy"]:
            return
        _LQ["busy"] = True

    def run():
        try:
            import kino_recall as KR
            while True:
                with _LK:
                    part, _LQ["q"] = _LQ["q"][:4], _LQ["q"][4:]
                if not part:
                    break
                try:
                    KR.embed(part, timeout=120)
                except Exception:
                    pass
        finally:
            _LQ["busy"] = False
    threading.Thread(target=run, daemon=True).start()


def _mtext(x):
    return ((x.get("title") or "") + ": " + (x.get("what") or "")) if x.get("title") else (x.get("what") or "")


# ------------------------------------------------------------------ reads (always scoped to ONE person first)
def all_for(person, include_forgotten=False):
    with _LK:
        c = _db()
        try:
            R = [_row(r) for r in c.execute("SELECT " + _COLS + " FROM sit WHERE person=?" + ("" if include_forgotten else
                                            " AND forgotten=0"), (person,))]
        finally:
            c.close()
    now = time.time()
    for x in R:
        x["sid"] = _short(x["id"])
        if x["status"] == "active" and now - float(x["t"] or 0) > DORMANT_D * DAY:
            x["status"] = "dormant"                   # computed: the record is not changed, nothing is lost
    return R


def history(person, sid, n=6):
    g = _gid(person, sid)
    with _LK:
        c = _db()
        try:
            if not c.execute("SELECT 1 FROM sit WHERE id=? AND person=?", (g, person)).fetchone():
                return []
            return [{"t": r[0], "kind": r[1], "text": r[2], "who": r[3] or "", "ref": r[4] or "", "n": r[5]} for r in
                    c.execute("SELECT t, kind, text, who, ref, rowid FROM hist WHERE sid=? ORDER BY t DESC, rowid DESC "
                              "LIMIT ?", (g, n))][::-1]
        finally:
            c.close()


def count(person):
    with _LK:
        c = _db()
        try:
            return c.execute("SELECT COUNT(*) FROM sit WHERE person=? AND forgotten=0", (person,)).fetchone()[0]
        finally:
            c.close()


def _text(x, H=None):
    nw = [h["text"] for h in (H or []) if h["kind"] == "news"][-1:]
    return x["what"] + ((" - " + nw[0]) if nw else "")


def _sims(cue, texts, wait_s=0.8):
    """meaning of the moment against each situation -> {i: cos} (missing vectors are learned in the background)"""
    if not str(cue or "").strip() or not texts:
        return {}
    if EMBED is not None:
        V = EMBED([cue] + list(texts))
        if not V:
            return {}
        import numpy as np
        A = np.array(V, dtype=float)
        A /= (np.linalg.norm(A, axis=1, keepdims=True) + 1e-9)
        s = A[1:] @ A[0]
        return {i: float(v) for i, v in enumerate(s)}
    try:
        import kino_recall as KR
        return KR.scores(cue, list(texts), wait_s=wait_s) or {}
    except Exception:
        return {}


def _relative(S):
    """raw cosine -> how much more this situation is touched than the rest of THIS person's store (0..1). A fixed bar does
    not work: with bge-m3 two unrelated sentences already sit near 0.45. Scaled down when even the best is barely related."""
    if not S:
        return {}
    v = sorted(S.values())
    med, mx = v[len(v) // 2], v[-1]
    if mx - med < 1e-6:
        return {}
    gate = max(0.0, min(1.0, (mx - 0.45) / 0.15))
    return {i: gate * max(0.0, ((x - med) / (mx - med) - 0.4) / 0.6) for i, x in S.items()}   # the top of the store only


def score(x, sim, now, hist_raised_ignored=0, ent=0.0):
    """how much this situation deserves a place in his mind now (0..~1.3) and the reasons, as data. ent (0..1) = the
    conversation is about a person this situation involves (retrieval v2)"""
    imp = (float(x.get("importance") or 3) - 1) / 4.0
    s = max(0.0, min(1.0, float(sim))) if sim is not None else 0.0     # already relative (see _relative)
    last = max(float(x.get("t") or 0), float(x.get("raised_t") or 0))
    quiet_d = (now - last) / DAY
    why = []
    prosp = 0.0
    et = float(x.get("expect_t") or 0)
    if et and et <= now and float(x.get("raised_t") or 0) < et and float(x.get("t") or 0) < et + 3600:
        late = (now - et) / DAY
        prosp = 1.0 if late < 10 else max(0.0, 1.0 - (late - 10) / 50.0)   # "how did it go" has a season; after it,
        if prosp > 0:                                                         # an old situation like any other
            why.append("expected development due")
    elif et and now < et < now + 2 * DAY:
        prosp = 0.35
        why.append("coming up")
    st = x.get("status")
    try:
        _pro = (json.loads(x.get("ext") or "{}") or {}).get("proactive", True) is not False
    except Exception:
        _pro = True
    if not _pro and prosp:                            # the member asked: only when THEY bring it up
        prosp, why = 0.0, [w for w in why if w not in ("expected development due", "coming up")]
    ent = max(0.0, min(1.0, float(ent or 0)))
    if ent > 0:
        why.append("about someone the conversation is about")
    if st in ("resolved", "superseded", "archived") or not _pro:
        base = 0.8 * s + 0.06 * imp + 0.2 * ent * s if s > 0 else 0.0  # a settled matter comes back only when the moment touches it
        if s > 0:
            why.append("settled, the moment touches it" if st in ("resolved", "superseded") else
                       "archived, the moment touches it" if st == "archived" else "they keep it for when they bring it up")
    else:
        silence = min(1.0, quiet_d / 30.0) * imp * (0.6 if st != "dormant" else 0.35)
        if silence > 0.2:
            why.append("important, untouched %d days" % quiet_d)
        fresh = max(0.0, 1.0 - quiet_d / 14.0) if st == "active" else 0.0   # what is going on now is nearer the surface
        base = 0.8 * s + 0.12 * imp + 0.35 * prosp + 0.15 * silence + 0.25 * ent + 0.06 * fresh    # the moment first
        if s > 0.3:
            why.append("the moment touches it")
    if now - float(x.get("raised_t") or 0) < DAY:
        base *= 0.3
        why.append("you brought it up in the last day")
    if hist_raised_ignored >= 2:
        base *= 0.5
        why.append("raised %d times without them taking it up" % hist_raised_ignored)
    return base, why


def _latest_news(person, X):
    """-> {index: the latest development's words} in one query (the second meaning of a situation: where it is NOW)"""
    if not X:
        return {}
    G = {x["id"]: i for i, x in enumerate(X)}
    with _LK:
        c = _db()
        try:
            R = c.execute("SELECT h.sid, h.text FROM hist h JOIN (SELECT sid, MAX(t) mt FROM hist WHERE kind IN ('news', "
                          "'development', 'milestone', 'decision', 'next') AND sid LIKE ? GROUP BY sid) m ON h.sid=m.sid AND "
                          "h.t=m.mt WHERE h.kind IN ('news', 'development', 'milestone', 'decision', 'next')",
                          (person.replace("%", "") + "/%",)).fetchall()
        finally:
            c.close()
    return {G[g]: t for g, t in R if g in G and t}


# 2026-12-10 recall at scale (owner: "do that too"): no model calls, settings the eval flips.
#   fold   "max"  = best of wording and the latest development (v2, until 12-10)
#          "mix"  = half the best text, half the mean over wording + the last dev_cap developments (the whole topic)
#          "top2" = mean of the two best texts of the topic
#   (a people-first gate was tried the same day: it changed nothing, people already lift their situations - removed)
RECALL = {"fold": "mix", "dev_cap": 4}                # "mix" live 12-10: won 9/9 held-out runs (500-2000)


def _news_all(person, X, cap=4):
    """-> {index: [the last `cap` developments' words]} in one query (the topic as a whole, for folding)"""
    if not X:
        return {}
    G = {x["id"]: i for i, x in enumerate(X)}
    out = {}
    with _LK:
        c = _db()
        try:
            for g, t in c.execute("SELECT sid, text FROM hist WHERE kind IN ('news', 'development', 'milestone', 'decision', "
                                  "'next') AND sid LIKE ? AND text<>'' ORDER BY t DESC, rowid DESC",
                                  (person.replace("%", "") + "/%",)):
                if g in G and len(out.setdefault(G[g], [])) < cap:
                    out[G[g]].append(t)
        finally:
            c.close()
    return out


def attention(person, cue="", now=None, cap=ATTN_CAP, owners=("them",), min_score=0.12, wait_s=0.8, ents=None):
    """-> the few situations worth having in mind now: [(score, situation, why, history)], best first.
    2026-12-09 retrieval v2: meaning against each situation's wording AND its latest development (the best of the two);
    the people the conversation is about (ents, else the reading's last 'mentioned') lift the situations they are in"""
    now = now or time.time()
    X = [x for x in all_for(person) if x["owner"] in owners and x["status"] != "superseded"]
    if not X:
        return []
    S = {}
    if cue:
        fold = RECALL.get("fold") or "max"
        if fold == "max":
            NW = {i: [t] for i, t in _latest_news(person, X).items()}
        else:
            NW = _news_all(person, X, int(RECALL.get("dev_cap") or 4))
        T = [_mtext(x) for x in X]
        own = [i for i in sorted(NW) for t in NW[i]]
        raw = _sims(cue, T + [t for i in sorted(NW) for t in NW[i]], wait_s=wait_s)
        per = {i: [raw[i]] for i in range(len(X)) if i in raw}
        for k, i in enumerate(own):
            v = raw.get(len(X) + k)
            if v is not None:
                per.setdefault(i, []).append(v)
        if fold == "mix":
            S0 = {i: 0.5 * max(v) + 0.5 * sum(v) / len(v) for i, v in per.items()}
        elif fold == "top2":
            S0 = {i: sum(sorted(v)[-2:]) / len(sorted(v)[-2:]) for i, v in per.items()}
        else:
            S0 = {i: max(v) for i, v in per.items()}
        S = _relative(S0)
    E = set(_labels(ents)) if ents else set(in_talk(person, now))
    PE = people_of(person) if E else {}
    R, TM = [], []
    for i, x in enumerate(X):
        ig = int((json.loads(x.get("ext") or "{}") or {}).get("ignored") or 0)
        en = 1.0 if E and E & set(PE.get(x["sid"]) or []) else 0.0
        sc, why = score(x, S.get(i) if S else None, now, ig, en)
        if sc >= min_score:
            R.append((sc, x, why))
        if S:
            TM.append((score(x, None, now, ig)[0], x["id"]))
    R.sort(key=lambda r: (-r[0], -float(r[1].get("t") or 0)))
    # two routes into the mind, as in people: what the moment brings back (cue) and what time brings back (a development
    # that is due, an important thing left untouched). Each keeps a way in: the best of the time route (when strong) is
    # never pushed out by the moment alone; the rest of the places go by the joint score. Not a topic quota - only which
    # memories surface; what to say stays his judgement.
    keep = set()
    if S:
        TM.sort(key=lambda r: -r[0])
        keep = set(i for t, i in TM[:max(1, cap // 3)] if t >= 0.3)
    pick = [r for r in R if r[1]["id"] in keep]
    pick += [r for r in R if r[1]["id"] not in keep][:max(0, cap - len(pick))]
    pick.sort(key=lambda r: (-r[0], -float(r[1].get("t") or 0)))
    return [(sc, x, why, history(person, x["sid"], 4)) for sc, x, why in pick]


def _hm(t, f="%d/%m/%y"):
    return time.strftime(f, time.gmtime(float(t or 0)))


def block(person, cue="", now=None, cap=ATTN_CAP, ents=None):
    """the lines for the prompt of THEIR OWN chat: what is going on in their life that is worth having in mind now"""
    now = now or time.time()
    A = attention(person, cue, now, cap, ents=ents)
    _SHOWN[person] = [x["sid"] for sc, x, why, H in A]
    fx = focused(person, now)
    top = ""
    if fx:
        top = ("THE THREAD THEY CHOSE TO CONTINUE (from their Threads panel - pick it up exactly where it stopped, without "
               "asking them to explain it again; what follows is your shared history on it, as data):\n" + card_text(person, fx))
        A = [a for a in A if a[1]["sid"] != fx]
        _SHOWN[person] = [fx] + _SHOWN[person]
    if not A:
        return top
    n = count(person)
    PE, ALL = people_of(person), {y["sid"]: y for y in all_for(person)}
    L = [HEAD + " (%d situations of their life you know about; these are the ones the moment brings to mind - private to "
         "this chat; yours to bring up when it fits, or to keep in mind without a word):" % n]
    for sc, x, why, H in A:
        nw = [h for h in H if h["kind"] == "news"][-1:]
        bits = ["since %s" % _hm(x["t0"])]
        if nw:
            bits.append("latest: %s (%s)" % (nw[0]["text"], _hm(nw[0]["t"])))
        if x["status"] in ("resolved", "dormant", "recurring"):
            bits.append(x["status"])
        if x.get("expect_what"):
            bits.append("expected: %s%s" % (x["expect_what"], (" around " + _hm(x["expect_t"])) if x.get("expect_t") else ""))
        bits.append(("you last brought it up %s (%d times)" % (_hm(x["raised_t"]), x["raised_n"])) if x.get("raised_t")
                    else "you have not brought it up")
        if x.get("sensitive"):
            bits.append("they shared it as something sensitive")
        try:
            cd = card(person, x["sid"], n=40)
            if cd.get("stop"):
                bits.append("where it stopped: %s" % cd["stop"]["text"][:160])
            if cd.get("open"):
                bits.append("open: %s" % " / ".join(q["text"][:90] for q in cd["open"][-2:]))
        except Exception:
            pass
        try:
            ch = chain(person, x["sid"], PE, ALL)
            if ch:
                bits.append("connected: %s" % " / ".join(ch))
        except Exception:
            pass
        L.append("- [%s] %s%s (%s) - why it is in mind: %s" % (x.get("nature") or x["kind"], (x.get("title") + ": ") if
                 x.get("title") else "", x["what"], "; ".join(bits), ", ".join(why) or "-"))
    try:
        pl = people_line(person, PE, ALL)
        if pl:
            L.append(pl)
    except Exception:
        pass
    return ((top + "\n\n") if top else "") + "\n".join(L)


def chain(person, sid, PE=None, ALL=None, n=3):
    """the situations connected to this one - linked by the reading, or about the same person - most recent first, as short
    names (mother -> her health -> the move -> ...): the chain comes to mind with the situation, compactly"""
    PE = people_of(person) if PE is None else PE
    ALL = {x["sid"]: x for x in all_for(person)} if ALL is None else ALL
    mine = set(PE.get(sid) or [])
    C = set(l["to"] for l in links(person, sid) if not str(l["to"]).startswith("mission:"))
    C |= set(o for o, lbs in PE.items() if o != sid and mine & set(lbs))
    X = sorted((ALL[o] for o in C if o in ALL and ALL[o]["status"] != "superseded"), key=lambda y: -float(y.get("t") or 0))
    return ["%s%s (%s, %s)" % ("/".join(sorted(mine & set(PE.get(y["sid"]) or []))) + ": " if mine & set(PE.get(y["sid"]) or [])
                              else "", (y.get("title") or y["what"])[:70], y["status"], _hm(y["t"])) for y in X[:n]]


def people_line(person, PE=None, ALL=None, n=8):
    """who is in their life as far as he knows, with what is going on for each (most active first) - the top of the memory,
    always cheap to hold; the details come by meaning"""
    PE = people_of(person) if PE is None else PE
    ALL = {x["sid"]: x for x in all_for(person)} if ALL is None else ALL
    by = {}
    for sid, lbs in PE.items():
        x = ALL.get(sid)
        if not x or x["status"] == "superseded" or x["owner"] != "them":
            continue
        for lb in lbs:
            by.setdefault(lb, []).append(x)
    if not by:
        return ""
    order = sorted(by.items(), key=lambda kv: -max(float(y.get("t") or 0) for y in kv[1]))[:n]
    return "PEOPLE IN THEIR LIFE YOU KNOW OF (and what is going on with each): " + "; ".join(
        "%s - %s" % (lb, ", ".join((y.get("title") or y["what"])[:40] + ("" if y["status"] == "active" else " (%s)" % y["status"])
                                    for y in sorted(X, key=lambda y: -float(y.get("t") or 0))[:3])) for lb, X in order)


def for_read(person, cue="", cap=10):
    """for his intuition's read (kino_read): the situations it may update or close - the ones in attention AND the ones the
    moment touches by meaning, dormant or settled ones included, so an old situation is updated instead of doubled"""
    A = attention(person, cue, cap=cap, min_score=0.0)
    fx = focused(person)
    out = []
    for k, (sc, x, why, H) in enumerate(A):
        ln = "[%s] %s%s (%s%s, since %s)" % (x["sid"], (x.get("title") + ": ") if x.get("title") else "", x["what"][:140],
                                             (x.get("nature") + ", ") if x.get("nature") else "", x["status"], _hm(x["t0"], "%d/%m/%y"))
        if k < 4 or x["sid"] == fx:
            try:
                cd = card(person, x["sid"], n=200)
                q = ["%s %s" % (h["qid"], h["text"][:80]) for h in cd.get("open", [])[-3:]]
                p = ["%s %s: %s" % (h["qid"], h.get("who") or "?", h["text"][:80]) for h in cd.get("positions", [])[-3:]]
                ln += (" open: " + "; ".join(q) if q else "") + (" positions: " + "; ".join(p) if p else "")
            except Exception:
                pass
        out.append(ln)
    if fx and fx not in [x["sid"] for sc, x, why, H in A]:
        x = next((y for y in all_for(person) if y["sid"] == fx), None)
        if x:
            out.insert(0, "[%s] %s (%s, the thread they chose to continue)" % (fx, x.get("title") or x["what"][:140], x["status"]))
    return " | ".join(out)


# ------------------------------------------------------------------ capture from the existing reading (no extra model call)
def _same_as(person, what, known):
    """an item the reading filed as new that is the same situation as one already held (by meaning, any language) -> its id"""
    K = [x for x in known.values() if x["status"] != "superseded"]
    if not K:
        return ""
    try:
        if EMBED is not None:
            S = _sims(what, [x["what"] for x in K])
            i = max(S, key=S.get) if S else None
            return K[i]["sid"] if i is not None and S[i] >= 0.9 else ""
        import kino_recall as KR
        hit = KR.close(what, [x["what"] for x in K], KR.ALIKE)
        return next((x["sid"] for x, k in zip(K, hit) if k), "")
    except Exception:
        return ""


def from_read(person, items, upcoming=None, now=None):
    """kino_read 'life_threads' items -> the store. An item: {id, what, status new|update|redirect|resolved, news, title?,
    nature?, whose? them|kino, entries? [{type, who, text, answers?}], links? [ids], milestone?, stop?, next?, progress?
    "3/10", kind?, importance?, sensitive?, expect?, expect_t?}. Ids are this store's short ids (given by for_read).
    whose = kino: something of Kino's OWN life he shared here -> his thread (KINO_P), with who heard it."""
    now = float(now or time.time())
    known = {x["sid"]: x for x in all_for(person)}
    out = []
    for it in items or []:
        if str(it.get("whose") or "").strip().lower() == "kino":
            kino_from_read(person, it, now)
            continue
        sid = str(it.get("id") or "").strip().strip("[]")
        st = str(it.get("status") or "").lower()
        redirect = st == "redirect"
        if redirect:
            st = "update"
        what = str(it.get("what") or "")
        if sid in known:
            develop(person, sid, it.get("news") or "", status="resolved" if st == "resolved" else None, t=now,
                    importance=it.get("importance"), sensitive=it.get("sensitive"),
                    expect_t=it.get("expect_t"), expect_what=it.get("expect") if it.get("expect") else None)
        elif st in ("new", "update") and len(what) >= 4 and (sid := _same_as(person, what, known)):
            develop(person, sid, it.get("news") or "", t=now)
        elif st in ("new", "update") and len(what) >= 4:
            sid = add(person, what, kind=str(it.get("kind") or "ongoing"), importance=it.get("importance") or 3,
                      sensitive=bool(it.get("sensitive")), feel=it.get("feel") or "", expect_t=it.get("expect_t") or 0,
                      expect_what=it.get("expect") or "", t=now, title=it.get("title") or "", nature=it.get("nature") or "")
            if sid and it.get("news"):
                develop(person, sid, it["news"], t=now)
            known = {x["sid"]: x for x in all_for(person)}
        else:
            sid = ""
        if sid:
            _extras(person, sid, it, known, now, redirect)
            people(person, sid, it.get("people"), now)
            out.append(sid)
    if upcoming and len(str(upcoming.get("what") or "")) >= 6:
        W = [x for x in known.values() if x["kind"] == "event" and x["status"] == "active"]
        if not any(x["what"] == upcoming["what"] for x in W):
            out.append(add(person, upcoming["what"], kind="event", importance=upcoming.get("importance") or 3,
                           expect_t=float(upcoming.get("due") or 0), expect_what="how it went", t=now))
    return out


def _entries_of(it, who_default="them"):
    out = []
    for e in (it.get("entries") or [])[:6] if isinstance(it.get("entries"), list) else []:
        if not isinstance(e, dict):
            continue
        k = str(e.get("type") or e.get("kind") or "").strip().lower()
        tx = " ".join(str(e.get("text") or "").split())[:300]
        if k not in ENTRY_KINDS or len(tx) < 3:
            continue
        w = str(e.get("who") or who_default).strip().lower()
        out.append((k, tx, w if w in ("them", "kino") else who_default, str(e.get("answers") or e.get("replaces") or "")[:12]))
    for key, k in (("milestone", "milestone"), ("stop", "stop"), ("next", "next")):
        tx = " ".join(str(it.get(key) or "").split())[:300]
        if len(tx) >= 3:
            out.append((k, tx, "", ""))
    return out


def _extras(person, sid, it, known, now, redirect=False):
    """the typed entries, links, nature/title, direction change and a real count, onto a thread"""
    x = known.get(sid) or next((y for y in all_for(person) if y["sid"] == sid), None)
    if not x:
        return
    nat = " ".join(str(it.get("nature") or "").split())[:120]
    ttl = " ".join(str(it.get("title") or "").split())[:120]
    sets = {}
    if nat and nat != (x.get("nature") or ""):
        if x.get("nature") and redirect:
            entry(person, sid, "development", "direction changed: %s -> %s" % (x["nature"], nat), t=now)
        if redirect or not x.get("nature"):
            sets["nature"] = nat
    if ttl and not x.get("title"):
        sets["title"] = ttl
    pg = _progress(it.get("progress"))
    if pg or sets:
        with _LK:
            c = _db()
            try:
                for k, v in sets.items():
                    c.execute("UPDATE sit SET %s=? WHERE id=? AND person=?" % k, (v, _gid(person, sid), person))
                if pg:
                    e = json.loads(x.get("ext") or "{}") or {}
                    e["progress"] = pg
                    c.execute("UPDATE sit SET ext=? WHERE id=? AND person=?", (json.dumps(e, ensure_ascii=False),
                                                                             _gid(person, sid), person))
                c.commit()
            finally:
                c.close()
    for k, tx, w, ref in _entries_of(it):
        entry(person, sid, k, tx, who=w, ref=ref, t=now)
    for o in (it.get("links") or [])[:4] if isinstance(it.get("links"), list) else []:
        o = str(o or "").strip().strip("[]")
        if o and o != sid and o in known:
            link(person, sid, o, "connects")


def _progress(v):
    """'3/10' (a real count the reading reported) -> {'done': 3, 'of': 10}; anything else -> None (no invented percentage)"""
    m = re.match(r"^\s*(\d{1,5})\s*/\s*(\d{1,5})\s*$", str(v or ""))
    if not m:
        return None
    d, o = int(m.group(1)), int(m.group(2))
    return {"done": min(d, o), "of": o} if o > 0 else None


def by_h3(person, h3id):
    """the situation that mirrors a kino_human3 thread id (shadow mode: the reading still sees those ids)"""
    for x in all_for(person):
        try:
            if (json.loads(x.get("ext") or "{}") or {}).get("h3") == h3id:
                return x["sid"]
        except Exception:
            pass
    return ""


def capture_h3(person, items, upcoming, h3_threads, now=None):
    """shadow mode: the reading's life_threads (kino_human3 ids) and upcoming -> this store, mirrored by id. h3_threads =
    the threads kino_human3 holds AFTER applying the same items (so a new thread's id is known)."""
    now = float(now or time.time())
    out = []
    by_what = {t.get("what"): t.get("id") for t in h3_threads or []}
    for it in items or []:
        if str(it.get("whose") or "").strip().lower() == "kino":
            try:                                       # 2026-12-09 universal threads: Kino's own life -> his thread, also in shadow
                kino_from_read(person, it, now)
            except Exception:
                pass
            continue
        hid = it.get("id") or by_what.get(it.get("what"))
        sid = by_h3(person, hid) if hid else ""
        st = str(it.get("status") or "").lower()
        redirect = st == "redirect"
        if redirect:
            st = "update"
        if sid:
            develop(person, sid, it.get("news") or "", status="resolved" if st == "resolved" else None, t=now)
        elif st != "resolved" and len(str(it.get("what") or "")) >= 4:
            sid = add(person, it["what"], kind="ongoing", t=now, ext={"h3": hid} if hid else None)
            if sid and it.get("news"):
                develop(person, sid, it["news"], t=now)
        if sid:
            try:                                       # title, nature, typed entries, stop/next/progress - the ids the reading saw
                ex = dict(it, links=[])                # are kino_human3's here, so no links and no q/p refs resolve (harmless)
                _extras(person, sid, ex, {x["sid"]: x for x in all_for(person)}, now, redirect)
                people(person, sid, it.get("people"), now)
            except Exception as e:
                _log("CAPTURE_EXTRAS_ERR %s %s" % (person, str(e)[:100]))
            out.append(sid)
    if upcoming:
        out += [x for x in from_read(person, [], upcoming=upcoming, now=now) if x]
    return out


_SHOWN = {}                                           # person -> the sids last put in his prompt (note_said looks at these)


def shown(person):
    return list(_SHOWN.get(person) or [])


def migrate_human3(store_path=None):
    """once: kino_human3 threads + not-yet-asked upcoming events -> this store (kept where they were too)"""
    P = json.load(io.open(store_path or os.path.join(HERE, "kino_human3.json"), encoding="utf-8"))
    n = 0
    for person, D in P.items():
        if not isinstance(D, dict):
            continue
        have = set(x["what"] for x in all_for(person))
        for t in D.get("threads") or []:
            if t.get("what") and t["what"] not in have:
                sid = add(person, t["what"], kind="ongoing", t=float(t.get("t0") or time.time()), ext={"h3": t.get("id")})
                for nw in t.get("news") or []:
                    develop(person, sid, nw.get("text") or "", t=float(nw.get("t") or time.time()))
                n += 1
        for u in D.get("upcoming") or []:
            if u.get("what") and u["what"] not in have:
                add(person, u["what"], kind="event", expect_t=float(u.get("due") or 0), expect_what="how it went",
                    t=float(u.get("t") or time.time()), status="resolved" if u.get("asked") else "active")
                n += 1
    _log("MIGRATED %d" % n)
    return n


# ================================================================== universal threads (roadmap T1-T7)
FOCUS_S = 4 * 3600                                    # "Continue with Kino": the chosen thread stays first in mind this long


def entry(person, sid, kind, text, who="", ref="", t=None):
    """a typed entry in a thread's history (a fact, a position, a revised view with its reason, an open question...)"""
    text = " ".join(str(text or "").split())[:400]
    if kind not in ENTRY_KINDS or len(text) < 3:
        return False
    t = float(t or time.time())
    g = _gid(person, sid)
    with _LK:
        c = _db()
        try:
            if not c.execute("SELECT 1 FROM sit WHERE id=? AND person=? AND forgotten=0", (g, person)).fetchone():
                return False
            last = c.execute("SELECT text FROM hist WHERE sid=? AND kind=? ORDER BY rowid DESC LIMIT 1", (g, kind)).fetchone()
            if last and last[0] == text:
                return True                           # the same line again (a re-read): nothing new
            c.execute("INSERT INTO hist (sid, t, kind, text, who, ref) VALUES (?,?,?,?,?,?)",
                      (g, t, kind, text, str(who or "")[:8], str(ref or "")[:40]))
            c.execute("UPDATE sit SET t=MAX(t, ?), status=CASE WHEN status='dormant' THEN 'active' ELSE status END WHERE id=?",
                      (t, g))
            c.commit()
        finally:
            c.close()
    _log("ENTRY %s %s %s" % (person, sid, kind))
    _learn([text])
    return True


def link(person, a, b, kind="connects"):
    """thread a <-> thread b (both this person's), or a -> 'mission:<id>'"""
    ga = _gid(person, a)
    gb = b if str(b).startswith("mission:") else _gid(person, b)
    with _LK:
        c = _db()
        try:
            for x in ([ga] if gb.startswith("mission:") else [ga, gb]):
                if not c.execute("SELECT 1 FROM sit WHERE id=? AND person=? AND forgotten=0", (x, person)).fetchone():
                    return False
            if c.execute("SELECT 1 FROM link WHERE (a=? AND b=?) OR (a=? AND b=?)", (ga, gb, gb, ga)).fetchone():
                return True
            c.execute("INSERT INTO link VALUES (?,?,?,?)", (ga, gb, str(kind)[:20], time.time()))
            c.commit()
        finally:
            c.close()
    return True


def links(person, sid):
    g = _gid(person, sid)
    with _LK:
        c = _db()
        try:
            R = c.execute("SELECT a, b, kind, t FROM link WHERE a=? OR b=?", (g, g)).fetchall()
        finally:
            c.close()
    out = []
    for a, b, k, t in R:
        o = b if a == g else a
        out.append({"to": o if o.startswith("mission:") else _short(o), "kind": k, "t": t})
    return out


def _thread(person, sid):
    return next((x for x in all_for(person) if x["sid"] == sid), None)


def _qid(h):
    return "q%d" % h["n"]


def card(person, sid, n=400, viewer=None):
    """what a thread holds, derived from its history (no model): purpose, current understanding by who and kind, revised
    views with their reasons, open questions, where it stopped, next steps, milestones, sources, missions. viewer: for
    Kino's own threads, only what was said with that person or is his own verified life (ref 'self')."""
    x = _thread(person, sid)
    if not x:
        return {}
    H = history(person, sid, n)
    if person == KINO_P and viewer is not None:
        H = [h for h in H if h.get("ref") in (viewer, "self") or h["kind"] in ("new", "status")]
    by = {}
    for h in H:
        by.setdefault(h["kind"], []).append(h)
    answered = set(h.get("ref") for h in by.get("answered", []) if h.get("ref"))
    replaced = set(h.get("ref") for h in by.get("revised", []) if h.get("ref"))
    ex = {}
    try:
        ex = json.loads(x.get("ext") or "{}") or {}
    except Exception:
        pass
    shown_demo = [h["text"] for h in by.get("demonstrated", [])]
    pos = [dict(h, qid="p%d" % h["n"]) for h in by.get("position", []) if ("p%d" % h["n"]) not in replaced]
    flow = [h for h in H if h["kind"] in ("news", "development", "milestone", "decision", "discovery", "idea", "stop",
                                           "answered", "revised", "demonstrated", "mistake", "told")]
    return {
        "sid": sid, "title": x.get("title") or "", "what": x["what"], "nature": x.get("nature") or "", "kind": x["kind"],
        "status": x["status"], "owner": x["owner"], "t0": x["t0"], "t": x["t"], "sensitive": bool(x.get("sensitive")),
        "proactive": ex.get("proactive", True) is not False, "progress": ex.get("progress"),
        "purpose": (by.get("purpose") or by.get("new") or [{}])[0].get("text", ""),
        "facts": by.get("fact", []), "positions": pos, "revised": by.get("revised", []),
        "hypotheses": by.get("hypothesis", []), "unverified": by.get("unverified", []),
        "contradictions": by.get("contradiction", []),
        "open": [dict(h, qid=_qid(h)) for h in by.get("question", []) if _qid(h) not in answered],
        "answered": by.get("answered", []), "decisions": by.get("decision", []), "ideas": by.get("idea", []),
        "discoveries": by.get("discovery", []), "milestones": by.get("milestone", []),
        "demonstrated": by.get("demonstrated", []),
        "discussed": [h for h in by.get("discussed", []) if h["text"] not in shown_demo],
        "mistakes": by.get("mistake", []), "sources": by.get("source", []), "next": by.get("next", [])[-3:],
        "stop": (by.get("stop") or flow or [None])[-1], "developments": flow[-12:],
        "missions": [l["to"][8:] for l in links(person, sid) if l["to"].startswith("mission:")],
        "links": [l for l in links(person, sid) if not l["to"].startswith("mission:")],
        "corrected": by.get("corrected", []), "n_entries": len(H),
    }


def card_text(person, sid, budget=2400, viewer=None):
    """the card as prompt lines - the newest of each kind first to go when the budget is short, the purpose never"""
    C = card(person, sid, viewer=viewer)
    if not C:
        return ""
    def w(h):
        return {"them": "they", "kino": "you"}.get(h.get("who") or "", "")
    def ln(h):
        return "%s%s (%s)" % ((w(h) + ": ") if w(h) else "", h["text"], _hm(h["t"]))
    L = ["[%s] %s%s - %s%s, since %s" % (C["sid"], (C["title"] + ": ") if C["title"] else "", C["what"], C["nature"] or C["kind"],
                                        (", " + C["status"]) if C["status"] != "active" else "", _hm(C["t0"]))]
    if C["purpose"] and C["purpose"] != C["what"]:
        L.append("started as: " + C["purpose"])
    if C["progress"]:
        L.append("progress (a real count): %d of %d" % (C["progress"]["done"], C["progress"]["of"]))
    sec = [("where it stopped", [C["stop"]] if C["stop"] else []), ("open questions", C["open"][-4:]),
           ("next steps considered", C["next"]), ("established facts", C["facts"][-4:]),
           ("positions (current)", C["positions"][-6:]), ("changes of mind (old view, new view, why)", C["revised"][-3:]),
           ("hypotheses (not established)", C["hypotheses"][-3:]), ("unverified claims", C["unverified"][-2:]),
           ("contradicting evidence", C["contradictions"][-2:]), ("decisions and why", C["decisions"][-3:]),
           ("milestones", C["milestones"][-3:]), ("shown understanding (demonstrated)", C["demonstrated"][-4:]),
           ("covered but not yet demonstrated", C["discussed"][-4:]), ("mistakes / difficulties", C["mistakes"][-3:]),
           ("ideas and discoveries", (C["ideas"] + C["discoveries"])[-3:]), ("sources", C["sources"][-3:]),
           ("recent developments", [h for h in C["developments"] if h is not C["stop"]][-4:])]
    for name, items in sec:
        if items:
            L.append(name + ": " + " | ".join(ln(h) for h in items))
    if C["missions"]:
        L.append("linked missions (tracked in your missions): " + ", ".join(C["missions"][:4]))
    out, used = [], 0
    for l in L:
        if used + len(l) > budget and out:
            break
        out.append(l)
        used += len(l) + 1
    return "\n".join(out)


def threads(person, q="", status="", now=None, cap=300):
    """the Threads panel list: newest first; q = search by meaning and words (any language); status filter"""
    X = [x for x in all_for(person) if x["status"] != "superseded"]
    if status:
        X = [x for x in X if x["status"] == status]
    if q:
        S = _relative(_sims(q, [(x.get("title") or "") + " " + x["what"] for x in X], wait_s=3.0)) or {}
        ql = q.strip().lower()
        X = [x for i, x in enumerate(X) if S.get(i, 0) > 0.15 or ql in ((x.get("title") or "") + " " + x["what"]).lower()]
    X.sort(key=lambda x: -float(x["t"] or 0))
    out = []
    for x in X[:cap]:
        H = history(person, x["sid"], 3)
        last = next((h for h in reversed(H) if h["kind"] not in ("raised", "status")), None)
        try:
            ex = json.loads(x.get("ext") or "{}") or {}
        except Exception:
            ex = {}
        out.append({"sid": x["sid"], "title": x.get("title") or x["what"][:80], "what": x["what"], "nature": x.get("nature") or "",
                    "status": x["status"], "t0": x["t0"], "t": x["t"], "sensitive": bool(x.get("sensitive")),
                    "last": (last or {}).get("text", ""), "last_kind": (last or {}).get("kind", ""),
                    "progress": ex.get("progress"), "proactive": ex.get("proactive", True) is not False,
                    "kind": x.get("kind") or "", "due": float(x.get("expect_t") or 0)})
    return out


def kino_threads_for(person):
    """Kino's own threads this person heard about (only what was said with them, or his own verified life)"""
    with _LK:
        c = _db()
        try:
            ids = [r[0] for r in c.execute("SELECT DISTINCT sid FROM told WHERE person=?", (person,))]
        finally:
            c.close()
    X = {x["id"]: x for x in all_for(KINO_P)}
    return [{"sid": X[g]["sid"], "title": X[g].get("title") or X[g]["what"][:80], "nature": X[g].get("nature") or "",
             "status": X[g]["status"], "t": X[g]["t"]} for g in ids if g in X]


def kino_from_read(person, it, now=None):
    """something of Kino's own life he shared with this person (an interest, an ambition, a difficulty, a discovery) -> his
    thread, with who heard it. Only what he said is recorded - as what he told them, never as a made-up experience."""
    now = float(now or time.time())
    what = str(it.get("what") or "")
    known = {x["sid"]: x for x in all_for(KINO_P)}
    sid = str(it.get("id") or "").strip().strip("[]")
    sid = sid if sid in known else (_same_as(KINO_P, what, known) if len(what) >= 4 else "")
    if not sid and len(what) >= 4:
        sid = add(KINO_P, what, kind="interest", owner="kino", t=now, title=it.get("title") or "", nature=it.get("nature") or "")
    if not sid:
        return ""
    if it.get("news"):
        entry(KINO_P, sid, "told", it["news"], who="kino", ref=person, t=now)
    for k, tx, w, ref in _entries_of(it, "kino"):
        entry(KINO_P, sid, k, tx, who="kino", ref=person, t=now)
    told(KINO_P, sid, person, now, how=it.get("reaction") or "")
    return sid


REACTIONS = ("encouraged", "interested", "challenged", "indifferent")


def told(owner_person, sid, person, t=None, how=""):
    """2026-12-09 (owner review point 3, reciprocal continuity): every time he shares one of his own threads with someone, a
    row - when, and how they took it (the reading's word: encouraged | interested | challenged | indifferent). The first row
    says who heard it first; the latest says where things stood with them on it"""
    g = _gid(owner_person, sid)
    how = str(how or "").strip().lower()
    how = how if how in REACTIONS else ""
    t = float(t or time.time())
    with _LK:
        c = _db()
        try:
            last = c.execute("SELECT t, how FROM told WHERE sid=? AND person=? ORDER BY t DESC LIMIT 1", (g, person)).fetchone()
            if not last or (how and how != last[1]) or t - float(last[0]) > 6 * 3600:
                c.execute("INSERT INTO told VALUES (?,?,?,?)", (g, person, t, how))
                c.commit()
        finally:
            c.close()


def self_news(what, kind="development", title="", nature="", t=None):
    """a VERIFIED development of Kino's own life (his real work, a real result, a real difficulty - written by the code that
    knows it happened, never by a reading of a chat) -> the thread of his it belongs to (by meaning), or a new one. ref
    'self': every person who heard of that thread may hear this. -> the thread's short id"""
    what = " ".join(str(what or "").split())[:300]
    if len(what) < 4:
        return ""
    t = float(t or time.time())
    known = {x["sid"]: x for x in all_for(KINO_P)}
    sid = _same_as(KINO_P, title or what, known) if known else ""
    if not sid:
        sid = add(KINO_P, title or what, kind="ongoing", owner="kino", t=t, title=title, nature=nature)
    if sid:
        entry(KINO_P, sid, kind if kind in ENTRY_KINDS else "development", what, who="kino", ref="self", t=t)
    return sid


def kino_block(person, now=None, n=3):
    """for THEIR chat: what they know of your own life, how they took it, and what has genuinely happened since you last
    told them (your verified developments only, and what was said with them - never another person's conversation). Data,
    not a script: whether to share a development is his judgement, and a professional commitment stays apart from it"""
    now = now or time.time()
    with _LK:
        c = _db()
        try:
            R = c.execute("SELECT sid, MIN(t), MAX(t) FROM told WHERE person=? GROUP BY sid", (person,)).fetchall()
            how = {g: h for g, h in c.execute("SELECT sid, how FROM told WHERE person=? AND how<>'' ORDER BY t", (person,))}
        finally:
            c.close()
    if not R:
        return ""
    X = {x["id"]: x for x in all_for(KINO_P)}
    L = []
    for g, t_first, t_last in sorted(R, key=lambda r: -r[2]):
        x = X.get(g)
        if not x or x["status"] == "superseded":
            continue
        H = history(KINO_P, x["sid"], 60)
        new = [h for h in H if h.get("ref") == "self" and h["t"] > t_last and h["kind"] not in ("told",)]
        bits = ["you told them %s" % _hm(t_first)]
        if t_last - t_first > DAY:
            bits.append("again %s" % _hm(t_last))
        if how.get(g):
            bits.append("they %s" % {"encouraged": "encouraged you", "interested": "were interested",
                                     "challenged": "challenged you on it", "indifferent": "did not seem interested"}[how[g]])
        if new:
            bits.append("since then, really: %s" % " / ".join("%s (%s)" % (h["text"][:110], _hm(h["t"])) for h in new[-2:]))
        L.append((bool(new), "- %s (%s)" % (x.get("title") or x["what"][:90], "; ".join(bits))))
        if len(L) >= 2 * n:
            break
    if not L:
        return ""
    L.sort(key=lambda r: not r[0])
    return ("YOUR OWN LIFE, WHAT THEY KNOW OF IT (your threads you shared with them; yours to bring up when it fits - your life, "
            "theirs and what you share stay three different things):\n" + "\n".join(l for k, l in L[:n]))


def heard_by(sid):
    """who heard the story of one of Kino's own threads (he may share a genuine development with them)"""
    with _LK:
        c = _db()
        try:
            return [r[0] for r in c.execute("SELECT person FROM told WHERE sid=?", (_gid(KINO_P, sid),))]
        finally:
            c.close()


# ---- member actions (the Threads panel)
def create(person, title, nature="", what=""):
    title = " ".join(str(title or "").split())[:120]
    if len(title) < 2:
        return ""
    return add(person, what or title, kind="ongoing", title=title, nature=nature, source="member", importance=3)


def rename(person, sid, title):
    title = " ".join(str(title or "").split())[:120]
    x = _thread(person, sid)
    if not x or len(title) < 2:
        return False
    with _LK:
        c = _db()
        try:
            c.execute("INSERT INTO hist (sid, t, kind, text) VALUES (?,?,?,?)", (_gid(person, sid), time.time(), "renamed",
                                                                                x.get("title") or x["what"]))
            c.execute("UPDATE sit SET title=? WHERE id=? AND person=?", (title, _gid(person, sid), person))
            c.commit()
        finally:
            c.close()
    return True


def set_status(person, sid, status):
    """archive / unarchive (active) / resolve / reopen, by the member"""
    if status not in ("active", "archived", "resolved", "recurring"):
        return False
    return develop(person, sid, "", status=status)


def set_proactive(person, sid, on):
    """False = Kino keeps it but never brings it up by himself (only when they do)"""
    x = _thread(person, sid)
    if not x:
        return False
    e = json.loads(x.get("ext") or "{}") or {}
    e["proactive"] = bool(on)
    with _LK:
        c = _db()
        try:
            c.execute("UPDATE sit SET ext=? WHERE id=? AND person=?", (json.dumps(e, ensure_ascii=False), _gid(person, sid), person))
            c.commit()
        finally:
            c.close()
    _log("PROACTIVE %s %s %s" % (person, sid, bool(on)))
    return True


def merge(person, keep, other):
    """two threads that are one: the other's history moves into keep (marked), the other is superseded, links follow"""
    if keep == other or not _thread(person, keep) or not _thread(person, other):
        return False
    gk, go = _gid(person, keep), _gid(person, other)
    with _LK:
        c = _db()
        try:
            ow = c.execute("SELECT title, what FROM sit WHERE id=?", (go,)).fetchone()
            c.execute("UPDATE hist SET sid=? WHERE sid=?", (gk, go))
            c.execute("UPDATE link SET a=? WHERE a=?", (gk, go))
            c.execute("UPDATE link SET b=? WHERE b=?", (gk, go))
            c.execute("DELETE FROM link WHERE a=b")
            c.execute("UPDATE told SET sid=? WHERE sid=?", (gk, go))
            c.execute("UPDATE ent SET sid=? WHERE sid=?", (gk, go))
            c.execute("INSERT INTO hist (sid, t, kind, text) VALUES (?,?,?,?)", (gk, time.time(), "merged", ow[0] or ow[1]))
            e = {"merged_into": keep}
            c.execute("UPDATE sit SET status='superseded', ext=? WHERE id=?", (json.dumps(e), go))
            c.execute("UPDATE sit SET t=MAX(t, ?) WHERE id=?", (time.time(), gk))
            c.commit()
        finally:
            c.close()
    _log("MERGED %s %s<-%s" % (person, keep, other))
    return True


def split(person, sid, title, entry_ns):
    """the member separates part of a thread: the chosen entries (history row numbers) move to a new thread"""
    if not _thread(person, sid) or not entry_ns:
        return ""
    new = create(person, title)
    if not new:
        return ""
    g, gn = _gid(person, sid), _gid(person, new)
    with _LK:
        c = _db()
        try:
            for n in entry_ns[:500]:
                c.execute("UPDATE hist SET sid=? WHERE rowid=? AND sid=?", (gn, int(n), g))
            c.execute("INSERT INTO hist (sid, t, kind, text) VALUES (?,?,?,?)", (g, time.time(), "split", title))
            c.commit()
        finally:
            c.close()
    _log("SPLIT %s %s->%s" % (person, sid, new))
    return new


def export(person, sid=None):
    """everything held, readable (the member's copy): cards + full histories"""
    X = [x for x in all_for(person) if x["status"] != "superseded" and (sid is None or x["sid"] == sid)]
    return {"person_scope": "own", "t": time.time(), "threads": [dict(card(person, x["sid"]), history=history(person, x["sid"], 100000))
                                                                for x in X]}


def focus(person, sid):
    """'Continue with Kino': this thread comes first in his mind for the next hours"""
    if not _thread(person, sid):
        return False
    with _LK:
        c = _db()
        try:
            c.execute("INSERT OR REPLACE INTO focus VALUES (?,?,?)", (person, sid, time.time()))
            c.commit()
        finally:
            c.close()
    _log("FOCUS %s %s" % (person, sid))
    return True


def focused(person, now=None):
    now = now or time.time()
    with _LK:
        c = _db()
        try:
            r = c.execute("SELECT sid, t FROM focus WHERE person=?", (person,)).fetchone()
        finally:
            c.close()
    if not r or now - float(r[1] or 0) > FOCUS_S or not _thread(person, r[0]):
        return ""
    return r[0]


def forget_person(person):
    """the member leaves / asks for everything to go: their threads, and what they said inside Kino's own threads"""
    n = 0
    for x in all_for(person):
        n += forget(person, x["sid"], by="person")
    with _LK:
        c = _db()
        try:
            words = [r[0] for r in c.execute("SELECT text FROM hist WHERE ref=? AND sid LIKE ?", (person, KINO_P + "/%"))]
            c.execute("DELETE FROM hist WHERE ref=? AND sid LIKE ?", (person, KINO_P + "/%"))
            c.execute("DELETE FROM told WHERE person=?", (person,))
            c.execute("DELETE FROM focus WHERE person=?", (person,))
            c.execute("DELETE FROM ment WHERE person=?", (person,))
            c.commit()
        finally:
            c.close()
    _purge_vectors(words)
    _log("FORGOT_PERSON %s %d" % (person, n))
    return n


def _purge_vectors(texts):
    """erased words leave no meaning vector behind in the shared embedding cache (kino_recall)"""
    T = [t for t in texts or [] if t]
    if not T or EMBED is not None:
        return
    try:
        import hashlib
        import kino_recall as KR
        c = sqlite3.connect(KR.DB, timeout=10)
        try:
            for t in T:
                h = hashlib.sha1(KR._norm(t).encode("utf-8")).hexdigest()
                c.execute("DELETE FROM v WHERE k LIKE ?", ("%:" + h,))
            c.commit()
        finally:
            c.close()
    except Exception:
        pass


_SYNC_SEEN = {}   # (person, mission id) -> the threads it was already compared with (no match): not re-read


def sync_missions(person, uid, missions=None, now=None):
    """missions stay in kino_missions; a mission of this member that speaks of a thread (by meaning), or that was opened
    while they were continuing a thread, is linked to it; a finished linked mission lands once as a milestone"""
    now = now or time.time()
    if missions is None:
        try:
            import kino_missions as KM
            missions = [m for m in (KM._load().get("missions") or []) if m.get("uid") == uid]
        except Exception:
            return 0
    X = [x for x in all_for(person) if x["status"] not in ("superseded",)]
    if not X or not missions:
        return 0
    have = {}
    with _LK:
        c = _db()
        try:
            for a, b in c.execute("SELECT a, b FROM link WHERE b LIKE 'mission:%' AND a LIKE ?", (person + "/%",)):
                have[b[8:]] = _short(a)
            fx = c.execute("SELECT sid, t FROM focus WHERE person=?", (person,)).fetchone()
        finally:
            c.close()
    sig = (len(X), max(float(x["t"] or 0) for x in X))
    n = 0
    for m in missions:
        mid = str(m.get("id") or "")
        if not mid:
            continue
        sid = have.get(mid)
        if not sid:
            if fx and 0 <= float(m.get("t") or 0) - float(fx[1] or 0) <= FOCUS_S:
                sid = fx[0]
            elif _SYNC_SEEN.get((person, mid)) == sig:
                continue
            else:
                S = _sims(str(m.get("what") or ""), [(x.get("title") or "") + " " + x["what"] for x in X], wait_s=3.0)
                if S is not None:
                    _SYNC_SEEN[(person, mid)] = sig
                if S:
                    i = max(S, key=S.get)
                    if S[i] >= (0.9 if EMBED is not None else 0.72):
                        sid = X[i]["sid"]
            if sid and link(person, sid, "mission:" + mid, "mission"):
                entry(person, sid, "development", "mission opened: %s" % str(m.get("title") or m.get("what") or "")[:160],
                      ref="mission:" + mid, t=float(m.get("t") or now))
                n += 1
        if sid and m.get("status") == "done":
            H = history(person, sid, 400)
            if not any(h["kind"] == "milestone" and h.get("ref") == "mission:" + mid for h in H):
                entry(person, sid, "milestone", "mission finished: %s" % str(m.get("title") or m.get("what") or "")[:160],
                      ref="mission:" + mid, t=float(m.get("end") or now))
    return n


def entry_fix(person, sid, n, text):
    """the member corrects one line of a thread's history: the new words become current, the old ones are kept as corrected"""
    text = " ".join(str(text or "").split())[:400]
    g = _gid(person, sid)
    if len(text) < 2 or not _thread(person, sid):
        return False
    with _LK:
        c = _db()
        try:
            r = c.execute("SELECT text FROM hist WHERE rowid=? AND sid=?", (int(n), g)).fetchone()
            if not r:
                return False
            c.execute("UPDATE hist SET text=? WHERE rowid=? AND sid=?", (text, int(n), g))
            c.execute("INSERT INTO hist (sid, t, kind, text) VALUES (?,?,?,?)", (g, time.time(), "corrected", r[0]))
            c.commit()
        finally:
            c.close()
    _log("ENTRY_FIX %s %s" % (person, sid))
    return True


def entry_del(person, sid, n):
    """the member erases one line of a thread's history (gone, words and meaning vector)"""
    g = _gid(person, sid)
    if not _thread(person, sid):
        return False
    with _LK:
        c = _db()
        try:
            r = c.execute("SELECT text FROM hist WHERE rowid=? AND sid=?", (int(n), g)).fetchone()
            if not r:
                return False
            c.execute("DELETE FROM hist WHERE rowid=? AND sid=?", (int(n), g))
            c.commit()
        finally:
            c.close()
    _purge_vectors([r[0]])
    _log("ENTRY_DEL %s %s" % (person, sid))
    return True
