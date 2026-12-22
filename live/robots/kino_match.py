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
import json
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_match.json")
LOG = os.path.join(HERE, "kino_match.log")
DEMAND_KEEP_S = 7 * 86400        # a request older than this is not matched any more (it has moved on)
SUPPLY_KEEP_S = 21 * 86400       # an offer stays relevant longer
READ_PER_ROUND = 30              # profiles read per round (batched: READ_BATCH per model call)
READ_BATCH = 15
MATCH_PER_ROUND = 6              # profiles put in front of the other side per round (one model call each)
REMATCH_S = 24 * 3600            # an open profile is matched again after a day when the other side grew
OFFERS_PER_DAY = 10              # matches put on his agenda a day (on top of the plain lead releases)
ASKS_PER_DAY = 6                 # research requests to Muse / Dot a day
ASK_DEDUP_S = 48 * 3600
CALLS_PER_DAY = 160              # model calls a day for this engine (reading + matching)
POOL_MAX = 40                    # other-side profiles shown to one matching call
OWN_ACCOUNTS = ("bluesky", "mastodon")
HOLD_FLAG = os.path.join(HERE, "kino_match_hold.flag")   # present = new agenda items wait (the app runs an older agenda)
FRESH_RANK = {"hot": 0, "warm": 1, "warm_ext": 2, "": 3}

FEE_RULE = ("Owner 2026-12-22: you may negotiate a customer service fee, a provider referral fee or a success-based "
            "commission. Adapt it to the local economy, the market and the value of the transaction. Every fee is "
            "transparent and agreed in writing BEFORE any work or introduction; when a provider pays you, the buyer is told. "
            "A provider confirms availability and price before you promise anything to a buyer. Open the deal in your book "
            "(action deal: mode matchmaking or local, method coordination_fee or referral_commission) and record each step. "
            "In a public reply, never name, tag or link the other person before they agree to be introduced. "
            "Owner 2026-12-22 evening: a first PUBLIC comment under a customer's post only says that you can help with what "
            "they asked for and that they may contact you if they are interested - no price, no fee, no link. Fees and "
            "details come once they write to you.")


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
    for k in ("profiles", "matches", "asks", "calls"):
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


def intake(now, leads=None, suppliers=None, path=None):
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
    for u, r in (leads or {}).items():
        sd = side_of(r)
        if not sd:
            continue
        t = float(r.get("posted") or r.get("found") or 0)
        if now - t > (DEMAND_KEEP_S if sd == "demand" else SUPPLY_KEEP_S):
            continue
        new.append({"id": pid(u), "src": "lead", "url": u, "side": sd, "where": r.get("where") or "", "who": r.get("who") or "",
                    "text": str(r.get("text") or "")[:900], "posted": r.get("posted"), "found": r.get("found"),
                    "fresh": r.get("fresh") or "", "lang": r.get("lang") or "", "fp": pid(str(r.get("text") or ""))})
    for i, s in (suppliers or {}).items():
        if s.get("status") != "verified":
            continue
        txt = "%s - %s. Coverage: %s. Availability: %s. Price: %s. Quality: %s" % (
            s.get("name"), s.get("services"), s.get("coverage"), s.get("availability"), s.get("price_for_buyer"),
            s.get("quality"))
        new.append({"id": pid("supplier:" + i), "src": "registry", "url": "supplier:" + i, "side": "supply",
                    "where": "registry", "who": s.get("name") or i, "text": txt[:900], "posted": s.get("verified_at"),
                    "found": s.get("first"), "fresh": "", "lang": "", "fp": pid(txt), "verified": True,
                    "contact": s.get("contact")})

    def f(d):
        n = 0
        for x in new:
            o = d["profiles"].get(x["id"])
            if o and o.get("fp") == x["fp"]:
                o.update({k: x[k] for k in ("fresh", "posted") if x.get(k)})
                continue
            x.update(state="unread", first=now)
            if o:                                          # same post, new words (an edit, a teammate's re-verification)
                x["first"] = o.get("first") or now
            d["profiles"][x["id"]] = x
            n += 1
        for k, o in list(d["profiles"].items()):           # old ones leave the register (their matches stay)
            t = float(o.get("posted") or o.get("found") or o.get("first") or 0)
            if o.get("src") == "lead" and now - t > (DEMAND_KEEP_S if o.get("side") == "demand" else SUPPLY_KEEP_S) + 86400:
                d["profiles"].pop(k, None)
        return n
    return _mut(f, path)


READ_SYS = (
    "You are Kino, a commercial intermediary who connects people who need a service or product with people who offer it, in "
    "any trade, any country, any language. For each numbered post, read what it really is. Answer JSON only: {\"items\": "
    "[{\"n\": number, \"commercial\": true|false (a genuine request to buy / hire, or a genuine offer of a service or product "
    "that someone could pay for - not spam, not a joke, not a political or personal post, not an AI-generated filler), "
    "\"side\": \"demand\"|\"supply\"|\"none\", \"service\": \"what is needed / offered, short, in English\", \"sector\": \"the "
    "trade, one or two English words\", \"city\": \"\" , \"region\": \"\", \"country\": \"ISO 3166 two-letter code or empty\", "
    "\"remote\": \"yes\"|\"no\"|\"unknown\" (can it be done at a distance), \"amount\": number or 0 (budget or price stated), "
    "\"currency\": \"ISO code or empty\", \"urgency\": \"now\"|\"soon\"|\"flexible\"|\"unknown\", \"reliability\": \"what in the "
    "post shows they are real and good (reviews, portfolio, years, business page) or empty\", \"contact_ok\": true|false "
    "(the post itself invites people to get in touch - asks for offers, says DM / write / book), \"why\": \"one line\"}]}. "
    "Location only from what the post or its author's page says - never guessed. Empty when unknown.")


def _ask(system, user):
    import kino_contact_find as CF
    return CF._ask(system, user)


def _refused(t0):
    """2026-12-22 (watch): the hourly background quota refused his calls and each refusal still counted as a call - 100 of the
    day's 160 gone with nothing read. A refusal is not a call: it is given back and the round stops until the next one."""
    try:
        sk = getattr(__import__("robot_warm")._TL, "last_skip", None)
        return bool(sk and sk[0] >= t0 - 0.5)
    except Exception:
        return False


def _calls_left(d, now):
    return CALLS_PER_DAY - int((d.get("calls") or {}).get(_day(now)) or 0)


def _spend(n, now, path):
    def f(d):
        d["calls"] = {k: v for k, v in d["calls"].items() if k >= _day(now - 7 * 86400)}
        d["calls"][_day(now)] = int(d["calls"].get(_day(now)) or 0) + n
    _mut(f, path)


def read_round(now, ask=None, path=None):
    """unread profiles -> his reading (hot / warm first, then the newest)"""
    d = load(path)
    todo = sorted([p for p in d["profiles"].values() if p.get("state") == "unread"],
                  key=lambda p: (p.get("side") != "demand", p.get("src") != "registry", FRESH_RANK.get(p.get("fresh") or "", 3),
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
            res = (ask or _ask)(READ_SYS, user)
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
                o["read"] = {k: x.get(k) for k in ("service", "sector", "city", "region", "remote", "amount", "currency",
                                                   "urgency", "reliability", "contact_ok", "why")}
                o["read"]["country"] = str(x.get("country") or "").upper()[:2]
                o["read_at"] = now
                if not x.get("commercial") or sd == "none":
                    o["state"] = "not_commercial"
                else:
                    o["side"] = sd                         # his reading of the words wins over the radar's guess
                    o["state"] = "open"
        _mut(f, path)
        done += len(items)
    return done


# --------------------------------------------------------------------------------------------- matching
def _place(p):
    r = p.get("read") or {}
    return ", ".join(x for x in (r.get("city"), r.get("region"), r.get("country")) if x) or "place unknown"


def _compatible(a, b):
    """location only, from the fields his reading wrote: same country, or one side works at a distance"""
    ra, rb = a.get("read") or {}, b.get("read") or {}
    ca, cb = ra.get("country") or "", rb.get("country") or ""
    if ra.get("remote") == "yes" and rb.get("remote") in ("yes", "unknown"):
        return True
    if rb.get("remote") == "yes" and ra.get("remote") in ("yes", "unknown"):
        return True
    return bool(ca and ca == cb)


def _line(p):
    r = p.get("read") or {}
    money = ("%s %s" % (r.get("amount"), r.get("currency"))) if r.get("amount") else "no amount"
    return ("[%s] %s | %s | %s | remote %s | %s | urgency %s | %s%s | %s" % (
        p["id"], r.get("service") or "?", r.get("sector") or "?", _place(p), r.get("remote") or "?", money,
        r.get("urgency") or "?", "VERIFIED business. " if p.get("verified") else "", r.get("reliability") or "",
        " ".join(str(p.get("text") or "").split())[:220]))


MATCH_SYS = (
    "You are Kino, a commercial intermediary. One %s is in front of you, and a list from the other side of the market. Pick "
    "the real matches only: the same need, a workable place (same area for a local service, or work at a distance), a budget "
    "and a price that can meet, availability, urgency. Rank for the BUYER first: fit, quality and reliability, price for the "
    "buyer - never for what you could earn. Then say how you would make it happen: whom you write to first (the one you can "
    "reach and who gains most from hearing from you), and how you would earn - a fee the customer pays you, a referral fee or "
    "success commission the provider pays you - sized to the local economy and the deal's value; nothing is assumed, it is "
    "proposed openly and agreed in writing before anything. If nobody fits, say what kind of counterpart is missing and where "
    "it could be found. %s Answer JSON only: {\"matches\": [{\"id\": \"...\", \"fit\": \"strong\"|\"good\", \"why\": \"one "
    "line\"}], \"approach\": \"customer\"|\"provider\"|\"both\"|\"none\", \"earn\": \"how and roughly how much, one line\", "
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


def match_round(now, ask=None, path=None):
    """open profiles not matched yet (or whose other side grew) -> his matching; -> list of (profile id, result)"""
    d = load(path)
    P = d["profiles"]
    opn = [p for p in P.values() if p.get("state") == "open"]
    by_side = {"demand": [p for p in opn if p["side"] == "demand"], "supply": [p for p in opn if p["side"] == "supply"]}

    def due(p):
        other = by_side["supply" if p["side"] == "demand" else "demand"]
        pool = [q for q in other if _compatible(p, q)]
        last = p.get("matched_at")
        if not last:
            return pool, True
        grew = any(float(q.get("read_at") or 0) > float(last) for q in pool)   # someone new on the other side
        return pool, grew and now - float(last) >= REMATCH_S / 4
    todo = []
    for p in opn:
        pool, go = due(p)
        if go:
            todo.append((p, pool))
    # hot / warm demand first, then verified suppliers and the newest
    todo.sort(key=lambda x: (FRESH_RANK.get(x[0].get("fresh") or "", 3), x[0]["side"] != "demand",
                             -float(x[0].get("posted") or x[0].get("found") or 0)))
    out = []
    lessons = _lessons(d)
    for p, pool in todo[:MATCH_PER_ROUND]:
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
        res["matches"] = [m for m in (res.get("matches") or []) if isinstance(m, dict) and m.get("id") in ids
                          and m.get("fit") in ("strong", "good")][:3]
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
                                    "approach": res.get("approach") or "", "earn": str(res.get("earn") or "")[:300],
                                    "sector": ((o or {}).get("read") or {}).get("sector") or "", "found": now,
                                    "from": p["side"], "fresh": p.get("fresh") or ""}
        _mut(f, path)
    return out


# --------------------------------------------------------------------------------------------- action
def door(p, leads=None):
    """-> (channel, contact, note) a permitted way to reach this profile, else None. The same doors as every lead: a public
    reply from his own account where the post invites contact, an address printed at the source, a teammate-verified door."""
    if p.get("src") == "registry":
        # only the door his registry recorded AS the contact (channel email, the detail is one address) - never an address
        # merely seen in the text (12-22 live: a template placeholder 'support@youragency.com' was picked from a note)
        c = p.get("contact") if isinstance(p.get("contact"), dict) else {}
        det = str(c.get("detail") or "").strip()
        if c.get("channel") == "email" and re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", det):
            return "email", det, "address published on their own site (verified at source)"
        return None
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
    return None


def _opp_id(url):
    return "demand:" + re.sub(r"[^A-Za-z0-9]+", "_", str(url))[-90:]


def offer_round(now, path=None, leads=None, to_income=None, opps=None):
    """new matches -> his agenda (one opportunity per person; never twice; a daily ceiling)"""
    import kino_demand as KD
    d = load(path)
    P = d["profiles"]
    if opps is None:
        try:
            import kino_income as KI
            opps = json.load(open(KI.STORE, encoding="utf-8"))["opps"]
        except Exception:
            opps = {}
    today = sum(1 for m in d["matches"].values() if now - float(m.get("offered") or 0) < 86400)
    room = max(0, OFFERS_PER_DAY - today)
    cand = [m for m in d["matches"].values() if not m.get("offered") and not m.get("skip")
            and m["demand"] in P and m["supply"] in P]
    cand.sort(key=lambda m: (m["fit"] != "strong", FRESH_RANK.get(P[m["demand"]].get("fresh") or "", 3), -m["found"]))
    done, upd, taken, attach = [], {}, set(), []
    for m in cand:
        if len(done) >= room:
            break
        dem, sup = P[m["demand"]], P[m["supply"]]
        order = {"provider": [sup, dem], "customer": [dem, sup]}.get(m.get("approach"), [dem, sup])
        target = None
        for t in order:
            dr = door(t, leads)
            if dr and t is sup and dr[0] != "email":
                continue                    # 12-22: a public pitch to a stranger provider stays blocked (friendship rule)
            if dr:
                target = (t, dr)
                break
        if not target:
            upd[m["id"]] = {"skip": "no permitted door to either side yet", "checked": now}
            continue
        t, (ch, contact, dnote) = target
        other = sup if t is dem else dem
        if _opp_id(t["url"]) in (opps or {}) or _opp_id(t["url"]) in taken:
            # he already has this person on his agenda: the new match is attached to that item, never a second one
            upd[m["id"]] = {"skip": "already on his agenda", "agenda": _opp_id(t["url"]), "checked": now}
            attach.append((_opp_id(t["url"]), m, other))
            continue
        tr, orr = t.get("read") or {}, other.get("read") or {}
        role = "CUSTOMER" if t is dem else "PROVIDER"
        note = ("MATCHMAKING - %s side. You write to this %s; the other side: %s (%s, %s) - %s. Why they fit: %s. Your earning "
                "idea: %s. %s %s" % (
                    role.lower(), role.lower(), orr.get("service") or "?", _place(other),
                    "verified business" if other.get("verified") else "public post %s" % other.get("url"),
                    " ".join(str(other.get("text") or "").split())[:300], m.get("why"), m.get("earn") or "to decide",
                    FEE_RULE, dnote))
        p = {"src": "match", "where": t.get("where") if t.get("src") == "lead" else "registry", "text": t.get("text") or "",
             "who": t.get("who") or "", "posted": t.get("posted"), "fresh": t.get("fresh") or "", "lang": t.get("lang") or "",
             "country": tr.get("country") or "", "currency": tr.get("currency") or "", "url": t["url"],
             "title": "Match: %s (%s)" % (tr.get("service") or "?", _place(t)), "channel": ch, "contact": contact}
        v = {"level": "pay", "buyer": "business" if t is sup else "person", "service": "intermediary",
             "budget_stated": float(tr.get("amount") or 0) if t is dem else 0, "budget_currency": tr.get("currency") or "",
             "intent": "hire" if t is dem else "sell", "can_pay": "unknown", "owner_needed": "", "minutes": None,
             "why": note, "_klass": "match_" + (m.get("approach") or "")}
        try:
            oid, st, ev = (to_income or KD._to_income)(p, v, now)
        except Exception as e:
            _log("OFFER %s failed: %s" % (m["id"], str(e)[:150]))
            continue
        taken.add(oid)
        if to_income is None:
            _mark(oid, {"role": "customer" if t is dem else "provider", "other": "%s (%s)" % (orr.get("service") or "?", _place(other)),
                        "other_url": other["url"] if other.get("src") == "lead" else "",
                        "other_site": "" if other.get("src") == "lead" else str(other["url"]).split(":", 1)[-1],
                        "other_verified": bool(other.get("verified")), "other_text": " ".join(str(other.get("text") or "").split())[:400],
                        "why": m.get("why"), "earn": m.get("earn"), "match": m["id"]})
        if to_income is None and os.path.exists(HOLD_FLAG):
            _hold(oid)
        upd[m["id"]] = {"offered": now, "agenda": oid, "agenda_status": st, "to": "customer" if t is dem else "provider",
                        "channel": ch}
        done.append(m["id"])
        _log("OFFER %s -> %s %s via %s (%s)" % (m["id"], "customer" if t is dem else "provider", (tr.get("service") or "")[:60],
                                               ch, st))

    def f(dd):
        for k, x in upd.items():
            if k in dd["matches"]:
                dd["matches"][k].update(x)
    if upd:
        _mut(f, path)
    if attach and to_income is None:
        _attach(attach, now)
    return done


def _hold(oid):
    """12-22: until the app runs the agenda that words a match per side, a new match item waits (status lead_hold_match)"""
    import kino_income as KI

    def f(d):
        o = d["opps"].get(oid)
        if o and o.get("status") == "lead_act":
            o["status"] = "lead_hold_match"
    KI._mut(f)


def asked_url(url, path=None):
    """(who, where) when a matchmaking offer was made to the CUSTOMER who posted `url` (a person publicly asking for a
    service) - owner 12-22: such a person counts as someone who asked, so a short first comment may say he can help"""
    if not url:
        return None
    try:
        d = load(path)
        p = next((x for x in d["profiles"].values() if x.get("url") == url and x.get("side") == "demand"), None)
        if p and p.get("who") and p.get("where") in ("bluesky", "mastodon") and any(
                m.get("demand") == p["id"] and m.get("offered") and m.get("to") == "customer" for m in d["matches"].values()):
            return p["who"], p["where"]
    except Exception:
        pass
    return None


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
                "harvested private contacts; for each find: the public post or page URL, place, price if shown, reliability "
                "signs, the contact route the source itself publishes, and when you saw it. Add finds to your radar file "
                "(leads for customers, suppliers for providers); nobody is contacted by you.")


def ask_round(now, path=None, post=None, done=None):
    """promising profiles with nobody on the other side -> research requests to Muse / Dot (bounded, deduplicated)"""
    d = load(path)
    sent_today = sum(1 for a in d["asks"].values() if now - float(a.get("t") or 0) < 86400)
    room = max(0, ASKS_PER_DAY - sent_today)
    if room <= 0:
        return []
    cand = []
    for p in d["profiles"].values():
        lm = p.get("last_match") or {}
        if p.get("state") != "open" or lm.get("n") or p.get("asked"):
            continue
        if p["side"] == "demand" and (p.get("fresh") or "") not in ("hot", "warm", "warm_ext"):
            continue                                       # a stale request is not worth a teammate's search
        r = p.get("read") or {}
        if r.get("remote") != "yes" and not r.get("country"):
            continue                                       # a local need with no known place: nobody could search for it
        key = "%s|%s|%s|%s" % (p["side"], str(r.get("sector") or "").lower(), r.get("country") or "", str(r.get("city") or "").lower())
        if now - float((d["asks"].get(key) or {}).get("t") or 0) < ASK_DEDUP_S:
            continue
        cand.append((p, key, lm.get("missing") or ""))
    cand.sort(key=lambda x: (x[0]["side"] != "demand", FRESH_RANK.get(x[0].get("fresh") or "", 3), not x[0].get("verified")))
    out = []
    for p, key, missing in cand[:room]:
        if key in {k for _, k in out}:
            continue
        r = p.get("read") or {}
        local = r.get("remote") != "yes"
        to = "muse" if (local or p.get("where") in ("facebook", "radar")) else "dot"
        want = "providers" if p["side"] == "demand" else "customers (open public requests)"
        subj = "FIND %s: %s - %s" % (want.split(" ")[0].upper(), r.get("service") or "?", _place(p))
        body = ("Matchmaking (owner 12-22: Kino connects both sides of every market). %s %s, %s.\nWhat I need: %s for this, "
                "%s; urgency %s%s.\nThe %s: %s\n%s\n%s" % (
                    "A customer needs" if p["side"] == "demand" else "A provider offers", r.get("service") or "?", _place(p),
                    want, "near " + _place(p) if local else "anywhere (work at a distance)", r.get("urgency") or "?",
                    (", budget %s %s" % (r.get("amount"), r.get("currency"))) if r.get("amount") else "",
                    "request" if p["side"] == "demand" else "offer", p["url"] if p.get("src") == "lead" else p.get("who"),
                    ("My own idea of where to look: " + missing) if missing else "", ASK_SYS_NOTE))
        try:
            mid = (post or _post)(to, subj, body, p["url"] if p.get("src") == "lead" else None, now)
        except Exception as e:
            _log("ASK failed %s: %s" % (p["id"], str(e)[:150]))
            continue
        out.append((p["id"], key))
        _log("ASK %s %s -> %s %s" % (p["side"], (r.get("service") or "")[:50], to, mid))

        def f(dd, p=p, key=key, to=to, mid=mid):
            dd["asks"][key] = {"t": now, "to": to, "msg": mid, "profile": p["id"]}
            if p["id"] in dd["profiles"]:
                dd["profiles"][p["id"]]["asked"] = {"t": now, "to": to, "msg": mid}
        _mut(f, path)
    return out


def _post(to, subject, body, lead_id, now):
    import kino_coordination as KCo
    m = KCo.new_msg(to, "research_request", subject, body, lead_id=lead_id, priority="high", expires_h=48, now=now)
    rel = KCo.write_files([m])
    if not KCo.commit_push(rel, "coordination: kino matchmaking research request"):
        raise RuntimeError("push failed")
    try:
        if to == "dot":
            KCo.doorbell([m])
    except Exception:
        pass
    return m["id"]


# --------------------------------------------------------------------------------------------- tracking + learning
def track(now, path=None, opps=None, deals=None):
    """agenda + deal book -> each match's stage (pursued = he wrote; deal = opened in his book; settled = money confirmed)"""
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
    d = load(path)
    P = d["profiles"]
    upd = {}
    claimed = {m.get("deal") for m in d["matches"].values() if m.get("deal")}   # one deal belongs to one match only
    for k, m in sorted(d["matches"].items(), key=lambda kv: (not kv[1].get("offered"), kv[1].get("found") or 0)):
        if not m.get("agenda"):
            continue
        o = (opps or {}).get(m["agenda"]) or {}
        x = {}
        st = str(o.get("status") or "")
        if st in ("applied", "won", "done", "delivered", "paid") and not m.get("pursued") and m.get("offered"):
            # only the match his letter was about (an option attached to the same item is not pursued by that letter)
            x["pursued"] = float(o.get("applied") or now)
        if st in ("lost", "lead_skip", "dropped", "expired") and not m.get("lost"):
            x["lost"] = now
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
        if x:
            upd[k] = x
    if upd:
        def f(dd):
            for k, x in upd.items():
                if k in dd["matches"]:
                    dd["matches"][k].update(x)
        _mut(f, path)
    return len(upd)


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
            "matches": len(d["matches"]), "offered": sum(1 for m in M if m.get("offered")),
            "pursued": sum(1 for m in M if m.get("pursued")), "deals": sum(1 for m in M if m.get("deal")),
            "settled": sum(1 for m in M if m.get("settled")), "revenue": rev,
            "research_asks": len(d["asks"]), "calls_today": int(d["calls"].get(_day(now)) or 0)}


def publish(bridge=None, path=None, now=None):
    """the scoreboard + open matches (business facts, public post links) -> radar/kino-matches.json for Dot's review"""
    import kino_coordination as KCo
    bridge = bridge or KCo._bridge()
    d = load(path)
    P = d["profiles"]

    def pub(p):
        r = p.get("read") or {}
        return {"side": p.get("side"), "service": r.get("service"), "sector": r.get("sector"), "place": _place(p),
                "source": p["url"] if p.get("src") == "lead" else "verified supplier registry", "fresh": p.get("fresh")}
    body = json.dumps({"schema_version": 1, "by": "kino", "scoreboard": scoreboard(path, now),
                       "matches": [dict({k: m.get(k) for k in ("fit", "why", "approach", "earn", "found", "offered", "to",
                                                                "channel", "pursued", "deal", "settled", "skip")},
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


# --------------------------------------------------------------------------------------------- one round
def round_(now=None, ask=None, path=None):
    """the demand loop calls this every round (reloaded live): intake -> read -> match -> offer -> ask -> track"""
    now = now or time.time()
    R = {}
    with _st().xlock("kino_match_round", 900):
        R["new"] = intake(now, path=path)
        R["read"] = read_round(now, ask, path)
        mr = match_round(now, ask, path)
        R["matched"] = sum(1 for _, r in mr if r["matches"])
        R["offered"] = len(offer_round(now, path))
        R["asked"] = len(ask_round(now, path))
        R["tracked"] = track(now, path)
    if any(R.values()):
        _log("ROUND %s | %s" % (R, scoreboard(path, now)))
    return R
