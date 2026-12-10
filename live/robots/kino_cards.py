"""kino_cards.py (2026-12-06, roadmap: Multimodal Expression, steps 1 + 2 - the free ones).

1. links_for(text) -> cards for the links Kino put in a message, each CHECKED before it is shown:
   - YouTube: YouTube's own oEmbed (free, no key). 200 -> a tap-to-play card (title, channel, thumbnail); 401/403 -> the owner
     of the video refused embedding -> a plain link card; 404/400 -> the video does not exist -> no card at all (logged).
   - any other page: fetched here (never by the member's phone), title from og:title / <title>; no remote picture is shown
     (no tracking of the member by third-party image hosts). A dead page -> no card.
   Never a claim that a link plays or works unless this check said so.
2. chart(spec) -> a validated, size-limited diagram description, drawn by the page itself as SVG/HTML. Nothing he writes is
   ever run as code: only numbers and short texts go through, everything else is dropped.
"""
import html as _html
import json
import re
import time
import urllib.parse
import urllib.error
import urllib.request

URL_RE = re.compile(r"https?://[^\s<>\"')\]]+[^\s<>\"').,;:!?\]]")
_CACHE = {}          # url -> (t, card or None)
UA = "Mozilla/5.0 (compatible; KinoLinkCheck/1.0)"


def _yt_id(url):
    try:
        u = urllib.parse.urlparse(url)
    except Exception:
        return None
    h = (u.hostname or "").lower()
    if h.endswith("youtu.be"):
        vid = u.path.strip("/").split("/")[0]
    elif h.endswith("youtube.com") or h.endswith("youtube-nocookie.com"):
        if u.path == "/watch":
            vid = (urllib.parse.parse_qs(u.query).get("v") or [""])[0]
        else:
            m = re.match(r"^/(?:shorts|embed|live)/([^/?#]+)", u.path)
            vid = m.group(1) if m else ""
    else:
        return None
    return vid if re.fullmatch(r"[A-Za-z0-9_-]{11}", vid or "") else None


def _start(url):
    """a timestamp in the link (t=90 / t=1m30s) -> seconds, so the player starts there"""
    try:
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        t = (q.get("t") or q.get("start") or [""])[0]
        if not t:
            return 0
        if t.isdigit():
            return int(t)
        m = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", t)
        return (int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)) if m else 0
    except Exception:
        return 0


def _get(url, limit=250000, timeout=6):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "fr,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.headers.get("Content-Type", ""), r.read(limit), r.geturl()


def _clip(s, n):
    s = " ".join(_html.unescape(str(s or "")).split())
    return s[:n - 1] + "…" if len(s) > n else s


def check(url):
    now = time.time()
    hit = _CACHE.get(url)
    if hit and now - hit[0] < 3600:
        return hit[1]
    card = None
    vid = _yt_id(url)
    try:
        if vid:
            try:
                st, _, body, _ = _get("https://www.youtube.com/oembed?format=json&url=" +
                                      urllib.parse.quote("https://www.youtube.com/watch?v=" + vid, safe=""))
                d = json.loads(body.decode("utf-8", "replace"))
                card = {"kind": "yt", "id": vid, "url": url, "title": _clip(d.get("title"), 140),
                        "by": _clip(d.get("author_name"), 60), "start": _start(url)}
            except urllib.error.HTTPError as e:
                if e.code in (401, 403):     # embedding refused by its owner: a link that opens YouTube
                    card = {"kind": "link", "url": url, "title": "", "site": "YouTube"}
                else:
                    card = None              # 404/400: no such video
        else:
            st, ct, body, final = _get(url)
            if 200 <= st < 300 and "html" in ct.lower():
                t = body.decode("utf-8", "replace")
                m = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=(["\'])(.*?)\1', t, re.I | re.S) or \
                    re.search(r'<meta[^>]+content=(["\'])(.*?)\1[^>]+property=["\']og:title', t, re.I | re.S) or \
                    re.search(r"<title[^>]*>()(.*?)</title>", t, re.I | re.S)
                card = {"kind": "link", "url": url, "title": _clip(m.group(2) if m else "", 120),
                        "site": (urllib.parse.urlparse(final).hostname or "").replace("www.", "")[:60]}
            elif 200 <= st < 300:            # a PDF, a picture...: it exists, no preview
                card = {"kind": "link", "url": url, "title": "", "site": (urllib.parse.urlparse(url).hostname or "").replace("www.", "")[:60]}
    except urllib.error.HTTPError as e:
        # some sites refuse robots (403) but work in a browser: keep a plain link card, never a dead-link claim
        card = {"kind": "link", "url": url, "title": "", "site": (urllib.parse.urlparse(url).hostname or "").replace("www.", "")[:60]} \
            if e.code in (401, 403, 429) else None
    except Exception:
        card = None
    _CACHE[url] = (now, card)
    return card


def gone(url):
    """2026-12-10 (owner e2e test: he sent a CAP link that led nowhere): True only when the page surely does not exist (404 /
    410, or the site's name does not resolve) - a slow site, a robot refusal or a time-out is never called dead"""
    try:
        _get(url, limit=2000, timeout=8)
        return False
    except urllib.error.HTTPError as e:
        return e.code in (404, 410)
    except urllib.error.URLError as e:
        r = str(getattr(e, "reason", "") or "")
        return "getaddrinfo" in r or "Name or service not known" in r or "11001" in r
    except Exception:
        return False


def links_for(text, max_n=3):
    """-> (cards, dead): cards for the first links of the message that passed the check; dead = links that did not"""
    seen, cards, dead = set(), [], []
    for u in URL_RE.findall(str(text or "")):
        if u in seen:
            continue
        seen.add(u)
        if len(seen) > max_n:
            break
        c = check(u)
        (cards if c else dead).append(c or u)
    return cards, dead


def videos(q, n=4):
    """'#video <subject>' -> text for him: real YouTube videos on it, each checked with oEmbed (exists, plays here). Search
    results only - never a link from memory."""
    import kino_web
    res = []
    for q2 in ("YouTube video (youtube.com/watch links only): " + str(q or "")[:200], str(q or "")[:200] + " youtube"):
        try:                                   # the web search ignores site: - asked plainly for YouTube links, it finds them
            res = kino_web._claude_search(q2, 8) or []
        except Exception:
            res = []
        if any(_yt_id(r.get("url") or "") for r in res):
            break
    # 2026-12-06 (owner, tie knot: 0 YouTube results, the page he found had the video inside): videos embedded in the pages
    # found are real videos too
    _emb = []
    for r in [r for r in res if not _yt_id(r.get("url") or "")][:4]:
        try:
            st, ct, body, _ = _get(r.get("url") or "", limit=400000, timeout=6)
            for v in re.findall(r"(?:youtube(?:-nocookie)?\.com/(?:embed/|watch\?v=|shorts/)|youtu\.be/)([A-Za-z0-9_-]{11})",
                                body.decode("utf-8", "replace"))[:3]:
                _emb.append({"url": "https://www.youtube.com/watch?v=" + v, "snippet": "inside the page " + (r.get("url") or "")[:100]})
        except Exception:
            pass
    res = [r for r in res if _yt_id(r.get("url") or "")] + _emb
    out, seen = [], set()
    for r in res:
        vid = _yt_id(r.get("url") or "")
        if not vid or vid in seen:
            continue
        seen.add(vid)
        c = check("https://www.youtube.com/watch?v=" + vid)
        if c and c.get("kind") == "yt":
            out.append("%d. %s - %s - https://www.youtube.com/watch?v=%s%s" % (
                len(out) + 1, c["title"], c["by"], vid, (" (%s)" % _clip(r.get("snippet"), 160)) if r.get("snippet") else ""))
        if len(out) >= n:
            break
    if not out:
        return ("No YouTube video found and checked for « %s ». Do not give a video link from memory - say you did not find "
                "one, or share a page instead." % q)
    return ("YouTube videos found for « %s » - each checked just now (it exists, it plays inside the chat). You only know "
            "their title and channel, not what is inside. Put the link of the one you share in your message, alone on its line "
            "- it shows as a video they can play:\n%s" % (q, "\n".join(out)))


_GIF_N = {"day": "", "n": 0}
GIPHY_SECRET = r"C:\ProgramData\kino_secret\giphy.json"     # the key lives here only - never in code, Git or a log


def gif(q, lang="fr"):
    """'#gif <what it shows>' -> one GIPHY GIF (rating g only), or None. Capped at 300 searches a day."""
    day = time.strftime("%Y-%m-%d")
    if _GIF_N["day"] != day:
        _GIF_N.update(day=day, n=0)
    if _GIF_N["n"] >= 300:
        return None
    _GIF_N["n"] += 1
    try:
        key = json.load(open(GIPHY_SECRET, encoding="utf-8"))["api_key"]
        st, _, body, _ = _get("https://api.giphy.com/v1/gifs/search?" + urllib.parse.urlencode(
            {"api_key": key, "q": str(q or "")[:50], "limit": 3, "rating": "g", "lang": (lang or "fr")[:2]}), timeout=6)
        for it in (json.loads(body.decode("utf-8", "replace")).get("data") or []):
            im = (it.get("images") or {}).get("fixed_height") or {}
            src = im.get("webp") or im.get("url") or ""
            host = (urllib.parse.urlparse(src).hostname or "").lower()
            if src.startswith("https://") and host.endswith("giphy.com"):
                return {"kind": "gif", "url": src, "id": str(it.get("id") or "")[:40], "title": _clip(it.get("title"), 80),
                        "w": int(im.get("width") or 0), "h": int(im.get("height") or 0)}
    except Exception:
        return None
    return None


# ---------------------------------------------------------------- diagrams
def _num(x):
    try:
        v = float(x)
        return v if v == v and abs(v) < 1e15 else None
    except Exception:
        return None


def chart(spec):
    """'#dessin {json}' -> a safe diagram dict, or None. Kinds:
    bars  {"type":"bars","title":..,"unit":..,"items":[["label", number], ...]}            <= 12 bars
    line  {"type":"line","title":..,"unit":..,"x":["label", ...],"series":[{"name":..,"values":[n, ...]}]}  <= 3 series, 60 points
    steps {"type":"steps","title":..,"items":["first", "then", ...]}                         <= 8 steps
    table {"type":"table","title":..,"cols":["a","b"],"rows":[["x","y"], ...]}               <= 5 columns, 10 rows
    Optional "note" (a source, or "illustration - not real data")."""
    try:
        d = json.loads(spec) if isinstance(spec, str) else dict(spec)
    except Exception:
        try:                                   # a model may wrap it in ```json ... ```
            d = json.loads(re.sub(r"^```\w*|```$", "", str(spec).strip()).strip())
        except Exception:
            return None
    if not isinstance(d, dict):
        return None
    k = str(d.get("type") or ("calc" if str(d.get("kind") or "").lower() in CALC_KINDS else "")).lower()
    out = {"type": k, "title": _clip(d.get("title"), 90), "unit": _clip(d.get("unit"), 28), "note": _clip(d.get("note"), 140)}
    if k == "bars":
        it = []
        for x in (d.get("items") or [])[:12]:
            if isinstance(x, (list, tuple)) and len(x) >= 2 and _num(x[1]) is not None:
                it.append([_clip(x[0], 28), _num(x[1])])
            elif isinstance(x, dict) and _num(x.get("value")) is not None:
                it.append([_clip(x.get("label"), 28), _num(x.get("value"))])
        if len(it) < 1:
            return None
        out["items"] = it
    elif k == "line":
        xs = [_clip(x, 16) for x in (d.get("x") or [])[:60]]
        ser = []
        for s in (d.get("series") or [])[:3]:
            if isinstance(s, dict):
                v = [_num(y) for y in (s.get("values") or [])[:60]]
                if sum(1 for y in v if y is not None) >= 2:
                    ser.append({"name": _clip(s.get("name"), 30), "values": v})
        if not ser:
            return None
        n = max(len(s["values"]) for s in ser)
        out["x"] = (xs + [""] * n)[:n]
        out["series"] = ser
    elif k == "steps":
        it = [_clip(x, 140) for x in (d.get("items") or [])[:8] if str(x or "").strip()]
        if len(it) < 2:
            return None
        out["items"] = it
    elif k == "table":
        cols = [_clip(x, 30) for x in (d.get("cols") or [])[:5]]
        rows = [[_clip(c, 60) for c in (r or [])[:len(cols) or 5]] for r in (d.get("rows") or [])[:10] if isinstance(r, (list, tuple))]
        if not rows:
            return None
        out["cols"], out["rows"] = cols, rows
    elif k == "calc":                          # 2026-12-06 (Communication Excellence): a calculator he plays with - the
        kind = str(d.get("kind") or "").lower()  # maths runs on the phone, from a fixed formula, never from the model
        keys = CALC_KINDS.get(kind)
        if not keys:
            return None
        vals = {}
        for key in keys:
            v = _num(d.get(key))
            vals[key] = max(0.0, min(v, 1e9)) if v is not None else CALC_DEFAULT[kind][key]
        out["kind"], out["vals"] = kind, vals
    else:
        return None
    return out


CALC_KINDS = {"compound": ("start", "monthly", "rate", "years"), "loan": ("amount", "rate", "years"),
              "profit": ("price", "units", "cost")}
CALC_DEFAULT = {"compound": {"start": 1000.0, "monthly": 100.0, "rate": 5.0, "years": 10.0},
                "loan": {"amount": 150000.0, "rate": 3.5, "years": 20.0},
                "profit": {"price": 30.0, "units": 200.0, "cost": 8.0}}


# ---------------------------------------------------------------- real pictures (Wikipedia / Wikimedia Commons)
_IMG_N = {"day": "", "n": 0}
_FREE = ("cc", "public domain", "pd", "gfdl", "attribution", "no restrictions")


def _api(host, **q):
    q.update(format="json", formatversion="2")
    req = urllib.request.Request("https://%s/w/api.php?%s" % (host, urllib.parse.urlencode(q)),   # Wikimedia asks for a
                                 headers={"User-Agent": "KinoChatImageLookup/1.0 (python-urllib)"})  # named client
    for k in range(2):
        try:
            with urllib.request.urlopen(req, timeout=7) as r:
                return json.loads(r.read(600000).decode("utf-8", "replace")) if r.status == 200 else {}
        except urllib.error.HTTPError as e:      # a busy minute at Wikimedia: one short wait, then give up quietly
            if e.code != 429 or k:
                return {}
            time.sleep(2)
    return {}


def _file(name):
    """A Commons file -> picture dict when its licence is free (never 'fair use' pictures), else None."""
    j = _api("commons.wikimedia.org", action="query", titles="File:" + name, prop="imageinfo",
             iiprop="url|extmetadata|mime|size", iiurlwidth=640)
    for p in (j.get("query") or {}).get("pages") or []:
        ii = (p.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata") or {}
        lic = _clip(re.sub(r"<[^>]+>", " ", (md.get("LicenseShortName") or {}).get("value") or ""), 40)
        src = (ii.get("thumburl") or "").split("?utm_")[0]
        host = (urllib.parse.urlparse(src).hostname or "").lower()
        if (not src.startswith("https://") or host not in ("upload.wikimedia.org", "thumb.wikimedia.org") or not lic or "fair" in lic.lower()
                or not any(f in lic.lower() for f in _FREE) or not str(ii.get("mime") or "").startswith("image/")):
            continue
        return {"kind": "img", "url": src, "page": ii.get("descriptionurl") or "", "file": name,
                "by": _clip(re.sub(r"<[^>]+>", " ", (md.get("Artist") or {}).get("value") or ""), 60), "lic": lic,
                "w": int(ii.get("thumbwidth") or 0), "h": int(ii.get("thumbheight") or 0)}
    return None


def image(q, lang="fr", skip=()):
    """'#image <subject>' -> one real picture with its source and free licence, or None. The subject's Wikipedia picture
    first (in his language, then English), else a Commons search. Capped at 300 a day."""
    day = time.strftime("%Y-%m-%d")
    if _IMG_N["day"] != day:
        _IMG_N.update(day=day, n=0)
    if _IMG_N["n"] >= 300:
        return None
    _IMG_N["n"] += 1
    q = str(q or "")[:80]
    skip = {str(x).replace(" ", "_") for x in (skip or ())}
    try:
        for wl in dict.fromkeys([(lang or "fr")[:2], "en"]):
            # the page named exactly like the subject first (« Tour Eiffel »), then the best search hits
            j = _api(wl + ".wikipedia.org", action="query", titles=q, redirects=1, prop="pageimages", piprop="name")
            P = [p for p in (j.get("query") or {}).get("pages") or [] if not p.get("missing")]
            if not any(p.get("pageimage") for p in P):   # no page, or one without a picture (« Saturne » = a list)
                j = _api(wl + ".wikipedia.org", action="query", generator="search", gsrsearch=q, gsrlimit=2,
                         prop="pageimages", piprop="name")
                P = sorted((j.get("query") or {}).get("pages") or [], key=lambda p: p.get("index", 9))
            for p in P:
                if p.get("pageimage") and p["pageimage"].replace(" ", "_") not in skip:   # skip = pictures already shown in this chat
                    f = _file(p["pageimage"])
                    if f:
                        f["title"] = _clip(p.get("title"), 80)
                        return f
        j = _api("commons.wikimedia.org", action="query", list="search", srsearch=q + " filetype:bitmap", srnamespace=6,
                 srlimit=4)
        for r in (j.get("query") or {}).get("search") or []:
            if str(r.get("title") or "").split(":", 1)[-1].replace(" ", "_") in skip:
                continue
            f = _file(str(r.get("title") or "").split(":", 1)[-1])
            if f:
                f["title"] = _clip(q, 80)
                return f
    except Exception:
        return None
    return None
