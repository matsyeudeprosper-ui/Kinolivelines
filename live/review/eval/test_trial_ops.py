"""test_trial_ops.py (2026-12-09, trial review #1-#7) - offline, synthetic data, temp stores, own locks, no model call, no
network, never the live json files, never the real Bridge or KinoliveLines repo pushed.
  1. agenda: professional kinds go by (and are booked to) the jobs lane; optional ones by the desk lane
  2. capacity "on": an unknown size / unmeasurable room is never a silent yes - pending + "confirm shortly" + re-check
  3. paid / committed jobs: pre-check holds the room BEFORE the yes; the card's job takes the same hold over
  4. fixed costs: net before / after fixed, placeholders marked UNCONFIRMED
  5. interventions found automatically: commits, restarts, config edits, unexplained emails, stamped writes
  6. publish: only the two report paths, never force, nothing when unchanged, refuses KinoliveLines (temp repo + bare remote)
  7. deployment ledger: deploy / measured / epoch / affected work / unlogged deploys"""
import inspect, io, json, os, shutil, subprocess, sys, tempfile, time, types
ROBOTS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
sys.path.insert(0, ROBOTS)
os.environ.pop("KINO_LANE", None)
T = tempfile.mkdtemp(prefix="ktops_")
GD = os.path.join(T, "g")
os.makedirs(GD)
_X = __import__("kino_state").xlock

import robot_warm as RW                         # no model call anywhere in this test


def _no_model(*a, **k):
    raise RuntimeError("model down (test)")


for _n in dir(RW):
    if _n.startswith("ask") and callable(getattr(RW, _n)):
        setattr(RW, _n, _no_model)

import kino_spend_guard as G
import kino_missions as KM
import kino_work as KW
import kino_commit as KC

G.HERE, G.STATE, G.CFG = GD, os.path.join(GD, "g.json"), os.path.join(GD, "cfg.json")
for n in ("LIMITS_FILE", "RES_FILE", "CAP_FILE", "SHADOW_LOG", "COSTS"):
    setattr(G, n, None)
G._lock = lambda: G._LOCAL
KM._LK = _X("kctest_tops_m")
KM.HERE, KM.STORE, KM.OUTBOX = T, os.path.join(T, "kino_missions.json"), os.path.join(T, "out.json")
FB = []
KM.feedback = lambda uid, text: FB.append((uid, text))
KM._know_it = lambda *a, **k: None
KM._name_it = lambda *a, **k: None
KM._alike = lambda a, b, bar: a == b
KM.PENDING_WAIT = (3600, 3600, 3600)            # its own re-check thread never fires during the test

OK = [0]


def ok(c, what):
    OK[0] += 1
    print(("  ok    " if c else "  FAIL  ") + what)
    if not c:
        print("RESULT FAIL (%d ok, 1 fail)" % (OK[0] - 1))
        sys.exit(1)


READ = {"WEATHER": {"kind": "quick", "complexity": 0.5, "deps": 0, "verify": "light"},
        "SITE": {"kind": "website", "complexity": 0.5, "deps": 0, "verify": "strict"}}


def brain(s, u):
    for k, v in READ.items():
        if k in u:
            return dict(v)
    raise RuntimeError("model down")


def setup(mode, day_usd):
    for f in os.listdir(GD):
        os.remove(os.path.join(GD, f))
    json.dump({"capacity_mode": mode, "capacity": {"learn_every_s": 10 ** 7}}, open(G.CFG, "w"))
    G._LEARN["mem"] = None
    json.dump({"t": time.time(), "5h": 1.0, "24h": day_usd, "7d": day_usd * 7, "runaway": 99.0, "normal_24h": 1.0, "u7_at": 0.0,
               "n": {}, "src": {}}, open(G._f("CAP_FILE"), "w"))
    json.dump({"missions": []}, open(KM.STORE, "w"))
    KM._HIST["t"] = 0
    KM._OFFERS.clear()
    del FB[:]


ok(KM._guard_ok() and G._f("RES_FILE").startswith(GD), "the guard and the job store are temp files")

# ------------------------------------------------------------------------------------------------------------- 1. agenda lane
print("1. agenda: professional items on the jobs lane")
ok(all(KW.agenda_lane(k) == "jobs" for k in ("customer", "owed", "money", "deadline", "follow", "apply", "bounty")),
   "customer / owed / money / deadline / follow / apply / bounty -> jobs lane")
ok(KW.agenda_lane("strategy") == "desk" and KW.agenda_lane("owner") == "desk", "strategy / owner stay on the desk lane")
ok(G.lane_of("kino_work:desk", "", job=KW.agenda_job({"agenda_key": "c:client-x", "agenda_kind": "customer"})) == "jobs",
   "a customer session's model calls are booked to the jobs lane")
# 12-18: answering a LEAD has its own protected share (leads_usd_day), apart from work for clients
ok(G.lane_of("kino_work:desk", "", job=KW.agenda_job({"agenda_key": "lead:x", "agenda_kind": "customer"})) == "leads",
   "answering a lead is booked to the leads lane")
ok(KW.agenda_job({"agenda_key": "s:x", "agenda_kind": "strategy"}) == "" and KW.agenda_job({"agenda_kind": "customer"}) == "",
   "a strategy session (or no agenda item) keeps the desk booking")
ok("agenda_job(rec)" in inspect.getsource(KW.session), "session() sets the job tag from the agenda item")
ROWS = [{"act": "work", "key": "strat:kctest", "kind": "strategy", "what": "my review", "sig": "a"},
        {"act": "work", "key": "lead:kctest", "kind": "customer", "what": "a synthetic lead", "sig": "b"}]
SHUT = {"jobs": False, "leads": False, "desk": True}
_c0, _w0, _r0 = G.closed, G.work_room, KW._agenda_rows
G.closed = lambda lane, payer="plan": SHUT.get(lane, False)
G.work_room = lambda: {"usd": 5.0, "steps": 100, "back_s": 0}
KW._agenda_rows = lambda now: list(ROWS)
noon = time.mktime(time.strptime("2026-12-09 12:00", "%Y-%m-%d %H:%M")) - time.timezone
p = KW.agenda_pick(noon, d={"sessions": []})
ok(p and p["agenda_key"] == "lead:kctest" and p["lane"] == "leads" and p["agenda_kind"] == "customer",
   "desk room used up: the optional item is skipped, the customer item still goes (a lead: its own leads lane, 12-18)")
SHUT.update(jobs=True, leads=True, desk=False)
p = KW.agenda_pick(noon, d={"sessions": []})
ok(p and p["agenda_key"] == "strat:kctest" and p["lane"] == "desk", "jobs + leads lanes shut: only the optional item (desk) can go")
SHUT.update(jobs=True, leads=True, desk=True)
ok(KW.agenda_pick(noon, d={"sessions": []}) is None, "all shut: nothing")
G.closed, G.work_room, KW._agenda_rows = _c0, _w0, _r0

# ---------------------------------------------------------------------------------------------------- 2. pending, never a guess
print("2. capacity on: no silent yes on a guess")
J0 = lambda u, c, t: None
GW = lambda u: (True, "")
setup("on", 100.0)
a = KM.admit("kctest801", "c1", "please do the thing for me", judge=J0, goodwill=GW, ask=brain)
ok(not a["ok"] and a.get("pending") and not KM._load()["missions"], "size unread: NO job opened on the big default")
ok(a["offer"].get("confirm_soon") and "confirm" in a["why"] and "never a yes" in a["why"], "the reply is told: I will confirm the time shortly")
ok(FB and "within 10 minutes" in FB[-1][1] and "must NOT say yes" in FB[-1][1], "his journal says the same")
P = KM.pending_for("kctest801")
ok(len(P) == 1 and P[0]["next_t"] > time.time() + 60, "queued as pending, re-checked within minutes")
n_fb = len(FB)
a2 = KM.admit("kctest801", "c1", "please do the thing for me", judge=J0, goodwill=GW, ask=brain)
ok(a2.get("pending") and a2["key"] == a["key"] and len(FB) == n_fb and len(KM.pending_for()) == 1, "asked again: same pending, said once")
e = KM.estimate("WEATHER in Lyon today", ask=brain)
r = KM.recheck_pending(time.time(), only=a["key"], est=e)
M = KM._load()["missions"]
ok(r and r[0][1] == M[0]["id"] and not KM.pending_for(), "re-check: sized and fitting -> the job opens, pending cleared")
ok("CONFIRMED" in FB[-1][1] and G.mission_status(M[0]["id"]), "his journal gets the confirmed time; the room is held")
setup("on", 100.0)
a = KM.admit("kctest802", "c1", "another vague thing", judge=J0, goodwill=GW, ask=brain)
for i in range(len(KM.PENDING_WAIT) + 1):
    KM._mut(lambda d: [p.update(next_t=0, claim=0) for p in d.get("pending") or []])
    r = KM.recheck_pending(time.time() + 1)
ok(r and r[0][1] == "safe time" and not KM.pending_for() and not KM._load()["missions"],
   "still unreadable after the last try: no job, a SAFE later time instead")
ok("safely promise" in FB[-1][1] and "never the time they first asked" in FB[-1][1], "his journal: the safe time, never the first time")
of = KM._offer_get("kctest802", "c1")
ok(of and of["later_by"] >= time.time() + 72 * 3600 - 5, "the safe time is at least the unknown-size default (72 h)")
setup("on", 100.0)
_room0 = KM._room
KM._room = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("guard down"))
a = KM.admit("kctest803", "c1", "SITE: a page for my shop", judge=J0, goodwill=GW, ask=brain)
ok(a.get("pending") and "could not be measured" in a["why"] and not KM._load()["missions"], "room unmeasurable: pending too, not a yes")
KM._room = _room0
for mode in ("shadow", "off"):
    setup(mode, 100.0)
    a = KM.admit("kctest804", "c1", "a vague thing in %s" % mode, judge=J0, goodwill=GW, ask=brain)
    ok(a["ok"] and a["mid"] and not a.get("pending"), "%s mode unchanged: the job opens as before" % mode)

# ------------------------------------------------------------------------------------------------- 3. pre-check before the yes
print("3. paid / committed: checked and held BEFORE the yes")
ok(KM.quote_what("45 € | SITE logo page | geste") == (45.0, "SITE logo page", False), "#prix text read like the app's card")
ok(KM.quote_what("annuler") is None and KM.quote_what("30 | WEATHER watch | mensuel")[2] is True, "cancel / monthly read")
setup("on", 100.0)
pc = KM.precheck_quote("kctest805", "120 € | SITE: rebuild my salon's website", cid="c5", ask=brain)
hold = G.mission_status("pre_" + str(pc.get("key")))
ok(pc["ok"] and pc["key"] and hold and hold.get("expires") and hold["expires"] <= time.time() + KM.PRE_HOLD_S + 2,
   "it fits: its room is HELD now (a pre-check hold that goes by itself in 30 min)")
pc2 = KM.precheck_quote("kctest805", "120 € | SITE: rebuild my salon's website", cid="c5", ask=brain)
ok(pc2["key"] == pc["key"] and len([m for m in G.mission_status() if str(m).startswith("pre_")] if isinstance(G.mission_status(), dict) else []) <= 1,
   "checked again before the card: the same answer, no second hold")
ok(KM.precheck_bind(pc["key"], "kcref805"), "the card is bound to it")
hold = G.mission_status("pre_" + pc["key"])
ok(hold and hold["expires"] > time.time() + 47 * 3600, "...and its hold now waits 48 h for the payment")
mid = KM.create("kctest805", "c5", "SITE: rebuild my salon's website", ref="kcref805", eur=120.0, paid=True)
m = KM.get(mid)
rs = G.mission_status(mid)
ok(mid and (m.get("cap") or {}).get("kind") == "website", "the paid card's job opens with the pre-checked size")
ok(rs and not rs.get("expires") and not G.mission_status("pre_" + pc["key"]), "it took the same hold over (no second reservation)")
ok(abs(rs["total"] - hold["total"]) < 0.05, "same room (%.2f USD)" % rs["total"])
setup("on", 0.5)
pc = KM.precheck("kctest806", "WEATHER in Lyon today", price=20, cid="c6", ask=brain)
ok(not pc["ok"] and "no work room" in pc["why"] and not G.mission_status(), "it does not fit: refused BEFORE the card, nothing held")
ok(KM._offer_get("kctest806", "c6"), "the later time is kept for when they say yes to it")
setup("on", 100.0)
pc = KM.precheck("kctest807", "a vague paid thing", price=50, deadline=time.time() + 3600, cid="c7", ask=brain)
ok(not pc["ok"] and "cannot size" in pc["why"], "size unread with a date asked: no yes to their date")
KM._room = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("guard down"))
pc = KM.precheck("kctest808", "SITE: page", price=50, cid="c8", ask=brain)
KM._room = _room0
ok(not pc["ok"] and pc["offer"].get("confirm_soon"), "room unmeasurable: no card, confirm shortly")
pc = KM.precheck("kctest809", "WEATHER watch for me", repeat_h=24, cid="c9", ask=brain)
ok(pc["ok"] and pc["est"]["kind"] == "watch" and G.mission_status("pre_" + pc["key"]), "a recurring watch: one round held before the yes")
setup("shadow", 0.5)
pc = KM.precheck("kctest810", "WEATHER in Lyon today", price=20, ask=brain)
ok(pc["ok"] and not G.mission_status(), "shadow: never blocks, nothing held")
setup("on", 100.0)
ok(G.mission_reserve("pre_kcx", exec_usd=0.1, deadline=time.time() + 9999, expires=time.time() - 1)[0], "a hold with a past expiry...")
ok(not G.mission_status("pre_kcx"), "...is closed by itself (expired)")
ok(G.mission_reserve("kcold", exec_usd=0.1, deadline=time.time() + 9999)[0] and G.mission_rename("kcold", "kcnew")
   and G.mission_status("kcnew") and not G.mission_status("kcold"), "mission_rename moves a hold")
src = inspect.getsource(KC)
ok("KMc.admit(" in src and "KMc.create(uid, cid, x[\"what\"]" not in src, "a spoken promise becomes a job only through admit (the door)")

# --------------------------------------------------------------------------------------------- kino_trial in a temp world
import kino_trial as KT
import kino_register as KR
W = os.path.join(T, "world")
HERE = os.path.join(W, "live", "robots")
os.makedirs(HERE)
REPO = W
OUTD = os.path.join(T, "out")


def git(args, cwd):
    p = subprocess.run(["git"] + list(args), cwd=cwd, capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, (args, p.stderr)
    return p.stdout.strip()


git(["init", "-q"], W)
open(os.path.join(W, "a.txt"), "w").write("x")
git(["add", "a.txt"], W)
git(["-c", "user.name=kctest", "-c", "user.email=kctest@example.invalid", "commit", "-q", "-m", "kctest change"], W)
SHA = git(["rev-parse", "HEAD"], W)
KT.HERE, KT.LIVE, KT.REPO = HERE, os.path.join(W, "live"), REPO
KT.FIXED, KT.WATCH, KT.DEPLOYS, KT.TLOG = (os.path.join(HERE, n) for n in ("kino_fixed_costs.json", "kino_trial_watch.jsonl",
                                                                            "kino_deploys.jsonl", "kino_trial.log"))
KT.INTERVENTIONS, KT.OUT, KT.BRIDGE = os.path.join(HERE, "kino_interventions.jsonl"), OUTD, os.path.join(T, "nobridge")
KR.payouts = lambda platform=None: []
DAY = time.strftime("%Y-%m-%d", time.gmtime())
NOW = time.time()


def wj(name, d):
    json.dump(d, open(os.path.join(HERE, name), "w", encoding="utf-8"))


print("4. fixed costs")
F = KT.fixed_costs()
ok(F["missing"] and F["unconfirmed"] and F["daily"] == round(F["monthly"] / 30, 2), "no file: built-in placeholders, all UNCONFIRMED")
wj("kino_fixed_costs.json", {"currency": "USD", "items": [{"name": "kc plan", "monthly": 90.0, "placeholder": True, "confirmed": False},
                                                          {"name": "kc box", "monthly": 30.0, "confirmed": True}]})
F = KT.fixed_costs()
ok(F["monthly"] == 120.0 and F["daily"] == 4.0 and F["unconfirmed"] == ["kc plan"], "120 a month = 4.00 a day; only the placeholder unconfirmed")
wj("kino_deals.json", {"deals": [{"id": "kcd1", "status": "paid", "currency": "USD", "price": 50,
                                  "payments": [{"t": NOW - 60, "kind": "payment", "gross": 50.0, "net": 48.0, "currency": "USD"}]}]})
with io.open(os.path.join(HERE, "brain_costs.jsonl"), "w", encoding="utf-8") as f:
    f.write(json.dumps({"t": NOW - 30, "usd": 1.5, "m": "openai:gpt", "api": True}) + "\n")
    f.write(json.dumps({"t": NOW - 30, "usd": 3.0, "m": "sonnet"}) + "\n")
wj("kino_income.json", {"ledger": [{"t": NOW - 20, "kind": "expense", "real": True, "amount": 2.0, "currency": "USD"}]})
V = KT.net_view(DAY)["day"]
ok(V["received"] == 48.0 and V["variable"] == 3.5 and V["fixed"] == 4.0, "received 48, variable cash 3.50 (API 1.50 + expense 2), fixed 4")
ok(V["net_before_fixed"] == 44.5 and V["net_after_fixed"] == 40.5 and V["plan_equivalent"] == 3.0, "net before 44.50, after 40.50; plan use apart")
txt = "\n".join(KT._net(DAY))
ok("UNCONFIRMED" in txt and "FOR THE OWNER" in txt and "kc plan" in txt, "the report marks the placeholder and lists it for the owner")

print("5. interventions found automatically")
ok(KT.kino_owned({"proc": "kino_worker.py"}) and KT.kino_owned({"user": "kino"}) and KT.kino_owned({"lane": "operations"})
   and not KT.kino_owned({"proc": "manual.py", "user": "Administrator"}), "his processes / his account / his workers' children = his")
ok(KT.watch_tick(NOW) == [], "first look: a snapshot only")
cfg = os.path.join(HERE, "kino_economy_config.json")
open(cfg, "w").write('{"a": 1}')
open(os.path.join(W, "live", "KCTEST.flag"), "w").write("1")
ev = KT.watch_tick(NOW + 5)
ok(sorted((e["file"], e["what"]) for e in ev) == [("live/KCTEST.flag", "created"), ("live/robots/kino_economy_config.json", "created")],
   "a config file and a flag file appearing are seen")
open(cfg, "w").write('{"a": 2}')
ev = KT.watch_tick(NOW + 10)
ok([e["what"] for e in ev] == ["edited"], "a config edit is seen (by its hash)")
ok(KT.watch_tick(NOW + 15) == [], "nothing changed: nothing")
open(os.path.join(HERE, "kino_one.log"), "w").write(time.strftime("%m-%d %H:%M:%S", time.gmtime(NOW - 100)) +
                                                     " - PIN warm process pinned at start (try 1)\n")
b = KT.note_boot(NOW - 50)
ok(b["head"] == SHA, "a process start notes the commit it runs")
B = KT.boots(DAY)
ok(len(B) == 2 and B[0]["who"].startswith("app"), "app start (its PIN line) + the noted start")
C = KT.commits(DAY)
ok(len(C) == 1 and C[0]["sha"] == SHA and C[0]["subject"] == "kctest change", "the day's commits read with git log")
wj("kino_mail.json", {"sent": [
    {"t": NOW - 40, "to": "kc1@example.invalid", "subject": "kc own", "proc": "kino_worker.py", "lane": "operations"},
    {"t": NOW - 39, "to": "kc2@example.invalid", "subject": "kc hand", "proc": "manual_send.py", "by": "kino_mail:send_now < <module>"},
    {"t": NOW - 38, "to": "kc3@example.invalid", "subject": "kc session"},
    {"t": NOW - 37, "to": "kc4@example.invalid", "subject": "kc nobody"}]})
wj("kino_work.json", {"sessions": [{"t": NOW - 200, "steps": [{"action": "outreach", "who": "kc3@example.invalid"}]}]})
ok(KT.stamp("deal edit", "kino_deals.json", where=HERE), "a write by a process that is not his is stamped")
KR._w(os.path.join(T, "kino_deals.json"), {"deals": []})
ok(os.path.exists(os.path.join(T, KT.PROV)), "kino_register stamps a deal edit beside the store it wrote")
A = KT.auto_interventions(DAY)
pro = " | ".join(s for _, s in A["professional"])
eng = " | ".join(s for _, s in A["engineering"])
ok("kc2@" in pro and "kc4@" in pro and "kc1@" not in pro and "kc3@" not in pro,
   "emails: his process / his session explain kc1, kc3; kc2 (a hand script) and kc4 (nothing) are flagged")
ok("deal edit by" in pro and len(A["professional"]) == 3, "the stamped deal edit is professional work done for him")
ok("git commit %s" % SHA[:8] in eng and "restart: app" in eng and "config edited: live/robots/kino_economy_config.json" in eng,
   "engineering apart: commit, restart, config edit")
txt = "\n".join(KT._auto(DAY))
ok("auto-detected, unconfirmed" in txt and "KPI" in txt and "must go to zero" in txt, "the report section: KPI + unconfirmed marks")

print("7. deployment ledger")
wj("kino_missions.json", {"missions": [{"id": "mkc0001", "status": "open", "paid": True}]})
U = KT.unlogged_deploys(DAY)
ok(any(u["commit"] == SHA for u in U), "a start on a commit not in the ledger = an UNLOGGED deploy")
ok(not KT.deploy("", "x", "y", "z")["ok"] and not KT.measured("abc", "r")["ok"], "missing commit / unknown deploy refused")
env = dict(os.environ, KINO_TRIAL_HOME=HERE, KINO_TRIAL_DIR=OUTD)
pr = subprocess.run([sys.executable, "-X", "utf8", os.path.join(ROBOTS, "kino_trial.py"), "deploy", "--commit", SHA, "--capability",
                     "kc capacity door", "--reason", "kc reason", "--expected", "kc fewer guesses", "--epoch"],
                    capture_output=True, text=True, env=env, timeout=120)
r = json.loads(pr.stdout.strip().splitlines()[-1])
ok(r["ok"] and r["rec"]["epoch"] and r["rec"]["affected"] and "mkc0001" in r["rec"]["affected_which"],
   "CLI deploy: logged, epoch, the open paid job seen as affected")
pr = subprocess.run([sys.executable, "-X", "utf8", os.path.join(ROBOTS, "kino_trial.py"), "measured", "--commit", SHA[:10], "--result",
                     "kc 0 guesses"], capture_output=True, text=True, env=env, timeout=120)
ok(json.loads(pr.stdout.strip().splitlines()[-1])["ok"], "CLI measured: filled later")
D = KT.deploys()
ok(len(D) == 1 and D[0]["measured"] == "kc 0 guesses" and D[0]["human_needed"] == "no", "the ledger shows the measured result")
ok(not KT.unlogged_deploys(DAY) and KT.epoch_of(DAY)["commit"] == SHA, "now logged: no unlogged deploy; the epoch starts there")
txt = "\n".join(KT._deploys(DAY))
ok("EPOCH START" in txt and "kc capacity door" in txt and "UNLOGGED" not in txt, "the report's Deployments section")
ok(not os.path.exists(os.path.join(ROBOTS, "..", "..", "x")) and os.path.exists(KT.DEPLOYS), "written in the temp world only")

print("6. publish to a private repo (temp repo + bare remote)")
BARE = os.path.join(T, "remote.git")
CL = os.path.join(T, "bridge")
git(["init", "-q", "--bare", BARE], T)
git(["clone", "-q", BARE, CL], T)
os.makedirs(os.path.join(CL, "trial"))
open(os.path.join(CL, "other.txt"), "w").write("keep")
git(["add", "other.txt"], CL)
git(["-c", "user.name=kctest", "-c", "user.email=kctest@example.invalid", "commit", "-q", "-m", "init"], CL)
git(["push", "-q", "-u", "origin", "HEAD"], CL)
OUTB = os.path.join(CL, "trial")
open(os.path.join(OUTB, DAY + ".md"), "w").write("day v1")
open(os.path.join(OUTB, "README.md"), "w").write("readme")
open(os.path.join(CL, "other.txt"), "w").write("changed - must not be committed")
open(os.path.join(OUTB, "scratch.md"), "w").write("not ours")
_r = KT.publish(DAY, repo=CL, out=OUTB)
print("   publish ->", _r)
ok(_r == "pushed", "pushed")
log = git(["--git-dir", BARE, "log", "-1", "--format=%an <%ae>|%s", "--name-only"], T)
ok(log.startswith("Prosper <matsyeudeprosper@gmail.com>|trial: daily report %s" % DAY), "as Prosper, a clear message")
ok(sorted(log.split("\n")[1:]) == ["", "trial/%s.md" % DAY, "trial/README.md"] or
   sorted(x for x in log.split("\n")[1:] if x) == ["trial/%s.md" % DAY, "trial/README.md"], "only the two report paths")
ok("other.txt" in git(["status", "--porcelain"], CL) and "scratch.md" in git(["status", "--porcelain"], CL), "the rest left as it was")
ok(KT.publish(DAY, repo=CL, out=OUTB) == "nothing", "nothing changed: nothing (no empty commit)")
open(os.path.join(OUTB, DAY + ".md"), "w").write("day v2")
ok(KT.publish(DAY, repo=CL, out=OUTB) == "pushed" and git(["--git-dir", BARE, "rev-list", "--count", "HEAD"], T) == "3", "changed: pushed again")
git(["remote", "set-url", "origin", os.path.join(T, "gone.git")], CL)
open(os.path.join(OUTB, DAY + ".md"), "w").write("day v3")
r = KT.publish(DAY, repo=CL, out=OUTB)
ok(r.startswith("error: push") and "PUBLISH FAILED" in open(KT.TLOG, encoding="utf-8").read(), "a push failure is logged, never raised")
KT.REPO = r"C:\Projects\KinoliveLines"
r = KT.publish(DAY, repo=r"C:\Projects\KinoliveLines", out=OUTB)
KT.REPO = REPO
ok(r.startswith("error: refused"), "never into KinoliveLines")
src = inspect.getsource(KT)
ok("--force" not in src and "push\", \"-f" not in src and "publish(td)" in inspect.getsource(KT.maybe_daily), "never force; the loop publishes")
ok("note_boot()" in inspect.getsource(KT.loop) and "trial_watch" in inspect.getsource(KT.loop), "the loop notes its start and watches")

shutil.rmtree(T, ignore_errors=True)
print("RESULT OK (%d ok, 0 fail)" % OK[0])
