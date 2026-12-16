"""kino_board.py (2026-12-06, owner: "he does not demonstrate the 'je m'en occupe' motto he is supposed to be" + ChatGPT review
of a member's chat: work, money, a small business that needs clients, a product idea, admin papers -
Kino answered each message well and moved NONE of it forward).

A person's life needs, held the way a friend who "takes care of it" holds them: noticed -> proposed -> accepted -> doing ->
done -> verified (or dropped). The intuition (kino_read) notices a need in the talk - said or only implied, any field, any
language - and what Kino could concretely move; the mind sees the open ones on every turn and moves them with real acts;
"done" needs evidence that is really in the chat (a file, a link, a mission, a search result shown), otherwise it stays
"attempted". One file per Kino, keyed by member: a member's needs are never shown in anyone else's chat.

Statuses live in the data, never in word lists: the model reads meaning, this module keeps the ledger honest.
"""
import os, time, re

import kino_state

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.join(HERE, "kino_board.json")
OPEN = ("noticed", "proposed", "accepted", "doing", "attempted")
ALL = OPEN + ("done", "verified", "dropped")
ROADS = ("now_free", "ask_first", "paid", "not_kino")
MAX_ITEMS = 12
# 2026-12-10 (owner: "Automatic Project Organisation and Management"): how big a matter is, judged by meaning (the reading and
# the planner), never by words: a passing chat, an ongoing topic, a single job, or a real multi-step PROJECT. Projects are the
# same board items - one record - shown in the member's Projects panel and never trimmed away like small needs.
SCALES = ("chat", "topic", "mission", "project")
AREAS = ("business", "work", "home", "family", "personal", "education", "health", "money", "creative", "travel", "other")
MAX_PROJECTS = 40


def _clean(x, n=200):
    return " ".join(str(x or "").split())[:n]


def _key(x):
    return re.sub(r"[^a-z0-9]+", "-", _clean(x, 60).lower()).strip("-")[:40]


def items(uid, open_only=False):
    d = kino_state.read(BOARD, default=dict) or {}
    L = list((d.get(uid) or {}).get("items") or [])
    return [x for x in L if x.get("status") in OPEN] if open_only else L


def note(uid, need, now=None):
    """the intuition noticed a need: {"key","need","could","road"} -> new item or refreshed one; returns its id or None"""
    if not isinstance(need, dict):
        return None
    k, what = _key(need.get("key") or need.get("need")), _clean(need.get("need"), 200)
    if len(k) < 3 or len(what) < 4:
        return None
    road = str(need.get("road") or "").strip().lower()
    road = road if road in ROADS else "ask_first"
    now = now or time.time()
    out = []

    def f(d):
        u = d.setdefault(uid, {})
        L = u.setdefault("items", [])
        it = next((x for x in L if x.get("key") == k), None)
        if it is None:
            n = int(u.get("n") or 0) + 1
            u["n"] = n
            it = {"id": "b%d" % n, "key": k, "need": what, "could": _clean(need.get("could"), 240), "road": road,
                  "status": "noticed", "t": now, "tu": now, "log": [[int(now), "noticed", ""]]}
            L.append(it)
        else:
            if it.get("status") in ("done", "verified", "dropped") and now - float(it.get("tu") or 0) > 7 * 86400:
                it["status"] = "noticed"           # the same need back weeks later: open again
                it.setdefault("log", []).append([int(now), "noticed", "came back"])
            it["need"] = what or it["need"]
            if _clean(need.get("could")):
                it["could"] = _clean(need.get("could"), 240)
            it["road"] = road
            it["seen"] = now
        if _clean(need.get("goal")) and not it.get("goal"):
            it["goal"] = _clean(need.get("goal"), 200)    # 2026-12-10: what they are ultimately after
        _scale_set(it, need, now)
        _trim(L)
        out.append(it["id"])
    kino_state.update(BOARD, f, default=dict)
    return out[0] if out else None


def _scale_set(it, j, now):
    """the reading's / planner's judgement of how big the matter is. A person's own word on it (made it a project, or said it
    is not one) is never overridden by a judgement; a project is not demoted by one passing reading."""
    sc = str(j.get("scale") or "").strip().lower()
    if sc in SCALES and it.get("scale_by") != "them":
        if not (it.get("scale") == "project" and sc in ("chat", "topic")):
            if sc == "project" and it.get("scale") != "project":
                it["proj_t"] = now
            it["scale"] = sc
    if _clean(j.get("name")) and not it.get("name_by"):
        it["name"] = _clean(j.get("name"), 60)
    ar = str(j.get("area") or "").strip().lower()             # 2026-12-10 (owner liked "Business · 4 of 10"): the model's
    if ar in AREAS and not it.get("area_by"):                  # judgement of the life area, shown on the project card
        it["area"] = ar
    dl = j.get("deadline")
    if isinstance(dl, dict) and dl.get("said_by_them") is True:
        t = _date_t(dl.get("date"))
        if t:
            it["due"], it["due_src"] = t, "they said"     # a deadline only when THEY gave one - never invented


def _date_t(v):
    try:
        return time.mktime(time.strptime(str(v or "").strip()[:10], "%Y-%m-%d")) + 18 * 3600
    except Exception:
        return 0


def _trim(L):
    """keep every open item and every project (up to MAX_PROJECTS), then the most recent closed small needs"""
    small = [x for x in L if x.get("scale") != "project"]
    if len(small) > MAX_ITEMS:
        small.sort(key=lambda x: (x.get("status") in OPEN, float(x.get("tu") or 0)))
        gone = {id(x) for x in small[:len(small) - MAX_ITEMS]}
        L[:] = [x for x in L if id(x) not in gone]
    pj = [x for x in L if x.get("scale") == "project"]
    if len(pj) > MAX_PROJECTS:
        pj.sort(key=lambda x: (x.get("status") in OPEN and not x.get("archived"), float(x.get("tu") or 0)))
        gone = {id(x) for x in pj[:len(pj) - MAX_PROJECTS]}
        L[:] = [x for x in L if id(x) not in gone]


def _evidence_in_chat(chat, since):
    """what in the chat, after `since`, shows real work delivered: files, PDFs, links, cards, missions, a search shown"""
    ev = []
    for m in (chat or {}).get("msgs") or []:
        if float(m.get("t") or 0) < since:
            continue
        if m.get("role") == "ai":
            if m.get("file") or m.get("files"):
                ev.append("file")
            if m.get("media"):
                ev.append("link")
            if re.search(r"https?://", str(m.get("text") or "")):
                ev.append("link")
        elif m.get("role") in ("file", "pay", "job", "opts", "cards", "choice", "gig"):
            ev.append(m.get("role"))
    return ev


def move(uid, bid, status, evidence="", chat=None, by="kino"):
    """change an item's status. "done"/"verified" by Kino need evidence actually in the chat since the item was opened -
    a claim alone becomes "attempted" (planned / attempted / completed / verified are never confused)"""
    status = str(status or "").strip().lower()
    if status not in ALL and status not in STEP_ST:
        return None
    now = time.time()
    res = []

    _sm = re.match(r"^(b\d+)\.(\d+)$", str(bid or "").strip())
    _mid = re.search(r"\bm[0-9a-f]{8}\b", str(evidence or "")) if _sm else None
    _mok = False
    if _mid:                                        # read the job BEFORE taking the board's lock (never two locks at once)
        try:
            import kino_missions as KM
            _mok = (KM.get(_mid.group(0)) or {}).get("uid") == uid
        except Exception:
            _mok = False

    def f(d):
        u = d.get(uid) or {}
        if _sm:                                     # 2026-12-10: one step of the item's plan
            it = next((x for x in u.get("items") or [] if x.get("id") == _sm.group(1)), None)
            if it is not None:
                if _mok:
                    _link_step(it, int(_sm.group(2)), _mid.group(0))
                r = _step_move(it, int(_sm.group(2)), status, _clean(evidence, 240), chat, by, now)
                if r:
                    res.append(r)
            return
        it = next((x for x in u.get("items") or [] if x.get("id") == bid or x.get("key") == _key(bid)), None)
        if it is None:
            return
        st, note_ = status, _clean(evidence, 240)
        if by == "kino" and st in ("done", "verified"):
            ev = _evidence_in_chat(chat, float(it.get("t") or 0)) if chat else []
            if not ev and not re.search(r"https?://", note_):
                st, note_ = "attempted", ("(no proof in the chat yet) " + note_).strip()
            elif st == "verified":
                st = "done"                         # only the person confirms "verified" (by="them")
        if st not in ALL:
            return
        if by == "them" and st == "accepted":       # 2026-12-10: their yes to the plan opens its consent points
            for s_ in it.get("plan") or []:
                s_.pop("sugg", None)
                if s_.get("status") == "needs_yes" and not s_.get("cost"):   # a priced step waits for the payment itself
                    s_["yes"] = int(now)
                    s_["status"] = "todo"
        it["status"], it["tu"] = st, now
        if note_:
            it["evidence"] = note_
        it.setdefault("log", []).append([int(now), st, note_[:120]])
        it["log"] = it["log"][-8:]
        res.append((it["id"], st))
    kino_state.update(BOARD, f, default=dict)
    return res[0] if res else None


def has_open(uid):
    return bool(items(uid, open_only=True))


_ROAD_FR = {"now_free": "gratuit, faisable maintenant", "ask_first": "demande-lui d'abord", "paid": "travail payant (proposé une fois)",
            "not_kino": "pas pour toi - oriente"}
_ROAD_EN = {"now_free": "free, doable now", "ask_first": "ask them first", "paid": "paid work (offered once)",
            "not_kino": "not yours - point them on"}


def block(uid, lang="fr"):
    """the open needs for the mind's prompt (only this member's)"""
    L = items(uid)
    op = [x for x in L if x.get("status") in OPEN]
    held = [x for x in op if x.get("paused") or x.get("archived")]
    op = [x for x in op if x not in held]
    done = [x for x in L if x.get("status") in ("done", "verified") and not x.get("archived")][-3:]
    if not op and not done:
        return ""
    en = lang == "en"
    R = _ROAD_EN if en else _ROAD_FR
    now = time.time()
    fb = focused(uid)
    op.sort(key=lambda x: (x.get("id") == fb, x.get("scale") == "project", float(x.get("tu") or 0)))
    lines = []
    for x in op[-6:]:
        if x.get("id") == fb:
            lines.append("- >>> THEY JUST OPENED THIS PROJECT FROM THEIR PROJECTS PANEL to continue it with you - pick it up "
                         "where it stands, no recap of everything:")
        if x.get("scale") == "project":
            lines.append("  PROJECT \"%s\"%s%s" % (x.get("name") or x.get("need"),
                         (" - their deadline %s%s" % (time.strftime("%d/%m", time.localtime(x["due"])), " (PASSED)" if x["due"] < now else ""))
                         if x.get("due") else "",
                         " - follow-ups OFF (they asked): never bring it up first" if x.get("follow", True) is False else ""))
        age = (now - float(x.get("tu") or x.get("t") or now)) / 3600
        lines.append("- %s [%s, %s, %s] %s%s%s" % (
            x["id"], LEVEL_EN.get(x.get("status"), x.get("status")), R.get(x.get("road"), ""),
            ("%dh" % age) if age < 48 else ("%dd" % (age / 24)), x.get("need"),
            ((" -> you could: " if en else " -> tu pourrais : ") + x["could"]) if x.get("could") and not x.get("plan") else "",
            ((" (last: " if en else " (dernier : ") + x["evidence"] + ")") if x.get("evidence") else ""))
        if x.get("goal"):
            lines.append("    what they are really after: " + x["goal"])
        P = x.get("plan") or []
        if P:
            nx = {s_["n"] for s_ in next_steps(x)}
            dn = sum(1 for s_ in P if s_.get("status") in ("done", "skipped"))
            lines.append("    plan (%d/%d steps done):" % (dn, len(P)))
            for s_ in P:
                if s_.get("status") in ("done", "skipped") and s_["n"] < max(nx or {0}) - 1:
                    continue
                if s_.get("status") == "skipped" and s_.get("why") == "no longer needed":
                    continue
                lines.append("      %s.%d %s - by %s [%s%s%s%s%s]%s" % (
                    x["id"], s_["n"], s_["step"], s_["by"], s_["status"], ", NEXT" if s_["n"] in nx else "",
                    ", new - not agreed yet" if s_.get("sugg") else "",
                    (", job %s" % s_["mission"]) if s_.get("mission") else "",
                    (", paid job %s EUR (catalogue) - an optional expense until they pay" % s_["cost"]["eur"])
                    if s_.get("cost") and not s_.get("mission") else "",
                    (" " + s_["why"]) if s_.get("why") else ""))
                if s_.get("due") and s_.get("status") not in ("done", "skipped") and s_["due"] < now:
                    lines.append("        LATE: their date for it was %s" % time.strftime("%d/%m", time.localtime(s_["due"])))
        for a in (x.get("ahead") or [])[:2]:
            lines.append("    ahead (they may not see it yet): " + a)
    for x in done:
        lines.append("- %s [%s] %s%s" % (x["id"], x.get("status"), x.get("need"),
                                         (" - " + x["evidence"]) if x.get("evidence") else ""))
    if held:
        lines.append("- PAUSED or ARCHIVED by them (do not move these, do not bring them up; only if they do): " +
                     "; ".join(x.get("name") or x.get("need") for x in held[-4:]))
    head = ("THEIR LIFE AND WHAT YOU CAN MOVE (noticed by you in your talks - private to them; your 'I take care of it' list):\n" if en else
            "SA VIE ET CE QUE TU PEUX FAIRE AVANCER (repéré par toi dans vos échanges - privé, à lui seul ; ta liste « je m'en occupe ») :\n")
    how = ("How you hold it (like a friend who takes care of things, never a salesman): when the moment fits - not during an "
           "emotional moment, not every message - move ONE item a real step. A free step within reach is DONE in this same "
           "message with an act (#cherche, #pdf, #dessin, #mission, #rappel), not announced for later; 'ask first' items: one "
           "short concrete offer, once; paid items: say plainly it is a job and its price only when they want it off their "
           "hands. Then write on its own line #avance <id> <proposed|accepted|doing|done|dropped> | <what really happened> - "
           "'done' only when the result is in the chat (a file, a link, an answer found); a plan or a promise is not done. "
           "If they said no, it is #avance <id> dropped. Never recite this list to them." if en else
           "Comment tu la tiens (comme un ami qui s'en occupe, jamais un vendeur) : quand le moment s'y prête - pas pendant un "
           "moment d'émotion, pas à chaque message - fais avancer UN point d'un vrai pas. Un pas gratuit à ta portée est FAIT dans "
           "ce même message avec un acte (#cherche, #pdf, #dessin, #mission, #rappel), pas annoncé pour plus tard ; les points "
           "« demande d'abord » : une offre courte et concrète, une fois ; les points payants : dis simplement que c'est un travail "
           "et son prix seulement quand il veut s'en décharger. Puis écris sur sa propre ligne #avance <id> "
           "<proposed|accepted|doing|done|dropped> | <ce qui s'est vraiment passé> - 'done' seulement quand le résultat est dans "
           "la conversation (un fichier, un lien, une réponse trouvée) ; un plan ou une promesse n'est pas fait. S'il a dit non : "
           "#avance <id> dropped. Ne lui récite jamais cette liste.")
    plan_how = ("\nPLANS: an 'agreed plan' you ADVANCE yourself, step by step, without asking again - do the NEXT step that "
                "is yours when the talk allows, and mark it: #avance <id>.<step> done | <what is now in the chat>. Stop at a "
                "needs_yes step (money, sending in their name, anything that binds them): ask that one yes, plainly. A blocked "
                "step is not yours today - take its other road. An 'idea' is yours only: bring it when it is useful to THEM, "
                "never as a pitch. 'Ahead' points: mention one only when it is timely and you can say what to do about it. "
                "Never say a step is done, booked, sent or bought unless the proof is in the chat. A step 'by them' that is "
                "a question: ask it once - unanswered, go on with what you know and do not ask it again until they bring it "
                "up. The plan always waits for the person: when they are hurting or in a crisis, no step and no offer - be "
                "with them. Free first: offer a paid job only when the free way (you explain, they do it) is really not "
                "enough for them, or when they ask.")
    return head + "\n".join(lines) + "\n" + how + (plan_how if any(x.get("plan") or x.get("goal") for x in op) else "")


def reader_view(uid):
    """the short list the intuition sees, so it refreshes instead of duplicating and can read their yes / no"""
    L = items(uid)[-8:]
    return "; ".join("%s=%s [%s] %s" % (x["id"], x.get("key"), x.get("status"), _clean(x.get("need"), 80)) for x in L)


# 2026-12-06 (a member asked that Kino recognise her when Matsy speaks of her; ChatGPT review: "never assume owner status
# grants access to a member's confidential information"). What a member EXPLICITLY allows Matsy to know (#partage), and
# nothing else, is shown in the owner's chats. Stored per member, replaced when they say it again.
def share(uid, name, what, target="matsy"):
    what, name = _clean(what, 400), _clean(name, 60)
    if len(what) < 3 or str(target or "").strip().lower() != "matsy":
        return False

    def f(d):
        u = d.setdefault(uid, {})
        u["share"] = {"t": time.time(), "name": name or uid, "what": what}
    kino_state.update(BOARD, f, default=dict)
    return True


def unshare(uid):
    def f(d):
        (d.get(uid) or {}).pop("share", None)
    kino_state.update(BOARD, f, default=dict)


def shared_for_owner():
    d = kino_state.read(BOARD, default=dict) or {}
    L = [(u.get("share") or {}) for k, u in d.items() if isinstance(u, dict) and u.get("share")]
    L.sort(key=lambda x: -float(x.get("t") or 0))
    return "\n".join("- %s (%s) : %s" % (x.get("name"), time.strftime("%d/%m", time.gmtime(float(x.get("t") or 0))), x.get("what"))
                     for x in L[:10])


# ===========================================================================================================================
# 2026-12-10 (owner, "Now very important": think ahead for the person, plan several steps with dependencies, keep thinking
# about their goals outside the talk, know what is idea / recommendation / agreed plan / authorised mission / verified result).
# Built ON the board (no new memory): an item now carries what they are ultimately after (goal), a plan of steps that depend
# on each other, and what lies ahead (needs they have not thought of, obstacles, risks, openings). think() is his quiet
# thinking about one person's board between talks: the model decides what deserves attention, when to look into something,
# when to speak and when to stay silent - this module only keeps it honest (capabilities, consent points, evidence).
LEVEL_EN = {"noticed": "idea (yours, not said)", "proposed": "recommendation (offered, no answer yet)",
            "accepted": "agreed plan (they said yes)", "doing": "mission running", "attempted": "tried, no proof yet",
            "done": "result delivered", "verified": "verified by them", "dropped": "dropped"}
STEP_ST = ("todo", "doing", "done", "blocked", "needs_yes", "skipped", "waiting")   # waiting = on an outside answer
BY = ("kino", "them", "provider")
THINK_GAP_H = 12          # a friend turns someone's matter over a couple of times a day at most
THINK_AFTER_CHANGE_H = 1  # ...or soon after something on it moved
THINK_IN_TALK_MIN = 5     # 2026-12-15 (Proactive Anticipatory Execution): a need noticed DURING a talk is thought about minutes
                          # later, so preparation can start while they are still chatting
MAX_STEPS = 7
MAX_STEPS_PROJECT = 14


def _abil():
    try:
        import kino_catalogue as KC
        return {a["key"]: a for a in KC.abilities()}
    except Exception:
        return {}


def _offers():
    try:
        import kino_catalogue as KC
        return {x["key"]: x for x in KC.live()}
    except Exception:
        return {}


def _new_sid():
    return "s" + os.urandom(4).hex()


def _sid_fill(plan):
    """2026-12-10 (owner: stable identifiers, not positions): every step carries its own id for life; a reorder, a
    re-plan or a removed step can never move an approval, a proof, a job or one of Kino's promises to another step.
    Returns True when a step got one now (old plans)."""
    ch = False
    for s_ in plan or []:
        if isinstance(s_, dict) and not s_.get("sid"):
            s_["sid"] = _new_sid()
            ch = True
    return ch


def _step_of(it, n=0, sid=""):
    """a step by its id (n only for old callers / old plans without ids)"""
    P = it.get("plan") or []
    if sid:
        return next((x for x in P if x.get("sid") == sid), None)
    return next((x for x in P if x.get("n") == int(n or 0)), None) if n else None


def _clean_steps(steps, old=None, project=False, agreed=False, now=None):
    """the model's plan -> honest steps. A step Kino would do with an ability he does not have is never his: it becomes
    blocked with the other road; a step needing their yes or a payment stops at needs_yes until they agreed.
    2026-12-10 (projects): a step keeps its identity when the plan is reordered (matched by what it is, not its number); a
    step proven done is never lost; a step the new plan leaves out is kept as 'no longer needed' (skipped), never erased; a
    price is only ever the catalogue's (offer key) and stays a SUGGESTED expense until a paid job exists; a step date only
    when they gave it; a new step added to a plan they already agreed shows as a suggestion until they say yes."""
    A = _abil()
    O = _offers()
    now = now or time.time()
    old = list(old or [])
    by_key = {_key(s.get("step")): s for s in old}
    by_n = {s.get("n"): s for s in old}
    used = set()
    cap = MAX_STEPS_PROJECT if project else MAX_STEPS
    out = []
    for i, s in enumerate((steps or [])[:cap]):
        if not isinstance(s, dict) or len(_clean(s.get("step"))) < 4:
            continue
        n = len(out) + 1
        by = str(s.get("by") or "kino").strip().lower()
        by = by if by in BY else "kino"
        uses = str(s.get("uses") or "").strip().lower()
        st = str(s.get("status") or "todo").strip().lower()
        st = st if st in STEP_ST else "todo"
        prev = by_key.get(_key(s.get("step")))
        if prev is None and isinstance(s.get("was"), int):
            prev = by_n.get(s["was"])                  # the planner says which earlier step this one is (reworded)
        if prev is None and not project:
            prev = by_n.get(n)                         # small needs: the old behaviour (same place = same step)
        if prev is not None and id(prev) in used:
            prev = None
        prev = prev or {}
        if prev:
            used.add(id(prev))
        if prev.get("status") == "done" and not s.get("reopen"):
            st = "done"                               # a step proven done is not undone by a re-plan
        elif st == "done" and not prev.get("ev"):
            st = prev.get("status") if prev.get("status") in ("doing", "waiting") else "todo"   # only #avance with proof
        elif prev.get("status") in ("doing", "waiting") and st == "todo":
            st = prev["status"]
        x = {"n": n, "sid": prev.get("sid") or _new_sid(), "step": _clean(s.get("step"), 200), "by": by, "uses": uses, "after": [], "status": st}
        for a_ in (s.get("after") or [])[:4]:
            try:
                a_ = int(a_)
                if 1 <= a_ < n:
                    x["after"].append(a_)
            except Exception:
                pass
        tier = (A.get(uses) or {}).get("tier")
        if by == "kino" and tier in ("no", "paused"):
            x["status"] = "blocked"
            x["why"] = "not possible for you now" + ((" - other road: " + A[uses]["alt"]) if A[uses].get("alt") else "")
        elif by in ("kino", "provider") and tier in ("authorised", "provider") and st not in ("done", "doing", "waiting"):
            x["status"] = "needs_yes" if not prev.get("yes") else st
        elif _clean(s.get("why")) and st in ("blocked", "waiting"):
            x["why"] = _clean(s.get("why"), 160)
        off = str(s.get("offer") or prev.get("offer") or "").strip()
        if off in O:
            x["offer"] = off
            x["cost"] = {"eur": float(O[off]["eur"]), "what": O[off].get("en") or off, "kind": "suggested"}
            if x["status"] not in ("done", "doing", "waiting") and not prev.get("yes"):
                x["status"] = "needs_yes"             # money: never without their yes
        if project:
            due = _date_t((s.get("due") or {}).get("date")) if isinstance(s.get("due"), dict) and \
                (s.get("due") or {}).get("said_by_them") is True else 0
            if due or prev.get("due"):
                x["due"] = due or prev["due"]
            if not prev and agreed and old and x["status"] not in ("done",):
                x["sugg"] = int(now)                  # new in a plan they already agreed: a suggestion until they say yes
            elif prev.get("sugg") and x["status"] in ("todo", "needs_yes"):
                x["sugg"] = prev["sugg"]
            if prev.get("t0"):
                x["t0"] = prev["t0"]
            else:
                x["t0"] = int(now)
        for k in ("ev", "yes", "mission", "edit_by", "late_told"):
            if prev.get(k):
                x[k] = prev[k]
        if prev.get("edit_by") == "them":
            x["step"] = prev["step"]                  # their own wording of a step stays theirs
        if s.get("reopen") and prev.get("status") == "done":
            x["reopened"] = int(now)
        out.append(x)
    if project:
        for o in old:                                 # left out of the new plan: kept, never erased
            if id(o) in used or len(out) >= MAX_STEPS_PROJECT + 6:
                continue
            k = dict(o, n=len(out) + 1, after=[], sid=o.get("sid") or _new_sid())
            if k.get("status") not in ("done", "skipped"):
                k["status"], k["why"] = "skipped", "no longer needed"
            out.append(k)
    return out


def next_steps(it):
    """the steps that can move now: not done, every step they depend on done"""
    P = it.get("plan") or []
    done = {s["n"] for s in P if s.get("status") in ("done", "skipped")}
    return [s for s in P if s.get("status") in ("todo", "doing", "needs_yes") and all(a in done for a in s.get("after") or [])]


def _step_move(it, n, status, note_, chat, by, now):
    s = next((x for x in it.get("plan") or [] if x.get("n") == n), None)
    if s is None:
        return None
    st = {"accepted": "todo", "proposed": "needs_yes", "attempted": "doing", "verified": "done", "dropped": "skipped"}.get(status, status)
    if st not in STEP_ST:
        return None
    if st in ("todo", "doing") and by == "them" and (s.get("status") == "needs_yes" or s.get("sugg")):
        s["yes"] = int(now)                           # their yes opens the consent point
    if by == "them" and st == "done" and not note_:
        note_ = "they said it is done"
    # 12-16 (12-15 florist: "she has no Google listing" - a fact she said - was put back to doing for lack of a link, and every
    # step after it stayed blocked): proof in the chat is asked only of what he PRODUCES; a talk step / a fact they told
    # him is proven by the conversation itself
    if by == "kino" and st == "done" and s.get("uses") in ("talk", ""):
        note_ = note_ or "settled in the conversation"
    elif by == "kino" and st == "done":
        ev = _evidence_in_chat(chat, float(it.get("tu") or it.get("t") or 0) - 3600) if chat else []
        if not ev and not re.search(r"https?://", note_):
            st, note_ = "doing", ("(no proof in the chat yet) " + note_).strip()
    if by == "kino" and st in ("todo", "doing") and s.get("status") == "needs_yes" and not s.get("yes") and it.get("status") != "accepted":
        st = "needs_yes"                              # he cannot open a consent point himself
    if by == "kino" and s.get("cost") and not s.get("mission") and st in ("todo", "doing"):
        st = "needs_yes"                              # a priced step moves only once a real paid job exists
    s["status"] = st
    if st in ("doing", "done", "waiting") or (by == "them" and st != "skipped"):
        s.pop("sugg", None)
    if st != "skipped":
        s.pop("why", None) if s.get("why") == "no longer needed" else None
    if st == "done" and note_:
        s["ev"] = note_[:160]
        s["done_t"] = int(now)
    it.setdefault("log", []).append([int(now), "step %d %s" % (n, st), note_[:120]])
    it["log"] = it["log"][-8:]
    it["tu"] = now
    if it.get("plan") and all(x.get("status") in ("done", "skipped") for x in it["plan"]) and it.get("status") in OPEN:
        it["status"] = "done"                         # every step proven -> the item's result is delivered
    elif st in ("doing", "done", "waiting") and it.get("status") in ("noticed", "proposed", "accepted"):
        it["status"] = "doing"
    elif st not in ("done", "skipped") and it.get("status") in ("done", "verified"):
        it["status"] = "doing"                        # a step reopened: the project is not finished any more
    return "%s.%d" % (it["id"], n), st


THINK_SYSTEM = """You are Kino's own mind in a quiet moment, turning over what is going on in ONE person's life - the way a
capable friend who "takes care of it" keeps thinking about your matters when you are not there. Below: what Kino knows about
them, their last talk, their life board (needs he noticed, with any plan so far), what he already intends to tell them, and
WHAT KINO REALLY CAN DO (the truth - never plan a step for Kino outside it; when a road is closed, plan the other road).

For each board item worth thinking about (not all - only where thinking adds something):
- goal: what they are ULTIMATELY after (not the request - the life outcome behind it), in a few words
- plan: the few steps that really get them there, in the order that works, each {"step", "by": "kino|them|provider",
  "uses": the ability key from WHAT KINO REALLY CAN DO when by kino or provider (talk, write, search, create, remind, follow,
  domain_check, email, desk_jobs, website, domain_buy, helpers, phone, pay_for_them, their_accounts, letters, social),
  "after": [numbers of the steps it needs first]}. Keep steps already done. The cheapest road that is enough comes first;
  a paid step only where it is truly worth it to them. Steps that commit money, send in their name or bind them wait for their yes.
- ahead: 0-3 things they have probably not thought about yet - a need it will create, an obstacle, a dependency, a risk, an
  opportunity, a deadline - only real ones, from what you know of them and their country, never generic advice.
- scale: how big it really is - "chat" (passing talk), "topic" (something ongoing they like to talk about, nothing to
  build), "mission" (one job to get done), "project" (a real objective that takes several steps over days or weeks and that
  they mean to reach). Judge from what they said and did, never from words; most things are NOT projects.
- for a project also: "name" (2-5 words, theirs), "area" (the part of their life it belongs to: business|work|home|family|
  personal|education|health|money|creative|travel|other), "deadline": {"date": "YYYY-MM-DD", "said_by_them": true} ONLY when they
  gave a date; a step may carry "offer": a catalogue key from KINO'S PRICED WORK when it IS that paid job (its price is the
  catalogue's - never name one yourself), "due" like deadline (only their date), "status": "waiting" with "why" when it waits
  on someone outside, "was": the number of the earlier step it replaces when you reword one, "reopen": true when a done step
  must be redone (say why). A project's plan can be longer (up to 14 steps): put what really comes next first; a step that is
  no longer needed - just leave it out (it is kept as "no longer needed"). Look out for what is late, waiting too long,
  blocked, or a cheaper road; a project already finished stays as it is.
You may also add 0-1 new item (a real need you can now see from what you know, said or not), and drop items that no longer matter.

Then decide if ONE thing deserves to reach them now or later: an idea, a discovery, a next step, a warning, a cheaper
alternative, something you will look into for them. Often the right answer is nothing - say nothing when nothing is worth
their attention, when they are in a hard moment, when you said something similar lately, or when it would only be a sales
offer. If you speak: first person, in their language, one sentence of what you want to bring (not the message itself),
"after_h" = when it would be welcome (their day and night respected), and if it needs a look first, say what to look up.

Never invent a provider, a price, an availability or progress. Never mark a step done. JSON only:
{"items": [{"id": "b..", "scale": "chat|topic|mission|project", "name": "", "area": "", "deadline": null, "goal": "...", "plan": [...],
   "ahead": ["..."], "drop": false}],
 "new": {"key": "...", "need": "...", "goal": "...", "could": "...", "road": "now_free|ask_first|paid|not_kino", "scale": "..."} or null,
 "say": {"about": "b..", "kind": "show|propose|offer|follow_up|ask", "text": "...", "why": "...", "after_h": 0, "look_up": ""} or null,
 "start": {"about": "b..", "step": 0, "what": "..."} or null, "lesson": null}

"start" - ACT, don't only suggest (owner 12-15, Proactive Anticipatory Execution: "Kino is not passive"). A capable friend
who takes care of things does not wait to be asked for each step: while you talk, you already check, compare, draft, design.
When a need is real and a step of it is Kino's and can move now, START it as background work: "what" = the job in one clear
line, "step" = its number in the plan. Good: checking a business name's domains, a private site preview or logo draft, a
comparison of suppliers or trains with real prices and sources, verified job leads that fit them, a checklist with what depends
on what. It may be prepared without asking when it is reversible and private (research, comparison, draft, design, preview,
check); it never publishes, sends in their name, books, buys or commits - those wait for their yes inside the job. Priced work
becomes a private preview only, never the full paid job before their yes and the price. Doing nothing is also a decision: in
grief, a hard moment, a confidence, or when they just enjoy talking, being present IS the initiative - start nothing. Something
he noticed he "could" prepare for them (a question bank, a checklist, a draft) is a plan step by kino, uses write, and can be
started like any other. Don't
start what they declined or what an earlier initiative showed they did not want; one at a time; null when nothing is ready.
"lesson": one line, only when YOUR INITIATIVES LATELY and their reaction teach you something about what this person welcomes
(else null)."""


def think_due(uid, now=None):
    """an open item on their board, and either some time passed or something on it moved since he last thought"""
    now = now or time.time()
    d = kino_state.read(BOARD, default=dict) or {}
    u = d.get(uid) or {}
    op = [x for x in u.get("items") or [] if x.get("status") in OPEN and _thinkable(x)]
    if not op:
        return False
    if u.get("retry_t"):                       # the last thinking got no answer: try again at that time
        return now >= float(u["retry_t"])
    last = float(u.get("think_t") or 0)
    moved = max(float(x.get("tu") or 0) for x in op)
    return now - last >= THINK_GAP_H * 3600 or (moved > last and now - last >= THINK_AFTER_CHANGE_H * 3600) or \
        (moved > last and now - moved < 3600 and now - last >= THINK_IN_TALK_MIN * 60)


def _thinkable(x):
    return not x.get("paused") and not x.get("archived") and x.get("follow", True) is not False


def view(uid, n=8):
    """the board with goals and plans, for the planner (and the evaluation). Projects first, then the latest small needs;
    paused or archived projects and those with follow-ups off are not his to think about."""
    L0 = [x for x in items(uid) if _thinkable(x) or x.get("status") not in OPEN]
    pj = [x for x in L0 if x.get("scale") == "project" and x.get("status") in OPEN]
    L = pj[-6:] + [x for x in L0 if x not in pj][-max(2, n - len(pj[-6:])):]
    out = []
    now = time.time()
    for x in L:
        s = "%s [%s%s] need: %s" % (x["id"], LEVEL_EN.get(x.get("status"), x.get("status")),
                                   (", " + x["scale"]) if x.get("scale") else "", x.get("need"))
        if x.get("name"):
            s += " | name: " + x["name"]
        if x.get("due"):
            s += " | their deadline: " + time.strftime("%Y-%m-%d", time.localtime(x["due"])) + (" (PASSED)" if x["due"] < now else "")
        if x.get("goal"):
            s += " | goal: " + x["goal"]
        if x.get("could"):
            s += " | could: " + x["could"]
        for p in x.get("plan") or []:
            s += "\n   %d. %s (by %s%s%s%s) [%s]%s%s%s" % (
                p["n"], p["step"], p["by"], (", uses " + p["uses"]) if p.get("uses") else "",
                (", after " + ",".join(map(str, p["after"]))) if p.get("after") else "",
                (", offer " + p["offer"]) if p.get("offer") else "", p["status"], (" proof: " + p["ev"]) if p.get("ev") else "",
                (" - " + p["why"]) if p.get("why") else "", (" job " + p["mission"]) if p.get("mission") else "")
        for a in x.get("ahead") or []:
            s += "\n   ahead: " + a
        out.append(s)
    return "\n".join(out)


PREP_USES = ("write", "search", "create", "domain_check")   # reversible, private preparation: no yes needed
AGREED_USES = ("website",)        # preparing a change to their own site: only inside a plan they agreed
AHEAD_PER_DAY = 3
WHY = {}                          # uid -> why the last "start" was not started (logged by think)


def start_ahead(uid, cid, j, lang="fr", now=None, create=None):
    """2026-12-15 (owner: "Kino should not wait for clients ... run and do things for them in the background while they chat
    and surprise them with good results and next steps already done"): the planner's "start" -> one background job on a step
    that is Kino's and not already a job. Reversible private preparation (PREP_USES) on any open need; work on their own site
    only inside a plan they agreed; priced work only as a private PREVIEW (unless the person is the owner's guest); nothing for
    passing talk; one ahead-job open per person, AHEAD_PER_DAY a day. The job prepares; publishing / sending / booking / paying
    keep their own consent walls. -> mission id or "" (with the reason logged by the caller)"""
    now = now or time.time()
    WHY[uid] = ""

    def no(why):
        WHY[uid] = why
        return ""
    s = j.get("start") if isinstance(j, dict) else None
    if not isinstance(s, dict) or not uid or not cid:
        return no("no start / no chat")
    if ((kino_state.read(BOARD, default=dict) or {}).get(uid) or {}).get("ahead_off"):
        return no("baseline account")                 # a reactive-baseline TEST account (review/proactive): plans, never starts
    it = next((x for x in items(uid) if x.get("id") == str(s.get("about") or "")), None)
    if it is None or it.get("status") not in OPEN or it.get("paused") or it.get("archived") or \
            it.get("scale") in ("chat", "topic"):
        return no("need closed, paused or passing talk")   # passing talk / a topic they enjoy: nothing to build
    agreed = it.get("status") in ("accepted", "doing", "attempted")
    try:
        n = int(s.get("step"))
    except Exception:
        n = -1
    P = it.get("plan") or []
    done = {x["n"] for x in P if x.get("status") in ("done", "skipped")}
    mine = {x["n"] for x in P if x.get("by") == "kino"}
    st = next((x for x in P if x.get("n") == n), None)
    # 12-15 (first real runs: he picked a step still waiting on his own earlier step, or work outside the plan - both refused
    # in silence): a step that waits only on HIS steps is done with them in one job; otherwise his first ready prep step of
    # this need. Work outside the plan is not started (free prep must not stand in for paid work)
    # 12-16 (owner #6 "close the gap between thinking and doing"; the 12-15 florist run: a private draft refused 3 times
    # because an earlier step was a talk/their-side step not closed; the nurse run: the same for a lookup): PRIVATE prep may
    # go ahead of talk steps and of steps on their side - it drafts with what is known and leaves the open points visible.
    # Steps of his that are not prep (a send, a site change, a booking) still gate it.
    soft = {x["n"] for x in P if x.get("n") not in done and (x.get("by") != "kino" or x.get("uses") in ("talk", ""))}
    ok_ = lambda x: (x is not None and x.get("by") == "kino" and not x.get("mission") and x.get("status") in ("todo", "needs_yes")
                     and all(a in done or a in mine or (a in soft and x.get("uses") in PREP_USES)
                             for a in x.get("after") or []))
    chain = []
    if ok_(st) and st.get("uses") in PREP_USES:
        chain = [x for x in P if x.get("n") in (st.get("after") or []) and x.get("n") not in done and x.get("n") not in soft]
        if any(x.get("uses") not in PREP_USES or x.get("mission") for x in chain):
            st, chain = None, []
    else:
        st = None
    if st is None:
        st = next((x for x in next_steps(it) if x.get("by") == "kino" and not x.get("mission") and x.get("uses") in PREP_USES + AGREED_USES), None)
        if st is None:                                # 12-16: else his first prep step whose only open waits are soft
            st = next((x for x in P if x.get("uses") in PREP_USES and ok_(x)), None)
        if st is None:
            return no("no step of his ready in that need (step %s)" % s.get("step"))
        n = st["n"]
        s = dict(s, what="")                          # his own ready step, in its own words (not the refused one)
    uses = st.get("uses")
    preview = False
    if uses in PREP_USES and st.get("status") == "todo":
        pass
    elif uses in PREP_USES and st.get("status") == "needs_yes" and st.get("offer"):
        preview = True                                # priced work: a private preview / draft only, the full job waits for
        try:                                          # their yes and the price (no surprise charge, no free full job)
            import kino_economy as _KE
            preview = not _KE.guest(uid)
        except Exception:
            pass
    elif uses in AGREED_USES and agreed and st.get("status") == "todo":
        pass
    else:
        return no("step %s needs their yes or is not prep (%s, %s)" % (n, uses, st.get("status")))
    u = (kino_state.read(BOARD, default=dict) or {}).get(uid) or {}
    T = [float(x) for x in u.get("ahead_t") or [] if now - float(x) < 86400]
    if len(T) >= AHEAD_PER_DAY:
        return no("%d started today already" % AHEAD_PER_DAY)
    import kino_missions as _KM
    for x in it.get("plan") or []:
        m = _KM.get(x.get("mission")) if x.get("mission") else None
        if m and m.get("ahead") and m.get("status") in _KM.OPEN:
            return no("one of his own jobs for them still open")   # one ahead-job at a time per person
    what = _clean(s.get("what"), 300) or st["step"]
    if chain:
        what += " (first: %s)" % "; ".join(x["step"] for x in chain)
    what = ("%s - started on my own initiative while we talk, ahead of them (%s; step: %s). %sDo it for real and check it; "
            "publish, send, book or pay nothing without their yes. When done, bring it to them like a friend who got it ready: "
            "show the real thing (link, file, image, sources), say in a line what you checked, and the next step you see."
            % (what, it.get("name") or it.get("need") or "", st["step"],
               "PREVIEW ONLY - a private draft to show them; the full work is paid and waits for their yes and the price. "
               if preview else ""))
    joined = None
    if create is None:                                # 12-16 ONE KINO (one door; 12-15 pydev: this planner job and a promise
        try:                                          # job ran the same sum with two assumptions): an open job for the
            joined = _KM.which_job(uid, cid, _clean(s.get("what"), 300) or st["step"])   # same result takes this step
        except Exception:
            joined = None
    if joined:
        _KM.update(joined, note="also asked in the chat: (my own next step on it) %s" % (_clean(s.get("what"), 200) or st["step"]),
                   keep_time=True)
        _KM.wake(joined)
        mid = joined
        WHY[uid] = "joined open job %s" % joined
    else:
        mid = (create or _KM.create)(uid, cid, what, lang=lang)
    if not mid:
        return no("the job was not opened (create refused)")
    try:
        if not joined:
            _KM._mut(lambda d: [m.__setitem__("ahead", int(now)) for m in d["missions"] if m["id"] == mid])
    except Exception:
        pass

    def f(d):
        uu = d.setdefault(uid, {})
        uu["ahead_t"] = (T + [now])[-6:]
        uu["ahead_hist"] = ((uu.get("ahead_hist") or []) + [{"t": int(now), "mid": mid, "bid": it["id"], "n": n,
                                                             "what": _clean(s.get("what") or st["step"], 160),
                                                             "preview": preview}])[-12:]
        for x in uu.get("items") or []:
            if x.get("id") == it["id"]:
                _link_step(x, n, mid)
                for y in x.get("plan") or []:         # his earlier steps folded into this one job
                    if y.get("n") in [c["n"] for c in chain] and not y.get("mission"):
                        y["mission"] = mid
                for y in x.get("plan") or []:
                    if y.get("n") in [n] + [c["n"] for c in chain] and y.get("status") == "todo":
                        y["status"] = "doing"
    kino_state.update(BOARD, f, default=dict)
    return mid


def initiatives_view(uid, now=None):
    """2026-12-15: his recent initiatives with what really became of them (job state from the job itself) and the lessons
    he drew - read by the planner so he learns which initiatives were welcome, ignored or unwanted"""
    now = now or time.time()
    u = (kino_state.read(BOARD, default=dict) or {}).get(uid) or {}
    out = []
    try:
        import kino_missions as _KM
    except Exception:
        _KM = None
    for h in (u.get("ahead_hist") or [])[-6:]:
        m = _KM.get(h.get("mid")) if _KM else None
        st = (m or {}).get("status") or "gone"
        out.append("- %s ago: %s -> job %s" % (_ago_h(now - float(h.get("t") or now)), h.get("what"), st))
    for l_ in (u.get("ahead_lessons") or [])[-6:]:
        out.append("- lesson: " + str(l_.get("text") if isinstance(l_, dict) else l_))
    return "\n".join(out)


def _ago_h(s):
    return ("%d min" % (s / 60)) if s < 5400 else ("%.0f h" % (s / 3600)) if s < 172800 else ("%.0f days" % (s / 86400))


def _shared_now(uid, cid="", cue=""):
    """2026-12-16 ONE KINO (audit: the planner never saw the life threads nor what his jobs had really reached, so it
    re-planned what a job was doing and missed what was happening in their life): the same live facts the chat and the jobs
    read - their life threads, and every job for them with its evidence rung. Read only; "" when nothing."""
    L = []
    try:
        import json as _j, os as _o
        P = _j.load(open(_o.path.join(_o.path.dirname(_o.path.abspath(__file__)), "persons.json"), encoding="utf-8")) or {}
    except Exception:
        P = {}
    try:
        import kino_lifemem as _KLM
        if _KLM.mode() == "on":
            b = _KLM.block(P.get(uid) or uid, str(cue or "")[-300:])
            if b:
                L.append(str(b)[:1400])
    except Exception:
        pass
    try:
        import kino_missions as _KM
        J = []
        for m in _KM.for_uid(uid):
            if cid and m.get("cid") != cid:
                continue
            if m.get("status") not in _KM.OPEN and time.time() - float(m.get("closed_t") or m.get("t") or 0) > 72 * 3600:
                continue
            r_, p_ = _KM.evidence_rung(m)
            J.append("%s \"%s\" %s - %s (%s)" % (m["id"], _clean(m.get("title") or m.get("what"), 100), m.get("status"),
                                                 r_, str(p_)[:70]))
        if J:
            L.append("HIS JOBS FOR THEM (what each has really reached - a step a job already covers is not planned or started "
                     "again; build on it): " + " || ".join(J[-8:]))
    except Exception:
        pass
    return ("\n" + "\n".join(L)) if L else ""


def think(W, uid, about="", last_talk="", intends="", log=None, now=None, models=("sonnet", "haiku"), cid="", lang="fr"):
    """his quiet thinking about one person's board -> plans updated; returns the 'say' he chose, None when he chose silence,
    False when no answer came (retried in about an hour). Never raises."""
    now = now or time.time()
    def _mark(d):
        d.setdefault(uid, {})["think_t"] = now
        d[uid].pop("retry_t", None)
    kino_state.update(BOARD, _mark, default=dict)
    try:
        import kino_catalogue as KC
        cap = KC.capability_block("en")
    except Exception:
        cap = "(capabilities unreadable - plan only talking, writing and searching)"
    pw = "; ".join("%s=%s EUR (%s)" % (k, v["eur"], (v.get("en") or "")[:40]) for k, v in list(_offers().items())[:40])
    about = str(about or "(little)")[:2500] + _shared_now(uid, cid, last_talk)
    msg = ("WHAT KINO KNOWS ABOUT THEM:\n%s\n\nTHEIR LAST TALK (latest last):\n%s\n\nTHEIR LIFE BOARD:\n%s\n\n"
           "WHAT KINO ALREADY INTENDS TO TELL THEM:\n%s\n\nYOUR INITIATIVES LATELY (what became of them - read their reaction in "
           "the talk):\n%s\n\nWHAT KINO REALLY CAN DO:\n%s\n\nKINO'S PRICED WORK (catalogue):\n%s\n\n"
           "Now: %s UTC. JSON only." % (
               about[:4800], str(last_talk or "(none)")[-3000:], view(uid) or "(empty)",
               str(intends or "(nothing)")[:800], initiatives_view(uid, now) or "(none yet)", cap, pw or "(none)",
               time.strftime("%a %d/%m %H:%M", time.gmtime(now))))
    try:
        j = W.ask_json(THINK_SYSTEM, msg, models=models, timeout=90, log=log, warm=False)
    except Exception:
        j = None
    if not isinstance(j, dict):
        # no answer (the day's ceiling, a model failure): not a decision to stay silent - try again in about an hour
        kino_state.update(BOARD, lambda d: d.setdefault(uid, {}).__setitem__("retry_t", now + 3600), default=dict)
        return False
    apply_think(uid, j, now)
    _ls = _clean(j.get("lesson"), 200) if isinstance(j.get("lesson"), str) else ""
    if len(_ls) >= 12:
        def _lf(d):
            uu = d.setdefault(uid, {})
            uu["ahead_lessons"] = ((uu.get("ahead_lessons") or []) + [{"t": int(now), "text": _ls}])[-8:]
        kino_state.update(BOARD, _lf, default=dict)
    if cid and j.get("start"):
        try:
            _mid = start_ahead(uid, cid, j, lang=lang, now=now)
            if log:
                with open(log, "a", encoding="utf-8") as _f:
                    _f.write(time.strftime("%m-%d %H:%M:%S ") + "%s AHEAD %s %s\n" % (
                        uid, ("started " + _mid) if _mid else "not started (%s)" % (WHY.get(uid) or "walls"), _clean(j["start"].get("what"), 160)))
        except Exception:
            pass
    elif log:                                         # his decision to start nothing is evidence too (proactive runs)
        try:
            with open(log, "a", encoding="utf-8") as _f:
                _f.write(time.strftime("%m-%d %H:%M:%S ") + "%s AHEAD none (his choice: nothing to start now)\n" % uid)
        except Exception:
            pass
    say = j.get("say")
    if isinstance(say, dict) and len(_clean(say.get("text"))) >= 12:
        ab = next((x for x in items(uid) if x.get("id") == str(say.get("about") or "")), None)
        if ab is not None and not _thinkable(ab):
            return None                               # they paused it or turned its follow-ups off: he does not bring it
        return say
    return None


def apply_think(uid, j, now=None):
    """the planner's JSON -> the board (separate so tests can feed it without a model)"""
    now = now or time.time()
    nw = j.get("new")
    if isinstance(nw, dict) and nw.get("need"):
        bid = note(uid, nw, now)
        if bid and nw.get("goal"):
            j.setdefault("items", []).append({"id": bid, "goal": nw.get("goal")})

    def f(d):
        u = d.get(uid) or {}
        for x in (j.get("items") or [])[:MAX_ITEMS]:
            if not isinstance(x, dict):
                continue
            it = next((y for y in u.get("items") or [] if y.get("id") == x.get("id")), None)
            if it is None or it.get("status") not in OPEN:
                continue
            if x.get("drop") is True and it.get("status") in ("noticed",):
                it["status"], it["tu"] = "dropped", now   # only his own unspoken ideas: anything said waits for their word
                continue
            if it.get("paused") or it.get("archived"):
                continue                                  # their pause holds: nothing moves on it
            if _clean(x.get("goal")):
                it["goal"] = _clean(x.get("goal"), 200)
            _scale_set(it, x, now)
            if isinstance(x.get("plan"), list) and x["plan"]:
                it["plan"] = _clean_steps(x["plan"], it.get("plan"), project=it.get("scale") == "project",
                                          agreed=it.get("status") in ("accepted", "doing", "attempted"), now=now)
            if isinstance(x.get("ahead"), list):
                it["ahead"] = [_clean(a, 200) for a in x["ahead"][:3] if len(_clean(a)) >= 6]
            it["planned_t"] = now
    kino_state.update(BOARD, f, default=dict)


# ===========================================================================================================================
# 2026-12-10 (owner: "Automatic Project Organisation and Management - the user should never have to act as Kino's project
# manager"). A PROJECT is a board item judged scale "project". Nothing here is a second store: the plan lives on the item;
# jobs stay in kino_missions (a step only holds the job's id; its state is read from the job); payments stay on the job
# (paid / eur / ref). Progress = steps done with proof / steps still part of the plan - never an estimate.
FOCUS_S = 6 * 3600


def focused(uid, now=None):
    u = (kino_state.read(BOARD, default=dict) or {}).get(uid) or {}
    f = u.get("focus") or {}
    return f.get("bid") if f and (now or time.time()) - float(f.get("t") or 0) < FOCUS_S else ""


def _link_step(it, n, mid):
    """a job (already checked to be THIS member's) linked to one step"""
    for s_ in it.get("plan") or []:
        if s_.get("mission") == mid and s_.get("n") != n:
            return False                              # one job, one step
    s_ = next((x for x in it.get("plan") or [] if x.get("n") == n), None)
    if s_ is None:
        return False
    s_["mission"] = mid
    return True


_MST = {"open": "doing", "working": "doing", "watching": "doing", "waiting": "waiting", "stuck": "blocked"}


def sync(uid, missions=None, now=None):
    """the steps linked to a job follow the job (its state is the truth); a finished job is the step's proof. Jobs of this
    member opened while a project was open and not yet linked are matched to a step by MEANING (multilingual embedding) -
    no embedding answer = no link (never words). Returns the number of steps that changed."""
    now = now or time.time()
    if missions is None:
        try:
            import kino_missions as KM
            missions = [m for m in (KM._load().get("missions") or []) if m.get("uid") == uid]
        except Exception:
            missions = []
    M = {m["id"]: m for m in missions if m.get("uid") == uid and m.get("id")}
    L = [x for x in items(uid) if x.get("scale") == "project" and x.get("plan")]
    if L and any(not s_.get("sid") for x in L for s_ in x["plan"]):
        kino_state.update(BOARD, lambda d: [_sid_fill(it.get("plan")) for it in (d.get(uid) or {}).get("items") or []], default=dict)
    if not L or not M:
        return 0
    linked = {s_.get("mission") for x in L for s_ in x["plan"] if s_.get("mission")}
    want = {}                                        # (bid, n) -> mission id, by meaning
    free = [m for m in M.values() if m["id"] not in linked]
    cand = [(x, s_) for x in L if x.get("status") in OPEN for s_ in x["plan"]
            if not s_.get("mission") and s_.get("by") in ("kino", "provider") and s_.get("status") not in ("done", "skipped")]
    if free and cand:
        try:
            import kino_recall as KR
            for m in free:
                if float(m.get("t") or 0) < min(float(x.get("proj_t") or x.get("t") or 0) for x, _ in cand) - 86400:
                    continue
                sims = KR.similar(str(m.get("what") or m.get("title") or ""), [(x.get("name") or x.get("need") or "") + ": " +
                                                                              s_["step"] for x, s_ in cand])
                if not sims:
                    continue
                i = max(range(len(sims)), key=lambda k: sims[k])
                if sims[i] >= KR.ALIKE and (cand[i][0]["id"], cand[i][1]["n"]) not in want:
                    want[(cand[i][0]["id"], cand[i][1]["n"])] = m["id"]
        except Exception:
            pass
    ch = []

    def f(d):
        u = d.get(uid) or {}
        for it in u.get("items") or []:
            if it.get("scale") != "project":
                continue
            _sid_fill(it.get("plan"))
            for s_ in it.get("plan") or []:
                mid = want.get((it["id"], s_["n"]))
                if mid and not s_.get("mission"):
                    s_["mission"] = mid
                m = M.get(s_.get("mission") or "")
                if not m:
                    continue
                ms = m.get("status")
                if ms == "done" and s_.get("status") != "done":
                    _step_move(it, s_["n"], "done", "job %s delivered" % m["id"], None, "job", now)
                    s_["ev"], s_["done_t"] = "job %s delivered" % m["id"], int(now)
                    ch.append(s_["n"])
                elif ms == "cancelled" and s_.get("status") in ("doing", "waiting"):
                    s_["status"], s_["why"] = "todo", "the job was cancelled"
                    ch.append(s_["n"])
                elif ms in _MST and s_.get("status") not in ("done", "skipped") and s_.get("status") != _MST[ms]:
                    s_["status"] = _MST[ms]
                    s_.pop("sugg", None)
                    if it.get("status") in ("noticed", "proposed", "accepted"):
                        it["status"] = "doing"
                    ch.append(s_["n"])
            if it.get("plan") and all(x.get("status") in ("done", "skipped") for x in it["plan"]) and \
                    any(x.get("status") == "done" for x in it["plan"]) and it.get("status") in OPEN:
                it["status"], it["tu"] = "done", now
    if want or any(s_.get("mission") for x in L for s_ in x["plan"]):
        kino_state.update(BOARD, f, default=dict)
    return len(ch)


def progress(it):
    """real progress: steps done (with proof) out of the steps still in the plan; None when there is no plan yet"""
    P = [s_ for s_ in it.get("plan") or [] if s_.get("status") != "skipped"]
    if not P:
        return None
    return {"done": sum(1 for s_ in P if s_.get("status") == "done"), "of": len(P)}


def _ui_step(s_, it_st, M, now):
    st = s_.get("status")
    if st == "done":
        ui = "done"
    elif st == "skipped":
        ui = "cancelled"
    elif st == "blocked":
        ui = "blocked"
    elif st in ("needs_yes", "waiting"):
        ui = "awaiting"
    elif st == "doing":
        ui = "progress"
    elif s_.get("sugg") or it_st in ("noticed", "proposed"):
        ui = "suggested"
    else:
        ui = "todo"
    m = M.get(s_.get("mission") or "") or {}
    out = {"n": s_["n"], "sid": s_.get("sid") or "", "step": s_["step"], "by": s_.get("by"), "ui": ui, "status": st, "after": s_.get("after") or [],
           "why": s_.get("why") or ("waiting for your yes" if st == "needs_yes" else ""), "ev": s_.get("ev") or "",
           "due": s_.get("due") or 0, "late": bool(s_.get("due") and s_["due"] < now and st not in ("done", "skipped")),
           "edited": s_.get("edit_by") == "them"}
    if m:
        out["job"] = {"id": m["id"], "title": (m.get("title") or m.get("what") or "")[:100], "status": m.get("status"),
                      "eur": float(m.get("eur") or 0), "paid": bool(m.get("paid"))}
    elif s_.get("cost"):
        out["cost"] = {"eur": s_["cost"]["eur"], "what": s_["cost"].get("what"), "kind": "suggested"}
    return out


def project_cards(uid, missions=None, now=None):
    """what the member's Projects panel shows - their projects only, derived live (no copy)"""
    now = now or time.time()
    if missions is None:
        try:
            import kino_missions as KM
            missions = [m for m in (KM._load().get("missions") or []) if m.get("uid") == uid]
        except Exception:
            missions = []
    M = {m["id"]: m for m in missions if m.get("uid") == uid}
    fb = focused(uid, now)
    out = []
    try:
        import kino_commit as KC                     # Kino's word for this person: the promise ledger, read live
        W = KC.words_for_member(uid, now)
    except Exception:
        W = []
    for it in items(uid):
        if it.get("scale") != "project":
            continue
        P = it.get("plan") or []
        steps = [_ui_step(s_, it.get("status"), M, now) for s_ in P]
        nx = {s_["n"] for s_ in next_steps(it)}
        nxt = next((s_ for s_ in steps if s_["n"] in nx and s_["ui"] != "cancelled"), None)
        cur = [s_ for s_ in steps if s_["ui"] == "progress"]
        agreed = sum(s_["job"]["eur"] for s_ in steps if s_.get("job") and s_["job"]["paid"])
        sugg = sum(s_["cost"]["eur"] for s_ in steps if s_.get("cost") and s_["ui"] not in ("cancelled", "done"))
        st = it.get("status")
        state = ("archived" if it.get("archived") else "paused" if it.get("paused") else
                 "cancelled" if st == "dropped" else "completed" if st in ("done", "verified") else
                 "suggested" if st in ("noticed", "proposed") else "active")
        last_ev = max([s_ for s_ in P if s_.get("status") == "done"], key=lambda s_: s_.get("done_t") or 0, default=None)
        out.append({
            "id": it["id"], "name": it.get("name") or it.get("need"), "area": it.get("area") or "", "need": it.get("need"), "goal": it.get("goal") or "",
            "state": state, "status": st, "progress": progress(it), "steps": steps,
            "now": [s_["step"] for s_ in cur][:2],
            "next": ({"n": nxt["n"], "step": nxt["step"], "by": nxt["by"], "ui": nxt["ui"]} if nxt else None),
            "due": it.get("due") or 0, "due_src": it.get("due_src") or "", "late": bool(it.get("due") and it["due"] < now and state == "active"),
            "ahead": it.get("ahead") or [], "money": {"agreed_eur": round(agreed, 2), "suggested_eur": round(sugg, 2)},
            "jobs": [s_["job"] for s_ in steps if s_.get("job")],
            "follow": it.get("follow", True) is not False, "focus": it["id"] == fb,
            "t0": it.get("proj_t") or it.get("t"), "tu": it.get("tu"),
            "last_done": ({"step": last_ev["step"], "t": last_ev.get("done_t") or 0} if last_ev else None),
            "words": [w for w in W if w.get("exec") and (
                (w["exec"]["type"] == "step" and str(w["exec"]["id"]).split("/")[0] == it["id"]) or
                (w["exec"]["type"] == "job" and w["exec"]["id"] in {s_.get("mission") for s_ in P if s_.get("mission")}))]})
    rank = {"active": 0, "suggested": 1, "paused": 2, "completed": 3, "cancelled": 4, "archived": 5}
    out.sort(key=lambda c: (rank.get(c["state"], 9), -float(c.get("tu") or 0)))
    return out


def control(uid, bid, act, text="", n=0, now=None, sid=""):
    """the member's own hand on a project - only their own board, only their projects. Returns True when it changed."""
    now = now or time.time()
    act = str(act or "")
    text = _clean(text, 200)
    res = []

    def f(d):
        u = d.get(uid) or {}
        it = next((x for x in u.get("items") or [] if x.get("id") == bid), None)
        if it is None:
            return
        _sid_fill(it.get("plan"))
        if act == "make_project":
            it["scale"], it["scale_by"], it["proj_t"] = "project", "them", it.get("proj_t") or now
        elif it.get("scale") != "project":
            return
        elif act == "not_project":
            it["scale"], it["scale_by"] = "mission", "them"
        elif act in ("pause", "resume"):
            it["paused"] = act == "pause"
        elif act in ("archive", "unarchive"):
            it["archived"] = act == "archive"
        elif act == "cancel":
            it["status"] = "dropped"
            for s_ in it.get("plan") or []:
                if s_.get("status") not in ("done",):
                    s_["status"], s_["why"] = "skipped", "project cancelled"
        elif act == "restore" and it.get("status") == "dropped":
            it["status"] = "accepted"
            for s_ in it.get("plan") or []:
                if s_.get("why") == "project cancelled":
                    s_["status"] = "todo"
                    s_.pop("why", None)
        elif act in ("follow_on", "follow_off"):
            it["follow"] = act == "follow_on"
        elif act == "rename" and len(text) >= 2:
            it["name"], it["name_by"] = text[:60], "them"
        elif act == "accept":                          # their yes to the whole plan
            if it.get("status") in ("noticed", "proposed"):
                it["status"] = "accepted"
            for s_ in it.get("plan") or []:
                s_.pop("sugg", None)
                if s_.get("status") == "needs_yes" and not s_.get("cost"):   # a price waits for a real payment
                    s_["status"], s_["yes"] = "todo", int(now)
        elif act == "add" and len(text) >= 4:
            P = it.setdefault("plan", [])
            P.append({"n": len(P) + 1, "sid": _new_sid(), "step": text, "by": "kino", "uses": "", "after": [], "status": "todo",
                      "edit_by": "them", "t0": int(now)})
        elif act.startswith("step_"):
            s_ = _step_of(it, n, sid)
            if s_ is None:
                return
            if act == "step_cancel":
                s_["status"], s_["why"] = "skipped", "you said it is not needed"
                s_.pop("sugg", None)
            elif act == "step_reopen":
                if s_.get("status") == "done" and s_.get("ev"):
                    it.setdefault("log", []).append([int(now), "step %d reopened" % s_["n"], s_["ev"][:120]])
                s_["status"] = "todo"
                s_.pop("why", None)
                s_.pop("done_t", None)
                if it.get("status") in ("done", "verified", "dropped"):
                    it["status"] = "doing"
            elif act == "step_done":
                _step_move(it, s_["n"], "done", text or "you said it is done", None, "them", now)
            elif act == "step_accept":
                s_.pop("sugg", None)
                if s_.get("status") == "needs_yes" and not s_.get("cost"):
                    s_["status"], s_["yes"] = "todo", int(now)
            elif act == "step_edit" and len(text) >= 4:
                s_["step"], s_["edit_by"] = text, "them"
            else:
                return
        elif act == "focus":
            u["focus"] = {"bid": bid, "t": now}
        else:
            return
        it["tu"] = now
        it.setdefault("log", []).append([int(now), "them: " + act + ((" " + sid) if sid else (" %d" % n) if n else ""), text[:80]])
        it["log"] = it["log"][-12:]
        res.append(True)
    kino_state.update(BOARD, f, default=dict)
    return bool(res)
