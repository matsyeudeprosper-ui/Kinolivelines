"""12-12 (owner point 4): per-JOB claims. Same customer with several jobs -> two sittings side by side on different jobs;
a dependent job ("after") waits; another customer is never visible; a job another sitting holds is refused.
Isolated: temp store + own lock, synthetic people only."""
import sys, os, tempfile, threading, time
sys.path.insert(0, r'C:\Projects\KinoliveLines\live\robots')
import kino_missions as K
K.STORE = os.path.join(tempfile.mkdtemp(), 'm.json')
K._LK = threading.RLock()
K.quick_on = lambda: False
K.gw_hold_back = lambda D, now=None: D
K.sync_paused = lambda now=None: None
K.word_back_check = lambda now=None: None
K.reconcile_held = lambda now=None: None
K.held_back_due = lambda now=None: []
n = time.time()
J = lambda i, u, **kw: dict(dict(id=i, uid=u, cid='c' + u, name=u, status='open', next_t=n - 100 + len(i), log=[], by=0, t=n,
                                 kind='x', title='T', brief='b', what='do'), **kw)
K._save({"missions": [J('a1', 'u1'), J('a2', 'u1'), J('a3', 'u1'), J('a4', 'u1', after=['a1']), J('b1', 'u2')]})
F = []


def chk(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        F.append(name)


R, go, look = {}, threading.Event(), threading.Event()


def sit(k, split):
    o = K.session_open(split=split)
    R[k] = dict(o=o, ids=sorted(K.session_ids()))
    R[k + '_ready'] = True
    look.wait()                                # every sitting holds its jobs now
    R[k]['fw'] = {m: K.foreign_why(m)[:40] for m in ('a1', 'a2', 'a3', 'a4', 'b1')}
    R[k + '_looked'] = True
    go.wait()
    if k == 's2':
        R['upd_other'] = K.update('a1', note='x')       # a job the first sitting holds
    R[k + '_renew'] = K.sit_renew()
    K.sit_release()
    K.session_close()


t1 = threading.Thread(target=sit, args=('s1', True)); t1.start()
while 's1_ready' not in R:
    time.sleep(.05)
t2 = threading.Thread(target=sit, args=('s2', False)); t2.start()
while 's2_ready' not in R:
    time.sleep(.05)
t3 = threading.Thread(target=sit, args=('s3', False)); t3.start()
while 's3_ready' not in R:
    time.sleep(.05)
claims = dict(K._load().get("sit_claims") or {})
look.set()
while not all(k + '_looked' in R for k in ('s1', 's2', 's3')):
    time.sleep(.05)
go.set(); t1.join(); t2.join(); t3.join()
s1, s2, s3 = R['s1'], R['s2'], R['s3']
print(s1, '\n', s2, '\n', s3)
chk("first sitting (split) takes half of one customer's free jobs", s1['o'] == 'u1' and s1['ids'] == ['a1', 'a2'])
chk("dependent job a4 (after a1) is taken by nobody while a1 is open", 'a4' not in claims)
chk("second sitting serves the SAME customer's other job side by side", s2['o'] == 'u1' and s2['ids'] == ['a3'])
chk("third sitting takes the other customer", s3['o'] == 'u2' and s3['ids'] == ['b1'])
chk("a job the other sitting holds is refused (foreign_why)", s2['fw']['a1'].startswith('another sitting') and s1['fw']['a3'].startswith('another sitting'))
chk("another customer's job is refused", s1['fw']['b1'].startswith("another person's") and s3['fw']['a1'].startswith("another person's"))
chk("update() on a job another sitting holds is refused", str(R['upd_other']).startswith('not done: another sitting'))
chk("each sitting renews its own jobs", R['s1_renew'] and R['s2_renew'] and R['s3_renew'])
chk("all claims released after the sittings", not (K._load().get("sit_claims") or {}))

# a1 finished -> a4 becomes free
d = K._load()
for m in d["missions"]:
    if m["id"] == 'a1':
        m["status"] = 'done'
K._save(d)
r = {}


def after_done():
    r['o'] = K.session_open(); r['ids'] = sorted(K.session_ids()); K.sit_release(); K.session_close()


th = threading.Thread(target=after_done); th.start(); th.join()
chk("once a1 is done, a4 can be taken", 'a4' in r['ids'])

# "after" set through update(): only the same person's real jobs are kept
K.update('a3', after=['a2', 'b1', 'zz', 'a3'])
chk("update(after=) keeps only the same customer's real other jobs", (K.get('a3') or {}).get('after') == ['a2'])

# lost hold: another live thread took one of my jobs -> renew False
r = {}


def lost():
    r['o'] = K.session_open()
    d = K._load(); mine = sorted(K.session_ids())[0]
    d["sit_claims"][mine] = {"t": time.time(), "tok": "%d:7" % os.getpid(), "o": r['o']}; K._save(d)
    r['renew'] = K.sit_renew(); K.sit_release(); K.session_close()


th = threading.Thread(target=lost); th.start(); th.join()
chk("a lost job hold stops the sitting (renew False)", r['renew'] is False)
print("ALL OK" if not F else "SOME FAILED")
