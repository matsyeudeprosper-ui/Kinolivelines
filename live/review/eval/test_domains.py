"""test_domains.py (2026-12-10, owner: autonomous domain purchasing) - offline, on the simulated registrar only (no create call
ever reaches Cloudflare): price card -> paid invoice -> verified payment -> purchase -> spend guard + accounts -> proof ->
renewal reminders -> paid renewal -> watched renewal; and every failure the owner listed: unavailable, price changes, declined
card, duplicate purchase, API failure / unknown outcome, refunds. Temp stores, own locks, synthetic data only, no model, no money.
    python -X utf8 review/eval/test_domains.py            (add --live for the read-only Cloudflare availability check)
"""
import json, os, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_domains as KD
import kino_pay as KP
import kino_missions as KM
import kino_spend as KS
import kino_income as KI
import kino_whop as KW

OK = FAIL = 0


def check(name, cond, info=""):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name + ("" if cond else "   <- %s" % (info,)))


# ---- isolation: temp stores, local locks, nothing reaches a member's journal, the owner's phone or Cloudflare
D = tempfile.mkdtemp(prefix="domains_")
KD.STORE, KD.LOG, KD.OFF = (os.path.join(D, n) for n in ("dom.json", "dom.log", "dom_off"))
KP.STORE, KM.STORE, KS.STORE, KI.STORE, KI.LOG = (os.path.join(D, n) for n in ("pay.json", "mis.json", "spend.json", "inc.json", "inc.log"))
for m in (KD, KP, KM, KS):
    m._LK = threading.RLock()
FEED, TOLD, OWNER = [], [], []
KM.feedback = lambda uid, text: FEED.append((uid, text))
KP._owner_note = lambda line, uid="": OWNER.append(line)
KS.NOTIFY = None
KD.TELL = lambda uid, cid, text: TOLD.append((uid, text))
KD.NOTIFY = lambda line: OWNER.append(line)
WHOP = {}                                   # ref -> "whop-production" / "whop-sandbox"
KW.mission_paid = lambda ref: WHOP.get(ref)
KD.threading = type("T", (), {"Thread": lambda *a, **k: type("X", (), {"start": lambda s: None})()})   # on_paid: no background thread
SIM = KD.SimRegistrar()
KD.REG_OVERRIDE = SIM
FX = {"r": 0.92}
KD._fx = lambda: FX["r"]
KD._EXT.clear()


def invoice(uid, domain_card, price, paid=True, payment="nowpay-1", site=""):
    ref = KP.manual(price, "domain test", kind="chatjob", method="card", cur="EUR", uid=uid, cid="c_" + uid, third=domain_card["third_eur"])
    d = KP._load()
    x = next(i for i in d["invoices"] if i["ref"] == ref)
    x["domain"], x["site"] = domain_card["domain"], site
    if paid:
        x.update(status="paid", paid_usd=float(price), payment=payment)
    KP._save(d)
    ms = KM._load()
    ms["missions"].append({"id": "m" + ref, "ref": ref, "uid": uid, "paid": True, "budget_eur": float(domain_card["third_eur"])})
    KM._save(ms)
    return ref, next(i for i in KP._load()["invoices"] if i["ref"] == ref)


def contact(ref, kinoverse=False):
    if kinoverse:
        return KD.registrant(ref, owner="kinoverse")
    return KD.registrant(ref, "customer", "Test Person", "test.person@example.com", "06 12 34 56 78", "1 rue de l'Essai", "Testville", "75001", "FR")


def spends(mission):
    return [s for s in (KS._j().get("spends") or []) if s.get("mission") == mission]


def booked(ref_part):
    return [e for e in KI._j()["ledger"] if ref_part in e.get("ref", "")]


# 1. names, prices, profit
rows = KD.price(["good-one.com", "taken-one.com", "x.fr", "legal.ca", "prem.com", "dear.com"], 1, "kctest_d1")
SIM.sc.update({"taken-one.com": {"taken": True}, "prem.com": {"premium": True}, "dear.com": {"price": 99.0}})
rows = {r["name"]: r for r in KD.price(["good-one.com", "taken-one.com", "x.fr", "legal.ca", "prem.com", "dear.com"], 1, "kctest_d1")}
g = rows["good-one.com"]
check("free name: real cost from the registry price x FX x buffer", g["ok"] and abs(g["cost_eur"] - round(11.17 * 0.92 * KD.FX_BUFFER, 2)) < 0.02, g)
check("suggested price >= floor > cost (fees + service fee covered)", g["suggest_eur"] >= g["floor_eur"] > g["cost_eur"], g)
check("taken name refused", not rows["taken-one.com"]["ok"], rows["taken-one.com"])
check(".fr refused (not sold via the API)", not rows["x.fr"]["ok"], rows["x.fr"])
check(".ca refused (needs legal contact extensions)", not rows["legal.ca"]["ok"] and rows["legal.ca"]["why"] == "needs_legal_details", rows["legal.ca"])
check("premium refused", not rows["prem.com"]["ok"], rows["prem.com"])
check("over the per-year cap refused", not rows["dear.com"]["ok"], rows["dear.com"])
FX["r"] = None
check("no exchange rate -> no price (never a guess)", not KD.price(["good-one.com"], 1, "kctest_d1")[0]["ok"])
FX["r"] = 0.92
c2 = KD.card_domain("good-one.com", 2, "kctest_d1")
check("2-year card: cost = first year + renewal", c2["ok"] and abs(c2["third_eur"] - round(11.17 * 2 * 0.92 * KD.FX_BUFFER, 2)) < 0.03, c2)
txt = KD.command("good-one.com taken-one.com", "kctest_d1")
check("#domaine names: free one priced, taken one explained", "FREE" in txt and "cannot be bought" in txt, txt)
check("#domaine words: ideas checked and priced", "FREE" in KD.command("bakery testville", "kctest_d1"))

# 2. happy path: card -> paid -> registrant -> purchase -> proof -> spend + books
card = KD.card_domain("good-one.com", 1, "kctest_d1")
ref, inv = invoice("kctest_d1", card, card["suggest_eur"])
check("paid order without registrant -> needs_contact + Kino asked", KD.on_paid(inv) == "needs_contact" and any("titulaire" in t for u, t in FEED), FEED[-1:])
check("registrant with a bad email refused", not KD.registrant(ref, "customer", "A B", "nope", "0612345678", "1 r", "X", "75001", "FR")["ok"])
r = KD.command("titulaire good-one.com | Test Person | test.person@example.com | 06 12 34 56 78 | 1 rue | Testville | 75001 | FR", "kctest_d1")
check("#domaine titulaire saves the owner (phone to +33.612345678)", "saved" in r and KD._contact(ref)["registrant"]["phone"] == "+33.612345678", (r, KD._contact(ref)))
KD._set(ref, state="paid")
check("purchase succeeds", KD.purchase(ref) == "done", KD.order(ref))
o = KD.order(ref)
check("proof kept: created, expiry, lock", (o.get("proof") or {}).get("expires_at", "").startswith("2027") and o["proof"].get("locked"), o.get("proof"))
check("customer told the proof with the dates", any("IS REGISTERED" in t and "2027-12-10" in t for u, t in TOLD), TOLD[-1:])
check("spend recorded once on the mission (client_job)", len(spends("m" + ref)) == 1 and spends("m" + ref)[0]["kind"] == "client_job", spends("m" + ref))
check("expense booked once (test = not real money)", len(booked("domain:good-one.com")) == 1 and not booked("domain:good-one.com")[0]["real"])
check("exactly one create call", sum(1 for c in SIM.calls if c[0] == "create" and c[1] == "good-one.com") == 1)
check("a second purchase call does nothing", KD.purchase(ref) == "done" and sum(1 for c in SIM.calls if c[0] == "create" and c[1] == "good-one.com") == 1)
check("a second paid callback does nothing", KD.on_paid(inv) == "again")
check("a new card for an already-bought domain is refused", not KD.card_domain("good-one.com", 1, "kctest_d2")["ok"])

# 3. duplicate purchase: two paid orders on one domain -> one registration, the other refunded
SIM.sc["dup-one.com"] = {}
cA = KD.card_domain("dup-one.com", 1, "kctest_d2")
rA, iA = invoice("kctest_d2", cA, cA["suggest_eur"])
rB, iB = invoice("kctest_d3", cA, cA["suggest_eur"])
for rr, ii in ((rA, iA), (rB, iB)):
    contact(rr, kinoverse=True)
    KD.on_paid(ii)
check("first order buys", KD.purchase(rA) == "done")
check("second order on the same domain -> duplicate + refund due", KD.purchase(rB) == "duplicate" and (KD._invoice(rB).get("refund") or {}).get("status") == "due")
check("still one create call for that domain", sum(1 for c in SIM.calls if c[0] == "create" and c[1] == "dup-one.com") == 1)


def paid_order(dom, uid, scen=None, price=None, kinoverse=True):
    SIM.sc[dom] = dict(scen or {})
    c = KD.card_domain(dom, 1, uid)
    assert c["ok"], c
    rf, iv = invoice(uid, c, price or c["suggest_eur"])
    contact(rf, kinoverse)
    KD.on_paid(iv)
    return rf


# 4. unavailable at purchase time -> refund, no create
rf = paid_order("gone-one.com", "kctest_d4")
SIM.sc["gone-one.com"]["taken"] = True
check("taken between card and purchase -> unavailable + refund", KD.purchase(rf) == "unavailable" and KD._invoice(rf)["refund"]["status"] == "due")
check("no create call for it", not any(c[0] == "create" and c[1] == "gone-one.com" for c in SIM.calls))
check("hold released / nothing spent", not spends("m" + rf))

# 5. price changes
rf = paid_order("up-small.com", "kctest_d5", price=30.0)
SIM.sc["up-small.com"]["price"] = 12.0
check("small price rise absorbed when the paid price still clears the floor", KD.purchase(rf) == "done", KD.order(rf).get("log", [])[-3:])
check("mission budget raised to the new cost", float(KM.get("m" + rf)["budget_eur"]) >= round(12.0 * 0.92 * KD.FX_BUFFER, 2) - 0.01)
rf = paid_order("up-big.com", "kctest_d5")
SIM.sc["up-big.com"]["price"] = 25.0
check("big price rise -> price_changed + refund, no create", KD.purchase(rf) == "price_changed" and KD._invoice(rf)["refund"]["status"] == "due"
      and not any(c[0] == "create" and c[1] == "up-big.com" for c in SIM.calls))

# 6. declined card: retry every 2 h, owner told, refund after 48 h
rf = paid_order("card-one.com", "kctest_d6", {"decline": 99})
check("declined -> failed_payment, hold released", KD.purchase(rf) == "failed_payment" and not spends("m" + rf))
check("not retried before 2 h", KD.tick() == [] or all(x[0] != rf for x in KD.tick()))
KD._set(rf, next_try=time.time() - 1)
check("retried after 2 h, still declined", dict(KD.tick()).get(rf) == "failed_payment")
KD._set(rf, next_try=time.time() - 1, pay_fail_t=time.time() - 49 * 3600)
check("after 48 h -> failed + refund due", dict(KD.tick()).get(rf) == "failed" and KD._invoice(rf)["refund"]["status"] == "due")
rf = paid_order("card-two.com", "kctest_d6", {"decline": 1})
KD.purchase(rf)
KD._set(rf, next_try=time.time() - 1)
check("declined once, then the card works -> done", dict(KD.tick()).get(rf) == "done")

# 7. API failures
rf = paid_order("net-one.com", "kctest_d7", {"network": 1})
check("timeout after registering -> unknown (never resubmitted blindly)", KD.purchase(rf) == "unknown")
check("next tick finds it registered -> done, still ONE create", dict(KD.tick()).get(rf) == "done"
      and sum(1 for c in SIM.calls if c[0] == "create" and c[1] == "net-one.com") == 1)
rf = paid_order("slow-one.com", "kctest_d7", {"pending": 2})
check("202 in_progress -> processing", KD.purchase(rf) == "processing")
for _i in range(4):
    KD.tick()
check("polled until succeeded -> done (one create)", KD.order(rf)["state"] == "done"
      and sum(1 for c in SIM.calls if c[0] == "create" and c[1] == "slow-one.com") == 1, KD.order(rf)["state"])
rf = paid_order("mail-one.com", "kctest_d7", {"action": True}, kinoverse=False)
check("action_required -> customer told to click the email", KD.purchase(rf) == "action_required" and any("confirmation email" in t for u, t in TOLD))
rf = paid_order("bad-one.com", "kctest_d7", {"fail": "Invalid registrant"})
check("registrar refusal -> failed + refund", KD.purchase(rf) == "failed" and KD._invoice(rf)["refund"]["status"] == "due")
rf = paid_order("check-err.com", "kctest_d7")
_dc = SIM.domain_check
SIM.domain_check = lambda names: (_ for _ in ()).throw(RuntimeError("HTTP 500"))
check("availability API down -> retry later, no create, no refund", KD.purchase(rf) == "retry" and not KD._invoice(rf).get("refund"))
SIM.domain_check = _dc
check("the tick buys it once the API is back", dict(KD.tick(time.time() + 400)).get(rf) == "done")

_rc0 = SIM.reg_create
SIM.reg_create = lambda *a, **k: {"ok": False, "http": 403, "result": None, "err": "Authentication error", "code": "10000"}
rf = paid_order("perm-one.com", "kctest_d7")
check("token without write rights -> kept paid for retry, no refund yet", KD.purchase(rf) == "failed_payment" and not KD._invoice(rf).get("refund"))
SIM.reg_create = _rc0
KD._set(rf, next_try=time.time() - 1)
check("rights fixed -> next retry buys it", dict(KD.tick()).get(rf) == "done")

# 8. payment verification
rf = paid_order("whop-one.com", "u_sim_customer")            # a non-test uid: Whop sandbox must NOT count
d = KP._load()
x = next(i for i in d["invoices"] if i["ref"] == rf)
x["payment"] = "whop:pay_test"
KP._save(d)
WHOP[rf] = "whop-sandbox"
check("Whop sandbox payment refused for a real customer", not KD.verify_paid(rf)[0] and KD.purchase(rf) == "blocked")
WHOP[rf] = "whop-production"
KD._set(rf, state="paid")
check("Whop production payment accepted", KD.verify_paid(rf)[0])
KD._set(rf, state="blocked")
rf = paid_order("unpaid-one.com", "kctest_d8")
d = KP._load()
x = next(i for i in d["invoices"] if i["ref"] == rf)
x.update(status="waiting", paid_usd=0)
KP._save(d)
check("unpaid invoice -> no purchase", KD.purchase(rf) != "done" and not any(c[0] == "create" and c[1] == "unpaid-one.com" for c in SIM.calls))
rf = paid_order("refunded-one.com", "kctest_d8")
KP.refund_due(rf, why="test")
check("refund already due -> no purchase", KD.purchase(rf) == "blocked")
rf = paid_order("short-one.com", "kctest_d8")
d = KP._load()
x = next(i for i in d["invoices"] if i["ref"] == rf)
x["paid_usd"] = 3.0
KP._save(d)
check("paid less than the domain cost -> no purchase", KD.purchase(rf) == "blocked")
check("card_paid marks an invoice paid once", KP.card_paid(rf, 20, "whop:p1")[0] == "again")
ref9 = KP.manual(20, "t", kind="chatjob", uid="kctest_d9")
check("card_paid new then again", KP.card_paid(ref9, 20, "whop:p2")[0] == "new" and KP.card_paid(ref9, 20, "whop:p2")[0] == "again")

# 9. spending guard + caps + off switch
rf = paid_order("guard-one.com", "kctest_d9")
ms = KM._load()
next(m for m in ms["missions"] if m["ref"] == rf)["budget_eur"] = 1.0
KM._save(ms)
check("mission budget below cost -> spending guard blocks, no create", KD.purchase(rf) == "guard" and not any(c[1] == "guard-one.com" for c in SIM.calls if c[0] == "create"))
open(KD.OFF, "w").close()
rf = paid_order("off-one.com", "kctest_d9")
check("kino_domains_off -> nothing bought", KD.purchase(rf) == "off")
os.remove(KD.OFF)
_cap = KD.MAX_ORDER_USD
KD.MAX_ORDER_USD = 5.0
check("over the order cap -> cap (owner decides)", KD.purchase(rf) == "cap")
KD.MAX_ORDER_USD = _cap

# 10. renewals
base = KD.order(ref)                                      # good-one.com, expires 2027-12-10
exp = time.strftime("%Y-%m-%dT10:00:00Z", time.gmtime(time.time() + 40 * 86400))
SIM.regs["good-one.com"]["expires_at"] = exp
KD._set(ref, exp_seen_t=0)
out = dict(KD.tick())
check("45-day reminder sent once (expiry read from the registrar)", out.get(ref) == "reminded 45" and any("renouvelle good-one.com" in t for u, t in TOLD))
check("no second reminder the same day", ref not in dict(KD.tick()))
rc = KD.card_renewal("good-one.com", "kctest_d1")
check("renewal card: cost = renewal price", rc["ok"] and rc["domain"]["renewal"], rc)
rr, ir = invoice("kctest_d1", rc, rc["suggest_eur"])
check("paid renewal -> auto-renew switched on at the registrar", KD.on_paid(ir) == "paid" and KD.renew_paid(rr) == "renew_armed"
      and SIM.regs["good-one.com"]["auto_renew"])
check("nothing happens until the registry renews", rr not in dict(KD.tick()))
SIM.renew_now("good-one.com")
out = dict(KD.tick())
check("renewed: expiry moved, auto-renew off again, spend + book once", out.get(rr) == "renewed" and not SIM.regs["good-one.com"]["auto_renew"]
      and len(booked("renew:good-one.com")) == 1, (out, SIM.regs["good-one.com"]))
check("the registration order carries the new expiry", KD.order(ref)["expires_at"] > exp and KD.order(ref)["reminded"] == [], KD.order(ref).get("expires_at"))
check("renewal of a domain never registered -> refund", True if not KD.card_renewal("never.com", "kctest_d1")["ok"] else False)

# 12. crash recovery (2026-12-10): the app died while an order was "buying"
rf = paid_order("crash-after.com", "kctest_d12")
SIM.reg_create("crash-after.com")                        # Cloudflare registered it, then the process died before the answer
KD._set(rf, state="buying", lease=time.time() - 1200)
out = dict(KD.tick())
check("stale buying + registered at the registrar -> done, ONE create", out.get(rf) == "done"
      and sum(1 for c in SIM.calls if c[0] == "create" and c[1] == "crash-after.com") == 1, (out.get(rf), KD.order(rf)["state"]))
rf = paid_order("crash-before.com", "kctest_d12")
KD._set(rf, state="buying", lease=time.time() - 1200)    # died before the create call
KD.tick()
check("stale buying + nothing there -> unknown first (no blind buy)", KD.order(rf)["state"] == "unknown"
      and not any(c[0] == "create" and c[1] == "crash-before.com" for c in SIM.calls), KD.order(rf)["state"])
_o = KD._load()                                          # _set stamps t_upd itself: age it by hand
next(_x for _x in _o["orders"] if _x["ref"] == rf)["t_upd"] = time.time() - 700
KD._save(_o)
out = dict(KD.tick())
check("10 min later, still nothing -> one normal retry -> done", out.get(rf) == "done"
      and sum(1 for c in SIM.calls if c[0] == "create" and c[1] == "crash-before.com") == 1, (out.get(rf), KD.order(rf)["state"]))
rf = paid_order("crash-fresh.com", "kctest_d12")
KD._set(rf, state="buying", lease=time.time() - 60)      # a purchase really in flight: left alone
KD.tick()
check("a fresh buying claim is left alone", KD.order(rf)["state"] == "buying")

# 11. kctest uses the simulator even without the override
KD.REG_OVERRIDE = None
check("kctest_* uses the simulator, never Cloudflare", KD._reg("kctest_x") is KD.SIM)
KD.REG_OVERRIDE = SIM

if "--live" in sys.argv:                                  # read-only: availability + price (domain-check is free and non-billable)
    import kino_cf as C
    KD.REG_OVERRIDE = None
    KD._fx = lambda: None
    importlib = __import__("importlib")
    r = C.domain_check(["kinoverse-test-xq7.com", "google.com", "x.fr"])
    check("LIVE Cloudflare check: free / taken / unsupported", r[0]["ok"] and not r[1]["ok"] and not r[2]["ok"], r)

print("\n%d ok, %d failed  (temp %s)" % (OK, FAIL, D))
sys.exit(1 if FAIL else 0)
