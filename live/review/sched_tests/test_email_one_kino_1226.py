"""2026-12-26 owner: One Kino through email too - a reply inside an existing thread must not introduce Kino again.
Root cause: the reviewer's record counted only letters SINCE their last reply ("you have never written to them"), and the
thread block carried no 'already known' fact. Synthetic only: temp WORLD inbox/outbox, a fake reviewer, no live stores."""
import os, sys, tempfile, time, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_mail as KM
import kino_review as R

ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
    print(("ok   " if cond else "FAIL ") + name)

tmp = tempfile.mkdtemp(prefix="kmail1226_")
KM.WORLD = tmp
for f in ("inbox", "outbox"):
    os.makedirs(os.path.join(tmp, f))
KM._COPIES.clear(); KM._IDX.clear()
ME, P = "kino@kino.test", "provider@example.test"

def put(folder, name, frm, to, when, subj, body):
    d = time.strftime("%a, %d %b %Y %H:%M:%S +0000", time.gmtime(when))
    open(os.path.join(tmp, folder, name), "w", encoding="utf-8").write(
        "From: %s\nTo: %s\nDate: %s\nSubject: %s\n\n%s\n" % (frm, to, d, subj, body))
    KM._COPIES.clear(); KM._IDX.clear()

now = time.time()
# 0: nothing yet -> first contact
check("no exchange -> exchange zero", KM.exchange(P)["out"] == 0 and KM.exchange(P)["in"] == 0)
check("no exchange -> no known line", KM.known_line(P) == "")
rec0 = R.record(P, now, leads={})
check("record: first contact asks for the AI disclosure", "first contact" in rec0 and "never written" in rec0)

# 1: they write first, he answers (the real shape: they wrote, he replied with his first letter)
put("inbox", "a1.txt", P, ME, now - 2 * 86400, "Cleanup", "Hi Kino, can you help?")
rec1 = R.record(P, now, leads={})
check("they wrote, he never did -> his first letter must disclose", "never wrote" in rec1 and "AI" in rec1)
put("outbox", "b1_sent.txt", ME, P, now - 2 * 86400 + 3600, "Re: Cleanup", "Hello - I'm Kino, an AI at Kinoverse.")
# 2: they answer -> under the old count 'unanswered' was 0 = "you have never written to them"
put("inbox", "a2.txt", P, ME, now - 86400, "Re: Cleanup", "Yes, I agree to the terms.")
check("unanswered is 0 after their reply (the old, misleading count)", KM.unanswered(P, now)[0] == 0)
x = KM.exchange(P)
check("exchange counts both ways", x["out"] == 1 and x["in"] == 2)
rec2 = R.record(P, now, leads={})
check("record no longer says 'never written' in an ongoing thread", "never written" not in rec2 and "never wrote" not in rec2)
check("record says existing conversation + no re-introduction", "EXISTING conversation" in rec2 and "identity_repeat" in rec2)
check("record keeps the old test key", "LETTERS THAT LEFT TO THIS ADDRESS: 1" in rec2)
kl = KM.known_line(P)
check("known line present once known", kl.startswith("YOU ARE ALREADY KNOWN TO THEM") and "do not introduce yourself" in kl)
th = KM.thread_with(P, mine=[ME])
check("thread block opens with the known fact", "YOU ARE ALREADY KNOWN TO THEM" in th)

# 3: second reply in thread -> still known, counts grow
put("outbox", "b2_sent.txt", ME, P, now - 3600, "Re: Cleanup", "Thanks, noted.")
check("two letters out counted", KM.exchange(P)["out"] == 2 and "2 times" in KM.known_line(P))

# 4: the reviewer prompt: disclosure first-message-only, repeated intro is the error
check("REVIEW_SYS: first message must disclose", "FIRST message to a person" in R.REVIEW_SYS)
check("REVIEW_SYS: repeated intro in a reply is the error", "identity_repeat" in R.REVIEW_SYS)

# 5: fake reviewer sees the true record (no live call)
seen = {}
def fake(sys_, user):
    seen["u"] = user
    return {"verdict": "PASS", "notes": [], "error_class": "none", "principle": ""}
R.HERE = tmp                                   # no live kino_demand.json read
rv = R.claude_review(P, "Re: Cleanup", "Thanks, here is the next step.", ask=fake, now=now)
check("claude review got the existing-thread record", rv and rv["verdict"] == "pass" and "EXISTING conversation" in seen["u"])

# 6: lessons learned against the broken record are not fed back
cases = os.path.join(tmp, "cases.jsonl")
with open(cases, "w", encoding="utf-8") as f:
    f.write(json.dumps({"t": R.RECORD_FIX_T - 100, "error_class": "unsupported_claim", "principle": "write as a first contact"}) + "\n")
    f.write(json.dumps({"t": R.RECORD_FIX_T - 100, "error_class": "unclear_fee", "principle": "one clear price"}) + "\n")
L = R.lessons(path=cases, within_s=10 ** 9)
check("old prior-contact lessons dropped, others kept", "first contact" not in L and "one clear price" in L)

# 7: a different address is unaffected (by address only)
check("other address still first contact", KM.known_line("other@example.test") == "")

# 8: the same record for a private channel (one conversation core), temp DB
import kino_conv as KCV
KCV.configure(db=os.path.join(tmp, "conv.db"), log=os.path.join(tmp, "conv.log"))
ck = KCV.ckey_of("instagram", "someone")
check("conv: no store yet -> not tracked, never 'first contact'", "not tracked" in R._exchange_line(ck, now))
KCV.ingest("instagram", "someone", "hello", ext_id="m1", t=now - 600)
KCV.ingest("instagram", "someone", "hi, I'm Kino, an AI", ext_id="m2", t=now - 500, direction="out", status="sent")
KCV.ingest("instagram", "someone", "ok thanks", ext_id="m3", t=now - 400)
ln = R._exchange_line(ck, now)
check("conv: existing conversation on a private channel", "EXISTING conversation" in ln and ": 1 (" in ln)

print("\n%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
