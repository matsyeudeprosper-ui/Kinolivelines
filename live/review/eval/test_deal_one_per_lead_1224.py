"""12-24: one open deal per lead even when a second open names no supplier (synthetic stores only)."""
import os, sys, tempfile, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "robots"))
import kino_brokerage as B
T = tempfile.mkdtemp(); BP = os.path.join(T, "deals.json"); SP = os.path.join(T, "sup.json")
json.dump({"suppliers": {"prov.test": {"status": "verified", "regulated": {"profession": "", "referral_fee": "unknown"}}}},
          open(SP, "w"))
ok = bad = 0
def check(n, c):
    global ok, bad
    ok, bad = ok + bool(c), bad + (not c); print(("ok   " if c else "FAIL ") + n)
a, _ = B.open_deal("lead1", "matchmaking", "referral_commission", supplier="prov.test", path=BP, path_sup=SP)
b, w = B.open_deal("lead1", "matchmaking", "coordination_fee", supplier="", path=BP, path_sup=SP)
check("no-supplier open on the same lead -> the existing deal", b == a and w == "already open")
c, _ = B.open_deal("lead2", "matchmaking", "coordination_fee", supplier="", path=BP, path_sup=SP)
d, w = B.open_deal("lead2", "matchmaking", "referral_commission", supplier="prov.test", path=BP, path_sup=SP)
check("named supplier after an unnamed deal on the same lead -> the existing deal", d == c and w == "already open")
json.dump({"suppliers": {"prov.test": {"status": "verified", "regulated": {"profession": "", "referral_fee": "unknown"}},
                         "other.test": {"status": "verified", "regulated": {"profession": "", "referral_fee": "unknown"}}}},
          open(SP, "w"))
e, w = B.open_deal("lead1", "matchmaking", "referral_commission", supplier="other.test", path=BP, path_sup=SP)
check("a different named supplier on the same lead still gets its own deal", e and e != a and w == "")
check("three deals in the book", len(B.load(BP)["deals"]) == 3)
print("%d ok, %d failed" % (ok, bad))
