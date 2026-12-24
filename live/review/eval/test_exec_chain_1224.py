"""12-24 execution audit (owner+GPT): phantom retries closed with a reason, provider-side matching only for registry
providers, consented providers read + matched even with the share tight - synthetic data, temp stores, never live"""
import os, sys, tempfile, time, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_match as M, kino_suppliers as KS
M.STORE = os.path.join(tempfile.mkdtemp(), "never_live.json")
ok = fail = 0
def check(name, cond):
    global ok, fail
    if cond: ok += 1; print("ok   ", name)
    else: fail += 1; print("FAIL ", name)
now = time.time()
S = os.path.join(tempfile.mkdtemp(), "m.json")
fp = "fp1"
rt = {"route": "external", "fp": fp, "by": "judgement"}
base = {"side": "demand", "state": "open", "privacy": "ok", "src": "lead", "fresh": "hot", "first": now - 600,
        "fp": fp, "route": rt, "matched_at": now - 500, "last_match": {"n": 0}}
P = {"no": dict(base, id="no", url="https://x.test/no"), "gone": dict(base, id="gone", url="https://x.test/gone"),
     "yes": dict(base, id="yes", url="https://x.test/yes"),
     "talk": dict(base, id="talk", url="https://x.test/talk", early={"t": now - 100})}
M._mut(lambda d: d["profiles"].update(P), S)
leads = {"https://x.test/no": {"found": now - 600, "ctx": {"genuine_buyer": True, "still_open": True, "contact_ok": False}},
         "https://x.test/talk": {"found": now - 600, "ctx": {"genuine_buyer": True, "still_open": True, "contact_ok": False}},
         "https://x.test/yes": {"found": now - 600, "ctx": {"genuine_buyer": True, "still_open": True, "contact_ok": True}}}
_el = M.eligible   # the eligible case: classify() itself is covered by its own suites
M.eligible = lambda p, l=None, n=None, sup=None: (True, "") if p["id"] == "yes" else _el(p, l, n, sup)
g = M.ruled_out(M.load(S), now, S, leads)
check("contact not welcome -> ruled out", g.get("no") == "contact not welcome")
check("gone from his records -> ruled out", g.get("gone") == "no longer in his records")
check("an eligible request is not touched", "yes" not in g)
check("someone already talking is never closed here", "talk" not in g)
check("a test store without leads never reads the live books", M.ruled_out(M.load(S), now, S) == {})
M.note_next(S, now, set(), "research", leads=leads)
d = M.load(S)["profiles"]
check("note_next closes ruled-out ones with the reason", "contact not welcome" in (d["no"].get("closed") or {}).get("why", ""))
check("... and no step is planned for them any more", not (d["no"]["next"].get("research") or {}).get("step"))
check("... the eligible one keeps its life", not d["yes"].get("closed"))
check("closed ones leave the hot list", "no" not in M.hot_work(M.load(S), now, "research", all_due=True))

# provider-side matching: registry only
S2 = os.path.join(tempfile.mkdtemp(), "m2.json")
dem = dict(base, id="d1", url="https://x.test/d1", matched_at=None, last_match={}, text="faux locks Juvisy")
del dem["matched_at"]
sl = {"id": "s_lead", "side": "supply", "state": "open", "privacy": "ok", "src": "lead", "url": "https://x.test/s1", "read_at": now}
sr = {"id": "s_reg", "side": "supply", "state": "open", "privacy": "ok", "src": "registry", "url": "supplier:salon.test", "read_at": now}
M._mut(lambda d: d["profiles"].update({"d1": dem, "s_lead": sl, "s_reg": sr}), S2)
M._compatible = lambda a, b: True
_oo = M.outside_ok; M.outside_ok = lambda p: True
seen = []
def ask(sys_, user):
    seen.append(user.split("\n", 1)[0]); return {"matches": [], "approach": "none", "earn": "", "missing": ""}
M._calls_left = lambda d, n: 99
M._spend = lambda *a, **k: None
res = M.match_round(now, ask, S2)
ids = [k for k, _ in res]
check("the request itself is matched", "d1" in ids)
check("a registry provider is matched from its side", "s_reg" in ids)
check("a scraped provider is NOT matched from its side (the request's rematch covers it)", "s_lead" not in ids)
M.outside_ok = _oo

# consented providers: found even when nothing is in progress
S3 = os.path.join(tempfile.mkdtemp(), "m3.json")
pr = {"id": "p_yes", "side": "supply", "state": "unread", "src": "registry", "url": "supplier:instagram.com/yes_style"}
pn = {"id": "p_cold", "side": "supply", "state": "unread", "src": "registry", "url": "supplier:cold.test"}
M._mut(lambda d: d["profiles"].update({"p_yes": pr, "p_cold": pn}), S3)
sup = {"suppliers": {"instagram.com/yes_style": {"id": "instagram.com/yes_style", "status": "consented",
       "consents": {"c1": {"state": "yes"}}}, "cold.test": {"id": "cold.test", "status": "found"}}}
json.dump(sup, open(S3 + ".suppliers", "w"))
_u = KS.usable; KS.usable = lambda s: s.get("status") == "consented"
_l = KS.load; KS.load = lambda path=None: json.load(open(path))
c = M.consented_ids(M.load(S3), S3)
check("a provider who agreed in writing is picked for read + match", c == {"p_yes"})
KS.usable, KS.load = _u, _l
calls = []
M.committed_ids = lambda d, n: set()
M.read_round = lambda n, a, p: calls.append(("read", set(M._SCOPE.v[1]))) or 0
M.privacy_round = lambda n, a, p: 0
M.match_round = lambda n, a, p: calls.append(("match", set(M._SCOPE.v[1]))) or []
M.hunt_round = lambda n, p, a=None: []
M.consented_ids = lambda d, path=None: {"p_yes"}
M._found_for = lambda d, ids, path: set()
R = {}
M._live_round(now, None, S3, R)
check("live lane runs for a consented provider even with no request in progress", ("read", {"p_yes"}) in calls and ("match", {"p_yes"}) in calls)
# a Git outage never turns one research request into many: written = sent (12-24: 33 copies of one Juvisy ask)
import kino_coordination as KCo, kino_review as KRv
written = []
_w, _c, _db = KCo.write_files, KCo.commit_push, KCo.doorbell
KCo.write_files = lambda msgs, repo=None: written.extend(m["id"] for m in msgs) or ["x"]
KCo.commit_push = lambda paths, msg, repo=None: False
KCo.doorbell = lambda msgs: None
M._log = lambda line: None
KRv._log = lambda line: None
try:
    mid = M._post("muse", "FIND PROVIDERS: test", "synthetic body", None, now)
    check("a failed push still returns the message id (no retry loop)", mid in written)
except Exception as e:
    check("a failed push still returns the message id (no retry loop): %s" % e, False)
try:
    KRv._post({"id": "rev-test-1", "to": ["dot"]})
    check("a review request whose push failed is not reviewed twice (no exception)", True)
except Exception as e:
    check("a review request whose push failed is not reviewed twice: %s" % e, False)
KCo.write_files, KCo.commit_push, KCo.doorbell = _w, _c, _db
# a deleted public post is closed with its reason, looked at once per 2 h, never on the fast lane, never once contacted
S4 = os.path.join(tempfile.mkdtemp(), "m4.json")
d4 = {"profiles": {
    "g1": {"id": "g1", "side": "demand", "state": "open", "url": "at://did:plc:test/app.bsky.feed.post/gone1", "src": "lead"},
    "a1": {"id": "a1", "side": "demand", "state": "open", "url": "https://masto.test/@x/1", "src": "lead"},
    "c1": {"id": "c1", "side": "demand", "state": "open", "url": "at://did:plc:test/app.bsky.feed.post/gone2", "src": "lead"},
    "s1": {"id": "s1", "side": "supply", "state": "open", "url": "https://prov.test", "src": "registry"}},
    "matches": {"c1~s1": {"id": "c1~s1", "demand": "c1", "supply": "s1", "offered": now - 60, "fit": "good", "found": now}}}
json.dump(d4, open(S4, "w", encoding="utf-8"))
looked = []
def fake_fetch(u):
    looked.append(u)
    return {"status": "gone", "why": "post not found (deleted?)"} if "gone" in u else {"status": "ok"}
_ro = M.ruled_out
M.ruled_out = lambda d, n, path=None, leads=None: {}
g, st = M.posts_gone(M.load(S4), now, S4, fake_fetch)
check("a deleted post is found gone, a live one is not", "g1" in g and "a1" not in g)
check("a request already contacted is never closed by its post", "c1" not in g and not any("gone2" in u for u in looked))
M.note_next(S4, now, set(), "contact", fetch=fake_fetch)
check("the contact (fast) lane never looks at a web page", len(looked) == 2 and not M.load(S4)["profiles"]["g1"].get("closed"))
M.note_next(S4, now, set(), "research", fetch=fake_fetch)
P4 = M.load(S4)["profiles"]
check("research lane closes the deleted one with its reason", "no longer exists" in str((P4["g1"].get("closed") or {}).get("why")))
check("the live one stays open, stamped", not P4["a1"].get("closed") and (P4["a1"].get("post_alive") or {}).get("status") == "ok")
n0 = len(looked)
M.posts_gone(M.load(S4), now + 600, S4, fake_fetch)
check("a post is not looked at again within 2 h", len(looked) == n0)
d5 = {"profiles": {"e1": {"id": "e1", "side": "demand", "state": "open", "url": "at://did:plc:test/app.bsky.feed.post/gone3",
                          "early": {"t": now, "status": "lead_act"}},
                   "e2": {"id": "e2", "side": "demand", "state": "open", "url": "at://did:plc:test/app.bsky.feed.post/gone4",
                          "early": {"t": now, "status": "applied"}}}, "matches": {}}
g5, _s5 = M.posts_gone(d5, now, "x", fake_fetch)
check("a planned (not yet sent) early contact is checked; a sent one is not", "e1" in g5 and "e2" not in g5)
M.ruled_out = _ro
print("\n%d ok, %d failed" % (ok, fail))
