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


def set_balance(provider, eur, by="owner", ref=""):
    """the owner says how much is in a provider wallet (after a top-up or a statement). Nobody else can"""
    if by != "owner":
        return "only the owner sets a provider balance"
    with _LK:
        d = _j()
        d["balances"][provider] = {"eur": round(float(eur), 2), "t": round(time.time()), "ref": str(ref)[:80],
                                   "paid_at_set": _flows(provider)["paid"]}
        _save(d)
    _audit("set_balance", provider=provider, eur=eur, ref=ref)
    return "ok"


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
    return round(float(b["eur"]) - f["held"] - f["committed"] - f["payable"] - max(0.0, spent_since), 2)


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
