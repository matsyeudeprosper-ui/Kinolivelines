"""synthetic test for kino_mail_autoapprove + kino_mail.mail_free (temp gates file, fake cards, fake check/decide)"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots"))
import kino_mail as KM, kino_mail_autoapprove as KMA
P = F = 0
def check(name, cond):
    global P, F
    P, F = P + bool(cond), F + (not cond)
    print(("PASS " if cond else "FAIL ") + name)
d = tempfile.mkdtemp()
KM.GATES, KM.REVIEW, KMA.LOG = os.path.join(d, "g.json"), os.path.join(d, "r.jsonl"), os.path.join(d, "a.log")
cards = [{"id": "r1", "kind": "email", "status": "waiting", "command": json.dumps({"to": "a@example.test", "subject": "Hi", "body": "good letter"})},
         {"id": "r2", "kind": "email", "status": "waiting", "command": json.dumps({"to": "b@example.test", "subject": "Hi", "body": "bad letter"})},
         {"id": "r3", "kind": "email", "status": "approved", "command": json.dumps({"to": "c@example.test", "subject": "x", "body": "good"})},
         {"id": "r4", "kind": "admin", "status": "waiting", "command": "dir"}]
done = []
run = lambda: KMA.run(check=lambda t: ("good" in t, "too pushy"), decide=lambda rid, y, by, note: done.append((rid, y, by)), load=lambda: cards)
check("switch missing -> nothing sent", run() == 0 and not done and not KM.mail_free())
json.dump({"mail_without_card": False}, open(KM.GATES, "w"))
check("switch off -> nothing sent", run() == 0 and not done)
json.dump({"mail_without_card": True}, open(KM.GATES, "w"))
check("switch on -> mail_free", KM.mail_free())
check("one card passes the check", run() == 1)
check("only the waiting email that passed is approved, by claude-review", done == [("r1", True, "claude-review")])
rv = [json.loads(l) for l in open(KM.REVIEW, encoding="utf-8")]
check("noted for review", len(rv) == 1 and rv[0]["to"] == "a@example.test")
check("failed one logged as kept for the owner", "KEPT r2" in open(KMA.LOG, encoding="utf-8").read())
print("%d passed, %d failed" % (P, F))
