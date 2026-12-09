"""2026-12-09 (owner: "the professional circle runs by itself"): agenda rows for every station, the desk taking the top
item (paced per item, capacity first), the cheap moves between stations (refresh) and his own strategy review.
Offline: synthetic data only, temp stores, own locks, no model call (robot_warm refuses; the strategy model is a stub),
time.time never patched, no live lease (session() itself takes the live lane lease, so it is only read here)."""
import os, sys, tempfile, time, json, types, inspect
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
T = tempfile.mkdtemp(prefix="kcircle_")
for _m, _attrs in (("kino_report", {"maybe_send": lambda *a, **k: None}), ("kino_body", {"sense": lambda *a, **k: {}})):
    _f = types.ModuleType(_m)                                  # due() must never send a real report or read the machine
    for k, v in _attrs.items():
        setattr(_f, k, v)
    sys.modules[_m] = _f
import robot_warm as RW
def _no_model(*a, **k):
    raise AssertionError("a real model call in a test")
RW.ask_json = RW.ask_text = _no_model
import kino_state
_X = kino_state.xlock
import kino_work as KW, kino_agenda as KAG, kino_strategy as KS, kino_income as KI, kino_calib as C
import kino_register as KR, kino_sales as S, kino_commit as KC, kino_missions as KM, kino_bounty as KB, kino_spend_guard as SG
KW._LK = _X("kctest_circle_w"); KS._LK = _X("kctest_circle_s"); KR._LK = _X("kctest_circle_r"); KC._LOCK = _X("kctest_circle_c")
for _n in ("_LOCK", "_LK"):
    if hasattr(KM, _n):
        setattr(KM, _n, _X("kctest_circle_m"))
P = lambda n: os.path.join(T, n)
KW.STORE, KS.STORE, KS.LOG, KI.STORE, KI.MAIL, C.STORE = P("w.json"), P("s.json"), P("s.log"), P("i.json"), P("mail.json"), P("c.json")
KR.DEALS, S.STORE, S.OPTOUT, KC.LEDGER, KM.STORE, KAG.DATES = P("d.json"), P("p.json"), P("o.json"), P("l.json"), P("m.json"), P("dates.json")
KC.WORK_LOG = P("work.log")
for p, v in ((KM.STORE, {"missions": []}), (KC.LEDGER, {"items": []}), (KR.DEALS, {"deals": []}), (S.STORE, {"items": []}),
             (KI.MAIL, {"received": [], "sent": []})):
    json.dump(v, open(p, "w"))
MAIL = {"received": [], "sent": []}
def mail():
    json.dump(MAIL, open(KI.MAIL, "w"))
def turns():
    t = {}
    for box, i in (("received", 0), ("sent", 1)):
        for x in MAIL[box]:
            a = (x["from"] if i == 0 else x["to"]).lower()
            r = t.setdefault(a, [0.0, 0.0]); r[i] = max(r[i], x["t"])
    return t
KAG._turns = turns                                             # the mailbox, from the synthetic one
KB.agenda = lambda now=None: []
KB.desk_task = lambda: None
ROOM = {"closed": False, "steps": 100}
SG.closed = lambda lane, payer="plan": ROOM["closed"]
SG.work_room = lambda: {"usd": 5.0, "steps": ROOM["steps"], "back_s": 0}
KW.hunt_paused = lambda: False
N = [0]
def ok(c, what):
    N[0] += 1
    print(("  ok    " if c else "  FAIL  ") + what)
    if not c:
        sys.exit(1)
now = time.time()
D = 86400
A, B, Cc = "kctest-a@example.invalid", "kctest-b@example.invalid", "kctest-c@example.invalid"

# --------------------------------------------------------------------------- 1. every station has a row
KI._mut(lambda d: d["opps"].update({
    "kctest_l1": {"id": "kctest_l1", "src": "kctest_board", "title": "KCTEST need a booking page", "status": "answered", "applied": now - 3 * D,
                  "extra": {"contact": A}, "first": now - 4 * D},
    "kctest_l2": {"id": "kctest_l2", "src": "kctest_board", "title": "KCTEST needs a signed contract", "status": "lead_owner", "first": now - D,
                  "extra": {}}}))
MAIL["sent"].append({"to": A, "t": now - 3 * D}); MAIL["received"].append({"from": A, "t": now - 3600}); mail()
json.dump({"deals": [
    {"id": "kd1", "name": "KCTEST One", "status": "accepted", "price": 200, "currency": "EUR", "ref": B, "t": now - D, "acceptance": {"q": "yes"}},
    {"id": "kd2", "name": "KCTEST Two", "status": "delivered", "price": 150, "currency": "EUR", "ref": B, "t": now - D},
    {"id": "kd3", "name": "KCTEST Three", "status": "invoiced", "price": 150, "currency": "EUR", "ref": Cc, "t": now - 9 * D,
     "pay_url": "https://example.invalid/pay", "history": [[now - 4 * D, "delivered", "invoiced"]]},
    {"id": "kd4", "name": "KCTEST Four", "status": "invoiced", "price": 150, "currency": "EUR", "ref": "kctest-d@example.invalid",
     "t": now - 2 * D, "pay_url": "https://example.invalid/pay", "history": [[now - D, "delivered", "invoiced"]]},
    {"id": "kd5", "name": "KCTEST Five", "status": "paid", "work": "active", "price": 90, "currency": "EUR", "ref": B, "t": now - D},
    {"id": "kd6", "name": "KCTEST Six", "status": "invoiced", "price": 90, "currency": "EUR", "ref": B, "t": now - D, "disputed": True},
    {"id": "kd7", "name": "KCTEST Seven", "status": "cancelled", "price": 90, "currency": "EUR", "ref": B, "t": now - D}]}, open(KR.DEALS, "w"))
json.dump({"missions": [{"id": "mkctest01", "uid": "kctest991", "cid": "c1", "what": "KCTEST a page", "status": "open", "next_t": now - 60,
                         "by": now + 3600}]}, open(KM.STORE, "w"))
R, blind = KAG.items(now)
by = {r["key"]: r for r in R}
ok(all(set(("act", "key", "sig")) <= set(r) for r in R), "every row says who can act, a stable key and how it looks now")
ok(by.get("lead:kctest_l1", {}).get("kind") == "customer" and by["lead:kctest_l1"]["act"] is True,
   "a public-request lead that answered him is a customer to answer (it reached no list before)")
ok(by.get("owner:leads", {}).get("act") == "owner", "leads only Matsy can take are an owner item")
ok(by["deal:kd1"]["kind"] == "money" and "next stage" in by["deal:kd1"]["why"] and by["deal:kd1"]["act"] is True,
   "an accepted deal shows the next delivery stage it misses")
ok("paylink" in by["deal:kd2"]["next"] and by["deal:kd2"]["act"] is True, "delivered with no payment asked -> send the payment link")
ok(by["deal:kd3"]["act"] is True and "reminder" in by["deal:kd3"]["next"], "a payment link quiet for 4 days -> one friendly reminder")
ok(by["deal:kd4"]["act"] is False, "a payment link sent yesterday -> wait")
ok(by["deal:kd5"]["kind"] == "owed" and by["deal:kd5"]["act"] is True, "paid with the work not completed -> owed")
ok(by["deal:kd6"]["act"] == "owner", "a dispute is the owner's")
ok("deal:kd7" not in by, "a cancelled deal asks nothing")
ok(by.get("owed:mkctest01", {}).get("job") is True, "a member's job stays with the missions lane")
ok(not blind, "every store read (%s)" % blind)
ok(R[0]["kind"] == "customer", "a customer who wrote comes first")

# --------------------------------------------------------------------------- 2. the desk takes the top item, paced per item
json.dump({"sessions": []}, open(KW.STORE, "w"))
day = now - now % D + 11 * 3600                              # 12:00 France, today
nt = KW.agenda_pick(day)
ok(nt and nt["agenda_key"] == "lead:kctest_l1" and nt["care"] == "agenda", "the top actionable item becomes a session (care agenda)")
ok("never mine" in nt["do"] and "ask Matsy" in nt["do"], "his task keeps money, signatures and commitments for Matsy")
ok("agenda" in KW.OWN_CARES, "an agenda session has the authority of his own free choice, no more")
KW._agenda_mark(nt, day)
KW._mut(lambda d: d["sessions"].append({"t": day, "care": "agenda", "agenda_key": nt["agenda_key"]}))
ok(KW.agenda_pick(day + 300) is None, "never two sessions closer than the gap")
nt2 = KW.agenda_pick(day + 1000)
ok(nt2 and nt2["agenda_key"] != "lead:kctest_l1", "the same unchanged item does not come back before its retry time")
MAIL["received"].append({"from": A, "t": max(now, day) + 900}); mail()
KW._AGC["t"] = 0
ok(KW.agenda_pick(day + 1000)["agenda_key"] == "lead:kctest_l1", "...but it does at once when something changed (they wrote again)")
def seen(key, n, t):
    sig = next(r["sig"] for r in KAG.items(day)[0] if r["key"] == key)
    KW._mut(lambda d: d.setdefault("agenda_seen", {}).__setitem__(key, {"t": t, "sig": sig, "n": n}))
    KW._AGC["t"] = 0
seen("lead:kctest_l1", 3, day - D)
n4 = KW.agenda_pick(day + 1000)
ok(n4["agenda_key"] == "lead:kctest_l1" and "WHAT BLOCKS IT" in n4["do"], "the last try on an unchanged item looks for what blocks it")
seen("lead:kctest_l1", 4, day - D)
ok(KW.agenda_pick(day + 1000)["agenda_key"] != "lead:kctest_l1", "after that it waits for a change (no endless repeat)")
seen("owner:leads", 1, day - 30 * D)
ok((KW.agenda_pick(day + 1000) or {}).get("agenda_key") != "owner:leads", "an owner item is asked once per change")
ROOM["closed"] = True
ok(KW.agenda_pick(day + 1000) is None, "no room in the guard -> no agenda session")
ROOM["closed"], ROOM["steps"] = False, 3
ok(KW.agenda_pick(day + 1000) is None, "the jobs room left is kept for the work he owes people")
ROOM["steps"] = 100
night = day - 8 * 3600                                         # 04:00 France
KW._mut(lambda d: d.__setitem__("sessions", []))
KW._AGC["t"] = 0
nn = KW.agenda_pick(night)
ok(nn is None or any(r["key"] == nn["agenda_key"] and r["kind"] in ("customer", "owed") for r in KAG.items(night)[0]),
   "at night only customers and owed work")
KW._mut(lambda d: d.__setitem__("agenda_seen", {}))
KW._AGC["t"] = 0
_CB = []
_cb0, KW._circle_bg = KW._circle_bg, lambda t: _CB.append(t)    # its thread takes a live lease: not in a test
ok(KW.due("kino", {}, day) is True, "his desk tick starts it (no midnight, no daily cycle)")
ok(_CB == [day], "every desk tick also moves items between stations and checks his strategy")
KW._circle_bg = _cb0
src = inspect.getsource(KW.session)
ok("agenda_pick(t0)" in src and 'bool((nt or {}).get("agenda_key"))' in src, "the session takes the agenda first and keeps it through the desk pause")

# --------------------------------------------------------------------------- 3. the moves between stations (refresh)
KI._mut(lambda d: d["opps"].update({
    "kctest_l3": {"id": "kctest_l3", "src": "kctest_board", "work_kind": "web", "title": "KCTEST l3", "status": "lead_act", "judged": now - 7200,
                  "first": now - 7200, "extra": {"contact": "kctest-e@example.invalid"}},
    "kctest_l4": {"id": "kctest_l4", "src": "kctest_board", "work_kind": "web", "title": "KCTEST l4", "status": "applied", "applied": now - 31 * D,
                  "first": now - 32 * D, "extra": {"contact": "kctest-f@example.invalid"}},
    "kctest_l5": {"id": "kctest_l5", "src": "kctest_board", "work_kind": "web", "title": "KCTEST l5", "status": "answered", "applied": now - 9 * D,
                  "first": now - 10 * D, "extra": {"contact": B}}}))
MAIL["sent"].append({"to": "kctest-e@example.invalid", "t": now - 600}); mail()
KAG._RF["t"] = 0
out = KAG.refresh(now)
o = KI._j()["opps"]
ok(o["kctest_l3"]["status"] == "applied", "an offer he just sent is 'applied' at once (no second offer to the same lead)")
cal = C._j().get("out") or {}
st = lambda oid: [s["stage"] for s in (cal.get(oid) or {}).get("stages") or []]
ok("applied" in st("kctest_l3"), "...and calibration knows it")
ok(st("kctest_l4") == ["abandoned"], "an offer unanswered for a month is recorded as abandoned")
ok("accepted" in st("kctest_l5") and "paid" in st("kctest_l5"), "a lead that became a paid deal is recorded accepted and paid")
ok([s for s in cal["kctest_l5"]["stages"] if s["stage"] == "paid"][0]["ref"].startswith("deal:"), "a payment is recorded with its register reference")
KAG._RF["t"] = 0
KAG.refresh(now + 10)
cal = C._j().get("out") or {}
ok(st("kctest_l4") == ["abandoned"] and st("kctest_l5").count("paid") == 1, "each outcome is recorded once")
ok(KAG.refresh(now + 20) is None, "and it is throttled")

# --------------------------------------------------------------------------- 4. his own strategy review
json.dump({"items": [{"id": "kp%d" % i, "name": "KCTEST biz %d" % i, "country": "FR" if i < 8 else "BE", "stage": "contacted",
                      "sent": [{"t": now - D}], "history": []} for i in range(9)]}, open(S.STORE, "w"))
json.dump({"deals": []}, open(KR.DEALS, "w"))
KI._mut(lambda d: d.__setitem__("opps", {}))
json.dump({}, open(C.STORE, "w"))
F = KS.funnel(now)
ok(F["channels"]["cold_email/FR"]["sent"] == 8 and F["channels"]["cold_email/BE"]["sent"] == 1, "the funnel counts real sends per channel")
ok(not KS.review_due(F, KS._load(), now), "9 outcomes: too few for a first look")
CALLS = []
ANS = {"read": "KCTEST 10 cold emails, no answer.", "hypotheses": [
    {"area": "communication", "hypothesis": "h1", "change": "c1", "channel": "cold_email/FR", "measure": "answers", "size": 5,
     "max_days": 10, "stop_rule": "1 answer in 5 = worked", "first_step": "prepare a short demo page"},
    {"area": "pricing", "hypothesis": "h2", "change": "c2", "channel": "cold_email/BE", "measure": "quotes", "size": 5, "max_days": 10,
     "stop_rule": "s2", "first_step": ""},
    {"area": "channel", "hypothesis": "h3", "change": "c3", "channel": "new:ads", "measure": "leads", "size": 5, "max_days": 10,
     "stop_rule": "s3", "first_step": "", "needs_owner": "a paid ad budget"},
    {"area": "market", "hypothesis": "h4", "change": "c4", "channel": "cold_email/US", "size": 5}]}
KS.ASK = lambda system, user: (CALLS.append((system, user)), ANS)[1]
json.dump({"items": [{"id": "kp%d" % i, "name": "KCTEST biz %d" % i, "country": "FR" if i < 8 else "BE", "stage": "contacted",
                      "sent": [{"t": now - D}], "history": []} for i in range(10)]}, open(S.STORE, "w"))
did = KS.tick(now, force=True)
st_ = KS._load()
ok(did == ["review"] and len(CALLS) == 1, "10 outcomes: one review, one model call")
ok("cold_email/FR | 8" in CALLS[0][1], "the model reads the real numbers")
ok([e["id"] for e in st_["experiments"]] == ["S1", "S2", "S3"], "1-3 hypotheses (a 4th is ignored)")
ok([e["status"] for e in st_["experiments"]] == ["running", "running", "owner"], "real money in an experiment -> owner item, never his")
rows = {r["key"]: r for r in KS.agenda_rows(now)}
ok(rows["strategy:S1"]["kind"] == "strategy" and rows["strategy:S1"]["act"] is True and rows["strategy:S2"]["act"] is False,
   "a running experiment is on his agenda (acted on when it has a first step)")
ok(rows["strategy:S3"]["kind"] == "owner" and rows["strategy:S3"]["act"] == "owner", "the owner part is an owner item")
ok(any(r["key"] == "strategy:S1" for r in KAG.items(now)[0]), "...inside the work agenda")
ok("S1" in KS.block() and "KCTEST 10 cold emails" in KS.block(), "his mind reads the last review and what he tests")
ok(KS.tick(now + 60, force=True) == [] and len(CALLS) == 1, "no second review right after (new outcomes and time first)")
json.dump({"items": [{"id": "kp%d" % i, "name": "KCTEST biz %d" % i, "country": "FR" if i < 14 else "BE", "stage": "contacted",
                      "sent": [{"t": now}], "history": []} for i in range(15)]}, open(S.STORE, "w"))
VER = {"verdict": "failed", "why": "KCTEST 0 answers in 6", "keep": "stop c1"}
KS.ASK = lambda system, user: (CALLS.append((system, user)), VER if "stop rule you set" in system else ANS)[1]
did = KS.tick(now + 120, force=True)
e1 = next(e for e in KS._load()["experiments"] if e["id"] == "S1")
ok(did == ["eval S1"] and e1["status"] == "done" and e1["verdict"]["verdict"] == "failed", "size reached -> judged against its own stop rule")
ok("stop c1" in KS.block(), "the verdict is kept and shown")
KS.ASK = lambda system, user: {"verdict": "great!!"}
KS._mut(lambda d: d["experiments"][1].__setitem__("t", now - 30 * D))
ok(KS.tick(now + 180, force=True) == [] and KS._load()["experiments"][1]["status"] == "running", "an unusable verdict decides nothing")
KS.ASK = None
ROOM["closed"] = True
ok(KS._ask("x", "y") is None, "no room in the guard -> no model call at all")
ROOM["closed"] = False
ok(json.load(open(KS.STORE))["last"]["outcomes"] == 10, "the store keeps where the last review stood")

print("RESULT OK (%d ok, 0 fail)" % N[0])
