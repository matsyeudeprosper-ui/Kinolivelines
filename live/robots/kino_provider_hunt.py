"""kino_provider_hunt.py (2026-12-25, global PM: "independent international provider acquisition" - providers OUTSIDE France,
from permitted sources only, so a buyer anywhere can be matched).

Two lanes, both feeding the one supplier registry (kino_suppliers) as CANDIDATES - never consented:
  social : people who publicly OFFER their own services on Bluesky / Mastodon (the posts kino_demand already read and
           flagged as a seller - read-only here) and whose post is not in French. Each person once (their profile is the
           key); their own public profile page becomes the candidate's address, so the registry reads it at its source
           like every supplier. Their country is NOT guessed - it stays unknown until they say it.
  muse   : once a day, one market outside France (rotating), a supplier_search job to Muse - her own logged-in accounts,
           Facebook groups and Yoojo where it serves that market, public professional pages. Her finds come back the usual
           way (radar/suppliers-muse.json -> kino_suppliers.ingest -> candidate).
Consent only ever comes from the person's own written yes, through kino_suppliers.consent (unchanged). Nothing here writes
to anyone: the outreach words are Kino's, through the usual gates (one touch per person, duplicate-contact rules, Dot's
review). Blocked sources (kino_match.SOURCE_BLOCKED: AlloVoisins, Leboncoin) are skipped. Meaning is never read by word
lists here: the only checks are structural (the post's language code, its address, ISO country codes).
"""
import json
import os
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_provider_hunt.json")
LOG = os.path.join(HERE, "kino_provider_hunt.log")
DEMAND = os.path.join(HERE, "kino_demand.json")
HOME_LANG = "fr"                 # the posts in the home language are the French lane's, not this one's
PER_ROUND = 3                    # new candidates per round into the registry (each costs a reading there)
PER_DAY = 12
MUSE_EVERY_S = 24 * 3600
MUSE_TYPE = "supplier_search"
# markets outside France, rotated one a day (any Whop-blocked one is skipped by kino_payelig at run time)
MARKETS = ("GB", "US", "CA", "BE", "CH", "DE", "ES", "IT", "NL", "IE", "PT", "AU", "SN", "CI", "MA", "CM")


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _st():
    return __import__("kino_state")


def _fix(d):
    d.setdefault("people", {})
    d.setdefault("days", {})
    d.setdefault("muse", {})
    return d


def load(path=None):
    return _fix(_st().read(path or STORE, default=dict) or {})


def _mut(fn, path=None):
    out = []

    def f(d):
        out.append(fn(_fix(d)))
    _st().update(path or STORE, f, default=dict)
    return out[0] if out else None


def profile(rec):
    """a seller post -> (person key, their own public profile address) or ("", "")"""
    who = str(rec.get("who") or "").strip().lstrip("@")
    where = str(rec.get("where") or "").lower()
    url = str(rec.get("url") or "")
    if not who:
        return "", ""
    if where == "bluesky" and "." in who and "/" not in who:
        return "bsky:" + who.lower(), "https://bsky.app/profile/" + who
    if where == "mastodon":
        if "@" in who:
            user, inst = who.split("@", 1)
        else:
            user, inst = who, urllib.parse.urlparse(url).netloc
        if user and inst and "/" not in inst:
            return "masto:%s@%s" % (user.lower(), inst.lower()), "https://%s/@%s" % (inst, user)
    return "", ""


def _blocked(rec):
    try:
        import kino_match as KM
        return KM.source_blocked(rec) or ""
    except Exception as e:                  # cannot check -> treated as blocked (fail closed)
        return "source check unavailable: %s" % str(e)[:80]


def social_candidates(demand_path=None):
    """seller posts not in the home language -> [(key, profile_url, rec)] one per person, oldest first"""
    try:
        leads = json.load(open(demand_path or DEMAND, encoding="utf-8")).get("leads") or {}
    except Exception:
        return []
    out, seen = [], set()
    for rec in sorted((r for r in leads.values() if isinstance(r, dict)), key=lambda r: float(r.get("found") or 0)):
        if not rec.get("seller") or str(rec.get("lang") or "").lower() in (HOME_LANG, ""):
            continue
        key, prof = profile(rec)
        if not key or key in seen or _blocked(rec) or _blocked({"url": prof}):
            continue
        seen.add(key)
        out.append((key, prof, rec))
    return out


def social_round(now=None, path=None, sup_path=None, demand_path=None, per_round=PER_ROUND):
    """-> new candidates added to the registry this round"""
    import kino_suppliers as KS
    now = now or time.time()
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    st = load(path)
    left = max(0, min(per_round, PER_DAY - int(st["days"].get(day) or 0)))
    added = []
    for key, prof, rec in social_candidates(demand_path):
        if len(added) >= left:
            break
        if key in st["people"]:
            continue
        cand = {"name": str(rec.get("who") or key)[:120], "website": prof, "lead_id": "",
                "notes": ("found offering their own services in a public %s post (%s, language %s); country unknown until "
                          "they say it; candidate only - no consent" % (rec.get("where"), rec.get("url"), rec.get("lang")))[:400]}
        try:
            new = KS.add(cand, by="hunt", now=now, path=sup_path)
        except Exception as e:
            _log("add failed %s: %s" % (key, str(e)[:120]))
            continue

        def f(d, key=key, prof=prof, rec=rec, new=new):
            d["people"][key] = {"profile": prof, "where": rec.get("where"), "post": rec.get("url"), "lang": rec.get("lang"),
                                "country": "", "status": "candidate", "at": now, "registry": "new" if new else "known"}
            if new:
                d["days"][day] = int(d["days"].get(day) or 0) + 1
            for k in sorted(d["days"])[:-14]:
                d["days"].pop(k, None)
        _mut(f, path)
        if new:
            added.append(key)
            _log("CANDIDATE %s %s" % (key, prof))
    return added


def next_market(st, now):
    import kino_payelig as KP
    done = st["muse"].get("markets") or {}
    ok = [m for m in MARKETS if KP.eligible(m, "whop")[0] is True]
    return min(ok, key=lambda m: (float(done.get(m) or 0), MARKETS.index(m))) if ok else ""


def muse_brief(market):
    import kino_payelig as KP
    return ("International provider search (outside France) - market %s. With your own logged-in accounts (Facebook groups, "
            "Yoojo where it serves this market) and public professional pages: find 3-5 independent providers or small firms "
            "in %s who publicly offer services people often ask for (home services, beauty and hair, tutoring, design, "
            "translation, web, repairs). For each: name, their own page, services, area served, public prices if shown, a "
            "public business contact, evidence links. Add them to radar/suppliers-muse.json as usual. They are CANDIDATES: "
            "do NOT contact anyone, do not say they agreed to anything. Never AlloVoisins or Leboncoin. Payments there would "
            "go through %s." % (market, market, " / ".join(KP.rails(market)["rails"]) or "no rail - skip"))


def muse_round(repo, now=None, path=None, submit=None, caps=None):
    """one supplier_search job a day to Muse -> the job record or None"""
    now = now or time.time()
    st = load(path)
    if now - float(st["muse"].get("last") or 0) < MUSE_EVERY_S:
        return None
    market = next_market(st, now)
    if not market:
        return None
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    spec = {"to": "muse", "task_type": MUSE_TYPE, "brief": muse_brief(market), "lead_id": "phunt:%s:%s" % (market, day),
            "priority": "normal", "deadline_hours": 48, "inputs": {"market": market, "lane": "provider_hunt"}}
    try:
        if submit is None:
            import kino_delegate as D
            caps = D.capabilities(repo, now) if caps is None else caps
            submit = lambda sp: D.submit(repo, sp, caps, now)
        s = submit(spec) or {}
    except Exception as e:
        s = {"why": "not sent: %s" % str(e)[:160]}

    def f(d):
        d["muse"]["last"] = now           # one attempt a day, sent or not (no retry storm on a busy teammate)
        if s.get("rel"):
            d["muse"].setdefault("markets", {})[market] = now
        d["muse"]["last_result"] = {"market": market, "at": now, "rel": s.get("rel"), "why": str(s.get("why") or "")[:200]}
    _mut(f, path)
    _log("MUSE %s -> %s" % (market, s.get("rel") or s.get("why")))
    return s if s.get("rel") else None


def round_(repo=None, now=None, path=None, sup_path=None, demand_path=None, submit=None, caps=None):
    now = now or time.time()
    out = {"social": [], "muse": None}
    try:
        out["social"] = social_round(now, path, sup_path, demand_path)
    except Exception as e:
        _log("social round failed: %s" % str(e)[:160])
    if repo or submit:
        try:
            out["muse"] = muse_round(repo, now, path, submit, caps)
        except Exception as e:
            _log("muse round failed: %s" % str(e)[:160])
    return out


def summary(path=None):
    st = load(path)
    return {"people": len(st["people"]), "last_muse": st["muse"].get("last_result")}
