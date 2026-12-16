"""ONE KINO validation round v2 (owner 12-16 #11). Waits until the rolling 24 h spend leaves room for the round, then
starts every scenario on the live Kino (new arm), the reactive baselines (~base) and the bare-model arm (~claude),
a few minutes apart. Evidence goes to <Bridge>/tests/proactive_v2/. Synthetic personas on fresh test accounts only.

    python run_v2.py [--room 30] [--gap-min 4] [--only id,id]"""
import json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROB = os.path.join(HERE, "..", "..", "robots")
sys.path[:0] = [ROB, HERE]
OUT = r"C:\Projects\KinoLab-Bridge\tests\proactive_v2"
LOG = os.path.join(OUT, "round.log")


def log(s):
    os.makedirs(OUT, exist_ok=True)
    line = "%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), s)
    print(line, flush=True)
    open(LOG, "a", encoding="utf-8").write(line + "\n")


def room():
    import importlib, kino_spend_guard as G
    importlib.reload(G)
    c = G.status()["ceilings"]["total_usd_day"]
    return float(c["cap"]) - float(c["used"])


def main(need=30.0, gap_min=4.0, only=None):
    import run_proactive as RP
    S = RP.scenarios()
    ids = [k for k in S if not only or k in only]
    kino = [k for k in ids if "~" not in k] + [k for k in ids if k.endswith("~base")]
    alone = [k for k in ids if "~" not in k]
    while True:
        r = room()
        if r >= need:
            break
        log("waiting for room: %.2f USD left of the rolling day, need %.0f" % (r, need))
        time.sleep(900)
    log("START round: %d kino/base runs, %d claude-alone runs, room %.2f" % (len(kino), len(alone), room()))
    env = dict(os.environ, KINO_PROACTIVE_OUT=OUT, PYTHONIOENCODING="utf-8")
    procs = []
    for k in kino:
        if room() < need / 3:
            log("STOP launching: room %.2f below %.1f - %s and later not started" % (room(), need / 3, k))
            break
        f = open(os.path.join(OUT, "_%s.out" % k.replace("~", "_")), "a", encoding="utf-8")
        p = subprocess.Popen([sys.executable, "-X", "utf8", os.path.join(HERE, "run_proactive.py"), k], stdout=f,
                             stderr=subprocess.STDOUT, env=env, cwd=HERE)
        procs.append((k, p))
        log("launched %s pid %d" % (k, p.pid))
        time.sleep(gap_min * 60)
    for k in alone:
        f = open(os.path.join(OUT, "_%s_claude.out" % k), "a", encoding="utf-8")
        rc = subprocess.call([sys.executable, "-X", "utf8", os.path.join(HERE, "run_claude_alone.py"), k], stdout=f,
                             stderr=subprocess.STDOUT, env=env, cwd=HERE)
        log("claude-alone %s rc %s" % (k, rc))
    for k, p in procs:
        p.wait()
        log("finished %s rc %s" % (k, p.returncode))
    log("ROUND DONE")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    a = sys.argv[1:]
    main(need=float(a[a.index("--room") + 1]) if "--room" in a else 30.0,
         gap_min=float(a[a.index("--gap-min") + 1]) if "--gap-min" in a else 4.0,
         only=set(a[a.index("--only") + 1].split(",")) if "--only" in a else None)
