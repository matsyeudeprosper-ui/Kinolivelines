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
# 12-23 b (owner pt 1: "start provider response deadlines only after confirmed delivery ... an unsent offer must never block
# a hot opportunity for six hours"): the answer clock starts at the DELIVERED message (match "sent"); an offer still on his
# agenda with no message out gets this long before the next provider gets the request (and his unsent item is withdrawn)
UNSENT_S = {"now": 20 * 60, "soon": 3600, "unknown": 2 * 3600, "flexible": 4 * 3600}
LIVE_AGENDA = ("lead_act", "lead_hold_match")       # an agenda item not acted on yet (no message out): safe to withdraw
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
          by="kino", now=None, path=None, regulated=None, suppliers=None):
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
    if fee_kind != "none":
        # 12-24 (Dot, a German law firm): a regulated profession whose referral-fee rules are restricted or unknown never
        # gets fee terms recorded - the gate is here, not only in his notes
        # FAILS CLOSED (Dot + Kino review): unknown identity, a non-registry provider, an unreadable registry or a missing
        # classification refuse fee terms; a test passes its own suppliers (a test path never reads the live registry)
        try:
            import kino_suppliers as KS
            why = KS.fee_blocked(regulated) if regulated is not None else \
                KS.fee_check(provider, suppliers if suppliers is not None else ({} if path else None))
        except Exception as e:
            why = "the fee check failed (%s)" % str(e)[:80]
        if why:
            return "no fee terms for this provider: %s (record fee_kind none)" % why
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


def unsent_s(dem):
    return UNSENT_S.get(str(((dem or {}).get("read") or {}).get("urgency") or "unknown"), UNSENT_S["unknown"])


def has_agreement(sup, agr=None, path=None):
    """pt 3 (owner: "enforce that agreement technically before any introduction"): a provider's written Free plan yes on
    record (or a member's consent card) - the one key every introduction path checks"""
    agr = agreements(path) if agr is None else agr
    return provider_key(sup) in agr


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


def round_(now=None, mpath=None, path=None, opps=None, leads=None, door=None, fb=None, withdraw=None):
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
    mupd, pupd, dupd, events, withdraw_items = {}, {}, {}, [], []
    book = leads
    if book is None and mpath is None:
        try:
            book = __import__("kino_demand")._j(None).get("leads") or {}
        except Exception:
            book = None

    _SR = []

    def _sreg():
        if not _SR:
            try:
                _SR.append(__import__("kino_suppliers").load()["suppliers"] if mpath is None else {})
            except Exception:
                _SR.append({})
        return _SR[0]

    def not_real(p):
        """12-23 b (pt 8 review): his own context check said no (a joke, not a buyer, contact not welcome, closed) -> no
        provider is recruited for it; it is counted apart, never as a request waiting for a provider"""
        if book is None or p.get("src") == "fb":
            return ""
        r = book.get(p.get("url"))
        if not r:
            return "no longer in his records"
        if r.get("unresolved") is False:
            return "already solved"
        c = r.get("ctx") if isinstance(r.get("ctx"), dict) else {}
        for k, why in (("genuine_buyer", "not a genuine buyer"), ("still_open", "no longer open"),
                       ("contact_ok", "contact not welcome")):
            if c.get(k) is False:
                return why
        return ""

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
            # pt 2: ONE assignment per request - the first yes on record keeps it, whatever lane or worker saw it; a later
            # yes is a late acceptance: recorded (he thanks them, keeps them for the next request), never a second booking
            prev = (s.get("accepted") or {}).get("match")
            ok = MS.get(prev) if prev and (MS.get(prev) or {}).get("provider_ok") else \
                min((m for m in ms if m.get("provider_ok")), key=lambda m: float(m["provider_ok"]))
            if s.get("state") != "accepted":
                s.update(state="accepted", accepted={"match": ok["id"], "t": float(ok["provider_ok"])})
                events.append(("accepted", {"demand": dk, "match": ok["id"], "provider": provider_key(P[ok["supply"]])}))
                R["accepted"] += 1
            for m in ms:
                if m is not ok and m.get("provider_ok") and m["id"] not in (s.get("late") or {}):
                    s.setdefault("late", {})[m["id"]] = {"t": now, "provider": provider_key(P[m["supply"]])}
                    events.append(("late_yes", {"demand": dk, "match": m["id"], "provider": provider_key(P[m["supply"]])}))
                    mupd[m["id"]] = {"late_yes": "the request was already given to an earlier yes - thank them, no booking"}
                    _log("LATE YES %s on %s: kept for the next request, no second booking" % (m["id"], dk))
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
            elif hm.get("sent") and hm.get("to") == "provider" and now >= float(head.get("due") or 0) > 0:
                out = "no_answer"
            elif not hm:
                out = "declined"
            elif not hm.get("sent") and (hm.get("skip_final") or now - float(head.get("t") or now) >= unsent_s(dem)):
                out = "not_sent"                               # pt 1: his message to them never went out in time: next one
                if hm.get("behind") and str(hm.get("skip") or "").startswith("waits:"):
                    # 12-24 (ChatGPT 20:14: "one business conversation does not lose distinct customer requests"): it only
                    # waited behind his first message to that business - the customer moves on, but this provider
                    # comes back into the queue once that first message is sent (or dropped)
                    out = "business_busy"
                if hm.get("offered") and hm.get("agenda"):
                    withdraw_items.append((hm["id"], hm["agenda"]))
            if out:
                tried[head["match"]] = {"out": out, "t": now, "provider": head.get("provider")}
                events.append((out, {"demand": dk, "match": head["match"], "provider": head.get("provider")}))
                R["timeouts" if out in ("no_answer", "not_sent", "business_busy") else "declines"] += 1
                _log("NEXT %s: %s %s -> next provider" % (dk, head.get("provider"), out))
                head = {}
        # the queue: reachable providers (an email door that invites enquiries, or a member on the Free plan)
        for k in [k for k, v in tried.items() if v.get("out") == "business_busy"]:
            bm = MS.get(str((MS.get(k) or {}).get("behind") or "")) or {}
            if not bm or bm.get("sent") or bm.get("cancelled"):
                tried.pop(k)                               # the business is free again: this request is not lost
        cand = [m for m in ms if m["id"] not in tried]
        reach = []
        for m in cand:
            sup = P[m["supply"]]
            dr = door(sup)
            # 12-23 eve (owner: replace the email-only restriction with universal routing): any open verified channel
            if dr or provider_key(sup) in agr:
                reach.append(m)
        # 12-25 (owner, added value): after suitability and shown availability, the provider who brings the customer more
        # than they can already reach (another source, his own network, a better price) goes first (kino_value, 0.1 steps)
        def _rk(m, dem=dem):
            k = rank_key(m, dem, P[m["supply"]], agr, _record(D, provider_key(P[m["supply"]]), now))
            try:
                import kino_value as KV
                vb = -round(KV.score(m, dem, P[m["supply"]], MS, book, _sreg(), now, profiles=P)["score"], 1)
            except Exception:
                vb = -0.5
            return k[:2] + (vb,) + k[2:]
        reach.sort(key=_rk)
        if head.get("match") and head["match"] not in {m["id"] for m in reach}:
            head = {}
        if not head and reach:
            m0 = reach[0]
            head = {"match": m0["id"], "provider": provider_key(P[m0["supply"]]), "t": now}
            if m0.get("queued"):
                mupd.setdefault(m0["id"], {})["queued"] = None
                R["released"] += 1
        hm = MS.get(head.get("match") or "") or {}
        if head and hm.get("sent") and hm.get("to") == "provider" and not head.get("due"):
            head["due"] = float(hm["sent"]) + deadline_s(dem)              # pt 1: the clock runs from the DELIVERED message
            events.append(("offer", {"demand": dk, "match": hm["id"], "provider": head["provider"]}))
        if head and hm.get("offered") and not hm.get("sent") and not head.get("queued_at"):
            head["queued_at"] = float(hm["offered"])                       # on his agenda, not delivered yet
        for m in reach[1:] if head else []:
            if m["id"] != head.get("match") and not m.get("offered") and not m.get("queued"):
                mupd[m["id"]] = {"queued": "waiting: %s has this request first (until its answer or deadline)" % head["provider"]}
                R["queued"] += 1
        if head.get("match") and (MS.get(head["match"]) or {}).get("queued"):
            mupd.setdefault(head["match"], {})["queued"] = None
        # pt 2: nobody left to offer it to -> recruiting (his search + his teammates run for it, see kino_match._live_round)
        # (a provider with no permitted door is no one to offer it to either)
        state = "offered" if head.get("due") else ("queued" if head.get("queued_at") else "ready") if head else "recruiting"
        if state == "recruiting" and not_real(dem):
            state = "not_real"
            s["why"] = not_real(dem)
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
            nr = not_real(p)
            if nr:
                s.update(state="not_real", why=nr, t=now)
                dupd[dk] = s
                continue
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

    wd = withdraw or (_withdraw if mpath is None else None)
    if withdraw_items and wd:
        wd(withdraw_items, MS, now)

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


def _withdraw(items, MS, now):
    """pt 1: the next provider has the request - his unsent offer to the previous one leaves his agenda (only if no message
    went out and no other live match rides on that item), so the request is never offered to two providers"""
    try:
        import kino_income as KI
        import kino_match as KM
    except Exception:
        return
    shared = {m.get("agenda") for m in MS.values() if m.get("agenda") and not m.get("cancelled")
              and m["id"] not in {i for i, _ in items}}
    todo = [(i, a) for i, a in items if a not in shared]

    def g(dd):
        for mid, oid in todo:
            oo = dd["opps"].get(oid)
            if oo and oo.get("status") in LIVE_AGENDA:
                oo["status"] = "lead_skip"
                oo.setdefault("extra", {})["skip_why"] = "dispatcher: not sent in time, the next provider has the request"
    if todo:
        KI._mut(g)

        def f(dd):
            for mid, _ in todo:
                if mid in dd["matches"] and not dd["matches"][mid].get("sent"):
                    dd["matches"][mid]["cancelled"] = {"t": now, "why": "dispatcher: not sent in time, next provider"}
        KM._mut(f)


def head_of(demand, path=None):
    """pt 2: the one match the dispatcher assigned this request to now ("" = nobody) - every lane asks this before an offer"""
    return str(((load(path)["demands"].get(demand) or {}).get("head") or {}).get("match") or "")


def recruiting(path=None):
    return {k for k, s in load(path)["demands"].items() if s.get("state") == "recruiting"}


# --------------------------------------------------------------------------------------------- the numbers (pt 9)
def metrics(mpath=None, path=None, deals=None, fb=None, now=None):
    """12-23 b (owner pt 9: "queued offers, genuinely delivered messages, provider recruitment, accepted requests,
    introductions, bookings and settled revenue distinctly counted, without duplication"). Each stage counts DISTINCT things:
    a message = one agenda item (or one Facebook post) that really went out - alternatives riding on it never count; a request
    = one customer's request; a booking / revenue = one deal in the book, settled money once (book or Whop, never both)."""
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
    P, MS = M["profiles"], M["matches"].values()
    fbi = {}
    try:
        F = fb if fb is not None else (__import__("kino_fb").load() if mpath is None else {})
        fbi = F.get("intros") or {}
    except Exception:
        pass
    who = lambda m: (P.get(m["demand"] if m.get("to") == "customer" else m["supply"]) or {}).get("url")
    msg = lambda m: m.get("agenda") or ("fb:" + str((m.get("fb_intro") or {}).get("entry") or m["id"]))
    queued = {msg(m) for m in MS if m.get("offered") and not m.get("sent") and not m.get("cancelled") and not m.get("alt_of")}
    sent = [m for m in MS if m.get("sent")]
    delivered = {msg(m) for m in sent}
    prov_sent = [m for m in sent if m.get("to") == "provider"]
    agr = agreements(path, fb if mpath else None)
    accepted = {m["demand"] for m in MS if m.get("provider_ok") and not m.get("late_yes")}
    intro = {m["demand"] for m in sent if m.get("after_provider")}
    intro |= {m["demand"] for m in MS if m.get("fb_intro") and (fbi.get(m["id"]) or {}).get("sent")}
    mdeals = [x for x in (deals or {}).values() if x.get("mode") in ("matchmaking", "local", "managed")]
    steps = lambda x: x.get("steps") or {}
    rev, provider_fees_due, provider_fees_paid = {}, 0, 0
    for x in mdeals:
        s = steps(x).get("settled")
        amt, cur = (_num(s.get("amount")), s.get("currency") or "?") if s else (0, "?")
        if not s:
            try:
                wf = __import__("kino_brokerage").whop_fee(x)
                amt, cur = round(float(wf.get("gross") or 0) - float(wf.get("refunded") or 0), 2), wf.get("currency") or "?"
            except Exception:
                amt = 0
        if amt > 0:
            rev[cur] = round(rev.get(cur, 0) + amt, 2)
        pf = (x.get("provider_fee") or {})
        provider_fees_due += bool(pf.get("link")) and not pf.get("paid")
        provider_fees_paid += bool(pf.get("paid"))
    ev = {}
    for e in D["events"]:
        ev[e["kind"]] = ev.get(e["kind"], 0) + 1
    return {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
            # 1. on his agenda, nothing delivered yet (one per item, alternatives not counted)
            "queued_offers": len(queued),
            # 2. messages that really went out (one per conversation item / Facebook post)
            "delivered_messages": len(delivered), "people_contacted": len({who(m) for m in sent} - {None}),
            # 3. provider recruitment: providers written to, written agreements on record (members' consent apart)
            "providers_contacted": len({who(m) for m in prov_sent} - {None}),
            "provider_agreements": sum(1 for a in agr.values() if not a.get("member")),
            "member_providers": sum(1 for a in agr.values() if a.get("member")),
            # 4. requests a provider accepted (one per request; a late yes is not a second acceptance)
            "accepted_requests": len(accepted), "late_yes": ev.get("late_yes", 0),
            "provider_declines": ev.get("declined", 0) + ev.get("unavailable", 0), "provider_no_answer": ev.get("no_answer", 0),
            "not_sent_in_time": ev.get("not_sent", 0),
            # 5. customers introduced to their provider (one per request)
            "introductions": len(intro), "facebook_intros_ordered": len(fbi),
            # 6. bookings / completions / money (one per deal)
            "bookings": sum(1 for x in mdeals if "buyer_agreed" in steps(x) or "converted" in steps(x)),
            "completions": sum(1 for x in mdeals if "delivered" in steps(x) or "result_verified" in steps(x)
                               or x.get("status") == "completed"),
            "provider_fee_requests_open": provider_fees_due, "provider_fees_paid": provider_fees_paid,
            "revenue_settled": rev,
            "recruiting_requests": sum(1 for s in D["demands"].values() if s.get("state") == "recruiting"),
            "not_real_requests": sum(1 for s in D["demands"].values() if s.get("state") == "not_real"),
            "queued_requests": sum(1 for s in D["demands"].values() if s.get("state") == "queued"),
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
            "deadlines_unsent_min": {k: v // 60 for k, v in UNSENT_S.items()}, "metrics": metrics(path=path)}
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
