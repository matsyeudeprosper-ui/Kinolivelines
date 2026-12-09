"""kino_agenda.py - 2026-12-09 (owner, Operation First Revenue #3: "Kino should actively manage his professional life ... He
should know: which customers are waiting for him, which opportunities require immediate attention, which proposals need
follow-up, which assignments he could pursue today, which commitments are approaching their deadlines, which payments remain
outstanding, where his professional time is most valuable. Commercial replies and warm opportunities must take priority over
finding more cold prospects.")

ONE ordered list read at his desk (kino_work._mind) and by the owner (python kino_agenda.py). It only READS the stores that
already hold the facts - the register (customers, deals), the book of owed work (kino_commit), the code bounties
(kino_bounty) and the dated deadlines (kino_agenda_dates.json) - so it can never disagree with them. Order = where his time is
worth most: a customer who wrote > owed work due soon > money owed to him > dated deadlines > follow-ups > paid code work >
new prospects. Never raises: a store that does not read is SAID, not shown as empty.
"""
import json, os, time

HERE = os.path.dirname(os.path.abspath(__file__))
DATES = os.path.join(HERE, "kino_agenda_dates.json")
FOLLOW_DAYS = 4                      # a proposal with no move for this long wants a (gentle) follow-up - kino_sales' own gap
RANK = {"customer": 0, "owed": 1, "money": 2, "deadline": 3, "follow": 4, "bounty": 5}


def _ago(t, now):
    s = max(0, int(now - float(t or now)))
    return "%d min" % (s // 60) if s < 5400 else "%d h" % (s // 3600) if s < 172800 else "%d days" % (s // 86400)


def _in(t, now):
    s = int(float(t) - now)
    if s < 0:
        return "%s LATE" % _ago(float(t), now)
    return "in %d min" % (s // 60) if s < 5400 else "in %d h" % round(s / 3600.0) if s < 172800 else "in %d days" % (s // 86400)


def _turns():
    """email -> (last time THEY wrote, last time WE wrote), from the mailbox - whose move it is"""
    import email.utils
    m = json.load(open(os.path.join(HERE, "kino_mail.json"), encoding="utf-8"))
    T = {}
    for box, i in (("received", 0), ("sent", 1)):
        for x in m.get(box) or []:
            a = email.utils.parseaddr(str(x.get("from") if i == 0 else x.get("to") or ""))[1].lower()
            if a:
                r = T.setdefault(a, [0.0, 0.0])
                r[i] = max(r[i], float(x.get("t") or 0))
    return T


def items(now=None):
    """-> (rows, blind) rows = [{kind, what, why, next, t}] most valuable first; blind = stores that could not be read"""
    now = now or time.time()
    R, blind = [], []
    try:
        import kino_register as KR
        try:
            _T = _turns()
        except Exception:
            _T = {}
        for c in KR.warm(10, now):
            _th, _we = _T.get(str(c.get("email") or "").lower(), (0.0, 0.0))
            if c["bucket"] in ("interested", "negotiations") and _we > _th > 0:
                # 2026-12-09 (watch: Leslie shown as "they answered you" while his offer of 00:13 waited for them)
                quiet = now - _we >= FOLLOW_DAYS * 86400
                R.append({"kind": "follow", "what": c["name"], "t": _we,
                          "why": "your last email is with them (%s ago), they have not answered it yet" % _ago(_we, now),
                          "next": "one short friendly follow-up" if quiet else
                          "wait - nothing to send; answer at once when they write (follow up after %d quiet days)" % FOLLOW_DAYS})
                continue
            st = {"interested": "they answered you", "proposals": "your offer is with them", "negotiations": "you are agreeing terms",
                  "accepted": "they said yes"}.get(c["bucket"], c["bucket"])
            stale = now - float(c["last"] or now) >= FOLLOW_DAYS * 86400
            if c["bucket"] == "proposals" and stale:
                R.append({"kind": "follow", "what": c["name"], "t": c["last"],
                          "why": "your offer has had no answer for %s" % _ago(c["last"], now),
                          "next": "one short, friendly follow-up (not pushy), or let it rest if you already followed up twice"})
            elif c["bucket"] == "proposals":
                R.append({"kind": "follow", "what": c["name"], "t": c["last"], "why": "%s (%s ago)" % (st, _ago(c["last"], now)),
                          "next": "wait - follow up after %d quiet days" % FOLLOW_DAYS})
            else:
                R.append({"kind": "customer", "what": c["name"], "t": c["last"], "why": "%s, last move %s ago" % (st, _ago(c["last"], now)),
                          "next": "answer / move it forward: scope, price, what you need from them, when it will be ready"})
    except Exception as e:
        blind.append("register (%s)" % str(e)[:60])
    try:
        import kino_register as KR
        for x in KR._deals().get("deals") or []:
            if x.get("status") in ("accepted", "active", "delivered", "verified", "invoiced"):
                R.append({"kind": "money", "what": "%s - %s %s %s" % (x.get("name"), x.get("price"), x.get("currency"), x.get("scope") or ""),
                          "t": x.get("t") or now, "why": "deal %s, not paid yet (%s)" % (x.get("id"), x.get("status")),
                          "next": "deliver what was agreed, then send the payment link (paylink); paid only when the payment confirms"})
    except Exception as e:
        blind.append("deals (%s)" % str(e)[:60])
    try:
        import kino_commit as KC
        try:
            import kino_missions as KMa
            _st = {m["id"]: m.get("status") for m in KMa._load().get("missions") or []}
        except Exception:
            _st = {}
        for r in KC.book(now):
            due = r["by"] or r["when"]
            if r["kind"] == "job" and _st.get(r["id"]) in ("waiting", "watching"):
                R.append({"kind": "owed", "what": str(r["what"])[:90], "t": due, "why": "the next move is theirs (job %s waits for "
                          "their answer)" % r["id"], "next": "nothing unless they answer - then act at once"})
                continue
            if due < now + 72 * 3600:
                R.append({"kind": "owed", "what": str(r["what"])[:90], "t": due,
                          "why": "you owe this %s%s" % (_in(due, now), "" if r["by"] else " (no hour given)"),
                          "next": "do it (about %d steps)" % r["steps"]})
        if KC.BLIND.get("ledger") or KC.BLIND.get("jobs"):
            blind.append("book of owed work")
    except Exception as e:
        blind.append("owed work (%s)" % str(e)[:60])
    try:
        for d in json.load(open(DATES, encoding="utf-8")).get("dates") or []:
            if float(d["t"]) > now - 86400 and not d.get("done"):
                R.append({"kind": "deadline", "what": d["what"], "t": float(d["t"]), "why": "deadline %s" % _in(float(d["t"]), now),
                          "next": d.get("next") or ""})
    except FileNotFoundError:
        pass
    except Exception as e:
        blind.append("dates (%s)" % str(e)[:60])
    try:
        import kino_bounty as KB
        if hasattr(KB, "agenda"):
            for b in KB.agenda() or []:
                R.append({"kind": "bounty", "what": "%s %s" % (b.get("title") or b.get("id"), b.get("url") or ""), "t": b.get("due") or now,
                          "why": "paid code work: %s" % b.get("status"), "next": b.get("next_step") or ""})
        else:
            for o in KB.current() or []:
                R.append({"kind": "bounty", "what": str(o.get("title") or o.get("id"))[:90], "t": now,
                          "why": "paid code work: %s" % (o.get("bounty") or {}).get("status"), "next": "continue it"})
    except Exception as e:
        blind.append("bounties (%s)" % str(e)[:60])
    R.sort(key=lambda r: (RANK.get(r["kind"], 9), float(r["t"]) if r["kind"] in ("owed", "deadline") else -float(r["t"] or 0)))
    return R, blind


def block(n=12, now=None):
    now = now or time.time()
    try:
        R, blind = items(now)
    except Exception as e:
        return "YOUR WORK AGENDA could not be read (%s) - check your customers and owed work before anything optional." % str(e)[:80]
    if not R and not blind:
        return ("YOUR WORK AGENDA: nobody is waiting, nothing is owed, no payment is pending. Your time is best spent finding paid "
                "work: a qualified bounty, warm leads, then new prospects.")
    L = ["YOUR WORK AGENDA (most valuable first - a customer who wrote comes before any new cold prospect; this is your "
         "professional life, you run it):"]
    for i, r in enumerate(R[:n], 1):
        L.append("%d. [%s] %s - %s. Next: %s" % (i, r["kind"], r["what"], r["why"], r["next"]))
    if len(R) > n:
        L.append("(+%d more)" % (len(R) - n))
    if blind:
        L.append("NOT READ just now (not empty - unknown): " + ", ".join(blind))
    return "\n".join(L)


if __name__ == "__main__":
    print(block(30))
