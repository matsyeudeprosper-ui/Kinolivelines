"""kino_dispatch.py (2026-12-23, owner: "build the dispatcher immediately, but make it universal across all trades, countries
and languages" - 9 points).

The dispatcher sits INSIDE the existing matchmaking (kino_match): his matching judges who fits (any trade, any language, his
model - no word list); this file only decides the ORDER in which confirmed providers get a request, how long each has to
answer, and when the next one gets it. Nothing here writes to a person; every message still goes through his agenda
(kino_income / kino_agenda), his Facebook orders to Muse (kino_fb) and every send gate as before.

    Free plan (pt 1)   a provider joins by a WRITTEN agreement on record: no subscription, a success fee only if one was
                       agreed (its words quoted), evidence where it can be read again. agree() refuses anything else.
    order (pt 5)       suitability (his fit), availability shown, quality, price within budget, reliability (their own
                       answer record) - fairness (fewer recent offers) and a future plan level only break ties. No caps.
    one at a time (4)  the provider at the head has a short deadline by urgency; a decline, "unavailable" or no answer
                       in time -> the next one at once (the earlier conversation stays open: a late yes is still welcome).
    mandates (pt 3)    a member's / provider's mandate is a FIRST-OFFER WINDOW (same short deadline), then the request
                       joins the pool - unless their written agreement says exclusive. A refusal ends the window at once.
    empty pool (pt 2)  a real request with nobody to offer it to is marked "recruiting": his provider search and his
                       teammates' research run for it even when the background share is tight (kino_match._live_round).
    metrics (pt 9)     contacts, provider offers / acceptances / declines / no answers, introductions, bookings,
                       completions, revenue - from the match store and the deal book (never estimated).
"""
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_dispatch.json")
LOG = os.path.join(HERE, "kino_dispatch.log")
PUBLISH = "radar/kino-dispatch.json"

# pt 4: short, urgency-dependent deadlines (the urgency is his reading of the request: now / soon / flexible / unknown)
DEADLINE_S = {"now": 3600, "soon": 4 * 3600, "unknown": 8 * 3600, "flexible": 24 * 3600}
FEE_KINDS = ("percent", "fixed", "none")
FREE_PLAN = ("Kinoverse Free plan: no subscription and nothing to pay to join. Kino sends you customer requests that fit "
             "your service and area; you accept or decline each one, no obligation. A success fee is due only on a booking "
             "you completed with a customer Kino introduced - its amount is agreed with you in writing before any "
             "introduction. You can stop at any time.")
OUTCOMES = ("accepted", "declined", "unavailable", "no_answer")


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), line))
    except Exception:
        pass


def _st():
    import kino_state as KS
    return KS


def _fix(d):
    d = d if isinstance(d, dict) else {}
    for k in ("agreements", "demands", "events"):
        if not isinstance(d.get(k), (dict, list)):
            d[k] = [] if k == "events" else {}
    return d


def load(path=None):
    if path is None:
        return _fix(_st().read(STORE, default=dict) or {})
    try:
        return _fix(json.load(open(path, encoding="utf-8")))
    except Exception:
        return _fix({})


def _mut(fn, path=None):
    if path is None:
        out = []
        _st().update(STORE, lambda d: out.append(fn(_fix(d))), default=dict)
        return out[0] if out else None
    d = load(path)
    r = fn(d)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return r


def _event(d, kind, now, **kw):
    d["events"].append(dict(kw, kind=kind, t=now))
    d["events"] = d["events"][-3000:]


# --------------------------------------------------------------------------------------------- Free plan agreements (pt 1)
def provider_key(p):
    """one key per provider, whatever the source: a registry supplier, a member (their Kino code), a public post"""
    p = p or {}
    return str(p.get("url") or p.get("id") or "")


def agree(provider, terms, evidence, fee_kind="none", fee_value=0, fee_currency="", first_offer=False, exclusive=False,
          by="kino", now=None, path=None):
    """a provider's written yes to the Free plan -> "" or why refused. terms = their agreed words (quoted), evidence = where
    it can be read again (an email subject + date, a message id, a page). No subscription exists on this plan."""
    now = now or time.time()
    provider, terms, evidence = str(provider or "").strip(), str(terms or "").strip(), str(evidence or "").strip()
    if not provider:
        return "which provider? (their key: supplier:<id>, member:<code> or their post url)"
    if not terms or not evidence:
        return "a written agreement needs their agreed terms (quoted) and the evidence where it can be read again"
    fee_kind = str(fee_kind or "none").lower()
    if fee_kind not in FEE_KINDS:
        return "fee_kind must be percent, fixed or none"
    try:
        fv = float(fee_value or 0)
    except Exception:
        return "fee_value must be a number"
    if fee_kind != "none" and fv <= 0:
        return "a success fee needs its agreed amount (or fee_kind none)"
    if fee_kind == "fixed" and not str(fee_currency or "").strip():
        return "a fixed fee needs its currency"
    rec = {"provider": provider, "plan": "free", "subscription": False, "terms": terms[:1500], "evidence": evidence[:400],
           "fee": {"kind": fee_kind, "value": fv, "currency": str(fee_currency or "").upper()[:3], "due": "on_completed_booking"},
           "first_offer": bool(first_offer), "exclusive": bool(exclusive), "by": by, "at": now}

    def f(d):
        old = d["agreements"].get(provider)
        if old and not old.get("withdrawn"):
            rec["first_at"] = old.get("first_at") or old.get("at")
        d["agreements"][provider] = rec
        _event(d, "agreement", now, provider=provider, fee=rec["fee"]["kind"])
    _mut(f, path)
    _log("AGREE %s free plan, fee %s %s%s" % (provider, fee_kind, fv or "", " exclusive" if exclusive else ""))
    return ""


def withdraw(provider, why, now=None, path=None):
    now = now or time.time()

    def f(d):
        a = d["agreements"].get(str(provider))
        if not a:
            return False
        a["withdrawn"] = {"t": now, "why": str(why or "")[:300]}
        _event(d, "withdrawn", now, provider=str(provider))
        return True
    return "" if _mut(f, path) else "no agreement on record for %s" % provider


def member_agreements(fb=None):
    """a member who said yes on her consent card has joined (her card: Kino proposes each serious customer, she only
    accepts or refuses; no fee was ever named to her -> fee none). Key = member:<her Kino code>."""
    if fb is None:
        try:
            import kino_fb as KF
            fb = KF.load()
        except Exception:
            return {}
    import hashlib
    out = {}
    for u, c in (fb.get("clients") or {}).items():
        c = c or {}
        if c.get("consent") != "yes" or c.get("house"):
            continue
        code = "k" + hashlib.sha1(("kino_fb:" + str(u)).encode()).hexdigest()[:6]
        out["member:" + code] = {"provider": "member:" + code, "plan": "free", "subscription": False, "member": True,
                                 "terms": "consent card: Kino proposes each serious customer, the member accepts or refuses",
                                 "evidence": "consent card %s" % (c.get("card") or ""), "fee": {"kind": "none", "value": 0},
                                 "first_offer": True, "exclusive": False}
    return out


def agreements(path=None, fb=None):
    a = {k: v for k, v in load(path)["agreements"].items() if not v.get("withdrawn")}
    if not (path and fb is None):
        a.update(member_agreements(fb))
    return a


# --------------------------------------------------------------------------------------------- deadlines + mandates (pt 3, 4)
def deadline_s(dem):
    return DEADLINE_S.get(str(((dem or {}).get("read") or {}).get("urgency") or "unknown"), DEADLINE_S["unknown"])


def mandate_key(mt):
    mt = mt or {}
    if mt.get("member"):
        return "member:" + str(mt["member"])
    return str(mt.get("url") or mt.get("provider") or "")


def mandate_due(p, now, agr, declined=False):
    """-> why the mandate ends now, or "" while its first-offer window runs. Exclusive only by a written agreement."""
    mt = (p or {}).get("mandate") or {}
    if not mt:
        return ""
    a = agr.get(mandate_key(mt)) or {}
    if a.get("exclusive"):
        return ""                                          # pt 3: an actual exclusivity agreement is respected
    if declined:
        return "they declined it"
    since = float(mt.get("since") or now)
    if now - since >= deadline_s(p):
        return "first-offer window ended (%d min, urgency %s)" % (deadline_s(p) // 60,
                                                                  (p.get("read") or {}).get("urgency") or "unknown")
    return ""


# --------------------------------------------------------------------------------------------- the order (pt 5)
def _num(x):
    try:
        return float(x)
    except Exception:
        return 0.0


def _record(d, key, now):
    """their own answer record: offers, yes, no / no answer (reliability), offers in the last 7 days (fairness)"""
    r = {"offers": 0, "yes": 0, "no": 0, "week": 0}
    for e in d["events"]:
        if e.get("provider") != key:
            continue
        if e["kind"] == "offer":
            r["offers"] += 1
            r["week"] += now - float(e.get("t") or 0) < 7 * 86400
        elif e["kind"] == "accepted":
            r["yes"] += 1
        elif e["kind"] in ("declined", "unavailable", "no_answer"):
            r["no"] += 1
    return r


def rank_key(m, dem, sup, agr, rec):
    """lower = first. Suitability, availability, quality, price, reliability; fairness and plan level only after."""
    ev = m.get("evidence") or {}
    dr, sr = (dem or {}).get("read") or {}, (sup or {}).get("read") or {}
    budget, price = _num(dr.get("amount")), _num(sr.get("amount"))
    same_cur = (dr.get("currency") or "") == (sr.get("currency") or "")
    price_k = 0 if not (budget and price and same_cur) else (0 if price <= budget else 1)
    reliab = (rec["yes"] + 1.0) / (rec["yes"] + rec["no"] + 2.0)
    return (0 if m.get("fit") == "strong" else 1,                       # suitability (his judgement)
            0 if str(ev.get("availability") or "").strip() else 1,     # availability shown
            0 if provider_key(sup) in agr else 1,                       # on the Free plan = can receive it now
            0 if (sup or {}).get("verified") else 1,                    # quality: checked at their own pages
            0 if str(ev.get("experience") or "").strip() else 1,        # quality: experience shown
            price_k,                                                    # price within the stated budget
            -round(reliab, 2),                                          # reliability: their answer record
            rec["week"],                                                # fairness: fewer recent offers first (tie-break)
            -int((agr.get(provider_key(sup)) or {}).get("level") or 0),  # a future plan level (tie-break only)
            -float(m.get("found") or 0))


# --------------------------------------------------------------------------------------------- the round
def _closed_by(m, opps, cancelled):
    """the head's own end: his agenda item cancelled / declined before or after a message"""
    st = str(((opps or {}).get(m.get("agenda") or "") or {}).get("status") or "")
    return st in cancelled


def answer(match_id, outcome, evidence="", now=None, path=None):
    """Kino records what the provider at the head answered: accepted | declined | unavailable (evidence = their words /
    message). accepted also needs the deal step provider_confirmed for the customer side to move (kino_match.track)."""
    now = now or time.time()
    outcome = str(outcome or "").lower()
    if outcome not in ("accepted", "declined", "unavailable"):
        return "outcome must be accepted, declined or unavailable"
    if not str(evidence or "").strip():
        return "their answer needs evidence (their words, a message id)"

    def f(d):
        for dem, s in d["demands"].items():
            h = s.get("head") or {}
            if h.get("match") == match_id:
                s.setdefault("answers", {})[match_id] = {"outcome": outcome, "evidence": str(evidence)[:300], "t": now}
                return True
        return False
    return "" if _mut(f, path) else "%s is not a provider offer the dispatcher is waiting on" % match_id


def round_(now=None, mpath=None, path=None, opps=None, leads=None, door=None, fb=None):
    """-> {"queued", "released", "timeouts", "declines", "recruiting", "lapsed"}; run by kino_match before offer_round"""
    import kino_match as KM
    now = now or time.time()
    if opps is None:
        try:
            import kino_income as KI
            opps = json.load(open(KI.STORE, encoding="utf-8"))["opps"]
        except Exception:
            opps = {}
    agr = agreements(path, fb)
    door = door or (lambda p: KM.door(p, leads))
    D = load(path)
    M = KM.load(mpath)
    P, MS = M["profiles"], M["matches"]
    R = {"queued": 0, "released": 0, "timeouts": 0, "declines": 0, "recruiting": 0, "lapsed": 0, "accepted": 0}
    mupd, pupd, dupd, events = {}, {}, {}, []

    # 1. mandates: a first-offer window, then the pool (pt 3)
    try:
        props = (fb if fb is not None else (__import__("kino_fb").load() if mpath is None else {})).get("props") or {}
    except Exception:
        props = {}
    for k, p in P.items():
        if not p.get("mandate") or p.get("side") != "demand":
            continue
        eid = str(p.get("url") or "")[3:] if str(p.get("url") or "").startswith("fb:") else ""
        why = mandate_due(p, now, agr, declined=((props.get(eid) or {}).get("status") == "no"))
        if why:
            pupd[k] = {"mandate": None, "mandate_lapsed": dict(p["mandate"], t=now, why=why)}
            events.append(("mandate_lapsed", {"demand": k, "provider": mandate_key(p["mandate"]), "why": why}))
            R["lapsed"] += 1

    # 2. per request: who has it now, who is next (pt 4, 5)
    by_dem = {}
    for m in MS.values():
        if m.get("cancelled") or m.get("after_provider") or m["demand"] not in P or m.get("supply") not in P:
            continue
        by_dem.setdefault(m["demand"], []).append(m)
    for dk, ms in by_dem.items():
        dem = P[dk]
        if dem.get("state") != "open" or dem.get("closed") or (dem.get("mandate") and dk not in pupd):
            continue
        s = dict(D["demands"].get(dk) or {})
        tried = dict(s.get("tried") or {})
        head = dict(s.get("head") or {})
        if any(m.get("provider_ok") for m in ms):              # a provider said yes: the request is served, others wait
            ok = next(m for m in ms if m.get("provider_ok"))
            if s.get("state") != "accepted":
                s.update(state="accepted", accepted={"match": ok["id"], "t": float(ok["provider_ok"])})
                events.append(("accepted", {"demand": dk, "match": ok["id"], "provider": provider_key(P[ok["supply"]])}))
                R["accepted"] += 1
            for m in ms:
                if m is not ok and not m.get("offered") and not m.get("queued"):
                    mupd[m["id"]] = {"queued": "another provider already accepted this request"}
            dupd[dk] = s
            continue
        # the head's outcome
        if head.get("match"):
            hm = MS.get(head["match"]) or {}
            ans = (s.get("answers") or {}).get(head["match"]) or {}
            out = ""
            if ans.get("outcome") in ("declined", "unavailable"):
                out = ans["outcome"]
            elif hm.get("cancelled") or _closed_by(hm, opps, KM.CANCELLED):
                out = "declined"
            elif hm.get("offered") and hm.get("to") == "provider" and now >= float(head.get("due") or 0) > 0:
                out = "no_answer"
            elif not hm:
                out = "declined"
            elif not hm.get("offered") and (hm.get("skip_final") or now - float(head.get("t") or now) >= max(
                    deadline_s(dem), 6 * 3600)):
                out = "not_sent"                               # his offer to them never went out: the next one gets it
            if out:
                tried[head["match"]] = {"out": out, "t": now, "provider": head.get("provider")}
                events.append((out, {"demand": dk, "match": head["match"], "provider": head.get("provider")}))
                R["timeouts" if out in ("no_answer", "not_sent") else "declines"] += 1
                _log("NEXT %s: %s %s -> next provider" % (dk, head.get("provider"), out))
                head = {}
        # the queue: reachable providers (an email door that invites enquiries, or a member on the Free plan)
        cand = [m for m in ms if m["id"] not in tried]
        reach = []
        for m in cand:
            sup = P[m["supply"]]
            dr = door(sup)
            if (dr and dr[0] == "email") or provider_key(sup) in agr:
                reach.append(m)
        reach.sort(key=lambda m: rank_key(m, dem, P[m["supply"]], agr, _record(D, provider_key(P[m["supply"]]), now)))
        if head.get("match") and head["match"] not in {m["id"] for m in reach}:
            head = {}
        if not head and reach:
            m0 = reach[0]
            head = {"match": m0["id"], "provider": provider_key(P[m0["supply"]]), "t": now}
            if m0.get("queued"):
                mupd.setdefault(m0["id"], {})["queued"] = None
                R["released"] += 1
        hm = MS.get(head.get("match") or "") or {}
        if head and hm.get("offered") and hm.get("to") == "provider" and not head.get("due"):
            head["due"] = float(hm["offered"]) + deadline_s(dem)           # the clock runs from the message to them
            events.append(("offer", {"demand": dk, "match": hm["id"], "provider": head["provider"]}))
        for m in reach[1:] if head else []:
            if m["id"] != head.get("match") and not m.get("offered") and not m.get("queued"):
                mupd[m["id"]] = {"queued": "waiting: %s has this request first (until its answer or deadline)" % head["provider"]}
                R["queued"] += 1
        if head.get("match") and (MS.get(head["match"]) or {}).get("queued"):
            mupd.setdefault(head["match"], {})["queued"] = None
        # pt 2: nobody left to offer it to -> recruiting (his search + his teammates run for it, see kino_match._live_round)
        # (a provider with no permitted door is no one to offer it to either)
        state = "offered" if head.get("due") else "ready" if head else "recruiting"
        if state == "recruiting" and s.get("state") != "recruiting":
            events.append(("recruiting", {"demand": dk}))
        R["recruiting"] += state == "recruiting"
        s.update(state=state, head=head, tried=tried, t=now)
        dupd[dk] = s
    # requests matched with nobody at all are recruiting too (pt 2)
    for dk, p in P.items():
        if p.get("side") == "demand" and p.get("state") == "open" and not p.get("closed") and dk not in by_dem \
                and p.get("matched_at") and not (p.get("last_match") or {}).get("n") and p.get("privacy") == "ok" \
                and KM.outside_ok(p) and not p.get("mandate"):
            s = dict(D["demands"].get(dk) or {})
            if s.get("state") != "recruiting":
                events.append(("recruiting", {"demand": dk}))
            s.update(state="recruiting", t=now)
            dupd[dk] = s
            R["recruiting"] += 1

    if mupd or pupd:
        def fm(dd):
            for k, x in mupd.items():
                if k in dd["matches"]:
                    for kk, v in x.items():
                        if v is None:
                            dd["matches"][k].pop(kk, None)
                        else:
                            dd["matches"][k][kk] = v
            for k, x in pupd.items():
                if k in dd["profiles"]:
                    dd["profiles"][k].update(x)
        KM._mut(fm, mpath)

    def fd(d):
        for k, s in dupd.items():
            d["demands"][k] = s
        for kind, kw in events:
            _event(d, kind, now, **kw)
    if dupd or events:
        _mut(fd, path)
    if any(R.values()):
        _log("ROUND %s" % R)
    return R


def recruiting(path=None):
    return {k for k, s in load(path)["demands"].items() if s.get("state") == "recruiting"}


# --------------------------------------------------------------------------------------------- the numbers (pt 9)
def metrics(mpath=None, path=None, deals=None, fb=None, now=None):
    """real counts only: a contact = a message that went out; an acceptance = a provider's confirmation on record;
    a booking = the buyer's yes on record; a completion = delivered; revenue = money settled"""
    import kino_match as KM
    now = now or time.time()
    M = KM.load(mpath)
    D = load(path)
    if deals is None:
        try:
            import kino_brokerage as KB
            deals = KB.load()["deals"]
        except Exception:
            deals = {}
    P = M["profiles"]
    sent = [m for m in M["matches"].values() if m.get("sent")]
    people = {((P.get(m["demand"] if m.get("to") == "customer" else m["supply"]) or {}).get("url")) for m in sent} - {None}
    mdeals = [x for x in (deals or {}).values() if x.get("mode") in ("matchmaking", "local", "managed")]
    steps = lambda x: x.get("steps") or {}
    rev = {}
    for x in mdeals:
        s = steps(x).get("settled")
        if s:
            rev[s.get("currency") or "?"] = round(rev.get(s.get("currency") or "?", 0) + _num(s.get("amount")), 2)
    ev = {}
    for e in D["events"]:
        ev[e["kind"]] = ev.get(e["kind"], 0) + 1
    fbi = {}
    try:
        F = fb if fb is not None else (__import__("kino_fb").load() if mpath is None else {})
        fbi = F.get("intros") or {}
    except Exception:
        pass
    return {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
            "contacts": len(sent), "people_contacted": len(people),
            "provider_offers": sum(1 for m in sent if m.get("to") == "provider"),
            "provider_acceptances": sum(1 for m in M["matches"].values() if m.get("provider_ok")),
            "provider_declines": ev.get("declined", 0) + ev.get("unavailable", 0), "provider_no_answer": ev.get("no_answer", 0),
            "introductions": sum(1 for m in sent if m.get("after_provider"))
            + sum(1 for i in fbi.values() if i.get("sent")),
            "facebook_intros_ordered": len(fbi),
            "bookings": sum(1 for x in mdeals if "buyer_agreed" in steps(x) or "converted" in steps(x)),
            "completions": sum(1 for x in mdeals if "delivered" in steps(x) or x.get("status") == "completed"),
            "revenue_settled": rev,
            "free_plan_providers": len(agreements(path, fb if mpath else None)),
            "recruiting_requests": sum(1 for s in D["demands"].values() if s.get("state") == "recruiting"),
            "waiting_on_provider": sum(1 for s in D["demands"].values() if s.get("state") == "offered"),
            "mandates_lapsed": ev.get("mandate_lapsed", 0)}


def board(path=None, now=None):
    """what he sees: each request in dispatch, who has it, until when, who is next"""
    now = now or time.time()
    out = []
    for k, s in load(path)["demands"].items():
        h = s.get("head") or {}
        out.append({"request": k, "state": s.get("state"), "provider_now": h.get("provider") or "",
                    "answer_by": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(h["due"])) if h.get("due") else "",
                    "tried": [{"provider": v.get("provider"), "out": v.get("out")} for v in (s.get("tried") or {}).values()]})
    return out


def publish(bridge, path=None):
    """the numbers + Free plan terms for Muse and Dot (no names, no contacts)"""
    body = {"schema_version": 1, "written_by": "kino", "free_plan": FREE_PLAN, "deadlines_min": {k: v // 60 for k, v in
                                                                                                DEADLINE_S.items()},
            "metrics": metrics(path=path)}
    p = os.path.join(bridge, PUBLISH)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    old = ""
    try:
        old = open(p, encoding="utf-8").read()
    except Exception:
        pass
    new = json.dumps(body, ensure_ascii=False, indent=1)
    if json.loads(old or "{}").get("metrics", {}).get("at") and \
            {k: v for k, v in json.loads(old)["metrics"].items() if k != "at"} == {k: v for k, v in body["metrics"].items() if k != "at"}:
        return None                                       # nothing changed: no commit
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(new)
    return PUBLISH
