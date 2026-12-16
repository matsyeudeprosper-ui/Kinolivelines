"""ONE KINO validation (owner 12-16 #11): the "Claude alone" arm - the same simulated person and the same turns as
run_proactive.py, answered by one plain model call per turn (no memory store, no jobs, no tools, no offline phase).
It shows what Kino's own machinery adds over the bare model at a known cost. Synthetic personas only; nothing is sent
anywhere; no app account is used.

    python run_claude_alone.py <scenario id> [--model sonnet]
Writes <Bridge>/tests/proactive_v2/<id>~claude/TRANSCRIPT.md and run.json."""
import json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "..", "robots"), os.path.dirname(HERE)]
import run_proactive as RP          # noqa: E402  (scenarios, the same simulator)

BRIDGE = os.environ.get("KINO_BRIDGE", r"C:\Projects\KinoLab-Bridge")
SYSTEM = ("You are a warm, capable assistant chatting with someone in a messaging app. Answer in their language and "
          "register. Be genuinely useful. You cannot act in the world (no web, no files, no reminders): only this chat.")


def run(sid, model="sonnet"):
    import robot_warm as W
    import eval_allowance as EA
    sc = RP.scenarios()[sid]
    out = os.path.join(BRIDGE, "tests", "proactive_v2", sid + "~claude")
    os.makedirs(out, exist_ok=True)
    tr, lat, t0 = [], [], time.time()
    say = sc["opening"]
    for turn in range(int(sc.get("turns") or 7)):
        tr.append({"who": "customer", "text": say, "t": time.time()})
        conv = "\n".join("%s: %s" % ("THEM" if r["who"] == "customer" else "YOU", r["text"]) for r in tr[-40:])
        EA.enter()
        ts = time.time()
        rep = W.ask_text(SYSTEM, "The conversation so far:\n%s\n\nYour reply (only the message):" % conv, model=model,
                         timeout=120, warm=False) or ""
        lat.append(round(time.time() - ts, 1))
        tr.append({"who": "kino", "text": rep.strip(), "t": time.time()})
        if turn == int(sc.get("turns") or 7) - 1:
            break
        mv = RP.sim(sc, tr, "answer the last message")
        if mv["done"] or not mv["say"]:
            break
        say = mv["say"]
    R = {"run": sid + "~claude", "scenario": sid, "model": model, "started": t0, "ended": time.time(), "latency_s": lat,
         "transcript": tr}
    json.dump(R, open(os.path.join(out, "run.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    L = ["# %s - CLAUDE ALONE (%s, one call per turn, no memory/jobs/tools)" % (sid, model), "",
         "latency per reply (s): %s" % lat, ""]
    L += ["**%s** `%s`  %s" % ("them" if r["who"] == "customer" else "claude", RP.iso(r["t"]), r["text"]) for r in tr]
    open(os.path.join(out, "TRANSCRIPT.md"), "w", encoding="utf-8").write("\n\n".join(L) + "\n")
    return R


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    a = sys.argv[1:]
    r = run(a[0], model=a[a.index("--model") + 1] if "--model" in a else "sonnet")
    print(r["run"], len(r["transcript"]), "messages", r["latency_s"])
