"""2026-12-16 (owner point 5): Kino's genuine portfolio - only real things, shown honestly.

Two kinds of entry, never mixed up on the page:
  customer work   a deal whose work is COMPLETED in the register (kino_register.complete) AND the customer's own written
                  permission to show it (their words, from their address, written after the delivery, read by a model as a
                  clear yes). Their name is never shown - only the kind of work, the country/trade label Kino gives, the link.
  sample          something Kino built himself as a demonstration (no customer); always labelled "sample, no customer".
Nothing is invented: no testimonial text, no figures, no logos. withdraw() removes an entry at once (a customer changes
their mind). The site generator reads public().

  add_customer(who, title, url, quote, ref="", label="")   who = the deal id / customer email / name in the register
  add_sample(title, url, what)
  withdraw(id, why)
  public() -> [entries shown on the site]
Store: kino_portfolio.json (private)."""
import json, os, subprocess, sys, threading, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_portfolio.json")
_LK = threading.Lock()
JUDGE = None            # tests: fn(words, terms) -> True/False/None
FETCH = None            # tests: fn(url) -> http code


def _load():
    try:
        with open(STORE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"items": []}


def _save(d):
    tmp = STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STORE)


def _code(url):
    if FETCH:
        return FETCH(url)
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 kino-portfolio"}), timeout=20)
        return r.status
    except Exception as e:
        return getattr(e, "code", 0)


def _permits(words, terms):
    if JUDGE is not None:
        return JUDGE(words, terms)
    try:
        import robot_warm as W
        j = W.ask_json("You check a customer's own words for a small business. Does this message CLEARLY and EXPLICITLY allow "
                       "the business to show the work below publicly (portfolio, examples, website)? A plain yes to that "
                       "question counts. Thanks, praise, a maybe, or a yes to something else do NOT. "
                       'Answer only JSON: {"yes": true or false, "why": "a few words"}',
                       "WHAT WOULD BE SHOWN: %s\n\nTHEIR MESSAGE (their own words):\n%s" % (str(terms)[:600], str(words)[:1500]),
                       models=("sonnet", "haiku"), timeout=90, warm=False)
        return bool(j.get("yes")) if isinstance(j, dict) and "yes" in j else None
    except Exception:
        return None


def _url_ok(url):
    u = str(url or "").strip()
    if not u.startswith("https://"):
        return "", "give the https:// link of the work"
    c = _code(u)
    if c != 200:
        return "", "the link does not open (HTTP %s) - publish it first" % c
    return u, ""


def add_customer(who, title, url, quote, ref="", label=""):
    import kino_register as R
    D = R._deals()
    x = R._find(D, who) or next((d for d in D.get("deals") or [] if not d.get("test") and (
        R._norm(d.get("name")) == R._norm(who) or R._deal_email(d) == str(who).strip().lower())), None)
    if not x or x.get("test") or x.get("sandbox"):
        return {"ok": False, "why": "no real deal for %s in the register" % who}
    done = R._delivered_t(x)
    if str(x.get("work")) != "completed":
        return {"ok": False, "why": "the work for this deal is not completed in the register yet - only finished work is shown"}
    u, why = _url_ok(url)
    if not u:
        return {"ok": False, "why": why}
    addr = R._deal_email(x)
    q = R._norm(quote)
    if len(q) < 2 or not addr:
        return {"ok": False, "why": "copy their own words giving permission (from their email or chat) - permission must be written"}
    msgs = [m for m in R._their_messages(addr) if q in R._norm(R._own_words(m["text"]))]
    if ref:
        msgs = [m for m in msgs if not m["ref"] or ref in m["ref"] or m["ref"] in ref] or msgs
    if not msgs:
        return {"ok": False, "why": "those words are not in any message %s sent us - copy their exact words" % addr}
    hit = msgs[-1]
    if done and hit["t"] < done:
        return {"ok": False, "why": "their message was written before the delivery - ask them, once the work is delivered"}
    terms = "%s (%s), shown without the customer's name" % (title, u)
    yes = _permits(R._own_words(hit["body"] or hit["text"]), terms)
    if yes is None:
        return {"ok": False, "why": "their words could not be read just now - try again in a moment"}
    if not yes:
        return {"ok": False, "why": "their message does not clearly allow showing it - ask them plainly, or leave it out"}
    e = {"id": "pf%d" % (int(time.time() * 1000) % 10 ** 10), "kind": "customer", "title": str(title)[:90], "url": u,
         "label": str(label)[:60], "deal": x.get("id"), "permission": {"t": hit["t"], "ref": hit["ref"], "source": hit["source"],
                                                                         "quote": str(quote)[:300]}, "t": time.time()}
    with _LK:
        d = _load()
        d["items"] = [y for y in d["items"] if not (y.get("deal") == e["deal"] and y.get("url") == u)] + [e]
        _save(d)
    return {"ok": True, "id": e["id"]}


def add_sample(title, url, what=""):
    u, why = _url_ok(url)
    if not u:
        return {"ok": False, "why": why}
    e = {"id": "pf%d" % (int(time.time() * 1000) % 10 ** 10), "kind": "sample", "title": str(title)[:90], "url": u,
         "what": str(what)[:160], "t": time.time()}
    with _LK:
        d = _load()
        d["items"] = [y for y in d["items"] if y.get("url") != u] + [e]
        _save(d)
    return {"ok": True, "id": e["id"]}


def withdraw(pid, why=""):
    hosted = ""
    with _LK:
        d = _load()
        n = len(d["items"])
        for y in d["items"]:
            if y.get("id") == pid and not y.get("withdrawn"):
                y["withdrawn"] = {"t": time.time(), "why": str(why)[:200]}
                hosted = y.get("hosted") or ""
                n -= 1
        _save(d)
    if hosted:                                  # his own demonstration page comes down too
        import shutil
        shutil.rmtree(os.path.join(SAMPLES_DIR, hosted), ignore_errors=True)
        _deploy_samples()
    return {"ok": n < len(d["items"])}


# 2026-12-17 (owner: "Kino builds his own portfolio - a website, a before/after correction, a business card, a flyer, a small
# automation tool, a data-processing example - clearly labelled as demonstrations"): his folder is hosted with the others on
# one demonstration site, every page carrying a visible demonstration band
SAMPLES_DIR = r"C:\KinoWorld\samples_site"
BAND = ('<!--kino-demo-band--><div style="position:sticky;top:0;z-index:99999;background:#1f2937;color:#fff;font:14px/1.4 '
        'system-ui,sans-serif;padding:8px 12px;text-align:center">Demonstration made by Kino (Kinoverse) - not a real customer. '
        '<a href="https://kinoverseai.com/" style="color:#93c5fd">kinoverseai.com</a></div>')


def _slug(s):
    import re
    return re.sub(r"[^a-z0-9]+", "-", str(s or "").lower()).strip("-")[:40] or "sample"


def _band(html):
    if "<!--kino-demo-band-->" in html:
        return html
    import re
    m = re.search(r"<body[^>]*>", html, re.I)
    return html[:m.end()] + BAND + html[m.end():] if m else BAND + html


def _deploy_samples():
    import kino_cf as KCF
    os.makedirs(SAMPLES_DIR, exist_ok=True)
    idx = os.path.join(SAMPLES_DIR, "index.html")
    names = sorted(n for n in os.listdir(SAMPLES_DIR) if os.path.isdir(os.path.join(SAMPLES_DIR, n)))
    with open(idx, "w", encoding="utf-8") as f:
        f.write('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                '<title>Kino - demonstrations</title><body style="font-family:system-ui;max-width:640px;margin:40px auto;padding:0 16px">'
                + BAND + '<h1>Demonstrations by Kino</h1><ul>%s</ul></body>' % "".join(
                    '<li><a href="/%s/">%s</a></li>' % (n, n) for n in names))
    return KCF.deploy("samples", SAMPLES_DIR)


def host_sample(folder, title, what=""):
    """publish a folder of his world as a labelled demonstration, then list it in the portfolio"""
    import shutil
    src = os.path.realpath(str(folder or ""))
    if not src.startswith(os.path.realpath(r"C:\KinoWorld")) or not os.path.isfile(os.path.join(src, "index.html")):
        return {"ok": False, "why": "give the folder of your world that holds the demonstration (with an index.html)"}
    files = [os.path.join(dp, f) for dp, _d, fn in os.walk(src) for f in fn]
    if len(files) > 60 or sum(os.path.getsize(f) for f in files) > 15_000_000:
        return {"ok": False, "why": "too big for a demonstration (60 files, 15 MB at most)"}
    if not str(title or "").strip():
        return {"ok": False, "why": "give it a title"}
    slug = _slug(title)
    dst = os.path.join(SAMPLES_DIR, slug)
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst)
    for dp, _d, fn in os.walk(dst):
        for f in fn:
            if f.lower().endswith((".html", ".htm")):
                p = os.path.join(dp, f)
                h = open(p, encoding="utf-8", errors="replace").read()
                open(p, "w", encoding="utf-8").write(_band(h))
    r = _deploy_samples()
    if not r.get("ok"):
        return {"ok": False, "why": "not hosted: %s" % r.get("err")}
    url = r["url"].rstrip("/") + "/%s/" % slug
    for _i in range(8):
        if _code(url) == 200:
            break
        time.sleep(10)
    a = add_sample(title, url, what)
    if a.get("ok"):
        with _LK:
            d = _load()
            for y in d["items"]:
                if y["id"] == a["id"]:
                    y["hosted"] = slug
            _save(d)
        a["url"] = url
    return a


def public():
    return [y for y in _load()["items"] if not y.get("withdrawn")]


# 2026-12-17 (owner: "ensure that adding or withdrawing a portfolio entry actually updates the public website"): every change
# rebuilds kinoverseai.com, deploys it, then reads the live page until the change is really there - the result is kept
SITE_OUT = r"C:\KinoWorld\projects\kinoverse\site"
BUILDER = os.path.join(HERE, "..", "review", "build_kinoverse_site.py")
LIVE = "https://kinoverseai.com/"
_PUB, _AGAIN = threading.Lock(), [False]


def _build():
    r = subprocess.run([sys.executable, "-X", "utf8", BUILDER, SITE_OUT], capture_output=True, text=True, timeout=240)
    return r.returncode == 0, (r.stderr or r.stdout or "")[-200:]


def _deploy():
    import kino_cf as KCF
    r = KCF.deploy("kinoverse", SITE_OUT)
    return bool(r.get("ok")), str(r.get("err") or "")[:200]


def _fetch(url):
    req = urllib.request.Request(url + "?pf=%d" % time.time(), headers={"User-Agent": "Mozilla/5.0 kino-portfolio-check",
                                                                        "Cache-Control": "no-cache"})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")


def _live_matches(tries=12, gap=15):
    want = {y["id"] for y in public()}
    gone = {y["id"] for y in _load()["items"] if y.get("withdrawn")}
    for i in range(tries):
        try:
            h = _fetch(LIVE) + _fetch(LIVE + "fr/")
            if all(('data-pf="%s"' % w) in h for w in want) and not any(('data-pf="%s"' % g) in h for g in gone):
                return True, ""
        except Exception as e:
            last = str(e)[:120]
        time.sleep(gap if i < tries - 1 else 0)
    return False, "the live site does not show the change yet"


def _publish_once():
    ok, why = _build()
    if ok:
        ok, why = _deploy()
    if ok:
        ok, why = _live_matches()
    st = {"t": time.time(), "ok": ok, "why": "" if ok else ("not on the site: " + why)}
    with _LK:
        d = _load()
        d["site"] = st
        _save(d)
    return st


def publish_site():
    """rebuild + deploy + check; one at a time - a change made meanwhile runs one more pass"""
    if not _PUB.acquire(blocking=False):
        _AGAIN[0] = True
        return {"ok": True, "queued": True}
    try:
        while True:
            _AGAIN[0] = False
            st = _publish_once()
            if not _AGAIN[0]:
                return st
    finally:
        _PUB.release()


def publish_later():
    threading.Thread(target=publish_site, daemon=True, name="kino-portfolio-site").start()


def site_status():
    return _load().get("site") or {}
