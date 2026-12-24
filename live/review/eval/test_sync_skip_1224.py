# 12-24: a lead already written to before it was judged, or dropped by him after review, leaves the agenda (synthetic only)
import json, os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_income as I
import kino_calib as C
T = tempfile.mkdtemp()
I.STORE, I.LOG, I.MAIL, I.REVIEW = [os.path.join(T, x) for x in ("income.json", "income.log", "mail.json", "review.json")]
C.STORE = os.path.join(T, "calib.json")
ok = bad = 0
def check(name, cond):
    global ok, bad
    print(("ok   " if cond else "FAIL ") + name)
    ok, bad = ok + bool(cond), bad + (not cond)
NOW = time.time()
def lead(i, c):
    return {"id": i, "src": "syn", "status": "lead_act", "first": NOW - 3600, "judged": NOW - 3600, "extra": {"contact": c}}
I._mut(lambda d: d["opps"].update({"a": lead("a", "old@synth.example"), "b": lead("b", "drop@synth.example"),
                                   "c": lead("c", "new@synth.example"), "e": lead("e", "back@synth.example")}))
json.dump({"sent": [{"to": "old@synth.example", "t": NOW - 8 * 86400}, {"to": "back@synth.example", "t": NOW - 8 * 86400}],
           "received": [{"from": "back@synth.example", "t": NOW - 7 * 86400}]}, open(I.MAIL, "w"))
json.dump({"items": {"k1": {"to": "drop@synth.example", "state": "dropped", "t": NOW - 600,
                            "decision": {"action": "drop", "why": "post too old", "at": NOW - 600}},
                     "k2": {"to": "new@synth.example", "state": "dropped", "t": NOW - 7200,
                            "decision": {"action": "drop", "why": "older than the lead", "at": NOW - 7200}}}},
          open(I.REVIEW, "w"))
MP = os.path.join(T, "match.json")       # synthetic match store: one request closed by its own gates
json.dump({"profiles": {"g": {"id": "g", "side": "demand", "url": "at://syn.example/post/gone", "closed": {"t": NOW, "why": "ruled out: its post no longer exists at its source", "by": "next_action"}},
                        "o": {"id": "o", "side": "demand", "url": "at://syn.example/post/open"}}, "matches": {}}, open(MP, "w"))
I._mut(lambda d: d["opps"].update({"g": dict(lead("g", ""), url="at://syn.example/post/gone"), "o": dict(lead("o", ""), url="at://syn.example/post/open")}))
I._mut(lambda d: d["opps"].update({"m": dict(lead("m", ""), url="https://masto.syn.example/@p/9")}))
r = I.sync_applied(now=NOW, match_path=MP, met=[{"url": "https://masto.syn.example/@p/9", "t": NOW - 900}])
O = I._j()["opps"]
check("written to before, no answer -> waiting their answer (applied)", O["a"]["status"] == "applied" and O["a"].get("applied_before"))
check("dropped after review -> skipped with his reason", O["b"]["status"] == "lead_skip" and "post too old" in O["b"]["skip_why"])
check("a drop older than the lead does not close it", O["c"]["status"] == "lead_act")
check("they answered the earlier letter -> stays for him to act", O["e"]["status"] == "lead_act")
check("counts reported", r["written_before"] == 1 and r["dropped"] == 2)
O = I._j()["opps"]
check("a request matchmaking closed leaves the agenda with its reason", O["g"]["status"] == "lead_skip" and "no longer exists" in O["g"].get("skip_why", ""))
check("an open one stays on it", O["o"]["status"] == "lead_act")
check("his public reply under the post = first touch sent (no second first contact)", O["m"]["status"] == "applied" and abs(O["m"]["applied"] - (NOW - 900)) < 1)
check("neither is in the action list", not {"a", "b"} & {x["id"] for x in I.act_items(now=NOW)})
print("%d ok, %d failed" % (ok, bad))
