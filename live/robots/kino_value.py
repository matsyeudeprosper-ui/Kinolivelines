"""Added Value Score - what Kino really adds to one match (owner 2026-12-25, "Added Value & Cross-Market Intelligence").

Kino sells solutions, not information people already have. For one customer request + one provider this says how much a
connection made BY HIM is worth to them and to him, from what is stored - never from word lists on the text:

  discovery     beyond their own reach: the same Facebook group / community (they can already see each other) is low, the
                same open network or marketplace is middling, a different group, Kino's own network or an independent
                source is high
  time_saved    the request waited with nobody answering (its own reply count)
  price         the provider's price within the customer's budget (only when both are known, same currency)
  urgency       his reading of the request (now / soon / flexible)
  availability  what shows the provider can take it (his matching's evidence)
  alternatives  other providers he holds for the same request (a choice, a fallback)
  reliability   verified at their own pages, a written yes to receive requests, experience shown
  resolution    the request is still open (a teammate checked it) or closed
  pay           the payer's country passes the payment rail's country check (kino_payelig) / a stated budget
  profit        his own fee for the route, net of what the work costs him; nothing when no fee may be asked

Each part = {"v": 0..1, "ev": what shows it, "prior": True when nothing on disk says it}. score = weighted mean.
A same-community match goes ahead only with something concrete he adds (shown availability, an alternative, an urgent
request still unanswered and verified open, a better price); otherwise it is parked - never deleted - with the reason
NO_VALUE, and comes back by itself when new evidence appears (the offer round looks again hourly).
"""
import re
import time
from urllib.parse import urlparse

WEIGHTS = {"discovery": 0.18, "time_saved": 0.08, "price": 0.06, "urgency": 0.10, "availability": 0.12,
           "alternatives": 0.06, "reliability": 0.10, "resolution": 0.12, "pay": 0.10, "profit": 0.08}
PRIOR = {"discovery": 0.5, "time_saved": 0.5, "price": 0.5, "urgency": 0.5, "availability": 0.4, "alternatives": 0.3,
         "reliability": 0.4, "resolution": 0.6, "pay": 0.5, "profit": 0.4}
DISCOVERY = {"same_community": 0.15, "same_platform": 0.45, "cross_community": 0.75, "own_network": 0.9, "independent": 0.9}
# own_network (12-25 20:18): a provider HE verified / who agreed to his requests, found outside the customer's group - kept
# apart from "independent" (two unrelated sources) so the report shows which of the two it really is
URGENCY = {"now": 1.0, "soon": 0.8, "flexible": 0.3}
VALUE_MIN = 0.3            # below this nothing he adds is worth a first message yet (parked, comes back on new evidence)
NO_VALUE = "they can already reach each other; nothing extra to offer yet"
COST_EUR = 0.05            # what one introduction costs him in model calls (spend guard: ~0.003 USD a call, ~15 calls)
FEE_FULL_EUR = 10.0        # a net fee this size or more = full marks on profit
CANCELLED = ("lead_skip", "dropped", "expired", "lead_stale", "declined", "gone", "rejected", "cancelled")
# 12-25 eve (Dot review of 6fd494a0): availability counts only as TYPED evidence his matching gave for this request
# (MATCH_SYS "avail"), or a provider's own confirmation on the deal, and only while it is fresh. Free text never unlocks.
AVAIL = {"confirmed_for_request": 0.85, "open_now": 0.6, "not_available": 0.05}
AVAIL_FRESH_S = 48 * 3600          # his matching's reading of their availability, this old at most
CONFIRM_FRESH_S = 7 * 86400        # a provider's own confirmation on the deal
FX_FRESH_S = 14 * 86400            # a cached exchange rate this old at most (kino_treasury's cache, never a network call)


def _u(x):
    return str(x or "").strip().rstrip("/")


def community(url, who=""):
    """-> (community key or "", platform key or "") from the address's STRUCTURE (host and path), never its words"""
    u = _u(url)
    if u.startswith("fb:"):                       # kino_fb entries: the group's own name is what identifies it
        return ("facebook-group-name:" + " ".join(str(who or "").lower().split())) if who else "", "facebook"
    if u.startswith("at://"):
        return "", "bluesky"
    if u.startswith("supplier:"):
        u = "https://" + u.split(":", 1)[1]
    try:
        pu = urlparse(u if "://" in u else "https://" + u)
    except Exception:
        return "", ""
    host = (pu.hostname or "").lower()
    if host.startswith("www.") or host.startswith("m."):
        host = host.split(".", 1)[1]
    parts = [x for x in pu.path.split("/") if x]
    if host.endswith("facebook.com"):
        if len(parts) >= 2 and parts[0] == "groups":
            return "facebook-group:" + parts[1], "facebook"
        return "", "facebook"
    if host.endswith("reddit.com") and len(parts) >= 2 and parts[0] == "r":
        return "reddit:" + parts[1].lower(), "reddit"
    if len(parts) >= 1 and parts[0].startswith("@"):     # mastodon-style accounts: the instance is the open network
        return "", "mastodon"
    return "", host


def sides(p, sup_reg=None):
    """-> (set of community keys, set of platform keys, own_network) where this profile can be seen / was found"""
    p = p or {}
    comm, plat = set(), set()
    c, pl = community(p.get("url"), p.get("who"))
    if p.get("src") != "registry":
        if c:
            comm.add(c)
        if pl:
            plat.add(pl)
        # 12-25 20:18 (ChatGPT: all 22 scored matches came out "independent"): a kino_fb post is stored as fb:<entry id>
        # and keyed by the group's NAME, while providers carry the group's numeric id from the address they were found
        # at - the two keys never met. The post's own address (post_url) names the group by id: use it too.
        for extra in (p.get("post_url"), p.get("source_url")):
            c3, pl3 = community(extra)
            if c3:
                comm.add(c3)
            if pl3:
                plat.add(pl3)
        w = str(p.get("where") or "")
        if w in ("bluesky", "mastodon", "facebook"):
            plat.add(w)
        return comm, plat, False
    # Kino's own network: a provider he verified or who agreed to receive his requests. Where he FOUND them still counts:
    # if he found them in the customer's own group, the customer can see them there too.
    key = _u(p.get("url")).split(":", 1)[-1]
    rec = (sup_reg or {}).get(key) or {}
    for l in rec.get("leads") or []:
        c2, pl2 = community(l)
        if c2:
            comm.add(c2)
        if pl2:                          # where he found them is also an open network the customer can search
            plat.add(pl2)
    return comm, plat, bool(p.get("verified") or p.get("consented"))


def _lead(p, leads):
    if not leads or not p:
        return {}
    u = _u(p.get("url"))
    return leads.get(u) or leads.get(u + "/") or {}


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def _fx_cached(cur):
    """-> units of cur per 1 EUR from kino_treasury's stored rates (fresh only), None if not stored. Never a network call."""
    cur = str(cur or "").upper()
    if cur == "EUR":
        return 1.0
    try:
        import kino_treasury as KT
        e = (KT._j().get("fx") or {}).get(cur) or {}
        if e.get("r") and time.time() - float(e.get("t") or 0) < FX_FRESH_S:
            return float(e["r"])
    except Exception:
        pass
    return None


def _fee_eur(dem, fx=None):
    """his fee for this route in EUR, from the structured route price ('3.99 EUR', '5 USD'): -> (eur or None, why).
    The currency is the one written; another currency is converted at a stored rate, or it is 'no data' - never read as EUR."""
    pr = str(((dem or {}).get("route") or {}).get("price") or "")
    m = re.match(r"\s*(\d+(?:[.,]\d+)?)\s*([A-Za-z]{3})?\s*$", pr)   # a number field + ISO code, not meaning
    if not m:
        return None, "no fee set for this route"
    amt, cur = float(m.group(1).replace(",", ".")), (m.group(2) or "").upper()
    if not cur:
        return None, "fee %s has no currency" % amt
    r = (fx or _fx_cached)(cur)
    if not r:
        return None, "fee %s %s: no stored rate to EUR" % (amt, cur)
    return amt / r, "own fee %s %s" % (amt, cur)


def _sides_meet(dem, sup, sup_reg):
    dc, _, _ = sides(dem, sup_reg)
    sc, _, _ = sides(sup, sup_reg)
    return bool(dc & sc)


def avail_of(m, deals=None, now=None):
    """-> (state, value or None, why). state: confirmed (provider said yes on the deal) | confirmed_for_request | open_now |
    not_available | stale | unknown. Only typed fields: his matching's 'avail' verdict and the deal's provider_confirmed step."""
    now = now or time.time()
    m = m or {}
    dl = (deals or {}).get(m.get("deal") or "") or {}
    conf = (dl.get("steps") or {}).get("provider_confirmed") or {}
    ct = float(conf.get("t") or conf.get("at") or 0) if isinstance(conf, dict) else 0.0
    if conf and ct and now - ct < CONFIRM_FRESH_S:
        return "confirmed", 0.95, "the provider confirmed it on the deal %.0f h ago" % ((now - ct) / 3600)
    if conf and ct:
        return "stale", None, "the provider's confirmation is %.0f days old - ask again" % ((now - ct) / 86400)
    st = str((m.get("evidence") or {}).get("avail") or "")
    if st not in AVAIL:
        return "unknown", None, "nothing typed shows they can take it"
    if st == "not_available":
        return st, AVAIL[st], "his matching read them as not available"
    age = now - float(m.get("avail_t") or m.get("found") or 0)
    if age > AVAIL_FRESH_S:
        return "stale", None, "%s read %.0f h ago - not fresh" % (st, age / 3600)
    return st, AVAIL[st], "%s (read %.0f h ago)" % (st, age / 3600)


def score(m, dem, sup, matches=None, leads=None, sup_reg=None, now=None, fee_blocked=None, pay_state=None, profiles=None,
          deals=None, fx=None):
    """-> {"score", "parts": {name: {"v", "ev", "prior"}}, "discovery": kind, "concrete": [what he adds],
           "park": reason or "", "nodata": [parts with nothing on disk]}"""
    now = now or time.time()
    dem, sup, m = dem or {}, sup or {}, m or {}
    dr, sr = dem.get("read") or {}, sup.get("read") or {}
    ev = m.get("evidence") or {}
    lead = _lead(dem, leads)
    P = {}

    def put(k, v, why, prior=False):
        P[k] = {"v": round(max(0.0, min(1.0, float(v))), 3), "ev": str(why)[:160], "prior": bool(prior)}

    # discovery
    dc, dp, _ = sides(dem, sup_reg)
    sc, sp, own = sides(sup, sup_reg)
    if dc & sc:
        kind, why = "same_community", "both in %s" % sorted(dc & sc)[0]
    elif own:
        kind, why = "own_network", "provider from his own network (verified or agreed to receive requests), found %s" % (
            ("in " + sorted(sc)[0]) if sc else ("on " + sorted(sp)[0]) if sp else "outside any group")
    elif dc and sc:
        kind, why = "cross_community", "different communities (%s / %s)" % (sorted(dc)[0], sorted(sc)[0])
    elif dp & sp:
        kind, why = "same_platform", "both on %s" % sorted(dp & sp)[0]
    elif (dc or dp) and (sc or sp):
        kind, why = "independent", "different sources (%s / %s)" % (sorted(dc or dp)[0], sorted(sc or sp)[0])
    else:
        kind, why = "", "no source recorded for one side"
    if kind:
        put("discovery", DISCOVERY[kind], why)
    else:
        put("discovery", PRIOR["discovery"], "no data -> prior: " + why, True)

    # time saved: the request waited, nobody answered
    rep = lead.get("replies")
    hours = (now - _num(dem.get("posted") or dem.get("found") or now)) / 3600.0
    if isinstance(rep, (int, float)):
        if rep == 0 and hours >= 1:
            put("time_saved", 0.85, "no answer after %.0f h" % hours)
        elif rep == 0:
            put("time_saved", 0.6, "no answer yet (%.1f h old)" % hours)
        else:
            put("time_saved", 0.35, "%d answer(s) under the post already" % rep)
    else:
        put("time_saved", PRIOR["time_saved"], "no data -> prior: reply count not recorded", True)

    # price
    budget, price = _num(dr.get("amount")), _num(sr.get("amount"))
    dcur, scur = str(dr.get("currency") or "").upper(), str(sr.get("currency") or "").upper()
    dun, sun = str(dr.get("amount_unit") or ""), str(sr.get("amount_unit") or "")
    if budget and price and dcur and dcur == scur and dun and dun == sun and dun != "other":
        put("price", 0.9 if price <= budget else 0.2, "provider %s vs budget %s %s %s" % (price, budget, dcur, dun))
    else:
        put("price", PRIOR["price"], "no data -> prior: not comparable (%s)" % (
            "a price missing" if not (budget and price) else "currency %s/%s" % (dcur or "?", scur or "?")
            if not (dcur and dcur == scur) else "unit %s/%s" % (dun or "?", sun or "?")), True)

    # urgency
    ur = str(dr.get("urgency") or "")
    if ur in URGENCY:
        put("urgency", URGENCY[ur], "his reading: %s" % ur)
    else:
        put("urgency", PRIOR["urgency"], "no data -> prior: urgency unknown", True)

    # availability
    ast_, av_v, av_why = avail_of(m, deals, now)
    research = []
    if av_v is not None:
        put("availability", av_v, av_why)
    else:
        put("availability", PRIOR["availability"], "no data -> prior: " + av_why, True)
        research.append("verify the provider's availability for this exact request (%s)" % av_why)

    # alternatives: other providers he holds for this request
    # 12-25 eve (Dot): only USABLE alternatives count - an open match, not blocked, from a source independent of the
    # customer's own community, with a provider whose eligibility is on record and whose availability is not ruled out
    alts, seen_alt = set(), 0
    for o in (matches or {}).values():
        if o.get("demand") != m.get("demand") or o.get("supply") == m.get("supply"):
            continue
        seen_alt += 1
        if o.get("cancelled") or o.get("skip_final") or o.get("fit") not in ("strong", "good"):
            continue
        if o.get("skip") and not str(o.get("skip")).startswith("added value"):
            continue                                       # not eligible / waiting for a check: not usable yet
        ap = (profiles or {}).get(o.get("supply")) if profiles is not None else None
        if not ap or ap.get("privacy") != "ok" or ap.get("state") not in (None, "open"):
            continue
        if not (ap.get("verified") or ap.get("consented")):
            continue                                       # eligibility not verified at their own pages / no written yes
        if _sides_meet(dem, ap, sup_reg):
            continue                                       # from the customer's own community: nothing they cannot see
        a_st, _, _ = avail_of(o, deals, now)
        if a_st in ("not_available", "stale"):
            continue
        alts.add(o.get("supply"))
    if matches is not None and profiles is not None:
        put("alternatives", min(1.0, 0.3 + 0.35 * len(alts)), "%d usable other provider(s) of %d" % (len(alts), seen_alt))
    else:
        put("alternatives", PRIOR["alternatives"], "no data -> prior: providers not given to check", True)

    # reliability
    r, bits = 0.25, []
    if sup.get("verified"):
        r += 0.3
        bits.append("verified at their own pages")
    if sup.get("consented"):
        r += 0.3
        bits.append("written yes to receive requests")
    if str(ev.get("experience") or "").strip():
        r += 0.15
        bits.append("experience shown")
    if bits:
        put("reliability", r, ", ".join(bits))
    else:
        put("reliability", PRIOR["reliability"], "no data -> prior: nothing verified yet", True)

    # resolution: still open?
    sck = lead.get("source_check") or {}
    st = str(lead.get("state") or "")
    if dem.get("state") not in (None, "open") or st in CANCELLED:
        put("resolution", 0.1, "request closed (%s)" % (dem.get("state") or st))
    elif sck.get("still_open") is True:
        put("resolution", 0.9, "checked still open by %s" % (sck.get("by") or "a teammate"))
    elif sck.get("still_open") is False:
        put("resolution", 0.15, "checked: no longer open")
    else:
        put("resolution", PRIOR["resolution"], "no data -> prior: open in his records, not re-checked", True)

    # pay
    if pay_state is None:
        try:
            import kino_payelig as KP
            pay_state = KP.eligible(dr.get("country") or "")[0]
        except Exception:
            pay_state = None
    if pay_state is False:                 # 12-25 eve (Dot): a stated budget never overrides a blocked payer
        put("pay", 0.05, "this country cannot pay on his rail")
    elif budget:
        put("pay", 0.9, "budget stated: %s %s" % (budget, dr.get("currency") or ""))
    elif pay_state is True:
        put("pay", 0.65, "country passes the payment rail's country check (not proof the card works)")
    else:
        put("pay", PRIOR["pay"], "no data -> prior: payer country unknown", True)

    # profit
    fee, fwhy = _fee_eur(dem, fx)
    if fee_blocked:
        put("profit", 0.0, "no fee may be asked: " + str(fee_blocked)[:100])
    elif pay_state is False:
        put("profit", 0.0, "no fee can be paid from this country on his rail")
    elif fee is not None:
        put("profit", (fee - COST_EUR) / FEE_FULL_EUR, "%s = %.2f EUR, cost ~%.2f EUR" % (fwhy, fee, COST_EUR))
    else:
        put("profit", PRIOR["profit"], "no data -> prior: " + fwhy, True)

    s = sum(WEIGHTS[k] * P[k]["v"] for k in WEIGHTS)
    concrete = []
    if ast_ in ("confirmed", "confirmed_for_request"):
        concrete.append("availability %s" % ("confirmed by the provider" if ast_ == "confirmed" else "shown for this request"))
    if alts:
        concrete.append("%d alternative provider(s)" % len(alts))
    if ur in ("now", "soon") and P["resolution"]["v"] >= 0.85 and P["time_saved"]["v"] >= 0.6:
        concrete.append("urgent, verified still open, nobody answered")
    if not P["price"]["prior"] and P["price"]["v"] >= 0.9:
        concrete.append("price within budget")
    if P["price"]["prior"]:
        research.append("compare prices in the same currency and unit")
    park = ""
    if kind == "same_community" and not concrete:
        park = NO_VALUE
    elif s < VALUE_MIN:
        park = "nothing worth offering yet (added value %.2f): %s" % (s, ", ".join(
            k for k in sorted(P, key=lambda k: P[k]["v"])[:3]))
    return {"score": round(s, 3), "parts": P, "discovery": kind or "unknown", "concrete": concrete, "park": park,
            "nodata": [k for k in WEIGHTS if P[k]["prior"]], "research": research[:3], "discovery_why": why[:160],
            "sources": {"demand": sorted(dc | dp)[:3], "supply": sorted(sc | sp)[:3]}}


def line(v):
    """one log line: score, discovery and every part (prior parts marked *)"""
    return "%.2f %s | %s%s" % (v["score"], v["discovery"], " ".join(
        "%s=%.2f%s" % (k[:5], v["parts"][k]["v"], "*" if v["parts"][k]["prior"] else "") for k in WEIGHTS),
        (" | adds: " + "; ".join(v["concrete"])) if v["concrete"] else "") + ((" | PARK: " + v["park"]) if v["park"] else "")


def note(v):
    """what he tells himself before writing: sell what he adds, not what they can already see"""
    if v["discovery"] == "same_community":
        head = ("ADDED VALUE: this customer and this provider are in the same group - they can already see each other. "
                "Write only about what you add: %s. A bare introduction is not worth their time." % "; ".join(v["concrete"]))
    else:
        head = "ADDED VALUE (%.2f, %s): %s." % (v["score"], v["discovery"].replace("_", " "),
                                                "; ".join(v["concrete"]) or "a provider from outside their own reach")
    return head
