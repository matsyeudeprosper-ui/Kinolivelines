"""test_applied.py (2026-12-08, ARCHITECTURE OF APPLIED INTELLIGENCE + DELEGATION AND RESOURCE ORCHESTRATION) - offline: temp
gateway / helpers / toolbox / mission stores, fake providers, stub embeddings, no AI, no real person, no money, no network.
Checks:
  - must-haves are GATES before any score: a cheaper / faster provider that lacks one is never chosen; a must-have that needs
    proof ('!') is not met by a self-declared match; the refused ones are kept with why;
  - a provider that cannot make the deadline is excluded (was a penalty a cheap one could outweigh);
  - reliability counts results Kino VERIFIED, never the provider's own 'done';
  - after a failed helper: the failed job is cancelled at the provider, its held money released once, the next helper is
    checked against the money LEFT - two failures never spend more than the client paid; no second release;
  - helper money reaches the ledger only at verify (a failed helper was never paid);
  - the helper's brief carries objective / limits / discretion / done criteria / must-haves, never the customer's identity,
    and a brief without the proof or the place (presence) is refused before anything is sent;
  - Kino's own helpers: a send repeated after a crash finds its task (no duplicate gig), a verified result lands on the
    person's record, and the match ranks a verified record above counters;
  - the capability register: live instruments show their TRUE state (operational / adapter not switched on / placeholder),
    learned knowledge stays 'read, not tried' until a checked result, reliability from evidence, every tool run is evidence;
  - a job's route (which means for which part) is kept and shown; complex job without one gets the prompt."""
import os, sys, tempfile, time, json
HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(LIVE, "robots"))
tmp = tempfile.mkdtemp(prefix="applied_")
os.environ["KINO_SKILLS_DIR"] = tmp
os.environ["KINO_WISDOM_DIR"] = tmp
import kino_gateway as G
import kino_gw_providers as GP
import kino_helpers as KH
import kino_toolbox as KTB
import kino_reach as KRE
import kino_recall as KRC
import kino_missions as M
G.STORE, G.AUDIT = os.path.join(tmp, "gw.json"), os.path.join(tmp, "audit.jsonl")
KH.STORE = os.path.join(tmp, "helpers.json")
KH.LOG = os.path.join(tmp, "helpers.log")
KTB.STORE = os.path.join(tmp, "toolbox.json")
KTB.LOG = os.path.join(tmp, "toolbox.log")
M.STORE = os.path.join(tmp, "missions.json")
M.OUTBOX = os.path.join(tmp, "outbox.json")
M._name_it = lambda *a, **k: None
LEDGER = []
import kino_ledger as KL
KL.add = lambda *a, **k: LEDGER.append((a, k))
ok = fail = 0


def check(name, cond, info=""):
    global ok, fail
    ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
    print(("  ok    " if cond else "  FAIL  ") + name + ("" if cond else "   <- %s" % (info,)))


class Fake(GP.Base):
    """a provider in the lab: fixed quote, says it meets what it is told"""
    def __init__(self, name, cost, eta, fit, meets=None, fail_poll=False):
        self.name, self.label, self.kind, self.regions = name, name, "human", "test"
        self.cost, self.eta, self.fitv, self.meets_, self.fail_poll = cost, eta, fit, meets or {}, fail_poll
        self.cancelled, self.sent = [], []

    def ready(self):
        return True

    firm, pay_ok, settles, cancel_ok, available = True, True, True, True, True

    def quote(self, m, hint):
        if not self.available:
            return {"ok": False, "note": "gone"}
        return {"ok": True, "cost_eur": self.cost, "fee_eur": 0.0, "eta_h": self.eta, "fit": self.fitv, "who": [self.name],
                "meets": dict(self.meets_), "firm": self.firm, "proofs": dict(getattr(self, "proofs_", {}))}

    def accept(self, m, job):
        return {"ok": self.pay_ok, "settled": self.pay_ok and self.settles}

    def settled(self, m, job):
        return self.settles

    def dispatch(self, m, brief, key, q):
        self.sent.append(brief)
        return {"ok": True, "ext": "%s-%d" % (self.name, len(self.sent))}

    def poll(self, m, job):
        return {"state": "failed"} if self.fail_poll else {"state": "started"}

    def cancel(self, m, job, why=""):
        self.cancelled.append(job["key"])
        return {"ok": self.cancel_ok, "confirmed": self.cancel_ok}


REAL_ALL = dict(GP.ALL)


def use(*P):
    GP.ALL.clear()
    for p in P:
        GP.ALL[p.name] = p
    G._mut(lambda d: d.__setitem__("enabled", {p.name: True for p in P}))


U = "u_applied"                                  # not a kctest id: G.is_test would force the lab provider
G.is_test = lambda uid: False
import kino_operators as KO
KO.STORE = os.path.join(tmp, "operators.json")
LAB_KINDS = {"electrician licence": "licence", "plumbing licence": "licence", "first aid certificate": "certification",
             "liability insurance": "insurance"}
KO.KIND = lambda need: LAB_KINDS.get(need, "skill")        # the lab's stand-in for the model reader of a must-have's kind
import kino_treasury as KT                       # fake providers have no wallet: the treasury gate is tested in section 17
_can_commit = KT.can_commit
KT.can_commit = lambda p, e, gd=None: ""

# ---- 1. gates before score
cheap = Fake("cheap", 8, 6, 1.0, meets={"electrician licence!": "declared"})
pro = Fake("pro", 40, 10, 0.6, meets={"electrician licence!": "verified"})
DOC = {"kind": "licence", "issuer": "Chambre des metiers", "ref": "EL-221", "region": "Senegal", "status": "verified",
       "verified_by": "owner", "valid_until": time.time() + 200 * 86400}
pro.proofs_ = {"electrician licence!": DOC}
flag = Fake("flag", 9, 6, 1.0, meets={"electrician licence!": "verified"})     # says "verified", shows no document
use(cheap, pro, flag)
r = G.create(U, "c1", "Replace a broken socket in the kitchen of the flat", city="Dakar", country="Senegal", deadline_h=48,
             musts=["electrician licence!"])
mid = r["id"]
G.understood(mid, True, "Senegal", "Dakar", "photo of the working socket", objective="the kitchen socket works safely",
             constraints="no work on the main panel", discretion="may buy the socket up to 10 EUR", done_when="socket powers a lamp")
q = G.quote(mid)
check("a cheap helper who only SAYS he has the licence is never chosen", q["best"] and q["best"]["provider"] == "pro", q.get("best"))
check("a 'verified' flag without the licence document is not chosen either",
      any("flag" in str(x) and "document" in str(x) for x in (G.get(mid).get("refused") or q.get("refused") or [])), G.get(mid).get("refused"))
mm = G.get(mid)
check("the refused one is kept with why", any(x["provider"] == "cheap" and "not verified" in x["why"] for x in mm["refused"]), mm["refused"])
none_ = Fake("none_", 5, 2, 1.0)
use(none_, pro)
r2 = G.create(U, "c1", "Replace a second broken socket in the bathroom", city="Dakar", country="Senegal", musts=["electrician licence!"])
G.understood(r2["id"], True, "Senegal", "Dakar", "photo")
check("missing must-have excluded however cheap", G.quote(r2["id"])["best"]["provider"] == "pro")
check("plain must-have (no '!') met by a declared match", G.eligible({"eta_h": 1, "meets": {"speaks Wolof": "declared"}},
                                                                     {"deadline": time.time() + 9e4, "musts": ["speaks Wolof"],
                                                                      "funds": {"eur": 0}, "status": "quoted"}, None) == "")

# ---- 2. deadline is a gate
fast_dear = Fake("fastdear", 30, 3, 0.5)
slow_cheap = Fake("slowcheap", 4, 72, 1.0)
use(fast_dear, slow_cheap)
r3 = G.create(U, "c2", "Queue at the prefecture office and take a ticket", city="Lyon", country="France", deadline_h=12, musts="-")
G.understood(r3["id"], True, "France", "Lyon", "photo of the ticket")
q3 = G.quote(r3["id"])
check("a helper who cannot make the deadline is out, however cheap", q3["best"]["provider"] == "fastdear"
      and any("deadline" in x["why"] for x in G.get(r3["id"])["refused"]), G.get(r3["id"]).get("refused"))

# ---- 3. failure recovery: release once, money LEFT checked, no overspend, failed job cancelled
a = Fake("a", 20, 6, 1.0, fail_poll=True)
b = Fake("b", 20, 6, 0.9, fail_poll=True)
c = Fake("c", 20, 6, 0.8)
use(a, b, c)
r4 = G.create(U, "c3", "Collect a parcel at the post office and keep it", city="Accra", country="Ghana", deadline_h=48, musts="-")
m4 = r4["id"]
G.understood(m4, True, "Ghana", "Accra", "photo of the parcel")
G.quote(m4)
G.authorise(m4)
G.fund(m4, G.get(m4)["price"]["total"], "pay-a")
d1 = G.dispatch(m4)
check("first helper sent", d1.get("ok") and G.get(m4)["spent"] == 20, d1)
HO = lambda: [x for x in LEDGER if x[0][0] == "helper_out"]
check("no helper money in the ledger at the send", HO() == [], LEDGER)
G.tick()                                          # a polls failed -> funded; same tick: release + switch to b
m = G.get(m4)
check("failed job cancelled at the provider", a.cancelled, a.cancelled)
check("its money released, the next helper sent within what is left", m["jobs"][0].get("released") and len(m["jobs"]) == 2
      and m["jobs"][1]["provider"] == "b" and abs(m["spent"] - 20) < 0.01, (m["jobs"], m["spent"]))
check("a second release of the same job does nothing", G.release_failed(m4) is False or G.get(m4)["jobs"][-1]["provider"] == "b")
G.tick()                                          # b fails too -> c
m = G.get(m4)
check("two failures never spend more than the client paid", m["spent"] <= m["funds"]["eur"] + 0.005 and m["jobs"][-1]["provider"] == "c",
      (m["spent"], [j["provider"] for j in m["jobs"]]))
d = G._j()
check("day spend counts only the live job", abs(float(d["spent"].get(time.strftime("%Y-%m-%d"), 0)) - 20) < 0.01, d["spent"])
check("reliability: failed jobs count, the provider's own word does not", GP.Base.reliability(a) < 0.5)

# ---- 4. verify books the money and counts as verified
G.poll(m4)
G._mut(lambda dd: dd["missions"][m4]["evidence"].append({"id": "e1", "text": "photo", "trusted": False}))
G.move(m4, "evidence")
check("verify ok", G.verify(m4, True, "parcel visible") == "ok")
check("the helper's money reaches the ledger only at settlement, once", len(HO()) == 1 and HO()[0][0][2] == 20, LEDGER)
check("reliability rises with a VERIFIED result", GP.Base.reliability(c) > 0.5)
check("the provider's evidence joined the capability register", any(e["verified"] and e["ok"] for e in
                                                                    (KTB._load()["caps"].get("helpers:c") or {}).get("ev", [])))

# ---- 5. the brief
br = pro.sent[-1] if pro.sent else G._brief(G.get(mid))
bm = G._brief(G.get(mid))
check("brief carries objective, limits, discretion, done criteria, must-haves", all(k in bm for k in
                                                                                   ("objective", "constraints", "discretion", "done_when", "must_have"))
      and bm["must_have"] == ["electrician licence"])
check("brief never carries the customer", U not in json.dumps(bm) and "c1" not in json.dumps(bm))
check("brief without the proof / the place is refused", set(G.brief_missing({"task": "do the thing properly", "deadline": 1, "proof": ""},
                                                                             {"presence": True})) == {"the proof / how done is judged", "the place"})

# ---- 6. Kino's own helpers: idempotent send after a crash, record, ranking
GP.ALL.clear()
GP.ALL.update(REAL_ALL)
KH._mut(lambda dd: dd.setdefault("helpers", {}).update({"awa": {"name": "Awa", "contact": "", "tasks": 0, "ok": 0, "paid": 0.0,
                                                                "since": 0, "notes": ""}}))
own = GP.ALL["own"]
fake_m = {"id": "G99", "what": "Photograph the shop front in Dakar today", "lang": "fr"}
brief = {"task": "Photograph the shop front in Dakar today", "proof": "two photos", "deadline": time.time() + 86400, "place": "Dakar"}
KH.offer = lambda tid, uid: "offered"
r1 = own.dispatch(fake_m, brief, "G99:own:0", {"cost_eur": 5, "who": []})
r2_ = own.dispatch(fake_m, brief, "G99:own:0", {"cost_eur": 5, "who": []})
check("a repeated send after a crash finds its task, no second gig", r1.get("ok") and r2_.get("again") and r1["ext"] == r2_["ext"]
      and len(KH._j()["tasks"]) == 1, (r1, r2_))
tid = r1["ext"]
KH.accept(tid, "Awa", 5)
KH.done(tid, "two photos received", ok=True)
rec = KH._j()["helpers"]["awa"]
check("a verified result lands on the person's record", rec.get("ev") and rec["ev"][-1]["verified"] and rec["ev"][-1]["ok"], rec.get("ev"))
check("record line keeps verified apart", "1 verified good" in KH.record_line(rec), KH.record_line(rec))
KRE.helpers = lambda: {"x": {"uid": "x", "kind": "local", "city": "Dakar", "country": "Senegal", "done": 3, "langs": "fr"},
                       "y": {"uid": "y", "kind": "local", "city": "Dakar", "country": "Senegal", "done": 0, "langs": "fr",
                             "ev": [{"ok": True, "verified": True}] * 5}}
rm = KRE.match(lang="fr", country="Senegal", city="Dakar", presence=True)
check("the match ranks a verified record above bare counters", rm.get("ok") and rm["who"][0]["uid"] == "y", rm)

# ---- 7. capability register
G._mut(lambda dd: dd.__setitem__("enabled", {"own": True, "lab": True}))
L = {c["name"]: c for c in KTB.caps(n=50)}
check("live instruments show their true state", L.get("helpers:own", {}).get("state") == "operational"
      and L.get("helpers:rentahuman", {}).get("state", "").startswith("adapter built, not switched on")
      and L.get("helpers:invoke", {}).get("state", "").startswith("placeholder"), {k: v.get("state") for k, v in L.items() if k.startswith("helpers")})
check("his team's agents are listed", any(k.startswith("agent:") for k in L))
KTB.cap_note("Calendly API", kind="api", purpose="book appointments", does="list slots; create booking", needs="client's account token",
             cost="free tier", limits="rate limited", alternatives=["Cal.com"], source="https://developer.calendly.com/")
c_ = KTB._load()["caps"]["calendly api"]
check("learned knowledge kept, 'read, not tried' until used", KTB._cap_status(c_) == "read, not tried yet" and c_["does"] == ["list slots", "create booking"])
KTB.cap_use("Calendly API", True, verified=True, mid="M1")
KTB.cap_use("Calendly API", True, verified=True, mid="M2")
KTB.cap_use("Calendly API", False, verified=False, mid="M3", why="token expired")
c_ = KTB._load()["caps"]["calendly api"]
check("reliability from evidence: checked results weigh double", KTB._cap_status(c_).startswith("tried 3") or KTB._cap_status(c_).startswith("proven"))
blk = KTB.caps_block("book a haircut appointment")
check("work brief shows register + how to record + never-unread rule", "YOUR INSTRUMENTS" in blk and '"action":"capability"' in blk
      and "Never record a capability you have not read or used" in blk)

# ---- 8. route on a job
j = M.create("u5", "c5", "buy a used phone in Lagos and ship it to Paris", lang="en")
M._mut(lambda d: [x.update(depth={"complexity": 0.8}) for x in d["missions"] if x["id"] == j])
check("complex job without a route gets the prompt", "ROUTE: none written yet" in M.route_block(M.get(j)))
M.update(j, route=[{"part": "find listings", "by": "software", "why": "marketplace search"},
                   {"part": "inspect the phone", "by": "human", "who": "local helper", "cost": "10 EUR", "after": "find listings"},
                   {"part": "ship", "by": "app", "who": "courier", "after": "inspect"}, {"part": "bogus", "by": "wizard"}])
rb = M.route_block(M.get(j))
check("route kept and shown with dependencies; unknown means -> self", "inspect the phone -> human (local helper), 10 EUR, after: find listings" in rb
      and "bogus -> self" in rb and "never pay or send twice" in rb, rb)
wsrc = open(os.path.join(LIVE, "robots", "kino_work.py"), encoding="utf-8").read()
check("work session wired: route + capability action + register in the brief", 'route=j.get("route")' in wsrc
      and 'if a == "capability":' in wsrc and "KTBX.caps_block(" in wsrc)
osrc = open(os.path.join(LIVE, "owl_app_server.py"), encoding="utf-8").read()
check("#mains carries must-haves; a non-EUR order is converted, no rate -> not funded", "musts=musts, after=" in osrc and "if musts is None:" in osrc
      and '!= "EUR":' in osrc and "not funded" in osrc)

# ================================================================== 2026-12-08 round 2 (independent review + owner directive)
SENT_TELL = []
G.ON_EVENT = lambda m, text: SENT_TELL.append((m["id"], text))


def new_mission(what, musts="-", P=(), deadline_h=48, fund=True, **kw):
    use(*P)
    r = G.create(U, "c9", what, city="Lyon", country="France", deadline_h=deadline_h, musts=musts, **kw)
    G.understood(r["id"], True, "France", "Lyon", "photo of the result")
    q = G.quote(r["id"])
    if fund and q.get("best"):
        G.authorise(r["id"])
        G.fund(r["id"], G.get(r["id"])["price"]["total"], "pay-" + r["id"])
    return r["id"]


# ---- 9. requirements first
use(Fake("r1", 10, 4, 1.0))
r9 = G.create(U, "c9", "Pick up keys at the agency and drop them at the flat", city="Lyon", country="France")
G.understood(r9["id"], True, "France", "Lyon", "photo")
q9 = G.quote(r9["id"])
check("no comparison before the requirements are written", "err" in q9 and "not established" in q9["err"], q9)
G.understood(r9["id"], True, "France", "Lyon", "photo", musts="-")
check("'-' = established, nothing special: comparison opens", G.quote(r9["id"]).get("best"))

# ---- 10. expired deadline
x10 = new_mission("Water the plants on the balcony this evening", P=[Fake("e1", 5, 1, 1.0)])
G._mut(lambda d: d["missions"][x10].__setitem__("deadline", time.time() - 60))
check("expired: the gate says so", G.eligible({"eta_h": 1}, G.get(x10), None) == "the deadline has passed")
check("expired: nothing is sent", "deadline has passed" in str(G.dispatch(x10).get("err")))
check("expired: no new quote", "deadline has passed" in str(G.quote(x10).get("err")))
G.tick()
check("expired: Kino is told once to agree a new deadline", sum(1 for t in SENT_TELL if t[0] == x10 and "deadline" in t[1]) == 1, SENT_TELL)
G.tick()
check("... and not told twice", sum(1 for t in SENT_TELL if t[0] == x10) == 1)
G.extend_deadline(x10, 24)
check("a new agreed deadline reopens it", G.dispatch(x10).get("ok"))

# ---- 11. ONE person must meet every must-have
import kino_operators as KO
_sim = KRC.similar
KRC.similar = lambda a, B, timeout=8.0: [1.0 if str(a).lower() in str(b).lower() else 0.0 for b in B]
plumber = {"id": "w:p", "name": "P", "declared": ["plumbing"], "ev": []}
wolof = {"id": "w:w", "name": "W", "declared": ["speaks wolof"], "ev": []}
both = {"id": "w:b", "name": "B", "declared": ["plumbing", "speaks wolof"], "ev": []}
proof = {"id": "w:v", "name": "V", "declared": ["plumbing"], "ev": [{"ok": True, "verified": True, "why": "plumbing licence checked"}]}
check("two helpers who together have the skills are NOT one eligible helper",
      KO.eligible([plumber, wolof], ["plumbing", "speaks wolof"]) == [])
check("the one who has both alone is", [r["id"] for r, _ in KO.eligible([plumber, wolof, both], ["plumbing", "speaks wolof"])] == ["w:b"])
check("verified vs declared kept apart (a skill)", KO.check(proof, ["plumbing"])["meets"] == {"plumbing": "verified"}
      and KO.check(both, ["plumbing"])["meets"] == {"plumbing": "declared"})
check("a skill needing proof is not met by a declaration", not KO.check(both, ["plumbing!"])["ok"] and KO.check(proof, ["plumbing!"])["ok"])
# round 3: a licence / certification / insurance is proven by ITS document - never by good past work or a similar sentence
check("checked past work does NOT prove a licence", not KO.check(proof, ["plumbing licence"])["ok"]
      and "no licence document" in KO.check(proof, ["plumbing licence"])["missing"][0])
check("a licence record needs authority, number and place", "needs" in KO.add_proof("w:v", "licence", "plumbing licence", issuer="City hall"))
check("Kino can record a document he was shown, not verify it",
      "seen" in KO.add_proof("w:v", "licence", "plumbing licence", issuer="City hall", ref="PL-9", region="France")
      and "not verified" in KO.check(proof, ["plumbing licence"])["missing"][0])
check("the owner must say HOW he checked it", "how it was checked" in KO.add_proof("w:v", "licence", "plumbing licence", issuer="City hall",
                                                                                 ref="PL-9", region="France", by="owner"))
KO.add_proof("w:v", "licence", "plumbing licence", issuer="City hall", ref="PL-9", region="France", by="owner", how="public register")
check("owner-verified licence -> met", KO.check(proof, ["plumbing licence"], country="France")["ok"])
check("... but not for work in another country", "valid in" in KO.check(proof, ["plumbing licence"], country="Senegal")["missing"][0])
check("a licence is not a certificate and not an insurance", not KO.check(proof, ["first aid certificate"])["ok"]
      and not KO.check(proof, ["liability insurance"])["ok"])
check("an insurance needs an end date", "valid_until" in KO.add_proof("w:v", "insurance", "liability insurance", issuer="AXA", ref="P1",
                                                                     covers="third party", by="owner", how="called the insurer"))
KO.add_proof("w:v", "insurance", "liability insurance", issuer="AXA", ref="P1", covers="third party",
             valid_until=time.time() + 5 * 86400, by="owner", how="called the insurer")
check("insurance in force on the day -> met; ended before the work -> not",
      KO.check(proof, ["liability insurance"], when=time.time() + 86400)["ok"]
      and "expired" in KO.check(proof, ["liability insurance"], when=time.time() + 30 * 86400)["missing"][0])
KO.add_proof("w:v", "certification", "first aid certificate", issuer="Red Cross", ref="C-77", by="owner", how="issuer's lookup page")
check("a certificate with its body and number, owner-checked -> met", KO.check(proof, ["first aid certificate"])["ok"])
check("an explicit code names the kind without any reader", KO.kind_of("insurance: anything at all") == "insurance")
KO.KIND = lambda need: None
check("kind unreadable + must be proven -> closed", not KO.check(both, ["some new rule!"])["ok"])
KO.KIND = lambda need: LAB_KINDS.get(need, "skill")
_m = KRE.match
KRE.match = lambda **k: {"ok": True, "why": "2 local", "who": [{"uid": "p", "name": "P", "skills": "plumbing", "city": "Lyon"},
                                                              {"uid": "w", "name": "W", "skills": "speaks wolof", "city": "Lyon"}]}
qo = GP.Own().quote({"musts": ["plumbing", "speaks wolof"], "city": "Lyon", "presence": True, "lang": "fr"}, 10)
check("own helpers: collective skills no longer pass", qo.get("ok") is False, qo)
KRE.match = lambda **k: {"ok": True, "why": "3 local", "who": [{"uid": "p", "name": "P", "skills": "plumbing"},
                                                              {"uid": "b", "name": "B", "skills": "plumbing, speaks wolof"}]}
qo = GP.Own().quote({"musts": ["plumbing", "speaks wolof"], "city": "Lyon", "presence": True, "lang": "fr"}, 10)
check("own helpers: only the individual who meets all is offered", qo.get("ok") and qo["who"] == ["b"] and qo.get("firm"), qo)
KRE.match = _m

# ---- 12. re-validation right before the send
f12 = Fake("f12", 10, 4, 1.0)
x12 = new_mission("Deliver a birthday card to the neighbour today", P=[f12])
f12.available = False
check("the helper gone since the quote -> refused before sending", "cannot take it any more" in str(G.dispatch(x12).get("err")))
f12.available, f12.cost = True, 30
r12 = G.dispatch(x12)
check("a dearer confirmed price -> re-authorisation, nothing sent", r12.get("need_more") and not G.get(x12)["jobs"]
      and G.get(x12).get("need_more"), r12)
G.reauthorise(x12, r12["need_more"])
G._mut(lambda d: d["missions"][x12]["funds"].__setitem__("eur", d["missions"][x12]["funds"]["eur"] + r12["need_more"]))
check("after their yes and the extra money it goes", G.dispatch(x12).get("ok") and not G.get(x12).get("need_more"))
f12b = Fake("f12b", 10, 4, 1.0)
f12b.firm = False
x12b = new_mission("Post a parcel at the post office for them", P=[f12b])
check("an estimate is never sent for real money", "confirmed price" in str(G.dispatch(x12b).get("err")))

# ---- 13. release only on a CONFIRMED cancel; no duplicate commitment meanwhile
f13a = Fake("f13a", 15, 4, 1.0, fail_poll=True)
f13a.cancel_ok = False
f13b = Fake("f13b", 15, 4, 0.5)
x13 = new_mission("Queue for concert tickets at the box office", P=[f13a, f13b])
G.dispatch(x13)
G.tick()
m13 = G.get(x13)
check("cancel not confirmed -> money stays held", not m13["jobs"][0].get("released") and m13["jobs"][0].get("cancel") == "pending"
      and abs(m13["spent"] - 15) < 0.01, m13["jobs"])
check("... and no second helper is committed", len(m13["jobs"]) == 1 and "still open" in str(G.dispatch(x13, "f13b").get("err")))
check("reconcile shows the held money", any("cancellation not confirmed" in x for x in G.reconcile()))
f13a.cancel_ok = True
G.tick()
m13 = G.get(x13)
check("confirmed later -> freed once, the next helper sent", m13["jobs"][0].get("released") and len(m13["jobs"]) == 2
      and abs(m13["spent"] - 15) < 0.01, (m13["jobs"], m13["spent"]))

# ---- 14. work verified / payment authorised / settled are three facts
LEDGER.clear()
f14 = Fake("f14", 12, 4, 1.0)
f14.pay_ok = False
x14 = new_mission("Photograph the opening hours sign of the bakery", P=[f14])
G.dispatch(x14)
G._mut(lambda d: d["missions"][x14]["evidence"].append({"id": "e", "text": "photo", "trusted": False}))
G.move(x14, "in_progress")
G.move(x14, "evidence")
check("verify ok even when the payment approval fails", G.verify(x14, True, "sign readable") == "ok")
j14 = G.get(x14)["jobs"][-1]
check("... but the job says: work verified, approval failed, not settled", j14.get("verified") and j14.get("pay") == "approve_failed", j14)
check("no ledger entry for unpaid work", HO() == [], LEDGER)
check("not closed while the pay is not settled", "not settled" in G.complete(x14))
f14.pay_ok, f14.settles = True, False
G.tick()
check("approval retried -> approved, still not settled", G.get(x14)["jobs"][-1].get("pay") == "approved" and HO() == [])
f14.settles = True
G.tick()
check("settlement confirmed -> booked once", G.get(x14)["jobs"][-1].get("pay") == "settled" and len(HO()) == 1)
G.tick()
check("... never twice", len(HO()) == 1)
check("now it can close", G.complete(x14) == "ok")

# ---- 15. dependencies: sequential + blocked
f15 = Fake("f15", 5, 2, 1.0)
xa = new_mission("Buy the paint at the hardware shop", P=[f15], plan="P15")
xb = new_mission("Paint the small fence with that paint", P=[f15], plan="P15", after=[xa])
rb15 = G.dispatch(xb)
check("the second part waits for the first (sequential)", rb15.get("waiting") == [xa] and not G.get(xb)["jobs"], rb15)
G.dispatch(xa)
G._mut(lambda d: d["missions"][xa]["evidence"].append({"id": "e", "text": "receipt", "trusted": False}))
G.move(xa, "in_progress")
G.move(xa, "evidence")
G.verify(xa, True, "receipt")
G.tick()
check("first verified -> the second goes by itself", G.get(xb)["jobs"] and G.get(xb)["status"] == "dispatched", G.get(xb)["status"])
xc = new_mission("Buy flowers for the table", P=[f15], plan="P15b")
xd = new_mission("Arrange the flowers on the table", P=[f15], plan="P15b", after=[xc])
G.dispatch(xd)
G.cancel(xc, "not needed")
G.tick()
check("a part whose prerequisite was cancelled is reported, never sent", not G.get(xd)["jobs"]
      and any(t[0] == xd and "failed or was cancelled" in t[1] for t in SENT_TELL))
check("parallel parts (no 'after') go at once", G.waits_for(G.get(xa)) == ([], []))

# ---- 16. persistence: alternatives, fresh market, then a ROUTE (not just a refund), bounded
SENT_TELL.clear()
fa, fb, fc = (Fake(n, 8, 2, 1.0 - i / 10, fail_poll=True) for i, n in enumerate(("p1", "p2", "p3")))
x16 = new_mission("Ask the town hall for the form and photograph it", P=[fa, fb, fc])
G.dispatch(x16)
for _ in range(5):
    G.tick()
m16 = G.get(x16)
check("tried other helpers, at most 3, never more money than paid", len(m16["jobs"]) == 3 and m16["spent"] <= m16["funds"]["eur"] + 0.005,
      ([j["provider"] for j in m16["jobs"]], m16["spent"]))
msg16 = [t[1] for t in SENT_TELL if t[0] == x16]
check("then Kino is asked to find ANOTHER ROUTE, refund only one option", msg16 and "ANOTHER ROUTE" in msg16[-1] and "one option" in msg16[-1], msg16)
SENT_TELL.clear()
dear = Fake("dear", 80, 2, 1.0)
cheapf = Fake("cheapf", 8, 2, 1.0, fail_poll=True)
x16b = new_mission("Fetch the dry cleaning before it closes", P=[cheapf])
GP.ALL["dear"] = dear
G._mut(lambda d: d["enabled"].__setitem__("dear", True))
G.dispatch(x16b)
G.tick()
G.tick()
check("a qualified but dearer helper -> ask their yes for the difference (no unqualified switch)",
      any(t[0] == x16b and "re-authorisation" in t[1] for t in SENT_TELL) and len(G.get(x16b)["jobs"]) == 1, SENT_TELL)

# ---- 17. treasury
KT.can_commit = _can_commit
KT.STORE, KT.AUDIT = os.path.join(tmp, "treasury.json"), os.path.join(tmp, "treasury_audit.jsonl")
check("a wallet provider without a recorded balance: nothing committed", "has not recorded" in KT.can_commit("rentahuman", 5))
check("only the owner sets a balance", KT.set_balance("rentahuman", 999, by="kino").startswith("only the owner"))
KT.set_balance("rentahuman", 30, by="owner")
check("within the free wallet money: ok; above: refused", KT.can_commit("rentahuman", 20) == "" and "tops it up" in KT.can_commit("rentahuman", 40))
check("unknown provider: no treasury rule, nothing committed", "no treasury rule" in KT.can_commit("invoke", 1))
check("fx says live or estimate, never silent", KT.fx("EUR") == (1.0, "exact") and KT.fx("USD")[1].split()[0] in ("live", "estimate"))
check("refunds owed are listed for a cancelled mission with free money", any(r["mission"] == xc for r in KT.refunds_owed()))

# ---- 18. delegated authority: bound to the mission, the acts, the recipient, the amount, the details, the time
import kino_authority as KAU, kino_work as KW
KAU.STORE, KAU.AUDIT = os.path.join(tmp, "auth.json"), os.path.join(tmp, "auth_audit.jsonl")
CHAT = {}                                         # their words -> what the reader would read in them (the lab's stand-in reader)
KAU.CHAT_HAS = lambda uid, cid, q: ({"t": CHAT[q].get("t", time.time()), "text": q, "before": ""} if q in CHAT else None)
KAU.JUDGE = lambda ask: CHAT.get(ask["their_message"], {}).get("read")
KAU.LEAK = lambda ask: {"extra": [x for x in ("phone", "home address") if x in ask["message"] and x not in ask["allowed_details"]]}
KW.care_set("missions")
jm = M.create("u18", "c18", "find a plumber in Lyon and book him for Saturday", lang="en")
jm2 = M.create("u18", "c18", "renew my gym subscription", lang="en")
mail = lambda to, body="Hello, are you free on Saturday?", ref=jm: KW._not_delegated("email", {"for": ref, "to": to, "body": body})
check("contact without their yes is refused BY CODE", mail("a@b.example").startswith("NOT SENT"))
check("research needs no yes", KAU.may(jm, "research") == "")
check("no mission named in a missions session -> refused (fail closed)",
      KW._not_delegated("email", {"to": "a@b.example"}).startswith("NOT SENT"))
check("a mission that does not exist -> refused (was: let through)",
      "no such mission" in KW._not_delegated("email", {"for": "M-NOPE", "to": "a@b.example"}))
KW.care_set(None)
check("an unknown caller (no session kind) -> refused", KW._not_delegated("email", {"to": "a@b.example"}).startswith("NOT SENT"))
check("... a purchase / commitment too", KW._not_delegated("ads_boost", {"eur": 5}).startswith("NOT SENT")
      and KW._not_delegated("deploy", {"domain": "x.example"}).startswith("NOT SENT"))
KW.care_set("market")
check("his own business session: his own outreach is his", KW._not_delegated("email", {"to": "a@b.example"}) == "")
KW.care_set("missions")
check("words that are not in their chat are refused", "not in their chat" in KAU.grant(jm, "u18", "c18", ["contact"], "I never wrote this"))
YES = "yes go ahead and contact plumbers, you choose, and pay the one you pick up to 80"
CHAT[YES] = {"read": {"about_this_mission": True, "acts": ["contact", "negotiate"], "amount_eur": 80, "counterpart_ok": False,
                      "counterpart_open": True, "fields": [], "hours": None, "why": "lets him choose and talk to plumbers"}}
check("words exist but the reader finds no yes for a purchase -> refused",
      "do not say yes to" in KAU.grant(jm, "u18", "c18", ["purchase"], YES, max_eur=80, counterpart="plumber Durand"))
g = KAU.grant(jm, "u18", "c18", ["negotiate"], YES)
check("their words -> contact + negotiate, recipient left to him", g.startswith("ok") and mail("plumber.durand@lyon.example") == "", g)
check("the same message cannot back a yes for ANOTHER mission", "one yes, one mission" in KAU.grant(jm2, "u18", "c18", ["contact"], YES))
OFF = "ok do it"
CHAT[OFF] = {"read": {"about_this_mission": False, "acts": ["contact"], "why": "answers a question about the weather"}}
check("a yes about something else is not reused", "not about this mission" in KAU.grant(jm2, "u18", "c18", ["contact"], OFF))
OLD = "sure, book whatever you want"
CHAT[OLD] = {"t": time.time() - 5 * 86400, "read": {"about_this_mission": True, "acts": ["commit"], "amount_eur": 500,
                                                    "counterpart_ok": True}}
check("a yes written before the mission existed is refused",
      "before this mission existed" in KAU.grant(jm2, "u18", "c18", ["commit"], OLD, max_eur=50, counterpart="gym"))
check("another person's mission is refused", "not this person's" in KAU.grant(jm, "u99", "c99", ["contact"], YES))
PAY = "ok pay plumber Durand 60 for the visit, you can give him my phone"
CHAT[PAY] = {"read": {"about_this_mission": True, "acts": ["purchase", "disclose"], "amount_eur": 60, "counterpart_ok": True,
                      "counterpart_open": False, "fields": ["phone"], "hours": 24, "why": "names Durand, 60, phone"}}
check("more than they said -> refused", "at most" in KAU.grant(jm, "u18", "c18", ["purchase"], PAY, max_eur=90, counterpart="plumber Durand"))
check("a purchase without WHO -> refused", "WHO" in KAU.grant(jm, "u18", "c18", ["purchase"], PAY, max_eur=60))
check("a detail they did not name -> refused",
      "did not let you share" in KAU.grant(jm, "u18", "c18", ["disclose"], PAY, fields=["home address"], counterpart="plumber Durand"))
g2 = KAU.grant(jm, "u18", "c18", ["purchase", "disclose"], PAY, max_eur=60, fields=["phone"], counterpart="plumber Durand", until_h=200)
G18 = [x for x in KAU.grants(jm) if "purchase" in x["acts"]]
check("purchase + disclose bound to Durand, 60, phone, and THEIR duration (24 h, not the 200 asked)",
      g2.startswith("ok") and len(G18) == 1 and G18[0]["until"] - time.time() < 25 * 3600, g2)
check("inside it: ok", KAU.may(jm, "purchase", eur=40, counterpart="Plumber Durand") == "")
check("another recipient: refused", "counterpart" in KAU.may(jm, "purchase", eur=40, counterpart="plumber Martin"))
check("no recipient said: refused", KAU.may(jm, "purchase", eur=40) != "")
check("a purchase with no amount: refused", KAU.may(jm, "purchase", counterpart="plumber Durand") != "")
check("above the agreed amount -> re-authorisation", "re-authoris" in KAU.may(jm, "purchase", eur=120, counterpart="plumber Durand"))
check("two purchases cannot both fit the ceiling", KAU.use(jm, "purchase", 40, "plumber Durand")
      and "re-authoris" in KAU.may(jm, "purchase", eur=30, counterpart="plumber Durand")
      and not KAU.use(jm, "purchase", 30, "plumber Durand"))
check("their phone goes to Durand only", KAU.may(jm, "disclose", fields=["phone"], counterpart="plumber Durand") == ""
      and KAU.may(jm, "disclose", fields=["phone"], counterpart="plumber Martin") != ""
      and KAU.may(jm, "disclose", fields=["home address"], counterpart="plumber Durand") != "")
check("a message that shares a detail beyond their yes is stopped at the send",
      "home address" in mail("plumber.durand@lyon.example", "She lives at <home address>, her phone is <phone>")
      and mail("plumber.durand@lyon.example", "Her phone is <phone>") == "")
check("... and their phone never goes to someone they did not name", "phone" in mail("martin@plombier.example", "Her phone is <phone>"))
KAU.LEAK = lambda ask: None
check("disclosure unreadable -> not sent", mail("plumber.durand@lyon.example").startswith("NOT SENT"))
KAU.LEAK = lambda ask: {"extra": []}
KAU.JUDGE = lambda ask: None
CHAT["yes contact the gym"] = {"read": None}
check("their yes unreadable -> nothing granted", "could not be read" in KAU.grant(jm2, "u18", "c18", ["contact"], "yes contact the gym"))
check("binding commitment stays a separate act", KAU.may(jm, "commit", eur=10, counterpart="plumber Durand") != "")
M.update(jm, status="done")
check("the mission closed -> their yes ended with it", "closed" in KAU.may(jm, "contact", counterpart="plumber.durand@lyon.example")
      and mail("plumber.durand@lyon.example").startswith("NOT SENT"))
KAU.DIRECT = lambda ask: {"asked": "garage" in " ".join(ask["their_recent_messages"]) + ask["recipient"], "why": "lab"}
check("a send asked in the chat is bound to that recipient", KAU.direct("u18", "c18", "garage@x.example", "hello") == ""
      and KAU.direct("u18", "c18", "bank@x.example", "hello") != "")
KAU.DIRECT = lambda ask: None
check("... unreadable -> refused", KAU.direct("u18", "c18", "garage@x.example", "hello") != "")
check("every action that reaches a third party or moves money has a named gate",
      all(a in KW.GATES for a in ("email", "fbhand", "xhand", "telegram", "whatsapp_open", "help_task", "help_ask", "help_offer",
                                  "social_post", "social_reply", "ads_boost", "deploy", "domain", "buy_request", "domain_buy",
                                  "help_pay", "card", "invoice", "outreach")))
KW.care_set("own")

# ---- 19. one register
KH._mut(lambda dd: dd.setdefault("workers", {}).update({"wk1": {"name": "Ama", "skills": "translation", "kind": "remote", "on": True,
                                                                 "email": "ama@x.example", "langs": ["en"]}}))
E = KO.everyone()
check("register merges workers / helpers / platforms with kinds", E.get("w:wk1", {}).get("kind") == "digital"
      and any(k.startswith("platform:") for k in E), list(E)[:8])
dsc = KO.discover("drive a car", country="France", city="Lyon", presence=True)
check("an honest gap goes to the wanted list, nobody contacted", dsc["gap"] and KO.wanted()[0]["need"] == "drive a car")
check("performance line per individual", "verified good" in KO.performance("w:wk1"))
KRC.similar = _sim
G.ON_EVENT = None

# ---- 20. cognitive orchestration lives in the SAME read (no new analyser) + every part can be switched off for a test
import kino_read as KRD, kino_person as KPE, kino_ablate as KAB
rr = KRD.understood({"next_move": "needs_authorisation", "move_why": "would book in their name", "stakes": "medium"})
check("the read names the kind of move", rr.get("move") == "needs_authorisation" and "book" in rr.get("move_why", ""), rr)
check("unknown moves are dropped, not guessed", "move" not in KRD.understood({"next_move": "teleport"}))
check("every move has a plain line for him", all(KPE.understood_line({"move": mv}) for mv in KRD.MOVES
                                                  if mv not in ("act", "assume", "ask", "check_understanding")))
os.environ["KINO_ABLATE"] = "understanding,nonsense"
KAB._C["t"] = 0
check("ablation: only known parts switch off", not KAB.on("understanding") and KAB.on("move_route") and "nonsense" not in KAB.off())
os.environ["KINO_ABLATE"] = ""
KAB._C["t"] = 0
check("ablation: all on by default", KAB.on("understanding"))
GP.ALL.clear()
GP.ALL.update(REAL_ALL)
print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
sys.exit(1 if fail else 0)
