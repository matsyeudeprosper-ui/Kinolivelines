"""kino_commit.py (2026-10-23, Kino architecture review, engine 1): the commitment ledger.

Owner's own log that day: "j'ai dit deux fois que je lançais alors que rien ne partait." Kino says "je lance / je regarde /
je reviens dans 10 min" and it only happens when a regex catches it or the model sets the right JSON field. Nothing owned
the promise. Here one thing does:

  harvest   every message Kino sends is read for commitments - first the structured fields (act, build, show, work),
            then the text itself (a small model lists what Kino committed to do, the member's language, with a deadline)
  ledger    robots/kino_commitments.json: what, kind, due, status open -> kept | broken, how it was verified
  keep      test -> the test is started if it is not; build -> the builder runs; check/tell/other -> the chat's "work"
            tray (the promise watcher brings the event "YOUR PROMISE" at the due time)
  verify    at the due time the ledger looks for evidence (a test queued, a build made, the promise event answered);
            none = BROKEN, and Kino gets the event to say so in one honest line
  prompt    "YOUR OPEN COMMITMENTS" + kept/broken counts of the week, read every turn (robot_chat.prompt)

The number that matters for trust is broken / (kept + broken); it is in the prompt and in stats().
"""
import io, json, os, re, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
LEDGER = os.path.join(HERE, "kino_commitments.json")
_LOCK = __import__("kino_state").xlock("kino_commit")
KINDS = ("test", "build", "show", "check", "tell", "other")
DEFAULT_MIN = {"test": 3, "build": 10, "show": 2, "check": 10, "tell": 1440, "other": 30}

EXTRACT_SYSTEM = """You read ONE message that Kino (an AI friend who does real work for people - trading robots, sites, documents, searches, anything) just sent.
List what Kino COMMITS TO DO himself after this message - firm, first person: "je lance le test", "je regarde et je te dis",
"je te prépare un robot", "je reviens dans 10 min", "je te dis quand le test tombe".
NOT: conditionals ("si tu veux je..."), questions, offers, things already done in this message, the member's actions, generic
"on verra", and paid work that starts ONCE THEY PAY ("I do it all once it's paid", a quote with a payment button) - that is an
offer until paid, not a promise for now (12/11: a quoted website was marked broken 13 min later). Nothing firm = empty list.
kind: test = start a TRADING ROBOT test (only when a trading robot is what is being talked about; a code like "T3" may be a
flat, a room, a level - never guess a test from it) | build = build or change a TRADING ROBOT only (never a website, a text, a domain) | show = put something on a chart | check = look into
something and come back | tell = tell them when something happens later | other.
A subject simply left for another time ("on en parle demain", "le T3 c'est au réveil", "we pick this up tomorrow") is NOT
something Kino commits to DO - no item.
minutes = when it must be kept: as Kino said (a vague later time like "au réveil", "demain", "tonight" = the real hours until
then, never the short default); else test 3, build 10, show 2, check 10, tell 1440, other 30.
what: in the member's language, at most 12 words, the thing itself ("lancer le test du robot Nasdaq").
asked = true only if the member asked for this work or it answers a need they raised; false if it is Kino's own idea, curiosity
or side interest (2026-12-05: Kino's own "I want to see if the gold spread widens" became a job pushed to a member who never asked).
SEPARATELY, "standing": a lasting promise about HOW HE WILL BEHAVE with this person from now on, in any language ("from now
on I only give you numbers I measured", "je ne te relance plus le soir", "nunca más te doy un precio sin comprobarlo") - the
sentence as he wrote it. Not a one-off task (that is an item), not an offer, not a wish. None = empty list.
Reply with JSON only: {"items": [{"what": "...", "kind": "...", "minutes": n, "asked": true}], "standing": ["..."]}"""


def _load():
    try:
        return json.load(open(LEDGER, encoding="utf-8"))
    except Exception:
        return {"items": [], "n": 0}


def _save(d):
    tmp = LEDGER + ".%d.tmp" % threading.get_ident()
    io.open(tmp, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False, indent=1))
    for i in range(40):
        try:
            os.replace(tmp, LEDGER)
            return
        except PermissionError:
            time.sleep(0.05)
    os.replace(tmp, LEDGER)


def _mut(fn):
    with _LOCK:
        d = _load()
        out = fn(d)
        d["items"] = d["items"][-400:]
        _save(d)
        return out


def _same(a, b):
    """the same thing said again, in any words or language - by meaning (kino_recall.same), never by shared words"""
    try:
        return __import__("kino_recall").same(a, b)
    except Exception:
        return False


def add(uid, cid, items, src="text", said=""):
    """items: [{what, kind, minutes}] -> the ids added (an open commitment saying the same thing in this chat is not doubled)"""
    now = time.time()

    def f(d):
        ids = []
        for it in items or []:
            kind = it.get("kind") if it.get("kind") in KINDS else "other"
            what = str(it.get("what") or "").strip()[:120]
            if not what:
                continue
            if any(x["cid"] == cid and x["status"] == "open" and (x["what"] == what or _same(x["what"], what)) for x in d["items"]):
                continue
            try:
                mins = max(1, min(2880, int(it.get("minutes") or DEFAULT_MIN[kind])))
            except Exception:
                mins = DEFAULT_MIN[kind]
            d["n"] = int(d.get("n") or 0) + 1
            x = {"id": "c%d" % d["n"], "uid": uid, "cid": cid, "t": now, "what": what, "kind": kind, "due": now + 60 * mins, "status": "open",
                 "src": src, "said": str(said or "")[:160], "tries": 0}
            d["items"].append(x)
            ids.append(x["id"])
        return ids
    return _mut(f)


def resolve(cid, what_or_id, status, how=""):
    """close the open commitment of this chat named by id or by its words -> the item or None"""
    def f(d):
        for x in reversed(d["items"]):
            if x["cid"] == cid and x["status"] == "open" and (x["id"] == what_or_id or x["what"] == what_or_id or _same(x["what"], what_or_id)):
                x.update(status=status, done_t=time.time(), how=str(how or "")[:160])
                return x
        return None
    return _mut(f)


def resolve_ids(cid, ids, how="said kept"):
    """the reply said "kept": [ids] - taken at his word for check / tell / other; a test or a build is kept by EVIDENCE only
    (2026-10-23 watch: he said kept twice while the test waited for the member's votes)"""
    O = {x["id"]: x for x in open_for(None, cid)}
    for i in ids or []:
        x = O.get(str(i))
        if x and x["kind"] in ("test", "build"):
            continue
        resolve(cid, str(i), "kept", how)


def job_outcome(mid, status, how=""):
    """2026-12-06 (agency audit): a promise that became a job was parked as "blocked" for good - even when the job delivered,
    the ledger never knew, so "kept" read 0 for a month. Now the job's real end decides: a job closed DONE with its report in
    the member's chat (checked by the caller) -> kept, with that evidence; a job cancelled or stuck -> the promise was not kept."""
    if status not in ("kept", "broken", "released"):
        return 0
    def f(d):
        n = 0
        for x in d["items"]:
            if x["status"] == "blocked" and str(x.get("how") or "").endswith(" job %s" % mid):
                x.update(status=status, done_t=time.time(), how=("job %s: %s" % (mid, how))[:160])
                n += 1
        return n
    return _mut(f)


def open_for(uid=None, cid=None):
    return [x for x in _load()["items"] if x["status"] == "open" and (uid is None or x["uid"] == uid) and (cid is None or x["cid"] == cid)]


def stats(uid=None, days=7):
    t0 = time.time() - days * 86400
    X = [x for x in _load()["items"] if (uid is None or x["uid"] == uid) and x["t"] >= t0]
    k = sum(1 for x in X if x["status"] == "kept")
    b = sum(1 for x in X if x["status"] in ("broken", "lapsed"))      # a promise let slip is not kept
    return {"kept": k, "broken": b, "open": sum(1 for x in X if x["status"] == "open"), "blocked": sum(1 for x in X if x["status"] == "blocked"),
            "rate": (b / (k + b)) if (k + b) else None}


def _ago(sec, lang):
    m = int(sec / 60)
    if m < 1:
        return "à l'instant" if lang == "fr" else "just now"
    if m < 60:
        return ("il y a %d min" if lang == "fr" else "%d min ago") % m
    return ("il y a %d h" if lang == "fr" else "%d h ago") % (m // 60)


def block(uid, cid, lang="fr"):
    """the prompt block: what he still owes this member, and his week"""
    now = time.time()
    O = [x for x in open_for(uid) if now - x["t"] < 3 * 86400]
    s = stats(uid, 7)
    L = []
    if O:
        L.append("YOUR OPEN COMMITMENTS (you said it - it happens, or you say honestly that it did not; the system starts tests and "
                 "builds for you and brings the others back at their time; set \"kept\": [ids] when THIS message keeps one):")
        for x in O[-6:]:
            L.append("  [%s] %s - said %s%s - %s" % (x["id"], x["what"], _ago(now - x["t"], lang), "" if x["cid"] == cid else " (another conversation)",
                                                    ("due in %d min" % max(0, (x["due"] - now) / 60)) if x["due"] > now else "OVERDUE"))
    if s["kept"] or s["broken"]:
        L.append("YOUR WORD THIS WEEK: %d commitments kept, %d broken%s. A broken one is the worst thing for trust: when it happens, say it "
                 "in one plain line, no excuse, and do the thing or say what you do instead." % (
                     s["kept"], s["broken"], (" (%.0f%% broken)" % (100 * s["rate"])) if s["rate"] is not None else ""))
    return "\n".join(L)


def from_fields(q, pa):
    """the structured fields of a reply as commitments (free, no model)"""
    q, pa = q or {}, pa or {}
    out = []
    if q.get("act") == "test":
        out.append({"what": "lancer le test du robot", "kind": "test", "minutes": 3})
    if q.get("build"):
        out.append({"what": "construire / modifier le robot", "kind": "build", "minutes": 10})
    w = pa.get("work") or q.get("work")
    if isinstance(w, dict) and w.get("what"):
        try:
            mins = max(2, min(1440, int(w.get("in") or 600) // 60))
        except Exception:
            mins = 10
        out.append({"what": str(w["what"])[:120], "kind": "check", "minutes": mins, "_work": True})
    return out


_LASTX = {}


def extract_text(say, W, log=None, their=""):
    """the small model lists the commitments of the text -> [{what, kind, minutes}] (never raises)"""
    return extract_read(say, W, log, their)["items"]


def extract_read(say, W, log=None, their=""):
    """ONE reading of a message he sent -> {"items": his commitments, "standing": lasting promises about how he will behave}
    (2026-12-08: the standing promises were found by a French/English phrase list in kino_promises - the same reading names
    them now, in any language). Never raises."""
    R = {"items": [], "standing": []}
    try:
        say = str(say or "").strip()
        # 2026-11-22 (owner: "no word matching or regex - multi-language users"): the reader decides, in any language; a gate of
        # French/English verbs kept every Spanish or Romanian promise out. Rate: once per 45 s per text start (cost)
        if len(say) < 20 or time.time() - _LASTX.get(say[:60], 0) < 45:
            return R
        _LASTX[say[:60]] = time.time()
        _th = ("WHAT THE MEMBER WROTE JUST BEFORE:\n<<<\n%s\n>>>\n" % str(their)[:800]) if their else ""
        j = W.ask_json(EXTRACT_SYSTEM, _th + "KINO'S MESSAGE:\n<<<\n%s\n>>>\nJSON only." % say[:1500], models=("haiku", "sonnet"), timeout=60, log=log, warm=False)
        items = (j or {}).get("items") if isinstance(j, dict) else None
        out = []
        for it in items or []:
            if isinstance(it, dict) and str(it.get("what") or "").strip():
                try:
                    _mn = float(it.get("minutes"))
                except Exception:
                    _mn = 0
                if _mn >= 120 and it.get("kind") in ("test", "build", "show"):
                    continue                              # "demain je lance" is not for the next 3 minutes
                out.append({"what": str(it["what"]).strip()[:120], "kind": it.get("kind") if it.get("kind") in KINDS else "other",
                            "minutes": it.get("minutes"), "asked": it.get("asked") is not False})
        R["items"] = out[:4]
        R["standing"] = [" ".join(str(x).split())[:200] for x in ((j or {}).get("standing") or []) if str(x or "").strip()][:3] \
            if isinstance(j, dict) else []
        return R
    except Exception:
        return R


def harvest(uid, cid, say, q, pa, W, H, log=None):
    """one sent message -> ledger (+ keeps what can be kept right away). H = server hooks: chat(cid), act_test(cid, uid),
    build(cid, uid), work_add(cid, what, minutes), show_done(cid)"""
    try:
        if pa and pa.get("kept"):
            resolve_ids(cid, pa["kept"] if isinstance(pa["kept"], list) else [pa["kept"]])
        F = from_fields(q, pa)
        ids = add(uid, cid, [x for x in F if not x.get("_work")], "field", say)
        for x in F:                                       # a "work" field already feeds the promise watcher: only the ledger entry
            if x.get("_work"):
                add(uid, cid, [x], "field", say)
        try:
            _their = next((str(m.get("text") or "") for m in reversed((H["chat"](cid) or {}).get("msgs") or [])
                           if m.get("role") == "user"), "")
        except Exception:
            _their = ""
        _rd = extract_read(say, W, log, their=_their)
        T = _rd["items"]
        if _rd["standing"]:                               # a promise about how he will be, kept on the person's record
            try:
                import kino_promises as _KPs
                _KPs.note_standing(_KPs.person_of(uid), _rd["standing"])
            except Exception:
                pass
        _own = {t["what"] for t in T if not t.get("asked", True)}
        T = [t for t in T if not any(_same(t["what"], f["what"]) or (t["kind"] == f["kind"] and t["kind"] in ("test", "build")) for f in F)]
        try:                                              # 2026-10-24 13:16: a promise about the GOLD rebound launched the chat's BITCOIN test
            _c0 = H["chat"](cid) or {}
            _mk = str(((_c0.get("robot") or {}).get("market") or "BTCUSD")).upper()
            _other = {"XAUUSD": r"\b(or|gold|xau)\b", "BTCUSD": r"\b(bitcoin|btc)\b", "USTEC": r"\b(nasdaq|ustec)\b", "EURUSD": r"\b(euro|eurusd|eur)\b", "USOIL": r"\b(pétrole|oil)\b"}
            for t in T:
                if t["kind"] in ("test", "tell"):
                    names = [k for k, rx in _other.items() if re.search(rx, str(t["what"]), re.I)]
                    if names and _mk not in names:
                        t["kind"] = "check"               # work on another market: the tray, not this robot's test
        except Exception:
            pass
        new = add(uid, cid, T, "text", say)
        c = H["chat"](cid) or {}
        for x in [x for x in open_for(uid, cid) if x["id"] in new]:
            try:
                if x["kind"] == "test":
                    if not _test_evidence(c, x["t"]):
                        if H["act_test"](cid, uid) == "blocked":      # waits for THEIR votes on the moments: closed, not retried
                            resolve(cid, x["id"], "blocked", "waits for their votes on the moments")
                        else:
                            _bump(x["id"])
                elif x["kind"] == "build":
                    if not c.get("robot") or _awaits_payment(c, x["t"]):   # 12/11: a website promise woke the robot builder
                        resolve(cid, x["id"], "blocked", "not a robot build, or waits for their payment")
                        continue
                    H["build"](cid, uid)
                    _bump(x["id"])
                elif x["kind"] == "show":
                    H["show"](cid, uid)
                elif x["kind"] == "tell":
                    pass                                  # "je te dis quand le test tombe": the result event does it - never a tray item ("dans 1426 min")
                else:                                     # check / other: the promise watcher brings it back at its time
                    H["work_add"](cid, x["what"], max(2, int((x["due"] - x["t"]) / 60)))
                    # 2026-11-13 (watch: a member "can you deal with it" -> "I'll handle it" / "I'm finding a shop near Viry" and
                    # nothing ran for 2 h): in a Kino Chat client's chat a promise of work IS a job - with its card, in the
                    # missions lane (look-alike promises merge into the open job)
                    # 2026-12-05 (owner: "a mission only if the person asks"): Kino's own idea stays his promise, never their job
                    if c.get("app") == "kinochat" and uid != "kino" and x["what"] not in _own:
                        try:
                            import kino_missions as KMc
                            # 13/11 (watch): a 2nd job for the same toys ("check what Easy Cash buys") -> two reports in one
                            # minute. A chat with an open job: the promise joins it (and wakes it) instead of opening another.
                            # 15/11 (owner's panel): the restaurant promise joined the Airbnb job (any open job was
                            # taken) - it joins only the job it is really about
                            try:                       # 2026-12-09 (review #6): a promised document becomes a document job, not a desk mission
                                import kino_docjob as _KDJ
                                _dj = _KDJ.consider(uid, cid, x["what"], lang=str(c.get("lang") or "fr"))
                                if _dj and _dj.get("jid"):
                                    resolve(cid, x["id"], "blocked", "became document job %s" % _dj["jid"])
                                    continue
                            except Exception:
                                pass
                            _jm = KMc.which_job(uid, cid, x["what"])
                            if _jm:
                                KMc.update(_jm, note="also promised in the chat: %s" % x["what"][:200])
                                KMc.wake(_jm)
                                KMc.promised_by(_jm, x["due"])
                                resolve(cid, x["id"], "blocked", "joined job %s" % _jm)
                                continue
                            # 2026-12-09 (review #3): a promise becomes a job only through the capacity door (admit: sized,
                            # its due as the deadline, room held BEFORE it is opened). Refused / pending -> his journal has the
                            # counter-offer or "confirm the time shortly"; the word stays open (owed) - never a silent job.
                            _ad = KMc.admit(uid, cid, x["what"], name=str(c.get("name") or uid), lang=str(c.get("lang") or "fr"),
                                            judge=lambda _u, _c, _t: None, goodwill=lambda _u: (True, ""), deadline=float(x["due"]))
                            _mid = _ad.get("mid") if _ad.get("ok") else None
                            if _mid:
                                KMc.promised_by(_mid, x["due"])
                                resolve(cid, x["id"], "blocked", "became job %s" % _mid)
                            elif not _ad.get("pending"):       # pending: link_words reads it again once the time is confirmed
                                _mut(lambda d, i=x["id"], w=str(_ad.get("why"))[:160]: [
                                    y.update(link="refused", link_why=w) for y in d["items"] if y["id"] == i])
                        except Exception:
                            pass
            except Exception:
                pass
        return ids + new
    except Exception:
        return []


def _bump(cid_id):
    def f(d):
        for x in d["items"]:
            if x["id"] == cid_id:
                x["tries"] = int(x.get("tries") or 0) + 1
    _mut(f)


def _test_evidence(c, since):
    t = (c or {}).get("test") or {}
    if t.get("state") not in ("queued", "running", "done"):
        return False
    at = t.get("at")                                      # "2026-10-23T14:48:07Z" (chat_test) - an old test is no evidence
    try:
        if isinstance(at, (int, float)):
            return float(at) >= since - 30
        import calendar
        return calendar.timegm(time.strptime(str(at)[:19], "%Y-%m-%dT%H:%M:%S")) >= since - 30
    except Exception:
        return False


def _awaits_payment(c, since):
    """a payment card of this chat, still waiting, posted around or after the promise"""
    for m in reversed((c or {}).get("msgs") or []):
        if m.get("role") == "pay" and float(m.get("t") or 0) >= since - 600 and                 str((m.get("pay") or {}).get("status") or "waiting") in ("waiting", "trust", "owed"):
            return True
    return False


def _build_evidence(c, since):
    for m in reversed((c or {}).get("msgs") or []):
        if float(m.get("t") or 0) < since - 5:
            break
        if m.get("role") == "ai" and (m.get("made") or m.get("rev")):
            return True
    return False


LAPSE_H = 24          # a small promise ("I'll look and tell you") a full day past its time, never kept: it lapsed
LAPSED_SHOWN_H = 48   # ...and it stays in his mind for two days as something he let slip, then it is gone


def lapse():
    """2026-11-20 (v4 step 3, watch: promises from 11-12 still 'owed' on 11-20): a person does not carry 'I'll check and tell
    you' for a week. A day past its time and never kept, it LAPSED - honest (it counts against his word), remembered for two
    days as something he let slip (so he can own it once, or let it go), then gone. Tests and builds keep their own checks."""
    now = time.time()

    def f(d):
        n = 0
        for x in d["items"]:
            if x["status"] == "open" and x["kind"] in ("check", "other", "show", "tell") and now > float(x["due"]) + LAPSE_H * 3600:
                old = now - float(x["t"]) > 7 * 86400        # a week on, a person has simply forgotten it
                x.update(status="lapsed", done_t=now, how="forgotten" if old else "never kept, a day past its time")
                n += 1
        return n
    return _mut(f)


def lapsed_for(uid=None, cid=None):
    now = time.time()
    return [x for x in _load()["items"] if x["status"] == "lapsed" and x.get("how") != "forgotten" and now - float(x.get("done_t") or 0) < LAPSED_SHOWN_H * 3600
            and (uid is None or x["uid"] == uid) and (cid is None or x["cid"] == cid)]


WORK_JUDGE = """You read ONE promise that Kino (an AI friend who also does real work for people) made in a chat, and the message it
came from. Is it REAL WORK he owes this person - something to produce, change, find, send, publish or check in the world for
them (a page to put online, a design, a search, a message to a business, a document)? Or is it conversational - a joke, a
playful tease, a feeling, a promise about the conversation itself ("tonight you get the original bubble" said in fun, "I'll
tell you more later")? A promise to TELL them when some work of his for them is done ("I'll tell you when your logo is online",
"I'll let you know once the prices are up") IS real work: that work is what is owed. A promise to tell them about something
outside his own work (someone else's answer, a market move, a delivery by others, a trading-robot test result - that has its
own check) is not. Any language.
JSON only: {"work": true or false, "why": "few words"}"""
LINK_AFTER_S = 90                # the reply's own path (harvest) turns a promise into a job first; only what it left is read
LINK_RETRY_S = 1800              # the reading failed: tried again after this, 3 times at most
_LINK = {"busy": False}


def _klog(line):
    try:
        with io.open(os.path.join(HERE, "kino_commit.log"), "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), str(line)[:500]))
    except Exception:
        pass


def link_words(now=None, ask=None, admit=None, limit=2):
    """2026-12-09 (owner: spoken work promises had no executor - "mettre les nouveaux prix en ligne" sat open with no lane to
    do it): an open word promise ("check" / "other") the reply's own path left is READ once by meaning (one cheap call):
      - real work for this person -> it becomes (or joins) a mission through kino_missions.admit, with its "due" as the
        deadline - the same sizing, reservation and fit check as any job; the missions lane does it, and the job's close
        settles the promise (job_outcome). A job that does not fit: admit tells him the counter-offer, the word stays open.
      - conversational (a joke, a tease) -> closed "released", "not a work promise", with a log line - never a work item.
    The owner's own chat (uid "kino") is left as it is. -> [(id, outcome)]"""
    now = now or time.time()
    if ask is None:
        import robot_warm as W
        ask = lambda s, u: W.ask_json(s, u, models=("haiku",), timeout=40, log=os.path.join(HERE, "kino_commit.log"), warm=False)
    todo = []

    def pick(d):
        for x in d["items"]:
            if len(todo) >= limit:
                break
            # 2026-12-10 (eval: broken promises 6 vs 0; live: 5 "I'll tell you when your logo is online" lapsed as broken in a
            # week while the job did the work): a "tell" word is read too - when it is about his own work it joins that job
            if x["status"] != "open" or x["kind"] not in ("check", "other", "tell") or x.get("uid") in (None, "", "kino"):
                continue
            if x.get("link") or now - float(x["t"]) < LINK_AFTER_S or int(x.get("link_tries") or 0) >= 3 \
                    or now - float(x.get("link_try_t") or 0) < LINK_RETRY_S:
                continue
            x["link_tries"], x["link_try_t"] = int(x.get("link_tries") or 0) + 1, now
            todo.append(dict(x))
    _mut(pick)
    out = []
    for x in todo:
        try:
            j = ask(WORK_JUDGE, "PROMISE: %s\nTHE MESSAGE IT CAME FROM:\n<<<\n%s\n>>>" % (x["what"], str(x.get("said") or "")[:600]))
        except Exception:
            j = None
        if not isinstance(j, dict) or not isinstance(j.get("work"), bool):
            _klog("LINK %s no reading (try %s) - tried again later" % (x["id"], x.get("link_tries")))
            out.append((x["id"], "unread"))
            continue
        why = " ".join(str(j.get("why") or "").split())[:100]
        if not j["work"] and x.get("kind") == "tell":          # "I'll tell you when they answer": still his word, not a job -
            _mut(lambda d, i=x["id"], w=why: [y.update(link="not work", link_why=w) for y in d["items"] if y["id"] == i])
            _klog("LINK %s tell, not his work (%s) - stays his word: %s" % (x["id"], why, x["what"][:100]))
            out.append((x["id"], "tell kept open"))
            continue
        if not j["work"]:
            resolve(x["cid"], x["id"], "released", "not a work promise: %s" % why)
            _klog("LINK %s NOT WORK (%s): %s" % (x["id"], why, x["what"][:100]))
            out.append((x["id"], "not work"))
            continue
        try:
            import kino_missions as KM
            mine = sorted(KM.for_uid(x["uid"]), key=lambda m: float(m.get("t") or 0))
            lang = (mine[-1].get("lang") if mine else "") or "fr"
            name = (mine[-1].get("name") if mine else "") or ""
            r = (admit or KM.admit)(x["uid"], x["cid"], x["what"], name=name, lang=lang, deadline=float(x["due"]))
        except Exception as e:
            r = {"ok": False, "why": "job system error %r" % e}
        if r.get("ok") and r.get("mid"):
            try:
                KM.promised_by(r["mid"], float(x["due"]))
            except Exception:
                pass
            _mut(lambda d, i=x["id"], m=r["mid"]: [y.__setitem__("link", m) for y in d["items"] if y["id"] == i])
            resolve(x["cid"], x["id"], "blocked", "%s job %s" % ("joined" if r.get("joined") else "became", r["mid"]))
            _klog("LINK %s WORK -> job %s (%s): %s" % (x["id"], r["mid"], "joined" if r.get("joined") else "new", x["what"][:100]))
            out.append((x["id"], r["mid"]))
        else:                                  # admit already told him (his journal), with the counter-offer when there is one
            _mut(lambda d, i=x["id"], w=str(r.get("why"))[:160]: [y.update(link="refused", link_why=w) for y in d["items"] if y["id"] == i])
            _klog("LINK %s WORK but not opened: %s" % (x["id"], r.get("why")))
            out.append((x["id"], "refused"))
    return out


def _link_bg():
    if _LINK["busy"]:
        return
    _LINK["busy"] = True

    def run():
        try:
            link_words()
        except Exception:
            pass
        finally:
            _LINK["busy"] = False
    import threading
    threading.Thread(target=run, daemon=True).start()


def tick(H):
    """every minute from the server: test and build commitments past due are verified - evidence = kept, a second try when
    there was none, then BROKEN and Kino is told to say so. H adds: event(cid, uid, text), building(cid)"""
    now = time.time()
    try:
        lapse()
    except Exception:
        pass
    try:                                                  # 2026-12-09: spoken work promises get an executor (own thread)
        if os.path.normcase(os.path.abspath(LEDGER)) == os.path.normcase(os.path.join(HERE, "kino_commitments.json")):
            _link_bg()
    except Exception:
        pass
    try:
        risk_tick(H, now)
    except Exception:
        pass
    for x in open_for():
        if x["kind"] == "tell":                           # kept when a result came after the promise; still waiting = not due
            try:
                c = H["chat"](x["cid"]) or {}
                # 2026-12-09: the robot-test evidence (a "result" message, a test record) only judges a promise made while a
                # robot test was in this chat. "I'll tell you when your page is online" is not a robot test: 21 such promises
                # were marked BROKEN by this rule. Those are left to the work link (link_words -> a job) and to lapse().
                _tst = c.get("test") or {}
                _robot = _test_evidence(c, x["t"] - 6 * 3600) or any(
                    m.get("role") == "result" and float(m.get("t") or 0) > x["t"] - 6 * 3600 for m in c.get("msgs") or [])
                if any(m.get("role") == "result" and float(m.get("t") or 0) > x["t"] for m in c.get("msgs") or []):
                    resolve(x["cid"], x["id"], "kept", "the result came")
                elif _robot and now > x["due"] and not _tst.get("state") in ("queued", "running"):
                    resolve(x["cid"], x["id"], "broken", "no result, no test running after the due time")
            except Exception:
                pass
            continue
        if x["kind"] not in ("test", "build") or now < x["due"]:
            continue
        try:
            c = H["chat"](x["cid"]) or {}
            # 2026-12-10 (watch, pekos: "le T3, c'est au réveil" - a FLAT - was read as a robot test, due in 6 min, then marked
            # BROKEN and Kino blamed himself): a test/build promise in a chat with no trading robot and no test record cannot be
            # judged by robot evidence. It becomes an ordinary promise ("other"): the work link and lapse() judge it, a day on.
            if not c.get("robot") and not _test_evidence(c, x["t"] - 6 * 3600):
                def _rekind(d, x=x):
                    for y in d["items"]:
                        if y["id"] == x["id"] and y["status"] == "open":
                            y["kind"] = "other"
                            y["due"] = max(float(y["due"]), float(y["t"]) + 12 * 3600)
                _mut(_rekind)
                continue
            if _awaits_payment(c, x["t"]):                # 12/11: quoted paid work starts once paid - not broken, not retried
                resolve(x["cid"], x["id"], "blocked", "waits for their payment")
                continue
            ok = _test_evidence(c, x["t"]) if x["kind"] == "test" else _build_evidence(c, x["t"])
            if ok:
                resolve(x["cid"], x["id"], "kept", "test queued" if x["kind"] == "test" else "robot built")
                continue
            if x["kind"] == "build" and H["building"](x["cid"]):
                continue                                  # still at it
            if int(x.get("tries") or 0) < 2:
                r = (H["act_test"] if x["kind"] == "test" else H["build"])(x["cid"], x["uid"])
                if r == "blocked":
                    resolve(x["cid"], x["id"], "blocked", "waits for their votes on the moments")
                    continue
                _bump(x["id"])
                def _later(d, x=x):
                    for y in d["items"]:
                        if y["id"] == x["id"]:
                            y["due"] = time.time() + 180
                _mut(_later)
                continue
            resolve(x["cid"], x["id"], "broken", "no evidence after 2 tries")
            H["event"](x["cid"], x["uid"], "YOUR COMMITMENT WAS NOT KEPT: %s you said you would \"%s\" (%s) and it did not happen (the system tried "
                       "twice: no test queued / no robot built - probably a robot or a moments check still missing). Tell them in ONE plain line, no "
                       "excuse, and say what you do now (ask for the missing piece, or do it now with act / build if it is possible this time)." % (
                           _ago(now - x["t"], "en"), x["what"], x["kind"]))
        except Exception:
            pass


# ------------------------------------------------------------------ 2026-12-08 (owner review, point 6: "He should know what he
# has promised, to whom, by when, and what resources are required ... Accepted commitments must receive priority over optional
# internal activities ... He must never knowingly promise something he cannot realistically deliver"). THE BOOK: one count,
# made by the app from its own stores (the ledger above + the open jobs), of the work he owes - never from his memory.
WORK_LOG = os.path.join(HERE, "kino_work.log")
SITTING = 10                 # steps of a working sitting when nothing has been measured yet (median of 148 real ones, 12-08)
_SIT = {"t": 0.0, "all": SITTING, "by": {}}
_OWED = {"t": 0.0, "steps": 0}


def sitting_steps(mid=None):
    """what one sitting of work costs, MEASURED: the median steps of his real sittings (those that worked: 3 steps or more),
    for this job when it has a history of its own, else for all jobs"""
    if time.time() - _SIT["t"] > 3600:
        allv, by = [], {}
        try:
            with open(WORK_LOG, "rb") as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 600000))
                for ln in f.read().decode("utf-8", "replace").splitlines():
                    m = re.search(r" kino DONE (\d+) steps .*?\((m[0-9a-f]{6,})\)", ln)    # the log's own format, not a meaning
                    if m and int(m.group(1)) >= 3:
                        allv.append(int(m.group(1)))
                        by.setdefault(m.group(2), []).append(int(m.group(1)))
        except Exception:
            pass
        med = lambda v: sorted(v)[len(v) // 2]
        _SIT.update(t=time.time(), all=med(allv) if len(allv) >= 10 else SITTING, by={k: med(v) for k, v in by.items() if len(v) >= 2})
    return int(_SIT["by"].get(mid) or _SIT["all"])


# 2026-12-08 (owner, second review: "a count of available work steps alone cannot establish whether a particular job can be
# completed by a particular hour ... ensure ledger failures cannot silently cause existing commitments to be overlooked").
BLIND = {"ledger": "", "jobs": ""}       # why a store could not be read ("" = it was read)
_PACE = {"t": 0.0, "step_s": 18.0, "gap_s": 1620.0}      # until measured: medians of 149 sittings / 293 session starts (12-08)
VERIFY_STEPS = 2                         # a job that must be looked at before it closes: the look and one correction (assumed)


def _strict(path, key):
    """-> (rows, "") | ([], why). No file = nothing yet, fine. A file that is there and does not read = BLIND."""
    if not os.path.exists(path):
        return [], ""
    err = ""
    for _ in range(4):                       # a write in progress is not a failure
        try:
            L = json.load(open(path, encoding="utf-8"))[key]
            if isinstance(L, list):
                return L, ""
            err = "%s is not a list" % key
        except Exception as e:
            err = repr(e)[:90]
        time.sleep(0.15)
    return [], err or "unreadable"


def pace():
    """how his work really goes, MEASURED from his own log: seconds a step takes, seconds from one jobs sitting to the next"""
    if time.time() - _PACE["t"] > 3600:
        per, starts = [], []
        try:
            with open(WORK_LOG, "rb") as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 1500000))
                for ln in f.read().decode("utf-8", "replace").splitlines():
                    m = re.search(r" kino DONE (\d+) steps (\d+)s", ln)             # the log's own format, not a meaning
                    if m and int(m.group(1)) >= 3:
                        per.append(int(m.group(2)) / float(m.group(1)))
                    elif " kino START CLIENT MISSIONS" in ln:
                        try:
                            starts.append(time.mktime(time.strptime(time.strftime("%Y-") + ln[:14], "%Y-%m-%d %H:%M:%S")))
                        except Exception:
                            pass
        except Exception:
            pass
        gaps = [b - a for a, b in zip(starts, starts[1:]) if 0 < b - a < 6 * 3600]
        med = lambda v: sorted(v)[len(v) // 2]
        _PACE.update(t=time.time(), step_s=med(per) if len(per) >= 10 else 18.0, gap_s=med(gaps) if len(gaps) >= 10 else 1620.0)
    return {"step_s": float(_PACE["step_s"]), "gap_s": float(_PACE["gap_s"])}


def book(now=None):
    """-> every piece of work he owes that costs work TODAY: [{id, uid, cid, what, by (the time he gave, or None), when (the
    time it is set to be worked on), steps (what it takes, measured), kind: "word" | "job"}], soonest first"""
    now = now or time.time()
    end = now + 86400                                     # 2026-12-09: the guard counts the last 24 h -> his "day" is the next 24 h
    R = []
    items, BLIND["ledger"] = _strict(LEDGER, "items")
    for x in items:
        try:
            if x["status"] == "open" and x["kind"] in ("check", "other"):
                R.append({"id": x["id"], "uid": x["uid"], "cid": x["cid"], "what": x["what"], "by": float(x["due"]), "when": float(x["due"]),
                          "steps": sitting_steps(), "kind": "word"})
        except Exception as e:
            BLIND["ledger"] = "a row does not read (%r)" % e
    try:
        import kino_missions as KM
        jobs, BLIND["jobs"] = _strict(KM.STORE, "missions")
        for m in jobs:
            try:
                nt = float(m.get("next_t") or 0)
                # "waiting" / "watching" = the next move is the person's or the world's: owed only when he gave a time for it
                if m.get("status") in ("open", "working") or (m.get("status") in KM.OPEN and m.get("by")):
                    try:
                        _v = bool(KM.must_verify(m))
                    except Exception:
                        _v = True                              # not known: counted as needing the look
                    R.append({"id": m["id"], "uid": m.get("uid"), "cid": m.get("cid"), "what": str(m.get("title") or m.get("what") or "")[:120],
                              "by": float(m["by"]) if m.get("by") else None, "when": nt or now, "kind": "job", "verify": _v,
                              "steps": sitting_steps(m["id"]) + (VERIFY_STEPS if _v else 0)})
            except Exception as e:
                BLIND["jobs"] = "a job does not read (%r)" % e
    except Exception as e:
        BLIND["jobs"] = repr(e)[:90]
    if BLIND["ledger"] or BLIND["jobs"]:
        _blind_said()
    # the days ahead count too (a week): what is due tomorrow already takes tomorrow's room. "today" marks the guard's day.
    R = [r for r in R if (r["by"] or r["when"]) < end + 6 * 86400]
    for r in R:
        r["today"] = (r["by"] or r["when"]) < end
    R.sort(key=lambda r: r["by"] or r["when"])
    return R


def load(now=None, room=None):
    """the book against his working day -> {"rows", "steps" (all of it), "room" (steps his day has left), "back_s",
    "short": the rows that cannot be done on time - the time he gave is passed, or the day runs out before their turn}"""
    now = now or time.time()
    if room is None:
        room = __import__("kino_spend_guard").work_room()
    rows, left, short, tot = book(now), int(room.get("steps") or 0), [], 0
    # the day, played forward: each piece in the order of its hour, at the pace his work really has - a sitting takes its
    # steps x the seconds a step takes, the next one starts a session-gap later, and when the day's work room is used the
    # rest waits for the new day. -> for each piece the hour it can really be finished ("eta").
    P = pace()
    try:
        full = int(__import__("kino_spend_guard").work_room_full())
    except Exception:
        full = max(left, 1)
    t, have, back = now, left, now + int(room.get("back_s") or 0)
    for r in rows:
        tot += r["steps"] if r["today"] else 0
        if r["steps"] > have and back > now:
            t, have, back = max(t, back), max(full, r["steps"]), back + 86400
        start = max(t, r["when"]) if (r["kind"] == "job" and not r["by"]) else t
        r["eta"] = start + r["steps"] * P["step_s"]
        have -= r["steps"]
        t = r["eta"] + P["gap_s"]
        r["late"] = bool(r["by"] and r["eta"] > r["by"])
        if (r["by"] and r["by"] < now) or (r["today"] and tot > left) or r["late"]:
            short.append(r)
    one = sitting_steps()
    if one > have and back > now:
        t = max(t, back)
    return {"rows": rows, "steps": tot, "room": left, "back_s": int(room.get("back_s") or 0), "short": short,
            "ahead": sum(1 for r in rows if not r["today"]), "new_eta": t + one * P["step_s"], "pace": P, "blind": dict(BLIND) if (BLIND["ledger"] or BLIND["jobs"]) else None}


_BLIND_T = [0.0]


def _blind_said():
    """a book that cannot be read is SAID (log, once in ten minutes) - never passed over as an empty one"""
    if time.time() - _BLIND_T[0] > 600:
        _BLIND_T[0] = time.time()
        try:
            with io.open(os.path.join(HERE, "kino_commit.log"), "a", encoding="utf-8") as f:
                f.write("%s BOOK BLIND ledger=%r jobs=%r\n" % (time.strftime("%m-%d %H:%M:%S"), BLIND["ledger"], BLIND["jobs"]))
        except Exception:
            pass


COMMIT_HORIZON_S = 36 * 3600     # what is held back for owed work: due within this
RECOVERY = 1.3                   # + 30 % for a sitting that fails and must be redone (measured retry share, rounded up)


def owed_steps():
    """for the spend guard (cheap, cached a minute): the work steps today's book still needs. When the book cannot be read,
    the last count that WAS read stands (and with none: a full day is held back) - his optional activity never spends the
    room of work he may owe and cannot see."""
    if time.time() - _OWED["t"] > 60:
        try:
            # 2026-12-09 (owner: "reserve sufficient resources for an entire accepted mission, including verification and
            # reasonable recovery capacity ... commitments extending across several days"): every piece due in the next
            # 36 h is held back whole (its verification is in its steps), plus a recovery margin for a failed sitting
            _h = time.time() + COMMIT_HORIZON_S
            n = int(sum(r["steps"] for r in book() if (r["by"] or r["when"]) < _h) * RECOVERY + 0.999)
            if BLIND["ledger"] or BLIND["jobs"]:
                n = max(n, _OWED.get("good", 10 ** 4))
            else:
                _OWED["good"] = n
            _OWED.update(t=time.time(), steps=n)
        except Exception:
            _OWED.update(t=time.time(), steps=_OWED.get("good", 10 ** 4))
    return _OWED["steps"]


def _in(sec):
    sec = abs(int(sec))
    return "%d min" % max(1, sec // 60) if sec < 5400 else "%d h" % round(sec / 3600.0)


def owed_line(uid, now=None, room=None):
    """the prompt line: what he owes today, to this person and to the others (never who the others are, never what they
    asked), what it takes and what his day has left - read BEFORE he gives anyone a time"""
    now = now or time.time()
    L = load(now, room)
    if L.get("blind"):
        return ("YOUR BOOK OF OWED WORK COULD NOT BE READ just now (the app's fault, not yours). You do not know what you owe "
                "this hour: give NO new time and no \"it will be ready by\" until it reads again - say you are checking what is "
                "already on your plate, and come back with a real hour.")
    if not L["rows"]:
        return ""
    mine = [r for r in L["rows"] if r["uid"] == uid]
    other = len(L["rows"]) - len(mine)
    P = ["WHAT YOU OWE TODAY (counted by the app from your own ledger and your open jobs - not from memory): %d piece(s) of work."
         % len(L["rows"])]
    for r in mine[:4]:
        P.append("  for THEM: \"%s\" - %s%s%s" % (r["what"], ("you said a time: %s %s" % (
            ("in" if r["by"] > now else "it PASSED"), _in(r["by"] - now) + ("" if r["by"] > now else " ago"))) if r["by"] else "no time given",
            "; at the pace your work really has it is finished in about %s%s" % (
                _in(r["eta"] - now), " - AFTER the time you said" if r.get("late") else ""),
            "; it must be looked at before it closes (counted in)" if r.get("verify") else ""))
    if other:
        P.append("  for other people: %d more (theirs stay theirs: never named, never described here)." % other)
    P.append("  All of it takes about %d steps of work; your day has %s left%s." % (
        L["steps"], ("about %d" % L["room"]) if L["room"] < 900 else "plenty",
        (", and starts again in %s" % _in(L["back_s"])) if L["room"] < 900 else ""))
    if L["short"]:
        P.append("  It does NOT all fit: %d of these will not be done on time%s. Whoever waits for one hears it from you first, "
                 "with the real time or another way to get there." % (
                     len(L["short"]), (" (%d of them theirs)" % len([r for r in L["short"] if r["uid"] == uid]))
                     if any(r["uid"] == uid for r in L["short"]) else " (none of them theirs)"))
    P.append("  A new piece of work taken now would be finished, at the earliest, in about %s (behind what is owed; a sitting of "
             "yours takes about %s, and one starts about every %s). A time you give anyone is that or later - never sooner."
             % (_in(L["new_eta"] - now), _in(sitting_steps() * L["pace"]["step_s"]), _in(L["pace"]["gap_s"])))
    return "\n".join(P)


def risk_tick(H, now=None):
    """each minute, from tick(): a piece of owed work that can no longer be done on time is brought to him ONCE - to look for
    another way and tell the person before the hour passes, not after. H: event(cid, uid, text)"""
    now = now or time.time()
    L = load(now)
    if not L["short"]:
        return 0
    day, n = time.strftime("%Y-%m-%d", time.gmtime(now)), 0
    for r in L["short"]:
        if not (r["by"] and r.get("cid") and r.get("uid")):
            continue                                      # no time was given: nothing said is being broken
        told = [False]
        if r["kind"] == "word":
            def f(d, r=r):
                for x in d["items"]:
                    if x["id"] == r["id"] and x.get("risk_day") != day:
                        x["risk_day"] = day
                        told[0] = True
            _mut(f)
        else:
            import kino_missions as KM
            def g(d, r=r):
                for m in d["missions"]:
                    if m["id"] == r["id"] and m.get("risk_day") != day:
                        m["risk_day"] = day
                        told[0] = True
            KM._mut(g)
        if not told[0]:
            continue
        n += 1
        late = r["by"] < now
        H["event"](r["cid"], r["uid"], "YOUR WORD IS AT RISK (the app's count, not a feeling): \"%s\" - you said a time for it (%s) and "
                   "%s. Your day has about %d steps of work left, and it starts again in %s. Before anything else: is there another "
                   "way to get them what they need (a smaller first piece now, a different route, someone else's hands)? Then tell "
                   "them now, plainly: what is true, the real time, what you do instead. They hear it from you, not from the silence."
                   % (r["what"], ("%s ago" % _in(now - r["by"])) if late else ("in %s" % _in(r["by"] - now)),
                      "it has passed with the work still open" if late else ("at the pace your work really has, behind what you owe "
                      "before it, it would be finished in about %s" % _in(r.get("eta", now) - now)), L["room"], _in(L["back_s"])))
    return n


def resolve_work(cid, what, kept, how=""):
    """the promise watcher answered (or dropped) a "work" promise"""
    try:
        resolve(cid, what, "kept" if kept else "broken", how or ("promise event answered" if kept else "promise dropped / not answered"))
    except Exception:
        pass
