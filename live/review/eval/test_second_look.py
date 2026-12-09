"""test_second_look.py (2026-12-08) - the second look (kino_verify) on the REAL close path kino_missions.update, isolated
stores, a fake reviewing mind (no model call, no real person, no money).

    python review/eval/test_second_look.py
"""
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(LIVE, "robots"))
tmp = tempfile.mkdtemp(prefix="second_look_")
os.environ["KINO_SKILLS_DIR"] = tmp
os.environ["KINO_WISDOM_DIR"] = tmp
import kino_missions as M
import kino_verify as KV
import kino_helpers as KH
import kino_reach as KRE
import kino_ledger as KL
import kino_skills as KS
import kino_wisdom as KWs
M.STORE, M.OUTBOX = os.path.join(tmp, "missions.json"), os.path.join(tmp, "outbox.json")
M._name_it = lambda *a, **k: None
KH.STORE, KH.LOG = os.path.join(tmp, "helpers.json"), os.path.join(tmp, "helpers.log")
for _m in (KRE,):
    for _k in ("STORE", "LOG"):
        if hasattr(_m, _k):
            setattr(_m, _k, os.path.join(tmp, "reach_" + _k.lower()))
KL.add = lambda *a, **k: None
KS.distill = lambda *a, **k: None
KWs.experience = lambda *a, **k: None
KV.LOG = os.path.join(tmp, "verify.log")
ok = fail = 0


def check(name, cond, info=""):
    global ok, fail
    ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
    print(("  ok    " if cond else "  FAIL  ") + name + ("" if cond else "   <- %s" % (info,)))


ANS, SEEN = [], []


def fake_review(ask, done_when, claim, evidence, closing="done", objective="", **k):
    SEEN.append({"ask": ask, "dw": done_when, "claim": claim, "ev": evidence, "closing": closing})
    a = ANS.pop(0) if ANS else None
    base = {"ok": True, "points": [], "level": "", "missing": [], "untried": "", "ran": False}
    if a is None:
        return base
    return dict(base, ran=True, **a)


KV.review = fake_review


def new(what="make a table of the 40 invoices"):
    r = M.create("kctest991", "kctest991_1", what, name="T", lang="en")
    mid = r["id"] if isinstance(r, dict) else r
    M.update(mid, objective="a table she can give her accountant", done_when=["the table file exists", "40 rows"], status="working")
    return mid


def st(mid):
    return (M.get(mid) or {}).get("status")


# 1. outside a work session nothing changes (system callers, the person cancelling...)
KV.session(None)
mid = new()
M.update(mid, status="done", verified="opened the file, 40 rows", tell="Done!")
# 2026-12-09: since the owner's FAIL CLOSED rule (12-08) a job with acceptance points is looked at from anywhere, not only in a session
check("no session, job with acceptance -> the look still runs, no unseen close", st(mid) != "done" and SEEN, (st(mid), SEEN))

# 2. in a session: not seen -> stays his, message not sent, what is missing is named
hist = ["- wrote script | run -> SyntaxError line 3"]
KV.session(hist)
mid = new()
ANS[:] = [{"ok": False, "level": "produced", "missing": ["run the script and show the table"]}]
out = M.update(mid, status="done", verified="table done, 40 rows", tell="Your table is ready!")
check("refused -> job still open", st(mid) == "working", st(mid))
check("refusal names what is missing", "run the script and show the table" in str(out), str(out)[:300])
check("the 'ready' message did not go out", not any(x.get("kind") == "tell" for x in M.get(mid)["log"]), M.get(mid)["log"])
check("the reviewer read the session record", "SyntaxError" in SEEN[-1]["ev"] and SEEN[-1]["dw"] == ["the table file exists", "40 rows"], SEEN[-1])
check("the refusal is kept on the job", any(x.get("kind") == "review" and not x.get("ok") for x in M.get(mid)["log"]))

# 3. he does the work, the record now shows it -> closes
hist.append("- ran it | run -> table.csv written, 40 rows")
ANS[:] = [{"ok": True, "level": "verified"}]
M.update(mid, status="done", verified="ran it: table.csv, 40 rows", tell="Your table is ready.")
check("seen -> closes", st(mid) == "done", st(mid))

# 4. it never blocks for ever: after MAX_BACK refusals it closes with the truth written on the job
mid = new()
for i in range(KV.MAX_BACK["done"]):
    ANS[:] = [{"ok": False, "level": "produced", "missing": ["30 scans not read"]}]
    M.update(mid, status="done", verified="done")
    check("refusal %d keeps it open" % (i + 1), st(mid) == "working", st(mid))
ANS[:] = [{"ok": False, "level": "produced", "missing": ["30 scans not read"]}]
out = M.update(mid, status="done", verified="done", tell="Here is what I could do; 30 scans are not read.")
# 2026-12-09: an unverified result is never a clean success (owner 12-08): it ends as NOT finished, the truth on the job
check("then it ends - as not finished, never done", st(mid) == "stuck", st(mid))
check("with what is unverified on the job", any("NOT verified" in str(x.get("text")) and "30 scans" in str(x.get("text")) for x in M.get(mid)["log"]),
      [x for x in M.get(mid)["log"] if x.get("kind") == "note"])
check("and he is told to say it plainly", "not verified" in str(out).lower() or "does not see" in str(out), str(out)[:300])

# 5. giving a job back: an untried road within his means -> not given back yet (once)
mid = new("find out the customs fee tonight")
ANS[:] = [{"ok": False, "untried": "open the carrier's tracking page, the fee is shown there"}]
out = M.update(mid, status="stuck", note="cannot know the fee")
check("handback refused once", st(mid) == "working" and "tracking page" in str(out), (st(mid), str(out)[:200]))
check("reviewer was told it is a handback", SEEN[-1]["closing"] == "handback")
ANS[:] = [{"ok": False, "untried": "open the carrier's tracking page"}]
M.update(mid, status="stuck", note="tracking page needs her login")
check("second time it is his call", st(mid) == "stuck", st(mid))

# 6. a real wall -> given back at once
mid = new("pay the deposit")
ANS[:] = [{"ok": True, "untried": ""}]
M.update(mid, status="stuck", note="needs her card - not mine to pass")
check("justified blocker -> given back", st(mid) == "stuck", st(mid))

# 7. the reviewing mind is down -> the job is not held hostage
mid = new()
ANS[:] = []
M.update(mid, status="done", verified="opened it, 40 rows")
# 2026-12-09 (owner 12-08 FAIL CLOSED): work kept, pending verification, retried by itself - never closed unseen
check("no reviewer -> work kept, pending verification (not held hostage, not closed unseen)", st(mid) != "done" and M.get(mid).get("pending_verify") and not any(x.get("kind") == "review" for x in M.get(mid)["log"]), (st(mid), M.get(mid).get("pending_verify")))

KV.session(None)
print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
sys.exit(1 if fail else 0)
