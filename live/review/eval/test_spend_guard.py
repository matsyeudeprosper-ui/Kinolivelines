"""test_spend_guard.py - 2026-12-07: the global spending ceiling (kino_spend_guard + robot_warm.ask_text hook), offline.
Temp state + temp config; no model is called (robot_warm's core and backup are stubbed)."""
import json, os, sys, tempfile, time, multiprocessing as mp

ROB = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots")
sys.path.insert(0, ROB)
OK = [0, 0]


def check(name, cond):
    OK[0 if cond else 1] += 1
    print(("PASS " if cond else "FAIL ") + name)


def setup(tmp, ceilings):
    import kino_spend_guard as SG
    SG.STATE = os.path.join(tmp, "guard.json")
    SG.CFG = os.path.join(tmp, "cfg.json")
    SG.HERE = tmp                                 # _rebuild reads tmp/brain_costs.jsonl (absent = 0)
    json.dump({"ceilings": ceilings}, open(SG.CFG, "w"))
    if os.path.exists(SG.STATE):
        os.remove(SG.STATE)
    return SG


def worker(tmp, n, q):
    SG = setup.__wrapped__(tmp) if hasattr(setup, "__wrapped__") else None
    import kino_spend_guard as SG
    SG.STATE, SG.CFG, SG.HERE = os.path.join(tmp, "guard.json"), os.path.join(tmp, "cfg.json"), tmp
    got = 0
    for _ in range(n):
        rid, why = SG.reserve("inner", "sonnet", usd=1.0)
        if rid:
            got += 1                              # never released: each success holds 1 USD for the test's life
    q.put(got)


def main():
    tmp = tempfile.mkdtemp()
    C = {"promise_usd_day": 0.0, "edu_usd_day": 0.0, "planner_usd_day": 0.0, "cash_usd_day": 1.0, "total_usd_day": 30.0, "talk_reserve_usd": 10.0, "analysers_usd_day": 5.0, "inner_usd_day": 8.0,
         "desk_usd_day": 5.0,
         # 12-22: the learn (12-18) and demand (12-18) shares are taken OUT of inner; unset they fell back to their defaults
         # (1.5 + 1.0) and the race test saw 5 grants, not 8 - a stale fixture, not a race (same 5 on every run)
         "learn_usd_day": 0.0, "demand_usd_day": 0.0}
    SG = setup(tmp, C)

    check("lane: kino_one:turn on a member log = talk", SG.lane_of("kino_one:turn", "anna_1733550000000.log") == "talk")
    check("lane: kino_read (reads a person inside a reply) = talk", SG.lane_of("kino_read:read", "anna_1733550000000.log") == "talk")
    check("lane: memory (kino_said) = talk", SG.lane_of("kino_said:harvest", "anna_1733550000000.log") == "talk")
    check("lane: kino_depth = analysers", SG.lane_of("kino_depth:simulate", "kino_depth.log") == "analysers")
    check("lane: kino_work = desk", SG.lane_of("kino_work:_step", "kino_work.log") == "desk")
    check("lane: job booked = jobs", SG.lane_of("kino_work:_step", "", "J12") == "jobs")
    check("lane: untagged stream = inner", SG.lane_of("kino_stream:think", "") == "inner")
    check("payer: api flag = cash", SG.payer_of("sonnet", True) == "cash")
    check("payer: openai = cash", SG.payer_of("openai:gpt-5") == "cash")
    check("payer: claude.exe = plan", SG.payer_of("opus") == "plan")
    check("payer: codex = free", SG.payer_of("codex") == "free")

    # lane ceiling
    n = 0
    while SG.reserve("analysers", "sonnet", usd=1.0)[0]:
        n += 1
        if n > 50:
            break
    check("analysers stop at their 5 USD ceiling (got %d)" % n, n == 5)
    rid, why = SG.reserve("analysers", "sonnet", usd=1.0)
    check("refusal names the ceiling", rid is None and "analysers_usd_day" in str(why))

    # engines stop before the talk reserve; talk may use it
    SG = setup(tmp, C)
    SG.account({"t": __import__("time").time(), "m": "sonnet", "usd": 19.5, "src": "kino_stream:think", "tag": ""})
    rid, why = SG.reserve("desk", "sonnet", usd=1.0)
    check("engine refused inside the talk reserve (19.5 + 1 > 30 - 10)", rid is None and "total_usd_day" in str(why))
    rid, why = SG.reserve("talk", "sonnet", usd=1.0)
    check("member talk still passes inside the reserve", rid is not None)
    SG.release(rid)
    SG.account({"t": __import__("time").time(), "m": "sonnet", "usd": 10.0, "src": "kino_one:turn", "tag": "anna_1733550000000.log"})
    rid, why = SG.reserve("talk", "sonnet", usd=1.0)
    check("HARD: talk refused at the total ceiling too (29.5 + 1 > 30)", rid is None)

    # cash ceiling hard for everyone, free always passes
    SG = setup(tmp, C)
    SG.account({"t": __import__("time").time(), "m": "openai:gpt-5", "usd": 0.95, "tag": ""})
    rid, why = SG.reserve("talk", "sonnet", api=True, usd=0.08)
    check("HARD cash ceiling: member talk on the API refused (0.95 + 0.08 > 1)", rid is None and "cash_usd_day" in str(why))
    check("same member talk on the plan passes", SG.reserve("talk", "sonnet", api=False, usd=0.08)[0] is not None)
    check("free model always passes", SG.reserve("inner", "codex")[0] == "free")
    check("headroom cash = 0.05", abs(SG.headroom("cash_usd_day") - 0.05) < 1e-6)

    # release frees, stale reservations expire
    SG = setup(tmp, C)
    rids = [SG.reserve("desk", "sonnet", usd=1.0)[0] for _ in range(5)]
    check("desk full after 5", SG.reserve("desk", "sonnet", usd=1.0)[0] is None)
    SG.release(rids[0])
    check("release frees room", SG.reserve("desk", "sonnet", usd=1.0)[0] is not None)
    st = json.load(open(SG.STATE))
    for v in st["res"].values():
        v["t"] -= SG.RES_TTL + 5
    json.dump(st, open(SG.STATE, "w"))
    check("crashed callers' reservations expire after RES_TTL", SG.reserve("desk", "sonnet", usd=1.0)[0] is not None)

    # day rollover
    SG = setup(tmp, C)
    SG.account({"t": __import__("time").time(), "m": "sonnet", "usd": 4.0, "src": "kino_work:_step", "tag": "kino_work.log"})
    st = json.load(open(SG.STATE)); st["day"] = "2000-01-01"; st["built"] = True; json.dump(st, open(SG.STATE, "w"))
    # 2026-12-09: rolling 24 h - a day label changing (UTC midnight) erases nothing; spending older than 24 h ages out
    check("a UTC midnight does not erase the last 24 h of spending", SG.status()["spent"].get("desk", 0) == 4.0)
    st = json.load(open(SG.STATE)); st["hours"] = {str(int(k) - 90000): v for k, v in st["hours"].items()}; json.dump(st, open(SG.STATE, "w"))
    check("spending older than 24 h ages out", SG.status()["spent"].get("desk", 0) == 0)

    # atomic across PROCESSES: 4 processes x 5 tries on an 8 USD inner ceiling -> exactly 8 granted
    SG = setup(tmp, C)
    q = mp.Queue()
    ps = [mp.Process(target=worker, args=(tmp, 5, q)) for _ in range(4)]
    [p.start() for p in ps]
    [p.join(60) for p in ps]
    got = sum(q.get() for _ in ps)
    check("4 processes racing: exactly 8 x 1 USD granted under the 8 USD ceiling (got %d)" % got, got == 8)

    # robot_warm hook: a member over the ceiling is answered by the zero-cost chain; an engine skips
    import robot_warm as W
    SG = setup(tmp, dict(C, total_usd_day=0.01, talk_reserve_usd=0.0))
    calls = []
    W._ask_text_core = lambda *a, **k: calls.append("core") or "core answer"
    W._backup = lambda *a, **k: calls.append(("backup", W._cash_ok())) or "free answer"
    W._cost_write = lambda line: calls.append(("cost", json.loads(line).get("skip")))
    W._TL.member = True
    r = W.ask_text("s", "u", "sonnet", 10, os.path.join(tmp, "anna_1733550000000.log"))
    check("member over the ceiling -> zero-cost backup answers", r == "free answer" and "core" not in calls)
    check("... and that backup may not use real money", ("backup", False) in calls)
    check("... and the refusal is logged skip=ceiling", ("cost", "ceiling") in calls)
    W._TL.member = False
    calls.clear()
    r = W.ask_text("s", "u", "sonnet", 10, None)
    check("engine over the ceiling -> skips (None), no backup", r is None and not any(isinstance(c, tuple) and c[0] == "backup" for c in calls))
    SG = setup(tmp, C)
    calls.clear()
    r = W.ask_text("s", "u", "sonnet", 10, None)
    check("under the ceiling -> the normal call runs", r == "core answer")
    for _w in range(40):                  # 12-15: robot_warm releases in the background (wait=False) - give it a moment
        if json.load(open(SG.STATE))["res"] == {}:
            break
        time.sleep(0.05)
    check("reservation released after the call", json.load(open(SG.STATE))["res"] == {})


    # 12-19 (owner: "Split please"): the demand lane's parts - one part full never stops another
    SGd = setup(tempfile.mkdtemp(), {"demand_usd_day": 4.0, "demand_hunt_usd_day": 1.0, "demand_stream_usd_day": 1.0,
                                      "demand_contacts_usd_day": 1.0, "demand_suppliers_usd_day": 1.0, "total_usd_day": 99.0})
    check("part: jetstream caller = stream", SGd.demand_part("kino_jetstream:_judge_ask:ab12") == "stream")
    check("part: source check = contacts", SGd.demand_part("kino_source_check:_src_ask:x") == "contacts")
    check("part: suppliers = suppliers", SGd.demand_part("kino_suppliers:_sup_ask:x") == "suppliers")
    check("part: search hunt = hunt", SGd.demand_part("kino_demand:_ask:x") == "hunt")
    got = sum(1 for _ in range(5) if SGd.reserve("demand", "sonnet", usd=0.5, purpose="kino_demand:_ask:h")[0])
    check("hunt stops at its own share (2 x 0.5 of 1.0)", got == 2)
    rid, why = SGd.reserve("demand", "sonnet", usd=0.5, purpose="kino_jetstream:_judge_ask:s")
    check("stream still has its room while the hunt is full", bool(rid))
    rid2, why2 = SGd.reserve("demand", "sonnet", usd=0.5, purpose="kino_suppliers:_sup_ask:s")
    check("suppliers still have their room", bool(rid2))
    print("    (why hunt full:", SGd.reserve("demand", "sonnet", usd=0.5, purpose="kino_demand:_ask:h")[1], ")")

    # engine tiers
    ms, rate = W._engine_models("kino_depth:simulate", ("opus", "sonnet"))
    check("tier: kino_depth:simulate asks sonnet first, opus fallback", ms == ("sonnet", "opus"))
    ms, _ = W._engine_models("kino_read:read", ("opus", "sonnet"))
    check("tier: kino_read (reading the person) keeps opus", ms == ("opus", "sonnet"))

    print("\n%d/%d passed" % (OK[0], OK[0] + OK[1]))
    sys.exit(1 if OK[1] else 0)


if __name__ == "__main__":
    main()
