"""12-23 owner pt 3: "every version of Kino's reasoning, including quick replies, must know what Muse and Dot can do. Before
claiming that he cannot perform a task, Kino should check whether a teammate can accomplish it through authorised means."
Synthetic capability documents (never the live Bridge), no model, no board."""
import inspect, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_delegate as DL
import kino_missions as KMIS
import kino_work as KW
import kino_one as K1

ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)

CAPS = {"muse": {"task_types": [{"type": "supplier_search"}, {"type": "logged_in_platform_search"}],
                 "extra": [{"skill": "maps", "what": "directions and travel times"}]},
        "dot": {"task_types": [{"type": "image_generation"}], "extra": [{"skill": "pdf", "what": "small polished PDFs"}]},
        "kino": {"task_types": [{"type": "x"}]}}
DL.capabilities = lambda *a, **k: CAPS                  # the synthetic documents, never the live Bridge
KMIS._TT.update(t=0, s="")

full = DL.team_line(CAPS)
short = DL.team_line(CAPS, skills=False)
check("chat: types, skills, the owner's word and the habit", "supplier_search" in full and "directions and travel times" in full
      and "LOGGED-IN ACCOUNTS" in full and DL.TEAM_HABIT in full)
check("jobs (compact): the same minus the skill lines", "supplier_search" in short and "LOGGED-IN ACCOUNTS" in short
      and DL.TEAM_HABIT in short and "directions and travel times" not in short and len(short) < len(full))

tb = KMIS.team_block({"id": "mx", "depth": {"c": 0.0}})
check("a shallow quick job (depth 0) still sees the team - it was hidden below depth 0.3", "LOGGED-IN ACCOUNTS" in tb)
check("... with 'check the team before you say you cannot'", "before you say you cannot" in tb)
check("... and both teammates by name", "- muse:" in tb and "- dot:" in tb and "- kino:" not in tb)
check("a job with team history carries it too", "LOGGED-IN ACCOUNTS" in KMIS.team_block(
    {"id": "my", "team_refused": [{"type": "price_check", "why": "busy"}]}))
check("the job brief calls team_block (missions and the quick lane share block())", "team_block(m)" in inspect.getsource(KMIS.block))
check("the quick job prompt is built on block(only=...)", "KMIS.block(only=mid)" in inspect.getsource(KW))
check("the desk (leads, customers) carries the teammates too", "KMtm._team_types()" in inspect.getsource(KW._mind))
check("the chat prompt carries the full team text", "team_line(" in inspect.getsource(K1.system))
print("%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
