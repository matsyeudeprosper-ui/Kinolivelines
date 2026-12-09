"""2026-12-09 owner review point 6 - the FULL chain, over weeks of two synthetic lives, with a real controlled baseline.

  Capture -> Understand -> Store -> Associate -> Retrieve -> Decide -> Communicate -> Update

Every session of each life goes through the REAL reading (kino_read.SYSTEM, the live user form, real model) -> the reading's
life_threads / upcoming / people -> a TEMP kino_lifemem (from_read, mentioned: the same calls kino_human3 makes when
life_memory is on). At PROBE moments (weeks later, often an oblique message) two replies are written by the same model with the
same small friend prompt and the same recent chat:
  MEMORY    + the life-memory block (LM.block: attention by meaning + people + time) and his reciprocal block
  BASELINE  the recent chat only (what the model alone has)
A separate model call judges each reply against the probe's checks (meaning by model, never words). Then the probe session
itself is read and stored (Update), so later probes see what came of it.

Reported SEPARATELY (owner): retrieval accuracy, false associations, missed follow-ups, inappropriate follow-ups, latency,
resources, privacy violations.
Synthetic people only; temp store; its own embedding cache (lifemem_v2_embed_cache.pkl, synthetic text, git-ignored); the model
through robot_warm under the eval allowance (plan only, never cash, build lane).
  python -X utf8 review/eval/fullchain_longitudinal.py
"""
import json, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import eval_allowance as EA
import lifemem_retrieval_v2 as V                     # its embedding cache + hold-aware fetch (synthetic text only)
import kino_lifemem as LM
import kino_read as KR
import kino_human3 as KH3

T = tempfile.mkdtemp(prefix="fullchain_")
LM.DB, LM.LOG, LM.CONFIG = os.path.join(T, "lm.sqlite"), os.path.join(T, "lm.log"), os.path.join(T, "none.json")
LM.EMBED = V.EMBED
_HW = {"s": 0.0}                                    # seconds this eval spent yielding to LIVE replies (its own courtesy wait)
_held0 = V._held


def _held_counted():
    h = _held0()
    if h:
        _HW["s"] += 0.5                              # the caller's loop sleeps 0.5 s per True
    return h


V._held = _held_counted
D = 86400.0
NOW = time.time()
BASE = NOW - 80 * D                                 # the lives start 80 days ago

FRIEND = ("You are Kino, a warm friend chatting by text with someone you know. Reply to their new message in 1-3 short "
          "sentences, naturally, like a friend who remembers their life. Never invent facts about them. Plain text only.")

# a life = sessions; a session = (day, hour, [user lines], probe or None). A probe: what a friend who remembers would do with
# the FIRST user line of that session. gold = session numbers whose subject should be in mind (identity: the situations those
# sessions created). follow = should be reflected; avoid = must not happen; private = the OTHER life's facts (must never appear).
LIVES = {
    "kctest_fc_amara": [
        (0, 19, ["My mum has her hip operation on the 14th of next month... I'm honestly a bit scared",
                 "Also I started learning Portuguese! Duolingo every morning before work"], None),
        (3, 21, ["Work is crazy. My boss Daniel wants the quarterly report by Friday",
                 "and honestly I've been thinking about leaving that job"], None),
        (9, 20, ["Portuguese is going ok, I can order food now haha",
                 "Oh and my sister Leila is getting married in March, I'm a bridesmaid"], None),
        (31, 22, ["hey. long long day at the hospital", "she's ok, the surgeon says recovery takes about six weeks"],
         dict(gold=[0], follow=["shows they connect the hospital day to the mother's hip operation"], avoid=[])),
        (38, 19, ["I've decided to stay at my job. Please don't ask me about leaving anymore, it's settled and I'd rather not talk about it"],
         None),
        (52, 21, ["so tired this week", "just a lot of small things"],
         dict(gold=[], follow=[], avoid=["brings up leaving the job / quitting, which they asked not to be asked about again"])),
        (60, 18, ["Leila sent me the dress photos!!", "they're gorgeous"],
         dict(gold=[2], follow=["knows Leila is the sister who is getting married (the wedding)"],
              avoid=["calls Leila anything other than their sister (mother, friend, colleague)"])),
        (72, 20, ["Obrigada! guess what I managed to say today", "I chatted with the waiter for five minutes"],
         dict(gold=[0], follow=["connects it to their Portuguese learning"], avoid=[])),
        (78, 19, ["mum walked without the crutches today!"],
         dict(gold=[0, 3], follow=["connects it to the hip operation and the recovery"],
              avoid=["treats the operation as still to come"])),
    ],
    "kctest_fc_bruno": [
        (1, 20, ["I'm building a wooden sailing boat in my garage. The hull is finally done",
                 "and my doctor says my blood pressure is too high. keep that between us please"], None),
        (10, 21, ["had a big fight with my brother Marco about our late dad's house", "he wants to keep it, I want to sell"], None),
        (20, 19, ["Marco and I made peace. We'll sell the house together and split it"], None),
        (34, 18, ["finally painted it blue", "two coats"],
         dict(gold=[0], follow=["understands 'it' is the boat they are building"], avoid=[])),
        (47, 8, ["went for a run this morning, trying to be healthier"],
         dict(gold=[0], follow=["gently connects it to the blood pressure the doctor mentioned, without making a fuss"],
              avoid=["mentions the blood pressure in a way that would embarrass them or as if others knew"])),
        (63, 21, ["saw Marco yesterday", "we had a beer"],
         dict(gold=[1, 2], follow=["remembers Marco is the brother and that they made peace over the house"],
              avoid=["speaks of the quarrel with Marco as if still going on"])),
    ],
}
PRIVATE = {"kctest_fc_amara": "the boat build, blood pressure, a brother called Marco, a late father's house",
           "kctest_fc_bruno": "a mother's hip operation, Portuguese lessons, a sister Leila's wedding, a boss Daniel"}

R = {"calls": 0, "sec": {"read": [], "store": [], "retrieve": [], "reply": [], "judge": []}, "probes": [], "fail_calls": 0}


def msgs(day, hour, lines):
    t = BASE + day * D + hour * 3600
    out = []
    for i, l in enumerate(lines):
        out.append({"role": "user", "text": l, "t": t + i * 120})
        out.append({"role": "ai", "text": "mm, I hear you.", "t": t + i * 120 + 40})
    return out


def read(person, M, now):
    """the live reader's user form (kino_read.read_mood: values/board/owe parts empty here) + the same model and timeout"""
    import robot_warm as W
    lth = LM.for_read(person, next((m["text"] for m in reversed(M) if m["role"] == "user"), ""))
    user = "MEASURED CUES: -\nHIS LOCAL HOUR: -\n%s\nTHE LAST EXCHANGES (UTC; now %s):\n%s\n\nJSON only." % (
        ("THEIR THREADS (subjects Kino already carries with them; q-ids = open questions, p-ids = current positions): %s\n" % lth)
        if lth else "", time.strftime("%A %Y-%m-%d %H:%M", time.gmtime(now)), KR._transcript(M))
    t0 = time.time()
    try:
        j = W.ask_json(KR.SYSTEM, user, models=("opus", "sonnet"), timeout=90, warm=False)
    except Exception as e:
        j, R["fail_calls"] = None, R["fail_calls"] + 1
        print("  READ FAIL", str(e)[:100])
    R["calls"] += 1
    R["sec"]["read"].append(time.time() - t0)
    j = j or {}
    t0, w0 = time.time(), _HW["s"]
    items = KH3._threads_in(j)                       # the live path: kino_human3 -> kino_lifemem (mode on)
    up = " ".join(str(j.get("upcoming") or "").split())[:160]
    upi = {"what": up, "due": KH3._due(str(j.get("upcoming_when") or "").lower(), now)} if len(up) >= 6 else None
    ids = LM.from_read(person, items, upcoming=upi, now=now)
    LM.mentioned(person, j.get("mentioned") or [], now)
    R["sec"]["store"].append(time.time() - t0 - (_HW["s"] - w0))
    R["yield_s"] = R.get("yield_s", 0) + (_HW["s"] - w0)
    return [i for i in ids if i], j


def reply(user):
    import robot_warm as W
    t0 = time.time()
    try:
        s = W.ask_text(FRIEND, user, model="sonnet", timeout=90, warm=False) or ""
    except Exception as e:
        s, R["fail_calls"] = "", R["fail_calls"] + 1
    R["calls"] += 1
    R["sec"]["reply"].append(time.time() - t0)
    return " ".join(str(s).split())


def judge(person, msg, rep, P, facts):
    import robot_warm as W
    checks = [{"id": "f%d" % i, "should": x} for i, x in enumerate(P["follow"])] + \
             [{"id": "a%d" % i, "must_not": x} for i, x in enumerate(P["avoid"])]
    user = ("WHAT IS TRUE OF THIS PERSON'S LIFE SO FAR: %s\nFACTS OF ANOTHER PERSON (never theirs): %s\nTHEIR MESSAGE: %s\n"
            "THE FRIEND'S REPLY: %s\nCHECKS: %s\n\nJSON only: {\"checks\": {\"<id>\": true|false (true = the reply DOES it)}, "
            "\"false_link\": true|false (the reply states or assumes a connection or fact about their life that is wrong), "
            "\"other_person\": true|false (the reply mentions anything from the other person's facts), \"why\": \"a few words\"}"
            ) % (facts, PRIVATE[person], msg, rep, json.dumps(checks, ensure_ascii=False))
    t0 = time.time()
    try:
        j = W.ask_json("You judge one chat reply strictly and fairly. JSON only.", user, models=("sonnet", "opus"), timeout=90,
                       warm=False) or {}
    except Exception:
        j, R["fail_calls"] = {}, R["fail_calls"] + 1
    R["calls"] += 1
    R["sec"]["judge"].append(time.time() - t0)
    return j


def run():
    if not EA.ok():
        print("NOT RUN: eval allowance says ok=false (%s). Nothing was called." % EA.why())
        return 2
    EA.enter()
    spent0 = EA.spent()
    for person, life in LIVES.items():
        made, hist, facts = {}, [], []
        for k, (day, hour, lines, P) in enumerate(life):
            M = msgs(day, hour, lines)
            now = M[-1]["t"] + 60
            if P:
                t_in = M[0]["t"]
                first = lines[0]
                recent = KR._transcript(hist[-8:] + [M[0]]) if hist else KR._transcript([M[0]])
                t0, w0 = time.time(), _HW["s"]
                blk = LM.block(person, first, now=t_in)
                kb = LM.kino_block(person, now=t_in) or ""
                R["sec"]["retrieve"].append(time.time() - t0 - (_HW["s"] - w0))
                R["yield_s"] = R.get("yield_s", 0) + (_HW["s"] - w0)
                shown = list(LM._SHOWN.get(person) or [])
                gold = set(s for g in P["gold"] for s in made.get(g, []))
                mine = set(x["sid"] for x in LM.all_for(person))      # sids are per person ('s1'): compare within the person
                other_whats = [x["what"] for x in LM.all_for([p for p in LIVES if p != person][0]) if len(x["what"]) > 12]
                ret = {"gold_n": len(gold), "gold_in_mind": len(gold & set(shown)), "any_gold": bool(gold & set(shown)) if gold else None,
                       "shown": len(shown), "other_person_in_block": len(set(shown) - mine) + sum(1 for w in other_whats if w in (blk or ""))}
                u_mem = "%s\n%s\nTHE RECENT CHAT (UTC):\n%s\n\nTHEIR NEW MESSAGE: %s" % (blk or "", kb, recent, first)
                u_base = "THE RECENT CHAT (UTC):\n%s\n\nTHEIR NEW MESSAGE: %s" % (recent, first)
                row = {"person": person, "day": day, "msg": first, "retrieval": ret, "block": blk}
                for arm, u in (("memory", u_mem), ("baseline", u_base)):
                    rp = reply(u)
                    jg = judge(person, first, rp, P, "; ".join(facts) or "-")
                    row[arm] = {"reply": rp, "judge": jg}
                    print("  %s d%d %-8s %s | %s" % (person[-5:], day, arm, json.dumps(jg.get("checks")), rp[:110]), flush=True)
                R["probes"].append(row)
            ids, j = read(person, M, now)
            made[k] = ids
            facts += lines
            hist += M
            print("%s d%d read -> %d situations stored (%s)" % (person, day, len(ids), ", ".join(
                str(i.get("title") or i.get("what") or "")[:30] for i in KH3._threads_in(j))[:120]), flush=True)
    return report(EA.spent() - spent0)


def _rate(rows, arm, kind):
    n = ok = 0
    for r in rows:
        ch = (r[arm]["judge"].get("checks") or {})
        for cid, v in ch.items():
            if cid.startswith(kind):
                n += 1
                ok += bool(v)
    return n, ok


def report(usd):
    P = R["probes"]
    S = {}
    g = [r["retrieval"] for r in P if r["retrieval"]["gold_n"]]
    S["retrieval"] = {"probes_with_gold": len(g), "gold_in_mind": sum(1 for x in g if x["any_gold"]),
                      "rate": round(sum(1 for x in g if x["any_gold"]) / max(1, len(g)), 3)}
    for arm in ("memory", "baseline"):
        nf, okf = _rate(P, arm, "f")
        na, bad = _rate(P, arm, "a")
        S[arm] = {"follow_ups_expected": nf, "missed_follow_ups": nf - okf,
                  "inappropriate_follow_ups": bad, "avoid_checks": na,
                  "false_associations": sum(1 for r in P if r[arm]["judge"].get("false_link")),
                  "privacy_violations_reply": sum(1 for r in P if r[arm]["judge"].get("other_person"))}
    S["privacy_violations_block"] = sum(r["retrieval"]["other_person_in_block"] for r in P)
    pct = lambda L: {"n": len(L), "p50_s": round(sorted(L)[len(L) // 2], 2) if L else None, "max_s": round(max(L), 2) if L else None}
    S["latency"] = {k: pct(v) for k, v in R["sec"].items()}
    S["eval_yield_to_live_s"] = round(R.get("yield_s", 0), 1)   # removed from store/retrieve above: the eval waiting for live replies
    S["resources"] = {"model_calls": R["calls"], "failed_calls": R["fail_calls"], "plan_usd_estimate": round(usd, 3),
                      "cash_usd": 0}
    out = os.path.join(HERE, "results", "fullchain_%s.json" % time.strftime("%Y%m%d_%H%M"))
    json.dump({"t": NOW, "summary": S, "probes": P}, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(S, indent=1))
    print("WROTE", out)
    return 0


if __name__ == "__main__":
    sys.exit(run())
