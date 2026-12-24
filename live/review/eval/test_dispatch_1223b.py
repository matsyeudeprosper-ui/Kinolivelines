"""12-23 b (owner 9 corrections, second part): pt 5 contact checks through the teammates for providers with no permitted door,
a new contact claim read again at source, pt 8 review fixes (providers found FOR a live request are read, a request whose page
cannot be read still gets its context check, a request his check judged not real is never 'recruiting').
Synthetic data, temp stores, no model, no web, never the live books."""
import os, sys, tempfile, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_match as M
import kino_dispatch as D
import kino_suppliers as KS
tmp = tempfile.mkdtemp()
M.STORE = os.path.join(tmp, "never_live_match.json")
D.STORE = os.path.join(tmp, "never_live_dispatch.json")
KS.STORE = os.path.join(tmp, "never_live_suppliers.json")
M.LOG, D.LOG, M.CALLS_LOG, KS.LOG = (os.path.join(tmp, x) for x in ("m.log", "d.log", "c.log", "s.log"))

ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)

S = os.path.join(tmp, "m.json")
SP = os.path.join(tmp, "sup.json")
now = 1_800_000_000.0

def prof(k, **kw):
    return dict({"id": k, "url": k, "state": "open", "privacy": "ok", "route": {"route": "external"}}, **kw)

SUP = {"salon.test/a": {"id": "salon.test/a", "name": "Salon A", "website": "https://salon.test/a", "status": "verified",
                        "leads": ["https://req.test/1"]},
       "mail.test": {"id": "mail.test", "name": "Mail firm", "website": "https://mail.test", "status": "verified",
                     "leads": ["https://req.test/1"]}}

def build(d):
    d["profiles"].update({
        "dem": prof("dem", side="demand", src="lead", url="https://req.test/1", fresh="hot", posted=now, found=now,
                    read={"service": "wig install", "urgency": "now", "city": "Paris", "country": "FR"}),
        "nodoor": prof("nodoor", side="supply", src="registry", url="supplier:salon.test/a", verified=True),
        "hasdoor": prof("hasdoor", side="supply", src="registry", url="supplier:mail.test", verified=True,
                        contact={"channel": "email", "detail": "x@mail.test"}, approach={"ok": True}),
        M.pid("supplier:salon.test/a"): dict(prof(M.pid("supplier:salon.test/a"), side="supply", src="registry",
                            url="supplier:salon.test/a"), state="unread", privacy=None)})
    d["matches"]["dem~nodoor"] = {"id": "dem~nodoor", "demand": "dem", "supply": "nodoor", "fit": "strong", "found": now}
    d["matches"]["dem~hasdoor"] = {"id": "dem~hasdoor", "demand": "dem", "supply": "hasdoor", "fit": "good", "found": now - 1}
M._mut(build, S)

# --- pt 5: the contact check goes to a teammate, bounded and never twice in 72 h
check("door(): a registry provider with no email door has none", M.door(M.load(S)["profiles"]["nodoor"]) is None)
sent = []
post = lambda to, subj, body, lead, t: sent.append((to, subj, body)) or "msg-%d" % len(sent)
out = M.door_round(now, S, post=post, live={"dem"}, suppliers=SUP)
check("pt 5: one contact check for the provider with no door", out == [("salon.test/a", "muse")] or out == [("salon.test/a", "dot")])
check("pt 5: none for the provider that already has a door", all(o[0] != "mail.test" for o in out))
check("pt 5: the brief asks for the channel the business itself invites, never guessed",
      sent and "ITSELF invites" in sent[0][2] and "no guessed" in sent[0][2])
check("pt 5: the brief says nothing is sent by the teammate", sent and "Nothing is sent to them by you" in sent[0][2])
a = M.load(S)["asks"].get("door|salon.test/a") or {}
check("pt 5: the ask is recorded with its website", a.get("door") == "salon.test/a" and a.get("website") == "https://salon.test/a")
check("pt 5: no second ask within 72 h", M.door_round(now + 3600, S, post=post, live={"dem"}, suppliers=SUP) == [])
check("pt 5: a request not in progress gets no ask", M.door_round(now + 80 * 3600, S, post=post, live=set(), suppliers=SUP) == [])
check("pt 5: after 72 h it may be asked again", len(M.door_round(now + 80 * 3600, S, post=post, live={"dem"}, suppliers=SUP)) == 1)
M.DOOR_ASK_MAX, _mx = 0, M.DOOR_ASK_MAX
check("pt 5: the day's cap holds", M.door_round(now + 200 * 3600, S, post=post, live={"dem"}, suppliers=SUP) == [])
M.DOOR_ASK_MAX = _mx

# --- pt 5: a teammate's contact claim -> read again at source, soon (never a door by itself)
KS.add({"name": "Salon A", "website": "https://salon.test/a"}, by="kino", now=now, path=SP)
SID = list(KS.load(SP)["suppliers"])[0]
KS._mut(lambda d: d["suppliers"][SID].update(status="verified", verified_at=now, tried_at=now, approach={"ok": False}, route={"type": "true_supplier"}), SP)
check("_due: a verified record is not re-read before its time", not KS._due(KS.load(SP)["suppliers"][SID], now + 700))
KS.add({"name": "Salon A", "website": "https://salon.test/a",
        "contact": {"channel": "booking page", "url": "https://salon.test/a/book"}}, by="muse", now=now + 60, path=SP)
s = KS.load(SP)["suppliers"][SID]
check("pt 5: a new contact claim marks the record for a new look", s.get("recheck") == now + 60)
check("pt 5: the claim is stored as a claim, the door stays shut until his check", s["claims"]["muse"]["contact"]["url"].endswith("/book")
      and s["approach"] == {"ok": False})
check("pt 5: it is due for his check 10 min later", KS._due(s, now + 700))
KS.add({"name": "Salon A", "website": "https://salon.test/a",
        "contact": {"channel": "booking page", "url": "https://salon.test/a/book"}}, by="muse", now=now + 900, path=SP)
check("pt 5: the same claim again does not move the recheck", KS.load(SP)["suppliers"][SID]["recheck"] == now + 60)
src = open(KS.__file__, encoding="utf-8").read()
check("verify_one clears the recheck mark", 'x.pop("recheck", None)' in src)

# --- pt 5: answers_round files a door answer as a claim, not as a new demand-side profile
msrc = open(M.__file__, encoding="utf-8").read()
check("answers_round: a door answer goes to the registry as a claim", 'if a.get("door"):' in msrc
      and 'not a.get("door")' in msrc)

# --- pt 8: providers found FOR a request in progress are read in the live lane
fs = M._found_for(M.load(S), {"dem"}, suppliers=SUP)
check("pt 8: an unread provider found for a live request is picked for reading", M.pid("supplier:salon.test/a") in fs)
check("pt 8: one already read and checked is not", "hasdoor" not in fs)
check("pt 8: a test store with no registry passed reads nothing live", M._found_for(M.load(S), {"dem"}, S) == set())

check("pt 8: a Facebook request and its search lead are the same post",
      M.same_keys("fb:fb-x1-post-1642854307594972") & M.same_keys("https://facebook.com/groups/9/permalink/1642854307594972/"))
check("pt 8: two different posts never compare equal",
      not (M.same_keys("fb:fb-x1-post-1642854307594972") & M.same_keys("https://facebook.com/groups/9/permalink/1642854307594973/")))
fbS = {"salon.test/b": {"id": "salon.test/b", "status": "verified", "leads": ["https://facebook.com/groups/9/permalink/5550001112/"]}}
def b3(d):
    d["profiles"]["fbdem"] = prof("fbdem", side="demand", src="fb", url="fb:fb-x1-post-5550001112")
    k = M.pid("supplier:salon.test/b")
    d["profiles"][k] = dict(prof(k, side="supply", src="registry", url="supplier:salon.test/b"), state="unread", privacy=None)
M._mut(b3, S)
check("pt 8: a salon found for a Facebook request is read for it (was: never, two names)",
      M.pid("supplier:salon.test/b") in M._found_for(M.load(S), {"fbdem"}, suppliers=fbS))

# --- pt 8: a page that cannot be read still gets the context check
seen = []
def brain(system, user, model):
    seen.append(user)
    return [{"i": 1, "genuine_buyer": True, "still_open": True, "contact_ok": True, "open_to_paid": True, "why": "clear brief"}]
leads = {"https://req.test/1": {"url": "https://req.test/1", "where": "web", "who": "someone", "text": "need a dev"}}
n = M.check_requests([{"url": "https://req.test/1"}], leads, now, brain, context=lambda r: None, save=False)
check("pt 8: unreadable page -> still checked (was: silently never)", n == 1 and leads["https://req.test/1"]["ctx"]["genuine_buyer"])
check("pt 8: the check is told the surroundings could not be read", seen and "could not be read" in seen[0])

# --- pt 8: a request his own check judged not real is not 'recruiting'
def b2(d):
    d["profiles"]["joke"] = prof("joke", side="demand", src="lead", url="https://req.test/joke", posted=now, found=now,
                                 matched_at=now, last_match={"n": 0}, read={"service": "duvet"})
    d["profiles"]["real"] = prof("real", side="demand", src="lead", url="https://req.test/real", posted=now, found=now,
                                 matched_at=now, last_match={"n": 0}, read={"service": "site"})
M._mut(b2, S)
book = {"https://req.test/joke": {"posted": now, "ctx": {"genuine_buyer": False, "still_open": True, "contact_ok": False}},
        "https://req.test/1": {"posted": now, "ctx": {"genuine_buyer": True, "still_open": True, "contact_ok": True}},
        "https://req.test/real": {"posted": now, "ctx": {"genuine_buyer": True, "still_open": True, "contact_ok": True}}}
DS = S + ".dispatch"
D.round_(now, mpath=S, path=DS, opps={}, leads=book, door=lambda p: None, fb={"clients": {}, "props": {}},
         withdraw=lambda *a: None)
st = D.load(DS)["demands"]
check("pt 8: a joke / contact-not-welcome request -> not_real, with why", st.get("joke", {}).get("state") == "not_real"
      and st["joke"].get("why"))
check("pt 8: a real request with nobody yet stays recruiting", st.get("real", {}).get("state") == "recruiting")
mt = D.metrics(mpath=S, path=DS, deals={}, fb={"clients": {}, "props": {}}, now=now)
check("pt 9: not-real requests are counted apart from recruiting", mt.get("not_real_requests") == 1
      and mt.get("recruiting_requests", 0) >= 1 and "joke" not in D.recruiting(DS))

print("\n%d passed, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
