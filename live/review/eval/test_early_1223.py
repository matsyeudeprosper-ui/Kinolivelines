"""12-23 fast machine pt 4: a hot customer request whose matching found nobody gets ONE honest first conversation now
(no provider, price or date named); every offer gate applies; a provider found later joins that same conversation.
Synthetic data, temp stores, fake income - never the live books or the web."""
import os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_match as M
M.STORE = os.path.join(tempfile.mkdtemp(), "never_live.json")
ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)
tmp = tempfile.mkdtemp()
S = os.path.join(tmp, "m.json"); M.LOG = os.path.join(tmp, "m.log"); M.CALLS_LOG = os.path.join(tmp, "c.log")
now = time.time()
def lead(u, **k):
    r = {"where": "bluesky", "who": "@p.test", "text": "Looking for a piano tuner in Lyon next week, paid", "posted": now - 300,
         "found": now - 200, "fresh": "hot", "lang": "en", "klass": "rejected", "klass_why": "nothing he sells fits",
         "asks": True, "intent": "hire", "can_pay": "likely", "buyer": "person",
         "ctx": {"contact_ok": True, "still_open": True, "genuine_buyer": True}}
    r.update(k); return r
U = ["https://bsky.test/%d" % i for i in range(6)]
leads = {U[0]: lead(U[0]), U[1]: lead(U[1]), U[2]: lead(U[2], fresh="cold"), U[3]: lead(U[3]), U[4]: lead(U[4]),
         U[5]: lead(U[5], ctx={"contact_ok": False, "still_open": True, "genuine_buyer": True})}
M.intake(now, leads=leads, suppliers={}, path=S)
ids = [M.pid(u) for u in U]
def setp(fn):
    M._mut(lambda d: [fn(p) for p in d["profiles"].values()], S)
setp(lambda p: p.update(state="open", privacy="ok", read={"service": "piano tuning", "contact_ok": True, "city": "Lyon"},
                        route={"route": "external", "fp": p["fp"], "model": "referral"}, matched_at=now - 30,
                        last_match={"n": 0}))
M._mut(lambda d: d["profiles"][ids[1]].update(last_match={"n": 1}), S)          # a provider was found: the introduction goes
# 12-23 b (owner pt 2: contact first): only a provider really in play (a pending match) holds the first contact back
M._mut(lambda d: d["matches"].update({"mx": {"id": "mx", "demand": ids[1], "supply": "s1", "fit": "strong", "found": now}}), S)
M._mut(lambda d: d["profiles"][ids[3]].update(route={"route": "self", "fp": d["profiles"][ids[3]]["fp"]}), S)  # his own job
M._mut(lambda d: d["profiles"][ids[4]].update(mandate={"provider": "sX"}), S)    # a provider's mandated customer
sent = []
def to_income(p, v, t):
    sent.append((p, v)); return M._opp_id(p["url"]), "lead_act", 0
CF = sys.modules.get("kino_contact_find") or __import__("kino_contact_find")
CF.immediate = lambda r: None
done = M.early_round(now, S, leads=leads, to_income=to_income, opps={}, suppliers={})
check("the hot unmatched request gets its first contact now", done == [ids[0]] and len(sent) == 1)
check("not: matched (introduction first), cold, his own job, a mandate, a refused door",
      not set(done) & {ids[1], ids[2], ids[3], ids[4], ids[5]})
note = sent[0][1]["why"]
check("the note: nobody confirmed, no provider / price / date, the search goes on", "NO PROVIDER YET" in note
      and "promise nothing" in note and sent[0][1]["_klass"] == "match_customer")
check("an introduction-side item (its share of the day is protected)", sent[0][1]["_klass"].startswith("match_"))
P = M.load(S)["profiles"]
check("remembered on the profile", (P[ids[0]].get("early") or {}).get("agenda") == M._opp_id(U[0]))
sent.clear()
check("never twice", M.early_round(now + 60, S, leads=leads, to_income=to_income, opps={}, suppliers={}) == [] and not sent)
d = M.load(S)
check("it takes a place in the day's offer room", M.offer_room(d, now, {}, True) == M.OFFER_MAX - 1)
check("a cancelled-before-contact item gives its place back",
      M.offer_room(d, now, {M._opp_id(U[0]): {"status": "lead_skip"}}, True) == M.OFFER_MAX)
# the room full -> nothing
M._mut(lambda d: d["profiles"][ids[0]].pop("early"), S)
d = M.load(S); full = {"o%d" % i: {"status": "lead_act", "extra": {"match": {}}} for i in range(M.WAIT_MAX)}
check("workload full (his agenda has enough waiting) -> no new contact",
      M.early_round(now, S, leads=leads, to_income=to_income, opps=full, suppliers={}) == [])
check("already on his agenda -> no second item",
      M.early_round(now, S, leads=leads, to_income=to_income, opps={M._opp_id(U[0]): {"status": "lead_act"}}, suppliers={}) == [])
M._mut(lambda d: d["profiles"][ids[0]].update(privacy=None), S)
check("privacy not checked -> nothing", M.early_round(now, S, leads=leads, to_income=to_income, opps={}, suppliers={}) == [])
M._mut(lambda d: d["profiles"][ids[0]].update(privacy="ok", first=now - M.EARLY_MAX_AGE_S - 10), S)
check("older than 3 days -> waits for a provider, not here", M.early_round(now, S, leads=leads, to_income=to_income, opps={}, suppliers={}) == [])
# 12-23 b (live: six requests promised "first contact" that never ran): out of the fast lane is not out of the first word
M._mut(lambda d: d["profiles"][ids[0]].update(first=now - M.HOT_KEEP_S - 10), S)
check("left the fast lane (6 h) -> still its first word", M.early_round(now, S, leads=leads, to_income=to_income, opps={}, suppliers={}) == [ids[0]])
M._mut(lambda d: d["profiles"][ids[0]].pop("early"), S)
d = M.load(S)
check("next action agrees: early while early_ok", M.next_action(d["profiles"][ids[0]], d, now)["contact"] == "early")
M._mut(lambda d: d["profiles"][ids[0]].update(fresh="day"), S)
d = M.load(S)
na = M.next_action(d["profiles"][ids[0]], d, now)
check("a less urgent request promises no first word, says it waits for a provider",
      na["contact"] is None and "not urgent enough" in na["why"])
M._mut(lambda d: d["profiles"][ids[0]].update(fresh="hot"), S)
d = M.load(S)
check("a refused door is recorded on the profile (not left pending)", "contact not welcome" in
      str((d["profiles"][ids[5]].get("early_no") or {}).get("why")) or "no permitted way" in str((d["profiles"][ids[5]].get("early_no") or {}).get("why")))
na5 = M.next_action(d["profiles"][ids[5]], d, now)
check("its next action says why there is no first word", na5["contact"] is None and "no first word" in na5["why"])
M._mut(lambda d: d["profiles"][ids[0]].update(first=now - 100), S)
M._SCOPE.v = ("fast", {ids[1]})
check("the fast lane's scope is respected", M.early_round(now, S, leads=leads, to_income=to_income, opps={}, suppliers={}) == [])
M._SCOPE.v = None
check("live log untouched", not os.path.exists(os.path.join(os.path.dirname(M.__file__), "kino_match_fast.json.tmp")))
# --- the sending gate: an early contact meets the matchmaking first-comment rules and the eligibility check at send time
M._mut(lambda d: d["profiles"][ids[0]].update(first=now - 100, early={"t": now, "agenda": "x", "channel": "bsky_reply"}), S)
check("an early contact is a matchmaking customer (no price in a first comment)", M.is_match_customer(U[0], path=S))
check("eligible -> may go", M.send_block(url=U[0], now=now, path=S, leads=leads) == "")
check("an eligible early contact counts as someone who asked (the send gate lets it through)",
      M.asked_url(U[0], path=S, leads=leads, now=now) == ("@p.test", "bluesky"))
check("no early contact and no offer -> not counted", M.asked_url(U[2], path=S, leads=leads, now=now) is None)
L2 = dict(leads); L2[U[0]] = dict(leads[U[0]], ctx={"contact_ok": True, "still_open": False, "genuine_buyer": True})
M._mut(lambda d: d["profiles"][ids[0]].update(closed={"why": "they found someone"}), S)
check("closed since -> not sent", M.send_block(url=U[0], now=now, path=S, leads=leads).startswith("the customer is not eligible"))
L3 = dict(leads); L3[U[0]] = dict(leads[U[0]], answered=now + 5)
check("they answered him -> a conversation, the cold-contact gate no longer applies",
      M.send_block(url=U[0], now=now, path=S, leads=L3) == "")
check("someone else's url -> not concerned", M.send_block(url="https://bsky.test/none", now=now, path=S, leads=leads) == "")
print("%d ok, %d failed" % (ok, fail))
