"""test_missions_v2.py - Monetisation V2 job door (kino_missions.admit) offline: temp store, fake judge/goodwill, no AI, no chat.
    python review/eval/test_missions_v2.py
"""
import os, sys, tempfile, json, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_missions as M
import kino_life as KL

tmp = tempfile.mkdtemp()
M.STORE = os.path.join(tmp, "missions.json")
import kino_recall as _KR, kino_spend_guard as _SG     # 12-23 test isolation: the recall hold and the guard's
_KR.HOLD_FILE = os.path.join(tmp, "recall_hold.txt")     # reservations / capacity files in temp, the guard on its own lock
for _n in ("RES_FILE", "CAP_FILE", "LIMITS_FILE"):
    setattr(_SG, _n, os.path.join(tmp, _SG._NAMES[_n]))
_SG._lock = lambda _x=__import__("kino_state").xlock("kctest_missions_v2_sg"): _x
__import__("kino_missions")._guard_ok = lambda: False    # as before the move: this temp job book never holds room
notes = []
KL.add_entry = lambda text, kind, uid=None, data=None: notes.append((uid, text)) or True
M.update.__globals__["_alike"] = M._alike
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok += bool(cond)
    fail += not cond
    print(("  ok    " if cond else "  FAIL  ") + name)


U, C = "kctest991", "kctest991_c1"
yes = lambda u: (True, "")
none = lambda u, c, t: None

# an old unrelated job, idle 3 days, waiting on the person (her manuscript)
json.dump({"missions": [{"id": "mold", "uid": U, "cid": C, "what": "read the manuscript", "status": "waiting", "t": time.time() - 3 * 86400,
                         "next_t": 0, "log": [{"t": time.time() - 3 * 86400, "kind": "note", "text": "x"}], "paid": False, "ref": ""}]},
          open(M.STORE, "w"))
check("an idle job (3 days waiting) holds no place", not M.active(M.get("mold")))

r1 = M.admit(U, C, "draw the perfume bottle", judge=none, goodwill=yes)
check("a new job starts even with old jobs open: %s" % r1, r1["ok"] and not r1["joined"])
r2 = M.admit(U, C, "the logo on the website", judge=none, goodwill=yes)
r3 = M.admit(U, C, "three colour versions of the site", judge=lambda u, c, t: r2["mid"], goodwill=yes)
check("same project joins the open job (no new job, no refusal)", r3["ok"] and r3["joined"] and r3["mid"] == r2["mid"])
check("the joined job keeps the new request in its history", "three colour versions" in json.dumps(M.get(r2["mid"])))
r4, r5 = M.admit(U, C, "write a slogan", judge=none, goodwill=yes), M.admit(U, C, "find 3 printers", judge=none, goodwill=yes)
check("five requests in a row: none refused for being free", all(x["ok"] for x in (r1, r2, r3, r4, r5)))

before = len(notes)
rg = M.admit(U, C, "build an Android app", judge=none, goodwill=lambda u: (False, "4.00 of 4.00 EUR used today"))
check("goodwill spent -> not started", not rg["ok"] and rg["mid"] is None)
check("...and he is told in his journal (quote or wait, never 'working on it')", len(notes) == before + 1 and notes[-1][0] == U
      and "never say I am working" in notes[-1][1] and "paid job" in notes[-1][1])   # 12-10: the paid road is a price card, no longer "quote"

for w in ("translate my CV to Spanish", "plan a trip to Lisbon", "compare three phone contracts", "fix my Excel budget formulas",
          "summarise this law article", "draft a letter to my landlord", "list vegan restaurants in Lille", "check my car insurance quote",
          "prepare a birthday playlist", "outline a podcast episode"):
    M.admit(U, C, w, judge=none, goodwill=yes)
    M._mut(lambda d: [m.__setitem__("t", m["t"] - 600) for m in d["missions"]])   # past the 3-min "same reply" merge
act = sum(1 for m in M.for_uid(U) if M.active(m))
check("technical workload limit holds (%d active <= %d)" % (act, M.MAX_OPEN_PER_PERSON), act <= M.MAX_OPEN_PER_PERSON)
check("...and the refusal names the real reason", "workload" in notes[-1][1])

M.update("mold", note="she answered", status="open")
check("an idle job that moves again holds a place again (resumes)", M.active(M.get("mold")))

print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
sys.exit(1 if fail else 0)
