"""test_leads_lane.py - the dedicated leads budget (2026-12-18, owner: "Answering leads should be highest priority right
now ... dedicated budget so we are not interrupted at all"). Pure functions + agenda_pick on synthetic rows; the spend guard's
closed()/work_room() are replaced in THIS process only. No model call, no live store written, nothing sent."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots"))
import kino_spend_guard as SG     # noqa: E402
import kino_work as W             # noqa: E402
import kino_agenda as KA          # noqa: E402

ok = fail = 0


def check(name, cond):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name)
    ok, fail = ok + bool(cond), fail + (not cond)


# 1. the lane of a call
check("apply sitting call -> leads", SG.lane_of("kino_work:step", "", "agenda:apply:apply:demand:at://x", False) == "leads")
check("lead answered -> leads", SG.lane_of("kino_sales:x", "", "agenda:customer:lead:o1", False) == "leads")
check("lead follow-up -> leads", SG.lane_of("kino_mail:x", "", "agenda:follow:lead:o1", False) == "leads")
check("other customer stays jobs", SG.lane_of("kino_work:step", "", "agenda:customer:c:a@b.test", False) == "jobs")
check("a mission stays jobs", SG.lane_of("kino_missions:run", "", "m123", False) == "jobs")
check("the hunt stays demand", SG.lane_of("kino_demand:_ask", "", "", False) == "demand")
# 2. its ceiling: its own only (never the day's total)
ap = dict(SG._applies("leads", "plan"))
check("leads ceiling is its own", list(ap) == ["leads_usd_day"] and ap["leads_usd_day"] >= 5)
check("leads is a known lane", "leads" in SG.LANES)
# 3. the agenda's lane + job tag
check("agenda_lane apply -> leads", W.agenda_lane("apply", "apply:demand:x") == "leads")
check("agenda_lane lead -> leads", W.agenda_lane("customer", "lead:o1") == "leads")
check("agenda_lane other customer -> jobs", W.agenda_lane("customer", "c:a@b.test") == "jobs")
check("agenda_lane strategy -> desk", W.agenda_lane("strategy", "strategy:x") == "desk")
check("agenda_job tags a lead sitting", W.agenda_job({"agenda_kind": "apply", "agenda_key": "apply:demand:x"}) == "agenda:apply:apply:demand:x")
check("rank: apply first with customers", KA.RANK["apply"] == 0)

# 4. agenda_pick: jobs + desk closed, work room empty, day full, night, 3 min after a sitting -> the lead still goes
ROWS = [{"kind": "strategy", "key": "strategy:w", "act": "do", "what": "review", "why": "", "next": "", "t": 1, "sig": "s"},
        {"kind": "apply", "key": "apply:demand:at://x", "act": "do", "what": "a request", "why": "fresh", "next": "answer", "t": 2, "sig": "a"}]
W._agenda_rows = lambda now: sorted([dict(r) for r in ROWS], key=lambda r: KA.RANK.get(r["kind"], 9))   # as kino_agenda sorts
shut = {"jobs": True, "desk": True, "leads": False}
SG.closed = lambda ln, payer="plan": shut.get(ln, False)
SG.work_room = lambda *a, **k: {"usd": 0.0, "steps": 0, "back_s": 3600}
NIGHT = 1_900_000_000 - (1_900_000_000 % 86400) + 2 * 3600      # 03:00 Paris
full_day = [{"t": NIGHT - 60 * i, "agenda_key": "strategy:%d" % i, "main": True} for i in range(1, 30)]
d = {"sessions": [{"t": NIGHT - 180, "main": True}] + full_day, "agenda_seen": {}}
W._last_main = lambda dd: NIGHT - 180
p = W.agenda_pick(NIGHT, d)
check("lead goes with jobs+desk closed, no room, day full, night, 3 min gap", bool(p) and p.get("agenda_key") == "apply:demand:at://x"
      and p.get("lane") == "leads")
W._last_main = lambda dd: NIGHT - 60
check("not within the 2 min breath", W.agenda_pick(NIGHT, d) is None)
W._last_main = lambda dd: NIGHT - 180
shut["leads"] = True
check("leads own ceiling reached -> waits", W.agenda_pick(NIGHT, d) is None)
shut.update(jobs=False, desk=False, leads=False)
SG.work_room = lambda *a, **k: {"usd": 20.0, "steps": 400, "back_s": 0}
d2 = {"sessions": [{"t": NIGHT - 3 * 3600, "main": True}], "agenda_seen": {}}
W._last_main = lambda dd: NIGHT - 3 * 3600
DAY = NIGHT + 10 * 3600
p2 = W.agenda_pick(DAY, d2)
check("daytime, room open: the lead is still first", bool(p2) and p2.get("agenda_key") == "apply:demand:at://x")
# 5. many offers a day, but one per person (12-18 owner: "as many as possible ... not many offer per person")
import kino_income as KI      # noqa: E402
KI._door_open = lambda o: True   # 12-23 b: this suite tests daily limits, not the confirmed-request door (own test in 1223e)
T0 = 1_900_000_000.0


def opp(i, who, status="lead_act", ev=1.0, applied=0.0):
    return {"id": "o%d" % i, "status": status, "first": T0 - 600, "applied": applied, "title": "req %d" % i, "url": "u%d" % i,
            "src": "demand_bsky", "extra": {"contact": who, "channel": "bsky_reply"}, "cash_ev": {"ev_usd": ev}}


OPPS = {o["id"]: o for o in [opp(i, "@p%d.test" % i, ev=i) for i in range(1, 41)]
        + [opp(50, "@p1.test", ev=99), opp(51, "@old.test", status="applied", applied=T0 - 3600), opp(52, "@old.test", ev=50)]}
KI._j = lambda: {"opps": OPPS}
items = KI.act_items(now=T0)
ids = [x["id"] for x in items]
check("more than 3 offers a day", len(items) == KI.APPLY_PER_DAY - 1 and KI.APPLY_PER_DAY >= 20)
check("same person, several requests: all may go (no person limit)", KI.PERSON_DAYS == 0 and "o50" in ids and "o52" in ids)
KI.PERSON_DAYS = 7
ids7 = [x["id"] for x in KI.act_items(now=T0)]
check("with a person limit set: their best request only", "o50" in ids7 and "o1" not in ids7 and "o52" not in ids7)
print("%d/%d PASS" % (ok, ok + fail))
sys.exit(1 if fail else 0)
