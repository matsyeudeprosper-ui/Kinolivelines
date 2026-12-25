"""kino_payelig - can this payer's money reach us? Country-level payment eligibility, fail closed (2026-12-25).

Owner / ChatGPT PM 12-25 ("country-level payment eligibility with unknown/unsupported fail-closed"): before Kino sends a
card link or any request for money, the payer's country must be KNOWN and served by the rail. Unknown -> ask the
country first (never guess it from a language or a name). Unsupported -> no money request; a free first conversation is
still fine. No Stripe ever (owner 12-25: he cannot receive Stripe money).

Rails:
  whop        Whop card invoice. Source: docs.whop.com/trust-and-safety/trust-safety-overview/sanctioned-countries
              (read 2026-12-25): "This list applies to both creators (sellers) and customers".
  promotedby  the buyer pays on promotedby.ai (USDC payout to the owner). Their own checkout decides; the same sanctions
              list is applied on our side (a US marketplace), anything else = allowed by them, not verified by us.
"""
import re

CHECKED = "2026-12-25"
WHOP_SOURCE = "https://docs.whop.com/trust-and-safety/trust-safety-overview/sanctioned-countries"
LOCAL_METHODS_SOURCE = "https://docs.whop.com/fr/payments-and-billing/local-payment-methods"   # 12-25 20:18 (ChatGPT)
# ISO 3166-1 alpha-2 of Whop's list (whole countries)
WHOP_BLOCKED = {
    "AF": "Afghanistan", "BY": "Belarus", "BI": "Burundi", "CF": "Central African Republic", "KM": "Comoros", "CU": "Cuba",
    "CD": "Democratic Republic of the Congo", "ER": "Eritrea", "HT": "Haiti", "IR": "Iran", "IQ": "Iraq", "LS": "Lesotho",
    "LY": "Libya", "MM": "Myanmar", "KP": "North Korea", "PS": "Palestine", "PG": "Papua New Guinea", "RU": "Russia",
    "SO": "Somalia", "SS": "South Sudan", "SD": "Sudan", "SY": "Syria", "VE": "Venezuela", "YE": "Yemen",
}
# Ukraine: only these regions are blocked - so a Ukrainian payer needs the region known first (fail closed)
UA_BLOCKED_REGIONS = ("crimea", "sevastopol", "donetsk", "luhansk", "zaporizhzhia", "kherson")
RAILS = ("whop", "promotedby")
BANNED_RAILS = {"stripe": "the owner cannot receive Stripe money (12-25) - never Stripe"}
_ISO2 = re.compile(r"^[A-Z]{2}$")


def norm(country):
    """'fr' / ' FR ' -> 'FR'; anything that is not a two-letter code -> '' (unknown: a name is never guessed into a code)"""
    c = str(country or "").strip().upper()
    if c == "UK":
        c = "GB"
    return c if _ISO2.match(c) and c not in ("XX", "ZZ") else ""


def eligible(country, rail="whop", region=""):
    """-> (True|False|None, why). None = not known yet: ask, never guess. False = this rail cannot take their money."""
    rail = str(rail or "").lower()
    if rail in BANNED_RAILS:
        return False, BANNED_RAILS[rail]
    if rail not in RAILS:
        return False, "unknown payment rail %r (only %s)" % (rail[:20], ", ".join(RAILS))
    c = norm(country)
    if not c:
        return None, "country_needed: ask the payer which country they pay from (their own words), never guess it"
    if c in WHOP_BLOCKED:
        return False, "%s cannot pay on %s (sanctions list, %s)" % (WHOP_BLOCKED[c], rail, WHOP_SOURCE)
    if c == "UA":
        r = str(region or "").strip().lower()
        if not r:
            return None, "region_needed: Ukraine - some regions are under sanctions; ask which region they pay from"
        if any(b in r for b in UA_BLOCKED_REGIONS):
            return False, "Ukraine, %s cannot pay on %s (sanctions list, %s)" % (region, rail, WHOP_SOURCE)
    # 12-25 c (GPT acceptance): a country gate is not currency / card / method / merchant / service eligibility - say so
    return True, ("%s passes the %s country check (not on its sanctions list) - that is all it proves: not that their card, "
                  "currency or payment method works, nor that %s accepts this service; only a link %s actually created "
                  "(fee_link answered ok with a url) can be offered, and only a confirmed payment is money. Even a created "
                  "link does not prove a given local method (a local wallet, bank transfer, pay-later) is open to this "
                  "buyer: %s shows local methods only when the currency, amount, pricing type, checkout surface and the "
                  "merchant's activation allow it (%s) - say a link is ready, never that a named method will work"
                  % (c, rail, rail, rail, rail, LOCAL_METHODS_SOURCE))


def rails(country, region=""):
    """-> {"country", "rails": [usable rails], "why": {rail: why}} - for Kino's view of a payer"""
    out = {"country": norm(country), "rails": [], "why": {}}
    for r in RAILS:
        ok, why = eligible(country, r, region)
        out["why"][r] = why
        if ok:
            out["rails"].append(r)
    return out


def state(country, rail="whop", region=""):
    """-> 'ok' | 'country_needed' | 'unsupported' (the deal book's pay_state)"""
    ok, _ = eligible(country, rail, region)
    return "ok" if ok else ("unsupported" if ok is False else "country_needed")
