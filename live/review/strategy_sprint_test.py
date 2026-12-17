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
    {"id": "p1", "preview": "https://x.invalid/previews/p1/", "sent": [{"t": st + 20, "body": "hello https://chat.kinoverseai.com/v/p1"}],
     "history": [[st + 10, "found", "preview"], [st + 20, "preview", "contacted"],
                                             [st + 30, "contacted", "opened"], [st + 40, "opened", "replied"]]},
    {"id": "p2", "history": [[st - 999, "found", "contacted"], [st + 50, "contacted", "followed_up"]]},  # old contact
    {"id": "p3", "history": [[st + 60, "found", "contacted"]]},
    {"id": "p4", "history": [[end + 60, "found", "contacted"]]},                                         # after the end
    {"id": "p6", "preview": "https://x.invalid/previews/p6/", "sent": [{"t": st + 70, "body": "hello, no link here"}],
     "history": [[st + 65, "found", "preview"], [st + 70, "preview", "contacted"]]},                  # contact WITHOUT the demo
    {"id": "p5", "test": True, "history": [[st + 60, "found", "contacted"]]}]})
w("kino_missions.json", {"missions": {"m1": {"id": "m1", "uid": "u1", "cid": "c1", "t": st + 5, "what": "find a plumber"},
                                      "m2": {"id": "m2", "uid": "kctest9", "t": st + 5},
                                      "m3": {"id": "m3", "uid": "kino", "t": st + 5},
                                      "m4": {"id": "m4", "uid": "u2", "cid": "c2", "t": st + 6, "what": "a logo idea"}}})
os.makedirs(os.path.join(D, "chats"))
w(os.path.join("chats", "c1.json"), {"msgs": [{"role": "user", "t": st, "text": "PLEASE-DO-IT"}]})
w(os.path.join("chats", "c2.json"), {"msgs": [{"role": "user", "t": st, "text": "just chatting"}]})
S.ORIGIN_SYNC = True
S.ORIGIN_JUDGE = lambda words, what: "user" if "PLEASE-DO-IT" in words else "kino"
import kino_treasury
kino_treasury.fx = lambda cur: (1.25, "live") if cur == "USD" else (None, "none")
w("kino_earnings.json", {"invoices": [{"kind": "chatjob", "uid": "u1", "t": st + 7, "status": "waiting"},
                                      {"kind": "chatjob", "uid": "u3", "t": st - 9, "status": "paid", "paid_t": st + 400, "paid_usd": 10.0},
                                      {"kind": "chatjob", "uid": "u3", "t": st - 9, "status": "paid", "paid_t": st + 400, "paid_usd": 30.0,
                                       "cur": "EUR", "payment": "whop-sandbox:x"},
                                      {"kind": "chatjob", "uid": "kctest1", "t": st + 7, "status": "waiting"}]})
w("kino_deals.json", {"offers": [{"sent_t": st + 8}], "deals": [
    {"history": [[st + 9, "", "proposed"]]},                                                       # in register, NOT accepted
    {"history": [[st + 9, "", "proposed"], [st + 99, "proposed", "accepted"], [st + 199, "work", "delivered"]],
     "payments": [{"t": st + 299, "net": 19.0}]},
    {"sandbox": True, "history": [[st + 9, "proposed", "accepted"]], "payments": [{"t": st + 9, "net": 50}]}]})
F = 0
c = S.sprint_counts(now=end + 9 * 86400, here=D)
exp = {"active_requests_contacted": 1, "cold_contacted": 1, "agencies_contacted": 1, "users_requesting_work": 1,
       "demos_prepared": 2, "demos_delivered": 1, "demos_opened": 1, "responses": 1, "priced_offers": 2, "accepted": 1,
       "completed": 1, "payments": 2, "paid_eur": 27.0, "work_kino_started": 1}
F += c["paid_by_currency"] != {"EUR": 19.0, "USD": 10.0}
for k, v in exp.items():
    if c[k] != v:
        F += 1
        print("WRONG", k, c[k], "expected", v)
mid = S.sprint_counts(now=st + 50, here=D)          # mid-window: later events not yet counted
F += mid["accepted"] != 0 or mid["active_requests_contacted"] != 1 or mid["agencies_contacted"] != 0
F += "starts" not in S.sprint_progress(st - 60)
print(S.sprint_progress(st - 60))
print("FAILS", F)
