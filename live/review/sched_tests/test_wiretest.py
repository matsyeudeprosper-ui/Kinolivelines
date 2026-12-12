import sys, os, tempfile
sys.path.insert(0, r'C:\Projects\KinoliveLines\live\robots')
import kino_ops as O, kino_work as KW
O.STORE = os.path.join(tempfile.mkdtemp(), 'ops.json'); O.LOCK_NAME = 'kino_ops_test_%d' % os.getpid()
calls = []
def fake(j, person, W=None):
    calls.append(j["action"]); return j.get("_ret", "posted on Bluesky: x")
KW._act0 = fake
KW._not_delegated = lambda a, j: ""
# isolate from voice rewrites and other gates
KW.VOICED = {}
j = {"action": "telegram", "who": "zz", "text": "hello", "thought": "a"}
print(KW._act(dict(j), "kino"))
print(KW._act(dict(j, thought="b"), "kino")[:70])
print(KW._act({"action": "skeet", "text": "t2", "_ret": "not posted - the check said: no"}, "kino")[:40], O.get(O.op_id("skeet", KW._ledger_params("skeet", {"action": "skeet", "text": "t2", "_ret": "not posted - the check said: no"}), ""))["state"])
print("calls", calls)
