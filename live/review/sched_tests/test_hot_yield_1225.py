"""12-25 22:20: an optional sitting steps aside when a HOT request's first letter waits; a person's ask, paid / owed work,
customers and lead sittings never do. Synthetic rows / opps / store only, nothing live is read or written."""
import os, sys, time, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_work as W
W.LOG = os.path.join(tempfile.mkdtemp(), "work.log")
n = [0]
def chk(c, w):
    n[0] += 1
    if not c:
        print("FAIL", w); sys.exit(1)
now = time.time()
store = {"profiles": {"d1": {"id": "d1", "side": "demand", "state": "open", "fresh": "hot", "first": now - 120},
                      "d2": {"id": "d2", "side": "demand", "state": "open", "fresh": "cold", "first": now - 120},
                      "d3": {"id": "d3", "side": "demand", "state": "open", "fresh": "hot", "first": now - 120,
                             "closed": {"why": "x"}}},
         "matches": {"m1": {"demand": "d1"}, "m2": {"demand": "d2"}, "m3": {"demand": "d3"},
                     "m4": {"demand": "d1", "sent": now - 5}}}
opps = {"o1": {"extra": {"match": {"match": "m1"}}}, "o2": {"extra": {"match": {"match": "m2"}}},
        "o3": {"extra": {"match": {"match": "m3"}}}, "o4": {"extra": {"match": {"match": "m4"}}}}
row = lambda o: {"key": "apply:" + o, "act": True}
H = lambda rows: W.hot_lead_waiting(now, rows=rows, opps=opps, store=store)
chk(H([row("o1")]) == "apply:o1", "hot unsent letter found")
chk(H([row("o2")]) is None, "cold request: no yield")
chk(H([row("o3")]) is None, "closed request: no yield")
chk(H([row("o4")]) is None, "already sent: no yield")
chk(H([{"key": "apply:o1", "act": False}]) is None, "not actionable: no yield")
chk(H([{"key": "c:x@example.test", "act": True}]) is None, "not a first letter: no yield")
chk(W.hot_lead_waiting(now, rows=[row("o1")], opps=None, store={"profiles": 5}) is None, "bad store -> None (fail safe)")
W.hot_lead_waiting = lambda now=None: "apply:o1"
Y = W.yield_for_hot
chk(Y({"care": "hunt"}) == "apply:o1", "own client hunt steps aside")
chk(Y({"care": None}) == "apply:o1", "self-chosen sitting steps aside")
chk(Y({"care": "hunt"}, asked=True) is None, "a person's ask never steps aside")
chk(Y({"care": "hunt"}, quick=True) is None, "a quick job never steps aside")
for c in ("missions", "owed", "customer", "letter"):
    chk(Y({"care": c}) is None, "%s never steps aside" % c)
chk(Y({"care": "agenda", "agenda_key": "apply:o9"}) is None, "a lead sitting never steps aside")
chk(Y({"care": "agenda", "agenda_kind": "customer", "agenda_key": "c:x"}) is None, "a customer item never steps aside")
chk(Y({"care": "agenda", "agenda_kind": "board", "agenda_key": "board:1"}) == "apply:o1", "a board item steps aside")
print("ALL OK", n[0])
