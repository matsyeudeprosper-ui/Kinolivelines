"""2026-12-09 kino_lifemem (roadmap S1): storage kept, attention small, privacy scoped. Synthetic, temp store, fake embeddings."""
import os, sys, tempfile, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_lifemem as LM

T = tempfile.mkdtemp(prefix="lmtest_")
LM.DB = os.path.join(T, "lm.sqlite")
LM.LOG = os.path.join(T, "lm.log")
LM.CONFIG = os.path.join(T, "none.json")
TOPICS = ["mother", "job", "marathon", "novel", "weather"]


def fake(texts):                                     # a vector per topic word: same topic -> same direction
    return [[1.0 if w in t else 0.01 for w in TOPICS] for t in texts]


LM.EMBED = fake
ok = fail = 0


def chk(c, m):
    global ok, fail
    ok, fail = ok + bool(c), fail + (not c)
    print(("ok   " if c else "FAIL ") + m)


D = 86400.0
now = time.time()
P, Q = "kctest_lm_a", "kctest_lm_b"
old = LM.add(P, "mother medical tests, results pending", kind="family", importance=5, sensitive=True, t=now - 300 * D)
for i in range(40):
    LM.add(P, "small thing %d about weather" % i, kind="experience", importance=1, t=now - (200 - i) * D)
job = LM.add(P, "looking for a job for months", kind="difficulty", importance=4, t=now - 5 * D)
due = LM.add(P, "marathon race", kind="event", importance=4, t=now - 40 * D, expect_t=now - 2 * D, expect_what="how it went")
LM.add(Q, "mother moving house", kind="family", importance=4, t=now - 3 * D)
chk(LM.count(P) == 43, "no count cap: all 43 situations kept")
A = LM.attention(P, "my mother called the hospital", now=now)
chk(len(A) <= 5, "attention holds at most 5")
chk(A and A[0][1]["sid"] == old, "a 300-day-old important situation comes first when the moment touches it")
chk(all(x["person"] == P for s, x, w, h in A), "attention never returns another person's situation")
A2 = LM.attention(P, "nothing special", now=now)
chk(due in [x["sid"] for s, x, w, h in A2], "an expected development that came due is in mind with no cue")
chk(all(x["status"] == "dormant" for x in LM.all_for(P) if x["sid"] == old), "untouched 300 days reads as dormant, still stored")
LM.develop(P, old, "results came back fine", status="resolved", t=now - D)
chk(any(x["sid"] == old and x["status"] == "resolved" for x in LM.all_for(P)), "resolved is kept, not deleted")
A3 = LM.attention(P, "my mother again", now=now)
chk(old in [x["sid"] for s, x, w, h in A3], "a resolved matter comes back when the moment touches it")
LM.raised(P, [due], t=now)
A4 = LM.attention(P, "nothing special", now=now)
s4 = [s for s, x, w, h in A4 if x["sid"] == due]
s2 = [s for s, x, w, h in A2 if x["sid"] == due]
chk(not s4 or s4[0] < s2[0], "brought up just now -> sinks")
b = LM.block(P, "my mother", now=now)
chk(LM.HEAD in b and "sensitive" in b and "since" in b, "block: head, sensitive mark, history")
chk(LM.correct(P, job, "looking for a nursing job for months"), "correct works")
chk(any(h["kind"] == "corrected" for h in LM.history(P, job)), "old wording kept in history")
chk(LM.forget(P, job), "forget works")
chk(job not in [x["sid"] for x in LM.all_for(P)] and not LM.history(P, job)[:-1], "forgotten: gone from reads, words erased")
chk(not LM.develop(P, job, "x"), "a forgotten situation is not revived")
chk(not LM.develop(Q, due, "x") and LM.count(Q) == 1, "person B cannot reach person A situation ids (own id space)")
ids = LM.from_read(P, [{"id": due, "status": "update", "news": "finished in 4h"},
                       {"id": "", "status": "new", "what": "started piano lessons", "kind": "interest"}],
                   upcoming={"what": "job interview on Friday", "due": now + 3 * D})
chk(len(ids) == 3 and LM.count(P) == 44, "from_read: update + new + upcoming event")
R = "kctest_lm_c"
o = LM.capture_h3(R, [{"id": "", "what": "novel about childhood", "status": "new", "news": ""}], None,
                  [{"id": "t1", "what": "novel about childhood"}], now)
chk(len(o) == 1 and LM.by_h3(R, "t1") == o[0], "shadow: a new human3 thread is mirrored with its id")
LM.capture_h3(R, [{"id": "t1", "what": "novel about childhood", "status": "update", "news": "wrote 3 pages"}], None, [], now + 60)
chk(LM.count(R) == 1 and any(h["text"] == "wrote 3 pages" for h in LM.history(R, o[0])), "shadow: an update lands on the mirror")
LM.capture_h3(R, [{"id": "t1", "what": "novel about childhood", "status": "resolved", "news": ""}], None, [], now + 120)
chk([x["status"] for x in LM.all_for(R)] == ["resolved"], "shadow: human3 deletes a resolved thread; here it is kept as resolved")
LM.from_read(R, [{"id": "", "status": "new", "what": "novel about childhood"}], now=now + 180)
chk(LM.count(R) == 1, "on: a 'new' item that is an existing situation by meaning is not doubled")
print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
