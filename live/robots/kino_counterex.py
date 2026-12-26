"""kino_counterex.py - 2026-12-26 (owner-confirmed global acquisition spec, phase 3 pt 3, section 7: "Keep counterexamples
and auditable model verdicts, including multilingual false-negative samples, so neglected legitimate demand categories
can be recovered without relaxing buyer/contact qualification").

  add(recs)      every demand round: a fair sample of the posts his models said NO to goes into the book with the verdict
                 (stage 'scan_no' = the cheap first reading saw no request; 'qual_no' = the full judgement saw no paying
                 customer). Sampled per day x language x stage (reservoir, so late hours get their chance), every language
                 kept apart so a language the first reading handles badly is visible.
  audit_round()  once a day, at most AUDIT_N 'scan_no' posts - other languages than English first - are read again by the
                 full judgement (the same qualifier the hunt uses). A post it calls a real request to hire is a FALSE
                 NEGATIVE of the first reading: counted per language, and its category goes to the 'recovered' list that
                 the search plan reads ("demand your first reading missed"). Nothing else changes: the audited post is
                 never contacted, never a lead, never qualified - the rules for buyers and doors stay exactly as they are.
  summary()      report: book size by stage and language, audits, false negatives and rate per language, recovered
                 categories. Counts only - no text, no links, no names.

Store robots/kino_counterex.json (public post text kept locally for the audit, KEEP_S, never published). Tests pass a path."""
import hashlib
import os
import random
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_counterex.json")
LOG = os.path.join(HERE, "kino_demand.log")
PER_DAY = 6                    # kept per day x language x stage
KEEP_S = 30 * 86400
BOOK_MAX = 900
AUDIT_EVERY_S = 24 * 3600
AUDIT_N = 6                    # posts the full judgement re-reads a day (one model call)
AUDIT_AGE_S = 4 * 86400        # only recent ones (the audit is about the reading, not about contacting)
RECOVERED_MAX = 40


def _st():
    return __import__("kino_state")


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s COUNTEREX %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), line))
    except Exception:
        pass


def _fix(d):
    for k, v in (("book", []), ("seen", {}), ("audits", []), ("recovered", {}), ("last_audit", 0)):
        d.setdefault(k, v)
    return d


def load(path=None):
    return _fix(_st().read(path or STORE, default=dict) or {})


def stage_of(rec):
    """'scan_no' / 'qual_no' / None (a yes, an unsure one, or not judged)"""
    if rec.get("scan") is None and not rec.get("klass"):
        return None
    if rec.get("klass") in ("noncommercial", "rejected"):
        return "qual_no"
    if not rec.get("klass") and (rec.get("seller") or rec.get("scan") not in ("help", "pay")):
        return "scan_no"
    return None


def _lang(x):
    return (str(x or "").strip().lower()[:2] or "?")


def add(recs, now=None, path=None, rnd=None):
    """the round's 'no' verdicts -> a fair per-day x language x stage sample in the book -> number kept"""
    now = now or time.time()
    rnd = rnd or random
    rows = []
    for u, r in (recs or {}).items():
        st = stage_of(r)
        if st and str(r.get("text") or "").strip():
            rows.append((st, r))
    if not rows:
        return 0
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    kept = [0]

    def f(d):
        _fix(d)
        ids = {e["id"]: k for k, e in enumerate(d["book"])}
        for st, r in rows:
            i = hashlib.sha1(str(r.get("url")).encode("utf-8")).hexdigest()[:16]
            if i in ids:
                continue
            b = "%s|%s|%s" % (day, _lang(r.get("lang")), st)
            n = int(d["seen"].get(b, 0)) + 1
            d["seen"][b] = n
            e = {"id": i, "url": str(r.get("url") or "")[:300], "where": r.get("where") or "", "lang": _lang(r.get("lang")),
                 "market": r.get("market") or "?", "category": r.get("category") or "?", "stage": st, "day": day,
                 "scan": r.get("scan"), "seller": bool(r.get("seller")), "klass": r.get("klass") or "",
                 "verdict_why": str(r.get("klass_why") or r.get("why") or "")[:200], "intent": r.get("intent") or "",
                 "text": str(r.get("text") or "")[:600], "posted": r.get("posted"), "found": now, "fresh": r.get("fresh")}
            same = [k for k, x in enumerate(d["book"]) if x.get("day") == day and x.get("lang") == e["lang"]
                    and x.get("stage") == st and not x.get("audit")]
            if len(same) < PER_DAY:
                d["book"].append(e)
                kept[0] += 1
            elif rnd.random() < PER_DAY / float(n):           # reservoir: every post of the day has the same chance
                d["book"][rnd.choice(same)] = e
                kept[0] += 1
            ids = {x["id"]: k for k, x in enumerate(d["book"])}
        d["book"] = [x for x in d["book"] if now - float(x.get("found") or now) < KEEP_S][-BOOK_MAX:]
        d["seen"] = {k: v for k, v in d["seen"].items() if k[:10] >= time.strftime("%Y-%m-%d", time.gmtime(now - 3 * 86400))}
    _st().update(path or STORE, f, default=dict)
    return kept[0]


def _pick(book, now, n=AUDIT_N):
    c = [e for e in book if e.get("stage") == "scan_no" and not e.get("audit") and now - float(e.get("found") or 0) < AUDIT_AGE_S]
    other = [e for e in c if e.get("lang") not in ("en", "?")]
    en = [e for e in c if e.get("lang") in ("en", "?")]
    # other languages first, then English - one of each language before a second one of any
    out, by = [], {}
    for e in sorted(other, key=lambda e: -float(e.get("found") or 0)):
        by.setdefault(e["lang"], []).append(e)
    while len(out) < n and any(by.values()):
        for lg in sorted(by):
            if by[lg] and len(out) < n:
                out.append(by[lg].pop(0))
    out += sorted(en, key=lambda e: -float(e.get("found") or 0))[:max(0, n - len(out))]
    return out[:n]


def is_false_negative(v):
    """the full judgement says: they really ask someone to do paid work (intent hire and asks) - and they do not sell"""
    v = v or {}
    return str(v.get("intent") or "") == "hire" and v.get("asks") is True and str(v.get("buyer") or "") != "seller"


def audit_round(now=None, path=None, brain=None, qualify=None, force=False):
    """once a day: the full judgement re-reads a few first-reading 'no's -> summary dict (or None when not due)"""
    now = now or time.time()
    if path is not None and qualify is None:
        return None                                 # a test store never calls the real model
    d = load(path)
    if not force and now - float(d.get("last_audit") or 0) < AUDIT_EVERY_S:
        return None
    pick = _pick(d["book"], now)
    if not pick:
        _st().update(path or STORE, lambda x: _fix(x).update(last_audit=now), default=dict)
        return {"audited": 0}
    if qualify is None:
        import kino_demand as KD
        qualify = lambda posts: KD.qualify(posts, brain)
    posts = [{"where": e.get("where") or "?", "age": "audit", "replies": None, "text": e.get("text") or "", "lang": e.get("lang")}
             for e in pick]
    try:
        qv = qualify(posts)
    except Exception as e:
        _log("audit failed: %s" % str(e)[:150])
        qv = None
    if qv is None:
        _log("audit got no answer - tried again in a day")
        _st().update(path or STORE, lambda x: _fix(x).update(last_audit=now - AUDIT_EVERY_S / 2), default=dict)
        return {"audited": 0, "note": "no answer"}
    res = {}
    for k, e in enumerate(pick):
        v = qv.get(k + 1)
        if isinstance(v, dict):
            res[e["id"]] = {"t": now, "intent": str(v.get("intent") or "")[:20], "asks": v.get("asks"),
                            "can_pay": str(v.get("can_pay") or "")[:10], "buyer": str(v.get("buyer") or "")[:10],
                            "category": str(v.get("category") or "")[:60], "why": str(v.get("why") or "")[:200],
                            "false_negative": is_false_negative(v)}
    fn = [0]

    def f(x):
        _fix(x)
        for e in x["book"]:
            a = res.get(e.get("id"))
            if a:
                e["audit"] = a
                if a["false_negative"]:
                    fn[0] += 1
                    try:
                        import kino_hunt_mix as HM
                        c = HM.norm(a["category"] or e.get("category"))
                    except Exception:
                        c = str(a["category"] or e.get("category") or "?").strip().lower()[:60]
                    if c and c != "?":
                        r = x["recovered"].setdefault(c, {"n": 0, "langs": {}, "first": now})
                        r["n"] += 1
                        r["langs"][e["lang"]] = int(r["langs"].get(e["lang"], 0)) + 1
                        r["last"] = now
        if len(x["recovered"]) > RECOVERED_MAX:
            x["recovered"] = dict(sorted(x["recovered"].items(), key=lambda kv: -float(kv[1].get("last") or 0))[:RECOVERED_MAX])
        x["audits"] = (x["audits"] + [{"t": now, "n": len(res), "false_negative": fn[0],
                                       "langs": sorted(set(e["lang"] for e in pick))}])[-120:]
        x["last_audit"] = now
    _st().update(path or STORE, f, default=dict)
    _log("audit: %d first-reading 'no's re-read by the full judgement, %d were real requests to hire (%s)"
         % (len(res), fn[0], ",".join(sorted(set(e["lang"] for e in pick)))))
    return {"audited": len(res), "false_negative": fn[0]}


def plan_line(path=None, now=None, n=8):
    """for the search plan: categories real people asked for that his first reading had missed (evidence, not a gate)"""
    now = now or time.time()
    R = load(path).get("recovered") or {}
    rows = sorted(((c, v) for c, v in R.items() if now - float(v.get("last") or 0) < 21 * 86400),
                  key=lambda kv: -kv[1].get("n", 0))[:n]
    if not rows:
        return ""
    return "\nDemand your first reading MISSED (found again by a daily audit - search for these too, in these languages): " + \
        "; ".join("%s (%s)" % (c, ",".join(sorted(v.get("langs") or {}))) for c, v in rows)


def summary(path=None, now=None, days=7):
    now = now or time.time()
    d = load(path)
    by_stage, by_lang = {}, {}
    for e in d["book"]:
        by_stage[e["stage"]] = by_stage.get(e["stage"], 0) + 1
        by_lang[e["lang"]] = by_lang.get(e["lang"], 0) + 1
    aud = [e for e in d["book"] if e.get("audit") and now - float(e["audit"].get("t") or 0) < days * 86400]
    per = {}
    for e in aud:
        p = per.setdefault(e["lang"], [0, 0])
        p[0] += 1
        p[1] += 1 if e["audit"].get("false_negative") else 0
    return {"book": len(d["book"]), "by_stage": by_stage, "by_language": dict(sorted(by_lang.items(), key=lambda kv: -kv[1])[:20]),
            "audited": len(aud), "false_negatives": sum(p[1] for p in per.values()),
            "per_language": {lg: {"audited": a, "false_negative": b, "rate": round(b / float(a), 2) if a else None}
                             for lg, (a, b) in sorted(per.items())},
            "recovered_categories": {c: {"n": v.get("n"), "langs": sorted(v.get("langs") or {})}
                                     for c, v in sorted((d.get("recovered") or {}).items(), key=lambda kv: -kv[1].get("n", 0))[:15]},
            "last_audit": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(float(d.get("last_audit") or 0))) if d.get("last_audit") else None,
            "rule": "an audited post is never contacted or qualified; buyer and door rules unchanged"}
