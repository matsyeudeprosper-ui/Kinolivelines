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
WAKE = os.path.join(HERE, "kino_inbox.wake")         # touched by the Bridge webhook -> the loop looks at once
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
PARTIES = ("kino", "muse", "dot", "claude")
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


def ingest(repo, now=None, path=None, me="kino", handled=None):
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
        for p in sorted(glob.glob(os.path.join(repo, "radar", "coordination", "messages", "*", "*.json"))):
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
                          "waiting_s": None if dec or st in ("invalid", "done") else round(now - (cr or rcv)),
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
                "items": items}
    finally:
        c.close()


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
    repo = repo or KC._bridge()
    R = {"new": 0, "decided": 0, "blocked": 0, "pushed": None}
    heal(now, path)
    new = ingest(repo, now, path)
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
        try:
            t = KC.think(shown, leads, ask or KC._ask, now, {}, "")
            why = None if t is not None else _blocker(now)
        except Exception as e:
            t, why = None, "decision crashed: %s" % str(e)[:200]
        if t is None:
            failed(ids, why, now, path)
            R["blocked"] = len(ids)
            _log("BLOCKED %d event(s): %s" % (len(ids), why), log)
        else:
            msgs = t[0]
            if msgs:
                paths += KC.write_files(msgs, repo)
            decided(ids, msgs, now, path)
            for m in msgs:
                for i in ([m["reply_to"]] if m.get("reply_to") else ids):
                    dispatched(i, "%s to %s: %s" % (m["id"], ",".join(m["to"]), m.get("subject")), now, path)
            R["decided"] = len(ids)
            _log("DECIDED %d event(s) -> %d message(s) in %.0f s" % (len(ids), len(msgs), time.time() - now), log)
            try:                                       # the full round must not read them again
                st = KC._state()
                st["seen"] = (list(st.get("seen") or []) + ids)[-3000:]
                KC._save(st) if path is None else None
            except Exception:
                pass
    sp = write_status(repo, now, path)
    if sp:
        paths.append(sp)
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
            if d.get("t", 0) < now - 5 or "kino_contact_find" not in str(d.get("src")):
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
    last_fetch = 0
    while time.time() < t_end:
        if os.path.exists(KC.OFF):
            return
        woke = os.path.exists(WAKE)
        if woke or time.time() - last_fetch >= every:
            try:
                if woke:
                    os.remove(WAKE)
            except Exception:
                pass
            last_fetch = time.time()
            r = KC._git("fetch", "-q", "--no-write-fetch-head", "origin", timeout=60, repo=repo)
            if r is not None and r.returncode == 0:
                behind = KC._git("rev-list", "--count", "HEAD..origin/main", repo=repo).stdout.strip()
                if behind and behind != "0":
                    KC._git("pull", "-q", "--rebase", "--autostash", "origin", "main", timeout=120, repo=repo)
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
