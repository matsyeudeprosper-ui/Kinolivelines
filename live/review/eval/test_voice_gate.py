"""offline test of kino_voice_gate (one voice before Kino speaks on his own) - 2026-12-09.
No model call, no network: robot_warm is a stub module, the judge W is a scripted stub, kino_person is a stub, every store
(config, log, missions) is a temp file, synthetic members only. time.time is never patched.
Run:  python -X utf8 review/eval/test_voice_gate.py   (from C:/Projects/KinoliveLines/live)"""
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import types

LIVE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROBOTS = os.path.join(LIVE, "robots")
sys.path.insert(0, ROBOTS)
ok = [0, 0]


def t(c, name):
    ok[0 if c else 1] += 1
    print(("ok   " if c else "FAIL ") + name, flush=True)


def stub(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


assert "robot_warm" not in sys.modules
stub("robot_warm")                                         # an empty module: no model can be called by mistake
READS = {}
stub("kino_person", _load_ro=lambda: READS)

import kino_voice_gate as VG

TMP = tempfile.mkdtemp(prefix="vg_test_")
LIVE_FILES = [os.path.join(ROBOTS, "kino_economy_config.json"), os.path.join(ROBOTS, "kino_voice_gate.jsonl")]
LIVE_MT = {p: (os.path.getmtime(p) if os.path.exists(p) else None) for p in LIVE_FILES}
VG.CONFIG = os.path.join(TMP, "cfg.json")
VG.LOG = os.path.join(TMP, "gate.jsonl")
VG.MISSIONS = os.path.join(TMP, "missions.json")


def cfg(**kw):
    with io.open(VG.CONFIG, "w", encoding="utf-8") as f:
        json.dump(kw, f)


def logs():
    if not os.path.exists(VG.LOG):
        return []
    return [json.loads(x) for x in io.open(VG.LOG, encoding="utf-8") if x.strip()]


class StubW:
    """scripted judge: answers is a list (or a function of the prompt); records every call"""
    def __init__(self, answers=None, fail=False):
        self.answers = list(answers or [])
        self.fail = fail
        self.calls = []
        self.lk = threading.Lock()

    def ask_json(self, system, user, models=(), timeout=150, log=None, **k):
        with self.lk:
            self.calls.append({"system": system, "user": user, "models": models})
            if self.fail:
                raise RuntimeError("engine down")
            a = self.answers.pop(0) if self.answers else None
        return a(user) if callable(a) else a


NOW = time.time()


def chat(*msgs, held=None):
    """msgs: (role, minutes_ago, text[, extra])"""
    M = []
    for x in msgs:
        m = {"role": x[0], "t": NOW - x[1] * 60, "text": x[2]}
        if len(x) > 3:
            m.update(x[3])
        M.append(m)
    c = {"msgs": M}
    if held:
        c["held"] = held
    return c


UID, CID, CID2 = "synth_member_a", "synth_chat_a", "synth_chat_b"
SECRET = "Synthetic-private-sentence-7731"

with io.open(VG.MISSIONS, "w", encoding="utf-8") as f:
    json.dump([{"id": "m1", "uid": UID, "cid": CID, "title": "letter draft", "status": "running", "stage": "writing"},
               {"id": "m2", "uid": UID, "cid": CID2, "title": "other chat job", "status": "running"}], f)
READS[UID] = {"read": {CID: {"moment": "personal", "mood": "moved, telling a dream", "register": "intimate"}}}

# ------------------------------------------------------------------ 0. off: nothing changes, no call
cfg()
W = StubW([{"action": "drop"}])
r = VG.before_speaking(W, UID, CID, "hello", "A THOUGHT CAME TO YOU", NOW, lambda: chat(("user", 1, "hi")))
t(r["action"] == "send" and r["text"] == "hello" and not W.calls and r["mode"] is None, "off: draft sent as today, no model call")
r = VG.before_posting_report(W, UID, CID, "m1", "report", NOW, chat(("user", 1, "hi")))
t(r["action"] == "send" and not W.calls, "off: job report sent as today, no model call")
t(VG.mode() is None, "off: absent key = off")
cfg(voice_gate="weird")
t(VG.mode() is None, "off: unknown value = off")

cfg(voice_gate="on", voice_gate_window_s=0.25, voice_gate_critical_window_s=0.05)
t(VG.mode() == "on", "on: switch read")

# ------------------------------------------------------------------ 1. stale answer after the topic moved -> rewrite
c1 = chat(("user", 10, "question about the form"), ("ai", 9, "I am looking"), ("user", 0.2, "new details about the address"))
W = StubW([lambda u: {"action": "rewrite", "text": "With the address you gave, here is the form.", "reason": "stale"}])
r = VG.before_speaking(W, UID, CID, "Here is the form for your old question.", "YOUR LOOK CAME BACK - the form", NOW - 120, lambda: c1)
t(r["action"] == "rewrite" and r["text"].startswith("With the address"), "stale: rewritten to fit the present")
u = W.calls[0]["user"]
t("NEW since the draft" in u and "new details about the address" in u, "stale: judge sees what was written after the draft")
t("letter draft" in u and "other chat job" not in u, "stale: judge sees open jobs of THIS chat only")
t("moved, telling a dream" in u, "stale: judge sees the member's moment from the read")
t(W.calls[0]["models"] == ("haiku", "sonnet"), "cheap models by default")

# ------------------------------------------------------------------ 2. own update during an emotional moment -> held
c2 = chat(("user", 2, "I dreamt of my mother last night"), ("ai", 1, "Tell me more, I am here"))
W = StubW([{"action": "hold", "hold_min": 45, "reason": "emotional_moment"}])
r = VG.before_speaking(W, UID, CID, "Gold first numbers: spread looks wide.", "INNER VOICE - your research", NOW, lambda: c2)
t(r["action"] == "hold" and r["text"] == "" and r["recheck_s"] == 2700, "emotional: own update held, re-check in 45 min")
t(r["held_texts"] == ["Gold first numbers: spread looks wide."], "emotional: held words kept for later (not lost)")
W = StubW([{"action": "hold", "hold_min": 100000}])
r = VG.before_speaking(W, UID, CID, "x", "INNER VOICE", NOW, lambda: c2)
t(r["recheck_s"] == VG.HOLD_MAX_S, "hold: re-check clamped to 6 h")
W = StubW([{"action": "hold", "hold_min": 60}])
r = VG.before_speaking(W, UID, CID, "x", "INNER VOICE", NOW - 7 * 3600, lambda: c2)
t(r["action"] == "drop", "hold: an own idea older than 6 h is dropped as stale, not held forever")

# ------------------------------------------------------------------ 3. redundant repeat -> dropped
c3 = chat(("user", 30, "where is the form?"), ("ai", 29, "Here is the link: example.org/form"), ("user", 28, "thanks"))
W = StubW([{"action": "drop", "reason": "redundant"}])
r = VG.before_speaking(W, UID, CID, "Here is the link again: example.org/form", "YOUR PROMISE - send the link", NOW, lambda: c3)
t(r["action"] == "drop" and r["text"] == "", "redundant: repeat dropped")
VG.note_said(CID2, "Just sent: the link is example.org/form")
W = StubW([{"action": "send"}])
VG.before_speaking(W, UID, CID2, "the link", "YOUR PROMISE", NOW, lambda: chat(("user", 5, "hi")))
t("Just sent: the link" in W.calls[0]["user"], "redundant: judge sees what the gate let out a moment ago (file not updated yet)")

# ------------------------------------------------------------------ 4. two corrections within the window -> one message
c4 = chat(("user", 3, "ok I will use the letter"), ("ai", 2, "Here is your letter"))
W = StubW([{"action": "merge", "text": "One fix for the letter: date and name, both corrected.", "fold": ["q0"], "reason": "merged"}])
res = {}


def go(key, draft, delay):
    time.sleep(delay)
    res[key] = VG.before_speaking(W, UID, CID, draft, "YOUR LOOK CAME BACK - check", NOW, lambda: c4)


th = [threading.Thread(target=go, args=("a", "Correction: the date is wrong.", 0)),
      threading.Thread(target=go, args=("b", "Correction: the name is misspelled.", 0.08))]
[x.start() for x in th]
[x.join(5) for x in th]
t(res.get("a", {}).get("action") == "folded" and res["a"]["text"] == "", "merge: first correction folded into the newer one")
t(res.get("b", {}).get("action") == "merge" and "both corrected" in res["b"]["text"], "merge: ONE merged message goes out")
t(len(W.calls) == 1 and "q0" in W.calls[0]["user"] and "the date is wrong" in W.calls[0]["user"],
  "merge: one model call, sees the other pending correction")

# merge with chat["held"] entries -> server learns which held items were carried
c4h = chat(("user", 3, "ok"), held=[{"t": NOW - 600, "ev": "INNER VOICE", "say": "held thought one", "owed": False},
                                    {"t": NOW - 500, "ev": "YOUR LOOK CAME BACK", "say": "held look", "owed": False}])
W = StubW([{"action": "merge", "text": "All together now.", "fold": ["h1", "bogus"]}])
r = VG.before_speaking(W, UID, CID, "new thing", "INNER VOICE", NOW, lambda: c4h)
t(r["action"] == "merge" and r["fold_held"] == [NOW - 500], "merge: carried held items reported by time; unknown ids ignored")

# ------------------------------------------------------------------ 5. critical correction before she uses the document
c5 = chat(("user", 1, "I am sending the letter now"))
W = StubW([{"action": "hold", "hold_min": 60, "reason": "better_later"}])
t0 = time.perf_counter()
r = VG.before_speaking(W, UID, CID, "Add the legal sentence before sending.", "YOUR CORRECTION", NOW, lambda: c5, critical=True)
el = time.perf_counter() - t0
t(r["action"] == "send" and r["text"] == "Add the legal sentence before sending.", "critical: hold refused, sent now")
t(el < 0.2, "critical: waits only the short critical window (%.2fs)" % el)
t(logs()[-1].get("refused") == "hold", "critical: refusal logged")
W = StubW([{"action": "drop", "matters_now": True}])
r = VG.before_speaking(W, UID, CID, "Fix before sending.", "INNER VOICE", NOW, lambda: c5)
t(r["action"] == "send", "matters_now: the judge's own flag forbids drop")
W = StubW([{"action": "rewrite", "text": "Before you send it: add the legal sentence.", "matters_now": True}])
r = VG.before_speaking(W, UID, CID, "Add the legal sentence.", "INNER VOICE", NOW, lambda: c5, critical=True)
t(r["action"] == "rewrite" and "Before you send" in r["text"], "critical: rewrite allowed (merged, natural)")
# a critical pending item the model forgot to carry rides along
p = [{"id": "p1", "text": "Paid job delivered: here is your file.", "critical": True, "t": NOW}]
W = StubW([{"action": "rewrite", "text": "Short update."}])
d = VG.decide(W, UID, CID, "update", "MISSION REPORT", NOW, c5, pending=p)
t("Paid job delivered" in d["text"] and d["fold"] == ["p1"], "critical pending: never lost even if the judge forgets it")
# job report: critical done report is never held
W = StubW([{"action": "hold", "hold_min": 30}])
r = VG.before_posting_report(W, UID, CID, "m1", "Your letter is ready.", NOW, c5, critical=True)
t(r["action"] == "send" and not VG.held_until(CID, "m1"), "report: a finished/critical report goes out")
W = StubW([{"action": "hold", "hold_min": 30, "reason": "emotional_moment"}])
r = VG.before_posting_report(W, UID, CID, "m9", "Gold numbers.", NOW, c2)
t(r["action"] == "hold" and r["recheck_s"] == 1800 and VG.held_until(CID, "m9") and not VG.held_until(CID2, "m9"),
  "report: own report held, not judged again before re-check (per chat)")
W = StubW([{"action": "merge", "text": "Two updates in one.", "fold": ["r2"]}])
r = VG.before_posting_report(W, UID, CID, "m3", "first", NOW, c3, pending=[{"id": "r2", "text": "second", "t": NOW}])
t(r["action"] == "merge" and r["fold"] == ["r2"], "report: reports of one drain merged into one message")

# ------------------------------------------------------------------ 6. owed: drop only if already answered
VG._SAID.clear()                                          # earlier scenarios sent on this chat
c6 = chat(("user", 4, "old question"), ("user", 1, "and this?"))
W = StubW([{"action": "drop", "reason": "stale"}])
r = VG.before_speaking(W, UID, CID, "answer", "YOU COULD NOT ANSWER", NOW, lambda: c6, owed=True)
t(r["action"] == "send", "owed: drop refused when their newest message has no answer yet")
c6b = chat(("user", 4, "old question"), ("user", 3, "new topic"), ("ai", 2, "answer on the new topic"))
W = StubW([{"action": "drop", "reason": "stale"}])
r = VG.before_speaking(W, UID, CID, "late answer to old question", "YOU COULD NOT ANSWER", NOW, lambda: c6b, owed=True)
t(r["action"] == "drop", "owed: stale missed answer dropped once the talk moved on and was answered")
W = StubW([{"action": "hold", "hold_min": 120}])
r = VG.before_speaking(W, UID, CID, "answer", "YOUR WORK CAME BACK", NOW, lambda: c6, owed=True)
t(r["action"] == "hold" and r["recheck_s"] == VG.OWED_HOLD_MAX_S, "owed: hold capped at 5 min")

# ------------------------------------------------------------------ 7. error fallback = today's behaviour
W = StubW(fail=True)
r = VG.before_speaking(W, UID, CID, "draft words", "INNER VOICE", NOW, lambda: c2)
t(r["action"] == "send" and r["text"] == "draft words", "error: engine down -> draft sent as written")
t(logs()[-1].get("fallback") is True and logs()[-1].get("err") == "RuntimeError", "error: fallback logged")
W = StubW([None])
r = VG.before_speaking(W, UID, CID, "draft words", "INNER VOICE", NOW, lambda: c2)
t(r["action"] == "send" and r["text"] == "draft words", "error: no answer -> draft")
W = StubW([{"action": "explode"}])
r = VG.before_speaking(W, UID, CID, "draft words", "INNER VOICE", NOW, lambda: c2)
t(r["action"] == "send", "error: unknown action -> draft")
W = StubW([{"action": "rewrite", "text": "  "}])
r = VG.before_speaking(W, UID, CID, "draft words", "INNER VOICE", NOW, lambda: c2)
t(r["action"] == "send" and r["text"] == "draft words", "error: empty rewrite -> draft")
W = StubW(fail=True)
d = VG.decide(W, UID, CID, "a", "MISSION REPORT", NOW, c2, pending=[{"id": "x", "text": "must go", "critical": True},
                                                                     {"id": "y", "text": "may wait"}])
t("must go" in d["text"] and "may wait" not in d["text"], "error: critical pending goes with the draft")
r = VG.before_speaking(W, UID, CID, "d", "INNER VOICE", NOW, lambda: (_ for _ in ()).throw(ValueError("bad chat")))
t(r["action"] == "send" and r["text"] == "d", "error: chat load crash -> draft")

# shadow: judged and logged, sent as today
cfg(voice_gate="shadow")
W = StubW([{"action": "drop", "reason": "redundant"}])
r = VG.before_speaking(W, UID, CID, "draft words", "YOUR PROMISE", NOW, lambda: c3)
t(r["action"] == "send" and r["text"] == "draft words" and r.get("would") == "drop" and len(W.calls) == 1,
  "shadow: judged (would drop) but sent as today")
t(logs()[-1]["mode"] == "shadow" and logs()[-1]["action"] == "drop", "shadow: decision logged")
W = StubW([{"action": "hold", "hold_min": 30}])
r = VG.before_posting_report(W, UID, CID, "m7", "r", NOW, c2)
t(r["action"] == "send" and not VG.held_until(CID, "m7"), "shadow: report sent as today, nothing held")
cfg(voice_gate="on", voice_gate_window_s=0.25, voice_gate_critical_window_s=0.05)

# ------------------------------------------------------------------ 8. isolation
W = StubW([lambda u: {"action": "send"}, lambda u: {"action": "send"}])
res = {}


def go2(key, cid, draft):
    res[key] = VG.before_speaking(W, UID, cid, draft, "INNER VOICE", NOW, lambda: chat(("user", 1, "hi")))


th = [threading.Thread(target=go2, args=("a", CID, "for chat a")), threading.Thread(target=go2, args=("b", CID2, "for chat b"))]
[x.start() for x in th]
[x.join(5) for x in th]
t(res["a"]["action"] == "send" and res["b"]["action"] == "send" and res["a"]["text"] == "for chat a"
  and res["b"]["text"] == "for chat b", "isolation: two chats never fold into each other")
W = StubW([{"action": "send"}])
VG.before_speaking(W, "synth_member_b", CID2, "x", "INNER VOICE", NOW, lambda: chat(("user", 1, "hi")))
t("moved, telling a dream" not in W.calls[0]["user"], "isolation: another member's read never shown")
W = StubW([{"action": "send"}])
VG.before_speaking(W, UID, CID, SECRET + " draft", "INNER VOICE - " + SECRET, NOW, lambda: chat(("user", 1, SECRET)))
raw = io.open(VG.LOG, encoding="utf-8").read()
t(SECRET not in raw and CID not in raw and UID not in raw, "isolation: log has no member text, no words, no raw ids")
t(logs()[-1]["origin"] == "INNER VOICE", "isolation: log keeps only our own event kind")
t(all((os.path.getmtime(p) if os.path.exists(p) else None) == LIVE_MT[p] for p in LIVE_FILES), "isolation: live config/log untouched")
t(sys.modules["robot_warm"].__dict__.get("ask_json") is None, "isolation: robot_warm never used")

shutil.rmtree(TMP, ignore_errors=True)
print("RESULT %s (%d ok, %d fail)" % ("OK" if not ok[1] else "FAIL", ok[0], ok[1]))
