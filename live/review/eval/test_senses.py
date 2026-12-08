"""test_senses.py (2026-12-08): Kino's eyes, finger and ears at his desk - offline (no model, no network, no real person).
Run from live/:  python -X utf8 review/eval/test_senses.py"""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_eyes as KE, kino_touch as KT, kino_ears as KA, kino_work as KW
from PIL import Image

N = [0]


def ok(c, what):
    N[0] += 1
    assert c, what


class FakeW:
    class _TL:
        job = "kctest991"

    def __init__(self):
        self.calls = []

    def ask_text(self, system, user, **kw):
        self.calls.append((system, user, kw))
        return "a red square"


d = tempfile.mkdtemp(prefix="senses_")
for n in ("a.png", "b.png"):
    Image.new("RGB", (3000, 2000), "red").save(os.path.join(d, n))

# eyes: files
W = FakeW()
r = KE.look(paths=[os.path.join(d, "a.png"), os.path.join(d, "b.png")], question="same?", W=W)
ok(r == "a red square", "the look returns what was seen")
ok(len(W.calls) == 1, "one model call a look")
blocks = W.calls[0][1]
ok([b["type"] for b in blocks] == ["image", "image", "text"], "two images then the question")
ok("same?" in blocks[-1]["text"], "his question is asked")
ok(len(blocks[0]["source"]["data"]) < 400000, "a large image is shrunk before it is sent")
ok(KE.look(paths=[os.path.join(d, "none.png")], W=W).startswith("could not look"), "a file that is not there: said, not guessed")
ok(len(W.calls) == 1, "no call when there is nothing to look at")
ok(KE.look(W=W).startswith("could not look"), "nothing given: said")
six = [os.path.join(d, "a.png")] * 6
KE.look(paths=six, W=W)
ok(len([b for b in W.calls[-1][1] if b["type"] == "image"]) == KE.MAX_IMAGES, "never more than %d images a look" % KE.MAX_IMAGES)

# eyes: a page (the capture is stubbed: a tall phone page)
tall = os.path.join(d, "page.png")
Image.new("RGB", (390, 844 * 11), "white").save(tall)
KE.CAPTURE = lambda url, folder: tall
r = KE.look(url="https://example.org/x", W=W)
imgs = [b for b in W.calls[-1][1] if b["type"] == "image"]
ok(len(imgs) == KE.MAX_IMAGES, "a long page: all of it in at most %d images" % KE.MAX_IMAGES)
ok("the rest of the page" in W.calls[-1][1][-1]["text"], "the reader is told the last image holds the rest")
ok(KE.look(url="http://example.org", W=W).startswith("could not look"), "only https pages")
ok(KE.look(url="file:///C:/Windows/win.ini", W=W).startswith("could not look"), "a file address is not a page he may open by url")
KE.CAPTURE = None


class Dead(FakeW):
    def ask_text(self, *a, **k):
        return ""


ok("do not say you saw it" in KE.look(paths=[os.path.join(d, "a.png")], W=Dead()), "no answer is never 'seen'")

# finger: the report is made of facts only
facts = {"title": "T", "links": [
    {"label": "Call", "kind": "tel", "to": "+33100000000", "ok": True, "small": True, "under": "", "pic": False},
    {"label": "Menu", "kind": "same page", "to": "#menu", "ok": False, "small": False, "under": "", "pic": False},
    {"label": "", "kind": "other site", "to": "https://x.example/", "status": 404, "ok": False, "small": False, "under": "Chat", "pic": True},
    {"label": "Write", "kind": "whatsapp", "to": "number 33100000000", "ok": True, "small": False, "under": "", "pic": False}],
    "taps": [{"label": "Send", "tag": "button", "what": "nothing happened", "small": False, "under": "", "pic": False}],
    "sends": ["POST to x.example"], "errors": ["boom"], "broken": ["p.jpg"], "wide": True, "more": 0, "still": 3}
KT.RUN = lambda target: facts
r = KT.touch(url="https://example.org")
for piece, what in (("calls -> +33100000000", "a phone link is read out"), ("small for a finger", "a small target is named"),
                    ("NOTHING THERE", "a jump that goes nowhere"), ("DOES NOT ANSWER (404)", "a dead link"),
                    ("HIDDEN UNDER \"Chat\"", "a covered target"), ("a picture with no name", "an unnamed picture link"),
                    ("opens WhatsApp -> number 33100000000", "the WhatsApp number is read out"),
                    ("\"Send\": nothing happened", "a button that does nothing"), ("SLIDES SIDEWAYS", "sideways slide"),
                    ("p.jpg", "a picture that did not load"), ("nothing left this machine", "a send is stopped and said"),
                    ("SCRIPT ERRORS: boom", "script errors"), ("3 picture(s) do nothing", "pictures that do not open")):
    ok(piece in r, what)
ok(KT.touch(url="http://example.org").startswith("could not touch"), "only https or a draft of his world")
KT.RUN = None

# ears
ok(KA.hear(os.path.join(d, "a.png")).startswith("could not hear"), "an image is not a sound")
snd = os.path.join(d, "v.mp3")
open(snd, "wb").write(b"0" * 5000)
import kino_spend_guard as G
real_reserve, real_release, real_account, real_costs = G.reserve, G.release, G.account, KA.COSTS
booked = []
G.reserve = lambda lane, model, api=False, usd=None: (booked.append((lane, model, api, usd)) or ("r1", None))
G.release = lambda rid: None
G.account = lambda line: booked.append(line)
KA.COSTS = os.path.join(d, "costs.jsonl")
KA.SEND = lambda b, ext: "bonjour"
r = KA.hear(snd, W=FakeW())
ok("bonjour" in r and "words only" in r, "the words, and the honest limit")
ok(booked[0][0] == "jobs" and booked[0][2] is True and booked[0][3] > 0, "a listen is real money, booked on the job it serves")
ok(isinstance(booked[-1], dict) and booked[-1]["usd"] > 0 and booked[-1]["api"] is True, "the cost line is written and counted")
KA.SEND = lambda b, ext: ""
ok("no words" in KA.hear(snd, W=FakeW()), "silence or music: said, not invented")
G.reserve = lambda *a, **k: (None, "cash_usd_day 2.00/2.00")
sent = []
KA.SEND = lambda b, ext: sent.append(1) or "x"
ok(KA.hear(snd, W=FakeW()).startswith("could not hear right now") and not sent, "past the ceiling nothing is sent")
G.reserve, G.release, G.account, KA.COSTS, KA.SEND = real_reserve, real_release, real_account, real_costs, None

# the desk: the three actions only reach inside his world, and are safe in a test chat
for a in ("see", "touch", "hear"):
    ok(a in KW.TEST_SAFE, "%s changes nothing: allowed in a test" % a)
    ok(a not in KW.ON_BEHALF and a not in KW.GATES, "%s is not an act on someone's behalf" % a)
ok(KW._act({"action": "see", "path": r"C:\Windows\win.ini"}, None, FakeW()) == "the image must be a file in your world", "eyes stay in his world")
ok(KW._act({"action": "touch", "path": r"C:\Windows\win.ini"}, None, FakeW()) == "the page must be a file in your world", "finger stays in his world")
ok(KW._act({"action": "hear", "path": r"C:\Windows\media\tada.wav"}, None, FakeW()) == "the sound must be a file in your world", "ears stay in his world")
KT.RUN = lambda target: facts
KE.CAPTURE = lambda url, folder: tall
W = FakeW()
s = KW._sensed("https://example.org", W)
ok("YOUR FINGER ON IT" in s and "YOUR EYES ON IT" in s and "a red square" in s, "after a publish he is shown what he sees and what he feels")
KT.RUN, KE.CAPTURE = None, None
print("SENSES: OK (%d checks)" % N[0])

# ---- 2026-12-08 (owner review, point 7): what is made to be looked at does not leave his hands unseen
import kino_verify as KV
KV.session([])
world = r"C:\KinoWorld\projects\kctest_senses"
ok(KV.unseen() == ([], False), "a session that made nothing visual owes no look")
KV.made(world + r"\notes.txt")
ok(KV.unseen()[0] == [], "a text file is not something people look at")
KV.made(world + r"\logo.png")
KV.made(world + r"\site\index.html")
KV.made(world + r"\site\style.css")
ok(len(KV.unseen()[0]) == 3, "a picture, a page and its style are owed a look")
KV.looked(world + r"\other.png")
ok(len(KV.unseen()[0]) == 3, "looking at something else clears nothing")
KV.looked(world + r"\logo.png")
ok(len(KV.unseen()[0]) == 2, "the picture he looked at is cleared")
KV.looked(world + r"\site\index.html")
ok(KV.unseen()[0] == [], "a draft page looked at clears the page and its style")
KV.made(world + r"\site\index.html")
ok(len(KV.unseen()[0]) == 1, "changed again after the look: owed again")
KV.made("https://x.example.org", folder=world + r"\site")
ok(KV.unseen()[0] == ["https://x.example.org"], "published: the page online stands for the files it was made from")
KV.looked("https://other.example.org")
ok(len(KV.unseen()[0]) == 1, "a look at another site clears nothing")
KV.looked("https://x.example.org", False)
ok(KV.unseen() == (["https://x.example.org"], True), "eyes that could not run: still owed, and known as blind")
KV.looked("https://x.example.org/?v=2")
ok(KV.unseen() == ([], False), "seen online: cleared")
KV.session(None)
KV.made(world + r"\logo.png")
ok(KV.unseen()[0] == [], "outside a work session nothing is tracked")

# the session's own bookkeeping, from what a step DID
KV.session([])
KW._visual_note("write", {"path": r"C:\KinoWorld\projects\kctest_senses\a.svg"}, "written: x (10 characters)")
ok(len(KV.unseen()[0]) == 1, "a written picture is noted by the session")
KW._visual_note("see", {"path": r"C:\KinoWorld\projects\kctest_senses\a.svg"}, "could not look: no answer")
ok(KV.unseen()[1] is True and len(KV.unseen()[0]) == 1, "a look that could not run clears nothing")
KW._visual_note("see", {"path": r"C:\KinoWorld\projects\kctest_senses\a.svg"}, "a red square")
ok(KV.unseen() == ([], False), "a look that ran clears it")
KW._visual_note("deploy", {"path": r"C:\KinoWorld\projects\kctest_senses"}, "live at https://k.example.org (this deployment: d1) - run qa\n\nYOUR EYES ON IT, JUST NOW:\nall fine")
ok(KV.unseen()[0] == [], "a publish that came back with his eyes on it owes nothing more")
KW._visual_note("deploy", {"path": r"C:\KinoWorld\projects\kctest_senses"}, "live at https://k.example.org (this deployment: d2) - run qa\n\nYOUR EYES ON IT, JUST NOW:\ncould not look: x")
ok(KV.unseen() == (["https://k.example.org"], True), "a publish his eyes could not see is owed a look")
KV.session(None)

# the close of a job: kept open, never a false success
import kino_missions as KM
src = open(KM.__file__, encoding="utf-8").read()
ok("_KV.unseen()" in src and "pending verification (the visual check could not run)" in src, "the close of a job asks what is unseen")

# the delivery check: a look that cannot run is not a pass
import kino_sales as KS
ok(callable(KS.qa_seen), "the delivery check records whether it was looked at")

# ---- 2026-12-08 second review, point 5: seen / wrong / corrected / verified are four facts; tapped / effect / meant are three
txt, fd = KE._found('The label is cut on the right.\nFOUND {"answered": true, "defects": ["label cut on the right", ""]}')
ok(fd == {"answered": True, "defects": ["label cut on the right"]} and "FOUND" not in txt, "the eyes say what is wrong as a list, read by code")
ok(KE._found("a red square")[1] is None, "eyes that did not say: not taken for 'nothing wrong'")
pg = r"C:\KinoWorld\projects\kctest_senses\p.html"
KV.session([])
KE.LAST.found = {"answered": True, "defects": ["title cut off"]}
n1 = KW._visual_note("see", {"path": pg}, "the title is cut")
ok("SEEN, 1 THING(S) WRONG, NOT CORRECTED YET" in n1 and KV.open_defects() == [pg.replace("\\", "\\")] or "NOT CORRECTED YET" in n1, "a look that finds a defect: seen is not fixed")
ok(len(KV.open_defects()) == 1, "the defect stays open")
KW._visual_note("write", {"path": pg}, "written: p.html (10 characters)")
ok("NOT LOOKED AT AGAIN" in KV.state_of(pg) and "title cut off" in KV.state_of(pg) and len(KV.unseen()[0]) == 1,
   "corrected is not verified: the change is owed a second look")
KE.LAST.found = {"answered": True, "defects": ["title still cut off"]}
KW._visual_note("see", {"path": pg}, "still cut")
ok("still wrong after 1 correction" in KV.state_of(pg), "a correction that did not hold is known as such")
KW._visual_note("write", {"path": pg}, "written: p.html (12 characters)")
KE.LAST.found = {"answered": True, "defects": []}
n2 = KW._visual_note("see", {"path": pg}, "all fine")
ok("corrected AND looked at again" in n2 and KV.open_defects() == [] and KV.unseen()[0] == [], "seen again and clean: verified")
ok("corrected AND looked at again" in KV.record(), "the second pair of eyes gets the states as facts")
KE.LAST.found = None
KW._visual_note("see", {"path": r"C:\KinoWorld\projects\kctest_senses\q.png"}, "a thing")
ok("was not established" in KV.state_of(r"C:\KinoWorld\projects\kctest_senses\q.png"), "a look that did not say stays 'not established'")
KV.session(None)
R_ = {"title": "T", "links": [{"label": "Call", "kind": "tel", "to": "+33 6 12 34 56 78", "ok": True},
                              {"label": "Menu", "kind": "page", "to": "menu.html", "ok": False},
                              {"label": "Map", "kind": "web", "to": "https://maps.example.org/x", "ok": True, "status": 200}],
      "taps": [{"label": "Book", "tag": "button", "what": "nothing happened"},
               {"label": "Photos", "tag": "button", "what": "something opened over the page (a large view, a menu or a window)"}]}
S_ = KT._sum(R_)
ok(S_["tried"] == 5 and S_["effect"] == 3 and S_["nothing"] == ["Book"] and S_["broken"] == ["Menu"], "tapped, effect seen, nothing, broken: counted apart")
t1 = KT._tell(R_, "x")
ok("NOT CONFIRMED for any of them" in t1 and "NOTHING happened for: \"Book\"" in t1, "an effect is not yet the right effect - he reads it")
S2 = KT._sum(R_, [{"name": "call", "to": "0033612345678"}, {"name": "Map", "to": "https://other.example.org"}, {"name": "Pay", "to": "x"}])
ok(len(S2["meant_ok"]) == 1 and len(S2["meant_bad"]) == 2, "what each thing was meant to do is compared by code")
ok(any("no such thing" in x for x in S2["meant_bad"]) and any("should lead to" in x for x in S2["defects"]), "a wrong target is a defect")
t2 = KT._tell(R_, "x", [{"name": "Call", "to": "+33612345678"}])
ok("1 confirmed" in t2 and KT.LAST.found["meant_ok"], "confirmed only where it was compared")
print("SENSES + VISUAL VERIFICATION + STATES: OK (%d checks)" % N[0])
