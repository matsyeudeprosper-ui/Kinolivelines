"""waits for the v2 round to end (ROUND DONE in round.log, or 24 h), scores every run, publishes SUMMARY.md to Bridge"""
import os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
B = r"C:\Projects\KinoLab-Bridge"
LOG = os.path.join(B, "tests", "proactive_v2", "round.log")
t0 = time.time()
while time.time() - t0 < 24 * 3600:
    try:
        if "ROUND DONE" in open(LOG, encoding="utf-8").read():
            break
    except Exception:
        pass
    time.sleep(600)
subprocess.call([sys.executable, "-X", "utf8", os.path.join(HERE, "score_v2.py")], cwd=HERE)
g = ["git", "-C", B, "-c", "user.name=Prosper", "-c", "user.email=matsyeudeprosper@gmail.com"]
subprocess.call(g + ["pull", "-q", "--no-rebase"])
subprocess.call(g + ["add", "tests/proactive_v2"] + [os.path.relpath(p, B) for p in __import__("glob").glob(
    os.path.join(B, "tests", "proactive", "*", "score.json"))])
subprocess.call(g + ["commit", "-q", "-m", "ONE KINO validation v2: runs + scores + SUMMARY\n\nCo-Authored-By: Claude Opus 5.5 "
                     "<noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01XZEcKeQT9DBWuDSoxXeMoG"])
subprocess.call(g + ["push", "-q"])
open(LOG, "a", encoding="utf-8").write(time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()) + " SCORED + PUBLISHED\n")
