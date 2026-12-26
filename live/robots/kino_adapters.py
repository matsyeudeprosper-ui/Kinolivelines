"""12-26 c (Bridge "planner / registry integration gap"): the ADAPTER CATALOG - one place that says which sources Kino's
search plan may use right now, and how.

A source reaches the plan only along one path:
    verified candidate (kino_source_registry SEED, reviewed evidence)  ->  authorized adapter (here: implemented AND the
    registry lets it read)  ->  scheduler query selection (kino_demand plan / pick_round / yield cap)  ->  qualified
    reachability (kino_source_registry.contact_block at ingestion AND at sending).

Each adapter states: its kind (query = the plan writes searches for it; fixed = a bounded reader the scheduler runs on its
own clock; intake = people who come to Kino - radar finds, consenting partners - counted in the same allocation and
metrics but never searched), its query schema, the markets / categories it can serve, how fresh its items are, its
per-round quota and its cost. Its permitted operations are never written here: they are READ from the registry each time
(anything but a written 'yes' is no). An adapter whose source is unregistered, or whose reading is not permitted, is not
in the catalog - fail closed. A research-only source is in the catalog for reading only and is said to be so; its items
are emptied of any door at ingestion (kino_source_registry.ingest_gate), so they never feed outreach.
"""
import re
import time

import kino_source_registry as SR

_HOST = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")   # shape only (safety)
_KW = re.compile(r"^[^\"\\()<>{}\[\]~=*;]{2,60}$")       # a TED full-text keyword: no query-syntax characters (safety)


def _v_bsky(x, it):
    return it


def _v_masto(x, it):
    h = str(x.get("host") or "mastodon.social").lower().strip()
    if not re.fullmatch(r"\w+", it["q"]) or not _HOST.match(h):
        return None
    it["host"] = h
    return it


def _v_ted(x, it):
    q = " ".join(it["q"].split())
    if not _KW.match(q) or len(q.split()) > 6:
        return None
    it["q"] = q
    return it


ADAPTERS = {
    # --- query adapters: the plan writes their searches
    "bluesky": {"kind": "query", "needs": "bsky_token", "validate": _v_bsky,
                "schema": {"q": "a short phrase (2-6 words) its search finds", "lang": "language code"},
                "hint": "short phrases (2-6 words) its search finds, with the language code",
                "markets": "*", "categories": "*", "freshness": "posts from minutes to days old", "per_round": 48,
                "cost": "free read (app password session); the model's reading is the cost"},
    "mastodon": {"kind": "query", "validate": _v_masto,
                 "schema": {"q": "a hashtag people use there (no '#')", "host": "the public server where that language "
                            "is used most", "lang": "language code"},
                 "hint": "hashtags people use there to hire or ask for paid help (no '#'), and the public server where "
                         "that language is used most (e.g. mastodon.social or a big local server)",
                 "markets": "*", "categories": "*", "freshness": "posts from minutes to days old", "per_round": 48,
                 "cost": "free, anonymous public timeline"},
    "ted": {"kind": "query", "validate": _v_ted,
            "schema": {"q": "1-6 keywords found in a tender notice's text (any EU language)", "lang": "language code",
                       "market": "ISO country of the buyer"},
            "hint": "keywords (1-6 words, any EU language) that appear in public contract notices for the work you look "
                    "for - EU public bodies buying services",
            "markets": "EU/EEA public buyers", "categories": "services and supplies public bodies buy",
            "freshness": "contract notices published in the last 3 days, still open", "per_round": 4,
            "cost": "free, anonymous TED Search API v3; own bound 4 searches a round"},
    # --- fixed readers: bounded, run on their own clock by the scheduler
    "n8n": {"kind": "fixed", "every_s": 0, "markets": "*", "categories": "automation / n8n work",
            "freshness": "Jobs category topics", "per_round": 1, "cost": "free Discourse JSON"},
    "gb-contracts-finder": {"kind": "fixed", "every_s": 6 * 3600, "markets": "GB",
                            "categories": "digital / creative public notices up to GBP 100k",
                            "freshness": "notices published in the last 3 days, still open", "per_round": 1,
                            "cost": "free OCDS search; one call per 6 h"},
    # --- intake lanes: people who come to Kino; same allocation report + metrics, never searched
    "radar": {"kind": "intake", "markets": "*", "categories": "*", "freshness": "Kino's own finds", "per_round": 0,
              "cost": "none"},
    "supplier_registry": {"kind": "intake", "markets": "*", "categories": "*",
                          "freshness": "providers who agreed in writing", "per_round": 0, "cost": "none"},
    "facebook_groups": {"kind": "intake", "markets": "*", "categories": "*",
                        "freshness": "member posts in the pilot groups", "per_round": 0, "cost": "none"},
}


def _ops(sid, regs):
    """the operations the REGISTRY permits now (never this file): read, retain, share, contact (native / off platform)"""
    rd, why = SR.may_read(sid, regs)
    rec = SR.record(sid, regs=regs)
    contact = rec.get("status") in SR.CONTACT_OK and all(SR.allowed(sid, op, regs)[0] for op in
                                                          ("retain_commercial", "contact_method", "ai_agent_use"))
    return {"read": rd, "why_not_read": "" if rd else why,
            "retain": SR.allowed(sid, "retain_commercial", regs)[0], "share": SR.allowed(sid, "share", regs)[0],
            "contact_native": contact and SR.allowed(sid, "platform_native_apply", regs)[0],
            "contact_off_platform": contact and SR.allowed(sid, "off_platform_contact", regs)[0],
            "research_only": rec.get("status") == "research_only" or not contact,
            "status": rec.get("status") or "unregistered"}


def catalog(regs=None, have=None):
    """-> {adapter id: entry} for every IMPLEMENTED adapter whose source the registry knows; entry["eligible"] says whether
    the scheduler may use it now (reading permitted; a query adapter's needs met). Unknown -> not eligible."""
    regs = regs if regs is not None else SR.load()
    have = set(have or ())
    out = {}
    for aid, a in ADAPTERS.items():
        if aid not in regs:
            continue                                       # unregistered: not an adapter at all (fail closed)
        ops = _ops(aid, regs)
        need = a.get("needs")
        ok = ops["read"] if a["kind"] != "intake" else (ops["status"] in SR.READ_OK)
        why = ops["why_not_read"]
        if ok and need and need not in have:
            ok, why = False, "needs %s" % need
        out[aid] = dict({k: v for k, v in a.items() if k != "validate"}, id=aid, ops=ops, eligible=bool(ok), why=why)
    return out


def query_ids(cat):
    return [k for k, v in (cat or {}).items() if v["kind"] == "query" and v["eligible"]]


def plan_section(cat, yields=None):
    """the plan prompt's SOURCES block: only eligible query adapters, each with its schema, reach and real yield so far"""
    lines = []
    for aid in query_ids(cat):
        a, y = cat[aid], (yields or {}).get(aid) or {}
        lines.append("- \"%s\": %s. Fields: %s. Markets: %s. Freshness: %s. At most %d searches a round.%s%s" % (
            aid, a["hint"], ", ".join("%s = %s" % kv for kv in a["schema"].items()), a["markets"], a["freshness"],
            a["per_round"], (" Your results there: %d searches, %d fresh, %d genuine requests." % (
                y.get("attempts", 0), y.get("fresh", 0), y.get("genuine", 0))) if y else " Not tried yet.",
            " READ ONLY: what you find there teaches you what people ask; you never contact anyone from it."
            if a["ops"]["research_only"] else ""))
    return ("SOURCES YOU MAY SEARCH NOW (\"platform\" = one of these ids; nothing else is searched):\n" + "\n".join(lines)
            ) if lines else "SOURCES YOU MAY SEARCH NOW: none."


def validate(x, it, cat):
    """-> the plan item fitted to its adapter's schema, or None (unknown / ineligible adapter: dropped, fail closed)"""
    a = (cat or {}).get(it.get("platform"))
    if not a or a["kind"] != "query" or not a["eligible"]:
        return None
    return ADAPTERS[it["platform"]]["validate"](x, it)


def quota(items, cat):
    """keep each adapter within its per-round quota (rank order kept) -> (kept, over)"""
    n, kept, over = {}, [], []
    for it in items:
        a = (cat or {}).get(it.get("platform")) or {}
        lim = int(a.get("per_round") or 0)
        if lim and n.get(it["platform"], 0) >= lim and not it.get("for"):
            over.append(it)
            continue
        n[it["platform"]] = n.get(it["platform"], 0) + 1
        kept.append(it)
    return kept, over


def fixed_due(cat, last, now):
    """-> eligible fixed adapters whose clock has come round ({id: last read time} given by the scheduler)"""
    return [aid for aid, a in (cat or {}).items() if a["kind"] == "fixed" and a["eligible"]
            and now - float((last or {}).get(aid) or 0) >= float(a.get("every_s") or 0)]


def report(cat, yields=None, metrics=None):
    """one allocation picture for the report: every adapter (query / fixed / intake), whether eligible, what the
    registry permits, its yield; intake lanes take their counts from the registry metrics"""
    rows = {}
    for aid, a in (cat or {}).items():
        y = dict((yields or {}).get(aid) or {})
        m = ((metrics or {}).get("by_source") or {}).get(aid) or {}
        for k in ("qualified", "contactable", "genuine_research_only", "sent", "reply", "booked", "paid"):
            if k in m and k not in y:
                y[k] = m[k]
        rows[aid] = {"kind": a["kind"], "eligible": a["eligible"], "why": a["why"], "status": a["ops"]["status"],
                     "contact": a["ops"]["contact_native"] or a["ops"]["contact_off_platform"],
                     "research_only": a["ops"]["research_only"], "per_round": a.get("per_round"), "yield": y}
    return rows


def report_line(rows):
    return "ADAPTERS " + "; ".join("%s %s %s%s%s" % (
        aid, r["kind"], "on" if r["eligible"] else "off(%s)" % (r["why"] or r["status"])[:60],
        " contact" if r["contact"] else (" read-only" if r["research_only"] else ""),
        (" %d searches/%d fresh/%d genuine" % (r["yield"].get("attempts", 0), r["yield"].get("fresh", 0),
                                               r["yield"].get("genuine", 0))) if r["yield"].get("attempts") else "")
        for aid, r in sorted((rows or {}).items()))
