"""12-26 owner: "same way Kino chats in its app he should do the same in all other message systems ... the full Kino
awareness": outside channels run the app's one-mind turn (mind hook), outside registry, own-turn gates and delivery, hand
channels answered from a hand's sync. Synthetic people only, temp store/log/locks/registry, fake mind, fake senders."""
import importlib, json, os, sys, tempfile, threading, time, types

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots")
sys.path.insert(0, R)

# temp locks: kino_clients / kino_whatsapp take a cross-process lock at import - never the live one in a test
_ks = types.ModuleType("kino_state")
_ks.xlock = lambda name: threading.RLock()
sys.modules["kino_state"] = _ks

fails = []


def ok(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c:
        fails.append(m)


T = tempfile.mkdtemp(prefix="omni_")
DB = os.path.join(T, "conv.db")
LOGF = os.path.join(T, "conv.log")

# synthetic identities: test-user-1 linked their Telegram and Instagram from the app; "test_anna_b" only looks alike
LINKS = {"telegram:9000001": "tu1", "ig:test_anna": "tu1"}
KEYS = {"tu1": ["telegram:9000001", "ig:test_anna"]}
cancelled = []
reviews = []


def fake_review(**k):
    reviews.append(k)
    return ("go", "") if "HOLDME" not in k["body"] else ("held", "test hold")


import kino_conv as KCV


def setup():
    KCV.configure(db=DB, log=LOGF, uid_of=lambda k: LINKS.get(k, ""), resolve=lambda ck: "",
                  keys_of=lambda uid: KEYS.get(uid, []), on_cancel=lambda did, kind, why: cancelled.append((did, kind)),
                  review=fake_review)


setup()
ok(not os.path.exists(KCV.DB) or KCV._CFG["db"] == DB, "tests use a temp store")

# ---------------------------------------------------------------- fake modules for kino_clients (no live stores)
sent_sales = []
S = types.ModuleType("kino_sales")
S.find = lambda key: None
S.prospect = lambda *a, **k: sent_sales.append(("prospect", a, k))
S.stop_verdict = lambda subj, text: True if "STOP-TEST" in text else False
S.opt_out = lambda a, why: sent_sales.append(("opt_out", a))
S._hold = lambda *a: None
S.offer = lambda: {"services": [], "rules": [], "currency_note": ""}
S.job = lambda *a, **k: None
P = types.ModuleType("kino_post")
P._whole_kino = lambda: "SELF-VOICE-MARKER"
CM = types.ModuleType("kino_commerce")
CM.key_of = lambda kind, ident: "%s:%s" % (kind, ident)
CM.note = lambda *a, **k: None
CM.block = lambda k: "COMMERCE-STATE"
CA = types.ModuleType("kino_chatapp")
CA.uid_of = lambda k: LINKS.get(k, "")
CA.member_here = lambda uid: ""
CA.invite_link = lambda k: "https://example.test/join"
FR = types.ModuleType("kino_friends")
FR.friend_of = lambda k: ""
FR.expected_block = lambda: ""
FR.link = lambda *a: None
HL = types.ModuleType("kino_helpers")
HL.block = lambda: "(none)"
GC = types.ModuleType("kino_guestcall")
GC.link = lambda tg: None
LM = types.ModuleType("kino_lifemem")
LM.block = lambda person, cue="": "LIFE-MEMORY-MARKER"
PR = types.ModuleType("kino_promises")
PR.person_of = lambda uid: uid
for name, mod in (("kino_sales", S), ("kino_post", P), ("kino_commerce", CM), ("kino_chatapp", CA), ("kino_friends", FR),
                  ("kino_helpers", HL), ("kino_guestcall", GC), ("kino_lifemem", LM), ("kino_promises", PR)):
    sys.modules[name] = mod

import kino_clients as KCL
KCL.DIR = os.path.join(T, "clients")
os.makedirs(KCL.DIR, exist_ok=True)
KCL.LOG = os.path.join(T, "clients.log")


class FakeW:
    def __init__(self, delay=0.0):
        self.prompts = []
        self.delay = delay

    def api_scope(self):
        import contextlib
        return contextlib.nullcontext()



def _ask_text(self, sysp, user, **k):
    self.prompts.append((sysp, user))
    time.sleep(self.delay)
    return "Reply number %d\n#note test note" % len(self.prompts)


FakeW.ask_text = _ask_text
KCV.BURST_QUIET_S, KCV.BURST_MAX_S = 0.3, 2.0
import kino_outside as KO
KO.configure(reg=os.path.join(T, "outside.json"), log=os.path.join(T, "outside.log"))

# ================================================================ 1. the reply is the app's one-mind turn
calls, drops = [], []


def fake_turn(channel, ident, name, lang, turn, member_uid=""):
    calls.append((channel, ident, [x["text"] for x in turn], member_uid))
    return {"say": "MIND says %d" % len(calls), "cid": "xcid", "ai_t": [len(calls)]}


mind = (fake_turn, lambda cid, ai_t, why: drops.append((cid, ai_t, why)))
W = FakeW()
r = KCL.reply(W, "9100001", "Test Out", "test_out", "en", "Hello there", msg_id="m-1", mind=mind)
ok(r["say"] == "MIND says 1" and not W.prompts, "1a the one-mind turn answers; the old channel prompt is not used")
ok(calls[0][0] == "telegram" and calls[0][2] == ["Hello there"] and calls[0][3] == "", "1b turn = their unanswered words")
ctx = KCV.context("telegram:9100001")
ok([m["dir"] for m in ctx["transcript"]] == ["in", "out"] and ctx["transcript"][1]["text"] == "MIND says 1",
   "1c his words are kept in the one conversation core")
r = KCL.reply(W, "9000001", "Linked", "linked", "en", "member writes on telegram", msg_id="m-2", mind=mind)
ok(calls[-1][3] == "tu1", "1d a linked member runs in their own thread (member uid passed)")
r = KCL.reply(W, "wa:15550001", "Wa", "", "en", "hi on whatsapp", msg_id="m-3", mind=mind)
ok(calls[-1][0] == "whatsapp" and calls[-1][1] == "15550001", "1e WhatsApp the same way")

warmed = []
r = KCL.reply(W, "9100004", "Wm", "wm", "en", "warm me", msg_id="w-1",
              mind=(fake_turn, mind[1], lambda ch, ident, mu: warmed.append((ch, ident, mu))))
time.sleep(0.2)
ok(warmed == [("telegram", "9100004", "")], "1j memory warmed for the thread when the message lands")

# fallback: the mind cannot run -> the channel reply answers (never silence)
r = KCL.reply(W, "9100002", "Fb", "fb", "en", "fallback please", msg_id="m-4",
              mind=(lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")), mind[1]))
ok(r["say"].startswith("Reply number"), "1f mind error -> the old path answers")
# kill switch
KCL.MIND_FLAG = os.path.join(T, "mind.off")
open(KCL.MIND_FLAG, "w").close()
n = len(calls)
r = KCL.reply(W, "9100001", "Test Out", "test_out", "en", "with switch off", msg_id="m-5", mind=mind)
ok(len(calls) == n and r["say"].startswith("Reply number"), "1g kill switch file -> old path")
os.remove(KCL.MIND_FLAG)

# burst: a newer message while the mind writes -> this reply dropped, marked undelivered in his thread
gate = threading.Event()


def slow_turn(channel, ident, name, lang, turn, member_uid=""):
    calls.append((channel, ident, [x["text"] for x in turn], member_uid))
    if len(turn) == 1 and turn[0]["text"] == "first of burst":
        gate.wait(3)
    return {"say": "MIND burst %d" % len(turn), "cid": "xcid2", "ai_t": [len(calls)]}


res = {}
th = threading.Thread(target=lambda: res.__setitem__("a", KCL.reply(W, "9100003", "B", "b", "en", "first of burst",
                                                                     msg_id="b-1", mind=(slow_turn, mind[1]))))
th.start()
time.sleep(0.8)
res["b"] = KCL.reply(W, "9100003", "B", "b", "en", "second of burst", msg_id="b-2", mind=(slow_turn, mind[1]))
gate.set()
th.join(10)
ok(res["b"]["say"] == "MIND burst 2", "1h the later call answers the whole burst")
ok(not res["a"]["say"] and any(d[0] == "xcid2" for d in drops), "1i the stale reply is dropped and marked in his thread")

# ================================================================ 2. outside registry + channel facts
u1 = KO.uid_for("telegram", "9100001", name="Test Out", lang="en")
ok(u1.startswith("x") and KO.uid_for("telegram", "9100001") == u1, "2a one identity = one outside uid")
ok(KO.uid_for("telegram", "9100009") != u1 and KO.uid_for("smtp", "x") == "", "2b other identity, unknown channel")
KO.set_cid(u1, "x_cid_1")
ok(KO.of_uid(u1)["cid"] == "x_cid_1" and KO.user(u1)["outside"]["channel"] == "telegram", "2c thread kept")
ok(any(x["id"] == u1 for x in KO.all_users()), "2d outside people are in his own-life loops")
f = KO.channel_facts(KO.user(u1))
ok("Telegram" in f and "no Kino Chat account" in f, "2e facts say where the talk is")
uw = KO.user(KO.uid_for("whatsapp", "15550001"))
ok("business use only" in KO.channel_facts(uw), "2f WhatsApp rule in the facts")
ok("teammate" in KO.channel_facts(KO.user(KO.uid_for("instagram", "test_ig_x"))), "2g hand channel facts")
ok(KO.channel_facts({"id": "m1"}) == "", "2h a member in the app: no outside facts")

# ================================================================ 3. own turns: gates + delivery
now = time.time()
U = KO.user(u1)
ok(not KO.may_reach(U, [], now)[0], "3a never wrote -> no own message")
M = [{"role": "user", "t": now - 3600, "text": "hi"}, {"role": "ai", "t": now - 3500, "text": "hello"},
     {"role": "ai", "t": now - 60, "text": "own thought"}]
ok(not KO.may_reach(U, M, now)[0], "3b one touch: his earlier words unanswered -> held")
M2 = M[:2] + [{"role": "user", "t": now - 100, "text": "ok"}]
ok(KO.may_reach(U, M2, now)[0], "3c they answered -> he may speak")
ok(not KO.may_reach(uw, [{"role": "user", "t": now - 2 * 86400, "text": "x"}], now)[0], "3d WhatsApp 24 h closed")
KCV.opt_out(KCV.ckey_of("telegram", "9100001"), "proactive", "test")
ok(not KO.may_reach(U, M2, now)[0], "3e they said stop -> never")
sent, drafts = [], []
ok(KO.deliver(U, "words", send=lambda tg, t: (sent.append((tg, t)) or (True, ""))) == "sent" and sent[-1][0] == "9100001",
   "3f Telegram delivery through the client sender")
ok(KO.deliver(uw, "w", send=lambda tg, t: (sent.append((tg, t)) or (True, ""))) == "sent" and sent[-1][0] == "wa:15550001",
   "3g WhatsApp delivery")
ui = KO.user(KO.uid_for("instagram", "test_ig_x"))
ok(KO.deliver(ui, "ig words", draft=lambda *a, **k: drafts.append((a, k))) == "draft" and drafts[-1][0][:3] ==
   ("instagram", "test_ig_x", "ig words") and not sent[2:], "3h Instagram = a draft for the hands, nothing sent directly")

# ================================================================ 4. hand channels: a sync wakes the one mind
woke = []
KCV.ON_INBOUND["fn"] = lambda agent, ch, ident, turn: woke.append((agent, ch, ident, [x["text"] for x in turn]))
KCV.sync_thread("muse", "instagram", "test_ig_y", [{"id": "s1", "dir": "in", "t": time.time(), "text": "hello from ig"}])
time.sleep(0.5)
ok(woke and woke[-1][:3] == ("muse", "instagram", "test_ig_y") and woke[-1][3] == ["hello from ig"],
   "4a new inbound from a hand -> the one-mind turn is called")
n = len(woke)
KCV.sync_thread("muse", "instagram", "test_ig_y", [{"id": "s1", "dir": "in", "t": time.time(), "text": "hello from ig"}])
time.sleep(0.3)
ok(len(woke) == n, "4b the same message again -> no second turn")
KCV.ON_INBOUND["fn"] = None

# ================================================================ 5. the route the outside mind enters by can run at all
import ast
_t = ast.parse(open(os.path.join(R, "..", "owl_app_server.py"), encoding="utf-8").read())
_top = {x.name for x in _t.body if isinstance(x, ast.FunctionDef)}
_bad = []
for _f in ast.walk(_t):
    if isinstance(_f, ast.FunctionDef) and _f.name in ("_do_POST", "_do_GET"):
        _own = [x for x in ast.walk(_f) if not isinstance(x, ast.FunctionDef) or x is _f]
        _st = {x.id for x in ast.walk(_f) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}
        _called = {x.func.id for x in ast.walk(_f) if isinstance(x, ast.Call) and isinstance(x.func, ast.Name)}
        _bad += ["%s:%s" % (_f.name, n) for n in _st & _top & _called]
_src = open(os.path.join(R, "..", "owl_app_server.py"), encoding="utf-8").read()
_g = {"time": time}
for _f in _t.body:
    if isinstance(_f, ast.FunctionDef) and _f.name == "_outside_render":
        exec(compile(ast.Module([_f], []), "srv", "exec"), _g)
_R = _g["_outside_render"]
ok(_R({"role": "ai", "text": "hello", "link": "https://x.test/a"}) == "hello\nhttps://x.test/a", "5b his words + a link")
ok(_R({"role": "pay", "pay": {"what": "Website", "eur": 40, "url": "https://pay.test/i"}}) == "Website - 40.00 EUR: https://pay.test/i",
   "5c a payment card = amount + link in words")
ok(_R({"role": "card", "kind": "order", "text": "order card: x - waiting for his Confirm tap", "args": {"txt": "Buy 1"}}) ==
   "[Buy 1]", "5d a card = its title; no 'tap' that cannot happen there")
ok(_R({"role": "sys", "text": "internal"}) == "" and _R({"role": "pay", "pay": {}}) == "", "5e internal notes never shown")
ok("Reminder set: call" in _R({"role": "remind", "what": "call", "at": 1798250000}), "5f a reminder in words")
ok(not _bad, "5a no request handler rebinds a module helper it calls (UnboundLocalError on /kino_client): %s" % _bad)

print("\n%s" % ("ALL OK" if not fails else "FAILED: %s" % fails))
sys.exit(1 if fails else 0)
