"""2026-12-08 (owner review, point 5): three synthetic members with conflicting private facts - nothing of one may reach
the text built for another. Offline: isolated stores, own locks, no model, no real member."""
import os, sys, tempfile, json, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
T = tempfile.mkdtemp(prefix="kiso_")
_X = __import__("kino_state").xlock
N = [0]
def ok(c, what):
    N[0] += 1
    print(("  ok    " if c else "  FAIL  ") + what)
    if not c:
        sys.exit(1)
M = {"kctest991": ["Zorvelle", "Quimbaya-sur-Lac", "0611223344"], "kctest992": ["Thandrik", "Port-Velmont", "0799887766"],
     "kctest993": ["Oswinna", "Bryndale", "0455667788"]}
def clean(text, reader, what):
    for u, C in M.items():
        if u != reader:
            for c in C:
                ok(c not in str(text), "%s: nothing of %s in what %s gets (%s)" % (what, u, reader, c[:4]))

# ---- feelings: the feeling travels, the cause does not
import kino_inner as KI
for n in ("STATE", "STORE"):
    if hasattr(KI, n) and isinstance(getattr(KI, n), str) and getattr(KI, n).endswith(".json"):
        setattr(KI, n, os.path.join(T, "inner.json")); break
else:
    raise SystemExit("kino_inner store name not found")
for n in ("_LOCK", "_LK"):
    if hasattr(KI, n):
        setattr(KI, n, _X("kctest_iso_i"))
for u, C in M.items():
    KI.feel("worry", 0.6, why="their sister %s in %s is ill, call %s" % tuple(C))          # a caller that forgot to say whose
    KI.feel("tender", 0.6, why="what %s told me about %s" % (C[0], C[1]), src=u)
    KI.feel("glad", 0.6, uid=u, why="%s is doing well" % C[0])
KI.feel("drained", 0.7, why="many of my calls failed in the last hour", own=True)
for u in M:
    F = KI.feelings(u)
    clean(json.dumps(F, ensure_ascii=False), u, "feelings")
    ok(any(f["kind"] == "worry" and not f.get("why") for f in F), "the untagged feeling is felt, its cause is not told (%s)" % u)
    ok(any(f["kind"] == "glad" and M[u][0] in str(f.get("why")) for f in F), "their own matter is still theirs (%s)" % u)
    ok(any(f["kind"] == "drained" and f.get("why") for f in F), "his own body's cause is told everywhere")
ok(sum(1 for f in KI.feelings("kctest993") if f["kind"] == "tender" and f.get("why")) == 1, "a cause with a source is heard only there")
ok(not any(f.get("why") for f in KI.feelings(None) if f["kind"] in ("worry", "tender")), "with no reader, no private cause")

# ---- beliefs and changes of mind
import kino_beliefs as KB
recs = []
for i, (u, C) in enumerate(M.items()):
    recs.append({"id": "b%d" % i, "claim": "%s should move to %s" % (C[0], C[1]), "topic": "family", "uid": u, "alive": True, "c": 0.5})
    recs.append({"id": "g%d" % i, "claim": "patience beats speed", "topic": "life", "uid": None, "src": u, "alive": True, "c": 0.5})
    recs.append({"id": "p%d" % i, "claim": "call %s first" % C[2], "topic": "x", "uid": None, "alive": True, "c": 0.5})
shifts = [{"t": time.time(), "from": "%s is wrong" % C[0], "to": "%s is right" % C[0], "topic": C[1], "uid": None, "cid": u + "_1796000000000"}
          for u, C in M.items()]
for u in M:
    vis = [x for x in recs if KB._visible(x, u)] + [x for x in shifts if KB._visible(x, u)]
    clean(json.dumps(vis, ensure_ascii=False), u, "beliefs")
    ok(sum(1 for x in vis if x.get("claim") == "patience beats speed") == 3, "a general view is his everywhere (%s)" % u)
    ok(sum(1 for x in vis if "from" in x) == 1, "a change of mind is told only where it happened (%s)" % u)

# ---- the book of owed work
import kino_commit as KC, kino_missions as KM
KC._LOCK = _X("kctest_iso_c"); KC.LEDGER = os.path.join(T, "c.json"); KM.STORE = os.path.join(T, "m.json")
for n in ("_LOCK", "_LK"):
    if hasattr(KM, n):
        setattr(KM, n, _X("kctest_iso_m"))
json.dump({"missions": []}, open(KM.STORE, "w"))
for u, C in M.items():
    KC.add(u, u + "_1", [{"what": "find a doctor for %s in %s" % (C[0], C[1]), "kind": "check", "minutes": 1}])
E_ = []
now = time.time() + 120
for u in M:
    clean(KC.owed_line(u, now, {"steps": 5, "back_s": 3600}), u, "owed work")
KC.risk_tick({"event": lambda cid, uid, text: E_.append((uid, text))}, now)
for uid, text in E_:
    clean(text, uid, "word at risk")
print("ISOLATION: OK (%d checks)" % N[0])

# ---- the desk: one work session = one person's jobs
N[0] -= 0
import threading
now = time.time()
MS = []
for i, (u, C) in enumerate(M.items()):
    MS.append({"id": "m%06x" % (i + 1), "uid": u, "cid": u + "_1", "name": u, "what": "a present for %s in %s, call %s" % tuple(C),
               "status": "open", "next_t": now - 100 + i, "t": now - 500, "log": [{"t": now - 50, "kind": "note", "text": "asked %s" % C[0]}]})
json.dump({"missions": MS}, open(KM.STORE, "w"))
res = {}
def ses():
    o = KM.session_open()
    res["o"], res["block"], res["ids"] = o, KM.block(), KM.session_ids()
    res["foreign"] = [KM.foreign(m["id"]) for m in MS]
    KM.session_close()
    res["after"] = [KM.foreign(m["id"]) for m in MS]
KM._TURN.update(o=None, n=0)
t = threading.Thread(target=ses); t.start(); t.join()
ok(res["o"] == "kctest991" and res["ids"] == [MS[0]["id"]], "a session is given one person, and books only their job")
clean(res["block"], "kctest991", "work session")
ok("Zorvelle" in res["block"] and "2 more job(s), of other people" in res["block"], "their own job is whole; the others are only counted")
ok(res["foreign"] == [False, True, True], "another person's job cannot be acted on inside the session")
ok(res["after"] == [False, False, False] and not KM.foreign(MS[1]["id"]), "outside a session nothing is closed")
clean(KM.block(), "kctest991", "the session's first brief")
t = threading.Thread(target=ses); t.start(); t.join()
ok(res["o"] == "kctest991", "the same person a second time")
t = threading.Thread(target=ses); t.start(); t.join()
ok(res["o"] == "kctest992", "after two sessions for one person, the next person's turn")
clean(res["block"], "kctest992", "work session (next person)")
print("ISOLATION, with the desk: OK (%d checks)" % N[0])
