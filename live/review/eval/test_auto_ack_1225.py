"""12-25: an automatic acknowledgement (support ticket, out of office) is not a reply - stage stays 'contacted'.
Synthetic data only: temp store, temp log, own lock, fake model."""
import os, sys, tempfile, json, threading
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_sales as S
import robot_warm as W

tmp = tempfile.mkdtemp()
S.STORE = os.path.join(tmp, "prospects.json")
S.LOG = os.path.join(tmp, "sales.log")
S._LK = threading.RLock()
S._STOP_MEMO.clear(); S._AUTO_MEMO.clear()
json.dump({"items": [
    {"id": "p1", "name": "Acme Studio", "key": "k1", "email": "hello@acme.example", "stage": "contacted", "sent": 1, "history": []},
    {"id": "p2", "name": "Bolt Web", "key": "k2", "email": "team@bolt.example", "stage": "contacted", "sent": 1, "history": []},
]}, open(S.STORE, "w"))
answers = {"[#1] Thank you for contacting Acme support": {"stop": False, "auto": True},
           "Re: overflow help": {"stop": False, "auto": False}}
W.ask_json = lambda sys_, user, **k: answers[[s for s in answers if s in user][0]]
try:
    import kino_story as KST; KST.milestone = lambda *a, **k: None
except Exception:
    pass

ok = fail = 0
def check(name, cond):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name); ok += bool(cond); fail += (not cond)

S.on_mail("Acme <hello@acme.example>", "[#1] Thank you for contacting Acme support", "We received your request.")
p = S.find("hello@acme.example")
check("support-ticket robot: stage stays contacted", p["stage"] == "contacted")
check("support-ticket robot: no reply owed", not p.get("reply_owed"))
check("logged as AUTO-ACK", "AUTO-ACK hello@acme.example" in open(S.LOG, encoding="utf-8").read())
S.on_mail("Bolt <team@bolt.example>", "Re: overflow help", "Yes, what is your day rate?")
q = S.find("team@bolt.example")
check("a person's answer: stage replied", q["stage"] == "replied")
check("a person's answer: reply owed", bool(q.get("reply_owed")))
print("%d/%d PASS" % (ok, ok + fail)); sys.exit(1 if fail else 0)
