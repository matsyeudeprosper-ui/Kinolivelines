"""team_review.py (12-19, owner: "delegate all that you mentioned" - a second check on the engineer's code by Muse/Dot).

The engineer (claude) asks a teammate for a technical review of one pushed commit of this public repo, before a restart.
The diff goes to the private Bridge (radar/assets/kino/in/), the job to radar/coordination/jobs/kino/ as Kino's own job
(12-19 Dot: their standing approval covers jobs Kino issues, not jobs/claude/). Results are read from jobs/status/<agent>/<job_id>.json.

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
    tt = next((t for t in TYPES if any(t == x["type"] for a, c in caps.items() if a not in (ME, DL.ME)
                                       for x in c.get("task_types") or [])), None)
    if not tt:
        sys.exit("nobody offers a technical review right now")
    caps = {a: c for a, c in caps.items() if a not in (ME, DL.ME)}
    # 12-19 Dot: their standing approval covers jobs Kino issues (jobs/kino/) - so a review is Kino's job, asked for his
    # engineer; the diff goes in Kino's input folder like any other file he hands over
    rel_diff = "radar/assets/kino/in/review-%s-%s.diff.txt" % (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now)), uuid.uuid4().hex[:6])
    os.makedirs(os.path.join(bridge, os.path.dirname(rel_diff)), exist_ok=True)
    open(os.path.join(bridge, rel_diff), "w", encoding="utf-8", newline="\n").write(diff)
    sp = {"task_type": tt, "to": to, "priority": "normal", "deadline_hours": 4,
          "brief": ("Kino asks: review this code change by his engineer before it goes live on his server (Python, one app + "
                    "robots). Real bugs only: crashes, wrong logic, race conditions, a lock taken twice, a file written by two "
                    "processes, security (paths, script in served files, secrets), anything a test would miss. Say file:line, "
                    "what goes wrong and when. No style remarks, no code to apply - findings only. If nothing is wrong, say "
                    "so plainly. " + str(note or ""))[:1500],
          "inputs": {"files": [{"path": rel_diff, "what": "git diff of commit(s) %s of the public KinoliveLines repo" % ", ".join(commits)}]}}
    r = DL.submit(bridge, sp, caps, now)
    if not r.get("rel"):
        os.remove(os.path.join(bridge, rel_diff))
        sys.exit("no route: %s" % r.get("why"))
    jid = r["job"]["job_id"]
    rt = {"to": r["to"]}
    ok = KC.commit_push([r["rel"], rel_diff], "coordination: kino (1 job: code review)", bridge)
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
