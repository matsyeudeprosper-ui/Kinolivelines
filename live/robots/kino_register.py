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
  complete     = requirements met + delivered, with evidence: the verification LADDER (produced > accessible > tested >
               requirements_met > delivered > accepted, see verify_delivery). The delivered address answering (HTTP 200)
               sets only 'accessible'; requirements are judged on eyes + finger evidence by an independent model check;
               the customer's own words after the delivery are their acceptance (and their judgement of requirements).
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
    if os.path.basename(p) == "kino_deals.json":     # 2026-12-09 (review #5): a deal edited by a process that is not Kino's
        try:
            import kino_trial as _KTp
            _KTp.stamp("deal edit", os.path.basename(p), where=os.path.dirname(p))
        except Exception:
            pass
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
        # 12-18 (mail sim): the same terms were already in an EARLIER letter -> the offer dates from the first time they saw
        # it (a client's yes to letter 2 was refused as "written before the offer" because v1 was dated from letter 6)
        if sent_t and float(sent_t) < last["sent_t"] and not last.get("superseded_t"):
            last.update(sent_t=float(sent_t), msg=str(msg)[:200] or last.get("msg", ""),
                        note=(str(last.get("note") or "") + "; first seen earlier")[:200])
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
        # 12-18: the offer is the FIRST letter that carried these terms (what they saw and may have answered), not the
        # latest repeat of the price - an explicit sent_t / msg still picks that one
        m = cand[-1] if (sent_t is not None or msg) else cand[0]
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


# ---- the verification ladder (2026-12-09, owner: "HTTP 200 proves accessible, not that the site fulfils the customer's
# requirements"; "distinguish and never confuse: work produced, accessible, functionally tested, requirements fulfilled,
# delivered, customer acceptance"). Six different facts, each set only with ITS OWN kind of evidence, each on top of the
# stages it needs, each saying who judged it (code / independent model check / customer). x["ladder"] = {stage: entry}.
#   produced          artifact            the delivered address exists and serves the work                    (code)
#   accessible        http                it answers HTTP 200 right now - and nothing more is claimed by that  (code)
#   tested            functional          eyes (phone + computer, model look) and finger (every link/button tapped,
#                                         counted by code) ran, nothing broken                                (code + eyes)
#   requirements_met  independent_review  the agreed scope of the ACCEPTED offer version, split into checkable
#                                         requirements, each judged met on that evidence by a separate model call
#                                         that did not make the work                       (independent model check)
#                     customer            their own words after the delivery confirm it                         (customer)
#   delivered         handover            requirements met + the work handed over (work "delivered")             (code)
#                     customer            their own words after the handover show they have it                  (customer)
#   accepted          customer            their own words after the delivery (the existing rule)                (customer)
# A model that cannot answer leaves its stage UNSET (fail closed) - never assumed. A check that fails, or cannot run, drops
# that stage and every later code/model-judged stage (the customer's own words stay - they are history).
# work "completed" = requirements_met + delivered, with that evidence (complete()).
LADDER = ("produced", "accessible", "tested", "requirements_met", "delivered", "accepted")
LADDER_KINDS = {"produced": ("artifact",), "accessible": ("http",), "tested": ("functional",),
                "requirements_met": ("independent_review", "customer"), "delivered": ("handover", "customer"),
                "accepted": ("customer",)}
LADDER_NEEDS = {("produced", "artifact"): (), ("accessible", "http"): ("produced",), ("tested", "functional"): ("accessible",),
                ("requirements_met", "independent_review"): ("tested",), ("delivered", "handover"): ("requirements_met",),
                ("delivered", "customer"): (), ("requirements_met", "customer"): ("delivered",),
                ("accepted", "customer"): ("delivered", "requirements_met")}
CHECKS = ("look", "touch", "links", "mobile", "content")
VERIFY_FRESH = 6 * 3600       # complete() reuses a verification this recent (same address, same agreed scope), else re-runs it
EYES = None       # tests: (url, question) -> (text, found)  found = {"answered", "defects"} or None (eyes could not say)
TOUCH = None      # tests: (url, expect) -> (text, found)    found = kino_touch._sum dict or None (finger could not touch)
SPLIT = None      # tests: (scope, offer_message) -> {"requirements": [{"text", "check"}]} or None
REVIEW = None     # tests: (scope, requirements, evidence) -> {"verdicts": [{"id", "met", "seen", "gap"}]} or None


def _ladder_log(x, stage, ok, why):
    x.setdefault("ladder_log", []).append([_now(), stage, bool(ok), str(why)[:300]])
    x["ladder_log"] = x["ladder_log"][-20:]


def _ladder_put(x, stage, kind, judge, evidence):
    """caller holds _LK. -> "" or why refused: a stage only with its own kind of evidence, on top of the stages it needs"""
    if stage not in LADDER or kind not in LADDER_KINDS[stage]:
        return "%s cannot be set with %s evidence" % (stage, kind)
    L = x.setdefault("ladder", {})
    miss = [s for s in LADDER_NEEDS[(stage, kind)] if s not in L]
    if miss:
        return "%s needs %s first" % (stage, ", ".join(miss))
    L[stage] = {"t": _now(), "kind": kind, "judge": judge, "evidence": evidence}
    _ladder_log(x, stage, True, judge)
    return ""


def _ladder_drop(x, stage, why):
    """this stage no longer holds (failed, or could not be judged now): it and every later code/model-judged stage go"""
    L = x.get("ladder") or {}
    for s in LADDER[LADDER.index(stage):]:
        if s in L and L[s].get("kind") != "customer":
            L.pop(s)
    _ladder_log(x, stage, False, why)


def _agreed_scope(D, x):
    """the scope of the ACCEPTED offer version, as text whose hash is the one the customer accepted, + the offer message
    really sent (email or chat). -> (scope, message, hash, why)"""
    a = x.get("acceptance")
    if not a:
        return None, "", "", "no written acceptance yet - there is no agreed scope to check the work against"
    o = next((o for o in D.get("offers") or [] if o.get("id") == a.get("offer") and o.get("v") == a.get("v")), None)
    h = a.get("scope_hash") or (o or {}).get("scope_hash") or ""
    msg, ref = "", str((o or {}).get("msg") or "")
    if ref.startswith("mail:"):
        t = _f(ref[5:])
        m = next((m for m in _j(os.path.join(HERE, "kino_mail.json"), {}).get("sent") or [] if abs(_f(m.get("t")) - t) < 2), None)
        if m:
            msg = str(m.get("subject") or "") + " " + str(m.get("text") or "")
    elif ref.startswith("chat:"):
        who, _s, t = ref[5:].rpartition("@")
        P = (_j(os.path.join(HERE, "kino_online.json"), {}).get("people") or {})
        msg = next((str(s.get("text") or "") for k in (who, "mailto:" + who) for s in (P.get(k) or {}).get("said") or []
                    if s.get("dir") == "out" and abs(_f(s.get("t")) - _f(t)) < 2), "")
    for cand in (a.get("scope"), (o or {}).get("scope"), msg):
        if cand and str(cand).strip() and scope_hash(cand) == h:
            return str(cand), msg, h, ""
    return None, msg, h, "the agreed scope text does not match the accepted offer (its hash) - it cannot be checked against"


SPLIT_SYS = (
    "You turn the work a customer agreed to pay for into a short checklist of requirements that can each be checked on the "
    "delivered work (usually a website). Only what was agreed - never invent extras, never drop something agreed. Any language "
    "in, English out, faithful to the meaning. For each requirement say how it is best checked: look (seen on the page), touch "
    "(a button / form / link must work when tapped), links (where links lead), mobile (right on a phone), content (a given text, "
    "information or section is present). Answer only JSON: {\"requirements\": [{\"text\": \"...\", \"check\": \"look|touch|links|"
    "mobile|content\"}]} with at most 15 items.")
REVIEW_SYS = (
    "You are an independent checker of a delivered piece of work for a paying customer. You did not make it and you owe its "
    "maker nothing. You get the agreed scope, the checklist of requirements taken from it, and the EVIDENCE gathered just now on "
    "the live work: what eyes saw on a phone and on a computer, and what a finger found tapping every link and button. Judge each "
    "requirement ONLY from that evidence: met = the evidence shows it is there and works as agreed. If the evidence does not "
    "show it, it is NOT met - say concretely what is missing or wrong, so it can be fixed. A visible defect a customer would "
    "notice in what a requirement is about means not met. Do not invent requirements. Answer only JSON: {\"verdicts\": [{\"id\": "
    "\"r1\", \"met\": true or false, \"seen\": \"the evidence that shows it, short\", \"gap\": \"what is missing, empty when met\"}]}")


def _ask(system, user, timeout=120):
    try:
        import robot_warm as W
        return W.ask_json(system, user, models=("sonnet", "haiku"), timeout=timeout, warm=False)
    except Exception:
        return None


def _split(scope, msg):
    """one model call (meaning, any language) -> [{"id", "text", "check"}] or None (not answered / malformed: not trusted)"""
    r = SPLIT(scope, msg) if SPLIT is not None else _ask(SPLIT_SYS, "AGREED SCOPE (the version the customer accepted):\n%s\n\n"
                                                          "THE OFFER MESSAGE THEY ACCEPTED:\n%s" % (scope[:1500], msg[:3000] or "(same as the scope)"))
    items = r.get("requirements") if isinstance(r, dict) else None
    if not isinstance(items, list) or not items:
        return None
    out = []
    for i, q in enumerate(items[:15]):
        if not isinstance(q, dict) or not str(q.get("text") or "").strip():
            return None
        ck = str(q.get("check") or "").lower().strip()
        out.append({"id": "r%d" % (i + 1), "text": " ".join(str(q["text"]).split())[:240], "check": ck if ck in CHECKS else "look"})
    return out


def _eyes(url, question):
    if EYES is not None:
        return EYES(url, question)
    import kino_eyes as KE
    t = str(KE.look(url=url, question=question, computer=True) or "")
    return t, (None if t.startswith("could not") else getattr(KE.LAST, "found", None))


def _touch(url, expect):
    if TOUCH is not None:
        return TOUCH(url, expect)
    import kino_touch as KT
    t = str(KT.touch(url=url, expect=expect if isinstance(expect, list) else None) or "")
    return t, (None if t.startswith("could not") else getattr(KT.LAST, "found", None))


def _review(scope, reqs, evidence):
    """a SEPARATE model call that did not make the work -> requirements with met / seen / gap, or None when its answer is
    missing or incomplete (one requirement without a true/false verdict = no verdict at all)"""
    if REVIEW is not None:
        r = REVIEW(scope, reqs, evidence)
    else:
        r = _ask(REVIEW_SYS, "AGREED SCOPE:\n%s\n\nREQUIREMENTS:\n%s\n\nEVIDENCE (gathered just now on the live work):\n%s" % (
            scope[:1500], "\n".join("%s [%s]: %s" % (q["id"], q["check"], q["text"]) for q in reqs), evidence[:9000]))
    V = {str(v.get("id")): v for v in ((r or {}).get("verdicts") or []) if isinstance(v, dict)} if isinstance(r, dict) else {}
    out = []
    for q in reqs:
        v = V.get(q["id"])
        if not v or not isinstance(v.get("met"), bool):
            return None
        out.append(dict(q, met=v["met"], seen=str(v.get("seen") or "")[:240], gap=str(v.get("gap") or "")[:240]))
    return out


def _deal_of(D, did_or_who):
    return _find(D, did_or_who) or next((d for d in D["deals"] if d["status"] not in ("cancelled",) and (
        d.get("ref") == did_or_who or _norm(d.get("name")) == _norm(did_or_who))), None)


def verify_delivery(did, url="", expect=None):
    """check the delivered work against what the customer ACCEPTED, step by step up the ladder, recording evidence for each:
    the address answers (accessible) -> eyes + finger on the live page (tested) -> the agreed scope split into requirements,
    each judged met by an independent model check on that evidence (requirements_met) -> handed over (delivered, when the work
    is already 'delivered'). expect = optional [{"name": label, "to": where it must lead}] for the finger.
    -> {"ok": requirements met, "reached", "gaps", "requirements", "why"}. Nothing is assumed when a check cannot run."""
    D = _deals()
    x = _deal_of(D, did)
    if not x:
        return {"ok": False, "why": "no such deal"}
    did = x["id"]
    old = (x.get("ladder") or {}).get("accessible") or {}
    url = str(url or (old.get("evidence") or {}).get("url") or "").strip()
    if not url:
        return {"ok": False, "why": "give the delivered address (url) to verify"}
    scope, msg, h, why = _agreed_scope(D, x)
    if not scope:
        return {"ok": False, "why": why}
    puts, fail, gaps, verdicts, et, tt, reqs = [], None, [], None, "", "", None
    code, final = _url_live(url)
    if code != 200:
        fail = ("produced", "the delivered address does not answer (%s) - nothing to verify" % (code or "no answer"))
    else:
        puts += [("produced", "artifact", "code", {"url": url[:300], "final": str(final)[:300]}),
                 ("accessible", "http", "code", {"url": url[:300], "final": str(final)[:300], "status": code,
                                                 "note": "answers - this proves it can be opened, not that it does what was agreed"})]
        R = x.get("requirements") or {}
        reqs = R.get("items") if R.get("scope_hash") == h else None
        if not reqs:
            reqs = _split(scope, msg)
        if not reqs:
            fail = ("tested", "the agreed scope could not be turned into requirements just now (model unavailable or unclear) - "
                              "nothing further is assumed; verify again later")
        elif not url.lower().startswith("https://"):
            fail = ("tested", "the finger only opens https addresses - deliver over https")
        else:
            et, ef = _eyes(url, "This is about to be delivered to a paying customer. Check it against EACH agreed requirement - "
                                "for each, say what you see (there / missing / wrong), on the phone and on the computer:\n" +
                           "\n".join("%s: %s" % (q["id"], q["text"]) for q in reqs))
            tt, tf = _touch(url, expect)
            fd = [d for d in (tf or {}).get("defects") or [] if not str(d).startswith("script error")]
            if ef is None:
                fail = ("tested", "the eyes could not look just now (%s) - not tested, not assumed" % str(et)[:120])
            elif tf is None:
                fail = ("tested", "the finger could not touch the page just now (%s) - not tested, not assumed" % str(tt)[:120])
            elif fd:
                gaps += fd
                fail = ("tested", "the finger found what does not work: " + "; ".join(fd)[:300])
            elif not ef.get("answered"):
                fail = ("tested", "the eyes could not tell from the page whether the requirements are there - not tested")
            else:
                puts.append(("tested", "functional", "code (finger counts) + eyes (model look)", {
                    "url": url[:300], "views": "phone + computer",
                    "touch": {"tried": tf.get("tried"), "effect": tf.get("effect"), "nothing": list(tf.get("nothing") or [])[:8],
                              "meant_ok": list(tf.get("meant_ok") or [])[:8]},
                    "eyes": {"answered": True, "defects": list(ef.get("defects") or [])[:8]}}))
                gaps += ["seen: %s" % d for d in (ef.get("defects") or [])[:6]]
                ev = ("WHAT THE EYES SAW (phone screens, then the computer):\n%s\n\nWHAT THE FINGER FOUND:\n%s\n\nEYES DEFECTS: %s\n"
                      "FINGER DEFECTS (script errors only informative): %s" % (str(et)[:4000], str(tt)[:4000],
                                                                              "; ".join(ef.get("defects") or []) or "none",
                                                                              "; ".join(tf.get("defects") or []) or "none"))
                verdicts = _review(scope, reqs, ev)
                if verdicts is None:
                    fail = ("requirements_met", "the independent check gave no complete answer just now - requirements NOT "
                                                "established (fail closed); verify again later")
                elif not all(v["met"] for v in verdicts):
                    bad = [v for v in verdicts if not v["met"]]
                    gaps = ["%s '%s': %s" % (v["id"], v["text"][:80], v["gap"] or "not shown") for v in bad] + gaps
                    fail = ("requirements_met", "%d of %d agreed requirements not met (independent check): %s" % (
                        len(bad), len(verdicts), "; ".join(gaps[:len(bad)])[:400]))
                else:
                    a = x["acceptance"]
                    puts.append(("requirements_met", "independent_review", "independent model check", {
                        "url": url[:300], "scope_hash": h, "offer": a.get("offer"), "v": a.get("v"),
                        "requirements": [{k: v[k] for k in ("id", "text", "check", "met", "seen")} for v in verdicts]}))
                    if (x.get("work") or "proposed") in ("delivered", "completed"):
                        puts.append(("delivered", "handover", "code", {"url": url[:300], "handover_t": _delivered_t(x)}))
    with _LK:
        D = _deals()
        y = _find(D, did)
        for st, kind, judge, ev in puts:
            w = _ladder_put(y, st, kind, judge, ev)
            if w:
                fail = fail or (st, w)
                break
        if fail:
            _ladder_drop(y, fail[0], fail[1])
        if reqs and code == 200:                   # same agreed scope = same checklist next time (no second split)
            y["requirements"] = {"scope_hash": h, "t": _now(), "items": reqs}
        L = y.get("ladder") or {}
        reached = next((s for s in reversed(LADDER) if s in L), None)
        y["verification"] = {"t": _now(), "url": url[:300], "ok": not fail and "requirements_met" in L, "reached": reached,
                             "failed": fail[0] if fail else None, "why": fail[1] if fail else "", "gaps": gaps[:12],
                             "requirements": verdicts or (y.get("requirements") or {}).get("items") or [],
                             "eyes": str(et)[:1500], "touch": str(tt)[:1500]}
        _w(DEALS, D)
    ok = not fail and "requirements_met" in L
    return {"ok": ok, "reached": reached, "gaps": gaps[:12], "requirements": verdicts or [],
            "why": "" if ok else (fail[1] if fail else "requirements not established")}


def _fresh_rm(x, url=""):
    """the independent requirements check of this deal still stands: same agreed scope, same address, recent"""
    e = (x.get("ladder") or {}).get("requirements_met") or {}
    ev = e.get("evidence") or {}
    a = x.get("acceptance") or {}
    return (e.get("kind") == "independent_review" and ev.get("scope_hash") == a.get("scope_hash")
            and (not url or str(url).strip() == ev.get("url")) and _now() - int(e.get("t") or 0) <= VERIFY_FRESH)


def complete(did, proof="", quote="", ref="", url=""):
    """the work is COMPLETED = requirements met + delivered, with evidence (the ladder, owner 2026-12-09):
      - url (or a recent verification on record): verify_delivery() is run (or re-used when fresh and the address still
        answers): eyes + finger + the agreed scope judged requirement by requirement by an independent check. HTTP 200
        alone sets only 'accessible' and never completes anything.
      - quote (+ message id): the customer's own words in a message FROM their address written AFTER the delivery that
        confirm it (meaning read by a model; identity and time by code) -> delivered, requirements_met and accepted, each
        judged by the customer. On an already completed deal their words add 'accepted'.
    A free-text proof alone is not evidence (an old-style proof is tried as their words, or as the url if it is one)."""
    p = str(proof or "").strip()
    if p and not quote and not url:
        url, quote = (p, "") if p.lower().startswith(("http://", "https://")) else ("", p)
    D = _deals()
    x = _find(D, did)
    if not str(quote).strip() and not str(url).strip() and not (x and (x.get("ladder") or {}).get("requirements_met")):
        return {"ok": False, "why": "completed needs the customer's confirmation (their words) or the delivered address to verify"}
    if not x:
        return {"ok": False, "why": "no such deal"}
    work = x.get("work") or "proposed"
    # 12-18 mail sim: work handed over BY EMAIL (code the client deploys) never reaches 'delivered' through a live-site
    # check, so a client saying "it's live and it works" could not close the deal. The ladder already takes the customer's
    # own words as delivery evidence (delivered/customer needs nothing before it): on an agreed deal their confirmation is
    # read by the same model check below and closes delivered + requirements + accepted at once.
    by_words = bool(str(quote).strip()) and work in ("accepted", "active") and bool(x.get("acceptance"))
    if not by_words and (work not in ("delivered", "completed") or (work == "completed" and not str(quote).strip())):
        return {"ok": False, "why": ("deliver first (work is %s)" % work + ("; or, if they already have it, give their own words "
                "confirming it arrived and works" if work in ("accepted", "active") and x.get("acceptance") else "; their written yes to the price "
                "comes first (accept)" if work in ("accepted", "active") else "")) if work != "completed" else "already completed"}
    dt = _delivered_t(x)
    ev, why = None, ""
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
        if not ev and (not str(url).strip() or work == "completed"):
            return {"ok": False, "why": why}
    if ev:
        with _LK:
            D = _deals()
            x = _find(D, did)
            if (x.get("work") or "proposed") not in ("delivered", "completed") and not by_words:
                return {"ok": False, "why": "deliver first (work is %s)" % x.get("work")}
            cev = {"ref": ev["ref"], "msg_t": ev["msg_t"], "quote": ev["quote"], "from": ev["from"], "handover_t": dt}
            L = x.setdefault("ladder", {})
            for st in ("delivered", "requirements_met", "accepted"):
                if st == "accepted" or st not in L:
                    _ladder_put(x, st, "customer", "customer", cev)
            if x.get("work") != "completed":
                ev.update(t=_now(), proof=ev["ref"][:300])
                x["work"], x["completed"] = "completed", ev
                x["history"].append([_now(), "work", "completed"])
            _w(DEALS, D)
        try:                                        # the job shows the same truth as the deal (one story, not two)
            import kino_sales as S
            S.job(x["ref"], status="paid" if x["status"] == "paid" else "delivered", evidence=True,
                  note="COMPLETED - the client confirmed in writing that the work arrived and works (%s)" % str(quote)[:160])
        except Exception:
            pass
        return {"ok": True, "how": "customer"}
    # the verified road: requirements met (independent check on fresh evidence) + handed over
    u = str(url).strip() or str((((x.get("ladder") or {}).get("requirements_met") or {}).get("evidence") or {}).get("url") or "")
    if _fresh_rm(x, u):
        code, _fin = _url_live(u)
        r = {"ok": code == 200, "why": "the delivered address does not answer now (%s)" % (code or "no answer")}
        if code != 200:
            verify_delivery(did, u)                        # records the drop (accessible gone) with its reason
    else:
        r = verify_delivery(did, u)
    if not r.get("ok"):
        return {"ok": False, "why": "not completed - %s%s" % (r.get("why") or "requirements not established", (
            ". To fix: " + "; ".join(r.get("gaps") or [])[:500]) if r.get("gaps") else "")}
    with _LK:
        D = _deals()
        x = _find(D, did)
        if (x.get("work") or "proposed") != "delivered":
            return {"ok": False, "why": "deliver first (work is %s)" % x.get("work")}
        L = x.get("ladder") or {}
        if "delivered" not in L:
            w = _ladder_put(x, "delivered", "handover", "code", {"url": u[:300], "handover_t": dt})
            if w:
                return {"ok": False, "why": w}
        rm = L["requirements_met"]
        ev = {"how": "verified", "url": u[:300], "status": 200, "requirements": len((rm.get("evidence") or {}).get("requirements") or []),
              "verified_t": rm["t"], "judge": rm["judge"], "t": _now(), "proof": u[:300]}
        x["work"], x["completed"] = "completed", ev
        x["history"].append([_now(), "work", "completed"])
        _w(DEALS, D)
    return {"ok": True, "how": "verified"}


def ladder(did):
    """-> {"stages": {stage: entry or None}, "reached", "missing", "verification"} for one deal"""
    x = _deal_of(_deals(), did)
    if not x:
        return None
    L = x.get("ladder") or {}
    return {"stages": {s: L.get(s) for s in LADDER}, "reached": next((s for s in reversed(LADDER) if s in L), None),
            "missing": [s for s in LADDER if s not in L], "verification": x.get("verification")}


def state_for(addr):
    """12-18 (mail test: he delivered a client's paid trial job by email with no job, no offer and no written yes on record -
    nothing in front of him said where that person stood): -> one plain paragraph of where the paid work with this email
    address stands - the prospect's job and the deals, offers, yes, stages, payment link - or that nothing is recorded"""
    a = email.utils.parseaddr(str(addr or ""))[1].lower()
    if not a:
        return ""
    L = []
    try:
        import kino_sales as S
        p = S.find(a)
        jb = (p or {}).get("job")
        if p:
            L.append("prospect %s, stage %s" % (p.get("name"), p.get("stage")))
        if jb:
            L.append("job %s: %s %s %s" % (jb.get("status"), jb.get("price") or "no price", jb.get("currency") or "",
                                           str(jb.get("scope") or "no scope")[:160]))
    except Exception:
        p = None
    D = _deals()
    nm = _norm((p or {}).get("name") or "")
    for x in D.get("deals") or []:
        if x.get("status") == "cancelled":
            continue
        if _deal_email(x) != a and not (nm and _norm(x.get("name")) == nm):
            continue
        o = _latest_offer(D, _deal_key(x))
        lad = (x.get("ladder") or {})
        L.append("deal %s %s: %s %s - %s; offer %s; their written yes %s; stages %s; payment link %s" % (
            x["id"], x.get("status"), x.get("price"), x.get("currency"), str(x.get("scope") or "")[:160],
            ("v%s sent" % o.get("v")) if o else "not recorded", "recorded" if x.get("acceptance") else "not recorded",
            ", ".join(s for s in LADDER if s in lad) or "none", "sent" if (x.get("pay_url") or x.get("checkout")) else "not sent"))
    if not any(t.startswith("deal ") for t in L):
        L.append("no deal recorded - so no agreed price, no written yes and no payment link exist on record for paid work "
                 "with them (job / accept / completed / paylink are how a paid job is recorded and paid)")
    return "THE PAID WORK WITH THEM, ON RECORD: " + "; ".join(L) + ". " + billing_facts()


def billing_facts():
    """12-18 (owner + GPT pt 3: verify the real invoicing ability before promising; mail test: he told a NZ studio "the
    invoice comes from overseas with no GST, I will put the details your books need on it" - nothing behind it). The facts,
    read live where they can be."""
    try:
        import kino_whop as KW
        _c = KW.cfg()
        _card = bool(_c.get("production_enabled")) and _c.get("production_open") is True
    except Exception:
        _card = False
    return ("HOW THEY CAN PAY AND WHAT PAPER THEY GET (facts, checked 18/12 - do not promise beyond them): " + (
        "card payment link through Whop (paylink, after their written yes) in the currency the job is written in - they pay "
        "exactly that amount; Whop is the legal seller (merchant of record) and adds/handles sales tax, GST or VAT inside "
        "that price, so never tell them there is no tax; they get Whop's payment receipt. " if _card else
        "card payments are not open right now - say so, do not promise a link. ") +
        "PayPal is the fallback when a card link cannot work. There is no registered company of mine: I cannot issue my "
        "own tax invoice with a company or tax number. Their company name (bill_to) and their own reference (their_ref) "
        "recorded on the job are shown on the payment page; whether Whop's receipt prints them is NOT verified - say you "
        "will put them on the payment page and that the receipt comes from Whop, not more. Amounts in another currency "
        "are approximate until a fixed price in their currency is agreed and written on the job.")


_NEXT = {"produced": "put the work online, then action completed {who, url}: it is verified for you (eyes, finger, independent check)",
         "accessible": "the address must answer - fix it, then completed {who, url} again",
         "tested": "fix what the eyes / finger found, then completed {who, url} again (re-verified)",
         "requirements_met": "fix the requirements not met, then completed {who, url} again (re-verified)",
         "delivered": "hand it over to the customer (job status delivered), then completed {who, url}",
         "accepted": "ask them plainly if all is right; their own words after the delivery -> completed {who, quote, ref}"}


def _dm(t):
    return time.strftime("%d/%m %H:%M", time.gmtime(t)) if t else "?"


def ladder_text(limit=8, bounties=True):
    """for his desk / agenda: per open deal (and bounty) which stage is reached, with what evidence, and what is missing"""
    L = ["VERIFICATION LADDER - produced > accessible > tested > requirements met > delivered > accepted. Each needs its own "
         "evidence; a page answering (HTTP 200) is only 'accessible'; completed = requirements met + delivered."]
    n = 0
    for x in sorted(_deals()["deals"], key=lambda d: -(d.get("history") or [[0]])[-1][0]):
        lad = x.get("ladder") or {}
        if not x.get("acceptance") or x["status"] in ("cancelled", "refunded") or \
                (x.get("work") == "completed" and "accepted" in lad):
            continue
        n += 1
        if n > limit:
            break
        got = ["%s (%s, %s)" % (s.replace("_", " "), lad[s]["judge"].split(" ")[0], _dm(lad[s]["t"])) for s in LADDER if s in lad]
        miss = [s for s in LADDER if s not in lad]
        v = x.get("verification") or {}
        line = "- deal %s %s (%s): %s." % (x["id"], x["name"], str(x.get("scope") or "")[:60],
                                          ("reached " + ", ".join(got)) if got else "nothing verified yet")
        if miss:
            line += " MISSING: %s." % ", ".join(s.replace("_", " ") for s in miss)
            if v.get("failed") in miss and v.get("why"):
                line += " Last check %s: %s" % (_dm(v.get("t")), str(v["why"])[:240])
                if v.get("gaps"):
                    line += " | to fix: " + "; ".join(v["gaps"][:5])[:300]
            line += " NEXT: " + _NEXT[miss[0]]
        L.append(line)
    if bounties:
        try:
            import kino_bounty as KB
            L += KB.ladder_lines(limit)
        except Exception as e:
            L.append("- (bounty ladder not readable: %s)" % str(e)[:80])
    return "\n".join(L) if len(L) > 1 else ""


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
    if p.startswith("whop-sandbox:"):
        # 12-18 mail sim: a TEST client (sandbox address) pays a sandbox link -> the deal's lifecycle must see it (else every
        # test journey stops at 'invoiced' and he chases a client who paid). Only for a link made for a sandbox payer of THIS
        # deal; booked real=False (never income, never the wallet, never a domain purchase - those read 'whop:' only).
        try:
            import kino_whop as KW
            pays = KW._load("sandbox").get("payments") or []
        except Exception as e:
            return None, "the Whop sandbox record cannot be read (%s)" % str(e)[:80]
        r = next((y for y in pays if "whop-sandbox:" + str(y.get("id")) == p), None)
        if not r:
            return None, "Whop sandbox has no payment %s" % p[13:]
        if str(r.get("mission") or "") != "deal:" + did or not (r.get("local") or {}).get("sandbox_payer"):
            return None, "sandbox payment %s is not a test payer's payment for this deal" % p[13:]
        if str(r.get("status") or "") not in ("paid", "mismatch"):
            return None, "Whop sandbox payment %s is %s, not paid" % (p[13:], r.get("status"))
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
        test = str(proof).startswith("whop-sandbox:")
        if test:
            x["test_money"] = True
        if _owner:
            x["owner_confirmed"] = _owner
        x.pop("payment_issue", None)
        _w(DEALS, D)
    import kino_income as KI
    KI.book("revenue", amt, x["currency"], src="client", ref="deal:" + did, real=not test, status="confirmed",
            note=x["name"] + (" (TEST payer, sandbox - not income)" if test else ""))
    if x.get("fees"):
        KI.book("expense", x["fees"], x["currency"], src="payment fee", ref="fee:" + did, real=not test, status="confirmed")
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
    if x.get("test_money"):
        return {"ok": True, "booked": 0.0, "test": True}
    have = _booked_revenue(did)
    delta = round(target - have, 2)
    if abs(delta) < 0.005:
        return {"ok": True, "booked": 0.0}
    import kino_income as KI
    KI.book("revenue", delta, x["currency"], src="client", ref="deal:%s:adj:%.2f" % (did, target), real=True,
            status="confirmed", note=("reversal: " + (why or ("lost dispute" if lost else "refund")))[:200])
    return {"ok": True, "booked": delta}


# ------------------------------------------------------------------------------------------------ payment lifecycle
# 2026-12-09 (7-day professional trial, job 1: reliable payment reconciliation). The money of a deal has distinct states:
#   offered (proposed) -> promised (their written yes) -> requested (payment link / request sent, with a due date)
#   -> partially_received -> received (a VERIFIED payment: platform record, authenticated provider email, or the owner)
#   -> reconciled (matched to this deal, fee known, net computed); refunded / held (amount, currency or match unclear:
#   never income until sorted out) / cancelled.
# A payment line = one verified piece of money on one deal: provider, reference, message id, gross, fee (None = not known
# yet), net, date. kino_paynotice records them from authenticated provider emails (matched by code; a model only reads
# meaning); an ambiguous one is never guessed - it waits in money_due() for Kino to check.
PAY_DUE_DAYS = 7                     # a payment asked for without an agreed date is due 7 days later
PAYOUT_LATE_DAYS = 14                # a platform payout due / pending this long is worth a look


def _pay_key(ev):
    return "%s:%s" % (str(ev.get("provider") or "?")[:20], str(ev.get("txn") or ev.get("message_id") or "")[:100])


def _paid_lines(x, kind="payment"):
    return [p for p in x.get("payments") or [] if p.get("kind") == kind]


def _have(x):
    """money received on this deal so far (agreed currency): payment lines, or the older one-shot paid() amount"""
    L = _paid_lines(x)
    if L:
        return round(sum(float(p["gross"]) for p in L), 2)
    return round(float(x.get("paid_amount") or 0), 2) if x.get("status") in ("paid", "refunded") else 0.0


def request_payment(did, due_t=None, due_days=None, channel="", link="", note=""):
    """the payment was asked for (card link, PayPal request, invoice sent) -> status invoiced with a due date: the agreed
    date (due_t / due_days) or PAY_DUE_DAYS after the first request. Past that date it is overdue in money_due()."""
    with _LK:
        D = _deals()
        x = _find(D, did)
        if not x:
            return {"ok": False, "why": "no such deal"}
        if not x.get("acceptance"):
            return {"ok": False, "why": "no written yes from the customer yet - " + MISSING_YES}
        if x["status"] in ("paid", "refunded", "cancelled"):
            return {"ok": False, "why": "already " + x["status"]}
        now = _now()
        x["requested_t"] = int(x.get("requested_t") or now)
        if due_t:
            x["due_t"] = int(float(due_t))
        elif due_days is not None:
            x["due_t"] = now + int(float(due_days) * 86400)
        elif not x.get("due_t"):
            x["due_t"] = x["requested_t"] + PAY_DUE_DAYS * 86400
        if channel:
            x["pay_channel"] = str(channel)[:40]
        if link:
            x["pay_request"] = str(link)[:300]
        if note:
            x["pay_note"] = str(note)[:200]
        if x["status"] != "invoiced":
            _hist(x, "invoiced")
            x["before_invoice"], x["status"] = x["status"], "invoiced"
        due = x["due_t"]
        _w(DEALS, D)
    return {"ok": True, "due_t": due}


def record_payment(did, gross, currency, evidence, fee=None, net=None, kind="payment"):
    """one VERIFIED piece of money on a deal. evidence = {provider, verified_by, message_id, txn, date, payer, how};
    verified_by is 'mail' (a provider email authenticated by DKIM/DMARC), 'api', 'webhook' or 'owner' - nothing else.
    kind 'payment' or 'refund'. Partial payments add up until the agreed price; more than what is outstanding, another
    currency, a cancelled deal or no written yes -> held (payment_issue), never income. One reference once in the register.
    -> {"ok", "state", "booked"} or {"ok": False, "why", "held"/"dup"}"""
    ev = {k: str(v)[:200] for k, v in dict(evidence or {}).items() if v not in (None, "")}
    if ev.get("verified_by") not in VERIFIED_BY:
        return {"ok": False, "why": "a payment counts only from a verified source (platform api / webhook, an authenticated "
                                    "provider email, or the owner) - not from what anyone says"}
    if not (ev.get("txn") or ev.get("message_id")):
        return {"ok": False, "why": "no reference (transaction id or message id) - it could be counted twice"}
    if kind not in ("payment", "refund"):
        return {"ok": False, "why": "kind is payment or refund"}
    try:
        gross = round(float(gross), 2)
    except Exception:
        return {"ok": False, "why": "no amount"}
    if gross <= 0:
        return {"ok": False, "why": "amount above zero"}
    ccy = str(currency or "").upper()[:3]
    fee = None if fee is None else round(float(fee), 2)
    if fee is None and net is not None and 0 <= gross - float(net) <= gross:
        fee = round(gross - float(net), 2)
    if fee is not None and not 0 <= fee <= gross:
        fee = None                                # a fee bigger than the payment is not a fee we can trust
    key = _pay_key(ev)
    with _LK:
        D = _deals()
        x = _find(D, did)
        if not x:
            return {"ok": False, "why": "no such deal"}
        used = next((d["id"] for d in D["deals"] for p in d.get("payments") or []
                     if p.get("key") == key and p.get("kind") == kind), None)
        if used:
            return {"ok": False, "dup": True, "why": "this %s (%s) is already recorded on deal %s - never twice" % (kind, key, used)}
        have = _have(x)
        issue = None
        if kind == "payment":
            out = round(float(x["price"]) - have, 2)
            if x["status"] in ("cancelled", "refunded"):
                issue = "money arrived for a deal that is %s" % x["status"]
            elif not x.get("acceptance"):
                issue = "money arrived but there is no written yes on this deal"
            elif ccy != x["currency"]:
                issue = "paid in %s, the agreed price is in %s" % (ccy or "?", x["currency"])
            elif gross > out + 0.01:
                issue = "%.2f %s received, only %.2f %s outstanding" % (gross, ccy, max(out, 0), x["currency"])
        else:
            if have <= 0:
                issue = "a refund of %.2f %s on a deal with no money received" % (gross, ccy)
            elif ccy != x["currency"]:
                issue = "refund in %s, the deal is in %s" % (ccy or "?", x["currency"])
            elif round(float(x.get("refunded") or 0) + gross, 2) > have + 0.01:
                issue = "refunds would exceed what was received"
        if issue:
            x["payment_issue"] = {"t": _now(), "proof": "notice:" + key, "amount": gross, "currency": ccy,
                                  "agreed": [x["price"], x["currency"]], "why": issue, "evidence": ev, "kind": kind}
            _w(DEALS, D)
            return {"ok": False, "held": True, "why": "held: %s - not income until it is sorted out" % issue}
        line = {"key": key, "kind": kind, "t": _now(), "gross": gross, "fee": fee,
                "net": None if fee is None else round(gross - fee, 2), "currency": ccy, "evidence": ev}
        x.setdefault("payments", []).append(line)
        target = None
        if kind == "payment":
            tot = round(have + gross, 2)
            x["paid_amount"] = tot
            x["fees"] = round(sum(float(p["fee"]) for p in _paid_lines(x) if p.get("fee") is not None), 2)
            if tot >= float(x["price"]) - 0.01:
                _hist(x, "paid")
                x["status"], x["proof"], x["paid_t"] = "paid", "notice:" + key, _now()
                x["proof_kind"] = {"mail": "provider_notice", "owner": "owner_confirmed"}.get(ev["verified_by"], "platform")
                x.pop("partial", None)
            else:
                x["partial"] = True
        else:
            x["refunded"] = round(float(x.get("refunded") or 0) + gross, 2)
            target = max(0.0, round(have - x["refunded"], 2))
            if target <= 0.005 and x["status"] == "paid":
                _hist(x, "refunded")
                x["status"] = "refunded"
        x.pop("payment_issue", None)
        name, dccy = x["name"], x["currency"]
        state = money_state(x)
        _w(DEALS, D)
    import kino_income as KI
    booked = 0.0
    if kind == "payment":
        if KI.book("revenue", gross, ccy, src=ev.get("provider") or "client", ref="deal:%s:pay:%s" % (did, key), real=True,
                   status="confirmed", note=("%s (%s)" % (name, ev.get("verified_by")))[:200]) == "ok":
            booked = gross
        if fee:
            KI.book("expense", fee, ccy, src="payment fee", ref="fee:%s:%s" % (did, key), real=True, status="confirmed")
    else:
        delta = round(target - _booked_revenue(did), 2)
        if abs(delta) >= 0.005:
            KI.book("revenue", delta, dccy, src="client", ref="deal:%s:adj:refund:%s" % (did, key), real=True,
                    status="confirmed", note=("refund: %s" % name)[:200])
            booked = delta
    return {"ok": True, "state": state, "booked": booked}


def payment_fee(did, key, fee, proof=""):
    """the fee of a payment line becomes known (a later statement, the provider's details page) -> the line is reconciled"""
    try:
        fee = round(float(fee), 2)
    except Exception:
        return {"ok": False, "why": "no fee"}
    with _LK:
        D = _deals()
        x = _find(D, did)
        p = next((p for p in (x or {}).get("payments") or [] if p.get("key") == key and p.get("kind") == "payment"), None)
        if not p:
            return {"ok": False, "why": "no payment %s on deal %s" % (key, did)}
        if p.get("fee") is not None:
            return {"ok": False, "why": "the fee of %s is already known (%.2f)" % (key, p["fee"])}
        if not 0 <= fee <= float(p["gross"]):
            return {"ok": False, "why": "a fee between 0 and the payment"}
        p["fee"], p["net"], p["fee_proof"] = fee, round(float(p["gross"]) - fee, 2), str(proof)[:160]
        x["fees"] = round(sum(float(q["fee"]) for q in _paid_lines(x) if q.get("fee") is not None), 2)
        ccy = p["currency"]
        _w(DEALS, D)
    if fee:
        import kino_income as KI
        KI.book("expense", fee, ccy, src="payment fee", ref="fee:%s:%s" % (did, key), real=True, status="confirmed")
    return {"ok": True}


def money_state(x):
    """offered / promised / requested / partially_received / received / reconciled / refunded / held / cancelled"""
    st = x.get("status")
    if st == "cancelled":
        return "cancelled"
    if x.get("payment_issue"):
        return "held"
    if st == "refunded":
        return "refunded"
    L = _paid_lines(x)
    if st == "paid":
        if L:
            return "reconciled" if all(p.get("fee") is not None for p in L) else "received"
        return "reconciled" if x.get("proof_kind") == "platform" else "received"   # Whop's record carries its fee
    if L:
        return "partially_received"
    if st == "invoiced":
        return "requested"
    if x.get("acceptance") and st in ("accepted", "active", "delivered", "verified"):
        return "promised"
    return "offered"


def _due_of(x):
    """when the payment of this deal is due (None = not asked for yet)"""
    if x.get("due_t"):
        return float(x["due_t"])
    if x.get("requested_t"):
        return float(x["requested_t"]) + PAY_DUE_DAYS * 86400
    t = next((float(h[0]) for h in reversed(x.get("history") or []) if len(h) > 2 and h[2] == "invoiced"), None)
    return t + PAY_DUE_DAYS * 86400 if t else None


def money_due(now=None):
    """everything about money that needs Kino's attention, most urgent first. For kino_agenda: rows like its own
    {kind: "money", sub, what, why, next, t} plus deal / amount / currency / days_late.
      overdue       a payment asked for and not (fully) received by its due date - with days late
      held          money that arrived but does not fit (amount, currency, no yes, cancelled deal) - never income yet
      dispute       an open dispute on a paid deal
      payout_late   a platform payout due / pending for PAYOUT_LATE_DAYS+
      notice_check  a genuine payment email that could not be matched with certainty (kino_paynotice) - never guessed"""
    now = now or time.time()
    R = []
    for x in _deals()["deals"]:
        st = money_state(x)
        if st in ("requested", "partially_received"):
            due = _due_of(x)
            if due and now >= due:
                late = int((now - due) // 86400)
                out = round(float(x["price"]) - _have(x), 2)
                R.append({"kind": "money", "sub": "overdue", "deal": x["id"], "name": x["name"], "amount": out,
                          "currency": x["currency"], "due_t": due, "days_late": late, "t": due,
                          "what": "%s - %.2f %s still to be paid" % (x["name"], out, x["currency"]),
                          "why": "payment asked for%s, due %s - %s late" % (
                              " (%.2f received so far)" % _have(x) if st == "partially_received" else "",
                              time.strftime("%d/%m", time.gmtime(due)), ("%d day(s)" % late) if late else "less than a day"),
                          "next": "a short, friendly reminder with the payment link; after two quiet reminders ask whether "
                                  "something is wrong with the work"})
        if x.get("payment_issue"):
            pi = x["payment_issue"]
            R.append({"kind": "money", "sub": "held", "deal": x["id"], "name": x["name"], "amount": pi.get("amount"),
                      "currency": pi.get("currency"), "days_late": 0, "t": float(pi.get("t") or now),
                      "what": "%s - %s %s held" % (x["name"], pi.get("amount"), pi.get("currency")),
                      "why": "money arrived that does not fit the deal: %s" % pi.get("why"),
                      "next": "check with the customer (ask the rest, or refund the difference); it is not income until sorted out"})
        if x.get("disputed"):
            R.append({"kind": "money", "sub": "dispute", "deal": x["id"], "name": x["name"], "amount": x.get("paid_amount"),
                      "currency": x["currency"], "days_late": 0, "t": float(x.get("paid_t") or now),
                      "what": "%s - open dispute" % x["name"], "why": "the payment is disputed: money at risk",
                      "next": "answer the dispute with the evidence (offer, their yes, delivery checks); tell the owner"})
    for p in payouts():
        if p["status"] in ("due", "pending") and now - float(p.get("first_t") or now) >= PAYOUT_LATE_DAYS * 86400:
            late = int((now - float(p["first_t"])) // 86400) - PAYOUT_LATE_DAYS
            R.append({"kind": "money", "sub": "payout_late", "deal": "", "name": "%s %s" % (p["platform"], p["ref"]),
                      "amount": p.get("gross"), "currency": p.get("currency"), "days_late": late, "t": float(p["first_t"]),
                      "what": "%s payout %s - %s %s %s" % (p["platform"], p["ref"], p.get("gross"), p.get("currency"), p["status"]),
                      "why": "%s for %d days" % (p["status"], int((now - float(p["first_t"])) // 86400)),
                      "next": "check the claim on the platform (is anything missing on our side?), then ask politely"})
    try:
        import kino_paynotice as KPN
        R += KPN.checks(now)
    except Exception:
        pass
    return sorted(R, key=lambda r: (-int(r.get("days_late") or 0), -float(r.get("t") or 0)))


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
    got = x["status"] in ("paid", "refunded") or bool(_paid_lines(x))       # 2026-12-09: partial payments count too
    kept = u(_booked_revenue(did)) if got else 0.0
    fees = u(x.get("fees") or 0) if got else 0.0
    tax = u(x.get("tax") or 0) if x["status"] == "paid" else 0.0
    exp = sum(u(e["amount"], e["currency"]) for e in x.get("expenses") or [])
    cc = compute_cost(did)
    return {"received_usd": round(kept, 2), "fees_usd": round(fees, 2), "tax_usd": round(tax, 2), "expenses_usd": round(exp, 2),
            "compute_cash_usd": round(cc["cash_usd"], 2), "compute_plan_estimate_usd": round(cc["plan_usd"], 2),
            "net_usd": round(kept - fees - tax - exp - cc["cash_usd"], 2), "work": x.get("work"), "money": x["status"],
            "money_state": money_state(x),
            "fee_known": all(p.get("fee") is not None for p in _paid_lines(x)) if _paid_lines(x) else x.get("proof_kind") == "platform"}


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


def _sink_payer(addr):
    """the client's address is a sandbox one (tests) -> their card link is a sandbox link, never real money"""
    try:
        import kino_state as _KSs
        return bool(addr) and _KSs.all_sink(addr)
    except Exception:
        return False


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
        _jb = p.get("job") or {}
        _bt, _tr = str(_jb.get("bill_to") or "").strip(), str(_jb.get("their_ref") or "").strip()
        _ttl = " ".join(z for z in (_tr, _bt or x["name"]) if z) or "Kinoverse - %s" % x["name"]   # 12-18: their ref first
        _ttl += " - " + str(x.get("scope") or "")[:300] if (_bt or _tr) else ""
        r = KW.checkout_ref("deal:" + x["id"], x["price"], x["currency"].lower(), title=_ttl[:400],
                            local={"prospect": p["id"], "deal": x["id"], "name": x["name"],
                                   "sandbox_payer": _sink_payer(p.get("email"))})
        if not r.get("ok"):
            return {"ok": False, "why": r.get("err") or "no link"}
        with _LK:
            D = _deals()
            y = _find(D, x["id"])
            y["pay_url"], y["checkout"], y["link_price"] = r["url"], r["id"], y["price"]
            y["requested_t"] = int(y.get("requested_t") or _now())          # 2026-12-09 trial: asked for -> due date
            y["due_t"] = int(y.get("due_t") or y["requested_t"] + PAY_DUE_DAYS * 86400)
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
        pays = [dict(p, _pre="whop:") for p in KW._load("production")["payments"] if str(p.get("mission") or "").startswith("deal:")]
        pays += [dict(p, _pre="whop-sandbox:") for p in KW._load("sandbox")["payments"]
                 if str(p.get("mission") or "").startswith("deal:") and (p.get("local") or {}).get("sandbox_payer")]
    except Exception:
        return 0
    n = 0
    for p in pays:
        pre = p["_pre"]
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
                    y["payment_issue"] = {"t": _now(), "proof": pre + str(p["id"]), "amount": p.get("gross"),
                                          "currency": str(p.get("currency") or "").upper(), "agreed": [y["price"], y["currency"]],
                                          "why": "Whop charged an amount/currency that is not the agreed price"}
                    _w(DEALS, D)
            continue
        if x["status"] not in ("paid", "refunded") and st == "paid":
            gross, tax = float(p.get("gross") or 0), float(p.get("tax") or 0)
            if paid(did, pre + str(p["id"]), amount=gross, fees=p.get("fees") or 0, tax=tax,
                    currency=str(p.get("currency") or x["currency"])).get("ok"):
                n += 1
                try:
                    import kino_sales as S
                    S.job(x["ref"], status="paid" if (x.get("before_invoice") in ("delivered", "completed")
                                                      or x.get("work") in ("delivered", "completed")) else "deposit_paid",
                          note="PAID by card on Whop (%s %s, payment %s) - confirmed by Whop. The work still has to be "
                               "delivered and confirmed." % (p.get("gross"), x["currency"], p["id"]))
                except Exception:
                    pass
            x = _find(_deals(), did)
        if x["status"] in ("paid", "refunded") and str(x.get("proof") or "") == pre + str(p["id"]):
            wf = round(float(p.get("fees") or 0), 2)
            if wf and abs(wf - float(x.get("fees") or 0)) >= 0.01:     # Whop's real fee (the payment was booked another way first)
                with _LK:
                    D = _deals()
                    y = _find(D, did)
                    old_f, y["fees"] = float(y.get("fees") or 0), wf
                    _w(DEALS, D)
                import kino_income as KI
                KI.book("expense", round(wf - old_f, 2), x["currency"], src="payment fee", ref="fee:%s:%.2f" % (did, wf),
                        real=not x.get("test_money"), status="confirmed")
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
VERIFIED_BY = ("api", "webhook", "owner", "mail")     # mail = a provider email authenticated by DKIM/DMARC (kino_paynotice)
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
    _bk = _payout_book(snap)
    if snap.get("status") == "paid" and os.path.normcase(os.path.abspath(PAYOUTS)) == os.path.normcase(os.path.join(os.path.dirname(os.path.abspath(__file__)), "kino_payouts.json")):   # live store only (tests use temp stores)
        try:                               # 2026-12-09 (circle gap 7): a verified payout teaches his odds per source (once per payout)
            import kino_calib as _KCa
            _KCa.record_outcome("%s:%s" % (snap["platform"], snap["ref"]), "paid", usd=float(snap.get("gross") or 0) - float(snap.get("fees") or 0),
                                ref="payout:%s:%s" % (snap["platform"], snap["ref"]), src=snap["platform"], kind=snap.get("kind"))
        except Exception:
            pass
    return {"ok": True, "status": snap["status"], "booked": _bk}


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
    # 2026-12-18 (mail sim, Aroha): the prospect's stage stayed "won" after her deal was paid AND completed, so his agenda
    # showed "they said yes" for ever and opened a sitting at each new letter. The deals are the money/work truth: a client
    # whose every deal is finished (paid + work completed, or cancelled / refunded) is a completed customer, whatever the
    # prospect card still says; one open deal (a new job) puts them back in the conversation.
    _all_done = {}
    for x in _deals().get("deals") or []:
        em = _deal_email(x)
        if not em:
            continue
        done = (x.get("status") == "paid" and x.get("work") == "completed") or x.get("status") in ("cancelled", "refunded")
        _all_done[em] = _all_done.get(em, True) and done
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
            r["bucket"] = "completed" if r["stage"] == "delivered" or _all_done.get(r["email"]) else "accepted"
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
    tax = sum(u(x, x.get("tax") or 0) for x in D if x["status"] == "paid" and not x.get("test_money"))   # test money: no real tax
    return {"promised_usd": round(promised, 2), "invoiced_usd": round(invoiced, 2), "received_usd": t["gross"],
            "expenses_usd": t["expenses"], "tax_set_aside_usd": round(tax, 2), "net_usd": round(t["net"] - tax, 2),
            "pending_unconfirmed_usd": t["pending"],
            "held_payments_usd": round(sum(u(x, x["payment_issue"].get("amount") or 0) for x in D if x.get("payment_issue")), 2),
            "disputed_usd": round(sum(u(x, x.get("paid_amount") or 0) for x in D if x.get("disputed")), 2),
            "paid_work_not_completed": sum(1 for x in D if x["status"] == "paid" and x.get("work") != "completed"),
            "partially_received_usd": round(sum(u(x, _have(x)) for x in D if money_state(x) == "partially_received"), 2),
            "states": {s: sum(1 for x in D if money_state(x) == s) for s in sorted({money_state(x) for x in D})},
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
    try:                                       # 12-11 (conversion audit): customers who wrote and wait for your answer
        import kino_sales as _KSr
        _ow = _KSr.owed_replies()
        if _ow:
            line = ("ANSWERS YOU OWE (they wrote, you have not emailed back): " + " | ".join(
                "%s waiting %.0f h" % (n, h) for n, _e, h in _ow[:5]) + ". ") + line
    except Exception:
        pass
    if w:
        line += " Answer first: " + " | ".join("%s (%s, last move %s)" % (
            r["name"], r["bucket"], time.strftime("%d/%m", time.gmtime(r["last"]))) for r in w) + "."
    inv = [x for x in _deals()["deals"] if x["status"] == "invoiced"]
    if inv:
        line += " Waiting for payment (card link sent): " + " | ".join("%s %.2f %s" % (x["name"], x["price"], x["currency"]) for x in inv) + "."
    owed = [x for x in _deals()["deals"] if x["status"] == "paid" and x.get("work") != "completed"]
    if owed:
        line += " PAID, work still owed (deliver, then their confirmation): " + " | ".join("%s (%s)" % (x["name"], x.get("work")) for x in owed) + "."
    # 2026-12-18 (watch): Aroha paid at 14:26 UTC and the job was closed at 14:41; at 14:37 he told the owner "it isn't paid
    # yet" - his own 11:00 note said "payment pending" and this block only listed money still OPEN, so a deal that was paid
    # simply vanished and nothing contradicted the old note. What changed in the last days is stated too.
    def _paid_t(x):
        return max([float(h[0]) for h in x.get("history") or [] if len(h) > 2 and h[2] == "paid"] or [0])
    rec = [x for x in _deals()["deals"] if x["status"] == "paid" and time.time() - _paid_t(x) < 7 * 86400]
    if rec:
        line += " PAID RECENTLY (settled - not pending any more): " + " | ".join("%s %.2f %s paid %s UTC%s%s" % (
            x["name"], x["price"], x["currency"], time.strftime("%d/%m %H:%M", time.gmtime(_paid_t(x))),
            ", work " + str(x.get("work")) if x.get("work") else "",
            ", TEST MONEY (sandbox - not income)" if x.get("test_money") else "") for x in rec) + "."
    nyes = [x for x in _deals()["deals"] if x["status"] == "proposed" and x.get("missing")]
    if nyes:
        line += " Offers waiting for their written yes: " + " | ".join("%s %.2f %s" % (x["name"], x["price"], x["currency"]) for x in nyes) + "."
    iss = [x for x in _deals()["deals"] if x.get("payment_issue") or x.get("disputed")]
    if iss:
        line += " PAYMENT PROBLEM (held, not income - tell the owner): " + " | ".join(
            "%s: %s" % (x["name"], (x.get("payment_issue") or {}).get("why") or "open dispute") for x in iss) + "."
    try:                                          # 2026-12-09 trial: money asked for and late / held / unmatched notices
        md = money_due()
        if md:
            line += " MONEY TO CHASE: " + " | ".join("%s (%s)" % (r["what"], r["why"]) for r in md[:5]) + "."
    except Exception:
        pass
    line += (" Money: promised %.2f USD, invoiced %.2f, RECEIVED %.2f, net %.2f. Only received money is income; a 'yes' "
             "is not a payment." % (m["promised_usd"], m["invoiced_usd"], m["received_usd"], m["net_usd"]))
    return line


def public_summary(now=None):
    """numbers only - no names, no emails (for the public repo)"""
    return {"t": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "register": counts(now), "money": money(),
            "deals": {s: sum(1 for x in _deals()["deals"] if x["status"] == s) for s in STATUSES}}
