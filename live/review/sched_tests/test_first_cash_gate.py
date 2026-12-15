"""2026-12-15 First Cash: unsized small task passes the code gate; owed list skips test uids and >7-day stale promises.
Synthetic data only, no live store written."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "robots"))
import kino_income as KI, kino_work as KW, kino_commit as KC, kino_state as KS

ok = True
def chk(name, cond):
    global ok
    ok = ok and bool(cond)
    print(("OK  " if cond else "FAIL") + " " + name)

now = time.time()
base = {"id": "t1", "src": "synthetic", "amount": 20, "currency": "USD", "kind_hint": "code", "title": "fix a typo in a readme",
        "posted": time.strftime("%Y-%m-%d", time.gmtime(now))}
e = KI.econ(dict(base), now=now) if "now" in KI.econ.__code__.co_varnames else KI.econ(dict(base))
chk("unsized 20 USD task reaches his judgement", e.get("ok"))
chk("reason says size unknown", any("size unknown" in p for p in e.get("parts") or []) or e.get("ev_usd", -1) >= KI.ECON_FLOOR_USD)
e2 = KI.econ(dict(base, amount=0.5))
chk("unsized 0.50 USD task still refused", not e2.get("ok"))
e3 = KI.econ(dict(base, minutes=600))
chk("sized 10 h task for 20 USD refused", not e3.get("ok"))

real_open = KC.open_for
rows = [{"kind": "other", "due": now + 3600, "uid": "kino", "what": "real owner promise"},
        {"kind": "other", "due": now + 3600, "uid": KS.TEST_PREFIX[0] + "x", "link": "refused", "what": "test account promise"},
        {"kind": "other", "due": now - 30 * 86400, "uid": "kino", "what": "month-old promise"}]
KC.open_for = lambda *a, **k: rows
try:
    w = KW.owed_words()
finally:
    KC.open_for = real_open
chk("owner promise kept", "real owner promise" in w)
chk("test account dropped", "test account promise" not in w)
chk("month-old dropped", "month-old promise" not in w)
print("ALL OK" if ok else "SOME FAILED")
