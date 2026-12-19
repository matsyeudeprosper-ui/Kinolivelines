"""synthetic tests: kino_network (user network: consent cards, look-out, double opt-in introductions, Git counts).
Temp stores only, fake model / intents / board / leads / registry - no network, no live store, no live lock."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots"))
import kino_network as KN, kino_brokerage as KB
P = F = 0


def check(name, cond):
    global P, F
    P, F = P + bool(cond), F + (not cond)
    print(("PASS " if cond else "FAIL ") + name)


d = tempfile.mkdtemp()
NP, DP = os.path.join(d, "net.json"), os.path.join(d, "deals.json")
KN.LOG, KB.LOG = os.path.join(d, "n.log"), os.path.join(d, "b.log")
KB.STORE = DP
KN.PERSON = lambda uid: {"u-ana": "ana", "u-ben": "ben", "u-cy": "cy"}.get(uid, uid)
T = 1_800_000_000.0
KN.CLOCK = lambda: T

# ---------------------------------------------------------------- membership: nothing before their own tap
check("join needs offers or needs", KN.propose_join("u-ana", "", "", "x", path=NP).get("err"))
q = KN.propose_join("u-ana", "bakery: cakes for events", "a cheaper flour supplier", "a bakery in Lyon doing event cakes",
                    "ana@example.test", path=NP)
check("join card is for her", q.get("for") == "ana" and q["key"].startswith("net"))
check("card says contact only after a mutual yes", "only after an introduction you both accept" in q["en"])
check("not a member before the tap", KN.member("ana", NP) is None)
check("someone else cannot tap her card", KN.confirm(q["key"], "u-ben", path=NP).get("err") == "not yours")
check("her tap makes her a member", KN.confirm(q["key"], "u-ana", path=NP).get("kind") == "join" and KN.member("ana", NP))
q = KN.propose_join("u-ben", "event planning", "caterers and bakers for weddings", "an event planner, weddings in Lyon",
                    "ben@example.test", path=NP)
KN.confirm(q["key"], "u-ben", path=NP)
q = KN.propose_join("u-cy", "web design", "", "", path=NP)
check("declined card: no membership", KN.decline(q["key"], "u-cy", path=NP).get("ok") and KN.member("cy", NP) is None)

# ---------------------------------------------------------------- the look-out
board = {"u-ana": {"items": [{"status": "doing", "area": "business", "need": "find more event clients"},
                             {"status": "doing", "area": "health", "need": "sleep better"}]},
         "u-cy": {"items": [{"status": "noticed", "area": "work", "need": "wants freelance web clients"}]},
         "u-dee": {"items": [{"status": "done", "area": "business", "need": "old thing"}]}}
N = KN.needs_of(board, {})
check("needs come from open business/work items only", N == {"ana": ["find more event clients"], "cy": ["wants freelance web clients"]})
leads = {"https://x.example/p1": {"klass": "confirmed_hot", "found": str(T - 3600), "where": "reddit", "text": "need a website redo",
                                  "contact": "secret@x.example"},
         "https://x.example/p2": {"klass": None, "found": str(T), "text": "noise"},
         "https://x.example/p3": {"klass": "uncertain", "found": str(T - 90 * 86400), "text": "too old"}}
reg = {"flourco": {"status": "verified", "name": "FlourCo", "services": ["flour wholesale"], "coverage": ["France"],
                   "price_for_buyer": "15% below retail", "terms": [{"type": "referral", "detail": "5% of first order", "verified": True}]},
       "nope": {"status": "candidate", "name": "Unchecked"}}
FD = KN.finds(leads, reg, T)
check("finds: judged commercial leads in window only", set(k for k in FD if k.startswith("lead:")) == {"lead:https://x.example/p1"})
check("finds: lead contact never shown", "secret@" not in json.dumps(FD))
check("finds: verified supplier only, no commission terms (blind)", "sup:flourco" in FD and "sup:nope" not in FD and "referral" not in FD["sup:flourco"])

seen, added = [], []


def fresh():          # direct look-outs below re-use one pool: forget what was already looked at
    KN._mut(lambda dd: dd["seen_src"].clear(), NP)



def ask_ana(s, u):
    seen.append(u)
    return {"found": True, "kind": "supplier", "source": "sup:flourco", "benefit": "cheaper flour for her cakes",
            "say": "FlourCo sells flour 15% below retail - could cut her costs", "kino_earns": "", "confidence": 0.8}


def add(person, text, why):
    added.append((person, text, why))
    return "i1"


o = fresh() or KN.scan_one("ana", ["find more event clients"], FD, KN.load(NP)["members"], ask_ana, T, NP, add, reg)
check("supplier opportunity recorded", o and o["kind"] == "supplier")
check("commission read from checked terms, not the model", o["earns"].startswith("referral: 5%"))
check("the intention tells him to say he would earn", "say openly that you would earn" in added[-1][1])
check("her own profile in her look-out", "THEIR NETWORK PROFILE" in seen[-1])
check("another member shown only by visible text, never contact", "an event planner" in seen[-1] and "ben@example.test" not in seen[-1])

o2 = fresh() or KN.scan_one("cy", ["wants freelance web clients"], FD, KN.load(NP)["members"],
                 lambda s, u: seen.append(u) or {"found": True, "kind": "customer", "source": "lead:https://x.example/p1",
                                                 "benefit": "a request for exactly what he does", "say": "someone on reddit needs a website redo",
                                                 "confidence": 0.9}, T, NP, add, reg)
check("non-member: no member profiles in his look-out", "NETWORK MEMBER" not in seen[-1])
check("customer lead found for a non-member", o2 and o2["kind"] == "customer" and not o2["counter"])
check("invented source refused", fresh() or KN.scan_one("cy", ["x"], FD, {}, lambda s, u: {"found": True, "kind": "customer", "source": "lead:made-up",
                                                                                  "say": "a long enough thought here", "confidence": 1}, T, NP, add) is None)
check("low confidence refused", fresh() or KN.scan_one("cy", ["x"], FD, {}, lambda s, u: {"found": True, "kind": "customer",
                                                                                 "source": "lead:https://x.example/p1",
                                                                                 "say": "a long enough thought here", "confidence": 0.3}, T, NP, add) is None)
check("already in mind: not recorded", fresh() or KN.scan_one("cy", ["x"], FD, {}, lambda s, u: {"found": True, "kind": "customer",
                                                                                        "source": "lead:https://x.example/p1",
                                                                                        "say": "a long enough thought here", "confidence": 0.9},
                                                   T, NP, lambda *a: None) is None)

# member <-> member: introduction
o3 = fresh() or KN.scan_one("ana", ["find more event clients"], FD, KN.load(NP)["members"],
                 lambda s, u: {"found": True, "kind": "partner", "source": "member:ben", "benefit": "planner needs bakers",
                               "say": "a wedding planner in the network looks for bakers", "confidence": 0.85}, T, NP, add, reg)
check("member opportunity carries the intro hint", o3 and o3["counter"] == "ben" and "#reseau presenter %s" % o3["id"] in added[-1][1])
check("intro refused for a supplier opportunity", KN.propose_intro("u-ana", o["id"], path=NP).get("err"))
check("intro refused for someone else's opportunity", KN.propose_intro("u-ben", o3["id"], path=NP).get("err"))
qa = KN.propose_intro("u-ana", o3["id"], comp="20 EUR from each of you", path=NP)
check("A's card shows B's visible text and the fee", qa.get("for") == "ana" and "an event planner" in qa["en"] and "20 EUR" in qa["en"])
check("asking twice refused", KN.propose_intro("u-ana", o3["id"], path=NP).get("err") == "already asked")
ra = KN.confirm(qa["key"], "u-ana", path=NP)
cb = ra.get("deliver", {}).get("card") or {}
check("after A's yes, a card goes to B only", ra.get("kind") == "intro_a" and ra["deliver"]["to"] == "ben" and cb.get("for") == "ben")
check("B's card shows only A's visible text, no contact, and the fee", "a bakery in Lyon" in cb["en"] and "ana@example" not in cb["en"]
      and "20 EUR" in cb["en"])
rb = KN.confirm(cb["key"], "u-ben", path=NP)
check("after both yes: contacts exchanged", rb.get("kind") == "intro_b" and rb["done"]["a"] == ("ana", "ben@example.test", rb["done"]["a"][2])
      and rb["done"]["b"][1] == "ana@example.test")
check("agreed fee booked as a deal with disclosure", rb.get("deal") and "disclosed" in KB.load(DP)["deals"][rb["deal"]]["steps"])
check("the deal never names a member", "ana" not in json.dumps(KB.published(DP)) if hasattr(KB, "published") else True)

# B declines a second intro: A learns nothing
o4 = fresh() or KN.scan_one("ana", ["x"], FD, KN.load(NP)["members"],
                 lambda s, u: {"found": True, "kind": "partner", "source": "member:ben", "benefit": "b", "say": "another idea about ben",
                               "confidence": 0.9}, T, NP, add)
qa = KN.propose_intro("u-ana", o4["id"], path=NP)
cb = KN.confirm(qa["key"], "u-ana", path=NP)["deliver"]["card"]
check("fee-less intro says Kino earns nothing", "earns nothing" in cb["en"])
KN.decline(cb["key"], "u-ben", path=NP)
check("declined intro: status declined, no contact out", any(x["status"] == "declined" for x in KN.load(NP)["intros"].values()))

# ---------------------------------------------------------------- answers, quiet period, leaving
KN.answer("u-cy", o2["id"], False, path=NP)
check("one no: still looked out for", "cy" not in KN.load(NP)["quiet"])
o5 = fresh() or KN.scan_one("cy", ["x"], FD, {}, lambda s, u: {"found": True, "kind": "customer", "source": "lead:https://x.example/p1",
                                                     "say": "maybe this one again, different", "confidence": 0.9}, T, NP, add)
KN.answer("u-cy", o5["id"], False, path=NP)
check("two no in a row: quiet for weeks", KN.load(NP)["quiet"].get("cy", 0) > T + 20 * 86400)
calls = []
KN.round_(lambda s, u: calls.append(1) or {"found": False}, T, NP, board, leads, reg, {}, add, force=True)
check("round skips the quiet person and the recently scanned", len(calls) == 1)
calls.clear()
KN.round_(lambda s, u: calls.append(1) or {"found": False}, T + 3600, NP, board, leads, reg, {}, add)
check("round waits between rounds", not calls)
calls.clear()
KN.round_(lambda s, u: calls.append(1) or {"found": False}, T + 4 * 3600, NP, board, leads, reg, {}, add)
check("each person at most every 72 h", not calls)
calls.clear()
KN.round_(lambda s, u: calls.append(u) or {"found": False}, T + 73 * 3600, NP, board, leads, reg, {}, add)
check("after 72 h: due again (if something is new), never the quiet one", len(calls) >= 1 and not any("freelance web" in u for u in calls))
calls.clear()
KN.round_(lambda s, u: calls.append(u) or {"found": False}, T + 150 * 3600, NP, board, leads, reg, {}, add)
check("nothing new found since the last look: no model call", not calls)
leads["https://x.example/p9"] = {"klass": "confirmed_hot", "found": str(T + 149 * 3600), "text": "new request: wedding cakes"}
KN.round_(lambda s, u: calls.append(u) or {"found": False}, T + 300 * 3600, NP, board, leads, reg, {}, add)
check("a new find: they are looked at again", len(calls) >= 1 and "wedding cakes" in calls[0])
qx = KN.propose_join("u-ben", "more events", "more bakers", "planner", path=NP)
KN.leave("u-ben", path=NP)
check("leaving: immediate, pending cards gone", KN.member("ben", NP) is None and qx["key"] not in KN.load(NP)["pending"])
check("intro to someone who left refused", KN.propose_intro("u-ana", o3["id"], path=NP).get("err"))

# ---------------------------------------------------------------- Git: counts only
pub = KN.public(NP)
s = json.dumps(pub)
check("public: no person, no contact", not any(x in s for x in ("ana@", "ben@", "\"ana\"", "\"ben\"", "u-ana")))
check("public: counts", pub["members"] == 1 and pub["introductions"]["done"] == 1 and pub["opportunities"]["not_for_them"] == 2)
repo = os.path.join(d, "repo")
check("publish writes once", KN.publish(repo, T, NP) == [KN.PUBLISH] and KN.publish(repo, T, NP) == [])
check("mine: only her own", "member since" in KN.mine("u-ana", NP) and "ben@" not in KN.mine("u-ana", NP))
print("\n%d/%d PASS" % (P, P + F))
sys.exit(1 if F else 0)
