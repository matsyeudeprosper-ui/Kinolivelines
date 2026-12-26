"""12-22 night (owner pt 1): Facebook finds (kino_fb threads) enter the universal matchmaking - synthetic data, temp store"""
import os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
__import__("kino_source_registry").__dict__.update(STORE=__import__("os").path.join(__import__("tempfile").mkdtemp(), "sr.json"), LOG=__import__("os").path.join(__import__("tempfile").gettempdir(), "kino_sr_test.log"))   # 12-26: never the live source register
import kino_match as M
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
iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
FB = {"threads": {
    "fb-t-post-1": {"t": now - 3600, "where": "Test group", "post_url": "https://facebook.test/groups/1/posts/1",
                    "lead": "buyer wants a service in Testville Sat, budget 100 EUR", "post": "Qui peut faire X samedi ?"},
    "fb-t-post-2": {"where": "Test group", "post_url": "https://facebook.test/groups/1/posts/2", "lead": "older buyer, no t"},
    "fb-t-post-3": {"t": now - 9 * D, "where": "Test group", "lead": "too old"},
    "fb-t-post-4": {"t": now - 3600, "where": "Test group", "lead": "closed one"},
    "fb-t-group": {"t": now - 3600, "where": "Some group", "lead": ""}},
    "orders": [{"entry": "fb-t-post-2", "action": "wait", "at": iso(now - 3 * D)},
               {"entry": "fb-t-post-4", "action": "close_lost", "at": iso(now - 600)}]}
items = {x["url"]: x for x in M._fb_items(now, FB)}
check("a Facebook request becomes a demand profile", items.get("fb:fb-t-post-1", {}).get("side") == "demand"
      and "100 EUR" in items["fb:fb-t-post-1"]["text"] and items["fb:fb-t-post-1"]["src"] == "fb")
check("... fresh by the time Muse found it", items["fb:fb-t-post-1"]["fresh"] == "hot")
check("... no first-seen time: his first order on it dates it", items.get("fb:fb-t-post-2", {}).get("fresh") == "warm")
check("too old, closed on Facebook, or empty: not taken", not {"fb:fb-t-post-3", "fb:fb-t-post-4", "fb:fb-t-group"} & set(items))
check("the public post stays the source", M._pub_url(items["fb:fb-t-post-1"]) == "https://facebook.test/groups/1/posts/1")

# 12-23 owner: a member's Facebook request is hers only after her yes; before, it is matched to any provider
import hashlib
cid = lambda u: "k" + hashlib.sha1(("kino_fb:" + u).encode()).hexdigest()[:6]
FBm = {"threads": {"fb-%s-post-9" % cid("member-a"): {"t": now - 3600, "where": "G", "lead": "wants braids"},
                   "fb-%s-post-8" % cid("member-b"): {"t": now - 3600, "where": "G", "lead": "wants braids too"}},
       "orders": [], "clients": {"member-a": {"consent": "asked"}, "member-b": {"consent": "yes"}}}
mi = {x["url"]: x for x in M._fb_items(now, FBm)}
pa, pb = mi["fb:fb-%s-post-9" % cid("member-a")], mi["fb:fb-%s-post-8" % cid("member-b")]
check("no yes from the member yet: no mandate, open to other providers", pa.get("mandate") is None and M.mandate_pair_ok(pa, {"id": "s1"}))
check("member said yes: the request is hers only", (pb.get("mandate") or {}).get("member") == cid("member-b")
      and not M.mandate_pair_ok(pb, {"id": "s1"}))
tm = tempfile.mkdtemp(); sm = os.path.join(tm, "m.json")
M.intake(now, leads={}, suppliers={}, path=sm, fb=FBm)
FBm["clients"]["member-a"]["consent"] = "yes"
M.intake(now, leads={}, suppliers={}, path=sm, fb=FBm)
check("her later yes makes the same request hers", (M.load(sm)["profiles"][pa["id"]].get("mandate") or {}).get("member") == cid("member-a"))
FBm["clients"]["member-a"]["consent"] = "no"
M.intake(now, leads={}, suppliers={}, path=sm, fb=FBm)
check("a no withdraws it again", M.load(sm)["profiles"][pa["id"]].get("mandate") is None)

tmp = tempfile.mkdtemp(); st = os.path.join(tmp, "m.json")
n = M.intake(now, leads={}, suppliers={}, path=st, fb=FB)
d = M.load(st)
check("intake reads it into the same register as every lead", n == 2 and d["profiles"][M.pid("fb:fb-t-post-1")]["state"] == "unread")
check("a test store never reads the live Facebook book", M.intake(now, leads={}, suppliers={}, path=os.path.join(tmp, "m2.json")) == 0)
p = d["profiles"][M.pid("fb:fb-t-post-1")]
check("not checked for privacy yet -> not yet (12-23)", M.eligible(p, None, now, FB)[0] is None)
p = dict(p, privacy="ok")
check("eligible while open", M.eligible(p, None, now, FB)[0] is True)
check("closed on Facebook -> not eligible", M.eligible(dict(p, url="fb:fb-t-post-4"), None, now, dict(FB, threads=dict(FB["threads"])))[0] is False)
check("gone from the book -> not eligible", M.eligible(dict(p, url="fb:fb-x"), None, now, FB)[0] is False)
check("expired -> not eligible", M.eligible(dict(p, posted=now - 8 * D), None, now, FB)[0] is False)
check("the poster is never reached from here (only his order to Muse on Facebook)", M.door(p, {}) is None)
check("intake again with the same words: not read twice", M.intake(now, leads={}, suppliers={}, path=st, fb=FB) == 0)
# owner pt 4: opt-outs - a business he wrote to first can say stop; nobody on the list gets a letter
import kino_sales as KSa, kino_mail as KMl, kino_suppliers as KSu
_ml, _sl, _oo = M.load, KSu.load, KSa.opted_out
M.load = lambda path=None: {"matches": {"m1": {"contact": "shop@biz.test"}}, "profiles": {}}
KSu.load = lambda path=None: {"suppliers": {"s1": {"contact": {"channel": "email", "detail": "salon@biz.test"}}}}
check("a business he approached (match letter or registry contact) is known for its stop",
      KSa._we_approached("shop@biz.test") and KSa._we_approached("SALON@biz.test") and not KSa._we_approached("other@biz.test"))
M.load, KSu.load = _ml, _sl
KSa.opted_out = lambda a: a == "stop@biz.test"
r = KMl._send_one("stop@biz.test", "hello", "words")
check("a letter to someone on the opt-out list is not sent", r.get("ok") is False and "asked not to be written" in r.get("why", ""))
KSa.opted_out = _oo
print("\n%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
