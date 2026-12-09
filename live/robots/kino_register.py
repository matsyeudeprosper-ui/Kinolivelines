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

2026-12-09 (owner points 6 + 7) - evidence, not assertions:
  offers       every written offer is a VERSIONED record (offer id + version, scope hash, price, currency, sent time, message,
               channel, recipient). A material change (price / currency / scope) = a new version and voids an earlier yes.
  accept       needs a message FROM the customer's own address, written AFTER that offer version was sent, that explicitly
               agrees (meaning read by a model; identity, time and version by code). An older "yes" never accepts a newer offer.
  complete     needs the customer's confirmation written after the delivery, or the delivered address answering live now.
  paid         needs a platform record (Whop payment for this deal) or an owner-confirmed manual entry (owner_paid) - a free
               proof string is not evidence.
  payouts      kino_payouts.json: per platform (bountyhub, whop, paypal, bank) due / pending / paid / failed / disputed /
               withdrawn, gross, fees, net, outstanding, disputes, withdrawals. Income only from a platform-verified record
               (api / webhook) or an owner-confirmed entry, once per reference.
"""
import email.utils
import hashlib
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
    for i in range(5):
        try:
            with open(p, encoding="utf-8") as f:      # closed at once: on Windows an open reader blocks the writer's replace
                return json.load(f)
        except PermissionError:                       # the file is being replaced this very moment: read again
            time.sleep(0.03 * (i + 1))
        except Exception:
            return d
    return d


def _w(p, d):
    tmp = "%s.%d.%d.tmp" % (p, os.getpid(), __import__("threading").get_ident())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    for i in range(5):                                # a reader in another process may hold it for a moment
        try:
            os.replace(tmp, p)
            return
        except PermissionError:
            time.sleep(0.05 * (i + 1))
    os.replace(tmp, p)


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


def _f(v):
    try:
        return float(v)
    except Exception:
        return 0.0


def _mail_time(m):
    """when a message was WRITTEN: its Date header when readable, never later than when we received it"""
    got = _f(m.get("t"))
    try:
        w = email.utils.parsedate_to_datetime(str(m.get("date"))).timestamp()
    except Exception:
        w = 0.0
    return min(w, got) if (w and got) else (w or got)


def _their_messages(addr):
    """what this person really sent us: inbound emails (kino_mail received) and their chat lines (kino_online 'in'),
    each with the time it was written (t)"""
    out = []
    M = _j(os.path.join(HERE, "kino_mail.json"), {})
    for m in M.get("received") or []:
        if email.utils.parseaddr(str(m.get("from") or ""))[1].lower() == addr:
            out.append({"source": "email", "ref": str(m.get("id") or ""), "t": _mail_time(m), "subject": str(m.get("subject") or ""),
                        "text": str(m.get("subject") or "") + " " + str(m.get("text") or ""), "body": str(m.get("text") or "")})
    P = (_j(os.path.join(HERE, "kino_online.json"), {}).get("people") or {})
    for k in (addr, "mailto:" + addr):
        for s in (P.get(k) or {}).get("said") or []:
            if s.get("dir") == "in":
                out.append({"source": "chat", "ref": "%s@%s" % (k, s.get("t")), "t": _f(s.get("t")), "subject": "",
                            "text": str(s.get("text") or ""), "body": str(s.get("text") or "")})
    return sorted(out, key=lambda m: m["t"])


OWN_ADDRS = ("kino@kinoverseai.com",)


def _own_words(text):
    """their own words in a reply - without the quoted history under it (lines starting with '>', and everything from the
    quoted header that names our own address)"""
    keep = []
    for ln in str(text or "").splitlines():
        if ln.lstrip().startswith(">"):
            break
        keep.append(ln)
    t = "\n".join(keep)
    low = t.lower()
    cut = min([i for i in (low.find(a) for a in OWN_ADDRS) if i >= 0] or [len(t)])
    return t[:cut]


# ---- offers: exactly what was put in front of the customer, versioned (2026-12-09, owner point 6)
def scope_hash(scope):
    return hashlib.sha256(_norm(scope).encode("utf-8")).hexdigest()[:16]


def _offers(D, key):
    return sorted((o for o in D.get("offers") or [] if o.get("key") == key), key=lambda o: o["v"])


def _latest_offer(D, key):
    L = _offers(D, key)
    return L[-1] if L else None


def _deal_key(x):
    return str(x.get("ref") or x.get("id"))


def _sent_to(addr):
    """what we really sent this person by email: [{t, ref, text}] (kino_mail sent), oldest first"""
    M = _j(os.path.join(HERE, "kino_mail.json"), {})
    out = [{"t": _f(m.get("t")), "ref": "mail:%s" % m.get("t"), "text": str(m.get("subject") or "") + " " + str(m.get("text") or "")}
           for m in M.get("sent") or [] if email.utils.parseaddr(str(m.get("to") or ""))[1].lower() == addr]
    return sorted(out, key=lambda m: m["t"])


def _void(y, why):
    """an acceptance that no longer matches the offer in force is void: kept for the record, the deal goes back to proposed,
    an old card link is dropped (a new price needs a new link)"""
    a = y.pop("acceptance", None)
    if not a:
        return False
    a["void_t"], a["void_why"] = _now(), str(why)[:240]
    y.setdefault("acceptance_void", []).append(a)
    if y["status"] in ("accepted", "active", "delivered", "verified", "invoiced"):
        _hist(y, "proposed")
        y["status"] = "proposed"
    for k in ("pay_url", "checkout", "link_price", "before_invoice"):
        y.pop(k, None)
    y["missing"] = MISSING_YES
    return True


def _record_offer(D, key, price, currency, scope, sent_t, msg, channel, to, deal_id="", note=""):
    """in D (caller holds _LK and writes): same terms as the version in force -> that version (a resend keeps its first sent
    time); a material change -> a NEW version, and any acceptance of an earlier version is void. -> (offer, new, why)"""
    price, currency, h = round(float(price), 2), str(currency).upper()[:3], scope_hash(scope)
    last = _latest_offer(D, key)
    if last and abs(last["price"] - price) < 0.005 and last["currency"] == currency and last["scope_hash"] == h:
        if deal_id and not last.get("deal"):
            last["deal"] = deal_id
        return last, False, ""
    if last and deal_id and not last.get("deal") and str(last.get("msg")) == str(msg) and abs(last["price"] - price) < 0.005             and last["currency"] == currency:
        # a backfilled offer (no deal yet, so never accepted) taken up by the deal made for it: same email, same price -
        # the deal's written scope becomes the version's scope instead of the raw email text
        last.update(deal=deal_id, scope=str(scope)[:1500], scope_hash=h, note=(last.get("note", "") + "; adopted by its deal")[:200])
        return last, False, ""
    if last and float(sent_t) <= last["sent_t"] + 1:
        return None, False, ("new terms (%.2f %s) but no message sent after offer version %d - send the new offer first" % (
            price, currency, last["v"]))
    x = next((d for d in D["deals"] if _deal_key(d) == key and d["status"] not in ("cancelled",)), None)
    if x and x["status"] in ("paid", "refunded"):
        return None, False, "this deal is already paid - new terms are a new deal, not a new version"
    o = {"id": last["id"] if last else "o%d" % (int(time.time() * 1000) % 10 ** 10), "v": (last["v"] + 1) if last else 1,
         "key": key, "deal": deal_id or (x or {}).get("id") or "", "price": price, "currency": currency, "scope_hash": h,
         "scope": str(scope)[:1500], "sent_t": float(sent_t), "msg": str(msg)[:200], "channel": channel, "to": str(to)[:200],
         "recorded_t": _now(), "note": str(note)[:200]}
    D.setdefault("offers", []).append(o)
    if last:
        last["superseded_t"] = _now()
    if x and x.get("acceptance") and (x["acceptance"].get("offer"), x["acceptance"].get("v")) != (o["id"], o["v"]):
        _void(x, "offer %s changed to version %d (%.2f %s) - their earlier yes was for other terms" % (o["id"], o["v"], price, currency))
    return o, True, ""


def offer_sent(did_or_who, sent_t=None, msg="", channel="email"):
    """record the written offer of this deal as sent: the message to the customer's address that carries the deal's price
    (email: kino_mail sent; the latest such message, or the one sent at sent_t). The deal's scope / price / currency are the
    offer's terms. -> {"ok", "offer", "v", "new"}"""
    D = _deals()
    x = _find(D, did_or_who) or next((d for d in D["deals"] if d["status"] not in ("cancelled",) and (
        d.get("ref") == did_or_who or _norm(d.get("name")) == _norm(did_or_who))), None)
    if not x:
        return {"ok": False, "why": "no deal for %s" % did_or_who}
    addr = _deal_email(x)
    if not addr:
        return {"ok": False, "why": "no email known for this customer"}
    if channel == "email":
        cand = [m for m in _sent_to(addr) if _price_in(m["text"], x["price"])
                and (sent_t is None or abs(m["t"] - float(sent_t)) < 2) and (not msg or m["ref"] == msg)]
        if not cand:
            return {"ok": False, "why": "no email to %s carries the price %.2f %s - send the written offer first" % (
                addr, x["price"], x["currency"])}
        m = cand[-1]
        sent_t, msg = m["t"], m["ref"]
    else:
        P = (_j(os.path.join(HERE, "kino_online.json"), {}).get("people") or {})
        said = [s for k in (addr, "mailto:" + addr) for s in (P.get(k) or {}).get("said") or [] if s.get("dir") == "out"
                and _price_in(s.get("text"), x["price"]) and (sent_t is None or abs(_f(s.get("t")) - float(sent_t)) < 2)]
        if not said:
            return {"ok": False, "why": "no chat line to them carries the price - send the written offer first"}
        sent_t, msg = _f(said[-1].get("t")), "chat:%s@%s" % (addr, said[-1].get("t"))
    with _LK:
        D = _deals()
        y = _find(D, x["id"])
        before = json.dumps(D.get("offers") or [], sort_keys=True)
        o, new, why = _record_offer(D, _deal_key(y), y["price"], y["currency"], y["scope"], sent_t, msg, channel, addr, y["id"])
        if not o:
            return {"ok": False, "why": why}
        if new or json.dumps(D.get("offers") or [], sort_keys=True) != before:
            _w(DEALS, D)
    return {"ok": True, "offer": o["id"], "v": o["v"], "new": new, "sent_t": o["sent_t"]}


def backfill_offer(key, addr, price, currency, mail_t, scope=""):
    """an offer already sent before offers were recorded: version 1 from the real sent email (it must carry the price), NO
    acceptance. Does nothing when this customer already has an offer on record."""
    addr = email.utils.parseaddr(str(addr))[1].lower()
    m = next((m for m in _sent_to(addr) if abs(m["t"] - float(mail_t)) < 2), None)
    if not m:
        return {"ok": False, "why": "no email to that address at that time"}
    if not _price_in(m["text"], price):
        return {"ok": False, "why": "that email does not carry the price %.2f" % float(price)}
    with _LK:
        D = _deals()
        if _offers(D, key):
            return {"ok": True, "already": True, "offer": _latest_offer(D, key)["id"]}
        o, new, why = _record_offer(D, key, price, currency, scope or m["text"], m["t"], m["ref"], "email", addr,
                                    note="backfilled from the sent email; no acceptance")
        if not scope:                                  # the hash is of the email text; no customer words copied into the store
            o["scope"] = "as written in the email sent %s (%s)" % (time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(m["t"])), m["ref"])
        _w(DEALS, D)
    return {"ok": True, "offer": o["id"], "v": o["v"]}


def offers(key_or_did):
    D = _deals()
    x = _find(D, key_or_did)
    return _offers(D, _deal_key(x) if x else key_or_did)


JUDGE = None          # tests: JUDGE = lambda kind, words, terms: True / False / None


def _meaning(kind, words, terms):
    """True / False / None (could not read). Meaning is read by a model (multi-language, no word lists); identity, time and
    version are always checked by code before this is asked."""
    if JUDGE is not None:
        return JUDGE(kind, words, terms)
    q = {"agree": "Does this message CLEARLY and EXPLICITLY accept the offer below (these terms)? A plain yes to it counts. "
                  "A question, a maybe, a request for changes or more information, thanks or politeness do NOT.",
         "confirm": "Does this message confirm that the delivered work below was received and is fine (accepted, approved, "
                    "satisfied)? A question, a complaint, a request for changes or a plain thanks for an email do NOT."}[kind]
    try:
        import robot_warm as W
        j = W.ask_json("You check a customer's own words for a small business's register. " + q +
                       ' Answer only JSON: {"yes": true or false, "why": "a few words"}',
                       "THE TERMS: %s\n\nTHEIR MESSAGE (their own words):\n%s" % (str(terms)[:900], str(words)[:1500]),
                       models=("sonnet", "haiku"), timeout=90, warm=False)
        return bool(j.get("yes")) if isinstance(j, dict) and "yes" in j else None
    except Exception:
        return None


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


def accept(did_or_who, quote, ref="", scope=None, price=None, currency=None, offer_id=None, version=None):
    """the customer said yes IN WRITING to ONE offer version: quote = their own words (copied from their email or chat),
    ref = that message's id; offer_id / version (optional) = the offer they answered. Code checks: the message is FROM their
    address, it was written AFTER that offer version was sent, no later version replaced it, and the deal's terms are the
    offer's. A model reads only whether their words explicitly agree. Nothing else makes a deal 'accepted'."""
    q = _norm(quote)
    if len(q) < 2:
        return {"ok": False, "why": "copy the customer's own words of acceptance (their message) - a yes needs their writing"}
    D = _deals()
    x = _find(D, did_or_who) or next((d for d in D["deals"] if d["status"] not in ("cancelled",) and (
        d.get("ref") == did_or_who or _norm(d.get("name")) == _norm(did_or_who))), None)
    if not x:
        return {"ok": False, "why": "no deal for %s - record the offer first (job with scope and price)" % did_or_who}
    offer_sent(x["id"])                                   # the latest written offer with this price, if not yet on record
    D = _deals()
    x = _find(D, x["id"])
    o = _latest_offer(D, _deal_key(x))
    a = x.get("acceptance")
    if a and o and (a.get("offer"), a.get("v")) == (o["id"], o["v"]):
        return {"ok": True, "id": x["id"], "already": True, "offer": o["id"], "v": o["v"]}
    if not o:
        return {"ok": False, "why": "no written offer with the price %.2f %s was sent to them - send the offer (scope + price) "
                                    "first; a yes can only accept an offer they have seen" % (x["price"], x["currency"])}
    if offer_id and offer_id != o["id"]:
        return {"ok": False, "why": "offer %s is not this deal's offer (%s)" % (offer_id, o["id"])}
    if version is not None and int(version) != o["v"]:
        return {"ok": False, "why": "offer version %s was superseded by version %d (%.2f %s) - only an answer to version %d counts" % (
            version, o["v"], o["price"], o["currency"], o["v"])}
    if abs(o["price"] - float(x["price"])) > 0.005 or o["currency"] != x["currency"] or o["scope_hash"] != scope_hash(x["scope"]):
        return {"ok": False, "why": "the deal's terms (%.2f %s) are not the terms of offer version %d they saw - send the new "
                                    "offer first" % (x["price"], x["currency"], o["v"])}
    if price is not None and abs(float(price) - float(x["price"])) > 0.005:
        return {"ok": False, "why": "they accepted %s, the deal says %s - agree ONE price first" % (price, x["price"])}
    if currency and str(currency).upper()[:3] != x["currency"]:
        return {"ok": False, "why": "currency differs from the deal (%s)" % x["currency"]}
    if scope is not None and _norm(scope) != _norm(x["scope"]):
        return {"ok": False, "why": "the scope they accepted is not the deal's scope - update the job's scope first"}
    addr = _deal_email(x)
    if not addr or addr != o["to"]:
        return {"ok": False, "why": "the offer went to %s, the deal's customer is %s - their yes cannot be checked" % (o["to"], addr or "unknown")}
    msgs = _their_messages(addr)
    words = [m for m in msgs if q in _norm(_own_words(m["text"]))]
    if ref:
        words = [m for m in words if not m["ref"] or ref in m["ref"] or m["ref"] in ref] or words
    if not words:
        return {"ok": False, "why": "those words are not in any message %s sent us (their own words, not the quoted mail) - "
                                    "copy their exact words" % addr}
    after = [m for m in words if m["t"] > o["sent_t"]]
    if not after:
        w = words[-1]
        return {"ok": False, "why": "their message of %s was written BEFORE offer version %d was sent (%s) - it cannot accept "
                                    "it; wait for their answer to this offer" % (
            time.strftime("%d/%m %H:%M", time.gmtime(w["t"])), o["v"], time.strftime("%d/%m %H:%M", time.gmtime(o["sent_t"])))}
    hit = after[-1]
    terms = "%s - %.2f %s (offer %s version %d)" % (x["scope"], x["price"], x["currency"], o["id"], o["v"])
    yes = _meaning("agree", _own_words(hit["body"] or hit["text"]), terms)
    if yes is None:
        return {"ok": False, "why": "their words could not be read just now - try again in a moment"}
    if not yes:
        return {"ok": False, "why": "their message does not clearly accept offer version %d - ask them, plainly, if they agree "
                                    "to it" % o["v"]}
    with _LK:
        D = _deals()
        y = _find(D, x["id"])
        o2 = _latest_offer(D, _deal_key(y))
        if (o2["id"], o2["v"]) != (o["id"], o["v"]):
            return {"ok": False, "why": "a newer offer version was recorded meanwhile - their yes was for version %d" % o["v"]}
        y["acceptance"] = {"t": _now(), "source": hit["source"], "ref": hit["ref"] or str(ref)[:200], "quote": str(quote)[:500],
                           "from": addr, "msg_t": hit["t"], "offer": o["id"], "v": o["v"], "offer_sent_t": o["sent_t"],
                           "scope_hash": o["scope_hash"], "scope": y["scope"], "price": y["price"], "currency": y["currency"]}
        if RANK.get(y["status"], 0) < RANK["accepted"]:
            _hist(y, "accepted")
            y["status"] = "accepted"
        if WORK.index(y.get("work") or "proposed") < 1:
            y["work"] = "accepted"
        y.pop("missing", None)
        _w(DEALS, D)
    return {"ok": True, "id": x["id"], "offer": o["id"], "v": o["v"]}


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


URL_CHECK = None      # tests: URL_CHECK = lambda url: (status_code, final_url)


def _url_live(url):
    if URL_CHECK is not None:
        return URL_CHECK(url)
    import urllib.request
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "KinoCheck/1.0"}), timeout=20)
        return r.status, r.geturl()
    except Exception as e:
        return getattr(e, "code", 0) or 0, url


def _delivered_t(x):
    return max([h[0] for h in x.get("history") or [] if len(h) > 2 and h[2] == "delivered"] or [0])


def complete(did, proof="", quote="", ref="", url=""):
    """the work is done AND confirmed, with evidence that can be checked:
      - the customer's own words (quote, + message id) in a message FROM their address written AFTER the delivery that
        confirm it (meaning read by a model; identity and time by code), or
      - url = the delivered artefact, answering live right now (HTTP 200).
    A free-text proof alone is not evidence (an old-style proof is tried as their words, or as the url if it is one)."""
    p = str(proof or "").strip()
    if p and not quote and not url:
        url, quote = (p, "") if p.lower().startswith(("http://", "https://")) else ("", p)
    if not str(quote).strip() and not str(url).strip():
        return {"ok": False, "why": "completed needs the customer's confirmation (their words) or the delivered address to check"}
    D = _deals()
    x = _find(D, did)
    if not x:
        return {"ok": False, "why": "no such deal"}
    if (x.get("work") or "proposed") != "delivered":
        return {"ok": False, "why": "deliver first (work is %s)" % x.get("work")}
    dt = _delivered_t(x)
    ev = None
    if str(quote).strip():
        addr = _deal_email(x)
        q = _norm(quote)
        words = [m for m in _their_messages(addr) if q and q in _norm(_own_words(m["text"]))] if addr else []
        if ref:
            words = [m for m in words if not m["ref"] or ref in m["ref"] or m["ref"] in ref] or words
        after = [m for m in words if m["t"] >= dt]
        if not words:
            why = "those words are not in any message from the customer's address"
        elif not after:
            why = "their message was written before the delivery (%s) - it cannot confirm it" % time.strftime("%d/%m %H:%M", time.gmtime(dt))
        else:
            yes = _meaning("confirm", _own_words(after[-1]["body"] or after[-1]["text"]), "%s (delivered %s)" % (
                x["scope"], time.strftime("%d/%m", time.gmtime(dt))))
            why = "their words could not be read just now - try again" if yes is None else (
                "" if yes else "their message does not confirm the delivered work")
            if yes:
                ev = {"how": "customer", "ref": after[-1]["ref"], "msg_t": after[-1]["t"], "quote": str(quote)[:300], "from": addr}
        if not ev and not url:
            return {"ok": False, "why": why}
    if not ev and str(url).strip():
        code, final = _url_live(str(url).strip())
        if code != 200:
            return {"ok": False, "why": "the delivered address does not answer (%s) - nothing to verify" % (code or "no answer")}
        ev = {"how": "url", "url": str(url)[:300], "final": str(final)[:300], "status": code}
    with _LK:
        D = _deals()
        x = _find(D, did)
        if (x.get("work") or "proposed") != "delivered":
            return {"ok": False, "why": "deliver first (work is %s)" % x.get("work")}
        ev.update(t=_now(), proof=(ev.get("ref") or ev.get("url") or "")[:300])
        x["work"], x["completed"] = "completed", ev
        x["history"].append([_now(), "work", "completed"])
        _w(DEALS, D)
    return {"ok": True, "how": ev["how"]}


def _proof_used(proof):
    """one payment reference = one revenue line in the whole register"""
    p = str(proof).strip()
    return next((d["id"] for d in _deals()["deals"] if str(d.get("proof") or "") == p), None)


def _verify_payment(did, proof):
    """-> (record or None, why). A payment counts only when the platform itself shows it: 'whop:<id>' = a Whop PRODUCTION
    payment for this deal, status paid (webhook, re-read from Whop's API by kino_whop). 'owner:...' only via owner_paid()."""
    p = str(proof or "").strip()
    if p.startswith("whop:"):
        try:
            import kino_whop as KW
            pays = KW._load("production").get("payments") or []
        except Exception as e:
            return None, "the Whop record cannot be read (%s)" % str(e)[:80]
        r = next((y for y in pays if "whop:" + str(y.get("id")) == p), None)
        if not r:
            return None, "Whop has no payment %s - a payment counts only when Whop confirms it" % p[5:]
        if str(r.get("mission") or "") != "deal:" + did:
            return None, "Whop payment %s is for %s, not this deal" % (p[5:], r.get("mission"))
        if str(r.get("status") or "") not in ("paid", "mismatch"):
            return None, "Whop payment %s is %s, not paid" % (p[5:], r.get("status"))
        return r, ""
    return None, ("'%s' is not a payment record anyone can verify - only a Whop payment for this deal, or the owner's own "
                  "confirmation (owner_paid), makes money received" % p[:60])


def owner_paid(did, reference, amount, currency, platform="paypal", note=""):
    """THE OWNER confirmed with his own eyes that money arrived outside Whop (PayPal / bank): flagged owner_confirmed, still
    only for the agreed amount + currency, one reference once. Never called from Kino's own tools."""
    if not str(reference or "").strip() or str(platform) not in ("paypal", "bank", "whop", "other"):
        return {"ok": False, "why": "owner_paid needs the platform (paypal/bank/other) and its transaction reference"}
    return paid(did, "owner:%s:%s" % (platform, str(reference).strip()[:100]), amount=amount, currency=currency,
                _owner={"platform": platform, "note": str(note)[:200], "t": _now()})


def paid(did, proof, amount=None, fees=None, tax=None, currency=None, _owner=None):
    """money really arrived, shown by a PLATFORM RECORD (proof = 'whop:<payment id>', checked against the Whop record of this
    deal) or by the owner's own confirmation (owner_paid). Only for the agreed amount and currency; anything else is held
    (payment_issue) and reported, never income. A free proof string is refused."""
    if not str(proof or "").strip():
        return {"ok": False, "why": "no proof - an unconfirmed payment is never income"}
    rec = None
    if not (_owner and str(proof).startswith("owner:")):
        rec, why = _verify_payment(did, proof)
        if not rec:
            return {"ok": False, "why": why}
        amount = rec.get("gross") if rec.get("gross") is not None else amount        # the platform's numbers, not ours
        currency = rec.get("currency") or currency
        fees = rec.get("fees") if rec.get("fees") is not None else fees
        tax = rec.get("tax") if rec.get("tax") is not None else tax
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
        x["proof_kind"] = "owner_confirmed" if _owner else "platform"
        if _owner:
            x["owner_confirmed"] = _owner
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
                ccy = (jb.get("currency") or x["currency"] or "EUR").upper()[:3]
                if x.get("acceptance") and (abs(x.get("price") - amt) > 0.005 or _norm(x.get("scope")) != _norm(jb["scope"])
                                            or x["currency"] != ccy):
                    x["price"], x["scope"], x["currency"] = amt, str(jb["scope"])[:1500], ccy   # 2026-12-09 owner #6
                    _void(x, "the terms changed in the job (price / currency / scope) - a new offer must be sent and accepted")
                if not x.get("acceptance"):
                    if x.get("price") != amt or _norm(x.get("scope")) != _norm(jb["scope"]) or x["currency"] != ccy:
                        x["price"], x["scope"], x["currency"] = amt, str(jb["scope"])[:1500], ccy   # moves until their yes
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
    for x in _deals()["deals"]:                   # 2026-12-09 (owner #6): the written offer each open deal is waiting on
        if not x.get("acceptance") and x["status"] == "proposed":
            try:
                offer_sent(x["id"])
            except Exception:
                pass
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


# ------------------------------------------------------------------------------------------------ payouts (owner point 7)
# Money owed to Kinoverse by a platform (BountyHub, Whop, PayPal by hand, bank). One record per (platform, reference).
# Income is booked ONLY when a record says paid AND it was verified by the platform (api / webhook) or by the owner himself;
# Kino's own word never books anything. Booked once per reference (kino_income refuses a second line with the same ref).
PAYOUTS = os.path.join(HERE, "kino_payouts.json")
_POLK = __import__("kino_state").xlock("kino_payouts")
PAYOUT_STATUS = ("due", "pending", "paid", "failed", "disputed", "withdrawn")
VERIFIED_BY = ("api", "webhook", "owner")
BH_ONE = "https://api.bountyhub.dev/api/bounties/%s"


def _po():
    return _j(PAYOUTS, {"payouts": []})


def _pnum(v):
    return None if v is None else round(float(v), 2)


def payout(platform, ref, status, gross=None, fees=None, currency=None, verified_by="", record="", url="", note="",
           refunded=None, dispute=None, withdrawal=None, counted_by=None, tax=None):
    """create / move one payout record. status 'paid' needs verified_by in api / webhook / owner AND the platform's record id;
    'withdrawn' (money moved from the platform to the bank) needs it paid first and is never income again.
    -> {"ok", "status", "booked"}"""
    if status not in PAYOUT_STATUS:
        return {"ok": False, "why": "status is one of %s" % ", ".join(PAYOUT_STATUS)}
    if status == "paid" and (verified_by not in VERIFIED_BY or not str(record).strip()):
        return {"ok": False, "why": "paid only from the platform's own record (api / webhook, with its id) or the owner's "
                                    "confirmation - not from what Kino says"}
    k = (str(platform), str(ref))
    with _POLK:
        S = _po()
        x = next((p for p in S["payouts"] if (p["platform"], p["ref"]) == k), None)
        if x is None:
            x = {"platform": k[0], "ref": k[1], "status": "due", "gross": 0.0, "fees": 0.0, "tax": 0.0, "refunded": 0.0,
                 "currency": "USD", "disputes": [], "withdrawals": [], "history": [[_now(), "", "due"]], "first_t": _now()}
            S["payouts"].append(x)
        if status == "withdrawn" and x["status"] not in ("paid", "withdrawn"):
            return {"ok": False, "why": "nothing paid yet on %s %s - nothing to withdraw" % k}
        if x["status"] in ("paid", "withdrawn") and status in ("due", "pending"):
            status = x["status"]                  # never backwards from money received
        for f, v in (("gross", gross), ("fees", fees), ("refunded", refunded), ("tax", tax)):
            if v is not None:
                x[f] = _pnum(v)
        if currency:
            x["currency"] = str(currency).upper()[:3]
        for f, v in (("url", url), ("record", record), ("verified_by", verified_by), ("counted_by", counted_by)):
            if v:
                x[f] = str(v)[:200]
        if note:
            x["note"] = str(note)[:300]
        if dispute and not any(d.get("id") == dispute.get("id") for d in x["disputes"]):
            x["disputes"].append(dict(dispute, t=_now()))
        if withdrawal and not any(w.get("ref") == withdrawal.get("ref") for w in x["withdrawals"]):
            x["withdrawals"].append(dict(withdrawal, t=_now()))
        if status != x["status"]:
            x["history"].append([_now(), x["status"], status])
            x["status"] = status
            if status == "paid":
                x["paid_t"] = _now()
        x["net"] = round(x["gross"] - x["fees"] - x["refunded"] - x["tax"], 2)
        out = round(sum(float(w.get("amount") or 0) for w in x["withdrawals"]), 2)
        x["withdrawn"] = out
        x["outstanding"] = round(x["net"] - out, 2) if x["status"] in ("paid", "withdrawn", "disputed") else 0.0
        x["counted"] = bool(x.get("counted") or (x["status"] in ("paid", "withdrawn") and x.get("verified_by") in VERIFIED_BY))
        snap = dict(x)
        _w(PAYOUTS, S)
    return {"ok": True, "status": snap["status"], "booked": _payout_book(snap)}


def _payout_book(x):
    """income from a verified payout, once: revenue = gross - refunded (delta lines when it changes), fee as an expense.
    A payout whose money is already counted elsewhere (a Whop deal payment, a membership) is a mirror: never booked here."""
    if x.get("counted_by") or not x.get("counted"):
        return 0.0
    import kino_income as KI
    base = "payout:%s:%s" % (x["platform"], x["ref"])
    L = KI._j()["ledger"]
    have = round(sum(float(e["amount"]) for e in L if e.get("kind") == "revenue" and (e.get("ref") == base or str(e.get("ref") or "").startswith(base + ":adj:"))), 2)
    want = 0.0 if any(d.get("lost") for d in x.get("disputes") or []) else round(x["gross"] - x["refunded"], 2)
    booked = 0.0
    if abs(want - have) >= 0.005:
        ref = base if not have and not any(e.get("ref") == base for e in L) else "%s:adj:%.2f" % (base, want)
        KI.book("revenue", round(want - have, 2), x["currency"], src=x["platform"], ref=ref, real=True, status="confirmed",
                note="payout %s verified by %s (%s)" % (x["ref"], x.get("verified_by"), x.get("record")))
        booked = round(want - have, 2)
    fb = round(sum(float(e["amount"]) for e in L if e.get("kind") == "expense" and str(e.get("ref") or "").startswith("payoutfee:%s:%s" % (x["platform"], x["ref"]))), 2)
    if abs(x["fees"] - fb) >= 0.005:
        KI.book("expense", round(x["fees"] - fb, 2), x["currency"], src="%s fee" % x["platform"],
                ref="payoutfee:%s:%s:%.2f" % (x["platform"], x["ref"], x["fees"]), real=True, status="confirmed")
    return booked


def payouts(platform=None):
    return [p for p in _po()["payouts"] if not platform or p["platform"] == platform]


def payouts_summary():
    """due / pending (not money yet), paid (counted), outstanding on the platforms, disputes - per currency"""
    out = {}
    for p in _po()["payouts"]:
        c = out.setdefault(p.get("currency") or "USD", {"due": 0.0, "pending": 0.0, "paid_net": 0.0, "outstanding": 0.0, "disputed": 0.0})
        if p["status"] in ("due", "pending"):
            c[p["status"]] += p.get("gross") or 0
        elif p["status"] in ("paid", "withdrawn"):
            c["paid_net"] += p.get("net") or 0
            c["outstanding"] += p.get("outstanding") or 0
        elif p["status"] == "disputed":
            c["disputed"] += p.get("gross") or 0
    return {k: {f: round(v, 2) for f, v in c.items()} for k, c in out.items()}


def sync_bountyhub_payouts(fetch=None, account=None):
    """BountyHub, READ ONLY (public API, no account used). A merged pull request = payout DUE only. Our claim accepted by the
    funder = pending. Our claim marked isPaid by BountyHub = paid (verified by api, record = the claim id). Rejected = failed."""
    import kino_income as KI
    if account is None:
        import kino_bounty as KB
        account = KB.ACCOUNT
    fetch = fetch or (lambda u: json.loads(__import__("urllib.request").request.urlopen(__import__("urllib.request").request.Request(
        u, headers={"User-Agent": "KinoBounty/1.0", "Accept": "application/json"}), timeout=30).read()))
    n = 0
    for o in list(KI._j().get("opps", {}).values()):
        if o.get("src") != "bountyhub" or not ((o.get("bounty") or {}).get("pr_num") or o.get("status") in ("pr_open", "merged")):
            continue
        bid = str(o["id"]).split(":", 1)[1]
        try:
            b = fetch(BH_ONE % bid)
            b = b.get("data", b) if isinstance(b, dict) else {}
        except Exception:
            continue
        mine = [c for c in b.get("claims") or [] if str(((c.get("claimedBy") or {}).get("username")) or "").lower() == str(account).lower()]
        gross = _f(b.get("totalAmount") or b.get("amount") or o.get("amount"))
        merged = o.get("status") == "merged" or any(c.get("pullRequestIsmerged") for c in mine)
        paidc = next((c for c in mine if c.get("isPaid")), None)
        accepted = any(d.get("isAccepted") for c in mine for d in c.get("claimDecisions") or [])
        rejected = next((c for c in mine if c.get("rejectedAt")), None)
        url = str(b.get("htmlURL") or o.get("url") or "")
        if paidc:
            r = payout("bountyhub", bid, "paid", gross=gross, currency="USD", verified_by="api", record="claim:" + str(paidc["id"]),
                       url=url, note="BountyHub marks our claim paid (payment status %s)" % b.get("paymentStatus"))
        elif rejected:
            r = payout("bountyhub", bid, "failed", gross=gross, currency="USD", url=url,
                       note="claim rejected: %s" % str(rejected.get("rejectedReason") or "")[:200])
        elif mine and accepted:
            r = payout("bountyhub", bid, "pending", gross=gross, currency="USD", url=url, note="our claim accepted - payout to come")
        elif merged:
            r = payout("bountyhub", bid, "due", gross=gross, currency="USD", url=url,
                       note="pull request merged - payout DUE, not money" + ("" if mine else "; no claim from us on BountyHub yet"))
        else:
            continue
        n += bool(r.get("ok"))
    return n


def sync_whop_payouts():
    """Whop production payments as payout records: the lifecycle stays kino_whop's (webhook + API re-read); here gross, fees,
    tax, refunds and net are reconciled and a gap is flagged. Their income is counted by the deal / kino_whop - a mirror."""
    try:
        import kino_whop as KW
        pays = KW._load("production").get("payments") or []
    except Exception:
        return 0
    n = 0
    for p in pays:
        st, sub = str(p.get("status") or ""), str(p.get("substatus") or "").lower()
        status = "pending" if st == "mismatch" else "failed" if _lost(p) else "disputed" if "dispute" in sub else "paid" if st == "paid" else "pending"
        g, fe, rf, tx = _f(p.get("gross")), _f(p.get("fees")), _f(p.get("refunded")), _f(p.get("tax"))
        note = ""
        if p.get("net") is not None and abs(_f(p.get("net")) - round(g - fe - rf - tx, 2)) > 0.01:
            note = "NET GAP: Whop net %.2f, gross - fees - refunds - tax = %.2f" % (_f(p.get("net")), g - fe - rf - tx)
        r = payout("whop", str(p.get("id")), status, gross=g, fees=fe, refunded=rf, tax=tx, currency=p.get("currency") or "USD",
                   verified_by="webhook" if status != "pending" else "", record=str(p.get("id")) if status != "pending" else "",
                   counted_by=str(p.get("mission") or "kino_whop"), note=note or ("held: amount differs" if st == "mismatch" else ""),
                   dispute={"id": sub, "lost": _lost(p)} if "dispute" in sub or _lost(p) else None)
        n += bool(r.get("ok"))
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
            "paid_work_not_completed": sum(1 for x in D if x["status"] == "paid" and x.get("work") != "completed"),
            "payouts": payouts_summary()}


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
