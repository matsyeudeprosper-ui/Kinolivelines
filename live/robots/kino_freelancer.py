"""kino_freelancer - official Freelancer.com API, seller side (12-24, owner priority via Dot + Kino). DISABLED BY DEFAULT.

What it does (and only this, per Dot's reading of the official developer portal 12-24 21:13):
  search()      read-only: GET /projects/0.1/projects/active/ with a Personal Access Token (single-user, the owner's own
                account). One token per environment, 30 days; kept ONLY in C:/ProgramData/kino_secret/freelancer.json.
  eligible(p)   status 'active' AND frontend_project_status 'open' (a frozen project can sit in the active list), a fixed or
                hourly budget with its own currency.code - never a guessed exchange rate - and not drafted before.
  feasible()    provider cost + platform fee + margin against the buyer's stated budget.maximum; unknown stays unknown.
  draft()       a truthful scoped proposal stored as a DRAFT: budget, currency, platform fee, margin, quota. Nothing is sent.
  approve()     a person approves one draft (by name, with evidence). Auto-approval does not exist.
  place()       sends an APPROVED draft only when the gate 'freelancer_bids_<env>' is true and auth is valid; one bid per project
                ever, a daily quota. Automatic bidding (no human approval) is refused unless a WRITTEN platform exception is
                recorded (gate 'freelancer_autobid_exception_<env>' = {"evidence": ...}) - the portal prohibits auto-bidder bots.
Contacts, messages, files, milestones and money stay ON the platform. Sandbox and production never share state, ids or money.
Auth fails closed: no token, an expired one, or a 401/403 -> nothing is read or sent, and the owner is told (once a day).
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SECRET = "C:/ProgramData/kino_secret/freelancer.json"      # {"sandbox": {"token": "...", "created": <unix>}, "prod": {...}}
STATE_DIR = "C:/ProgramData/kino_freelancer"                 # private state, never in the public repo
GATES = os.path.join(HERE, "kino_outreach_gates.json")
LOG = os.path.join(STATE_DIR, "kino_freelancer.log")         # private too (project ids, amounts)
BASE = {"sandbox": "https://www.freelancer-sandbox.com/api", "prod": "https://www.freelancer.com/api"}
TOKEN_DAYS = 30
REMIND_DAYS = 4                    # the owner is reminded this many days before the token ends
BID_QUOTA_DAY = 5
# Freelancer's project fee for the freelancer (fees and charges page): fixed price 10% or 5 USD, whichever is greater;
# hourly 10%. TO BE CONFIRMED by Dot against the live fees page before any production bid (FEE_VERIFIED stays False).
FEE_RATE, FEE_MIN_USD, FEE_VERIFIED = 0.10, 5.0, False
NOTIFY = None                      # set by the app: one line to the owner


def _log(line):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _st():
    return __import__("kino_state")


def store(env):
    if env not in BASE:
        raise ValueError("env must be sandbox or prod")
    return os.path.join(STATE_DIR, "freelancer_%s.json" % env)


def _fix(d):
    for k in ("projects", "drafts", "bids", "auth"):
        d.setdefault(k, {})
    return d


def load(env, path=None):
    return _fix(_st().read(path or store(env), default=dict) or {})


def _mut(env, fn, path=None):
    out = []
    os.makedirs(os.path.dirname(path or store(env)), exist_ok=True)
    _st().update(path or store(env), lambda d: out.append(fn(_fix(d))), default=dict)
    return out[0] if out else None


def gate(key, gates=None):
    try:
        return json.load(open(gates or GATES, encoding="utf-8")).get(key)
    except Exception:
        return None


def _owner(env, line, path=None, now=None):
    """one note per kind per day - the owner is told, never spammed"""
    now = now or time.time()
    k = line.split(":", 1)[0]

    def f(d):
        last = float((d["auth"].get("told") or {}).get(k) or 0)
        if now - last < 86400:
            return False
        d["auth"].setdefault("told", {})[k] = now
        return True
    if _mut(env, f, path) and NOTIFY:
        try:
            NOTIFY("Freelancer (%s): %s" % (env, line))
        except Exception:
            pass


# ------------------------------------------------------------------ auth (fail closed)
def token(env, secret=None, now=None, path=None):
    """-> (token, "") or (None, why). Expired or missing = no token at all."""
    now = now or time.time()
    try:
        t = (json.load(open(secret or SECRET, encoding="utf-8")).get(env) or {})
    except Exception:
        t = {}
    tok, created = str(t.get("token") or "").strip(), float(t.get("created") or 0)
    if not tok or not created:
        return None, "no %s token on the VPS (owner: create a Personal Access Token, see the module doc)" % env
    left = created + TOKEN_DAYS * 86400 - now
    if left <= 0:
        _owner(env, "token expired: create a new Personal Access Token in your Freelancer settings", path, now)
        return None, "the %s token expired" % env
    if left < REMIND_DAYS * 86400:
        _owner(env, "token ends in %.0f day(s): renew it in your Freelancer settings" % (left / 86400), path, now)
    bad = (load(env, path)["auth"].get("invalid") or {})
    if bad and bad.get("tok") == _fp(tok):
        return None, "the %s token was refused by Freelancer (%s) - a new one is needed" % (env, bad.get("why"))
    return tok, ""


def _fp(tok):
    """a short fingerprint of a token (never the token itself) - a refused token is recognised, a new one is not"""
    import hashlib
    return hashlib.sha256(tok.encode()).hexdigest()[:12]


def _http(env, method, route, tok, query=None, body=None, timeout=25):
    url = BASE[env] + route + (("?" + urllib.parse.urlencode(query, doseq=True)) if query else "")
    data = json.dumps(body).encode() if body is not None else None
    rq = urllib.request.Request(url, data=data, method=method, headers={
        "freelancer-oauth-v1": tok, "Content-Type": "application/json", "User-Agent": "kino-freelancer/1"})
    try:
        with urllib.request.urlopen(rq, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except Exception:
            return e.code, {}


def call(env, method, route, query=None, body=None, transport=None, secret=None, path=None, now=None):
    """-> (result dict, "") or (None, why). A 401/403 marks this token invalid until a new one is created."""
    tok, why = token(env, secret, now, path)
    if not tok:
        return None, why
    try:
        code, js = (transport or _http)(env, method, route, tok, query, body)
    except Exception as e:
        return None, "network: %s" % str(e)[:120]
    if code in (401, 403):
        _mut(env, lambda d: d["auth"].update(invalid={"tok": _fp(tok), "why": "HTTP %d" % code, "t": now or time.time()}),
             path)
        _owner(env, "auth refused (HTTP %d): the token is no longer accepted" % code, path, now)
        return None, "auth refused (HTTP %d)" % code
    if code >= 400 or (js or {}).get("status") == "error":
        return None, "HTTP %d: %s" % (code, str((js or {}).get("message") or "")[:160])
    return (js or {}).get("result") or {}, ""


# ------------------------------------------------------------------ read
def search(env, query, limit=20, transport=None, secret=None, path=None, now=None):
    """read-only. -> (list of normalised projects, why). Persists every project id seen (never re-processed blindly)."""
    now = now or time.time()
    res, why = call(env, "GET", "/projects/0.1/projects/active/", {
        "query": query, "limit": int(limit), "full_description": "true", "job_details": "true"},
        transport=transport, secret=secret, path=path, now=now)
    if res is None:
        return [], why
    out = [norm(p) for p in (res.get("projects") or []) if isinstance(p, dict) and p.get("id")]

    def f(d):
        for p in out:
            old = d["projects"].get(str(p["id"])) or {}
            d["projects"][str(p["id"])] = dict(p, first_seen=old.get("first_seen") or now, seen=now)
    _mut(env, f, path)
    return out, ""


def norm(p):
    b, c = p.get("budget") or {}, p.get("currency") or {}
    num = lambda x: float(x) if isinstance(x, (int, float)) else None
    return {"id": int(p["id"]), "title": str(p.get("title") or "")[:200], "status": p.get("status"),
            "frontend_status": p.get("frontend_project_status"), "type": p.get("type"),
            "budget_min": num(b.get("minimum")), "budget_max": num(b.get("maximum")),
            "currency": str(c.get("code") or "") or None, "seo_url": p.get("seo_url"),
            "description": str(p.get("description") or p.get("preview_description") or "")[:4000],
            "bids": (p.get("bid_stats") or {}).get("bid_count"), "submitted": p.get("time_submitted")}


def eligible(p, d=None):
    """-> (True, "") or (False, why)"""
    if p.get("status") != "active" or p.get("frontend_status") != "open":
        return False, "not open (status %s / %s)" % (p.get("status"), p.get("frontend_status"))
    if not p.get("currency"):
        return False, "no currency stated"
    if p.get("type") not in ("fixed", "hourly"):
        return False, "unknown project type %s" % p.get("type")
    if d is not None:
        pid = str(p["id"])
        if pid in d["bids"]:
            return False, "already bid on this project"
        if any(x.get("project") == p["id"] and x.get("state") not in ("rejected", "expired") for x in d["drafts"].values()):
            return False, "a draft already exists for this project"
    return True, ""


def platform_fee(amount, ptype="fixed", usd_rate=None):
    """the freelancer's fee on a bid amount, in the project's currency. The 5 USD floor is converted only with a rate
    given by the caller (never guessed); without one the floor is reported as unknown."""
    fee = amount * FEE_RATE
    if ptype == "fixed":
        if usd_rate:
            fee = max(fee, FEE_MIN_USD * usd_rate)
        else:
            return {"fee": round(fee, 2), "floor_unknown": True, "verified": FEE_VERIFIED}
    return {"fee": round(fee, 2), "floor_unknown": False, "verified": FEE_VERIFIED}


def feasible(budget_max, currency, provider_cost, margin, bid_currency=None, ptype="fixed", usd_rate=None):
    """-> {"ok": True|False|None, "why", "total"}. None = the budget is unknown: negotiation is NOT blocked for that, but no
    numeric quote is inferred either."""
    if budget_max is None or not currency:
        return {"ok": None, "why": "budget unknown - ask, do not guess", "total": None}
    if bid_currency and bid_currency != currency:
        return {"ok": None, "why": "costs in %s, budget in %s - no guessed exchange rate" % (bid_currency, currency),
                "total": None}
    need = float(provider_cost) + float(margin)
    fee = platform_fee(need / (1 - FEE_RATE), ptype, usd_rate)["fee"]
    total = round(need + fee, 2)
    if total > float(budget_max):
        return {"ok": False, "why": "needs %.2f %s (cost %.2f + margin %.2f + fee %.2f) > budget max %.2f" % (
            total, currency, provider_cost, margin, fee, budget_max), "total": total}
    return {"ok": True, "why": "", "total": total}


# ------------------------------------------------------------------ drafts -> human approval -> place
def draft(env, p, text, amount, period_days, provider_cost=0.0, margin=0.0, by="kino", path=None, now=None):
    """-> (draft id, "") or (None, why). Never sends anything."""
    now = now or time.time()
    if not str(text or "").strip():
        return None, "empty proposal"
    ok, why = eligible(p, load(env, path))
    if not ok:
        return None, why
    if p.get("budget_min") is not None and amount < p["budget_min"]:
        return None, "amount below the buyer's stated minimum"
    fz = feasible(p.get("budget_max"), p.get("currency"), provider_cost, margin, ptype=p.get("type"))
    if fz["ok"] is False:
        return None, "not feasible: " + fz["why"]
    did = "fd-%s-%d" % (env, p["id"])
    rec = {"id": did, "env": env, "project": p["id"], "title": p.get("title"), "text": str(text)[:5000],
           "amount": float(amount), "currency": p["currency"], "period": int(period_days), "type": p.get("type"),
           "budget": [p.get("budget_min"), p.get("budget_max")], "fee": platform_fee(float(amount), p.get("type")),
           "provider_cost": float(provider_cost), "margin": float(margin), "feasible": fz,
           "state": "awaiting_approval", "by": by, "t": now}

    def f(d):
        ok2, why2 = eligible(p, d)                   # checked again inside the lock: one draft per project
        if not ok2:
            return why2
        d["drafts"][did] = rec
        return ""
    w = _mut(env, f, path)
    if w:
        return None, w
    _log("DRAFT %s %s %.2f %s" % (env, p["id"], amount, p["currency"]))
    return did, ""


def approve(env, did, by, evidence, path=None, now=None):
    """a PERSON approves one draft. 'kino' or any automatic caller is refused."""
    if not str(by or "").strip() or str(by).lower() in ("kino", "auto", "system", "muse", "dot", "claude"):
        return "a draft is approved by a person (the owner), never automatically"
    if not str(evidence or "").strip():
        return "approval needs evidence (where / when the owner said yes)"

    def f(d):
        x = d["drafts"].get(did)
        if not x:
            return "no draft %s" % did
        if x["state"] != "awaiting_approval":
            return "draft is %s" % x["state"]
        x.update(state="approved", approved={"by": str(by)[:60], "evidence": str(evidence)[:300], "t": now or time.time()})
        return ""
    return _mut(env, f, path)


def _self_id(env, transport, secret, path, now):
    d = load(env, path)
    if d["auth"].get("self_id"):
        return d["auth"]["self_id"], ""
    res, why = call(env, "GET", "/users/0.1/self/", transport=transport, secret=secret, path=path, now=now)
    if res is None or not res.get("id"):
        return None, why or "no user id"
    _mut(env, lambda dd: dd["auth"].update(self_id=int(res["id"])), path)
    return int(res["id"]), ""


def place(env, did, transport=None, secret=None, path=None, gates=None, now=None, fresh=None):
    """send ONE approved draft as a bid. -> "" or why refused. fresh(project_id) -> normalised project re-read just before
    sending (open + eligible again); default: a read through the API."""
    now = now or time.time()
    if gate("freelancer_bids_%s" % env, gates) is not True:
        return "bids are switched off for %s (gate freelancer_bids_%s)" % (env, env)
    if env == "prod" and not FEE_VERIFIED:
        return "the platform fee is not verified yet - no production bid"
    d = load(env, path)
    x = d["drafts"].get(did)
    if not x:
        return "no draft %s" % did
    if str(x["project"]) in d["bids"]:
        return "already bid on this project"
    if x["state"] != "approved" or not (x.get("approved") or {}).get("by"):
        ex = gate("freelancer_autobid_exception_%s" % env, gates)
        if not (isinstance(ex, dict) and str(ex.get("evidence") or "").strip()):
            return "not approved by a person, and no written platform exception for automatic bids"
    day = sum(1 for b in d["bids"].values() if now - float(b.get("t") or 0) < 86400)
    if day >= BID_QUOTA_DAY:
        return "daily bid quota reached (%d)" % BID_QUOTA_DAY
    if fresh is None:
        def fresh(pid):
            res, _w = call(env, "GET", "/projects/0.1/projects/%d/" % pid, transport=transport, secret=secret, path=path,
                           now=now)
            return norm(res) if res and res.get("id") else None
    p = fresh(x["project"])
    if not p:
        return "the project could not be re-read"
    ok, why = eligible(p)
    if not ok:
        _mut(env, lambda dd: dd["drafts"][did].update(state="expired", why=why), path)
        return "no longer eligible: " + why
    me, why = _self_id(env, transport, secret, path, now)
    if not me:
        return "auth: " + why

    def claim(dd):                                    # one bid per project, even with two callers
        if str(x["project"]) in dd["bids"]:
            return False
        dd["bids"][str(x["project"])] = {"draft": did, "state": "sending", "t": now}
        return True
    if not _mut(env, claim, path):
        return "already bid on this project"
    res, why = call(env, "POST", "/projects/0.1/bids/", body={
        "project_id": int(x["project"]), "bidder_id": me, "amount": x["amount"], "period": x["period"],
        "milestone_percentage": 100, "description": x["text"]}, transport=transport, secret=secret, path=path, now=now)

    def done(dd):
        b = dd["bids"][str(x["project"])]
        if res is None:
            b.update(state="failed", why=why)         # kept: a failed bid is never retried blindly (it may have landed)
        else:
            b.update(state="sent", bid_id=res.get("id"))
            dd["drafts"][did]["state"] = "sent"
    _mut(env, done, path)
    _log("BID %s project %s -> %s" % (env, x["project"], "sent" if res is not None else "FAILED " + why))
    return "" if res is not None else "send failed: " + why


def status(env, path=None):
    d = load(env, path)
    return {"env": env, "projects_seen": len(d["projects"]), "drafts": {s: sum(1 for x in d["drafts"].values()
            if x["state"] == s) for s in ("awaiting_approval", "approved", "sent", "expired")},
            "bids": len(d["bids"]), "bids_enabled": gate("freelancer_bids_%s" % env) is True,
            "auth_invalid": bool(d["auth"].get("invalid")), "fee_verified": FEE_VERIFIED}
