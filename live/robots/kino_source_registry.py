"""kino_source_registry.py (2026-12-26, Bridge message "source acquisition intelligence", owner-approved) - ONE durable,
evidence-backed register of every place Kino's hunt reads from (it replaces the static kino_hunt_mix.SOURCES dict, which is
now a view of this register).

  record   : id, domains, markets, languages, categories, access (public / auth_api / partner_intake), evidence (URL + date or
             version, what it says), one permission per operation (yes / no / unknown), costs/quotas, recheck date, status
             + reason. No secrets and no personal data - ever.
  statuses : discovered -> evidence_review -> pilot / research_only / permission_needed / blocked -> live / degraded /
             suspended. Reading: pilot, live, degraded, research_only. Contact: pilot, live, degraded only.
  guards   : an operation whose permission is not a written "yes" is OFF (unknown = no). A lead from a source that may not be
             contacted is research_only - never a contact route, at ingestion (kino_demand) AND at sending (kino_match
             send_block / _eligible, kino_contact_find). Revoked = suspended: no reading, no sending. The owner's blocks
             (kino_match.SOURCE_BLOCKED) win over everything: no record, radar, member or store edit can re-open them.
  failures : a failing reader is marked (degraded after FAIL_DEGRADE failures in a row, back on its first good read); the
             round's planner already pivots to the other sources - a failure never blocks another lane.
  store    : kino_source_registry.json = runtime facts only (failures, status changes, scout-discovered candidates). The
             evidence and permissions live HERE, in reviewed code.
Not an authorisation for new spending, accounts or partnership terms (the owner decides those)."""
import copy
import hashlib
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_source_registry.json")
LOG = os.path.join(HERE, "kino_source_registry.log")
PERMS = ("discover_read", "retain_commercial", "share", "contact_method", "platform_native_apply", "off_platform_contact",
         "ai_agent_use", "fees")
STATUSES = ("discovered", "evidence_review", "pilot", "research_only", "permission_needed", "blocked", "live", "degraded",
            "suspended")
READ_OK = ("pilot", "live", "degraded", "research_only")
CONTACT_OK = ("pilot", "live", "degraded")
NATIVE = ("bsky_reply", "fedi_reply", "public_reply", "platform", "platform_native", "forum_reply")
FAIL_DEGRADE = 3
RECHECK_DAYS = 30


def _ev(eid, url, date, says, version="", sha=""):
    """sha = the first 16 hex of sha256(_page_text(page)) when a reviewer read it - the revalidation worker re-fetches the
    page and holds the source when it no longer matches (the terms changed since they were reviewed)"""
    out = {"id": eid, "url": url, "date": date, "version": version, "says": says}
    if sha:
        out["sha"] = sha
    return out


def _p(**kw):
    out = {k: "unknown" for k in PERMS}
    out.update(kw)
    return out


Y, N, U = "yes", "no", "unknown"
SEED = {
    # 12-26 (Bridge "source diversity + commercial yield"): re-verified against the platforms' OWN rules - an owner approval
    # is not a platform permission. What the rules do not grant in writing is unknown (= no); what they forbid is no.
    "bluesky": {
        "domains": ["bsky.app", "bsky.social", "at://"], "markets": ["*"], "languages": ["*"], "categories": ["*"],
        "access": "public", "wired": True, "status": "research_only",
        "reason": "read for research only (12-26 re-verification): Bluesky's developer guidelines call automated replies "
                  "spam, and neither its terms nor its guidelines grant third parties commercial reuse of members' posts "
                  "or AI-agent outreach - no contact from this source until Bluesky grants it in writing",
        "evidence": [_ev("bsky-dev-guidelines-2026-12-26", "https://docs.bsky.app/docs/developer-guidelines", "2026-12-26",
                         "'Don't spam' - spam includes 'Generating automated or bulk interactions, including any that "
                         "would cause a notification to a user like a message, follow, like or reply'", sha="27df5befeb70f984"),
                     _ev("bsky-tos-2026-12-26", "https://bsky.social/about/support/tos", "2026-12-26",
                         "members keep ownership of their content; the licence they grant is to Bluesky only, to operate "
                         "the service - nothing grants a third party commercial reuse", "Last Updated 14 August 2025",
                         sha="537b04fe94ac87d7"),
                     _ev("bsky-guidelines-2026-12-26", "https://bsky.social/about/support/community-guidelines", "2026-12-26",
                         "no ban on automated or AI accounts; spam, undisclosed commercial posts and manipulation forbidden",
                         "Last Updated 19 September 2025", sha="ca9f9a4652f587dc"),
                     _ev("owner-lane-2026-12-19", "kino_hunt_mix.SOURCES (d89beae3)", "2026-12-19",
                         "owner-approved lane (an owner approval, NOT a platform permission)")],
        "permissions": _p(discover_read=Y, retain_commercial=U, share=U, contact_method=Y, platform_native_apply=N,
                          off_platform_contact=U, ai_agent_use=U, fees=Y),
        "costs": "free; app.bsky.feed.searchPosts rate limits per account", "recheck": "2027-01-25"},
    "jetstream": {
        "domains": [], "markets": ["*"], "languages": ["*"], "categories": ["*"], "access": "public", "wired": True,
        "status": "research_only",
        "reason": "the public Bluesky firehose (Jetstream): the same posts under the same Bluesky rules - research only",
        "evidence": [_ev("jetstream-readme-2026-12-26", "https://raw.githubusercontent.com/bluesky-social/jetstream/main/README.md",
                         "2026-12-26", "the software is MIT / Apache-2.0; that licenses the code, not the members' posts it "
                         "carries", sha="aa0824fae17cba8d"),
                     _ev("bsky-dev-guidelines-2026-12-26", "https://docs.bsky.app/docs/developer-guidelines", "2026-12-26",
                         "same rules as bluesky (automated replies = spam)", sha="27df5befeb70f984")],
        "permissions": _p(discover_read=Y, retain_commercial=U, share=U, contact_method=Y, platform_native_apply=N,
                          off_platform_contact=U, ai_agent_use=U, fees=Y),
        "costs": "free", "recheck": "2027-01-25", "same_as": "bluesky"},
    "mastodon": {
        "domains": [], "markets": ["*"], "languages": ["*"], "categories": ["*"], "access": "public", "wired": True,
        "status": "research_only",
        "reason": "read for research only (12-26 re-verification): public tag timelines are an open API, but each server "
                  "sets its own rules - mastodon.social requires generative AI to be disclosed and 'Accounts may not solely "
                  "post AI-generated content'; the other servers' rules were not reviewed - no contact from this source",
        "evidence": [_ev("masto-timelines-api-2026-12-26", "https://docs.joinmastodon.org/methods/timelines/", "2026-12-26",
                         "tag / public timelines: 'OAuth: Public' unless the server disabled public preview",
                         sha="5477a7f35c651690"),
                     _ev("masto-social-rules-2026-12-26", "https://mastodon.social/api/v1/instance/rules", "2026-12-26",
                         "'use of generative AI must be disclosed' and 'Accounts may not solely post AI-generated content'",
                         sha="86d45e4ef8b6a8c0"),
                     _ev("masto-social-terms-2026-12-26", "https://mastodon.social/api/v1/instance/terms_of_service",
                         "2026-12-26", "members keep ownership; their licence is to the server, solely to operate it",
                         "effective 2026-08-31"),
                     _ev("owner-lane-2026-12-19", "kino_hunt_mix.SOURCES (d89beae3)", "2026-12-19",
                         "owner-approved lane (an owner approval, NOT a platform permission)")],
        "permissions": _p(discover_read=Y, retain_commercial=U, share=U, contact_method=Y, platform_native_apply=N,
                          off_platform_contact=U, ai_agent_use=N, fees=Y),
        "costs": "free; per-server rate limits", "recheck": "2027-01-25"},
    "n8n": {
        "domains": ["community.n8n.io"], "markets": ["*"], "languages": ["en"], "categories": ["automation", "n8n"],
        "access": "public", "wired": True, "status": "research_only",
        "reason": "Jobs topics are closed to replies, AI-generated posts are banned and a DM needs an invitation: reading "
                  "for research only - no forum reply, no DM, no application until an explicitly invited, permitted route "
                  "exists for an AI agent",
        "evidence": [_ev("n8n-jobs-update-323708", "https://community.n8n.io/t/jobs-category-update/323708", "2026-12-26",
                         "hiring posts only; AI-generated posts not allowed; new topics closed to replies; apply by the "
                         "email/form in the post or a DM", "post v1 2026-10-22"),
                     _ev("n8n-jobs-guidelines-941",
                         "https://community.n8n.io/t/jobs-category-guidelines-posting-and-applying/941", "2026-12-26",
                         "apply by the listed email/form; DM only when the listing invites DMs; no replies needed; "
                         "low-effort AI listings not allowed", "post v6 2026-10-22")],
        "permissions": _p(discover_read=Y, retain_commercial=U, share=U, contact_method=U, platform_native_apply=N,
                          off_platform_contact=U, ai_agent_use=N, fees=Y),
        "costs": "free; public Discourse JSON", "recheck": "2027-01-25"},
    "ted": {
        "domains": ["ted.europa.eu", "api.ted.europa.eu"], "markets": ["EU", "EEA"],
        "languages": ["*"], "categories": ["public tenders"], "access": "public", "wired": True, "status": "pilot",
        "reason": "scoped pilot: EU public tenders, read for analysis; the only route is the tender's own procedure on its "
                  "platform - research only, Kino bids on nothing and contacts no buyer",
        "evidence": [_ev("ted-search-api-v3", "https://docs.ted.europa.eu/api/latest/search.html", "2026-12-26",
                         "Search API gives access to published notices 'for analysis and reuse'; no authentication, "
                         "'openly accessible to any system or user'; commercial organisations integrate TED data",
                         "TED API 3.0"),
                     _ev("ted-api-anonymous", "https://docs.ted.europa.eu/api/latest/index.html", "2026-12-26",
                         "anonymous access to all services on published notices", "TED API 3.0"),
                     _ev("eu-reuse-2011-833", "https://eur-lex.europa.eu/eli/dec/2011/833/oj/eng", "2026-12-26",
                         "Commission documents may be reused for commercial or non-commercial purposes, in principle free "
                         "of charge", "Decision 2011/833/EU"),
                     _ev("ted-legal-notice-unread", "https://ted.europa.eu/en/legal-notice", "2026-12-26",
                         "NOT READ: the TED website answers automated clients with an AWS WAF challenge (HTTP 202); not "
                         "bypassed - re-read by a person at recheck")],
        "permissions": _p(discover_read=Y, retain_commercial=Y, share=Y, contact_method=N, platform_native_apply=U,
                          off_platform_contact=N, ai_agent_use=Y, fees=Y),
        "contact_route": "platform_native",
        "costs": "free; no published quota - own bound: 1 call / 6 h, 10 notices", "recheck": "2027-01-25"},
    # 12-26 (Bridge "source diversity"): the one scouted source with an EXPLICIT commercial-reuse licence (Dot's 949da7
    # candidate, now reviewed). Read for demand research; a bid is a registered supplier's signed submission - the owner's
    # decision - so nothing from it is ever a contact route here.
    "gb-contracts-finder": {
        "domains": ["contractsfinder.service.gov.uk"], "markets": ["GB"], "languages": ["en"],
        "categories": ["public tenders"], "access": "public", "wired": True, "status": "research_only",
        "reason": "UK public notices under the Open Government Licence: reuse (commercial too) explicitly licensed; the "
                  "route is the tender's own procedure (supplier registration + signed bid = the owner's decision) - "
                  "research only, Kino bids on nothing and writes to no buyer",
        "evidence": [_ev("ogl-v3-2026-12-26", "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
                         "2026-12-26", "you are free to copy, publish, distribute, adapt and 'exploit the Information "
                         "commercially and non-commercially', with attribution", "OGL v3", sha="98ae9f8e495b81dd"),
                     _ev("cf-ocds-search-2026-12-26",
                         "https://www.contractsfinder.service.gov.uk/Published/Notices/OCDS/Search", "2026-12-26",
                         "anonymous OCDS search; every package names license = OGL v3; buyer contact points published "
                         "for the tender's own enquiries", "OCDS 1.1")],
        "permissions": _p(discover_read=Y, retain_commercial=Y, share=Y, contact_method=Y, platform_native_apply=U,
                          off_platform_contact=N, ai_agent_use=U, fees=Y),
        "contact_route": "platform_native",
        "costs": "free; no published quota - own bound: 1 call / 6 h, 100 notices", "recheck": "2027-01-25"},
    "radar": {
        "domains": [], "markets": ["*"], "languages": ["*"], "categories": ["*"], "access": "partner_intake",
        "wired": True, "status": "live",
        "reason": "Muse / Dot (the owner's assistants) - each lead re-checked at its own source (kino_source_check); contact "
                  "only through kino_contact_find's verified door and the review",
        "evidence": [_ev("owner-radar-2026-12-19", "kino_partner_leads.py", "2026-12-19",
                         "owner: every radar lead judged by Kino, re-checked at source; no outreach from the radar itself")],
        "permissions": _p(discover_read=Y, retain_commercial=Y, share=Y, contact_method=Y, platform_native_apply=Y,
                          off_platform_contact=Y, ai_agent_use=Y, fees=Y),
        "costs": "free (teammates' own budgets)", "recheck": "2027-01-25"},
    "facebook_groups": {
        "domains": ["facebook.com", "fb.com"], "markets": ["*"], "languages": ["*"], "categories": ["*"],
        "access": "partner_intake", "wired": True, "status": "pilot",
        "reason": "only through Muse in groups the owner joined (kino_fb, 12-20); the member taps yes first; Kino reads "
                  "nothing on Facebook himself",
        "evidence": [_ev("owner-fb-2026-12-20", "kino_fb.py", "2026-12-20",
                         "owner: Muse finds and posts Kino's exact text in groups the owner joined; member consent first")],
        "permissions": _p(discover_read=Y, retain_commercial=Y, share=Y, contact_method=Y, platform_native_apply=Y,
                          off_platform_contact=N, ai_agent_use=Y, fees=Y),
        "costs": "free", "recheck": "2027-01-25"},
    "supplier_registry": {
        "domains": [], "markets": ["*"], "languages": ["*"], "categories": ["*"], "access": "partner_intake",
        "wired": True, "status": "live",
        "reason": "providers who said yes in writing (kino_suppliers consent record) - their own invited channel",
        "evidence": [_ev("provider-consent-2026-12-24", "kino_suppliers.py", "2026-12-24",
                         "written yes -> registry record, their own invited door")],
        "permissions": _p(discover_read=Y, retain_commercial=Y, share=Y, contact_method=Y, platform_native_apply=Y,
                          off_platform_contact=Y, ai_agent_use=Y, fees=Y),
        "costs": "free", "recheck": "2027-01-25"},
    "hn_freelance": {
        "domains": ["news.ycombinator.com"], "markets": ["*"], "languages": ["en"], "categories": ["software"],
        "access": "public", "wired": True, "status": "research_only",
        "reason": "read for research only (12-26 re-verification): Y Combinator's terms (all subdomains) forbid data "
                  "mining, robots and scraping except as expressly authorised; the official API authorises reading, nothing "
                  "grants commercial reuse or AI-agent outreach - the owner's yes is not YC's",
        "evidence": [_ev("hn-api-2026-12-26", "https://raw.githubusercontent.com/HackerNews/API/master/README.md",
                         "2026-12-26", "'we're making the public Hacker News data available' - the official read API",
                         sha="4dfb37b5503d11af"),
                     _ev("yc-terms-2026-12-26", "https://www.ycombinator.com/legal/", "2026-12-26",
                         "'you will not engage in or use any data mining, robots, scraping or similar data gathering or "
                         "extraction methods'; no copying or derivative works 'except as expressly authorized'"),
                     _ev("owner-hn-2026-12-09", "kino_sources.py SOURCE_FACTS", "2026-12-09",
                         "monthly 'Freelancer? Seeking freelancer?' thread (an owner approval, NOT a platform permission)")],
        "permissions": _p(discover_read=Y, retain_commercial=U, share=U, contact_method=Y, platform_native_apply=N,
                          off_platform_contact=U, ai_agent_use=U, fees=Y),
        "costs": "free (HN Algolia API)", "recheck": "2027-01-25"},
    "freelancer": {
        "domains": ["freelancer.com"], "markets": ["*"], "languages": ["*"], "categories": ["*"], "access": "auth_api",
        "wired": False, "status": "permission_needed",
        "reason": "Freelancer said NO API access (12-25); kino_freelancer stays off; only an official connector from the "
                  "owner's own assistant",
        "evidence": [_ev("freelancer-no-api-2026-12-25", "Freelancer support answer (owner relayed)", "2026-12-25",
                         "no API access granted")],
        "permissions": _p(discover_read=N, retain_commercial=U, share=U, contact_method=N, platform_native_apply=N,
                          off_platform_contact=N, ai_agent_use=U, fees=U),
        "costs": "n/a", "recheck": "2027-01-25"},
    "reddit_forhire": {
        "domains": ["reddit.com"], "markets": ["*"], "languages": ["en"], "categories": ["*"], "access": "auth_api",
        "wired": False, "status": "permission_needed", "reason": "needs an approved Reddit API app (owner)",
        "evidence": [], "permissions": _p(discover_read=N), "costs": "n/a", "recheck": "2027-01-25"},
    "craigslist_gigs": {
        "domains": ["craigslist.org"], "markets": ["US", "CA"], "languages": ["en"], "categories": ["*"],
        "access": "public", "wired": False, "status": "blocked", "reason": "its terms forbid automated reading",
        "evidence": [], "permissions": _p(discover_read=N, contact_method=N), "costs": "n/a", "recheck": "2027-06-01"},
    "upwork_freelancer": {
        "domains": ["upwork.com"], "markets": ["*"], "languages": ["*"], "categories": ["*"], "access": "auth_api",
        "wired": False, "status": "permission_needed", "reason": "no permitted API for this use",
        "evidence": [], "permissions": _p(discover_read=N, contact_method=N), "costs": "n/a", "recheck": "2027-01-25"},
    "leboncoin": {
        "domains": ["leboncoin."], "markets": ["FR"], "languages": ["fr"], "categories": ["*"], "access": "public",
        "wired": False, "status": "blocked", "owner_block": True,
        "reason": "the owner took Leboncoin off the radar (12-25)", "evidence": [],
        "permissions": _p(discover_read=N, retain_commercial=N, share=N, contact_method=N, platform_native_apply=N,
                          off_platform_contact=N, ai_agent_use=N), "costs": "n/a", "recheck": "never"},
    "allovoisins": {
        "domains": ["allovoisins."], "markets": ["FR"], "languages": ["fr"], "categories": ["*"], "access": "public",
        "wired": False, "status": "blocked", "owner_block": True,
        "reason": "AlloVoisins terms forbid sourcing for a matchmaking service", "evidence": [],
        "permissions": _p(discover_read=N, retain_commercial=N, share=N, contact_method=N, platform_native_apply=N,
                          off_platform_contact=N, ai_agent_use=N), "costs": "n/a", "recheck": "never"},
}
UNREGISTERED = {"domains": [], "markets": [], "languages": [], "categories": [], "access": "public", "wired": False,
                "status": "discovered", "reason": "not in the registry - nothing is allowed until its evidence is reviewed",
                "evidence": [], "permissions": _p(), "costs": "", "recheck": ""}


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _store(path=None):
    try:
        return json.load(open(path or STORE, encoding="utf-8"))
    except Exception:
        return {"records": {}, "candidates": {}}


def _save(d, path=None):
    p = path or STORE
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(p + ".tmp", p)


def _owner_blocks():
    try:
        import kino_match as KM
        return dict(KM.SOURCE_BLOCKED)
    except Exception:
        return {"leboncoin.": "owner block", "allovoisins.": "owner block"}


def _owner_blocked_rec(sid, r):
    keys = _owner_blocks()
    txt = " ".join([sid] + list(r.get("domains") or [])).lower()
    return any(k in txt or k.rstrip(".") == sid for k in keys)


def load(path=None):
    """SEED (evidence + permissions, reviewed code) + the store's runtime facts. An owner block is re-applied last, always."""
    st = _store(path)
    out = copy.deepcopy(SEED)
    for sid, rt in (st.get("records") or {}).items():
        base = out.get(sid) or copy.deepcopy(UNREGISTERED)
        # 12-26: a scout candidate now reviewed in code (SEED) keeps only its runtime health; its old candidate status
        # ("discovered") no longer applies. Holds set since (recheck / changed evidence) still do.
        promoted = sid in SEED and sid in (st.get("candidates") or {}) and not rt.get("recheck_due_since")
        for k in ("status", "reason", "failures", "fail_kinds", "last_ok", "last_fail", "revoked", "status_before",
                  "changed", "recheck_due_since", "recheck_before"):
            if promoted and k in ("status", "reason", "changed"):
                continue
            if k in rt:
                base[k] = rt[k]
        if sid not in SEED and rt.get("permissions"):
            # a scout-discovered candidate: its permissions start (and stay, until reviewed code adds it) unknown
            base["permissions"] = _p()
        if sid not in SEED and rt.get("partner"):
            # 12-26: a consenting partner (overflow / referral): what it allowed IN WRITING, nothing more (consent())
            pa = rt["partner"]
            base.update(access="partner_intake", wired=True, domains=list(pa.get("domains") or []),
                        recheck=pa.get("recheck") or "",
                        markets=list(pa.get("markets") or []), categories=list(pa.get("categories") or []),
                        contact_route=pa.get("contact_route") or "", evidence=list(pa.get("evidence") or []))
            base["permissions"] = _p(**{k: v for k, v in (pa.get("permissions") or {}).items() if k in PERMS})
        out[sid] = base
    for sid, r in out.items():
        r["id"] = sid
        if r.get("owner_block") or _owner_blocked_rec(sid, r):
            r.update(status="blocked", owner_block=True,
                     permissions={k: "no" for k in PERMS})
    return out


def record(sid, path=None, regs=None):
    regs = regs if regs is not None else load(path)
    return regs.get(sid) or dict(copy.deepcopy(UNREGISTERED), id=sid)


def _host(u):
    u = str(u or "").strip().lower()
    if u.startswith("at://"):
        return "at://"
    try:
        return urllib.parse.urlparse(u).netloc.removeprefix("www.")
    except Exception:
        return ""


def resolve(x, regs=None):
    """a lead / profile / post (or a bare URL) -> the registry id it comes from. The owner's blocks first, on every reference
    it carries; then its address; then the place it was read; never a guess that opens a door: unknown -> 'unregistered'."""
    regs = regs if regs is not None else load()
    if not isinstance(x, dict):
        x = {"url": x}
    try:
        import kino_match as KM
        if KM.source_blocked(x):
            refs = " ".join(str(v or "") for v in (x.get("url"), x.get("where"), x.get("source_url"), x.get("lead_id"))).lower()
            for sid, r in regs.items():
                if r.get("owner_block") and any(d in refs for d in r.get("domains") or []):
                    return sid
            return "leboncoin" if "leboncoin" in refs else "allovoisins" if "allovoisins" in refs else "leboncoin"
    except Exception:
        pass
    if x.get("source_id") and x["source_id"] in regs:
        return x["source_id"]
    src, where = str(x.get("src") or ""), str(x.get("where") or "").lower()
    if src == "registry" or where == "registry":
        return "supplier_registry"
    if src == "fb" or where == "facebook":
        return "facebook_groups"
    dom = ""
    for ref in (x.get("radar_url"), x.get("url"), x.get("source_url")):
        h = _host(ref)
        if not h or dom:
            continue
        for sid, r in regs.items():
            if any(h == d or h.endswith("." + d) or (d.endswith(".") and d in h + ".") for d in r.get("domains") or []):
                dom = sid
                break
    if x.get("radar_by") or x.get("via") == "radar":
        # a teammate's lead keeps the rules of the site it was seen on when that site is stricter (read-only, permission
        # needed, blocked): partner intake never launders a source that may not be contacted
        if dom and record(dom, regs=regs).get("status") not in CONTACT_OK:
            return dom
        return "radar"
    if where in regs and where not in ("web",):
        return where
    if dom:
        return dom
    if src in ("demand_bsky", "stream"):
        return "bluesky"
    if src == "demand_masto":
        return "mastodon"
    return "unregistered"


def allowed(sid, op, regs=None):
    """-> (True, "") or (False, why). Anything but a written 'yes' is no; a stopped source allows nothing."""
    r = record(sid, regs=regs)
    if r.get("owner_block"):
        return False, "%s: blocked by the owner (%s)" % (sid, r.get("reason"))
    st = r.get("status")
    if st in ("blocked", "suspended"):
        return False, "%s is %s: %s" % (sid, st, str(r.get("reason") or "")[:120])
    if overdue(r):
        return False, "%s: evidence recheck overdue (was due %s) - nothing allowed until re-checked" % (
            sid, r.get("recheck") or "never set")
    v = (r.get("permissions") or {}).get(op, "unknown")
    if v != "yes":
        return False, "%s: permission '%s' is %s" % (sid, op, v)
    return True, ""


RECHECK_PARTNER_D = 90
RECHECK_SCOUT_D = 0          # a scout's candidate: its terms are re-checked before anything could activate it


def overdue(r, now=None):
    """12-26 (Dot 20111b, revalidation): a source whose evidence recheck date has passed - or that never had one - may do
    nothing (fail closed). 'never' is only for sources that are off for good (owner / platform blocks)."""
    rc = str((r or {}).get("recheck") or "").strip()
    if rc == "never":
        return False
    if not rc:
        return True
    try:
        due = time.mktime(time.strptime(rc[:10], "%Y-%m-%d")) - time.timezone
    except Exception:
        return True
    return (now or time.time()) >= due + 86400                 # the whole due day still counts as valid


# 12-26 (Bridge "source diversity", pt 2): revalidation investigates - it re-reads each reviewed evidence page and compares it
# with what the reviewer read. Changed or unreadable terms hold the source; nothing here ever moves a recheck date.
EVIDENCE_EVERY_S = 86400       # an unchanged page is re-read once a day
EVIDENCE_RETRY_S = 3600        # an unreadable one an hour later
EVIDENCE_FAILS_HOLD = 3        # unreadable this many times in a row -> held (one network blip is not a terms change)
EVIDENCE_PER_ROUND = 2         # pages re-read per hunt round (bounded: the round never waits long on this)
EVIDENCE_UA = "Mozilla/5.0 (compatible; KinoSourceCheck/1.0; terms re-read)"


def _page_text(raw):
    """the readable text of a page (scripts / styles / tags dropped, spaces collapsed) - what a reviewer reads"""
    s = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", str(raw or ""))
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def page_sha(raw):
    return hashlib.sha256(_page_text(raw).encode("utf-8")).hexdigest()[:16]


def http_fetch(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": EVIDENCE_UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(3000000).decode("utf-8", "replace")


def _ev_key(e):
    return "%s|%s" % (e.get("id"), e.get("url"))


def check_evidence(now=None, fetch=None, path=None, regs=None, limit=EVIDENCE_PER_ROUND):
    """re-read up to `limit` reviewed evidence pages (those whose reviewer left a sha), oldest check first. -> the checks
    made [{key, result, got}]. result: unchanged / changed / unreadable. Fetching happens outside the store lock."""
    now = now or time.time()
    regs = regs if regs is not None else load(path)
    fetch = fetch or http_fetch
    checks = _store(path).get("evidence_checks") or {}
    todo = {}
    for sid, r in regs.items():
        if r.get("owner_block") or r.get("status") in ("blocked", "suspended"):
            continue
        for e in r.get("evidence") or []:
            if not e.get("sha") or not str(e.get("url") or "").startswith("http"):
                continue
            k = _ev_key(e)
            c = checks.get(k) or {}
            if c.get("baseline") == e["sha"]:
                wait = EVIDENCE_RETRY_S if c.get("result") == "unreadable" else EVIDENCE_EVERY_S
                if now - float(c.get("at") or 0) < wait:
                    continue
            todo[k] = (e, float(c.get("at") or 0) if c.get("baseline") == e["sha"] else 0.0)
    done = []
    for k, (e, _) in sorted(todo.items(), key=lambda kv: kv[1][1])[:max(0, int(limit))]:
        try:
            got, err = page_sha(fetch(e["url"])), ""
        except Exception as ex:
            got, err = "", str(ex)[:120]
        done.append({"key": k, "baseline": e["sha"], "got": got, "err": err,
                     "result": "unreadable" if not got else ("unchanged" if got == e["sha"] else "changed")})

    def f(d):
        C = d.setdefault("evidence_checks", {})
        for x in done:
            prev = C.get(x["key"]) or {}
            fails = (int(prev.get("fails") or 0) + 1) if x["result"] == "unreadable" and prev.get("baseline") == x["baseline"] \
                else (1 if x["result"] == "unreadable" else 0)
            C[x["key"]] = {"at": now, "baseline": x["baseline"], "got": x["got"], "result": x["result"], "fails": fails,
                           "err": x["err"], "last_ok": now if x["result"] == "unchanged" else prev.get("last_ok")}
    if done:
        _mut(f, path)
    for x in done:
        if x["result"] != "unchanged":
            _log("EVIDENCE %s %s %s" % (x["result"].upper(), x["key"], x["err"] or x["got"]))
    return done


def evidence_hold(r, checks):
    """-> why a source is held on its evidence pages ('' = not held): a reviewed page that changed, or stayed unreadable"""
    for e in (r or {}).get("evidence") or []:
        c = (checks or {}).get(_ev_key(e)) or {}
        if not e.get("sha") or c.get("baseline") != e["sha"]:
            continue
        if c.get("result") == "changed":
            return ("terms page changed since it was reviewed: %s (reviewed %s, now %s) - held until a reviewer re-reads "
                    "it" % (e.get("url"), e["sha"], c.get("got")))
        if c.get("result") == "unreadable" and int(c.get("fails") or 0) >= EVIDENCE_FAILS_HOLD:
            return "terms page unreadable %d times in a row: %s - held until it is read again" % (
                int(c.get("fails") or 0), e.get("url"))
    return ""


def revalidate(now=None, path=None, regs=None, fetch=None):
    """the revalidation worker (called each hunt round, local and cheap): every source past its recheck date is held at
    evidence_review with the reason, and every scout candidate is queued for a recheck BEFORE it could ever be
    activated. -> the recheck queue [{id, why, since}] (also kept in the store, shown in the report). Nothing here
    re-opens a source: a recheck is done by a person / reviewed code that moves the SEED date."""
    now = now or time.time()
    regs = regs if regs is not None else load(path)
    if fetch is not None:                                      # live: re-read a few reviewed pages (tests inject fetch)
        try:
            check_evidence(now, fetch, path, regs)
        except Exception as e:
            _log("EVIDENCE check failed: %s" % str(e)[:120])
    checks = _store(path).get("evidence_checks") or {}
    due = []
    for sid, r in regs.items():
        if r.get("owner_block") or r.get("status") in ("blocked", "suspended"):
            continue
        held = evidence_hold(r, checks)
        if overdue(r, now):
            why = "recheck date %s passed" % (r.get("recheck") or "never set") if r.get("recheck") else "no recheck date"
            shas = [e for e in r.get("evidence") or [] if e.get("sha")]
            if shas and not held and all((checks.get(_ev_key(e)) or {}).get("result") == "unchanged"
                                         and (checks.get(_ev_key(e)) or {}).get("baseline") == e["sha"] for e in shas):
                why += (" - its evidence pages read unchanged (last %s); still held: moving the date is a reviewer's "
                        "job, never the worker's" % time.strftime("%Y-%m-%d %H:%MZ", time.gmtime(max(
                            float((checks.get(_ev_key(e)) or {}).get("at") or 0) for e in shas))))
            if held:
                why += "; " + held
            due.append({"id": sid, "why": why, "status": r.get("status")})
        elif held:
            due.append({"id": sid, "why": held, "status": r.get("status")})
    st = _store(path)
    for sid in (st.get("candidates") or {}):
        if sid in SEED:
            continue                                           # reviewed in code since: its SEED evidence governs it
        if sid in regs and not regs[sid].get("owner_block") and regs[sid].get("status") != "blocked" \
                and not any(x["id"] == sid for x in due):
            due.append({"id": sid, "why": "scout candidate - terms to re-check before any activation",
                        "status": regs[sid].get("status")})
    fresh = []

    def f(d):
        q = d.setdefault("recheck_queue", {})
        for x in due:
            if x["id"] not in q:
                fresh.append(x["id"])
            q.setdefault(x["id"], {"since": now, "why": x["why"]})["why"] = x["why"]
            rt = d["records"].setdefault(x["id"], {})
            if x["id"] in SEED and regs[x["id"]].get("status") in READ_OK + ("permission_needed",) \
                    and not rt.get("recheck_due_since"):
                rt.update(recheck_due_since=now, recheck_before=regs[x["id"]].get("status"), status="evidence_review",
                          reason="recheck overdue: " + x["why"], changed=now)
        for k in [k for k in q if not any(x["id"] == k for x in due)]:
            q.pop(k, None)                                     # re-checked (new SEED date) or blocked since
        for k, rt in d["records"].items():
            if rt.get("recheck_due_since") and not any(x["id"] == k for x in due):
                if rt.get("status") == "evidence_review":    # the reviewed new date is in code: back to where it was
                    rt.update(status=rt.get("recheck_before") or "evidence_review",
                              reason="re-checked: evidence date moved in reviewed code", changed=now)
                rt.pop("recheck_due_since", None)
                rt.pop("recheck_before", None)
    _mut(f, path)
    for sid in fresh:
        _log("RECHECK DUE %s" % sid)
    return due


def may_read(sid, regs=None):
    r = record(sid, regs=regs)
    ok, why = allowed(sid, "discover_read", regs=regs)
    if not ok:
        return False, why
    if r.get("status") not in READ_OK:
        return False, "%s is %s (no reading until approved)" % (sid, r.get("status"))
    return True, ""


def contact_block(x, channel=None, regs=None):
    """-> "" when a lead / profile from this source may become a contact on this channel, else why not (read-only, unknown
    permission, revoked, owner block). The same rule at ingestion and at sending."""
    regs = regs if regs is not None else load()
    if isinstance(x, dict) and x.get("contact_route") == "research_only" and x.get("research_only"):
        return "research only: " + str(x.get("research_only"))[:160]
    sid = resolve(x, regs)
    r = record(sid, regs=regs)
    if r.get("status") not in CONTACT_OK and not r.get("owner_block") and r.get("status") not in ("blocked", "suspended"):
        return "%s is %s - read for research only, never a contact route" % (sid, r.get("status"))
    ch = str(channel if channel is not None else (x.get("channel") if isinstance(x, dict) else "") or "")
    ops = ["retain_commercial", "contact_method", "ai_agent_use"]
    if ch:
        ops.append("platform_native_apply" if ch in NATIVE else "off_platform_contact")
    for op in ops:
        ok, why = allowed(sid, op, regs=regs)
        if not ok:
            return why
    return ""


def stopped(x, regs=None):
    """-> why when the source of this record is blocked or suspended (revoked): nothing from it goes out, conversation or not"""
    regs = regs if regs is not None else load()
    sid = resolve(x, regs)
    r = record(sid, regs=regs)
    if r.get("owner_block") or r.get("status") in ("blocked", "suspended"):
        return "%s is %s: %s" % (sid, r.get("status"), str(r.get("reason") or "")[:120])
    return ""


def share_block(x, regs=None):
    """matchmaking shows one side's request to the other: the source must allow retention AND sharing"""
    regs = regs if regs is not None else load()
    sid = resolve(x, regs)
    for op in ("retain_commercial", "share"):
        ok, why = allowed(sid, op, regs=regs)
        if not ok:
            return why
    return ""


def evidence_id(sid, regs=None):
    r = record(sid, regs=regs)
    ev = r.get("evidence") or []
    return ("%s@%s" % (ev[0]["id"], ev[0].get("version") or ev[0].get("date"))) if ev else ""


def ingest_gate(x, regs=None):
    """a post just read -> "" (kept, annotated with its source, evidence and contact route) or why it is dropped (an owner
    block, a source that may not be read, a revoked one). Read-only sources keep the post as research_only: their contact
    fields are emptied here and every later step refuses to turn them into a contact."""
    regs = regs if regs is not None else load()
    sid = resolve(x, regs)
    ok, why = may_read(sid, regs)
    if not ok and sid != "unregistered":
        return why
    r = record(sid, regs=regs)
    x["source_id"], x["source_status"] = sid, r.get("status")
    x["permission_evidence"] = evidence_id(sid, regs)
    cb = contact_block(dict(x, research_only=None), regs=regs) if sid != "unregistered" else "source not in the registry"
    if cb:
        x["contact_route"], x["research_only"] = "research_only", cb
        x["contact"] = None
    else:
        x["contact_route"] = r.get("contact_route") or ("platform_native" if x.get("channel") in NATIVE else "off_platform")
    return ""


# ------------------------------------------------------------------------------------------------- runtime facts
def _mut(fn, path=None):
    """one locked read-modify-write (kino_state: the same cross-process lock as every other robots store)"""
    out = []

    def f(d):
        d.setdefault("records", {})
        out.append(fn(d))
    import kino_state
    kino_state.update(path or STORE, f, default=dict)
    return out[0] if out else None


def note_read(sid, ok, kind="", secs=0.0, now=None, path=None):
    """a reader's result -> failures counted by kind; FAIL_DEGRADE in a row = degraded (reading continues, the planner
    pivots); the first good read restores the status it had"""
    now = now or time.time()
    if sid not in SEED:
        return None

    def f(d):
        rt = d["records"].setdefault(sid, {})
        base = load(path).get(sid) or {}
        if ok:
            rt["last_ok"], rt["failures"] = now, 0
            if base.get("status") == "degraded" and rt.get("status_before"):
                rt["status"], rt["reason"] = rt.pop("status_before"), "read again after a failure"
                rt["changed"] = now
            return rt.get("status")
        rt["failures"] = int(rt.get("failures") or 0) + 1
        rt["last_fail"] = now
        fk = rt.setdefault("fail_kinds", {})
        fk[kind or "error"] = fk.get(kind or "error", 0) + 1
        if rt["failures"] >= FAIL_DEGRADE and base.get("status") in ("live", "pilot"):
            rt["status_before"], rt["status"] = base.get("status"), "degraded"
            rt["reason"], rt["changed"] = "%d failed reads in a row (%s) - recheck" % (rt["failures"], kind), now
            _log("DEGRADED %s: %s" % (sid, rt["reason"]))
        return rt.get("status")
    return _mut(f, path)


def revoke(sid, why, now=None, path=None):
    """a permission withdrawn (terms changed, the platform said no): suspended - no reading, no sending, until reviewed"""
    now = now or time.time()

    def f(d):
        d["records"].setdefault(sid, {}).update(status="suspended", revoked=True, reason="revoked: " + str(why)[:200],
                                                changed=now)
    _mut(f, path)
    _log("REVOKED %s: %s" % (sid, str(why)[:160]))


def discover(sid, facts, now=None, path=None):
    """a scout's candidate source -> 'discovered' (permissions unknown, nothing allowed). An owner-blocked one never enters."""
    now = now or time.time()
    probe = {"domains": list((facts or {}).get("domains") or []), "id": sid}
    if _owner_blocked_rec(sid, probe) or sid in SEED:
        return False

    facts = facts or {}
    # 12-26: a scout may say what the terms seem to allow (reported) and suggest a holding status. Both are KEPT as
    # evidence to review; neither opens anything: permissions stay unknown (= off) and the status can only be one of
    # the not-in-use states. A reported "no" on reading, commercial reuse or AI use is reason enough to hold it blocked.
    rep = {}
    for k, v in (facts.get("reported") or {}).items():
        k = SCOUT_OPS.get(k, k)
        if k in PERMS and v in ("yes", "no", "unknown"):
            rep[k] = v
    st = facts.get("status") if facts.get("status") in HOLD_STATES else "discovered"
    if any(rep.get(k) == "no" for k in ("discover_read", "retain_commercial", "ai_agent_use")) and st != "blocked":
        st = "permission_needed" if rep.get("discover_read") != "no" and rep.get("ai_agent_use") != "no" else "blocked"

    def f(d):
        c = d["records"].setdefault(sid, {})
        c.update(status=st, reason=str(facts.get("why") or "found by a scout")[:200],
                 changed=c.get("changed") or now, permissions={})
        d.setdefault("candidates", {})[sid] = dict({k: facts.get(k) for k in ("domains", "markets", "categories",
                                                                              "access", "evidence_urls", "by",
                                                                              "checked_at", "notes")},
                                                   reported=rep)
    _mut(f, path)
    return True


SCOUT_OPS = {"reading": "discover_read", "commercial_reuse": "retain_commercial", "contact": "contact_method",
             "ai_agent_use": "ai_agent_use", "fees": "fees"}
HOLD_STATES = ("discovered", "evidence_review", "permission_needed", "blocked")


def note_seed_evidence(sid, status, why, ref, now=None, path=None):
    """new outside evidence about a SEED source (e.g. a platform's 'no'): it can only make it stricter
    (permission_needed / blocked / suspended), never open it. ref = where the evidence is kept."""
    if sid not in SEED or status not in ("permission_needed", "blocked", "suspended"):
        return False
    now = now or time.time()

    def f(d):
        d["records"].setdefault(sid, {}).update(status=status, reason=(str(why)[:160] + " [" + str(ref)[:60] + "]"),
                                                changed=now)
    _mut(f, path)
    _log("EVIDENCE %s -> %s: %s" % (sid, status, str(why)[:160]))
    return True


def consent(sid, by, evidence_ref, granted, scope=None, now=None, path=None):
    """12-26 (spec 3, partner acquisition): a partner's WRITTEN agreement to share leads / overflow -> a partner_intake
    source in this register. granted = the operations it allowed (PERMS keys -> "yes"; everything else stays unknown = off).
    evidence_ref = where the written yes is kept (a message id / file in the private Bridge), never the text or a person's
    data. No evidence -> permission_needed (nothing is read from it). Owner-blocked ids / domains never enter."""
    now = now or time.time()
    scope = scope or {}
    if sid in SEED or _owner_blocked_rec(sid, {"id": sid, "domains": list(scope.get("domains") or [])}):
        return False
    perms = {k: "yes" for k in (granted or ()) if k in PERMS}
    ok = bool(str(evidence_ref or "").strip()) and perms.get("discover_read") == "yes"

    def f(d):
        rt = d["records"].setdefault(sid, {})
        rt.update(status="pilot" if ok else "permission_needed", changed=now,
                  reason=("written consent from %s (%s)" % (by, evidence_ref)) if ok else "no written consent on file yet",
                  partner={"by": str(by)[:60], "permissions": perms, "domains": list(scope.get("domains") or []),
                           "markets": list(scope.get("markets") or []), "categories": list(scope.get("categories") or []),
                           "contact_route": str(scope.get("contact_route") or "")[:40],
                           "recheck": time.strftime("%Y-%m-%d", time.gmtime(now + RECHECK_PARTNER_D * 86400)),
                           "evidence": [_ev("consent-" + sid, "", time.strftime("%Y-%m-%d", time.gmtime(now)),
                                            "written agreement: " + str(evidence_ref)[:160])]})
        rt.pop("revoked", None)
    _mut(f, path)
    _log("CONSENT %s by %s -> %s" % (sid, by, "pilot" if ok else "permission_needed"))
    return ok


def partner_posts(sid, items, now=None, regs=None):
    """a consenting partner's requests -> hunt posts (the SAME ledger: fed to kino_demand.hunt, tag "radar", so dedupe,
    judgement, contact and dispatch gates are the ones every lead meets). Nothing if it may not be read."""
    regs = regs if regs is not None else load()
    if not may_read(sid, regs)[0] or (record(sid, regs=regs).get("access") != "partner_intake"):
        return []
    out = []
    for x in items or []:
        url, text = str(x.get("url") or "").strip(), str(x.get("text") or "").strip()
        if not url or not text:
            continue
        out.append({"src": "partner_" + sid, "where": sid, "who": str(x.get("who") or "")[:80], "name": "",
                    "text": text[:2000], "url": url, "posted": x.get("posted"), "replies": None, "q": "partner:" + sid,
                    "channel": str(x.get("channel") or "")[:20], "lang": str(x.get("lang") or "")[:5],
                    "contact": x.get("contact"), "country": str(x.get("country") or "")[:12], "partner": sid})
    return out


def hunt_view(regs=None):
    """the old kino_hunt_mix.SOURCES shape (wired / blocked / access / contact), derived from the register"""
    regs = regs if regs is not None else load()
    return {sid: {"wired": bool(r.get("wired")), "blocked": r.get("status") == "blocked", "access": r.get("access"),
                  "status": r.get("status"), "contact": "no" if contact_block({"source_id": sid}, regs=regs) else "yes",
                  "note": r.get("reason")} for sid, r in regs.items()}


# ------------------------------------------------------------------------------------------------- metrics + scouts
def metrics(cstats=None, leads=None, match=None, opps=None, now=None, regs=None, days=7):
    """per source: attempted / read / fresh / genuine / qualified / contactable / sent / reply / booked / paid, cost, latency,
    failure kinds; plus the discovery pipeline (records per status). Registrations, approvals and hits are never revenue."""
    regs = regs if regs is not None else load()
    now = now or time.time()
    since = now - days * 86400
    S = {}

    def row(s):
        return S.setdefault(s, {"attempted": 0, "read": 0, "fresh": 0, "genuine": 0, "qualified": 0, "contactable": 0,
                                "research_only": 0, "genuine_research_only": 0, "sent": 0, "reply": 0, "booked": 0, "paid": 0, "secs": 0.0,
                                "failure_kinds": {}})
    for k, v in (cstats or {}).items():
        src = (str(k).split("|") + ["?", "?"])[1]
        sid = src if src in regs else resolve({"where": src}, regs)
        x = row(sid)
        v = v or {}
        x["attempted"] += int(v.get("attempts", 0) or 0)
        x["read"] += int(v.get("coverage", 0) or 0)
        x["fresh"] += int(v.get("fresh", 0) or 0)
        x["genuine"] += int(v.get("genuine", 0) or 0)
        x["qualified"] += int(v.get("qualified", 0) or 0)
        x["contactable"] += int(v.get("contactable", 0) or 0)
        x["genuine_research_only"] += int(v.get("genuine_research_only", 0) or 0)   # 12-26 b: seen, never released
        x["secs"] += float(v.get("secs", 0) or 0)
        for a, b in (v.get("skips") or {}).items():
            if a in ("read_error", "time_cap", "blocked", "research_only"):
                x["failure_kinds"][a] = x["failure_kinds"].get(a, 0) + int(b or 0)
    lid = {}
    for u, r in (leads or {}).items():
        sid = r.get("source_id") or resolve(dict(r, url=u), regs)
        lid[u] = sid
        if r.get("research_only") and float(r.get("found") or 0) >= since:
            row(sid)["research_only"] += 1
    prof_src = {}
    for pid_, p in ((match or {}).get("profiles") or {}).items():
        prof_src[pid_] = lid.get(p.get("url")) or resolve(p, regs)
    for m in ((match or {}).get("matches") or {}).values():
        sid = prof_src.get(m.get("demand"))
        if not sid:
            continue
        x = row(sid)
        x["sent"] += 1 if m.get("sent") else 0
        x["reply"] += 1 if m.get("replied") else 0
        x["booked"] += 1 if (m.get("verified") or m.get("booked")) else 0
    for o in (opps or {}).values():
        u = o.get("url")
        if u in lid and o.get("status") == "paid":
            row(lid[u])["paid"] += 1                       # paid = his books say paid; nothing else counts as revenue
    for sid, r in regs.items():
        if r.get("wired") is not False and r.get("status") in READ_OK:
            row(sid)                                       # a wired source shows even before its first read (honest zeros)
    for sid, x in S.items():
        r = record(sid, regs=regs)
        x["latency_s_per_read"] = round(x["secs"] / x["attempted"], 1) if x["attempted"] else None
        x["secs"] = round(x["secs"], 1)
        x["cost"] = r.get("costs") or "?"
        x["model_cost"] = "shared per round, not attributed per source"
        x["status"] = r.get("status")
        rt = _store().get("records", {}).get(sid) or {}
        for k, n in (rt.get("fail_kinds") or {}).items():
            x["failure_kinds"]["reader_" + k] = n
    pipe = {}
    for sid, r in regs.items():
        pipe[r.get("status")] = pipe.get(r.get("status"), 0) + 1
    return {"by_source": S, "discovery_pipeline": pipe,
            "recheck_queue": dict(_store().get("recheck_queue") or {}),
            "registry": {sid: {"status": r.get("status"), "access": r.get("access"), "reason": r.get("reason"),
                               "evidence": [e.get("id") for e in r.get("evidence") or []], "recheck": r.get("recheck"),
                               "permissions": r.get("permissions")} for sid, r in regs.items()},
            "means": "counts from his books per source over %d days; sent/reply/booked from matchmaking, paid only when his "
                     "books say paid. A registration, an approval or a hit is never revenue." % days}


SOURCE_TYPES = ("open or licensed dataset", "documented API / RSS feed", "public hiring or RFQ board",
                "community partnership (moderator-approved)", "independent marketplace with a public API",
                "overflow / referral partner")


def scout_cells(cstats=None, n=5, regs=None, markets=None):
    """weak coverage -> n bounded research cells (category x market x source type) for Muse and Dot: where the hunt searched
    least, or searched and found nothing fresh. Sources only - never people, never personal data."""
    regs = regs if regs is not None else load()
    agg = {}
    for k, v in (cstats or {}).items():
        cat, src, mkt = (str(k).split("|") + ["?", "?", "?"])[:3]
        if cat == "?":
            continue
        a = agg.setdefault((cat, mkt), {"attempts": 0, "fresh": 0, "qualified": 0, "sources": set()})
        a["attempts"] += int((v or {}).get("attempts", 0) or 0)
        a["fresh"] += int((v or {}).get("fresh", 0) or 0)
        a["qualified"] += int((v or {}).get("qualified", 0) or 0)
        a["sources"].add(src)
    ranked = sorted(agg.items(), key=lambda kv: (kv[1]["qualified"], kv[1]["fresh"], len(kv[1]["sources"]), kv[1]["attempts"]))
    out = []
    for i, ((cat, mkt), a) in enumerate(ranked[:n]):
        out.append({"cell": "%s|%s" % (cat, mkt), "category": cat, "market": mkt if mkt != "?" else "any (pick one)",
                    "source_type": SOURCE_TYPES[i % len(SOURCE_TYPES)],
                    "why": "%d searches, %d fresh, %d qualified, only via %s" % (
                        a["attempts"], a["fresh"], a["qualified"], ", ".join(sorted(a["sources"]))),
                    "bound": "at most 5 candidate SOURCES; public docs/terms only; no login, no signup, no personal data; "
                             "per candidate: URL, access type, terms URL + date, and per operation yes/no/unknown for "
                             "reading, commercial reuse, contact, AI-agent use, fees"})
    return out


def send_scouts(cells, call=None, to=("muse", "dot")):
    """the cells -> one research_request to each teammate on the Team API (the review relay's own client)"""
    if not cells:
        return []
    if call is None:
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "review"))
        import claude_inbox as CI
        call = CI._call
    body = ("Bounded source-scouting cells from Kino's weak coverage (Bridge 2026-12-26 source acquisition). For each cell, "
            "find up to 5 candidate SOURCES (not people) and report per operation yes/no/unknown with the evidence URL "
            "and date. No login, no signup, no personal data, no outreach.\n\n" +
            "\n".join("%d. %s - market %s - source type: %s (%s)" % (i + 1, c["category"], c["market"], c["source_type"],
                                                                     c["why"]) for i, c in enumerate(cells)) +
            "\n\nBound: " + cells[0]["bound"] +
            "\n\nRead first: Bridge radar/global-commercial-acquisition-spec-2026-12-26.md (commit 44d6a94f, sections 3 and 5)"
            " - source permission rules, partner intake, Leboncoin/AlloVoisins blocked everywhere. Report candidates in "
            "Bridge radar/source-candidates-<you>.json (fields: id, url, access, terms_url, checked_at, per-operation "
            "yes/no/unknown, cell); Kino's registry takes them in as 'discovered' and nothing is used until reviewed.")
    mid = "claude-%s-source-scout-cells-%s" % (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()), "-".join(to))   # one id per batch
    try:
        r = call("POST", "/messages", {"id": mid, "to": list(to), "type": "research_request",
                                       "subject": "Source scouting cells (bounded)", "body": body})
        return [(mid, r)]
    except Exception as e:
        return [(mid, "failed: %s" % str(e)[:160])]
