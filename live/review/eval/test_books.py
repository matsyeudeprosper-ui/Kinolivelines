"""test_books.py - 2026-12-07 (owner point 8: "Continue testing refunds, recurring contracts and the full sandbox payment
lifecycle. Separate fees, taxes, refunds and actual profit in the financial records").
Temp stores only. The sandbox rail is a fake HTTP answer (no network); nobody real can be reached.
    python review/eval/test_books.py
"""
import io, json, os, sys, tempfile, types

H = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.join(H, "..", "..")
sys.path.insert(0, os.path.join(LIVE, "robots"))
sys.path.insert(0, LIVE)
pushed = []
sys.modules["kino_urge"] = types.SimpleNamespace(add=lambda who, line: None)
sys.modules["kino_wallet"] = types.SimpleNamespace(income=lambda usd, what, ref: 0.0)
sys.modules["kino_work"] = types.SimpleNamespace(diary=lambda line: None)
sys.modules["kino_spend"] = types.SimpleNamespace(_j=lambda: {"spends": []}, _live_holds=lambda d, now: [],
                                                 totals=lambda: {"day": 0.0, "month": 0.0})
sys.modules["robot_warm"] = types.SimpleNamespace(ask_text=lambda *a, **k: '{"id": null}')

import kino_economy as E
import kino_missions as M
import kino_pay as P
import kino_income as I
import kino_life as KL

tmp = tempfile.mkdtemp()
E.COSTS, E.TTS, E.CFG = os.path.join(tmp, "c.jsonl"), os.path.join(tmp, "t.jsonl"), os.path.join(tmp, "cfg.json")
E.STORE, E.USAGE = os.path.join(tmp, "eco.json"), os.path.join(tmp, "usage.json")
M.STORE, M.OUTBOX = os.path.join(tmp, "missions.json"), os.path.join(tmp, "outbox.json")
P.STORE = os.path.join(tmp, "earnings.json")
I.STORE, I.LOG = os.path.join(tmp, "income.json"), os.path.join(tmp, "income.log")
json.dump({"invoices": []}, open(P.STORE, "w"))
json.dump({"missions": []}, open(M.STORE, "w"))
P.NOTIFY = lambda line: pushed.append(line)
KL.add_entry = lambda *a, **k: True
M.wake = lambda mid: None
M.feedback = lambda *a, **k: None
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok += bool(cond)
    fail += not cond
    print(("  ok    " if cond else "  FAIL  ") + name)


def fresh():
    E._CC.clear()
    E._LC.clear()


def pay(ref, usd):
    d = P._load()
    x = next(i for i in d["invoices"] if i["ref"] == ref)
    x.update(status="paid", paid_usd=usd, paid_t=1.0)
    P._save(d)


def mission(mid, ref, uid="client_b"):
    d = json.load(open(M.STORE))
    d["missions"].append({"id": mid, "uid": uid, "cid": uid + "_c", "paid": True, "ref": ref, "status": "working", "t": 1.0,
                          "log": [], "what": "job " + mid})
    json.dump(d, open(M.STORE, "w"))


def row(b, ref):
    return next((r for r in b["rows"] if r["ref"] == ref), None)


cmap = {"mA": 1.0, "mC": 3.0}
print("one-off job: fee, tax, money for others, AI cost and profit kept apart")
rA = P.manual(100, "site", kind="chatjob", cur="USD", uid="client_b", third=30)
mission("mA", rA)
pay(rA, 100.0)
fresh()
b = E.books(cmap)
a = row(b, rA)
fee = round(100 * E.QUOTE_DEFAULTS["payment_fee_pct"] / 100 + (E._usd(E.QUOTE_DEFAULTS["payment_fee_fixed_eur"], "EUR") or 0.35), 2)
check("gross 100, external 30, ai 1.0", a and a["gross"] == 100 and a["external"] == 30 and a["ai_cost"] == 1.0)
check("payment fee ESTIMATED %.2f and marked estimated" % fee, abs(a["payment_fee"] - fee) < 0.02 and a["fee_basis"] == "estimated")
check("tax 0 and marked NOT SET (owner blocker)", a["tax"] == 0 and "NOT SET" in a["tax_basis"])
check("profit = gross - fee - tax - refunded - external - ai (%.2f)" % a["profit"], abs(a["profit"] - (100 - fee - 30 - 1.0)) < 0.02)

print("the owner records the real fee; tax set in config")
d = P._load()
next(i for i in d["invoices"] if i["ref"] == rA)["fee_usd"] = 4.1
P._save(d)
json.dump({"quote": {"tax_pct": 20}}, open(E.CFG, "w"))
fresh()
a = row(E.books(cmap), rA)
check("recorded fee used and marked recorded", a["payment_fee"] == 4.1 and a["fee_basis"] == "recorded")
check("tax 20%% of gross = 20 and profit follows (%.2f)" % a["profit"], a["tax"] == 20 and abs(a["profit"] - (100 - 4.1 - 20 - 30 - 1)) < 0.02)
os.remove(E.CFG)

print("refunds: full and partial, owed vs done")
rB = P.manual(60, "logo", kind="chatjob", cur="USD", uid="client_b")
pay(rB, 60.0)
P.refund_due(rB, why="failed before delivery")
fresh()
bb = row(E.books(cmap), rB)
check("refund OWED shows in refund_due, not in refunded, profit not yet reduced", bb["refund_due"] == 60 and bb["refunded"] == 0)
P.refund_done(rB, note="sent back")
fresh()
bb = row(E.books(cmap), rB)
check("refund DONE: refunded 60, fee kept (rails keep it) -> profit negative %.2f" % bb["profit"],
      bb["refunded"] == 60 and bb["profit"] < 0 and abs(bb["profit"] + bb["payment_fee"]) < 0.02)
rP = P.manual(50, "flyer", kind="chatjob", cur="USD", uid="client_b")
pay(rP, 50.0)
P.refund_due(rP, 10, why="one page missing")
P.refund_done(rP)
fresh()
pp = row(E.books(cmap), rP)
check("partial refund 10 of 50 -> refunded 10, profit 40 - fee", pp["refunded"] == 10 and abs(pp["profit"] - (40 - pp["payment_fee"])) < 0.02)

print("recurring contract: one line per month paid, AI cost split over the months")
rC1 = P.manual(29, "social posts month 1", kind="chatjob", cur="USD", uid="client_b", monthly=True)
mission("mC", rC1)
pay(rC1, 29.0)
M.contract_open("mC", 29, "social posts", rC1)
rC2 = P.manual(29, "social posts month 2", kind="chatjob", cur="USD", uid="client_b", monthly=True, renews="mC")
pay(rC2, 29.0)
M.contract_paid("mC", rC2)
fresh()
b = E.books(cmap)
c1, c2 = row(b, rC1), row(b, rC2)
check("two monthly lines", c1 and c2 and c1["kind"] == c2["kind"] == "monthly" and b["totals"]["monthly_n"] == 2)
check("the contract's AI cost 3.0 split 1.5 + 1.5", c1["ai_cost"] == 1.5 and c2["ai_cost"] == 1.5)
rC3 = P.manual(29, "social posts month 3", kind="chatjob", cur="USD", uid="client_b", monthly=True, renews="mC")
fresh()
check("an unpaid month card is not in the books", row(E.books(cmap), rC3) is None)

print("test chats and unpaid quotes never enter the books")
rT = P.manual(80, "test", kind="chatjob", cur="USD", uid="kctest991")
pay(rT, 80.0)
fresh()
b = E.books(cmap)
check("test chat payment excluded", row(b, rT) is None)
check("totals add up: profit = sum of lines", abs(b["totals"]["profit"] - sum(r["profit"] for r in b["rows"])) < 0.01)
check("revenue() agrees with books on net received", abs(E.revenue()["jobs_received_usd"] - (b["totals"]["gross"] - b["totals"]["refunded"])) < 0.02)

print("sandbox rail lifecycle: invoice -> IPN paid -> ON_PAID -> books (fake rail, no network)")
P._cfg = lambda: {"np_api_key": "SANDBOX-FAKE", "np_sandbox": True, "public_origin": "http://127.0.0.1"}
seen = {}


class _R(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_open(req, timeout=20):
    seen["url"] = req.full_url
    return _R(json.dumps({"invoice_url": "https://sandbox.example/inv/1"}).encode())


real_open = P.urllib.request.urlopen
P.urllib.request.urlopen = fake_open
try:
    rS, url = P.create(45, "sandbox job", kind="link")
finally:
    P.urllib.request.urlopen = real_open
check("the invoice goes to the SANDBOX api, never production", seen.get("url", "").startswith("https://api-sandbox.nowpayments.io"))
check("waiting invoice is not money", row(E.books(cmap), rS) is None)
got = []
P.ON_PAID[:] = [lambda x: got.append(x["ref"])]
check("IPN for a foreign order is ignored", P.paid("other|thing|1", 45, "p0") is False)
check("IPN for his order marks it paid", P.paid("kino|earn-%s|1" % rS, 45, "p1") and P.status_of(rS) == "paid")
check("ON_PAID fired once; a repeat IPN changes nothing", got == [rS] and P.paid("kino|earn-%s|1" % rS, 45, "p1") and got == [rS])
fresh()
s = row(E.books(cmap), rS)
check("the sandbox payment is in the books with its fee estimated", s and s["gross"] == 45 and s["fee_basis"] == "estimated")
print("\n%d/%d passed" % (ok, ok + fail))
sys.exit(1 if fail else 0)
