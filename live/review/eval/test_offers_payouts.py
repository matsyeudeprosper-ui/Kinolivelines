"""test_offers_payouts.py (2026-12-09, owner points 6 + 7) - offline: temp stores, own locks, fake meaning reader, fake
platform APIs, synthetic kctest data. No network, no money, no email.
6. a yes accepts ONE offer version: from the customer's address, written after that version was sent, explicitly agreeing,
   not superseded; a material change (price / currency / scope) makes a new version and voids an earlier yes; backfill;
   completion and payment need checkable evidence
7. payouts per platform: due / pending / paid / failed / disputed / withdrawn; income only from a verified record, once"""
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
R.DEALS, R._LK, R._PAYLK, R.HERE = os.path.join(d, "deals.json"), threading.RLock(), threading.RLock(), d
R.PAYOUTS, R._POLK = os.path.join(d, "payouts.json"), threading.RLock()
I.STORE, I.LOG = os.path.join(d, "inc.json"), os.path.join(d, "inc.log")
sys.modules["kino_story"] = types.SimpleNamespace(milestone=lambda *a, **k: None)
sys.modules["kino_chatapp"] = types.SimpleNamespace(invite_link=lambda k: "https://example.invalid/kinochat?k=T")
WSTORE = {"checkouts": [], "payments": []}
fw = types.ModuleType("kino_whop")
fw._load = lambda e: WSTORE
fw.checkout_ref = lambda ref, amt, ccy, **k: {"ok": True, "url": "https://example.invalid/pay", "id": "ch_1"}
sys.modules["kino_whop"] = fw
verdict = {"v": True}
R.JUDGE = lambda kind, words, terms: verdict["v"]
R.URL_CHECK = lambda url: (200, url) if "live" in url else (404, url)

A, X = "kctest981@example.invalid", "kctest982@example.invalid"
T0 = time.time() - 5 * 86400
json.dump({"items": [{"id": "pq", "key": "pq", "name": "Synth Resto", "email": A, "stage": "replied", "country": "FR",
                      "history": [[T0, "contacted", "replied"]]}]}, open(K.STORE, "w"))
MAIL = {"sent": [{"to": A, "t": T0, "subject": "a preview", "text": "Hello, a preview for you. Reply 'yes, interested'."},
                 {"to": A, "t": T0 + 2 * 86400, "subject": "Re: price", "text": "The site, all included: 59 EUR, once."}],
        "received": [{"id": "<r1@example.invalid>", "from": A, "t": T0 + 86400, "subject": "Re: a preview",
                      "text": "Oui\n> Hello, a preview for you. Reply 'yes, interested'.\n> The site: 59 EUR"}]}


def save():
    json.dump(MAIL, open(os.path.join(d, "kino_mail.json"), "w"))


save()
print("6a. a yes accepts one offer version it came after")
K.job("pq", scope="one-page site with menu and hours", price="59", currency="EUR", status="agreed")
R.sync_jobs()
x = [y for y in R._deals()["deals"] if y["ref"] == "pq"][0]
o = R.offers(x["id"])
check("the written offer with the price is on record as version 1 (sent time = that email)",
      len(o) == 1 and o[0]["v"] == 1 and abs(o[0]["sent_t"] - (T0 + 2 * 86400)) < 1 and o[0]["to"] == A)
r = R.accept(x["id"], "Oui", ref="<r1@example.invalid>")
check("a 'yes' written BEFORE the 59 EUR offer cannot accept it (%s)" % r.get("why", "")[:60], not r["ok"] and "BEFORE" in r["why"])
check("words found only in the quoted mail below their reply are not theirs", R.accept(x["id"], "The site: 59 EUR")["ok"] is False)
MAIL["received"].append({"id": "<r2@example.invalid>", "from": X, "t": T0 + 3 * 86400, "subject": "Re: price", "text": "Yes, agreed"})
save()
check("the same words from another address are refused", R.accept(x["id"], "Yes, agreed")["ok"] is False)
MAIL["received"].append({"id": "<r3@example.invalid>", "from": A, "t": T0 + 3 * 86400, "subject": "Re: price", "text": "Maybe, what about photos?"})
save()
verdict["v"] = False
check("their words after the offer, but not an explicit yes (meaning reader: no) -> refused", R.accept(x["id"], "Maybe")["ok"] is False)
verdict["v"] = None
check("meaning unreadable (model down) -> refused, never assumed", R.accept(x["id"], "Maybe")["ok"] is False)
verdict["v"] = True
MAIL["received"].append({"id": "<r4@example.invalid>", "from": A, "t": T0 + 3 * 86400 + 60, "subject": "Re: price",
                         "text": "Yes, agreed for the site at 59"})
save()
check("an offer id that is not this deal's is refused", R.accept(x["id"], "Yes, agreed for the site", offer_id="o123")["ok"] is False)
r = R.accept(x["id"], "Yes, agreed for the site", ref="<r4@example.invalid>", version=1)
x = R._find(R._deals(), x["id"])
check("their explicit yes after version 1 accepts it, tied to offer + version + scope hash",
      r["ok"] and x["acceptance"]["v"] == 1 and x["acceptance"]["offer"] == o[0]["id"] and x["status"] == "accepted"
      and x["acceptance"]["scope_hash"] == R.scope_hash(x["scope"]))

print("6b. material change = new version, the earlier yes is void")
MAIL["sent"].append({"to": A, "t": T0 + 3 * 86400 + 600, "subject": "Re: price", "text": "Reminder: the site, 59 EUR."})
save()
R.sync_jobs()
check("a resend with the same terms keeps version 1 and its first sent time",
      len(R.offers(x["id"])) == 1 and abs(R.offers(x["id"])[0]["sent_t"] - (T0 + 2 * 86400)) < 1)
K.job("pq", price="69")
R.sync_jobs()
x = R._find(R._deals(), x["id"])
check("the price changed in the job: their yes is void, deal back to proposed, kept for the record",
      not x.get("acceptance") and x["status"] == "proposed" and x["acceptance_void"][0]["v"] == 1 and x["price"] == 69)
check("no new version until the new price is really sent", len(R.offers(x["id"])) == 1)
check("the old yes cannot accept the new terms", R.accept(x["id"], "Yes, agreed for the site")["ok"] is False)
MAIL["sent"].append({"to": A, "t": T0 + 4 * 86400, "subject": "Re: price", "text": "With the domain: 69 EUR."})
save()
R.sync_jobs()
o = R.offers(x["id"])
check("the new email with 69 EUR = version 2", len(o) == 2 and o[-1]["v"] == 2 and o[-1]["price"] == 69 and o[0].get("superseded_t"))
check("their old yes (written before version 2) still cannot accept it", R.accept(x["id"], "Yes, agreed for the site")["ok"] is False)
MAIL["received"].append({"id": "<r5@example.invalid>", "from": A, "t": T0 + 4 * 86400 + 60, "subject": "Re", "text": "OK for 69, go"})
save()
check("an answer naming version 1 is refused as superseded", "superseded" in R.accept(x["id"], "OK for 69", version=1).get("why", ""))
check("their yes after version 2 accepts version 2", R.accept(x["id"], "OK for 69")["ok"] and R._find(R._deals(), x["id"])["acceptance"]["v"] == 2)
K.job("pq", scope="one-page site with menu, hours and a booking form")
R.sync_jobs()
check("a scope change voids it too", not R._find(R._deals(), x["id"]).get("acceptance"))
check("an unsent scope change is no new version (the 69 EUR email is not re-used as if it carried it)",
      len(R.offers(x["id"])) == 2 and R.accept(x["id"], "OK for 69")["ok"] is False)
K.job("pq", scope="one-page site with menu and hours")
R.sync_jobs()
check("back to version 2's exact terms -> same version, their yes after it accepts again",
      R.accept(x["id"], "OK for 69")["ok"] and R._find(R._deals(), x["id"])["acceptance"]["v"] == 2)

print("6c. backfill: offers sent before offers were recorded")
B2 = "kctest983@example.invalid"
MAIL["sent"].append({"to": B2, "t": T0 + 7200, "subject": "price", "text": "Your site: 59 EUR in one payment."})
save()
check("wrong time -> refused", R.backfill_offer("pz", B2, 59, "EUR", T0)["ok"] is False)
check("price not in that email -> refused", R.backfill_offer("pz", B2, 79, "EUR", T0 + 7200)["ok"] is False)
r = R.backfill_offer("pz", B2, 59, "EUR", T0 + 7200)
check("version 1 recorded from the real sent email, no acceptance anywhere", r["ok"] and r["v"] == 1 and R.offers("pz")[0]["note"].startswith("backfilled"))
check("a second backfill does nothing", R.backfill_offer("pz", B2, 59, "EUR", T0 + 7200).get("already"))
pz = json.load(open(K.STORE))
pz["items"].append({"id": "pz", "key": "pz", "name": "Synth Brasserie", "email": B2, "stage": "quoted", "country": "BE", "history": []})
json.dump(pz, open(K.STORE, "w"))
K.job("pz", scope="site, domain and one year of hosting", price="59", currency="EUR", status="agreed")
R.sync_jobs()
oz = R.offers("pz")
check("the deal made later takes up the backfilled version 1 (same email, same price, its own scope)",
      len(oz) == 1 and oz[0]["v"] == 1 and oz[0]["deal"] and oz[0]["scope_hash"] == R.scope_hash("site, domain and one year of hosting"))

print("6d. completion and payment evidence")
did = x["id"]
check("free-text payment proof refused", R.paid(did, "PAYPAL-1")["ok"] is False)
WSTORE["payments"].append({"id": "pay_o", "mission": "deal:dOTHER", "status": "paid", "gross": 69.0, "currency": "eur"})
check("a Whop payment of another deal refused", R.paid(did, "whop:pay_o")["ok"] is False)
WSTORE["payments"].append({"id": "pay_q", "mission": "deal:" + did, "status": "paid", "gross": 69.0, "currency": "eur", "fees": 2.5, "tax": 0})
check("the Whop record of this deal is received, with Whop's own fee", R.paid(did, "whop:pay_q")["ok"]
      and R._find(R._deals(), did)["fees"] == 2.5 and R._find(R._deals(), did)["proof_kind"] == "platform")
R.move(did, "delivered")
check("a dead delivered address cannot complete it", R.complete(did, url="https://example.invalid/dead")["ok"] is False)
# 2026-12-09 owner rule (intentional change): HTTP 200 proves only 'accessible' - it never completes the work by itself.
# Here the requirement split is "model down" (no network, no browser): accessible is set, nothing above it, not completed.
R.SPLIT = lambda scope, msg: None
r = R.complete(did, url="https://example.invalid/live-site")
L = R._find(R._deals(), did).get("ladder") or {}
check("the delivered address answering live sets only 'accessible' - not completed (owner: 200 is not requirements met)",
      r["ok"] is False and "accessible" in L and "tested" not in L and "requirements_met" not in L
      and R._find(R._deals(), did).get("work") == "delivered")
R.SPLIT = None

print("7. payouts")
base = len(I._j()["ledger"])
check("Kino saying 'paid' (no verification) is refused", R.payout("bountyhub", "b1", "paid", gross=100)["ok"] is False)
check("Kino saying 'paid' as 'kino' is refused", R.payout("paypal", "p1", "paid", gross=100, verified_by="kino", record="x")["ok"] is False)
R.payout("bountyhub", "b1", "due", gross=100, currency="USD")
check("due is not income", len(I._j()["ledger"]) == base and R.payouts_summary()["USD"]["due"] == 100)
r = R.payout("bountyhub", "b1", "paid", gross=100, verified_by="api", record="claim:c1")
r2 = R.payout("bountyhub", "b1", "paid", gross=100, verified_by="api", record="claim:c1")
rev = lambda ref: round(sum(e["amount"] for e in I._j()["ledger"] if e["kind"] == "revenue" and str(e["ref"]).startswith(ref)), 2)
check("verified paid books 100 once (repeat books nothing)", r["booked"] == 100 and r2["booked"] == 0 and rev("payout:bountyhub:b1") == 100)
R.payout("bountyhub", "b1", "paid", fees=5, verified_by="owner", record="PAYPAL-TX-9")
check("the owner's PayPal receipt adds the real fee once; net 95", R.payouts("bountyhub")[0]["net"] == 95 and
      sum(e["amount"] for e in I._j()["ledger"] if e["kind"] == "expense" and str(e["ref"]).startswith("payoutfee:bountyhub:b1")) == 5)
check("status never goes back from paid", R.payout("bountyhub", "b1", "due")["status"] == "paid")
R.payout("bountyhub", "b1", "withdrawn", withdrawal={"ref": "w1", "amount": 60, "to": "bank"})
p = R.payouts("bountyhub")[0]
check("withdrawal: not income again, outstanding 35", rev("payout:bountyhub:b1") == 100 and p["outstanding"] == 35 and p["status"] == "withdrawn")
check("withdraw before anything is paid is refused", R.payout("paypal", "p9", "withdrawn", withdrawal={"ref": "w", "amount": 1})["ok"] is False)
R.payout("paypal", "p2", "paid", gross=40, currency="EUR", verified_by="owner", record="PP-2")
R.payout("paypal", "p2", "disputed", dispute={"id": "dp1", "lost": True})
check("a lost dispute reverses the payout once", rev("payout:paypal:p2") == 0 and
      (R.payout("paypal", "p2", "disputed")["booked"] == 0) and rev("payout:paypal:p2") == 0)

print("7b. Whop mirror: fees / net reconciled, never booked twice")
n_before = len(I._j()["ledger"])
WSTORE["payments"].append({"id": "pay_n", "mission": "deal:dZ", "status": "paid", "gross": 80, "fees": 3, "tax": 0, "refunded": 0,
                           "net": 70, "currency": "eur"})
R.sync_whop_payouts()
R.sync_whop_payouts()
pw = {p["ref"]: p for p in R.payouts("whop")}
check("Whop payments mirrored with gross / fees / net, counted by the deal - no ledger line",
      pw["pay_q"]["net"] == 66.5 and pw["pay_q"]["counted_by"] == "deal:" + did and len(I._j()["ledger"]) == n_before)
check("a net that does not add up is flagged", "NET GAP" in pw["pay_n"].get("note", ""))

print("7c. BountyHub read-only payout check (fake API)")
I._mut(lambda dd: dd.setdefault("opps", {}).update({
    "bountyhub:h1": {"id": "bountyhub:h1", "src": "bountyhub", "status": "merged", "amount": 50, "bounty": {"pr_num": 7}},
    "bountyhub:h2": {"id": "bountyhub:h2", "src": "bountyhub", "status": "pr_open", "amount": 80, "bounty": {"pr_num": 8}},
    "bountyhub:h3": {"id": "bountyhub:h3", "src": "bountyhub", "status": "pr_open", "amount": 30, "bounty": {"pr_num": 9}},
    "bountyhub:h4": {"id": "bountyhub:h4", "src": "bountyhub", "status": "eligible", "amount": 30}}))
API = {"h1": {"totalAmount": "50.00", "paymentStatus": "PAID", "claims": [
           {"id": "c-other", "isPaid": True, "claimedBy": {"username": "someone-else"}}]},
       "h2": {"totalAmount": "80.00", "paymentStatus": "PAID", "claims": [
           {"id": "c2", "isPaid": False, "pullRequestIsmerged": True, "claimedBy": {"username": "kctest-bot"},
            "claimDecisions": [{"isAccepted": True}]}]},
       "h3": {"totalAmount": "30.00", "claims": [{"id": "c3", "isPaid": False, "rejectedAt": "x", "rejectedReason": "dup",
                                                  "claimedBy": {"username": "kctest-bot"}}]}}
fetch = lambda u: {"data": API[u.rsplit("/", 1)[1]]}
R.sync_bountyhub_payouts(fetch=fetch, account="kctest-bot")
pb = {p["ref"]: p for p in R.payouts("bountyhub")}
check("merged PR, another person's paid claim -> DUE for us, not money", pb["h1"]["status"] == "due" and rev("payout:bountyhub:h1") == 0)
check("our claim accepted -> pending, not money", pb["h2"]["status"] == "pending" and rev("payout:bountyhub:h2") == 0)
check("our claim rejected -> failed", pb["h3"]["status"] == "failed")
check("an opportunity with no pull request is not asked about", "h4" not in pb)
API["h2"]["claims"][0]["isPaid"] = True
R.sync_bountyhub_payouts(fetch=fetch, account="kctest-bot")
R.sync_bountyhub_payouts(fetch=fetch, account="kctest-bot")
pb = {p["ref"]: p for p in R.payouts("bountyhub")}
check("BountyHub marks our claim paid -> paid (api, claim id), 80 booked once",
      pb["h2"]["status"] == "paid" and pb["h2"]["record"] == "claim:c2" and rev("payout:bountyhub:h2") == 80)
check("money() shows the payouts", "USD" in R.money()["payouts"])
print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)
