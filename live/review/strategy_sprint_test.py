"""synthetic test: the 7-day experiment line counts only what happened since its start (temp store, own lock, fake radar)"""
import os, sys, tempfile, threading, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "robots"))
import kino_strategy as S

S.STORE = os.path.join(tempfile.mkdtemp(), "strategy.json")
S._LK = threading.Lock()
state = {"contacted": 120, "paid_eur": 0.0}
fake = types.ModuleType("kino_radar")
fake.funnel = lambda days=7, now=None: {"web": {"stages": {"contacted": state["contacted"], "replied": 3, "negotiating": 2,
                                                         "contract": 0, "delivered": 0, "paid": 0}, "paid_eur": state["paid_eur"]}}
sys.modules["kino_radar"] = fake
F = 0
st = S.SPRINT["start"]
a = S.sprint_progress(st - 60)
F += "starts" not in a
b = S.sprint_progress(st + 3600)
F += "contacted 0 " not in b or "day 1/7" not in b
state["contacted"] = 127; state["paid_eur"] = 19.0
c = S.sprint_progress(st + 2 * 86400)
F += "contacted 7 " not in c or "paid 19.00 EUR" not in c or "day 3/7" not in c
d = S.sprint_progress(st + 8 * 86400)
F += "ENDED" not in d
print(a); print(b); print(c); print(d)
print("FAILS", F)
