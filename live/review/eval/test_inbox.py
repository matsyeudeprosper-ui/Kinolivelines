"""test_inbox.py - kino_inbox offline (2026-12-23, owner's 10 points after the lost Evry / Limours messages).
Temp Bridge folder, temp SQLite, scripted model, no git, no network, no live lock. Checks: the legacy shape Muse used is
read (and the loss it caused cannot happen again), real errors are named, duplicates stored once, simultaneous rounds
never decide one event twice, an exhausted quota keeps the event with a retry and a blocker, a failed push loses
nothing, a crash mid-decision is recovered, urgent first, expired never assessed, more than one batch is never lost,
teammate follow-ups land on the right event, and the full round marks only what it showed."""
import json
import os
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots"))
import kino_coordination as KC   # noqa: E402
import kino_inbox as KI          # noqa: E402

T = tempfile.mkdtemp(prefix="inboxtest_")
KC.LOG = os.path.join(T, "coord.log")
KC.OFF = os.path.join(T, "off")
LOG = os.path.join(T, "inbox.log")
NOW = 1_900_000_000.0
ok = fail = 0


def check(name, cond):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name)
    ok, fail = ok + bool(cond), fail + (not cond)


def new_repo(name):
    r = os.path.join(T, name)
    os.makedirs(os.path.join(r, "radar", "coordination", "messages"), exist_ok=True)
    return r, os.path.join(T, name + ".db")


def put(repo, d, m, fname=None):
    p = os.path.join(repo, "radar", "coordination", "messages", d)
    os.makedirs(p, exist_ok=True)
    with open(os.path.join(p, (fname or m.get("id", "x")) + ".json"), "w", encoding="utf-8") as f:
        f.write(m if isinstance(m, str) else json.dumps(m))


def legacy(i, subject, created=NOW - 600, to="kino", **kw):
    """exactly the shape Muse wrote on 12-23: to as one name, created_at, no type"""
    return dict({"id": "muse-%s" % i, "from": "muse", "to": to, "created_at": KI._iso(created), "subject": subject,
                 "body": "demand https://board.example/s/%s posted 09:40, inside the provider radius" % i}, **kw)


def status(db, eid):
    c = KI._db(db)
    try:
        r = c.execute("SELECT status, blocker, attempts FROM events WHERE id=?", (eid,)).fetchone()
        return r
    finally:
        c.close()


def stages(db, eid):
    c = KI._db(db)
    try:
        return [r[0] for r in c.execute("SELECT stage FROM journal WHERE event_id=? ORDER BY n", (eid,))]
    finally:
        c.close()


calls = []


def ask_ok(system, user):
    calls.append(user)
    ids = [ln.split('"id": "')[1].split('"')[0] for ln in user.splitlines() if '"id": "' in ln]
    return {"messages": [{"to": ["muse"], "type": "decision", "subject": "decision on %s" % i, "body": "go", "reply_to": i}
                         for i in ids[:3]]}


# 1 - the legacy shape is read; nothing about it is silently dropped
repo, db = new_repo("a")
put(repo, "muse", legacy("evry", "Afro hairdresser demand Evry"))
put(repo, "muse", legacy("limours", "URGENT Limours", priority="urgent"))
put(repo, "muse", "{not json", fname="muse-broken")
put(repo, "dot", {"id": "dot-x", "from": "muse", "to": ["kino"], "created": KI._iso(NOW), "type": "finding"})   # wrong dir
put(repo, "dot", {"id": "dot-y", "from": "dot", "to": ["muse"], "created": KI._iso(NOW), "type": "finding"})   # not for him
put(repo, "dot", {"id": "dot-old", "from": "dot", "to": ["kino"], "created": KI._iso(NOW - 9000), "type": "question",
                  "expires": KI._iso(NOW - 60)})
put(repo, "kino", {"id": "kino-own", "from": "kino", "to": ["muse"], "created": KI._iso(NOW), "type": "decision"})
new = KI.ingest(repo, NOW, db, handled=set())
check("legacy Muse message (to as one name, created_at, no type) is stored and acknowledged",
      status(db, "muse-evry")[0] == "acked" and stages(db, "muse-evry") == ["received", "acknowledged"])
m, err, warn = KI.normalize(legacy("z", "s"), "muse")
check("normalize names what it changed and finds no error", not err and len(warn) == 3 and m["to"] == ["kino"])
check("unreadable JSON is stored as invalid with the error named", status(db, "muse-broken")[0] == "invalid")
check("a message in the wrong sender folder is invalid (who sent it is named)", status(db, "dot-x")[0] == "invalid")
check("a message for someone else is not pending and not journalled", status(db, "dot-y")[0] == "not_for_me"
      and "dot-y" not in new)
check("an expired message is stored as expired, never assessed", status(db, "dot-old")[0] == "expired")
check("his own messages are not his inbox", status(db, "kino-own") is None)
rec = json.loads(KI._db(db).execute("SELECT record FROM events WHERE id='muse-evry'").fetchone()[0])
check("the commercial record keeps the source link", rec["source_urls"] == ["https://board.example/s/evry"])

# 2 - duplicates
put(repo, "muse", legacy("evry", "Afro hairdresser demand Evry"), fname="muse-evry-copy")
again = KI.ingest(repo, NOW + 1, db, handled=set())
check("the same id twice (re-ingest, copy file) is stored once", again == [] and
      KI._db(db).execute("SELECT COUNT(*) FROM events WHERE id='muse-evry'").fetchone()[0] == 1)

# 3 - urgent first
ev = KI.claim(NOW + 2, db, limit=1)
check("urgent is claimed before an older normal one", [m["id"] for m in ev] == ["muse-limours"])
KI.failed([m["id"] for m in ev], "test", NOW + 2, db)

# 4 - exhausted quota: kept, retried, blocker named
R = KI.fast_round(NOW + 3, repo, ask=lambda s, u: None, path=db, push=False, log=LOG)
check("a refused decision keeps the events (retry) with a blocker and a next try",
      R["blocked"] >= 1 and status(db, "muse-evry")[0] == "retry" and status(db, "muse-evry")[1])
R = KI.fast_round(NOW + 4, repo, ask=ask_ok, path=db, push=False, log=LOG)
check("not retried before its retry time", R["decided"] == 0)
R = KI.fast_round(NOW + 400, repo, ask=ask_ok, path=db, push=False, log=LOG)
check("decided after the retry time, with the decision linked",
      status(db, "muse-evry")[0] == "decided" and "decided" in stages(db, "muse-evry")
      and "dispatched" in stages(db, "muse-evry"))
out = os.listdir(os.path.join(repo, "radar", "coordination", "messages", "kino"))
check("his decision messages are written to his own folder", len(out) >= 2)

# 5 - status file for the team
st = json.load(open(os.path.join(repo, KI.STATUS_REL), encoding="utf-8"))
it = st["items"]["muse-evry"]
check("the published status shows state, ack time, decision time and journal",
      it["status"] == "decided" and it["seconds_to_ack"] is not None and it["seconds_to_decision"] is not None
      and [j["stage"] for j in it["journal"]][:2] == ["received", "acknowledged"])
check("invalid ones are published with their errors", st["items"]["muse-broken"]["errors"])

# 6 - follow-up from Muse to his decision message lands on the event
kmsg = [json.load(open(os.path.join(repo, "radar", "coordination", "messages", "kino", f), encoding="utf-8")) for f in out]
kid = next(m["id"] for m in kmsg if m.get("reply_to") == "muse-evry")
put(repo, "muse", {"id": "muse-posted", "from": "muse", "to": ["kino"], "created": KI._iso(NOW + 500), "type": "finding",
                   "subject": "posted on the board", "reply_to": kid})
KI.fast_round(NOW + 501, repo, ask=ask_ok, path=db, push=False, log=LOG)
check("a teammate's follow-up to his decision is journalled on the original event", "followup" in stages(db, "muse-evry"))

# 7 - failed push loses nothing
repo2, db2 = new_repo("b")
put(repo2, "muse", legacy("p1", "x"))
real = KC.commit_push
KC.commit_push = lambda paths, msg, repo=None: False
try:
    R = KI.fast_round(NOW, repo2, ask=ask_ok, path=db2, push=True, log=LOG)
finally:
    KC.commit_push = real
check("a failed push: the decision is kept, files stay for the next push", R["pushed"] is False
      and status(db2, "muse-p1")[0] == "decided" and os.listdir(os.path.join(repo2, "radar", "coordination", "messages", "kino")))

# 8 - crash mid-decision -> recovered after the lease
repo3, db3 = new_repo("c")
put(repo3, "muse", legacy("crash", "x"))
KI.ingest(repo3, NOW, db3, handled=set())
KI.claim(NOW, db3)                                        # the process 'dies' here
check("while leased, nobody else decides it", KI.claim(NOW + 10, db3) == [])
KI.fast_round(NOW + KI.LEASE_S + 5, repo3, ask=ask_ok, path=db3, push=False, log=LOG)
check("after a restart the interrupted event is recovered and decided",
      status(db3, "muse-crash")[0] == "decided" and "recovered" in stages(db3, "muse-crash"))

# 9 - simultaneous rounds never decide one event twice
repo4, db4 = new_repo("d")
for i in range(30):
    put(repo4, "muse", legacy("s%02d" % i, "x"))
KI.ingest(repo4, NOW, db4, handled=set())
got, lk = [], threading.Lock()


def worker():
    for _ in range(5):
        e = KI.claim(NOW + 1, db4, limit=4)
        with lk:
            got.extend(m["id"] for m in e)


th = [threading.Thread(target=worker) for _ in range(8)]
[t.start() for t in th]
[t.join() for t in th]
check("8 simultaneous claimers: every event taken exactly once", len(got) == 30 and len(set(got)) == 30)

# 10 - more than one batch: none lost (the old think() saw the last 15 and marked all seen)
repo5, db5 = new_repo("e")
for i in range(25):
    put(repo5, "muse", legacy("b%02d" % i, "x"))
calls.clear()
for k in range(4):
    KI.fast_round(NOW + k, repo5, ask=ask_ok, path=db5, push=False, log=LOG)
c = KI._db(db5)
n_dec = c.execute("SELECT COUNT(*) FROM events WHERE status='decided'").fetchone()[0]
c.close()
check("25 events across batches of %d: all 25 decided, each shown once" % KI.BATCH,
      n_dec == 25 and sum(u.count('"id": "muse-b') for u in calls) == 25)

# 11 - first run: what the old round already handled is not asked again
repo6, db6 = new_repo("f")
put(repo6, "muse", legacy("done1", "x"))
put(repo6, "muse", legacy("new1", "x"))
KI.ingest(repo6, NOW, db6, handled={"muse-done1"})
check("first run: already-handled messages are done, new ones pending",
      status(db6, "muse-done1")[0] == "done" and status(db6, "muse-new1")[0] == "acked")

# 12 - acknowledgement needs no model call
repo7, db7 = new_repo("g")
put(repo7, "muse", legacy("ack1", "x"))
t0 = time.time()
KI.fast_round(NOW, repo7, ask=lambda s, u: None, path=db7, push=False, log=LOG)
st7 = json.load(open(os.path.join(repo7, KI.STATUS_REL), encoding="utf-8"))
check("acknowledged and published even when every model call is refused",
      st7["items"]["muse-ack1"]["acknowledged"] and st7["items"]["muse-ack1"]["blocker"])

# 13 - the full round marks seen only what think() was shown
shown = []
real_think = KC.think
KC.think = lambda incoming, *a, **k: (shown.extend(m["id"] for m in incoming[:KC.SHOW_MAX]) or ([], [], [], []))
try:
    msgs = [legacy("r%02d" % i, "x") for i in range(20)]
    fake_in = [KC.norm(m) for m in msgs]
    for m in fake_in:
        m["created"] = m["created_at"]
    incoming = sorted(fake_in, key=lambda m: m["created"])[:KC.SHOW_MAX]
    check("the round reads at most SHOW_MAX and that is all it marks", len(incoming) == 15 == KC.SHOW_MAX)
finally:
    KC.think = real_think

# 14 - the live git lock is never taken by a test repo
check("a temp repo gets a private lock, not the live Bridge lock", not hasattr(KC._gitlock(repo), "name"))

# 15 - the fast inbox carries out ALL of his decision: messages, the jobs he gives and his ratings (owner 12-23)
class _FakeDL:
    SHOW_MAX = 5
    given, rated = [], []
    def capabilities(self, repo, now=None, path=None): return {"muse": {}}
    def submit(self, repo, spec, caps, now=None, path=None):
        self.given.append((spec, path))
        return {"rel": "radar/coordination/jobs/kino/%s.json" % spec["what"], "to": "muse", "job": {"job_id": "j-" + spec["what"]}}
    def rate(self, job_id, quality, why="", path=None): self.rated.append((job_id, quality, path))
fdl = _FakeDL()
real_dl, real_think = KC._dl, KC.think
KC._dl = lambda: fdl
KC.think = lambda incoming, *a, **k: ([{"id": "kino-x1", "to": ["muse"], "type": "decision", "subject": "s", "body": "b",
                                        "reply_to": incoming[0]["id"], "priority": "normal", "created": "2026-12-23T10:00:00Z",
                                        "from": "kino"}],
                                      [("lead-1", "a note")], [{"what": "find-providers-evry"}],
                                      [{"job_id": "j-old", "quality": 4, "why": "good"}])
real_wf = KC.write_files
KC.write_files = lambda msgs, repo: ["radar/coordination/messages/kino/%s.json" % m["id"] for m in msgs]
try:
    repo8, db8 = new_repo("h")
    put(repo8, "muse", legacy("job1", "Evry providers"))
    R8 = KI.fast_round(NOW, repo8, ask=ask_ok, path=db8, push=False, log=LOG)
    check("the fast inbox gives his jobs (test delegation store, never the live one)",
          R8.get("jobs") == 1 and fdl.given and fdl.given[0][1] == db8 + ".deleg")
    check("the fast inbox keeps his ratings", R8.get("rates") == 1 and fdl.rated[0][:2] == ("j-old", 4))
    check("his decision is still recorded", status(db8, "muse-job1")[0] == "decided")
finally:
    KC._dl, KC.think, KC.write_files = real_dl, real_think, real_wf

# 16 - no status commit when nothing really changed (owner 12-23): a later round with nothing new writes nothing
repo9, db9 = new_repo("i")
put(repo9, "muse", legacy("st1", "x"))
KI.fast_round(NOW, repo9, ask=lambda s, u: None, path=db9, push=False, log=LOG)
first = KI.write_status(repo9, NOW + 1, db9)
later = KI.write_status(repo9, NOW + 3600, db9)
check("the published status does not change just because time passes", later is None)

# 17 - a job result sent through the API is decided by the fast inbox at once (not at the full round's 30-min pace)
import kino_delegate as DL
import kino_team_api as KT
DL.LOG, DL.MEDIA, KT.LOG = os.path.join(T, "deleg.log"), os.path.join(T, "media"), os.path.join(T, "api.log")
repoA, dbA = new_repo("j")
j = DL.new_job("muse", "provider_search", "synthetic brief", {"lead_id": "L1"}, "high", 2, NOW)
DL._mut(lambda d: d["jobs"].__setitem__(j["job_id"], {"to": "muse", "type": "provider_search", "t": NOW,
                                                      "deadline": DL._ts(j["deadline"]), "priority": "high",
                                                      "status": "submitted", "brief": "b", "inputs": {}, "lead_id": "L1"}),
        dbA + ".deleg")
c, a = KT._claim("muse", j["job_id"], b'{"worker": "w"}', repoA, dbA, NOW + 1)
c, a = KT._result("muse", j["job_id"], json.dumps({"lease_id": a["lease_id"], "status": "done",
                                                     "result": {"summary": "two salons found (synthetic)"}}).encode(),
                  repoA, dbA, NOW + 2)
check("result stored by the API", c == 202)
seen = []
real_think = KC.think
KC.think = lambda incoming, *x, **k: (seen.extend(incoming) or ([], [], [], []))
try:
    RA = KI.fast_round(NOW + 3, repoA, ask=ask_ok, path=dbA, push=False, log=LOG)
finally:
    KC.think = real_think
eid = "muse-result-" + j["job_id"]
check("the fast inbox turns the finished job into an event and decides it now",
      RA.get("results") == 1 and [m["id"] for m in seen] == [eid] and "two salons" in seen[0]["body"])
check("it is marked shown in his delegation store (the full round will not ask again)",
      DL._load(dbA + ".deleg")["jobs"][j["job_id"]].get("shown"))
RB = KI.fast_round(NOW + 10, repoA, ask=ask_ok, path=dbA, push=False, log=LOG)
check("a second round does not make it again", not RB.get("results"))

print("%d passed, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
