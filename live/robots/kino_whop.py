"""kino_whop.py (2026-11-29, owner: "KINO - Whop Payment Integration" - Whop = Kino's primary CARD provider, NOWPayments stays the
crypto alternative; sandbox first; commercial operations OFF until the owner explicitly approves production).

TRUSTED + PROTECTED (kino_evolve.PROTECTED): Kino's lab can never change this file. Kino can ASK for a checkout for a mission
whose price was agreed; he never sets a price here, never refunds, never withdraws or transfers - and the API key the owner
creates has none of those permissions either.

Flow
  checkout(mission_id, ...)  the price comes from the MISSION (kino_missions), in its currency (EUR by default; USD and others
                             when the customer needs it) -> a one-time, single-purchase, private Whop checkout (POST
                             /checkout_configurations, variant billing_type one_time, stock 1, hidden) tagged with metadata
                             {kino_mission, kino_ref, kino_env}. One open checkout per mission and provider; none at all once
                             the mission is paid (by Whop OR NOWPayments - kino_pay invoices are checked too).
  webhook (/whop_webhook)    Standard Webhooks signature (webhook-id / -timestamp / -signature, HMAC-SHA256 over
                             "id.timestamp.body", 5 min skew) checked, the RAW event written to a durable inbox, 2xx at once.
  process_inbox()            each event once (by webhook-id); a payment is never trusted from the webhook alone: the payment
                             is RE-READ from Whop (GET /payments/{id}) and must match mission + amount + currency + env.
  reconcile()                every 30 min: open checkouts are looked up on Whop - a payment missed while the app was down is
                             found and credited the same way.
  ledger                     per environment, separate files: sandbox never touches real money records (kino_wallet,
                             kino_earnings). A real payment records gross, currency, USD rate, tax, Whop fees (GET
                             /payments/{id}/fees), refunds and the NET; the owner/Kino share (kino_wallet) applies to the net.
                             A refund or a lost dispute reverses its part of the net (a negative income line).
  production                 refused unless whop.json has "production_enabled": true (the owner's explicit go).

Credentials: C:\\ProgramData\\kino_secret\\whop.json (never git, never Kino's reach):
  {"env": "sandbox", "production_enabled": false,
   "sandbox":    {"api_key": "...", "webhook_secret": "ws_...", "account_id": "biz_..."},
   "production": {"api_key": "...", "webhook_secret": "ws_...", "account_id": "biz_..."}}
"""
import base64, hashlib, hmac, json, os, threading, time, urllib.error, urllib.parse, urllib.request, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
SECRET = r"C:\ProgramData\kino_secret\whop.json"
API_VERSION = "2026-11-25"                     # pinned (owner: "current API with a pinned API version")
BASE = {"sandbox": "https://sandbox-api.whop.com/api/v1", "production": "https://api.whop.com/api/v1"}
INBOX = os.path.join(HERE, "whop_inbox.jsonl")
LOG = os.path.join(HERE, "kino_whop.log")
DEFAULT_CCY = "eur"
_LK = __import__("kino_state").xlock("kino_whop")


def _log(t):
    try:
        open(LOG, "a", encoding="utf-8").write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), t))
    except Exception:
        pass


def cfg():
    try:
        return json.load(open(SECRET, encoding="utf-8"))
    except Exception:
        return {}


def env():
    """the environment in use; production only when the owner switched it on"""
    c = cfg()
    e = c.get("env") or "sandbox"
    if e == "production" and not c.get("production_enabled"):
        return None
    return e if e in BASE else None


def _creds(e):
    return (cfg().get(e) or {})


def _store(e):
    return os.path.join(HERE, "kino_payments_%s.json" % e)       # sandbox and production never share a file


def _load(e):
    try:
        return json.load(open(_store(e), encoding="utf-8"))
    except Exception:
        return {"checkouts": [], "payments": [], "events": [], "ledger": []}


def _save(e, d):
    tmp = _store(e) + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, _store(e))


# ------------------------------------------------------------------ the API (stdlib only)
def _api(e, method, path, body=None, params=None, timeout=30):
    c = _creds(e)
    if not c.get("api_key"):
        raise RuntimeError("no Whop %s API key in %s" % (e, SECRET))
    url = BASE[e] + path + (("?" + urllib.parse.urlencode(params)) if params else "")
    data = json.dumps(body).encode("utf-8") if body is not None else None
    rq = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": "Bearer " + c["api_key"], "Api-Version-Date": API_VERSION,
        "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "kinoverse-server/1"})
    try:
        return json.loads(urllib.request.urlopen(rq, timeout=timeout).read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as ex:
        msg = ex.read().decode("utf-8", "replace")[:400]
        _log("API %s %s -> HTTP %s %s" % (method, path, ex.code, msg))
        raise RuntimeError("Whop HTTP %s: %s" % (ex.code, msg))


def permissions():
    """the permission catalog the key can see (to verify the minimum set) - GET /api_keys/permissions"""
    return _api(env() or "sandbox", "GET", "/api_keys/permissions")


# ------------------------------------------------------------------ one mission, one payment (both providers)
def _mission(mid):
    import kino_missions as KM
    return KM.get(mid)


def mission_paid(mid):
    """paid already, by Whop or by NOWPayments? -> provider name or None"""
    for e in BASE:
        if any(p.get("mission") == mid and p.get("status") == "paid" for p in _load(e)["payments"]):
            return "whop-" + e
    try:
        import kino_pay as KP
        for x in KP._load().get("invoices") or []:
            if (str(x.get("mission") or "") == mid or str(x.get("ref") or "") == mid) and x.get("status") == "paid":
                return "nowpayments"
    except Exception:
        pass
    return None


def _over_cap(amt, ccy):
    """the owner's limit on one checkout (whop.json max_amount_eur, default 2000; other currencies get 1.5x room for rates)"""
    m = float(cfg().get("max_amount_eur") or 2000)
    return amt > (m if ccy == "eur" else m * 1.5)


_CKLK = __import__("kino_state").xlock("kino_whop_checkout")   # 2026-12-09 (owner point 5): check + create as ONE step


def _words(t, n):
    """t cut to at most n characters at a word end (never inside a word); '' if not even one word fits"""
    t = " ".join(str(t or "").split())
    if len(t) <= n:
        return t
    cut = t[:n + 1]
    cut = cut.rsplit(" ", 1)[0] if " " in cut else ""
    return cut.rstrip(" ,;:-(/'’")


def _title(t, n=30, ref=""):
    """2026-12-10 (customer test 2): Whop refuses a variant title over 30 characters ("Title is too long"). Customer test 3: the
    title looked cut. Now: whole words only, no ellipsis, plus a short reference "#ab12cd" so the buyer can match it to his
    chat card; the FULL text goes in the variant description (_desc, customer-visible). Nothing fits -> "Kinoverse #ref"."""
    tag = (" #" + str(ref).split(":")[-1][:6]) if ref else ""     # 12-18: "deal:d12" gave the useless tag "#deal:d"
    t = " ".join(str(t or "").split())
    if len(t) + len(tag) <= n and t:
        return t + tag
    w = _words(t, n - len(tag))
    if len(w) >= 8:                                # a real fragment of the job, not one lonely word
        return w + tag
    return ("Kinoverse" + tag)[:n]


def _desc(t, n=500):
    """the customer-visible variant description: the whole job text (sandbox checked 12-10: 1000 chars accepted; 500 kept).
    A card text that was already cut upstream at a fixed length (120 / 160) is brought back to its last whole word."""
    t = " ".join(str(t or "").split())
    if not t:
        return ""
    if len(t) in (80, 120, 160) or len(t) > n:     # the chat's [:120] / [:160] cuts can stop inside a word
        w = _words(t, min(n, len(t) - 1))
        return (w + "…") if w else t[:n]
    return t


def checkout(mid, amount=None, currency=None, title=None, redirect_url=None, admin=False):
    with _CKLK:                                # two calls at once -> one checkout, the second reuses it
        return _checkout(mid, amount, currency, title, redirect_url, admin)


def _checkout(mid, amount=None, currency=None, title=None, redirect_url=None, admin=False):
    """a private, single-purchase checkout for this mission's agreed price -> {"ok", "url", "id"} or {"ok": False, "err"}.
    The price comes from the mission (its 'eur' field) unless the owner's side passes the agreed amount explicitly."""
    e = env()
    if not e:
        return {"ok": False, "err": "Whop is not enabled (no environment, or production not approved by the owner)"}
    m = _mission(mid)
    if not m:
        return {"ok": False, "err": "unknown mission"}
    if not allowed(m.get("uid"), admin):
        _log("CHECKOUT REFUSED %s %s: card payments not open for this account" % (e, mid))
        return {"ok": False, "err": "card payments are not open for this account yet (owner's pilot)"}
    if mission_paid(mid):
        return {"ok": False, "err": "this mission is already paid (%s) - no second payment" % mission_paid(mid)}
    ccy = (currency or m.get("currency") or DEFAULT_CCY).lower()
    amt = float(amount if amount is not None else (m.get("eur") or 0))
    if amt <= 0:
        return {"ok": False, "err": "the mission has no agreed price"}
    if _over_cap(amt, ccy):
        return {"ok": False, "err": "above the owner's limit for one payment - Matsy has to approve this price"}
    with _LK:
        d = _load(e)
        open_ = next((x for x in d["checkouts"] if x["mission"] == mid and x["status"] == "open"
                      and x["currency"] == ccy and abs(float(x["amount"]) - amt) < 0.005), None)
        if open_:
            return {"ok": True, "url": open_["url"], "id": open_["id"], "reused": True}
    ref = uuid.uuid4().hex[:12]
    _txt = title or m.get("title") or m.get("what") or "Kinoverse mission"
    body = {"account_id": _creds(e).get("account_id"), "mode": "payment",
            "variant": {"title": _title(_txt, ref=mid), "description": _desc(_txt),
                        "billing_type": "one_time", "initial_price": round(amt, 2), "currency": ccy,
                        "stock": 1, "unlimited_stock": False, "visibility": "hidden",
                        "adaptive_pricing_enabled": False,   # 12-10: on by default -> a US visitor saw 9.88 USD for 9.00 EUR
                        "override_tax_type": "inclusive"},      # owner 12-08: the agreed price is what the customer pays, tax inside
            "metadata": {"kino_mission": str(mid), "kino_ref": ref, "kino_env": e}}
    if redirect_url:
        body["redirect_url"] = redirect_url
    r = _api(e, "POST", "/checkout_configurations", body)
    url, cid = r.get("purchase_url"), r.get("id")
    if not url or not cid:
        return {"ok": False, "err": "Whop returned no checkout link"}
    with _LK:
        d = _load(e)
        d["checkouts"].append({"id": cid, "ref": ref, "mission": mid, "amount": round(amt, 2), "currency": ccy, "url": url,
                               "status": "open", "t": time.time()})
        _save(e, d)
    _log("CHECKOUT %s %s %.2f %s -> %s" % (e, mid, amt, ccy, cid))
    return {"ok": True, "url": url, "id": cid}


TEST_UIDS = ("pekos",)                         # the owner's own test account(s) may see sandbox checkouts
ON_PAID = None                                 # set by the app: (rec, env) -> the chat's pay card shows it


OWNER_UIDS = ("kino", "std")                   # the owner's own two pages


TEST_PREFIX = ("kctest", "probe")


def is_test_account(uid, user=None):
    """2026-12-10 (customer test: real PayPal / crypto were offered to kctest accounts). ONE rule for every payment surface: a
    test account = uid starting kctest/probe, OR an account record flagged test ("test" / "test_account" true), OR a uid
    listed in whop.json "test_uids". A test account sees the SANDBOX card only - no PayPal, no crypto, no "I've paid"."""
    u = str(uid or "")
    if not u:
        return False
    if u.startswith(TEST_PREFIX):
        return True
    try:                                  # 2026-12-22 (audit): the one test rule too (lab_, evolve_probe, flagged accounts)
        if __import__("kino_state").is_test_uid(u):
            return True
    except Exception:
        pass
    if isinstance(user, dict) and (user.get("test") is True or user.get("test_account") is True):
        return True
    try:
        return u in [str(x) for x in (cfg().get("test_uids") or [])]
    except Exception:
        return False


def env_for(uid, user=None):
    """2026-12-10 (owner's end-to-end customer test: "a safe test payment mechanism without spending real money"): a test
    account never meets real money - its card checkouts go to the sandbox even while production is on. Everyone else: env()."""
    if is_test_account(uid, user):
        # 2026-12-10 (review): never fall back to production - no sandbox keys = no card for a test account at all
        return "sandbox" if (_creds("sandbox").get("api_key") and cfg().get("env")) else ""
    return env()


def allowed(uid, admin=False):
    """THE server-side rule: may a checkout be created for / shown to this account?  (owner 2026-12-08: "verify that the
    owner-only pilot is enforced server-side across all checkout creation pathways, not merely through visibility of the
    payment button ... validate the complete production payment lifecycle before opening card payments to customers")
      production : the owner's own accounts ONLY - until the owner opens it to members with "production_open": true in
                   whop.json. Closed is the default: a missing or mistyped flag never opens real card payments.
      sandbox    : the owner's and the test accounts (no real money).
    Both checkout() and checkout_ref() ask this before they talk to Whop, so no caller can create a checkout around it."""
    u = str(uid or "")
    e = env_for(u)
    if not e or not _creds(e).get("api_key"):
        return False
    mine = bool(admin) or u in OWNER_UIDS or u in TEST_UIDS
    if e == "production":
        return mine or cfg().get("production_open") is True
    return mine or is_test_account(u)


def offer_to(uid, admin=False):
    """may this person see the card button? the same rule as creating a checkout (allowed)"""
    return allowed(uid, admin)


def checkout_ref(ref, amount, currency=DEFAULT_CCY, title="Kinoverse", redirect_url=None, local=None, uid=None, admin=False):
    """one lock across "is there an open checkout?" and its creation at Whop: two calls at once (two processes, two
    threads) get the SAME link, never two checkouts for one deal"""
    with _CKLK:
        return _checkout_ref(ref, amount, currency, title, redirect_url, local, uid, admin)


def _checkout_ref(ref, amount, currency=DEFAULT_CCY, title="Kinoverse", redirect_url=None, local=None, uid=None, admin=False):
    """a chat pay card (its ref and its server-stored price) -> a single-purchase checkout. Same rules as checkout():
    nothing if already paid by Whop or NOWPayments; one open checkout reused"""
    e = env_for(uid or (local or {}).get("uid"))
    # 12-18 (mail test): a payer whose email is a sandbox address (the catalogue/mail tests) never meets real money -
    # same rule as a test account: sandbox keys or no card at all
    _sbx = bool((local or {}).get("sandbox_payer"))
    if _sbx:
        e = "sandbox" if (_creds("sandbox").get("api_key") and cfg().get("env")) else ""
    if not e:
        return {"ok": False, "err": "Whop is not enabled"}
    ref = str(ref)
    if not _sbx and not allowed(uid or (local or {}).get("uid"), admin):
        _log("CHECKOUT REFUSED %s card %s: card payments not open for this account" % (e, ref))
        return {"ok": False, "err": "card payments are not open for this account yet (owner's pilot)"}
    if mission_paid(ref):
        return {"ok": False, "err": "already paid (%s)" % mission_paid(ref)}
    amt, ccy = round(float(amount or 0), 2), str(currency or DEFAULT_CCY).lower()
    if amt <= 0:
        return {"ok": False, "err": "no price"}
    if _over_cap(amt, ccy):
        return {"ok": False, "err": "above the owner's limit for one payment"}
    with _LK:
        d = _load(e)
        o = next((x for x in d["checkouts"] if x["mission"] == ref and x["status"] == "open" and x["currency"] == ccy
                  and abs(float(x["amount"]) - amt) < 0.005), None)
        if o:
            return {"ok": True, "url": o["url"], "id": o["id"], "reused": True}
    kref = uuid.uuid4().hex[:12]
    body = {"account_id": _creds(e).get("account_id"), "mode": "payment",
            "variant": {"title": _title(title, ref=ref), "description": _desc(title),
                        "billing_type": "one_time", "initial_price": amt, "currency": ccy,
                        "stock": 1, "unlimited_stock": False, "visibility": "hidden",
                        # 12-10 (customer test): Whop's adaptive pricing (ON by default, checked on ch_86CbBjqq1V5K6mW) showed a
                        # US-IP visitor 9.88 USD (local currency + Whop's conversion fee) for a 9.00 EUR card. Off = the buyer
                        # sees and pays exactly the card's euros, tax inside; only his own bank may convert.
                        "adaptive_pricing_enabled": False,
                        "override_tax_type": "inclusive"},      # owner 12-08: the agreed price is what the customer pays, tax inside
            "metadata": {"kino_mission": ref, "kino_ref": kref, "kino_env": e}}
    if redirect_url:
        body["redirect_url"] = redirect_url
    r = _api(e, "POST", "/checkout_configurations", body)
    if not r.get("purchase_url") or not r.get("id"):
        return {"ok": False, "err": "Whop returned no checkout link"}
    with _LK:
        d = _load(e)
        d["checkouts"].append({"id": r["id"], "ref": kref, "mission": ref, "amount": amt, "currency": ccy,
                               "url": r["purchase_url"], "status": "open", "t": time.time(),
                               "local": dict(local or {})})       # chat / person / what - kept here only, never sent to Whop
        _save(e, d)
    _log("CHECKOUT %s card %s %.2f %s -> %s" % (e, ref, amt, ccy, r["id"]))
    return {"ok": True, "url": r["purchase_url"], "id": r["id"]}


# ------------------------------------------------------------------ webhooks: verify, keep, then process
def _key_candidates(secret):
    """Whop's ws_ secret: the docs say the helper 'derives the key' and not to strip or base64 it - both readings are tried,
    each is the secret itself, so a forger still needs the secret"""
    s = str(secret or "")
    out = [s.encode("utf-8")]
    if "_" in s:
        try:
            out.append(base64.b64decode(s.split("_", 1)[1] + "=="))
        except Exception:
            pass
    return out


def verify(headers, raw, secret, now=None, tolerance=300):
    """Standard Webhooks -> True/False"""
    h = {str(k).lower(): v for k, v in (headers or {}).items()}
    wid, ts, sig = h.get("webhook-id"), h.get("webhook-timestamp"), h.get("webhook-signature")
    if not (wid and ts and sig and secret):
        return False
    try:
        if abs((now or time.time()) - int(ts)) > tolerance:
            return False
    except Exception:
        return False
    signed = ("%s.%s." % (wid, ts)).encode("utf-8") + (raw if isinstance(raw, bytes) else str(raw).encode("utf-8"))
    given = [p.split(",", 1)[1] for p in str(sig).split() if p.startswith("v1,")]
    for k in _key_candidates(secret):
        mine = base64.b64encode(hmac.new(k, signed, hashlib.sha256).digest()).decode()
        if any(hmac.compare_digest(mine, g) for g in given):
            return True
    return False


def receive(headers, raw):
    """the app's /whop_webhook: verify against the sandbox and production secrets, keep the raw event durably, answer fast.
    -> (http_code, text)"""
    for e in BASE:
        sec = _creds(e).get("webhook_secret")
        if sec and verify(headers, raw, sec):
            h = {str(k).lower(): v for k, v in (headers or {}).items()}
            with _LK:
                open(INBOX, "a", encoding="utf-8").write(json.dumps({"env": e, "id": h.get("webhook-id"), "t": time.time(),
                                                                     "raw": raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw}) + "\n")
            threading.Thread(target=process_inbox, daemon=True).start()
            return 200, "ok"
    _log("WEBHOOK refused: bad or missing signature")
    return 401, "bad signature"


_INBOX_RUN, _AGAIN = threading.Lock(), [False]


def process_inbox():
    """one pass at a time (12-10: the webhook thread and the 30-min timer could overlap and start a paid job twice)"""
    _AGAIN[0] = True                                  # a caller that finds a pass running leaves it a note to read once more
    if not _INBOX_RUN.acquire(blocking=False):
        return 0
    try:
        n = 0
        while _AGAIN[0]:
            _AGAIN[0] = False
            n += _process_inbox()
        return n
    finally:
        _INBOX_RUN.release()


def _process_inbox():
    """every kept event once (webhook-id); payments re-read from Whop before anything is credited"""
    if not os.path.exists(INBOX):
        return 0
    n = 0
    with _LK:
        lines = open(INBOX, encoding="utf-8").read().splitlines()
    for ln in lines:
        try:
            ev = json.loads(ln)
        except Exception:
            continue
        e = ev["env"]
        d = _load(e)
        if ev["id"] in (d.get("events") or []):
            continue
        try:
            body = json.loads(ev["raw"])
            _handle(e, body)
            with _LK:
                d = _load(e)
                d.setdefault("events", []).append(ev["id"])
                d["events"] = d["events"][-5000:]
                _save(e, d)
            n += 1
        except Exception as ex:
            _log("EVENT %s %s failed, kept for the next pass: %s" % (e, ev.get("id"), ex))
    return n


def _handle(e, body):
    typ = str(body.get("type") or "")
    data = body.get("data") or {}
    if typ.startswith("payment."):
        settle(e, str(data.get("id") or ""), hint=typ)
    elif typ.startswith("refund.") or typ.startswith("dispute."):
        pid = str(data.get("payment_id") or (data.get("payment") or {}).get("id") or "")
        if pid:
            settle(e, pid, hint=typ)
    else:
        _log("EVENT %s ignored type %s" % (e, typ))


# ------------------------------------------------------------------ settle a payment (the only place money is recorded)
def _money(x):
    try:
        return float((x or {}).get("amount") or 0)
    except Exception:
        return 0.0


def settle(e, pid, hint=""):
    """re-read the payment from Whop, match it to its checkout and mission, record it once; refunds / disputes reverse"""
    if not pid:
        return None
    p = _api(e, "GET", "/payments/%s" % pid)
    meta = p.get("metadata") or {}
    mid, ref = str(meta.get("kino_mission") or ""), str(meta.get("kino_ref") or "")
    if str(meta.get("kino_env") or e) != e:
        _log("SETTLE %s %s: environment mismatch (%s) - ignored" % (e, pid, meta.get("kino_env")))
        return None
    with _LK:
        d = _load(e)
        ck = next((c for c in d["checkouts"] if c["ref"] == ref or c["id"] == p.get("checkout_configuration_id")), None)
    if not ck or ck["mission"] != mid:
        _log("SETTLE %s %s: no matching checkout for mission %s - ignored" % (e, pid, mid))
        return None
    total, ccy = _money(p.get("total")), str((p.get("total") or {}).get("currency") or p.get("currency") or "").lower()
    status, sub = str(p.get("status") or ""), str(p.get("substatus") or "")
    rec = {"id": pid, "mission": mid, "checkout": ck["id"], "status": "paid" if status == "paid" else status, "substatus": sub,
           "gross": total, "currency": ccy, "usd_total": _money(p.get("usd_total")), "tax": _money(p.get("tax_amount")),
           "refunded": _money(p.get("refunded_amount")), "after_fees": _money(p.get("amount_after_fees")), "t": time.time()}
    if status == "paid" and (ccy != ck["currency"] or abs(total - float(ck["amount"])) > 0.01):
        # tax added on top is reported in tax_amount; the agreed price must still be what was charged before tax
        if abs((total - rec["tax"]) - float(ck["amount"])) > 0.01 or ccy != ck["currency"]:
            _log("SETTLE %s %s: amount/currency mismatch (%s %s vs agreed %s %s) - NOT credited" % (
                e, pid, total, ccy, ck["amount"], ck["currency"]))
            rec["status"] = "mismatch"
    try:
        fees = _api(e, "GET", "/payments/%s/fees" % pid).get("data") or []
        lines = [{"type": f.get("type"), "origin": f.get("origin"), "label": f.get("label"),
                  "amount": _money(f.get("settlement_amount") or f.get("amount"))} for f in fees]
        istax = lambda f: "tax_remittance" in str(f.get("origin") or "")      # Whop lists the collected sales tax as a "fee" line
        rec["fees"] = round(sum(f["amount"] for f in lines if not istax(f)), 2)
        rec["tax_remitted"] = round(sum(f["amount"] for f in lines if istax(f)), 2)
        rec["fee_lines"] = lines
    except Exception:
        rec["fees"] = None
    net = rec["after_fees"] or max(0.0, rec["gross"] - rec["tax"] - (rec["fees"] or 0))
    rec["net"] = round(net - rec["refunded"], 2)
    rec["fx_usd_per_unit"] = round(rec["usd_total"] / rec["gross"], 6) if rec["gross"] and rec["usd_total"] else None
    with _LK:
        d = _load(e)
        old = next((x for x in d["payments"] if x["id"] == pid), None)
        if old:
            old.update({k: v for k, v in rec.items() if k != "credited"})
        else:
            d["payments"].append(rec)
            old = rec
        ck2 = next((c for c in d["checkouts"] if c["id"] == ck["id"]), None)
        if ck2 and rec["status"] == "paid":
            ck2["status"] = "paid"
        rec["local"] = dict((ck2 or ck).get("local") or {})
        _save(e, d)
    pem = str(((p.get("user") or {}).get("email")) or "").strip().lower()
    if rec["status"] == "paid" and e != "sandbox" and pem and (rec["local"] or {}).get("uid"):
        try:                                   # 12-23 (owner pt 3): who paid this chat's card is recorded, never merged - the payer
            __import__("kino_commerce").note_payer("chat:%s" % rec["local"]["uid"], "mail:" + pem, "Whop payment %s" % pid)
        except Exception:
            pass
    _book(e, old, hint)
    if old.get("status") == "paid" and not ON_PAID:      # 12-10: never silent again - a paid card with no hook = nothing starts
        _log("ON_PAID NOT WIRED in this process - payment %s for %s recorded but the chat/job was not told" % (pid, mid))
    if old.get("status") == "paid" and ON_PAID:
        try:
            ON_PAID(dict(old, local=dict(ck.get("local") or {})), e)
        except Exception as ex:
            _log("ON_PAID %s" % ex)
    return old


def _book(e, rec, hint=""):
    """the ledger: credit the net once; reverse refunded / lost-dispute parts. Sandbox stays in its own file only."""
    with _LK:
        d = _load(e)
        L = d.setdefault("ledger", [])
        credited = sum(x["net"] for x in L if x["payment"] == rec["id"])
        target = rec["net"] if rec["status"] == "paid" else 0.0
        if "dispute_lost" in str(rec.get("substatus")):
            target = 0.0
        delta = round(target - credited, 2)
        if abs(delta) < 0.005:
            return None
        line = {"t": time.time(), "payment": rec["id"], "mission": rec["mission"], "net": delta, "currency": rec["currency"],
                "usd": round(delta * (rec.get("fx_usd_per_unit") or 0), 2) if rec.get("fx_usd_per_unit") else None,
                "why": "credit" if delta > 0 else ("reversal: " + (hint or rec.get("substatus") or "refund/dispute"))}
        L.append(line)
        _save(e, d)
    _log("LEDGER %s %s %+.2f %s (%s)" % (e, rec["id"], delta, rec["currency"], line["why"]))
    if e != "production":                             # sandbox: never the real wallet, never Kino's money - only what WOULD happen
        try:
            import kino_wallet as KWL
            sh = float(KWL.cfg()["share"])
        except Exception:
            sh = 0.5
        with _LK:
            d = _load(e)
            x = d["ledger"][-1]
            x.update(share=sh, kino_part=round(delta * sh, 2), owner_part=round(delta - round(delta * sh, 2), 2),
                     would_notify=("MONEY ARRIVED - %.2f %s net confirmed by Whop for mission %s" % (delta, rec["currency"].upper(), rec["mission"]))
                     if delta > 0 else ("PAYMENT REVERSED - %.2f %s for mission %s" % (delta, rec["currency"].upper(), rec["mission"])))
            _save(e, d)
            line = x
        return line
    try:                                              # production: the owner/Kino share on the NET (kino_wallet, unchanged %)
        import kino_wallet as KWL
        KWL.income(line["usd"] or 0, "mission %s (Whop, %s)" % (rec["mission"], line["why"]), "whop-%s-%d" % (rec["id"], len(L)))
        if delta > 0:
            import kino_urge as KU
            KU.add("kino", "MONEY ARRIVED - %.2f %s (net, after tax and fees) confirmed by Whop for mission %s. It is in the "
                           "owner's Whop account; tell him." % (delta, rec["currency"].upper(), rec["mission"]))
    except Exception as ex:
        _log("wallet %s" % ex)
    return line


def reconcile():
    """every 30 min: open checkouts looked up on Whop - payments missed during an outage are found and settled. 12-10: the
    sandbox too while production is on (test accounts pay there)"""
    es = [x for x in dict.fromkeys([env(), "sandbox" if cfg().get("env") else None]) if x]
    return sum(_reconcile(e) for e in es)


def _reconcile(e):
    if not e or not _creds(e).get("api_key"):
        return 0
    found = 0
    d = _load(e)
    want = {c["id"] for c in d["checkouts"] if c["status"] == "open" and time.time() - float(c["t"]) < 30 * 86400}
    seen = {p["id"]: p.get("status") for p in d["payments"]}
    if not want:
        return 0
    oldest = min(float(c["t"]) for c in d["checkouts"] if c["id"] in want)
    after, pages = None, 0
    try:                       # Whop ignores a checkout filter on /payments: read the account's payments (newest first), match here
        while pages < 20:
            pr = {"account_id": _creds(e).get("account_id"), "first": 100}
            if after:
                pr["after"] = after
            r = _api(e, "GET", "/payments", params=pr)
            rows = r.get("data") or []
            for p in rows:
                if p.get("checkout_configuration_id") in want and seen.get(p["id"]) != "paid":
                    settle(e, p["id"], hint="reconcile")
                    found += 1
            pi = r.get("page_info") or {}
            ts = [p.get("created_at") for p in rows if p.get("created_at")]
            older = ts and min(ts) < time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(oldest - 3600))
            if not pi.get("has_next_page") or older:
                break
            after, pages = pi.get("end_cursor"), pages + 1
    except Exception as ex:
        _log("RECONCILE %s: %s" % (e, ex))
    return found


if __name__ == "__main__":
    # offline self-test: signatures, idempotent booking, sandbox separation, production gate (no network, no keys)
    import tempfile
    sec = "ws_" + base64.b64encode(b"k" * 24).decode()
    raw = b'{"type":"payment.succeeded","data":{"id":"pay_1"}}'
    ts = str(int(time.time()))
    for k in _key_candidates(sec):
        sig = "v1," + base64.b64encode(hmac.new(k, ("msg_1.%s." % ts).encode() + raw, hashlib.sha256).digest()).decode()
        hd = {"webhook-id": "msg_1", "webhook-timestamp": ts, "webhook-signature": sig}
        assert verify(hd, raw, sec), "a valid signature was refused"
        assert not verify(hd, raw + b" ", sec), "a changed body was accepted"
        assert not verify(dict(hd, **{"webhook-timestamp": str(int(ts) - 900)}), raw, sec), "an old event was accepted"
        assert not verify(hd, raw, "ws_wrong"), "a wrong secret was accepted"
    t = tempfile.mkdtemp()
    HERE_ = HERE
    globals()["_store"] = lambda e: os.path.join(t, "pay_%s.json" % e)
    globals()["LOG"] = os.path.join(t, "whop.log")       # 12-09: its "CHECKOUT REFUSED" lines were read as real card refusals
    rec = {"id": "pay_1", "mission": "m1", "status": "paid", "substatus": "succeeded", "net": 50.0, "currency": "eur", "fx_usd_per_unit": 1.08}
    _book("sandbox", rec); _book("sandbox", rec)
    assert sum(x["net"] for x in _load("sandbox")["ledger"]) == 50.0, "double credit"
    _book("sandbox", dict(rec, net=20.0, substatus="partially_refunded"))
    assert sum(x["net"] for x in _load("sandbox")["ledger"]) == 20.0, "refund not reversed"
    _book("sandbox", dict(rec, net=20.0, substatus="dispute_lost"))
    assert sum(x["net"] for x in _load("sandbox")["ledger"]) == 0.0, "lost dispute not reversed"
    assert not os.path.exists(os.path.join(t, "pay_production.json")), "sandbox touched production records"
    globals()["cfg"] = lambda: {"env": "production", "production_enabled": False}
    assert env() is None, "production ran without the owner's approval"
    globals()["cfg"] = lambda: {"env": "production", "production_enabled": True, "production": {"api_key": "k"}}
    assert offer_to("someone") is False and offer_to("x", admin=True) is True, "the pilot showed real card payments to a member"
    assert allowed("kino") and not allowed("kctest991") and not allowed(""), "production pilot = the owner's accounts only"
    _net = []
    globals()["_api"] = lambda *a, **k: _net.append(a) or {}
    globals()["_mission"] = lambda mid: {"id": mid, "uid": "someone", "eur": 10, "what": "x"}
    globals()["mission_paid"] = lambda mid: None
    r1, r2 = checkout("m1"), checkout_ref("abc", 10, "eur", local={"uid": "someone"})
    assert not r1["ok"] and not r2["ok"] and not checkout_ref("abc", 10)["ok"] and not _net, "a member checkout was created during the pilot"
    globals()["cfg"] = lambda: {"env": "production", "production_enabled": True, "production_open": "yes", "production": {"api_key": "k"}}
    assert offer_to("someone") is False, "only the exact flag opens it"
    globals()["cfg"] = lambda: {"env": "production", "production_enabled": True, "production_open": True, "production": {"api_key": "k"}}
    assert offer_to("someone") is True
    checkout_ref("abc", 10, "eur", local={"uid": "someone"})
    assert len(_net) == 1, "open to members: the checkout goes to Whop"
    globals()["cfg"] = lambda: {"env": "sandbox"}
    assert env() == "sandbox"
    print("kino_whop self-test OK")
