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
AGENTS = ("muse", "dot", "claude", "chatgpt")  # chatgpt: a separate engineering correspondent, never a business voice
SCOPES = ("messages:write", "messages:read", "jobs", "heartbeat", "status", "files")
CHATGPT_SCOPES = ("messages:write", "messages:read", "heartbeat")
RATE = 120                     # requests per agent per minute
BAD_AUTH_RATE = 20             # failed logins per address per minute
MAX_BODY = 64 * 1024
FILE_MAX = 50 * 1024 * 1024    # one image, document, audio or video file
FILES = os.path.join(HERE, "team_files")
FILE_QUOTA = 300 * 1024 * 1024  # per agent, kept KEEP_DAYS
LEASE_DEFAULT = 1800
LEASE_MAX = 6 * 3600
KEEP_DAYS = 7
_LK = threading.Lock()
_HITS = {}


def _allowed_scopes(agent):
    return CHATGPT_SCOPES if agent == "chatgpt" else SCOPES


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
    c.execute("""CREATE TABLE IF NOT EXISTS files(id TEXT PRIMARY KEY, owner TEXT, name TEXT, mime TEXT, size INTEGER,
                 sha256 TEXT, t REAL, readers TEXT)""")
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
    d.setdefault("agents", {})[agent] = {"sha256": hashlib.sha256(tok.encode()).hexdigest(), "scopes": list(_allowed_scopes(agent)),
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
    h = h.strip().strip('"').strip()
    if h[:7].lower() != "bearer ":
        return None, None
    got = hashlib.sha256(h[7:].strip().strip('"').strip().encode()).hexdigest()
    for agent, a in (_secrets(secret).get("agents") or {}).items():
        if hmac.compare_digest(got, a.get("sha256") or "") and not a.get("revoked") and agent in AGENTS:
            return agent, set(a.get("scopes") or []) & set(_allowed_scopes(agent))
    return None, None


def _auth_why(headers):
    """what was wrong with the credential that arrived - shape and length only, never its content"""
    hs = {k.lower(): v for k, v in (headers or {}).items()}
    h = str(hs.get("authorization") or "").strip()
    if not h:
        other = [k for k in hs if k in ("x-api-key", "api-key", "token", "x-token", "x-auth-token")]
        return "no Authorization header arrived" + (" (a %s header did - use Authorization: Bearer <token>)" % other[0] if other else "")
    if h[:7].lower() != "bearer ":
        return "Authorization header does not start with 'Bearer ' (it starts with %r, %d chars)" % (h.split(" ")[0][:8], len(h))
    t = h[7:].strip().strip('"')
    tip = "" if t.startswith("kta_") else " - a team token starts with kta_"
    return "token not recognised: %d characters%s (check it was copied whole, no space or line break inside)" % (len(t), tip)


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
        # The engineering correspondent receives only Claude\'s explicitly addressed messages, not team broadcasts.
        if agent == "chatgpt" and (d != "claude" or "chatgpt" not in m["to"]):
            continue
        out[m["id"]] = m
    return out


# ---------- jobs = Kino's own delegation store (kino_delegate) ----------
# 2026-12-23 (owner: "connect the Team API to Kino's existing delegation job store, no parallel mission system; historical
# messages must not become executable jobs"): a job exists only when his decision gave it (kino_delegate.submit). The API
# adds the lease (one worker at a time) and writes the teammate's status file - the very file kino_delegate.check reads from
# Git - into the spool, so the result reaches him the same way whether it came by API or by Git.
def _DL():
    import kino_delegate as DL
    return DL


def _dpath(path):
    return None if path is None else path + ".deleg"


def status_dir(path=None):
    return os.path.join(KI._spool(path), "jobstatus")


def _job_doc(repo, jid, j):
    DL = _DL()
    try:
        d = json.load(open(os.path.join(repo, DL.ROOT, "jobs", DL.ME, jid + ".json"), encoding="utf-8"))
        if d.get("job_id") == jid:
            return d
    except Exception:
        pass
    return {"job_id": jid, "from": DL.ME, "to": j.get("to"), "task_type": j.get("type"), "priority": j.get("priority"),
            "created": KI._iso(j.get("t")), "deadline": KI._iso(j.get("deadline")) if j.get("deadline") else None,
            "brief": j.get("brief"), "inputs": j.get("inputs") or {}}


def _leases(c):
    c.execute("""CREATE TABLE IF NOT EXISTS leases(job_id TEXT PRIMARY KEY, agent TEXT, worker TEXT, lease_id TEXT,
                 lease_until REAL, claimed REAL, status TEXT, done REAL, result_hash TEXT)""")
    # 12-24 (Dot, La Courneuve job): her first claim's 200 was lost in a timeout, the retry got 409 against her own lease.
    # A worker may send its own claim_id: the same worker repeating the same claim_id gets the same lease back.
    try:
        c.execute("ALTER TABLE leases ADD COLUMN claim_id TEXT")
    except Exception:                                  # column already there
        pass


def _executable(agent, jid, path, now):
    """-> (job record, None) or (None, (code, answer)): his job, for this agent, still open, before its deadline"""
    DL = _DL()
    j = (DL._load(_dpath(path)).get("jobs") or {}).get(jid)
    if not j or j.get("to") != agent:
        return None, (404, {"error": "no job %s for you" % str(jid)[:120]})
    if j.get("status") not in DL.OPEN:
        return None, (409, {"job_id": jid, "status": j.get("status"), "error": "this job is %s - do not run it" % j.get("status")})
    if j.get("deadline") and now > float(j["deadline"]):
        return None, (410, {"job_id": jid, "status": "past_deadline", "error": "its deadline passed - do not run it"})
    return j, None


def _open_jobs(agent, repo, path=None, now=None):
    now = now or time.time()
    DL = _DL()
    st = DL._load(_dpath(path))
    c = _db(path)
    try:
        _leases(c)
        L = {r[0]: r for r in c.execute("SELECT job_id, worker, lease_until, status FROM leases WHERE agent=?", (agent,))}
    finally:
        c.close()
    out = []
    for jid, j in (st.get("jobs") or {}).items():
        if j.get("to") != agent or j.get("status") not in DL.OPEN or (j.get("deadline") and now > float(j["deadline"])):
            continue
        l = L.get(jid)
        if l and l[3] == "done":
            continue
        held = bool(l and l[3] == "claimed" and (l[2] or 0) > now)
        out.append(dict(_job_doc(repo, jid, j), lease={"held": held, "worker": l[1] if held else None,
                                                       "until": KI._iso(l[2]) if held else None}))
    out.sort(key=lambda x: (x["lease"]["held"], KI.PRIO.get(x.get("priority"), 2), x.get("created") or ""))
    return out


def _write_status(agent, jid, body, path):
    d = os.path.join(status_dir(path), agent)
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, jid + ".json")
    with open(f + ".tmp", "w", encoding="utf-8", newline="\n") as fh:
        json.dump(body, fh, ensure_ascii=False, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(f + ".tmp", f)


def _body(body):
    try:
        b = json.loads(body or b"{}")
        return (b, None) if isinstance(b, dict) else (None, "a JSON object is needed")
    except Exception as e:
        return None, "unreadable JSON: %s" % str(e)[:120]


def _claim(agent, jid, body, repo, path, now):
    if not KI.ID_RE.match(jid or ""):
        return 404, {"error": "unknown job"}
    b, err = _body(body)
    if err:
        return 400, {"status": "invalid", "errors": [err]}
    j, bad = _executable(agent, jid, path, now)
    if bad:
        return bad
    worker = str(b.get("worker") or agent)[:80]
    cid = str(b.get("claim_id") or "")[:80]
    lease = max(60, min(LEASE_MAX, int(_num(b.get("lease_s")) or LEASE_DEFAULT)))
    c = _db(path)
    try:
        _leases(c)
        c.execute("BEGIN IMMEDIATE")
        r = c.execute("SELECT worker, lease_id, lease_until, status, claim_id FROM leases WHERE job_id=?", (jid,)).fetchone()
        same = bool(r and r[0] == worker and (b.get("lease_id") == r[1] or (cid and cid == r[4])))
        if r and r[3] == "done":
            c.execute("COMMIT")
            return 409, {"job_id": jid, "status": "done", "error": "already finished - do not run it again"}
        if r and r[3] == "claimed" and (r[2] or 0) > now and not same:
            c.execute("COMMIT")
            return 409, {"job_id": jid, "status": "claimed", "worker": r[0], "lease_until": KI._iso(r[2]),
                         "error": "another worker holds it - do not run it"}
        renew = bool(r and r[3] == "claimed" and (r[2] or 0) > now)
        lid = r[1] if renew else secrets.token_hex(8)
        c.execute("INSERT OR REPLACE INTO leases(job_id, agent, worker, lease_id, lease_until, claimed, status, done, "
                  "result_hash, claim_id) VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (jid, agent, worker, lid, now + lease, now, "claimed", None, None, cid or (r[4] if renew else None)))
        c.execute("COMMIT")
    finally:
        c.close()
    if not renew:
        _write_status(agent, jid, {"schema_version": 1, "job_id": jid, "status": "accepted", "updated": KI._iso(now),
                                   "by": agent, "worker": worker, "via": "team_api"}, path)
    _log("JOB %s %s by %s/%s until %s" % ("RENEW" if renew else "CLAIM", jid, agent, worker, KI._iso(now + lease)))
    return 200, {"job_id": jid, "status": "claimed", "worker": worker, "lease_id": lid, "lease_until": KI._iso(now + lease),
                 "renewed": renew, "job": _job_doc(repo, jid, j)}


def _num(x):
    try:
        return float(x)
    except Exception:
        return None


def _result(agent, jid, body, repo, path, now):
    if not KI.ID_RE.match(jid or ""):
        return 404, {"error": "unknown job"}
    b, err = _body(body)
    if err:
        return 400, {"status": "invalid", "errors": [err]}
    errs = []
    status = b.get("status") or "done"
    if status not in ("done", "failed", "rejected", "running"):
        errs.append("status must be done, failed, rejected or running")
    res = b.get("result") if isinstance(b.get("result"), dict) else {}
    if status == "done" and not (str(res.get("summary") or "").strip() or res.get("findings") or res.get("files")):
        errs.append("a done result needs result.summary, result.findings or result.files")
    files = []
    for x in (res.get("files") or [])[:12]:
        if isinstance(x, dict) and x.get("file_id"):
            code, f = get_file(agent, str(x["file_id"]), path, meta_only=True)
            if code != 200:
                errs.append("file %s: %s" % (str(x["file_id"])[:40], f.get("error")))
            files.append({"file_id": x["file_id"], "caption": str(x.get("caption") or "")[:200]})
        elif isinstance(x, dict) and str(x.get("url") or "").startswith("https://"):
            files.append({"url": str(x["url"])[:400], "caption": str(x.get("caption") or "")[:200]})
        else:
            errs.append("result.files items are {file_id} (uploaded with POST /files) or {url: https://...}")
    if errs:
        return 400, {"status": "invalid", "errors": errs}
    j, bad = _executable(agent, jid, path, now)
    h = hashlib.sha256(json.dumps({k: b.get(k) for k in ("status", "result", "evidence", "error")}, sort_keys=True,
                                  default=str).encode()).hexdigest()
    c = _db(path)
    try:
        _leases(c)
        c.execute("BEGIN IMMEDIATE")
        r = c.execute("SELECT worker, lease_id, lease_until, status, result_hash FROM leases WHERE job_id=?", (jid,)).fetchone()
        if r and r[3] == "done":                           # a result sent twice: the same one is fine, another is refused
            c.execute("COMMIT")
            return (200, {"job_id": jid, "status": "done", "duplicate": True}) if r[4] == h else \
                (409, {"job_id": jid, "status": "done", "error": "this job already has a different result"})
        if bad:
            c.execute("COMMIT")
            return bad
        if not r or r[3] != "claimed" or b.get("lease_id") != r[1]:
            c.execute("COMMIT")
            return 409, {"job_id": jid, "error": "claim the job first and send its lease_id"}
        if (r[2] or 0) <= now:
            c.execute("COMMIT")
            return 409, {"job_id": jid, "error": "your lease ran out - claim again (if nobody else took it) and resend"}
        st = {"schema_version": 1, "job_id": jid, "status": status, "updated": KI._iso(now), "by": agent, "worker": r[0],
              "via": "team_api", "result": dict(res, files=files) if res or files else {},
              "evidence": b.get("evidence") if isinstance(b.get("evidence"), list) else [],
              "error": b.get("error") if isinstance(b.get("error"), dict) else ({"message": str(b["error"])[:300]} if b.get("error") else {}),
              "cost": b.get("cost") if isinstance(b.get("cost"), dict) else {}}
        if status != "running":
            st["finished"] = KI._iso(now)
        _write_status(agent, jid, st, path)                # durable first; the lease row then says done
        if status != "running":
            c.execute("UPDATE leases SET status='done', done=?, result_hash=? WHERE job_id=?", (now, h, jid))
        c.execute("COMMIT")
    except Exception:
        try:
            c.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        c.close()
    _log("JOB %s %s by %s (%d file(s))" % (status.upper(), jid, agent, len(files)))
    try:
        open(KI.WAKE if path is None else path + ".wake", "a").close()      # his inbox loop looks at once
    except Exception:
        pass
    return 202, {"job_id": jid, "status": status, "stored": True,
                 "note": "Kino reads it on his next round (seconds to a few minutes); nothing more to send"}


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
        why = _auth_why(headers)                  # 12-23: the refusal says what arrived (never the token itself)
        _log("401 %s %s from %s: %s" % (method, pth[:80], ip, why))
        return 401, {"error": "Authorization: Bearer <your agent token> needed", "why": why}
    if not _rate(agent, RATE, now):
        return 429, {"error": "rate limit %d/min - slow down and retry with the same id" % RATE}
    upload = sub == ["files"] and method == "POST"
    if body and len(body) > (FILE_MAX if upload else MAX_BODY):
        return 413, {"error": "body over %d bytes" % (FILE_MAX if upload else MAX_BODY)}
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
        r = need("jobs") or (200, {"jobs": _open_jobs(agent, repo, path, now), "schema": KI.SCHEMA,
                                   "how": "claim -> lease_id -> result with that lease_id before lease_until"})
    elif len(sub) == 3 and sub[0] == "jobs" and sub[2] == "claim" and method == "POST":
        r = need("jobs") or _claim(agent, sub[1], body, repo, path, now)
    elif len(sub) == 3 and sub[0] == "jobs" and sub[2] == "result" and method == "POST":
        r = need("jobs") or _result(agent, sub[1], body, repo, path, now)
    elif sub == ["heartbeat"] and method == "POST":
        r = need("heartbeat") or _heartbeat(agent, body, path, now)
    elif sub == ["status"] and method == "GET":
        r = need("status") or _status(agent, path, now)
    elif upload:
        r = need("files") or put_file(agent, body, q.get("name") or "", (q.get("to") or "").split(","), path, now)
    elif sub == ["files"] and method == "GET":
        r = need("files") or (200, {"files": list_files(agent, path)})
    elif len(sub) == 2 and sub[0] == "files" and method == "GET":
        r = need("files") or get_file(agent, sub[1], path)
    elif sub and sub[0] == "conv":            # 2026-12-26 one conversation core: a hand's channel thread in, Kino's words out
        r = need("messages:write" if method == "POST" else "messages:read") or _conv(agent, method, sub, body, q, now)
    if r is None:
        r = 404, {"error": "unknown path or method", "api": PREFIX}
    _log("%d %s %s %s" % (r[0], agent, method, pth[len(PREFIX):][:80]))
    return r


# ---------- one conversation core (kino_conv), 2026-12-26 ----------
# POST conv            {"channel": "instagram", "ident": "<their handle>", "messages": [{"id", "dir": "in|out", "t", "text"}],
#                       "complete": true|false}  -> the thread as the channel shows it (same ids = same messages)
#                      {"channel", "ident", "error": "<why the thread could not be read>"} -> history marked missing
# GET  conv/outbox     -> Kino's exact approved words for you to send (each once, on that channel, unchanged)
# POST conv/outbox/<id>/result {"status": "sent|delivered|failed", "message_id", "error"} -> the same history
def _conv(agent, method, sub, body, q, now):
    import kino_conv as KCV
    try:
        b = json.loads(body or b"{}") if method == "POST" else {}
    except Exception:
        return 400, {"error": "body must be JSON"}
    if sub == ["conv"] and method == "POST":
        if not b.get("channel") or not b.get("ident"):
            return 400, {"error": "channel and ident needed"}
        if b.get("error"):
            return 200, KCV.history_failed(agent, b["channel"], b["ident"], b["error"])
        msgs = b.get("messages")
        if not isinstance(msgs, list) or len(msgs) > 200:
            return 400, {"error": "messages: a list of at most 200 {id, dir, t, text}"}
        r = KCV.sync_thread(agent, b["channel"], b["ident"], msgs, complete=bool(b.get("complete")), now=now)
        return (400 if r.get("error") else 200), r
    if sub == ["conv", "outbox"] and method == "GET":
        return 200, {"outbox": KCV.outbox(agent), "rule": "right before sending, POST conv/drafts/<id>/claim {sha256}; send "
                                                         "only on 200, exactly once; then POST conv/outbox/<id>/result. A 409 "
                                                         "means replaced, cancelled or stale: do not send."}
    if len(sub) == 4 and sub[1] == "drafts" and sub[3] == "claim" and method == "POST":
        try:                                   # 12-26 version guard: right before a send, exact id + text hash, once
            did = int(sub[2])
        except Exception:
            return 400, {"error": "draft id is a number"}
        return KCV.claim(agent, did, b.get("sha256"), now=now)
    if len(sub) == 4 and sub[1] == "outbox" and sub[3] == "result" and method == "POST":
        try:
            did = int(sub[2])
        except Exception:
            return 400, {"error": "draft id is a number"}
        return KCV.hand_result(agent, did, b.get("status"), ext_id=b.get("message_id"), error=b.get("error") or "", now=now)
    return None


# ---------- files (images, documents) ----------
# 2026-12-23 (owner: real image and document exchange). The bytes go up raw (Content-Type + ?name=&to=), are checked by
# their own first bytes (never by the name), stored once under their sha256, and read back only by the uploader, the agents
# named in `to`, and Kino. A message points at a file with "attachments": [{"file_id": ...}].
_KINDS = ((b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"), (b"GIF8", "image/gif"),
          (b"%PDF-", "application/pdf"), (b"ID3", "audio/mpeg"), (b"OggS", "audio/ogg"), (b"fLaC", "audio/flac"),
          (b"\x1aE\xdf\xa3", "video/webm"))
_ZIP_EXT = {".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}
_TEXT_EXT = {".txt": "text/plain", ".md": "text/markdown", ".csv": "text/csv", ".json": "application/json",
             ".html": "text/plain", ".svg": "text/plain"}       # html/svg kept as plain text: never served as a live page
FILE_ID_RE = __import__("re").compile(r"^f-[0-9a-f]{24}$")


def _kind(data, name):
    ext = os.path.splitext(name.lower())[1]
    for magic, mime in _KINDS:
        if data.startswith(magic):
            return mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "audio/wav"
    if data[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "audio/mpeg"
    if data[4:8] == b"ftyp":                       # mp4 / m4a / mov
        return {".m4a": "audio/mp4", ".mov": "video/quicktime"}.get(ext, "video/mp4")
    if data.startswith(b"PK\x03\x04") and ext in _ZIP_EXT:
        import io
        import zipfile
        try:
            names = zipfile.ZipFile(io.BytesIO(data)).namelist()
        except Exception:
            return None
        return _ZIP_EXT[ext] if "[Content_Types].xml" in names else None
    if ext in _TEXT_EXT:
        try:
            data.decode("utf-8")
            return _TEXT_EXT[ext]
        except UnicodeDecodeError:
            return None
    return None


def _safe_name(name):
    base = os.path.basename(str(name or "").replace("\\", "/")).strip()[:120]
    return "".join(ch if ch.isalnum() or ch in "._- " else "_" for ch in base) or "file"


def put_file(agent, data, name, to, path=None, now=None, files_dir=None):
    """-> (code, answer). Also Kino's own way to send a file (agent="kino")."""
    now = now or time.time()
    if not data:
        return 400, {"error": "empty body - send the file's bytes as the request body"}
    if len(data) > FILE_MAX:
        return 413, {"error": "file over %d bytes" % FILE_MAX}
    name = _safe_name(name)
    mime = _kind(data, name)
    if not mime:
        return 415, {"error": "type not accepted: png, jpeg, gif, webp, pdf, docx, xlsx, pptx, txt, md, csv, json, mp3, wav, "
                              "ogg, flac, m4a, mp4, mov, webm "
                              "(checked by content; office files need their extension in ?name=)"}
    readers = sorted({x.strip() for x in to if x and x.strip() in AGENTS + ("kino",)} - {agent})
    sha = hashlib.sha256(data).hexdigest()
    fid = "f-" + hashlib.sha256((agent + ":" + sha).encode()).hexdigest()[:24]
    d = files_dir or (os.path.join(os.path.dirname(path), "team_files") if path else FILES)
    c = _db(path)
    try:
        c.execute("BEGIN IMMEDIATE")
        old = c.execute("SELECT readers FROM files WHERE id=?", (fid,)).fetchone()
        if old:                                         # the same bytes again: one copy, the readers widened
            rs = sorted(set(json.loads(old[0] or "[]")) | set(readers))
            c.execute("UPDATE files SET readers=? WHERE id=?", (json.dumps(rs), fid))
            c.execute("COMMIT")
            return 200, {"file_id": fid, "duplicate": True, "size": len(data), "type": mime, "readers": rs}
        used = c.execute("SELECT COALESCE(SUM(size),0) FROM files WHERE owner=? AND t>?",
                         (agent, now - KEEP_DAYS * 86400)).fetchone()[0]
        if used + len(data) > FILE_QUOTA:
            c.execute("ROLLBACK")
            return 507, {"error": "file quota full for %d days" % KEEP_DAYS}
        os.makedirs(d, exist_ok=True)
        tmp = os.path.join(d, fid + ".tmp")
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, os.path.join(d, fid))
        c.execute("INSERT INTO files VALUES(?,?,?,?,?,?,?,?)", (fid, agent, name, mime, len(data), sha, now, json.dumps(readers)))
        c.execute("COMMIT")
    except Exception:
        try:
            c.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        c.close()
    _log("file %s from %s: %s %s %d bytes to %s" % (fid, agent, name, mime, len(data), ",".join(readers) or "-"))
    return 201, {"file_id": fid, "size": len(data), "type": mime, "sha256": sha, "name": name, "readers": readers}


def _can_read(agent, row):
    owner, readers = row[0], json.loads(row[1] or "[]")
    return agent == owner or agent == "kino" or agent in readers


def list_files(agent, path=None):
    c = _db(path)
    try:
        return [{"file_id": i, "from": o, "name": n, "type": m, "size": z, "sha256": h, "uploaded": KI._iso(t)}
                for i, o, n, m, z, h, t, r in c.execute("SELECT * FROM files ORDER BY t DESC LIMIT 200")
                if _can_read(agent, (o, r))]
    finally:
        c.close()


def get_file(agent, fid, path=None, files_dir=None, meta_only=False):
    """-> (200, {"_raw": bytes, "_type", "_name", "_sha256"}) for the uploader, the named readers and Kino"""
    if not FILE_ID_RE.match(fid or ""):
        return 404, {"error": "unknown file"}
    c = _db(path)
    try:
        row = c.execute("SELECT owner, readers, name, mime, sha256 FROM files WHERE id=?", (fid,)).fetchone()
    finally:
        c.close()
    if not row or not _can_read(agent, row):           # someone else's file looks exactly like a missing one
        return 404, {"error": "unknown file"}
    d = files_dir or (os.path.join(os.path.dirname(path), "team_files") if path else FILES)
    if meta_only:
        return (200, {"file_id": fid, "type": row[3], "name": row[2]}) if os.path.exists(os.path.join(d, fid)) else \
            (410, {"error": "file expired"})
    try:
        data = open(os.path.join(d, fid), "rb").read()
    except OSError:
        return 410, {"error": "file expired"}
    if hashlib.sha256(data).hexdigest() != row[4]:
        return 500, {"error": "stored file damaged - ask the sender to upload it again"}
    return 200, {"_raw": data, "_type": row[3], "_name": row[2], "_sha256": row[4]}


def grant(agent, scope, secret=None):
    """adds a scope to an existing credential (the token itself does not change)"""
    d = _secrets(secret)
    a = (d.get("agents") or {}).get(agent)
    if not a or agent not in AGENTS or scope not in _allowed_scopes(agent):
        return False
    a["scopes"] = sorted(set(a.get("scopes") or []) | {scope})
    _save_secrets(d, secret)
    return True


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
    elif a[:1] == ["grant"] and len(a) == 3:
        print("granted" if grant(a[1], a[2]) else "no such agent or scope")
    else:
        print(__doc__)
