"""kino_coordination_poll.py (2026-12-19, owner: "a separate task every few minutes, no restart; ideally an immediate answer
if there is a question"). Run by the Windows task "KL Kino Coordination Poll" every 2 minutes, outside the app.
Cheap check first - git fetch + the list of message files on the Bridge's main, no model: if Muse / Dot / Claude posted
a message for Kino that he has not read, run his coordination round now (it reads, thinks once, answers, pushes).
Nothing new -> exit in a second. The 15-min round in the demand loop keeps running; one shared lock keeps them apart."""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)


def main():
    import kino_coordination as KC
    if os.path.exists(KC.OFF):
        return
    repo = KC._bridge()
    if KC._git("fetch", "-q", "--no-write-fetch-head", "origin", timeout=60, repo=repo).returncode:
        return
    r = KC._git("ls-tree", "-r", "--name-only", "origin/main", "--", KC.ROOT + "/messages", repo=repo)
    seen = set(KC._state().get("seen") or [])
    new = [p for p in r.stdout.split() if p.endswith(".json") and "/messages/%s/" % KC.ME not in p
           and os.path.basename(p)[:-5] not in seen]
    # 12-19 delegation: a job for him, a status on one of his jobs, a new or changed capability document -> a round too
    # (the round itself is file reads unless something new needs his decision)
    sig = " ".join(KC._git("rev-parse", "origin/main:%s/%s" % (KC.ROOT, d), repo=repo).stdout.strip()
                   for d in ("jobs", "capabilities"))
    st0 = KC._state()
    moved = sig.strip() and sig != st0.get("deleg_sig")
    if not new and not moved:
        return
    res = KC.round_()
    if moved:
        st0 = KC._state()
        st0["deleg_sig"] = sig
        KC._save(st0)
    # messages between the others (not to kino/all) would wake him every 2 min forever: note them as looked at
    import json
    other = []
    for p in new:
        try:
            m = KC.norm(json.load(open(os.path.join(repo, p), encoding="utf-8")))   # 12-23: "to" as one name was read as letters
            if not ({KC.ME, "all"} & set(m.get("to") or [])):
                other.append(m.get("id") or os.path.basename(p)[:-5])
        except Exception:
            pass
    if other:
        st = KC._state()
        st["seen"] = (list(st.get("seen") or []) + other)[-3000:]
        KC._save(st)
    if res.get("in") or res.get("out") or res.get("jobs"):
        KC._log("POLL %d new file(s) -> %s" % (len(new), res))


if __name__ == "__main__":
    try:                                   # 12-19: the same 2-minute beat lets Kino's letters to someone new leave (owner's word)
        import kino_mail_autoapprove as KMA
        KMA.run()
    except Exception as e:
        try:
            import kino_mail_autoapprove as KMA
            KMA._log("failed: %s" % str(e)[:200])
        except Exception:
            pass
    try:
        main()
    except Exception as e:
        try:
            import kino_coordination as KC
            KC._log("POLL failed: %s" % str(e)[:200])
        except Exception:
            pass
