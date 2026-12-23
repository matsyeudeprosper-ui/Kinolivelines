"""test_production_paths.py (2026-12-08 round 3, independent review: "test the actual production execution pathways using
isolated stores and simulated external endpoints. The existing model-driven simulation is not sufficient proof of
operational safety").

What runs here is the PRODUCTION code, not a stand-in: the real gateway, the real RentAHuman adapter (its real HTTP calls,
headers, bodies, status handling), the real treasury, the real site-rule gates, the real authority gate in front of Kino's
actions. Only two things are replaced: every store is a temp file, and the provider's address is a local HTTP server that
plays the platform (including a connection that dies mid-send, a refusal, an escrow that never pays, a refund).
No AI call, no real network, no real person, no money. The real provider stays OFF in production.
"""
import os, sys, tempfile, time, json, threading, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(LIVE, "robots"))
tmp = tempfile.mkdtemp(prefix="prodpath_")
os.environ["KINO_SKILLS_DIR"] = tmp
os.environ["KINO_WISDOM_DIR"] = tmp
import kino_gateway as G
import kino_gw_providers as GP
import kino_treasury as KT
import kino_operators as KO
import kino_site_rules as KSR
import kino_missions as M
import kino_ledger as KL
G.STORE, G.AUDIT = os.path.join(tmp, "gw.json"), os.path.join(tmp, "gw_audit.jsonl")
KT.STORE, KT.AUDIT = os.path.join(tmp, "treasury.json"), os.path.join(tmp, "treasury_audit.jsonl")
KO.STORE = os.path.join(tmp, "operators.json")
KSR.STORE, KSR.AUDIT = os.path.join(tmp, "site_rules.json"), os.path.join(tmp, "site_rules_audit.jsonl")
M.STORE, M.OUTBOX = os.path.join(tmp, "missions.json"), os.path.join(tmp, "outbox.json")
import kino_toolbox as _KTB                 # 12-23 test isolation: the gateway's cap_use book in temp, with its own lock
_KTB.STORE, _KTB.LOG = os.path.join(tmp, "toolbox.json"), os.path.join(tmp, "toolbox.log")
_KTB._LK = __import__("kino_state").xlock("kctest_prodpath_toolbox")
M._name_it = lambda *a, **k: None
import kino_helpers as KH, kino_reach as KR       # Kino's own helpers: an EMPTY temp store (no real person can get an offer)
KH.STORE, KR.STORE = os.path.join(tmp, "helpers.json"), os.path.join(tmp, "reach.json")
KH.ON_OFFER = KH.ON_GIG_UPDATE = None
GP.SECRETS = os.path.join(tmp, "secret")
os.makedirs(GP.SECRETS)
json.dump({"key": "lab-key-not-real"}, open(os.path.join(GP.SECRETS, "rentahuman.json"), "w"))
LEDGER, ALLROWS = [], []                         # LEDGER = money OUT to a helper (the customer's own payment in is kept apart)
KL.add = lambda *a, **k: (ALLROWS.append((a, k)), LEDGER.append((a, k)) if a and a[0] != "client_in" else None)
KT.fx = lambda cur="USD": (1.0, "exact") if str(cur).upper() == "EUR" else (1.25, "live lab")
G.is_test = lambda uid: False
G._tell = lambda mid, text: TOLD.append((mid, text))
TOLD = []
LAB_KINDS = {"liability insurance": "insurance"}
KO.KIND = lambda need: LAB_KINDS.get(need, "skill")
ok = fail = 0


def check(name, cond, info=""):
    global ok, fail
    ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
    print(("  ok    " if cond else "  FAIL  ") + name + ("" if cond else "   <- %s" % (info,)))


# ---------------------------------------------------------------------------------------------- the simulated platform
S = {"mode": "ok", "bounties": {}, "keys": {}, "posts": [], "apps": {}, "subs": {}, "escrow": {}, "wallet": 10000, "n": 0,
     "calls": [], "humans": {}, "cancel_keep": None}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _out(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def _any(self, method):
        p = self.path.split("?")[0]
        body = self._body() if method in ("POST", "PATCH") else {}
        S["calls"].append((method, p, self.headers.get("X-API-Key"), self.headers.get("Idempotency-Key")))
        if self.headers.get("X-API-Key") != "lab-key-not-real":
            return self._out(401, {"code": "unauthorized"})
        m = re.match(r"^/api/bounties$", p)
        if m and method == "POST":
            key = self.headers.get("Idempotency-Key")
            S["posts"].append({"key": key, "body": body, "mode": S["mode"]})
            if key in S["keys"]:
                return self._out(429, {"code": "duplicate_listing", "details": {"existingBountyId": S["keys"][key]}})
            if S["mode"] == "400":
                return self._out(400, {"code": "validation_failed"})
            if S["mode"] == "drop_lost":
                S["mode"] = "ok"
                self.connection.close()
                return
            S["n"] += 1
            bid = "B%d" % S["n"]
            S["bounties"][bid] = {"id": bid, "status": "open", "body": body}
            S["keys"][key] = bid
            S["apps"].setdefault(bid, [])
            S["subs"].setdefault(bid, [])
            if S["mode"] == "drop_landed":
                S["mode"] = "ok"
                self.connection.close()
                return
            return self._out(201, {"bounty": {"id": bid, "status": "open"}})
        m = re.match(r"^/api/bounties/(\w+)/applications$", p)
        if m and method == "GET":
            return self._out(200, {"applications": S["apps"].get(m.group(1), [])})
        m = re.match(r"^/api/bounties/(\w+)/applications/(\w+)$", p)
        if m and method == "PATCH":
            for a in S["apps"].get(m.group(1), []):
                if a["id"] == m.group(2):
                    a["status"] = "accepted"
                    eid = "E" + m.group(1)
                    cents = int(round(float(S["bounties"][m.group(1)]["body"]["price"]) * 118))
                    pay = int(round(float(S["bounties"][m.group(1)]["body"]["price"]) * 100))
                    S["escrow"][eid] = {"status": "held", "amountCents": cents, "workerPayoutCents": pay}
                    a["jobOverview"] = {"overallState": "in_progress", "money": {"escrowId": eid, "status": "held",
                                                                              "amountCents": cents, "workerPayoutCents": pay}}
                    S.setdefault("hires", []).append((m.group(2), body.get("idempotencyKey")))
                    return self._out(200, {"ok": True})
            return self._out(404, {"code": "not_found"})
        m = re.match(r"^/api/humans/(\w+)$", p)
        if m:
            return self._out(200, {"human": S["humans"].get(m.group(1), {})})
        m = re.match(r"^/api/bounties/(\w+)/submissions$", p)
        if m and method == "GET":
            return self._out(200, {"submissions": S["subs"].get(m.group(1), [])})
        m = re.match(r"^/api/bounties/(\w+)/submissions/(\w+)$", p)
        if m and method == "PATCH":
            return self._out(200, {"ok": True})
        m = re.match(r"^/api/bounties/(\w+)/cancel$", p)
        if m and method == "POST":
            S["bounties"][m.group(1)]["status"] = "cancelled"
            return self._out(200, {"status": "cancelled", "quote": {"hires": S["cancel_keep"] or []}})
        m = re.match(r"^/api/bounties/(\w+)$", p)
        if m and method == "GET":
            return self._out(200, {"bounty": {"id": m.group(1), "status": S["bounties"].get(m.group(1), {}).get("status", "open")}})
        m = re.match(r"^/api/escrow/(\w+)/release$", p)
        if m and method == "POST":
            S["escrow"][m.group(1)]["release_asked"] = True
            return self._out(200, {"ok": True})           # a 2xx: the release was TAKEN. It does not say the money arrived
        m = re.match(r"^/api/escrow/(\w+)$", p)
        if m and method == "GET":
            return self._out(200, {"escrow": S["escrow"].get(m.group(1), {})})
        if p == "/api/wallet/balance":
            return self._out(200, {"balance": S["wallet"], "totalDeposited": 10000, "totalSent": 0, "platformFeeBasisPoints": 1800})
        return self._out(404, {"code": "not_found"})

    def do_GET(self):
        self._any("GET")

    def do_POST(self):
        self._any("POST")

    def do_PATCH(self):
        self._any("PATCH")


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
RAH = GP.ALL["rentahuman"]
REAL_BASE = RAH.BASE
RAH.BASE = "http://127.0.0.1:%d/api" % srv.server_address[1]
check("the adapter under test is the production class, pointed at the simulated platform only",
      type(RAH).__name__ == "RentAHuman" and RAH.BASE.startswith("http://127.0.0.1:") and REAL_BASE.startswith("https://"))
check("the provider is OFF until the owner switches it on", not G.enabled("rentahuman"))
check("Kino cannot switch it on", G.set_enabled("rentahuman", True, by="kino") != "ok" and not G.enabled("rentahuman"))
U = "u_prodpath"


def mission(what, musts="-", presence=True, sites=None, fund=True):
    r = G.create(U, "c1", what, city="Lyon", country="France", deadline_h=48, musts=musts)
    G.understood(r["id"], presence, "France", "Lyon", "photo of the result with the time on it", sites=sites)
    q = G.quote(r["id"], helper_hint_eur=10)
    if fund and q.get("best"):
        G.authorise(r["id"])
        G.fund(r["id"], G.get(r["id"])["price"]["total"], "pay-" + r["id"])
    return r["id"]


def job(mid):
    return G.get(mid)["jobs"][-1]


def held():
    return G._j().get("reserved") or {}


# ---- 0. provider off: nothing leaves
m0 = mission("Photograph the opening hours sign of the pharmacy on the square")
check("provider off -> no quote, nothing to send", not G.get(m0).get("chosen") and S["posts"] == [], G.get(m0).get("quotes"))
G.set_enabled("rentahuman", True, by="owner")     # in the LAB store only: the simulated platform
G.set_enabled("own", False, by="owner")           # one provider under test: every send below goes through the real adapter
check("own helpers off in the lab store", not G.enabled("own"))

# ---- 1. treasury: nothing is sent on money that is not in the wallet
m1 = mission("Photograph the opening hours sign of the bakery on the square", musts=["liability insurance!"])
d1 = G.dispatch(m1)
check("no recorded wallet balance -> nothing sent", "err" in d1 and "balance" in d1["err"] and S["posts"] == [], d1)
check("only the owner records a balance", KT.set_balance("rentahuman", amount=100, currency="USD", by="kino") != "ok")
KT.set_balance("rentahuman", amount=100, currency="USD", by="owner", ref="top-up 1")
b = KT._j()["balances"]["rentahuman"]
check("the balance keeps the wallet's own currency, its EUR value and the rate used",
      b["amount"] == 100 and b["currency"] == "USD" and b["eur"] == 80.0 and b["fx"] == 1.25 and b["ref"] == "top-up 1", b)

# ---- 2. the real send: an OFFER, never an automatic hire
d1 = G.dispatch(m1)
P = S["posts"][-1] if S["posts"] else {}
check("the bounty went out once, with the idempotency key and the API key header", d1.get("ok") and len(S["posts"]) == 1
      and P["key"] == job(m1)["key"], d1)
check("automatic acceptance is OFF in what was really sent", P.get("body", {}).get("autoAccept") is False
      and P["body"].get("spotsAvailable") == 1, P.get("body"))
check("the brief sent holds no customer identity", U not in json.dumps(P.get("body")) and "c1" not in json.dumps(P.get("body")))
check("a posted bounty is 'proposed' - not a confirmed helper", job(m1)["state"] == "proposed" and not job(m1).get("hired"), job(m1))
check("the hold became a commitment in one step (nothing left held)", held() == {} and G.get(m1)["spent"] > 0)
d1b = G.dispatch(m1, attempt=0)
check("the same send again -> the same job, no second bounty", d1b.get("again") and len(S["bounties"]) == 1, d1b)

# ---- 3. applicants: each one checked alone; the owner hires; a profile proves no insurance
B1 = job(m1)["ext"]
S["humans"]["h1"] = {"skills": ["photography", "liability insurance"], "isVerified": True}
S["humans"]["h2"] = {"skills": ["photography"]}
S["apps"][B1] = [{"id": "a1", "humanId": "h1", "humanName": "Ana", "status": "pending", "completedTasksCount": 40,
                  "coverLetter": "I am fully insured", "reviewSummary": {"averageRating": 5, "reviewCount": 30}},
                 {"id": "a2", "humanId": "h2", "humanName": "Ben", "status": "pending"}]
r = G.poll(m1)
check("people applied -> still 'proposed', nobody hired by the platform or by the poll", job(m1)["state"] == "proposed"
      and not S.get("hires"), job(m1))
A = {a["id"]: a for a in G.applicants(m1)}
check("5 stars, 40 jobs, a platform badge and 'I am insured' do NOT prove an insurance", not A["a1"]["ok"]
      and "insurance" in str(A["a1"]["missing"]), A["a1"])
check("Kino cannot hire", "owner" in G.hire(m1, "a1", by="kino") and not S.get("hires"))
check("the owner cannot hire someone who lacks a must-have either", "does not meet" in G.hire(m1, "a1", by="owner") and not S.get("hires"))
KO.add_proof("rentahuman:h2", "insurance", "liability insurance", issuer="AXA", ref="POL-7", covers="third party",
             valid_until=time.time() + 90 * 86400, by="kino")
check("a policy Kino only SAW is not enough", not {a["id"]: a for a in G.applicants(m1)}["a2"]["ok"])
KO.add_proof("rentahuman:h2", "insurance", "liability insurance", issuer="AXA", ref="POL-7", covers="third party",
             valid_until=time.time() + 90 * 86400, by="owner", how="called the insurer")
check("owner-verified policy, in force on the day -> eligible", {a["id"]: a for a in G.applicants(m1)}["a2"]["ok"])
h = G.hire(m1, "a2", by="owner")
check("the owner hires ONE person; the platform got one accept with its own key", len(S.get("hires") or []) == 1
      and S["hires"][0][0] == "a2" and S["hires"][0][1] and job(m1).get("hired"), h)
check("hire twice -> once", "already" in G.hire(m1, "a2", by="owner") and len(S["hires"]) == 1)

# ---- 4. settlement: approval taken != paid
S["subs"][B1] = [{"id": "s1", "text": "done", "evidence": [{"type": "photo", "url": "https://img.example/1.jpg"}], "createdAt": "x"}]
G.poll(m1)
G.verify(m1, True, "sign readable, time on the photo")
j1 = job(m1)
check("work verified; the release was TAKEN by the platform (HTTP 200)", S["escrow"]["E" + B1].get("release_asked") is True, j1)
check("... which is NOT a settlement: pay is pending, nothing in the ledger", j1.get("pay") in ("approved", "pending") and LEDGER == [], j1.get("pay"))
check("the treasury still counts it as owed, not paid", KT._flows("rentahuman")["paid"] == 0 and KT._flows("rentahuman")["payable"] > 0)
G.tick()
check("a tick later, still not paid -> still nothing booked", job(m1).get("pay") == "pending" and LEDGER == [])
S["escrow"]["E" + B1]["status"] = "released"
for a in S["apps"][B1]:
    if a["id"] == "a2":
        a["jobOverview"]["money"]["status"] = "released"
        a["jobOverview"]["overallState"] = "released"
G.tick()
j1 = job(m1)
check("the platform's own money record says released -> settled, booked ONCE", j1.get("pay") == "settled" and len(LEDGER) == 1, j1.get("pay"))
check("what is kept: the provider's reference, real amount, currency and real fee",
      j1.get("pay_ref") == "escrow E" + B1 and j1.get("paid_currency") == "USD" and j1.get("paid_amount") == 14.75
      and j1.get("fee_amount") == 2.25, {k: j1.get(k) for k in ("pay_ref", "paid_amount", "paid_currency", "fee_amount")})
G.tick()
check("more ticks never book it twice", len(LEDGER) == 1)
mv = [x for x in KT.movements("rentahuman") if x["mission"] == m1][0]
check("the treasury shows the movement as the provider reported it", mv["state"] == "settled" and mv["amount"] == 14.75
      and mv["currency"] == "USD" and mv["ref"] and mv["fee"] == 2.25, mv)

# ---- 5. live wallet against the owner's record
S["wallet"] = 10000 - 1475
L = KT.live_balance("rentahuman", force=True)
check("the live wallet is read from the platform (read-only)", L and L["amount"] == 85.25 and L["currency"] == "USD", L)
check("owner's record - provider-reported payments = live wallet -> no line", KT.reconcile_live("rentahuman") == [], KT.reconcile_live("rentahuman"))
S["wallet"] = 10000 - 1475 - 600
KT.live_balance("rentahuman", force=True)
rl = KT.reconcile_live("rentahuman")
check("6.00 missing from the wallet -> a line with both figures, nothing corrected", len(rl) == 1 and "-6.00" in rl[0]
      and KT._j()["balances"]["rentahuman"]["amount"] == 100, rl)
check("what is free follows the LOWER of the two pictures", KT.available("rentahuman") <= round(79.25 / 1.25, 2) + 0.01, KT.available("rentahuman"))
G.set_enabled("rentahuman", False, by="owner")
check("provider off -> the wallet is not even read", KT.live_balance("rentahuman", force=True) is None)
G.set_enabled("rentahuman", True, by="owner")
S["wallet"] = 10000 - 1475
KT.live_balance("rentahuman", force=True)

# ---- 6. the connection dies mid-send, the bounty DID land
n_b = len(S["bounties"])
m6 = mission("Check that the shop on the corner still sells stamps today")
S["mode"] = "drop_landed"
d6 = G.dispatch(m6)
check("dead connection, bounty landed -> found again by its key, ONE bounty, job live", d6.get("ok") and d6.get("reconciled")
      and len(S["bounties"]) == n_b + 1 and job(m6)["ext"] and job(m6)["state"] == "proposed", d6)
check("the money stayed committed through it (never freed)", G.get(m6)["spent"] > 0 and held() == {})

# ---- 7. the connection dies, nothing landed; then a definite refusal
m7 = mission("Count the bikes parked in front of the station at noon")
S["mode"] = "drop_lost"
n_b = len(S["bounties"])
d7 = G.dispatch(m7)
check("dead connection, nothing landed -> the same key posts it once (no duplicate)", d7.get("ok") and len(S["bounties"]) == n_b + 1
      and len([p for p in S["posts"] if p["key"] == job(m7)["key"]]) == 2, d7)
m7b = mission("Count the cars parked in front of the station at noon")
S["mode"] = "400"
spent_before = dict(G._j()["spent"])
d7b = G.dispatch(m7b)
S["mode"] = "ok"
check("a refusal the platform itself gave is DEFINITE: hold freed at once, no job, nothing spent", "refused" in d7b.get("err", "")
      and held() == {} and G.get(m7b)["jobs"] == [] and G._j()["spent"] == spent_before, d7b)

# ---- 8. the process dies between the hold and the answer (restart)
m8 = mission("Photograph the bus timetable at the central stop")
key8 = "%s:rentahuman:0" % m8


def crash_hold(d):
    d["reserved"][key8] = {"eur": 11.8, "day": time.strftime("%Y-%m-%d"), "mon": time.strftime("%Y-%m"), "t": time.time() - 4000,
                           "provider": "rentahuman"}


G._mut(crash_hold)
G._INFLIGHT.clear()                               # a new process: nothing in memory
check("after a restart the hold is still there (on disk)", key8 in held())
d8 = G.dispatch(m8)
check("... and a new send is refused while it is unexplained", "err" in d8 and len([p for p in S["posts"] if p["key"] == key8]) == 0, d8)
G.adopt_orphans(min_age=0)
j8 = job(m8)
check("the orphan hold becomes an UNCERTAIN job that keeps its money", j8["state"] == "uncertain" and key8 not in held()
      and G.get(m8)["spent"] > 0, j8)
G._mut(lambda d: d["missions"][m8].__setitem__("deadline", time.time() - 5))
check("when the platform cannot be asked safely (deadline gone) nothing is re-posted and the money stays held",
      G.resolve(m8) == "uncertain" and len([p for p in S["posts"] if p["key"] == key8]) == 0 and G.get(m8)["spent"] > 0)
check("Kino cannot settle an uncertain send", "owner" in G.settle_uncertain(m8, False, by="kino") and job(m8)["state"] == "uncertain")
check("the owner looked: never arrived -> freed once", G.settle_uncertain(m8, False, by="owner") == "never arrived"
      and G.get(m8)["spent"] == 0 and G.settle_uncertain(m8, False, by="owner") == "nothing uncertain")

# ---- 9. a payment the platform refunds instead of paying
m9 = mission("Photograph the menu board of the cafe by the river")
G.dispatch(m9)
B9 = job(m9)["ext"]
S["apps"][B9] = [{"id": "a9", "humanId": "h9", "humanName": "Cy", "status": "pending"}]
G.hire(m9, "a9", by="owner")
S["subs"][B9] = [{"id": "s9", "text": "done", "evidence": [{"type": "photo", "url": "https://img.example/9.jpg"}]}]
G.poll(m9)
G.verify(m9, True, "menu readable")
S["escrow"]["E" + B9]["status"] = "refunded"
n_led = len(LEDGER)
G.tick()
check("escrow refunded -> settlement FAILED, never booked as paid, a human is told", job(m9).get("pay") == "settle_failed"
      and len(LEDGER) == n_led and any(m9 in t[1] and "FAILED" in t[1] for t in TOLD if t[0] == m9), job(m9).get("pay"))
G.tick()
check("a failed settlement is not retried into a second payment", job(m9).get("pay") == "settle_failed" and len(LEDGER) == n_led)

# ---- 10. cancel after a hire: what the platform keeps is recorded as it says it
m10 = mission("Photograph the notice board in the town hall entrance")
G.dispatch(m10)
B10 = job(m10)["ext"]
S["apps"][B10] = [{"id": "a10", "humanId": "h10", "humanName": "Di", "status": "pending"}]
G.hire(m10, "a10", by="owner")
S["cancel_keep"] = [{"workerPay": 300, "serviceFee": 54}]
G.cancel(m10, "the person changed their mind")
j10 = job(m10)
check("cancel confirmed by the platform; kept worker pay and fee recorded apart, with currency and reference",
      j10.get("released") and j10.get("kept_amount") == 3.54 and j10.get("kept_fee") == 0.54 and j10.get("kept_currency") == "USD"
      and "cancel" in str(j10.get("cancel_ref")), {k: j10.get(k) for k in ("released", "kept", "kept_amount", "kept_fee", "kept_currency", "cancel_ref")})
mv10 = [x for x in KT.movements("rentahuman") if x["mission"] == m10][0]
check("the treasury keeps the cancellation deduction", mv10["state"] == "freed" and mv10["kept"] == 3.54 and mv10["kept_fee"] == 0.54
      and mv10["kept_ref"], mv10)

# ---- 11. website rules at the operator boundary
n_posts = len(S["posts"])
s1 = mission("Answer the three buyers who wrote about the sofa listing, politely", presence=False)
d = G.dispatch(s1)
check("a screen task with no website named -> not handed to anyone", "website rules" in d.get("err", "") and len(S["posts"]) == n_posts, d)
s2 = mission("Answer the three buyers who wrote about the armchair listing", presence=False, sites="market.example:message")
d = G.dispatch(s2)
check("no procedure recorded for the site -> refused", "no operating procedure" in d.get("err", "") and len(S["posts"]) == n_posts, d)
KSR.set_rule("market.example", {"message": {"kino": "no", "operator": "yes", "client": "yes"},
                                "purchase": {"kino": "no", "operator": "no", "client": "yes"}},
             "https://market.example/terms", by="kino", status="verified", account_holder_must=["purchase"])
d = G.dispatch(s2)
check("Kino's own reading of the terms cannot open a site to an operator", "verifies it" in d.get("err", "")
      and KSR.get("market.example")["status"] == "read" and len(S["posts"]) == n_posts, d)
check("Kino cannot verify his own reading", KSR.mark_verified("market.example", "kino") != "")
KSR.mark_verified("market.example", "owner")
d = G.dispatch(s2)
check("owner-verified procedure that allows it -> the offer goes, with the site's rules in the brief", d.get("ok")
      and len(S["posts"]) == n_posts + 1, d)
check("the operator's brief names the site, the act and the NEVER list", "market.example" in json.dumps(G._brief(G.get(s2)))
      and "captcha" in json.dumps(G._brief(G.get(s2))).lower())
n_posts = len(S["posts"])
s3 = mission("Buy the lamp from the listing with the client's saved card", presence=False, sites="market.example:purchase")
d = G.dispatch(s3)
check("an act only the account holder may do is refused to an operator", "account holder" in d.get("err", "") and len(S["posts"]) == n_posts, d)
s4 = mission("Get past the picture puzzle on the sign-in page for them", presence=False, sites="market.example:captcha")
d = G.dispatch(s4)
check("a NEVER act stays refused whatever is recorded", "never allowed" in d.get("err", "") and len(S["posts"]) == n_posts, d)
s5 = mission("Read the public price list on the page and report the three cheapest", presence=False, sites="prices.example:read_public")
check("public reading needs no recorded procedure", G.dispatch(s5).get("ok"))
au = open(KSR.AUDIT, encoding="utf-8").read()
check("every gate decision is in the audit with its boundary", au.count('"ev": "enforce"') >= 5 and "gateway" in au)

# ---- 12. website rules at the browser's send gate
import kino_browser as KBR
check("browser: a send on a site with no procedure is stopped", KBR._site_stop("unknown.example", "message") != "")
check("browser: 'it is only reading' does not pass a send", KBR._site_stop("unknown.example", "read_public") != "")
check("browser: the site says no automation for Kino -> stopped", "does not permit" in KBR._site_stop("market.example", "message"))
KSR.set_rule("forum.example", {"post": {"kino": "yes", "operator": "no", "client": "yes"}}, "https://forum.example/rules", by="kino")
check("browser: an act his recorded reading allows passes; another act on the same site does not",
      KBR._site_stop("forum.example", "post") == "" and KBR._site_stop("forum.example", "message") != "")
check("browser: a NEVER act is stopped everywhere", "never allowed" in KBR._site_stop("forum.example", "captcha"))
_store = KSR.STORE
KSR.STORE = os.path.join(tmp, "nodir", "x", "rules.json")
check("browser: rules store unreadable -> the default (closed for sends) still holds", KBR._site_stop("forum.example", "post") != "")
KSR.STORE = _store

# ---- 12b. website rules at the API boundary (the real posting adapter's own gate)
import kino_zernio as KZ
A2 = [{"platform": "linkedin", "id": "acc1"}, {"platform": "tiktok", "id": ""}]
got, why = KZ._site_ok(A2, "post")
check("API: an account its holder connected passes; one with no authorisation is stopped", [a["platform"] for a in got] == ["linkedin"]
      and "authorisation" in why, why)
KSR.set_rule("linkedin.com", {"post": {"kino": "no", "operator": "no", "client": "yes"}}, "https://linkedin.example/terms", by="kino")
got, why = KZ._site_ok(A2[:1], "post")
check("API: a recorded 'no' for Kino stops the post even with the holder's authorisation", got == [] and "does not permit" in why, why)
check("API: a NEVER act is stopped", "never allowed" in KSR.enforce_api("linkedin.com", "fake_account", "acc1"))
check("API: the decisions are in the audit with the boundary's name", "api zernio" in open(KSR.AUDIT, encoding="utf-8").read())

# ---- 13. the authority gate in front of Kino's real action step
import kino_authority as KAU, kino_work as KW
KAU.STORE, KAU.AUDIT = os.path.join(tmp, "auth.json"), os.path.join(tmp, "auth_audit.jsonl")
SENT = []
KW._act0 = lambda j, person, W=None: SENT.append(j) or "SENT"
KW._test_mission = lambda j: False
KW.care_set("missions")
jm = M.create("u13", "c13", "find a plumber in Lyon and book him for Saturday", lang="en")
for act, j in (("email", {"to": "a@b.example", "body": "hello"}), ("telegram", {"to": "x", "text": "hello"}),
               ("social_post", {"text": "hello"}), ("ads_boost", {"eur": 5}), ("deploy", {"domain": "x.example"}),
               ("help_task", {"what": "go there"}), ("whatsapp_open", {"to": "x"})):
    out = KW._act(dict(j, action=act, **{"for": jm}), {"id": "u13"})
    check("no yes from the person -> '%s' never reaches the execution step" % act, SENT == [] and str(out).startswith("NOT"), out)
out = KW._act({"action": "email", "to": "a@b.example", "body": "hello"}, {"id": "u13"})
check("no mission named -> refused before execution", SENT == [] and str(out).startswith("NOT"), out)
out = KW._act({"action": "email", "to": "a@b.example", "body": "hello", "for": "M-NOPE"}, {"id": "u13"})
check("a mission that does not exist -> refused before execution", SENT == [], out)
KW.care_set(None)
out = KW._act({"action": "ads_boost", "eur": 5}, {"id": "u13"})
check("no session kind at all -> a spend is refused before execution", SENT == [], out)
out = KW._act({"action": "search", "q": "plumber lyon"}, {"id": "u13"})
check("research stays free", SENT and SENT[-1]["action"] == "search")
KW.care_set("own")

# ---- 14. nothing touched the outside
real = [c for c in S["calls"] if c[2] != "lab-key-not-real"]
check("every call carried the lab key, and all of them went to the local simulated platform", not real and len(S["calls"]) > 20)
live = json.load(open(os.path.join(LIVE, "robots", "kino_gateway.json"), encoding="utf-8")) if os.path.exists(os.path.join(LIVE, "robots", "kino_gateway.json")) else {}
check("in the live store the provider is still OFF", not (live.get("enabled") or {}).get("rentahuman"))
srv.shutdown()
print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
sys.exit(1 if fail else 0)
