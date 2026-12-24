"""12-24 (ChatGPT 20:14: two buyer research asks waited 279 min): a request whose reader could not tell remote/local and
found no place was dropped from research every round. Now it is searched as work at a distance (Dot, online); a known
local need with no place is still not asked. Synthetic data, temp store, no model, no send."""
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
S = os.path.join(tmp, "m.json"); now = 1_800_000_000.0
def prof(k, remote, sector, country=""):
    return {"id": k, "url": "x:" + k, "side": "demand", "src": "test", "state": "open", "privacy": "ok", "fresh": "hot",
            "posted": now, "found": now, "read": {"service": "s " + k, "sector": sector, "remote": remote, "country": country, "city": ""}}
M._mut(lambda d: d["profiles"].update(u=prof("u", "unknown", "CRM set-up"), l=prof("l", "no", "plumbing"),
                                       r=prof("r", "yes", "video editing")), S)
posts = []
def post(to, subj, body, lead, t):
    posts.append((to, subj, body)); return "kino-x-%d" % len(posts)
M.ask_round(now, S, post=post)
subj = " | ".join(s for _, s, _ in posts)
check("remote unknown, no place -> asked (was silently dropped)", "s u" in subj)
check("...to Dot, as work at a distance", any(to == "dot" and "s u" in s and "anywhere (work at a distance)" in b for to, s, b in posts))
check("a known local need with no place -> still not asked", "s l" not in subj)
check("remote work still asked", "s r" in subj)
# buyer first: an open (not hot) buyer is not capped at ASK_BASE while providers use the full ceiling
S3 = os.path.join(tmp, "m3.json")
def fill(d):
    d["asks"].update({"old%d" % i: {"t": now - 600, "to": "x", "answered": True} for i in range(M.ASK_BASE + 1)})
    q = prof("o", "yes", "CRM consulting"); q["fresh"] = "open"; d["profiles"]["o"] = q
M._mut(fill, S3)
posts.clear(); M.ask_round(now, S3, post=post)
check("an open buyer past ASK_BASE (under ASK_MAX) is still asked", any("s o" in s for _, s, _ in posts))
print("%d ok, %d failed" % (ok, fail)); sys.exit(1 if fail else 0)
