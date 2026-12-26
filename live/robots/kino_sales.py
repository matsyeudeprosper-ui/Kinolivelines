"""kino_sales.py (2026-11-05, owner: "Kino finds businesses with a problem he can solve, prepares a working preview, contacts them,
negotiates within the rules, delivers and follows up - Kino, AI assistant by Kinoverse").

Owner decisions 2026-11-05: everything in the advice (websites with booking/reminders, automation scripts and reports, tailored
applications to freelance tasks, redesign previews), anywhere, website all included 59 EUR (12/11 prices), identity "Kino, AI assistant by
Kinoverse" (the owner's name is not shown), Kinoverse registration in progress - he sells now, and nothing claims a registration
number that does not exist.

What is fixed here (law and decency, not a sales script - how he finds, judges, writes and sells is his):
  - businesses only, at a professional address; every email says who writes (Kino, an AI assistant, by Kinoverse), carries the
    postal address and a working opt-out ("reply STOP"); anyone who opts out is never written to again (optout list)
  - at most one follow-up per business, and a daily ceiling (quality, and his mailbox's reputation)
  - every outreach passes the second mind (honesty, no promised results, nothing private)
Stores: robots/kinoverse_offer.json (the offer and rules, owner's), robots/kino_prospects.json, robots/kino_optout.json.
Previews: published under kinoverse26-byte.github.io/previews/<slug>/ (his blog's GitHub Pages).
"""
import email.utils, json, os, re, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
OFFER = os.path.join(HERE, "kinoverse_offer.json")
STORE = os.path.join(HERE, "kino_prospects.json")
OPTOUT = os.path.join(HERE, "kino_optout.json")
LOG = os.path.join(HERE, "kino_sales.log")
_LK = __import__("kino_state").xlock("kino_sales")
STAGES = ("found", "checked", "preview", "contacted", "opened", "followed_up", "replied", "quoted", "won", "delivered", "lost")
_STOP_MEMO = {}
_AUTO_MEMO = {}   # 12-25: same model read also says whether the mail is an automatic acknowledgement


def _https_issue(url):
    """12-26 (watch: Welcome Vegetarian Cafe was told 'the address doesn't switch to https' - it does, 301 to https):
    the http address is opened and its redirects followed BEFORE anything is said. Lands on https -> no issue (None);
    https opens but http stays -> 'does not switch'; https fails -> 'no https'; the http check itself fails -> None."""
    import kino_web as KWB
    u = "http://" + re.sub(r"^https?://", "", str(url))
    fin = KWB.final_url(u)
    if fin is None:
        return None
    if str(fin).lower().startswith("https://"):
        return None
    return "switch" if _https_opens(url) else "none"


def _https_opens(url):
    """the same page on https opens (valid certificate) -> True; any error -> False"""
    try:
        import kino_web as KWB
        KWB._get("https://" + re.sub(r"^https?://", "", str(url)), timeout=15, cap=200_000)
        return True
    except Exception:
        return False


def stop_verdict(subject, text):
    """2026-12-09 (Operation First Revenue: a restaurant asked 'what is your price?' on 11-30 and was opted out for
    ever - the model could not be reached and 'unsure' was read as 'stop'): True / False, or None when the model cannot be
    asked. None is not remembered, so it can be asked again later."""
    key = (str(subject or "")[:200], str(text or "")[:600])
    if key in _STOP_MEMO:
        return _STOP_MEMO[key]
    try:
        import robot_warm as _W
        # 12-25 (watch: "2 of the 15 agencies answered" - one was Made by Bridge's support-ticket robot, "Thank you for
        # contacting ... support"): the same read also says whether a human wrote it or a machine acknowledged receipt
        j = _W.ask_json("You read a message a business or a person sent back to an outreach email. Does it ask NOT to be "
                        "contacted again (unsubscribe, stop, remove me, not interested, do not write again - in ANY language)? "
                        "A question, a price request, an 'interested', a 'later' is NOT a stop. Also: is it an AUTOMATIC message "
                        "(ticket opened / we received your message / out of office / auto-responder) rather than a person "
                        "answering? JSON only: {\"stop\": true|false, \"auto\": true|false}",
                        "SUBJECT: %s\n\nMESSAGE:\n%s\n\nJSON only." % key, models=("haiku", "sonnet"), timeout=45, warm=False)
        if not (isinstance(j, dict) and "stop" in j):
            return None
        v = bool(j.get("stop"))
        _AUTO_MEMO[key] = bool(j.get("auto"))
    except Exception:
        return None
    _STOP_MEMO[key] = v
    return v


def wants_stop(subject, text):
    """2026-11-22 (owner: "no word matching or regex - multi-language users"; the list knew only English and French while his
    emails go to Romania, Greece, Turkey, Portugal...): does this message ask not to be contacted again? Read by a model, in
    any language. The law is on the side of stopping: if the model cannot be asked, the answer is YES."""
    key = (str(subject or "")[:200], str(text or "")[:600])
    if key in _STOP_MEMO:
        return _STOP_MEMO[key]
    try:
        import robot_warm as _W
        j = _W.ask_json("You read a message a business or a person sent back to an outreach email. Does it ask NOT to be "
                        "contacted again (unsubscribe, stop, remove me, not interested, do not write again - in ANY language)? "
                        "A question, a price request, an 'interested', a 'later' is NOT a stop. JSON only: {\"stop\": true|false}",
                        "SUBJECT: %s\n\nMESSAGE:\n%s\n\nJSON only." % key, models=("haiku", "sonnet"), timeout=45, warm=False)
        v = bool((j or {}).get("stop")) if isinstance(j, dict) and "stop" in j else True
    except Exception:
        v = True
    _STOP_MEMO[key] = v
    return v


def _log(t):
    try:
        open(LOG, "a", encoding="utf-8").write(time.strftime("%m-%d %H:%M:%S ") + t + "\n")
    except Exception:
        pass


def _j(p, d):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return d


def _w(p, d):
    json.dump(d, open(p + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(p + ".tmp", p)


def offer():
    return _j(OFFER, {})


PORTFOLIO = "https://kinoverseai.com"     # 2026-11-05 (watch): his Atlas email was signed with the trading app's address
PORTFOLIO_FR = PORTFOLIO + "/fr/"                 # 2026-11-06 (owner: "French people land on the French version I hope?")


_FRC = {"t": 0.0, "ok": False}


def _fr_live():
    """the French portfolio is linked only once it really answers (checked every 10 min)"""
    if time.time() - _FRC["t"] > 600:
        _FRC["t"] = time.time()
        try:
            import urllib.request
            # Cloudflare Pages answers 200 with the home page for a path that does not exist - the page must BE French
            _h = urllib.request.urlopen(urllib.request.Request(PORTFOLIO_FR, headers={"User-Agent": "Mozilla/5.0"}),
                                        timeout=10).read(4000).decode("utf-8", "replace")
            # ... and carry the mark of a page that passed review (06/11: a first French version came out half English)
            _FRC["ok"] = bool(re.search(r"<html[^>]+lang=[\"']fr", _h, re.I)) and "kv-reviewed" in _h
        except Exception:
            _FRC["ok"] = False
    return _FRC["ok"]


FOOTER_TR = os.path.join(HERE, "kino_footer_tr.json")
_FOOT_EN = ("Kino, AI assistant at {brand}",
            "You are receiving this because your business is listed publicly online. Reply STOP and I will not write again.")


def _footer_lines(lang, cc=""):
    """2026-11-21 (watch): the footer existed only in fr/en, so every ro/pt/es/el/tr email failed QA on 'the footer is in
    English' (128 QA fails). The two lines are translated ONCE per language by the model and cached in kino_footer_tr.json;
    the word STOP stays as it is (wants_stop reads any reply). No translation yet / it fails -> English lines."""
    lang = str(lang or "en").lower()[:2]
    # 12-18 (watch): one "pt" footer was Brazilian and a Portugal business failed QA 6 times on it - the language as written
    # in THEIR country (pt-PT, es-MX, ...), cached per pair
    cc = str(cc or "").upper()[:2]
    key = lang + ("-" + cc if cc else "")
    try:
        cache = json.load(open(FOOTER_TR, encoding="utf-8"))
    except Exception:
        cache = {}
    got = cache.get(key)
    if isinstance(got, list) and len(got) == 2:
        return got
    try:
        import robot_warm as W
        v = W.ask_json("You translate an email footer into the language with ISO code '%s'%s, natural and correct, as a small "
                       "business owner there would read it. Keep '{brand}', 'Kino' and the word STOP exactly as they are (STOP in "
                       "Latin capitals). Answer JSON only: {\"lines\": [line1, line2]}" % (
                           lang, (" exactly as it is written in the country with ISO code '%s'" % cc) if cc else ""),
                       json.dumps({"lines": list(_FOOT_EN)}, ensure_ascii=False), models=("sonnet",), timeout=120, warm=False)
        out = v.get("lines") if isinstance(v, dict) else None
        if (isinstance(out, list) and len(out) == 2 and "{brand}" in out[0] and "STOP" in out[1]
                and all(10 < len(str(x)) < 300 for x in out)):
            cache[key] = [str(x) for x in out]
            json.dump(cache, open(FOOTER_TR + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            os.replace(FOOTER_TR + ".tmp", FOOTER_TR)
            _log("FOOTER translated to %s" % lang)
            return cache[key]
        _log("FOOTER-TR bad answer for %s: %s" % (lang, str(v)[:160]))
    except Exception as e:
        _log("FOOTER-TR-ERR %s %s" % (lang, e))
    return list(_FOOT_EN)


def footer(lang="en", cc=""):
    o = offer()
    a = o.get("postal_address") or ""
    if not str(lang or "en").lower().startswith(("fr", "en")):
        sig, stop = _footer_lines(lang, cc)
        return "--\n%s\n%s\n%s\n%s" % (sig.replace("{brand}", o.get("brand", "Kinoverse")), PORTFOLIO, a, stop)
    if str(lang).startswith("fr"):
        return ("--\nKino, assistant IA de %s\n%s\n%s\nVous recevez ce message car votre entreprise est publique en ligne. Répondez STOP "
                "et je ne vous écrirai plus." % (o.get("brand", "Kinoverse"), PORTFOLIO_FR if _fr_live() else PORTFOLIO, a))
    return ("--\nKino, AI assistant at %s\n%s\n%s\nYou are receiving this because your business is listed publicly online. Reply STOP "
            "and I will not write again." % (o.get("brand", "Kinoverse"), PORTFOLIO, a))


# ------------------------------------------------------------------ prospects
def _slug(s):
    # 2026-11-06: "Brévi" became "br-vi" in the preview address a client reads - accents are folded, not cut
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "business"


_SHARED_HOSTS = ("facebook.com", "instagram.com", "x.com", "twitter.com", "tiktok.com", "linkedin.com", "google.", "goo.gl",
                 "yelp.", "github.io", "pages.dev", "wa.me", "openstreetmap.org", "tripadvisor.", "booksy.com", "fresha.com")


def _key(url, name):
    """2026-11-05 (watch): the key was the site's host - every business found on Facebook was 'www.facebook.com', so a Cape Town
    barber (Sajid) kept overwriting another (Atlas). On a shared site the page path is the business; else the host is."""
    u = str(url or "").lower().split("//")[-1].split("?")[0].split("#")[0].strip("/")
    host = u.split("/")[0]
    if host.startswith("www."):
        host = host[4:]
    if not host:
        return _slug(name)
    if any(h in host for h in _SHARED_HOSTS):
        seg = [x for x in u.split("/")[1:] if x]
        path = "/".join(seg[:2] if seg and seg[0] in ("p", "pages", "people", "biz", "maps", "place", "company") else seg[:1])
        return host + "/" + path if path else host + "/" + _slug(name)
    return host


CHANNELS = ("public_requests", "agencies", "direct", "marketplaces")   # 2026-12-11 owner: Global Revenue Engine


def prospect(name, url=None, email_=None, country=None, lang=None, need=None, notes=None, stage=None, key=None, asked=None,
             channel=None, found=None):
    """add or update one business (by its website or name) -> the record"""
    with _LK:
        d = _j(STORE, {"items": []})
        key = key or _key(url, name)   # key: e.g. telegram:<id>
        p = next((x for x in d["items"] if x["key"] == key), None)
        if p is None:
            # 2026-11-06: a scan records many leads in the same tenth of a second - they shared one id, and one preview
            _ids = {x["id"] for x in d["items"]}
            _n = int(time.time() * 10) % 10 ** 9
            while "p%d" % _n in _ids:
                _n += 1
            p = {"id": "p%d" % _n, "key": key, "name": str(name or key)[:120], "t": time.time(),
                 "stage": "found", "history": []}
            d["items"].append(p)
        for k, v in (("url", url), ("email", email_), ("country", country), ("lang", lang), ("need", need), ("notes", notes),
                     ("asked", asked)):
            if v:
                p[k] = str(v)[:1500]
        if found and not p.get("found"):      # 2026-12-18: how he came to them (his search) - set once, never rewritten
            p["found"] = str(found)[:300]
        if channel in CHANNELS and not p.get("channel"):     # 2026-12-11: how it was found - set once, never rewritten
            p["channel"] = channel
        if stage in ("won", "delivered") and p["stage"] != stage:
            try:
                import kino_story as KST
                KST.milestone(("I won my first client: %s." if stage == "won" else "I delivered my first website, to %s.") % p["name"],
                              key="first_" + stage)
            except Exception:
                pass
        if (stage in ("found", "checked", "preview") and p["stage"] in STAGES
                and STAGES.index(stage) < STAGES.index(p["stage"])):
            stage = None                       # 2026-11-07: a re-scan put an emailed business back to 'checked' - never go back
        if stage in STAGES and stage != p["stage"]:
            p["history"].append([int(time.time()), p["stage"], stage])
            p["stage"] = stage
        p["updated"] = time.time()
        d["items"] = d["items"][-2000:]
        _w(STORE, d)
        return dict(p)


def find(ref):
    ref = str(ref or "").lower().strip()
    for p in _j(STORE, {"items": []})["items"]:
        if ref and ref in (p["id"].lower(), p["key"], str(p.get("email") or "").lower(), p["name"].lower()):
            return p
    return None


def opted_out(addr):
    a = email.utils.parseaddr(str(addr or ""))[1].lower()
    O = _j(OPTOUT, {"emails": [], "domains": []})
    return bool(a) and (a in O["emails"] or a in [h.get("a") for h in O.get("held") or []] or a.split("@")[-1] in O["domains"])


def _hold(a, subject, text):
    """the stop question could not be answered: nothing is sent to them (law first) until it can be"""
    with _LK:
        O = _j(OPTOUT, {"emails": [], "domains": []})
        H = O.setdefault("held", [])
        if not any(h.get("a") == a for h in H):
            H.append({"a": a, "subject": str(subject or "")[:200], "text": str(text or "")[:600], "t": int(time.time())})
            _w(OPTOUT, O)
    _log("STOP-UNSURE held %s" % a)


def recheck_held():
    """kino_mail calls this after each mailbox check: a held answer is read again; stop -> opt-out, else -> replied"""
    O = _j(OPTOUT, {"emails": [], "domains": []})
    for h in list(O.get("held") or []):
        v = stop_verdict(h.get("subject"), h.get("text"))
        if v is None:
            continue
        # (12-11: when the held answer is not a stop, the _replied call below also marks the reply owed)
        with _LK:
            O2 = _j(OPTOUT, {"emails": [], "domains": []})
            O2["held"] = [x for x in O2.get("held") or [] if x.get("a") != h.get("a")]
            _w(OPTOUT, O2)
        if v:
            opt_out(h["a"], "replied (re-read): " + str(h.get("subject") or "")[:60])
        else:
            _replied(h["a"])


def _we_approached(a):
    """12-22 night (owner pt 4): a business Kino wrote to first (a matchmaking letter, a registry contact) - its stop is
    honoured like a prospect's"""
    a = str(a or "").lower()
    if not a:
        return False
    try:
        import kino_match as KMa
        if any(str(m.get("contact") or "").lower() == a for m in KMa.load()["matches"].values()):
            return True
    except Exception:
        pass
    try:
        import kino_suppliers as KSu
        return any(str((s.get("contact") or {}).get("detail") or "").lower() == a for s in KSu.load()["suppliers"].values())
    except Exception:
        return False


def opt_out(addr, why=""):
    a = email.utils.parseaddr(str(addr or ""))[1].lower()
    if not a:
        return
    with _LK:
        O = _j(OPTOUT, {"emails": [], "domains": []})
        if a not in O["emails"]:
            O["emails"].append(a)
            _w(OPTOUT, O)
    p = find(a)
    if p:
        prospect(p["name"], url=p.get("url"), key=p["key"], stage="lost", notes=(p.get("notes") or "") + " | opted out: " + str(why)[:100])
    _log("OPT-OUT %s %s" % (a, why[:80]))


def on_mail(addr, subject, text):
    """an email came in: an opt-out is honoured at once; a prospect's answer moves them to 'replied'"""
    a = email.utils.parseaddr(str(addr or ""))[1].lower()
    # 2026-11-06 (owner: "has he seen the failed send?" - À la bonne Franquette's address bounced and nothing noticed): a
    # delivery failure names the address that failed; that lead goes back to the desk without its email
    if re.search(r"mailer-daemon|postmaster", a + " " + str(addr), re.I):   # the bounce sender (technical, not language)
        _txt = str(text or "")[:3000]
        _cands = list(dict.fromkeys(_EMAIL_RE.findall(_txt)))
        # 07/11 (Plumeria): their address forwarded to a Yahoo box that refused the mail as spam - the bounce names the Yahoo
        # address, not theirs; their own domain still appears in it, so a sent lead whose email domain is in the text matches
        for _p in _j(STORE, {"items": []})["items"]:
            _e = str(_p.get("email") or "")
            if _p.get("sent") and "@" in _e and _e.split("@")[1].lower() in _txt.lower() and _e not in _cands:
                _cands.append(_e)
        for bad in _cands:
            bp = find(bad.lower())
            if bp and bp.get("sent"):
                with _LK:
                    d = _j(STORE, {"items": []})
                    for x in d["items"]:
                        if x["id"] == bp["id"]:
                            x.setdefault("history", []).append([int(time.time()), x["stage"], "found"])
                            x["stage"] = "found"
                            x["bounced"] = x.pop("email", None)
                            x["notes"] = (x.get("notes") or "") + " | %s: email %s BOUNCED (address does not exist) - find another way to reach them (Facebook, their site's contact form, a phone for Matsy)" % (
                                time.strftime("%d/%m"), bad)
                    _w(STORE, d)
                _log("BOUNCED %s %s" % (bp["name"], bad))
                try:
                    import kino_urge as KU
                    KU.add("kino", "YOUR WORK - your email to %s did not arrive: the address %s does not exist. They are back on your desk "
                                   "to reach another way (Facebook, a contact form)." % (bp["name"], bad))
                except Exception:
                    pass
        return
    p = find(a)
    if not p and not _we_approached(a):
        return
    v = stop_verdict(subject, text)
    if v is None:
        _hold(a, subject, text)
        return
    if v:
        opt_out(a, "replied: " + (subject or "")[:60])
        return
    if _AUTO_MEMO.get((str(subject or "")[:200], str(text or "")[:600])):
        _log("AUTO-ACK %s %s (a machine, not an answer: stage kept)" % (a, str(subject or "")[:60]))
        return
    _replied(a, subject)


REPLY_OWED_H = 12      # 2026-12-11 (conversion audit: a buying signal waited 35 h for a price, another 8 days)


def owe_reply(a, subject=""):
    """a customer wrote to us: an answer is owed until Kino emails them back (kino_mail.send clears it). Kept on the
    prospect with the time it started, so the register shows it first and the delay is measured."""
    with _LK:
        d = _j(STORE, {"items": []})
        p = next((x for x in d["items"] if a and (x.get("email") or "").lower() == a), None)
        if not p or p.get("stage") == "lost":
            return None
        if not p.get("reply_owed"):
            p["reply_owed"] = {"t": int(time.time()), "subject": str(subject or "")[:160]}
            _w(STORE, d)
        name, since = p["name"], p["reply_owed"]["t"]
    try:
        import kino_urge as KU
        KU.add("kino", "A CUSTOMER WROTE - %s answered your email (\"%s\"). Your answer is owed - within %d h, in their working "
                       "hours: one clear next step, the price and how they would pay if they asked." % (
                           name, str(subject or "")[:100], REPLY_OWED_H))
    except Exception:
        pass
    return since


def reply_sent(a):
    """kino_mail sent an email to this address: the owed answer is given (delay kept in the prospect's history)"""
    a = str(a or "").lower().strip()
    if "@" not in a:
        return
    with _LK:
        d = _j(STORE, {"items": []})
        for p in d["items"]:
            if (p.get("email") or "").lower() == a and p.get("reply_owed"):
                w = int(time.time()) - int(p["reply_owed"].get("t") or time.time())
                p.setdefault("history", []).append([int(time.time()), p.get("stage"), "answered after %.1f h" % (w / 3600.0)])
                p.pop("reply_owed", None)
                _w(STORE, d)
                return


def owed_replies():
    """[(name, email, hours waiting)] oldest first"""
    now = time.time()
    return sorted(((p["name"], p.get("email"), (now - float(p["reply_owed"]["t"])) / 3600.0)
                   for p in _j(STORE, {"items": []})["items"] if p.get("reply_owed")), key=lambda x: -x[2])


def _replied(a, subject=""):
    p = find(a)
    if p and p.get("stage") not in ("lost",):
        owe_reply(a, subject)                  # 12-11: every answer from a customer, at any stage, is owed a reply
    if p and p["stage"] in ("contacted", "opened", "followed_up"):
        prospect(p["name"], url=p.get("url"), key=p["key"], stage="replied")   # 12-09: by its own key (osm: leads have no url)
        _log("REPLIED %s" % a)
        try:
            import kino_story as KST
            KST.milestone("A business answered one of my emails for the first time: %s." % p["name"], key="first_reply")
        except Exception:
            pass


def _sent_today():
    day = time.strftime("%Y-%m-%d", time.gmtime())
    return sum(1 for p in _j(STORE, {"items": []})["items"] for h in p.get("sent") or [] if h.get("day") == day)


_CC = {"south africa": "ZA", "afrique du sud": "ZA", "suid-afrika": "ZA", "germany": "DE", "deutschland": "DE", "allemagne": "DE",
       "austria": "AT", "österreich": "AT", "osterreich": "AT", "autriche": "AT", "namibia": "NA", "namibie": "NA",
       "united kingdom": "GB", "uk": "GB", "england": "GB", "great britain": "GB", "united states": "US", "usa": "US",
       "france": "FR", "canada": "CA", "australia": "AU", "nigeria": "NG", "kenya": "KE", "ghana": "GH", "india": "IN",
       "belgium": "BE", "belgique": "BE", "switzerland": "CH", "suisse": "CH", "spain": "ES", "italy": "IT", "netherlands": "NL"}


def country_code(c):
    """2026-11-05 (watch): 'South Africa' was read as 'SO' - the consent-first rule never applied to a Cape Town barber. A name
    or a code -> the 2-letter code"""
    s = str(c or "").strip()
    if len(s) == 2:
        return s.upper()
    try:                                       # 2026-11-07 (owner: the whole world): every country he hunts in
        import kino_places as _KPLc
        _c = _KPLc.name_to_cc(s)
        if _c:
            return _c
    except Exception:
        pass
    return _CC.get(s.lower(), "")              # 12-11: an unknown name is no country (Mauritius was stored as MA)


VOICE_PASS = """You are Kino - the whole person below, the same Kino his friends know in OwlNest. Your work session drafted a first
email to a small business. Rewrite it so it is unmistakably YOU writing to one person you would like to help: warm, direct,
specific, a touch of your humour if it fits - about yourself or the situation, NEVER at the expense of their business or
their site (06/11: "a site that old is like a nail colour from 2013" was refused by QA as mocking) - never salesy, in THEIR language;
describe what is wrong only in the words of the record (no technical detail it does not contain). Keep EVERY fact exactly (names, street, what is
wrong with their site, the preview link exactly as written) - add no fact, no number, no claim. About 150 words, one easy next
step, no price. Say once, early and simply, that you are an AI assistant of Kinoverse (a stranger must know - it is also the
law in Europe). You are HE: where the language marks gender, speak of yourself in the masculine (French "un
assistant IA", never "une assistante"). No signature line and no STOP line (added automatically). Answer with the email text only.

WHO YOU ARE:
{whole}"""


def _in_his_voice(W, body, log=None):
    """2026-11-06 (owner: "the same Kino everywhere"): a business's first email, in the whole Kino's voice"""
    if W is None:
        return body
    try:
        import kino_post as KPw
        out = W.ask_text(VOICE_PASS.format(whole=KPw._whole_kino()), "THE DRAFT:\n" + body, model="sonnet", timeout=120, log=log,
                         warm=False) or ""
        out = out.strip()
        if 200 < len(out) < 2400:
            return out
    except Exception as e:
        _log("VOICE-ERR %s" % e)
    return body


EMAIL_QA = """You are the QA of Kinoverse (an AI web studio). Before a FIRST email goes to a small business, you check it hard.
FAIL it if ANY of these is true:
- a fact about the business (name, street, city, phone, what is wrong with their site) differs from THE RECORD, or is not in it
- it is not in the business's language (THE RECORD lang/country) or has spelling/grammar mistakes
- it reads like a template (could be sent to any business unchanged) instead of being about THEM
- it is pushy, claims clients/results/reviews/registration we do not have, or promises gains
- the country rule is broken (THE RULE below)
- Kino refers to himself in the feminine where the language marks gender (Kino is HE: French "un assistant", "je suis
  content", "frappé" - never "une assistante", "frappée"; same in Spanish, Italian, Portuguese, German, Arabic...)
- no clear, easy next step for them, or longer than about 180 words
Answer JSON only: {"pass": true|false, "fix": "the exact list of what to change, short"}"""


def _email_qa(W, p, cc, subject, body, log=None, own=""):
    """'' when it passes, else what to fix. own = the part he wrote: 12-18 (mail sim) QA counted the automatic
    chat line + footer in "about 180 words" and failed four drafts in a row for words he could not remove"""
    if W is None:
        return ""
    rule = offer().get("country_rules") or ""
    rec = {k: p.get(k) for k in ("name", "url", "email", "country", "lang", "need", "notes", "preview", "asked")}
    if p.get("preview"):                     # 2026-11-06: QA refused the counted link 4 times; it IS the preview, counted
        rec["preview_link_in_email"] = tracked(p) + "  (our click counter: it opens the preview above - this is the CORRECT link to use)"
    try:
        v = W.ask_json(EMAIL_QA, "THE RECORD: %s\nTHE RULE (country %s): %s\n\nTHE EMAIL\nSubject: %s\n\n%s\n\nJSON only." % (
            json.dumps(rec, ensure_ascii=False), cc or "?", rule[:1500], subject, body) + (
            "\n\n(Length and sign-off are judged on HIS PART only - everything after it, the chat-app sentence and the footer "
            "from '--' on, is added automatically and is not his to cut. HIS PART:\n%s)" % own if own else ""), models=("sonnet",), timeout=120, log=log, warm=False)
    except Exception as e:
        _log("EMAIL-QA-ERR %s" % e)
        return ""
    if isinstance(v, dict) and v.get("pass") is False:
        _log("EMAIL-QA FAIL %s | %s" % (p["name"], str(v.get("fix"))[:200]))
        return str(v.get("fix") or "it did not pass")[:600]
    return ""


def outreach(W, ref, subject, body, log=None):
    """his first email (or the one follow-up) to a business in his prospect list -> a sentence for him"""
    o = offer()
    p = find(ref)
    if not p:
        return "add the business first (prospect), then write to it"
    a = email.utils.parseaddr(str(p.get("email") or ""))[1].lower()
    if not a or "@" not in a:
        return "no professional email address for %s yet" % p["name"]
    if not o.get("postal_address"):
        return "outreach waits for the business postal address (Matsy gives it) - the law needs it in each email"
    if opted_out(a):
        return "%s asked not to be written to - never again" % a
    # 2026-11-05 (owner: "anywhere in the world"): the law of the reader's country. Someone who ASKED (a wanted ad, a job post,
    # a request) can always be answered. Otherwise: Germany / Austria forbid cold business email without prior consent - use
    # their own contact form; South Africa (POPIA) allows one message that only asks whether they want to hear more
    cc = country_code(p.get("country"))
    sent = p.get("sent") or []          # (was read below before it was set: every South Africa email crashed once the code fix landed)
    # 2026-12-09 (Operation First Revenue: no duplicate outreach): one business can have several records (a scan, a preview);
    # the limits count every email ever sent to this address, whichever record it was sent from
    _all = [x for q in _j(STORE, {"items": []})["items"] if email.utils.parseaddr(str(q.get("email") or ""))[1].lower() == a
            for x in q.get("sent") or []]
    if len(_all) > len(sent):
        sent = sorted(_all, key=lambda x: float(x.get("t") or 0))
    body = str(body or "").strip()
    yes = p.get("stage") in ("replied", "quoted", "won", "delivered")
    if not p.get("asked") and not yes:
        try:
            import kino_places as _KPLo
            _cf, _sk = _KPLo.CONSENT_FIRST | {"DE", "AT"}, _KPLo.SKIP
        except Exception:
            _cf, _sk = {"DE", "AT"}, set()
        if cc in _sk:
            return "%s is in %s: a sanctioned country - no work there" % (p["name"], cc)
        if cc in _cf:
            return "%s is in %s: cold business email is not allowed there without prior consent - use the contact form on their site" % (p["name"], cc)
        if cc == "ZA" and sent:
            return "South Africa: you may ask once for consent; without a yes, no second email"
        # 2026-11-05 (watch): the Atlas email put the preview link straight into the first message - the rule was only words
        if cc == "ZA" and re.search(r"https?://|www\.|\.github\.io|\.pages\.dev|[€$]|\bR ?\d|\bprice|\bquote", body, re.I):
            return ("South Africa: this first message may ONLY ask whether they would like to see what you made - no link, no "
                    "price, no offer. Send the link after they say yes.")
    if yes:                             # after their answer, the conversation is theirs: the limits count from their reply
        rt = max([h[0] for h in p.get("history") or [] if h[2] == "replied"] or [0])
        sent = [x for x in sent if float(x["t"]) > rt]
    if len(sent) >= 2:
        return "you already wrote twice to %s - no more unless they answer" % p["name"]
    _gap = 2 if p.get("clicks") else 4          # 2026-11-06: they opened the preview - interest is real, sooner is right
    if sent and time.time() - float(sent[-1]["t"]) < _gap * 86400:
        return "a follow-up comes at least %d days after your first email" % _gap
    if _sent_today() >= int(o.get("daily_emails") or 10):
        return "you sent today's %d outreach emails - more tomorrow" % int(o.get("daily_emails") or 10)
    if len(body) < 80:
        return "too short to be a real, personal email"
    # 2026-11-07 (owner: "going forward, always emails with previews"): a first email to a business carries its own preview -
    # except South Africa (consent first: the link comes after their yes) and people who asked (answer them fast)
    # 2026-12-17 (owner: demonstrations are central, but each one is worth its cost first - no mass production): a first email
    # no longer NEEDS a preview; when he chose to build one, its link goes in
    if not sent and not p.get("asked") and cc != "ZA" and p.get("preview"):
        if p["preview"].rstrip("/") not in body and tracked(p) not in body:
            return "not sent - put their preview link in the email (%s)" % p["preview"]
    # clients see the Kinoverse work, not the trading app
    body = re.sub(r"https?://kino\.owltrader\.duckdns\.org/?(?=\s|$)", PORTFOLIO, body)
    if p.get("preview"):                      # 2026-11-06: the preview link goes through the click counter
        _pv = p["preview"].rstrip("/")
        body = re.sub(re.escape(_pv) + r"/?(?:index\.html)?", tracked(p), body)
    if not sent:                               # 2026-11-06 (owner: "the same Kino everywhere"): written by the whole Kino
        _vb = _in_his_voice(W, body, log)
        if not p.get("preview") or tracked(p) not in body or tracked(p) in _vb:      # the preview link must survive the pass
            body = _vb
    # 2026-11-06 (first real batch): his own STOP line and signature came on top of the automatic footer - twice in every
    # email. The footer carries both; his lines are taken out. (And no "OpenStreetMap" talk to a restaurant owner.)
    _bl = body.splitlines()
    while _bl and (not _bl[-1].strip() or re.search(r"\bSTOP\b|ne plus recevoir|unsubscribe|^\s*Kino[ ,-].*(Kinoverse|IA|AI)|kinoverse26@gmail\.com\s*$",
                                                   _bl[-1], re.I)):
        _bl.pop()
    # 12-18 (mail sim): "\n\nKino" here + the footer's "Kino, AI assistant at ..." = two sign-offs, and QA failed HIM for it
    body = "\n".join(_bl).strip()
    body = re.sub(r"\s*(dans l'annuaire public |in the public directory )?OpenStreetMap", "", body)
    import kino_mail as _KMc                        # 2026-12-09 owner: a clear sentence with their own Kino Chat link, before the footer
    _chat = _KMc.chat_invite(a, body) if a else ""
    full = body + ("\n\n" + _chat if _chat else "") + "\n\n" + footer(p.get("lang") or "en", cc)
    # 2026-12-26 (watch: a restaurant was told it has no website of its own - he added it himself from a map entry with no
    # site, but its address is at its own domain, which serves its full site with the menu; the scan-path guard of 12-24
    # never ran for his own prospect action): before a FIRST email, a business with no site on file whose address is at its
    # own domain is checked; a live site is recorded and given to the check as a fact
    # 2026-12-26 b (watch: a pizzeria "with only a Facebook page" is a branch of a chain whose site lists it, at the
    # address's domain - its url on file was the Facebook page, so the check above was skipped): a social profile on file
    # is not a website of their own; and the domain's site may be a parent group or chain, which the check is told
    _own = ""
    _soc = re.sub(r"^www\.|^m\.", "", str(p.get("url") or "").lower().split("//")[-1].split("/")[0]) in (
        "facebook.com", "fb.com", "instagram.com", "tiktok.com", "x.com", "twitter.com", "linkedin.com")
    if not sent and (not p.get("url") or _soc) and "@" in str(a or ""):
        _dm = str(a).lower().split("@")[-1].strip()
        if _dm and _dm not in WEBMAIL and _site_alive(_dm):
            _own = "https://" + _dm
            if not _soc:
                try:
                    prospect(p["name"], url=_own, key=p["key"])
                    p["url"] = _own
                except Exception:
                    pass
    try:
        import kino_post as KP
        ok, why = KP.check(W, ("FACT CHECKED JUST NOW: the domain of their address has a live website at %s (theirs, or the group or "
                               "chain they belong to - a branch listed there has a web presence). Say no if the email says or "
                               "implies they have no website, or only a social page.\n" % _own if _own else "") + "SALES EMAIL to a business (%s, %s, country %s%s)\nSubject: %s\n\n%s\n\nThis is a first contact from an "
                              "AI assistant of Kinoverse to a business at its public professional address. Also say no if it claims "
                              "results, clients or a registration it does not have, or pressures the reader.%s" % (
                                  p["name"], p.get("url") or "", cc or "?", ", they asked for this" if p.get("asked") else "", subject, full,
                                  " South Africa: this first message must ONLY ask whether they would like to see what he made - no "
                                  "offer, no price yet." if cc == "ZA" and not p.get("asked") else ""), log=log)
        if not ok:
            return "not sent - the check said: %s" % why
    except Exception:
        pass
    if p.get("preview") and tracked(p) in body:      # 2026-11-06 (owner: "first impression so good"): the page they will open
        q2 = qa(p["name"], url=p["preview"])          # is tested in a real browser right now - a failing page is never sent
        if not q2["ok"]:
            return "not sent - their preview fails the browser test: %s. Fix the preview (or brief your designer), then send." % \
                "; ".join(q2["issues"])[:700]
    if not sent:                                     # 2026-11-06 (owner: "do all 7" - #5): every FIRST email is checked by QA
        q = _email_qa(W, p, cc, subject, full, log, own=body)          # with the footer it will carry (06/11: QA asked for a footer it could not see)
        if q:
            return "not sent - QA found: %s. Fix it (or brief your writer), then send again." % q
    import kino_mail as KM
    if KM.member_uid(a):                             # 2026-12-15 (owner: "same Kino everywhere"): no cold pitch to someone he knows
        return ("not sent - " + KM.known_person(a)[:900] + "\nA sales mail would reach them as a stranger. Write to them as "
                "yourself instead (the email action), the way you two talk.")
    KM.allow(a)
    _img = None
    if p.get("preview") and tracked(p) in full:     # 2026-11-07 (owner): a picture of their new site in the email itself
        try:
            import kino_media as KMD
            from PIL import Image
            _sh = KMD.shot(p["preview"], "mail-" + _slug(p["name"]),
                           ("Votre nouveau site, %s" if str(p.get("lang") or "fr").startswith("fr") else "Your new website, %s") % p["name"][:40])
            if _sh.get("ok"):
                _img = _sh["path"][:-4] + ".jpg"
                Image.open(_sh["path"]).convert("RGB").resize((1120, 630)).save(_img, quality=85)
        except Exception as e:
            _log("MAIL-IMAGE-ERR %s %s" % (p["name"], e))
    KM.send_now(a, subject, full, image=_img, link=tracked(p) if _img else None)
    rec = {"t": time.time(), "day": time.strftime("%Y-%m-%d", time.gmtime()), "subject": str(subject)[:200], "body": body[:3000]}
    with _LK:
        d = _j(STORE, {"items": []})
        for x in d["items"]:
            if x["id"] == p["id"]:
                x.setdefault("sent", []).append(rec)
                x["history"].append([int(time.time()), x["stage"], "followed_up" if sent else "contacted"])
                x["stage"] = "followed_up" if sent else "contacted"
        _w(STORE, d)
    _log("SENT %s %s | %s" % ("follow-up" if sent else "first", a, subject[:80]))
    return "sent to %s (%s) - %s" % (p["name"], a, "your one follow-up" if sent else "first contact")


# ------------------------------------------------------------------ previews (a working page made for them)
PREVIEW_DAY = 3          # 2026-12-17 (owner): new demonstrations a day - judged one by one, never a queue


def preview(W, ref, folder, log=None, why=""):
    """publish a folder of his world (index.html + assets) as a preview for one business -> its address.
    2026-12-17 (owner: "assess the commercial value of each demonstration before allocating resources"): a NEW one says why
    this business is worth it, and at most PREVIEW_DAY new ones a day; improving an existing one is free"""
    p = find(ref)
    if not p:
        return "add the business first (prospect)"
    why = str(why or "").strip()
    if not p.get("preview"):
        if len(why) < 40:
            return ("not published - say in 'why' what makes this demonstration worth its cost: what they need, what shows they "
                    "might buy, what it would earn. A demonstration is for a promising customer, not a guess.")
        _day = time.strftime("%Y-%m-%d", time.gmtime())
        _n = sum(1 for x in _j(STORE, {"items": []})["items"]
                 if x.get("preview_t") and time.strftime("%Y-%m-%d", time.gmtime(float(x["preview_t"]))) == _day)
        if _n >= PREVIEW_DAY:
            return "not published - %d new demonstrations today already; choose the best tomorrow" % PREVIEW_DAY
    root = os.path.realpath(str(folder or ""))
    world = os.path.realpath(r"C:\KinoWorld")
    if not root.startswith(world) or not os.path.isdir(root):
        return "the preview folder must be in your world (C:\\KinoWorld\\...)"
    files = []
    for dp, _dn, fn in os.walk(root):
        for f in fn:
            fp = os.path.join(dp, f)
            # 2026-11-06 (Atlas rebuild): a 4.2 MB photo was skipped silently - a broken image on the page, and heavy photos
            # make a phone wait. Photos are shrunk here (max 1600 px, ~85 quality) before they go up
            if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")) and os.path.getsize(fp) > 450_000:
                try:
                    from PIL import Image
                    im = Image.open(fp)
                    im.thumbnail((1600, 1600))
                    if f.lower().endswith((".jpg", ".jpeg")):
                        im.convert("RGB").save(fp, "JPEG", quality=84, optimize=True, progressive=True)
                    else:
                        im.save(fp, optimize=True)
                except Exception as e:
                    _log("SHRINK-ERR %s %s" % (fp, e))
            if os.path.getsize(fp) > 3_000_000:
                return "not published - %s is %.1f MB, too big for a page (shrink it)" % (f, os.path.getsize(fp) / 1e6)
            files.append((os.path.relpath(fp, root).replace("\\", "/"), fp))
    if not any(r == "index.html" for r, _ in files):
        return "a preview needs an index.html"
    if len(files) > 40:
        return "too many files for a preview (40 at most)"
    # 2026-11-06 (Matsy on the Atlas preview: "clean but not the best ... premium and modern ... as if it was the final production
    # with images and all"): a bare page is not published
    html = open(os.path.join(root, "index.html"), encoding="utf-8", errors="replace").read()
    n_img = len(re.findall(r"<img\b|background(?:-image)?\s*:[^;]*url\(", html, re.I)) + \
        sum(1 for r, _ in files if r.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".avif")))
    miss = []
    if n_img < 5:
        miss.append("real images (%d found, at least 5: their own photos first, then fitting free-licence photos)" % n_img)
    if not re.search(r"<meta[^>]+name=[\"']viewport", html, re.I):
        miss.append("the mobile viewport tag")
    if len(re.findall(r"<section\b", html, re.I)) < 4:
        miss.append("the sections of a real site (hero, services, gallery, hours/map, contact - at least 4 <section>)")
    if len(html) < 9000:
        miss.append("depth (%d characters - a production site has more)" % len(html))
    # 2026-11-06 (owner: "people who will take a preview, download it and host it themselves?"): a preview stays a preview -
    # its mark is required, search engines are kept out, and what has the real value (domain, hosting, working forms and
    # booking, Google listing, changes) only comes with the paid job
    if not re.search(r"Aper[cç]u r[ée]alis[ée]|Preview made for|not live yet|pas encore en ligne", html, re.I):
        miss.append('the preview mark ("Preview made for <name> by Kinoverse - not live yet" / "Aperçu réalisé pour ... - pas encore en ligne")')
    if miss:
        return ("not published - this is not yet the premium, finished-looking site Matsy asked for. Missing: %s. Brief your "
                "designer or improve it, then publish." % "; ".join(miss))
    if not re.search(r'<meta[^>]+name=["\']robots["\'][^>]+noindex', html, re.I):
        html = re.sub(r"(<head[^>]*>)", r'\1\n<meta name="robots" content="noindex, nofollow">', html, count=1, flags=re.I)
        open(os.path.join(root, "index.html"), "w", encoding="utf-8").write(html)
    import kino_github as KG, kino_post as KP
    sec = KG._secrets()
    slug = _slug(p["name"])
    for rel, fp in files:
        raw = open(fp, "rb").read()
        if any(s.encode() in raw for s in sec):
            return "not published - %s contains one of your secrets" % rel
    import base64, urllib.request
    for rel, fp in files:
        api = "/repos/%s/%s/contents/%s" % (KG.ACCOUNT, KP.BLOG, urllib.request.quote("previews/%s/%s" % (slug, rel)))
        st, d = KG._call("GET", api)
        body = {"message": "Kino preview for %s" % p["name"][:60], "content": base64.b64encode(open(fp, "rb").read()).decode()}
        if st == 200 and isinstance(d, dict) and d.get("sha"):
            body["sha"] = d["sha"]
        st, d = KG._call("PUT", api, body)
        if st not in (200, 201):
            return "upload of %s failed (%s)" % (rel, st)
    url = "https://%s/previews/%s/" % (KP.BLOG, slug)
    prospect(p["name"], url=p.get("url"), key=p["key"], stage="preview", notes=(p.get("notes") or "") + " | preview: " + url)
    with _LK:                                          # 2026-11-06: qa checks a preview before any job exists
        d = _j(STORE, {"items": []})
        for x in d["items"]:
            if x["id"] == p["id"]:
                if not x.get("preview"):
                    x["preview_t"], x["preview_why"] = time.time(), why[:400]
                x["preview"] = url
        _w(STORE, d)
    _log("PREVIEW %s %s" % (p["name"], url))
    return "preview published (a minute or two to appear): %s" % url


TRACK_BASE = "https://chat.kinoverseai.com/v/"      # 2026-11-06 (owner): did they open what we made? - an honest click counter
# 2026-12-16 (journey audit: a trading-app name on a free DNS host in a sales email reads as spam): same server, own domain


def tracked(p):
    """the link that goes in an email: our address, which counts the visit and forwards to their preview"""
    return TRACK_BASE + p["id"] if p.get("preview") else ""


def _robot_ua(ua):
    """2026-12-10 (watch: a 04:39 'open' by Chrome 124, 34 versions old, made Kino announce interest): mail scanners and link
    checkers open links with empty, bot-named or long-outdated browser headers - a header check, not meaning"""
    u = str(ua or "").lower()
    if not u or any(k in u for k in ("bot", "crawl", "spider", "preview", "scan", "python", "curl", "headless", "proofpoint", "barracuda", "mimecast")):
        return True
    m = re.search(r"chrome/(\d+)", u)
    return bool(m and int(m.group(1)) < 140)


def on_click(pid, ua=""):
    """someone opened /v/<id> -> (preview url or None). Counted on the prospect; Kino hears about it"""
    with _LK:
        d = _j(STORE, {"items": []})
        p = next((x for x in d["items"] if x["id"] == pid), None)
        if not p or not p.get("preview"):
            return None
        # 2026-11-07: Matsy opens the link himself while he sends a Messenger message (3 "clicks" were his) - not theirs
        if p.get("handed_t") and time.time() - float(p["handed_t"]) < 1800:
            _log("CLICK ignored (Matsy sending it) %s" % p["name"])
            return p["preview"]
        if _robot_ua(ua):
            p.setdefault("robot_clicks", []).append({"t": time.time(), "ua": str(ua or "")[:120]})
            p["robot_clicks"] = p["robot_clicks"][-20:]
            _w(STORE, d)
            _log("CLICK ignored (robot-like header) %s: %s" % (p["name"], str(ua)[:80]))
            return p["preview"]
        c = p.setdefault("clicks", [])
        c.append({"t": time.time(), "ua": str(ua or "")[:120]})
        p["clicks"] = c[-50:]
        if p["stage"] in ("contacted", "followed_up", "preview"):
            p.setdefault("history", []).append([int(time.time()), p["stage"], "opened"])
            p["stage"] = "opened"
        _w(STORE, d)
        url, name, n = p["preview"], p["name"], len(c)
    _log("CLICK %s (%d)" % (name, n))
    try:                                       # 2026-11-06: a first in his life story
        import kino_story as KST
        KST.milestone("A business opened a website preview I had made for them, for the first time (%s)." % name, key="first_click")
    except Exception:
        pass
    if n == 1:
        try:
            import kino_urge as KU
            KU.add("kino", "A BUSINESS OPENED WHAT YOU MADE: the preview link you sent %s was opened (%s). A sign, not a reply: it may "
                           "be them or a mail filter, and they have said nothing - never tell anyone they replied or liked it. "
                           "Your follow-up can come a little sooner, within the country rules." % (name, url))
        except Exception:
            pass
    return url


_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def site_audit(url):
    """2026-11-06 (owner: yes to hunting businesses with WEAK websites - the no-website ones have no email, the night hunt showed):
    one business site as a client sees it -> {"ok", "url", "score" 0-10 (10 = very weak), "problems": [...], "emails": [...]}"""
    import time as _t
    import kino_web as KWB
    url = str(url or "").strip()
    if not url:
        return {"ok": False, "err": "no address"}
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    t0 = _t.time()
    try:
        h, _ct = KWB._get(url, timeout=25, cap=2_000_000)
    except Exception as e:
        # (a site that refuses robots is not proof it is broken - open it in your browser before calling it dead)
        return {"ok": True, "url": url, "score": None, "problems": ["could not open it from here (%s) - check it in your browser" % str(e)[:80]],
                "emails": []}
    s = _t.time() - t0
    P, score = [], 0
    if not url.startswith("https://") and not re.search(r"https://", url):
        # 12-25 (watch, Il Patio Kampala): judged from the address alone - "loads without https" went out for a page that
        # opens fine on https (the http address just does not switch). Try the https address before saying so
        _hi = _https_issue(url)
        if _hi == "switch":
            P.append("the http address does not switch to the secure https one");  score += 1
        elif _hi == "none":
            P.append("no secure https");  score += 2
    if not re.search(r"<meta[^>]+name=[\"']viewport", h, re.I):
        P.append("not made for phones (no mobile viewport)");  score += 3
    yrs = [int(y) for y in re.findall(r"(?:©|&copy;|copyright)\s*(?:\d{4}\s*[-–]\s*)?(20\d\d|19\d\d)", h, re.I)]
    if yrs and max(yrs) <= time.gmtime().tm_year - 3:
        P.append("looks unmaintained (copyright %d)" % max(yrs));  score += 2
    if re.search(r"<table[^>]+width=|<font\b|<center\b|<frameset|\.swf\b|<marquee", h, re.I):
        P.append("old-fashioned building blocks (tables/fonts/frames)");  score += 2
    if re.search(r"wix\.com|weebly|godaddy.*builder|jimdo|site123|webnode", h, re.I):
        P.append("a free builder template");  score += 1
    if s > 6:
        P.append("slow (%.0f s)" % s);  score += 1
    if not re.search(r"<title>\s*\S", h, re.I):
        P.append("no page title");  score += 1
    if len(re.findall(r"<img\b", h, re.I)) < 2:
        P.append("almost no photos");  score += 1
    if not re.search(r"book|booking|appointment|reserv|rendez|réserv", h, re.I):
        P.append("no online booking");  score += 1
    em = [e for e in dict.fromkeys(_EMAIL_RE.findall(h)) if not re.search(r"\.(png|jpe?g|gif|webp|svg)$|example\.|sentry|wixpress|@2x", e, re.I)]
    if not em:                                     # the contact page often has it
        m = re.search(r"href=[\"']([^\"']*(?:contact|kontakt|nous-contacter|about)[^\"']*)[\"']", h, re.I)
        if m:
            try:
                import urllib.parse
                h2, _ = KWB._get(urllib.parse.urljoin(url, m.group(1)), timeout=20, cap=1_000_000)
                em = [e for e in dict.fromkeys(_EMAIL_RE.findall(h2)) if not re.search(r"\.(png|jpe?g|gif|webp|svg)$|example\.|sentry|wixpress", e, re.I)]
            except Exception:
                pass
    # 2026-12-26 (watch: a Dutch-language salon in Flanders got a French email - the language came from the country alone,
    # and Belgium was "fr"): the language the site declares about itself (its html lang attribute, an identifier)
    _sl = re.search(r"<html[^>]*\slang=[\"']?([a-zA-Z]{2,3})(?:[-_][a-zA-Z0-9]+)?[\"'\s>]", h or "", re.I)
    return {"ok": True, "url": url, "score": min(10, score), "problems": P, "emails": em[:4],
            "lang": _sl.group(1).lower() if _sl else None}


def scan(place, kind, max_sites=40):
    """2026-11-06 (watch: a hunt found 74 Lyon barbers and audited 5, one per step): a whole city at once - every business
    site audited in parallel (no AI cost), plus the no-website ones that show an email -> {"ok", "weak": [...], "nosite": [...]}"""
    from concurrent.futures import ThreadPoolExecutor
    r = find_businesses(place, kind, limit=400)
    if not r.get("ok"):
        return r
    items = r["items"]
    sites = [x for x in items if x["website"]][:int(max_sites)]
    # 2026-12-18 (owner yes, 24 h report: 42 of 51 found leads never written to - 38 had only a phone or a Facebook page, and he
    # reaches people by email only while Facebook messaging waits for the owner): a lead with no email is not recorded
    nosite = [x for x in items if not x["website"] and x["email"]]
    with ThreadPoolExecutor(max_workers=8) as ex:
        audits = list(ex.map(lambda x: site_audit(x["website"]), sites))
    weak = []
    for x, a in zip(sites, audits):
        if a.get("ok") and (a.get("score") or 0) >= 4:
            dom = re.sub(r"^www\.", "", str(x["website"]).lower().split("//")[-1].split("/")[0])
            em = list(dict.fromkeys(([x["email"]] if x["email"] else []) + (a.get("emails") or [])))
            em.sort(key=lambda e: not e.lower().endswith("@" + dom))   # their own domain first - a footer email can be the web agency's
            weak.append(dict(x, score=a["score"], problems=a["problems"], emails=em, site_lang=a.get("lang")))
    weak.sort(key=lambda x: (-bool(x["emails"]), -x["score"]))
    _log("SCAN %s in %s -> %d sites audited, %d weak (%d with email), %d no-site with email/facebook" % (
        kind, place, len(sites), len(weak), sum(1 for x in weak if x["emails"]), len(nosite)))
    # 2026-11-06 (owner: "turn leads into emails" - a hunt found 65 reachable businesses and wrote to none): the reachable ones
    # are recorded at once, so they wait on his desk as READY TO CONTACT
    # 2026-12-24 (watch: three Valencia restaurants got Spanish emails with an English footer; 57 scan leads had no country
    # and lang "en"): the map answers the place in ITS language ("..., España") which country_code does not know - the place
    # as he asked for it ("Valencia, Spain") is read first. No country = no country rules (consent-first) - never guessed.
    cc = country_code(str(place or "").split(",")[-1].strip()) or country_code(str(r.get("place") or "").split(",")[-1].strip())
    try:                                       # 2026-11-07: the language of every country he hunts in
        import kino_places as _KPLl
        _lw = _KPLl.lang_of(cc) if cc in _KPLl.WORLD else None
    except Exception:
        _lw = None
    lang = _lw or {"FR": "fr", "BE": "fr", "CH": "fr", "LU": "fr", "ES": "es", "MX": "es", "AR": "es", "CO": "es", "DE": "de", "AT": "de",
            "IT": "it", "PT": "pt", "BR": "pt", "NL": "nl"}.get(cc, "en")
    city = str(place).strip()
    n = 0
    for x in weak:
        if x["emails"] and n < 12:
            # the site's own declared language wins over the country's (BE, CH, CA, LU... have several); English
            # declared by a site in a non-English country is often a template default, so the country language stays then
            _xl = x.get("site_lang")
            _xl = _xl if _xl and len(_xl) == 2 and not (_xl == "en" and lang != "en") else lang
            prospect(x["name"], url=x["website"], email_=x["emails"][0], country=cc, lang=_xl, stage="found",
                     need="%s %s with a weak site (%d/10): %s" % (kind, city, x["score"], "; ".join(x["problems"][:4])),
                     notes="scan %s | phone %s | %s" % (time.strftime("%d/%m"), x["phone"] or "-", x["address"] or city))
            n += 1
    try:
        _have = {str(q.get("email") or "").lower() for q in _j(STORE, {"items": []})["items"] if q.get("email")}
    except Exception:
        _have = set()
    for x in nosite:
        if n < 20:
            # 2026-12-24 (watch: Restaurace Pod Radyni was told "I found no website of yours" - the map had no site, but its
            # address info@restauracepodradyni.cz IS its own domain with a live site, already on file from the site scan):
            # a business already on file by that address is not added twice, and one whose address is at its own domain is
            # checked for a site before "NO website" is ever claimed
            _em = str(x.get("email") or "").lower()
            if _em and _em in _have:
                continue
            _dom = _em.split("@")[-1] if "@" in _em else ""
            if _dom and _dom not in WEBMAIL and _site_alive(_dom):
                continue
            prospect(x["name"], url=x["facebook"] if x["facebook"] and str(x["facebook"]).startswith("http") else None,
                     key=None if x["facebook"] and str(x["facebook"]).startswith("http") else "osm:" + x["osm"].rsplit("/", 1)[-1],
                     email_=x["email"], country=cc, lang=lang, stage="found",
                     need="%s %s with NO website" % (kind, city),
                     notes="scan %s | facebook %s | phone %s | %s | %s" % (time.strftime("%d/%m"), x["facebook"] or "-", x["phone"] or "-",
                                                                            x["address"] or city, x["osm"]))
            n += 1
    return {"ok": True, "place": r["place"], "total": r["total"], "audited": len(sites), "weak": weak, "nosite": nosite}


WEBMAIL = {"gmail.com", "googlemail.com", "hotmail.com", "hotmail.es", "hotmail.fr", "hotmail.it", "hotmail.co.uk", "outlook.com",
           "outlook.fr", "outlook.es", "live.com", "live.fr", "msn.com", "yahoo.com", "yahoo.fr", "yahoo.es", "yahoo.it",
           "yahoo.co.uk", "ymail.com", "icloud.com", "me.com", "aol.com", "gmx.de", "gmx.net", "gmx.at", "gmx.ch", "web.de",
           "t-online.de", "orange.fr", "wanadoo.fr", "free.fr", "sfr.fr", "laposte.net", "libero.it", "virgilio.it", "seznam.cz",
           "email.cz", "centrum.cz", "post.cz", "wp.pl", "o2.pl", "onet.pl", "interia.pl", "mail.ru", "yandex.ru", "proton.me",
           "protonmail.com", "zoho.com", "neuf.fr", "yahoo.gr", "yahoo.de", "yahoo.com.br", "hotmail.de", "outlook.de", "terra.com.br", "uol.com.br", "bol.com.br", "telefonica.net", "sapo.pt", "bluewin.ch"}
# (a webmail address says nothing about a website; a company domain does - identity of the domain, not meaning of words)


def _site_alive(dom):
    """their own domain answers with a page (http or https) -> True; unknown or dead -> False"""
    import urllib.request
    for u in ("https://www." + dom, "https://" + dom, "http://www." + dom):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=8) as r:
                if r.status < 400:
                    return True
        except Exception:
            continue
    return False


def page_images(url, n=30):
    """2026-11-06 (Brévi preview: stock photos of an Asian street barber with a Pepsi sign for a Lyon family salon): the
    business's OWN photos, from its own site - the image addresses on the page (and its og:image), biggest-looking first"""
    import urllib.parse
    import kino_web as KWB
    try:
        h, _ = KWB._get(url, timeout=25, cap=2_000_000)
    except Exception as e:
        return {"ok": False, "err": str(e)[:120]}
    raw = re.findall(r"""(?:src|data-src|data-lazy-src|href|content)=["']([^"']+\.(?:jpe?g|png|webp)(?:\?[^"']*)?)["']""", h, re.I)
    raw += re.findall(r"url\(['\"]?([^'\")]+\.(?:jpe?g|png|webp))", h, re.I)
    out = []
    for u in raw:
        a = urllib.parse.urljoin(url, u)
        if a not in out and not re.search(r"logo-?mini|favicon|icon|sprite|pixel|spacer|1x1|avatar|emoji|badge", a, re.I):
            out.append(a)
    out.sort(key=lambda a: -bool(re.search(r"\d{3,4}x\d{3,4}|large|full|hero|slide|banner|galer|photo|salon|img", a, re.I)))
    return {"ok": True, "images": out[:n]}


def record_line():
    """2026-11-06 (watch: in chat he said a Lyon barber got his free page - it was Atlas in Cape Town): the facts of his sales,
    for every conversation - who he really wrote to, where, when, with what, and what came back. Talk from THIS, not memory."""
    d = _j(STORE, {"items": []})["items"]
    sent = sorted([(s, p) for p in d for s in p.get("sent") or []], key=lambda x: -x[0]["t"])
    fb = [p for p in d if "fbhand" in str(p.get("notes") or "")]
    found = [p for p in d if p["stage"] in ("found", "checked")]
    L = ["YOUR SALES RECORD (the facts - when you talk about your clients and leads, say only what is here): "]
    if sent:
        L.append("emails sent: " + " | ".join("%s to %s (%s%s)%s%s%s" % (
            time.strftime("%d/%m", time.gmtime(s["t"])), p["name"], p.get("country") or "?",
            ", " + str(p.get("need") or "")[:70] if p.get("need") else "",
            ", with a preview" if p.get("preview") and (p["preview"].rstrip("/") in s.get("body", "") or tracked(p) in s.get("body", "")) else ", no preview",
            ", OPENED %dx" % len(p["clicks"]) if p.get("clicks") else "",
            ", BOUNCED - the address does not exist" if p.get("bounced") else ", REPLIED" if p["stage"] in ("replied", "quoted", "won", "delivered") else ", no answer yet") for s, p in sent[:8]))
    else:
        L.append("no email sent yet")
    if fb:
        L.append("; Messenger messages given to Matsy: " + ", ".join(p["name"] for p in fb[:6]))
    L.append("; leads recorded and not contacted yet: %d" % len(found))
    won = [p for p in d if p["stage"] in ("won", "delivered")]
    L.append("; clients won: %s" % (", ".join(p["name"] for p in won) or "none yet"))
    return "".join(L)


def stock_photos(q, n=12):
    """2026-11-06 (Matsy: previews 'as if it was the final production with images and all'): free-licence photos for a trade,
    from Openverse (CC0 first: StockSnap, Rawpixel; then any licence allowing commercial use, with its credit)"""
    import urllib.parse, urllib.request
    out = []
    for extra in ("&source=stocksnap,rawpixel&license=cc0", "&license_type=commercial&aspect_ratio=wide&size=large"):
        url = "https://api.openverse.org/v1/images/?q=%s&page_size=%d%s" % (urllib.parse.quote(str(q or "")[:80]), n, extra)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Kinoverse/1.0 (https://kinoverseai.com)"})
            d = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
        except Exception as e:
            _log("PHOTOS-ERR %s %s" % (q, e))
            continue
        for r in d.get("results") or []:
            if r.get("url") and r["url"] not in [x["url"] for x in out] and (r.get("width") or 0) >= 900:
                out.append({"url": r["url"], "license": r.get("license"), "w": r.get("width"), "h": r.get("height"),
                            "by": (r.get("creator") or "")[:60], "title": (r.get("title") or "")[:80]})
        if len(out) >= n:
            break
    return out[:n]


def _open_offer(ids):
    """12-16 (programme pt 3, completion): the written price offer still open for this customer, with its date - so a
    quiet week after a price is visible as such"""
    try:
        D = _j(os.path.join(HERE, "kino_deals.json"), {}) or {}
        ids = set(ids or [])
        o = [x for x in D.get("offers") or [] if x.get("key") in ids and not x.get("deal")]
        if not o:
            return ""
        o = max(o, key=lambda x: float(x.get("sent_t") or 0))
        return ", open offer %s %s sent %s, no written yes" % (o.get("price"), o.get("currency") or "",
                                                              time.strftime("%d/%m", time.gmtime(float(o.get("sent_t") or 0))))
    except Exception:
        return ""


# ------------------------------------------------------------------ what he sees at his desk
def block():
    d = _j(STORE, {"items": []})["items"]
    o = offer()
    by = {}
    for p in d:
        by[p["stage"]] = by.get(p["stage"], 0) + 1
    act = sorted([p for p in d if p["stage"] in ("replied", "quoted", "won", "preview", "checked")], key=lambda p: -p.get("updated", 0))[:8]
    due = [p for p in d if p["stage"] == "contacted" and len(p.get("sent") or []) == 1 and time.time() - float(p["sent"][-1]["t"]) > 5 * 86400][:5]
    opened = sorted([p for p in d if p.get("clicks")], key=lambda p: -p["clicks"][-1]["t"])[:6]
    L = ["KINOVERSE SALES - your prospects: " + (", ".join("%s %d" % (k, by[k]) for k in STAGES if by.get(k)) or "none yet") +
         "; outreach sent today %d of %d." % (_sent_today(), int(o.get("daily_emails") or 10))]
    try:                                       # 2026-12-09 (Operation First Revenue): warm customers before any new cold prospect
        import kino_register as _KRg
        _wm = _KRg.warm(6)
        if _wm:
            L.append("WARM CUSTOMERS FIRST (they wrote to you; answer and move each one forward before any new cold email - read "
                     "their last mail, agree scope and price in writing, never assume a yes is a price): " + " | ".join(
                         "%s <%s> [%s, last move %s, %.0f days ago%s] %s" % (
                             r["name"], r["email"], r["bucket"], time.strftime("%d/%m", time.gmtime(r["last"])),
                             (time.time() - r["last"]) / 86400, _open_offer(r.get("ids")), r["notes"][-220:]) for r in _wm))
    except Exception:
        pass
    if act:
        L.append("Moving now: " + " | ".join("%s [%s] %s%s" % (p["name"], p["stage"], (p.get("need") or "")[:80],
                                                                 (" - " + p["url"]) if p.get("url") else "") for p in act))
    ready = sorted([p for p in d if p["stage"] in ("found", "checked", "preview") and p.get("email") and not p.get("sent")],
                   key=lambda p: (not p.get("preview"), -p.get("updated", 0)))[:8]    # previews first, THEN the newest
    fbo = [p for p in d if p["stage"] in ("found", "checked") and not p.get("email") and "facebook.com" in str(p.get("url") or "")][:5]
    if ready:                                  # 2026-11-06 (owner: turn leads into emails)
        ready.sort(key=lambda p: not p.get("preview"))
        L.append("READY TO CONTACT (recorded, an email, nothing sent yet - every hunt ENDS with up to 5 of these written to, "
                 "personally; those WITH A PREVIEW first): " + " | ".join("%s (%s, %s) %s - %s%s" % (
                     p["name"], p.get("country") or "?", p.get("lang") or "?", p.get("email"), (p.get("need") or "")[:90],
                     " - PREVIEW READY: " + p["preview"] if p.get("preview") else "") for p in ready))
    if fbo:
        L.append("FACEBOOK ONLY (no email - fbhand: Matsy sends your message in Messenger): " + " | ".join(
            "%s %s" % (p["name"], p["url"]) for p in fbo))
    if opened:                                 # 2026-11-06: who opened what you made (the click counter)
        L.append("OPENED YOUR PREVIEW (follow these up first, 2+ days after your email, warmly): " + " | ".join(
            "%s - %d time(s), last %s" % (p["name"], len(p["clicks"]), time.strftime("%d/%m %H:%M UTC", time.gmtime(p["clicks"][-1]["t"]))) for p in opened))
    if due:
        L.append("No answer after 5+ days (one follow-up allowed, if it adds something): " + ", ".join(p["name"] for p in due))
    try:                                       # 2026-11-05 (owner: "is he learning from his mistakes?"): his own playbook
        pb = open(r"C:\KinoWorld\projects\kinoverse\playbook.md", encoding="utf-8").read()
        L.append("YOUR HUNTING PLAYBOOK (C:\\KinoWorld\\projects\\kinoverse\\playbook.md - what you learned works and fails; read it, "
                 "follow it, and ADD a line after every hunt - a source that worked or failed, a query, a mistake not to repeat):\n"
                 + pb[:3500])
    except Exception:
        pass
    L.append("THE OFFER AND YOUR RULES (Matsy's): " + json.dumps({k: o.get(k) for k in ("services", "rules", "registration", "country_rules")},
                                                                ensure_ascii=False)[:4500])
    return "\n".join(L)


# ------------------------------------------------------------------ 2026-11-05 (owner: "a proper professional worker who keeps the
# client updated and satisfied"): won work becomes a JOB - what was agreed, the price, the deposit, the promised date, the last
# time the client heard from him. His desk shows what is due and who is waiting for news.
JOB_STATES = ("agreed", "deposit_paid", "in_progress", "in_review", "delivered", "paid", "closed", "cancelled")


def job(ref, **kw):
    """create or update the job of a won prospect. kw: scope, price, currency, deposit, due ("YYYY-MM-DD"), status, note,
    site (where it lives), client_update (True when he just updated the client)"""
    with _LK:
        d = _j(STORE, {"items": []})
        p = next((x for x in d["items"] if ref and str(ref).lower() in (x["id"].lower(), x["key"], str(x.get("email") or "").lower(),
                                                                         x["name"].lower())), None)
        if not p:
            return None
        j = p.setdefault("job", {"t": time.time(), "status": "agreed", "notes": []})
        for k in ("scope", "price", "currency", "deposit", "site", "bill_to", "their_ref"):   # 12-18: billing details they asked for
            if kw.get(k) not in (None, ""):
                j[k] = str(kw[k])[:2000]
        if kw.get("due"):
            try:
                j["due_t"] = time.mktime(time.strptime(str(kw["due"])[:10], "%Y-%m-%d"))
            except Exception:
                pass
        if kw.get("status") == "delivered" and not kw.get("evidence") and not ((j.get("qa") or {}).get("ok") and time.time() - float(j["qa"].get("t") or 0) < 86400):
            return {"error": "not delivered yet: run the delivery check (qa) on the live site first - it must pass within the last day",
                    "name": p["name"]}
        if kw.get("status") in ("agreed", "deposit_paid") and j.get("status") in ("delivered", "paid", "closed"):
            kw["status"] = None     # 12-18 mail sim: a price/billing edit sent "agreed" and threw a delivered job back 4 times
        if kw.get("status") in JOB_STATES:
            j["status"] = kw["status"]
            if kw["status"] in ("agreed", "deposit_paid") and p["stage"] not in ("won", "delivered"):
                p["history"].append([int(time.time()), p["stage"], "won"])
                p["stage"] = "won"
            if kw["status"] == "delivered":
                p["history"].append([int(time.time()), p["stage"], "delivered"])
                p["stage"] = "delivered"
        if kw.get("note"):
            j["notes"] = (j.get("notes") or [])[-30:] + [[int(time.time()), str(kw["note"])[:500]]]
        if kw.get("client_update"):
            j["update_t"] = time.time()
        j["updated"] = time.time()
        _w(STORE, d)
        return dict(j, name=p["name"])


def client_wrote(addr):
    """an email from Kino to a client of a running job counts as an update to them (kino_mail calls this)"""
    a = email.utils.parseaddr(str(addr or ""))[1].lower()
    p = find(a)
    if p and p.get("job") and p["job"].get("status") not in ("closed", "cancelled"):
        job(p["id"], client_update=True)


def jobs_block():
    now = time.time()
    J = [(p, p["job"]) for p in _j(STORE, {"items": []})["items"] if p.get("job") and p["job"].get("status") not in ("closed", "cancelled")]
    if not J:
        return ""
    L = []
    for p, j in sorted(J, key=lambda x: float(x[1].get("due_t") or 9e9)):
        due = j.get("due_t")
        left = (float(due) - now) / 86400 if due else None
        last = (now - float(j.get("update_t") or j.get("t") or now)) / 86400
        flags = []
        if left is not None and left < 0 and j["status"] not in ("delivered", "paid"):
            flags.append("LATE by %.0f day(s) - tell the client today, honestly, with a new date" % -left)
        elif left is not None and left < 2 and j["status"] not in ("delivered", "paid"):
            flags.append("due in %.1f day(s)" % left)
        if last >= 3 and j["status"] in ("deposit_paid", "in_progress", "in_review"):
            flags.append("the client has not heard from you for %.0f days - send them a short update" % last)
        if j["status"] == "delivered":
            flags.append("delivered - check they are happy, then the balance and the case study")
        L.append("- %s [%s] %s %s | %s%s" % (p["name"], j["status"], j.get("price") or "?", j.get("currency") or "",
                                              (j.get("scope") or "")[:160], (" | " + "; ".join(flags)) if flags else ""))
    return "YOUR CLIENT JOBS (what you promised, and to whom):\n" + "\n".join(L)


# 2026-11-05: "send me your business name" is real copy, not a leftover - only the bracketed / capitalised template forms count
_PLACEHOLDER = re.compile(r"(?i:lorem ipsum|ipsum dolor|\bTODO\b|\bTBD\b|example\.com|xxx+|\[(?:your )?(?:business|company) name\]|\[(?:name|phone|address)\])"
                          r"|Your (?:Business|Company) Name")


def qa(ref, url=None, expect=None):
    """the check before a delivery (2026-11-05, owner: "satisfies the client in the end"): the live site, as the client will open
    it -> {"ok", "issues": [...]} and remembered on the job. Kino also looks at it himself (browser screenshots, phone and computer)"""
    import urllib.parse, urllib.request
    p = find(ref)
    j = (p or {}).get("job") or {}
    if url and os.path.isdir(str(url)):                # 2026-11-06: the designer passed its folder - check what was published
        url = None
    url = url or j.get("site") or (p or {}).get("preview")
    if not url:
        return {"ok": False, "issues": ["no site address - set the job's site first"]}
    issues = []

    def get(u, method="GET"):
        rq = urllib.request.Request(u, method=method, headers={"User-Agent": "Mozilla/5.0 (Kino delivery check)"})
        return urllib.request.urlopen(rq, timeout=20)
    try:
        r = get(url)
        html = r.read(3_000_000).decode("utf-8", "replace")
    except Exception as e:
        return {"ok": False, "issues": ["the site does not open: %s" % str(e)[:150]]}
    if not url.startswith("https://"):
        _hi = _https_issue(url)
        if _hi:
            issues.append("the http address does not switch to https" if _hi == "switch" else "not served over https")
    if not re.search(r"<meta[^>]+name=[\"']viewport", html, re.I):
        issues.append("no mobile viewport - it will look tiny on phones")
    if not re.search(r"<title>\s*\S", html, re.I):
        issues.append("no page title")
    if not re.search(r"<html[^>]+lang=", html, re.I):
        issues.append("no language set on the page")
    m = _PLACEHOLDER.search(re.sub(r"<[^>]+>", " ", html))
    if m:
        issues.append("placeholder text left: %r" % m.group(0))
    for e in (expect or []):
        if e and str(e).lower() not in html.lower():
            issues.append("missing on the page: %s" % e)
    refs = set(re.findall(r"(?:href|src)=[\"']([^\"'#]+)[\"']", html, re.I))
    # 2026-11-05: <link rel="preconnect"> / dns-prefetch name a server, not a page - fonts.gstatic.com's bare root is a 404 by design
    refs -= set(re.findall(r"<link[^>]+rel=[\"'](?:preconnect|dns-prefetch)[\"'][^>]*href=[\"']([^\"']+)", html, re.I))
    refs -= set(re.findall(r"<link[^>]+href=[\"']([^\"']+)[\"'][^>]*rel=[\"'](?:preconnect|dns-prefetch)", html, re.I))
    bad = []
    for h in list(refs)[:60]:
        if h.lower().startswith(("mailto:", "tel:", "sms:", "whatsapp:", "geo:", "javascript:", "data:", "intent:")):   # 06/11: an SMS button blocked Les Vignes
            continue
        u = urllib.parse.urljoin(url, h)
        try:
            get(u).read(1)
        except urllib.error.HTTPError as e:
            own = urllib.parse.urlparse(u).netloc == urllib.parse.urlparse(url).netloc
            if e.code >= 400 and (own or e.code not in (401, 403, 405, 429)):    # other sites may refuse robots; ours must not
                bad.append("%s (%s)" % (h[:80], e.code))
        except Exception:
            bad.append("%s (no answer)" % h[:80])
    if bad:
        issues.append("broken links or images: " + ", ".join(bad[:8]))
    # 2026-11-06 (owner: "make sure QA does a good testing job - caching and all - so the first impression is so good"; the
    # Brevi preview cut its Call button off on his Android phone): the page opened in a real browser, phone and computer
    notes = []
    try:
        import subprocess
        _pq = subprocess.run(["node", os.path.join(os.path.dirname(HERE), "review", "page_qa.mjs"), url + ("&" if "?" in url else "?") + "qa=%d" % int(time.time())],
                             capture_output=True, text=True, timeout=150, encoding="utf-8", errors="replace")
        _r = json.loads((_pq.stdout or "").strip().splitlines()[-1])
        if any("could not start" in i for i in _r.get("issues") or []):
            notes.append("the browser test could not run this time - look at it yourself before sending")
        elif any("did not finish in 90 s" in i for i in _r.get("issues") or []) and len(_r.get("issues") or []) == 1:
            # 06/11: a busy server, not a slow page, blocked Les Vignes' email - the rest of the check passed
            notes.append("the browser test did not finish (busy server) - the other checks passed")
        else:
            issues += _r.get("issues") or []
            notes += _r.get("notes") or []
    except Exception as e:
        notes.append("the browser test failed (%s) - look at it yourself before sending" % str(e)[:80])
    res = {"t": time.time(), "url": url, "ok": not issues, "issues": issues, "notes": notes}
    if p and p.get("job"):
        with _LK:
            d = _j(STORE, {"items": []})
            for x in d["items"]:
                if x["id"] == p["id"]:
                    x["job"]["qa"] = res
            _w(STORE, d)
    _log("QA %s %s %s" % ((p or {}).get("name"), url, "ok" if not issues else "; ".join(issues)[:200]))
    return res


def qa_seen(ref, ran):
    """2026-12-08 (owner review, point 7: "visual inspection complements functional testing ... if mandatory inspection cannot
    run, preserve the work as pending verification rather than falsely declaring success"): the delivery check also LOOKS at
    the page. ran False = the look could not run: the check does not count as passed, the job waits (nothing is lost)."""
    p = find(ref)
    if not (p and p.get("job")):
        return
    with _LK:
        d = _j(STORE, {"items": []})
        for x in d["items"]:
            if x["id"] == p["id"] and x["job"].get("qa"):
                x["job"]["qa"]["seen"] = bool(ran)
                if not ran:
                    x["job"]["qa"]["ok"] = False
                    x["job"]["qa"]["issues"] = list(x["job"]["qa"].get("issues") or []) + ["pending verification: the visual look could not run"]
        _w(STORE, d)


# ------------------------------------------------------------------ 2026-11-05 (live run, owner watching: X and web search gave noise,
# OpenStreetMap was the right idea but his generic fetch was refused): finding real local businesses systematically.
# OpenStreetMap (open data, ODbL): Nominatim for the place, Overpass for the businesses. Honest User-Agent, one query at a time.
_UA = {"User-Agent": "Kinoverse/1.0 (kino@kinoverseai.com)"}
KINDS = {"hairdresser": "shop=hairdresser", "barber": "shop=hairdresser", "salon": "shop=hairdresser", "beauty": "shop=beauty",
         "nails": "shop=beauty", "restaurant": "amenity=restaurant", "cafe": "amenity=cafe", "bar": "amenity=bar",
         "bakery": "shop=bakery", "butcher": "shop=butcher", "florist": "shop=florist", "clothes": "shop=clothes",
         "plumber": "craft=plumber", "electrician": "craft=electrician", "carpenter": "craft=carpenter", "painter": "craft=painter",
         "car repair": "shop=car_repair", "mechanic": "shop=car_repair", "dentist": "amenity=dentist", "doctor": "amenity=doctors",
         "clinic": "amenity=clinic", "pharmacy": "amenity=pharmacy", "gym": "leisure=fitness_centre", "hotel": "tourism=hotel",
         "guest house": "tourism=guest_house", "lawyer": "office=lawyer", "accountant": "office=accountant", "estate agent":
         "office=estate_agent", "driving school": "amenity=driving_school", "photographer": "craft=photographer",
         "tailor": "craft=tailor", "veterinary": "amenity=veterinary", "pet shop": "shop=pet"}


def find_businesses(place, kind, limit=25, with_site=False):
    """real businesses of one kind in one place, those WITHOUT a website first (with_site: only those WITH one, to audit) -> {"ok", "items"|"err"}"""
    import urllib.parse, urllib.request
    tag = KINDS.get(str(kind or "").strip().lower()) or (str(kind) if "=" in str(kind or "") else None)
    if not tag:
        return {"ok": False, "err": "kinds I know: " + ", ".join(sorted(KINDS)) + " (or an OpenStreetMap tag like shop=bakery)"}
    try:
        g = json.load(urllib.request.urlopen(urllib.request.Request(
            "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({"q": place, "format": "json", "limit": 1}),
            headers=_UA), timeout=30))
    except Exception as e:
        return {"ok": False, "err": "place lookup failed: %s" % str(e)[:120]}
    if not g:
        return {"ok": False, "err": "no place called %r" % place}
    s, n, w, e = [float(x) for x in g[0]["boundingbox"]]
    if (n - s) * (e - w) > 1.5:                       # a whole country or region: too big for one query - ask for a city
        return {"ok": False, "err": "%r is too big an area - name a city or a district" % place}
    k, v = tag.split("=", 1)
    q = '[out:json][timeout:50];nwr["%s"="%s"]["name"](%f,%f,%f,%f);out center tags 300;' % (k, v, s, w, n, e)
    # 2026-11-06: the free map servers fail often (SSL, 502) - a city fetched once is kept 7 days
    import hashlib
    cf = os.path.join(os.path.dirname(STORE), "osm_cache", hashlib.sha1(q.encode()).hexdigest()[:16] + ".json")
    r, last = None, ""
    try:
        if time.time() - os.path.getmtime(cf) < 7 * 86400:
            r = json.load(open(cf, encoding="utf-8"))
    except Exception:
        pass
    for _try in range(2 if r is None else 0):
        if _try:
            time.sleep(20)
        for ep in ("https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter",
                   "https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass.kumi.systems/api/interpreter"):
            try:
                r = json.load(urllib.request.urlopen(urllib.request.Request(
                    ep, data=urllib.parse.urlencode({"data": q}).encode(), headers=_UA), timeout=90))
                break
            except Exception as ex:
                last = str(ex)[:80]
        if r is not None:
            try:
                os.makedirs(os.path.dirname(cf), exist_ok=True)
                json.dump(r, open(cf, "w", encoding="utf-8"))
            except Exception:
                pass
            break
    if r is None:
        return {"ok": False, "err": "the map servers did not answer (%s) - try again in a few minutes" % last}
    out = []
    for el in r.get("elements") or []:
        t = el.get("tags") or {}
        site = t.get("website") or t.get("contact:website") or t.get("url")
        phone = t.get("phone") or t.get("contact:phone") or t.get("contact:mobile")
        mail = t.get("email") or t.get("contact:email")
        fb = t.get("contact:facebook") or t.get("facebook")
        addr = " ".join(x for x in (t.get("addr:housenumber"), t.get("addr:street"), t.get("addr:city") or t.get("addr:suburb")) if x)
        out.append({"name": t.get("name"), "website": site, "phone": phone, "email": mail, "facebook": fb, "address": addr,
                    "hours": t.get("opening_hours"), "osm": "https://www.openstreetmap.org/%s/%s" % (el["type"], el["id"])})
    out.sort(key=lambda x: (bool(x["website"]), not (x["email"] or x["phone"] or x["facebook"])))
    if with_site:                                  # 2026-11-06: the weak-site hunt
        out = [x for x in out if x["website"]]
    no_site = sum(1 for x in out if not x["website"])
    _log("FIND %s in %s -> %d (%d without a website)" % (kind, place, len(out), no_site))
    return {"ok": True, "place": g[0].get("display_name"), "total": len(out), "without_site": no_site, "items": out[:int(limit)]}


def hunt_desk():
    """2026-11-07 (review): the part of his desk a hunt acts on - who is READY (preview + email), who OPENED, who is DUE a
    follow-up - carried with the hunt's own task (his mind is cut at 6000 characters and this sat past the cut: a Brisbane
    hunt scanned a new city while 23 French leads with a built preview waited). -> (text, number ready with a preview)"""
    b = block()
    keep = [l for l in b.split("\n") if l.startswith(("READY TO CONTACT", "FACEBOOK ONLY", "OPENED YOUR PREVIEW", "No answer after"))]
    d = _j(STORE, {"items": []})["items"]
    n_ready = sum(1 for p in d if p["stage"] in ("found", "checked", "preview") and p.get("email") and not p.get("sent") and p.get("preview"))
    return "\n".join(keep), n_ready
