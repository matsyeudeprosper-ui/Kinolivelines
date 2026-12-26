"""12-15 (owner: Kino did not see what he had sent): thread_with shows both ways oldest first; the mailbox search finds his own
sent letters; a work-session email to someone he wrote to before is held until he has read the thread ("seen"). Isolated: a
temp world, synthetic addresses, send_now replaced - nothing leaves."""
import sys, os, tempfile
sys.path.insert(0, r'C:\Projects\KinoliveLines\live\robots')
import kino_mail as M
F = []
# 12-25: own stores and locks (the 12-18 one-voice coordination writes kino_onevoice.json - never the live one)
import threading as _th
_TMPI = tempfile.mkdtemp()
M.STORE, M.VSTORE = os.path.join(_TMPI, "kino_mail.json"), os.path.join(_TMPI, "kino_onevoice.json")
M.LOG, M.REVIEW, M.GATES = os.path.join(_TMPI, "kino_mail.log"), os.path.join(_TMPI, "review.jsonl"), os.path.join(_TMPI, "gates.json")
M._LK, M._VLK = _th.RLock(), _th.RLock()


def chk(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        F.append(name)


root = tempfile.mkdtemp()
M.WORLD = root
for d in ("inbox", "outbox"):
    os.makedirs(os.path.join(root, d))
open(os.path.join(root, "outbox", "20261208_181350_sent.txt"), "w", encoding="utf-8").write(
    "To: cafe@example.test\nSubject: Un apercu\n\nBonjour, le site pour 59 EUR.")
open(os.path.join(root, "inbox", "20261209_100000_in.txt"), "w", encoding="utf-8").write(
    "From: Cafe <cafe@example.test>\nDate: Wed, 09 Dec 2026 10:00:00 +0000\nSubject: Re: Un apercu\n\nCombien exactement ?")
t = M.thread_with("Cafe <cafe@example.test>")
_th = t[t.find("oldest first"):]                    # 12-25: the thread's own lines (a header now names the last message first)
chk("thread shows both ways, oldest first", 0 < _th.find("YOU WROTE") < _th.find("THEY WROTE") and "59 EUR" in t and "Combien" in t)
chk("no thread with a stranger", M.thread_with("new@example.test") == "")
lk = M.look("cafe", fresh=False)
chk("the search shows his own sent letter", "YOUR OWN SENT MAIL" in lk and "59 EUR" in lk)
lk2 = M.look("59 EUR", fresh=False)
chk("the search by words he wrote finds his letter", "59 EUR" in lk2 and "YOU WROTE TO cafe@example.test" in lk2)
sent = []
M.send_now = lambda *a, **k: sent.append(a)
M.contacts = lambda: ["cafe@example.test"]
r = M.send("cafe@example.test", "prix", "250 EUR", why="from his work session", seen_thread=False)
chk("held until the thread is read, and the thread is shown", not r["ok"] and "NOT SENT YET" in r["why"] and "59 EUR" in r["why"] and not sent)
chk("work action passes the thread version it read (12-18 one voice: seen_v)", 'seen_v=_seen.get(_to)' in open(r'C:\Projects\KinoliveLines\live\robots\kino_work.py', encoding="utf-8").read())
print("ALL OK" if not F else "SOME FAILED")
