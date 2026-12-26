"""12-22 night (owner pt 5 + audit gaps 1-5): the commercial journey after the first message - synthetic data, temp stores,
never the live books"""
import os, sys, tempfile, time, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
__import__("kino_source_registry").__dict__.update(STORE=__import__("os").path.join(__import__("tempfile").mkdtemp(), "sr.json"), LOG=__import__("os").path.join(__import__("tempfile").gettempdir(), "kino_sr_test.log"))   # 12-26: never the live source register
import kino_match as M, kino_agenda as KA, kino_income as KI, kino_register as KR, kino_brokerage as KB
M.STORE = os.path.join(tempfile.mkdtemp(), "never_live.json")   # 12-23: a call that forgets its path must never reach the live store
_oo = M.outside_ok   # 12-23: these tests cover OUTSIDE matching - an undecided request counts as outside here (test_route_1223 covers the route gate)
M.outside_ok = lambda p: _oo(p) or not (p or {}).get("route")
ok = fail = 0
def check(name, cond):
    global ok, fail
    if cond: ok += 1; print("ok   ", name)
    else: fail += 1; print("FAIL ", name)

now = time.time()
D = 86400
mt = {"role": "provider", "other": "a café owner who needs a logo", "other_url": "https://bsky.test/cafe", "earn": "10% referral, agreed first"}
OPPS = {
  "o_ans": {"title": "Logo studio", "status": "answered", "src": "match", "extra": {"contact": "studio@x.test", "match": mt}},
  "o_quiet": {"title": "Web dev", "status": "applied", "applied": now - 5 * D, "src": "match", "extra": {"contact": "dev@x.test", "match": mt}},
  "o_fresh": {"title": "Painter", "status": "applied", "applied": now - 1 * D, "src": "match", "extra": {"contact": "paint@x.test", "match": mt}},
  "o_done": {"title": "Printer", "status": "applied", "applied": now - 9 * D, "src": "match", "extra": {"contact": "print@x.test", "match": mt}},
}
T = {"studio@x.test": (now - 3600, now - 2 * D), "dev@x.test": (0.0, now - 5 * D), "print@x.test": (0.0, now - 4 * D)}
KA._turns = lambda: T
KR.warm = lambda *a, **k: []
KR._deals = lambda: {"deals": []}
KI._j = lambda: {"opps": OPPS}
KI.owner_leads = lambda n=5: []
KB.board = lambda path=None, now=None: [{"id": "deal-1", "lead": "o_ans", "mode": "matchmaking", "method": "coordination_fee",
                                         "status": "open", "days": 4.0, "next": KB.NEXT["open"]}]
rows, blind = KA.items(now)
by = {r["key"]: r for r in rows}
a = by.get("lead:o_ans") or {}
check("answer to a matchmaking offer: matchmaking steps, not the direct-service text", "matchmaking" in a.get("what", "") and "deal op open" in a.get("next", ""))
check("... the deal is tied to this agenda item and the other side is named", '"o_ans"' in a.get("next", "") and "café owner" in a.get("why", ""))
check("... provider answers -> first step provider_confirmed; no promise before it", "provider_confirmed" in a.get("next", "") and "never promise" in a.get("next", ""))
check("silent matchmaking letter after 4 days -> one follow-up", (by.get("lead:o_quiet") or {}).get("kind") == "follow")
check("... not before 4 days", "lead:o_fresh" not in by)
check("... once: his own later letter means it was done", "lead:o_done" not in by)
dr = by.get("deal:deal-1") or {}
check("open deal on his agenda with its next step", dr.get("act") and "provider_confirmed" in dr.get("next", "") and "no step" in dr.get("why", ""))

# ---- track: provider yes -> customer side offered; Whop payment -> settled
S = os.path.join(tempfile.mkdtemp(), "m.json")
dem = {"id": "pd", "url": "https://bsky.test/cafe", "side": "demand", "state": "open", "privacy": "ok"}
sup = {"id": "ps", "url": "https://studio.test", "side": "supply", "state": "open", "privacy": "ok"}
M._mut(lambda d: (d["profiles"].update({"pd": dem, "ps": sup}), d["matches"].update({"m1": {
    "id": "m1", "demand": "pd", "supply": "ps", "fit": "strong", "why": "logos", "earn": "10%", "evidence": {"capability": "portfolio"},
    "found": now - D, "offered": now - D, "to": "provider", "agenda": "o_ans", "sent": now - D}})), S)
deal = {"id": "deal-1", "lead": "o_ans", "steps": {"provider_confirmed": {"at": now, "evidence": "yes I can, 200 EUR"}}}
KB.whop_fee = lambda d, payments=None: {"gross": 0.0, "refunded": 0.0, "currency": ""}
M.track(now, S, opps={"o_ans": {"status": "answered"}}, deals={"deal-1": deal}, met={}, leads={})
d = M.load(S)
check("deal tied to the match by its agenda id", d["matches"]["m1"].get("deal") == "deal-1")
c = d["matches"].get("m1-c") or {}
check("provider confirmed -> the customer side gets its own offer", c.get("approach") == "customer" and c.get("after_provider") == "m1" and not c.get("offered"))
M.track(now + 60, S, opps={"o_ans": {"status": "answered"}}, deals={"deal-1": deal}, met={}, leads={})
check("... only once", sum(1 for k in M.load(S)["matches"] if k.startswith("m1-c")) == 1)
KB.whop_fee = lambda d, payments=None: {"gross": 20.0, "refunded": 0.0, "currency": "EUR"}
M.track(now + 120, S, opps={"o_ans": {"status": "answered"}}, deals={"deal-1": deal}, met={}, leads={})
st = M.load(S)["matches"]["m1"].get("settled") or {}
check("fee paid through his Whop link -> the match is settled with the amount", st.get("amount") == 20.0 and st.get("currency") == "EUR")
check("scoreboard counts the money received", (M.scoreboard(S).get("revenue_received") or {}).get("EUR") == 20.0)

# ---- geography (owner pt 4): an unknown country never hides a match; two local-only sides with no country stay apart
A = lambda c, r: {"read": {"country": c, "remote": r}}
check("unknown country + local provider: his matching judges the place", M._compatible(A("", "unknown"), A("FR", "no")))
check("same country still fits, different countries both local do not", M._compatible(A("FR", "no"), A("FR", "no")) and not M._compatible(A("FR", "no"), A("JP", "no")))
check("both local-only, both unknown: kept apart (research instead)", not M._compatible(A("", "no"), A("", "no")))

# ---- funnel (owner pts 1 + 7): every stage counted, the narrowest named, test store only
F = M.funnel(now + 200, S, opps={"o_ans": {"status": "answered"}}, deals={"deal-1": deal}, costs={})
check("funnel: every stage present", len(F["stages"]) == 9 and "5 reply" in F["stages"])
check("funnel: the paid deal shows as money received", F["stages"]["8 money received"]["out"] == 1)
check("funnel: the customer-side offer waits at eligibility, and is named", F["stages"]["3 eligibility + door (before any offer)"]["waiting"] >= 1 and F["bottleneck"])

# ---- a member's "I find you clients" card unanswered 2+ days -> one row on his agenda (temp store)
import kino_fb as KFb
FS = os.path.join(tempfile.mkdtemp(), "fb.json")
json.dump({"clients": {"m_a": {"consent": "asked", "card": "c1", "brief_t": now - 3 * D},
                       "m_b": {"consent": "asked", "card": "c2", "brief_t": now - 1 * D},
                       "m_c": {"consent": "yes", "card": "c3", "brief_t": now - 9 * D}}}, open(FS, "w"))
KFb.STORE = FS
keys = [r["key"] for r in KA.items(now)[0]]
check("unanswered client-finding offer after 2 days -> on his agenda; not before, not after a yes",
      "fbconsent:m_a" in keys and "fbconsent:m_b" not in keys and "fbconsent:m_c" not in keys)

# ---- his own web search for providers (owner pt 4) - fake search/ask/registry, temp store
H = os.path.join(tempfile.mkdtemp(), "h.json")
M._mut(lambda d: d["profiles"].update({
    "q1": {"id": "q1", "url": "https://bsky.test/q1", "side": "demand", "state": "open", "privacy": "ok", "fresh": "hot", "matched_at": now - 60,
           "last_match": {"n": 0}, "read": {"service": "wedding hair", "country": "FR", "city": "Lyon"}, "text": "need a hairdresser"},
    "q2": {"id": "q2", "url": "https://bsky.test/q2", "side": "demand", "state": "open", "privacy": "ok", "fresh": "hot", "matched_at": now - 60,
           "last_match": {"n": 2}, "read": {}},
    "q3": {"id": "q3", "url": "https://bsky.test/q3", "side": "demand", "state": "open", "privacy": "ok", "fresh": "", "matched_at": now - 60,
           "last_match": {"n": 0}, "read": {}}}), H)
calls, added = [], []
def fask(sy, u):
    calls.append(sy)
    if sy is M.HUNT_Q_SYS:
        return {"query": "coiffeuse mariage Lyon"}
    return {"picks": [{"name": "Salon A", "website": "https://salon-a.test", "services": "bridal hair", "why": "shows weddings"},
                      {"name": "Made up", "website": "https://not-in-results.test"}]}
fsearch = lambda q, n: [{"title": "Salon A", "url": "https://salon-a.test", "snippet": "coiffure mariage Lyon"}]
fadd = lambda rec, by, now: added.append(rec) or True
got = M.hunt_round(now, H, ask=fask, search=fsearch, add=fadd, leads={})
check("hunt: only a fresh request with nobody fitting is searched", got == ["q1"])
check("hunt: only results really returned by the search become candidates (no invented sites)",
      [r["website"] for r in added] == ["https://salon-a.test"] and added[0]["lead_id"] == "https://bsky.test/q1")
check("hunt: not again within a day", M.hunt_round(now + 60, H, ask=fask, search=fsearch, add=fadd, leads={}) == [])
check("hunt: at most twice per request", M.hunt_round(now + 2 * D, H, ask=fask, search=fsearch, add=fadd, leads={}) == ["q1"]
      and M.hunt_round(now + 4 * D, H, ask=fask, search=fsearch, add=fadd, leads={}) == [])
check("hunt: a test store never touches the real web", M.hunt_round(now + 9 * D, H) == [])
print("\n%d ok, %d failed" % (ok, fail))
