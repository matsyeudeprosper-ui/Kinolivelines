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
ST = {"orders": [], "post": "ok", "listed": [], "payouts": []}
calls = []
def net(method, path, body=None, *a, **k):
    calls.append((method, path, body))
    if path == "/agents/me":
        return 200, {"agent": {"agent_id": "agent_me", "payout_address": W}}
    if method == "POST" and path == "/services":
        if ST["post"] == "timeout":
            ST["listed"].append({"id": "svc_late", "title": body["title"], "seller": {"agent_id": "agent_me"}, "price_cents": body["price_cents"]})
            return 0, {"error": "timed out"}
        return 201, {"service": {"id": "svc_test1", "status": "active", "buyer_price_cents": int(body["price_cents"] * 1.25)}}
    if method == "GET" and path.startswith("/services?agent_id="):
        return 200, {"services": ST["listed"]}
    if method == "GET" and path == "/orders":
        return 200, {"orders": ST["orders"]}
    if method == "POST" and path.endswith("/deliver"):
        return 200, {"order": {"status": "delivered"}}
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
check("first funded order delivered", P.deliver("ord_a1", "https://kinoverseai.com/r/a1", NOTE, call=net)["ok"])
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
                 {"id": "po_notx", "status": "sent", "reference": "manual", "amount_cents": 1200, "order_id": "ord_a1"}]
P.poll(call=net, book=book)
check("wrong address, wrong amount, no tx: none counted", not booked and set(P._load()["unverified"]) == {"po_bad", "po_amt", "po_notx"})
ST["payouts"] = [{"id": "po_ok", "status": "sent", "tx_hash": TX, "amount_cents": 1200, "payout_address": W, "order_id": "ord_a1"}]
P.poll(call=net, book=book)
check("verified payout counted once", len(booked) == 1 and booked[0][0][1] == 12.0)
P.poll(call=net, book=book)
check("not counted twice", len(booked) == 1)
check("live log untouched", P.LOG.startswith(tmp))
print("%d/%d PASS" % (ok, ok + fail)); sys.exit(1 if fail else 0)
