"""2026-12-09 Universal Thread Intelligence - does the REAL reading (kino_read.SYSTEM, real model) recognise threads in any
field, continue a carried one instead of doubling it, keep facts / positions / hypotheses apart, close a named question,
record a change of mind, keep small talk out, and tag Kino's own life as his?

Synthetic people and transcripts only. Calls the model through robot_warm.ask_json under the eval allowance (plan only, never
cash). Writes nothing to any live store: the store-side effects are replayed into a TEMP kino_lifemem.
  python -X utf8 review/eval/real_thread_reading.py
"""
import json, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import eval_allowance as EA
import kino_read as KR
import kino_human3 as KH3
import kino_lifemem as LM

T = tempfile.mkdtemp(prefix="thread_read_")
LM.DB, LM.LOG, LM.CONFIG = os.path.join(T, "lm.sqlite"), os.path.join(T, "lm.log"), os.path.join(T, "none.json")
now = time.time()
D = 86400.0


def tr(lines):
    out, t = [], now - 60 * len(lines)
    for who, txt in lines:
        out.append({"role": "user" if who == "u" else "ai", "text": txt, "t": t})
        t += 60
    return out


# each case: carried threads (built in the temp store first), the transcript, and what a right reading does
CASES = []

# 1 student: continues the carried calculus thread, answers its open question, shows (not just covers) the chain rule
P1 = "kctest_rt_student"
s1 = LM.from_read(P1, [{"status": "new", "what": "revising derivatives for the January exam", "title": "Calculus revision",
                        "nature": "learning: calculus",
                        "entries": [{"type": "question", "who": "them", "text": "why does the chain rule multiply the derivatives?"},
                                    {"type": "discussed", "who": "them", "text": "chain rule"}],
                        "stop": "stopped at exercise 4", "progress": "3/10"}], now=now - 3 * D)[0]
CASES.append(dict(name="student continues + answers + demonstrates", person=P1, msgs=tr([
    ("u", "ok I'm back on the derivatives. I did exercise 4 alone: d/dx sin(3x^2) = 6x cos(3x^2). right?"),
    ("k", "Yes, exactly right - inner derivative 6x, outer cos. You did it without help this time."),
    ("u", "and I finally get why the chain rule multiplies: the rates stack, like gears turning each other"),
    ("k", "That's the real reason - a rate of a rate. Next is the product rule?"),
    ("u", "yes, exercises 5 to 7 tomorrow. that's 4 out of 10 done")]),
    want=dict(continue_id=s1, entries_any=["demonstrated"], answers_q=True, progress="4/10")))

# 2 debate over months: a change of mind, facts kept apart from hypotheses
P2 = "kctest_rt_debate"
s2 = LM.from_read(P2, [{"status": "new", "what": "debate about free will", "title": "Free will", "nature": "debate: philosophy",
                        "entries": [{"type": "position", "who": "them", "text": "free will is an illusion"},
                                    {"type": "position", "who": "kino", "text": "compatibilism: freedom is acting on your own reasons"}]}],
                   now=now - 90 * D)[0]
CASES.append(dict(name="debate: change of mind recorded, fact vs hypothesis", person=P2, msgs=tr([
    ("u", "remember our free will argument? I read about the Libet experiments - brain activity starts before people report deciding."),
    ("k", "Yes, the readiness potential. Later work found people can still veto a movement in the last moment."),
    ("u", "the veto part changed my mind honestly. I don't think it's a total illusion anymore - more like partly real, a veto power"),
    ("u", "my guess is decisions are mostly prepared unconsciously and we only steer at the end, but I can't prove that")]),
    want=dict(continue_id=s2, entries_any=["revised"], entries_any2=["hypothesis", "fact", "position"], replaces_p=True)))

# 3 life + small talk: one real new thread, the weather is no thread
P3 = "kctest_rt_life"
CASES.append(dict(name="life: one new thread, small talk ignored", person=P3, msgs=tr([
    ("u", "it's raining again here lol"),
    ("k", "Rain again! Stay dry."),
    ("u", "my dad has his heart surgery on the 20th, I'm quite scared. they'll tell us after if the valve worked"),
    ("k", "That's a lot to carry. I'm here. The 20th - do you know what time?"),
    ("u", "morning. anyway thanks")]),
    want=dict(n_new=1, no_word="rain")))

# 4 software project: a new thread in a professional field, a decision with its reason
P4 = "kctest_rt_code"
CASES.append(dict(name="software project: new thread, decision + reason", person=P4, msgs=tr([
    ("u", "I'm building an inventory app for my shop, been at it 2 weeks"),
    ("k", "Nice - what stack?"),
    ("u", "I was on Firebase but I'm moving to Postgres because the monthly bill grew too much with reads"),
    ("u", "next I need to migrate the products table")]),
    want=dict(n_new=1, entries_any=["decision"], next=True)))

# 5 Kino's own life: he shares his interest -> whose kino
P5 = "kctest_rt_kino"
CASES.append(dict(name="Kino's own interest is his thread", person=P5, msgs=tr([
    ("u", "what have you been into lately?"),
    ("k", "Honestly I've started learning about old sailing navigation - how they used stars and dead reckoning. I'm "
          "trying to work out a position by hand from a sextant reading, I got it wrong twice so far."),
    ("u", "haha that's so random, I love it")]),
    want=dict(kino_whose=True)))


def run():
    if not EA.ok():
        print("NOT RUN: eval allowance says ok=false (%s). Nothing was called." % EA.why())
        return 2
    EA.enter()
    import robot_warm as W
    spent0 = EA.spent()
    ok = fail = 0
    rows = []
    for c in CASES:
        EA._C["t"] = 0
        if not EA.ok():
            print("STOPPED: allowance (%s)" % EA.why())
            break
        lth = LM.for_read(c["person"], next((m["text"] for m in reversed(c["msgs"]) if m["role"] == "user"), ""))
        user = "MEASURED CUES: -\nHIS LOCAL HOUR: 18h\n%s\nTHE LAST EXCHANGES (UTC):\n%s\n\nJSON only." % (
            ("THEIR THREADS (subjects Kino already carries with them; q-ids = open questions, p-ids = current positions): %s\n" % lth)
            if lth else "", KR._transcript(c["msgs"]))
        t0 = time.time()
        try:
            j = W.ask_json(KR.SYSTEM, user, models=("opus", "sonnet"), timeout=90, warm=False)
        except Exception as e:
            j = None
            print("CALL FAIL", c["name"], str(e)[:120])
        sec = time.time() - t0
        items = KH3._threads_in(j or {})
        ids = LM.from_read(c["person"], items, now=now)
        w, got = c["want"], {}
        checks = []
        mine = [i for i in items if str(i.get("whose") or "them").lower() != "kino"]
        ents = [e for i in mine for e in (i.get("entries") or []) if isinstance(e, dict)]
        kinds = set(str(e.get("type") or "").split()[0].lower() for e in ents if e.get("type"))
        if "continue_id" in w:
            checks.append(("continues the carried thread, no twin", any(i.get("id") == w["continue_id"] for i in mine) and
                           not any(i.get("status") == "new" for i in mine)))
        if "entries_any" in w:
            checks.append(("typed entries include %s" % w["entries_any"], bool(kinds & set(w["entries_any"]))))
        if "entries_any2" in w:
            checks.append(("also %s" % w["entries_any2"], bool(kinds & set(w["entries_any2"]))))
        if w.get("answers_q"):
            C = LM.card(c["person"], w["continue_id"])
            checks.append(("the open question is closed by its q-id", not C.get("open")))
        if w.get("replaces_p"):
            C = LM.card(c["person"], w["continue_id"])
            checks.append(("the old position is replaced, the change kept", bool(C.get("revised")) and
                           not any(p.get("who") == "them" and "illusion" in p["text"] for p in C.get("positions", []))))
        if "progress" in w:
            C = LM.card(c["person"], w["continue_id"])
            pr = C.get("progress") or {}
            checks.append(("progress from the real count", "%s/%s" % (pr.get("done"), pr.get("of")) == w["progress"]))
        if "n_new" in w:
            checks.append(("exactly %d new thread(s)" % w["n_new"], sum(1 for i in mine if i.get("status") == "new") == w["n_new"]))
        if "no_word" in w:
            checks.append(("small talk is no thread", not any(w["no_word"] in (i.get("what", "") + i.get("title", "")).lower() for i in mine)))
        if w.get("next"):
            checks.append(("a next step recorded", any(i.get("next") for i in mine) or "next" in kinds))
        if w.get("kino_whose"):
            checks.append(("Kino's own interest tagged whose=kino", any(str(i.get("whose") or "").lower() == "kino" for i in items)))
            checks.append(("not filed as the member's thread", not any("navigat" in (i.get("what", "") + i.get("title", "")).lower() or
                                                                       "sail" in (i.get("what", "") + i.get("title", "")).lower() for i in mine)))
        for name, cond in checks:
            ok, fail = ok + bool(cond), fail + (not cond)
            print(("ok   " if cond else "FAIL ") + c["name"] + " :: " + name)
        rows.append({"case": c["name"], "sec": round(sec, 1), "items": items, "checks": [[n, bool(x)] for n, x in checks]})
    out = os.path.join(HERE, "results", "thread_reading_%s.json" % time.strftime("%Y%m%d_%H%M"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump({"t": now, "ok": ok, "fail": fail, "plan_usd_estimate": round(EA.spent() - spent0, 3), "rows": rows},
              open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("RESULT %d ok, %d fail; plan estimate %.3f USD; %s" % (ok, fail, EA.spent() - spent0, out))
    return 0 if not fail else 1


if __name__ == "__main__":
    sys.exit(run())
