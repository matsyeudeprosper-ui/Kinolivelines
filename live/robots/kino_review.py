"""2026-12-22 (owner: "I have asked Dot to be Kino's content reviewer ... he will be sending you and you review and he applies
the review if it looks good ... but you guys do it fast"): a FIRST letter to someone new waits for Dot's review.

Dot's own protocol (Bridge message dot-20261222T140730Z-911d0a): a Kino message to dot, type research_request, subject
CONTENT REVIEW, redacted draft + short public context; the existing doorbell ping; Dot answers once (reply_to) with
PASS / REVISE / HOLD and 2-5 material changes. Kino evaluates the review and decides; Dot never sends.

    gate(to, subject, body, why, now)  -> ("go", note) | ("held", why)        called by kino_mail before a first letter
    settle(now, ask, send)              -> what happened to the waiting letters (coordination poll, every 2 min)

PASS          -> the letter he wrote goes as written (no model call)
REVISE / HOLD -> he reads Dot's notes and decides himself: send as is, send his revision, or drop it
no answer     -> after WAIT_S the letter goes as he wrote it, marked UNREVIEWED for Claude's watch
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
        if it.get("state") in ("pass", "decided", "timeout"):
            return "go", it.get("state")
        if it.get("state") == "dropped":
            return "held", "you dropped this letter after Dot's review"
        return "held", ("HELD FOR REVIEW - Dot is reviewing this first letter (sent to her at %s UTC). It leaves by itself "
                        "when she passes it, or you decide on her notes; nothing to do now."
                        % time.strftime("%H:%M", time.gmtime(float(it["t"]))))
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
                    "it leaves by itself when she passes it (or after %d min without her answer), and if she asks for "
                    "changes you decide on her notes. Tell the person nothing yet - nothing has gone out." % (WAIT_S // 60))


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


DECIDE_SYS = ("You are Kino. Before your first letter to someone new left, Dot (your teammate, the owner's content "
              "reviewer) read it. Read her review with your own judgement: take what makes the letter truer, clearer or "
              "more useful to them; keep what you are sure of. Never add a promise, price, date or claim you have not "
              "verified. Answer JSON only: {\"action\": \"send\" | \"drop\", \"subject\": \"...\", \"body\": \"...\", "
              "\"why\": \"one line\"} - send = the final letter (as it was, or revised by you); drop = it should not go.")


def settle(now=None, ask=None, send=None, repo=None, path=None):
    """the coordination poll: Dot's answers applied, late ones let go. -> counts"""
    now = now or time.time()
    d = _load(path)
    items = d.get("items") or {}
    wait = {k: v for k, v in items.items() if v.get("state") == "waiting"}
    if not wait:
        return {}
    ans = answers(repo)
    R = {}
    for k, it in wait.items():
        a = ans.get(it.get("msg"))
        if a:
            v = verdict_of("%s\n%s" % (a.get("subject") or "", a.get("body") or ""))
            it["review"] = {"id": a["id"], "verdict": v or "?", "text": str(a.get("body") or "")[:3000]}
            if v == "pass":
                it["state"] = "pass"
                final = (it["subject"], it["body"])
            else:
                res = None
                try:
                    res = (ask or _ask)(DECIDE_SYS, "YOUR LETTER to a business at @%s\nWhy: %s\nSUBJECT: %s\n\n%s\n\nDOT'S REVIEW "
                                        "(%s):\n%s" % (str(it["to"]).split("@")[-1], it.get("why") or "", it["subject"],
                                                       it["body"], v.upper() or "no verdict word", it["review"]["text"]))
                except Exception as e:
                    _log("DECIDE failed %s: %s" % (it["to"], str(e)[:150]))
                if not isinstance(res, dict) or res.get("action") not in ("send", "drop"):
                    continue                                 # his brain is out: tried again next poll (the clock does not run out)
                it["decision"] = {"action": res["action"], "why": str(res.get("why") or "")[:300]}
                if res["action"] == "drop":
                    it["state"] = "dropped"
                    R["dropped"] = R.get("dropped", 0) + 1
                    _log("DROPPED %s after Dot %s: %s" % (it["to"], v, it["decision"]["why"]))
                    continue
                final = (str(res.get("subject") or it["subject"]), str(res.get("body") or it["body"]))
                it["state"] = "decided"
                # his final words pass this gate (the review is done); every other send rule still applies
                items[_key(it["to"], *final)] = dict(it, subject=final[0], body=final[1], t=now)
        elif now - float(it["t"]) >= WAIT_S:
            it["state"] = "timeout"
            final = (it["subject"], it["body"])
        else:
            continue
        _save(d, path)                                       # the decision is kept before the send (no double review)
        try:
            r = (send or _send)(it["to"], final[0], final[1], it.get("why") or "")
        except Exception as e:
            r = {"ok": False, "why": str(e)[:200]}
        it["sent"] = {"at": now, "ok": bool((r or {}).get("sent")), "why": str((r or {}).get("why") or "")[:200]}
        R[it["state"]] = R.get(it["state"], 0) + 1
        _log("%s %s -> %s %s" % (it["state"].upper(), it["to"], "SENT" if it["sent"]["ok"] else "NOT SENT", it["sent"]["why"]))
        _save(d, path)
    return R


def _ask(system, user):
    import kino_contact_find as CF
    return CF._ask(system, user)


def _send(to, subject, body, why):
    import kino_mail as KM
    return KM.send(to, subject, body, why=why or "first letter, after Dot's review")
