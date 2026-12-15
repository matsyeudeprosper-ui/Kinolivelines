"""kino_sight.py (2026-12-15, owner: "make sure Kino understands the system the way you do - I can slowly move from this Claude
session to mainly using Kino from the chat ... who knows what else he is missing").

STEP 1 of 3 (seeing). Read-only eyes on his own system, for the owner's chat only (#systeme) and his desk when it works for
the owner. Nothing here changes anything, calls a model or the network. It is the TRUSTED side (PROTECTED in kino_evolve):
it reads what his own hands (Windows user kino) cannot reach - C:\\Projects.

  status          brains (which works, which is down and why, when a limit resets), pause switches, workers, last errors
  changes         what changed in him lately: deploys (why, what was expected), commits, his lab, Claude's interventions
  map             what each of his modules does (first line of its docstring)
  code <f>[:a-b]  read a source file (or one function: "code kino_mail.py send"), secrets masked
  find <text>     literal search in his source (file:line)
  log <name> [t]  the end of one of his logs, optionally only lines holding a literal text

Never: secrets (C:\\ProgramData\\kino_secret, keys masked in anything shown), member stores (*.json), chat memories.
Commands are a fixed syntax (like #domaine titulaire), not meaning read from words.
"""
import json, os, re, subprocess, time

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(HERE)
REPO = os.path.dirname(LIVE)
MAX = 6000
SRC_DIRS = (HERE, LIVE, os.path.join(LIVE, "review"), os.path.join(LIVE, "review", "sched_tests"), REPO)
SRC_EXT = (".py", ".md", ".ps1", ".js", ".mjs", ".sh")
LOG_DIRS = (HERE, LIVE, os.path.join(HERE, "workers"))
_SECRET_RE = re.compile(r"(?i)(sk-[a-z0-9_-]{16,}|ghp_[a-z0-9]{20,}|gho_[a-z0-9]{20,}|xox[abp]-[a-z0-9-]{10,}|AKIA[0-9A-Z]{16}|"
                        r"(?:api[_-]?key|token|secret|password|passwd|x-api-key)\s*[=:]\s*['\"]?[^'\"\s,}]{8,}['\"]?)")
_SKIP_DIR = ("__pycache__", ".git", "node_modules", "chat_memory", "kino_secret")


def _mask(t):
    return _SECRET_RE.sub("[hidden]", str(t or ""))


def _ago(t):
    s = max(0, int(time.time() - float(t or 0)))
    return "%ds" % s if s < 90 else "%dmin" % (s // 60) if s < 5400 else "%dh" % (s // 3600) if s < 172800 else "%dd" % (s // 86400)


def _utc(t):
    return time.strftime("%m-%d %H:%M UTC", time.gmtime(float(t or 0)))


def _tail_lines(path, n=40, has="", max_bytes=400000):
    try:
        with open(path, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - max_bytes))
            raw = fh.read().decode("utf-8", "replace")
    except Exception:
        return []
    L = raw.splitlines()[1:] if size > max_bytes else raw.splitlines()
    if has:
        L = [l for l in L if has.lower() in l.lower()]
    return L[-n:]


def _jsonl_tail(path, since):
    out = []
    for l in _tail_lines(path, 100000, max_bytes=30_000_000):
        try:
            d = json.loads(l)
        except Exception:
            continue
        if float(d.get("t") or 0) >= since:
            out.append(d)
    return out


# ------------------------------------------------------------------ status
def _family(d):
    m = str(d.get("m") or "")
    if m.startswith("free"):
        return "free models (FreeLLMAPI)"
    if m.startswith("openai"):
        return "OpenAI API"
    if m == "codex":
        return "Codex"
    if m == "ollama":
        return "Ollama"
    if d.get("api"):
        return "Claude API"
    return "Claude plan"


def brains(hours=3):
    now = time.time()
    rows = _jsonl_tail(os.path.join(HERE, "brain_costs.jsonl"), now - hours * 3600)
    fam = {}
    for d in rows:
        if d.get("skip"):
            continue
        f = fam.setdefault(_family(d), {"ok": 0, "fail": 0, "last_ok": 0, "last_err": "", "last_err_t": 0})
        if d.get("err"):
            f["fail"] += 1
            if float(d["t"]) >= f["last_err_t"]:
                f["last_err"], f["last_err_t"] = str(d["err"])[:140], float(d["t"])
        else:
            f["ok"] += 1
            f["last_ok"] = max(f["last_ok"], float(d["t"]))
    L = ["YOUR BRAINS (last %dh, every model call):" % hours]
    for k in ("Claude plan", "Claude API", "Codex", "OpenAI API", "Ollama", "free models (FreeLLMAPI)"):
        f = fam.get(k)
        if not f:
            L.append("  %s: not used" % k)
            continue
        works = f["last_ok"] and f["last_ok"] >= f["last_err_t"]
        L.append("  %s: %s - %d ok, %d failed%s%s" % (
            k, "WORKS" if works else "DOWN", f["ok"], f["fail"],
            (", last ok %s ago" % _ago(f["last_ok"])) if f["last_ok"] else "",
            "" if works or not f["last_err"] else ", why: " + _mask(f["last_err"])))
    hd = _tail_lines(os.path.join(HERE, "brain_hard_down.log"), 6)
    if hd:
        L.append("  backups marked down (brain_hard_down.log, newest last): " + " | ".join(_mask(l)[:150] for l in hd[-4:]))
    try:                                       # what the plan spent per source (the shared Claude plan), last 24 h
        by = {}
        for d in _jsonl_tail(os.path.join(HERE, "brain_costs.jsonl"), now - 86400):
            if _family(d) == "Claude plan" and not d.get("err"):
                by[d.get("src") or "?"] = by.get(d.get("src") or "?", 0) + float(d.get("usd") or 0)
        tot = sum(by.values())
        if tot:
            L.append("  Claude plan use 24h (usd-equivalent, not cash) %.0f: %s" % (tot, ", ".join(
                "%s %d%%" % (k, 100 * v / tot) for k, v in sorted(by.items(), key=lambda x: -x[1])[:5])))
    except Exception:
        pass
    return "\n".join(L)


def flags():
    L = []
    for d in (HERE, LIVE, REPO):
        try:
            for f in sorted(os.listdir(d)):
                if f.endswith(".flag"):
                    L.append("%s (since %s)" % (f[:-5], _utc(os.path.getmtime(os.path.join(d, f)))))
        except Exception:
            pass
    return "SWITCHES ON (pause flags - only Matsy lifts them): " + (", ".join(L) or "none")


def workers():
    L = []
    wd = os.path.join(HERE, "workers")
    for lane in ("cognition", "operations", "trading"):
        try:
            h = json.load(open(os.path.join(wd, lane + ".health.json"), encoding="utf-8"))
            L.append("%s up %s, beat %s ago, errors %s%s" % (lane, _ago(time.time() - float(h.get("up") or 0)),
                     _ago(h.get("t")), h.get("errors"), (" (last: %s)" % _mask(h["last_error"])[:100]) if h.get("last_error") else ""))
        except Exception:
            L.append("%s: no health file" % lane)
    try:
        a = json.load(open(os.path.join(wd, "app_state.json"), encoding="utf-8"))
        L.append("app pid %s, state written %s ago" % (a.get("pid"), _ago(a.get("t"))))
    except Exception:
        pass
    return "PROCESSES: " + "; ".join(L)


def errors(n=6):
    L = []
    for name in ("owl_app_errors.log", "chat_errors.log"):
        for d in (LIVE, HERE):
            p = os.path.join(d, name)
            if os.path.exists(p):
                t = _tail_lines(p, n)
                if t:
                    L.append("%s (changed %s ago):\n  %s" % (name, _ago(os.path.getmtime(p)), "\n  ".join(_mask(x)[:220] for x in t)))
                break
    return "RECENT ERRORS:\n" + ("\n".join(L) or "none")


def status():
    return "\n\n".join([brains(), flags(), workers(), errors()])[:MAX]


# ------------------------------------------------------------------ changes
def changes(days=7):
    since = time.time() - days * 86400
    L = ["WHAT CHANGED IN YOU (last %d days, newest first)." % days]
    dep = _jsonl_tail(os.path.join(HERE, "kino_deploys.jsonl"), since)
    if dep:
        L.append("DEPLOYS (a change put live, with why and what was expected):")
        for d in reversed(dep[-10:]):
            L.append("  %s %s - %s | why: %s | expected: %s%s" % (
                _utc(d.get("t")), d.get("commit", "")[:8], str(d.get("capability") or d.get("what") or "")[:160],
                str(d.get("reason") or "")[:120], str(d.get("expected") or "")[:120],
                (" | measured: %s" % str(d["measured"])[:100]) if d.get("measured") else ""))
    iv = _jsonl_tail(os.path.join(HERE, "kino_interventions.jsonl"), since)
    if iv:
        L.append("INTERVENTIONS (someone else did or gave you something):")
        for d in reversed(iv[-8:]):
            L.append("  %s %s: %s (why: %s)" % (_utc(d.get("t")), d.get("who"), str(d.get("what"))[:150], str(d.get("why"))[:100]))
    try:
        r = subprocess.run(["git", "log", "--since=%d days ago" % days, "-n", "25", "--date=format-local:%m-%d %H:%M",
                            "--pretty=format:%h %ad %s", "--", "live"], cwd=REPO, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=20, env=dict(os.environ, TZ="UTC"))
        if r.stdout.strip():
            L.append("COMMITS (code history, git):\n  " + "\n  ".join(_mask(x)[:170] for x in r.stdout.splitlines()))
    except Exception as e:
        L.append("git log failed: %s" % str(e)[:80])
    try:
        E = json.load(open(os.path.join(HERE, "kino_evolve.json"), encoding="utf-8")).get("exps") or []
        E = [x for x in E if float(x.get("t") or 0) >= since]
        if E:
            L.append("YOUR LAB:\n  " + "\n  ".join("%s %s %s - %s" % (_utc(x.get("t")), x.get("id"), x.get("status"),
                                                   str(x.get("hypothesis") or x.get("title") or "")[:120]) for x in E[-6:]))
    except Exception:
        pass
    return "\n".join(L)[:MAX]


# ------------------------------------------------------------------ code
def _src_files():
    out = []
    for d in SRC_DIRS:
        try:
            for f in sorted(os.listdir(d)):
                p = os.path.join(d, f)
                if os.path.isfile(p) and f.endswith(SRC_EXT):
                    out.append(p)
        except Exception:
            pass
    return out


def _resolve(name):
    name = str(name or "").strip().strip("\"'").replace("/", os.sep).replace("\\\\", "\\")
    base = os.path.basename(name)
    for p in _src_files():
        if os.path.basename(p).lower() == base.lower() and (os.sep not in name or p.lower().endswith(name.lower())):
            return p
    return None


def map_():
    L = ["YOUR MODULES (robots/ - one line each; 'code <file>' to read one):"]
    for p in _src_files():
        if os.path.dirname(p) != HERE or not p.endswith(".py"):
            continue
        try:
            head = open(p, encoding="utf-8", errors="replace").read(1500)
        except Exception:
            continue
        m = re.search(r'"""(.*?)(?:"""|\n\n)', head, re.S)
        first = " ".join((m.group(1) if m else "").split())[:110]
        L.append("  %s - %s" % (os.path.basename(p), first or "(no docstring)"))
    return "\n".join(L)[:MAX * 2]


def code(spec):
    s = str(spec or "").strip()
    if not s:
        return "which file? e.g. code kino_mail.py:100-180, or code kino_mail.py send (one function)"
    rng = re.match(r"^(.+?):(\d+)(?:-(\d+))?$", s)
    func = ""
    one = False
    if rng:
        name, a, b = rng.group(1), int(rng.group(2)), int(rng.group(3) or int(rng.group(2)) + 120)
        one = rng.group(3) is None
    else:
        parts = s.split()
        name, func = parts[0], (parts[1] if len(parts) > 1 else "")
        a, b = 1, 160
    p = _resolve(name)
    if not p:
        return "no source file %s (only .py/.md/.ps1/.js of the live code; 'map' lists the modules)" % name
    L = open(p, encoding="utf-8", errors="replace").read().splitlines()
    if func:
        i = next((k for k, l in enumerate(L) if re.match(r"^\s*(?:async\s+)?(?:def|class)\s+%s\b" % re.escape(func), l)), None)
        if i is None:
            hits = [k + 1 for k, l in enumerate(L) if func in l][:8]
            return "%s has no def/class %s; the text appears on lines %s" % (os.path.basename(p), func, hits or "none")
        ind = len(L[i]) - len(L[i].lstrip())
        j = i + 1
        while j < len(L) and (not L[j].strip() or len(L[j]) - len(L[j].lstrip()) > ind or L[j].lstrip().startswith(("#", ")"))):
            j += 1
        a, b = i + 1, j
    if one and 1 <= a <= len(L):
        # 2026-12-15 (he read ONE line of a pause block - "skips any desk job unless owner" - and missed the exceptions
        # right under it): one line asked -> the whole function (or block) around it, so the rule is read with its exceptions
        ind = len(L[a - 1]) - len(L[a - 1].lstrip())
        i = next((k for k in range(a - 1, -1, -1) if re.match(r"^\s*(?:async\s+)?(?:def|class)\s", L[k])
                  and len(L[k]) - len(L[k].lstrip()) < max(ind, 1)), None)
        if i is not None:
            fi = len(L[i]) - len(L[i].lstrip())
            j = i + 1
            while j < len(L) and (not L[j].strip() or len(L[j]) - len(L[j].lstrip()) > fi or L[j].lstrip().startswith(("#", ")"))):
                j += 1
            if j - i <= 220:
                a, b = i + 1, j
            else:
                a, b = max(i + 1, a - 60), min(j, a + 100)
    a, b = max(1, a), min(len(L), b)
    body = "\n".join("%d: %s" % (k, L[k - 1]) for k in range(a, b + 1))
    rel = os.path.relpath(p, REPO)
    out = "%s lines %d-%d of %d (changed %s ago):\n%s" % (rel, a, b, len(L), _ago(os.path.getmtime(p)), _mask(body))
    return out[:MAX] + ("\n[cut - ask a narrower range]" if len(out) > MAX else "")


def find(text, limit=30):
    t = str(text or "").strip()
    if len(t) < 3:
        return "give at least 3 characters to find"
    hits, low = [], t.lower()
    t0 = time.time()
    for p in _src_files():
        if time.time() - t0 > 8:
            hits.append("(stopped after 8 s)")
            break
        try:
            for k, l in enumerate(open(p, encoding="utf-8", errors="replace"), 1):
                if low in l.lower():
                    hits.append("%s:%d: %s" % (os.path.relpath(p, REPO), k, _mask(l.strip())[:160]))
                    if len(hits) >= limit:
                        break
        except Exception:
            continue
        if len(hits) >= limit:
            hits.append("(first %d hits)" % limit)
            break
    return ("FOUND «%s»:\n" % t + "\n".join(hits)) if hits else "«%s» is nowhere in the source" % t


# ------------------------------------------------------------------ logs
def _log_path(name):
    n = os.path.basename(str(name or "").strip())
    if not n:
        return None
    if not n.endswith((".log", ".out.log")):
        n += ".log"
    for d in LOG_DIRS:
        p = os.path.join(d, n)
        if os.path.isfile(p):
            return p
    return None


def logs(spec):
    parts = str(spec or "").strip().split(None, 1)
    if not parts:
        L = []
        for d in LOG_DIRS:
            try:
                L += [(os.path.getmtime(os.path.join(d, f)), f) for f in os.listdir(d) if f.endswith(".log")]
            except Exception:
                pass
        L.sort(reverse=True)
        return "YOUR LOGS, most recently written first: " + ", ".join("%s (%s ago)" % (f, _ago(t)) for t, f in L[:40])
    p = _log_path(parts[0])
    if not p:
        return "no log %s ('log' alone lists them)" % parts[0]
    has = parts[1] if len(parts) > 1 else ""
    t = _tail_lines(p, 40, has)
    return ("%s (last write %s ago)%s:\n" % (os.path.basename(p), _ago(os.path.getmtime(p)), (" lines with «%s»" % has) if has else "")
            + ("\n".join(_mask(x)[:300] for x in t) or "(nothing)"))[:MAX]


# ------------------------------------------------------------------ one entry
def job(spec):
    """2026-12-15: what REALLY happened to one job - its record and every log line that names it, newest last. A diagnosis
    comes from this evidence, never from one line of code."""
    mid = str(spec or "").strip().split()[0] if str(spec or "").strip() else ""
    out = []
    try:
        import kino_missions as _KMj
        m = _KMj.get(mid) if mid else None
    except Exception:
        _KMj, m = None, None
    if not m and _KMj is not None:
        # 2026-12-15 (he could not close a duplicate: "the records only gave me titles"): no id, or a person -> the list of
        # jobs WITH their ids. A person = their account id or the name on their account (an identifier, not a meaning)
        return _mask(_job_list(_KMj, str(spec or "").strip()))[:MAX]
    if m:
        out.append("job %s: status %s, opened %s, next look %s%s" % (
            mid, m.get("status"), _utc(m.get("t")), _utc(m.get("next_t")),
            (", stage: " + str(m.get("stage"))[:160]) if m.get("stage") else ""))
        out.append("asked: " + str(m.get("what") or "")[:300])
        for h in (m.get("hist") or m.get("log") or [])[-8:]:
            out.append("  " + str(h)[:220])
    else:
        out.append("no job record %s (closed long ago or a wrong id)" % mid)
    for name in ("kino_work.log", "kino_missions.log", "kino_one.log", "kino_authority_audit.jsonl", "kino_lifecycle.log"):
        p = os.path.join(HERE, name)
        if os.path.exists(p):
            L = [ln for ln in _tail_lines(p, 4000, has=mid, max_bytes=6000000) if not ln.lstrip().startswith("{")][-8:]
            if L:
                out.append("-- %s:" % name)
                out += ["  " + ln[:300] for ln in L]
    return _mask("\n".join(out))[:MAX]


def _job_list(KM, who=""):
    try:
        d = json.load(open(os.path.join(HERE, "kino_missions.json"), encoding="utf-8"))
        ms = list(d.get("missions") or [])
    except Exception as e:
        return "the jobs could not be read (%s)" % str(e)[:120]
    names = {}
    try:
        for u in json.load(open(os.path.join(os.path.dirname(HERE), "owl_nest_users.json"), encoding="utf-8")):
            names[str(u.get("id"))] = str(u.get("name") or "")
    except Exception:
        pass
    w = who.lower()
    if w:
        ms = [m for m in ms if w in str(m.get("uid") or "").lower() or w in names.get(str(m.get("uid")), "").lower()]
        if not ms:
            return "no job for '%s' (try their account id, or 'job' alone for all open jobs)" % who
    else:
        ms = [m for m in ms if m.get("status") not in ("done", "cancelled", "stuck")]
    ms.sort(key=lambda m: float(m.get("t") or 0))
    L = ["%s jobs%s (id | person | status | opened | what) - 'job <id>' for one in full:" % (
        len(ms), (" of " + who) if w else " open")]
    for m in ms[-40:]:
        u = str(m.get("uid") or "")
        L.append("%s | %s | %s | %s | %s" % (m.get("id"), names.get(u) or u, m.get("status"), _utc(m.get("t")),
                                             str(m.get("title") or m.get("what") or "")[:110]))
    return "\n".join(L)


HOW_TO_CHECK = ("HOW TO CHECK (before you conclude anything): 1) start from what HAPPENED - 'job <id>' or 'log <name> <id>' - "
                "the refusal or wait written there is the real cause; 2) then read the code that wrote it: 'find <its words>', "
                "then 'code <file>:<line>' (shows the whole function - read the exceptions under a rule, not just its first "
                "line); 3) check it against a second fact (another log line, the person's chat) before you say it; "
                "4) say what you saw and where, and what you did not check.")
def asks(spec=""):
    """12-15 (watch: the owner asked about a held email; Kino could not read it and told him both were still held - one had
    gone out 17 min earlier): what he asked the owner to approve, with its state and its full text. "asks" = the last ones;
    "asks <text>" = those whose words contain it (an id, an address, a business name)"""
    import kino_hands as KH
    R = KH.requests()
    spec = str(spec or "").strip().lower()
    if spec:
        R = [r for r in R if spec in json.dumps(r, ensure_ascii=False).lower()]
    R = R[-12:] if not spec else R[-6:]
    if not R:
        return "no request matches %r" % spec if spec else "no request yet"
    out = []
    for r in reversed(R):
        st = str(r.get("status") or "?")
        if r.get("result"):
            st += " -> " + str(r["result"])
        when = [("asked " + _ago(float(r["t"]))) if r.get("t") else ""]
        if r.get("decided_t"):
            when.append("decided %s by %s" % (_ago(float(r["decided_t"])), r.get("by") or "?"))
        if r.get("done_t"):
            when.append("done " + _ago(float(r["done_t"])))
        cmd = r.get("command") or ""
        try:
            c = json.loads(cmd) if isinstance(cmd, str) and cmd.strip().startswith("{") else cmd
            if isinstance(c, dict):
                cmd = "\n".join("  %s: %s" % (k, v) for k, v in c.items())
        except Exception:
            pass
        out.append("%s | %s | %s | %s\n%s" % (r.get("id"), r.get("kind"), st, ", ".join(w for w in when if w),
                                              _mask(str(r.get("what") or "")[:200]) + ("\n" + _mask(str(cmd)[:3000]) if spec else "")))
    return "\n\n".join(out) + ("" if spec else "\n\n(asks <id or words> = the full text)")


HELP = ("#systeme alone = your state now. Then: changes | map | code <file>[:line|from-to] or code <file> <function> | "
        "find <text> | log [name [text]] | job (open jobs with ids) | job <person> | job <id> | asks (what you asked Matsy to approve: held / sent / refused) | asks <id or words> | brains. " + HOW_TO_CHECK)
_CMDS = {"status": status, "etat": status, "état": status, "changes": changes, "changements": changes, "deploys": changes,
         "map": map_, "carte": map_, "code": code, "lire": code, "read": code, "find": find, "cherche": find, "search": find,
         "log": logs, "logs": logs, "job": job, "mission": job, "travail": job, "journal": logs, "asks": asks, "demandes": asks, "approvals": asks, "brains": brains, "cerveaux": brains, "cerveau": brains, "help": None, "aide": None}


def look(q):
    """the #systeme command -> text (never raises)"""
    q = str(q or "").strip()
    try:
        if not q:
            return status() + "\n\n(" + HELP + ")"
        head, _, rest = q.partition(" ")
        fn = _CMDS.get(head.lower(), "?")
        if fn is None:
            return HELP
        if fn == "?":
            return find(q) + "\n\n(" + HELP + ")"
        if fn in (status, changes, map_, brains):
            return fn()
        return fn(rest)
    except Exception as e:
        return "#systeme failed: %s" % str(e)[:160]


if __name__ == "__main__":
    import sys
    print(look(" ".join(sys.argv[1:])))
