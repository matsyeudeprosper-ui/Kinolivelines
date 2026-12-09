"""test_doc_job.py - 2026-12-09 (owner review point 6, "Kino s'en occupe"): document jobs (kino_docjob) offline.
No real model, no web, no chat, no PDF engine: stub ASK / SEARCH / SEND / CHAT / MAKE, synthetic members, a temp store,
a temp files folder, its own lock.
Checks: two versions asked -> two complete documents in ONE delivery; missing info -> ONE consolidated question, asked once;
the independent check catches a missing required element (redraft) and a missing version (structure, whatever the checker
says); a correction after delivery -> ONE consolidated message aware the document may already be used; his own follow-ups
are folded into the job; isolation between chats; nothing live is written.
Owner fixes 2026-12-09: (1) the state ladder draft -> partially_verified -> complete -> delivered, essential gaps and the
legal / administrative / financial rule; (2) every file made and verified BEFORE the one message, retry once, honest
failure; (3) a crash at every step resumes without redoing finished steps, posting twice or making duplicate files."""
import os, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(os.path.dirname(HERE))
ROB = os.path.join(LIVE, "robots")
sys.path.insert(0, ROB)
LIVE_STORE = os.path.join(ROB, "kino_docjobs.json")
live_before = os.path.getmtime(LIVE_STORE) if os.path.exists(LIVE_STORE) else None

import kino_docjob as D
D._TEST_ON = True                                   # the switch is off in live config; the test runs the module

tmp = tempfile.mkdtemp()
D.STORE = os.path.join(tmp, "docjobs.json")
D.LOG = os.path.join(tmp, "docjob.log")
D.FILES_DIR = os.path.join(tmp, "files")
D.LOCK = threading.RLock()


class Crash(BaseException):
    """a process dying mid-step (BaseException: no 'except Exception' in the module swallows it)"""


CRASH = "CRASH"
CHATS, SENT, CALLS, Q, EVENTS, MADE = {}, [], [], {}, [], []
MK = {"fail": set(), "crash": set(), "empty": set(), "flaky": set()}   # file title -> behaviour
POST = {"crash_after": False, "fail": False}
D.CHAT = lambda cid: CHATS.get(cid, {})


def send(cid, text, files, key):
    EVENTS.append(("post", key))
    all_ok = all(os.path.isfile(os.path.join(D.FILES_DIR, f["file"])) and os.path.getsize(os.path.join(D.FILES_DIR, f["file"])) > 0
                 for f in files)
    if POST["fail"]:
        return False
    SENT.append((cid, text, list(files), key, all_ok))
    c = CHATS.setdefault(cid, {"msgs": []})        # the server writes the message with its key (what _posted reads back)
    c.setdefault("msgs", []).append({"role": "ai", "text": text, "t": time.time(), "docjob_key": key})
    if POST["crash_after"]:
        POST["crash_after"] = False
        raise Crash()
    return True


def make(f, path, lang):
    t = f["title"]
    EVENTS.append(("make", t))
    MADE.append(os.path.basename(path))
    if t in MK["crash"]:
        MK["crash"].discard(t)
        raise Crash()
    if t in MK["flaky"]:
        MK["flaky"].discard(t)
        raise RuntimeError("edge hiccup")
    if t in MK["fail"]:
        raise RuntimeError("edge down")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("" if t in MK["empty"] else f["text"])


D.SEND = send
D.MAKE = make
D.SEARCH = lambda q: [{"url": "https://official.example/form", "title": "Official form", "text": "The statement must be "
                       "handwritten, dated, signed, with a copy of an ID and the mention that it is made for a court."}]


def ask(role, system, user):
    CALLS.append((role, user))
    r = Q.get(role)
    if isinstance(r, list):
        r = r.pop(0) if r else None
        if r == CRASH:
            raise Crash()
        return r
    return r(user) if callable(r) else r


D.ASK = ask
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
    print(("  ok    " if cond else "  FAIL  ") + name)


def chat(cid, *lines):
    t = time.time() - 600
    CHATS[cid] = {"msgs": [{"role": r, "text": x, "t": t + i} for i, (r, x) in enumerate(lines)]}


def reset():
    SENT.clear()
    CALLS.clear()
    Q.clear()
    EVENTS.clear()
    MADE.clear()
    for v in MK.values():
        v.clear()
    POST.update(crash_after=False, fail=False)


def calls(role):
    return [u for r, u in CALLS if r == role]


def ftext(f):
    return open(os.path.join(D.FILES_DIR, f["file"]), encoding="utf-8").read()


def restart():
    """a new process: nothing runs any more in memory"""
    with D._RUN_LK:
        D._RUN.clear()


def run_crash(fn):
    try:
        fn()
        return False
    except Crash:
        return True


BRIEF2 = {"title": "Witness statement", "doc_type": "attestation", "purpose": "support a friend's file", "recipient": "an office",
          "language": "en", "variants": [{"name": "free letter"}, {"name": "official form"}],
          "requirements": [{"text": "witness identity", "from": "law"}, {"text": "court-use and penalty mention", "from": "law"}],
          "facts": ["met three months ago"], "missing": [{"what": "birth date", "blocking": False, "placeholder": "[birth date]"}],
          "question": "", "research": ["official witness statement form"], "format": "both", "file_kind": "lettre"}
LETTER = "I, [name], born [birth date], state I have known Ms Example for three months. Made for court use; I know a false statement is punished."
FORM = "Box 1 identity: [name], [birth date]. Box 2 link: friend. Box 3 facts: known for three months. Court-use and penalty mention printed."
DRAFT2 = {"docs": [{"variant": "free letter", "title": "Statement - letter", "text": LETTER},
                   {"variant": "official form", "title": "Statement - form", "text": FORM}],
          "intro": "INTRO-SECRET here are both versions.", "verified": ["handwritten and signed (https://official.example/form)"],
          "to_check": ["whether the office wants the official form"], "fill_in": ["[birth date]"],
          "labels": {"verified": "Verified", "to_check": "To check", "fill_in": "To fill in"}}
COMPLETE2 = {"docs": [{"variant": "free letter", "complete": True, "missing": [], "unverified": []},
                      {"variant": "official form", "complete": True, "missing": [], "unverified": []}]}
RESEARCH = {"rules": [{"text": "handwritten, dated, signed", "url": "https://official.example/form", "official": True},
                      {"text": "invented rule", "url": "https://not-read.example", "official": False}], "uncertain": ["office practice"]}
OK1 = {"docs": [{"variant": "letter", "complete": True, "missing": [], "unverified": []}]}
NOTE = {"intro": "NOTE-DRAFT this is only a draft, the court mention is still missing.", "draft_word": "DRAFTWORD"}

# 1 ---- two versions asked -> two complete documents, one delivery, independent check
reset()
chat("m1_c1", ("user", "Please write a witness statement for my friend, both the free letter and the official form."))
Q.update(brief=[dict(BRIEF2)], research=[RESEARCH], draft=[DRAFT2], check=[COMPLETE2])
r = D.start("m1", "m1_c1", "witness statement, two versions", "en", sync=True)
check("delivered in one go", r.get("status") == "delivered" and len(SENT) == 1)
cid_, text, files, key1, files_ok = SENT[0]
check("two files, one per version, each the full text", len(files) == 2 and ftext(files[0]) == LETTER and ftext(files[1]) == FORM
      and all(f["kind"] == "lettre" for f in files))
check("both complete documents are in the chat text too", LETTER in text and FORM in text)
check("the note separates verified, to check, to fill in", "Verified" in text and "To check" in text and "To fill in" in text
      and "official.example" in text and "[birth date]" in text)
check("a rule whose page was never read is dropped", "invented rule" not in str(D.get(r["jid"]).get("research")))
check("research asked an authoritative source", calls("research") and "official.example" in calls("research")[0])
ck = calls("check")
check("the check is a separate call that never sees the writer's own words", len(ck) == 1 and LETTER in ck[0] and "INTRO-SECRET" not in ck[0]
      and "free letter" in ck[0] and "official form" in ck[0])
J1 = r["jid"]
check("complete -> delivered, the version records its state and delivery key", D.get(J1)["versions"][-1]["state"] == "complete"
      and D.get(J1).get("delivered_t") and key1 == J1 + ".v1" and D.get(J1)["step"] == "done" and not D.get(J1).get("pending"))

# 2 ---- missing info -> ONE consolidated question, asked once; follow-ups meanwhile stay silent
reset()
chat("m2_c1", ("user", "Can you write a letter to support my neighbour?"))
B = dict(BRIEF2, variants=[{"name": "letter"}], missing=[{"what": "neighbour's name", "blocking": True}, {"what": "what you saw", "blocking": True},
                                                          {"what": "birth date", "blocking": False, "placeholder": "[birth date]"}],
         question="What is your neighbour's name, and what have you seen them do?", research=[])
Q.update(brief=[dict(B), dict(B)], draft=[{"docs": [{"variant": "letter", "title": "Letter", "text": LETTER}], "intro": "Here it is."}],
         check=[OK1], absorb=[{"about_job": True, "new_info": False}])
r = D.start("m2", "m2_c1", "support letter", "en", sync=True)
check("one question, nothing else sent", r.get("status") == "asked" and len(SENT) == 1 and SENT[0][2] == []
      and SENT[0][1] == B["question"] and D.get(r["jid"])["status"] == "asked")
check("the question gathers every blocking item at once", "name" in SENT[0][1] and "seen" in SENT[0][1])
check("his promise reminder about it is held, not sent", D.absorb("m2_c1", "YOUR PROMISE - 10 minutes ago you told them...") is True
      and len(SENT) == 1)
check("no answer yet -> nothing moves", D.on_member_turn("m2_c1", sync=True) is None and len(SENT) == 1)
check("a job waiting for their answer is not resumed", D.resume() == [] and len(SENT) == 1)
asked_t = D.get(r["jid"])["asked_t"]
CHATS["m2_c1"]["msgs"].append({"role": "user", "text": "Her name is Ms Sample; she helps at the food bank.", "t": time.time() + 5})
r2 = D.on_member_turn("m2_c1", sync=True)
check("their answer -> the document, never a second question", r2.get("status") == "delivered" and len(SENT) == 2
      and len(SENT[1][2]) == 1 and len(calls("brief")) == 2 and "ALREADY ASKED" in calls("brief")[1])

# 3 ---- the independent check catches a missing required element -> redraft with the gap
reset()
chat("m3_c1", ("user", "Write my statement letter please."))
B3 = dict(BRIEF2, variants=[{"name": "letter"}], research=[])
NOMENTION = "I, [name], state I have known Ms Example for three months and she is kind."
Q.update(brief=[dict(B3)],
         draft=[{"docs": [{"variant": "letter", "title": "L", "text": NOMENTION}], "intro": "Here."},
                {"docs": [{"variant": "letter", "title": "L", "text": LETTER}], "intro": "Here."}],
         check=[{"docs": [{"variant": "letter", "complete": False, "missing": [{"text": "court-use and penalty mention", "essential": True}]}]},
                OK1])
r = D.start("m3", "m3_c1", "statement letter", "en", sync=True)
dr = calls("draft")
check("the gap goes back to the writer", len(dr) == 2 and "GAPS FROM THE CHECK" in dr[1] and "penalty mention" in dr[1])
check("the delivered document has the missing element", len(SENT) == 1 and ftext(SENT[0][2][0]) == LETTER and NOMENTION not in SENT[0][1]
      and r.get("status") == "delivered")

# 3b ---- owner fix 1: an essential gap left after the redraft -> DRAFT, never delivered, and the message says draft
reset()
chat("m3_c2", ("user", "Write my statement letter please."))
Q.update(brief=[dict(B3)], draft=[{"docs": [{"variant": "letter", "title": "L", "text": NOMENTION}], "intro": "INTRO-DONE all finished."}] * 2,
         check=[{"docs": [{"variant": "letter", "complete": False, "missing": [{"text": "court-use and penalty mention", "essential": True}]}]}] * 2,
         note=[NOTE])
r = D.start("m3", "m3_c2", "statement letter", "en", sync=True)
J3 = r["jid"]
check("still missing after the redraft -> said plainly in the note, not hidden", len(SENT) == 1 and "penalty mention" in SENT[0][1]
      and "To check" in SENT[0][1])
check("essential gap -> state draft, never delivered", r.get("status") == "draft" and D.get(J3)["status"] == "draft"
      and not D.get(J3).get("delivered_t") and D.get(J3)["versions"][-1]["state"] == "draft")
check("the message says draft (the model's draft note), the writer's 'all finished' intro is dropped",
      "NOTE-DRAFT" in SENT[0][1] and "INTRO-DONE" not in SENT[0][1] and "penalty mention" in calls("note")[0])
check("the file title says draft too", SENT[0][2][0]["title"].startswith("DRAFTWORD - "))
check("his reply prompt knows it went out as a draft", "DRAFT" in D.prompt_block("m3_c2") and "delivered" not in D.prompt_block("m3_c2"))

# 3c ---- the missing information arrives later -> the job reopens -> complete -> delivered
reset()
Q.update(route=[{"document": True, "same_job": True, "what": "the court mention for the statement"}], brief=[dict(B3)],
         draft=[{"docs": [{"variant": "letter", "title": "L", "text": LETTER}], "intro": "Here it is, complete."}], check=[OK1])
r = D.consider("m3", "m3_c2", "Here is the court mention you needed.", "en", sync=True)
check("a sent draft completed later -> delivered (v2), starting from the draft", r and r.get("reopened") and r.get("status") == "delivered"
      and D.get(J3)["status"] == "delivered" and SENT[0][3] == J3 + ".v2" and "KINO'S EARLIER TEXT" in calls("draft")[0])

# 3d ---- non-essential gap only -> partially_verified (sent, not delivered)
reset()
chat("m3_c4", ("user", "Write my statement letter please."))
Q.update(brief=[dict(B3)], draft=[{"docs": [{"variant": "letter", "title": "L", "text": LETTER}], "intro": "Here."}] * 2,
         check=[{"docs": [{"variant": "letter", "complete": False, "missing": [{"text": "a warmer closing line", "essential": False}]}]}] * 2)
r = D.start("m3", "m3_c4", "statement letter", "en", sync=True)
check("only a non-essential point left -> partially_verified, not delivered, file title not marked draft",
      r.get("status") == "partially_verified" and not D.get(r["jid"]).get("delivered_t") and "closing line" in SENT[0][1]
      and not SENT[0][2][0]["title"].startswith("Draft"))

reset()
chat("m3_c3", ("user", "Write my statement letter please."))
Q.update(brief=[dict(B3)], draft=[{"docs": [{"variant": "letter", "title": "L", "text": LETTER}], "intro": "Here."}], check=[None])
r = D.start("m3", "m3_c3", "statement letter", "en", sync=True)
check("the checker down (ordinary document) -> sent as partially_verified, the note says it was not independently reviewed",
      len(SENT) == 1 and "independent review could not run" in SENT[0][1] and len(calls("draft")) == 1
      and r.get("status") == "partially_verified")

# 3e ---- legal / administrative / financial: unresolved essential requirement or unrun check blocks complete
LEG = dict(B3, stakes="legal", missing=[{"what": "the date of the incident", "blocking": False, "essential": True, "placeholder": "[date]"}])
reset()
chat("m3_c5", ("user", "Write my statement letter for the court please."))
Q.update(brief=[dict(LEG)], draft=[{"docs": [{"variant": "letter", "title": "L", "text": LETTER}], "intro": "INTRO-DONE."}], check=[OK1])
r = D.start("m3", "m3_c5", "statement letter", "en", sync=True)
check("legal + essential fact unresolved -> draft even though the checker found nothing", r.get("status") == "draft"
      and "date of the incident" in SENT[0][1] and "INTRO-DONE" not in SENT[0][1] and SENT[0][2][0]["title"].startswith("Draft - "))
reset()
chat("m3_c6", ("user", "Write my statement letter please."))
Q.update(brief=[dict(LEG, stakes="personal")], draft=[{"docs": [{"variant": "letter", "title": "L", "text": LETTER}], "intro": "x."}], check=[OK1])
r = D.start("m3", "m3_c6", "statement letter", "en", sync=True)
check("the same gap on a personal document -> partially_verified (still not complete)", r.get("status") == "partially_verified")
reset()
chat("m3_c7", ("user", "Write my invoice reminder please."))
Q.update(brief=[dict(B3, stakes="financial")], draft=[{"docs": [{"variant": "letter", "title": "L", "text": LETTER}], "intro": "x."}], check=[None])
r = D.start("m3", "m3_c7", "invoice reminder", "en", sync=True)
check("financial + the independent check could not run -> draft", r.get("status") == "draft")
check("state rules (unit): ungraded missing element = essential; structure gap = draft; clean = complete",
      D._assess_state(B3, [{"variant": "l", "missing": ["x"], "essential": True}], []) == "draft"
      and D._assess_state(B3, D._structure_gaps(BRIEF2, {"docs": []}), []) == "draft"
      and D._assess_state(B3, [], [{"variant": "l", "unverified": ["a date"]}]) == "partially_verified"
      and D._assess_state(B3, [], OK1["docs"]) == "complete")
Q.update(check=[{"docs": [{"variant": "letter", "complete": False, "missing": ["court mention"]}]}])
g, _ = D._check(B3, {}, {"docs": [{"variant": "letter", "text": LETTER}]})
check("a checker that does not grade a missing element -> counted essential (fail closed)", any(x.get("essential") for x in g))

# 4 ---- a version missing is caught by the machine itself, whatever the checker says
reset()
chat("m4_c1", ("user", "Both versions please."))
ONE = {"docs": [{"variant": "free letter", "title": "L", "text": LETTER}], "intro": "Both in one."}
Q.update(brief=[dict(BRIEF2, research=[])], draft=[ONE, DRAFT2],
         check=[{"docs": [{"variant": "free letter", "complete": True}]}, COMPLETE2])
r = D.start("m4", "m4_c1", "two versions", "en", sync=True)
check("one written for two asked -> redraft -> two delivered", len(SENT) == 1 and len(SENT[0][2]) == 2
      and "2 versions asked" in calls("draft")[1])
reset()
chat("m4_c2", ("user", "Both versions please."))
Q.update(brief=[dict(BRIEF2, research=[])], draft=[ONE, ONE], check=[{"docs": [{"variant": "free letter", "complete": True}]}] * 2)
r = D.start("m4", "m4_c2", "two versions", "en", sync=True)
check("never fewer versions than asked: nothing sent, job stuck with the reason", r.get("status") == "stuck" and SENT == []
      and D.get(r["jid"])["status"] == "stuck" and D.get(r["jid"])["step"] == "held")
n0 = len(CALLS)
check("a job stuck on its content is not re-spent by the resumer", all(j != r["jid"] for j, _ in D.resume()) and len(CALLS) == n0)

# 5 ---- correction after delivery: two findings -> ONE message, aware it may already be used
reset()
CHATS["m1_c1"]["msgs"].append({"role": "user", "text": "I already sent it this afternoon.", "t": time.time() + 1})
Q.update(absorb=[{"about_job": True, "new_info": True, "delivered_wrong": True, "finding": "FINDING-A: the profession line is required"},
                 {"about_job": True, "new_info": True, "delivered_wrong": True, "finding": "FINDING-B: the place of birth is required"}],
         fix=[{"changes": True, "what_changed": "added profession and birthplace", "affected": ["free letter", "official form"],
               "already_used": "yes", "message": "FIXMSG: I missed two required lines; since you already sent it, send this corrected copy as a complement."}],
         draft=[dict(DRAFT2, docs=[{"variant": "free letter", "title": "L2", "text": LETTER + " Profession: [job]. Born in [place]."},
                                  {"variant": "official form", "title": "F2", "text": FORM + " Profession: [job]. Born in [place]."}])],
         check=[COMPLETE2])
base = threading.active_count()
D._claim(J1)                                          # a correction is being prepared: both findings must join it
a1 = D.absorb("m1_c1", "INNER VOICE - the conversation went quiet 64 minutes ago and a thought came back to you: profession")
a2 = D.absorb("m1_c1", "YOUR LOOK CAME BACK - a moment ago you said you were checking: birthplace")
for _ in range(100):
    if threading.active_count() <= base:
        break
    time.sleep(0.02)
D._release(J1)
check("his follow-ups on a delivered document are taken by the job", a1 is True and a2 is True and SENT == [])
r = D.correct(J1, [], sync=True)
fx = calls("fix")
check("ONE corrected message for both findings", r.get("status") == "corrected" and len(SENT) == 1 and len(fx) == 1
      and "FINDING-A" in fx[0] and "FINDING-B" in fx[0])
check("it knows she already sent it and says what to do now", r.get("already_used") == "yes" and "FIXMSG" in SENT[0][1]
      and "already sent it" in fx[0])
check("the corrected versions are complete, both of them, files made before the message",
      len(SENT[0][2]) == 2 and all("Profession" in ftext(f) for f in SENT[0][2]) and SENT[0][4] and SENT[0][3] == J1 + ".v2")
j1 = D.get(J1)
check("the job keeps both versions and no finding left over", len(j1["versions"]) == 2 and not j1.get("fixes")
      and j1["status"] == "delivered")
reset()
Q.update(absorb=[{"about_job": True, "new_info": False}])
check("a promise reminder after delivery: nothing goes out", D.absorb("m1_c1", "YOUR PROMISE - 30 minutes ago...") is True and SENT == []
      and not D.get(J1).get("fixes"))

# 6 ---- isolation and boundaries
reset()
chat("m6_other", ("user", "hello"))
check("a chat without a job: follow-ups go as usual, no model call", D.absorb("m6_other", "YOUR LOOK CAME BACK - x") is False and CALLS == [])
check("a missed member message is never swallowed", D.absorb("m1_c1", "YOU COULD NOT ANSWER - your mind was down...") is False and CALLS == [])
Q.update(absorb=[{"about_job": False}])
check("a follow-up about something else goes as usual", D.absorb("m1_c1", "YOUR LOOK CAME BACK - gold spread") is False)
check("one chat never sees another chat's job", D.for_chat("m6_other") is None and D.prompt_block("m6_other") == ""
      and "Witness statement" in D.prompt_block("m1_c1"))
check("jobs carry their own chat and member", all(j["cid"].startswith(j["uid"] + "_") for j in D._load()["jobs"]))
check("owns_mission only for its mission", D.owns_mission("") is False and D.owns_mission("m-none") is False)

# 7 ---- his own inline document (#pdf) is checked before the file is made
reset()
chat("m7_c1", ("user", "Both versions please, the letter and the form."))
Q.update(brief=[dict(BRIEF2, research=[]), dict(BRIEF2, research=[])], draft=[DRAFT2], check=[COMPLETE2])
r = D.review_inline("m7", "m7_c1", "Both in one: " + LETTER, "Statement", "lettre", "en")
check("one inline text for two versions -> not ok, the job delivers both complete", r.get("ok") is False and len(SENT) == 1
      and len(SENT[0][2]) == 2 and "Kino's own draft" in calls("brief")[1] and "KINO'S EARLIER TEXT" in calls("draft")[0]
      and all(not ftext(f).startswith("Both in one") for f in SENT[0][2]))
reset()
chat("m7_c2", ("user", "The letter please."))
Q.update(brief=[dict(BRIEF2, variants=[{"name": "letter"}], research=[])], check=[OK1])
check("a complete inline document passes untouched", D.review_inline("m7", "m7_c2", LETTER, "Letter", "lettre", "en") == {"ok": True}
      and SENT == [])
reset()
chat("m7_c3", ("user", "The letter please."))
Q.update(brief=[dict(BRIEF2, variants=[{"name": "letter"}], research=[])],
         check=[{"docs": [{"variant": "letter", "complete": False, "missing": [{"text": "closing line", "essential": False}]}]}])
check("an inline document with only a non-essential point passes", D.review_inline("m7", "m7_c3", LETTER, "Letter", "lettre", "en") == {"ok": True})

# 8 ---- consider: only a real document request opens a job; more of a delivered one reopens it whole
reset()
chat("m8_c1", ("user", "What do you think of the weather?"))
Q.update(route=[{"document": False}])
check("talk is not a document job", D.consider("m8", "m8_c1", "What do you think of the weather?", "en") is None and D.for_chat("m8_c1") is None)
reset()
chat("m8_c2", ("user", "Write me a CV."))
Q.update(route=[{"document": True, "what": "a CV"}], brief=[dict(BRIEF2, variants=[{"name": "CV"}], research=[], format="file", file_kind="cv")],
         draft=[{"docs": [{"variant": "CV", "title": "CV", "text": "# Sam Example\n## Experience\n▸ Cook, 2020-2025"}], "intro": "Here is your CV."}],
         check=[{"docs": [{"variant": "CV", "complete": True}]}])
r = D.consider("m8", "m8_c2", "Write me a CV.", "en", sync=True)
check("a document request -> delivered as a file, no inline copy", r and r.get("status") == "delivered" and SENT[0][2][0]["kind"] == "cv"
      and "Cook, 2020" not in SENT[0][1] and "Cook, 2020" in ftext(SENT[0][2][0]))
reset()
Q.update(route=[{"document": True, "same_job": True, "what": "an English version too"}],
         brief=[dict(BRIEF2, variants=[{"name": "CV fr"}, {"name": "CV en"}], research=[], format="file", file_kind="cv")],
         draft=[{"docs": [{"variant": "CV fr", "title": "CV", "text": "# Sam Example\n## Expérience\n▸ Cuisinier, 2020-2025"},
                          {"variant": "CV en", "title": "CV", "text": "# Sam Example\n## Experience\n▸ Cook, 2020-2025"}], "intro": "Both."}],
         check=[{"docs": [{"variant": "CV fr", "complete": True}, {"variant": "CV en", "complete": True}]}])
r = D.consider("m8", "m8_c2", "Can you also do it in English?", "en", sync=True)
check("another version of a delivered document -> the whole set again, starting from what was delivered",
      r and r.get("reopened") and len(SENT) == 1 and len(SENT[0][2]) == 2 and "KINO'S EARLIER TEXT" in calls("draft")[0]
      and len(D._load()["jobs"]) == len({j["id"] for j in D._load()["jobs"]}))
check("two files with the same title never overwrite each other", SENT[0][2][0]["file"] != SENT[0][2][1]["file"]
      and "Cuisinier" in ftext(SENT[0][2][0]) and "Cook" in ftext(SENT[0][2][1]))

# 9 ---- owner fix 2: files first, verified, then ONE message
reset()
chat("m9_c1", ("user", "Both versions please."))
Q.update(brief=[dict(BRIEF2, research=[])], draft=[DRAFT2], check=[COMPLETE2])
r = D.start("m9", "m9_c1", "two versions", "en", sync=True)
check("every file made before the one message, all present and non-empty when it went",
      [e[0] for e in EVENTS] == ["make", "make", "post"] and SENT[0][4] is True and len(SENT) == 1)
reset()
chat("m9_c2", ("user", "Both versions please."))
Q.update(brief=[dict(BRIEF2, research=[])], draft=[DRAFT2], check=[COMPLETE2])
MK["flaky"].add("Statement - form")
r = D.start("m9", "m9_c2", "two versions", "en", sync=True)
check("a file failing once is retried once, then the delivery goes", r.get("status") == "delivered" and len(SENT) == 1
      and [e for e in EVENTS if e[0] == "make"].count(("make", "Statement - form")) == 2)
reset()
chat("m9_c3", ("user", "Both versions please."))
Q.update(brief=[dict(BRIEF2, research=[])], draft=[DRAFT2], check=[COMPLETE2])
MK["fail"].add("Statement - form")
r = D.start("m9", "m9_c3", "two versions", "en", sync=True)
J9 = r["jid"]
check("a file that cannot be made -> NO success announcement, one honest message, job stuck with its package kept",
      r.get("status") == "files_failed" and len(SENT) == 1 and SENT[0][2] == [] and SENT[0][3] == J9 + ".v1.fail"
      and LETTER not in SENT[0][1] and D.get(J9)["status"] == "stuck" and D.get(J9).get("pending"))
restart()
D.resume()
check("still failing on resume -> the honest message is not repeated", len(SENT) == 1 and D.get(J9)["status"] == "stuck")
MK["fail"].clear()
made_before = list(MADE)
restart()
D.resume()
check("the files can be made again -> delivered once, the file already made is not made again",
      D.get(J9)["status"] == "delivered" and len(SENT) == 2 and SENT[1][3] == J9 + ".v1" and len(SENT[1][2]) == 2
      and MADE.count(made_before[0]) == made_before.count(made_before[0]))
reset()
chat("m9_c4", ("user", "Both versions please."))
Q.update(brief=[dict(BRIEF2, research=[])], draft=[DRAFT2], check=[COMPLETE2])
MK["empty"].add("Statement - letter")
r = D.start("m9", "m9_c4", "two versions", "en", sync=True)
check("an empty file counts as not made", r.get("status") == "files_failed" and all(not s[2] for s in SENT))
reset()
chat("m9_c5", ("user", "Both versions please."))
Q.update(brief=[dict(BRIEF2, research=[])], draft=[DRAFT2], check=[COMPLETE2])
POST["fail"] = True
r = D.start("m9", "m9_c5", "two versions", "en", sync=True)
check("the server refusing the post -> not delivered, stuck, package kept for the resumer", r.get("status") == "send_failed"
      and D.get(r["jid"])["status"] == "stuck" and D.get(r["jid"]).get("pending"))

# 10 ---- owner fix 3: a restart at every step resumes without redoing finished steps, posting twice or duplicating files
def crash_case(name, setup, expect_calls, cid):
    reset()
    chat(cid, ("user", "Both versions please."))
    Q.update(brief=[dict(BRIEF2, research=["official form"])], research=[RESEARCH], draft=[DRAFT2], check=[COMPLETE2])
    setup()
    crashed = run_crash(lambda: D.start("m10", cid, "two versions", "en", sync=True))
    jid = D.for_chat(cid)["id"]
    restart()
    D.resume()
    j = D.get(jid)
    posts = [s for s in SENT if s[3] == jid + ".v1"]
    counts = {k: len(calls(k)) for k in expect_calls}
    check("crash at %s -> resumed: delivered once, files made once, finished steps not redone %s" % (name, counts),
          crashed and j["status"] == "delivered" and len(posts) == 1 and len(posts[0][2]) == 2 and posts[0][4]
          and len(MADE) == len(set(MADE)) + (1 if name == "file 2" else 0) and counts == expect_calls)


def at(role, n=0):
    def s():
        Q[role].insert(n, CRASH)
    return s


crash_case("brief", at("brief"), {"brief": 2, "research": 1, "draft": 1, "check": 1}, "m10_c1")
crash_case("research", at("research"), {"brief": 1, "research": 2, "draft": 1, "check": 1}, "m10_c2")
crash_case("draft", at("draft"), {"brief": 1, "research": 1, "draft": 2, "check": 1}, "m10_c3")
crash_case("check", at("check"), {"brief": 1, "research": 1, "draft": 1, "check": 2}, "m10_c4")


def redraft_setup():
    Q["check"] = [{"docs": [{"variant": "free letter", "complete": False, "missing": [{"text": "penalty mention", "essential": True}]},
                            {"variant": "official form", "complete": True}]}, COMPLETE2]
    Q["draft"] = [DRAFT2, CRASH, DRAFT2]


crash_case("redraft", redraft_setup, {"brief": 1, "research": 1, "draft": 3, "check": 2}, "m10_c5")
crash_case("file 2", lambda: MK["crash"].add("Statement - form"), {"brief": 1, "research": 1, "draft": 1, "check": 1}, "m10_c6")
crash_case("post (posted, then died)", lambda: POST.update(crash_after=True), {"brief": 1, "research": 1, "draft": 1, "check": 1}, "m10_c7")

reset()
chat("m10_c8", ("user", "Write a letter for my neighbour."))
Q.update(brief=[dict(B)])
POST["crash_after"] = True
crashed = run_crash(lambda: D.start("m10", "m10_c8", "support letter", "en", sync=True))
jq = D.for_chat("m10_c8")["id"]
restart()
D.resume()
check("crash right after the question went -> resumed: asked, the question never sent twice", crashed and len(SENT) == 1
      and D.get(jq)["status"] == "asked" and not D.get(jq).get("ask_pending") and len(calls("brief")) == 1)

reset()
CHATS["m1_c1"]["msgs"].append({"role": "user", "text": "Not sent yet.", "t": time.time() + 2})
Q.update(fix=[{"changes": True, "what_changed": "date line", "already_used": "no", "message": "FIXMSG2 corrected."}],
         draft=[DRAFT2], check=[COMPLETE2])
POST["crash_after"] = True
crashed = run_crash(lambda: D.correct(J1, [{"t": time.time(), "text": "FINDING-C: the date line"}], sync=True))
restart()
D.resume()
j1 = D.get(J1)
check("crash right after a correction was posted -> resumed: one message, version recorded once, no FIX call again",
      crashed and len(SENT) == 1 and len(j1["versions"]) == 3 and j1["status"] == "delivered" and len(calls("fix")) == 1
      and not j1.get("pending"))

reset()
chat("m10_c9", ("user", "Both versions please."))
Q.update(brief=[CRASH] * 20)
run_crash(lambda: D.start("m10", "m10_c9", "two versions", "en", sync=True))
jp = D.for_chat("m10_c9")["id"]
for _ in range(D.MAX_RESUMES + 2):
    restart()
    run_crash(D.resume)
check("a job that crashes at every resume is given up after MAX_RESUMES (never loops)",
      len(calls("brief")) == D.MAX_RESUMES + 1 and D.get(jp)["status"] == "stuck" and "gave up" in D.get(jp)["stuck"])
reset()
D._claim(J9)
D._set(J9, step="draft", status="working")
check("a job running in this process is not resumed a second time", all(j != J9 for j, _ in D.resume()) and CALLS == [])
D._release(J9)
D._set(J9, step="done", status="delivered")
check("finished jobs are not resumed", D.resume() == [] and CALLS == [])

check("the test wrote only its temp store and temp files", D.STORE.startswith(tmp) and os.path.isfile(D.STORE) and
      D.FILES_DIR.startswith(tmp) and (os.path.getmtime(LIVE_STORE) if os.path.exists(LIVE_STORE) else None) == live_before)
print("RESULT %s (%d ok, %d fail)" % ("OK" if fail == 0 else "FAIL", ok, fail))
