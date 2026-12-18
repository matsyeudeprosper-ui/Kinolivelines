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

2026-12-10 (owner: "Kino's word must mean something") - ONE LIFECYCLE, this ledger stays the only authority:
  recognised -> linked -> needs_yes (authorisation / payment, when needed) -> in_progress -> delivered -> verified -> informed
  side stages: waiting (on them / the world), blocked (needs recovery), rescheduled (they were told a new time),
  cancelled (THEY called it off, or the conditional offer was never taken), failed (could not deliver AND they were told).
  status is derived: informed = kept, cancelled = released, failed = broken, every other stage = open.
  - every word gets an executor ("exec"): job | docjob | reminder | step (life board, by its stable id) | test | build | talk
  - "kept" only with evidence of delivery AND that they were informed (_stage refuses otherwise, and logs it)
  - "failed" only once they were told (else it stays blocked and the recovery keeps bringing it back to him)
  - nothing lapses in silence: recover_tick brings an overdue / blocked word back to him with a widening gap
    (at due, 6 h, 24 h, 3 d, then weekly), and the next messages he sends are judged by meaning (DELIVER_JUDGE)
"""
import io, json, os, re, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
LEDGER = os.path.join(HERE, "kino_commitments.json")
_LOCK = __import__("kino_state").xlock("kino_commit")
KINDS = ("test", "build", "show", "check", "tell", "remind", "other")
DEFAULT_MIN = {"test": 3, "build": 10, "show": 2, "check": 10, "tell": 1440, "remind": 1440, "other": 30}
STAGES = ("recognised", "linked", "needs_yes", "in_progress", "delivered", "verified", "informed",
          "waiting", "blocked", "rescheduled", "cancelled", "failed")
OPEN_STAGES = ("recognised", "linked", "needs_yes", "in_progress", "delivered", "verified", "waiting", "blocked", "rescheduled")
_STATUS_OF = {"informed": "kept", "cancelled": "released", "failed": "broken"}
EXEC_TYPES = ("job", "docjob", "reminder", "step", "test", "build", "show", "talk")

EXTRACT_SYSTEM = """You read ONE message that Kino (an AI friend who does real work for people - trading robots, sites, documents, searches, anything) just sent.
List what Kino COMMITS TO DO himself after this message - firm, first person: "je lance le test", "je regarde et je te dis",
"je te prépare un robot", "je reviens dans 10 min", "je te dis quand le test tombe".
NOT: conditionals ("si tu veux je..."), questions, offers, things already done in this message, the member's actions, generic
"on verra", and paid work that starts ONCE THEY PAY ("I do it all once it's paid", a quote with a payment button) - that is an
offer until paid, not a promise for now (12/11: a quoted website was marked broken 13 min later). Nothing firm = empty list.
kind: test = start a TRADING ROBOT test (only when a trading robot is what is being talked about; a code like "T3" may be a
flat, a room, a level - never guess a test from it) | build = build or change a TRADING ROBOT only (never a website, a text, a domain) | show = put something on a chart | check = look into
something and come back (also "I'll think about a better solution for you", "I'll find you alternatives") | tell = tell them
when something happens later | remind = remind THEM of something at a later time ("je te le rappelle demain") | other
(produce something: a CV, a page, a letter, a design...).
Also NOT a commitment (2026-12-10 owner): a suggestion ("you could...", "it might be worth..."), a hypothetical ("if it fails
I would..."), encouragement or a wish for them ("you'll get there", "I hope it works"), an intention he only thinks and does
not tell them as a promise, a plan described for THEM to do.
done_when = what will show it was really done, from the person's side, at most 12 words ("they have 3 alternative flats",
"the CV PDF is in the chat", "their phone rang with the reminder"). notify = true when the promise is to LET THEM KNOW of
something (then telling them is part of the promise).
A subject simply left for another time ("on en parle demain", "le T3 c'est au réveil", "we pick this up tomorrow") is NOT
something Kino commits to DO - no item.
at = WHEN it must be kept, as Kino said it, in the PERSON'S local clock "YYYY-MM-DD HH:MM" (their current local date and time
is given above the message: "demain avant midi" said on Thu 22:00 = Fri 12:00; "vendredi vers 14h" = that Friday 14:00; a
vague later time like "au réveil" or "tonight" = your honest reading of it). null when Kino gave NO time - never invent one.
minutes = null (kept for old readers).
what: in the member's language, at most 12 words, the thing itself ("lancer le test du robot Nasdaq").
asked = true only if the member asked for this work or it answers a need they raised; false if it is Kino's own idea, curiosity
or side interest (2026-12-05: Kino's own "I want to see if the gold spread widens" became a job pushed to a member who never asked).
SEPARATELY, "standing": a lasting promise about HOW HE WILL BEHAVE with this person from now on, in any language ("from now
on I only give you numbers I measured", "je ne te relance plus le soir", "nunca más te doy un precio sin comprobarlo") - the
sentence as he wrote it. Not a one-off task (that is an item), not an offer, not a wish. None = empty list.
what names ONLY things written in Kino's message or the member's words above - never an object neither of them named
(2026-12-15 test: "Rough it is" became "robot vs salary", "around 4:30" became "a meeting point"). A message that only
confirms or restates a promise listed under ALREADY PROMISED ("still on for 4:30", "keeping it simple") is NOT a new item.
Reply with JSON only: {"items": [{"what": "...", "kind": "...", "at": "YYYY-MM-DD HH:MM or null", "minutes": null, "asked": true, "done_when": "...", "notify": false}],
"standing": ["..."]}"""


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
        before = json.dumps(d, sort_keys=True)            # 12-10: nothing changed -> no rewrite (it ran several times a minute)
        out = fn(d)
        if len(d["items"]) > 400:                     # 12-10: only CLOSED words are trimmed - an open word is never dropped
            o = [x for x in d["items"] if x.get("status") != "open"]
            cut = {id(x) for x in o[:len(d["items"]) - 400]}
            d["items"] = [x for x in d["items"] if id(x) not in cut]
        if json.dumps(d, sort_keys=True) != before:
            _save(d)
        return out


def _same(a, b):
    """the same thing said again, in any words or language - by meaning (kino_recall.same), never by shared words"""
    try:
        return __import__("kino_recall").same(a, b)
    except Exception:
        return False


def add(uid, cid, items, src="text", said="", now=None):
    """items: [{what, kind, minutes}] -> the ids added (an open commitment saying the same thing in this chat is not doubled)"""
    now = now or time.time()

    def f(d):
        ids = []
        for it in items or []:
            kind = it.get("kind") if it.get("kind") in KINDS else "other"
            what = str(it.get("what") or "").strip()[:120]
            if not what:
                continue
            if any(x["cid"] == cid and x["status"] == "open" and (x["what"] == what or _same(x["what"], what)) for x in d["items"]):
                continue
            # 2026-12-11 (owner #3: Theo, told "tomorrow before noon", got an apology the same evening; Odile's "Friday ~14:00"
            # became "in 30 min"): a time HE GAVE is read in the person's clock (at_s); no time given = a SOFT default the job's
            # own estimate replaces - never a hard deadline the person was told
            soft = False
            if it.get("at_s") and float(it["at_s"]) > now:
                due = float(it["at_s"])
            else:
                try:
                    mins = max(1, min(2880, int(it.get("minutes"))))
                except Exception:
                    mins, soft = DEFAULT_MIN[kind], True
                due = now + 60 * mins
            d["n"] = int(d.get("n") or 0) + 1
            x = {"id": "c%d" % d["n"], "uid": uid, "cid": cid, "t": now, "what": what, "kind": kind, "due": due, "status": "open",
                 "src": src, "said": str(said or "")[:160], "tries": 0, "stage": "recognised", "ev": [],
                 "done_when": str(it.get("done_when") or "").strip()[:120], "notify": bool(it.get("notify")) or kind == "tell"}
            if soft:
                x["due_soft"] = True
            d["items"].append(x)
            ids.append(x["id"])
        return ids
    return _mut(f)


def _ev(x, kind, text, now=None):
    x.setdefault("ev", []).append({"t": int(now or time.time()), "k": kind, "x": str(text or "")[:200]})
    x["ev"] = x["ev"][-12:]


def _has_ev(x, kind):
    return any(e.get("k") == kind and str(e.get("x") or "").strip() for e in x.get("ev") or [])


def _stage(x, stage, kind=None, text="", now=None):
    """THE one gate every change of a commitment goes through (inside _mut). Guards (2026-12-10 owner points 4-5):
      informed (kept) - only with evidence it was DELIVERED and that THEY WERE INFORMED (a job report that landed, a
                        reminder that rang, a result message judged by meaning); a bare "kept" is refused and logged
      failed (broken) - only once they were TOLD it cannot be done; untold it stays blocked and recovery brings it back
      cancelled       - only when THEY called it off (or a conditional offer was never taken)
    -> the stage it really took"""
    now = now or time.time()
    if stage not in STAGES:
        return x.get("stage")
    if kind:
        _ev(x, kind, text, now)
    if stage == "informed" and not (_has_ev(x, "delivered") and _has_ev(x, "informed")):
        _klog("REFUSED KEPT %s (no delivery + informed evidence): %s | %s" % (x.get("id"), x.get("what", "")[:80], str(text)[:80]))
        return x.get("stage")
    if stage == "failed" and not _has_ev(x, "told"):
        stage = "blocked"
        x.setdefault("rec_t", 0)
    if stage == "cancelled" and not (_has_ev(x, "released") or _has_ev(x, "no_yes")):
        _klog("REFUSED CANCEL %s (not called off by them): %s" % (x.get("id"), str(text)[:80]))
        return x.get("stage")
    x["stage"] = stage
    st = _STATUS_OF.get(stage, "open")
    if st != x.get("status"):
        x["status"] = st
        if st != "open":
            x["done_t"] = now
            x["how"] = str(text or x.get("how") or "")[:160]
        else:
            x.pop("done_t", None)
    if stage in ("informed", "failed", "cancelled"):
        x.pop("judge", None)
    return stage


def _find(d, cid, what_or_id, only_open=True):
    for x in reversed(d["items"]):
        if (cid is None or x["cid"] == cid) and (not only_open or x["status"] == "open") and \
                (x["id"] == what_or_id or x["what"] == what_or_id or _same(x["what"], what_or_id)):
            return x
    return None


def advance(cid_id, stage, kind=None, text=""):
    """move one commitment (by id) through the lifecycle, with its evidence -> the stage taken or None"""
    out = [None]

    def f(d):
        for x in d["items"]:
            if x["id"] == cid_id:
                out[0] = _stage(x, stage, kind, text)
    _mut(f)
    return out[0]


def resolve(cid, what_or_id, status, how="", now=None):
    """close the open commitment of this chat named by id or by its words -> the item or None. Kept for the callers that
    hold real evidence (a test queued, a robot built, a result message in the chat): their "how" IS the delivery and the
    informing. "broken" becomes blocked (recovery) unless they were told; "released" = they called it off."""
    def f(d):
        x = _find(d, cid, what_or_id)
        if x is None:
            return None
        if status == "kept":
            _ev(x, "delivered", how, now)
            _stage(x, "informed", "informed", how, now)
        elif status == "released":
            _stage(x, "cancelled", "released", how, now)
        elif status == "broken":
            _stage(x, "failed", "obstacle", how, now)
        elif status == "blocked":
            _stage(x, "blocked", "obstacle", how, now)
        elif status in STAGES:
            _stage(x, status, None, how, now)
        return x
    return _mut(f)


def claim(cid, what_or_id, src="his word", since=None, now=None):
    """he says it is done (a "kept" field, an answered promise event): NOT taken at his word - the messages he sent since
    the promise are judged by meaning (judge_tick) before anything is marked kept"""
    def f(d):
        x = _find(d, cid, what_or_id)
        if x is not None:
            x["judge"] = {"since": float(since if since is not None else x["t"]), "src": str(src)[:60], "t": (now or time.time()) + 20, "n": 0}
            return x["id"]
        return None
    return _mut(f)


def resolve_ids(cid, ids, how="said kept"):
    """the reply said "kept": [ids] -> claims, judged (never his word alone); a test or a build is kept by EVIDENCE only"""
    O = {x["id"]: x for x in open_for(None, cid)}
    for i in ids or []:
        x = O.get(str(i))
        if x and x["kind"] in ("test", "build"):
            continue
        if x:
            claim(cid, str(i), how, since=x["t"])


def link(cid_id, etype, eid, stage="in_progress", why="", now=None):
    """the word gets its executor. One responsibility, one record: a second word for the same executor (said twice, or
    joined to the same job) is kept as a duplicate of the first (dup_of) - it settles with it and is never counted twice"""
    if etype not in EXEC_TYPES:
        return None

    def f(d):
        x = next((y for y in d["items"] if y["id"] == cid_id), None)
        if x is None:
            return None
        first = next((y for y in d["items"] if y is not x and y.get("uid") == x.get("uid") and y["status"] == "open" and
                      (y.get("exec") or {}).get("id") == eid and (y.get("exec") or {}).get("type") == etype and not y.get("dup_of")), None)
        x["exec"] = {"type": etype, "id": str(eid), "t": int(now or time.time())}
        x["link"] = str(eid)
        if first is not None:
            x["dup_of"] = first["id"]
            if x.get("notify"):
                first["notify"] = True                     # "and tell me" said the second time is still owed
        _stage(x, "linked", "linked", "%s %s%s" % (etype, eid, (" - " + why) if why else ""), now)
        if stage != "linked":
            _stage(x, stage, None, "", now)
        return x["id"]
    return _mut(f)


def job_outcome(mid, status, how="", now=None):
    """2026-12-06 (agency audit) -> 12-10: a job's real end settles every word linked to it. DONE with its report in
    their chat (checked by the caller) -> delivered + informed = kept; stuck -> blocked, back to him to recover and tell
    them (never "broken" in silence); cancelled -> released only when they called it off, else blocked too."""
    if status not in ("kept", "broken", "released"):
        return 0

    def f(d):
        n = 0
        for x in d["items"]:
            ex = x.get("exec") or {}
            legacy = x["status"] == "blocked" and str(x.get("how") or "").endswith(" job %s" % mid)
            if not (legacy or (ex.get("type") == "job" and ex.get("id") == mid and x["status"] == "open")):
                continue
            if legacy:
                x["status"], x["exec"] = "open", {"type": "job", "id": mid, "t": int(time.time())}
            txt = ("job %s: %s" % (mid, how))[:160]
            if status == "kept":
                _ev(x, "delivered", txt, now)
                _stage(x, "informed", "informed", txt, now)
            elif status == "released" and "closed from the chat" in str(how):
                _stage(x, "cancelled", "released", txt, now)
            else:
                _stage(x, "blocked", "obstacle", txt, now)
            n += 1
        return n
    return _mut(f)


def open_for(uid=None, cid=None):
    return [x for x in _load()["items"] if x["status"] == "open" and (uid is None or x["uid"] == uid) and (cid is None or x["cid"] == cid)]


def words_for(uid, now=None, days=7):
    """2026-12-10 (owner: the Projects panel shows outstanding commitments, deadlines, waiting, obstacles and verified
    completions): what Kino owes this person, read from the ledger (no copy). Open words + those closed in the last days."""
    now = now or time.time()
    out = []
    for x in _load()["items"]:
        if x.get("uid") != uid or x.get("dup_of") or x.get("kind") == "test":
            continue
        if x["status"] != "open" and now - float(x.get("done_t") or x.get("t") or 0) > days * 86400:
            continue
        ev = x.get("ev") or []
        last = lambda k: next((e["x"] for e in reversed(ev) if e.get("k") == k), "")
        st = x.get("stage") or ("informed" if x["status"] == "kept" else "recognised")
        ui = ("kept" if x["status"] == "kept" else "released" if x["status"] == "released" else
              "failed" if x["status"] in ("broken", "lapsed") else
              "blocked" if st == "blocked" else "awaiting" if st in ("needs_yes", "waiting") else
              "progress" if st in ("in_progress", "delivered", "verified", "linked") else "owed")
        ex = x.get("exec") or {}
        out.append({"id": x["id"], "what": x["what"], "ui": ui, "stage": st, "t": x["t"], "due": x.get("due") or 0,
                    "late": bool(x["status"] == "open" and float(x.get("due") or 0) < now and ui not in ("awaiting",)),
                    "exec": {"type": ex.get("type"), "id": ex.get("id")} if ex else None,
                    "why": (last("obstacle") if ui == "blocked" else last("told") if ui == "failed" else
                            last("released") or last("no_yes") if ui == "released" else ""),
                    "proof": last("delivered") if ui == "kept" else "", "done_when": x.get("done_when") or ""})
    rank = {"blocked": 0, "owed": 1, "progress": 2, "awaiting": 3, "kept": 4, "failed": 5, "released": 6}
    out.sort(key=lambda w: (rank.get(w["ui"], 9), float(w["due"] or w["t"])))
    return out


def words_for_member(uid, now=None, days=7):
    """2026-12-10 (owner e2e test: the Projects panel showed "Blocked: no way to run it: free-help budget used: 14.71 of 6.00 USD
    ... offer a fair quote"): the person's view of his word. The why/proof texts are his INTERNAL notes (English, budget
    figures, instructions to him) - never shown. The panel gets the plain state, plus the time free help comes back when that
    is the obstacle (it writes its own words, in the person's language)."""
    W = words_for(uid, now, days)
    back = None
    for w in W:
        internal = w.get("why") or ""
        w["why"], w["proof"] = "", ""
        if w["ui"] == "blocked" and "free-help" in internal:      # (our own machine note, not a person's words)
            if back is None:
                try:
                    import kino_economy as KE
                    back = KE.goodwill_back_at() or 0
                except Exception:
                    back = 0
            if back:
                w["free_back"] = int(back)
    return W


def stats(uid=None, days=7):
    t0 = time.time() - days * 86400
    X = [x for x in _load()["items"] if (uid is None or x["uid"] == uid) and x["t"] >= t0 and not x.get("dup_of")]
    k = sum(1 for x in X if x["status"] == "kept")
    b = sum(1 for x in X if x["status"] in ("broken", "lapsed"))      # a promise let slip is not kept
    late = sum(1 for x in X if x["status"] == "open" and x.get("stage") == "blocked")
    return {"kept": k, "broken": b, "open": sum(1 for x in X if x["status"] == "open"), "blocked": late,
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
        for x in [x for x in O if not x.get("dup_of")][-6:]:
            ex = x.get("exec") or {}
            L.append("  [%s] %s - said %s%s - %s%s" % (x["id"], x["what"], _ago(now - x["t"], lang), "" if x["cid"] == cid else " (another conversation)",
                                                    ("due in %d min" % max(0, (x["due"] - now) / 60)) if x["due"] > now else "OVERDUE",
                                                    (" - %s (%s %s)" % (x.get("stage"), ex.get("type"), ex.get("id"))) if ex else
                                                    (" - %s" % x["stage"]) if x.get("stage") not in (None, "recognised") else " - nothing runs it yet"))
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


def _hard_due(x):
    """the time he TOLD the person (a deadline the job must keep), or None when he gave no time (soft default)"""
    return None if x.get("due_soft") else float(x["due"])


def _adopt_job_due(x, mid):
    """2026-12-11 (owner #3): a word with no time given takes the time of the job it became (its own estimate), so it is
    not 'late' 30 minutes after it was said while the job runs to plan"""
    if not x.get("due_soft") or not mid:
        return
    try:
        import kino_missions as _KMa
        m = _KMa.get(mid) or {}
        dl = float(m.get("by") or (m.get("cap") or {}).get("deadline") or 0)
        if dl > float(x.get("due") or 0):
            _mut(lambda d: [y.__setitem__("due", dl) for y in d["items"] if y["id"] == x["id"]])
    except Exception:
        pass


def _local_clock(tz, now=None):
    """(line for the reader, offset minutes west of UTC) - the person's own date and time"""
    now = now or time.time()
    try:
        off = int((tz or {}).get("off") or 0)
    except Exception:
        off = 0
    lt = time.gmtime(now - off * 60)
    name = str((tz or {}).get("name") or ("UTC%+g" % (-off / 60.0) if off else "UTC"))
    return ("THE PERSON'S LOCAL DATE AND TIME NOW: %s (%s)\n" % (time.strftime("%A %Y-%m-%d %H:%M", lt), name)), off


def _at_epoch(at, off, now):
    """"YYYY-MM-DD HH:MM" in the person's clock -> epoch, or None (unreadable, not in the future, beyond 30 days)"""
    try:
        import calendar
        t = calendar.timegm(time.strptime(str(at).strip()[:16], "%Y-%m-%d %H:%M")) + off * 60
        return float(t) if now < t < now + 30 * 86400 else None
    except Exception:
        return None


def extract_read(say, W, log=None, their="", tz=None, owed=None, lang=""):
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
        _th = ("WHAT THE MEMBER WROTE JUST BEFORE:\n<<<\n%s\n>>>\n" % str(their)[:1600]) if their else ""
        _clk, _off = _local_clock(tz)
        _th = _clk + _th
        if lang:                                          # 2026-12-18 (mail sim): an English NZ client's promises were written
            _th += "THE MEMBER'S LANGUAGE (write every \"what\" in it): %s\n" % str(lang)[:12]   # in French - the examples are
        if owed:                                          # 2026-12-15: so a restated promise is not read as a new one
            _th += "ALREADY PROMISED IN THIS CHAT (still open):\n" + "\n".join("- " + str(w)[:120] for w in owed[:14]) + "\n"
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
                _ats = _at_epoch(it.get("at"), _off, time.time()) if it.get("at") else None
                out.append({"what": str(it["what"]).strip()[:120], "kind": it.get("kind") if it.get("kind") in KINDS else "other",
                            "minutes": it.get("minutes"), "at_s": _ats, "asked": it.get("asked") is not False,
                            "done_when": str(it.get("done_when") or "")[:120], "notify": it.get("notify") is True})
        R["items"] = out[:4]
        R["standing"] = [" ".join(str(x).split())[:200] for x in ((j or {}).get("standing") or []) if str(x or "").strip()][:3] \
            if isinstance(j, dict) else []
        return R
    except Exception:
        return R


def harvest(uid, cid, say, q, pa, W, H, log=None, now=None):
    """one sent message -> ledger (+ keeps what can be kept right away). H = server hooks: chat(cid), act_test(cid, uid),
    build(cid, uid), work_add(cid, what, minutes), show_done(cid)"""
    try:
        if pa and pa.get("kept"):
            resolve_ids(cid, pa["kept"] if isinstance(pa["kept"], list) else [pa["kept"]])
        F = from_fields(q, pa)
        ids = add(uid, cid, [x for x in F if not x.get("_work")], "field", say, now=now)
        for x in F:                                       # a "work" field already feeds the promise watcher: only the ledger entry
            if x.get("_work"):
                add(uid, cid, [x], "field", say, now=now)
        try:                                              # 12-16 ONE KINO (12-15 pydev: one sentence read alone became
            _cm = [m for m in (H["chat"](cid) or {}).get("msgs") or [] if m.get("role") in ("user", "ai")]   # a robot job):
            _lu = next((i for i in range(len(_cm) - 1, -1, -1) if _cm[i].get("role") == "user"), None)   # the topic too
            _their = ("(earlier: " + " / ".join("%s: %s" % ("them" if m["role"] == "user" else "Kino", str(m.get("text") or "")[:160])
                                                for m in _cm[max(0, (_lu or 0) - 4):_lu or 0]) + ")\n" if _lu else "") + \
                (str(_cm[_lu].get("text") or "") if _lu is not None else "")
        except Exception:
            _their = ""
        try:
            _tz = (H.get("tz") or (lambda _u: {}))(uid)
        except Exception:
            _tz = {}
        try:
            _owed = [x["what"] for x in open_for(uid) if x.get("cid") == cid and not x.get("dup_of")][-8:]
        except Exception:
            _owed = []
        try:                                              # 12-16: work already running for them is not a new promise
            import kino_missions as _KMo
            _owed += ["(a job already running) " + str(m.get("title") or m.get("what") or "")[:110]
                      for m in _KMo.for_uid(uid) if m.get("cid") == cid and m.get("status") in _KMo.OPEN][-6:]
        except Exception:
            pass
        try:
            _lg = str((H["chat"](cid) or {}).get("lang") or "")
        except Exception:
            _lg = ""
        _rd = extract_read(say, W, log, their=_their, tz=_tz, owed=_owed, lang=_lg)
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
        new = add(uid, cid, T, "text", say, now=now)
        c = H["chat"](cid) or {}
        for x in [x for x in open_for(uid, cid) if x["id"] in new]:
            try:
                if x["kind"] == "test":
                    link(x["id"], "test", cid, now=now)
                    if not _test_evidence(c, x["t"]):
                        if H["act_test"](cid, uid) == "blocked":      # waits for THEIR votes on the moments: their yes first
                            resolve(cid, x["id"], "needs_yes", "waits for their votes on the moments", now=now)
                        else:
                            _bump(x["id"])
                elif x["kind"] == "build":
                    if not c.get("robot"):                # 12/11: a website promise woke the robot builder -> an ordinary word
                        _mut(lambda d, i=x["id"]: [y.update(kind="other") for y in d["items"] if y["id"] == i])
                        continue
                    if _awaits_payment(c, x["t"]):
                        link(x["id"], "build", cid, stage="needs_yes", why="waits for their payment", now=now)
                        continue
                    link(x["id"], "build", cid, now=now)
                    H["build"](cid, uid)
                    _bump(x["id"])
                elif x["kind"] == "show":
                    link(x["id"], "show", cid, now=now)
                    H["show"](cid, uid)
                elif x["kind"] == "remind":               # 2026-12-10: "I'll remind you tomorrow" becomes a real reminder record
                    try:
                        rid = H["remind"](uid, cid, float(x["due"]), x["what"]) if H.get("remind") else None
                    except Exception:
                        rid = None
                    if rid:
                        link(x["id"], "reminder", rid, now=now)
                    else:
                        resolve(cid, x["id"], "blocked", "no reminder could be set", now=now)
                elif x["kind"] == "tell":
                    pass                                  # "je te dis quand...": the result event or the work link (link_words) owns it
                else:                                     # check / other: the ledger brings it back at its time (recover_tick)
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
                                    link(x["id"], "docjob", _dj["jid"], now=now)
                                    continue
                            except Exception:
                                pass
                            _wi = {}
                            _jm = KMc.which_job(uid, cid, x["what"], info=_wi)
                            if not _jm and _wi.get("unknown"):     # 12-11: no answer is not "a new job" - ask once more
                                _wi = {}
                                _jm = KMc.which_job(uid, cid, x["what"], info=_wi)
                            if _jm:
                                KMc.update(_jm, note="also promised in the chat: %s" % x["what"][:200], keep_time=True)
                                KMc.wake(_jm)
                                KMc.promised_by(_jm, _hard_due(x))
                                _adopt_job_due(x, _jm)
                                link(x["id"], "job", _jm, why="joined", now=now)
                                continue
                            # 2026-12-09 (review #3): a promise becomes a job only through the capacity door (admit: sized,
                            # its due as the deadline, room held BEFORE it is opened). Refused / pending -> his journal has the
                            # counter-offer or "confirm the time shortly"; the word stays open (owed) - never a silent job.
                            _ad = KMc.admit(uid, cid, x["what"], name=str(c.get("name") or uid), lang=str(c.get("lang") or "fr"),
                                            judge=lambda _u, _c, _t: None, goodwill=lambda _u: (True, ""), deadline=_hard_due(x))
                            _mid = _ad.get("mid") if _ad.get("ok") else None
                            if _mid:
                                KMc._mut(lambda d, _i=_mid: [y.__setitem__("opened_by", "promise") for y in d["missions"] if y["id"] == _i])
                                KMc.promised_by(_mid, _hard_due(x))
                                _adopt_job_due(x, _mid)
                                link(x["id"], "job", _mid, now=now)
                            elif not _ad.get("pending"):       # pending: link_words reads it again once the time is confirmed
                                _refused(x["id"], str(_ad.get("why"))[:160], now)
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


# ------------------------------------------------------------------ 2026-12-10 (owner: "Kino's word must mean something")
# nothing lapses in silence any more. lapse() was: "a day past its time, never kept -> lapsed" (3 words of this week ended so,
# no one told). Now an overdue or blocked word is brought back to him, again and again with a widening gap, until it is
# delivered, they are told it is late (rescheduled) or impossible (failed, told), or they call it off.
REC_GAP_H = (0, 6, 24, 72, 168)  # recovery: at due, then 6 h, 24 h, 3 days, then every week - never "dropped"
GRACE_MIN = {"check": 20, "other": 30, "show": 30, "tell": 120, "remind": 30, "test": 30, "build": 60}
NO_YES_DAYS = 30                 # a conditional offer (needs their yes / payment) never taken: it was never a promise for now
LAPSE_H = 24                     # (kept for old readers)
LAPSED_SHOWN_H = 48

DELIVER_JUDGE = """You read ONE promise that Kino (an AI friend who also does real work for people) made to a person, and the
messages after it (KINO: his messages, files named in brackets; THEM: what the person wrote). Decide BY MEANING, any language:
delivered: true only if these messages GIVE the person the promised result itself - the alternatives listed, the CV attached,
  the answer found, the news they were promised. NOT: a plan, "I'm on it", an apology, a question, a draft when a SENT email
  was promised, a payment link when a service was promised, a search started when results were promised.
partial: true if a real, useful part of it was given.
told_delay: true if they were told plainly that it is late or blocked, with a new time or another way.
told_cannot: true if they were told plainly that it will not be done (and why).
new_minutes: when told_delay, the new time given, in minutes from the last message (null if none).
called_off: true only if THE PERSON (THEM) plainly said they no longer want THIS (solved it another way, changed their mind,
  "forget it") - not a pause, not "later", not a different request added beside it.
JSON only: {"delivered": bool, "partial": bool, "told_delay": bool, "told_cannot": bool, "called_off": bool, "new_minutes": null,
"why": "few words"}"""
JUDGE_GAP_S = (20, 300, 1800, 7200)


def lapse():
    """2026-12-10: nothing lapses. Kept as a name for old callers: -> 0"""
    return 0


def lapsed_for(uid=None, cid=None):
    """the words let slip, as he should still know them: blocked ones waiting for recovery (never a silent "lapsed")"""
    return [x for x in _load()["items"] if x["status"] == "open" and x.get("stage") == "blocked" and not x.get("dup_of")
            and (uid is None or x["uid"] == uid) and (cid is None or x["cid"] == cid)]


def _refused(cid_id, why, now=None):
    """no executor could take it (a job that does not fit, a missing ability): blocked at once - he hears it now and tells
    them honestly, with what he can do instead"""
    def f(d):
        for y in d["items"]:
            if y["id"] == cid_id and y["status"] == "open":
                y.update(link="refused", link_why=why)
                _stage(y, "blocked", "obstacle", "no way to run it: %s" % why, now)
                y["rec_t"], y["rec"] = 0, int(y.get("rec") or 0)
    _mut(f)


def migrate(now=None):
    """old records -> the lifecycle (idempotent): "blocked" that meant "became a job" -> open + exec; "waits for their
    votes / payment" -> needs_yes; a word that LAPSED in the last week -> open, blocked: recovery brings it back once"""
    now = now or time.time()

    def f(d):
        n = 0
        for x in d["items"]:
            if x.get("stage"):
                continue
            how = str(x.get("how") or "")
            m = re.search(r"(?:became|joined) job (m[0-9a-f]{6,})", how)
            md = re.search(r"became document job (\S+)", how)
            if x["status"] == "blocked" and m:
                x.update(status="open", exec={"type": "job", "id": m.group(1), "t": int(x.get("done_t") or now)}, link=m.group(1))
                x["stage"], x["ev"] = "in_progress", [{"t": int(x.get("done_t") or now), "k": "linked", "x": how[:200]}]
            elif x["status"] == "blocked" and md:
                x.update(status="open", exec={"type": "docjob", "id": md.group(1), "t": int(x.get("done_t") or now)}, link=md.group(1))
                x["stage"], x["ev"] = "in_progress", [{"t": int(x.get("done_t") or now), "k": "linked", "x": how[:200]}]
            elif x["status"] == "blocked":
                x.update(status="open", stage="needs_yes", ev=[{"t": int(x.get("done_t") or now), "k": "obstacle", "x": how[:200]}])
            elif x["status"] == "lapsed" and now - float(x.get("done_t") or 0) < 7 * 86400:
                x.update(status="open", stage="blocked", rec=1, rec_t=0,
                         ev=[{"t": int(now), "k": "obstacle", "x": "had lapsed in silence (%s) - reopened 12-10" % how[:120]}])
            elif x["status"] == "open":
                x["stage"], x["ev"] = "recognised", []
            else:
                x["stage"] = {"kept": "informed", "released": "cancelled", "broken": "failed"}.get(x["status"], x["status"])
            n += 1
        # a duplicate responsibility (two words, one job) counts once
        seen = {}
        for x in d["items"]:
            ex = x.get("exec") or {}
            if x["status"] == "open" and ex.get("id"):
                k = (x.get("uid"), ex.get("type"), ex["id"])
                if k in seen and seen[k] != x["id"] and not x.get("dup_of"):
                    x["dup_of"] = seen[k]
                else:
                    seen.setdefault(k, x["id"])
        return n
    return _mut(f)


def _exec_state(x, now, readers=None):
    """what its executor says, read from the executor's own store (no model, no copy) ->
       (stage, evidence_kind, evidence_text) or None when nothing to change"""
    R = readers or {}
    ex = x.get("exec") or {}
    t, i = ex.get("type"), ex.get("id")
    if t == "job":
        import kino_missions as KM
        m = (R.get("job") or KM.get)(i)
        if not m:
            return ("blocked", "obstacle", "its job %s is gone" % i)
        st = m.get("status")
        if st == "done":
            try:
                ok = (R.get("job_landed") or KM.delivered)(i)
            except Exception:
                ok = False
            return ("informed", "informed", "job %s done, report landed in their chat" % i) if ok else ("delivered", "delivered", "job %s done, report not landed yet" % i)
        if st == "stuck":
            return ("blocked", "obstacle", "job %s stuck: %s" % (i, str(m.get("stuck") or "")[:80]))
        if st == "cancelled":
            why = " ".join(str(e.get("why") or "") for e in (m.get("log") or [])[-3:] if isinstance(e, dict))
            if "closed from the chat" in why and "stop" in why:
                return ("cancelled", "released", "they dropped job %s" % i)
            return ("blocked", "obstacle", "job %s was cancelled without them calling it off" % i)
        if m.get("pending_verify"):
            return ("delivered", "delivered", "job %s finished, waiting for its independent check" % i)
        if st == "waiting":
            return ("waiting", None, "")
        return ("in_progress", None, "")
    if t == "docjob":
        import kino_docjob as DJ
        j = (R.get("docjob") or DJ.get)(i)
        if not j:
            return ("blocked", "obstacle", "its document job %s is gone" % i)
        st, step = j.get("status"), j.get("step")
        if st == "delivered" and step == "done":
            return ("informed", "informed", "document job %s delivered in their chat" % i)
        if st == "dropped":
            return ("cancelled", "released", "document job %s: nothing to do (their brief)" % i)
        if st == "stuck":
            return ("blocked", "obstacle", "document job %s stuck: %s" % (i, str(j.get("stuck") or "")[:80]))
        if step == "done" and st in ("draft", "partially_verified", "complete"):
            return ("waiting", "partial", "document job %s: a %s version reached them, waiting on what they fill in" % (i, st))
        if st == "asked":
            return ("waiting", None, "")
        return ("in_progress", None, "")
    if t == "reminder":
        Rm = (R.get("reminders") or _reminders)()
        r = next((r for r in Rm if r.get("id") == i), None)
        if r is None:
            return ("blocked", "obstacle", "reminder %s lost" % i) if now > float(x.get("due") or 0) + 3600 else None
        if r.get("done"):
            return ("informed", "informed", "reminder rang in their chat and phone at %s" % time.strftime("%m-%d %H:%M", time.gmtime(float(r["done"]))))
        return ("in_progress", None, "")
    if t == "step":
        bid, sid = (str(i).split("/", 1) + [""])[:2]
        import kino_board as KB
        it = next((it for it in (R.get("board") or KB.items)(x["uid"]) if it.get("id") == bid), None)
        s_ = next((s_ for s_ in (it or {}).get("plan") or [] if s_.get("sid") == sid), None)
        if s_ is None:
            return ("blocked", "obstacle", "its plan step is gone")
        st = s_.get("status")
        if st == "done" and s_.get("ev"):
            return ("informed", "informed", "plan step done, proof in their chat: %s" % s_["ev"][:100])
        if st == "skipped":
            return ("blocked", "obstacle", "its plan step was taken out of the plan")
        if st == "blocked":
            return ("blocked", "obstacle", "plan step blocked: %s" % str(s_.get("why") or "")[:80])
        if st in ("needs_yes",):
            return ("needs_yes", None, "")
        if st == "waiting":
            return ("waiting", None, "")
        return ("in_progress", None, "")
    return None


def _reminders():
    try:
        return json.load(open(os.path.join(HERE, "kino_reminders.json"), encoding="utf-8")) or []
    except Exception:
        return []


def sync_exec(now=None, readers=None):
    """each minute: every linked word takes the state of its executor (a job's report landed -> kept; stuck -> blocked)"""
    now = now or time.time()
    todo = [dict(x) for x in _load()["items"] if x["status"] == "open" and (x.get("exec") or {}).get("type") in ("job", "docjob", "reminder", "step")]
    # 12-12 (speed audit, py-spy: a third of the cognition process re-parsed the 600 KB jobs store once PER promise, every
    # minute): the jobs are read once per pass - the same states, one read
    if not (readers or {}).get("job") and any((x.get("exec") or {}).get("type") == "job" for x in todo):
        try:
            import kino_missions as _KMs
            _M = {m["id"]: m for m in _KMs._load()["missions"]}
            readers = dict(readers or {}, job=_M.get)
        except Exception:
            pass
    ch = {}
    for x in todo:
        try:
            r = _exec_state(x, now, readers)
        except Exception:
            r = None
        if r and r[0] == "informed" and (x.get("exec") or {}).get("early"):
            r = ("delivered", "delivered", r[2])          # (stays so: only the judged telling closes it)
        elif r and not (x.get("exec") or {}).get("seen") and r[0] == "informed":
            # 12-10: its executor had already finished when the word joined it - that landing came BEFORE this promise, so it
            # is no proof the result reached them for THIS word: delivered, and the telling is checked (pre-check, then him)
            r = ("delivered", "delivered", "%s (it was already done when this promise joined it)" % r[2])
        if r and (r[0] != x.get("stage") or not (x.get("exec") or {}).get("seen")):
            ch[x["id"]] = r
    if not ch:
        return 0

    def f(d):
        n = 0
        for x in d["items"]:
            r = ch.get(x["id"])
            if not r or x["status"] != "open":
                continue
            x["exec"]["seen"] = 1
            if "already done when this promise joined" in r[2]:
                x["exec"]["early"] = 1
            if r[0] == x.get("stage"):
                continue
            st, k, txt = r
            if st == "informed":
                _ev(x, "delivered", txt, now)
            if st == "blocked" and x.get("stage") != "blocked":
                x["rec_t"] = 0                           # an obstacle: he hears it now
            if _stage(x, st, k, txt, now) == st:
                n += 1
                _klog("SYNC %s -> %s (%s)" % (x["id"], st, txt[:100]))
        return n
    return _mut(f)


def judge_tick(H, now=None, ask=None, limit=3):
    """the claims (his "kept", an answered promise, a recovery message) judged by MEANING against what reached them"""
    now = now or time.time()
    todo = [dict(x) for x in _load()["items"] if x["status"] == "open" and x.get("judge") and float(x["judge"].get("t") or 0) <= now][:limit]
    if not todo:
        return []
    if ask is None:
        import robot_warm as W
        ask = lambda s, u: W.ask_json(s, u, models=("haiku", "sonnet"), timeout=50, log=os.path.join(HERE, "kino_commit.log"), warm=False)
    out = []
    for x in todo:
        jd = x["judge"]
        try:
            c = H["chat"](x["cid"]) or {}
        except Exception:
            c = {}
        A = [m for m in c.get("msgs") or [] if m.get("role") in ("ai", "result", "user") and float(m.get("t") or 0) > float(jd.get("since") or x["t"]) - 2
             and (str(m.get("text") or "").strip() or m.get("file") or m.get("files"))][-8:]
        M = [m for m in A if m.get("role") != "user"]   # what reached THEM (their own words only help read a call-off)
        res = None
        if A:
            body = "\n".join("- %s: %s%s" % ("THEM" if m.get("role") == "user" else "KINO", str(m.get("text") or "")[:500].replace("\n", " "),
                                         (" [file: %s]" % ", ".join(str(f.get("name") if isinstance(f, dict) else f) for f in
                                                                    (m.get("files") or [m.get("file")]) if f)) if (m.get("file") or m.get("files")) else "")
                             for m in A)
            try:
                res = ask(DELIVER_JUDGE, "PROMISE: %s%s\nMESSAGES THAT REACHED THEM AFTER IT:\n%s" % (
                    x["what"], ("\nDONE WHEN: " + x["done_when"]) if x.get("done_when") else "", body[:3000]))
            except Exception:
                res = None
            if not isinstance(res, dict) or not isinstance(res.get("delivered"), bool):
                res = None                               # the reading failed: tried again later, nothing decided
        out.append((x["id"], res))

        def f(d, x=x, res=res, M=M):
            y = next((y for y in d["items"] if y["id"] == x["id"]), None)
            if y is None or y["status"] != "open" or not y.get("judge"):
                return
            j_ = y["judge"]
            if res is None:
                j_["n"] = int(j_.get("n") or 0) + 1
                if not M and (j_.get("src") == "pre-check" or j_["n"] >= len(JUDGE_GAP_S)):
                    y.pop("judge", None)                 # nothing reached them: recovery will bring it back
                    _klog("JUDGE %s nothing reached them after the claim (%s)" % (y["id"], j_.get("src")))
                elif (j_.get("src") == "pre-check" and j_["n"] >= 2) or j_["n"] >= len(JUDGE_GAP_S) + 2:
                    y.pop("judge", None)                 # 12-10: the model cannot read it - the word must not wait on the model:
                    _klog("JUDGE %s unreadable %d times (%s) - back on the recovery ladder" % (y["id"], j_["n"], j_.get("src")))
                else:
                    j_["t"] = now + JUDGE_GAP_S[min(j_["n"], len(JUDGE_GAP_S) - 1)]
                return
            why = " ".join(str(res.get("why") or "").split())[:100]
            last = str(M[-1].get("text") or "")[:120].replace("\n", " ") if M else ""
            if res.get("called_off") and not res["delivered"]:
                # 12-10 (full-chain run: "forget the plumber, my neighbour fixed it" -> the word stayed owed, its job ran on,
                # a day later he was told it was late): THEY called it off - released, and its work is stopped (below)
                _ev(y, "released", "they called it off: %s" % why, now)
                _stage(y, "cancelled", "released", "they called it off: %s" % why, now)
                if (y.get("exec") or {}).get("type") == "job" and y["exec"].get("id"):
                    stop.append(y["exec"]["id"])
                y.pop("judge", None)
                return
            if res["delivered"]:
                _ev(y, "delivered", "judged: %s | %s" % (why, last), now)
                _stage(y, "informed", "informed", "the result reached them in the chat (%s)" % j_.get("src"), now)
            elif res.get("told_cannot"):
                _ev(y, "told", "told it will not be done: %s | %s" % (why, last), now)
                if res.get("partial"):
                    _ev(y, "partial", why, now)
                _stage(y, "failed", None, "could not deliver, they were told: %s" % why, now)
            elif res.get("told_delay"):
                _ev(y, "told", "told it is late: %s | %s" % (why, last), now)
                try:
                    nm = max(30, min(14 * 1440, int(res.get("new_minutes") or 1440)))
                except Exception:
                    nm = 1440
                y["due"] = now + nm * 60
                y["rec"], y["rec_t"], y["resched"] = 0, None, int(y.get("resched") or 0) + 1   # the ladder starts again at the new time
                _stage(y, "rescheduled", None, "new time given: %s" % why, now)
            else:
                if res.get("partial"):
                    _ev(y, "partial", "%s | %s" % (why, last), now)
                _klog("JUDGE %s not delivered (%s): %s" % (y["id"], j_.get("src"), why))
            y.pop("judge", None)
        stop = []
        _mut(f)
        for mid in stop:                                 # outside the ledger lock (no nested locks)
            try:
                (H.get("stop_job") or _stop_job)(mid, "closed from the chat: they said stop (the promise was called off)")
            except Exception as e:
                _klog("JUDGE could not stop job %s: %r" % (mid, e))
    return out


def _stop_job(mid, why):
    import kino_missions as KM
    m = KM.get(mid)
    if m and m.get("status") in KM.OPEN:
        KM.update(mid, status="cancelled", note=why)


EXEC_LATE_H = 24                 # a job / reminder / step still running or waiting a day past its time: he hears it (ladder)
DELIVERED_UNTOLD_H = 3          # done but the result has not reached them for 3 h: he hears it (a notify word needs the telling)
REC_CHAT_GAP_S = 600             # one recovery message per chat per 10 min, carrying up to 3 owed words (no pile of pings)
REC_PER_EVENT = 3


def recover_tick(H, now=None):
    """an open word that is overdue (no executor, or its executor stuck) is brought back to him - at its time, then with a
    widening gap - never closed by the clock. One event per chat (up to 3 words); the next messages are judged
    (judge_tick). H: event(cid, uid, text) -> the ids brought back"""
    now = now or time.time()
    send = {}

    def f(d):
        hot = {x["cid"] for x in d["items"] if now - float(x.get("rec_t") or 0) < REC_CHAT_GAP_S}
        for x in d["items"]:
            if x["status"] != "open" or x.get("dup_of") or x.get("uid") in (None, ""):
                continue
            st = x.get("stage") or "recognised"
            untold = False
            if st in ("needs_yes",):
                if now - float(x["t"]) > NO_YES_DAYS * 86400:
                    _stage(x, "cancelled", "no_yes", "their yes / payment never came in %d days - the offer stands no more" % NO_YES_DAYS, now)
                continue
            if st in ("in_progress", "delivered", "verified", "waiting") and (x.get("exec") or {}).get("type") in ("job", "docjob", "reminder", "step"):
                dt = max([float(e.get("t") or 0) for e in x.get("ev") or [] if e.get("k") == "delivered"] or [0])
                stale = st in ("in_progress", "waiting") and now > float(x.get("due") or x["t"]) + EXEC_LATE_H * 3600
                if stale:                                 # 12-10: its executor holds it a day past its time - he looks into the delay
                    if x.get("judge"):
                        continue
                    if not x.get("prechk_s"):              # 12-10: first read the chat quietly (delivered? called off by them?)
                        x["prechk_s"] = x["prechk"] = int(now)
                        x["judge"] = {"since": float(x["t"]) - 5, "src": "pre-check", "t": now, "n": 0}
                        continue
                    if not any(e.get("k") == "obstacle" for e in x.get("ev") or []):
                        _ev(x, "obstacle", "still %s a day after the time you gave" % ("waiting" if st == "waiting" else "running"), now)
                    untold = True
                elif not (st in ("delivered", "verified") and dt and now - dt > DELIVERED_UNTOLD_H * 3600):
                    continue                              # its executor owns it (a late job: risk_tick tells him)
                elif x.get("judge"):
                    continue
                elif not x.get("prechk_d"):               # done, no landing proof: first read the chat - maybe it did reach them
                    x["prechk_d"] = x["prechk"] = int(now)
                    x["judge"] = {"since": float(x["t"]) - 5, "src": "pre-check", "t": now, "n": 0}
                    continue
                else:
                    untold = True
                    if not any(e.get("k") == "obstacle" and e.get("t", 0) >= dt for e in x.get("ev") or []):
                        _ev(x, "obstacle", "the work is done but the result never reached them", now)
            if x["kind"] in ("test", "build") and st != "blocked":
                continue                                  # tick() checks those by their own evidence
            if x.get("judge"):
                continue                                  # a claim is being judged
            due = float(x.get("due") or x["t"]) + 60 * GRACE_MIN.get(x["kind"], 30)
            if (st != "blocked" or x.get("resched")) and not untold and now < due:
                continue                                  # (a new time he gave them is kept, even while its job is stuck)
            r = int(x.get("rec") or 0)
            if r == 0 and not x.get("prechk"):            # first, quietly: did the result already reach them? (no needless ping)
                x["prechk"] = int(now)
                x["judge"] = {"since": float(x["t"]) - 5, "src": "pre-check", "t": now, "n": 0}
                continue
            gap = REC_GAP_H[min(r, len(REC_GAP_H) - 1)] * 3600
            if x.get("rec_t") is not None and now - float(x.get("rec_t") or 0) < gap:
                continue
            if x["cid"] in hot or len(send.get(x["cid"], [])) >= REC_PER_EVENT:
                continue                                  # this chat already heard one lately: next tick
            x["rec"], x["rec_t"] = r + 1, now
            x["judge"] = {"since": now, "src": "recovery %d" % (r + 1), "t": now + 120, "n": 0}
            if st not in ("blocked", "delivered", "verified") and not untold:   # (an executor's word keeps its stage)
                _stage(x, "blocked", "obstacle", "its time passed with nothing delivered", now)
            send.setdefault(x["cid"], []).append(dict(x))
        for c_ in list(send):
            hot.add(c_)
    _mut(f)
    out = []
    for cid, X in send.items():
        L = []
        for x in X:
            obst = next((e["x"] for e in reversed(x.get("ev") or []) if e.get("k") == "obstacle"), "its time passed")
            part = next((e["x"] for e in reversed(x.get("ev") or []) if e.get("k") == "partial"), "")
            late = now - float(x.get("due") or x["t"])
            L.append("- %s you told them you would \"%s\"%s. Not done - %s%s.%s (reminder %d)" % (
                _ago(now - float(x["t"]), "en"), x["what"], (" (done when: %s)" % x["done_when"]) if x.get("done_when") else "",
                obst[:160], ("; part already given: %s" % part[:100]) if part else "",
                (" %s past the time you gave." % _in(late)) if late > 0 else "", int(x["rec"])))
        NL = chr(10)
        txt = ("YOUR WORD IS OWED (the app's ledger, not a feeling):" + NL + "%s" + NL + "Now, in this order: what you can do now, DO it (with the "
               "tool or act that really does it, #mission for work that takes time). For the rest, tell them plainly what is in the "
               "way, give whatever useful part you already have, and a realistic new time or another way. What truly cannot be "
               "done: say so and why - that closes it honestly. No apology loop, no new empty promise.") % NL.join(L)
        try:
            H["event"](cid, X[0]["uid"], txt)
            _klog("RECOVER %s -> one event (%s)" % (",".join("%s#%d" % (x["id"], x["rec"]) for x in X), X[0]["what"][:80]))
            out += [x["id"] for x in X]
        except Exception as e:
            _klog("RECOVER %s event failed %r - tried again at the next gap" % (cid, e))
    return out


WORK_JUDGE = """You read ONE promise that Kino (an AI friend who also does real work for people) made in a chat, and the message it
came from. Is it REAL WORK he owes this person - something to produce, change, find, send, publish or check in the world for
them (a page to put online, a design, a search, a message to a business, a document)? Or is it conversational - a joke, a
playful tease, a feeling, a promise about the conversation itself ("tonight you get the original bubble" said in fun, "I'll
tell you more later")? A promise to TELL them when some work of his for them is done ("I'll tell you when your logo is online",
"I'll let you know once the prices are up") IS real work: that work is what is owed. A promise to tell them about something
outside his own work (someone else's answer, a market move, a delivery by others, a trading-robot test result - that has its
own check) is not. Any language.
Separately: is it still a REAL COMMITMENT to this person even if it is not work - something he must come back with in the chat
("I'll think about a better way for you", "I'll come back to you with an idea tomorrow", "I'll tell you when they answer")? A joke,
a tease, a feeling, encouragement, a maybe or a plan he only thought of is not ("owed": false).
JSON only: {"work": true or false, "owed": true or false, "why": "few words"}"""
LINK_AFTER_S = 90                # the reply's own path (harvest) turns a promise into a job first; only what it left is read
LINK_RETRY_S = 1800              # the reading failed: tried again after this, then a widening gap - never given up (12-10)
_LINK = {"busy": False}


def _klog(line):
    try:
        with io.open(os.path.join(HERE, "kino_commit.log"), "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), str(line)[:500]))
    except Exception:
        pass


def _board_step(uid, what):
    """a step of this person's plan (kino_board) that IS this promise, by meaning -> {ref "bid/sid", status, mission} or None"""
    import kino_board as KB
    import kino_recall as KR
    C = [(it, s_) for it in KB.items(uid) for s_ in it.get("plan") or []
         if s_.get("by") in ("kino", "provider") and s_.get("status") not in ("done", "skipped") and s_.get("sid")]
    if not C:
        return None
    sims = KR.similar(what, [s_["step"] for _, s_ in C])
    if not sims:
        return None
    i = max(range(len(C)), key=lambda k: sims[k])
    bar = getattr(KR, "ALIKE", 0.8)
    if sims[i] < bar:
        return None
    it, s_ = C[i]
    return {"ref": "%s/%s" % (it["id"], s_["sid"]), "status": s_.get("status"), "mission": s_.get("mission")}


def link_words(now=None, ask=None, admit=None, limit=2, board_step=None):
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
            if x.get("link") or x.get("exec") or x.get("stage") in ("needs_yes", "waiting") or now - float(x["t"]) < LINK_AFTER_S \
                    or now - float(x.get("link_try_t") or 0) < LINK_RETRY_S * (2 ** min(int(x.get("link_tries") or 0), 5)):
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
            _mut(lambda d, i=x["id"], w=why: [(y.update(link="not work", link_why=w), _stage(y, "waiting", "linked", "his word to tell them: " + w, now))
                                              for y in d["items"] if y["id"] == i])
            _klog("LINK %s tell, not his work (%s) - stays his word: %s" % (x["id"], why, x["what"][:100]))
            out.append((x["id"], "tell kept open"))
            continue
        if not j["work"] and j.get("owed") is True:      # 12-10 (owner: "I'll think about a better solution" is a word too):
            link(x["id"], "talk", x["cid"], why="his word in the chat: " + why, now=now)   # kept by saying it - the ledger brings it back
            _klog("LINK %s owed in the talk (%s): %s" % (x["id"], why, x["what"][:100]))
            out.append((x["id"], "talk"))
            continue
        if not j["work"]:
            resolve(x["cid"], x["id"], "released", "not a commitment: %s" % why, now=now)
            _mut(lambda d, i=x["id"]: [y.update(link="not work") for y in d["items"] if y["id"] == i])
            try:                               # 12-16: one verdict - the capacity queue drops the same words
                __import__("kino_missions").pend_withdraw(x.get("uid"), x.get("cid"), x.get("what"), "not a commitment")
            except Exception:
                pass
            _klog("LINK %s NOT WORK (%s): %s" % (x["id"], why, x["what"][:100]))
            out.append((x["id"], "not work"))
            continue
        st_ = None
        try:                                   # 2026-12-10: a step of their own plan that is exactly this -> linked to it
            st_ = (board_step or _board_step)(x["uid"], x["what"])
        except Exception:
            st_ = None
        if st_:
            if st_.get("mission"):
                link(x["id"], "job", st_["mission"], why="plan step %s" % st_["ref"], now=now)
            else:
                link(x["id"], "step", st_["ref"], stage="needs_yes" if st_.get("status") == "needs_yes" else "in_progress", now=now)
            _klog("LINK %s -> plan step %s: %s" % (x["id"], st_["ref"], x["what"][:100]))
            out.append((x["id"], "step " + st_["ref"]))
            continue
        try:
            import kino_missions as KM
            mine = sorted(KM.for_uid(x["uid"]), key=lambda m: float(m.get("t") or 0))
            lang = (mine[-1].get("lang") if mine else "") or "fr"
            name = (mine[-1].get("name") if mine else "") or ""
            r = (admit or KM.admit)(x["uid"], x["cid"], x["what"], name=name, lang=lang, deadline=_hard_due(x))
        except Exception as e:
            r = {"ok": False, "why": "job system error %r" % e}
        if r.get("ok") and r.get("mid"):
            try:
                KM.promised_by(r["mid"], _hard_due(x))
                _adopt_job_due(x, r["mid"])
            except Exception:
                pass
            link(x["id"], "job", r["mid"], why="joined" if r.get("joined") else "", now=now)
            _klog("LINK %s WORK -> job %s (%s): %s" % (x["id"], r["mid"], "joined" if r.get("joined") else "new", x["what"][:100]))
            out.append((x["id"], r["mid"]))
        elif r.get("pending"):                 # the time is being confirmed: read again later
            # 2026-12-10 (owner e2e test): two words for the one job still waiting for its time ("the comparison of 5 to 10
            # bakers" and "send the comparison she asked for") showed as two promises. The job door answers the same
            # waiting key for the same job (by meaning) -> the second word is a duplicate of the first.
            pk = r.get("key")
            if pk:
                def _pk(d, xid=x["id"], u=x["uid"]):
                    me = next((y for y in d["items"] if y["id"] == xid), None)
                    if me is None or me.get("dup_of"):
                        return
                    me["pend_key"] = pk
                    first = next((y for y in d["items"] if y is not me and y.get("uid") == u and y["status"] == "open"
                                  and y.get("pend_key") == pk and not y.get("dup_of")), None)
                    if first is not None:
                        me["dup_of"] = first["id"]
                        if me.get("notify"):
                            first["notify"] = True
                _mut(_pk)
            _klog("LINK %s WORK, job pending (%s)" % (x["id"], r.get("why")))
            out.append((x["id"], "pending"))
        else:                                  # no job can take it: blocked NOW - he tells them honestly, with another way
            _refused(x["id"], str(r.get("why"))[:160], now)
            _klog("LINK %s WORK but not opened: %s" % (x["id"], r.get("why")))
            out.append((x["id"], "refused"))
    return out


_MIG = {"done": False}
_JUDGE = {"busy": False}


def _told_pending(cid_id, now=None):
    """an obstacle event just went to him: his next messages are judged, the recovery waits its first gap"""
    now = now or time.time()

    def f(d):
        for y in d["items"]:
            if y["id"] == cid_id and y["status"] == "open":
                y["rec"], y["rec_t"] = max(1, int(y.get("rec") or 0)), now
                y["judge"] = {"since": now, "src": "obstacle event", "t": now + 120, "n": 0}
    _mut(f)


def _judge_bg(H):
    if _JUDGE["busy"]:
        return
    if not any(x.get("judge") and float(x["judge"].get("t") or 0) <= time.time() for x in open_for()):
        return
    _JUDGE["busy"] = True

    def run():
        try:
            judge_tick(H)
        except Exception as e:
            _klog("JUDGE failed %r" % e)
        finally:
            _JUDGE["busy"] = False
    threading.Thread(target=run, daemon=True).start()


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


def tick(H, now=None):
    """every minute from the server: test and build commitments past due are verified - evidence = kept, a second try when
    there was none, then BROKEN and Kino is told to say so. H adds: event(cid, uid, text), building(cid)"""
    now = now or time.time()
    if not _MIG["done"]:
        try:
            _MIG["done"] = True
            n = migrate(now)
            if n:
                _klog("MIGRATE %d records into the lifecycle" % n)
        except Exception as e:
            _klog("MIGRATE failed %r" % e)
    try:                                                  # 2026-12-10: every linked word takes its executor's state
        sync_exec(now, H.get("readers"))
    except Exception as e:
        _klog("SYNC failed %r" % e)
    try:                                                  # 2026-12-09: spoken work promises get an executor (own thread)
        if os.path.normcase(os.path.abspath(LEDGER)) == os.path.normcase(os.path.join(HERE, "kino_commitments.json")):
            _link_bg()
            _judge_bg(H)
    except Exception:
        pass
    try:                                                  # 2026-12-10: nothing lapses - an owed word comes back to him
        recover_tick(H, now)
    except Exception as e:
        _klog("RECOVER failed %r" % e)
    try:
        risk_tick(H, now)
    except Exception:
        pass
    for x in open_for():
        if x["kind"] == "tell" and not x.get("exec") and x.get("stage") != "waiting":   # a robot-test word (its executor/link own the others)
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
                elif _robot and now > x["due"] and not _tst.get("state") in ("queued", "running") and x.get("stage") != "blocked":
                    resolve(x["cid"], x["id"], "broken", "no result, no test running after the due time")
            except Exception:
                pass
            continue
        if x["kind"] not in ("test", "build") or now < x["due"] or x.get("stage") in ("needs_yes", "blocked", "waiting"):
            continue                                      # 12-10: their yes first / the recovery owns a blocked one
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
                resolve(x["cid"], x["id"], "needs_yes", "waits for their payment")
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
                    resolve(x["cid"], x["id"], "needs_yes", "waits for their votes on the moments")
                    continue
                _bump(x["id"])
                def _later(d, x=x):
                    for y in d["items"]:
                        if y["id"] == x["id"]:
                            y["due"] = now + 180
                _mut(_later)
                continue
            resolve(x["cid"], x["id"], "broken", "no evidence after 2 tries")
            _told_pending(x["id"], now)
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
            # 2026-12-10: a word linked to a job is that job's work (counted once, below); a duplicate or a word waiting
            # for their yes / for the world costs no work today
            if (x["status"] == "open" and x["kind"] in ("check", "other") and not x.get("exec") and not x.get("dup_of")
                    and x.get("stage") not in ("needs_yes", "waiting")):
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
            # 2026-12-15 (First Cash audit): a piece more than a week late, or a test account's piece more than a day late,
            # no longer holds today's room back (it stays in his book and his prompt - only the reserve skips it)
            import kino_state as _kst
            _now = time.time()

            def _holds(r):
                late = _now - (r["by"] or r["when"])
                return late < (86400 if _kst.is_test_uid(r.get("uid") or "") else 7 * 86400)
            n = int(sum(r["steps"] for r in book() if (r["by"] or r["when"]) < _h and _holds(r)) * RECOVERY + 0.999)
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
    # 2026-12-10 (customer test 3, watch): one person with 5 open words got 5 risk events in 7 minutes WHILE she was talking
    # to him; each ran an extra turn beside the normal one, and one wrote a second price (8.99, "pay after") over the card
    # just made (9, pay first). Now: one event per chat (all its short items together), and none while the person spoke in
    # the last 15 minutes - his normal turns already carry the work book ("It does NOT all fit"); it fires once they go quiet.
    day, n, by_cid = time.strftime("%Y-%m-%d", time.gmtime(now)), 0, {}
    for r in L["short"]:
        if r["by"] and r.get("cid") and r.get("uid"):     # no time given: nothing said is being broken
            by_cid.setdefault(r["cid"], []).append(r)
    for cid, rows in by_cid.items():
        try:
            c = (H.get("chat") or (lambda _c: None))(cid) or {}
            last_user = max([float(m.get("t") or 0) for m in (c.get("msgs") or [])[-40:] if m.get("role") == "user"] or [0])
        except Exception:
            last_user = 0
        if now - last_user < 900:
            continue                                      # live conversation: not marked, so it comes back when they go quiet
        new_rows = []
        for r in rows:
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
            if told[0]:
                new_rows.append(r)
        if not new_rows:
            continue
        n += 1
        parts = []
        for r in new_rows:
            late = r["by"] < now
            parts.append("\"%s\" - you said a time for it (%s) and %s" % (
                r["what"], ("%s ago" % _in(now - r["by"])) if late else ("in %s" % _in(r["by"] - now)),
                "it has passed with the work still open" if late else ("at the pace your work really has, behind what you owe "
                "before it, it would be finished in about %s" % _in(r.get("eta", now) - now))))
        H["event"](cid, new_rows[0]["uid"], "YOUR WORD IS AT RISK (the app's count, not a feeling): %s. Your day has about %d steps "
                   "of work left, and it starts again in %s. Before anything else: is there another way to get them what they need "
                   "(a smaller first piece now, a different route, someone else's hands)? Then tell them now, plainly: what is "
                   "true, the real time, what you do instead. They hear it from you, not from the silence."
                   % ("; ".join(parts), L["room"], _in(L["back_s"])))
    return n


def resolve_work(cid, what, kept, how=""):
    """the promise watcher (the chat's "work" tray) answered or dropped a promise. 2026-12-10: an answer is a CLAIM, judged by
    meaning against what reached them (it was "kept" as soon as he said anything); a drop is an obstacle - the recovery
    brings it back, never "broken" in silence"""
    try:
        if kept:
            claim(cid, what, how or "promise event answered", since=time.time() - 120)
        else:
            def f(d):
                x = _find(d, cid, what)
                if x is not None:
                    _stage(x, "blocked", "obstacle", how or "promise dropped / not answered")
                    x["rec"] = max(1, int(x.get("rec") or 0))
                    x["rec_t"] = time.time()
            _mut(f)
    except Exception:
        pass
