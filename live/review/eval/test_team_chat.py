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

# failed errand -> he is told to do it another way; a chat that is gone -> closed quietly
job("j3", status="expired", error={"message": "no final status"})
NS["_team_deliver"](DL.chat_ready()[0])
check("failed: he is told it did not come back and to do it another way", "DID NOT COME BACK" in EVENTS[-1] and DL.chat_ready() == [])
job("j4", uid="nobody")
n0 = len(EVENTS)
NS["_team_deliver"](DL.chat_ready()[0])
check("unknown person: closed, no message anywhere", len(EVENTS) == n0 and DL.chat_ready() == [])

print("%d passed, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
