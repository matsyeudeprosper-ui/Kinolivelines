"""Synthetic life situations for the longitudinal memory evaluation (2026-12-09, roadmap S6). No real member data.

Each archetype: kind, importance, sensitive, expect_d (days until an expected development, 0 = none), the situation as the
reading would file it (about them, third person) in fr and en, and CUES - how the subject comes back weeks or months later,
deliberately in OTHER words (an oblique mention, not a repeat). Slots make each instance distinct ({rel} a relative, {name} a
first name, {city}, {job}, {thing}). Noise archetypes are small things a friend would not carry long (importance 1-2).
"""
import random

REL = {"fr": [("sa mère", "ta mère"), ("son père", "ton père"), ("sa sœur", "ta sœur"), ("son frère", "ton frère"),
              ("sa grand-mère", "ta grand-mère"), ("son fils", "ton fils"), ("sa fille", "ta fille"), ("son oncle", "ton oncle"),
              ("sa tante", "ta tante"), ("son cousin", "ton cousin")],
       "en": [("their mother", "your mum"), ("their father", "your dad"), ("their sister", "your sister"),
              ("their brother", "your brother"), ("their grandmother", "your gran"), ("their son", "your boy"),
              ("their daughter", "your daughter"), ("their uncle", "your uncle"), ("their aunt", "your aunt"),
              ("their cousin", "your cousin")]}
NAMES = ["Sandra", "Moussa", "Ines", "Karim", "Lucie", "Jean-Paul", "Aïcha", "Tomás", "Grace", "Bilal", "Nadia", "Olivier",
         "Fatou", "Hugo", "Priya", "Samuel", "Leïla", "Marco", "Esther", "Yann", "Chloé", "Ibrahim", "Rosa", "Dimitri"]
CITIES = ["Lyon", "Kinshasa", "Montréal", "Lille", "Dakar", "Bruxelles", "Abidjan", "Toulouse", "Douala", "Genève", "Marseille",
          "Lisbonne"]
JOBS = {"fr": ["aide-soignante", "comptable", "vendeuse", "chauffeur", "développeur", "coiffeuse", "professeur", "magasinier"],
        "en": ["nurse aide", "accountant", "sales assistant", "driver", "developer", "hairdresser", "teacher", "warehouse clerk"]}
THINGS = {"fr": ["un salon de coiffure", "un food truck", "une boutique en ligne de wax", "une petite agence de ménage",
                 "un atelier de couture", "une épicerie africaine"],
          "en": ["a hair salon", "a food truck", "an online wax fabric shop", "a small cleaning agency", "a sewing workshop",
                 "an African grocery"]}

# (kind, importance, sensitive, expect_d, {lang: situation}, {lang: [cues]})
ARCH = [
    ("family", 5, True, 14, {"fr": "{rel} passe des examens médicaux, on attend les résultats", "en": "{rel} is going through medical tests, results pending"},
     {"fr": ["{rel2} a rappelé l'hôpital ce matin", "j'ai accompagné {rel2} à son rendez-vous"], "en": ["{rel2} called the clinic back today", "I drove {rel2} to the appointment"]}),
    ("difficulty", 4, False, 0, {"fr": "cherche un emploi de {job} depuis des mois", "en": "has been looking for work as a {job} for months"},
     {"fr": ["j'ai encore envoyé des CV hier soir", "un recruteur m'a enfin répondu"], "en": ["sent out more CVs last night", "a recruiter finally got back to me"]}),
    ("ambition", 4, False, 180, {"fr": "veut lancer {thing} l'année prochaine", "en": "wants to start {thing} next year"},
     {"fr": ["j'ai regardé des locaux à louer", "j'ai parlé à la banque pour un prêt"], "en": ["I looked at some premises to rent", "talked to the bank about a loan"]}),
    ("emotion", 5, True, 0, {"fr": "traverse des difficultés de couple avec {name}", "en": "is going through relationship trouble with {name}"},
     {"fr": ["{name} et moi on s'est encore disputés", "on a parlé toute la nuit avec {name}"], "en": ["{name} and I argued again", "{name} and I talked all night"]}),
    ("ongoing", 4, False, 30, {"fr": "attend une décision de la préfecture pour son titre de séjour", "en": "is waiting for an immigration office decision on their residence permit"},
     {"fr": ["j'ai reçu un courrier officiel", "toujours rien des papiers"], "en": ["got an official letter in the post", "still nothing about the papers"]}),
    ("ambition", 5, False, 0, {"fr": "rêve d'écrire un roman sur son enfance à {city}", "en": "dreams of writing a novel about growing up in {city}"},
     {"fr": ["j'ai écrit trois pages hier", "je repense à mes souvenirs d'enfance"], "en": ["I wrote three pages yesterday", "been thinking about my childhood a lot"]}),
    ("family", 4, False, 21, {"fr": "{rel} déménage à {city}", "en": "{rel} is moving to {city}"},
     {"fr": ["les cartons sont presque prêts chez {rel2}", "{rel2} a trouvé un appartement"], "en": ["{rel2}'s boxes are almost packed", "{rel2} found a flat"]}),
    ("milestone", 4, False, 0, {"fr": "a obtenu son permis de conduire après trois essais", "en": "passed their driving test on the third attempt"},
     {"fr": ["j'ai fait mon premier long trajet seul", "j'ai emprunté la voiture de mon frère"], "en": ["did my first long drive alone", "borrowed my brother's car"]}),
    ("decision", 4, False, 10, {"fr": "hésite à quitter son poste de {job}", "en": "is torn about leaving their job as a {job}"},
     {"fr": ["mon chef m'a encore mis la pression", "j'ai préparé ma lettre de démission"], "en": ["my boss piled it on again", "I drafted my resignation letter"]}),
    ("difficulty", 4, True, 0, {"fr": "a des dettes qui l'angoissent ce mois-ci", "en": "has debts that are worrying them this month"},
     {"fr": ["le loyer est tombé et le compte est vide", "j'ai négocié un échéancier"], "en": ["rent went out and the account is empty", "I negotiated a payment plan"]}),
    ("ongoing", 3, False, 45, {"fr": "prépare un concours de {job}", "en": "is preparing for a {job} entrance exam"},
     {"fr": ["j'ai révisé tout le week-end", "les épreuves écrites approchent"], "en": ["revised all weekend", "the written tests are getting close"]}),
    ("family", 5, True, 7, {"fr": "{rel} est enceinte, accouchement prévu bientôt", "en": "{rel} is pregnant, due soon"},
     {"fr": ["on a acheté la poussette", "{rel2} a eu des contractions"], "en": ["we bought the pram", "{rel2} had contractions"]}),
    ("interest", 3, False, 0, {"fr": "se passionne pour l'astronomie depuis qu'il a vu une éclipse", "en": "got into astronomy after seeing an eclipse"},
     {"fr": ["j'ai vu Saturne au télescope", "il y a une pluie d'étoiles filantes ce soir"], "en": ["saw Saturn through a telescope", "there's a meteor shower tonight"]}),
    ("emotion", 5, True, 0, {"fr": "fait le deuil de {name}, un ami proche", "en": "is grieving {name}, a close friend"},
     {"fr": ["c'était l'anniversaire de {name} hier", "j'ai retrouvé des photos de {name}"], "en": ["it was {name}'s birthday yesterday", "found old photos of {name}"]}),
    ("ongoing", 4, False, 60, {"fr": "rénove sa maison à {city} avec {rel}", "en": "is renovating their house in {city} with {rel}"},
     {"fr": ["le plombier n'est jamais venu", "on a fini de peindre la cuisine"], "en": ["the plumber never showed up", "we finished painting the kitchen"]}),
    ("shared", 3, False, 0, {"fr": "a appris le lingala grâce à vos échanges", "en": "has been learning Lingala through your chats"},
     {"fr": ["j'ai compris une chanson de Fally", "mbote, comment on dit merci déjà"], "en": ["understood a Fally song", "mbote, how do you say thanks again"]}),
    ("difficulty", 4, True, 0, {"fr": "souffre d'insomnies à cause du stress", "en": "suffers from insomnia because of stress"},
     {"fr": ["encore réveillé à 4h du matin", "j'ai essayé la tisane dont on parlait"], "en": ["awake at 4am again", "tried the herbal tea we talked about"]}),
    ("work", 3, False, 20, {"fr": "organise le mariage de {name} en tant que témoin", "en": "is organising {name}'s wedding as best friend"},
     {"fr": ["le traiteur a augmenté ses prix", "j'ai écrit mon discours"], "en": ["the caterer raised prices", "I wrote my speech"]}),
    ("ambition", 4, False, 90, {"fr": "veut courir le marathon de {city}", "en": "wants to run the {city} marathon"},
     {"fr": ["j'ai couru 15 km ce matin", "mes genoux me font mal après l'entraînement"], "en": ["ran 15k this morning", "my knees hurt after training"]}),
    ("family", 4, False, 0, {"fr": "{rel} a des difficultés à l'école", "en": "{rel} is struggling at school"},
     {"fr": ["le bulletin de {rel2} est tombé", "rendez-vous avec la maîtresse demain"], "en": ["{rel2}'s report card came in", "meeting the teacher tomorrow"]}),
]
NOISE = [
    ("experience", 1, {"fr": "a regardé un film de science-fiction ce week-end", "en": "watched a sci-fi film at the weekend"}),
    ("experience", 1, {"fr": "a mangé dans un nouveau restaurant à {city}", "en": "tried a new restaurant in {city}"}),
    ("experience", 2, {"fr": "a rangé son garage", "en": "tidied the garage"}),
    ("interest", 2, {"fr": "aime le café très serré", "en": "likes very strong coffee"}),
    ("experience", 1, {"fr": "a eu une panne d'internet", "en": "had an internet outage"}),
    ("experience", 2, {"fr": "a acheté de nouvelles baskets", "en": "bought new trainers"}),
    ("experience", 1, {"fr": "a vu un match de foot avec {name}", "en": "watched a football match with {name}"}),
    ("experience", 2, {"fr": "a fait un gâteau pour {name}", "en": "baked a cake for {name}"}),
]


def instance(rng, lang, k):
    """one significant situation (k indexes ARCH) with distinct slots -> dict"""
    kind, imp, sens, ed, S, C = ARCH[k % len(ARCH)]
    r, r2 = rng.choice(REL[lang])
    f = dict(rel=r, rel2=r2, name=rng.choice(NAMES), city=rng.choice(CITIES), job=rng.choice(JOBS[lang]),
             thing=rng.choice(THINGS[lang]))
    return {"kind": kind, "importance": imp, "sensitive": sens, "expect_d": ed, "what": S[lang].format(**f),
            "cues": [c.format(**f) for c in C[lang]], "arch": k % len(ARCH)}


def noise(rng, lang):
    kind, imp, S = rng.choice(NOISE)
    return {"kind": kind, "importance": imp, "sensitive": False, "expect_d": 0,
            "what": S[lang].format(name=rng.choice(NAMES), city=rng.choice(CITIES)), "cues": [], "arch": -1}


def timeline(seed, lang, n_total, span_d, sig_share=0.35):
    """n_total situations over span_d days for ONE person, oldest first: [(day, item)]"""
    rng = random.Random(seed)
    out = []
    for i in range(n_total):
        it = instance(rng, lang, rng.randrange(len(ARCH))) if rng.random() < sig_share else noise(rng, lang)
        out.append((rng.uniform(0, span_d), it))
    out.sort(key=lambda p: p[0])
    return out
