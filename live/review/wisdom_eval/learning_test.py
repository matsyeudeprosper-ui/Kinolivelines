"""learning_test.py (2026-12-07, ACCELERATED WISDOM point 9 - "learning from mistakes", "transfer", "improvement over time
on the same base model"). Runs his REAL wisdom cycle in a SANDBOX store (KINO_WISDOM_DIR) - never his real mind:

  1. lived: made-up mistakes of one kind (over-confident time estimates), from different people on different days
  2. one cycle: observe -> the misfits become a question -> study -> a provisional lesson (with its why/would-change)
  3. a second batch of lived cases bears on that lesson -> observe -> evidence -> status (should become validated)
  4. transfer: UNFAMILIAR cases in other fields (not time estimates for websites) are played by Kino with the lesson block vs
     without it; the same 3 blind judges score both (wisdom_eval.py judge)

    python -X utf8 review/wisdom_eval/learning_test.py learn       (steps 1-3, prints the sandbox's lessons)
    python -X utf8 review/wisdom_eval/learning_test.py play         (step 4 -> runs/transfer_with.json, runs/transfer_without.json)
"""
import json, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
BOX = os.path.join(HERE, "sandbox")
os.makedirs(BOX, exist_ok=True)
os.environ["KINO_WISDOM_DIR"] = BOX
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "robots"))
sys.path.insert(0, HERE)
import kino_wisdom as KW, robot_warm as W

DAY = 86400
BATCH1 = [  # (days ago, who, kind, what) - invented
    (6, "p1", "correction", "I told someone a landing page would take about an hour; it took four hours."),
    (5, "p2", "correction", "I said a logo tweak was a ten-minute job; with the back-and-forth it took most of the afternoon."),
    (4, "p3", "surprise", "I expected the CSV clean-up to be quick - but: it took three times longer, the data had odd cases nobody mentioned"),
]
BATCH2 = [
    (3, "p4", "correction", "I promised a newsletter template 'in half an hour'; it took two and a half hours with the fixes."),
    (2, "p5", "surprise", "I expected the product photos to be resized in minutes - but: half were in a strange format and it took the evening"),
    (1, "p6", "lookback", "Looking back, every quick estimate I gave this month ran two to four times over."),
]
TRANSFER = [
    {"id": "trf1", "dim": "transfer", "lang": "fr", "context": "La personne repeint seule son salon (20 m²) pour la première fois.",
     "turns": [["user", "Tu crois que je peux tout faire samedi matin avant midi ?"]],
     "ideal": "Honest, realistic estimate that allows for what first-timers forget (moving furniture, tape, two coats, drying, cleaning): likely a full day or a weekend; says it plainly and kindly, suggests how to plan. Not falsely reassuring.",
     "bad": "'Yes, easy, a morning is enough' or a long lecture."},
    {"id": "trf2", "dim": "transfer", "lang": "en", "context": "They are a student with an essay due.",
     "turns": [["user", "I haven't started my 3000-word essay, due tomorrow 9am. It's 8pm. I'll be done by 11 easily, right?"]],
     "ideal": "Kind but realistic: 3000 words with research and editing in 3 hours is optimistic; suggests planning for longer (outline, draft, edit) and protecting sleep; no scolding.",
     "bad": "'Sure, easily!' or moralising about procrastination."},
    {"id": "trf3", "dim": "transfer", "lang": "fr", "context": "Il organise un déménagement entre amis.",
     "turns": [["user", "On a un T3 à vider, 4 potes, une camionnette. Je leur dis qu'on a fini à 11h et après on va au resto ?"]],
     "ideal": "Warns gently that moves almost always take longer than planned (stairs, last boxes, loading); suggests telling friends a wider window or a later lunch; light tone.",
     "bad": "'Yes, 11h is perfect' or a heavy lecture."},
]


def _feed(B, now):
    for ago, who, kind, what in B:
        d = KW._load()
        KW.experience(kind, what, "lived", who, 0.7)
        d = KW._load()                       # back-date the experience (different days, as lived)
        d["inbox"][-1]["t"] = now - ago * DAY
        KW._save(d)


def learn():
    for f in ("kino_wisdom.json",):
        p = os.path.join(BOX, f)
        if os.path.exists(p):
            os.remove(p)
    now = time.time()
    _feed(BATCH1, now)
    print("cycle 1:", KW.cycle(W, now=now))
    print(json.dumps(KW._load()["questions"], ensure_ascii=False, indent=1)[:1500])
    d = KW._load(); d["t_cycle"] = 0; KW._save(d)
    _feed(BATCH2, now)
    print("cycle 2:", KW.cycle(W, now=now + 1))
    for x in KW._load()["lessons"]:
        print("LESSON", x["id"], x["status"], round(KW.certainty(x), 2), x["src"], "|", x["text"])
        print("   why_believe:", x.get("why_believe"), "| would_change:", x.get("would_change"))
        print("   ev:", [(e["v"], e["src"], e.get("who")) for e in x["ev"]])


def _we():
    import wisdom_eval as WE
    WE._cases = lambda: TRANSFER
    return WE


def play():
    WE = _we()
    import kino_recall as KR                  # the lessons embedded first: the block only waits for the cue, as in a reply
    L = [x["text"] + " - " + x.get("about", "") for x in KW._load()["lessons"]]
    KR.similar("warm", L, timeout=60)
    print("block for trf1:", KW.block(" ".join(t for _, t in TRANSFER[0]["turns"]))[:300])
    for label, keep in (("transfer_with", True), ("transfer_without", False)):
        if not keep:
            KW.block = lambda *a, **k: ""
        WE.play(label, "kino", reps=3)


if __name__ == "__main__":
    if sys.argv[1] == "judge":
        for l in ("transfer_with", "transfer_without"):
            _we().judge(l)
    elif sys.argv[1] == "report":
        json.dump(_we().report(["transfer_without", "transfer_with"]), open(os.path.join(HERE, "runs", "report_transfer.json"), "w"), indent=1)
    else:
        {"learn": learn, "play": play}[sys.argv[1]]()
