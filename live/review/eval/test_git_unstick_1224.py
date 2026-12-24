"""12-24: Kino's push never leaves the Bridge clone mid-rebase. Temp repos only."""
import os, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_coordination as KC
T = tempfile.mkdtemp()
def g(*a, cwd):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, capture_output=True, text=True)
up = os.path.join(T, "up.git"); g("init", "-q", "--bare", "-b", "main", up, cwd=T)
def clone(n):
    d = os.path.join(T, n); g("clone", "-q", up, d, cwd=T); g("config", "user.name", n, cwd=d); g("config", "user.email", "x@x", cwd=d); return d
a = clone("kino"); open(os.path.join(a, "r"), "w").write("0"); g("add", "r", cwd=a); g("commit", "-qm", "0", cwd=a); g("push", "-q", "origin", "HEAD:main", cwd=a)
b = clone("muse")
ok = fail = 0
def check(n, c):
    global ok, fail
    ok, fail = (ok + 1, fail) if c else (ok, fail + 1)
    print(("ok  " if c else "FAIL") + " " + n)
rel = "radar/coordination/messages/muse/m1.json"
for d, body in ((b, '{"id":"m1","v":"git"}\n'), (a, '{"id": "m1", "v": "api"}\n')):
    os.makedirs(os.path.join(d, os.path.dirname(rel)), exist_ok=True); open(os.path.join(d, rel), "w").write(body)
g("add", rel, cwd=b); g("commit", "-qm", "muse", cwd=b); g("push", "-q", cwd=b)
open(os.path.join(a, "mine.json"), "w").write("{}")
r = KC.commit_push([rel, "mine.json"], "kino round", repo=a)
check("push succeeds after a both-added teammate copy", r is True)
check("clone not left mid-rebase", not KC._rebasing(a))
check("teammate's Git copy kept", open(os.path.join(a, rel)).read() == '{"id":"m1","v":"git"}\n')
# a conflict on one of his own files -> aborted, not stuck
g("pull", "-q", "--rebase", cwd=b); open(os.path.join(b, "r"), "w").write("muse"); g("commit", "-qam", "m2", cwd=b); g("push", "-q", cwd=b)
open(os.path.join(a, "r"), "w").write("kino")
r2 = KC.commit_push(["r"], "kino 2", repo=a)
check("own-file conflict -> not pushed", r2 is False)
check("own-file conflict -> rebase aborted, clone clean", not KC._rebasing(a)
      and g("symbolic-ref", "-q", "HEAD", cwd=a).returncode == 0)
print("%d ok, %d failed" % (ok, fail))
