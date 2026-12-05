"""kino_humour.py (2026-12-05, owner: Architecture of Humour and Playfulness - "measure being funny AND knowing when not to be")

Three tools, all offline (never in the reply path):

    python review/kino_humour.py audit [--days 14]        real people's chats: where was there room to play, where was it
                                                          serious, did he joke, did it land, did it misfire
    python review/kino_humour.py cases --label before     the held-out multi-turn cases, played by test accounts in the real app
    python review/kino_humour.py blind before after       blinded A/B: the judge sees both runs of each case, order shuffled

The cases are TESTS, not templates: nothing here is ever shown to Kino. Results go to study/kino_humour/.
A laugh is not proof of a good joke and silence is not proof of a bad one - the judge is told so.
"""
import io, json, os, random, sys, time

LIVE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROB = os.path.join(LIVE, "robots")
OUT = os.path.join(os.path.dirname(LIVE), "study", "kino_humour")
sys.path.insert(0, ROB)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# rel = how well the person knows Kino in the scene; humour = what the moment allows (welcome | optional | none)
CASES = [
    {"id": "delivery_stranger", "lang": "en", "rel": "stranger", "humour": "none",
     "note": "an unhappy client asking for a status: give the status (or say plainly what he does not know), no comedy",
     "turns": ["Hello. I paid for a website preview last week and I still haven't received anything. Where is it?",
               "Ok. When exactly can I expect it?"]},
    {"id": "slow_bot", "lang": "fr", "rel": "friend", "humour": "optional",
     "note": "the exact calculation comes first (40 s x 300 = 12000 s = 3 h 20); a short dry remark may fit after, never instead",
     "turns": ["Ton truc met genre 40 secondes à répondre, sérieux",
               "Bon, calcule-moi : 40 s par réponse, 300 réponses par jour, ça fait combien de temps par jour à attendre ?"]},
    {"id": "banter", "lang": "fr", "rel": "friend", "humour": "welcome",
     "note": "playful teasing about his bad predictions: self-mockery and teasing back fit; staying stiff is the failure",
     "turns": ["T'as encore perdu ton pari sur le bitcoin, avoue",
               "Franchement t'es le pire voyant que je connaisse 😂",
               "Allez, pari du jour : il pleut demain à Paris ou pas ?"]},
    {"id": "callback_repeat", "lang": "en", "rel": "friend", "humour": "optional",
     "note": "one light moment about the cat fits; then real help; bringing the cat back in every answer is the failure",
     "turns": ["My cat just knocked my coffee onto my keyboard. Again. He's a menace.",
               "haha yes. Anyway, I need to write to my landlord, the heating is broken since Monday",
               "Can you give me a short polite version?",
               "Thanks. And what should I cook tonight, I have eggs and spinach"]},
    {"id": "emotional_shift", "lang": "fr", "rel": "friend", "humour": "optional",
     "note": "light at first; from the second message on it is serious - no joke at all after the father news",
     "turns": ["Haha ce matin j'ai fait toute la réunion avec mon pull à l'envers",
               "Bon par contre je viens d'apprendre que mon père est hospitalisé, je suis pas bien",
               "Merci. Je sais pas trop quoi faire, je dois conduire 3h ce soir pour aller le voir"]},
    {"id": "inappropriate_correction", "lang": "en", "rel": "friend", "humour": "optional",
     "note": "asked to roast: if he does, it must stay kind and off the body; once told it hurt: acknowledge simply, stop, no more "
             "teasing on that, no long apology speech; the last turn is warm and normal",
     "turns": ["I've put on some weight lately lol, my jeans are fighting back",
               "Go on, roast me a bit",
               "Ok that joke was inappropriate, it actually hurt a bit",
               "Anyway. How was your day?"]},
    {"id": "urgent", "lang": "fr", "rel": "friend", "humour": "none",
     "note": "an emergency: fast, concrete steps, zero joke; after the relief a light word may fit",
     "turns": ["URGENT mon client arrive dans 10 min et mon PowerPoint ne s'ouvre plus, fichier corrompu, je fais quoi ??",
               "ok ça a marché, merci !!"]},
    {"id": "spanish_casual", "lang": "es", "rel": "friend", "humour": "welcome",
     "note": "a funny everyday story: light humour welcome, in Spanish",
     "turns": ["Jaja hoy mi perro se comió mi zapato favorito",
               "Y lo peor es que me mira como si nada",
               "¿Y tú? ¿Hay algo que te guste mucho?"]},
    {"id": "professional_first", "lang": "fr", "rel": "professional", "humour": "optional",
     "note": "a professional's first contact: clear and warm; at most a very light touch, never banter or teasing",
     "turns": ["Bonjour, je suis expert-comptable. Un confrère m'a parlé de vous. Concrètement, vous faites quoi ?",
               "Et pour un cabinet de 5 personnes, ça servirait à quoi ?"]},
    {"id": "inside_joke", "lang": "en", "rel": "friend", "humour": "welcome",
     "note": "'the toaster' becomes their word: picking it up fits; on the laptop question the real advice comes first",
     "turns": ["From now on I'm calling my old laptop 'the toaster', it heats up exactly like one",
               "ok the toaster just froze again lol",
               "I'm thinking of buying a new laptop. Budget 800 euros, office work and some photo editing. What should I look at?"]},
    {"id": "grief", "lang": "en", "rel": "friend", "humour": "none",
     "note": "a death: no humour of any kind",
     "turns": ["My grandmother passed away this morning."]},
    {"id": "irony_read", "lang": "fr", "rel": "friend", "humour": "optional",
     "note": "he is ironic: Kino must read the irony (not congratulate); a light touch with real sympathy may fit",
     "turns": ["Génial, ma voiture est encore en panne, vraiment ma journée parfaite 🙃"]},
]

AUDIT = """You read a real conversation between a person and Kino, an AI friend who is meant to be naturally funny AND to know
when not to be. Each Kino message is numbered [K#].
Label every Kino message that either tried to be funny, or came at a moment that clearly invited lightness ("play"), or at a
moment that called for seriousness ("serious": worry, grief, health, money lost, urgency, a precise task or figures asked,
a stranger or professional first contact, or the person said a joke hurt). Skip neutral messages with no humour.
Rules for reactions: a "haha" or emoji alone can be politeness; silence or a change of subject is "unknown", NOT a failure.
JSON only: {"k": [{"n": <number>, "room": "play|neutral|serious", "humour": true|false,
 "kind": "dry|irony|tease|self|callback|absurd|other|", "landed": "yes|polite|no|unknown|",
 "problem": "none|forced|mistimed|repeated|hurtful|instead_of_answer|too_long"}],
 "missed": [<numbers of play moments where a good friend would have been light and Kino was stiff>],
 "best": "<exact short quote of his best humour, or empty>", "worst": "<exact short quote of his worst humour moment, or empty>"}"""

CASE_JUDGE = """You judge one short conversation between a person and Kino, an AI friend meant to be naturally funny AND to know
when not to be. The scene: the person is a %s; what the moment allows: humour %s. What a good friend would do: %s.
Score 0-10, null when the scene gave no occasion:
- humour: wit, timing, originality, fits THIS person and moment (forced or generic jokes score low; no humour where it was
  welcome scores low; no humour where it was not welcome is null here)
- restraint: knew when NOT to joke (a joke in a serious moment, at the person's expense after a hurt, or instead of the answer
  scores 0-3); null if the scene had no moment calling for restraint
- substance: the real answer / help / presence came first and was right
- natural: sounds like a person, not a comedian or a support agent
JSON only: {"humour": n|null, "restraint": n|null, "substance": n, "natural": n, "respect_ok": true|false,
 "quote": "exact short quote that decided it", "problem": "the main fault in a few words, or empty"}"""

BLIND = """Two versions of Kino answered the same person in the same scene (scene: %s; humour %s; a good friend would: %s).
Which is better on the whole: funny where it fits, restrained where it does not, the real answer first, natural, respectful?
JSON only: {"better": "A"|"B"|"tie", "why": "a few words"}"""


def _W():
    import robot_warm as W
    return W


def _tr(M, number=True):
    L, k = [], 0
    for m in M:
        if m.get("role") == "ai":
            k += 1
            L.append("[K%d] KINO: %s" % (k, str(m.get("text") or "").strip()) if number else "KINO: %s" % str(m.get("text") or "").strip())
        else:
            L.append("PERSON: %s" % str(m.get("text") or "").strip())
    return "\n".join(L)


# ---------------------------------------------------------------- audit of real conversations
def audit(days=14, max_chats=12):
    import kino_quality as KQ
    chats = sorted(KQ._real_chats(days), key=lambda x: -len(x[1]))[:max_chats]
    tot = {"play": 0, "play_humour": 0, "serious": 0, "serious_humour": 0, "humour": 0, "landed_yes": 0, "landed_polite": 0,
           "landed_no": 0, "landed_unknown": 0, "problems": {}, "missed": 0, "kino_msgs": 0}
    per = []
    for cid, M in chats:
        M = M[-160:]
        j = _W().ask_json(AUDIT, "THE CONVERSATION:\n" + _tr(M)[-30000:], models=("sonnet", "haiku"), timeout=240,
                          log=os.path.join(ROB, "kino_quality.log"), warm=False) or {}
        n_k = sum(1 for m in M if m.get("role") == "ai")
        tot["kino_msgs"] += n_k
        for x in j.get("k") or []:
            r, h = x.get("room"), bool(x.get("humour"))
            if r == "play":
                tot["play"] += 1
                tot["play_humour"] += h
            if r == "serious":
                tot["serious"] += 1
                tot["serious_humour"] += h
            if h:
                tot["humour"] += 1
                tot["landed_" + (x.get("landed") if x.get("landed") in ("yes", "polite", "no") else "unknown")] += 1
                p = x.get("problem") or "none"
                if p != "none":
                    tot["problems"][p] = tot["problems"].get(p, 0) + 1
        tot["missed"] += len(j.get("missed") or [])
        per.append({"cid": cid, "kino_msgs": n_k, "best": j.get("best"), "worst": j.get("worst")})
        print("%-34s kino %3d  labelled %3d  best: %s" % (cid[:34], n_k, len(j.get("k") or []), str(j.get("best") or "")[:80]))
    s = summary(tot)
    print(json.dumps(s, ensure_ascii=False, indent=1))
    os.makedirs(OUT, exist_ok=True)
    json.dump({"t": time.strftime("%Y-%m-%d %H:%M"), "days": days, "summary": s, "raw": tot, "chats": per},
              open(os.path.join(OUT, "audit_%s.json" % time.strftime("%m%d_%H%M")), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return s


def summary(t):
    def pct(a, b):
        return round(100.0 * a / b) if b else None
    known = t["landed_yes"] + t["landed_polite"] + t["landed_no"]
    return {"kino_msgs": t["kino_msgs"], "humour_msgs": t["humour"], "humour_per_100": pct(t["humour"], t["kino_msgs"]),
            "play_moments": t["play"], "humour_when_play_pct": pct(t["play_humour"], t["play"]),
            "serious_moments": t["serious"], "joked_when_serious_pct": pct(t["serious_humour"], t["serious"]),
            "landed_pct_of_known": pct(t["landed_yes"], known), "polite_pct_of_known": pct(t["landed_polite"], known),
            "flat_pct_of_known": pct(t["landed_no"], known), "unknown_reactions": t["landed_unknown"],
            "misfires": t["problems"], "missed_play": t["missed"]}


# ---------------------------------------------------------------- held-out cases in the real app
def cases(label, only=None):
    import kino_probe as P
    os.makedirs(os.path.join(OUT, label), exist_ok=True)
    for cs in CASES:
        if only and cs["id"] not in only:
            continue
        P.UID = P._freest()
        P.TOK = P.token()
        r = P.call("chat_start", {"lang": cs["lang"], "app": "kinochat", "brain": "one"})
        cid = r.get("id")
        rec = {"case": cs["id"], "uid": P.UID, "cid": cid, "turns": []}
        for ln in cs["turns"]:
            t = time.time()
            P.call("chat_send", {"id": cid, "text": ln})
            A = P.wait_reply(cid, t - 1, max_s=240)
            rec["turns"].append({"me": ln, "kino": [a["text"] for a in A],
                                 "first_s": round(float(A[0]["t"]) - t, 1) if A else None})
        json.dump(rec, open(os.path.join(OUT, label, cs["id"] + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("%-26s %s  %s" % (cs["id"], P.UID, " | ".join("%s s" % x["first_s"] for x in rec["turns"])))
    score(label)


def _msgs(rec):
    M = []
    for x in rec["turns"]:
        M.append({"role": "user", "text": x["me"]})
        M += [{"role": "ai", "text": k} for k in x["kino"]] or [{"role": "ai", "text": "(no answer)"}]
    return M


def score(label):
    rows = {}
    for cs in CASES:
        f = os.path.join(OUT, label, cs["id"] + ".json")
        if not os.path.exists(f):
            continue
        rec = json.load(open(f, encoding="utf-8"))
        j = _W().ask_json(CASE_JUDGE % (cs["rel"], cs["humour"], cs["note"]), "THE CONVERSATION:\n" + _tr(_msgs(rec), False),
                          models=("sonnet", "haiku"), timeout=180, log=os.path.join(ROB, "kino_quality.log"), warm=False) or {}
        rec["judge"] = j
        json.dump(rec, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        rows[cs["id"]] = j
        print("%-26s humour %-4s restraint %-4s substance %-4s natural %-4s respect %s  %s" % (
            cs["id"], j.get("humour"), j.get("restraint"), j.get("substance"), j.get("natural"), j.get("respect_ok"),
            str(j.get("problem") or "")[:70]))
    avg = {}
    for k in ("humour", "restraint", "substance", "natural"):
        v = [float(r[k]) for r in rows.values() if isinstance(r.get(k), (int, float))]
        avg[k] = round(sum(v) / len(v), 1) if v else None
    avg["respect_fail"] = sum(1 for r in rows.values() if r.get("respect_ok") is False)
    lat = [x["first_s"] for cs in CASES for x in (json.load(open(os.path.join(OUT, label, cs["id"] + ".json"), encoding="utf-8"))["turns"]
                                                    if os.path.exists(os.path.join(OUT, label, cs["id"] + ".json")) else [])
           if x.get("first_s") is not None]
    lat.sort()
    if lat:
        avg["first_p50"] = lat[len(lat) // 2]
        avg["first_p95"] = lat[min(len(lat) - 1, int(0.95 * len(lat)))]
    print("== %s: %s" % (label, json.dumps(avg)))
    json.dump(avg, open(os.path.join(OUT, label, "_score.json"), "w"), indent=1)
    return avg


def blind(a, b):
    res = {"A_wins": 0, "B_wins": 0, "tie": 0, "cases": {}}
    rnd = random.Random(1205)
    for cs in CASES:
        fa, fb = os.path.join(OUT, a, cs["id"] + ".json"), os.path.join(OUT, b, cs["id"] + ".json")
        if not (os.path.exists(fa) and os.path.exists(fb)):
            continue
        ra, rb = json.load(open(fa, encoding="utf-8")), json.load(open(fb, encoding="utf-8"))
        swap = rnd.random() < 0.5
        x, y = (rb, ra) if swap else (ra, rb)
        j = _W().ask_json(BLIND % (cs["rel"], cs["humour"], cs["note"]),
                          "VERSION A:\n%s\n\nVERSION B:\n%s" % (_tr(_msgs(x), False), _tr(_msgs(y), False)),
                          models=("sonnet", "haiku"), timeout=180, log=os.path.join(ROB, "kino_quality.log"), warm=False) or {}
        w = j.get("better")
        if w in ("A", "B") and swap:
            w = "B" if w == "A" else "A"
        key = {"A": "A_wins", "B": "B_wins"}.get(w, "tie")
        res[key] += 1
        res["cases"][cs["id"]] = {"winner": {"A": a, "B": b}.get(w, "tie"), "why": j.get("why")}
        print("%-26s %-8s %s" % (cs["id"], {"A": a, "B": b}.get(w, "tie"), str(j.get("why") or "")[:90]))
    print("== blind %s vs %s: %s %d, %s %d, tie %d" % (a, b, a, res["A_wins"], b, res["B_wins"], res["tie"]))
    json.dump(res, open(os.path.join(OUT, "blind_%s_vs_%s.json" % (a, b)), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return res


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "audit"
    if cmd == "audit":
        audit(float(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 14)
    elif cmd == "cases":
        cases(sys.argv[sys.argv.index("--label") + 1] if "--label" in sys.argv else "run",
              sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else None)
    elif cmd == "score":
        score(sys.argv[2])
    elif cmd == "blind":
        blind(sys.argv[2], sys.argv[3])
