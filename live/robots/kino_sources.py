"""
kino_sources.py (2026-12-09, owner point 5: "screening 83 opportunities without finding one qualified assignment indicates
a problem with opportunity quality. Do not spend excessive resources repeatedly examining inactive repositories ...
IssueHunt and BountyHub are useful starting points, but Kino's professional life must not depend on them").

1. Repo liveness cache (kino_repo_live.json, 7 days): a dead repository (archived, or nothing merged in 6 months) is looked
   up ONCE, then every issue of it is set aside without a GitHub call or a brain call. Also learns from the bounty
   qualifier's own facts, so what it already found is never paid for twice.
2. Attention quota: a source that has never produced (kino_calib.attention < 0.5) keeps only a few candidates open per
   day ("parked" otherwise - un-parked later, nothing deleted). Producing sources keep everything.
3. New read-only sources (no sign-up, no application, no money):
   - github: fresh issues labelled "bounty" (last 30 days) in LIVE, established repos (20+ stars, 90+ days old - test
     repos and AI-agent honeypots are young and empty), with an amount stated. Algora-run bounties are skipped (Stripe
     payout - owner rule). The payment method is confirmed with the maintainer before any work ("to_confirm").
   - hn_freelance: the monthly Hacker News "Freelancer? Seeking freelancer?" thread - real people asking for help, with
     their own contact. A LEAD for his sales work (offer by email, his own address), not a bounty.
Every source is described in SOURCE_FACTS (AI policy, payout, account) - the owner list comes from there.
"""
import json
import os
import re
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE_STORE = os.path.join(HERE, "kino_repo_live.json")
LIVE_TTL = 7 * 86400
UA = "KinoIncome/1.0 (+https://kinoverseai.com)"
LOW_ATTENTION = 0.5                 # below this attention weight a source is rationed
LOW_QUOTA = 3                       # open candidates kept per rationed source
MIN_STARS, MIN_AGE_D = 20, 90

# what was found when the source was researched (12-09). "account": what the OWNER must create before Kino may apply.
SOURCE_FACTS = {
    "github": {"url": "https://github.com/search?q=label%3Abounty+is%3Aopen+is%3Aissue",
               "ai": "per repository (CONTRIBUTING / AI policy read by the qualifier before any work)",
               "payout": "set by each maintainer - confirmed before work; PayPal ok, Stripe/Algora skipped, crypto = owner",
               "account": "none new - Kino's GitHub kinoverse26-byte", "fee": "0 (maintainer pays directly)"},
    "hn_freelance": {"url": "https://news.ycombinator.com/submitted?id=jon_north",
                     "ai": "per poster - Kino says openly he is an AI assistant in his first email",
                     "payout": "agreed with the client (register: written yes on the exact offer, PayPal/Whop)",
                     "account": "none - contact by email from his own address", "fee": "0"},
    "issuehunt": {"url": "https://issuehunt.io", "ai": "per repository", "payout": "bank transfer (owner set it up 12-09)",
                  "account": "IssueHunt signed in with GitHub kinoverse26-byte - ready", "fee": "10%"},
    "bountyhub": {"url": "https://www.bountyhub.dev", "ai": "per repository / per poster",
                  "payout": "PayPal (owner: BountyHub payout = PayPal)", "account": "BountyHub login for exclusive claims",
                  "fee": "5%"},
}


def _st():
    return __import__("kino_state")


def _log(line):
    try:
        import kino_income as I
        I._log("SOURCES " + line)
    except Exception:
        pass


def _gh_default(path):
    import kino_bounty as KB
    return KB._gh_or("GET", path)


def _get(url, timeout=30):
    r = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(r, timeout=timeout) as f:
        return json.loads(f.read().decode("utf-8", "replace"))


# ------------------------------------------------------------------------------------------------ repo liveness
def repo_of(o):
    ex = o.get("extra") or {}
    if ex.get("repo"):
        return str(ex["repo"])
    m = re.search(r"github\.com/([^/\s]+/[^/\s#?]+)/(?:issues|pull)/\d+", str(ex.get("github_issue") or o.get("url") or ""))
    return m.group(1) if m else None


def _cache():
    return _st().read(LIVE_STORE, default=dict) or {}


def note_repo(repo, alive, why, stars=None, created=None, t=None):
    row = {"alive": bool(alive), "why": why, "t": t or time.time(), "stars": stars, "created": created}
    _st().update(LIVE_STORE, lambda d: d.__setitem__(repo, row), default=dict)
    return row


def repo_alive(repo, gh=None, now=None, cache=None):
    """-> (alive, why, looked_up). From the cache when fresh (no network); else 2 GitHub reads, then cached for 7 days."""
    now = now or time.time()
    c = (cache if cache is not None else _cache()).get(repo)
    if c and now - float(c.get("t") or 0) < LIVE_TTL:
        return c["alive"], c["why"], False
    gh = gh or _gh_default
    R = gh("/repos/" + repo)
    if not R:
        return True, "not reachable now - not judged", True          # an outage is never a death sentence
    if R.get("archived") or R.get("disabled"):
        note_repo(repo, False, "repository archived", R.get("stargazers_count"), R.get("created_at"), now)
        return False, "repository archived", True
    since = time.strftime("%Y-%m-%d", time.gmtime(now - 180 * 86400))
    s = gh("/search/issues?q=" + urllib.parse.quote("repo:%s is:pr is:merged merged:>%s" % (repo, since)))
    if s is None:
        return True, "merge history not readable now - not judged", True
    if not s.get("total_count"):
        note_repo(repo, False, "nothing merged in 6 months", R.get("stargazers_count"), R.get("created_at"), now)
        return False, "nothing merged in 6 months", True
    note_repo(repo, True, "%d merged in 6 months" % s["total_count"], R.get("stargazers_count"), R.get("created_at"), now)
    return True, "%d merged in 6 months" % s["total_count"], True


# the qualifier's own verdict strings (kino_bounty.qualify) - code output, not people's words
_DEAD_VERDICTS = {"repository archived": "repository archived",
                  "no pull request merged in 6 months - nobody would review it": "nothing merged in 6 months"}


def learn_from_verdicts(opps, now=None):
    """repos the bounty qualifier already found dead go into the cache (no lookup ever again for 7 days)"""
    now = now or time.time()
    n = 0
    have = _cache()
    for o in opps.values():
        b = o.get("bounty") or {}
        why = _DEAD_VERDICTS.get(str(b.get("why") or ""))
        repo = repo_of(o)
        if why and repo and not (have.get(repo) and now - float(have[repo].get("t") or 0) < LIVE_TTL):
            note_repo(repo, False, why, t=float(b.get("checked") or now))
            have[repo] = {"t": float(b.get("checked") or now)}
            n += 1
    return n


CANDIDATE = ("eligible", "needs_rules", "ready_to_apply")


def prefilter(gh=None, max_lookups=15, now=None, attention=None, today=None):
    """before any brain call: (1) issues of dead repos -> 'rejected' (cached), (2) rationed sources -> 'parked' beyond the
    daily quota, parked ones of a source that regained attention -> back to 'eligible'. -> counts"""
    import kino_income as I
    now = now or time.time()
    opps = I._j()["opps"]
    learn_from_verdicts(opps, now)
    cache = _cache()
    verdict, looked = {}, 0
    repos = []
    for o in opps.values():
        if o.get("status") in CANDIDATE and o.get("src") != "hn_freelance":
            r = repo_of(o)
            if r and r not in repos:
                repos.append(r)
    for r in repos:
        fresh = cache.get(r) and now - float(cache[r].get("t") or 0) < LIVE_TTL
        if not fresh and looked >= max_lookups:
            continue                                   # rate limit: the rest next run
        alive, why, did = repo_alive(r, gh=gh, now=now, cache=cache)
        looked += did
        verdict[r] = (alive, why)
    if attention is None:
        try:
            import kino_calib as C
            attention = C.attention(opps)
        except Exception:
            attention = {}
    today = today or time.strftime("%Y-%m-%d", time.gmtime(now))
    out = {"dead": 0, "parked": 0, "unparked": 0, "lookups": looked}

    def f(d):
        kept = {}
        for oid, o in sorted(d["opps"].items(), key=lambda kv: -float(kv[1].get("amount") or 0)):
            r = repo_of(o)
            if o.get("status") in CANDIDATE and r in verdict and not verdict[r][0]:
                o["status"], o["why"] = "rejected", "dead repository (cached): " + verdict[r][1]
                out["dead"] += 1
                continue
            src = o.get("src")
            rationed = attention.get(src, 1.0) < LOW_ATTENTION
            if o.get("status") in CANDIDATE and rationed:
                kept[src] = kept.get(src, 0) + 1
                if kept[src] > LOW_QUOTA:
                    o["status"], o["why"], o["parked"] = "parked", "source rarely produces - waits its turn", today
                    out["parked"] += 1
            elif o.get("status") == "parked" and (not rationed or o.get("parked") != today):
                if rationed and kept.get(src, 0) >= LOW_QUOTA:
                    continue
                o["status"], o["why"] = "eligible", ""
                o.pop("parked", None)
                kept[src] = kept.get(src, 0) + 1
                out["unparked"] += 1
    I._mut(f)
    _log("PREFILTER %s" % out)
    return out


# ------------------------------------------------------------------------------------------------ new sources
_AMOUNT = re.compile(r"(?:\$|USD\s?|US\$)\s?(\d{1,5}(?:[.,]\d{2})?)|(\d{1,5}(?:[.,]\d{2})?)\s?(?:USD|\$)", re.I)


def _amount(*texts):
    for t in texts:
        m = _AMOUNT.search(str(t or ""))
        if m:
            try:
                return float((m.group(1) or m.group(2)).replace(",", "."))
            except Exception:
                pass
    return 0.0


def from_github(gh=None, now=None, days=30, per_repo=3, max_repos=12):
    """fresh 'bounty'-labelled issues in live, established repos, an amount stated, Algora-run ones skipped"""
    now = now or time.time()
    gh = gh or _gh_default
    since = time.strftime("%Y-%m-%d", time.gmtime(now - days * 86400))
    r = gh("/search/issues?per_page=100&sort=created&q=" + urllib.parse.quote(
        "is:issue is:open label:bounty no:assignee created:>%s" % since)) or {}
    by_repo = {}
    for x in r.get("items") or []:
        repo = str(x.get("repository_url") or "").split("/repos/")[-1]
        labels = " ".join(str(l.get("name") or "") for l in x.get("labels") or [])
        body = str(x.get("body") or "")
        if "algora" in (labels + " " + body[:4000]).lower():
            continue                                   # Algora bounty = Stripe payout (owner rule: skip Stripe)
        amt = _amount(labels, x.get("title"), body[:4000])
        if amt <= 0 or not repo:
            continue
        by_repo.setdefault(repo, []).append((x, amt))
    out = []
    cache = _cache()
    for repo in list(by_repo)[:max_repos]:
        alive, why, _ = repo_alive(repo, gh=gh, now=now, cache=cache)
        c = _cache().get(repo) or {}
        if not alive:
            continue
        stars = c.get("stars")
        created = c.get("created")
        try:
            age_d = (now - time.mktime(time.strptime(str(created)[:10], "%Y-%m-%d"))) / 86400 if created else None
        except Exception:
            age_d = None
        if stars is not None and stars < MIN_STARS or age_d is not None and age_d < MIN_AGE_D:
            continue                                   # young or unknown little repos: test beds and honeypots
        for x, amt in by_repo[repo][:per_repo]:
            paypal = "paypal" in str(x.get("body") or "").lower()
            out.append({
                "id": "github:%s#%s" % (repo, x.get("number")), "src": "github", "via": "github",
                "title": str(x.get("title") or "")[:200], "url": str(x.get("html_url") or ""),
                "text": str(x.get("body") or "")[:1500], "tags": [str(l.get("name")) for l in x.get("labels") or []][:10],
                "amount": amt, "currency": "USD", "rail": "paypal" if paypal else "to_confirm", "pay_state": "promised",
                "grade": "", "lane": "agent", "accept": "maintainer", "claims_open": True,
                "posted": str(x.get("created_at") or ""), "expires": None,
                "extra": {"repo": repo, "issue": x.get("number"), "stars": stars, "liveness": why}})
    return out


_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _clean(html):
    t = re.sub(r"<p>", "\n", str(html or ""))
    t = re.sub(r"<[^>]+>", "", t)
    for a, b in (("&#x2F;", "/"), ("&#x27;", "'"), ("&quot;", '"'), ("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">")):
        t = t.replace(a, b)
    return t.strip()


def from_hn_freelance(get=None, now=None, max_age_d=40):
    """the latest monthly 'Freelancer? Seeking freelancer?' thread: posts that ask for a freelancer (the thread's required
    first word says which side a post is on - a format, not a reading of meaning). -> leads with their own contact."""
    get = get or _get
    now = now or time.time()
    s = get("https://hn.algolia.com/api/v1/search_by_date?tags=story&hitsPerPage=5&query=" +
            urllib.parse.quote('"Freelancer? Seeking freelancer?"')) or {}
    th = next((h for h in s.get("hits") or [] if str(h.get("title") or "").startswith("Ask HN: Freelancer? Seeking freelancer?")
               and now - float(h.get("created_at_i") or 0) < max_age_d * 86400), None)
    if not th:
        return []
    item = get("https://hn.algolia.com/api/v1/items/%s" % th["objectID"]) or {}
    out = []
    for c in item.get("children") or []:
        txt = _clean(c.get("text"))
        if not txt.upper().startswith("SEEKING FREELANCER"):
            continue
        em = _EMAIL.findall(txt)
        out.append({
            "id": "hn:%s" % c.get("id"), "src": "hn_freelance", "via": "hn", "kind": "lead",
            "title": txt.split("\n")[0][:200], "url": "https://news.ycombinator.com/item?id=%s" % c.get("id"),
            "text": txt[:2000], "tags": [], "amount": _amount(txt), "currency": "USD", "rail": "to_agree",
            "pay_state": "to_agree", "grade": "", "lane": "agent", "accept": "client", "claims_open": True,
            "posted": str(c.get("created_at") or ""), "expires": None,
            "extra": {"contact": em[0] if em else "", "author": c.get("author"), "thread": th["objectID"]}})
    return out
