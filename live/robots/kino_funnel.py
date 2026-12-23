"""2026-12-23 (owner: "Publish the unique-person commercial funnel in the Bridge, distinguishing actual messages, customers
served, verified bookings and money received from potential match pairs. Ensure Whop payments are included in revenue").

One count per PERSON (never per pair, per message or per channel), from the books that record facts:
  messaged          a message really left to them: his own offer (lead agenda applied) or an introduction (match sent)
  replied           they wrote back after it
  in_conversation   people in a sale conversation with him (kino_commerce: they answered him)
  served            customers who got delivered work (commerce stage customer + completed deals)
  bookings          verified bookings: a deal the buyer agreed, a result verified, or a real paid register deal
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
    return str(x or "").strip().lower()


def whop_money(path=None):
    """Whop production ledger -> ({currency: net}, {currency: owner-test net}, sandbox payments ignored)"""
    W = _j(path or os.path.join(HERE, "kino_payments_production.json"), {})
    real, tests = {}, {}
    for l in W.get("ledger") or []:
        try:
            c = str(l.get("currency") or "?").upper()[:3]
            v = float(l.get("net") or 0)
        except Exception:
            continue
        b = tests if l.get("payment") in OWNER_TESTS else real
        b[c] = round(b.get(c, 0) + v, 2)
    sb = len(_j(os.path.join(HERE, "kino_payments_sandbox.json"), {}).get("payments") or {}) if path is None else 0
    return real, tests, sb


def build(now=None, opps=None, match_path=None, deals=None, commerce=None, whop_path=None, register=None):
    now = now or time.time()
    if opps is None:
        opps = _j(os.path.join(HERE, "kino_income.json"), {}).get("opps") or {}
    import kino_match as M
    d = M.load(match_path)
    P = d["profiles"]
    msg, rep, own_m, intro_m = set(), set(), set(), set()
    # his own offers and introduction letters that left (the lead agenda)
    for o in opps.values():
        if o.get("status") not in DONE:
            continue
        ex = o.get("extra") or {}
        k = _key(ex.get("contact") or ex.get("author") or o.get("url"))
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
        k = _key(M._person(p))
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
    dk = lambda x: _key(x.get("buyer") or x.get("lead") or x.get("id"))
    booked = {dk(x) for x in D if {"buyer_agreed", "result_verified"} & set(x.get("steps") or {})}
    served = {dk(x) for x in D if x.get("status") == "completed"}
    money = {}
    for x in D:
        for s in ((x.get("steps") or {}).get("settlements") or []):
            try:
                c = str(s.get("currency") or "?").upper()[:3]
                money[c] = round(money.get(c, 0) + float(s.get("amount") or 0), 2)
            except Exception:
                pass
    # sale conversations and customers (kino_commerce, every channel)
    if commerce is None and match_path is None:
        try:
            import kino_commerce as KC
            commerce = KC.funnel(now=now)
            served_c = sum(1 for p in KC.load()["people"].values() if p.get("stage") == "customer")
        except Exception:
            commerce, served_c = {}, 0
    else:
        served_c = int((commerce or {}).get("by_stage", {}).get("customer") or 0)
    # real paid register deals (Whop production proof)
    if register is None and match_path is None:
        try:
            import kino_register as KR
            register = KR._deals().get("deals") or []
        except Exception:
            register = []
    for x in register or []:
        if x.get("status") == "paid" and not str(x.get("proof") or "").startswith("whop-sandbox:"):
            booked.add(_key(x.get("email") or x.get("name") or x.get("id")))
    wr, wt, sb = whop_money(whop_path) if (whop_path or match_path is None) else ({}, {}, 0)
    for c, v in wr.items():
        money[c] = round(money.get(c, 0) + v, 2)
    return {"schema_version": 1, "written_by": "kino",
            "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
            "unit": "unique people (one count per person, whatever the channel or the number of pairs)",
            "messaged": len(msg), "messaged_own_offer": len(own_m), "messaged_introduction": len(intro_m),
            "replied": len(rep),
            "in_conversation": int((commerce or {}).get("conversations") or 0),
            "quoted": int((commerce or {}).get("quoted") or 0), "agreed": int((commerce or {}).get("agreed") or 0),
            "served": len(served) + served_c,
            "verified_bookings": len(booked),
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
