"""12-25 20:18 (ChatGPT): regression for ff251986 - a request for PHYSICAL work Kino cannot do himself (a hairdresser, a
plumber who must come) is still a request to hire. The reader prompt carries the rule; a verdict intent hire + asks true +
eligible False (or no catalogue service) is classed as work for a provider, and the matchmaker takes it as DEMAND
(customer_seeking_supplier). And the opposite stays true: a post that asks nobody is never demand.
Synthetic posts, a fake brain, temp log. No model, no network, no live store."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_demand as KD   # noqa: E402
import kino_match as M     # noqa: E402

T = tempfile.mkdtemp(prefix="hireintent_")
KD.LOG = os.path.join(T, "never_live_demand.log")
M.STORE, M.LOG, M.CALLS_LOG = os.path.join(T, "m.json"), os.path.join(T, "m.log"), os.path.join(T, "c.log")
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)


# 1. the rule is in the prompt the reader really gets
seen = {}


def brain(system, user, model):
    seen["system"], seen["user"], seen["model"] = system, user, model
    return [
        # FR: braids at home for two girls - physical, he cannot do it, but it IS a hire
        {"i": 1, "asks": True, "intent": "hire", "can_pay": "likely", "buyer": "person", "service": "",
         "eligible": False, "owner_needed": False, "unresolved": True},
        # ES: plumber must come today - catalogue service guessed but a requirement he cannot meet
        {"i": 2, "asks": True, "intent": "hire", "can_pay": "yes", "buyer": "person", "service": "site_fix",
         "eligible": False, "owner_needed": False, "unresolved": True},
        # DE: a story about their own haircut - asks nobody
        {"i": 3, "asks": False, "intent": "none", "can_pay": "unknown", "buyer": "person", "service": "",
         "eligible": False, "unresolved": True},
        # PT: offers their own braiding
        {"i": 4, "asks": True, "intent": "sell", "buyer": "seller", "service": "", "eligible": False},
    ]


posts = [{"where": "facebook", "text": "Qui peut venir faire des tresses à domicile pour mes 2 filles dimanche ?"},
         {"where": "mastodon", "text": "Necesito un fontanero que venga hoy, se me ha roto una tubería"},
         {"where": "bluesky", "text": "Heute endlich beim Friseur gewesen, sehr zufrieden"},
         {"where": "facebook", "text": "Faço tranças em casa, Lisboa, marque já"}]
res = KD.qualify(posts, brain=brain)
s = seen.get("system") or ""
check("reader prompt: intent/asks describe THE AUTHOR, never Kino", "describe THE AUTHOR, never" in s)
check("reader prompt: a physical job he cannot do is still intent hire, asks true",
      "is asking to hire" in s and "(intent 'hire', asks true)" in s and "even though you cannot do it yourself" in s)
check("reader prompt: inability goes to service/eligible/owner_needed, never intent/asks",
      "said by service, eligible and owner_needed, never by intent or asks" in s)
check("qualify used the given brain with every post", seen.get("model") == "sonnet" and "POST 4" in seen.get("user", ""))
check("qualify returned 4 verdicts by index", sorted(res or {}) == [1, 2, 3, 4])

# 2. classify + opportunity + side_of: physical hire -> demand for a provider
want = {1: ("rejected", "nothing he sells fits", "customer_seeking_supplier", "demand"),
        2: ("rejected", "a stated requirement he cannot meet himself", "customer_seeking_supplier", "demand"),
        3: ("noncommercial", "not asking anyone", None, None),
        4: ("provider", "offers their own services", "supplier_seeking_customers", "supply")}
for i, (kl0, why0, opp0, side0) in want.items():
    v = res[i]
    kl, why = KD.classify(v, None, fresh="hot")
    rec = dict(v, klass=kl, klass_why=why)
    rec.pop("i", None)
    check("post %d: classify -> %s / %s" % (i, kl0, why0), (kl, why) == (kl0, why0))
    check("post %d: opportunity -> %s" % (i, opp0), KD.opportunity(rec) == opp0)
    check("post %d: matchmaker side -> %s" % (i, side0), M.side_of(rec) == side0)

# 3. the failure ff251986 fixed: the old reading (asks false because "Kino can't do it") stays not demand - so the
# prompt rule is what carries the fix, and a hire verdict with eligible False is never dropped as noncommercial
old = {"asks": False, "intent": "none", "can_pay": "likely", "buyer": "person", "service": "", "eligible": False}
kl, why = KD.classify(old, None)
check("old misreading (asks false) is what produced 'not asking anyone'", (kl, why) == ("noncommercial", "not asking anyone"))
check("hire + asks true + eligible False is never noncommercial",
      KD.classify(dict(res[1]), None)[0] != "noncommercial" and KD.classify(dict(res[2]), None)[0] != "noncommercial")
check("no live demand log written", not os.path.exists(os.path.join(os.path.dirname(KD.__file__), "never_live_demand.log")))

print("ALL OK %d" % ok if not fail else "%d FAILED" % fail)
