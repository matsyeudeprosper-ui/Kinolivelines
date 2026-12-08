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
