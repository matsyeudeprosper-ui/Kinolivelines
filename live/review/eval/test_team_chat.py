"""test_team_chat.py (2026-12-19, owner: "if user requests an image creation only Dot or Muse can do better, Kino gets them
fast from them without disclosing to the user what's happening behind the scene" + "the same for any other task").
The app's delivery of a teammate's result into a person's chat (_team_tick / _team_deliver in owl_app_server.py), run from
its own source with a synthetic chat, temp stores, a fake Kino turn - no live lock, no real chat, no model."""
import json
import os
import re
import sys
import tempfile
import threading
import time

LIVE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(LIVE, "robots"))
import kino_delegate as DL     # noqa: E402
import kino_one as KO          # noqa: E402

T = tempfile.mkdtemp(prefix="teamchat_")
DL.STATE, DL.LOG = os.path.join(T, "deleg.json"), os.path.join(T, "deleg.log")
_orig_mut = DL._mut
DL._mut = lambda f, path=None: _orig_mut(f, path or DL.STATE)      # own lock (RLock), never the live one
LOGS = []
KO._log = lambda cid, kind, msg: LOGS.append((cid, kind, msg))
ok = fail = 0


def check(name, cond):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name)
    ok, fail = ok + bool(cond), fail + (not cond)


src = open(os.path.join(LIVE, "owl_app_server.py"), encoding="utf-8").read()
code = src[src.index("_TEAM_BUSY = set()"):src.index("def _reminder_tick():")]
CHATS, IMG = os.path.join(T, "chats"), os.path.join(T, "img")
os.makedirs(CHATS)
EVENTS, SPEAK = [], {"on": True}


def _chat_path(cid):
    return os.path.join(CHATS, cid + ".json")


def _chat_mut(cid, fn):
    c = json.load(open(_chat_path(cid), encoding="utf-8"))
    out = fn(c)
    json.dump(c, open(_chat_path(cid), "w", encoding="utf-8"))
    return out


def _chat_quick(cid, user, event=None, notify=False, important=False):
    EVENTS.append(event)
    if SPEAK["on"]:
        _chat_mut(cid, lambda c: c["msgs"].append({"role": "ai", "t": time.time(), "text": "here it is"}))


NS = {"os": os, "time": time, "json": json, "threading": threading, "re": re, "CHAT_IMG": IMG, "_chat_path": _chat_path,
      "_chat_mut": _chat_mut, "_chat_quick": _chat_quick, "_user_by_id": lambda u: {"id": u} if u == "u1" else None}
exec(code, NS)
NS["TEAM_ATTACH_WAIT"] = 0

# a finished errand with a picture, a pdf and a video link
from PIL import Image   # noqa: E402
pic = os.path.join(T, "fox.png")
Image.new("RGB", (40, 30), (200, 80, 20)).save(pic)
pdf = os.path.join(T, "plan.pdf")
open(pdf, "wb").write(b"%PDF-1.4 test")
json.dump({"msgs": [{"role": "user", "t": time.time() - 60, "text": "a fox please"}]}, open(_chat_path("c1"), "w"))


def job(jid, status="done", files=(), cid="c1", uid="u1", **kw):
    def f(d):
        d["jobs"][jid] = dict({"to": "muse", "type": "image_creation_editing", "t": time.time() - 600, "status": status,
                               "end_t": time.time(), "brief": "a realistic fox in snow",
                               "result": {"summary": "fox made", "findings": [], "files": list(files)},
                               "chat": {"cid": cid, "uid": uid, "delivered": False}}, **kw)
    DL._mut(f)


job("j1", files=[{"kind": "file", "local": pic, "name": "fox.png", "caption": "fox"},
                 {"kind": "file", "local": pdf, "name": "plan.pdf", "caption": ""},
                 {"kind": "link", "url": "https://example.org/v.mp4", "caption": "clip"}])
NS["_team_deliver"](DL.chat_ready()[0])
c = json.load(open(_chat_path("c1"), encoding="utf-8"))
ai = [m for m in c["msgs"] if m["role"] == "ai"][-1]
check("done: he is told in an event, the picture rides on HIS message", len(EVENTS) == 1 and "READY" in EVENTS[0]
      and ai["media"][0]["kind"] == "drawn" and os.path.isfile(os.path.join(IMG, ai["media"][0]["file"])))
check("done: other files follow as cards, the link is given to him to pass on",
      c["msgs"][-1]["role"] == "file" and c["msgs"][-1]["name"] == "plan.pdf" and "https://example.org/v.mp4" in EVENTS[0])
check("done: nothing in the event or the chat names a teammate", "muse" not in json.dumps(c).lower()
      and "muse" not in EVENTS[0].lower())
check("done: marked delivered, never brought twice", DL.chat_ready() == [])

# he stays silent: kept, tried again later (3 times at most), then closed
SPEAK["on"] = False
job("j2", files=[{"kind": "file", "local": pic, "name": "fox.png"}])
NS["_team_deliver"](DL.chat_ready()[0])
st = DL._load()["jobs"]["j2"]["chat"]
check("silent: the picture waits (tries 1, a pause before the next)", st["delivered"] is False and st["tries"] == 1)
NS["_team_tick"]()
check("silent: the 30-s tick does not re-run it inside the pause", len(EVENTS) == 2)
for n in range(2):
    NS["_team_deliver"](DL.chat_ready()[0])
check("silent: after 3 tries it is closed, not looped forever", DL.chat_ready() == [] and DL._load()["jobs"]["j2"]["chat"]["how"] == "silent")
SPEAK["on"] = True

# 12-19 (watch): his reply lands AFTER the delivery step returned -> the next round puts the picture on that reply, no
# new announcement
SPEAK["on"] = False
job("j9", files=[{"kind": "file", "local": pic, "name": "fox.png"}])
NS["_team_deliver"](DL.chat_ready()[0])
_chat_mut("c1", lambda c: c["msgs"].append({"role": "ai", "t": time.time(), "text": "the real one is here"}))
n0 = len(EVENTS)
DL._mut(lambda d: d["jobs"]["j9"]["chat"].update(try_t=0))
NS["_team_deliver"](DL.chat_ready()[0])
c = json.load(open(_chat_path("c1"), encoding="utf-8"))
late = [m for m in c["msgs"] if m.get("text") == "the real one is here"][0]
check("late reply: the picture goes on the reply he wrote meanwhile, no second announcement",
      len(EVENTS) == n0 and late.get("media") and DL._load()["jobs"]["j9"]["chat"]["delivered"])
SPEAK["on"] = True

# failed errand -> he is told to do it another way; a chat that is gone -> closed quietly
job("j3", status="expired", error={"message": "no final status"})
NS["_team_deliver"](DL.chat_ready()[0])
check("failed: he is told it did not come back and to do it another way", "DID NOT COME BACK" in EVENTS[-1] and DL.chat_ready() == [])
job("j4", uid="nobody")
n0 = len(EVENTS)
NS["_team_deliver"](DL.chat_ready()[0])
check("unknown person: closed, no message anywhere", len(EVENTS) == n0 and DL.chat_ready() == [])

# 12-19 (owner: "real image default, Kino own vector images as fallback"): his drawing when the realistic one is late or fails
import types   # noqa: E402
DRAWS = []


def _fake_make(subject, cid, lang="fr", W=None, log=None):
    DRAWS.append(subject)
    nm = "%s_draw_%d.png" % (cid, len(DRAWS))
    Image.new("RGB", (20, 20), (9, 9, 9)).save(os.path.join(IMG, nm))
    return {"kind": "drawn", "file": nm, "title": subject[:80], "w": 20, "h": 20}


sys.modules["kino_draw"] = types.SimpleNamespace(make=_fake_make)
NS.update(_rc=lambda: types.SimpleNamespace(W=None), DIR=T)
check("image teammate: found only when someone offers the realistic-image type",
      DL.image_mate({"muse": {"task_types": [{"type": DL.IMAGE_TYPE}]}}) and
      not DL.image_mate({"dot": {"task_types": [{"type": "visual_brief"}]}}))
_c2 = {"muse": {"task_types": [{"type": "image_creation_editing", "est_turnaround_min": 10}], "workload": {"open": 0}, "max_parallel": 2},
       "dot": {"task_types": [{"type": "image_generation", "est_turnaround_min": 10}], "workload": {"open": 0}, "max_parallel": 2}}
_PK = os.path.join(T, "pick.json")
_p1 = DL.image_pick(_c2, path=_PK)
_orig_mut(lambda d: d["jobs"].setdefault("jx", {"to": _p1[0], "type": _p1[1], "t": time.time(), "status": "running"}), _PK)
_p2 = DL.image_pick(_c2, path=_PK)
check("picture maker: either name counts, a tie goes to whoever made fewer, with their own type name",
      DL.image_mate({"dot": {"task_types": [{"type": "image_generation"}]}}) and _p1[0] != _p2[0]
      and dict([_p1, _p2]) == {"muse": "image_creation_editing", "dot": "image_generation"})
job("j5", status="running", t=time.time() - 1300)
DL.set_fallback("j5", "a mug on a desk", "en")
job("j7", status="running", t=time.time() - 60)
DL.set_fallback("j7", "a young one", "en")
due = [j["job_id"] for j in DL.fallback_due()]
check("late: due after 20 min, not before", due == ["j5"])
n0 = len(EVENTS)
NS["_team_fallback"](DL.fallback_due()[0])
c = json.load(open(_chat_path("c1"), encoding="utf-8"))
ai = [m for m in c["msgs"] if m["role"] == "ai"][-1]
check("late: his own drawing rides on his message, he is told it is a drawing", DRAWS == ["a mug on a desk"]
      and len(EVENTS) == n0 + 1 and "OWN DRAWING" in EVENTS[-1] and ai["media"][-1]["file"].endswith("_draw_1.png"))
check("late: drawn once, the errand stays open for the real one", [j["job_id"] for j in DL.fallback_due()] == []
      and DL._load()["jobs"]["j5"]["chat"]["delivered"] is False)
DL._mut(lambda d: d["jobs"]["j5"].update(status="done", end_t=time.time(),
                                         result={"summary": "mug", "files": [{"kind": "file", "local": pic, "name": "m.png"}]}))
NS["_team_deliver"](DL.chat_ready()[0])
check("late: the real one still comes after", "READY" in EVENTS[-1] and DL.chat_ready() == [])
job("j6", status="expired", error={"message": "no"})
DL.set_fallback("j6", "a bottle", "en")
NS["_team_fallback"](DL.fallback_due()[0])
check("failed: his drawing in its place, errand closed, no 'did not come back'", DRAWS[-1] == "a bottle"
      and "DID NOT COME BACK" not in EVENTS[-1] and DL._load()["jobs"]["j6"]["chat"]["delivered"] is True)
job("j8", status="failed")
DL.set_fallback("j8", "x", "en")
DL.fallback_taken("j8")
n0 = len(EVENTS)
DL._mut(lambda d: d["jobs"]["j7"].update(status="done", end_t=time.time()))   # keep the tick from starting threads on j7
DL.chat_delivered("j7", "test")
NS["_team_tick"]()
check("failed after the drawing went: closed quietly", len(EVENTS) == n0 and DL._load()["jobs"]["j8"]["chat"]["delivered"])

# 12-19 (owner: "Kino can't send his exact existing profile image to Muse and Dot?"): +moi / +photo hand over real pictures
os.makedirs(os.path.join(T, "static"), exist_ok=True)
Image.new("RGB", (64, 64), (0, 200, 120)).save(os.path.join(T, "static", "kino_avatar.png"))
os.makedirs(IMG, exist_ok=True)
Image.new("RGB", (30, 30), (1, 2, 3)).save(os.path.join(IMG, "their.jpg"))
_chat_mut("c1", lambda c: c["msgs"].append({"role": "image", "t": time.time(), "file": "their.jpg", "text": ""}))
_in = NS["_team_inputs"]("c1", ["+moi", "+photo"])
check("inputs: +moi = his profile picture, +photo = the last picture they sent", len(_in) == 2
      and _in[0][0].endswith("kino_avatar.png") and _in[1][0].endswith("their.jpg") and NS["_team_inputs"]("c1", []) == [])
REPO = os.path.join(T, "repo")
os.makedirs(REPO)
_pi = DL.put_inputs(REPO, _in)
check("inputs: copied into the Bridge beside the teammates' assets, re-encoded",
      [x["path"].rsplit("/", 1)[0] for x in _pi] == ["radar/assets/kino/in"] * 2
      and all(os.path.isfile(os.path.join(REPO, x["path"])) for x in _pi))

print("%d passed, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
