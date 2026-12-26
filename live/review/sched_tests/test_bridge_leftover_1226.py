# 12-26: a .git/rebase-merge left with only 'autostash' (no rebase in it) blocked every Bridge pull. _unstick moves it
# aside; a real rebase is left to continue/abort. Temp git repo only.
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_coordination as KC  # noqa: E402

T = tempfile.mkdtemp(prefix="leftover_")
KC.LOG = os.path.join(T, "c.log")
R = os.path.join(T, "repo")
os.makedirs(R)
g = lambda *a: subprocess.run(["git", "-C", R, "-c", "user.name=t", "-c", "user.email=t@x"] + list(a), capture_output=True, text=True)
g("init", "-q")
open(os.path.join(R, "a.txt"), "w").write("1\n")
g("add", "a.txt")
g("commit", "-q", "-m", "one")
head = g("rev-parse", "HEAD").stdout.strip()
N, F = [0], []


def ok(c, m):
    N[0] += 1
    print(("ok   " if c else "FAIL ") + m)
    c or F.append(m)


rm = os.path.join(R, ".git", "rebase-merge")
os.makedirs(rm)
open(os.path.join(rm, "autostash"), "w").write("caba49b34d56302baa4e6bca4784b480f34af254\n")
ok(KC._rebasing(R), "the leftover looks like a rebase in progress")
KC._unstick(R)
ok(not KC._rebasing(R) and any(x.startswith("rebase-merge.stale-") for x in os.listdir(os.path.join(R, ".git"))),
   "moved aside, kept (not deleted)")
ok(g("rev-parse", "HEAD").stdout.strip() == head and open(os.path.join(R, "a.txt")).read() == "1\n", "HEAD and files untouched")
ok("moved aside" in open(KC.LOG, encoding="utf-8").read(), "logged")
os.makedirs(rm)
open(os.path.join(rm, "head-name"), "w").write("refs/heads/main\n")
KC._clear_leftover(R)
ok(os.path.isdir(rm), "a real rebase (head-name present) is never moved by the cleaner")
print("ALL OK %d" % N[0] if not F else "%d FAILED of %d" % (len(F), N[0]))
sys.exit(1 if F else 0)
