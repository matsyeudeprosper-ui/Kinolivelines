"""kino_freelancer: official Freelancer API, seller side, disabled by default. Mock transport only - no network, no real
token (a fake one in a temp secret file), temp state, temp gates."""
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


def proj(pid, status="active", fe="open", bmin=30.0, bmax=250.0, cur="EUR", ptype="fixed"):
    return {"id": pid, "title": "Secure four WordPress sites", "status": status, "frontend_project_status": fe,
            "type": ptype, "budget": {"minimum": bmin, "maximum": bmax}, "currency": {"code": cur},
            "description": "synthetic", "bid_stats": {"bid_count": 3}}


PROJECTS = {1: proj(1), 2: proj(2, fe="frozen"), 3: proj(3, cur=""), 4: proj(4, bmax=40.0)}
calls = []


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
        return 200, {"status": "success", "result": {"id": 777}}
    if route == "/projects/0.1/bids/":
        return 200, {"status": "success", "result": {"id": 9000 + body["project_id"]}}
    return 404, {}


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
check("stated budget kept as given", P[1]["budget_min"] == 30.0 and P[1]["budget_max"] == 250.0 and P[1]["currency"] == "EUR")
fz = F.feasible(250.0, "EUR", 180.0, 40.0)
check("feasible: cost + margin + fee within max", fz["ok"] is True and fz["total"] <= 250)
check("infeasible: over the buyer's max", F.feasible(250.0, "EUR", 230.0, 40.0)["ok"] is False)
check("unknown budget -> None (negotiation not blocked, no number invented)", F.feasible(None, "", 100, 10)["ok"] is None)
check("other currency -> None (no guessed FX)", F.feasible(250.0, "EUR", 100, 10, bid_currency="USD")["ok"] is None)

# 3. drafts, human approval, gate, one bid per project, quota
did, why = F.draft("sandbox", P[1], "I can clean and harden the four sites.", 200, 3, provider_cost=120, margin=40,
                   path=S, now=now)
check("draft stored awaiting approval, nothing sent", did and F.load("sandbox", S)["drafts"][did]["state"] == "awaiting_approval"
      and not any(c[2] == "/projects/0.1/bids/" for c in calls))
check("second draft for the same project refused", F.draft("sandbox", P[1], "again", 200, 3, path=S, now=now)[0] is None)
check("infeasible draft refused", "not feasible" in F.draft("sandbox", P[4], "x", 35, 3, provider_cost=60, margin=10,
                                                           path=S, now=now)[1])
check("below the buyer's minimum refused", "minimum" in F.draft("sandbox", dict(P[4], id=44), "x", 10, 3, path=S, now=now)[1])
pk = dict(transport=transport, secret=SEC, path=S, gates=G, now=now)
check("not approved -> refused", "not approved" in F.place("sandbox", did, **dict(pk, gates=G))
      or "switched off" in F.place("sandbox", did, **pk))
check("Kino cannot approve its own draft", "never automatically" in F.approve("sandbox", did, "kino", "x", path=S))
check("approval needs evidence", "evidence" in F.approve("sandbox", did, "owner", "", path=S))
check("owner approves", F.approve("sandbox", did, "owner", "chat 12-24 22:40 'yes send'", path=S, now=now) == "")
check("gate off -> approved draft still not sent", "switched off" in F.place("sandbox", did, **pk)
      and not any(c[2] == "/projects/0.1/bids/" for c in calls))
json.dump({"freelancer_bids_sandbox": True}, open(G, "w"))
check("gate on + approved -> bid sent (sandbox)", F.place("sandbox", did, **pk) == "")
b = [c for c in calls if c[2] == "/projects/0.1/bids/"]
check("bid body: project, bidder self id, amount, description", len(b) == 1 and b[0][4]["bidder_id"] == 777
      and b[0][4]["project_id"] == 1 and b[0][4]["amount"] == 200)
check("same project never bid twice", "already" in F.place("sandbox", did, **pk) and len(
    [c for c in calls if c[2] == "/projects/0.1/bids/"]) == 1)
# project frozen between approval and sending
PROJECTS[5] = proj(5)
d5, _ = F.draft("sandbox", F.norm(PROJECTS[5]), "text", 100, 3, path=S, now=now)
F.approve("sandbox", d5, "owner", "ok", path=S, now=now)
PROJECTS[5]["frontend_project_status"] = "frozen"
check("re-read before sending: frozen -> not sent, draft expired", "no longer eligible" in F.place("sandbox", d5, **pk)
      and F.load("sandbox", S)["drafts"][d5]["state"] == "expired")
# automatic bid without approval
PROJECTS[6] = proj(6)
d6, _ = F.draft("sandbox", F.norm(PROJECTS[6]), "text", 100, 3, path=S, now=now)
check("unapproved (automatic) bid refused without a written exception", "written platform exception" in F.place("sandbox", d6, **pk))
json.dump({"freelancer_bids_sandbox": True, "freelancer_autobid_exception_sandbox": True}, open(G, "w"))
check("...a bare 'true' is not a written exception", "written platform exception" in F.place("sandbox", d6, **pk))
# prod: fee unverified -> no bid even with the gate on
json.dump({"freelancer_bids_prod": True}, open(G, "w"))
check("prod bid refused while the platform fee is unverified", "fee is not verified" in F.place("prod", "x", **dict(
    pk, path=os.path.join(tmp, "prod.json"))))
# quota
json.dump({"freelancer_bids_sandbox": True}, open(G, "w"))
F.BID_QUOTA_DAY = 2
PROJECTS[7] = proj(7)
d7, _ = F.draft("sandbox", F.norm(PROJECTS[7]), "t", 100, 3, path=S, now=now)
F.approve("sandbox", d7, "owner", "ok", path=S, now=now)
check("one more within quota sent", F.place("sandbox", d7, **pk) == "")
PROJECTS[8] = proj(8)
d8, _ = F.draft("sandbox", F.norm(PROJECTS[8]), "t", 100, 3, path=S, now=now)
F.approve("sandbox", d8, "owner", "ok", path=S, now=now)
check("daily quota reached -> refused", "quota" in F.place("sandbox", d8, **pk))
# restart: state survives in the file (fresh module reload)
import importlib
F2 = importlib.reload(F)
check("restart: bids and drafts persist (idempotent)", len(F2.load("sandbox", S)["bids"]) == 2)
check("separate stores per environment", F2.store("sandbox") != F2.store("prod"))
check("state lives outside the public repo", not F2.store("prod").startswith(F2.HERE))
print("%d ok, %d fail" % (ok, fail))
sys.exit(1 if fail else 0)
