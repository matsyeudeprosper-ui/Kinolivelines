"""kino_freelancer: official Freelancer API, seller side, disabled by default. Mock transport only - no network, no real
token (a fake one in a temp secret file), temp state, temp gates. Part 4 = Dot's 12-24 21:40 review (8 defects)."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_freelancer as F
tmp = tempfile.mkdtemp()
F.LOG = os.path.join(tmp, "f.log")
notes = []
F.NOTIFY = notes.append
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)


now = 1_800_000_000.0
SEC, G, S = os.path.join(tmp, "sec.json"), os.path.join(tmp, "gates.json"), os.path.join(tmp, "st.json")
json.dump({}, open(G, "w"))
kw = dict(secret=SEC, path=S)


def setg(**g):
    json.dump(g, open(G, "w"))


def proj(pid, status="active", fe="open", bmin=30.0, bmax=250.0, cur="USD", ptype="fixed", desc="synthetic scope"):
    return {"id": pid, "title": "Secure four WordPress sites", "status": status, "frontend_project_status": fe,
            "type": ptype, "budget": {"minimum": bmin, "maximum": bmax}, "currency": {"code": cur},
            "description": desc, "bid_stats": {"bid_count": 3}}


PROJECTS = {1: proj(1), 2: proj(2, fe="frozen"), 3: proj(3, cur=""), 4: proj(4, bmax=40.0)}
calls = []
PLATFORM_BIDS = []                 # what the platform says we have bid
MODE = {"post": "ok"}


def transport(env, method, route, tok, query=None, body=None):
    calls.append((env, method, route, tok, body))
    if tok == "BAD":
        return 401, {"status": "error", "message": "invalid token"}
    if route == "/projects/0.1/projects/active/":
        return 200, {"status": "success", "result": {"projects": list(PROJECTS.values())}}
    if route.startswith("/projects/0.1/projects/"):
        pid = int(route.rstrip("/").rsplit("/", 1)[1])
        return 200, {"status": "success", "result": PROJECTS[pid]}
    if route == "/users/0.1/self/":
        return 200, {"status": "success", "result": {"id": 888 if tok == "TOK2" else 777}}
    if route == "/projects/0.1/bids/" and method == "GET":
        pids, bids = query.get("projects[]"), query.get("bids[]")
        rows = [b for b in PLATFORM_BIDS if b["project_id"] in pids and (not bids or b["id"] in bids)]
        if MODE.get("bids_bad"):
            rows = rows + [{"id": "x"}]
        o, lim = query["offset"], query["limit"]
        return 200, {"status": "success", "result": {"bids": rows[o:o + lim]}}
    if route == "/projects/0.1/bids/":
        m = MODE["post"]
        b = {"id": 9000 + body["project_id"], "project_id": body["project_id"], "bidder_id": body["bidder_id"],
             "amount": body["amount"], "period": body["period"], "description": body["description"],
             "retracted": False, "time_submitted": now}
        if m == "ok":
            PLATFORM_BIDS.append(b)
            return 200, {"status": "success", "result": {"id": b["id"]}}
        if m == "empty":               # 2xx with no bid id - but it DID land
            PLATFORM_BIDS.append(b)
            return 200, {"status": "success", "result": {}}
        if m == "timeout_landed":
            PLATFORM_BIDS.append(b)
            raise TimeoutError("read timed out")
        if m == "timeout_lost":
            raise TimeoutError("read timed out")
        if m == "refused":
            return 400, {"status": "error", "message": "You must have a verified email"}
        if m == "redirect":
            return 302, None
        if m == "wrong_id":            # a receipt that names someone else's bid
            PLATFORM_BIDS.append(b)
            return 200, {"status": "success", "result": {"id": 1}}
        if m == "altered":             # landed, but not with the approved text
            PLATFORM_BIDS.append(dict(b, description="something else"))
            return 200, {"status": "success", "result": {"id": b["id"]}}
    return 404, {}


YES = lambda by, ev, did, dig: True


def approve(did, by="owner", ev="owner chat 12-24 22:40 'yes send'", verify=YES, digest=None, at=None):
    dg = digest if digest is not None else F.load("sandbox", S)["drafts"][did]["digest"]
    return F.approve("sandbox", did, by, ev, dg, verify=verify, path=S, now=at or now)


def nbids():
    return len([c for c in calls if c[2] == "/projects/0.1/bids/" and c[1] == "POST"])


# 1. auth fails closed
r, why = F.search("sandbox", "wordpress", transport=transport, **kw)
check("no token -> nothing read, a clear reason", r == [] and "no sandbox token" in why and not calls)
json.dump({"sandbox": {"token": "SANDTOK", "created": now - 28 * 86400}}, open(SEC, "w"))
r, why = F.search("sandbox", "wordpress", transport=transport, now=now, **kw)
check("token works: projects read and persisted", len(r) == 4 and len(F.load("sandbox", S)["projects"]) == 4)
check("expiry reminder sent once (2 days left)", sum("ends in" in n for n in notes) == 1)
F.search("sandbox", "wordpress", transport=transport, now=now + 60, **kw)
check("...and not again the same day", sum("ends in" in n for n in notes) == 1)
check("the token is sent only in the official header, sandbox only", all(c[0] == "sandbox" and c[3] == "SANDTOK" for c in calls))
r, why = F.search("prod", "x", transport=transport, now=now, secret=SEC, path=os.path.join(tmp, "prod.json"))
check("prod has no token -> refused (sandbox token never used for prod)", r == [] and "no prod token" in why)
json.dump({"sandbox": {"token": "OLD", "created": now - 31 * 86400}}, open(SEC, "w"))
check("expired token -> refused", F.search("sandbox", "x", transport=transport, now=now, **kw)[1].endswith("expired"))
json.dump({"sandbox": {"token": "BAD", "created": now - 86400}}, open(SEC, "w"))
F.search("sandbox", "x", transport=transport, now=now, **kw)
n0 = len(calls)
check("401 marks the token invalid -> next call not even tried",
      "refused" in F.search("sandbox", "x", transport=transport, now=now, **kw)[1] and len(calls) == n0)
json.dump({"sandbox": {"token": "SANDTOK", "created": now - 86400}}, open(SEC, "w"))
check("a NEW token clears the refusal", F.search("sandbox", "x", transport=transport, now=now, **kw)[1] == "")

# 2. eligibility + feasibility
P = {p["id"]: F.norm(p) for p in PROJECTS.values()}
check("open active project eligible", F.eligible(P[1])[0] is True)
check("frozen project in the active list -> not eligible", F.eligible(P[2])[0] is False)
check("no currency -> not eligible (no guessed currency)", F.eligible(P[3])[0] is False)
check("stated budget kept as given", P[1]["budget_min"] == 30.0 and P[1]["budget_max"] == 250.0 and P[1]["currency"] == "USD")
check("feasible: cost + margin fits after fee", F.feasible(250.0, "USD", 180.0, 40.0, floor=5.0)["ok"] is True)
check("infeasible: max cannot pay cost + margin + fee", F.feasible(250.0, "USD", 210.0, 40.0, floor=5.0)["ok"] is False)
check("unknown budget -> None (negotiation not blocked, no number invented)", F.feasible(None, "", 100, 10)["ok"] is None)
check("other currency -> None (no guessed FX)", F.feasible(250.0, "EUR", 100, 10, bid_currency="USD")["ok"] is None)
check("fee floor unknown in EUR -> None", F.feasible(250.0, "EUR", 100, 10)["ok"] is None)

# 3. drafts, human approval, gate, one bid per project
did, why = F.draft("sandbox", P[1], "I can clean and harden the four sites.", 200, 3, provider_cost=120, margin=40, now=now,
                   **kw)
check("draft stored awaiting approval with a digest, nothing sent", did and F.load("sandbox", S)["drafts"][did]["state"]
      == "awaiting_approval" and F.load("sandbox", S)["drafts"][did]["digest"] and nbids() == 0)
check("second draft for the same project refused", F.draft("sandbox", P[1], "again", 200, 3, now=now, **kw)[0] is None)
check("infeasible draft refused", "not feasible" in F.draft("sandbox", P[4], "x", 35, 3, provider_cost=60, margin=10,
                                                           now=now, **kw)[1])
check("below the buyer's minimum refused", "minimum" in F.draft("sandbox", dict(P[4], id=44), "x", 10, 3, now=now, **kw)[1])
pk = dict(transport=transport, secret=SEC, path=S, gates=G, now=now)
setg(freelancer_bids_sandbox=True)
check("not approved -> refused", "not approved" in F.place("sandbox", did, **pk) and nbids() == 0)
setg()
check("Kino cannot approve its own draft", "never automatically" in approve(did, by="kino"))
check("approval needs evidence", "evidence" in approve(did, ev=""))
check("gate off -> approved draft still not sent", approve(did) == "" and "switched off" in F.place("sandbox", did, **pk)
      and nbids() == 0)
setg(freelancer_bids_sandbox=True)
check("gate on + approved -> bid sent (sandbox)", F.place("sandbox", did, **pk) == "")
b = [c for c in calls if c[2] == "/projects/0.1/bids/" and c[1] == "POST"]
check("bid body: exact six fields, self id, amount", len(b) == 1 and b[0][4]["bidder_id"] == 777
      and b[0][4]["project_id"] == 1 and b[0][4]["amount"] == 200 and set(b[0][4]) == {
          "project_id", "bidder_id", "amount", "period", "milestone_percentage", "description"})
check("sent only with the platform's bid id", F.load("sandbox", S)["bids"]["1"].get("bid_id") == 9001)
check("same project never bid twice", "already" in F.place("sandbox", did, **pk) and nbids() == 1)
PROJECTS[5] = proj(5)
d5, _ = F.draft("sandbox", F.norm(PROJECTS[5]), "text", 100, 3, now=now, **kw)
approve(d5)
PROJECTS[5]["frontend_project_status"] = "frozen"
check("re-read before sending: frozen -> not sent, draft expired", "no longer eligible" in F.place("sandbox", d5, **pk)
      and F.load("sandbox", S)["drafts"][d5]["state"] == "expired")
PROJECTS[6] = proj(6)
d6, _ = F.draft("sandbox", F.norm(PROJECTS[6]), "text", 100, 3, now=now, **kw)
check("unapproved (automatic) bid refused without a written exception", "platform exception" in F.place("sandbox", d6, **pk))
setg(freelancer_bids_sandbox=True, freelancer_autobid_exception_sandbox=True)
check("...a bare 'true' is not a written exception", "platform exception" in F.place("sandbox", d6, **pk))

# 4. Dot review 12-24 21:40 - each defect has a regression test
print("-- review fixes")
# (2) real amount vs max, real net vs cost + margin, unknowns, bad numbers
setg(freelancer_bids_sandbox=True)
for n, (amt, cost, mg, want) in enumerate([(999, 10, 0, "above the buyer's maximum"), (40, 30, 10, "net"),
                                          (float("nan"), 10, 0, "valid positive"), (float("inf"), 10, 0, "valid positive"),
                                          (-5, 0, 0, "valid positive"), (100, -1, 0, "cost or margin"),
                                          (100, float("nan"), 0, "cost or margin"), (True, 0, 0, "valid positive")]):
    PROJECTS[100 + n] = proj(100 + n)
    r2 = F.draft("sandbox", F.norm(PROJECTS[100 + n]), "t", amt, 3, provider_cost=cost, margin=mg, now=now, **kw)
    check("draft refused: amount %r cost %r margin %r (%s)" % (amt, cost, mg, want), r2[0] is None and want in r2[1])
PROJECTS[120] = proj(120, bmax=None)
check("budget max not stated -> no draft (ask, do not guess)",
      "not fully stated" in F.draft("sandbox", F.norm(PROJECTS[120]), "t", 100, 3, now=now, **kw)[1])
PROJECTS[121] = proj(121, cur="EUR")
check("fee floor in EUR unknown -> no draft",
      "fee floor in EUR" in F.draft("sandbox", F.norm(PROJECTS[121]), "t", 100, 3, now=now, **kw)[1])
setg(freelancer_bids_sandbox=True, freelancer_fee_floors={"EUR": 4.5})
check("...a verified EUR floor in the gate -> draft ok",
      F.draft("sandbox", F.norm(PROJECTS[121]), "t", 100, 3, now=now, gates=G, **kw)[0] is not None)
PROJECTS[122] = proj(122, ptype="hourly")
check("hourly refused until its unit/scope is verified",
      "hourly" in F.draft("sandbox", F.norm(PROJECTS[122]), "t", 20, 3, now=now, **kw)[1])
check("fee floor applies (fixed 20 USD -> fee 5, not 2)", F.money(F.norm(proj(1, bmin=10)), 20, 0, 0, 5.0)["fee"] == 5.0)
# (3) changed terms after approval
for n, change in enumerate([("budget", {"minimum": 30.0, "maximum": 300.0}), ("currency", {"code": "EUR"}),
                            ("description", "a much bigger scope"), ("type", "hourly")]):
    pid = 200 + n
    PROJECTS[pid] = proj(pid)
    dd_, _ = F.draft("sandbox", F.norm(PROJECTS[pid]), "t", 100, 3, now=now, **kw)
    approve(dd_)
    PROJECTS[pid][change[0]] = change[1]
    r3 = F.place("sandbox", dd_, **pk)
    check("terms changed (%s) -> approval void, nothing sent" % change[0], "no longer eligible" in r3 and
          F.load("sandbox", S)["drafts"][dd_]["state"] == "expired")
# account identity: token changed between draft and place
PROJECTS[210] = proj(210)
d210, _ = F.draft("sandbox", F.norm(PROJECTS[210]), "t", 100, 3, now=now, **kw)
approve(d210)
F._self_id("sandbox", transport, SEC, S, now)
json.dump({"sandbox": {"token": "TOK2", "created": now - 3600}}, open(SEC, "w"))
n0 = nbids()
check("token / account changed since draft -> refused", "account (token) changed" in F.place("sandbox", d210, **pk)
      and nbids() == n0)
# (4) self id cached per token fingerprint
check("self id cache is per token (new token -> asked again, other id)", F._self_id("sandbox", transport, SEC, S, now)
      == (888, "") and F.load("sandbox", S)["auth"]["self_ids"].get(F._fp("SANDTOK")) == 777)
json.dump({"sandbox": {"token": "SANDTOK", "created": now - 86400}}, open(SEC, "w"))
# (5) approval: exact digest, expiry, verifier, exception verified
PROJECTS[220] = proj(220)
d220, _ = F.draft("sandbox", F.norm(PROJECTS[220]), "t", 100, 3, now=now, **kw)
check("no verifier wired -> nothing can be approved", "no owner approval path" in approve(d220, verify=None))
check("verifier says no -> not approved", "could not be verified" in approve(d220, verify=lambda *a: False))
check("approval naming another digest -> refused", "another version" in approve(d220, digest="0" * 24))
check("exact digest -> approved", approve(d220) == "")
F._mut("sandbox", lambda d: d["drafts"][d220].update(amount=180.0), S)
n0 = nbids()
check("draft edited after approval -> claim refused", "approve it again" in F.place("sandbox", d220, **pk) and nbids() == n0)
PROJECTS[221] = proj(221)
d221, _ = F.draft("sandbox", F.norm(PROJECTS[221]), "t", 100, 3, now=now, **kw)
approve(d221)
check("approval expired -> refused, back to awaiting", "expired" in F.place("sandbox", d221, **dict(
    pk, now=now + F.APPROVAL_TTL + 60)) and F.load("sandbox", S)["drafts"][d221]["state"] == "awaiting_approval")
PROJECTS[222] = proj(222)
d222, _ = F.draft("sandbox", F.norm(PROJECTS[222]), "t", 100, 3, now=now, **kw)
ex = {"scope": "sandbox", "kind": "autobid", "evidence": "email from api-support 12-30", "document": "ticket 123",
      "verified_by": "owner"}
setg(freelancer_bids_sandbox=True, freelancer_autobid_exception_sandbox=dict(ex, evidence="anything"))
check("any nonempty exception text is not enough (no independent verifier)",
      "platform exception" in F.place("sandbox", d222, **pk))
setg(freelancer_bids_sandbox=True, freelancer_autobid_exception_sandbox=dict(ex, scope="prod"))
check("exception for another scope refused", "platform exception" in F.place("sandbox", d222, **dict(
    pk, verify_exception=lambda e, x: True)))
setg(freelancer_bids_sandbox=True, freelancer_autobid_exception_sandbox=dict(ex, verified_by="dot"))
check("exception 'verified' by an agent refused", "platform exception" in F.place("sandbox", d222, **dict(
    pk, verify_exception=lambda e, x: True)))
setg(freelancer_bids_sandbox=True)
# (6) quota inside the claim + platform quota + existing bids
PROJECTS[230] = proj(230)
d230, _ = F.draft("sandbox", F.norm(PROJECTS[230]), "t", 100, 3, now=now, **kw)
approve(d230)
PLATFORM_BIDS.append({"id": 5555, "project_id": 230, "bidder_id": 777, "amount": 90})
check("a bid already on the platform (not in our records) -> not sent again",
      "found on the platform" in F.place("sandbox", d230, **pk) and F.load("sandbox", S)["bids"]["230"]["bid_id"] == 5555)
F.BID_QUOTA_DAY = len([b for b in F.load("sandbox", S)["bids"].values() if b.get("state") != "rejected"]) + 1
PROJECTS[231], PROJECTS[232] = proj(231), proj(232)
d231, _ = F.draft("sandbox", F.norm(PROJECTS[231]), "t", 100, 3, now=now, **kw)
d232, _ = F.draft("sandbox", F.norm(PROJECTS[232]), "t", 100, 3, now=now, **kw)
approve(d231), approve(d232)
inner = []


def racing_fresh(pid):            # a second caller sends between our pre-checks and our claim
    if not inner:
        inner.append(F.place("sandbox", d232, **pk))
    return F.norm(PROJECTS[pid])


r6 = F.place("sandbox", d231, **dict(pk, fresh=racing_fresh))
check("quota checked inside the atomic claim: the racer wins, the second is refused", inner == [""] and "quota" in r6)
F.BID_QUOTA_DAY = 50
# (7) uncertain writes reconciled through GET bids
for n, (mode, want_state, want_txt) in enumerate([("empty", "sent", ""), ("timeout_landed", "sent", ""),
                                                  ("timeout_lost", "uncertain", "uncertain"),
                                                  ("refused", "rejected", "refused"),
                                                  ("redirect", "uncertain", "uncertain")]):
    pid = 240 + n
    PROJECTS[pid] = proj(pid)
    dd_, _ = F.draft("sandbox", F.norm(PROJECTS[pid]), "t", 100, 3, now=now, **kw)
    approve(dd_)
    MODE["post"] = mode
    r7 = F.place("sandbox", dd_, **pk)
    bb = F.load("sandbox", S)["bids"][str(pid)]
    check("POST %s -> %s%s" % (mode, want_state, " with the real bid id" if want_state == "sent" else ""),
          bb["state"] == want_state and (want_txt in r7 if want_txt else r7 == "")
          and (bb.get("bid_id") == 9000 + pid if want_state == "sent" else not bb.get("bid_id")))
MODE["post"] = "ok"
n0 = nbids()
check("an uncertain bid is never retried", "already" in F.place("sandbox", "fd-sandbox-242", **pk) and nbids() == n0)
posts = [c for c in calls if c[1] == "POST"]
check("writes are never retried (one POST per attempt)", len(posts) == len({c[4]["project_id"] for c in posts}))
# Dot 12-24 22:10: pagination, receipts, exact reconcile, token bound across the sequence
print("-- review 2")
for n, mode in enumerate(["wrong_id", "altered"]):
    pid = 250 + n
    PROJECTS[pid] = proj(pid)
    dd_, _ = F.draft("sandbox", F.norm(PROJECTS[pid]), "exact approved text", 100, 3, now=now, **kw)
    approve(dd_)
    MODE["post"] = mode
    r8 = F.place("sandbox", dd_, **pk)
    check("receipt %s -> not counted as sent, kept blocked" % mode, "uncertain" in r8 and
          F.load("sandbox", S)["bids"][str(pid)]["state"] == "uncertain")
MODE["post"] = "ok"
PROJECTS[260] = proj(260)
for i in range(120):               # other bidders crowd the project's bid list: our bid is on page 3
    PLATFORM_BIDS.append({"id": 70000 + i, "project_id": 260, "bidder_id": 5000 + i, "amount": 50})
PLATFORM_BIDS.append({"id": 71000, "project_id": 260, "bidder_id": 777, "amount": 50, "retracted": True})
got = F.our_bids("sandbox", 260, 777, transport, SEC, S, now)
check("pagination reads to the end and finds our bid on page 3", got[1] == "" and [b["id"] for b in got[0]] == [71000])
F.BIDS_MAX_PAGES = 2
check("unfinished pagination -> not trusted (never 'no earlier bid')", F.our_bids(
    "sandbox", 260, 777, transport, SEC, S, now)[0] is None)
F.BIDS_MAX_PAGES = 10
MODE["bids_bad"] = True
PROJECTS[261] = proj(261)
d261, _ = F.draft("sandbox", F.norm(PROJECTS[261]), "t", 100, 3, now=now, **kw)
approve(d261)
n0 = nbids()
check("malformed bid list -> nothing sent", "could not check" in F.place("sandbox", d261, **pk) and nbids() == n0)
MODE["bids_bad"] = False
PROJECTS[262] = proj(262)
d262, _ = F.draft("sandbox", F.norm(PROJECTS[262]), "t", 100, 3, now=now, **kw)
approve(d262)


def rotating_fresh(pid):           # the token is replaced while we read
    json.dump({"sandbox": {"token": "TOK2", "created": now - 60}}, open(SEC, "w"))
    return F.norm(PROJECTS[pid])


n0 = nbids()
r9 = F.place("sandbox", d262, **dict(pk, fresh=rotating_fresh))
check("token rotated during the read sequence -> stopped, nothing sent", "token changed" in r9 and nbids() == n0
      and "262" not in F.load("sandbox", S)["bids"])
json.dump({"sandbox": {"token": "SANDTOK", "created": now - 86400}}, open(SEC, "w"))
check("a normal send is verified by GET bid id with the exact terms", F.place("sandbox", d262, **pk) == ""
      and F.load("sandbox", S)["bids"]["262"]["bid_id"] == 9262)
# (8) redirects refused by the real opener; reads retried, schema checked
check("real opener refuses redirects", F._NoRedirect().redirect_request(None, None, 302, "", {}, "http://x") is None)
flaky = {"n": 0}


def flaky_t(env, method, route, tok, query=None, body=None):
    flaky["n"] += 1
    if flaky["n"] == 1:
        raise TimeoutError("x")
    return 200, {"status": "success", "result": {"projects": []}}


check("a read is retried once after a network error", F.search("sandbox", "x", transport=flaky_t, now=now, **kw)[1] == ""
      and flaky["n"] == 2)
check("bad response shape -> refused", "shape" in F.search("sandbox", "x", transport=lambda *a: (
    200, {"status": "success", "result": {"projects": "nope"}}), now=now, **kw)[1])
check("non-JSON 200 -> refused", "shape" in F.call("sandbox", "GET", "/x", transport=lambda *a: (200, None), now=now,
                                                   **kw)[1])
# (1) production: FEE_VERIFIED alone unlocks nothing
PS = os.path.join(tmp, "prod.json")
json.dump({"sandbox": {"token": "SANDTOK", "created": now - 86400}, "prod": {"token": "PRODTOK", "created": now - 86400}},
          open(SEC, "w"))
setg(freelancer_bids_prod=True)
check("prod: fee verified but no preflight -> no draft", "no production preflight" in F.draft(
    "prod", F.norm(proj(300)), "t", 100, 3, now=now, secret=SEC, path=PS, gates=G)[1])
check("prod: no preflight -> place refused", "preflight" in F.place("prod", "x", transport=transport, secret=SEC, path=PS,
                                                                    gates=G, now=now))
good = {"by": "owner", "t": now - 3600, "account_eligible": True, "eligibility_evidence": "dashboard 12-24",
        "bids_left": 1, "balance": 25.0, "balance_needed": 20.0, "tax_rate": 0.2, "fee_floors": {"EUR": 4.5}}
for k, v, want in [("by", "dot", "by a person"), ("t", now - 8 * 86400, "older"), ("account_eligible", False, "eligibility"),
                   ("bids_left", None, "missing"), ("tax_rate", float("nan"), "missing"), ("balance", 10.0, "balance")]:
    setg(freelancer_bids_prod=True, freelancer_prod_preflight=dict(good, **{k: v}))
    check("prod preflight refused: %s=%r" % (k, v), want in F.preflight("prod", G, now)[1])
setg(freelancer_bids_prod=True, freelancer_prod_preflight=good)
check("prod: tax counted in the net (100 USD, cost 70 margin 10 -> refused at 20% tax)", "net" in F.draft(
    "prod", F.norm(proj(301)), "t", 100, 3, provider_cost=70, margin=10, now=now, secret=SEC, path=PS, gates=G)[1])
PROJECTS[302], PROJECTS[303] = proj(302), proj(303)
p1, _ = F.draft("prod", F.norm(PROJECTS[302]), "t", 100, 3, provider_cost=40, margin=10, now=now, secret=SEC, path=PS, gates=G)
p2, _ = F.draft("prod", F.norm(PROJECTS[303]), "t", 100, 3, provider_cost=40, margin=10, now=now, secret=SEC, path=PS, gates=G)
for x_ in (p1, p2):
    F.approve("prod", x_, "owner", "ok", F.load("prod", PS)["drafts"][x_]["digest"], verify=YES, path=PS, now=now)
ppk = dict(transport=transport, secret=SEC, path=PS, gates=G, now=now)
check("prod with a full preflight -> one bid", F.place("prod", p1, **ppk) == "")
check("plan bids left (1) honoured -> second refused", "no bids left" in F.place("prod", p2, **ppk))
# restart: state survives in the file (fresh module reload)
import importlib
F2 = importlib.reload(F)
check("restart: bids and drafts persist (idempotent)", len(F2.load("sandbox", S)["bids"]) >= 2
      and F2.load("sandbox", S)["bids"]["242"]["state"] == "uncertain")
check("separate stores per environment", F2.store("sandbox") != F2.store("prod"))
check("state lives outside the public repo", not F2.store("prod").startswith(F2.HERE))
check("status shows uncertain bids for a person to look at", F2.status("sandbox", S, G)["bids"]["uncertain"] == 4)
print("%d ok, %d fail" % (ok, fail))
sys.exit(1 if fail else 0)
