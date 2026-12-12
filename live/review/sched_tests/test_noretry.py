"""12-12 (owner point 3): a refused "done" with no step since is refused at once (no model call), a step in between lets it
be tried again. Isolated: temp jobs store + own lock, synthetic job, no session record (so no model is ever called)."""
import sys, os, tempfile, threading, time
sys.path.insert(0, r'C:\Projects\KinoliveLines\live\robots')
import kino_missions as K
import kino_work as W
K.STORE = os.path.join(tempfile.mkdtemp(), 'm.json')
K._LK = threading.RLock()
n = time.time()
K._save({"missions": [dict(id='mq1', uid='u1', cid='c1', name='A', status='working', next_t=n - 10, log=[], by=0, t=n,
                           kind='x', title='T', brief='b', what='do x', done_when=['the page shows the new price'])]})
F, R = [], {}


def chk(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        F.append(name)


def run():
    j = {"action": "mission", "id": "mq1", "status": "done"}
    R[1] = W._act0(dict(j), "u1")
    R[2] = W._act0(dict(j), "u1")
    W._RETRY.n = getattr(W._RETRY, "n", 0) + 1      # a step of another kind in between (what _act counts)
    R[3] = W._act0(dict(j), "u1")


t = threading.Thread(target=run); t.start(); t.join()
for k in sorted(R):
    print(k, str(R[k])[:160])
chk("first done refused by the normal check (done_when not checked)", "NOT closed" in str(R[1]))
chk("same done again, nothing in between -> refused at once", str(R[2]).startswith("NOT TRIED AGAIN"))
chk("after a step, the done is checked again (normal path)", "NOT closed" in str(R[3]) and not str(R[3]).startswith("NOT TRIED"))
chk("the job is still open", (K.get('mq1') or {}).get("status") == "working")


def other_thread():
    R[4] = W._act0({"action": "mission", "id": "mq1", "status": "done"}, "u1")


t = threading.Thread(target=other_thread); t.start(); t.join()
chk("another sitting (thread) is not blocked by this one's refusal", not str(R[4]).startswith("NOT TRIED"))
print("ALL OK" if not F else "SOME FAILED")
