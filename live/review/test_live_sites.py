# 2026-12-16 (owner B pt 2) live site authority at the execution layer - synthetic: a temp live site in C:\KinoWorld\home\zz_kls_*,
# a local http server for the byte check, an in-memory job store; never the real sites or stores. Run from live\robots.
import sys, os, json, time, shutil, tempfile, threading, http.server, functools
sys.path.insert(0, r"C:\Projects\KinoliveLines\live\robots")
T = tempfile.mkdtemp(prefix="zz_kls_", dir=r"C:\KinoWorld\home")
live = os.path.join(T, "world", "home", "sites", "zzsynth"); os.makedirs(live)
open(os.path.join(live, "index.html"), "w").write("<h1>old</h1>")
h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=live)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = "http://127.0.0.1:%d" % srv.server_address[1]
import kino_work as W, kino_live_sites as L, kino_missions as KM
W._SERVED.update(t=9e18, v=[(URL, live)])
L.STAGING = os.path.join(T, "world", "home", "site_staging"); L.HISTORY = os.path.join(T, "world", "home", "site_history")
L.OWNERS = os.path.join(T, "owners.json"); json.dump({"zzsynth": ["kctest_owner"]}, open(L.OWNERS, "w"))
KM.FILE = os.path.join(T, "missions.json"); KM.STORE = KM.FILE
D = {"missions": [{"id": "m1", "uid": "kctest_owner", "status": "open", "what": "fix their page", "log": [], "t": time.time()},
                  {"id": "m2", "uid": "kctest_other", "status": "open", "what": "update zzsynth page", "log": [], "t": time.time()}]}
KM._load = lambda: D
def _mut(f): f(D)
KM._mut = _mut
KM.get = lambda mid: next((m for m in D["missions"] if m["id"] == mid), None)
KM.update = lambda mid, **k: KM.get(mid)["log"].append(k)
KM.wake = lambda mid: None
KM.foreign = lambda mid: False
W._test_mission = lambda j: False
KM._SES.jobs = {"m1"}; KM._SES.quick = None
ok = lambda c, t: print(("PASS " if c else "FAIL ") + t + ("" if c else "  <<" + str(r)[:300]))
rd = lambda: open(os.path.join(live, "index.html")).read()
r = ""; L.guard()                                                     # first look: the published copy = today's live
r = W._act({"action": "write", "path": os.path.join(live, "index.html"), "content": "<h1>new</h1>"}, "x")
ok(rd() == "<h1>old</h1>" and "STAGING" in r, "write into the live folder lands in staging, live untouched")
r = W._act({"action": "run", "cmd": "Set-Content -Path '%s' -Value hacked" % os.path.join(live, "index.html")}, "x")
ok(rd() == "<h1>old</h1>" and "UNDONE" in r, "shell command on the live file is undone after the step")
r = W._act({"action": "run", "cmd": "Set-Location '%s'; New-Item -Name extra.html -Value x | Out-Null; Remove-Item index.html" % live}, "x")
ok(not os.path.exists(os.path.join(live, "extra.html")) and rd() == "<h1>old</h1>" and "UNDONE" in r, "cd + add one file + delete another: both undone")
r = W._act({"action": "site_publish", "job": "m1"}, "x")
ok(rd() == "<h1>old</h1>" and "refused" in r, "publish without ask refused")
r = W._act({"action": "site_ask", "job": "m2", "site": URL, "change": "x"}, "x")
ok("refused" in r, "a job of someone else (job text names the site) cannot ask: " + r[:60])
r = W._act({"action": "site_ask", "job": "m1", "site": URL, "change": "new title"}, "x")
ok(r.startswith("asked") and KM.get("m1").get("publish_ask"), "owner's job asks")
r = W._act({"action": "site_publish", "job": "m1"}, "x")
ok(rd() == "<h1>old</h1>" and "no yes" in r, "publish before their yes refused")
pid = KM.get("m1")["publish_ask"]["id"]
ok(L.their_yes({"kctest_other"}, [pid]) == [], "a yes from another account does nothing")
ok(L.their_yes({"kctest_owner"}, [pid]) == [pid], "their yes recorded")
open(os.path.join(L.STAGING, "zzsynth", "index.html"), "w").write("<h1>newer</h1>")
r = W._act({"action": "site_publish", "job": "m1"}, "x")
ok(rd() == "<h1>old</h1>" and "changed after their yes" in r, "staging changed after the yes -> refused")
open(os.path.join(L.STAGING, "zzsynth", "index.html"), "w").write("<h1>new</h1>")
r = W._act({"action": "site_publish", "job": "m1"}, "x")
ok(rd() == "<h1>new</h1>" and "SEEN LIVE" in r, "published + checked on the public address: " + r[-80:])
r = W._act({"action": "site_publish", "job": "m1"}, "x")
ok("already published" in r, "the same yes cannot publish twice")
r = W._act({"action": "run", "cmd": "echo hi"}, "x")
ok(rd() == "<h1>new</h1>" and "UNDONE" not in r, "the published version stays after later steps")
ok(os.listdir(os.path.join(L.HISTORY, "zzsynth")), "history kept: %s" % os.listdir(os.path.join(L.HISTORY, "zzsynth")))
srv.shutdown(); shutil.rmtree(T, ignore_errors=True)
