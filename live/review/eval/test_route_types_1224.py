"""12-24 (Dot + Kino, Zenaba): typed route states - synthetic data only, no live store, no model, no web."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_suppliers as KS
import kino_match as KM
import kino_route as KR

OK = FAIL = 0
def check(n, c, x=""):
    global OK, FAIL
    OK, FAIL = (OK + 1, FAIL) if c else (OK, FAIL + 1)
    print("PASS" if c else "FAIL", n, "" if c else x)

PAGE = "Coiffure afro. Envoyez une demande gratuite pour recevoir leurs propositions. Une question sur votre espace ? Ecrivez-nous."
def fetch(u):
    return {"status": "ok", "text": PAGE, "final": u, "facts": {"contacts": {"emails": [], "forms": 1, "facebook": []}}}
def asker(rtype, purpose):
    return lambda sysm, user: {"exists": True, "name": "Synth Market", "services": ["hair"], "coverage": ["91"],
        "contact": {"channel": "form", "detail": "support form", "url": "https://synth.example/contact", "purpose": purpose},
        "contacts": [], "approach": {"ok": True, "quote": "Envoyez une demande gratuite pour recevoir leurs propositions.", "why": "x"},
        "route": {"type": rtype, "quote": "Coiffure afro.", "why": "synthetic"}, "quality": {"score": 3}}
S = {"id": "synth.example", "website": "https://synth.example/", "claims": {}}
v = KS.verify_one(S, asker("platform_directory", "customer_support"), fetch)
check("verifier stores the typed route", v["route"]["type"] == "platform_directory", v.get("route"))
check("verifier keeps the contact purpose", v["contact"].get("purpose") == "customer_support", v["contact"])
v2 = KS.verify_one(S, asker("made_up", "x"), fetch)
check("unknown type -> 'unknown', bad purpose dropped", v2["route"]["type"] == "unknown" and "purpose" not in v2["contact"], v2)
check("a verified record without route is re-read", KS._due({"status": "verified", "verified_at": 9e12, "approach": {}}, 9e12))
check("...but not again within RETRY_S of a failed try (12-24 retry loop: 19 reads/hour)",
      not KS._due({"status": "verified", "verified_at": 9e12, "approach": {}, "tried_at": 9e12 - 180}, 9e12))
check("...and again after RETRY_S", KS._due({"status": "verified", "verified_at": 9e12, "approach": {},
                                             "tried_at": 9e12 - KS.RETRY_S - 1}, 9e12))
check("...and not once it has one", not KS._due({"status": "verified", "verified_at": 9e12, "approach": {}, "route": {}}, 9e12))

def prof(rtype, purpose="business"):
    p = {"src": "registry", "url": "supplier:synth.example", "approach": {"ok": True},
         "contact": {"channel": "form", "detail": "f", "url": "https://synth.example/contact", "purpose": purpose}, "contacts": []}
    if rtype:
        p["supplier_kind"] = {"type": rtype}
    return p
KM._opted = lambda d: False
for t in ("platform_directory", "customer_booking", "unknown"):
    check("no door for a %s" % t, KM.door(prof(t)) is None)
for t in ("true_supplier", "partner_invited_channel", None):
    o = KR.options(prof(t), can=lambda ch: "kino")
    check("route options stay open for %s" % t, o and o[0]["open"], o)
o = KR.options(prof("true_supplier", "customer_support"), can=lambda ch: "kino")
check("a customer-support form is never an approach door", o and not o[0]["open"] and "support" in o[0]["why"], o)
import json, shutil, tempfile
import kino_income as KI
T = tempfile.mkdtemp(prefix="krt_")
MP = os.path.join(T, "kino_match.json")
json.dump({"profiles": {}, "matches": {}, "asks": {}}, open(MP, "w"))
json.dump({"suppliers": {"market.example/x": {"id": "market.example/x", "status": "verified", "route": {"type": "platform_directory", "why": "lists stylists"}},
                         "salon.example": {"id": "salon.example", "status": "verified", "route": {"type": "true_supplier"}},
                         "said.example": {"id": "said.example", "status": "consented", "route": {"type": "unknown"}},
                         "old.example": {"id": "old.example", "status": "verified"}}},
          open(os.path.join(T, "kino_suppliers.json"), "w"))
MC = KI._match_closed(MP)
check("a marketplace's matchmaking lead leaves the agenda", "platform_directory" in MC.get("supplier:market.example/x", ""), MC)
check("a true supplier, a consented provider, an un-typed record stay", not {"supplier:salon.example", "supplier:said.example", "supplier:old.example"} & set(MC), MC)
shutil.rmtree(T, ignore_errors=True)
print("%d passed, %d failed" % (OK, FAIL)); sys.exit(1 if FAIL else 0)
