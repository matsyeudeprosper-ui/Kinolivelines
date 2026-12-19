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
MASTO_HOSTS_MAX = 8            # fediverse servers read (any server his plan names, checked to be a public Mastodon API)
HOT_S, WARM_S = 3600, 3 * 3600 # under 1 h = hot, under 3 h = warm
DAY_S = 24 * 3600              # 12-19 (first rounds: 354 read, 2 under 3 h): a request under a day old with no answer yet is
                               # still open somewhere in the world - read last, after the hot and warm ones; older = cold
OPEN_JOB_S = 72 * 3600         # a hiring post on a job board that is still OPEN (topic not closed) may be up to 3 days old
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
    """the n8n community Jobs category: its rules ask every hiring post to give an email or a form to apply"""
    out = []
    for t in (_get(N8N_JOBS).get("topic_list") or {}).get("topics") or []:
        if t.get("pinned") or t.get("closed") or t.get("archived"):
            continue
        out.append({"src": "demand_n8n", "where": "n8n", "who": "", "name": "", "text": "", "url":
                    "https://community.n8n.io/t/%s/%s" % (t.get("slug"), t.get("id")), "posted": _ts(t.get("created_at")),
                    "replies": int(t.get("posts_count") or 1) - 1, "q": "n8n jobs", "channel": "email", "tid": t.get("id"),
                    "title": t.get("title") or "", "open_board": True})
    return out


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
    "You are Kino deciding whether a public post is a REAL customer for you right now. Your services (key: what, price):\n%s\n\n"
    "For EACH post answer: level ('advice' | 'help' | 'pay' - read the author's real intent, not keywords); buyer ('person' | "
    "'business' | 'agency' | 'seller' if they sell services themselves); unresolved (true unless the post or its context shows "
    "it is already solved/filled); service (the ONE key above you would deliver, or '' if none fits); budget_eur (stated, else "
    "0); asks (true ONLY if the author is asking others to help, do it or be hired for it - false if they are venting, "
    "wishing aloud, telling a story or only complaining); minutes (your honest time to do it); owner_needed (a contract, a call, an ID, an account in a human's name, a "
    "physical visit - else ''); why (one short line: why this is or is not a customer for you); lang (the post's language, "
    "ISO 639-1); country (ISO 3166 code ONLY if the post or profile clearly shows it, else ''); currency (ISO 4217 they would "
    "pay in if it is clear, else ''). Any country, any language - where they are never makes them more or less of a customer. "
    "Answer ONLY a JSON array: "
    "[{\"i\":1,\"level\":\"\",\"buyer\":\"\",\"asks\":false,\"unresolved\":true,\"service\":\"\",\"budget_eur\":0,\"minutes\":60,"
    "\"owner_needed\":\"\",\"why\":\"\",\"lang\":\"\",\"country\":\"\",\"currency\":\"\"}]")


def _ask(system, user, model):
    """his model, booked to the 'demand' lane (lane_of maps kino_demand:*). None = refused or no answer."""
    import robot_warm as W
    raw = W.ask_text(system, user, model=model, timeout=120, log=LOG, warm=False) or ""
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


def qualify(posts, brain=None):
    """his real judgement (sonnet) on the few that may be asking: -> {i: verdict}"""
    if not posts:
        return {}
    user = "\n\n".join("POST %d (%s, %s, %d replies so far):\n%s" % (k + 1, p["where"], p.get("age", ""), p.get("replies", 0),
                                                                     str(p.get("text") or "")[:1500]) for k, p in enumerate(posts))
    res = (brain or _ask)(QUAL_SYS % _catalogue(), user, "sonnet")
    return {int(v.get("i")): v for v in res or [] if isinstance(v, dict) and str(v.get("i", "")).isdigit()} if res else None


# ------------------------------------------------------------------------------------------------ his search plan (12-19)
PLAN_SYS = (
    "You are Kino, an AI who sells small digital services to anyone in the world. Your services (key: what, price):\n%s\n\n"
    "Write your SEARCH PLAN for finding people who, right now, want to PAY someone (or hire someone) for work like yours. "
    "The whole world is your market: write in every language where people post on these platforms - not only the big ones "
    "- the way people there really ask for paid help (their words, their culture, their usual phrasing; not translations "
    "of English). Now it is %s UTC: put more searches where it is daytime now, and more where your results say leads came "
    "from, but keep some for every region and language. Bluesky: short phrases (2-6 words) its search finds, with the "
    "language code. Mastodon: hashtags people use there to hire or ask for paid help (no '#'), and the public server "
    "where that language is used most (e.g. mastodon.social or a big local server). Avoid phrases that mostly find people "
    "OFFERING services.\n\nYOUR RESULTS SO FAR (market = platform|language: searches, fresh posts read, maybe, qualified, "
    "answered):\n%s\n\nAnswer ONLY a JSON array of %d to %d items: "
    "[{\"platform\":\"bluesky\",\"lang\":\"ja\",\"q\":\"...\"}, {\"platform\":\"mastodon\",\"lang\":\"de\",\"q\":\"tag\","
    "\"host\":\"mastodon.social\"}]")
_HOST = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")   # a host name's shape (safety, not meaning)


def _mkey(platform, lang):
    return "%s|%s" % (platform, (str(lang or "").lower()[:5] or "?"))


def _seed():
    return ([{"platform": "bluesky", "lang": "", "q": q} for q in BSKY_Q] +
            [{"platform": "mastodon", "lang": "en", "q": t, "host": h} for h, t in MASTO])


def _clean_plan(items):
    out, seen, hosts = [], set(), set()
    for x in items or []:
        if not isinstance(x, dict):
            continue
        pf, q, lang = str(x.get("platform") or "").lower(), str(x.get("q") or "").strip().lstrip("#"), str(x.get("lang") or "").lower()[:5]
        if pf not in ("bluesky", "mastodon") or not q or len(q) > 80:
            continue
        it = {"platform": pf, "lang": lang, "q": q}
        if pf == "mastodon":
            h = str(x.get("host") or "mastodon.social").lower().strip()
            if not re.fullmatch(r"\w+", q) or not _HOST.match(h):
                continue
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
    M = d.get("markets") or {}
    rows = sorted(M.items(), key=lambda kv: (-int(kv[1].get("qualified", 0)), -int(kv[1].get("maybe", 0)), -int(kv[1].get("searches", 0))))
    return "\n".join("%s: %d searches, %d read, %d maybe, %d qualified, %d answered" % (
        k, v.get("searches", 0), v.get("read", 0), v.get("maybe", 0), v.get("qualified", 0), v.get("answered", 0))
        for k, v in rows[:60]) or "(nothing yet - first plan)"


def plan_queries(now=None, brain=None, store=None, force=False):
    """his model writes the search plan (every PLAN_EVERY_S). Searches that brought qualified leads are kept."""
    now = now or time.time()
    d = _j(store)
    P = d.get("plan") or {}
    if not force and P.get("q") and now - float(P.get("t") or 0) < PLAN_EVERY_S:
        return P["q"]
    n_lo, n_hi = 60, 100
    res = (brain or _ask)(PLAN_SYS % (_catalogue(), time.strftime("%H:%M", time.gmtime(now)), market_lines(d), n_lo, n_hi),
                          "Write the plan now.", "sonnet")
    items = _clean_plan(res)
    if len(items) < 10:
        _log("PLAN got no usable answer (%d items) - the old plan or the seed goes on" % len(items))
        if not P.get("q"):
            _mut(lambda dd: dd.update(plan={"t": now - PLAN_EVERY_S + 1800, "q": _seed(), "by": "seed"}), store)
        return (P.get("q") or _seed())
    Q = d.get("qstats") or {}
    keep = [x for x in (P.get("q") or []) if int((Q.get(_qid(x)) or {}).get("qualified", 0)) > 0]
    plan = _clean_plan(keep + items)[:PLAN_MAX]
    _mut(lambda dd: dd.update(plan={"t": now, "q": plan, "by": "model"}), store)
    langs = sorted(set(x["lang"] or "?" for x in plan))
    _log("PLAN %d searches, %d languages (%s), %d kept for their results" % (len(plan), len(langs), ",".join(langs)[:300], len(keep)))
    return plan


def _mweight(M, key):
    """attention a market gets: more where leads came from, never zero (1 = untried)"""
    v = M.get(key) or {}
    return (1.0 + 4.0 * float(v.get("qualified", 0)) + 6.0 * float(v.get("answered", 0)) + 0.5 * float(v.get("maybe", 0))) / \
        (1.0 + float(v.get("read", 0)) / 40.0)


def pick_queries(plan, d, now, n=SEARCH_MAX, rnd=None):
    """the searches for this round: never-run ones first, then by market weight x time since last run (rotation)"""
    import random
    rnd = rnd or random.Random(int(now))
    Q, M = d.get("qstats") or {}, d.get("markets") or {}

    def score(it):
        q = Q.get(_qid(it)) or {}
        if not q.get("last"):
            return 1e9 + rnd.random()
        age_h = min(6.0, (now - float(q["last"])) / 3600.0)
        return _mweight(M, _mkey(it["platform"], it["lang"])) * (0.25 + age_h) * rnd.uniform(0.8, 1.2)
    return sorted(plan, key=lambda it: -score(it))[:n]


# ------------------------------------------------------------------------------------------------ the round
def _fresh_label(p, now):
    age = now - float(p.get("posted") or 0)
    if age < 0:
        age = 0
    if age < HOT_S:
        return "hot", age
    if age < WARM_S:
        return "warm", age
    if age < DAY_S and not int(p.get("replies") or 0):
        return "day", age                                  # no one answered it yet
    if p.get("open_board") and age < OPEN_JOB_S:
        return "open", age                                 # a job-board post still open (not closed by its board)
    return None, age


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
    try:
        import kino_catalogue as C
        eur = float(v.get("budget_eur") or 0) or float((C.get(v.get("service")) or {}).get("eur") or 0)
    except Exception:
        eur = float(v.get("budget_eur") or 0)
    lj = {"genuine": True, "fit": "contract", "can_do": bool(v.get("service")), "ai_ok": "unknown",
          "owner_needed": v.get("owner_needed") or "", "minutes": v.get("minutes"), "budget_usd": round(eur * 1.08, 2),
          "kind": v.get("service") or "other", "odds": "high" if v.get("level") == "pay" else "medium",
          "why": v.get("why") or ""}
    st, ce = KI._lead_state(o, lj)
    o.update({"lj": lj, "status": st, "work_kind": lj["kind"], "judged": now, "why": str(lj["owner_needed"] or lj["why"])[:200]})
    if ce:
        o["cash_ev"] = ce

    def f(d):
        if oid not in d["opps"]:
            d["opps"][oid] = o
            KI._bump(d, "leads_judged")
            if st == "lead_act":
                KI._bump(d, "leads_act")
    KI._mut(f)
    return oid, st, (ce or {}).get("ev_usd")


def hunt(now=None, readers=None, brain=None, store=None, to_income=None, tag=""):
    """one round. readers/brain/store/to_income are for tests (synthetic posts, no network, no model). tag: "stream" when the
    live stream (kino_jetstream) brings its best candidates. 12-19: one round at a time across processes (the search hunt in the
    operations worker, the stream in its own) - the same post is never judged twice at once, never offered twice."""
    if store is None or os.path.abspath(store) == os.path.abspath(STORE):
        with _st().xlock("kino_demand_round", 900):
            return _hunt(now, readers, brain, store, to_income, tag)
    return _hunt(now, readers, brain, store, to_income, tag)


def _hunt(now=None, readers=None, brain=None, store=None, to_income=None, tag=""):
    now = now or time.time()
    d0 = _j(store)
    start = float(d0.get("start") or 0)
    if not start:
        start = now
        _mut(lambda d: d.setdefault("start", now), store)
    if TEST_H and now - start > TEST_H * 3600:
        return {"stopped": "test over"}
    R = {"t": now, "src": tag or "search", "searches": 0, "read": 0, "errors": 0, "fresh": 0, "cold": 0, "new": 0, "scanned": 0, "maybe": 0,
         "judged": 0, "qualified": 0, "acted": 0}
    posts = []
    ran = []                                               # (search item, market key) for the stats
    if readers is None:
        tok = None
        try:
            tok = _bsky_tok()
        except Exception as e:
            _log("bsky login: %s" % str(e)[:120])
        try:
            plan = plan_queries(now, brain, store)
        except Exception as e:
            _log("PLAN failed: %s" % str(e)[:150])
            plan = (d0.get("plan") or {}).get("q") or _seed()
        readers = []
        for it in pick_queries([x for x in plan if tok or x["platform"] != "bluesky"], d0, now):
            if it["platform"] == "bluesky":
                fn = (lambda it=it: read_bsky(it["q"], tok, it.get("lang") or ""))
            else:
                fn = (lambda it=it: read_masto(it.get("host") or "mastodon.social", it["q"]))
            readers.append((fn, it))
        readers.append((read_n8n, {"platform": "n8n", "lang": "", "q": "n8n jobs"}))
    for r in readers:
        fn, it = r if isinstance(r, tuple) else (r, {"platform": "test", "lang": "", "q": "test"})
        R["searches"] += 1
        try:
            got = fn()
            for x in got:
                x.setdefault("lang", "")
                x["lang"] = x["lang"] or it.get("lang") or ""
                x["qid"] = _qid(it) if it.get("platform") in ("bluesky", "mastodon") else ""
            posts += got
            ran.append((it, len(got)))
        except Exception as e:
            R["errors"] += 1
            _log("read failed (%s %s): %s" % (it.get("platform"), it.get("q"), str(e)[:150]))
    R["read"] = len(posts)
    seen = d0.get("seen") or {}
    uniq, authors = {}, set()
    for p in sorted(posts, key=lambda p: -float(p.get("posted") or 0)):
        if not p.get("url") or p["url"] in seen or p["url"] in uniq:
            continue
        lab, age = _fresh_label(p, now)
        if not lab:
            R["cold"] += 1
            continue
        if p.get("who") and p["who"] in authors:
            continue                                       # one post per author a round
        authors.add(p.get("who"))
        p["fresh"], p["age"] = lab, "%d min old" % (age // 60)
        uniq[p["url"]] = p
    # 12-19: which fresh posts he reads - freshness x his market's results (never only one market: every market keeps weight)
    _M = d0.get("markets") or {}
    _fw = {"hot": 3.0, "warm": 1.5, "open": 1.0, "day": 0.6}
    fresh = sorted(uniq.values(), key=lambda p: -(_fw.get(p["fresh"], 1.0) * _mweight(_M, _mkey(p["where"], p.get("lang")))))[:READ_MAX]
    R["fresh"] = len(uniq)
    for p in fresh:
        if p["src"] == "demand_n8n" and not p.get("text"):
            _n8n_body(p)
    fresh = [p for p in fresh if str(p.get("text") or "").strip()]
    R["new"] = len(fresh)
    sv = scan(fresh, brain) if fresh else {}
    if sv is None:                                         # refused / no answer: nothing marked seen, next round retries
        _log("ROUND scan got no answer (budget or model) - %d posts wait" % len(fresh))
        R["note"] = "scan refused"
        _mut(lambda d: d["rounds"].append(R) or d.update(rounds=d["rounds"][-800:]), store)
        return R
    R["scanned"] = len(fresh)
    maybe = [p for k, p in enumerate(fresh) if str((sv.get(k + 1) or {}).get("level")) in ("help", "pay")
             and not (sv.get(k + 1) or {}).get("seller")]
    R["maybe"] = len(maybe)
    qv = qualify(maybe, brain) if maybe else {}
    recs = {}
    for k, p in enumerate(fresh):
        s = sv.get(k + 1) or {}
        recs[p["url"]] = {"url": p["url"], "src": p["src"], "where": p["where"], "who": p.get("who"), "q": p.get("q"),
                          "text": str(p.get("text") or "")[:600], "posted": p.get("posted"), "found": now, "fresh": p["fresh"], "via": tag or "search",
                          "scan": s.get("level"), "seller": bool(s.get("seller")), "lang": p.get("lang") or "",
                          "qid": p.get("qid") or ""}
    if qv is None:
        _log("ROUND qualify got no answer - %d maybes kept unjudged" % len(maybe))
        R["note"] = "qualify refused"
        for p in maybe:
            recs.pop(p["url"], None)                       # judged next round
    else:
        for k, p in enumerate(maybe):
            v = qv.get(k + 1)
            if not isinstance(v, dict):
                recs.pop(p["url"], None)
                continue
            R["judged"] += 1
            rec = recs[p["url"]]
            rec.update({"level": v.get("level"), "buyer": v.get("buyer"), "unresolved": v.get("unresolved"), "asks": v.get("asks"),
                        "service": v.get("service"), "why": str(v.get("why") or "")[:200],
                        "owner_needed": v.get("owner_needed") or "", "budget_eur": v.get("budget_eur"),
                        "lang": str(v.get("lang") or p.get("lang") or "")[:5].lower(), "country": str(v.get("country") or "")[:3].upper(),
                        "currency": str(v.get("currency") or "")[:3].upper()})
            p["lang"], p["country"], p["currency"] = rec["lang"], rec["country"], rec["currency"]
            ok = (v.get("level") in ("help", "pay") and v.get("buyer") in ("person", "business", "agency")
                  and v.get("unresolved") is not False and v.get("service")
                  and v.get("asks") is not False)                  # 12-19: a vent is not a request (first stream lead)
            if p["channel"] == "email" and not p.get("contact"):
                ok, rec["why"] = False, ("no email printed in the post - " + rec["why"])[:200]
            rec["qualified"] = bool(ok)
            if ok:
                R["qualified"] += 1
                try:
                    oid, st, ev = (to_income or _to_income)(p, v, now)
                    rec.update({"opp": oid, "income_status": st, "ev_usd": ev, "contact": p.get("contact") or p.get("who"),
                                "channel": p["channel"]})
                    if st == "lead_act":
                        R["acted"] += 1
                except Exception as e:
                    rec["income_status"] = "error: %s" % str(e)[:80]
                _log("LEAD %s %s %s -> %s | %s" % (p["fresh"], v.get("level"), p["url"], rec.get("income_status"), rec["why"][:90]))

    def f(d):
        M, Q = d.setdefault("markets", {}), d.setdefault("qstats", {})
        for it, n in ran:                                  # 12-19: results by market (platform|language) and by search
            if it.get("platform") not in ("bluesky", "mastodon", "n8n"):
                continue
            m = M.setdefault(_mkey(it["platform"], it.get("lang")), {})
            m["searches"] = int(m.get("searches", 0)) + 1
            if it["platform"] != "n8n":
                q = Q.setdefault(_qid(it), {})
                q["last"], q["runs"], q["hits"] = now, int(q.get("runs", 0)) + 1, int(q.get("hits", 0)) + n
        for u, rec in recs.items():
            m = M.setdefault(_mkey(rec["where"], rec.get("lang")), {})
            m["read"] = int(m.get("read", 0)) + 1
            if rec.get("scan") in ("help", "pay") and not rec.get("seller"):
                m["maybe"] = int(m.get("maybe", 0)) + 1
            if rec.get("qualified"):
                m["qualified"] = int(m.get("qualified", 0)) + 1
                if rec.get("qid"):
                    q = Q.setdefault(rec["qid"], {})
                    q["qualified"] = int(q.get("qualified", 0)) + 1
        for u, rec in recs.items():
            d["seen"][u] = now
            d["leads"][u] = rec
        d["seen"] = {u: t for u, t in d["seen"].items() if now - float(t) < SEEN_KEEP_S}
        # 12-19 (the stream reads thousands a day): a post judged NOT a customer is kept only as long as `seen`;
        # qualified leads stay for good (the counts live in markets / rounds)
        d["leads"] = {u: r for u, r in d["leads"].items() if r.get("qualified") or now - float(r.get("found") or now) < SEEN_KEEP_S}
        d["rounds"] = (d["rounds"] + [R])[-800:]
    _mut(f, store)
    _log("%s %d searches, %d read, %d fresh, %d new, %d maybe, %d judged, %d qualified, %d to his agenda"
         % ("STREAM ROUND" if tag == "stream" else "ROUND", R["searches"], R["read"], R["fresh"], R["new"], R["maybe"], R["judged"], R["qualified"], R["acted"]))
    return R


def asked_lead(url, store=None):
    """(who, where) if `url` is a request his hunt qualified (kino_friends treats it as someone who ASKED), else None"""
    if not url:
        return None
    r = (_j(store)["leads"]).get(url) or {}
    if r.get("qualified") and r.get("who") and r.get("where") in ("bluesky", "mastodon"):
        return r["who"], r["where"]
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
    KS.periodic("demand", EVERY_S, go, lane="operations", first_delay=first_delay, skip=lambda: os.path.exists(OFF))


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["once"]:
        print(json.dumps(hunt(), indent=1))
        sync()
