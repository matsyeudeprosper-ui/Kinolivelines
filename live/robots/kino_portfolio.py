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
import json, os, threading, time, urllib.request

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
    with _LK:
        d = _load()
        n = len(d["items"])
        for y in d["items"]:
            if y.get("id") == pid and not y.get("withdrawn"):
                y["withdrawn"] = {"t": time.time(), "why": str(why)[:200]}
                n -= 1
        _save(d)
    return {"ok": n < len(d["items"])}


def public():
    return [y for y in _load()["items"] if not y.get("withdrawn")]
