"""12-25 Dot: blocked-source guard on job submit - every provenance field, bare refs, fail closed, clean jobs pass. Synthetic only."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "robots"))
import kino_delegate as D, kino_match as KM
tmp = tempfile.mkdtemp()
D.LOG = os.path.join(tmp, "d.log") if hasattr(D, "LOG") else None
calls = []
def sub(spec):
    try:
        return D.submit(tmp, dict(spec), {}, path=os.path.join(tmp, "st.json"))
    except TypeError:
        return D.submit(tmp, dict(spec), {})
base = {"to": "dot", "task_type": "supplier_search", "brief": "find a soil removal firm near the client"}
ok = 0; bad = []
def check(name, spec, want_block):
    global ok
    r = sub(spec); blocked = r.get("to") is None and "not given" in str(r.get("why"))
    if blocked == want_block: ok += 1
    else: bad.append((name, r))
U = "https://www.leboncoin.fr/ad/autres_services/1"
check("brief url", dict(base, brief=base["brief"] + " " + U), True)
check("inputs.url", dict(base, inputs={"url": U}), True)
check("inputs.source_url", dict(base, inputs={"source_url": U}), True)
check("inputs.where", dict(base, inputs={"where": "seen on leboncoin.fr"}), True)
check("lead_id", dict(base, lead_id="leboncoin.fr/3335"), True)
check("nested provenance", dict(base, inputs={"provenance": {"leads": [{"source": U}]}}), True)
check("bare source ref", dict(base, inputs={"source": "leboncoin"}), True)
check("allovoisins", dict(base, inputs={"url": "https://www.allovoisins.com/x"}), True)
real = KM.source_blocked
KM.source_blocked = lambda p: (_ for _ in ()).throw(RuntimeError("boom"))
r = sub(dict(base, inputs={"url": "https://example.org"}))
if r.get("to") is None and "could not run" in str(r.get("why")): ok += 1
else: bad.append(("forced exception", r))
KM.source_blocked = real
r = sub(dict(base, inputs={"url": "https://example.org/req"}))
if "not given" not in str(r.get("why")): ok += 1
else: bad.append(("clean job", r))
print(bad if bad else "ALL OK %d" % ok)
