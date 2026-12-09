"""kino_bounty.py (2026-12-09, owner directive "Operation First Revenue" #1: "an eligible opportunity must become an actionable
professional assignment, not simply another record in a database").

The code-bounty lane of kino_income, the whole lifecycle:
  qualify  -> GitHub facts by code (issue open, repo alive, maintainers merging, competing PRs, CLA) + the brain reads the
              project's own contributing / AI rules for MEANING (no word lists): may an AI-written PR be sent here?
  take     -> the app clones the repo (Kino's own Windows user has no internet, by design) into a sealed base, and copies the
              working tree into his job folder C:\\KinoWorld\\jobs\\bounty-<slug>\\repo, where he works and tests offline
  pr       -> the app copies HIS files over a fresh copy of the sealed base (his .git is never used: no hooks/config of his run
              as the app), checks size and secrets, forks under kinoverse26-byte and opens the pull request - always saying
              plainly that it was written by Kino, an AI assistant
  sync     -> pull request merged = "merged, payout due" (NOT income: income is booked only when the payout really arrives);
              closed without merge = a lesson he reads next time
Limits (code, not judgement): MAX_OPEN pull requests at once, MAX_NEW_DAY new ones a day, only accounts the owner marked
ready, only issues where the rules check said yes.
"""
import base64, json, os, re, shutil, subprocess, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
JOBS = r"C:\KinoWorld\jobs"
BASE = r"C:\ProgramData\kino_bounty"              # sealed: admin + system only (his user cannot change a base)
LOG = os.path.join(HERE, "kino_bounty.log")
SOURCES = ("issuehunt", "bountyhub")
MAX_OPEN, MAX_NEW_DAY = 2, 1
MAX_CHANGED, MAX_BYTES = 60, 2_000_000
SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
ACCOUNT = "kinoverse26-byte"
DISCLOSE = ("\n\n---\nWritten by Kino, an AI assistant working for Kinoverse (https://kinoverseai.com), account %s. "
            "I read the issue, made the change and ran the tests I could; I am glad to adjust anything you ask." % ACCOUNT)


def _log(t):
    try:
        open(LOG, "a", encoding="utf-8").write(time.strftime("%m-%d %H:%M:%S ") + str(t)[:600] + "\n")
    except Exception:
        pass


def _token():
    import kino_github as KG
    return open(KG.TOKEN, encoding="utf-8").read().strip()


def _gh(method, path, body=None, raw=False):
    url = path if path.startswith("http") else "https://api.github.com" + path
    r = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None, headers={
        "Authorization": "Bearer " + _token(), "Accept": "application/vnd.github.raw" if raw else "application/vnd.github+json",
        "User-Agent": "KinoBounty/1.0", "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=40) as f:
        b = f.read()
    return b.decode("utf-8", "replace") if raw else (json.loads(b) if b else {})


def _gh_or(method, path, default=None, **k):
    try:
        return _gh(method, path, **k)
    except Exception:
        return default


def _slug(oid):
    return re.sub(r"[^A-Za-z0-9]+", "-", oid).strip("-")[:70]


def _opps():
    import kino_income as I
    return I


def _set(oid, **kw):
    I = _opps()

    def f(d):
        o = d["opps"].get(oid)
        if o:
            o.setdefault("bounty", {}).update(kw)
            if "status" in kw:
                o["status"] = kw["status"]
    I._mut(f)


def _git(args, cwd, timeout=600):
    """git as the app, never with anything of his: no hooks, no fsmonitor, the token only as a header (never in a URL or log)"""
    hdr = "AUTHORIZATION: basic " + base64.b64encode(("x-access-token:" + _token()).encode()).decode()
    cmd = ["git", "-c", "core.hooksPath=NUL", "-c", "core.fsmonitor=false", "-c", "http.extraHeader=" + hdr,
           "-c", "user.name=Kino (AI assistant)", "-c", "user.email=%s@users.noreply.github.com" % ACCOUNT] + args
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(("git %s: " % args[0]) + (r.stderr or r.stdout)[-300:].replace(_token(), "***"))
    return r.stdout


# ---------------------------------------------------------------------------------------------------------- qualify
RULES_SYS = (
    "You decide whether an AI agent may send a pull request to an open-source project, from the project's OWN documents. "
    "Answer ONLY JSON: {\"ai_allowed\": \"yes|no|unknown\", \"why\": \"one sentence quoting or naming the rule\", "
    "\"cla\": true/false (a contributor licence agreement or a signed declaration with a personal identity is required), "
    "\"doable\": true/false (an AI that writes code and runs tests offline can realistically finish THIS issue well), "
    "\"minutes\": <realistic minutes>, \"odds\": \"low|medium|high\" (will this PR be merged: activity, competition, "
    "clarity), \"plan\": \"2-3 short steps\"}. ai_allowed is \"no\" when the documents forbid or discourage AI-generated "
    "contributions or require a human author; \"yes\" when they allow it OR say nothing against it (the PR will openly "
    "say an AI wrote it); \"unknown\" only when the documents are contradictory.")


def _docs(repo, branch):
    out = []
    for p in ("CONTRIBUTING.md", ".github/CONTRIBUTING.md", "docs/CONTRIBUTING.md", "AI_POLICY.md", ".github/AI_POLICY.md",
              "CODE_OF_CONDUCT.md", ".github/PULL_REQUEST_TEMPLATE.md"):
        t = _gh_or("GET", "/repos/%s/contents/%s?ref=%s" % (repo, p, branch), raw=True)
        if t and isinstance(t, str):
            out.append("=== %s ===\n%s" % (p, t[:5000]))
    return "\n\n".join(out)[:14000]


def qualify(o, brain=None, now=None):
    """-> (status, facts) ; status: qualified | declined | later. GitHub facts by code, the rules by the brain."""
    now = now or time.time()
    ex = o.get("extra") or {}
    repo, num = ex.get("repo"), ex.get("issue")
    if not repo or not num:
        m = re.search(r"github\.com/([^/]+/[^/]+)/issues/(\d+)", str(ex.get("github_issue") or o.get("url") or ""))
        if not m:
            return "declined", {"why": "not a GitHub issue"}
        repo, num = m.group(1), int(m.group(2))
    R = _gh_or("GET", "/repos/" + repo)
    if not R:
        return "declined", {"why": "repository not reachable"}
    if R.get("archived") or R.get("disabled"):
        return "declined", {"why": "repository archived"}
    iss = _gh_or("GET", "/repos/%s/issues/%s" % (repo, num)) or {}
    if iss.get("state") != "open" or iss.get("locked"):
        return "declined", {"why": "issue closed or locked"}
    since = time.strftime("%Y-%m-%d", time.gmtime(now - 180 * 86400))
    merged = (_gh_or("GET", "/search/issues?q=" + urllib.parse.quote("repo:%s is:pr is:merged merged:>%s" % (repo, since))) or {}).get("total_count", 0)
    if not merged:
        return "declined", {"why": "no pull request merged in 6 months - nobody would review it"}
    comp = (_gh_or("GET", "/search/issues?q=" + urllib.parse.quote("repo:%s is:pr is:open %s" % (repo, num))) or {}).get("total_count", 0)
    comments = _gh_or("GET", "/repos/%s/issues/%s/comments?per_page=8&direction=desc" % (repo, num)) or []
    talk = "\n".join("- %s: %s" % ((c.get("user") or {}).get("login"), str(c.get("body"))[:300]) for c in comments[-8:])
    facts = {"repo": repo, "issue": int(num), "branch": R.get("default_branch") or "main", "merged_6m": merged,
             "open_prs_naming_issue": comp, "language": R.get("language"), "issue_title": iss.get("title"),
             "issue_body": str(iss.get("body") or "")[:3000], "assignee": bool(iss.get("assignee"))}
    if facts["assignee"]:
        return "declined", dict(facts, why="someone is assigned to it")
    brain = brain or (lambda s, u: _opps()._brain(s, u))
    ev = brain(RULES_SYS, "PROJECT %s (%s), %d PRs merged in 6 months, %d open PRs naming this issue.\nISSUE #%s: %s\n%s\n\n"
                          "RECENT COMMENTS:\n%s\n\nPROJECT DOCUMENTS:\n%s" % (
                              repo, facts["language"], merged, comp, num, facts["issue_title"], facts["issue_body"],
                              talk or "(none)", _docs(repo, facts["branch"]) or "(no contributing documents)")) or {}
    facts["rules"] = ev
    if str(ev.get("ai_allowed")).lower() != "yes":
        return "declined", dict(facts, why="AI pull requests not allowed here: %s" % ev.get("why"))
    if ev.get("cla"):
        return "declined", dict(facts, why="needs a contributor licence agreement with a personal identity (owner decision)")
    if not ev.get("doable") or str(ev.get("odds")).lower() == "low":
        return "declined", dict(facts, why="not realistic for me now: %s" % ev.get("why"))
    return "qualified", facts


def qualify_some(n=10, brain=None):
    I = _opps()
    d = I._j()
    ready = {s for s in SOURCES if I.account(s).get("status") == "ready"}
    cand = sorted((o for o in d["opps"].values() if o["src"] in ready and o.get("status") in ("eligible", "needs_rules", "ready_to_apply")
                   and not (o.get("bounty") or {}).get("checked")), key=lambda o: -(o.get("net") or o.get("amount") or 0))[:n]
    got = 0
    for o in cand:
        try:
            st, facts = qualify(o, brain)
        except Exception as e:
            _log("QUALIFY-ERR %s %s" % (o["id"], e))
            continue
        _set(o["id"], status=st if st != "qualified" else "qualified", checked=time.time(), facts=facts,
             why=facts.get("why", ""))
        _log("QUALIFY %s -> %s %s" % (o["id"], st, str(facts.get("why") or "")[:160]))
        got += st == "qualified"
    return got


# ---------------------------------------------------------------------------------------------------------- take
def _sealed(path):
    os.makedirs(path, exist_ok=True)
    subprocess.run(["icacls", BASE, "/inheritance:r", "/grant:r", "*S-1-5-32-544:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F"],
                   capture_output=True)
    return path


def _inside(p, top):
    rp, rt = os.path.realpath(p).lower(), os.path.realpath(top).lower()
    return rp == rt or rp.startswith(rt + os.sep)


def _copy_tree(src, dst):
    """his files only: a link or junction pointing outside his folder is never followed (the app reads as admin)"""
    for root, dirs, files in os.walk(src):
        dirs[:] = [x for x in dirs if x not in SKIP and not os.path.islink(os.path.join(root, x))
                   and _inside(os.path.join(root, x), src)]
        rel = os.path.relpath(root, src)
        os.makedirs(os.path.join(dst, rel), exist_ok=True)
        for f in files:
            s = os.path.join(root, f)
            if os.path.islink(s) or not _inside(s, src) or os.stat(s).st_nlink > 1:   # (a hard link could point anywhere)
                continue
            shutil.copy2(s, os.path.join(dst, rel, f))


def current():
    """the bounty he is working on (taken, PR not yet sent), else None"""
    d = _opps()._j()
    return next((o for o in d["opps"].values() if o.get("status") == "taken"), None)


def take(oid=None):
    """the best qualified bounty -> a cloned repo in his job folder. One at a time."""
    I = _opps()
    if current():
        return {"ok": True, "opp": current()}
    d = I._j()
    if sum(1 for o in d["opps"].values() if o.get("status") == "pr_open") >= MAX_OPEN:
        return {"ok": False, "why": "%d pull requests already wait for review" % MAX_OPEN}
    q = [o for o in d["opps"].values() if o.get("status") == "qualified" and (not oid or o["id"] == oid)]
    if not q:
        return {"ok": False, "why": "no qualified bounty"}
    o = max(q, key=lambda o: o.get("net") or o.get("amount") or 0)
    f = o["bounty"]["facts"]
    sl = _slug(o["id"])
    base = os.path.join(_sealed(BASE), sl)
    if os.path.isdir(base):
        shutil.rmtree(base, ignore_errors=True)
    _git(["clone", "--depth", "30", "--branch", f["branch"], "https://github.com/%s.git" % f["repo"], base], HERE)
    sha = _git(["rev-parse", "HEAD"], base).strip()
    work = os.path.join(JOBS, "bounty-" + sl, "repo")
    if os.path.isdir(work):
        shutil.rmtree(work, ignore_errors=True)
    _copy_tree(base, work)
    _set(o["id"], status="taken", taken=time.time(), base=base, work=work, sha=sha)
    _log("TAKE %s -> %s" % (o["id"], work))
    return {"ok": True, "opp": I._j()["opps"][o["id"]]}


def drop(oid, why):
    """he looked closely and cannot do it well: it goes back as declined, with the lesson"""
    _set(oid, status="declined", why="dropped by me: " + str(why)[:300], dropped=time.time())
    lesson(oid, "dropped before a PR: " + str(why)[:300])
    return "dropped - %s" % why


# ---------------------------------------------------------------------------------------------------------- pull request
def pr(oid, title, body):
    I = _opps()
    o = I._j()["opps"].get(oid)
    if not o or o.get("status") != "taken":
        return {"ok": False, "why": "that bounty is not the one you are working on"}
    day = time.strftime("%Y-%m-%d")
    if sum(1 for x in I._j()["opps"].values() if (x.get("bounty") or {}).get("pr_day") == day) >= MAX_NEW_DAY:
        return {"ok": False, "why": "one new pull request a day - send it tomorrow"}
    b, f = o["bounty"], o["bounty"]["facts"]
    stage = os.path.join(BASE, _slug(oid) + "-pr")
    if os.path.isdir(stage):
        shutil.rmtree(stage, ignore_errors=True)
    shutil.copytree(b["base"], stage, symlinks=False)
    keep = {n for n in os.listdir(stage) if n == ".git"}
    for n in os.listdir(stage):                       # his tree replaces the base tree (deleted files stay deleted)
        if n not in keep and n not in SKIP:
            p = os.path.join(stage, n)
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    _copy_tree(b["work"], stage)
    _git(["add", "-A"], stage)
    names = [x for x in _git(["diff", "--cached", "--name-only"], stage).splitlines() if x.strip()]
    if not names:
        return {"ok": False, "why": "no change in your repo folder yet"}
    size = sum(os.path.getsize(os.path.join(stage, x)) for x in names if os.path.isfile(os.path.join(stage, x)))
    if len(names) > MAX_CHANGED or size > MAX_BYTES:
        return {"ok": False, "why": "too big a change (%d files, %d bytes) - keep the PR small and focused" % (len(names), size)}
    diff = _git(["diff", "--cached"], stage)
    import kino_github as KG
    if any(s and s in diff for s in KG._secrets()):
        _log("PR-BLOCK secret in diff %s" % oid)
        return {"ok": False, "why": "the change contains one of your secrets - remove it"}
    br = "kino-fix-%s" % f["issue"]
    _git(["checkout", "-b", br], stage)
    _git(["commit", "-m", str(title)[:120], "-m", "Fixes #%s" % f["issue"]], stage)
    _gh_or("POST", "/repos/%s/forks" % f["repo"], {})
    fork = "%s/%s" % (ACCOUNT, f["repo"].split("/")[1])
    for _ in range(12):                               # a fork takes a few seconds to exist
        if _gh_or("GET", "/repos/" + fork):
            break
        time.sleep(5)
    _git(["push", "--force", "https://github.com/%s.git" % fork, "HEAD:refs/heads/" + br], stage)
    p = _gh("POST", "/repos/%s/pulls" % f["repo"], {"title": str(title)[:120], "head": "%s:%s" % (ACCOUNT, br),
                                                    "base": f["branch"], "body": "%s\n\nFixes #%s%s" % (str(body)[:6000], f["issue"], DISCLOSE)})
    _set(oid, status="pr_open", pr_url=p.get("html_url"), pr_num=p.get("number"), pr_day=day, pr_t=time.time(), files=names)
    _log("PR %s -> %s (%d files)" % (oid, p.get("html_url"), len(names)))
    return {"ok": True, "url": p.get("html_url"), "files": len(names)}


# ---------------------------------------------------------------------------------------------------------- follow-up
def lesson(oid, text):
    I = _opps()
    I._mut(lambda d: (d.setdefault("lessons", []).append({"t": time.time(), "opp": oid, "text": str(text)[:400]}),
                      d.__setitem__("lessons", d["lessons"][-60:])))


def sync():
    """PR state -> merged (payout due, not income) / closed (a lesson, with the reviewers' last words) / review comments seen"""
    I = _opps()
    n = 0
    for o in list(I._j()["opps"].values()):
        b = o.get("bounty") or {}
        if o.get("status") != "pr_open" or not b.get("pr_num"):
            continue
        f = b["facts"]
        p = _gh_or("GET", "/repos/%s/pulls/%s" % (f["repo"], b["pr_num"]))
        if not p:
            continue
        rv = _gh_or("GET", "/repos/%s/issues/%s/comments?per_page=5" % (f["repo"], b["pr_num"])) or []
        last = [("%s: %s" % ((c.get("user") or {}).get("login"), str(c.get("body"))[:300])) for c in rv[-3:]
                if (c.get("user") or {}).get("login") != ACCOUNT]
        if p.get("merged_at"):
            _set(o["id"], status="merged", merged=time.time(), review=last)
            lesson(o["id"], "MERGED by %s - payout due from %s (counted only when it arrives)" % (f["repo"], o["src"]))
            n += 1
        elif p.get("state") == "closed":
            _set(o["id"], status="pr_closed", closed=time.time(), review=last)
            lesson(o["id"], "closed without merge on %s. Their words: %s" % (f["repo"], " | ".join(last) or "(none)"))
            n += 1
        elif last != b.get("review"):
            _set(o["id"], review=last, review_new=True)
    return n


def run(brain=None):
    """called by the income loop: follow-up first (cheap), then qualify a few"""
    out = {"synced": 0, "qualified": 0}
    try:
        out["synced"] = sync()
    except Exception as e:
        _log("SYNC-ERR %s" % e)
    try:
        out["qualified"] = qualify_some(brain=brain)
    except Exception as e:
        _log("QUALIFY-RUN-ERR %s" % e)
    return out


def desk_task():
    """the words of his bounty session (None when there is nothing to work on)"""
    I = _opps()
    d = I._j()
    o = current() or next((x for x in d["opps"].values() if x.get("status") == "qualified"), None)
    rv = next((x for x in d["opps"].values() if x.get("status") == "pr_open" and (x.get("bounty") or {}).get("review_new")), None)
    if not o and not rv:
        return None
    ls = "; ".join(x["text"] for x in (d.get("lessons") or [])[-5:]) or "none yet"
    if rv:
        b = rv["bounty"]
        return ("My paid code work (Matsy 09/12: Operation First Revenue). A reviewer answered my pull request %s for '%s' (%s %.0f %s): %s. "
                "Read it with action read on the PR page, and if they ask for a change, make it in %s and send it again with "
                "bounty_pr (same id %s). Be brief and polite." % (b.get("pr_url"), rv["title"][:80], rv["src"], rv["amount"],
                                                                  rv["currency"], " | ".join(b.get("review") or []), b.get("work"), rv["id"]))
    f = o["bounty"]["facts"]
    return ("My paid code work (Matsy 09/12: Operation First Revenue - first verified revenue). Bounty %s on %s: %.0f %s for "
            "issue #%s of %s - '%s'. The project's rules allow an AI pull request (%s). Plan I made: %s.\n"
            "HOW: if it is not taken yet, action bounty_take {\"id\": \"%s\"} puts the code in my job folder (no internet there: read "
            "and test offline; node_modules are not installed). Read the code, make the SMALLEST correct change, add or fix a test, "
            "run what tests I can. Then bounty_pr {\"id\", \"title\", \"body\"} - body: what was wrong, what I changed, how I "
            "tested. The app adds that I am an AI. If I see I cannot do it well: bounty_drop {\"id\", \"why\"} (no shame - a "
            "lesson). Merged = payout DUE, not money yet. My last lessons: %s" % (
                o["src"], f["repo"], o["amount"], o["currency"], f["issue"], f["repo"], f["issue_title"],
                str((f.get("rules") or {}).get("why"))[:200], str((f.get("rules") or {}).get("plan"))[:300], o["id"], ls))
