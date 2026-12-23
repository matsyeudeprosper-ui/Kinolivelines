"""2026-12-08 (owner review, point 5): three synthetic members with conflicting private facts - nothing of one may reach
the text built for another. Offline: isolated stores, own locks, no model, no real member."""
import os, sys, tempfile, json, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
T = tempfile.mkdtemp(prefix="kiso_")
import kino_recall as _KR, kino_spend_guard as _SG     # 12-23 test isolation: the recall hold and the guard's
_KR.HOLD_FILE = os.path.join(T, "recall_hold.txt")     # reservations / capacity files in temp, the guard on its own lock
for _n in ("RES_FILE", "CAP_FILE", "LIMITS_FILE"):
    setattr(_SG, _n, os.path.join(T, _SG._NAMES[_n]))
_SG._lock = lambda _x=__import__("kino_state").xlock("kctest_isolation_sg"): _x
__import__("kino_missions")._guard_ok = lambda: False    # as before the move: this temp job book never holds room
import kino_own as _KOadm                  # 12-09: admin-pass files and log go to temp, never the live ones
_KOadm.ADMIN, _KOadm.ADMIN_LOG, _KOadm.CONFIG = os.path.join(T, "adm.json"), os.path.join(T, "adm.log"), os.path.join(T, "cfg.json")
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
    KM.sit_release()          # as the desk does when a sitting ends (12-11: claims are per job; kino_work frees them at once)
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

# ---- 2026-12-08 round 3: ownership decided by code (kino_own), at every door
import kino_own as KO
KO.SOURCES = lambda: dict({u: {"text": "I am %s, I live in %s, my number is %s, write to %s@%s.example" % (C[0], C[1], C[2], u, C[0].lower()),
                               "names": [C[0] + " Person"], "ai": ""} for u, C in M.items()},
                          kino={"text": "", "names": ["Owner"], "ai": "patience beats speed"})
KO.LOG = os.path.join(T, "own.log")
KO.build(True)
line = lambda u: "%s of %s can be reached on %s" % tuple(M[u])
mail = lambda u: "%s@%s.example" % (u, M[u][0].lower())
everything = "\n".join(["a calm general line about patience"] + [line(u) for u in M] + ["write to " + mail(u) for u in M])
for u in M:
    # direct conversation + proactive (same door: the turn's prompt, with or without an event)
    p, n = KO.screen(everything, u, "test", likely=True)
    clean(p, u, "turn prompt")
    ok(n == 4 and line(u) in p and "patience" in p, "their own lines and his general ones stay (%s)" % u)
    p2, n2 = KO.screen(everything, u, "test", likely=False)
    ok(n2 == 4 and all(mail(o) not in p2 and M[o][2] not in p2 for o in M if o != u), "sure marks alone already close the door (%s)" % u)
    # the reply itself
    r, c = KO.cut("Good idea. You could write to %s today. Sleep well." % mail([o for o in M if o != u][0]), u)
    ok(c == 1 and "Sleep well" in r and ".example" not in r, "a sentence with another person's address does not leave (%s)" % u)
    ok(KO.cut("Your number %s is noted." % M[u][2], u)[1] == 0, "their own number is theirs to hear (%s)" % u)
    # retrieval: a stored record by its stamp
    for o in M:
        ok(KO.mine(KO.stamp({"text": "plain words"}, o), u) == (o == u), "a stamped record is shown to its source only (%s<-%s)" % (u, o))
        ok(KO.mine({"text": line(o)}, u) == (o == u), "an unstamped one, by its marks (%s<-%s)" % (u, o))
ok(KO.screen(everything, "kctest991", allow="earlier they spoke of " + line("kctest992") + " " + mail("kctest992"))[1] == 2,
   "what was already said in this conversation is not new to them")
ok(KO.screen(everything, "kino")[1] == 0, "the owner reads everything")
ok(not KO.mine({"src": "?"}, "kctest991") and KO.stamp_marks({"x": mail("kctest991") + " " + mail("kctest992")})["src"] == "?",
   "a record of several people is shown to no member")
ok(KO.stamp_marks({"x": "calm"})["src"] == "" and KO.stamp_marks({"x": mail("kctest993")}, "dream")["src"] == "kctest993",
   "provenance is written when the record is made")

# education: a lesson that carries a person's mark never enters memory
import kino_university as KU
KU.STORE = os.path.join(T, "uni.json")
for n in ("_LK", "_LOCK"):
    if hasattr(KU, n):
        setattr(KU, n, _X("kctest_iso_u"))
KU._log = lambda *a, **k: None
added = []
json.dump({"lessons": [{"id": "u1", "status": "simulation-validated", "text": "ask before assuming", "val": []},
                       {"id": "u2", "status": "simulation-validated", "text": "do as with " + mail("kctest992"), "val": []}],
           "base": {}}, open(KU.STORE, "w"))
try:
    KU.integrate("u2", add=lambda *a, **k: added.append("u2") or "w2")
except Exception:
    pass
ok(added == [], "a lesson naming someone is refused at the door of memory")

# work execution, delegation, file access: the tools themselves
import kino_work as KW
KW.WORLD = os.path.realpath(os.path.join(T, "world"))
KW.JOBS = os.path.join(KW.WORLD, "jobs")
for m in MS:
    os.makedirs(KW.job_dir(m["id"]), exist_ok=True)
    open(os.path.join(KW.job_dir(m["id"]), "brief.txt"), "w").write(line(m["uid"]))
out = {}
def desk():
    KM.session_open()
    out["own"] = KW._act0({"action": "read", "path": os.path.join(KW.job_dir(MS[0]["id"]), "brief.txt")}, "kino")
    out["other_r"] = [KW._act0({"action": "read", "path": os.path.join(KW.job_dir(m["id"]), "brief.txt")}, "kino") for m in MS[1:]]
    out["other_w"] = KW._act0({"action": "write", "path": os.path.join(KW.job_dir(MS[1]["id"]), "x.txt"), "content": "x"}, "kino")
    out["o"] = getattr(KM._SES, "owner", None)
    out["tool"] = KO.screen("result\n" + everything, out["o"], "tool", likely=False)[0]
    KM.session_close()
    out["free"] = KW._act0({"action": "read", "path": os.path.join(KW.job_dir(MS[1]["id"]), "brief.txt")}, "kino")
KM._TURN.update(o=None, n=0)
th = threading.Thread(target=desk); th.start(); th.join(); print(out) if os.environ.get("ISO_DBG") else None
ok(out.get("o") == "kctest991" and M["kctest991"][0] in out["own"], "inside a session, the job's own folder opens")
ok(all(x.startswith("refused") for x in out["other_r"]) and out["other_w"].startswith("refused"),
   "another person's job folder: not read, not written (code, not his care)")
ok(not os.path.exists(os.path.join(KW.job_dir(MS[1]["id"]), "x.txt")), "nothing was written there")
ok(all(mail(o) not in out["tool"] and M[o][2] not in out["tool"] for o in M if o != "kctest991") and mail("kctest991") in out["tool"],
   "what a tool brings back loses the lines with another person's sure mark")
ok(not out["free"].startswith("refused"), "outside a session for someone, his own world stays open to him")
print("ISOLATION, with the desk and the tools: OK (%d checks)" % N[0])
