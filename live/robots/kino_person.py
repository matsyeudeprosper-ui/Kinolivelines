"""kino_person.py (2026-10-23, Kino architecture review, engine 3): the person model - what Kino reads in the member right now.

Before: a portrait (slow, nightly) and a gut for bare "ok"s. Nothing held "how they are RIGHT NOW, what they want from
this exchange, what they believe (maybe wrongly), what they expect of me" - and nothing checked whether Kino's reading
of them was right.

  observe   every member message, no model: delay since Kino's last words, length, the hour (their usual hours are
            measured over 30 days), the streak of short answers -> signals
  reading   the reply itself carries "them": {mood, wants, believes, expects, next} (no extra call); stored per chat
  predict   "next" (how they will answer: short | long | silent) is checked against what really came - the score of
            his readings is in his prompt ("your readings: right 6 of 9"), like his market hunches
  block     "YOUR READING OF THEM" in the prompt: the last reading, the measured signals, their usual hours, the score

Store: robots/kino_person.json (git-ignored).
"""
import io, json, os, re, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_person.json")
_LOCK = __import__("kino_state").xlock("kino_person")
SHORT = 40            # chars: a short answer


def _load():
    try:
        return json.load(open(STORE, encoding="utf-8"))
    except Exception:
        return {}


_RO = [None, None]


def _load_ro():
    """2026-12-04 (speed): a read-only look, parsed again only when the file changed - never mutate what it returns"""
    try:
        mt = os.path.getmtime(STORE)
    except Exception:
        return {}
    if _RO[0] != mt:
        _RO[1] = _load()
        _RO[0] = mt
    return _RO[1] or {}


def _save(d):
    tmp = STORE + ".%d.tmp" % threading.get_ident()
    io.open(tmp, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False, indent=1))
    for i in range(40):
        try:
            os.replace(tmp, STORE)
            return
        except PermissionError:
            time.sleep(0.05)
    try:
        os.replace(tmp, STORE)
    except Exception:                                  # 2026-12-09: a failed write left a full copy of every member's
        try:                                           # record behind (177 of them) - never leave it
            os.remove(tmp)
        except Exception:
            pass
        raise


def _mut(fn):
    with _LOCK:
        d = _load()
        out = fn(d)
        _save(d)
        return out


def _u(d, uid):
    return d.setdefault(uid, {"hours": [0] * 24, "msgs": [], "reading": {}, "preds": [], "n_obs": 0})


def observe(uid, cid, text, t=None, last_ai_t=None):
    """a member message arrived: signals + the check of the last prediction"""
    t = t or time.time()
    txt = str(text or "").strip()
    n = len(txt)

    def f(d):
        u = _u(d, uid)
        h = time.gmtime(t).tm_hour
        u["hours"][h] += 1
        delay = (t - float(last_ai_t)) if last_ai_t else None
        u["msgs"].append({"t": t, "n": n, "cid": cid, "delay": delay})
        u["msgs"] = u["msgs"][-80:]
        u["n_obs"] += 1
        P = [p for p in u["preds"] if p.get("cid") == cid and not p.get("checked")]
        if P:
            p = P[-1]
            actual = "silent" if (t - float(p["t"])) > 1800 else ("short" if n < SHORT else "long")
            p.update(checked=True, actual=actual, right=(actual == p.get("next")))
        u["preds"] = u["preds"][-60:]
    _mut(f)


def silent_check(uid, cid, now=None):
    """no answer for 30 min: the prediction "silent" was right, the others wrong (called by the promise watcher)"""
    now = now or time.time()
    # 2026-12-04 (owner: faster replies): called for every chat on every watcher pass, it rewrote the whole file each time
    # (profile: ~11% of the app's CPU) - now only when a prediction is actually due
    if not any(p.get("cid") == cid and not p.get("checked") and now - float(p.get("t") or 0) > 1800
               for p in (_load_ro().get(uid) or {}).get("preds") or []):
        return

    def f(d):
        u = _u(d, uid)
        for p in u["preds"]:
            if p.get("cid") == cid and not p.get("checked") and now - float(p["t"]) > 1800:
                p.update(checked=True, actual="silent", right=(p.get("next") == "silent"))
    _mut(f)


def update(uid, cid, them, t=None):
    """the reply's reading of them (the model wrote it in the same call)"""
    if not isinstance(them, dict):
        return
    t = t or time.time()
    r = {k: str(them.get(k) or "")[:160] for k in ("mood", "wants", "believes", "expects")}
    r["t"] = t
    nxt = str(them.get("next") or "").lower().strip()

    def f(d):
        u = _u(d, uid)
        u["reading"][cid] = r
        if len(u["reading"]) > 12:
            for k in sorted(u["reading"], key=lambda k: u["reading"][k].get("t", 0))[:-12]:
                u["reading"].pop(k, None)
        if nxt in ("short", "long", "silent"):
            u["preds"] = [p for p in u["preds"] if not (p.get("cid") == cid and not p.get("checked"))] + [{"t": t, "cid": cid, "next": nxt}]
    _mut(f)


def score(uid, n=20):
    u = _load().get(uid) or {}
    P = [p for p in u.get("preds") or [] if p.get("checked")][-n:]
    return (sum(1 for p in P if p.get("right")), len(P))


def usual_hours(uid):
    """the UTC hours they usually write, as ranges, measured"""
    u = _load().get(uid) or {}
    H = u.get("hours") or [0] * 24
    tot = sum(H)
    if tot < 12:
        return ""
    on = [h for h in range(24) if H[h] >= max(1, 0.04 * tot)]
    if not on:
        return ""
    rng, s = [], on[0]
    for a, b in zip(on, on[1:] + [None]):
        if b != a + 1:
            rng.append("%dh-%dh" % (s, a + 1))
            s = b
    return ", ".join(rng) + " UTC"


def signals(uid, cid):
    u = _load().get(uid) or {}
    M = [m for m in u.get("msgs") or [] if m.get("cid") == cid][-6:]
    if not M:
        return ""
    L = []
    short = 0
    for m in reversed(M):
        if m["n"] < SHORT:
            short += 1
        else:
            break
    if short >= 2:
        L.append("%d short answers in a row" % short)
    D = [m["delay"] for m in M if m.get("delay")]
    if D:
        last = D[-1]
        L.append("they answered after %s" % ("%d s" % last if last < 120 else "%d min" % (last / 60) if last < 7200 else "%.0f h" % (last / 3600)))
    uh = usual_hours(uid)
    if uh:
        h = time.gmtime().tm_hour
        H = u.get("hours") or [0] * 24
        L.append("their usual hours: %s (now %dh UTC: %s)" % (uh, h, "one of their hours" if H[h] >= max(1, 0.04 * sum(H)) else "NOT one of their hours - do not write on your own"))
    return "; ".join(L)


def block(uid, cid, lang="fr"):
    u = _load().get(uid) or {}
    r = (u.get("reading") or {}).get(cid) or {}
    sg = signals(uid, cid)
    k, n = score(uid)
    if not r and not sg:
        return ""
    L = ["YOUR READING OF THEM (write \"them\" in every reply: how they are right now, what they want from this exchange, what they "
         "believe - maybe wrongly - and expect of you, and \"next\": how they will answer - short | long | silent; it is checked):"]
    if r:
        age = (time.time() - float(r.get("t") or time.time())) / 60
        L.append("  last reading (%d min ago): mood %s; wants: %s; believes: %s; expects you to: %s" % (
            age, r.get("mood") or "-", r.get("wants") or "-", r.get("believes") or "-", r.get("expects") or "-"))
    if sg:
        L.append("  measured: " + sg)
    if n >= 3:
        L.append("  your readings so far: %d of %d right on how they would answer%s" % (k, n, " - trust your reading less" if k < 0.5 * n else ""))
    return "\n".join(L)


# 2026-12-08 (the glance): what in a read is about ONE message - it does not carry over to the next one
MOMENT_KEYS = ("nature", "intent_said", "intent_guessed", "missing", "assume", "ask_one", "move_why", "move", "stakes", "weight",
               "calls", "confused", "see", "asked", "teach", "kino_did", "inside")
GLANCE_KEYS = MOMENT_KEYS + ("mood", "energy", "engaged", "reaching_for", "on_his_mind", "moment", "lang", "mix", "valence")


def set_read(uid, cid, r, t=None, glance=False):
    """2026-10-28 (kino_read): the intuition's full read of them, with its guess of how they answer next.
    2026-12-08: glance=True = the short read made just before the reply - it goes OVER what he already sensed of them (the
    slower things stay: their humour, the field, ...), and what was about the earlier message is dropped. A full read that
    lands after a glance of a NEWER message (it took 20 s, they wrote again) does not undo that glance."""
    t = t or time.time()
    r = dict(r, t=t)
    nxt = str(r.get("next") or "")

    def f(d):
        u = _u(d, uid)
        old = (u.setdefault("read", {}).get(cid) or {})
        new = r
        if glance:
            new = dict({k: v for k, v in old.items() if k not in MOMENT_KEYS}, **r)
        elif float(old.get("upto") or 0) > float(r.get("upto") or 0):
            new = {k: v for k, v in r.items() if k not in GLANCE_KEYS}
            new.update({k: old[k] for k in GLANCE_KEYS + ("upto", "t", "glance") if k in old})
        u["read"][cid] = new
        if len(u["read"]) > 12:
            for k in sorted(u["read"], key=lambda k: u["read"][k].get("t", 0))[:-12]:
                u["read"].pop(k, None)
        if nxt in ("short", "long", "silent"):
            u["preds"] = [p for p in u["preds"] if not (p.get("cid") == cid and not p.get("checked"))] + [{"t": t, "cid": cid, "next": nxt}]
    _mut(f)


_MOVE_FR = {
    "reuse_skill": "Tu as déjà fait ce genre de chose : reprends la façon qui a marché plutôt que de repartir de zéro",
    "software": "Un outil exact règle ça mieux que des mots (un calcul, une conversion, un fichier, un script) : sers-t'en",
    "think_deep": "Ça mérite de vraiment réfléchir avant de répondre - une réponse rapide serait sans doute superficielle",
    "alternatives": "Plusieurs chemins vraiment différents existent : pèse-les avant d'en choisir un",
    "experiment": "Un petit essai rapide et réversible trancherait plus vite qu'un long raisonnement",
    "delegate": "Une partie demande quelqu'un d'autre (une personne sur place, un spécialiste, un service) : confie-la",
    "execute": "Les étapes sont connues et acceptées : fais-les, sans redemander",
    "needs_authorisation": ("L'étape suivante agit en son nom, partage ses infos ou engage de l'argent, et son accord pour ça "
                            "n'est pas noté : demande-le une fois, clairement, puis avance sans redemander"),
    "needs_expert": "Ici un professionnel qualifié doit trancher : dis-le honnêtement et aide à le trouver",
}


def understood_line(r):
    """2026-12-08 DEEP UNDERSTANDING: the request as understood - what he SAID (confirmed) apart from what you GUESS (inferred,
    never put in place of what he asked), what is missing, and the next move a sharp friend would make. Plain, can be wrong."""
    s = ""
    if r.get("nature"):
        s += " Ce moment, pour lui : %s." % r["nature"]
    if r.get("intent_said"):
        s += " Ce qu'il a DIT vouloir : %s." % r["intent_said"]
    if r.get("intent_guessed"):
        s += (" Ce que tu DEVINES derrière (une supposition, pas ce qu'il a demandé - ne la mets jamais à la place de sa "
              "demande ; garde-la en tête, et ne la lui proposes que s'il cherche vraiment de l'aide) : %s." % r["intent_guessed"])
    mv = r.get("move")
    if mv == "assume" and r.get("assume"):
        s += " Il manque un détail, mais une supposition réversible te permet d'avancer : %s - dis-la en passant." % r["assume"]
    elif mv in ("ask", "check_understanding") and r.get("ask_one"):
        s += (" %s : une seule question, la sienne seule peut y répondre - %s (pas un questionnaire ; si ta mémoire a déjà "
              "la réponse, sers-t'en)." % ("Te tromper ici lui coûterait" if r.get("stakes") == "high" else "Il te manque",
                                          r["ask_one"]))
    elif mv == "look_up":
        s += " Ce qui manque se vérifie : regarde plutôt que de lui demander."
    elif mv == "just_be_there":
        s += " Ce n'est pas une tâche : il a besoin de présence, pas d'une solution."
    elif mv in _MOVE_FR:                               # 2026-12-08 cognitive orchestration: which KIND of move fits now
        s += " " + _MOVE_FR[mv] + (" (%s)" % r["move_why"] if r.get("move_why") else "") + "."
    if r.get("missing") and mv not in ("ask", "check_understanding", "just_be_there"):
        s += " Ce qui manquerait pour bien faire : %s." % r["missing"]
    return s


def block_one(uid, cid, since=None):
    """for the one mind: his gut feeling about them right now (plain, can be wrong) + what was measured + how good his gut has been.
    2026-12-08: since = when they last wrote. A read made of an EARLIER message is told as that - how they were a moment ago -
    and what it understood of that earlier request (the move, the question to ask, 'it closes the exchange') is left out:
    measured, 9 replies in 10 were getting the request before as if it were this one."""
    u = _load().get(uid) or {}
    r = (u.get("read") or {}).get(cid) or {}
    if not r or time.time() - float(r.get("t") or 0) > 6 * 3600:
        return ""
    if since and float(r.get("upto") or r.get("t") or 0) < float(since) - 1.0:
        r = {k: v for k, v in r.items() if k not in MOMENT_KEYS}
        r["_before"] = True
    k, n = score(uid)
    sg = signals(uid, cid)
    s = ("Ta lecture de lui en ce moment (ton intuition, il y a %d min - elle peut se tromper) : humeur %s ; énergie %s ; dans la "
         "conversation : %s ; ce qu'il cherche dans cet échange : %s ; ce qui l'occupe vraiment : %s." % (
             max(0, (time.time() - float(r["t"])) / 60), r.get("mood") or "-", r.get("energy") or "-", r.get("engaged") or "-",
             r.get("reaching_for") or "-", r.get("on_his_mind") or "-"))
    if r.get("_before"):
        s += " (C'était AVANT son dernier message : celui-là, tu ne l'as pas encore pris en compte ici - lis-le tel qu'il est.)"
    if r.get("moment"):
        s += " Ce qu'est ce moment entre vous : %s." % r["moment"]
    if r.get("kino_did"):                      # 2026-12-08: he hears what his own messages DID (meaning, not word counts)
        s += (" Ce que tes derniers messages ont fait, entendus de l'extérieur (du plus ancien au plus récent) : %s."
              % r["kino_did"])
    if r.get("teach"):
        s += " Il est en train de trouver quelque chose par lui-même : lui laisser de la place l'aidera plus qu'une explication."
    if r.get("inside"):                        # 2026-12-09 (owner): his inside view first, no quick reading of it
        s += (" Ce qu'il vit là, lui le connaît de l'intérieur et toi seulement du dehors (ce que ta lecture en vaudrait, et ce qui t'échappe) : %s." % r["inside"])
    if r.get("mix") == "mixed":
        s += " Il mélange français et anglais en ce moment."
    if r.get("confused"):
        s += " Ton dernier message l'a laissé perplexe : il n'a pas suivi."
    if r.get("see"):                                   # 2026-11-03: he sees something you have not said - a person asks, looks again
        s += " Il semble voir quelque chose que toi tu n'as pas dit ou pas vu : %s." % r["see"]
        # 2026-11-04 (owner list 11 item 2): "I see 2 reds already" / a top chart that redrew - his screen and your numbers can
        # differ (the chart redraws, the feed lags); a person who suspects they are not looking at the same thing asks to see it
        s += (" Son écran et tes chiffres peuvent ne pas montrer la même chose (le graphique se redessine, les données ont du "
              "retard) : tu peux lui demander une capture d'écran plutôt que de défendre tes chiffres.")
    try:                                               # 2026-12-08 DEEP UNDERSTANDING: what he asked vs what you guess
        import kino_ablate as _KA
        if _KA.on("understanding"):
            s += understood_line(r)
    except Exception:
        pass
    if r.get("calls") in ("no", "optional"):
        s += (" Son dernier message se suffit à lui-même : il clôt l'échange, rien n'appelle une réponse." if r["calls"] == "no" else
              " Son dernier message n'appelle pas vraiment de réponse.")
    if sg:
        s += " Mesuré : " + sg.replace("NOT one of their hours - do not write on your own", "pas une de ses heures") + "."
    if n >= 5:
        s += " Ton intuition sur sa façon de répondre a vu juste %d fois sur %d." % (k, n)
    return s
