"""kino_domains.py (2026-12-10, owner: "Kino's complete autonomous domain purchasing workflow using the Cloudflare Registrar API -
integrate this into the existing commercial architecture, mission system, spending guard and accounting; do not build a parallel
system"). A customer's domain, end to end, with no owner step once the customer approved and paid:

  1. price(names, years, kind)      live availability + first-year and renewal cost (Cloudflare domain-check, authoritative),
                                    the money for others in EUR (FX + buffer) and the honest floor (kino_economy.check_quote_full).
                                    Kino invents the names (the model); this module only checks and prices them.
  2. the price card                 `#prix <eur> | <what> | type domain_register | domaine <name> [| ans N]` - the app's normal card
                                    (_chat_job_quote): the domain cost is the card's money for others (third), the floor is enforced,
                                    the card stores {"domain": {...}} on the kino_pay invoice. Negotiation = re-quoting, never under
                                    the floor (the card is refused there).
  3. registrant(...)                who will own it: the customer (their details, privacy on) or Kinoverse on their behalf
                                    (the account's own contact) - the customer's choice, kept on the order, validated in code.
  4. on_paid(invoice)               called by the app's paid hook AFTER the payment is confirmed (Whop production / NOWPayments IPN /
                                    the owner's PayPal check) -> an order; purchase() when the registrant is known.
  5. purchase(ref)                  payment VERIFIED again from the ledgers (never from the callback alone) -> one order per domain,
                                    claimed under this module's lock -> already ours? (crash / duplicate) -> live re-check (taken /
                                    price moved) -> caps -> kino_spend client_job hold on the mission's prepaid budget -> the ONE
                                    create call -> succeeded / processing / action_required / failed / unknown. Success: the spend is
                                    recorded (kino_spend), the expense booked (kino_income), DNS zone + site + https wired when a site
                                    is named, proof sent (registration read back from Cloudflare).
  6. tick()                         every 10 min from the app: processing orders polled; a declined card retried, then refunded after
                                    48 h; renewals: reminders at 45 / 14 / 3 days, a paid renewal arms Cloudflare's auto-renew, the
                                    new expiry is seen, auto-renew is switched off again, the spend recorded, proof sent.

Failure rules: an unknown outcome (network, 5xx) is NEVER resubmitted blind - the registration is read first. A taken domain or a
price above what the customer's money covers -> kino_pay.refund_due (Kino asks, the owner moves the money back on the rail).
Test accounts (kctest*) and the tests use SIM, a simulated registrar - never the real API. robots/kino_domains_off = no purchase.
Store: robots/kino_domains.json (orders; private - registrant details live here only). Log: robots/kino_domains.log.
"""
import json, os, re, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_domains.json")
LOG = os.path.join(HERE, "kino_domains.log")
OFF = os.path.join(HERE, "kino_domains_off")
_LK = __import__("kino_state").xlock("kino_domains")

KIND = "domain_register"            # the catalogue service
FX_BUFFER = 1.03                    # the USD->EUR rate can move between the card and the purchase
MAX_YEAR_USD = 30.0                 # one domain-year above this is not sold (premium-like prices, mistakes)
MAX_ORDER_USD = 60.0
MAX_MONTH_USD = 120.0               # all purchases + renewals in a calendar month (the owner's card exposure)
RETRY_PAY_H = 2.0                   # a declined card is retried every 2 h...
REFUND_AFTER_H = 48.0               # ...and refunded after 48 h without success
REMIND_DAYS = (45, 14, 3)           # renewal reminders; Cloudflare's own auto-renew tries ~30 days before expiry
SERVICE_FEE_EUR = 9.99              # Kino's work on a domain (search, checks, purchase, DNS) - the suggested price on top of cost
PAY_CODES = ("payment", "card", "billing", "insufficient", "declined")   # Cloudflare error text that means the CARD failed
REG_OVERRIDE = None                 # tests: a registrar object used for everyone
NOTIFY = None                       # the app: push to the owner (urgent things only)
TELL = None                         # the app: (uid, cid, text) -> a system line in the customer's chat


def _log(t):
    try:
        open(LOG, "a", encoding="utf-8").write(time.strftime("%m-%d %H:%M:%S ") + t + "\n")
    except Exception:
        pass


def _dom(d):
    d = str(d or "").strip().lower().replace("https://", "").replace("http://", "").strip("/").split("/")[0]
    return d[4:] if d.startswith("www.") else d


def valid_name(d):
    """syntax only (Cloudflare decides the rest): ascii labels, no IDN (not supported by the API)"""
    return bool(re.match(r"^(?!-)[a-z0-9-]{1,63}(?<!-)(\.(?!-)[a-z0-9-]{1,63}(?<!-))+$", _dom(d))) and len(_dom(d)) <= 253


def _test(uid):
    if str(uid or "").startswith(("kctest", "probe")):
        return True
    try:                                  # 2026-12-22 (audit): the one test rule too (lab_, evolve_probe, flagged accounts)
        return bool(__import__("kino_state").is_test_uid(str(uid or "")))
    except Exception:
        return False


# ------------------------------------------------------------------ the registrar: real (kino_cf) or simulated (tests, kctest)
class SimRegistrar(object):
    """behaves like the Cloudflare Registrar API for the cases we must handle. scenario keys (per domain):
    taken, price (usd), premium, decline (n first creates fail on the card), network (n first creates time out AFTER
    registering - the unknown outcome), pending (n polls before success), action (registrant email confirmation), fail"""

    def __init__(self, scenario=None):
        self.sc = dict(scenario or {})
        self.regs, self.calls, self.polls = {}, [], {}

    def _s(self, d):
        return self.sc.get(d) or {}

    def domain_check(self, names):
        out = []
        for n in names:
            d, s = _dom(n), self._s(_dom(n))
            if d.endswith(".fr"):
                out.append({"name": d, "ok": False, "usd": None, "renew_usd": None, "tier": "standard", "why": "extension_not_supported"})
                continue
            taken = s.get("taken") or d in self.regs
            prem = s.get("premium")
            usd = s.get("price", 11.17)
            out.append({"name": d, "ok": not taken and not prem, "usd": None if taken else "%.2f" % usd,
                        "renew_usd": None if taken else "%.2f" % s.get("renew", usd), "tier": "premium" if prem else "standard",
                        "why": "domain_unavailable" if taken else ("domain_premium" if prem else None)})
        return out

    def reg_create(self, domain, years=1, registrant=None, privacy="redaction", auto_renew=False, extensions=None):
        d, s = _dom(domain), self._s(_dom(domain))
        self.calls.append(("create", d, years))
        if s.get("decline", 0) > 0:
            s["decline"] -= 1
            return {"ok": False, "http": 402, "result": None, "err": "Payment method declined", "code": "payment_failed"}
        if s.get("fail"):
            return {"ok": False, "http": 400, "result": None, "err": s["fail"], "code": "1000"}
        if d in self.regs or s.get("taken"):
            return {"ok": False, "http": 409, "result": None, "err": "Domain is not available", "code": "domain_unavailable"}
        self.regs[d] = {"domain_name": d, "status": "active", "created_at": "2026-12-10T10:00:00Z",
                        "expires_at": "%d-12-10T10:00:00Z" % (2026 + int(years)), "auto_renew": bool(auto_renew),
                        "privacy_mode": privacy, "locked": True, "registrant": (registrant or {}).get("postal_info", {}).get("name")}
        if s.get("network", 0) > 0:
            s["network"] -= 1
            return {"ok": False, "http": 0, "result": None, "err": "network: timed out", "code": "network"}
        if s.get("action"):
            return {"ok": True, "http": 202, "result": {"state": "action_required", "context": {
                "action": "registrant_email_confirmation_pending", "confirmation_sent_to": (registrant or {}).get("email")}}}
        if s.get("pending", 0) > 0:
            self.polls[d] = s["pending"]
            return {"ok": True, "http": 202, "result": {"state": "in_progress"}}
        return {"ok": True, "http": 201, "result": {"state": "succeeded", "completed": True, "context": {"registration": self.regs[d]}}}

    def reg_status(self, domain):
        d = _dom(domain)
        self.calls.append(("status", d))
        if d not in self.regs:
            return {"ok": False, "http": 404, "result": None, "err": "not found", "code": "404"}
        if self.polls.get(d, 0) > 0:
            self.polls[d] -= 1
            return {"ok": True, "http": 200, "result": {"state": "in_progress"}}
        if self._s(d).get("action"):
            return {"ok": True, "http": 200, "result": {"state": "action_required", "context": {"action": "registrant_email_confirmation_pending"}}}
        return {"ok": True, "http": 200, "result": {"state": "succeeded", "completed": True, "context": {"registration": self.regs[d]}}}

    def reg_get(self, domain):
        d = _dom(domain)
        self.calls.append(("get", d))
        if d in self.regs and not self.polls.get(d):
            return {"ok": True, "http": 200, "result": dict(self.regs[d])}
        return {"ok": False, "http": 404, "result": None, "err": "Domain not found", "code": "404"}

    def reg_auto_renew(self, domain, on):
        d = _dom(domain)
        self.calls.append(("auto_renew", d, bool(on)))
        if d not in self.regs:
            return {"ok": False, "http": 404, "result": None, "err": "Domain not found", "code": "404"}
        self.regs[d]["auto_renew"] = bool(on)
        return {"ok": True, "http": 200, "result": dict(self.regs[d])}

    def renew_now(self, domain, years=1):
        """the test's stand-in for Cloudflare's own auto-renew charge: the expiry moves by a year"""
        r = self.regs[_dom(domain)]
        y = int(r["expires_at"][:4]) + int(years)
        r["expires_at"] = "%d%s" % (y, r["expires_at"][4:])

    def domain_ideas(self, q):
        base = re.sub(r"[^a-z0-9]+", "", str(q).lower())[:20] or "site"
        return [{"name": base + t, "ok": True, "usd": "11.17"} for t in (".com", ".net", ".org")]

    def reg_extension(self, tld):
        if tld == "fr":
            return {"ok": False, "http": 404, "result": None, "err": "Extension is not supported by the API", "code": "404"}
        return {"ok": True, "http": 200, "result": {"contact_extensions": {"required": tld == "ca"}}}


SIM = SimRegistrar()


def _reg(uid=""):
    if REG_OVERRIDE is not None:
        return REG_OVERRIDE
    if _test(uid):
        return SIM
    import kino_cf
    return kino_cf


# ------------------------------------------------------------------ store
def _load():
    try:
        d = json.load(open(STORE, encoding="utf-8"))
    except Exception:
        d = {}
    d.setdefault("buys", [])
    d.setdefault("orders", [])
    d.setdefault("contacts", {})
    return d


def _save(d):
    tmp = STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    for _ in range(8):
        try:
            os.replace(tmp, STORE)
            return
        except PermissionError:
            time.sleep(0.15)
    os.replace(tmp, STORE)


def _mut(fn):
    with _LK:
        d = _load()
        r = fn(d)
        _save(d)
        return r


def order(ref=None, domain=None):
    d = _load()
    for o in reversed(d["orders"]):
        if (ref and o["ref"] == ref) or (domain and o["domain"] == _dom(domain)):
            return dict(o)
    return None


def _reg_order(domain):
    """the registration order of a domain we hold (not a renewal line)"""
    d = _dom(domain)
    return next((dict(o) for o in reversed(_load()["orders"]) if o["domain"] == d and o.get("kind") == "register"
                 and o.get("state") == "done"), None)


def orders_for(uid):
    return [dict(o) for o in _load()["orders"] if o.get("uid") == uid]


def _set(ref, **kw):
    def f(d):
        o = next((x for x in d["orders"] if x["ref"] == ref), None)
        if o is None:
            return None
        ev = kw.pop("_ev", None)
        o.update(kw)
        o["t_upd"] = time.time()
        if ev:
            o.setdefault("log", []).append({"t": time.time(), "e": str(ev)[:200]})
            o["log"] = o["log"][-40:]
        return dict(o)
    return _mut(f)


# ------------------------------------------------------------------ 1. price
def _fx():
    try:
        import kino_crawl as KC
        return KC.fx("USD", "EUR")
    except Exception:
        return None


def cost_eur(usd_first, usd_renew, years=1):
    """the money for others, in EUR, for `years` years: first year + renewals, at today's rate + buffer. None = no rate (refuse)."""
    r = _fx()
    if not r:
        return None
    usd = float(usd_first) + float(usd_renew or usd_first) * (max(1, int(years)) - 1)
    return round(usd * r * FX_BUFFER, 2)


_EXT = {}


def ext_rule(tld, uid=""):
    """what Cloudflare asks for this extension (registrar/extensions/<tld>, cached a day) -> None = fine, else why it is not sold.
    Extensions needing extra legal fields (contact_extensions: .uk, .ca...) are not sold by Kino yet - he would have to ask
    the customer for legal statuses he cannot check."""
    tld = str(tld or "").strip(".").lower()
    e = _EXT.get(tld)
    if e and time.time() - e[0] < 86400:
        return e[1]
    r = _reg(uid).reg_extension(tld)
    if r.get("http") == 404:
        why = "extension_not_supported_via_api"
    elif not r.get("ok"):
        return "extension rules unreadable right now (%s)" % str(r.get("err"))[:60]      # not cached: try again later
    else:
        res = r.get("result") or {}
        req = ((res.get("registration_schema") or {}).get("required") or [])
        need = "contact_extensions" in req or bool((res.get("contact_extensions") or {}).get("required"))
        why = "needs_legal_details" if need else None
    _EXT[tld] = (time.time(), why)
    return why


def price(names, years=1, uid="", kind=KIND, domain_inside=False):
    """-> [{"name", "ok", "usd", "renew_usd", "why", "cost_eur", "floor_eur", "suggest_eur"}]. Live; nothing bought.
    domain_inside: the card's service already carries the domain in its own cash (site_create / hosting_renewal)."""
    names = [_dom(n) for n in (names if isinstance(names, (list, tuple)) else [names]) if valid_name(n)][:20]
    if not names:
        return []
    rows = _reg(uid).domain_check(names)
    import kino_economy as KE
    out = []
    for x in rows:
        x = dict(x)
        if x.get("ok"):
            er = ext_rule(str(x["name"]).rsplit(".", 1)[-1], uid)
            if er:
                x.update(ok=False, why=er)
        if x.get("ok"):
            usd, ren = float(x.get("usd") or 0), float(x.get("renew_usd") or x.get("usd") or 0)
            if usd > MAX_YEAR_USD or ren > MAX_YEAR_USD or usd + ren * (max(1, int(years)) - 1) > MAX_ORDER_USD:
                x.update(ok=False, why="over_limit (%.2f USD/year - Kino does not sell domains above %.0f USD/year)" % (max(usd, ren), MAX_YEAR_USD))
            else:
                c = cost_eur(usd, ren, years)
                if c is None:
                    x.update(ok=False, why="no_exchange_rate (cannot price safely right now)")
                else:
                    ok, floor, b = KE.check_quote_full(c + SERVICE_FEE_EUR * years, c, uid=uid, kind=kind,
                                                       domain_eur=c if domain_inside else 0.0)
                    if floor is None:
                        x.update(ok=False, why="pricing check failed: %s" % (b or {}).get("error"))
                    else:
                        sug = max(float(floor), c + SERVICE_FEE_EUR * years)
                        if (b or {}).get("guest_pass"):      # 12-15 owner: a guest's domain = cost + fees + a small profit
                            sug = float(floor) + max(0.0, KE.guest_domain_profit() - 1.0)   # (-1: the .99 stays inside the cap)
                        x.update(cost_eur=c, floor_eur=round(float(floor), 2), suggest_eur=_x99(sug), years=int(years))
        out.append(x)
    return out


def _x99(v):
    """the next price ending in .99 that is not under v"""
    import math
    p = math.ceil(v) - 0.01
    return round(p if p + 1e-9 >= v else p + 1, 2)


def why_text(why):
    w = str(why or "")
    return {"domain_unavailable": "already taken", "extension_not_supported": "this extension is not sold through Cloudflare (e.g. .fr)",
            "extension_not_supported_via_api": "this extension cannot be bought through the API",
            "extension_disallows_registration": "this extension does not allow registration",
            "domain_premium": "premium name - not sold through the API",
            "needs_legal_details": "this extension needs extra legal details (e.g. .uk, .ca) - Kino does not sell it yet"}.get(w, w or "not available")


# ------------------------------------------------------------------ 2. the price card (called by the app's _chat_job_quote)
def card_domain(name, years=1, uid="", kind=KIND):
    """the card's `| domaine <name>` -> {"ok", "domain": {...stored on the invoice}, "third_eur"} or {"ok": False, "why"}.
    Checked live at the moment of the card; the purchase checks again after payment."""
    d = _dom(name)
    if not valid_name(d):
        return {"ok": False, "why": "%r is not a domain name" % name}
    if d in [o["domain"] for o in _load()["orders"] if o.get("state") not in ("refund_due", "cancelled", "failed")]:
        return {"ok": False, "why": "%s already has an order" % d}
    inside = kind in ("site_create", "hosting_renewal")
    try:
        p = (price([d], years, uid, kind=kind, domain_inside=inside) or [{}])[0]
    except Exception as e:
        return {"ok": False, "why": "the availability check failed (%s) - try again in a moment" % str(e)[:80]}
    if not p.get("ok"):
        return {"ok": False, "why": "%s: %s" % (d, why_text(p.get("why")))}
    return {"ok": True, "third_eur": p["cost_eur"], "floor_eur": p["floor_eur"], "suggest_eur": p["suggest_eur"],
            "domain": {"name": d, "years": int(years), "usd": float(p["usd"]), "renew_usd": float(p["renew_usd"] or p["usd"]),
                       "cost_eur": p["cost_eur"], "checked_t": time.time(), "inside": inside}}


def card_renewal(name, uid=""):
    """`| renouvelle <domain>` on a card: a domain we registered for this person -> the renewal's money for others"""
    o = _reg_order(name)
    if not o or (uid and o.get("uid") != uid and not _test(uid)):
        return {"ok": False, "why": "%s is not a domain Kino registered for this person" % _dom(name)}
    ren = float(o.get("renew_usd") or o.get("usd") or 0)
    c = cost_eur(ren, ren, 1)
    if c is None:
        return {"ok": False, "why": "no exchange rate right now - try again later"}
    import kino_economy as KE
    _ok, floor, _b = KE.check_quote_full(c + SERVICE_FEE_EUR, c, uid=uid, kind=KIND)
    if floor is None:
        return {"ok": False, "why": "pricing check failed: %s" % (_b or {}).get("error")}
    sug = max(float(floor), c + SERVICE_FEE_EUR)
    if (_b or {}).get("guest_pass"):          # 12-15 owner: a guest's renewal = cost + fees + a small profit
        sug = float(floor) + max(0.0, KE.guest_domain_profit() - 1.0)
    return {"ok": True, "third_eur": c, "floor_eur": round(float(floor), 2), "suggest_eur": _x99(sug),
            "domain": {"name": o["domain"], "years": 1, "usd": ren, "renew_usd": ren, "cost_eur": c,
                                                    "checked_t": time.time(), "renewal": True}}


# ------------------------------------------------------------------ 3. registrant (who owns it)
def _phone(p, cc=""):
    p = re.sub(r"[\s()\-/]", "", str(p or ""))
    if re.match(r"^\+\d{1,3}\.\d{4,14}$", p):
        return p
    m = re.match(r"^\+(\d{1,3})(\d{6,14})$", p)
    codes = {"FR": "33", "BE": "32", "CH": "41", "CA": "1", "US": "1", "GB": "44", "DE": "49", "ES": "34", "IT": "39", "SN": "221",
             "CI": "225", "CM": "237", "CD": "243", "CG": "242", "MA": "212", "TN": "216", "DZ": "213", "NG": "234", "GH": "233"}
    c = codes.get(str(cc).upper())
    if m and c and p[1:].startswith(c):
        return "+%s.%s" % (c, p[1 + len(c):])
    if c and re.match(r"^0\d{8,10}$", p):            # a national number: country code from the address
        return "+%s.%s" % (c, p[1:])
    return None


def registrant(ref, owner="customer", name="", email="", phone="", street="", city="", postal="", cc="", state="", org=""):
    """who will own the domain. owner = "customer" (their details, privacy on - they are the legal owner) or "kinoverse"
    (the account's own contact - Kinoverse holds it for them; only when the customer chose it). -> {"ok", "why"}"""
    if owner == "kinoverse":
        reg = None
    else:
        cc = str(cc or "").strip().upper()
        ph = _phone(phone, cc)
        miss = [k for k, v in (("name", name), ("email", email), ("street", street), ("city", city), ("postal code", postal)) if not str(v).strip()]
        if not re.match(r"^[A-Z]{2}$", cc):
            miss.append("country (2 letters, e.g. FR)")
        if email and not re.match(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", str(email).strip(), re.I):
            miss.append("a valid email")
        if not ph:
            miss.append("phone with country code (e.g. +33 6 12 34 56 78)")
        if miss:
            return {"ok": False, "why": "missing or wrong: " + ", ".join(miss)}
        addr = {"street": str(street).strip()[:120], "city": str(city).strip()[:60], "postal_code": str(postal).strip()[:16],
                "country_code": cc}
        # 2026-12-10 (sandbox test): Cloudflare refuses an address without "state" ("missing required properties: state"),
        # even for countries without states (France) - the city stands in, as registrars usually do
        addr["state"] = (str(state).strip() or str(city).strip())[:60]
        reg = {"email": str(email).strip()[:120], "phone": ph,
               "postal_info": {"name": " ".join(str(name).split())[:100], "address": addr}}
        if str(org).strip():
            reg["postal_info"]["organization"] = str(org).strip()[:100]

    def f(d):
        d["contacts"][ref] = {"owner": owner, "registrant": reg, "t": time.time()}
        o = next((x for x in d["orders"] if x["ref"] == ref), None)
        if o is not None:
            o.update(owner=owner, has_contact=True)
            return o.get("state")
        return None
    st = _mut(f)
    if st in ("needs_contact",):
        _set(ref, state="paid", _ev="registrant given (%s)" % owner)
        threading.Thread(target=purchase, args=(ref,), daemon=True).start()
    return {"ok": True, "why": "saved", "owner": owner}


def _contact(ref):
    return _load()["contacts"].get(ref)


# ------------------------------------------------------------------ 4. payment verified -> order
def _invoice(ref):
    import kino_pay as KP
    return next((dict(i) for i in KP._load().get("invoices") or [] if i.get("ref") == ref), None)


def verify_paid(ref, need_eur=0.0):
    """the payment, re-read from the ledgers (never trusted from the callback): -> (ok, why)"""
    x = _invoice(ref)
    if not x:
        return False, "no such order"
    if x.get("status") not in ("paid", "delivered") or not float(x.get("paid_usd") or 0) > 0:
        return False, "not paid (status %s)" % x.get("status")
    if (x.get("refund") or {}).get("status") in ("due", "done"):
        return False, "a refund is %s on this order" % x["refund"]["status"]
    pay = str(x.get("payment") or "")
    if pay.startswith("whop:"):
        try:
            import kino_whop as KW
            src = KW.mission_paid(ref) or ""
        except Exception as e:
            return False, "Whop ledger unreadable: %s" % str(e)[:80]
        if src != "whop-production" and not (_test(x.get("uid")) and src.startswith("whop-")):
            return False, "Whop has no paid production payment for this order (%s)" % (src or "none")
    elif not pay:
        return False, "no payment reference"
    # amounts: what came in must at least cover the money for others (USD figure >= EUR figure is the safe side)
    if float(x.get("paid_usd") or 0) + 1e-6 < float(need_eur or 0):
        return False, "paid %.2f does not cover the domain cost %.2f" % (float(x["paid_usd"]), float(need_eur))
    return True, pay


def _mission_of(ref):
    try:
        import kino_missions as KM
        return next((m for m in KM._load()["missions"] if m.get("ref") == ref), None)
    except Exception:
        return None


def on_paid(inv):
    """the app's paid hook (after _chat_job_paid made the mission). Idempotent: a second callback finds the order."""
    dm = (inv or {}).get("domain")
    if not dm or not inv.get("ref"):
        return None
    ref = inv["ref"]

    def f(d):
        if any(o["ref"] == ref for o in d["orders"]):
            return "again"
        c = d["contacts"].get(ref)
        renewal = bool(dm.get("renewal"))
        d["orders"].append({"ref": ref, "domain": _dom(dm["name"]), "uid": inv.get("uid"), "cid": inv.get("cid"),
                            "lang": inv.get("lang") or "fr", "years": int(dm.get("years") or 1), "usd": float(dm.get("usd") or 0),
                            "renew_usd": float(dm.get("renew_usd") or dm.get("usd") or 0), "cost_eur": float(dm.get("cost_eur") or 0),
                            "price_eur": float(inv.get("usd") or 0), "kind": "renewal" if renewal else "register",
                            "site": inv.get("site") or "", "owner": (c or {}).get("owner"), "has_contact": bool(c) or renewal,
                            "state": "paid" if (c or renewal) else "needs_contact", "t": time.time(), "log": []})
        return d["orders"][-1]["state"]
    st = _mut(f)
    _log("ORDER %s %s -> %s" % (ref, dm.get("name"), st))
    if st == "needs_contact":
        _feedback(inv.get("uid"), "DOMAIN %s: paid. Before you can buy it, you need who will own it: ask them (once, simply) for the "
                  "owner's full name, email, phone with country code, postal address and country - or whether they prefer "
                  "Kinoverse to hold it for them. Then write: #domaine titulaire %s | name | email | phone | street | city | postal "
                  "code | country (2 letters) [| company]   or   #domaine titulaire %s | kinoverse" % (dm["name"], dm["name"], dm["name"]))
    elif st == "paid":
        threading.Thread(target=(renew_paid if dm.get("renewal") else purchase), args=(ref,), daemon=True).start()
    return st


# ------------------------------------------------------------------ 5. the purchase
def _month_spent(d=None):
    d = d or _load()
    m = time.strftime("%Y-%m", time.gmtime())
    return sum(float(o.get("charged_usd") or 0) for o in d["orders"] if time.strftime("%Y-%m", time.gmtime(float(o.get("charged_t") or 0))) == m
               and not _test(o.get("uid")))


def _claim(ref):
    """one purchase at a time per order, and per domain: -> the order, or None (someone else holds it / nothing to do)"""
    def f(d):
        o = next((x for x in d["orders"] if x["ref"] == ref), None)
        if o is None or o["state"] not in ("paid", "failed_payment", "unknown", "price_check"):
            return None
        if any(x["domain"] == o["domain"] and x["ref"] != ref and x["state"] in ("buying", "processing", "action_required", "done")
               for x in d["orders"]):
            o.update(state="duplicate")
            return {"dup": True, **o}
        if o.get("lease") and time.time() - float(o["lease"]) < 300:
            return None
        o.update(lease=time.time(), prev_state=o["state"], state="buying")
        return dict(o)
    return _mut(f)


def purchase(ref):
    """the whole purchase of one paid order -> the order's state. Safe to call again at any time (idempotent)."""
    if os.path.exists(OFF):
        _log("PURCHASE %s skipped: kino_domains_off" % ref)
        return "off"
    o = _claim(ref)
    if o is None:
        return (order(ref) or {}).get("state")
    if o.get("dup"):
        _refund(o, "this domain was already bought on another order - paid twice")
        return "duplicate"
    R, d, uid = _reg(o["uid"]), o["domain"], o["uid"]
    ok, why = verify_paid(ref, o["cost_eur"])
    if not ok:
        _set(ref, state="paid" if "not paid" in why else "blocked", lease=0, _ev="payment not verified: " + why)
        _log("PURCHASE %s %s: payment NOT verified (%s)" % (ref, d, why))
        return "blocked"
    c = _contact(ref)
    if not c:
        _set(ref, state="needs_contact", lease=0, _ev="no registrant yet")
        return "needs_contact"
    # crash recovery / duplicate callback: is it already ours?
    g = R.reg_get(d)
    if g.get("ok"):
        return _done(o, g["result"], recovered=True)
    st = R.reg_status(d)
    if st.get("ok") and (st.get("result") or {}).get("state") in ("pending", "in_progress"):
        _set(ref, state="processing", lease=0, _ev="already processing at Cloudflare")
        return "processing"
    # live re-check: still free, same price?
    try:
        chk = (R.domain_check([d]) or [{}])[0]
    except Exception as e:
        _set(ref, state=o.get("prev_state") or "paid", lease=0, _ev="availability check failed: %s" % str(e)[:100])
        return "retry"
    if not chk.get("ok"):
        _set(ref, state="unavailable", lease=0, _ev="no longer available: %s" % chk.get("why"))
        _refund(o, "the domain %s was taken before the purchase (%s)" % (d, why_text(chk.get("why"))))
        return "unavailable"
    usd, ren = float(chk.get("usd") or 0), float(chk.get("renew_usd") or chk.get("usd") or 0)
    total_usd = usd + ren * (o["years"] - 1)
    now_eur = cost_eur(usd, ren, o["years"]) if (usd, ren) != (o["usd"], o["renew_usd"]) else o["cost_eur"]
    if now_eur is None:
        _set(ref, state="paid", lease=0, _ev="no exchange rate - retry later")
        return "retry"
    if now_eur > o["cost_eur"] + 0.005:
        # the price moved up: absorbed from his margin only if the paid price still clears the floor with the new cost
        import kino_economy as KE
        fits, floor, _b = KE.check_quote_full(o["price_eur"], now_eur, uid=uid, kind=KIND)
        if not fits or usd > MAX_YEAR_USD:
            _set(ref, state="price_changed", lease=0, _ev="price up %.2f -> %.2f EUR (floor %s)" % (o["cost_eur"], now_eur, floor))
            _refund(o, "the registry price of %s went up (%.2f -> %.2f EUR) above what the paid price covers" % (d, o["cost_eur"], now_eur))
            return "price_changed"
        _raise_budget(ref, now_eur)
        _set(ref, cost_eur=now_eur, usd=usd, renew_usd=ren, _ev="price up, absorbed from margin (still above floor %s)" % floor)
    if total_usd > MAX_ORDER_USD or (not _test(uid) and _month_spent() + total_usd > MAX_MONTH_USD):
        _set(ref, state="cap", lease=0, _ev="over the domain caps (%.2f USD; month %.2f/%.0f)" % (total_usd, _month_spent(), MAX_MONTH_USD))
        _owner(o, "DOMAIN CAP - %s (%.2f USD) is over the domain limits; the customer paid. Raise the cap or refund." % (d, total_usd))
        return "cap"
    # the spending guard: the customer's prepaid money for others, held on the mission
    m = _mission_of(ref)
    if m is None:
        _set(ref, state="paid", lease=0, _ev="no mission yet for this order - retry")
        return "retry"
    eur = round(now_eur, 2)
    import kino_spend as KS
    hold_ok, hold_why = KS.check(eur, "client_job", "domain %s" % d, mission=m["id"])
    if not hold_ok:
        _set(ref, state="paid", lease=0, _ev="spending guard said no: %s" % hold_why)
        _owner(o, "DOMAIN BLOCKED by the spending guard - %s: %s" % (d, hold_why))
        return "guard"
    _set(ref, mission=m["id"], _ev="buying (%.2f USD, %d year(s))" % (total_usd, o["years"]))
    r = R.reg_create(d, years=o["years"], registrant=c.get("registrant"), privacy="redaction", auto_renew=False,
                     extensions=c.get("extensions"))
    res = r.get("result") or {}
    state = res.get("state")
    if r.get("ok") and state == "succeeded":
        reg = (res.get("context") or {}).get("registration") or {}
        g = R.reg_get(d)
        return _done(o, g["result"] if g.get("ok") else reg, eur=eur, usd=total_usd, mission=m["id"])
    if r.get("ok") and state in ("pending", "in_progress", None):
        _set(ref, state="processing", lease=0, held_eur=eur, charged_try_usd=total_usd, mission=m["id"], _ev="processing at Cloudflare (HTTP %s)" % r.get("http"))
        return "processing"
    if r.get("ok") and state == "action_required":
        ctx = res.get("context") or {}
        _set(ref, state="action_required", lease=0, held_eur=eur, charged_try_usd=total_usd, mission=m["id"], action=ctx.get("action"), _ev="action required: %s" % ctx.get("action"))
        _tell(o, "DOMAIN %s: Cloudflare sent a confirmation email to %s. They must click the link in it to finish the registration "
                 "(check spam). Tell them simply." % (d, ctx.get("confirmation_sent_to") or "the owner's email"))
        return "action_required"
    if r.get("code") == "network" or int(r.get("http") or 0) >= 500:
        # the outcome is UNKNOWN: it may have registered. Never resubmit before reading the registration again.
        _set(ref, state="unknown", lease=0, held_eur=eur, charged_try_usd=total_usd, mission=m["id"], _ev="outcome unknown: %s" % r.get("err"))
        return "unknown"
    KS.release(eur, "client_job", mission=m["id"])
    err = "%s %s" % (r.get("code") or "", r.get("err") or "")
    if int(r.get("http") or 0) in (401, 403):
        # 2026-12-10 (owner: the first real client's order is the first real test): a token without Registrar write rights must
        # not lose the client - kept paid, the owner told at once, retried like a declined card, refunded after 48 h
        first = float(o.get("pay_fail_t") or time.time())
        _set(ref, state="failed_payment", lease=0, pay_fail_t=first, next_try=time.time() + RETRY_PAY_H * 3600, _ev="permission refused: %s" % err[:120])
        if not o.get("pay_fail_t"):
            _owner(o, "DOMAIN PERMISSION - Cloudflare refused to register %s for a PAYING client (HTTP %s: %s). The API token needs "
                      "'Registrar: Domains Write' (or Admin) on the account. Kino retries every %.0f h and refunds after %.0f h." % (
                          d, r.get("http"), err[:80], RETRY_PAY_H, REFUND_AFTER_H), urgent=True)
        if time.time() - first >= REFUND_AFTER_H * 3600:
            _set(ref, state="failed", _ev="permission still refused after %.0f h" % REFUND_AFTER_H)
            _refund(o, "the domain could not be bought (registry access problem on our side)")
            return "failed"
        return "failed_payment"
    if any(k in err.lower() for k in PAY_CODES) or int(r.get("http") or 0) == 402:
        first = float(o.get("pay_fail_t") or time.time())
        _set(ref, state="failed_payment", lease=0, pay_fail_t=first, next_try=time.time() + RETRY_PAY_H * 3600, _ev="card declined: %s" % err[:120])
        _owner(o, "DOMAIN CARD DECLINED - Cloudflare refused the card for %s (%s). The customer paid; Kino retries every %.0f h and "
                  "refunds after %.0f h. Check the card on the Cloudflare account." % (d, err[:80], RETRY_PAY_H, REFUND_AFTER_H), urgent=True)             if not o.get("pay_fail_t") else _log("DECLINED again %s" % d)
        if time.time() - first >= REFUND_AFTER_H * 3600:
            _set(ref, state="failed", _ev="card still declined after %.0f h" % REFUND_AFTER_H)
            _refund(o, "the domain could not be bought (payment to the registry kept failing)")
            return "failed"
        return "failed_payment"
    if "unavailable" in err.lower() or int(r.get("http") or 0) == 409:
        _set(ref, state="unavailable", lease=0, _ev="taken at purchase: %s" % err[:120])
        _refund(o, "the domain %s was taken at the moment of purchase" % d)
        return "unavailable"
    _set(ref, state="failed", lease=0, _ev="registrar refused: %s" % err[:160])
    _refund(o, "the registry refused the registration (%s)" % err[:100])
    return "failed"


def _done(o, reg, eur=None, usd=None, mission=None, recovered=False):
    """the domain is ours (for them): record the spend once, book it, wire it, prove it"""
    ref, d = o["ref"], o["domain"]
    cur = order(ref) or o
    if cur.get("charged_t"):
        _set(ref, state="done", lease=0)
        return "done"
    eur = round(float(eur if eur is not None else (cur.get("held_eur") or cur.get("cost_eur") or 0)), 2)
    usd = float(usd if usd is not None else (cur.get("charged_try_usd") or cur.get("usd") or 0))
    mission = mission or cur.get("mission") or (_mission_of(ref) or {}).get("id") or ""
    proof = {k: (reg or {}).get(k) for k in ("domain_name", "status", "created_at", "expires_at", "auto_renew", "privacy_mode", "locked")}
    _set(ref, state="done", lease=0, charged_t=time.time(), charged_usd=usd, spent_eur=eur, proof=proof,
         expires_at=proof.get("expires_at"), mission=mission, _ev="registered%s" % (" (found already registered)" if recovered else ""))
    try:
        import kino_spend as KS
        KS.record(eur, "client_job", "domain %s registered (%d y)" % (d, o["years"]), ref="domain:" + d, mission=mission)
    except Exception as e:
        _log("SPEND RECORD %s failed: %s" % (d, e))
    try:
        import kino_income as KI
        KI.book("expense", usd, "USD", src="domain:cloudflare", ref="domain:%s:%s" % (d, ref), real=not _test(o.get("uid")),
                status="confirmed", note="domain %s, %d year(s), paid by order %s" % (d, o["years"], ref))
    except Exception as e:
        _log("BOOK %s failed: %s" % (d, e))
    wired = _wire(dict(cur, **{"mission": mission}))
    who = "them (their details; privacy on - their details hidden from the public lookup)" if cur.get("owner") != "kinoverse" else "Kinoverse, for them"
    _tell(o, "DOMAIN %s IS REGISTERED. Proof from Cloudflare: registered %s, valid until %s, owner: %s, transfer lock %s.%s "
             "Tell them this simply, with the dates; renewal is due before %s (you will remind them)." % (
                 d, (proof.get("created_at") or "")[:10], (proof.get("expires_at") or "")[:10], who,
                 "on" if proof.get("locked") else "off", (" " + wired) if wired else "", (proof.get("expires_at") or "")[:10]))
    _log("DONE %s %s %.2f USD %.2f EUR mission %s" % (ref, d, usd, eur, mission))
    return "done"


def _wire(o):
    """DNS zone (a registrar domain is already a zone here) + the site and https when a site was named -> a sentence"""
    if _test(o.get("uid")) or REG_OVERRIDE is not None:
        return "(test: DNS and site not wired)"
    try:
        import kino_cf as C
        if o.get("site"):
            r = C.site_on_domain(o["site"], o["domain"])
            if r.get("ok"):
                return "Their site is attached to it; https comes on by itself within minutes."
            return "The site could not be attached yet (%s) - use #domaine relier %s | <site> once the site is deployed." % (str(r.get("err"))[:80], o["domain"])
        z = C.zone(o["domain"])
        return "DNS is ready at Cloudflare%s; attach their site with #domaine relier %s | <site name> when it exists." % (
            "" if z.get("ok") else " (zone check: %s)" % str(z.get("err"))[:60], o["domain"])
    except Exception as e:
        return "DNS step failed (%s) - retry with #domaine relier." % str(e)[:60]


def link_site(domain, site, uid=""):
    """#domaine relier <domain> | <site>: the customer's registered domain -> their Kinoverse site (Pages + CNAME, https auto)"""
    o = _reg_order(domain)
    if not o or (uid and o.get("uid") != uid and not _test(uid)):
        return {"ok": False, "err": "not a domain Kino registered for this person"}
    _set(o["ref"], site=str(site)[:60], _ev="site linked: %s" % site)
    return {"ok": True, "how": _wire(dict(o, site=site))}


def _raise_budget(ref, eur):
    try:
        import kino_missions as KM

        def f(d):
            m = next((x for x in d["missions"] if x.get("ref") == ref), None)
            if m is not None and float(m.get("budget_eur") or 0) < eur:
                m["budget_eur"] = round(float(eur), 2)
            return True
        KM._mut(f)
    except Exception as e:
        _log("BUDGET %s: %s" % (ref, e))


# ------------------------------------------------------------------ notes: the customer (through Kino), the owner, refunds
def _feedback(uid, text):
    try:
        import kino_missions as KM
        KM.feedback(uid, text)
    except Exception:
        pass


def _tell(o, text):
    _feedback(o.get("uid"), text)
    try:
        if TELL and o.get("cid"):
            TELL(o["uid"], o["cid"], text)
    except Exception as e:
        _log("TELL %s" % e)


def _owner(o, line, urgent=False):
    _log("OWNER " + line)
    if _test(o.get("uid")):
        return
    try:
        if NOTIFY:
            NOTIFY(line)
    except Exception:
        pass
    try:
        import kino_urge as KU
        KU.add("kino", line)
    except Exception:
        pass


def _refund(o, why):
    try:
        import kino_pay as KP
        r = KP.refund_due(o["ref"], None, why=why, by="kino_domains")
    except Exception as e:
        r = {"ok": False, "why": str(e)[:100]}
    _set(o["ref"], state="refund_due" if r.get("ok") else (order(o["ref"]) or {}).get("state"), lease=0,
         _ev="refund asked: %s (%s)" % (why[:100], r.get("why")))
    _tell(o, "DOMAIN %s: %s. A full refund has been asked (the owner sends it back on the payment rail). Tell them honestly, "
             "and offer another available name if they still want one." % (o["domain"], why))
    return r


# ------------------------------------------------------------------ 6. tick: processing, retries, renewals
def _days_left(exp):
    try:
        t = time.mktime(time.strptime(str(exp)[:10], "%Y-%m-%d"))
        return (t - time.time()) / 86400.0
    except Exception:
        return None


STALE_BUY_S = 900          # a purchase claim older than this, still "buying" = the process died mid-purchase


def tick(now=None):
    """every ~10 min from the app. -> a short list of what happened"""
    now = now or time.time()
    out = []
    for o in [dict(x) for x in _load()["orders"]]:
        try:
            st, R = o.get("state"), _reg(o.get("uid"))
            if st == "buying" and now - float(o.get("lease") or o.get("t_upd") or 0) > STALE_BUY_S:
                # 2026-12-10 (owner: "strengthen crash recovery"): the app died between the claim and the answer - we do not
                # know if Cloudflare registered it. Never buy again blind: it becomes "unknown", which reads Cloudflare first
                # (registered -> done; nothing there 10 min later -> one new try through the normal claim)
                _set(o["ref"], state="unknown", lease=0, _ev="crash recovery: stuck in buying %.0f min - reading Cloudflare first" % (
                    (now - float(o.get("lease") or o.get("t_upd") or now)) / 60))
                o["state"], st = "unknown", "unknown"
                o["t_upd"] = now
            if st in ("processing", "action_required", "unknown"):
                g = R.reg_get(o["domain"])
                if g.get("ok"):
                    out.append((o["ref"], _done(o, g["result"])))
                    continue
                s = R.reg_status(o["domain"])
                ss = (s.get("result") or {}).get("state")
                if ss == "succeeded":
                    out.append((o["ref"], _done(o, ((s["result"].get("context") or {}).get("registration")) or {})))
                elif ss == "failed":
                    import kino_spend as KS
                    if o.get("held_eur") and o.get("mission"):
                        KS.release(o["held_eur"], "client_job", mission=o["mission"])
                    _set(o["ref"], state="failed", _ev="Cloudflare: failed %s" % str((s.get("result") or {}).get("error"))[:120])
                    _refund(o, "the registry could not complete the registration")
                    out.append((o["ref"], "failed"))
                elif st == "unknown" and s.get("http") == 404 and now - float(o.get("t_upd") or now) > 600:
                    # nothing at Cloudflare 10 min after an unknown outcome: it did not happen -> try again (the claim reads first)
                    _set(o["ref"], state="paid", _ev="unknown outcome: nothing registered - retrying")
                    out.append((o["ref"], purchase(o["ref"])))
            elif st == "failed_payment" and now >= float(o.get("next_try") or 0):
                out.append((o["ref"], purchase(o["ref"])))
            elif st == "paid" and now - float(o.get("t_upd") or o["t"]) > 300:
                out.append((o["ref"], purchase(o["ref"])))
            elif st == "done" and o.get("kind") == "register":
                out += _renewal_step(o, R, now)
            elif st == "renew_armed":
                out += _renew_watch(o, R, now)
        except Exception as e:
            _log("TICK %s: %s" % (o.get("ref"), e))
    return out


def _renewal_step(o, R, now):
    if now - float(o.get("exp_seen_t") or 0) > 86400:        # once a day: the expiry, read from Cloudflare
        g = R.reg_get(o["domain"])
        if g.get("ok"):
            _set(o["ref"], expires_at=g["result"].get("expires_at"), exp_seen_t=now, auto_renew=g["result"].get("auto_renew"))
            o["expires_at"] = g["result"].get("expires_at")
    dl = _days_left(o.get("expires_at"))
    if dl is None:
        return []
    sent = set(o.get("reminded") or [])
    due = [k for k in REMIND_DAYS if dl <= k and k not in sent]
    if not due:
        return []
    k = min(due)
    _set(o["ref"], reminded=sorted(sent | set(due)), _ev="renewal reminder (%d days left)" % int(dl))
    ren_eur = cost_eur(o.get("renew_usd") or o["usd"], o.get("renew_usd") or o["usd"], 1)
    _tell(o, "DOMAIN %s expires on %s (%d days). Renewal is paid by them, never automatic without their yes. If they want to keep it, "
             "send a price card: #prix <price> | renewal of %s for 1 year | type domain_register | renouvelle %s  (money for others "
             "about %s EUR; Cloudflare renews from 30 days before expiry, then a 30-day grace period%s)." % (
                 o["domain"], str(o["expires_at"])[:10], int(dl), o["domain"], o["domain"], ren_eur,
                 " - THIS IS THE LAST REMINDER" if k == REMIND_DAYS[-1] else ""))
    return [(o["ref"], "reminded %d" % k)]


def renew_paid(ref):
    """a renewal card was paid (verified): Cloudflare's own auto-renew is switched on for this domain - the only renewal the API
    allows - and watched until the expiry moves"""
    o = order(ref)
    if not o or o.get("state") != "paid":
        return (o or {}).get("state")
    ok, why = verify_paid(ref, o["cost_eur"])
    if not ok:
        _set(ref, state="blocked", _ev="renewal payment not verified: " + why)
        return "blocked"
    base = next((x for x in _load()["orders"] if x["domain"] == o["domain"] and x["kind"] == "register" and x["state"] == "done"), None)
    if not base:
        _set(ref, state="failed", _ev="no registered domain to renew")
        _refund(o, "there is no registration of %s to renew" % o["domain"])
        return "failed"
    m = _mission_of(ref)
    import kino_spend as KS
    if not m:
        _set(ref, _ev="no mission yet - retry")
        return "retry"
    okh, wh = KS.check(round(o["cost_eur"], 2), "client_job", "renewal %s" % o["domain"], mission=m["id"])
    if not okh:
        _set(ref, _ev="spending guard: %s" % wh)
        return "guard"
    KS.release(round(o["cost_eur"], 2), "client_job", mission=m["id"])     # the real spend is recorded when the expiry moves
    R = _reg(o["uid"])
    r = R.reg_auto_renew(o["domain"], True)
    if not r.get("ok"):
        _set(ref, _ev="auto-renew switch failed: %s" % r.get("err"))
        return "retry"
    _set(ref, state="renew_armed", mission=m["id"], base_exp=base.get("expires_at"), armed_t=time.time(), _ev="auto-renew on until renewed")
    _tell(o, "DOMAIN %s: renewal paid - Cloudflare will renew it (from 30 days before %s). You will see the new date." % (o["domain"], str(base.get("expires_at"))[:10]))
    return "renew_armed"


def _renew_watch(o, R, now):
    g = R.reg_get(o["domain"])
    if not g.get("ok"):
        return []
    exp = g["result"].get("expires_at")
    if str(exp)[:10] > str(o.get("base_exp"))[:10]:
        R.reg_auto_renew(o["domain"], False)                   # one paid year = one renewal; next year needs their yes again
        eur, usd = round(o["cost_eur"], 2), float(o.get("renew_usd") or o["usd"])
        _set(o["ref"], state="done", kind="renewal", charged_t=now, charged_usd=usd, spent_eur=eur, expires_at=exp,
             proof={"domain_name": o["domain"], "expires_at": exp, "auto_renew": False}, _ev="renewed to %s" % exp)

        def f(d):                                               # the registration order carries the new expiry for the next reminders
            for x in d["orders"]:
                if x["domain"] == o["domain"] and x["kind"] == "register" and x["state"] == "done":
                    x.update(expires_at=exp, reminded=[], exp_seen_t=now)
            return True
        _mut(f)
        try:
            import kino_spend as KS
            KS.record(eur, "client_job", "domain %s renewed" % o["domain"], ref="renew:" + o["domain"], mission=o.get("mission") or "")
            import kino_income as KI
            KI.book("expense", usd, "USD", src="domain:cloudflare", ref="renew:%s:%s" % (o["domain"], o["ref"]), real=not _test(o.get("uid")),
                    status="confirmed", note="renewal %s" % o["domain"])
        except Exception as e:
            _log("RENEW BOOK %s: %s" % (o["domain"], e))
        _tell(o, "DOMAIN %s RENEWED - Cloudflare shows it valid until %s. Tell them, with the date." % (o["domain"], str(exp)[:10]))
        return [(o["ref"], "renewed")]
    dl = _days_left(o.get("base_exp"))
    if dl is not None and dl < -25 and not o.get("late_note"):   # deep in the grace period and still not renewed
        _set(o["ref"], late_note=now, _ev="not renewed, grace period")
        _owner(o, "DOMAIN RENEWAL LATE - %s expired %d days ago and Cloudflare has not renewed it (card?). Grace ends at 30 days." % (o["domain"], -int(dl)), urgent=True)
    return []


# ------------------------------------------------------------------ the owner's own road (kino_hands approval card)
def owner_buy(domain, approved_rid, contact=None):
    """the owner bought for himself (his approval card): same checks, caps, the one create call; no customer money involved"""
    d = _dom(domain)
    import kino_cf as C
    chk = (C.domain_check([d]) or [{}])[0]
    if not chk.get("ok"):
        return {"ok": False, "err": "not available: %s" % why_text(chk.get("why"))}
    usd = float(chk.get("usd") or 0)
    if usd <= 0 or usd > MAX_YEAR_USD:
        return {"ok": False, "err": "price %.2f USD is over the %.0f USD limit for one domain" % (usd, MAX_YEAR_USD)}
    if _month_spent() + usd > MAX_MONTH_USD:
        return {"ok": False, "err": "monthly domain budget reached"}
    r = C.reg_create(d, 1, registrant=contact if (contact or {}).get("email") else None)
    res = r.get("result") or {}
    ok = bool(r.get("ok"))

    def f(D):
        D["buys"].append({"t": time.time(), "month": time.strftime("%Y-%m", time.gmtime()), "domain": d, "usd": usd, "ok": ok,
                          "rid": approved_rid, "state": res.get("state"), "err": None if ok else str(r.get("err"))[:300]})
        if ok:
            D["orders"].append({"ref": "owner-" + approved_rid, "domain": d, "uid": "kino", "cid": "", "years": 1, "usd": usd,
                                "renew_usd": float(chk.get("renew_usd") or usd), "cost_eur": 0, "price_eur": 0, "kind": "register",
                                "owner": "kinoverse", "state": "processing" if res.get("state") != "succeeded" else "done",
                                "charged_t": time.time() if res.get("state") == "succeeded" else None, "charged_usd": usd, "t": time.time(), "log": []})
        return True
    _mut(f)
    return {"ok": ok, "state": res.get("state"), "usd": usd, "err": None if ok else str(r.get("err"))[:200]}


def line_for(uid):
    """one line for Kino's context: this person's domains and where each stands"""
    L = ["%s: %s%s" % (o["domain"], o["state"], (" until " + str(o.get("expires_at"))[:10]) if o.get("expires_at") else "")
         for o in orders_for(uid)]
    return ("THEIR DOMAINS (bought through you): " + "; ".join(L[-6:])) if L else ""


# ------------------------------------------------------------------ his #domaine lookup (the app's act "domaine")
def _ref_for(uid, domain):
    """the latest card (waiting or paid) of this person that carries this domain -> ref"""
    import kino_pay as KP
    d = _dom(domain)
    for x in reversed(KP._load().get("invoices") or []):
        if x.get("uid") == uid and (x.get("domain") or {}).get("name") == d and x.get("status") in ("waiting", "paid", "delivered", "claimed"):
            return x["ref"]
    return None


def command(q, uid=""):
    """#domaine ... -> a text for him (facts only; he writes his own message from it)
       <names>                         live check + cost + lowest honest price + suggested price
       <words>                         ideas (Cloudflare search), then the free ones checked and priced live
       titulaire <domain> | name | email | phone | street | city | postal | CC [| company]    (or | kinoverse)
       relier <domain> | <site name>   their registered domain -> their Kinoverse site
       suivi                           their domains and where each stands"""
    q = " ".join(str(q or "").split())
    m = re.match(r"(?i)(titulaire|owner|registrant)\s+(\S+)\s*\|?\s*(.*)$", q)
    if m:
        d, rest = _dom(m.group(2)), [x.strip() for x in m.group(3).split("|")]
        ref = _ref_for(uid, d)
        if not ref:
            return "no price card with '| domaine %s' for this person yet - send the card first, then the owner's details" % d
        if rest and rest[0].lower() in ("kinoverse", "kino", "nous", "us"):
            r = registrant(ref, owner="kinoverse")
        else:
            rest += [""] * (9 - len(rest))
            r = registrant(ref, "customer", *rest[:7], state="", org=rest[7])
        return ("owner of %s saved (%s)%s" % (d, r.get("owner"), " - the purchase starts now if it is paid" if r["ok"] else "")) if r["ok"] \
            else "owner details NOT saved: %s - ask only for what is missing" % r["why"]
    m = re.match(r"(?i)(relier|link|connect)\s+(\S+)\s*\|\s*(.+)$", q)
    if m:
        r = link_site(m.group(2), m.group(3).strip(), uid)
        return r.get("how") if r.get("ok") else "cannot link: %s" % r.get("err")
    if re.match(r"(?i)^(suivi|status|statut)$", q):
        return line_for(uid) or "no domain bought for this person"
    if re.match(r"(?i)^(achat|achete|achète|buy)\b", q):
        return ("you do not ask anyone to buy: send the price card with the domain on it - #prix <price> | domain name | type "
                "domain_register | domaine <name>  (add | ans 2 for two years; with a site: | type site_create | domaine <name>). "
                "Once they paid, you buy it yourself, then their DNS and site are set up.")
    names = [x for x in re.split(r"[,\s]+", q) if "." in x]
    try:
        if not names:
            import kino_cf as C
            names = [x["name"] for x in (_reg(uid).domain_ideas(q) if hasattr(_reg(uid), "domain_ideas") else []) if x.get("ok")][:6]
            if not names:
                return "no free idea found for '%s' - invent names yourself and check them" % q[:60]
        rows = price(names, 1, uid)
    except Exception as e:
        return "the live check failed (%s) - say you will check again in a moment" % str(e)[:80]
    out = []
    for x in rows:
        if x.get("ok"):
            out.append("%s: FREE - costs %.2f EUR to buy (%s USD), renewal %s USD/year; lowest honest price %.2f EUR, suggested %.2f EUR "
                       "(1 year, everything included)" % (x["name"], x["cost_eur"], x["usd"], x["renew_usd"], x["floor_eur"], x["suggest_eur"]))
        else:
            out.append("%s: cannot be bought (%s)" % (x["name"], why_text(x.get("why"))))
    return "; ".join(out) or "nothing to check"
