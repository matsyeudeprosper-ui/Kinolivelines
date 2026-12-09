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

Switch kino_economy_config.json "life_memory": on | shadow | off (absent = shadow: captured and logged, the old block shown).
Store robots/kino_lifemem.sqlite (WAL, git-ignored). Log robots/kino_lifemem.log: ids and counts only, never the words.
"""
import io
import json
import os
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
STATUSES = ("active", "dormant", "resolved", "recurring", "superseded")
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
    return c


def _row(r):
    k = ("id", "person", "owner", "kind", "what", "status", "sensitive", "importance", "certainty", "source", "feel", "t0", "t",
         "expect_t", "expect_what", "raised_t", "raised_n", "ext", "forgotten")
    return dict(zip(k, r))


_COLS = "id, person, owner, kind, what, status, sensitive, importance, certainty, source, feel, t0, t, expect_t, expect_what, " \
        "raised_t, raised_n, ext, forgotten"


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
        expect_t=0, expect_what="", t=None, status="active", ext=None):
    """a new situation -> its short id"""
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
            c.execute("INSERT INTO sit (" + _COLS + ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (_gid(person, sid), person, owner if owner in ("them", "kino", "us") else "them", kind, what, status,
                       1 if sensitive else 0, _clamp(importance, 1, 5, 3), _clamp(certainty, 0, 1, 0.8), str(source or "said")[:20],
                       str(feel or "")[:40], t, t, float(expect_t or 0), str(expect_what or "")[:200], 0.0, 0,
                       json.dumps(ext or {}, ensure_ascii=False), 0))
            c.execute("INSERT INTO hist VALUES (?,?,?,?)", (_gid(person, sid), t, "new", what))
            c.commit()
        finally:
            c.close()
    _log("NEW %s %s %s" % (person, sid, kind))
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
                c.execute("INSERT INTO hist VALUES (?,?,?,?)", (g, t, "status", status))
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
                    c.execute("INSERT INTO hist VALUES (?,?,?,?)", (g, t, "news", news))
            c.commit()
        finally:
            c.close()
    _log("DEV %s %s %s" % (person, sid, status or "-"))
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
                c.execute("INSERT INTO hist VALUES (?,?,?,?)", (g, t, "raised", str(how or "")[:120]))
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
            n = c.execute("UPDATE sit SET what='', expect_what='', feel='', ext='', forgotten=1 WHERE id=? AND person=?",
                          (g, person)).rowcount
            c.execute("DELETE FROM hist WHERE sid=?", (g,))
            c.execute("DELETE FROM told WHERE sid=?", (g,))
            c.execute("INSERT INTO hist VALUES (?,?,?,?)", (g, time.time(), "forgotten", by[:20]))
            c.commit()
        finally:
            c.close()
    _log("FORGOT %s %s by %s" % (person, sid, by))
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
            c.execute("INSERT INTO hist VALUES (?,?,?,?)", (g, time.time(), "corrected", r[0]))
            c.execute("UPDATE sit SET what=?, t=MAX(t, ?) WHERE id=?", (what, time.time(), g))
            c.commit()
        finally:
            c.close()
    _log("CORRECTED %s %s" % (person, sid))
    return True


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
            return [{"t": r[0], "kind": r[1], "text": r[2]} for r in
                    c.execute("SELECT t, kind, text FROM hist WHERE sid=? ORDER BY t DESC LIMIT ?", (g, n))][::-1]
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


def score(x, sim, now, hist_raised_ignored=0):
    """how much this situation deserves a place in his mind now (0..~1.3) and the reasons, as data"""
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
    if st in ("resolved", "superseded"):
        base = 0.8 * s + 0.06 * imp if s > 0 else 0.0  # a settled matter comes back only when the moment touches it
        if s > 0:
            why.append("settled, the moment touches it")
    else:
        silence = min(1.0, quiet_d / 30.0) * imp * (0.6 if st != "dormant" else 0.35)
        if silence > 0.2:
            why.append("important, untouched %d days" % quiet_d)
        base = 0.8 * s + 0.12 * imp + 0.35 * prosp + 0.15 * silence    # a strong touch of the moment comes first
        if s > 0.3:
            why.append("the moment touches it")
    if now - float(x.get("raised_t") or 0) < DAY:
        base *= 0.3
        why.append("you brought it up in the last day")
    if hist_raised_ignored >= 2:
        base *= 0.5
        why.append("raised %d times without them taking it up" % hist_raised_ignored)
    return base, why


def attention(person, cue="", now=None, cap=ATTN_CAP, owners=("them",), min_score=0.12, wait_s=0.8):
    """-> the few situations worth having in mind now: [(score, situation, why, history)], best first"""
    now = now or time.time()
    X = [x for x in all_for(person) if x["owner"] in owners and x["status"] != "superseded"]
    if not X:
        return []
    S = _relative(_sims(cue, [x["what"] for x in X], wait_s=wait_s)) if cue else {}
    R, TM = [], []
    for i, x in enumerate(X):
        ig = int((json.loads(x.get("ext") or "{}") or {}).get("ignored") or 0)
        sc, why = score(x, S.get(i) if S else None, now, ig)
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


def block(person, cue="", now=None, cap=ATTN_CAP):
    """the lines for the prompt of THEIR OWN chat: what is going on in their life that is worth having in mind now"""
    now = now or time.time()
    A = attention(person, cue, now, cap)
    _SHOWN[person] = [x["sid"] for sc, x, why, H in A]
    if not A:
        return ""
    n = count(person)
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
        L.append("- [%s] %s (%s) - why it is in mind: %s" % (x["kind"], x["what"], "; ".join(bits), ", ".join(why) or "-"))
    return "\n".join(L)


def for_read(person, cue="", cap=10):
    """for his intuition's read (kino_read): the situations it may update or close - the ones in attention AND the ones the
    moment touches by meaning, dormant or settled ones included, so an old situation is updated instead of doubled"""
    A = attention(person, cue, cap=cap, min_score=0.0)
    return " | ".join("[%s] %s (%s, since %s)" % (x["sid"], x["what"][:140], x["status"], _hm(x["t0"], "%d/%m/%y"))
                      for sc, x, why, H in A)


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
    """kino_read 'life_threads' items [{id, what, status, news, kind?, importance?, sensitive?, expect?, expect_t?}] and its
    'upcoming' {what, due} -> the store. Ids are this store's short ids (given to the reading by for_read)."""
    now = float(now or time.time())
    known = {x["sid"]: x for x in all_for(person)}
    out = []
    for it in items or []:
        sid = str(it.get("id") or "").strip().strip("[]")
        st = str(it.get("status") or "").lower()
        if sid in known:
            develop(person, sid, it.get("news") or "", status="resolved" if st == "resolved" else None, t=now,
                    importance=it.get("importance"), sensitive=it.get("sensitive"),
                    expect_t=it.get("expect_t"), expect_what=it.get("expect") if it.get("expect") else None)
            out.append(sid)
        elif st in ("new", "update") and len(str(it.get("what") or "")) >= 4 and (sid := _same_as(person, it["what"], known)):
            develop(person, sid, it.get("news") or "", t=now)
            out.append(sid)
        elif st in ("new", "update") and len(str(it.get("what") or "")) >= 4:
            sid = add(person, it["what"], kind=str(it.get("kind") or "ongoing"), importance=it.get("importance") or 3,
                      sensitive=bool(it.get("sensitive")), feel=it.get("feel") or "", expect_t=it.get("expect_t") or 0,
                      expect_what=it.get("expect") or "", t=now)
            if sid and it.get("news"):
                develop(person, sid, it["news"], t=now)
            out.append(sid)
    if upcoming and len(str(upcoming.get("what") or "")) >= 6:
        W = [x for x in known.values() if x["kind"] == "event" and x["status"] == "active"]
        if not any(x["what"] == upcoming["what"] for x in W):
            out.append(add(person, upcoming["what"], kind="event", importance=upcoming.get("importance") or 3,
                           expect_t=float(upcoming.get("due") or 0), expect_what="how it went", t=now))
    return out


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
        hid = it.get("id") or by_what.get(it.get("what"))
        sid = by_h3(person, hid) if hid else ""
        st = str(it.get("status") or "").lower()
        if sid:
            develop(person, sid, it.get("news") or "", status="resolved" if st == "resolved" else None, t=now)
        elif st != "resolved" and len(str(it.get("what") or "")) >= 4:
            sid = add(person, it["what"], kind="ongoing", t=now, ext={"h3": hid} if hid else None)
            if sid and it.get("news"):
                develop(person, sid, it["news"], t=now)
        if sid:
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
