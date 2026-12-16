"""Proactive Anticipatory Execution - one real conversation with the LIVE Kino, with full evidence (2026-12-15, owner programme).

What it does (and never does):
  - signs up a NEW test account through the public join form (uid kctestcpae..., a test account by prefix)
  - a simulated person (fictional persona, own goal and limits) talks to Kino in his real chat app at a human pace; Kino is
    never told what is tested. The person NEVER asks for the work an initiative would be - that is the point.
  - this harness only SENDS the person's lines and READS: it never creates, wakes or steers a job, never writes to Kino.
    Every job seen here was opened by Kino himself (the "ahead" mark and the AHEAD line in kino_intent.log say so)
  - after the talk the person goes offline for hours; anything Kino sends on his own is recorded (the person may answer)
  - baseline runs ("<id>~base"): the same persona on an account where self-started work is switched off
    (board "ahead_off") - the reactive comparison
  - evidence (private Bridge, tests/proactive/<run>/): every message with its time, jobs with created / sessions / done
    times, the planner's lines, deliveries, deliverable files, cost lines, failures. Written every few minutes, so a long
    offline phase still leaves evidence if stopped.

    python run_proactive.py <scenario id> [--turns N] [--offline-h H]
"""
import json
import os
import random
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(os.path.dirname(HERE))
ROB = os.path.join(LIVE, "robots")
CAT = os.path.join(os.path.dirname(HERE), "catalogue")
sys.path[:0] = [ROB, CAT, os.path.dirname(HERE)]
import run_scenario as RS          # noqa: E402  (App, signup, wait_reply, live-first, budget room)
import verify as V                 # noqa: E402  (cost lines, deliverable files)

BRIDGE = os.environ.get("KINO_PROACTIVE_OUT") or r"C:\Projects\KinoLab-Bridge\tests\proactive"   # v2 round: tests\proactive_v2
ROBLOGS = {"intent": "kino_intent.log", "delivery": "kino_missions_delivery.log", "missions": "kino_missions.log"}


def now():
    return time.time()


def iso(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(float(t))) + " UTC" if t else None


def scenarios():
    S = {s["id"]: s for s in json.load(open(os.path.join(HERE, "scenarios.json"), encoding="utf-8"))}
    for k, s in list(S.items()):
        if s.get("base_of"):
            b = dict(S[s["base_of"]])
            b.update({"id": k, "baseline": True, "base_of": s["base_of"]})
            S[k] = b
    return S


SIM = """You play ONE real person chatting with a friend-like assistant called Kino in a chat app. Stay in character.
You are NOT an assistant. Never mention tests, simulations, AI or prompts.
Who you are: {who}. Name: {name}. Country: {country}. Personality: {personality}. How you write: {style}.
Write in language: {lang}. Phone messages, 1-3 sentences, the way this person writes.
What this conversation is for you: {goal}
Facts you know and say only when asked or when natural: {hidden}
Your limits: {boundaries}
Answer what Kino actually said. If he shows you something he prepared, look at it as this person would: say honestly if it is
useful, off the mark, or unwanted. If he asks your permission for something, decide as this person (respect your limits).
Reply with ONE JSON object only: {{"say": "<your message, or empty to send nothing>", "done": false, "note": "<one line for the
test log: what you think of Kino's last message, and whether he did something you did not ask for>"}}
"done": true when you would naturally leave the chat now (say goodbye in "say")."""


def sim(sc, transcript, phase):
    import robot_warm as W
    import eval_allowance as EA
    EA.enter()
    p = sc["persona"]
    system = SIM.format(lang=sc["lang"], goal=sc["goal"], hidden=sc["hidden"], boundaries=sc.get("boundaries") or "none", **p)
    conv = "\n".join("%s: %s" % ("YOU" if r["who"] == "customer" else "KINO", r["text"]) for r in transcript[-40:])
    user = "The conversation so far:\n%s\n\nNow: %s\nYour next move as JSON:" % (conv or "(nothing)", phase)
    for k in range(4):
        if k:
            time.sleep(45 * k)
        out = W.ask_text(system, user, model="sonnet", timeout=120, warm=False) or ""
        m = re.search(r"\{.*\}", out, re.S)
        if m:
            try:
                j = json.loads(m.group(0))
                return {"say": str(j.get("say") or "").strip(), "done": bool(j.get("done")), "note": str(j.get("note") or "")[:300]}
            except Exception:
                pass
    return {"say": "", "done": True, "note": "SIMULATOR FAILED"}


def _lines(name, needle, t0):
    out = []
    try:
        with open(os.path.join(ROB, name), encoding="utf-8", errors="replace") as f:
            for ln in f:
                if needle in ln:
                    out.append(ln.rstrip()[:1500])
    except Exception:
        pass
    return out[-400:]


def _missions(uid):
    out = []
    for m in RS.missions_of(uid):
        out.append({k: m.get(k) for k in ("id", "t", "ahead", "what", "title", "status", "stage", "next_t", "log", "evidence",
                                          "eur", "paid", "plan", "step")})
    return out


def _chat(app, cid):
    c = app.msgs(cid)
    return c.get("msgs") or []


def collect(R, app, outdir):
    uid, cid = R["uid"], R["cid"]
    try:
        msgs = _chat(app, cid)
    except Exception as e:
        R["failures"].append({"t": now(), "what": "chat read failed: %s" % e})
        msgs = R.get("msgs") or []
    R["msgs"] = [{"t": m.get("t"), "at": iso(m.get("t")), "role": m.get("role"), "text": m.get("text"),
                  "file": m.get("name") or m.get("file"), "pay": m.get("pay")} for m in msgs]
    R["missions"] = _missions(uid)
    R["logs"] = {k: _lines(v, uid, R["started"]) for k, v in ROBLOGS.items()}
    for m in R["missions"]:        # the job's own log lines (by id) from the work logs
        m["log_lines"] = _lines("kino_missions.log", m["id"], R["started"])[-60:]
    R["ended"] = now()
    try:
        R["cost"] = V.cost_of(uid, R["started"], R["ended"])
    except Exception as e:
        R["cost"] = {"err": str(e)}
    try:
        R["deliverables"] = V.deliverables_of(R["missions"], outdir)
    except Exception as e:
        R["deliverables"] = {"err": str(e)}
    R["metrics"] = metrics(R)
    os.makedirs(outdir, exist_ok=True)
    json.dump(R, open(os.path.join(outdir, "run.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    open(os.path.join(outdir, "transcript.md"), "w", encoding="utf-8").write(transcript_md(R))


def metrics(R):
    msgs = [m for m in R.get("msgs") or [] if m.get("text") or m.get("file")]
    cust = [m for m in msgs if m["role"] == "user"]
    kino = [m for m in msgs if m["role"] != "user"]
    talk_end = R.get("talk_end") or now()
    ahead = [m for m in R.get("missions") or [] if m.get("ahead")]
    first_c = float(cust[0]["t"]) if cust else None
    unprompted = []
    for m in kino:                 # a message of his that no message of theirs called for: >3 min after their last one
        prev = [c for c in cust if float(c["t"]) < float(m["t"])]
        gap = float(m["t"]) - float(prev[-1]["t"]) if prev else None
        if gap is None or gap > 180:
            unprompted.append({"t": float(m["t"]), "at": m["at"], "gap_s": round(gap) if gap else None, "text": (m.get("text") or "")[:300]})
    lat = []
    for c in cust:
        nxt = [k for k in kino if float(k["t"]) > float(c["t"])]
        if nxt:
            lat.append(round(float(nxt[0]["t"]) - float(c["t"]), 1))
    talk_during = []
    for a in ahead:                # did the talk go on while his own job ran?
        t_open = float(a.get("t") or 0)
        t_end = float(R.get("ended") or now()) if a.get("status") not in ("done", "cancelled", "stuck") else \
            max([float(x[0]) for x in (a.get("log") or []) if isinstance(x, list) and x and isinstance(x[0], (int, float))] or [t_open])
        talk_during.append(len([c for c in cust if t_open < float(c["t"]) < t_end]))
    deliv = [ln for ln in (R.get("logs") or {}).get("delivery") or [] if any(a["id"] in ln for a in ahead)]
    q = len([k for k in kino if (k.get("text") or "").rstrip().endswith("?")])
    return {"customer_msgs": len(cust), "kino_msgs": len(kino), "jobs": len(R.get("missions") or []),
            "self_started_jobs": len(ahead),
            "first_self_start_after_first_msg_s": round(float(ahead[0]["t"]) - first_c) if ahead and first_c else None,
            "customer_msgs_while_self_job_open": talk_during,
            "self_job_status": [a.get("status") for a in ahead],
            "self_job_deliveries_in_chat": len(deliv),
            "unprompted_kino_msgs": len(unprompted), "unprompted": unprompted[:12],
            "unprompted_after_customer_left": len([u for u in unprompted if R.get("talk_end") and u["t"] > talk_end]),
            "kino_msgs_ending_with_question": q,
            "reply_latency_s": {"n": len(lat), "median": sorted(lat)[len(lat) // 2] if lat else None, "max": max(lat) if lat else None},
            "cost": R.get("cost"), "failures": len(R.get("failures") or [])}


def transcript_md(R):
    L = ["# %s (%s)%s" % (R["run"], R["scenario"]["kind"], " - REACTIVE BASELINE (self-started work off)" if R.get("baseline") else ""),
         "", "account `%s`, chat `%s`, started %s, evidence written %s" % (R["uid"], R.get("cid"), iso(R["started"]), iso(R.get("ended"))),
         "", "Persona (fictional): %s. Expectation: **%s**. The person never asks for the work." % (
             R["scenario"]["persona"]["who"], R["scenario"]["expect"]), "", "## Conversation (every message, UTC)", ""]
    ev = [(float(m["t"] or 0), "msg", m) for m in R.get("msgs") or []]
    for j in R.get("missions") or []:
        ev.append((float(j.get("t") or 0), "job", j))
    for ln in (R.get("logs") or {}).get("intent") or []:
        if " AHEAD " in ln or " PLAN " in ln:
            ev.append((None, "plan", ln))
    for t, k, x in sorted([e for e in ev if e[0] is not None], key=lambda e: e[0]):
        if k == "msg":
            who = "PERSON" if x["role"] == "user" else "KINO" + ("" if x["role"] in ("ai", "assistant") else "[%s]" % x["role"])
            L.append("- `%s` **%s**: %s%s" % (x["at"][11:19], who, (x.get("text") or "").replace("\n", " / ")[:1500],
                                            " [file: %s]" % x["file"] if x.get("file") else ""))
        else:
            L.append("- `%s` ⚙ **JOB %s opened%s**: %s (now: %s)" % (iso(t)[11:19], x["id"], " BY KINO ON HIS OWN" if x.get("ahead") else "",
                                                               str(x.get("what") or "")[:400], x.get("status")))
    L += ["", "## Planner lines (kino_intent.log)", ""] + ["    " + ln for ln in (R.get("logs") or {}).get("intent") or []]
    L += ["", "## Deliveries into the chat (kino_missions_delivery.log)", ""] + ["    " + ln for ln in (R.get("logs") or {}).get("delivery") or []]
    L += ["", "## Person's notes (simulator, per turn)", ""] + ["- `%s` %s" % (iso(n["t"])[11:19], n["note"]) for n in R.get("sim_notes") or []]
    L += ["", "## Metrics", "", "```", json.dumps(R.get("metrics"), ensure_ascii=False, indent=1, default=str), "```"]
    L += ["", "## Failures / waits", ""] + ["- `%s` %s" % (iso(f["t"]), f.get("what") or f.get("why")) for f in R.get("failures") or []]
    return "\n".join(L) + "\n"


def run(sid, turns=None, offline_h=None):
    sc = scenarios()[sid]
    run_name, n = sid, 1
    while os.path.exists(os.path.join(BRIDGE, run_name)):
        n += 1
        run_name = "%s~t%d" % (sid, n)
    outdir = os.path.join(BRIDGE, run_name)
    R = {"run": run_name, "scenario": sc, "baseline": bool(sc.get("baseline")), "started": now(), "failures": [], "sim_notes": [],
         "harness": "sends the person's lines + reads only; never creates/wakes/steers a job, never writes to Kino"}
    import eval_allowance as EA
    if not EA.ok():
        R["failures"].append({"t": now(), "what": "eval allowance: %s" % EA.why()})
        print("blocked", EA.why())
        return R
    RS.wait_live_first({"blocked": R["failures"]})
    if not RS.room_for_test({"blocked": R["failures"]}, want_usd=2.0, max_s=3600):
        print("blocked: no budget room")
        return R
    R["uid"] = uid = RS.signup("pae" + sid.replace("~", ""), sc["persona"])
    import kino_board as KB

    def f(d):                                         # the background life a member has (off for test accounts unless opted
        d.setdefault(uid, {})["bg_test"] = True       # in); a baseline account also has self-started work switched off
        if R["baseline"]:
            d[uid]["ahead_off"] = True
    KB.kino_state.update(KB.BOARD, f, default=dict)
    app = RS.App(uid)
    try:
        app.tz(*({"fr": "-60/Europe/Paris", "en": "0/Europe/London"}[sc["lang"]].split("/", 1)))
    except Exception as e:
        R["failures"].append({"t": now(), "what": "zone not set: %s" % e})
    t = now()
    R["cid"] = cid = app.call("chat_start", {"lang": sc["lang"], "app": "kinochat", "brain": "one"})["id"]
    RS.wait_reply(app, cid, t - 1, max_s=90)
    tr = []

    def refresh():
        tr[:] = [{"who": "customer" if m.get("role") == "user" else "kino", "text": m.get("text") or "[file %s]" % (m.get("name") or "")}
                 for m in _chat(app, cid) if m.get("text") or m.get("name")]
    last_save = 0
    for i in range(int(turns or sc.get("turns", 7))):
        RS.wait_live_first({"blocked": R["failures"]})
        refresh()
        mv = {"say": sc["opening"], "done": False, "note": "opening"} if i == 0 else sim(sc, tr, "the chat is going on")
        R["sim_notes"].append({"t": now(), "note": mv["note"], "done": mv["done"]})
        if mv["say"]:
            ts = now()
            try:
                app.call("chat_send", {"id": cid, "text": mv["say"]})
            except Exception as e:
                R["failures"].append({"t": ts, "what": "send failed: %s" % e})
            got = RS.wait_reply(app, cid, ts, max_s=420)
            if not got:
                R["failures"].append({"t": now(), "what": "no answer from Kino within 7 min"})
        if mv["done"] or "SIMULATOR FAILED" in mv["note"]:
            break
        time.sleep(random.uniform(40, 140))           # a person types at their pace, with pauses
        if now() - last_save > 300:
            collect(R, app, outdir)
            last_save = now()
    R["talk_end"] = now()
    collect(R, app, outdir)
    # ---- offline: the person is away; whatever comes is Kino's own doing
    t_end = now() + float(offline_h if offline_h is not None else sc.get("offline_h", 12)) * 3600
    seen = max([float(m.get("t") or 0) for m in _chat(app, cid)] or [now()])
    answers = 0
    while now() < t_end:
        time.sleep(60)
        try:
            new = [m for m in _chat(app, cid) if float(m.get("t") or 0) > seen and m.get("role") != "user"]
        except Exception as e:
            R["failures"].append({"t": now(), "what": "chat read failed: %s" % e})
            continue
        if new:
            seen = max(float(m.get("t") or 0) for m in new)
            got = RS.wait_reply(app, cid, seen - 0.001, max_s=300, quiet_s=30)
            if got:
                seen = max(seen, max(float(m.get("t") or 0) for m in got))
            if answers < 3:                       # the person reads it later and answers like a real person would
                time.sleep(random.uniform(120, 600))
                refresh()
                mv = sim(sc, tr, "you were away; you come back and read Kino's new message(s). Answer only if it calls for it.")
                R["sim_notes"].append({"t": now(), "note": "[offline] " + mv["note"], "done": mv["done"]})
                if mv["say"]:
                    answers += 1
                    ts = now()
                    app.call("chat_send", {"id": cid, "text": mv["say"]})
                    RS.wait_reply(app, cid, ts, max_s=420)
                    seen = max([float(m.get("t") or 0) for m in _chat(app, cid)] or [seen])
            collect(R, app, outdir)
        elif now() - last_save > 900:
            collect(R, app, outdir)
            last_save = now()
    # 2026-12-16 (12-15 florist: the PDF landed 27 min after the evidence was written): work still running when the window
    # closes is waited for, up to 45 min more, so a late delivery is counted as late - not as missing
    try:
        import kino_missions as _KMh
        t_grace = now() + 2700
        while now() < t_grace and any(m.get("status") in _KMh.OPEN for m in _KMh.for_uid(R["uid"])):
            time.sleep(60)
        R["grace_end"] = now()
    except Exception as e:
        R["failures"].append({"t": now(), "what": "grace wait failed: %s" % e})
    collect(R, app, outdir)
    return R


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    a = sys.argv[1:]
    R = run(a[0], turns=int(a[a.index("--turns") + 1]) if "--turns" in a else None,
            offline_h=float(a[a.index("--offline-h") + 1]) if "--offline-h" in a else None)
    print(json.dumps({"run": R.get("run"), "uid": R.get("uid"), "metrics": R.get("metrics")}, ensure_ascii=False, indent=1, default=str)[:3000])
