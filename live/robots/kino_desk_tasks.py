"""kino_desk_tasks.py (2026-12-25) - board decisions his desk carries out.

Why: on the team board (kino_coordination) Kino decided to write to five partner programmes, but the board can only post
board messages, jobs and notes - it has no email or contact-form action, so the decision went nowhere ("please send them
for me"). His DESK has those actions (kino_work: email from his own address, contactform), with every guard on outside
mail (review, owner-name guard, one touch per person, unanswered limits). This file is the one bridge: the board writes a
task here, his agenda (kino_agenda) shows it as an item he can move now, and the desk sends it in a work session, in his own
words as the board wrote them.

  add      tasks from a board round: what, contact (email address or form url), subject, text (his own exact words), why;
           one open task per contact (same contact again = the old one stands), at most DAY_MAX new a day
  rows     the open ones for the agenda; an email task closes by itself once his outbox holds a mail to that address
           written after the task (kino_mail.unanswered - by the address itself); a task older than STALE_D closes unsent
  Nothing is sent from here.
"""
import json, os, re, threading, time, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_desk_tasks.json")
DAY_MAX = 10
STALE_D = 4
_L = threading.RLock()


def _load(store=None):
    try:
        d = json.load(open(store or STORE, encoding="utf-8"))
        return d if isinstance(d, dict) else {"tasks": {}}
    except Exception:
        return {"tasks": {}}


def _save(d, store=None):
    p = store or STORE
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def _contact(x):
    c = str(x or "").strip()
    m = re.search(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", c)
    if m:
        return m.group(0).lower(), "email"
    if c.lower().startswith(("http://", "https://")):
        return c.split("#")[0][:400], "form"
    return "", ""


def add(tasks, now=None, src="board", store=None):
    """-> list of (id, status) - status new | exists | refused:<why>"""
    now = now or time.time()
    out = []
    with _L:
        d = _load(store)
        T = d.setdefault("tasks", {})
        today = sum(1 for t in T.values() if now - float(t.get("created") or 0) < 86400)
        for x in tasks or []:
            if not isinstance(x, dict):
                continue
            c, kind = _contact(x.get("contact"))
            text = str(x.get("text") or "").strip()
            if not c:
                out.append(("", "refused:no email address or form url"))
                continue
            if len(text) < 20:
                out.append(("", "refused:no exact text"))
                continue
            old = next((k for k, t in T.items() if t.get("contact") == c and t.get("status") == "open"), None)
            if old:
                out.append((old, "exists"))
                continue
            if any(t.get("contact") == c and t.get("status") == "done" for t in T.values()):
                out.append(("", "refused:already sent to this contact (one touch per person)"))
                continue
            if today >= DAY_MAX:
                out.append(("", "refused:%d new desk tasks today already" % DAY_MAX))
                continue
            tid = "dt-" + hashlib.sha1(("%s|%s" % (c, now)).encode()).hexdigest()[:10]
            T[tid] = {"id": tid, "kind": kind, "contact": c, "subject": str(x.get("subject") or "")[:200],
                      "text": text[:4000], "what": str(x.get("what") or "")[:200], "why": str(x.get("why") or "")[:400],
                      "src": src, "created": now, "status": "open"}
            today += 1
            out.append((tid, "new"))
        _save(d, store)
    return out


def _sent_after(addr, t0, unanswered=None):
    try:
        if unanswered is None:
            import kino_mail as KM
            unanswered = KM.unanswered
        _n, last = unanswered(addr)
        return float(last or 0) > t0
    except Exception:
        return False


def close(tid, status, how, now=None, store=None):
    with _L:
        d = _load(store)
        t = (d.get("tasks") or {}).get(tid)
        if t and t.get("status") == "open":
            t.update(status=status, closed=now or time.time(), how=str(how)[:200])
            _save(d, store)
            return True
    return False


def rows(now=None, store=None, unanswered=None):
    """-> open tasks for the agenda (closing the sent and the stale on the way)"""
    now = now or time.time()
    res = []
    for tid, t in list((_load(store).get("tasks") or {}).items()):
        if t.get("status") != "open":
            continue
        if t.get("kind") == "email" and _sent_after(t["contact"], float(t.get("created") or 0), unanswered):
            close(tid, "done", "his outbox holds a mail to this address after the task", now, store)
            continue
        if now - float(t.get("created") or 0) > STALE_D * 86400:
            close(tid, "stale", "not sent in %d days" % STALE_D, now, store)
            continue
        res.append(t)
    return res


def mark_form_sent(contact, now=None, store=None):
    """the desk's contactform went out to this url -> its task is done"""
    c, _k = _contact(contact)
    for tid, t in list((_load(store).get("tasks") or {}).items()):
        if t.get("status") == "open" and t.get("contact") == c:
            close(tid, "done", "contact form sent", now, store)
