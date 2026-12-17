"""
Kino's eyes inside social media and booking sites, without an account (owner 2026-11-14: SocialCrawl API, tested).

One API, ~75 sites, read only, any country: Reddit, X, TikTok, Instagram, Facebook (public pages and PUBLIC groups),
YouTube, LinkedIn, Threads, Telegram, Bluesky, Airbnb, Booking, Google, Yelp, Tripadvisor, Trustpilot, eBay, jobs...
Tested 14/11: Airbnb listings real (title/place checked on airbnb.fr), dated prices returned (USD), Brazzaville OK,
Reddit [For Hire] posts real (Reddit's own url slug = the title). Not tested: whether prices match the checkout to the
cent - a booking's price is always re-read by the person who places it.

Key: C:\\ProgramData\\kino_secret\\socialcrawl.json (never in code, never in a URL). Every call is GET, capped per day
(credits cost money), counted from the API's own X-Credits-Used header. Docs per site: https://www.socialcrawl.dev/llms-<site>.txt
"""
import html as _html
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_crawl.json")
LOG = os.path.join(HERE, "kino_crawl.log")
SECRET = r"C:\ProgramData\kino_secret\socialcrawl.json"
DAY_CAP = 60                          # credits a day (free test pack: 100 in all; raise once the owner buys a pack)
_LK = __import__("kino_state").xlock("kino_crawl")


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _j():
    try:
        with open(STORE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"days": {}, "left": None, "fx": {}}


def _mut(fn):
    with _LK:
        d = _j()
        r = fn(d)
        tmp = STORE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, STORE)
        return r


EMPTY_WAIT_H = 6


def used_today():
    return int((_j().get("days") or {}).get(time.strftime("%Y-%m-%d"), 0))


def get(path, **q):
    """-> (data dict, None) or (None, why). Only GET, only /v1 paths, within the day's credits."""
    path = "/" + str(path or "").strip().lstrip("/")
    if path.startswith("/v1/"):
        path = path[3:]
    if not re.match(r"^/[a-z0-9_/\-]+$", path):
        return None, "a path like /airbnb/search or /reddit/search"
    if used_today() >= DAY_CAP:
        return None, "the day's look-around budget is used (%d credits); tomorrow" % DAY_CAP
    _em = float(_j().get("empty_t") or 0)
    if time.time() - _em < EMPTY_WAIT_H * 3600:
        # 12-15 (watch: 4 more calls refused after the pack ran dry - the site wrote to him about it): an empty pack is not
        # asked again for a while; the reader falls back to the web search meanwhile
        return None, "the site answered 402: no credits left in the pack (checked %s ago; asked again after %d h)" % (
            "%d min" % ((time.time() - _em) // 60), EMPTY_WAIT_H)
    try:
        c = json.load(open(SECRET, encoding="utf-8"))
    except Exception:
        return None, "no SocialCrawl key"
    _again = q.pop("_retried", None)
    q = {k: v for k, v in q.items() if v not in (None, "")}
    # 14/11: NOT max_credits by default - sent alone it makes a search walk up to 50 pages (a 1-credit search cost 21)
    q.setdefault("max_pages", 1)
    u = c.get("base", "https://www.socialcrawl.dev/v1") + path + "?" + urllib.parse.urlencode(q)
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"x-api-key": c["api_key"], "User-Agent": "kinoverse"}),
                                   timeout=120)
        d = json.loads(r.read().decode("utf-8", "replace"))
        n, left = int(r.headers.get("X-Credits-Used") or 0), r.headers.get("X-Credits-Remaining")
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", "replace")[:600]
        except Exception:
            body = ""
        # 2026-11-15 (watch: six Tripadvisor searches refused - 'You sent `query`; this endpoint takes `q`' - so no cards):
        # the site says what it wanted; he reads it, fixes the request and tries once more, like a person would
        _fx = re.search(r"You sent `(\w+)`; this endpoint takes `(\w+)`", body)
        if e.code == 400 and _fx and _fx.group(1) in q and not _again:
            q2 = dict(q)
            q2[_fx.group(2)] = q2.pop(_fx.group(1))
            q2.pop("max_pages", None)
            _log("RETRY %s %s->%s" % (path, _fx.group(1), _fx.group(2)))
            return get(path, _retried=1, **q2)
        _log("ERR %s %s %s" % (path, e.code, body[:160]))
        if e.code == 402:                             # the pack is empty: remembered, not asked again for EMPTY_WAIT_H
            _mut(lambda dd: dd.__setitem__("empty_t", time.time()))
        return None, "the site answered %s: %s" % (e.code, body[:200])
    except Exception as e:
        _log("ERR %s %s" % (path, str(e)[:160]))
        return None, "could not reach it (%s)" % str(e)[:120]

    def f(dd):
        day = time.strftime("%Y-%m-%d")
        dd.setdefault("days", {})[day] = int(dd["days"].get(day, 0)) + n
        dd.pop("empty_t", None)
        if left is not None:
            dd["left"] = int(left)
    _mut(f)
    _log("GET %s %s credits=%d left=%s" % (path, json.dumps(q, ensure_ascii=False)[:160], n, left))
    return d, None


_DROP = re.compile(r"image|thumbnail|avatar|cover|cursor|request_id|_ids|muscache|embed|html|video_url|audio", re.I)


def _slim(x, depth=0):
    """what a reader needs: no images, ids lists, cursors, empty fields"""
    if isinstance(x, dict):
        return {k: _slim(v, depth + 1) for k, v in x.items() if v not in (None, "", [], {}) and not _DROP.search(k)}
    if isinstance(x, list):
        return [_slim(v, depth + 1) for v in x[:25]]
    if isinstance(x, str):
        return x[:600]
    return x


_OUT = {"t": 0}                       # credits out / service down: plain web search for an hour, owner told once a day


def _down(why):
    """the API cannot serve (cap, no credits, error) -> remember it, tell the owner once a day"""
    # only a truly empty pack alerts the owner - the daily cap ("budget is used") is ours, not the pack's
    out = bool(re.search(r"\b402\b|insufficient|out of credits|no credits|credit balance|not enough credits", str(why), re.I))
    _OUT["t"] = time.time()
    if out:
        d = _j()
        if time.time() - float(d.get("told_t") or 0) > 20 * 3600:
            _mut(lambda dd: dd.__setitem__("told_t", time.time()))
            try:
                import kino_work as KW
                if KW.NOTIFY:
                    KW.NOTIFY("SocialCrawl: plus de crédits (%s). Kino passe à la recherche web normale en attendant - "
                              "un pack sur socialcrawl.dev le remet en route." % str(why)[:80])
            except Exception:
                pass


def _web(q, why):
    """the fallback: his ordinary web search (DuckDuckGo -> Bing -> Claude WebSearch)"""
    try:
        import kino_web as KWB
        R = KWB.search(q, 8)
    except Exception as e:
        return "NOT READ - %s, and the web search failed too (%s)" % (why, str(e)[:80])
    if not R:
        return "NOT READ - %s; the web search found nothing for: %s" % (why, q)
    return ("(inside-sites reader unavailable: %s - ordinary web search instead, less precise; open a result with fetch)\n" % why +
            "\n".join("- %s | %s | %s" % (r.get("title", "")[:90], r.get("url"), (r.get("snippet") or "")[:160]) for r in R))


def _query_of(path, params):
    p = params or {}
    site = str(path).strip("/").split("/")[0].replace("_", " ")
    q = p.get("query") or p.get("q") or p.get("keywords") or p.get("location") or p.get("subreddit") or p.get("url") or p.get("handle") or ""
    return ("%s %s" % (q, site)).strip()


def look(path, params=None, limit_chars=6000):
    """the desk's general eye: any read endpoint -> slim JSON text; plain web search when it cannot serve"""
    if time.time() - _OUT["t"] < 3600 and used_today() >= DAY_CAP:
        return _web(_query_of(path, params), "today's budget is used")
    d, why = get(path, **(params or {}))
    if why:
        if "a path like" in why:
            return "NOT READ - " + why
        _down(why)
        return _web(_query_of(path, params), why)
    try:                                       # 15/11 (owner: the desk shows cards too): its latest finds, for a job's message
        _o = _opts_from(d)
        if _o:
            LAST["_latest"] = {"t": time.time(), "kind": "items", "dates": "", "items": _o}
    except Exception:
        pass
    s = json.dumps(_slim(d.get("data", d)), ensure_ascii=False)
    return s[:limit_chars] + (" …(cut)" if len(s) > limit_chars else "")


def fx(cur_from="USD", cur_to="EUR"):
    """ECB rate (frankfurter.dev), refreshed daily; None when unknown"""
    key = "%s%s" % (cur_from.upper(), cur_to.upper())
    d = _j()
    e = (d.get("fx") or {}).get(key)
    if e and time.time() - e["t"] < 86400:
        return e["r"]
    try:
        r = json.loads(urllib.request.urlopen("https://api.frankfurter.dev/v1/latest?base=%s&symbols=%s" % (
            cur_from.upper(), cur_to.upper()), timeout=20).read())["rates"][cur_to.upper()]
    except Exception:
        return e["r"] if e else None
    _mut(lambda dd: dd.setdefault("fx", {}).__setitem__(key, {"r": r, "t": time.time()}))
    return r


def money(amount, cur, to="EUR"):
    if str(cur).upper() == to.upper():
        return ("%.0f €" % float(amount)) if to.upper() == "EUR" else "%.0f %s" % (float(amount), to)
    r = fx(cur, to)
    return ("about %.0f %s (%s %s)" % (float(amount) * r, to, amount, cur)) if r else "%s %s" % (amount, cur)


def stays(location, check_in="", check_out="", adults=2, site="airbnb", children=0):
    """places to stay (Airbnb or Booking) for a place and dates -> lines; give the postcode or 'city, country' for precision"""
    d, why = get("/%s/search" % ("booking" if site == "booking" else "airbnb"), location=location, check_in=check_in,
                 check_out=check_out, adults=adults, children=children or None)
    if why:
        _down(why)
        return _web("%s %s %s %s" % (site, location, check_in, check_out), why)
    try:
        _o = _opts_from(d)
        if _o:
            LAST["_latest"] = {"t": time.time(), "kind": "stay", "dates": "%s → %s" % (check_in, check_out), "items": _o}
    except Exception:
        pass
    out = []
    for it in ((d.get("data") or {}).get("items") or [])[:12]:
        p = it.get("place") or it
        out.append("- %s | %s | rating %s (%s reviews)%s" % (
            p.get("name"), p.get("url"), (p.get("rating") or {}).get("value"), p.get("reviews_count"),
            (" | " + str((p.get("ext") or {}).get("subtitle")))[:120] if (p.get("ext") or {}).get("subtitle") else ""))
    return ("%d places (no price in a search - stay_price one listing for the real price for the dates):\n" % len(out) +
            "\n".join(out)) if out else "no place found there - try 'city postcode' or 'city, country'"


def stay_price(listing, check_in, check_out, adults=2, site="airbnb"):
    """the real price of one listing for the dates, converted to EUR"""
    k = {"url": listing} if str(listing).startswith("http") else {"id": listing}
    d, why = get("/%s/%s" % ("booking" if site == "booking" else "airbnb", "hotel" if site == "booking" else "listing"),
                 check_in=check_in, check_out=check_out, adults=adults, **k)
    if why:
        _down(why)
        try:                                   # fallback: the page itself (the price may be hidden to a robot)
            import kino_web as KWB
            t = KWB.fetch(listing if str(listing).startswith("http") else "https://www.airbnb.fr/rooms/%s" % listing, 4000)
            pr = re.findall(r"[^\n]{0,40}\d[\d  ]*\s?(?:€|EUR|\$)[^\n]{0,40}", str(t))
            return ("(price reader unavailable: %s) %s" % (why, ("; ".join(pr[:4]) if pr else
                    "the page does not show the price to a robot - give the listing link, the price shows on the site when they book it - say so")))
        except Exception:
            return "NOT READ - %s; the price shows on the site when they book it - say so" % why
    s = json.dumps(d, ensure_ascii=False)
    P = re.findall(r'\{"title": "([^"]+)", "price": ([0-9.]+), "currency": "([A-Z]{3})"', s)
    if not P:
        return "no price for these dates (maybe not available): " + look_slim(d)[:600]
    return "; ".join("%s: %s" % (t, money(p, c)) for t, p, c in P) + \
        " - a shown price, confirmed when you place the booking for them"


def look_slim(d):
    return json.dumps(_slim(d.get("data", d) if isinstance(d, dict) else d), ensure_ascii=False)


_ROUTE = ("You choose where to look for a question, like a person choosing the right site. TODAY is %s. Reply ONLY JSON:\n"
          "{\"use\": \"stays\", \"location\": \"town + its postcode when you know it (Viry-Chatillon 91170), never 'town, country' for a small town\", \"check_in\": \"YYYY-MM-DD\", \"check_out\": "
          "\"YYYY-MM-DD\", \"adults\": n, \"site\": \"airbnb|booking\", \"cheapest\": true|false} - a place to stay with dates "
          "(tomorrow = one night unless said; no dates -> use 'web');\n"
          "{\"use\": \"look\", \"path\": \"/site/endpoint\", \"params\": {...}} - something inside a site: posts or people on "
          "Reddit (/reddit/search {query}), TikTok (/tiktok/search {query}), Instagram (/instagram/search/reels {query}), X "
          "(/twitter/ai-search {query}), YouTube (/youtube/search {query}), product prices (/google_shopping/product-search "
          "{query, country}, /amazon/product-search {query}, /ebay/search {query}, /aliexpress/search {query}), reviews "
          "(/tripadvisor/search {q, location});\n"
          "RESTAURANTS, CAFES, BARS, LOCAL SHOPS AND SERVICES (with photos): /yelp/search {query: 'restaurant' or the "
          "cuisine or the trade, location: 'Town, Country'} - keep query short, the details go in your message, not the search;\n"
          "{\"use\": \"web\"} - anything else (facts, news, how-to, opening hours, a company, a law).")


def _near(P, location):
    """keep the places around the asked town: its centre = the places whose name says the town; others within 15 km"""
    import math
    town = re.sub(r"[^a-z ]", " ", __import__("unicodedata").normalize("NFKD", str(location).split(",")[0]).encode("ascii", "ignore").decode().lower())
    town = " ".join(w for w in town.split() if len(w) > 2)

    def nm(p):
        return re.sub(r"[^a-z ]", " ", __import__("unicodedata").normalize("NFKD", str(p.get("name") or "")).encode("ascii", "ignore").decode().lower())
    core = [p for p in P if town and town.split()[0] in nm(p) and p.get("latitude")]
    if not core:
        return []                                  # nothing says the town: do not present far places as that town
    la = sorted(float(p["latitude"]) for p in core)[len(core) // 2]
    lo = sorted(float(p["longitude"]) for p in core)[len(core) // 2]

    def km(p):
        try:
            return 111 * math.hypot(float(p["latitude"]) - la, (float(p["longitude"]) - lo) * math.cos(math.radians(la)))
        except Exception:
            return 999
    return [p for p in P if km(p) <= 15]


LAST = {}                              # 2026-11-14 (owner: 'show off what the room looks like'): what his last looks found


def _qkey(q):
    return re.sub(r"\W+", " ", str(q or "").lower()).strip()[:200]


_PH = {}


def _ld_products(h):
    """the schema.org Product blocks of a page (also inside @graph / lists)"""
    out = []
    for b in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', h, re.S | re.I):
        try:
            d = json.loads(b.strip())
        except Exception:
            continue
        st = [d]
        while st:
            x = st.pop()
            if isinstance(x, list):
                st.extend(x)
            elif isinstance(x, dict):
                t = x.get("@type")
                if t == "Product" or (isinstance(t, list) and "Product" in t):
                    out.append(x)
                st.extend(v for v in x.values() if isinstance(v, (list, dict)))
    return out


def _metas(h, *names):
    alt = "|".join(re.escape(n) for n in names)
    v = re.findall(r'<meta[^>]+(?:property|name)=["\'](?:%s)["\'][^>]+content=["\']([^"\']+)' % alt, h, re.I)
    v += re.findall(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:%s)["\']' % alt, h, re.I)
    return [_html.unescape(x) for x in dict.fromkeys(v)]


_HOME = {}


def _home_meta(url):
    """the site's own front-page picture and words: a product page showing the same ones shows the brand, not the product"""
    import kino_web as KW
    pu = urllib.parse.urlparse(url)
    home = "%s://%s/" % (pu.scheme, pu.netloc)
    e = _HOME.get(home)
    if e and time.time() - e[0] < 86400:
        return e[1]
    v = (set(), set())
    try:
        h, _ = KW._get(home, timeout=10, cap=600000)
        h = str(h or "")
        v = (set(_metas(h, "og:image", "og:image:url", "twitter:image")), set(_metas(h, "og:description", "description")))
    except Exception:
        pass
    _HOME[home] = (time.time(), v)
    return v


def _photo_sized(u):
    """a page's preview picture that is small (under 300 px on its short side) is a logo or an icon, not a product photo;
    unknown size = kept"""
    try:
        from PIL import ImageFile
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as f:
            pr = ImageFile.Parser()
            for _ in range(16):
                b = f.read(4096)
                if not b:
                    break
                pr.feed(b)
                if pr.image:
                    return min(pr.image.size) >= 300
    except Exception:
        pass
    return True


def _page_product(h, url):
    """2026-12-17 (owner: 'instead of the Alibaba logo, the product image from the page'): the product's own photos,
    words, name and price - the page's schema.org Product first, then its preview tags unless they are the site's own"""
    r = {"img": [], "desc": ""}
    for p in _ld_products(h):
        im = p.get("image")
        im = im if isinstance(im, list) else [im]
        im = [(x.get("url") if isinstance(x, dict) else x) for x in im]
        r["img"] = [u for u in dict.fromkeys(str(x or "") for x in im) if u.startswith("https://")][:8]
        r["desc"] = " ".join(_html.unescape(str(p.get("description") or "")).split())[:400]
        r["name"] = " ".join(str(p.get("name") or "").split())[:140]
        of = p.get("offers")
        of = of[0] if isinstance(of, list) and of else of
        if isinstance(of, dict):
            lo, hi = of.get("lowPrice") or of.get("price"), of.get("highPrice")
            cu = of.get("priceCurrency") or ""
            if lo:
                r["price"] = ("%s-%s %s" % (lo, hi, cu) if hi and str(hi) != str(lo) else "%s %s" % (lo, cu)).strip()
        if r["img"]:
            break
    if not r["img"] or not r["desc"]:
        hi_, hd_ = _home_meta(url)
        if not r["img"]:
            r["img"] = [u for u in _metas(h, "og:image", "og:image:url", "twitter:image") if u.startswith("https://") and u not in hi_
                        and _photo_sized(u)][:6]
        if not r["desc"]:
            r["desc"] = next((d for d in _metas(h, "og:description", "description") if d not in hd_), "")[:400]
    return r


def photos(url):
    """2026-11-15 (owner: 'anyone ordering wants to see it'): the photos and a few facts of one option, fetched only when
    someone taps 📷 -> {img: [...], desc, facts}; cached a day"""
    url = str(url or "").strip()
    if not url.startswith("http"):
        return {"img": []}
    e = _PH.get(url)
    if e and time.time() - e["t"] < 86400:
        return e["r"]
    r = {"img": []}
    try:
        if "airbnb." in url:
            d, why = get("/airbnb/listing", url=url)
            pl = ((d or {}).get("data") or {}).get("place") or {}
        elif "booking.com" in url:
            d, why = get("/booking/hotel", url=url)
            pl = ((d or {}).get("data") or {}).get("place") or {}
        elif "yelp." in url:
            d, why = get("/yelp/business/info", url=url)
            pl = ((d or {}).get("data") or {}).get("place") or {}
        else:
            pl = {}
        if pl:
            r = {"img": [u for u in (pl.get("image_urls") or []) if isinstance(u, str) and u.startswith("https://")][:12],
                 "desc": " ".join(str(pl.get("description") or "").split())[:400],
                 "facts": [a.get("name") for a in pl.get("amenities") or [] if isinstance(a, dict) and a.get("available")][:10]}
        if not r["img"]:                       # any other page: its own pictures, free
            import kino_web as KW
            h, _ = KW._get(url, timeout=15, cap=900000)
            r.update(_page_product(str(h or ""), url))
    except Exception as ex:
        _log("photos %s: %s" % (url[:80], str(ex)[:100]))
    _PH[url] = {"t": time.time(), "r": r}
    return r


def latest(max_age=1800):
    e = LAST.get("_latest")
    return e if e and time.time() - e["t"] < max_age and e.get("items") else None


def found_for(queries, max_age=1800):
    """the options his looks of this turn found (for the chat's cards) -> {kind, dates, items} or None"""
    for q in queries or []:
        e = LAST.get(_qkey(q))
        if e and time.time() - e["t"] < max_age and e.get("items"):
            return e
    return None


def _first(x, *keys):
    for k in keys:
        v = x
        for part in k.split("."):
            v = v.get(part) if isinstance(v, dict) else None
        if v not in (None, "", [], {}):
            return v
    return None


def _opts_from(d, n=6):
    """any site's results -> cards: whatever has a name and a photo (products, restaurants, businesses, videos...)"""
    data = d.get("data", d) if isinstance(d, dict) else {}
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        items = next((v for v in (data.values() if isinstance(data, dict) else []) if isinstance(v, list) and v and isinstance(v[0], dict)), [])
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        x = it.get("place") or it.get("product") or it.get("post") or it
        title = _first(x, "title", "name", "product_title", "content.title")
        img = _first(x, "image_urls", "images", "image", "image_url", "thumbnail", "thumbnail_url", "photo", "photos", "media.0.url")
        imgs = [u for u in (img if isinstance(img, list) else [img]) if isinstance(u, str) and u.startswith("https://")]
        if not imgs and isinstance(img, list):
            imgs = [u.get("url") for u in img if isinstance(u, dict) and str(u.get("url", "")).startswith("https://")]
        if not title or not imgs:
            continue
        pr = _first(x, "price.current", "price.value", "price.amount", "extracted_price", "price", "sale_price")
        was = _first(x, "price.original")
        cur = _first(x, "price.currency", "currency") or "EUR"
        price = None
        try:
            if isinstance(pr, (int, float)) or re.match(r"^\d+([.,]\d+)?$", str(pr)):
                price = money(float(str(pr).replace(",", ".")), str(cur))
            elif pr:
                price = str(pr)[:30]
        except Exception:
            price = str(pr)[:30] if pr else None
        try:
            if price and was and float(was) > float(pr):
                price += " (au lieu de %s)" % money(float(was), str(cur))
        except Exception:
            pass
        rat = _first(x, "rating.value", "rating", "stars")
        out.append({"title": str(title)[:80], "url": _first(x, "url", "link", "product_url", "permalink") or "",
                    "img": imgs[:6], "rating": rat if isinstance(rat, (int, float, str)) else None,
                    "reviews": _first(x, "reviews_count", "review_count", "reviews"),
                    "sub": " · ".join(str(v) for v in [_first(x, "source", "seller", "merchant", "store", "category"),
                                                      _first(x, "address", "ext.subtitle")] if v)[:90],
                    "price": price})
        if len(out) >= n:
            break
    return out


def _stay_opt(p, ci, co, adults, site):
    """one place as a card: name, photos, rating, the real price for the dates, a line of description, what it has"""
    o = {"title": str(p.get("name") or "")[:80], "url": p.get("url") or "", "rating": (p.get("rating") or {}).get("value"),
         "reviews": p.get("reviews_count"), "sub": str((p.get("ext") or {}).get("subtitle") or "")[:120],
         "img": [u for u in (p.get("image_urls") or []) if isinstance(u, str) and u.startswith("https://")][:6]}
    k = {"url": o["url"]} if o["url"] else {"id": p.get("id")}
    d, why = get("/%s/%s" % ("booking" if site == "booking" else "airbnb", "hotel" if site == "booking" else "listing"),
                 check_in=ci, check_out=co, adults=adults, **k)
    if not why:
        pl = (d.get("data") or {}).get("place") or {}
        o["img"] = [u for u in (pl.get("image_urls") or []) if isinstance(u, str) and u.startswith("https://")][:6] or o["img"]
        o["desc"] = " ".join(str(pl.get("description") or "").split())[:260]
        o["amen"] = [a.get("name") for a in pl.get("amenities") or [] if isinstance(a, dict) and a.get("available")][:8]
        s = json.dumps(d, ensure_ascii=False)
        P = re.findall(r'\{"title": "([^"]+)", "price": ([0-9.]+), "currency": "([A-Z]{3})"', s)
        tot = next(((p_, c_) for t_, p_, c_ in P if "total" in t_.lower()), None) or (P[0][1:] if P else None)
        if tot:
            r_ = fx(tot[1], "EUR") if tot[1] != "EUR" else 1.0
            if r_:
                o["eur"] = int(round(float(tot[0]) * r_))
                o["price"] = "≈ %d € (%s/%s → %s/%s)" % (o["eur"], ci[8:10], ci[5:7], co[8:10], co[5:7])
    return o


def smart(q):
    """2026-11-14 (owner: 'je n'ai pas trouvé de vrai prix pour demain à Viry' then 'mets Viry sur Airbnb et trie'):
    his quick #cherche goes INSIDE the right site when that is where the answer lives -> text, or None (plain web)"""
    if time.time() - _OUT["t"] < 3600 and used_today() >= DAY_CAP:
        return None
    try:
        import robot_warm as RW
        raw = RW.ask_text(_ROUTE % time.strftime("%A %Y-%m-%d"), str(q)[:400], model="haiku", timeout=40)
        i = str(raw or "").find("{")
        R = json.JSONDecoder().raw_decode(raw[i:])[0] if i >= 0 else {}
    except Exception as e:
        _log("route: %s" % str(e)[:100])
        return None
    use = R.get("use")
    if use == "stays" and R.get("location") and R.get("check_in"):
        ci, co = R["check_in"], R.get("check_out") or R["check_in"]
        if co <= ci:
            co = time.strftime("%Y-%m-%d", time.gmtime(time.mktime(time.strptime(ci, "%Y-%m-%d")) + 86400 + 7200))
        site = "booking" if R.get("site") == "booking" else "airbnb"
        d, why = get("/%s/search" % site, location=R["location"], check_in=ci, check_out=co, adults=R.get("adults") or 1)
        if why:
            _down(why)
            return None
        P = [(it.get("place") or it) for it in ((d.get("data") or {}).get("items") or [])]
        P = _near(P, R["location"])[:6]          # 14/11: 'Viry-Chatillon, France' came back with Thionville, Carcassonne...
        if not P:
            return None
        rows, opts = [], []
        for p in P:                                  # the real price for the dates + what it looks like: one look per place
            o = _stay_opt(p, ci, co, R.get("adults") or 1, site)
            opts.append(o)
            rows.append((o.get("eur") or 10 ** 6, "%s | %s | rating %s (%s reviews) | %s%s%s" % (
                o["title"], o["url"], o.get("rating"), o.get("reviews"), o.get("price") or "price not shown",
                (" | " + o["desc"][:140]) if o.get("desc") else "", (" | " + ", ".join(o.get("amen") or [])[:120]) if o.get("amen") else "")))
        rows.sort(key=lambda r: r[0])
        opts.sort(key=lambda o: o.get("eur") or 10 ** 6)
        LAST[_qkey(q)] = LAST["_latest"] = {"t": time.time(), "kind": "stay", "dates": "%s → %s" % (ci, co), "items": opts}
        return ("INSIDE %s, %s, %s -> %s, %s adult(s) - real places, real prices for these dates%s (photos available: "
                "#cartes shows them as cards):\n" % (
                    site.upper(), R["location"], ci, co, R.get("adults") or 1, ", cheapest first" if R.get("cheapest") else "") +
                "\n".join("- " + r for _, r in rows)) if rows else None
    if use == "look" and R.get("path"):
        _pp = R.get("params") if isinstance(R.get("params"), dict) else {}
        d, why = get(R["path"], **_pp)
        if why:
            _down(why)
            return None
        opts = _opts_from(d)                     # 14/11 (owner: cards for every kind of request, not only stays)
        if opts:
            LAST[_qkey(q)] = LAST["_latest"] = {"t": time.time(), "kind": "items", "dates": "", "items": opts}
        s = json.dumps(_slim(d.get("data", d)), ensure_ascii=False)[:4000]
        return "INSIDE %s%s:\n%s" % (R["path"], " (photos available: #cartes shows them as cards)" if opts else "", s)
    return None


def block():
    d = _j()
    _r = fx("USD", "EUR")
    return ("EYES INSIDE SITES (no account, any country, read only): stays (\"location\" 'city postcode' or 'city, country', "
            "\"check_in\", \"check_out\" YYYY-MM-DD, \"adults\", \"site\" airbnb|booking) lists places; stay_price (\"listing\" "
            "url or id, dates, adults) gives the real price converted to euros; look (\"path\", \"params\" {}) reads any of "
            "~75 sites - e.g. /reddit/search {query}, /reddit/subreddit/search {subreddit, query, sort:new}, /tiktok/search "
            "{query}, /instagram/search/reels {query}, /twitter/ai-search {query}, /facebook/group/posts {url}, "
            "/youtube/search {query}, /google/search {query}, /yelp/search, /tripadvisor/search, /trustpilot/..., "
            "/jobs/linkedin/search. MONEY: these sites often answer in US dollars - always give people the price in THEIR currency "
            "(euros in France and the euro zone%s), never dollars to someone who pays in euros. PRICES TO BUY (cheapest, to resell): /google_shopping/product-search {query, country}, "
            "/google_shopping/sellers, /amazon/product-search {query}, /ebay/search {query}, /aliexpress/search {query}, "
            "/walmart/..., /gumtree/... - docs https://www.socialcrawl.dev/llms-<site>.txt (fetch). Credits today %d of %d%s." % (
                (": today 1 USD = %.3f EUR" % _r) if _r else "", used_today(), DAY_CAP, (", %s left in the pack" % d["left"]) if d.get("left") is not None else ""))


if __name__ == "__main__":
    print(block())
    print(money(220, "USD"))
