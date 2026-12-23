"""Real commercial numbers (2026-12-22 night, owner: "measure real conversation-to-quote, quote-to-agreement,
agreement-to-payment and repeat-customer conversion rates, alongside actual profit and customer satisfaction").
Counts only - no names, no addresses (safe for the public repo).   python commerce_report.py [--days 90] [--json]"""
import os, sys, json, argparse
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "robots"))
import kino_commerce as KC

ap = argparse.ArgumentParser()
ap.add_argument("--days", type=int, default=90)
ap.add_argument("--json", action="store_true")
a = ap.parse_args()
f = KC.funnel(days=a.days)
try:                                              # the matchmaking side, for one picture
    import kino_match as KM
    f["matchmaking"] = KM.funnel()
except Exception as e:
    f["matchmaking"] = {"error": str(e)[:120]}
try:                                              # 12-23 owner: unique people + real money (Whop included)
    import kino_funnel as KF
    f["unique_people"] = KF.build()
except Exception as e:
    f["unique_people"] = {"error": str(e)[:120]}
if a.json:
    print(json.dumps(f, ensure_ascii=False, indent=1))
    sys.exit(0)
pe = (f.get("matchmaking") or {}).get("people") or {}
if pe:                                            # 12-23 (owner pt 7): people and money first, match pairs last
    print("Matchmaking people: contacted %d | replied %d | introduced %d | booked %d | paid %d | earned %s"
          % (pe["contacted"], pe["responded"], pe["introduced"], pe["booked"], pe["paid"], pe["earned"] or "nothing yet"))
    print("  in play: %d customers, %d providers (potential pairs: %d)" % (pe["customers_in_play"], pe["providers_in_play"],
                                                                        pe["potential_pairs"]))
u = f.get("unique_people") or {}
if "messaged" in u:
    money = ", ".join("%.2f %s" % (v, c) for c, v in u["money_received"].items()) or "nothing yet"
    print("UNIQUE PEOPLE: messaged %d (own offer %d, introduction %d) | replied %d | served %d | verified bookings %d"
          % (u["messaged"], u["messaged_own_offer"], u["messaged_introduction"], u["replied"], u["served"],
             u["verified_bookings"]))
    print("MONEY RECEIVED (real, Whop production + paid deals): %s | owner tests apart: %s | potential pairs: %d"
          % (money, ", ".join("%.2f %s" % (v, c) for c, v in u["owner_tests"].items()) or "none", u["potential_pairs"]))
pct = lambda x: "-" if x is None else "%d%%" % round(100 * x)
print("People in a sale (last %d days): %d | they wrote back: %d | quoted: %d | agreed: %d | paid: %d | repeat: %d | said no: %d"
      % (a.days, f["people"], f["conversations"], f["quoted"], f["agreed"], f["paid"], f["repeat"], f["declined"]))
print("Rates: conversation->quote %s, quote->agreement %s, agreement->payment %s, repeat %s" % tuple(
    pct(f["rates"][k]) for k in ("conversation_to_quote", "quote_to_agreement", "agreement_to_payment", "repeat")))
print("Profit (paid deals, net): %.2f USD | satisfaction: %s" % (f["profit_usd"], f["satisfaction"]))
print("Stages: %s" % ", ".join("%s %d" % kv for kv in f["by_stage"].items() if kv[1]))
print("Concerns raised: %s" % (", ".join("%s %d" % kv for kv in sorted(f["objections"].items(), key=lambda x: -x[1])) or "none"))
