import sys, os, tempfile, threading, time
sys.path.insert(0, r'C:\Projects\KinoliveLines\live\robots')
import kino_missions as K
K.STORE = os.path.join(tempfile.mkdtemp(), 'm.json')
K._LK = threading.RLock()
K._who = lambda m: m.get("uid")
n = time.time()
q = {"tries": 0}
K._save({"missions": [dict(id='a', uid='u1', cid='c1', name='A', status='open', next_t=n - 10, log=[], by=0, t=n, kind='x', title='T', brief='b', what='x', quick=dict(q)),
                      dict(id='a2', uid='u1', cid='c1', name='A', status='open', next_t=n - 10, log=[], by=0, t=n, kind='x', title='T', brief='b', what='y'),
                      dict(id='b', uid='u2', cid='c2', name='B', status='open', next_t=n - 10, log=[], by=0, t=n, kind='x', title='T', brief='b', what='z', quick=dict(q))]})
R = {}
ok = True


def chk(name, cond):
    global ok
    ok = ok and cond
    print(("PASS " if cond else "FAIL ") + name)


# 1. missions sitting holds u1 -> quick job of u1 refused, quick of u2 taken
ev = threading.Event()
def mis():
    R['mis'] = K.session_open()
    ev.wait()
    K.sit_release(); K.session_close()
t = threading.Thread(target=mis, daemon=True); t.start()
while 'mis' not in R: time.sleep(.05)
def qk(mid, key):
    R[key] = K.quick_claim(mid)
    R[key + '_open'] = K.session_open_for(mid) if R[key] else None
    R[key + '_renew'] = K.sit_renew() if R[key] else None
    R[key + '_ids'] = K.session_ids() if R[key] else None
    K.sit_release(); K.session_close()
th = threading.Thread(target=qk, args=(('a' if R['mis'] == 'u1' else 'b'), 'same')); th.start(); th.join()
chk("quick refused for the person a missions sitting holds", R['same'] is False)
other = 'b' if R['mis'] == 'u1' else 'a'
th = threading.Thread(target=qk, args=(other, 'other')); th.start(); th.join()
chk("quick taken for a free person", R['other'] is True and bool(R['other_open']))
chk("quick renew holds", R['other_renew'] is True)
chk("quick sees only its one job", R['other_ids'] == [other])
ev.set(); t.join()

# 2. a quick sitting holds u2 -> missions sitting does not take u2
d = K._load()
for m in d["missions"]:
    m.pop("quick_run", None)
    if m.get("quick"):
        m["quick"]["tries"] = 0
d["sit_claims"] = {}
K._save(d)
ev2 = threading.Event()
def qhold():
    R['qh'] = K.quick_claim('b'); K.session_open_for('b'); ev2.wait(); K.sit_release(); K.session_close()
t = threading.Thread(target=qhold, daemon=True); t.start()
while 'qh' not in R: time.sleep(.05)
time.sleep(.3)
def mis2():
    R['mis2'] = K.session_open(); K.sit_release(); K.session_close()
th = threading.Thread(target=mis2); th.start(); th.join()
chk("missions sitting skips the person a quick sitting holds", R['qh'] and R['mis2'] == 'u1')
ev2.set(); t.join()

# 3. session_open_for without a claim -> nobody
def noclaim():
    R['nc'] = K.session_open_for('a'); R['nc_ids'] = K.session_ids(); K.session_close()
th = threading.Thread(target=noclaim); th.start(); th.join()
chk("quick open without its claim holds nobody and sees nothing", R['nc'] is None and R['nc_ids'] == [])

# 4. lost quick hold (another live token took the person) -> renew False
d = K._load(); d["sit_claims"] = {}; [m.pop("quick_run", None) for m in d["missions"]]; K._save(d)
for m in d["missions"]:
    if m.get("quick"):
        m["quick"]["tries"] = 0
K._save(d)
def lost():
    R['l'] = K.quick_claim('a'); K.session_open_for('a')
    d = K._load(); d["sit_claims"]["a"] = {"t": time.time(), "tok": "%d:7" % os.getpid(), "o": "u1"}; K._save(d)
    R['l_renew'] = K.sit_renew(); K.session_close()
th = threading.Thread(target=lost); th.start(); th.join()
chk("lost quick hold -> renew False (stops)", R['l'] and R['l_renew'] is False)

# 5. store failure during renew -> False
orig = K._mut
def sf():
    K._SES.kind, K._SES.owner, K._SES.quick = "missions", "u1", None
    K._mut = lambda f: (_ for _ in ()).throw(RuntimeError("down"))
    R['sf'] = K.sit_renew()
    K._mut = orig; K.session_close()
th = threading.Thread(target=sf); th.start(); th.join()
chk("store failure on renew -> False (fail closed)", R['sf'] is False)

# 6. missions sitting with no owner -> renew False
def no():
    K._SES.kind, K._SES.owner, K._SES.quick = "missions", None, None
    R['no'] = K.sit_renew(); K.session_close()
th = threading.Thread(target=no); th.start(); th.join()
chk("no owner -> renew False", R['no'] is False)
print("ALL OK" if ok else "SOME FAILED")
