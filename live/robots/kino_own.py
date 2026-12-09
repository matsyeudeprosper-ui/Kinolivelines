"""kino_own.py (2026-12-08, owner review: "every personal record must have explicit ownership and provenance ... privacy
enforcement must be deterministic and independent of the model's judgement").

WHOSE IS IT - decided by code, from the records themselves.

Each person leaves MARKS in their own material (what they wrote, their jobs, their account): their name, an address, a
number, the name of their shop, their street. A mark belongs to ONE person: a word several people use, or a word of the
ordinary language, is nobody's. From this the app can answer, with no model:

  owner_of(text)            -> the one person this text points at, "" if nobody, "?" if several
  foreign(text, reader)     -> the marks of OTHER people found in a text about to be put in front of `reader`
  screen(text, reader)      -> the text without the lines that carry another person's mark (-> text, dropped lines)
  cut(reply, reader)        -> a reply without the sentences that carry another person's SURE mark (-> reply, cut)
  stamp(rec, src)           -> rec with its provenance written on it (src = the person it came from, "" = his own)
  mine(rec, reader)         -> may this stored record be shown to reader? by its stamp when it has one, by its marks when not

Two strengths. SURE: an address, a phone, an account name, the name on a job, a site of theirs. LIKELY: a proper name
only they ever used. A reader's prompt loses both (he simply knows less there); a reply is cut only on SURE ones.
A mark the reader used themselves is theirs too (two people can know the same town): never screened for them.
Marks are identifiers read from the form of the text (an address, a number, a capital letter) - never its meaning.
Nothing here calls a model.

2026-12-09 (owner: "the owner must not automatically receive another member's confidential conversational information
merely because he owns Kino ... explicit, auditable admin access"): the owner's logins are screened like anyone's.
They read other people's marks only while an ADMIN PASS is open - opened by the owner himself, for a reason, for a
limited time (kino_admin_access.json) - and every read under the pass is written to kino_admin_access.log.
Config "owner_privacy" (kino_economy_config.json): "on" = as above; "shadow" = the owner still reads everything but every
line he would no longer see is counted in the log (to measure what his work loses); "admin_all" = the old behaviour.
Absent = "shadow" (measured first; to be switched "on").
"""
import io, json, os, re, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
CHATS = os.path.join(HERE, "chats")
LOG = os.path.join(HERE, "kino_own.log")
OWNERS = ("kino", "std", "expenses")
ADMIN = os.path.join(HERE, "kino_admin_access.json")
ADMIN_LOG = os.path.join(HERE, "kino_admin_access.log")
CONFIG = os.path.join(HERE, "kino_economy_config.json")
ADMIN_MAX_S = 4 * 3600
HIS = {"kino", "kinoverse", "kinoverseai", "matsy", "claude", "anthropic", "owlnest", "whatsapp", "instagram", "facebook",
       "tiktok", "google", "paypal", "telegram", "youtube", "bluesky", "gmail", "whop"}      # his own world: nobody's mark
TTL = 900
_C = {"t": 0.0, "sure": {}, "likely": {}, "own": {}, "rx_s": None, "rx_l": None}
_LK = threading.Lock()
SOURCES = None                     # tests: () -> {person: {"text": str, "names": [..], "ai": str}}

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?<!\d)(?:\+?\d[\s.\-]?){9,14}(?!\d)")
_SITE = re.compile(r"\b([a-z0-9][a-z0-9-]{2,})\.kinoverseai\.com", re.I)
_CAP = re.compile(r"(?<![\w'’-])[A-ZÀ-ÖØ-Þ][\w’'-]{3,}")
_WORD = re.compile(r"[\w’'-]{4,}")


def _log(s):
    try:
        with io.open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), s))
    except Exception:
        pass


def person(uid):
    try:
        return __import__("kino_promises").person_of(uid) or uid
    except Exception:
        return uid


def _j(p, d):
    try:
        return json.load(io.open(p, encoding="utf-8"))
    except Exception:
        return d


def _sources():
    """each person's OWN material, read from the stores: what they wrote in their conversations, their jobs, their account"""
    if SOURCES:
        return SOURCES()
    S = {}

    def s(u):
        return S.setdefault(person(u), {"text": [], "names": [], "ai": []})
    try:
        for f in os.listdir(CHATS):
            if not f.endswith(".json"):
                continue
            c = _j(os.path.join(CHATS, f), {})
            u = c.get("uid") or f.rsplit("_", 1)[0]
            for m in c.get("msgs") or []:
                (s(u)["text"] if m.get("role") == "user" else s(u)["ai"]).append(str(m.get("text") or ""))
    except Exception:
        pass
    for m in _j(os.path.join(HERE, "kino_missions.json"), {}).get("missions") or []:
        if m.get("uid"):
            s(m["uid"])["text"] += [str(m.get(k) or "") for k in ("what", "title", "objective")]
            s(m["uid"])["names"].append(str(m.get("name") or ""))
            s(m["uid"])["ai"] += [str(x.get("text") or "") for x in m.get("log") or []]
    for u, L in (_j(os.path.join(HERE, "kino_creator_briefs.json"), {}) or {}).items():
        s(u)["text"] += [str(x.get("about") or "") + " " + str(x.get("text") or "") for x in L if isinstance(x, dict)]
    for x in _j(os.path.join(os.path.dirname(HERE), "owl_nest_users.json"), []) or []:
        if isinstance(x, dict) and x.get("id"):
            s(x["id"])["names"] += [str(x.get(k) or "") for k in ("name", "alias", "login", "id", "telegram")]
    return {p: {"text": "\n".join(v["text"]), "names": v["names"], "ai": "\n".join(v["ai"])} for p, v in S.items()}


def build(force=False):
    """the marks, from memory. A turn never waits for them: when they are old they are read again BEHIND, and the turn uses
    the ones it has (a person's very first words are covered by `allow`: what is said in a conversation is its own)."""
    if not force and _C["t"]:
        if time.time() - _C["t"] >= TTL and not _C.get("busy"):
            _C["busy"] = True
            threading.Thread(target=_behind, daemon=True).start()
        return _C
    return _rebuild()


def _behind():
    try:
        _rebuild()
    except Exception as e:
        _log("rebuild failed: %r" % e)
    finally:
        _C["busy"] = False


def _rebuild():
    with _LK:
        S = _sources()
        mem = {p: v for p, v in S.items() if p not in OWNERS}
        low_all, cap_by = set(), {}
        for p, v in S.items():
            both = v["text"] + "\n" + v["ai"]
            low_all |= {w for w in _WORD.findall(_SITE.sub(" ", _EMAIL.sub(" ", both))) if w[:1].islower()}
            for w in set(_CAP.findall(v["text"] if p in mem else both)):
                cap_by.setdefault(w, set()).add(p)
        sure, likely, own = {}, {}, {}
        for p, v in mem.items():
            t = v["text"]
            own[p] = (t + "\n" + " ".join(v["names"])).lower()
            for e in _EMAIL.findall(t):
                sure.setdefault(e.lower().rstrip(".-"), set()).add(p)
            for n in _PHONE.findall(t):
                d = re.sub(r"\D", "", n)
                if len(d) >= 9:
                    sure.setdefault(d[-9:], set()).add(p)
            for n in v["names"]:
                n = n.strip().lower()
                if len(n) >= 4 and n not in HIS:
                    sure.setdefault(n, set()).add(p)
            for h in _SITE.findall(t + "\n" + v["ai"]):
                if h.lower() not in HIS and h.lower() not in ("www", "chat", "app"):
                    sure.setdefault(h.lower() + ".kinoverseai.com", set()).add(p)
        for w, P in cap_by.items():
            P = P - set(OWNERS)
            if len(P) == 1 and len(cap_by[w]) == 1 and w.lower() not in low_all and w.lower() not in HIS:
                likely[w] = next(iter(P))
        sure = {k: next(iter(v)) for k, v in sure.items() if len(v) == 1}      # a mark two people share is nobody's
        alt = lambda ks: re.compile("|".join(re.escape(k) for k in sorted(ks, key=len, reverse=True))) if ks else None
        _C.update(t=time.time(), sure=sure, likely=likely, own=own,
                  rx_s=alt([k for k in sure if not k.isdigit()]), rx_l=alt(likely))
        return _C


def owner_mode():
    try:
        v = str(_j(CONFIG, {}).get("owner_privacy") or "shadow")
    except Exception:
        v = "shadow"
    return v if v in ("on", "shadow", "admin_all") else "shadow"


def _alog(line):
    try:
        with io.open(ADMIN_LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S", time.gmtime()), str(line)[:400]))
    except Exception:
        pass


def admin_pass(now=None):
    """the open admin pass {"until", "why", "by", "t"} or None"""
    d = _j(ADMIN, {}) or {}
    return d if float(d.get("until") or 0) > (now or time.time()) else None


def admin_open(by, minutes, why, now=None):
    """the OWNER opens a pass himself (from his own login or the server console): limited, with a reason, logged"""
    now = now or time.time()
    if by not in OWNERS:
        _alog("REFUSED open by=%s" % by)
        return {"err": "owner only"}
    why = str(why or "").strip()
    if len(why) < 4:
        return {"err": "a reason is required"}
    sec = max(60, min(ADMIN_MAX_S, int(float(minutes or 0) * 60)))
    d = {"t": now, "until": now + sec, "why": why[:200], "by": by}
    tmp = ADMIN + ".tmp"
    with io.open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, ADMIN)
    _alog("OPEN by=%s minutes=%d why=%s" % (by, sec // 60, why[:200]))
    return d


def admin_close(by):
    try:
        os.remove(ADMIN)
    except Exception:
        pass
    _alog("CLOSE by=%s" % by)
    return {"ok": True}


def admin_reads(reader, where="", n=0):
    """may this reader see what other people's marks point to? members: never. the owner: only under an open pass
    (or in "admin_all" mode / while the change is measured in "shadow"). Each read that relies on it is logged."""
    if reader not in OWNERS:
        return False
    m = owner_mode()
    if m == "admin_all":
        return True
    p = admin_pass()
    if p:
        if n:
            _alog("READ reader=%s where=%s items=%d why=%s" % (reader, where, n, p.get("why", "")[:80]))
        return True
    if m == "shadow":
        if n:
            _alog("WOULD reader=%s where=%s items=%d" % (reader, where, n))
        return True
    return False


def _hits(text, reader=None, allow="", as_member=False):
    """-> [(mark, whose, "sure" | "likely")] of other people's marks in text"""
    C, text = build(), str(text or "")
    if not text or (reader in OWNERS and not as_member):
        return []
    me = person(reader) if reader else None
    mine_low = (C["own"].get(me, "") if me else "") + "\n" + str(allow or "").lower()   # allow: already said in this very place
    out, low = [], text.lower()
    if C["rx_s"]:
        for m in set(C["rx_s"].findall(low)):
            if C["sure"][m] != me and m not in mine_low and re.search(r"(?<![\w])" + re.escape(m) + r"(?![\w])", low):
                out.append((m, C["sure"][m], "sure"))
    digits = re.sub(r"\D", "", " ".join(_PHONE.findall(text)))
    for k, p in C["sure"].items():
        if k.isdigit() and p != me and k in digits and k not in re.sub(r"\D", "", mine_low):
            out.append((k, p, "sure"))
    if C["rx_l"]:
        for m in set(C["rx_l"].findall(text)):
            if C["likely"][m] != me and m.lower() not in mine_low and re.search(r"(?<![\w])" + re.escape(m) + r"(?![\w])", text):
                out.append((m, C["likely"][m], "likely"))
    return out


def foreign(text, reader=None):
    return _hits(text, reader)


def owner_of(text):
    P = {p for _, p, _ in _hits(text, None)}
    return "" if not P else (next(iter(P)) if len(P) == 1 else "?")


def screen(text, reader, where="", allow="", likely=True):
    """the text without the lines that carry another person's mark. allow = what was already said in this very conversation
    (nothing in it is new to the reader). likely=False: only SURE marks remove a line; LIKELY ones are counted in the log
    (shadow: measured before it is trusted to remove anything)."""
    text = str(text or "")
    if not text:
        return text, 0
    own = reader in OWNERS
    H = _hits(text, reader, allow, as_member=True)
    if not H:
        return text, 0
    if own and admin_reads(reader, "screen " + where, len(H)):
        return text, 0
    keep, n, sh = [], 0, 0
    for ln in text.split("\n"):
        h = _hits(ln, reader, allow, as_member=True) if ln.strip() else []
        if any(k == "sure" for _, _, k in h) or (likely and h):
            n += 1
        else:
            sh += 1 if h else 0
            keep.append(ln)
    if n or sh:
        _log("SCREEN %s reader=%s lines=%d shadow_likely=%d" % (where, reader, n, sh))
    return "\n".join(keep), n


_SENT = re.compile(r"(?<=[.!?…])\s+|\n+")


def cut(reply, reader, where="", allow=""):
    """a reply without the sentences that carry another person's SURE mark"""
    reply = str(reply or "")
    if not reply:
        return reply, 0
    _sh = [h for h in _hits(reply, reader, allow, as_member=True) if h[2] == "sure"]
    if not _sh or (reader in OWNERS and admin_reads(reader, "cut " + where, len(_sh))):
        return reply, 0
    parts, n, out = _SENT.split(reply), 0, reply
    for s_ in parts:
        if s_ and any(k == "sure" for _, _, k in _hits(s_, reader, allow, as_member=True)):
            out = out.replace(s_, "", 1)
            n += 1
    if n:
        _log("CUT %s reader=%s sentences=%d" % (where, reader, n))
    return re.sub(r"[ \t]{2,}", " ", re.sub(r"\n{3,}", "\n\n", out)).strip(), n


def stamp(rec, src=None, by=""):
    """provenance on a record he keeps: src = the person it came from ("" = from his own life, nobody's), by = the engine"""
    if isinstance(rec, dict):
        rec["src"] = person(src) if src else ""
        if by:
            rec["by"] = by
    return rec


def stamp_marks(rec, by="", src=None):
    """provenance when the engine does not know the source itself: read from the record's own SURE marks.
    src given (the engine knows) wins. "" = nobody's, a person = theirs, "?" = several people's: shown to no member."""
    if isinstance(rec, dict):
        if src:
            rec["src"] = person(src)
        else:
            try:
                P = {p for _, p, kd in _hits(json.dumps(rec, ensure_ascii=False)) if kd == "sure"}
                rec["src"] = "" if not P else (next(iter(P)) if len(P) == 1 else "?")
            except Exception:
                rec["src"] = "?"                   # could not be read: closed, not open
        if by:
            rec["by"] = by
    return rec


def mine(rec, reader):
    """may this stored record be put in front of reader? with a stamp: its source only (or nobody's); without: its marks.
    The owner: his own records, nobody's records, and others' only under an admin pass (12-09)."""
    text = rec if isinstance(rec, str) else json.dumps(rec, ensure_ascii=False)
    if isinstance(rec, dict) and rec.get("src"):
        ok = bool(reader) and rec["src"] == person(reader)
    else:
        ok = not _hits(text, reader, as_member=True)
    return ok or (reader in OWNERS and admin_reads(reader, "record", 1))


def test():
    global SOURCES
    keep, ok = SOURCES, []
    SOURCES = lambda: {
        "a1": {"text": "Bonjour, mon salon Zorvelle est à Quimbaya, appelle le 06 11 22 33 44 ou zed@zorvelle.fr. Paris me manque.",
               "names": ["Alba Zed"], "ai": "ton site zorvelle.kinoverseai.com est en ligne"},
        "b2": {"text": "Hello, I sell toys in Bryndale. Paris is far. my number 0799887766", "names": ["Bob Thandrik"], "ai": ""},
        "kino": {"text": "Zut alors", "names": ["Matsy"], "ai": "bonjour salon paris"}}
    try:
        build(True)
        t = "He thought about Zorvelle in Quimbaya.\nA calm line about patience.\nCall 0611223344 now. Paris is nice."
        ok.append(owner_of(t) == "a1")
        ok.append(screen(t, "b2")[0] == "A calm line about patience.\nCall 0611223344 now. Paris is nice."[:27] + "")
        ok.append(screen(t, "a1") == (t, 0))
        ok.append(screen(t, "kino") == (t, 0))
        ok.append(owner_of("Paris and patience, bonjour") == "")
        ok.append(owner_of("Zorvelle and Bryndale") == "?")
        r, n = cut("I know a salon. Write to zed@zorvelle.fr today! And breathe.", "b2")
        ok.append(n == 1 and "zorvelle" not in r and "breathe" in r)
        ok.append(cut("Alba Zed is great. You too.", "b2")[1] == 1 and cut("Zorvelle is a nice word.", "b2")[1] == 0)
        ok.append(mine({"text": "x", "src": "a1"}, "a1") and not mine({"text": "x", "src": "a1"}, "b2") and not mine({"text": "x", "src": "a1"}, None))
        ok.append(mine({"text": "patience"}, "b2") and not mine({"text": "Quimbaya"}, "b2") and mine({"text": "Quimbaya"}, "a1"))
        ok.append(screen(t, "b2", allow="we spoke of Zorvelle, Quimbaya and 0611223344") == (t, 0))
        ok.append(screen("Zorvelle is a word.\nzed@zorvelle.fr", "b2", likely=False) == ("Zorvelle is a word.", 1))
        ok.append(stamp_marks({"x": "write zed@zorvelle.fr"})["src"] == "a1" and stamp_marks({"x": "calm"})["src"] == ""
                  and stamp_marks({"x": "zed@zorvelle.fr and Bob Thandrik"})["src"] == "?" and not mine({"src": "?"}, "a1"))
        ok.append(stamp({}, "a1", "dream") == {"src": "a1", "by": "dream"} and stamp({}) == {"src": ""})
    finally:
        SOURCES = keep
        _C["t"] = 0.0
    print("kino_own: %d ok, %d fail %s" % (sum(ok), len(ok) - sum(ok), [i for i, x in enumerate(ok) if not x]))
    return all(ok)


if not os.environ.get("KINO_OWN_COLD"):          # read once when the program starts, not on somebody's first message
    threading.Thread(target=_behind, daemon=True).start()


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["test"]:
        raise SystemExit(0 if test() else 1)
    if sys.argv[1:2] == ["admin"]:             # 12-09: python kino_own.py admin open <minutes> <reason...> | close | status
        a = sys.argv[2:]
        if a[:1] == ["open"] and len(a) >= 3:
            print(admin_open("kino", a[1], " ".join(a[2:])))
        elif a[:1] == ["close"]:
            print(admin_close("kino"))
        else:
            print("mode=%s pass=%s" % (owner_mode(), admin_pass()))
        raise SystemExit(0)
    C = build(True)
    print("people %d | sure marks %d | likely marks %d" % (len(C["own"]), len(C["sure"]), len(C["likely"])))
