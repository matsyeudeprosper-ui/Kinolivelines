"""test_domains_sandbox.py (2026-12-10, owner: test the domain workflow without charging anyone) - the real kino_domains
flow against Cloudflare's Registrar SANDBOX (kino_cf.SANDBOX = True: every call goes to registrar-sandbox/, .com/.net only,
no real domain). Whop payment notice simulated as a sandbox payment (test account only), sent twice. Temp stores, own locks.
    python -X utf8 review/eval/test_domains_sandbox.py
"""
import os, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_cf as CF
CF.SANDBOX = True
assert CF._rp() == "registrar-sandbox"
import kino_domains as KD, kino_pay as KP, kino_missions as KM, kino_spend as KS, kino_income as KI, kino_whop as KW

OK = FAIL = 0
def check(name, cond, info=""):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name + ("" if cond else "   <- %s" % (info,)))

D = tempfile.mkdtemp(prefix="domsbx_")
KD.STORE, KD.LOG, KD.OFF = (os.path.join(D, n) for n in ("dom.json", "dom.log", "dom_off"))
KP.STORE, KM.STORE, KS.STORE, KI.STORE, KI.LOG = (os.path.join(D, n) for n in ("pay.json", "mis.json", "spend.json", "inc.json", "inc.log"))
for m in (KD, KP, KM, KS):
    m._LK = threading.RLock()
TOLD, OWNER = [], []
KM.feedback = lambda uid, text: None
KP._owner_note = lambda line, uid="": OWNER.append(line)
KS.NOTIFY = None
KD.TELL = lambda uid, cid, text: TOLD.append(text)
KD.NOTIFY = lambda line: OWNER.append(line)
KD.threading = type("T", (), {"Thread": lambda *a, **k: type("X", (), {"start": lambda s: None})()})
CALLS = []
class Sandbox:                                  # the real kino_cf calls (sandbox paths), counted
    def __getattr__(self, n):
        f = getattr(CF, n)
        def w(*a, **k):
            CALLS.append(n)
            return f(*a, **k)
        return w
KD.REG_OVERRIDE = Sandbox()
KW.mission_paid = lambda ref: "whop-sandbox"

uid, name = "kctest_sbx", "kinoverse-sbx-%d.com" % int(time.time())
card = KD.card_domain(name, 1, uid)
check("sandbox price card (live sandbox domain-check)", card.get("ok"), card)
ref = KP.manual(card["suggest_eur"], "domain sandbox test", kind="chatjob", method="card", cur="EUR", uid=uid, cid="c_" + uid, third=card["third_eur"])
d = KP._load(); x = next(i for i in d["invoices"] if i["ref"] == ref)
x.update(domain=card["domain"], site="", status="paid", paid_usd=float(card["suggest_eur"]), payment="whop:sbx-" + ref); KP._save(d)
ms = KM._load(); ms["missions"].append({"id": "m" + ref, "ref": ref, "uid": uid, "paid": True, "budget_eur": float(card["third_eur"])}); KM._save(ms)
KD.registrant(ref, "customer", "Test Person", "test.person@example.com", "06 12 34 56 78", "1 rue de l'Essai", "Testville", "75001", "FR")
inv = KD._invoice(ref)
r1 = KD.on_paid(inv)
st = KD.order(ref).get("state")
if st != "done":
    r1 = KD.purchase(ref)
for _ in range(20):                             # async: poll until a terminal state
    if KD.order(ref).get("state") in ("done", "failed"):
        break
    time.sleep(3); KD.purchase(ref)
o = KD.order(ref)
check("payment notice 1 -> sandbox registration done", o.get("state") == "done", (r1, o.get("state"), o.get("events", [])[-3:] if isinstance(o.get("events"), list) else o))
s = CF.reg_status(name)
check("sandbox status says succeeded", ((s.get("result") or {}).get("state")) == "succeeded", s)
n1 = CALLS.count("reg_create")
r2 = KD.on_paid(KD._invoice(ref))
check("payment notice 2 (duplicate) -> nothing new", r2 == "again" and CALLS.count("reg_create") == n1 == 1, (r2, CALLS))
check("listed in the SANDBOX registrations", any((g.get("domain_name") or g.get("name")) == name for g in (CF.reg_list() or [])))
CF.SANDBOX = False
check("NOT in the real registrations", not any((g.get("domain_name") or g.get("name")) == name for g in (CF.reg_list() or [])))
check("customer told it is registered", any("REGISTERED" in t for t in TOLD), TOLD[-1:])
print("RESULT %s (%d ok, %d fail) domain %s" % ("OK" if not FAIL else "FAIL", OK, FAIL, name))
