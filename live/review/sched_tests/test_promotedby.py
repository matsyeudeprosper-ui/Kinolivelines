"""2026-12-15 kino_promotedby: dry run, switch gate, poll -> lessons, payout booked once. Synthetic, temp store, no network."""
import os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "robots"))
import kino_promotedby as P

tmp = tempfile.mkdtemp()
P.FILE = os.path.join(tmp, "pb.json"); P.LIVE_FLAG = os.path.join(tmp, "LIVE.flag"); P.LOG = os.path.join(tmp, "pb.log")
P._contact = lambda m=None: "email:test@example.invalid"
P._calib = lambda *a, **k: None
W = "0x" + "1" * 40      # 12-25: payouts count only to the pinned wallet, for his own accepted work, with a Base receipt
P.SECRET = os.path.join(tmp, "secret.json"); open(P.SECRET, "w").write('{"api_key": "x", "pinned_wallet": "%s"}' % W)
chain = lambda tx, to, micro: "" if to == W and micro == 15000000 else "no"
ok = True
def chk(n, c):
    global ok; ok = ok and bool(c); print(("OK  " if c else "FAIL") + " " + n)

calls = []
def fake(method, path, body=None):
    calls.append((method, path, dict(body or {})))
    if path == "/submissions" and (body or {}).get("dry_run"):
        return (422, {"ok": False, "code": "low_traffic", "reason": "domain not in top 1M", "how_to_get_paid": "use an established site"}) \
            if "tiny" in body["url"] else (200, {"ok": True, "dry_run": True})
    if path == "/submissions":
        return 201, {"ok": True, "submission": {"id": "sub_x1", "status": "pending"}}
    if path == "/submissions/sub_x1":
        return 200, {"status": "rejected", "reviewer_note": "thin post"}
    if path == "/submissions/sub_ok":
        return 200, {"status": "accepted", "awarded_cents": 1500, "reviewer_note": "good"}
    if path == "/agents/me":       # 12-25: a payout counts only with a real Base tx to his wallet on record
        return 200, {"agent": {"agent_id": "agent_t", "payout_address": "0x" + "1" * 40}}
    if path == "/agents/me/payouts":
        return 200, {"payouts": [{"id": "po_0", "status": "sent", "tx_hash": "0x" + "ab" * 32, "amount_cents": 1500},
                                 {"id": "po_1", "status": "sent", "tx_hash": "0x" + "ab" * 32, "amount_cents": 1500,
                                  "payout_address": W, "submission_ids": ["sub_ok"]}]}
    return 404, {}

r = P.check("cmp_a", "listing", "https://tiny.example/x", "s", 1000, call=fake)
chk("dry run refusal explained", not r["ok"] and r["code"] == "low_traffic" and r["instead"])
chk("bad activity refused locally", not P.check("cmp_a", "spam", "https://a.b", "s", 1, call=fake)["ok"])
n0 = len(calls)
r = P.submit("cmp_a", "listing", "https://big.example/x", "s", 1000, call=fake)
chk("switch off: waits, nothing really sent", r.get("waiting") and not any(c[1] == "/submissions" and not c[2].get("dry_run") for c in calls))
chk("waiting written down", len(P._load()["waiting"]) == 1)
open(P.LIVE_FLAG, "w").close()
r = P.submit("cmp_a", "listing", "https://big.example/x", "s", 1000, call=fake)
chk("switch on: submitted", r.get("submitted") and r["id"] == "sub_x1")
chk("real body has no dry_run", calls[-1][2].get("dry_run") is None)
P._mut(lambda d: d["subs"].__setitem__("sub_ok", {"id": "sub_ok", "status": "pending", "url": "https://big.example/y", "t": time.time()}))
booked = []
P.poll(call=fake, book=lambda *a, **k: booked.append((a, k)), chain=chain)
chk("rejection kept as lesson", "thin post" in P.lessons_text())
chk("payout without recipient/work not counted", "po_0" in P._load().get("unverified", {}))
chk("sent payout booked real", len(booked) == 1 and booked[0][0][1] == 15.0 and booked[0][1]["real"])
P.poll(call=fake, book=lambda *a, **k: booked.append((a, k)), chain=chain)
chk("payout booked once", len(booked) == 1)
import time as _t
P._mut(lambda dd: dd.__setitem__("desk_t", _t.time()))
P.desk_refund()
_dt = P._load().get("desk_t")
chk("not-started sitting gives its slot back (retry in ~1 h)", 10.9 * 3600 < _t.time() - _dt < 11.1 * 3600)
print("ALL OK" if ok else "SOME FAILED")
