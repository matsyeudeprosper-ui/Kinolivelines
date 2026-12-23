"""Kino Team API - synthetic data, temp DB / repo / secrets only (never the live inbox, locks or web)."""
import importlib
import json
import os
import shutil
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_inbox as KI
import kino_team_api as KT

OK = FAIL = 0


def check(name, cond, extra=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("PASS", name)
    else:
        FAIL += 1
        print("FAIL", name, extra)


T = tempfile.mkdtemp(prefix="kta_")
DBP = os.path.join(T, "inbox.db")
REPO = os.path.join(T, "repo")
SEC = os.path.join(T, "secret.json")
MSG = os.path.join(REPO, "radar", "coordination", "messages")
for d in ("kino", "muse", "dot"):
    os.makedirs(os.path.join(MSG, d))
KT.LOG = os.path.join(T, "api.log")
KI.LOG = os.path.join(T, "inbox.log")
NOW = time.time()


def tok(agent):
    f = KT.issue(agent, SEC, T)
    return open(f).read().strip()


TM, TD = tok("muse"), tok("dot")
H = lambda t: {"Authorization": "Bearer " + t}


def call(method, p, t=None, body=None, now=None, ip="1.2.3.4"):
    b = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
    return KT.handle(method, KT.PREFIX + p, H(t) if t else {}, b or b"", ip, REPO, DBP, SEC, now or time.time())


def kino_msg(mid, to, typ="research_request", subject="find a provider", prio="high"):
    m = {"schema": "kl-coord/1", "id": mid, "from": "kino", "to": to, "type": typ, "created": KI._iso(NOW - 60),
         "subject": subject, "body": "synthetic mission", "priority": prio}
    json.dump(m, open(os.path.join(MSG, "kino", mid + ".json"), "w", encoding="utf-8"))
    return m


# secrets: only hashes stored
sd = json.load(open(SEC))
check("only a hash is stored", TM not in json.dumps(sd) and len(sd["agents"]["muse"]["sha256"]) == 64)

# auth
check("no token -> 401", call("GET", "/ping")[0] == 401)
check("wrong token -> 401", call("GET", "/ping", "kta_muse_nope")[0] == 401)
c, a = call("GET", "/ping", TM)
check("ping as muse", c == 200 and a["agent"] == "muse")
for _ in range(KT.BAD_AUTH_RATE + 1):
    c, _a = call("GET", "/ping", "bad", ip="9.9.9.9")
check("failed logins rate limited per address", c == 429)
check("other address not blocked", call("GET", "/ping", TM, ip="8.8.8.8")[0] == 200)

# submissions
m1 = {"id": "muse-20261223T120000Z-aaaaaa", "to": "kino", "created_at": KI._iso(NOW - 30), "subject": "Afro hair, Evry",
      "body": "synthetic request https://example.org/post/1", "priority": "urgent"}
c, a = call("POST", "/messages", TM, m1)
check("legacy-shaped message stored + acked (202)", c == 202 and a["status"] == "acked" and a["schema_notes"], a)
cdb = KI._db(DBP)
row = cdb.execute("SELECT status, priority FROM events WHERE id=?", (m1["id"],)).fetchone()
stages = [r[0] for r in cdb.execute("SELECT stage FROM journal WHERE event_id=? ORDER BY n", (m1["id"],))]
cdb.close()
check("in the durable inbox, urgent", row == ("acked", 0), row)
check("journal received/acknowledged/via_api", stages[:3] == ["received", "acknowledged", "via_api"], stages)
check("wake file touched", os.path.exists(DBP + ".wake"))
c, a = call("POST", "/messages", TM, m1)
check("same id again -> duplicate, one event", c == 200 and a["duplicate"])
c, a = call("POST", "/messages", TM, dict(m1, id="muse-x2", **{"from": "dot"}))
check("posting as another agent -> 403", c == 403)
c, a = call("POST", "/messages", TM, b"{not json")
check("malformed JSON -> 400 with error", c == 400 and a["errors"])
c, a = call("POST", "/messages", TM, {"id": "bad id/../x", "to": ["kino"]})
check("unsafe id -> 400", c == 400 and a["errors"])
c, a = call("POST", "/messages", TM, {"id": "muse-noto", "subject": "x"})
check("no recipient -> 400 invalid, named", c == 400 and a["status"] == "invalid" and any("recipient" in e for e in a["errors"]), a)
c, a = call("POST", "/messages", TM, b"x" * (KT.MAX_BODY + 1))
check("oversized body -> 413", c == 413)

# Git copy arriving too (dual path) -> one event; archive copies the API ones
json.dump(dict(m1), open(os.path.join(MSG, "muse", m1["id"] + ".json"), "w"))
KI.ingest(REPO, time.time(), DBP)
cdb = KI._db(DBP)
n = cdb.execute("SELECT COUNT(*) FROM events WHERE id=?", (m1["id"],)).fetchone()[0]
cdb.close()
check("API + Git same id = one event", n == 1)
os.remove(os.path.join(MSG, "muse", m1["id"] + ".json"))
rel = KI.archive_spool(REPO, DBP)
check("archive copies API message into Git folder", any(m1["id"] in r for r in rel) and
      os.path.exists(os.path.join(MSG, "muse", m1["id"] + ".json")), rel)

# Kino -> agent messages and jobs
kino_msg("kino-20261223T120100Z-job001", ["muse"])
kino_msg("kino-20261223T120101Z-note01", ["muse", "dot"], typ="feedback", subject="thanks")
kino_msg("kino-20261223T120102Z-dot001", ["dot"], typ="decision", subject="review this letter")
c, a = call("GET", "/messages", TM)
ids = [m["id"] for m in a["messages"]]
check("muse gets her messages, not dot's", "kino-20261223T120100Z-job001" in ids and "kino-20261223T120102Z-dot001" not in ids, ids)
check("high priority first", ids[0] == "kino-20261223T120100Z-job001", ids)
c, a = call("POST", "/messages/kino-20261223T120101Z-note01/ack", TM)
check("ack", c == 200 and a["acknowledged"])
c, a = call("GET", "/messages", TM)
check("acked message no longer listed", "kino-20261223T120101Z-note01" not in [m["id"] for m in a["messages"]])
c, a = call("GET", "/messages", TD)
check("dot still has the shared one", "kino-20261223T120101Z-note01" in [m["id"] for m in a["messages"]])
check("ack of a message not for you -> 404", call("POST", "/messages/kino-20261223T120102Z-dot001/ack", TM)[0] == 404)

c, a = call("GET", "/jobs", TM)
check("missions = research requests / decisions only", [j["job_id"] for j in a["jobs"]] == ["kino-20261223T120100Z-job001"], a)
J = "kino-20261223T120100Z-job001"
c, a = call("POST", "/jobs/%s/claim" % J, TM, {"holder": "runner-A", "lease_s": 60})
check("claim", c == 200 and a["holder"] == "runner-A")
c, a = call("POST", "/jobs/%s/claim" % J, TM, {"holder": "runner-B"})
check("second runner refused while leased (no double contact)", c == 409, a)
check("dot cannot claim muse's mission", call("POST", "/jobs/%s/claim" % J, TD)[0] == 404)
c, a = call("POST", "/jobs/%s/claim" % J, TM, {"holder": "runner-B"}, now=time.time() + 120)
check("lease ran out -> another runner may take it", c == 200 and a["holder"] == "runner-B", a)
res = {"id": "muse-20261223T121000Z-res001", "subject": "3 providers", "body": "synthetic result"}
c, a = call("POST", "/jobs/%s/result" % J, TM, res)
check("result -> Kino's inbox, job done", c == 202 and a["job_status"] == "done" and a["status"] == "acked", a)
cdb = KI._db(DBP)
rt = cdb.execute("SELECT reply_to FROM events WHERE id=?", (res["id"],)).fetchone()
cdb.close()
check("result linked to its mission", rt and rt[0] == J, rt)
c, a = call("POST", "/jobs/%s/result" % J, TM, res)
check("same result again -> duplicate", c == 200 and a.get("duplicate"))
c, a = call("POST", "/jobs/%s/result" % J, TM, dict(res, id="muse-20261223T121001Z-res002"))
check("a second, different result -> 409", c == 409, a)
c, a = call("POST", "/jobs/%s/claim" % J, TM)
check("finished mission cannot be claimed again", c == 409)

# heartbeat + status
c, a = call("POST", "/heartbeat", TM, {"usage_pct": 16, "available": True, "open": 2})
check("heartbeat", c == 200)
v = KI.status_view(time.time(), DBP)
check("heartbeat published in status file view", v["teammates"].get("muse", {}).get("said", {}).get("usage_pct") == 16, v.get("teammates"))
c, a = call("GET", "/status", TM)
check("status shows only her submissions", a["items"] and all(x["from"] == "muse" for x in a["items"].values()))

# rate limit per agent
KT._HITS.clear()
t0 = time.time()
codes = [call("GET", "/ping", TD, now=t0)[0] for _ in range(KT.RATE + 1)]
check("rate limit per agent -> 429", codes[-1] == 429 and codes[0] == 200)
check("muse unaffected by dot's limit", call("GET", "/ping", TM, now=t0)[0] == 200)
KT._HITS.clear()

# simultaneous submissions
errs = []


def burst(k):
    for i in range(10):
        c, a = call("POST", "/messages", TM if k % 2 else TD, {"id": "x-%d-%d" % (k, i), "to": ["kino"], "subject": "s"})
        if c != 202:
            errs.append((c, a))


ths = [threading.Thread(target=burst, args=(k,)) for k in range(6)]
[t.start() for t in ths]
[t.join() for t in ths]
cdb = KI._db(DBP)
n = cdb.execute("SELECT COUNT(*) FROM events WHERE id LIKE 'x-%'").fetchone()[0]
cdb.close()
check("60 simultaneous submissions, all stored once", n == 60 and not errs, (n, errs[:2]))

# revoke + restart (module reload = new process state; DB persists)
KT.revoke("dot", SEC)
check("revoked credential -> 401", call("GET", "/ping", TD)[0] == 401)
importlib.reload(KT)
KT.LOG = os.path.join(T, "api.log")
c, a = call("GET", "/jobs", TM)
check("after restart the finished mission stays finished", a["jobs"][0]["status"] == "done", a)
c, a = call("POST", "/messages", TM, m1)
check("after restart a duplicate is still a duplicate", a.get("duplicate"))

# Git outage: repo folder without git -> API still serves (no git call in the request path)
c, a = call("GET", "/messages", TM)
check("API works with no Git at all", c == 200)

# internal error never leaks or stores half
c, a = KT.handle("POST", KT.PREFIX + "/messages", H(TM), b"{}", "", "/nonexistent\0bad", DBP, SEC)
check("bad state -> clean JSON error, no crash", c in (400, 500))

shutil.rmtree(T, ignore_errors=True)
print("%d passed, %d failed" % (OK, FAIL))
sys.exit(1 if FAIL else 0)
