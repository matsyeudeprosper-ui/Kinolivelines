"""test_doc_job.py - 2026-12-09 (owner review point 6, "Kino s'en occupe"): document jobs (kino_docjob) offline.
No real model, no web, no chat: stub ASK / SEARCH / SEND / CHAT, synthetic members, a temp store, its own lock.
Checks: two versions asked -> two complete documents in ONE delivery; missing info -> ONE consolidated question, asked once;
the independent check catches a missing required element (redraft) and a missing version (structure, whatever the checker
says); a correction after delivery -> ONE consolidated message aware the document may already be used; his own follow-ups
are folded into the job; isolation between chats; nothing live is written."""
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
D.LOCK = threading.RLock()

CHATS, SENT, CALLS, Q = {}, [], [], {}
D.CHAT = lambda cid: CHATS.get(cid, {})
D.SEND = lambda cid, text, files: SENT.append((cid, text, list(files))) or True
D.SEARCH = lambda q: [{"url": "https://official.example/form", "title": "Official form", "text": "The statement must be "
                       "handwritten, dated, signed, with a copy of an ID and the mention that it is made for a court."}]


def ask(role, system, user):
    CALLS.append((role, user))
    r = Q.get(role)
    if isinstance(r, list):
        return r.pop(0) if r else None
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


def calls(role):
    return [u for r, u in CALLS if r == role]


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

# 1 ---- two versions asked -> two complete documents, one delivery, independent check
reset()
chat("m1_c1", ("user", "Please write a witness statement for my friend, both the free letter and the official form."))
Q.update(brief=[dict(BRIEF2)], research=[RESEARCH], draft=[DRAFT2], check=[COMPLETE2])
r = D.start("m1", "m1_c1", "witness statement, two versions", "en", sync=True)
check("delivered in one go", r.get("status") == "delivered" and len(SENT) == 1)
cid_, text, files = SENT[0]
check("two files, one per version, each the full text", len(files) == 2 and files[0]["text"] == LETTER and files[1]["text"] == FORM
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

# 2 ---- missing info -> ONE consolidated question, asked once; follow-ups meanwhile stay silent
reset()
chat("m2_c1", ("user", "Can you write a letter to support my neighbour?"))
B = dict(BRIEF2, variants=[{"name": "letter"}], missing=[{"what": "neighbour's name", "blocking": True}, {"what": "what you saw", "blocking": True},
                                                          {"what": "birth date", "blocking": False, "placeholder": "[birth date]"}],
         question="What is your neighbour's name, and what have you seen them do?", research=[])
Q.update(brief=[dict(B), dict(B)], draft=[{"docs": [{"variant": "letter", "title": "Letter", "text": LETTER}], "intro": "Here it is."}],
         check=[{"docs": [{"variant": "letter", "complete": True}]}], absorb=[{"about_job": True, "new_info": False}])
r = D.start("m2", "m2_c1", "support letter", "en", sync=True)
check("one question, nothing else sent", r.get("status") == "asking" and len(SENT) == 1 and SENT[0][2] == []
      and SENT[0][1] == B["question"])
check("the question gathers every blocking item at once", "name" in SENT[0][1] and "seen" in SENT[0][1])
check("his promise reminder about it is held, not sent", D.absorb("m2_c1", "YOUR PROMISE - 10 minutes ago you told them...") is True
      and len(SENT) == 1)
check("no answer yet -> nothing moves", D.on_member_turn("m2_c1", sync=True) is None and len(SENT) == 1)
asked_t = D.get(r["jid"])["asked_t"]
CHATS["m2_c1"]["msgs"].append({"role": "user", "text": "Her name is Ms Sample; she helps at the food bank.", "t": asked_t + 5})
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
         check=[{"docs": [{"variant": "letter", "complete": False, "missing": ["court-use and penalty mention"]}]},
                {"docs": [{"variant": "letter", "complete": True, "missing": []}]}])
r = D.start("m3", "m3_c1", "statement letter", "en", sync=True)
dr = calls("draft")
check("the gap goes back to the writer", len(dr) == 2 and "GAPS FROM THE CHECK" in dr[1] and "penalty mention" in dr[1])
check("the delivered document has the missing element", len(SENT) == 1 and SENT[0][2][0]["text"] == LETTER and NOMENTION not in SENT[0][1])

reset()
chat("m3_c2", ("user", "Write my statement letter please."))
Q.update(brief=[dict(B3)], draft=[{"docs": [{"variant": "letter", "title": "L", "text": NOMENTION}], "intro": "Here."}] * 2,
         check=[{"docs": [{"variant": "letter", "complete": False, "missing": ["court-use and penalty mention"]}]}] * 2)
r = D.start("m3", "m3_c2", "statement letter", "en", sync=True)
check("still missing after the redraft -> said plainly in the note, not hidden", len(SENT) == 1 and "penalty mention" in SENT[0][1]
      and "To check" in SENT[0][1])

reset()
chat("m3_c3", ("user", "Write my statement letter please."))
Q.update(brief=[dict(B3)], draft=[{"docs": [{"variant": "letter", "title": "L", "text": LETTER}], "intro": "Here."}], check=[None])
r = D.start("m3", "m3_c3", "statement letter", "en", sync=True)
check("the checker down -> delivered, but the note says it was not independently reviewed", len(SENT) == 1
      and "independent review could not run" in SENT[0][1] and len(calls("draft")) == 1)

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
      and D.get(r["jid"])["status"] == "working")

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
check("the corrected versions are complete, both of them", len(SENT[0][2]) == 2 and all("Profession" in f["text"] for f in SENT[0][2]))
j1 = D.get(J1)
check("the job keeps both versions and no finding left over", len(j1["versions"]) == 2 and not j1.get("fixes"))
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
      and all(not f["text"].startswith("Both in one") for f in SENT[0][2]))
reset()
chat("m7_c2", ("user", "The letter please."))
Q.update(brief=[dict(BRIEF2, variants=[{"name": "letter"}], research=[])], check=[{"docs": [{"variant": "letter", "complete": True}]}])
check("a complete inline document passes untouched", D.review_inline("m7", "m7_c2", LETTER, "Letter", "lettre", "en") == {"ok": True}
      and SENT == [])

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
      and "Cook, 2020" not in SENT[0][1])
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

check("the test wrote only its temp store", D.STORE.startswith(tmp) and os.path.isfile(D.STORE) and
      (os.path.getmtime(LIVE_STORE) if os.path.exists(LIVE_STORE) else None) == live_before)
print("RESULT %s (%d ok, %d fail)" % ("OK" if fail == 0 else "FAIL", ok, fail))
