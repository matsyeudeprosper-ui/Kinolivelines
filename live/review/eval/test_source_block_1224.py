"""AlloVoisins source block (CGU art. 10.1/11.1): synthetic only, temp store"""
import os, sys, tempfile, time, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_match as M
tmp = os.path.join(tempfile.mkdtemp(), "match.json")
ok = 0
def check(n, c):
    global ok
    print(("ok   " if c else "FAIL ") + n); ok += bool(c)
    if not c: sys.exit(1)
now = time.time()
check("allovoisins url blocked", M.source_blocked({"url": "https://www.allovoisins.com/demande/1"}))
check("where field blocked", M.source_blocked({"url": "x", "where": "AlloVoisins"}))
check("provider found FOR one blocked", M.source_blocked({"url": "https://garage.example", "leads": ["https://www.allovoisins.com/demande/2"]}))
check("other source fine", not M.source_blocked({"url": "https://bsky.app/profile/a/post/1", "where": "bluesky"}))
leads = {"https://www.allovoisins.com/demande/9": {"side": "demand", "text": "need a plumber test", "posted": now, "found": now},
         "https://bsky.app/profile/t/post/9": {"side": "demand", "text": "need a plumber test 2", "posted": now, "found": now}}
orig = M.side_of
M.side_of = lambda r: r.get("side")
sup = {"s1": {"status": "verified", "name": "Garage T", "leads": ["https://www.allovoisins.com/demande/9"]},
       "s2": {"status": "verified", "name": "Garage U", "leads": []}}
M.intake(now, leads=leads, suppliers=sup, path=tmp, fb={})
d = M.load(tmp)
urls = sorted(p["url"] for p in d["profiles"].values())
check("only independent lead + clean supplier entered", urls == ["https://bsky.app/profile/t/post/9", "supplier:s2"])
d["profiles"]["old"] = {"id": "old", "src": "lead", "url": "https://www.allovoisins.com/demande/5", "side": "demand",
                        "text": "private words", "posted": now, "fp": "z"}
json.dump(d, open(tmp, "w", encoding="utf-8"))
M.intake(now, leads={}, suppliers={}, path=tmp, fb={})
o = M.load(tmp)["profiles"]["old"]
check("old record closed, text dropped", (o.get("closed") or {}).get("source_blocked") and o.get("text") == "")
check("not eligible", M._eligible({"url": "https://www.allovoisins.com/demande/5", "side": "demand"}, {}, now)[0] is False)
# 12-24 (ChatGPT review): registry provenance
AV = "https://www.allovoisins.com/demande/7"
d = M.load(tmp)
d["profiles"]["reg1"] = {"id": "reg1", "src": "registry", "url": "supplier:r1", "side": "supply", "where": "registry", "text": "x",
                         "contact": "garage@r1.example"}
d["profiles"]["reg2"] = {"id": "reg2", "src": "registry", "url": "supplier:r2", "side": "supply", "where": "registry", "text": "y"}
json.dump(d, open(tmp, "w", encoding="utf-8"))
sup2 = {"r1": {"status": "verified", "name": "R1", "leads": [AV]},
        "r2": {"status": "verified", "name": "R2", "leads": [AV, "https://bsky.app/profile/x/post/2"]}}
M.intake(now, leads={}, suppliers=sup2, path=tmp, fb={})
P = M.load(tmp)["profiles"]
check("stored registry profile with only blocked provenance closed", (P["reg1"].get("closed") or {}).get("source_blocked"))
check("mixed independent evidence stays open", not P["reg2"].get("closed"))
check("send time: registry only-blocked not eligible", M._eligible({"src": "registry", "url": "supplier:r1"}, {}, now, sup2)[0] is False)
check("send time: mixed evidence eligible", M._eligible({"src": "registry", "url": "supplier:r2"}, {}, now, sup2)[0] is True)
check("send_block: blocked url even in a conversation", M.send_block(url=AV, path=tmp))
check("send_block: address from a blocked record", M.send_block(addr="garage@r1.example", path=tmp))
check("send_block: unrelated address passes", M.send_block(addr="someone@else.example", path=tmp) == "")
_ld = M.load
M.load = lambda *a, **k: (_ for _ in ()).throw(OSError("busy"))
check("send_block: unreadable + bound = not allowed", M.send_block(addr="a@b.c", path=tmp, bound=True) != "")
check("send_block: unreadable, not bound = unrelated mail passes", M.send_block(addr="a@b.c", path=tmp) == "")
M.load = _ld
M.side_of = orig
print("%d/16" % ok)
