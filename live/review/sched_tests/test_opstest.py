import sys, os, tempfile, json
sys.path.insert(0, r'C:\Projects\KinoliveLines\live\robots')
import kino_ops as O
O.STORE = os.path.join(tempfile.mkdtemp(), 'ops.json'); O.LOCK_NAME = 'kino_ops_test_%d' % os.getpid()
P = {"to": "x@example.org", "subject": "Hi", "text": "hello  there"}
with O.Op("email", P, "m1") as op:
    assert not op.refused; op.started(); op.ok("smtp 250")
with O.Op("email", dict(P, text="hello there"), "m1") as op:
    print("dup:", op.refused)
# crash after started -> uncertain -> refused without checked
try:
    with O.Op("telegram", {"to": "c", "text": "t"}, "m1") as op:
        op.started(); raise TimeoutError("net")
except TimeoutError: pass
with O.Op("telegram", {"to": "c", "text": "t"}, "m1") as op:
    print("uncertain:", (op.refused or '')[:60])
with O.Op("telegram", {"to": "c", "text": "t"}, "m1", checked="not in their chat") as op:
    print("after check:", op.refused); op.started(); op.ok("sent id 5")
# exception before started -> failed -> retry ok
try:
    with O.Op("paylink", {"who": "p"}, "m2") as op: raise ValueError("bad")
except ValueError: pass
with O.Op("paylink", {"who": "p"}, "m2") as op: print("retry after fail:", op.refused); op.fail("x")
# dead process in progress -> uncertain; deploy auto-reconciles
d = json.load(open(O.STORE)); oid = O.op_id("deploy", {"f": 1}, "m3")
d["ops"][oid] = {"id": oid, "kind": "deploy", "mission": "m3", "params": {"f": 1}, "state": "in_progress", "t": 0, "by": "999999:1"}
oid2 = O.op_id("email", {"to": "y"}, "m3")
d["ops"][oid2] = {"id": oid2, "kind": "email", "mission": "m3", "params": {"to": "y"}, "state": "in_progress", "t": 9e9, "by": "999999:1"}
json.dump(d, open(O.STORE, "w"))
print("sweep:", O.sweep(), O.get(oid)["state"], O.get(oid2)["state"], len(O.open_for("m3")))
# no context exit w/o result after start -> uncertain
with O.Op("post", {"t": 1}, "m4") as op: op.started()
print("silent end:", O.get(op.oid)["state"])
