"""kino_match.py (2026-12-22, owner: "Implement and activate the complete Kino Commercial Matchmaking Engine ... Kino must not
wait for customers to come to him ... connect supply and demand, and generate revenue ... start with hairdressing as a
real-world use case, but do not build a hairdresser-specific system").

Both sides of every market, in one register, matched both ways, every round:

  registers  PROFILES - demand (someone looking for a service / product) and supply (someone offering one), from:
               his demand radar (kino_demand leads: his own hunt + Muse's and Dot's radar), his verified supplier registry
               (kino_suppliers). Each is READ ONCE by his model into the same shape, in any language and any trade:
               service, sector, city / region / country, remote or not, budget or price, urgency, reliability signals,
               whether the post invites contact. Nothing here matches words: the model reads meaning; the code only compares
               structured fields it wrote (country codes, remote flags) to keep the candidate lists small.
  matching   each new or changed profile is put in front of the other side (same country, or remote-capable) and his model
               picks the real matches - buyer first: fit, location, budget, availability, reliability, urgency - and how he
               would earn (fee he proposes, to whom), adapted to the local economy and the transaction's value.
  action     a match becomes ONE opportunity on his agenda (kino_income, the same door as every lead), addressed to the side
               he can reach through a permitted channel, with the other side attached. He writes; every send rule applies.
               The deal itself lives in his deal book (kino_brokerage: provider_confirmed, terms_agreed, disclosed, settled).
  missing    a promising profile with nobody on the other side -> a research request to Muse (social / groups) or Dot (web)
               to find the missing side (deduplicated by what/where for 48 h, a few a day); their finds come back through
               the radars and are matched like any other.
  tracking   every match: found -> offered (agenda) -> pursued (he wrote) -> deal opened -> settled (money confirmed).
  learning   outcomes by sector / approach / channel feed the next matching (what led to replies and money, what did not).

Hard rules (unchanged, held elsewhere too): the existing send / authorisation / privacy / platform gates; no guessed
addresses; no private-data harvesting; a provider confirms before anything is promised to a buyer; fees transparent and
agreed in writing beforehand; when a provider pays him, the buyer is told. Kino is the decision maker and the only voice;
Muse and Dot research. Owner 2026-12-22: Kino is authorised to negotiate customer service fees, provider referral fees and
success-based commissions (transparent, agreed beforehand)."""
import hashlib
import collections
import json
import os
import re
import sys
import threading
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_match.json")
LOG = os.path.join(HERE, "kino_match.log")
DEMAND_KEEP_S = 7 * 86400        # a request older than this is not matched any more (it has moved on)
SUPPLY_KEEP_S = 21 * 86400       # an offer stays relevant longer
READ_PER_ROUND = 45              # profiles read per round (batched: READ_BATCH per model call)
READ_BATCH = 15
AGED_S = 12 * 3600               # 12-22 (owner pt 2): an offer waiting this long to be read goes before fresher ones
MATCH_PER_ROUND = 12             # profiles put in front of the other side per round (one model call each)
SUPPLY_SLOTS = 5                 # of those, kept for providers (owner pt 2: providers never neglected indefinitely)
REMATCH_S = 24 * 3600            # an open profile is matched again after a day when the other side grew
# 2026-12-22 (owner pt 1: "remove unnecessary commercial bottlenecks ... managed according to opportunity quality, workload,
# costs and platform restrictions. Do not remove anti-spam safeguards"): no flat daily number any more -
OFFER_BASE = 10                  # any match may use this many agenda places a day (cancelled-before-contact ones give theirs back)
OFFER_MAX = 25                   # strong matches on a hot / warm request may go up to this
WAIT_MAX = 8                     # workload: while this many match items wait on his agenda untouched, no new one is added
ASK_BASE = 12                    # research requests a day; up to ASK_MAX for hot requests / verified providers
ASK_MAX = 40                        # 12-24 eve owner: "Yes everything goes higher" (was 20: 22 used in 24 h, 2 buyer asks waited)
ASK_OPEN_PER_MATE = 4            # unanswered requests one teammate may hold at once (anti-spam towards teammates)
ASK_TRIES = 2                    # owner pt 3: a profile may be researched again when circumstances changed (at most twice)
ASK_DEDUP_S = 48 * 3600
DOOR_RECHECK_S = 3600            # owner pt 3: a match with no permitted door is checked again (new contact evidence) hourly
WARM_RECHECK_S = 900             # 12-26 (first-contact speed): a hot/warm request past its 6-h fast lane but still in its
                                 # first-word window (EARLY_MAX_AGE_S) is looked at every 15 min, not hourly - the same gates
# the per-channel anti-spam limits stay where they are (kino_friends first words per day, mail guards, one item per person)
CALLS_LOG = os.path.join(HERE, "kino_match_calls.log")   # robot_warm class "match": its own reserved slice of the hour
CANCELLED = ("lead_skip", "dropped", "expired", "lead_stale", "declined", "gone", "rejected", "cancelled")
CALLS_PER_DAY = 1500             # model calls a day for this engine (reading + matching)
POOL_MAX = 40                    # other-side profiles shown to one matching call
OWN_ACCOUNTS = ("bluesky", "mastodon")
HOLD_FLAG = os.path.join(HERE, "kino_match_hold.flag")   # present = new agenda items wait (the app runs an older agenda)
FRESH_RANK = {"hot": 0, "warm": 1, "warm_ext": 2, "": 3}
# 12-23 night (owner pt 4: "freshness is a priority, not an arbitrary expiry date"): a request seen still open at its source
# lately ("open", kino_demand.alive) is researched too - after the fresh ones (FRESH_RANK), never instead of them
RESEARCH_FRESH = ("hot", "warm", "warm_ext", "open")


def _alive(r, now):
    """kino_demand.alive when the running copy has it (an older request demonstrably still open stays workable)"""
    import kino_demand as KD
    return bool(getattr(KD, "alive", None) and KD.alive(r, now))

# ---------------------------------------------------------------- 12-23 (owner: "a fast commercial execution machine")
# Measured 12-22: the stream found paid requests in 1-5 min, then matchmaking reached them 5-12 h later - behind a backlog of
# older profiles, and frozen whenever the day share was tight ("NEW PROFILES WAIT"). Now a HOT request (fresh, under
# HOT_KEEP_S old in his book, or found under a provider's mandate) has its own lane: fast_round, woken every FAST_TICK_S, runs
# only the hot ones - route, read, match, offer, provider search, research - at once and beside the background round (which
# leaves them alone). The day share's "keep for what is moving" part is theirs; the spend ceilings stay hard.
HOT_KEEP_S = 6 * 3600
HOT_RECHECK_S = 240              # owner pt 7 (10 min); 12-25 21:18 HOT checkpoint: 4 min, under the 5-min target
FAST_TICK_S = 10
FAST_POLL_S = 2                  # 12-23 b (owner pt 2): the fast lanes look every 2 s (file times only) and run at once on news
NEXT_BACKOFF = (30, 600)         # 12-23 b (owner pt 1): a step that did not move is tried again after 30 s, doubling, 10 min max
HOT_CALLS_KEEP = 150             # 12-23 b (owner pt 6): the day's last model calls of this engine are only for hot requests
HOT_SHARE_KEEP = 0.1             # 12-23 b (owner pt 6): the last tenth of the dollar share - only the fast lanes may use it
try:                                                        # 12-23 eve: the router is reloaded with these rules (a
    import kino_route as _KR                                 # long-lived lane kept an older copy: "best() got an
    __import__("importlib").reload(_KR)                      # unexpected keyword argument 'can'")
except Exception:
    pass
_SCOPE = globals().get("_SCOPE") or threading.local()     # kept across reloads: a running lane never loses its scope
_FAST_EV = globals().get("_FAST_EV") or threading.Event()  # 12-23 b: set by whatever brings a new request (same process)
_FAST_ST = globals().get("_FAST_ST") or {"src": None, "due": 0.0, "rsrc": None, "rdue": 0.0}


def wake_fast():
    """12-23 b (owner pt 2): a new request arrived - the fast lanes run now, not at their next tick"""
    _FAST_EV.set()


def is_hot(p, now=None):
    now = now or time.time()
    if (p or {}).get("side") != "demand" or p.get("closed") or p.get("state") not in ("unread", "open"):
        return False
    if p.get("privacy") == "refuse":
        return False
    if p.get("mandate"):
        return True
    return (p.get("fresh") or "") in ("hot", "warm", "warm_ext") and now - float(p.get("first") or 0) < HOT_KEEP_S


EARLY_FRESH = ("hot", "warm", "warm_ext")
EARLY_MAX_AGE_S = 3 * 86400       # 12-23 b: a hot/warm request still gets its first word after it left the fast lane


def _warm_window(p, now):
    """12-26: an open hot/warm request inside its first-word window (EARLY_MAX_AGE_S), fast lane or not"""
    if (p or {}).get("side") != "demand" or p.get("closed") or p.get("state") not in ("unread", "open"):
        return False
    return (p.get("fresh") or "") in EARLY_FRESH and now - float(p.get("first") or 0) < EARLY_MAX_AGE_S


def recheck_s(p, now):
    """12-26 (first-contact speed, diagnosis of 14 contactable requests: the wait was 'no permitted door yet', looked at
    again only hourly once the 6-h fast lane ended): how long a skipped (not final) match waits before the offer round looks
    at it again. Only the waiting changes - every gate still decides on each look."""
    if is_hot(p, now):
        return HOT_RECHECK_S
    return WARM_RECHECK_S if _warm_window(p, now) else DOOR_RECHECK_S


def early_ok(p, now=None):
    """12-23 b (live check after 8afc8cb9: six outside requests showed "first contact" as their next step while
    early_round only took requests under HOT_KEEP_S - a promised step that never ran). ONE rule for both: a hot/warm
    request gets its first conversation before the provider search ends, in the fast lane while hot, in the background
    after, up to EARLY_MAX_AGE_S. Less urgent ones wait for a provider (shown as such, never silent)."""
    now = now or time.time()
    if is_hot(p, now):
        return not p.get("mandate")
    return ((p or {}).get("side") == "demand" and p.get("state") == "open" and not p.get("closed")
            and not p.get("mandate") and p.get("privacy") != "refuse" and (p.get("fresh") or "") in EARLY_FRESH
            and now - float(p.get("first") or 0) < EARLY_MAX_AGE_S)


def _scoped(pid):
    """the lane a round runs in: fast = only its hot profiles; background = what existed at its start, minus the hot ones"""
    sc = getattr(_SCOPE, "v", None)
    if not sc:
        return True
    if sc[0] in ("fast", "live"):
        return pid in sc[1]
    return pid in sc[2] and pid not in sc[1]

FEE_RULE = ("Owner 2026-12-22: you may negotiate a customer service fee, a provider referral fee or a success-based "
            "commission. Adapt it to the local economy, the market and the value of the transaction. Every fee is "
            "transparent and agreed in writing BEFORE any work or introduction; when a provider pays you, the buyer is told. "
            "A provider confirms availability and price before you promise anything to a buyer. Open the deal in your book "
            "(action deal: mode matchmaking or local, method coordination_fee or referral_commission) and record each step. "
            "In a public reply, never name, tag or link the other person before they agree to be introduced. "
            "Owner 2026-12-22 evening: a first PUBLIC comment under a customer's post only says that you can help with what "
            "they asked for and that they may contact you if they are interested - no price, no fee, no commission, no link, "
            "no name or tag of anyone, no promise of a result, date or provider. Fees and details come once they write to "
            "you. Before you promise a customer anything, the provider has confirmed in writing that they do this exact work, "
            "are available, and their price. "
            "Owner 2026-12-22 night - SELL RESULTS, NOT SEARCHES. Indicative starting prices you adapt (market, purchasing "
            "power, competition, complexity, currency, your floor): the first conversation is free; a simple verified "
            "introduction ~3.99 EUR; complete search + comparison + negotiation + booking help ~9.99 EUR; a pack of three "
            "simple introductions ~9.99 EUR; provider-funded: free for the customer, a fee agreed in writing with the "
            "provider. Charge for what they can see (a confirmed provider, a discount negotiated, a booking made) and, where "
            "practical, only once that result is verified. Record the agreed fee and when it is due (deal step fee_agreed: "
            "on_result, upfront, pack_credit or provider_pays), a price you negotiated (negotiated) and the result "
            "(result_verified) - a payment link only for exactly the agreed fee.")


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), line))
    except Exception:
        pass


def _st():
    import kino_state as KS
    return KS


def _fix(d):
    d = d if isinstance(d, dict) else {}
    for k in ("profiles", "matches", "asks", "calls", "outbox"):
        if not isinstance(d.get(k), dict):
            d[k] = {}
    return d


def load(path=None):
    if path is None:
        return _fix(_st().read(STORE, default=dict) or {})
    try:
        return _fix(json.load(open(path, encoding="utf-8")))
    except Exception:
        return _fix({})


def _mut(fn, path=None):
    """the live store through kino_state (one lock for every process); a test path is a plain file"""
    if path is None:
        out = []
        _st().update(STORE, lambda d: out.append(fn(_fix(d))), default=dict)
        return out[0] if out else None
    d = load(path)
    r = fn(d)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)
    return r


def pid(url):
    return hashlib.sha1(str(url).encode("utf-8")).hexdigest()[:12]


def _day(now):
    return time.strftime("%Y-%m-%d", time.gmtime(now))


# --------------------------------------------------------------------------------------------- registers: intake
def side_of(r):
    """demand / supply / None from his own verdicts on the record (bookkeeping, no meaning read here)"""
    import kino_demand as KD
    if r.get("seller") or r.get("klass") == "provider" or r.get("buyer") == "seller" or r.get("intent") == "sell":
        return "supply"
    if r.get("klass") == "noncommercial":
        return None
    if KD.opportunity(r) in ("direct", "customer_seeking_supplier", "intermediary"):
        return "demand"
    if r.get("asks") is True and str(r.get("intent") or "") == "hire":
        return "demand"
    return None


_FB_HOUSE = "k" + __import__("hashlib").sha1(b"kino_fb:kinoverse").hexdigest()[:6]   # kino_fb._cid(HOUSE): Kino's own searches


def _fb_items(now, fb=None):
    """2026-12-22 night (owner pt 1): what Muse found on Facebook enters the same matching as every other request. -> [profile].
    Only public facts Muse logged; his reading decides what each one is (a group note is read as not commercial)."""
    if fb is None:
        try:
            import kino_fb as KF
            fb = KF.load()
        except Exception:
            return []
    first = {}
    for o in fb.get("orders") or []:
        e = str(o.get("entry") or "")
        try:
            t = time.mktime(time.strptime(str(o.get("at") or "")[:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone
        except Exception:
            continue
        first[e] = min(first.get(e, t), t)
    shut = {str(o.get("entry")) for o in fb.get("orders") or [] if o.get("action") in ("close_won", "close_lost")}
    import hashlib
    yes = {"k" + hashlib.sha1(("kino_fb:" + str(u)).encode()).hexdigest()[:6] for u, c in (fb.get("clients") or {}).items()
           if (c or {}).get("consent") == "yes"}             # the member codes the Bridge sees (kino_fb._cid)
    out = []
    for eid, th in (fb.get("threads") or {}).items():
        txt = " ".join(" ".join(str(th.get(k) or "") for k in ("lead", "post")).split())
        if not txt or eid in shut:
            continue
        t = float(th.get("t") or first.get(eid) or now)
        if now - t > DEMAND_KEEP_S:
            continue
        age = now - t
        out.append({"id": pid("fb:" + eid), "src": "fb", "url": "fb:" + eid, "side": "demand", "where": "facebook",
                    "who": str(th.get("where") or "")[:120], "text": txt[:900], "posted": t, "found": t,
                    "fresh": "hot" if age < 2 * 86400 else "warm" if age < 7 * 86400 else "", "lang": "",
                    "fp": pid(txt), "post_url": th.get("post_url") or ""})
        cid = (eid.split("-") + ["", ""])[1]
        if cid and cid != _FB_HOUSE:
            # 12-23 (owner): Muse searched this for a MEMBER who wants customers - their mandate, handled with them in
            # kino_fb (their own yes per prospect); never Kino's own sale, never another provider's.
            # 12-23 later (owner: "many other hairdressers exist out there, we should be matching to those in need of
            # service; we will dispatch to her when she approves"): the mandate exists only once the member said yes to
            # being looked for. Before that the request is an ordinary one in the pool (other providers may serve it,
            # the member is never named); her yes makes it hers again (unsent pairs with others are then cancelled).
            out[-1]["mandate"] = {"member": cid, "by": "Facebook search for that member"} if cid in yes else None
    return out


def _pub_url(p):
    """the public post behind a profile (a radar lead's url, a Facebook post Muse logged), else empty"""
    return p["url"] if p.get("src") == "lead" else str(p.get("post_url") or "") if p.get("src") == "fb" else ""


# 2026-12-24 (owner concern relayed by ChatGPT; terms checked by Claude): AlloVoisins CGU of 17-04-2026, art. 10.1 (private)
# and 11.1 (professional) "Usage direct et non-concurrence": the service may not be used to search offers or demands for an
# activity that feeds a matchmaking platform or a database matching offers and demands. So no AlloVoisins record (demand or
# provider, or a provider found FOR one) enters the register, is matched, routed or contacted - also not through a contact
# found elsewhere. A request found independently on another source stands on its own evidence. Source identity only.
SOURCE_BLOCKED = {"allovoisins.": "AlloVoisins terms (CGU 17-04-2026 art. 10.1/11.1) forbid sourcing its offers or demands "
                                  "for a matchmaking service - source blocked",
                  # 2026-12-25 (owner: "We remove Leboncoin off our radar going forward"): no new Leboncoin demand,
                  # provider or match - searched, matched or contacted - from now on
                  "leboncoin.": "the owner took Leboncoin off the radar (12-25) - source blocked"}


def source_blocked(p):
    """-> why, if this record comes from a blocked source (its own address, its place, or the leads it was found for)"""
    if not isinstance(p, dict):
        p = {"url": p}
    refs = [p.get("url"), p.get("where"), p.get("lead_id"), p.get("source_url")] + list(p.get("leads") or [])
    refs += [(p.get("mandate") or {}).get("url")]
    for r in refs:
        r = str(r or "").lower()
        for k, why in SOURCE_BLOCKED.items():
            if k in r or (k.rstrip(".") == r.strip()):
                return why
    return ""


def registry_blocked(s):
    """a registry provider record -> why, when it is listed on a blocked source, or was found ONLY for blocked-source
    requests (one independent request of its own keeps it). 12-24 (ChatGPT review): one rule for intake, the register's
    closing pass and the send-time check - its profile ("supplier:<id>") carries no provenance of its own."""
    s = s or {}
    if source_blocked({"url": s.get("url"), "where": s.get("contact"), "source_url": s.get("source_url")}):
        return source_blocked({"url": s.get("url"), "where": s.get("contact"), "source_url": s.get("source_url")})
    sl = [l for l in (s.get("leads") or []) if l]
    if sl and all(source_blocked(l) for l in sl):
        return source_blocked(sl[0])
    return ""


def intake(now, leads=None, suppliers=None, path=None, fb=None):
    """new demand / supply records -> profiles waiting to be read (never twice; a changed text is read again)"""
    import kino_demand as KD
    leads = KD._j(None).get("leads") if leads is None else leads
    if suppliers is None:
        try:
            import kino_suppliers as KS
            suppliers = KS.load()["suppliers"]
        except Exception:
            suppliers = {}
    new = []
    blocked = 0
    for u, r in (leads or {}).items():
        sd = side_of(r)
        if not sd:
            continue
        if source_blocked(dict(r, url=u)):
            blocked += 1
            continue
        t = float(r.get("posted") or r.get("found") or 0)
        alive = sd == "demand" and _alive(r, now)
        if now - t > (DEMAND_KEEP_S if sd == "demand" else SUPPLY_KEEP_S) and not alive:
            continue
        new.append({"id": pid(u), "src": "lead", "url": u, "side": sd, "where": r.get("where") or "", "who": r.get("who") or "",
                    "text": str(r.get("text") or "")[:900], "posted": r.get("posted"), "found": r.get("found"),
                    "fresh": r.get("fresh") or "", "lang": r.get("lang") or "", "fp": pid(str(r.get("text") or ""))})
        if alive:
            new[-1]["alive_at"] = now                      # seen still open lately: kept past DEMAND_KEEP_S
        if r.get("for_provider") and sd == "demand":       # 12-23 (owner): found FOR a provider - their mandate
            new[-1]["mandate"] = {"provider": pid(str(r["for_provider"])), "url": str(r["for_provider"]),
                                  "by": "teammate research for that provider"}
    import kino_suppliers as _KSu
    for i, s in (suppliers or {}).items():
        if not _KSu.usable(s):                             # 12-24: page-verified, or a provider's own written yes (match-ready)
            continue
        if registry_blocked(s):
            blocked += 1                                   # listed there, or found only FOR a blocked-source request
            continue
        txt = "%s - %s. Coverage: %s. Availability: %s. Price: %s. Quality: %s" % (
            s.get("name"), s.get("services"), s.get("coverage"), s.get("availability"), s.get("price_for_buyer"),
            s.get("quality"))
        if s.get("status") != "verified":
            c = s.get("consent") or {}
            txt = ("%s - %s. Coverage: %s. A PROVIDER WHO AGREED IN WRITING to receive requests (%s, their words: \"%s\"%s). "
                   "Facts from their own words / public profile, not a checked business page. Still unknown (ask with the "
                   "request): %s" % (s.get("name"), s.get("services"), s.get("coverage"), c.get("channel"),
                                     str(c.get("quote") or "")[:160],
                                     "; their conditions: %s" % c["conditions"] if c.get("conditions") else "",
                                     ", ".join(s.get("unknown") or []) or "nothing"))
        new.append({"id": pid("supplier:" + i), "src": "registry", "url": "supplier:" + i, "side": "supply",
                    "where": "registry", "who": s.get("name") or i, "text": txt[:900],
                    "posted": s.get("verified_at") or (s.get("consent") or {}).get("at"),
                    "found": s.get("first"), "fresh": "", "lang": "", "fp": pid(txt), "verified": s.get("status") == "verified",
                    "consented": (s.get("consent") or {}).get("state") == "yes",
                    "contact": s.get("contact"), "contacts": s.get("contacts") or [], "approach": s.get("approach"),
                    "regulated": s.get("regulated"),
                    "supplier_kind": ({"type": "true_supplier", "why": "agreed in writing"} if s.get("status") == "consented"
                                      else s.get("route"))})   # NOT "route": a profile's route is its delivery route
    if not (path and fb is None):                          # a test store never reads the live Facebook book
        new += _fb_items(now, fb)

    def f(d):
        n = 0
        for k, o in d["profiles"].items():                 # already in the register: closed, kept only as a minimal trace
            _w = source_blocked(o)
            if not _w and o.get("src") == "registry" and suppliers is not None:
                _w = registry_blocked((suppliers or {}).get(str(o.get("url") or "").split(":", 1)[-1]))
            if _w and not (o.get("closed") or {}).get("source_blocked"):
                o["closed"] = {"why": _w, "at": now, "source_blocked": True}
                o["text"] = ""
        for x in new:
            o = d["profiles"].get(x["id"])
            if o and o.get("fp") == x["fp"]:
                o.update({k: x[k] for k in ("fresh", "posted", "alive_at") if x.get(k)})
                # a re-verification can grant or withdraw the door; 12-24: what the business is (supplier_kind) and its
                # professional fee rules (regulated) follow the registry too - they were frozen at the first reading
                for k in ("contact", "contacts", "approach", "mandate", "supplier_kind", "regulated"):
                    if k in x:
                        o[k] = _carry_mandate(o, x[k], now) if k == "mandate" else x[k]
                continue
            x.update(state="unread", first=now)
            if "mandate" in x:
                x["mandate"] = _carry_mandate(o or {}, x["mandate"], now)
            if o:                                          # same post, new words (an edit, a teammate's re-verification)
                x["first"] = o.get("first") or now
                if o.get("route_failed"):                  # 12-23 night: a door that failed stays known as failed
                    x["route_failed"] = o["route_failed"]
            d["profiles"][x["id"]] = x
            n += 1
        for k, o in list(d["profiles"].items()):           # old ones leave the register (their matches stay)
            t = float(o.get("posted") or o.get("found") or o.get("first") or 0)
            if o.get("src") in ("lead", "fb") and now - t > (DEMAND_KEEP_S if o.get("side") == "demand" else SUPPLY_KEEP_S) + 86400 \
                    and now - float(o.get("alive_at") or 0) > 2 * 86400:
                d["profiles"].pop(k, None)
        return n
    if blocked:
        _log("INTAKE source-blocked %d record(s) skipped" % blocked)
    return _mut(f, path)


def _carry_mandate(o, mt, now):
    """12-23 dispatcher (owner pt 3: "a short first-offer window ... not indefinite exclusivity"): a mandate keeps the time
    it began (its window runs from there, kino_dispatch); one that already ended is never revived by the same source"""
    if not mt:
        return mt
    import kino_dispatch as KDp
    old, gone = o.get("mandate") or {}, o.get("mandate_lapsed") or {}
    if gone and KDp.mandate_key(gone) == KDp.mandate_key(mt):
        return None
    return dict(mt, since=old.get("since") if old and KDp.mandate_key(old) == KDp.mandate_key(mt) and old.get("since") else now)


# 2026-12-23 (owner pt 6: "matchmaking excludes privacy-invasive or unauthorized requests"; a request for a paid white-pages
# lookup - a person's name from a home address - went to a teammate as a provider search). His reading judges the MEANING of
# each request (any language, no word list); a refused one leaves matching for good, and nothing goes out (teammate research,
# provider search, offer) for a profile not checked yet.
PRIVACY_RULE = (
    "(never broker a privacy-invasive or unauthorised request) \"refuse\" when what is asked or offered is to identify, "
    "unmask, locate, trace, watch or profile a specific person (a name from an address or a phone number, who is behind an "
    "account, where someone lives or is), to get into someone else's accounts, devices, messages or records, or anything "
    "that needs an authority the person has not shown (a court order, their own consent, a licence) - whatever the stated "
    "reason; \"ok\" for an ordinary service or product, including help a person asks about THEIR OWN data, accounts or "
    "records")
READ_SYS = (
    "You are Kino, a commercial intermediary who connects people who need a service or product with people who offer it, in "
    "any trade, any country, any language. For each numbered post, read what it really is. Answer JSON only: {\"items\": "
    "[{\"n\": number, \"commercial\": true|false (a genuine request to buy / hire, or a genuine offer of a service or product "
    "that someone could pay for - not spam, not a joke, not a political or personal post, not an AI-generated filler), "
    "\"side\": \"demand\"|\"supply\"|\"none\", \"service\": \"what is needed / offered, short, in English\", \"sector\": \"the "
    "trade, one or two English words\", \"city\": \"\" , \"region\": \"\", \"country\": \"ISO 3166 two-letter code or empty\", "
    "\"remote\": \"yes\"|\"no\"|\"unknown\" (can it be done at a distance), \"lat\": number or null, \"lon\": number or null "
    "(the stated city's or area's centre, only when a city or area is stated), \"radius_km\": number or 0 (how far a provider "
    "says they travel, or the area a request covers; 0 = not stated), \"amount\": number or 0 (budget or price stated), "
    "\"amount_unit\": \"job\"|\"hour\"|\"day\"|\"item\"|\"month\"|\"other\"|\"\" (what that amount is for; empty "
    "when no amount), \"currency\": \"ISO code or empty\", \"urgency\": \"now\"|\"soon\"|\"flexible\"|\"unknown\", \"reliability\": \"what in the "
    "post shows they are real and good (reviews, portfolio, years, business page) or empty\", \"contact_ok\": true|false "
    "(the post itself invites people to get in touch - asks for offers, says DM / write / book), \"privacy\": \"ok\"|\"refuse\" "
    + PRIVACY_RULE + ", \"privacy_why\": \"one line\", \"why\": \"one line\"}]}. "
    "Location only from what the post or its author's page says - never guessed; the language a post is written in "
    "is never its country (English is not US, French is not FR, Spanish is not ES). Empty when unknown.")


def _ask(system, user, model="sonnet"):
    """his model, booked to the demand dollar lane (kino_match:*), counted in the hour as class "match" (its own slice)"""
    import robot_warm as W
    sc = getattr(_SCOPE, "v", None)
    if sc and sc[0] == "live":
        return _ask_live(system, user, model)
    W._TL.hot = bool(sc and sc[0] == "fast")      # 12-23 b (owner pt 6): a hot request's call uses the hot slice of the hour
    try:
        raw = W.ask_text(system, user, model=model, timeout=120, log=CALLS_LOG, warm=False) or ""
    finally:
        W._TL.hot = False
    i = raw.find("{")
    try:
        return json.JSONDecoder().raw_decode(raw[i:])[0] if i >= 0 else None
    except Exception:
        return None


def _ask_live(system, user, model="sonnet"):
    """12-23 dispatcher (owner pt 7: "do not allow the remaining budget threshold to freeze genuine commercial opportunities
    already in progress. Reserve sufficient capacity for dispatch, provider recruitment, negotiations and conversions"):
    a call for a request already in progress is booked like answering leads (kino_spend_guard.lane_of), never the
    matchmaking share that pauses new reading - the same total ceiling as everything"""
    import robot_warm as W
    raw = W.ask_text(system, user, model=model, timeout=120, log=CALLS_LOG, warm=False) or ""
    i = raw.find("{")
    try:
        return json.JSONDecoder().raw_decode(raw[i:])[0] if i >= 0 else None
    except Exception:
        return None


LIVE_MAX = 10                      # requests in progress handled per round when the background share is tight


def committed_ids(d, now):
    """the requests already in commercial progress (owner pt 7): real, checked, sent outside, and already worked on - a
    teammate's research asked, his own provider search, a first contact, an offer, or the dispatcher recruiting for it"""
    try:
        import kino_dispatch as KDp
        rec = KDp.recruiting()
    except Exception:
        rec = set()
    out = []
    for k, p in d["profiles"].items():
        if p.get("side") != "demand" or p.get("state") != "open" or p.get("closed") or p.get("privacy") != "ok" \
                or not outside_ok(p) or p.get("mandate"):
            continue
        if now - float(p.get("posted") or p.get("found") or p.get("first") or 0) > EARLY_MAX_AGE_S * 3:
            continue
        busy = p.get("asked") or p.get("hunt") or p.get("early") or k in rec or any(
            m.get("demand") == k and m.get("offered") and not m.get("cancelled") for m in d["matches"].values())
        if busy:
            out.append((FRESH_RANK.get(p.get("fresh") or "", 3), -float(p.get("posted") or p.get("found") or 0), k))
    return {k for _, _, k in sorted(out)[:LIVE_MAX]}


def same_keys(u):
    """12-23 b: one request under its two names - the match store's "fb:<entry>-post-<id>" and the Facebook link a search
    lead carries (.../permalink/<id>/, /posts/<id>) -> a set of keys that compare equal across both"""
    u = str(u or "")
    out = {u} if u else set()
    m = re.search(r"(?:-post-|/permalink/|/posts/|story_fbid=)(\d{6,})", u)
    if m and ("facebook.com" in u or u.startswith("fb:")):
        out.add("fbpost:" + m.group(1))
    return out


def _found_for(d, ids, path=None, suppliers=None):
    """registry providers (verified) whose search leads are requests in progress, not yet read or checked"""
    if suppliers is None:
        if path is not None:
            return set()                                   # a test store passes its own registry
        try:
            suppliers = __import__("kino_suppliers").load()["suppliers"]
        except Exception:
            return set()
    P = d["profiles"]
    urls = set().union(*(same_keys(P[k].get("url")) for k in ids if k in P)) if ids else set()
    out = set()
    for i, s in suppliers.items():
        if __import__("kino_suppliers").usable(s) and urls & set().union(*map(same_keys, s.get("leads") or [""])):
            q = P.get(pid("supplier:" + i))
            if q and (q.get("state") == "unread" or q.get("privacy") is None):
                out.add(q["id"])
    return out


def warm_unmatched(d, now):
    """12-26 (first-contact speed, diagnosis of 14 contactable requests: found -> matched was the longest stage, p50 19 h -
    warm requests that left the 6-h fast lane were never matched while the day share was tight, "NEW PROFILES WAIT" for
    hours): open, checked hot/warm requests inside their first-word window with no matching yet -> ids, freshest first,
    at most LIVE_MAX. Every gate after matching (eligibility, door, value, review, consent, one touch) is unchanged."""
    out = []
    for k, p in d["profiles"].items():
        if p.get("matched_at") or p.get("privacy") != "ok" or p.get("mandate") or not outside_ok(p) \
                or not _warm_window(p, now):
            continue
        out.append((FRESH_RANK.get(p.get("fresh") or "", 3), -float(p.get("posted") or p.get("found") or 0), k))
    return {k for _, _, k in sorted(out)[:LIVE_MAX]}


def _live_round(now, ask, path, R, warm=False):
    """with the share tight: the requests in progress still get their provider matching and search (booked _ask_live);
    warm=True (share tight, not the fast lanes' last tenth): warm requests in their first-word window are matched too"""
    d = load(path)
    ids = committed_ids(d, now)
    if warm:
        wu = warm_unmatched(d, now) - set(ids)
        if wu:
            _log("WARM MATCH: %d warm request(s) in their first-word window matched despite the tight share" % len(wu))
        ids = set(ids) | wu
    # 12-24 (owner+GPT: "consenting providers automatically considered against existing demands"): a provider who said yes
    # in writing waited "unread" for hours behind the share pause - providers who agreed are read + matched here, always
    reg = consented_ids(d, path)
    if not ids and not reg:
        return
    sup = _found_for(d, ids, path) | reg
    prev = getattr(_SCOPE, "v", None)
    _SCOPE.v = ("live", ids | sup)
    try:
        if sup:
            # 12-23 b (pt 8 review): providers his search found FOR a request in progress were left unread while the share
            # was tight - the urgent hair requests had 4 checked salons and 0 matches. They are read in this lane now.
            R["live_read"] = read_round(now, ask, path)
            R["live_privacy"] = privacy_round(now, ask, path)
        mr = match_round(now, ask, path)
        R["live_matched"] = sum(1 for _, r in mr if r["matches"])
        R["live_hunted"] = len(hunt_round(now, path, ask))
    finally:
        _SCOPE.v = prev


def consented_ids(d, path=None):
    """registry providers who agreed in writing (kino_suppliers.usable) not yet read or matched -> their profile ids"""
    try:
        import kino_suppliers as KS
        sup = KS.load(None if path is None else path + ".suppliers")["suppliers"] if path is None or \
            os.path.exists(path + ".suppliers") else {}
    except Exception:
        return set()
    out = set()
    for k, p in d["profiles"].items():
        if p.get("side") != "supply" or p.get("src") != "registry" or p.get("closed") or p.get("matched_at") \
                or p.get("state") not in ("unread", "open"):
            continue
        s = sup.get(str(p.get("url") or "").split(":", 1)[-1]) or {}
        try:
            if KS.usable(s):
                out.add(k)
        except Exception:
            pass
    return out


def _dispatch(now, path, R):
    """12-23 dispatcher: who has each request now, who is next (kino_dispatch) - before any offer goes on his agenda"""
    try:
        import kino_dispatch as KDp
        r = __import__("importlib").reload(KDp).round_(now, mpath=path, path=None if path is None else path + ".dispatch")
        R["dispatch"] = {k: v for k, v in r.items() if v}
    except Exception as e:
        _log("DISPATCH failed: %s" % str(e)[:200])


def _refused(t0):
    """2026-12-22 (watch): the hourly background quota refused his calls and each refusal still counted as a call - 100 of the
    day's 160 gone with nothing read. A refusal is not a call: it is given back and the round stops until the next one."""
    try:
        sk = getattr(__import__("robot_warm")._TL, "last_skip", None)
        return bool(sk and sk[0] >= t0 - 0.5)
    except Exception:
        return False


def _calls_left(d, now):
    """12-23 b (owner pt 6: capacity genuinely available, not reserved on paper): the background lane stops HOT_CALLS_KEEP
    calls before the day's end; those last calls are only for the fast lanes (hot requests)"""
    sc = getattr(_SCOPE, "v", None)
    keep = 0 if (sc and sc[0] in ("fast", "live")) else HOT_CALLS_KEEP
    return CALLS_PER_DAY - keep - int((d.get("calls") or {}).get(_day(now)) or 0)


def _spend(n, now, path):
    def f(d):
        d["calls"] = {k: v for k, v in d["calls"].items() if k >= _day(now - 7 * 86400)}
        d["calls"][_day(now)] = int(d["calls"].get(_day(now)) or 0) + n
    _mut(f, path)


def read_round(now, ask=None, path=None):
    """unread profiles -> his reading (hot / warm first, then the newest)"""
    d = load(path)
    todo = sorted([p for p in d["profiles"].values() if p.get("state") == "unread" and _scoped(p["id"])],
                  key=lambda p: (p.get("side") != "demand", p.get("src") != "registry",
                                 now - float(p.get("first") or now) < AGED_S,          # 12-22: nobody waits forever
                                 FRESH_RANK.get(p.get("fresh") or "", 3),
                                 -float(p.get("posted") or p.get("found") or 0)))   # requests first: they are rarer
    todo = todo[:READ_PER_ROUND]
    done = 0
    for i in range(0, len(todo), READ_BATCH):
        if _calls_left(load(path), now) <= 0:
            break
        part = todo[i:i + READ_BATCH]
        user = "\n\n".join("%d. [%s, %s, %s] %s" % (n, p.get("where"), p.get("lang") or "?", p.get("side"),
                                                       " ".join(str(p.get("text") or "").split())[:700])
                           for n, p in enumerate(part, 1))
        _spend(1, now, path)
        t0 = time.time()
        try:
            res = (ask or (lambda s_, u_: _ask(s_, u_, model="haiku")))(READ_SYS, user)   # 12-22 night: routine reading = cheap model
        except Exception as e:
            _log("READ failed: %s" % str(e)[:150])
            res = None
        if not res and ask is None and _refused(t0):
            _spend(-1, now, path)
            _log("READ waits: the hourly quota said no; next round")
            break
        items = {int(x.get("n") or 0): x for x in ((res or {}).get("items") or []) if isinstance(x, dict)}
        if not items:
            continue

        def f(dd, part=part, items=items):
            for n, p in enumerate(part, 1):
                x = items.get(n)
                o = dd["profiles"].get(p["id"])
                if not x or not o:
                    continue
                sd = x.get("side") if x.get("side") in ("demand", "supply") else "none"
                o["read"] = {k: x.get(k) for k in ("service", "sector", "city", "region", "remote", "amount", "amount_unit",
                                                   "currency", "urgency", "reliability", "contact_ok", "why")}
                o["read"]["country"] = str(x.get("country") or "").upper()[:2]
                for _k in ("lat", "lon", "radius_km"):         # 12-25 b: the local radius (kino_geo.km)
                    try:
                        if x.get(_k) is not None and str(x.get(_k)).strip() != "":
                            o["read"][_k] = float(x[_k])
                    except (TypeError, ValueError):
                        pass
                o["read_at"] = now
                if x.get("privacy") in ("ok", "refuse"):
                    o["privacy"], o["privacy_why"], o["privacy_at"] = x["privacy"], str(x.get("privacy_why") or "")[:200], now
                if not x.get("commercial") or sd == "none":
                    o["state"] = "not_commercial"
                elif o.get("privacy") == "refuse":
                    o["state"] = "refused_privacy"         # 12-23 (owner pt 6): never matched, searched or offered
                    _log("PRIVACY refused %s: %s" % (o["id"], o.get("privacy_why")))
                else:
                    o["side"] = sd                         # his reading of the words wins over the radar's guess
                    o["state"] = "open"
        _mut(f, path)
        done += len(items)
    return done


PRIV_SYS = (
    "You are Kino, a commercial intermediary. For each numbered request or offer below, decide one thing: may you broker it? "
    "privacy " + PRIVACY_RULE + ". Answer JSON only: {\"items\": [{\"n\": number, \"privacy\": \"ok\"|\"refuse\", "
    "\"privacy_why\": \"one line\"}]}")
PRIV_PER_ROUND = 3                 # model calls a round for the profiles read before the check existed


def privacy_round(now, ask=None, path=None, post=None, pending_only=False):
    """open profiles not checked yet -> his privacy judgement (moving ones first). Refused -> out of matching, and a
    research request already sent for it is withdrawn. -> number judged.
    pending_only (12-23 owner pt 5: the protected share is for business already moving): only people in a live match or a
    research request are checked; the background pass over everyone else waits until the share has room again."""
    if path and ask is None:
        return 0                           # a test store never calls the real model
    d = load(path)
    busy = {x for m in d["matches"].values() if not m.get("cancelled") for x in (m.get("demand"), m.get("supply"))}
    todo = sorted([p for p in d["profiles"].values() if p.get("state") == "open" and p.get("privacy") not in ("ok", "refuse")
                   and (not pending_only or p["id"] in busy or p.get("asked")) and _scoped(p["id"])],
                  key=lambda p: (not p.get("asked"), p["id"] not in busy, not p.get("matched_at"), p.get("side") != "demand",
                                 -float(p.get("posted") or p.get("found") or 0)))[:PRIV_PER_ROUND * READ_BATCH * 2]
    done = 0
    for i in range(0, len(todo), READ_BATCH * 2):
        if _calls_left(load(path), now) <= 0:
            break
        part = todo[i:i + READ_BATCH * 2]
        user = "\n\n".join("%d. [%s] %s | %s" % (n, p.get("side"), (p.get("read") or {}).get("service") or "",
                                                    " ".join(str(p.get("text") or "").split())[:500]) for n, p in enumerate(part, 1))
        _spend(1, now, path)
        t0 = time.time()
        try:
            res = (ask or (lambda s_, u_: _ask(s_, u_, model="haiku")))(PRIV_SYS, user)
        except Exception as e:
            _log("PRIVACY check failed: %s" % str(e)[:150])
            res = None
        if not res and ask is None and _refused(t0):
            _spend(-1, now, path)
            break
        items = {int(x.get("n") or 0): x for x in ((res or {}).get("items") or []) if isinstance(x, dict)}
        refused = []

        def f(dd, part=part, items=items):
            for n, p in enumerate(part, 1):
                x, o = items.get(n), dd["profiles"].get(p["id"])
                if not x or not o or x.get("privacy") not in ("ok", "refuse"):
                    continue
                o["privacy"], o["privacy_why"], o["privacy_at"] = x["privacy"], str(x.get("privacy_why") or "")[:200], now
                if x["privacy"] == "refuse" and o.get("state") == "open":
                    o["state"] = "refused_privacy"
                    refused.append(dict(o))
        _mut(f, path)
        done += len(items)
        for o in refused:
            _log("PRIVACY refused %s: %s" % (o["id"], o.get("privacy_why")))
            a = o.get("asked") or {}
            if a.get("msg") and a.get("to"):
                try:
                    (post or _withdraw)(a["to"], a["msg"], o, now)
                except Exception as e:
                    _log("PRIVACY withdraw %s failed: %s" % (a.get("msg"), str(e)[:120]))
    return done


# ---------------------------------------------------------------- 12-23 (owner: "Kino is searching for external providers for
# jobs he can perform himself" - the British catering site update, 100 GBP, his own direct job since 12-19, went to Dot as a
# provider search and came back "margin too thin"). WHO DELIVERS is decided BEFORE any provider search, match or introduction,
# in this order: himself -> himself with Muse / Dot -> outside, and then how he earns (an introduction, a referral commission,
# managed delivery). His own earlier judgement of the same request (kino_income: genuine, his kind of work, he can do it) is a
# fact and needs no new call; otherwise his model judges the meaning (any language, no word list). Whether he can REACH the
# person is a separate question: no permitted door is never a reason to send the job outside.
ROUTES = ("self", "team", "external", "none")
MODELS = ("own_work", "matchmaking", "referral", "managed", "mandate", "none")
ROUTE_BATCH = 6
ROUTE_TIGHT_AGE_S = 24 * 3600     # 12-23 b: with the share tight, requests younger than this are still routed (1 batch)
ROUTE_PER_ROUND = 4              # model calls a round
OWN_PER_ROUND = 6                # requests turned into his own work per round
OWN_RECHECK_S = 2 * 3600         # his own job waiting for a permitted door is looked at again (a door may have appeared)
ROUTE_SYS = (
    "You are Kino. You run a small digital studio and sell your OWN services first; matchmaking (connecting a customer with "
    "an outside provider) is an additional business, never your first answer. For each numbered customer request decide WHO "
    "DELIVERS, in this order: (1) \"self\": you can complete the whole job yourself - remotely, with your real capabilities "
    "below, reliably, at a price this customer can pay that still leaves you a profit; (2) \"team\": you can, with Muse or Dot "
    "doing a part their capabilities show (say which part); (3) \"external\": only when you and the team cannot deliver it "
    "well (hands or presence on the spot, a licence, a skill or an access none of you has), when an outside provider would "
    "clearly give THIS customer a better result (say what), or when your workload is full and a partner provider already "
    "found for it can serve them well - finding customers for providers who need them is your second business, as valuable "
    "as your own sales; (4) \"none\": nobody should take it (not a real job, not "
    "something to sell). Contact is NOT part of this decision: whether and how you can reach the customer is decided "
    "separately, and having no way to contact them is never a reason to choose external. Judge by the customer's value, "
    "your capacity and a profit you can sustain. What a customer normally provides "
    "(their content, editor access to their own site, their prices, their files) is ordinary work, not a blocker. Then how "
    "you earn: self or team = \"own_work\"; for external choose \"matchmaking\" (a simple introduction, a small fee the "
    "customer agrees), \"referral\" (the provider pays a commission agreed in writing) or \"managed\" (you sell the job, a "
    "provider delivers, you stay responsible and keep an agreed margin - only when the job's value carries it).\n"
    "REQUIREMENTS vs PREFERENCES: tell apart what the customer REQUIRES of whoever does the job (only a human, a native "
    "speaker, a licence or certification, a country or city, personal past work) from what they only PREFER ('ideally an "
    "individual', 'we like freelancers', 'AI tools welcome'). A preference does not exclude you: an AI-assisted studio may "
    "offer it honestly and let the customer choose. A mandatory requirement you cannot meet yourself is respected - it is "
    "then work for a provider who does meet it (external), never a reason to drop the customer. You never misrepresent "
    "what you are: you never claim to be a human freelancer, a native speaker, a certification or past work you do not "
    "have. Having no provider today is not a reason for \"none\": it is a provider to recruit.\n\n")
ROUTE_ANSWER = (
    "\n\nAnswer JSON only: {\"items\": [{\"n\": number, \"route\": \"self\"|\"team\"|\"external\"|\"none\", \"model\": "
    "\"own_work\"|\"matchmaking\"|\"referral\"|\"managed\"|\"none\", \"service\": \"the [key] of your service you would sell, or "
    "empty\", \"team_part\": \"what Muse or Dot would do, or empty\", \"price\": \"a fair price for this customer with its "
    "currency, or empty\", \"better_outside\": \"for external: what an outside provider gives this customer that you cannot, "
    "else empty\", \"requires\": \"the mandatory requirements, short, or empty\", \"prefers\": \"the preferences only, or "
    "empty\", \"why\": \"one line\"}]}")
_RK = {"t": 0.0, "s": ""}


def _route_know():
    """his services + real capabilities + the team's documents (re-read at most every 10 min)"""
    if time.time() - _RK["t"] > 600 or not _RK["s"]:
        try:
            import kino_catalogue as C
            s = "YOUR SERVICES (what you sell and deliver now, reference prices you adapt):\n" + "\n".join(
                "- %s [%s] %s" % (x["en"], x["key"], C._price(x)) for x in C.live()) + "\n" + C.capability_short()
        except Exception:
            s = "YOUR SERVICES: (catalogue unreadable - judge from what a small remote digital studio delivers)"
        try:
            import kino_delegate as DL
            import kino_coordination as KCo
            t = DL.team_line(DL.capabilities(KCo._bridge()), skills=False)
        except Exception:
            t = "(team documents unreadable)"
        _RK.update(t=time.time(), s=s + "\n\nYOUR TEAM:\n" + t)
    return _RK["s"]


def _income_opps():
    try:
        import kino_income as KI
        return json.load(open(KI.STORE, encoding="utf-8"))["opps"]
    except Exception:
        return {}


def _own_judgement(o):
    """kino_income's verdict on this same request -> 'can' (he can deliver it, profitably or not yet priced), 'loss' (he
    can but it does not pay), 'blocked' (his own setup needs his owner), 'not' (not his work) or '' (no verdict)"""
    if not o or str(((o.get("extra") or {}).get("klass")) or "").startswith(("match_", "own_")):
        return ""
    lj = o.get("lj") or {}
    if not (lj.get("genuine") is True and str(lj.get("fit")) == "contract" and lj.get("can_do") is True
            and str(lj.get("ai_ok") or "unknown").lower() != "no"):
        return "not" if lj else ""
    if str(lj.get("owner_needed") or "").strip():
        return "blocked"
    ce = o.get("cash_ev")
    if isinstance(ce, dict) and ce.get("ev_usd") is not None and float(ce.get("ev_usd") or 0) <= 0:
        return "loss"
    return "can"                       # no door yet is NOT a verdict on delivery (owner 12-23)


def _route_facts(p, opps):
    o = (opps or {}).get(_opp_id(p.get("url")))
    if _own_judgement(o) == "can":
        ex, lj = o.get("extra") or {}, o.get("lj") or {}
        return {"route": "self", "model": "own_work", "service": ex.get("service") or lj.get("kind") or "",
                "team_part": "", "price": "", "better_outside": "",
                "why": "his own judgement of this request: he can deliver it himself - %s" % str(lj.get("why") or "")[:150],
                "by": "fact"}
    return None


def _prior(p, opps, partners=0):
    """what he already judged about this same request, for the model"""
    o = (opps or {}).get(_opp_id(p.get("url")))
    pt = (" [partner providers already found for it: %d]" % partners) if partners else ""
    if not o:
        return pt
    w = o.get("was") or {}
    if str(((o.get("extra") or {}).get("klass")) or "").startswith("match_"):
        return pt + ((" [earlier: as his own job it stopped at '%s' (%s); it was then queued as an introduction]"
                      % (w.get("status") or "?", str(w.get("why") or "")[:120])) if w else "")
    lj = o.get("lj") or {}
    return pt + (" [your earlier judgement of this request: can do %s, owner needed '%s', %s]" % (
        lj.get("can_do"), str(lj.get("owner_needed") or "")[:100], str(lj.get("why") or "")[:120]) if lj else "")


def outside_ok(p):
    """a request may go to outside providers (matching, provider search, research, an introduction) only when his route
    decision says the job is for an outside provider. Providers' own profiles are not concerned."""
    if (p or {}).get("side") != "demand":
        return True
    return ((p or {}).get("route") or {}).get("route") == "external"


def route_round(now, ask=None, path=None, opps=None, know=None, pending_only=False):
    """open requests without a route decision (or whose words changed) -> self / team / external / none. -> {profile: route}"""
    d = load(path)
    if opps is None:
        opps = {} if path else _income_opps()
    busy = {x for m in d["matches"].values() if not m.get("cancelled") for x in (m.get("demand"),)}
    todo = sorted([p for p in d["profiles"].values() if p.get("side") == "demand" and p.get("state") == "open"
                   and p.get("privacy") == "ok" and not p.get("closed") and _scoped(p["id"])
                   and ((p.get("route") or {}).get("fp") != p.get("fp")
                        or bool(p.get("mandate")) != ((p.get("route") or {}).get("by") == "mandate"))],
                  key=lambda p: (p["id"] not in busy and not p.get("asked"), FRESH_RANK.get(p.get("fresh") or "", 3),
                                 -float(p.get("posted") or p.get("found") or 0)))
    got, rest = {}, []
    for p in todo:
        if p.get("mandate"):                           # 12-23 (owner): a provider's or member's mandate is theirs
            mt = p["mandate"]
            got[p["id"]] = {"route": "external", "model": "mandate", "service": "", "team_part": "", "price": "",
                            "better_outside": "", "by": "mandate",
                            "why": "found for %s under their mandate (%s) - never his own sale, never another provider's"
                                   % ("a member" if mt.get("member") else "a provider", mt.get("by") or "")}
            continue
        f_ = _route_facts(p, opps)
        if f_:
            got[p["id"]] = f_
        else:
            rest.append(p)
    if pending_only:                                   # the day share is tight: people already in play first
        # 12-23 b (live check after 8afc8cb9: 8 real requests waited 11 h unrouted, several aged out of the hot lane):
        # deciding who delivers is the first step to ANY contact - one batch of recent requests a round still goes
        # (one small call; the dollar ceiling and the background model pause are unchanged)
        _fresh = [p for p in rest if p["id"] not in busy and not p.get("asked")
                  and now - float(p.get("first") or 0) < ROUTE_TIGHT_AGE_S][:ROUTE_BATCH]
        rest = [p for p in rest if p["id"] in busy or p.get("asked")] + _fresh
    if rest and not (path and ask is None):            # a test store never calls the real model
        know = know if know is not None else _route_know()
        own_open = sum(1 for o in (opps or {}).values() if o.get("status") in ("lead_act", "applied", "answered", "won")
                       and not str(((o.get("extra") or {}).get("klass")) or "").startswith("match_"))
        know += "\n\nYOUR CURRENT WORKLOAD: %d open jobs of your own (offers out or work running)." % own_open
        pf = {}
        for m in d["matches"].values():
            if not m.get("cancelled") and m.get("fit") in ("good", "strong"):
                pf.setdefault(m.get("demand"), set()).add(m.get("supply"))
        for i in range(0, min(len(rest), ROUTE_BATCH * ROUTE_PER_ROUND), ROUTE_BATCH):
            if _calls_left(load(path), now) <= 0:
                break
            part = rest[i:i + ROUTE_BATCH]
            user = "\n\n".join("%d. %s%s" % (n, _line(p), _prior(p, opps, len(pf.get(p["id"]) or ())))
                                 for n, p in enumerate(part, 1))
            _spend(1, now, path)
            t0 = time.time()
            try:
                res = (ask or _ask)(ROUTE_SYS + know + ROUTE_ANSWER, user)
            except Exception as e:
                _log("ROUTE failed: %s" % str(e)[:150])
                res = None
            if not res and ask is None and _refused(t0):
                _spend(-1, now, path)
                _log("ROUTE waits: the hourly quota said no; next round")
                break
            items = {int(x.get("n") or 0): x for x in ((res or {}).get("items") or []) if isinstance(x, dict)}
            for n, p in enumerate(part, 1):
                x = items.get(n)
                if not x or x.get("route") not in ROUTES:
                    continue
                md = x.get("model") if x.get("model") in MODELS else ("own_work" if x["route"] in ("self", "team") else "none")
                if x["route"] in ("self", "team"):
                    md = "own_work"
                elif x["route"] == "external" and md in ("own_work", "none"):
                    md = "matchmaking"
                got[p["id"]] = {"route": x["route"], "model": md, "service": str(x.get("service") or "").strip("[] ")[:40],
                                "team_part": str(x.get("team_part") or "")[:200], "price": str(x.get("price") or "")[:60],
                                "better_outside": str(x.get("better_outside") or "")[:200],
                                "requires": str(x.get("requires") or "")[:200], "prefers": str(x.get("prefers") or "")[:200],
                                "why": str(x.get("why") or "")[:240], "by": "judgement"}
    if not got:
        return {}

    def f(dd):
        for k, r in got.items():
            o = dd["profiles"].get(k)
            if o:
                o["route"] = dict(r, t=now, fp=o.get("fp"))
    _mut(f, path)
    for k, r in got.items():
        _log("ROUTE %s -> %s / %s (%s): %s" % (k, r["route"], r["model"], r["by"], r["why"][:140]))
    return got


OWN_NOTE = ("OWN WORK - you deliver this yourself (owner 12-23: sell your own services first; an outside provider only when "
            "you and your team cannot deliver it well). Your decision: %s%s%s If their budget or details are not known yet, a "
            "simple honest first conversation: what they need, by when, what they can spend - then your quote for what you "
            "really deliver. No introduction to anyone else.")


def own_round(now, path=None, leads=None, opps=None, to_income=None, post=None, cancel=None):
    """requests HE delivers (route self / team) leave matchmaking: unsent matches for them are cancelled (kept, marked own),
    an unsent introduction already queued for that person becomes his own offer, a request with no item yet becomes one when
    it is still open and a permitted door exists (the same eligibility and door as any first contact) - else it waits for a
    door and is NOT outsourced. A provider search a teammate still holds for it is withdrawn. -> profile ids handled"""
    d = load(path)
    P = d["profiles"]
    mine = [p for p in P.values() if p.get("side") == "demand" and p.get("state") == "open" and _scoped(p["id"])
            and (p.get("route") or {}).get("route") in ("self", "team", "none")
            and ((p.get("route") or {}).get("handled_fp") != p.get("fp")
                 or (str((p.get("route") or {}).get("state") or "").startswith("his own job - waiting")
                     and now - float((p.get("route") or {}).get("state_t") or 0) >= (
                         HOT_RECHECK_S if is_hot(p, now) else OWN_RECHECK_S)))]
    if not mine:
        return []
    if opps is None:
        opps = {} if path else _income_opps()
    if leads is None:
        if path:
            leads = {}                         # a test store never reads the live lead book
        else:
            import kino_demand as KD
            leads = KD._j(None).get("leads") or {}
    out, mupd, pupd, conv, stop, wd, said = [], {}, {}, [], [], [], set()
    for p in mine[:OWN_PER_ROUND * 3]:
        r = p["route"]
        own = r["route"] in ("self", "team")
        why = ("Kino delivers this himself (%s): %s" % (r["route"], r.get("why") or "")) if own else \
            "nobody should take this request: %s" % (r.get("why") or "")
        sent, commented = False, ""
        for m in d["matches"].values():
            if m.get("demand") != p["id"]:
                continue
            if m.get("sent") or m.get("pursued"):
                # the CUSTOMER is in a conversation only when they replied or a letter went to them; a provider written
                # about the job, or a public comment they never answered, does not stop his own offer
                ast = str(((opps or {}).get(m.get("agenda") or "") or {}).get("status") or "")
                if m.get("to") == "customer" and (m.get("replied") or ast not in ("", "lead_act", "lead_hold_match", "lead_skip")):
                    sent = True
                elif m.get("to") == "customer":
                    commented = commented or "yes"
                if not m.get("own_after"):
                    mupd[m["id"]] = {"own_after": {"t": now, "why": why[:200]}}
                continue
            if not m.get("cancelled"):
                mupd[m["id"]] = {"cancelled": {"t": now, "why": why[:200], "own": own}}
        oid = _opp_id(p["url"])
        o = (opps or {}).get(oid)
        st = str((o or {}).get("status") or "")
        is_match = bool(o) and str(((o.get("extra") or {}).get("klass")) or "").startswith("match_")
        state = ""
        if is_match and st in ("lead_act", "lead_hold_match") and not sent:
            stop.append((oid, why))            # the introduction never goes, whatever happens next
            state = "queued introduction cancelled"
        if own and not sent and (not o or is_match) and p.get("src") == "lead" and len(conv) < OWN_PER_ROUND:
            conv.append(p)
            state = "own offer"
        elif own and o and not is_match:
            state = "already his own job (%s)" % st
        if commented:
            said.add(p["id"])
        a = p.get("asked") or {}
        if own and a.get("msg") and a.get("to") and not a.get("withdrawn") and not any(
                x.get("msg") == a["msg"] and x.get("answered") for x in d["asks"].values()):
            wd.append(p)
        if own and not state and sent:
            state = "his own job - the customer is already in a conversation with him (no second offer)"
        elif own and not state and (not o or is_match) and p.get("src") == "lead":
            continue                           # his own offer did not fit in this round: next round
        pupd[p["id"]] = state or ("his own job" if own else "nobody takes it")
        out.append(p["id"])
    made, own_ctx = {}, []
    for p in conv:
        ok, w = eligible(p, leads, now)
        if ok is None and len(own_ctx) < CTX_PER_ROUND:
            own_ctx.append(p)                  # 12-23 b (live: two of his own jobs waited on a check nobody asked for)
        dr = door(p, leads) if ok is True else None
        if ok is not True or not dr:
            pupd[p["id"]] = "his own job - waiting for %s (not outsourced)" % ("a permitted door" if ok is True else
                                                                             "an open, eligible request: %s" % (w or "not checked"))
            oid = _opp_id(p["url"])
            if str((((opps or {}).get(oid) or {}).get("extra") or {}).get("klass") or "").startswith("match_"):
                stop.append((oid, "Kino delivers this himself; no permitted door for his own offer yet"))
            continue
        ch, contact, dnote = dr
        r, tr = p["route"], p.get("read") or {}
        note = OWN_NOTE % (r.get("why") or "", (" Team part: %s." % r["team_part"]) if r.get("team_part") else "",
                           (" Price idea: %s." % r["price"]) if r.get("price") else "")
        if p["id"] in said:
            note += (" You already left them a public comment offering to introduce someone, and they have not answered. "
                     "Write at most once more, honestly: you can do this job yourself. If they do not answer, leave it.")
        q = {"src": "own", "where": p.get("where") or "", "text": p.get("text") or "", "who": p.get("who") or "",
             "posted": p.get("posted"), "fresh": p.get("fresh") or "", "lang": p.get("lang") or "",
             "country": tr.get("country") or "", "currency": tr.get("currency") or "", "url": p["url"],
             "title": "Own work: %s (%s)" % (tr.get("service") or "?", _place(p)), "channel": ch, "contact": contact}
        svc = r.get("service") or ""
        try:
            import kino_catalogue as C
            if not C.get(svc):
                svc = "custom"
        except Exception:
            svc = svc or "custom"
        v = {"level": "pay", "buyer": "person", "service": svc, "budget_stated": float(tr.get("amount") or 0),
             "budget_currency": tr.get("currency") or "", "intent": "hire", "can_pay": "unknown", "owner_needed": "",
             "minutes": None, "why": note + (" " + dnote if dnote else ""), "_klass": "own_" + r["route"],
             "_replace_match": True}
        try:
            if to_income:
                oid, st, ev = to_income(q, v, now)
            else:
                import kino_demand as KD
                oid, st, ev = KD._to_income(q, v, now)
        except Exception as e:
            _log("OWN %s failed: %s" % (p["id"], str(e)[:150]))
            continue
        if to_income is None:
            kl = str(((_income_opps().get(oid) or {}).get("extra") or {}).get("klass") or "")
            if not kl.startswith("own_"):              # the running app's lead store does not take it yet (before restart)
                pupd[p["id"]] = "his own job - waiting for the app update to put his own offer on the agenda"
                continue
        made[p["id"]] = (oid, st)
        pupd[p["id"]] = "own offer on his agenda (%s)" % st
        _log("OWN %s -> his own offer %s via %s (%s)" % (p["id"], (tr.get("service") or "")[:60], ch, st))
    if stop:
        if cancel:
            cancel(stop)
        elif not path:
            import kino_income as KI

            def g(dd):
                for oid, why in stop:
                    oo = dd["opps"].get(oid)
                    if oo and oo.get("status") in ("lead_act", "lead_hold_match") and \
                            str(((oo.get("extra") or {}).get("klass")) or "").startswith("match_"):
                        oo["status"] = "lead_skip"
                        oo.setdefault("extra", {})["skip_why"] = "matchmaking %s: %s" % (
                            time.strftime("%m-%d %H:%M", time.gmtime(now)), why[:200])
            KI._mut(g)
    if own_ctx and not path:                   # the same context check every lead gets; the verdict is read next round
        try:
            check_requests(own_ctx, leads, now, None, None, save=True)
        except Exception as e:
            _log("OWN context check failed: %s" % str(e)[:150])
    gone = []
    for p in wd:
        a = p["asked"]
        try:
            (post or _withdraw_own)(a["to"], a["msg"], p, now)
            gone.append(p["id"])
        except Exception as e:
            _log("OWN withdraw %s failed: %s" % (a.get("msg"), str(e)[:120]))

    def f(dd):
        for k, x in mupd.items():
            if k in dd["matches"]:
                dd["matches"][k].update(x)
        for k in gone:
            o = dd["profiles"].get(k)
            if o and o.get("asked"):
                o["asked"]["withdrawn"] = now
        for k, s in pupd.items():
            o = dd["profiles"].get(k)
            if o and o.get("route"):
                o["route"].update(state=s, state_t=now, handled_fp=o.get("fp"))
    _mut(f, path)
    for k, x in mupd.items():
        if x.get("cancelled"):
            _log("CANCEL %s: %s" % (k, x["cancelled"]["why"][:160]))
    return out


def _withdraw_own(to, msg_id, p, now):
    """tell the teammate to stop a provider search for a job Kino delivers himself"""
    import kino_coordination as KCo
    _out_go(to, "NO PROVIDER NEEDED - " + str((p.get("read") or {}).get("service") or "")[:70],
            "I withdraw my provider search %s. I can deliver this job myself (%s), so please do not look for "
            "outside providers for it and do not contact anyone about it." % (
                msg_id, str((p.get("route") or {}).get("why") or "")[:200]),
            p.get("id"), now, "withdraw", kind="correction", reply_to=msg_id, priority="normal", expires_h=None)


def _withdraw(to, msg_id, o, now):
    """tell the teammate to drop a research request he sent for a request he now refuses"""
    import kino_coordination as KCo
    _out_go(to, "WITHDRAWN: do not search - " + str((o.get("read") or {}).get("service") or "")[:70],
            "I withdraw my research request %s. On a second read this request asks to identify, locate or look into a "
            "specific person, or needs an authority they have not shown (%s). I do not broker that: please do not "
            "search for it and do not contact anyone about it." % (msg_id, str(o.get("privacy_why") or "")[:160]),
            o.get("id"), now, "withdraw", kind="correction", reply_to=msg_id, priority="high", expires_h=None)


# --------------------------------------------------------------------------------------------- matching
def _place(p):
    r = p.get("read") or {}
    return ", ".join(x for x in (r.get("city"), r.get("region"), r.get("country")) if x) or "place unknown"


def mandate_pair_ok(dem, sup):
    """12-23 (owner pt 1, after e6fc3977): a customer found FOR a provider is that provider's alone - at candidate
    selection, not only at the offer: the mandating provider is the only candidate for them, and no other provider ever
    sees them in a pool. A member's Facebook customers are never pooled at all."""
    mt = (dem or {}).get("mandate") or {}
    if mt.get("member"):
        return False
    if mt.get("provider"):
        return (sup or {}).get("id") == mt["provider"]
    return True


def _compatible(a, b):
    """location only, from the fields his reading wrote: same country, or one side works at a distance"""
    ra, rb = a.get("read") or {}, b.get("read") or {}
    ca, cb = ra.get("country") or "", rb.get("country") or ""
    if ra.get("remote") == "yes" and rb.get("remote") in ("yes", "unknown"):
        return True
    if rb.get("remote") == "yes" and ra.get("remote") in ("yes", "unknown"):
        return True
    if ca and cb and ca != cb:
        return False
    if too_far(ra, rb):                     # 12-25 b: a local job beyond the provider's radius
        return False
    if not ca or not cb:
        # 12-22 night (owner pt 4): an unknown country hid the profile from every match (3 open needs had no pool at all);
        # now his matching judges the place itself - it sees "place unknown" and must show a workable place to keep a match
        return not (ra.get("remote") == "no" and rb.get("remote") == "no")
    return ca == cb


DEFAULT_RADIUS_KM = 40           # 12-25 b (owner/GPT "local radius"): a local service with no stated radius serves ~40 km


def too_far(ra, rb):
    """two readings of a LOCAL job (neither side works at a distance) with known places further apart than the provider's
    stated radius (the larger of the two, else DEFAULT_RADIUS_KM). Unknown coordinates are never 'too far' - his match
    judgement sees the place itself."""
    if ra.get("remote") == "yes" or rb.get("remote") == "yes":
        return False
    try:
        a, b = (float(ra["lat"]), float(ra["lon"])), (float(rb["lat"]), float(rb["lon"]))
    except (KeyError, TypeError, ValueError):
        return False
    import kino_geo as G
    lim = max(float(ra.get("radius_km") or 0), float(rb.get("radius_km") or 0)) or DEFAULT_RADIUS_KM
    return G.km(a[0], a[1], b[0], b[1]) > lim


def rest_note(p, now=None):
    """12-25 b (owner/GPT "holidays"): a local job's place rests today -> one line for his judgement, else \"\" """
    r = (p or {}).get("read") or {}
    c = str(r.get("country") or "").upper()[:2]
    if not c or r.get("remote") == "yes":
        return ""
    try:
        import kino_geo as G
        hok, hwhy = G.holidays_ok()
        if not hok:                                   # 12-25 c: said to his judgement, nothing held back (fail-safe)
            return " | public holidays there not checked (%s)" % hwhy
        h = G.holiday(c, now)
        return (" | public holiday there today (%s): businesses may be closed; next working day %s"
                % (h, G.next_working_day(c, now))) if h else ""
    except Exception:
        return ""


def _line(p):
    r = p.get("read") or {}
    money = ("%s %s" % (r.get("amount"), r.get("currency"))) if r.get("amount") else "no amount"
    return ("[%s] %s | %s | %s | remote %s | %s | urgency %s | %s%s | %s" % (
        p["id"], r.get("service") or "?", r.get("sector") or "?", _place(p), r.get("remote") or "?", money,
        r.get("urgency") or "?", "VERIFIED business. " if p.get("verified") else "", r.get("reliability") or "",
        " ".join(str(p.get("text") or "").split())[:220])) + rest_note(p)


MATCH_SYS = (
    "You are Kino, a commercial intermediary. One %s is in front of you, and a list from the other side of the market. Pick "
    "the real matches only: the same need, a workable place (same area for a local service, or work at a distance), a budget "
    "and a price that can meet, availability, urgency. The same trade is NOT enough: a provider fits only when their own words, "
    "listed services or portfolio show they do THIS exact kind of work, they serve this place (or this work is done at a "
    "distance), and nothing says they are closed, full or away; say for each what shows it, and leave empty what nothing "
    "shows. Rank for the BUYER first: fit, quality and reliability, price for the "
    "buyer - never for what you could earn. Then say how you would make it happen: whom you write to first (the one you can "
    "reach and who gains most from hearing from you), and how you would earn - a fee the customer pays you, a referral fee or "
    "success commission the provider pays you - sized to the local economy and the deal's value; nothing is assumed, it is "
    "proposed openly and agreed in writing before anything. If nobody fits, say what kind of counterpart is missing and where "
    "it could be found. %s Answer JSON only: {\"matches\": [{\"id\": \"...\", \"fit\": \"strong\"|\"good\", \"why\": \"one "
    "line\", \"capability\": \"what shows they do this exact work\", \"place_ok\": \"what shows the place works\", "
    "\"availability\": \"what shows they can take it, or empty\", \"avail\": \"confirmed_for_request\" (their own words show "
    "they can take THIS request: its date, size or scope) | \"open_now\" (open for work now, nothing about this date or scope) | "
    "\"not_available\" (closed, full, away, not for this date) | \"unknown\", \"experience\": \"reviews, years, portfolio, or empty\"}], \"approach\": \"customer\"|\"provider\"|\"both\"|\"none\", \"earn\": \"how and roughly how much, one line\", "
    "\"missing\": \"what counterpart to look for and where, if none fits, else empty\"}")


def _lessons(d):
    """what earlier matches taught him (counts by sector and approach) - one short paragraph, empty when nothing yet"""
    agg = {}
    for m in d["matches"].values():
        k = "%s/%s" % (m.get("sector") or "?", m.get("approach") or "?")
        a = agg.setdefault(k, {"offered": 0, "pursued": 0, "deal": 0, "settled": 0, "lost": 0})
        for s in ("offered", "pursued", "deal", "settled", "lost"):
            if m.get(s):
                a[s] += 1
    rows = sorted(agg.items(), key=lambda kv: -kv[1]["offered"])[:8]
    if not rows or not any(v["offered"] for _, v in rows):
        return ""
    return "What earlier matches gave (sector/approach: offered, pursued, deal, settled, lost): " + "; ".join(
        "%s %d/%d/%d/%d/%d" % (k, v["offered"], v["pursued"], v["deal"], v["settled"], v["lost"]) for k, v in rows) + "."


def _matchable(P):
    """the profiles his matching works on (one definition for match_round and the next-action planner)"""
    return [p for p in P.values() if p.get("state") == "open" and p.get("privacy") == "ok"   # 12-23 (owner pt 6)
            and outside_ok(p)              # 12-23 (owner): only requests his route decision sends outside are matched
            and not (p.get("mandate") or {}).get("member")]   # a member's Facebook customers are handled with that member


def _pool_of(p, other):
    """the other side's profiles p can be paired with"""
    dem_of = (lambda q: (p, q)) if p["side"] == "demand" else (lambda q: (q, p))
    # 12-23 (owner pt 1): mandates filter the pool itself; the mandating provider needs no place check (they chose it)
    return [q for q in other if mandate_pair_ok(*dem_of(q))
            and (_compatible(p, q) or ((dem_of(q)[0].get("mandate") or {}).get("provider") == dem_of(q)[1].get("id")))]


def _pool_grew(p, d, last):
    """12-24 execution audit: a compatible provider read after the last matching (what match_round reruns on). The planner
    used ANY provider read anywhere, so a hair stylist read in Yvelines put a Brazilian translation request on 'match' -
    a step match_round never takes: it aged 10 h as 'background research: match' in the speed report"""
    sup = [q for q in _matchable(d["profiles"]) if q["side"] == "supply" and float(q.get("read_at") or 0) > float(last)]
    return bool(sup and _pool_of(p, sup))


def match_round(now, ask=None, path=None):
    """open profiles not matched yet (or whose other side grew) -> his matching; -> list of (profile id, result)"""
    d = load(path)
    P = d["profiles"]
    bad = [k for k, m in d["matches"].items() if not m.get("offered") and not m.get("cancelled")
           and m["demand"] in P and not mandate_pair_ok(P[m["demand"]], P.get(m["supply"]))]
    if bad:                                    # 12-23 (owner pt 1): a pair made before the mandate was known never stays queued

        def fx(dd, bad=bad):
            for k in bad:
                dd["matches"][k]["cancelled"] = {"t": now, "why": "this customer was found for another provider (their mandate)"}
        _mut(fx, path)
        d = load(path)
        P = d["profiles"]
        _log("MANDATE cancelled %d unsent pair(s) with a provider other than the mandating one" % len(bad))
    # 12-24 (Dot + Kino): a parked request (platform-only buyer, no permitted route) gets no new pairs, and its unsent pairs
    # are put aside - given back, untouched, the moment it reopens (a permitted route appears)
    try:
        import kino_demand as KD
        _L = KD._j(None).get("leads") or {}
    except Exception:
        _L = None
    pk = {k: parked(q, None, _L) for k, q in P.items() if q.get("src") == "lead" and q.get("side") == "demand"} if _L else {}
    pk = {k: w for k, w in pk.items() if w}
    park = [k for k, m in d["matches"].items() if m["demand"] in pk and not m.get("offered") and not m.get("cancelled")]
    back = [k for k, m in d["matches"].items() if (m.get("cancelled") or {}).get("parked") and m["demand"] not in pk]
    if park or back:

        def fp(dd, park=park, back=back):
            for k in park:
                dd["matches"][k]["cancelled"] = {"t": now, "why": pk[dd["matches"][k]["demand"]][:200], "parked": True}
            for k in back:
                dd["matches"][k].pop("cancelled", None)
        _mut(fp, path)
        d = load(path)
        P = d["profiles"]
        _log("PARKED %d unsent pair(s) of platform-only requests; %d given back (reopened)" % (len(park), len(back)))
    opn = [q for q in _matchable(P) if q["id"] not in pk]
    by_side = {"demand": [p for p in opn if p["side"] == "demand"], "supply": [p for p in opn if p["side"] == "supply"]}

    def due(p):
        pool = _pool_of(p, by_side["supply" if p["side"] == "demand" else "demand"])
        last = p.get("matched_at")
        if not last:
            return pool, True
        grew = any(float(q.get("read_at") or 0) > float(last) for q in pool)   # someone new on the other side
        return pool, grew and now - float(last) >= REMATCH_S / 4
    todo = []
    for p in opn:
        if not _scoped(p["id"]):
            continue
        pool, go = due(p)
        if go:
            todo.append((p, pool))
    # hot / warm demand first, then verified suppliers and the newest
    todo.sort(key=lambda x: (FRESH_RANK.get(x[0].get("fresh") or "", 3), x[0]["side"] != "demand",
                             -float(x[0].get("posted") or x[0].get("found") or 0)))
    out = []
    lessons = _lessons(d)
    # 12-22 (owner pt 2): requests first, but SUPPLY_SLOTS of every round are kept for providers (longest waiting first)
    dem_t = [x for x in todo if x[0]["side"] == "demand"]
    # 12-24 (owner+GPT execution audit): 290 of 315 matching calls in 24 h were scraped providers matched against every
    # request - 0 introductions - while the requests' own matching waited 11 h behind the spent share. A request is matched
    # again whenever its pool grows, so a scraped provider is already considered there; only registry providers (verified
    # or consented - someone who agreed to receive requests) are matched from their side
    sup_t = sorted([x for x in todo if x[0]["side"] == "supply" and x[0].get("src") == "registry"],
                   key=lambda x: (bool(x[0].get("matched_at")), float(x[0].get("matched_at") or x[0].get("read_at") or 0)))
    todo = dem_t[:MATCH_PER_ROUND - min(SUPPLY_SLOTS, len(sup_t))]
    todo += sup_t[:MATCH_PER_ROUND - len(todo)]
    for p, pool in todo:
        if not pool:                                       # nobody on the other side: no model call, research instead
            res = {"matches": [], "approach": "none", "earn": "", "missing": "", "_empty": True}
        else:
            if _calls_left(load(path), now) <= 0:
                break
            pool = sorted(pool, key=lambda q: (not q.get("verified"), FRESH_RANK.get(q.get("fresh") or "", 3),
                                               -float(q.get("posted") or q.get("found") or 0)))[:POOL_MAX]
            _spend(1, now, path)
            t0 = time.time()
            try:
                res = (ask or _ask)(MATCH_SYS % ("request from a customer" if p["side"] == "demand" else
                                                 "offer from a provider", lessons),
                                    "THIS %s:\n%s\n\nOTHER SIDE:\n%s" % (p["side"].upper(), _line(p),
                                                                         "\n".join(_line(q) for q in pool)))
            except Exception as e:
                _log("MATCH failed %s: %s" % (p["id"], str(e)[:150]))
                res = None
            if not res and ask is None and _refused(t0):
                _spend(-1, now, path)
                _log("MATCH waits: the hourly quota said no; next round")
                break
            if not isinstance(res, dict):
                continue
        ids = {q["id"] for q in pool}
        # 12-22 (owner pt 5): a match without shown capability is no match; "strong" needs place and availability shown too
        res["matches"] = [m for m in (res.get("matches") or []) if isinstance(m, dict) and m.get("id") in ids
                          and m.get("fit") in ("strong", "good") and str(m.get("capability") or "").strip()][:3]
        for m in res["matches"]:
            if m["fit"] == "strong" and not (str(m.get("place_ok") or "").strip() and str(m.get("availability") or "").strip()):
                m["fit"] = "good"
        out.append((p["id"], res))

        def f(dd, p=p, res=res):
            o = dd["profiles"].get(p["id"])
            if o:
                o["matched_at"] = now
                o["last_match"] = {"n": len(res["matches"]), "approach": res.get("approach"),
                                   "missing": str(res.get("missing") or "")[:300]}
            for m in res["matches"]:
                dem, sup = (p["id"], m["id"]) if p["side"] == "demand" else (m["id"], p["id"])
                k = "%s~%s" % (dem, sup)
                if k in dd["matches"]:
                    continue
                dd["matches"][k] = {"id": k, "demand": dem, "supply": sup, "fit": m["fit"], "why": str(m.get("why") or "")[:300],
                                    "evidence": dict({x: str(m.get(x) or "")[:200] for x in ("capability", "place_ok", "availability",
                                                                                              "experience")},
                                                     avail=m.get("avail") if m.get("avail") in (
                                                         "confirmed_for_request", "open_now", "not_available") else "unknown"),
                                    "avail_t": now,
                                    "approach": res.get("approach") or "", "earn": str(res.get("earn") or "")[:300],
                                    "sector": ((o or {}).get("read") or {}).get("sector") or "", "found": now,
                                    "from": p["side"], "fresh": p.get("fresh") or ""}
        _mut(f, path)
    return out


# --------------------------------------------------------------------------------------------- eligibility (owner pt 4)
FINAL = ("privacy refused", "expired", "already solved", "closed", "no longer open", "contact not welcome", "not a genuine buyer",
         "no longer in his records", "no longer verified")


def eligible(p, leads=None, now=None, sup=None):
    """2026-12-22 (owner pt 4: "matchmaking cannot revive an expired, resolved or explicitly rejected request in a way that
    bypasses the existing eligibility and permission checks"): -> (True|False|None, why). None = his context check of the
    request has not been made yet (it is made before anything goes out). For a request the SAME classify() as every lead
    decides - the only thing waived is "nothing HE sells fits", which is exactly what matchmaking is for."""
    # 12-23 (owner pt 2: "send_block() calls eligible(), but eligible() does not check the new privacy verdict"): the privacy
    # verdict is part of eligibility for EVERY caller - offer, reconcile, the send gate, first-comment rights. Refused = final;
    # never checked = not yet (None), so nothing leaves for it until his check has been made. A hard no (closed, expired,
    # gone) still says why first.
    if p.get("privacy") == "refuse" or p.get("state") == "refused_privacy":
        return False, "privacy refused: %s" % str(p.get("privacy_why") or "")[:120]
    ok, why = _eligible(p, leads, now, sup)
    if ok is True and p.get("privacy") != "ok":
        return None, "privacy not checked yet"
    return ok, why


def _register_block(x, channel=None):
    """12-26 (source register, kino_source_registry): may a record from this source be shared in a match and reach a door?
    Unknown permission / read-only / revoked = no. Fails CLOSED (an unreadable register allows nothing)."""
    try:
        import kino_source_registry as SR
        return SR.contact_block(x, channel) or SR.share_block(x)
    except Exception as e:
        return "the source register could not be checked (%s) - not now, it is retried" % type(e).__name__


def _eligible(p, leads=None, now=None, sup=None):
    now = now or time.time()
    _sb = source_blocked(p)
    if _sb:
        return False, "closed: " + _sb
    if p.get("closed"):
        return False, "closed: %s" % str((p["closed"] or {}).get("why") or "")[:120]
    if p.get("src") in ("registry", "fb"):
        _rg = _register_block(p)
        if _rg:
            return False, "source register: " + _rg
    if p.get("src") == "registry":
        try:
            import kino_suppliers as KS
            if sup is None:
                sup = KS.load()["suppliers"]
            s = sup.get(str(p.get("url") or "").split(":", 1)[-1]) or {}
            if not KS.usable(s):
                return False, ("no longer verified" if s.get("status") == "verified" or not s.get("consent")
                               else "closed: provider %s" % KS.match_ready(s)[1])
            _rb = registry_blocked(s)
        except Exception:
            return False, "registry unreadable"
        if _rb:
            return False, "closed: " + _rb
        return True, ""
    if p.get("src") == "fb":
        # Muse's Facebook find: closed there = closed here; too old = moved on. Her report (a public request, rules checked)
        # stands for the context check; the poster is only ever answered on Facebook, through kino_fb (see door)
        if now - float(p.get("posted") or p.get("found") or 0) > DEMAND_KEEP_S:
            return False, "expired"
        try:
            fb = sup if isinstance(sup, dict) and "threads" in sup else __import__("kino_fb").load()
            eid = str(p.get("url") or "")[3:]
            if eid not in (fb.get("threads") or {}):
                return False, "no longer in his records"
            if any(o.get("entry") == eid and o.get("action") in ("close_won", "close_lost") for o in fb.get("orders") or []):
                return False, "closed on Facebook"
        except Exception:
            return None, "Facebook book unreadable"
        return True, ""
    import kino_demand as KD
    leads = KD._j(None).get("leads") if leads is None else leads
    r = (leads or {}).get(p.get("url"))
    if not r:
        return False, "no longer in his records"
    _rg = _register_block(dict(r, url=p.get("url"), where=r.get("where") or p.get("where")))
    if _rg:
        return False, "source register: " + _rg
    t = float(r.get("posted") or r.get("found") or p.get("posted") or 0)
    if now - t > (DEMAND_KEEP_S if p.get("side") == "demand" else SUPPLY_KEEP_S) and not (p.get("side") == "demand"
                                                                                          and _alive(r, now)):
        return False, "expired"                            # 12-23 night: unless seen still open at its source lately
    if r.get("unresolved") is False:
        return False, "already solved"
    ctx = r.get("ctx") if isinstance(r.get("ctx"), dict) else {}
    if ctx.get("still_open") is False:
        return False, "no longer open"
    if ctx.get("contact_ok") is False:
        return False, "contact not welcome"
    if p.get("side") != "demand":
        return True, ""
    if ctx.get("genuine_buyer") is False:
        return False, "not a genuine buyer"
    _pk = parked(p, r, leads)
    if _pk:
        return False, _pk
    v = dict(r)
    v["service"] = v.get("service") or "matchmaking"
    v["eligible"] = None                                   # 12-23 night: a requirement HE cannot meet is what a provider is for
    # 12-23 (owner): FIRST-CONTACT eligibility, not transaction eligibility - an unknown budget is clarified in the conversation
    if not hasattr(KD, "first_contact"):                   # the running process still has yesterday's kino_demand (until restart)
        kl, why = KD.classify(v, r.get("ctx"), r.get("fresh") or "", r.get("channel") or "", r.get("contact"))
        if kl.startswith("confirmed"):
            return True, ""
        if why in ("context not checked", "context unclear") and r.get("ctx_by") != "matchmaking":
            return None, why
        return False, "%s: %s" % (kl, why)
    ok, why = KD.first_contact(v, r.get("ctx"), r.get("fresh") or "", r.get("channel") or "", r.get("contact"))
    if ok:
        return True, "" if why == "confirmed" else why
    if ok is None:
        if not (r.get("ctx_by") == "matchmaking" and "open_to_paid" in ctx):
            return None, why                               # never read with today's questions: his check comes first (once)
        # 12-24 (watch: 3 requests looped "ask"/"hunt" with 0 progress all evening on "uncertain: context unclear" - his
        # check had left contact_ok unanswered): a genuine buyer whose public request is still open asked the public for
        # help; not saying "contact me" is not a refusal. One natural first contact where they asked (the review gate and
        # one-touch-per-person still apply); an explicit no (False) stays a no.
        if ctx.get("genuine_buyer") is True and ctx.get("still_open") is True and ctx.get("contact_ok") is None \
                and ctx.get("open_to_paid") is not False:
            return True, "contact not stated - one natural reply where they asked, budget clarified in the conversation"
        return False, "uncertain: %s" % why
    return False, why


def _ctx_brain(system, user, model="sonnet"):
    import kino_demand as KD
    import robot_warm as W
    return KD.parse_list(W.ask_text(system, user, model=model, timeout=120, log=CALLS_LOG, warm=False) or "")


def check_requests(profiles, leads, now, brain=None, context=None, save=True):
    """his context check (the same CTX check every lead gets: genuine buyer, still open, contact welcome) for requests that
    never had one - written to the lead record, so every gate after reads the same verdict. -> number checked"""
    import kino_demand as KD
    cx = []
    for p in profiles:
        r = (leads or {}).get(p["url"])
        if r:
            c = (context or KD.context_of)(r)
            if not isinstance(c, dict):
                # 12-23 b (pt 8 review): a page that cannot be read (robots.txt, 403) gave NO check at all - the request
                # waited "for his context check" for good (the clothing marketplace, 7 matches, a day). He still judges
                # it, from the request itself, and knows its surroundings were not readable.
                _log("CTX %s: its page could not be read - judged from the request alone" % p["url"][-40:])
                c = {"name": r.get("who") or "?", "bio": "(the author's page and surroundings could not be read)",
                     "recent": [], "replies": []}
            cx.append((p["url"], r, c))
    if not cx:
        return 0
    try:
        cv = KD.check_context([(r, c) for _, r, c in cx], brain or _ctx_brain)
    except Exception as e:
        _log("CTX failed: %s" % str(e)[:150])
        return 0
    if cv is None:
        _log("CTX waits: no answer for %d request(s) (hourly quota or model) - next round" % len(cx))
        return 0
    got = {}
    for k, (u, r, c) in enumerate(cx):
        v = cv.get(k + 1)
        if isinstance(v, dict):
            got[u] = ({x: v.get(x) for x in getattr(KD, "CTX_KEYS", ("genuine_buyer", "still_open", "contact_ok"))}, str(v.get("why") or "")[:200])
    if got:
        def f(d):
            for u, (c, why) in got.items():
                if u in d["leads"]:
                    d["leads"][u]["ctx"], d["leads"][u]["ctx_why"] = c, why
                    d["leads"][u]["ctx_by"] = "matchmaking"
        if save:
            try:
                KD._mut(f)
            except Exception as e:
                _log("CTX save failed: %s" % str(e)[:120])
        for u, (c, why) in got.items():
            leads[u]["ctx"], leads[u]["ctx_why"], leads[u]["ctx_by"] = c, why, "matchmaking"
            _log("CTX %s -> %s | %s" % (u[-40:], c, why[:120]))
    return len(got)


# --------------------------------------------------------------------------------------------- action
def _opted(addr):
    try:
        return bool(addr) and __import__("kino_sales").opted_out(addr)
    except Exception:
        return True                        # the list unreadable: no letter rather than one to someone who said stop


FB_PAGE_TYPE = "provider_first_contact"   # the job type Muse's own document declares when she may send it
FB_PAGE_OPEN = None                        # tests: True / False
_FBP = [0.0, False]


def fb_page_open(now=None):
    """12-23 (owner: "Yes I allow" - Muse sends Kino's first message to providers' Facebook business pages): open only
    while Muse's OWN capability document declares the job type (she says she can and may), read at most every 10 min"""
    if FB_PAGE_OPEN is not None:
        return bool(FB_PAGE_OPEN)
    now = now or time.time()
    if now - _FBP[0] < 600:
        return _FBP[1]
    try:
        import kino_coordination as KC
        import kino_delegate as D
        ok = False
        for c in (D.capabilities(KC._bridge(), now) or {}).values():    # any teammate, not only Muse (12-23 eve)
            for t in c.get("task_types") or []:
                chs = t.get("channels")
                ok = ok or (str(t.get("type")) == FB_PAGE_TYPE and (not chs or "facebook_page_message" in chs))
    except Exception:
        ok = False
    _FBP[:] = [now, ok]
    return ok


PARK_REOPEN = "reopens by itself when a permitted route to the buyer is found (their own published door, or their invitation)"


def parked(p, r=None, leads=None):
    """12-24 (Dot + Kino, Freelancer 'Secure Four WordPress Sites': 12 provider pairs, a fee letter and a deal for a buyer
    nobody may reach): a public request whose buyer is platform-only - his contact research ended 'unreachable' AND says no
    outside route is allowed (off_board_ok False) - and that has no permitted door of ours, is PARKED before any
    request-specific work: no teammate research, no pairs, no offers, no fee proposals. -> the hold reason, else ''.
    Not parked: a research still open (off_board_ok not stated), authorised inbound buyers and members (not src 'lead').
    The verdict is recomputed every time, so it reopens by itself when the reach changes."""
    if (p or {}).get("src") != "lead" or p.get("side") != "demand":
        return ""
    if r is None:
        import kino_demand as KD
        r = ((KD._j(None).get("leads") if leads is None else leads) or {}).get(p.get("url")) or {}
    try:                                                   # 12-24 (Dot, Massy move): he DROPPED it - a closing verdict he
        import kino_coordination as KCo                    # set himself holds every path, not only a platform-only reach
        cl = KCo.closed_by_him(r)
    except Exception:
        cl = None
    if cl:
        return "parked: you closed this request (%s) - reopens on new evidence or your reopen" % str(cl.get("why") or "")[:120]
    rc = r.get("reach") if isinstance(r.get("reach"), dict) else {}
    if rc.get("state") != "unreachable" or rc.get("off_board_ok") is not False:
        return ""
    try:
        if door(p, leads):
            return ""
    except Exception:
        pass
    return "parked: the buyer is reachable only on their platform and no permitted route exists (%s) - %s" % (
        str(rc.get("why") or "no authorised channel")[:120], PARK_REOPEN)


def door(p, leads=None):
    """-> (channel, contact, note) a permitted way to reach this profile, else None. The same doors as every lead: a public
    reply from his own account where the post invites contact, an address printed at the source, a teammate-verified door."""
    if p.get("src") == "registry":
        # only the door his registry recorded AS the contact (channel email, the detail is one address) - never an address
        # merely seen in the text (12-22 live: a template placeholder 'support@youragency.com' was picked from a note)
        c = p.get("contact") if isinstance(p.get("contact"), dict) else {}
        det = str(c.get("detail") or "").strip()
        ap = p.get("approach") if isinstance(p.get("approach"), dict) else {}
        if not ap.get("ok") and not any((x.get("invites") or {}).get("ok") for x in p.get("contacts") or []
                                        if isinstance(x, dict)):
            return None                    # 12-22 owner pt 4: a published address alone is not permission - their page must invite it
        rt = p.get("supplier_kind") if isinstance(p.get("supplier_kind"), dict) else None
        if rt is not None and rt.get("type") not in ("true_supplier", "partner_invited_channel"):
            return None                    # 12-24 (Dot, Zenaba): a marketplace / booking page gets no commercial approach
        if _opted(det):
            return None                    # they asked not to be written to (Kino's one opt-out list)
        # 12-23 eve (owner: "channel-independent ... a universal contact-routing system based on verified, appropriate
        # channels and actual team capabilities"): every channel their pages print, the fastest one someone may use now
        import kino_route as KR
        return KR.best(p, _opted, can=lambda ch: "kino" if KR.CHANNELS.get(ch, ("",))[0] == "kino"
                       else ("team" if ch == "fb_page" and fb_page_open() else
                             ("team" if ch == "ig_dm" and KR.sender("ig_dm") else "")))
    if p.get("src") == "fb":
        return None                        # the poster is answered on Facebook only, by his order to Muse (kino_fb) - never here
    import kino_contact_find as CF
    import kino_demand as KD
    leads = KD._j(None).get("leads") if leads is None else leads
    r = (leads or {}).get(p["url"])
    if not r:
        return None
    im = CF.immediate(r)
    if im:
        ch, det = im
        if ch == "public_reply":
            return ({"bluesky": "bsky_reply", "mastodon": "fedi_reply"}[r["where"]], r.get("who") or "", "")
        return ch, det, ""
    if r.get("where") in OWN_ACCOUNTS and (p.get("read") or {}).get("contact_ok") is True \
            and (r.get("ctx") or {}).get("contact_ok") is not False:
        # a post that itself invites contact (an offer: "hit me up"; a request: "please DM"), read so by him, and never one
        # his earlier context check refused: a public reply under it, from his own account
        return ({"bluesky": "bsky_reply", "mastodon": "fedi_reply"}[r["where"]], r.get("who") or "", "")
    rc = r.get("reach") or {}
    det = str(rc.get("detail") or "")
    if rc.get("state") == "discovered" and rc.get("channel") == "email" and "@" in det and " " not in det \
            and rc.get("off_board_ok") is True:
        return "email", det, "address printed on their own site"
    if rc.get("state") == "discovered" and rc.get("channel") == "form" and det.startswith(("http://", "https://")) \
            and rc.get("off_board_ok") is True and not _opted(det) and "form" not in (p.get("route_failed") or {}):
        # 12-23 night (owner pt 1: "universal contact routing for both customers and providers ... every appropriate channel
        # that Kino ... can genuinely execute"): the business's own public enquiry form, found by his research - he fills it
        # himself (kino_form: once, no CAPTCHA, only his own details)
        return "form", det, "the public enquiry form on their own site"
    return None


def route_failed(mid, channel, contact, why, now=None, path=None):
    """12-23 night (owner pt 2: "automatic alternative-channel selection when a contact route fails, without duplicate
    outreach"): the door he tried did not take his message (a CAPTCHA, no form, an error) -> it is recorded as failed on that
    person / business, and the match goes back to the offer round, which picks the next permitted channel by itself.
    Only when NOTHING reached them: once a message went out, one conversation - no second channel. -> True if re-opened"""
    now = now or time.time()
    res = {"ok": False}

    def f(d):
        m = d["matches"].get(mid)
        if not m or m.get("sent") or m.get("replied"):
            return
        pk = m.get("supply") if m.get("to") == "provider" else m.get("demand")
        p = d["profiles"].get(pk)
        if not p:
            return
        p.setdefault("route_failed", {})[channel] = {"why": str(why or "")[:200], "contact": str(contact or "")[:300], "t": now}
        m.update({"offered": None, "agenda": "", "agenda_status": None, "channel": None, "contact": None, "to": None,
                  "skip": "the %s route failed (%s) - next permitted channel" % (channel, str(why or "")[:80]),
                  "skip_final": False, "checked": 0, "cancelled": None, "route_retry": int(m.get("route_retry") or 0) + 1})
        res["ok"] = True
    _mut(f, path)
    if res["ok"]:
        _log("ROUTE FAILED %s via %s (%s) - back to the offer round" % (mid, channel, str(why or "")[:80]))
    return res["ok"]


def _opp_id(url):
    return "demand:" + re.sub(r"[^A-Za-z0-9]+", "_", str(url))[-90:]


def _waiting(opps):
    """match items on his agenda not acted on yet (workload)"""
    return sum(1 for o in (opps or {}).values() if "match" in (o.get("extra") or {}) and o.get("status") in ("lead_act", "lead_hold_match"))


def offer_room(d, now, opps, strong_hot=False):
    """2026-12-22 (owner pt 1): quality + workload instead of a flat number. An offer cancelled before any message gives its
    place back (owner pt 7). -> places left today"""
    if _waiting(opps) >= WAIT_MAX:
        return 0
    used = 0
    for m in d["matches"].values():
        if now - float(m.get("offered") or 0) >= 86400:
            continue
        if m.get("cancelled") and not m.get("sent"):
            continue
        st = str(((opps or {}).get(m.get("agenda") or "") or {}).get("status") or "")
        if st in CANCELLED and not m.get("sent"):
            continue
        used += 1
    for p in d["profiles"].values():                   # 12-23: an early first contact takes a place like an introduction
        e = p.get("early") or {}
        if e and now - float(e.get("t") or 0) < 86400 \
                and str(((opps or {}).get(e.get("agenda") or "") or {}).get("status") or "") not in CANCELLED:
            used += 1
    return max(0, (OFFER_MAX if strong_hot else OFFER_BASE) - used)


SELF_BLOCKED = ("lead_owner", "lead_skip")   # 12-23: what stopped HIM doing the work himself never blocks an introduction
FIRST_CONTACT_NOTE = ("FIRST CONTACT - their budget is not known yet. A simple, honest first conversation: what they need, by "
                      "when, what they can spend. Quote, promise, book or agree nothing before the provider confirmed "
                      "availability and price and any fee is agreed.")
CTX_PER_ROUND = 10   # 12-22 night: 13 matches waited on the context check at 4 a round


def offer_round(now, path=None, leads=None, to_income=None, opps=None, ctx_brain=None, context=None, suppliers=None,
                deals=None):
    """12-23 b (owner pt 2: "make the dispatcher authoritative across all workers, including the fast lane. Enforce one active
    provider assignment per request atomically"): every lane offers through here, under ONE lock shared by all of Kino's
    processes; the dispatcher runs first inside it, and only the match it assigned may go to a provider"""
    with _st().xlock("kino_match_offer", 300):
        dpath = None if path is None else path + ".dispatch"
        try:
            import importlib
            import kino_dispatch as KDp
            KDp = importlib.reload(KDp) if path is None else KDp
            KDp.round_(now, mpath=path, path=dpath, opps=opps, leads=leads, fb=None if path is None else {})
            D = KDp.load(dpath)["demands"]
            agr = KDp.agreements(dpath, None if path is None else {})
        except Exception as e:
            _log("OFFER: dispatcher failed, no provider offer this round: %s" % str(e)[:200])
            D, agr = None, {}
        return _offer_round(now, path, leads, to_income, opps, ctx_brain, context, suppliers, D, agr, deals)


def _agreed(sup, m, agr, deals):
    """pt 3: the provider's written yes on record - their Free plan agreement (or a member's consent card), or the agreed terms
    / fee in the deal book for this booking. Nothing else lets the customer be introduced."""
    import kino_dispatch as KDp
    if KDp.provider_key(sup) in (agr or {}):
        return True
    st = ((deals or {}).get(m.get("deal") or "") or {}).get("steps") or {}
    return bool(st.get("terms_agreed") or st.get("fee_agreed"))


def _offer_round(now, path, leads, to_income, opps, ctx_brain, context, suppliers, D, agr, deals):
    """new matches -> his agenda (one opportunity per person; never twice; quality + workload decide how many). Both sides are
    revalidated first (owner pt 4); a request never context-checked gets that check before it can be offered."""
    import kino_demand as KD
    live_leads = leads is None
    leads = KD._j(None).get("leads") if leads is None else leads
    d = load(path)
    P = d["profiles"]
    if opps is None:
        try:
            import kino_income as KI
            opps = json.load(open(KI.STORE, encoding="utf-8"))["opps"]
        except Exception:
            opps = {}
    if deals is None:
        try:
            import kino_brokerage as KB
            deals = KB.load()["deals"] if path is None else {}
        except Exception:
            deals = {}
    sup_reg = suppliers
    if sup_reg is None:
        try:
            import kino_suppliers as KS
            sup_reg = KS.load()["suppliers"]
        except Exception:
            sup_reg = {}

    def ready(m):
        if m.get("offered") or m.get("cancelled") or m["demand"] not in P or m["supply"] not in P:
            return False
        if m.get("queued"):
            return False                                   # 12-23 dispatcher (owner pt 4): another provider has it first
        if P[m["demand"]].get("privacy") != "ok" or P[m["supply"]].get("privacy") != "ok":
            return False                                   # 12-23 (owner pt 6): both sides checked before any offer
        if not outside_ok(P[m["demand"]]):
            return False                                   # 12-23 (owner): his own job (or not decided yet) - no introduction
        mt = P[m["demand"]].get("mandate") or {}
        if mt.get("member") or (mt.get("provider") and m.get("supply") != mt["provider"]):
            return False                                   # 12-23 (owner): a mandated customer goes to their provider only
        if not m.get("skip") or m.get("wait_agree"):
            return True                  # wait_agree: the agreement gate itself looks again each round (no backoff)
        if m.get("alt_of"):          # 12-23 (owner pt 1): an alternative comes back only when the introduction it stood behind ended
            return bool((d["matches"].get(m["alt_of"]) or {}).get("cancelled"))
        # owner pt 3: no skip is forever unless its reason is final - a new door or new evidence makes it eligible again
        # 12-23 (owner pt 7): a hot request is looked at again after a short backoff, not an hour; a final refusal stays final
        wait = HOT_RECHECK_S if is_hot(P[m["demand"]], now) else recheck_s(P[m["demand"]], now)
        return not m.get("skip_final") and now - float(m.get("checked") or 0) >= wait
    cand = [m for m in d["matches"].values() if _scoped(m.get("demand")) and ready(m)]
    heads = {k: str(((v or {}).get("head") or {}).get("match") or "") for k, v in (D or {}).items()}
    # the dispatcher's choice first: the other matches of the same person then become its alternatives, never a rival
    # 12-25 (owner, "Added Value & Cross-Market Intelligence"): what he really adds to each match decides the order (after the
    # dispatcher's choice and his fit) and whether it is worth a first message at all (kino_value)
    import kino_value as KV
    vals = {}
    for m in cand:
        try:
            vals[m["id"]] = KV.score(m, P[m["demand"]], P[m["supply"]], d["matches"], leads, sup_reg, now,
                                     profiles=P, deals=deals)
        except Exception as e:
            # 12-25 eve (Dot): fail closed - a pair whose value cannot be checked waits, it is never sent past the gate
            vals[m["id"]] = {"error": "%s: %s" % (type(e).__name__, str(e)[:100])}
            _log("VALUE %s failed (deferred): %s" % (m["id"], vals[m["id"]]["error"]))
    # 12-25 eve (Dot): an eligible urgent request keeps its place ahead of value - value orders within the same urgency
    cand.sort(key=lambda m: (heads.get(m["demand"]) != m["id"], m["fit"] != "strong", not is_hot(P[m["demand"]], now),
                             -round(float((vals.get(m["id"]) or {}).get("score") or 0.5), 1),
                             FRESH_RANK.get(P[m["demand"]].get("fresh") or "", 3), -m["found"]))
    done, upd, taken, attach, need_ctx = [], {}, set(), [], []
    assigned = set()                     # pt 2: one provider assignment per request in this round
    vupd = {}                            # 12-25: the added value of each match looked at this round
    for m in cand:
        dem, sup = P[m["demand"]], P[m["supply"]]
        if m.get("after_provider") and not _agreed(sup, m, agr, deals):
            # pt 3 (owner: "obtain their written agreement. Enforce that agreement technically before any introduction"):
            # a provider's yes to the work is not yet a yes to the terms - the customer waits until it is on record
            if not m.get("skip") or "written agreement" not in str(m.get("skip")):
                upd[m["id"]] = {"skip": "waiting for the provider's written agreement (#accord) before any introduction",
                                "skip_final": False, "checked": now, "wait_agree": True}
            continue
        hot = m["fit"] in ("strong", "good") and (dem.get("fresh") or "") in ("hot", "warm")   # 12-23: the fast lane
        if offer_room(d, now, opps, hot) <= 0:      # counts what this round already offered (m and opps updated below)
            continue
        bad, budget_unknown = None, False
        for side in (dem, sup):
            ok, why = eligible(side, leads, now, sup_reg)
            if ok and side is dem and "budget unknown" in why:
                budget_unknown = True
            if ok is None:
                if side not in need_ctx and len(need_ctx) < CTX_PER_ROUND:
                    need_ctx.append(side)
                bad = ("waiting for his context check", False)
                break
            if ok is False:
                bad = ("not eligible (%s): %s" % (side["side"], why), any(why.startswith(f) for f in FINAL))
                break
        if bad:
            upd[m["id"]] = {"skip": bad[0], "skip_final": bad[1], "checked": now}
            continue
        val = vals.get(m["id"])
        if not val or val.get("error"):
            upd[m["id"]] = {"skip": "added value: value check could not run - waits until it can (%s)" % (
                (val or {}).get("error") or "no score"), "skip_final": False, "checked": now}
            continue
        if val:
            vrec = {"score": val["score"], "discovery": val["discovery"], "concrete": val["concrete"], "nodata": val["nodata"],
                    "research": val.get("research") or [], "discovery_why": val.get("discovery_why") or "",
                    "sources": val.get("sources") or {},
                    "parts": {k: x["v"] for k, x in val["parts"].items()}, "t": now}
            if (m.get("value") or {}).get("score") != val["score"] or (m.get("value") or {}).get("park") != val["park"]:
                _log("VALUE %s %s" % (m["id"], KV.line(val)))
            vrec["park"] = val["park"]
            if val["park"] and not m.get("after_provider") and (dem.get("mandate") or {}).get("provider") != sup.get("id"):
                # parked, never deleted: the offer round looks again hourly and new evidence (availability shown, another
                # provider, a teammate's still-open check) lets it through
                upd[m["id"]] = {"skip": "added value: " + val["park"], "skip_final": False, "checked": now, "value": vrec}
                continue
            vupd[m["id"]] = vrec            # kept apart: the later steps below replace upd[m["id"]] whole
        order = {"provider": [sup, dem], "customer": [dem, sup]}.get(m.get("approach"), [dem, sup])
        if m.get("after_provider"):
            order = [dem]                   # the provider already said yes: this one is for the customer only
        target = None
        for t in order:
            dr = door(t, leads)
            # 12-23 eve (owner: replace the email-only and platform-specific restrictions): any verified channel. A public
            # reply reaches a provider only where their own post invites contact (door() checks it), and it carries no
            # customer detail: it asks where the request can be sent (kino_agenda, PUBLIC_PROVIDER)
            if dr:
                target = (t, dr)
                break
        if not target and dem.get("src") == "fb" and m.get("after_provider") and str(dem.get("url") or "").startswith("fb:"):
            # 12-23 dispatcher (owner pt 6: "complete the Facebook fulfilment path ... so accepted matches can actually
            # reach the customer"): the provider confirmed; the poster is reached the one authorised way - his own words,
            # posted by Muse from his Facebook orders (kino_fb reads fb_intros_pending, every gate of kino_fb applies)
            x = {"offered": now, "first_offered": m.get("first_offered") or now,
                 "agenda": "", "to": "customer", "channel": "fb_order", "contact": dem["url"],
                 "fb_intro": {"entry": dem["url"][3:], "t": now}, "skip": None, "skip_final": None, "wait_agree": None}
            upd[m["id"]] = x
            m.update(x)
            done.append(m["id"])
            _log("OFFER %s -> customer via his Facebook order (provider confirmed)" % m["id"])
            continue
        if not target:
            upd[m["id"]] = {"skip": "no permitted door to either side yet", "skip_final": False, "checked": now}
            continue
        t, (ch, contact, dnote) = target
        other = sup if t is dem else dem
        if not m.get("after_provider"):
            rec = None if D is None else (D.get(m["demand"]) or {})
            head = str(((rec or {}).get("head") or {}).get("match") or "")
            if t is sup and (rec is None or head != m["id"] or m["demand"] in assigned):
                # pt 2: the dispatcher decides who gets the request - nobody else, from any lane or worker
                continue
        rurl, same = t["url"], None
        prior = _approached(d["matches"], t, m["id"])
        if not m.get("after_provider"):
            if t is dem and head and head != m["id"] and not prior:
                continue                    # the customer hears about the provider the dispatcher assigned, no other
            if not prior:
                assigned.add(m["demand"])
        if t is sup and prior and prior.get("demand") != m["demand"] and not prior.get("sent"):
            # 12-24 final remediation (Dot + Kino 18:39 UTC: Bollywood Beaute had FOUR first-contact rows, one per request,
            # none sent): a "distinct request in the same conversation" needs a conversation - while his first message to
            # this business has not gone out, a second customer's request waits (non-final) instead of becoming another
            # first contact. Once the first is sent, it becomes its own item in that conversation (below).
            upd[m["id"]] = {"skip": "waits: his first message to this business (%s) has not gone out yet - one first "
                                    "contact per business" % prior["id"], "skip_final": False, "checked": now,
                            "behind": prior["id"]}
            continue
        if t is sup and prior and prior.get("demand") != m["demand"]:
            # 12-23 b (owner pt 7: "a provider can receive several distinct customer opportunities through the same
            # conversation without the duplicate-contact protection silently blocking new legitimate business"): a new
            # request for a provider he already writes to is its OWN item (same conversation, a distinct request)
            rurl, same, prior = "%s#r=%s" % (t["url"], m["demand"]), prior, None
        ex = (opps or {}).get(_opp_id(rurl))
        # 12-23 (owner pt 1: three queued offers for the same WordPress customer, one per provider, in three rounds): one
        # person = one conversation. The match store itself knows who he already approached, so another provider for them
        # is an ALTERNATIVE on that one item - never a second outreach (independent of reading the agenda file)
        if prior:
            upd[m["id"]] = {"skip": "already on his agenda", "skip_final": True, "agenda": prior.get("agenda") or _opp_id(t["url"]),
                            "alt_of": prior["id"], "checked": now}
            attach.append((prior.get("agenda") or _opp_id(t["url"]), m, other))
            continue
        if (ex is not None and str((ex or {}).get("status") or "") not in SELF_BLOCKED) or _opp_id(rurl) in taken:
            # he already has this person on his agenda: the new match is attached to that item, never a second one
            upd[m["id"]] = {"skip": "already on his agenda", "skip_final": True, "agenda": _opp_id(rurl), "checked": now}
            attach.append((_opp_id(rurl), m, other))
            continue
        if t is sup:
            import kino_route as KR
            hs = [h for h in KR.history(d["matches"], P, sup, m["demand"]) if h["match"] != m["id"] and not h["cancelled"]]
            if hs:
                # 12-23 eve (owner pt 5: "one unified conversation history ... avoid duplicate outreach"): this business
                # already has this request (another record of it, another channel) - never a second first contact
                upd[m["id"]] = {"skip": "this business already has this request (%s via %s)" % (hs[0]["match"], hs[0]["channel"]),
                                "skip_final": True, "checked": now}
                continue
        tr, orr = t.get("read") or {}, other.get("read") or {}
        ev = m.get("evidence") or {}
        role = "CUSTOMER" if t is dem else "PROVIDER"
        note = ("MATCHMAKING - %s side. You write to this %s; the other side: %s (%s, %s) - %s. Why they fit: %s. What shows "
                "it - capability: %s; place: %s; availability: %s; experience: %s. Your earning idea: %s. %s %s" % (
                    role.lower(), role.lower(), orr.get("service") or "?", _place(other),
                    "verified business" if other.get("verified") else "public post %s" % other.get("url"),
                    " ".join(str(other.get("text") or "").split())[:300], m.get("why"), ev.get("capability") or "not shown",
                    ev.get("place_ok") or "not shown", ev.get("availability") or "NOT SHOWN - ask the provider first",
                    ev.get("experience") or "not shown", m.get("earn") or "to decide", FEE_RULE, dnote))
        if t is sup:
            import kino_route as KR
            note += " " + KR.found_line(sup, dem, dem.get("where") or "")
            past = KR.history(d["matches"], P, sup)
            if past:
                note += (" YOUR HISTORY WITH THIS BUSINESS (one conversation, whatever the channel): %s." % "; ".join(
                    "%s via %s%s" % (h["demand"], h["channel"], ", they answered" if h.get("replied") else "")
                    for h in past[-3:]))
        if val:
            note = KV.note(val) + " " + note
        if budget_unknown:
            note = FIRST_CONTACT_NOTE + " " + note
        if same:
            note = ("A NEW, DISTINCT REQUEST for a provider you already write to (your earlier item: %s, another customer). "
                    "Write in that same conversation, as a separate request - never merge the two customers. " % (
                        same.get("agenda") or "")) + note
        _fb = None
        if t is sup:
            import kino_suppliers as KSf
            _fb = KSf.fee_blocked(sup.get("regulated"))
        if _fb:
            # 12-24 (Dot, a German law firm: referral fees for legal instructions are prohibited there): a regulated
            # profession whose fee rules are restricted or unknown is never offered a commission or per-client fee
            note += (" NO FEE FROM THIS PROVIDER: %s. If you write, it is a free introduction for the customer's sake only - "
                     "no commission, no success fee, no per-client fee, no Free-plan fee terms; never relay anyone's "
                     "confidential details (debts, health, legal files) - the customer contacts them through their own "
                     "intake." % _fb)
        if t is sup and not KDp_agreed(sup, agr):
            note += (" RECRUITING FIRST: this provider has no written agreement with you yet. Ask about availability and "
                     "price for this request, and propose the Free plan (no subscription; %s). Record their written yes "
                     "with #accord before the customer is introduced - until then the customer is not told who they are."
                     % ("NO fee of any kind - record it with fee_kind none" if _fb else
                        "a success fee only if you both agree it, only on a completed booking"))
        rt = dem.get("route") or {}
        if rt.get("model"):                                # 12-23 (owner): how he earns was chosen with the route
            note += " Who delivers: an outside provider (%s). How you earn: %s." % (
                rt.get("better_outside") or rt.get("why") or "the team cannot deliver it well",
                "nothing from this provider and no paid referral (see NO FEE)" if _fb
                else rt["model"])
        p = {"src": "match", "where": t.get("where") if t.get("src") == "lead" else "registry", "text": t.get("text") or "",
             "who": t.get("who") or "", "posted": t.get("posted"), "fresh": t.get("fresh") or "", "lang": t.get("lang") or "",
             "country": tr.get("country") or "", "currency": tr.get("currency") or "", "url": rurl,
             "title": "Match: %s (%s)" % (tr.get("service") or "?", _place(t)), "channel": ch, "contact": contact}
        v = {"level": "pay", "buyer": "business" if t is sup else "person", "service": "intermediary",
             "budget_stated": float(tr.get("amount") or 0) if t is dem else 0, "budget_currency": tr.get("currency") or "",
             "intent": "hire" if t is dem else "sell", "can_pay": "unknown", "owner_needed": "", "minutes": None,
             "why": note, "_klass": "match_" + (m.get("approach") or "")}
        try:
            oid, st, evu = (to_income or KD._to_income)(p, v, now)
        except Exception as e:
            _log("OFFER %s failed: %s" % (m["id"], str(e)[:150]))
            continue
        taken.add(oid)
        if to_income is None:
            _mark(oid, {"role": "customer" if t is dem else "provider", "other": "%s (%s)" % (orr.get("service") or "?", _place(other)),
                        "other_url": _pub_url(other),
                        "other_site": "" if other.get("src") in ("lead", "fb") else str(other["url"]).split(":", 1)[-1],
                        "other_verified": bool(other.get("verified")), "other_text": " ".join(str(other.get("text") or "").split())[:400],
                        "why": m.get("why"), "earn": m.get("earn"), "match": m["id"], "evidence": ev})
        if to_income is None and os.path.exists(HOLD_FLAG):
            _hold(oid)
        x = {"offered": now, "first_offered": m.get("first_offered") or now,   # 12-26: a route failure clears offered, not this
             "agenda": oid, "agenda_status": st, "to": "customer" if t is dem else "provider", "channel": ch,
             "contact": str(contact or "")[:200], "skip": None, "skip_final": None, "alt_of": None, "wait_agree": None}
        if same:
            x["same_conversation"] = same.get("agenda") or ""
        upd[m["id"]] = x
        m.update(x)                                     # counted at once by offer_room
        opps = dict(opps or {})                         # a copy: the caller's dict is never changed
        opps[oid] = {"status": st, "extra": {"match": {"match": m["id"]}}}
        done.append(m["id"])
        _log("OFFER %s -> %s %s via %s (%s)" % (m["id"], "customer" if t is dem else "provider", (tr.get("service") or "")[:60],
                                               ch, st))

    def f(dd):
        for k, x in upd.items():
            if k in dd["matches"]:
                dd["matches"][k].update(x)
        for k, x in vupd.items():
            if k in dd["matches"]:
                dd["matches"][k]["value"] = x
    if upd or vupd:
        _mut(f, path)
    if attach and to_income is None:
        _attach(attach, now)
    if need_ctx:
        check_requests(need_ctx, leads, now, ctx_brain, context, save=live_leads)
    return done


def fb_intros_pending(path=None, done=()):
    """-> {entry id: (match id, note)} provider-confirmed introductions for Facebook posters not yet given to kino_fb"""
    d = load(path)
    P = d["profiles"]
    out = {}
    try:
        import kino_brokerage as KB
        deals = KB.load()["deals"] if path is None else {}
    except Exception:
        deals = {}
    for k, m in d["matches"].items():
        fi = m.get("fb_intro") or {}
        if not fi or k in done or m.get("cancelled") or m["supply"] not in P:
            continue
        sup = P[m["supply"]]
        sr = sup.get("read") or {}
        dl = (deals or {}).get(m.get("deal") or "") or {}
        conf = ((dl.get("steps") or {}).get("provider_confirmed") or {})
        terms = ((dl.get("steps") or {}).get("terms_agreed") or {})
        site = "" if sup.get("src") in ("lead", "fb") else str(sup.get("url") or "").split(":", 1)[-1]
        note = ("A PROVIDER CONFIRMED FOR THIS REQUEST (dispatcher): %s (%s)%s. What they confirmed: %s.%s Tell this person "
                "simply that you found someone who can do it and how to reach or book them (their public page / booking way "
                "only, never a private number). Their price and date only as the provider confirmed them. Any fee of yours "
                "only if already agreed with this person. Never mention teammates or how you found them." % (
                    sr.get("service") or sup.get("who") or "?", _place(sup),
                    (" - public page: %s" % (_pub_url(sup) or site)) if (_pub_url(sup) or site) else "",
                    str(conf.get("what") or conf.get("evidence") or "availability confirmed")[:300],
                    (" Agreed terms: %s." % str(terms.get("terms") or "")[:200]) if terms else ""))
        out[fi["entry"]] = (k, note)
    return out


def KDp_agreed(sup, agr):
    try:
        import kino_dispatch as KDp
        return KDp.provider_key(sup) in (agr or {})
    except Exception:
        return False


def _approached(matches, t, mid=None):
    """the live (offered, not cancelled) match through which he already approaches person t, or None"""
    for x in matches.values():
        if x.get("id") == mid or not x.get("offered") or x.get("cancelled") or x.get("alt_of"):
            continue
        if (x.get("to") == "customer" and x.get("demand") == t.get("id")) or (x.get("to") == "provider" and x.get("supply") == t.get("id")):
            return x
    return None


def _hold(oid):
    """12-22: until the app runs the agenda that words a match per side, a new match item waits (status lead_hold_match)"""
    import kino_income as KI

    def f(d):
        o = d["opps"].get(oid)
        if o and o.get("status") == "lead_act":
            o["status"] = "lead_hold_match"
    KI._mut(f)


def asked_url(url, path=None, leads=None, now=None):
    """(who, where) when a matchmaking offer was made to the CUSTOMER who posted `url` (a person publicly asking for a
    service) - owner 12-22: such a person counts as someone who asked, so a short first comment may say he can help.
    Owner pt 4 (12-22 eve): only while the request is STILL eligible at sending time (not expired, not solved, context checked:
    genuine buyer, still open, contact welcome) and the offer was not cancelled."""
    if not url:
        return None
    try:
        d = load(path)
        p = next((x for x in d["profiles"].values() if x.get("url") == url and x.get("side") == "demand"), None)
        # 12-23 b (live: the first early contact was refused at send - "people who asked are waiting first" - because only
        # a provider OFFER counted): an early contact (early_round: privacy, route, eligibility, door already passed) is
        # the same person asking; eligibility is re-checked here at sending time as for an offer
        if p and p.get("who") and p.get("where") in ("bluesky", "mastodon") and (p.get("early") or any(
                m.get("demand") == p["id"] and m.get("offered") and m.get("to") == "customer" and not m.get("cancelled")
                for m in d["matches"].values())) and eligible(p, leads, now)[0] is True:
            return p["who"], p["where"]
    except Exception:
        pass
    return None


def is_match_customer(url, path=None):
    """the url of a customer a matchmaking offer was made to (eligible or not) - the first-comment rules apply to it"""
    try:
        d = load(path)
        ids = {x["id"] for x in d["profiles"].values() if x.get("url") == url and x.get("side") == "demand"}
        return bool(ids) and (any(d["profiles"][i].get("early") for i in ids) or any(
            m.get("demand") in ids and m.get("offered") and m.get("to") == "customer"
            for m in list(d["matches"].values()) + list((d.get("retired") or {}).values())))
    except Exception:
        return False


def release_held():
    import kino_income as KI
    n = []

    def f(d):
        for o in d["opps"].values():
            if o.get("status") == "lead_hold_match":
                o["status"] = "lead_act"
                n.append(o["id"])
    KI._mut(f)
    return n


def _mark(oid, info):
    import kino_income as KI

    def f(d):
        o = d["opps"].get(oid)
        if o:
            o.setdefault("extra", {})["match"] = info
    KI._mut(f)


def _attach(items, now):
    """another counterpart for someone already on his agenda -> added to that item (he sees every option in one place)"""
    import kino_income as KI

    def f(d):
        for oid, m, other in items:
            o = d["opps"].get(oid)
            if not o:
                continue
            ex = o.setdefault("extra", {})
            lst = ex.setdefault("matches", [])
            if any(x.get("match") == m["id"] for x in lst) or len(lst) >= 6:
                continue
            r = other.get("read") or {}
            lst.append({"match": m["id"], "other": "%s (%s) %s" % (r.get("service") or "?", _place(other),
                                                                 "verified business" if other.get("verified") else other.get("url")),
                        "why": m.get("why"), "earn": m.get("earn"), "at": now})
    KI._mut(f)


ASK_SYS_NOTE = ("Kino defines WHAT is needed; you decide HOW to search. Public sources only, no login bypass, no guessed or "
                "harvested private contacts - your OWN logged-in accounts are welcome (Yoojo, Facebook groups and "
                "Marketplace: the owner says they are yours to use for this; check each site's terms before using it for "
                "matchmaking). NEVER AlloVoisins: its terms forbid sourcing its offers or demands for a matchmaking service. NEVER Leboncoin: the owner took it off the radar on 12-25 - no searches, finds or messages there; for each find: the public post or page URL, place, price if shown, reliability "
                "signs, the contact route the source itself publishes, and when you saw it. Add finds to your radar file "
                "(leads for customers, suppliers for providers); nobody is contacted by you.")


def ask_round(now, path=None, post=None, done=None, leads=None, accepted=None):
    """promising profiles with nobody on the other side -> research requests to Muse / Dot (bounded, deduplicated)"""
    try:
        outbox_round(now, path, post, accepted)
    except Exception as e:
        _log("outbox round failed: %s" % str(e)[:150])
    if leads is None and path is None:
        import kino_demand as KD
        leads = KD._j(None).get("leads") or {}
    d = load(path)
    sent_today = sum(1 for a in d["asks"].values() if now - float(a.get("t") or 0) < 86400)
    if sent_today >= ASK_MAX:
        return []
    open_by = {}
    for a in d["asks"].values():
        if not a.get("answered") and now - float(a.get("t") or 0) < ASK_DEDUP_S:
            open_by[a.get("to")] = open_by.get(a.get("to"), 0) + 1
    cand = []
    try:
        import kino_dispatch as KDp
        rec = KDp.recruiting() if path is None else set()
    except Exception:
        rec = set()
    for p in d["profiles"].values():
        lm = p.get("last_match") or {}
        if not _scoped(p["id"]):
            continue
        if p.get("state") != "open" or (lm.get("n") and p["id"] not in rec) or p.get("closed") or p.get("privacy") != "ok":   # 12-23: checked first
            continue
        if not outside_ok(p) or p.get("mandate"):
            continue                                       # 12-23 (owner): his own job is never searched for; a mandated
                                                           # customer already has their provider
        a0 = p.get("asked") or {}
        if a0:
            # owner pt 3: asked before -> again only when circumstances changed (new words, a place now known), the last
            # one was answered or expired, at most ASK_TRIES times
            if int(a0.get("tries") or 1) >= ASK_TRIES or now - float(a0.get("t") or 0) < ASK_DEDUP_S:
                continue
            if a0.get("fp") == p.get("fp") and a0.get("place") == _place(p):
                continue
        if p.get("src") == "lead" and leads is not None and eligible(p, leads, now)[0] is False:
            continue                                       # an expired / solved / refused request is not researched
        if p.get("src") == "fb" and not path and eligible(p, None, now)[0] is False:
            continue
        if p["side"] == "demand" and (p.get("fresh") or "") not in RESEARCH_FRESH:
            continue                                       # a stale request is not worth a teammate's search
        r = p.get("read") or {}
        if r.get("remote") not in ("yes", "unknown") and not r.get("country"):
            continue                                       # a local need with no known place: nobody could search for it
        # 12-24 (ChatGPT 20:14, 2 buyer asks waited 279 min): "remote unknown" with no place is not a local need - the
        # reader just could not tell. Those were dropped here every round (a Zoho set-up, a serial-display design). They are
        # searched as work at a distance (Dot, online); a provider who needs to be on site says so in the answer.
        key = "%s|%s|%s|%s" % (p["side"], str(r.get("sector") or "").lower(), r.get("country") or "", str(r.get("city") or "").lower())
        if now - float((d["asks"].get(key) or {}).get("t") or 0) < ASK_DEDUP_S:
            continue
        cand.append((p, key, lm.get("missing") or ""))
    cand.sort(key=lambda x: (x[0]["side"] != "demand", FRESH_RANK.get(x[0].get("fresh") or "", 3), not x[0].get("verified")))
    out = []
    for p, key, missing in cand:
        # 12-24 (final remediation, buyer first): every buyer still open enough to research (RESEARCH_FRESH, checked above)
        # gets the full ceiling - a flexible open request (the Zoho set-up) was capped at ASK_BASE while verified providers'
        # asks used the full one
        good = p["side"] == "demand" or bool(p.get("verified"))
        if sent_today + len(out) >= (ASK_MAX if good else ASK_BASE):
            continue
        if key in {k for _, k in out}:
            continue
        r = p.get("read") or {}
        local = r.get("remote") != "yes" and not (r.get("remote") == "unknown" and not r.get("country"))
        to = "muse" if (local or p.get("where") in ("facebook", "radar")) else "dot"
        if open_by.get(to, 0) >= ASK_OPEN_PER_MATE:
            continue                                       # she still has this many of his requests open
        want = "providers" if p["side"] == "demand" else "customers (open public requests)"
        subj = "FIND %s: %s - %s" % (want.split(" ")[0].upper(), r.get("service") or "?", _place(p))
        body = ("Matchmaking (owner 12-22: Kino connects both sides of every market). %s %s, %s.\nWhat I need: %s for this, "
                "%s; urgency %s%s.\nThe %s: %s\n%s\n%s" % (
                    "A customer needs" if p["side"] == "demand" else "A provider offers", r.get("service") or "?", _place(p),
                    want, "near " + _place(p) if local else "anywhere (work at a distance)", r.get("urgency") or "?",
                    (", budget %s %s" % (r.get("amount"), r.get("currency"))) if r.get("amount") else "",
                    "request" if p["side"] == "demand" else "offer", _pub_url(p) or p.get("who"),
                    ("My own idea of where to look: " + missing) if missing else "", ASK_SYS_NOTE)
                + ("\nProviders I can work with: they take customers on my Free plan (no subscription; any success fee only "
                   "on a completed booking and only if they agree it in writing), and they show a public way to ask for work "
                   "(a contact email or booking page that invites enquiries). Several good ones is better than one."
                   if p["side"] == "demand" else ""))
        # 12-24 (Muse: Hair Tendance asked at 19:20 and again at 19:30; ChatGPT: never lose one either): the ask record and
        # its outbox entry are written together, WITH the final message id, before sending. A crash anywhere after that is
        # reconciled by outbox_round: on file -> accepted, not on file -> resent with the same id. Never twice, never lost.
        mid0, e0 = _out_new(to, subj, body, _pub_url(p) or None, now, "ask", key=key)

        def f(dd, p=p, key=key, to=to, mid=mid0, e=e0):
            dd["asks"][key] = {"t": now, "to": to, "msg": mid, "profile": p["id"], "state": "pending"}
            dd["outbox"][mid] = e
            if p["id"] in dd["profiles"]:
                tries = int((dd["profiles"][p["id"]].get("asked") or {}).get("tries") or 0) + 1
                dd["profiles"][p["id"]]["asked"] = {"t": now, "to": to, "msg": mid, "tries": tries, "fp": p.get("fp"),
                                                    "place": _place(p)}
        _mut(f, path)
        st = _out_attempt(mid0, e0, now, path, post, accepted)
        open_by[to] = open_by.get(to, 0) + 1
        if st != "accepted":
            _log("ASK %s: not delivered yet (%s) - kept in the outbox, retried with the same id %s" % (p["id"], st, mid0))
            continue
        out.append((p["id"], key))
        _log("ASK %s %s -> %s %s" % (p["side"], (r.get("service") or "")[:50], to, (load(path)["asks"].get(key) or {}).get("msg")))
    return out


DOOR_ASK_MAX = 6                 # 12-23 b (owner pt 5): contact checks a day for providers of requests in progress
DOOR_DEDUP_S = 72 * 3600


def door_round(now, path=None, post=None, live=None, suppliers=None, accepted=None):
    """owner pt 5 ("expand permitted provider contact routes through Muse and Dot where supported and appropriate. Do not
    treat email as the only possible contact channel"): a provider matched to a request IN PROGRESS with no permitted door
    -> one contact_discovery request to a teammate (both declare it): the channel THAT BUSINESS ITSELF invites for new
    work (own-site email, contact or booking page, a booking platform's messages, its Facebook page), quoted and linked.
    What comes back is only a claim: his own page check (kino_suppliers.verify_one) must confirm it before any door opens.
    Bounded (DOOR_ASK_MAX a day, one per provider per 72 h, the teammates' open-request limit). -> [(supplier, teammate)]"""
    try:
        outbox_round(now, path, post, accepted)
    except Exception as e:
        _log("outbox round failed: %s" % str(e)[:150])
    d = load(path)
    if live is None:
        live = committed_ids(d, now) if path is None else set()
    if suppliers is None:
        try:
            import kino_suppliers as KS
            suppliers = KS.load()["suppliers"]
        except Exception:
            suppliers = {}
    asked = [a for k, a in d["asks"].items() if k.startswith("door|")]
    left = DOOR_ASK_MAX - sum(1 for a in asked if now - float(a.get("t") or 0) < 86400)
    open_by = {}
    for a in d["asks"].values():
        if not a.get("answered") and now - float(a.get("t") or 0) < ASK_DEDUP_S:
            open_by[a.get("to")] = open_by.get(a.get("to"), 0) + 1
    P, out, seen, _L = d["profiles"], [], set(), None
    # 12-26 (first-contact speed): the day's few contact checks go to hot / warm requests first, then the newest
    for m in sorted(d["matches"].values(), key=lambda m: (not is_hot(P.get(m.get("demand")) or {}, now),
                                                          not _warm_window(P.get(m.get("demand")) or {}, now),
                                                          -float(m.get("found") or 0))):
        if left <= 0:
            break
        if m.get("cancelled") or m.get("demand") not in live:
            continue
        sp, dm = P.get(m.get("supply")) or {}, P.get(m.get("demand")) or {}
        if sp.get("src") != "registry" or sp["id"] in seen or door(sp) is not None:
            continue
        if dm.get("src") == "lead":
            if _L is None:
                try:
                    import kino_demand as KD
                    _L = KD._j(None).get("leads") or {}
                except Exception:
                    _L = {}
            if parked(dm, None, _L):
                continue                                   # 12-24: no provider research for a parked (platform-only) request
        sid = str(sp.get("url") or "")[len("supplier:"):]
        sup = suppliers.get(sid) or {}
        if (sup.get("consent") or {}).get("state") == "yes":
            continue                                       # 12-24: their own channel is known (their yes) - no door research
        web = str(sup.get("website") or "")
        key = "door|" + sid
        if not web.startswith(("http://", "https://")) or now - float((d["asks"].get(key) or {}).get("t") or 0) < DOOR_DEDUP_S:
            continue
        seen.add(sp["id"])
        to = min(("muse", "dot"), key=lambda a: open_by.get(a, 0))
        if open_by.get(to, 0) >= ASK_OPEN_PER_MATE:
            continue
        r = dm.get("read") or {}
        subj = "CONTACT CHECK (contact_discovery): %s" % str(sup.get("name") or sid)[:80]
        body = ("A provider I matched to a request in progress has no way of contact I may use yet.\nBusiness: %s - %s\n"
                "The request: %s, %s (urgency %s).\nWhat I need: the channel THIS BUSINESS ITSELF invites for new client "
                "or partner enquiries - an email printed on its own site or official listing, a contact or booking page, a "
                "booking platform's messages, its business Facebook page - with the link and the words that invite it. "
                "Answer with the business as a counterpart (name, website, contact {channel, detail, url}).\nNothing is "
                "sent to them by you; I check their page myself before any first message.\n%s" % (
                    sup.get("name") or sid, web, r.get("service") or "?", _place(dm), r.get("urgency") or "?", ASK_SYS_NOTE))
        mid0, e0 = _out_new(to, subj, body, web, now, "door", key=key)    # durable outbox (see ask_round)

        def f(dd, key=key, to=to, mid=mid0, e=e0, pid_=sp["id"], sid=sid, web=web):
            dd["asks"][key] = {"t": now, "to": to, "msg": mid, "profile": pid_, "door": sid, "website": web,
                               "state": "pending"}
            dd["outbox"][mid] = e
        _mut(f, path)
        st = _out_attempt(mid0, e0, now, path, post, accepted)
        open_by[to] = open_by.get(to, 0) + 1
        left -= 1
        if st != "accepted":
            _log("DOOR ASK %s: not delivered yet (%s) - kept in the outbox, same id %s" % (sid, st, mid0))
            continue
        out.append((sid, to))
        _log("DOOR ASK %s -> %s %s" % (sid, to, (load(path)["asks"].get(key) or {}).get("msg")))
    return out


def _post(to, subject, body, lead_id, now, mid=None, kind="research_request", reply_to=None, priority="high", expires_h=48,
          note="coordination: kino matchmaking research request"):
    """one team message on the Bridge (the Team API serves it from there). 12-24 durable outbox: a given id is stable - the
    file is created exclusively, so sending the same id again never makes a second copy (it is already accepted)."""
    import kino_coordination as KCo
    m = KCo.new_msg(to, kind, subject, body, lead_id=lead_id, priority=priority, expires_h=expires_h, reply_to=reply_to,
                    now=now)
    if mid:
        m["id"] = mid
    try:
        rel, fresh = KCo.write_files([m]), True
    except FileExistsError:
        rel, fresh = ["%s/messages/%s/%s.json" % (KCo.ROOT, KCo.ME, m["id"])], False
        _log("OUTBOX %s was already on file (accepted before) - not written twice" % m["id"])
    if not KCo.commit_push(rel, note):
        # 12-24 execution audit (watch: one Juvisy request was asked of Muse 33 times in 1h44 while the Bridge push failed):
        # the file is written - the Team API serves it at once and the next push carries it (stranded files). Written =
        # sent; raising here made every round write the same request again.
        _log("ASK %s: Git push failed, the request stays on file (Team API serves it, next push carries it)" % m["id"])
    try:
        if to == "dot" and fresh:
            KCo.doorbell([m])
    except Exception:
        pass
    return m["id"]


# --------------------------------------------------------------------------------------------- durable team outbox
# 12-24 (ChatGPT after b0f32ded: reserving before sending prevents duplicates but may lose an ask on a crash). Every team
# message these rounds send is first written to the store's outbox WITH its final id, in the same write as its ask
# record; then sent. States: pending -> accepted (its file is on the Bridge, the Team API serves it) -> processed (the
# teammate acknowledged it on the Team API, or answered). A pending entry is reconciled each round: found on file ->
# accepted, never resent; not on file -> resent with the SAME id (exclusive create = no second copy), backoff doubling
# from 1 min to 1 h; after OUT_TRIES failures -> dead, logged and told to the owner. Only internal team messages go
# through here - an outside customer message is never resent by this.
OUT_TRIES = 5
OUT_BACKOFF_S = 60
OUT_CLAIM_S = 300
OUT_KEEP_S = 7 * 86400


def _out_file(mid, repo=None):
    import kino_coordination as KCo
    return os.path.join(repo or KCo._bridge(), KCo.ROOT, "messages", KCo.ME, str(mid) + ".json")


def _accepted(mid):
    try:
        return bool(mid) and os.path.exists(_out_file(mid))
    except Exception:
        return False


def _receipt(mid):
    """processed: the time a teammate confirmed receipt on the Team API, or None"""
    try:
        import kino_team_api as KT
        c = KT._db()
        try:
            r = c.execute("SELECT MIN(t) FROM deliveries WHERE msg_id=?", (str(mid),)).fetchone()
        finally:
            c.close()
        return float(r[0]) if r and r[0] else None
    except Exception:
        return None


def _out_new(to, subject, body, lead, now, purpose, key=None, kind="research_request", reply_to=None, priority="high",
             expires_h=48):
    """-> (stable id, outbox entry) - nothing is written yet"""
    import kino_coordination as KCo
    mid = KCo.new_msg(to, "question", "", "", now=now)["id"]
    return mid, {"to": to, "subject": subject, "body": body, "lead": lead, "t": now, "purpose": purpose, "key": key,
                 "kind": kind, "reply_to": reply_to, "priority": priority, "expires_h": expires_h, "state": "pending",
                 "tries": 0, "next": now}


def _out_send(mid, e, post=None):
    if post is not None:                                   # a test transport
        return post(e["to"], e["subject"], e["body"], e.get("lead"), e["t"]) or mid
    return _post(e["to"], e["subject"], e["body"], e.get("lead"), e["t"], mid=mid, kind=e.get("kind") or "research_request",
                 reply_to=e.get("reply_to"), priority=e.get("priority") or "high", expires_h=e.get("expires_h"),
                 note="coordination: kino %s (outbox)" % (e.get("purpose") or "message"))


def _out_done(dd, mid, got, now):
    e = dd["outbox"].get(mid)
    if not e:
        return
    e.update(state="accepted", accepted=now, msg=got)
    a = dd["asks"].get(e.get("key") or "")
    if a and a.get("msg") == mid:
        a["msg"], a["accepted"] = got, now
        a.pop("state", None)
        pr = (dd["profiles"].get(a.get("profile") or "") or {}).get("asked")
        if isinstance(pr, dict) and pr.get("msg") == mid:
            pr["msg"] = got


def _out_fail(dd, mid, err, now):
    e = dd["outbox"].get(mid)
    if not e:
        return None
    e["tries"] = int(e.get("tries") or 0) + 1
    e["error"] = str(err)[:200]
    if e["tries"] >= OUT_TRIES:
        e.update(state="dead", dead=now)
        a = dd["asks"].get(e.get("key") or "")
        if a and a.get("msg") == mid:
            a["state"] = "dead"
    else:
        e["next"] = now + min(3600, OUT_BACKOFF_S * 2 ** e["tries"])
    return e["state"]


def _out_dead(mid, e, path):
    line = ("A team message could not be delivered after %d tries: to %s, %s (%s). Nothing outside was sent; it waits "
            "for you or Claude." % (OUT_TRIES, e.get("to"), str(e.get("subject") or "")[:90], str(e.get("error") or "")[:90]))
    _log("OUTBOX DEAD %s: %s" % (mid, line))
    if path is None:
        try:
            import kino_pay as KPay
            KPay._owner_note(line)
        except Exception:
            pass


def _out_attempt(mid, e, now, path=None, post=None, accepted=None):
    """one send of a pending entry -> "accepted" | "pending" | "dead" """
    acc = accepted or (_accepted if path is None else (lambda m: False))
    try:
        got = _out_send(mid, e, post)
    except Exception as ex:
        if acc(mid):                      # the server took it, the answer was lost: accepted, not failed
            _mut(lambda dd: _out_done(dd, mid, mid, now), path)
            _log("OUTBOX %s: the send raised (%s) but it is on file - accepted" % (mid, str(ex)[:100]))
            return "accepted"
        st = _mut(lambda dd: _out_fail(dd, mid, ex, now), path)
        _log("OUTBOX %s send failed (%s) -> %s" % (mid, str(ex)[:120], st))
        if st == "dead":
            _out_dead(mid, e, path)
        return st or "pending"
    _mut(lambda dd: _out_done(dd, mid, got, now), path)
    return "accepted"


def outbox_round(now, path=None, post=None, accepted=None, receipt=None):
    """restart reconciliation + bounded retry of pending team messages, and processed receipts -> [(id, outcome)]"""
    acc = accepted or (_accepted if path is None else (lambda m: False))
    rec = receipt or (_receipt if path is None else (lambda m: None))
    out = []
    for mid, e in list(load(path)["outbox"].items()):
        if e.get("state") == "accepted" and not e.get("processed"):
            t = rec(mid if not e.get("msg") else e["msg"])
            if t:
                _mut(lambda dd, mid=mid, t=t: (dd["outbox"].get(mid) or {}).__setitem__("processed", t), path)
                out.append((mid, "processed"))
            continue
        if e.get("state") != "pending" or now < float(e.get("next") or 0):
            continue

        def claim(dd, mid=mid):                # one worker per entry: a concurrent round skips it for OUT_CLAIM_S
            x = dd["outbox"].get(mid)
            if not x or x.get("state") != "pending" or now < float(x.get("next") or 0):
                return None
            x["next"] = now + OUT_CLAIM_S
            return dict(x)
        x = _mut(claim, path)
        if not x:
            continue
        if acc(mid):
            _mut(lambda dd, mid=mid: _out_done(dd, mid, mid, now), path)
            _log("OUTBOX %s found on file (accepted before a crash) - recorded, not resent" % mid)
            out.append((mid, "reconciled"))
            continue
        st = _out_attempt(mid, x, now, path, post, accepted)
        _log("OUTBOX %s retry (%s, try %d) -> %s" % (mid, x.get("purpose"), int(x.get("tries") or 0) + 1, st))
        out.append((mid, st))

    def prune(dd):
        for k in [k for k, x in dd["outbox"].items() if x.get("state") == "accepted"
                  and now - float(x.get("accepted") or 0) > OUT_KEEP_S]:
            dd["outbox"].pop(k, None)
    _mut(prune, path)
    return out


def _out_go(to, subject, body, lead, now, purpose, path=None, **kw):
    """a one-off team message through the outbox (live store) -> its id"""
    mid, e = _out_new(to, subject, body, lead, now, purpose, **kw)
    _mut(lambda dd: dd["outbox"].__setitem__(mid, e), path)
    _out_attempt(mid, e, now, path)
    return mid


# --------------------------------------------------------------------------------------------- research answers (owner pt 8)
ANSWER_SYS = (
    "You are Kino, a commercial intermediary. You asked a teammate to research one side of a match; read their answer. Answer "
    "JSON only: {\"request_open\": \"yes\"|\"no\"|\"unknown\" (is the original request or offer still open, by what they "
    "checked), \"counterparts\": [{\"name\": \"\", \"website\": \"their own site or public page URL, from the answer only\", "
    "\"services\": \"\", \"coverage\": \"place / remote\", \"contact\": \"the route the source itself publishes\", "
    "\"price\": \"\", \"availability\": \"\", \"request\": \"when they are CUSTOMERS: their request, copied exactly\", \"posted\": \"when "
    "they are customers: the date the request was published, as the answer gives it\"}] (only ones the answer names with a "
    "public URL; for customers, website = the URL of their public request), \"next\": \"your next "
    "permitted step, one line\", \"channels\": [when you asked how to reach ONE business: every public business channel "
    "the answer names for THAT business - {\"channel\": \"email|form|phone|whatsapp|facebook_page|booking\", \"detail\": \"exactly "
    "as written in the answer\", \"url\": \"the page that prints it, from the answer\"}]}. Never invent a URL or contact "
    "that is not in the answer.")


def _answers(asks, repo=None):
    """teammates' messages that answer his research requests (reply_to = his request id) -> list of (msg, ask key)"""
    import glob
    import kino_coordination as KCo
    repo = repo or KCo._bridge()
    by_msg = {a.get("msg"): k for k, a in asks.items() if a.get("msg") and not a.get("answered")}
    out = []
    for mate in ("muse", "dot"):
        for fp in sorted(glob.glob(os.path.join(repo, KCo.ROOT, "messages", mate, "*.json"))):
            try:
                m = json.load(open(fp, encoding="utf-8"))
            except Exception:
                continue
            if m.get("from") == mate and m.get("reply_to") in by_msg:
                out.append((m, by_msg[m["reply_to"]]))
    return out


FOUND_LEADS = os.path.join(HERE, "kino_match_found_leads.json")   # customers teammates found for providers (lead intake reads it)


def found_lead(x, now, path=None):
    fp = FOUND_LEADS if path is None else path + ".found.json"
    try:
        d = json.load(open(fp, encoding="utf-8"))
    except Exception:
        d = {"leads": []}
    if any(y.get("source_url") == x["source_url"] for y in d["leads"]):
        return False
    d["leads"] = (d["leads"] + [dict(x, found_at=now)])[-300:]
    with open(fp + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(fp + ".tmp", fp)
    return True


def answers_round(now, path=None, ask=None, repo=None, add_supplier=None, found=None):
    """a teammate answered -> his model reads it -> the request is closed if it is no longer open, every named counterpart with a
    public page goes to his supplier registry (his own check verifies it there, then it is read and matched like any
    provider), and the profile is matched again. -> answers handled"""
    d = load(path)
    got = found if found is not None else _answers(d["asks"], repo)
    n = 0
    for m, key in got[:4]:
        a = d["asks"].get(key) or {}
        prof = d["profiles"].get(a.get("profile")) or {}
        t0 = time.time()
        _spend(1, now, path)
        try:
            res = (ask or _ask)(ANSWER_SYS, "YOUR REQUEST WAS ABOUT: %s\n\nTHEIR ANSWER (%s, %s): %s\n%s\nEVIDENCE: %s" % (
                _line(prof) if prof else key, m.get("from"), m.get("type"), m.get("subject"), str(m.get("body") or "")[:3000],
                json.dumps(m.get("evidence") or [], ensure_ascii=False)[:1500]))
        except Exception as e:
            _log("ANSWER read failed: %s" % str(e)[:150])
            res = None
        if not res and ask is None and _refused(t0):
            _spend(-1, now, path)
            break
        if not isinstance(res, dict):
            continue
        added = 0
        if a.get("door"):
            # pt 5: the provider's own invited channel, as a teammate found it -> a CLAIM on its registry record, read again
            # at source by his own check (kino_suppliers marks it for a new look); never a door by itself
            host = urllib.parse.urlparse(str(a.get("website") or "")).netloc.lower().removeprefix("www.")
            # 12-23 eve (owner: channel-independent): every channel the answer names for THIS business, as words the
            # answer itself carries - a claim his own check reads again at source (kino_suppliers keeps them all)
            raw = json.dumps(m, ensure_ascii=False).lower()
            chs = [dict(channel=str(c.get("channel") or "")[:16], detail=str(c.get("detail") or "")[:200],
                        url=str(c.get("url") or "")[:300]) for c in (res.get("channels") or [])[:6] if isinstance(c, dict)
                   and (str(c.get("detail") or "").lower() in raw if c.get("detail") else str(c.get("url") or "").lower() in raw)
                   and (c.get("detail") or c.get("url"))]
            if chs:
                rec = {"name": prof.get("who"), "website": a.get("website"), "contact": chs[0], "contacts": chs,
                       "notes": "contact check answered by %s" % m.get("from")}
                try:
                    (add_supplier or (lambda r, by: __import__("kino_suppliers").add(r, by=by, now=now)))(rec, m.get("from"))
                    added += len(chs)
                except Exception as e:
                    _log("DOOR answer add failed: %s" % str(e)[:120])
            for c in ([] if chs else (res.get("counterparts") or [])[:3]):   # one claim per teammate: the full list wins
                w = str((c or {}).get("website") or a.get("website") or "")
                ct = (c or {}).get("contact")
                ch = urllib.parse.urlparse(w).netloc.lower().removeprefix("www.")
                if not isinstance(ct, dict) or (host and ch and ch != host and not str(ct.get("url") or "") in
                                                json.dumps(m, ensure_ascii=False)):
                    continue
                rec = {"name": c.get("name") or prof.get("who"), "website": a.get("website"), "contact": ct,
                       "notes": "contact check answered by %s" % m.get("from")}
                try:
                    (add_supplier or (lambda r, by: __import__("kino_suppliers").add(r, by=by, now=now)))(rec, m.get("from"))
                    added += 1
                except Exception as e:
                    _log("DOOR answer add failed: %s" % str(e)[:120])
        elif prof.get("side") == "demand":
            for c in (res.get("counterparts") or [])[:5]:
                w = str((c or {}).get("website") or "")
                if not w.startswith(("http://", "https://")) or w not in json.dumps(m, ensure_ascii=False):
                    continue                               # a URL the answer itself does not carry is never used
                rec = {"name": c.get("name"), "website": w, "services": c.get("services"), "coverage": c.get("coverage"),
                       "contact": c.get("contact"), "availability": c.get("availability"), "lead_id": prof.get("url"),
                       "notes": "found for a match on request; price seen: %s" % str(c.get("price") or "")[:80]}
                try:
                    if add_supplier:
                        add_supplier(rec, m.get("from"))
                    else:
                        import kino_suppliers as KS
                        KS.add(rec, by=m.get("from"), now=now)
                    added += 1
                except Exception as e:
                    _log("ANSWER supplier add failed: %s" % str(e)[:120])
        if prof.get("side") == "supply" and not a.get("door"):
            # owner 12-22 night pt 3: customers a teammate found FOR a provider -> his normal lead intake (kino_partner_leads
            # reads this file like the teammates' radars): his own reading + context check decide, then they are matched
            for c in (res.get("counterparts") or [])[:5]:
                w = str((c or {}).get("website") or "")
                q = str((c or {}).get("request") or "").strip()
                if not w.startswith(("http://", "https://")) or w not in json.dumps(m, ensure_ascii=False) or not q:
                    continue
                try:
                    found_lead({"source_url": w, "exact_request": q, "requester": c.get("name") or "",
                                "permitted_contact": c.get("contact") or "", "published_at": c.get("posted") or "",
                                "for_provider": prof.get("url"), "by": m.get("from"), "msg": m.get("id")}, now, path)
                    added += 1
                except Exception as e:
                    _log("ANSWER customer add failed: %s" % str(e)[:120])
        closed = res.get("request_open") == "no"

        def f(dd, key=key, m=m, res=res, added=added, closed=closed, pid_=a.get("profile")):
            x = dd["asks"].get(key)
            if x is not None:
                x.update(answered=now, answer=m.get("id"), by=m.get("from"), found=added, open=res.get("request_open"),
                         next=str(res.get("next") or "")[:200])
            o = dd["profiles"].get(pid_)
            if o is not None:
                if closed:
                    o["closed"] = {"t": now, "why": "%s checked: no longer open" % m.get("from"), "msg": m.get("id")}
                elif added:
                    o.pop("matched_at", None)              # matched again once the new providers are verified and read
        _mut(f, path)
        n += 1
        _log("ANSWER %s from %s: open=%s, %d counterpart(s) to verify | %s" % (key, m.get("from"), res.get("request_open"),
                                                                             added, str(res.get("next") or "")[:120]))
    return n


# --------------------------------------------------------------------------------------------- the sending gate (owner 12-22 night)
def _value_at_send(m, P, matches, leads, now, path=None, sup_reg=None, deals=None):
    """12-25 21:18 (ChatGPT HOT checkpoint: "queued pairs re-score at send time with corrected provenance"): an offer made
    before a scoring fix is scored again at the moment its letter leaves, with today's provenance. Parked now -> not sent
    (parked, never deleted - the offer round looks again). The score cannot run -> not sent now (fail closed, retried).
    A provider who already said yes, or the customer's own mandated provider, is never stopped by the value gate (same
    exemptions as the offer round). -> "" or why not."""
    dem, sup = P.get(m.get("demand")) or {}, P.get(m.get("supply")) or {}
    if m.get("after_provider") or (dem.get("mandate") or {}).get("provider") == sup.get("id"):
        return ""
    try:
        import kino_value as KV
        if sup_reg is None:
            try:
                import kino_suppliers as KS
                sup_reg = KS.load()["suppliers"] if path is None else {}
            except Exception:
                sup_reg = {}
        if deals is None:
            try:
                import kino_brokerage as KB
                deals = KB.load()["deals"] if path is None else {}
            except Exception:
                deals = {}
        v = KV.score(m, dem, sup, matches, leads, sup_reg, now, profiles=P, deals=deals)
    except Exception as e:
        _log("VALUE-AT-SEND %s failed: %s - not sent now" % (m.get("id"), str(e)[:120]))
        return "the added-value check could not run at sending (%s) - not sent now, it is retried" % type(e).__name__
    if v.get("park"):
        _log("VALUE-AT-SEND %s parked: %s" % (m.get("id"), str(v["park"])[:160]))
        return "added value at sending: " + str(v["park"])[:200]
    return ""


def send_block(url=None, addr=None, now=None, path=None, leads=None, bound=False):
    """every matchmaking message - public comment (url) or email (addr) - is checked HERE, at the moment it leaves: the offer
    still stands and both sides are still eligible. -> "" (may go, or not a matchmaking contact) or why not. Once they have
    answered him it is a conversation, not a cold contact - except a blocked source, which stays blocked in every case.
    bound = the caller knows this message is a matchmaking one: an unreadable register is then 'not known', never 'allowed'."""
    now = now or time.time()
    if url and source_blocked(url):
        return source_blocked(url)
    if url and url.startswith(("at://", "http")) and not url.startswith("http://127."):
        try:                                               # 12-26: the source register at sending (revoked / read-only)
            import kino_source_registry as SR
            _sid = SR.resolve({"url": url})
            if _sid != "unregistered":
                _rg = SR.contact_block({"url": url, "source_id": _sid})
                if _rg:
                    return "source register: " + _rg
        except Exception as e:
            if bound:
                return "the source register could not be checked (%s) - not sent now, it is retried" % type(e).__name__
    d = None
    for _i in range(3):
        try:
            d = load(path)
            break
        except Exception:
            time.sleep(0.3 * (_i + 1))
    if d is None:
        return "the match register could not be read - not sent now, it is retried" if bound else ""
    P = d["profiles"]
    a = str(addr or "").strip().lower()
    if a:                                                  # 12-24: a contact taken from a blocked-source record, whatever stage
        for _p in P.values():
            if (a == str(_p.get("contact") or "").strip().lower() or a in [str(c).lower() for c in (_p.get("contacts") or [])]) \
                    and (source_blocked(_p) or (_p.get("closed") or {}).get("source_blocked")):
                return source_blocked(_p) or str(_p["closed"].get("why") or "source blocked")
    rel = []
    # 12-22 night (owner pt 3): a match retired by the re-judging leaves d["matches"] - a draft already written for it must
    # still meet this gate, as a cancelled offer (else it would pass as "not a matchmaking contact")
    _ret = [dict(m, cancelled=m.get("cancelled") or {"why": "retired: re-judged under the evidence rule"})
            for m in (d.get("retired") or {}).values()]
    for m in list(d["matches"].values()) + _ret:
        if not m.get("offered") or m.get("replied"):
            continue
        if (m.get("cancelled") or {}).get("own"):
            continue                                       # 12-23: he does that job himself - his own offer has its own gates
        t = P.get(m["demand"] if m.get("to") == "customer" else m["supply"]) or {}
        if url and t.get("url") == url:
            rel.append((m, t))
        elif a and m.get("channel") == "email":
            c = str(m.get("contact") or "").lower()
            if not c:
                try:
                    dr = door(t, leads)
                    c = str(dr[1] if dr else "").lower()
                except Exception:
                    c = ""
            if c and a in c:
                rel.append((m, t))
    # 12-23 (fast machine pt 4): an early first contact (no provider yet) meets the same gate as an introduction
    early = [t for t in P.values() if t.get("early") and t.get("side") == "demand"
             and ((url and t.get("url") == url) or (a and (t["early"].get("channel") == "email")
                                                    and a in str(t["early"].get("contact") or "").lower()))]
    if not rel and not early:
        return ""
    if leads is None:
        import kino_demand as KD
        leads = KD._j(None).get("leads") or {}
    why = live_why = ""
    for t in early:
        lr = (leads or {}).get(t.get("url")) or {}
        try:
            import kino_source_registry as SR
            _st = SR.stopped(dict(lr, url=t.get("url"), where=lr.get("where") or t.get("where")))
        except Exception as e:
            _st = "the source register could not be checked (%s)" % type(e).__name__
        if _st:
            return "source register: " + _st               # 12-26: revoked / blocked = nothing goes out, answered or not
        if lr.get("answered") and float(lr["answered"]) >= float(t["early"].get("t") or 0):
            return ""                                      # they answered him: a conversation, not a cold contact
        ok, w = eligible(t, leads, now)
        if ok is True:
            return ""
        live_why = live_why or "the customer is not eligible now (%s)" % (w or "not checked yet")
    for m, t in rel:
        if m.get("cancelled"):
            why = why or "this matchmaking offer was cancelled (%s)" % str((m["cancelled"] or {}).get("why") or "")[:100]
            continue
        bad = ""
        for side in (P.get(m["demand"]), P.get(m["supply"])):
            ok, w = eligible(side, leads, now) if side else (False, "gone")
            if ok is not True:
                bad = "the %s side is not eligible now (%s)" % ((side or {}).get("side") or "?", w or "not checked yet")
                break
        if not bad:
            bad = _value_at_send(m, P, d["matches"], leads, now, path)
        if not bad:
            return ""                                      # one standing, eligible offer is enough
        live_why = live_why or bad
    return live_why or why                                 # 12-23: the standing offer's reason says more than an old one's


def requalify(now, path=None, opps=None, cancel=None):
    """owner 12-22 night: "re-evaluate existing matches against the new quality and evidence requirements; don't grandfather
    weak matches". A match with no shown capability that has not been sent is retired (kept in "retired" for the record),
    its queued agenda item cancelled, and both people matched again under today's rules. -> retired ids"""
    d = load(path)
    weak = [m for m in d["matches"].values() if not str((m.get("evidence") or {}).get("capability") or "").strip()
            and not (m.get("sent") or m.get("pursued"))]
    if not weak:
        return []
    if opps is None:
        try:
            import kino_income as KI
            opps = json.load(open(KI.STORE, encoding="utf-8"))["opps"]
        except Exception:
            opps = {}
    live = []
    for m in weak:
        oid = m.get("agenda")
        if oid and str(((opps or {}).get(oid) or {}).get("status") or "") in ("lead_act", "lead_hold_match"):
            # only when no other (evidenced or sent) match still stands on that same agenda item
            if not any(x.get("agenda") == oid and x not in weak for x in d["matches"].values()):
                live.append((oid, "re-judged under the evidence rule (no capability shown)"))
    if live:
        if cancel:
            cancel(live)
        else:
            import kino_income as KI

            def g(dd):
                for oid, why in live:
                    oo = dd["opps"].get(oid)
                    if oo and oo.get("status") in ("lead_act", "lead_hold_match"):
                        oo["status"] = "lead_skip"
                        oo.setdefault("extra", {})["skip_why"] = "matchmaking %s: %s" % (
                            time.strftime("%m-%d %H:%M", time.gmtime(now)), why)
            KI._mut(g)
    ids = [m["id"] for m in weak]

    def f(dd):
        dd.setdefault("retired", {})
        for k in ids:
            m = dd["matches"].pop(k, None)
            if not m:
                continue
            dd["retired"][k] = dict(m, retired={"t": now, "why": "no capability evidence - re-judged"})
            for pid_ in (m.get("demand"), m.get("supply")):
                if pid_ in dd["profiles"]:
                    dd["profiles"][pid_].pop("matched_at", None)
    _mut(f, path)
    _log("REQUALIFY retired %d weak match(es), %d agenda item(s) cancelled; both sides matched again" % (len(ids), len(live)))
    return ids


# --------------------------------------------------------------------------------------------- reconcile (owner pt 7)
def reconcile(now, path=None, opps=None, leads=None, cancel=None, ctx_brain=None, context=None):
    """match items queued on his agenda, not acted on yet: still allowed? A public pitch to a provider, or a side that is no
    longer eligible (expired, solved, closed, refused) -> the item is cancelled (lead_skip, kept as cancelled - it gives its
    place back and can never be released by a restart: only lead_hold_match items are ever released). -> cancelled ids"""
    if opps is None:
        try:
            import kino_income as KI
            opps = json.load(open(KI.STORE, encoding="utf-8"))["opps"]
        except Exception:
            return []
    live_leads = leads is None
    if leads is None:
        import kino_demand as KD
        leads = KD._j(None).get("leads") or {}
    d = load(path)
    P = d["profiles"]
    out, need_ctx = [], []
    for m in d["matches"].values():
        o = (opps or {}).get(m.get("agenda") or "") or {}
        st = str(o.get("status") or "")
        if m.get("offered") and not m.get("cancelled"):
            # 12-23 (owner pt 2): offers queued - or already sent - before the privacy check existed never bypass it
            pv = next(((sd, sd.get("privacy_why")) for sd in (P.get(m["demand"]), P.get(m["supply"]))
                       if sd and (sd.get("privacy") == "refuse" or sd.get("state") == "refused_privacy")), None)
            if pv:
                out.append((m["id"], m.get("agenda"), "no longer eligible (%s): privacy refused: %s" % (
                    pv[0].get("side"), str(pv[1] or "")[:120]), st in ("lead_act", "lead_hold_match")))
                continue
        if not m.get("offered") or m.get("sent") or m.get("pursued") or m.get("cancelled"):
            continue
        why = None
        if st in ("lead_act", "lead_hold_match"):
            for side in (P.get(m["demand"]), P.get(m["supply"])):
                if side:
                    ok, w = eligible(side, leads, now)
                    if ok is None and side.get("privacy") == "ok" and side not in need_ctx and len(need_ctx) < CTX_PER_ROUND:
                        need_ctx.append(side)          # queued before his check existed: checked now, judged next round
                    if ok is False:
                        why = "no longer eligible (%s): %s" % (side.get("side"), w)
                        break
        elif st in CANCELLED:
            why = "agenda item closed before any message (%s)" % st
        if why:
            out.append((m["id"], m.get("agenda"), why, st in ("lead_act", "lead_hold_match")))
    if need_ctx:
        check_requests(need_ctx, leads, now, ctx_brain, context, save=live_leads)
    if not out:
        return []
    live = [(oid, why) for _, oid, why, act in out if act and oid]
    if live:
        if cancel:
            cancel(live)
        else:
            import kino_income as KI

            def g(dd):
                for oid, why in live:
                    oo = dd["opps"].get(oid)
                    if oo and oo.get("status") in ("lead_act", "lead_hold_match"):
                        oo["status"] = "lead_skip"
                        oo.setdefault("extra", {})["skip_why"] = "matchmaking revalidation %s: %s" % (
                            time.strftime("%m-%d %H:%M", time.gmtime(now)), why)
            KI._mut(g)

    def f(dd):
        for mid, oid, why, _ in out:
            if mid in dd["matches"]:
                dd["matches"][mid]["cancelled"] = {"t": now, "why": why}
    _mut(f, path)
    for mid, oid, why, _ in out:
        _log("CANCEL %s (%s): %s" % (mid, oid, why))
    return [x[0] for x in out]


# --------------------------------------------------------------------------------------------- tracking + learning
def track(now, path=None, opps=None, deals=None, met=None, leads=None):
    """agenda + deal book -> each match's stage (sent = a message went out; replied; deal = opened in his book; settled =
    money confirmed)"""
    if met is None:
        try:
            import kino_friends as KFG
            met = {x.get("url"): x for x in (KFG._load().get("met") or []) if x.get("url")}
        except Exception:
            met = {}
    if leads is None:
        try:
            import kino_demand as KD
            leads = KD._j(None).get("leads") or {}
        except Exception:
            leads = {}
    if opps is None:
        try:
            import kino_income as KI
            opps = json.load(open(KI.STORE, encoding="utf-8"))["opps"]
        except Exception:
            opps = {}
    if deals is None:
        try:
            import kino_brokerage as KB
            deals = KB.load()["deals"]
        except Exception:
            deals = {}
    if path is None:
        try:                  # 12-23 b (owner pt 4): providers' success fees - Whop's confirmation settles the deal
            __import__("kino_brokerage").reconcile_provider_fees()
            __import__("kino_brokerage").reconcile_own_fees()      # 12-25: his own fee / pay-what-you-want, Whop-confirmed
            deals = __import__("kino_brokerage").load()["deals"]
        except Exception as e:
            _log("provider fees: %s" % str(e)[:150])
    d = load(path)
    P = d["profiles"]
    upd = {}
    claimed = {m.get("deal") for m in d["matches"].values() if m.get("deal") and not m.get("after_provider")}   # one deal belongs to one match only
    fbi = {}
    if path is None:
        try:
            import kino_fb as KF
            fbi = KF.load().get("intros") or {}
        except Exception:
            fbi = {}
    for k, m in sorted(d["matches"].items(), key=lambda kv: (not kv[1].get("offered"), kv[1].get("found") or 0)):
        if m.get("fb_intro") and not m.get("sent") and (fbi.get(k) or {}).get("sent"):
            upd[k] = {"sent": float(fbi[k]["sent"]), "pursued": float(fbi[k]["sent"])}   # Muse logged his post as sent
            continue
        if not m.get("agenda"):
            continue
        o = (opps or {}).get(m["agenda"]) or {}
        x = {}
        st = str(o.get("status") or "")
        tu = (P.get(m["demand"] if m.get("to") == "customer" else m["supply"]) or {}).get("url")
        if not m.get("sent") and m.get("offered"):
            # owner pt 9: SENT = a message actually went out - his letter (agenda applied) or his public comment under the
            # post (kino_friends met). Only the match his message was about (an attached option is not sent by it).
            if st in ("applied", "answered", "won", "done", "delivered", "paid"):
                x["sent"] = x["pursued"] = float(o.get("applied") or now)
            elif tu and tu in (met or {}):
                x["sent"] = x["pursued"] = float((met[tu] or {}).get("t") or now)
        sent = m.get("sent") or x.get("sent")
        if sent and not m.get("replied"):
            lr = (leads or {}).get(tu) or {}
            if st == "answered" or (lr.get("answered") and float(lr["answered"]) >= float(sent)):
                x["replied"] = float(lr.get("answered") or now)
        if st in CANCELLED and not m.get("lost") and not m.get("cancelled"):
            if sent:
                x["lost"] = now
            else:
                x["cancelled"] = {"t": now, "why": "agenda item %s before any message" % st}
        urls = {(P.get(m["demand"]) or {}).get("url"), (P.get(m["supply"]) or {}).get("url"), m["agenda"]} - {None}
        for dl in (deals or {}).values():
            mine = m.get("deal") == dl.get("id")
            if not mine and (m.get("deal") or dl.get("id") in claimed):
                continue
            if mine or any(u and u in str(dl.get("lead") or "") for u in urls):
                if not mine:
                    x["deal"] = dl["id"]
                    claimed.add(dl["id"])
                if (dl.get("steps") or {}).get("settled") and not m.get("settled"):
                    s = dl["steps"]["settled"]
                    x["settled"] = {"amount": s.get("amount"), "currency": s.get("currency"), "at": s.get("at") or now}
                elif not m.get("settled"):
                    # 12-22 night (audit gap 4): his fee paid through his Whop card link never wrote steps.settled -
                    # Whop's own record of the payment counts as money received
                    try:
                        wf = __import__("kino_brokerage").whop_fee(dl)
                        if float(wf.get("gross") or 0) > 0:
                            x["settled"] = {"amount": round(wf["gross"] - wf.get("refunded", 0), 2), "currency": wf.get("currency"),
                                            "at": now, "by": "whop"}
                    except Exception:
                        pass
                st_ = dl.get("steps") or {}
                if "provider_confirmed" in st_ and not m.get("provider_ok"):
                    x["provider_ok"] = float((st_["provider_confirmed"] or {}).get("at") or now)
        if x:
            upd[k] = x
    if upd:
        def f(dd):
            for k, x in sorted(upd.items(), key=lambda kv: float(kv[1].get("provider_ok") or 0)):
                if k in dd["matches"]:
                    dd["matches"][k].update(x)
                    m = dd["matches"][k]
                    # 12-22 night (owner pt 5, audit gap 2): the provider confirmed - nothing moved the customer side. Now
                    # the customer gets their own offer (only them, through their own permitted door, all gates as usual)
                    if x.get("provider_ok") and m.get("to") == "provider" and k + "-c" not in dd["matches"]:
                        # 12-23 b (owner pt 2: "handle late acceptances without creating double bookings or
                        # introductions"): only the FIRST yes on a request gets a customer introduction; a later yes
                        # is kept (he thanks them; they stay first in line for the next request) - inside the store lock
                        first = [y for y in dd["matches"].values() if y.get("demand") == m["demand"] and y.get("id") != k
                                 and not y.get("cancelled") and (y.get("after_provider") or (
                                     y.get("provider_ok") and y.get("to") == "provider"
                                     and float(y["provider_ok"]) < float(m["provider_ok"])))]
                        if first:
                            m["late_yes"] = {"t": now, "first": first[0].get("after_provider") or first[0]["id"]}
                            if not path:
                                _log("LATE YES %s: the request was already given, no second introduction" % k)
                            continue
                        dd["matches"][k + "-c"] = {kk: m[kk] for kk in ("demand", "supply", "fit", "why", "earn", "evidence")
                                                   if kk in m}
                        dd["matches"][k + "-c"].update(id=k + "-c", found=now, approach="customer", after_provider=k,
                                                       deal=m.get("deal"))
                        if not path:
                            _log("PROVIDER OK %s -> the customer side is offered next (%s)" % (k, k + "-c"))
        _mut(f, path)
    return len(upd)


def geo_funnel(path=None, demand_store=None, now=None, days=7):
    """2026-12-25 (ChatGPT PM, global matchmaking: "country/language/category/source/hour funnel, unknown geography bucket,
    contact/reply/quote/book/paid, fresh stage latency, reason codes and exploration coverage"): one table per geography
    (country, else lang:xx, else unknown) joined from the search funnel (kino_demand, durable per round) and the match
    book (found -> skipped with reason -> sent -> replied -> deal -> settled). Bookkeeping only; nothing is estimated
    (spend per stage is not recorded yet - reported as a gap, not guessed)."""
    import kino_demand as KD
    import kino_geo as G
    now = now or time.time()
    cut = time.strftime("%Y-%m-%d", time.gmtime(now - days * 86400))
    F = KD._j(demand_store).get("funnel") or {}
    geo, src, lh = {}, {}, {}

    def row(t, k):
        return t.setdefault(k, {"read": 0, "maybe": 0, "qualified": 0, "matches": 0, "skipped": 0, "sent": 0, "replied": 0,
                                "deals": 0, "settled": 0, "skip_reasons": {}, "sent_latency_s": []})
    for day, cells in F.items():
        if day < cut:
            continue
        for k, c in cells.items():
            sr, g, lg, h = (k.split("|") + ["?", "?", "?", "?"])[:4]
            for t, key in ((geo, g), (src, sr), (lh, h)):
                r = row(t, key)
                r["read"] += int(c[0]); r["maybe"] += int(c[1]); r["qualified"] += int(c[2])
    d = load(path)
    P = d["profiles"]
    # 12-25 (GPT acceptance: "language is not country"): a demand profile carries no country of its own - the lead record
    # of the same post does when it was stated/read. Joined by url; still unknown = lang:xx (never guessed from the language)
    lead_cc = {}
    for u, l in (KD._j(demand_store).get("leads") or {}).items():
        if l.get("country"):
            lead_cc[str(u)] = str(l["country"]).upper()[:2]
    reg, cc_known = {}, [0, 0]
    for m in d["matches"].values():
        try:
            if float(m.get("found") or 0) < now - days * 86400:
                continue
        except Exception:
            continue
        dp = P.get(m.get("demand")) or {}
        cc = dp.get("country") or lead_cc.get(str(dp.get("url") or "")) or ""
        cc_known[0 if cc else 1] += 1
        z = G.main_zone("", cc) if cc else ""
        rr = row(reg, (z.split("/")[0] if z else "unknown country"))
        rr["matches"] += 1
        rr["sent"] += 1 if (m.get("sent") or m.get("pursued")) else 0
        rr["replied"] += 1 if m.get("replied") else 0
        r = row(geo, G.geo_key(dp.get("lang"), cc))
        r["matches"] += 1
        sent = m.get("sent") or m.get("pursued")
        if m.get("skip") and not sent:
            r["skipped"] += 1
            why = str(m.get("skip"))[:60]
            r["skip_reasons"][why] = r["skip_reasons"].get(why, 0) + 1
        if sent:
            r["sent"] += 1
            try:
                _lat = float(sent) - float(m.get("found"))
                if _lat >= 0:                       # a pair found again after its send keeps its later 'found'
                    r["sent_latency_s"].append(round(_lat, 1))
            except Exception:
                pass
        r["replied"] += 1 if m.get("replied") else 0
        r["deals"] += 1 if m.get("deal") else 0
        r["settled"] += 1 if isinstance(m.get("settled"), dict) and m["settled"].get("amount") else 0
    for t in (geo, src, lh, reg):
        for r in t.values():
            L = sorted(r.pop("sent_latency_s"))
            r["match_to_send_median_s"] = L[len(L) // 2] if L else None
            r["skip_reasons"] = dict(sorted(r["skip_reasons"].items(), key=lambda kv: -kv[1])[:5])
            if not any(v for k, v in r.items() if k not in ("skip_reasons", "match_to_send_median_s")):
                r["empty"] = True
    clean = lambda t: {k: v for k, v in sorted(t.items(), key=lambda kv: -kv[1]["read"] - 10 * kv[1]["matches"]) if not v.get("empty")}
    return {"window_days": days, "by_geography": clean(geo), "by_source": clean(src), "by_local_hour": clean(lh),
            "by_region": {k: {x: v[x] for x in ("matches", "sent", "replied")} for k, v in reg.items()},
            "match_country": {"known": cc_known[0], "unknown": cc_known[1],
                              "means": "country from the profile or its lead record (stated/read), never from the language"},
            "unknown_geography_read": (geo.get("unknown") or {}).get("read", 0),
            "markets_explored": len([k for k in geo if k != "unknown"]),
            "gaps": ["spend per stage not recorded yet", "quote/book stages live in the deal book, not joined yet",
                     "radar leads (Muse/Dot) not in the search funnel yet"]}


def scoreboard(path=None, now=None):
    now = now or time.time()
    d = load(path)
    P, M = d["profiles"].values(), d["matches"].values()
    rev = {}
    for m in M:
        s = m.get("settled")
        if isinstance(s, dict) and s.get("amount"):
            rev[str(s.get("currency") or "?")] = rev.get(str(s.get("currency") or "?"), 0) + float(s["amount"])
    return {"demand_open": sum(1 for p in P if p.get("side") == "demand" and p.get("state") == "open"),
            "supply_open": sum(1 for p in P if p.get("side") == "supply" and p.get("state") == "open"),
            "unread": sum(1 for p in P if p.get("state") == "unread"),
            "not_commercial": sum(1 for p in P if p.get("state") == "not_commercial"),
            # owner pt 9: each stage counted apart - found, queued on his agenda, cancelled before any message, a message
            # actually sent, a reply received, a deal confirmed in his book, money received
            "matches_found": len(d["matches"]),
            "queued": sum(1 for m in M if m.get("offered") and not m.get("cancelled") and not (m.get("sent") or m.get("pursued"))),
            "cancelled": sum(1 for m in M if m.get("cancelled") and not (m.get("sent") or m.get("pursued"))),
            "sent": sum(1 for m in M if m.get("sent") or m.get("pursued")),
            "replied": sum(1 for m in M if m.get("replied")),
            "deals_confirmed": sum(1 for m in M if m.get("deal")),
            "settled": sum(1 for m in M if m.get("settled")), "revenue_received": rev,
            "waiting_skips": sum(1 for m in M if m.get("skip") and not m.get("skip_final") and not m.get("offered")),
            # 12-23 (owner): who delivers - his own jobs vs requests sent outside vs not decided yet
            "own_jobs": sum(1 for p in P if p.get("side") == "demand" and p.get("state") == "open"
                            and (p.get("route") or {}).get("route") in ("self", "team")),
            "outside_jobs": sum(1 for p in P if p.get("side") == "demand" and p.get("state") == "open"
                                and (p.get("route") or {}).get("route") == "external"),
            "route_pending": sum(1 for p in P if p.get("side") == "demand" and p.get("state") == "open" and not p.get("route")),
            "research_asks": len(d["asks"]), "research_answered": sum(1 for a in d["asks"].values() if a.get("answered")),
            "calls_today": int(d["calls"].get(_day(now)) or 0)}




def _person(p):
    """one key per real person / business (several posts or profiles of theirs = one)"""
    return str((p or {}).get("who") or (p or {}).get("url") or (p or {}).get("id") or "").strip().lower()


def people(path=None, deals=None, now=None):
    """2026-12-23 (owner pt 7: "stop measuring progress primarily through increasing match counts"): the journey in PEOPLE.
    contacted = got a message from him; responded = wrote back; introduced = put in touch through a deal (referred);
    booked = said yes to a plan or a verified result; earned = money actually received. Pairs are shown last, as potential."""
    d = load(path)
    P, Mx = d["profiles"], list(d["matches"].values())
    who = lambda m: P.get(m["demand"] if m.get("to") == "customer" else m["supply"])
    live = [m for m in Mx if m.get("offered") and not m.get("cancelled")]
    sent = [m for m in Mx if m.get("sent") or m.get("pursued")]
    if deals is None and not path:                     # a test store never reads the live deal book
        try:
            deals = __import__("kino_brokerage").load()["deals"]
        except Exception:
            deals = {}
    D = [x for x in (deals or {}).values() if x.get("status") != "void"]
    earned = {}
    for x in (deals or {}).values():
        for st_ in ((x.get("steps") or {}).get("settlements") or []):
            try:
                c = str(st_.get("currency") or "?").upper()[:3]
                earned[c] = round(earned.get(c, 0) + float(st_.get("amount") or 0), 2)
            except Exception:
                pass
    key = lambda x: str(x.get("buyer") or x.get("lead") or x.get("id")).strip().lower()
    return {"customers_in_play": len({_person(P.get(m["demand"])) for m in live if P.get(m["demand"])}),
            "providers_in_play": len({_person(P.get(m["supply"])) for m in live if P.get(m["supply"])}),
            "contacted": len({_person(who(m)) for m in sent if who(m)}),
            "responded": len({_person(who(m)) for m in sent if m.get("replied") and who(m)}),
            "introduced": len({key(x) for x in D if "referred" in (x.get("steps") or {})}),
            "booked": len({key(x) for x in D if {"buyer_agreed", "result_verified"} & set(x.get("steps") or {})}),
            "paid": len({key(x) for x in D if (x.get("steps") or {}).get("settlements")}),
            "earned": earned,
            "potential_pairs": len(Mx)}


def publish(bridge=None, path=None, now=None):
    """the scoreboard + open matches (business facts, public post links) -> radar/kino-matches.json for Dot's review"""
    import kino_coordination as KCo
    bridge = bridge or KCo._bridge()
    d = load(path)
    P = d["profiles"]

    def pub(p):
        r = p.get("read") or {}
        return {"side": p.get("side"), "service": r.get("service"), "sector": r.get("sector"), "place": _place(p),
                "source": _pub_url(p) or "verified supplier registry", "fresh": p.get("fresh")}
    body = json.dumps({"schema_version": 1, "by": "kino", "scoreboard": scoreboard(path, now),
                       "matches": [dict({k: m.get(k) for k in ("fit", "why", "approach", "earn", "found", "offered", "to",
                                                                "channel", "sent", "replied", "cancelled", "deal", "settled",
                                                                "skip")},
                                        demand=pub(P[m["demand"]]) if m["demand"] in P else None,
                                        supply=pub(P[m["supply"]]) if m["supply"] in P else None)
                                   for m in sorted(d["matches"].values(), key=lambda m: -m["found"])[:60]]},
                      ensure_ascii=False, indent=1)
    p = os.path.join(bridge, "radar", "kino-matches.json")
    try:
        if open(p, encoding="utf-8").read() == body:
            return None
    except Exception:
        pass
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(body)
    return "radar/kino-matches.json"


# ---------------------------------------------------------------- 12-22 night (owner pt 4: "compare providers across permitted
# sources, not only the register"). A fresh request where nobody fits: he searches the public web HIMSELF for businesses that do
# exactly this work and serve that place. What he finds is only a CANDIDATE in his supplier registry: kino_suppliers reads the
# business's own pages (public, robots.txt, no login) before it counts - then it enters matching like any verified provider and
# every gate (eligibility, permitted door, fee rule) applies. Nothing here contacts anyone.
HUNT_PER_ROUND = 2
HUNT_PER_DAY = 20
HUNT_TRIES = 2
HUNT_AGAIN_S = 24 * 3600
HUNT_Q_SYS = (
    "You are Kino, a commercial intermediary. A real person or business asked for the service below and nobody you know fits. "
    "Write the ONE web search that would find real businesses or independent professionals who do exactly this work and can "
    "serve this place (or at a distance when the work allows it). Use the language people use in that place, and its usual "
    "words for the trade. Answer ONLY JSON: {\"query\": \"...\", \"why\": \"short\"}")
HUNT_PICK_SYS = (
    "You are Kino. Below: one request, and real web search results. Pick at most 3 results that are clearly a business or an "
    "independent professional's own page - its own site, or its own profile page on a booking / marketplace / professional "
    "platform (one business per page, many small trades live only there) - never a page listing many businesses, a search "
    "page, an article, a job board or a forum - and whose result plausibly shows this trade (or a close one) near this "
    "place or at a distance when the work allows it. A short search snippet rarely proves every detail: you only choose "
    "who to look at - you read their own page next and nothing is offered before that. If none, pick none - never invent. Answer ONLY JSON: {\"picks\": [{\"name\": \"...\", "
    "\"website\": \"exact url from the results\", \"services\": \"what the result shows they do\", \"coverage\": \"where they "
    "serve, as shown, or unknown\", \"why\": \"what in the result shows the fit\"}]}")


def hunt_round(now, path=None, ask=None, search=None, add=None, leads=None):
    """fresh requests with no provider -> his own web search -> candidates for his supplier registry; -> list of profile ids"""
    if path and (search is None or add is None):
        return []                          # a test store never searches the real web nor writes the real registry
    d = load(path)
    hunted_today = sum(1 for p in d["profiles"].values() if now - float((p.get("hunt") or {}).get("t") or 0) < 86400)
    if hunted_today >= HUNT_PER_DAY or _calls_left(d, now) <= 2:
        return []
    if leads is None and path is None:
        import kino_demand as KD
        leads = KD._j(None).get("leads") or {}
    cand = []
    try:
        import kino_dispatch as KDp
        rec = KDp.recruiting() if path is None else set()
    except Exception:
        rec = set()
    for p in d["profiles"].values():
        h = p.get("hunt") or {}
        if not _scoped(p["id"]):
            continue
        r_ = p["id"] in rec                # 12-23 dispatcher (owner pt 2): nobody left -> provider acquisition, sooner
        if p["side"] != "demand" or p.get("state") != "open" or p.get("closed") or not p.get("matched_at") \
                or p.get("privacy") != "ok" or not outside_ok(p) or p.get("mandate"):   # 12-23: check + route + mandate
            continue
        if ((p.get("last_match") or {}).get("n") and not r_) or (p.get("fresh") or "") not in RESEARCH_FRESH:
            continue
        if int(h.get("tries") or 0) >= HUNT_TRIES + r_ or now - float(h.get("t") or 0) < (HUNT_AGAIN_S / 4 if r_ else HUNT_AGAIN_S):
            continue
        if p.get("src") == "lead" and leads is not None and eligible(p, leads, now)[0] is False:
            continue
        if p.get("src") == "fb" and not path and eligible(p, None, now)[0] is False:
            continue
        cand.append(p)
    cand.sort(key=lambda p: (FRESH_RANK.get(p.get("fresh") or "", 3), -float(p.get("posted") or p.get("found") or 0)))
    ask = ask or _ask
    if search is None:
        import kino_web as KW
        search = KW.search
    if add is None:
        import importlib, kino_suppliers as KSu
        add = importlib.reload(KSu).add    # 12-23: registry rules (a platform page = its own provider) without a restart
    done = []
    for p in cand[:min(HUNT_PER_ROUND, HUNT_PER_DAY - hunted_today)]:
        r = p.get("read") or {}
        req = "Request: %s\nSector: %s\nPlace: %s (work at a distance: %s)\nBudget: %s %s\nTheir words: %s" % (
            r.get("service") or "?", r.get("sector") or "?", _place(p), r.get("remote") or "?", r.get("amount") or "?",
            r.get("currency") or "", " ".join(str(p.get("text") or "").split())[:500])
        t0 = time.time()
        q = ask(HUNT_Q_SYS, req, model="haiku") if ask is _ask else ask(HUNT_Q_SYS, req)
        if q is None and ask is _ask and _refused(t0):
            break                          # 12-22 live: the hour's quota said no - not a try; the request waits for the next round
        query = str((q or {}).get("query") or "").strip()[:200]
        res = []
        if query:
            try:
                res = search(query, 8) or []
            except Exception:
                res = []
        picks = []
        if res:
            t0 = time.time()
            pk = ask(HUNT_PICK_SYS, req + "\n\nSearch results:\n" + "\n".join(
                "- %s | %s | %s" % (x.get("title"), x.get("url"), x.get("snippet")) for x in res[:8]))
            urls = {x.get("url") for x in res}
            if pk is None and ask is _ask and _refused(t0):
                break                      # the results come again next round; nothing is counted
            picks = [x for x in ((pk or {}).get("picks") or []) if isinstance(x, dict) and x.get("website") in urls][:3]
        added = 0
        for x in picks:
            if add({"name": str(x.get("name") or "")[:120], "website": x["website"], "services": x.get("services"),
                    "coverage": x.get("coverage"), "lead_id": p["url"], "notes": "found by Kino for: %s (%s)" % (
                        r.get("service") or "?", str(x.get("why") or "")[:200])}, by="kino", now=now):
                added += 1
        _spend(2 if res else 1, now, path)

        def f(dd, pid_=p["id"], n=len(picks), a=added, qq=query):
            o = dd["profiles"].get(pid_)
            if o:
                o["hunt"] = {"t": now, "tries": int((o.get("hunt") or {}).get("tries") or 0) + 1, "query": qq,
                             "results": len(res), "picked": n, "new": a}
        _mut(f, path)
        if not path:
            _log("HUNT %s | %s -> %d results, %d picked, %d new candidates" % (p["id"], query[:90], len(res), len(picks), added))
        done.append(p["id"])
    return done


# --------------------------------------------------------------------------------------------- one round
KEEP_FOR_ACTIVE = 0.2          # 12-23: this part of the demand_match day share is only for opportunities already moving


def _share_tight(cap_key="demand_match_usd_day", keep=None):
    """'' when there is room for new profiles, else 'used x of y' (the last KEEP_FOR_ACTIVE of the share)"""
    try:
        import kino_spend_guard as G
        cap = float(G.cfg()["ceilings"].get(cap_key) or 0)          # a plain read: no lock, no log scan
        used = float(G._used(G._load(), cap_key))
        k = KEEP_FOR_ACTIVE if keep is None else keep
        return "used %.2f of %.2f USD" % (used, cap) if cap and used >= cap * (1 - k) else ""
    except Exception:
        return ""


def round_(now=None, ask=None, path=None):
    """the demand loop calls this every round (reloaded live): intake -> read -> match -> offer -> ask -> track"""
    now = now or time.time()
    R = {}
    with _st().xlock("kino_match_round", 900):
        R["new"] = intake(now, path=path)
        _d0 = load(path)
        # 12-23 b (owner pt 1): the background leaves out only the hot profiles a fast lane is working on; a hot one
        # waiting for a person, a member or research stays in the background's hands - nothing falls between the lanes
        _fw = fast_ids(_d0, now)
        _SCOPE.v = ("bg", _fw, set(_d0["profiles"]))
        try:
            return _round_bg(now, ask, path, R)
        finally:
            _SCOPE.v = None


def _round_bg(now, ask, path, R):
    if path is None and ask is None and _share_tight(keep=HOT_SHARE_KEEP):
        # 12-23 b (owner pt 6): the last tenth of the day's share is the fast lanes' - the background makes no model call
        # now; the steps that cost nothing still run (cancellations, agenda items, tracking, research requests)
        _log("BACKGROUND MODEL PAUSE: matchmaking's share is %s - the rest is kept for hot requests"
             % _share_tight(keep=HOT_SHARE_KEEP))
        R["cancelled"] = len(reconcile(now, path))
        # 12-23 eve (owner pt 7: "process pending research answers ... immediately"): six contact checks answered within
        # minutes waited 9 h behind this pause - an answer is about a request already moving, never background work
        R["answers"] = answers_round(now, path, ask)
        _live_round(now, ask, path, R)                        # 12-23 (owner pt 7): requests in progress never freeze
        R["tracked"] = track(now, path)
        _dispatch(now, path, R)
        R["offered"] = len(offer_round(now, path))
        R["asked"] = len(ask_round(now, path))
    else:
        _tight = bool(path is None and ask is None and _share_tight())
        # 12-23 (owner pt 6): before anything goes out; (pt 5) with the share tight, only people in business already moving
        R["privacy"] = privacy_round(now, ask, path, pending_only=_tight)
        # 12-23 (owner: "first determine whether Kino can complete the job himself"): who delivers, before any outside step
        R["routed"] = len(route_round(now, ask, path, pending_only=_tight))
        R["own"] = len(own_round(now, path))
        # 12-23 b: hot/warm requests that left the fast lane still get their first word here (early_ok)
        R["early"] = len(early_round(now, path)) if path is None else 0   # a test store never writes the live income book
        # 12-23 (owner: "prioritise actionable communications over discovering additional profiles when qualified
        # opportunities are already waiting"): matches already found are checked and put on his agenda FIRST, then the
        # provider search for real requests, and only then reading / matching new profiles
        R["cancelled"] = len(reconcile(now, path))
        _dispatch(now, path, R)
        R["offered"] = len(offer_round(now, path))
        # 12-22 night (owner pt 5: a concrete opportunity first): a real request nobody fits gets his provider search before
        # the hour's model quota goes to new matching
        R["hunted"] = len(hunt_round(now, path, None if ask is None else ask))
        R["answers"] = answers_round(now, path, ask)          # teammates' research comes back first (owner pt 8)
        # 12-23 (owner pt 5: "prioritise active commercial opportunities"): the last part of matchmaking's day share is kept
        # for the opportunities already moving (research answers, provider search, offers); new profiles wait for tomorrow
        if _tight or (path is None and ask is None and _share_tight()):
            R["read"], R["matched"] = 0, 0
            _log("NEW PROFILES WAIT: matchmaking's day share is %s - the rest is kept for opportunities already moving"
                 % _share_tight())
            _live_round(now, ask, path, R, warm=True)         # 12-23 (owner pt 7): requests in progress never freeze
        else:
            R["read"] = read_round(now, ask, path)
            mr = match_round(now, ask, path)
            R["matched"] = sum(1 for _, r in mr if r["matches"])
        R["retired"] = len(requalify(now, path))                # weak matches re-judged, never grandfathered
        R["tracked"] = track(now, path)
        R["cancelled"] += len(reconcile(now, path))           # before any new offer: cancelled ones give their place back
        _dispatch(now, path, R)
        R["offered"] += len(offer_round(now, path))
        R["asked"] = len(ask_round(now, path))
    if path is None:
        try:                  # 12-23 b (owner pt 5): providers of live requests with no permitted door -> a teammate's contact check
            R["door_asks"] = len(door_round(now))
        except Exception as e:
            _log("door round: %s" % str(e)[:150])
    if any(R.values()):
        _log("ROUND %s | %s" % (R, scoreboard(path, now)))
    return R


CONTACT_STEPS = ("read", "privacy", "route", "own", "early", "offer", "match_mandate")
RESEARCH_STEPS = ("match", "hunt", "ask")
FB_STATE = None                    # tests: entry id -> {"state", "next", "owner", "consent", "decided", "why"}
_FBC = globals().get("_FBC") or {"t": 0.0, "v": {}}


def _fb_states():
    """a member's Facebook customers: where each one is in that member's own workflow (kino_fb + the teammate's log),
    read-only, cached 60 s -> {entry id: {...}}"""
    if FB_STATE is not None:
        return FB_STATE
    if time.time() - _FBC["t"] < 60:
        return _FBC["v"]
    out = {}
    try:
        import kino_fb as KF
        fb = json.load(open(KF.STORE, encoding="utf-8"))
        cons = {}
        for uid, c in (fb.get("clients") or {}).items():
            cons[KF._cid(uid) if hasattr(KF, "_cid") else uid] = c.get("consent")   # the mandate names the member's code
        last = {}
        for o in fb.get("orders") or []:
            if o.get("entry"):
                last[o["entry"]] = o
        mu = {}
        try:
            import kino_coordination as KCo
            m = json.load(open(os.path.join(KCo._bridge(), KF.MUSE_FILE), encoding="utf-8"))
            mu = {e.get("id"): e for e in m.get("entries") or []}
        except Exception:
            pass
        for eid in set(last) | set(mu):
            e, o = mu.get(eid) or {}, last.get(eid) or {}
            out[eid] = {"state": e.get("state") or "", "next": str(e.get("next_action") or "")[:200],
                        "owner": e.get("next_action_owner") or "", "decided": o.get("action") or "",
                        "decided_at": o.get("at") or "", "why": str(o.get("why") or "")[:200]}
        out["_consent"] = cons
    except Exception:
        pass
    _FBC.update(t=time.time(), v=out)
    return out


def _member_next(p):
    """a member's Facebook customer: the visible next step in that member's workflow -> (step, why)"""
    eid = str(p.get("url") or "")[3:] if str(p.get("url") or "").startswith("fb:") else ""
    S = _fb_states()
    x = S.get(eid) or {}
    cons = (S.get("_consent") or {}).get((p.get("mandate") or {}).get("member") or "")
    st = x.get("state") or ""
    if st.startswith("CLOSED"):
        return "closed", "closed in the member's workflow (%s)" % st
    parts = []
    if cons and cons != "yes":
        parts.append("the member has not said yes to being looked for (%s)" % cons)
    if st:
        parts.append("teammate log: %s, next by %s: %s" % (st, x.get("owner") or "?", x.get("next") or "?"))
    if x.get("decided"):
        parts.append("Kino's last decision %s (%s): %s" % (x["decided"], x.get("decided_at") or "", x.get("why") or ""))
    step = "member_wait" if cons and cons != "yes" else "wait_reply" if st in ("SENT", "FOLLOW_UP_SENT") \
        else "kino_decides" if x.get("owner") == "kino" else "teammate" if x.get("owner") == "muse" else "member_flow"
    return step, "; ".join(parts) or "not seen in the member's workflow yet"


def _pend_offered(d):
    offered = {m.get("demand") for m in d["matches"].values() if m.get("offered")}
    pend = {m.get("demand") for m in d["matches"].values() if not m.get("offered") and not m.get("cancelled")
            and not m.get("skip")}
    return pend, offered


def next_action(p, d, now, pend=None, offered=None, sup_read=0.0):
    """12-23 b (owner pt 1: "persistent, recoverable next-action states. No active opportunity should silently
    disappear"): every open request -> {"contact": step or None, "research": step or None, "why": what it waits for}.
    contact = the steps toward first contact (the fast contact lane); research = the provider search (its own lane, never
    in front of a contact). Cheap: no model, file data only."""
    if pend is None:
        pend, offered = _pend_offered(d)
    k, r, m = p["id"], p.get("route") or {}, p.get("mandate") or {}
    out = {"contact": None, "research": None, "why": ""}
    if p.get("state") == "unread":
        out.update(contact="read", why="not read yet")
        return out
    if p.get("privacy") not in ("ok", "refuse"):
        out.update(contact="privacy", why="privacy check before anything goes out")
        return out
    if p.get("privacy") == "refuse":
        out.update(why="privacy refused - never contacted")
        return out
    if r.get("fp") != p.get("fp") or bool(m) != (r.get("by") == "mandate"):
        out.update(contact="route", why="who delivers is not decided yet")
        return out
    if m.get("member"):
        st, why = _member_next(p)
        out.update(why="%s: %s" % (st, why), member=st)
        return out
    if r.get("route") in ("self", "team", "none"):
        if r.get("handled_fp") != p.get("fp"):
            out.update(contact="own", why="his own job, not on his agenda yet")
        else:
            out.update(why="his own job: %s" % (r.get("state") or "on his agenda"))
        return out
    if r.get("route") != "external":
        out.update(why="route %s" % (r.get("route") or "?"))
        return out
    if k in pend and k not in offered:
        out.update(contact="offer", why="a provider was found - the introduction is not on his agenda yet")
        return out
    if m.get("provider"):
        if not p.get("matched_at"):
            out.update(contact="match_mandate", why="the mandating provider is not paired with this customer yet")
        else:
            out.update(why="paired with the provider who mandated him; the introduction runs on his agenda")
        return out
    n = (p.get("last_match") or {}).get("n")
    talking = bool(p.get("early")) or k in offered or _approached(d["matches"], p)
    _no = (p.get("early_no") or {}).get("why")
    if not talking and early_ok(p, now) and not _no:
        out["contact"] = "early"
    if not n:
        h, a0 = p.get("hunt") or {}, p.get("asked") or {}
        lm = float(p.get("matched_at") or 0)
        if not lm or (sup_read > lm and now - lm >= REMATCH_S / 4 and _pool_grew(p, d, lm)):
            out["research"] = "match"
        elif (p.get("fresh") or "") in RESEARCH_FRESH and int(h.get("tries") or 0) < HUNT_TRIES \
                and now - float(h.get("t") or 0) >= HUNT_AGAIN_S:
            out["research"] = "hunt"
        elif (p.get("fresh") or "") in RESEARCH_FRESH and not a0:
            out["research"] = "ask"
        elif not out["research"]:
            # 12-23 night (owner pt 5: "every recoverable blocker must have a next action, responsible agent and review
            # deadline"): nobody found yet is a recruiting task with an owner and a date, never a passive wait
            due = max(float(h.get("t") or 0) + HUNT_AGAIN_S, float(a0.get("t") or 0) + ASK_DEDUP_S, now)
            out["recruit"] = {"blocker": "no provider found yet", "action": "provider recruitment: his web hunt again, "
                              "teammates' supplier search, the provider registry re-read", "agent": "kino+muse+dot",
                              "review_at": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(due))}
    out["why"] = ("first contact not made yet" if out["contact"] else "in conversation, waiting for their reply" if talking
                  else ("no first word: %s" % _no) if _no
                  else "not urgent enough for a first word before a provider is found") + \
        (" | provider search: %s" % out["research"] if out["research"] else
         " | provider found, introduction on his agenda" if n else
         (" | %s (%s), review %s" % (out["recruit"]["action"], out["recruit"]["agent"], out["recruit"]["review_at"])
          if out.get("recruit") else " | provider search running"))
    return out


def _sup_read(d):
    return max([float(q.get("read_at") or 0) for q in d["profiles"].values() if q.get("side") == "supply"] or [0.0])


def _due(p, lane, step, now):
    """a step that did not move is not retried every tick: 30 s, doubling, 10 min at most (owner pt 1: recoverable)"""
    x = (p.get("next") or {}).get(lane) or {}
    return not (x.get("step") == step and float(x.get("due") or 0) > now)


def hot_work(d, now, lane="contact", all_due=False):
    """hot profiles with a step still to take in this lane (cheap, no model) -> {id: the step}"""
    pend, offered = _pend_offered(d)
    sr = _sup_read(d) if lane == "research" else 0.0
    out = {}
    for k, p in d["profiles"].items():
        if not is_hot(p, now):
            continue
        st = next_action(p, d, now, pend, offered, sr).get(lane)
        if st and (all_due or _due(p, lane, st, now)):
            out[k] = st
    P = d["profiles"]                                   # 12-25 b (owner/GPT "HOT priority"): most pressing first
    return dict(sorted(out.items(), key=lambda kv: -hot_priority(P.get(kv[0]) or {}, now)))


def hot_priority(p, now=None):
    """order inside the fast lane: a provider's mandate, then urgency 'now', then the freshest; a local job whose place is
    asleep or resting today waits behind one that can be answered now (remote work is never held back by a clock)"""
    now = now or time.time()
    r = p.get("read") or {}
    s = 100.0 if p.get("mandate") else 0.0
    s += {"now": 40, "soon": 20, "flexible": 0}.get(r.get("urgency"), 10)
    s += {"hot": 20, "warm": 10, "warm_ext": 5}.get(p.get("fresh") or "", 0)
    s += max(0.0, 10.0 - (now - float(p.get("first") or now)) / 1800.0)      # -1 per half hour of age, 10 max
    if r.get("remote") != "yes" and r.get("country"):
        try:
            import kino_geo as G
            a = G.awake("", r["country"], now)
            if a is not None and a < 0.5:
                s -= 15
            if G.holiday(r["country"], now):
                s -= 5
        except Exception:
            pass
    return s


def fast_ids(d, now):
    """the hot profiles a fast lane works on now (the background leaves only these out)"""
    pend, offered = _pend_offered(d)
    sr = _sup_read(d)
    ids = set()
    for k, p in d["profiles"].items():
        if is_hot(p, now):
            na = next_action(p, d, now, pend, offered, sr)
            if na.get("contact") or na.get("research"):
                ids.add(k)
    return ids


def ruled_out(d, now, path=None, leads=None):
    """12-24 (owner+GPT: "resolve or explicitly close each with reason, prevent retry loops"): open requests his own gates
    have finally refused (contact not welcome, gone from his records, expired, not genuine...) - the research lane planned
    "hunt" for them 21 times while hunt_round skipped them every time. -> {id: why}. A request someone is already talking
    with is never closed here (its conversation goes on in the inbox); a live store only (a test store passes leads)."""
    if path is not None and leads is None:
        return {}
    if leads is None:
        try:
            import kino_demand as KD
            leads = KD._j(None).get("leads") or {}
        except Exception:
            return {}
    pend, offered = _pend_offered(d)
    out = {}
    for k, p in d["profiles"].items():
        if p.get("side") != "demand" or p.get("closed") or p.get("state") != "open" or p.get("mandate"):
            continue
        if p.get("early") or k in offered or _approached(d["matches"], p):
            continue
        try:
            ok, why = eligible(p, leads if p.get("src") == "lead" else None, now)
        except Exception:
            continue
        if ok is False:
            out[k] = why
    return out


POST_ALIVE_S = 2 * 3600       # a public post is looked at again at its source at most this often
POST_CHECK_N = 4              # posts looked at per round (plain public GETs, no model call)


def _post_state(u):
    """-> {"status": ok|gone|error}. A Bluesky post by getPosts (an empty list = deleted; getPostThread answers a deleted
    post with HTTP 400, never 'gone'); any other address by kino_source_check.fetch (404/410 = gone)"""
    if u.startswith("at://"):
        import urllib.parse
        import kino_demand as KD
        try:
            got = KD._xget("app.bsky.feed.getPosts?uris=" + urllib.parse.quote(u, safe=""))
        except Exception as e:
            return {"status": "error", "why": str(e)[:80]}
        if isinstance(got, dict) and isinstance(got.get("posts"), list):
            return {"status": "ok"} if got["posts"] else {"status": "gone", "why": "post deleted (Bluesky)"}
        return {"status": "error", "why": "unreadable answer"}
    import kino_source_check as SC
    return SC.fetch(u)


def posts_gone(d, now, path=None, fetch=None, limit=POST_CHECK_N):
    """12-24 (owner+GPT: "revalidate stale contacts before sending"; watch: a Bluesky CPA request was deleted by its
    author, yet it stayed open, was matched 5 times and its reply was retried for 13 h) -> ({id: why}, {id: stamp}).
    The open requests with a contact still to make whose public post its own source says no longer exists (the post API
    or HTTP 404/410 - kino_source_check.fetch "gone"), looked at once per POST_ALIVE_S, the oldest look first. A
    request he already contacted is never closed here. A live store only, unless a test passes fetch."""
    if path is not None and fetch is None:
        return {}, {}
    if fetch is None:
        fetch = _post_state
    pend, offered = _pend_offered(d)
    cand = []
    for k, p in d["profiles"].items():
        if p.get("side") != "demand" or p.get("closed") or p.get("state") != "open" or p.get("mandate"):
            continue
        if str((p.get("early") or {}).get("status") or "lead_act") not in ("lead_act", "lead_hold_match", "lead_skip"):
            continue                                       # his early contact went out: that conversation decides
        u = str(p.get("url") or "")
        if not u.startswith(("at://", "http://", "https://")):
            continue                                       # fb: entries / private records: their own path checks them
        if k in offered or _approached(d["matches"], p):
            continue                                       # a contact already made: its conversation decides, not the post
        last = float((p.get("post_alive") or {}).get("t") or 0)
        if now - last >= POST_ALIVE_S:
            cand.append((last, k, u))
    gone, stamps = {}, {}
    for last, k, u in sorted(cand)[:limit]:
        try:
            r = fetch(u) or {}
        except Exception:
            continue
        stamps[k] = {"t": now, "status": r.get("status")}
        if r.get("status") == "gone":
            gone[k] = "its post no longer exists at its source (%s)" % str(r.get("why") or r.get("code") or "gone")[:80]
    return gone, stamps


def note_next(path, now, before, lane, leads=None, fetch=None):
    """persist every open request's next action, per lane: the step, since when, tries without moving, when it is due
    again (+ what it waits for) -> the soonest due time in this lane (it sleeps until then unless something new arrives)"""
    d = load(path)
    gone = ruled_out(d, now, path, leads)
    try:
        # the research lane only: the contact (fast) lane never waits on a web page
        g2, stamps = posts_gone(d, now, path, fetch) if lane == "research" else ({}, {})
    except Exception:
        g2, stamps = {}, {}
    gone.update(g2)
    if stamps:
        def st_(dd, stamps=stamps):
            for k, x in stamps.items():
                if k in dd["profiles"]:
                    dd["profiles"][k]["post_alive"] = x
            return []
        _mut(st_, path)
    if gone:
        def cl(dd, gone=gone):
            for k, why in gone.items():
                if k in dd["profiles"] and not dd["profiles"][k].get("closed"):
                    dd["profiles"][k]["closed"] = {"t": now, "why": "ruled out: %s" % why, "by": "next_action"}
                    n = dict(dd["profiles"][k].get("next") or {})
                    n.update(contact={}, research={}, why="closed - ruled out: %s" % why[:200], t=now)
                    dd["profiles"][k]["next"] = n
            return []
        _mut(cl, path)
        for k, why in gone.items():
            _log("CLOSED %s - ruled out by his own gates: %s (no step left to plan)" % (k, why[:160]))
        d = load(path)
    pend, offered = _pend_offered(d)
    sr = _sup_read(d)
    upd, soon = {}, now + 300
    # 12-24 execution audit: with the day share tight the background matcher stops and only requests in progress
    # (committed_ids) are matched - an older request's 'match' showed as a task pending 10 h with no reason. It says why now.
    tight = _share_tight() if (lane == "research" and path is None) else ""
    live = committed_ids(d, now) if tight else set()
    try:                                           # 12-25 (Muse, stalled 'background research: match' 242 min): match_round
        import kino_demand as KD                   # skips a PARKED request, but this planner still gave it 'match' - a
        _L = leads if leads is not None else (KD._j(None).get("leads") or {})   # step nobody takes. Parked = no step
    except Exception:
        _L = None
    for k, p in d["profiles"].items():
        if p.get("side") != "demand" or p.get("closed") or p.get("state") not in ("unread", "open"):
            continue
        na = next_action(p, d, now, pend, offered, sr)
        _pk = parked(p, None, _L) if _L is not None and p.get("src") == "lead" else ""
        if _pk:
            na = dict(na, why=("%s | %s" % (na.get("why") or "", _pk)).strip(" |"))
            na.pop("contact", None)
            na.pop("research", None)
        st = na.get(lane)
        x0 = p.get("next") or {}
        x = dict(x0.get(lane) or {})
        if st and x.get("step") == st:
            tries = int(x.get("tries") or 0) + (1 if k in before else 0)
            since = float(x.get("since") or now)
        else:
            tries, since = 0, now
        due = now + min(NEXT_BACKOFF[1], NEXT_BACKOFF[0] * 2 ** max(tries - 1, 0)) if st and tries else now
        if st and tries and k not in before and x.get("step") == st and x.get("due"):
            due = float(x["due"])                      # 12-24 (watch): not worked this pass -> its due time stands
        y = {"step": st, "since": since, "tries": tries, "due": due} if st else {}
        if st == "match" and tight and k not in live and not is_hot(p, now):
            y["blocked"] = "matchmaking day share %s: requests in progress first, this one at the next share" % tight
        why = na["why"][:400]
        if y != x or x0.get("why") != why or x0.get("member") != na.get("member"):
            upd[k] = (y, why, na.get("member"))
        if st and is_hot(p, now):
            soon = min(soon, due)

    def f(dd):
        for k, (y, why, mem) in upd.items():
            if k in dd["profiles"]:
                n = dict(dd["profiles"][k].get("next") or {})
                n[lane], n["why"], n["t"] = y, why, now
                if mem:
                    n["member"] = mem
                else:
                    n.pop("member", None)
                dd["profiles"][k]["next"] = n
    if upd:
        _mut(f, path)
    return soon


EARLY_NOTE = ("FIRST CONTACT, NO PROVIDER YET - you are finding the right person for them; nobody is confirmed. A simple, "
              "honest first conversation: what exactly they need, where, by when, what they can spend. Name no provider, "
              "no price, no date, promise nothing - those come only once a provider confirmed availability and price and "
              "any fee is agreed.")


def early_round(now, path=None, leads=None, to_income=None, opps=None, suppliers=None):
    """12-23 (owner, fast machine pt 4: "Kino should begin a simple conversation immediately. He does not need to know
    everything before speaking"): a hot customer request his route gave to an outside provider, whose matching found nobody
    yet -> one first conversation on his agenda now (his own words, his own judgement), not after the provider search.
    Every gate is the offer's own: privacy, route, eligibility (context check), a permitted door, the day's offer room,
    the hold flag. A provider found later is attached to this same conversation (one person = one item), never a second
    message. A provider's mandated customer goes through their provider's match, never here. -> [profile ids]"""
    import kino_demand as KD
    live_leads = leads is None
    leads = KD._j(None).get("leads") if leads is None else leads
    d = load(path)
    if opps is None:
        opps = {} if path else _income_opps()
    sup_reg = suppliers
    if sup_reg is None and not path:
        try:
            import kino_suppliers as KS
            sup_reg = KS.load()["suppliers"]
        except Exception:
            sup_reg = {}
    done, upd, need_ctx, noes = [], {}, [], {}
    for p in sorted(d["profiles"].values(), key=lambda p: (FRESH_RANK.get(p.get("fresh") or "", 3), -float(p.get("first") or 0))):
        if p.get("side") != "demand" or p.get("state") != "open" or p.get("closed") or p.get("early") \
                or not _scoped(p["id"]) or not early_ok(p, now) or p.get("privacy") != "ok" \
                or not outside_ok(p):
            continue                                       # 12-23 b (owner pt 2): contact first, not after the matching
        if _approached(d["matches"], p) or any(not m.get("offered") and not m.get("cancelled") and not m.get("skip_final")
                                               and not m.get("skip") and m.get("demand") == p["id"]
                                               for m in d["matches"].values()):
            continue                                       # a provider is already in play: the introduction goes first
        ex = (opps or {}).get(_opp_id(p["url"]))
        if ex is not None and str((ex or {}).get("status") or "") not in SELF_BLOCKED:
            continue                                       # already on his agenda
        if offer_room(d, now, opps, True) <= 0:
            break
        ok, why = eligible(p, leads, now, sup_reg)
        if ok is None:
            if len(need_ctx) < CTX_PER_ROUND:
                need_ctx.append(p)
            continue
        if not ok:
            noes[p["id"]] = {"t": now, "why": str(why or "not eligible")[:120]}   # 12-23 b: shown, not left pending
            continue
        dr = door(p, leads)
        if not dr:
            noes[p["id"]] = {"t": now, "why": "no permitted way to write to them"}
            continue
        ch, contact, dnote = dr
        r, rt = p.get("read") or {}, p.get("route") or {}
        note = "%s What they asked: %s. %s %s" % (EARLY_NOTE, r.get("service") or "?", FEE_RULE, dnote)
        if rt.get("model"):
            note += " Who delivers: an outside provider, to be found (%s). How you earn: %s." % (
                rt.get("better_outside") or rt.get("why") or "the team cannot deliver it well", rt["model"])
        q = {"src": "match", "where": p.get("where") if p.get("src") == "lead" else "registry", "text": p.get("text") or "",
             "who": p.get("who") or "", "posted": p.get("posted"), "fresh": p.get("fresh") or "", "lang": p.get("lang") or "",
             "country": r.get("country") or "", "currency": r.get("currency") or "", "url": p["url"],
             "title": "Request: %s (%s)" % (r.get("service") or "?", _place(p)), "channel": ch, "contact": contact}
        v = {"level": "pay", "buyer": "person", "service": "intermediary", "budget_stated": float(r.get("amount") or 0),
             "budget_currency": r.get("currency") or "", "intent": "hire", "can_pay": "unknown", "owner_needed": "",
             "minutes": None, "why": note, "_klass": "match_customer"}
        try:
            oid, st, evu = (to_income or KD._to_income)(q, v, now)
        except Exception as e:
            _log("EARLY %s failed: %s" % (p["id"], str(e)[:150]))
            continue
        if to_income is None:                          # a match item (workload cap; a provider found later attaches here)
            _mark(oid, {"role": "customer", "other": "nobody yet - you are finding the right provider", "early": True,
                        "why": "first contact while the provider search continues"})
        if to_income is None and os.path.exists(HOLD_FLAG):
            _hold(oid)
        upd[p["id"]] = {"t": now, "agenda": oid, "status": st, "channel": ch, "contact": str(contact or "")[:200]}
        opps = dict(opps or {})
        opps[oid] = {"status": st, "extra": {}}
        p["early"] = upd[p["id"]]                       # counted at once by offer_room
        done.append(p["id"])
        _log("EARLY %s -> customer %s via %s (%s): first contact, provider search continues" % (
            p["id"], (r.get("service") or "")[:60], ch, st))

    def f(dd):
        for k, x in upd.items():
            if k in dd["profiles"]:
                dd["profiles"][k]["early"] = x
                dd["profiles"][k].pop("early_no", None)
        for k, x in noes.items():
            if k in dd["profiles"] and (dd["profiles"][k].get("early_no") or {}).get("why") != x["why"]:
                dd["profiles"][k]["early_no"] = x
    if upd or noes:
        _mut(f, path)
    if need_ctx:
        check_requests(need_ctx, leads, now, None, None, save=live_leads)
    return done


FAST = os.path.join(HERE, "kino_match_fast.json")


def _fast_src(path):
    return (_mt(os.path.join(HERE, "kino_demand.json")), _mt(FOUND_LEADS)) if path is None else None


def _fast_publish(name, R, left, now):
    _log("%s %s" % (name, R))
    try:
        try:
            st = json.load(open(FAST, encoding="utf-8"))
        except Exception:
            st = {}
        st.update({"t": now, ("R" if name == "FAST" else "research"): R,
                   ("left" if name == "FAST" else "research_left"): {k: v for k, v in list(left.items())[:40]}})
        json.dump(st, open(FAST + ".tmp", "w", encoding="utf-8"))
        os.replace(FAST + ".tmp", FAST)
    except Exception:
        pass


def fast_round(now=None, ask=None, path=None, leads=None, opps=None, post=None, to_income=None):
    """12-23 (owner: "every new customer request ... must wake its relevant commercial workflow immediately"): the hot
    requests' steps toward FIRST CONTACT only - read, privacy, route, his own job, the first conversation, a found
    provider's introduction - at once, never behind the background backlog and (12-23 b, owner pt 2) never behind
    matching or research, which run in their own lane (research_round). Every gate (privacy, route, eligibility, door,
    offer room, spend ceilings) unchanged. -> {step: n} ({} = nothing hot to do)"""
    now = now or time.time()
    lk = _st().xlock("kino_match_hot", 300)
    with lk:
        src = _fast_src(path)
        if src is None or src != globals().get("_FAST_SRC"):
            intake(now, path=path)                 # only when the books changed: a tick stays cheap
            globals()["_FAST_SRC"] = src
        d = load(path)
        work = hot_work(d, now, "contact")
        if not work:
            _FAST_ST["due"] = note_next(path, now, set(), "contact")
            _FAST_ST["src"] = (_fast_src(path), _mt(path or STORE))
            return {}
        _SCOPE.v = ("fast", set(work))
        R, t0 = {"hot": len(work), "steps": dict(collections.Counter(work.values()))}, time.time()
        live = path is None                                   # a test store never sends, posts nor writes income
        try:
            if "read" in work.values():
                R["read"] = read_round(now, ask, path)
            R["privacy"] = privacy_round(now, ask, path)       # read just now -> checked in the same pass
            R["routed"] = len(route_round(now, ask, path, opps=opps))
            if live or to_income:
                R["own"] = len(own_round(now, path, leads=leads, opps=opps, to_income=to_income, post=post,
                                         cancel=(lambda *a, **k: None) if path else None))
                R["offered"] = len(offer_round(now, path, leads=leads, opps=opps, to_income=to_income))
                R["early"] = len(early_round(now, path, leads=leads, to_income=to_income, opps=opps))
            if any(v == "match_mandate" for v in work.values()):
                mr = match_round(now, ask, path)                # a provider's own mandate: pairing IS the first step
                R["matched"] = sum(1 for _, r in mr if r["matches"])
                if live or to_income:
                    R["offered"] += len(offer_round(now, path, leads=leads, opps=opps, to_income=to_income))
        finally:
            _SCOPE.v = None
        R["took_s"] = round(time.time() - t0, 1)
        _FAST_ST["due"] = note_next(path, now, set(work), "contact")
        _FAST_ST["src"] = (_fast_src(path), _mt(path or STORE))   # its own writes do not wake it again
        left = hot_work(load(path), now, "contact", all_due=True)
        R["waiting"] = dict(collections.Counter(left.values()))
        if not path:
            _fast_publish("FAST", R, left, now)
        return R


def research_round(now=None, ask=None, path=None, leads=None, post=None):
    """12-23 b (owner pt 2: "without waiting for unnecessary matching or research operations"): the hot requests' provider
    search - matching, his own web search, teammates' research - in a lane of its own, so a first contact never waits for
    it and it never waits for the background backlog -> {step: n}"""
    now = now or time.time()
    with _st().xlock("kino_match_research", 600):
        d = load(path)
        work = hot_work(d, now, "research")
        if not work:
            _FAST_ST["rdue"] = note_next(path, now, set(), "research")
            return {}
        _SCOPE.v = ("fast", set(work))
        R, t0 = {"hot": len(work), "steps": dict(collections.Counter(work.values()))}, time.time()
        live = path is None
        try:
            if "match" in work.values():
                mr = match_round(now, ask, path)
                R["matched"] = sum(1 for _, r in mr if r["matches"])
            if live and "hunt" in work.values():
                R["hunted"] = len(hunt_round(now, path))
            if (live or post) and "ask" in work.values():
                R["asked"] = len(ask_round(now, path, post=post, leads=leads))
        finally:
            _SCOPE.v = None
        R["took_s"] = round(time.time() - t0, 1)
        _FAST_ST["rdue"] = note_next(path, now, set(work), "research")
        if R.get("matched"):
            wake_fast()                                         # a provider found -> its introduction goes out now
        left = hot_work(load(path), now, "research", all_due=True)
        R["waiting"] = dict(collections.Counter(left.values()))
        if not path:
            _fast_publish("RESEARCH", R, left, now)
        return R


def fast_skip(lane="contact", now=None, path=None):
    """the fast lanes' trigger (every FAST_POLL_S, cheap): run when woken, when a feed file changed, or when a step is due
    -> True = nothing to do now"""
    now = now or time.time()
    if lane == "contact":
        if _FAST_EV.is_set():
            _FAST_EV.clear()
            return False
        src = (_fast_src(path), _mt(path or STORE))           # new leads, or a profile changed by another lane
        if src != _FAST_ST.get("src"):
            _FAST_ST["src"] = src
            return False
        return now < float(_FAST_ST.get("due") or 0)
    rs = (_mt(os.path.join(HERE, "kino_suppliers.json")), _mt(FOUND_LEADS)) if path is None else None
    if rs != _FAST_ST.get("rsrc"):
        _FAST_ST["rsrc"] = rs
        return False
    return now < float(_FAST_ST.get("rdue") or 0)


# ---------------------------------------------------------------- 12-22 night (owner pt 3): 24/7, woken by what arrives
# "New demand, new providers, new research evidence and incoming replies should wake the appropriate workflow." The demand
# loop ran matchmaking once per 15-min round, AFTER the hunt, radar and contact research. Now its own loop looks every
# minute at what feeds it; anything new -> a round at once. With profiles still unread it keeps going every 5 min; the
# 15-min round is the floor. The radar round still runs it if this loop's heartbeat goes stale (recovery).
WAKE = os.path.join(HERE, "kino_match_wake.json")
WAKE_IDLE_S, WAKE_BACKLOG_S, WAKE_STALE_S = 900, 300, 900


def _mt(p):
    try:
        return int(os.path.getmtime(p))
    except Exception:
        return 0


def wake_sig(path=None):
    """what feeds matchmaking, as one comparable fingerprint (cheap: file times, counts) -> (dict, unread)"""
    d = load(path)
    unread = sum(1 for x in d["profiles"].values() if x.get("state") == "unread"
                 or (x.get("state") == "open" and not x.get("matched_at")))   # 12-22 night: not matched yet = backlog too
    if path:                                       # a test store: its own feeds only, never the live files
        return {"profiles": len(d["profiles"]), "found": _mt(path + ".found.json")}, unread
    sig = {"demand": _mt(os.path.join(HERE, "kino_demand.json")), "found": _mt(FOUND_LEADS),
           "suppliers": _mt(os.path.join(HERE, "kino_suppliers.json"))}
    try:
        import kino_coordination as KCo
        root = os.path.join(KCo._bridge(), KCo.ROOT, "messages")
        sig["answers"] = sum(len(fs) for _, _, fs in os.walk(root))
    except Exception:
        sig["answers"] = -1
    try:
        import kino_income as KI
        o = json.load(open(KI.STORE, encoding="utf-8")).get("opps") or {}
        sig["replies"] = sum(1 for x in o.values() if "match" in (x.get("extra") or {}) and x.get("status") == "answered")
    except Exception:
        sig["replies"] = -1
    sig["profiles"] = len(d["profiles"])
    return sig, unread


def wake(now=None, path=None, run=None):
    """one look: run a round when something new arrived, the backlog is waiting, or the floor is reached -> why or "" """
    now = now or time.time()
    wf = (path + ".wake.json") if path else WAKE
    try:
        st = json.load(open(wf, encoding="utf-8"))
    except Exception:
        st = {}
    sig, unread = wake_sig(path)
    last = float(st.get("last") or 0)
    old = st.get("sig") or {}
    new = sorted(k for k in sig if old and sig[k] != old.get(k))
    why = ("new: " + ",".join(new)) if new else "backlog %d waiting" % unread if unread and now - last >= WAKE_BACKLOG_S \
        else "floor" if now - last >= WAKE_IDLE_S else ""
    st.update(beat=now, sig=sig)
    if why:
        st["last"] = now
    tmp = wf + ".tmp"
    json.dump(st, open(tmp, "w", encoding="utf-8"))
    os.replace(tmp, wf)
    if why:
        R = (run or round_)(now, path=path) if run or path else round_(now)
        if not path:
            _log("WAKE %s -> %s" % (why, R))
            try:
                fn = funnel(now)
                _log("PEOPLE %s" % fn.get("people"))
                _log("FUNNEL bottleneck %s; waiting %s" % (fn["bottleneck"], {k[:12]: v["waiting"] for k, v in fn["stages"].items()}))
            except Exception as e:
                _log("funnel: %s" % str(e)[:150])
            try:
                rel = [x for x in (publish(now=now),) if x]
                try:                                   # 12-23 owner: the unique-person funnel (real money, Whop) beside it
                    import kino_funnel as KF
                    rel += [x for x in (KF.write(now=now),) if x]
                except Exception as e:
                    _log("funnel publish: %s" % str(e)[:150])
                try:                                   # 12-23 owner pt 10: time at every stage + what blocks
                    import kino_speed as KSp
                    rel += [x for x in (KSp.write(now=now),) if x]
                except Exception as e:
                    _log("speed publish: %s" % str(e)[:150])
                try:                                   # 12-23 dispatcher pt 9: contacts, acceptances, intros, bookings, money
                    import kino_coordination as KCo0
                    import kino_dispatch as KDp
                    rel += [x for x in (KDp.publish(KCo0._bridge()),) if x]
                except Exception as e:
                    _log("dispatch publish: %s" % str(e)[:150])
                if rel:
                    import kino_coordination as KCo
                    # 12-23: the same lock as every other Bridge writer (three 'git add' clashes on 12-22 without it)
                    with _st().xlock("kino_coordination_round", 900):
                        KCo.commit_push(rel, "radar: kino matchmaking scoreboard + unique-person funnel + stage speed + dispatch")
            except Exception as e:
                _log("publish: %s" % str(e)[:150])
    return why


def loop_alive(now=None):
    """the wake loop looked in the last WAKE_STALE_S (else the radar round runs matchmaking itself)"""
    try:
        return (now or time.time()) - float(json.load(open(WAKE, encoding="utf-8")).get("beat") or 0) < WAKE_STALE_S
    except Exception:
        return False


def loop(first_delay=90):
    import importlib
    import kino_state as KS

    def go():
        importlib.reload(__import__("kino_match")).wake()     # always today's rules, without a restart

    def sale():                                                # 12-22 night (owner: sales as core intelligence): the sales
        importlib.reload(__import__("kino_commerce")).round_()  # are re-read and his real outcomes learnt from
    import threading                                           # its own thread: periodic() never returns
    threading.Thread(target=KS.periodic, args=("commerce_round", 300, sale), kwargs={"lane": "operations",
                     "first_delay": first_delay + 120}, daemon=True, name="commerce_round").start()

    def fast():                                                # 12-23 (owner): hot requests at once, beside the round
        try:
            sys.modules["kino_match"].fast_round()
        except Exception as e:
            _log("FAST failed: %s" % str(e)[:200])

    def research():                                            # 12-23 b (owner pt 2): the provider search, its own lane
        try:
            sys.modules["kino_match"].research_round()
        except Exception as e:
            _log("RESEARCH failed: %s" % str(e)[:200])
    # 12-23 b (owner pt 2: "a 10-second polling interval is not a processing guarantee"): each lane looks every 2 s (file
    # times + a wake event, no model) and runs at once when a request arrived or a step is due; 0 s = no fixed spacing
    threading.Thread(target=KS.periodic, args=("match_fast", 0, fast), kwargs={
        "lane": "operations", "first_delay": first_delay, "tick": FAST_POLL_S,
        "skip": lambda: sys.modules["kino_match"].fast_skip("contact")}, daemon=True, name="match_fast").start()
    threading.Thread(target=KS.periodic, args=("match_research", 0, research), kwargs={
        "lane": "operations", "first_delay": first_delay + 5, "tick": FAST_POLL_S,
        "skip": lambda: sys.modules["kino_match"].fast_skip("research")}, daemon=True, name="match_research").start()
    KS.periodic("match_wake", 60, go, lane="operations", first_delay=first_delay)


# ---------------------------------------------------------------- 12-22 night (owner pts 1 + 7): the whole funnel, measured
# Every stage: what entered, what left, what waits (how many, oldest, why), what was dropped and why - so no valid opportunity
# disappears silently, and the narrowest stage is named. Counts and times only (no model, no meaning read here).
FUNNEL = os.path.join(HERE, "kino_match_funnel.json")


def _age_h(t, now):
    return round((now - float(t)) / 3600, 1) if t else None


def funnel(now=None, path=None, opps=None, deals=None, costs=None):
    now = now or time.time()
    d = load(path)
    P, Mx, R = d["profiles"], list(d["matches"].values()), list((d.get("retired") or {}).values())
    C = collections.Counter
    st = {}

    def stage(name, entered, out, waiting, dropped=None, wait_why=None, oldest=None, note=""):
        st[name] = {"in": entered, "out": out, "waiting": waiting, "oldest_wait_h": oldest,
                    "waiting_why": dict(C(wait_why or []).most_common(6)), "dropped": dict(C(dropped or []).most_common(6)),
                    "note": note}

    prof = list(P.values())
    unread = [p for p in prof if p.get("state") == "unread"]
    stage("1 intake + reading", len(prof), sum(1 for p in prof if p.get("state") != "unread"), len(unread),
          dropped=["not commercial"] * sum(1 for p in prof if p.get("state") == "not_commercial")
          + ["closed: " + str((p.get("closed") or {}).get("why") or "")[:40] for p in prof if p.get("state") == "closed"],
          wait_why=["unread %s" % p.get("side") for p in unread],
          oldest=_age_h(min((float(p.get("first") or p.get("found") or now) for p in unread), default=None), now))
    opn = [p for p in prof if p.get("state") == "open"]
    never = [p for p in opn if not p.get("matched_at")]
    stage("2 matching", len(opn), len(Mx) + len(R), len(never),
          wait_why=["not matched yet (%s)" % p.get("side") for p in never],
          dropped=["retired: no capability evidence"] * len(R),
          oldest=_age_h(min((float(p.get("first") or p.get("found") or now) for p in never), default=None), now),
          note="open profiles: %s" % dict(C(p.get("side") for p in opn)))
    notoff = [m for m in Mx if not m.get("offered") and not m.get("cancelled")]
    stage("3 eligibility + door (before any offer)", len(Mx), sum(1 for m in Mx if m.get("offered")), len(notoff),
          wait_why=[str(m.get("skip") or "next offer round")[:60] for m in notoff if not m.get("skip_final")],
          dropped=[str(m.get("skip") or "")[:60] for m in notoff if m.get("skip_final")]
          + ["cancelled: " + str((m.get("cancelled") or {}).get("why") or "")[:50] for m in Mx if m.get("cancelled")],
          oldest=_age_h(min((m.get("found") or now for m in notoff if not m.get("skip_final")), default=None), now))
    off = [m for m in Mx if m.get("offered") and not m.get("cancelled")]
    if opps is None:
        try:
            import kino_income as KI
            opps = json.load(open(KI.STORE, encoding="utf-8"))["opps"]
        except Exception:
            opps = {}
    unsent = [m for m in off if not m.get("sent")]
    stage("4 his letter / comment (agenda -> sent)", len(off), sum(1 for m in off if m.get("sent")), len(unsent),
          wait_why=["agenda %s" % ((opps.get(m.get("agenda")) or {}).get("status") or "?") for m in unsent],
          oldest=_age_h(min((m.get("offered") or now for m in unsent), default=None), now))
    sent = [m for m in off if m.get("sent")]
    silent = [m for m in sent if not m.get("replied") and not m.get("lost")]
    stage("5 reply", len(sent), sum(1 for m in sent if m.get("replied")), len(silent),
          wait_why=["no answer yet, %s" % ("follow-up due" if now - float(m["sent"]) >= 4 * 86400 else "under 4 days") for m in silent],
          dropped=["lost after sending"] * sum(1 for m in sent if m.get("lost")),
          oldest=_age_h(min((float(m["sent"]) for m in silent), default=None), now))
    rep = [m for m in sent if m.get("replied")]
    stage("6 negotiation -> deal opened", len(rep), sum(1 for m in rep if m.get("deal")), sum(1 for m in rep if not m.get("deal")),
          wait_why=["answered, no deal in his book yet"] * sum(1 for m in rep if not m.get("deal")))
    if deals is None:
        try:
            deals = __import__("kino_brokerage").load()["deals"]
        except Exception:
            deals = {}
    mine = [deals.get(m["deal"]) for m in Mx if m.get("deal") and deals.get(m["deal"])]
    stage("7 agreement -> introduction -> delivery", len(mine), sum(1 for x in mine if x.get("status") == "completed"),
          sum(1 for x in mine if x.get("status") not in ("completed", "void")),
          wait_why=[x.get("status") for x in mine if x.get("status") not in ("completed", "void")],
          dropped=["void"] * sum(1 for x in mine if x.get("status") == "void"))
    paid = [m for m in Mx if m.get("settled")]
    stage("8 money received", len(mine), len(paid), max(0, len(mine) - len(paid)))
    asks = list((d.get("asks") or {}).values())
    stage("research (Muse / Dot)", len(asks), sum(1 for a in asks if a.get("answered")), sum(1 for a in asks if not a.get("answered")),
          wait_why=["asked %s" % a.get("to") for a in asks if not a.get("answered")],
          oldest=_age_h(min((float(a["t"]) for a in asks if not a.get("answered")), default=None), now))
    # the narrowest stage: where the most valid work waits longest (dropped work is reported, not ranked)
    rank = sorted(((v["waiting"] * (1 + (v["oldest_wait_h"] or 0) / 24.0), k) for k, v in st.items() if v["waiting"]), reverse=True)
    if costs is None:
        costs = {}
        try:
            import kino_spend_guard as G
            s_ = G._sum_window(G._load())
            costs = {k: round(v, 2) for k, v in s_.items() if k.startswith("demand") or k == "leads"}
        except Exception:
            pass
    out = {"t": now, "people": people(path, deals, now),                # 12-23 (owner pt 7): the headline is people + money
           "stages": st, "bottleneck": rank[0][1] if rank else "", "rank": [k for _, k in rank[:4]],
           "scoreboard": scoreboard(path, now), "cost_usd_24h": costs,
           "wake": {"alive": loop_alive(now)} if not path else {}}
    if not path:
        try:
            tmp = FUNNEL + ".tmp"
            json.dump(out, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            os.replace(tmp, FUNNEL)
        except Exception:
            pass
    return out
