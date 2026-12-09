"""test_register.py (2026-12-09, Operation First Revenue) - offline: temp stores, own locks, fake model. No network, no contact.
1. an unreadable answer (model down) holds contact and is re-read - never a permanent opt-out; a real stop still opts out
2. duplicate records of one business share the outreach limits
3. register: one row per business, warm first; money: a yes is promised, only a paid deal with proof is received"""
import json, os, sys, tempfile, threading, time, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_sales as K
import kino_register as R
import kino_income as I

OK = FAIL = 0


def check(name, cond):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name)


d = tempfile.mkdtemp()
K.OPTOUT, K.STORE, K.LOG = [os.path.join(d, n) for n in ("o.json", "p.json", "l.log")]
K._LK = threading.Lock()
R.DEALS, R._LK, R._PAYLK = os.path.join(d, "deals.json"), threading.RLock(), threading.RLock()
R.HERE = d                                   # their messages / our offers / cost lines: temp files, never the live ones
R.PAYOUTS, R._POLK = os.path.join(d, "payouts.json"), threading.RLock()
R.JUDGE = lambda kind, words, terms: True    # meaning reader faked (identity, time and version stay real code)
I.STORE, I.LOG = os.path.join(d, "inc.json"), os.path.join(d, "inc.log")
mode = {"v": "down"}


def ask_json(*a, **k):
    if mode["v"] == "down":
        raise RuntimeError("no model")
    return {"stop": mode["v"] == "stop"}


fake = types.ModuleType("robot_warm")
fake.ask_json = ask_json
sys.modules["robot_warm"] = fake
sys.modules["kino_story"] = types.SimpleNamespace(milestone=lambda *a, **k: None)
sys.modules["kino_chatapp"] = types.SimpleNamespace(invite_link=lambda k: "https://example.invalid/kinochat?k=T")  # never the live link store
now = time.time()
A, B, C = "kctest995@example.invalid", "kctest996@example.invalid", "kctest997@example.invalid"
json.dump({"items": [
    {"id": "a1", "key": "a1", "name": "Synth Cafe", "email": A, "stage": "contacted", "country": "FR", "history": [[now - 9e4, "found", "contacted"]], "sent": [{"t": now - 86400, "day": "x"}]},
    {"id": "a2", "key": "a2", "name": "Synth Cafe", "email": A, "stage": "preview", "country": "FR", "preview": "https://example.invalid/p", "history": []},
    {"id": "a3", "key": "a3", "name": "Synth Cafe", "stage": "lost", "history": []},
    {"id": "b1", "key": "b1", "name": "Synth Bakery", "email": B, "stage": "contacted", "country": "FR", "history": [[now - 9e4, "found", "contacted"]]},
    {"id": "c1", "key": "c1", "name": "Synth Salon", "email": C, "stage": "contacted", "country": "FR", "history": [[now - 9e4, "found", "contacted"]]},
]}, open(K.STORE, "w"))

print("1. stop reader")
K.on_mail(B, "Re: hi", "what is your price?")
check("model down: held, not opted out for ever", K.opted_out(B) and B not in json.load(open(K.OPTOUT))["emails"])
K.recheck_held()
check("still held while the model is down", len(json.load(open(K.OPTOUT))["held"]) == 1)
mode["v"] = "nostop"
K.recheck_held()
check("re-read as a question: free again and 'replied'", not K.opted_out(B) and K.find(B)["stage"] == "replied")
mode["v"] = "down"
K.on_mail(C, "Re: hi", "stop")
mode["v"] = "stop"
K._STOP_MEMO.clear()
K.recheck_held()
check("a real stop, once readable, is an opt-out", C in json.load(open(K.OPTOUT))["emails"])

print("2. duplicate outreach")
K.offer = lambda: {"postal_address": "x", "daily_emails": 15}
r = K.outreach(None, "a2", "hi", "x" * 100 + " https://example.invalid/p")
check("a second record of the same business sees the first email (%s)" % r, "days after your first email" in r)

print("3. register + money")
rows = R.customers()
check("one row per business (3 records -> 1)", sum(1 for x in rows.values() if x["name"] == "Synth Cafe") == 1)
check("warm customer listed first", [x["name"] for x in R.warm()] == ["Synth Bakery"])
check("opt-out lands in declined", any(x["email"] == C for x in R.register()["declined_optout"]))
did = R.deal("Synth Bakery", "one-page site", 59, "EUR", ref=B)["id"]
# 2026-12-09 (owner point 5): accepted only with the customer's own written yes - intentional change, the test gives it
check("accepted without their written yes is refused", R.move(did, "accepted")["ok"] is False)
# 2026-12-09 (owner point 6): a yes accepts one offer version it came AFTER - the offers carry their sent time now
json.dump({"received": [{"id": "<m1@example.invalid>", "from": "Synth Bakery <%s>" % B, "subject": "Re: site", "t": now - 600,
                         "text": "OK for the one-page site at 59 EUR, go ahead"},
                        {"id": "<m2@example.invalid>", "from": C, "subject": "Re: site", "t": now - 500, "text": "Yes we agree, let's do it"}],
           "sent": [{"to": C, "t": now - 3600, "subject": "offer", "text": "One-page site: 59 EUR, delivered in 3 days."},
                    {"to": B, "t": now - 3600, "subject": "offer", "text": "One-page site: 59 EUR."}]},
          open(os.path.join(d, "kino_mail.json"), "w"))
check("words they never wrote are refused", R.accept(did, "yes for 99 EUR", ref="<m1@example.invalid>")["ok"] is False)
check("their real words accept the deal", R.accept(did, "OK for the one-page site at 59 EUR", ref="<m1@example.invalid>")["ok"])
m = R.money()
check("an accepted deal is promised, not received", m["promised_usd"] > 0 and m["received_usd"] == 0)
check("paid without proof is refused", R.paid(did, "")["ok"] is False and R.money()["received_usd"] == 0)
# 2026-12-09 (owner point 6, intentional change): a free proof string is not evidence; the owner's own confirmation is
check("paid with a free proof string is refused", R.paid(did, "SYNTH-1")["ok"] is False and R.money()["received_usd"] == 0)
check("owner-confirmed manual payment is received", R.owner_paid(did, "SYNTH-1", 59, "EUR")["ok"] and R.money()["received_usd"] > 0)
check("paid twice is refused, no double income", R.owner_paid(did, "SYNTH-1", 59, "EUR")["ok"] is False and len(I._j()["ledger"]) == 1)
print("4. won job -> deal -> Whop link -> Whop-confirmed payment (fake Whop, no network)")
calls, WSTORE = [], {"checkouts": [], "payments": []}
fw = types.ModuleType("kino_whop")
fw.checkout_ref = lambda ref, amt, ccy, **k: (calls.append((ref, amt, ccy)), {"ok": True, "url": "https://example.invalid/pay", "id": "ch_1"})[1]
fw._load = lambda e: WSTORE
sys.modules["kino_whop"] = fw
check("no link before an agreed job", R.pay_link("Synth Salon")["ok"] is False and not calls)
K.job("c1", scope="one-page site", price="59", currency="EUR", status="agreed")
R.sync_jobs()
dj = [x for x in R._deals()["deals"] if x["ref"] == "c1"]
check("Kino's 'agreed' alone makes a PROPOSED deal that says what is missing (intentional change)",
      len(dj) == 1 and dj[0]["status"] == "proposed" and dj[0].get("missing") and dj[0]["price"] == 59)
check("no link before their written yes", R.pay_link("c1")["ok"] is False and not calls)
check("their yes (price in our written offer) accepts it", R.accept(dj[0]["id"], "Yes we agree", ref="<m2@example.invalid>")["ok"])
dj = [x for x in R._deals()["deals"] if x["ref"] == "c1"]
check("the won job became one accepted deal", len(dj) == 1 and dj[0]["status"] == "accepted" and dj[0]["price"] == 59)
R.sync_jobs()
check("syncing again makes no second deal", len([x for x in R._deals()["deals"] if x["ref"] == "c1"]) == 1)
pl = R.pay_link("c1")
check("link for exactly the agreed price", pl["ok"] and calls[-1] == ("deal:" + dj[0]["id"], 59, "eur"))
before = R.money()["received_usd"]
K.job("c1", status="paid")
R.sync_jobs()
check("Kino marking the job 'paid' is not money", R.money()["received_usd"] == before)
WSTORE["payments"].append({"id": "pay_1", "mission": "deal:" + dj[0]["id"], "status": "paid", "gross": 59.0, "fees": 2.1, "tax": 0})
check("Whop-confirmed payment closes the deal once", R.sync_payments() == 1 and R.sync_payments() == 0)
check("received rises by the payment, fee booked", R.money()["received_usd"] > before and R.money()["expenses_usd"] > 0)
check("no link after payment", R.pay_link("c1")["ok"] is False)
print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)
