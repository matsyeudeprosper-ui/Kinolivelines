"""Kino's commercial inbox (12-23, owner's 10 points after the lost Evry / Limours messages).

One durable queue (SQLite) for everything a teammate (Muse, Dot, Claude) sends him on the Bridge:

  ingest  -> every message file from the others is read in the shared schema (kl-coord/1, old shapes normalised, real
             errors named), stored once (unique id), and ACKNOWLEDGED at once - no model call, no waiting on anything.
  decide  -> pending events, most urgent first, go to his own decision (kino_coordination.think) in a lean round of their
             own: no hunting, no publishing, no long work session in front of them. An event is marked processed only
             after ITS OWN decision came back; a refused or failed call keeps it, with a retry time and the blocker named.
  journal -> every step (received, acknowledged, assessing, decided, dispatched, reply, booking, payment, blocker) with
             its time, published for the team on the Bridge (radar/coordination/status/kino-inbox.json).

Git stays the shared evidence; this queue is the execution truth. Kino still makes every decision (no rule decides for
him); ceilings, privacy, consent, platform permissions and per-person locks are untouched.
"""
import glob
import json
import os
import re
import sqlite3
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "kino_inbox.db")
LOG = os.path.join(HERE, "kino_inbox.log")
WAKE = os.path.join(HERE, "kino_inbox.wake")         # touched by the Team API on a new message -> the loop looks at once
SPOOL = os.path.join(HERE, "team_spool")              # 12-23: messages received by the Team API, before their Git archive copy
ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,120}$")       # a message id is also its file name
SCHEMA = "kl-coord/1"
STATUS_REL = "radar/coordination/status/kino-inbox.json"
SCHEMA_REL = "radar/coordination/SCHEMA.md"
PRIO = {"urgent": 0, "high": 1, "normal": 2, "low": 3}
BACKOFF = (60, 120, 300, 600, 1200)                  # a refused decision is tried again soon, then less often
BATCH = 12                                           # events shown to one decision (all of them are marked, none lost)
LEASE_S = 300
_LK = threading.RLock()
URL_RE = re.compile(r"https?://[^\s)\]>\"']+")       # structure (a link), not meaning


def _log(s, log=None):
    try:
        with open(log or LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), s))
    except Exception:
        pass


def _iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def _ts(s):
    if isinstance(s, (int, float)):
        return float(s)
    if not isinstance(s, str) or not s.strip():
        return None
    from datetime import datetime, timezone
    try:
        d = datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
    except Exception:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.timestamp()


# ------------------------------------------------------------------------------------------------ schema
PARTIES = ("kino", "muse", "dot", "claude", "chatgpt")
ENGINEERING_TYPES = ("finding", "feedback", "correction", "recommendation", "question", "acknowledgement", "status")
TYPES = ("research_request", "finding", "opportunity", "feedback", "correction", "recommendation", "question", "decision",
         "acknowledgement", "status")


def normalize(raw, sender_dir=None):
    """(message, errors, warnings) in kl-coord/1. Old shapes are accepted (a warning says what was changed); errors mean
    the message cannot be trusted as written (who sent it, what it is) and are published back to the sender."""
    err, warn = [], []
    if not isinstance(raw, dict):
        return None, ["not a JSON object"], warn
    m = dict(raw)
    if not isinstance(m.get("id"), str) or not m["id"].strip():
        err.append("no id")
    if m.get("from") not in PARTIES:
        err.append("from must be one of %s (got %r)" % ("/".join(PARTIES), m.get("from")))
    elif sender_dir and sender_dir != m["from"]:
        err.append("file sits in messages/%s/ but says from=%s" % (sender_dir, m["from"]))
    to = m.get("to")
    if isinstance(to, str):
        m["to"] = [x.strip() for x in to.replace(";", ",").split(",") if x.strip()]
        warn.append("to was one name, read as a list")
    elif not isinstance(to, list):
        m["to"] = []
        err.append("no recipient (to)")
    if not m.get("created"):
        if m.get("created_at"):
            m["created"] = m["created_at"]
            warn.append("created_at read as created")
        else:
            err.append("no created time")
    if m.get("created") and _ts(m["created"]) is None:
        err.append("created is not a readable time: %r" % m.get("created"))
    if not m.get("reply_to") and m.get("in_reply_to"):
        m["reply_to"] = m["in_reply_to"]
        warn.append("in_reply_to read as reply_to")
    if not m.get("type"):
        m["type"] = "finding"
        warn.append("no type, read as finding")
    elif m["type"] not in TYPES:
        warn.append("type %r read as finding (kept as kind)" % m["type"])
        m["kind"], m["type"] = m["type"], "finding"
    p = str(m.get("priority") or "normal").lower()
    m["priority"] = p if p in PRIO else "normal"
    at = m.get("attachments")                    # 12-23: files sent with a message - {file_id} from POST /files, or https
    if at is not None:
        if not isinstance(at, list):
            err.append("attachments must be a list of {file_id} or {url}")
        else:
            ok = []
            for x in at[:12]:
                if isinstance(x, dict) and re.match(r"^f-[0-9a-f]{24}$", str(x.get("file_id") or "")):
                    ok.append({"file_id": x["file_id"], "caption": str(x.get("caption") or "")[:200],
                               **{k: str(x[k])[:120] for k in ("name", "type") if x.get(k)}})
                elif isinstance(x, dict) and str(x.get("url") or "").startswith("https://"):
                    ok.append({"url": str(x["url"])[:400], "caption": str(x.get("caption") or "")[:200]})
                else:
                    err.append("attachment %r: give {file_id} (uploaded with POST /files) or {url: https://...}" % str(x)[:80])
            m["attachments"] = ok
    # ChatGPT is an engineering correspondent, not an operator or a source of commercial instructions.
    if m.get("from") == "chatgpt":
        if m["to"] != ["claude"]:
            err.append("chatgpt may address only claude directly")
        if m.get("type") not in ENGINEERING_TYPES or m.get("kind"):
            err.append("chatgpt may send engineering correspondence only")
        if not str(m.get("id") or "").startswith("chatgpt-"):
            err.append("chatgpt message id must start with chatgpt-")
        if m.get("attachments"):
            err.append("chatgpt engineering messages do not support attachments")
    m.setdefault("schema", SCHEMA if not warn else "legacy")
    return m, err, warn


def record_of(m):
    """the structured commercial record kept with the event: source evidence, dates, contact route, mandate - from the
    message's own fields and links (what a teammate states), never guessed from wording"""
    o = m.get("opportunity") if isinstance(m.get("opportunity"), dict) else {}
    body = str(m.get("body") or "")
    urls = list(dict.fromkeys([str(e.get("url")) for e in (m.get("evidence") or []) if isinstance(e, dict) and e.get("url")]
                              + URL_RE.findall(body)))[:8]
    return {"opp_id": o.get("opp_id") or m.get("opp_id") or m.get("lead_id") or None,
            "subject": str(m.get("subject") or "")[:200],
            "source_urls": urls,
            "posted": o.get("posted"), "seen_by_sender": o.get("found") or m.get("created"),
            "where": o.get("location") or o.get("where"), "budget": o.get("budget"),
            "contact_route": o.get("contact_route"), "contact_permission": o.get("contact_permission"),
            "provider_uid": o.get("provider_uid"), "mandate": o.get("mandate"),
            "deadline": o.get("deadline") or m.get("expires"),
            "recommended_action": o.get("recommended_action")}


# ------------------------------------------------------------------------------------------------ the store
def _db(path=None):
    c = sqlite3.connect(path or DB, timeout=30, isolation_level=None)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA busy_timeout=30000")
    c.execute("""CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, sender TEXT, type TEXT, subject TEXT,
                 priority INTEGER, created REAL, received REAL, acked REAL, deadline REAL, status TEXT, attempts INTEGER,
                 next_try REAL, lease_until REAL, decided REAL, decision TEXT, blocker TEXT, errors TEXT, warnings TEXT,
                 raw TEXT, record TEXT, reply_to TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS journal(n INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT, t REAL, stage TEXT,
                 detail TEXT)""")
    c.execute("CREATE INDEX IF NOT EXISTS ev_pending ON events(status, priority, next_try)")
    return c


def note(event_id, stage, detail="", t=None, path=None):
    c = _db(path)
    try:
        c.execute("INSERT INTO journal(event_id,t,stage,detail) VALUES(?,?,?,?)",
                  (event_id, t or time.time(), stage, str(detail or "")[:600]))
    finally:
        c.close()


def _spool(path):
    return SPOOL if path is None else os.path.join(os.path.dirname(path), "team_spool")


def ingest(repo, now=None, path=None, me="kino", handled=None, files=None):
    """every message file from the others -> stored once and acknowledged. -> list of new event ids.
    handled = ids the old round already decided (first run): stored as done, never asked again. An expired message is
    stored as expired (its freshness is checked when it arrives, also for the ones recovered from the old loss)."""
    now = now or time.time()
    new = []
    c = _db(path)
    try:
        known = {r[0] for r in c.execute("SELECT id FROM events")}
        if handled is None and not known and path is None:
            try:
                import kino_coordination as KC
                handled = set(KC._state().get("seen") or [])
            except Exception:
                handled = set()
        handled = handled or set()
        if files is None:                       # the Git copy first, then what the Team API received (same ids = one event)
            files = sorted(glob.glob(os.path.join(repo, "radar", "coordination", "messages", "*", "*.json"))) + \
                    sorted(glob.glob(os.path.join(_spool(path), "*", "*.json")))
        for p in files:
            d = os.path.basename(os.path.dirname(p))
            if d == me:
                continue
            fid = os.path.basename(p)[:-5]
            try:
                raw = json.load(open(p, encoding="utf-8"))
            except Exception as e:
                raw, perr = None, "unreadable JSON: %s" % str(e)[:120]
            else:
                perr = None
            m, err, warn = normalize(raw, d) if raw is not None else (None, [perr], [])
            eid = (m or {}).get("id") or fid
            if eid in known:
                continue
            known.add(eid)
            if m is not None and me not in (m.get("to") or []) and "all" not in (m.get("to") or []) and not err:
                status = "not_for_me"
            elif err:
                status = "invalid"
            elif eid in handled or m["type"] == "acknowledgement":
                status = "done"
            elif m.get("expires") and (_ts(m["expires"]) or now + 1) < now:
                status = "expired"
            else:
                status = "acked"
            created = _ts((m or {}).get("created")) or os.path.getmtime(p)
            rec = record_of(m) if m else {}
            dl = _ts(rec.get("deadline"))
            if dl is None and m and m.get("expires"):
                dl = _ts(m["expires"])
            c.execute("INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (eid, d, (m or {}).get("type"), str((m or {}).get("subject") or "")[:200],
                       PRIO.get((m or {}).get("priority"), 2), created, now, now if status != "not_for_me" else None, dl,
                       status, 0, now, 0, None, None, None, json.dumps(err), json.dumps(warn),
                       json.dumps(m if m is not None else raw, ensure_ascii=False)[:20000], json.dumps(rec, ensure_ascii=False),
                       (m or {}).get("reply_to") or (m or {}).get("in_reply_to")))
            if status in ("not_for_me", "done"):
                continue
            new.append(eid)
            c.execute("INSERT INTO journal(event_id,t,stage,detail) VALUES(?,?,?,?)", (eid, now, "received",
                      "from %s, sent %s, %d s on the way" % (d, _iso(created), max(0, now - created))))
            if status == "invalid":
                c.execute("INSERT INTO journal(event_id,t,stage,detail) VALUES(?,?,?,?)", (eid, now, "invalid", "; ".join(err)))
            elif status == "expired":
                c.execute("INSERT INTO journal(event_id,t,stage,detail) VALUES(?,?,?,?)", (eid, now, "expired",
                          "arrived after its own expiry %s - not assessed" % m.get("expires")))
            else:
                c.execute("INSERT INTO journal(event_id,t,stage,detail) VALUES(?,?,?,?)", (eid, now, "acknowledged",
                          "stored; %s" % ("; ".join(warn) if warn else "schema ok")))
    finally:
        c.close()
    return new


def receive(sender, body, now=None, path=None, repo=None):
    """the Team API's door: one message from a teammate -> stored durably and acknowledged, no AI call.
    -> (http code, answer dict). Nothing is refused silently: every refusal names its errors."""
    now = now or time.time()
    try:
        raw = json.loads(body.decode("utf-8") if isinstance(body, bytes) else body)
    except Exception as e:
        return 400, {"status": "invalid", "errors": ["unreadable JSON: %s" % str(e)[:120]], "schema": SCHEMA}
    if not isinstance(raw, dict):
        return 400, {"status": "invalid", "errors": ["a message is one JSON object"], "schema": SCHEMA}
    raw.setdefault("from", sender)
    if str(raw.get("from")).strip().lower() != sender:
        return 403, {"status": "refused", "errors": ["from must be your own name (%s)" % sender], "schema": SCHEMA}
    raw.setdefault("created", _iso(now))
    m, err, warn = normalize(raw, sender)
    if sender == "chatgpt" and err:  # no rejected engineering submission enters the commercial queue
        return 400, {"status": "invalid", "errors": err, "schema": SCHEMA}
    if m and m.get("attachments") and not err:   # each file must exist and be readable by its sender (no borrowed ids)
        import kino_team_api as KT
        bad = []
        for x in m["attachments"]:
            if x.get("file_id"):
                code, f = KT.get_file(sender, x["file_id"], path, meta_only=True)
                if code != 200:
                    bad.append("attachment %s: %s - upload it first with POST /files" % (x["file_id"], f.get("error")))
                else:
                    x.update(name=f.get("name"), type=f.get("type"))
        if bad:                                  # refused with its reasons, nothing stored: send again once uploaded
            return 400, {"status": "invalid", "errors": bad, "schema": SCHEMA}
        raw["attachments"] = m["attachments"]
    eid = str((m or {}).get("id") or raw.get("id") or "")
    if not ID_RE.match(eid):
        return 400, {"status": "invalid", "errors": (err or []) + ["id: letters, digits, . _ - only, at most 120"], "schema": SCHEMA}
    c = _db(path)
    try:
        r = c.execute("SELECT status, acked FROM events WHERE id=?", (eid,)).fetchone()
    finally:
        c.close()
    if r:                                       # the same id twice (a retry, or the Git copy came first) -> one event
        return 200, {"id": eid, "status": r[0], "duplicate": True, "schema": SCHEMA}
    d = os.path.join(_spool(path), sender)
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, eid + ".json")
    tmp = f + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(raw, fh, ensure_ascii=False, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, f)
    ingest(repo or "", now, path, files=[f])
    c = _db(path)
    try:
        r = c.execute("SELECT status FROM events WHERE id=?", (eid,)).fetchone()
        if r:
            c.execute("INSERT INTO journal(event_id,t,stage,detail) VALUES(?,?,?,?)", (eid, now, "via_api", "received by the Team API"))
    finally:
        c.close()
    try:
        open(WAKE if path is None else path + ".wake", "w").close()
    except Exception:
        pass
    st = r[0] if r else "invalid"
    code = 400 if st == "invalid" else 202
    return code, {"id": eid, "status": st, "errors": err, "schema_notes": warn, "schema": SCHEMA,
                  "received": _iso(now), "duplicate": False}


def job_results(repo, now=None, path=None, leads=None):
    """2026-12-23 (owner: results while they still matter): his delegation check (file reads, no model) runs in the fast
    round too; every job that just ended becomes one commercial-inbox event from that teammate, decided like any other
    submission - and is marked shown so the full round does not ask him about it again. A result about a lead stays on it.
    -> new event ids"""
    import kino_coordination as KC
    DL = KC._dl()
    if not DL:
        return []
    now = now or time.time()
    dpath = None if path is None else path + ".deleg"
    ended = [j for j in DL.check(repo, now, dpath) if not j.get("chat") and not j.get("mission")]
    files, mark, notes = [], [], {}
    for j in ended:
        mark.append(j["job_id"])
        if j.get("probe"):                              # the engineer's probe job: it ends, nobody decides about it
            continue
        r = j.get("result") or {}
        fl = [x for x in (r.get("files") or []) if isinstance(x, dict)]
        body = "%s job %s: %s.\n%s" % (j.get("type"), j["job_id"], j.get("status"), str(r.get("summary") or "")[:600])
        for x in (r.get("findings") or [])[:8]:
            body += "\n- %s (%s)" % (str(x.get("claim") or "")[:300], str(x.get("source") or "")[:200])
        if fl:
            body += "\nfiles: " + "; ".join("%s %s%s" % (x.get("kind"), x.get("name") or x.get("url") or x.get("what") or "",
                                                         " (%s)" % x["why"] if x.get("why") else "") for x in fl)
        if j.get("error"):
            body += "\nerror: %s" % str((j.get("error") or {}).get("message") or j.get("error"))[:300]
        m = {"schema": SCHEMA, "id": "%s-result-%s" % (j["to"], j["job_id"])[:120], "from": j["to"], "to": ["kino"],
             "type": "job_result", "created": _iso(j.get("end_t") or now), "priority": j.get("priority") or "normal",
             "subject": "%s result (%s)" % (j.get("type"), j.get("status")), "body": body[:4000],
             "lead_id": j.get("lead_id"), "reply_to": j.get("reply_to_message") or None, "job_id": j["job_id"]}
        d = os.path.join(_spool(path), "results", j["to"])
        os.makedirs(d, exist_ok=True)
        f = os.path.join(d, m["id"] + ".json")
        with open(f, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(m, fh, ensure_ascii=False, indent=1)
        files.append(f)
        if j.get("lead_id") and leads is not None:
            u = KC._find(leads, j["lead_id"])
            if u:
                notes.setdefault(u, []).append({"from": j["to"], "id": j["job_id"], "type": "job_result", "at": _iso(now),
                                                "text": ("%s: %s" % (j.get("type"), r.get("summary") or ""))[:520]})
    if mark:
        DL.mark_shown(mark, dpath)
    if notes:
        import kino_demand as KD

        def f2(d):
            for u, xs in notes.items():
                if u in d["leads"]:
                    d["leads"][u]["partner_notes"] = (d["leads"][u].get("partner_notes") or []) + xs
        KD._mut(f2, None)
    return ingest(repo, now, path, files=files) if files else []


def archive_spool(repo, path=None):
    """Kino's archive job: what the Team API received gets its Git copy (same id, same folder) -> repo-relative paths to
    commit. A message already in Git (sent both ways) is not copied again; the spool copy goes once Git holds it."""
    out = []
    for f in sorted(glob.glob(os.path.join(_spool(path), "*", "*.json"))):
        d = os.path.basename(os.path.dirname(f))
        if d == "jobstatus":
            continue
        rel = "radar/coordination/messages/%s/%s" % (d, os.path.basename(f))
        dst = os.path.join(repo, rel)
        if os.path.exists(dst):
            try:
                import kino_coordination as KC
                tracked = KC._git("ls-files", "--error-unmatch", "--", rel, repo=repo).returncode == 0 if path is None else True
            except Exception:
                tracked = False
            if tracked:
                try:
                    os.remove(f)
                except Exception:
                    pass
                continue
        else:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(f, "rb") as a, open(dst + ".tmp", "wb") as b:
                b.write(a.read())
            os.replace(dst + ".tmp", dst)
        out.append(rel)
    # 2026-12-23: job statuses sent through the API get their Git copy too (same path a Git-only teammate writes);
    # they move (accepted -> done), so the copy follows the spool and the spool file stays
    for f in sorted(glob.glob(os.path.join(_spool(path), "jobstatus", "*", "*.json"))):
        rel = "radar/coordination/jobs/status/%s/%s" % (os.path.basename(os.path.dirname(f)), os.path.basename(f))
        dst = os.path.join(repo, rel)
        data = open(f, "rb").read()
        try:
            same = open(dst, "rb").read() == data
        except OSError:
            same = False
        if not same:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst + ".tmp", "wb") as fh:
                fh.write(data)
            os.replace(dst + ".tmp", dst)
            out.append(rel)
        elif path is None:
            # 12-24: a copy a wake round (no push) wrote was never committed; 'same' then skipped it forever - Dot saw two
            # done jobs missing from Git. A copy Git does not hold yet goes with this round's commit.
            try:
                import kino_coordination as KC
                if (KC._git("status", "--porcelain", "--", rel, repo=repo).stdout or "").strip():
                    out.append(rel)
            except Exception:
                pass
    return out


def claim(now=None, path=None, limit=BATCH, holder="fast"):
    """pending events ready for his decision, most urgent and oldest first; leased so two rounds never decide one twice"""
    now = now or time.time()
    with _LK:
        c = _db(path)
        try:
            c.execute("BEGIN IMMEDIATE")
            rows = c.execute("""SELECT id FROM events WHERE status IN ('acked','retry') AND next_try<=? AND lease_until<=?
                                AND type!='acknowledgement' ORDER BY priority, created LIMIT ?""",
                             (now, now, limit)).fetchall()
            ids = [r[0] for r in rows]
            for i in ids:
                c.execute("UPDATE events SET lease_until=?, status=CASE WHEN status='acked' THEN 'assessing' ELSE status END "
                          "WHERE id=?", (now + LEASE_S, i))
                c.execute("INSERT INTO journal(event_id,t,stage,detail) VALUES(?,?,?,?)", (i, now, "assessing", holder))
            c.execute("COMMIT")
            out = []
            for i in ids:
                raw, rec = c.execute("SELECT raw, record FROM events WHERE id=?", (i,)).fetchone()
                m = json.loads(raw)
                m["_record"] = json.loads(rec or "{}")
                out.append(m)
            return out
        except Exception:
            try:
                c.execute("ROLLBACK")
            except Exception:
                pass
            raise
        finally:
            c.close()


def decided(ids, msgs, now=None, path=None):
    """his decision came back: each shown event is processed; the message(s) that answer it are linked"""
    now = now or time.time()
    by = {}
    for m in msgs or []:
        if m.get("reply_to"):
            by.setdefault(m["reply_to"], []).append(m)
    c = _db(path)
    try:
        for i in ids:
            ans = by.get(i) or []
            dec = " | ".join("%s -> %s: %s" % (a.get("type"), ",".join(a.get("to") or []), a.get("subject")) for a in ans) \
                or ("answered together in %s" % ", ".join(m["id"] for m in msgs) if msgs else "read, no reply needed (his call)")
            c.execute("UPDATE events SET status='decided', decided=?, decision=?, blocker=NULL, lease_until=0 WHERE id=?",
                      (now, dec[:600], i))
            c.execute("INSERT INTO journal(event_id,t,stage,detail) VALUES(?,?,?,?)", (i, now, "decided", dec[:600]))
    finally:
        c.close()


def failed(ids, blocker, now=None, path=None):
    """his decision did not come back (quota, ceiling, rest, bad answer): kept, retried soon, blocker named"""
    now = now or time.time()
    c = _db(path)
    try:
        for i in ids:
            a = (c.execute("SELECT attempts FROM events WHERE id=?", (i,)).fetchone() or [0])[0] or 0
            wait = BACKOFF[min(a, len(BACKOFF) - 1)]
            c.execute("UPDATE events SET status='retry', attempts=?, next_try=?, lease_until=0, blocker=? WHERE id=?",
                      (a + 1, now + wait, str(blocker)[:300], i))
            c.execute("INSERT INTO journal(event_id,t,stage,detail) VALUES(?,?,?,?)",
                      (i, now, "blocked", "%s - next try in %d s" % (str(blocker)[:300], wait)))
    finally:
        c.close()


def dispatched(event_id, what, now=None, path=None):
    note(event_id, "dispatched", what, now, path)


def link_followups(path=None, now=None):
    """a teammate's later message that answers one of his decisions (in_reply_to / reply_to) is journalled on the event it
    belongs to: posted, blocked, reply, booking, payment - in the teammate's own words"""
    c = _db(path)
    try:
        rows = c.execute("SELECT id, reply_to, sender, subject, received FROM events WHERE reply_to IS NOT NULL").fetchall()
        for eid, rt0, snd, subj, rcv in rows:
            rt = rt0                           # a reply to his decision message -> the event that decision answered
            if not c.execute("SELECT 1 FROM events WHERE id=?", (rt0,)).fetchone():
                hit = c.execute("SELECT event_id FROM journal WHERE stage='dispatched' AND detail LIKE ? ORDER BY n LIMIT 1",
                                (rt0 + " %",)).fetchone()
                if not hit:
                    continue
                rt = hit[0]
            if c.execute("SELECT 1 FROM journal WHERE event_id=? AND stage='followup' AND detail LIKE ?",
                         (rt, "%" + eid + "%")).fetchone():
                continue
            c.execute("INSERT INTO journal(event_id,t,stage,detail) VALUES(?,?,?,?)",
                      (rt, rcv, "followup", "%s (%s): %s" % (snd, eid, subj)))
    finally:
        c.close()


def status_view(now=None, path=None, keep_h=72):
    """the published status: every teammate submission of the last days with its state, blocker and elapsed time"""
    now = now or time.time()
    c = _db(path)
    try:
        items = {}
        for r in c.execute("""SELECT id, sender, type, subject, priority, created, received, acked, deadline, status, attempts,
                              next_try, decided, decision, blocker, errors, warnings, record FROM events
                              WHERE status!='not_for_me' AND received>=? ORDER BY received DESC LIMIT 200""",
                           (now - keep_h * 3600,)):
            (eid, snd, typ, subj, pr, cr, rcv, ack, dl, st, att, nt, dec, decision, blk, errs, warns, rec) = r
            j = [{"t": _iso(t), "stage": s, "detail": d} for t, s, d in
                 c.execute("SELECT t, stage, detail FROM journal WHERE event_id=? ORDER BY n", (eid,))]
            items[eid] = {"from": snd, "type": typ, "subject": subj, "priority": [k for k, v in PRIO.items() if v == pr][0],
                          "status": st, "sent": _iso(cr) if cr else None, "received": _iso(rcv) if rcv else None,
                          "acknowledged": _iso(ack) if ack else None, "decided": _iso(dec) if dec else None,
                          "seconds_to_ack": round(ack - cr) if ack and cr else None,
                          "seconds_to_decision": round(dec - cr) if dec and cr else None,
                          # 12-23 (owner: no status commits without a real change): a fixed time, not a running age
                          "waiting_since": None if dec or st in ("invalid", "done") else _iso(cr or rcv),
                          "decision": decision, "blocker": blk, "next_try": _iso(nt) if st == "retry" else None,
                          "attempts": att, "errors": json.loads(errs or "[]"), "schema_notes": json.loads(warns or "[]"),
                          "deadline": _iso(dl) if dl else None, "record": json.loads(rec or "{}"), "journal": j}
        return {"schema": SCHEMA, "written_by": "kino", "updated": _iso(now),
                "note": "Kino's commercial inbox: every message you send him is stored and acknowledged within seconds; "
                        "status = acked / assessing / decided / retry (blocker named) / invalid (errors named). "
                        "Send follow-ups with reply_to = the id you answer.",
                "counts": {s: n for s, n in c.execute(
                    "SELECT status, COUNT(*) FROM events WHERE status!='not_for_me' AND received>=? GROUP BY status",
                    (now - keep_h * 3600,))},
                "items": items, "teammates": _teammates(path)}
    finally:
        c.close()


def _teammates(path=None):
    """the agents' last heartbeat (Team API), without ages - so the published file only changes when they beat"""
    try:
        import kino_team_api as KT
        return {a: {"last": h["last"], "said": h["said"]} for a, h in KT.heartbeats(path).items()}
    except Exception:
        return {}


def write_status(repo, now=None, path=None):
    """writes the status file into the Bridge copy -> its repo-relative path (pushed by the caller, one git writer)"""
    v = status_view(now, path)
    p = os.path.join(repo, STATUS_REL)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    old = None
    try:
        old = json.load(open(p, encoding="utf-8"))
    except Exception:
        pass
    sig = lambda x: json.dumps({k: v2 for k, v2 in (x or {}).items() if k != "updated"}, sort_keys=True, ensure_ascii=False)
    if old is not None and sig(old) == sig(v):
        return None
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(v, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)
    return STATUS_REL


def heal(now=None, path=None):
    """restart recovery: an event whose lease ran out while 'assessing' (the process died mid-decision) is pending again"""
    now = now or time.time()
    c = _db(path)
    try:
        rows = [r[0] for r in c.execute("SELECT id FROM events WHERE status='assessing' AND lease_until<?", (now,))]
        for i in rows:
            c.execute("UPDATE events SET status='retry', next_try=?, lease_until=0 WHERE id=?", (now, i))
            c.execute("INSERT INTO journal(event_id,t,stage,detail) VALUES(?,?,?,?)",
                      (i, now, "recovered", "the decision in progress was interrupted - pending again"))
        return rows
    finally:
        c.close()


def pending_ids(path=None):
    c = _db(path)
    try:
        return {r[0] for r in c.execute("SELECT id FROM events WHERE status IN ('acked','assessing','retry')")}
    finally:
        c.close()


def processed_ids(path=None):
    c = _db(path)
    try:
        return {r[0] for r in c.execute("SELECT id FROM events WHERE status IN ('decided','done','invalid','not_for_me','expired')")}
    finally:
        c.close()


# ------------------------------------------------------------------------------------------------ the lean round
def fast_round(now=None, repo=None, ask=None, path=None, push=True, log=None):
    """ingest + acknowledge + his decision on what is pending, nothing else. -> summary dict"""
    import kino_coordination as KC
    now = now or time.time()
    real0 = time.time()
    el = lambda: now + (time.time() - real0)    # the round's clock moved on (a test's clock too)
    repo = repo or KC._bridge()
    R = {"new": 0, "decided": 0, "blocked": 0, "pushed": None}
    heal(now, path)
    new = ingest(repo, now, path)
    try:
        lv = None
        if path is None:
            import kino_demand as KD
            lv = KD._j(None).get("leads") or {}
        res = job_results(repo, now, path, lv)
        new += res
        R["results"] = len(res)
    except Exception as e:
        _log("job results check failed: %s" % str(e)[:200], log)
    R["new"] = len(new)
    link_followups(path, now)
    ev = claim(now, path)
    paths = []
    if ev:
        ids = [m["id"] for m in ev]
        shown = [{k: v for k, v in m.items() if k != "_record"} for m in ev]
        try:
            import kino_demand as KD
            leads = KD._j(None).get("leads") or {} if path is None else {}
        except Exception:
            leads = {}
        t_think = el()
        try:
            t = KC.think(shown, leads, ask or KC._ask_urgent, now, {}, "")     # 12-23 night: his decision, protected share
            why = None if t is not None else _blocker(now)
        except Exception as e:
            t, why = None, "decision crashed: %s" % str(e)[:200]
        if t is None:
            failed(ids, why, el(), path)
            R["blocked"] = len(ids)
            _log("BLOCKED %d event(s): %s" % (len(ids), why), log)
        else:
            msgs, notes, jspecs, rates = t
            if msgs:
                paths += KC.write_files(msgs, repo)
            try:                                   # 12-23 (owner): ALL of his decision, not only its messages
                ex = KC.apply_decision_extras(notes, jspecs, rates, repo, now, leads=leads if path is None else None,
                                              dpath=None if path is None else path + ".deleg")
                paths += ex["paths"]
                R.update({k: ex[k] for k in ("jobs", "notes", "rates") if ex.get(k)})
            except Exception as e:
                _log("jobs/notes/ratings not applied: %s" % str(e)[:200], log)
            t_done = el()                          # 12-23: the real time of his decision, not the round's start
            decided(ids, msgs, t_done, path)
            for m in msgs:
                for i in ([m["reply_to"]] if m.get("reply_to") else ids):
                    dispatched(i, "%s to %s: %s" % (m["id"], ",".join(m["to"]), m.get("subject")), t_done, path)
            R["decided"] = len(ids)
            _log("DECIDED %d event(s) -> %d message(s), %d job(s), %d note(s), %d rating(s) in %.0f s (prep %.1f s, decision %.1f s, model call %s)" % (
                len(ids), len(msgs), R.get("jobs", 0), R.get("notes", 0), R.get("rates", 0), t_done - now, t_think - now, t_done - t_think, getattr(KC, "LAST_ASK_S", "?")), log)
            try:                                       # the full round must not read them again
                st = KC._state()
                st["seen"] = (list(st.get("seen") or []) + ids)[-3000:]
                KC._save(st) if path is None else None
            except Exception:
                pass
    sp = write_status(repo, now, path)
    if sp:
        paths.append(sp)
    try:
        paths += archive_spool(repo, path)
    except Exception as e:
        _log("archive failed: %s" % str(e)[:200], log)
    if push and path is None:                    # a status file a wake round (no push) left uncommitted
        try:
            if (KC._git("status", "--porcelain", "--", STATUS_REL, repo=repo).stdout or "").strip():
                paths.append(STATUS_REL)
        except Exception:
            pass
    paths = list(dict.fromkeys(paths))
    if paths and push:
        R["pushed"] = KC.commit_push(paths, "coordination: kino inbox (%d new, %d decided%s)" % (
            R["new"], R["decided"], ", %d blocked" % R["blocked"] if R["blocked"] else ""), repo)
        if R["pushed"] is False:
            _log("push failed - files stay, next round sends them", log)
    return R


def _blocker(now):
    """what refused his decision, in words (read from the call book, the rest file and the guard - no guessing)"""
    try:
        lines = open(os.path.join(HERE, "brain_costs.jsonl"), encoding="utf-8").read().splitlines()[-200:]
        for ln in reversed(lines):
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if d.get("t", 0) < now - 5 or not any("kino_contact_find" in str(d.get(k)) or "kino_coordination" in str(d.get(k))
                                                  for k in ("src", "tag")):     # 12-23 night: the log name is in tag
                continue
            if d.get("skip"):
                return "model call refused: %s %s" % (d.get("skip"), str(d.get("why") or "")[:200])
            return "the model answered but not as a usable decision"
    except Exception:
        pass
    return "no usable decision (refused or unreadable)"


def loop(seconds=55, every=10, log=None):
    """the scheduled task starts this each minute: one holder at a time, looks every `every` s (at once on a wake file)"""
    import kino_state as KS
    import kino_coordination as KC
    lease = KS.Lease("kino_inbox")
    if not lease.take(wait=0):
        return
    t_end = time.time() + seconds
    repo = KC._bridge()
    try:                                         # 12-23: the model helper takes ~11 s to load - loaded now, not when a
        t0 = time.time()                         # teammate's message is waiting for his decision
        import robot_warm, kino_contact_find     # noqa: F401
        _log("ready (model helper loaded in %.1f s)" % (time.time() - t0), log)
    except Exception as e:
        _log("model helper not preloaded: %s" % str(e)[:160], log)
    last_fetch = 0
    mods = [os.path.join(HERE, f) for f in ("kino_inbox.py", "kino_coordination.py", "kino_team_api.py")]
    mt = [os.path.getmtime(f) for f in mods if os.path.exists(f)]
    while time.time() < t_end:
        if os.path.exists(KC.OFF):
            return
        if [os.path.getmtime(f) for f in mods if os.path.exists(f)] != mt:
            _log("code changed - loop hands over to a fresh start", log)     # the minute task starts the new code
            return
        woke = os.path.exists(WAKE)
        if woke:                                 # a Team API message: decide at once, Git (fetch, archive) comes after
            try:
                os.remove(WAKE)
            except Exception:
                pass
            try:
                R = fast_round(repo=repo, log=log, push=False)
                if R["new"] or R["decided"] or R["blocked"]:
                    _log("WAKE ROUND %s" % R, log)
            except Exception as e:
                _log("WAKE ROUND failed: %s" % str(e)[:300], log)
        if woke or time.time() - last_fetch >= every:
            last_fetch = time.time()
            try:                                 # 12-23: a slow network (fetch timeout) is logged - the loop and the API go on
                r = KC._git("fetch", "-q", "--no-write-fetch-head", "origin", timeout=60, repo=repo)
                if r is not None and r.returncode == 0:
                    behind = KC._git("rev-list", "--count", "HEAD..origin/main", repo=repo).stdout.strip()
                    if behind and behind != "0":
                        KC._git("pull", "-q", "--rebase", "--autostash", "origin", "main", timeout=120, repo=repo)
            except Exception as e:
                _log("git fetch/pull failed (%s) - the round runs on what is here" % str(e)[:160], log)
            try:
                R = fast_round(repo=repo, log=log)
                if R["new"] or R["decided"] or R["blocked"]:
                    _log("ROUND %s" % R, log)
            except Exception as e:
                _log("ROUND failed: %s" % str(e)[:300], log)
        time.sleep(1)


if __name__ == "__main__":
    import sys
    try:
        loop(float(sys.argv[1]) if len(sys.argv) > 1 else 55)
    except Exception as e:
        _log("loop crashed: %s" % str(e)[:300])
