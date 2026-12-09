"""kino_beliefs.py (2026-10-28, KINO_V3_HUMAN.md engine 4) - what he thinks, how sure, and when he changed his mind.

People hold opinions with a degree of certainty. Saying the same thing again (and seeing it hold) makes it firmer; being
pushed back on, or seeing it fail, makes it shakier; saying the opposite is felt as a change of mind - you either resist
it or you own it ("I said X on Monday, I was wrong"). Kino had none of this: each message was decided fresh, so he called
the owner's lot ladder "revenge trading", apologised, then flagged it again.

Here, after each message he sends, a small pass reads the STANCES in it (judgements on trading, methods, markets, the
member's choices, himself) against what he already believes: same -> firmer, opposite -> a recorded change of mind (old
stance kept in his history), new -> a fresh belief, unsure. The one mind sees what he believes near the current topic,
how sure he is, and his recent changes of mind. Beliefs about one member's ways are kept under that member (never shown
to another one). Store robots/kino_beliefs.json (git-ignored).
"""
import json, math, os, re, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_beliefs.json")
_LK = __import__("kino_state").xlock("kino_beliefs")

SYSTEM = """You read one message Kino (an AI friend who trades with the member) just sent, and list the STANCES in it:
his judgements and opinions - on trading, a method, a rule, a market, the member's choices, robots, himself. Not facts,
not numbers, not plans: what he THINKS (e.g. "raising the lot after a loss is risky", "the flip after a stop is sound").
Compare each with HIS KNOWN BELIEFS (ids). JSON only:
{"stances": [{"claim": "short, first person, general", "topic": "2-4 words", "same": "id or null", "opposite": "id or null",
 "firmness": 0.0-1.0 (how firmly it was said),
 "about_them": true when the stance is about THIS member - their life, choices, people, money or things; false only when
               it is a view about the world that would hold with anyone}],
 "bets": [{"text": "what he expects, checkable later (a test result, a price by a time, what a robot or the member will do)",
           "p": 0.5-0.99 (how sure HIS WORDS sound: 'sûr'/'certain' ~0.9, 'je pense'/'probablement' ~0.7, 'peut-être'/'je dirais' ~0.55),
           "resolves": "how and when it will be known (e.g. 'the luck test result', 'BTC price tonight 22h UTC')"}]}
Empty lists if the message holds no opinion / no forecast. A fact he reads out is not a bet. At most 3 of each."""


WEIGHT = {"lived": 1.0, "learned": 0.5, "imagined": 0.0}


def _cert(x):
    """2026-12-07 (ACCELERATED WISDOM, owner: "repetition alone must never turn an assumption into an established truth"):
    how sure he may be = how firmly he first put it (an opinion, never above 0.6) moved ONLY by evidence, weighted by its
    source - lived fully, learned half, imagined not at all. Saying it again changes nothing. Before this, a view said 12
    times had climbed to 0.95 ("sûr") with no evidence at all."""
    lo = math.log(x["p0"] / (1 - x["p0"]))
    for e in x.get("ev") or []:
        w = WEIGHT.get(e.get("src"), 0.0)
        lo += 0.5 * w if e.get("for") else -0.8 * w
    return round(min(0.95, max(0.05, 1 / (1 + math.exp(-lo)))), 3)


def _load():
    try:
        d = json.load(open(STORE, encoding="utf-8"))
    except Exception:
        return {"n": 0, "items": [], "shifts": []}
    for x in d.get("items") or []:
        if "p0" not in x:                    # 2026-12-07 migration: the certainty built by repetition is undone
            x["c_old"] = x.get("c")
            x["p0"] = min(0.6, float(x.get("c") or 0.5)) if int(x.get("n") or 1) <= 1 else 0.55
            x["ev"] = []
            x["c"] = _cert(x)
    return d


def general():
    """his views that are about the world, not about one person - what experience can bear out or refute (kino_wisdom)"""
    return [x for x in _load().get("items") or [] if x.get("alive", True) and not x.get("uid")]


def evidence(bid, supports, src="lived", note=""):
    """a real case (or something learned) bears on a view of his: the only thing that moves how sure he is"""
    if src not in WEIGHT:
        return None
    with _LK:
        d = _load()
        for x in d.get("items") or []:
            if x["id"] == bid:
                x["ev"] = (x.get("ev") or [])[-30:] + [{"t": time.time(), "for": bool(supports), "src": src, "note": str(note)[:120]}]
                x["c"] = _cert(x)
                _save(d)
                return x["c"]
    return None


def _save(d):
    tmp = STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, STORE)


def _plain(text):
    """nothing in it that points at anyone, as far as code can tell: no known person's name, no long figure (a phone, an
    amount, a date). The same screen as his general lessons (kino_wisdom._safe), figures of 4+ digits only."""
    try:
        import kino_wisdom as KWs
        low = str(text or "").lower()
        return not any(n and len(str(n)) >= 3 and str(n).lower() in low for n in KWs._names()) and not re.search(r"\d{4,}", low)
    except Exception:
        return False


def _same_person(a, b):
    try:
        import kino_promises as KPp
        return KPp.person_of(a) == KPp.person_of(b)
    except Exception:
        return False


def _visible(x, uid):
    """2026-12-08 (owner review, point 5): whether a view is "general" was the model's word alone. Now: one person's view is
    theirs; a general one always shows in the conversation it came from, and elsewhere only when the screen finds nothing of
    anyone in it."""
    if x.get("uid") not in (None, ""):
        return x.get("uid") == uid
    src = x.get("src") or (str(x.get("cid") or "").rsplit("_", 1)[0] if "_" in str(x.get("cid") or "") else "")
    if src and uid and (src == uid or _same_person(src, uid)):
        return True
    if "from" in x:
        return False              # a change of mind quotes two things said in ONE conversation: its story stays there
    return _plain(" ".join(str(x.get(k) or "") for k in ("claim", "topic", "from", "to")))


def harvest(W, uid, cid, say, about_member=None, log=None):
    """one sent message -> beliefs firmed / changed / added (never raises)"""
    try:
        say = " ".join(str(say or "").split())
        if len(say) < 60:
            return
        kt = known_text(uid)
        j = W.ask_json(SYSTEM, "HIS KNOWN BELIEFS:\n%s\n\nHIS MESSAGE:\n<<<\n%s\n>>>\n%s\nJSON only." % (
            kt, say[:1500], ("THE MEMBER'S LAST MESSAGE (context): " + str(about_member)[:400]) if about_member else ""),
            models=("opus", "sonnet"), timeout=60, log=log, warm=False)
        apply(uid, cid, j)
    except Exception:
        pass


def known_text(uid):
    """his beliefs this member may see, as the harvest is shown them (2026-12-09: also used by kino_after)"""
    known = [x for x in _load()["items"] if _visible(x, uid) and x.get("alive", True)][-40:]
    return "\n".join("[%s] %s (topic: %s, certainty %.1f)" % (x["id"], x["claim"], x.get("topic"), x["c"]) for x in known) or "(none yet)"


def apply(uid, cid, j):
    """the harvest's answer -> bets on the record, beliefs firmed / changed / added (never raises)"""
    try:
        B = (j or {}).get("bets") if isinstance(j, dict) else None
        if B:                                            # 2026-10-31: a forecast in his own words is a bet on the record
            try:                                         # (kino_belief ledger, settled by the nightly resolver) - nothing to
                import kino_belief as KBL                # fill in, he just talks
                KBL.add(uid, cid, [{"text": str(b.get("text"))[:200], "p": b.get("p"), "basis": "ses mots",
                                    "change": "", "resolves": str(b.get("resolves") or "")[:120]}
                                   for b in B[:3] if isinstance(b, dict) and str(b.get("text") or "").strip()])
            except Exception:
                pass
        S = (j or {}).get("stances") if isinstance(j, dict) else None
        if not S:
            return
        now = time.time()
        with _LK:
            d = _load()
            by = {x["id"]: x for x in d["items"]}
            for s in S[:3]:
                if not isinstance(s, dict) or not str(s.get("claim") or "").strip():
                    continue
                fm = max(0.1, min(1.0, float(s.get("firmness") or 0.5)))
                same, opp = by.get(str(s.get("same") or "")), by.get(str(s.get("opposite") or ""))
                if same is not None and _visible(same, uid):
                    same["n"] = int(same.get("n") or 1) + 1          # said again: counted, but NOT surer (12-07: repetition
                    same["c"] = _cert(same)                          # is not evidence - only real cases move it)
                    same["last"] = now
                    continue
                d["n"] = int(d.get("n") or 0) + 1
                x = {"id": "b%d" % d["n"], "claim": str(s["claim"]).strip()[:200], "topic": str(s.get("topic") or "")[:40],
                     "p0": round(min(0.6, 0.35 + 0.3 * fm), 3), "ev": [], "src": "own view", "n": 1, "since": time.strftime("%Y-%m-%d"), "t": now, "last": now,
                     "src": uid,                                               # where it was said: kept by code, always
                     "uid": None if s.get("about_them") is False else uid,     # 12-08: read, not a word list (any language);
                     "alive": True}                                            # unsaid = theirs alone (a private thing never turns general)
                x["c"] = _cert(x)
                if opp is not None and _visible(opp, uid) and opp.get("alive", True):
                    opp["alive"] = False                                                 # a change of mind: the old stance goes to history
                    d.setdefault("shifts", []).append({"t": now, "from": opp["claim"], "to": x["claim"], "topic": x["topic"],
                                                       "old_c": opp["c"], "uid": x["uid"] or opp.get("uid"), "cid": cid, "src": uid})
                    x["uid"] = x["uid"] or opp.get("uid")
                d["items"].append(x)
                by[x["id"]] = x
            d["items"] = [x for x in d["items"] if x.get("alive", True)][-200:] + [x for x in d["items"] if not x.get("alive", True)][-100:]
            d["shifts"] = (d.get("shifts") or [])[-60:]
            _save(d)
    except Exception:
        pass


def block(uid, context, limit=6):
    """what he believes near the current topic (word overlap with the live talk) + his recent changes of mind"""
    d = _load()
    A = [x for x in d.get("items") or [] if x.get("alive", True) and _visible(x, uid)]
    if not A:
        return ""
    sims = None                                      # 2026-12-07: by MEANING, any language (owner: no word matching)
    try:
        import kino_recall as _KR
        _sc = _KR.scores(str(context or "")[-1500:], [x["claim"] + " - " + (x.get("topic") or "") for x in A], wait_s=1.5)
        sims = [_sc.get(i, 0.0) for i in range(len(A))] if _sc else None    # unknown claims: learned in the background
    except Exception:
        pass
    if sims:
        A = [x for s, x in sorted(zip(sims, A), key=lambda t: -t[0]) if s >= 0.40][:limit]
    else:                                            # the meaning was not read in time: his newest ones - nothing is
        A = A[-limit:]                               # guessed from shared words
    if not A:
        return ""
    def word(x):
        ev = x.get("ev") or []
        if not ev:
            return "ton avis, jamais mis à l'épreuve"
        pro, con = sum(1 for e in ev if e.get("for")), sum(1 for e in ev if not e.get("for"))
        lvl = "sûr" if x["c"] >= 0.8 else "assez sûr" if x["c"] >= 0.6 else "pas très sûr"
        return "%s : %d fait%s pour, %d contre" % (lvl, pro, "s" if pro > 1 else "", con)
    L = ["Ce que tu penses (tes vues à toi ; entre parenthèses, ce qui les soutient vraiment - le redire ne prouve rien) : "
         "comme n'importe qui, tu les défends quand on les conteste sans argument, tu en changes devant une meilleure raison ou un "
         "fait, jamais pour faire plaisir, et un avis jamais mis à l'épreuve reste un avis : " + " | ".join(
        "%s (%s)" % (x["claim"], word(x)) for x in A)]
    sh = [s for s in d.get("shifts") or [] if _visible(s, uid) and time.time() - float(s["t"]) < 14 * 86400][-3:]
    if sh:
        L.append("Tes changements d'avis récents : " + " | ".join(
            "le %s, sur %s : avant « %s », maintenant « %s »" % (time.strftime("%d/%m", time.gmtime(float(s["t"]))), s.get("topic") or "-",
                                                               s["from"][:100], s["to"][:100]) for s in sh))
    return "\n".join(L)
