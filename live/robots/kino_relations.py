"""kino_relations.py (2026-12-09, owner review point 8: consent-based relational memory).

A member asked Kino to understand her relationship with another person and to connect their shared projects. This is the
place where that lives - and the only place. Rules, enforced by code (never by the model's good will):

  people       a person counts as VERIFIED only by their own logged-in account (they tapped a card from it) or by the owner
               vouching for them from the owner's login. A claim in chat ("I am X's sister") verifies nothing.
  relations    a link between two people is ACTIVE only when BOTH confirmed it, each from their own account. Until then it is
               a statement by one side, shown to nobody else and used for nothing.
  projects     a shared project has members (each joined by their own tap), shared notes and joint commitments.
  grants       what one person allows to flow into ONE project, in their own words (scope). Granted by each party for their own
               side; consent for project A is not consent for project B; there is no blanket grant.
               A note or a commitment is always filed UNDER the grant of its author: revoke the grant and, from that instant,
               nobody else sees what was filed under it (the record stays, marked revoked, for the author and the audit).
  provider     block(uid, cue) -> the shared-project context for THIS reader only: their own items, and the other members'
               items whose grant is active. Nothing here reads a chat, an email, a memory or any other store: being connected
               never opens anybody's private conversations, and the owner is treated exactly as a member.
  relevance    which project the moment is about is judged by MEANING (kino_recall.similar), never by words. No answer from the
               embedding -> only one-line headlines (it decides nothing).

Consent capture: Kino writes a #projet line -> propose_*() makes a PENDING item -> the app shows a confirm card in the chat of
the one person who must decide -> their tap -> confirm(key, uid) from their own logged-in session. Revocation needs no card:
revoke() takes effect at once.

Store robots/kino_relations.json (git-ignored), created lazily on the first confirmed change.
"""
import io
import json
import os
import secrets
import threading
import time

import kino_state

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_relations.json")
LOG = os.path.join(HERE, "kino_relations.log")
_LK = kino_state.xlock("kino_relations")
OWNER_PERSON = "kino"          # the owner's person key (persons.json maps his logins to it)
OWNER_WORD = "matsy"           # how a member names the owner in a #projet line (the owner's public name, not a member's)
PENDING_TTL = 3 * 86400        # a card left untouched expires
INVITE_TTL = 7 * 86400         # an invite code for a person who is not the owner
BAR = 0.45                     # meaning closeness above which a project is "what this moment is about"
MAXP = 12                      # projects a person may have open at once
CLOCK = time.time              # tests replace this module clock (never time.time globally)
PERSON = None                  # tests: a function uid -> person; live: kino_own.person (persons.json)


def _person(uid):
    if PERSON:
        return PERSON(uid) or ""
    try:
        return __import__("kino_own").person(uid) or ""
    except Exception:
        return str(uid or "")


def _log(s):
    try:
        with io.open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), s))
    except Exception:
        pass


def _empty():
    return {"people": {}, "relations": {}, "projects": {}, "grants": {}, "pending": {}, "invites": {}, "disclosed": {}}


def _load():
    d = kino_state.read(STORE, default=None)
    if not isinstance(d, dict):
        d = _empty()
    for k, v in _empty().items():
        d.setdefault(k, v)
    return d


def _mut(fn):
    with _LK:
        d = _load()
        out = fn(d)
        kino_state.write(STORE, d)
        return out


def _clean(s, n):
    return " ".join(str(s or "").split())[:n]


def _id(p):
    return p + secrets.token_hex(5)


def _verify(d, p, name, how="account"):
    """their own logged-in tap (or the owner's word) verifies a person; a later owner vouch is kept on top"""
    r = d["people"].setdefault(p, {"verified_by": how, "t": CLOCK()})
    if how == "owner":
        r["verified_by"] = "owner"
    if name and not r.get("name"):
        r["name"] = _clean(name, 40)
    return r


def _name(d, p):
    if p == OWNER_PERSON:
        return "Matsy"
    return (d["people"].get(p) or {}).get("name") or "?"


# ------------------------------------------------------------------ consent capture: proposals (nothing is active yet)
def _pend(d, kind, who, txt_fr, txt_en, **kw):
    now = CLOCK()
    for k, x in list(d["pending"].items()):                 # expired cards go
        if now - float(x.get("t") or 0) > PENDING_TTL:
            d["pending"].pop(k, None)
    key = _id("q")
    d["pending"][key] = dict(kw, kind=kind, who=who, t=now, fr=txt_fr, en=txt_en)
    return {"key": key, "for": who, "fr": txt_fr, "en": txt_en, "kind": kind}


def _is_test(uid):
    """2026-12-22 (audit): the one test rule (kino_state). Unit tests with synthetic kctest members replace this."""
    try:
        return bool(__import__("kino_state").is_test_uid(str(uid or "")))
    except Exception:
        return str(uid or "").startswith(("kctest", "probe", "evolve_probe", "lab_"))


def propose_start(uid, project, kind="", scope="", other=""):
    """a member wants a shared project with someone (other = OWNER_WORD, or "" for an invite code they hand over themselves).
    -> pending card for THIS member, or {"err": ...}. kind = what the other person is to them, in their words (optional)."""
    if _is_test(uid):                     # 2026-12-22 (owner: every channel protected during tests)
        return {"err": "test account - shared projects are for real members only"}
    p, project, kind, scope = _person(uid), _clean(project, 80), _clean(kind, 60), _clean(scope, 300)
    other = str(other or "").strip().lower()
    if not p or len(project) < 2:
        return {"err": "project name missing"}
    if other not in ("", OWNER_WORD):
        return {"err": "the other person is named only as %s or reached by an invite code" % OWNER_WORD}
    if other == OWNER_WORD and p == OWNER_PERSON:
        return {"err": "that is yourself"}
    with_ = "Matsy" if other else "la personne à qui tu donneras le code"
    fr = "Créer le projet partagé « %s » avec %s.%s%s Rien de tes autres conversations n'y entre." % (
        project, with_, (" Lien déclaré : %s." % kind) if kind else "",
        (" Ce que tu acceptes d'y partager : %s." % scope) if scope else " Tu ne partages rien pour l'instant.")
    en = "Create the shared project \"%s\" with %s.%s%s Nothing from your other conversations goes into it." % (
        project, "Matsy" if other else "the person you give the code to", (" Stated link: %s." % kind) if kind else "",
        (" What you agree to share there: %s." % scope) if scope else " You share nothing for now.")
    return _mut(lambda d: _pend(d, "start", p, fr, en, project=project, link=kind, scope=scope, other=other))


def propose_grant(uid, pid, scope):
    """a member allows something more to flow into ONE project they are in -> pending card for them"""
    p, scope = _person(uid), _clean(scope, 300)
    if len(scope) < 3:
        return {"err": "scope missing"}

    def f(d):
        pr = d["projects"].get(pid)
        if not pr or not _member(pr, p):
            return {"err": "not a member of that project"}
        return _pend(d, "grant", p, "Partager dans le projet « %s » (et seulement lui) : %s" % (pr["name"], scope),
                     "Share into the project \"%s\" (and only that one): %s" % (pr["name"], scope), pid=pid, scope=scope)
    return _mut(f)


def invite_open(code, uid):
    """the invited person, in THEIR chat, gives the code -> pending join card for them (never for the inviter)"""
    if _is_test(uid):                     # 2026-12-22: a test account never joins a real member's project
        return {"err": "test account"}
    p, code = _person(uid), str(code or "").strip()

    def f(d):
        iv = d["invites"].get(code)
        if not iv or iv.get("used") or CLOCK() - float(iv.get("t") or 0) > INVITE_TTL:
            return {"err": "unknown or expired code"}
        pr = d["projects"].get(iv["pid"])
        if not pr or iv["by"] == p:
            return {"err": "unknown or expired code"}
        if _member(pr, p):
            return {"err": "already a member"}
        return _join_card(d, pr, iv["pid"], p, code=code, rel=iv.get("rel"))
    return _mut(f)


def _join_card(d, pr, pid, p, code="", rel=""):
    by = _name(d, pr["created_by"])
    k = (d["relations"].get(rel) or {}).get("kind") or ""
    return _pend(d, "join", p,
                 "%s t'invite dans son projet partagé « %s »%s. En rejoignant, tu ne partages rien : tu choisiras plus tard, "
                 "projet par projet, ce que tu acceptes d'y mettre." % (by, pr["name"], (" (lien qu'il/elle a déclaré : %s)" % k) if k else ""),
                 "%s invites you to the shared project \"%s\"%s. Joining shares nothing of yours: later you choose, project by project, "
                 "what you agree to put there." % (by, pr["name"], (" (link they stated: %s)" % k) if k else ""),
                 pid=pid, code=code, rel=rel)


# ------------------------------------------------------------------ the tap: confirm / decline (from the person's own login)
def confirm(key, uid, name=""):
    """the one person a card is for taps Confirm from their own logged-in session -> what changed, or {"err": ...}.
    The result may carry deliver={"to": person, "card": pending} (a card the app shows in that person's main chat) and/or
    code (an invite code the member hands over themselves)."""
    p = _person(uid)

    def f(d):
        q = d["pending"].get(key)
        if not q:
            return {"err": "missing"}
        if q.get("who") != p:
            _log("CONFIRM_REFUSED key=%s by=%s (card is for another person)" % (key, p))
            return {"err": "not yours"}
        if CLOCK() - float(q.get("t") or 0) > PENDING_TTL:
            d["pending"].pop(key, None)
            return {"err": "old"}
        d["pending"].pop(key, None)
        _verify(d, p, name)
        now, out = CLOCK(), {"ok": True, "kind": q["kind"]}
        if q["kind"] == "start":
            if sum(1 for pr in d["projects"].values() if _member(pr, p)) >= MAXP:
                return {"err": "too many projects"}
            pid = _id("p")
            d["projects"][pid] = {"name": q["project"], "created_by": p, "t": now, "members": {p: {"t": now}}, "notes": [],
                                  "commitments": []}
            rid = _id("r")
            target = OWNER_PERSON if q.get("other") == OWNER_WORD else ""
            d["relations"][rid] = {"a": p, "b": target, "kind": q.get("link") or "", "stated_by": p, "confirmed": [p], "t": now,
                                   "pid": pid}
            if q.get("scope"):
                g = _id("g")
                d["grants"][g] = {"project": pid, "from": p, "scope": q["scope"], "granted_at": now, "revoked_at": None}
            out.update(pid=pid, project=q["project"])
            if target:
                out["deliver"] = {"to": target, "card": _join_card(d, d["projects"][pid], pid, target, rel=rid)}
            else:
                code = secrets.token_urlsafe(6)
                d["invites"][code] = {"pid": pid, "by": p, "t": now, "rel": rid}
                out["code"] = code
            _log("START %s by=%s target=%s" % (pid, p, target or "code"))
        elif q["kind"] == "join":
            pr = d["projects"].get(q["pid"])
            if not pr:
                return {"err": "missing"}
            pr["members"][p] = {"t": now}
            if q.get("code") and q["code"] in d["invites"]:
                d["invites"][q["code"]]["used"] = now
            r = d["relations"].get(q.get("rel") or "")
            if r is not None and (not r.get("b") or r["b"] == p) and r.get("a") != p:
                r["b"] = p
                if p not in r["confirmed"]:
                    r["confirmed"].append(p)                  # the link is now confirmed by both, each from their own account
            out.update(pid=q["pid"], project=pr["name"])
            _log("JOIN %s by=%s" % (q["pid"], p))
        elif q["kind"] == "grant":
            pr = d["projects"].get(q["pid"])
            if not pr or not _member(pr, p):
                return {"err": "not a member"}
            g = _id("g")
            d["grants"][g] = {"project": q["pid"], "from": p, "scope": q["scope"], "granted_at": now, "revoked_at": None}
            out.update(pid=q["pid"], gid=g, project=pr["name"])
            _log("GRANT %s %s by=%s" % (g, q["pid"], p))
        return out
    return _mut(f)


def decline(key, uid):
    p = _person(uid)

    def f(d):
        q = d["pending"].get(key)
        if not q or q.get("who") != p:
            return {"err": "missing"}
        d["pending"].pop(key, None)
        return {"ok": True}
    return _mut(f)


def card(key):
    """the pending item behind a card (for the app to re-check a tap), or None"""
    return _load()["pending"].get(key)


def vouch(owner_uid, uid, name=""):
    """the owner, from his own login, confirms who a member is (beyond their account)"""
    if _person(owner_uid) != OWNER_PERSON:
        return {"err": "owner only"}
    return _mut(lambda d: (_verify(d, _person(uid), name, how="owner"), {"ok": True})[1])


def verified(uid):
    return (_load()["people"].get(_person(uid)) or {}).get("verified_by") or ""


# ------------------------------------------------------------------ what a member files into a project they granted
def _member(pr, p):
    m = (pr.get("members") or {}).get(p)
    return bool(m) and not m.get("left")


def _active_grant(d, pid, p):
    G = [(k, g) for k, g in d["grants"].items() if g["project"] == pid and g["from"] == p and not g.get("revoked_at")]
    return max(G, key=lambda kg: kg[1]["granted_at"])[0] if G else None


def _file(uid, pid, field, rec):
    p = _person(uid)

    def f(d):
        pr = d["projects"].get(pid)
        if not pr or not _member(pr, p):
            return {"err": "not a member of that project"}
        g = _active_grant(d, pid, p)
        if not g:
            return {"err": "no active sharing permission from this person for this project"}
        r = dict(rec, id=_id("n"), by=p, grant=g, t=CLOCK())
        pr[field].append(r)
        pr[field] = pr[field][-200:]
        return {"ok": True, "id": r["id"], "project": pr["name"], "scope": d["grants"][g]["scope"]}
    return _mut(f)


def add_note(uid, pid, text):
    """their own words, filed into ONE project under their active grant (Kino judged it is within that grant's scope)"""
    text = _clean(text, 600)
    return _file(uid, pid, "notes", {"text": text}) if len(text) >= 3 else {"err": "empty"}


def add_commitment(uid, pid, text, due=""):
    """a joint commitment (who does what, by when), filed under its author's grant"""
    text = _clean(text, 300)
    return _file(uid, pid, "commitments", {"text": text, "due": _clean(due, 30), "status": "open"}) if len(text) >= 3 else {"err": "empty"}


def commitment_done(uid, pid, cid, status="done"):
    p = _person(uid)

    def f(d):
        pr = d["projects"].get(pid)
        if not pr or not _member(pr, p):
            return {"err": "not a member"}
        for c in pr["commitments"]:
            if c["id"] == cid and c["by"] == p:
                c["status"], c["closed"] = status if status in ("done", "dropped") else "done", CLOCK()
                return {"ok": True}
        return {"err": "missing"}
    return _mut(f)


def withdraw(uid, nid):
    """one item of their own taken back (kept in the record, marked)"""
    p = _person(uid)

    def f(d):
        for pr in d["projects"].values():
            for x in pr["notes"] + pr["commitments"]:
                if x["id"] == nid and x["by"] == p:
                    x["withdrawn"] = CLOCK()
                    return {"ok": True}
        return {"err": "missing"}
    return _mut(f)


# ------------------------------------------------------------------ revocation: at once, no card, record kept
def revoke(uid, pid=None, gid=None):
    """their permission(s) end NOW: one grant, every grant for one project, or (pid=None, gid=None) every grant they gave"""
    p = _person(uid)

    def f(d):
        n, now = 0, CLOCK()
        for k, g in d["grants"].items():
            if g["from"] == p and not g.get("revoked_at") and (gid in (None, k)) and (pid in (None, g["project"])):
                g["revoked_at"] = now
                n += 1
        _log("REVOKE by=%s pid=%s gid=%s n=%d" % (p, pid, gid, n))
        return {"ok": True, "revoked": n}
    return _mut(f)


def leave(uid, pid):
    """they leave a project: their grants there end, they stop seeing it"""
    p = _person(uid)

    def f(d):
        pr = d["projects"].get(pid)
        if not pr or not _member(pr, p):
            return {"err": "not a member"}
        pr["members"][p]["left"] = CLOCK()
        for g in d["grants"].values():
            if g["from"] == p and g["project"] == pid and not g.get("revoked_at"):
                g["revoked_at"] = CLOCK()
        return {"ok": True}
    return _mut(f)


# ------------------------------------------------------------------ the provider: what THIS reader may be told
def _visible(d, p, pr, pid):
    """items of one project visible to person p: their own, and others' filed under a grant that is still active"""
    if not _member(pr, p):
        return [], []

    def ok(x):
        if x.get("withdrawn"):
            return False
        if x["by"] == p:
            return True
        g = d["grants"].get(x.get("grant")) or {}
        return _member(pr, x["by"]) and g.get("from") == x["by"] and g.get("project") == pid and not g.get("revoked_at")
    return [x for x in pr["notes"] if ok(x)], [x for x in pr["commitments"] if ok(x)]


def _view(d, p):
    out = []
    for pid, pr in d["projects"].items():
        if not _member(pr, p):
            continue
        N, C = _visible(d, p, pr, pid)
        others = [m for m in pr["members"] if m != p and _member(pr, m)]
        rel = [r for r in d["relations"].values() if r.get("pid") == pid and p in (r.get("a"), r.get("b"))
               and r.get("a") in r.get("confirmed", []) and r.get("b") in r.get("confirmed", [])]
        mine = [g for g in d["grants"].values() if g["project"] == pid and g["from"] == p and not g.get("revoked_at")]
        theirs = [g for g in d["grants"].values() if g["project"] == pid and g["from"] in others and not g.get("revoked_at")]
        out.append({"pid": pid, "name": pr["name"], "others": others, "notes": N, "commitments": C, "rel": rel,
                    "mine": mine, "theirs": theirs})
    return out


def _headline(d, v, p):
    return "%s [%s] avec %s" % (v["name"], v["pid"], ", ".join(_name(d, m) for m in v["others"]) or "personne encore")


def _full(d, v, p, lang):
    L = [_headline(d, v, p)]
    for r in v["rel"]:
        if r.get("kind"):
            L.append("  lien confirmé par les deux : %s" % r["kind"])
    L.append("  ce que TOI tu as accepté d'y partager : %s" % ("; ".join(g["scope"] for g in v["mine"]) or "rien pour l'instant"))
    for g in v["theirs"]:
        L.append("  ce que %s a accepté d'y partager : %s" % (_name(d, g["from"]), g["scope"]))
    for x in v["notes"][-12:]:
        L.append("  - %s (%s) : %s" % ("toi" if x["by"] == p else _name(d, x["by"]), time.strftime("%d/%m", time.gmtime(x["t"])), x["text"]))
    op = [c for c in v["commitments"] if c.get("status") == "open"]
    for c in op[-8:]:
        L.append("  engagement [%s] de %s%s : %s" % (c["id"], "toi" if c["by"] == p else _name(d, c["by"]),
                                                     (" pour le " + c["due"]) if c.get("due") else "", c["text"]))
    return "\n".join(L)


def block(uid, cue="", lang="fr", sim=None):
    """the shared-project context for this reader's turn, or "". Labelled as shared with consent. sim = a meaning
    function (tests); live: kino_recall.similar. Never reads any conversation."""
    p = _person(uid)
    d = _load()
    V = _view(d, p)
    if not V:
        return ""
    rel = [False] * len(V)
    if str(cue or "").strip():
        try:
            S = (sim or __import__("kino_recall").similar)(str(cue)[-1500:], [
                "%s. %s. %s" % (v["name"], " ".join(g["scope"] for g in v["mine"] + v["theirs"]),
                                " ".join(x["text"] for x in v["notes"][-6:] + v["commitments"][-4:])) for v in V])
        except Exception:
            S = None
        if S:
            rel = [s >= BAR for s in S]
    L = [("SHARED PROJECTS - shared WITH CONSENT (each person allowed exactly this, for this project only). Use only what is "
          "here about the other people; you know nothing of their private talks with you and you never say or hint at "
          "anything from them. Consent for one project is not consent for another." if lang == "en" else
          "PROJETS PARTAGÉS - partagés AVEC CONSENTEMENT (chacun a permis exactement ceci, pour ce projet seulement). Sur les "
          "autres personnes, n'utilise que ce qui est ici ; tu ne sais rien de leurs conversations privées avec toi et tu n'en "
          "dis ni n'en laisses deviner rien. Le consentement pour un projet ne vaut pas pour un autre.")]
    for v, r in zip(V, rel):
        L.append(_full(d, v, p, lang) if r else "%s - %d note(s) partagée(s) ; si ça devient le sujet, c'est là." % (
            _headline(d, v, p), len(v["notes"])))
    _disclosed(V, p, rel)
    return "\n".join(L)


def _disclosed(V, p, rel):
    """record of what was put in front of whom (first time only)"""
    new = [(x["id"], x["by"]) for v, r in zip(V, rel) if r for x in v["notes"] + v["commitments"] if x["by"] != p]
    if not new:
        return
    try:
        def f(d):
            for nid, by in new:
                d["disclosed"].setdefault(nid, {}).setdefault(p, CLOCK())
        if any(p not in (_load()["disclosed"].get(nid) or {}) for nid, _ in new):
            _mut(f)
    except Exception:
        pass


def allowed_text(uid):
    """every consented line this reader may hear (for the privacy screen's allow: a shared note keeps its author's marks)"""
    p = _person(uid)
    d = _load()
    return " ".join(x["text"] for v in _view(d, p) for x in v["notes"] + v["commitments"]) + " " + " ".join(
        _name(d, m) for v in _view(d, p) for m in v["others"])


def mine(uid):
    """for a 'my sharing' view: each project, what I granted (active and revoked), what I filed, who saw what of mine"""
    p = _person(uid)
    d = _load()
    out = []
    for pid, pr in d["projects"].items():
        if p not in (pr.get("members") or {}):
            continue
        out.append({"pid": pid, "name": pr["name"], "left": bool(pr["members"][p].get("left")),
                    "grants": [dict(g, id=k) for k, g in d["grants"].items() if g["project"] == pid and g["from"] == p],
                    "filed": [x for x in pr["notes"] + pr["commitments"] if x["by"] == p],
                    "seen_by": {x["id"]: [_name(d, r) for r in d["disclosed"].get(x["id"], {})] for x in pr["notes"] + pr["commitments"]
                                if x["by"] == p}})
    return out


def projects_line(uid):
    """one line for Kino's #projet commands: the ids of this person's projects (theirs to name)"""
    p = _person(uid)
    d = _load()
    return "; ".join("%s=%s" % (pid, pr["name"]) for pid, pr in d["projects"].items() if _member(pr, p))
