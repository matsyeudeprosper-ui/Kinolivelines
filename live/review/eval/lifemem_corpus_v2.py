"""2026-12-09 corpus v2 for durable life memory retrieval (owner review point 1 + 6). Synthetic only - no real member.

Why a v2: the v1 corpus (lifemem_corpus.py) drew ~35 near-identical copies of each of 20 situation shapes at 2,000 items
(only a city differed), with developments that carried no content ("spoke of it again") and cues that often named nothing.
Part of its 29% top-5 was a corpus artifact. v2 is closer to a life:
  - ~45 situation shapes over many fields (family, health, work, study, debate, science, code, money, home, creative, friends,
    hobbies) with typed slots (people, places, subjects), so repeats differ the way real repeats differ;
  - every situation has a lifecycle (start, content-bearing developments, often an end) on a 3-year timeline;
  - causal chains: some shapes lead to others with the same people (mother's heart -> moving closer -> selling the flat);
  - the reading's output is simulated as the real reading gives it: what / title / nature / people (role + first name);
  - noise: small things a reading might over-capture, 30% of items;
  - probes: a cue = the NEXT development the member brings (not stored yet), three forms: names the person, names nothing
    (oblique), or about the field/subject; each probe knows its gold situation and its chain.
Seeds: tune on 100 only; report on held-out seeds (200+).
"""
import random

D = 86400.0
ROLES = ["mother", "father", "sister", "brother", "son", "daughter", "wife", "husband", "partner", "best friend", "boss",
         "colleague", "neighbour", "grandmother", "grandfather", "uncle", "aunt", "cousin", "flatmate", "teacher"]
NAMES = ["Marie", "Paul", "Aisha", "Kofi", "Lucia", "Tom", "Ines", "Yann", "Fatou", "Diego", "Mei", "Omar", "Sara", "Jonas",
         "Amara", "Leo", "Nadia", "Hugo", "Chloe", "Samir", "Elena", "Malik", "Rosa", "Theo", "Zara", "Ivan", "Lina", "Kwame"]
CITIES = ["Lyon", "Dakar", "Montreal", "Brussels", "Kinshasa", "Lisbon", "Abidjan", "Geneva", "Marseille", "Douala", "Nantes",
          "Casablanca", "Toulouse", "Bamako", "Quebec", "Lille"]
SUBJECTS = ["organic chemistry", "linear algebra", "French literature", "macroeconomics", "anatomy", "statistics",
            "medieval history", "thermodynamics", "contract law", "genetics", "Spanish", "machine learning"]
DEBATES = ["free will", "universal basic income", "nuclear energy", "whether AI can be conscious", "the death penalty",
           "veganism", "remote work", "space colonisation", "school uniforms", "cryptocurrency"]
APPS = ["an inventory app", "a booking website", "a budgeting tool", "a chess engine", "a recipe app", "a delivery tracker"]
INSTR = ["piano", "guitar", "violin", "drums", "saxophone"]
SPORTS = ["a marathon", "a half-marathon", "a cycling race", "a boxing match", "a swimming competition"]

# shape: (key, domain, importance, what, title, people slot or None, developments, cues by form, chain next shapes)
#   developments: ordered content; a probe uses development k as the NEW news (cue) after k earlier ones are stored
#   cue forms: "named" uses {who} (my <role> / <name>), "oblique" names nothing, "field" names the subject
S = [
 ("heart", "health", 5, "{rel} has heart problems and is being examined", "{Rel}'s heart", "rel",
  ["the cardiologist found a narrowed artery", "{rel} is booked for a stent operation", "the stent operation went well",
   "{rel} started cardiac rehab"],
  {"named": ["{who} called, the cardiologist wants another test", "{who} is scared of the operation",
             "{who} is home from the hospital"], "oblique": ["the stent went in fine", "rehab started this morning"]},
  ["move_closer"]),
 ("move_closer", "home", 4, "is thinking of moving to {city} to be closer to {rel}", "Moving near {rel}", "rel",
  ["found a flat in {city}", "gave notice on the current flat", "the move to {city} is done"],
  {"named": ["visited flats near {who} today", "{who} is happy we're moving closer"],
   "oblique": ["signed the lease in {city}", "boxes everywhere, moving on Saturday"]}, ["sell_flat"]),
 ("sell_flat", "money", 4, "is selling their flat in {city}", "Selling the flat", None,
  ["an agent valued the flat", "first visits happened", "received an offer below the asking price", "the sale is signed"],
  {"named": [], "oblique": ["three couples visited the flat today", "we got an offer, a bit low",
                            "the notary appointment is set"]}, []),
 ("pregnancy", "family", 5, "their {rel} is expecting a baby", "{Rel}'s baby", "rel",
  ["the first scan went well", "it's a girl", "bought the pram", "the baby was born"],
  {"named": ["{who} had the second scan", "{who} chose a name"], "oblique": ["we bought the pram", "the cot is assembled"]},
  []),
 ("job_search", "work", 4, "is looking for work as a {job}", "Job search", None,
  ["sent applications to five places", "got a first interview", "second interview went well", "got the job offer"],
  {"named": [], "oblique": ["sent out more CVs last night", "I have an interview on Thursday",
                            "they called me back for a second round"]}, ["new_job"]),
 ("new_job", "work", 4, "started a new job as a {job} with a demanding {rel}", "New job", "rel",
  ["the first week was exhausting", "{rel} gave harsh feedback", "passed the trial period"],
  {"named": ["{who} criticised my report in front of everyone", "{who} finally said I did well"],
   "oblique": ["trial period is over, I'm confirmed"]}, []),
 ("exam_study", "study", 4, "is preparing an exam in {subject}", "{Subject} exam", None,
  ["finished the first chapters", "failed a practice test", "understood the hardest chapter", "passed the exam"],
  {"named": [], "field": ["I redid the {subject} practice test", "the {subject} exam is next week",
                          "finally got the hard part of {subject}"], "oblique": ["I passed!"]}, []),
 ("thesis", "study", 5, "is writing a thesis on {subject} with a strict supervisor {name}", "Thesis", "name",
  ["the outline was accepted", "{name} rejected chapter two", "the data analysis is done", "defended the thesis"],
  {"named": ["{name} sent back my chapter with comments everywhere", "meeting with {name} tomorrow"],
   "field": ["the {subject} analysis finally ran"]}, []),
 ("debate", "debate", 3, "has an ongoing debate with Kino about {debate}", "Debate: {debate}", None,
  ["they argued the opposite side", "read a study that challenged their view", "changed their mind partly"],
  {"named": [], "field": ["I read more about {debate}", "still thinking about our {debate} argument"]}, []),
 ("science", "science", 3, "is running a home experiment on plant growth under coloured light", "Plant light experiment", None,
  ["the blue light plants grow faster", "mould ruined one tray", "repeated the experiment with controls"],
  {"named": [], "field": ["measured the plants under the red lamp", "the control tray is finally clean"],
   "oblique": ["the seedlings doubled in a week"]}, []),
 ("code", "code", 3, "is building {app} on their own", "Building {app}", None,
  ["moved the database from Firebase to Postgres", "the login is working", "first users tried it", "launched it"],
  {"named": [], "field": ["the migration of {app} broke the tables", "first user feedback on {app}"],
   "oblique": ["the deploy finally passed"]}, []),
 ("debt", "money", 4, "has debts that worry them", "Debts", None,
  ["called the bank to spread the payments", "a payment plan was agreed", "paid off the first credit"],
  {"named": [], "oblique": ["talked to the bank about a loan", "the bank accepted the plan", "one credit fully paid"]}, []),
 ("salon", "work", 4, "wants to open a hair salon in {city}", "Opening a salon", None,
  ["wrote the business plan", "visited a shop to rent", "got a bank loan", "the salon opened"],
  {"named": [], "oblique": ["the bank said yes for the loan", "painted the walls of the shop"],
   "field": ["first clients in the salon"]}, []),
 ("wedding", "friends", 4, "is organising the wedding of their {rel} {name}", "{Name}'s wedding", "rel",
  ["booked the venue", "wrote the speech", "the wedding happened"],
  {"named": ["{who} changed the date again", "{who} loved the venue"], "oblique": ["I wrote my speech"]}, []),
 ("breakup", "relationship", 5, "went through a breakup with {name}", "Breakup with {name}", "name",
  ["moved out", "{name} wanted to talk again", "feels better and is dating again"],
  {"named": ["{name} texted me last night", "saw {name} at a party"], "oblique": ["I deleted all the photos"]}, []),
 ("conflict", "relationship", 3, "is in conflict with their {rel} about money", "Conflict with {rel}", "rel",
  ["they argued at dinner", "they made peace"], {"named": ["{who} and I argued again", "{who} apologised"]}, []),
 ("novel", "creative", 3, "is writing a novel about growing up in {city}", "Novel", None,
  ["finished the first chapter", "an editor read a sample", "finished the first draft"],
  {"named": [], "oblique": ["I wrote three pages yesterday", "the editor answered"], "field": ["the {city} chapter is done"]},
  []),
 ("instrument", "hobby", 2, "is learning the {instr}", "Learning {instr}", None,
  ["can play a first piece", "joined a band", "played a first concert"],
  {"named": [], "field": ["practised {instr} two hours", "the band wants me on {instr} for the gig"]}, []),
 ("race", "hobby", 3, "is training for {sport}", "Training for {sport}", None,
  ["ran 20 km for the first time", "hurt their knee", "finished the race"],
  {"named": [], "oblique": ["knee is better, back to training", "did my longest run"], "field": ["registered for {sport}"]},
  []),
 ("dementia", "health", 5, "their {rel} shows signs of memory loss", "{Rel}'s memory", "rel",
  ["the neurologist confirmed early dementia", "{rel} moved into a care home", "{rel} did not recognise them"],
  {"named": ["{who} forgot my name today", "visited {who} at the care home"], "oblique": ["the diagnosis came back"]}, []),
 ("visa", "admin", 4, "is applying for a visa to work in {city}", "Visa for {city}", None,
  ["submitted the file", "the embassy asked for more documents", "the visa was granted"],
  {"named": [], "oblique": ["the embassy wants another paper", "got the visa stamp!"]}, []),
 ("adoption", "family", 5, "is adopting a dog from a shelter", "Adopting a dog", None,
  ["met the dog", "brought the dog home", "the dog is settling in"],
  {"named": [], "oblique": ["he chewed my shoes", "first night at home with him"]}, []),
 ("burnout", "health", 5, "is close to burnout at work", "Burnout", None,
  ["took sick leave", "started therapy", "went back part-time"],
  {"named": [], "oblique": ["the doctor signed me off", "first therapy session today"]}, []),
 ("renovation", "home", 3, "is renovating their house with their {rel}", "Renovating with {rel}", "rel",
  ["knocked down the wall", "the plumber found a leak", "finished the kitchen"],
  {"named": ["{who} and I finished painting the kitchen"], "oblique": ["the plumber came back for the leak"]}, []),
 ("language", "study", 3, "is learning {subject} for a move abroad", "Learning {subject}", None,
  ["passed level A2", "had a first conversation with a native speaker"],
  {"named": [], "field": ["had a call fully in {subject}", "the {subject} level test is soon"]}, []),
 ("surgery_self", "health", 5, "needs knee surgery", "Knee surgery", None,
  ["the surgery date is set", "the surgery went well", "physio started"],
  {"named": [], "oblique": ["walking with crutches now", "the surgeon is happy with the scan"]}, []),
 ("custody", "family", 5, "is in a custody dispute over their {rel}", "Custody", "rel",
  ["the lawyer filed the case", "the first hearing happened", "the judge decided shared custody"],
  {"named": ["{who} asked to stay with me more"], "oblique": ["the hearing is on Monday", "the judge decided"]}, []),
 ("startup_fund", "work", 4, "is raising money for their startup with co-founder {name}", "Startup funding", "name",
  ["pitched to three investors", "{name} wants to give up", "closed the seed round"],
  {"named": ["{name} and I disagree on the valuation"], "oblique": ["the investor said yes"]}, []),
 ("faith", "inner", 3, "is questioning their faith", "Questioning faith", None,
  ["talked with a priest", "read about other beliefs"],
  {"named": [], "oblique": ["went back to church after a year"]}, []),
 ("friend_ill", "friends", 5, "their {rel} {name} has cancer", "{Name}'s cancer", "rel",
  ["{name} started chemotherapy", "{name} lost their hair", "{name} is in remission"],
  {"named": ["visited {who} at the hospital", "{who} finished the chemo"], "oblique": ["the scan is clear"]}, []),
 ("car", "money", 2, "is buying a used car", "Buying a car", None,
  ["test drove a car", "the mechanic found a problem", "bought the car"],
  {"named": [], "oblique": ["the mechanic said the gearbox is bad", "picked up the car"]}, []),
 ("volunteer", "community", 3, "volunteers at a food bank in {city}", "Food bank", None,
  ["became team leader", "organised a collection"], {"named": [], "oblique": ["we collected 300 kilos"]}, []),
 ("garden", "hobby", 2, "is growing vegetables on the balcony", "Balcony garden", None,
  ["first tomatoes", "pests ate the lettuce"], {"named": [], "oblique": ["the tomatoes turned red"]}, []),
 ("loneliness", "inner", 4, "feels lonely since moving to {city}", "Loneliness in {city}", None,
  ["joined a club", "made a first friend"], {"named": [], "oblique": ["went to the meetup alone"]}, []),
 ("promotion", "work", 3, "hopes for a promotion to team lead", "Promotion", None,
  ["asked their manager", "the promotion was given to someone else", "got the promotion next round"],
  {"named": [], "oblique": ["they gave the post to someone else"]}, []),
 ("sibling_rivalry", "family", 3, "feels compared to their {rel} {name}", "{Name} and comparisons", "rel",
  ["{name} got a big award", "they talked it out"], {"named": ["{who} won another prize", "{who} called to talk"]}, []),
 ("twins_school", "family", 3, "their {rel} struggles at school", "{Rel}'s school", "rel",
  ["met the teacher", "found a tutor", "grades went up"], {"named": ["{who} got a better mark in maths"]}, []),
 ("insomnia", "health", 3, "has trouble sleeping", "Sleep", None,
  ["stopped screens at night", "saw a sleep doctor"], {"named": [], "oblique": ["slept 8 hours straight"]}, []),
 ("investment", "money", 3, "is learning to invest in index funds", "Investing", None,
  ["opened a brokerage account", "the market dropped and they panicked", "kept investing monthly"],
  {"named": [], "oblique": ["the market fell 10% this week"]}, []),
 ("pet_ill", "family", 4, "their old cat is sick", "The cat", None,
  ["the vet found kidney failure", "the cat died"], {"named": [], "oblique": ["the vet called with the blood results"]}, []),
 ("research", "science", 4, "is researching {subject} for a paper with {name}", "{Subject} paper", "name",
  ["found a contradiction in the data", "{name} disagrees with the hypothesis", "the paper was submitted"],
  {"named": ["{name} thinks our hypothesis is wrong"], "field": ["new {subject} results contradict the model"]}, []),
 ("learning_ml", "study", 3, "is teaching themself machine learning", "Machine learning", None,
  ["trained a first model", "understood backpropagation"], {"named": [], "field": ["my neural network finally converged"]},
  []),
 ("photo", "creative", 2, "is preparing a photo exhibition", "Photo exhibition", None,
  ["chose the photos", "the exhibition opened"], {"named": [], "oblique": ["printed the big formats"]}, []),
 ("parent_divorce", "family", 4, "their {rel} and their other parent are divorcing", "Parents' divorce", "rel",
  ["{rel} moved out", "the divorce is final"], {"named": ["{who} found a new flat"]}, []),
]
JOBS = ["teacher", "nurse", "developer", "accountant", "sales assistant", "electrician", "designer", "chef"]
NOISE = ["bought new trainers", "tidied the garage", "watched a football match", "had an internet outage", "tried a new cafe",
         "the bus was late", "made pancakes", "lost their umbrella", "the neighbour's dog barked all night", "repainted a chair",
         "saw a funny video", "cleaned the fridge", "had a cold for two days", "rearranged the living room", "missed the train",
         "ordered pizza", "fixed a squeaky door", "tried yoga once", "the printer broke", "found an old photo album"]
SHAPES = {x[0]: x for x in S}


def _fill(rng):
    return {"rel": rng.choice(ROLES), "name": rng.choice(NAMES), "city": rng.choice(CITIES), "subject": rng.choice(SUBJECTS),
            "debate": rng.choice(DEBATES), "app": rng.choice(APPS), "instr": rng.choice(INSTR), "sport": rng.choice(SPORTS),
            "job": rng.choice(JOBS)}


def _fmt(t, f):
    g = dict(f, Rel=f["rel"].capitalize(), Name=f["name"], Subject=f["subject"].capitalize(), who=f.get("who", ""))
    return t.format(**g)


def life(seed, n, years=3.0, noise_share=0.3):
    """-> (situations, probes). A situation: {i, shape, t0, what, title, nature, people, imp, devs [(t, text)], end_t,
    chain [indexes], noise}. A probe: {gold, chain, t, cue, form, cue_people, k} - the cue is development k (not stored)
    brought at time t, or a named/oblique/field cue line."""
    rng = random.Random(seed)
    T0 = 0.0
    span = years * 365 * D
    sits = []
    while len(sits) < n:
        t0 = T0 + rng.random() * span
        if rng.random() < noise_share:
            sits.append({"i": len(sits), "shape": "noise", "t0": t0, "what": rng.choice(NOISE), "title": "", "nature": "",
                         "people": [], "imp": 1, "devs": [], "end_t": t0, "chain": [], "noise": True})
            continue
        key = rng.choice(S)[0]
        f = _fill(rng)
        _add(rng, sits, key, f, t0, span, n)
    sits = sits[:n]
    sits.sort(key=lambda x: x["t0"])
    remap = {x["i"]: k for k, x in enumerate(sits)}
    for k, x in enumerate(sits):
        x["i"] = k
        x["chain"] = [remap[c] for c in x["chain"] if c in remap]
    return sits


def _add(rng, sits, key, f, t0, span, n, parent=None):
    sh = SHAPES[key]
    _, dom, imp, what, title, pslot, devs, cues, nxt = sh
    ppl = []
    if pslot == "rel":
        ppl = ["%s:%s" % (f["rel"], f["name"])] if "{name}" in what or "{Name}" in title else [f["rel"]]
    elif pslot == "name":
        ppl = [f["name"]]
    life_d = rng.uniform(20, 200)
    k_devs = len(devs)
    D_ = [(t0 + life_d * (j + 1) / (k_devs + 1) * D, _fmt(d, f)) for j, d in enumerate(devs)]
    x = {"i": len(sits), "shape": key, "t0": t0, "what": _fmt(what, f), "title": _fmt(title, f), "nature": dom,
         "people": ppl, "imp": imp, "devs": D_, "end_t": t0 + life_d * D, "chain": [], "noise": False, "f": f, "cues": cues}
    sits.append(x)
    if parent is not None:
        x["chain"].append(parent["i"])
        parent["chain"].append(x["i"])
    for nk in nxt:
        if len(sits) < n and rng.random() < 0.6:
            _add(rng, sits, nk, f, x["t0"] + rng.uniform(0.3, 0.8) * life_d * D, span, n, parent=x)


def probes(sits, seed, m=100, now=None):
    """m probes at time now (the end of the life): 60% about a situation still going (started <= 200 days ago), 40% about an
    older one; the cue form drawn among those the shape has. Each gold has at least one development to bring."""
    rng = random.Random(seed + 7)
    now = now if now is not None else max(x["t0"] for x in sits) + D
    cand_recent = [x for x in sits if not x["noise"] and now - x["t0"] <= 200 * D]
    cand_old = [x for x in sits if not x["noise"] and now - x["t0"] > 200 * D]
    out = []
    for j in range(m):
        pool = cand_recent if (rng.random() < 0.6 and cand_recent) else cand_old or cand_recent
        x = rng.choice(pool)
        forms = [k for k, v in x["cues"].items() if v]
        form = rng.choice(forms)
        f = dict(x["f"])
        f["who"] = rng.choice(["my " + f["rel"], f["name"]]) if x["people"] and ":" in x["people"][0] else \
            ("my " + f["rel"] if x["shape"] and SHAPES[x["shape"]][5] == "rel" else f["name"])
        cue = _fmt(rng.choice(x["cues"][form]), f)
        named = form == "named"
        cp = []
        if named:
            cp = [f["rel"]] if f["who"].startswith("my ") else [f["name"]]
        # what is stored at probe time: developments that happened before now (all of them for an old situation)
        out.append({"gold": x["i"], "chain": list(x["chain"]), "cue": cue, "form": form, "cue_people": cp,
                    "age_d": (now - x["t0"]) / D, "recent": now - x["t0"] <= 200 * D})
    return out, now
