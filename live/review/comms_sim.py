"""2026-12-12 communication programme - validation harness (synthetic people, temp stores, own lock, NO model calls).

Drives the real code paths of kino_missions (update / hold_at_delivery / report_landed / report_failed / reconcile_held /
person_now / chat_line) and kino_voice_gate.delivery_plan through a small delivery loop that mirrors the app's
(plan -> owe | wait | go -> land by rid -> push or not). Each scenario measures: messages landed, phone rings, duplicates,
owed words lost, commitments missed. Run: python -X utf8 review/comms_sim.py
"""
import json
import os
import sys
import tempfile
import threading
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "robots"))
for _stub in ("kino_skills", "kino_wisdom", "kino_crawl", "kino_commit"):     # closing a job must not start model work
    _m = types.ModuleType(_stub)
    _m.distill_bg = _m.experience = _m.job_outcome = lambda *a, **k: None
    _m.latest = lambda *a, **k: None
    sys.modules[_stub] = _m
import kino_missions as K
import kino_voice_gate as V

TMP = tempfile.mkdtemp(prefix="comms_sim_")
os.makedirs(os.path.join(TMP, "chats"))
os.makedirs(os.path.join(TMP, "chat_memory"))
K.HERE = V.HERE = TMP
K.STORE = os.path.join(TMP, "missions.json")
K.OUTBOX = os.path.join(TMP, "out.json")
K.INFLIGHT = K.OUTBOX + ".inflight"
K._LK = threading.RLock()                       # never the live store lock
K._in_their_lang = lambda t, l: t               # no translation call
K._replan = lambda *a, **k: None


class World:
    def __init__(self, name, prefs=None, hour=14):
        self.uid, self.cid = "synth_" + name, "synthchat_" + name
        self.hour = hour
        self.rings = 0
        self.landed = []
        self.chat = {"uid": self.uid, "app": "kinochat", "msgs": [], "seen_t": 0}
        if prefs:
            json.dump({"prefs": prefs}, open(os.path.join(TMP, "chat_memory", self.uid + ".json"), "w"))
        self.save()

    def save(self):
        json.dump(self.chat, open(os.path.join(TMP, "chats", self.cid + ".json"), "w"))

    def job(self, what, **kw):
        mid = "m" + os.urandom(4).hex()
        D = K._load()
        D["missions"].append(dict({"id": mid, "uid": self.uid, "cid": self.cid, "what": what, "status": "working", "log": [],
                                   "t": time.time(), "plan": ["a", "b", "c"], "step": 0}, **kw))
        K._save(D)
        return mid

    def user_says(self, text):
        self.chat["msgs"].append({"role": "user", "t": time.time(), "text": text})
        self.chat["seen_t"] = time.time()
        self.save()

    def opens(self):
        self.chat["seen_t"] = time.time()
        self.save()

    def deliver(self, fail=False):
        """the app's loop, in small: newest per job, plan, owe/wait/go, land by rid, ring or not"""
        Q = K.drain()
        nw = {}
        for q in Q:
            k = q["mid"] if q.get("status") != "done" else id(q)
            if q.get("status") == "done" or k not in nw or q["t"] >= nw[k]["t"]:
                nw[k] = q
        for q in nw.values():
            M = [m for m in self.chat["msgs"] if m["role"] in ("user", "ai")]
            lu = max([m["t"] for m in M if m["role"] == "user"] or [0])
            quiet = self.hour >= 22 or self.hour < 8
            R = V.reach_prefs(self.uid)
            if R.get("quiet"):
                a, b = R["quiet"]
                quiet = (a <= self.hour < b) if a < b else (self.hour >= a or self.hour < b)
            busy = len([m for m in M if m["role"] == "ai" and m["t"] > max(lu, time.time() - 1800)]) >= 2
            unseen = any(m["role"] == "ai" and m["t"] > max(self.chat.get("seen_t") or 0, lu) for m in M)
            pl = V.delivery_plan(q, K.get(q["mid"]) or {}, quiet=quiet, busy=busy, unseen=unseen, updates=R["updates"],
                                 night_urgent=R["night_urgent"], morning_in_s=((8 - self.hour) % 24) * 3600,
                                 now_count=max(0, K.now_count(self.uid) - 1) if q.get("now") else 0)
            if pl["act"] == "owe" and K.hold_at_delivery(q):
                continue
            if pl["act"] == "wait":
                K.requeue(q)
                continue
            if fail:
                q["tries"] = int(q.get("tries") or 0) + 1
                if q["tries"] <= 5:
                    K.requeue(q)
                else:
                    K.report_failed(q)
                continue
            self.chat["msgs"].append({"role": "ai", "t": time.time(), "text": q["text"], "mission": q["mid"], "rid": q.get("rid")})
            self.save()
            self.landed.append(q["text"])
            K.report_landed(q)
            if pl["push"]:
                self.rings += 1
        K.done()

    def owed(self):
        return [h for m in K._load()["missions"] if m["cid"] == self.cid for h in m.get("held_tells") or []]

    def dupes(self):
        T = [m["text"] for m in self.chat["msgs"] if m["role"] == "ai"]
        return len(T) - len(set(T))


R = []
NEWS = ["the bakery on Rue Haute answered and can do Saturday", "two plumbers replied, one is free tomorrow morning",
        "the venue sent a floor plan with forty seats", "I compared five phone plans and two stand out",
        "the printer quoted a price for the flyers", "a hotel near the station has a quiet room left",
        "the tax office form needs one more signature", "your old supplier stopped making that model",
        "I found the train that avoids the strike", "the photographer can come an hour earlier",
        "the garden centre has the olive tree in stock", "the second landlord wants to visit on Monday",
        "the translation of chapter two is checked", "I listed the three cheapest flights to Lisbon",
        "the bank replied about the card limit", "the shop window measures were wrong, I fixed them",
        "the court date moved to the fourteenth", "the insurer refuses the claim unless we send photos today",
        "the concert sold out but resale tickets just opened", "the visa office wants your passport scan by noon",
        "the moving van is cancelled, I need another"]


def news():
    return NEWS.pop(0)


def age(w, sec):
    """time passes: everything in their chat moves into the past"""
    for m in w.chat["msgs"]:
        m["t"] -= sec
    w.chat["seen_t"] = (w.chat.get("seen_t") or 0) - sec
    w.save()


def check(name, ok, detail):
    R.append((name, bool(ok), detail))


# 1. away two days, 4 jobs, 3 ordinary updates each -> nothing piles up; on return ONE message carries all of it
w = World("away")
w.user_says("hi")
J = [w.job("job %d" % i) for i in range(4)]
K.update(J[0], tell="I started on all four of your errands")
w.deliver()                                     # the first lands (they had just written)
for r in range(3):
    for i, mid in enumerate(J):
        K.update(mid, tell=news(), step=r + 1)
    w.deliver()
    age(w, 6 * 3600)
away_landed = len(w.landed) - 1
owed_n = len([h for h in w.owed() if h.get("state") == "pending"])
w.opens()
due_back = {m["id"] for m in K.held_back_due()}
K.update(J[0], tell="While you were away: (all four jobs, together)", held_said=True)
w.deliver()
check("absence: no pile while away", away_landed == 0, "%d landed while away, %d words owed" % (away_landed, owed_n))
check("absence: ONE job wakes on return (covers all, 12-16)", len(due_back) == 1 and due_back <= set(J), "%d of 4 woke" % len(due_back))
check("absence: one message on return carries all", len(w.landed) == 2 and not w.owed(),
      "%d messages total, %d still owed" % (len(w.landed), len(w.owed())))
check("absence: no duplicates", w.dupes() == 0, "%d dupes" % w.dupes())

# 2. urgent discovery at night: his "now" lands; rings only if it cannot wait for morning (or they said so)
w = World("night", hour=2)
w.user_says("thanks")
a = w.job("a")
b = w.job("b", by=time.time() + 2 * 3600)
c = w.job("c")
K.update(a, tell="ordinary night progress on the guest list", step=1)
w.deliver()
K.update(c, tell="found a cheaper flight - the price goes up at 9", now_=True)
w.deliver()
r1 = w.rings
K.update(b, tell="the shop closes at 4 - I need your yes before then", now_=True)
w.deliver()
check("night: ordinary progress kept", any(h["kind"] == "progress" for h in w.owed()), "owed %d" % len(w.owed()))
check("night: urgent lands silently when it can wait for morning", r1 == 0 and any("cheaper" in x for x in w.landed),
      "rings %d" % r1)
check("night: urgent with a deadline before morning rings", w.rings == 1, "rings %d" % w.rings)

# 3. failed delivery + restart recovery: owed words never lost
w = World("fail")
w.user_says("hi")
m = w.job("x")
K.update(m, tell="ordinary", step=1)
w.chat["msgs"].append({"role": "ai", "t": time.time(), "text": "unread"}); w.save()
w.deliver()                                     # held: unseen
K.update(m, tell="carrying the owed words", held_said=True)
for _ in range(7):
    w.deliver(fail=True)
st1 = [h.get("state") for h in w.owed()]
K.update(m, tell="carrying again", held_said=True)
# a restart: the report is lost from the outbox, the words stay queued
for f in (K.OUTBOX, K.INFLIGHT):
    if os.path.exists(f):
        os.remove(f)
D = K._load()
for x in D["missions"]:
    for h in x.get("held_tells") or []:
        if h.get("state") == "queued":
            h["qt"] = time.time() - 1000
K._save(D)
K.reconcile_held()
st2 = [h.get("state") for h in w.owed()]
check("failed delivery: words owed again after give-up", st1 and all(s == "pending" for s in st1), str(st1))
check("restart: lost report -> words owed again", st2 and all(s == "pending" for s in st2), str(st2))

# 4. an important word of his is not erased by ordinary progress that lands later
w = World("keep")
w.user_says("hi")
m = w.job("y")
w.chat["msgs"].append({"role": "ai", "t": time.time(), "text": "unread"}); w.save()
K.update(m, tell="WARNING: the landlord wants an answer by Friday", later=True)
K.update(m, tell="ordinary step", step=1)
w.deliver()
w.opens()
w.user_says("ok")
K.update(m, tell="another ordinary step", step=2)
w.deliver()
check("important not superseded by progress", any("landlord" in h["text"] for h in w.owed()),
      "%d owed: %s" % (len(w.owed()), [h["text"][:20] for h in w.owed()]))
pn = K.person_now(w.cid)
check("desk sees the owed warning", "landlord" in pn, "person_now has it" if "landlord" in pn else "missing")
ob = K.owed_brief(w.cid)
check("inner voice sees the owed warning (one voice)", "landlord" in ob, ob[:90])

# 5. completed job: the final report lands, its owed words are told, the done report always goes (even when busy)
w = World("done")
w.user_says("hi")
m = w.job("z")
w.chat["msgs"] += [{"role": "ai", "t": time.time(), "text": "a"}, {"role": "ai", "t": time.time(), "text": "b"}]; w.save()
K.update(m, tell="step news", step=1)
w.deliver()
K.update(m, tell="All done - here is your list.", status="done")
w.deliver()
check("completed: final report lands despite pacing", any("All done" in x for x in w.landed), str(w.landed))
check("completed: nothing left owed", not w.owed(), "%d owed" % len(w.owed()))

# 6. preferences: finished-only person gets no progress bubbles even while present; confirmed vs assumed shows
w = World("pref", prefs={"updates": "finished", "reach_src": {"updates": "told you 2026-12-12"}})
w.user_says("only tell me when it is done")
m = w.job("p")
K.update(m, tell="progress 1", step=1)
w.deliver()
check("prefs: finished-only keeps progress", not w.landed and w.owed(), "%d landed" % len(w.landed))
rt = V.reach_text(w.uid)
check("prefs: confirmed vs assumed visible", "CONFIRMED" in rt and "assumed" in rt, rt[:120])
check("prefs: #joindre parse", V.parse_reach("updates=milestones night_urgent=no quiet=23-7") ==
      {"updates": "milestones", "night_urgent": "no", "quiet": [23, 7]}, "")

# 7. return with an unrelated question: the chat sees the owed words, told to answer first
w = World("unrelated")
w.user_says("hi")
m = w.job("q")
w.chat["msgs"].append({"role": "ai", "t": time.time(), "text": "unread"}); w.save()
K.update(m, tell="found two plumbers", step=1)
w.deliver()
w.user_says("what is the capital of Peru?")
cl = K.chat_line(w.uid)
check("unrelated return: chat sees owed words + answers first", "found two plumbers" in cl and "answer that first" in cl, "")

# 8. "now" safeguard: past 3 a day it lands without ringing
w = World("habit")
w.user_says("hi")
m = w.job("h")
for i in range(5):
    K.update(m, tell=news(), now_=True)
    w.deliver()
    w.user_says("ok %d" % i)
check("'now' safeguard: max 3 rings a day", w.rings == 3 and len(w.landed) == 5, "rings %d, landed %d" % (w.rings, len(w.landed)))

ok = sum(1 for x in R if x[1])
for n, g, d in R:
    print("%s  %-55s %s" % ("PASS" if g else "FAIL", n, d))
print("COMMS SIM: %d/%d pass (model calls: 0)" % (ok, len(R)))
sys.exit(0 if ok == len(R) else 1)
