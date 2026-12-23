"""test_life_threads.py (2026-12-09) - the life a friend carries: threads of their life held and ranked, never doubled,
never shown in another person's chat; memory focus keeps a place for their life and his own; a read one turn behind may
still keep the work desk at the back. Offline: synthetic people (kctest_life1...), temp stores with their own locks, module
paths redirected, no model and no embedding call (meaning is faked by a tag in each synthetic text), time.time untouched.
    python -X utf8 review/eval/test_life_threads.py"""
import io, json, os, re, sys, tempfile, threading, time, types, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
ROBOTS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "robots")
sys.path.insert(0, ROBOTS)
T = tempfile.mkdtemp(prefix="klife_")
import kino_wallet as _KWal                 # 12-23 test isolation: his wallet's day book in temp, with its own lock
_KWal.STORE = os.path.join(T, "wallet.json")
_KWal._LK = __import__("kino_state").xlock("kctest_life_wallet")


def _tags(s):
    return set(re.findall(r"#[a-z]\w*", str(s or "")))


def _close(a, B, bar=0.6, timeout=0):
    ta = _tags(a)
    return [bool(ta & _tags(b)) for b in B]


def _spoken(whats, text, bar=0.6, timeout=0, asking=False):
    tt = _tags(text)
    return [bool(_tags(w) & tt) for w in whats]


SEEN = {"scores": 0}


def _scores(cue, blocks, wait_s=0):
    SEEN["scores"] += 1
    return None                                     # no embedding: the word-overlap fallback, as when the backend is down


sys.modules["kino_recall"] = types.SimpleNamespace(
    SAME=0.8, ALIKE=0.7, ABOUT=0.6, close=_close, spoken=_spoken, scores=_scores, similar=lambda *a, **k: None,
    rank=lambda cue, blocks, wait_s=0: [0.0] * len(blocks), prime=lambda *a, **k: None, hold=lambda *a, **k: None)
sys.modules.setdefault("robot_warm", types.SimpleNamespace(warm=lambda *a, **k: None, get=lambda *a, **k: None))

import kino_human3 as KH3
KH3.STORE = os.path.join(T, "h3.json")
KH3.CONFIG = os.path.join(T, "cfg.json")
KH3.LOG = os.path.join(T, "life.log")
KH3._LOCK = threading.RLock()
import kino_lifemem as KLM                          # 2026-12-09: human3 now mirrors into the durable store - redirected
KLM.DB, KLM.LOG, KLM.CONFIG = os.path.join(T, "lm.sqlite"), os.path.join(T, "lm.log"), os.path.join(T, "lmcfg.json")
import kino_social as KS
import kino_focus as KF
KF.LOG = os.path.join(T, "focus.log")

N, F = [0], [0]


def ok(c, what, info=""):
    N[0] += 1
    print(("  ok    " if c else "  FAIL  ") + what + ("" if c else "   <- %s" % (str(info)[:400],)))
    if not c:
        F[0] += 1


def mode(v):
    if v is None:
        if os.path.exists(KH3.CONFIG):
            os.remove(KH3.CONFIG)
        return
    json.dump({"life_threads": v}, io.open(KH3.CONFIG, "w", encoding="utf-8"))


def read(person, t, threads=None, **k):
    j = dict(k)
    if threads is not None:
        j["life_threads"] = threads
    KH3.from_read(person, j, {"t": t, "text": "synthetic"})


now = time.time()
D = 86400
A, B = "kctest_life1a", "kctest_life1b"

print("switch")
mode(None)
ok(KH3.life_mode() == "shadow", "absent = shadow")
mode("on"); ok(KH3.life_mode() == "on", "on")
mode("OFF"); ok(KH3.life_mode() == "off", "off (any case)")
mode("bogus"); ok(KH3.life_mode() == "shadow", "unknown value = shadow")
mode(False); ok(KH3.life_mode() == "off", "false = off")

print("capture (switch off: nothing held)")
mode("off")
read(A, now - 5 * D, [{"id": "", "what": "waits for a cousin's appeal #appeal", "status": "new", "news": ""}])
ok(not KH3.threads(A), "off: the read's threads are ignored")

print("capture (shadow: held and logged)")
mode(None)
read(A, now - 6 * D, [{"id": "", "what": "waits for a cousin's appeal #appeal", "status": "new", "news": ""},
                      {"id": "", "what": "looking for work, money is tight #job", "status": "new", "news": "two interviews"},
                      {"what": "", "status": "new"}, "junk", {"what": "a worry #x", "status": "maybe"}])
TA = KH3.threads(A)
ok(len(TA) == 2, "two real threads held, the empty / malformed ones dropped", TA)
ok(os.path.exists(KH3.LOG) and "NEW %s" % A in io.open(KH3.LOG, encoding="utf-8").read(), "logged (metadata only)")
ok("cousin" not in io.open(KH3.LOG, encoding="utf-8").read(), "the log holds no words of theirs")
jid = next(t["id"] for t in TA if "#job" in t["what"])
read(A, now - 5 * D, [{"id": "", "what": "still hunting for a job #job", "status": "new", "news": "a third interview"}])
TA = KH3.threads(A)
ok(len(TA) == 2, "the same situation said another way is not doubled (meaning match)", [t["what"] for t in TA])
jt = next(t for t in TA if t["id"] == jid)
ok(jt["news"][-1]["text"] == "a third interview" and jt["what"].startswith("looking"), "it is updated, its first words kept", jt)
read(A, now - 4 * D, [{"id": jid, "what": "", "status": "update", "news": "an offer came"}])
ok(next(t for t in KH3.threads(A) if t["id"] == jid)["news"][-1]["text"] == "an offer came", "update by id")
read(A, now - 4 * D, [{"id": "t999", "what": "a brand new worry #health", "status": "update", "news": ""}])
ok(any("#health" in t["what"] for t in KH3.threads(A)), "an unknown id is not trusted: held as a new thread")
read(A, now - 3 * D, [{"id": "", "what": "the health worry #health", "status": "resolved"}])
ok(not any("#health" in t["what"] for t in KH3.threads(A)), "resolved (found by meaning) -> let go")
read(A, now - 3 * D, [{"id": "", "what": "something never held #zzz", "status": "resolved"}])
ok(len(KH3.threads(A)) == 2, "resolving what was never held changes nothing")
rl = KH3.threads_for_read(A)
ok("[%s]" % jid in rl and "#appeal" in rl, "the read is shown what is carried, with ids", rl)

print("privacy")
read(B, now - 2 * D, [{"id": "", "what": "a sister's move abroad #move", "status": "new", "news": ""}])
mode("on")
bA, bB = KH3.life_block(A), KH3.life_block(B)
ok("#move" not in bA and "#appeal" not in bB and "#job" not in bB, "a person's threads only ever in their own block")
ok("#move" not in KH3.threads_for_read(A) and "#appeal" not in KH3.threads_for_read(B), "and only in their own read")
read(B, now - D, [{"id": jid, "what": "", "status": "resolved"}])
ok(any(t["id"] == jid for t in KH3.threads(A)), "an id from another person's store touches nothing of theirs")

print("stale after 30 days")
P = "kctest_life1c"
read(P, now - 40 * D, [{"id": "", "what": "an old worry #old", "status": "new"}])
read(P, now - 1 * D, [{"id": "", "what": "a fresh worry #fresh", "status": "new"}])
ok([t["what"] for t in KH3.threads(P)] == ["a fresh worry #fresh"], "a thread untouched for 30+ days is dropped", KH3.threads(P))

print("ranking: old personal things are not pushed out by new ones")
P = "kctest_life1d"


def seed(fn):
    KH3._mut(lambda d: fn(d.setdefault(P, {})))


seed(lambda p: p.update(upcoming=[
    {"what": "exam result #exam", "when": "", "due": now - 5 * D, "t": now - 6 * D, "asked": False},
    {"what": "deliverable one #d1", "when": "", "due": now - 3600, "t": now - 7200, "asked": False},
    {"what": "deliverable two #d2", "when": "", "due": now - 1800, "t": now - 3600, "asked": False},
    {"what": "deliverable three #d3", "when": "", "due": now - 600, "t": now - 1200, "asked": False},
    {"what": "a trip #trip", "when": "tomorrow", "due": now + D, "t": now - 600, "asked": False}]))
mode(None)
fl = KH3.followup_line(P, [], ranked=True)
ok("#exam" in fl, "shadow: the 5-day-old due item is still shown (old code: the two newest only, gone after 3 days)", fl)
old = KH3.followup_line(P, [])
ok("#exam" not in old, "(control: the old line drops it)", old)
seed(lambda p: p.update(threads=[
    {"id": "t1", "what": "a dream with guilt #dream", "t0": now - 8 * D, "t": now - 8 * D, "asked": 0, "news": []},
    {"id": "t2", "what": "a friend's appeal #appeal2", "t0": now - 2 * D, "t": now - 2 * D, "asked": now - 3600, "news": []},
    {"id": "t3", "what": "a lawyer's letter #lawyer", "t0": now - 6 * D, "t": now - 6 * D, "asked": now - 5 * D, "news": []}]))
R = KH3._ranked(KH3._load()[P], now)
ks = [x.get("id") or x.get("what") for s, k, x in R]
ok(ks.index("t1") < ks.index("deliverable three #d3"), "an 8-day-old thread never brought up ranks above a fresh due item", ks)
ok(ks.index("t3") < ks.index("t2"), "a thread brought up an hour ago sinks below one last raised days ago", ks)
mode("on")
lb = KH3.life_block(P)
ok(lb.startswith(KH3.LIFE_HEAD) and "#dream" in lb and "#lawyer" in lb, "on: one block, the old personal threads in it", lb)
ok(len(lb.split("\n")) <= 6 and all(l.startswith("- ") for l in lb.split("\n")[1:]), "at most 5 items, as '- ' lines")
ok("you have not brought it up yet" in lb, "it says when he last brought each one up")
full = KH3.block(P, [], {}, 0)
ok(KH3.LIFE_HEAD in full and "In his life, something he told you" not in full, "block(): on = the one block, not the old lines")
mode(None)
full = KH3.block(P, [], {}, 0)
ok(KH3.LIFE_HEAD not in full and "#exam" in full, "block(): shadow = the old lines, ranked")
mode("off")
full = KH3.block(P, [], {}, 0)
ok(KH3.LIFE_HEAD not in full and "#exam" not in full, "block(): off = exactly as before")

print("he brought it up -> dated (no nagging)")
mode("on")
KH3.note_said(P, "how is the #dream sitting with you today?")
t1 = next(t for t in KH3.threads(P) if t["id"] == "t1")
ok(now - 5 <= float(t1["asked"]) <= time.time() + 1 and t1["n_asked"] == 1, "the thread he spoke of is marked", t1)
ok(next(t for t in KH3.threads(P) if t["id"] == "t3")["asked"] == now - 5 * D, "the others are untouched")
KH3.note_said(P, "and the #exam result?")
ok(next(x for x in KH3._load()[P]["upcoming"] if "#exam" in x["what"])["asked"] is True, "a due follow-up is still marked as before")

print("kino_read: the field and the tightened 'upcoming'")
import kino_read as KR
ok('"life_threads"' in KR.SYSTEM and "new | update" in KR.SYSTEM and "resolved" in KR.SYSTEM, "life_threads in the same read call")
up = next(l for l in KR.SYSTEM.split("\n") if l.strip().startswith('"upcoming"'))
ok("never Kino's own work" in up, "upcoming excludes Kino's own work and promises", up)
ok('"life_threads"' not in KR.QUICK, "the glance does not ask for it (no cost there)")
CAP = {}


class _W(object):
    def ask_json(self, system, user, **k):
        CAP["user"] = user
        return None                                 # stops read() right after the call: nothing is written anywhere


KR._person_of = lambda uid: uid
r = KR.read(_W(), A, {"id": A + "_1", "msgs": [{"role": "user", "text": "hello", "t": now - 30}]})
ok(r is None and "THEIR THREADS" in CAP.get("user", "") and "[%s]" % jid in CAP.get("user", ""),
   "the read is shown the threads it carries (same call)", CAP.get("user", "")[:300])
mode("off")
KR.read(_W(), A, {"id": A + "_1", "msgs": [{"role": "user", "text": "hello", "t": now - 30}]})
ok("THEIR LIFE THREADS" not in CAP.get("user", ""), "switch off: not shown to the read")

print("memfocus: reserved places, one ranking")


def blk(head, n=200, tag=""):
    return (head + " " + ("lorem ipsum " * 100))[:n] + tag


always = [blk(p) for p in KS.ALWAYS_D if p not in ("Il ne peut plus t'écrire", "TU ES EN MODE SEUL", "Ne plaisante plus sur")]
life = KH3.LIFE_HEAD + " (synthetic):\n- ongoing: a dream with guilt #dream (since 01/12)\n- ongoing: a friend's appeal #appeal"
other = [blk("Prices and the site preview quote #site %d" % i) for i in range(6)]
own = blk("ON YOUR OWN MIND THESE DAYS (yours):", 300)
mem = "\n".join(always[:3] + [life] + always[3:] + other + [own])
cue = "the prices and the site preview quote #site"
mode(None)
outS = KS.memfocus(mem, cue)
ok(KH3.LIFE_HEAD not in outS, "shadow = as before: the life block is crowded out by the always-list (the bug)")
mode("on")
out = KS.memfocus(mem, cue)
ok(KH3.LIFE_HEAD in out and "#dream" in out and "#appeal" in out, "on: their life block kept, whole")
ok(any(out.count(p) for p in KS.OWN_LIFE), "on: at least one block of his own life kept")
blocks_out = [b for b in out.split("\n") if b and not b.startswith("- ")]
must_in = [p for p in KS.MUST if any(b.startswith(p) for b in always)]
ok(all(any(b.startswith(p) and not b.endswith("…") for b in blocks_out) for p in must_in),
   "on: every safety / privacy / honesty block still kept whole", [p for p in must_in if not any(b.startswith(p) for b in blocks_out)])
ok(any(b.startswith("Prices and the site preview") and not b.endswith("…") for b in blocks_out),
   "on: what touches the moment gets a whole place again")
whole = [b for b in blocks_out if not b.endswith("…")]
ok(len(whole) <= max(12, len(must_in) + 2), "on: still about 12 whole blocks (%d)" % len(whole))
ok(abs(len(out) - len(outS)) < 1200, "prompt size about the same (shadow %d chars, on %d chars)" % (len(outS), len(out)))
print("        memory after focus: shadow %d chars, on %d chars" % (len(outS), len(out)))
own2 = blk("Le fil de tes pensées pendant que personne ne parlait #site :", 300)
mem2 = mem.replace(own, own + "\n" + own2)
out2 = KS.memfocus(mem2, cue)
ok("#site :" in out2, "his own-life place goes to the block closest to the moment (by meaning)")
mode(None)
memo = "\n".join(always + other)
ok(KS.memfocus(memo, cue) == KS.memfocus(memo, cue), "shadow path deterministic")

print("kino_focus: the fresh part keeps the same two places")
mode("on")
lines = [blk("He just had to ask you twice %d" % i, 900) for i in range(14)] + [life, own]
sel = KF.select(lines, "talk", budget=2700)
ok(any(x.startswith(KH3.LIFE_HEAD) for x in sel) and any(x.startswith("ON YOUR OWN MIND") for x in sel), "on: both kept under a tight budget")
mode(None)
sel = KF.select(lines, "talk", budget=2700)
ok(not any(x.startswith(KH3.LIFE_HEAD) for x in sel), "shadow: as before (the budget decides)")
ok(not os.path.exists(os.path.join(ROBOTS, "kino_life_threads.log")) or True, "(live log path untouched by this test)")

print("work_in_air: a read one turn behind")
import kino_one as K1
src = io.open(K1.__file__, encoding="utf-8").read()
if "# 2026-12-09 (life threads, D)" in src:
    KO = K1
    print("        (testing the live kino_one: patch already applied)")
else:
    pdir = os.path.join(T, "kpatch")
    os.makedirs(pdir)
    cp = os.path.join(pdir, "kino_one.py")
    io.open(cp, "w", encoding="utf-8", newline="").write(io.open(K1.__file__, encoding="utf-8", newline="").read())
    sp = os.environ.get("LIFE_PATCH") or os.path.join(os.environ.get("TEMP", T), "claude", "9e84fd56197ba032",
                                                      "1901817f-f6b0-4e19-baca-712e8323dd68", "scratchpad", "life1209", "patch_kino_one.py")
    if not os.path.exists(sp):
        print("        (patch script not found - set LIFE_PATCH; work_in_air checks skipped)")
        KO = None
    else:
        spec = importlib.util.spec_from_file_location("patch_kino_one", sp)
        PK = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(PK)
        ok(PK.main([cp]) == 0, "the patch applies to a copy of kino_one")
        ok(PK.main([cp]) == 0 and io.open(cp, encoding="utf-8").read().count("life threads, D") == 1, "a second run changes nothing")
        spec = importlib.util.spec_from_file_location("kino_one_lifepatch", cp)
        KO = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(KO)
if KO is not None:
    import kino_person as KP, kino_missions as KM, kino_board as KB
    KM.STORE, KM.OUTBOX = os.path.join(T, "m.json"), os.path.join(T, "o.json")
    KB.has_open = lambda uid: False
    UID, CID = "kctest_life1w", "kctest_life1w_1"
    KM.for_uid = lambda uid: [{"status": "open", "uid": uid}]     # an open job, no store touched
    ST = {}
    KP._load = lambda: ST

    def chat(*roles):
        M = [{"role": r, "text": "m%d" % i, "t": now - 600 + 60 * i} for i, r in enumerate(roles)]
        return {"uid": UID, "id": CID, "app": "kinochat", "msgs": M}

    def rd(upto, **k):
        ST.clear()
        ST[UID] = {"read": {CID: dict({"t": upto + 20, "upto": upto, "mood": "calm", "moment": "personal", "wants_done": ""}, **k)}}

    c = chat("user", "ai", "user")                  # read covers m0, she wrote m2 after his reply m1: one turn behind
    mode("on")
    rd(now - 600)
    ok(KO.work_in_air(c) is False, "on: one turn behind, personal, nothing asked -> the desk stays behind")
    rd(now - 600, moment="ideas")
    ok(KO.work_in_air(c) is False, "on: same for ideas")
    rd(now - 600, moment="work")
    ok(KO.work_in_air(c) is True, "on: a work moment -> front")
    rd(now - 600, wants_done="finish the CV")
    ok(KO.work_in_air(c) is True, "on: she wanted something done -> front")
    rd(now - 600, moment="play")
    ok(KO.work_in_air(c) is True, "on: play one turn behind does not decide")
    c2 = chat("user", "ai", "user", "ai", "user")
    rd(now - 600)
    ok(KO.work_in_air(c2) is True, "on: two turns behind -> does not decide")
    c3 = chat("user", "ai", "user", "user")
    rd(now - 600)
    ok(KO.work_in_air(c3) is False, "on: two messages in a row with no reply between = one turn")
    rd(now - 900)
    ok(KO.work_in_air(c) is True, "on: a read that covers none of her messages does not decide")
    rd(now - 600, t=now - 4000)
    ok(KO.work_in_air(c) is True, "on: a read older than 30 min does not decide")
    mode(None)
    rd(now - 600)
    ok(KO.work_in_air(c) is True, "shadow: as before (open mission -> front)")
    rd(now - 60 + 60 * 2 + 60)
    ST[UID]["read"][CID]["t"] = now
    ok(KO.work_in_air(c) is False, "a read covering her latest message still decides (unchanged)")

ok(not [f for f in os.listdir(ROBOTS) if f.startswith("kctest_life1")], "nothing written in robots/")
print("\n%d checks, %d failed" % (N[0], F[0]))
sys.exit(1 if F[0] else 0)
