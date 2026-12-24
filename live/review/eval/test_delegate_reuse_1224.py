"""same check on the same lead to a teammate: not sent again while open / fresh done (synthetic, temp store)"""
import os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_delegate as DL
ST = os.path.join(tempfile.mkdtemp(), "deleg.json"); KIN = tempfile.mkdtemp()
NOW = time.time(); ok = 0
def check(n, c):
    global ok
    print(("ok   " if c else "FAIL ") + n); ok += bool(c)
    if not c: sys.exit(1)
L = "https://board.example/job/1"
def put(status, end):
    DL._mut(lambda d: d["jobs"].update({"job-x": {"to": "dot", "type": "public_fact_check", "t": NOW - 100, "status": status,
            "lead_id": L, "end_t": end, "result": {"summary": "still open"}}}), ST)
spec = {"to": "dot", "task_type": "public_fact_check", "brief": "check it", "lead_id": L}
put("running", None)
r = DL.submit(KIN, spec, {}, NOW, ST); check("open one -> wait", r["to"] is None and "already with dot" in r["why"])
put("done", NOW - 3600)
r = DL.submit(KIN, spec, {}, NOW, ST); check("fresh done -> reuse, result given", r["to"] is None and "still open" in r["why"])
put("done", NOW - 30 * 3600)
r = DL.submit(KIN, spec, {}, NOW, ST); check("old done -> not blocked by reuse", "already" not in str(r.get("why")))
put("done", NOW - 3600)
r = DL.submit(KIN, dict(spec, material_change=True), {}, NOW, ST); check("material change -> not blocked by reuse", "already" not in str(r.get("why")))
r = DL.submit(KIN, dict(spec, lead_id="https://board.example/job/2"), {}, NOW, ST); check("other lead -> not blocked", "already" not in str(r.get("why")))
print("%d/5" % ok)
