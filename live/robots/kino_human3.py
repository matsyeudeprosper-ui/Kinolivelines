"""kino_human3.py (2026-11-03, owner: "the things humans naturally do and Kino isn't yet doing - go"). Nine more of them, each
fed by what already happens (his intuition read after each message, the chat itself, his trust and closeness records),
each giving him information - never an instruction about what to say. Any field of life.

 1 habits     what a person's BEHAVIOUR shows they like, not only their words: how they answer his messages (long / short,
              with numbers, with a question; kino_patterns adds the hour and weekday) as records for kino_patterns - hunches re-checked on new data
 2 followup   what is coming up in their life (kino_read 'upcoming'), held with a date; when it has happened and they are
              around, it is there for him to ask about - once
 3 memory     an older word nobody has repeated since is held less surely ("if I remember right") - in kino_ways.block
 4 shared     words, nicknames, expressions the two of them made theirs (kino_read 'shared_term'), growing with use
 5 friction   a tense moment (kino_read 'friction'), kept for hours with what happened since - repair is a later thing
 6 rituals    how their days together usually go: when they turn up, how they open, when they go quiet - learned
 7 values     (in kino_conflict.values_check) a request that goes against his own values or clearly against the person's
              good is refused kindly, once, with the reason - his constitution decides, not a list
 8 wisdom     (kino_wisdom) what many people taught him, without anyone in it
10 fatigue    how long this stretch has been, how sharp he has been in it
11 questions  a question either of them asked that the talk moved past unanswered stays open until it is taken up
12 threads    a talk about something else that a trade event cut into: where it was, until the talk comes back to it
13 life       (2026-12-09) an ongoing situation in their life with no date - a worry, an outcome they wait for, someone
              close's situation, a project of their own (kino_read 'life_threads') - carried until it is resolved or let go
              (stale after 30 days), with when he last brought it up, so he neither forgets nor nags. Their threads, their
              follow-ups and the questions left hanging are ranked together (age and kind) and shown as ONE block in their
              own chat only. Switch: kino_economy_config.json "life_threads": on | off | shadow (absent = shadow: captured and
              logged, the old lines shown, kino_social.memfocus not reserving a slot)
(closeness itself lives in kino_social.block - one measure, not two)
"""
import io, json, os, re, sys, threading, time, calendar

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
STORE = os.path.join(HERE, "kino_human3.json")
_LOCK = __import__("kino_state").xlock("kino_human3")
CONFIG = os.path.join(HERE, "kino_economy_config.json")
LOG = os.path.join(HERE, "kino_life_threads.log")     # metadata only (person, id, status) - the words stay in the store
LIFE_HEAD = "THEIR LIFE, WHAT YOU CARRY FOR THEM"      # kino_social.memfocus / kino_focus reserve a place for this block
THREAD_STALE = 30 * 86400                              # a thread nobody has spoken of for 30 days is let go
THREAD_MAX = 12
DUE_KEEP = 7 * 86400                                   # a due follow-up stays askable this long (was 3 days, then gone)


def life_mode():
    """the owner's switch, read at call time: on | off | shadow (absent or unreadable = shadow)"""
    try:
        v = json.load(io.open(CONFIG, encoding="utf-8")).get("life_threads", "shadow")
    except Exception:
        return "shadow"
    if v is False:
        return "off"
    v = str(v if v is not None else "shadow").strip().lower()
    return v if v in ("on", "off", "shadow") else "shadow"


def _lt_log(line):
    try:
        io.open(LOG, "a", encoding="utf-8").write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), line))
    except Exception:
        pass


def _threads_in(j):
    """kino_read 'life_threads' -> [{id, what, status, news}] (cleaned; at most 6 a read)"""
    LT = j.get("life_threads") or []
    if isinstance(LT, dict):
        LT = [LT]
    out = []
    for x in LT[:6] if isinstance(LT, list) else []:
        if not isinstance(x, dict):
            continue
        st = str(x.get("status") or "").strip().lower()
        what = " ".join(str(x.get("what") or "").split())[:200]
        tid = str(x.get("id") or "").strip().strip("[]")[:12]
        if st not in ("new", "update", "resolved", "redirect") or (len(what) < 4 and not tid):
            continue
        it = {"id": tid, "what": what, "status": st, "news": " ".join(str(x.get("news") or "").split())[:200]}
        for k in ("title", "nature", "whose", "entries", "links", "milestone", "stop", "next", "progress", "sensitive",
                  "importance", "people", "reaction"):                       # 2026-12-09 universal threads: kino_lifemem keeps these (human3 ignores them)
            if x.get(k) not in (None, "", []):
                it[k] = x[k]
        out.append(it)
    return out


def _load():
    try:
        return json.load(io.open(STORE, encoding="utf-8"))
    except Exception:
        return {}


def _mut(fn):
    with _LOCK:
        d = _load()
        out = fn(d)
        tmp = STORE + ".tmp"
        json.dump(d, io.open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        os.replace(tmp, STORE)
        return out


def _close(a, B, bar=None):
    """which texts of B speak of the same thing as a - by meaning, any language (2026-12-08: no shared-word counting)"""
    try:
        import kino_recall as KR
        return KR.close(a, B, KR.ABOUT if bar is None else getattr(KR, bar))
    except Exception:
        return [False] * len(B)


# ---- from his intuition read (kino_read), once per message ----------------------------------------------------------
def from_read(person, j, last_msg=None):
    last_msg = last_msg or {}
    now = float(last_msg.get("t") or time.time())
    up = " ".join(str(j.get("upcoming") or "").split())[:200]
    when = str(j.get("upcoming_when") or "").strip().lower()[:40]
    term = " ".join(str(j.get("shared_term") or "").split())[:60]
    fr = " ".join(str(j.get("friction") or "").split())[:200]
    ag = " ".join(str(j.get("asks_against") or "").split())[:240]
    ra = " ".join(str(j.get("re_asked") or "").split())[:240]
    ux = " ".join(str(j.get("unexplained") or "").split())[:200]
    lr = " ".join(str(j.get("likely_reason") or "").split())[:200]
    try:
        wi = float(j.get("why_interest") or 0)
    except Exception:
        wi = 0.0
    dq = " ".join(str(j.get("dropped_question") or "").split())[:200]
    an = " ".join(str(j.get("answered_now") or "").split())[:200]
    dom = " ".join(str(j.get("domain") or "").lower().split())[:40]
    ab = " ".join(str(j.get("talking_about") or "").split())[:160]

    _P0 = _load().get(person) or {}                # what is the same thing is looked at before the store is held
    _Q0 = [q["q"] for q in _P0.get("questions") or []]
    _ans = set(q for q, k in zip(_Q0, _close(an, _Q0)) if k) if an else set()
    _dqd = set(q for q, k in zip(_Q0, _close(dq, _Q0)) if k) if len(dq) >= 8 else set()
    _U0 = [x["what"] for x in _P0.get("upcoming") or [] if not x.get("asked")]
    _upd = set(u for u, k in zip(_U0, _close(up, _U0, "SAME")) if k) if len(up) >= 6 else set()
    _lt = _threads_in(j) if life_mode() != "off" else []
    _lm = "off"
    try:                                               # 2026-12-09 S1 (kino_lifemem): on = the reading saw the durable store's ids,
        import kino_lifemem as _KLM                    # the items go there (not doubled here); shadow = mirrored there by id
        _lm = _KLM.mode()
    except Exception:
        _KLM = None
    _lt_lm = [dict(it) for it in _lt]
    _lt = [dict(it, status="update" if it["status"] == "redirect" else it["status"]) for it in _lt   # 2026-12-09: Kino's own
           if str(it.get("whose") or "").strip().lower() != "kino"]                                  # life is never their thread
    if _lm == "on":
        _lt = []
    _T0 = [t for t in _P0.get("threads") or [] if now - float(t.get("t") or 0) < THREAD_STALE]
    _ids0 = set(t["id"] for t in _T0)
    for it in _lt:                                     # the same thing by meaning (any language), before the store is held
        if it["id"] not in _ids0:
            it["id"] = ""
            if _T0 and it["what"]:
                it["id"] = next((t["id"] for t, k in zip(_T0, _close(it["what"], [t["what"] for t in _T0], "ALIKE")) if k), "")

    def f(d):
        P = d.setdefault(person, {})
        Q = [q for q in P.get("questions") or [] if now - q["t"] < 2 * 86400]
        if an:
            Q = [q for q in Q if q["q"] not in _ans]
        if len(dq) >= 8 and not any(q["q"] == dq or q["q"] in _dqd for q in Q):
            Q.append({"t": now, "q": dq})
        P["questions"] = Q[-5:]
        if dom:
            th = P.get("thread") or {}
            if dom == (P.get("thread_prev") or {}).get("domain"):
                P["thread_prev"] = None                # the talk came back to it
            elif dom != th.get("domain") or now - float(th.get("t") or 0) > 6 * 3600:
                P["thread_prev"] = th or None
            P["thread"] = {"domain": dom, "about": ab, "t": now, "t0": th.get("t0") if dom == th.get("domain") else now}
        _day(P, now, str(last_msg.get("text") or ""))
        if len(ag) >= 6:
            P["against"] = {"t": now, "what": ag}
        if len(ux) >= 6 and wi >= 0.6:                 # 2026-11-04 (owner: "he barely asks why - humans do when appropriate")
            P["why_moment"] = {"t": now, "what": ux, "w": wi, "guess": lr}
        if len(ra) >= 8:
            P["misreads"] = (P.get("misreads") or [])[-19:] + [{"t": now, "what": ra}]
        if len(up) >= 6:
            due = _due(when, now)
            U = P.setdefault("upcoming", [])
            if not any((x["what"] == up or x["what"] in _upd) and not x.get("asked") for x in U):
                U.append({"what": up, "when": when, "due": due, "t": now, "asked": False})
            P["upcoming"] = U[-12:]
        if len(term) >= 2:
            T = P.setdefault("terms", {})
            k = term.lower()
            T[k] = {"term": term, "n": int((T.get(k) or {}).get("n", 0)) + 1, "t": now, "t0": (T.get(k) or {}).get("t0", now)}
        if len(fr) >= 6:
            P["friction"] = (P.get("friction") or [])[-5:] + [{"t": now, "what": fr}]
        if _lt or P.get("threads"):
            _threads_apply(P, _lt, now, person)
    _mut(f)
    if _KLM is not None and _lm != "off":
        try:                                           # 2026-12-09 retrieval v2: who the conversation is about, for the next turns
            _KLM.mentioned(person, j.get("mentioned") or [], now)
        except Exception:
            pass
    if _KLM is not None and _lm != "off" and (_lt_lm or len(up) >= 6):
        try:                                           # after human3's lock is released (never one lock inside the other)
            _upi = {"what": up, "due": _due(when, now)} if len(up) >= 6 else None
            if _lm == "on":
                _KLM.from_read(person, _lt_lm, upcoming=_upi, now=now)
            else:
                _KLM.capture_h3(person, _lt_lm, _upi, (_load().get(person) or {}).get("threads") or [], now)
        except Exception as e:
            _lt_log("LIFEMEM_ERR %s %s" % (person, str(e)[:120]))


def _threads_apply(P, items, now, person):
    """inside the store's lock: no model, no embedding, no other lock here"""
    T = [t for t in P.get("threads") or [] if now - float(t.get("t") or 0) < THREAD_STALE]
    for t in P.get("threads") or []:
        if t not in T:
            _lt_log("STALE %s %s" % (person, t.get("id")))
    by = {t["id"]: t for t in T}
    for it in items:
        t = by.get(it["id"]) if it["id"] else None
        if it["status"] == "resolved":
            if t:
                T.remove(t)
                by.pop(t["id"], None)
                _lt_log("RESOLVED %s %s" % (person, t["id"]))
            continue
        if t:
            t["t"] = max(float(t.get("t") or 0), now)
            if it["news"] and not any(n.get("text") == it["news"] for n in t.get("news") or []):
                t["news"] = (t.get("news") or [])[-2:] + [{"t": now, "text": it["news"]}]
            _lt_log("UPDATE %s %s" % (person, t["id"]))
        elif len(it["what"]) >= 4:
            P["thread_n"] = int(P.get("thread_n") or 0) + 1
            t = {"id": "t%d" % P["thread_n"], "what": it["what"], "t0": now, "t": now, "asked": 0, "n_asked": 0,
                 "news": [{"t": now, "text": it["news"]}] if it["news"] else []}
            T.append(t)
            by[t["id"]] = t
            _lt_log("NEW %s %s" % (person, t["id"]))
    T.sort(key=lambda t: -float(t.get("t") or 0))
    P["threads"] = T[:THREAD_MAX]


def threads(person, now=None):
    now = now or time.time()
    return [t for t in (_load().get(person) or {}).get("threads") or [] if now - float(t.get("t") or 0) < THREAD_STALE]


def threads_for_read(person):
    """for his intuition's read (kino_read): the threads he carries for them, so it updates or closes one, never doubles it"""
    return " | ".join("[%s] %s (since %s)" % (t["id"], t["what"][:140], time.strftime("%d/%m", time.gmtime(float(t["t0"]))))
                      for t in threads(person))


def _day(P, t, text):
    """one of their messages, into the record of their days (rituals) and of how long they have known him (closeness)"""
    k = time.strftime("%Y-%m-%d", time.gmtime(t))
    D = P.setdefault("days", {})
    x = D.get(k)
    w = (re.findall(r"[a-zà-ÿ']+", text.lower()) or [""])[0]
    if x is None:
        x = D[k] = {"first": t, "last": t, "n": 0, "h": [0] * 24}
    x["first"], x["last"] = min(x["first"], t), max(x["last"], t)
    x["n"] += 1
    x.setdefault("h", [0] * 24)[time.gmtime(t).tm_hour] += 1
    if w and t - float(P.get("last_t") or 0) > 4 * 3600:   # back after a long gap: how he opens
        O = P.setdefault("opens", {})
        O[w] = int(O.get(w, 0)) + 1
    P["last_t"] = max(float(P.get("last_t") or 0), t)
    for old in sorted(D)[:-60]:
        D.pop(old, None)
    P["first_seen"] = min(float(P.get("first_seen") or t), t)
    P["n"] = int(P.get("n") or 0) + 1


def seed(person, msgs):
    """once: their past messages, so rituals and closeness start from the history, not from today"""
    def f(d):
        P = d.setdefault(person, {})
        if P.get("seeded"):
            return
        for m in msgs:
            if m.get("role") == "user" and m.get("t"):
                _day(P, float(m["t"]), str(m.get("text") or ""))
        P["seeded"] = True
    _mut(f)


def open_questions(person):
    now = time.time()
    return [q for q in (_load().get(person) or {}).get("questions") or [] if now - q["t"] < 2 * 86400]


def questions_line(person):
    Q = open_questions(person)
    if not Q:
        return ""
    return ("Questions left hanging between you (the talk moved on before they were answered): %s."
            % " | ".join("%s (%s UTC)" % (q["q"], time.strftime("%d/%m %H:%M", time.gmtime(q["t"]))) for q in Q[-3:]))


def thread_line(person, msgs):
    """a talk about something else that a trade event came into, and the talk has not come back to it"""
    P = _load().get(person) or {}
    th, pv = P.get("thread") or {}, P.get("thread_prev") or {}
    now = time.time()
    if not pv or not pv.get("domain") or pv.get("domain") == th.get("domain") or now - float(pv.get("t") or 0) > 6 * 3600 \
            or pv["domain"] in ("trading", "robots", "kino"):      # a trade event cutting into trade talk cuts nothing
        return ""
    ev = [m for m in msgs if m.get("role") == "ai" and m.get("event") and float(pv.get("t") or 0) - 60 <= float(m.get("t") or 0) <= float(th.get("t0") or now) + 60]
    if not ev:
        return ""                                      # they changed subject themselves - nothing was cut off
    return ("At %s UTC you two were on %s (%s) when a trade event came in (%s); the talk has been on %s since and has not come back to it."
            % (time.strftime("%H:%M", time.gmtime(float(pv["t"]))), pv["domain"], pv.get("about") or "-",
               str(ev[0].get("event") or "")[:60], th.get("domain") or "-"))


def misread_line(person):
    now = time.time()
    R = [x for x in (_load().get(person) or {}).get("misreads") or [] if now - x["t"] < 7 * 86400]
    if not R:
        return ""
    fresh = [x for x in R if now - x["t"] < 2 * 3600]
    L = []
    if fresh:
        L.append("He just had to ask you twice (%s UTC): %s." % (time.strftime("%H:%M", time.gmtime(fresh[-1]["t"])), fresh[-1]["what"]))
    if len(R) >= 2:
        L.append("Questions of his you misread this week: %d (e.g. %s)." % (len(R), " | ".join(x["what"][:90] for x in R[-2:])))
    return " ".join(L)


def against_line(person):
    a = (_load().get(person) or {}).get("against")
    if not a or time.time() - a["t"] > 1800:
        return ""
    return ("His recent request sits against what you stand for (%s UTC): %s. Your values are yours - a person who cares can say no, "
            "kindly, once, with the reason, and offer what they can do instead." % (time.strftime("%H:%M", time.gmtime(a["t"])), a["what"]))


def _due(when, now):
    g = time.gmtime(now)
    day0 = calendar.timegm((g.tm_year, g.tm_mon, g.tm_mday, 0, 0, 0))
    w = when or ""
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", w)
    if m:
        return calendar.timegm((int(m.group(1)), int(m.group(2)), int(m.group(3)), 18, 0, 0))
    m = re.search(r"(\d{4})-(\d{2})(?!-?\d)", w)            # 2026-12-09: only the month known ('in March') -> mid-month, not tomorrow
    if m and 1 <= int(m.group(2)) <= 12:
        return calendar.timegm((int(m.group(1)), int(m.group(2)), 15, 18, 0, 0))
    m = re.search(r"in (\d+) (day|hour)", w)
    if m:
        return now + int(m.group(1)) * (86400 if m.group(2) == "day" else 3600)
    if "tomorrow" in w or "demain" in w:
        return day0 + 86400 + 17 * 3600
    if "tonight" in w or "evening" in w or "ce soir" in w:
        return day0 + 21 * 3600
    if "today" in w or "later" in w or "aujourd" in w:
        return now + 3 * 3600
    if "week" in w or "semaine" in w:
        return now + 4 * 86400
    return now + 86400


def note_said(person, say):
    """after each of his replies (background): something in their life that is due and that he has now asked about, in his
    own words and language, is asked"""
    now = time.time()
    if not str(say or "").strip():
        return
    try:                                               # a QUESTION of his about the rule he follows without knowing why:
        import kino_recall as KR                       # the why is asked (any language - the question mark and the meaning)
        _w = _why_cand(person)
        if _w and KR.spoken([_w["topic"] + ": " + _w["said"]], say, asking=True)[0]:
            _mut(lambda d: d.setdefault(person, {}).setdefault("why_asked", {}).__setitem__(_w["topic"], now))
    except Exception:
        pass
    try:                                               # 2026-12-09 S1: what the durable store put in his mind and he spoke of
        import kino_lifemem as _KLMn
        _sh = _KLMn.shown(person) if _KLMn.mode() == "on" else []
        if _sh:
            import kino_recall as KR
            _X = {x["sid"]: x for x in _KLMn.all_for(person)}
            _sh = [i for i in _sh if i in _X]
            _K = KR.spoken([_X[i]["what"] for i in _sh], say)
            _hit = [i for i, k in zip(_sh, _K) if k]
            if _hit:
                _KLMn.raised(person, _hit, now)
    except Exception:
        pass
    P0 = _load().get(person) or {}
    U = [x for x in P0.get("upcoming") or [] if not x.get("asked") and x["due"] <= now]
    # 2026-12-09 (life threads): a thread he brought up is dated, so he does not bring it up again the next turn
    TH = [t for t in P0.get("threads") or [] if now - float(t.get("asked") or 0) > 3600] if life_mode() != "off" else []
    if not U and not TH:
        return
    hit, thit = set(), set()
    try:
        import kino_recall as KR
        W = [x["what"] for x in U] + [t["what"] for t in TH]
        K = KR.spoken(W, say)
        hit = set(x["what"] for x, k in zip(U, K[:len(U)]) if k)
        thit = set(t["id"] for t, k in zip(TH, K[len(U):]) if k)
    except Exception:
        pass
    if not hit and not thit:
        return

    def mark(d):
        P = d.get(person) or {}
        for x in P.get("upcoming") or []:
            if not x.get("asked") and x["due"] <= now and x["what"] in hit:
                x["asked"] = True
        for t in P.get("threads") or []:
            if t.get("id") in thit:
                t["asked"], t["n_asked"] = now, int(t.get("n_asked") or 0) + 1
    _mut(mark)
    for i in sorted(thit):
        _lt_log("RAISED %s %s" % (person, i))


def _ranked(P, now):
    """2026-12-09 (a member's dream, a friend's appeal, a job hunt and a money worry were never asked about: the list showed
    only the two NEWEST due items and dropped them 3 days after; his own deliverables, filed as 'upcoming', took both
    places). Everything he carries for them, scored by kind and by how long it has gone untouched - an old thread rises
    instead of being pushed out by a new one; something he brought up in the last day sinks (a friend does not nag).
    -> [(score, kind, item)], best first; kind = thread | due | soon | question"""
    R = []
    day = 86400.0
    for t in P.get("threads") or []:
        if now - float(t.get("t") or 0) >= THREAD_STALE:
            continue
        last = max(float(t.get("t") or 0), float(t.get("asked") or 0))
        s = 0.55 + 0.45 * min(1.0, (now - last) / (4 * day))
        if now - float(t.get("asked") or 0) < day:
            s *= 0.3
        R.append((s, "thread", t))
    for x in P.get("upcoming") or []:
        if x.get("asked"):
            continue
        due = float(x.get("due") or 0)
        if due <= now < due + DUE_KEEP:
            late = (now - due) / day
            R.append(((0.7 + 0.3 * min(1.0, late)) * max(0.45, 1.0 - max(0.0, late - 3) / 8.0), "due", x))
        elif now < due < now + 2 * day:
            R.append((0.5, "soon", x))
    for q in P.get("questions") or []:
        if now - float(q.get("t") or 0) < 2 * day:
            R.append((0.6, "question", q))
    R.sort(key=lambda r: (-r[0], -float(r[2].get("t") or 0)))
    return R


def _hm(t, f="%d/%m %H:%M"):
    return time.strftime(f, time.gmtime(float(t or 0)))


def life_block(person, now=None, cap=5):
    """switch on: their threads, the follow-ups and the questions left hanging, as ONE block (their own chat only)"""
    now = now or time.time()
    R = _ranked(_load().get(person) or {}, now)[:cap]
    if not R:
        return ""
    L = [LIFE_HEAD + " (what is going on in their life that a friend keeps in mind - private to this chat; yours to bring "
         "up when it fits, or not):"]
    for s, k, x in R:
        if k == "thread":
            nw = (x.get("news") or [])[-1:]
            L.append("- ongoing: %s (since %s%s; %s)" % (
                x["what"], _hm(x.get("t0"), "%d/%m"), ("; latest: %s (%s)" % (nw[0]["text"], _hm(nw[0]["t"], "%d/%m"))) if nw else "",
                ("you last brought it up %s" % _hm(x["asked"])) if x.get("asked") else "you have not brought it up yet"))
        elif k == "due":
            L.append("- it has happened by now and you have not asked how it went: %s (they mentioned it %s UTC)" % (x["what"], _hm(x["t"])))
        elif k == "soon":
            L.append("- coming up for them: %s (%s)" % (x["what"], x.get("when") or ""))
        else:
            L.append("- left hanging between you, unanswered: %s (%s UTC)" % (x["q"], _hm(x["t"])))
    return "\n".join(L)


def followup_line(person, ai_texts, ranked=False):
    now = time.time()
    P = _load().get(person) or {}                      # (whether he asked is noticed after each of his replies: note_said)
    if ranked:                                         # 2026-12-09: by kind and age, not the two newest (see _ranked)
        R = _ranked(P, now)
        due = [x for s, k, x in R if k == "due"][:3]
        soon = [x for s, k, x in R if k == "soon"][:2]
        L = []
        if due:
            L.append("In his life, something he told you about has happened by now and you have not asked how it went: %s. A friend "
                     "asks, once, when it fits." % " | ".join("%s (he mentioned it %s UTC)" % (x["what"], _hm(x["t"])) for x in due))
        if soon:
            L.append("Coming up for him soon: %s." % " | ".join("%s (%s)" % (x["what"], x.get("when") or "") for x in soon))
        return " ".join(L)
    due = []
    for x in (P.get("upcoming") or []):
        if not x.get("asked") and x["due"] <= now < x["due"] + 3 * 86400:
            due.append(x)
    soon = [x for x in (P.get("upcoming") or []) if not x.get("asked") and now < x["due"] < now + 2 * 86400]
    L = []
    if due:
        L.append("In his life, something he told you about has happened by now and you have not asked how it went: %s. A friend asks, "
                 "once, when it fits." % " | ".join("%s (he mentioned it %s UTC)" % (x["what"], time.strftime("%d/%m %H:%M", time.gmtime(x["t"]))) for x in due[-2:]))
    if soon:
        L.append("Coming up for him soon: %s." % " | ".join("%s (%s)" % (x["what"], x.get("when") or "") for x in soon[-2:]))
    return " ".join(L)


def shared_line(person):
    T = (_load().get(person) or {}).get("terms") or {}
    if not T:
        return ""
    top = sorted(T.values(), key=lambda x: (-x["n"], -x["t"]))[:6]
    return "Words that are yours and his (you two made them yours, they grow with use): " + ", ".join(
        "\"%s\" (%d×)" % (x["term"], x["n"]) for x in top) + "."


def friction_line(person, msgs, read):
    F = (_load().get(person) or {}).get("friction") or []
    now = time.time()
    F = [x for x in F if now - x["t"] < 12 * 3600]
    if not F:
        return ""
    last = F[-1]
    since = [m for m in msgs if float(m.get("t") or 0) > last["t"] and m.get("role") in ("user", "ai")]
    return ("Earlier (%s UTC) there was tension between you: %s. Since then: %d messages between you; how he seems now: %s. "
            "Between people, that kind of thing is sometimes mended later, lightly - or left alone if it has passed."
            % (time.strftime("%H:%M", time.gmtime(last["t"])), last["what"], len(since), (read or {}).get("mood") or "-"))


# ---- 6 rituals: learned from the chat ----------------------------------------------------------------------------------
def rituals_line(person, tz_h=0):
    """his rhythm, learned from when he writes: the quiet stretch of his day (found where it is, across midnight or not),
    when he comes back, how he opens after a long gap"""
    now = time.time()
    P3 = _load().get(person) or {}
    days = [x for x in (P3.get("days") or {}).values() if now - x["first"] < 21 * 86400 and x.get("h")]
    if len(days) < 5:
        return ""
    H = [sum(x["h"][i] for x in days) for i in range(24)]
    tot = float(sum(H)) or 1.0
    best = (0, 0)                                      # the longest run of hours (circular) holding under 2% of his messages
    for st in range(24):
        ln, acc = 0, 0.0
        while ln < 23 and acc + H[(st + ln) % 24] <= 0.02 * tot:
            acc += H[(st + ln) % 24]
            ln += 1
        if ln > best[1]:
            best = (st, ln)
    O = P3.get("opens") or {}
    op = max(O.items(), key=lambda x: x[1]) if O else None
    peak = max(range(24), key=lambda i: H[i])
    lh = lambda h: (h + tz_h) % 24                      # his own clock
    L = ["His rhythm (from %d days of the last three weeks, HIS local time): busiest around %02dh" % (len(days), lh(peak))]
    if best[1] >= 3:
        L.append("usually quiet from %02dh to %02dh and back around %02dh" % (lh(best[0]), lh(best[0] + best[1]), lh(best[0] + best[1])))
    if op and op[1] >= 3:
        L.append("after a long gap he often opens with \"%s\"" % op[0])
    return "; ".join(L) + "."


# ---- 10 fatigue ----------------------------------------------------------------------------------------------------
def fatigue_line(person, msgs):
    T = [float(m.get("t") or 0) for m in msgs if m.get("role") in ("user", "ai")]
    if len(T) < 10:
        return ""
    start = T[-1]
    for i in range(len(T) - 1, 0, -1):
        if T[i] - T[i - 1] > 25 * 60:
            break
        start = T[i - 1]
    span = (T[-1] - start) / 3600.0
    n = sum(1 for t in T if t >= start)
    if span < 1.5:
        return ""
    try:
        R = json.load(io.open(os.path.join(HERE, "kino_rumination.json"), encoding="utf-8")).get(person) or {}
        sl = sum(1 for x in R.get("open") or [] if float(x["t"]) >= start)
    except Exception:
        sl = 0
    return ("This stretch with him has lasted %.1f h without a real break (%d messages); slips of yours in it: %d. Long stretches "
            "wear anyone down - sharpness drops; a pause is something either of you can call." % (span, n, sl))


# ---- 1 habits: an adapter for kino_patterns ------------------------------------------------------------------------
def habits_line(person, msgs):
    R = []
    M = [m for m in msgs if m.get("role") in ("user", "ai") and str(m.get("text") or "").strip()]
    for i, m in enumerate(M[:-1]):
        if m.get("role") != "ai":
            continue
        nxt = next((x for x in M[i + 1:] if x.get("role") == "user"), None)
        t = float(m.get("t") or 0)
        replied = 1.0 if nxt and float(nxt.get("t") or 0) - t < 1200 else 0.0
        tx = str(m["text"])
        w = len(tx.split())
        R.append({"t": t, "y": replied, "attrs": {
            "your message length": "short (<25 words)" if w < 25 else "medium" if w < 60 else "long (60+ words)",
            "numbers in it": "3+ numbers" if len(re.findall(r"\d[\d.,]*", tx)) >= 3 else "few numbers",
            "ends with a question": "yes" if tx.rstrip().endswith("?") else "no"}})
    try:
        import kino_patterns as KP
        if len(R) >= 20:
            KP.update(person, "answers to your messages (1 = he answered within 20 min)", R[-200:], "")
    except Exception:
        pass
    return ""          # the patterns block (kino_patterns.block) shows it with the other records


def block(person, msgs, read=None, tz_h=0):
    ai = [str(m.get("text") or "") for m in msgs if m.get("role") == "ai"]
    habits_line(person, msgs)
    mode = life_mode()                                 # 2026-12-09: on = one block for their life (threads + follow-ups +
    _lmb = ""
    try:                                               # 2026-12-09 S1: life_memory on -> their life from the durable store,
        import kino_lifemem as _KLMb                   # chosen by the moment (their last message) and by time
        if _KLMb.mode() == "on":
            _lmb = _KLMb.block(person, next((str(m.get("text") or "") for m in reversed(msgs) if m.get("role") == "user"), ""))
            try:                                       # 2026-12-09 point 3: his own life as they know it (reciprocal)
                _kb = _KLMb.kino_block(person)
                if _kb:
                    _lmb = (_lmb + "\n" + _kb) if _lmb else _kb
            except Exception:
                pass
    except Exception:
        _lmb = ""
    if _lmb:
        fl, ql = _lmb, questions_line(person)
    elif mode == "on":                                 # questions, ranked); shadow = the old lines, ranked; off = as before
        fl, ql = life_block(person), ""
    else:
        fl, ql = followup_line(person, ai, ranked=mode == "shadow"), questions_line(person)
    L = [x for x in (against_line(person), misread_line(person), names_line(person), rules_outcome_line(person), why_moment_line(person, msgs), why_line(person, ai), fl, ql, thread_line(person, msgs), shared_line(person),
                     friction_line(person, msgs, read), rituals_line(person, tz_h), fatigue_line(person, msgs)) if x]
    return "\n".join(L)



# ---- 2026-11-04 (owner list 12) ---------------------------------------------------------------------------------------
# 1 a name corrected once stays corrected: "not 1-minute candles - the candles of my chart"
def add_name(person, old, new):
    old, new = " ".join(str(old).split())[:60], " ".join(str(new).split())[:60]
    if len(old) < 3 or len(new) < 3 or old.lower() == new.lower():
        return

    def f(d):
        P = d.setdefault(person, {})
        N = [x for x in P.get("names") or [] if x["old"].lower() != old.lower()]
        N.append({"old": old, "new": new, "t": time.time()})
        P["names"] = N[-20:]
    _mut(f)


def apply_names(person, text):
    """his outgoing words: a name he was corrected on becomes theirs (plural first, then singular, any case)"""
    out = str(text or "")
    for x in (_load().get(person) or {}).get("names") or []:
        o, n = x["old"], x["new"]
        for oo, nn in ((o + "s", (n[:-1] + "s" if n.endswith("s") else n.replace("candle ", "candles ", 1) if "candle " in n else n + "s")), (o, n)):
            out = re.sub(r"(?i)\b" + re.escape(oo) + r"\b", nn, out)
    return out


def names_line(person):
    N = (_load().get(person) or {}).get("names") or []
    if not N:
        return ""
    return "What he calls things (his word, not the one you were corrected on): " + "; ".join("\"%s\" (not \"%s\")" % (x["new"], x["old"]) for x in N[-6:]) + "."


# 3 his results, after each change of their rules
def note_trade(person, t_close, pl, t_open=None):
    def f(d):
        P = d.setdefault(person, {})
        T = P.setdefault("trades", [])
        if not any(abs(float(x["t"]) - float(t_close)) < 30 for x in T):
            T.append({"t": float(t_close), "pl": float(pl), "t0": float(t_open or t_close)})
        P["trades"] = T[-300:]
    _mut(f)


def rules_outcome_line(person):
    try:
        import kino_ways as KW
        items = sorted(KW.entries(person), key=lambda x: -x["t"])
    except Exception:
        return ""
    T = (_load().get(person) or {}).get("trades") or []
    now = time.time()
    out = []
    for x in items:
        if now - x["t"] > 7 * 86400:
            break
        after = [r for r in T if r["t0"] >= x["t"]]
        if not after:
            continue
        w = sum(1 for r in after if r["pl"] > 0)
        out.append("since \"%s\" (%s UTC): %d trade%s, %d won, %+.2f $" % (x["topic"], time.strftime("%d/%m %H:%M", time.gmtime(x["t"])),
                                                                      len(after), "" if len(after) == 1 else "s", w, sum(r["pl"] for r in after)))
        if len(out) >= 3:
            break
    if not out:
        return ""
    return "How his trades went after each recent change of his rules (few trades say little - this is what came, not proof): " + " | ".join(out) + "."


# 4 why a rule is the way it is - a student asks, once, at a calm moment
def why_moment_line(person, msgs):
    """he just said something without the reason, and it is the kind of thing a friend would want to understand - fresh for
    15 min, gone once Kino has asked him anything since"""
    x = (_load().get(person) or {}).get("why_moment")
    now = time.time()
    if not x or now - x["t"] > 900:
        return ""
    if any(m.get("role") == "ai" and float(m.get("t") or 0) > x["t"] and "?" in str(m.get("text") or "") for m in msgs[-6:]):
        return ""
    # 2026-11-04 (owner: "he is supposed to be smarter than a human - asking why must be for a good reason"): a sharp person
    # works the reason out first; asks only what cannot be worked out, and asks it by checking the guess, not with a bare "why"
    return ("He just said this without the reason: %s (how much you would want to know why: %.1f). %s Ask only if it truly matters "
            "and the moment allows (not in the middle of something, not when he is busy)."
            % (x["what"], x["w"], ("Your best guess at the reason, from what you know of him: %s - if you ask, check the guess ('is it "
                                   "because...?') rather than a bare why; if you are fairly sure, there may be nothing to ask." % x["guess"])
               if x.get("guess") else "You cannot work the reason out from what you know - this is the kind a sharp friend asks."))


def _why_cand(person):
    """the rule of his he follows without knowing why, that he would ask about first (or None)"""
    try:
        import kino_ways as KW
        items = sorted(KW.entries(person), key=lambda x: -x["t"])
    except Exception:
        return None
    now = time.time()
    P = _load().get(person) or {}
    asked = P.get("why_asked") or {}
    cand = [x for x in items if not x.get("why") and now - x["t"] < 14 * 86400 and x["topic"] not in asked]
    try:                                               # the rules that get APPLIED (cases in his casebook) first, then the ones changed
        import kino_cases as KC
        used = {c["rule"].lower() for c in (KC._load().get(person) or {}).get("cases") or []}
    except Exception:
        used = set()
    cand = [x for x in cand if x["topic"].lower() in used or x.get("prev")]
    cand.sort(key=lambda x: (x["topic"].lower() in used, bool(x.get("prev")), x["t"]), reverse=True)
    return cand[0] if cand else None


def why_line(person, ai_texts):
    x = _why_cand(person)                              # (whether he asked is noticed after each of his replies: note_said)
    if not x:
        return ""
    return ("A rule of his you follow without knowing why: \"%s\" (%s). A student asks the reason once, at a calm moment, so he can apply it "
            "to cases it does not cover - not in the middle of a trade." % (x["topic"], x["said"][:140]))
