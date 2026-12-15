"""12-15 (owner: "Do all 3 properly" - seeing, proposing, doing): the trusted side decides when Kino may put a change live
himself. Isolated: a fake lab ledger in memory, a temp switch file, synthetic names - nothing live is read or written."""
import os, sys, tempfile, time
sys.path.insert(0, r'C:\Projects\KinoliveLines\live\robots')
import kino_evolve as E
import kino_sight as S
F = []


def chk(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        F.append(name)


LEDGER = {"exps": []}
E._load = lambda: LEDGER
E.get = lambda eid: next((x for x in LEDGER["exps"] if x["id"] == eid), None)
E._people_names = lambda: {"zorblat quenty"}
E.SELFDEPLOY_OFF = os.path.join(tempfile.mkdtemp(), "OFF.flag")
now = time.time()


def exp(eid, edits, **kw):
    x = {"id": eid, "t": now, "edits": edits, "hypothesis": "make a reply shorter"}
    x.update(kw)
    LEDGER["exps"].append(x)
    return eid


small = [["kino_voice.py", "a = 1\nb = 2", "a = 1\nb = 3"]]
chk("small fix on an editable module is routine", E.routine_check(exp("s1", small))[0])
chk("a protected module is never routine", not E.routine_check(exp("p1", [["kino_spend_guard.py", "x", "y"]]))[0])
big = [["kino_voice.py", "\n".join("l%d" % i for i in range(60)), "\n".join("m%d" % i for i in range(60))]]
chk("120 changed lines is not routine", not E.routine_check(exp("b1", big))[0])
four = [["kino_a%d.py" % i, "x", "y"] for i in range(4)]
chk("4 files is not routine", not E.routine_check(exp("f1", four))[0])
chk("a member's name in the code is refused", not E.routine_check(exp("n1", [["kino_voice.py", "x", "say('Zorblat Quenty')"]]))[0])
chk("a real email address in the code is refused", not E.routine_check(exp("n2", [["kino_voice.py", "x", "to='a.b@gmail.com'"]]))[0])
chk("a synthetic test address is fine", E.routine_check(exp("n3", [["kino_voice.py", "x", "to='a@example.test'"]]))[0])
open(E.SELFDEPLOY_OFF, "w").write("x")
chk("Matsy's switch stops every self-deploy", not E.routine_check("s1")[0])
os.remove(E.SELFDEPLOY_OFF)
for i in range(3):
    exp("d%d" % i, small, status="integrated", approved_by="Kino (release policy: routine change)", int_t=now - 60)
chk("3 routine deploys a day is the cap", not E.routine_check("s1")[0])
LEDGER["exps"] = [x for x in LEDGER["exps"] if not x["id"].startswith("d")]
exp("r1", small, status="rolled_back", approved_by="Kino (release policy: routine change)", int_t=now - 3600)
ok, why = E.routine_check("s1")
chk("after a rollback of his, the next change waits for Matsy", not ok and "rolled back" in why)
LEDGER["exps"][-1]["int_t"] = now - 2 * 86400
chk("a rollback 2 days ago no longer blocks", E.routine_check("s1")[0])

# seeing: read-only, secrets masked, member stores not readable as code
chk("sight masks a key", "[hidden]" in S._mask("api_key = 'abcdefgh12345678'"))
chk("sight refuses a json store as code", "no source file" in S.code("owl_nest_users.json"))
chk("sight reads one function", "def routine_check" in S.code("kino_evolve.py routine_check"))
chk("sight status answers", "YOUR BRAINS" in S.look(""))
print("ALL OK" if not F else "FAILED: %s" % F)
sys.exit(1 if F else 0)
