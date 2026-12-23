"""2026-12-08 (owner review, point 6): the book of owed work - offline, isolated stores, no model, no member."""
import os, sys, tempfile, time, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
T = tempfile.mkdtemp(prefix="kowed_")
import kino_commit as KC, kino_missions as KM
_X = __import__("kino_state").xlock
KC._LOCK = _X("kctest_owed_c")                              # never the live ledger's lock: a stuck test must not hold the app
for _n in ("_LOCK", "_LK"):
    if hasattr(KM, _n):
        setattr(KM, _n, _X("kctest_owed_m"))
KC.LEDGER = os.path.join(T, "c.json"); KM.STORE = os.path.join(T, "m.json"); KC.WORK_LOG = os.path.join(T, "w.log")
N = [0]
def ok(c, what):
    N[0] += 1
    print(("  ok    " if c else "  FAIL  ") + what)
    if not c:
        sys.exit(1)
now = time.time() - time.time() % 86400 + 3600            # 01:00 of the guard's day: the same day for every row
room = {"usd": 5.0, "steps": 100, "back_s": 82800}
json.dump({"missions": []}, open(KM.STORE, "w"))
ok(KC.owed_line("kctest991", now, room) == "", "nothing owed: no line")
open(KC.WORK_LOG, "w").write("".join("12-08 10:00:00 kino DONE %d steps 60s | X (mabcdef12) : y\n" % n for n in [0, 1, 20, 20, 30, 4, 20, 20, 20, 20, 20, 20]))
KC._SIT["t"] = 0
ok(KC.sitting_steps() == 20 and KC.sitting_steps("mabcdef12") == 20, "a sitting's cost is measured from his real sittings")
KC.add("kctest991", "c991", [{"what": "look at the three quotes", "kind": "check", "minutes": 30}])
KC.add("kctest992", "c992", [{"what": "PRIVATE-THING-OF-992", "kind": "other", "minutes": 60}])
KC.add("kctest992", "c992", [{"what": "say when the test lands", "kind": "tell", "minutes": 60}])
def _shift(d):                                            # the same promises, as if said at 01:00 of the guard's day
    for x in d["items"]:
        x["due"] = now + (x["due"] - x["t"]); x["t"] = now
KC._mut(_shift)
B = KC.book(now)
ok(len(B) == 2 and B[0]["uid"] == "kctest991" and B[0]["by"] == now + 1800, "the book holds what, to whom, by when - soonest first")
ok(all(r["steps"] == 20 for r in B), "and what each takes")
L = KC.load(now, room)
ok(L["steps"] == 40 and L["short"] == [], "it fits in the day")
line = KC.owed_line("kctest991", now, room)
ok("look at the three quotes" in line and "PRIVATE-THING-OF-992" not in line and "kctest992" not in line, "his own are named; another person's are only counted")
ok("1 more" in line, "the others are counted")
L = KC.load(now, {"steps": 25, "back_s": 3600})
ok([r["uid"] for r in L["short"]] == ["kctest992"], "the day runs out before the second: it is short")
ok("does NOT all fit" in KC.owed_line("kctest992", now, {"steps": 25, "back_s": 3600}), "he reads that it does not fit")
L = KC.load(now + 2000, room)
ok(L["short"] and L["short"][0]["uid"] == "kctest991", "a time that passed with the work open is short")
# a job with a time said in the chat
json.dump({"missions": [{"id": "m11111111", "uid": "kctest993", "cid": "c993", "what": "a page", "status": "waiting", "next_t": now + 99999},
                        {"id": "m22222222", "uid": "kctest993", "cid": "c993", "what": "other", "status": "waiting", "next_t": now + 600}]}, open(KM.STORE, "w"))
ok(len(KC.book(now)) == 2, "a job waiting for the person is not owed work")
KM.promised_by("m11111111", now + 7200); KM.promised_by("m11111111", now + 9000)
ok(KM.get("m11111111")["by"] == now + 7200, "the time he gave stays on the job (the earliest)")
ok(len(KC.book(now)) == 3, "a job with a time said is owed")
# at risk: told once, only the person concerned
E_ = []
H = {"event": lambda cid, uid, text: E_.append((cid, uid, text))}
G = __import__("kino_spend_guard"); _wr = G.work_room
G.work_room = lambda: {"steps": 25, "back_s": 3600}
n1 = KC.risk_tick(H, now); n2 = KC.risk_tick(H, now)
ok(n1 == 2 and n2 == 0 and len(E_) == 2, "what cannot be done on time comes to him once")
ok({e[1] for e in E_} == {"kctest992", "kctest993"} and all("PRIVATE-THING-OF-992" not in e[2] for e in E_ if e[1] != "kctest992"), "each in its own chat only")
ok("another" in E_[0][2] and "real time" in E_[0][2], "he is asked for another way and the real time")
G.work_room = _wr
# owed work before optional inner activity
KC._OWED.update(t=time.time(), steps=10 ** 6)
C0 = G.cfg
if G.cfg()["enabled"]:
    r = G.reserve("inner", "opus")
    ok(r[0] is None, "inner activity waits while owed work would not fit (%s)" % r[1])
KC._OWED.update(t=0, steps=0)
src = open(G.__file__, encoding="utf-8").read()
ok("owed work first" in src, "the guard holds the rule, not the model")
# ---- 2026-12-08 second review: time, not only steps; the days ahead; a book that fails loud
KC._BLIND_T[0] = time.time()                              # the test never writes in the live log
KC._PACE["t"] = 0
P = KC.pace()
ok(P["step_s"] == 3.0 and P["gap_s"] == 1620.0, "the pace of his work is measured from his own log (%s)" % P)
L = KC.load(now, room)
E3 = [r["eta"] for r in L["rows"]]
ok(len(E3) == 3 and E3 == sorted(E3) and E3[1] - E3[0] >= 1620 and not any(r["late"] for r in L["rows"]), "each piece gets the hour it can really be finished")
ok(L["new_eta"] > E3[-1] + 1620, "a new piece comes behind what is owed")
ok("at the earliest" in KC.owed_line("kctest991", now, room) and "finished in about" in KC.owed_line("kctest991", now, room), "he reads real hours before he gives one")
KC._PACE.update(t=time.time(), step_s=200.0)              # slow work: the steps still fit the day, the HOUR does not
L = KC.load(now, room)
ok(L["steps"] <= L["room"] and L["rows"][0]["late"] and L["rows"][0] in L["short"], "steps that fit do not make an hour that fits")
ok("AFTER the time you said" in KC.owed_line("kctest991", now, room), "and he reads it")
KC._PACE.update(t=time.time(), step_s=3.0)
d0 = json.load(open(KM.STORE))
d0["missions"].append({"id": "m33333333", "uid": "kctest991", "cid": "c991", "what": "later", "status": "open", "next_t": now + 4 * 86400, "by": now + 4 * 86400 + 600})   # 4 d: beyond the 36 h horizon from the REAL clock at any hour (now = 01:00)
json.dump(d0, open(KM.STORE, "w"))
L2 = KC.load(now, room)
ok(L2["ahead"] == 1 and L2["steps"] == L["steps"] and len(L2["rows"]) == 4, "work owed for the coming days is in the book, apart from today's count")
KC._OWED.update(t=0); n_good = KC.owed_steps()
ok(n_good == int(L["steps"] * KC.RECOVERY + 0.999), "the guard holds back today's owed work + the recovery margin")
keep = open(KC.LEDGER, encoding="utf-8").read()
open(KC.LEDGER, "w").write("{ broken")
KC._BLIND_T[0] = time.time()
ok(KC.owed_line("kctest991", now, room).startswith("YOUR BOOK OF OWED WORK COULD NOT BE READ"), "an unreadable book is SAID, not taken for nothing owed")
ok(KC.load(now, room)["blind"]["ledger"], "and the reason is kept")
KC._OWED.update(t=0)
ok(KC.owed_steps() >= n_good, "while it is blind, the last count that was read still holds his optional activity back")
open(KC.LEDGER, "w", encoding="utf-8").write(keep)
ok(KC.load(now, room)["blind"] is None, "read again: no longer blind")
rt = time.time()
# 12-11 (owner scheduler point 6): paid goes first only while the others' wait is short - a job ready for KM.AGE_S or more
# competes on its waiting time. Ready times are therefore recent here (next_t 0..9 = ready since 1970 = all "late").
O = KM._order([{"id": "a", "paid": True, "next_t": rt - 50}, {"id": "b", "next_t": rt - 10, "by": rt + 3600},
               {"id": "c", "next_t": rt - 40}, {"id": "d", "next_t": rt - 60, "by": rt + 5 * 86400},
               {"id": "e", "next_t": rt - 5, "by": rt + 600}], now=rt)
ok([m["id"] for m in O] == ["e", "b", "a", "d", "c"], "a job with an hour he said, due inside a day, goes first - then paid, then oldest")
O = KM._order([{"id": "a", "paid": True, "next_t": rt - 50}, {"id": "c", "next_t": rt - KM.AGE_S - 10}, {"id": "d", "next_t": rt - 60}],
              now=rt)
ok([m["id"] for m in O] == ["c", "a", "d"], "a free job ready for AGE_S or more competes on its wait (paid never starves it)")
print("OWED: OK (%d checks)" % N[0])
