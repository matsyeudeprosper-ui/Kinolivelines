"""kino_match (12-22 matchmaking engine): both directions, synthetic posts in two languages, temp store, no model, no send."""
import json, os, sys, tempfile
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
M.LOG = os.path.join(tmp, "m.log")
now = 1_800_000_000.0
leads = {
 "https://bsky.test/cust-lyon": {"where": "bluesky", "who": "@ana.test", "text": "Je cherche une coiffeuse à domicile à Lyon samedi, budget 40 €", "posted": now - 3600, "found": now - 3500, "fresh": "hot", "lang": "fr",
     "klass": "rejected", "klass_why": "nothing he sells fits", "asks": True, "intent": "hire", "can_pay": "likely", "buyer": "person",
     "ctx": {"contact_ok": True, "still_open": True, "genuine_buyer": True}},
 "https://bsky.test/hair-lyon": {"where": "bluesky", "who": "@salon.test", "text": "Coiffeuse à domicile Lyon, nouvelles clientes bienvenues, écrivez-moi", "posted": now - 86400, "found": now - 86000, "fresh": "warm", "lang": "fr", "seller": True},
 "https://bsky.test/hair-nyc": {"where": "bluesky", "who": "@nyc.test", "text": "Mobile hairstylist in Brooklyn, booking now", "posted": now - 7200, "found": now - 7000, "fresh": "hot", "lang": "en", "seller": True},
 "https://bsky.test/spam": {"where": "bluesky", "who": "@x.test", "text": "click my app link", "posted": now - 600, "found": now - 500, "fresh": "hot", "seller": True},
 "https://bsky.test/old": {"where": "bluesky", "who": "@o.test", "text": "need a painter", "posted": now - 10 * 86400, "found": now - 10 * 86400, "fresh": "hot", "asks": True, "intent": "hire", "klass": "rejected", "klass_why": "nothing he sells fits"},
 "https://bsky.test/chat": {"where": "bluesky", "who": "@c.test", "text": "lovely weather", "posted": now - 600, "found": now - 500, "klass": "noncommercial"},
}
sup = {"edits-co": {"status": "verified", "name": "Edits Co", "services": "video editing", "coverage": "worldwide, remote", "contact": {"channel": "email", "detail": "hello@edits.test"}, "approach": {"ok": True, "quote": "Write to us for quotes"}, "verified_at": now - 86400, "first": now - 9 * 86400}}

# intake
n = M.intake(now, leads=leads, suppliers=sup, path=S)
P = M.load(S)["profiles"]
check("intake: 3 social posts + 1 verified supplier (old, chat skipped)", n == 5 and len(P) == 5)
check("side from his verdicts: customer=demand, sellers=supply", {p["url"]: p["side"] for p in P.values()}["https://bsky.test/cust-lyon"] == "demand"
      and P[M.pid("https://bsky.test/hair-lyon")]["side"] == "supply")
check("intake is idempotent", M.intake(now + 60, leads=leads, suppliers=sup, path=S) == 0)

# reading (his model, faked): hot first, spam read as not commercial
seen = []
def read_ask(sys_, user):
    seen.append(user)
    out = []
    for line in user.split("\n\n"):
        n0, txt = int(line.split(".")[0]), line
        if "coiffeuse à domicile à Lyon samedi" in txt:
            out.append({"n": n0, "commercial": True, "privacy": "ok", "side": "demand", "service": "home hairdresser", "sector": "hairdressing", "city": "Lyon", "country": "fr", "remote": "no", "amount": 40, "currency": "EUR", "urgency": "now", "contact_ok": True})
        elif "nouvelles clientes" in txt:
            out.append({"n": n0, "commercial": True, "privacy": "ok", "side": "supply", "service": "home hairdressing", "sector": "hairdressing", "city": "Lyon", "country": "FR", "remote": "no", "contact_ok": True, "reliability": "own page"})
        elif "Brooklyn" in txt:
            out.append({"n": n0, "commercial": True, "privacy": "ok", "side": "supply", "service": "mobile hairstylist", "sector": "hairdressing", "city": "New York", "country": "US", "remote": "no", "contact_ok": True})
        elif "Edits Co" in txt:
            out.append({"n": n0, "commercial": True, "privacy": "ok", "side": "supply", "service": "video editing", "sector": "video", "country": "", "remote": "yes"})
        else:
            out.append({"n": n0, "commercial": False, "side": "none"})
    return {"items": out}
M.read_round(now, read_ask, S)
P = M.load(S)["profiles"]
check("reading: 4 open, spam not commercial", sum(p["state"] == "open" for p in P.values()) == 4
      and P[M.pid("https://bsky.test/spam")]["state"] == "not_commercial")
check("country codes normalised", P[M.pid("https://bsky.test/cust-lyon")]["read"]["country"] == "FR")

# matching: the Lyon customer sees only compatible providers (Lyon + remote supplier), never Brooklyn
pools = {}
def match_ask(sys_, user):
    head, other = user.split("OTHER SIDE:")
    me = head.split("[")[1].split("]")[0]
    pools[me] = other
    lyon_sup, lyon_dem = M.pid("https://bsky.test/hair-lyon"), M.pid("https://bsky.test/cust-lyon")
    if me == lyon_dem:
        return {"matches": [{"id": lyon_sup, "fit": "strong", "why": "same trade, same city, home visits", "capability": "her post: home hairdressing",
                                 "place_ok": "both Lyon", "availability": "new clients welcome", "experience": "salon page"}, {"id": "ghost", "fit": "strong"}],
                "approach": "customer", "earn": "small coordination fee ~5 EUR from the customer, agreed first", "missing": ""}
    return {"matches": [], "approach": "none", "earn": "", "missing": "Brooklyn customers on local groups"}
out = dict(M.match_round(now, match_ask, S))
dem = M.pid("https://bsky.test/cust-lyon")
check("Lyon customer pool: Lyon provider + remote supplier, not Brooklyn", "home hairdressing" in pools[dem] and "Brooklyn" not in pools[dem])
check("a match is kept only with a real id from the pool", len(out[dem]["matches"]) == 1)
# 12-24 execution audit: a scraped provider is no longer matched from its own side (the requests' rematch covers it)
check("Brooklyn provider (scraped): no model call, not matched from its side", M.pid("https://bsky.test/hair-nyc") not in pools
      and M.pid("https://bsky.test/hair-nyc") not in out)
mt = M.load(S)["matches"]
check("one match recorded demand~supply", list(mt) == ["%s~%s" % (dem, M.pid("https://bsky.test/hair-lyon"))])
n_calls = len(pools)
M.match_round(now + 600, match_ask, S)
check("no rematch when the other side did not grow", len(pools) == n_calls and M.load(S)["calls"])

# offer: one agenda item, to the side he can reach, with the other side + fee rule; never twice
got = []
def to_income(p, v, t):
    got.append((p, v)); return "demand:x", "lead_act", 1.0
done = M.offer_round(now, S, leads=leads, to_income=to_income, suppliers=sup, opps={})
check("match -> one agenda item to the customer (approach customer)", len(done) == 1 and got[0][0]["url"] == "https://bsky.test/cust-lyon"
      and got[0][0]["channel"] == "bsky_reply")
check("agenda note carries the provider, the earning idea and the fee rule", "home hairdressing" in got[0][1]["why"]
      and "agreed in writing BEFORE" in got[0][1]["why"] and got[0][1]["service"] == "intermediary")
check("never offered twice", M.offer_round(now + 60, S, leads=leads, to_income=to_income, suppliers=sup, opps={}) == [] and len(got) == 1)

# the other direction: provider first, and a person already on his agenda is not offered again
M._mut(lambda d: d["matches"].update({"a~b": {"id": "a~b", "demand": dem, "supply": M.pid("https://bsky.test/hair-nyc"), "fit": "good",
        "approach": "provider", "found": now}}), S)
got.clear()
M.offer_round(now + 120, S, leads=leads, to_income=to_income, suppliers=sup, opps={})
# owner 12-22: a public pitch to a stranger provider stays blocked -> his public post is skipped, the customer side is used
check("approach provider, provider reachable only in public -> never pitched in public", not any(g[0]["url"] == "https://bsky.test/hair-nyc" for g in got))
# 12-23 (owner pt 1): that customer already has a live introduction -> this provider is an ALTERNATIVE in the same conversation
m_ab = M.load(S)["matches"]["a~b"]
# 12-23 eve (owner: channel-independent): that provider's own post invites contact, so he is now REACHABLE - the dispatcher
# queues him behind the provider who has this request first (one at a time), never a second message now
check("same customer already written to -> no second message, the new provider waits his turn", not got and
      (m_ab.get("alt_of") or "has this request first" in str(m_ab.get("queued") or "")))
check("first public comment rule (no price, no fee, no link) is in the note", "no price, no fee, no commission, no link" in M.FEE_RULE)
M._mut(lambda d: d["matches"].update({"c~d": {"id": "c~d", "demand": dem, "supply": M.pid("supplier:edits-co"), "fit": "good",
        "approach": "customer", "found": now}}), S)
got.clear()
M.offer_round(now + 180, S, leads=leads, to_income=to_income, suppliers=sup, opps={M._opp_id("https://bsky.test/cust-lyon"): {}})
m_cd = M.load(S)["matches"]["c~d"]
check("person already on his agenda: not a second item", not got and (m_cd.get("skip") == "already on his agenda"
      or "has this request first" in str(m_cd.get("queued") or "")))
# 12-23 (owner: initial contact != transaction): an item he could not do HIMSELF (lead_owner) never blocks an introduction
M._mut(lambda d: [m.update(cancelled={"t": now, "why": "test: the earlier introduction ended"}) for m in d["matches"].values()], S)
M._mut(lambda d: d["matches"].update({"c~e": {"id": "c~e", "demand": dem, "supply": M.pid("supplier:edits-co"), "fit": "good",
        "approach": "customer", "found": now}}), S)
got.clear()
M.offer_round(now + 240, S, leads=leads, to_income=to_income, suppliers=sup,
              opps={M._opp_id("https://bsky.test/cust-lyon"): {"status": "lead_owner"}})
check("his own 'needs a human' item does not block the match introduction", got and M.load(S)["matches"]["c~e"].get("skip") != "already on his agenda")
M._opted = lambda a: a == "stop@edits.test"           # never the live opt-out list
check("verified supplier door = its published email", M.door(M.load(S)["profiles"][M.pid("supplier:edits-co")]) [:2] == ("email", "hello@edits.test"))
_sp = M.load(S)["profiles"][M.pid("supplier:edits-co")]
check("owner pt 4: a published address whose page does not invite contact is no door", M.door(dict(_sp, approach={"ok": False})) is None
      and M.door({k: v for k, v in _sp.items() if k != "approach"}) is None)
check("owner pt 4: an address on the opt-out list is no door", M.door(dict(_sp, contact={"channel": "email", "detail": "stop@edits.test"})) is None)
ph = dict(M.load(S)["profiles"][M.pid("supplier:edits-co")], contact={"channel": "form", "detail": "the only email printed, support@youragency.com, is a placeholder"})
check("registry: an address merely mentioned in a note is never a door", M.door(ph) is None)
nodoor = dict(leads["https://bsky.test/cust-lyon"], ctx={}, where="web")
check("no permitted door -> None (no guessed contact)", M.door(M.load(S)["profiles"][dem], leads={"https://bsky.test/cust-lyon": nodoor}) is None)

# missing side -> a research request (deduplicated)
posts = []
def post(to, subj, body, lead, t):
    posts.append((to, subj, body)); return "kino-x-%d" % len(posts)
M.ask_round(now, S, post=post)
check("Brooklyn provider with nobody -> Muse asked to find customers there (local trade)", posts and posts[0][0] == "muse"
      and "CUSTOMERS" in posts[0][1] and "New York" in posts[0][1] and "nobody is contacted by you" in posts[0][2])
check("his own idea of where to look travels with the request", any("Brooklyn customers" in b for _, _, b in posts))
check("work at a distance -> Dot (web)", any(to == "dot" and "video editing" in s_ for to, s_, _ in posts))
k = len(posts)
M.ask_round(now + 60, S, post=post)
check("same what/where not asked twice in 48 h", len(posts) == k)

# tracking: pursued, deal, settled -> scoreboard and lessons
mid = list(M.load(S)["matches"])[0]
M._mut(lambda d: d["matches"][mid].update(agenda="demand:x"), S)
M.track(now + 900, S, opps={"demand:x": {"status": "applied", "applied": now + 800}},
        deals={"deal-1": {"id": "deal-1", "lead": "https://bsky.test/cust-lyon", "steps": {"settled": {"amount": 5, "currency": "EUR", "at": now + 850}}}})
sb = M.scoreboard(S, now + 900)
check("tracking: pursued + deal + settled revenue counted ONCE (one deal = one match)", sb["deals_confirmed"] == 1 and sb["revenue_received"].get("EUR") == 5
      and sb["sent"] >= 1)
check("lessons reach the next matching", "hairdressing/customer" in M._lessons(M.load(S)))
# 12-23 b (owner pt 6): the background stops HOT_CALLS_KEEP calls early - those are for the fast lanes only
check("daily call ceiling respected", M._calls_left(M.load(S), now) == M.CALLS_PER_DAY - M.HOT_CALLS_KEEP - M.load(S)["calls"][M._day(now)])
M._SCOPE.v = ("fast", set())
check("the fast lanes get the kept calls", M._calls_left(M.load(S), now) == M.CALLS_PER_DAY - M.load(S)["calls"][M._day(now)])
M._SCOPE.v = None
print("\n%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
