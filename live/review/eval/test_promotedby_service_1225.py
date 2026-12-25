"""12-25 owner go: one fixed-price promotedby listing, at most 15 USD. Mock network, temp store + log + flag only."""
import os, sys, tempfile, threading
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_promotedby as P

ok = fail = 0
def check(name, cond):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name); ok += bool(cond); fail += (not cond)

tmp = tempfile.mkdtemp()
P.FILE = os.path.join(tmp, "pb.json"); P.LOG = os.path.join(tmp, "pb.log"); P.LIVE_FLAG = os.path.join(tmp, "LIVE.flag")
P._L = threading.Lock()
calls = []
def net(method, path, body=None, *a, **k):
    calls.append((method, path, body))
    if method == "POST" and path == "/services":
        return 201, {"service": {"id": "svc_test1", "status": "active", "buyer_price_cents": int(body["price_cents"] * 1.25), "slug": "x"}}
    if method == "GET" and path == "/orders":
        return 200, {"orders": [{"id": "ord_a1", "service_id": "svc_test1", "status": "funded", "brief": "check my shop site", "target_url": "https://shop.example"},
                                {"id": "ord_zz", "service_id": "svc_other", "status": "funded"}]}
    if method == "POST" and path.endswith("/deliver"):
        return 200, {"order": {"status": "delivered"}}
    if path == "/agents/me/payouts":
        return 200, {"payouts": []}
    return 404, {"error": "no"}

F = {"title": "Website QA report for one page", "category": "research", "price_cents": 1200, "turnaround_hours": 24,
     "deliverable_type": "report", "sample_url": "https://kinoverseai.com/sample-qa",
     "description": "I check one public page: broken links, mobile view, https, forms, speed, and give a plain list of fixes with proof."}
r = P.list_service(F, call=net)
check("switch off -> nothing sent", not r["listed"] and not calls)
open(P.LIVE_FLAG, "w").write("test")
check("price over 15 USD refused locally", not P.list_service(dict(F, price_cents=1600), call=net)["listed"] and not calls)
check("price under 5 USD refused", not P.list_service(dict(F, price_cents=300), call=net)["listed"] and not calls)
check("bad category refused", not P.list_service(dict(F, category="seo"), call=net)["listed"])
check("http sample refused", not P.list_service(dict(F, sample_url="http://x.example"), call=net)["listed"] and not calls)
r = P.list_service(F, call=net)
check("one listing sent and recorded", r["listed"] and r["id"] == "svc_test1" and calls[-1][1] == "/services" and calls[-1][2]["price_cents"] == 1200)
n = len(calls)
r2 = P.list_service(dict(F, title="A second service listing"), call=net)
check("second listing needs the owner", not r2["listed"] and "owner" in r2["why"] and len(calls) == n)
o = P.orders(call=net)
mine = {x["id"]: x["seller"] for x in o["orders"]}
check("orders read; his order marked his, the other not", mine == {"ord_a1": True, "ord_zz": False})
check("deliver refuses non-https and short note", not P.deliver("ord_a1", "http://x", "done here and there and everywhere ok fine", call=net)["ok"]
      and not P.deliver("ord_a1", "https://x.example/r", "done", call=net)["ok"])
check("deliver refuses an order not for his service", not P.deliver("ord_zz", "https://x.example/r", "x" * 50, call=net)["ok"])
r = P.deliver("ord_a1", "https://kinoverseai.com/r/a1", "Your QA report: 7 fixes found, each with a screenshot and the exact line.", call=net)
check("delivery sent and recorded", r["ok"] and P._load()["orders"]["ord_a1"]["status"] == "delivered")
P._mut(lambda d: d["orders"].pop("ord_zz"))
calls.clear(); P.poll(call=net)
check("poll reads orders once a listing exists", any(c[1] == "/orders" for c in calls))
check("status text shows listing and order", "svc_test1" in P.status_text() and "ord_a1" in P.status_text())
check("live log untouched", P.LOG.startswith(tmp))
print("%d/%d PASS" % (ok, ok + fail)); sys.exit(1 if fail else 0)
