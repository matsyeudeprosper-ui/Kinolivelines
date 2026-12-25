"""12-25 (Muse escalation): a parked request (platform-only buyer) had 'background research: match' pending 242 min -
match_round skips parked requests, the planner did not. Synthetic profiles, temp store, no model, no send."""
import os, sys, tempfile, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_match as M
import kino_demand as KD
tmp = tempfile.mkdtemp()
M.STORE = os.path.join(tmp, "never_live.json"); M.LOG = os.path.join(tmp, "m.log")
ST = os.path.join(tmp, "match.json")
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)


now = 1_800_000_000.0
CTX = {"genuine_buyer": True, "still_open": True, "contact_ok": True, "open_to_paid": True}
L = {"u:board": {"where": "web", "klass": "confirmed_open", "found": now, "posted": now, "ctx": CTX,
                 "reach": {"state": "unreachable", "off_board_ok": False, "channel": None, "why": "platform only"}},
     "u:free": {"where": "web", "klass": "confirmed_open", "found": now, "posted": now, "ctx": CTX,
                "reach": {"state": "found", "off_board_ok": True, "channel": "email"}}}
KD._j = lambda _p: {"leads": L}


def dem(k, url):
    return {"id": k, "url": url, "side": "demand", "src": "lead", "state": "open", "privacy": "ok", "fresh": "day",
            "posted": now - 90000, "found": now - 90000, "fp": "fp" + k, "read_at": now - 90000, "matched_at": now - 80000,
            "last_match": {"n": 0}, "route": {"route": "external", "model": "matchmaking", "fp": "fp" + k}, "read": {"service": "web development", "sector": "web", "remote": "yes", "country": ""}}


sup = {"id": "s1", "side": "supply", "src": "registry", "state": "open", "read_at": now - 100, "fp": "fps1",
       "read": {"service": "web development", "sector": "web", "remote": "yes", "country": ""}}
d = {"profiles": {"b": dem("b", "u:board"), "f": dem("f", "u:free"), "s1": sup}, "matches": {}}
d["profiles"]["b"]["next"] = {"research": {"step": "match", "since": now - 242 * 60, "tries": 0, "due": now}}
json.dump(d, open(ST, "w"))
check("parked verdict holds for the platform-only request", M.parked(d["profiles"]["b"], None, L).startswith("parked:"))
M._pool_grew = lambda p, dd, last: True          # a provider read after its last matching (the real case)
M._share_tight = lambda: ""
M.ruled_out = lambda *a, **k: {}               # his own gates are tested elsewhere
M.note_next(ST, now, set(), "research", leads=L, fetch=lambda *a, **k: None)
d2 = json.load(open(ST))
nb, nf = d2["profiles"]["b"].get("next") or {}, d2["profiles"]["f"].get("next") or {}
check("parked request: no research step left (nobody takes it)", not (nb.get("research") or {}).get("step"))
check("parked request: the reason is written, with how it reopens", "parked:" in (nb.get("why") or "") and "reopens" in nb["why"])
check("open request with a permitted route still gets 'match'", (nf.get("research") or {}).get("step") == "match")
L["u:board"]["reach"] = {"state": "found", "off_board_ok": True, "channel": "email"}
M.note_next(ST, now + 60, set(), "research", leads=L, fetch=lambda *a, **k: None)
check("a permitted route found -> the step comes back by itself",
      ((json.load(open(ST))["profiles"]["b"].get("next") or {}).get("research") or {}).get("step") == "match")
print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
