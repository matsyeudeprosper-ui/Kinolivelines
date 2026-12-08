"""kino_treasury.py (2026-12-08, owner: "Implement proper treasury management: provider balances, reserved funds, payments, refunds,
currency conversion and reconciliation.")

The money picture of delegated work, in ONE place. It never moves money - Kino has no withdrawal, transfer or payment power;
the owner (or a payment rail he switched on) does every real movement. It KNOWS and it REFUSES:
  - provider balances: what the owner says he put in a provider's wallet (RentAHuman, Huint... prepaid). Only the owner sets
    them (set_balance by="owner"); Kino can read them, never raise them
  - per provider: held (a send in flight), committed (sent, not yet paid or freed), payable (work verified, pay not settled),
    paid (settled), freed (cancel confirmed) - computed from the gateway store, so they can never drift from it
  - can_commit(provider, eur): a wallet provider needs balance - held - committed - paid >= eur (nothing is sent on money that
    is not there); "own" helpers are paid by the owner by hand, within the gateway's caps
  - refunds owed: cancelled / failed missions whose client money was not committed and not given back yet
  - fx(cur): a live ECB rate (kino_crawl.fx, cached a day) with its date; when it is unknown the rough constant is used AND the
    answer says it is an estimate (a price in another currency is then "about", never confirmed)
  - reconcile(): gateway vs ledger vs balances - every mismatch listed, nothing auto-corrected
2026-12-08 round 3 (review: "extend manual balance registration with live provider balance reconciliation wherever supported.
Retain currency, transaction references, actual fees and cancellation deductions"):
  - a balance is kept in the PROVIDER'S OWN currency (amount + currency) next to its EUR value and the rate used
  - live_balance(provider): where the adapter can read the wallet (provider.balance()), the live figure is fetched (read-only,
    only for a provider the owner switched on) and kept with its time; it never replaces the owner's record by itself
  - what is free = the SMALLER of (owner's record minus our own flows) and (live wallet minus what is still promised)
  - reconcile_live(): owner's record minus what the provider's own records say was paid / kept since, against the live wallet -
    any gap is listed with both figures (a fee we did not know, a payment we did not see, a top-up not recorded)
  - movements(provider): each job's money as the PROVIDER reported it: amount, currency, transaction reference, actual fee,
    and on a cancel what was kept (worker part and fee apart) with its reference - never recomputed from our estimate
"""
import json, os, time, threading

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_treasury.json")
AUDIT = os.path.join(HERE, "kino_treasury_audit.jsonl")
try:
    import kino_state as _KS
    _LK = _KS.xlock("kino_treasury")
except Exception:
    _LK = threading.RLock()
WALLET = ("rentahuman", "huint", "execution_market")   # prepaid wallets; others: owner pays by hand / not built
ROUGH = {"USD": 1.08}                                     # EUR -> cur, only when no live rate is known


def _j():
    try:
        d = json.load(open(STORE, encoding="utf-8"))
    except Exception:
        d = {}
    d.setdefault("balances", {})
    d.setdefault("fx", {})
    return d


def _save(d):
    tmp = STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STORE)


def _audit(ev, **kw):
    try:
        with open(AUDIT, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(t=round(time.time()), ev=ev, **kw), ensure_ascii=False) + "\n")
    except Exception:
        pass


CURRENCY = {"rentahuman": "USD", "huint": "USD", "execution_market": "USD"}     # the wallet's own currency (their docs)
LIVE_FRESH_S = 1800


def set_balance(provider, eur=None, by="owner", ref="", amount=None, currency=None):
    """the owner says how much is in a provider wallet (after a top-up or a statement). Nobody else can. Either eur, or
    amount + currency (the wallet's own currency, kept as given; its EUR value uses the rate of that moment, said with it)"""
    if by != "owner":
        return "only the owner sets a provider balance"
    cur = str(currency or ("EUR" if amount is None else CURRENCY.get(provider, "EUR"))).upper()
    rate, how = fx(cur)
    if amount is None:
        if eur is None:
            return "give the amount"
        amount, cur, rate, how = float(eur), "EUR", 1.0, "exact"
    eur_v = round(float(amount) / (rate or 1.0), 2)
    with _LK:
        d = _j()
        d["balances"][provider] = {"eur": eur_v, "amount": round(float(amount), 2), "currency": cur, "fx": rate, "fx_how": how,
                                   "t": round(time.time()), "ref": str(ref)[:80], "paid_at_set": _flows(provider)["paid"]}
        _save(d)
    _audit("set_balance", provider=provider, eur=eur_v, amount=amount, currency=cur, ref=ref)
    return "ok"


def live_balance(provider, force=False):
    """the wallet as the provider itself reports it now -> {"amount", "currency", "eur", "t", ...} or None (no such reading:
    the adapter has none, the provider is off, or it did not answer). Read-only. Never raises."""
    d = _j()
    L = (d.get("live") or {}).get(provider)
    if L and not force and time.time() - float(L.get("t") or 0) < LIVE_FRESH_S:
        return L
    try:
        import kino_gateway as G
        if provider in ("own", "lab") and not force:
            return None
        if not G.enabled(provider) or not G.provider(provider).ready():
            return None                           # an adapter the owner has not switched on is never called
        b = G.provider(provider).balance()
    except Exception as e:
        _audit("live_balance_error", provider=provider, err=str(e)[:120])
        return None
    if not isinstance(b, dict) or b.get("amount") is None:
        return None
    cur = str(b.get("currency") or "EUR").upper()
    rate, how = fx(cur)
    L = dict(b, amount=round(float(b["amount"]), 2), currency=cur, eur=round(float(b["amount"]) / (rate or 1.0), 2),
             fx=rate, fx_how=how, t=round(time.time()))
    with _LK:
        d = _j()
        d.setdefault("live", {})[provider] = L
        _save(d)
    _audit("live_balance", provider=provider, amount=L["amount"], currency=cur)
    return L


def movements(provider, gd=None):
    """each job's money as the provider reported it (never our estimate): -> [{"mission", "ext", "state", "quoted_eur",
    "amount", "currency", "ref", "fee", "kept", "kept_fee", "kept_ref", "t"}]"""
    try:
        import kino_gateway as G
        gd = gd or G._j()
    except Exception:
        return []
    out = []
    for m in (gd.get("missions") or {}).values():
        if m.get("lab"):
            continue
        for j in m.get("jobs") or []:
            if j.get("provider") != provider:
                continue
            st = "freed" if j.get("released") else (j.get("pay") or ("payable" if j.get("verified") else "committed"))
            out.append({"mission": m["id"], "ext": j.get("ext"), "state": st, "quoted_eur": float(j.get("cost") or 0),
                        "amount": j.get("paid_amount"), "currency": j.get("paid_currency") or j.get("kept_currency"),
                        "ref": j.get("pay_ref") or "", "fee": j.get("fee_amount"), "kept": j.get("kept_amount"),
                        "kept_fee": j.get("kept_fee"), "kept_ref": j.get("cancel_ref") or "", "t": j.get("settled_t") or j.get("t")})
    return out


def reconcile_live(provider, gd=None):
    """owner's record - what the provider's own records say left the wallet since = what the wallet should hold; against the
    live figure. -> list of lines (empty = they agree, or there is no live reading). Nothing is corrected."""
    b = _j()["balances"].get(provider)
    L = live_balance(provider)
    if not L:
        return []
    if not b:
        return ["%s: the wallet reports %.2f %s but the owner never recorded a balance" % (provider, L["amount"], L["currency"])]
    cur = L["currency"]
    out, gone, unknown = [], 0.0, 0
    for mv in movements(provider, gd):
        if float(mv.get("t") or 0) < float(b["t"]):
            continue
        if mv["state"] == "settled":
            if mv.get("amount") is None or (mv.get("currency") or cur) != cur:
                unknown += 1
                rate = float(b.get("fx") or fx(cur)[0] or 1.0)
                gone += mv["quoted_eur"] * rate
            else:
                gone += float(mv["amount"])
            if not mv.get("ref"):
                out.append("%s %s: settled without a transaction reference from %s" % (mv["mission"], mv["ext"], provider))
        elif mv["state"] == "freed" and mv.get("kept"):
            gone += float(mv["kept"])
    start = float(b.get("amount") if b.get("currency") == cur and b.get("amount") is not None else float(b["eur"]) * float(L.get("fx") or 1.0))
    expect = round(start - gone, 2)
    gap = round(float(L["amount"]) - expect, 2)
    if abs(gap) > 0.02:
        out.append("%s wallet: live %.2f %s, expected %.2f (owner's record %.2f - %.2f gone since) - gap %+.2f%s" % (
            provider, L["amount"], cur, expect, start, gone, gap,
            " (%d payment(s) without the provider's own amount: estimate used)" % unknown if unknown else ""))
    return out


def fx(cur="USD"):
    """-> (units of cur per 1 EUR, "live YYYY-MM-DD" | "estimate"). Never blocks long: the crawl cache answers first"""
    cur = str(cur).upper()
    if cur == "EUR":
        return 1.0, "exact"
    d = _j()
    e = d["fx"].get(cur)
    if e and time.time() - e["t"] < 86400:
        return e["r"], "live " + time.strftime("%Y-%m-%d", time.localtime(e["t"]))
    r = None
    try:
        import kino_crawl as KC
        r = KC.fx("EUR", cur)
    except Exception:
        r = None
    if r:
        with _LK:
            d = _j()
            d["fx"][cur] = {"r": float(r), "t": round(time.time())}
            _save(d)
        return float(r), "live " + time.strftime("%Y-%m-%d")
    if e:
        return e["r"], "estimate (last live rate %s)" % time.strftime("%Y-%m-%d", time.localtime(e["t"]))
    return ROUGH.get(cur, 1.0), "estimate"


def _flows(provider, gd=None):
    """from the gateway store (real missions only) -> held / committed / payable / paid / freed / kept, in EUR"""
    try:
        import kino_gateway as G
        gd = gd or G._j()
    except Exception:
        return {"held": 0.0, "committed": 0.0, "payable": 0.0, "paid": 0.0, "freed": 0.0, "kept": 0.0}
    f = {"held": 0.0, "committed": 0.0, "payable": 0.0, "paid": 0.0, "freed": 0.0, "kept": 0.0}
    for r in (gd.get("reserved") or {}).values():
        if r.get("provider") == provider:
            f["held"] += float(r.get("eur") or 0)
    for m in (gd.get("missions") or {}).values():
        if m.get("lab"):
            continue
        for j in m.get("jobs") or []:
            if j.get("provider") != provider:
                continue
            c = float(j.get("cost") or 0)
            if j.get("released"):
                f["freed"] += c - float(j.get("kept") or 0)
                f["kept"] += float(j.get("kept") or 0)
            elif j.get("pay") == "settled":
                f["paid"] += c
            elif j.get("verified"):
                f["payable"] += c
            else:
                f["committed"] += c
    return {k: round(v, 2) for k, v in f.items()}


def available(provider, gd=None):
    """wallet money not yet promised to anyone -> EUR, or None when the owner never set a balance"""
    b = _j()["balances"].get(provider)
    if not b:
        return None
    f = _flows(provider, gd)
    spent_since = f["paid"] + f["kept"] - float(b.get("paid_at_set") or 0)
    a = float(b["eur"]) - f["held"] - f["committed"] - f["payable"] - max(0.0, spent_since)
    L = (_j().get("live") or {}).get(provider)   # a fresh live reading can only LOWER what is free (stored; no network here)
    if L and time.time() - float(L.get("t") or 0) < LIVE_FRESH_S * 2:
        a = min(a, float(L["eur"]) - f["held"] - f["committed"] - f["payable"])
    return round(a, 2)


def can_commit(provider, eur, gd=None):
    """"" or why not. Called by the gateway inside its locked send step (no network here)"""
    if provider in ("own", "lab"):
        return ""
    if provider not in WALLET:
        return "%s has no treasury rule - nothing is committed there" % provider
    a = available(provider, gd)
    if a is None:
        return "the owner has not recorded the %s wallet balance - nothing is sent before he does" % provider
    if float(eur) > a + 0.005:
        return "the %s wallet has %.2f EUR free, the job needs %.2f - the owner tops it up first" % (provider, a, float(eur))
    return ""


def refunds_owed(gd=None):
    try:
        import kino_gateway as G
        gd = gd or G._j()
    except Exception:
        return []
    out = []
    for m in gd["missions"].values():
        if m.get("lab") or m["status"] not in ("cancelled", "failed"):
            continue
        free = float(m["funds"]["eur"]) - float(m.get("spent") or 0) - float(m.get("refunded_eur") or 0)
        if free > 0.005:
            out.append({"mission": m["id"], "eur": round(free, 2)})
    return out


def reconcile():
    """every mismatch between the gateway, the ledger and the wallets -> list of lines (nothing is corrected by itself)"""
    out = []
    try:
        import kino_gateway as G
        gd = G._j()
        out += G.reconcile()
    except Exception as e:
        return ["gateway unreadable: %s" % str(e)[:80]]
    paid_gw = {}
    for m in gd["missions"].values():
        if m.get("lab"):
            continue
        for j in m.get("jobs") or []:
            if j.get("pay") == "settled" and j["provider"] != "own":       # own helpers are booked by kino_helpers.paid
                paid_gw["%s %s" % (m["id"], j.get("ext"))] = float(j.get("cost") or 0)
    try:
        import kino_ledger as KL
        refs = {e.get("ref"): float(e.get("eur") or 0) for e in KL._j().get("entries") or [] if e.get("how") == "gateway"}
        for ref, eur in paid_gw.items():
            if ref[:60] not in refs:
                out.append("settled %s (%.2f EUR) is not in the ledger" % (ref, eur))
    except Exception:
        pass
    for p in _j()["balances"]:
        a = available(p, gd)
        if a is not None and a < -0.005:
            out.append("%s wallet below zero (%.2f EUR) - more committed than the owner put in" % (p, a))
        try:
            out += reconcile_live(p, gd)
        except Exception as e:
            out.append("%s live balance check failed: %s" % (p, str(e)[:80]))
    for r in refunds_owed(gd):
        out.append("refund owed: %s %.2f EUR" % (r["mission"], r["eur"]))
    return out


def block(limit=500):
    """for Kino's work brief: what is free where, what is owed - facts only"""
    B = _j()["balances"]
    parts = []
    for p in sorted(set(B) | {"own"}):
        f = _flows(p)
        a = available(p)
        if not any(f.values()) and a is None:
            continue
        parts.append("%s: %s committed %.2f, payable %.2f, paid %.2f" % (p, ("free %.2f," % a) if a is not None else "", f["committed"],
                                                                         f["payable"], f["paid"]))
    R = refunds_owed()
    s = "TREASURY (you never move money; the owner does): " + ("; ".join(parts) or "no delegated money in play")
    if R:
        s += ". Refunds owed: " + ", ".join("%s %.2f" % (r["mission"], r["eur"]) for r in R[:4])
    return s[:limit]
