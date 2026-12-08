"""kino_urge.py (2026-10-28, owner: "build it straight away properly") - ONE wish to talk instead of ~35 triggers.

A person does not text because an event fired. Someone is on their mind, the wish grows, and a moment tips it over.
Here every non-urgent reason Kino had to speak (a ghost trade, a headline, the quiet after a talk, coming back to the app,
a thought, missing them, a memory of their life) adds WEIGHT to one pressure per person. The pressure fades (half-life
4 h). It speaks only when the pressure passes a threshold that depends on the moment: low while they are in the
conversation, normal in their hours, high in their night, and higher for each of his own messages they left unanswered.
Then ONE turn: what is most on his mind is handed to him, and he may say one thing, or just a word, a joke, a question
about their life - or nothing. Urgent things (their live trades, the guardian, a call, a broken promise, a result they
wait for, news they asked for) never go through here.

Store: robots/kino_urge.json (git-ignored). Log: robots/kino_urge.log.
"""
import json, os, re, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_urge.json")
LOG = os.path.join(HERE, "kino_urge.log")
_LK = __import__("kino_state").xlock("kino_urge")
HALF_H = 4.0

# event prefix -> how much it makes him want to talk (1.0 = enough on its own in their hours)
WEIGHTS = (
    ("CAME BACK", 0.9), ("FOLLOW-UP", 0.85), ("NEW CONVERSATION", 0.8), ("MILESTONE", 0.8), ("A THOUGHT CAME TO YOU", 0.6),
    ("YOUR INITIATIVE", 0.5), ("INNER VOICE", 0.5), ("MORNING BRIEF", 0.5), ("WEEKLY REVIEW", 0.5), ("GOAL STEP", 0.45),
    ("RESEARCH DIARY", 0.4), ("END OF DAY", 0.4), ("SOUVENIR", 0.35), ("MISSING", 0.3), ("GHOST TRADE", 0.3),
    ("BIG HEADLINE", 0.3), ("HEADS-UP", 0.25),
    # 2026-10-28 (owner: "nothing rule based"): the moments that came at a fixed clock time or straight to him
    ("SHARED EXPERIMENT", 0.6), ("WEEK RECAP", 0.5), ("NIGHT TEST RESULT", 0.5), ("DECISION LOOK BACK", 0.45),
    ("ROBOT REVIEW", 0.45), ("GESTURE", 0.4), ("REPLAY WEEK", 0.4), ("TESTS RESUMED", 0.3),
    ("A NEED OF YOURS", 0.45),           # 2026-10-31 kino_psyche: curiosity, competence, connection, autonomy building up
    ("AN AFTERTHOUGHT", 0.55),           # 2026-10-31 kino_depth: an unfinished thread comes back (Zeigarnik)
    ("ON YOUR MIND", 0.3),
    ("AN EMAIL ARRIVED", 0.7), ("AN OPERATOR ANSWERED", 0.75), ("A HELPER ANSWERED", 0.8),   # 2026-11-13: a recruited operator replied
    ("YOUR WORK -", 0.45),               # 2026-12-05 (watch): was "YOUR WORK" - it also swallowed "YOUR WORK CAME BACK" (an answer
                                         # owed in the chat that asked) into a private wish; the owner waited twice for his inbox check
    # 2026-11-01 (watch): reasons from his life outside the app were silently dropped (no weight) - a payment, a reply
    ("MONEY ARRIVED", 0.9), ("A MISTAKE OF YOURS", 0.9), ("SOMEONE ANSWERED YOU", 0.7), ("SOMEONE MENTIONED YOU", 0.6),
    ("SOMEONE QUOTED YOU", 0.5), ("A NEW FOLLOWER", 0.4),
    ("A CORRECTION YOU OWE", 0.9),        # 2026-11-06 (watch): a wrong thing he told someone, to put right himself
    ("A BUSINESS OPENED", 0.7),           # 2026-11-06 kino_sales: a business opened the preview he sent (click counter)
    ("AN INTENTION OF YOURS", 0.75),     # 2026-11-04 kino_intent: something he wants to do with or for them (weight learned)
    ("YOUR REQUEST", 0.6),               # 2026-11-01 kino_hands: the owner answered something he asked for                 # 2026-11-01 kino_work: a session at his own computer           # 2026-11-01 kino_mail: mail in his own mailbox               # 2026-10-31 kino_workspace: something about them took the stage of his mind
)


def weight_of(event):
    e = str(event or "")
    for k, w in WEIGHTS:
        if e.startswith(k):
            return w
    return None


def is_urge(event):
    return weight_of(event) is not None


def _log(t):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), t))
    except Exception:
        pass


def _load():
    try:
        return json.load(open(STORE, encoding="utf-8"))
    except Exception:
        return {}


def _save(d):
    tmp = STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, STORE)


def _st(d, person, now):
    st = d.setdefault(person, {"p": 0.0, "t": now, "items": []})
    f = 0.5 ** (max(0.0, now - float(st.get("t") or now)) / 3600.0 / HALF_H)
    st["p"] = float(st.get("p") or 0) * f
    for it in st["items"]:
        it["w"] = float(it.get("w") or 0) * f
    st["items"] = [it for it in st["items"] if it["w"] >= 0.03 and now - float(it.get("t") or now) < 36 * 3600]
    st["t"] = now
    return st


def add(person, event, w=None, now=None):
    """one reason to talk more - returns the new pressure"""
    now = now or time.time()
    w = weight_of(event) if w is None else w
    if w is None:
        _log("%s DROPPED (no weight for this kind of reason): %s" % (person, str(event)[:120]))
        return None
    _unch = False
    try:                                               # 2026-12-08: is it the thing he already talked about, unchanged? By
        _mk0 = re.match(r"[A-Z][A-Z' -]*[A-Z]", str(event))    # meaning (a price a few dollars away is the same thing to a
        _k0 = (_mk0.group(0).strip() if _mk0 else str(event).split(" - ")[0].split(" (")[0])[:40]   # person); before the lock
        _hb0 = (_st(_load(), person, now).get("seen") or {}).get(_k0) or {}
        if _hb0.get("text"):
            import kino_recall as _KRu
            _unch = _KRu.same(str(event)[:300], _hb0["text"], bar=_KRu.SAME, timeout=3.0)
    except Exception:
        _unch = False
    with _LK:
        d = _load()
        st = _st(d, person, now)
        # 2026-10-28 (watch): "CAME BACK after 51 minutes" / "...55 minutes" were three kinds and piled up - the kind is the
        # leading capitalised name only, so the same reason refreshes instead of stacking
        _mk = re.match(r"[A-Z][A-Z' -]*[A-Z]", str(event))
        kind = (_mk.group(0).strip() if _mk else str(event).split(" - ")[0].split(" (")[0])[:40]
        # 2026-10-31 (owner: "the way a real mind works"): HABITUATION. Something he already talked about, unchanged, stops
        # pulling at him - each time he spoke of it, it pulls half as much (29-31/10: "the stop is at entry, it can't cost you"
        # three times about the same open trade). When the thing really changes (most of its words differ), it is new again.
        hb = (st.get("seen") or {}).get(kind)
        if hb:
            if _unch:
                w = w * 0.5 ** int(hb.get("n") or 1)
            else:
                st["seen"].pop(kind, None)
        # the same kind again (a second ghost trade) refreshes the item instead of piling up copies
        old = next((it for it in st["items"] if it.get("kind") == kind), None)
        if old is not None:
            # 2026-10-28 (watch): his initiative engine re-sent the same reason every 2-5 min and each one pushed the wish up
            # (two messages of his own in 3 min). The same thought again is not a new reason to talk: it barely adds.
            st["p"] += w * 0.1
            old.update(t=now, text=str(event)[:700], w=w if hb else max(old["w"], w))
        else:
            st["p"] += w
            st["items"].append({"t": now, "kind": kind, "text": str(event)[:700], "w": w})
        st["items"] = st["items"][-12:]
        _save(d)
        p = st["p"]
    _log("%s +%.2f %s -> %.2f" % (person, w, kind, p))
    return p


def threshold(ctx):
    """how strong the wish must be right now (ctx: in_talk, their_hour, unanswered)"""
    if ctx.get("in_talk"):
        t = 0.6
    elif ctx.get("their_hour"):
        t = 1.0
    else:
        t = 2.5
    try:                                     # 2026-10-31 (kino_body): drained, he needs more of a reason to reach out
        t += 0.5 * __import__("kino_body").fatigue()
    except Exception:
        pass
    try:                                     # 2026-10-31 (kino_affect): lively and pleasant reaches out more easily, low and heavy less
        t -= __import__("kino_affect").knobs().get("reach", 0)
    except Exception:
        pass
    # 2026-11-06 (watch): "Morning Matsy ... the little one?" at 07:06, unanswered, then "Morning Matsy ... the little one?"
    # again at 09:16 - a person who said hello and got no answer waits; a fresh unanswered message weighs more
    n = int(ctx.get("unanswered") or 0)
    fresh = 1.2 if n and float(ctx.get("since_own_min") or 999) < 240 else 0.0
    return t + 0.8 * n + fresh


def decide(person, ctx, now=None):
    """called every minute: grows the 'missing them' pull, and returns the items to talk about when the wish tips over"""
    now = now or time.time()
    with _LK:
        d = _load()
        st = _st(d, person, now)
        dt_h = max(0.0, min(1.0, (now - float(st.get("mt") or now)) / 3600.0))
        st["mt"] = now
        hs = float(ctx.get("hours_since_member") or 0)
        if ctx.get("their_hour") and not ctx.get("in_talk") and hs >= 3:
            st["p"] += 0.08 * dt_h                     # missing them: slow, only in their hours, after 3 h apart
            if not any(it.get("kind") == "MISSING" for it in st["items"]):
                st["items"].append({"t": now, "kind": "MISSING", "w": 0.3,
                                    "text": "MISSING - you have not talked for %d hours; you think of him." % hs})
        T = threshold(ctx)
        # 2026-10-28 (owner: "not restricted by x time - naturally, like a human"): right after he decided (spoke, or chose
        # silence) the wish needs much more to come back, and that bar melts smoothly (refractory, half-life ~10 min) -
        # no fixed gap: something strong can still come through early, small things cannot
        _since = min(float(ctx.get("since_own_min") or 999), (now - float(st.get("last_fire") or 0)) / 60.0)
        T += 1.2 * 0.5 ** (max(0.0, _since) / 10.0)
        fire = None
        if st["p"] >= T and st["items"]:
            fire = sorted(st["items"], key=lambda it: -it["w"])[:3]
            st["p"] *= 0.25
            ks = {id(it) for it in fire}
            st["items"] = [it for it in st["items"] if id(it) not in ks]
            st["last_fire"] = now
            sn = st.setdefault("seen", {})             # what he was handed now - the next time it comes back unchanged, it pulls less
            for it in fire:
                prev = sn.get(it["kind"]) or {}
                sn[it["kind"]] = {"text": str(it.get("text") or "")[:300], "n": int(prev.get("n") or 0) + 1, "t": now}
            for k_ in [k_ for k_, v_ in sn.items() if now - float(v_.get("t") or 0) > 24 * 3600]:
                sn.pop(k_, None)                       # a day later it is fresh again
        _save(d)
        p = st["p"]
    if fire:
        _log("%s FIRE (threshold %.2f, ctx %s): %s" % (person, T, json.dumps(ctx), " | ".join(it["kind"] for it in fire)))
    return fire


def wish_text(items, ctx):
    """the one event that reaches him"""
    L = []
    for i, it in enumerate(items):
        L.append("%d) %s" % (i + 1, " ".join(str(it.get("text") or "").split())[:420]))
    where = ("he is here in the conversation" if ctx.get("in_talk") else
             "he is not in the app right now" + ("" if ctx.get("their_hour") else ", and it is not one of his usual hours"))
    return ("WISH TO TALK - nobody wrote to you; you simply feel like talking to him (%s). On your mind, strongest first:\n%s\n"
            "Text him the way a friend would: the ONE thing you really want to share, or none of these - just a word, a joke, "
            "a question about his life or his day. It can be very short. Only if nothing feels worth it, answer: …" % (where, "\n".join(L)))


def state(person):
    with _LK:
        d = _load()
        st = _st(d, person, time.time())
        return {"p": round(st["p"], 2), "items": [(it["kind"], round(it["w"], 2)) for it in st["items"]]}
