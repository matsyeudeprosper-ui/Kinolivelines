"""kino_comreport.py - 2026-12-25 (owner directive "complete today", ChatGPT PM: "integrated funnel/spend/quote/book/payment
reporting" + "fresh contact latency instrumentation"). ONE read-only report over his own books, last 7 days:

  people      unique people messaged / replied / booked / served / paid (kino_funnel: verified evidence only)
  search      the search funnel per geography / source / local hour (kino_match.geo_funnel)
  radar       Muse's and Dot's finds: judged, qualified, matched, contacted, answered (closes gap 3 of geo_funnel)
  deals       the deal book by stage: quoted (fee/terms agreed) -> buyer agreed -> booked (verified) -> delivered ->
              settled, pay-what-you-want states, one buyer once (closes gap 2)
  spend       measured AI cost per commercial stage, cash vs plan estimate (closes gap 1)
  payments    Whop production money by currency, own-fee payment states, Promotedby listing / orders
  hot_latency each HOT request found in the window: found -> assessed -> in matching -> matched -> door verified and
              offered -> message SENT (agenda applied after the mail server accepted it, or a teammate's logged send);
              median / p90 / n per stage, the 5-minute target, and the slowest stage

Facts only: zero shows as zero, money stays in its own currency, no names / addresses / text. Written to the Bridge as
radar/coordination/state/kino-commercial-report.json by kino_coordination beside the geo funnel."""
import collections
import json
import math
import os
import statistics
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REL = "state/kino-commercial-report.json"           # under the coordination ROOT (radar/coordination)
DAYS = 7
HOT_TARGET_S = 300                                   # owner: a HOT request contacted within 5 minutes
HOT_FRESH = ("hot", "warm", "warm_ext")              # kino_match.is_hot's own freshness classes
# 2026-12-25 14:05 UTC: the restart that put increments 1-3 live - the "fresh cohort" is measured from here
COHORT_SINCE = 1798207500.0
# 2026-12-25 15:21 UTC: the restart that put every global-matchmaking module live (geo, radius, HOT, payelig, hunt)
COHORT_ALL_LIVE = 1798212060.0
# which commercial stage a cost line belongs to: by its job first (a mission = delivery, an agenda = outreach), else by the
# engine that wrote it. Anything else is not commercial (member talk, inner life...) and is shown as one "other" line.
JOB_STAGE = (("agenda:", "outreach + conversation"), ("com:", "acquisition (commercial machine)"))
SRC_STAGE = {"kino_demand": "search + assessment", "kino_stream": "search + assessment", "kino_jetstream": "search + assessment",
             "kino_partner_leads": "search + assessment", "kino_match": "matching", "kino_suppliers": "matching",
             "kino_route": "matching", "kino_dispatch": "matching", "kino_contact_find": "door finding",
             "kino_fb": "door finding", "kino_sales": "outreach + conversation", "kino_commerce": "outreach + conversation",
             "kino_mail": "outreach + conversation", "kino_brokerage": "deals + payments", "kino_coordination": "team coordination",
             "kino_promotedby": "marketplaces"}


def _f(x):
    try:
        v = float(x)
        return v if v > 0 else None
    except Exception:
        return None


def _d(a, b):
    a, b = _f(a), _f(b)
    return round(b - a, 1) if a is not None and b is not None and b >= a else None


def _med(xs):
    xs = sorted(x for x in xs if x is not None)
    return {"n": len(xs), "median_s": round(statistics.median(xs), 1) if xs else None,
            "p90_s": round(xs[max(0, math.ceil(0.9 * len(xs)) - 1)], 1) if xs else None}


def _keys(u):
    try:
        import kino_speed as KS
        return KS._keys(u)
    except Exception:
        return [str(u or "")]


# ------------------------------------------------------------------------------------------------------------- latency
def _reviews():
    """address -> [(asked, decided or None, decision)] from the outside-message review (kino_review), oldest first"""
    out = collections.defaultdict(list)
    try:
        import kino_review as KRv
        for v in (KRv._load().get("items") or {}).values():
            a = str(v.get("to") or "").lower()
            if a and _f(v.get("t")):
                d = v.get("decision") or {}
                out[a].append((_f(v.get("t")), _f(d.get("at")), str(d.get("action") or v.get("state") or "")))
    except Exception:
        pass
    for a in out:
        out[a].sort()
    return out


def _mail_rows():
    try:
        import kino_mailevents as KME
        return KME._rows()
    except Exception:
        return []


def _delivery(ms, after, rows):
    """12-25 22:20 (owner via Kino: the SLA ends at VERIFIED contact delivery): the earliest delivery evidence for any of
    these matches after `after` -> (t, evidence, provider_id, status). Evidence, strongest first: the mail provider's
    'delivered' receipt for the door address (kino_mailevents, with its message id); a teammate's logged post (Muse posted his
    intro - a channel receipt, labelled as such). A bounce = failed. Accepted by the mail service but no receipt yet = pending.
    A draft, a review PASS or a queued letter is never delivery."""
    best, bounced, accepted = None, None, None
    for m in ms:
        a = str(m.get("contact") or "").strip().lower()
        for r in rows if a else ():
            t = _f(r.get("t"))
            if not t or t < (after or 0) - 5 or a not in [str(x).lower() for x in (r.get("to") or [])]:
                continue
            k = r.get("kind")
            if k == "delivered" and (best is None or t < best[0]):
                best = (t, "mail provider delivered receipt", str(r.get("id") or ""), "delivered")
            elif k == "bounced" and str(r.get("bounce")).lower() != "transient":
                bounced = bounced or (t, "mail provider bounce", str(r.get("id") or ""), "failed")
            elif k == "sent":
                accepted = accepted or (t, "accepted by the mail service, no delivered receipt yet", str(r.get("id") or ""),
                                        "pending")
        if m.get("fb_intro") and _f(m.get("sent")) and (best is None or _f(m["sent"]) < best[0]):
            best = (_f(m["sent"]), "teammate logged the post (channel receipt, no provider id)", "", "delivered")
    return best or bounced or accepted


def hot_latency(match, leads, now, days=DAYS, since=None, reviews=None, mail_rows=None):
    """HOT demand requests found in the window (or since `since`) -> per-stage durations. A stage with no case is n=0.
    12-25 (acceptance gaps): denominators found -> eligible (not ruled out before a letter) -> contactable (a permitted door
    was offered) -> sent (accepted by the channel), and the door + review stages split out of matched -> sent."""
    since = max(now - days * 86400, since or 0)
    reviews = _reviews() if reviews is None else reviews
    lk = {}
    for u, l in (leads or {}).items():
        for k in _keys(u):
            lk[k] = l
    mby = collections.defaultdict(list)
    for m in (match.get("matches") or {}).values():
        mby[m.get("demand")].append(m)
    st = {k: [] for k in ("found_to_assessed_s", "assessed_to_matching_s", "matching_to_matched_s",
                          "matched_to_door_offered_s", "door_offered_to_sent_s", "found_to_sent_s",
                          "matched_to_door_checked_s", "door_checked_to_offered_s", "offered_to_review_asked_s",
                          "review_asked_to_decided_s", "review_decided_to_sent_s", "matched_to_channel_accepted_s")}
    # 12-25 21:18 (ChatGPT): the SLA block counts ONLY requests eligible at the time; every candidate (closed / excluded ones
    # too) is kept apart as a labelled diagnostic, never mixed into the SLA
    diag = {k: [] for k in st}
    n, sent_n, within, waiting = 0, 0, 0, collections.Counter()
    eligible, contactable, eligible_now, matched_n, reviewed_n = 0, 0, 0, 0, 0
    sla_sent, sla_within = 0, 0
    rows = _mail_rows() if mail_rows is None else mail_rows
    d_cases, d_s = [], []
    excluded = {"before_eligible": collections.Counter(), "after_offer_not_sent": collections.Counter()}
    for p in (match.get("profiles") or {}).values():
        if p.get("side") != "demand" or str(p.get("fresh") or "") not in HOT_FRESH:
            continue
        found = _f(p.get("found")) or _f(p.get("first"))
        if not found or found < since:
            continue
        n += 1
        l = next((lk[k] for k in _keys(p.get("url")) if k in lk), {})
        assessed = _f(l.get("klass_t"))
        first = _f(p.get("first"))
        # 12-25 20:18 (ChatGPT: eligible 0 but contactable 2; matching p90 4929.7 s): everything is counted AT EVENT TIME.
        # A match made after the request was closed (a provider added later, skipped at once as "not eligible (demand)")
        # is not a match of this request, and a door offered before a later closure was a real door at that time.
        _c = p.get("closed") if isinstance(p.get("closed"), dict) else {}
        closed_t = (_f(_c.get("t")) or _f(_c.get("at")) or now) if p.get("closed") else None   # no time stored -> treat as now
        ms = [m for m in (mby.get(p.get("id")) or []) if not m.get("skip_final")
              and not (closed_t and _f(m.get("found")) and _f(m.get("found")) > closed_t)]
        # 12-25: the profile's matched_at is re-stamped at every later re-match (it came AFTER the send in 7 of 7 sent cases),
        # so the first match is the earliest of all its stamps
        matched = min([x for x in [_f(p.get("matched_at"))] + [_f(m.get("found")) for m in ms] if x], default=None)
        offered = min((_f(m.get("offered")) for m in ms if _f(m.get("offered"))), default=None)
        sent = min((_f(m.get("sent")) for m in ms if _f(m.get("sent"))), default=None)
        elig_t = not closed_t or bool(sent) or bool(offered and offered < closed_t)
        rec = {k: [] for k in st}
        st_real, st = st, rec
        st["found_to_assessed_s"].append(_d(found, assessed))
        st["assessed_to_matching_s"].append(_d(assessed or found, first))
        st["matching_to_matched_s"].append(_d(first, matched))
        st["matched_to_door_offered_s"].append(_d(matched, offered))
        st["door_offered_to_sent_s"].append(_d(offered, sent))
        st["found_to_sent_s"].append(_d(found, sent))
        st["matched_to_channel_accepted_s"].append(_d(matched, sent))
        # the door stage: the match whose door was offered first (its own checked time = door verified)
        mo = min((m for m in ms if _f(m.get("offered"))), key=lambda m: _f(m.get("offered")), default=None)
        if mo:
            chk = _f(mo.get("checked"))
            st["matched_to_door_checked_s"].append(_d(matched, chk))
            st["door_checked_to_offered_s"].append(_d(chk, offered))
            rv = next((r for r in reviews.get(str(mo.get("contact") or "").lower(), []) if r[0] >= offered - 5), None)
            if rv:
                st["offered_to_review_asked_s"].append(_d(offered, rv[0]))
                st["review_asked_to_decided_s"].append(_d(rv[0], rv[1]))
                st["review_decided_to_sent_s"].append(_d(rv[1], sent))
        st = st_real
        for k, v in rec.items():
            diag[k] += v
            if elig_t:
                st[k] += v
        why_closed = str((p.get("closed") or {}).get("why") or "")[:60]
        eligible += 1 if elig_t else 0
        eligible_now += 0 if (p.get("closed") and not sent) else 1
        contactable += 1 if (elig_t and offered) else 0
        matched_n += 1 if (elig_t and matched) else 0
        reviewed_n += 1 if (elig_t and mo and reviews and any(r[0] >= (offered or 0) - 5 for r in
                                                                reviews.get(str(mo.get("contact") or "").lower(), []))) else 0
        # 12-25 22:20: the owner SLA = eligible match -> VERIFIED delivery, case by case (ids only, no names / addresses)
        if matched:
            ev = _delivery(ms, offered or matched, rows)
            cs = {"demand": str(p.get("id") or "")[:24], "matched_at": round(matched), "eligible_at_time": bool(elig_t)}
            if not elig_t:
                cs.update(status="excluded", why="closed before a door was offered: %s" % (why_closed or "closed"))
            elif ev and ev[3] == "delivered":
                cs.update(status="delivered", delivered_at=round(ev[0]), match_to_delivery_s=_d(matched, ev[0]),
                          evidence=ev[1], provider_id=bool(ev[2]))
                d_s.append(_d(matched, ev[0]))
            elif ev:
                cs.update(status=ev[3], why=ev[1])
            elif sent:
                cs.update(status="pending", why="marked sent but no delivery evidence found")
            elif closed_t:
                cs.update(status="excluded", why="closed after the door, nothing sent: %s" % (why_closed or "closed"))
            else:
                cs.update(status="pending", why="no permitted door offered yet" if not offered else "offered, not sent yet")
            d_cases.append(cs)
        if not elig_t:
            excluded["before_eligible"][why_closed or "closed"] += 1
        elif closed_t and not sent:
            excluded["after_offer_not_sent"][why_closed or "closed"] += 1
        if sent:
            sent_n += 1
            within += 1 if sent - found <= HOT_TARGET_S else 0
            if elig_t:
                sla_sent += 1
                sla_within += 1 if sent - found <= HOT_TARGET_S else 0
        else:
            stage = ("closed: " + str((p.get("closed") or {}).get("why") or "")[:40]) if p.get("closed") else \
                "no assessment time recorded" if not assessed else "not in matching" if not first else "not matched" if not matched \
                else "no permitted door / offer" if not offered else "offer not sent"
            waiting[stage] += 1
    stages = {k: _med(v) for k, v in st.items()}
    MAIN = ("found_to_assessed_s", "assessed_to_matching_s", "matching_to_matched_s", "matched_to_door_offered_s",
            "door_offered_to_sent_s")
    part = {k: v for k, v in stages.items() if k in MAIN and v["median_s"] is not None}
    slow = max(part.items(), key=lambda kv: kv[1]["median_s"])[0] if part else None
    tot = stages["found_to_sent_s"]
    return {"since": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(since)), "hot_requests": n, "sent": sent_n,
            "funnel": {"found": n, "eligible": eligible, "contactable": contactable, "matched": matched_n,
                       "review_asked": reviewed_n, "sent": sent_n, "eligible_now": eligible_now,
                       "excluded_before_eligible": dict(excluded["before_eligible"]),
                       "closed_after_door_not_sent": dict(excluded["after_offer_not_sent"]),
                       "means": "EVENT TIME (historical): eligible = not closed before its first door was offered (or never "
                                "closed); contactable = eligible and a permitted door was offered; matched / review_asked = of "
                                "those eligible; sent = accepted by the channel. eligible_now = CURRENT state (not closed "
                                "today). Matches made after the request closed are not counted."},
            "sent_within_target": within, "target_s": HOT_TARGET_S,
            "target_met": None if tot["median_s"] is None else tot["median_s"] <= HOT_TARGET_S,
            "stages": stages, "stages_means": "SLA: eligible-at-the-time requests only (n per stage is of those eligible)",
            "sla": {"denominator_eligible": eligible, "sent_of_eligible": sla_sent,
                    "sent_within_target_of_eligible": sla_within, "target_s": HOT_TARGET_S,
                    "met": None if not sla_sent else sla_within == sla_sent,
                    "means": "of the requests eligible at the time: how many were sent, and how many within target_s of being "
                             "found. None = no eligible request was sent (not a pass, not a failure)"},
            "sla_match_to_verified_delivery": {
                "target_s": HOT_TARGET_S, "eligible_matched": sum(1 for c in d_cases if c["eligible_at_time"]),
                "delivered": len(d_s), "delivered_within_target": sum(1 for x in d_s if x is not None and x <= HOT_TARGET_S),
                "time": _med(d_s),
                "by_status": dict(collections.Counter(c["status"] for c in d_cases)),
                "cases": sorted(d_cases, key=lambda c: -c["matched_at"])[:40],
                "means": "THE OWNER SLA: from the first match of a request eligible at that time to VERIFIED delivery of the "
                         "contact (mail provider 'delivered' receipt with its id, or a teammate's logged post). Denominator = "
                         "eligible matched requests. Drafts, review PASS, queued and 'accepted by the mail service' are NOT "
                         "delivery (pending). Excluded = closed before a door was offered. Separate from discovery_to_send."},
            "discovery_to_channel_accepted": {"time": stages["found_to_sent_s"], "within_target": within, "of_sent": sent_n,
                                              "means": "found -> letter accepted by the channel (all found HOT, not the SLA)"},
            "diagnostic_all_candidates": {"stages": {k: _med(v) for k, v in diag.items()}, "candidates": n,
                                          "means": "DIAGNOSTIC ONLY - every HOT candidate incl. closed / excluded ones; "
                                                   "never an SLA figure"},
            "slowest_stage": slow, "not_sent_why": dict(waiting.most_common(8)),
            "sent_means": "his letter left (agenda applied after the mail server accepted it) or a teammate logged the "
                          "send - accepted by the channel, not read by the person"}


# --------------------------------------------------------------------------------------------------------------- radar
def radar(leads, match, opps, now, days=DAYS):
    since = now - days * 86400
    pk = {}
    for p in (match.get("profiles") or {}).values():
        for k in _keys(p.get("url")):
            pk[k] = p
    sent_dem = {m.get("demand") for m in (match.get("matches") or {}).values() if m.get("sent")}
    rep_dem = {m.get("demand") for m in (match.get("matches") or {}).values() if m.get("replied")}
    out = {}
    for u, r in (leads or {}).items():
        by = r.get("radar_by") or []
        if not by or (_f(r.get("first_found") or r.get("found")) or 0) < since:
            continue
        p = next((pk[k] for k in _keys(u) if k in pk), None)
        o = (opps or {}).get(r.get("opp")) or {}
        for b in (by if isinstance(by, list) else [by]):
            x = out.setdefault(str(b), {"found": 0, "judged": 0, "qualified": 0, "in_matching": 0, "contacted": 0,
                                        "answered": 0, "classes": collections.Counter()})
            x["found"] += 1
            if r.get("klass"):
                x["judged"] += 1
                x["classes"][r["klass"]] += 1
            x["qualified"] += 1 if r.get("qualified") else 0
            x["in_matching"] += 1 if p else 0
            c = bool(o.get("applied")) or bool(p and p.get("id") in sent_dem)
            x["contacted"] += 1 if c else 0
            x["answered"] += 1 if (o.get("status") in ("answered", "won", "done", "delivered", "paid")
                                   or (p and p.get("id") in rep_dem)) else 0
    for x in out.values():
        x["classes"] = dict(x["classes"].most_common(8))
    return out


# ---------------------------------------------------------------------------------------------------- category coverage
def category_coverage(cstats, leads, match, opps, now, days=DAYS):
    """12-26 (adaptive multi-sector hunt, pt 5): per category - what was searched (category x source x market cells:
    attempts, posts, fresh, judged, genuine, qualified, contactable, skip causes) and what happened after (contacted,
    answered, paid, from his books). A zero = no qualified result in the coverage TESTED, never zero demand in the world."""
    cats = {}

    def row(c):
        return cats.setdefault(c, {"cells": 0, "sources": set(), "markets": set(), "attempts": 0, "posts": 0, "fresh": 0,
                                   "judged": 0, "genuine": 0, "qualified": 0, "contactable": 0, "to_agenda": 0,
                                   "mandate": 0, "secs": 0.0, "skips": collections.Counter(), "leads": 0,
                                   "contacted": 0, "answered": 0, "paid": 0})
    for k, v in (cstats or {}).items():
        parts = (str(k).split("|") + ["?", "?", "?"])[:3]
        x = row(parts[0])
        x["cells"] += 1
        x["sources"].add(parts[1])
        x["markets"].add(parts[2])
        for f, g in (("attempts", "attempts"), ("posts", "coverage"), ("fresh", "fresh"), ("judged", "judged_read"),
                     ("genuine", "genuine"), ("qualified", "qualified"), ("contactable", "contactable"),
                     ("to_agenda", "to_agenda"), ("mandate", "mandate")):
            x[f] += int((v or {}).get(g, 0) or 0)
        x["secs"] += float((v or {}).get("secs", 0) or 0)
        x["skips"].update({a: int(b) for a, b in ((v or {}).get("skips") or {}).items()})
    since = now - days * 86400
    sent_dem = {m.get("demand") for m in (match.get("matches") or {}).values() if m.get("sent")}
    rep_dem = {m.get("demand") for m in (match.get("matches") or {}).values() if m.get("replied")}
    pk = {}
    for p in (match.get("profiles") or {}).values():
        for k in _keys(p.get("url")):
            pk[k] = p
    for u, r in (leads or {}).items():
        if not r.get("category") or (_f(r.get("first_found") or r.get("found")) or 0) < since:
            continue
        x = row(str(r.get("plan_cat") or r.get("category") or "?"))
        x["leads"] += 1
        o = (opps or {}).get(r.get("opp")) or {}
        p = next((pk[k] for k in _keys(u) if k in pk), None)
        x["contacted"] += 1 if (o.get("applied") or (p and p.get("id") in sent_dem)) else 0
        x["answered"] += 1 if (o.get("status") in ("answered", "won", "done", "delivered", "paid")
                               or (p and p.get("id") in rep_dem)) else 0
        x["paid"] += 1 if o.get("status") == "paid" else 0
    out = {}
    for c, x in sorted(cats.items(), key=lambda kv: (-kv[1]["qualified"], -kv[1]["attempts"])):
        x["sources"], x["markets"] = sorted(x["sources"]), sorted(x["markets"])
        x["skips"] = dict(x["skips"].most_common(10))
        x["secs"] = round(x["secs"], 1)
        try:
            import kino_hunt_mix as HM
            x["zero_stage"], x["cause"] = HM.diagnose({"attempts": x["attempts"], "hits": x["posts"], "fresh": x["fresh"],
                                                      "genuine": x["genuine"], "qualified": x["qualified"],
                                                      "contactable": x["contactable"], "skips": x["skips"]})
        except Exception:
            x["zero_stage"], x["cause"] = "", ""
        x["result"] = ("%d qualified" % x["qualified"]) if x["qualified"] else \
            "no qualified result in the tested coverage (%d searches, %d posts)" % (x["attempts"], x["posts"])
        out[c] = x
    try:
        import kino_hunt_mix as HM
        reg = {k: {"wired": v.get("wired"), "blocked": bool(v.get("blocked")), "access": v.get("access")}
               for k, v in HM.SOURCES.items()}
    except Exception:
        reg = {}
    return {"categories": out, "n_categories": len(out), "sources_registry": reg,
            "means": "'?' = not labelled yet (searches written before 12-26 carry no category). Zero = no qualified result in "
                     "the coverage tested, not zero demand."}


def source_registry(cstats, leads, match, opps, now, regs=None):
    """12-26 (source acquisition): per source attempted/read/fresh/genuine/qualified/contactable/sent/reply/booked/paid,
    cost, latency, failure kinds + the discovery pipeline (records per status). Never revenue from hits or approvals."""
    try:
        import kino_source_registry as SR
        return SR.metrics(cstats, leads, match, opps, now, regs=regs)
    except Exception as e:
        return {"error": str(e)[:160]}


# --------------------------------------------------------------------------------------------------------------- deals
STAGES = (("quoted", ("fee_agreed", "terms_agreed")), ("buyer_agreed", ("buyer_agreed",)),
          ("booked_verified", ("result_verified", "converted")), ("delivered", ("delivered",)),
          ("settled", ("settled",)), ("pwyw_invited", ("pwyw_invited",)), ("pwyw_chosen", ("pwyw_chosen",)))


def deals(book, now, days=DAYS):
    since = now - days * 86400
    D = [x for x in (book or {}).values() if (_f(x.get("opened")) or 0) >= since]
    who = lambda x: str(x.get("buyer") or x.get("buyer_email") or x.get("lead") or x.get("id"))
    ev = lambda x, n: bool(str(((x.get("steps") or {}).get(n) or {}).get("evidence") or "").strip())
    r = {"opened": len(D), "void": sum(1 for x in D if x.get("status") == "void"),
         "by_status": dict(collections.Counter(str(x.get("status") or "?") for x in D)),
         "by_mode": dict(collections.Counter(str(x.get("mode") or "?") for x in D)),
         "unique_buyers": {}, "fees_agreed": {}}
    live = [x for x in D if x.get("status") != "void"]
    for name, steps in STAGES:
        r["unique_buyers"][name] = len({who(x) for x in live if any(ev(x, s) for s in steps)})
    for x in live:
        s = (x.get("steps") or {}).get("fee_agreed") or {}
        if s.get("amount") is not None:
            c = str(s.get("currency") or "?").upper()[:3]
            try:
                r["fees_agreed"][c] = round(r["fees_agreed"].get(c, 0) + float(s["amount"]), 2)
            except Exception:
                pass
    return r


# --------------------------------------------------------------------------------------------------------------- spend
def _stage_of(j):
    job = str(j.get("job") or "")
    for pre, name in JOB_STAGE:
        if job.startswith(pre):
            return name
    if job and job[0] == "m" and len(job.split(",")[0]) == 9:
        return "delivery (paid missions)"
    return SRC_STAGE.get(str(j.get("src") or "").split(":")[0], "other (not commercial)")


COSTS = os.path.join(HERE, "brain_costs.jsonl")
_CL = {"path": None, "off": 0, "rows": []}


def _cost_lines(since, path=None):
    """cost lines newer than `since` with their engine (src) - kino_economy._lines drops src. Read once, then only the
    bytes written since; the first read starts ~9 days back from the end (a line is ~200 bytes, never all 55 MB twice)."""
    path = path or COSTS
    size = os.path.getsize(path)
    if _CL["path"] != path or size < _CL["off"]:
        _CL.update(path=path, off=max(0, size - 40_000_000), rows=[])
    with open(path, "rb") as f:
        f.seek(_CL["off"])
        if _CL["off"] and not _CL["rows"]:
            f.readline()                                   # a cut first line
        for raw in f:
            if not raw.endswith(b"\n"):
                break                                      # a line still being written: read it next time
            _CL["off"] += len(raw)
            try:
                j = json.loads(raw)
                _CL["rows"].append({k: j.get(k) for k in ("t", "usd", "m", "api", "src", "job")})
            except Exception:
                pass
    _CL["rows"] = [r for r in _CL["rows"] if (_f(r.get("t")) or 0) >= since - 86400]
    return [r for r in _CL["rows"] if (_f(r.get("t")) or 0) >= since]


def spend(now, days=DAYS, lines=None):
    if lines is None:
        try:
            lines = _cost_lines(now - days * 86400)
        except Exception as e:
            return {"error": str(e)[:160]}
    try:
        import kino_spend_guard as SG
        payer = lambda j: SG.payer_of(j.get("m"), j.get("api"))
    except Exception:
        payer = lambda j: "plan"
    S = {}
    since = now - days * 86400
    for j in lines:
        if (_f(j.get("t")) or 0) < since:
            continue
        u = float(j.get("usd") or 0)
        if not u:
            continue
        x = S.setdefault(_stage_of(j), {"calls": 0, "cash_usd": 0.0, "plan_estimate_usd": 0.0})
        x["calls"] += 1
        x["cash_usd" if payer(j) == "cash" else "plan_estimate_usd"] += u
    for x in S.values():
        x["cash_usd"], x["plan_estimate_usd"] = round(x["cash_usd"], 2), round(x["plan_estimate_usd"], 2)
    com = [v for k, v in S.items() if not k.startswith("other")]
    return {"by_stage": dict(sorted(S.items(), key=lambda kv: -(kv[1]["cash_usd"] + kv[1]["plan_estimate_usd"]))),
            "commercial_cash_usd": round(sum(v["cash_usd"] for v in com), 2),
            "commercial_plan_estimate_usd": round(sum(v["plan_estimate_usd"] for v in com), 2),
            "note": "cash = paid per call (API keys); plan estimate = API price of calls made on the flat plan, not money spent"}


# ------------------------------------------------------------------------------------------------------------ payments
def payments(book, whop=None, promo=None):
    if whop is None:
        try:
            import kino_funnel as KF
            whop = KF.whop_money(ids=True)
        except Exception:
            whop = ({}, {}, 0, set())
    real, tests, sb = whop[0], whop[1], whop[2]
    own = collections.Counter()
    for x in (book or {}).values():
        for st in ((x.get("own_payments") or {}).values()):
            own[str((st or {}).get("state") if isinstance(st, dict) else st)] += 1
    if promo is None:
        try:
            import kino_promotedby as KPb
            promo = KPb._load()
        except Exception:
            promo = {}
    sv = promo.get("services") or {}
    return {"whop_money_received": real, "whop_owner_tests_not_counted": tests, "whop_sandbox_ignored": sb,
            "own_fee_payments_by_state": dict(own),
            "promotedby": {"listings": {k: v.get("status") for k, v in sv.items()},
                           "orders": len(promo.get("orders") or []) + sum(len(v.get("orders") or []) for v in sv.values()),
                           "paid": len(promo.get("paid") or [])},
            "rails": "Whop card links; Promotedby USDC on Base to the owner's wallet; Stripe off (owner 12-25)"}


# ------------------------------------------------------------------------------------------------------------ delivery
def delivery(now, ops=None, outbox=None, days=DAYS):
    """outside actions (kino_ops ledger: persisted before the call, in_progress -> succeeded / failed / uncertain, never
    retried blind) + team messages (kino_match outbox: stable id, exclusive Bridge file, backoff to dead after 5 tries)"""
    if ops is None:
        try:
            ops = json.load(open(os.path.join(HERE, "kino_ops.json"), encoding="utf-8")).get("ops") or {}
        except Exception:
            ops = {}
    if outbox is None:
        try:
            import kino_match as M
            outbox = M.load().get("outbox") or {}
        except Exception:
            outbox = {}
    since = now - days * 86400
    K = {}
    for o in ops.values():
        if (_f(o.get("t")) or 0) >= since:
            x = K.setdefault(str(o.get("kind") or "?"), collections.Counter())
            x[str(o.get("state") or "?")] += 1
    return {"outside_actions_by_kind": {k: dict(v) for k, v in sorted(K.items())},
            "team_outbox_by_state": dict(collections.Counter(str((x or {}).get("state") or "?") for x in outbox.values())),
            "note": "uncertain = started then broke: reconciled before any new try (no blind resend); in_progress older "
                    "than its process = becomes uncertain at the next try"}


# --------------------------------------------------------------------------------------------------------------- build
def added_value(match, now, days=DAYS, sup_reg=None):
    """12-25 (owner, added value): what the offer round decided from kino_value - same-source vs cross-source pairs, score
    spread, how many were parked because the two sides can already reach each other, and what he added on those sent"""
    out = {"scored": 0, "by_discovery": {}, "score_buckets": {}, "parked_no_value": 0, "parked_low_score": 0,
           "passed_value_gate": 0, "passed_same_community": 0, "added_on_same_community": {}, "parts_without_data": {},
           # 12-25 20:18 (ChatGPT): a prior-only part is a placeholder, never added value. Each match is split into the parts
           # with evidence on disk and the parts that are only the prior; "with_evidence_value" counts matches with at least
           # one evidence-based part above its prior (discovery counts only when it is cross-source on recorded sources).
           "evidence_parts": {}, "prior_only_parts": {}, "with_evidence_value": 0, "prior_only_score": 0,
           "evidence_only_score_buckets": {},
           # provenance re-checked NOW from both sides' recorded addresses (read-only): stored kind -> kind today
           "provenance_recheck": {"checked": 0, "changed": 0, "by_kind_now": {}, "changes": {}, "examples": []}}
    try:
        import kino_value as KV
        nv = KV.NO_VALUE
    except Exception:
        KV, nv = None, "they can already reach each other"
    if sup_reg is None and KV is not None:
        try:
            import kino_suppliers as KS
            sup_reg = KS.load()["suppliers"]
        except Exception:
            sup_reg = {}
    profiles = match.get("profiles") or {}
    for m in (match.get("matches") or {}).values():
        v = m.get("value") or {}
        if not v or now - float(v.get("t") or 0) > days * 86400:
            continue
        out["scored"] += 1
        k = v.get("discovery") or "unknown"
        out["by_discovery"][k] = out["by_discovery"].get(k, 0) + 1
        b = "%.1f" % (min(9, int(float(v.get("score") or 0) * 10)) / 10.0)
        out["score_buckets"][b] = out["score_buckets"].get(b, 0) + 1
        for x in v.get("nodata") or []:
            out["parts_without_data"][x] = out["parts_without_data"].get(x, 0) + 1
        now_k = None
        if KV is not None and m.get("demand") in profiles and m.get("supply") in profiles:
            try:
                dc, dp, _ = KV.sides(profiles[m["demand"]], sup_reg)
                sc, sp, own = KV.sides(profiles[m["supply"]], sup_reg)
                now_k = ("same_community" if dc & sc else "own_network" if own else "cross_community" if dc and sc
                         else "same_platform" if dp & sp else "independent" if (dc or dp) and (sc or sp) else "unknown")
                pr = out["provenance_recheck"]
                pr["checked"] += 1
                pr["by_kind_now"][now_k] = pr["by_kind_now"].get(now_k, 0) + 1
                if now_k != k:
                    pr["changed"] += 1
                    ck = "%s -> %s" % (k, now_k)
                    pr["changes"][ck] = pr["changes"].get(ck, 0) + 1
                    if len(pr["examples"]) < 5:
                        pr["examples"].append({"match": m.get("id"), "stored": k, "now": now_k,
                                               "demand_sources": sorted(dc | dp)[:3], "supply_sources": sorted(sc | sp)[:3]})
            except Exception:
                pass
        parts, nod = v.get("parts") or {}, set(v.get("nodata") or [])
        evk = [x for x in parts if x not in nod]
        for x in evk:
            out["evidence_parts"][x] = out["evidence_parts"].get(x, 0) + 1
        for x in nod:
            out["prior_only_parts"][x] = out["prior_only_parts"].get(x, 0) + 1
        prior = getattr(KV, "PRIOR", {}) if KV else {}
        wts = getattr(KV, "WEIGHTS", {}) if KV else {}
        above = [x for x in evk if x in prior and float(parts.get(x) or 0) > float(prior.get(x) or 0)
                 and (x != "discovery" or (now_k or k) in ("cross_community", "own_network", "independent"))]
        out["with_concrete_addition"] = out.get("with_concrete_addition", 0) + (1 if v.get("concrete") else 0)
        if above:
            out["with_evidence_value"] += 1
        else:
            out["prior_only_score"] += 1
        if wts:
            es = sum(wts[x] * float(parts.get(x) or 0) for x in evk if x in wts)
            ew = sum(wts[x] for x in evk if x in wts)
            eb = "%.1f" % (min(9, int((es / ew if ew else 0) * 10)) / 10.0)
            out["evidence_only_score_buckets"][eb] = out["evidence_only_score_buckets"].get(eb, 0) + 1
        pk = str(v.get("park") or "")
        if pk == nv:
            out["parked_no_value"] += 1
        elif pk:
            out["parked_low_score"] += 1
        else:
            out["passed_value_gate"] += 1
            if k == "same_community":
                out["passed_same_community"] += 1
                for c in v.get("concrete") or []:
                    out["added_on_same_community"][c] = out["added_on_same_community"].get(c, 0) + 1
    out["score_buckets"] = dict(sorted(out["score_buckets"].items()))
    out["evidence_only_score_buckets"] = dict(sorted(out["evidence_only_score_buckets"].items()))
    out["means"] = ("score = stored Added Value Score (priors fill parts with no data); evidence_only_score = the same "
                    "weights over evidence-based parts only; with_evidence_value = matches with >=1 evidence-based part "
                    "above its prior; prior_only_score = matches whose score rests on priors only - NOT added value. "
                    "provenance_recheck = discovery kind recomputed today from both sides' recorded addresses")
    return out


def review_timing(now, days=DAYS, items=None):
    """12-25 (Dot a82985): each outside letter through the review - requested -> reviewer answer -> decision -> verified
    send, with the fallback reason. Only letters stamped since the timing went live (older ones carry no stamps and are
    counted apart). Synthetic / dry-run addresses (*.test, *.invalid, example.*) never count. HOT and normal apart."""
    if items is None:
        try:
            import kino_review as KRv
            items = KRv._load().get("items") or {}
        except Exception as e:
            return {"error": str(e)[:160]}
    since = now - days * 86400

    def fake(a):
        a = str(a or "").lower()
        dom = a.split("@")[-1]
        return dom.endswith((".test", ".invalid", ".example")) or dom.startswith("example.")
    out, unstamped, skipped_fake = {}, 0, 0
    for lane in ("hot", "normal"):
        out[lane] = {"letters": 0, "fallback": collections.Counter(), "decisions": collections.Counter(), "st": collections.defaultdict(list),
                     "sent": 0, "sent_within_300s": 0}
    for v in (items or {}).values():
        if not isinstance(v, dict) or (_f(v.get("t")) or 0) < since or v.get("state") == "revised":
            continue                                   # a revised letter's stamps live on its reviewed copy
        if fake(v.get("to")) or (v.get("tm") or {}).get("dry_run"):
            skipped_fake += 1
            continue
        tm = v.get("tm")
        if not tm:
            unstamped += 1
            continue
        L = out["hot" if tm.get("hot") else "normal"]
        L["letters"] += 1
        L["fallback"][tm.get("fallback_reason") or "none (first reviewer answered)"] += 1
        L["decisions"][tm.get("decision") or "pending"] += 1
        rq, an, de, se = (_f(tm.get(k)) for k in ("requested_at", "answer_at", "decision_at", "sent_at"))
        L["st"]["requested_to_answer"].append(_d(rq, an))
        L["st"]["answer_to_decision"].append(_d(an, de))
        L["st"]["decision_to_verified_send"].append(_d(de, se))
        tot = _d(rq, se)
        L["st"]["requested_to_verified_send"].append(tot)
        if se:
            L["sent"] += 1
            if tot is not None and tot <= 300:
                L["sent_within_300s"] += 1
    res = {}
    for lane, L in out.items():
        res[lane] = {"letters_stamped": L["letters"], "verified_sent": L["sent"],
                     "verified_sent_within_300s": "%d of %d verified sends" % (L["sent_within_300s"], L["sent"]),
                     "fallback_reason": dict(L["fallback"]), "decision": dict(L["decisions"]),
                     "stages": {k: _med(xs) for k, xs in L["st"].items()}}
    res["denominators"] = ("letters_stamped = outside letters reviewed in the last %d days with timing stamps; each stage n = "
                           "letters that reached both ends of it; sends inside the review step only (gate PASS letters are "
                           "released to their channel, whose own send is counted in delivery)" % days)
    res["excluded"] = {"letters_before_timing_live": unstamped, "synthetic_or_dry_run": skipped_fake}
    res["note"] = "live letters only; a dry-run or estimate is never part of these numbers"
    return res


def acquisition(now, acq=None, days=DAYS, paths=None):
    """12-26 (spec phase 3 + section 7): the local-hour dimension (category x source x market x language x local hour),
    cross-source dedupe, the counterexample book with its audits, coverage gaps and their provider scouts. Counts only.
    `paths` (tests): {"dedupe": p, "counterex": p, "gapscout": p}"""
    paths = paths or {}
    cut = time.strftime("%Y-%m-%d", time.gmtime(now - days * 86400))
    by_lh, by_lang_lh, cells = {}, {}, {}
    for day, C in (acq or {}).items():
        if day < cut:
            continue
        for k, c in (C or {}).items():
            parts = k.split("|")
            if len(parts) != 5:
                continue
            cat, src, mkt, lang, lh = parts
            for D, kk in ((by_lh, lh), (by_lang_lh, "%s|%s" % (lang, lh)), (cells, k)):
                v = D.setdefault(kk, [0, 0, 0, 0])
                for i in range(4):
                    v[i] += int(c[i] if i < len(c) else 0)
    cols = ("read", "maybe", "genuine", "qualified")
    as_d = lambda v: dict(zip(cols, v))
    out = {"local_hour": {"by_local_hour": {h: as_d(v) for h, v in sorted(by_lh.items())},
                          "top_language_hours": {k: as_d(v) for k, v in sorted(by_lang_lh.items(), key=lambda kv: (-kv[1][3], -kv[1][2], -kv[1][0]))[:20]},
                          "top_cells": {k: as_d(v) for k, v in sorted(cells.items(), key=lambda kv: (-kv[1][3], -kv[1][2], -kv[1][1]))[:25]},
                          "cell_key": "category|source|market|language|local hour (?? = unknown geography)"}}
    for name, mod, pk in (("dedupe", "kino_dedupe", "dedupe"), ("counterexamples", "kino_counterex", "counterex"),
                          ("coverage_gaps", "kino_gapscout", "gapscout")):
        try:
            out[name] = __import__(mod).summary(paths.get(pk), now)
        except Exception as e:
            out[name] = {"error": str(e)[:160]}
    return out


def conversations(now, conv=None, days=DAYS):
    """12-26 (one Kino on every private channel): per channel - people, messages in/out, failed sends, hand drafts, history
    states, proactive events, and the measured latency per stage (receive->ingest, context, model, dispatch, delivery,
    total) as p50/p95 seconds. Counts only - no names, no words."""
    try:
        r = conv if conv is not None else __import__("kino_conv").report(days=days, now=now)
        r = dict(r)
        r.pop("capabilities", None)
        return r
    except Exception as e:
        return {"error": str(e)[:160]}


def _pct(xs, q):
    xs = sorted(x for x in xs if x is not None)
    return round(xs[max(0, math.ceil(q * len(xs)) - 1)], 1) if xs else None


FIRST_CONTACT_S = 300          # owner 12-26: first contact within 5 minutes of a contactable request being found


FIRST_CONTACT_FIX_T = 1798262915.0   # 12-26 Directive C: when the waiting fixes went live (set at deploy) - 'after' cohort from here


def _first_draft(p, ms):
    """the FIRST time a message to this request (or its provider) was ready: a route failure clears 'offered' and a later
    re-offer moves it, so the kept first_offered, the current offered, an early first contact and any send all count"""
    xs = [_f(m.get("first_offered")) for m in ms] + [_f(m.get("offered")) for m in ms] + [_f(m.get("sent")) for m in ms]
    xs.append(_f((p.get("early") or {}).get("t")))
    return min((x for x in xs if x), default=None)


def _cohort(rows):
    out = {"contactable_found": len(rows)}
    for k, (a, b) in (("found_to_matched", ("found", "matched")), ("matched_to_first_draft", ("matched", "draft")),
                      ("first_draft_to_send", ("draft", "sent")), ("found_to_first_draft", ("found", "draft")),
                      ("found_to_first_send", ("found", "sent"))):
        xs = [x for x in (_d(r[a], r[b]) for r in rows) if x is not None]
        out[k] = {"n": len(xs), "p50_s": _pct(xs, 0.5), "p95_s": _pct(xs, 0.95),
                  "within_target": sum(1 for x in xs if x <= FIRST_CONTACT_S)}
    out["found_to_first_send"]["not_sent_yet"] = sum(1 for r in rows if not r["sent"])
    return out


def first_contact(match, now, days=DAYS, since=None, fix_t=None):
    """12-26 (owner: 'measure first contact within 5 minutes'): every CONTACTABLE request found in the window (a
    permitted door was offered for it, or an early first contact made), any freshness -> found -> first draft ready and
    found -> first send accepted by the channel, p50 / p95 seconds, how many within FIRST_CONTACT_S, per stage (found ->
    matched -> first draft -> send) and before / after the 12-26 waiting fixes. Ids only, no names."""
    since = max(now - days * 86400, since or 0)
    fix_t = FIRST_CONTACT_FIX_T if fix_t is None else fix_t
    mby = collections.defaultdict(list)
    for m in (match.get("matches") or {}).values():
        if not m.get("skip_final"):
            mby[m.get("demand")].append(m)
    rows = []
    for p in (match.get("profiles") or {}).values():
        if p.get("side") != "demand":
            continue
        found = _f(p.get("found")) or _f(p.get("first"))
        if not found or found < since:
            continue
        ms = mby.get(p.get("id")) or []
        draft = _first_draft(p, ms)
        if not draft:
            continue                                   # not contactable (no permitted door): not in this measure
        sent = min((_f(m.get("sent")) for m in ms if _f(m.get("sent"))), default=None)
        matched = min([x for x in [_f(p.get("matched_at"))] + [_f(m.get("found")) for m in ms] if x], default=None)
        rows.append({"found": found, "matched": min(matched, draft) if matched else None, "draft": draft, "sent": sent})
    allc = _cohort(rows)
    out = {"target_s": FIRST_CONTACT_S, "contactable_found": allc["contactable_found"],
           "found_to_first_draft": allc["found_to_first_draft"], "found_to_first_send": allc["found_to_first_send"],
           "stages": {k: allc[k] for k in ("found_to_matched", "matched_to_first_draft", "first_draft_to_send")}}
    if fix_t:
        out["before_fix"] = _cohort([r for r in rows if r["found"] < fix_t])
        out["after_fix"] = dict(_cohort([r for r in rows if r["found"] >= fix_t]),
                                since=time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(fix_t)))
    out["means"] = ("contactable = a permitted door was offered or an early first contact made (draft ready); send = "
                    "accepted by the channel. n=0 -> no contactable request in the window: unproven, not met.")
    return out


def category_learning(d, now, days=DAYS, gap=None):
    """12-26 (owner: 'prove category learning'): kinds of work first seen in a GENUINE request in the window (origin
    evidence, not the plan's own) -> its own searches in the plan, when they were added, and its provider scout state"""
    since = now - days * 86400
    V = (d or {}).get("catvocab") or {}
    P = (d or {}).get("plan") or {}
    ev = P.get("events") or {}
    if gap is None:
        try:
            import kino_gapscout as GS
            gap = GS.load().get("gaps") or {}
        except Exception:
            gap = {}
    out = []
    for c, v in V.items():
        if v.get("origin") != "evidence" or float(v.get("first") or 0) < since:
            continue
        import kino_hunt_mix as HM
        sq = [x for x in (P.get("q") or []) if HM.norm(x.get("cat")) == c]
        sc = {k: (g.get("state") or ("scouted" if g.get("scouts") else "open")) for k, g in gap.items()
              if k.split("|", 1)[0] == c}
        e = ev.get("new_category|" + c) or {}
        try:
            import kino_adapters as AD
            tender = bool(v.get("sources")) and all((AD.ADAPTERS.get(x) or {}).get("alloc") == "research_value"
                                                    for x in v.get("sources") or {})
        except Exception:
            tender = False
        out.append({"category": c, "acted_on": not tender,
                    **({"why_not": "seen only in public-tender notices: teaches the vocabulary, no searches / scout"}
                       if tender else {}), "first": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(float(v["first"]))),
                    "genuine_requests": int(v.get("requests") or 0), "qualified": int(v.get("qualified") or 0),
                    "searches_in_plan": len(sq), "searches_added": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(
                        float(e["t"]))) if e.get("t") else None,
                    "waiting_for_searches": c in ((d or {}).get("pending_cats") or {}),
                    "provider_scout": sc or "not yet (scouted when matching finds nobody fits)"})
    out.sort(key=lambda r: r["first"], reverse=True)
    return {"new_categories": len(out), "acted_on": sum(1 for r in out if r["acted_on"]), "cases": out[:20],
            "means": "a kind of work first seen in a genuine request (not a reject, not the plan's own label) -> its own "
                     "searches (partial replan) and a provider scout. 0 = no genuine request outside known kinds yet."}


def business(people, deals_, payments_, now, regs=None, cat=None, sup=None, days=DAYS):
    """12-26 (owner: 'measure business, not volume'): the ladder first - new actionable sources, providers agreed,
    genuine customer conversations, quotes / negotiations, missions done, verified payments"""
    out = {}
    try:
        import kino_adapters as AD
        rows = AD.report(cat if cat is not None else AD.catalog(regs, have={"bsky_token"}))
        out["actionable_sources"] = {
            "public": sorted(k for k, r in rows.items() if r["contact"] and r["kind"] != "intake" and r["eligible"]),
            "internal_lanes": sorted(k for k, r in rows.items() if r["contact"] and r["kind"] == "intake" and r["eligible"]),
            "read_only": sorted(k for k, r in rows.items() if r["eligible"] and not r["contact"]),
            "means": "public = a searched source where contact is permitted in writing; read_only teaches, never contacts"}
    except Exception as e:
        out["actionable_sources"] = {"error": str(e)[:120]}
    try:
        if sup is None:
            import kino_suppliers as KS
            sup = KS.load().get("suppliers") or {}
        cons = [s for s in sup.values() if isinstance(s, dict) and s.get("status") == "consented"]
        out["providers_agreed"] = {"total": len(cons), "new_in_window": sum(
            1 for s in cons if float((s.get("consent") or {}).get("at") or s.get("first") or 0) >= now - days * 86400)}
    except Exception as e:
        out["providers_agreed"] = {"error": str(e)[:120]}
    pp = people or {}
    out["customer_conversations"] = {"replied": pp.get("replied"), "in_conversation": pp.get("in_conversation")}
    out["quotes_negotiations"] = {"quoted": pp.get("quoted"), "agreed": pp.get("agreed"),
                                  "deal_stages": (deals_ or {}).get("by_stage") if isinstance(deals_, dict) else None}
    out["missions_done"] = {"served": pp.get("served"), "verified_bookings": pp.get("verified_bookings")}
    out["verified_payments"] = {"paid_orders": pp.get("paid_orders"), "money_received": pp.get("money_received")}
    return out


def build(now=None, match=None, leads=None, opps=None, book=None, lines=None, whop=None, promo=None, people=None, search=None,
          ops=None, cstats=None, acq=None, acq_paths=None, conv=None, demand=None, cat=None, sup=None, gap=None):
    now = now or time.time()
    if match is not None:            # 12-26: a caller that passes its own book (a test) never gets a live store for the new blocks
        demand, cat, sup, gap = ({} if demand is None else demand), ({} if cat is None else cat), \
            ({} if sup is None else sup), ({} if gap is None else gap)
    if match is None:
        import kino_match as M
        match = M.load()
    if leads is None or cstats is None or acq is None:
        import kino_demand as KD
        _dd = KD._j(None)
        leads = (_dd.get("leads") or {}) if leads is None else leads
        cstats = (_dd.get("cstats") or {}) if cstats is None else cstats
        acq = (_dd.get("acq") or {}) if acq is None else acq
    if opps is None:
        try:
            import kino_income as KI
            opps = json.load(open(KI.STORE, encoding="utf-8")).get("opps") or {}
        except Exception:
            opps = {}
    if book is None:
        try:
            book = __import__("kino_brokerage").load()["deals"]
        except Exception:
            book = {}
    if people is None:
        try:
            import kino_funnel as KF
            F = KF.build(now)
            people = {k: F.get(k) for k in ("messaged", "messaged_own_offer", "messaged_introduction", "replied",
                                            "in_conversation", "quoted", "agreed", "verified_bookings", "served",
                                            "paid_orders", "money_received")}
        except Exception as e:
            people = {"error": str(e)[:160]}
    if search is None:
        try:
            import kino_match as M
            g = M.geo_funnel(now=now)
            search = {"by_geography": g.get("by_geography"), "by_source": g.get("by_source"),
                      "by_local_hour": g.get("by_local_hour"),
                      "markets_explored": g.get("markets_explored"), "unknown_geography_read": g.get("unknown_geography_read")}
        except Exception as e:
            search = {"error": str(e)[:160]}
    dl, pay = deals(book, now), payments(book, whop, promo)
    if demand is None:
        try:
            import kino_demand as KD
            demand = KD._j(None)
        except Exception:
            demand = {}
    # 12-26 (owner: business, not volume): the business ladder first; searches / posts counts at the bottom
    return {"window_days": DAYS, "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
            "business": business(people, dl, pay, now, cat=cat, sup=sup),
            "first_contact": first_contact(match, now),
            "category_learning": category_learning(demand, now, gap=gap),
            "people": people, "deals": dl, "payments": pay, "spend": spend(now, lines=lines),
            "delivery": delivery(now, ops, match.get("outbox") or {}),
            "added_value": added_value(match, now),
            "review_timing": review_timing(now),
            "category_coverage": category_coverage(cstats, leads, match, opps, now),
            "source_registry": source_registry(cstats, leads, match, opps, now),
            "acquisition": acquisition(now, acq, paths=acq_paths),
            "conversations": conversations(now, conv),
            "hot_latency": hot_latency(match, leads, now),
            "hot_latency_fresh_cohort": hot_latency(match, leads, now, since=COHORT_SINCE),
            "hot_latency_all_live_cohort": hot_latency(match, leads, now, since=COHORT_ALL_LIVE),
            "search": search, "radar": radar(leads, match, opps, now),
            "note": "facts from his books; unique people; money per currency; zero is zero. hot_latency_fresh_cohort = HOT "
                    "requests found after the 12-25 14:05 UTC deploy; hot_latency_all_live_cohort = after the 15:21 UTC deploy of "
                    "every global-matchmaking module."}


def body(now=None, me="kino"):
    b = build(now)
    b.update(schema_version=1, written_by=me)
    return b


if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False, indent=1, default=str)[:6000])
