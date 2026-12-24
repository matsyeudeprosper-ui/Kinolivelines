"""kino_review 12-24 (owner via ChatGPT: "you or Dot review all Kino messages going out as fast as possible; if Dot is not
available Claude reviews; amend Kino each time he makes a mistake"). Synthetic only: temp store, temp cases, stubbed reviewer
and decision - no model, no Bridge, no send."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_review as R

ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)

tmp = tempfile.mkdtemp()
R.on = lambda: True
R.LOG = os.path.join(tmp, "rev.log")
R.CASES = os.path.join(tmp, "cases.jsonl")
R.record = lambda to, now=None, **k: "NOTHING ON RECORD for this address."
st = os.path.join(tmp, "rev.json")
now = 1_800_000_000.0
posted, sent, calls = [], [], []
def send(to, s, b, w):
    sent.append((to, s, b)); return {"sent": True}
def rev(verdict, notes=("fix it",), cls="unsupported_claim", pr="never promise what the record does not show"):
    def f(system, user):
        calls.append((system, user)); return {"verdict": verdict, "notes": list(notes), "error_class": cls, "principle": pr}
    return f

# --- Dot not active: Claude reviews at once (seconds, not 45 min)
g = R.gate("a@one.test", "Hi", "We deliver in 24 h guaranteed.", "lead", now, st, posted.append, fresh=False,
           review=rev("REVISE", ["drop 'guaranteed' - no record of a 24 h delivery"]))
check("Dot inactive: Claude reviews at once, REVISE held with notes", g[0] == "held" and "REVIEW (Claude" in g[1]
      and "guaranteed" in g[1] and not posted)
check("the reviewer is told it is independent and sees channel + recipient", calls and "independent reviewer" in calls[0][0]
      and "CHANNEL: email" in calls[0][1] and "@one.test" in calls[0][1])
cs = [json.loads(x) for x in open(R.CASES, encoding="utf-8")]
check("REVISE recorded as a case (class, principle, reviewer, disposition)", len(cs) == 1 and cs[0]["reviewer"] == "claude"
      and cs[0]["error_class"] == "unsupported_claim" and cs[0]["principle"] and cs[0]["disposition"] == "returned to him")
check("same text again: still held, no new review (fingerprint)",
      R.gate("a@one.test", "Hi", "We deliver in 24 h guaranteed.", "", now + 30, st, None, fresh=False,
             review=lambda *a: 1 / 0)[0] == "held")
g = R.gate("a@one.test", "Hi", "We can usually deliver within a few days.", "lead", now + 60, st, None, fresh=False,
           review=rev("PASS", []))
check("his rewrite is a new fingerprint, reviewed again, PASS goes", g == ("go", "reviewed: PASS (Claude)"))
check("a passed letter goes when sent again (no second review)",
      R.gate("a@one.test", "Hi", "We can usually deliver within a few days.", "", now + 90, st, None, fresh=False,
             review=lambda *a: 1 / 0)[0] == "go")

# --- recipient is part of the fingerprint
check("same words to another address: reviewed on its own",
      R.gate("b@two.test", "Hi", "We can usually deliver within a few days.", "", now, st, None, fresh=False,
             review=rev("HOLD", ["she has not answered your first message"], "repeat_contact",
                        "one touch per person: no second message before a reply"))[0] == "held")

# --- review loop bounded
for i in range(R.MAX_REVIEWS_H):
    R.gate("c@three.test", "S", "draft %d" % i, "", now + i, st, None, fresh=False, review=rev("REVISE"))
g = R.gate("c@three.test", "S", "draft 9", "", now + 100, st, None, fresh=False, review=lambda *a: 1 / 0)
check("4 versions in an hour: the next is not reviewed", g[0] == "held" and "Stop rewriting" in g[1])

# --- reviewer out: queued, retried by the poll, never sent unreviewed
g = R.gate("d@four.test", "S", "Body four", "", now, st, None, fresh=False, review=lambda *a: None)
check("reviewer out: held, queued for retry", g[0] == "held" and R._load(st)["items"][R._key("d@four.test", "S", "Body four")]
      ["state"] == "waiting")
r = R.settle(now + 120, ask=lambda *a: 1 / 0, send=send, repo=tmp, path=st, review=rev("PASS", []))
check("next poll: Claude PASS -> sent as he wrote, no decision call", r == {"sent": 1} and sent[-1] == ("d@four.test", "S", "Body four"))

# --- Dot active: she gets it; silent past WAIT_S -> Claude; his revision re-reviewed
g = R.gate("e@five.test", "S", "Body five", "", now, st, posted.append, fresh=True)
check("Dot active: request goes to her, WAIT_S is minutes", g[0] == "held" and len(posted) == 1 and R.WAIT_S <= 10 * 60)
check("before WAIT_S: no Claude review", R.settle(now + R.WAIT_S - 5, ask=lambda *a: 1 / 0, send=send, repo=tmp, path=st,
                                                   review=lambda *a: 1 / 0) == {})
asked = []
def decide(sys_, user):
    asked.append(user); return {"action": "send", "subject": "S", "body": "Body five, fixed", "why": "notes applied"}
n = len(sent)
r = R.settle(now + R.WAIT_S + 5, ask=decide, send=send, repo=tmp, path=st, review=rev("REVISE", ["say it is AI-assisted"]))
check("Dot silent: Claude REVISE, Kino decides, his revision is re-reviewed and DROPPED when it fails",
      asked and "CLAUDE'S REVIEW (REVISE" in asked[0] and r == {"dropped": 1} and len(sent) == n)
g = R.gate("f@six.test", "S", "Body six", "", now, st, posted.append, fresh=True)
r = R.settle(now + R.WAIT_S + 5, ask=lambda *a: {"action": "send", "subject": "S", "body": "Body six v2", "why": "ok"},
             send=send, repo=tmp, path=st, review=lambda s_, u: {"verdict": "REVISE" if "Body six\n" in u or u.endswith("Body six")
                                                                  else "PASS", "notes": ["x"]})
check("revision that passes re-review is sent", r == {"sent": 1} and sent[-1] == ("f@six.test", "S", "Body six v2"))

# --- learning loop
L = R.lessons(path=R.CASES)
check("lessons: recent distinct principles go back to him", "one touch per person" in L and "never promise" in L
      and L.startswith("LESSONS"))
check("decision prompt carries the lessons", "LESSONS FROM YOUR LAST REVIEWED MESSAGES" in asked[0])
cs = [json.loads(x) for x in open(R.CASES, encoding="utf-8")]
check("cases are redacted (no full addresses, no chat keys)", all("@" not in c["to_domain"] for c in cs))
R.gate("g@seven.test", "S", "Chat https://chat.kinoverseai.com/kinochat?k=SECRET1 mail me@x.test", "", now, st, None,
       fresh=False, review=rev("REVISE"))
last = json.loads(open(R.CASES, encoding="utf-8").read().strip().split("\n")[-1])
check("case body redacted", "SECRET1" not in last["body"] and "me@x.test" not in last["body"])

# --- reviewer parsing
check("bad verdict -> None (retried, never a silent pass)",
      R.claude_review("x@y.test", "s", "b", now=now, ask=lambda *a: {"verdict": "maybe"}) is None)
check("non-JSON -> None", R.claude_review("x@y.test", "s", "b", now=now, ask=lambda *a: None) is None)
check("reviewer error -> None", R.claude_review("x@y.test", "s", "b", now=now, ask=lambda *a: 1 / 0) is None)
check("REVIEW_SYS covers the owner's error classes", all(w in R.REVIEW_SYS for w in (
    "second message", "buyer as a", "unclear fee", "hides that Kino is an AI", "Do NOT block for style")))
check("switch off: everything goes", (setattr(R, "on", lambda: False), R.gate("z@z.test", "s", "b", "", now, st))[1][0] == "go")
R.on = lambda: True

print("\n%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
