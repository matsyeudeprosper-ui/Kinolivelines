"""12-26 owner: "One Kino on every private channel" - the one conversation core (kino_conv) and its wiring (kino_clients
Telegram/WhatsApp, the hands path through the Team API, proactive ledger, latency). Synthetic people only, a temp store, a
temp log, temp locks, fake identity sources, a fake model, fake senders - no live store, no network, no message sent."""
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

    def ask_text(self, sysp, user, **k):
        self.prompts.append((sysp, user))
        time.sleep(self.delay)
        return "Reply number %d\n#note test note" % len(self.prompts)


KCV.BURST_QUIET_S = 0.3
KCV.BURST_MAX_S = 2.0

# ================================================================ 1. new non-app contact, multi-turn + restart
W = FakeW()
r1 = KCL.reply(W, "9000002", "Test Person", "test_person", "en", "Hello, I need a website for my test bakery", msg_id="tg-1")
ok(r1["say"].startswith("Reply number 1") and "#note" not in r1["say"], "1a first turn answered, desk tag hidden")
r2 = KCL.reply(W, "9000002", "Test Person", "test_person", "en", "It is in Testville, budget small", msg_id="tg-2")
ok(r2["say"].startswith("Reply number 2"), "1b second turn answered")
ok("I need a website for my test bakery" in W.prompts[1][1] and "Reply number 1" in W.prompts[1][1],
   "1c second prompt carries the exact earlier transcript, both directions")
ok("SELF-VOICE-MARKER" in W.prompts[0][0], "1d same Kino voice as everywhere (his whole self in the system prompt)")
ok("Your reply to their current turn" in W.prompts[0][1], "1e reply asked for their current turn")
# restart: a fresh module (new process) on the same durable store
importlib.reload(KCV)
setup()
KCV.BURST_QUIET_S, KCV.BURST_MAX_S = 0.3, 2.0
r3 = KCL.reply(W, "9000002", "Test Person", "test_person", "en", "Any news?", msg_id="tg-3")
ok("test bakery" in W.prompts[2][1] and "Testville" in W.prompts[2][1], "1f after a restart the whole thread is still there")
ctx = KCV.context("telegram:9000002")
ok([m["dir"] for m in ctx["transcript"]] == ["in", "out", "in", "out", "in", "out"], "1g history ordered in/out x3")
ok(all("#note" not in m["text"] for m in ctx["transcript"]), "1h history keeps what they saw (no desk tags)")

# ================================================================ 2. verified channel switch vs similar names
KCV.ingest("telegram", "9000001", "I am the one with the test garden project", ext_id="tg-a1")
KCV.ingest("telegram", "9000001", "Great, I will draft it", ext_id="tg-a2", direction="out")
KCV.ingest("instagram", "test_anna", "Hi again, it's me from Telegram", ext_id="ig-a1")
KCV.ingest("instagram", "test_anna_b", "Hi, I'm someone else with a similar name", ext_id="ig-b1")
ca = KCV.context("instagram:test_anna")
cb = KCV.context("instagram:test_anna_b")
ok(ca["person"] == "app:tu1" and any("test garden" in m["text"] for m in ca["transcript"]),
   "2a a verified link (they claimed it in the app) joins Telegram + Instagram into one thread")
ok(cb["person"] == "instagram:test_anna_b" and not any("garden" in m["text"] for m in cb["transcript"]),
   "2b a similar name stays a separate person, nothing shared")
ok("OTHER CHANNELS" in KCV.block(ca) and "OTHER CHANNELS" not in KCV.block(cb), "2c block says linked channels only when linked")

# ================================================================ 3. anonymized provider burst + replay
burst = [{"id": "p-%d" % i, "dir": "in", "t": time.time() - 600 + i * 30, "text": "provider line %d" % i} for i in range(5)]
burst.insert(0, {"id": "p-out-0", "dir": "out", "t": time.time() - 900, "text": "Hello, would you take requests?"})
s1 = KCV.sync_thread("muse", "instagram", "test_provider_x", burst, complete=True)
s2 = KCV.sync_thread("muse", "instagram", "test_provider_x", burst, complete=True)
ok(s1["new"] == 6 and s2["new"] == 0 and s2["duplicates"] == 6, "3a a replayed thread adds nothing (ids dedupe)")
ok(s1["unanswered"] == 5, "3b the burst = one turn of 5 messages")
wb = KCV.waiting_block()
ok("test_provider_x" in wb and all("provider line %d" % i in wb for i in range(5)) and "5 message(s)" in wb,
   "3c his coordination round sees the WHOLE thread, all 5 lines")
ok("test_anna_b" in wb, "3d any relayed thread waiting for him is listed")

# ================================================================ 4. missing history
KCV.history_failed("muse", "instagram", "test_lost_thread", "inbox timed out")
KCV.ingest("instagram", "test_lost_thread", "so, about what we said?", ext_id="ig-l1")
cl = KCV.context("instagram:test_lost_thread")
bl = KCV.block(cl)
ok(cl["history"] == "missing" and "not a first meeting" in bl and cl["known"], "4a missing history is never treated as empty")
KCV.mark_history("instagram:test_lost_thread", "partial")
ok("HISTORY NOT AVAILABLE" not in KCV.block(KCV.context("instagram:test_lost_thread")), "4b a later sync clears it")

# ================================================================ 5. unknown location (proactive quiet hours)
import calendar
night_paris = calendar.timegm((2026, 12, 26, 2, 30, 0))       # 03:30 Paris in winter
day_paris = calendar.timegm((2026, 12, 26, 10, 0, 0))
sent = []


def fake_send(ck, text):
    sent.append((ck, text))
    return True, ""


KCV.ingest("telegram", "9000003", "please tell me when the test page is ready", ext_id="tg-u1", t=night_paris - 3600)
e1 = KCV.notify("telegram:9000003", "page-ready-1", "Your test page is ready", "requested", now=night_paris, send=fake_send)
ok(e1["status"] == "held" and "unknown" in e1["why"], "5a unknown place -> Paris quiet hours assumed, held at night")
e2 = KCV.notify("telegram:9000003", "page-ready-1", "Your test page is ready", "requested", now=day_paris, send=fake_send)
ok(e2["status"] == "sent" and len(sent) == 1, "5b the held event goes out in the day, once")
KCV.set_pref("telegram:9000003", tz_off_min=-300)                # they said they live at UTC-5
e3 = KCV.notify("telegram:9000003", "page-ready-2", "Second update", "requested", now=day_paris, send=fake_send, urgent=True)
ok(e3["status"] == "sent", "5c urgent passes the 12 h rate limit (their own requested result)")
ok(KCV.delivered("telegram:9000003", "page-ready-1")["done"], "5d mission counts as delivered on the sent record")

# ================================================================ 6. double webhook
W6 = FakeW()
a = KCL.reply(W6, "9000004", "Test Six", None, "en", "Bonjour test", msg_id="tg-6")
b = KCL.reply(W6, "9000004", "Test Six", None, "en", "Bonjour test", msg_id="tg-6")
ok(a["say"] and not b["say"] and len(W6.prompts) == 1, "6a the same webhook twice -> one reply, one model call")
ok(len([m for m in KCV.messages(["telegram:9000004"]) if m["dir"] == "in"]) == 1, "6b stored once")

# ================================================================ 7. concurrent app + external (one person, one at a time)
active, overlap = [0], [False]
lk = threading.Lock()


def slow_compose(ctx):
    with lk:
        active[0] += 1
        overlap[0] = overlap[0] or active[0] > 1
    time.sleep(0.4)
    with lk:
        active[0] -= 1
    return "answer for %s" % ctx["channel"]


sa, _ = KCV.ingest("app", "tu1", "app message (test)", ext_id="app-7")
sb, _ = KCV.ingest("telegram", "9000001", "telegram message (test)", ext_id="tg-7")
res = {}
th = [threading.Thread(target=lambda: res.update(app=KCV.run_turn("app", "tu1", slow_compose, sa, quiet_s=0.05))),
      threading.Thread(target=lambda: res.update(tg=KCV.run_turn("telegram", "9000001", slow_compose, sb, quiet_s=0.05)))]
[t.start() for t in th]
[t.join() for t in th]
ok(not overlap[0] and res["app"]["say"] and res["tg"]["say"], "7a app + Telegram of one person: serialized, both answered")
ok(any("app message (test)" in m["text"] for m in (res["tg"]["ctx"] or {}).get("transcript", [])),
   "7b the Telegram reply saw the app message (one memory)")

# burst coalescing: 3 quick messages -> one reply to the whole turn
W7 = FakeW()
outs = []


def call(i):
    outs.append(KCL.reply(W7, "9000005", "Test Burst", None, "en", "burst part %d" % i, msg_id="tg-b%d" % i))


ths = []
for i in range(3):
    t = threading.Thread(target=call, args=(i,))
    t.start()
    ths.append(t)
    time.sleep(0.05)
[t.join() for t in ths]
said = [o for o in outs if o["say"]]
ok(len(said) == 1 and len(W7.prompts) == 1, "7c a burst of 3 is answered once")
ok(all("burst part %d" % i in W7.prompts[0][1] for i in range(3)) and "3 MESSAGES IN A ROW" in W7.prompts[0][1],
   "7d that one reply sees the whole burst as one turn")

# ================================================================ 8. stale draft (hand path)
did = KCV.draft_for_hand("instagram", "test_provider_x", "Thanks, here is the request", hand="muse", kind="fb_order:kp-test-1")
did2 = KCV.draft_for_hand("instagram", "test_provider_x", "A direct draft", hand="muse")
ok([x["id"] for x in KCV.outbox("muse") if x["ckey"] == "instagram:test_provider_x"] == [did2],
   "8a fb-order mirrors never show in the conv outbox (no double send)")
KCV.sync_thread("muse", "instagram", "test_provider_x", [{"id": "p-new", "dir": "in", "t": time.time() + 5, "text": "wait, one more thing"}])
ok(not [x for x in KCV.outbox("muse") if x["ckey"] == "instagram:test_provider_x"], "8b a newer message cancels unsent drafts")
ok((did, "fb_order:kp-test-1") in cancelled, "8c the mirrored Instagram order is voided too")
code, body = KCV.hand_result("muse", did2, "failed")
ok(code == 409, "8d a hand reporting a stale draft is told not to send")
did3 = KCV.draft_for_hand("instagram", "test_provider_x", "Answer to everything", hand="muse")
code, body = KCV.hand_result("dot", did3, "sent")
ok(code == 403, "8e only the named hand can report it")
code, body = KCV.hand_result("muse", did3, "sent", ext_id="ig-mid-77")
th3 = KCV.messages(["instagram:test_provider_x"], 50)
ok(code == 200 and any(m["text"] == "Answer to everything" and m["via"] == "muse" and m["dir"] == "out" for m in th3), "8f sent by the hand -> same history")

# ================================================================ 9. failed send + retry
KCV.ingest("telegram", "9000006", "hi (test)", ext_id="tg-9", t=time.time() - 60)
KCV.ingest("telegram", "9000006", "hello back", direction="out", ext_id="out-9")
KCV.send_failed("telegram", "9000006", "hello back", "network down")
ok(KCV.messages(["telegram:9000006"])[-1]["status"] == "failed", "9a a refused send is recorded as failed, never sent")
tries = []


def flaky(ck, text):
    tries.append(ck)
    return (len(tries) > 1), "still down"


n1 = KCV.retry_round(send=flaky)
n2 = KCV.retry_round(send=flaky)
ok(n1 == 0 and n2 == 1 and KCV.messages(["telegram:9000006"])[-1]["status"] == "sent", "9b retried until it went")
hd = KCV.draft_for_hand("messenger", "test_page_y", "hello page", hand="muse")
KCV.hand_result("muse", hd, "failed", error="rate")
ok([x for x in KCV.outbox("muse") if x["id"] == hd], "9c a hand's failed send comes back to its outbox (retry)")
KCV.hand_result("muse", hd, "failed")
KCV.hand_result("muse", hd, "failed")
ok(not [x for x in KCV.outbox("muse") if x["id"] == hd], "9d after 3 failures it stops (failed, not retried forever)")

# ================================================================ 10. opt-out
W10 = FakeW()
KCL.reply(W10, "9000007", "Test Stop", None, "en", "STOP-TEST please no more", msg_id="tg-10")
e10 = KCV.notify("telegram:9000007", "promo-x", "news", "consented", now=day_paris, send=fake_send)
ok(e10["status"] == "held" and "opted out" in e10["why"], "10a after stop: no proactive message")
r10 = KCL.reply(W10, "9000007", "Test Stop", None, "en", "actually one question", msg_id="tg-10b")
ok(bool(r10["say"]), "10b if they write again themselves, he still answers")
e10b = KCV.notify("instagram:test_anna_b", "promo-y", "unrelated offer", "dm_answered", now=day_paris, send=fake_send)
ok(e10b["status"] == "held" and "not consent" in e10b["why"], "10c answering a DM is not consent for unrelated outreach")

# ================================================================ 11. expired window
KCV.ingest("whatsapp", "33600000001", "test wa", ext_id="wa-11", t=day_paris - 30 * 3600)
e11 = KCV.notify("whatsapp:33600000001", "wa-ready", "ready", "requested", now=day_paris, send=fake_send)
ok(e11["status"] == "held" and "window" in e11["why"], "11a WhatsApp after 24 h: held (template only), not forced")
KCV.ingest("instagram", "test_win", "test ig", ext_id="ig-11", t=day_paris - 3600)
e11b = KCV.notify("instagram:test_win", "ig-ready", "ready", "requested", now=day_paris, send=fake_send)
ok(e11b["status"] == "queued", "11b inside Instagram's 24 h window: queued for the hand")
e11c = KCV.notify("instagram:test_win", "ig-ready", "ready", "requested", now=day_paris, send=fake_send)
ok(e11c["duplicate"] and e11c["status"] == "queued", "11c the same event twice: one decision (no second channel)")
KCV.ingest("instagram", "test_win2", "test ig 2", ext_id="ig-11d", t=day_paris - 3600)
e11d = KCV.notify("instagram:test_win2", "ig-held", "HOLDME words", "requested", now=day_paris, send=fake_send)
ok(e11d["status"] == "held" and "review" in e11d["why"], "11d proactive outside words pass the universal review first")

# ================================================================ 12. unsupported attachment
import kino_whatsapp as KWA
u = KWA._unsupported({"attachments": [{"type": "image"}]})
ok("image" in u and "cannot show" in u, "12a a photo on WhatsApp becomes a fact he can answer, not a silent drop")
ok(KWA._unsupported({"type": "text"}) == "", "12b plain text is not an attachment")

# ================================================================ Team API endpoints + latency report
import kino_team_api as KTA
c1, b1 = KTA._conv("muse", "POST", ["conv"], json.dumps({"channel": "instagram", "ident": "test_api_z", "messages": [
    {"id": "z1", "dir": "in", "t": "2026-12-26T10:00:00Z", "text": "api line"}], "complete": True}).encode(), {}, time.time())
ok(c1 == 200 and b1["new"] == 1, "13a POST conv stores a hand's thread")
c2, b2 = KTA._conv("muse", "POST", ["conv"], json.dumps({"channel": "instagram", "ident": "test_api_z",
                                                          "error": "timeout"}).encode(), {}, time.time())
ok(c2 == 200 and b2["history"] == "missing", "13b a failed fetch is reported as missing")
c3, b3 = KTA._conv("muse", "GET", ["conv", "outbox"], b"", {}, time.time())
ok(c3 == 200 and isinstance(b3["outbox"], list), "13c GET conv/outbox")
c4, _b4 = KTA._conv("muse", "POST", ["conv"], json.dumps({"channel": "tiktok", "ident": "x", "messages": []}).encode(), {}, time.time())
ok(c4 == 400, "13d unknown channel refused")
rep = KCV.report(skip_test=False) if "skip_test" in KCV.report.__code__.co_varnames else KCV.report()
lat = KCV.latency(skip_test=False)
ok("telegram" in lat and lat["telegram"].get("total", {}).get("n", 0) >= 3 and lat["telegram"]["total"]["p95_s"] is not None,
   "13e p50/p95 per channel per stage measured")
ok("telegram" in rep["channels"] and "capabilities" in rep, "13f the report has per-channel counts + the matrix")

# ================================================================ 14. version guard (production crossing 12-26, replayed)
# Kino writes text A, then replaces it with text B 67 s later; the hand still holds A
cancelled.clear()
a = KCV.draft_for_hand("instagram", "test_cross_p", "Merci ! Je ne connais pas encore la ville.", hand="muse", kind="coord")
oa = [x for x in KCV.outbox("muse") if x["id"] == a][0]
b = KCV.draft_for_hand("instagram", "test_cross_p", "Salut ! Pour le 3 janvier, je ne connais pas encore la ville.",
                       hand="muse", kind="coord")
ob = [x for x in KCV.outbox("muse") if x["id"] == b][0]
ok([x["id"] for x in KCV.outbox("muse") if x["ckey"] == "instagram:test_cross_p"] == [b], "14a a newer text supersedes the older one")
ok((a, "coord") in cancelled, "14b the superseded text goes through the cancel hook (orders voided)")
c, r = KCV.claim("muse", a, oa["sha256"])
ok(c == 409 and "superseded" in r["error"] and r.get("latest_draft") == b, "14c claiming the OLD approved text is refused + points at the new one")
c, r = KCV.claim("muse", b, oa["sha256"])
ok(c == 409 and "hash" in r["error"], "14d the new id with the old text's hash is refused (approval bound to exact text)")
c, r = KCV.claim("dot", b, ob["sha256"])
ok(c == 403, "14e another hand cannot claim it")
c, r = KCV.claim("muse", b, ob["sha256"])
ok(c == 200 and r["send"] and r["text"] == ob["text"], "14f the latest text with its exact hash is claimed")
c, r = KCV.claim("muse", b, ob["sha256"])
ok(c == 409 and "already claimed" in r["error"], "14g one claim per draft (no double send)")
c, r = KCV.hand_result("muse", b, "sent", ext_id="ig-x1")
ok(c == 200 and r["status"] == "sent", "14h the claimed text reported sent")
c, r = KCV.hand_result("muse", a, "sent")
th = KCV.messages(["instagram:test_cross_p"], 20)
ok(c == 200 and r["status"] == "sent_void" and "warning" in r and sum(1 for m in th if m["dir"] == "out") == 2,
   "14i a superseded text that went out anyway is recorded (crossing), never hidden")
# claim refused when they wrote after the text was written
d = KCV.draft_for_hand("instagram", "test_cross_q", "Ok pour samedi", hand="muse", kind="coord")
od = [x for x in KCV.outbox("muse") if x["id"] == d][0]
KCV.ingest("instagram", "test_cross_q", "en fait dimanche", ext_id="q-2", t=time.time() + 2, cancel_stale=False)
c, r = KCV.claim("muse", d, od["sha256"])
ok(c == 409 and ("stale" in r["error"] or "cancelled" in r["error"]), "14j a newer inbound at claim time refuses the send")
# review held at claim time
e = KCV.draft_for_hand("instagram", "test_cross_r", "HOLDME text", hand="muse", kind="coord")
c, r = KCV.claim("muse", e, KCV.sha("HOLDME text"))
ok(c == 409 and r.get("retry_later") and KCV.claim("muse", e, KCV.sha("HOLDME text"))[0] == 409, "14k review holds at claim time")
# a failed send can be claimed again (retry), up to 3
f = KCV.draft_for_hand("instagram", "test_cross_s", "retry me", hand="muse", kind="coord")
ok(KCV.claim("muse", f, KCV.sha("retry me"))[0] == 200 and KCV.hand_result("muse", f, "failed", error="net")[1]["status"] == "approved"
   and KCV.claim("muse", f, KCV.sha("retry me"))[0] == 200, "14l a failed send goes back to approved and can be claimed again")
# Team API route
g = KCV.draft_for_hand("messenger", "test_cross_t", "via api", hand="muse", kind="coord")
c, r = KTA._conv("muse", "POST", ["conv", "drafts", str(g), "claim"], json.dumps({"sha256": KCV.sha("via api")}).encode(), {}, time.time())
ok(c == 200 and r["text"] == "via api", "14m Team API conv/drafts/<id>/claim")
c, r = KTA._conv("muse", "POST", ["conv", "drafts", str(g), "claim"], json.dumps({"sha256": KCV.sha("via api")}).encode(), {}, time.time())
ok(c == 409, "14n Team API second claim refused")
# the coordination round: hand_texts -> one draft + a pointer message without the words; supersedes marks
import kino_coordination as KC
KC._log = lambda line: None
ms = KC.hand_texts([{"to": "muse", "channel": "instagram", "ident": "https://www.instagram.com/test_cross_u/", "text": "premier texte"},
                    {"to": "muse", "channel": "instagram", "ident": "test_cross_u", "text": "second texte"},
                    {"to": "claude", "channel": "instagram", "ident": "x", "text": "no"}], now=time.time())
live = [x for x in KCV.outbox("muse") if x["ckey"] == "instagram:test_cross_u"]
ok(len(ms) == 2 and len(live) == 1 and live[0]["text"] == "second texte" and all("texte" not in m["body"] for m in ms),
   "14o hand_texts: newest wins, the hand is pointed at the draft, words not in the message")
RT = tempfile.mkdtemp(prefix="omni_bridge_")
os.makedirs(os.path.join(RT, KC.ROOT, "messages", KC.ME))
old_m = KC.new_msg("muse", "decision", "t1", "old", lead_id="lead-x", now=time.time() - 60)
json.dump(old_m, open(os.path.join(RT, KC.ROOT, "messages", KC.ME, old_m["id"] + ".json"), "w"))
new_m = KC.new_msg("muse", "decision", "t2", "new", lead_id="lead-x", now=time.time())
other = KC.new_msg("dot", "decision", "t3", "x", lead_id="lead-x", now=time.time())
KC.supersede_marks([new_m, other], repo=RT)
ok(new_m.get("supersedes") == [old_m["id"]] and "supersedes" not in other, "14p a newer message to the same hand on the same lead names what it supersedes")

print("\n%d failed" % len(fails) if fails else "\nall passed")
sys.exit(1 if fails else 0)
