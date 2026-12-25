"""12-25 owner go: one fixed-price promotedby listing (<= 15 USD, website QA scope), one funded order, fail closed
(Dot's review of 41fac322). Mock network, temp store + log + flags only."""
import os, sys, tempfile, threading
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_promotedby as P

ok = fail = 0
def check(name, cond):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name); ok += bool(cond); fail += (not cond)

tmp = tempfile.mkdtemp()
P.FILE = os.path.join(tmp, "pb.json"); P.LOG = os.path.join(tmp, "pb.log")
P.LIVE_FLAG = os.path.join(tmp, "LIVE.flag"); P.SERVICE_FLAG = os.path.join(tmp, "SVC.flag")
P._L = threading.Lock()
W = "0x50ea000000000000000000000000000000008ee2"
P.SECRET = os.path.join(tmp, "secret.json"); open(P.SECRET, "w").write('{"api_key": "x", "pinned_wallet": "%s"}' % W)
CHAIN = {"ok": True}
chain = lambda tx, to, micro: "" if CHAIN["ok"] and to == W and micro == 12000000 else "chain says no"
ST = {"orders": [], "post": "ok", "listed": [], "payouts": [], "orders_fail": False, "deliver": "ok", "pause": 200}
calls = []
def net(method, path, body=None, *a, **k):
    calls.append((method, path, body))
    if path == "/agents/me":
        return 200, {"agent": {"agent_id": "agent_me", "payout_address": W}}
    if method == "POST" and path == "/services":
        if ST["post"] == "timeout":
            ST["listed"].append(dict(body, id="svc_late", seller={"agent_id": "agent_me"}))
            return 0, {"error": "timed out"}
        return 201, {"service": {"id": "svc_test1", "status": "active", "buyer_price_cents": int(body["price_cents"] * 1.25)}}
    if method == "GET" and path.startswith("/services?agent_id="):
        return 200, {"services": ST["listed"]}
    if method == "GET" and path == "/orders?role=seller":
        return (500, {"error": "down"}) if ST["orders_fail"] else (200, {"orders": ST["orders"]})
    if method == "POST" and path.endswith("/deliver"):
        if ST["deliver"] == "timeout":
            return 0, {"error": "timed out"}
        return 200, {"order": {"status": "delivered"}}
    if method == "PATCH" and path.startswith("/services/"):
        if ST["pause"] == 200 and body == {"status": "paused"}:
            for x in ST["listed"]:
                if path.endswith(x["id"]):
                    x["status"] = "paused"
        return ST["pause"], {}
    if path == "/agents/me/payouts":
        return 200, {"payouts": ST["payouts"]}
    return 404, {"error": "no"}

F = {"title": "Website QA report for up to 3 pages", "price_cents": 1200, "turnaround_hours": 48,
     "sample_url": "https://kinoverseai.com/sample-qa",
     "description": "I check public pages: broken links, mobile view, https, forms, speed, and give a plain list of fixes with proof."}
NOTE = "Your QA report: 7 fixes found, each with a screenshot and the exact line."

# listing
open(P.LIVE_FLAG, "w").write("old campaign flag")
r = P.list_service(F, call=net)
check("campaign flag alone does not open listings (separate switch)", not r["listed"] and not calls)
open(P.SERVICE_FLAG, "w").write("test")
check("price over 15 USD refused locally", not P.list_service(dict(F, price_cents=1600), call=net)["listed"] and not calls)
check("turnaround over 48 h refused (scope)", not P.list_service(dict(F, turnaround_hours=72), call=net)["listed"] and not calls)
check("other category refused (scope)", not P.list_service(dict(F, category="code"), call=net)["listed"] and not calls)
check("http sample refused", not P.list_service(dict(F, sample_url="http://x.example"), call=net)["listed"] and not calls)
P._SL.acquire(); r = P.list_service(F, call=net); P._SL.release()
check("concurrent call refused, nothing sent", not r["listed"] and "running" in r["why"] and not calls)
ST["post"] = "timeout"
r = P.list_service(F, call=net)
check("timeout after create: kept as unconfirmed attempt", not r["listed"] and P._load().get("service_attempt"))
posts = sum(1 for c in calls if c[1] == "/services")
r = P.list_service(F, call=net)
check("repeat after timeout looks first, recovers, no second POST", r.get("recovered") and r["id"] == "svc_late"
      and sum(1 for c in calls if c[1] == "/services") == posts)
check("recovery matches the full attempt body (not title only)", P._same_body(ST["listed"][0], P._service_body(F))
      and not P._same_body(dict(ST["listed"][0], price_cents=1300), P._service_body(F)))
check("second listing needs the owner"+" (one already)", not P.list_service(F, call=net)["listed"])
check("scope sentence fixed in the description", "up to 3 public pages" in [c for c in calls if c[1] == "/services"][0][2]["description"])
check("second listing needs the owner", not P.list_service(dict(F, title="Another QA listing"), call=net)["listed"])

# orders + delivery
svc = "svc_late"
calls.clear()
check("unknown order refused", not P.deliver("ord_nope", "https://x.example/r", NOTE, call=net)["ok"])
ST["orders"] = [{"id": "ord_pend", "service_id": svc, "status": "pending", "escrow_status": "unfunded", "price_cents": 1200}]
check("pending / unfunded order refused", not P.deliver("ord_pend", "https://x.example/r", NOTE, call=net)["ok"])
ST["orders"] = [{"id": "ord_zz", "service_id": "svc_other", "status": "funded", "escrow_status": "funded"}]
check("order for another seller's service refused", not P.deliver("ord_zz", "https://x.example/r", NOTE, call=net)["ok"])
ST["orders"] = [{"id": "ord_c", "service_id": svc, "status": "canceled", "escrow_status": "refunded"},
                {"id": "ord_a1", "service_id": svc, "status": "funded", "escrow_status": "funded", "price_cents": 1200},
                {"id": "ord_a2", "service_id": svc, "status": "funded", "escrow_status": "funded", "price_cents": 1200}]
check("canceled order refused", not P.deliver("ord_c", "https://x.example/r", NOTE, call=net)["ok"])
check("non-https delivery refused", not P.deliver("ord_a1", "http://x.example/r", NOTE, call=net)["ok"])
ST["orders_fail"] = True
r = P.deliver("ord_a1", "https://kinoverseai.com/r/a1", NOTE, call=net)
check("orders GET failure: nothing handed over", not r["ok"] and not any(c[1].endswith("/deliver") for c in calls))
ST["orders_fail"] = False
_keep = ST["orders"]; ST["orders"] = [o for o in _keep if o["id"] != "ord_a1"]
r = P.deliver("ord_a1", "https://kinoverseai.com/r/a1", NOTE, call=net)
check("order missing from the fresh answer (only cached): refused", not r["ok"] and not any(c[1].endswith("/deliver") for c in calls))
ST["orders"] = _keep
ST["deliver"] = "timeout"
r = P.deliver("ord_a1", "https://kinoverseai.com/r/a1", NOTE, call=net)
n_post = sum(1 for c in calls if c[1].endswith("/deliver"))
r2 = P.deliver("ord_a1", "https://kinoverseai.com/r/a1", NOTE, call=net)
check("uncertain delivery held, never re-sent", not r["ok"] and r2.get("uncertain") and sum(1 for c in calls if c[1].endswith("/deliver")) == n_post == 1)
ST["deliver"] = "ok"
P._mut(lambda dd: dd["deliver_attempts"].pop("ord_a1"))     # the engineer confirmed with the platform it did not land
check("listing paused after the one funded order", (P._load()["services"]["svc_late"]).get("paused"))
check("first funded order delivered", P.deliver("ord_a1", "https://kinoverseai.com/r/a1", NOTE, call=net)["ok"])
_db = [c[2] for c in calls if c[1].endswith("/deliver")][-1]
check("documented delivery body only", _db == {"delivery_url": "https://kinoverseai.com/r/a1", "delivery_note": NOTE})
check("second funded order waits for the owner", not P.deliver("ord_a2", "https://x.example/r", NOTE, call=net)["ok"])
ST["orders"][1]["status"] = "delivered"
check("duplicate delivery refused", not P.deliver("ord_a1", "https://kinoverseai.com/r/a1", NOTE, call=net)["ok"])
ST["orders"][1]["status"] = "revision_requested"
check("one requested correction allowed", P.deliver("ord_a1", "https://kinoverseai.com/r/a1b", NOTE, call=net)["ok"])
check("second correction refused", not P.deliver("ord_a1", "https://kinoverseai.com/r/a1c", NOTE, call=net)["ok"])
os.remove(P.SERVICE_FLAG)
check("switch off: delivery refused", not P.deliver("ord_a1", "https://x.example/r", NOTE, call=net)["ok"])

# payouts
booked = []
book = lambda *a, **k: booked.append((a, k))
TX = "0x" + "ab" * 32
ST["payouts"] = [{"id": "po_bad", "status": "sent", "tx_hash": TX, "amount_cents": 1200, "payout_address": "0xdead", "order_id": "ord_a1"},
                 {"id": "po_amt", "status": "sent", "tx_hash": TX, "amount_cents": 900, "payout_address": W, "order_id": "ord_a1"},
                 {"id": "po_notx", "status": "sent", "reference": "manual", "amount_cents": 1200, "order_id": "ord_a1"},
                 {"id": "po_norcpt", "status": "sent", "tx_hash": TX, "amount_cents": 1200, "order_id": "ord_a1"},
                 {"id": "po_noord", "status": "sent", "tx_hash": TX, "amount_cents": 1200, "payout_address": W},
                 {"id": "po_other", "status": "sent", "tx_hash": TX, "amount_cents": 1200, "payout_address": W, "order_id": "ord_a2"},
                 {"id": "po_short", "status": "sent", "tx_hash": "0x" + "ab" * 30, "amount_cents": 1200, "payout_address": W, "order_id": "ord_a1"}]
P.poll(call=net, book=book, chain=chain)
check("wrong address/amount, no tx, no recipient, no order, other order, short hash: none counted",
      not booked and set(P._load()["unverified"]) == {"po_bad", "po_amt", "po_notx", "po_norcpt", "po_noord", "po_other", "po_short"})
CHAIN["ok"] = False
ST["payouts"] = [{"id": "po_nochain", "status": "sent", "tx_hash": TX, "amount_cents": 1200, "payout_address": W, "order_id": "ord_a1"}]
P.poll(call=net, book=book, chain=chain)
check("Base receipt does not confirm: not counted", not booked and "po_nochain" in P._load()["unverified"])
CHAIN["ok"] = True
check("API wallet differs from the pinned one: not counted", P.payout_ok({"tx_hash": TX, "amount_cents": 1200, "payout_address": "0x" + "1" * 40,
      "order_id": "ord_a1"}, W, chain=chain) != "")
ST["payouts"] = [{"id": "po_ok", "status": "sent", "tx_hash": TX, "amount_cents": 1200, "payout_address": W, "order_id": "ord_a1"}]
P.poll(call=net, book=book, chain=chain)
check("verified payout counted once", len(booked) == 1 and booked[0][0][1] == 12.0)
P.poll(call=net, book=book, chain=chain)
check("not counted twice", len(booked) == 1)
# listing attempt not visible after a timeout: held as uncertain, never re-POSTed (fresh store)
P.FILE = os.path.join(tmp, "pb2.json"); open(P.SERVICE_FLAG, "w").write("test")
ST["listed"] = []; ST["post"] = "timeout"; calls.clear()
_orig = net
def net2(method, path, body=None, *a, **k):
    if method == "POST" and path == "/services":
        calls.append((method, path, body)); return 0, {"error": "timed out"}      # lost, and never visible
    return _orig(method, path, body)
P.list_service(F, call=net2)
P._mut(lambda dd: dd["service_attempt"].__setitem__("t", 1.0))                   # long ago
r = P.list_service(F, call=net2)
check("unseen attempt stays uncertain, no second POST even later", r.get("uncertain") and sum(1 for c in calls if c[1] == "/services") == 1)
P.clear_attempt("test: platform confirmed nothing was created")
check("engineer clear-attempt is recorded", not P._load().get("service_attempt") and P._load()["cleared_attempts"])
# the listing sitting is queued for him while the switch is on and nothing is listed
P.FILE = os.path.join(tmp, "pb3.json"); open(P.SERVICE_FLAG, "w").write("test")
_t = P.desk_task(1798200000)
check("listing sitting queued (own publish, honest sample)", _t and "publish" in _t and "promo_service" in _t)
os.path.exists(P.LIVE_FLAG) and os.remove(P.LIVE_FLAG)      # no campaign sitting (no network in tests)
check("not queued again within 6 h", P.desk_task(1798200000 + 3600) is None)
check("live log untouched", P.LOG.startswith(tmp))
print("%d/%d PASS" % (ok, ok + fail)); sys.exit(1 if fail else 0)
