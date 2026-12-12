import sys, os, tempfile, threading, time
sys.path.insert(0, r'C:\Projects\KinoliveLines\live\robots')
import kino_missions as K
K.STORE = os.path.join(tempfile.mkdtemp(), 'm.json')
K._LK = threading.RLock()
n = time.time()
K._save({"missions": [dict(id='a', uid='u1', cid='c1', name='A', status='open', next_t=n - 10, log=[], by=0, t=n, kind='x', title='T', brief='b', what='do x'),
                      dict(id='b', uid='u2', cid='c2', name='B', status='open', next_t=n - 10, log=[], by=0, t=n, kind='x', title='T', brief='b', what='do x')]})
out = {}


def sit(k, ev=None):
    o = K.session_open()
    out[k] = dict(owner=o, ids=K.session_ids(), foreign_a=K.foreign_why('a')[:30], foreign_b=K.foreign_why('b')[:30],
                  block=bool(K.block()))
    if ev:
        ev.wait()
    K.sit_release()


e = threading.Event()
t1 = threading.Thread(target=sit, args=(1, e)); t1.start(); time.sleep(.3)
t2 = threading.Thread(target=sit, args=(2, e)); t2.start(); time.sleep(.3)
t3 = threading.Thread(target=sit, args=(3,)); t3.start(); t3.join()
e.set(); t1.join(); t2.join()
for k in sorted(out):
    print(k, out[k])

# store failure -> fail safe
orig = K._mut
K._mut = lambda f: (_ for _ in ()).throw(RuntimeError("store down"))
r = {}
def fail():
    r['o'] = K.session_open(); r['ids'] = K.session_ids(); r['blk'] = K.block(); r['fw'] = K.foreign_why('a')
t = threading.Thread(target=fail); t.start(); t.join()
print("store-fail", r)
K._mut = orig

# dead process claim is dropped; lost hold detected
d = K._load(); d["sit_claims"] = {"a": {"t": time.time(), "tok": "999999:1", "o": "u1"}}; K._save(d)
r = {}
def dead():
    r['o'] = K.session_open()
    d = K._load(); d["sit_claims"]["a"] = {"t": time.time(), "tok": "%d:7" % os.getpid(), "o": r['o']}; K._save(d)
    r['renew_lost'] = K.sit_renew()
t = threading.Thread(target=dead); t.start(); t.join()
print("dead-claim", r)
