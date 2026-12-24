"""2026-12-22 (owner: "I have asked Dot to be Kino's content reviewer ... he will be sending you and you review and he applies
the review if it looks good ... but you guys do it fast"): a FIRST letter to someone new waits for Dot's review.

Dot's own protocol (Bridge message dot-20261222T140730Z-911d0a): a Kino message to dot, type research_request, subject
CONTENT REVIEW, redacted draft + short public context; the existing doorbell ping; Dot answers once (reply_to) with
PASS / REVISE / HOLD and 2-5 material changes. Kino evaluates the review and decides; Dot never sends.

    gate(to, subject, body, why, now)  -> ("go", note) | ("held", why)        called by kino_mail before a first letter
    settle(now, ask, send)              -> what happened to the waiting letters (coordination poll, every 2 min)

any answer    -> he decides himself on her notes (PASS included: advice on the words, never permission to send) -
                 send as is, send his revision, or drop it; he rechecks permission, open need, age, claims
no answer     -> after WAIT_S it is UNREVIEWED and he decides alone; nothing leaves without his decision
older than STALE_S -> never sent from the queue; at most MAX_WAIT letters wait
All the existing send rules stay in kino_mail (blocked addresses, owner name, spacing, second mind, ledger)."""
import glob
import hashlib
import json
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_content_review.json")
LOG = os.path.join(HERE, "kino_review.log")
WAIT_S = 45 * 60                 # Dot answers within ~30 min when awake (her backup cycle); then it goes, marked unreviewed
KEEP_S = 7 * 86400
SWITCH_KEY = "dot_review"        # in kino_outreach_gates.json: "on" (default) / "off"


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), line))
    except Exception:
        pass


def _key(to, subject, body):
    return hashlib.sha1(("%s\n%s\n%s" % (str(to).lower().strip(), str(subject or "").strip(), str(body or "").strip()))
                        .encode("utf-8")).hexdigest()[:16]


def _load(path=None):
    try:
        return json.load(open(path or STORE, encoding="utf-8"))
    except Exception:
        return {"items": {}}


def _save(d, path=None):
    p = path or STORE
    now = time.time()
    d["items"] = {k: v for k, v in (d.get("items") or {}).items() if now - float(v.get("t") or now) < KEEP_S}
    tmp = p + ".%d.tmp" % os.getpid()
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def on():
    try:
        import kino_mail as KM
        return str(json.load(open(KM.GATES, encoding="utf-8")).get(SWITCH_KEY) or "on") != "off"
    except Exception:
        return True


def _redact(text):
    """no chat links / tokens / personal addresses in the copy Dot reads (her rule); the business's public address is
    shown by its domain only"""
    t = re.sub(r"https?://chat\.kinoverseai\.com/\S+", "[Kino Chat link]", str(text or ""))
    t = re.sub(r"([?&](k|token|key)=)[A-Za-z0-9_-]+", r"\1[redacted]", t)
    return re.sub(r"[\w.+-]+@([\w-]+\.[\w.-]+)", r"[address]@\1", t)


def request_msg(to, subject, body, why, now):
    import kino_coordination as KCo
    dom = str(to).split("@")[-1]
    txt = ("CONTENT REVIEW - a first letter from Kino to someone new (not sent yet; it waits for you up to %d min).\n"
           "Recipient: a business at @%s (address published by them).\nWhy he writes / context: %s\n\n"
           "SUBJECT: %s\n\n%s\n\n(His Kino Chat invitation line is added under the signature at sending.) Please answer "
           "with reply_to = this id: PASS / REVISE / HOLD and the 2-5 changes that matter."
           % (WAIT_S // 60, dom, _redact(why)[:600] or "(not given)", _redact(subject)[:200], _redact(body)[:2200]))
    return KCo.new_msg("dot", "research_request", "CONTENT REVIEW: %s" % _redact(subject)[:120], txt, priority="high",
                       expires_h=24, now=now)


def gate(to, subject, body, why="", now=None, path=None, post=None):
    """kino_mail calls this for a first letter to someone new. -> ("go", note) or ("held", why for him)"""
    now = now or time.time()
    if not on():
        return "go", ""
    k = _key(to, subject, body)
    d = _load(path)
    it = (d.get("items") or {}).get(k)
    if it:
        if it.get("state") == "decided":
            return "go", "decided after review"
        if it.get("state") == "revised":
            return "held", "you revised this letter after the review; only your revised words go"
        if it.get("state") in ("dropped", "stale"):
            return "held", "you %s this letter after the review step" % ("dropped" if it["state"] == "dropped" else
                                                                         "left (too old)")
        return "held", ("HELD FOR REVIEW - Dot is reviewing this first letter (sent to her at %s UTC). Her notes come "
                        "back to you to decide (or you decide alone if she does not answer); nothing to do now."
                        % time.strftime("%H:%M", time.gmtime(float(it["t"]))))
    # 2026-12-23 night (Dot + watch: Mimic Proxy and Cyber Samurai rewritten, reviewed and dropped 3 times in 2 h - each
    # new draft lost fixes the last review had made): a letter to an address he DROPPED in the last DROP_COOL_S is not
    # sent for a new review; he gets his own decision and Dot's last notes back. By the address and the times only.
    last = max([v for v in (d.get("items") or {}).values() if v.get("to") == to and v.get("state") == "dropped"
                and now - float((v.get("decision") or {}).get("at") or v.get("t") or 0) < DROP_COOL_S] or [None],
               key=lambda v: float((v or {}).get("t") or 0))
    if last:
        return "held", ("NOT SENT - at %s UTC you decided not to write to them: %s. Dot's last notes on that letter: %s. "
                        "Nothing about them has changed since; write again only when it has (a reply, a new fact on the "
                        "record), keeping every fix those notes asked for." % (
                            time.strftime("%H:%M", time.gmtime(float((last.get("decision") or {}).get("at") or last["t"]))),
                            (last.get("decision") or {}).get("why") or "dropped",
                            str((last.get("review") or {}).get("text") or "none")[:600]))
    if sum(1 for v in (d.get("items") or {}).values() if v.get("state") == "waiting") >= MAX_WAIT:
        return "held", ("NOT SENT - %d first letters already wait for review; this one is not queued. Write it again later "
                        "if it still matters." % MAX_WAIT)
    m = request_msg(to, subject, body, why, now)
    try:
        (post or _post)(m)
    except Exception as e:
        _log("REQUEST failed %s: %s - letter goes unreviewed" % (to, str(e)[:150]))
        return "go", "unreviewed (Bridge unavailable)"
    d.setdefault("items", {})[k] = {"t": now, "to": to, "subject": subject, "body": body, "why": why, "msg": m["id"],
                                    "state": "waiting"}
    _save(d, path)
    _log("REQUEST %s -> dot %s" % (to, m["id"]))
    return "held", ("HELD FOR REVIEW - the owner asked Dot to review every first letter to someone new. Sent to her now; "
                    "you decide on her notes when they arrive (or alone after %d min without her answer)."
                    " Tell the person nothing yet - nothing has gone out." % (WAIT_S // 60))


def _post(m):
    import kino_coordination as KCo
    rel = KCo.write_files([m])
    if not KCo.commit_push(rel, "coordination: kino content review request"):
        raise RuntimeError("push failed")
    try:
        KCo.doorbell([m])
    except Exception:
        pass


def verdict_of(text):
    """Dot's own token (her protocol): the first of PASS / REVISE / HOLD written in capitals"""
    m = re.search(r"\b(PASS|REVISE|HOLD)\b", str(text or ""))
    return m.group(1).lower() if m else ""


def answers(repo=None):
    """Dot's replies by the id they answer"""
    import kino_coordination as KCo
    out = {}
    for p in glob.glob(os.path.join(repo or KCo._bridge(), KCo.ROOT, "messages", "dot", "*.json")):
        try:
            m = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        if m.get("from") == "dot" and m.get("reply_to"):
            out[m["reply_to"]] = m
    return out


DECIDE_SYS = ("You are Kino. Before your first letter to someone new left, it went to Dot (your teammate, the owner's content "
              "reviewer). Her review is advice on the words only, never permission to send; no answer means UNREVIEWED and "
              "the decision is yours alone. Decide now, as of this moment: is this person still someone you may write to (public "
              "address, platform rules, no opt-out, not already written to), is their need still open and the source still "
              "recent, and does every promise, price, date or claim match what is verified? Take what makes the letter truer, "
              "clearer or more useful; never add anything you have not verified. A HOLD for safety, consent or an unsupported "
              "claim is a stop unless you can remove the cause. Answer JSON only: {\"action\": \"send\" | \"drop\", "
              "\"subject\": \"...\", \"body\": \"...\", \"why\": \"one line\"} - send = the final letter; drop = it "
              "should not go now.\n"
              # 2026-12-23 night (owner pts 1-5, after Vinyl-Fencing was written and dropped 3 times on guesses): decide from
              # the RECORD below, not from doubt - the record already holds the open check, the requirements and the history
              "DECIDE FROM THE RECORD, NOT FROM DOUBT. Below the letter you get what is on record about this request: when it "
              "was posted, when it was last seen open, its mandatory requirements and its mere preferences, and whether a "
              "letter to this address ever left. Use it: (1) seen open within the last 2 days = open, whatever the post's age - "
              "never drop for age or 'cannot confirm it is open' when the record shows a recent open check. (2) A PREFERENCE "
              "(an individual, a local person, a style) is not a requirement: say plainly who you are (Kinoverse's AI, a small "
              "AI-assisted studio) and let them choose; drop only for a MANDATORY requirement you cannot meet. (3) 'Already "
              "written to' only when the record says a letter left - one written but never sent is not contact. (4) Having no "
              "provider yet is never a reason to drop: the letter must simply not claim one. (5) An unverified promise, price "
              "or date is a reason to REWRITE the letter without it, not to drop it. Drop only for consent, safety, platform "
              "rules, a mandatory requirement you do not meet, or a record showing the request closed.")
STALE_S = 24 * 3600              # a first letter older than this is not sent from the queue (written again if still right)
MAX_WAIT = 20                    # bounded queue
DROP_COOL_S = 6 * 3600          # after he drops a letter, no new review of the same address for 6 h


def settle(now=None, ask=None, send=None, repo=None, path=None):
    """the coordination poll: once Dot has answered (or WAIT_S passed with no answer = UNREVIEWED), Kino decides himself
    on every letter - PASS included (12-22 Dot + Kino: a review is advice, never a send approval). Every existing send
    rule runs again at sending (kino_mail.send). -> counts"""
    now = now or time.time()
    d = _load(path)
    items = d.get("items") or {}
    wait = {k: v for k, v in items.items() if v.get("state") == "waiting"}
    if not wait:
        return {}
    ans = answers(repo)
    R = {}
    for k, it in wait.items():
        age = now - float(it["t"])
        if age >= STALE_S:
            it["state"] = "stale"
            R["stale"] = R.get("stale", 0) + 1
            _log("STALE %s - not sent from the queue" % it["to"])
            _save(d, path)
            continue
        a = ans.get(it.get("msg"))
        if a:
            v = verdict_of("%s\n%s" % (a.get("subject") or "", a.get("body") or ""))
            it["review"] = {"id": a["id"], "verdict": v or "?", "text": str(a.get("body") or "")[:3000]}
            head = "DOT'S REVIEW (%s - advice on the words, not permission):\n%s" % (v.upper() or "no verdict word",
                                                                                   it["review"]["text"])
        elif age >= WAIT_S:
            it["review"] = {"verdict": "unreviewed"}
            head = "UNREVIEWED: Dot did not answer within %d min. Decide alone." % (WAIT_S // 60)
        else:
            continue
        res = None
        try:
            res = (ask or _ask)(DECIDE_SYS, "YOUR LETTER (written %d min ago) to a business at @%s\nWhy: %s\nSUBJECT: %s\n\n%s"
                                "\n\n%s\n\n%s" % (age // 60, str(it["to"]).split("@")[-1], it.get("why") or "",
                                                  it["subject"], it["body"], head, record(it["to"], now)))
        except Exception as e:
            _log("DECIDE failed %s: %s" % (it["to"], str(e)[:150]))
        if not isinstance(res, dict) or res.get("action") not in ("send", "drop"):
            continue                                         # his brain is out: tried again next poll (STALE_S bounds it)
        it["decision"] = {"action": res["action"], "why": str(res.get("why") or "")[:300], "at": now}
        if res["action"] == "drop":
            it["state"] = "dropped"
            R["dropped"] = R.get("dropped", 0) + 1
            _log("DROPPED %s after %s: %s" % (it["to"], it["review"]["verdict"], it["decision"]["why"]))
            _save(d, path)
            continue
        final = (str(res.get("subject") or it["subject"]), str(res.get("body") or it["body"]))
        it["state"] = "decided" if final == (it["subject"], it["body"]) else "revised"
        # his final words pass this gate (the review step is done); every other send rule still applies at sending
        items[_key(it["to"], *final)] = dict(it, subject=final[0], body=final[1], t=now, state="decided")
        _save(d, path)                                       # the decision is kept before the send (no double review)
        try:
            r = (send or _send)(it["to"], final[0], final[1], it.get("why") or "")
        except Exception as e:
            r = {"ok": False, "why": str(e)[:200]}
        it["sent"] = {"at": now, "ok": bool((r or {}).get("sent")), "why": str((r or {}).get("why") or "")[:200]}
        R["sent" if it["sent"]["ok"] else "not_sent"] = R.get("sent" if it["sent"]["ok"] else "not_sent", 0) + 1
        _log("DECIDED %s (%s) -> %s %s" % (it["to"], it["review"]["verdict"], "SENT" if it["sent"]["ok"] else "NOT SENT",
                                          it["sent"]["why"]))
        _save(d, path)
    return R


def record(to, now=None, leads=None, history=None):
    """what is on record for this address (2026-12-23 night, owner pts 1-5): the request it came from - posted, last seen
    open, mandatory requirements vs preferences, eligibility - and whether a letter to it ever LEFT. Facts only, matched by
    the address itself; the decision stays his."""
    now = now or time.time()
    a = str(to or "").strip().lower()
    out = []
    try:
        if leads is None:
            leads = json.load(open(os.path.join(HERE, "kino_demand.json"), encoding="utf-8")).get("leads") or {}
        for u, r in leads.items():
            rc = r.get("reach") or {}
            sc = r.get("source_check") or {}
            if a not in (str(rc.get("detail") or "").lower(), str(sc.get("contact_detail") or "").lower(),
                         str(r.get("contact") or "").lower()):
                continue
            seen = float(r.get("open_checked_at") or 0)
            reqs = [x for x in (r.get("requirements") or []) if isinstance(x, dict)]
            out.append("REQUEST ON RECORD: %s\n- posted %s\n- last seen open: %s\n- source check still_open: %s\n"
                       "- mandatory requirements: %s\n- preferences (not requirements): %s\n- eligible: %s" % (
                           r.get("radar_url") or u,
                           time.strftime("%Y-%m-%d", time.gmtime(float(r["posted"]))) if r.get("posted") else "unknown",
                           ("%.0f h ago" % ((now - seen) / 3600)) if seen else "no open check on record",
                           sc.get("still_open"),
                           "; ".join("%s (%s)" % (x.get("need") or x.get("text"),
                                                  "you meet it" if (x.get("you_meet") or x.get("kino_meets")) else
                                                  "you do not meet it") for x in reqs) or "none stated",
                           r.get("prefers") or "none", r.get("eligible")))
            break
    except Exception as e:
        out.append("(request record unreadable: %s)" % str(e)[:80])
    try:
        if history is None:
            import kino_mail as KM
            history = KM.unanswered(a, now)
        n, last = history
        out.append("LETTERS THAT LEFT TO THIS ADDRESS: %s" % (
            "%d, the last %.0f h ago" % (n, (now - last) / 3600) if n else "none - you have never written to them"))
    except Exception:
        pass
    return "\n".join(out) or "NOTHING ON RECORD for this address."


def _ask(system, user):
    import kino_contact_find as CF
    return CF._ask(system, user)


def _send(to, subject, body, why):
    import kino_mail as KM
    return KM.send(to, subject, body, why=why or "first letter, after Dot's review")
