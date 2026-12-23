"""2026-12-23 (owner: "Publish the unique-person commercial funnel in the Bridge, distinguishing actual messages, customers
served, verified bookings and money received from potential match pairs. Ensure Whop payments are included in revenue").

One count per PERSON (never per pair, per message or per channel), from the books that record facts:
  messaged          a message really left to them: his own offer (lead agenda applied) or an introduction (match sent)
  replied           they wrote back after it
  in_conversation   people in a sale conversation with him (kino_commerce: they answered him)
  served            verified delivery only (12-23 owner pt 4): delivery evidence + a verified result or money in, or a
                    client mission a second look saw delivered - never his reading of who is a customer
  bookings          verified booking evidence only: a result he checked (result_verified) or the provider's confirmation
                    (converted); paid register orders apart
  identities        one person across channels (union of the identifiers met together); one payment counted once
  money_received    real money, by currency: Whop production payments (owner tests shown apart), paid register deals,
                    deal settlements. Whop sandbox and test ledgers are never counted.
  potential_pairs   matches found - possibilities, not people reached
Counts only in the Bridge file (radar/kino-funnel.json): no names, no addresses, no texts."""
import json, os, time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = "radar/kino-funnel.json"
# payments the owner made himself to test the checkout (not customer money); listed by payment id
OWNER_TESTS = {"pay_vtqjkCoxbuUDDo": "owner pilot payment 12-08 (1 USD checkout test)"}
DONE = ("applied", "answered", "won", "done", "delivered", "paid")


def _j(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return default


def _key(x):
    """one spelling per identifier: an email lower-case; a link without scheme, www, query or trailing slash"""
    k = str(x or "").strip().lower()
    if k.startswith("mailto:"):
        k = k[7:]
    if "://" in k:
        k = k.split("://", 1)[1]
    if k.startswith("www."):
        k = k[4:]
    return k.split("?", 1)[0].split("#", 1)[0].rstrip("/")


class People:
    """12-23 (owner pt 4: "deduplicate payments and identities across channels"): every record gives the identifiers it
    holds (email, handle, profile link, account); identifiers met together in one record are one person (union-find), so
    the same person reached by email and on Bluesky, or as a lead and a deal, counts once"""

    def __init__(self):
        self.up = {}

    def find(self, k):
        self.up.setdefault(k, k)
        while self.up[k] != k:
            self.up[k] = self.up[self.up[k]]
            k = self.up[k]
        return k

    def add(self, *ids):
        ks = [_key(x) for x in ids if _key(x)]
        for k in ks[1:]:
            a, b = self.find(ks[0]), self.find(k)
            if a != b:
                self.up[b] = a
        return ks[0] if ks else ""

    def count(self, keys):
        return len({self.find(k) for k in keys if k})


def whop_money(path=None, ids=False):
    """Whop production ledger -> ({currency: net}, {currency: owner-test net}, sandbox payments ignored[, payment ids]);
    one payment counts once even if the ledger holds it twice"""
    W = _j(path or os.path.join(HERE, "kino_payments_production.json"), {})
    real, tests, seen = {}, {}, set()
    for l in W.get("ledger") or []:
        pid = _key(l.get("payment"))
        if pid and pid in seen:
            continue
        seen.add(pid)
        try:
            c = str(l.get("currency") or "?").upper()[:3]
            v = float(l.get("net") or 0)
        except Exception:
            continue
        b = tests if l.get("payment") in OWNER_TESTS else real
        b[c] = round(b.get(c, 0) + v, 2)
    sb = len(_j(os.path.join(HERE, "kino_payments_sandbox.json"), {}).get("payments") or {}) if path is None else 0
    return (real, tests, sb, seen - {""}) if ids else (real, tests, sb)


OWNER_UIDS = ("kino", "std", "expenses")


def _test_uid(uid):
    try:
        return bool(__import__("kino_state").is_test_uid(uid))
    except Exception:
        return str(uid).startswith("kctest")


def build(now=None, opps=None, match_path=None, deals=None, commerce=None, whop_path=None, register=None, missions=None):
    now = now or time.time()
    if opps is None:
        opps = _j(os.path.join(HERE, "kino_income.json"), {}).get("opps") or {}
    import kino_match as M
    d = M.load(match_path)
    P = d["profiles"]
    msg, rep, own_m, intro_m = set(), set(), set(), set()
    U = People()
    # his own offers and introduction letters that left (the lead agenda)
    for o in opps.values():
        if o.get("status") not in DONE:
            continue
        ex = o.get("extra") or {}
        _mp = P.get(str((ex.get("match") or {}).get("profile") or "")) if isinstance(ex.get("match"), dict) else None
        k = U.add(ex.get("contact"), ex.get("author"), (_mp or {}).get("who"), (_mp or {}).get("url"),
                  None if (ex.get("contact") or ex.get("author")) else o.get("url"))
        if not k:
            continue
        msg.add(k)
        (intro_m if str(ex.get("klass") or "").startswith("match_") else own_m).add(k)
        if o.get("status") in ("answered", "won", "done", "delivered", "paid"):
            rep.add(k)
    # matchmaking messages (a letter or a public comment) - one person whatever the number of pairs
    for m in d["matches"].values():
        if not (m.get("sent") or m.get("pursued")):
            continue
        p = P.get(m["demand"] if m.get("to") == "customer" else m["supply"])
        if not p:
            continue
        k = U.add(M._person(p), p.get("url"), (p.get("contact") or {}).get("email") if isinstance(p.get("contact"), dict) else None)
        msg.add(k)
        intro_m.add(k)
        if m.get("replied"):
            rep.add(k)
    if deals is None and match_path is None:
        try:
            deals = __import__("kino_brokerage").load()["deals"]
        except Exception:
            deals = {}
    D = [x for x in (deals or {}).values() if x.get("status") != "void"]
    dk = lambda x: U.add(x.get("buyer"), x.get("buyer_email"), x.get("lead"), x.get("id"))
    _ev = lambda x, n: bool(str(((x.get("steps") or {}).get(n) or {}).get("evidence") or "").strip())
    # 12-23 (owner pt 4: "count bookings only from verified booking evidence"): a result he checked (result_verified, e.g. a
    # confirmed booking) or the provider's own confirmation of the sale (converted) - a buyer's "yes" is not a booking
    booked = {dk(x) for x in D if _ev(x, "result_verified") or _ev(x, "converted")}
    # ("count served customers only from verified delivery, not model-assigned customer status"): a delivery with its
    # evidence AND a verified result or money in; paid client missions a second look saw delivered (kino_missions.success)
    served = {dk(x) for x in D if _ev(x, "delivered") and (_ev(x, "result_verified") or x.get("status") == "completed")}
    money, seen_pay = {}, set()
    wr, wt, sb, wids = whop_money(whop_path, ids=True) if (whop_path or match_path is None) else ({}, {}, 0, set())
    for x in D:
        for s in ((x.get("steps") or {}).get("settlements") or []):
            try:
                pid = _key(s.get("payment") or s.get("ref") or "")
                ev = str(s.get("evidence") or "")
                if (pid and (pid in seen_pay or pid in wids)) or any(w in ev.lower() for w in wids):
                    continue                           # the same payment already counted (Whop, or another settlement)
                if pid:
                    seen_pay.add(pid)
                c = str(s.get("currency") or "?").upper()[:3]
                money[c] = round(money.get(c, 0) + float(s.get("amount") or 0), 2)
            except Exception:
                pass
    # sale conversations and customers (kino_commerce, every channel)
    if commerce is None and match_path is None:
        try:
            import kino_commerce as KC
            commerce = KC.funnel(now=now)
        except Exception:
            commerce = {}
    model_customers = int((commerce or {}).get("by_stage", {}).get("customer") or 0)   # his reading - shown, never counted
    if missions is None and match_path is None:
        try:
            import kino_missions as KM
            missions = [m for m in KM._load().get("missions") or [] if KM.success(m)]
        except Exception:
            missions = []
    for m in missions or []:
        uid = str(m.get("uid") or "")
        if not uid or uid in OWNER_UIDS or _test_uid(uid):
            continue
        served.add(U.add("uid:" + uid, m.get("email")))
    # real paid register deals (Whop production proof)
    if register is None and match_path is None:
        try:
            import kino_register as KR
            register = KR._deals().get("deals") or []
        except Exception:
            register = []
    paid_orders = set()
    for x in register or []:
        if x.get("status") == "paid" and not str(x.get("proof") or "").startswith("whop-sandbox:"):
            paid_orders.add(U.add(x.get("email"), x.get("name"), x.get("id")))
    for c, v in wr.items():
        money[c] = round(money.get(c, 0) + v, 2)
    return {"schema_version": 1, "written_by": "kino",
            "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
            "unit": "unique people (one count per person, whatever the channel or the number of pairs)",
            "messaged": U.count(msg), "messaged_own_offer": U.count(own_m), "messaged_introduction": U.count(intro_m),
            "replied": U.count(rep),
            "in_conversation": int((commerce or {}).get("conversations") or 0),
            "quoted": int((commerce or {}).get("quoted") or 0), "agreed": int((commerce or {}).get("agreed") or 0),
            "served": U.count(served),
            "served_note": "verified delivery only (delivery evidence + verified result or money in; client missions a "
                           "second look saw delivered); his own reading of who is a customer is apart",
            "model_read_customers_not_counted": model_customers,
            "verified_bookings": U.count(booked),
            "paid_orders": U.count(paid_orders),
            "money_received": money,
            "money_note": "real money only: Whop production + paid deals; Whop sandbox (%d test payments) and test ledgers "
                          "never counted" % sb,
            "owner_tests": wt,
            "potential_pairs": len(d["matches"]),
            "potential_note": "pairs are possibilities his matching found - nobody is reached by a pair"}


def write(bridge=None, now=None, data=None):
    """-> the Bridge path when the file changed (the caller commits it with its own files), else None"""
    if bridge is None:
        import kino_coordination as KCo
        bridge = KCo._bridge()
    data = data or build(now)
    body = json.dumps(data, ensure_ascii=False, indent=1)
    fp = os.path.join(bridge, OUT)
    try:
        old = json.load(open(fp, encoding="utf-8"))
        if {k: v for k, v in old.items() if k != "updated"} == {k: v for k, v in data.items() if k != "updated"}:
            return None                                # only the clock moved: no commit
    except Exception:
        pass
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    with open(fp + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write(body)
    os.replace(fp + ".tmp", fp)
    return OUT


def publish(now=None, data=None):
    import kino_coordination as KCo
    rel = write(now=now, data=data)
    if rel:
        KCo.commit_push([rel], "radar: kino unique-person commercial funnel")
    return rel


if __name__ == "__main__":
    import sys
    r = build()
    print(json.dumps(r, ensure_ascii=False, indent=1))
    if "--publish" in sys.argv:
        publish(data=r)
