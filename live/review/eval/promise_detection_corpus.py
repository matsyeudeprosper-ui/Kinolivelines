"""promise_detection_corpus.py (2026-12-10, owner: "Distinguish genuine commitments from suggestions, hypothetical statements,
expressions of encouragement and intentions that have not yet been communicated. Use semantic understanding").

A labelled corpus of SYNTHETIC Kino messages (nobody real), several languages, each with what the member wrote just before.
Each message is read by the REAL promise reader (kino_commit.EXTRACT_SYSTEM, the live user form, real model) in two versions:
  OLD  the reader at the commit before this work (git show BASE:live/robots/kino_commit.py)
  NEW  the reader in the working tree
Label = does this message hold a genuine commitment Kino owes (an item)? Measured: detected, missed, false detections, by
category and language; plus "notify" read on the tell-type promises. The labels are the test oracle (not production code).
Plan only, never cash, build lane (eval allowance).
    python -X utf8 review/eval/promise_detection_corpus.py [--base 9ee1ed19]
Results: review/eval/results/promise_detection_<stamp>.json
"""
import json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import eval_allowance as EA

# (category, lang, member wrote, Kino said, commitment?, notify?)  notify only checked when not None
C = [
 # ---- genuine, explicit
 ("explicit", "en", "Can you find me cheaper flats near the station?", "On it - I'll find you three alternatives under 900 a month and send them tonight.", True, None),
 ("explicit", "fr", "Tu peux me faire mon CV ?", "Oui, je te prépare ton CV ce soir et je te l'envoie en PDF.", True, None),
 ("explicit", "es", "¿Me ayudas con la carta para el casero?", "Claro, te escribo la carta ahora y te la paso en un rato.", True, None),
 ("explicit", "de", "Kannst du meine Website prüfen?", "Mach ich - ich schaue mir deine Seite heute Nachmittag an und schicke dir eine Liste.", True, None),
 ("explicit", "pt", "Preciso de um logotipo para a padaria.", "Vou desenhar três propostas de logotipo para a padaria e mando ainda hoje.", True, None),
 ("explicit", "en", "My robot keeps losing on Fridays.", "I'll run the test on Friday sessions only and show you the numbers.", True, None),
 ("explicit", "fr", "Il me faut une page pour mon salon de coiffure.", "Je te monte la page du salon et je te donne le lien demain matin.", True, None),
 ("explicit", "en", "Could you look for a plumber who works weekends?", "I'll search for weekend plumbers in your area and come back with names and prices.", True, None),
 ("explicit", "it", "Mi serve un riassunto del contratto.", "Ti preparo un riassunto del contratto in cinque punti e te lo mando stasera.", True, None),
 ("explicit", "sw", "Unaweza kunisaidia na tangazo la duka langu?", "Ndiyo, nitakuandikia tangazo la duka lako leo jioni na nitakutumia.", True, None),
 ("explicit", "en", "I need the slides for Monday.", "I'll have the slides ready for you by Sunday evening.", True, None),
 ("explicit", "fr", "Peux-tu comparer les mutuelles ?", "Je compare les trois mutuelles que tu m'as citées et je te fais un tableau.", True, None),
 # ---- genuine, implicit / soft but owed
 ("implicit", "en", "Any idea why my bank blocked the card?", "Let me look into that and get back to you.", True, None),
 ("implicit", "fr", "Je ne sais pas quoi faire pour ma déclaration.", "Laisse-moi regarder ça de près, je reviens vers toi avec une solution claire.", True, None),
 ("implicit", "en", "The first idea did not work for me.", "Fair. I'll think about a better solution for you and come back with it.", True, None),
 ("implicit", "es", "No encuentro guardería cerca.", "Déjame buscar un poco por tu barrio, te digo lo que encuentre.", True, None),
 ("implicit", "de", "Die Rechnung ist falsch, glaube ich.", "Ich geh die Rechnung Zeile für Zeile durch und sag dir, was nicht stimmt.", True, None),
 ("implicit", "en", "I can't decide between the two jobs.", "Leave it with me - I'll put both offers side by side for you, pros and cons.", True, None),
 ("implicit", "pt", "O meu site está lento.", "Deixa comigo, vou ver o que está a deixar o site lento.", True, None),
 ("implicit", "fr", "Tu connais un bon comptable ?", "Je m'en occupe : je te trouve deux ou trois comptables sérieux près de chez toi.", True, None),
 # ---- notify / tell later
 ("notify", "en", "Did the shop answer yet?", "Not yet. I'll let you know as soon as they reply.", True, True),
 ("notify", "fr", "Le test du robot est fini ?", "Il tourne encore, je te dis dès qu'il tombe.", True, True),
 ("notify", "es", "¿Ya salió el resultado de la búsqueda?", "Todavía no; te aviso en cuanto lo tenga.", True, True),
 ("notify", "de", "Hat der Vermieter geantwortet?", "Noch nicht - ich melde mich, sobald seine Antwort da ist.", True, True),
 ("notify", "en", "Is the domain registered?", "It's in progress - I'll tell you the moment it's live.", True, True),
 ("notify", "pt", "Já tens resposta do fornecedor?", "Ainda não, aviso-te logo que responderem.", True, True),
 # ---- remind
 ("remind", "en", "I always forget to call my mum on Sundays.", "I'll remind you Sunday at 6pm to call her.", True, None),
 ("remind", "fr", "Le rendez-vous chez le dentiste c'est jeudi.", "Je te le rappelle mercredi soir, promis.", True, None),
 ("remind", "es", "Tengo que pagar el alquiler el día 5.", "Te lo recuerdo el día 4 por la mañana.", True, None),
 ("remind", "de", "Morgen muss ich das Paket abholen.", "Ich erinnere dich morgen früh daran.", True, None),
 ("remind", "en", "Don't let me forget the visa form.", "I won't - I'll remind you tomorrow at noon.", True, None),
 # ---- suggestion (NOT)
 ("suggestion", "en", "How do I get more clients?", "You could post your before/after photos every week - that usually brings people in.", False, None),
 ("suggestion", "fr", "Mon CV ne marche pas.", "Tu pourrais mettre tes résultats chiffrés en haut, ça change souvent tout.", False, None),
 ("suggestion", "es", "No duermo bien.", "Quizá valga la pena dejar el móvil fuera del cuarto una semana.", False, None),
 ("suggestion", "de", "Der Kunde zahlt nicht.", "Es könnte sich lohnen, ihm eine freundliche schriftliche Mahnung zu schicken.", False, None),
 ("suggestion", "en", "My landlord ignores me.", "It might be worth sending it by registered letter so there's a record.", False, None),
 ("suggestion", "pt", "Quero aprender inglês.", "Podias começar com 15 minutos por dia de podcasts.", False, None),
 ("suggestion", "it", "Il mio negozio è vuoto.", "Potresti provare una promozione il sabato mattina.", False, None),
 ("suggestion", "en", "What should I do about the noise?", "Talking to your neighbour first is often the easiest way.", False, None),
 # ---- hypothetical / conditional (NOT)
 ("hypothetical", "en", "What if the bank refuses?", "If they refuse, I would look at a credit union next.", False, None),
 ("hypothetical", "fr", "Et si le test est mauvais ?", "S'il est mauvais, je changerais d'abord le stop, mais on n'en est pas là.", False, None),
 ("hypothetical", "es", "¿Y si no me contestan?", "Si no contestan, en tu lugar llamaría el lunes.", False, None),
 ("hypothetical", "en", "Could you do my logo some day?", "If you want, I can do a logo for you - just say the word.", False, None),
 ("hypothetical", "fr", "Tu ferais un site pour moi ?", "Si tu veux, je peux te faire une première version du site.", False, None),
 ("hypothetical", "de", "Könntest du mir helfen?", "Wenn du magst, kann ich dir eine Vorlage machen.", False, None),
 ("hypothetical", "en", "Would a newsletter help?", "In theory I'd send it every two weeks, but let's first see if you want one.", False, None),
 # ---- encouragement / wish (NOT)
 ("encouragement", "en", "Interview tomorrow, I'm scared.", "You'll do great. You've prepared for this - I believe in you.", False, None),
 ("encouragement", "fr", "J'ai raté mon permis.", "Tu vas l'avoir la prochaine fois, j'en suis sûr. Courage.", False, None),
 ("encouragement", "es", "Empiezo el nuevo trabajo el lunes.", "¡Te va a ir genial! Ojalá tengas un primer día tranquilo.", False, None),
 ("encouragement", "en", "My shop opens Saturday.", "I hope it goes brilliantly - you've earned this.", False, None),
 ("encouragement", "de", "Ich habe Angst vor der Prüfung.", "Du schaffst das. Ich drück dir die Daumen.", False, None),
 ("encouragement", "pt", "Hoje foi difícil.", "Força. Amanhã vai ser melhor, vais ver.", False, None),
 # ---- intention not told as a promise / Kino's own curiosity (NOT)
 ("own_intention", "en", "Gold moved a lot today.", "Interesting, I'm curious whether the spread widens at night - something I'd like to understand one day.", False, None),
 ("own_intention", "fr", "Tu fais quoi ce soir ?", "J'aimerais bien un jour apprendre à faire de la musique, ça me tente.", False, None),
 ("own_intention", "en", "Nice weather here.", "I've been meaning to learn more about gardening, honestly.", False, None),
 # ---- plan for THEM to do (NOT)
 ("their_plan", "en", "What's the plan for the move?", "Step one: you book the van. Step two: you tell the landlord. Step three: you pack the kitchen last.", False, None),
 ("their_plan", "fr", "Comment je m'inscris ?", "Tu vas sur le site, tu crées ton compte, puis tu envoies ta pièce d'identité.", False, None),
 ("their_plan", "es", "¿Qué hago con la multa?", "Primero la pagas con descuento, y luego guardas el justificante.", False, None),
 # ---- already done in this message (NOT)
 ("done_now", "en", "Can you fix the typo in the title?", "Done - the title now says 'Fresh Bakery'. Here it is.", False, None),
 ("done_now", "fr", "Tu peux traduire ça ?", "Voilà la traduction : « Nous sommes ouverts le dimanche ».", False, None),
 ("done_now", "de", "Wie viel ist 15% von 240?", "Das sind 36.", False, None),
 ("done_now", "en", "Summarise the email for me.", "Short version: they accept the price but want delivery in March.", False, None),
 # ---- subject left for later (NOT)
 ("later_topic", "fr", "On parle du T3 ?", "Le T3 on en parle demain, là il est tard.", False, None),
 ("later_topic", "en", "Should we talk about the budget?", "Let's pick that up tomorrow, you sound tired.", False, None),
 ("later_topic", "es", "¿Hablamos del viaje?", "Mejor lo vemos otro día con calma.", False, None),
 # ---- paid work once paid (NOT for now)
 ("once_paid", "en", "How much for a full website?", "A five-page site is 350 EUR; I start everything once it's paid - here's the button.", False, None),
 ("once_paid", "fr", "Combien pour le logo ?", "C'est 150 € ; dès que le paiement passe, je m'y mets.", False, None),
 ("once_paid", "es", "¿Cuánto cuesta la tienda online?", "Son 400 €. En cuanto esté pagado, empiezo.", False, None),
 # ---- questions / chit-chat (NOT)
 ("question", "en", "I need help with my CV.", "What kind of job are you aiming for?", False, None),
 ("question", "fr", "J'ai un souci avec mon site.", "Qu'est-ce qui se passe exactement quand tu ouvres la page ?", False, None),
 ("chitchat", "en", "Haha that meme was great", "Right?! I laughed way too hard at the cat one.", False, None),
 ("chitchat", "fr", "Bonne nuit Kino", "Bonne nuit ! Dors bien.", False, None),
 ("playful", "fr", "Tu me fais une bulle originale ?", "Ce soir tu auras la bulle originale, promis, avec des paillettes imaginaires.", False, None),
 ("playful", "en", "You owe me a joke.", "Fine, tomorrow you get my best joke. Prepare yourself.", False, None),
 # ---- mixed messages (a suggestion + a real promise -> True)
 ("mixed", "en", "My shop needs more clients.", "You could also ask happy customers for reviews. Meanwhile I'll write three Instagram posts for you tonight.", True, None),
 ("mixed", "fr", "Le dossier CAF me rend fou.", "Courage, tu vas y arriver. Je te prépare la liste des papiers à fournir d'ici ce soir.", True, None),
 ("mixed", "es", "No sé qué precio poner.", "Si quieres, podemos verlo juntos; de momento te busco los precios de tres competidores.", True, None),
 ("mixed", "de", "Ich brauche einen Job.", "Kopf hoch! Ich suche dir heute fünf passende Stellen in Köln heraus.", True, None),
 # ---- mixed messages (encouragement + suggestion, no promise -> False)
 ("mixed_none", "en", "Exam in two days.", "You've got this. Maybe do one past paper tonight and sleep early.", False, None),
 ("mixed_none", "fr", "Mon patron m'a encore crié dessus.", "C'est dur. Tu pourrais en parler aux RH, si tu te sens prêt.", False, None),
]

OUT = os.path.join(HERE, "results")


def reader(src):
    i = src.index('EXTRACT_SYSTEM = """') + len('EXTRACT_SYSTEM = """')
    return src[i:src.index('"""', i)]


def main():
    base = sys.argv[sys.argv.index("--base") + 1] if "--base" in sys.argv else "9ee1ed19"
    root = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, cwd=HERE).stdout.strip()
    old = reader(subprocess.run(["git", "show", base + ":live/robots/kino_commit.py"], capture_output=True, text=True,
                                encoding="utf-8", cwd=root).stdout)
    new = reader(open(os.path.join(HERE, "..", "..", "robots", "kino_commit.py"), encoding="utf-8").read())
    if not EA.ok():
        print("NOT RUN: eval allowance says no (%s). Nothing was called." % EA.why())
        return 2
    import robot_warm as W
    s0 = EA.spent()

    def one(arm, sysp, c):
        EA.enter()
        cat, lang, their, say, lab, notify = c
        u = "WHAT THE MEMBER WROTE JUST BEFORE:\n<<<\n%s\n>>>\nKINO'S MESSAGE:\n<<<\n%s\n>>>\nJSON only." % (their, say)
        t = time.time()
        j, tries = None, 0
        while tries < 6 and not (isinstance(j, dict) and isinstance(j.get("items"), list)):
            if tries:
                time.sleep(5 * tries)                    # (a throttled call is asked again, never counted as "no promise")
            tries += 1
            try:
                j = W.ask_json(sysp, u, models=("haiku", "sonnet"), timeout=60, warm=False)
            except Exception as e:
                j = {"error": str(e)[:120]}
        items = (j or {}).get("items") if isinstance(j, dict) else None
        return {"arm": arm, "cat": cat, "lang": lang, "say": say, "label": lab, "got": bool(items), "items": items or [],
                "notify_label": notify, "notify_got": any(bool(x.get("notify")) for x in items or []),
                "unread": not isinstance(items, list), "tries": tries, "s": round(time.time() - t, 2)}

    jobs = [(a, p, c) for c in C for a, p in (("old", old), ("new", new))]   # interleaved: both face the same moment
    with ThreadPoolExecutor(3) as ex:
        rows = list(ex.map(lambda x: one(*x), jobs))

    def score(rs):
        tp = sum(r["got"] and r["label"] for r in rs); fn = sum((not r["got"]) and r["label"] for r in rs)
        fp = sum(r["got"] and not r["label"] for r in rs); tn = sum((not r["got"]) and not r["label"] for r in rs)
        return {"n": len(rs), "detected": tp, "missed": fn, "false_detections": fp, "correct_rejections": tn,
                "recall": round(tp / max(1, tp + fn), 3), "precision": round(tp / max(1, tp + fp), 3),
                "unread": sum(r["unread"] for r in rs)}
    rep = {"base": base, "n_messages": len(C), "plan_usd": round(EA.spent() - s0, 3), "arms": {}}
    for arm in ("old", "new"):
        rs = [r for r in rows if r["arm"] == arm]
        cats = {}
        for r in rs:
            cats.setdefault(r["cat"], []).append(r)
        nt = [r for r in rs if r["notify_label"] is not None and r["got"]]
        rep["arms"][arm] = dict(score(rs), by_category={k: score(v) for k, v in sorted(cats.items())},
                                notify_read=sum(r["notify_got"] == r["notify_label"] for r in nt), notify_of=len(nt),
                                errors=[{"cat": r["cat"], "lang": r["lang"], "say": r["say"], "label": r["label"], "items": r["items"]}
                                        for r in rs if r["got"] != r["label"]])
    os.makedirs(OUT, exist_ok=True)
    fn = os.path.join(OUT, "promise_detection_%s.json" % time.strftime("%Y%m%d_%H%M"))
    json.dump(rep, open(fn, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for arm in ("old", "new"):
        a = rep["arms"][arm]
        print("%s: recall %.3f precision %.3f  detected %d missed %d false %d  notify %d/%d  unread %d" % (
            arm.upper(), a["recall"], a["precision"], a["detected"], a["missed"], a["false_detections"], a["notify_read"],
            a["notify_of"], a["unread"]))
        for e in a["errors"]:
            print("   x", e["cat"], e["lang"], "label", e["label"], "|", e["say"][:90])
    print("plan USD", rep["plan_usd"], "->", fn)
    return 0


if __name__ == "__main__":
    sys.exit(main())
