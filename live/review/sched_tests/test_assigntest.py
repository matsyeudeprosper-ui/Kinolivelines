import sys, os, tempfile, threading, time
sys.path.insert(0, r'C:\Projects\KinoliveLines\live\robots')
import kino_missions as K
K.STORE = os.path.join(tempfile.mkdtemp(), 'm.json')
K._LK = threading.RLock()
n = time.time()
ok = True


def chk(name, cond):
    global ok
    ok = ok and cond
    print(("PASS " if cond else "FAIL ") + name)


base = dict(uid='u1', cid='c1', name='A', status='watching', next_t=n + 9999, by=0, t=n - 3600, title='T', what='x',
            done_when=['a', 'b'], log=[])
K._save({"missions": [dict(base, id='v', pending_verify={"t": n - 100, "tries": 0, "next": n - 1, "tell": ""})]})

# 1. refused close backs off: try 1 -> next in 600 s, not again in the same minute
K.retry_pending(n)
m = K.get('v')
chk("refused close: still open", m['status'] in K.OPEN)
chk("try 1 -> next try 10 min later", abs(float(m['pending_verify']['next']) - (n + 600)) < 2)
r = K.retry_pending(n + 60)
chk("no retry a minute later", r == [])
K.retry_pending(n + 601)
chk("try 2 -> next 30 min later", abs(float(K.get('v')['pending_verify']['next']) - (n + 601 + 1800)) < 2)
K.retry_pending(n + 2500)
m = K.get('v')
chk("try 3 -> back to his desk, no more auto tries", not m.get('pending_verify') and m['status'] in K.OPEN)
chk("desk note written", any('refused 3 times' in x['text'] for x in m['log']))

# 2. join marker after the last report -> unanswered; a report after it -> answered
j = {"log": [{"t": n - 50, "kind": "tell", "text": "r"},
             {"t": n - 10, "kind": "note", "text": "New request in the chat, same project: next piece"}]}
chk("join after last report -> not finished", K._join_unanswered(j) is True)
j["log"].append({"t": n, "kind": "tell", "text": "done"})
chk("report after the join -> finished allowed", K._join_unanswered(j) is False)
chk("no join at all -> allowed", K._join_unanswered({"log": [{"t": n, "kind": "note", "text": "other"}]}) is False)
print("ALL OK" if ok else "SOME FAILED")
