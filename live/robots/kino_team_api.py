"""Kino Team API (2026-12-23, owner: "the primary communication infrastructure" between Kino, Muse and Dot).

HTTPS on Kino's own server, under /api/team/v1/. One schema (kl-coord/1, see the Bridge radar/coordination/SCHEMA.md).
It is a door, not a second brain: a message received here goes into the same durable commercial inbox (kino_inbox) as
the Git messages - same ids, same decision by Kino (kino_coordination.think), same matchmaking / sales / delegation /
review / delivery work behind it. Git stays the archive and the fallback transport; the inbox loop copies what arrives
here into Git with the same id.

  POST /api/team/v1/messages             one message -> stored + acknowledged at once (no AI call)
  GET  /api/team/v1/messages             messages for you not yet acknowledged (Kino's and the other teammate's)
  POST /api/team/v1/messages/<id>/ack    you got it (delivery receipt, journalled)
  GET  /api/team/v1/jobs                 your missions (Kino's research requests / decisions addressed to you)
  POST /api/team/v1/jobs/<id>/claim      lease a mission (one runner at a time -> nobody is contacted twice)
  POST /api/team/v1/jobs/<id>/result     the result (a message, reply_to = the job) -> Kino's inbox, job done
  POST /api/team/v1/heartbeat            you are alive (usage, availability, open items) -> published status
  GET  /api/team/v1/status               your submissions and their state; GET /api/team/v1/ping

Security: one credential per agent, only its SHA-256 is stored (C:\\ProgramData\\kino_secret\\team_api.json, never Git);
revocable; scopes; an agent writes only as itself and reads only what is addressed to it; rate limited; body <= 64 KB.
Provisioning: python kino_team_api.py issue <agent>   (prints nothing secret; the token goes to a file the owner moves
into the agent's secure credential entry and then deletes) | revoke <agent> | list
"""
import glob
import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import kino_inbox as KI

SECRET = r"C:\ProgramData\kino_secret\team_api.json"
LOG = os.path.join(HERE, "kino_team_api.log")
PREFIX = "/api/team/v1"
AGENTS = ("muse", "dot", "claude")     # claude: the engineer's own probe (round-trip checks), never a business voice
SCOPES = ("messages:write", "messages:read", "jobs", "heartbeat", "status")
JOB_TYPES = ("research_request", "decision")
RATE = 120                     # requests per agent per minute
BAD_AUTH_RATE = 20             # failed logins per address per minute
MAX_BODY = 64 * 1024
LEASE_DEFAULT = 1800
LEASE_MAX = 6 * 3600
KEEP_DAYS = 7
_LK = threading.Lock()
_HITS = {}


def _log(s):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), s))
    except Exception:
        pass


def _db(path=None):
    c = KI._db(path)
    c.execute("""CREATE TABLE IF NOT EXISTS deliveries(msg_id TEXT, agent TEXT, t REAL, PRIMARY KEY(msg_id, agent))""")
    c.execute("""CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, agent TEXT, status TEXT, holder TEXT, lease_until REAL,
                 claimed REAL, done REAL, result_id TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS heartbeats(agent TEXT PRIMARY KEY, t REAL, body TEXT)""")
    return c


# ---------- credentials ----------

def _secrets(secret=None):
    try:
        return json.load(open(secret or SECRET, encoding="utf-8"))
    except Exception:
        return {"agents": {}}


def _save_secrets(d, secret=None):
    p = secret or SECRET
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, p)


def issue(agent, secret=None, token_dir=None):
    """new credential for an agent (the old one stops working) -> path of the one-time token file"""
    if agent not in AGENTS:
        raise ValueError("unknown agent")
    tok = "kta_%s_%s" % (agent, secrets.token_urlsafe(32))
    d = _secrets(secret)
    d.setdefault("agents", {})[agent] = {"sha256": hashlib.sha256(tok.encode()).hexdigest(), "scopes": list(SCOPES),
                                         "revoked": False, "issued": KI._iso(time.time())}
    _save_secrets(d, secret)
    f = os.path.join(token_dir or os.path.dirname(secret or SECRET), "team_api_token_%s.txt" % agent)
    with open(f, "w", encoding="utf-8") as fh:
        fh.write(tok + "\n")
    return f


def revoke(agent, secret=None):
    d = _secrets(secret)
    if agent in d.get("agents", {}):
        d["agents"][agent]["revoked"] = True
        d["agents"][agent]["revoked_at"] = KI._iso(time.time())
        _save_secrets(d, secret)
        return True
    return False


def who(headers, secret=None):
    """Authorization: Bearer <token> -> (agent, scopes) or (None, None)"""
    h = ""
    for k, v in (headers or {}).items():
        if k.lower() == "authorization":
            h = v or ""
    if not h.startswith("Bearer "):
        return None, None
    got = hashlib.sha256(h[7:].strip().encode()).hexdigest()
    for agent, a in (_secrets(secret).get("agents") or {}).items():
        if hmac.compare_digest(got, a.get("sha256") or "") and not a.get("revoked") and agent in AGENTS:
            return agent, set(a.get("scopes") or [])
    return None, None


def _rate(key, limit, now):
    with _LK:
        q = [t for t in _HITS.get(key, []) if t > now - 60]
        if len(q) >= limit:
            _HITS[key] = q
            return False
        q.append(now)
        _HITS[key] = q
        return True


# ---------- reading the shared record ----------

def _messages_for(agent, repo, path=None, now=None):
    """every message addressed to this agent in the last days: Kino's (Git copy, written before any push - so a Git outage
    does not delay them) and the other teammate's (Git or received here)"""
    now = now or time.time()
    out = {}
    files = glob.glob(os.path.join(repo, "radar", "coordination", "messages", "*", "*.json")) + \
        glob.glob(os.path.join(KI._spool(path), "*", "*.json"))
    for f in files:
        d = os.path.basename(os.path.dirname(f))
        if d == agent or d not in KI.PARTIES:
            continue
        try:
            if os.path.getmtime(f) < now - KEEP_DAYS * 86400:
                continue
            m, err, _w = KI.normalize(json.load(open(f, encoding="utf-8")), d)
        except Exception:
            continue
        if err or not m or (agent not in (m.get("to") or []) and "all" not in (m.get("to") or [])):
            continue
        out[m["id"]] = m
    return out


def _open_jobs(agent, repo, path=None, now=None):
    msgs = _messages_for(agent, repo, path, now)
    c = _db(path)
    try:
        jobs = {r[0]: r for r in c.execute("SELECT id, agent, status, holder, lease_until, claimed, done, result_id FROM jobs "
                                           "WHERE agent=?", (agent,))}
    finally:
        c.close()
    now = now or time.time()
    out = []
    for m in msgs.values():
        if m.get("from") != "kino" or m.get("type") not in JOB_TYPES:
            continue
        j = jobs.get(m["id"])
        st = j[2] if j else "open"
        if st == "claimed" and (j[4] or 0) < now:
            st = "open"                           # a lease ran out (the runner died): open again
        out.append({"job_id": m["id"], "status": st, "holder": j[3] if j and st == "claimed" else None,
                    "lease_until": KI._iso(j[4]) if j and st == "claimed" else None, "priority": m.get("priority") or "normal",
                    "created": m.get("created"), "subject": m.get("subject"), "body": m.get("body"),
                    "reply_to": m.get("reply_to"), "result_id": j[7] if j else None})
    out.sort(key=lambda x: (x["status"] != "open", KI.PRIO.get(x["priority"], 2), x["created"] or ""))
    return out


# ---------- the handler ----------

def handle(method, path_qs, headers, body=b"", ip="", repo=None, path=None, secret=None, now=None):
    """-> (http code, answer dict). Never raises."""
    now = now or time.time()
    try:
        return _handle(method, path_qs, headers, body, ip, repo, path, secret, now)
    except Exception as e:
        _log("ERROR %s %s: %s" % (method, path_qs[:80], str(e)[:300]))
        return 500, {"error": "server error, nothing was stored - send again (same id is safe)"}


def _handle(method, path_qs, headers, body, ip, repo, path, secret, now):
    import urllib.parse as U
    pth, _, qs = path_qs.partition("?")
    q = {k: v[0] for k, v in U.parse_qs(qs).items()}
    sub = pth[len(PREFIX):].strip("/").split("/") if pth.startswith(PREFIX) else None
    if sub is None:
        return 404, {"error": "unknown path", "api": PREFIX}
    agent, scopes = who(headers, secret)
    if not agent:
        if not _rate("bad:" + (ip or "?"), BAD_AUTH_RATE, now):
            return 429, {"error": "too many failed logins, wait a minute"}
        _log("401 %s %s from %s" % (method, pth[:80], ip))
        return 401, {"error": "Authorization: Bearer <your agent token> needed"}
    if not _rate(agent, RATE, now):
        return 429, {"error": "rate limit %d/min - slow down and retry with the same id" % RATE}
    if body and len(body) > MAX_BODY:
        return 413, {"error": "body over %d bytes" % MAX_BODY}
    if repo is None:
        import kino_coordination as KC
        repo = KC._bridge()

    def need(s):
        return None if s in scopes else (403, {"error": "this credential has no %s scope" % s})

    r = None
    if method == "GET" and sub == ["ping"]:
        r = 200, {"ok": True, "agent": agent, "schema": KI.SCHEMA, "time": KI._iso(now)}
    elif sub == ["messages"] and method == "POST":
        r = need("messages:write") or KI.receive(agent, body, now, path, repo)
    elif sub == ["messages"] and method == "GET":
        r = need("messages:read") or _get_messages(agent, q, repo, path, now)
    elif len(sub) == 3 and sub[0] == "messages" and sub[2] == "ack" and method == "POST":
        r = need("messages:read") or _ack(agent, sub[1], repo, path, now)
    elif sub == ["jobs"] and method == "GET":
        r = need("jobs") or (200, {"jobs": _open_jobs(agent, repo, path, now), "schema": KI.SCHEMA})
    elif len(sub) == 3 and sub[0] == "jobs" and sub[2] == "claim" and method == "POST":
        r = need("jobs") or _claim(agent, sub[1], body, repo, path, now)
    elif len(sub) == 3 and sub[0] == "jobs" and sub[2] == "result" and method == "POST":
        r = need("jobs") or _result(agent, sub[1], body, repo, path, now)
    elif sub == ["heartbeat"] and method == "POST":
        r = need("heartbeat") or _heartbeat(agent, body, path, now)
    elif sub == ["status"] and method == "GET":
        r = need("status") or _status(agent, path, now)
    if r is None:
        r = 404, {"error": "unknown path or method", "api": PREFIX}
    _log("%d %s %s %s" % (r[0], agent, method, pth[len(PREFIX):][:80]))
    return r


def _get_messages(agent, q, repo, path, now):
    msgs = _messages_for(agent, repo, path, now)
    c = _db(path)
    try:
        acked = {r[0] for r in c.execute("SELECT msg_id FROM deliveries WHERE agent=?", (agent,))}
    finally:
        c.close()
    since = KI._ts(q.get("since")) if q.get("since") else None
    out = [m for i, m in msgs.items() if (q.get("all") == "1" or i not in acked)
           and (since is None or (KI._ts(m.get("created")) or 0) > since)]
    out.sort(key=lambda m: (KI.PRIO.get(m.get("priority"), 2), m.get("created") or ""))
    lim = max(1, min(100, int(q.get("limit") or 50)))
    return 200, {"messages": out[:lim], "more": max(0, len(out) - lim), "schema": KI.SCHEMA,
                 "note": "acknowledge each with POST %s/messages/<id>/ack; unacknowledged ones come back" % PREFIX}


def _ack(agent, mid, repo, path, now):
    if mid not in _messages_for(agent, repo, path, now):
        return 404, {"error": "no message %s addressed to you" % mid[:120]}
    c = _db(path)
    try:
        n = c.execute("INSERT OR IGNORE INTO deliveries VALUES(?,?,?)", (mid, agent, now)).rowcount
        if n:
            for ev in _origins(c, mid):
                c.execute("INSERT INTO journal(event_id,t,stage,detail) VALUES(?,?,?,?)",
                          (ev, now, "delivered", "%s confirmed receipt of %s" % (agent, mid)))
    finally:
        c.close()
    return 200, {"id": mid, "acknowledged": True, "duplicate": not n}


def _origins(c, mid):
    """the events Kino's message answered (its dispatch was journalled) - so a delivery shows in their journal"""
    return [r[0] for r in c.execute("SELECT DISTINCT event_id FROM journal WHERE stage='dispatched' AND detail LIKE ?",
                                    (mid + " %",))]


def _claim(agent, jid, body, repo, path, now):
    jobs = {j["job_id"]: j for j in _open_jobs(agent, repo, path, now)}
    if jid not in jobs:
        return 404, {"error": "no mission %s for you" % jid[:120]}
    try:
        b = json.loads(body or b"{}")
    except Exception:
        b = {}
    holder = str(b.get("holder") or agent)[:80]
    lease = max(60, min(LEASE_MAX, int(b.get("lease_s") or LEASE_DEFAULT)))
    c = _db(path)
    try:
        c.execute("BEGIN IMMEDIATE")
        r = c.execute("SELECT status, holder, lease_until FROM jobs WHERE id=?", (jid,)).fetchone()
        if r and r[0] == "done":
            c.execute("COMMIT")
            return 409, {"job_id": jid, "status": "done", "error": "already finished - do not run it again"}
        if r and r[0] == "claimed" and (r[2] or 0) > now and r[1] != holder:
            c.execute("COMMIT")
            return 409, {"job_id": jid, "status": "claimed", "holder": r[1], "lease_until": KI._iso(r[2]),
                         "error": "another runner holds it - do not run it"}
        c.execute("INSERT OR REPLACE INTO jobs VALUES(?,?,?,?,?,?,?,?)", (jid, agent, "claimed", holder, now + lease,
                                                                           now, None, None))
        c.execute("COMMIT")
        for ev in _origins(c, jid):
            c.execute("INSERT INTO journal(event_id,t,stage,detail) VALUES(?,?,?,?)",
                      (ev, now, "claimed", "%s (%s) took mission %s" % (agent, holder, jid)))
    finally:
        c.close()
    return 200, {"job_id": jid, "status": "claimed", "holder": holder, "lease_until": KI._iso(now + lease)}


def _result(agent, jid, body, repo, path, now):
    jobs = {j["job_id"]: j for j in _open_jobs(agent, repo, path, now)}
    if jid not in jobs:
        return 404, {"error": "no mission %s for you" % jid[:120]}
    try:
        m = json.loads(body or b"{}")
    except Exception as e:
        return 400, {"status": "invalid", "errors": ["unreadable JSON: %s" % str(e)[:120]]}
    if not isinstance(m, dict):
        return 400, {"status": "invalid", "errors": ["a result is one JSON message object"]}
    m.setdefault("reply_to", jid)
    m.setdefault("to", ["kino"])
    m.setdefault("type", "finding")
    if m.get("reply_to") != jid:
        return 400, {"status": "invalid", "errors": ["reply_to must be the job id %s" % jid]}
    j = jobs[jid]
    if j["status"] == "done" and j.get("result_id") and j["result_id"] != m.get("id"):
        return 409, {"job_id": jid, "status": "done", "error": "this mission already has its result %s" % j["result_id"]}
    code, ans = KI.receive(agent, json.dumps(m, ensure_ascii=False), now, path, repo)
    if code in (200, 202) and ans.get("status") != "invalid":
        c = _db(path)
        try:
            c.execute("INSERT OR REPLACE INTO jobs VALUES(?,?,?,?,?,?,?,?)", (jid, agent, "done", j.get("holder") or agent,
                                                                               None, now, now, ans["id"]))
        finally:
            c.close()
        ans["job_id"], ans["job_status"] = jid, "done"
    return code, ans


def _heartbeat(agent, body, path, now):
    try:
        b = json.loads(body or b"{}")
    except Exception:
        return 400, {"errors": ["unreadable JSON"]}
    if not isinstance(b, dict):
        return 400, {"errors": ["a heartbeat is one JSON object"]}
    c = _db(path)
    try:
        c.execute("INSERT OR REPLACE INTO heartbeats VALUES(?,?,?)", (agent, now, json.dumps(b, ensure_ascii=False)[:4000]))
    finally:
        c.close()
    return 200, {"ok": True, "agent": agent, "time": KI._iso(now)}


def heartbeats(path=None, now=None):
    now = now or time.time()
    c = _db(path)
    try:
        return {a: {"last": KI._iso(t), "age_s": round(now - t), "said": json.loads(b or "{}")}
                for a, t, b in c.execute("SELECT agent, t, body FROM heartbeats")}
    finally:
        c.close()


def _status(agent, path, now):
    v = KI.status_view(now, path)
    items = {i: x for i, x in v["items"].items() if x.get("from") == agent}
    return 200, {"schema": KI.SCHEMA, "updated": v["updated"], "items": items, "heartbeat": heartbeats(path, now).get(agent)}


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["issue"] and len(a) == 2:
        print("issued; one-time token file:", issue(a[1]))
    elif a[:1] == ["revoke"] and len(a) == 2:
        print("revoked" if revoke(a[1]) else "no such agent")
    elif a[:1] == ["list"]:
        for k, v in (_secrets().get("agents") or {}).items():
            print(k, "revoked" if v.get("revoked") else "active", v.get("issued"), ",".join(v.get("scopes") or []))
    else:
        print(__doc__)
