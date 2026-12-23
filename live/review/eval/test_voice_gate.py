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
EMB = {"down": False, "calls": 0}


def fake_similar(a, B, timeout=8.0):
    """TEST-ONLY stand-in for the multilingual embedding: an item 'is in' a text when all its Kx- markers are there"""
    EMB["calls"] += 1
    if EMB["down"]:
        return None
    mk = [w.strip(".,!?:;") for w in str(a).split() if w.startswith("Kx-")]
    return [0.9 if mk and all(m in str(b) for m in mk) else 0.3 for b in B]


stub("kino_recall", similar=fake_similar)              # no embedding backend, no live cache

import kino_voice_gate as VG

TMP = tempfile.mkdtemp(prefix="vg_test_")
LIVE_FILES = [os.path.join(ROBOTS, "kino_economy_config.json"), os.path.join(ROBOTS, "kino_voice_gate.jsonl")]
LIVE_MT = {p: (os.path.getmtime(p) if os.path.exists(p) else None) for p in LIVE_FILES}
VG.CONFIG = os.path.join(TMP, "cfg.json")
VG.LOG = os.path.join(TMP, "gate.jsonl")
VG.MISSIONS = os.path.join(TMP, "missions.json")
VG.STATE = os.path.join(TMP, "state.json")
LIVE_FILES.append(os.path.join(ROBOTS, "kino_voice_gate_state.json"))
LIVE_MT[LIVE_FILES[-1]] = os.path.getmtime(LIVE_FILES[-1]) if os.path.exists(LIVE_FILES[-1]) else None
VG._spawn = lambda fn, *a, **k: fn(*a, **k)              # shadow judgement runs inline here, so it can be checked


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

cfg(voice_gate="on", voice_gate_window_s=0.25, voice_gate_critical_window_s=0.05, voice_gate_skip_trivial=False)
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
t(r["held_texts"] == ["Gold first numbers: spread looks wide."] and r["held_items"][0]["origin"].startswith("INNER VOICE"),
  "emotional: held words kept for later (not lost), with their own origin")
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
t(r["action"] == "hold" and r["recheck_s"] == VG.OWED_HOLD_MAX_S and VG.held_until(CID, "m9") and not VG.held_until(CID2, "m9"),
  "report: report held (owed: 5 min at most), not judged again before re-check (per chat)")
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
t(r["action"] == "send", "owed: drop refused while it is not VERIFIED already said (owner 12-09: owed never lost)")
c6c = chat(("user", 4, "old question"), ("ai", 3, "the answer is Kx-forty at example.org/a"), ("user", 2, "thanks"),
           ("ai", 1, "you are welcome"))
W = StubW([{"action": "drop", "reason": "redundant"}])
r = VG.before_speaking(W, UID, CID, "Kx-forty, see example.org/a", "YOU COULD NOT ANSWER", NOW, lambda: c6c, owed=True)
t(r["action"] == "drop" and logs()[-1]["verified"] == "redundant", "owed: dropped only when verified already in his messages")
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
t(r["action"] == "send" and r["text"] == "draft words" and logs()[-1]["action"] == "drop" and len(W.calls) == 1,
  "shadow: judged (would drop) but sent as today")
t(logs()[-1]["mode"] == "shadow" and logs()[-1]["action"] == "drop", "shadow: decision logged")
W = StubW([{"action": "hold", "hold_min": 30}])
r = VG.before_posting_report(W, UID, CID, "m7", "r", NOW, c2)
t(r["action"] == "send" and not VG.held_until(CID, "m7"), "shadow: report sent as today, nothing held")
cfg(voice_gate="on", voice_gate_window_s=0.25, voice_gate_critical_window_s=0.05, voice_gate_skip_trivial=False)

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
t(sys.modules["robot_warm"].__dict__.get("ask_json") is None, "isolation: robot_warm never used")

# ================================================================== 9. never-lose + cost hardening (owner 12-09)
OFF = [0.0]
HELD_EV = VG.HELD_EV
VG._now = lambda: time.time() + OFF[0]                  # the gate's own clock attribute; time.time itself untouched
VG._SAID.clear()
READS.clear()


def state():
    return json.load(io.open(VG.STATE, encoding="utf-8")) if os.path.exists(VG.STATE) else {}


def restart():
    """what a process restart leaves: only files (memory of the module is gone)"""
    VG._Q.clear()
    VG._SAID.clear()


def tn():
    return time.time() + OFF[0]


def chat_at(*msgs, held=None):
    """like chat() but on the gate's clock"""
    now = tn()
    M = []
    for x in msgs:
        m = {"role": x[0], "t": now - x[1] * 60, "text": x[2]}
        if len(x) > 3:
            m.update(x[3])
        M.append(m)
    c = {"msgs": M}
    if held:
        c["held"] = held
    return c


# ---------------------------------------------------- 9a. the model is skipped when the answer is plainly "send"
cfg(voice_gate="on", voice_gate_window_s=0.2, voice_gate_critical_window_s=0.05)
quiet = chat_at(("user", 120, "see you"), ("ai", 119, "bye for now"))
W = StubW([{"action": "drop"}])
r = VG.before_speaking(W, UID, CID, "Kx-idea a thought for later", "INNER VOICE", tn(), lambda: quiet)
t(r["action"] == "send" and not W.calls and logs()[-1]["skip"] == "quiet", "cost: quiet chat, nothing pending -> sent, no model call")
moved = chat_at(("user", 120, "see you"), ("ai", 119, "bye"), ("user", 0.1, "actually, new topic"))
W = StubW([{"action": "send"}])
VG.before_speaking(W, UID, CID, "a thought", "INNER VOICE", tn() - 60, lambda: moved)
t(len(W.calls) == 1, "cost: they wrote after the draft -> the model looks")
W = StubW([{"action": "send"}])
VG.before_speaking(W, UID, CID, "a thought", "INNER VOICE", tn(), lambda: chat_at(("user", 120, "x"), ("ai", 5, "y")))
t(len(W.calls) == 1, "cost: he spoke 5 min ago -> the model looks (repeats, streaks)")
READS[UID] = {"read": {CID: {"t": tn() - 600, "valence": -0.7, "mood": "low"}}}
W = StubW([{"action": "send"}])
VG.before_speaking(W, UID, CID, "a thought", "INNER VOICE", tn(), lambda: chat_at(("user", 40, "x"), ("ai", 39, "y")))
t(len(W.calls) == 1, "cost: the EXISTING read says low moment -> the model looks")
READS[UID] = {"read": {CID: {"t": tn() - 600, "move": "just_be_there"}}}
W = StubW([{"action": "send"}])
VG.before_speaking(W, UID, CID, "a thought", "INNER VOICE", tn(), lambda: chat_at(("user", 40, "x"), ("ai", 39, "y")))
t(len(W.calls) == 1, "cost: read says 'just be there' -> the model looks")
READS.clear()
W = StubW([{"action": "send"}])
VG.before_speaking(W, UID, CID, "the link example.org/gold again", "YOUR PROMISE", tn(),
                   lambda: chat_at(("user", 90, "x"), ("ai", 60, "here: example.org/gold")))
t(len(W.calls) == 1, "cost: the same link went out an hour ago -> the model looks (maybe a repeat)")
W = StubW([{"action": "hold"}])
r = VG.before_speaking(W, UID, CID, "Kx-fix the date is the 12th", "YOUR CORRECTION", tn(),
                       lambda: chat_at(("user", 2, "ok"), ("ai", 1, "the date is the 15th")), critical=True)
t(r["action"] == "send" and not W.calls and logs()[-1]["skip"] == "critical_unchanged", "cost: critical, nothing new -> sent, no call")
W = StubW([{"action": "send"}])
VG.before_speaking(W, UID, CID, "a thought", "INNER VOICE", tn(),
                   lambda: chat_at(("user", 120, "x"), ("ai", 119, "y"), held=[{"t": tn() - 99, "ev": "INNER VOICE", "say": "old"}]))
t(len(W.calls) == 1, "cost: something is held for this chat -> the model looks (maybe merge)")
cfg(voice_gate="shadow")
VG._SAID.clear()
W = StubW([{"action": "drop"}])
r = VG.before_speaking(W, UID, CID, "a thought", "INNER VOICE", tn(), lambda: quiet)
t(r["action"] == "send" and not W.calls and logs()[-1]["mode"] == "shadow" and logs()[-1]["skip"] == "quiet",
  "cost: shadow skips the trivial ones too (logged)")
cfg(voice_gate="on", voice_gate_window_s=0.2, voice_gate_critical_window_s=0.05, voice_gate_skip_trivial=False)
W = StubW([{"action": "send"}])
VG.before_speaking(W, UID, CID, "a thought", "INNER VOICE", tn(), lambda: quiet)
t(len(W.calls) == 1, "cost: voice_gate_skip_trivial=false -> always judged")

# ---------------------------------------------------- 9b. contained(): facts must survive, the embedding decides the rest
t(VG.contained("Kx-plumber 80 euros", "Pour ta fuite: Kx-plumber, 80 €."), "contained: facts + meaning there -> yes")
t(not VG.contained("Kx-plumber 80 euros", "Pour ta fuite: Kx-plumber, 90 €."), "contained: a number changed -> no")
t(not VG.contained("Kx-form at example.org/form", "Kx-form is ready"), "contained: the link is missing -> no")
t(VG.contained("same words here", "Before. Same   words HERE. After"), "contained: the very same words -> yes, no embedding needed")
EMB["down"] = True
t(not VG.contained("Kx-thing is done", "done: Kx-thing"), "contained: embedding down -> not verified -> no")
EMB["down"] = False
t(VG.contained("see https://www.example.org/form/ Kx-f", "Kx-f: example.org/form"), "contained: one link however it is written")
t(VG.uncarried_held([{"t": 1, "say": "Kx-look result", "owed": True}, {"t": 2, "say": "Kx-mine", "owed": False},
                     {"t": 3, "say": "Kx-other", "owed": True}], "here is Kx-other") == [1.0],
  "uncarried_held: owed held entry his words do not carry is named (own ideas left to him)")

# ---------------------------------------------------- 9c. merged item not in the merged text -> sent as written
p = [{"id": "q0", "text": "Kx-train the 8:15 gets you there by noon", "queued": True, "t": tn()}]
W = StubW([{"action": "merge", "text": "Glad it went well! Trains are sorted.", "fold": ["q0"]}])
d = VG.decide(W, UID, CID, "Kx-glad glad it went well", "INNER VOICE", tn(), quiet, pending=p, gate_mode="on")
t("8:15" in d["text"] and d["fold"] == ["q0"] and d["contain_fail"] == 1 and d["appended"] == 1,
  "merge: a folded item missing from the text is added as written (and logged)")
W = StubW([{"action": "merge", "text": "Glad! Kx-train: take the 8:15, there by noon.", "fold": ["q0"]}])
d = VG.decide(W, UID, CID, "glad", "INNER VOICE", tn(), quiet, pending=p, gate_mode="on")
t(d["text"].count("8:15") == 1 and d["fold"] == ["q0"] and d["appended"] == 0, "merge: a verified fold is not said twice")
W = StubW([{"action": "rewrite", "text": "Kx-letter is ready, have a look."}])
d = VG.decide(W, UID, CID, "Kx-letter is ready: example.org/letter.pdf", "YOUR WORK CAME BACK", tn(), moved, critical=True, gate_mode="on")
t(d["action"] == "send" and "example.org/letter.pdf" in d["text"] and d.get("kept_draft"),
  "critical rewrite that loses the link -> goes as he wrote it")
W = StubW([{"action": "rewrite", "text": "Since you moved on: Kx-letter is at example.org/letter.pdf when you need it."}])
d = VG.decide(W, UID, CID, "Kx-letter is ready: example.org/letter.pdf", "YOUR WORK CAME BACK", tn(), moved, owed=True, gate_mode="on")
t(d["action"] == "rewrite" and d["text"].startswith("Since you moved on"), "owed rewrite that keeps its content -> the rewrite goes")
p2 = [{"id": "h0", "text": "Kx-look three plumbers found", "owed": True, "t": tn()}]
W = StubW([{"action": "send"}])
d = VG.decide(W, UID, CID, "What I found: Kx-look three plumbers found, the cheapest 80", HELD_EV + " - gather", tn(), quiet,
              owed=True, pending=p2, gate_mode="on")
t(d["fold"] == ["h0"] and d["appended"] == 0, "gathered message already carrying an owed held item: carried, not repeated")

# ---------------------------------------------------- 9d. three paths at once on ONE chat
cfg(voice_gate="on", voice_gate_window_s=0.3, voice_gate_critical_window_s=0.05, voice_gate_skip_trivial=True)
VG._SAID.clear()
three = chat_at(("user", 3, "I am filling the form"), ("ai", 2, "go on"))
DRAFTS = {"own": ("Kx-gold my gold numbers look good", "INNER VOICE - research", False),
          "look": ("Kx-addr the office address is 12 rue Example", "YOUR LOOK CAME BACK - address", True),
          "promise": ("Kx-promise I said I would check the deadline: it is the 20th", "YOUR PROMISE - deadline", False)}


def run3(answer, cids=(CID,)):
    VG._SAID.clear()                                    # each run starts from a chat where none of it was said yet
    W = StubW([answer] * 4)
    res = {}

    def go3(key, cid, delay):
        time.sleep(delay)
        tx, ev, ow = DRAFTS[key]
        res[(cid, key)] = VG.before_speaking(W, UID, cid, tx + " " + cid[-1], ev, tn(), lambda: three, owed=ow)
    th = []
    for cid in cids:
        for i, key in enumerate(DRAFTS):
            th.append(threading.Thread(target=go3, args=(key, cid, 0.04 * i)))
    [x.start() for x in th]
    [x.join(10) for x in th]
    return W, res


def accounted(res, cid):
    """every draft of this chat is in the posted text or waits in held_items - and nothing of another chat is there"""
    posted = " ".join(r["text"] for (c, k), r in res.items() if c == cid and r["action"] in ("send", "rewrite", "merge"))
    held = " ".join(h["text"] for (c, k), r in res.items() if c == cid for h in r.get("held_items") or [])
    allx = posted + " " + held
    mine = all(DRAFTS[k][0].split()[0] in allx for k in DRAFTS)
    other = [c for c in (CID, CID2) if c != cid][0][-1]
    clean = all(not (DRAFTS[k][0] + " " + other) in allx for k in DRAFTS)
    return mine and clean, posted, held


W, res = run3(lambda u: {"action": "merge", "text": "Kx-promise the deadline is the 20th, and Kx-gold numbers look good.",
                         "fold": ["q0"]})
leaders = [k for k, r in res.items() if r["action"] != "folded"]
ok3, posted, held = accounted(res, CID)
t(len(leaders) == 1 and len(W.calls) == 1, "3 paths, one chat: one leader, one model call")
t(ok3 and "12 rue Example" in posted, "3 paths, one chat: every draft posted or held; the owed look is in the message")
t(not state().get("queue"), "3 paths, one chat: the restart-safe queue is empty once decided")
W, res = run3(lambda u: {"action": "send"})
ok3, posted, held = accounted(res, CID)
t(ok3 and "12 rue Example" in posted and held, "3 paths, model says 'send' the lead only: owed one added, the own one waits (held)")
t(any(r["action"] == "merge" for r in res.values()), "3 paths: words added to a 'send' come back as merge (the server posts the gate's text)")
W, res = run3(lambda u: {"action": "drop", "reason": "not_worth_it"})
ok3, posted, held = accounted(res, CID)
t(ok3 and "12 rue Example" in posted, "3 paths, model drops: the owed look still goes, the rest waits or is archived")
W, res = run3(None)
ok3, posted, held = accounted(res, CID)
t(ok3 and all(DRAFTS[k][0].split()[0] in posted for k in DRAFTS), "3 paths, engine down: all three go, as today")

# ---------------------------------------------------- 9e. three paths at once on TWO chats
VG._SAID.clear()
W, res = run3(lambda u: {"action": "merge", "text": "Kx-promise and Kx-gold (one message).", "fold": ["q0", "q1"]},
              cids=(CID, CID2))
oka = accounted(res, CID)[0]
okb = accounted(res, CID2)[0]
t(len([k for k, r in res.items() if r["action"] != "folded"]) == 2 and len(W.calls) == 2,
  "3 paths x 2 chats: one leader and one call per chat")
t(oka and okb, "3 paths x 2 chats: every draft accounted for, nothing crosses chats")

# ---------------------------------------------------- 9f. a crash/restart while drafts settle
cfg(voice_gate="on", voice_gate_window_s=0.8, voice_gate_critical_window_s=0.05, voice_gate_skip_trivial=False)
W = StubW([{"action": "send"}])
res = {}
th = threading.Thread(target=lambda: res.setdefault("x", VG.before_speaking(W, UID, CID2, "Kx-settling words", "YOUR LOOK CAME BACK",
                                                                               tn(), lambda: three, owed=True)))
th.start()
time.sleep(0.3)
snap = dict(state().get("queue") or {})
t(len(snap) == 1 and list(snap.values())[0]["text"] == "Kx-settling words", "restart: a settling draft is on disk while it waits")
th.join(5)
t(not state().get("queue"), "restart: and leaves the disk once decided")
VG._q_put(CID2, UID, {"qid": "synthetic.1", "text": "Kx-crashed draft", "origin": "YOUR WORK CAME BACK - x", "t": tn(),
                      "critical": True, "owed": False})
restart()
rq = VG.recover_queued()
t(len(rq) == 1 and rq[0]["text"] == "Kx-crashed draft" and not state().get("queue"), "restart: recover_queued hands it back once")
he = VG.held_entry(rq[0])
t(he["owed"] and he["critical"] and he["say"] == "Kx-crashed draft", "restart: recovered critical draft becomes an owed+critical held entry")
t(VG._held_pending({"held": [he]})[0]["critical"], "restart: a critical held entry stays critical when judged again")

# ---------------------------------------------------- 9g. restart between hold and recheck (job report)
cfg(voice_gate="on", voice_gate_window_s=0.2, voice_gate_critical_window_s=0.05, voice_gate_skip_trivial=False)
emo = chat_at(("user", 2, "I dreamt of my mother"), ("ai", 1, "I am here"))
W = StubW([{"action": "hold", "hold_min": 30, "reason": "emotional_moment"}])
r = VG.before_posting_report(W, UID, CID, "mR:1", "Kx-report first numbers", tn(), emo)
t(r["action"] == "hold" and r["recheck_s"] == VG.OWED_HOLD_MAX_S, "report: a job report is owed -> held 5 min at most")
restart()
t(VG.held_until(CID, "mR:1"), "report: the hold survives a restart (not judged again too early)")
OFF[0] += 400
t(not VG.held_until(CID, "mR:1"), "report: after the re-check time it is judged again")
W = StubW([{"action": "hold", "hold_min": 30}, {"action": "hold", "hold_min": 30}, {"action": "drop", "reason": "stale"}])
r2 = VG.before_posting_report(W, UID, CID, "mR:1", "Kx-report first numbers", tn() - 400, emo)
OFF[0] += 400
restart()
r3 = VG.before_posting_report(W, UID, CID, "mR:1", "Kx-report first numbers", tn() - 800, emo)
t(r2["action"] == "hold" and r3["action"] == "send" and logs()[-1]["refused"] == "hold_cap",
  "report: held twice, the third look sends it (hold cap survives the restart)")
W = StubW([{"action": "drop", "reason": "stale"}])
r = VG.before_posting_report(W, UID, CID, "mR:2", "Kx-never said before", tn(), emo)
t(r["action"] == "send", "report: a job report is never dropped unless verified already said")

# ---------------------------------------------------- 9h. context change between draft and send
VG._SAID.clear()
tc = tn()
c_before = chat_at(("user", 5, "can you find the form?"), ("ai", 4, "looking"))
c_after = chat_at(("user", 5, "can you find the form?"), ("ai", 4, "looking"), ("user", 0.05, "forget it, how was your day?"))
W = StubW([lambda u: {"action": "rewrite", "text": "Before I forget, Kx-form is at example.org/form - and my day was calm!"}
           if "NEW since the draft" in u else {"action": "send"}])
r = VG.before_speaking(W, UID, CID, "Kx-form here: example.org/form", "YOUR LOOK CAME BACK - form", tc - 30, lambda: c_after, owed=True)
t(r["action"] == "rewrite" and "example.org/form" in r["text"] and "NEW since the draft" in W.calls[0]["user"],
  "topic changed: the judge sees the new message, the owed link survives the rewrite")

# ---------------------------------------------------- 9i. late research after the member moved on
late = chat_at(("user", 60, "check the gold price?"), ("ai", 59, "on it"), ("user", 20, "other subject now"),
               ("ai", 19, "sure, about that..."))
W = StubW([{"action": "drop", "reason": "stale"}])
r = VG.before_speaking(W, UID, CID, "Kx-goldprice gold is 2400 today", "YOUR LOOK CAME BACK - gold", tn() - 30, lambda: late, owed=True)
t(r["action"] == "send" and logs()[-1]["refused"] == "drop", "late result: the model says stale, but it is owed and not said -> it goes")
W = StubW([{"action": "hold", "hold_min": 120, "reason": "busy_with_task"}])
r = VG.before_speaking(W, UID, CID, "Kx-goldprice gold is 2400 today", "YOUR LOOK CAME BACK - gold", tn() - 31, lambda: late, owed=True)
t(r["action"] == "hold" and r["recheck_s"] == 300 and r["held_items"][0]["owed"], "late result: or waits 5 min, owed, in chat['held']")

# ---------------------------------------------------- 9j. emotional moment: his own news held, released later (restart between)
CHATF = os.path.join(TMP, "chat_emo.json")
emo_chat = chat_at(("user", 2, "my father is in hospital"), ("ai", 1, "I am so sorry, I am here"))
READS[UID] = {"read": {CID: {"t": tn() - 60, "valence": -0.8, "mood": "worried"}}}
W = StubW([{"action": "hold", "hold_min": 45, "reason": "emotional_moment"}])
r = VG.before_speaking(W, UID, CID, "Kx-news I finished my gold study!", "INNER VOICE - your news", tn(), lambda: emo_chat)
t(r["action"] == "hold" and r["recheck_s"] == 2700 and r["text"] == "", "emotional: his own news held 45 min")
for hi in r["held_items"]:                                # what the server does with it (chat file = the store)
    emo_chat.setdefault("held", []).append(VG.held_entry(hi))
io.open(CHATF, "w", encoding="utf-8").write(json.dumps(emo_chat))
restart()
OFF[0] += 2800
back = json.load(io.open(CHATF, encoding="utf-8"))
t(len(back.get("held") or []) == 1 and "Kx-news" in back["held"][0]["say"], "emotional: the held news is in the chat file after a restart")
back["msgs"].append({"role": "user", "t": tn() - 1200, "text": "he is better now, thanks"})
back["msgs"].append({"role": "ai", "t": tn() - 1190, "text": "so glad"})
READS[UID] = {"read": {CID: {"t": tn() - 1100, "valence": 0.4, "mood": "relieved"}}}
W = StubW([{"action": "send"}])
r = VG.before_speaking(W, UID, CID, "Glad he is better. Kx-news by the way, I finished my gold study!",
                       HELD_EV + " - gather", tn(), lambda: back, owed=True)
t(r["action"] == "send" and r["fold_held"] == [back["held"][0]["t"]] and r["text"].count("Kx-news") == 1,
  "emotional: released later in one message; the held entry is reported carried (server clears it)")

# ---------------------------------------------------- 9k. drops are archived, owed queued items survive a drop, crash keeps all
cfg(voice_gate="on", voice_gate_window_s=0.2, voice_gate_critical_window_s=0.05, voice_gate_skip_trivial=False)
W = StubW([{"action": "drop", "reason": "redundant"}])
r = VG.before_speaking(W, UID, CID2, "Kx-dup the same thing again " + SECRET, "INNER VOICE", tn(), lambda: c3)
t(r["action"] == "drop" and any("Kx-dup" in x["text"] for x in VG.dropped(CID2)), "drop: archived 7 days in the state (recoverable)")
t(SECRET not in io.open(VG.LOG, encoding="utf-8").read(), "drop: the log still has no words")
p = [{"id": "q0", "text": "Kx-owedq the answer they wait for", "owed": True, "queued": True, "t": tn()}]
W = StubW([{"action": "drop", "reason": "not_worth_it"}])
d = VG.decide(W, UID, CID2, "Kx-mine an idea", "INNER VOICE", tn(), c3, pending=p, gate_mode="on")
t(d["action"] == "rewrite" and "Kx-owedq" in d["text"] and "Kx-mine" not in d["text"], "drop with an owed queued draft: the owed one still goes")
orig_decide = VG.decide
VG.decide = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
res = {}
th = [threading.Thread(target=lambda k=k, d=d: res.setdefault(k, VG.before_speaking(StubW(), UID, CID, d, "INNER VOICE", tn(), lambda: c3)))
      for k, d in (("a", "Kx-c1 first"), ("b", "Kx-c2 second"))]
th[0].start()
time.sleep(0.05)
th[1].start()
[x.join(5) for x in th]
VG.decide = orig_decide
allt = " ".join(x["text"] for x in res.values())
t("Kx-c1" in allt and "Kx-c2" in allt and not state().get("queue"), "crash in the judgement: every draft taken goes out, as today")
t(sorted(x["action"] for x in res.values()) == ["folded", "merge"], "crash: the leader says merge, so the server posts the joined words")

# ------------------------------- 12-23: owed draft merged while the embedding does not answer -> never said twice
p = [{"id": "q0", "text": "Kx-reg nothing new on the register", "queued": True, "t": tn()}]
W = StubW([{"action": "merge", "text": "Small blocker: Kx-blk job missing for 13 days. Kx-reg nothing new on the register.",
            "fold": ["q0"]}])
EMB["down"] = True
EMB["calls"] = 0
d = VG.decide(W, UID, CID, "Kx-blk small blocker, the job is missing, 13 days", "YOUR FINDINGS WAITING", tn(), quiet,
              owed=True, pending=p, gate_mode="on")
EMB["down"] = False
t(d["text"].count("13") == 1 and d["text"].startswith("Kx-blk small blocker") and d.get("unverified") is True,
  "unverifiable merge of an owed draft: the draft as written goes, not new words + the draft")
t(EMB["calls"] >= 2, "unverifiable: the meaning check was retried once before giving up")
calls = []
_old = VG._similar
VG._similar = lambda a, B, timeout=4.0: (calls.append(timeout), None if len(calls) == 1 else [0.9] * len(B))[1]
t(VG.contained3("Kx-a done", "Kx-a is done now") is True and calls[-1] >= 10, "contained3: busy first, longer retry answers")
VG._similar = lambda a, B, timeout=4.0: None
t(VG.contained3("Kx-a done", "Kx-a is done now") is None and VG.contained("Kx-a done", "Kx-a is done now") is False,
  "contained3: no answer -> None; contained() keeps 'no' for every other caller")
VG._similar = _old
p = [{"id": "q0", "text": "Kx-reg nothing new", "queued": True, "t": tn()}]
W = StubW([{"action": "merge", "text": "Glad! Trains are sorted. Kx-reg nothing new.", "fold": ["q0"]}])
d = VG.decide(W, UID, CID, "Kx-glad 8:15 train", "INNER VOICE", tn(), quiet, owed=True, pending=p, gate_mode="on")
t("8:15" in d["text"] and "Glad!" in d["text"] and d["appended"] == 1,
  "verified missing (embedding up): merged words + the draft, as before")
t(all((os.path.getmtime(p) if os.path.exists(p) else None) == LIVE_MT[p] for p in LIVE_FILES), "isolation: live config/log/state untouched")
shutil.rmtree(TMP, ignore_errors=True)
print("RESULT %s (%d ok, %d fail)" % ("OK" if not ok[1] else "FAIL", ok[0], ok[1]))
