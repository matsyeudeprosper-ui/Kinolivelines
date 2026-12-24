"""12-24 (Dot, a German law firm: referral fees for legal instructions are prohibited there): a typed regulated-profession
flag from the supplier reading blocks every fee ask from that provider - in his offer note, in the Free-plan agreement and in
the deal book. Synthetic data, temp stores, no model, no web, never the live books."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_suppliers as KS, kino_dispatch as D, kino_brokerage as B
tmp = tempfile.mkdtemp()
ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)
LAW = {"profession": "lawyer", "jurisdiction": "Germany", "referral_fee": "restricted", "why": "test"}
check("restricted -> blocked", "restricted" in KS.fee_blocked(LAW))
check("unknown fee rules for a regulated profession -> blocked", KS.fee_blocked(dict(LAW, referral_fee="unknown")))
check("allowed -> not blocked", KS.fee_blocked(dict(LAW, referral_fee="allowed")) == "")
check("no profession -> not blocked", KS.fee_blocked({"profession": "", "referral_fee": "unknown"}) == "" and KS.fee_blocked(None) == "")
DS = os.path.join(tmp, "d.json")
r = D.agree("supplier:law.test", "\"ok 10%\"", "mail", "percent", 10, path=DS, regulated=LAW)
check("agree: a percent fee for a restricted lawyer -> refused", "no fee terms" in r)
check("agree: fee_kind none for the same lawyer -> accepted", D.agree("supplier:law.test", "\"ok, free\"", "mail", path=DS, regulated=LAW) == "")
check("agree: a hairdresser's fee still accepted", D.agree("supplier:hair.test", "\"ok 10%\"", "mail", "percent", 10, path=DS,
                                                           regulated={"profession": ""}) == "")
SP = os.path.join(tmp, "s.json")
json.dump({"suppliers": {"law.test": {"status": "verified", "regulated": LAW}, "hair.test": {"status": "verified"}}},
          open(SP, "w", encoding="utf-8"))
BP = os.path.join(tmp, "b.json")
did, why = B.open_deal("lead1", "matchmaking", "referral_commission", supplier="law.test", path=BP, path_sup=SP)
check("deal: referral_commission from a restricted lawyer -> refused", did is None and "not from this supplier" in why)
did, why = B.open_deal("lead1", "matchmaking", "coordination_fee", supplier="law.test", path=BP, path_sup=SP)
check("deal: the customer's coordination_fee stays possible", did and why == "")
did, why = B.open_deal("lead2", "matchmaking", "referral_commission", supplier="hair.test", path=BP, path_sup=SP)
check("deal: commission from an unregulated supplier still possible", did and why == "")
src = open(os.path.join(os.path.dirname(KS.__file__), "kino_suppliers.py"), encoding="utf-8").read()
check("reader asks for the typed regulated field", '\\"regulated\\": {\\"profession\\"' in src and "not legal advice" in src)
msrc = open(os.path.join(os.path.dirname(KS.__file__), "kino_match.py"), encoding="utf-8").read()
check("offer note: NO FEE wins over recruiting/fee text", "NO FEE FROM THIS PROVIDER" in msrc and "elif t is sup and not KDp_agreed" in msrc)
check("re-verification refreshes supplier_kind + regulated on a known profile", '"mandate", "supplier_kind", "regulated"' in msrc)
print("%d ok, %d failed" % (ok, fail)); sys.exit(1 if fail else 0)
