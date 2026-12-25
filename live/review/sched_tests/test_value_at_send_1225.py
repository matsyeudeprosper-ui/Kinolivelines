"""12-25 21:18: an offer is scored again when its letter leaves (synthetic only)."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_match as M, kino_value as KV
n = [0]
def chk(c, w):
    n[0] += 1
    if not c:
        print("FAIL", w); sys.exit(1)
M._log = lambda *a: None
P = {"d": {"id": "d", "side": "demand"}, "s": {"id": "s", "side": "supply"}, "d2": {"id": "d2", "side": "demand", "mandate": {"provider": "s"}}}
m = {"id": "x", "demand": "d", "supply": "s"}
KV.score = lambda *a, **k: {"park": "same group, nothing new for them"}
chk(M._value_at_send(m, P, {}, {}, time.time(), path="t", sup_reg={}, deals={}).startswith("added value at sending"), "parked -> blocked")
chk(M._value_at_send(dict(m, after_provider=True), P, {}, {}, time.time(), path="t", sup_reg={}, deals={}) == "", "provider said yes -> exempt")
chk(M._value_at_send({"id": "y", "demand": "d2", "supply": "s"}, P, {}, {}, time.time(), path="t", sup_reg={}, deals={}) == "", "mandate -> exempt")
KV.score = lambda *a, **k: {"park": ""}
chk(M._value_at_send(m, P, {}, {}, time.time(), path="t", sup_reg={}, deals={}) == "", "worth it -> goes")
def boom(*a, **k):
    raise ValueError("x")
KV.score = boom
chk("could not run" in M._value_at_send(m, P, {}, {}, time.time(), path="t", sup_reg={}, deals={}), "error -> fail closed")
print("ALL OK", n[0])
