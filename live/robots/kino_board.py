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
        # keep the open ones first, then the most recent closed ones
        if len(L) > MAX_ITEMS:
            L.sort(key=lambda x: (x.get("status") in OPEN, float(x.get("tu") or 0)))
            del L[:len(L) - MAX_ITEMS]
        out.append(it["id"])
    kino_state.update(BOARD, f, default=dict)
    return out[0] if out else None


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

    def f(d):
        u = d.get(uid) or {}
        if _sm:                                     # 2026-12-10: one step of the item's plan
            it = next((x for x in u.get("items") or [] if x.get("id") == _sm.group(1)), None)
            if it is not None:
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
                if s_.get("status") == "needs_yes":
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
    done = [x for x in L if x.get("status") in ("done", "verified")][-3:]
    if not op and not done:
        return ""
    en = lang == "en"
    R = _ROAD_EN if en else _ROAD_FR
    now = time.time()
    lines = []
    for x in op[-6:]:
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
                lines.append("      %s.%d %s - by %s [%s%s]%s" % (
                    x["id"], s_["n"], s_["step"], s_["by"], s_["status"], ", NEXT" if s_["n"] in nx else "",
                    (" " + s_["why"]) if s_.get("why") else ""))
        for a in (x.get("ahead") or [])[:2]:
            lines.append("    ahead (they may not see it yet): " + a)
    for x in done:
        lines.append("- %s [%s] %s%s" % (x["id"], x.get("status"), x.get("need"),
                                         (" - " + x["evidence"]) if x.get("evidence") else ""))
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
STEP_ST = ("todo", "doing", "done", "blocked", "needs_yes", "skipped")
BY = ("kino", "them", "provider")
THINK_GAP_H = 12          # a friend turns someone's matter over a couple of times a day at most
THINK_AFTER_CHANGE_H = 1  # ...or soon after something on it moved
MAX_STEPS = 7


def _abil():
    try:
        import kino_catalogue as KC
        return {a["key"]: a for a in KC.abilities()}
    except Exception:
        return {}


def _clean_steps(steps, old=None):
    """the model's plan -> honest steps. A step Kino would do with an ability he does not have is never his: it becomes
    blocked with the other road; a step needing their yes or a payment stops at needs_yes until they agreed."""
    A = _abil()
    old = {s.get("n"): s for s in (old or [])}
    out = []
    for i, s in enumerate((steps or [])[:MAX_STEPS]):
        if not isinstance(s, dict) or len(_clean(s.get("step"))) < 4:
            continue
        n = len(out) + 1
        by = str(s.get("by") or "kino").strip().lower()
        by = by if by in BY else "kino"
        uses = str(s.get("uses") or "").strip().lower()
        st = str(s.get("status") or "todo").strip().lower()
        st = st if st in STEP_ST else "todo"
        prev = old.get(n) or {}
        if prev.get("status") == "done" and _key(prev.get("step")) == _key(s.get("step")):
            st = "done"                               # a step proven done is not undone by a re-plan
        elif st == "done" and not prev.get("ev"):
            st = "todo"                               # the planner cannot mark a step done: only #avance with proof
        after = []
        for a in (s.get("after") or [])[:4]:
            try:
                a = int(a)
                if 1 <= a < n:
                    after.append(a)
            except Exception:
                pass
        x = {"n": n, "step": _clean(s.get("step"), 200), "by": by, "uses": uses, "after": after, "status": st}
        tier = (A.get(uses) or {}).get("tier")
        if by == "kino" and tier in ("no", "paused"):
            x["status"] = "blocked"
            x["why"] = "not possible for you now" + ((" - other road: " + A[uses]["alt"]) if A[uses].get("alt") else "")
        elif by in ("kino", "provider") and tier in ("authorised", "provider") and st not in ("done", "doing"):
            x["status"] = "needs_yes" if not prev.get("yes") else st
        if prev.get("ev"):
            x["ev"] = prev["ev"]
        if prev.get("yes"):
            x["yes"] = prev["yes"]
        out.append(x)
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
    if st == "todo" and s.get("status") == "needs_yes" and by == "them":
        s["yes"] = int(now)                           # their yes opens the consent point
    if by == "kino" and st == "done":
        ev = _evidence_in_chat(chat, float(it.get("tu") or it.get("t") or 0) - 3600) if chat else []
        if not ev and not re.search(r"https?://", note_):
            st, note_ = "doing", ("(no proof in the chat yet) " + note_).strip()
    if by == "kino" and st in ("todo", "doing") and s.get("status") == "needs_yes" and not s.get("yes") and it.get("status") != "accepted":
        st = "needs_yes"                              # he cannot open a consent point himself
    s["status"] = st
    if st == "done" and note_:
        s["ev"] = note_[:160]
    it.setdefault("log", []).append([int(now), "step %d %s" % (n, st), note_[:120]])
    it["log"] = it["log"][-8:]
    it["tu"] = now
    if it.get("plan") and all(x.get("status") in ("done", "skipped") for x in it["plan"]) and it.get("status") in OPEN:
        it["status"] = "done"                         # every step proven -> the item's result is delivered
    elif st in ("doing", "done") and it.get("status") in ("noticed", "proposed", "accepted"):
        it["status"] = "doing"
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
You may also add 0-1 new item (a real need you can now see from what you know, said or not), and drop items that no longer matter.

Then decide if ONE thing deserves to reach them now or later: an idea, a discovery, a next step, a warning, a cheaper
alternative, something you will look into for them. Often the right answer is nothing - say nothing when nothing is worth
their attention, when they are in a hard moment, when you said something similar lately, or when it would only be a sales
offer. If you speak: first person, in their language, one sentence of what you want to bring (not the message itself),
"after_h" = when it would be welcome (their day and night respected), and if it needs a look first, say what to look up.

Never invent a provider, a price, an availability or progress. Never mark a step done. JSON only:
{"items": [{"id": "b..", "goal": "...", "plan": [...], "ahead": ["..."], "drop": false}],
 "new": {"key": "...", "need": "...", "goal": "...", "could": "...", "road": "now_free|ask_first|paid|not_kino"} or null,
 "say": {"kind": "show|propose|offer|follow_up|ask", "text": "...", "why": "...", "after_h": 0, "look_up": ""} or null}"""


def think_due(uid, now=None):
    """an open item on their board, and either some time passed or something on it moved since he last thought"""
    now = now or time.time()
    d = kino_state.read(BOARD, default=dict) or {}
    u = d.get(uid) or {}
    op = [x for x in u.get("items") or [] if x.get("status") in OPEN]
    if not op:
        return False
    if u.get("retry_t"):                       # the last thinking got no answer: try again at that time
        return now >= float(u["retry_t"])
    last = float(u.get("think_t") or 0)
    moved = max(float(x.get("tu") or 0) for x in op)
    return now - last >= THINK_GAP_H * 3600 or (moved > last and now - last >= THINK_AFTER_CHANGE_H * 3600)


def view(uid, n=8):
    """the board with goals and plans, for the planner (and the evaluation)"""
    L = items(uid)[-n:]
    out = []
    for x in L:
        s = "%s [%s] need: %s" % (x["id"], LEVEL_EN.get(x.get("status"), x.get("status")), x.get("need"))
        if x.get("goal"):
            s += " | goal: " + x["goal"]
        if x.get("could"):
            s += " | could: " + x["could"]
        for p in x.get("plan") or []:
            s += "\n   %d. %s (by %s%s%s) [%s]%s" % (p["n"], p["step"], p["by"], (", uses " + p["uses"]) if p.get("uses") else "",
                                                   (", after " + ",".join(map(str, p["after"]))) if p.get("after") else "",
                                                   p["status"], (" proof: " + p["ev"]) if p.get("ev") else "")
        for a in x.get("ahead") or []:
            s += "\n   ahead: " + a
        out.append(s)
    return "\n".join(out)


def think(W, uid, about="", last_talk="", intends="", log=None, now=None, models=("sonnet", "haiku")):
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
    msg = ("WHAT KINO KNOWS ABOUT THEM:\n%s\n\nTHEIR LAST TALK (latest last):\n%s\n\nTHEIR LIFE BOARD:\n%s\n\n"
           "WHAT KINO ALREADY INTENDS TO TELL THEM:\n%s\n\nWHAT KINO REALLY CAN DO:\n%s\n\nNow: %s UTC. JSON only." % (
               str(about or "(little)")[:2500], str(last_talk or "(none)")[-3000:], view(uid) or "(empty)",
               str(intends or "(nothing)")[:800], cap, time.strftime("%a %d/%m %H:%M", time.gmtime(now))))
    try:
        j = W.ask_json(THINK_SYSTEM, msg, models=models, timeout=90, log=log, warm=False)
    except Exception:
        j = None
    if not isinstance(j, dict):
        # no answer (the day's ceiling, a model failure): not a decision to stay silent - try again in about an hour
        kino_state.update(BOARD, lambda d: d.setdefault(uid, {}).__setitem__("retry_t", now + 3600), default=dict)
        return False
    apply_think(uid, j, now)
    say = j.get("say")
    if isinstance(say, dict) and len(_clean(say.get("text"))) >= 12:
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
            if _clean(x.get("goal")):
                it["goal"] = _clean(x.get("goal"), 200)
            if isinstance(x.get("plan"), list) and x["plan"]:
                it["plan"] = _clean_steps(x["plan"], it.get("plan"))
            if isinstance(x.get("ahead"), list):
                it["ahead"] = [_clean(a, 200) for a in x["ahead"][:3] if len(_clean(a)) >= 6]
            it["planned_t"] = now
    kino_state.update(BOARD, f, default=dict)
