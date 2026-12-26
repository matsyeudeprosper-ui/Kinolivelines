"""test_source_check.py - kino_source_check + kino_partner_leads.round_ offline (2026-12-19): synthetic radar files and
synthetic web pages served by a fake opener (no network, no git push, no model, no live store, no live lock).
Checks the owner's points: independent check at the source (request, date, open, contact), radar evidence kept apart,
any site without its own integration, robots.txt obeyed, an unreadable source NEVER verified, one ledger, no outreach."""
import json
import os
import sys
import tempfile
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots"))
__import__("kino_source_registry").__dict__.update(STORE=__import__("os").path.join(__import__("tempfile").mkdtemp(), "sr.json"), LOG=__import__("os").path.join(__import__("tempfile").gettempdir(), "kino_sr_test.log"))   # 12-26: never the live source register
import kino_demand as KD          # noqa: E402
import kino_partner_leads as PL   # noqa: E402
import kino_source_check as SC    # noqa: E402

T = tempfile.mkdtemp(prefix="srctest_")
os.makedirs(os.path.join(T, "radar"))
PL.BRIDGE, PL.STATE, PL.LOG = T, os.path.join(T, "state.json"), os.path.join(T, "pl.log")
PL.FOUND = os.path.join(T, "found_leads.json")      # 12-26: never the live kino_match_found_leads.json
KD.LOG, SC.LOG = os.path.join(T, "kino_demand.log"), os.path.join(T, "sc.log")
SC.HOST_GAP_S = 0
PL.pull = lambda: True
STORE = os.path.join(T, "kino_demand.json")
NOW = 1_900_000_000.0
ok = fail = 0
sent = []
KD._to_income = lambda p, v, now: sent.append(p) or ("x", "lead_act", 1.0)


def check(name, cond):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name)
    ok, fail = ok + bool(cond), fail + (not cond)


def iso(mins_ago):
    import datetime
    return datetime.datetime.fromtimestamp(NOW - mins_ago * 60, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def page(body, ld=None):
    s = '<script type="application/ld+json">%s</script>' % json.dumps(ld) if ld else ""
    return "<html><head><title>t</title>%s</head><body>%s</body></html>" % (s, body)


PAGES = {   # url -> (status, body)
    "https://jobs.example/robots.txt": (404, ""),
    "https://jobs.example/p/1": (200, page("<h1>Need a website for my bakery</h1><p>Paying 300 EUR. Email me: owner@bakery.example</p>",
                                           {"@type": "JobPosting", "datePosted": iso(40)})),
    "https://jobs.example/p/2": (200, page("<p>Please log in to see this post.</p>")),
    "https://jobs.example/p/3": (403, ""),
    "https://jobs.example/p/4": (404, ""),
    "https://jobs.example/p/5": (200, page("<p>Wanted: logo for a cafe, will pay. Reply below.</p>")),           # no date anywhere
    "https://jobs.example/p/6": (200, page("<p>Selling my used bike.</p>", {"@type": "Article", "datePublished": iso(30)})),
    "https://closed.example/robots.txt": (200, "User-agent: *\nDisallow: /\n"),
    "https://closed.example/q/7": (200, page("<p>Need a shop page, paying</p>")),
    "https://forum.example/robots.txt": (404, ""),
    "https://forum.example/t/fix-my-form/8": (200, '<html><head><meta name="generator" content="Discourse 3.2"></head><body>x</body></html>'),
    "https://forum.example/t/fix-my-form/8.json": (200, json.dumps({
        "title": "Paid: fix my contact form", "created_at": iso(50), "closed": False, "archived": False, "posts_count": 1,
        "post_stream": {"posts": [{"username": "eve", "created_at": iso(50), "post_number": 1,
                                   "cooked": "<p>My contact form is broken, paying 80 EUR to whoever fixes it. Reply here.</p>"}]}})),
}
fetched = []


def opener(url, **kw):
    fetched.append(url)
    st, body = PAGES.get(url, (404, ""))
    if st != 200:
        raise urllib.error.HTTPError(url, st, "x", {}, None)
    return body, ("application/json" if url.endswith(".json") else "text/plain" if url.endswith(".txt") else "text/html"), url


def brain(system, user, model):
    n = user.count("ITEM ")
    if system is SC.SRC_SYS:
        out = []
        for k in range(1, n + 1):
            b = user.split("ITEM %d" % k)[1].split("\n\nITEM ")[0]
            pg = b.split("PAGE TEXT:")[1]
            vis = "log in" not in pg
            fnd = None if not vis else ("bike" not in pg)
            pub = (json.loads(b.split("PAGE FACTS (markup): ")[1].split("\n")[0]).get("datePosted")
                   or json.loads(b.split("PAGE FACTS (markup): ")[1].split("\n")[0]).get("datePublished"))
            mail = "owner@bakery.example" if "owner@bakery" in pg else ""
            out.append({"i": k, "visible": vis, "found": fnd, "request": pg.strip()[:300] if fnd else "", "published": pub,
                        "author": "", "still_open": True if fnd else None, "contact_method": "email" if mail else "reply",
                        "contact_detail": mail, "contact_ok": True, "why": "synthetic"})
        return out
    if "genuine_buyer" in system:
        return [{"i": k, "genuine_buyer": True, "still_open": True, "contact_ok": True, "why": "synthetic"} for k in range(1, n + 1)]
    m = user.count("POST ")
    blks = [user.split("POST %d" % k)[1].split("\n\nPOST ")[0] for k in range(1, m + 1)]
    if model == "haiku":
        return [{"i": k + 1, "level": "pay", "seller": False} for k in range(m)]
    return [{"i": k + 1, "intent": "hire", "asks": True, "can_pay": "yes", "buyer": "business", "unresolved": True,
             "service": "site_fix", "budget_stated": 0, "why": "synthetic"} for k in range(m)]


DOT = {"schema_version": 1, "leads": [
    {"source_url": "https://jobs.example/p/1", "exact_request": "bakery needs a website, paying", "requester": "Bakery",
     "published_at": iso(40), "permitted_contact": "email via the post", "priority": "HOT", "budget": "300 EUR",
     "open_evidence": "no hire yet", "why_kino_fits": "site build", "verified_at": iso(5)},
    {"source_url": "https://jobs.example/p/2", "exact_request": "need an app, paying", "requester": "X", "published_at": iso(30)},
    {"source_url": "https://jobs.example/p/3", "exact_request": "need a site, paying", "requester": "Y", "published_at": iso(30)},
    {"source_url": "https://jobs.example/p/4", "exact_request": "need SEO, paying", "requester": "Z", "published_at": iso(30)}]}
MUSE = [
    {"url": "https://jobs.example/p/5", "text": "logo for a cafe, paying", "author": "W", "posted": iso(20)},
    {"url": "https://jobs.example/p/6", "text": "need a booking page, paying", "author": "V", "posted": iso(20)},
    {"url": "https://closed.example/q/7", "text": "need a shop page, paying", "author": "U", "posted": iso(20)},
    {"url": "https://forum.example/t/fix-my-form/8", "text": "contact form broken, paying", "author": "eve", "posted": iso(50)},
    {"url": "https://jobs.example/p/1/", "text": "bakery needs a website", "author": "Bakery", "posted": iso(40)}]   # Dot's again
json.dump(DOT, open(os.path.join(T, "radar/qualified-leads.json"), "w"))
json.dump(MUSE, open(os.path.join(T, "radar/leads-muse.json"), "w"))

R = PL.round_(now=NOW, brain=brain, opener=opener, store=STORE)
L = KD._j(STORE)["leads"]
S = KD._j(STORE)["seen"]
g = lambda n: L.get("https://jobs.example/p/%d" % n) or {}   # noqa: E731
check("8 distinct leads (Dot+Muse duplicate merged)", R["radar_posts"] == 8 and g(1).get("radar_by") == ["dot", "muse"])
check("readable page: request read at the source, then his full judgement", g(1).get("source_check", {}).get("found") is True
      and g(1).get("klass", "").startswith("confirmed"))
check("date taken from the page, not the radar", g(1).get("source_check", {}).get("date_verified") is True)
check("contact method verified from the page (email printed there)", g(1).get("source_check", {}).get("contact_method") == "email"
      and g(1).get("source_check", {}).get("contact_detail") == "owner@bakery.example")
check("Dot's evidence preserved as written, apart from his check", g(1).get("radar_evidence", {}).get("dot", {}).get("budget") == "300 EUR"
      and g(1)["radar_evidence"]["dot"].get("open_evidence") == "no hire yet" and "muse" in g(1)["radar_evidence"])
check("login wall -> NOT verified (uncertain)", g(2).get("klass") == "uncertain" and not g(2).get("qualified"))
check("403 -> blocked, uncertain, never verified", g(3).get("source_check", {}).get("status") == "blocked" and g(3).get("klass") == "uncertain")
check("404 -> removed at the source -> rejected", g(4).get("klass") == "rejected")
check("no date on the page -> at most uncertain", g(5).get("klass") == "uncertain" and "date" in g(5).get("klass_why", ""))
check("page does not hold that request -> rejected", g(6).get("klass") == "rejected")
c7 = L.get("https://closed.example/q/7") or {}
check("robots.txt forbids -> page never fetched, uncertain", "https://closed.example/q/7" not in fetched and c7.get("klass") == "uncertain")
f8 = L.get("https://forum.example/t/fix-my-form/8") or {}
check("a forum read through its own public topic JSON (no dedicated integration)",
      "https://forum.example/t/fix-my-form/8.json" in fetched and f8.get("klass", "").startswith("confirmed"))
check("NO outreach: nothing sent, nothing qualified", not sent and not any(r.get("qualified") for r in L.values()))
check("unreadable sources wait for a retry (not settled for good)", "https://jobs.example/p/3" not in S and "https://jobs.example/p/4" in S)
V = PL.verdicts(L)
check("verdicts carry his source check, no post text", all("source" in v for v in V) and not any("bakery" in json.dumps(v) for v in V))

fetched.clear()
R2 = PL.round_(now=NOW + 60, brain=brain, opener=opener, store=STORE)
check("next round: nothing re-fetched, nothing judged twice", R2.get("due") == 0 and not fetched)
PAGES["https://jobs.example/p/3"] = (200, page("<p>need a site, paying</p>", {"@type": "Article", "datePublished": iso(30)}))
R3 = PL.round_(now=NOW + 7 * 3600, brain=brain, opener=opener, store=STORE)
L = KD._j(STORE)["leads"]
check("blocked source retried after 6 h and judged once readable", R3.get("due") >= 1 and g(3).get("source_check", {}).get("status") == "ok"
      and g(3).get("klass") not in (None, ""))
check("still no outreach", not sent)
print("%d passed, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
