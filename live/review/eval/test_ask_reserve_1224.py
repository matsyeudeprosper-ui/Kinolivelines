"""12-24 (Muse: Hair Tendance asked at 19:20 and again at 19:30): a restart killed the round after the request was written but
before it was recorded, so the next round asked again. The ask is now reserved before sending. Synthetic data, temp store,
no model, no send."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_match as M
tmp = tempfile.mkdtemp()
M.STORE = os.path.join(tmp, "never_live.json"); M.LOG = os.path.join(tmp, "m.log")
M.outside_ok = lambda p: True
ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)
now = 1_800_000_000.0
def prof(k):
    return {"id": k, "url": "x:" + k, "side": "supply", "src": "test", "state": "open", "privacy": "ok", "fresh": "",
            "verified": True, "posted": now, "found": now, "fp": "fp" + k,
            "read": {"service": "s " + k, "sector": "hair salon", "remote": "no", "country": "FR", "city": "Testville"}}
class Killed(BaseException):
    pass
def dying(to, subj, body, lead, t):
    raise Killed()                                   # the process dies mid-send: the request may already be out
S = os.path.join(tmp, "a.json")
M._mut(lambda d: d["profiles"].update(h=prof("h")), S)
try:
    M.ask_round(now, S, post=dying)
except Killed:
    pass
d = M.load(S)
key = "supply|hair salon|FR|testville"
check("a crash mid-send leaves the ask reserved", key in d["asks"] and d["profiles"]["h"].get("asked", {}).get("tries") == 1)
posts = []
def post(to, subj, body, lead, t):
    posts.append(subj); return "kino-x-%d" % len(posts)
M.ask_round(now + 600, S, post=post)
check("the next round does NOT ask the same thing again", posts == [])
S2 = os.path.join(tmp, "b.json")
M._mut(lambda d: d["profiles"].update(h=prof("h")), S2)
def fails(to, subj, body, lead, t):
    raise RuntimeError("bridge down")
M.ask_round(now, S2, post=fails)
d2 = M.load(S2)
check("a clean send failure gives the reservation back", key not in d2["asks"] and not d2["profiles"]["h"].get("asked"))
M.ask_round(now + 60, S2, post=post)
d2 = M.load(S2)
check("...so the ask goes out on the next round", len(posts) == 1)
check("a sent ask is recorded with its message id and one try", d2["asks"][key]["msg"] == "kino-x-1"
      and d2["profiles"]["h"]["asked"]["tries"] == 1 and d2["profiles"]["h"]["asked"]["msg"] == "kino-x-1")
print("%d ok, %d failed" % (ok, fail)); sys.exit(1 if fail else 0)
