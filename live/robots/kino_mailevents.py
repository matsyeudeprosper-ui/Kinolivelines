"""2026-12-16 (owner point 5): what really happened to the emails Kino sent - delivered, bounced, complained - from Resend's
signed webhook (free, set up once by Claude with the existing key). Measures delivery failures; a hard-bounced or complaining
address is never written to again (kino_mail.send asks blocked()).

  receive(headers, raw)  the app's /resend_webhook: Standard Webhooks signature checked, event kept -> (code, text)
  blocked(addr)          '' or why this address must not get another email
  stats(days)            {"sent", "delivered", "bounced", "complained", "delayed", "bounce_rate"} over the last days
Store: kino_mail_events.jsonl (one line per event, private)."""
import json, os, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_mail_events.jsonl")
LOG = os.path.join(HERE, "kino_mailevents.log")
SECRET = r"C:\ProgramData\kino_secret\resend.json"
KINDS = {"email.sent": "sent", "email.delivered": "delivered", "email.bounced": "bounced", "email.complained": "complained",
         "email.delivery_delayed": "delayed", "email.failed": "failed"}
_LK = threading.Lock()
_C = {"t": 0.0, "rows": []}


def _secret():
    try:
        return json.load(open(SECRET, encoding="utf-8")).get("webhook_secret") or ""
    except Exception:
        return ""


def receive(headers, raw, secret=None):
    import kino_whop as W                       # the same Standard Webhooks check the card payments use
    sec = secret if secret is not None else _secret()
    h = {str(k).lower(): v for k, v in (headers or {}).items()}
    for n in ("id", "timestamp", "signature"):          # Resend signs through Svix: svix-* headers, same scheme
        if "svix-" + n in h and "webhook-" + n not in h:
            h["webhook-" + n] = h["svix-" + n]
    if not (sec and W.verify(h, raw, sec)):
        try:
            with open(LOG, "a", encoding="utf-8") as f:
                f.write("%s refused: bad or missing signature (headers %s)\n" % (
                    time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), ",".join(sorted(k for k in h if "-" in k))[:300]))
        except Exception:
            pass
        return 401, "bad signature"
    try:
        ev = json.loads(raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw)
    except Exception:
        return 400, "bad json"
    k = KINDS.get(str(ev.get("type")))
    if not k:
        return 200, "ignored"
    d = ev.get("data") or {}
    b = d.get("bounce") or {}
    row = {"t": time.time(), "kind": k, "id": d.get("email_id"), "to": [str(x).strip().lower() for x in d.get("to") or []],
           "subject": str(d.get("subject") or "")[:120], "bounce": str(b.get("type") or "")[:40],
           "why": str(b.get("message") or b.get("subType") or "")[:200]}
    with _LK:
        with open(STORE, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        _C["t"] = 0.0
    return 200, "ok"


def _rows():
    if time.time() - _C["t"] < 60:
        return _C["rows"]
    out = []
    try:
        with open(STORE, encoding="utf-8") as f:
            for ln in f:
                try:
                    out.append(json.loads(ln))
                except Exception:
                    pass
    except FileNotFoundError:
        pass
    _C["rows"], _C["t"] = out, time.time()
    return out


def blocked(addr):
    a = str(addr or "").strip().lower()
    for r in _rows():
        if a in (r.get("to") or []):
            if r.get("kind") == "complained":
                return "NOT SENT - %s marked your earlier email as spam; never write to them again" % a
            if r.get("kind") == "bounced" and str(r.get("bounce")).lower() != "transient":
                return "NOT SENT - %s does not exist or refuses mail (bounced: %s); find another way to reach them" % (
                    a, r.get("why") or r.get("bounce") or "permanent")
    return ""


def stats(days=7, now=None):
    now = now or time.time()
    S = {"sent": 0, "delivered": 0, "bounced": 0, "complained": 0, "delayed": 0, "failed": 0}
    for r in _rows():
        if r.get("t", 0) >= now - days * 86400 and r.get("kind") in S:
            S[r["kind"]] += 1
    S["bounce_rate"] = round(S["bounced"] / S["sent"], 3) if S["sent"] else None
    return S


def undelivered_block(days=7, now=None):
    """2026-12-17 (owner review pt 4: "he must recognize failed execution independently and decide whether a retry or a
    correction is appropriate"): his emails of the last days that did NOT reach the person (bounced for good, failed at the
    mail service, or marked as spam), as facts for his desk. Sent is not delivered. '' when there are none."""
    now = now or time.time()
    L = []
    for r in _rows():
        if now - float(r.get("t") or 0) > days * 86400:
            continue
        k = r.get("kind")
        if k == "bounced" and str(r.get("bounce")).lower() == "transient":
            continue
        if k not in ("bounced", "failed", "complained"):
            continue
        if all(str(a).endswith("@resend.dev") for a in r.get("to") or [""]):
            continue                       # the mail service's own test addresses (setup checks), not anyone he wrote to
        L.append("- %s to %s, \"%s\": %s" % (time.strftime("%d/%m %H:%M", time.gmtime(float(r["t"]))), ", ".join(r.get("to") or [])[:80],
                                             str(r.get("subject") or "")[:70],
                                             {"bounced": "BOUNCED, never reached them (%s)" % (r.get("why") or r.get("bounce") or "permanent"),
                                              "failed": "FAILED at the mail service (%s)" % (r.get("why") or "no reason given"),
                                              "complained": "they MARKED IT AS SPAM - never write to them again"}[k]))
    if not L:
        return ""
    return ("YOUR EMAILS THAT DID NOT ARRIVE (last %d days, as the mail service reported - sent is not delivered; whatever "
            "depended on one has not reached that person; you decide what is right: another way to reach them, a correction, "
            "or letting it be):\n" % days) + "\n".join(L[-8:])
