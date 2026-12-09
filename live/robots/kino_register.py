"""
kino_register.py (2026-12-09, owner: "Operation First Revenue" - one commercial register; warm customers before cold ones;
never count an unconfirmed transaction as income; distinguish promised, invoiced, received and net).

Read side: one view over what the engines already keep - kino_prospects.json (sales stages), kino_optout.json (stop /
declined, held answers), kino_deals.json (this file's own store) and kino_income.json (the real-money ledger).
A business that appears several times in the prospects (one record per preview, per scan) is ONE customer: merged by
email, the most advanced stage wins, an opt-out anywhere wins over everything.

Write side, deliberately small and deterministic (no model decides money):
  deal(...)            a proposal with a written scope and price            -> "proposed"   (promised = nothing yet)
  move(id, status)     accepted / active / delivered / verified / invoiced / cancelled
  paid(id, proof)      only with a payment reference you can show; books the revenue in kino_income as CONFIRMED
Promised  = accepted + active + delivered + verified (agreed, not yet billed)
Invoiced  = invoiced, not yet paid
Received  = kino_income confirmed revenue (the only money that counts)
Net       = received - expenses - fees - tax set aside
Store: kino_deals.json
"""
import email.utils
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DEALS = os.path.join(HERE, "kino_deals.json")
_LK = __import__("kino_state").xlock("kino_register")
STATUSES = ("proposed", "accepted", "active", "delivered", "verified", "invoiced", "paid", "cancelled")
ORDER = ("found", "checked", "preview", "contacted", "opened", "followed_up", "replied", "quoted", "won", "delivered", "lost")
BUCKETS = ("enquiries", "interested", "negotiations", "proposals", "awaiting_reply", "accepted", "active", "payments",
           "completed", "declined_optout")
WARM = ("replied", "quoted", "won", "delivered")
COLD_DAYS = 45                       # written to 45+ days ago and no answer: no longer awaiting


def _j(p, d):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return d


def _w(p, d):
    json.dump(d, open(p + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(p + ".tmp", p)


def _deals():
    return _j(DEALS, {"deals": []})


# ------------------------------------------------------------------------------------------------ deals (write side)
def deal(name, scope, price, currency="EUR", ref="", fees=0.0, note=""):
    """a written proposal: scope + price. ref = the prospect id or email it belongs to"""
    if not str(scope or "").strip() or float(price) <= 0:
        return {"ok": False, "why": "a deal needs a written scope and a price above zero"}
    with _LK:
        D = _deals()
        did = "d%d" % (int(time.time() * 1000) % 10 ** 10)
        D["deals"].append({"id": did, "name": str(name)[:120], "ref": str(ref)[:120], "scope": str(scope)[:1500],
                           "price": round(float(price), 2), "currency": currency, "fees": round(float(fees), 2), "tax": 0.0,
                           "status": "proposed", "history": [[int(time.time()), "", "proposed"]], "note": str(note)[:300]})
        _w(DEALS, D)
    return {"ok": True, "id": did}


def move(did, status, note=""):
    if status not in STATUSES or status == "paid":
        return {"ok": False, "why": "unknown status" if status not in STATUSES else "use paid(id, proof)"}
    with _LK:
        D = _deals()
        for x in D["deals"]:
            if x["id"] == did:
                if x["status"] in ("paid", "cancelled"):
                    return {"ok": False, "why": "already %s" % x["status"]}
                x["history"].append([int(time.time()), x["status"], status])
                x["status"] = status
                if note:
                    x["note"] = (x.get("note", "") + " | " + note)[-600:]
                _w(DEALS, D)
                return {"ok": True}
    return {"ok": False, "why": "no such deal"}


def paid(did, proof, amount=None, fees=None, tax=None):
    """money really arrived: proof = the payment reference (PayPal / Whop / bank). Nothing else makes revenue."""
    if not str(proof or "").strip():
        return {"ok": False, "why": "no proof - an unconfirmed payment is never income"}
    with _LK:
        D = _deals()
        x = next((d for d in D["deals"] if d["id"] == did), None)
        if not x:
            return {"ok": False, "why": "no such deal"}
        if x["status"] in ("cancelled", "paid"):
            return {"ok": False, "why": "already " + x["status"]}
        amt = round(float(amount if amount is not None else x["price"]), 2)
        if fees is not None:
            x["fees"] = round(float(fees), 2)
        if tax is not None:
            x["tax"] = round(float(tax), 2)
        x["history"].append([int(time.time()), x["status"], "paid"])
        x["status"], x["paid_amount"], x["proof"] = "paid", amt, str(proof)[:120]
        _w(DEALS, D)
    import kino_income as KI
    KI.book("revenue", amt, x["currency"], src="client", ref="deal:" + did, real=True, status="confirmed", note=x["name"])
    if x.get("fees"):
        KI.book("expense", x["fees"], x["currency"], src="payment fee", ref="fee:" + did, real=True, status="confirmed")
    return {"ok": True}


# ------------------------------------------------------------------------------------------------ jobs -> deals -> Whop
# 2026-12-09 (owner: "Whop" = the payment link a client gets). The won job (kino_sales.job) is the deal; the card link is a
# private, single-purchase Whop checkout for exactly the agreed price; only Whop's own re-read payment marks the deal paid.
JOB_TO_DEAL = {"agreed": "accepted", "deposit_paid": "accepted", "in_progress": "active", "in_review": "active",
               "delivered": "delivered", "paid": "delivered", "closed": "delivered", "cancelled": "cancelled"}
RANK = {"proposed": 0, "accepted": 1, "active": 2, "delivered": 3, "verified": 4, "invoiced": 5, "paid": 6}


def _price(v):
    try:
        return round(float(str(v).replace(",", ".").replace("EUR", "").replace("€", "").strip()), 2)
    except Exception:
        return 0.0


def sync_jobs():
    """every won job with a written scope and a price has its deal (ref = the prospect id); the deal follows the job forward,
    never backward, and a job marked 'paid' by Kino is NOT a payment (only paid(proof) is)"""
    import kino_sales as S
    items = _j(S.STORE, {"items": []}).get("items") or []
    made = 0
    for p in items:
        jb = p.get("job") or {}
        amt = _price(jb.get("price"))
        if amt <= 0 or not str(jb.get("scope") or "").strip():
            continue
        want = JOB_TO_DEAL.get(jb.get("status") or "agreed", "accepted")
        with _LK:
            D = _deals()
            x = next((d for d in D["deals"] if d.get("ref") == p["id"] and d["status"] not in ("cancelled",)), None)
            if x is None:
                if want == "cancelled":
                    continue
                did = "d%d" % (int(time.time() * 1000) % 10 ** 10 + made)
                D["deals"].append({"id": did, "name": str(p.get("name"))[:120], "ref": p["id"], "scope": str(jb["scope"])[:1500],
                                   "price": amt, "currency": (jb.get("currency") or "EUR").upper()[:3], "fees": 0.0, "tax": 0.0,
                                   "status": want, "history": [[int(time.time()), "", want]], "note": "from the won job"})
                made += 1
            elif x["status"] != "paid":
                if x["status"] in ("proposed", "accepted") and x.get("price") != amt and not x.get("pay_url"):
                    x["price"] = amt                        # the agreed price may still move before a link exists
                if want == "cancelled" or RANK.get(want, 0) > RANK.get(x["status"], 0):
                    x["history"].append([int(time.time()), x["status"], want])
                    x["status"] = want
            _w(DEALS, D)
    return made


def pay_link(who):
    """-> {"ok", "url", "price", "currency"} : the client's card link (Whop) for the agreed price of their won job"""
    import kino_sales as S
    p = S.find(who)
    if not p:
        return {"ok": False, "why": "no prospect called %s" % who}
    sync_jobs()
    x = next((d for d in _deals()["deals"] if d.get("ref") == p["id"] and d["status"] not in ("cancelled",)), None)
    if not x:
        return {"ok": False, "why": "no agreed job yet: record it first with job (who, scope, price, status agreed) - only "
                                    "after the client agreed scope AND price in writing"}
    if x["status"] == "paid":
        return {"ok": False, "why": "already paid (%s) - never a second payment" % x.get("proof")}
    import kino_whop as KW
    r = KW.checkout_ref("deal:" + x["id"], x["price"], x["currency"].lower(), title=("Kinoverse - %s" % x["name"])[:80],
                        local={"prospect": p["id"], "deal": x["id"], "name": x["name"]})
    if not r.get("ok"):
        return {"ok": False, "why": r.get("err") or "no link"}
    with _LK:
        D = _deals()
        y = next(d for d in D["deals"] if d["id"] == x["id"])
        y["pay_url"], y["checkout"] = r["url"], r["id"]
        if y["status"] != "invoiced":
            y["history"].append([int(time.time()), y["status"], "invoiced"])
            y["before_invoice"], y["status"] = y["status"], "invoiced"
        _w(DEALS, D)
    return {"ok": True, "url": r["url"], "price": x["price"], "currency": x["currency"]}


def sync_payments():
    """Whop payments re-read and matched by kino_whop (production only) -> the deal is paid, with the Whop id as proof"""
    try:
        import kino_whop as KW
        pays = [p for p in KW._load("production")["payments"] if str(p.get("mission") or "").startswith("deal:")]
    except Exception:
        return 0
    n = 0
    for p in pays:
        if p.get("status") != "paid":
            continue
        did = p["mission"][5:]
        x = next((d for d in _deals()["deals"] if d["id"] == did), None)
        if not x or x["status"] == "paid":
            continue
        if paid(did, "whop:" + str(p["id"]), amount=p.get("gross"), fees=p.get("fees") or 0, tax=p.get("tax") or 0).get("ok"):
            n += 1
            try:
                import kino_sales as S
                S.job(x["ref"], status="paid" if x.get("before_invoice") == "delivered" else "deposit_paid",
                      note="PAID by card on Whop (%s %s, payment %s) - confirmed by Whop" % (p.get("gross"), x["currency"], p["id"]))
            except Exception:
                pass
    return n


# ------------------------------------------------------------------------------------------------ register (read side)
def customers(now=None):
    """one row per business (merged by email, else by name)"""
    import kino_sales as S
    now = now or time.time()
    items = _j(S.STORE, {"items": []}).get("items") or []
    O = _j(S.OPTOUT, {"emails": [], "domains": []})
    held = {h.get("a") for h in O.get("held") or []}
    rows = {}
    nm = lambda p: " ".join(str(p.get("name") or "").lower().split())
    by_name = {}                                  # a record without email (a preview, a scan) joins the same-named business
    for p in items:
        em = email.utils.parseaddr(str(p.get("email") or ""))[1].lower()
        if em:
            by_name.setdefault(nm(p), em)
    _last = lambda p: max([float(h[0]) for h in p.get("history") or [] if h] + [float(p.get("t") or 0)])
    for p in sorted(items, key=_last):            # oldest first: the newest record's notes end the merged notes
        em = email.utils.parseaddr(str(p.get("email") or ""))[1].lower()
        k = em or by_name.get(nm(p)) or "name:" + nm(p)
        last = max([float(h[0]) for h in p.get("history") or [] if h] + [float(p.get("t") or 0)])
        st = p.get("stage") or "found"
        r = rows.setdefault(k, {"name": p.get("name"), "email": k if "@" in k else "", "ids": [], "stage": "found", "last": 0, "notes": "",
                                "country": p.get("country"), "lost_by": []})
        r["ids"].append(p.get("id"))
        r["last"] = max(r["last"], last)
        if st == "lost":
            r["lost_by"].append(p.get("id"))
        elif st in ORDER and ORDER.index(st) > ORDER.index(r["stage"]):
            r["stage"] = st
        if p.get("notes"):
            r["notes"] = (r["notes"] + " | " + p["notes"])[-900:]
    for k, r in rows.items():
        opted = bool(r["email"]) and (r["email"] in O["emails"] or r["email"].split("@")[-1] in O["domains"])
        r["optout"] = opted
        r["held"] = r["email"] in held
        if opted:
            r["bucket"] = "declined_optout"
        elif r["held"]:
            r["bucket"] = "interested"            # an answer we could not read yet: treated as warm, nothing sent meanwhile
        elif r["stage"] == "quoted":
            r["bucket"] = "proposals"
        elif r["stage"] == "replied":
            r["bucket"] = "interested"
        elif r["stage"] in ("won", "delivered"):
            r["bucket"] = "completed" if r["stage"] == "delivered" else "accepted"
        elif r["stage"] in ("contacted", "opened", "followed_up") and now - r["last"] < COLD_DAYS * 86400:
            r["bucket"] = "awaiting_reply"
        elif r["lost_by"] and r["stage"] in ("found", "checked", "preview"):
            r["bucket"] = "declined_optout"
        else:
            r["bucket"] = None                    # not in the commercial conversation (found / prepared / gone cold)
    return rows


def money():
    import kino_income as KI
    D = _deals()["deals"]
    u = lambda x, a: KI.to_usd(a, x.get("currency", "EUR")) or 0.0
    promised = sum(u(x, x["price"]) for x in D if x["status"] in ("accepted", "active", "delivered", "verified"))
    invoiced = sum(u(x, x["price"]) for x in D if x["status"] == "invoiced")
    t = KI.totals()
    tax = sum(u(x, x.get("tax") or 0) for x in D if x["status"] == "paid")
    return {"promised_usd": round(promised, 2), "invoiced_usd": round(invoiced, 2), "received_usd": t["gross"],
            "expenses_usd": t["expenses"], "tax_set_aside_usd": round(tax, 2), "net_usd": round(t["net"] - tax, 2),
            "pending_unconfirmed_usd": t["pending"]}


def register(now=None):
    rows = customers(now)
    D = _deals()["deals"]
    by = {b: [] for b in BUCKETS}
    for r in rows.values():
        if r["bucket"]:
            by[r["bucket"]].append(r)
    for x in D:                                   # deals put the customer in the stage the money is at
        b = {"proposed": "proposals", "accepted": "accepted", "active": "active", "delivered": "active",
             "verified": "active", "invoiced": "payments", "paid": "completed", "cancelled": "declined_optout"}[x["status"]]
        by[b].append({"name": x["name"], "deal": x["id"], "status": x["status"], "price": x["price"], "currency": x["currency"]})
    return by


def warm(n=10, now=None):
    """the customers to answer first: they spoke to us; most recent first"""
    rows = [r for r in customers(now).values() if r["bucket"] in ("interested", "proposals", "negotiations", "accepted")]
    return sorted(rows, key=lambda r: -r["last"])[:n]


def counts(now=None):
    by = register(now)
    return {b: len(v) for b, v in by.items()}


def block():
    """for the owner's chat: warm customers first, then the money in its four honest stages"""
    try:
        w = warm(5)
        m = money()
        c = counts()
    except Exception:
        return ""
    line = "YOUR COMMERCIAL REGISTER (warm customers before any new cold prospect): " + ", ".join(
        "%s %d" % (k.replace("_", " "), v) for k, v in c.items() if v) + "."
    if w:
        line += " Answer first: " + " | ".join("%s (%s, last move %s)" % (
            r["name"], r["bucket"], time.strftime("%d/%m", time.gmtime(r["last"]))) for r in w) + "."
    inv = [x for x in _deals()["deals"] if x["status"] == "invoiced"]
    if inv:
        line += " Waiting for payment (card link sent): " + " | ".join("%s %.2f %s" % (x["name"], x["price"], x["currency"]) for x in inv) + "."
    line += (" Money: promised %.2f USD, invoiced %.2f, RECEIVED %.2f, net %.2f. Only received money is income; a 'yes' "
             "is not a payment." % (m["promised_usd"], m["invoiced_usd"], m["received_usd"], m["net_usd"]))
    return line


def public_summary(now=None):
    """numbers only - no names, no emails (for the public repo)"""
    return {"t": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "register": counts(now), "money": money(),
            "deals": {s: sum(1 for x in _deals()["deals"] if x["status"] == s) for s in STATUSES}}
