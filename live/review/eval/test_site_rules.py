"""test_site_rules.py - kino_site_rules offline: temp store, no network, no contact.
    python review/eval/test_site_rules.py
"""
import os, sys, tempfile, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
tmp = tempfile.mkdtemp()
try:
    import kino_state as KS
    KS.LOCK_DIR = tmp
except Exception:
    pass
import kino_site_rules as R

R.STORE = os.path.join(tmp, "site_rules.json")
R.AUDIT = os.path.join(tmp, "site_rules_audit.jsonl")
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok += bool(cond)
    fail += not cond
    print(("OK " if cond else "FAIL ") + name)


# defaults on an unknown domain
check("default read_public allowed", R.may("unknown.example", "read_public") == "")
check("default search allowed for operator", R.may("unknown.example", "search", "operator") == "")
r = R.may("unknown.example", "message")
check("default message refused", r.startswith("no operating procedure recorded for unknown.example"))
check("default purchase refused for client too", R.may("unknown.example", "purchase", "client") != "")
check("unknown act refused", R.may("unknown.example", "teleport") != "")

# normalisation
check("norm scheme/www/port/path", R.norm("HTTPS://www.Market.Example:8443/items?q=1#x") == "market.example")
check("norm credentials stripped", R.norm("http://u:p@shop.example/x") == "shop.example")
acts = {"message": {"kino": "no", "operator": "yes", "client": "yes"},
        "purchase": {"kino": "no", "operator": "yes", "client": "yes"},
        "post": {"kino": "ask", "operator": "ask", "client": "yes"},
        "automate": {"kino": "yes", "operator": "yes", "client": "yes"},
        "bogus_act": {"kino": "yes"}}
rule = R.set_rule("https://www.Market.example/terms", acts, source="https://market.example/terms", by="kino",
                  account_holder_must=("purchase",), provider_approval=("post",), notes="seller messages via site inbox")
check("rule stored under normalised domain", R.get("market.example") is not None and R.get("MARKET.EXAMPLE:80/x") is not None)
check("unknown act dropped from rule", "bogus_act" not in rule["acts"])
check("operator may message", R.may("market.example", "message", "operator") == "")
check("kino may not message", "does not permit" in R.may("market.example", "message", "kino"))
check("act not covered refused", R.may("market.example", "book", "operator") != "")
check("public read still allowed with rule", R.may("market.example", "read_public", "kino") == "")

# NEVER acts, even when a rule says yes (try to smuggle one in)
R.set_rule("market.example", dict(acts, captcha={"kino": "yes", "operator": "yes", "client": "yes"}),
           source="https://market.example/terms", account_holder_must=("purchase",))
check("NEVER act not storable", "captcha" not in R.get("market.example")["acts"])
check("NEVER all codes refused for every actor",
      all(R.may("market.example", n, a).startswith("never allowed") for n in R.NEVER for a in R.ACTORS))
check("NEVER refused on unknown domain", R.may("x.example", "fake_review", "client").startswith("never allowed"))

# account holder only
check("purchase refused to operator (holder only)", R.may("market.example", "purchase", "operator").startswith("only the account holder"))
check("purchase refused to kino", R.may("market.example", "purchase", "kino") != "")
check("purchase allowed to client", R.may("market.example", "purchase", "client") == "")

# ask -> needs approval
R.set_rule("market.example", acts, source="https://market.example/terms", account_holder_must=("purchase",),
           provider_approval=("post",))
check("ask -> needs approval", R.may("market.example", "post", "operator").startswith("needs approval:"))
check("ask names the domain", "market.example" in R.may("market.example", "post", "kino"))

# verification
check("kino status read", R.get("market.example")["status"] == "read")
R.set_rule("other.example", acts, source="https://other.example/tos", by="kino", status="verified")
check("kino cannot self-verify (downgraded)", R.get("other.example")["status"] == "read")
check("mark_verified by kino refused", R.mark_verified("other.example", "kino") != "" and R.get("other.example")["status"] == "read")
check("mark_verified by owner works", R.mark_verified("other.example", "owner") == "" and R.get("other.example")["status"] == "verified")
R.set_rule("third.example", acts, source="https://third.example/tos", by="owner", status="verified")
check("owner set_rule verified kept", R.get("third.example")["status"] == "verified")
check("mark_verified by use works", R.mark_verified("market.example", "use") == "" and R.get("market.example")["status"] == "verified")
check("mark_verified unknown domain refused", R.mark_verified("nope.example", "owner") != "")
check("source required", "error" in R.set_rule("s.example", acts, source=""))

# procedure / block
p = R.procedure("market.example")
check("procedure names actors and acts", all(x in p for x in ("kino:", "operator:", "client:", "message", "NEVER")))
check("procedure shows approval + holder-only", "with platform approval: post" in p and "account holder only: purchase" in p)
check("procedure short", len(p) < 900 and p.count("\n") < 10)
check("procedure unknown domain", "no procedure recorded" in R.procedure("zz.example"))
for i in range(40):
    R.set_rule("site%02d.example" % i, acts, source="https://site%02d.example/tos" % i)
b = R.block()
check("block <= 600 chars with many rules", len(b) <= 600)
check("block keeps NEVER line", R.NEVER_LINE in b)
b2 = R.block(["market.example", "zz.example"])
check("block lists given domains", "market.example[v]" in b2 and "zz.example: public read/search only" in b2)
check("block holder-only shown", "holder-only purchase" in b2)

# audit + store files
check("audit written", os.path.exists(R.AUDIT) and any(json.loads(l)["ev"] == "never" for l in open(R.AUDIT, encoding="utf-8")))
check("store in temp dir", os.path.exists(R.STORE) and not os.path.exists(R.STORE + ".tmp"))

print("%d/%d OK" % (ok, ok + fail))
sys.exit(1 if fail else 0)
