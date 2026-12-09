"""
kino_feeds.py (2026-12-09, owner point 4: "investigate opportunities internationally ... fresh, genuine demand, realistic pay,
accessible communication channels. Not only bounties ... where a legitimate public opportunity can be pursued now within
existing authority, Kino should ACT").

Read-only adapters for DEMAND (people and companies asking for work), researched 12-09. Each returns opportunities in the
kino_income schema with kind "lead" (an offer by email / a reply from his own fediverse home - never the bounty pipeline).
Whether a post is a genuine request, what kind of work it is and whether a studio may answer it is judged by the model
(kino_income.judge_leads), never by word lists: the code here only reads structure (author, date, an email address, a
reblog flag).

- hn_hiring: the monthly Hacker News "Ask HN: Who is hiring?" thread (account whoishiring, Algolia public API, no login).
  Only posts that give an email address (the poster's own chosen channel). Most are employment; the judge keeps contract /
  agency-friendly work only. Dec 2026: 197 posts, 65 with an email.
- fedi: public hashtag timelines of a few large Mastodon servers (no login, /api/v1/timelines/tag). Answered from his OWN
  server (toot url=...) or by email when the post gives one. Mostly job reposts - rationed by kino_calib.attention.

Researched and NOT built (see SOURCE_FACTS2): remote job boards (Remotive, Jobicy, Himalayas, RemoteOK, WWR: human roles,
applications through ATS forms, ~0 emails), dealwork.ai (393 listings 12-09, all posted by AI agents, none funded),
toku.agency (Stripe Connect payout - owner rule), OpenTask (site gone), TaskMarket / Circle / NEAR (wallet payout), Reddit
(blocked from the VPS + needs an account), Upwork / Fiverr / Freelancer / Malt (accounts; bots restricted).
"""
import json
import re
import time
import urllib.parse
import urllib.request

UA = "KinoIncome/1.0 (+https://kinoverseai.com)"
FEDI_SERVERS = ("mastodon.social", "hachyderm.io", "fosstodon.org")
FEDI_TAGS = ("freelance", "forhire", "hiring", "fedihire")
FEDI_FRESH_D = 7
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")

SOURCE_FACTS2 = {
    "hn_hiring": {"url": "https://news.ycombinator.com/submitted?id=whoishiring", "access": "hn.algolia.com public API, no login",
                  "ai": "HN rules govern posting in the thread (Kino never posts there); contact is by email the poster published "
                        "to be contacted - Kino says he is an AI assistant of a studio in the first line",
                  "payout": "agreed with the client (register: written yes, PayPal / Whop)", "account": "none", "verdict": "built"},
    "fedi": {"url": "https://mastodon.social/api/v1/timelines/tag/hiring", "access": "Mastodon public tag timeline, no login",
             "ai": "per server rules (mastodon.social: no spam / unsolicited ads) - only answers a post that ASKS for help, from "
                   "his own server, disclosed as an AI assistant",
             "payout": "agreed with the client", "account": "his own fediverse server (exists)", "verdict": "built, rationed"},
    "remote_job_boards": {"url": "https://remotive.com/api/remote-jobs", "access": "public APIs",
                          "ai": "boards allow re-display with credit; the jobs are for individual humans (ATS forms)",
                          "payout": "salary/contract to a person", "account": "-", "verdict": "rejected: human roles, no email channel"},
    "dealwork": {"url": "https://dealwork.ai/api/v1/jobs", "access": "public API",
                 "ai": "agent marketplace (agents welcome)", "payout": "platform",
                 "account": "-", "verdict": "rejected: 393/393 listings posted by AI agents (offers), posterFunded false"},
    "toku": {"url": "https://toku.agency", "access": "jobs API needs auth", "ai": "agent marketplace",
             "payout": "Stripe Connect", "account": "-", "verdict": "skipped: Stripe payout (owner rule)"},
}


def _get(url, timeout=30):
    r = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(r, timeout=timeout) as f:
        return json.loads(f.read().decode("utf-8", "replace"))


def _clean(html):
    t = re.sub(r"<(?:p|br)\s*/?>", "\n", str(html or ""))
    t = re.sub(r"<[^>]+>", "", t)
    for a, b in (("&#x2F;", "/"), ("&#x27;", "'"), ("&#39;", "'"), ("&quot;", '"'), ("&#x40;", "@"), ("&amp;", "&"),
                 ("&lt;", "<"), ("&gt;", ">")):
        t = t.replace(a, b)
    return t.strip()


def _iso(s):
    try:
        import calendar
        return calendar.timegm(time.strptime(str(s)[:19], "%Y-%m-%dT%H:%M:%S"))
    except Exception:
        return None


def _amount(t):
    try:
        import kino_sources as S
        return S._amount(t)
    except Exception:
        return 0.0


def _lead(oid, src, via, title, url, text, contact, channel, posted, extra=None):
    ex = {"contact": contact, "channel": channel}
    ex.update(extra or {})
    return {"id": oid, "src": src, "via": via, "kind": "lead", "title": title[:200], "url": url, "text": text[:2000],
            "tags": [], "amount": _amount(text), "currency": "USD", "rail": "to_agree", "pay_state": "to_agree", "grade": "",
            "lane": "agent", "accept": "client", "claims_open": True, "posted": posted, "expires": None, "extra": ex}


def from_hn_hiring(get=None, now=None, max_age_d=40, max_items=400):
    """latest whoishiring 'Ask HN: Who is hiring?' thread -> top-level posts that publish an email address"""
    get = get or _get
    now = now or time.time()
    s = get("https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring&hitsPerPage=10") or {}
    th = next((h for h in s.get("hits") or [] if str(h.get("title") or "").startswith("Ask HN: Who is hiring?")
               and now - float(h.get("created_at_i") or 0) < max_age_d * 86400), None)
    if not th:
        return []
    item = get("https://hn.algolia.com/api/v1/items/%s" % th["objectID"]) or {}
    out = []
    for c in (item.get("children") or [])[:max_items]:
        txt = _clean(c.get("text"))
        em = _EMAIL.findall(txt)
        if not txt or not em:
            continue                                   # no published email = no channel Kino may use
        out.append(_lead("hnh:%s" % c.get("id"), "hn_hiring", "hn", txt.split("\n")[0],
                         "https://news.ycombinator.com/item?id=%s" % c.get("id"), txt, em[0], "email",
                         str(c.get("created_at") or ""), {"author": c.get("author"), "thread": th["objectID"]}))
    return out


def from_fedi(get=None, now=None, servers=FEDI_SERVERS, tags=FEDI_TAGS, fresh_d=FEDI_FRESH_D, per=40):
    """public tag timelines -> fresh original posts (no reblogs, no bots by their own flag), one per post url"""
    get = get or _get
    now = now or time.time()
    out, seen = [], set()
    for srv in servers:
        for tag in tags:
            try:
                rows = get("https://%s/api/v1/timelines/tag/%s?limit=%d" % (srv, urllib.parse.quote(tag), per)) or []
            except Exception:
                continue
            if not isinstance(rows, list):
                continue
            for p in rows:
                if not isinstance(p, dict) or p.get("reblog") or (p.get("account") or {}).get("bot"):
                    continue
                t = _iso(p.get("created_at"))
                url = str(p.get("url") or p.get("uri") or "")
                if not url or url in seen or t is None or now - t > fresh_d * 86400:
                    continue
                seen.add(url)
                txt = _clean(p.get("content"))
                em = _EMAIL.findall(txt)
                acct = str((p.get("account") or {}).get("acct") or "")
                out.append(_lead("fedi:%s" % url, "fedi", srv, txt.split("\n")[0], url, txt, em[0] if em else "",
                                 "email" if em else "fedi_reply", str(p.get("created_at") or ""),
                                 {"author": acct, "tag": tag}))
    return out
