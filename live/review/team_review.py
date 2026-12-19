"""team_review.py (12-19, owner: "delegate all that you mentioned" - a second check on the engineer's code by Muse/Dot).

The engineer (claude) asks a teammate for a technical review of one pushed commit of this public repo, before a restart.
The diff goes to the private Bridge (radar/assets/claude/in/), the job to radar/coordination/jobs/claude/ - the Bridge's
own protocol (any requester may write jobs/<requester>/). Results are read from jobs/status/<agent>/<job_id>.json.

  python team_review.py send <commit> [<commit> ...] [--to muse|dot|best] [--note "what to look at"]
  python team_review.py check            # every review asked, with its status and the teammate's findings
"""
import json, os, subprocess, sys, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))           # KinoliveLines
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "robots"))
import kino_coordination as KC                          # noqa: E402
import kino_delegate as DL                              # noqa: E402

ME = "claude"
STATE = os.path.join(HERE, "team_review.json")          # git-ignored? kept small: job ids only, no content
DIFF_MAX = 400 * 1024
TYPES = ("technical_review", "code_review")


def _iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except Exception:
        return {"jobs": []}


def send(commits, to="best", note=""):
    """under the coordination round's lock: two git writers in the Bridge at once broke a pull today"""
    import kino_demand as KD
    with KD._st().xlock("kino_coordination_round", 900):
        _send(commits, to, note)


def _send(commits, to="best", note=""):
    bridge = KC._bridge()
    KC._git("pull", "-q", "--rebase", "--autostash", "origin", "main", timeout=120, repo=bridge)
    diff = ""
    for c in commits:
        r = subprocess.run(["git", "diff" if ".." in c else "show", "--stat", "--patch", c], cwd=REPO, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            sys.exit("no commit %s" % c)
        diff += r.stdout + "\n"
    if len(diff.encode("utf-8")) > DIFF_MAX:
        sys.exit("diff too big for one review (%d KB) - send fewer commits" % (len(diff.encode()) // 1024))
    now = time.time()
    caps = DL.capabilities(bridge, now)
    st = DL._load()
    tt = next((t for t in TYPES if any(t == x["type"] for a, c in caps.items() if a not in (ME, DL.ME)
                                       for x in c.get("task_types") or [])), None)
    if not tt:
        sys.exit("nobody offers a technical review right now")
    caps = {a: c for a, c in caps.items() if a not in (ME, DL.ME)}
    rt = DL.route(tt, caps, st, now, None if to == "best" else to, 4)
    if not rt.get("to") or rt["to"] == "local":
        sys.exit("no route: %s" % rt.get("why"))
    jid = "job-%s-%s-%s" % (ME, time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now)), uuid.uuid4().hex[:6])
    rel_diff = "radar/assets/%s/in/%s.diff.txt" % (ME, jid)
    os.makedirs(os.path.join(bridge, os.path.dirname(rel_diff)), exist_ok=True)
    open(os.path.join(bridge, rel_diff), "w", encoding="utf-8", newline="\n").write(diff)
    job = {"schema_version": DL.SCHEMA, "job_id": jid, "from": ME, "to": rt["to"], "task_type": tt, "priority": "normal",
           "created": _iso(now), "deadline": _iso(now + 4 * 3600),
           "brief": ("Review this code change before it goes live on Kino's server (Python, one app + robots). Look for real "
                     "bugs only: crashes, wrong logic, race conditions, a lock taken twice, a file written by two processes, "
                     "security (paths, script in served files, secrets), and anything a test would miss. Say file:line, "
                     "what goes wrong and when. No style remarks. If nothing is wrong, say so plainly. " + str(note or "")),
           "inputs": {"files": [{"path": rel_diff, "what": "git show of commit(s) %s" % ", ".join(commits)}],
                      "repo": "public KinoliveLines (the diff is already public)"},
           "output_format": {"summary": "verdict in a few lines", "findings": "[{claim: file:line - the bug, source: ''}]"}}
    rel = "radar/coordination/jobs/%s/%s.json" % (ME, jid)
    os.makedirs(os.path.join(bridge, os.path.dirname(rel)), exist_ok=True)
    with open(os.path.join(bridge, rel), "x", encoding="utf-8", newline="\n") as f:
        json.dump(job, f, ensure_ascii=False, indent=1)
    ok = KC.commit_push([rel, rel_diff], "coordination: claude review request", bridge)
    if ok and rt["to"] == "dot":
        try:
            KC.doorbell([{"id": jid, "to": ["dot"], "type": "job"}])
        except Exception:
            pass
    s = _state()
    s["jobs"].append({"job_id": jid, "to": rt["to"], "commits": commits, "t": now})
    json.dump(s, open(STATE, "w", encoding="utf-8"), indent=1)
    print("asked %s (%s) pushed=%s: %s" % (rt["to"], tt, ok, jid))


def check():
    bridge = KC._bridge()
    KC._git("pull", "-q", "--rebase", "--autostash", "origin", "main", timeout=120, repo=bridge)
    for j in _state()["jobs"][-10:]:
        p = os.path.join(bridge, "radar", "coordination", "jobs", "status", j["to"], j["job_id"] + ".json")
        try:
            s = json.load(open(p, encoding="utf-8"))
        except Exception:
            s = {}
        print("%s  %s  %s  %s" % (j["job_id"], j["to"], ",".join(j["commits"]), s.get("status") or "no answer yet"))
        res = s.get("result") if isinstance(s.get("result"), dict) else {"summary": s.get("result")}
        if res and res.get("summary"):
            print("   " + str(res["summary"])[:1500].replace("\n", "\n   "))
        for x in (res or {}).get("findings") or []:
            print("   - " + str(x.get("claim") if isinstance(x, dict) else x)[:600])


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["send"]:
        to = a[a.index("--to") + 1] if "--to" in a else "best"
        note = a[a.index("--note") + 1] if "--note" in a else ""
        cs = [x for i, x in enumerate(a[1:], 1) if not x.startswith("--") and a[i - 1] not in ("--to", "--note")]
        send(cs, to, note)
    elif a[:1] == ["check"]:
        check()
    else:
        print(__doc__)
