"""kino_opsdash.py - 2026-12-26 (owner: "a dynamic admin page to monitor and follow the whole global matchmaking, sources,
jobs etc, all metrics"). The JSON behind /<token>/ops (owner only, read only).

Reads his own books and never writes them: demand hunt, match book, source registry + adapters, suppliers, gap scout,
dispatch, missions, direct jobs, deal book, people funnel, conversation latency. No AI call, no network call.

Two layers:
  build(inp, now)  pure: inputs (already loaded dicts) -> every section. Each section is built on its own (try/except),
                   so one broken book never blanks the page. Zero is zero; a missing book says "no data yet".
  payload()        the app's entry: returns the latest build at once and refreshes it in one background thread when it
                   is older than TTL_S (the live inputs take a few seconds to read; a request never waits for them).

Privacy: counts, short hashed ids, business categories, countries and languages only - never a name, an address, a
handle, a link or a message text. A final scrub removes anything shaped like an email, a phone number or a link."""
import collections
import hashlib
import json
import math
import os
import re
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TTL_S = 45                     # the page polls every 60 s; a build older than this is refreshed in the background
RECHECK_WARN_DAYS = 35         # a source whose permission recheck falls within this many days is highlighted
WINDOWS = (1, 7)
_C = {"t": 0.0, "data": None, "busy": False, "err": "", "secs": None}
_L = threading.Lock()


# ------------------------------------------------------------------------------------------------ helpers
def _f(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except Exception:
        return None


def _iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t)) if t else None


def _hid(x):
    return hashlib.sha1(str(x or "").encode("utf-8", "ignore")).hexdigest()[:10]


def _pct(xs, q):
    xs = sorted(x for x in xs if x is not None)
    return round(xs[max(0, math.ceil(q * len(xs)) - 1)], 1) if xs else None


def _cc(x):
    s = str(x or "").strip().upper()
    return s[:2] if len(s) >= 2 and s[:2].isalpha() and s not in ("?", "") else ""


def _lang(x):
    s = str(x or "").strip().lower().split("-")[0][:3]
    return s if s.isalpha() else ""


def _cat(x):
    s = re.sub(r"\s+", " ", str(x or "")).strip()[:60]
    return s if s and s != "?" else ""


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_HANDLE = re.compile(r"@[\w.-]{2,}")
_PHONE = re.compile(r"(?<![\w-])\+?\d{1,3}[ .]\(?\d{2,4}\)?[ .]\d{2,4}[ .]\d{2,4}")
_LINK = re.compile(r"(https?://|www\.|at://)\S+")


def _scrub_s(s):
    s = _LINK.sub("[link]", s)
    s = _EMAIL.sub("[email]", s)
    s = _HANDLE.sub("[handle]", s)
    return _PHONE.sub("[phone]", s)


def scrub(o):
    """last line of defence: no email / handle / phone / link shape survives in any key or value"""
    if isinstance(o, dict):
        return {_scrub_s(str(k)): scrub(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [scrub(v) for v in o]
    if isinstance(o, str):
        return _scrub_s(o)
    return o


def _genuine(l):
    return bool((l.get("ctx") or {}).get("genuine_buyer")) or str(l.get("klass") or "").startswith("confirmed")


def _sent_t(m):
    return _f(m.get("sent")) or _f(m.get("pursued"))


# ------------------------------------------------------------------------------------------------ sections (pure)
LADDER = (("found", "Requests found"), ("genuine", "Genuine"), ("qualified", "Qualified"),
          ("contactable", "Contactable"), ("contacted", "People contacted"), ("replied", "Replies"),
          ("in_conversation", "Conversations"), ("quoted", "Quotes"), ("served", "Missions done"),
          ("paid", "Verified payments"))


def ladder(inp, now, days):
    since = now - days * 86400
    leads = (inp.get("demand") or {}).get("leads") or {}
    door = inp.get("door_ok") or (lambda l: bool(l.get("qualified")) and not l.get("research_only")
                                  and bool(l.get("channel")))
    c = collections.Counter()
    for l in leads.values():
        if (_f(l.get("found")) or 0) < since:
            continue
        c["found"] += 1
        c["genuine"] += _genuine(l)
        c["qualified"] += bool(l.get("qualified"))
        try:
            c["contactable"] += bool(door(l))
        except Exception:
            pass
    rounds = [r for r in (inp.get("demand") or {}).get("rounds") or [] if (_f(r.get("t")) or 0) >= since]
    M = ((inp.get("match") or {}).get("matches") or {}).values()
    intros = sum(1 for m in M if (_sent_t(m) or 0) >= since)
    replied_w = sum(1 for m in M if (_f(m.get("replied")) or 0) >= since)
    pp = inp.get("people") or {}
    w = "24 h" if days == 1 else "%d d" % days
    vals = {"found": (c["found"], w), "genuine": (c["genuine"], w), "qualified": (c["qualified"], w),
            "contactable": (c["contactable"], w), "contacted": (pp.get("messaged"), "all time"),
            "replied": (pp.get("replied"), "all time"), "in_conversation": (pp.get("in_conversation"), "all time"),
            "quoted": (pp.get("quoted"), "all time"), "served": (pp.get("served"), "all time"),
            "paid": (pp.get("paid_orders"), "all time")}
    steps = []
    for k, lab in LADDER:
        v, sc = vals[k]
        v = int(v) if isinstance(v, (int, float)) else None
        steps.append({"key": k, "label": lab, "value": v, "scope": sc,
                      "state": "no data" if v is None else ("real" if v > 0 else "zero")})
    money = pp.get("money_received") if isinstance(pp.get("money_received"), dict) else {}
    return {"window": w, "steps": steps,
            "revenue": {k: round(float(v), 2) for k, v in money.items() if _f(v)},
            "volume": {"search_rounds": len(rounds), "searches": sum(int(r.get("searches") or 0) for r in rounds),
                       "posts_read": sum(int(r.get("read") or 0) for r in rounds),
                       "fresh_posts": sum(int(r.get("fresh") or 0) for r in rounds)},
            "window_intros_sent": intros, "window_intro_replies": replied_w,
            "agreed_all_time": pp.get("agreed"),
            "means": "first four steps = requests found in the window (one per post); the rest = unique people in his "
                     "books since the start (verified evidence only). Money only from verified payments."}


STATUS_LABEL = {"live": "active", "pilot": "pilot", "research_only": "research only", "blocked": "blocked",
                "permission_needed": "on hold", "discovered": "on hold", "candidate": "on hold"}


def sources(inp, now):
    regs = inp.get("regs") or {}
    met = (inp.get("source_metrics") or {}).get("by_source") or {}
    ad = inp.get("adapters") or {}
    per_round = {k: int((r or {}).get("per_round") or 0) for k, r in ad.items() if (r or {}).get("eligible")}
    tot = sum(per_round.values()) or 0
    leads = (inp.get("demand") or {}).get("leads") or {}
    win = collections.defaultdict(lambda: collections.Counter())
    for l in leads.values():
        sid = l.get("source_id") or l.get("where") or "?"
        t = _f(l.get("found")) or 0
        for d in WINDOWS:
            if t >= now - d * 86400:
                win[sid]["found_%dd" % d] += 1
                win[sid]["genuine_%dd" % d] += _genuine(l)
    rows = []
    for sid in sorted(set(regs) | set(met) | set(ad)):
        r = regs.get(sid) or {}
        x = met.get(sid) or {}
        a = ad.get(sid) or {}
        st = r.get("status") or a.get("status") or "unregistered"
        perms = r.get("permissions") or {}
        rc = str(r.get("recheck") or "")
        rc_days = None
        try:
            rc_days = round((time.mktime(time.strptime(rc[:10], "%Y-%m-%d")) - now) / 86400, 1)
        except Exception:
            pass
        read = int(x.get("read") or 0)
        rows.append({
            "id": sid, "status": st, "status_label": STATUS_LABEL.get(st, st.replace("_", " ")),
            "kind": a.get("kind") or r.get("access") or "", "contact_allowed": bool(a.get("contact")),
            "permitted": sorted(k for k, v in perms.items() if v == "yes"),
            "markets": list(r.get("markets") or [])[:12], "languages": list(r.get("languages") or [])[:12],
            "searches": int(x.get("attempted") or 0), "reads": read, "fresh": int(x.get("fresh") or 0),
            "genuine": int(x.get("genuine") or 0), "qualified": int(x.get("qualified") or 0),
            "contactable": int(x.get("contactable") or 0), "sent": int(x.get("sent") or 0),
            "replies": int(x.get("reply") or 0), "paid": int(x.get("paid") or 0),
            "yield_genuine_pct": round(100.0 * int(x.get("genuine") or 0) / read, 2) if read else None,
            "yield_qualified_pct": round(100.0 * int(x.get("qualified") or 0) / read, 2) if read else None,
            "quota_share_pct": round(100.0 * per_round.get(sid, 0) / tot, 1) if tot and sid in per_round else None,
            "per_round": per_round.get(sid),
            "found_24h": win[sid]["found_1d"], "found_7d": win[sid]["found_7d"],
            "genuine_24h": win[sid]["genuine_1d"], "genuine_7d": win[sid]["genuine_7d"],
            "recheck": rc or None, "recheck_in_days": rc_days,
            "recheck_soon": rc_days is not None and rc_days <= RECHECK_WARN_DAYS})
    order = {"live": 0, "pilot": 1, "research_only": 2, "permission_needed": 3, "discovered": 4, "blocked": 5}
    rows.sort(key=lambda r: (order.get(r["status"], 6), -r["reads"], r["id"]))
    by = collections.Counter(r["status_label"] for r in rows)
    return {"rows": rows, "by_status": dict(by), "contactable_sources": sum(1 for r in rows if r["contact_allowed"]),
            "recheck_soon": sum(1 for r in rows if r["recheck_soon"]),
            "recheck_queue": len((inp.get("source_metrics") or {}).get("recheck_queue") or {}),
            "means": "searches / reads / genuine / qualified since tracking began (his per-cell books); found 24 h / 7 d "
                     "from the requests he kept; quota = share of a search round's reads."}


# business hours in each region's own time zone (Mon-Fri 09:00-18:00 local)
REGIONS = (("Tokyo", "Asia/Tokyo", 9), ("Sydney", "Australia/Sydney", 11), ("Singapore", "Asia/Singapore", 8),
           ("Mumbai", "Asia/Kolkata", 5.5), ("Dubai", "Asia/Dubai", 4), ("Lagos", "Africa/Lagos", 1),
           ("Paris", "Europe/Paris", 1), ("London", "Europe/London", 0), ("Sao Paulo", "America/Sao_Paulo", -3),
           ("New York", "America/New_York", -5), ("Los Angeles", "America/Los_Angeles", -8))


def _local(zone, off, now):
    try:
        import datetime
        from zoneinfo import ZoneInfo
        d = datetime.datetime.fromtimestamp(now, ZoneInfo(zone))
        return d.hour + d.minute / 60.0, d.weekday(), d.strftime("%H:%M")
    except Exception:
        t = time.gmtime(now + off * 3600)
        return t.tm_hour + t.tm_min / 60.0, t.tm_wday, time.strftime("%H:%M", t)


def world(inp, now, days):
    since = now - days * 86400
    leads = (inp.get("demand") or {}).get("leads") or {}
    cc, lg = {}, {}
    for l in leads.values():
        if (_f(l.get("found")) or 0) < since:
            continue
        c = _cc(l.get("country")) or _cc(l.get("market")) or "unknown"
        g = _lang(l.get("lang")) or "?"
        for t, k in ((cc, c), (lg, g)):
            r = t.setdefault(k, {"found": 0, "genuine": 0, "qualified": 0})
            r["found"] += 1
            r["genuine"] += _genuine(l)
            r["qualified"] += bool(l.get("qualified"))
    # searches per market from the durable search funnel (per day x source|geo|lang|hour cells)
    F = (inp.get("demand") or {}).get("funnel") or {}
    cut = time.strftime("%Y-%m-%d", time.gmtime(since))
    geo_read = collections.Counter()
    for day, cells in F.items():
        if day < cut:
            continue
        for k, v in (cells or {}).items():
            g = (str(k).split("|") + ["?", "?"])[1]
            try:
                geo_read[g] += int(v[0])
            except Exception:
                pass
    srt = lambda t: [dict(v, key=k) for k, v in sorted(t.items(), key=lambda kv: (-kv[1]["found"], kv[0]))][:30]
    regions = []
    for name, zone, off in REGIONS:
        h, wd, hm = _local(zone, off, now)
        regions.append({"region": name, "local_time": hm, "business_hours": wd < 5 and 9 <= h < 18,
                        "awake": 8 <= h < 23})
    return {"window": "24 h" if days == 1 else "%d d" % days, "countries": srt(cc), "languages": srt(lg),
            "markets_read": dict(geo_read.most_common(30)), "regions_now": regions,
            "in_business_hours": [r["region"] for r in regions if r["business_hours"]],
            "means": "country = stated or read on the request (never guessed from the language); unknown = not stated."}


def categories(inp, now, days):
    since = now - days * 86400
    d = inp.get("demand") or {}
    cst = d.get("cstats") or {}
    known = {}
    for k, v in cst.items():
        c = _cat(str(k).split("|")[0])
        if not c:
            continue
        r = known.setdefault(c, {"searches": 0, "reads": 0, "fresh": 0, "genuine": 0, "qualified": 0, "sources": set(),
                                 "markets": set()})
        r["searches"] += int((v or {}).get("attempts") or 0)
        r["reads"] += int((v or {}).get("coverage") or (v or {}).get("hits") or 0)
        r["fresh"] += int((v or {}).get("fresh") or 0)
        r["genuine"] += int((v or {}).get("genuine") or 0)
        r["qualified"] += int((v or {}).get("qualified") or 0)
        p = (str(k).split("|") + ["?", "?"])
        r["sources"].add(p[1])
        if _cc(p[2]):
            r["markets"].add(_cc(p[2]))
    wl = collections.Counter()
    for l in (d.get("leads") or {}).values():
        if (_f(l.get("found")) or 0) >= since and _genuine(l):
            wl[_cat(l.get("category") or l.get("plan_cat") or l.get("service")) or "unlabelled"] += 1
    V = d.get("catvocab") or {}
    learned = []
    for c, v in V.items():
        if (v or {}).get("origin") != "evidence":
            continue
        learned.append({"category": _cat(c), "first": _iso(_f(v.get("first"))),
                        "new_in_window": (_f(v.get("first")) or 0) >= since,
                        "genuine_requests": int(v.get("requests") or 0), "qualified": int(v.get("qualified") or 0),
                        "markets": sorted(_cc(x) or "?" for x in (v.get("markets") or {}))[:8],
                        "languages": sorted(_lang(x) or "?" for x in (v.get("langs") or {}))[:8],
                        "waiting_for_searches": c in (d.get("pending_cats") or {})})
    learned.sort(key=lambda r: r["first"] or "", reverse=True)
    cl = inp.get("category_learning") or {}
    acted = {r.get("category"): r.get("acted_on") for r in (cl.get("cases") or []) if isinstance(r, dict)}
    for r in learned:
        if r["category"] in acted:
            r["acted_on"] = acted[r["category"]]
    rows = [dict(v, category=k, sources=sorted(v["sources"]), markets=sorted(v["markets"])[:10],
                 genuine_in_window=wl.get(k, 0)) for k, v in known.items()]
    rows.sort(key=lambda r: (-r["qualified"], -r["genuine"], -r["reads"]))
    plan = (d.get("plan") or {}).get("q") or []
    return {"window": "24 h" if days == 1 else "%d d" % days, "known": rows[:40], "known_total": len(rows),
            "learned": learned[:20], "learned_total": len(learned),
            "learned_in_window": sum(1 for r in learned if r["new_in_window"]),
            "plan_categories": len({_cat(q.get("cat")) for q in plan if _cat(q.get("cat"))}),
            "genuine_by_category_window": dict(wl.most_common(15)),
            "means": "known = kinds of work he searches (per-cell books since tracking began); learned = kinds first "
                     "seen in a genuine request, never the plan's own label."}


def matchmaking(inp, now, days):
    since = now - days * 86400
    mb = inp.get("match") or {}
    P = mb.get("profiles") or {}
    is_hot = inp.get("is_hot") or (lambda p, n: p.get("side") == "demand" and p.get("state") in ("open", "unread")
                                   and not p.get("closed") and p.get("fresh") in ("hot", "warm", "warm_ext"))
    hot = 0
    for p in P.values():
        try:
            hot += bool(is_hot(p, now))
        except Exception:
            pass
    M = [m for m in (mb.get("matches") or {}).values() if (_f(m.get("found")) or 0) >= since]
    buckets, parked, scored, skips, sectors = collections.Counter(), 0, 0, collections.Counter(), collections.Counter()
    for m in M:
        v = m.get("value") if isinstance(m.get("value"), dict) else None
        if v and _f(v.get("score")) is not None:
            scored += 1
            buckets["%.1f" % (math.floor(_f(v["score"]) * 10) / 10)] += 1
            parked += bool(v.get("park"))
        if m.get("skip") and not _sent_t(m):
            skips[str(m.get("skip"))[:70]] += 1
        sectors[_cat(str(m.get("sector") or "").lower()) or "unlabelled"] += 1
    sc = collections.Counter(p.get("side", "?") + ":" + str(p.get("state") or "?") for p in P.values())
    return {"window": "24 h" if days == 1 else "%d d" % days,
            "matches": len(M), "hot_now": hot,
            "offered": sum(1 for m in M if m.get("offered")), "intros_sent": sum(1 for m in M if _sent_t(m)),
            "replied": sum(1 for m in M if m.get("replied")), "deals": sum(1 for m in M if m.get("deal")),
            "cancelled": sum(1 for m in M if m.get("cancelled") and not _sent_t(m)),
            "value_scored": scored, "value_parked": parked,
            "value_buckets": dict(sorted(buckets.items())), "skip_reasons": dict(skips.most_common(6)),
            "sectors": dict(sectors.most_common(10)),
            "profiles": {"demand_open": sc.get("demand:open", 0), "supply_open": sc.get("supply:open", 0),
                         "total": len(P)},
            "outbox": len(mb.get("outbox") or {}),
            "means": "a match = a possible pair (nobody reached); intro sent = a letter or comment really left; value "
                     "score = added value of the introduction (parked = nothing extra to offer yet)."}


def providers(inp, now, days):
    since = now - days * 86400
    sup = inp.get("suppliers") or {}
    st = collections.Counter(str((s or {}).get("status") or "?") for s in sup.values())
    cons = [s for s in sup.values() if isinstance(s, dict) and s.get("status") == "consented"]
    svc = collections.Counter()
    for s in sup.values():
        if isinstance(s, dict) and s.get("status") in ("verified", "consented"):
            for x in (s.get("services") or [])[:6]:
                c = _cat(x if isinstance(x, str) else (x or {}).get("name") if isinstance(x, dict) else "")
                if c:
                    svc[c.lower()[:40]] += 1
    gaps = []
    for k, g in (inp.get("gaps") or {}).items():
        if not isinstance(g, dict):
            continue
        sc = g.get("scouts") or []
        gaps.append({"kind": _cat(g.get("kind") or str(k).split("|")[0]), "market": str(g.get("market") or "")[:16],
                     "requests": int(g.get("requests") or 0), "scouts": len(sc),
                     "found": sum(int((x or {}).get("results") or 0) for x in sc),
                     "picked": sum(int((x or {}).get("picked") or 0) for x in sc),
                     "state": g.get("state") or ("scouted" if sc else "open"),
                     "first": _iso(_f(g.get("first")))})
    gaps.sort(key=lambda r: -r["requests"])
    hunt = inp.get("hunt") or {}
    ds = collections.Counter(str((d or {}).get("state") or "?") for d in ((inp.get("dispatch") or {}).get("demands") or {}).values())
    return {"window": "24 h" if days == 1 else "%d d" % days, "total": len(sup), "by_status": dict(st),
            "consented": len(cons),
            "consented_new_in_window": sum(1 for s in cons if (_f((s.get("consent") or {}).get("at")) or _f(s.get("first")) or 0) >= since),
            "new_in_window": sum(1 for s in sup.values() if isinstance(s, dict) and (_f(s.get("first")) or 0) >= since),
            "services": dict(svc.most_common(12)), "gaps": gaps[:15],
            "hunt": {"people_found": hunt.get("people"), "last_market": ((hunt.get("last_muse") or {}).get("market"))},
            "dispatch": dict(ds),
            "means": "consented = a provider said yes in writing; gaps = kinds of work asked for where nobody fits yet."}


def jobs(inp, now, days):
    since = now - days * 86400
    ms = inp.get("missions") or []
    mst = collections.Counter(str(m.get("status") or "?") for m in ms if isinstance(m, dict))
    paid_m = sum(1 for m in ms if isinstance(m, dict) and m.get("paid"))
    opps = inp.get("opps") or {}
    ost = collections.Counter(str(o.get("status") or "?") for o in opps.values() if isinstance(o, dict))
    ow = collections.Counter(str(o.get("status") or "?") for o in opps.values()
                             if isinstance(o, dict) and (_f(o.get("first")) or 0) >= since)
    book = inp.get("book") or {}
    bst = collections.Counter(str((x or {}).get("status") or "?") for x in book.values())
    dl = inp.get("deals_summary") or {}
    return {"window": "24 h" if days == 1 else "%d d" % days,
            "missions": {"open": mst.get("waiting", 0) + mst.get("watching", 0), "in_progress": mst.get("working", 0),
                         "delivered": mst.get("done", 0), "paid": paid_m, "by_status": dict(mst), "total": len(ms)},
            "direct_jobs": {"by_status": dict(ost.most_common(10)), "new_in_window": dict(ow.most_common(8)),
                            "applied": ost.get("applied", 0), "answered": ost.get("answered", 0)},
            "deal_book": {"by_status": dict(bst), "unique_buyers": dl.get("unique_buyers"),
                          "fees_agreed": dl.get("fees_agreed")},
            "means": "missions = client work he runs; direct jobs = paid tasks he found and judged; deal book = "
                     "introductions with a fee."}


def speed(inp, now, days):
    lat = (inp.get("latency") or {}).get(days) or {}
    rows = []
    for ch, S in (lat or {}).items():
        for stg, v in (S or {}).items():
            rows.append({"channel": str(ch)[:30], "stage": str(stg)[:40], "n": int((v or {}).get("n") or 0),
                         "p50_s": _f((v or {}).get("p50_s")), "p95_s": _f((v or {}).get("p95_s"))})
    rows.sort(key=lambda r: -r["n"])
    fc = (inp.get("first_contact") or {}).get(days) or {}
    return {"window": "24 h" if days == 1 else "%d d" % days, "reply_latency": rows[:20],
            "first_contact": {"target_s": fc.get("target_s", 300), "contactable_found": fc.get("contactable_found"),
                              "to_first_draft": fc.get("found_to_first_draft"), "to_first_send": fc.get("found_to_first_send")}
            if fc else None,
            "means": "reply latency measured per channel (seconds); first contact = found -> first draft / send for "
                     "contactable requests, target 5 minutes."}


def activity(inp, now, n=30):
    ev = []
    d = inp.get("demand") or {}
    for r in (d.get("rounds") or [])[-6:]:          # a few rounds only: business events first
        t = _f(r.get("t"))
        if t:
            ev.append({"t": t, "kind": "search", "what": "%s round: %d searches, %d fresh, %d qualified" % (
                str(r.get("src") or "search"), int(r.get("searches") or 0), int(r.get("fresh") or 0),
                int(r.get("qualified") or 0)), "level": "good" if r.get("qualified") else "info"})
    for u, l in (d.get("leads") or {}).items():
        t = _f(l.get("found"))
        if t and (l.get("qualified") or _genuine(l)):
            ev.append({"t": t, "kind": "request", "id": _hid(u), "level": "good" if l.get("qualified") else "info",
                       "what": "%s request%s%s" % ("qualified" if l.get("qualified") else "genuine",
                                                   (" · " + (_cat(l.get("category") or l.get("service")) or "")) if
                                                   _cat(l.get("category") or l.get("service")) else "",
                                                   (" · " + (_cc(l.get("country")) or "")) if _cc(l.get("country")) else "")})
    for mid, m in ((inp.get("match") or {}).get("matches") or {}).items():
        for k, lab, lv in (("found", "match found", "info"), ("offered", "intro drafted", "info"),
                           ("sent", "intro sent", "good"), ("pursued", "intro sent", "good"),
                           ("replied", "reply received", "good")):
            t = _f(m.get(k))
            if t:
                ev.append({"t": t, "kind": "match", "id": _hid(mid), "level": lv,
                           "what": lab + ((" · " + _cat(str(m.get("sector") or "").lower())) if m.get("sector") else "")})
    for e in ((inp.get("dispatch") or {}).get("events") or [])[-40:]:
        t = _f((e or {}).get("t"))
        if t:
            ev.append({"t": t, "kind": "dispatch", "id": _hid(e.get("demand")), "level": "info",
                       "what": "provider dispatch: " + str(e.get("kind") or "?")[:30]})
    for c, v in (d.get("catvocab") or {}).items():
        t = _f((v or {}).get("first"))
        if t and (v or {}).get("origin") == "evidence":
            ev.append({"t": t, "kind": "learned", "level": "good", "what": "new kind of work learned · " + _cat(c)})
    for s in (inp.get("suppliers") or {}).values():
        if isinstance(s, dict) and s.get("status") == "consented":
            t = _f((s.get("consent") or {}).get("at")) or _f(s.get("first"))
            if t:
                ev.append({"t": t, "kind": "provider", "id": _hid(s.get("id")), "level": "good",
                           "what": "provider agreed to cooperate"})
    ev = [e for e in ev if e["t"] <= now + 60]
    ev.sort(key=lambda e: -e["t"])
    out = []
    for e in ev[:n]:
        e = dict(e)
        e["at"] = _iso(e.pop("t"))
        out.append(e)
    return {"events": out}


SECTIONS = ("ladder", "sources", "world", "categories", "matchmaking", "providers", "jobs", "speed", "activity")


def _has(sec, name):
    """an honest 'no data yet' flag per section"""
    try:
        if name == "ladder":
            return any(s["value"] for s in sec["steps"])
        if name == "sources":
            return bool(sec["rows"])
        if name == "world":
            return bool(sec["countries"] or sec["markets_read"])
        if name == "categories":
            return bool(sec["known"] or sec["learned"])
        if name == "matchmaking":
            return bool(sec["matches"] or sec["profiles"]["total"])
        if name == "providers":
            return bool(sec["total"] or sec["gaps"])
        if name == "jobs":
            return bool(sec["missions"]["total"] or sec["direct_jobs"]["by_status"] or sec["deal_book"]["by_status"])
        if name == "speed":
            return bool(sec["reply_latency"] or (sec["first_contact"] or {}).get("contactable_found"))
        if name == "activity":
            return bool(sec["events"])
    except Exception:
        return False
    return False


def build(inp, now=None):
    now = now or time.time()
    upd = (inp or {}).get("updated") or {}
    errs = dict((inp or {}).get("errors") or {})
    out = {"updated": _iso(now), "windows": {}, "errors": errs}
    funcs = {"ladder": ladder, "world": world, "categories": categories, "matchmaking": matchmaking,
             "providers": providers, "jobs": jobs, "speed": speed}
    for d in WINDOWS:
        w = {}
        for name, fn in funcs.items():
            try:
                s = fn(inp, now, d)
                s["has_data"] = _has(s, name)
            except Exception as e:
                s = {"error": "%s: %s" % (type(e).__name__, str(e)[:120]), "has_data": False}
            s["updated"] = upd.get(name) or _iso(now)
            w[name] = s
        out["windows"]["24h" if d == 1 else "%dd" % d] = w
    for name, fn in (("sources", sources), ("activity", activity)):
        try:
            s = fn(inp, now)
            s["has_data"] = _has(s, name)
        except Exception as e:
            s = {"error": "%s: %s" % (type(e).__name__, str(e)[:120]), "has_data": False}
        s["updated"] = upd.get(name) or _iso(now)
        out[name] = s
    return scrub(out)


# ------------------------------------------------------------------------------------------------ live inputs (read only)
def _jl(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return default


def live_inputs(now=None):
    """every book, read only, each on its own (a broken one is reported, the rest still load)"""
    now = now or time.time()
    inp, err, upd = {}, {}, {}

    def step(key, fn):
        try:
            inp[key] = fn()
            upd[key] = _iso(time.time())
        except Exception as e:
            err[key] = "%s: %s" % (type(e).__name__, str(e)[:120])

    def _demand():
        import kino_demand as KD
        inp["door_ok"] = getattr(KD, "_door_ok", None)
        return KD._j(None)
    step("demand", _demand)
    if inp.get("door_ok") is None:
        inp.pop("door_ok", None)

    def _match():
        import kino_match as M
        inp["is_hot"] = M.is_hot
        return M.load()
    step("match", _match)
    step("regs", lambda: __import__("kino_source_registry").load())
    step("adapters", lambda: (lambda AD: AD.report(AD.catalog(inp.get("regs"), have={"bsky_token"})))(__import__("kino_adapters")))
    step("opps", lambda: _jl(os.path.join(HERE, "kino_income.json"), {}).get("opps") or {})
    d = inp.get("demand") or {}
    step("source_metrics", lambda: __import__("kino_source_registry").metrics(
        d.get("cstats") or {}, d.get("leads") or {}, inp.get("match") or {}, inp.get("opps") or {}, now, inp.get("regs")))
    step("suppliers", lambda: __import__("kino_suppliers").load().get("suppliers") or {})
    step("gaps", lambda: __import__("kino_gapscout").load().get("gaps") or {})
    step("hunt", lambda: __import__("kino_provider_hunt").summary())
    step("dispatch", lambda: __import__("kino_dispatch").load())
    step("missions", lambda: _jl(os.path.join(HERE, "kino_missions.json"), {}).get("missions") or [])
    step("book", lambda: __import__("kino_brokerage").load().get("deals") or {})

    def _people():
        import kino_funnel as KF
        F = KF.build(now, opps=inp.get("opps"))
        return {k: F.get(k) for k in ("messaged", "replied", "in_conversation", "quoted", "agreed", "served",
                                      "verified_bookings", "paid_orders", "money_received")}
    step("people", _people)

    def _cr():
        import kino_comreport as CR
        fc, cl, dl = {}, None, None
        for dd in WINDOWS:
            try:
                fc[dd] = CR.first_contact(inp.get("match") or {}, now, days=dd)
            except Exception as e:
                err["first_contact_%d" % dd] = str(e)[:120]
        try:
            cl = CR.category_learning(d, now, days=7, gap=inp.get("gaps") or {})
        except Exception as e:
            err["category_learning"] = str(e)[:120]
        try:
            dl = CR.deals(inp.get("book") or {}, now)
        except Exception as e:
            err["deals"] = str(e)[:120]
        inp["first_contact"], inp["category_learning"], inp["deals_summary"] = fc, cl or {}, dl or {}
        return True
    step("comreport", _cr)

    def _lat():
        import kino_conv as KC
        return {dd: KC.latency(dd, now=now) for dd in WINDOWS}
    step("latency", _lat)
    inp["errors"], inp["updated"] = err, {
        "ladder": upd.get("people") or upd.get("demand"), "sources": upd.get("source_metrics"),
        "world": upd.get("demand"), "categories": upd.get("demand"), "matchmaking": upd.get("match"),
        "providers": upd.get("suppliers"), "jobs": upd.get("missions"), "speed": upd.get("latency"),
        "activity": upd.get("match")}
    return inp


def _refresh():
    t0 = time.time()
    try:
        data = build(live_inputs(t0), t0)
        data["build_secs"] = round(time.time() - t0, 2)
        with _L:
            _C.update(t=t0, data=data, err="", secs=data["build_secs"])
    except Exception as e:
        with _L:
            _C["err"] = "%s: %s" % (type(e).__name__, str(e)[:160])
    finally:
        with _L:
            _C["busy"] = False


def payload(block=False):
    """the latest build at once; a background refresh when it is older than TTL_S. block=True builds in this thread
    when nothing is cached (tests / command line)."""
    now = time.time()
    with _L:
        stale = _C["data"] is None or now - _C["t"] > TTL_S
        start = stale and not _C["busy"]
        if start:
            _C["busy"] = True
    if start:
        if block and _C["data"] is None:
            _refresh()
        else:
            threading.Thread(target=_refresh, name="opsdash-refresh", daemon=True).start()
    with _L:
        if _C["data"] is None:
            return {"warming": True, "busy": _C["busy"], "err": _C["err"], "retry_s": 4}
        out = dict(_C["data"])
        out["age_s"] = round(now - _C["t"], 1)
        out["refreshing"] = _C["busy"]
        return out


if __name__ == "__main__":
    t = time.time()
    p = payload(block=True)
    print("secs", round(time.time() - t, 2), "errors", p.get("errors"))
    print(json.dumps(p, ensure_ascii=False, default=str)[:3000])
