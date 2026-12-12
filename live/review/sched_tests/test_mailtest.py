import sys, os, tempfile
sys.path.insert(0, r'C:\Projects\KinoliveLines\live\robots')
import kino_ops as O, kino_mail as M
O.STORE = os.path.join(tempfile.mkdtemp(), 'ops.json'); O.LOCK_NAME = 'kino_ops_test_%d' % os.getpid()
M.contacts = lambda: ["c@example.org"]; M._check = lambda t: (True, ""); M.chat_invite = lambda a, b: "inv"
mode = ["unsure"]; sent = []
def sn(a, s, b, files=None):
    if mode[0] == "unsure": raise M.MailUncertain("timeout after DATA")
    if mode[0] == "fail": raise ConnectionRefusedError("no")
    sent.append(a)
M.send_now = sn
M._load = lambda: {"sent": []}
print(M.send("c@example.org", "S", "B"))
print(M.send("c@example.org", "S", "B")["why"][:60])
mode[0] = "ok"; print(M.send("c@example.org", "S", "B", checked="not in sent box"))
print(M.send("c@example.org", "S", "B")["why"][:50])
mode[0] = "fail"
try: M.send("c@example.org", "S2", "B")
except Exception as e: print("raised", e)
mode[0] = "ok"; print(M.send("c@example.org", "S2", "B"), sent)
