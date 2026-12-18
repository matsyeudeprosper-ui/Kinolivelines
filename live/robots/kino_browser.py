"""kino_browser.py (2026-11-01, owner: "everything a human can do in front of a computer he should do... under my control").

A real browser (Chromium, headless) that Kino drives during a work session: open a page, click, type, scroll, read, follow
links, take a screenshot - like a person. It runs inside the app (not as his user), so the gate below cannot be bypassed:

  THE GATE  every request the page makes goes through a filter. Reading (GET/HEAD/OPTIONS) to public addresses passes.
            Anything that SENDS (POST/PUT/PATCH/DELETE: forms, sign-ups, posts, uploads, payments) is blocked - unless the
            owner granted a PERMIT for that site (a request card of kind "site"; a permit lasts PERMIT_H hours).
            Private and local addresses are always refused.

His own Windows user has no direct internet at all (firewall rule "Kino - no direct internet"), so the app's tools - kino_web
(search/read) and this browser - are his only way out. The browser files and its profile live in C:\\ProgramData\\kino_browser
(administrators only), never in his world. Log robots/kino_browser.log (git-ignored).
"""
import json, os, re, time, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = r"C:\ProgramData\kino_browser"
WORLD = r"C:\KinoWorld"
LOG = os.path.join(HERE, "kino_browser.log")
PERMITS = os.path.join(HERE, "kino_permits.json")
PERMIT_H = 24
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", os.path.join(BASE, "browsers"))


def _log(line):
    try:
        open(LOG, "a", encoding="utf-8").write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def permits():
    try:
        P = json.load(open(PERMITS, encoding="utf-8"))
    except Exception:
        P = {}
    return {d: t for d, t in P.items() if float(t) > time.time()}


def grant(domain, hours=PERMIT_H):
    d = _dom(domain)
    if not d:
        return None
    P = permits()
    P[d] = time.time() + hours * 3600
    tmp = PERMITS + ".tmp"
    open(tmp, "w", encoding="utf-8").write(json.dumps(P))
    os.replace(tmp, PERMITS)
    _log("PERMIT %s for %d h" % (d, hours))
    return d


def _dom(x):
    x = str(x or "").strip().lower()
    h = urllib.parse.urlparse(x if "//" in x else "https://" + x).hostname or ""
    return h[4:] if h.startswith("www.") else h


def _permitted(host):
    h = (host or "").lower()
    return any(h == d or h.endswith("." + d) for d in permits())


def _site_stop(host, intent):
    """"" or why this send may not happen on this site (kino_site_rules, closed on error)"""
    try:
        import kino_site_rules as KSR
        act = str(intent or "").strip().lower()
        if act in KSR.PUBLIC or not act:
            act = "submit_form"                  # something IS sent: it is judged as a send whatever it was called
        return KSR.enforce(host, act, "kino", via="browser")
    except Exception as e:
        return "site rules unreadable (%s)" % str(e)[:60]


class Browser:
    """one browser for one work session (same thread from open to close)"""

    def __init__(self):
        from playwright.sync_api import sync_playwright
        import kino_web as KW
        self._KW = KW
        self._pw = sync_playwright().start()
        prof = os.path.join(BASE, "profile")
        os.makedirs(prof, exist_ok=True)
        self.ctx = self._pw.chromium.launch_persistent_context(prof, headless=True, viewport={"width": 1280, "height": 900},
                                                               user_agent=KW.UA, accept_downloads=False)
        self.ctx.set_default_timeout(20000)
        self._pub = {}
        self.blocked = []
        self.ctx.route("**/*", self._gate)
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()

    def _public_host(self, url):
        h = urllib.parse.urlparse(url).hostname or ""
        if h not in self._pub:
            self._pub[h] = self._KW._public(url)
        return self._pub[h]

    def _sandbox(self, route, request, local):
        """12-11: a catalogue sandbox address - answered by the local fixture server (its sends land in the sandbox sink)"""
        import urllib.request as _ur
        try:
            rq = _ur.Request(local, data=request.post_data_buffer if request.method.upper() not in ("GET", "HEAD") else None,
                             method=request.method.upper(),
                             headers={k: v for k, v in request.headers.items() if k.lower() in ("content-type", "user-agent", "accept")})
            with _ur.urlopen(rq, timeout=20) as r:
                return route.fulfill(status=r.status, headers={"Content-Type": r.headers.get("Content-Type") or "text/html"}, body=r.read())
        except Exception as e:
            _log("SANDBOX error %s | %s" % (local[:160], str(e)[:120]))
            return route.abort()

    def _gate(self, route, request):
        url, m = request.url, request.method.upper()
        if url.startswith(("data:", "blob:", "about:")):
            return route.continue_()
        try:
            import kino_state as _KS
            _loc = _KS.sandbox_local(url)
        except Exception:
            _loc = ""
        if _loc:
            if m not in ("GET", "HEAD", "OPTIONS"):
                _log("SEND sandbox %s %s" % (m, url[:200]))
            return self._sandbox(route, request, _loc)
        if getattr(self, "test", False) and m not in ("GET", "HEAD", "OPTIONS"):
            # a test job's browser never sends to a real site, whatever the day's permits say
            self.blocked.append("%s %s (test job: sandbox only)" % (m, urllib.parse.urlparse(url).hostname or ""))
            _log("SEND blocked (test job) %s %s" % (m, url[:200]))
            try:
                import kino_state as _KS
                _KS.sink_record("blocked", {"via": "browser", "method": m, "url": url[:300]})
            except Exception:
                pass
            return route.abort()
        if not url.startswith(("http://", "https://")) or not self._public_host(url):
            return route.abort()
        if m in ("GET", "HEAD", "OPTIONS"):
            return route.continue_()
        host = urllib.parse.urlparse(url).hostname or ""
        try:                                   # a site's own sign-up often sends to its API on another host (bsky.app -> bsky.social)
            top = urllib.parse.urlparse(self.page.url).hostname or ""
        except Exception:
            top = ""
        if _permitted(host) or _permitted(top):
            # 2026-12-08 round 3 (review: "enforce recorded website procedures at the actual browser ... boundary"): the day
            # permit says the send was looked at; the SITE'S OWN recorded procedure says whether Kino may do this act there.
            # The act is the code he declared with the step ("act"); a send is never passed as mere reading.
            why = _site_stop(top or host, getattr(self, "intent", ""))
            if why:
                self.blocked.append("%s %s (site rules: %s)" % (m, host, why[:140]))
                _log("SEND blocked (site rules) %s %s | %s" % (m, url[:200], why[:160]))
                return route.abort()
            _log("SEND allowed (permit + site rules) %s %s" % (m, url[:200]))
            return route.continue_()
        self.blocked.append("%s %s" % (m, host))
        _log("SEND blocked %s %s" % (m, url[:200]))
        return route.abort()

    def _settle(self):
        """2026-11-01 (bsky.app came back empty, clicks timed out): app-like sites draw the page with scripts after loading"""
        try:
            self.page.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass
        self.page.wait_for_timeout(800)

    def _find(self, tgt):
        """what a person means by 'click Create account': a visible button or link with that name, else visible text"""
        p = self.page
        if tgt.startswith(("#", ".", "[", "//")):
            return p.locator(tgt).first
        for loc in (p.get_by_role("button", name=tgt, exact=False), p.get_by_role("link", name=tgt, exact=False),
                    p.get_by_text(tgt, exact=False)):
            try:
                for x in loc.all()[:20]:
                    if x.is_visible():
                        return x
            except Exception:
                continue
        return p.get_by_text(tgt, exact=False).first

    def _view(self, n=5000):
        p = self.page
        try:
            t = p.inner_text("body")
        except Exception:
            t = ""
        t = re.sub(r"\n\s*\n+", "\n", t).strip()
        out = "PAGE: %s\nURL: %s\n%s" % (p.title()[:150], p.url[:300], t[:n] + ("\n[... more below - scroll or read]" if len(t) > n else ""))
        if self.blocked:
            out += "\n[the gate blocked %d sending request(s) on this page: %s - open the site first with allow_site]" % (
                len(self.blocked), ", ".join(sorted(set(self.blocked))[:4]))
            self.blocked = []
        return out

    def act(self, j):
        """one browser action from his step -> what he sees"""
        a = str(j.get("do") or j.get("browse") or "").lower()
        p = self.page
        if j.get("act"):                         # what this step IS on the site (a kino_site_rules code), kept until changed
            self.intent = str(j.get("act")).strip().lower()
        try:
            u = str(j.get("url") or "").strip()     # 12-18 (mail test: "links" with a url on a fresh browser read about:blank
            if a in ("read", "links", "source", "scroll", "shot") and u and u.rstrip("/") != (p.url or "").rstrip("/"):
                p.goto(u, wait_until="domcontentloaded")   # and came back empty twice): a url given = that page first
                self._settle()
            if a == "open":
                p.goto(str(j.get("url") or ""), wait_until="domcontentloaded")
                self._settle()
                return self._view()
            if a == "click":
                self._find(str(j.get("target") or "")).click(timeout=8000)
                self._settle()
                return self._view()
            if a == "type":
                tgt = str(j.get("target") or "input")
                loc = p.locator(tgt).first if tgt.startswith(("#", ".", "[", "//", "input", "textarea")) else (
                    p.get_by_label(tgt, exact=False).or_(p.get_by_placeholder(tgt, exact=False)).first)
                loc.fill(str(j.get("text") or ""), timeout=8000)
                return "typed into %s (nothing is sent until a form is submitted - and only on a site opened with allow_site)" % j.get("target")
            if a == "scroll":
                p.mouse.wheel(0, 1800)
                p.wait_for_timeout(800)
                t = p.inner_text("body")
                return t[-5000:]
            if a == "read":
                return self._view(12000)
            if a == "links":
                L = p.eval_on_selector_all("a[href]", "els => els.slice(0, 80).map(e => (e.innerText || '').trim().slice(0, 70) + ' -> ' + e.href)")
                return ("\n".join(x for x in L if x.strip(" ->"))[:6000]
                        or "no links on the page open now (%s)" % (p.url or "nothing open - open a page first"))
            if a == "source":                    # 12-18 (mail test: a web studio asked for "the exact code changes" - he could
                # read a page's words and links, never its code): the page's HTML as served now (inline styles and scripts
                # included) plus the addresses of its linked stylesheets/scripts (open those with fetch); long pages by "start"
                try:
                    st = max(0, int(j.get("start") or 0))
                except Exception:
                    st = 0
                h = p.content()
                ext = p.eval_on_selector_all("link[rel=stylesheet][href], script[src]",
                                             "els => els.slice(0, 30).map(e => e.href || e.src)")
                part = h[st:st + 12000]
                more = (" ... (%d of %d characters - continue with \"start\": %d)" % (st + len(part), len(h), st + len(part))
                        if st + len(part) < len(h) else "")
                return ("SOURCE of %s (characters %d-%d of %d)%s\n%s%s" % (
                    p.url, st, st + len(part), len(h),
                    ("\nlinked files: " + " | ".join(ext)) if ext else "", part, more))
            if a == "back":
                p.go_back()
                return self._view()
            if a == "shot":
                fn = os.path.join(WORLD, "lab", "screens", time.strftime("%Y%m%d_%H%M%S") + ".png")
                os.makedirs(os.path.dirname(fn), exist_ok=True)
                p.screenshot(path=fn)
                return "screenshot saved: %s" % fn
            return "unknown browser action (open, click, type, scroll, read, links, source, back, shot)"
        except Exception as e:
            return "browser: %s" % str(e).split("\n")[0][:300]

    def close(self):
        for f in (lambda: self.ctx.close(), lambda: self._pw.stop()):
            try:
                f()
            except Exception:
                pass
