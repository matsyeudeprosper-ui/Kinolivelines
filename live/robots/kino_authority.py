"""kino_authority.py (2026-12-08, owner: "Delegated authority, not constant permission requests. Prevent unauthorised external
communications through enforced code-level controls. However, do not require the user to approve every individual message,
telephone call or negotiation when they have already explicitly delegated those activities within an agreed mission scope.
Kino should understand the difference between authorisation to research, contact, negotiate, purchase, disclose information and
enter binding commitments. Respect provider-specific approval requirements.")

What a person let Kino do IN THEIR NAME, per mission. Six separate kinds of authority - one never implies a heavier one:
  research   look things up, read public pages, compare            - always allowed (nothing goes out in their name)
  contact    write to / call a business or a person for them        - their yes, once, for that mission's scope
  negotiate  discuss price / terms for them (implies contact)        - their yes, with a ceiling when money is discussed
  purchase   pay / order something for them                          - their yes with an amount; the payment rail checks again
  disclose   share their details (name, phone, address, documents)   - only the fields they named
  commit     sign, book, accept a contract or a binding date         - their explicit yes for THAT commitment
  publish    put something online in their name (their site, page)   - their yes for THAT content in THAT place; no money in
             it (2026-12-08: it was filed under commit, which needs an amount - a member's "put it on my site" could
             never be recorded, and her site could not be updated)

How a grant is recorded: Kino writes the grant with the person's OWN words (quote). The code checks the quote really is in that
person's chat (a message they wrote, last 30 days) - a grant Kino imagined is refused. Then every act inside that scope goes
without asking again (no permission request per message). Outside the scope, over the ceiling, past the date, or a field not
named -> refused here, whatever the model thinks. Provider rules (kino_site_rules) still apply on top: a site that only lets
the account holder pay stays that way.

2026-12-08 (independent review: "verifying that words exist in a conversation does not prove that they authorise the proposed
action. Bind explicit approval to the actual mission, permitted actions, recipient, amount, information disclosure and
duration. Prevent reuse of unrelated approvals"). A grant is now bound, and every binding is checked in code:
  mission     the grant belongs to ONE open mission of THAT person in THAT chat; it dies when the mission closes
  the message their words must be ONE message they wrote, after the mission began (or just before it), and that message can
              back grants for ONE mission only - a yes given for something else is never reused
  meaning     a reader (JUDGE) reads their message next to what Kino had proposed just before and the mission, and says which
              kinds of act, which recipient, which amount and which details that yes really covers. Words that are merely
              present ("yes", "ok") prove nothing by themselves. No reader available -> no grant (fail closed)
  recipient   purchase / commit / disclose need a named counterpart; contact / negotiate may be open ("any plumber nearby")
              only when the reader finds they left the choice to Kino
  amount      purchase / commit / negotiate-with-money carry a ceiling; what is used is counted
  disclosure  only the named details, to the named counterpart
  duration    every grant ends: the hours they said, else DEFAULT_H, and never later than the mission's own deadline
may() refuses when the mission is unknown or closed, when no recipient is given, and when anything is outside the grant.

Field-agnostic (any kind of mission, any country). Test accounts (kctest...) can be granted authority for the code path, but
kino_work still never lets a test mission reach anyone.
"""
import json, os, time, threading

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_authority.json")
AUDIT = os.path.join(HERE, "kino_authority_audit.jsonl")
CHATS = os.path.join(HERE, "chats")
try:
    import kino_state as _KS
    _LK = _KS.xlock("kino_authority")
except Exception:
    _LK = threading.RLock()

ACTS = ("research", "contact", "negotiate", "purchase", "disclose", "commit", "publish")
IMPLIES = {"negotiate": ("contact",)}             # negotiating means talking to them; nothing else is implied
QUOTE_DAYS = 30
DEFAULT_H = 14 * 24                               # a grant with no stated duration
BEFORE_S = 3600                                   # their yes may come up to an hour before the mission record was opened
# 2026-12-15 (a client's price change waited: she asked at 01:42, Kino was down all night and opened the mission at 08:01 -
# her own ask was refused as "a yes for something else"): for PUBLISH only (a change to their own thing, nothing to pay), the
# ask the mission was opened FROM may be older - up to 48 h; the reader is told how old it is and must see that this mission
# is that very ask. Money, contact, sharing and commitments keep the 1 h rule.
ORIGIN_S = 48 * 3600
CHAT_HAS = None                                   # tests may set (uid, cid, quote) -> bool | {"t", "text", "before"}
JUDGE = None                                      # tests may set (ask: dict) -> {"acts": [...], "amount_eur", ...}
MISSION = None                                    # tests may set (scope) -> mission dict | None
CLOSED = ("completed", "cancelled", "refunded", "failed", "done", "closed", "dropped")


def _j():
    try:
        d = json.load(open(STORE, encoding="utf-8"))
    except Exception:
        d = {}
    d.setdefault("grants", {})                    # scope id (a mission id) -> [grant, ...]
    return d


def _save(d):
    tmp = STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STORE)


def _audit(scope, ev, **kw):
    try:
        with open(AUDIT, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict({"t": round(time.time(), 1), "scope": scope, "ev": ev}, **kw), ensure_ascii=False) + "\n")
    except Exception:
        pass


def _norm(s):
    return " ".join(str(s or "").lower().split())


def their_message(uid, cid, quote):
    """the ONE message they wrote (in that chat, last 30 days) that holds these words -> {"t", "text", "before" (what Kino had
    said just before), "key"} or None. Kino's own words and a helper's never count."""
    q = _norm(quote)
    if len(q) < 2:
        return None
    if CHAT_HAS:
        r = CHAT_HAS(uid, cid, quote)
        if not r:
            return None
        r = dict(r) if isinstance(r, dict) else {"t": time.time(), "text": str(quote), "before": ""}
        r.setdefault("key", "%s:%s:%s" % (cid, int(float(r.get("t") or 0)), abs(hash(_norm(r.get("text")))) % 10 ** 8))
        return r
    try:
        c = json.load(open(os.path.join(CHATS, str(cid) + ".json"), encoding="utf-8"))
    except Exception:
        return None
    if not uid or c.get("uid") != uid:
        return None
    # 2026-12-18 (watch: the owner's "Ask them" to Kino's Stoelzle proposal was refused 3 times - "nothing was proposed just
    # before"): Kino's messages are stored with role "ai", which this never read, so every short yes was judged blind.
    # Now his last two messages before theirs are what he had proposed.
    since, before, hit = time.time() - QUOTE_DAYS * 86400, [], None
    for m in c.get("msgs") or []:
        t = float(m.get("t") or 0) / (1000 if float(m.get("t") or 0) > 1e11 else 1)
        if m.get("role") == "user" and t >= since and q in _norm(m.get("text")):
            hit = {"t": t, "text": str(m.get("text") or "")[:1500], "before": "\n---\n".join(before),   # the LAST such message
                   "key": "%s:%s:%s" % (cid, int(t), abs(hash(_norm(m.get("text")))) % 10 ** 8)}
        elif m.get("role") in ("ai", "kino", "assistant", "bot") and m.get("text"):
            before = (before + [str(m.get("text"))[-1500:]])[-2:]
    return hit


def said_it(uid, cid, quote):
    return bool(their_message(uid, cid, quote))


def _closed(m):
    st = str(m.get("status") or "")
    return st in CLOSED or ("hist" not in m and "funds" not in m and st not in ("open", "working", "waiting", "watching", ""))


def _mission(scope):
    """the mission this scope is (a member's mission or a helper mission) -> dict or None"""
    if MISSION:
        return MISSION(scope)
    for mod in ("kino_missions", "kino_gateway"):
        try:
            m = __import__(mod).get(str(scope))
            if m:
                return m
        except Exception:
            pass
    return None


_JUDGE_SYS = """You check whether a person really authorised an assistant to act IN THEIR NAME. You get: the mission, what the
assistant had proposed just before, the person's own message, and what the assistant now claims it was allowed to do.
Kinds of act (one never implies a heavier one): contact (write to / call someone for them), negotiate (discuss price or terms),
purchase (pay or order), disclose (share their personal details), commit (sign, book, accept something binding),
publish (put something online in their name - on their own site or page - with nothing to pay; the recipient is that place).
Read the person's message in its context. A yes covers only what was actually proposed to them or what they said themselves.
A person who asks for a change to THEIR OWN thing (their site, page, document, image, file) is giving the go to make it and
put it in place there, the way a client's request is a freelancer's go: that ask is a yes to publish it on that place of theirs.
It is not a yes to anything that binds them or reaches other people - spending, a commitment, contacting someone in their
name, sharing their details each need their own clear yes.
If their message was written hours before the mission was opened, it counts only when this mission is exactly what that
message asked for (the mission was opened from it); a yes they gave for an earlier, different thing does not carry over.
A general yes, a yes to something else, politeness, or a question is NOT an authorisation. Never fill a gap in their favour.
JSON only: {"about_this_mission": true|false, "acts": [the kinds they clearly said yes to - maybe none],
"amount_eur": the highest amount they agreed to spend or commit, or null if they named / accepted none,
"counterpart_ok": true if the recipient claimed is the one they agreed to (or they left the choice to the assistant), else false,
"counterpart_open": true only if they clearly left the choice of who to the assistant,
"fields": [of the details claimed, those they clearly allowed to be shared],
"hours": for how long they said it holds, or null, "why": "one short line"}"""


def _judge(ask, scope=""):
    """-> the reader's verdict (dict) or None when no reader could answer (then nothing is granted)"""
    if JUDGE:
        return JUDGE(ask)
    try:
        import robot_warm as W
    except Exception:
        return None
    # 2026-12-08: reading their yes is part of the work on THEIR mission - it is booked on it (a member's site waited:
    # the work had room, this reading ran apart from it and was refused at the day's ceiling)
    _was = getattr(W._TL, "job", "")
    try:
        W._TL.job = _was or str(scope or "")
        return W.ask_json(_JUDGE_SYS, json.dumps(ask, ensure_ascii=False), models=("sonnet", "haiku"), timeout=60,
                          log=os.path.join(HERE, "kino_authority.log"), warm=False)
    except Exception:
        return None
    finally:
        W._TL.job = _was


def grant(scope, uid, cid, acts, quote, max_eur=None, fields=(), counterpart="", until_h=None, what="", by="person"):
    """record what they let Kino do for this scope (a mission id). acts: some of ACTS. quote: their own words. max_eur: a
    ceiling for negotiate/purchase/commit. fields: what may be disclosed. counterpart: who. Returns "ok ..." or why not.
    by="owner" is the owner's own decision in the admin (never reachable from a work step)."""
    acts = [a for a in (acts if isinstance(acts, (list, tuple)) else str(acts or "").replace(",", " ").split()) if a in ACTS]
    acts = [a for a in acts if a != "research"]
    if not acts:
        return "say which kind, in \"acts\" (a list): %s" % ", ".join(ACTS[1:])
    # 2026-12-09: publishing / changing THEIR OWN page or file is "publish" - "commit" is a binding promise to a third party
    # with an amount; the money/recipient checks below are for those only
    money = [a for a in acts if a in ("purchase", "commit")]
    if money and max_eur is None:
        return "a %s needs the amount they agreed (max_eur)" % "/".join(money)
    if "disclose" in acts and not fields:
        return "disclose needs the exact details they let you share (fields)"
    if [a for a in acts if a in ("purchase", "commit", "disclose")] and not str(counterpart or "").strip():
        return "a purchase / commitment / sharing of their details needs WHO it is with (counterpart)"
    m = _mission(scope)
    if not m:
        return "refused: no such mission - authority is always for one known mission"
    if _closed(m):
        return "refused: that mission is closed (%s)" % m.get("status")
    fields = [_norm(f) for f in fields][:8]
    msg, verdict, open_cp = None, None, False
    if by != "owner":
        if not uid or m.get("uid") != uid or (m.get("cid") and cid and m.get("cid") != cid):
            return "refused: that mission is not this person's (or not this conversation's)"
        msg = their_message(uid, cid, quote)
        if not msg:
            return ("refused: these words are not in their chat - a grant needs what THEY wrote (copy their exact words), "
                    "never what you think they meant")
        t0 = float(m.get("t") or m.get("created") or ((m.get("hist") or [[0]])[0][0]) or 0)
        t0 = t0 / (1000 if t0 > 1e11 else 1)
        early_h = None
        if t0 and float(msg["t"]) < t0 - BEFORE_S:
            if set(acts) <= {"publish"} and float(msg["t"]) >= t0 - ORIGIN_S:
                early_h = round((t0 - float(msg["t"])) / 3600.0, 1)
            else:
                return "refused: they wrote that before this mission existed - a yes given for something else is not reused"
        with _LK:
            for sc, G in _j()["grants"].items():
                if sc != str(scope) and any(g.get("msg") == msg["key"] for g in G):
                    return "refused: that message already backs their yes for another mission (%s) - one yes, one mission" % sc
        verdict = _judge({"mission": str(m.get("what") or m.get("objective") or "")[:600],
                          "assistant_proposed_just_before": msg.get("before") or "",
                          "their_message": msg["text"],
                          "claimed": {"acts": acts, "max_eur": max_eur, "counterpart": str(counterpart or ""), "share": fields,
                                      "hours": until_h},
                          **({"their_message_written_hours_before_the_mission_was_opened": early_h} if early_h else {})}, scope)
        if not isinstance(verdict, dict):
            return "refused: their yes could not be read right now - nothing is granted on a guess; try again in a moment"
        if verdict.get("about_this_mission") is False:
            return "refused: what they wrote is not about this mission (%s)" % str(verdict.get("why") or "")[:120]
        ok_acts = set(a for a in verdict.get("acts") or [] if a in ACTS)
        ok_acts |= {i for a in ok_acts for i in IMPLIES.get(a, ())}
        miss = [a for a in acts if a not in ok_acts]
        if miss:
            # 2026-12-09 (a client's publish stalled 4 tries: he asked for "commit" while her words said yes to publish) - say
            # what their words DO allow, so he records that instead of asking her a yes she already gave
            _do = sorted(ok_acts - {"research"})
            return "refused: their words do not say yes to: %s (%s).%s" % (
                ", ".join(miss), str(verdict.get("why") or "")[:120],
                (" Their words DO say yes to: %s - record exactly that (acts) and go on." % ", ".join(_do)) if _do
                else " When it is a change they asked for on their own page or file, their ask is the go - quote that ask"
                     " of theirs. Otherwise ask them plainly for exactly that.")
        if max_eur is not None:
            try:
                amt = float(verdict.get("amount_eur"))
            except Exception:
                amt = None
            if amt is None:
                return "refused: they named or accepted no amount - ask them for the ceiling"
            if float(max_eur) > amt + 0.005:
                return "refused: they agreed to %.2f EUR at most, not %.2f" % (amt, float(max_eur))
        if str(counterpart or "").strip() and verdict.get("counterpart_ok") is not True:
            return "refused: their yes was not for that recipient (%s)" % str(counterpart)[:80]
        open_cp = verdict.get("counterpart_open") is True
        if not str(counterpart or "").strip() and not open_cp:
            return "refused: they did not leave the choice of WHO to you - name the recipient they agreed to (counterpart)"
        okf = [_norm(f) for f in verdict.get("fields") or []]
        badf = [f for f in fields if f not in okf]
        if badf:
            return "refused: they did not let you share: %s" % ", ".join(badf)
        try:
            if verdict.get("hours") is not None and (until_h is None or float(until_h) > float(verdict["hours"])):
                until_h = float(verdict["hours"])
        except Exception:
            pass
    hours = float(until_h) if until_h else DEFAULT_H
    until = time.time() + hours * 3600
    try:
        dl = float(m.get("deadline") or 0)
        if dl > time.time():
            until = min(until, dl + 86400)        # never outlives the mission's own deadline by more than a day
    except Exception:
        pass
    g = {"acts": sorted(set(acts) | {i for a in acts for i in IMPLIES.get(a, ())}), "quote": str(quote)[:300],
         "max_eur": None if max_eur is None else round(float(max_eur), 2), "fields": fields,
         "counterpart": str(counterpart or "")[:120], "counterpart_open": bool(open_cp and not str(counterpart or "").strip()),
         "what": str(what or "")[:200], "uid": uid, "cid": cid, "by": by, "t": round(time.time()), "until": until,
         "used_eur": 0.0, "msg": (msg or {}).get("key"), "msg_t": (msg or {}).get("t"),
         "read": str((verdict or {}).get("why") or "")[:160]}
    with _LK:
        d = _j()
        d["grants"].setdefault(str(scope), []).append(g)
        _save(d)
    _audit(scope, "grant", acts=g["acts"], max_eur=g["max_eur"], fields=g["fields"], by=by, counterpart=g["counterpart"],
           until=round(until), msg=g["msg"])
    return "ok - for %s you may now %s without asking again%s%s, until %s" % (
        scope, ", ".join(g["acts"]), (" (up to %.2f EUR)" % g["max_eur"]) if g["max_eur"] else "",
        (" with " + g["counterpart"]) if g["counterpart"] else "", time.strftime("%d/%m %H:%M", time.localtime(until)))


def revoke(scope, acts=None, by="person"):
    with _LK:
        d = _j()
        G = d["grants"].get(str(scope)) or []
        for g in G:
            g["acts"] = [a for a in g["acts"] if acts and a not in acts]
        d["grants"][str(scope)] = [g for g in G if g["acts"]]
        _save(d)
    _audit(scope, "revoke", acts=acts, by=by)
    return "ok"


def grants(scope):
    now = time.time()                             # a grant without an end (written before 2026-12-08) no longer counts
    return [g for g in _j()["grants"].get(str(scope)) or [] if g.get("until") and g["until"] > now]


def _key(x):
    """a name compared without spaces, dots, dashes or case (Garage Dupont ~ contact@garage-dupont.fr)"""
    return "".join(ch for ch in _norm(x) if ch.isalnum())


def _same_party(granted, asked):
    """is the recipient the one their yes named? An IDENTITY check, not a reading of meaning: the same name written the same
    way, or every whole word of one found as a whole word in the other (Garage Dupont ~ contact@garage-dupont.fr). A piece
    of a word never counts (2026-12-08: "Ama" passed for "Amazon"). Anything else is another party -> he asks again."""
    a, b = _key(granted), _key(asked)
    if not a or not b:
        return False
    if a == b:
        return True
    wa, wb = (set("".join(ch if ch.isalnum() else " " for ch in _norm(x)).split()) for x in (granted, asked))
    small, big = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
    return bool(small) and small <= big


def may(scope, act, eur=0.0, fields=(), counterpart=""):
    """"" = allowed, else why not. research is always allowed. Everything in their name needs: a known, open mission; a live
    grant for that kind of act; the recipient the grant names (a grant left open by them accepts any); the money within the
    ceiling minus what was already committed; every detail to be shared named in the grant. Anything missing -> refused."""
    if act not in ACTS:
        return "unknown kind of act %s" % act
    if act == "research":
        return ""
    m = _mission(scope)
    if not m:
        return "not delegated: no such mission (%s) - nothing goes out in anyone's name without one" % scope
    if _closed(m):
        return "not delegated: mission %s is closed (%s) - their yes ended with it" % (scope, m.get("status"))
    G = [g for g in grants(scope) if act in g["acts"]]
    if not G:
        return ("not delegated: they have not let you %s for this (%s). Ask them once, plainly, what you would do in their "
                "name - then record their yes (authority) and go on without asking again" % (act, scope))
    eur = float(eur or 0)
    if not str(counterpart or "").strip():
        return "say who it is for / to (the recipient) - their yes is tied to a recipient"
    why = "not for that counterpart - their yes covered someone else"
    for g in G:
        if not g.get("counterpart_open") and not _same_party(g.get("counterpart"), counterpart):
            continue
        if act in ("purchase", "commit") and (g.get("max_eur") is None or eur <= 0):
            why = "a %s needs its amount, inside the ceiling they agreed" % act
            continue
        if eur and (g.get("max_eur") is None or eur + float(g.get("used_eur") or 0) > float(g["max_eur"]) + 0.005):
            why = "over what they agreed for this - ask them again with the new amount (re-authorisation)"
            continue
        miss = [f for f in fields if _norm(f) not in g.get("fields", [])]
        if act == "disclose" and (miss or not fields):
            why = "they did not let you share: %s" % (", ".join(miss) or "(say which details)")
            continue
        return ""
    return why


DIRECT = None                                     # tests may set (ask: dict) -> {"asked": bool, "why": ""}
_DIRECT_SYS = """An assistant is about to send a message to a third party because, it says, the person asked for it in the
conversation. You get the person's own recent messages (only theirs), the recipient and the message. Did the person clearly
ask for, or clearly agree to, THIS message being sent to THIS recipient? A vague wish, a question, or a yes to something
else is not enough. JSON only: {"asked": true|false, "why": "one short line"}"""


def direct(uid, cid, counterpart, message, hours=48):
    """a send asked for in the conversation itself (no mission): "" when THEIR recent messages ask for this message to this
    recipient, else why not. Bound to that recipient and that message; nothing is kept for later. Unreadable -> refused."""
    try:
        c = json.load(open(os.path.join(CHATS, str(cid) + ".json"), encoding="utf-8"))
    except Exception:
        c = None
    if DIRECT is None and (not c or not uid or c.get("uid") != uid):
        return "the conversation could not be read - nothing is sent"
    since, mine = time.time() - hours * 3600, []
    for m in (c or {}).get("msgs") or []:
        t = float(m.get("t") or 0) / (1000 if float(m.get("t") or 0) > 1e11 else 1)
        if m.get("role") == "user" and t >= since and m.get("text"):
            mine.append(str(m["text"])[:800])
    ask = {"their_recent_messages": mine[-8:], "recipient": str(counterpart)[:160], "message": str(message)[:3000]}
    try:
        if DIRECT:
            j = DIRECT(ask)
        else:
            import robot_warm as W
            j = W.ask_json(_DIRECT_SYS, json.dumps(ask, ensure_ascii=False), models=("sonnet", "haiku"), timeout=60,
                           log=os.path.join(HERE, "kino_authority.log"), warm=False)
    except Exception:
        j = None
    ok = isinstance(j, dict) and j.get("asked") is True
    _audit("chat:" + str(cid), "direct_ok" if ok else "direct_refused", counterpart=str(counterpart)[:80],
           why=str((j or {}).get("why") or "unreadable")[:160])
    if ok:
        return ""
    return ("they did not clearly ask for this to be sent to %s (%s) - ask them plainly, then send" % (
        str(counterpart)[:60], str((j or {}).get("why") or "their request could not be read right now")[:120]))


LEAK = None                                       # tests may set (ask: dict) -> {"extra": [...]}
_LEAK_SYS = """A message is about to be sent to a third party on behalf of a person. List every PERSONAL detail of that person
which the message shares (for example: full name, first name, phone, email, home address, date of birth, identity or document
numbers, health, money, family, employer, photos, documents) and which is NOT covered by the list of details they allowed.
The assistant's own name, the business written to, and the plain subject of the request are not personal details.
JSON only: {"extra": ["detail not allowed", ...]}  (an empty list when nothing beyond the allowed details is shared)"""


def leaks(scope, text, counterpart="", person=""):
    """personal details of theirs that this text shares beyond what they let Kino share with that recipient -> [..] ;
    [] = nothing beyond the grant; None = could not be read (the caller does not send)"""
    allowed = []
    for g in grants(scope):
        if "disclose" in g["acts"] and (g.get("counterpart_open") or _same_party(g.get("counterpart"), counterpart)):
            allowed += g.get("fields") or []
    ask = {"allowed_details": sorted(set(allowed)), "person": person, "recipient": counterpart, "message": str(text)[:4000]}
    try:
        if LEAK:
            j = LEAK(ask)
        else:
            import robot_warm as W
            j = W.ask_json(_LEAK_SYS, json.dumps(ask, ensure_ascii=False), models=("haiku", "sonnet"), timeout=45,
                           log=os.path.join(HERE, "kino_authority.log"), warm=False)
    except Exception:
        j = None
    if not isinstance(j, dict) or not isinstance(j.get("extra"), list):
        return None
    out = [str(x)[:60] for x in j["extra"] if str(x).strip()]
    if out:
        _audit(scope, "leak_stopped", extra=out[:6], counterpart=str(counterpart)[:80])
    return out


def use(scope, act, eur, counterpart=""):
    """money committed under a grant (so two purchases cannot both fit the same ceiling)"""
    with _LK:
        d = _j()
        for g in d["grants"].get(str(scope)) or []:
            if not g.get("until") or g["until"] <= time.time():
                continue
            if counterpart and not g.get("counterpart_open") and not _same_party(g.get("counterpart"), counterpart):
                continue
            if act in g["acts"] and g.get("max_eur") is not None and \
                    float(g.get("used_eur") or 0) + float(eur) <= float(g["max_eur"]) + 0.005:
                g["used_eur"] = round(float(g.get("used_eur") or 0) + float(eur), 2)
                _save(d)
                _audit(scope, "use", act=act, eur=eur)
                return True
    return False


def block(scope, lang="en"):
    """what One Mind sees for this mission - so he neither asks again for what is delegated nor acts beyond it"""
    G = grants(scope)
    if not G:
        return ("AUTHORITY for %s: research only. Anything in their name (contacting, negotiating, buying, sharing their details, "
                "committing them) waits for their yes to THAT kind of act - ask once, for the whole scope, not per message." % scope)
    L = []
    for g in G:
        bits = ", ".join(g["acts"])
        if g.get("max_eur") is not None:
            bits += " up to %.2f EUR (%.2f used)" % (g["max_eur"], g.get("used_eur") or 0)
        if g.get("fields"):
            bits += "; may share: " + ", ".join(g["fields"])
        bits += "; with: " + (g.get("counterpart") or "whoever fits (they left you the choice)")
        bits += "; until " + time.strftime("%d/%m", time.localtime(g["until"]))
        L.append(bits)
    return ("AUTHORITY for %s (their own yes - act inside it WITHOUT asking again; beyond it, ask): %s. Never implied: a "
            "contact is not a purchase, a negotiation is not a commitment." % (scope, " | ".join(L)))
