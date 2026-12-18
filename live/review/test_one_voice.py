"""2026-12-18 ONE VOICE - concurrency evidence for kino_mail's coordination layer (owner review of 26477837).

Synthetic data only: a temp store, its own lock, a fake mailbox (no real address, nothing leaves the machine), the real
send() / send_now() / standing() / rel_version() code. Each scenario prints PASS/FAIL; the summary goes to
review/one_voice_evidence.txt.

    python -X utf8 review/test_one_voice.py
"""
import email.utils
import json
import os
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "robots"))
import kino_mail as KM  # noqa: E402

TMP = tempfile.mkdtemp(prefix="onevoice_")
KM.STORE = os.path.join(TMP, "kino_mail.json")
KM._LK = threading.RLock()                       # own locks - never the live ones
KM.VSTORE = os.path.join(TMP, "kino_onevoice.json")
KM._VLK = threading.RLock()
BOX = {"outbox": [], "inbox": []}
BOXLK = threading.Lock()
SENT = []                                        # every hand-over to the fake SMTP
FAIL = {"mode": ""}                              # "", "raise", "uncertain"
DELAY = {"s": 0.0}
CHAT = {}                                        # addr -> last member chat time
ONLINE = {}


def _copy(folder, who, subject, text, t=None):
    with BOXLK:
        BOX[folder].append({("to" if folder == "outbox" else "from"): who, "subject": subject, "text": text,
                            "date": email.utils.formatdate(t or time.time(), localtime=True)})


def fake_send_one(to, subject, body, why="", files=None, checked="", seen_thread=True, owner_asked_t=0.0):
    a = email.utils.parseaddr(to)[1].lower()
    if DELAY["s"]:
        time.sleep(DELAY["s"])
    if FAIL["mode"] == "raise":
        raise OSError("smtp down")
    if FAIL["mode"] == "uncertain":
        return {"ok": False, "why": "UNCERTAIN - the connection broke during hand-over"}
    KM.send_now(to, subject, body)
    return {"ok": True, "sent": True}


def fake_raw(to, subject, body, image=None, link=None, files=None):
    a = email.utils.parseaddr(to)[1].lower()
    SENT.append((time.time(), a, subject, body))
    _copy("outbox", a, subject, body)
    return True


KM._send_one = fake_send_one
KM._send_now_raw = fake_raw
KM._copies = lambda folder: list(BOX.get(folder) or [])
KM._member_chat_last = lambda a: CHAT.get(a, 0.0)
KM._online_last = lambda a: ONLINE.get(a, 0.0)
KM.thread_with = lambda a, mine=None, **k: "\n".join("%s %s" % (x.get("subject"), x.get("text")) for f in ("outbox", "inbox")
                                                     for x in BOX[f] if KM._is(x.get("to") or x.get("from"), a))
KM._mine = lambda: set()
KM.member_uid = lambda a: {"m1@example.org": "m1"}.get(a, "")

R = []


def check(name, ok, detail=""):
    R.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + ((" - " + detail) if detail else ""))


def reset():
    for f in (KM.STORE, KM.VSTORE):
        if os.path.exists(f):
            os.remove(f)
    for k in BOX:
        BOX[k].clear()
    SENT.clear()
    FAIL["mode"] = ""
    DELAY["s"] = 0.0
    CHAT.clear()
    ONLINE.clear()


def sitting_send(sit, seen, to, subject, body, covers=None):
    """what kino_work does: send with the version this sitting read; keep the version the answer gives"""
    r = KM.send(to, subject, body, sit=sit, seen_v=seen.get(to), covers=covers)
    if r.get("v") is not None:
        seen[to] = float(r["v"])
    return r


A = "client.a@example.com"

# 1 - two sittings, same person, at the same moment: both work, never two letters crossing, nothing lost
reset()
_copy("inbox", A, "Quote", "Hello, how much for a site?", time.time() - 3600)
s1, s2 = {}, {}
sitting_send("S1", s1, A, "Re: Quote", "x")     # first read
sitting_send("S2", s2, A, "Re: Quote", "x")
DELAY["s"] = 1.5
out = {}
t1 = threading.Thread(target=lambda: out.__setitem__("1", sitting_send("S1", s1, A, "Re: Quote", "Price is 49 EUR, one page.")))
t2 = threading.Thread(target=lambda: out.__setitem__("2", sitting_send("S2", s2, A, "Re: Quote", "Price is 59 EUR with a form.")))
t1.start(); time.sleep(0.2); t2.start(); t1.join(); t2.join()
DELAY["s"] = 0.0
sent_bodies = [x[3] for x in SENT]
loser = out["2"] if out["1"].get("sent") else out["1"]
check("1 same person, two sittings at once: one letter goes", len(SENT) == 1, "sent=%d" % len(SENT))
check("1 the second is not lost: it is shown what the first said, or queued", ("since you read" in str(loser.get("why")) and
      "Price is 49" in str(loser.get("why"))) or loser.get("queued"), str(loser.get("why"))[:120])
# the second sitting, having now read it, folds and writes ONE coherent letter
r = sitting_send("S2", s2, A, "Re: Quote", "Small correction to my last mail: with the contact form it is 59 EUR.")
check("1 after reading, the second sitting may send", r.get("sent"), str(r.get("why"))[:100])

# 2 - conflicting offers prepared in parallel: the later one must see the earlier (prepared, not sent) and fold it
reset()
_copy("inbox", A, "Logo", "Can you do a logo?", time.time() - 600)
s1, s2 = {}, {}
sitting_send("S1", s1, A, "Re: Logo", "x"); sitting_send("S2", s2, A, "Re: Logo", "x")
KM._vmut(lambda d: KM._intent_put(d, A, "S1", "Re: Logo", "Logo for 29 EUR, 2 drafts.", "pending", "claim busy"))
r = sitting_send("S2", s2, A, "Re: Logo", "Logo for 39 EUR, 3 drafts.")
check("2 a parallel prepared offer stops the other one", not r.get("sent") and "29 EUR" in str(r.get("why")), str(r.get("why"))[:140])
pid = KM.intents_for(A)[0]["id"]
r = sitting_send("S2", s2, A, "Re: Logo", "Logo: 3 drafts for 39 EUR (supersedes the 29 EUR idea).", covers=[pid])
st = {x["id"]: x["state"] for x in KM._vload().get("intents")}
check("2 one letter, the other folded into it", r.get("sent") and st.get(pid) == "folded" and len(SENT) == 1, json.dumps(st))

# 3 - new information arrives while a letter is being prepared
reset()
_copy("inbox", A, "Site", "Need a site.", time.time() - 900)
s1 = {}
sitting_send("S1", s1, A, "Re: Site", "x")
time.sleep(1.2)
_copy("inbox", A, "Re: Site", "Actually forget it, we went with someone else.", time.time())
r = sitting_send("S1", s1, A, "Re: Site", "Great, here is my offer: 59 EUR.")
check("3 their reply during preparation: not sent, shown the reply", not r.get("sent") and "someone else" in str(r.get("why")),
      str(r.get("why"))[:120])
time.sleep(1.1)
_copy("inbox", A, "Re: Site", "", 0)  # noise line ignored (date 0)
BOX["inbox"].pop()

# 4 - incoming reply during a long mission: the claim is held only around the hand-over, so another sitting answers at once
reset()
_copy("inbox", A, "Help", "Are you there?", time.time() - 60)
s_long, s_quick = {}, {}
sitting_send("LONG", s_long, A, "x", "x")
sitting_send("QUICK", s_quick, A, "x", "x")
t0 = time.time()
long_work = threading.Thread(target=lambda: time.sleep(3))    # a long mission doing other work (no claim held)
long_work.start()
r = sitting_send("QUICK", s_quick, A, "Re: Help", "Yes - here, the site is half built, more tonight.")
lat = time.time() - t0
long_work.join()
check("4 reply during a long mission answered without waiting for it", r.get("sent") and lat < 1.0, "%.3f s" % lat)

# 5 - cross-channel: they talked in member chat after the sitting read the thread -> the sitting is told first
reset()
M = "m1@example.org"
_copy("inbox", M, "Order", "Can you change the colours?", time.time() - 600)
s1 = {}
sitting_send("S1", s1, M, "x", "x")
time.sleep(1.2)
CHAT[M] = time.time()
r = sitting_send("S1", s1, M, "Re: Order", "Done, colours changed.")
check("5 a chat with them since the read is surfaced before mailing", not r.get("sent") and "Kino Chat" in str(r.get("why")),
      str(r.get("why"))[:120])

# 6a - crash after claim: a dead holder's claim frees itself (crash safety, not pacing)
reset()
KM._vmut(lambda d: d.__setitem__("dispatch", {A: {"tok": "DEAD", "t": time.time() - KM.DISPATCH_TTL - 5}}))
check("6a a dead sitting's claim does not block forever", KM._dispatch_take(A, "NEW"))
# 6b - crash mid-send: 'sending' intent reconciled against the sent mail
reset()
old = time.time() - KM.INTENT_STALE_S - 60
KM._vmut(lambda d: KM._intent_put(d, A, "S9", "Re: X", "Body that really went out.", "sending"))
KM._vmut(lambda d: [x.update(st=old) for x in d["intents"]])
_copy("outbox", A, "Re: X", "Body that really went out.", old + 5)
KM._vmut(lambda d: KM._intent_put(d, A, "S8", "Re: Y", "Body that never left.", "sending"))
KM._vmut(lambda d: [x.update(st=old) for x in d["intents"] if x["sit"] == "S8"])
KM.reconcile_intents()
st = {x["sit"]: x["state"] for x in KM._vload()["intents"]}
check("6b after a stop: went -> sent, did not go -> pending (never re-sent blindly)", st == {"S9": "sent", "S8": "pending"},
      json.dumps(st))
# 6c - failed send: the intention survives
reset()
s1 = {}
FAIL["mode"] = "raise"
try:
    sitting_send("S1", s1, A, "Hello", "First contact.")
    raised = False
except OSError:
    raised = True
FAIL["mode"] = ""
st = [x["state"] for x in KM._vload().get("intents") or []]
check("6c a failed hand-over keeps the letter as an intention", raised and st == ["pending"], json.dumps(st))
# 6d - uncertain delivery recorded as such
reset()
FAIL["mode"] = "uncertain"
r = sitting_send("S2", {}, A, "Hello", "Another first contact.")
FAIL["mode"] = ""
st = [x["state"] for x in KM._vload().get("intents") or []]
check("6d uncertain delivery recorded, not counted as sent", "uncertain" in st, json.dumps(st))
# 6e - coordination failure defers, never sends unprotected
reset()
_orig = KM._dispatch_take
KM._dispatch_take = lambda *a, **k: (_ for _ in ()).throw(IOError("store unreadable"))
r = KM.send(A, "Hi", "Hello there.", sit="S1", seen_v=None)
KM._dispatch_take = _orig
check("6e coordination broken -> NOT SENT (fails closed)", not r.get("sent") and not SENT, str(r.get("why"))[:100])
# 6f - claim held by a live sitting for too long -> queued + kept, not bypassed
reset()
KM._vmut(lambda d: d.__setitem__("dispatch", {A: {"tok": "BUSY", "t": time.time()}}))
_w = KM._dispatch_take
KM._dispatch_take = lambda a, tok, wait=0.0, now=None: _w(a, tok, wait=0.5, now=now)
r = KM.send(A, "Hi", "Queued letter.", sit="S1", seen_v=0)
KM._dispatch_take = _w
check("6f busy claim -> letter queued (kept), not sent", r.get("queued") and not SENT and KM.intents_for(A), str(r.get("why"))[:100])

# 7 - many unrelated clients at once: no interference, all go, parallel
reset()
N = 40
DELAY["s"] = 0.3
res = {}
people = ["p%02d@client%02d.example" % (i, i) for i in range(N)]


def one(a):
    s = {}
    res[a] = sitting_send("S" + a, s, a, "Hello", "First contact to %s." % a)


t0 = time.time()
T = [threading.Thread(target=one, args=(a,)) for a in people]
[t.start() for t in T]
[t.join() for t in T]
wall = time.time() - t0
DELAY["s"] = 0.0
check("7 %d unrelated clients in parallel all sent" % N, all(r.get("sent") for r in res.values()) and len(SENT) == N,
      "sent=%d wall=%.1fs (each hand-over 0.3 s)" % (len(SENT), wall))
check("7 unrelated clients did not wait for each other", wall < N * 0.3 / 2, "%.1f s vs %.1f s serial" % (wall, N * 0.3))

# 8 - identity: two people at one company are two people; a substring address is not the same person
reset()
B = "bob@kiwico.example"
J = "jimbob@kiwico.example"
_copy("inbox", B, "Q", "Bob asks", time.time() - 100)
v_b = KM.rel_version(B)[0]
v_j = KM.rel_version(J)[0]
check("8 same company, other person: separate relationship", v_b > 0 and v_j == 0, "bob=%.0f jim=%.0f" % (v_b, v_j))
s_j = {}
r = sitting_send("SJ", s_j, J, "Hello", "Hello Jim.")
check("8 writing to Jim is not blocked by Bob's thread", r.get("sent"))

# 9 - send_now direct callers (cards, helpers): coordinated with send(), never crossing a letter in flight
reset()
DELAY["s"] = 1.0
t = threading.Thread(target=lambda: sitting_send("S1", {}, A, "Hi", "From a sitting."))
t.start(); time.sleep(0.2)
t0 = time.time()
KM.send_now(A, "Card", "From an owner-approved card.")
waited = time.time() - t0
t.join()
DELAY["s"] = 0.0
order = [x[3][:10] for x in SENT]
check("9 a direct send waits for the letter in flight, then goes (no crossing)", order == ["From a sit", "From an ow"] and waited > 0.5,
      "%s waited %.2fs" % (order, waited))

# 10 - repeat same text from same sitting while queued: one intention, not duplicates
reset()
KM._vmut(lambda d: KM._intent_put(d, A, "S1", "Hi", "Same", "pending"))
KM._vmut(lambda d: KM._intent_put(d, A, "S1", "Hi", "Same", "pending"))
check("10 the same letter queued twice is one intention", len(KM.intents_for(A)) == 1)

# 11 - cost: no model call in the layer; latency of the layer itself
reset()
_copy("inbox", A, "Q", "q", time.time() - 100)
s = {}
sitting_send("S", s, A, "x", "x")
t0 = time.time()
for i in range(20):
    s2 = dict(s)
    KM.send(A, "Re", "Letter %d" % i, sit="S%d" % i, seen_v=KM.rel_version(A)[0])
per = (time.time() - t0) / 20
src = open(KM.__file__, encoding="utf-8").read()
blk = src[src.index("2026-12-18 ONE VOICE"):src.index("def _mine():")]
check("11 no model call in the coordination layer", not any(w in blk for w in ("ask(", "complete(", "chat(", "anthropic", "openai")))
check("11 coordination overhead per letter (temp store)", per < 0.5, "%.1f ms" % (per * 1000))

# 12 - privacy: another member's job that mentions this address never shows in this person's picture
import types  # noqa: E402
_fk = types.ModuleType("kino_missions")
_fk._load = lambda: {"missions": [
    {"id": "jm1", "uid": "m1", "status": "open", "title": "Order for m1@example.org", "log": []},
    {"id": "jm2", "uid": "m2", "status": "open", "title": "m2 private note: m1@example.org owes me", "log": []},
    {"id": "jo", "uid": "kino", "status": "open", "title": "Owner: follow m1@example.org", "log": []}]}
_fk.session_ids = lambda: []
_real = sys.modules.get("kino_missions")
sys.modules["kino_missions"] = _fk
reset()
st = KM.standing("m1@example.org")
if _real:
    sys.modules["kino_missions"] = _real
else:
    del sys.modules["kino_missions"]
check("12 another member's job stays out of this person's picture", "Order for m1" in st and "Owner: follow" in st and
      "m2 private" not in st, st.replace("\n", " | ")[:160])

ok = sum(1 for _, o, _ in R if o)
lines = ["ONE VOICE concurrency evidence - %s UTC" % time.strftime("%Y-%m-%d %H:%M", time.gmtime()),
         "%d/%d PASS" % (ok, len(R))] + ["%s  %s%s" % ("PASS" if o else "FAIL", n, ("  [" + d + "]") if d else "") for n, o, d in R]
open(os.path.join(HERE, "one_voice_evidence.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("\n%d/%d PASS" % (ok, len(R)))
sys.exit(0 if ok == len(R) else 1)
