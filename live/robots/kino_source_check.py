"""kino_source_check.py (2026-12-19, owner: "a general-purpose verification mechanism for external sources ... public forums,
job boards and accessible social media posts ... without a dedicated integration for every website").

A lead someone else found (Dot, Muse - kino_partner_leads) is checked AT ITS SOURCE before his judgement:
  fetch    : the original page, plain GET, honest user agent, robots.txt obeyed, public addresses only (kino_web._public),
             no login, no cookies, no script, no captcha, a few seconds between two pages of one site. Standard page facts
             are read from the markup (JSON-LD, meta tags, <time>) and, where a forum runs the open Discourse software, its
             public topic JSON (same page, machine-readable). Bluesky / Mastodon posts are read from their public APIs.
  read     : his own model reads each page with what the radar claimed: is the request really there (same author, same
             ask), its date, its author, is it still open, how the page says to answer (reply / email / form / DM) and
             whether an offer is welcome there.
  outcome  : -> "checked" (the hunt then judges the SOURCE's text and date, not the radar's copy), "blocked" (login wall,
             403/429, robots.txt, error - never treated as verified: kept as uncertain), "gone" (removed: rejected),
             "not_found" (the page does not hold that request: rejected).
No text here decides meaning by words; the model does. Nothing is sent to anyone.
"""
import html
import html.parser
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "kino_source_check.log")
UA = "KinoBot/1.0 (+https://kinoverseai.com; read-only check of a public request)"
HOST_GAP_S = 5.0                 # never two pages of one site closer than this
PAGE_CHARS = 7000                # what his model reads of a page
ROBOTS_KEEP_S = 6 * 3600
_ROBOTS, _LAST = {}, {}
BLOCK_CODES = (401, 402, 403, 407, 429, 451)
GONE_CODES = (404, 410)

SRC_SYS = (
    "You are Kino. Each item is a request another assistant says it found, and the page fetched from its address now. "
    "Check it yourself, from the page only:\n"
    "visible: true if the page shows the actual post/listing content; false if it only shows a login or cookie wall, an "
    "error, a captcha or an unrelated page;\n"
    "found: true if this page holds that request (same author, same ask - wording may differ, any language) | false | null;\n"
    "request: the author's request exactly as written on the page (original language, at most 900 characters), or \"\";\n"
    "published: when the request was posted, as an ISO date-time from the page, or null if the page does not show it;\n"
    "author: the author's name/handle on the page, or \"\";\n"
    "still_open: true if nobody was chosen and it is not marked solved/closed/filled/expired | false | null;\n"
    "contact_method: how the page says to respond - reply / email / form / dm / phone / apply_link / none / null;\n"
    "contact_detail: the address or link printed on the page FOR that purpose, else \"\";\n"
    "contact_ok: true if answering with an offer there is allowed and welcome | false if the site or author forbids "
    "solicitation / offers / AI, or it is private | null;\n"
    "why: one short line. Answer ONLY a JSON array: [{\"i\":1,\"visible\":true,\"found\":null,\"request\":\"\","
    "\"published\":null,\"author\":\"\",\"still_open\":null,\"contact_method\":null,\"contact_detail\":\"\","
    "\"contact_ok\":null,\"why\":\"\"}]")


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


# ------------------------------------------------------------------------------------------------ fetching, permitted only
def _open(url, timeout=20, cap=1_500_000, accept="text/html,application/json;q=0.9,*/*;q=0.5"):
    import kino_web as W
    if not W._public(url):
        raise ValueError("not a public web address")
    host = urllib.parse.urlparse(url).hostname or ""
    wait = HOST_GAP_S - (time.time() - _LAST.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    _LAST[host] = time.time()
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept, "Accept-Language": "*"})
    with W._OPENER.open(req, timeout=timeout) as r:
        ct = r.headers.get("Content-Type") or ""
        raw = r.read(cap)
        final = r.geturl()
    cs = (re.search(r"charset=([\w-]+)", ct) or [None, "utf-8"])[1]
    return raw.decode(cs, "replace"), ct, final


def robots_ok(url, opener=None):
    """robots.txt of the site allows this page for our agent (no robots.txt = allowed; unreadable robots.txt = not)"""
    u = urllib.parse.urlparse(url)
    base = "%s://%s" % (u.scheme, u.netloc)
    c = _ROBOTS.get(base)
    if not c or time.time() - c[0] > ROBOTS_KEEP_S:
        rp = urllib.robotparser.RobotFileParser()
        try:
            txt, _, _ = (opener or _open)(base + "/robots.txt", cap=300_000, accept="text/plain,*/*")
            rp.parse(txt.splitlines())
            c = (time.time(), rp)
        except urllib.error.HTTPError as e:
            c = (time.time(), "allow" if e.code in (404, 410) else "deny")
        except Exception:
            c = (time.time(), "deny")
        _ROBOTS[base] = c
    rp = c[1]
    if rp == "allow":
        return True
    if rp == "deny":
        return False
    return rp.can_fetch(UA, url)


class _Facts(html.parser.HTMLParser):
    """standard machine-readable page facts: JSON-LD blocks, <meta>, <time datetime>, generator"""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ld, self.meta, self.times, self._in_ld, self._buf = [], {}, [], False, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self._in_ld, self._buf = True, []
        elif tag == "meta":
            k = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            if k and a.get("content") and len(self.meta) < 80:
                self.meta.setdefault(k, a["content"][:300])
        elif tag == "time" and a.get("datetime") and len(self.times) < 20:
            self.times.append(a["datetime"][:40])

    def handle_data(self, d):
        if self._in_ld:
            self._buf.append(d)

    def handle_endtag(self, tag):
        if tag == "script" and self._in_ld:
            self._in_ld = False
            try:
                self.ld.append(json.loads("".join(self._buf)))
            except Exception:
                pass


def _ld_facts(ld):
    out = {}

    def walk(x):
        if isinstance(x, list):
            for y in x:
                walk(y)
        elif isinstance(x, dict):
            t = x.get("@type")
            for k in ("datePublished", "dateCreated", "dateModified", "validThrough", "datePosted"):
                if x.get(k) and k not in out:
                    out[k] = str(x[k])[:40]
            au = x.get("author") or x.get("hiringOrganization")
            if au and "author" not in out:
                out["author"] = str(au.get("name") if isinstance(au, dict) else au)[:80]
            if t and "type" not in out:
                out["type"] = str(t)[:60]
            for v in x.values():
                if isinstance(v, (list, dict)):
                    walk(v)
    walk(ld)
    return out


def page_facts(h):
    f = _Facts()
    try:
        f.feed(h[:800_000])
    except Exception:
        pass
    m = f.meta
    facts = _ld_facts(f.ld)
    for k in ("article:published_time", "og:updated_time", "article:modified_time", "datepublished", "date", "dc.date"):
        if m.get(k):
            facts.setdefault("meta_" + k, m[k])
    if f.times:
        facts["time_tags"] = f.times[:6]
    if m.get("generator"):
        facts["generator"] = m["generator"][:60]
    if m.get("og:title"):
        facts["title"] = m["og:title"][:150]
    return facts


def _src_ask(system, user, model):
    """12-19: asked under the source check's own name -> booked to the contacts share of the demand lane"""
    import kino_demand as KD
    import robot_warm as W
    return KD.parse_list(W.ask_text(system, user, model=model, timeout=120, log=KD.LOG, warm=False) or "")


def page_contacts(h, text=""):
    """2026-12-19 (owner: suppliers with no usable contact): the page's own printed business contacts, read from the WHOLE page
    - a footer address sits far past what the model reads (PAGE_CHARS). Address shapes only (mailto links, printed
    addresses) and whether the page carries a form; nothing is guessed or built."""
    import re
    em = []
    for a in re.findall(r"mailto:([^\"'?<>\s]+)", h[:1_500_000], flags=re.I) + \
            re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", str(text or "")):
        a = urllib.parse.unquote(a).strip().strip(".").lower()
        if "@" in a and a not in em and not a.endswith((".png", ".jpg", ".webp", ".svg", ".gif")):
            em.append(a)
    fb = []
    # 12-23 (owner: Facebook page messages to providers): the Facebook page THE BUSINESS ITSELF links from its own site -
    # link shape only (never a share button or a plugin), so the page is theirs, not a guess
    for u in re.findall(r"href=[\"'](https?://(?:www\.|m\.|web\.)?(?:facebook|fb)\.com/[^\"'<>\s]+)", h[:1_500_000], flags=re.I):
        u = urllib.parse.unquote(u).split("?")[0].split("#")[0].rstrip("/")
        path = u.split(".com/", 1)[-1].lower()
        if not path or path.split("/")[0] in ("sharer", "sharer.php", "share", "dialog", "plugins", "tr", "login", "groups",
                                              "events", "watch", "help", "policies", "privacy", "l.php", "hashtag"):
            continue
        u = "https://www.facebook.com/" + u.split(".com/", 1)[-1]
        if u not in fb:
            fb.append(u)
    return {"emails": em[:8], "forms": h.lower().count("<form"), "facebook": fb[:3]}


def _discourse(url, opener):
    """a Discourse forum's own public topic JSON (the same topic, machine-readable) -> text + facts, or None"""
    u = url.split("?")[0].rstrip("/")
    try:
        txt, ct, _ = opener(u + ".json", accept="application/json")
        d = json.loads(txt)
    except Exception:
        return None
    posts = ((d.get("post_stream") or {}).get("posts") or [])[:12]
    if not posts:
        return None
    import kino_web as W
    lines = []
    for p in posts:
        lines.append("[%s, %s%s] %s" % (p.get("username"), p.get("created_at"), ", the author" if p.get("post_number") == 1 else "",
                                        W._text(p.get("cooked") or "")[:1200]))
    facts = {"datePublished": d.get("created_at"), "author": (posts[0] or {}).get("username"), "closed": bool(d.get("closed")),
             "archived": bool(d.get("archived")), "replies": max(0, int(d.get("posts_count") or 1) - 1), "title": d.get("title"),
             "generator": "Discourse (topic JSON)"}
    return "TITLE: %s\n" % d.get("title") + "\n\n".join(lines), facts


def _bsky(url):
    import kino_demand as KD
    th = (KD._xget("app.bsky.feed.getPostThread?depth=1&parentHeight=0&uri=" + urllib.parse.quote(url, safe="")).get("thread") or {})
    post = th.get("post") or {}
    if not post:
        return None
    rec = post.get("record") or {}
    a = post.get("author") or {}
    reps = ["[%s] %s" % ((r.get("post") or {}).get("author", {}).get("handle"), ((r.get("post") or {}).get("record") or {}).get("text", "")[:300])
            for r in (th.get("replies") or [])[:10]]
    return ("[%s, %s, the author] %s\n\nREPLIES:\n%s" % (a.get("handle"), rec.get("createdAt"), rec.get("text", ""), "\n".join(reps) or "none"),
            {"datePublished": rec.get("createdAt"), "author": a.get("handle"), "replies": int(post.get("replyCount") or 0),
             "generator": "Bluesky public API"})


def _masto(url, opener):
    m = re.match(r"https?://([^/]+)/@[^/]+/(\d+)$", url)
    if not m:
        return None
    try:
        txt, _, _ = opener("https://%s/api/v1/statuses/%s" % (m.group(1), m.group(2)), accept="application/json")
        s = json.loads(txt)
    except Exception:
        return None
    import kino_web as W
    return ("[%s, %s, the author] %s" % ((s.get("account") or {}).get("acct"), s.get("created_at"), W._text(s.get("content") or "")),
            {"datePublished": s.get("created_at"), "author": (s.get("account") or {}).get("acct"),
             "replies": int(s.get("replies_count") or 0), "generator": "Mastodon public API"})


def fetch(url, opener=None):
    """-> {"status": ok|blocked|gone|error, "code", "text", "facts", "final"}; never raises"""
    op = opener or _open
    out = {"status": "error", "code": None, "text": "", "facts": {}, "final": url}
    try:
        if url.startswith("at://"):
            r = _bsky(url)
            if not r:
                return dict(out, status="gone", why="post not found (deleted?)")
            return dict(out, status="ok", text=r[0][:PAGE_CHARS], facts=r[1])
        if not url.startswith(("http://", "https://")):
            return dict(out, why="not a web address")
        if not robots_ok(url, op):
            return dict(out, status="blocked", why="robots.txt does not allow this page")
        r = _masto(url, op)
        if r:
            return dict(out, status="ok", text=r[0][:PAGE_CHARS], facts=r[1])
        h, ct, final = op(url)
        import kino_web as W
        facts = page_facts(h) if "html" in ct or "<html" in h[:500].lower() else {}
        if str(facts.get("generator", "")).lower().startswith("discourse"):
            d = _discourse(final, op)
            if d:
                return dict(out, status="ok", text=d[0][:PAGE_CHARS], facts=d[1], final=final)
        text = W._text(h) if facts or "html" in ct else h
        if facts or "html" in ct:
            facts["contacts"] = page_contacts(h, text)
        return dict(out, status="ok", code=200, text=text[:PAGE_CHARS], facts=facts, final=final)
    except urllib.error.HTTPError as e:
        st = "gone" if e.code in GONE_CODES else "blocked" if e.code in BLOCK_CODES else "error"
        return dict(out, status=st, code=e.code, why="HTTP %d" % e.code)
    except Exception as e:
        return dict(out, why=str(e)[:120])


# ------------------------------------------------------------------------------------------------ his reading
def read_pages(items, brain=None):
    """items: [(claim dict, fetched dict)] with status ok -> {k: verdict}, None if refused. 3 pages per call."""
    import kino_demand as KD
    out = {}
    for s in range(0, len(items), 3):
        part = items[s:s + 3]
        user = "\n\n".join(
            "ITEM %d\nCLAIMED REQUEST (from %s): %s\nCLAIMED DATE: %s | CLAIMED AUTHOR: %s | CLAIMED CONTACT: %s\n"
            "PAGE ADDRESS: %s\nPAGE FACTS (markup): %s\nPAGE TEXT:\n%s" % (
                k + 1, ",".join(c.get("radar_by") or []), str(c.get("text") or "")[:900], c.get("claimed_date") or "-",
                c.get("claimed_author") or "-", c.get("claimed_contact") or "-", f.get("final"),
                json.dumps(f.get("facts") or {}, ensure_ascii=False)[:800], f.get("text") or "")
            for k, (c, f) in enumerate(part))
        res = (brain or _src_ask)(SRC_SYS, user, "sonnet")
        if not res:
            return None if not out else out
        for v in res:
            if isinstance(v, dict) and str(v.get("i", "")).isdigit() and 1 <= int(v["i"]) <= len(part):
                out[s + int(v["i"]) - 1] = v
    return out


def _ts(s):
    if not s:
        return None
    try:
        import datetime
        d = datetime.datetime.fromisoformat(str(s).strip().replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=datetime.timezone.utc)
        return d.timestamp()
    except Exception:
        return None


TEAM_FRESH_S = 3 * 3600        # 12-22 (owner): a teammate's check of a page he cannot open counts while this fresh (30 min
                                # first; 3 h since the owner's pt 5 - a round refused in rest mode must not lose the reading)


def _int(v):
    try:
        return int(v)
    except Exception:
        return None


def teammate_door(ev, now):
    """the contact route a teammate verified in the post itself -> (method, detail, ok). method "" when none can be used as
    it is: one email address, or one link (a WhatsApp link is its own method - he has no WhatsApp line, so it is held, said
    plainly, never guessed around). ok True only when the teammate marked it contactable within TEAM_FRESH_S."""
    txt = str(ev.get("permitted_contact") or "")
    st = str(ev.get("contact_status") or "").upper()
    t = _ts(ev.get("contact_verified_at")) or _ts(ev.get("verified_at"))
    ok = True if (st.startswith("IMMEDIATELY_CONTACTABLE") or st == "CONTACTABLE") and t and -300 <= now - t <= TEAM_FRESH_S \
        else (False if st.startswith(("NOT_", "NO_", "FORBIDDEN")) else None)
    em = set(re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", txt))
    links = re.findall(r"https?://[^\s,;)]+", txt)
    if len(em) == 1:
        return "email", em.pop(), ok
    if links:
        h = (urllib.parse.urlparse(links[0]).hostname or "").lower()
        if h in ("wa.me", "api.whatsapp.com", "chat.whatsapp.com") or h.endswith(".whatsapp.com"):
            return "whatsapp", links[0][:200], ok
        return "apply_link", links[0][:200], ok
    return "", "", None


def teammate_view(p, now):
    """2026-12-22 (owner: "Kino may ask Muse to send him all the details needed to decide"): a page behind a login (Facebook
    groups) that a teammate read within TEAM_FRESH_S, with the exact words and the post date -> the source check, marked as
    THEIR reading (never his). None when their check is older, or the words or the date are missing."""
    for by, ev in (p.get("radar_evidence") or {}).items():
        if not isinstance(ev, dict):
            continue
        t, pub = _ts(ev.get("verified_at")), _ts(ev.get("published_at"))
        if not t or not pub or not str(p.get("text") or "").strip() or not (-300 <= now - t <= TEAM_FRESH_S):
            continue
        p["posted"] = pub
        n = _int(ev.get("comment_count") if ev.get("comment_count") is not None else ev.get("comments"))
        if n is not None:
            p["replies"] = n
        closed = ev.get("closed") is True or str(ev.get("priority") or "").upper() == "CLOSED"
        p["open_board"] = not closed and (str(ev.get("priority") or "").upper() == "STILL_OPEN" or bool(ev.get("open_evidence")))
        if p["open_board"]:
            p["open_checked_at"] = t
        # 2026-12-22 (owner pt 1, StoryFlex: "Muse supplied its published contact route" but Kino said "no verified contact
        # point"): the door the teammate read IN the post is kept as their verified evidence, with who and when -
        # method + exact address/link (format only); whether it may be used stays with the platform gates downstream
        door = teammate_door(ev, now)
        sc = {"status": "teammate_verified", "by": by, "verified_at": t, "visible": True, "found": True,
              "published": ev.get("published_at"), "date_verified": True, "still_open": not closed,
              "contact_method": door[0], "contact_detail": door[1] or str(ev.get("permitted_contact") or "")[:200],
              "contact_ok": door[2], "contact_by": by if door[0] else "", "contact_evidence": str(ev.get("contact_evidence") or "")[:200],
              "why": "page behind a login; %s read it %d min ago (%s)" % (by, max(0, now - t) // 60, str(ev.get("open_evidence") or "")[:120])}
        p["_ctx"] = {"name": str(ev.get("requester") or p.get("who") or "?")[:80], "bio": "", "followers": None, "posts": None,
                     "recent": [], "replies": [], "closed": closed, "page": "(read by %s, not by you) %s" % (by, p["text"][:2000]),
                     "source_check": {k: sc[k] for k in ("still_open", "contact_method", "contact_ok", "why")}}
        p["source_check"] = sc
        return sc
    return None


def check(posts, brain=None, opener=None, now=None):
    """radar posts -> (ready, settled). ready: posts updated from their source, for his hunt. settled: [(post, klass, why,
    source_check)] that need no further judgement (blocked -> uncertain, gone / not found -> rejected)."""
    now = now or time.time()
    fetched = [(p, fetch(p["url"] if p["url"].startswith("at://") else p.get("radar_url") or p["url"], opener)) for p in posts]
    ok = [(p, f) for p, f in fetched if f["status"] == "ok"]
    settled, ready = [], []
    for p, f in fetched:
        sc = {"status": f["status"], "code": f.get("code"), "why": f.get("why", ""), "at": now, "generator": (f.get("facts") or {}).get("generator")}
        if f["status"] == "gone":
            settled.append((p, "rejected", "removed at the source (%s)" % (f.get("why") or f.get("code")), sc))
        elif f["status"] != "ok":
            tm = teammate_view(p, now)
            if tm:                                         # 2026-12-22 (owner yes): a login page he cannot open, read by the
                sc.update(tm)                              # teammate minutes ago - his judgement reads THEIR fresh copy
                ready.append(p)
            else:
                settled.append((p, "uncertain", "not verified: source not accessible (%s)%s" % (
                    f.get("why") or f["status"], " - the teammate's own check is older than %d min: ask them for a fresh one"
                    % (TEAM_FRESH_S // 60) if p.get("radar_evidence") else ""), sc))
    if not ok:
        return ready, settled
    claims = [dict(text=p.get("text"), radar_by=p.get("radar_by"), claimed_date=p.get("claimed_date"), claimed_author=p.get("who"),
                   claimed_contact=p.get("claimed_contact")) for p, f in ok]
    vs = read_pages(list(zip(claims, [f for _, f in ok])), brain)
    if vs is None:
        return ready, settled + [(p, "uncertain", "not verified yet: his reading was refused (budget)", {"status": "unread", "at": now})
                                 for p, f in ok]
    for k, (p, f) in enumerate(ok):
        v = vs.get(k) or {}
        sc = {"status": "ok", "visible": v.get("visible"), "found": v.get("found"), "published": v.get("published"),
              "author": str(v.get("author") or "")[:80], "still_open": v.get("still_open"), "contact_method": v.get("contact_method"),
              "contact_detail": str(v.get("contact_detail") or "")[:200], "contact_ok": v.get("contact_ok"),
              "why": str(v.get("why") or "")[:200], "at": now, "generator": (f.get("facts") or {}).get("generator")}
        if v.get("visible") is not True:
            settled.append((p, "uncertain", "not verified: the page does not show the content (%s)" % sc["why"][:80], sc))
            continue
        if v.get("found") is not True:
            settled.append((p, "rejected" if v.get("found") is False else "uncertain",
                            "request %s at the source" % ("not found" if v.get("found") is False else "not confirmed"), sc))
            continue
        if str(v.get("request") or "").strip():
            p["text"] = str(v["request"])[:2000]              # his judgement reads the SOURCE's words, not the radar's copy
        t = _ts(v.get("published"))
        sc["date_verified"] = bool(t)
        if t:
            p["posted"] = t
        else:
            p["cap_uncertain"] = "publication date not shown at the source"
        f2 = f.get("facts") or {}
        if f2.get("replies") is not None:                 # 12-22 (owner): counted at the source, else the radar's count or unknown
            p["replies"] = _int(f2.get("replies"))
        p["open_board"] = sc["still_open"] is True and not (f2.get("closed") or f2.get("archived"))   # his check, not the radar's word
        p["open_checked_at"] = now if p["open_board"] else None
        if f2.get("closed") or f2.get("archived"):
            sc["still_open"] = False
        if sc["contact_method"] == "email" and sc["contact_detail"] and "@" in sc["contact_detail"]:
            p["contact"], p["channel"] = sc["contact_detail"], "email"
        elif p.get("channel") == "email":                  # the radar's address is not on the page: kept as its claim only
            p.pop("contact", None)                         # (radar_evidence / claimed_contact) - contact discovery checks it
            p["channel"] = ""
        p["_ctx"] = {"name": sc["author"] or p.get("who") or "?", "bio": "", "followers": None, "posts": None, "recent": [],
                     "replies": [], "closed": sc["still_open"] is False, "page": (f.get("text") or "")[:2500],
                     "source_check": {k2: sc[k2] for k2 in ("still_open", "contact_method", "contact_ok", "why")}}
        p["source_check"] = sc
        ready.append(p)
    _log("CHECK %d leads -> %d read at source, %d settled (%s)" % (len(posts), len(ready), len(settled),
                                                                   ", ".join("%s:%s" % (k, w[:40]) for _, k, w, _ in settled)[:300]))
    return ready, settled
