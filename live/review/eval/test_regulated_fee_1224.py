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
check("model 'allowed' for a regulated profession -> STILL blocked (not legal clearance)", KS.fee_blocked(dict(LAW, referral_fee="allowed")))
check("qualified review recorded -> cleared", KS.fee_blocked(dict(LAW, cleared={"by": "x lawyer", "evidence": "memo", "at": 1})) == "")
check("a half-filled clearance does not clear", KS.fee_blocked(dict(LAW, cleared={"by": "x"})))
check("no profession, well-formed -> not blocked", KS.fee_blocked({"profession": "", "referral_fee": "unknown"}) == "")
check("missing classification (None) -> blocked", KS.fee_blocked(None))
for bad in ({}, {"profession": None, "referral_fee": "unknown"}, {"profession": "", "referral_fee": "maybe"}, "lawyer", []):
    check("malformed %r -> blocked" % (bad,), KS.fee_blocked(bad))
SUPS = {"law.test": {"regulated": LAW}, "hair.test": {"regulated": {"profession": "", "referral_fee": "unknown"}},
        "old.test": {"status": "verified"}}
check("fee_check: canonical #r key resolves to the law firm", "lawyer" in KS.fee_check("supplier:LAW.test#r=abc", SUPS))
check("fee_check: https/www form resolves", KS.fee_check("supplier:https://www.hair.test/", SUPS) == "")
check("fee_check: unknown supplier -> blocked", "not in the registry" in KS.fee_check("supplier:nobody.test", SUPS))
check("fee_check: non-registry provider -> blocked", KS.fee_check("member:K123", SUPS) and KS.fee_check("https://fb/post", SUPS))
check("fee_check: older record without classification -> blocked", KS.fee_check("supplier:old.test", SUPS))
class Boom(dict):
    def get(self, *a):
        raise IOError("disk")
check("fee_check: unreadable registry -> blocked", "could not be read" in KS.fee_check("supplier:hair.test", Boom()))
DS = os.path.join(tmp, "d.json")
r = D.agree("supplier:law.test", "\"ok 10%\"", "mail", "percent", 10, path=DS, regulated=LAW)
check("agree: a percent fee for a restricted lawyer -> refused", "no fee terms" in r)
check("agree: fee_kind none for the same lawyer -> accepted", D.agree("supplier:law.test", "\"ok, free\"", "mail", path=DS, regulated=LAW) == "")
check("agree: a hairdresser's fee still accepted", D.agree("supplier:hair.test", "\"ok 10%\"", "mail", "percent", 10, path=DS,
                                                           suppliers=SUPS) == "")
check("agree: unknown provider + fee -> refused", "no fee terms" in D.agree("supplier:nobody.test", "\"ok 10%\"", "mail", "percent", 10, path=DS, suppliers=SUPS))
check("agree: a test store without suppliers never reads the live registry -> refused", "no fee terms" in
      D.agree("supplier:hair.test", "\"ok 10%\"", "mail", "percent", 10, path=DS))
check("agree: a member provider + fee -> refused", "no fee terms" in D.agree("member:K1", "\"ok 5 EUR\"", "chat", "fixed", 5, "EUR", path=DS, suppliers=SUPS))
SP = os.path.join(tmp, "s.json")
json.dump({"suppliers": {"law.test": {"status": "verified", "regulated": LAW}, "hair.test": {"status": "verified",
          "regulated": {"profession": "", "referral_fee": "unknown"}}, "old.test": {"status": "verified"}}},
          open(SP, "w", encoding="utf-8"))
BP = os.path.join(tmp, "b.json")
did, why = B.open_deal("lead1", "matchmaking", "referral_commission", supplier="law.test", path=BP, path_sup=SP)
check("deal: referral_commission from a restricted lawyer -> refused", did is None and "not with this supplier" in why)
did, why = B.open_deal("lead1", "matchmaking", "coordination_fee", supplier="law.test", path=BP, path_sup=SP)
check("deal: a coordination_fee with a regulated law firm is HELD too (both fee directions)", did is None and "lawyer" in why)
did, why = B.open_deal("lead3", "matchmaking", "referral_commission", supplier="old.test", path=BP, path_sup=SP)
check("deal: commission from an unclassified older supplier -> opens on HOLD only", did and B.load(BP)["deals"][did].get("fee_hold"))
did, why = B.open_deal("lead4", "matchmaking", "referral_commission", supplier="", path=BP, path_sup=SP)
check("deal: commission with no supplier identity -> refused", did is None)
did, why = B.open_deal("lead5", "matchmaking", "referral_commission", supplier="hair.test", path=BP,
                       path_sup=os.path.join(tmp, "missing", "nope.json"))
check("deal: commission when the registry cannot be read -> refused", did is None)
did, why = B.open_deal("lead6", "matchmaking", "coordination_fee", supplier="net:abc", path=BP, path_sup=SP)
check("deal: a customer coordination_fee with no regulated supplier stays possible", did and why == "")
did, why = B.open_deal("lead2", "matchmaking", "referral_commission", supplier="hair.test", path=BP, path_sup=SP)
check("deal: commission from an unregulated supplier still possible", did and why == "")
did, why = B.open_deal("lead7", "matchmaking", "referral_commission", supplier="old.test", path=BP, path_sup=SP)
check("deal: an unclassified registry supplier -> record opens on HOLD (pipeline kept)", did and why == "" and
      B.load(BP)["deals"][did].get("fee_hold"))
B.step(did, "provider_confirmed", evidence="m", what="ok", path=BP, path_sup=SP)
r = B.step(did, "terms_agreed", evidence="their mail", terms="10%", path=BP, path_sup=SP)
check("deal on HOLD: commission terms refused while unclassified", "no money step yet" in r)
def classify(dd):
    dd["suppliers"]["old.test"]["regulated"] = {"profession": "", "jurisdiction": "FR", "referral_fee": "unknown"}
KS._mut(classify, SP)
check("deal on HOLD: once classified clean, the money step goes and the hold lifts",
      B.step(did, "terms_agreed", evidence="their mail", terms="10%", path=BP, path_sup=SP) == ""
      and not B.load(BP)["deals"][did].get("fee_hold"))
def lawify(dd):
    dd["suppliers"]["old.test"]["regulated"] = None
    dd["suppliers"]["late.test"] = {"status": "verified"}
KS._mut(lawify, SP)
did, _ = B.open_deal("lead8", "matchmaking", "referral_commission", supplier="late.test", path=BP, path_sup=SP)
def late_law(dd):
    dd["suppliers"]["late.test"]["regulated"] = LAW
KS._mut(late_law, SP)
B.step(did, "provider_confirmed", evidence="m", what="ok", path=BP, path_sup=SP)
check("deal on HOLD: classified later as a restricted lawyer -> money steps refused",
      "lawyer" in B.step(did, "terms_agreed", evidence="m", terms="10%", path=BP, path_sup=SP))
src = open(os.path.join(os.path.dirname(KS.__file__), "kino_suppliers.py"), encoding="utf-8").read()
check("reader asks for the typed regulated field, never 'allowed'", '\\"regulated\\": {\\"profession\\"' in src
      and "never clears a fee" in src and "allowed|restricted" not in src)
check("records without the field are re-read", '"regulated" not in s' in src)
v = KS.__dict__.get("verify_one")
msrc = open(os.path.join(os.path.dirname(KS.__file__), "kino_match.py"), encoding="utf-8").read()
check("offer note: NO FEE wins over recruiting/fee text", "NO FEE FROM THIS PROVIDER" in msrc and "NO fee of any kind - record it with fee_kind none" in msrc)
check("re-verification refreshes supplier_kind + regulated on a known profile", '"mandate", "supplier_kind", "regulated"' in msrc)
print("%d ok, %d failed" % (ok, fail)); sys.exit(1 if fail else 0)
