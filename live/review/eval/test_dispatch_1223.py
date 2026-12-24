"""12-23 dispatcher (owner 9 points): Free plan agreements in writing, one provider first with an urgency deadline, the next
one on a no / no answer, recruiting when nobody is left, mandates = a short first-offer window (exclusive only when signed),
the Facebook introduction path, in-progress calls never frozen by the matchmaking share, real numbers.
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

S = os.path.join(tmp, "m.json")
DS = S + ".dispatch"          # the dispatcher store offer_round uses for a test match store
now = 1_800_000_000.0
FB = {"clients": {}, "props": {}}

def prof(k, **kw):
    return dict({"id": k, "url": k, "state": "open", "privacy": "ok", "route": {"route": "external"}}, **kw)

def build(d):
    d["profiles"].update({
        "dem": prof("dem", side="demand", src="fb", url="fb:e1", fresh="hot", posted=now, found=now, first=now, read={"service": "box braids", "urgency": "soon",
                                                                      "amount": 80, "currency": "EUR"}),
        "s1": prof("s1", side="supply", src="registry", url="supplier:one.test", verified=True, read={"amount": 60, "currency": "EUR"}),
        "s2": prof("s2", side="supply", src="registry", url="supplier:two.test", verified=True, read={"amount": 120, "currency": "EUR"}),
        "s3": prof("s3", side="supply", src="registry", url="supplier:three.test", read={}),
        "s4": prof("s4", side="supply", src="registry", url="supplier:nodoor.test", read={})})
    for i, (s, fit, av) in enumerate((("s1", "good", "open on Saturdays"), ("s2", "strong", "this week"),
                                      ("s3", "strong", ""), ("s4", "strong", "today"))):
        d["matches"]["dem~" + s] = {"id": "dem~" + s, "demand": "dem", "supply": s, "fit": fit, "approach": "provider",
                                    "found": now - i, "evidence": {"availability": av}}
M._mut(build, S)
DOORS = {"s1": "a@one.test", "s2": "b@two.test", "s3": "c@three.test"}
door = lambda p: ("email", DOORS[p["id"]], "") if p["id"] in DOORS else None

# --- pt 1: the Free plan, agreed in writing
check("agree: no terms -> refused", D.agree("supplier:one.test", "", "mail 12-23", path=DS) != "")
check("agree: a percent fee without its amount -> refused", D.agree("supplier:one.test", "ok", "mail", "percent", 0, path=DS) != "")
check("agree: fixed fee without currency -> refused", D.agree("supplier:one.test", "ok", "mail", "fixed", 5, path=DS) != "")
check("agree: written terms + evidence -> on the Free plan", D.agree("supplier:one.test", "\"ok, 10% when a booking is done\"",
      "their mail 12-23", "percent", 10, now=now, path=DS,
      suppliers={"one.test": {"regulated": {"profession": "", "referral_fee": "unknown"}}}) == "")
a = D.load(DS)["agreements"]["supplier:one.test"]
check("agreement: no subscription, fee only on a completed booking", a["subscription"] is False and a["plan"] == "free"
      and a["fee"]["due"] == "on_completed_booking")
check("FREE_PLAN text says no subscription", "no subscription" in D.FREE_PLAN.lower())

# --- pt 5: the order - suitability, availability, quality, price, reliability; fairness only after
R = D.round_(now, mpath=S, path=DS, opps={}, door=door, fb=FB)
st = D.load(DS)["demands"]["dem"]
Mx = M.load(S)["matches"]
check("one provider has it first: strong fit + availability shown (s2)", st["head"]["match"] == "dem~s2")
check("the others with a door wait their turn (queued)", Mx["dem~s1"].get("queued") and Mx["dem~s3"].get("queued"))
check("a provider with no permitted door is never queued nor offered", not Mx["dem~s4"].get("queued"))
check("state ready until the offer goes out", st["state"] == "ready")
rk = lambda s, fit, av, rec, ag: D.rank_key({"fit": fit, "evidence": {"availability": av}}, {"read": {}}, {"url": s}, ag, rec)
z = {"offers": 0, "yes": 0, "no": 0, "week": 0}
check("fairness is only a tie-break: a busier provider with a better fit still comes first",
      rk("a", "strong", "x", dict(z, week=9), {}) < rk("b", "good", "x", z, {}))
check("between equal providers, fewer recent offers first", rk("a", "good", "x", dict(z, week=1), {}) < rk("b", "good", "x", dict(z, week=5), {}))
check("reliability counts before fairness", rk("a", "good", "x", dict(z, yes=3, week=9), {}) < rk("b", "good", "x", dict(z, no=3), {}))

# queued offers never go on his agenda (offer_round's ready check)
src = open(M.__file__, encoding="utf-8").read()
ready = src[src.index("    def ready(m):"):src.index("    def ready(m):") + 900]
check("offer_round: a queued offer is not ready", 'm.get("queued")' in ready)

# --- pt 4: the deadline by urgency, then the next provider
# 12-23 b (owner pt 1): on his agenda is NOT delivered - no answer clock, a short unsent window by urgency
M._mut(lambda d: d["matches"]["dem~s2"].update(offered=now + 60, to="provider", agenda="opp-x"), S)
D.round_(now + 120, mpath=S, path=DS, opps={}, door=door, fb=FB)
st = D.load(DS)["demands"]["dem"]
check("pt 1: queued on his agenda, not delivered -> no answer deadline yet", st["state"] == "queued" and not st["head"].get("due"))
M._mut(lambda d: d["matches"]["dem~s2"].update(sent=now + 900), S)
D.round_(now + 960, mpath=S, path=DS, opps={}, door=door, fb=FB)
st = D.load(DS)["demands"]["dem"]
check("pt 1: the answer time (urgency soon, 4 h) runs from the DELIVERED message", st["state"] == "offered"
      and st["head"]["due"] == now + 900 + 4 * 3600)
D.round_(now + 900 + 4 * 3600 + 1, mpath=S, path=DS, opps={}, door=door, fb=FB)
st = D.load(DS)["demands"]["dem"]
Mx = M.load(S)["matches"]
check("no answer by the deadline -> the next provider has it", st["tried"]["dem~s2"]["out"] == "no_answer" and st["head"]["match"] != "dem~s2")
check("the next one is released from the queue", not Mx[st["head"]["match"]].get("queued"))
nxt = st["head"]["match"]

# a decline recorded by Kino -> next at once
check("answer: needs evidence", D.answer(nxt, "declined", "", path=DS) != "")
check("answer: only the provider who has it", D.answer("dem~s4", "declined", "x", path=DS) != "")
M._mut(lambda d: d["matches"][nxt].update(offered=now + 5 * 3600, sent=now + 5 * 3600, to="provider", agenda="opp-y"), S)
D.round_(now + 5 * 3600 + 10, mpath=S, path=DS, opps={}, door=door, fb=FB)
check("answer: declined recorded", D.answer(nxt, "declined", "\"fully booked this month\"", now=now + 5 * 3600 + 20, path=DS) == "")
D.round_(now + 5 * 3600 + 30, mpath=S, path=DS, opps={}, door=door, fb=FB)
st = D.load(DS)["demands"]["dem"]
check("a decline -> immediately the next one", st["tried"][nxt]["out"] == "declined" and st["head"].get("match") not in ("dem~s2", nxt))
last = st["head"]["match"]

# a head whose offer never goes out does not block the others forever
M._mut(lambda d: d["matches"][last].update(skip_final=True), S)
D.round_(now + 5 * 3600 + 60, mpath=S, path=DS, opps={}, door=door, fb=FB)
st = D.load(DS)["demands"]["dem"]
check("an offer that can never go out -> tried as not_sent", st["tried"][last]["out"] == "not_sent")

# --- pt 2: nobody left -> recruiting
check("everyone tried -> the request is recruiting (provider acquisition)", st["state"] == "recruiting" and "dem" in D.recruiting(DS))
src_ask = src[src.index("def ask_round("):src.index("def ask_round(") + 2500]
check("ask_round: a recruiting request is searched even with old matches", "p[\"id\"] not in rec" in src_ask)
check("ask_round: asks for Free plan providers with a public enquiry route", "Free plan" in src[src.index("def ask_round("):])
src_h = src[src.index("def hunt_round("):src.index("def hunt_round(") + 2500]
check("hunt_round: a recruiting request is hunted again sooner", "HUNT_AGAIN_S / 4 if r_" in src_h)

# a request matched with nobody at all is recruiting too
M._mut(lambda d: d["profiles"].update(lone=prof("lone", side="demand", src="lead", matched_at=now, last_match={"n": 0},
                                                 read={"urgency": "now"})), S)
D.round_(now + 6 * 3600, mpath=S, path=DS, opps={}, door=door, fb=FB)
check("no provider at all -> recruiting", "lone" in D.recruiting(DS))

# --- pt 3: mandates = a short first-offer window, exclusive only when signed
M._mut(lambda d: d["profiles"].update(md=prof("md", side="demand", src="fb", url="fb:e2", read={"urgency": "now"},
                                               mandate={"member": "kabc", "since": now})), S)
FB2 = {"clients": {}, "props": {}}
D.round_(now + 1800, mpath=S, path=DS, opps={}, door=door, fb=FB2)
check("mandate inside its window (urgency now = 1 h) stays", M.load(S)["profiles"]["md"].get("mandate"))
D.round_(now + 3601, mpath=S, path=DS, opps={}, door=door, fb=FB2)
p = M.load(S)["profiles"]["md"]
check("window over -> the request joins the pool", not p.get("mandate") and p["mandate_lapsed"]["why"].startswith("first-offer"))
check("a lapsed mandate is never revived by the same source", M._carry_mandate(p, {"member": "kabc"}, now + 4000) is None)
check("the same mandate keeps the time it began", M._carry_mandate({"mandate": {"member": "kz", "since": 5.0}},
                                                                    {"member": "kz"}, now)["since"] == 5.0)
check("a new mandate starts its window now", M._carry_mandate({}, {"member": "kq"}, now)["since"] == now)
M._mut(lambda d: d["profiles"].update(mx=prof("mx", side="demand", src="fb", url="fb:e3", read={"urgency": "now"},
                                               mandate={"url": "supplier:excl.test", "since": now - 99999})), S)
D.agree("supplier:excl.test", "\"we take all your Paris requests, exclusive\"", "signed mail", exclusive=True, now=now, path=DS)
D.round_(now + 3 * 3600, mpath=S, path=DS, opps={}, door=door, fb=FB2)
check("a signed exclusivity is respected", M.load(S)["profiles"]["mx"].get("mandate"))
M._mut(lambda d: d["profiles"].update(mn=prof("mn", side="demand", src="fb", url="fb:e4", read={"urgency": "flexible"},
                                               mandate={"member": "kn", "since": now})), S)
D.round_(now + 60, mpath=S, path=DS, opps={}, door=door, fb={"clients": {}, "props": {"e4": {"status": "no"}}})
check("the member said no -> the pool at once", not M.load(S)["profiles"]["mn"].get("mandate"))

# --- pt 6: the Facebook path - a confirmed provider reaches the poster through his order to Muse
def acc(d):
    d["matches"]["dem~s1"].update(provider_ok=now)
    d["matches"]["dem~s1-c"] = {"id": "dem~s1-c", "demand": "dem", "supply": "s1", "fit": "good", "approach": "customer",
                                "after_provider": "dem~s1", "found": now, "evidence": {}}
M._mut(acc, S)
D.round_(now + 7 * 3600, mpath=S, path=DS, opps={}, door=door, fb=FB)
check("a provider said yes -> the request is accepted", D.load(DS)["demands"]["dem"]["state"] == "accepted")
# pt 3: a yes to the work is not a yes to the terms - without the written agreement, no introduction
D.withdraw("supplier:one.test", "test: not agreed yet", now=now, path=DS)
NOAG = lambda *a: (_ for _ in ()).throw(AssertionError("no agenda"))
done = M.offer_round(now + 7 * 3600, S, leads={}, to_income=NOAG, opps={}, suppliers={"one.test": {"status": "verified"}})
check("pt 3: provider said yes but no written agreement -> the customer is NOT introduced", "dem~s1-c" not in done
      and "written agreement" in str(M.load(S)["matches"]["dem~s1-c"].get("skip")) and M.fb_intros_pending(S) == {})
D.agree("supplier:one.test", "\"ok, 10% when a booking is done\"", "their mail 12-23", "percent", 10, now=now, path=DS, suppliers={"one.test": {"regulated": {"profession": "", "referral_fee": "unknown"}}})
done = M.offer_round(now + 7 * 3600, S, leads={}, to_income=NOAG,
                     opps={}, suppliers={"one.test": {"status": "verified"}, "threads": {"e1": {}}, "orders": []})
m = M.load(S)["matches"]["dem~s1-c"]
check("offer_round: the Facebook poster gets an introduction order (not 'no door')", "dem~s1-c" in done
      and m.get("channel") == "fb_order" and m["fb_intro"]["entry"] == "e1")
pend = M.fb_intros_pending(S)
check("kino_fb sees it pending with the provider's confirmed facts", "e1" in pend and pend["e1"][0] == "dem~s1-c"
      and "PROVIDER CONFIRMED" in pend["e1"][1])
check("the note forbids naming teammates and private numbers", "never mention teammates" in pend["e1"][1].lower()
      and "never a private number" in pend["e1"][1])
check("once given to kino_fb it is not pending again", M.fb_intros_pending(S, done={"dem~s1-c"}) == {})
fbsrc = open(os.path.join(os.path.dirname(M.__file__), "kino_fb.py"), encoding="utf-8").read()
check("kino_fb: the introduction goes through his own decision (_decide note), not a fixed text", "+ (\"\\n\\n\" + intro[1] if intro else \"\")" in fbsrc)
check("kino_fb: his decision on it is recorded once (no repeat calls)", "his decision on the introduction is final" in fbsrc)

# --- pt 7: calls for requests in progress are booked like answering leads, never the matchmaking share
import kino_spend_guard as G
check("lane: in-progress matching -> leads share", G.lane_of("kino_match:_ask_live") == "leads")
check("lane: new profiles stay on matchmaking", G.lane_of("kino_match:_ask") == "demand")
check("total ceiling unchanged", G.DEFAULT_CEILINGS.get("total_usd_day") == 80)
M._mut(lambda d: d["profiles"].update(
    hot=prof("hot", side="demand", src="fb", url="fb:e9", fresh="hot", posted=now, hunt={"t": now - 3600, "tries": 1}),
    cold=prof("cold", side="demand", src="fb", url="fb:e8", fresh="hot", posted=now)), S)
M.outside_ok, _oo = (lambda p: True), M.outside_ok
ids = M.committed_ids(M.load(S), now)
M.outside_ok = _oo
check("in progress (his search started) -> kept moving", "hot" in ids)
check("never touched -> waits for the share like any new profile", "cold" not in ids)
rb = src[src.index("def _round_bg("):]
rb = rb[:rb.index("\ndef ")]
check("_round_bg: the pause branch and the tight branch both run the live round", rb.count("_live_round(") == 2)
check("_round_bg: the dispatcher runs before every offer round", rb.count("_dispatch(now, path, R)") >= 2)
check("live scope keeps the reserved calls open", 'sc[0] in ("fast", "live")' in src[src.index("def _calls_left"):][:400])

# --- pt 9: the real numbers
mt = D.metrics(S, DS, deals={"x": {"mode": "matchmaking", "steps": {"buyer_agreed": {}, "delivered": {},
                                                                     "settled": {"amount": 8, "currency": "EUR"}}}},
               fb={"clients": {}, "intros": {"dem~s1-c": {"sent": now}}}, now=now)
check("metrics: acceptances, declines, no answers counted", mt["accepted_requests"] == 1 and mt["provider_declines"] >= 1
      and mt["provider_no_answer"] == 1)
check("metrics: bookings, completions, revenue from the deal book", mt["bookings"] == 1 and mt["completions"] == 1
      and mt["revenue_settled"] == {"EUR": 8.0})
check("metrics: a Facebook introduction counts once Muse logged it", mt["introductions"] >= 1)
check("metrics: mandates lapsed counted", mt["mandates_lapsed"] >= 2)
check("metrics: Free plan providers on record (written agreements)", mt["provider_agreements"] == 2)

# withdrawal
check("withdraw: off the plan", D.withdraw("supplier:one.test", "asked to stop", path=DS) == "" and
      "supplier:one.test" not in D.agreements(DS))
check("work action text documents the ops", "dispatch_answer" in open(os.path.join(os.path.dirname(M.__file__), "kino_work.py"),
                                                                   encoding="utf-8").read())
print("\n%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
