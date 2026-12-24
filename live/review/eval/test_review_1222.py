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
R.CASES = os.path.join(tmp, "cases.jsonl")
R.dot_fresh = lambda now=None: True          # Dot active in these tests (12-24 flow: Claude reviews when she is not)
CLAUDE = []
def claude_stub(to, s_, b, why="", ch="email", now=None, ask=None):
    CLAUDE.append((to, b)); return {"by": "claude", "verdict": "pass" if "Revised" in b else "revise", "text": "say it is AI-assisted",
                                    "error_class": "identity", "principle": "say plainly an AI writes"}
R.claude_review = claude_stub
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
asked = []
def ask(sys_, user):
    asked.append(user); return {"action": "send", "subject": SUB, "body": BODY, "why": "still open, words verified"}
r = R.settle(now + 300, ask=ask, send=send, repo=repo, path=store)
check("PASS (12-24 fast): his own send decision stands - no second decision call", not asked)
check("PASS + his send: sent", r == {"sent": 1} and sent == [(TO, SUB, BODY)])
check("after his decision the gate lets that letter go", R.gate(TO, SUB, BODY, "", now + 400, store, post)[0] == "go")

# REVISE -> his revision leaves, and passes the gate
B2 = "Second letter body"
R.gate("b@two.test", "Offer", B2, "lead", now, store, post)
dot_says(posted[-1]["id"], "REVISE: 1) say the editor has not confirmed yet 2) one question only")
asked.clear()
def ask2(sys_, user):
    asked.append(user); return {"action": "send", "subject": "Offer", "body": "Revised body", "why": "took both notes"}
r = R.settle(now + 600, ask=ask2, send=send, repo=repo, path=store)
check("REVISE: Kino reads Dot's notes", asked and "has not confirmed" in asked[0] and "REVISE" in asked[0])
check("REVISE: his revision is sent", r == {"sent": 1} and sent[-1] == ("b@two.test", "Offer", "Revised body"))
check("his revised words pass the gate (re-reviewed: PASS)", R.gate("b@two.test", "Offer", "Revised body", "", now + 700, store, post)[0] == "go")
check("the original unrevised words do not pass", R.gate("b@two.test", "Offer", B2, "", now + 700, store, post)[0] == "held")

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
check("never sent from the queue after a day", R.settle(now + R.STALE_S + 1, ask=lambda *a: 1 / 0, send=send, repo=repo, path=store).get("stale") == 1
      and json.load(open(store))["items"][R._key("d@four.test", "Hi", "Fourth")]["state"] == "stale")

# no answer -> UNREVIEWED, Kino decides alone, no auto-send
t5 = now + 1000
R.gate("e@five.test", "Hi", "Fifth", "lead", t5, store, post)
check("before the wait: no decision asked", R.settle(t5 + R.WAIT_S - 5, ask=lambda *a: 1 / 0, send=send, repo=repo, path=store) == {})
asked.clear()
n = len(sent)
r = R.settle(t5 + R.WAIT_S + 5, ask=lambda s_, u: asked.append(u) or {"action": "drop", "why": "need gone"}, send=send, repo=repo, path=store)
check("Dot silent past the wait: Claude reviews, notes go back to Kino, nothing auto-sent",
      asked and "CLAUDE'S REVIEW (REVISE" in asked[0] and len(sent) == n and r == {"dropped": 1})

# bounded queue
for i in range(R.MAX_WAIT):
    R.gate("q%d@q.test" % i, "s", "b", "", t5, store, post)
check("bounded queue: the next one is not queued", R.gate("over@q.test", "s", "b", "", t5, store, post)[1].startswith("NOT SENT"))

# Bridge down -> letter not stuck
def bad(m): raise RuntimeError("down")
g = R.gate("f@six.test", "x", "y", "", now, store + ".2", bad)
check("Bridge down: Claude reviews at once instead (never unreviewed)", g[0] == "held" and "REVIEW (Claude" in g[1])
check("verdict word read only in capitals", R.verdict_of("I pass on details. HOLD") == "hold" and R.verdict_of("looks fine") == "")
# 12-23 night: a dropped address is not re-reviewed for 6 h; he gets his decision + Dot's notes back
st3 = store + ".cool"
R.gate("cool@x.test", "S", "first try", "lead", now, st3, post)
dd = R._load(st3); it = list(dd["items"].values())[0]
it.update(state="dropped", decision={"action": "drop", "why": "post closed", "at": now + 60}, review={"text": "keep ORCHID"})
R._save(dd, st3)
g = R.gate("cool@x.test", "S", "second try", "lead", now + 3600, st3, post)
check("cooldown: new draft to a dropped address is held with his reason and Dot's notes",
      g[0] == "held" and "post closed" in g[1] and "keep ORCHID" in g[1])
check("cooldown ends after 6 h", R.gate("cool@x.test", "S", "third try", "lead", now + 7 * 3600, st3, post)[1].startswith("HELD FOR REVIEW"))
check("cooldown is per address", R.gate("other@x.test", "S", "b", "lead", now + 3600, st3, post)[1].startswith("HELD FOR REVIEW"))
# 12-23 night: the final decision sees the record (open check, requirements vs preferences, letters that left)
L = {"https://x.test/job": {"reach": {"detail": "boss@x.test"}, "posted": now - 5 * 86400, "open_checked_at": now - 3600,
                            "source_check": {"still_open": True}, "prefers": "an individual", "eligible": True,
                            "requirements": [{"need": "US-based", "you_meet": False}]}}
rec = R.record("boss@x.test", now, leads=L, history=(0, 0))
check("record: recent open check shown", "1 h ago" in rec and "still_open: True" in rec)
check("record: preference vs mandatory requirement", "an individual" in rec and "US-based (you do not meet it)" in rec)
check("record: never written to", "never written" in rec)
check("record: unknown address", "LETTERS THAT LEFT TO THIS ADDRESS: 2" in R.record("no@y.test", now, leads=L, history=(2, now - 7200)))
check("decide prompt says preferences are not requirements", "PREFERENCE" in R.DECIDE_SYS and "REWRITE" in R.DECIDE_SYS)
print("\n%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
