"""12-23 c: team stays internal, unique-person funnel (Whop counted, owner tests apart), backups + recovery check, test guard.
Synthetic data, temp folders only."""
import json, os, sys, tempfile, time, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
OK = FAIL = 0


def check(name, cond):
    global OK, FAIL
    if cond:
        OK += 1
    else:
        FAIL += 1
        print("FAIL", name)


# ---- 1. the team stays internal
import kino_one as K1
check("leak: Muse named", K1._leaks("Muse can, though: she has a logged-in account.") == ["Muse"])
check("leak: Dot named", K1._leaks("I asked Dot to compare them.") == ["Dot"])
check("leak: model named", "ChatGPT" in K1._leaks("ChatGPT helps me"))
check("no leak: ordinary words", K1._leaks("I am amused by the dot on the map, a codex of rules") == [])
check("no leak: own work", K1._leaks("Je regarde Leboncoin pour toi, je reviens avec les liens.") == [])
src1 = open(K1.__file__, encoding="utf-8").read()
check("prompt carries the rule", "THE TEAM STAYS INTERNAL" in src1 and "Only the owner" in src1)
src_m = open(os.path.join(os.path.dirname(K1.__file__), "kino_mail.py"), encoding="utf-8").read()
check("mail guard present", "this email names a teammate" in src_m)
src_f = open(os.path.join(os.path.dirname(K1.__file__), "kino_fb.py"), encoding="utf-8").read()
check("fb: never mention Muse + cannot edit", src_f.count("never mention Muse") == 2 and src_f.count("cannot edit or delete") == 2)
import kino_delegate as KDg
check("muse knowledge: add only", "never edit or delete" in KDg.OWNER_SAYS["muse"])

# ---- 2. unique-person funnel
import kino_match as M
import kino_funnel as KF
tmp = tempfile.mkdtemp()
M.STORE = os.path.join(tmp, "match.json")
now = time.time()
store = {"profiles": {
    "c1": {"side": "demand", "src": "lead", "person": "alpha@example.test", "url": "https://x.test/1"},
    "c2": {"side": "demand", "src": "lead", "person": "beta@example.test", "url": "https://x.test/2"},
    "s1": {"side": "supply", "src": "lead", "person": "gamma@example.test", "url": "https://x.test/3"}},
    "matches": {
        "m1": {"demand": "c1", "supply": "s1", "to": "customer", "sent": now, "replied": now},
        "m2": {"demand": "c1", "supply": "s1", "to": "customer", "sent": now},          # same person, second pair
        "m3": {"demand": "c2", "supply": "s1", "to": "customer"},                       # never sent: a pair only
        "m4": {"demand": "c2", "supply": "s1", "to": "provider", "sent": now}}}
json.dump(store, open(M.STORE, "w"))
M._person = lambda p: p.get("person")
opps = {"o1": {"status": "applied", "extra": {"contact": "delta@example.test", "klass": "own_self"}},
        "o2": {"status": "answered", "extra": {"contact": "ALPHA@example.test", "klass": "match_customer"}},
        "o3": {"status": "lead", "extra": {"contact": "eps@example.test"}}}
wp = os.path.join(tmp, "whop.json")
json.dump({"ledger": [{"payment": "pay_vtqjkCoxbuUDDo", "currency": "usd", "net": 0.53},
                      {"payment": "pay_real1", "currency": "eur", "net": 40.0}]}, open(wp, "w"))
deals = {"d1": {"buyer": "alpha@example.test", "status": "completed", "steps": {
                    "buyer_agreed": now, "settlements": [{"currency": "gbp", "amount": 12}],
                    "converted": {"t": now, "evidence": "provider confirmed the sale in writing"},
                    "delivered": {"t": now, "evidence": "buyer confirmed receipt"}}},
         "d2": {"buyer": "zeta@example.test", "status": "completed", "steps": {"buyer_agreed": now}},   # a yes, no evidence
         "d3": {"buyer": "ALPHA@example.test", "status": "active", "steps": {          # same person again, another channel
                    "result_verified": {"t": now, "evidence": "booking seen"}}}}
f = KF.build(now=now, opps=opps, match_path=M.STORE, deals=deals, commerce={"conversations": 2}, whop_path=wp, register=[])
check("messaged = unique people", f["messaged"] == 3)          # alpha (2 pairs + 1 letter), gamma (provider), delta
check("own offer counted", f["messaged_own_offer"] == 1)
check("replied unique", f["replied"] == 1)
check("pairs apart", f["potential_pairs"] == 4)
check("whop real money counted", f["money_received"].get("EUR") == 40.0)
check("owner test apart", f["owner_tests"] == {"USD": 0.53} and "USD" not in f["money_received"])
check("settlement counted", f["money_received"].get("GBP") == 12)
check("booking + served: evidence only, one person once (d2's bare yes is not a booking)",
      f["verified_bookings"] == 1 and f["served"] == 1)
check("no names in output", "example.test" not in json.dumps(f))
bridge = os.path.join(tmp, "bridge")
check("write -> path", KF.write(bridge=bridge, data=f) == KF.OUT)
f2 = dict(f, updated="later")
check("write: clock only -> no commit", KF.write(bridge=bridge, data=f2) is None)

# ---- 3. backups + recovery check
import kino_backup as KB
src, dst = os.path.join(tmp, "robots"), os.path.join(tmp, "bk")
os.makedirs(src)
big = {"opps": {str(i): {"x": "y" * 60} for i in range(200)}}
json.dump(big, open(os.path.join(src, "kino_a.json"), "w"))
json.dump({"n": 1}, open(os.path.join(src, "kino_tiny.json"), "w"))
KB.LOG = os.path.join(tmp, "bk.log")
z = KB.snap(src=src, dst=dst, now=now)
check("snapshot made", os.path.exists(z) and "kino_a.json" in zipfile.ZipFile(z).namelist())
check("check fine", KB.check(src=src, dst=dst) == [])
check("alarm file in temp", os.path.exists(os.path.join(src, "kino_backup_alarm.json")))
json.dump({"opps": {str(i): {"x": "y" * 60} for i in range(50)}}, open(os.path.join(src, "kino_a.json"), "w"))
p = KB.check(src=src, dst=dst)
check("loss found", len(p) == 1 and p[0]["book"] == "kino_a.json")
os.remove(os.path.join(src, "kino_a.json"))
check("vanished found", "vanished" in KB.check(src=src, dst=dst)[0]["what"])
KB.restore(z, "kino_a.json", src=src)
check("restore", len(json.load(open(os.path.join(src, "kino_a.json")))["opps"]) == 200)
for i in range(60):
    open(os.path.join(dst, "kino_202601%02d_%02d0000.zip" % (1 + i // 24, i % 24)), "wb").write(b"PK")
KB.prune(dst)
left = [x for x in os.listdir(dst) if x.startswith("kino_2")]
check("prune keeps 48 + daily", 48 <= len(left) <= 48 + KB.KEEP_DAILY)

# ---- 4. test guard
import kino_testguard as KG
check("guard: is_test", KG.is_test(["python", "test_x.py"]) and not KG.is_test(["python", "kino_app.py"]))
live = os.path.join(KG.LIVE, "robots", "kino_income.json")
check("guard: live protected", KG.protected(live))
check("guard: temp free", not KG.protected(os.path.join(tempfile.gettempdir(), "x.json")))
check("guard: review free", not KG.protected(os.path.join(KG.LIVE, "review", "eval", "out.txt")))
KG.install(force=True)
try:
    open(os.path.join(KG.LIVE, "robots", "kino_guard_probe.json"), "w").write("{}")
    blocked = False
except PermissionError:
    blocked = True
check("guard: write refused", blocked or KG._on["mode"] == "warn")
check("guard: temp still writable", open(os.path.join(tmp, "ok.txt"), "w").write("1") == 1)

# ---- 5. a teammate asked by name (12-22: "#equipe muse | ..." went nowhere)
caps = {"muse": {"task_types": [{"type": "price_check", "est_turnaround_min": 30}, {"type": "logged_in_platform_search", "est_turnaround_min": 30}],
                 "workload": {"open": 0}, "max_parallel": 3, "agent": "muse"},
        "claude": {"task_types": [{"type": "code_change", "est_turnaround_min": 30}], "workload": {"open": 0}, "max_parallel": 3}}
KDg.LOG = os.path.join(tmp, "dg.log")
pick = lambda s, u: {"type": "logged_in_platform_search"} if s.startswith("A teammate was asked") else {"fits": True, "why": "ok"}
r = KDg.submit(tempfile.mkdtemp(), {"task_type": "muse", "brief": "cheapest washing machines on a classifieds site"}, caps,
               path=os.path.join(tmp, "dg.json"), fit=pick)
check("name -> that teammate, type read", r.get("to") == "muse" and r["job"]["task_type"] == "logged_in_platform_search")
r = KDg.submit(tempfile.mkdtemp(), {"task_type": "muse", "brief": "x"}, caps, path=os.path.join(tmp, "dg.json"),
               fit=lambda s, u: {"type": "invented"})
check("name: unknown type never invented", r.get("to") is None)
r = KDg.submit(tempfile.mkdtemp(), {"task_type": "claude", "brief": "x"}, caps, path=os.path.join(tmp, "dg.json"), fit=pick)
check("name: engineer never a chat errand", r.get("to") is None)

print("%d ok, %d failed" % (OK, FAIL))
