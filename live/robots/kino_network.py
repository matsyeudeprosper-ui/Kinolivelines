"""kino_network.py (2026-12-19, owner: "Extend Kino's proactive commercial intelligence to benefit his users, not only his own
business ... consenting users and businesses join Kino's supplier and business network ... connect demand with supply, win-win,
transparent agreed compensation ... never disclose confidential information between users or make introductions, commitments
or paid arrangements without consent ... no sales pressure ... integrate with the demand radar, supplier radar, memory and Git").

Four parts, each on top of what already exists (no second channel to a person):
  1. MEMBERSHIP - Kino proposes (#reseau rejoindre ...), the person taps a card in their own chat: what they offer, what they
     look for, what other members may SEE of them, and how they are reached AFTER an introduction both accepted. Leaving is
     immediate (#reseau quitter). Nothing about a person enters the network before their tap.
  2. SCAN - a quiet, slow look-out per person (their own needs from Kino's board + their network profile) against what Kino
     found: public requests from the demand radar (possible customers), checked suppliers from the supplier radar, and other
     members' VISIBLE profiles. A model judges by meaning, at most one clear benefit or (usually) nothing. A find becomes an
     intention of Kino's toward that person (kino_intent, born "opportunity"): he mentions it once at a natural moment, it fades
     if the moment never comes. A person who twice said "not for me" is left alone for weeks.
  3. INTRODUCTION - double opt-in: A taps a card (sees what B shows), then B gets a card (sees only what A shows); only after
     both taps each receives the other's contact. Any compensation for Kino is written ON the cards, and the deal goes into the
     deal book (kino_brokerage) with the disclosure as its evidence.
  4. GIT - radar/kino-network.json in the Bridge: counts, and the needs members agreed to share WITHOUT their name, so Muse and
     Dot can look for suppliers. Never a name, a profile or a contact.
"""
import json, os, secrets, time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_network.json")
LOG = os.path.join(HERE, "kino_network.log")
PUBLISH = "radar/kino-network.json"
PENDING_TTL = 3 * 86400
SCAN_EVERY_S = 72 * 3600         # per person: a friend who keeps his eyes open, not a feed
ROUND_EVERY_S = 3 * 3600
MAX_SCANS = 4                    # model calls per round at most
QUIET_AFTER_NO = 2               # "not for me" twice in a row ...
QUIET_DAYS = 21                  # ... and he stops looking out for them commercially for three weeks
LEAD_DAYS = 30
MIN_CONF = 0.6
NEED_AREAS = ("business", "work", "money")
KINDS = ("customer", "supplier", "partner", "saving")
CLOCK = time.time
PERSON = None                    # tests set a uid -> person function


def _st():
    return __import__("kino_state")


def _log(s):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), s))
    except Exception:
        pass


def _clean(x, n=300):
    return " ".join(str(x or "").split())[:n]


def _person(uid):
    if PERSON:
        return PERSON(uid) or ""
    try:
        return __import__("kino_own").person(uid) or ""
    except Exception:
        return str(uid or "")


def _fix(d):
    for k in ("members", "pending", "intros", "opps", "quiet", "scan_t", "seen_src"):
        d.setdefault(k, {})
    return d


def load(path=None):
    return _fix(_st().read(path or STORE, default=dict) or {})


def _mut(fn, path=None):
    out = []
    _st().update(path or STORE, lambda d: out.append(fn(_fix(d))), default=dict)
    return out[0] if out else None


def _pend(d, kind, who, fr, en, **kw):
    now = CLOCK()
    for k, x in list(d["pending"].items()):
        if now - float(x.get("t") or 0) > PENDING_TTL:
            d["pending"].pop(k, None)
    key = "net" + secrets.token_hex(5)
    d["pending"][key] = dict(kw, kind=kind, who=who, t=now, fr=fr, en=en)
    return {"key": key, "for": who, "fr": fr, "en": en, "kind": kind}


def member(person, path=None):
    m = load(path)["members"].get(person)
    return m if m and not m.get("left") else None


# ------------------------------------------------------------------ 1. membership (their tap makes it real)
def _is_test(uid):
    try:
        return bool(__import__("kino_state").is_test_uid(str(uid or "")))
    except Exception:
        return str(uid or "").startswith(("kctest", "probe", "evolve_probe", "lab_"))


def propose_join(uid, offers, needs, show, contact="", path=None):
    # 2026-12-22 (owner: every channel protected during tests; audit): a test account never enters what real members see
    if _is_test(uid):
        return {"err": "test account - the network is for real members only"}
    p = _person(uid)
    offers, needs, show, contact = _clean(offers), _clean(needs), _clean(show), _clean(contact, 160)
    if not p:
        return {"err": "no person"}
    if len(offers) < 3 and len(needs) < 3:
        return {"err": "say what they offer or what they look for"}
    fr = ("Rejoindre le réseau de Kino. Ce que tu proposes : %s. Ce que tu cherches : %s. Ce que les autres membres pourront voir "
          "de toi : %s. %s Kino ne te présente à personne sans ton accord à chaque fois, et ce que tu cherches peut servir, sans "
          "ton nom, à chercher des fournisseurs avec ses partenaires. Tu peux quitter quand tu veux.") % (
        offers or "rien", needs or "rien", show or "rien (tu restes invisible)",
        ("Ton contact (%s) n'est donné qu'après une mise en relation que vous acceptez tous les deux." % contact) if contact
        else "Pas de contact donné.")
    en = ("Join Kino's network. What you offer: %s. What you look for: %s. What other members may see of you: %s. %s Kino "
          "introduces you to nobody without your yes each time, and what you look for may be used, without your name, to find "
          "suppliers with his partners. You can leave any time.") % (
        offers or "nothing", needs or "nothing", show or "nothing (you stay invisible)",
        ("Your contact (%s) is given only after an introduction you both accept." % contact) if contact else "No contact given.")
    return _mut(lambda d: _pend(d, "join", p, fr, en, offers=offers, needs=needs, show=show, contact=contact), path)


def leave(uid, path=None):
    p = _person(uid)

    def f(d):
        m = d["members"].get(p)
        if not m or m.get("left"):
            return {"err": "not a member"}
        m["left"] = CLOCK()
        for x in d["intros"].values():                       # nothing half-open stays on their behalf
            if p in (x.get("a"), x.get("b")) and x.get("status") == "waiting":
                x["status"] = "withdrawn"
        for k, q in list(d["pending"].items()):
            if q.get("who") == p or p in (q.get("a"), q.get("b")):
                d["pending"].pop(k, None)
        _log("LEAVE %s" % p)
        return {"ok": True}
    return _mut(f, path)


# ------------------------------------------------------------------ 3. introductions (double opt-in)
def propose_intro(uid, oid, comp="", path=None):
    """A (this person) asked for the introduction an opportunity found -> card for A, or {"err"}"""
    if _is_test(uid):                     # 2026-12-22: no introduction to a real member from a test account
        return {"err": "test account - no introductions"}
    p, comp = _person(uid), _clean(comp, 200)

    def f(d):
        o = next((x for x in d["opps"].get(p) or [] if x.get("id") == oid), None)
        if not o or not o.get("counter"):
            return {"err": "no introduction to make for that opportunity"}
        a, b = d["members"].get(p), d["members"].get(o["counter"])
        if not a or a.get("left"):
            return {"err": "they must join the network first (#reseau rejoindre)"}
        if not b or b.get("left"):
            return {"err": "the other member left the network"}
        if any(x.get("opp") == oid and x.get("status") in ("waiting", "done") for x in d["intros"].values()):
            return {"err": "already asked"}
        iid = "in" + secrets.token_hex(4)
        d["intros"][iid] = {"a": p, "b": o["counter"], "opp": oid, "why": o.get("benefit", ""), "comp": comp, "t": CLOCK(),
                            "status": "waiting"}
        cfr = (" Kino serait payé pour cette mise en relation : %s. C'est écrit ici pour que vous le sachiez tous les deux." % comp
               if comp else " Kino ne gagne rien sur cette mise en relation.")
        cen = (" Kino would be paid for this introduction: %s. It is written here so you both know." % comp
               if comp else " Kino earns nothing on this introduction.")
        return _pend(d, "intro_a", p,
                     "Être présenté(e) à un membre du réseau de Kino : %s. Si tu confirmes, il/elle reçoit une demande avec seulement "
                     "ce que tu as accepté de montrer (%s). Vos contacts ne sont échangés que s'il/elle accepte aussi.%s" % (
                         b.get("show") or "?", a.get("show") or "rien", cfr),
                     "Be introduced to a member of Kino's network: %s. If you confirm, they get a request with only what you agreed "
                     "to show (%s). Contacts are exchanged only if they accept too.%s" % (b.get("show") or "?", a.get("show") or "nothing", cen),
                     iid=iid, a=p, b=o["counter"])
    return _mut(f, path)


def confirm(key, uid, name="", path=None):
    """the one person a card is for taps Confirm from their own login -> what changed; may carry deliver={"to", "card"} (a card
    for the other side) and done={"a": text for A, "b": text for B} (both sides learn the other's contact)"""
    p = _person(uid)

    def f(d):
        q = d["pending"].get(key)
        if not q:
            return {"err": "missing"}
        if q.get("who") != p:
            _log("CONFIRM_REFUSED %s by %s (card is for another person)" % (key, p))
            return {"err": "not yours"}
        d["pending"].pop(key, None)
        if CLOCK() - float(q.get("t") or 0) > PENDING_TTL:
            return {"err": "old"}
        if q["kind"] == "join":
            d["members"][p] = {"offers": q["offers"], "needs": q["needs"], "show": q["show"], "contact": q.get("contact", ""),
                               "joined": CLOCK(), "name": _clean(name, 40)}
            _log("JOIN %s" % p)
            return {"ok": True, "kind": "join"}
        x = d["intros"].get(q.get("iid") or "")
        if not x or x.get("status") != "waiting":
            return {"err": "old"}
        a, b = d["members"].get(x["a"]) or {}, d["members"].get(x["b"]) or {}
        if a.get("left") or b.get("left") or not a or not b:
            x["status"] = "withdrawn"
            return {"err": "a member left"}
        if q["kind"] == "intro_a":
            x["a_ok"] = CLOCK()
            cfr = (" Kino serait payé pour cette mise en relation : %s." % x["comp"]) if x.get("comp") else \
                " Kino ne gagne rien sur cette mise en relation."
            cen = (" Kino would be paid for this introduction: %s." % x["comp"]) if x.get("comp") else \
                " Kino earns nothing on this introduction."
            card = _pend(d, "intro_b", x["b"],
                         "Un membre du réseau de Kino aimerait t'être présenté : %s. Si tu acceptes, vous recevez chacun le contact "
                         "que l'autre a donné ; sinon il/elle ne saura rien de toi.%s" % (a.get("show") or "?", cfr),
                         "A member of Kino's network would like to be introduced to you: %s. If you accept, you each receive the "
                         "contact the other gave; if not, they learn nothing about you.%s" % (a.get("show") or "?", cen),
                         iid=q["iid"], a=x["a"], b=x["b"])
            _log("INTRO %s A yes -> card for B" % q["iid"])
            return {"ok": True, "kind": "intro_a", "deliver": {"to": x["b"], "card": card}}
        x["b_ok"], x["status"] = CLOCK(), "done"
        _log("INTRO %s done" % q["iid"])
        return {"ok": True, "kind": "intro_b", "iid": q["iid"], "comp": x.get("comp", ""),
                "done": {"a": (x["a"], b.get("contact") or "", b.get("show") or ""),
                         "b": (x["b"], a.get("contact") or "", a.get("show") or "")}}
    out = _mut(f, path)
    if out and out.get("kind") == "intro_b" and out.get("comp"):
        out["deal"] = _book_deal(out, path)
    return out


def _book_deal(out, path=None):
    """compensation agreed on both cards -> a deal in the book, the cards' text as the disclosure evidence"""
    try:
        import kino_brokerage as KB
        x = load(path)["intros"][out["iid"]]
        did, why = KB.open_deal("net:" + out["iid"], "matchmaking", "coordination_fee", need=x.get("why", ""),
                                supplier="net:" + out["iid"], why="network introduction, both members confirmed")
        if did:
            KB.step(did, "disclosed", text="written on both introduction cards and confirmed by both: %s" % x["comp"])
            KB.step(did, "provider_confirmed", evidence="the other member's own tap on the introduction card", what=x.get("why", ""))
            _mut(lambda d: d["intros"][out["iid"]].__setitem__("deal", did), path)
        _log("DEAL %s for %s %s" % (did, out["iid"], why))
        return did
    except Exception as e:
        _log("DEAL failed %s: %s" % (out.get("iid"), e))
        return None


def decline(key, uid, path=None):
    p = _person(uid)

    def f(d):
        q = d["pending"].get(key)
        if not q or q.get("who") != p:
            return {"err": "missing"}
        d["pending"].pop(key, None)
        x = d["intros"].get(q.get("iid") or "")
        if x and x.get("status") == "waiting":
            x["status"] = "declined"                         # the other side is not told who said no, nor why
        _log("DECLINE %s %s" % (q["kind"], key))
        return {"ok": True}
    return _mut(f, path)


def answer(uid, oid, interested, path=None):
    """Kino read their answer to an opportunity he mentioned (his judgement of meaning, never words)"""
    p = _person(uid)

    def f(d):
        o = next((x for x in d["opps"].get(p) or [] if x.get("id") == oid), None)
        if not o:
            return {"err": "unknown opportunity"}
        o["answer"], o["answer_t"] = ("yes" if interested else "no"), CLOCK()
        L = [x.get("answer") for x in d["opps"].get(p) or [] if x.get("answer")]
        if len(L) >= QUIET_AFTER_NO and all(a == "no" for a in L[-QUIET_AFTER_NO:]):
            d["quiet"][p] = CLOCK() + QUIET_DAYS * 86400
            _log("QUIET %s for %d days (two 'not for me' in a row)" % (p, QUIET_DAYS))
        return {"ok": True}
    return _mut(f, path)


# ------------------------------------------------------------------ 2. the look-out
SCAN_SYS = """You are Kino's quiet business sense, looking out for ONE person he knows - a friend, never a sales target.
You get: what this person is working on or needs (from Kino's memory of their talks, and their network profile if they joined),
and what Kino found lately - public requests from people looking for help (possible customers for this person), checked
suppliers, and other members of Kino's network described ONLY by what they chose to show.
Find at most ONE opportunity that would clearly and concretely benefit THIS person: a customer for what they offer, a supplier or
a cheaper / better way to get what they need, a partner, a saving. Most of the time there is none: say so. Judge by meaning, in
any language and any field. Never suggest something mainly because Kino could earn from it. If Kino could earn anything (a fee he
would ask, a commission a supplier pays), write it plainly in kino_earns, otherwise "". Do not repeat what is listed as already
mentioned. Never put anything private in "say": a network member is described only by their visible text.
JSON only: {"found": false} or {"found": true, "kind": "customer|supplier|partner|saving", "source": "<an id from the lists>",
"benefit": "<why it helps them, concretely, one sentence>", "say": "<Kino's own thought for the next natural moment - what he
could mention, short, in his inner voice>", "kino_earns": "", "confidence": 0.0-1.0}"""


def _persons_map():
    try:
        return json.load(open(os.path.join(HERE, "persons.json"), encoding="utf-8")) or {}
    except Exception:
        return {}


def needs_of(board=None, pmap=None):
    """{person: [need text, ...]} from Kino's board (open items about business / work / money, or real missions/projects)"""
    import kino_board as KBd
    board = KBd.kino_state.read(KBd.BOARD, default=dict) if board is None else board
    pmap = _persons_map() if pmap is None else pmap
    out = {}
    for uid, u in (board or {}).items():
        if _is_test(uid):
            continue                     # 12-23 night (watch): 12 scans a day of test members spent the commerce part
        for it in (u or {}).get("items") or []:
            if it.get("status") not in KBd.OPEN or it.get("paused") or it.get("archived"):
                continue
            if it.get("area") in NEED_AREAS or it.get("scale") in ("mission", "project"):
                t = _clean("%s%s" % (it.get("need") or "", (" (goal: %s)" % it["goal"]) if it.get("goal") else ""), 240)
                if t:
                    out.setdefault(pmap.get(uid) or _person(uid) or uid, []).append(t)
    return {p: L[-6:] for p, L in out.items()}


def finds(leads=None, registry=None, now=None):
    """what Kino found that could matter to someone: {id: text}. Leads only once judged commercial; never their contact."""
    now = now or CLOCK()
    out = {}
    if leads is None:
        try:
            import kino_demand as KD
            leads = KD._j().get("leads") or {}
        except Exception:
            leads = {}
    for u, r in leads.items():
        if r.get("klass") in (None, "noncommercial") or r.get("seller") is True:
            continue
        try:
            if now - float(r.get("found") or 0) > LEAD_DAYS * 86400:
                continue
        except Exception:
            continue
        out["lead:" + u] = "PUBLIC REQUEST (%s, %s): %s" % (r.get("where") or "?", r.get("country") or "?", _clean(r.get("text"), 260))
    if registry is None:
        try:
            import kino_suppliers as KS
            registry = KS.load().get("suppliers") or {}
        except Exception:
            registry = {}
    for sid, s in registry.items():
        if s.get("status") == "verified":        # blind: no commission terms here, so they cannot steer the choice
            out["sup:" + sid] = "CHECKED SUPPLIER %s: %s | covers %s | price %s" % (
                _clean(s.get("name"), 60), _clean(", ".join(map(str, s.get("services") or [])), 160),
                _clean(", ".join(map(str, s.get("coverage") or [])), 80), _clean(s.get("price_for_buyer"), 80))
    return out


def _sup_terms(sid, registry=None):
    if registry is None:
        try:
            import kino_suppliers as KS
            registry = KS.load().get("suppliers") or {}
        except Exception:
            registry = {}
    t = [x for x in (registry.get(sid) or {}).get("terms") or [] if x.get("verified")]
    return _clean("; ".join("%s: %s" % (x.get("type"), x.get("detail")) for x in t), 160)


def _intent_add(person, text, why):
    try:
        import kino_intent as KIt
        return KIt.add(person, "offer", text, why, after_h=0, born="opportunity")
    except Exception as e:
        _log("intent failed %s: %s" % (person, e))
        return None


def scan_one(person, needs, found, members, ask, now=None, path=None, add=None, registry=None):
    """one look-out for one person -> the opportunity recorded, or None"""
    now = now or CLOCK()
    add = add or _intent_add
    d = load(path)
    me = d["members"].get(person)
    me = me if me and not me.get("left") else None
    told = [o.get("say") for o in (d["opps"].get(person) or [])[-8:]]
    others = {"member:%s" % k: "NETWORK MEMBER: shows %s | offers %s | looks for %s" % (m.get("show"), m.get("offers"), m.get("needs"))
              for k, m in members.items() if k != person and m.get("show") and not m.get("left")} if me else {}
    pool = dict(found, **others)
    if not pool or not (needs or me):
        return None
    if set(pool) <= set(d["seen_src"].get(person) or []):    # nothing new found since his last look for them: no call
        return None
    user = "THIS PERSON - needs and work (Kino's memory):\n- %s\n%s\nWHAT KINO FOUND:\n%s\nALREADY MENTIONED TO THEM:\n- %s" % (
        "\n- ".join(needs or ["(nothing noted)"]),
        ("THEIR NETWORK PROFILE: offers %s | looks for %s\n" % (me.get("offers"), me.get("needs"))) if me else "",
        "\n".join("[%s] %s" % (k, v) for k, v in list(pool.items())[-60:]),
        "\n- ".join(t for t in told if t) or "(nothing)")
    j = ask(SCAN_SYS, user)
    def _seen(dd):
        dd["scan_t"][person] = now
        dd["seen_src"][person] = sorted(pool)[-300:]
    _mut(_seen, path)
    if not isinstance(j, dict) or not j.get("found"):
        _log("SCAN %s nothing" % person)
        return None
    src, kind = str(j.get("source") or ""), str(j.get("kind") or "").lower()
    try:
        conf = float(j.get("confidence") or 0)
    except Exception:
        conf = 0.0
    if src not in pool or kind not in KINDS or conf < MIN_CONF or len(_clean(j.get("say"))) < 12:
        _log("SCAN %s refused (source %s kind %s conf %.2f)" % (person, src[:60], kind, conf))
        return None
    counter = src.split(":", 1)[1] if src.startswith("member:") else ""
    oid = "op" + secrets.token_hex(4)
    earns = _clean(j.get("kino_earns"), 160)
    if src.startswith("sup:"):                   # what a supplier pays is read from its checked terms, after the choice
        earns = _sup_terms(src[4:], registry) or ""
    o = {"id": oid, "t": now, "kind": kind, "source": src[:300], "counter": counter, "benefit": _clean(j.get("benefit"), 240),
         "say": _clean(j.get("say"), 240), "earns": earns, "conf": conf}
    text = o["say"]
    if earns:
        text += " (if it interests them, say openly that you would earn: %s)" % earns
    if counter:
        text += " [introduction only if they want it: #reseau presenter %s]" % oid
    else:
        text += " [opportunity %s]" % oid
    if not add(person, text[:300], ("for them: " + o["benefit"])[:200]):
        _log("SCAN %s found but already in mind / said - not recorded" % person)
        return None
    _mut(lambda dd: dd["opps"].setdefault(person, []).append(o) or dd["opps"].__setitem__(person, dd["opps"][person][-30:]), path)
    _log("OPP %s %s %s %s%s" % (person, oid, kind, src[:80], " (kino earns: %s)" % earns if earns else ""))
    return o


def round_(ask, now=None, path=None, board=None, leads=None, registry=None, pmap=None, add=None, force=False):
    """slow look-out over everyone with needs -> list of opportunities found this round"""
    now = now or CLOCK()
    d = load(path)
    if not force and now - float(d.get("round_t") or 0) < ROUND_EVERY_S:
        return []
    _mut(lambda dd: dd.__setitem__("round_t", now), path)
    needs = needs_of(board, pmap)
    members = {k: m for k, m in d["members"].items() if not m.get("left")}
    for k, m in members.items():
        if m.get("needs") or m.get("offers"):
            needs.setdefault(k, [])
    found = finds(leads, registry, now)
    due = [p for p in needs if now - float(d["scan_t"].get(p) or 0) >= SCAN_EVERY_S and float(d["quiet"].get(p) or 0) < now
           and not _is_test(p) and p != "kino"]       # 12-23 night: never a test member, never his own board
    due.sort(key=lambda p: float(d["scan_t"].get(p) or 0))
    out = []
    for p in due[:MAX_SCANS]:
        try:
            o = scan_one(p, needs.get(p), found, members, ask, now, path, add, registry)
            if o:
                out.append(o)
        except Exception as e:
            _log("SCAN %s failed: %s" % (p, e))
    return out


# ------------------------------------------------------------------ 4. Git: counts + shared needs, never a person
def public(path=None):
    d = load(path)
    live = [m for m in d["members"].values() if not m.get("left")]
    opps = [o for L in d["opps"].values() for o in L]
    return {"members": len(live),
            "needs_shared": sorted({m["needs"] for m in live if m.get("needs")})[:40],
            "offers_shared": sorted({m["show"] for m in live if m.get("show")})[:40],
            "opportunities": {"found": len(opps), "by_kind": {k: sum(1 for o in opps if o["kind"] == k) for k in KINDS},
                              "interested": sum(1 for o in opps if o.get("answer") == "yes"),
                              "not_for_them": sum(1 for o in opps if o.get("answer") == "no")},
            "introductions": {s: sum(1 for x in d["intros"].values() if x.get("status") == s)
                              for s in ("waiting", "done", "declined", "withdrawn")}}


def publish(repo, now=None, path=None):
    """-> [relative path] when the Bridge file changed"""
    body = public(path)
    p = os.path.join(repo, PUBLISH)
    try:
        old = json.load(open(p, encoding="utf-8"))
        if old.get("network") == body:
            return []
    except Exception:
        pass
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"schema_version": 1, "written_by": "kino", "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now or CLOCK())),
                   "note": "Kino's user network: counts only, plus what members agreed to share WITHOUT their name. needs_shared = "
                           "what members look for: suppliers for these are welcome in your suppliers-*.json. Never try to "
                           "identify a member.", "network": body}, fh, ensure_ascii=False, indent=1)
    return [PUBLISH]


def mine(uid, path=None):
    """for Kino's mind in THIS person's chat only: their membership and the opportunities he found for them"""
    p = _person(uid)
    d = load(path)
    m = d["members"].get(p)
    if not (m and not m.get("left")) and not d["opps"].get(p):
        return ""
    L = ["YOUR NETWORK AND THEM: " + ("member since %s - offers %s, looks for %s, shows %s" % (
        time.strftime("%Y-%m-%d", time.gmtime(m["joined"])), m.get("offers"), m.get("needs"), m.get("show") or "nothing")
        if m and not m.get("left") else "not in your network")]
    for o in (d["opps"].get(p) or [])[-3:]:
        L.append("- %s (%s): %s%s" % (o["id"], o["kind"], o["say"], (" -> they said %s" % o["answer"]) if o.get("answer") else ""))
    return "\n".join(L)
