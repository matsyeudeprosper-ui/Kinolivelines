"""12-23 owner pts 1, 2, 5, 7: one customer = one conversation (other providers are alternatives), the privacy verdict at the
final send gate and in reconciliation of old offers, the protected share spent on business already moving, and the journey
counted in people and money. Synthetic data, temp stores, a fake model - never the live books, the real web or the board."""
import os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
__import__("kino_source_registry").__dict__.update(STORE=__import__("os").path.join(__import__("tempfile").mkdtemp(), "sr.json"), LOG=__import__("os").path.join(__import__("tempfile").gettempdir(), "kino_sr_test.log"))   # 12-26: never the live source register
# 12-26 b: the real Bluesky record is research only (its own rules call automated replies spam; checked in
# sched_tests/test_source_registry_1226.py). This pipeline test exercises an approved reply lane, so its Bluesky is SYNTHETIC:
_SRm = __import__("kino_source_registry")
_SRm.SEED["bluesky"] = dict(_SRm.SEED["bluesky"], status="live", permissions=_SRm._p(**{k: "yes" for k in _SRm.PERMS}),
                            reason="SYNTHETIC test lane - not the platform's terms")
import kino_match as M
M.STORE = os.path.join(tempfile.mkdtemp(), "never_live.json")   # 12-23: a call that forgets its path must never reach the live store
_oo = M.outside_ok   # 12-23: these tests cover OUTSIDE matching - an undecided request counts as outside here (test_route_1223 covers the route gate)
M.outside_ok = lambda p: _oo(p) or not (p or {}).get("route")

ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)

tmp = tempfile.mkdtemp()
S = os.path.join(tmp, "m.json")
M.LOG = os.path.join(tmp, "m.log")                   # never the live log
M.CALLS_LOG = os.path.join(tmp, "calls.log")
now = 1_800_000_000.0
CU = "https://bsky.test/wp-site"
leads = {CU: {"where": "bluesky", "who": "@shop.test", "text": "Need someone to fix my WordPress site this week, paid", "posted": now - 3600,
              "found": now - 3500, "fresh": "hot", "lang": "en", "klass": "rejected", "klass_why": "nothing he sells fits",
              "asks": True, "intent": "hire", "can_pay": "likely", "buyer": "business",
              "ctx": {"contact_ok": True, "still_open": True, "genuine_buyer": True}}}
sup = {k: {"status": "verified", "name": k, "services": "wordpress repair", "coverage": "worldwide, remote",
           "contact": {"channel": "email", "detail": "%s@sup.test" % k}, "approach": {"ok": True, "quote": "write to us"},
           "verified_at": now - 86400, "first": now - 9 * 86400} for k in ("wp-one", "wp-two", "wp-three")}

M.intake(now, leads=leads, suppliers=sup, path=S)
dem = M.pid(CU)
sids = [M.pid("supplier:" + k) for k in sup]
def setp(fn):
    M._mut(lambda d: [fn(p) for p in d["profiles"].values()], S)
setp(lambda p: p.update(state="open", privacy="ok", read={"service": "wordpress repair"}))
P = M.load(S)["profiles"]
check("fixture: 1 customer + 3 providers, all open and checked", dem in P and all(s in P for s in sids))

# --- pt 1: three providers for the same customer -> ONE message to the customer, the others are alternatives
def addm(d):
    for i, s in enumerate(sids):
        d["matches"]["c~%d" % i] = {"id": "c~%d" % i, "demand": dem, "supply": s, "fit": "good", "approach": "customer",
                                    "found": now - i, "evidence": {"capability": "repairs WordPress sites"}}
M._mut(addm, S)
got = []
def to_income(p, v, t):
    got.append((p, v)); return M._opp_id(p["url"]), "lead_act", 1.0
done = M.offer_round(now, S, leads=leads, to_income=to_income, suppliers=sup, opps={})
Mx = M.load(S)["matches"]
alts = [m for m in Mx.values() if m.get("alt_of")]
check("one customer, three providers -> exactly one offer", len(done) == 1 and len(got) == 1)
# 12-23 b (owner pt 2): the dispatcher now runs inside offer_round - the other two wait in ITS queue (or as alternatives)
waiting = [m for m in Mx.values() if m["id"] != done[0] and not m.get("offered") and (m.get("queued") or m.get("alt_of") == done[0])]
check("the other two wait behind that offer (dispatcher queue / alternatives), not new messages", len(waiting) == 2)
check("an alternative is final while the introduction stands", all(a.get("skip_final") for a in alts))
check("... and nothing waiting was offered", all(not m.get("offered") for m in waiting))
check("the next round sends nothing more to that customer", M.offer_round(now + 600, S, leads=leads, to_income=to_income,
      suppliers=sup, opps={}) == [] and len(got) == 1)

# --- pt 7: people, not pairs
pe = M.people(S, deals={})
check("people: 1 customer + 1 provider in play (alternatives are not people contacted)", pe["customers_in_play"] == 1
      and pe["providers_in_play"] == 1 and pe["potential_pairs"] == 3)
check("people: nobody counted as contacted before a message really left", pe["contacted"] == 0)
M._mut(lambda d: d["matches"][done[0]].update(sent=now + 60), S)
check("people: after the comment left -> 1 person contacted, 0 replied", M.people(S, deals={})["contacted"] == 1
      and M.people(S, deals={})["responded"] == 0)
M._mut(lambda d: d["matches"][done[0]].update(replied=now + 3600), S)
deals = {"d1": {"id": "d1", "buyer": "@shop.test", "status": "in_progress", "steps": {"referred": {"t": now}, "buyer_agreed": {"t": now}}},
         "d2": {"id": "d2", "buyer": "@shop.test", "status": "completed", "steps": {"referred": {"t": now},
                "settlements": [{"amount": 12.5, "currency": "EUR"}]}},
         "d3": {"id": "d3", "buyer": "@gone.test", "status": "void", "steps": {"referred": {"t": now}}}}
pe = M.people(S, deals=deals)
check("people: replied 1, introduced 1 (two deals, same buyer), booked 1", pe["responded"] == 1 and pe["introduced"] == 1 and pe["booked"] == 1)
check("people: money = settlements only, void deals never count", pe["paid"] == 1 and pe["earned"] == {"EUR": 12.5})
check("people: a test store never reads the live deal book", M.people(S)["introduced"] == 0)

# --- the introduction ends -> an alternative may come forward (once), still one at a time
M._mut(lambda d: d["matches"][done[0]].update(cancelled={"t": now, "why": "test: customer said no to that one"}, replied=None, sent=None), S)
got.clear()
done2 = M.offer_round(now + 1200, S, leads=leads, to_income=to_income, suppliers=sup, opps={})
check("first introduction ended -> one alternative comes forward, not both", len(done2) == 1 and len(got) == 1)
check("... and the last one waits behind the new one", sum(1 for m in M.load(S)["matches"].values()
      if (m.get("alt_of") == done2[0] or m.get("queued")) and not m.get("offered")) == 1)

# --- pt 2: the privacy verdict at the final send gate and in reconciliation
import kino_suppliers as KS
KS.load = lambda *a, **k: {"suppliers": sup}      # the synthetic supplier book, never the live one
cust = M.load(S)["profiles"][dem]
check("eligible: checked + open -> yes", M.eligible(cust, leads, now)[0] is True)
check("eligible: never checked -> not yet (None)", M.eligible(dict(cust, privacy=None), leads, now)[0] is None)
r = M.eligible(dict(cust, privacy="refuse", privacy_why="identifies a person"), leads, now)
check("eligible: refused -> no, and final", r[0] is False and any(r[1].startswith(f) for f in M.FINAL))
check("send gate: open and checked -> may go", M.send_block(url=CU, now=now + 1300, path=S, leads=leads) == "")
setp(lambda p: p.update(privacy=None) if p["id"] == dem else None)
check("send gate: privacy not checked -> blocked", "not eligible" in M.send_block(url=CU, now=now + 1300, path=S, leads=leads))
setp(lambda p: p.update(privacy="refuse", privacy_why="identifies a person", state="refused_privacy") if p["id"] == dem else None)
check("send gate: privacy refused -> blocked", "privacy refused" in M.send_block(url=CU, now=now + 1300, path=S, leads=leads))
# an offer queued AND one already sent before the check existed: both are cancelled, the queued agenda item too
M._mut(lambda d: d["matches"][done2[0]].update(sent=now + 1250), S)
cancelled = []
oid = M.load(S)["matches"][done2[0]]["agenda"]
out = M.reconcile(now + 1400, S, opps={oid: {"status": "lead_act"}}, leads=leads, cancel=cancelled.extend)
check("reconcile: an offer already sent with a refused side is cancelled", done2[0] in out
      and "privacy refused" in M.load(S)["matches"][done2[0]]["cancelled"]["why"])
check("reconcile: its live agenda item is cancelled too", any(o == oid for o, _ in cancelled))
check("reconcile: nothing else touched", all(m.get("cancelled") or not m.get("offered") for m in M.load(S)["matches"].values()))

# --- pt 5: the protected share goes to business already moving
S2 = os.path.join(tmp, "m2.json")
def seed2(d):
    d["profiles"] = {"busy": {"id": "busy", "url": "u:busy", "side": "demand", "state": "open", "text": "in a match", "found": now - 99},
                     "asked": {"id": "asked", "url": "u:asked", "side": "supply", "state": "open", "text": "research asked", "found": now - 98,
                               "asked": {"to": "dot", "msg": "m1"}},
                     "bg1": {"id": "bg1", "url": "u:bg1", "side": "demand", "state": "open", "text": "nobody yet", "found": now},
                     "bg2": {"id": "bg2", "url": "u:bg2", "side": "supply", "state": "open", "text": "nobody yet", "found": now}}
    d["matches"] = {"busy~x": {"id": "busy~x", "demand": "busy", "supply": "asked", "fit": "good", "found": now}}
M._mut(seed2, S2)
seen = []
def priv_ask(sys_, user):
    seen.append(user)
    return {"items": [{"n": n, "privacy": "ok"} for n in range(1, user.count("\n\n") + 2)]}
M.privacy_round(now, priv_ask, S2, post=lambda *a: None, pending_only=True)
P2 = M.load(S2)["profiles"]
check("share tight: people in a match or a research request are checked", P2["busy"].get("privacy") == "ok" and P2["asked"].get("privacy") == "ok")
check("share tight: the background pass waits", not P2["bg1"].get("privacy") and not P2["bg2"].get("privacy"))
M._mut(lambda d: [p.pop("privacy", None) for p in d["profiles"].values()], S2)
seen.clear()
M.privacy_round(now, priv_ask, S2, post=lambda *a: None)
first = seen[0].split("\n\n")[:2] if seen else []
check("share free: everyone is checked, business already moving first", all(" in a match" in x or "research asked" in x for x in first)
      and all(p.get("privacy") == "ok" for p in M.load(S2)["profiles"].values()))

print("%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
