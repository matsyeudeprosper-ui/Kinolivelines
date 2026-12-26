import sys, os, tempfile
sys.path.insert(0, r'C:\Projects\KinoliveLines\live\robots')
import kino_ops as O, kino_mail as M
O.STORE = os.path.join(tempfile.mkdtemp(), 'ops.json'); O.LOCK_NAME = 'kino_ops_test_%d' % os.getpid()
# 12-25: own stores and locks (the 12-18 one-voice coordination writes kino_onevoice.json - never the live one)
import threading as _th
_TMPI = tempfile.mkdtemp()
M.STORE, M.VSTORE = os.path.join(_TMPI, "kino_mail.json"), os.path.join(_TMPI, "kino_onevoice.json")
M.LOG, M.REVIEW, M.GATES = os.path.join(_TMPI, "kino_mail.log"), os.path.join(_TMPI, "review.jsonl"), os.path.join(_TMPI, "gates.json")
M._LK, M._VLK = _th.RLock(), _th.RLock()
M.contacts = lambda: ["c@example.org"]; M._check = lambda t: (True, ""); M.chat_invite = lambda a, b: "inv"
mode = ["unsure"]; sent = []
def sn(a, s, b, files=None):
    if mode[0] == "unsure": raise M.MailUncertain("timeout after DATA")
    if mode[0] == "fail": raise ConnectionRefusedError("no")
    sent.append(a)
M.send_now = sn
M._load = lambda: {"sent": []}
F = []
def chk(n, c):
    print(("PASS " if c else "FAIL ") + n)
    if not c: F.append(n)
r1 = M.send("c@example.org", "S", "B")
chk("connection broke after DATA -> UNCERTAIN, not sent, not raised", not r1["ok"] and r1["why"].startswith("UNCERTAIN"))
r2 = M.send("c@example.org", "S", "B")
chk("the same letter again -> refused (may already be with them)", not r2["ok"] and "may already have reached them" in r2["why"])
mode[0] = "ok"
r3 = M.send("c@example.org", "S", "B", checked="not in sent box")
chk("12-18 one voice: an uncertain letter is never resent blindly, even after a check", not r3["ok"] and not sent)
mode[0] = "fail"
try:
    r4 = M.send("c@example.org", "S2", "B"); chk("a refused connection -> not sent", not r4.get("sent"))
except Exception as e:
    chk("a refused connection -> not sent (raised %s)" % type(e).__name__, True)
mode[0] = "ok"
r5 = M.send("c@example.org", "S2", "B")
chk("a new letter after a clean failure goes out once", r5.get("sent") and sent == ["c@example.org"])
print("ALL OK" if not F else "SOME FAILED")
sys.exit(1 if F else 0)
