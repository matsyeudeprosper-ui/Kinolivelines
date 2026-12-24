"""kino_freelancer - official Freelancer.com API, seller side (12-24, owner priority via Dot + Kino). DISABLED BY DEFAULT.

What it does (and only this, per Dot's reading of the official developer portal 12-24 21:13, reviewed 21:40):
  search()      read-only: GET /projects/0.1/projects/active/ with a Personal Access Token (single-user, the owner's own
                account). One token per environment, 30 days; kept ONLY in C:/ProgramData/kino_secret/freelancer.json.
  eligible(p)   status 'active' AND frontend_project_status 'open' (a frozen project can sit in the active list), a fixed
                budget with its own currency.code - never a guessed exchange rate - and not drafted before.
  money()       the REAL bid amount must sit inside the buyer's stated min..max, and what is left after the platform fee
                and tax must cover provider cost + margin. Any unknown (budget, fee floor in that currency, tax) or any
                non-finite / negative number -> no send. Hourly bids are refused until their unit/scope is verified.
  draft()       a truthful scoped proposal stored as a DRAFT with a digest of the exact bid + the project terms + the
                account (token fingerprint). Nothing is sent.
  approve()     a PERSON approves one draft through an approval verifier wired to the owner's own channel (none is wired
                yet -> nothing can be approved). The approval names the exact digest and expires.
  place()       sends an approved draft only when every check passes again INSIDE one atomic claim (gate, digest, expiry,
                one bid per project, daily + platform quota), after a fresh re-read of the project and of our existing
                bids on it. An uncertain write is reconciled through GET bids; a bid counts as sent only with a real
                matching bid id. Automatic bidding is refused unless a written, scope-specific platform exception is
                recorded AND independently verified (verifier injected; none wired).
Production also needs a fresh preflight (gate 'freelancer_prod_preflight'): fee floor per currency, bids left on the
plan, account eligibility, available balance and tax rate, each checked by a person. FEE_VERIFIED alone unlocks nothing.
Contacts, messages, files, milestones and money stay ON the platform. Sandbox and production never share state, ids or money.
Auth fails closed: no token, an expired one, or a 401/403 -> nothing is read or sent, and the owner is told (once a day).
HTTP: redirects are refused (the token is never forwarded), every response must have the documented shape, only reads
are retried.
"""
import hashlib
import json
import math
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
APPROVAL_TTL = 24 * 3600           # an approval is for this bid, now - not forever
PREFLIGHT_TTL = 7 * 86400          # production facts (plan, balance, fees) are re-checked weekly at least
# Freelancer's fee for the freelancer (live fees page, confirmed by Dot 12-24 21:40): fixed price max(10%, a floor shown
# as 5 USD; the floor in other currencies is set separately, NOT by daily FX); hourly 10% of payments.
FEE_RATE = 0.10
FEE_FLOOR = {"USD": 5.0}           # other currencies only from the preflight / gate 'freelancer_fee_floors'
FEE_VERIFIED = True                # the rate and the USD floor; production still needs the preflight below
HOURLY_VERIFIED = False            # hourly unit / scope / price API not verified -> no hourly bid
NOTIFY = None                      # set by the app: one line to the owner
NOT_PEOPLE = ("", "kino", "auto", "system", "muse", "dot", "claude", "chatgpt")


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


def _num(x):
    """a finite non-negative number, or None (bools, strings, NaN, inf and negatives are never money)"""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    x = float(x)
    return x if math.isfinite(x) and x >= 0 else None


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:24]


# ------------------------------------------------------------------ auth (fail closed)
def token(env, secret=None, now=None, path=None):
    """-> (token, "") or (None, why). Expired or missing = no token at all."""
    now = now or time.time()
    try:
        t = (json.load(open(secret or SECRET, encoding="utf-8")).get(env) or {})
    except Exception:
        t = {}
    tok, created = str(t.get("token") or "").strip(), _num(t.get("created")) or 0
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
    return hashlib.sha256(tok.encode()).hexdigest()[:12]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None                                   # a 3xx comes back as an error: the token is never forwarded


_OPENER = urllib.request.build_opener(_NoRedirect)


def _http(env, method, route, tok, query=None, body=None, timeout=25):
    url = BASE[env] + route + (("?" + urllib.parse.urlencode(query, doseq=True)) if query else "")
    data = json.dumps(body).encode() if body is not None else None
    rq = urllib.request.Request(url, data=data, method=method, headers={
        "freelancer-oauth-v1": tok, "Content-Type": "application/json", "User-Agent": "kino-freelancer/1"})
    try:
        with _OPENER.open(rq, timeout=timeout) as r:
            raw = r.read().decode()
            try:
                return r.status, json.loads(raw or "null")
            except ValueError:
                return r.status, None
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "null")
        except Exception:
            return e.code, None


def call(env, method, route, query=None, body=None, transport=None, secret=None, path=None, now=None, meta=None, fp=None):
    """-> (result dict, "") or (None, why). A 401/403 marks this token invalid until a new one is created.
    meta (a dict) gets "code" and "uncertain" (True when a WRITE may have landed: network error, 5xx, 3xx, bad shape)."""
    meta = meta if meta is not None else {}
    meta.update(code=None, uncertain=False)
    tok, why = token(env, secret, now, path)
    if not tok:
        return None, why
    if fp is not None and _fp(tok) != fp:            # one account for the whole read -> claim -> write sequence
        return None, "the token changed during this sequence - stopped"
    tries = 2 if method == "GET" else 1               # only reads are retried
    for i in range(tries):
        try:
            code, js = (transport or _http)(env, method, route, tok, query, body)
        except Exception as e:
            meta.update(code=None, uncertain=method != "GET")
            why = "network: %s" % str(e)[:120]
            continue
        meta["code"] = code
        if code in (401, 403):
            _mut(env, lambda d: d["auth"].update(invalid={"tok": _fp(tok), "why": "HTTP %d" % code,
                                                          "t": now or time.time()}), path)
            _owner(env, "auth refused (HTTP %d): the token is no longer accepted" % code, path, now)
            return None, "auth refused (HTTP %d)" % code
        if not isinstance(code, int) or code >= 500 or 300 <= code < 400:
            meta["uncertain"] = method != "GET"
            why = "HTTP %s" % code
            continue
        if code >= 400:
            msg = (js or {}).get("message") if isinstance(js, dict) else ""
            return None, "HTTP %d: %s" % (code, str(msg or "")[:160])
        if not (isinstance(js, dict) and js.get("status") == "success" and isinstance(js.get("result"), dict)):
            meta["uncertain"] = method != "GET"
            return None, "unexpected response shape (HTTP %d)" % code
        return js["result"], ""
    return None, why


# ------------------------------------------------------------------ read
def search(env, query, limit=20, transport=None, secret=None, path=None, now=None):
    """read-only. -> (list of normalised projects, why). Persists every project id seen (never re-processed blindly)."""
    now = now or time.time()
    res, why = call(env, "GET", "/projects/0.1/projects/active/", {
        "query": query, "limit": int(limit), "full_description": "true", "job_details": "true"},
        transport=transport, secret=secret, path=path, now=now)
    if res is None:
        return [], why
    if not isinstance(res.get("projects"), list):
        return [], "unexpected response shape (no project list)"
    out = [norm(p) for p in res["projects"] if isinstance(p, dict) and isinstance(p.get("id"), int)]

    def f(d):
        for p in out:
            old = d["projects"].get(str(p["id"])) or {}
            d["projects"][str(p["id"])] = dict(p, first_seen=old.get("first_seen") or now, seen=now)
    _mut(env, f, path)
    return out, ""


def norm(p):
    b, c = p.get("budget") or {}, p.get("currency") or {}
    if not isinstance(b, dict):
        b = {}
    if not isinstance(c, dict):
        c = {}
    desc = str(p.get("description") or p.get("preview_description") or "")
    return {"id": int(p["id"]), "title": str(p.get("title") or "")[:200], "status": p.get("status"),
            "frontend_status": p.get("frontend_project_status"), "type": p.get("type"),
            "budget_min": _num(b.get("minimum")), "budget_max": _num(b.get("maximum")),
            "currency": str(c.get("code") or "") or None, "seo_url": p.get("seo_url"),
            "description": desc[:4000], "scope": hashlib.sha256(desc.encode()).hexdigest()[:16],
            "bids": (p.get("bid_stats") or {}).get("bid_count") if isinstance(p.get("bid_stats"), dict) else None,
            "submitted": p.get("time_submitted")}


def terms(p):
    """what the owner approves against: if any of this changes, the approval is void"""
    return {k: p.get(k) for k in ("id", "currency", "type", "budget_min", "budget_max", "title", "scope")}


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


def fee_floor(currency, gates=None):
    """the fixed-price fee floor in this currency, or None when not verified (never converted with a guessed rate)"""
    if currency in FEE_FLOOR:
        return FEE_FLOOR[currency]
    g = gate("freelancer_fee_floors", gates)
    return _num((g or {}).get(currency)) if isinstance(g, dict) else None


def platform_fee(amount, ptype="fixed", floor=None):
    """the freelancer's fee on a bid amount, in the project's currency. -> {"fee", "floor_unknown", "verified"}"""
    a = _num(amount)
    if a is None:
        return {"fee": None, "floor_unknown": True, "verified": FEE_VERIFIED}
    fee = a * FEE_RATE
    if ptype == "fixed":
        if _num(floor) is None:
            return {"fee": round(fee, 2), "floor_unknown": True, "verified": FEE_VERIFIED}
        fee = max(fee, float(floor))
    return {"fee": round(fee, 2), "floor_unknown": False, "verified": FEE_VERIFIED}


def feasible(budget_max, currency, provider_cost, margin, bid_currency=None, ptype="fixed", floor=None, tax_rate=0.0):
    """can ANY amount inside the budget pay cost + margin after fee and tax? -> {"ok": True|False|None, "why", "total"}.
    None = unknown (budget, currency, fee floor, a number): negotiation is NOT blocked for that, but nothing is sent and
    no numeric quote is inferred."""
    bm, c, m, tx = _num(budget_max), _num(provider_cost), _num(margin), _num(tax_rate)
    if bm is None or not currency:
        return {"ok": None, "why": "budget unknown - ask, do not guess", "total": None}
    if bid_currency and bid_currency != currency:
        return {"ok": None, "why": "costs in %s, budget in %s - no guessed exchange rate" % (bid_currency, currency),
                "total": None}
    if c is None or m is None or tx is None or tx >= 1:
        return {"ok": None, "why": "cost, margin or tax is not a valid number", "total": None}
    fz = platform_fee(bm, ptype, floor)
    if fz["floor_unknown"] and ptype == "fixed":
        return {"ok": None, "why": "fee floor in %s not verified" % currency, "total": None}
    net = bm - fz["fee"] - bm * tx
    if net < c + m:
        return {"ok": False, "why": "even the max %.2f %s leaves %.2f after fee and tax < cost %.2f + margin %.2f" % (
            bm, currency, net, c, m), "total": round(c + m + fz["fee"] + bm * tx, 2)}
    return {"ok": True, "why": "", "total": round(c + m, 2)}


def money(p, amount, provider_cost, margin, floor=None, tax_rate=0.0):
    """the REAL bid: -> {"ok": bool, "why", "fee", "net"}. Never True with any unknown."""
    a, c, m, tx = _num(amount), _num(provider_cost), _num(margin), _num(tax_rate)
    lo, hi = _num(p.get("budget_min")), _num(p.get("budget_max"))
    bad = lambda w: {"ok": False, "why": w, "fee": None, "net": None}
    if a is None or a <= 0:
        return bad("the amount is not a valid positive number")
    if c is None or m is None:
        return bad("cost or margin is not a valid number")
    if tx is None or tx >= 1:
        return bad("tax rate unknown or invalid")
    if p.get("type") == "hourly" and not HOURLY_VERIFIED:
        return bad("hourly bids are not supported yet (unit / scope / price API not verified)")
    if p.get("type") != "fixed":
        return bad("unknown project type")
    if lo is None or hi is None or not p.get("currency"):
        return bad("the buyer's budget is not fully stated - ask, do not guess")
    if a < lo:
        return bad("amount %.2f below the buyer's minimum %.2f" % (a, lo))
    if a > hi:
        return bad("amount %.2f above the buyer's maximum %.2f" % (a, hi))
    fz = platform_fee(a, "fixed", floor)
    if fz["floor_unknown"] or fz["fee"] is None:
        return bad("fee floor in %s not verified" % p.get("currency"))
    net = round(a - fz["fee"] - a * tx, 2)
    if net < c + m:
        return {"ok": False, "why": "net %.2f after fee %.2f and tax < cost %.2f + margin %.2f" % (net, fz["fee"], c, m),
                "fee": fz["fee"], "net": net}
    return {"ok": True, "why": "", "fee": fz["fee"], "net": net}


def preflight(env, gates=None, now=None):
    """production facts checked by a person, recently. -> (dict, "") or (None, why). Sandbox: no plan, no money."""
    if env != "prod":
        return {"tax_rate": 0.0, "bids_left": None, "floors": {}, "t": None}, ""
    now = now or time.time()
    g = gate("freelancer_prod_preflight", gates)
    if not isinstance(g, dict):
        return None, "no production preflight (fee floor, bids left, eligibility, balance, tax) recorded"
    if str(g.get("by") or "").strip().lower() in NOT_PEOPLE:
        return None, "the preflight must be checked by a person"
    t = _num(g.get("t"))
    if t is None or now - t > PREFLIGHT_TTL:
        return None, "the production preflight is older than %d days" % (PREFLIGHT_TTL // 86400)
    if g.get("account_eligible") is not True or not str(g.get("eligibility_evidence") or "").strip():
        return None, "account eligibility not confirmed"
    bl, bal, need, tx = _num(g.get("bids_left")), _num(g.get("balance")), _num(g.get("balance_needed")), _num(
        g.get("tax_rate"))
    if bl is None or bal is None or need is None or tx is None or tx >= 1:
        return None, "bids left, balance or tax rate missing in the preflight"
    if bal < need:
        return None, "available balance %.2f below the %.2f some projects require (no deposit without authority)" % (
            bal, need)
    floors = g.get("fee_floors") if isinstance(g.get("fee_floors"), dict) else {}
    return {"tax_rate": tx, "bids_left": int(bl), "floors": floors, "t": t}, ""


# ------------------------------------------------------------------ drafts -> human approval -> place
def _bid_digest(x):
    return _digest({k: x.get(k) for k in ("env", "project", "amount", "currency", "period", "type", "text", "terms",
                                          "account")})


def draft(env, p, text, amount, period_days, provider_cost=0.0, margin=0.0, by="kino", path=None, now=None,
          secret=None, gates=None):
    """-> (draft id, "") or (None, why). Never sends anything."""
    now = now or time.time()
    if not str(text or "").strip():
        return None, "empty proposal"
    per = _num(period_days)
    if per is None or per < 1 or per != int(per):
        return None, "the delivery period must be a whole number of days"
    ok, why = eligible(p, load(env, path))
    if not ok:
        return None, why
    pf, why = preflight(env, gates, now)
    if pf is None:
        return None, why
    floor = fee_floor(p.get("currency"), gates) if p.get("currency") not in pf["floors"] else _num(
        pf["floors"][p.get("currency")])
    mo = money(p, amount, provider_cost, margin, floor, pf["tax_rate"])
    if not mo["ok"]:
        return None, "not feasible: " + mo["why"]
    tok, why = token(env, secret, now, path)
    if not tok:
        return None, "auth: " + why
    did = "fd-%s-%d" % (env, p["id"])
    rec = {"id": did, "env": env, "project": p["id"], "title": p.get("title"), "text": str(text)[:5000],
           "amount": float(amount), "currency": p["currency"], "period": int(per), "type": p.get("type"),
           "terms": terms(p), "account": _fp(tok), "fee": mo["fee"], "net": mo["net"],
           "provider_cost": float(provider_cost), "margin": float(margin), "state": "awaiting_approval", "by": by,
           "t": now}
    rec["digest"] = _bid_digest(rec)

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


def approve(env, did, by, evidence, digest, verify=None, path=None, now=None):
    """a PERSON approves the EXACT draft (its digest) through verify(by, evidence, did, digest) -> True, a check wired to
    the owner's own channel. No verifier is wired yet, so nothing can be approved. The approval expires."""
    now = now or time.time()
    if str(by or "").strip().lower() in NOT_PEOPLE:
        return "a draft is approved by a person (the owner), never automatically"
    if not str(evidence or "").strip():
        return "approval needs evidence (where / when the owner said yes)"
    if verify is None:
        return "no owner approval path is wired yet - nothing can be approved"
    try:
        if verify(by, evidence, did, digest) is not True:
            return "the owner's approval could not be verified"
    except Exception as e:
        return "approval check failed: %s" % str(e)[:80]

    def f(d):
        x = d["drafts"].get(did)
        if not x:
            return "no draft %s" % did
        if x["state"] != "awaiting_approval":
            return "draft is %s" % x["state"]
        if digest != x.get("digest") or _bid_digest(x) != x.get("digest"):
            return "the approval names another version of this bid"
        x.update(state="approved", approved={"by": str(by)[:60], "evidence": str(evidence)[:300], "t": now,
                                             "digest": digest, "until": now + APPROVAL_TTL})
        return ""
    return _mut(env, f, path)


def _self_id(env, transport, secret, path, now, expect=None):
    """our own user id, cached per token fingerprint (a new token = a new check of who we are)"""
    tok, why = token(env, secret, now, path)
    if not tok:
        return None, why
    fp = _fp(tok)
    if expect is not None and fp != expect:
        return None, "the token changed during this sequence - stopped"
    cached = (load(env, path)["auth"].get("self_ids") or {}).get(fp)
    if isinstance(cached, int):
        return cached, ""
    res, why = call(env, "GET", "/users/0.1/self/", transport=transport, secret=secret, path=path, now=now, fp=fp)
    if res is None or not isinstance(res.get("id"), int) or isinstance(res.get("id"), bool) or res["id"] <= 0:
        return None, why or "no user id"
    _mut(env, lambda dd: dd["auth"].setdefault("self_ids", {}).update({fp: res["id"]}), path)
    return res["id"], ""


BIDS_PAGE, BIDS_MAX_PAGES = 50, 10


def _is_id(v):
    return isinstance(v, int) and not isinstance(v, bool) and v > 0


def our_bids(env, pid, me, transport=None, secret=None, path=None, now=None, fp=None, bid_ids=None):
    """-> (list of OUR bids on this project, "") or (None, why) - the platform's own record, read to the end.
    Paginated with explicit limit/offset, bounded; any malformed entry, a bad page or an unfinished read -> None (an
    unreadable answer never means 'no earlier bid')."""
    q = {"projects[]": [int(pid)], "bidders[]": [int(me)], "limit": BIDS_PAGE}
    if bid_ids:
        q["bids[]"] = [int(b) for b in bid_ids]
    out = []
    for page in range(BIDS_MAX_PAGES):
        res, why = call(env, "GET", "/projects/0.1/bids/", dict(q, offset=page * BIDS_PAGE), transport=transport,
                        secret=secret, path=path, now=now, fp=fp)
        if res is None:
            return None, why
        bl = res.get("bids")
        if not isinstance(bl, list) or len(bl) > BIDS_PAGE:
            return None, "unexpected response shape (bid list)"
        for b in bl:
            if not (isinstance(b, dict) and _is_id(b.get("id")) and _is_id(b.get("project_id"))
                    and _is_id(b.get("bidder_id"))):
                return None, "a malformed bid in the platform's answer - not trusted"
            if b["project_id"] == int(pid) and b["bidder_id"] == int(me):
                out.append(b)
        if len(bl) < BIDS_PAGE:
            return out, ""
    return None, "the bid list did not end within %d pages - not trusted" % BIDS_MAX_PAGES


def _matches(b, x, me, since):
    """the platform's bid is exactly the approved one"""
    ts = _num(b.get("time_submitted"))
    return (_is_id(b.get("id")) and b.get("project_id") == int(x["project"]) and b.get("bidder_id") == me
            and _num(b.get("amount")) == x["amount"] and b.get("period") == x["period"]
            and b.get("description") == x["text"] and b.get("retracted") is False
            and ts is not None and ts >= since - 300)


def _autobid_ok(env, x, gates, verify_exception):
    ex = gate("freelancer_autobid_exception_%s" % env, gates)
    if not (isinstance(ex, dict) and ex.get("scope") == env and ex.get("kind") == "autobid"
            and str(ex.get("evidence") or "").strip() and str(ex.get("document") or "").strip()
            and str(ex.get("verified_by") or "").strip().lower() not in NOT_PEOPLE):
        return False
    try:
        return verify_exception is not None and verify_exception(ex, x) is True
    except Exception:
        return False


def place(env, did, transport=None, secret=None, path=None, gates=None, now=None, fresh=None, verify_exception=None):
    """send ONE approved draft as a bid. -> "" or why refused. fresh(project_id) -> normalised project re-read just before
    sending; default: a read through the API."""
    now = now or time.time()
    if gate("freelancer_bids_%s" % env, gates) is not True:
        return "bids are switched off for %s (gate freelancer_bids_%s)" % (env, env)
    if env == "prod" and not FEE_VERIFIED:
        return "the platform fee is not verified yet - no production bid"
    pf, why = preflight(env, gates, now)
    if pf is None:
        return "preflight: " + why
    d = load(env, path)
    x = d["drafts"].get(did)
    if not x:
        return "no draft %s" % did
    if str(x["project"]) in d["bids"]:
        return "already bid on this project"
    auto = False
    if x["state"] != "approved":
        if x["state"] != "awaiting_approval" or not _autobid_ok(env, x, gates, verify_exception):
            return "not approved by a person, and no verified written platform exception for automatic bids"
        auto = True
    tok, why = token(env, secret, now, path)
    if not tok:
        return "auth: " + why
    if _fp(tok) != x.get("account"):
        return "the account (token) changed since this bid was drafted - draft and approve it again"
    if fresh is None:
        def fresh(pid):
            res, _w = call(env, "GET", "/projects/0.1/projects/%d/" % pid, {"full_description": "true"},
                           transport=transport, secret=secret, path=path, now=now, fp=x.get("account"))
            return norm(res) if res and isinstance(res.get("id"), int) else None
    p = fresh(x["project"])
    if not p:
        return "the project could not be re-read"
    ok, why = eligible(p)
    if ok and terms(p) != x.get("terms"):
        ok, why = False, "the project's terms changed since approval"
    floor = fee_floor(p.get("currency"), gates) if p.get("currency") not in pf["floors"] else _num(
        pf["floors"][p.get("currency")])
    mo = money(p, x["amount"], x["provider_cost"], x["margin"], floor, pf["tax_rate"]) if ok else None
    if ok and not mo["ok"]:
        ok, why = False, mo["why"]
    if not ok:
        _mut(env, lambda dd: dd["drafts"][did].update(state="expired", why=why), path)
        return "no longer eligible: " + why
    fp = x.get("account")
    me, why = _self_id(env, transport, secret, path, now, expect=fp)
    if not me:
        return "auth: " + why
    have, why = our_bids(env, x["project"], me, transport, secret, path, now, fp=fp)
    if have is None:
        return "could not check our existing bids: " + why
    if have:
        _mut(env, lambda dd: dd["bids"].setdefault(str(x["project"]), {
            "draft": did, "state": "sent", "bid_id": have[0]["id"], "t": now, "found": "already on the platform"}), path)
        return "already bid on this project (found on the platform)"

    def claim(dd):                                    # every rule again, atomically, in the same lock
        y = dd["drafts"].get(did) or {}
        if str(y.get("project")) in dd["bids"]:
            return "already bid on this project"
        if _bid_digest(y) != y.get("digest") or y.get("digest") != x.get("digest"):
            return "the draft changed - approve it again"
        if not auto:
            ap = y.get("approved") or {}
            if y.get("state") != "approved" or ap.get("digest") != y.get("digest"):
                return "not approved for this exact bid"
            if now > float(ap.get("until") or 0):
                y["state"] = "awaiting_approval"
                return "the approval expired - approve it again"
        day = sum(1 for b in dd["bids"].values() if b.get("state") != "rejected" and now - float(b.get("t") or 0) < 86400)
        if day >= BID_QUOTA_DAY:
            return "daily bid quota reached (%d)" % BID_QUOTA_DAY
        if pf["bids_left"] is not None:
            since = float(pf["t"] or 0)                # bids_left was counted by a person at this time
            used = sum(1 for b in dd["bids"].values() if b.get("state") != "rejected" and float(b.get("t") or 0) >= since)
            if pf["bids_left"] - used <= 0:
                return "no bids left on the plan"
        dd["bids"][str(y["project"])] = {"draft": did, "state": "sending", "t": now, "digest": y["digest"]}
        return ""
    w = _mut(env, claim, path)
    if w:
        return w
    meta = {}
    res, why = call(env, "POST", "/projects/0.1/bids/", body={
        "project_id": int(x["project"]), "bidder_id": me, "amount": x["amount"], "period": x["period"],
        "milestone_percentage": 100, "description": x["text"]}, transport=transport, secret=secret, path=path, now=now,
        meta=meta, fp=fp)
    bid_id = None
    if res is not None:
        rid = res.get("id")
        meta["uncertain"] = True                      # a receipt is proof only once the platform shows that exact bid
        if _is_id(rid):
            got, _w = our_bids(env, x["project"], me, transport, secret, path, now, fp=fp, bid_ids=[rid])
            if got and any(b["id"] == rid and _matches(b, x, me, now) for b in got):
                bid_id = rid
    receipt_bad = res is not None and _is_id(res.get("id")) and bid_id is None
    if bid_id is None and meta.get("uncertain") and not receipt_bad:   # a receipt naming another bid = a person looks
        found, _w = our_bids(env, x["project"], me, transport, secret, path, now, fp=fp)
        m = [b for b in (found or []) if _matches(b, x, me, now)]
        if len(m) == 1:
            bid_id = m[0]["id"]

    def done(dd):
        b = dd["bids"][str(x["project"])]
        if bid_id is not None:
            b.update(state="sent", bid_id=bid_id)
            dd["drafts"][did]["state"] = "sent"
        elif meta.get("uncertain"):
            b.update(state="uncertain", why=why or "no bid id")   # never retried blindly: it may have landed
        else:
            b.update(state="rejected", why=why)       # a definite refusal from the platform: nothing landed
            dd["drafts"][did]["state"] = "rejected"
    _mut(env, done, path)
    st = "sent %s" % bid_id if bid_id is not None else ("UNCERTAIN " if meta.get("uncertain") else "REFUSED ") + str(why)
    _log("BID %s project %s -> %s" % (env, x["project"], st))
    if bid_id is not None:
        return ""
    return ("uncertain - not confirmed on the platform, kept blocked: " if meta.get("uncertain") else "refused: ") + str(why)


def status(env, path=None, gates=None):
    d = load(env, path)
    return {"env": env, "projects_seen": len(d["projects"]), "drafts": {s: sum(1 for x in d["drafts"].values()
            if x["state"] == s) for s in ("awaiting_approval", "approved", "sent", "expired", "rejected")},
            "bids": {s: sum(1 for b in d["bids"].values() if b.get("state") == s)
                     for s in ("sending", "sent", "uncertain", "rejected")},
            "bids_enabled": gate("freelancer_bids_%s" % env, gates) is True,
            "auth_invalid": bool(d["auth"].get("invalid")), "fee_verified": FEE_VERIFIED,
            "prod_preflight": preflight("prod", gates)[1] or "ok"}
