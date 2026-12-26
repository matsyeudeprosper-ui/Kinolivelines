"""kino_demand.py - 2026-12-18 (owner approval): the COMMERCIAL demand hunt, apart from friendship (kino_friends) and help.

A public request is warm for an hour or three, so every 15 minutes he reads ALL his search phrases (no rotation) on Bluesky,
the Mastodon hiring tags and the n8n community job board. Search phrases only FIND posts; what a post means (advice wanted /
help wanted / ready to pay, still open, something he can deliver, a buyer and not a seller) is decided by his model, never by
word lists. A qualified request becomes a lead in the ONE lead store (kino_income "opps", status lead_act) -> his agenda
'apply' row -> he writes the answer himself through the normal gates (skeet/toot + kino_friends.first, kino_mail). Nothing is
sent from here.

Contact: a public reply under the post (Bluesky / fediverse) or the email printed in a hiring post that asks for it. No DMs,
no Reddit, no paid API. Its reading has its own protected 1 USD/day (spend-guard lane "demand").
12-19 (owner: "The entire world is Kino's potential market"): no fixed list of languages or phrases. Every few hours his
model writes the search plan himself (plan_queries): phrases and hashtags in the languages and ways people really ask for paid
help, for the regions awake now and for the markets that worked, with some for every region. Each round runs the most
promising searches (market = platform + language; more attention where leads came from, never zero for the others) and he
reads the most promising fresh posts. Each lead keeps its language, country (only when reliably shown) and currency, so he
answers in their language and quotes in their currency. Runs 24/7 (no end).
Ledger (kino_demand.json): rounds (searches made, posts read, fresh, judged) + one record per post judged.
Off switch: DEMAND_OFF.flag next to this file.
"""
import json
import os
import re
import time
import urllib.parse
import urllib.request

import kino_hunt_mix as HM   # 12-26: several categories a round, in-round pivot, parallel reading, yield per cell
import kino_source_registry as SR   # 12-26: one evidence-backed source register (read / contact permissions per source)
import kino_adapters as AD          # 12-26 c: registry-driven adapter catalog - what the plan may search, and how

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_demand.json")
LOG = os.path.join(HERE, "kino_demand.log")
OFF = os.path.join(HERE, "DEMAND_OFF.flag")
UA = "KinoDemand/1.0 (+https://kinoverseai.com)"

EVERY_S = 900                  # every 15 min
TEST_H = 0                     # 12-19: continuous (the owner's 48 h test became the permanent hunt; 0 = no end)
SEARCH_MAX = 48                # searches a round (reading is free; the model's reading is what costs - READ_MAX)
PLAN_EVERY_S = 6 * 3600        # his model rewrites the search plan (time zones turn, markets learn)
PLAN_MAX = 120                 # searches kept in the plan
PROVIDER_SHARE = 0.4           # 12-25 (owner): a share of each round hunts buyers for the providers he already has - the rest
                               # stays for everything else (never all of it)
MASTO_HOSTS_MAX = 8            # fediverse servers read (any server his plan names, checked to be a public Mastodon API)
FEW_REPLIES = 2                 # 12-22: a still-open post with this many answers or fewer is not taken yet
OPEN_SEEN_S = 6 * 3600          # 12-22 (owner pt 3): "few comments do not prove it is still open" - an EXTENDED warm needs a
                                # still-open check (his, or a teammate's) at most this old
HOT_S, WARM_S = 3600, 3 * 3600 # under 1 h = hot, under 3 h = warm
DAY_S = 24 * 3600              # 12-19 (first rounds: 354 read, 2 under 3 h): a request under a day old with no answer yet is
                               # still open somewhere in the world - read last, after the hot and warm ones; older = cold
SKEW_S = 300                   # 2026-12-22: clocks may differ by a few minutes; more than that = a bad date
OPEN_JOB_S = 72 * 3600         # a hiring post on a job board that is still OPEN (topic not closed) may be up to 3 days old
# 2026-12-23 night (owner pt 4: "Freshness is a priority, not an arbitrary expiry date. An older demand that is demonstrably
# still open and commercially viable remains an opportunity"): a request seen STILL OPEN at its source (his own check or a
# teammate's dated one) within OPEN_ALIVE_S stays workable up to OPEN_LONG_S after it was posted - ranked after fresh ones
OPEN_ALIVE_S = 48 * 3600
OPEN_LONG_S = 30 * 86400
# the two reasons that mean "not HIS own work" (scope / a stated requirement he cannot meet himself) - both are work for
# a provider, never a rejection by themselves (owner pt 1, 3)
OUTSIDE_WHYS = ("nothing he sells fits", "a stated requirement he cannot meet himself")
READ_MAX = 24                  # posts read by the cheap model a round (newest first)
SEEN_KEEP_S = 4 * 86400
# discovery only (what to search for) - meaning is the model's job. 12-19: only the SEED until his own plan exists
BSKY_Q = ["looking for someone to build a website", "need a website for my business", "need someone to fix my website",
          "looking for a web developer", "need a landing page", "website broken help", "need help with my wordpress site",
          "need someone to automate", "looking for a freelancer", "can anyone recommend a freelancer", "will pay someone to",
          "need a logo and flyer", "need help with excel", "need a virtual assistant", "need leads for my business",
          "looking for a developer to fix", "hiring a freelancer", "je cherche un développeur", "besoin d'un site internet",
          "cherche un freelance", "busco desarrollador web", "necesito una página web", "preciso de um site", "suche webdesigner"]
MASTO = [("mastodon.social", "hiring"), ("mastodon.social", "fedihire"), ("mastodon.social", "getfedihired"),
         ("mastodon.social", "forhire"), ("mastodon.social", "freelance")]
N8N_JOBS = "https://community.n8n.io/c/jobs/13/l/latest.json"
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")   # structure (an address), not meaning
_TOK = {"t": 0.0, "tok": None}
# 12-26 (Bridge "source acquisition", scoped pilot): EU public tenders from the TED Search API (no authentication; the docs
# say "for analysis and reuse"). Research only: a tender is answered through its own procedure, never by a message.
TED_API = "https://api.ted.europa.eu/v3/notices/search"
TED_EVERY_S = 6 * 3600           # one call per 6 h ...
TED_LIMIT = 10                   # ... of at most 10 notices (own bound: TED publishes no quota)
TED_CPV = ("72413000", "72212000", "79340000", "79822500", "79530000", "72400000")   # web, software, marketing, design,
                                 # translation, internet services - what Kino's catalogue and providers deliver


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), line))
    except Exception:
        pass


def _st():
    return __import__("kino_state")


def _fix(d):
    for k, v in (("rounds", []), ("leads", {}), ("seen", {}), ("markets", {}), ("qstats", {}), ("plan", {})):
        d.setdefault(k, v)
    return d


def _j(path=None):
    return _fix(_st().read(path or STORE, default=dict) or {})


def _mut(fn, path=None):
    out = []

    def f(d):
        out.append(fn(_fix(d)))
    _st().update(path or STORE, f, default=dict)
    return out[0] if out else None


def _ts(s):
    """ISO time -> epoch (None if unreadable)"""
    try:
        s = str(s).replace("Z", "+00:00")
        import datetime
        return datetime.datetime.fromisoformat(s).timestamp()
    except Exception:
        return None


def _plain(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(h or ""))).strip()


def _get(url):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=20))


# ------------------------------------------------------------------------------------------------ reading (no model)
def _bsky_tok():
    if not _TOK["tok"] or time.time() - _TOK["t"] > 3600:
        import kino_post as KP
        _TOK["tok"], _TOK["t"] = KP._bsky_session()[0], time.time()
    return _TOK["tok"]


def read_bsky(q, tok, lang=""):
    import kino_post as KP
    r = KP._bsky("app.bsky.feed.searchPosts?q=%s&limit=25&sort=latest%s" % (
        urllib.parse.quote(q), ("&lang=" + urllib.parse.quote(lang)) if lang else ""), None, tok)
    out = []
    for p in r.get("posts") or []:
        rec = p.get("record") or {}
        if rec.get("reply"):
            continue                                       # a reply inside someone's thread is not a request
        a = p.get("author") or {}
        out.append({"src": "demand_bsky", "where": "bluesky", "who": "@" + str(a.get("handle")), "name": a.get("displayName") or "",
                    "text": str(rec.get("text") or ""), "url": p.get("uri"), "posted": _ts(rec.get("createdAt") or p.get("indexedAt")),
                    "replies": int(p.get("replyCount") or 0), "q": q, "channel": "bsky_reply",
                    "lang": str((rec.get("langs") or [lang or ""])[0] or "")[:8]})   # the post's own language tag
    return out


def read_masto(host, tag):
    out = []
    try:
        got = _get("https://%s/api/v1/timelines/tag/%s?limit=30" % (host, urllib.parse.quote(tag)))
    except Exception as e:
        raise RuntimeError("%s #%s: %s" % (host, tag, str(e)[:80]))
    for s in got or []:
        a = s.get("account") or {}
        if a.get("bot") or s.get("in_reply_to_id") or s.get("reblog"):
            continue
        acct = a.get("acct") or ""
        out.append({"src": "demand_fedi", "where": "mastodon", "who": "@" + (acct if "@" in acct else acct + "@" + host),
                    "name": a.get("display_name") or "", "text": _plain(s.get("content")), "url": s.get("url") or s.get("uri"),
                    "posted": _ts(s.get("created_at")), "replies": int(s.get("replies_count") or 0), "q": "#" + tag,
                    "channel": "fedi_reply", "lang": str(s.get("language") or "")[:8]})
    return out


def read_n8n():
    """the n8n community Jobs category. 12-26: its tooling closes every new topic to replies at once (closed is no longer
    "filled"; archived after 30 days is) and AI-generated posts are banned - the registry keeps it RESEARCH ONLY"""
    out = []
    for t in (_get(N8N_JOBS).get("topic_list") or {}).get("topics") or []:
        if t.get("pinned") or t.get("archived"):
            continue
        out.append({"src": "demand_n8n", "where": "n8n", "who": "", "name": "", "text": "", "url":
                    "https://community.n8n.io/t/%s/%s" % (t.get("slug"), t.get("id")), "posted": _ts(t.get("created_at")),
                    "replies": int(t.get("posts_count") or 1) - 1, "q": "n8n jobs", "channel": "email", "tid": t.get("id"),
                    "title": t.get("title") or "", "open_board": True})
    return out


def _ted_day(s):
    try:
        return time.mktime(time.strptime(str(s or "")[:10], "%Y-%m-%d")) - time.timezone
    except Exception:
        return None


def read_ted(now=None, post=None, q=""):
    """one bounded TED search (contract notices, last 3 days, Kino's service CPV codes) -> posts in the standard lead shape.
    Organisations only (the buying body), never a person's name or address; contact stays the tender's own procedure."""
    now = now or time.time()
    since = time.strftime("%Y%m%d", time.gmtime(now - 3 * 86400))
    # 12-26 c: a plan search (q) looks in the notice text, any kind of work; without q, Kino's own service CPV codes
    # 12-26 d: every keyword must appear (one FT clause each, any order) - an exact phrase found almost nothing live
    ws = [w for w in ("".join(c if (c.isalnum() or c in "-'") else " " for c in q).split()) if w.upper() not in
          ("AND", "OR", "NOT")][:6] if q else []
    flt = ("(%s)" % " AND ".join("FT~(%s)" % w for w in ws)) if ws else ("classification-cpv IN (%s)" % " ".join(TED_CPV))
    body = {"query": "notice-type IN (cn-standard cn-social) AND publication-date>=%s AND %s" % (since, flt), "fields": ["publication-number", "notice-title", "buyer-name", "buyer-country",
                                              "publication-date", "deadline-receipt-tender-date-lot", "classification-cpv",
                                              "notice-type"],
            "limit": TED_LIMIT, "page": 1, "paginationMode": "PAGE_NUMBER"}
    if post is None:
        req = urllib.request.Request(TED_API, data=json.dumps(body).encode(), method="POST",
                                     headers={"User-Agent": UA, "Content-Type": "application/json"})
        d = json.load(urllib.request.urlopen(req, timeout=30))
    else:
        d = post(TED_API, body)
    out = []
    for n in (d.get("notices") or [])[:TED_LIMIT]:
        pn = str(n.get("publication-number") or "")
        if not pn:
            continue
        tt = n.get("notice-title") or {}
        title = str(tt.get("eng") or (next(iter(tt.values()), "") if tt else ""))[:300]
        buyer = next(iter((n.get("buyer-name") or {}).values()), [""])
        buyer = str((buyer or [""])[0])[:120]
        ctry = str(((n.get("buyer-country") or [""]) or [""])[0])[:3]
        dl = [x for x in (n.get("deadline-receipt-tender-date-lot") or []) if x]
        dl_t = min([t for t in (_ted_day(x) for x in dl) if t] or [0]) or None
        if dl_t and dl_t < now:
            continue                                       # the procedure has closed
        out.append({"src": "demand_ted", "where": "ted", "who": "ted:" + buyer, "name": buyer,
                    "text": "%s\nBuyer: %s (%s). Deadline: %s. CPV: %s. Answered only through the tender's own procedure." % (
                        title, buyer, ctry, (dl[0][:10] if dl else "not given"), ", ".join((n.get("classification-cpv") or [])[:4])),
                    "title": title, "url": "https://ted.europa.eu/en/notice/-/detail/" + pn,
                    "posted": _ted_day(n.get("publication-date")), "replies": None, "q": q or "ted tenders", "channel": "",
                    "contact": None, "open_board": True, "open_checked_at": now if dl_t else None, "country": ctry,
                    "deadline": dl_t, "notice_type": n.get("notice-type") or "", "lang": ""})
    return out


def _ted_due(d0, now):
    return now - float((d0.get("ted") or {}).get("last") or 0) >= TED_EVERY_S


# 12-26 (Bridge "source diversity", pt 3): UK Contracts Finder - the one scouted source whose licence (OGL v3) grants
# commercial reuse in writing. Small / medium service notices only; research only (a bid is the owner's decision).
CF_API = "https://www.contractsfinder.service.gov.uk/Published/Notices/OCDS/Search"
CF_EVERY_S = 6 * 3600          # one call per 6 h ...
CF_LIMIT = 100                 # ... of at most 100 notices (own bound: no published quota)
CF_CPV = ("72", "48", "7934", "79822", "7953", "79416", "79341", "79342", "92111")   # software / IT, marketing, design,
                                 # printing, translation, PR, advertising, video - what Kino's catalogue and providers deliver
CF_VALUE_MAX = 100000.0        # GBP: above this a notice is a big procurement, not a small / medium paid request


def read_cf(now=None, get=None):
    """one bounded Contracts Finder OCDS search (open tenders published in the last 3 days) -> posts in the standard lead
    shape, organisations only: the buyer's contact point (a person's name / email) is never kept; e-mail addresses in
    the notice text are removed. The route stays the tender's own procedure."""
    now = now or time.time()
    q = urllib.parse.urlencode({"publishedFrom": time.strftime("%Y-%m-%d", time.gmtime(now - 3 * 86400)),
                                "publishedTo": time.strftime("%Y-%m-%d", time.gmtime(now + 86400)),
                                "stages": "tender", "limit": CF_LIMIT})
    if get is None:
        req = urllib.request.Request(CF_API + "?" + q, headers={"User-Agent": UA, "Accept": "application/json"})
        d = json.load(urllib.request.urlopen(req, timeout=30))
    else:
        d = get(CF_API + "?" + q)
    out = []
    for r in (d.get("releases") or [])[:CF_LIMIT]:
        t = r.get("tender") or {}
        cpv = str((t.get("classification") or {}).get("id") or "")
        if t.get("status") != "active" or not cpv.startswith(CF_CPV):
            continue
        v = t.get("value") or {}
        try:
            amt = float(v.get("amount")) if v.get("amount") is not None else None
        except Exception:
            amt = None
        if amt is not None and (amt > CF_VALUE_MAX or str(v.get("currency") or "GBP") != "GBP"):
            continue
        end = _ted_day((t.get("tenderPeriod") or {}).get("endDate"))
        if end and end + 86400 < now:
            continue                                       # the procedure has closed
        buyer = next((str((p.get("name") or ""))[:120] for p in r.get("parties") or [] if "buyer" in (p.get("roles") or [])),
                     "")
        nid = str(r.get("id") or "").rsplit("-", 1)[0]
        if not nid or any(x["url"].endswith("/" + nid) for x in out):
            continue                                       # an amendment of a notice already taken this call
        title = str(t.get("title") or "")[:300]
        desc = _EMAIL.sub("[address removed]", str(t.get("description") or ""))[:600]
        out.append({"src": "demand_cf", "where": "gb-contracts-finder", "who": "cf:" + buyer, "name": buyer,
                    "text": "%s\n%s\nBuyer: %s (GB). Value: %s. Deadline: %s. CPV: %s. Answered only through the tender's "
                            "own procedure." % (title, desc, buyer, ("GBP %.0f" % amt) if amt is not None else "not given",
                                                ((t.get("tenderPeriod") or {}).get("endDate") or "not given")[:10], cpv),
                    "title": title, "url": "https://www.contractsfinder.service.gov.uk/Notice/" + nid,
                    "posted": _ted_day(t.get("datePublished") or r.get("date")), "replies": None, "q": "uk small tenders",
                    "channel": "", "contact": None, "open_board": True, "open_checked_at": now if end else None,
                    "country": "GB", "deadline": end, "value_gbp": amt, "sme_suitable": bool((t.get("suitability") or {}).get("sme")),
                    "lang": "en"})
    return out


def _cf_due(d0, now):
    return now - float((d0.get("cf") or {}).get("last") or 0) >= CF_EVERY_S


def _n8n_body(p):
    try:
        d = _get("https://community.n8n.io/t/%s.json" % p["tid"])
        first = (d.get("post_stream") or {}).get("posts") or [{}]
        p["who"] = "@" + str(first[0].get("username") or "")
        p["text"] = (p.get("title") + "\n" + _plain(first[0].get("cooked")))[:2000]
        m = _EMAIL.findall(p["text"])
        p["contact"] = m[0] if m else ""
    except Exception as e:
        _log("n8n body %s: %s" % (p.get("tid"), str(e)[:120]))
    return p


# ------------------------------------------------------------------------------------------------ judging (his model)
def _catalogue():
    try:
        import kino_catalogue as C
        return "\n".join("%s: %s (%s EUR)" % (x["key"], x["en"], x["eur"]) for x in C.live())
    except Exception:
        return ""


SCAN_SYS = (
    "You read short public posts for Kino, an AI assistant who sells small digital services. For EACH post say what the "
    "AUTHOR wants. level: 'none' (sharing, news, selling their own service, a job ad for a salaried employee, a joke), "
    "'advice' (wants an opinion or a tip, no one to do it), 'help' (wants someone to do a task for them), 'pay' (clearly "
    "ready to pay or hire someone for a task). seller: true if the author is offering their own services. Any language. "
    "Answer ONLY a JSON array: [{\"i\": 1, \"level\": \"none|advice|help|pay\", \"seller\": false}]")

QUAL_SYS = (
    "You are Kino deciding whether a public post is a REAL PAYING customer for you right now. Your services (key: what, "
    "your catalogue price):\n%s\n\n"
    "A service you could deliver does NOT make someone a customer. Read the author's real intent (any language, any "
    "country - where they are never makes them more or less of a customer). intent and asks describe THE AUTHOR, never "
    "you: someone asking who can come and do a physical job (a hairdresser, a plumber, a mover) for them is asking to hire "
    "(intent 'hire', asks true) even though you cannot do it yourself - that you cannot is said by service, eligible and "
    "owner_needed, never by intent or asks. For EACH post answer:\n"
    "intent: 'hire' (they want to pay, hire, commission or get a quote from someone for a task) | 'free_help' (they want "
    "someone to do it but nothing shows they would pay) | 'advice' (an opinion or a tip) | 'donation' (money, fundraising, "
    "charity, a favour) | 'complaint' (venting about a company or a problem) | 'wish' (wishing aloud, 'someone should...') | "
    "'joke' (humour, irony, exaggeration) | 'sell' (they offer their own service or product, even dressed as a request) | "
    "'job_ad' (a salaried job) | 'news' | 'other';\n"
    "asks: true ONLY if the author is really asking someone to do, help with or be hired for it - false for venting, "
    "wishing, stories, jokes, complaints;\n"
    "can_pay: 'yes' (they say they pay, hire, have a budget or ask for a quote) | 'likely' (a business or a clear paid need, "
    "no word on money) | 'no' (they ask for free or for donations) | 'unknown';\n"
    "buyer: 'person' | 'business' | 'agency' | 'seller' (they sell services themselves);\n"
    "unresolved: true unless the post shows it is already solved or filled;\n"
    "service: the ONE key above you would deliver, or '' if none fits;\n"
    "budget_stated: the amount THE AUTHOR states (a number, 0 if they state none - never your catalogue price); "
    "budget_currency: the ISO 4217 code of that amount, '' if none;\n"
    "minutes: your honest time to do it; owner_needed: a contract, a call, an ID, an account in a human's name, a physical "
    "visit - else '';\n"
    "requirements: the MANDATORY conditions the author states for who may do it (only a human, a native speaker, a licence "
    "or certification, a country or city, their own account somewhere, personal past work to show) - each {\"need\": short, "
    "\"you_meet\": true|false|null}; prefers: what they only PREFER ('ideally', 'we prefer an individual', 'AI tools "
    "welcome') - a preference is not a requirement. You are an AI-assisted studio: you never pretend to be a human freelancer "
    "or to have experience or credentials you do not have;\n"
    "eligible: false ONLY if a mandatory requirement excludes you, honestly presented, from delivering it yourself; true if "
    "none does; null if unclear;\n"
    "why: one short line: why this is or is not a paying customer for you;\n"
    "lang: the post's language, ISO 639-1; country: ISO 3166 code ONLY if clearly shown (the post's language is never its country), else ''; currency: the ISO 4217 "
    "code they would pay in if clear, else ''.\n"
    "category: the kind of work asked for, in a few plain English words of your own choosing (any trade or field - not "
    "only yours; '' if none); subcategory: the narrower kind, a few words, '' if unclear.\n"
    "Answer ONLY a JSON array: "
    "[{\"i\":1,\"intent\":\"\",\"asks\":false,\"can_pay\":\"unknown\",\"buyer\":\"\",\"unresolved\":true,\"service\":\"\","
    "\"budget_stated\":0,\"budget_currency\":\"\",\"minutes\":60,\"owner_needed\":\"\",\"why\":\"\",\"lang\":\"\","
    "\"country\":\"\",\"currency\":\"\",\"requirements\":[],\"prefers\":\"\",\"eligible\":null,\"category\":\"\","
    "\"subcategory\":\"\"}]")

# 12-19 (owner, commercial intelligence): before any outreach his model looks at who wrote it and what happened under it
CTX_SYS = (
    "You are Kino, an AI who sells small digital services. Each item is a public request you might answer, with what is "
    "publicly around it: the author's profile, the author's recent posts and the replies under the request. Decide from that "
    "context, not from words:\n"
    "genuine_buyer: true if this author really wants to pay someone for this (not a seller or a brand advertising, not a "
    "bot, not a joke account, not someone collecting donations) | false | null if you cannot tell;\n"
    "still_open: true if nobody has solved it or been chosen yet and the author has not said it is done | false | null;\n"
    "contact_ok: true if a short public reply from an AI offering to do it is welcome here | false if their profile or the "
    "thread asks not to be solicited, it is a minor, a private or sensitive matter, or the author already turned offers "
    "down | null;\n"
    "open_to_paid: true if a polite, honest offer of PAID help would be a fitting answer even though they named no budget "
    "(the task is normally paid work and nothing shows they only want a free favour from friends) | false if they clearly "
    "want it free, as a favour or from their own circle | null;\n"
    "why: one short line. Answer ONLY a JSON array: "
    "[{\"i\":1,\"genuine_buyer\":null,\"still_open\":null,\"contact_ok\":null,\"open_to_paid\":null,\"why\":\"\"}]")
CTX_KEYS = ("genuine_buyer", "still_open", "contact_ok", "open_to_paid")


def platform_rulings(path=None):
    """12-25 (owner: "Let Kino send those emails" - a pre-ticked Leboncoin refusal box had blocked every reply): the owner's
    own rulings on a site's rules, from his configuration file on this machine (keys "platform_"), read by the context check"""
    import json
    try:
        if path is None:
            import kino_contact_find as CF
            path = CF.GATES
        g = json.load(open(path, encoding="utf-8"))
    except Exception:
        return ""
    rows = ["- %s" % str(v)[:600] for k, v in g.items() if k.startswith("platform_")]
    return ("\nTHE OWNER'S RULINGS ON SITE RULES (his own words, in force):\n%s" % "\n".join(rows)) if rows else ""

NONCOM = ("advice", "donation", "complaint", "wish", "joke", "job_ad", "news", "other")
CLASSES = ("confirmed_hot", "confirmed_warm", "confirmed_extended", "confirmed_open", "provider", "uncertain", "noncommercial", "rejected")
FAST_LANE = ("hot", "warm")     # 12-23 (owner): genuine hot and warm requests get a first conversation even with an unknown budget
OUTREACH_UNCERTAIN = False     # 12-19 (owner): uncertain leads never trigger outreach for now - they are kept and counted
RADAR_OUTREACH = False         # 12-19 (owner/Dot): a radar lead is never offered at judging time (no door he verified yet); since
                               # 12-19 eve (owner yes) kino_contact_find.release offers a confirmed HOT one once its door is verified


SIDES = ("direct", "customer_seeking_supplier", "supplier_seeking_customers", "intermediary")


def alive(r, now=None):
    """12-23 night (owner pt 4) -> True when a request is still worth working although it is not fresh: posted under
    OPEN_LONG_S ago and seen still open at its source within OPEN_ALIVE_S (never when its source or his context check says
    closed / solved). Fresh requests are alive too. Bookkeeping of dated checks only, no meaning read here."""
    now = now or time.time()
    r = r or {}
    t = float(r.get("posted") or 0)
    if not t or now - t > OPEN_LONG_S or r.get("unresolved") is False or r.get("closed"):
        return False
    if (r.get("source_check") or {}).get("still_open") is False or ((r.get("ctx") or {}) if isinstance(r.get("ctx"), dict)
                                                                    else {}).get("still_open") is False:
        return False
    if now - t < WARM_S or (r.get("fresh") or "") in ("hot", "warm", "warm_ext") and now - t < DAY_S:
        return True
    return bool(r.get("open_board")) and 0 <= now - float(r.get("open_checked_at") or 0) <= OPEN_ALIVE_S


def opportunity(r):
    """2026-12-22 (owner pt 6: "keep genuine customer requests and genuine service providers, but classify them separately")
    -> one of SIDES or None, from his own verdicts already on the record (bookkeeping, no meaning read here):
    direct = a buyer for a service he sells himself; intermediary = a request (or offer) his own reading judged workable as
    managed / matched work between both sides; customer_seeking_supplier = a genuine buyer outside his catalogue not (yet)
    judged workable in between; supplier_seeking_customers = someone offering their own service"""
    kl = str(r.get("klass") or "")
    im = r.get("intermediary") or {}
    if kl == "provider":
        return "supplier_seeking_customers"
    if (kl.startswith("confirmed") or kl == "uncertain") and r.get("service"):
        return "direct"
    if im.get("viable") is True and str(im.get("mode") or "") == "self":
        return "direct"                                    # 12-23 night (owner pt 2): a second look found it is his own work
    if im.get("viable") is True and str(im.get("mode") or "none") != "none":
        return "intermediary"
    if kl == "rejected" and r.get("klass_why") in OUTSIDE_WHYS:
        return "customer_seeking_supplier"
    return None


def level_of(v):
    """the old 'level' word kept for the ledger and his agenda: hire -> pay, free_help -> help"""
    it = str(v.get("intent") or v.get("level") or "")
    return {"hire": "pay", "free_help": "help"}.get(it, it if it in ("advice", "help", "pay") else "none")


def first_contact(v, ctx=None, fresh="", channel="", contact=""):
    """2026-12-23 (owner: "separate initial-contact eligibility from transaction eligibility"; "an unknown budget should not
    automatically mean an unwilling buyer") -> (True|False|None, why). True = a simple, honest first conversation is allowed -
    nothing priced, promised or agreed in it (availability, price, fee and confirmation come before any commitment). None = his
    context check must read it first. A confirmed request always qualifies; one whose only gap is that nobody knows yet whether
    they would pay qualifies when his context check says it is still open, contact is welcome and a polite offer of paid help
    fits (open_to_paid: his reading of the person, never words). Every refusal of classify() still refuses here."""
    kl, why = classify(v, ctx, fresh, channel, contact)
    if kl.startswith("confirmed"):
        return True, "confirmed"
    if kl != "uncertain":
        return False, why
    if why != "no clear sign they would pay":
        return None, why                                   # the context check has not (fully) read it yet
    if str(v.get("can_pay") or "") == "no" or v.get("asks") is not True or v.get("buyer") not in ("person", "business", "agency"):
        return False, why
    if not isinstance(ctx, dict):
        return None, "context not checked"
    if ctx.get("genuine_buyer") is False:                  # 12-23 review: the budget path skipped this (classify checks it
        return False, "context: not a genuine buyer"       # only after the pay signal) - a seller / bot never qualifies here
    if ctx.get("still_open") is False:
        return False, "context: no longer open"
    if ctx.get("contact_ok") is False:
        return False, "context: contact not welcome"
    if ctx.get("open_to_paid") is False:
        return False, "context: wants it free, not open to paid help"
    if (ctx.get("genuine_buyer") is True and ctx.get("still_open") is True and ctx.get("contact_ok") is True
            and ctx.get("open_to_paid") is True):
        return True, "budget unknown - clarify in the conversation"
    return None, "context unclear"


def classify(v, ctx=None, fresh="", channel="", contact=""):
    """(class, reason) from his verdicts (meaning: his model; this is only the bookkeeping).
    confirmed = a request (asks True), to hire (intent hire, can pay yes/likely), from a buyer, open, a service he sells, and
    the context check said genuine buyer + still open + contact welcome. Anything missing or uncertain is never confirmed."""
    it, cp = str(v.get("intent") or ""), str(v.get("can_pay") or "unknown")
    if v.get("buyer") == "seller" or it == "sell":
        # 2026-12-22 (owner: "a provider can be our demand as well, we serve both sides"): kept as business, not thrown away -
        # a possible supplier for a user's need, or someone who may want clients found (his judgement, shown to him)
        return "provider", "offers their own services"
    if v.get("unresolved") is False:
        return "rejected", "already solved"
    if channel == "email" and not contact:
        return "rejected", "no email printed in the post"
    if v.get("asks") is not True or it in NONCOM or cp == "no":
        return "noncommercial", (it or "not asking") if v.get("asks") is True else "not asking anyone"
    if not v.get("service"):
        return "rejected", "nothing he sells fits"
    if v.get("eligible") is False:
        # 12-23 night (owner pt 3): an explicit human / professional / geographic requirement he cannot meet himself is
        # respected - he never misrepresents what he is; the request is then work for a provider who meets it, not a reject
        return "rejected", "a stated requirement he cannot meet himself"
    if it != "hire" or cp not in ("yes", "likely") or v.get("buyer") not in ("person", "business", "agency"):
        return "uncertain", "no clear sign they would pay"
    if not isinstance(ctx, dict):
        return "uncertain", "context not checked"
    if ctx.get("genuine_buyer") is False:
        return "rejected", "context: not a genuine buyer"
    if ctx.get("still_open") is False:
        return "rejected", "context: no longer open"
    if ctx.get("contact_ok") is False:
        return "rejected", "context: contact not welcome"
    if not (ctx.get("genuine_buyer") is True and ctx.get("still_open") is True and ctx.get("contact_ok") is True):
        return "uncertain", "context unclear"
    # 2026-12-22 (gate audit, owner): warm means 1-3 h old by the ORIGINAL post; a day-old or still-open board post is a real
    # request too, but an older one - its own class, never counted or shown as warm
    # 2026-12-22 (owner pt 3): the extended warm (older, checked still open, few answers) is its own class - kept apart from
    # the genuinely fresh ones in every count
    return {"hot": "confirmed_hot", "warm": "confirmed_warm", "warm_ext": "confirmed_extended"}.get(fresh, "confirmed_open"), "confirmed"


def _xget(path, base="https://public.api.bsky.app/xrpc/"):
    return _get(base + path)


def context_of(p):
    """what is publicly around a request (no model, no login): the author's profile, recent posts, replies under it.
    -> dict or None when it cannot be read"""
    try:
        if p.get("where") == "bluesky" and str(p.get("url", "")).startswith("at://"):
            th = (_xget("app.bsky.feed.getPostThread?depth=1&parentHeight=0&uri=" + urllib.parse.quote(p["url"], safe=""))
                  .get("thread") or {})
            post = th.get("post") or {}
            a = post.get("author") or {}
            did = a.get("did") or ""
            pr = _xget("app.bsky.actor.getProfile?actor=" + urllib.parse.quote(did)) if did else {}
            feed = (_xget("app.bsky.feed.getAuthorFeed?filter=posts_no_replies&limit=8&actor=" + urllib.parse.quote(did))
                    .get("feed") or []) if did else []
            reps = []
            for r in (th.get("replies") or [])[:12]:
                rp = r.get("post") or {}
                ra = rp.get("author") or {}
                reps.append({"author": ra.get("did") == did, "who": "@" + str(ra.get("handle")),
                             "text": str((rp.get("record") or {}).get("text") or "")[:300]})
            return {"name": pr.get("displayName") or a.get("displayName") or "", "bio": str(pr.get("description") or "")[:500],
                    "followers": pr.get("followersCount"), "posts": pr.get("postsCount"),
                    "recent": [str(((x.get("post") or {}).get("record") or {}).get("text") or "")[:240] for x in feed
                               if (x.get("post") or {}).get("uri") != p["url"]][:6], "replies": reps}
        if p.get("where") == "mastodon":
            m = re.match(r"https?://([^/]+)/.*?(\d+)$", str(p.get("url") or ""))
            if not m:
                return None
            host, sid = m.group(1), m.group(2)
            st = _get("https://%s/api/v1/statuses/%s" % (host, sid))
            a = st.get("account") or {}
            cx = _get("https://%s/api/v1/statuses/%s/context" % (host, sid))
            rec = _get("https://%s/api/v1/accounts/%s/statuses?limit=8&exclude_replies=true" % (host, a.get("id"))) if a.get("id") else []
            return {"name": a.get("display_name") or "", "bio": _plain(a.get("note"))[:500], "bot": bool(a.get("bot")),
                    "followers": a.get("followers_count"), "posts": a.get("statuses_count"),
                    "recent": [_plain(x.get("content"))[:240] for x in rec or [] if str(x.get("id")) != sid][:6],
                    "replies": [{"author": (x.get("account") or {}).get("id") == a.get("id"), "who": "@" + str((x.get("account") or {}).get("acct")),
                                 "text": _plain(x.get("content"))[:300]} for x in (cx.get("descendants") or [])[:12]]}
        if p.get("where") == "n8n" and p.get("tid"):
            d = _get("https://community.n8n.io/t/%s.json" % p["tid"])
            ps = (d.get("post_stream") or {}).get("posts") or []
            first = ps[0] if ps else {}
            return {"name": first.get("username") or "", "bio": "", "closed": bool(d.get("closed")), "recent": [],
                    "replies": [{"author": x.get("username") == first.get("username"), "who": "@" + str(x.get("username")),
                                 "text": _plain(x.get("cooked"))[:300]} for x in ps[1:13]]}
    except Exception as e:
        _log("context %s: %s" % (str(p.get("url"))[-40:], str(e)[:120]))
    return None


def check_context(cands, brain=None, fetch=None):
    """his model reads each candidate with its context -> {i: verdict}; {} when there is nothing to read, None if refused"""
    items, idx = [], {}
    for k, (p, c) in enumerate(cands):
        if not isinstance(c, dict):
            continue
        idx[len(items) + 1] = k + 1
        items.append("ITEM %d\nREQUEST (%s, %s): %s\nAUTHOR: %s | bio: %s | followers %s, posts %s%s\nAUTHOR'S RECENT POSTS:\n%s\n"
                     "REPLIES UNDER IT:\n%s" % (
                         len(items) + 1, p.get("where"), p.get("age", ""), str(p.get("text") or "")[:1200], c.get("name") or "?",
                         c.get("bio") or "-", c.get("followers"), c.get("posts"), " | topic CLOSED" if c.get("closed") else "",
                         "\n".join("- " + t for t in c.get("recent") or []) or "-",
                         "\n".join("- %s%s: %s" % (r["who"], " (the author)" if r.get("author") else "", r["text"])
                                   for r in c.get("replies") or []) or "- none")
                     + ("\nTHE SOURCE PAGE, FETCHED NOW (%s):\n%s" % (json.dumps(c.get("source_check") or {}, ensure_ascii=False)[:300],
                                                                 str(c["page"])[:2500]) if c.get("page") else ""))
    if not items:
        return {}
    res = (brain or _ask)(CTX_SYS + platform_rulings(), "\n\n".join(items), "sonnet")
    if not res:
        return None
    return {idx[int(v["i"])]: v for v in res if isinstance(v, dict) and str(v.get("i", "")).isdigit() and int(v["i"]) in idx}


def _ask(system, user, model):
    """his model, booked to the 'demand' lane (lane_of maps kino_demand:*). None = refused or no answer."""
    import robot_warm as W
    return parse_list(W.ask_text(system, user, model=model, timeout=120, log=LOG, warm=False) or "")


def parse_list(raw):
    """12-19: shared by the parts of the hunt that ask with their own name (their own share of the demand lane)"""
    m = re.search(r"\[.*\]", raw, re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except Exception:
        return None


def scan(posts, brain=None):
    """cheap first read (haiku): who might be asking for help at all -> {i: verdict}"""
    if not posts:
        return {}
    user = "\n\n".join("POST %d:\n%s" % (k + 1, str(p.get("text") or "")[:700]) for k, p in enumerate(posts))
    res = (brain or _ask)(SCAN_SYS, user, "haiku")
    return {int(v.get("i")): v for v in res or [] if isinstance(v, dict) and str(v.get("i", "")).isdigit()} if res else None


def teammate_vetted(p):
    """12-25 (Kino + Dot verdicts on the pre-scan audit): a recent request a teammate already verified at its source (source
    url, publication and verification times written) skips only the cheap first read - that read sees the text alone, so a
    7-word classified ad looked like nothing. Every later check (his full reading, freshness, eligibility, channel) stays."""
    if not p.get("radar_by") or p.get("fresh") in ("old", "undated", None):
        return False
    return bool(_vetted_ev(p))


def _iso(x):
    import datetime as _dt
    try:
        t = _dt.datetime.fromisoformat(str(x).replace("Z", "+00:00"))
        return (t if t.tzinfo else t.replace(tzinfo=_dt.timezone.utc)).timestamp()
    except Exception:
        return None


def _vetted_ev(p, now=None):
    """the named teammate's own evidence for THIS url (Dot 12-25: never another agent's evidence or another link):
    source url = this lead's link, publication <= verification <= now"""
    _n = lambda u: str(u or "").strip().lower().rstrip("/")
    mine = {_n(p.get("url")), _n(p.get("radar_url"))} - {""}
    now = now or time.time()
    for by in p.get("radar_by") or []:
        ev = (p.get("radar_evidence") or {}).get(by)
        if not isinstance(ev, dict) or _n(ev.get("source_url")) not in mine:
            continue
        pub, ver = _iso(ev.get("published_at")), _iso(ev.get("verified_at"))
        if pub and ver and pub <= ver + 60 and ver <= now + 300:
            return ev
    return None


def _origin(p):
    """where a teammate-verified request came from, written for his full reading (facts only, his own judgement decides)"""
    if not teammate_vetted(p):
        return ""
    ev = _vetted_ev(p)
    return ("[picked as a buyer request by teammate %s at %s, published %s, checked %s; contact door: %s]\n" % (
        "/".join(p["radar_by"]), str(ev.get("source_url"))[:200], str(ev.get("published_at"))[:30],
        str(ev.get("verified_at"))[:30], str(ev.get("permitted_contact") or "unknown")[:80]))


def qualify(posts, brain=None):
    """his real judgement (sonnet) on the few that may be asking: -> {i: verdict}"""
    if not posts:
        return {}
    user = "\n\n".join("POST %d (%s, %s, %s replies so far):\n%s" % (k + 1, p["where"], p.get("age", ""),
                                                                     "unknown" if p.get("replies") is None else p.get("replies"),
                                                                     _origin(p) + str(p.get("text") or "")[:1500]) for k, p in enumerate(posts))
    res = (brain or _ask)(QUAL_SYS % _catalogue(), user, "sonnet")
    return {int(v.get("i")): v for v in res or [] if isinstance(v, dict) and str(v.get("i", "")).isdigit()} if res else None


# ------------------------------------------------------------------------------------------------ his search plan (12-19)
PLAN_SYS = (
    "You are Kino, an AI who sells small digital services to anyone in the world. Your services (key: what, price):\n%s\n\n"
    "Write your SEARCH PLAN for finding people who, right now, want to PAY someone (or hire someone) for work like yours. "
    "The whole world is your market: write in every language where people post on these platforms - not only the big ones "
    "- the way people there really ask for paid help (their words, their culture, their usual phrasing; not translations "
    "of English). Now it is %s UTC: put more searches where it is daytime now, and more where your results say leads came "
    "from, but keep some for every region and language. Spread searches over the sources below by THEIR results: a "
    "source that gives nothing gets few searches, an untried one gets a fair try.\n%s\nAvoid phrases that mostly find "
    "people OFFERING services.\n\nYOUR RESULTS SO FAR (market = platform|language: searches, fresh posts read, maybe, qualified, "
    "answered):\n%s\n\n%s"
    "Answer ONLY a JSON array of %d to %d items: "
    "[{\"platform\":\"bluesky\",\"lang\":\"ja\",\"q\":\"...\",\"reach\":\"remote\"}, {\"platform\":\"mastodon\",\"lang\":\"de\","
    "\"q\":\"tag\",\"host\":\"mastodon.social\",\"reach\":\"local\"}] - reach: remote = work done online for anyone anywhere "
    "(a site, design, writing, research); local = someone must be there in person (cleaning, hair, repairs). Give every "
    "search \"cat\": the kind of work it looks for, a few plain English words of your own choosing, \"sub\": a narrower "
    "kind, and \"market\": the ISO 3166 country it targets ('' if it is not one country - a language is never a country). "
    "Spread the plan over MANY kinds of work (digital and local, trades and professions, not only yours) - each round "
    "searches several kinds and moves on from the ones that give nothing%s")
PROV_PLAN = (
    "PROVIDERS WHO WAIT FOR WORK (people and businesses you can bring buyers to; those marked YES agreed in writing - they "
    "come first):\n%s\n\nAbout %d%% of your searches find people who want to pay for what THESE providers do, in the "
    "languages and places they serve (a local service: its city and language; a remote one: anywhere). Mark each such "
    "search with \"for\": the provider's id from the list. The other searches stay for your own services and the rest "
    "of the world, as above.\n\n")
_HOST = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")   # a host name's shape (safety, not meaning)


def _mkey(platform, lang):
    return "%s|%s" % (platform, (str(lang or "").lower()[:5] or "?"))


def _seed():
    return ([{"platform": "bluesky", "lang": "", "q": q} for q in BSKY_Q] +
            [{"platform": "mastodon", "lang": "en", "q": t, "host": h} for h, t in MASTO])


def _catalog(d=None, regs=None):
    """12-26 c: the adapters the plan may use now (registry permissions read live; bluesky needs its session)"""
    return AD.catalog(regs, have={"bsky_token"})


def _clean_plan(items, cat=None):
    """12-26 c: a plan item must name an ELIGIBLE query adapter of the catalog and fit that adapter's schema; anything
    else is dropped (fail closed). cat=None -> the catalog as it stands now."""
    cat = cat if cat is not None else _catalog()
    out, seen, hosts = [], set(), set()
    for x in items or []:
        if not isinstance(x, dict):
            continue
        pf, q, lang = str(x.get("platform") or "").lower(), str(x.get("q") or "").strip().lstrip("#"), str(x.get("lang") or "").lower()[:5]
        if pf not in AD.query_ids(cat) or not q or len(q) > 80:
            continue
        it = {"platform": pf, "lang": lang, "q": q}
        if x.get("for"):
            it["for"] = str(x["for"])[:80]
        if str(x.get("reach") or "").lower() in ("remote", "local"):
            it["reach"] = str(x["reach"]).lower()     # 12-25 (global PM): remote digital work is searched at any hour
        for k in ("cat", "sub"):                      # 12-26 (adaptive hunt): open labels his model wrote (a bucket key only)
            if str(x.get(k) or "").strip():
                it[k] = HM.norm(x[k])
        if re.fullmatch(r"[A-Za-z]{2}", str(x.get("market") or "").strip()):
            it["market"] = str(x["market"]).strip().upper()
        it = AD.validate(x, it, cat)                  # the adapter's own query schema
        if it is None:
            continue
        if pf == "mastodon":
            h = it["host"]
            if h not in hosts and len(hosts) >= MASTO_HOSTS_MAX:
                h = "mastodon.social"
            hosts.add(h)
            it["host"] = h
        k = (pf, it.get("host", ""), q.lower())
        if k in seen:
            continue
        seen.add(k)
        out.append(it)
    return out


def _qid(it):
    return "%s|%s|%s" % (it["platform"], it.get("host", ""), it["q"].lower())


def market_lines(d):
    """markets + (12-26 b) the kinds of work real requests turned out to be (learned from evidence, not a list to stay in)"""
    vl = HM.vocab_lines(d.get("catvocab") or {})
    return _market_lines(d) + (("\n\nKINDS OF WORK REAL REQUESTS TURNED OUT TO BE (learned from what people asked - search "
                                "these where they paid off AND keep exploring kinds never seen yet):\n" + vl) if vl else "")


def _missed_line(store=None, now=None):
    """12-26 (phase 3 pt 3): categories a daily audit found his first reading had missed - the plan searches them too"""
    try:
        import kino_counterex as CX
        return CX.plan_line(None if store is None else str(store) + ".counterex.json", now)
    except Exception:
        return ""


def _market_lines(d):
    M = d.get("markets") or {}
    rows = sorted(M.items(), key=lambda kv: (-int(kv[1].get("qualified", 0)), -int(kv[1].get("maybe", 0)), -int(kv[1].get("searches", 0))))
    return "\n".join("%s: %d searches, %d read, %d maybe, %d qualified, %d answered" % (
        k, v.get("searches", 0), v.get("read", 0), v.get("maybe", 0), v.get("qualified", 0), v.get("answered", 0))
        for k, v in rows[:60]) or "(nothing yet - first plan)"


def provider_lines(sup=None, n=40):
    """12-25 (owner: 'prioritise hunting the job types of the providers we have, so they get busy and we earn'): the
    providers his matching may use - written yes first, then page-verified - as plan lines"""
    try:
        import kino_suppliers as KS
        S = sup if sup is not None else (KS.load().get("suppliers") or {})
        rows = [(i, s) for i, s in S.items() if isinstance(s, dict) and KS.usable(s)]
    except Exception:
        return ""
    rows.sort(key=lambda r: (r[1].get("status") != "consented", -float(r[1].get("verified_at") or r[1].get("first") or 0)
                             if str(r[1].get("verified_at") or r[1].get("first") or "").replace(".", "").isdigit() else 0))
    out = []
    for i, s in rows[:n]:
        sv = s.get("services")
        sv = ", ".join(str(x) for x in sv[:4]) if isinstance(sv, list) else str(sv or "")
        cv = s.get("coverage")
        cv = "; ".join(str(x) for x in cv[:2]) if isinstance(cv, list) else str(cv or "")
        out.append("- %s%s: %s (where: %s)" % (i, " [YES]" if s.get("status") == "consented" else "", sv[:160], cv[:120]))
    return "\n".join(out)


def plan_queries(now=None, brain=None, store=None, force=False, providers=None):
    """his model writes the search plan (every PLAN_EVERY_S). Searches that brought qualified leads are kept."""
    now = now or time.time()
    d = _j(store)
    P = d.get("plan") or {}
    if not force and P.get("q") and now - float(P.get("t") or 0) < PLAN_EVERY_S:
        try:
            return replan_partial(now, brain, store, d) or P["q"]
        except Exception as e:                       # a failed partial replan never stops the round: the plan goes on
            _log("REPLAN failed: %s" % str(e)[:200])
            return P["q"]
    n_lo, n_hi = 60, 100
    pl = provider_lines() if providers is None else providers
    cat = _catalog(d)
    res = (brain or _ask)(PLAN_SYS % (_catalogue(), time.strftime("%H:%M", time.gmtime(now)) + awake_line(now),
                                      AD.plan_section(cat, HM.source_yield(d.get("cstats") or {})),
                                      market_lines(d) + _missed_line(store, now),
                                      PROV_PLAN % (pl, round(provider_share(d) * 100)) if pl else "", n_lo, n_hi,
                                      (" - a search for a provider adds its id: {\"platform\":\"bluesky\",\"lang\":\"fr\","
                                       "\"q\":\"...\",\"for\":\"<provider id>\"}") if pl else ""),
                          "Write the plan now.", "sonnet")
    items = _clean_plan(res, cat)
    if len(items) < 10:
        _log("PLAN got no usable answer (%d items) - the old plan or the seed goes on" % len(items))
        if not P.get("q"):
            _mut(lambda dd: dd.update(plan={"t": now - PLAN_EVERY_S + 1800, "q": _seed(), "by": "seed"}), store)
        return (P.get("q") or _seed())
    Q = d.get("qstats") or {}
    keep = [x for x in (P.get("q") or []) if int((Q.get(_qid(x)) or {}).get("qualified", 0)) > 0]
    plan = _clean_plan(keep + items, cat)[:PLAN_MAX]
    _mut(lambda dd: dd.update(plan={"t": now, "q": plan, "by": "model", "sig": AD.signature(cat),
                                     "events": P.get("events") or {}}), store)
    langs = sorted(set(x["lang"] or "?" for x in plan))
    _log("PLAN %d searches, %d languages (%s), %d kept for their results, %d for providers" % (
        len(plan), len(langs), ",".join(langs)[:300], len(keep), sum(1 for x in plan if x.get("for"))))
    return plan


PARTIAL_SYS = (
    "You are Kino, an AI who sells small digital services to anyone in the world. Your services (key: what, price):\n%s\n\n"
    "Your search plan is good except for the sources below, which need NEW searches now (why: %s). Write searches for "
    "THESE sources only, for people who right now want to PAY someone for work - any kind of work, in every language "
    "and region the source serves, the way people there really ask. Now it is %s UTC.\n%s\n\nTHEIR CURRENT SEARCHES "
    "(replaced by yours; do not repeat them):\n%s\n\nAnswer ONLY a JSON array of %d to %d items, each "
    "{\"platform\": one of the ids above, \"lang\", \"q\", the source's own fields, \"reach\": remote|local, \"cat\": "
    "the kind of work in a few plain English words, \"sub\", \"market\": ISO country or ''}.")
PARTIAL_LO, PARTIAL_HI = 6, 24
NEWCAT_SYS = (
    "You are Kino, an AI who sells small digital services to anyone in the world, and an intermediary who finds the right "
    "provider for any kind of work. A GENUINE request just showed kinds of work your search plan has no searches for:\n%s\n\n"
    "Write searches that find MORE people who right now want to pay someone for exactly this kind of work, on the sources "
    "below, in the languages and places where it was asked and where else people ask for it. Now it is %s UTC.\n%s\n\n"
    "Answer ONLY a JSON array of %d to %d items, each {\"platform\": one of the ids above, \"lang\", \"q\", the source's own "
    "fields, \"reach\": remote|local, \"cat\": exactly the kind of work as written above, \"sub\", \"market\": ISO country or ''}.")
NEWCAT_LO, NEWCAT_HI, NEWCAT_MAX = 3, 8, 2


def replan_partial(now, brain=None, store=None, d=None):
    """12-26 d (owner-locked spec P0, expedited safe plan refresh): between full rewrites, a PARTIAL replan of only the
    adapters an event names (kino_adapters.replan_events: newly approved adapter, permission change, sustained zero
    yield). Rate limited (one an hour, the same trigger every 6 h, two adapters at most). Everything else of the plan is
    kept as it is: mandate searches ('for' = provider / HOT work), searches that brought qualified leads, every other
    adapter. Quotas, the yield cap and every gate still apply at selection and ingestion. An adapter the registry turned
    off loses its searches with no model call. -> the new plan, or None (nothing to do: the plan goes on)."""
    d = d if d is not None else _j(store)
    P = d.get("plan") or {}
    cat = _catalog(d)
    on = set(AD.query_ids(cat))
    old_q = P.get("q") or []
    kept_on = [x for x in old_q if x.get("platform") in on]
    if len(kept_on) < len(old_q):                    # turned off by the registry: dropped, fail closed, no model
        gone = sorted(set(x.get("platform") for x in old_q) - on)
        _mut(lambda dd: dd["plan"].update(q=kept_on, sig=AD.signature(cat)), store)
        _log("REPLAN dropped %d searches of adapters now off (%s)" % (len(old_q) - len(kept_on), ",".join(map(str, gone))))
        P = dict(P, q=kept_on)
    Y = HM.source_yield(d.get("cstats") or {})
    evs = AD.replan_events(cat, P, Y, now)
    if not P.get("sig"):
        _mut(lambda dd: dd["plan"].update(sig=AD.signature(cat)), store)
    if not evs:
        nc = _newcat_partial(now, brain, store, d, P, cat, Y)
        if nc is not None:
            return nc
        return P["q"] if len(kept_on) < len(old_q) else None
    tgt = [a for _, a in evs]
    sub = {a: cat[a] for a in tgt}
    Q = d.get("qstats") or {}
    cur = [x for x in P["q"] if x.get("platform") in tgt]
    why = "; ".join("%s: %s" % (a, {"new_adapter": "newly approved, no search yet", "permission": "what it permits changed",
                                    "zero_yield": "no result over its last searches"}[k]) for k, a in evs)
    res = (brain or _ask)(PARTIAL_SYS % (_catalogue(), why, time.strftime("%H:%M", time.gmtime(now)),
                                         AD.plan_section(sub, Y),
                                         "\n".join("- %s: %s" % (x["platform"], x["q"]) for x in cur[:40]) or "(none)",
                                         PARTIAL_LO, PARTIAL_HI), "Write the searches now.", "sonnet")
    new = [x for x in _clean_plan(res, sub)][:PARTIAL_HI]
    ev = dict(P.get("events") or {})
    for k, a in evs:                                 # the trigger is spent even on a bad answer (no retry loop)
        ev["%s|%s" % (k, a)] = {"t": now, "attempts": int((Y.get(a) or {}).get("attempts") or 0)}
    if len(new) < 3:
        _mut(lambda dd: dd["plan"].update(partial_t=now, events=ev, sig=AD.signature(cat)), store)
        _log("REPLAN %s: no usable answer (%d items) - the plan goes on" % (why, len(new)))
        return None
    zero = {a for k, a in evs if k == "zero_yield"}
    stay = [x for x in P["q"] if x.get("platform") not in tgt or x.get("for")
            or int((Q.get(_qid(x)) or {}).get("qualified", 0)) > 0
            or (x.get("platform") in zero and not (Q.get(_qid(x)) or {}).get("last"))]   # zero yield: untried ones stay
    plan = _clean_plan(stay + new, cat)[:PLAN_MAX + PARTIAL_HI]
    _mut(lambda dd: dd["plan"].update(q=plan, partial_t=now, events=ev, sig=AD.signature(cat)), store)
    _log("REPLAN partial (%s): %d searches replaced by %d for %s; %d others kept as they were" % (
        why, len(P["q"]) - len(stay), len(new), ",".join(tgt), len(stay)))
    return plan


def _newcat_partial(now, brain, store, d, P, cat, Y):
    """12-26 (owner: category learning): a category first seen in a genuine request gets its OWN searches, added to the
    plan (nothing replaced), within the same hourly partial-replan limit, NEWCAT_MAX categories a call. -> plan or None"""
    pend = d.get("pending_cats") or {}
    if not pend or now - float(P.get("partial_t") or 0) < AD.REPLAN_MIN_S or not AD.query_ids(cat):
        return None
    cs = sorted(pend, key=lambda c: float(pend[c].get("t") or 0))[:NEWCAT_MAX]
    desc = "\n".join("- %s (sub: %s; asked on %s, market %s, language %s; what they asked: %s)" % (
        c, pend[c].get("sub") or "?", pend[c].get("source"), pend[c].get("market") or "?", pend[c].get("lang") or "?",
        pend[c].get("service") or "?") for c in cs)
    sub = {a: cat[a] for a in AD.query_ids(cat)}
    res = (brain or _ask)(NEWCAT_SYS % (desc, time.strftime("%H:%M", time.gmtime(now)), AD.plan_section(sub, Y),
                                        NEWCAT_LO * len(cs), NEWCAT_HI * len(cs)), "Write the searches now.", "sonnet")
    new = _clean_plan(res, sub)[:NEWCAT_HI * len(cs)]
    ok = {HM.norm(c) for c in cs}
    for x in new:
        if HM.norm(x.get("cat")) not in ok:
            x["cat"] = cs[0] if len(cs) == 1 else x.get("cat")        # one category asked: its searches carry its name
    ev = dict(P.get("events") or {})
    for c in cs:
        ev["new_category|" + c] = {"t": now, "searches": sum(1 for x in new if HM.norm(x.get("cat")) == c)}
    plan = _clean_plan(list(P.get("q") or []) + new, cat)[:PLAN_MAX + PARTIAL_HI + NEWCAT_HI * NEWCAT_MAX]

    def f(dd):
        for c in cs:
            (dd.get("pending_cats") or {}).pop(c, None)             # spent even on a bad answer (no retry loop)
        dd["plan"].update(partial_t=now, events=ev, **({"q": plan} if new else {}))
    _mut(f, store)
    if not new:
        _log("REPLAN new category (%s): no usable answer - the plan goes on" % ",".join(cs))
        return None
    _log("REPLAN new category (%s): %d own searches added (%s); every other search kept" % (
        ",".join(cs), len(new), ", ".join("%s %d" % (c, ev["new_category|" + c]["searches"]) for c in cs)))
    return plan


def awake_line(now):
    """12-25: the plan sees each language's own clock (share of its people awake now), not only UTC"""
    try:
        import kino_geo as G
        xs = sorted(((lg, G.awake(lg, "", now)) for lg in G.LANG), key=lambda x: -x[1])
        hol = G.holidays_today(now)                       # 12-25 b: where people rest today (a local service may be shut)
        hl = ("; public holidays today: %s" % ", ".join("%s %s" % kv for kv in sorted(hol.items())[:30])) if hol else ""
        hok, hwhy = G.holidays_ok()
        if not hok:                                       # 12-25 c: a missing library is said, never read as "no holiday"
            hl = "; public holidays NOT known today (%s)" % hwhy
            _log("HOLIDAYS %s" % hwhy)
        return " (share of speakers awake now, their own clocks: %s%s)" % (
            ", ".join("%s %d%%" % (lg, round(a * 100)) for lg, a in xs), hl)
    except Exception:
        return ""


def _mweight(M, key):
    """attention a market gets: more where leads came from, never zero (1 = untried)"""
    v = M.get(key) or {}
    return (1.0 + 4.0 * float(v.get("qualified", 0)) + 6.0 * float(v.get("answered", 0)) + 0.5 * float(v.get("maybe", 0))) / \
        (1.0 + float(v.get("read", 0)) / 40.0)


def pick_queries(plan, d, now, n=SEARCH_MAX, rnd=None):
    """the searches for this round: never-run ones first, then by market weight x time since last run (rotation)"""
    return pick_round(plan, d, now, n, rnd)[0]


def pick_round(plan, d, now, n=SEARCH_MAX, rnd=None):
    """-> (searches, reserve). 12-26 (adaptive hunt): x the category's own yield; at most HM.CAT_SHARE_MAX of the round per
    labelled category; an exploration floor for the least-tried; the reserve (rank order) is the in-round pivot budget"""
    import random
    rnd = rnd or random.Random(int(now))
    Q, M = d.get("qstats") or {}, d.get("markets") or {}

    def score(it):
        q = Q.get(_qid(it)) or {}
        if not q.get("last"):
            return (1e9 + rnd.random()) * HM.cat_weight(CS, HM.cat_of(it))   # never run first; among them, category yield
        age_h = min(6.0, (now - float(q["last"])) / 3600.0)
        cw = 1.0 if it.get("reach") == "remote" else clock_weight(it.get("lang"), M, it["platform"], now)
        return (_mweight(M, _mkey(it["platform"], it["lang"])) * (0.25 + age_h) * cw * rnd.uniform(0.8, 1.2)
                * HM.cat_weight(CS, HM.cat_of(it)))
    CS = d.get("cstats") or {}
    ranked = sorted(plan, key=lambda it: -score(it))
    # 12-25 (owner): a share of the round hunts for the providers he has; the rest by the usual order. 12-25 b (global PM):
    # the share follows what each lane really yields (provider_share), starting from PROVIDER_SHARE
    al = allocation(d, now)
    d["alloc"] = al
    try:
        _log(alloc_line(al))
    except Exception:
        pass
    k = int(round(n * al["share"]))
    first = [it for it in ranked if it.get("for")][:k]
    chosen, reserve = HM.select(ranked, n, first, CS)
    chosen, reserve, d["src_alloc"] = HM.cap_sources(chosen, reserve, CS, n)   # 12-26 b: budget follows source yield
    k0 = len(chosen)                                      # 12-26 c: each adapter within its own per-round quota
    allk, _ = AD.quota(chosen + reserve, _catalog(d), HM.source_yield(CS))   # (round + pivot); a freed slot goes to the
    # next ranked search. 12-26 d: TED's quota follows its research value / cost (kino_adapters.round_quota)
    chosen, reserve = allk[:k0], allk[k0:]
    if d["src_alloc"]:
        _log("SOURCE CAP %s" % d["src_alloc"])
    return chosen, reserve


SHARE_MIN, SHARE_MAX, SHARE_PRIOR_RUNS = 0.15, 0.65, 40


MATCH_STORE = os.path.join(HERE, "kino_match.json")         # read only: provider fit per lead (tests point it elsewhere)
SPEND_STORE = os.path.join(HERE, "kino_spend_guard.json")   # read only: what the demand searches cost per hour
ALLOC_DAYS = 14                # leads this recent count as the evidence of a lane
ALLOC_PRIOR = {"margin_eur": 10.0, "pay": 0.8, "fit": 0.5, "conv": 0.1}   # used only where the disk has nothing
ALLOC_QUAL = {"confirmed_hot": 1.0, "confirmed_warm": 1.0, "confirmed_open": 1.0, "confirmed_extended": 1.0,
              "uncertain": 0.3}  # how much a judged lead counts as genuine demand; unjudged maybe = MAYBE_Q, the rest 0
MAYBE_Q = 0.1
SEARCH_SRCS = ("demand_bsky", "demand_fedi")   # the leads a lane's own search runs produce (lanes count those runs)
CONV_K = 10.0                  # contacts the prior conversion is worth


def _lead_lane(rec, plan_lane):
    if rec.get("lane") in ("for", "own"):
        return rec["lane"]
    if rec.get("for_provider") or rec.get("mandate_for"):
        return "for"
    return plan_lane.get(rec.get("qid") or "")


def _jload(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def allocation(d, now=None):
    """12-25 c (global PM: 'allocate every round from genuine qualified reachable demand, provider fit, net margin, cost,
    conversion and payment feasibility, with an exploration floor'): the provider lane's share of a round, recomputed
    from what is on disk. Each lead of a lane is worth  quality x reachable x payable x fit x margin x lane conversion;
    a lane's worth is that sum plus its counted maybes, per search run, smoothed by a prior worth SHARE_PRIOR_RUNS runs
    at the owner's 40 %%. Any signal with no data on disk says so in 'nodata' and uses ALLOC_PRIOR. Kept in 15-65 %%."""
    now = float(now or time.time())
    d = d or {}
    L = d.get("lanes") or {}
    plan_lane = {}
    for it in ((d.get("plan") or {}).get("q") or []):
        try:
            plan_lane[_qid(it)] = "for" if it.get("for") else "own"
        except Exception:
            pass
    ms = _jload(MATCH_STORE) or {}
    prof_by_url = {}
    for pid, pr in (ms.get("profiles") or {}).items():
        if pr.get("side") == "demand" and pr.get("url"):
            prof_by_url[pr["url"]] = pid
    fit_of = {}
    for m in (ms.get("matches") or {}).values():
        f = 1.0 if m.get("fit") in ("good", "strong") else 0.6 if m.get("fit") in ("ok", "possible", "fair") else 0.2
        fit_of[m.get("demand")] = max(fit_of.get(m.get("demand"), 0.0), f)
    try:
        import kino_payelig as PE
    except Exception:
        PE = None
    nodata = set()
    if not ms:
        nodata.add("fit(match store)")
    if PE is None:
        nodata.add("pay(kino_payelig)")
    lanes = {}
    unmapped = not_search = 0
    for ln in ("for", "own"):
        lanes[ln] = {"runs": int((L.get(ln) or {}).get("runs", 0)), "maybe_count": int((L.get(ln) or {}).get("maybe", 0)),
                     "leads": 0, "genuine": 0.0, "reachable": 0, "pay_yes": 0, "pay_no": 0, "pay_unknown": 0,
                     "fit_known": 0, "margin_known": 0, "contacted": 0, "replied": 0, "value": 0.0, "maybe_leads": 0}
    rows = []
    for u, r in (d.get("leads") or {}).items():
        try:
            if now - float(r.get("found") or 0) > ALLOC_DAYS * 86400:
                continue
        except Exception:
            continue
        if r.get("src") not in SEARCH_SRCS:          # radar / stream leads are not what a lane's searches found
            not_search += 1
            continue
        ln = _lead_lane(r, plan_lane)
        if ln not in lanes:
            unmapped += 1
            continue
        a = lanes[ln]
        a["leads"] += 1
        if r.get("income_status") == "applied" or r.get("replied"):
            a["contacted"] += 1
        if r.get("replied"):
            a["replied"] += 1
        kl = r.get("klass")
        if r.get("seller"):
            q = 0.0
        elif kl in ALLOC_QUAL:
            q = ALLOC_QUAL[kl]
        elif kl is None and r.get("scan") in ("help", "pay"):
            q = MAYBE_Q
            a["maybe_leads"] += 1
        else:
            q = 0.0
        if r.get("qualified") and q < 1.0 and kl not in ("rejected", "noncommercial") and not r.get("seller"):
            q = 1.0
        if q <= 0:
            continue
        a["genuine"] += q
        reach = 1.0 if (r.get("channel") or r.get("contact")) else 0.3
        a["reachable"] += 1 if reach == 1.0 else 0
        pay = None
        if PE is not None:
            try:
                pay = PE.eligible(r.get("country") or "", "whop")[0]
            except Exception:
                pay = None
        if pay is True:
            a["pay_yes"] += 1
            pv = 1.0
        elif pay is False:
            a["pay_no"] += 1
            pv = 0.0
        else:
            a["pay_unknown"] += 1
            pv = None
        pid = prof_by_url.get(u)
        if pid in fit_of:
            fv = fit_of[pid]
            a["fit_known"] += 1
        elif ln == "own" and r.get("catalogue_eur"):
            fv = 1.0                                   # his own catalogue service - he delivers it himself
            a["fit_known"] += 1
        else:
            fv = None
        try:
            mv = float(r.get("catalogue_eur") or r.get("budget_eur") or 0) or None
        except Exception:
            mv = None
        if mv:
            a["margin_known"] += 1
        rows.append((ln, q, reach, pv, fv, mv))
    for ln, a in lanes.items():
        a["conv"] = round((a["replied"] + ALLOC_PRIOR["conv"] * CONV_K) / (a["contacted"] + CONV_K), 4)
        if not a["contacted"]:
            nodata.add("conv(%s)" % ln)
        if not a["genuine"]:
            nodata.add("demand(%s: no genuine lead in %d days - counted maybes + prior only)" % (ln, ALLOC_DAYS))
    for ln, q, reach, pv, fv, mv in rows:
        a = lanes[ln]
        if pv is None:
            nodata.add("pay(%s: country unknown x%d)" % (ln, a["pay_unknown"]))
        if fv is None:
            nodata.add("fit(%s)" % ln)
        if mv is None:
            nodata.add("margin(%s)" % ln)
        a["value"] += q * reach * (ALLOC_PRIOR["pay"] if pv is None else pv) * (ALLOC_PRIOR["fit"] if fv is None else fv) * \
            (ALLOC_PRIOR["margin_eur"] if mv is None else mv) * a["conv"]
    unit = MAYBE_Q * ALLOC_PRIOR["pay"] * ALLOC_PRIOR["fit"] * ALLOC_PRIOR["margin_eur"] * ALLOC_PRIOR["conv"]
    base = 0.05 * unit                                 # the prior's worth per run, the same for both lanes
    for ln, a in lanes.items():
        extra = max(0, a["maybe_count"] - a["maybe_leads"])    # counted maybes with no lead record left (or tests)
        a["value"] += extra * unit * a["conv"] / ALLOC_PRIOR["conv"]
        a["per_run"] = (a["value"] + base * SHARE_PRIOR_RUNS) / (a["runs"] + SHARE_PRIOR_RUNS)
        a["value"] = round(a["value"], 4)
        a["genuine"] = round(a["genuine"], 2)
    # cost: the spend guard books demand searches as one lane; there is no split by provider/own lane on disk, so the
    # cost per run is the same for both and does not move the share - it is shown so the round's price is visible
    cost = None
    sg = _jload(SPEND_STORE) or {}
    usd = sum(float((v or {}).get("demand") or 0) for k, v in (sg.get("hours") or {}).items()
              if now - float(k) <= 86400) if sg.get("hours") else 0.0
    runs24 = sum(int(x.get("searches") or 0) for x in (d.get("rounds") or []) if isinstance(x, dict)
                 and now - float(x.get("t") or 0) <= 86400)
    if usd and runs24:
        cost = round(usd / runs24, 4)
    else:
        nodata.add("cost(spend guard)")
    yf, yo = lanes["for"]["per_run"], lanes["own"]["per_run"]
    w = (PROVIDER_SHARE * yf) / (PROVIDER_SHARE * yf + (1 - PROVIDER_SHARE) * yo) if (yf + yo) > 0 else PROVIDER_SHARE
    share = round(max(SHARE_MIN, min(SHARE_MAX, w)), 3)
    for a in lanes.values():
        a["per_run"] = round(a["per_run"], 5)
    return {"t": now, "share": share, "raw": round(w, 3), "lanes": lanes, "cost_usd_per_run": cost,
            "unmapped_leads": unmapped, "not_search_leads": not_search, "nodata": sorted(nodata), "prior": dict(ALLOC_PRIOR)}


def provider_share(d, now=None):
    """the part of a round that hunts buyers for his providers - see allocation()"""
    return allocation(d, now)["share"]


def alloc_line(a):
    def one(ln):
        x = a["lanes"][ln]
        return "%s runs=%d leads=%d genuine=%s reach=%d pay=%d/%d/%d(yes/no/unknown) fit=%d margin=%d conv=%s worth/run=%s" % (
            ln, x["runs"], x["leads"], x["genuine"], x["reachable"], x["pay_yes"], x["pay_no"], x["pay_unknown"],
            x["fit_known"], x["margin_known"], x["conv"], x["per_run"])
    return "ALLOC share=%s (raw %s) | %s | %s | cost/run=%s USD (same both lanes) | unmapped=%d not_search=%d | prior for: %s" % (
        a["share"], a["raw"], one("for"), one("own"), a["cost_usd_per_run"], a["unmapped_leads"], a["not_search_leads"],
        ", ".join(a["nodata"]) or "-")


AWAKE_FLOOR = 0.35   # 12-25 (global PM): a market whose people sleep keeps a third of its turn - exploration everywhere
LH_MIN_READ = 30     # posts read in a market at a local hour before what was found there counts more than the clock


def clock_weight(lang, M=None, platform="", now=None):
    """12-25: search where people are awake now (their own clock, DST included); learned per market and local hour once
    enough was read there; unknown geography = neutral 1.0 (never starved)"""
    try:
        import kino_geo as G
        a = G.awake(lang, "", now)
    except Exception:
        return 1.0
    if a is None:
        return 1.0
    w = AWAKE_FLOOR + (1.0 - AWAKE_FLOOR) * a
    try:
        z = G.main_zone(lang, "")
        lh = (((M or {}).get(_mkey(platform, lang)) or {}).get("lh") or {}).get("%02d" % G.local_hour(z, now)) or [0, 0]
        if int(lh[0]) >= LH_MIN_READ:   # observed demand at this local hour beats the prior
            mv = (M or {}).get(_mkey(platform, lang)) or {}
            base = (1.0 + float(mv.get("qualified", 0))) / (1.0 + float(mv.get("read", 0)))
            here = (1.0 + float(lh[1])) / (1.0 + float(lh[0]))
            w *= max(0.5, min(2.0, here / base))
    except Exception:
        pass
    return w


FUNNEL_DAYS = 14


def funnel_add(d, rec, now):
    """12-25 (global PM: country/language/source/hour funnel with an unknown bucket, written every round): durable counts
    by day | source | geography | language | local hour - leads judged 'not a customer' are purged after days, these stay"""
    try:
        import kino_geo as G
        lang, cc = rec.get("lang") or "", rec.get("country") or ""
        z = G.main_zone(lang, cc)
        lh = "%02d" % G.local_hour(z, now) if z else "??"
        g = G.geo_key(lang, cc)
    except Exception:
        lang, lh, g = rec.get("lang") or "", "??", "unknown"
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    F = d.setdefault("funnel", {})
    k = "|".join((str(rec.get("src") or rec.get("where") or "?"), g, str(lang or "?")[:5], lh))
    c = F.setdefault(day, {}).setdefault(k, [0, 0, 0])      # read, maybe, qualified
    c[0] += 1
    c[1] += 1 if rec.get("scan") in ("help", "pay") and not rec.get("seller") else 0
    c[2] += 1 if rec.get("qualified") else 0
    for old in sorted(F)[:-FUNNEL_DAYS]:
        F.pop(old, None)
    return lh


ACQ_DAYS = 14


def acq_add(d, rec, now, lh):
    """12-26 (spec 7: "per source x category x market x language x local hour"): durable daily counts - read, maybe
    (the first reading thinks they ask), genuine (a real buyer), qualified. Kept ACQ_DAYS days; never a person's text."""
    try:
        A = d.setdefault("acq", {})
        day = time.strftime("%Y-%m-%d", time.gmtime(now))
        k = "|".join((HM.norm(rec.get("category")), str(rec.get("where") or rec.get("src") or "?")[:20],
                      str(rec.get("market") or "?")[:12], str(rec.get("lang") or "?")[:5], str(lh or "??")))
        c = A.setdefault(day, {}).setdefault(k, [0, 0, 0, 0])
        genuine = bool((rec.get("ctx") or {}).get("genuine_buyer")) or str(rec.get("klass") or "").startswith("confirmed")
        c[0] += 1
        c[1] += 1 if rec.get("scan") in ("help", "pay") and not rec.get("seller") else 0
        c[2] += 1 if genuine else 0
        c[3] += 1 if rec.get("qualified") else 0
        for old in sorted(A)[:-ACQ_DAYS]:
            A.pop(old, None)
    except Exception:
        pass


def _after_round(DDR, recs, now, store):
    """12-26 (phase 3): copies' provenance onto their first copy; the round's 'no' verdicts into the counterexample book.
    Separate stores, each under its own lock, after the demand store's lock is released (never nested)."""
    if DDR is not None:
        try:
            pv = DDR.commit(recs)
            if pv:
                def g(d):
                    for u, x in pv.items():
                        if u in d["leads"]:
                            d["leads"][u]["provenance"] = x
                            d["leads"][u]["sources"] = sorted(set(y.get("where") or "?" for y in x))
                _mut(g, store)
        except Exception as e:
            _log("DEDUPE commit failed: %s" % str(e)[:150])
    try:
        import kino_counterex as CX
        CX.add(recs, now, None if store is None else str(store) + ".counterex.json")
    except Exception as e:
        _log("COUNTEREX add failed: %s" % str(e)[:150])


# ------------------------------------------------------------------------------------------------ the round
def _replies(p):
    """answers under the post, or None when nobody counted them (12-22 owner: unknown is never zero)"""
    try:
        n = p.get("replies")
        return None if n is None or str(n).strip() == "" else int(n)
    except Exception:
        return None


def _fresh_label(p, now):
    """hot / warm (genuinely fresh, by the ORIGINAL post's time) / warm_ext (the owner's EXTENDED warm: older, checked still
    open lately, 0-2 known answers - measured apart) / day / open; radar leads too old or undated get "old" / "undated" (judged
    and recorded, never fresh). -> (label or None, age seconds)"""
    if not p.get("posted"):
        # 2026-12-22 (owner pt 3): "missing publication time must not be replaced with discovery time"
        return ("undated" if p.get("radar_by") else None), 0
    age = now - float(p.get("posted") or 0)
    if age < -SKEW_S:
        return None, age                                   # 2026-12-22 (gate audit): a date in the future is wrong, never "hot"
    age = max(age, 0)
    if age < HOT_S:
        return "hot", age
    if age < WARM_S:
        return "warm", age
    n = _replies(p)
    seen_open = float(p.get("open_checked_at") or 0)
    if (age < 2 * DAY_S and p.get("open_board") and n is not None and n <= FEW_REPLIES
            and 0 <= now - seen_open <= OPEN_SEEN_S):
        # 2026-12-22 (owner: "posted many hours ago but no comment or one comment - maybe the demand is still valid"; then:
        # unknown count is not zero, few comments alone do not prove it open, measured apart from the fresh ones)
        return "warm_ext", age
    if age < DAY_S and n == 0:
        return "day", age                                  # no one answered it yet (counted, not assumed)
    if p.get("open_board") and (age < OPEN_JOB_S or (age < OPEN_LONG_S and 0 <= now - seen_open <= OPEN_ALIVE_S)):
        return "open", age                                 # a job-board post still open (not closed by its board); 12-23 night
                                                           # (owner pt 4): older but SEEN open lately = still an opportunity
    return ("old" if p.get("radar_by") else None), age


def _to_income(p, v, now):
    """a qualified request -> the ONE lead store (kino_income opps) with the existing money check (_lead_state)"""
    import kino_income as KI
    oid = "demand:" + re.sub(r"[^A-Za-z0-9]+", "_", str(p["url"]))[-90:]
    contact = p.get("contact") or (p.get("who") if p["channel"] in ("bsky_reply", "fedi_reply") else "")
    o = {"id": oid, "src": p["src"], "via": p["where"], "kind": "lead", "title": str(p.get("title") or p["text"])[:200],
         "url": p["url"], "text": str(p["text"])[:2000], "tags": [], "amount": 0, "currency": "EUR", "rail": "to_agree",
         "pay_state": "to_agree", "grade": "", "lane": "agent", "accept": "client", "claims_open": True,
         "posted": p.get("posted"), "expires": None, "first": now, "status": "lead",
         "extra": {"contact": contact, "channel": p["channel"], "author": p.get("who"), "fresh": p.get("fresh"),
                   "level": v.get("level"), "buyer": v.get("buyer"), "service": v.get("service"),
                   "lang": p.get("lang") or "", "country": p.get("country") or "", "currency": p.get("currency") or ""}}
    # 12-19 (owner): three different numbers, never mixed - what THE CUSTOMER said they would pay (budget_stated, their
    # currency), HIS catalogue price, and the expected revenue (cash_ev below, from the price he would really bill)
    try:
        import kino_catalogue as C
        cat = float((C.get(v.get("service")) or {}).get("eur") or 0)
    except Exception:
        cat = 0.0
    try:
        bs = float(v.get("budget_stated") or 0)
    except Exception:
        bs = 0.0
    bc = str(v.get("budget_currency") or "").upper()[:3]
    rate = {"EUR": 1.0, "USD": 0.93, "GBP": 1.17, "CHF": 1.05, "CAD": 0.68, "AUD": 0.61}.get(bc)   # rough, only to cap
    bill = cat
    if bs and rate and cat:
        bill = min(cat, bs * rate)                     # he never bills above what they said they have
    o["extra"].update({"customer_budget": bs or None, "customer_currency": bc if bs else "", "catalogue_eur": cat or None,
                       "intent": v.get("intent"), "can_pay": v.get("can_pay"), "klass": v.get("_klass") or ""})
    lj = {"genuine": True, "fit": "contract", "can_do": bool(v.get("service")), "ai_ok": "unknown",
          "owner_needed": v.get("owner_needed") or "", "minutes": v.get("minutes"), "budget_usd": round(bill * 1.08, 2),
          "bill_basis": "customer_budget" if bill < cat else "catalogue",
          "kind": v.get("service") or "other", "odds": "high" if v.get("can_pay") == "yes" else "medium",
          "why": v.get("why") or ""}
    st, ce = KI._lead_state(o, lj)
    o.update({"lj": lj, "status": st, "work_kind": lj["kind"], "judged": now, "why": str(lj["owner_needed"] or lj["why"])[:200]})
    if ce:
        o["cash_ev"] = ce

    got = [st]

    def f(d):
        ex = d["opps"].get(oid)
        if ex is None:
            d["opps"][oid] = o
            KI._bump(d, "leads_judged")
            if st == "lead_act":
                KI._bump(d, "leads_act")
        elif str(v.get("_klass") or "").startswith("match_") and ex.get("status") in ("lead_owner", "lead_skip") \
                and st not in ("lead_owner", "lead_skip"):
            # 12-23 (owner: initial contact != transaction): he could not do it HIMSELF (an account in a human's name, not his
            # trade) - an introduction to a provider who can is a different offer; the item becomes the match item
            o["first"] = ex.get("first") or now
            o["was"] = {"status": ex.get("status"), "why": ex.get("why"), "at": now}
            d["opps"][oid] = o
            if st == "lead_act":
                KI._bump(d, "leads_act")
        elif v.get("_replace_match") and str(((ex.get("extra") or {}).get("klass")) or "").startswith("match_") \
                and ex.get("status") in ("lead_act", "lead_hold_match", "lead_skip"):
            # 12-23 (owner: "Kino should sell his own capabilities first"): an introduction never sent for a job he delivers
            # himself becomes his own offer (the same person, door and money check)
            o["first"] = ex.get("first") or now
            o["was"] = {"status": ex.get("status"), "why": "queued as an introduction: " + str(ex.get("why") or "")[:150],
                        "at": now}
            d["opps"][oid] = o
            if st == "lead_act":
                KI._bump(d, "leads_act")
        else:
            got[0] = ex.get("status")
    KI._mut(f)
    return oid, got[0], (ce or {}).get("ev_usd")


def hunt(now=None, readers=None, brain=None, store=None, to_income=None, tag="", context=None):
    """one round. readers/brain/store/to_income are for tests (synthetic posts, no network, no model). tag: "stream" when the
    live stream (kino_jetstream) brings its best candidates. 12-19: one round at a time across processes (the search hunt in the
    operations worker, the stream in its own) - the same post is never judged twice at once, never offered twice."""
    if store is None or os.path.abspath(store) == os.path.abspath(STORE):
        with _st().xlock("kino_demand_round", 900):
            return _hunt(now, readers, brain, store, to_income, tag, context)
    return _hunt(now, readers, brain, store, to_income, tag, context)


def _hunt(now=None, readers=None, brain=None, store=None, to_income=None, tag="", context=None):
    now = now or time.time()
    d0 = _j(store)
    start = float(d0.get("start") or 0)
    if not start:
        start = now
        _mut(lambda d: d.setdefault("start", now), store)
    if TEST_H and now - start > TEST_H * 3600:
        return {"stopped": "test over"}
    R = {"t": now, "src": tag or "search", "searches": 0, "read": 0, "errors": 0, "fresh": 0, "cold": 0, "new": 0, "scanned": 0, "maybe": 0,
         "judged": 0, "qualified": 0, "acted": 0, "ctx_checked": 0, "classes": {}, "copies": 0}
    posts = []
    ran = []                                               # (search item, market key) for the stats
    seen = d0.get("seen") or {}
    cells = {}                                             # 12-26: this round, per category|source|market (HM.cell)
    reserve, tok = [], None
    if readers is None:
        try:
            tok = _bsky_tok()
        except Exception as e:
            _log("bsky login: %s" % str(e)[:120])
        try:
            plan = plan_queries(now, brain, store)
        except Exception as e:
            _log("PLAN failed: %s" % str(e)[:150])
            plan = (d0.get("plan") or {}).get("q") or _seed()
        chosen, reserve = pick_round([x for x in plan if tok or x["platform"] != "bluesky"], d0, now)
        R["source_alloc"] = d0.get("src_alloc") or {}
        w1 = max(1, int(round(len(chosen) * HM.WAVE1_SHARE)))
        reserve = chosen[w1:] + reserve                    # wave 2 draws from here (the rest of the round's budget)
        pivot_k = len(chosen) - w1
        readers = [_reader(it, tok) for it in chosen[:w1]]
        if store is None:                                  # 12-26: revalidation worker - overdue evidence fails closed
            try:
                SR.revalidate(now, fetch=SR.http_fetch)    # 12-26 b: and it re-reads the reviewed terms pages
            except Exception as e:
                _log("RECHECK failed (sources stay as they are, overdue ones still refuse): %s" % str(e)[:120])
        _regs = SR.load()
        if SR.may_read("n8n", _regs)[0]:
            readers.append((read_n8n, {"platform": "n8n", "lang": "", "q": "n8n jobs"}))
        if store is None and SR.may_read("ted", _regs)[0] and _ted_due(d0, now):   # live only: tests never call TED
            readers.append((lambda: read_ted(now), {"platform": "ted", "lang": "", "q": "ted tenders",
                                                    "cat": "public tenders", "market": "EU"}))
            _mut(lambda d: d.update(ted={"last": now}), store)
        if store is None and SR.may_read("gb-contracts-finder", _regs)[0] and _cf_due(d0, now):   # live only, as TED
            readers.append((lambda: read_cf(now), {"platform": "gb-contracts-finder", "lang": "en", "q": "uk small tenders",
                                                   "cat": "public tenders", "market": "GB"}))
            _mut(lambda d: d.update(cf={"last": now}), store)
    else:
        pivot_k = 0                                        # given readers (tests, the stream, the radar): one wave, no pivot
    readers = [r if isinstance(r, tuple) else (r, {"platform": "test", "lang": "", "q": "test"}) for r in readers]

    def _wave(rs):
        """read in parallel (bounded pool; a slow source is abandoned at HM.ROUND_READ_S, never blocking the others)"""
        out = HM.run_parallel(rs)
        _regs = SR.load()
        for it, got, err, secs in out:
            R["searches"] += 1
            if it.get("platform") in ("n8n", "ted", "gb-contracts-finder") and store is None:
                try:                                       # the registry learns each reader's health (degraded on repeats)
                    SR.note_read(it["platform"], got is not None, "time_cap" if err == "time_cap" else
                                 ("read_error" if got is None else ""), secs, now)
                except Exception:
                    pass
            if it.get("platform") == "ted" and got is not None:
                _log("TED read %d notices (scoped pilot, research only)" % len(got))
            if it.get("platform") == "gb-contracts-finder" and got is not None:
                _log("CONTRACTS FINDER read %d small / medium service notices (research only)" % len(got))
            ck = HM.cell(HM.cat_of(it), HM.source_of(it), HM.market_of(it))
            c = cells.setdefault(ck, {"attempts": 0, "hits": 0, "fresh": 0, "secs": 0.0, "skips": {}})
            c["attempts"] += 1
            c["secs"] = round(c["secs"] + float(secs or 0), 1)
            if got is None:
                R["errors"] += 1
                why = "time_cap" if err == "time_cap" else "read_error"
                c["skips"][why] = c["skips"].get(why, 0) + 1
                _log("read failed (%s %s): %s" % (it.get("platform"), it.get("q"), str(err)[:150]))
                continue
            keep = []
            for x in got:
                x.setdefault("lang", "")
                x["lang"] = x["lang"] or it.get("lang") or ""
                x["qid"] = _qid(it) if it.get("q") and it.get("platform") in AD.ADAPTERS and \
                    AD.ADAPTERS[it["platform"]]["kind"] == "query" else ""
                x["q_cell"], x["q_cat"], x["q_sub"] = ck, HM.cat_of(it), HM.norm(it.get("sub"))
                x["q_market"], x["q_reach"] = HM.market_of(it), it.get("reach") or ""
                x["q_for"] = it.get("for") or ""          # the provider this search hunted for (lane metadata)
                if _blocked(x):                            # Leboncoin / AlloVoisins: never read, never judged
                    c["skips"]["blocked"] = c["skips"].get("blocked", 0) + 1
                    continue
                _gw = SR.ingest_gate(x, _regs)             # 12-26: source register - may it be read? may it be contacted?
                if _gw:
                    c["skips"]["blocked"] = c["skips"].get("blocked", 0) + 1
                    continue
                keep.append(x)
                if x.get("url") and x["url"] not in seen and _fresh_label(x, now)[0]:
                    c["fresh"] += 1
            c["hits"] += len(keep)
            if not got:
                c["skips"]["zero_hits"] = c["skips"].get("zero_hits", 0) + 1
            posts.extend(keep)
            ran.append((it, len(keep)))
        return out
    w1out = _wave(readers)
    pivot_from = []
    if pivot_k > 0 and reserve:
        # 12-26 (owner/ChatGPT pt 2): a category that gave no fresh post this round hands the rest of the budget to other
        # categories or sources - inside the SAME round, once (bounded: no spinning)
        # 12-26 (Dot fb2656 pt 4): only a source UNIT that failed every attempt is avoided (one Mastodon server, not all)
        slow, _att = HM.failed_keys(w1out)
        more, pivot_from = HM.pivot(reserve, cells, pivot_k, slow)
        if more:
            _wave([_reader(it, tok) for it in more])
        R["pivot"] = len(more) if pivot_from else 0
        R["pivot_from"] = pivot_from
        R["pivot_avoided"] = {k: _att[k] for k in sorted(slow)}
        R["pivot_skipped"] = sum(1 for x in reserve if HM.source_key(x) in slow)
        if pivot_from and len(more) < pivot_k:
            # thin reserve: the pivot could not spend what it was given - a coverage gap, said as one
            R["thin_reserve"] = {"wanted": pivot_k, "found": len(more), "reserve": len(reserve)}
    R["read"] = len(posts)
    uniq, authors = {}, set()
    # 12-26 (spec phase 3 pt 1): one request found through several sources = ONE lead; a copy is never judged nor contacted
    DDR = None
    try:
        import kino_dedupe as DD
        DDR = DD.Round(None if store is None else str(store) + ".dedupe.json", now)
    except Exception as e:
        _log("DEDUPE off this round: %s" % str(e)[:150])
    for p in sorted(posts, key=lambda p: -float(p.get("posted") or 0)):
        if not p.get("url") or p["url"] in seen or p["url"] in uniq:
            if p.get("url") in seen:
                _skip(cells, p, "seen")
            continue
        lab, age = _fresh_label(p, now)
        if not lab:
            R["cold"] += 1
            _skip(cells, p, "stale")
            continue
        if p.get("who") and p["who"] in authors:
            continue                                       # one post per author a round
        if DDR is not None and DDR.dup_of(p):
            R["copies"] += 1                               # its provenance goes onto the first copy (below)
            _skip(cells, p, "duplicate")
            continue
        authors.add(p.get("who"))
        p["fresh"], p["age"] = lab, "%d min old" % (age // 60)
        uniq[p["url"]] = p
    # 12-19: which fresh posts he reads - freshness x his market's results (never only one market: every market keeps weight)
    _M = d0.get("markets") or {}
    _fw = {"hot": 3.0, "warm": 1.5, "warm_ext": 1.2, "open": 1.0, "day": 0.6, "undated": 0.4, "old": 0.3}
    fresh = sorted(uniq.values(), key=lambda p: -(_fw.get(p["fresh"], 1.0) * _mweight(_M, _mkey(p["where"], p.get("lang")))))
    # 12-26 (pt 2): one category never takes the whole reading allowance (HOT posts are never held back by that cap)
    fresh, held = HM.cap_read(fresh, READ_MAX)
    for p in held:
        _skip(cells, p, "read_cap")
    R["read_held"] = len(held)
    R["fresh"] = len(uniq)
    for p in fresh:
        if p["src"] == "demand_n8n" and not p.get("text"):
            _n8n_body(p)
    fresh = [p for p in fresh if str(p.get("text") or "").strip()]
    R["new"] = len(fresh)
    # 12-25 (Dot's review of 25b48351): teammate-verified requests never wait on the cheap read - only the rest is scanned,
    # and a failed scan holds back only the unscanned rest (not marked seen), never the verified ones
    vet = [p for p in fresh if teammate_vetted(p)]
    raw = [p for p in fresh if not teammate_vetted(p)]
    svr = scan(raw, brain) if raw else {}
    if svr is None:                                        # refused / no answer: nothing raw marked seen, next round retries
        _log("ROUND scan got no answer (budget or model) - %d posts wait%s" % (
            len(raw), (", %d teammate-verified go on" % len(vet)) if vet else ""))
        R["note"] = "scan refused"
        _why = _refusal()
        for p in raw:
            _skip(cells, p, _why)
        if not vet:
            _cover(R, cells)
            _mut(lambda d: (d["rounds"].append(R), d.update(rounds=d["rounds"][-800:]), _cstats_add(d, cells, {}, now)), store)
            _log(HM.coverage_line(R))
            _log(HM.source_line((R.get("coverage") or {}).get("by_source"), R.get("source_alloc")))
            try:                                               # 12-26 c: every adapter (query / fixed / intake), one picture
                R["adapters"] = AD.report(_catalog(), (R.get("coverage") or {}).get("by_source"))
                _log(AD.report_line(R["adapters"]))
            except Exception as e:
                _log("ADAPTERS report failed: %s" % str(e)[:120])
            return R
        raw, svr = [], {}
    fresh = vet + raw
    sv = {k + 1: {"level": "teammate_verified"} for k in range(len(vet))}
    sv.update({len(vet) + k: v for k, v in svr.items()})
    R["scanned"] = len(raw)
    maybe = vet + [p for k, p in enumerate(raw) if str((svr.get(k + 1) or {}).get("level")) in ("help", "pay")
                   and not (svr.get(k + 1) or {}).get("seller")]
    R["maybe"] = len(maybe)
    qv = qualify(maybe, brain) if maybe else {}
    recs = {}
    for k, p in enumerate(fresh):
        s = sv.get(k + 1) or {}
        recs[p["url"]] = {"url": p["url"], "src": p["src"], "where": p["where"], "who": p.get("who"), "q": p.get("q"),
                          "text": str(p.get("text") or "")[:600], "posted": p.get("posted"), "found": now, "fresh": p["fresh"], "via": tag or "search",
                          "scan": s.get("level"), "seller": bool(s.get("seller")), "lang": p.get("lang") or "",
                          "qid": p.get("qid") or "", "channel": p.get("channel") or "",
                          "replies": _replies(p), "open_board": bool(p.get("open_board")),
                          "open_checked_at": p.get("open_checked_at"),
                          "contact": p.get("contact") if p.get("channel") == "email" else None,
                          # 12-26 (pt 1): what kind of work, where, how it is reached (the qualifier may name it better below)
                          "category": p.get("q_cat") or "?", "subcategory": p.get("q_sub") or "?", "plan_cat": p.get("q_cat") or "?",
                          "service_reach": p.get("q_reach") or "?", "market": p.get("q_market") or "?", "source": p.get("where") or "?",
                          "cell": p.get("q_cell") or HM.cell("?", p.get("where"), "?"),
                          "search_for": p.get("q_for") or p.get("for_provider") or "",
                          # 12-26 (source register): where it came from, under which permission evidence, how it may be reached
                          "source_id": p.get("source_id") or "", "permission_evidence": p.get("permission_evidence") or "",
                          "source_status": p.get("source_status") or "", "contact_route": p.get("contact_route") or "",
                          "published_at": p.get("posted"), "verified_at": now}
        if p.get("research_only"):
            recs[p["url"]].update(research_only=p["research_only"], contact=None)
        if p.get("deadline"):
            recs[p["url"]]["deadline"] = p["deadline"]
        if p.get("radar_by"):
            recs[p["url"]].update(radar_by=p["radar_by"], radar_url=p.get("radar_url") or p["url"],
                                  radar_evidence=p.get("radar_evidence") or {}, source_check=p.get("source_check") or {},
                                  radar_fp=p.get("radar_fp"))
        if p.get("for_provider"):                          # 12-23 (owner): found FOR a provider - their mandate travels with it
            recs[p["url"]]["for_provider"] = p["for_provider"]
    if qv is None:
        _log("ROUND qualify got no answer - %d maybes kept unjudged" % len(maybe))
        R["note"] = "qualify refused"
        _why = _refusal()
        for p in maybe:
            recs.pop(p["url"], None)                       # judged next round
            _skip(cells, p, _why)
    else:
        judged = []
        for k, p in enumerate(maybe):
            v = qv.get(k + 1)
            if not isinstance(v, dict):
                recs.pop(p["url"], None)
                continue
            R["judged"] += 1
            v["level"] = level_of(v)
            rec = recs[p["url"]]
            try:
                bs = float(v.get("budget_stated") or 0)
            except Exception:
                bs = 0.0
            rec.update({"intent": v.get("intent"), "level": v["level"], "can_pay": v.get("can_pay"), "buyer": v.get("buyer"),
                        "unresolved": v.get("unresolved"), "asks": v.get("asks"), "service": v.get("service"),
                        "why": str(v.get("why") or "")[:200], "owner_needed": v.get("owner_needed") or "",
                        "budget_stated": bs, "budget_currency": str(v.get("budget_currency") or "")[:3].upper() if bs else "",
                        "lang": str(v.get("lang") or p.get("lang") or "")[:5].lower(), "country": str(v.get("country") or "")[:3].upper(),
                        "currency": str(v.get("currency") or "")[:3].upper(),
                        "requirements": [{"need": str(q.get("need") or "")[:160], "you_meet": q.get("you_meet")}
                                         for q in (v.get("requirements") or [])[:8] if isinstance(q, dict)],
                        "prefers": str(v.get("prefers") or "")[:240], "eligible": v.get("eligible")})
            if str(v.get("category") or "").strip():
                rec["category"] = HM.norm(v.get("category"))
            if str(v.get("subcategory") or "").strip():
                rec["subcategory"] = HM.norm(v.get("subcategory"))
            if rec.get("country"):
                rec["market"] = rec["country"]
            try:
                import kino_catalogue as C
                rec["catalogue_eur"] = float((C.get(v.get("service")) or {}).get("eur") or 0) or None
            except Exception:
                rec["catalogue_eur"] = None
            p["lang"], p["country"], p["currency"] = rec["lang"], rec["country"], rec["currency"]
            judged.append((p, v, rec))
        # 12-19 (owner): the ones that could be paying customers get a context check before anything else
        _all = {"genuine_buyer": True, "still_open": True, "contact_ok": True, "open_to_paid": True}
        cand = [(p, v, rec) for p, v, rec in judged
                if classify(v, _all, p["fresh"], p["channel"], p.get("contact"))[0].startswith("confirmed")
                or (p["fresh"] in FAST_LANE and first_contact(v, _all, p["fresh"], p["channel"], p.get("contact"))[0])]
        cv = {}
        if cand:
            cx = [(p, (context or context_of)(p)) for p, v, rec in cand]
            for (p, c), (_, _, rec) in zip(cx, cand):
                rec["ctx_read"] = isinstance(c, dict)
            cv = check_context(cx, brain) or {}
            R["ctx_checked"] = len(cv)
            for k, (p, v, rec) in enumerate(cand):
                c = cv.get(k + 1)
                if isinstance(c, dict):
                    rec["ctx"] = {x: c.get(x) for x in CTX_KEYS}
                    rec["ctx_why"] = str(c.get("why") or "")[:200]
        for p, v, rec in judged:
            kl, why = classify(v, rec.get("ctx"), p["fresh"], p["channel"], p.get("contact"))
            if p.get("cap_uncertain") and kl.startswith("confirmed"):
                kl, why = "uncertain", p["cap_uncertain"]   # 12-19: a fact the source could not confirm is never 'verified'
            rec["klass"], rec["klass_why"] = kl, why
            rec.setdefault("klass_t", time.time())     # 12-23 (owner pt 10): when his assessment was done (stage timing)
            R["classes"][kl] = R["classes"].get(kl, 0) + 1
            ok = kl.startswith("confirmed") or (OUTREACH_UNCERTAIN and kl == "uncertain")
            if not ok and p["fresh"] in FAST_LANE and first_contact(v, rec.get("ctx"), p["fresh"], p["channel"],
                                                                   p.get("contact"))[0] is True:
                # 12-23 (owner): fast lane - a genuine hot/warm request with an unknown budget gets a first conversation
                ok, rec["first_contact"] = True, True
                v["why"] = "BUDGET UNKNOWN - a first, honest conversation: ask what they need and can spend; quote, promise " \
                           "or agree nothing before it is clear. " + str(v.get("why") or "")
            if tag == "radar" and not RADAR_OUTREACH:
                ok = False                                 # a radar lead: his verdict is kept, nobody is contacted
            _cb = SR.contact_block(p, p.get("channel"))
            if _cb:
                # 12-26 (source register): a read-only / unknown-permission source is never a contact route - his verdict
                # is kept for research, the door is emptied (here AND again at sending, kino_match / kino_contact_find)
                ok = False
                rec.update(research_only=_cb, contact_route="research_only", contact=None, channel="")
            if p.get("for_provider"):
                # 12-23 (owner: "whenever Kino is hunting on behalf of an existing provider, he must respect that commercial
                # mandate and never divert their opportunities to himself"): never his own sale - matchmaking, for them only
                ok = False
                rec["mandate_for"] = p["for_provider"]
            rec["qualified"] = bool(ok)                    # qualified = may reach his agenda (kino_friends.first reads it)
            if ok:
                R["qualified"] += 1
                v["_klass"] = kl
                try:
                    oid, st, ev = (to_income or _to_income)(p, v, now)
                    rec.update({"opp": oid, "income_status": st, "ev_usd": ev, "contact": p.get("contact") or p.get("who"),
                                "channel": p["channel"]})
                    if st == "lead_act":
                        R["acted"] += 1
                except Exception as e:
                    rec["income_status"] = "error: %s" % str(e)[:80]
            if kl in ("confirmed_hot", "confirmed_warm", "confirmed_extended", "uncertain"):
                _log("LEAD %s %s %s %s -> %s | %s | %s" % (kl, p["fresh"], v.get("intent"), p["url"], rec.get("income_status", "-"),
                                                       why, rec["why"][:90]))

    def f(d):
        M, Q = d.setdefault("markets", {}), d.setdefault("qstats", {})
        LN, lane_of = d.setdefault("lanes", {}), {}          # 12-25 b: what each lane yields (provider_share reads it)
        for it, n in ran:                                  # 12-19: results by market (platform|language) and by search
            if it.get("platform") in ("bluesky", "mastodon"):
                ln = "for" if it.get("for") else "own"
                lane_of[_qid(it)] = ln
                c = LN.setdefault(ln, {})
                c["runs"] = int(c.get("runs", 0)) + 1
            if it.get("platform") not in ("bluesky", "mastodon", "n8n"):
                continue
            m = M.setdefault(_mkey(it["platform"], it.get("lang")), {})
            m["searches"] = int(m.get("searches", 0)) + 1
            if it["platform"] != "n8n":
                q = Q.setdefault(_qid(it), {})
                q["last"], q["runs"], q["hits"] = now, int(q.get("runs", 0)) + 1, int(q.get("hits", 0)) + n
        for u, rec in recs.items():
            if lane_of.get(rec.get("qid") or ""):
                rec["lane"] = lane_of[rec["qid"]]          # 12-25 c: allocation() reads it later
            m = M.setdefault(_mkey(rec["where"], rec.get("lang")), {})
            m["read"] = int(m.get("read", 0)) + 1
            _lh = funnel_add(d, rec, now)
            acq_add(d, rec, now, _lh)                       # 12-26: category x source x market x language x local hour
            _cell = m.setdefault("lh", {}).setdefault(_lh, [0, 0])      # 12-25: what this market gives at its local hour
            _cell[0] += 1
            _cell[1] += 1 if rec.get("qualified") else 0
            if rec.get("scan") in ("help", "pay") and not rec.get("seller"):
                m["maybe"] = int(m.get("maybe", 0)) + 1
                ln = lane_of.get(rec.get("qid") or "")
                if ln:
                    LN[ln]["maybe"] = int(LN[ln].get("maybe", 0)) + 1
            if rec.get("qualified"):
                m["qualified"] = int(m.get("qualified", 0)) + 1
                if rec.get("qid"):
                    q = Q.setdefault(rec["qid"], {})
                    q["qualified"] = int(q.get("qualified", 0)) + 1
        for u, rec in recs.items():
            d["seen"][u] = now
            prev = d["leads"].get(u) or {}
            if prev:                                       # 12-22 (owner pt 2): judged again in place - one lead, its history kept
                rec["first_found"] = prev.get("first_found") or prev.get("found") or now
                rec["rejudged"] = int(prev.get("rejudged") or 0) + 1
                for k in ("intermediary", "partner_notes"):
                    if prev.get(k) is not None and k not in rec:
                        rec[k] = prev[k]
            d["leads"][u] = rec
        d["seen"] = {u: t for u, t in d["seen"].items() if now - float(t) < SEEN_KEEP_S}
        # 12-19 (the stream reads thousands a day): a post judged NOT a customer is kept only as long as `seen`;
        # qualified leads stay for good (the counts live in markets / rounds)
        d["leads"] = {u: r for u, r in d["leads"].items() if r.get("qualified") or r.get("radar_by") or now - float(r.get("found") or now) < SEEN_KEEP_S}
        _cstats_add(d, cells, recs, now)
        R["new_cats"] = d.pop("_new_cats", [])
        R["learned_cats"] = sorted(k for k, v in (d.get("pending_cats") or {}).items() if v.get("t") == now)
        R["reject_cats"] = sorted(set(d.pop("_reject_cats", [])))
        _cover(R, cells)
        d["rounds"] = (d["rounds"] + [R])[-800:]
    _mut(f, store)
    _after_round(DDR, recs, now, store)
    _log("%s %d searches, %d read, %d fresh, %d new, %d maybe, %d judged, %d qualified, %d to his agenda"
         % ("STREAM ROUND" if tag == "stream" else "ROUND", R["searches"], R["read"], R["fresh"], R["new"], R["maybe"], R["judged"], R["qualified"], R["acted"]))
    _log(HM.coverage_line(R))
    _learned_after(R, now, store)
    _log(HM.source_line((R.get("coverage") or {}).get("by_source"), R.get("source_alloc")))
    try:                                               # 12-26 c: every adapter (query / fixed / intake), one picture
        R["adapters"] = AD.report(_catalog(), (R.get("coverage") or {}).get("by_source"))
        _log(AD.report_line(R["adapters"]))
    except Exception as e:
        _log("ADAPTERS report failed: %s" % str(e)[:120])
    return R


def _learned_after(R, now, store=None):
    """12-26: each newly learned category is logged and handed to the provider scout (candidates only, nobody contacted)"""
    if not R.get("learned_cats"):
        return
    pend = _j(store).get("pending_cats") or {}
    for c in R["learned_cats"]:
        v = pend.get(c) or {}
        _log("NEW CATEGORY %r from a genuine request (%s, market %s): own searches at the next partial replan, provider "
             "scout queued" % (c, v.get("source"), v.get("market") or v.get("lang") or "?"))
        if store is None:
            try:
                import kino_gapscout as GS
                GS.learned(c, v.get("market"), v.get("lang"), v.get("service"), now)
            except Exception as e:
                _log("NEW CATEGORY scout queue failed: %s" % str(e)[:160])


def _reader(it, tok):
    """12-26 c: one reader per query adapter of the catalog"""
    if it["platform"] == "bluesky":
        return (lambda it=it: read_bsky(it["q"], tok, it.get("lang") or "")), it
    if it["platform"] == "ted":
        return (lambda it=it: read_ted(q=it["q"])), it
    return (lambda it=it: read_masto(it.get("host") or "mastodon.social", it["q"])), it


def _blocked(p):
    """12-26 (Dot fb2656 pt 3): fails CLOSED - a block that cannot be checked is a block"""
    try:
        import kino_match as KM
        return bool(KM.source_blocked(p))
    except Exception as e:
        _log("BLOCK CHECK failed (%s) - post skipped" % type(e).__name__)
        return True


def _door_ok(rec):
    """12-26 (Dot fb2656 pt 1): contactable = qualified AND a route the source register permits for THIS channel AND,
    off the platform, nothing read as forbidding it (off_board_ok not False). Mere presence of an address is not enough.
    12-26 (Dot 20111b): off the platform only an EXPLICIT yes for this request counts (off_board_ok is True); a missing,
    null or ambiguous reading is not a permission."""
    ch = rec.get("channel") or ""
    if not rec.get("qualified") or rec.get("research_only") or not (ch or rec.get("contact")):
        return False
    try:
        if SR.contact_block(rec, ch or "email"):
            return False
    except Exception:
        return False
    if ch in SR.NATIVE:
        return True
    return bool(rec.get("contact")) and (rec.get("reach") or {}).get("off_board_ok") is True


def _refusal():
    """a scan/qualify with no answer: the hunt's own money ceiling (budget_cap) or the model (model_fail)"""
    try:
        import kino_spend_guard as SG
        return "budget_cap" if float(SG.headroom("demand_hunt_usd_day")) <= 0.05 else "model_fail"
    except Exception:
        return "model_fail"


def _skip(cells, p, why):
    ck = p.get("q_cell") or HM.cell("?", p.get("where"), "?")
    c = cells.setdefault(ck, {"attempts": 0, "hits": 0, "fresh": 0, "secs": 0.0, "skips": {}})
    c["skips"][why] = c["skips"].get(why, 0) + 1


def _cover(R, cells):
    sk, causes = {}, {}
    for c in cells.values():
        for k, v in (c.get("skips") or {}).items():
            sk[k] = sk.get(k, 0) + v
    for c in cells.values():
        z, why = HM.diagnose(c)
        if why:
            causes[why] = causes.get(why, 0) + 1
    cats = sorted(set(k.split("|")[0] for k in cells))
    R["coverage"] = {"cats": cats, "sources": sorted(set(k.split("|")[1] for k in cells)),
                     "markets": sorted(set(k.split("|")[2] for k in cells)), "pivot": R.get("pivot", 0),
                     "pivot_from": R.get("pivot_from", []), "skips": sk, "read_held": R.get("read_held", 0),
                     "causes": dict(causes, **({"thin_reserve": 1} if R.get("thin_reserve") else {})),
                     "new_cats": R.get("new_cats", []), "reject_cats": R.get("reject_cats", []), "thin_reserve": R.get("thin_reserve"),
                     "pivot_avoided": R.get("pivot_avoided") or {}, "pivot_skipped": R.get("pivot_skipped", 0),
                     "cells": {k: dict({x: c.get(x) for x in ("attempts", "hits", "fresh")},
                                       diag=HM.diagnose(c)) for k, c in list(cells.items())[:80]},
                     # 12-26 b (pt 4/5): this round per SOURCE, and genuine demand on research-only sources apart
                     "by_source": HM.source_yield({k: dict(c, coverage=c.get("hits", 0)) for k, c in cells.items()}),
                     "source_alloc": R.get("source_alloc") or {}}


def _cstats_add(d, cells, recs, now):
    """12-26 (pt 4): durable yield per category x source x market. A zero = no qualified result IN THE TESTED COVERAGE."""
    CS = d.setdefault("cstats", {})
    V = d.setdefault("catvocab", {})                     # 12-26 b: learned categories (words, sources, places), never a gate
    plan_q = {_qid(x): x.get("q") for x in ((d.get("plan") or {}).get("q") or [])}
    for rec in (recs or {}).values():
        if rec.get("klass"):                             # judged by his model
            had = HM.norm(rec.get("category")) in V
            c = HM.learn(V, rec, plan_q.get(rec.get("qid") or "") or rec.get("q") or "", now)   # genuine vs reject apart
            if c and not had:
                d.setdefault("_new_cats", []).append(c)                 # only a GENUINE request makes one (learn)
                src = str(rec.get("where") or rec.get("source") or "?")[:40]
                if (V.get(c) or {}).get("origin") == "evidence" and \
                        (AD.ADAPTERS.get(src) or {}).get("alloc") != "research_value":
                    # a public-tender notice (TED: research value only, a buyer by definition) teaches the vocabulary
                    # but never pulls searches / provider scouts away from people Kino could serve
                    # 12-26 (owner: prove category learning): a kind of work outside the known ones -> its own searches
                    # (partial replan, new_category) and a provider scout (kino_gapscout.learned)
                    d.setdefault("pending_cats", {})[c] = {
                        "t": now, "source": src,
                        "market": str(rec.get("market") or "")[:3], "lang": str(rec.get("lang") or "")[:5],
                        "sub": HM.norm(rec.get("subcategory")), "service": str(rec.get("service") or "")[:120]}
            elif not c and not had and HM.norm(rec.get("category")) != "?":
                d.setdefault("_reject_cats", []).append(HM.norm(rec.get("category")))   # 12-26 Dot: shown as rejects
        ck = rec.get("cell") or HM.cell("?", rec.get("where"), "?")
        cc = cells.get(ck)
        if cc is not None:
            genuine = bool((rec.get("ctx") or {}).get("genuine_buyer")) or str(rec.get("klass") or "").startswith("confirmed")
            cc["genuine"] = cc.get("genuine", 0) + (1 if genuine else 0)
            cc["qualified"] = cc.get("qualified", 0) + (1 if rec.get("qualified") else 0)
            cc["contactable"] = cc.get("contactable", 0) + (1 if _door_ok(rec) else 0)
            cc["genuine_research_only"] = cc.get("genuine_research_only", 0) + (1 if genuine and rec.get("research_only") else 0)
    for ck, c in cells.items():
        HM.bump(CS, ck, attempts=c.get("attempts", 0), hits=c.get("hits", 0), coverage=c.get("hits", 0),
                fresh=c.get("fresh", 0), secs=float(c.get("secs") or 0), skips=c.get("skips") or {}, last=now)
    for rec in (recs or {}).values():
        ck = rec.get("cell") or HM.cell("?", rec.get("where"), "?")
        maybe = rec.get("scan") in ("help", "pay") and not rec.get("seller")
        genuine = bool((rec.get("ctx") or {}).get("genuine_buyer")) or str(rec.get("klass") or "").startswith("confirmed")
        door = _door_ok(dict(rec, qualified=True))         # a permitted route, whatever the verdict (for no_contact below)
        inc = {"judged_read": 1, "maybe": 1 if maybe else 0, "genuine": 1 if genuine else 0,
               "qualified": 1 if rec.get("qualified") else 0, "contactable": 1 if _door_ok(rec) else 0,
               "genuine_research_only": 1 if genuine and rec.get("research_only") else 0,
               "mandate": 1 if rec.get("mandate_for") else 0, "to_agenda": 1 if rec.get("income_status") == "lead_act" else 0}
        if genuine and not door:
            inc["skips"] = {"no_contact": 1}
        HM.bump(CS, ck, **inc)


def asked_lead(url, store=None):
    """(who, where) if `url` is a request his hunt qualified (kino_friends treats it as someone who ASKED), else None"""
    if not url:
        return None
    r = (_j(store)["leads"]).get(url) or {}
    if (r.get("qualified") and (str(r.get("klass") or "").startswith("confirmed") or r.get("first_contact")) and r.get("who")
            and r.get("where") in ("bluesky", "mastodon")):       # 12-19 (owner): uncertain never opens a door
        return r["who"], r["where"]
    if store is None:                                              # 12-22 (owner): a customer his matchmaking found asked too
        try:
            import kino_match as KMt
            return KMt.asked_url(url)
        except Exception:
            pass
    return None


# ------------------------------------------------------------------------------------------------ follow-up (what happened)
def sync(now=None, store=None):
    """what he did with each lead and what came back - read from his own records (nothing sent here):
    a reply under the post = kino_friends 'met' with that url; their answer = an incoming note from that author after it;
    an email lead = kino_income (mailbox) status applied / answered."""
    now = now or time.time()
    try:
        import kino_friends as KFG
        met = {m.get("url"): m for m in (KFG._load().get("met") or [])}
    except Exception:
        met = {}
    try:
        import kino_online as KO
        people = KO._load().get("people") or {}
    except Exception:
        people = {}
    try:
        import kino_income as KI
        opps = KI._j()["opps"]
    except Exception:
        opps = {}

    def f(d):
        for u, r in d["leads"].items():
            if not r.get("qualified"):
                continue
            o = opps.get(r.get("opp") or "") or {}
            if o.get("status"):
                r["income_status"] = o["status"]
            m = met.get(u)
            if m and not r.get("replied"):
                r["replied"], r["reply"] = float(m.get("t") or now), str(m.get("text") or "")[:400]
            if not r.get("replied") and o.get("status") in ("applied", "answered"):
                r["replied"] = float(o.get("applied") or now)
            if r.get("replied") and not r.get("answered"):
                if o.get("status") == "answered":
                    r["answered"] = now
                who = str(r.get("who") or "")
                p = people.get(who) or people.get(who.lstrip("@")) or {}
                got = [x for x in p.get("said") or [] if x.get("dir") == "in" and float(x.get("t") or 0) > r["replied"]]
                if got:
                    r["answered"], r["answer"] = float(got[0]["t"]), str(got[0].get("text") or "")[:400]
            if r.get("answered") and not r.get("answer_counted"):   # 12-19: an answer is the market's best signal
                r["answer_counted"] = True
                m = d.setdefault("markets", {}).setdefault(_mkey(r.get("where"), r.get("lang")), {})
                m["answered"] = int(m.get("answered", 0)) + 1
    _mut(f, store)


def loop(first_delay=300):
    import kino_state as KS

    def go():
        try:
            hunt()
        except Exception as e:
            _log("ROUND failed: %s" % str(e)[:200])
        try:
            sync()
        except Exception as e:
            _log("SYNC failed: %s" % str(e)[:200])
        try:
            import importlib
            import kino_partner_leads as PL                # 12-19: Dot + Muse radar files (private Bridge repo), judged, no outreach
            importlib.reload(PL).round_()                  # 12-22: today's radar rules without a restart (as contact_find)
        except Exception as e:
            _log("RADAR failed: %s" % str(e)[:200])
        try:
            import importlib
            import kino_contact_find as CF                 # 12-19 (owner): find an authorised door for confirmed leads
            CF = importlib.reload(CF)                      # 12-19 eve: always today's contact rules (no stale code between restarts)
            CF.round_()
            CF.release()                                   # 12-19 owner yes: verified-door hot leads -> his agenda, 5/day
        except Exception as e:
            _log("REACH failed: %s" % str(e)[:200])
        try:
            import importlib
            import kino_counterex as CX                    # 12-26 (phase 3): daily audit of first-reading 'no's (one call/day)
            importlib.reload(CX).audit_round()
        except Exception as e:
            _log("COUNTEREX audit failed: %s" % str(e)[:200])
        try:
            import importlib
            import kino_gapscout as GS                     # 12-26 (phase 3): a repeated 'nobody fits' -> provider scout
            importlib.reload(GS).round_()
        except Exception as e:
            _log("GAPSCOUT failed: %s" % str(e)[:200])
        try:
            import importlib
            import kino_coordination as KCo                # 12-19 eve (owner): the Muse / Dot / Kino message loop (Bridge repo)
            importlib.reload(KCo).round_()
        except Exception as e:
            _log("COORD failed: %s" % str(e)[:200])
    KS.periodic("demand", EVERY_S, go, lane="operations", first_delay=first_delay, skip=lambda: os.path.exists(OFF))


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["once"]:
        print(json.dumps(hunt(), indent=1))
        sync()
