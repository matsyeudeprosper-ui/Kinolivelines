"""kino_100k.py - Project 100K as a continuous RESEARCH engine (2026-12-07).

Owner 12-07 (answer in the session): "Yes, search only" - Kino may find and check businesses from public information and
store them. NOBODY is contacted: this module has no way to send anything, and it never sets cleared_to_contact. Outreach
needs a separate owner approval (BUSINESS_HUNT_PAUSED.flag stays; that flag still blocks every contact path).

One run (operations worker, every 6 h, behind the research permission file and the background pause):
  1. tidy     - one record per business (same website domain or same email = duplicate), opt-outs and businesses already
                in Kino's sales list are marked and left out of the research queue.
  2. recheck  - the records checked longest ago: is the website still up? two failures in a row = "site down".
  3. discover - his judgement picks two searches where coverage is thin (country x sector) and reads the public results;
                a new business is kept only if its website is one of the search results (never an invented link).
Store: robots/kino_100k.json (ChatGPT's workbook import; the human columns stay as they were, the engine adds its own).
"""
import json
import os
import re
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_100k.json")
LOG = os.path.join(HERE, "kino_100k.log")
RESEARCH_OK = os.path.join(HERE, "HUNT_RESEARCH_OK.flag")      # owner's search-only permission; delete = engine stops
HUNT_PAUSE = os.path.join(HERE, "BUSINESS_HUNT_PAUSED.flag")   # still blocks all contact - not this module's concern
RECHECK_N = 12
OUT_STAGES = ("Skip", "Exclude")


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _mut(fn):
    import kino_state as KS
    box = {}

    def f(d):
        box["r"] = fn(d)
    KS.update(STORE, f, default=lambda: {"items": {}, "runs": []})
    return box.get("r")


def _j():
    import kino_state as KS
    return KS.read(STORE, {"items": {}, "runs": []}) or {"items": {}, "runs": []}


def domain(url):
    u = str(url or "").strip().lower()
    if not u:
        return ""
    if "://" not in u:
        u = "http://" + u
    h = urllib.parse.urlparse(u).netloc.split("@")[-1].split(":")[0]
    return h[4:] if h.startswith("www.") else h


# hosted-site platforms: many businesses share the domain, so the business is the sub-domain or the page, not the host
SHARED = ("eatbu.com", "wixsite.com", "business.site", "pagesjaunes.fr", "facebook.com", "instagram.com", "linktr.ee",
          "planity.com", "treatwell.fr", "google.com", "netlify.app", "pages.dev", "square.site", "godaddysites.com")


def biz_key(url):
    u = str(url or "").strip().lower()
    d = domain(u)
    if any(d == s or d.endswith("." + s) for s in SHARED):
        if d in SHARED:                                        # e.g. facebook.com/page -> host + first path part
            p = urllib.parse.urlparse(u if "://" in u else "http://" + u).path.strip("/").split("/")
            return d + "/" + (p[0] if p and p[0] else "")
        return d
    return d


def email_of(channel):
    m = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", str(channel or ""))
    return m.group(0).lower() if m else ""


def _crm():
    """addresses and websites already in Kino's sales list"""
    try:
        import kino_sales as S
        items = json.load(open(S.STORE, encoding="utf-8")).get("items") or []
        items = items.values() if isinstance(items, dict) else items
        return ({biz_key(p.get("url")) for p in items if p.get("url")} - {""},
                {str(p.get("email") or "").lower() for p in items if p.get("email")} - {""})
    except Exception:
        return set(), set()


def _opted(addr):
    try:
        return bool(addr) and __import__("kino_sales").opted_out(addr)
    except Exception:
        return False


def tidy(d, crm=None, opted=None):
    """dedup + opt-outs + already-in-CRM; returns counts. Human columns are not rewritten except in_kino_crm (a fact)."""
    sites, mails = crm if crm is not None else _crm()
    opted = opted or _opted
    seen_site, seen_mail = {}, {}
    c = {"dup": 0, "opted": 0, "crm": 0}
    for k in sorted(d["items"]):
        it = d["items"][k]
        bk, em = biz_key(it.get("site")), email_of(it.get("channel"))
        first = (bk and seen_site.get(bk)) or (em and seen_mail.get(em))
        if first and first != k:
            it["dup_of"] = first
            c["dup"] += 1
        else:
            it.pop("dup_of", None)
            if bk:
                seen_site.setdefault(bk, k)
            if em:
                seen_mail.setdefault(em, k)
        it["opted_out"] = bool(em and opted(em))
        c["opted"] += it["opted_out"]
        incrm = bool((bk and bk in sites) or (em and em in mails))
        it["in_kino_crm"] = incrm or bool(it.get("in_kino_crm") and it.get("found_by") != "kino")
        c["crm"] += it["in_kino_crm"]
        if it.get("found_by") == "kino":
            it["cleared_to_contact"] = False                   # the engine never clears anyone
        it["research"] = ("duplicate" if it.get("dup_of") else "excluded" if it["opted_out"] or it.get("stage") in OUT_STAGES
                          else "site_down" if it.get("fails", 0) >= 2 else "in_crm" if it["in_kino_crm"] else
                          "qualified" if it.get("site_ok") and it.get("opportunity") else "candidate")
    return c


def _alive(url, get=None):
    if get is None:
        import kino_web
        get = lambda u: kino_web._get(u, timeout=15, cap=200_000)
    try:
        h, ct = get(url)
        return bool(h) and len(h) > 200
    except Exception:
        return False


def recheck(n=RECHECK_N, get=None, now=None):
    """the n records checked longest ago (not duplicates/excluded): is the site up?"""
    now = now or time.time()
    d = _j()
    order = sorted((k for k, it in d["items"].items() if it.get("site") and it.get("research") not in ("duplicate", "excluded")),
                   key=lambda k: d["items"][k].get("site_t", 0))[:n]
    res = {k: _alive(d["items"][k]["site"], get) for k in order}     # network outside the store lock

    def f(d):
        for k, ok in res.items():
            it = d["items"].get(k)
            if not it:
                continue
            it["site_ok"], it["site_t"] = ok, now
            it["fails"] = 0 if ok else it.get("fails", 0) + 1
            if ok:
                it["checked"] = time.strftime("%Y-%m-%d", time.gmtime(now))
    _mut(f)
    return {"checked": len(res), "down": sum(not v for v in res.values())}


QUERY_SYS = (
    "You help Kino research small local businesses that could use a better simple website (menu, booking, prices, photos). "
    "RESEARCH ONLY: nobody will be contacted. Given how many businesses are already listed per country and sector, propose "
    "2 short web search queries, in the local language, for one thin country x sector pair each, that would return the "
    "businesses' own pages (not directories or lists of agencies). Answer ONLY JSON: {\"queries\": [\"...\", \"...\"]}")

QUAL_SYS = (
    "You read public web search results for Kino's business research (nobody is contacted). Keep only results that are ONE "
    "small local business's own page (not a directory, chain, agency, article or list). For each kept result give what the "
    "result itself shows - never guess: name, country, city, sector, and the most visible website gap you can see from the "
    "result (e.g. no online menu, no booking, only a social page); leave a field empty if the result does not show it. "
    "Answer ONLY JSON: {\"items\": [{\"i\": 0, \"name\": \"\", \"country\": \"\", \"city\": \"\", \"sector\": \"\", "
    "\"gap\": \"\"}]}")


def _brain(system, user):
    import robot_warm as W
    raw = W.ask_text(system, user, model="sonnet", timeout=120, log=LOG, warm=False) or ""
    m = re.search(r"\{.*\}", raw, re.S)
    return json.loads(m.group(0)) if m else None


def discover(brain=None, search=None, queries=None, now=None):
    """two searches where coverage is thin; a new record only when its site is a search result; returns counts"""
    brain = brain or _brain
    if search is None:
        import kino_web
        search = kino_web.search
    now = now or time.time()
    d = _j()
    if not queries:
        cov = {}
        for it in d["items"].values():
            p = "%s / %s" % (it.get("country") or "?", it.get("sector") or "?")
            cov[p] = cov.get(p, 0) + 1
        past = [r.get("queries") for r in d.get("runs", [])[-6:] if r.get("queries")]
        try:
            queries = (brain(QUERY_SYS, "LISTED: " + json.dumps(sorted(cov.items(), key=lambda x: x[1])[:40], ensure_ascii=False)
                             + "\nRECENT SEARCHES (do not repeat): " + json.dumps(past, ensure_ascii=False)) or {}).get("queries") or []
        except Exception as e:
            _log("QUERY brain failed %s" % type(e).__name__)
            queries = []
    queries = [str(q)[:160] for q in queries][:2]
    rows = []
    for q in queries:
        try:
            rows += [dict(r, q=q) for r in (search(q, 8) or [])]
        except Exception as e:
            _log("SEARCH failed %s" % type(e).__name__)
    if not rows:
        return {"queries": queries, "results": 0, "new": 0}
    listing = "\n".join("%d. %s | %s | %s" % (i, r.get("title", "")[:120], r.get("url", ""), r.get("snippet", "")[:240])
                        for i, r in enumerate(rows[:16]))
    try:
        j = brain(QUAL_SYS, listing) or {}
    except Exception as e:
        _log("QUAL brain failed %s" % type(e).__name__)
        return {"queries": queries, "results": len(rows), "new": 0}
    found = []
    for x in j.get("items") or []:
        try:
            r = rows[int(x.get("i"))]
        except Exception:
            continue
        url = str(r.get("url") or "")
        if not url.startswith("http") or not str(x.get("name") or "").strip():
            continue                                            # the site is the search result itself: never an invented link
        found.append({"name": str(x["name"])[:120], "country": str(x.get("country") or "")[:40],
                      "city": str(x.get("city") or "")[:60], "sector": str(x.get("sector") or "")[:60], "site": url,
                      "channel": "", "opportunity": str(x.get("gap") or "")[:200], "stage": "Review",
                      "activity": "found by Kino's research; not independently confirmed",
                      "evidence": url + " (search: " + r["q"] + ")", "checked": time.strftime("%Y-%m-%d", time.gmtime(now)),
                      "cleared_to_contact": False, "in_kino_crm": False, "found_by": "kino", "found_t": now})

    def f(d):
        have = {biz_key(it.get("site")) for it in d["items"].values()} - {""}
        n = 0
        for it in found:
            bk = biz_key(it["site"])
            if bk in have:
                continue
            have.add(bk)
            nums = [int(k.split("-")[1]) for k in d["items"] if re.match(r"K-\d+$", k)] or [0]
            d["items"]["K-%06d" % (max(nums) + 1)] = it
            n += 1
        return n
    n = _mut(f)
    return {"queries": queries, "results": len(rows), "new": n}


def may_run():
    if not os.path.exists(RESEARCH_OK):
        return False, "no research permission"
    try:
        if __import__("robot_warm").bg_paused():
            return False, "background paused"
    except Exception:
        pass
    return True, ""


def run(brain=None, search=None, get=None):
    ok, why = may_run()
    if not ok:
        _log("SKIP " + why)
        return {"skipped": why}
    t0 = time.time()
    c = _mut(lambda d: tidy(d))
    r = recheck(get=get)
    disc = discover(brain=brain, search=search)
    c2 = _mut(lambda d: tidy(d))
    rep = {"t": t0, "tidy": c2, "recheck": r, "queries": disc.get("queries"), "results": disc.get("results"),
           "new": disc.get("new"), "secs": round(time.time() - t0)}
    _mut(lambda d: d.__setitem__("runs", (d.get("runs") or [])[-199:] + [rep]))
    _log("RUN %s" % json.dumps(rep, ensure_ascii=False)[:600])
    return rep


def summary():
    d = _j()
    by = {}
    for it in d["items"].values():
        by[it.get("research") or "unchecked"] = by.get(it.get("research") or "unchecked", 0) + 1
    return {"total": len(d["items"]), "by": by, "found_by_kino": sum(it.get("found_by") == "kino" for it in d["items"].values()),
            "last_run": (d.get("runs") or [{}])[-1]}


def loop(every_h=6, first_delay=1200):
    """operations worker (the app only if that worker is down); one run per period across processes"""
    import kino_state as KS

    def go():
        try:
            run()
        except Exception as e:
            _log("LOOP failed %s" % str(e)[:200])
    KS.periodic("100k", every_h * 3600, go, lane="operations", first_delay=first_delay, skip=lambda: not may_run()[0])
