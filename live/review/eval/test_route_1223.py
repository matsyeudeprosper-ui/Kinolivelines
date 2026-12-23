"""12-23 owner: WHO DELIVERS before any outside step - himself, himself with the team, then outside (introduction,
referral, managed). No permitted door is never a reason to outsource. Synthetic data, temp stores, a fake model."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_match as M
M.STORE = os.path.join(tempfile.mkdtemp(), "never_live.json")   # never the live store
import kino_income as KI
KI.STORE = os.path.join(tempfile.mkdtemp(), "never_live_income.json")
KI.LOG = os.path.join(tempfile.mkdtemp(), "income.log"); KI.MAIL = os.path.join(tempfile.mkdtemp(), "mail.json")
KI.COSTS_FILE = os.path.join(tempfile.mkdtemp(), "costs.jsonl")
import kino_demand as KD
KD.STORE = os.path.join(tempfile.mkdtemp(), "demand.json"); KD.LOG = os.path.join(tempfile.mkdtemp(), "demand.log")

ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)

tmp = tempfile.mkdtemp()
S = os.path.join(tmp, "m.json")
M.LOG = os.path.join(tmp, "m.log")
M.CALLS_LOG = os.path.join(tmp, "calls.log")
now = 1_800_000_000.0
U1, U2, U3, U4 = ("https://bsky.test/site-update", "https://bsky.test/plumber", "https://bsky.test/wp-setup",
                  "https://bsky.test/no-door")
def lead(text, door=True):
    return {"where": "bluesky", "who": "@a.test", "text": text, "posted": now - 3600, "found": now - 3500, "fresh": "hot",
            "lang": "en", "klass": "rejected", "asks": True, "intent": "hire", "can_pay": "likely", "buyer": "business",
            "ctx": {"contact_ok": door, "still_open": True, "genuine_buyer": True}}
leads = {U1: lead("Need my catering website menu updated, budget 100 GBP"), U2: lead("Leaking pipe in my kitchen, need a plumber today"),
         U3: lead("Looking for someone to set up a simple WordPress site"), U4: lead("Update my site text please", door=False)}
sup = {"wp-one": {"status": "verified", "name": "wp-one", "services": "web design", "coverage": "remote",
                  "contact": {"channel": "email", "detail": "a@sup.test"}, "approach": {"ok": True},
                  "verified_at": now - 86400, "first": now - 9 * 86400}}
M.intake(now, leads=leads, suppliers=sup, path=S)
M._mut(lambda d: [p.update(state="open", privacy="ok", read={"service": "website"}) for p in d["profiles"].values()], S)
d1, d2, d3, d4 = (M.pid(u) for u in (U1, U2, U3, U4))
sid = M.pid("supplier:wp-one")

# his earlier own judgement of U1: genuine, his work, can do - but no channel (the catering case)
opps = {M._opp_id(U1): {"status": "lead_skip", "extra": {"klass": "confirmed_hot", "service": "site_modify"},
                        "lj": {"genuine": True, "fit": "contract", "can_do": True, "ai_ok": "yes", "owner_needed": "",
                               "why": "simple site edit"}},
        M._opp_id(U3): {"status": "lead_act", "extra": {"klass": "match_customer", "match": "x"}, "why": "intro queued",
                        "was": {"status": "lead_owner", "why": "an account in a human's name"}}}

# outside_ok: undecided demand is NOT outside; supply always ok
P = M.load(S)["profiles"]
check("an undecided request never goes outside", M.outside_ok(P[d1]) is False)
check("a provider profile is never blocked by the route gate", M.outside_ok(P[sid]) is True)

# no model on a test store without a fake ask
r0 = M.route_round(now, path=S, opps=opps)
check("his own earlier judgement decides with no model call (catering -> self)", r0.get(d1, {}).get("route") == "self"
      and r0[d1]["by"] == "fact")
check("no door did not stop it being his job", r0[d1]["model"] == "own_work")
check("a test store with no fake model makes no call for the rest", set(r0) == {d1})

seen = []
def ask(sys_, user):
    seen.append((sys_, user))
    out = []
    for n, line in enumerate(user.split("\n\n"), 1):
        if "plumber" in line:
            out.append({"n": n, "route": "external", "model": "matchmaking", "better_outside": "hands on the spot",
                        "why": "needs a plumber at the house"})
        else:
            out.append({"n": n, "route": "self", "model": "own_work", "service": "[site_create]", "price": "60 GBP",
                        "why": "a site he builds himself"})
    return {"items": out}
r1 = M.route_round(now + 1, ask=ask, path=S, opps=opps, know="YOUR SERVICES: site_create")
check("the model was asked about the 3 undecided requests in one call", len(seen) == 1 and seen[0][1].count("\n\n") == 2)
check("prompt says contact is not part of the decision", "Contact is NOT part of this decision" in seen[0][0])
check("prompt gives his earlier queued-introduction history", "queued as an introduction" in seen[0][1])
check("plumber -> external / matchmaking", r1[d2]["route"] == "external" and r1[d2]["model"] == "matchmaking")
check("WordPress setup -> self, service key cleaned", r1[d3]["route"] == "self" and r1[d3]["service"] == "site_create")
check("decided requests are not asked again", M.route_round(now + 2, ask=ask, path=S, opps=opps, know="x") == {} and len(seen) == 1)
P = M.load(S)["profiles"]
check("plumber may go outside, his own jobs may not", M.outside_ok(P[d2]) and not M.outside_ok(P[d1]) and not M.outside_ok(P[d3]))

# a model saying external/own_work is corrected to an earning model; self/team always own_work
def ask2(s, u): return {"items": [{"n": 1, "route": "team", "model": "referral", "why": "x"}]}
M._mut(lambda d: d["profiles"][d4].update(fp="changed"), S)
r2 = M.route_round(now + 3, ask=ask2, path=S, opps=opps, know="x")
check("team route always earns as own work", r2[d4]["route"] == "team" and r2[d4]["model"] == "own_work")

# match_round never matches his own jobs
P = M.load(S)["profiles"]
opn = [p for p in P.values() if p.get("state") == "open" and p.get("privacy") == "ok" and M.outside_ok(p)]
check("only the plumber request and the provider are open to matching", {p["id"] for p in opn} == {d2, sid})

# own_round: queued intro for U3 becomes his own offer; unsent matches of his jobs cancelled (marked own)
M._mut(lambda d: d["matches"].update({"m1": {"id": "m1", "demand": d3, "supply": sid, "found": now},
                                       "m2": {"id": "m2", "demand": d1, "supply": sid, "found": now, "sent": now - 10}}), S)
got, stopped, posts = [], [], []
def to_income(q, v, t):
    got.append((q, v)); return M._opp_id(q["url"]), "lead_act", 5.0
M._mut(lambda d: d["profiles"][d3].update(asked={"to": "dot", "msg": "kino-x1", "key": "k1"}), S)
done = M.own_round(now + 10, path=S, leads=leads, opps=opps, to_income=to_income, post=lambda *a: posts.append(a),
                   cancel=lambda s: stopped.extend(s))
Mx = M.load(S)["matches"]
check("an unsent match for his own job is cancelled and marked own", (Mx["m1"].get("cancelled") or {}).get("own") is True)
check("a conversation already started is never cancelled", not Mx["m2"].get("cancelled"))
check("the queued introduction is stopped", any(o == M._opp_id(U3) for o, _ in stopped))
own = [v for q, v in got if q["url"] == U3]
check("...and replaced by his own offer (replace flag, own klass)", own and own[0]["_replace_match"] and own[0]["_klass"] == "own_self")
check("his own offer carries no introduction", "No introduction to anyone else" in own[0]["why"])
check("the teammate provider search is withdrawn", len(posts) == 1 and posts[0][1] == "kino-x1")
check("withdrawal is recorded (not repeated)", M.load(S)["profiles"][d3]["asked"].get("withdrawn"))
P = M.load(S)["profiles"]
check("the no-door own job waits for a door and is not outsourced", "waiting" in P[d4]["route"]["state"] and
      not any(q["url"] == U4 for q, v in got))
check("plumber (external) untouched by own_round", "state" not in P[d2]["route"])
check("own_round does not redo handled requests", M.own_round(now + 20, path=S, leads=leads, opps=opps, to_income=to_income,
      post=lambda *a: posts.append(a), cancel=lambda s: None) == [] and len(posts) == 1)

# a provider written about the job, or an unanswered public comment to the customer, never blocks his own offer
U5, U6 = "https://bsky.test/commented", "https://bsky.test/replied"
leads2 = dict(leads); leads2[U5] = lead("Need a landing page built"); leads2[U6] = lead("Need my shop page fixed")
M.intake(now + 40, leads=leads2, suppliers=sup, path=S)
d5, d6 = M.pid(U5), M.pid(U6)
def setup(d):
    for k in (d5, d6):
        d["profiles"][k].update(state="open", privacy="ok", read={"service": "website"},
                                route={"route": "self", "model": "own_work", "why": "he builds it", "fp": d["profiles"][k].get("fp")})
    d["matches"].update({
        "p5": {"id": "p5", "demand": d5, "supply": sid, "to": "provider", "agenda": "prov", "sent": now, "pursued": now},
        "c5": {"id": "c5", "demand": d5, "supply": sid, "to": "customer", "agenda": M._opp_id(U5), "sent": now, "pursued": now},
        "c6": {"id": "c6", "demand": d6, "supply": sid, "to": "customer", "agenda": M._opp_id(U6), "sent": now, "pursued": now,
               "replied": now + 5}})
M._mut(setup, S)
opps2 = dict(opps); opps2["prov"] = {"status": "applied", "extra": {"klass": "match_customer"}}
opps2[M._opp_id(U5)] = {"status": "lead_act", "extra": {"klass": "match_customer"}}
opps2[M._opp_id(U6)] = {"status": "lead_act", "extra": {"klass": "match_customer"}}
got.clear(); stopped.clear()
M.own_round(now + 50, path=S, leads=leads2, opps=opps2, to_income=to_income, post=lambda *a: None, cancel=lambda s: stopped.extend(s))
mine = {q["url"]: v for q, v in got}
check("a provider letter + an unanswered public comment -> his own offer still made", U5 in mine)
check("...and he is told about his earlier comment: once more at most, honestly", "at most once more" in mine.get(U5, {}).get("why", ""))
check("a customer who REPLIED is not sent a second, different offer", U6 not in mine and
      "already in a conversation" in M.load(S)["profiles"][d6]["route"]["state"])
Mx = M.load(S)["matches"]
check("sent matches are kept (not cancelled) but marked: he does it himself", not Mx["p5"].get("cancelled") and Mx["p5"].get("own_after"))

# --- owner 12-23 clarification: a customer found FOR a provider (or a Facebook member) is theirs, never Kino's
U7 = "https://bsky.test/found-for-provider"
leads3 = dict(leads2); leads3[U7] = dict(lead("Need a website redesign"), for_provider="supplier:wp-one")
M.intake(now + 60, leads=leads3, suppliers=sup, path=S)
d7 = M.pid(U7)
M._mut(lambda d: d["profiles"][d7].update(state="open", privacy="ok", read={"service": "website"}), S)
check("intake: the provider's mandate travels with the request", (M.load(S)["profiles"][d7].get("mandate") or {}).get("provider") == sid)
opps3 = dict(opps2); opps3[M._opp_id(U7)] = {"status": "lead_skip", "extra": {"klass": "confirmed_hot"},
    "lj": {"genuine": True, "fit": "contract", "can_do": True, "ai_ok": "yes", "owner_needed": ""}}
r7 = M.route_round(now + 61, path=S, opps=opps3)
check("a mandated request goes to its provider even when Kino could do it himself", r7[d7]["route"] == "external"
      and r7[d7]["model"] == "mandate" and r7[d7]["by"] == "mandate")
got.clear()
M.own_round(now + 62, path=S, leads=leads3, opps=opps3, to_income=to_income, post=lambda *a: None, cancel=lambda s: None)
check("own_round never turns a mandated request into his own offer", not any(q["url"] == U7 for q, v in got))
# offer gate: only the mandating provider
sid2 = M.pid("supplier:wp-two")
sup2 = dict(sup); sup2["wp-two"] = dict(sup["wp-one"], name="wp-two")
M.intake(now + 63, leads=leads3, suppliers=sup2, path=S)
M._mut(lambda d: (d["profiles"][sid2].update(state="open", privacy="ok", read={"service": "web"}),
                  d["profiles"][sid].update(state="open", privacy="ok", read={"service": "web"}),
                  d["matches"].update({"x2": {"id": "x2", "demand": d7, "supply": sid2, "fit": "good", "approach": "customer", "found": now},
                                       "x1": {"id": "x1", "demand": d7, "supply": sid, "fit": "good", "approach": "customer", "found": now - 1}})), S)
offers = []
M.offer_round(now + 64, S, leads=leads3, to_income=lambda q, v, t: (offers.append(q) or (M._opp_id(q["url"]), "lead_act", 1.0)),
              suppliers=sup2, opps={})
Mx = M.load(S)["matches"]
check("another provider is never offered the mandated customer", not Mx["x2"].get("offered"))
# demand: a lead found for a provider never becomes Kino's own sale
import kino_demand as KD2
src = open(KD2.__file__, encoding="utf-8").read()
check("kino_demand keeps for_provider and blocks his own sale for it", 'recs[p["url"]]["for_provider"]' in src and 'rec["mandate_for"]' in src)
# Facebook: a member's thread carries the member mandate, Kino's own (house) thread does not
import hashlib
_mc = "k" + hashlib.sha1(b"kino_fb:member-z").hexdigest()[:6]     # 12-23 owner: a mandate only after the member's yes
fbd = {"orders": [], "clients": {"member-z": {"consent": "yes"}},
       "threads": {("fb-%s-post-1" % _mc): {"lead": "needs braids at home", "post": "x", "t": now - 60},
                   ("fb-%s-post-2" % M._FB_HOUSE): {"lead": "needs a website", "post": "y", "t": now - 60}}}
it = {x["url"]: x for x in M._fb_items(now, fbd)}
check("FB: a member's search result is their mandate", (it["fb:fb-%s-post-1" % _mc].get("mandate") or {}).get("member") == _mc)
check("FB: Kino's own Facebook search is his to judge (no mandate)", "mandate" not in it["fb:fb-%s-post-2" % M._FB_HOUSE])
import hashlib
check("FB house id equals kino_fb's own id for Kinoverse", M._FB_HOUSE == "k" + hashlib.sha1(b"kino_fb:kinoverse").hexdigest()[:6])
# provider acquisition untouched: supply profiles are never blocked by the route gate
check("providers (same services as Kino included) stay open to matching", M.outside_ok({"side": "supply"}))
# capacity + partners reach his judgement
seen.clear()
M._mut(lambda d: d["profiles"][d5].update(fp="new words"), S)
M._mut(lambda d: d["matches"].update({"q5": {"id": "q5", "demand": d5, "supply": sid, "fit": "good", "found": now}}), S)
M.route_round(now + 70, ask=ask, path=S, opps=opps3, know="K")
check("his judgement sees his workload and the partners already found", seen and "YOUR CURRENT WORKLOAD" in seen[0][0]
      and "partner providers already found for it: 1" in seen[0][1])
check("prompt: finding customers for providers is a business as valuable as his own", "second business" in M.ROUTE_SYS)

# send_block skips matches cancelled as own
import json
oid = M._opp_id(U3)
json.dump({"opps": {oid: {"id": oid, "status": "lead_act", "why": "intro", "first": now - 99, "extra": {"klass": "match_customer",
           "match": "m1"}}}}, open(KI.STORE, "w"))
q = {"src": "own", "where": "bluesky", "text": "set up a WordPress site", "who": "@a.test", "posted": now - 3600, "url": U3,
     "title": "Own work", "channel": "bluesky", "contact": "@a.test", "fresh": "hot", "lang": "en"}
vv = {"level": "pay", "buyer": "person", "service": "site_create", "budget_stated": 0, "budget_currency": "", "intent": "hire",
      "can_pay": "unknown", "owner_needed": "", "minutes": None, "why": "own", "_klass": "own_self", "_replace_match": True,
      "genuine": True, "fit": "contract", "can_do": True, "ai_ok": "yes"}
try:
    r = KD._to_income(q, vv, now + 30)
    o = json.load(open(KI.STORE))["opps"][oid]
    check("demand: the queued introduction item becomes his own item", str(o["extra"].get("klass", "")).startswith("own_")
          and "match" not in o["extra"] and o.get("was", {}).get("status") == "lead_act")
except Exception as e:
    check("demand: replace branch ran (%s)" % str(e)[:120], False)

# kino_income: state_why separates "cannot do" from "no door"
v = {"genuine": True, "fit": "contract", "can_do": True, "ai_ok": "yes", "owner_needed": ""}
st, _ = KI._lead_state({"extra": {}}, v)
check("income: he can do it, no door -> lead_skip WITH the reason 'no permitted door'", st == "lead_skip" and "door" in v["state_why"])
v2 = {"genuine": True, "fit": "contract", "can_do": False}
KI._lead_state({"extra": {}}, v2)
check("income: not his work is said as such", v2["state_why"] == "not his work")

# kino_catalogue teaches the order
import kino_catalogue as C
b = C.block("en")
check("catalogue text gives the delivery order before matchmaking", b.index("WHO DELIVERS") < b.index(C.MATCH_SENSE[:40]))
check("catalogue says no door is never a reason to hand it on", "never a reason to hand the job to someone else" in b)

print("\n%d ok, %d failed" % (ok, fail))
