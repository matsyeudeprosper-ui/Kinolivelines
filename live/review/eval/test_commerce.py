"""test_commerce.py (2026-12-10, owner commercial model) - offline: catalogue prices are profitable, a not-yet-deliverable
service is refused, negotiation keeps profit (site 45 yes / 20 no), effort pricing for new work, the paid slice of mission
room is protected from free work, A-F accounts never double-count. Temp stores, own lock, synthetic only, no model, no money.
    python -X utf8 review/eval/test_commerce.py
"""
import json, os, sys, tempfile, time, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_catalogue as KC
import kino_economy as E
import kino_spend_guard as G

OK = FAIL = 0


def check(name, cond, info=""):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name + ("" if cond else "   <- %s" % (info,)))


d = tempfile.mkdtemp(prefix="commerce_")
E.COSTS, E.STORE, E.CFG, E.TTS = (os.path.join(d, n) for n in ("costs.jsonl", "eco.json", "cfg.json", "tts.jsonl"))
E.plan_rate = lambda days=30: 0.16                       # the measured rate, fixed for the test
E._missions = lambda: [{"id": "mkcpaid", "paid": True, "ref": "R1", "uid": "kctest_c1"}, {"id": "mkcfree", "uid": "kctest_c1"}]

# 1. every live catalogue service passes at its own reference price
bad = []
for s in KC.live():
    ok, floor, b = E.check_quote_full(s["eur"], kind=s["key"])
    if not ok or b.get("expected_profit_eur", 0) <= 0:
        bad.append((s["key"], s["eur"], floor))
check("all %d live services are profitable at their reference price" % len(KC.live()), not bad, bad)
check("catalogue has later services with a blocker", all(s["blocker"] for s in KC.CATALOGUE if s["status"] != "live")
      and any(s["status"] != "live" for s in KC.CATALOGUE))

# 2. not deliverable yet -> refused
later = next(s for s in KC.CATALOGUE if s["status"] != "live")
ok, _, b = E.check_quote_full(later["eur"] * 3, kind=later["key"])
check("a later service is refused even at 3x price", not ok and b.get("not_live"), b)

# 3. negotiation: site 45 yes, 20 no
check("site at 45 (negotiated) passes", E.check_quote_full(45, kind="site_create")[0])
check("site at 20 refused (loss)", not E.check_quote_full(20, kind="site_create")[0])
b = E.check_quote_full(59, kind="site_create")[2]
check("profit = price - fee - tax - refund risk - exec - rev - contingency - own cash", abs(
    59 - b["payment_fee_eur"] - b["tax_eur"] - b.get("refund_risk_eur", 0) - b["execution_eur"] - b["revisions_eur"] - b["contingency_eur"] - b["own_cash_eur"]
    - b["expected_profit_eur"]) < 0.05, b)
check("compute shown as plan share, not cash", b["plan_rate"] == 0.16 and b["own_cash_eur"] >= 0)

# 4. new work priced by effort, bigger effort -> higher floor
fl = [E.check_quote_full(500, effort=e)[1] for e in ("petit", "moyen", "gros", "tres gros")]
check("effort floors rise petit < moyen < gros < tres gros", fl == sorted(fl) and len(set(fl)) == 4, fl)
check("third-party money raises the floor 1:1 or more", E.check_quote_full(500, third_eur=50, effort="petit")[1] >= fl[0] + 50)

# 5. paid slice protected
G.HERE, G.STATE, G.CFG = d, os.path.join(d, "g.json"), os.path.join(d, "gcfg.json")
for n in ("LIMITS_FILE", "RES_FILE", "CAP_FILE", "SHADOW_LOG", "COSTS"):
    setattr(G, n, None)
G._lock = lambda: G._LOCAL
sys.modules["kino_commit"] = types.SimpleNamespace(owed_steps=lambda: 0)
json.dump({"ceilings": {"cash_usd_day": 2.0, "total_usd_day": 80.0}, "capacity_mode": "on",
           "capacity": {"learn_every_s": 10 ** 7, "paid_share": 0.30}}, open(G.CFG, "w"))
G._LEARN["mem"] = None
json.dump({"t": time.time(), "5h": 20.0, "24h": 100.0, "7d": 600.0, "runaway": 150.0, "normal_24h": 50.0, "u7_at": 0.0,
           "n": {}, "src": {}}, open(G._f("CAP_FILE"), "w"))
dl = time.time() + 24 * 3600
okf, why = G.mission_reserve("mfree1", exec_usd=35.0, deadline=dl, paid=False)
okp, _ = G.mission_reserve("mpaid1", exec_usd=35.0, deadline=dl, paid=True)
check("a free job may not take the protected paid slice", not okf and "paid work" in str(why), why)
check("the same size paid job fits", okp)
G.mission_release("mpaid1", "test")

# 6. accounts: each row once
rows = [{"t": time.time(), "usd": 1.0, "src": "kino_work:_step", "tag": "kino_work.log", "job": "mkcpaid", "m": "sonnet"},
        {"t": time.time(), "usd": 2.0, "src": "kino_one:reply", "tag": "kctest_c1_1796000000.log", "m": "sonnet"},
        {"t": time.time(), "usd": 4.0, "src": "kino_sales:find", "tag": "kino_sales.log", "m": "sonnet"},
        {"t": time.time(), "usd": 8.0, "src": "kino_dream:night", "tag": "kino_dream.log", "m": "sonnet"}]
open(E.COSTS, "w").write("\n".join(json.dumps(r) for r in rows) + "\n")
a = E.accounts(1.0)
tot = sum(a[k]["plan_equiv_usd"] + a[k]["cash_usd"] for k in E.ACCOUNTS)
check("accounts sum to the cost log (no double count)", abs(tot - 15.0) < 0.01, {k: a[k] for k in E.ACCOUNTS})
check("paid job cost lands in B", a["B"]["plan_equiv_usd"] == 1.0, a["B"])
check("commercial prospecting lands in C", a["C"]["plan_equiv_usd"] == 4.0, a["C"])

# 7. member prompt block: catalogue + no later service offered as live
blk = KC.block()
check("member block lists live prices and a NOT SOLD YET line", "59" in blk and "NOT SOLD YET" in blk.upper(), blk[:200])
# 8. local currency: a fixed peg needs no network; an unknown code gives no rate (euros only, never a guess)
la = E.local_amount(59, "XOF")
check("XOF shown at the fixed peg", la and la["amount"] == round(59 * 655.957) and "peg" in la["src"], la)
check("an unknown currency gives no rate", E.local_amount(59, "ZZZ") is None)

# 9. past price cards -> pricing record + lived cases (synthetic store; old cards without a service are left out)
import tempfile
import kino_university as KU
_ef = tempfile.mktemp(suffix=".json")
_now = time.time()
json.dump({"invoices": [
    {"kind": "chatjob", "service": "site_create", "usd": 59, "status": "paid", "t": _now - 86400, "uid": "s1", "quote": {"floor_eur": 27.7}},
    {"kind": "chatjob", "service": "site_create", "usd": 79, "status": "cancelled", "why": "too expensive for them", "t": _now - 3600, "uid": "s2"},
    {"kind": "chatjob", "service": "leads_50", "usd": 29.99, "status": "waiting", "t": _now - 9 * 86400, "uid": "s3"},
    {"kind": "chatjob", "service": "leads_50", "usd": 29.99, "status": "waiting", "t": _now - 3600, "uid": "s4"},
    {"kind": "chatjob", "usd": 9, "status": "cancelled", "t": _now - 3600, "uid": "s5"}]}, open(_ef, "w"))
R = KC.quote_record(path=_ef)
check("record counts won / lost / left unpaid / open per service",
      R.get("site_create", {}).get("paid") == 1 and R["site_create"]["cancelled"] == 1 and R.get("leads_50", {}).get("unpaid") == 1
      and R["leads_50"]["open"] == 1 and "other" not in R, R)
_old = KC.EARN
KC.EARN = _ef
try:
    Q = KU._quote_cases()
finally:
    KC.EARN = _old
    os.remove(_ef)
check("closed cards become lived cases (won 1, lost 2), open ones wait", sorted(c["outcome"] for c in Q) == ["lost", "lost", "won"], Q)

print("\n%d ok, %d failed" % (OK, FAIL))
sys.exit(1 if FAIL else 0)
