"""
kino_paynotice.py (2026-12-09, 7-day professional trial, job 1: reliable payment reconciliation).

Payment notices that reach Kino's own mailbox (kino_mail.check hands every new mail to on_mail) become verified money on the
right deal / payout - or an item for Kino to check. Never a guess.

  1. authenticate (code): the sender's domain belongs to a payment provider (PayPal, NOWPayments, BountyHub, Whop) AND the
     mailbox's own verdict (Gmail's first Authentication-Results header) says the provider's DKIM / DMARC passed for that
     domain. A mail that only CLAIMS to be from PayPal counts as nothing (kept as 'unauthenticated'). A notice the owner
     forwards from his own Gmail (DMARC pass) counts as the owner's confirmation.
  2. read (model, meaning only): is this a payment notice, what happened (money received / refund sent / payout sent),
     amount, currency, fee, net, transaction id, payer, memo, test or real. Then code checks that every number and id the
     model gave is literally written in the mail - an invented figure is dropped.
  3. match (code first): a reference written in the mail (deal id, checkout id, KINO-<order>, bounty id) or the payer's
     address = a strong signal; it must also fit the amount + currency (partial payments allowed on deals). Without one,
     the model may point at ONE of the amount-fitting open items, and only when it is sure and the amount is exact.
     Anything else -> 'check' (money_due() shows it; Kino asks the customer / looks, then resolve()).
  4. apply: deal -> kino_register.record_payment (partial / full / refund, fee and net, evidence: message id, provider,
     transaction, date); platform payout -> kino_register.payout(..., verified_by="mail"); a kino_pay order (shop / chat job,
     owner-confirmed by design) -> matched and shown for confirmation, not booked here. Whop notices only corroborate:
     Whop's webhook + API re-read stay the source of truth.

Store: kino_paynotices.json (git-ignored; private).  Tests: READ / WHICH hooks (no model, no network).
"""
import email.utils
import json
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_paynotices.json")
LOG = os.path.join(HERE, "kino_paynotice.log")
_LK = __import__("kino_state").xlock("kino_paynotice")
PROVIDERS = {"paypal": ("paypal.com", "paypal.fr", "paypal.de", "paypal.co.uk", "paypal.es", "paypal.it", "paypal.be",
                        "paypal.ca", "paypal.com.au"),
             "nowpayments": ("nowpayments.io",),
             "bountyhub": ("bountyhub.dev",),
             "whop": ("whop.com",)}
OPEN = ("check", "unmatched", "unreadable", "held", "matched_order")      # states that wait for Kino
MAX_TRIES = 4
READ = None           # tests: (notice) -> dict like the model's answer, or None (could not read)
WHICH = None          # tests: (notice, reading, candidates) -> {"id", "sure", "why"} or None


def _log(line):
    try:
        open(LOG, "a", encoding="utf-8").write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _load():
    for i in range(5):
        try:
            with open(STORE, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return {"notices": []}
        except PermissionError:
            time.sleep(0.03 * (i + 1))
        except Exception:
            return {"notices": []}
    return {"notices": []}


def _mut(fn):
    with _LK:
        d = _load()
        r = fn(d)
        tmp = "%s.%d.tmp" % (STORE, os.getpid())
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, STORE)
        return r


def _owner():
    try:
        import kino_mail as KM
        return KM.OWNER_EMAIL
    except Exception:
        return ""


# ------------------------------------------------------------------------------------------------ 1. authenticate (code)
def _in(dom, ds):
    return any(dom == d or dom.endswith("." + d) for d in ds)


def authenticate(item):
    """-> (provider, verified_by, why). verified_by 'mail' = the provider's own signature passed; 'owner' = forwarded by
    the owner from his verified Gmail; None = counts as nothing (provider is set when the mail only claims a provider)."""
    addr = email.utils.parseaddr(str(item.get("from") or ""))[1].lower()
    dom = addr.rsplit("@", 1)[-1] if "@" in addr else ""
    if addr and addr == _owner().lower():
        return ("owner", "owner", "") if item.get("auth_gmail") else ("owner", None, "the owner's address without Gmail's DMARC pass")
    prov = next((p for p, ds in PROVIDERS.items() if _in(dom, ds)), None)
    if not prov:
        return None, None, "not from a payment provider"
    ar = str(item.get("auth") or "")
    if not ar.strip().lower().startswith("mx.google.com"):
        return prov, None, "no mailbox verdict on the sender - cannot be authenticated"
    ds = PROVIDERS[prov]
    for seg in ar.split(";"):
        s = seg.strip().lower()
        m = re.match(r"dmarc=pass\b.*?\bheader\.from=([a-z0-9.-]+)", s)
        if m and m.group(1) == dom and _in(m.group(1), ds):
            return prov, "mail", ""
        m = re.match(r"dkim=pass\b.*?\bheader\.(?:i|d)=@?([a-z0-9.-]+)", s)
        if m and _in(m.group(1), ds):
            return prov, "mail", ""
    return prov, None, "the provider's signature (DKIM / DMARC) did not pass - a forged sender counts as nothing"


def on_mail(item):
    """a new mail from kino_mail.check -> kept as a notice when it is from a payment provider (or the owner); no model here"""
    prov, vb, why = authenticate(item)
    if not prov:
        return None
    if prov == "owner" and not _amounts(str(item.get("subject") or "") + " " + str(item.get("text") or "")):
        return None                               # the owner's ordinary mail: no money figure in it, nothing to read
    nid = str(item.get("id") or "")[-60:]
    if not nid:
        return None
    rec = {"id": nid, "provider": prov, "verified_by": vb, "from": str(item.get("from") or "")[:160],
           "subject": str(item.get("subject") or "")[:200], "date": str(item.get("date") or "")[:60],
           "t": float(item.get("t") or time.time()), "text": str(item.get("text_lines") or item.get("text") or "")[:5000],
           "state": "new" if vb else "unauthenticated", "why": why, "tries": 0, "log": []}

    def f(d):
        if any(n["id"] == nid for n in d["notices"]):
            return None
        d["notices"].append(rec)
        d["notices"] = d["notices"][-500:]
        return nid
    r = _mut(f)
    if r:
        _log("NOTICE %s from %s (%s)%s" % (nid, prov, vb or "NOT authenticated", "" if vb else ": " + why))
    return r


# ------------------------------------------------------------------------------------------------ 2. read (model + code)
_NUM = r"\d{1,3}(?:[ ,.  ]\d{3})*(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
_CCY = r"(?:[$€£]|USD|EUR|GBP|CHF|CAD|AUD|USDT|USDC|XAF|XOF)"


def _amounts(text):
    """money figures written next to a currency sign or code (code may parse amounts)"""
    t = str(text or "")
    return re.findall(r"%s\s?(?:%s)|(?:%s)\s?%s" % (_CCY, _NUM, _NUM, _CCY), t)


def _num_forms(v):
    v = round(float(v), 2)
    i, c = int(v), int(round(v * 100)) % 100
    forms = {"%.2f" % v, ("%.2f" % v).replace(".", ","), "{:,.2f}".format(v), "{:,.2f}".format(v).replace(",", " "),
             "{:,.2f}".format(v).replace(",", "X").replace(".", ",").replace("X", "."),
             "{:,.2f}".format(v).replace(",", " "), "{:,.2f}".format(v).replace(",", "X").replace(".", ",").replace("X", " ")}
    if c == 0:
        forms |= {"%d" % i, "{:,}".format(i), "{:,}".format(i).replace(",", " "), "{:,}".format(i).replace(",", ".")}
    return forms


def num_in(text, v):
    """the amount v is literally written in the text (59 / 59.00 / 59,00 / 1,234.50 / 1 234,50 / 1.234,50)"""
    try:
        forms = _num_forms(v)
    except Exception:
        return False
    t = " " + str(text or "").replace(" ", " ") + " "
    return any(re.search(r"(?<![\d.,])" + re.escape(f) + r"(?![\d]|[.,]\d)", t) for f in forms)


def _fnum(v):
    if v in (None, ""):
        return None
    try:
        s = str(v).strip().replace(" ", "").replace(" ", "")
        if "," in s and "." in s:
            s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
        elif "," in s:
            s = s.replace(",", ".") if len(s.split(",")[-1]) <= 2 else s.replace(",", "")
        return round(float(re.sub(r"[^\d.\-]", "", s)), 2)
    except Exception:
        return None


READ_SYS = (
    "You read ONE email that reached a small studio's mailbox from a payment provider (PayPal, NOWPayments, BountyHub, "
    "Whop) or forwarded by the studio's owner. Say what it MEANS, in any language. Copy figures and ids EXACTLY as written "
    "in the email; leave a field empty when the email does not state it - never compute or guess one. event: 'received' "
    "(money arrived for the studio), 'refund_sent' (the studio refunded someone), 'payout_sent' (a platform paid the "
    "studio's earnings out), 'payment_failed', or 'other' (marketing, security, login codes, a receipt for something the "
    "studio BOUGHT, an invoice it must pay...). test = true when it is a sandbox / test / demo transaction. Answer only JSON: "
    '{"payment_notice": true or false, "event": "...", "amount": "gross as written", "currency": "ISO code", '
    '"fee": "as written or empty", "net": "as written or empty", "txn": "transaction / payment id or empty", '
    '"original_txn": "for a refund: the original payment id, or empty", "payer_name": "", "payer_email": "", '
    '"memo": "the payer\'s note / reference line, or empty", "paid_date": "as written or empty", "test": false, '
    '"provider": "paypal / nowpayments / bountyhub / whop / other (the provider of the money, also for a forwarded mail)", '
    '"why": "a few words"}')

WHICH_SYS = (
    "A genuine payment notice arrived (below) and several open items of a small studio could be what it pays. Using ONLY "
    "what the notice says (payer name or address, memo, description), say which ONE item it is. sure = true only when the "
    "notice itself clearly points to that item (the payer is that customer / platform, or the memo names it). If it could "
    "be more than one, or none, say sure false - a wrong match is worse than asking. Answer only JSON: "
    '{"id": "the item id or empty", "sure": true or false, "why": "the words in the notice that show it"}')


def _ask(system, user):
    try:
        import robot_warm as W
        return W.ask_json(system, user, models=("sonnet", "haiku"), timeout=90, warm=False)
    except Exception:
        return None


def _read(n):
    if READ is not None:
        return READ(n)
    return _ask(READ_SYS, "FROM: %s\nSUBJECT: %s\nDATE: %s\n\n%s" % (n["from"], n["subject"], n["date"], n["text"][:4000]))


def _which(n, j, C):
    if WHICH is not None:
        return WHICH(n, j, C)
    items = "\n".join("- id %s: %s" % (c["id"], c["label"]) for c in C)
    return _ask(WHICH_SYS, "THE NOTICE: %s %s, payer %s %s, memo: %s\nSUBJECT: %s\n%s\n\nOPEN ITEMS:\n%s" % (
        j.get("amount"), j.get("currency"), j.get("payer_name") or "", j.get("payer_email") or "", j.get("memo") or "",
        n["subject"], n["text"][:1500], items))


def _clean(n, j):
    """the model's reading, kept only where the mail itself shows it -> (reading, why-not or "")"""
    body = n["subject"] + "\n" + n["text"]
    r = {"event": str(j.get("event") or "other"), "test": bool(j.get("test")),
         "currency": str(j.get("currency") or "").upper().strip()[:4],
         "payer_email": email.utils.parseaddr(str(j.get("payer_email") or ""))[1].lower(),
         "payer_name": str(j.get("payer_name") or "")[:80], "memo": str(j.get("memo") or "")[:200],
         "paid_date": str(j.get("paid_date") or "")[:40], "provider": str(j.get("provider") or "")[:20].lower()}
    amt = _fnum(j.get("amount"))
    if amt is None or amt <= 0 or not num_in(body, amt):
        return r, "the amount the reader gave (%s) is not written in the mail" % j.get("amount")
    r["amount"] = amt
    if not re.fullmatch(r"[A-Z]{3,4}", r["currency"]):
        return r, "no clear currency"
    for k in ("fee", "net"):
        v = _fnum(j.get(k))
        r[k] = v if v is not None and v >= 0 and num_in(body, v) else None
    if r["fee"] is not None and r["net"] is not None and abs(amt - r["fee"] - r["net"]) > 0.02:
        r["fee"] = r["net"] = None                # figures that do not add up: the fee stays unknown
    if r["fee"] is None and r["net"] is not None and r["net"] <= amt:
        r["fee"] = round(amt - r["net"], 2)
    for k in ("txn", "original_txn"):
        v = str(j.get(k) or "").strip()
        r[k] = v[:100] if len(v) >= 4 and v.lower() in body.lower() else ""
    if r["payer_email"] and r["payer_email"] not in body.lower():
        r["payer_email"] = ""
    return r, ""


# ------------------------------------------------------------------------------------------------ 3. match (code first)
def _candidates(r):
    """open items this money could belong to: {type, id, label, amount, currency, email, refs, exact}"""
    import kino_register as KR
    C = []
    ev = r["event"]
    for x in KR._deals()["deals"]:
        if x.get("status") == "cancelled":
            continue
        refs = [x["id"], str(x.get("checkout") or "")] + [str((p.get("evidence") or {}).get("txn") or "") for p in x.get("payments") or []]
        base = {"type": "deal", "id": x["id"], "currency": x["currency"], "email": KR._deal_email(x),
                "refs": [s for s in refs if len(s) >= 4]}
        if ev == "received" and x.get("acceptance") and x["status"] not in ("paid", "refunded"):
            out = round(float(x["price"]) - KR._have(x), 2)
            if out > 0:
                C.append(dict(base, amount=out, exact=out, label="customer %s, deal %s: %s - %.2f %s outstanding (price %.2f)" % (
                    x["name"], x["id"], str(x.get("scope") or "")[:100], out, x["currency"], x["price"])))
        elif ev == "refund_sent" and KR._have(x) > 0:
            left = round(KR._have(x) - float(x.get("refunded") or 0), 2)
            if left > 0:
                C.append(dict(base, amount=left, exact=left, label="customer %s, deal %s: %.2f %s received, refundable" % (
                    x["name"], x["id"], left, x["currency"])))
    if ev in ("received", "payout_sent"):
        for p in KR.payouts():
            if p["status"] in ("due", "pending") and float(p.get("gross") or 0) > 0:
                C.append({"type": "payout", "id": "payout:%s:%s" % (p["platform"], p["ref"]), "platform": p["platform"],
                          "ref": p["ref"], "currency": p.get("currency") or "USD", "email": "", "amount": float(p["gross"]),
                          "exact": None, "refs": [s for s in (p["ref"], str(p.get("url") or "")) if len(s) >= 4],
                          "label": "%s payout for %s: %.2f %s gross (%s)" % (p["platform"], p["ref"], p["gross"],
                                                                            p.get("currency"), p["status"])})
        try:
            import kino_pay as KP
            for i in KP._load().get("invoices") or []:
                if i.get("status") in ("waiting", "paid") and float(i.get("usd") or 0) > 0:
                    C.append({"type": "order", "id": "order:" + i["ref"], "currency": str(i.get("cur") or "USD").upper(),
                              "email": email.utils.parseaddr(str(i.get("payer") or ""))[1].lower(), "amount": float(i["usd"]),
                              "exact": float(i["usd"]), "done": i.get("status") == "paid",
                              "refs": ["KINO-" + str(i["ref"]).upper(), str(i["ref"])],
                              "label": "order KINO-%s: %s - %.2f %s (%s)" % (str(i["ref"]).upper(), str(i.get("what") or "")[:80],
                                                                           float(i["usd"]), i.get("cur") or "USD", i.get("status"))})
        except Exception:
            pass
    return C


def _fits(c, r):
    if c["currency"] != r["currency"]:
        return False
    a = r["amount"]
    if c["type"] == "payout":
        return 0.7 * c["amount"] - 0.01 <= a <= c["amount"] + 0.01       # a payout arrives net of the platform's fee
    if c["type"] == "order":
        return abs(a - c["amount"]) <= 0.01
    return a <= c["amount"] + 0.01                                       # deals: partial payments allowed


def _strong(c, r, body):
    low = body.lower()
    if any(re.search(r"(?<![a-z0-9])" + re.escape(s.lower()) + r"(?![a-z0-9])", low) for s in c["refs"]):
        return "reference %s written in the notice" % next(s for s in c["refs"] if s.lower() in low)
    if r.get("payer_email") and c.get("email") and r["payer_email"] == c["email"]:
        return "payer address %s is this customer's" % r["payer_email"]
    if r.get("original_txn") and r["original_txn"] in c["refs"]:
        return "refund of payment %s" % r["original_txn"]
    return ""


def match(n, r):
    """-> (candidate or None, how, state-if-not). Never a guess."""
    body = n["subject"] + "\n" + n["text"] + "\n" + r.get("memo", "")
    C = _candidates(r)
    S = [(c, _strong(c, r, body)) for c in C]
    S = [(c, h) for c, h in S if h]
    if len(S) == 1:
        c, how = S[0]
        if _fits(c, r):
            return c, how, ""
        return None, "", "%s points to %s, but %.2f %s does not fit it (%s)" % (how, c["id"], r["amount"], r["currency"], c["label"])
    if len(S) > 1:
        fit = [(c, h) for c, h in S if _fits(c, r)]
        if len(fit) == 1:
            return fit[0][0], fit[0][1], ""
        return None, "", "several open items carry this reference / payer: " + ", ".join(c["id"] for c, _ in S)
    F = [c for c in C if _fits(c, r)]
    if not F:
        return None, "", "no open deal, payout or order fits %.2f %s" % (r["amount"], r["currency"])
    w = _which(n, r, F)
    if isinstance(w, dict) and w.get("sure") and str(w.get("id") or "") in {c["id"] for c in F}:
        c = next(c for c in F if c["id"] == str(w["id"]))
        if c["type"] == "payout" or (c.get("exact") is not None and abs(r["amount"] - c["exact"]) <= 0.01):
            return c, "the notice names it: %s" % str(w.get("why") or "")[:160], ""
        return None, "", "the notice seems to be for %s but the amount is only part of it - confirm before counting" % c["id"]
    return None, "", "%d open item(s) fit %.2f %s and the notice does not say which: %s" % (
        len(F), r["amount"], r["currency"], ", ".join(c["id"] for c in F))


# ------------------------------------------------------------------------------------------------ 4. apply
def _evidence(n, r, how):
    return {"provider": r.get("provider") if n["provider"] == "owner" and r.get("provider") else n["provider"],
            "verified_by": n["verified_by"], "message_id": n["id"], "txn": r.get("txn") or "", "date": r.get("paid_date") or n["date"],
            "payer": r.get("payer_email") or r.get("payer_name") or "", "how": how, "notice": n["id"]}


def _apply(n, r, c, how):
    """-> (state, why, result)"""
    import kino_register as KR
    if c["type"] == "deal":
        res = KR.record_payment(c["id"], r["amount"], r["currency"], _evidence(n, r, how), fee=r.get("fee"), net=r.get("net"),
                                kind="refund" if r["event"] == "refund_sent" else "payment")
        if res.get("ok"):
            return "matched", "%s on deal %s (%s) - %s" % (r["event"], c["id"], how, res.get("state")), res
        if res.get("dup"):
            return "duplicate", res.get("why"), res
        return "held", res.get("why"), res
    if c["type"] == "payout":
        fee = max(0.0, round(c["amount"] - r["amount"], 2))
        res = KR.payout(c["platform"], c["ref"], "paid", gross=c["amount"], fees=fee, currency=r["currency"], verified_by=n["verified_by"],
                        record="notice:" + n["id"], note="payment notice %s (%s): %.2f %s received" % (
                            n["id"][-24:], how, r["amount"], r["currency"]))
        return ("matched" if res.get("ok") else "check"), "payout %s paid (%s)" % (c["id"], how), res
    if c.get("done"):
        return "corroborates", "order %s is already confirmed paid (IPN / owner) - this notice backs it" % c["id"], {}
    return "matched_order", ("a verified %s notice matches %s (%s) - it becomes paid when its own confirmation path runs (owner "
                             "card / IPN); tell the owner it can be approved" % (n["provider"], c["id"], how)), {}


def _whop_corroborates(r, body):
    try:
        import kino_whop as KW
        pays = KW._load("production").get("payments") or []
    except Exception:
        return None
    return next((p for p in pays if str(p.get("id") or "") and str(p["id"]).lower() in body.lower()), None)


def _known_txn(txn, nid, event):
    """where this transaction id is already counted: a deal's payment line, or another notice already matched"""
    import kino_register as KR
    kind = "refund" if event == "refund_sent" else "payment"
    for x in KR._deals()["deals"]:
        for p in x.get("payments") or []:
            if p.get("kind") == kind and str((p.get("evidence") or {}).get("txn") or "") == txn:
                return "deal %s" % x["id"]
    for m in _load()["notices"]:
        if m["id"] != nid and m.get("state") in ("matched", "corroborates", "matched_order") and \
                (m.get("reading") or {}).get("txn") == txn and (m.get("reading") or {}).get("event") == event:
            return "notice %s" % m["id"]
    return ""


def handle(n):
    """one notice -> new state (no lock held while the model reads or the register books)"""
    j = _read(n)
    if not isinstance(j, dict):
        return ("unreadable" if n.get("tries", 0) + 1 >= MAX_TRIES else "new"), "the reader did not answer", None
    if not j.get("payment_notice") or str(j.get("event") or "other") in ("other", "payment_failed"):
        return "not_payment", str(j.get("why") or "not a payment notice")[:160], None
    r, bad = _clean(n, j)
    if r["test"]:
        return "test", "a sandbox / test transaction - counts as nothing", r
    if bad:
        return "check", bad, r
    if r.get("txn"):                              # the same transaction told twice (a receipt after the notice, a reminder)
        dup = _known_txn(r["txn"], n["id"], r["event"])
        if dup:
            return "duplicate", "transaction %s is already recorded (%s) - counted once" % (r["txn"], dup), r
    if n["provider"] == "whop":
        p = _whop_corroborates(r, n["subject"] + "\n" + n["text"])
        if p:
            return "corroborates", "Whop payment %s is in Whop's own record (%s) - counted there, not here" % (p.get("id"), p.get("status")), r
        return "check", "a genuine Whop email about %.2f %s that Whop's API record does not show yet - wait for the sync, then look" % (
            r["amount"], r["currency"]), r
    c, how, why = match(n, r)
    if not c:
        return ("unmatched" if why.startswith("no open") else "check"), why, r
    st, why2, res = _apply(n, r, c, how)
    r["target"] = c["id"]
    if st in ("matched", "matched_order", "corroborates") and r.get("payer_email") and c.get("email") \
            and r["payer_email"] != c["email"]:            # 12-23 (owner pt 3): payer and customer may be two people (a parent,
        try:                                                # a company) - recorded as who paid, never merged into one person
            __import__("kino_commerce").note_payer("mail:" + c["email"], "mail:" + r["payer_email"],
                                                   "payment %s matched %s" % (r.get("txn") or n["id"], c["id"]))
        except Exception:
            pass
    return st, why2, r


def process(limit=3):
    """reads the new notices (a few per call: the mail check must stay quick)"""
    # 2026-12-15 (owner, rest mode A/B/C): while Claude is out the reader cannot answer - each try used to count, and after
    # 4 tries (~20 min) a real payment notice became "unreadable" and was never read again. Now the notices simply wait
    # as "new" (stored, untouched, no backup money spent) and are read when Claude is back.
    if READ is None:
        try:
            import robot_warm as _RWp
            if _RWp.in_fallback():
                return []
        except Exception:
            pass
    todo = [n for n in _load()["notices"] if n.get("state") == "new"][:limit]
    out = []
    for n in todo:
        try:
            st, why, r = handle(n)
        except Exception as e:
            st, why, r = ("new" if n.get("tries", 0) + 1 < MAX_TRIES else "unreadable"), "error %s" % str(e)[:120], None

        def f(d, nid=n["id"], st=st, why=why, r=r):
            y = next((x for x in d["notices"] if x["id"] == nid), None)
            if y:
                y["tries"] = int(y.get("tries") or 0) + 1
                y["state"], y["why"] = st, str(why or "")[:300]
                if r:
                    y["reading"] = r
                y["log"] = (y.get("log") or [])[-8:] + [[int(time.time()), st, str(why or "")[:160]]]
                y["done_t"] = time.time()
        _mut(f)
        _log("%s %s: %s" % (st.upper(), n["id"], why))
        out.append((n["id"], st))
    return out


def resolve(nid, target="", why="", by="kino"):
    """Kino (after asking the customer / looking) settles a notice that waited: target 'deal:<id>' or a deal id,
    'payout:<platform>:<ref>', or 'none' (not ours / a duplicate / nothing to count). Amount, currency and the deal's terms
    are still checked by kino_register; this never invents money."""
    n = next((x for x in _load()["notices"] if x["id"] == nid or x["id"].endswith(str(nid))), None)
    if not n:
        return {"ok": False, "why": "no notice %s" % nid}
    if n.get("state") not in OPEN:
        return {"ok": False, "why": "notice %s is %s - nothing to resolve" % (nid, n.get("state"))}
    t = str(target or "").strip()
    if t == "none":
        st, why2, res = "dismissed", "by %s: %s" % (by, why or "not ours"), {"ok": True}
    else:
        r = n.get("reading") or {}
        if not r.get("amount") or not n.get("verified_by"):
            return {"ok": False, "why": "this notice has no verified amount - it cannot be counted"}
        if t.startswith("payout:"):
            _, plat, ref = t.split(":", 2)
            import kino_register as KR
            p = next((p for p in KR.payouts(plat) if p["ref"] == ref), None)
            if not p:
                return {"ok": False, "why": "no payout %s" % t}
            c = {"type": "payout", "id": t, "platform": plat, "ref": ref, "amount": float(p.get("gross") or r["amount"]),
                 "currency": p.get("currency") or "USD"}
        else:
            c = {"type": "deal", "id": t.split(":", 1)[-1], "currency": r.get("currency")}
        st, why2, res = _apply(n, r, c, "resolved by %s: %s" % (by, str(why)[:120]))
        if st not in ("matched", "corroborates", "matched_order"):
            return {"ok": False, "why": why2}

    def f(d):
        y = next((x for x in d["notices"] if x["id"] == n["id"]), None)
        y["state"], y["why"], y["resolved"] = st, str(why2)[:300], {"by": by, "t": time.time(), "target": t, "why": str(why)[:200]}
        y["log"] = (y.get("log") or [])[-8:] + [[int(time.time()), st, "resolved by %s" % by]]
    _mut(f)
    _log("RESOLVED %s -> %s by %s" % (n["id"], st, by))
    return {"ok": True, "state": st, "why": why2}


def checks(now=None):
    """notices waiting for Kino, as kino_register.money_due() rows"""
    now = now or time.time()
    R = []
    for n in _load()["notices"]:
        if n.get("state") not in OPEN:
            continue
        r = n.get("reading") or {}
        R.append({"kind": "money", "sub": "notice_check", "deal": r.get("target") or "", "notice": n["id"],
                  "name": n["provider"], "amount": r.get("amount"), "currency": r.get("currency"), "days_late": 0,
                  "t": float(n.get("t") or now),
                  "what": "%s payment notice %s %s (%s)" % (n["provider"], r.get("amount") or "?", r.get("currency") or "",
                                                           n["subject"][:60]),
                  "why": "%s: %s" % (n["state"], n.get("why")),
                  "next": "look at it / ask the customer which work it pays, then resolve(notice, deal or 'none'); never count "
                          "it before"})
    return R


def summary(day=None):
    """counts per state (and per day 'YYYY-MM-DD' when given) - for the trial report"""
    out = {}
    for n in _load()["notices"]:
        if day and time.strftime("%Y-%m-%d", time.gmtime(float(n.get("t") or 0))) != day:
            continue
        out[n.get("state")] = out.get(n.get("state"), 0) + 1
    return out


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["process"]:
        print(process(int(sys.argv[2]) if len(sys.argv) > 2 else 3))
    elif sys.argv[1:2] == ["resolve"] and len(sys.argv) >= 4:
        print(resolve(sys.argv[2], sys.argv[3], " ".join(sys.argv[4:]), by="owner"))
    else:
        print(json.dumps({"summary": summary(), "checks": checks()}, ensure_ascii=False, indent=1))
