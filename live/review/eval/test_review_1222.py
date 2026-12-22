"""kino_review (12-22, Dot = content reviewer): synthetic loop, temp store + temp Bridge, no live send, no model."""
import json, os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_review as R
import kino_coordination as KCo

ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)

tmp = tempfile.mkdtemp()
store = os.path.join(tmp, "rev.json")
repo = os.path.join(tmp, "bridge")
os.makedirs(os.path.join(repo, KCo.ROOT, "messages", "dot"))
R.on = lambda: True
R.LOG = os.path.join(tmp, "rev.log")
posted, sent = [], []
post = posted.append
def send(to, s, b, w):
    sent.append((to, s, b)); return {"sent": True}
def dot_says(mid, text):
    m = KCo.new_msg("kino", "acknowledgement", "re: review", text, reply_to=mid, frm="dot")
    json.dump(m, open(os.path.join(repo, KCo.ROOT, "messages", "dot", m["id"] + ".json"), "w"))

now = 1_800_000_000.0
TO, SUB = "hello@example-shop.test", "Video editors for your channel"
BODY = "Hi, I saw your post. Chat: https://chat.kinoverseai.com/kinochat?k=SECRET123 - write me at me@x.test"
g, w = R.gate(TO, SUB, BODY, "public post asking for editors", now, store, post)
check("first letter held for review", g == "held" and "HELD FOR REVIEW" in w)
m = posted[0]
check("request goes to dot as research_request CONTENT REVIEW", m["to"] == ["dot"] and m["type"] == "research_request" and "CONTENT REVIEW" in m["subject"])
check("draft redacted: no token, no address", "SECRET123" not in m["body"] and "hello@" not in m["body"] and "me@x.test" not in m["body"] and "@example-shop.test" in m["body"])
g2, _ = R.gate(TO, SUB, BODY, "", now + 60, store, post)
check("same letter again: still held, no second request", g2 == "held" and len(posted) == 1)
check("settle before answer: nothing sent", R.settle(now + 120, ask=None, send=send, repo=repo, path=store) == {} and not sent)
dot_says(m["id"], "PASS - clear, honest, one next step.")
r = R.settle(now + 300, ask=lambda *a: 1 / 0, send=send, repo=repo, path=store)
check("PASS: sent as written, no model call", r == {"pass": 1} and sent == [(TO, SUB, BODY)])
check("after PASS the gate lets that letter go", R.gate(TO, SUB, BODY, "", now + 400, store, post)[0] == "go")

# REVISE -> he decides; his revision leaves, and passes the gate
B2 = "Second letter body"
R.gate("b@two.test", "Offer", B2, "lead", now, store, post)
dot_says(posted[-1]["id"], "REVISE: 1) say the editor has not confirmed yet 2) one question only")
asked = []
def ask(sys_, user):
    asked.append(user); return {"action": "send", "subject": "Offer", "body": "Revised body", "why": "took both notes"}
r = R.settle(now + 600, ask=ask, send=send, repo=repo, path=store)
check("REVISE: Kino reads Dot's notes", asked and "has not confirmed" in asked[0] and "REVISE" in asked[0])
check("REVISE: his revision is sent", r == {"decided": 1} and sent[-1] == ("b@two.test", "Offer", "Revised body"))
check("his revised words pass the gate (no second review)", R.gate("b@two.test", "Offer", "Revised body", "", now + 700, store, post)[0] == "go")

# HOLD -> he drops it
R.gate("c@three.test", "Hey", "Third", "lead", now, store, post)
dot_says(posted[-1]["id"], "HOLD - the post says no solicitation.")
n = len(sent)
r = R.settle(now + 600, ask=lambda *a: {"action": "drop", "why": "group forbids it"}, send=send, repo=repo, path=store)
check("HOLD + his drop: nothing sent", r == {"dropped": 1} and len(sent) == n)
check("dropped letter stays held", R.gate("c@three.test", "Hey", "Third", "", now + 700, store, post)[0] == "held")

# brain out -> retried, not lost
R.gate("d@four.test", "Hi", "Fourth", "lead", now, store, post)
dot_says(posted[-1]["id"], "REVISE: shorter")
check("brain out: kept waiting", R.settle(now + 600, ask=lambda *a: None, send=send, repo=repo, path=store) == {}
      and json.load(open(store))["items"][R._key("d@four.test", "Hi", "Fourth")]["state"] == "waiting")

# no answer -> goes after the wait, marked timeout
R.gate("e@five.test", "Hi", "Fifth", "lead", now, store, post)
R.settle(now + R.WAIT_S - 5, ask=lambda *a: None, send=send, repo=repo, path=store)
check("before the wait: not sent", sent[-1][0] != "e@five.test")
R.settle(now + R.WAIT_S + 5, ask=lambda *a: None, send=send, repo=repo, path=store)
check("no answer: goes after the wait, marked timeout", sent[-1][0] == "e@five.test"
      and json.load(open(store))["items"][R._key("e@five.test", "Hi", "Fifth")]["state"] == "timeout")

# Bridge down -> letter not stuck
def bad(m): raise RuntimeError("down")
check("Bridge down: letter goes unreviewed", R.gate("f@six.test", "x", "y", "", now, store, bad)[0] == "go")
check("verdict word read only in capitals", R.verdict_of("I pass on details. HOLD") == "hold" and R.verdict_of("looks fine") == "")
print("\n%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
