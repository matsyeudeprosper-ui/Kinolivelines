"""
kino_register.py (2026-12-09, owner: "Operation First Revenue" - one commercial register; warm customers before cold ones;
never count an unconfirmed transaction as income; distinguish promised, invoiced, received and net).

Read side: one view over what the engines already keep - kino_prospects.json (sales stages), kino_optout.json (stop /
declined, held answers), kino_deals.json (this file's own store) and kino_income.json (the real-money ledger).
A business that appears several times in the prospects (one record per preview, per scan) is ONE customer: merged by
email, the most advanced stage wins, an opt-out anywhere wins over everything.

Write side, deliberately small and deterministic (no model decides money):
  deal(...)            a proposal with a written scope and price            -> "proposed"   (promised = nothing yet)
  accept(id, words, ref) the customer's own written yes, checked against what they sent  -> "accepted"
  move(id, status)     active / delivered / verified / invoiced / cancelled (after payment: the work only)
  paid(id, proof)      only with a payment reference you can show, for the agreed amount + currency; books the revenue in
                       kino_income as CONFIRMED, one line per payment reference
  reconcile(id, ...)   refunds / lost disputes / chargebacks reverse it once
  complete(id, proof)  the work delivered AND confirmed by the customer (paid is not done)
  expense(id, ...)     real delivery costs; deal_net(id) = the honest money of one deal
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
STATUSES = ("proposed", "accepted", "active", "delivered", "verified", "invoiced", "paid", "refunded", "cancelled")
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
# 2026-12-09 (owner, point 5 "financial and payment reliability"):
#   - accepted only with the customer's OWN written yes (accept(): their message, found in what they really sent us, and the
#     price in writing) - Kino setting a job "agreed" is not a yes
#   - one open card link per deal, even when two calls race (one lock across check + create)
#   - a payment counts only for the agreed amount AND currency; anything else is held and reported, never income
#   - refunds, partial refunds, lost disputes and chargebacks reverse the revenue in kino_income once (reconcile())
#   - one payment reference = one revenue line, whichever path (Whop sync or a manual paid()) comes first
#   - money and work are separate: "paid" says nothing about the work; "work" goes accepted -> active -> delivered ->
#     completed, and completed needs the customer's confirmation (or a verification reference)
#   - real expenses per deal (fees, tax set aside, hosting, cash compute, anything with a proof) -> net per deal
WORK = ("proposed", "accepted", "active", "delivered", "completed")
_PAYLK = __import__("kino_state").xlock("kino_register_pay")     # held across a checkout's check + creation only


def _now():
    return int(time.time())


def _find(D, did):
    return next((d for d in D["deals"] if d["id"] == did), None)


def _hist(x, new):
    x.setdefault("history", []).append([_now(), x.get("status", ""), new])


def deal(name, scope, price, currency="EUR", ref="", fees=0.0, note=""):
    """a written proposal: scope + price. ref = the prospect id or email it belongs to"""
    if not str(scope or "").strip() or float(price) <= 0:
        return {"ok": False, "why": "a deal needs a written scope and a price above zero"}
    with _LK:
        D = _deals()
        did = "d%d" % (int(time.time() * 1000) % 10 ** 10)
        while _find(D, did):
            did = "d%d" % (int(did[1:]) + 1)
        D["deals"].append({"id": did, "name": str(name)[:120], "ref": str(ref)[:120], "scope": str(scope)[:1500],
                           "price": round(float(price), 2), "currency": str(currency).upper()[:3], "fees": round(float(fees), 2),
                           "tax": 0.0, "status": "proposed", "work": "proposed", "history": [[_now(), "", "proposed"]],
                           "note": str(note)[:300]})
        _w(DEALS, D)
    return {"ok": True, "id": did}


# ---- the customer's written yes
def _norm(t):
    return " ".join(str(t or "").lower().split())


def _deal_email(x):
    """the customer's address for this deal (the deal's ref is a prospect id or an email)"""
    r = str(x.get("ref") or "")
    if "@" in r:
        return email.utils.parseaddr(r)[1].lower()
    try:
        import kino_sales as S
        p = S.find(r) or S.find(x.get("name") or "")
        return email.utils.parseaddr(str((p or {}).get("email") or ""))[1].lower()
    except Exception:
        return ""


def _their_messages(addr):
    """what this person really sent us: inbound emails (kino_mail received) and their chat lines (kino_online 'in')"""
    out = []
    M = _j(os.path.join(HERE, "kino_mail.json"), {})
    for m in M.get("received") or []:
        if email.utils.parseaddr(str(m.get("from") or ""))[1].lower() == addr:
            out.append({"source": "email", "ref": str(m.get("id") or ""), "text": str(m.get("subject") or "") + " " + str(m.get("text") or "")})
    P = (_j(os.path.join(HERE, "kino_online.json"), {}).get("people") or {})
    for k in (addr, "mailto:" + addr):
        for s in (P.get(k) or {}).get("said") or []:
            if s.get("dir") == "in":
                out.append({"source": "chat", "ref": "%s@%s" % (k, s.get("t")), "text": str(s.get("text") or "")})
    return out


def _our_offers(addr):
    """what we wrote to this person (the written offer they answered)"""
    M = _j(os.path.join(HERE, "kino_mail.json"), {})
    return [str(m.get("subject") or "") + " " + str(m.get("text") or "") for m in M.get("sent") or []
            if email.utils.parseaddr(str(m.get("to") or ""))[1].lower() == addr]


def _price_in(text, price):
    """the agreed price written in a text ('59', '59.00', '59,00', '59 €')"""
    t = " " + str(text or "").replace(" ", " ") + " "
    p = float(price)
    forms = {("%d" % p) if p == int(p) else None, "%.2f" % p, ("%.2f" % p).replace(".", ",")} - {None}
    import re
    return any(re.search(r"(?<![\d.,])" + re.escape(f) + r"(?![\d]|[.,]\d)", t) for f in forms)


def accept(did_or_who, quote, ref="", scope=None, price=None, currency=None):
    """the customer said yes IN WRITING: quote = their own words (copied from their email or chat), ref = that message's id.
    Checked against what they really sent us; the price must be written by them or in our offer to them; scope / price /
    currency, when given, must be exactly the deal's. Nothing else makes a deal 'accepted'."""
    q = _norm(quote)
    if len(q) < 4:
        return {"ok": False, "why": "copy the customer's own words of acceptance (their message) - a yes needs their writing"}
    D = _deals()
    x = _find(D, did_or_who) or next((d for d in D["deals"] if d["status"] not in ("cancelled",) and (
        d.get("ref") == did_or_who or _norm(d.get("name")) == _norm(did_or_who))), None)
    if not x:
        return {"ok": False, "why": "no deal for %s - record the offer first (job with scope and price)" % did_or_who}
    if x.get("acceptance"):
        return {"ok": True, "id": x["id"], "already": True}
    if price is not None and abs(float(price) - float(x["price"])) > 0.005:
        return {"ok": False, "why": "they accepted %s, the deal says %s - agree ONE price first" % (price, x["price"])}
    if currency and str(currency).upper()[:3] != x["currency"]:
        return {"ok": False, "why": "currency differs from the deal (%s)" % x["currency"]}
    if scope is not None and _norm(scope) != _norm(x["scope"]):
        return {"ok": False, "why": "the scope they accepted is not the deal's scope - update the job's scope first"}
    addr = _deal_email(x)
    if not addr:
        return {"ok": False, "why": "no email known for this customer - their yes cannot be checked"}
    msgs = _their_messages(addr)
    hit = next((m for m in msgs if q in _norm(m["text"]) and (not ref or not m["ref"] or ref in m["ref"] or m["ref"] in ref)), None) \
        or next((m for m in msgs if q in _norm(m["text"])), None)
    if not hit:
        return {"ok": False, "why": "those words are not in any message %s sent us - copy their exact words" % addr}
    in_writing = _price_in(hit["text"], x["price"]) or any(_price_in(o, x["price"]) for o in _our_offers(addr))
    if not in_writing:
        return {"ok": False, "why": "the price %.2f %s is not written in their message nor in our offer to them - send the "
                                    "written offer with the price first" % (x["price"], x["currency"])}
    with _LK:
        D = _deals()
        y = _find(D, x["id"])
        y["acceptance"] = {"t": _now(), "source": hit["source"], "ref": hit["ref"] or str(ref)[:200], "quote": str(quote)[:500],
                           "from": addr, "scope": y["scope"], "price": y["price"], "currency": y["currency"]}
        if RANK.get(y["status"], 0) < RANK["accepted"]:
            _hist(y, "accepted")
            y["status"] = "accepted"
        if WORK.index(y.get("work") or "proposed") < 1:
            y["work"] = "accepted"
        y.pop("missing", None)
        _w(DEALS, D)
    return {"ok": True, "id": x["id"]}


def move(did, status, note=""):
    """work / pipeline steps. 'accepted' only through accept(); 'paid' only through paid(); after payment the WORK still moves
    (paid is money, not the job done)"""
    if status not in STATUSES or status in ("paid", "refunded"):
        return {"ok": False, "why": "unknown status" if status not in STATUSES else "use paid(id, proof) / reconcile()"}
    with _LK:
        D = _deals()
        x = _find(D, did)
        if not x:
            return {"ok": False, "why": "no such deal"}
        if x["status"] in ("cancelled", "refunded"):
            return {"ok": False, "why": "already %s" % x["status"]}
        if status != "cancelled" and not x.get("acceptance"):
            return {"ok": False, "why": "no written acceptance from the customer yet - use accept(deal, their words, message id)"}
        if status == "completed":
            return {"ok": False, "why": "use complete(id, proof) - the customer's confirmation"}
        w = {"accepted": "accepted", "active": "active", "delivered": "delivered", "verified": "delivered"}.get(status)
        if w and WORK.index(w) > WORK.index(x.get("work") or "proposed"):
            x["work"] = w
        if x["status"] == "paid":                  # money stays "paid"; only the work moved
            x["history"].append([_now(), "work", status])
        else:
            _hist(x, status)
            x["status"] = status
        if note:
            x["note"] = (x.get("note", "") + " | " + note)[-600:]
        _w(DEALS, D)
        return {"ok": True}


def complete(did, proof):
    """the work is done AND confirmed: proof = the customer's confirmation (their words / message id) or a verification ref"""
    if not str(proof or "").strip():
        return {"ok": False, "why": "completed needs the customer's confirmation or a verification reference"}
    with _LK:
        D = _deals()
        x = _find(D, did)
        if not x:
            return {"ok": False, "why": "no such deal"}
        if (x.get("work") or "proposed") != "delivered":
            return {"ok": False, "why": "deliver first (work is %s)" % x.get("work")}
        x["work"], x["completed"] = "completed", {"t": _now(), "proof": str(proof)[:300]}
        x["history"].append([_now(), "work", "completed"])
        _w(DEALS, D)
    return {"ok": True}


def _proof_used(proof):
    """one payment reference = one revenue line in the whole register"""
    p = str(proof).strip()
    return next((d["id"] for d in _deals()["deals"] if str(d.get("proof") or "") == p), None)


def paid(did, proof, amount=None, fees=None, tax=None, currency=None):
    """money really arrived: proof = the payment reference (PayPal / Whop / bank). Only for the agreed amount and currency;
    anything else is held (payment_issue) and reported, never income."""
    if not str(proof or "").strip():
        return {"ok": False, "why": "no proof - an unconfirmed payment is never income"}
    with _LK:
        D = _deals()
        x = _find(D, did)
        if not x:
            return {"ok": False, "why": "no such deal"}
        if x["status"] in ("cancelled", "paid", "refunded"):
            return {"ok": False, "why": "already " + x["status"]}
        if not x.get("acceptance"):
            return {"ok": False, "why": "no written acceptance on this deal - a payment for an unagreed price is held"}
        used = next((d["id"] for d in D["deals"] if str(d.get("proof") or "") == str(proof).strip()), None)
        if used:
            return {"ok": False, "why": "this payment reference is already booked (deal %s) - never twice" % used}
        amt = round(float(amount if amount is not None else x["price"]), 2)
        ccy = str(currency or x["currency"]).upper()[:3]
        if abs(amt - float(x["price"])) > 0.01 or ccy != x["currency"]:
            x["payment_issue"] = {"t": _now(), "proof": str(proof)[:120], "amount": amt, "currency": ccy,
                                  "agreed": [x["price"], x["currency"]], "why": "amount/currency differs from the agreed price"}
            _w(DEALS, D)
            return {"ok": False, "why": "held: %.2f %s paid, %.2f %s agreed - not income until it is sorted out" % (
                amt, ccy, x["price"], x["currency"])}
        if fees is not None:
            x["fees"] = round(float(fees), 2)
        if tax is not None:
            x["tax"] = round(float(tax), 2)
        _hist(x, "paid")
        x["status"], x["paid_amount"], x["proof"], x["paid_t"] = "paid", amt, str(proof).strip()[:120], _now()
        x.pop("payment_issue", None)
        _w(DEALS, D)
    import kino_income as KI
    KI.book("revenue", amt, x["currency"], src="client", ref="deal:" + did, real=True, status="confirmed", note=x["name"])
    if x.get("fees"):
        KI.book("expense", x["fees"], x["currency"], src="payment fee", ref="fee:" + did, real=True, status="confirmed")
    return {"ok": True}


def _booked_revenue(did):
    import kino_income as KI
    return round(sum(float(e["amount"]) for e in KI._j()["ledger"] if e.get("kind") == "revenue" and e.get("real")
                     and e.get("status") == "confirmed" and (e.get("ref") == "deal:" + did or str(e.get("ref") or "").startswith("deal:%s:" % did))), 2)


def reconcile(did, refunded=0.0, lost=False, disputed=False, why=""):
    """refund / partial refund / lost dispute / chargeback -> the deal's revenue in kino_income goes down to what is really
    kept, ONCE (a delta line; called again with the same facts it books nothing). disputed = open dispute: money at risk,
    flagged, not reversed until lost."""
    with _LK:
        D = _deals()
        x = _find(D, did)
        if not x or x["status"] not in ("paid", "refunded"):
            return {"ok": False, "why": "no paid deal %s" % did}
        target = 0.0 if lost else max(0.0, round(float(x.get("paid_amount") or 0) - float(refunded or 0), 2))
        x["refunded"] = round(float(x.get("paid_amount") or 0) - target, 2)
        x["disputed"] = bool(disputed and not lost)
        if target <= 0.005 and x["status"] != "refunded":
            _hist(x, "refunded")
            x["status"] = "refunded"
        _w(DEALS, D)
    have = _booked_revenue(did)
    delta = round(target - have, 2)
    if abs(delta) < 0.005:
        return {"ok": True, "booked": 0.0}
    import kino_income as KI
    KI.book("revenue", delta, x["currency"], src="client", ref="deal:%s:adj:%.2f" % (did, target), real=True,
            status="confirmed", note=("reversal: " + (why or ("lost dispute" if lost else "refund")))[:200])
    return {"ok": True, "booked": delta}


# ---- real expenses of a deal
def expense(did, kind, amount, currency=None, proof="", note=""):
    """a real cost of delivering this deal (hosting, a domain, a paid tool, a helper...) - with what shows it was paid"""
    if float(amount) <= 0:
        return {"ok": False, "why": "amount above zero"}
    with _LK:
        D = _deals()
        x = _find(D, did)
        if not x:
            return {"ok": False, "why": "no such deal"}
        L = x.setdefault("expenses", [])
        n = len(L)
        L.append({"t": _now(), "kind": str(kind)[:40], "amount": round(float(amount), 2),
                  "currency": str(currency or x["currency"]).upper()[:3], "proof": str(proof)[:120], "note": str(note)[:200]})
        _w(DEALS, D)
    import kino_income as KI
    KI.book("expense", float(amount), str(currency or x["currency"]).upper()[:3], src=str(kind)[:40], ref="exp:%s:%d" % (did, n),
            real=True, status="confirmed", note=("%s %s" % (x["name"], note))[:200])
    return {"ok": True}


def compute_cost(did):
    """model cost of this deal's work: cost lines whose job names the deal (or its prospect). cash = real money (API),
    plan = an estimate on the subscription (shown, never booked as an expense)"""
    D = _deals()
    x = _find(D, did)
    if not x:
        return {"cash_usd": 0.0, "plan_usd": 0.0, "lines": 0}
    keys = {k for k in (x["id"], str(x.get("ref") or "")) if k}
    cash = plan = 0.0
    n = 0
    try:
        with open(os.path.join(HERE, "brain_costs.jsonl"), "rb") as f:
            for raw in f:
                if b'"job"' not in raw:
                    continue
                try:
                    j = json.loads(raw.decode("utf-8", "replace"))
                except Exception:
                    continue
                if not any(k in str(j.get("job") or "").split(",") for k in keys):
                    continue
                u = float(j.get("usd") or 0)
                n += 1
                if j.get("api") or str(j.get("m") or "").startswith("openai:"):
                    cash += u
                elif str(j.get("m") or "") in ("sonnet", "opus", "haiku"):
                    plan += u
    except Exception:
        pass
    return {"cash_usd": round(cash, 4), "plan_usd": round(plan, 4), "lines": n}


def book_compute(did):
    """books the deal's NEW real-money compute (API) as an expense, once per cent"""
    c = compute_cost(did)
    with _LK:
        D = _deals()
        x = _find(D, did)
        if not x:
            return 0.0
        delta = round(c["cash_usd"] - float(x.get("compute_booked_usd") or 0), 2)
        if delta < 0.01:
            return 0.0
        x["compute_booked_usd"] = round(float(x.get("compute_booked_usd") or 0) + delta, 2)
        _w(DEALS, D)
    import kino_income as KI
    KI.book("expense", delta, "USD", src="compute", ref="compute:%s:%.2f" % (did, x["compute_booked_usd"]), real=True,
            status="confirmed", note=x["name"])
    return delta


def deal_net(did):
    """one deal's honest money (USD): kept revenue - fees - tax set aside - expenses - real compute; plan estimate apart"""
    import kino_income as KI
    x = _find(_deals(), did)
    if not x:
        return None
    u = lambda a, c=None: KI.to_usd(a, c or x["currency"]) or 0.0
    kept = u(_booked_revenue(did)) if x["status"] in ("paid", "refunded") else 0.0
    fees = u(x.get("fees") or 0) if x["status"] in ("paid", "refunded") else 0.0
    tax = u(x.get("tax") or 0) if x["status"] == "paid" else 0.0
    exp = sum(u(e["amount"], e["currency"]) for e in x.get("expenses") or [])
    cc = compute_cost(did)
    return {"received_usd": round(kept, 2), "fees_usd": round(fees, 2), "tax_usd": round(tax, 2), "expenses_usd": round(exp, 2),
            "compute_cash_usd": round(cc["cash_usd"], 2), "compute_plan_estimate_usd": round(cc["plan_usd"], 2),
            "net_usd": round(kept - fees - tax - exp - cc["cash_usd"], 2), "work": x.get("work"), "money": x["status"]}


# ------------------------------------------------------------------------------------------------ jobs -> deals -> Whop
# 2026-12-09 (owner: "Whop" = the payment link a client gets). The won job (kino_sales.job) is the deal; the card link is a
# private, single-purchase Whop checkout for exactly the agreed price; only Whop's own re-read payment marks the deal paid.
JOB_TO_DEAL = {"agreed": "accepted", "deposit_paid": "accepted", "in_progress": "active", "in_review": "active",
               "delivered": "delivered", "paid": "delivered", "closed": "delivered", "cancelled": "cancelled"}
RANK = {"proposed": 0, "accepted": 1, "active": 2, "delivered": 3, "verified": 4, "invoiced": 5, "paid": 6, "refunded": 6}
MISSING_YES = ("waiting for the customer's WRITTEN yes to this scope and price: when they agree, call accept with their own "
               "words and the message id")


def _price(v):
    try:
        return round(float(str(v).replace(",", ".").replace("EUR", "").replace("€", "").strip()), 2)
    except Exception:
        return 0.0


def sync_jobs():
    """every job with a written scope and a price has its deal (ref = the prospect id). Kino marking the job 'agreed' makes a
    PROPOSED deal that says what is missing - it becomes accepted only through accept() (the customer's written yes). The deal
    follows the job forward, never backward; a job marked 'paid' by Kino is NOT a payment (only paid(proof) is)"""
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
                while _find(D, did):
                    did = "d%d" % (int(did[1:]) + 1)
                D["deals"].append({"id": did, "name": str(p.get("name"))[:120], "ref": p["id"], "scope": str(jb["scope"])[:1500],
                                   "price": amt, "currency": (jb.get("currency") or "EUR").upper()[:3], "fees": 0.0, "tax": 0.0,
                                   "status": "proposed", "work": "proposed", "missing": MISSING_YES,
                                   "history": [[_now(), "", "proposed"]], "note": "from the job"})
                made += 1
            elif x["status"] not in ("paid", "refunded"):
                if not x.get("acceptance"):
                    if x.get("price") != amt or _norm(x.get("scope")) != _norm(jb["scope"]):
                        x["price"], x["scope"] = amt, str(jb["scope"])[:1500]   # the offer may still move before their yes
                    x["missing"] = MISSING_YES
                    if want == "cancelled":
                        _hist(x, "cancelled")
                        x["status"] = "cancelled"
                elif want == "cancelled" or RANK.get(want, 0) > RANK.get(x["status"], 0):
                    _hist(x, want)
                    x["status"] = want
                    if want in WORK and WORK.index(want) > WORK.index(x.get("work") or "proposed"):
                        x["work"] = want
            elif x["status"] == "paid" and want in WORK and WORK.index(want) > WORK.index(x.get("work") or "proposed") \
                    and WORK.index(want) <= WORK.index("delivered"):
                x["work"] = want                        # after the money: the work keeps moving
            _w(DEALS, D)
    return made


def pay_link(who):
    """-> {"ok", "url", "price", "currency"} : the client's card link (Whop) for the agreed price of their won job.
    One open link per deal: the check and the creation are under one lock, so two calls at once give the same link."""
    import kino_sales as S
    p = S.find(who)
    if not p:
        return {"ok": False, "why": "no prospect called %s" % who}
    sync_jobs()
    with _PAYLK:
        x = next((d for d in _deals()["deals"] if d.get("ref") == p["id"] and d["status"] not in ("cancelled",)), None)
        if not x:
            return {"ok": False, "why": "no job yet: record it first with job (who, scope, price) - after the client agreed scope "
                                        "AND price in writing"}
        if x["status"] in ("paid", "refunded"):
            return {"ok": False, "why": "already paid (%s) - never a second payment" % x.get("proof")}
        if not x.get("acceptance"):
            return {"ok": False, "why": "no written yes from the customer on this scope and price yet - " + MISSING_YES}
        if x.get("pay_url") and x.get("checkout") and abs(float(x.get("link_price") or x["price"]) - float(x["price"])) < 0.005:
            return {"ok": True, "url": x["pay_url"], "price": x["price"], "currency": x["currency"], "reused": True}
        import kino_whop as KW
        r = KW.checkout_ref("deal:" + x["id"], x["price"], x["currency"].lower(), title=("Kinoverse - %s" % x["name"])[:80],
                            local={"prospect": p["id"], "deal": x["id"], "name": x["name"]})
        if not r.get("ok"):
            return {"ok": False, "why": r.get("err") or "no link"}
        with _LK:
            D = _deals()
            y = _find(D, x["id"])
            y["pay_url"], y["checkout"], y["link_price"] = r["url"], r["id"], y["price"]
            if y["status"] != "invoiced":
                _hist(y, "invoiced")
                y["before_invoice"], y["status"] = y["status"], "invoiced"
            _w(DEALS, D)
    return {"ok": True, "url": r["url"], "price": x["price"], "currency": x["currency"]}


def _lost(p):
    s = (str(p.get("status") or "") + " " + str(p.get("substatus") or "")).lower()
    return "dispute_lost" in s or "chargeback" in s or ("refunded" in s and "partial" not in s and not float(p.get("refunded") or 0))


def sync_payments():
    """Whop payments re-read and matched by kino_whop (production only): paid -> the deal is paid (Whop id as proof);
    a mismatch is held and reported; refunds / disputes / chargebacks reconcile the revenue once"""
    try:
        import kino_whop as KW
        pays = [p for p in KW._load("production")["payments"] if str(p.get("mission") or "").startswith("deal:")]
    except Exception:
        return 0
    n = 0
    for p in pays:
        did = p["mission"][5:]
        x = _find(_deals(), did)
        if not x:
            continue
        st = str(p.get("status") or "")
        if st == "mismatch":
            if not x.get("payment_issue"):
                with _LK:
                    D = _deals()
                    y = _find(D, did)
                    y["payment_issue"] = {"t": _now(), "proof": "whop:" + str(p["id"]), "amount": p.get("gross"),
                                          "currency": str(p.get("currency") or "").upper(), "agreed": [y["price"], y["currency"]],
                                          "why": "Whop charged an amount/currency that is not the agreed price"}
                    _w(DEALS, D)
            continue
        if x["status"] not in ("paid", "refunded") and st == "paid":
            gross, tax = float(p.get("gross") or 0), float(p.get("tax") or 0)
            if paid(did, "whop:" + str(p["id"]), amount=gross, fees=p.get("fees") or 0, tax=tax,
                    currency=str(p.get("currency") or x["currency"])).get("ok"):
                n += 1
                try:
                    import kino_sales as S
                    S.job(x["ref"], status="paid" if x.get("before_invoice") == "delivered" else "deposit_paid",
                          note="PAID by card on Whop (%s %s, payment %s) - confirmed by Whop. The work still has to be "
                               "delivered and confirmed." % (p.get("gross"), x["currency"], p["id"]))
                except Exception:
                    pass
            x = _find(_deals(), did)
        if x["status"] in ("paid", "refunded") and str(x.get("proof") or "") == "whop:" + str(p["id"]):
            wf = round(float(p.get("fees") or 0), 2)
            if wf and abs(wf - float(x.get("fees") or 0)) >= 0.01:     # Whop's real fee (the payment was booked another way first)
                with _LK:
                    D = _deals()
                    y = _find(D, did)
                    old_f, y["fees"] = float(y.get("fees") or 0), wf
                    _w(DEALS, D)
                import kino_income as KI
                KI.book("expense", round(wf - old_f, 2), x["currency"], src="payment fee", ref="fee:%s:%.2f" % (did, wf),
                        real=True, status="confirmed")
            sub = str(p.get("substatus") or "").lower()
            reconcile(did, refunded=float(p.get("refunded") or 0), lost=_lost(p),
                      disputed=("dispute" in sub or "dispute" in st) and not _lost(p), why=sub or st)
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
    promised = sum(u(x, x["price"]) for x in D if x["status"] in ("accepted", "active", "delivered", "verified") and x.get("acceptance"))
    invoiced = sum(u(x, x["price"]) for x in D if x["status"] == "invoiced")
    t = KI.totals()
    tax = sum(u(x, x.get("tax") or 0) for x in D if x["status"] == "paid")
    return {"promised_usd": round(promised, 2), "invoiced_usd": round(invoiced, 2), "received_usd": t["gross"],
            "expenses_usd": t["expenses"], "tax_set_aside_usd": round(tax, 2), "net_usd": round(t["net"] - tax, 2),
            "pending_unconfirmed_usd": t["pending"],
            "held_payments_usd": round(sum(u(x, x["payment_issue"].get("amount") or 0) for x in D if x.get("payment_issue")), 2),
            "disputed_usd": round(sum(u(x, x.get("paid_amount") or 0) for x in D if x.get("disputed")), 2),
            "paid_work_not_completed": sum(1 for x in D if x["status"] == "paid" and x.get("work") != "completed")}


def register(now=None):
    rows = customers(now)
    D = _deals()["deals"]
    by = {b: [] for b in BUCKETS}
    for r in rows.values():
        if r["bucket"]:
            by[r["bucket"]].append(r)
    for x in D:                                   # deals put the customer in the stage the money is at
        b = {"proposed": "proposals", "accepted": "accepted", "active": "active", "delivered": "active",
             "verified": "active", "invoiced": "payments", "paid": "completed", "refunded": "declined_optout",
             "cancelled": "declined_optout"}[x["status"]]
        if x["status"] == "paid" and x.get("work") != "completed":
            b = "active"                          # paid is money, not the job done: the work is still owed
        by[b].append({"name": x["name"], "deal": x["id"], "status": x["status"], "work": x.get("work"), "price": x["price"],
                      "currency": x["currency"]})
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
    owed = [x for x in _deals()["deals"] if x["status"] == "paid" and x.get("work") != "completed"]
    if owed:
        line += " PAID, work still owed (deliver, then their confirmation): " + " | ".join("%s (%s)" % (x["name"], x.get("work")) for x in owed) + "."
    nyes = [x for x in _deals()["deals"] if x["status"] == "proposed" and x.get("missing")]
    if nyes:
        line += " Offers waiting for their written yes: " + " | ".join("%s %.2f %s" % (x["name"], x["price"], x["currency"]) for x in nyes) + "."
    iss = [x for x in _deals()["deals"] if x.get("payment_issue") or x.get("disputed")]
    if iss:
        line += " PAYMENT PROBLEM (held, not income - tell the owner): " + " | ".join(
            "%s: %s" % (x["name"], (x.get("payment_issue") or {}).get("why") or "open dispute") for x in iss) + "."
    line += (" Money: promised %.2f USD, invoiced %.2f, RECEIVED %.2f, net %.2f. Only received money is income; a 'yes' "
             "is not a payment." % (m["promised_usd"], m["invoiced_usd"], m["received_usd"], m["net_usd"]))
    return line


def public_summary(now=None):
    """numbers only - no names, no emails (for the public repo)"""
    return {"t": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "register": counts(now), "money": money(),
            "deals": {s: sum(1 for x in _deals()["deals"] if x["status"] == s) for s in STATUSES}}
