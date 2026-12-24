"""12-24 final remediation (Dot + Kino 18:39 UTC: Bollywood Beaute had FOUR first-contact rows, one per request, none sent):
one first contact per business - a second customer's request for a provider waits while his first message to that
provider has not gone out; once it is sent, the new request is its own item in that conversation.
Synthetic data, temp stores, no model, no web, never the live books."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_match as M
import kino_dispatch as D
tmp = tempfile.mkdtemp()
M.STORE = os.path.join(tmp, "never_live_match.json")
D.STORE = os.path.join(tmp, "never_live_dispatch.json")
M.LOG, D.LOG, M.CALLS_LOG = (os.path.join(tmp, x) for x in ("m.log", "d.log", "c.log"))
ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)
S = os.path.join(tmp, "m.json"); DS = S + ".dispatch"
now = 1_800_000_000.0
def prof(k, **kw):
    return dict({"id": k, "url": k, "state": "open", "privacy": "ok", "route": {"route": "external"}}, **kw)
def build(d):
    for k in ("d1", "d2"):
        d["profiles"][k] = prof(k, side="demand", src="fb", url="fb:" + k, fresh="hot", posted=now, found=now, first=now,
                                read={"service": "box braids", "urgency": "soon", "amount": 80, "currency": "EUR"})
    d["profiles"]["s1"] = prof("s1", side="supply", src="registry", url="supplier:one.test", verified=True,
                               read={"amount": 60, "currency": "EUR"})
    d["matches"]["d1~s1"] = {"id": "d1~s1", "demand": "d1", "supply": "s1", "fit": "strong", "approach": "provider",
                             "found": now - 100, "evidence": {"availability": "this week"}, "offered": now - 50,
                             "to": "provider", "channel": "form", "contact": "https://one.test/contact", "agenda": "demand:supplier_one_test"}
    d["matches"]["d2~s1"] = {"id": "d2~s1", "demand": "d2", "supply": "s1", "fit": "strong", "approach": "provider",
                             "found": now - 10, "evidence": {"availability": "this week"}}
M._mut(build, S)
door = lambda p: ("email", "a@one.test", "") if p["id"] == "s1" else None
D.round_(now, mpath=S, path=DS, opps={}, door=door, fb={"clients": {}, "props": {}})
AG = []
def NOAG(q, v, t):
    AG.append(q.get("url")); return "demand:x%d" % len(AG), "lead_act", "added"
M.door = lambda p, leads=None: ("email", "a@one.test", "") if p.get("id") == "s1" else None   # synthetic door, no registry
M.offer_round(now, S, leads={}, to_income=NOAG, opps={}, suppliers={"one.test": {"status": "verified"}, "threads": {"d1": {}, "d2": {}}, "orders": []})
m2 = M.load(S)["matches"]["d2~s1"]
check("first message to the business not sent -> the 2nd request waits (no 2nd first contact)",
      not m2.get("offered") and not AG and "has not gone out yet" in str(m2.get("skip")) and m2.get("skip_final") is False)
def sent(d):
    d["matches"]["d1~s1"].update(sent=now + 10)
    d["matches"]["d2~s1"].update(skip=None, checked=0)     # read fresh: only this rule's answer is under test
M._mut(sent, S)
D.round_(now + 900, mpath=S, path=DS, opps={}, door=door, fb={"clients": {}, "props": {}})
M.offer_round(now + 900, S, leads={}, to_income=NOAG, opps={}, suppliers={"one.test": {"status": "verified"}, "threads": {"d1": {}, "d2": {}}, "orders": []})
m2 = M.load(S)["matches"]["d2~s1"]
check("once the first is sent, the 2nd request is its own item in that conversation (offered, #r= url)",
      m2.get("offered") and any("#r=d2" in str(u) for u in AG) and "has not gone out yet" not in str(m2.get("skip")))
# the dispatcher's unsent window passes while it waits: the customer moves on, the request is NOT lost for this business
S2 = os.path.join(tmp, "m2.json"); DS2 = S2 + ".dispatch"; AG.clear()
M._mut(build, S2)
D.round_(now, mpath=S2, path=DS2, opps={}, door=door, fb={"clients": {}, "props": {}})
M.offer_round(now, S2, leads={}, to_income=NOAG, opps={}, suppliers={"one.test": {"status": "verified"}, "threads": {"d1": {}, "d2": {}}, "orders": []})
check("the waiting match names what it waits behind", M.load(S2)["matches"]["d2~s1"].get("behind") == "d1~s1")
D.round_(now + 2 * 3600, mpath=S2, path=DS2, opps={}, door=door, fb={"clients": {}, "props": {}})
tr = D.load(DS2)["demands"]["d2"].get("tried") or {}
check("unsent window passed -> recorded as business_busy (not a plain no-show)", (tr.get("d2~s1") or {}).get("out") == "business_busy")
M._mut(lambda d: d["matches"]["d1~s1"].update(sent=now + 2 * 3600), S2)
D.round_(now + 2 * 3600 + 60, mpath=S2, path=DS2, opps={}, door=door, fb={"clients": {}, "props": {}})
st = D.load(DS2)["demands"]["d2"]
check("first message sent -> this provider is back for the 2nd customer (head again)", "d2~s1" not in (st.get("tried") or {})
      and (st.get("head") or {}).get("match") == "d2~s1")
print("%d ok, %d failed" % (ok, fail)); sys.exit(1 if fail else 0)
