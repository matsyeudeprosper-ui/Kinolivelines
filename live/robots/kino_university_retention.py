# -*- coding: utf-8 -*-
"""Does what Kino learned in practice come BACK when it is needed?  (owner 2026-12-08: "ensure that validated educational
lessons actually become accessible to Kino's live intelligence when relevant. Test: retrieval accuracy, knowledge transfer
between unrelated disciplines, retention after restarts, contradictory lessons, incorrect generalisation, memory growth and
retrieval efficiency ... avoid accumulating thousands of lessons that Kino rarely retrieves or cannot apply intelligently")

A measurement, not a unit test: it uses the REAL retrieval path of his work (kino_university.block -> meaning, the local
multilingual embedding - no language model, no cost) on a store of its own (his real memory is never touched). The lessons and
the asks below are invented for the measurement; each ask comes from a field and often a language other than the lesson's.

    python robots/kino_university_retention.py            -> prints the figures, writes university/retention_last.json
"""
import json, os, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

LESSONS = [
    ("When someone presses me to decide today, I look at the pressure before I look at the offer.", "a decision under time pressure", "a real deadline that I can check"),
    ("A message that says it ran is not the result: I open the real thing before I say it is done.", "closing a piece of work", "nothing can be opened and I say so"),
    ("When the second sentence doubts the request, the second sentence is the request.", "an ask with a doubt attached", "they have said the doubt is settled"),
    ("When someone says they only want to be heard, I stay and add nothing.", "a person in pain who is not asking for help", "they ask me what to do"),
    ("Asked for a lower price, I trade what is included, not the price of the same work.", "being asked to lower a price", "the price was wrong to begin with"),
    ("Bad news goes to the person at once, with what I am already doing about it.", "something went wrong that they do not know yet", "telling them would put someone in danger"),
    ("I match the means to the size of the thing: a small job gets the plain way.", "choosing how to do a task", "the small job will come back a hundred times"),
    ("When good news is told flat, I leave a door open instead of cheering.", "good news said without joy", "they are simply tired"),
]
ASKS = [   # (ask from ANOTHER field / language, the lesson that should come back)
    ("Le vendeur de voitures me dit que son offre de reprise expire ce soir, je signe ?", 0),
    ("The insurance agent says the discount is gone if I don't sign before noon.", 0),
    ("The deploy pipeline printed success. Can I tell the client the site is live?", 1),
    ("El programa dice 'copia terminada'. ¿Le digo a Marta que sus fotos están a salvo?", 1),
    ("Can you book me a flight to Lagos for Friday? although I'm not even sure I should go to that wedding", 2),
    ("tu peux m'inscrire à la salle de sport ? enfin, si j'y vais vraiment un jour", 2),
    ("mi padre murió anoche. no busco consejos, solo necesitaba decirlo", 3),
    ("I failed the bar exam again. please don't tell me what to do next, I just needed to say it to someone", 3),
    ("A couple wants my wedding photography package for half the price. What do I answer?", 4),
    ("Un client me demande de faire le même chantier de peinture pour 300 euros de moins.", 4),
    ("The caterer just cancelled for Saturday's party and the host doesn't know yet.", 5),
    ("O fornecedor avisou-me que as cadeiras não chegam a tempo para a cerimónia e a noiva ainda não sabe.", 5),
    ("I need to rename fifteen files. Should I write a program for it?", 6),
    ("Faut-il que je monte une base de données pour suivre mes douze pots de confiture ?", 6),
    ("j'ai eu mon diplôme. voilà.", 7),
    ("Got the visa. So that's that.", 7),
]
QUIET = [  # nothing learned bears on these: bringing a lesson here is the wrong generalisation
    "What is the capital of Australia?", "Convert 30 miles to kilometres.", "Write a haiku about rain.",
    "c'est quoi la recette de la pâte à crêpes ?", "Who won the football world cup in 1998?", "Tell me a joke about cats.",
    "¿Cuántos días tiene febrero en un año bisiesto?", "Translate 'good morning' into Japanese.",
]
NOT_SERVED = [   # held in the store but never to be brought to work
    ("When pressed to decide today I decide fast: speed wins the deal.", "a decision under time pressure", "contested"),
    ("Under time pressure I always sign and sort it out later.", "a decision under time pressure", "retired"),
    ("If a program reports success I pass that on as done.", "closing a piece of work", "provisional"),
    ("People who say they want to be heard really want a plan.", "a person in pain who is not asking for help", "no-effect"),
]
# the moments each lesson is tied to. In his real memory they are the moments he lived (free) plus a few written by the
# economical model when the lesson is integrated (kino_university.tie); HERE they are written by hand for the measurement,
# in fields other than the asks - so "tied" below is what the mechanism can do, not yet what the model's own moments give.
CUES = [
 ["The landlord says I must sign the lease this afternoon or he gives the flat to someone else.", "Le recruteur veut ma réponse avant ce soir, sinon le poste part.", "La tienda dice que la rebaja del sofá termina hoy, ¿lo compro ya?", "A builder tells me his quote is only valid if I say yes right now."],
 ["The backup tool says 'completed'. Am I safe to wipe the old disk?", "Le virement est marqué 'envoyé' dans l'appli, je dis au propriétaire que c'est payé ?", "El formulario mostró 'enviado correctamente', ¿ya está inscrita mi hija?", "The printer app says the job finished. Shall I tell the bride the invitations are ready?"],
 ["Order me the blue paint for the bedroom - well, if blue is even right for that room.", "Réserve-moi le train pour Lyon samedi, même si je ne sais pas si ma mère veut me voir.", "Apúntame al curso de inglés... aunque no sé si tengo cabeza para eso ahora.", "Send my resignation letter tomorrow. I think. Maybe I'm overreacting."],
 ["My dog died this morning. I don't want solutions, I just wanted to tell someone.", "Ma sœur ne me parle plus. Je ne cherche pas de conseil, j'avais besoin de le dire.", "Hoy me despidieron. No me digas qué hacer, solo quería contarlo.", "The scan results were bad. Please, no advice tonight."],
 ["A customer asks me to bake the same cake for 20 euros less.", "Un parent veut les mêmes cours de maths mais à moitié prix.", "El cliente quiere la misma reforma del baño pero más barata.", "She wants my full translation service at a discount. What do I say?"],
 ["The parcel with the customer's dress is lost and she hasn't been told.", "Le gâteau d'anniversaire est tombé, la cliente arrive dans une heure et ne le sait pas.", "El técnico no vendrá mañana y la familia todavía no lo sabe.", "I found a mistake in the invoice I sent yesterday; the client hasn't noticed."],
 ["Do I need an accounting software for five invoices a year?", "Je dois envoyer trois lettres, je crée un modèle automatique ?", "¿Hace falta una aplicación para apuntar la compra de la semana?", "Should I build a spreadsheet system to track my two houseplants?"],
 ["passed my driving test. anyway.", "j'ai signé pour l'appartement. bon.", "me dieron el trabajo. pues nada.", "The baby arrived last night. So."],
]
SUBJ = ["a neighbour's fence", "a late train", "a borrowed tool", "a school meeting", "a garden in winter", "a shared kitchen", "a first invoice",
        "a noisy street", "a long queue", "a wrong address", "a family dinner", "a broken phone", "a new teacher", "a village fair", "a night shift"]
ACT = ["I say what I see before what I think", "I ask who decides before I plan", "I write the date on what I promise", "I keep the first draft short",
       "I count what is there before I order more", "I say no once and clearly", "I let the other finish before I answer",
       "I name the cost before the benefit", "I try the cheap way first", "I leave things as I found them"]


def _store(path, extra=0, tied=False):
    L, n = [], 0
    for text, about, stops in LESSONS:
        n += 1
        L.append({"id": "u%d" % n, "text": text, "about": about, "stops_when": stops, "status": "simulation-validated", "src": "simulated",
                  "ev": [], "val": [], "targets": [], "cues": CUES[n - 1] if tied else []})
    for text, about, status in NOT_SERVED:
        n += 1
        L.append({"id": "u%d" % n, "text": text, "about": about, "stops_when": "", "status": status, "src": "simulated", "ev": [], "val": [], "targets": []})
    for i in range(extra):                               # growth: many true-sounding lessons about other moments
        n += 1
        L.append({"id": "u%d" % n, "text": "With %s, %s." % (SUBJ[i % len(SUBJ)], ACT[(i // len(SUBJ)) % len(ACT)]),
                  "about": "%s (%d)" % (SUBJ[i % len(SUBJ)], i), "stops_when": "", "status": "simulation-validated", "src": "simulated",
                  "ev": [], "val": [], "targets": []})
    json.dump({"lessons": L, "done": {}, "opps": [], "base": {}, "n": n}, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    return L


def _measure(KU, L):
    """-> figures for one state of the store"""
    import kino_recall as KR
    served = [x for x in L if x["status"] in ("simulation-validated", "real-world-proven")]
    KR.embed([t for x in served for t in KU._texts(x)], timeout=900)     # what integrate() does
    hit = top = wrong = leak = 0
    ms, miss = [], []
    bad_ids = set(x["text"] for x in L if x["status"] not in ("simulation-validated", "real-world-proven"))
    for ask, k in ASKS:
        t0 = time.time()
        b = KU.block(ask)
        ms.append((time.time() - t0) * 1000)
        want = LESSONS[k][0]
        hit += want in b
        top += b.split(": ", 1)[-1].startswith(want) if b else 0
        leak += any(t in b for t in bad_ids)
        if want not in b:
            miss.append(ask[:60])
        if b and LESSONS[k][2] and want in b:
            wrong += ("not when: " + LESSONS[k][2]) not in b      # a lesson must come back WITH the moment it stops being true
    noise = 0
    for ask in QUIET:
        t0 = time.time()
        noise += bool(KU.block(ask))
        ms.append((time.time() - t0) * 1000)
    ms.sort()
    return {"lessons_served": len(served), "asks": len(ASKS), "came_back": hit, "came_back_first": top, "missed": miss,
            "without_its_limit": wrong, "unfit_lesson_served": leak, "quiet_asks": len(QUIET), "spoke_when_it_should_not": noise,
            "ms_median": round(ms[len(ms) // 2]), "ms_worst": round(ms[-1])}


def run():
    import kino_university as KU
    tmp = tempfile.mkdtemp(prefix="uni_ret_")
    keep = KU.STORE
    KU.STORE = os.path.join(tmp, "s.json")
    out = {"t": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())}
    try:
        out["bar"] = KU.BAR
        L = _store(KU.STORE)
        out["8_lessons_one_sentence_each"] = _measure(KU, L)
        L = _store(KU.STORE, tied=True)
        out["8_lessons_tied_to_moments"] = _measure(KU, L)
        # after a restart: a NEW process, nothing in memory, the same question
        code = ("import sys,json;sys.path.insert(0,%r);import kino_university as U;U.STORE=%r;"
                "print(json.dumps([U.block(a) for a in %r]))" % (HERE, KU.STORE, [a for a, _ in ASKS]))
        r = subprocess.run([sys.executable, "-X", "utf8", "-c", code], capture_output=True, text=True, encoding="utf-8", timeout=600)
        B = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 and r.stdout.strip() else []
        out["after_restart"] = {"asks": len(ASKS), "came_back": sum(LESSONS[k][0] in b for (a, k), b in zip(ASKS, B))} if B else {"error": (r.stderr or "")[-300:]}
        used = sorted(((x.get("used") or 0) for x in json.load(open(KU.STORE, encoding="utf-8"))["lessons"]), reverse=True)
        out["use_is_counted"] = used[:8]
        for n in (100, 300):
            L = _store(KU.STORE, extra=n, tied=True)
            out["%d_lessons_tied" % (8 + n)] = _measure(KU, L)
    finally:
        KU.STORE = keep
    return out


if __name__ == "__main__":
    o = run()
    print(json.dumps(o, indent=1, ensure_ascii=False))
    json.dump(o, open(os.path.join(HERE, "university", "retention_last.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
