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
HOT_WAIT_S = 2 * 60              # 12-25 21:18 (ChatGPT HOT checkpoint, 5-min target): a letter for a HOT request gives Dot 2 min
WAIT_S = 6 * 60                  # 12-24 (owner: "as fast as possible"): Dot gets 6 min when she is active, then Claude reviews
DOT_FRESH_S = 20 * 60            # Dot counts as active when her Team API heartbeat or a message of hers is this recent
MAX_REVIEWS_H = 4                # reviews of letters to one address within an hour; then he waits (no review loop)
CASES = os.path.join(HERE, "kino_review_cases.jsonl")      # the learning loop: every REVISE / HOLD, redacted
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


def _hot_to(to, now=None, store=None):
    """is this address the door of a match whose request is HOT right now? By stored ids/addresses only (no words).
    Any error -> False: the normal wait applies, nothing is skipped."""
    try:
        import kino_match as KM
        d = store if store is not None else KM.load()
        P = d.get("profiles") or {}
        t = str(to or "").strip().lower()
        return any(str(m.get("contact") or "").strip().lower() == t and KM.is_hot(P.get(m.get("demand")), now)
                   for m in (d.get("matches") or {}).values() if m.get("contact"))
    except Exception:
        return False


def request_msg(to, subject, body, why, now, channel="email", wait_s=None):
    import kino_coordination as KCo
    dom = str(to).split("@")[-1]
    txt = ("CONTENT REVIEW - a message from Kino (" + str(channel) + ", not sent yet; it waits for you up to %d min, then "
           "Claude reviews it instead).\n"
           "Recipient: @%s.\nWhy he writes / context: %s\n\n"
           "SUBJECT: %s\n\n%s\n\n(His Kino Chat invitation line is added under the signature at sending.) Please answer "
           "with reply_to = this id: PASS / REVISE / HOLD and the 2-5 changes that matter."
           % ((wait_s or WAIT_S) // 60, dom, _redact(why)[:600] or "(not given)", _redact(subject)[:200], _redact(body)[:2200]))
    return KCo.new_msg("dot", "research_request", "CONTENT REVIEW: %s" % _redact(subject)[:120], txt, priority="high",
                       expires_h=24, now=now)


def _tm(it, **kw):
    """12-25 (Dot a82985): per-letter timing - requested_at, answer_at, decision_at, sent_at, fallback_reason. Records
    only, never a send rule. A stamp already set is kept (the first arrival / decision counts)."""
    t = it.setdefault("tm", {})
    for k, v in kw.items():
        if v is not None and (t.get(k) is None or k in ("sent_at", "send_ok", "retries")):
            t[k] = v
    return t


def gate(to, subject, body, why="", now=None, path=None, post=None, channel="email", fresh=None, review=None, hot=None):
    """kino_mail (and the other outside channels) call this before a letter leaves. -> ("go", note) | ("held", why for him)
    12-24 (owner, via ChatGPT: "you or Dot review ALL Kino messages going out as fast as possible; if Dot is not available,
    Claude reviews; amend Kino each time he makes a mistake"): every outside message, not only first letters. Dot reviews
    when she is active (Team API, 6 min); otherwise an independent Claude review runs at once. PASS goes; REVISE / HOLD
    come back to him with the notes - he rewrites (the new words are reviewed again) or drops it."""
    now = now or time.time()
    t0 = time.time()
    if not on():
        return "go", ""
    k = _key(to, subject, body)
    d = _load(path)
    items = d.setdefault("items", {})
    it = items.get(k)
    if it:
        if it.get("state") == "decided":
            return "go", "decided after review"
        if it.get("state") == "revised":
            return "held", "you revised this letter after the review; only your revised words go"
        if it.get("state") == "returned":
            return "held", it.get("note") or "this exact letter came back from review; rewrite it with the notes"
        if it.get("state") in ("dropped", "stale"):
            return "held", "you %s this letter after the review step" % ("dropped" if it["state"] == "dropped" else
                                                                         "left (too old)")
        return "held", ("HELD FOR REVIEW - it is being reviewed (since %s UTC). The verdict comes back to you; nothing to "
                        "do now." % time.strftime("%H:%M", time.gmtime(float(it["t"]))))
    # 2026-12-23 night (Dot + watch: Mimic Proxy and Cyber Samurai rewritten, reviewed and dropped 3 times in 2 h - each
    # new draft lost fixes the last review had made): a letter to an address he DROPPED in the last DROP_COOL_S is not
    # sent for a new review; he gets his own decision and the last notes back. By the address and the times only.
    last = max([v for v in items.values() if v.get("to") == to and v.get("state") == "dropped"
                and now - float((v.get("decision") or {}).get("at") or v.get("t") or 0) < DROP_COOL_S] or [None],
               key=lambda v: float((v or {}).get("t") or 0))
    if last:
        return "held", ("NOT SENT - at %s UTC you decided not to write to them: %s. The last review notes on that letter: "
                        "%s. Nothing about them has changed since; write again only when it has (a reply, a new fact on "
                        "the record), keeping every fix those notes asked for." % (
                            time.strftime("%H:%M", time.gmtime(float((last.get("decision") or {}).get("at") or last["t"]))),
                            (last.get("decision") or {}).get("why") or "dropped",
                            str((last.get("review") or {}).get("text") or "none")[:600]))
    if sum(1 for v in items.values() if v.get("to") == to and now - float(v.get("t") or 0) < 3600) >= MAX_REVIEWS_H:
        return "held", ("NOT SENT - %d versions of a letter to them were reviewed in the last hour. Stop rewriting: take "
                        "the last notes, or leave it for later." % MAX_REVIEWS_H)
    if sum(1 for v in items.values() if v.get("state") == "waiting") >= MAX_WAIT:
        return "held", ("NOT SENT - %d letters already wait for review; this one is not queued. Write it again later "
                        "if it still matters." % MAX_WAIT)
    base = {"t": now, "to": to, "subject": subject, "body": body, "why": why, "channel": channel}
    wait_s = HOT_WAIT_S if (_hot_to(to, now) if hot is None else hot) else WAIT_S
    if wait_s != WAIT_S:
        base["wait"] = wait_s
    base["tm"] = {"requested_at": now, "hot": wait_s != WAIT_S}
    dot_on = dot_fresh(now) if fresh is None else fresh
    if not dot_on:
        _tm(base, fallback_reason="dot_inactive")
    if dot_on:
        m = request_msg(to, subject, body, why, now, channel, wait_s=wait_s)
        try:
            (post or _post)(m)
        except Exception as e:
            _log("REQUEST failed %s: %s - Claude reviews instead" % (to, str(e)[:150]))
            _tm(base, fallback_reason="dot_request_failed")
        else:
            items[k] = dict(base, msg=m["id"], state="waiting", reviewer="dot")
            _save(d, path)
            _log("REQUEST %s (%s) -> dot %s" % (to, channel, m["id"]))
            return "held", ("HELD FOR REVIEW - Dot is reviewing it (she has %d min, then Claude reviews). Her verdict "
                            "comes back to you. Tell the person nothing yet - nothing has gone out." % (wait_s // 60))
    r = claude_review(to, subject, body, why, channel, now, ask=review)
    el = round(time.time() - t0, 1)
    if not r:
        _tm(base, retries=1)                                              # the reviewer is out: it waits, retried every poll (STALE_S)
        items[k] = dict(base, state="waiting", reviewer="claude")
        _save(d, path)
        _log("CLAUDE REVIEW unavailable %s - queued, retried each poll" % to)
        return "held", "HELD FOR REVIEW - the reviewer is busy; it is retried in a few minutes. Nothing has gone out."
    items[k] = dict(base, review=r)
    _tm(items[k], answer_at=now + el, reviewer="claude")
    if r["verdict"] == "pass":
        items[k]["state"] = "decided"
        _tm(items[k], decision_at=now + el, decision="send", released_at=now + el)   # the channel sends it next
        _save(d, path)
        _log("PASS %s (%s) by claude" % (to, channel))
        return "go", "reviewed: PASS (Claude)"
    note = ("NOT SENT YET - REVIEW (Claude, independent reviewer; advice on the words - you decide): %s. %s\nRewrite it "
            "with these fixes and send the new version (it is reviewed again), or leave it if it should not go."
            % (r["verdict"].upper(), r["text"]))
    items[k].update(state="returned", note=note)
    _tm(items[k], decision_at=now + el, decision="returned")
    _save(d, path)
    _case(items[k], r, "returned to him")
    _log("%s %s (%s) by claude: %s" % (r["verdict"].upper(), to, channel, r["text"][:160]))
    return "held", note


def _post(m):
    import kino_coordination as KCo
    rel = KCo.write_files([m])
    if not KCo.commit_push(rel, "coordination: kino content review request"):
        # 12-24 execution audit: the file is written - the Team API serves it to Dot at once and the next push carries it.
        # Written = sent (raising made Claude review it too while Dot still received it).
        _log("REQUEST %s: Git push failed, the request stays on file (Team API serves it)" % m["id"])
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


def _created(m, now):
    """when a teammate's message was written (its 'created' ISO time); unreadable -> now (the poll that saw it)"""
    try:
        import calendar
        c = str(m.get("created") or m.get("created_at") or "")[:19]
        return float(calendar.timegm(time.strptime(c, "%Y-%m-%dT%H:%M:%S")))
    except Exception:
        return now


def settle(now=None, ask=None, send=None, repo=None, path=None, review=None):
    """the coordination poll (every ~2 min). Dot answered -> PASS goes as written; REVISE / HOLD -> he decides on her
    notes. No answer from Dot within WAIT_S, or Claude was busy -> the independent Claude review runs now, same rule.
    A revision he makes after notes is reviewed again before it goes. Every existing send rule still runs at sending."""
    now = now or time.time()
    d = _load(path)
    items = d.get("items") or {}
    wait = {k: v for k, v in items.items() if v.get("state") == "waiting"}
    if not wait:
        return {}
    ans = answers(repo) if any(v.get("msg") for v in wait.values()) else {}
    R = {}
    t0 = time.time()
    for k, it in wait.items():
        age = now - float(it["t"])
        _tm(it, requested_at=float(it["t"]), hot=bool(it.get("wait")))
        if age >= STALE_S:
            it["state"] = "stale"
            R["stale"] = R.get("stale", 0) + 1
            _log("STALE %s - not sent from the queue" % it["to"])
            _save(d, path)
            continue
        a = ans.get(it.get("msg")) if it.get("msg") else None
        if a:
            v = verdict_of("%s\n%s" % (a.get("subject") or "", a.get("body") or ""))
            it["review"] = {"by": "dot", "id": a["id"], "verdict": v or "?", "text": str(a.get("body") or "")[:3000]}
            _tm(it, answer_at=_created(a, now), reviewer="dot")
        elif it.get("reviewer") == "claude" or age >= float(it.get("wait") or WAIT_S):
            r = claude_review(it["to"], it["subject"], it["body"], it.get("why") or "", it.get("channel") or "email", now,
                              ask=review)
            _tm(it, fallback_reason="dot_late" if it.get("reviewer") == "dot" else None)
            if not r:
                _tm(it, fallback_reason="reviewer_out", retries=int((it.get("tm") or {}).get("retries") or 0) + 1)
                _save(d, path)
                continue                                     # retried next poll (STALE_S bounds it)
            it["review"] = r
            _tm(it, answer_at=now + round(time.time() - t0, 1), reviewer="claude")
        else:
            continue
        rv = it["review"]
        if rv["verdict"] == "pass":
            final = (it["subject"], it["body"])
            it["decision"] = {"action": "send", "why": "PASS (%s)" % rv.get("by"), "at": now}
            _tm(it, decision_at=now + round(time.time() - t0, 1), decision="send")
        else:
            _case(it, rv, "he decides")
            head = "%s'S REVIEW (%s - advice on the words, not permission):\n%s" % (
                str(rv.get("by") or "the reviewer").upper(), str(rv["verdict"]).upper(), rv["text"])
            res = None
            try:
                res = (ask or _ask)(DECIDE_SYS, "YOUR LETTER (written %d min ago) to @%s\nWhy: %s\nSUBJECT: %s\n\n%s"
                                    "\n\n%s\n\n%s\n\n%s" % (age // 60, str(it["to"]).split("@")[-1], it.get("why") or "",
                                                          it["subject"], it["body"], head, record(it["to"], now),
                                                          lessons()))
            except Exception as e:
                _log("DECIDE failed %s: %s" % (it["to"], str(e)[:150]))
            if not isinstance(res, dict) or res.get("action") not in ("send", "drop"):
                continue                                     # his brain is out: tried again next poll (STALE_S bounds it)
            it["decision"] = {"action": res["action"], "why": str(res.get("why") or "")[:300], "at": now}
            _tm(it, decision_at=now + round(time.time() - t0, 1), decision=res["action"])
            if res["action"] == "drop":
                it["state"] = "dropped"
                R["dropped"] = R.get("dropped", 0) + 1
                _log("DROPPED %s after %s: %s" % (it["to"], rv["verdict"], it["decision"]["why"]))
                _save(d, path)
                continue
            final = (str(res.get("subject") or it["subject"]), str(res.get("body") or it["body"]))
            # his revision is reviewed again before it goes (12-24); a HOLD is never overridden with the same words:
            # unchanged text after a HOLD needs its own fresh PASS too, else it does not go (Dot 12-25 a82985)
            if final != (it["subject"], it["body"]) or rv["verdict"] == "hold":
                r2 = claude_review(it["to"], final[0], final[1], it.get("why") or "", it.get("channel") or "email", now,
                                   ask=review)
                if not r2 or r2["verdict"] != "pass":
                    it["state"] = "dropped"
                    it["decision"] = dict(it["decision"], action="drop",
                                          why=("his revision" if final != (it["subject"], it["body"]) else "the held letter") + " did not pass review: %s" % ((r2 or {}).get("text") or
                                                                                         "reviewer unavailable")[:200])
                    if r2:
                        _case(dict(it, subject=final[0], body=final[1]), r2, "revision held")
                    R["dropped"] = R.get("dropped", 0) + 1
                    _log("DROPPED %s - revision not passed: %s" % (it["to"], it["decision"]["why"][:160]))
                    _save(d, path)
                    continue
        it["state"] = "decided" if final == (it["subject"], it["body"]) else "revised"
        items[_key(it["to"], *final)] = dict(it, subject=final[0], body=final[1], t=now, state="decided")
        _save(d, path)                                       # the decision is kept before the send (no double review)
        try:
            r = (send or _send)(it["to"], final[0], final[1], it.get("why") or "")
        except Exception as e:
            r = {"ok": False, "why": str(e)[:200]}
        it["sent"] = {"at": now, "ok": bool((r or {}).get("sent")), "why": str((r or {}).get("why") or "")[:200]}
        _tm(it, sent_at=(now + round(time.time() - t0, 1)) if it["sent"]["ok"] else None, send_ok=it["sent"]["ok"])
        kept = items.get(_key(it["to"], *final))                # 12-25: the kept copy carries the send record too
        if kept is not None and kept is not it:
            kept["sent"] = it["sent"]
        R["sent" if it["sent"]["ok"] else "not_sent"] = R.get("sent" if it["sent"]["ok"] else "not_sent", 0) + 1
        _log("DECIDED %s (%s %s) -> %s %s" % (it["to"], rv.get("by"), rv["verdict"], "SENT" if it["sent"]["ok"] else
                                              "NOT SENT", it["sent"]["why"]))
        _save(d, path)
    return R


# --------------------------------------------------------------------------------------------- reviewer + learning loop
REVIEW_SYS = (
    "You are an independent reviewer (Claude) of messages that Kino - the AI of Kinoverse, a small AI-assisted studio - is "
    "about to send to people outside (businesses, buyers, providers). You are not Kino and you do not write for him; you "
    "check. Judge the exact final text, its recipient and channel, against what is on record. Look for: a promise, price, "
    "date, availability, experience or result that the record does not support; a wrong role (treating a buyer as a "
    "provider or the reverse, standing between a buyer and a provider who already offered to her directly, presenting "
    "someone as his client who is not); a second message to someone who has not answered the first; a repeated offer; "
    "an unclear fee; pressure; a FIRST message to a person that does not say plainly Kino is an AI; a reply inside an "
    "existing conversation (the record shows letters exchanged) that introduces Kino again as if new - he said what he "
    "is in his first message, so a repeated introduction is the error there (identity_repeat), never its absence; "
    "anything that hides that Kino is an AI (in a first message, or when asked); the owner's name; a teammate's name; a public fee "
    "or pitch where it does not belong; a message that does not answer what the person actually said. A public first "
    "comment under a stranger's request (a reply on Bluesky, Mastodon, X, a group) must carry NO fee, price, 'free' or "
    "terms at all - another rule forbids them there, the terms come later in private - so never ask for them in one; an "
    "unclear fee only matters in a private message or email that talks about the work. Do NOT block for "
    "style or taste, and do not obstruct a correct, useful message: PASS it. Answer JSON only: {\"verdict\": \"PASS\" | "
    "\"REVISE\" | \"HOLD\", \"notes\": [\"2-4 material changes, each one line\"], \"error_class\": \"unsupported_claim|"
    "wrong_role|repeat_contact|unclear_fee|pressure|identity|identity_repeat|privacy|off_target|other|none\", \"principle\": \"the "
    "general rule he broke, one line, field-agnostic\"}. REVISE = fixable with the notes; HOLD = it should not go "
    "(consent, safety, platform rule, role, repeat contact).")


def claude_review(to, subject, body, why="", channel="email", now=None, ask=None):
    """the independent fallback reviewer (owner 12-24: when Dot is not available, Claude reviews) - a separate call with
    its own instructions, labelled as Claude. -> {"by", "verdict", "text", "error_class", "principle"} or None"""
    now = now or time.time()
    user = ("CHANNEL: %s\nRECIPIENT: @%s\nWHY KINO WRITES: %s\n\nSUBJECT: %s\n\n%s\n\nWHAT IS ON RECORD:\n%s"
            % (channel, str(to).split("@")[-1], _redact(why)[:800] or "(not given)", _redact(subject)[:200],
               _redact(body)[:3500], record(to, now)))
    try:
        res = (ask or _ask)(REVIEW_SYS, user)
    except Exception as e:
        _log("CLAUDE REVIEW failed %s: %s" % (to, str(e)[:150]))
        return None
    if not isinstance(res, dict):
        return None
    v = str(res.get("verdict") or "").strip().lower()
    if v not in ("pass", "revise", "hold"):
        return None
    notes = [str(x)[:300] for x in (res.get("notes") or []) if str(x).strip()][:4]
    return {"by": "claude", "verdict": v, "text": " | ".join(notes) or "(no notes)",
            "error_class": str(res.get("error_class") or "")[:40], "principle": str(res.get("principle") or "")[:300]}


def _case(it, rv, disposition, path=None):
    """one REVISE / HOLD = one redacted case (12-24 owner: amend Kino each time he makes a mistake): original text,
    reviewer, verdict, notes, error class, general principle, what happened. Claude reads them in the watch and turns the
    repeated ones into durable fixes; the recent principles go back to Kino before his next letters (lessons())."""
    try:
        with open(path or CASES, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "to_domain": str(it.get("to") or "").split("@")[-1],
                                "channel": it.get("channel") or "email", "subject": _redact(it.get("subject"))[:200],
                                "body": _redact(it.get("body"))[:2500], "reviewer": rv.get("by"),
                                "verdict": rv.get("verdict"), "notes": str(rv.get("text") or "")[:1200],
                                "error_class": rv.get("error_class") or "", "principle": rv.get("principle") or "",
                                "disposition": disposition}, ensure_ascii=False) + "\n")
    except Exception:
        pass


# 2026-12-26: until this moment the reviewer's record counted only letters SINCE their last reply, so every reply after an
# answer read "you have never written to them" - the prior-contact / repeat-contact lessons of that time taught him to write
# replies "as a first contact" (re-introducing himself in existing threads). Those lessons are not fed back.
RECORD_FIX_T = 1798250600
_BAD_RECORD_CLASSES = ("unsupported_claim", "repeat_contact")


def lessons(n=6, path=None, within_s=14 * 86400):
    """the latest distinct principles from review cases -> a short block for his letter writing and decisions"""
    seen, out = set(), []
    try:
        rows = [json.loads(x) for x in open(path or CASES, encoding="utf-8") if x.strip()]
    except Exception:
        rows = []
    now = time.time()
    for r in reversed(rows):
        pr = str(r.get("principle") or "").strip()
        if float(r.get("t") or 0) < RECORD_FIX_T and r.get("error_class") in _BAD_RECORD_CLASSES:
            continue                           # judged against the broken exchange count (see RECORD_FIX_T)
        if pr and pr.lower() not in seen and now - float(r.get("t") or 0) < within_s:
            seen.add(pr.lower())
            out.append("- %s (%s)" % (pr, r.get("error_class") or "?"))
        if len(out) >= n:
            break
    return ("LESSONS FROM YOUR LAST REVIEWED MESSAGES (keep them):\n" + "\n".join(out)) if out else ""


def dot_fresh(now=None):
    """Dot is active: her Team API heartbeat, or a message of hers on the board, within DOT_FRESH_S"""
    now = now or time.time()
    try:
        import kino_team_api as KT
        if now - float((KT.heartbeats(now=now).get("dot") or {}).get("t") or 0) < DOT_FRESH_S:
            return True
    except Exception:
        pass
    try:
        import kino_coordination as KCo
        fs = glob.glob(os.path.join(KCo._bridge(), KCo.ROOT, "messages", "dot", "*.json"))
        return bool(fs) and now - max(os.path.getmtime(f) for f in fs) < DOT_FRESH_S
    except Exception:
        return False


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
        out.append(_exchange_line(a, now, history))
    except Exception as e:
        out.append("(the exchange with them could not be read: %s - do not assume a first contact)" % str(e)[:80])
    return "\n".join(out) or "NOTHING ON RECORD for this address."


def _exchange_line(a, now, history=None):
    """2026-12-26 (owner screenshot: a reply in an existing email thread re-introduced Kino; this record had said "none - you
    have never written to them" because it counted only letters SINCE their last reply). The whole exchange, both ways,
    for email (his mail copies) and for private channels (the one conversation core, "channel:ident")."""
    if history is not None:                    # (n_out, last_out[, n_in]) given by a test or a caller
        h = tuple(history) + (0,) * 3
        x = {"out": h[0], "last_out": h[1], "in": h[2], "first_out": h[1]}
        un = None
    elif "@" in a:
        import kino_mail as KM
        x = KM.exchange(a)
        un = KM.unanswered(a, now)[0]
    else:
        import kino_conv as KCV
        ck = a if ":" in a else ""
        if not ck or not os.path.exists(KCV._CFG.get("db") or KCV.DB):   # a read never creates the store
            return ("LETTERS EXCHANGED: not tracked for this recipient - do NOT treat it as a first contact unless the "
                    "message itself is one, and do not ask for an introduction in a reply.")
        M = KCV.messages([ck], 500)
        o = [m["t"] for m in M if m["dir"] == "out" and m.get("status") in ("sent", "delivered")]
        i = [m["t"] for m in M if m["dir"] == "in"]
        x = {"out": len(o), "last_out": max(o or [0]), "first_out": min(o or [0]), "in": len(i)}
        un = len([t for t in o if t > max(i or [0])])
        if not M and KCV.history_state(ck)[0] in ("missing", "partial", "unknown"):
            return ("LETTERS EXCHANGED: unknown - the history of this conversation could not be read. Do NOT treat it as a "
                    "first contact and do not ask for an introduction.")
    if not x["out"] and not x["in"]:
        return ("LETTERS THAT LEFT TO THIS ADDRESS: none - you have never written to them; nothing either way - a first "
                "contact (it must say plainly that Kino is an AI).")
    return ("LETTERS THAT LEFT TO THIS ADDRESS: %d (first %s, last %.0f h ago); they wrote %d%s. This is an "
            "EXISTING conversation: a 'Re:' and references to what was said are correct; Kino already said he is an AI "
            "in his first letter, so a new self-introduction here is a mistake (identity_repeat) - never ask to add one."
            % (x["out"], time.strftime("%d/%m/%Y", time.gmtime(x["first_out"])) if x.get("first_out") else "?",
               (now - x["last_out"]) / 3600 if x["last_out"] else 0, x["in"],
               "" if un is None else "; unanswered since their last: %d" % un)) if x["out"] else (
        "LETTERS THAT LEFT TO THIS ADDRESS: none, but they wrote to Kino %d time(s) - Kino never wrote to this address - his first letter here must "
        "say plainly that he is an AI." % x["in"])


def _ask(system, user):
    import kino_contact_find as CF
    return CF._ask(system, user)


def _send(to, subject, body, why):
    import kino_mail as KM
    return KM.send(to, subject, body, why=why or "first letter, after Dot's review")
