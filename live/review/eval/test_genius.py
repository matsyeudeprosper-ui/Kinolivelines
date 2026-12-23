"""test_genius.py (2026-12-08, ARCHITECTURE OF GENIUS extension) - offline: temp mission store, temp wisdom + skills dirs,
stub models, no chat. Checks the data path: depth judged once per job and clamped; a SIMPLE job gets no genius ceremony; a
COMPLEX job (or one where a road failed) asks for root cause + competing strategies + a test between them; what he found
is kept and shown; a closed job reaches the wisdom inbox as lived evidence; meditation questions become persistent
questions; competing explanations are part of wisdom's study."""
import os, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "robots"))
tmp = tempfile.mkdtemp()
os.environ["KINO_SKILLS_DIR"] = tmp
os.environ["KINO_WISDOM_DIR"] = tmp
import kino_missions as M
import kino_skills as S
import kino_wisdom as KW
M.STORE = os.path.join(tmp, "missions.json")
import kino_recall as _KR, kino_spend_guard as _SG     # 12-23 test isolation: the recall hold and the guard's
_KR.HOLD_FILE = os.path.join(tmp, "recall_hold.txt")     # reservations / capacity files in temp, the guard on its own lock
for _n in ("RES_FILE", "CAP_FILE", "LIMITS_FILE"):
    setattr(_SG, _n, os.path.join(tmp, _SG._NAMES[_n]))
_SG._lock = lambda _x=__import__("kino_state").xlock("kctest_genius_sg"): _x
__import__("kino_missions")._guard_ok = lambda: False    # as before the move: this temp job book never holds room
M.OUTBOX = os.path.join(tmp, "outbox.json")
M._name_it = lambda *a, **k: None
import kino_verify as _KV                  # 12-09: a close with done_when now needs an independent second look (kino_verify.review, a model call) - scripted here: offline, never a real model
_KV.LOG = os.path.join(tmp, "verify.log")
_KV.review = lambda *a, **k: {"ok": True, "ran": True, "level": "verified", "points": [], "missing": [], "untried": ""}
import kino_wisdom as _KWis              # a passed close now records what was learned (kino_wisdom) - in temp, own lock
_KWis.STORE, _KWis.LOG = os.path.join(tmp, "wisdom.json"), os.path.join(tmp, "wisdom.log")
_KWis._LOCK = __import__("kino_state").xlock("kctest_genius_wisdom")
S.distill_bg = lambda m, **kw: None
S.find = lambda text, k=2, wait_s=1.5, th=0.55: []
KW.block = lambda text, lang="en", limit=3: "WISDOM-FROM-ANOTHER-FIELD"
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
    print(("  ok    " if cond else "  FAIL  ") + name)


d = M.depth_of("x", ask=lambda s, u: {"complexity": 3, "importance": "0.4", "why": "many unknowns"})
check("depth judged and clamped to 0..1", d == {"c": 1.0, "i": 0.4, "why": "many unknowns"})
check("a broken judge gives None, never raises", M.depth_of("x", ask=lambda s, u: None) is None)

simple = M.create("u1", "c1", "write a birthday poem for my sister", lang="en")
M._mut(lambda dd: [x.__setitem__("depth", {"c": 0.1, "i": 0.3, "why": "simple"}) for x in dd["missions"] if x["id"] == simple])
check("a simple job: no genius ceremony", M.deep_block(M.get(simple)) == "")

hard = M.create("u2", "c2", "my shop sales dropped 40% and I don't know why", lang="en")
M._mut(lambda dd: [x.__setitem__("depth", {"c": 0.8, "i": 0.9, "why": "cause unknown"}) for x in dd["missions"] if x["id"] == hard])
b = M.deep_block(M.get(hard))
check("a complex job asks for root cause + strategies + experiment, with why", "DESERVES REAL THINKING (cause unknown)" in b
      and '"root_cause"' in b and '"strategies"' in b and '"experiment"' in b)
check("lessons from any field are offered (transfer)", "WISDOM-FROM-ANOTHER-FIELD" in b)
M.update(hard, root_cause="a search ranking change, not the product", strategies=["fix listing SEO", "email past buyers", "  "],
         experiment="compare traffic sources week by week")
m = M.get(hard)
check("root cause / strategies / experiment kept (blank strategy dropped)", m["root_cause"].startswith("a search")
      and m["strategies"] == ["fix listing SEO", "email past buyers"] and m["experiment"])
b = M.deep_block(m)
check("once found, they are shown and no longer asked for", "ROOT CAUSE" in b and "STRATEGIES I COMPARED" in b
      and "DESERVES REAL THINKING" not in b)
# 12-12: the brief now serves ONE person per sitting (the first due: u1's poem) - ask for the hard job's own brief
check("the brief carries the genius block", "ROOT CAUSE" in M.block(only=hard))

mid = M.create("u3", "c3", "organise a trip", lang="en")
M.update(mid, failed="train strike")
check("a failed road on a simple job also triggers deeper thinking", "DESERVES REAL THINKING" in M.deep_block(M.get(mid)))

M.update(hard, status="done")
inbox = KW._load()["inbox"]
check("a closed job reaches the wisdom inbox as LIVED evidence", any(x["src"] == "lived" and "root cause" in x["what"] for x in inbox))
q = KW.ask_question("Why do small shops lose visibility suddenly?", about="meditation", src="meditation")
check("a meditation question becomes a persistent open question",
      any(x["q"].startswith("Why do small shops") and x["status"] == "open" for x in KW._load()["questions"]))
check("study asks for competing explanations + the test between them", "COMPETING explanations" in KW.STUDY_SYSTEM
      and '"explanations"' in KW.STUDY_SYSTEM)
print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
sys.exit(1 if fail else 0)
