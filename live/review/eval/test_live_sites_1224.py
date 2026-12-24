"""2026-12-24 owner audit: site_ask refusal must name the real open jobs + an ask already waiting; the same version
asked again is reported as already asked. Synthetic data only, every store faked in memory."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_missions as KM
import kino_live_sites as L

D = {"missions": []}
KM._load = lambda: D
KM.get = lambda mid: next((x for x in D["missions"] if x["id"] == mid), None)
KM.foreign = lambda mid: False
KM.update = lambda mid, **k: None
def _mut(fn):
    fn(D)
KM._mut = _mut
L.site_of = lambda s: ("https://demo.example.test", "/fake/demo") if "demo" in str(s) else None
L.owners_of = lambda fold: {"u_demo"}
L.stage_dir = lambda fold: "/fake/demo_stage"
L.diff = lambda a, b: {"changed": ["index.html"], "added": [], "removed": []}
SIG = ["s1"]
L.fingerprint = lambda st: SIG[0]

ok = fail = 0
def check(name, cond):
    global ok, fail
    if cond:
        ok += 1
    else:
        fail += 1
        print("FAIL", name)

D["missions"] = [{"id": "mOPEN1", "uid": "u_demo", "status": "open", "title": "photo retouch"},
                 {"id": "mDONE", "uid": "u_demo", "status": "done", "title": "old"},
                 {"id": "mOTHER", "uid": "u_x", "status": "open", "title": "someone else"}]

r = L.ask("u_demo", "demo", "prices")
check("unknown id names it", "no job with id" in r)
check("lists real open job", "mOPEN1" in r)
check("not other person's job", "mOTHER" not in r)
check("points away from job action", "not the 'job' action" in r)
r = L.ask("mDONE", "demo", "prices")
check("closed job says status", "not an open job (done)" in r and "mOPEN1" in r)
r = L.ask("mDONE", "nosuchsite", "x")
check("unknown site still explains field", 'field "job"' in r)

r = L.ask("mOPEN1", "demo", "prices + deposit")
check("first ask records", r.startswith("asked [") and D["missions"][0].get("publish_ask"))
r2 = L.ask("mOPEN1", "demo", "prices + deposit")
check("same version again -> already asked", r2.startswith("already asked"))
r3 = L.ask("mDONE", "demo", "x")
check("refusal shows waiting ask", "ALREADY ASKED" in r3 and "prices + deposit" in r3)
SIG[0] = "s2"
time.sleep(1.1)
r4 = L.ask("mOPEN1", "demo", "prices v2")
check("changed version -> new ask", r4.startswith("asked ["))
D["missions"][0]["publish_ask"]["t"] = time.time() - 80 * 3600
r5 = L.ask("mOPEN1", "demo", "prices v2")
check("expired ask -> asked again", r5.startswith("asked ["))

for x in D["missions"]:
    x["status"] = "done" if x["uid"] == "u_demo" else x["status"]
r6 = L.ask("mDONE", "demo", "x")
check("no open job said plainly", "has no open job" in r6)

print("%d/%d" % (ok, ok + fail))
sys.exit(1 if fail else 0)
