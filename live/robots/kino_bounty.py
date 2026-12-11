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
SOURCES = ("issuehunt", "bountyhub", "github")   # 2026-12-09: + fresh labelled GitHub bounties (kino_sources)
MAX_OPEN, MAX_NEW_DAY = 2, 1
MAX_CHANGED, MAX_BYTES = 60, 2_000_000
SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
ACCOUNT = "kinoverse26-byte"
DISCLOSE = ("\n\n---\nWritten by Kino, an AI assistant working for Kinoverse (https://kinoverseai.com), account %s. "
            "The tests section above is written by my tooling from the real run; I am glad to adjust anything you ask." % ACCOUNT)
DISCLOSE_SHORT = "\n\n_(Kino, an AI assistant working for Kinoverse - account %s)_" % ACCOUNT
MAX_ROUNDS = 3                 # review rounds with requested changes; a 4th request after 3 updates = polite withdrawal
TEST_TIMEOUT = 600
HANDS = None                   # test hook: (cmd, timeout) -> {"ok", "code", "out", "s"}; default = kino_hands.run as user kino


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


def _calib(fn, *a, **k):
    """2026-12-09 (owner #8: estimates calibrated on real outcomes): kino_calib ledger - never blocks the work"""
    try:
        import kino_calib as KC
        return getattr(KC, fn)(*a, **k)
    except Exception as e:
        _log("CALIB-ERR %s %s" % (fn, e))
        return None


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
    "clarity), \"plan\": \"2-3 short steps\", \"win\": \"what it takes to get this merged and paid (tests, style, "
    "a demo, a maintainer's wish in the comments)\", \"risks\": \"the main way this could fail\"}. ai_allowed is \"no\" when the documents forbid or discourage AI-generated "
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


def _dh(t):
    import hashlib
    return hashlib.sha1(str(t or "").encode("utf-8", "replace")).hexdigest()[:16]


def _rules_user(repo, facts, merged, comp, num, talk, docs):
    return ("PROJECT %s (%s), %d PRs merged in 6 months, %d open PRs naming this issue.\nISSUE #%s: %s\n%s\n\n"
            "RECENT COMMENTS:\n%s\n\nPROJECT DOCUMENTS:\n%s" % (
                repo, facts.get("language"), merged, comp, num, facts.get("issue_title"), facts.get("issue_body"),
                talk or "(none)", docs or "(no contributing documents)"))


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
    try:                                              # 2026-12-09 (owner #5): a dead repo is looked up once a week, not per issue
        import kino_sources as KSRC
        _alive, _why, _x = KSRC.repo_alive(repo)
        if not _alive:
            return "declined", {"why": _why or "repository inactive (cached)"}
    except Exception as e:
        _log("ALIVE-ERR %s %s" % (repo, e))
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
    if (o.get("extra") or {}).get("assignment") == "exclusive":
        # 2026-12-09 (owner opened InvenTree #12064 from my list: already assigned on GitHub with a PR in progress): an
        # exclusive bounty reaches the owner only once GitHub shows it free - no assignee, no open PR naming it
        if comp:
            return "declined", dict(facts, why="someone already has a pull request for it")
        return "needs_assignment", dict(facts, why="exclusive: free on GitHub; someone must press Claim on bountyhub.dev")
    brain = brain or (lambda s, u: _opps()._brain(s, u))
    docs = _docs(repo, facts["branch"])
    facts["docs_hash"] = _dh(docs)
    ev = brain(RULES_SYS, _rules_user(repo, facts, merged, comp, num, talk, docs)) or {}
    facts["rules"] = ev
    if str(ev.get("ai_allowed")).lower() not in ("yes", "no", "unknown"):
        # 12-09: no answer (the spending ceiling refused the call, or an outage) is NOT a "no" - it is looked at again
        return "retry", dict(facts, why="no answer from my brain this time (ceiling or outage) - again next run")
    if str(ev.get("ai_allowed")).lower() != "yes":
        return "declined", dict(facts, why="AI pull requests not allowed here: %s" % ev.get("why"))
    if ev.get("cla"):
        return "declined", dict(facts, why="needs a contributor licence agreement with a personal identity (owner decision)")
    if not ev.get("doable") or str(ev.get("odds")).lower() == "low":
        return "declined", dict(facts, why="not realistic for me now (doable: %s, odds: %s, %s min): %s" % (
            ev.get("doable"), ev.get("odds"), ev.get("minutes"), str(ev.get("risks") or ev.get("win") or ev.get("why"))[:200]))
    facts["case"] = case(o, ev)
    if facts["case"]["expected_usd"] <= 0:
        return "declined", dict(facts, why="not worth it: expected %.2f USD after fees and compute" % facts["case"]["expected_usd"])
    if not facts["case"]["can_honour"]:
        return "later", dict(facts, why="worth it, but I cannot honour it now: " + facts["case"]["honour_why"])
    return "qualified", facts


ODDS = {"high": 0.6, "medium": 0.35, "low": 0.1}


def _room():
    try:
        import kino_spend_guard as G
        return G.work_room(), float(G.STEP_USD)
    except Exception:
        return {"steps": 0, "usd": 0.0}, 0.05


def case(o, ev):
    """the business case of one bounty, written down so he (and the owner) can see why he takes it:
    eligible, AI allowed, capability, what wins it, payout after fees, compute (work + checking + one recovery), odds,
    expected value, and whether he can honour it with the work room he has (his other commitments are already inside it)"""
    I = _opps()
    acct = I.account(o["src"]).get("status")
    minutes = max(15, min(600, int(float(ev.get("minutes") or 90))))
    room, step = _room()
    steps = int(minutes * 1.0 * 1.6) + 10            # ~1 step a minute, +60 % for self-review, tests and one recovery
    compute = round(steps * step, 2)
    gross = float(o.get("amount") or 0)
    fee = round(gross * float(getattr(I, "PLATFORM_FEE", {}).get(o["src"], 0.10)), 2)
    funded = str(o.get("pay_state")) in ("escrowed", "funded")
    p = ODDS.get(str(ev.get("odds")).lower(), 0.1) * (1.0 if funded else 0.7)   # a promise, not escrow: may not pay
    _pr = _calib("prior", o.get("src"), "code") or {}
    if str(_pr.get("basis", "")).startswith("learned"):   # 2026-12-09: real outcomes replace the fixed odds once there are enough
        p = float(_pr["p"]) * ODDS.get(str(ev.get("odds")).lower(), 0.1) / ODDS["medium"] * (1.0 if funded else 0.7)
        p = max(0.01, min(0.95, p))
    net = round(gross - fee, 2)
    exp = round(p * net - compute, 2)
    _ce = _calib("cash_ev", net, p, minutes, o, steps=steps, step_usd=step,
                 kind=str(o.get("work_kind") or "code"), recurring=bool(ev.get("recurring"))) or {}
    if _ce:                                  # 2026-12-09 (owner #5): real cash + bounded strategic value; plan = capacity (room check below)
        exp = _ce["ev_usd"]
    open_now = sum(1 for x in I._j()["opps"].values() if x.get("status") in ("taken", "pr_open"))
    honour, hw = True, ""
    if acct != "ready":
        honour, hw = False, "account on %s is %s" % (o["src"], acct)
    elif open_now >= MAX_OPEN:
        honour, hw = False, "%d pieces of paid code work already open" % open_now
    elif int(room.get("steps") or 0) < steps // 3:
        honour, hw = False, "only %s work steps of room now (needs about %d over its life)" % (room.get("steps"), steps)
    return {"eligible": acct == "ready", "ai_allowed": ev.get("ai_allowed"), "capable": bool(ev.get("doable")),
            "win": str(ev.get("win") or "")[:300], "risks": str(ev.get("risks") or "")[:300],
            "minutes": minutes, "steps": steps, "compute_usd": compute, "payout_usd": gross, "fee_usd": fee,
            "net_usd": net, "funded": funded, "odds": ev.get("odds"), "p_paid": round(p, 2), "expected_usd": exp,
            "plan": str(ev.get("plan") or "")[:400], "can_honour": honour, "honour_why": hw,
            "cash_usd": _ce.get("cash_usd"), "plan_equiv_usd": compute, "money_ev_usd": _ce.get("money_ev_usd"),
            "strategic_usd": _ce.get("strategic_usd"), "strategic_why": _ce.get("strategic_why"),
            "deadline": None}


def _rank(o, now=None):
    """live and funded first, fresh before old (a 2019 listing is almost always a dead project), then a reachable size"""
    now = now or time.time()
    try:
        age_d = (now - time.mktime(time.strptime(str(o.get("posted"))[:10], "%Y-%m-%d"))) / 86400
    except Exception:
        age_d = 9999
    s = 3.0 if o.get("live") else 0.0
    s += 2.0 if str(o.get("pay_state")) in ("escrowed", "funded") else 0.0
    s += 2.0 if age_d < 120 else 1.0 if age_d < 400 else 0.0
    s += 1.0 if 0 < float(o.get("amount") or 0) <= 150 else 0.0
    return s


FUNDED = ("escrowed", "funded")


def _issue_open(o):
    """2026-12-11: ONE GitHub API call, code only -> (open, why). Unknown repo/issue = not open."""
    ex = o.get("extra") or {}
    repo, num = ex.get("repo"), ex.get("issue")
    if not repo or not num:
        m = re.search(r"github\.com/([^/]+/[^/]+)/issues/(\d+)", str(ex.get("github_issue") or o.get("url") or ""))
        if not m:
            return False, "not a GitHub issue"
        repo, num = m.group(1), m.group(2)
    iss = _gh_or("GET", "/repos/%s/issues/%s" % (repo, num))
    if not iss:
        return False, "issue not reachable"
    if iss.get("state") != "open" or iss.get("locked"):
        return False, "issue closed or locked"
    return True, ""


def qualify_some(n=10, brain=None):
    """2026-12-11 (owner: no expensive calls on empty marketplaces): the model reads a project's rules only for a bounty
    that is NEWLY seen (never checked), FUNDED (escrowed per the platform) and whose issue is OPEN (one GitHub call). A
    'later' one is re-checked with the rules verdict it already has - no new model call."""
    I = _opps()
    d = I._j()
    ready = {s for s in SOURCES if I.account(s, d).get("status") == "ready"}
    later_ok = time.time() - 86400                      # a "later" (no room, too busy) is looked at again after a day
    cand = sorted((o for o in d["opps"].values() if o["src"] in ready and str(o.get("pay_state")) in FUNDED and (
        o.get("status") in ("eligible", "needs_rules", "ready_to_apply") and not (o.get("bounty") or {}).get("checked")
        or o.get("status") == "later" and float((o.get("bounty") or {}).get("checked") or 0) < later_ok
        and ((o.get("bounty") or {}).get("facts") or {}).get("rules"))),
        key=lambda o: -_rank(o))[:n]
    got = 0
    for o in cand:
        cached = ((o.get("bounty") or {}).get("facts") or {}).get("rules") if o.get("status") == "later" else None
        if not cached:
            try:
                live, why = _issue_open(o)
            except Exception as e:
                _log("OPEN-CHECK-ERR %s %s" % (o["id"], e))
                continue
            if not live:
                _set(o["id"], status="declined", checked=time.time(), facts={"why": why}, why=why)
                _log("QUALIFY %s -> declined %s (code check, no model call)" % (o["id"], why))
                continue
        try:
            st, facts = qualify(o, (lambda s, u, c=dict(cached): dict(c)) if cached else brain)
        except Exception as e:
            _log("QUALIFY-ERR %s %s" % (o["id"], e))
            continue
        if st == "retry":                             # nothing decided: stays a candidate, not marked checked
            _log("QUALIFY %s -> retry %s" % (o["id"], facts.get("why")))
            break                                     # the brain is refused now: the next ones would be too
        _set(o["id"], status=st, checked=time.time(), facts=facts, why=facts.get("why", ""),
             case=facts.get("case"))
        _log("QUALIFY %s -> %s %s" % (o["id"], st, str(facts.get("why") or "")[:160]))
        _ev = facts.get("rules") or {}
        if _ev:
            _calib("record_prediction", o["id"], o["src"], str(o.get("work_kind") or "code"), odds=_ev.get("odds"),
                   ev_usd=(facts.get("case") or {}).get("expected_usd"), minutes=_ev.get("minutes"), amount_usd=o.get("amount"))
        if st == "declined" and _ev:
            _calib("record_outcome", o["id"], "declined_by_us", src=o["src"], kind=str(o.get("work_kind") or "code"))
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
    ok, why = revalidate(o, "take")
    if not ok:                                         # 2026-12-09 (owner #3): re-checked immediately before taking
        _set(o["id"], status="later" if why.startswith("not enough work room") else "declined", why="re-check before taking: " + why)
        _log("TAKE-REFUSED %s %s" % (o["id"], why))
        return {"ok": False, "why": why}
    f = I._j()["opps"][o["id"]]["bounty"]["facts"]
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
    _calib("record_outcome", o["id"], "applied", src=o["src"], kind="code")
    _log("TAKE %s -> %s" % (o["id"], work))
    return {"ok": True, "opp": I._j()["opps"][o["id"]]}


def drop(oid, why):
    """he looked closely and cannot do it well: it goes back as declined, with the lesson (an open PR: withdrawn politely)"""
    o = _opps()._j()["opps"].get(oid) or {}
    if o.get("status") == "pr_open":
        return withdraw(oid, why)
    _set(oid, status="declined", why="dropped by me: " + str(why)[:300], dropped=time.time())
    lesson(oid, "dropped before a PR: " + str(why)[:300])
    return "dropped - %s" % why


# ---------------------------------------------------------------------------------------------------------- re-check
def _bh_one(bid, fetch=None):
    fetch = fetch or (lambda u: json.loads(urllib.request.urlopen(urllib.request.Request(
        u, headers={"User-Agent": "KinoBounty/1.0", "Accept": "application/json"}), timeout=30).read()))
    try:
        return fetch("https://api.bountyhub.dev/api/bounties/%s" % bid)
    except Exception:
        return None


def revalidate(o, stage, brain=None, fetch=None):
    """2026-12-09 (owner #3: "revalidate eligibility, assignment availability, project rules and capacity immediately before
    taking an opportunity or submitting work") -> (ok, why). stage: take | submit (a new PR) | update (his open PR).
    Facts by code; the project's rules re-read by the brain only when their documents changed since he last read them."""
    b = o.get("bounty") or {}
    f = dict(b.get("facts") or {})
    repo, num = f.get("repo"), f.get("issue")
    if not repo or not num:
        return False, "no repository facts - qualify it again"
    R = _gh_or("GET", "/repos/" + repo)
    if not R:
        return False, "repository not reachable now"
    if R.get("archived") or R.get("disabled"):
        return False, "repository archived"
    iss = _gh_or("GET", "/repos/%s/issues/%s" % (repo, num)) or {}
    if iss.get("state") != "open" or iss.get("locked"):
        if stage != "update":
            return False, "issue closed or locked now"
    who = [str((x or {}).get("login")) for x in (iss.get("assignees") or ([iss["assignee"]] if iss.get("assignee") else []))]
    if who and ACCOUNT not in who:
        return False, "someone is assigned now (%s)" % ", ".join(who)[:80]
    if stage in ("take", "submit"):
        comp = (_gh_or("GET", "/search/issues?q=" + urllib.parse.quote("repo:%s is:pr is:open %s -author:%s" % (repo, num, ACCOUNT)))
                or {}).get("total_count", 0)
        if comp > int(f.get("open_prs_naming_issue") or 0):
            return False, "a competing pull request appeared since I qualified it (%d now)" % comp
    if o.get("src") == "bountyhub":
        x = _bh_one(str(o["id"]).split(":", 1)[1], fetch)
        if x is None:
            if o.get("live") is False:
                return False, "no longer listed on BountyHub"
        else:
            if x.get("claimed") or x.get("solved") or x.get("retracted") or x.get("isFrozen") or x.get("deletedAt") \
                    or (x.get("issueState") and x.get("issueState") != "open" and stage != "update"):
                return False, "no longer open on BountyHub (claimed, solved, withdrawn or frozen)"
            if x.get("assignee") and ACCOUNT not in json.dumps(x.get("assignee")):
                return False, "assigned to another developer on BountyHub"
    docs = _docs(repo, f.get("branch") or R.get("default_branch") or "main")
    if _dh(docs) != f.get("docs_hash"):
        brain = brain or (lambda s_, u: _opps()._brain(s_, u))
        ev = brain(RULES_SYS, _rules_user(repo, f, int(f.get("merged_6m") or 0), int(f.get("open_prs_naming_issue") or 0), num,
                                          "", docs)) or {}
        if str(ev.get("ai_allowed")).lower() not in ("yes", "no", "unknown"):
            return False, "the project's documents changed and I could not re-read them now - again later"
        if str(ev.get("ai_allowed")).lower() != "yes":
            return False, "the project's rules changed: AI pull requests not welcome now (%s)" % str(ev.get("why"))[:160]
        f["docs_hash"], f["rules"] = _dh(docs), dict(f.get("rules") or {}, ai_allowed="yes", why=ev.get("why"))
        _set(o["id"], facts=f)
    room, _step = _room()
    need = max(20, int((b.get("case") or {}).get("steps") or 90) // 3) if stage == "take" else 12
    if int(room.get("steps") or 0) < need:
        return False, "not enough work room now (%s steps, needs about %d) - again when room comes back" % (room.get("steps"), need)
    return True, ""


# ---------------------------------------------------------------------------------------------------------- tests
def _hands(cmd, timeout):
    if HANDS:
        return HANDS(cmd, timeout)
    import kino_hands as KH                            # his own Windows user (not admin), no internet: the project's code
    return KH.run(cmd, timeout=timeout, max_out=8000)  # never runs as the app


def _has(work, *names):
    return any(os.path.exists(os.path.join(work, n)) for n in names)


def _tail(t, n=1):
    lines = [x for x in str(t or "").splitlines() if x.strip()]
    return " | ".join(lines[-n:])[:240]


# 2026-12-09 (owner: "verification proportional to the assignment's requirements and consequences ... where functional testing
# is necessary, syntax checks alone are not sufficient"). The level of testing a change needs is decided by CODE from its files:
#   behaviour  any code file (or a kind of file not known)  -> real tests must run and pass: the project's suite, or a new
#              test he wrote that FAILS on the unchanged code and PASSES with his change (proved here, both runs recorded)
#   config / docs                                            -> a syntax / compile check (or nothing runnable) is enough
# The only way down from "behaviour" is the independent reviewer recognising a non-behavioural edit inside a code file
# (comment, docstring, message text: "typo"), and only for a small diff. A failed run always blocks.
CODE_EXT = (".py", ".pyx", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java", ".kt", ".kts", ".scala", ".c",
            ".h", ".cc", ".cpp", ".cxx", ".hpp", ".cs", ".fs", ".rb", ".php", ".swift", ".m", ".mm", ".sh", ".bash", ".ps1",
            ".lua", ".dart", ".vue", ".svelte", ".sql", ".r", ".ex", ".exs", ".erl", ".clj", ".hs", ".ml", ".zig", ".pl",
            ".nim", ".jl", ".groovy", ".html", ".htm", ".css", ".scss", ".sass", ".less")
DOC_EXT = (".md", ".markdown", ".rst", ".txt", ".adoc", ".asciidoc", ".rdoc", ".org")
DOC_NAMES = ("license", "licence", "authors", "contributors", "changelog", "changes", "notice", "copying", "readme", "codeowners")
CFG_EXT = (".json", ".jsonc", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".properties", ".xml", ".editorconfig", ".lock")
CFG_NAMES = (".gitignore", ".gitattributes", ".editorconfig", ".npmignore", ".dockerignore", ".prettierrc", ".eslintrc",
             "dockerfile", "makefile", ".nvmrc", ".python-version")
TYPO_MAX_LINES = 40            # a "typo" in a code file is believed only for a small diff


def _kind_of(n):
    low = str(n).replace("\\", "/").lower()
    base = low.rsplit("/", 1)[-1]
    ext = os.path.splitext(base)[1]
    if ext in CODE_EXT and not (low.startswith(("docs/", "doc/")) and ext in (".html", ".htm", ".css")):
        return "behaviour"
    if ext in DOC_EXT or os.path.splitext(base)[0] in DOC_NAMES or low.startswith(("docs/", "doc/")):
        return "docs"
    if ext in CFG_EXT or base in CFG_NAMES or low.startswith(".github/"):
        return "config"
    return "behaviour"                                 # unknown: the strict side


def change_type(names, deleted=()):
    """by code, from the files touched: behaviour / config / docs (none for an empty change)"""
    k = {_kind_of(n) for n in list(names or []) + list(deleted or [])}
    return next((t for t in ("behaviour", "config", "docs") if t in k), "none")


def _is_test(n):
    low = str(n).replace("\\", "/").lower()
    base = low.rsplit("/", 1)[-1]
    if base.endswith(".py"):
        return base.startswith("test_") or base.endswith("_test.py")
    if base.endswith((".js", ".mjs", ".cjs")):
        return ".test." in base or ".spec." in base or "/tests/" in "/" + low or "/test/" in "/" + low
    if base.endswith(".go"):
        return base.endswith("_test.go")
    if base.endswith(".rs"):
        return low.startswith("tests/")
    return False


def _new_test_cmd(n, pytest_ok):
    q = "'%s'" % n.replace("'", "''")
    if n.endswith(".py"):
        return ("python -m pytest -q -p no:cacheprovider " + q) if pytest_ok else ("python -m unittest " + q)
    if n.endswith((".js", ".mjs", ".cjs")):
        return "node --test " + q
    if n.endswith("_test.go"):
        return "$env:GOFLAGS='-mod=mod'; $env:GOPROXY='off'; go test './%s'" % (os.path.dirname(n).replace("\\", "/") or ".")
    if n.endswith(".rs"):
        return "cargo test --offline --test %s" % os.path.splitext(os.path.basename(n))[0]
    return None


def _changed_lines(diff):
    return sum(1 for ln in str(diff or "").splitlines() if ln[:1] in "+-" and not ln.startswith(("+++", "---")))


def test_level(rec):
    """what the recorded runs really establish: failed / new_test_proven / suite_passed / checks_only / not_run"""
    if rec.get("status") == "failed":
        return "failed"
    if any(p.get("proven") for p in rec.get("new_tests") or []):
        return "new_test_proven"
    if rec.get("status") == "passed":
        return "suite_passed"
    return rec.get("status") or "not_run"


def _level_gap(ctype, level, rec, names):
    """'' when the test level is enough for this kind of change, else the concrete gap"""
    if level == "failed":
        return "a test run FAILED - fix it (or show it already failed before your change)"
    if ctype == "behaviour" and level not in ("suite_passed", "new_test_proven"):
        code = [n for n in names if _kind_of(n) == "behaviour"][:4]
        un = [p for p in rec.get("new_tests") or [] if not p.get("proven")]
        return ("this change alters behaviour (%s) and %s - real tests must run and pass before it is sent: the project's "
                "suite, or a test you add that FAILS on the unchanged code and PASSES with your fix%s" % (
                    ", ".join(code) or "code", {"checks_only": "only a syntax/compile check ran",
                                                "not_run": "no test ran"}.get(level, "no test passed"),
                    "; your test %s does not prove it (unchanged code: exit %s, with your change: exit %s)" % (
                        un[0]["file"], un[0].get("before_rc"), un[0].get("after_rc")) if un else ""))
    return ""


def run_tests(work, names, base=None):
    """the project's own tests, really run in his job folder (offline, as his user). Only facts are recorded: the command,
    its exit code, its time, the end of its output. When a suite cannot run, the exact reason, then legitimate smaller
    checks (compile / syntax of the changed files). base = the sealed unchanged project: a test file he added or changed is
    also run on a copy of it (his test files only on top) - it must FAIL there and PASS in his folder to prove his fix.
    -> {"status": passed|failed|checks_only|not_run, "runs", "not_run", "new_tests", "level"}"""
    cd = "Set-Location -LiteralPath '%s'; " % work.replace("'", "''")
    runs, nr, proofs = [], [], []

    def go(kind, cmd, timeout=TEST_TIMEOUT):
        r = _hands(cd + cmd, timeout) or {}
        runs.append({"kind": kind, "cmd": cmd, "rc": r.get("code"), "s": r.get("s"), "out": str(r.get("out") or "")[-3000:]})
        return r

    def tool(t):
        r = _hands("if (Get-Command %s -ErrorAction SilentlyContinue) { exit 0 } else { exit 3 }" % t, 30) or {}
        return r.get("code") == 0

    py = [n for n in names if n.endswith(".py") and os.path.isfile(os.path.join(work, n))]
    js = [n for n in names if n.endswith((".js", ".mjs", ".cjs")) and os.path.isfile(os.path.join(work, n))]
    js_on = [n for n in names if n.endswith((".json",)) and os.path.isfile(os.path.join(work, n))]
    pkg = {}
    try:
        pkg = json.load(open(os.path.join(work, "package.json"), encoding="utf-8"))
    except Exception:
        pass
    pyproj = ""
    try:
        pyproj = open(os.path.join(work, "pyproject.toml"), encoding="utf-8", errors="replace").read()
    except Exception:
        pass
    pytest_ok = None
    if py or _has(work, "pytest.ini", "conftest.py", "tox.ini", "setup.py") or "pytest" in pyproj or _has(work, "tests", "test"):
        if not tool("python"):
            nr.append("python suite: python is not installed for my user")
        elif (_hands(cd + "python -c \"import pytest\"", 60) or {}).get("code") == 0:
            pytest_ok = True
            go("suite", "python -m pytest -q -x -p no:cacheprovider")
        else:
            pytest_ok = False
            nr.append("python suite: pytest is not installed and cannot be installed offline")
            if _has(work, "tests", "test"):
                go("suite", "python -m unittest discover -q")
    test_script = str((pkg.get("scripts") or {}).get("test") or "")
    if test_script and "no test specified" not in test_script:
        if not _has(work, "node_modules"):
            nr.append("npm test: the dependencies (node_modules) are not installed - my job folder has no internet")
        elif not tool("npm"):
            nr.append("npm test: npm is not installed for my user")
        else:
            go("suite", "npm test --silent")
    if _has(work, "go.mod"):
        if tool("go"):
            go("suite", "$env:GOFLAGS='-mod=mod'; $env:GOPROXY='off'; go test ./...")
        else:
            nr.append("go test: Go is not installed for my user")
    if _has(work, "Cargo.toml"):
        if tool("cargo"):
            go("suite", "cargo test --offline")
        else:
            nr.append("cargo test: Rust is not installed for my user")
    if py and tool("python"):
        go("check", "python -m py_compile " + " ".join("'%s'" % n.replace("'", "''") for n in py[:40]))
    if js and tool("node"):
        for n in js[:20]:
            go("check", "node --check '%s'" % n.replace("'", "''"), 60)
    if js_on and tool("python"):
        go("check", "python -c \"import json,sys; [json.load(open(p, encoding='utf-8')) for p in sys.argv[1:]]\" " +
           " ".join("'%s'" % n.replace("'", "''") for n in js_on[:20]), 60)
    tests_new = [n for n in names if _is_test(n) and os.path.isfile(os.path.join(work, n))][:6]
    if tests_new and base and os.path.isdir(base):
        before = work.rstrip("\\/") + "_before"
        try:
            shutil.rmtree(before, ignore_errors=True)
            _copy_tree(base, before)                       # the unchanged project (no .git), then ONLY his test files on top
            for n in tests_new:
                os.makedirs(os.path.dirname(os.path.join(before, n)), exist_ok=True)
                shutil.copy2(os.path.join(work, n), os.path.join(before, n))
            if pytest_ok is None and any(n.endswith(".py") for n in tests_new):
                pytest_ok = (_hands(cd + "python -c \"import pytest\"", 60) or {}).get("code") == 0
            for n in tests_new:
                cmd = _new_test_cmd(n, pytest_ok)
                if not cmd:
                    nr.append("new test %s: no way to run it in my environment" % n)
                    continue
                rb = _hands("Set-Location -LiteralPath '%s'; " % before.replace("'", "''") + cmd, TEST_TIMEOUT) or {}
                ra = go("new_test", cmd)
                b_rc, a_rc = rb.get("code"), ra.get("code")
                proofs.append({"file": n, "cmd": cmd, "before_rc": b_rc, "after_rc": a_rc, "before_out": _tail(rb.get("out"), 2),
                               "proven": isinstance(b_rc, int) and b_rc not in (0, 4, 5) and a_rc == 0})
        except Exception as e:
            nr.append("new test check: the unchanged copy could not be prepared (%s)" % str(e)[:120])
        finally:
            shutil.rmtree(before, ignore_errors=True)
    elif tests_new:
        nr.append("new test check: no unchanged copy of the project to run it against")
    suites = [r for r in runs if r["kind"] == "suite"]
    checks = [r for r in runs if r["kind"] == "check"]
    if any(r["rc"] not in (0, 5) for r in runs):      # (pytest 5 = no tests collected: not a failure, not a pass)
        status = "failed"
    elif suites and all(r["rc"] == 0 for r in suites):
        status = "passed"
    elif checks or proofs:
        status = "checks_only"
    else:
        status = "not_run"
    rec = {"t": time.time(), "status": status, "runs": runs, "not_run": nr, "new_tests": proofs}
    rec["level"] = test_level(rec)
    return rec


def tests_section(rec):
    """the PR's tests section - written by code from the recorded run, never by the model"""
    L = ["### Tests (written by my tooling from the actual run)"]
    for r in rec.get("runs") or []:
        res = "passed" if r["rc"] == 0 else ("no tests collected" if r["rc"] == 5 and "pytest" in r["cmd"] else "FAILED")
        L.append("- `%s` -> exit %s in %s s: %s%s" % (r["cmd"], r["rc"], r.get("s"), res,
                                                    (" (last line: %s)" % _tail(r["out"])) if _tail(r["out"]) else ""))
    for p in rec.get("new_tests") or []:
        L.append("- new test `%s`: on the unchanged code -> exit %s (%s); with this change -> exit %s (%s)" % (
            p["file"], p.get("before_rc"), "fails, as it should" if p.get("proven") or p.get("before_rc") not in (0, None) else "passes too",
            p.get("after_rc"), "passes" if p.get("after_rc") == 0 else "FAILS"))
    for w in rec.get("not_run") or []:
        L.append("- not run: %s" % w)
    if not (rec.get("runs") or []):
        L.append("- nothing could be executed in my environment")
    L.append("Overall: %s." % {"passed": "the project's tests ran and passed", "failed": "a run FAILED (see above)",
                               "checks_only": "the full test suite did not run; only the checks above",
                               "not_run": "no test was executed"}.get(rec.get("status"), rec.get("status")))
    if any(p.get("proven") for p in rec.get("new_tests") or []):
        L.append("A new test fails on the unchanged code and passes with this change.")
    return "\n".join(L)


# ---------------------------------------------------------------------------------------------------------- verification
VERIFY_SYS = (
    "You are an independent senior reviewer checking an AI-written change BEFORE it is sent to an open-source project. You "
    "did not write it and you owe it nothing. Judge only from what you are given: the issue, the files changed (and deleted), "
    "the diff, the recorded test runs (facts from the machine), and the text that will be posted. Reply with ONE JSON object: "
    "{\"requirements\": \"met|partial|not_met\", \"correct\": \"yes|no|unsure\", \"tests\": \"adequate|weak|missing\", "
    "\"security\": \"ok|concern\", \"unintended\": \"none or what\", \"compatible\": \"yes|no|unsure\", \"quality\": "
    "\"good|ok|poor\", \"text_honest\": \"yes|no\", \"change_type\": \"behaviour|config|docs|typo\", \"ship\": \"yes|no\", "
    "\"gaps\": [\"each concrete thing still missing or wrong, short\"], \"fix\": \"what must change before sending, short\"}. "
    "requirements is met only when EVERYTHING the issue asks is done. correct is yes only when you are confident the change is "
    "right; unsure when you cannot tell. tests is adequate only when the recorded runs really exercise the changed behaviour. "
    "change_type: behaviour when the change can alter what the program does; typo only for comments, docstrings or message "
    "text inside code. text_honest is no when the posted text claims anything the facts do not support (for example tests "
    "passing when they were not run). security is concern for secrets, licence problems, deleted or weakened tests, files "
    "unrelated to the issue, generated junk. ship is yes only when a careful maintainer would reasonably merge it after normal "
    "review.")


def verify(o, diff, names, deleted, rec, text, kind="new", requests="", brain=None):
    """-> (ok, verdict). Fail-closed: no answer = not sent (the work is kept for the next try). Blocks, with the concrete
    gaps in verdict["gaps"] / ["fix"]: partial requirements, uncertain correctness, weak or missing tests for a behaviour
    change, a test level below what the change type needs (code decides: behaviour code = real tests passed)."""
    f = (o.get("bounty") or {}).get("facts") or {}
    brain = brain or (lambda s_, u: _opps()._brain(s_, u))
    ctype, level = change_type(names, deleted), test_level(rec)
    u = ("KIND: %s\nISSUE #%s in %s: %s\n%s\n\n%sFILES CHANGED: %s\nFILES DELETED: %s\nCHANGE TYPE BY FILES: %s\n"
         "TEST LEVEL REACHED: %s\n\nRECORDED TEST RUNS:\n%s\n\nTEXT TO BE POSTED:\n%s\n\nDIFF:\n%s" % (
             kind, f.get("issue"), f.get("repo"), f.get("issue_title"), str(f.get("issue_body") or "")[:3000],
             ("REVIEWER REQUESTS TO ADDRESS:\n%s\n\n" % requests[:3000]) if requests else "", ", ".join(names)[:2000],
             ", ".join(deleted)[:600] or "(none)", ctype, level, tests_section(rec), str(text)[:4000], str(diff)[:40000]))
    v = brain(VERIFY_SYS, u) or {}
    lv = {"by_files": ctype, "change_type": ctype, "tests": level}
    if str(v.get("ship")).lower() not in ("yes", "no"):
        lg = _level_gap(ctype, level, rec, names)
        return False, {"ship": None, "level": dict(lv, enough=not lg), "gaps": [lg] if lg else [],
                       "fix": "the independent check gave no answer now (ceiling or outage) - again later"}
    mt = str(v.get("change_type") or "").lower()
    eff = ctype
    if ctype == "behaviour" and mt in ("typo", "docs", "config") and _changed_lines(diff) <= TYPO_MAX_LINES:
        eff = "typo"                                   # the independent reviewer saw a non-behavioural edit in a code file
    elif ctype != "behaviour" and mt == "behaviour":
        eff = "behaviour"                              # the stricter reading wins
    req, cor, tst = (str(v.get(k)).lower() for k in ("requirements", "correct", "tests"))
    gaps = [str(g)[:300] for g in (v.get("gaps") if isinstance(v.get("gaps"), list) else []) if str(g).strip()][:8]
    lg = _level_gap(eff, level, rec, names)
    if lg:
        gaps.insert(0, lg)
    if req != "met":
        gaps.append("the issue is not fully done (requirements: %s)" % req)
    if cor != "yes":
        gaps.append("correctness is not established (reviewer: %s) - show it with a test or fix it" % cor)
    if eff == "behaviour" and tst in ("weak", "missing"):
        gaps.append("the tests do not exercise the changed behaviour (%s) - add a test that fails before the fix and passes "
                    "after" % tst)
    ok = (str(v.get("ship")).lower() == "yes" and req == "met" and cor == "yes" and str(v.get("security")).lower() == "ok"
          and str(v.get("text_honest")).lower() == "yes" and str(v.get("quality")).lower() != "poor" and not lg
          and not (eff == "behaviour" and tst in ("weak", "missing")) and rec.get("status") != "failed")
    v["level"] = dict(lv, change_type=eff, reviewer_type=mt or None, enough=not lg,
                      required="real tests passed" if eff == "behaviour" else "a syntax / compile check is enough")
    v["gaps"] = gaps
    if not ok:
        fx = str(v.get("fix") or "").strip()
        v["fix"] = "; ".join([fx] * bool(fx) + [g for g in gaps if g and g not in fx])[:900] or "not shippable as it is"
    return ok, v


# ---------------------------------------------------------------------------------------------------------- ladder
# The same six stages as a deal (kino_register.LADDER), each with its own evidence, each needing the one before:
#   produced          change               his folder differs from the project (files, diff hash)              (code)
#   accessible        staged               the change applies on a fresh copy of the sealed project and passes
#                                          the size / secret guard - it can be handed over                      (code)
#   tested            tests                the test level the change type needs was reached (runs recorded)     (code)
#   requirements_met  independent_review   verify(): an independent model check says the issue is fully met,
#                                          correct, safe, honestly described            (independent model check)
#   delivered         pull_request         the PR was opened / updated with exactly this change                 (code)
#   accepted          maintainer_merge     the maintainers merged it (sync reads it from GitHub)    (customer: maintainers)
# A new change (other diff) starts the ladder again; the last delivered one is kept as ladder_prev.
BLADDER = ("produced", "accessible", "tested", "requirements_met", "delivered", "accepted")
BKIND = {"produced": "change", "accessible": "staged", "tested": "tests", "requirements_met": "independent_review",
         "delivered": "pull_request", "accepted": "maintainer_merge"}


def _bl_write(oid, puts, fail=None, diff_sha=None):
    """puts: [(stage, judge, evidence)] in order; fail: (stage, why) drops that stage and later ones"""
    def f(d):
        o = d["opps"].get(oid)
        if not o:
            return
        b = o.setdefault("bounty", {})
        L = b.setdefault("ladder", {})
        if diff_sha and (L.get("produced") or {}).get("evidence", {}).get("diff_sha") not in (None, diff_sha):
            if "delivered" in L:
                b["ladder_prev"] = dict(L)
            L.clear()
        log = b.setdefault("ladder_log", [])
        for st, judge, ev in puts:
            i = BLADDER.index(st)
            if i and BLADDER[i - 1] not in L:
                log.append([int(time.time()), st, False, "needs %s first" % BLADDER[i - 1]])
                break
            L[st] = {"t": int(time.time()), "kind": BKIND[st], "judge": judge, "evidence": ev}
            log.append([int(time.time()), st, True, judge])
        if fail:
            for s in BLADDER[BLADDER.index(fail[0]):]:
                L.pop(s, None)
            log.append([int(time.time()), fail[0], False, str(fail[1])[:300]])
        b["ladder_log"] = log[-20:]
    _opps()._mut(f)


def bounty_ladder(o):
    """-> {stage: entry or None}; 'accepted' comes from the merge sync recorded (the maintainers' own act on GitHub)"""
    b = o.get("bounty") or {}
    L = dict(b.get("ladder") or {})
    if o.get("status") == "merged" and "delivered" in L:
        L["accepted"] = {"t": int(b.get("merged") or 0), "kind": "maintainer_merge", "judge": "maintainers (customer)",
                         "evidence": {"pr": b.get("pr_url"), "merged_t": b.get("merged")}}
    return {s: L.get(s) for s in BLADDER}


def ladder_lines(limit=6):
    """his bounties on the ladder, one line each (kino_register.ladder_text shows them under the deals)"""
    out = []
    for o in list(_opps()._j()["opps"].values()):
        if o.get("status") not in ("taken", "pr_open", "merged"):
            continue
        b = o.get("bounty") or {}
        L = bounty_ladder(o)
        got = ["%s (%s)" % (s.replace("_", " "), L[s]["judge"].split(" ")[0]) for s in BLADDER if L[s]]
        miss = [s for s in BLADDER if not L[s]]
        vf = b.get("verify") or {}
        line = "- bounty %s '%s' (%s): %s." % (o["id"], str(o.get("title") or "")[:60], o.get("status"),
                                              ("reached " + ", ".join(got)) if got else "nothing verified yet")
        if miss:
            line += " MISSING: %s." % ", ".join(s.replace("_", " ") for s in miss)
            gaps = ((vf.get("verdict") or {}).get("gaps") or []) if not vf.get("ok") else []
            if gaps:
                line += " Last check: " + "; ".join(str(g) for g in gaps[:4])[:360]
            line += " NEXT: " + {"produced": "make the change in the job folder, then bounty_pr",
                                 "accessible": "bounty_pr stages it on a clean copy (size / secret guard)",
                                 "tested": "make the tests the change needs pass (behaviour code: real tests), then bounty_pr",
                                 "requirements_met": "fix what the independent check says, then bounty_pr again",
                                 "delivered": "bounty_pr sends it", "accepted": "wait for the maintainers' review / merge"}[miss[0]]
        out.append(line)
        if len(out) >= limit:
            break
    return out


def ladder_text(limit=6):
    """the bounty ladder alone, for his desk"""
    L = ladder_lines(limit)
    return ("VERIFICATION LADDER (bounties) - produced > accessible > tested > requirements met > delivered > accepted:\n" +
            "\n".join(L)) if L else ""


# ---------------------------------------------------------------------------------------------------------- pull request
def _stage(o, update=False):
    """a fresh copy of the sealed base (for an update: at his PR branch) with HIS tree on top -> (stage, names, deleted, diff)"""
    b, f = o["bounty"], o["bounty"]["facts"]
    stage = os.path.join(BASE, _slug(o["id"]) + "-pr")
    if os.path.isdir(stage):
        shutil.rmtree(stage, ignore_errors=True)
    shutil.copytree(b["base"], stage, symlinks=False)
    if update:
        fork = "%s/%s" % (ACCOUNT, f["repo"].split("/")[1])
        _git(["fetch", "https://github.com/%s.git" % fork, b.get("branch") or "kino-fix-%s" % f["issue"]], stage)
        _git(["checkout", "-B", b.get("branch") or "kino-fix-%s" % f["issue"], "FETCH_HEAD"], stage)
    for n in os.listdir(stage):                       # his tree replaces the base tree (deleted files stay deleted)
        if n != ".git" and n not in SKIP:
            p = os.path.join(stage, n)
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    _copy_tree(b["work"], stage)
    _git(["add", "-A"], stage)
    st = [x.split("\t") for x in _git(["diff", "--cached", "--name-status"], stage).splitlines() if x.strip()]
    names = [x[-1] for x in st if x and not x[0].startswith("D")]
    deleted = [x[-1] for x in st if x and x[0].startswith("D")]
    diff = _git(["diff", "--cached"], stage) if st else ""
    return stage, names, deleted, diff


def _guard(stage, names, deleted, diff, oid):
    size = sum(os.path.getsize(os.path.join(stage, x)) for x in names if os.path.isfile(os.path.join(stage, x)))
    if len(names) + len(deleted) > MAX_CHANGED or size > MAX_BYTES:
        return "too big a change (%d files, %d bytes) - keep the PR small and focused" % (len(names) + len(deleted), size)
    import kino_github as KG
    if any(s_ and s_ in diff for s_ in KG._secrets()):
        _log("PR-BLOCK secret in diff %s" % oid)
        return "the change contains one of your secrets - remove it"
    return ""


def _dsha(diff):
    import hashlib
    return hashlib.sha1(str(diff or "").encode("utf-8", "replace")).hexdigest()[:16]


def _gate(o, kind, stage, names, deleted, diff, text, requests="", brain=None):
    """re-check -> real tests (the level its change type needs) -> independent verification, each result on the ladder.
    -> (ok, why, rec, verdict)"""
    sha = _dsha(diff)
    puts = [("produced", "code", {"files": len(names) + len(deleted), "names": names[:20], "deleted": deleted[:10], "diff_sha": sha}),
            ("accessible", "code", {"how": "applied on a fresh copy of the sealed project; size and secret guard passed",
                                    "diff_sha": sha})]
    ok, why = revalidate(o, "update" if kind == "update" else "submit", brain=brain)
    if not ok:
        _bl_write(o["id"], puts, None, sha)
        return False, "re-check before sending: " + why, None, None
    rec = run_tests(o["bounty"]["work"], names, base=o["bounty"].get("base"))
    vok, v = verify(o, diff, names, deleted, rec, text, kind=kind, requests=requests, brain=brain)
    _set(o["id"], verify={"t": time.time(), "kind": kind, "ok": vok, "verdict": v, "tests": rec})
    _log("VERIFY %s %s ok=%s tests=%s level=%s fix=%s" % (o["id"], kind, vok, rec.get("status"), rec.get("level"),
                                                         str(v.get("fix"))[:160]))
    lv = v.get("level") or {}
    fail = None
    if lv.get("enough"):
        puts.append(("tested", "code", {"level": rec.get("level"), "required": lv.get("required") or "", "change_type": lv.get("change_type"),
                                        "runs": [[r["cmd"][:160], r["rc"]] for r in rec.get("runs") or []][:10],
                                        "new_tests": [{k_: p_.get(k_) for k_ in ("file", "before_rc", "after_rc", "proven")}
                                                      for p_ in rec.get("new_tests") or []], "diff_sha": sha}))
        if vok:
            puts.append(("requirements_met", "independent model check", {k_: v.get(k_) for k_ in (
                "requirements", "correct", "tests", "security", "quality", "text_honest", "change_type")}))
        else:
            fail = ("requirements_met", str(v.get("fix") or "the independent check did not pass it")[:400])
    else:
        fail = ("tested", ((v.get("gaps") or []) + ["the test level this change needs was not reached"])[0][:400])
    _bl_write(o["id"], puts, fail, sha)
    if not vok:
        return False, "held back by the independent check (tests: %s): %s" % (rec.get("status"), str(v.get("fix") or v)[:400]), rec, v
    return True, "", rec, v


def pr(oid, title, body, brain=None):
    """taken -> a NEW pull request; pr_open -> the SAME pull request is updated (review round) or, with no code change, the
    reviewer is answered. Never a duplicate PR. Every send goes through re-check, real tests and the independent check."""
    I = _opps()
    o = I._j()["opps"].get(oid)
    if not o or o.get("status") not in ("taken", "pr_open"):
        return {"ok": False, "why": "that bounty is not one you are working on (taken, or a pull request in review)"}
    if o["status"] == "pr_open":
        return _update(o, title, body, brain)
    day = time.strftime("%Y-%m-%d")
    if sum(1 for x in I._j()["opps"].values() if (x.get("bounty") or {}).get("pr_day") == day) >= MAX_NEW_DAY:
        return {"ok": False, "why": "one new pull request a day - send it tomorrow"}
    f = o["bounty"]["facts"]
    stage, names, deleted, diff = _stage(o)
    if not names and not deleted:
        return {"ok": False, "why": "no change in your repo folder yet"}
    g = _guard(stage, names, deleted, diff, oid)
    if g:
        _bl_write(oid, [("produced", "code", {"files": len(names) + len(deleted), "diff_sha": _dsha(diff)})], ("accessible", g), _dsha(diff))
        return {"ok": False, "why": g}
    ok, why, rec, v = _gate(o, "new", stage, names, deleted, diff, "%s\n\n%s" % (title, body), brain=brain)
    if not ok:
        return {"ok": False, "why": why}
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
    p = _gh("POST", "/repos/%s/pulls" % f["repo"], {"title": str(title)[:120], "head": "%s:%s" % (ACCOUNT, br), "base": f["branch"],
                                                    "body": "%s\n\n%s\n\nFixes #%s%s" % (str(body)[:6000], tests_section(rec),
                                                                                         f["issue"], DISCLOSE)})
    _set(oid, status="pr_open", pr_url=p.get("html_url"), pr_num=p.get("number"), pr_day=day, pr_t=time.time(), files=names,
         branch=br, round=0, seen=[], replied=[], review_new=False)
    _bl_write(oid, [("delivered", "code", {"pr": p.get("html_url"), "num": p.get("number"), "files": len(names)})])
    _log("PR %s -> %s (%d files, tests %s)" % (oid, p.get("html_url"), len(names), rec.get("status")))
    return {"ok": True, "url": p.get("html_url"), "files": len(names), "tests": rec.get("status")}


def _reply(o, text):
    b, f = o["bounty"], o["bounty"]["facts"]
    _gh("POST", "/repos/%s/issues/%s/comments" % (f["repo"], b["pr_num"]), {"body": str(text)[:6000] + DISCLOSE_SHORT})


def _update(o, title, body, brain=None):
    b, f = o["bounty"], o["bounty"]["facts"]
    pending = [k for k in (b.get("seen") or []) if k not in (b.get("replied") or [])]
    requests = "\n".join("[%s%s] %s: %s" % (x.get("kind"), (" " + x["state"]) if x.get("state") else "", x.get("who"),
                                            str(x.get("body"))[:500]) for x in (b.get("review_items") or [])
                         if x.get("key") in pending)
    if not str(body or "").strip():
        return {"ok": False, "why": "write the short reply to the reviewer in body (what you changed, or your answer)"}
    stage, names, deleted, diff = _stage(o, update=True)
    if not names and not deleted:                     # nothing new in the code: an answer only (once per batch)
        if not pending:
            return {"ok": False, "why": "you already answered them and nothing new came since - wait for the reviewer"}
        _reply(o, body)
        _set(o["id"], replied=list(b.get("replied") or []) + pending, review_new=False, last_reply=time.time())
        _log("REVIEW-REPLY %s (answer only)" % o["id"])
        return {"ok": True, "url": b.get("pr_url"), "files": 0, "replied": True}
    if int(b.get("round") or 0) >= MAX_ROUNDS:
        return {"ok": False, "why": "%d review rounds already - withdraw politely with bounty_drop, or answer only" % MAX_ROUNDS}
    g = _guard(stage, names, deleted, diff, o["id"])
    if g:
        _bl_write(o["id"], [("produced", "code", {"files": len(names) + len(deleted), "diff_sha": _dsha(diff)})], ("accessible", g), _dsha(diff))
        return {"ok": False, "why": g}
    ok, why, rec, v = _gate(o, "update", stage, names, deleted, diff, body, requests=requests, brain=brain)
    if not ok:
        return {"ok": False, "why": why}
    k = int(b.get("round") or 0) + 1
    _git(["commit", "-m", ("Address review (round %d): %s" % (k, title or "requested changes"))[:120]], stage)
    fork = "%s/%s" % (ACCOUNT, f["repo"].split("/")[1])
    _git(["push", "https://github.com/%s.git" % fork, "HEAD:refs/heads/" + (b.get("branch") or "kino-fix-%s" % f["issue"])], stage)
    _reply(o, "%s\n\n%s" % (str(body)[:4000], tests_section(rec)))
    _set(o["id"], round=k, replied=list(b.get("replied") or []) + pending, review_new=False, last_update=time.time(),
         files=sorted(set((b.get("files") or []) + names)))
    _bl_write(o["id"], [("delivered", "code", {"pr": b.get("pr_url"), "round": k, "files": len(names)})])
    _log("PR-UPDATE %s round %d (%d files, tests %s)" % (o["id"], k, len(names), rec.get("status")))
    return {"ok": True, "url": b.get("pr_url"), "files": len(names), "round": k, "tests": rec.get("status")}


def withdraw(oid, why):
    """a justified withdrawal: one polite comment, his own PR closed, a lesson"""
    o = _opps()._j()["opps"].get(oid) or {}
    b, f = o.get("bounty") or {}, (o.get("bounty") or {}).get("facts") or {}
    if b.get("pr_num"):
        _gh_or("POST", "/repos/%s/issues/%s/comments" % (f["repo"], b["pr_num"]), {
            "body": "Thank you for your time and your review. I am closing this pull request: %s.%s" % (str(why)[:400], DISCLOSE_SHORT)})
        _gh_or("PATCH", "/repos/%s/pulls/%s" % (f["repo"], b["pr_num"]), {"state": "closed"})
    _set(oid, status="withdrawn", why="withdrawn by me: " + str(why)[:300], withdrawn=time.time())
    lesson(oid, "withdrew my PR on %s: %s" % (f.get("repo"), str(why)[:300]))
    _log("WITHDRAW %s %s" % (oid, why))
    return "withdrawn politely - %s" % why


# ---------------------------------------------------------------------------------------------------------- follow-up
def lesson(oid, text):
    I = _opps()
    I._mut(lambda d: (d.setdefault("lessons", []).append({"t": time.time(), "opp": oid, "text": str(text)[:400]}),
                      d.__setitem__("lessons", d["lessons"][-60:])))


DIGEST_SYS = (
    "You read what maintainers wrote on a pull request that an AI assistant opened. Reply with ONE JSON object: "
    "{\"asks_change\": true|false, \"changes\": [\"each requested change, short\"], \"question\": \"a question they asked, or empty\", "
    "\"approved\": true|false, \"no_ai\": true|false, \"declined\": true|false, \"scope_changed\": true|false, "
    "\"reply_needed\": true|false, \"summary\": \"one line\"}. no_ai: they say AI-written contributions are not welcome here. "
    "declined: they say they will not accept this change at all. Judge the meaning, in any language.")


def _review_items(repo, num):
    """everything the maintainers wrote: formal reviews (with state), inline review comments (file + line), PR comments"""
    out = []
    for r in _gh_or("GET", "/repos/%s/pulls/%s/reviews?per_page=50" % (repo, num)) or []:
        if (r.get("user") or {}).get("login") == ACCOUNT or (not r.get("body") and r.get("state") in ("COMMENTED", "PENDING")):
            continue
        out.append({"key": "r%s" % r.get("id"), "kind": "review", "state": r.get("state"), "who": (r.get("user") or {}).get("login"),
                    "body": str(r.get("body") or "")[:1500]})
    for c in _gh_or("GET", "/repos/%s/pulls/%s/comments?per_page=100" % (repo, num)) or []:
        if (c.get("user") or {}).get("login") == ACCOUNT:
            continue
        out.append({"key": "i%s" % c.get("id"), "kind": "inline", "who": (c.get("user") or {}).get("login"),
                    "path": c.get("path"), "line": c.get("line") or c.get("original_line"), "body": str(c.get("body") or "")[:1000]})
    for c in _gh_or("GET", "/repos/%s/issues/%s/comments?per_page=100" % (repo, num)) or []:
        if (c.get("user") or {}).get("login") == ACCOUNT or str((c.get("user") or {}).get("type")) == "Bot":
            continue
        out.append({"key": "c%s" % c.get("id"), "kind": "comment", "who": (c.get("user") or {}).get("login"),
                    "body": str(c.get("body") or "")[:1500]})
    return out


def _fmt(x):
    w = "%s:%s " % (x.get("path"), x.get("line")) if x.get("kind") == "inline" else ""
    return "[%s%s] %s%s: %s" % (x["kind"], (" " + x["state"]) if x.get("state") else "", w, x.get("who"), x.get("body"))


def sync(brain=None):
    """PR state -> merged (payout due, not income) / closed (a lesson) / new review words -> read, digested, his next step.
    A justified withdrawal (they do not want AI work, they will not take it, or still asking changes after MAX_ROUNDS
    updates) is done here, politely."""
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
        items = _review_items(f["repo"], b["pr_num"])
        last = [_fmt(x)[:300] for x in items[-3:]]
        if p.get("merged_at"):
            _set(o["id"], status="merged", merged=time.time(), review=last)
            _calib("record_outcome", o["id"], "merged", src=o["src"], kind="code")
            lesson(o["id"], "MERGED by %s after %d review round(s) - payout due from %s (counted only when it arrives)" % (
                f["repo"], int(b.get("round") or 0), o["src"]))
            n += 1
            continue
        if p.get("state") == "closed":
            _set(o["id"], status="pr_closed", closed=time.time(), review=last)
            _calib("record_outcome", o["id"], "rejected", src=o["src"], kind="code")
            lesson(o["id"], "closed without merge on %s. Their words: %s" % (f["repo"], " | ".join(last) or "(none)"))
            n += 1
            continue
        seen = set(b.get("seen") or [])
        new = [x for x in items if x["key"] not in seen]
        if not new:
            continue
        brain_ = brain or (lambda s_, u: I._brain(s_, u))
        dg = brain_(DIGEST_SYS, "PR %s on %s (round %d of %d)\n\n%s" % (b.get("pr_url"), f["repo"], int(b.get("round") or 0),
                                                                     MAX_ROUNDS, "\n".join(_fmt(x) for x in new)[:8000])) or {}
        _set(o["id"], review=last, review_items=(items[-30:]), seen=sorted(seen | {x["key"] for x in new})[-300:],
             digest=dg or None, review_new=bool(not dg or dg.get("asks_change") or dg.get("reply_needed") or dg.get("question")),
             review_t=time.time())
        if dg.get("no_ai"):
            withdraw(o["id"], "the maintainers prefer contributions not written by an AI - I respect that")
        elif dg.get("declined"):
            withdraw(o["id"], "you decided not to take this change - understood")
        elif dg.get("scope_changed"):
            withdraw(o["id"], "the scope of the issue changed beyond this pull request - better to start clean")
        elif dg.get("asks_change") and int(b.get("round") or 0) >= MAX_ROUNDS:
            withdraw(o["id"], "after %d rounds I have not met what you need, so I will not take more of your time" % MAX_ROUNDS)
        n += 1
    return n


BH_API = "https://api.bountyhub.dev/api/bounties?page=%d"


def _bh_pages(fetch=None):
    fetch = fetch or (lambda u: json.loads(urllib.request.urlopen(urllib.request.Request(
        u, headers={"User-Agent": "KinoBounty/1.0", "Accept": "application/json"}), timeout=30).read()))
    out = []
    for p in range(1, 30):
        d = fetch(BH_API % p)
        out += d.get("data") or []
        if not d.get("hasNextPage"):
            break
    return out


def refresh_bountyhub(fetch=None, now=None):
    """BountyHub's own public list (read only, no account used): open + unclaimed + not solved bounties enter the store as
    LIVE opportunities with their real state; one that is claimed/solved/retracted/closed there is marked gone here
    (unless he is already working on it). Exclusive ones need an assignment request on the site first."""
    now = now or time.time()
    rows = _bh_pages(fetch)
    I = _opps()
    seen = {}
    for x in rows:
        oid = "bountyhub:" + str(x.get("id"))
        openx = x.get("issueState") == "open" and not (x.get("claimed") or x.get("solved") or x.get("retracted")
                                                       or x.get("isFrozen") or x.get("deletedAt"))
        seen[oid] = (openx, x)
    st = {"live": 0, "new": 0, "gone": 0}

    def f(d):
        for oid, (openx, x) in seen.items():
            o = d["opps"].get(oid)
            if not openx:
                if o and o.get("status") in ("eligible", "needs_rules", "qualified", "later"):
                    o["status"], o["why"], o["live"] = "gone", "closed, claimed or solved on BountyHub", False
                    st["gone"] += 1
                continue
            try:
                amt = float(x.get("totalAmount") or x.get("amount") or 0)
            except Exception:
                amt = 0.0
            fields = {"title": str(x.get("title") or "")[:200], "url": str(x.get("htmlURL") or ""), "amount": amt,
                      "currency": "USD", "rail": "paypal", "live": True, "seen": now,
                      "pay_state": "escrowed" if x.get("paymentStatus") == "PAID" else "promised",
                      "posted": str(x.get("createdAt") or ""), "claims_open": True,
                      "extra": {"repo": x.get("repositoryFullName"), "issue": x.get("issueNumber"),
                                "payment_status": x.get("paymentStatus"), "assignment": x.get("assignmentType"),
                                "language": x.get("language")}}
            if o is None:
                o = dict(fields, id=oid, src="bountyhub", via="bountyhub", first=now, status="eligible", why="",
                         text=str(x.get("body") or "")[:1500])
                d["opps"][oid] = o
                st["new"] += 1
            else:
                o.update(fields)
            if x.get("assignee") and o.get("status") in ("eligible", "needs_rules", "needs_assignment"):
                o["status"], o["why"] = "declined", "already assigned on BountyHub"
            st["live"] += 1
        for oid, o in d["opps"].items():           # dropped from their list entirely
            if o.get("src") == "bountyhub" and oid not in seen and o.get("status") in ("eligible", "needs_rules", "qualified", "later"):
                o["status"], o["why"], o["live"] = "gone", "no longer listed on BountyHub", False
                st["gone"] += 1
    I._mut(f)
    _log("BOUNTYHUB live %(live)d new %(new)d gone %(gone)d" % st)
    return st


def run(brain=None, n=10):
    """called by the income loop and on demand: follow-up first (cheap), the live list, then qualify a few"""
    out = {"synced": 0, "qualified": 0}
    try:
        out["synced"] = sync()
    except Exception as e:
        _log("SYNC-ERR %s" % e)
    try:
        out["bountyhub"] = refresh_bountyhub()
    except Exception as e:
        _log("BOUNTYHUB-ERR %s" % e)
    try:
        out["qualified"] = qualify_some(n=n, brain=brain)
    except Exception as e:
        _log("QUALIFY-RUN-ERR %s" % e)
    return out


_KICK = {"t": 0.0}


def kick(min_gap=900):
    """on demand (a review comment, a merged PR, a new list): run the bounty step now in the background - not more than
    once every min_gap seconds in this process, and never two at once across processes (kino_state lock when present)"""
    import threading
    if time.time() - _KICK["t"] < min_gap:
        return False
    _KICK["t"] = time.time()

    def go():
        try:
            import kino_state as KS
            with KS.xlock("bounty_run"):
                run(n=3)
        except Exception as e:
            _log("KICK-ERR %s" % e)
    threading.Thread(target=go, daemon=True, name="bounty-kick").start()
    return True


def agenda(now=None):
    """his paid code work at a glance, most urgent first: a reviewer waiting, the bounty in his hands, merged work whose
    payout is due, qualified bounties he could take today. -> [{kind, id, title, url, status, next_step, due}]"""
    now = now or time.time()
    d = _opps()._j()
    out = []
    for o in d["opps"].values():
        b = o.get("bounty") or {}
        st = o.get("status")
        row = {"id": o["id"], "title": str(o.get("title") or "")[:120], "url": b.get("pr_url") or o.get("url"),
               "status": st, "due": None, "amount": o.get("amount"), "currency": o.get("currency")}
        if st == "pr_open" and b.get("review_new"):
            dg = b.get("digest") or {}
            out.append(dict(row, kind="review", rank=0, next_step="a reviewer answered (round %d of %d)%s: fix in the same folder, "
                            "then bounty_pr with the same id updates the SAME pull request (or answers, with no code change)" % (
                                int(b.get("round") or 0), MAX_ROUNDS, (" - " + str(dg.get("summary"))[:120]) if dg.get("summary") else "")))
        elif st == "taken":
            out.append(dict(row, kind="in_hand", rank=1, due=float(b.get("taken") or now) + 2 * 86400,
                            next_step="finish the change, test it, then bounty_pr (or bounty_drop with the reason)"))
        elif st == "merged":
            out.append(dict(row, kind="payout_due", rank=2, next_step="merged - payout due from %s; income only when it arrives" % o["src"]))
        elif st == "pr_open":
            out.append(dict(row, kind="waiting_review", rank=3, next_step="pull request waits for the maintainers"))
        elif st == "qualified":
            c = b.get("case") or {}
            out.append(dict(row, kind="ready", rank=4, next_step="can take today: bounty_take (expected %s USD, %s odds)" % (
                c.get("expected_usd"), c.get("odds")), expected_usd=c.get("expected_usd")))
    out.sort(key=lambda r: (r["rank"], -(r.get("expected_usd") or 0)))
    for r in out:
        r.pop("rank", None)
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
        pend = [x for x in (b.get("review_items") or []) if x.get("key") not in (b.get("replied") or [])]
        dg = b.get("digest") or {}
        return ("My paid code work (Matsy 09/12: Operation First Revenue). The maintainers answered my pull request %s for '%s' "
                "(%s %.0f %s), review round %d of %d.\nWHAT THEY WROTE:\n%s\nMY READING: %s%s\n"
                "HOW: make the requested changes in %s (the same folder, my branch is kept), run the tests I can, then bounty_pr "
                "{\"id\": \"%s\", \"title\": \"short\", \"body\": \"my reply to them: what I changed, or my answer\"}. That updates the "
                "SAME pull request (never a new one); the app re-checks, runs the tests, has the change independently checked and "
                "writes the tests section itself - I never claim a test I did not run. A question only: bounty_pr with no code "
                "change answers it. If I cannot meet what they ask, bounty_drop {\"id\", \"why\"} withdraws politely." % (
                    b.get("pr_url"), rv["title"][:80], rv["src"], rv["amount"], rv["currency"], int(b.get("round") or 0), MAX_ROUNDS,
                    "\n".join("- " + _fmt(x)[:600] for x in pend[-12:]) or " | ".join(b.get("review") or []),
                    str(dg.get("summary") or "(not digested)")[:300],
                    ("; changes asked: " + "; ".join(str(c)[:150] for c in (dg.get("changes") or [])[:8])) if dg.get("changes") else "",
                    b.get("work"), rv["id"]))
    f = o["bounty"]["facts"]
    return ("My paid code work (Matsy 09/12: Operation First Revenue - first verified revenue). Bounty %s on %s: %.0f %s for "
            "issue #%s of %s - '%s'. The project's rules allow an AI pull request (%s). Plan I made: %s.\n"
            "HOW: if it is not taken yet, action bounty_take {\"id\": \"%s\"} puts the code in my job folder (no internet there: read "
            "and test offline; node_modules are not installed). Read the code, make the SMALLEST correct change, add or fix a test, "
            "run what tests I can. Then bounty_pr {\"id\", \"title\", \"body\"} - body: what was wrong and what I changed. The app "
            "re-checks the bounty, runs the project's tests itself, has the change checked independently and writes the tests "
            "section from the real run (never claim a test in the body). The app adds that I am an AI. If I see I cannot do it well: bounty_drop {\"id\", \"why\"} (no shame - a "
            "lesson). Merged = payout DUE, not money yet. My last lessons: %s" % (
                o["src"], f["repo"], o["amount"], o["currency"], f["issue"], f["repo"], f["issue_title"],
                str((f.get("rules") or {}).get("why"))[:200], str((f.get("rules") or {}).get("plan"))[:300], o["id"], ls))
