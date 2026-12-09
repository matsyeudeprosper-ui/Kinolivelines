"""test_bounty_review.py (2026-12-09, Operation First Revenue #3 + #4) - offline: temp income store, temp base/job folders,
fake GitHub, fake git, fake test runner, fake brain, fake work room. Synthetic data only; no network, no live lock, no PR.
1. re-check before take/submit: closed issue, new assignee, competing PR, BountyHub claimed, rules changed, no room
2. real tests: the tests section is written from the recorded run; never 'passed' unless a suite ran with exit 0
3. independent check: no answer or 'no' blocks the PR (no push, no POST), the work stays
4. new PR -> pr_open with branch/round; review round -> SAME PR updated (no new POST /pulls), one reply per batch
5. sync reads reviews + inline + comments, never flags his own words twice; withdrawal (no AI / 3 rounds) closes politely"""
import os, shutil, sys, tempfile, time, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_income as I
import kino_bounty as KB

OK = FAIL = 0


def check(name, cond):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name)


d = tempfile.mkdtemp()
I.STORE, I.LOG = os.path.join(d, "inc.json"), os.path.join(d, "inc.log")
KB.LOG = os.path.join(d, "b.log")
KB.BASE = os.path.join(d, "base")
os.makedirs(KB.BASE)
sys.modules["kino_github"] = types.SimpleNamespace(_secrets=lambda: ["SYNTHSECRET-0042"])
ROOM = {"steps": 400}
KB._room = lambda: (dict(ROOM), 0.05)
KB.time.sleep = lambda s: None
DOCS = {"t": "CONTRIBUTING: be kind."}
KB._docs = lambda repo, br: DOCS["t"]
REPO, NUM = "synth/proj", 7

# ---------------------------------------------------------------- fake GitHub
GH = {}
CALLS = []


def reset_gh():
    GH.clear()
    GH.update({
        "/repos/" + REPO: {"default_branch": "main", "archived": False},
        "/repos/kinoverse26-byte/proj": {"full_name": "kinoverse26-byte/proj"},
        "/repos/%s/issues/%d" % (REPO, NUM): {"state": "open", "assignees": [], "locked": False},
        "search": {"total_count": 0},
        "/repos/%s/pulls/%d" % (REPO, 101): {"state": "open", "merged_at": None},
        "/repos/%s/pulls/101/reviews?per_page=50" % REPO: [],
        "/repos/%s/pulls/101/comments?per_page=100" % REPO: [],
        "/repos/%s/issues/101/comments?per_page=100" % REPO: [],
    })


def fake_gh(method, path, body=None, raw=False):
    CALLS.append((method, path, body))
    if method == "GET":
        if path.startswith("/search/issues"):
            return GH["search"]
        return GH.get(path)
    if method == "POST" and path.endswith("/pulls"):
        return {"html_url": "https://github.com/%s/pull/101" % REPO, "number": 101}
    return {"ok": True}


KB._gh = fake_gh
KB._gh_or = lambda method, path, body=None, default=None: (lambda r: default if r is None else r)(fake_gh(method, path, body))


def posts(kind):
    return [c for c in CALLS if c[0] == "POST" and c[1].endswith(kind)]


# ---------------------------------------------------------------- fake git: compares the stage with the base it came from
GIT = []
STATE = {"base": None, "last": "", "use": {}, "pushed": {}}


def files(root):
    out = {}
    for r, ds, fs in os.walk(root):
        ds[:] = [x for x in ds if x != ".git"]
        for f in fs:
            p = os.path.join(r, f)
            out[os.path.relpath(p, root).replace("\\", "/")] = open(p, "rb").read()
    return out


def fake_git(args, cwd, timeout=600):
    GIT.append(args[0] if args[0] != "push" else "push " + args[-1])
    if args[0] == "add":                    # an update stages on top of what was pushed to his branch (like the real fetch)
        STATE["use"][cwd] = STATE["last"] == "checkout"
    STATE["last"] = args[0]
    if args[0] == "push":
        STATE["pushed"][cwd] = files(cwd)
    cmp = lambda: STATE["pushed"].get(cwd) if STATE["use"].get(cwd) and cwd in STATE["pushed"] else files(STATE["base"])
    if args[:3] == ["diff", "--cached", "--name-status"]:
        a, b = cmp(), files(cwd)
        rows = ["D\t" + n for n in a if n not in b] + ["%s\t%s" % ("A" if n not in a else "M", n) for n in b if a.get(n) != b[n]]
        return "\n".join(rows)
    if args[:2] == ["diff", "--cached"]:
        a, b = cmp(), files(cwd)
        return "\n".join("+++ %s\n%s" % (n, b[n].decode("utf-8", "replace")) for n in b if a.get(n) != b[n])
    return ""


KB._git = fake_git

# ---------------------------------------------------------------- fake test runner (his user's PowerShell)
RUN = {"tools": {"python"}, "pytest": True, "suite_rc": 0, "suite_out": "12 passed in 0.4s"}
HANDS_LOG = []


def fake_hands(cmd, timeout):
    HANDS_LOG.append(cmd)
    if cmd.startswith("if (Get-Command"):
        t = cmd.split("Get-Command ")[1].split(" ")[0]
        return {"ok": t in RUN["tools"], "code": 0 if t in RUN["tools"] else 3, "out": ""}
    if "import pytest" in cmd:
        return {"code": 0 if RUN["pytest"] else 1, "out": ""}
    if "pytest -q" in cmd or "unittest" in cmd:
        return {"code": RUN["suite_rc"], "out": RUN["suite_out"], "s": 0.4}
    if "py_compile" in cmd:
        return {"code": 0, "out": "", "s": 0.1}
    return {"code": 0, "out": "", "s": 0.1}


KB.HANDS = fake_hands

# ---------------------------------------------------------------- fake brain
B = {"verify": {"ship": "yes", "requirements": "met", "correct": "yes", "tests": "adequate", "security": "ok",
                "text_honest": "yes", "quality": "good", "fix": ""},
     "rules": {"ai_allowed": "yes", "why": "nothing against"}, "digest": {}}
SEEN_SYS = []


def brain(system, user):
    SEEN_SYS.append(system[:30])
    if system == KB.VERIFY_SYS:
        B["last_verify_user"] = user
        return B["verify"]
    if system == KB.RULES_SYS:
        return B["rules"]
    if system == KB.DIGEST_SYS:
        return B["digest"]
    return None


I._brain = brain


# ---------------------------------------------------------------- a synthetic bounty in hand
def make(oid, status="taken", src="github", **extra):
    base = os.path.join(d, "b_" + oid.replace(":", "_"))
    work = os.path.join(d, "w_" + oid.replace(":", "_"))
    for p in (base, work):
        shutil.rmtree(p, ignore_errors=True)
        os.makedirs(os.path.join(p, "tests"))
        open(os.path.join(p, "lib.py"), "w").write("def f():\n    return 1\n")
        open(os.path.join(p, "tests", "test_lib.py"), "w").write("from lib import f\ndef test_f():\n    assert f() == 1\n")
    os.makedirs(os.path.join(base, ".git"))
    STATE["base"] = base
    facts = {"repo": REPO, "issue": NUM, "branch": "main", "merged_6m": 20, "open_prs_naming_issue": 0, "language": "Python",
             "issue_title": "f should return 2", "issue_body": "synthetic", "docs_hash": KB._dh(DOCS["t"]),
             "rules": {"ai_allowed": "yes"}}
    b = dict({"facts": facts, "base": base, "work": work, "case": {"steps": 90}}, **extra)
    o = {"id": oid, "src": src, "title": "Synthetic issue", "amount": 40, "currency": "USD", "status": status, "bounty": b,
         "live": True}
    I._mut(lambda dd: dd.setdefault("opps", {}).__setitem__(oid, o))
    return base, work


def opp(oid):
    return I._j()["opps"][oid]


def bnt(oid):
    return opp(oid)["bounty"]


I.set_account("bountyhub", "ready", "synthetic")

print("1. re-check right before taking / sending")
reset_gh()
make("github:t1")
o = opp("github:t1")
check("all clear -> ok", KB.revalidate(o, "take", brain=brain) == (True, ""))
GH["/repos/%s/issues/%d" % (REPO, NUM)]["state"] = "closed"
check("issue closed now -> refused", not KB.revalidate(o, "submit", brain=brain)[0])
reset_gh()
GH["/repos/%s/issues/%d" % (REPO, NUM)]["assignees"] = [{"login": "someone-else"}]
ok, why = KB.revalidate(o, "take", brain=brain)
check("someone assigned now -> refused (%s)" % why, not ok and "assigned" in why)
reset_gh()
GH["search"] = {"total_count": 1}
check("a competing PR appeared -> refused", "competing" in KB.revalidate(o, "submit", brain=brain)[1])
check("...but a competing PR does not block updating his own PR", KB.revalidate(o, "update", brain=brain)[0])
reset_gh()
make("bountyhub:bh1", src="bountyhub")
KB._bh_one = lambda bid, fetch=None: {"id": bid, "claimed": True, "issueState": "open"}
check("BountyHub shows it claimed -> refused", "BountyHub" in KB.revalidate(opp("bountyhub:bh1"), "take", brain=brain)[1])
KB._bh_one = lambda bid, fetch=None: {"id": bid, "claimed": False, "issueState": "open", "assignee": {"login": "dev-x"}}
check("BountyHub assigned to another -> refused", "another" in KB.revalidate(opp("bountyhub:bh1"), "take", brain=brain)[1])
KB._bh_one = lambda bid, fetch=None: {"id": bid, "claimed": False, "issueState": "open", "assignee": None}
check("BountyHub still open + unassigned -> ok", KB.revalidate(opp("bountyhub:bh1"), "take", brain=brain)[0])
DOCS["t"] = "CONTRIBUTING: AI-generated pull requests will be closed."
B["rules"] = {"ai_allowed": "no", "why": "AI PRs closed"}
n0 = SEEN_SYS.count(KB.RULES_SYS[:30])
ok, why = KB.revalidate(opp("github:t1"), "submit", brain=brain)
check("documents changed -> rules re-read by the brain", SEEN_SYS.count(KB.RULES_SYS[:30]) == n0 + 1)
check("...and the new 'no AI' rule refuses (%s)" % why[:50], not ok and "rules changed" in why)
B["rules"] = None
check("documents changed + no brain answer -> refused for now, never assumed fine",
      not KB.revalidate(opp("github:t1"), "submit", brain=brain)[0])
B["rules"] = {"ai_allowed": "yes", "why": "nothing against"}
check("documents changed + still allowed -> ok, new hash stored",
      KB.revalidate(opp("github:t1"), "submit", brain=brain)[0] and bnt("github:t1")["facts"]["docs_hash"] == KB._dh(DOCS["t"]))
n1 = SEEN_SYS.count(KB.RULES_SYS[:30])
KB.revalidate(opp("github:t1"), "submit", brain=brain)
check("documents unchanged -> no second read (no cost)", SEEN_SYS.count(KB.RULES_SYS[:30]) == n1)
ROOM["steps"] = 5
check("no work room -> refused", "work room" in KB.revalidate(opp("github:t1"), "take", brain=brain)[1])
ROOM["steps"] = 400

print("2. the project's tests, really run; the tests section from facts")
base, work = make("github:t2")
RUN.update(tools={"python"}, pytest=True, suite_rc=0)
rec = KB.run_tests(work, ["lib.py"])
check("pytest suite ran and passed -> passed", rec["status"] == "passed" and any("pytest" in r["cmd"] for r in rec["runs"]))
sec = KB.tests_section(rec)
check("section quotes the real command + exit code", "python -m pytest" in sec and "exit 0" in sec and "12 passed" in sec)
check("the commands ran inside the job folder", all(work in c for c in HANDS_LOG if "pytest -q" in c))
RUN.update(suite_rc=1, suite_out="1 failed, 11 passed")
rec = KB.run_tests(work, ["lib.py"])
check("a failing suite -> failed, said as FAILED", rec["status"] == "failed" and "FAILED" in KB.tests_section(rec)
      and "ran and passed" not in KB.tests_section(rec))
RUN.update(pytest=False, suite_rc=0)
os.rename(os.path.join(work, "tests"), os.path.join(work, "t_off"))
rec = KB.run_tests(work, ["lib.py"])
sec = KB.tests_section(rec)
check("no pytest, no test folder -> exact reason + compile check only", rec["status"] == "checks_only"
      and "pytest is not installed" in sec and "py_compile" in sec)
check("...and never the word 'passed' as the overall result", "ran and passed" not in sec)
os.rename(os.path.join(work, "t_off"), os.path.join(work, "tests"))
RUN.update(tools=set())
rec = KB.run_tests(work, ["lib.py"])
check("no python for his user -> not_run with the reason", rec["status"] == "not_run" and "python is not installed" in KB.tests_section(rec))
open(os.path.join(work, "package.json"), "w").write('{"scripts": {"test": "jest"}}')
RUN.update(tools={"npm", "node"})
rec = KB.run_tests(work, [])
check("npm project without node_modules -> says why it could not run", any("node_modules" in w for w in rec["not_run"]))
os.remove(os.path.join(work, "package.json"))
RUN.update(tools={"python"}, pytest=True, suite_rc=0, suite_out="12 passed in 0.4s")

print("3. independent check before any PR")
reset_gh()
CALLS.clear()
GIT.clear()
base, work = make("github:t3")
open(os.path.join(work, "lib.py"), "w").write("def f():\n    return 2\n")
B["verify"] = None
r = KB.pr("github:t3", "Return 2 from f", "f returned 1; it now returns 2.", brain=brain)
check("checker gives no answer -> not sent (%s)" % r.get("why", "")[:40], not r["ok"] and not posts("/pulls") and "push" not in " ".join(GIT))
check("...the work is kept (still taken)", opp("github:t3")["status"] == "taken" and os.path.exists(os.path.join(work, "lib.py")))
B["verify"] = {"ship": "no", "requirements": "partial", "correct": "unsure", "security": "ok", "text_honest": "yes",
               "quality": "ok", "fix": "add a test for the new value"}
r = KB.pr("github:t3", "Return 2 from f", "f returned 1; it now returns 2.", brain=brain)
check("checker says no -> blocked, its fix returned", not r["ok"] and "add a test" in r["why"] and not posts("/pulls"))
check("verdict + tests recorded on the bounty", bnt("github:t3")["verify"]["ok"] is False and bnt("github:t3")["verify"]["tests"]["status"])
B["verify"] = dict(ship="yes", requirements="met", correct="yes", security="ok", text_honest="yes", quality="good", fix="")
RUN.update(suite_rc=1, suite_out="1 failed")
r = KB.pr("github:t3", "Return 2 from f", "f returned 1; it now returns 2.", brain=brain)
check("checker yes but a test run failed -> still blocked", not r["ok"] and not posts("/pulls"))
RUN.update(suite_rc=0, suite_out="12 passed in 0.4s")
os.remove(os.path.join(work, "tests", "test_lib.py"))
B["verify"] = dict(B["verify"], security="concern", fix="a test file was deleted")
r = KB.pr("github:t3", "x", "y", brain=brain)
check("deleted test seen by the checker -> blocked", not r["ok"] and "FILES DELETED: tests/test_lib.py" in B["last_verify_user"])
shutil.copy(os.path.join(base, "tests", "test_lib.py"), os.path.join(work, "tests", "test_lib.py"))
open(os.path.join(work, "cfg.py"), "w").write("TOKEN = 'SYNTHSECRET-0042'\n")
r = KB.pr("github:t3", "x", "y", brain=brain)
check("a secret in the diff -> blocked before anything", not r["ok"] and "secret" in r["why"])
os.remove(os.path.join(work, "cfg.py"))

print("4. new PR, then review rounds on the SAME PR")
B["verify"] = dict(ship="yes", requirements="met", correct="yes", security="ok", text_honest="yes", quality="good", fix="")
CALLS.clear()
GIT.clear()
r = KB.pr("github:t3", "Return 2 from f", "f returned 1; it now returns 2.", brain=brain)
b = bnt("github:t3")
check("all checks pass -> one PR opened (%s)" % r.get("url"), r["ok"] and len(posts("/pulls")) == 1 and opp("github:t3")["status"] == "pr_open")
body = posts("/pulls")[0][2]["body"]
check("PR body: tests section by code, real command, AI disclosure", "written by my tooling" in body and "python -m pytest" in body
      and "AI assistant" in body and "Fixes #7" in body)
check("branch + round + seen stored", b["branch"] == "kino-fix-7" and b["round"] == 0 and b["pr_num"] == 101)
r2 = KB.pr("github:t1", "again", "again", brain=brain)
check("a second NEW PR the same day is refused", not r2["ok"] and "tomorrow" in r2["why"])
# the reviewer asks for a change
GH["/repos/%s/pulls/101/reviews?per_page=50" % REPO] = [
    {"id": 9001, "state": "CHANGES_REQUESTED", "user": {"login": "maint"}, "body": "Please also update the docstring."}]
GH["/repos/%s/pulls/101/comments?per_page=100" % REPO] = [
    {"id": 9002, "user": {"login": "maint"}, "path": "lib.py", "line": 2, "body": "use a constant here"}]
GH["/repos/%s/issues/101/comments?per_page=100" % REPO] = [
    {"id": 9003, "user": {"login": "kinoverse26-byte"}, "body": "my own words"},
    {"id": 9004, "user": {"login": "ci-bot[bot]", "type": "Bot"}, "body": "coverage 90%"}]
B["digest"] = {"asks_change": True, "changes": ["docstring", "constant"], "summary": "docstring + constant", "no_ai": False}
KB.sync(brain=brain)
b = bnt("github:t3")
check("sync reads formal review + inline comment (file:line)", {x["key"] for x in b["review_items"]} == {"r9001", "i9002"})
check("his own comment and the bot are ignored", not any(x["key"] in ("c9003", "c9004") for x in b["review_items"]))
check("review flagged once", b["review_new"] is True and set(b["seen"]) == {"r9001", "i9002"})
ag = [x for x in KB.agenda() if x.get("kind") == "review"]
check("agenda says: same folder, bounty_pr updates the SAME PR", ag and "SAME pull request" in ag[0]["next_step"])
dt = KB.desk_task() or ""
check("desk task lists the inline comment with file:line", "lib.py:2" in dt and "never a new one" in dt)
open(os.path.join(work, "lib.py"), "w").write('VALUE = 2\n\n\ndef f():\n    """returns VALUE"""\n    return VALUE\n')
CALLS.clear()
GIT.clear()
r = KB.pr("github:t3", "docstring + constant", "Added the docstring and a constant, as asked.", brain=brain)
b = bnt("github:t3")
check("update: pushed to the SAME branch, no new POST /pulls (%s)" % GIT, r["ok"] and not posts("/pulls")
      and "push HEAD:refs/heads/kino-fix-7" in GIT and "checkout" in GIT)
check("update: one reply on the PR with tests section + disclosure", len(posts("/issues/101/comments")) == 1
      and "exit 0" in posts("/issues/101/comments")[0][2]["body"] and "AI assistant" in posts("/issues/101/comments")[0][2]["body"])
check("round 1 recorded, review answered", b["round"] == 1 and b["review_new"] is False and set(b["replied"]) == {"r9001", "i9002"})
check("the checker saw the reviewer's requests", "REVIEWER REQUESTS" in B["last_verify_user"] and "constant" in B["last_verify_user"])
CALLS.clear()
r = KB.pr("github:t3", "again", "Just checking in.", brain=brain)
check("nothing new from them + no code change -> no second reply", not r["ok"] and not posts("/comments"))
KB.sync(brain=brain)
check("sync again with the same comments -> not flagged again", bnt("github:t3")["review_new"] is False)
# a question only -> an answer, no code
GH["/repos/%s/issues/101/comments?per_page=100" % REPO].append({"id": 9005, "user": {"login": "maint"}, "body": "Why a constant?"})
B["digest"] = {"asks_change": False, "question": "why a constant", "reply_needed": True, "summary": "a question"}
KB.sync(brain=brain)
CALLS.clear()
GIT.clear()
r = KB.pr("github:t3", "", "So the value lives in one place.", brain=brain)
check("question -> answered once, no push", r["ok"] and r.get("replied") and len(posts("/comments")) == 1 and not any(g.startswith("push") for g in GIT))
check("...and the round count is unchanged", bnt("github:t3")["round"] == 1)

print("5. withdrawal")
I._mut(lambda dd: dd["opps"]["github:t3"]["bounty"].update(round=3))
GH["/repos/%s/pulls/101/reviews?per_page=50" % REPO].append(
    {"id": 9006, "state": "CHANGES_REQUESTED", "user": {"login": "maint"}, "body": "Still not right."})
B["digest"] = {"asks_change": True, "summary": "still not right"}
CALLS.clear()
KB.sync(brain=brain)
check("asked again after 3 rounds -> withdrawn politely, his PR closed", opp("github:t3")["status"] == "withdrawn"
      and any(c[0] == "PATCH" and c[2] == {"state": "closed"} for c in CALLS) and len(posts("/comments")) == 1
      and "Thank you" in posts("/comments")[0][2]["body"])
check("a lesson is kept", any("withdrew" in x["text"] for x in I._j().get("lessons", [])))
reset_gh()
base, work = make("github:t4", status="pr_open", pr_num=101, pr_url="u", branch="kino-fix-7", round=0, seen=[], replied=[])
GH["/repos/%s/issues/101/comments?per_page=100" % REPO] = [{"id": 9100, "user": {"login": "maint"}, "body": "Nous n'acceptons pas le code IA."}]
B["digest"] = {"no_ai": True, "summary": "no AI here"}
KB.sync(brain=brain)
check("maintainer says no AI (any language, by meaning) -> withdrawn", opp("github:t4")["status"] == "withdrawn")
make("github:t5", status="pr_open", pr_num=101, pr_url="u", branch="kino-fix-7", round=1, seen=[], replied=[])
CALLS.clear()
KB.drop("github:t5", "the maintainer wants a different design I cannot do well")
check("bounty_drop on an open PR = polite withdrawal + close", opp("github:t5")["status"] == "withdrawn"
      and any(c[0] == "PATCH" for c in CALLS))
make("github:t6", status="pr_open", pr_num=101, pr_url="u", branch="kino-fix-7", round=3, seen=["r1"], replied=[],
     review_items=[{"key": "r1", "kind": "review", "who": "m", "body": "more"}])
open(os.path.join(d, "w_github_t6", "lib.py"), "w").write("def f():\n    return 3\n")
r = KB.pr("github:t6", "x", "round four", brain=brain)
check("a 4th code round is refused (withdraw or answer only)", not r["ok"] and "rounds already" in r["why"])

print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)
