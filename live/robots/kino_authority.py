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

How a grant is recorded: Kino writes the grant with the person's OWN words (quote). The code checks the quote really is in that
person's chat (a message they wrote, last 30 days) - a grant Kino imagined is refused. Then every act inside that scope goes
without asking again (no permission request per message). Outside the scope, over the ceiling, past the date, or a field not
named -> refused here, whatever the model thinks. Provider rules (kino_site_rules) still apply on top: a site that only lets
the account holder pay stays that way.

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

ACTS = ("research", "contact", "negotiate", "purchase", "disclose", "commit")
IMPLIES = {"negotiate": ("contact",)}             # negotiating means talking to them; nothing else is implied
QUOTE_DAYS = 30
CHAT_HAS = None                                   # tests / the server may set (uid, cid, quote) -> bool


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


def said_it(uid, cid, quote):
    """the quote is in a message THEY wrote in that chat in the last 30 days (not Kino's words, not a helper's)"""
    q = _norm(quote)
    if len(q) < 2:
        return False
    if CHAT_HAS:
        return bool(CHAT_HAS(uid, cid, quote))
    try:
        c = json.load(open(os.path.join(CHATS, str(cid) + ".json"), encoding="utf-8"))
    except Exception:
        return False
    if uid and c.get("uid") != uid:
        return False
    since = time.time() - QUOTE_DAYS * 86400
    for m in c.get("msgs") or []:
        if m.get("role") == "user" and float(m.get("t") or 0) / (1000 if float(m.get("t") or 0) > 1e11 else 1) >= since:
            if q in _norm(m.get("text")):
                return True
    return False


def grant(scope, uid, cid, acts, quote, max_eur=None, fields=(), counterpart="", until_h=None, what="", by="person"):
    """record what they let Kino do for this scope (a mission id). acts: some of ACTS. quote: their own words. max_eur: a
    ceiling for negotiate/purchase/commit. fields: what may be disclosed (e.g. "first name", "phone"). counterpart: who
    (a business, a kind of provider) - empty = anyone fitting the mission. Returns "ok ..." or why not."""
    acts = [a for a in (acts if isinstance(acts, (list, tuple)) else str(acts or "").replace(",", " ").split()) if a in ACTS]
    if not acts:
        return "say which kind: %s" % ", ".join(ACTS)
    if by != "owner" and not said_it(uid, cid, quote):
        return ("refused: these words are not in their chat - a grant needs what THEY wrote (copy their exact words), "
                "never what you think they meant")
    money = [a for a in acts if a in ("purchase", "commit")]
    if money and max_eur is None:
        return "a %s needs the amount they agreed (max_eur)" % "/".join(money)
    if "disclose" in acts and not fields:
        return "disclose needs the exact details they let you share (fields)"
    g = {"acts": sorted(set(acts) | {i for a in acts for i in IMPLIES.get(a, ())}), "quote": str(quote)[:300],
         "max_eur": None if max_eur is None else round(float(max_eur), 2), "fields": [_norm(f) for f in fields][:8],
         "counterpart": str(counterpart or "")[:120], "what": str(what or "")[:200], "uid": uid, "cid": cid, "by": by,
         "t": round(time.time()), "until": time.time() + float(until_h) * 3600 if until_h else None, "used_eur": 0.0}
    with _LK:
        d = _j()
        d["grants"].setdefault(str(scope), []).append(g)
        _save(d)
    _audit(scope, "grant", acts=g["acts"], max_eur=g["max_eur"], fields=g["fields"], by=by)
    return "ok - for %s you may now %s without asking again%s" % (scope, ", ".join(g["acts"]),
                                                                   (" (up to %.2f EUR)" % g["max_eur"]) if g["max_eur"] else "")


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
    now = time.time()
    return [g for g in _j()["grants"].get(str(scope)) or [] if not g.get("until") or g["until"] > now]


def may(scope, act, eur=0.0, fields=(), counterpart=""):
    """"" = allowed, else why not. research is always allowed. Everything in their name needs a live grant that covers the
    act, the money (eur within the ceiling minus what was already committed) and every field to be shared."""
    if act not in ACTS:
        return "unknown kind of act %s" % act
    if act == "research":
        return ""
    G = [g for g in grants(scope) if act in g["acts"]]
    if not G:
        return ("not delegated: they have not let you %s for this (%s). Ask them once, plainly, what you would do in their "
                "name - then record their yes (authority) and go on without asking again" % (act, scope))
    eur = float(eur or 0)
    for g in G:
        if g.get("counterpart") and counterpart and _norm(g["counterpart"]) not in _norm(counterpart) \
                and _norm(counterpart) not in _norm(g["counterpart"]):
            continue
        if eur and g.get("max_eur") is not None and eur + float(g.get("used_eur") or 0) > float(g["max_eur"]) + 0.005:
            continue
        if act in ("purchase", "commit") and g.get("max_eur") is None:
            continue
        miss = [f for f in fields if _norm(f) not in g.get("fields", [])]
        if act == "disclose" and miss:
            continue
        return ""
    if eur:
        return "over what they agreed for this - ask them again with the new amount (re-authorisation)"
    if fields:
        return "they did not let you share: %s" % ", ".join(fields)
    return "not for that counterpart - their yes covered someone else"


def use(scope, act, eur):
    """money committed under a grant (so two purchases cannot both fit the same ceiling)"""
    with _LK:
        d = _j()
        for g in d["grants"].get(str(scope)) or []:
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
        if g.get("counterpart"):
            bits += "; with: " + g["counterpart"]
        L.append(bits)
    return ("AUTHORITY for %s (their own yes - act inside it WITHOUT asking again; beyond it, ask): %s. Never implied: a "
            "contact is not a purchase, a negotiation is not a commitment." % (scope, " | ".join(L)))
