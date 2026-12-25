"""kino_brokerage.py (2026-12-19, owner: "act as a genuine autonomous commercial intermediary, not just a digital service
provider ... our next milestone is 10 genuinely profitable completed missions").

A DEAL is one buyer's need that Kino serves by one of four ways (opportunity type = mode):
    direct       he does the work himself (his catalogue)
    matchmaking  he connects the buyer with a verified supplier (kino_suppliers)
    managed      a supplier delivers, he coordinates (managed subcontracting)
    local        a physical / local service, coordinated remotely with a local business
and earns by ONE method he chooses per deal (monetisation):
    direct_fee          his own service fee (Whop card link for his fee)
    coordination_fee    the buyer pays him a fee to find / coordinate; the buyer pays the supplier directly
    referral_commission the supplier pays him for a converted referral - only under terms written down by the supplier
    subcontract_margin  the buyer pays HIM the whole price and he pays the supplier - money of others passes through his
                        hands, so it needs the owner's switch pass_through_payments (off: "prefer separate payments
                        initially"); the existing money guards (kino_spend, profit floor) stay in force

Rules held by code (not by trust):
  - a promise of delivery needs the supplier's confirmation on record first (can_promise)
  - a commission counts only from written terms on record; an expected commission is NEVER revenue - revenue is what was
    SETTLED (money confirmed received), and for his Whop fee, what Whop confirmed
  - when he earns from the supplier, the disclosure to the buyer must be on record before the buyer is referred
  - contribution = settled revenue - execution AI cost - acquisition cost - payment fees - refunds - supplier costs
  - the milestone: 10 completed missions with positive contribution (deals here + paid client missions in kino_missions)
Kino decides everything; this file keeps the book and refuses a step whose evidence is missing.
"""
import json
import os
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_brokerage.json")
LOG = os.path.join(HERE, "kino_brokerage.log")
GATES = os.path.join(HERE, "kino_outreach_gates.json")
MODES = ("direct", "matchmaking", "managed", "local")
METHODS = ("direct_fee", "coordination_fee", "referral_commission", "subcontract_margin")
EARNS_FROM_SUPPLIER = ("referral_commission", "subcontract_margin")
COST_KINDS = ("execution", "acquisition", "payment_fee", "refund", "supplier", "other")
MILESTONE = 10
# step -> evidence fields it needs (each a non-empty value). Evidence = where it can be seen again: an email subject/date,
# a message id, a page URL, a payment id - never "I think".
STEPS = {
    "provider_confirmed": ("evidence", "what"),          # the supplier confirmed availability / scope / their price
    "terms_agreed": ("evidence", "terms"),                # written terms for his commission or fee (quote them)
    "disclosed": ("text",),                               # what he told the buyer about what he earns
    "buyer_agreed": ("evidence",),                        # the buyer said yes to the plan / price
    "referred": ("evidence",),                            # the buyer was introduced / sent with the referral id or link
    "converted": ("evidence", "amount_due", "currency"),  # the supplier confirmed the sale; what is owed to him
    "delivered": ("evidence",),                           # the buyer got the work (their word or a checkable result)
    "settled": ("evidence", "amount", "currency"),        # money confirmed received (a payout, a bank line)
    "void": ("why",),
    # 2026-12-22 (owner: sell results, agree the fee before commitment)
    "fee_agreed": ("evidence", "amount", "currency", "basis"),   # the fee he and the payer agreed, and when it is due
    "negotiated": ("evidence", "before", "after", "currency"),   # a price he got lowered for the buyer (the provider's word)
    "result_verified": ("evidence", "what"),                     # the result he charges for, checked (confirmed booking...)
    # 2026-12-25 (owner: pay what you want for simple matchmaking / intros / quick research): AFTER delivery he invites the
    # customer ONCE to choose any amount, zero included; the amount they choose (their exact words) is the fee
    "pwyw_invited": ("evidence", "text"),                        # where / what he wrote (one invitation only, never again)
    "pwyw_chosen": ("evidence", "words", "amount", "currency"),  # their exact words and the amount they chose (0 = nothing)
    # 12-25 owner clarification: a first zero gets ONE gentle reply naming the 1 EUR minimum; a second zero / no answer closes
    "pwyw_min_offered": ("evidence", "text"),
    # 12-25 (global PM: country-level payment eligibility, fail closed): the payer's country in THEIR words - buyer (his own
    # fee) or provider (their success fee). Optional "region" (Ukraine: some regions are under sanctions)
    "payer_country": ("evidence", "who", "country"),
}
PAYERS = ("buyer", "provider")
# when his fee is due: after a verified result, before the work, from a pack the buyer already bought, or paid by the provider
BASES = ("on_result", "upfront", "pack_credit", "provider_pays", "pwyw")
# 2026-12-25 pay what you want - ONLY his own service fee, never an external cost (a provider, a purchase, a domain: those are
# quoted, accepted and prepaid in full before he spends - kino_spend client_job). Voluntary money is still taxable revenue.
PWYW_METHODS = ("direct_fee", "coordination_fee")
PWYW_MIN_EUR = 1.0                  # below this a card payment costs more than it brings: thank them, record 0
PWYW_CAP_EUR = 150.0                # a larger voluntary amount is unusual: the owner looks first
FLOOR = None                        # tests: a scripted floor check (eur, service) -> (ok, floor)
PACK = None                         # tests: a scripted pack credit (buyer, deal, what) -> "" or why refused
PACK_EVENT = None                   # tests: a scripted (op "consume"|"release", deal, why) - else kino_commerce


def _pack_event(op, did, why=""):
    """12-23 (owner pt 1): a verified result uses the held credit; a failed / cancelled deal gives it back"""
    try:
        if PACK_EVENT is not None:
            return PACK_EVENT(op, did, why)
        import kino_commerce as KC
        return KC.pack_consume(did) if op == "consume" else KC.pack_release(did, why)
    except Exception as e:
        _log("PACK %s %s failed: %s" % (op, did, str(e)[:120]))


def floor_check(eur, service=None, uid=None):
    """(ok, floor) - his own fee against the honest floor (kino_economy); fails closed"""
    if FLOOR is not None:
        return FLOOR(eur, service)
    try:
        import kino_economy as KE
        ok, floor, _b = KE.check_quote_full(float(eur), 0.0, uid=uid, kind=service or "match_intro")
        return bool(ok), floor
    except Exception:
        return False, None


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _st():
    return __import__("kino_state")


def _fix(d):
    d.setdefault("deals", {})
    return d


def load(path=None):
    return _fix(_st().read(path or STORE, default=dict) or {})


def _mut(fn, path=None):
    out = []

    def f(d):
        out.append(fn(_fix(d)))
    _st().update(path or STORE, f, default=dict)
    return out[0] if out else None


def gate(key, gates=None):
    try:
        return json.load(open(gates or GATES, encoding="utf-8")).get(key) is True
    except Exception:
        return False


def _eur(amount, currency):
    rate = {"EUR": 1.0, "USD": 0.93, "GBP": 1.17, "CHF": 1.05, "CAD": 0.68, "AUD": 0.61}.get(str(currency or "EUR").upper()[:3])
    try:
        return round(float(amount or 0) * rate, 2) if rate else None
    except Exception:
        return None


def _paid_terms(supplier_id, path_sup=None):
    if not supplier_id:
        return []
    try:
        import kino_suppliers as KS
        s = KS.load(path_sup)["suppliers"].get(supplier_id) or {}
        return [t for t in s.get("terms") or [] if t.get("verified")]
    except Exception:
        return []


def open_deal(lead, mode, method, need="", supplier="", buyer="", why="", now=None, path=None, gates=None, path_sup=None):
    """-> (deal id, "") or (None, why refused)"""
    now = now or time.time()
    mode, method = str(mode or "").lower(), str(method or "").lower()
    if mode not in MODES:
        return None, "mode must be one of %s" % ", ".join(MODES)
    if method not in METHODS:
        return None, "method must be one of %s" % ", ".join(METHODS)
    if method == "subcontract_margin" and not gate("pass_through_payments", gates):
        return None, ("not now: the owner prefers separate payments to start with (the buyer pays the supplier, you charge your "
                      "own fee). Choose coordination_fee or referral_commission")
    # 12-24 (Dot + Kino, fail closed): earning FROM a supplier needs a registry supplier whose classification is known and
    # unregulated (or cleared by qualified review); unknown identity, an unreadable registry or a missing classification
    # refuse. A regulated registry supplier holds EVERY paid method - renaming the fee as the customer's coordination fee
    # does not make a paid legal referral lawful.
    try:
        import kino_suppliers as KS
        _sups = KS.load(path_sup)["suppliers"] if (path_sup or not path) else {}   # a test deal book never reads the live registry
        _i = KS.canon_id("supplier:" + str(supplier)) if supplier and not str(supplier).startswith("supplier:") else \
            KS.canon_id(supplier)
        _rec = _sups.get(_i) if _i else None
        _hold = ""
        if method in EARNS_FROM_SUPPLIER and isinstance(_rec, dict) and KS.unclassified(_rec.get("regulated")):
            # a registry supplier not classified YET (just added, re-read pending): the deal record may open (nothing is
            # asked or earned by opening it) but every money step stays refused until its classification is clean
            _why, _hold = "", "its professional classification is not read yet"
        elif method in EARNS_FROM_SUPPLIER:
            _why = KS.fee_check("supplier:" + _i if _i else "", _sups)
        else:
            _why = KS.fee_blocked(_rec.get("regulated")) if isinstance(_rec, dict) and \
                (_rec.get("regulated") or {}).get("profession") else ""
    except Exception as e:
        _why = "the supplier registry could not be read (%s)" % str(e)[:80]
    if _why:
        return None, "not with this supplier: %s" % _why
    if method == "direct_fee" and mode != "direct":
        return None, "direct_fee is for work you do yourself (mode direct); for a supplier's work choose another method"
    did = "deal-%s-%s" % (time.strftime("%Y%m%d", time.gmtime(now)), uuid.uuid4().hex[:6])
    rec = {"id": did, "lead": str(lead or "")[:300], "mode": mode, "method": method, "need": str(need or "")[:400],
           "supplier": str(supplier or "")[:80], "buyer": str(buyer or "")[:160], "why": str(why or "")[:300],
           "opened": now, "status": "open", "steps": {}, "costs": [], "fee": {}}
    if _hold:
        rec["fee_hold"] = _hold

    def f(d):
        for x in d["deals"].values():          # one open deal per lead and supplier
            # 12-24 MD Pabel: a second sitting opened a coordination_fee deal with no supplier beside the open
            # referral_commission one for the same lead - an unnamed side matches any open deal of that lead
            if x["lead"] == rec["lead"] and x["status"] not in ("void", "completed") and \
                    (x.get("supplier") == rec["supplier"] or not x.get("supplier") or not rec["supplier"]):
                return x["id"]
        d["deals"][did] = rec
        return did
    got = _mut(f, path)
    if got != did:
        return got, "already open"
    _log("OPEN %s %s/%s lead %s supplier %s" % (did, mode, method, rec["lead"][:80], rec["supplier"]))
    return did, ""


def can_promise(d):
    """a delivery may be promised to the buyer only when it is his own work, or the supplier confirmed"""
    return d.get("mode") == "direct" or "provider_confirmed" in (d.get("steps") or {})


def step(did, name, now=None, path=None, path_sup=None, **ev):
    """record one step with its evidence -> "" or why refused"""
    now = now or time.time()
    name = str(name or "").lower()
    if name not in STEPS:
        return "step must be one of %s" % ", ".join(STEPS)
    miss = [k for k in STEPS[name] if ev.get(k) is None or not str(ev.get(k)).strip()]       # 0 is a value (a free fee)
    if miss:
        return "missing evidence for %s: %s" % (name, ", ".join(miss))
    if name == "fee_agreed" and str(ev.get("basis") or "").lower() == "pack_credit":   # one credit of the pack they bought
        d0 = load(path)["deals"].get(did)
        if not d0 or d0["status"] in ("void", "completed"):
            return "no open deal %s" % did
        try:
            if PACK is not None:
                why = PACK(d0.get("buyer"), did, d0.get("need"))
            else:
                import kino_commerce as KC
                why = KC.pack_reserve(d0.get("buyer"), did, d0.get("need") or "")   # held; used on result_verified
        except Exception as e:
            why = "their pack could not be read (%s)" % str(e)[:80]
        if why:
            return why
    prev_basis = ((load(path)["deals"].get(did) or {}).get("steps", {}).get("fee_agreed") or {}).get("basis")
    d0 = load(path)["deals"].get(did) or {}
    money = name in ("terms_agreed", "referred", "converted", "settled") or (name == "fee_agreed" and (
        str(ev.get("basis") or "").lower() == "provider_pays"))
    if money and d0.get("fee_hold"):
        # 12-24 fail closed: opened before the supplier was classified -> its classification is read again now
        try:
            import kino_suppliers as KS
            _sups = KS.load(path_sup)["suppliers"] if (path_sup or not path) else {}
            _s = str(d0.get("supplier") or "")
            why = KS.fee_check(_s if _s.startswith("supplier:") else "supplier:" + _s, _sups)
        except Exception as e:
            why = "the supplier registry could not be read (%s)" % str(e)[:80]
        if why:
            return "no money step yet: %s" % why
        _mut(lambda D: (D["deals"].get(did) or {}).pop("fee_hold", None), path)

    def f(D):
        d = D["deals"].get(did)
        if not d:
            return "no deal %s" % did
        if d["status"] in ("void", "completed"):
            return "deal %s is %s" % (did, d["status"])
        if d.get("hold") and name != "void":
            return "deal %s is on hold: %s (next: %s)" % (did, str(d["hold"].get("why") or "")[:160],
                                                         str(d["hold"].get("reopen") or "")[:120])
        S = d["steps"]
        if name == "buyer_agreed" and d["mode"] != "direct" and "provider_confirmed" not in S:
            return "first the supplier's confirmation (provider_confirmed): never promise their work before they confirm"
        if name == "referred":
            if d["method"] in EARNS_FROM_SUPPLIER and "disclosed" not in S:
                return "first tell the buyer what you earn from the supplier (disclosed), then refer"
            if d["method"] == "referral_commission" and "terms_agreed" not in S and not _paid_terms(d.get("supplier"), path_sup):
                return "no written commission terms on record (terms_agreed) - a commission is never assumed"
        if name == "converted" and d["method"] != "referral_commission":
            return "converted is for a referral commission"
        if name == "settled":
            try:
                if float(ev.get("amount")) <= 0:
                    return "settled needs the amount actually received"
            except Exception:
                return "settled needs the amount actually received (a number)"
        if name == "fee_agreed" and str(ev.get("basis") or "").lower() == "pwyw":
            return "a pay-what-you-want fee is set by the customer: steps pwyw_invited, then pwyw_chosen with their words"
        if name == "pwyw_invited":
            if d["method"] not in PWYW_METHODS:
                return "pay what you want is only for your own fee (direct_fee or coordination_fee)"
            if not any(k in S for k in ("delivered", "referred", "result_verified")):
                return "pay what you want comes AFTER delivery: record delivered / referred (the introduction) first"
            if "pwyw_invited" in S:
                return "you already invited them once (%s) - never ask again; wait for their answer" % \
                    time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(float(S["pwyw_invited"].get("at") or 0)))
            if "fee_agreed" in S:
                return "a fee is already agreed for this deal (%s %s) - no second charge" % (
                    S["fee_agreed"].get("amount"), S["fee_agreed"].get("currency"))
        if name == "pwyw_min_offered":
            if d.get("pwyw") != "zero_said":
                return "only after their first zero (pwyw_chosen amount 0), and only once"
        if name == "pwyw_chosen":
            if "pwyw_invited" not in S:
                return "first the invitation (pwyw_invited), after delivery"
            if whop_fee(d).get("gross"):
                return "they already paid - nothing to change"
            try:
                amt = round(float(ev.get("amount")), 2)
            except Exception:
                return "pwyw_chosen needs the amount they chose (a number, 0 when they choose nothing)"
            if amt < 0:
                return "an amount cannot be negative"
            if amt > 0:
                eur = _eur(amt, ev.get("currency"))
                if eur is None:
                    return "%s cannot be converted to EUR yet - ask them in EUR, USD, GBP, CHF, CAD or AUD" % str(ev.get("currency"))[:8]
                if eur < PWYW_MIN_EUR - 0.005:
                    return ("%.2f EUR is below %.0f EUR: a card payment would cost more than it brings - thank them warmly and "
                            "record amount 0" % (eur, PWYW_MIN_EUR))
                if eur > PWYW_CAP_EUR + 0.005:
                    return ("%.2f EUR is unusually large for a voluntary amount (over %.0f EUR): the owner looks first - ask "
                            "them through #ask_owner, no link yet" % (eur, PWYW_CAP_EUR))
            ev["amount"] = amt
        if name == "fee_agreed":
            basis = str(ev.get("basis") or "").lower()
            if basis not in BASES:
                return "basis must be one of %s" % ", ".join(BASES)
            try:
                amt = float(ev.get("amount"))
            except Exception:
                return "fee_agreed needs the amount (a number; 0 when the provider pays it all)"
            if basis == "provider_pays":
                if not ("terms_agreed" in S or _paid_terms(d.get("supplier"), path_sup)):
                    return "a provider-funded fee needs their written terms first (terms_agreed) - never assumed"
            elif basis != "pack_credit" and amt > 0:
                eur = _eur(amt, ev.get("currency"))          # 12-23 (owner pt 2): the floor is in EUR - convert first
                if eur is None:
                    return ("%s is a currency I cannot convert to EUR yet - agree the fee in EUR, USD, GBP, CHF, CAD or AUD"
                            % str(ev.get("currency"))[:8])
                ok, floor = floor_check(eur, ev.get("service"), d.get("buyer"))
                if not ok:
                    return ("%.2f %s (= %.2f EUR) is below your honest floor (%s EUR): change the scope or the price, never "
                            "sell at a loss" % (amt, str(ev.get("currency")).upper()[:3], eur,
                                                floor if floor is not None else "unknown - not checked"))
            ev["basis"], ev["amount"] = basis, amt
        if name == "payer_country":
            import kino_payelig as KP
            who = str(ev.get("who") or "").lower()
            if who not in PAYERS:
                return "who must be buyer or provider"
            c = KP.norm(ev.get("country"))
            if not c:
                return "country must be the two-letter code of the country THEY said (FR, US, GB...) - never a guess"
            ev["who"], ev["country"] = who, c
        if name == "negotiated":
            try:
                if not 0 <= float(ev.get("after")) < float(ev.get("before")):
                    return "negotiated: after must be lower than before (the real prices the provider gave)"
            except Exception:
                return "negotiated needs before and after as numbers"
        if name == "result_verified" and d["mode"] != "direct" and "provider_confirmed" not in S:
            return "a result needs the provider's confirmation on record first"
        if name == "delivered" and d["mode"] != "direct" and "provider_confirmed" not in S:
            return "a supplier's delivery needs their confirmation on record first"
        x = {k: (str(v)[:600] if not isinstance(v, (int, float)) else v) for k, v in ev.items()}
        x["at"] = now
        if name == "settled":
            S.setdefault("settlements", []).append(x)
            S["settled"] = x
        elif name == "payer_country":
            d.setdefault("payer_country", {})[x["who"]] = {"country": x["country"], "region": str(ev.get("region") or "")[:60],
                                                          "evidence": x["evidence"], "at": now}
            S[name] = x
        else:
            S[name] = x
        if name == "pwyw_chosen":
            if x["amount"] > 0:          # their chosen amount becomes the agreed fee: the card link must be exactly it
                S["fee_agreed"] = {"evidence": x["evidence"], "amount": x["amount"], "currency": str(x["currency"]).upper()[:3],
                                   "basis": "pwyw", "at": now}
                d["pwyw"] = "chosen"
            elif d.get("pwyw") in ("invited", "chosen"):   # a first zero: one gentle reply allowed (pwyw_min_offered)
                S.pop("fee_agreed", None)
                d["pwyw"] = "zero_said"
            else:                        # zero again / no answer after the gentle reply: thanked, closed - no link, never again
                S.pop("fee_agreed", None)
                d["pwyw"] = "zero"
                d["status"], d["completed"] = "completed", now
        elif name == "pwyw_invited":
            d["pwyw"] = "invited"
        elif name == "pwyw_min_offered":
            d["pwyw"] = "min_offered"
        if name == "void":
            d["status"] = "void"
        elif name in ("converted",):
            d["status"] = "commission_due"
        elif name in ("buyer_agreed", "referred"):
            d["status"] = "in_progress"
        elif name == "provider_confirmed" and d["status"] == "open":
            d["status"] = "provider_confirmed"           # 12-24 (Dot): the supplier said yes - NOT a buyer agreement
        if name in ("delivered", "settled") and "delivered" in S and (S.get("settlements") or whop_fee(d).get("gross")):
            d["status"] = "completed"
            d["completed"] = now
        return ""
    r = _mut(f, path)
    new_pack = name == "fee_agreed" and str(ev.get("basis") or "").lower() == "pack_credit"
    if r:
        if new_pack and prev_basis != "pack_credit":
            _pack_event("release", did, "the step was refused: " + str(r)[:80])   # the credit held above goes back
        return r
    _log("STEP %s %s %s" % (did, name, json.dumps({k: str(v)[:80] for k, v in ev.items()}, ensure_ascii=False)))
    if name == "result_verified" and prev_basis == "pack_credit":
        _pack_event("consume", did)
    elif name == "void" and prev_basis == "pack_credit":
        _pack_event("release", did, str(ev.get("why") or "deal void"))
    elif name == "fee_agreed" and prev_basis == "pack_credit" and not new_pack:
        _pack_event("release", did, "fee re-agreed on another basis")
    return r


def cost(did, kind, amount_eur, note="", now=None, path=None):
    kind = str(kind or "").lower()
    if kind not in COST_KINDS:
        return "kind must be one of %s" % ", ".join(COST_KINDS)
    try:
        a = round(float(amount_eur), 2)
    except Exception:
        return "amount_eur must be a number"

    def f(D):
        d = D["deals"].get(did)
        if not d:
            return "no deal %s" % did
        d["costs"].append({"kind": kind, "eur": a, "note": str(note or "")[:200], "at": now or time.time()})
        return ""
    return _mut(f, path)


def pay_gate(d, who="buyer", rail="whop", path=None):
    """12-25 (global PM, fail closed): -> "" when this payer's country is known and the rail serves it, else why (and the
    deal's pay_state is set: country_needed | unsupported). A free first conversation is never blocked by this."""
    import kino_payelig as KP
    pc = (d.get("payer_country") or {}).get(who) or {}
    ok, why = KP.eligible(pc.get("country"), rail, pc.get("region") or "")
    st = "country_ok" if ok else ("unsupported" if ok is False else "country_needed")   # 12-25 c: country only, not "can pay"
    if d.get("id") and (d.get("pay_state") or {}).get(who) != st:
        _mut(lambda D: D["deals"][d["id"]].setdefault("pay_state", {}).__setitem__(who, st) if d["id"] in D["deals"] else None, path)
    if ok:
        return ""
    if ok is None:
        return ("%s - record it with step payer_country (who %s, country = the code of what they said), then the link"
                % (why, who))
    return "no payment request: %s. A free conversation is still fine; never another rail to get round it" % why


# 12-25 20:18 (ChatGPT, Whop docs local-payment-methods): a created link is not proof the buyer's local method works - Whop
# offers a local method only when currency, amount, pricing type, checkout surface and merchant activation allow it
LINK_OK_SAY = ("The link exists: you may say a payment link is ready. Never promise a particular local method (a local "
               "wallet, bank transfer, pay-later): Whop shows those only when the currency, amount, pricing type, checkout "
               "surface and the merchant's activation allow it (https://docs.whop.com/fr/payments-and-billing/"
               "local-payment-methods). They see at checkout what is open to them; if their method is missing, card is the "
               "fallback - say so honestly")
LINK_FAILED_SAY = ("Whop did not create the link (%s). Do not tell them a payment link is coming or that they can pay: "
                   "nothing exists to pay yet. Try the link again later, or tell them honestly the payment step is not ready")


def _link_result(did, who, r, path=None):
    """12-25 c (GPT acceptance: 'require Whop link creation success before Kino promises payment'): the rail's own answer
    is the only proof a link exists - recorded as pay_state link_created | link_failed, and a failure says what not to say"""
    ok = bool(r.get("ok") and r.get("url"))
    st = "link_created" if ok else "link_failed"
    _mut(lambda D: D["deals"][did].setdefault("pay_state", {}).__setitem__(who, st) if did in D["deals"] else None, path)
    if not ok:
        r = dict(r, ok=False, state=st, say=LINK_FAILED_SAY % str(r.get("err") or "no url in Whop's answer")[:160])
    else:
        r = dict(r, state=st, say=LINK_OK_SAY)
    return r


def fee_link(did, amount, currency="EUR", title="Kinoverse", path=None, checkout=None):
    """his own fee (direct_fee / coordination_fee) -> a Whop card link, ref deal:<id>. Never the supplier's money."""
    d = load(path)["deals"].get(did)
    if not d:
        return {"ok": False, "err": "no deal %s" % did}
    if d["method"] not in ("direct_fee", "coordination_fee"):
        return {"ok": False, "err": "a card link is only for your own fee (direct_fee or coordination_fee)"}
    if d["mode"] != "direct" and "provider_confirmed" not in d["steps"]:
        return {"ok": False, "err": "no fee before the supplier confirmed - you would charge for something not yet possible"}
    fa = d["steps"].get("fee_agreed")
    if not fa:
        return {"ok": False, "err": "first agree the fee with them (step fee_agreed: amount, currency, basis) - never a link before"}
    try:
        amount = float(amount if amount not in (None, "") else fa["amount"])
    except Exception:
        return {"ok": False, "err": "amount must be a number"}
    if abs(amount - float(fa["amount"])) > 0.005 or str(currency or "EUR").upper() != str(fa["currency"]).upper():
        return {"ok": False, "err": "the link must be the fee you agreed: %s %s" % (fa["amount"], fa["currency"])}
    if fa["basis"] == "provider_pays":
        return {"ok": False, "err": "the provider pays this fee - the customer gets no card link"}
    if fa["basis"] == "pack_credit":
        return {"ok": False, "err": "this one is paid from their pack - use their pack balance, no new link"}
    if fa["basis"] == "on_result" and "result_verified" not in d["steps"]:
        return {"ok": False, "err": "agreed on result: the link comes once the result is verified (step result_verified)"}
    _pg = pay_gate(d, "buyer", "whop", path)          # 12-25: the payer's country, known and served - fail closed
    if _pg:
        return {"ok": False, "err": _pg, "state": (load(path)["deals"][did].get("pay_state") or {}).get("buyer")}
    eur = _eur(amount, currency)                     # 12-23 (owner pt 2): the floor is in EUR
    if eur is None:
        return {"ok": False, "err": "cannot convert %s to EUR to check the floor" % str(currency)[:8]}
    if fa["basis"] == "pwyw":                        # 12-25 the customer's own choice: no floor, but never above the cap
        ok, floor = eur <= PWYW_CAP_EUR + 0.005 and amount > 0, PWYW_CAP_EUR
    else:
        ok, floor = floor_check(eur, fa.get("service"), d.get("buyer"))
    if not ok and fa["basis"] == "pwyw":
        return {"ok": False, "err": "a pay-what-you-want link is for 1 to %.0f EUR" % PWYW_CAP_EUR}
    if not ok:
        return {"ok": False, "err": "%.2f %s (= %.2f EUR) is below your honest floor (%s EUR)" % (amount, str(currency).upper()[:3], eur, floor)}
    if checkout is None:
        import kino_whop as KW
        checkout = KW.checkout_ref
    r = checkout("deal:" + did, amount, str(currency or "EUR").lower(), title=title)
    if r.get("ok") and r.get("url"):
        def f(D):
            D["deals"][did]["fee"] = {"amount": float(amount), "currency": str(currency).upper(), "url": r.get("url"),
                                      "checkout": r.get("id"), "at": time.time()}   # 12-25 Dot: the one checkout it is paid by
        _mut(f, path)
    return _link_result(did, "buyer", r, path)


# ---------------------------------------------------------------------------------- 12-23 b: the provider's success fee (pt 4)
# owner: "agreed commission, confirmed booking, verified completion, payment request, payment confirmation and reconciliation"
PFEE = ":pfee"                       # its own Whop ref (deal:<id>:pfee) - never mixed with a fee the customer pays


def _agreement_for(d, agr=None):
    """the provider's written Free plan agreement for this deal's supplier (kino_dispatch), or None"""
    if agr is None:
        try:
            import kino_dispatch as KDp
            agr = KDp.agreements()
        except Exception:
            agr = {}
    sup = str(d.get("supplier") or "")
    for k in (sup, "supplier:" + sup, d.get("provider") or ""):
        if k and k in (agr or {}):
            return agr[k]
    return None


def provider_fee_due(d, agr=None):
    """-> (amount, currency, "") the success fee this provider owes for this booking, or (None, None, why not yet)"""
    S = d.get("steps") or {}
    if d.get("method") != "referral_commission":
        return None, None, "a provider's success fee is a referral commission deal (method referral_commission)"
    a = _agreement_for(d, agr)
    fa = S.get("fee_agreed") if (S.get("fee_agreed") or {}).get("basis") == "provider_pays" else None
    if not a and not fa:
        return None, None, "no written fee agreement with this provider (supplier op agree, or fee_agreed provider_pays)"
    conv = S.get("converted")
    if not conv:
        return None, None, "the booking is not confirmed yet (step converted: their confirmation, amount_due, currency)"
    if not (S.get("delivered") or S.get("result_verified")):
        return None, None, "the completion is not verified yet (step delivered or result_verified)"
    try:
        due, cur = round(float(conv["amount_due"]), 2), str(conv["currency"]).upper()[:3]
    except Exception:
        return None, None, "converted.amount_due must be a number"
    fee = (a or {}).get("fee") or {}
    if fa:
        want, wcur = round(float(fa.get("amount") or 0), 2), str(fa.get("currency") or "").upper()[:3]
    elif fee.get("kind") == "fixed":
        want, wcur = round(float(fee.get("value") or 0), 2), str(fee.get("currency") or "").upper()[:3]
    elif fee.get("kind") == "percent":
        try:
            price = float(conv.get("price"))
        except Exception:
            return None, None, "a percent fee: record the booking price with converted (field price) so the fee can be checked"
        want, wcur = round(price * float(fee.get("value") or 0) / 100.0, 2), cur
    else:
        return None, None, "this provider agreed no fee (fee none) - nothing to ask"
    if want <= 0:
        return None, None, "no fee agreed"
    if abs(due - want) > 0.01 or cur != wcur:
        return None, None, "amount_due %.2f %s is not the agreed fee %.2f %s - correct it, never ask more" % (due, cur, want, wcur)
    return due, cur, ""


def provider_fee_link(did, path=None, checkout=None, agr=None, sandbox=False):
    """the payment request to the PROVIDER for their agreed success fee -> {"ok", "url"} (one open link per deal, reused)"""
    d = load(path)["deals"].get(did)
    if not d:
        return {"ok": False, "err": "no deal %s" % did}
    if d["status"] == "void":
        return {"ok": False, "err": "deal %s is void" % did}
    if (d.get("provider_fee") or {}).get("paid"):
        return {"ok": False, "err": "already paid"}
    amt, cur, why = provider_fee_due(d, agr)
    if why:
        return {"ok": False, "err": why}
    _pg = pay_gate(d, "provider", "whop", path)       # 12-25: the provider's country, known and served - fail closed
    if _pg:
        return {"ok": False, "err": _pg, "state": (load(path)["deals"][did].get("pay_state") or {}).get("provider")}
    if checkout is None:
        import kino_whop as KW
        checkout = KW.checkout_ref
    r = checkout("deal:" + did + PFEE, amt, cur.lower(), title="Kinoverse success fee",
                 local={"deal": did, "payer": "provider", "sandbox_payer": bool(sandbox)})
    if r.get("ok") and r.get("url"):
        def f(D):
            D["deals"][did]["provider_fee"] = dict(D["deals"][did].get("provider_fee") or {}, amount=amt, currency=cur,
                                                   link=r.get("url"), env="sandbox" if sandbox else "production",
                                                   asked=time.time())
        _mut(f, path)
        _log("PROVIDER FEE %s %.2f %s requested (%s)" % (did, amt, cur, "sandbox" if sandbox else "production"))
    return _link_result(did, "provider", r, path)


def provider_fee_paid(d, payments=None):
    """what Whop CONFIRMED for the provider's fee: {"gross", "refunded", "currency", "ids"}"""
    out = {"gross": 0.0, "refunded": 0.0, "currency": "", "ids": []}
    env = (d.get("provider_fee") or {}).get("env") or "production"
    try:
        if payments is None:
            import kino_whop as KW
            payments = KW._load(env).get("payments") or []
        for p in payments:
            if p.get("mission") == "deal:" + d["id"] + PFEE and p.get("status") == "paid":
                out["gross"] += float(p.get("gross") or 0) - float(p.get("tax") or 0)
                out["refunded"] += float(p.get("refunded") or 0)
                out["currency"] = str(p.get("currency") or "").upper()
                out["ids"].append(p.get("id"))
    except Exception:
        pass
    return out


def _own_payments(did, payments=None):
    """Whop's own production records for his fee ref deal:<id> (never a provider fee :pfee) - paid or later refunded"""
    if payments is None:
        import kino_whop as KW
        payments = KW._load("production").get("payments") or []
    return [p for p in payments if p.get("mission") == "deal:" + did and p.get("id")
            and (p.get("status") == "paid" or float(p.get("refunded") or 0) > 0)]


def reconcile_own_fees(path=None, payments=None, now=None):
    """12-25 (Dot review of eed682a0): HIS fee paid by card (deal:<id>). One locked step per deal:
    - only Whop's production records, each payment id counted once (a webhook retry or a second reconcile adds nothing)
    - paid = the tax-inclusive charge EXACTLY equals the link he sent (gross == amount, same currency, same checkout id);
      short, over, another currency or another checkout is shown, never settled; a payment already fully refunded is never
      settled
    - 12-25 Dot: only ONE payment settles a deal - a second successful payment id is a duplicate for review, never a 2nd fee
    - every refund increment (partial or full) is reversed, once, by its cumulative total per payment id
    - net = charge - tax - Whop fees - refunds. Paid is NOT withdrawn: the payout is tracked by Whop, not here."""
    now = now or time.time()
    out = []
    for did, d0 in load(path)["deals"].items():
        if not (d0.get("fee") or {}).get("url") or d0["status"] == "void":
            continue
        P = _own_payments(did, payments)
        if not P:
            continue

        def f(D, did=did, P=P):
            x = D["deals"][did]
            fee = x.get("fee") or {}
            due, cur = round(float(fee.get("amount") or 0), 2), str(fee.get("currency") or "").upper()
            ck = fee.get("checkout")
            S = x["steps"]
            book = x.setdefault("own_payments", {})          # payment id -> what was booked from it
            ev = []
            for p in P:
                pid = str(p["id"])
                gross, tax = round(float(p.get("gross") or 0), 2), round(float(p.get("tax") or 0), 2)
                pcur, refd = str(p.get("currency") or "").upper(), round(float(p.get("refunded") or 0), 2)
                af = float(p.get("after_fees") or 0)
                fees = round(max(0.0, gross - tax - af), 2) if af else round(float(p.get("fees") or 0), 2)
                b = book.get(pid)
                if b is None:
                    if pcur != cur or abs(gross - due) > 0.01:
                        state = "wrong_currency" if pcur != cur else ("short" if gross < due else "over")
                    elif ck and str(p.get("checkout") or "") != str(ck):
                        state = "wrong_checkout"
                    elif refd >= gross - 0.01:
                        state = "refunded_before_settle"
                    elif any(v["state"] == "paid" for v in book.values()):
                        state = "duplicate_payment"          # a 2nd card payment for one fee: review + refund, never revenue
                    else:
                        state = "paid"
                    b = book[pid] = {"state": state, "gross": gross, "tax": tax, "fees": fees, "currency": pcur,
                                     "refunded": 0.0, "at": now}
                    if state == "paid":
                        s = {"evidence": "Whop payment %s" % pid, "amount": round(gross - tax, 2), "currency": pcur,
                             "fees": fees, "tax": tax, "payment": pid, "at": now, "by": "whop-own"}
                        S.setdefault("settlements", []).append(s)
                        S["settled"] = s
                    if state != "paid":
                        x["fee"]["review"] = "payment %s: %s" % (pid, state)     # shown to Kino/owner, never counted
                    ev.append((pid, state))
                if b["state"] == "paid" and refd > b["refunded"] + 0.005:     # each new refund increment, once
                    inc = round(refd - b["refunded"], 2)
                    S.setdefault("settlements", []).append({"evidence": "Whop refund %s" % pid, "amount": -inc,
                                                            "currency": pcur, "payment": pid, "at": now,
                                                            "by": "whop-own-refund"})
                    b["refunded"] = refd
                    ev.append((pid, "refunded %.2f" % inc))
            paid = [b for b in book.values() if b["state"] == "paid"]
            net = round(sum(b["gross"] - b["tax"] - b["fees"] - b["refunded"] for b in paid), 2)
            fully_refunded = paid and all(b["refunded"] >= b["gross"] - 0.01 for b in paid)
            x["fee"]["received_net"] = net
            if x.get("pwyw"):
                x["pwyw"] = "refunded" if fully_refunded else "paid" if paid else (
                    "payment_problem" if book else x["pwyw"])
            if paid and not fully_refunded and x["status"] != "completed" and (
                    "delivered" in S or "result_verified" in S or (x.get("pwyw") and "referred" in S)):
                x["status"], x["completed"] = "completed", now
            return ev
        ev = _mut(f, path) or []
        for pid, st in ev:
            _log("OWN FEE %s %s -> %s" % (did, pid, st))
            out.append((did, st))
    return out


def reconcile_provider_fees(path=None, payments=None, now=None):
    """due vs paid vs refunded, per deal: a confirmed Whop payment of the right amount settles the deal once (evidence =
    the Whop payment id); a short or refunded payment is shown, never counted as settled -> [(deal, state)]"""
    now = now or time.time()
    out = []
    for did, d in load(path)["deals"].items():
        pf = d.get("provider_fee") or {}
        if not pf.get("link"):
            continue
        w = provider_fee_paid(d, payments)
        net = round(w["gross"] - w["refunded"], 2)
        due = float(pf.get("amount") or 0)
        state = ("paid" if net >= due - 0.01 and w["currency"] == pf.get("currency") else
                 "refunded" if w["gross"] and net <= 0.01 else "short" if w["gross"] else "asked")
        if state != pf.get("state"):
            def f(D, did=did, state=state, w=w, net=net):
                x = D["deals"][did]
                x["provider_fee"] = dict(x.get("provider_fee") or {}, state=state, received=net, payments=w["ids"], checked=now)
                if state == "paid":
                    x["provider_fee"]["paid"] = now
                    S = x["steps"]
                    if not any(str(s.get("evidence") or "").endswith(",".join(w["ids"])) for s in S.get("settlements") or []):
                        s = {"evidence": "Whop payment " + ",".join(w["ids"]), "amount": net, "currency": w["currency"],
                             "at": now, "by": "whop"}
                        S.setdefault("settlements", []).append(s)
                        S["settled"] = s
                    if "delivered" in S or "result_verified" in S:
                        x["status"], x["completed"] = "completed", now
                elif state == "refunded" and x["provider_fee"].get("paid"):
                    x["provider_fee"]["paid"] = None
                    x["steps"].setdefault("settlements", []).append({"evidence": "Whop refund " + ",".join(w["ids"]),
                                                                    "amount": -float(w["refunded"]), "currency": w["currency"],
                                                                    "at": now, "by": "whop"})
            _mut(f, path)
            _log("PROVIDER FEE %s -> %s (received %.2f of %.2f %s)" % (did, state, net, due, pf.get("currency")))
        out.append((did, state))
    return out


def whop_fee(d, payments=None):
    """what Whop CONFIRMED for this deal's fee: gross (excl. tax), fees, refunded - from Whop's own records"""
    out = {"gross": 0.0, "fees": 0.0, "refunded": 0.0, "currency": ""}
    try:
        if payments is None:
            import kino_whop as KW
            payments = KW._load("production").get("payments") or []
        bk = d.get("own_payments")
        ok_ids = None if bk is None else {k for k, v in bk.items() if v.get("state") == "paid"}
        for p in payments:
            if p.get("mission") == "deal:" + d["id"] and p.get("status") == "paid" and (
                    ok_ids is None or str(p.get("id")) in ok_ids):     # 12-25 Dot: only the ONE payment booked as paid
                out["gross"] += float(p.get("gross") or 0) - float(p.get("tax") or 0)
                af = float(p.get("after_fees") or 0)
                out["fees"] += max(0.0, float(p.get("gross") or 0) - float(p.get("tax") or 0) - af) if af else 0.0
                out["refunded"] += float(p.get("refunded") or 0)
                out["currency"] = str(p.get("currency") or "").upper()
    except Exception:
        pass
    return out


def ai_cost_eur(did, costs=None):
    """execution AI cost booked to this deal (cost rows carrying job=deal:<id>)"""
    try:
        if costs is None:
            import kino_economy as KE
            costs = KE.costs(days=365).get("per_job") or {}
        v = costs.get("deal:" + did) or costs.get(did) or 0
        return round(float(v.get("usd") if isinstance(v, dict) else v) * 0.93, 2)
    except Exception:
        return 0.0


def acquisition_eur(d, lines=None, released=None):
    """his share of what finding leads cost: AI spend in the lead lanes (demand / leads) over the 7 days before the deal
    opened, split evenly over the leads released to his agenda in those 7 days. An ALLOCATION, shown as such."""
    t1 = float(d.get("opened") or time.time())
    t0 = t1 - 7 * 86400
    try:
        if lines is None:
            import kino_economy as KE
            import kino_spend_guard as SG
            lines = [float(j.get("usd") or 0) for j in KE._raw_lines(KE.COSTS, t0) if t0 <= float(j.get("t") or 0) <= t1
                     and SG.lane_of(j.get("src") or "", j.get("tag") or "", j.get("job") or "") in ("demand", "leads")]
        if released is None:
            import kino_demand as KD
            released = sum(1 for r in (KD._j().get("leads") or {}).values() if t0 <= float(r.get("released") or 0) <= t1)
        return round(sum(lines) * 0.93 / max(1, released), 2)
    except Exception:
        return 0.0


def contribution(d, payments=None, costs=None, acq=None):
    """-> {revenue_eur (SETTLED only), costs by kind, contribution_eur, expected_eur (never counted)}"""
    rev = sum(_eur(x.get("amount"), x.get("currency")) or 0 for x in (d.get("steps") or {}).get("settlements") or []
              if x.get("by") not in ("whop-own", "whop-own-refund"))      # 12-25: his own card fee is read from Whop below
    w = whop_fee(d, payments)
    wr = _eur(w["gross"], w["currency"] or "EUR") or 0
    C = {k: 0.0 for k in COST_KINDS}
    C["payment_fee"] += _eur(w["fees"], w["currency"] or "EUR") or 0
    C["refund"] += _eur(w["refunded"], w["currency"] or "EUR") or 0
    C["execution"] += ai_cost_eur(d["id"], costs)
    if not any(c["kind"] == "acquisition" for c in d.get("costs") or []):
        C["acquisition"] += acquisition_eur(d) if acq is None else acq
    for c in d.get("costs") or []:
        C[c["kind"]] += float(c["eur"])
    conv = (d.get("steps") or {}).get("converted") or {}
    expected = _eur(conv.get("amount_due"), conv.get("currency")) if conv and not (d["steps"].get("settlements")) else 0
    total = round(rev + wr, 2)
    return {"revenue_eur": total, "costs": {k: round(v, 2) for k, v in C.items()}, "contribution_eur": round(total - sum(C.values()), 2),
            "expected_not_counted_eur": expected or 0}


def _missions_profitable():
    """paid client missions (kino_missions) completed AND verified, with positive profit after fees, tax, refunds, AI cost
    and money spent for them (kino_economy.books / mission_profit)"""
    out = []
    try:
        import kino_economy as KE
        import kino_missions as KM
        for row in (KE.books() or {}).get("rows") or []:
            m = KM.get(row.get("mission")) if row.get("mission") else None
            if m and KM.success(m) and float(row.get("profit") or 0) > 0:
                out.append({"id": m["id"], "kind": "mission", "contribution_eur": round(float(row["profit"]), 2)})
    except Exception as e:
        _log("milestone missions unreadable: %s" % str(e)[:120])
    return out


def milestone(path=None, payments=None, costs=None, missions=None, acq=None):
    """the owner's milestone: 10 genuinely profitable COMPLETED missions"""
    done = [{"id": d["id"], "kind": "deal:%s/%s" % (d["mode"], d["method"]), **contribution(d, payments, costs, acq)}
            for d in load(path)["deals"].values() if d["status"] == "completed"
            or (d["status"] != "void" and "delivered" in (d.get("steps") or {}) and whop_fee(d, payments).get("gross"))]
    good = [x for x in done if x["contribution_eur"] > 0]
    if missions is None:                       # the books read the whole cost log (~10 s): at most every 30 min
        c = load(path).get("mission_cache") or {}
        if time.time() - float(c.get("t") or 0) < 1800:
            ms = c.get("rows") or []
        else:
            ms = _missions_profitable()

            def f(D, ms=ms):
                D["mission_cache"] = {"t": time.time(), "rows": ms}
            _mut(f, path)
    else:
        ms = missions
    return {"profitable": len(good) + len(ms), "goal": MILESTONE, "deals": good, "missions": ms,
            "completed_not_profitable": [x["id"] for x in done if x["contribution_eur"] <= 0]}


NEXT = {"open": "find / confirm a supplier (provider_confirmed) - or void it",
        "provider_confirmed": "agree the plan with the buyer (buyer_agreed); tell them what you earn if a supplier pays you (disclosed)",
        "in_progress": "follow the work to delivery (delivered) - agree your fee and when it is due first (fee_agreed), verify "
                       "the result you charge for (result_verified), then the money (settled)",
        "commission_due": "commission owed: once the completion is verified (delivered / result_verified), send the provider "
                          "their payment link (deal op provider_fee_link) - exactly the agreed fee, once their country is on "
                          "record (step payer_country who provider); it settles itself when Whop confirms the payment. Mention a "
                          "payment link to them only after provider_fee_link answered ok with a url"}

NEXT["confirmed"] = NEXT["provider_confirmed"]
PWYW_NEXT = {"invited": "invited once to pay what they want - wait for their answer, never ask again; their amount -> "
                        "step pwyw_chosen (their exact words), then fee_link for exactly it",
             "chosen": "they chose an amount: send the fee_link once (their country on record first - step payer_country, "
                       "what THEY said); a passed country check is not a link - promise nothing until fee_link answered "
                       "ok with a url; Whop's confirmation settles it by itself",
             "zero_said": "they chose zero: you may answer ONCE, gently, that the smallest voluntary amount is 1 EUR (step "
                          "pwyw_min_offered) - or close now with pwyw_chosen amount 0",
             "min_offered": "you named the 1 EUR minimum once - never again; their amount -> pwyw_chosen; a no or no answer "
                            "-> pwyw_chosen amount 0 (words: their no, or 'no answer') closes it",
             "zero": "they chose nothing: thanked, closed"}            # deals written before 12-24 keep their old status name


def hold(did, why, reopen, path=None, now=None):
    """12-24 (Dot, MD Pabel): a deal parked - no step but void until unhold(); the reason and the reopen condition are shown"""
    def f(D):
        d = D["deals"].get(did)
        if not d:
            return "no deal %s" % did
        d["hold"] = {"why": str(why)[:300], "reopen": str(reopen)[:200], "t": now or time.time()}
        return ""
    return _mut(f, path)


def unhold(did, why, path=None, now=None):
    def f(D):
        d = D["deals"].get(did)
        if not d or not d.get("hold"):
            return "no hold on %s" % did
        d.setdefault("hold_log", []).append(dict(d.pop("hold"), lifted=now or time.time(), lifted_why=str(why)[:200]))
        return ""
    return _mut(f, path)


def board(path=None, now=None):
    """open deals with their next step - what he sees in his coordination round and his work"""
    now = now or time.time()
    out = []
    for d in load(path)["deals"].values():
        if d["status"] in ("void", "completed"):
            continue
        out.append({"id": d["id"], "lead": d["lead"][:120], "mode": d["mode"], "method": d["method"], "status": d["status"],
                    "supplier": d.get("supplier"), "days": round((now - float(d["opened"])) / 86400, 1),
                    "next": PWYW_NEXT.get(d.get("pwyw")) or NEXT.get(d["status"], ""),
                    **({"pay_what_you_want": d["pwyw"]} if d.get("pwyw") else {})})
    return out


def act(j, path=None):
    """his work action "deal": {op: open|step|cost|fee_link|show|milestone, ...} -> what he sees back"""
    op = str(j.get("op") or "show").lower()
    if op == "open":
        did, why = open_deal(j.get("lead"), j.get("mode"), j.get("method"), j.get("need") or "", j.get("supplier") or "",
                             j.get("buyer") or "", j.get("why") or "", path=path)
        return ("deal %s open (%s). %s" % (did, why or "new", NEXT["open"])) if did else "refused: " + why
    if op == "step":
        ev = {k: v for k, v in j.items() if k not in ("action", "op", "id", "deal", "step")}
        r = step(j.get("id") or j.get("deal"), j.get("step"), path=path, **ev)
        return r and "refused: " + r or "recorded %s on %s" % (j.get("step"), j.get("id") or j.get("deal"))
    if op == "cost":
        r = cost(j.get("id") or j.get("deal"), j.get("kind"), j.get("amount_eur"), j.get("note") or "", path=path)
        return r and "refused: " + r or "cost recorded"
    if op == "fee_link":
        r = fee_link(j.get("id") or j.get("deal"), j.get("amount"), j.get("currency") or "EUR", j.get("title") or "Kinoverse", path=path)
        return ("card link for your fee: %s. %s" % (r["url"], LINK_OK_SAY)) if r.get("ok") else "refused: %s" % r.get("err")
    if op == "provider_fee_link":
        r = provider_fee_link(j.get("id") or j.get("deal"), path=path)
        return ("payment link for the provider's agreed success fee (send it to them): %s. %s" % (r["url"], LINK_OK_SAY)) \
            if r.get("ok") \
            else "refused: %s" % r.get("err")
    if op == "milestone":
        m = milestone(path)
        return "profitable completed missions: %d of %d. %s" % (m["profitable"], m["goal"], json.dumps(m, ensure_ascii=False)[:1500])
    D = load(path)["deals"]
    if j.get("id") or j.get("deal"):
        d = D.get(j.get("id") or j.get("deal"))
        return json.dumps(dict(d, money=contribution(d)), ensure_ascii=False)[:3000] if d else "no such deal"
    return json.dumps(board(path), ensure_ascii=False)[:3000] or "no open deal"


def published(path=None):
    """the deal book for Muse and Dot (no buyer names or contacts): lead, way, method, status, what is still needed"""
    return [{"deal": d["id"], "lead_id": d["lead"], "mode": d["mode"], "method": d["method"], "status": d["status"],
             "supplier": d.get("supplier") or None, "needs": NEXT.get(d["status"], "")}
            for d in load(path)["deals"].values() if d["status"] != "void"]
