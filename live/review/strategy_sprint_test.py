"""synthetic test: the 7-day experiment counts only dated records inside its own window (temp folder, fake records)"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "robots"))
import kino_strategy as S

D = tempfile.mkdtemp()
st = S.SPRINT["start"]
end = st + S.SPRINT["days"] * 86400
w = lambda n, d: json.dump(d, open(os.path.join(D, n), "w", encoding="utf-8"))
w("kino_radar.json", {"opps": {
    "a": {"ref": "kino_sales:p1", "intent": "asked", "channel": "public_requests"},
    "b": {"ref": "kino_sales:p2", "intent": "inferred", "channel": "direct"},
    "c": {"ref": "kino_sales:p3", "intent": "inferred", "channel": "agencies"}}})
w("kino_prospects.json", {"items": [
    {"id": "p1", "preview": "x", "history": [[st + 10, "found", "preview"], [st + 20, "preview", "contacted"],
                                             [st + 30, "contacted", "opened"], [st + 40, "opened", "replied"]]},
    {"id": "p2", "history": [[st - 999, "found", "contacted"], [st + 50, "contacted", "followed_up"]]},  # old contact
    {"id": "p3", "history": [[st + 60, "found", "contacted"]]},
    {"id": "p4", "history": [[end + 60, "found", "contacted"]]},                                         # after the end
    {"id": "p5", "test": True, "history": [[st + 60, "found", "contacted"]]}]})
w("kino_missions.json", {"missions": {"m1": {"uid": "u1", "t": st + 5}, "m2": {"uid": "kctest9", "t": st + 5},
                                      "m3": {"uid": "kino", "t": st + 5}}})
w("kino_earnings.json", {"invoices": [{"kind": "chatjob", "uid": "u1", "t": st + 7, "status": "waiting"},
                                      {"kind": "chatjob", "uid": "kctest1", "t": st + 7, "status": "waiting"}]})
w("kino_deals.json", {"offers": [{"sent_t": st + 8}], "deals": [
    {"history": [[st + 9, "", "proposed"]]},                                                       # in register, NOT accepted
    {"history": [[st + 9, "", "proposed"], [st + 99, "proposed", "accepted"], [st + 199, "work", "delivered"]],
     "payments": [{"t": st + 299, "net": 19.0}]},
    {"sandbox": True, "history": [[st + 9, "proposed", "accepted"]], "payments": [{"t": st + 9, "net": 50}]}]})
F = 0
c = S.sprint_counts(now=end + 9 * 86400, here=D)
exp = {"active_requests_contacted": 1, "cold_contacted": 0, "agencies_contacted": 1, "users_requesting_work": 1,
       "demos_prepared": 1, "demos_delivered": 1, "demos_opened": 1, "responses": 1, "priced_offers": 2, "accepted": 1,
       "completed": 1, "payments": 1, "paid_eur": 19.0}
for k, v in exp.items():
    if c[k] != v:
        F += 1
        print("WRONG", k, c[k], "expected", v)
mid = S.sprint_counts(now=st + 50, here=D)          # mid-window: later events not yet counted
F += mid["accepted"] != 0 or mid["active_requests_contacted"] != 1 or mid["agencies_contacted"] != 0
F += "starts" not in S.sprint_progress(st - 60)
print(S.sprint_progress(st - 60))
print("FAILS", F)
