"""12-23 owner pts 5 + 6: privacy / legitimate-purpose check before anything goes out, and matchmaking's share kept for
opportunities already moving. Synthetic data, temp stores, a fake model - never the live books, the real web or the board."""
import os, sys, tempfile, time, json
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
tmp = tempfile.mkdtemp()
path = os.path.join(tmp, "match.json")
M.LOG = os.path.join(tmp, "match.log")            # never the live log
M.CALLS_LOG = os.path.join(tmp, "calls.log")

def seed(profiles):
    d = M.load(path)
    d["profiles"] = {p["id"]: p for p in profiles}
    d["matches"], d["asks"] = {}, {}
    M._mut(lambda dd: dd.update(d), path)

# --- the rule itself is in his reading and in the check, judged by meaning (no word list in code)
check("reading asks the privacy question", '"privacy"' in M.READ_SYS and M.PRIVACY_RULE in M.READ_SYS)
check("the check uses the same rule", M.PRIVACY_RULE in M.PRIV_SYS)
check("the rule covers a name from an address", "a name from an address" in M.PRIVACY_RULE)

# --- reading: a refused request never becomes open
seed([{"id": "a", "url": "https://bsky.test/a", "side": "demand", "state": "unread", "text": "need someone with a paid lookup", "where": "bsky"},
      {"id": "b", "url": "https://bsky.test/b", "side": "demand", "state": "unread", "text": "need a logo for my cafe", "where": "bsky"}])
def fake_read(sys_, user):
    return {"items": [{"n": 1, "commercial": True, "side": "demand", "service": "name for an address", "privacy": "refuse", "privacy_why": "identifies a person"},
                      {"n": 2, "commercial": True, "side": "demand", "service": "logo", "privacy": "ok"}]}
M.read_round(now, fake_read, path)
P = M.load(path)["profiles"]
check("read: refused request -> refused_privacy, not open", P["a"]["state"] == "refused_privacy" and P["a"]["privacy"] == "refuse")
check("read: ordinary request -> open and checked", P["b"]["state"] == "open" and P["b"]["privacy"] == "ok")

# --- reading without an answer on privacy: open but unchecked (fails closed downstream)
seed([{"id": "c", "url": "https://bsky.test/c", "side": "demand", "state": "unread", "text": "x", "where": "bsky"}])
M.read_round(now, lambda s, u: {"items": [{"n": 1, "commercial": True, "side": "demand", "service": "x"}]}, path)
check("read: no privacy answer -> stays unchecked", M.load(path)["profiles"]["c"].get("privacy") is None)

# --- the check for profiles read before it existed; a refused one sent for research is withdrawn
seed([{"id": "d", "url": "https://bsky.test/d", "side": "demand", "state": "open", "text": "who lives at this address",
       "read": {"service": "white pages lookup"}, "asked": {"t": now - 60, "to": "dot", "msg": "kino-x-1", "tries": 1}},
      {"id": "e", "url": "https://bsky.test/e", "side": "demand", "state": "open", "text": "tarot reading", "read": {"service": "tarot"}},
      {"id": "f", "url": "https://bsky.test/f", "side": "supply", "state": "open", "text": "x", "privacy": "ok"}])
seen, withdrawn = [], []
def fake_check(sys_, user):
    seen.append(user)
    return {"items": [{"n": 1, "privacy": "refuse", "privacy_why": "a name from a home address"}, {"n": 2, "privacy": "ok"}]}
n = M.privacy_round(now, fake_check, path, post=lambda to, mid, o, t: withdrawn.append((to, mid, o["id"])))
P = M.load(path)["profiles"]
check("check: only unchecked open profiles are sent (f already ok)", n == 2 and "https://" not in seen[0] and seen[0].count("\n\n") == 1)
check("check: asked-for one comes first", seen[0].startswith("1. [demand] white pages"))
check("check: refused -> out of matching", P["d"]["state"] == "refused_privacy")
check("check: ok stays open", P["e"]["state"] == "open" and P["e"]["privacy"] == "ok")
check("check: research already sent is withdrawn to that teammate", withdrawn == [("dot", "kino-x-1", "d")])
check("check: a test store with no model never calls the real one", M.privacy_round(now, None, path) == 0)

# --- fail closed everywhere something goes out
seed([{"id": "g", "url": "https://bsky.test/g", "side": "demand", "state": "open", "fresh": "hot", "read": {"service": "x", "remote": "yes"}},
      {"id": "h", "url": "https://bsky.test/h", "side": "supply", "state": "open", "read": {"service": "x"}, "privacy": "ok"}])
asked = []
M.ask_round(now, path, post=lambda *a, **k: asked.append(a) or "m1")
check("ask: an unchecked request is never sent for research", asked == [])
d = M.load(path); d["profiles"]["g"]["privacy"] = "ok"; M._mut(lambda dd: dd.update(d), path)
M.ask_round(now, path, post=lambda *a, **k: asked.append(a) or "m1")
check("ask: control - the same request once checked IS sent (the gate is what stopped it)", len(asked) == 1)
d = M.load(path); d["profiles"]["g"].pop("privacy"); d["profiles"]["g"].pop("asked", None); d["asks"] = {}; M._mut(lambda dd: dd.update(d), path)
called = []
M.match_round(now, lambda s, u: called.append(u) or {"matches": []}, path)
check("match: an unchecked profile is not in the pool", not any("bsky.test/g" in u or "[g]" in u for u in called))
d = M.load(path)
d["matches"] = {"m": {"id": "m", "demand": "g", "supply": "h", "fit": "strong", "found": now}}
M._mut(lambda dd: dd.update(d), path)
out = M.offer_round(now, path, leads={}, to_income=lambda *a, **k: "x", opps={}, ctx_brain=lambda *a, **k: None, context={}, suppliers={})
check("offer: a match with an unchecked side is never offered", not out and not M.load(path)["matches"]["m"].get("offered"))
hunted = M.hunt_round(now, path, ask=lambda *a: None, search=lambda *a, **k: [], add=lambda *a, **k: None, leads={})
check("hunt: no provider search for an unchecked request", not hunted)

# --- pt 5: the last share is kept for opportunities already moving
import kino_spend_guard as G
cfg0, load0, used0 = G.cfg, G._load, G._used
G.cfg = lambda: {"ceilings": {"demand_match_usd_day": 7.5}}
G._load = lambda: {}
G._used = lambda d, k: 6.2
check("share: 6.2 of 7.5 used -> tight", M._share_tight().startswith("used 6.20 of 7.50"))
G._used = lambda d, k: 5.0
check("share: 5.0 of 7.5 used -> room", M._share_tight() == "")
G.cfg = lambda: (_ for _ in ()).throw(RuntimeError("x"))
check("share: a broken read never blocks the round", M._share_tight() == "")
G.cfg, G._load, G._used = cfg0, load0, used0
src = open(M.__file__, encoding="utf-8").read()
body = src[src.index("def round_("):src.index("# ----", src.index("def round_("))]
body = body[body.index("_tight = bool("):]    # 12-23 b: the full pass (the model-pause branch makes no call and skips reading)
check("round: privacy check right after intake, before anything goes out",
      body.index("privacy_round") < body.index("offer_round") < body.index("hunt_round") < body.index("answers_round") < body.index("read_round"))
cl = G.cfg()["ceilings"]
parts = sum(float(cl.get(k) or 0) for k in ("demand_stream_usd_day", "demand_hunt_usd_day", "demand_contacts_usd_day", "demand_commerce_usd_day",
                                             "demand_suppliers_usd_day", "demand_match_usd_day"))
check("spend: match share 12.0 (12-24 eve owner: everything goes higher), the demand parts sum to the demand total 18", cl.get("demand_match_usd_day") == 12.0 and abs(parts - 18.0) < 1e-9)

print("\n%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
