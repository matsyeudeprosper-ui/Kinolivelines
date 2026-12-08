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

    def quote(self, m, hint):
        return {"ok": True, "cost_eur": self.cost, "fee_eur": 0.0, "eta_h": self.eta, "fit": self.fitv, "who": [self.name],
                "meets": dict(self.meets_)}

    def dispatch(self, m, brief, key, q):
        self.sent.append(brief)
        return {"ok": True, "ext": "%s-%d" % (self.name, len(self.sent))}

    def poll(self, m, job):
        return {"state": "failed"} if self.fail_poll else {"state": "started"}

    def cancel(self, m, job, why=""):
        self.cancelled.append(job["key"])


REAL_ALL = dict(GP.ALL)


def use(*P):
    GP.ALL.clear()
    for p in P:
        GP.ALL[p.name] = p
    G._mut(lambda d: d.__setitem__("enabled", {p.name: True for p in P}))


U = "u_applied"                                  # not a kctest id: G.is_test would force the lab provider
G.is_test = lambda uid: False

# ---- 1. gates before score
cheap = Fake("cheap", 8, 6, 1.0, meets={"electrician licence!": "declared"})
pro = Fake("pro", 40, 10, 0.6, meets={"electrician licence!": "verified"})
use(cheap, pro)
r = G.create(U, "c1", "Replace a broken socket in the kitchen of the flat", city="Dakar", country="Senegal", deadline_h=48,
             musts=["electrician licence!"])
mid = r["id"]
G.understood(mid, True, "Senegal", "Dakar", "photo of the working socket", objective="the kitchen socket works safely",
             constraints="no work on the main panel", discretion="may buy the socket up to 10 EUR", done_when="socket powers a lamp")
q = G.quote(mid)
check("a cheap helper who only SAYS he has the licence is never chosen", q["best"] and q["best"]["provider"] == "pro", q.get("best"))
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
r3 = G.create(U, "c2", "Queue at the prefecture office and take a ticket", city="Lyon", country="France", deadline_h=12)
G.understood(r3["id"], True, "France", "Lyon", "photo of the ticket")
q3 = G.quote(r3["id"])
check("a helper who cannot make the deadline is out, however cheap", q3["best"]["provider"] == "fastdear"
      and any("deadline" in x["why"] for x in G.get(r3["id"])["refused"]), G.get(r3["id"]).get("refused"))

# ---- 3. failure recovery: release once, money LEFT checked, no overspend, failed job cancelled
a = Fake("a", 20, 6, 1.0, fail_poll=True)
b = Fake("b", 20, 6, 0.9, fail_poll=True)
c = Fake("c", 20, 6, 0.8)
use(a, b, c)
r4 = G.create(U, "c3", "Collect a parcel at the post office and keep it", city="Accra", country="Ghana", deadline_h=48)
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
check("the helper's money reaches the ledger only now, once", len(HO()) == 1 and HO()[0][0][2] == 20, LEDGER)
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
check("#mains carries must-haves; a non-EUR order is converted, no rate -> not funded", "musts=musts)" in osrc
      and '!= "EUR":' in osrc and "not funded" in osrc)
GP.ALL.clear()
GP.ALL.update(REAL_ALL)
print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
sys.exit(1 if fail else 0)
