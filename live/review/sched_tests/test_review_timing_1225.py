"""12-25 Dot a82985: per-letter review timing (requested -> answer -> decision -> verified send, fallback reason) and the
report's review_timing section. Temp review store + temp log only; synthetic addresses; nothing sent."""
import os, sys, json, time, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_review as R, kino_comreport as C
n = [0]
def chk(c, w):
    n[0] += 1
    if not c:
        print("FAIL", w); sys.exit(1)
tmpd = tempfile.mkdtemp()
R.LOG = os.path.join(tmpd, "review.log")
R.CASES = os.path.join(tmpd, "cases.jsonl")
R.on = lambda: True
R.record = lambda *a, **k: ""
R.lessons = lambda *a, **k: ""
now = time.time()

# 1) Dot active, answers PASS 90 s later, sent at settle
p1 = os.path.join(tmpd, "a.json")
posted = []
R.gate("a@shop.example.org", "S", "B", "why", now=now, path=p1, post=posted.append, fresh=True, hot=True)
mid = posted[0]["id"]
R.answers = lambda repo=None: {mid: {"id": "dot-x", "body": "PASS fine", "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + 90))}}
sent = []
R.settle(now=now + 100, path=p1, send=lambda *a, **k: sent.append(a) or {"sent": True})
d = json.load(open(p1, encoding="utf-8"))
its = list(d["items"].values())
tm = its[0]["tm"]
chk(len(sent) == 1, "sent once")
chk(tm["requested_at"] == now and abs(tm["answer_at"] - (now + 90)) < 1.5, "dot answer time from her message %s" % tm)
chk(tm.get("reviewer") == "dot" and tm.get("decision") == "send" and tm.get("send_ok") is True and tm["sent_at"] >= now + 100, "decision + verified send")
chk("fallback_reason" not in tm and tm["hot"] is True, "no fallback, hot")
chk(its[0].get("sent", {}).get("ok") is True, "kept copy carries the send record")

# 2) Dot active but late -> Claude backup, fallback dot_late
p2 = os.path.join(tmpd, "b.json")
posted = []
R.gate("b@shop.example.org", "S", "B", "why", now=now, path=p2, post=posted.append, fresh=True, hot=False)
R.answers = lambda repo=None: {}
R.claude_review = lambda *a, **k: {"by": "claude", "verdict": "pass", "text": "ok"}
R.settle(now=now + R.WAIT_S + 5, path=p2, send=lambda *a, **k: {"sent": False, "why": "door closed"})
tm = list(json.load(open(p2, encoding="utf-8"))["items"].values())[0]["tm"]
chk(tm["fallback_reason"] == "dot_late" and tm["reviewer"] == "claude", "dot late -> claude %s" % tm)
chk(tm.get("send_ok") is False and "sent_at" not in tm, "failed send has no sent_at")

# 3) Dot inactive -> inline Claude, reviewer out first -> waiting -> next poll
p3 = os.path.join(tmpd, "c.json")
R.claude_review = lambda *a, **k: None
g, w = R.gate("c@shop.example.org", "S", "B", "why", now=now, path=p3, fresh=False, hot=False)
it = list(json.load(open(p3, encoding="utf-8"))["items"].values())[0]
chk(g == "held" and it["tm"]["fallback_reason"] == "dot_inactive" and it["tm"]["retries"] == 1, "inactive + out %s" % it["tm"])
R.settle(now=now + 60, path=p3, send=lambda *a, **k: {"sent": True})
it = list(json.load(open(p3, encoding="utf-8"))["items"].values())[0]
chk(it["tm"]["fallback_reason"] == "dot_inactive" and it["tm"]["retries"] == 2, "first reason kept, retry counted")
R.claude_review = lambda *a, **k: {"by": "claude", "verdict": "pass", "text": "ok"}
g, w = R.gate("d@shop.example.org", "S", "B", "why", now=now, path=p3, fresh=False, hot=False)
it = [v for v in json.load(open(p3, encoding="utf-8"))["items"].values() if v["to"].startswith("d@")][0]
chk(g == "go" and it["tm"]["decision"] == "send" and it["tm"].get("released_at"), "inline PASS released")

# 4) send rules unchanged: a HOLD with same words still needs a fresh pass (covered elsewhere); gate return untouched
chk(R.gate("d@shop.example.org", "S", "B", "why", now=now + 1, path=p3)[0] == "go", "decided letter still goes")

# 5) report
items = {}
for pth in (p1, p2, p3):
    items.update(json.load(open(pth, encoding="utf-8"))["items"])
items["old"] = {"to": "x@shop.example.org", "t": now, "state": "decided"}
items["fake"] = {"to": "z@example.test", "t": now, "state": "decided", "tm": {"requested_at": now, "sent_at": now + 1}}
items["dry"] = {"to": "q@shop.example.org", "t": now, "state": "decided", "tm": {"requested_at": now, "dry_run": True}}
rt = C.review_timing(now + 200, items=items)
chk(rt["hot"]["letters_stamped"] == 1 and rt["hot"]["verified_sent"] == 1 and rt["hot"]["verified_sent_within_300s"] == "1 of 1 verified sends", "hot lane %s" % rt["hot"])
chk(rt["normal"]["letters_stamped"] == 3 and rt["normal"]["fallback_reason"].get("dot_late") == 1 and rt["normal"]["fallback_reason"].get("dot_inactive") == 2, "normal lane %s" % rt["normal"])
chk(rt["excluded"] == {"letters_before_timing_live": 1, "synthetic_or_dry_run": 2}, "exclusions %s" % rt["excluded"])
chk(rt["hot"]["stages"]["requested_to_answer"]["n"] == 1 and "denominators" in rt, "stage n + denominators")
chk(not os.path.exists(os.path.join(os.path.dirname(R.__file__), "x")) and open(R.LOG).read(), "logs went to temp")
print("ALL OK", n[0])
