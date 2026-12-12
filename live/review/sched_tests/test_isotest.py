import sys, os, tempfile, threading, time
sys.path.insert(0, r'C:\Projects\KinoliveLines\live\robots')
import kino_missions as K, kino_work as KW
K.STORE = os.path.join(tempfile.mkdtemp(), 'm.json'); K._LK = threading.RLock()
n = time.time()
K._save({"missions": [dict(id='a', uid='u1', cid='c1', name='A', status='open', next_t=n-10, log=[], by=0, t=n, kind='x', title='T', brief='b', what='do x'),
                      dict(id='b', uid='u2', cid='c2', name='B', status='open', next_t=n-10, log=[], by=0, t=n, kind='x', title='T', brief='b', what='do x')]})
r = {}
def sit():
    o = K.session_open(); r['owner'] = o
    mine, other = ('a', 'b') if o == 'u1' else ('b', 'a')
    r['strict_mine'] = K.foreign_strict(mine); r['strict_other'] = bool(K.foreign_strict(other)); r['strict_fake'] = K.foreign_strict('ffsurf')
    for c in ['dir', r'Get-Content C:\KinoWorld\jobs\%s\x.txt' % mine, r'cd ..\jobs\%s; ls' % other, 'ls C:/KinoWorld/jobs', r'ls C:\KinoWorld\jobs\ffsurf']:
        r[c] = KW._cmd_other_job(c)[:50]
    r['update_other'] = K.update(other, note='x')[:40]
    K.sit_release(); K.session_close()
    r['outside_cmd'] = KW._cmd_other_job(r'cd ..\jobs\b')
t = threading.Thread(target=sit); t.start(); t.join()
for k, v in r.items(): print(repr(k), '->', repr(v))
