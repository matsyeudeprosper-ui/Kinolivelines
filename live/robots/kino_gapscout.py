"""kino_gapscout.py - 2026-12-26 (owner-confirmed global acquisition spec, phase 3 pt 2: "German plumbing demand is real but
local provider book has no match -> trigger suitable independent provider scout; also trigger source scout if repeated
coverage gap; only proceed with appropriate verified contact and available qualified provider").

kino_match already hunts a provider for ONE request (hunt_round). This module looks across requests: the same kind of work
in the same market, asked by GAP_MIN or more different people within DAYS, matched and nobody fitted = a COVERAGE GAP.

  gaps()     the gaps, from the match book: kind of work (labels grouped by his model once a day - never by word lists) x
             market (the country, else the language area; 'remote' when the work is done at a distance) -> people, requests,
             state. Counts only.
  round_()   at most SCOUT_PER_ROUND gap a round, SCOUT_PER_DAY a day: his own web search for independent businesses who do
             this work there -> picks -> CANDIDATES in the supplier registry (kino_suppliers.add, lead 'gap:<key>'). A
             candidate is read and verified on its own pages before it counts; every gate (eligibility, permitted door,
             consent, fee rule) applies as for any provider. Nothing here contacts anyone and nothing is spent but his calls.
             A gap still open after SCOUT_MAX scouts with no usable provider becomes 'source_scout_needed': a new source
             (not a new provider search) is what is missing - shown in the report for the source scouts (Muse / Dot).
  summary()  report: open gaps, scouted, candidates, usable providers found, source scouts needed.

Store robots/kino_gapscout.json. Tests pass a path and their own ask / search / add (never the real web or registry)."""
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_gapscout.json")
LOG = os.path.join(HERE, "kino_match.log")
DAYS = 14
GAP_MIN = 2                    # different people asking the same kind of work in the same market
SCOUT_PER_ROUND = 1
SCOUT_PER_DAY = 3
SCOUT_MAX = 3                  # scouts per gap before a SOURCE is what is missing
RESCOUT_S = 72 * 3600          # a gap is scouted again only after this, and only when more people asked since
CANON_EVERY_S = 24 * 3600
CANON_MAX = 60

CANON_SYS = (
    "You group labels for kinds of work that real people asked for. For EACH label give the canonical kind of work it "
    "belongs to, in 1-3 plain English words (the same words for labels that mean the same trade: 'moving', 'moving "
    "transport' and 'removals' are one kind). Any trade or field. Answer ONLY JSON: {\"map\": {\"<label>\": \"<kind>\"}}")
GAP_Q_SYS = (
    "You are Kino, a commercial intermediary. Several different real people asked for the kind of work below in this market, "
    "and nobody you know does it. Write the ONE web search that would find real independent businesses or professionals "
    "who do exactly this work and serve this market (or at a distance when the work allows it). Use the language people use "
    "there and their usual words for the trade. Answer ONLY JSON: {\"query\": \"...\", \"why\": \"short\"}")


def _st():
    return __import__("kino_state")


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s GAPSCOUT %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), line))
    except Exception:
        pass


def _norm(x):
    try:
        import kino_hunt_mix as HM
        return HM.norm(x)
    except Exception:
        return str(x or "").strip().lower()[:60] or "?"


def _fix(d):
    for k, v in (("canon", {}), ("canon_t", 0), ("gaps", {}), ("days", {}), ("learned", {})):
        d.setdefault(k, v)
    return d


def load(path=None):
    return _fix(_st().read(path or STORE, default=dict) or {})


def _person(p):
    return str((p or {}).get("who") or (p or {}).get("url") or (p or {}).get("id") or "").strip().lower()


def _market(p):
    r = p.get("read") or {}
    if str(r.get("remote") or "") == "yes":
        return "remote"
    try:
        import kino_geo as G
        return G.geo_key(p.get("lang") or "", r.get("country") or "")
    except Exception:
        return str(r.get("country") or "unknown").upper() or "unknown"


def _label(p):
    r = p.get("read") or {}
    return _norm(r.get("sector") or r.get("service"))


def nobody_fits(p):
    """matched, and nobody fitted (a request still waiting for its first matching is not a gap yet)"""
    lm = p.get("last_match")
    return isinstance(lm, dict) and lm.get("n") == 0 and p.get("matched_at")


def gaps(match=None, now=None, canon=None, days=DAYS):
    """-> {key 'kind|market': {kind, market, people, requests, labels, last}} for groups with GAP_MIN+ different people"""
    now = now or time.time()
    if match is None:
        import kino_match as M
        match = M.load()
    canon = canon or {}
    G = {}
    for p in (match.get("profiles") or {}).values():
        if p.get("side") != "demand" or p.get("mandate") or p.get("privacy") == "refuse":
            continue                              # a provider's mandate customer has their provider; a refused one is out
        if now - float(p.get("found") or p.get("first") or 0) > days * 86400 or not nobody_fits(p):
            continue
        lab = _label(p)
        if lab == "?":
            continue
        kind = canon.get(lab) or lab
        k = "%s|%s" % (kind, _market(p))
        g = G.setdefault(k, {"kind": kind, "market": k.split("|", 1)[1], "people": set(), "requests": 0, "labels": set(),
                             "services": [], "last": 0})
        g["people"].add(_person(p))
        g["requests"] += 1
        g["labels"].add(lab)
        s = str((p.get("read") or {}).get("service") or "")[:80]
        if s and s not in g["services"]:
            g["services"] = (g["services"] + [s])[:6]
        g["last"] = max(g["last"], float(p.get("found") or 0))
    return {k: dict(g, people=len(g["people"]), labels=sorted(g["labels"])) for k, g in G.items() if len(g["people"]) >= GAP_MIN}


def learned(kind, market="", lang="", service="", now=None, path=None):
    """12-26 (owner: category learning): a kind of work first seen in a GENUINE request -> a provider scout for it, from
    ONE person (no GAP_MIN wait). Same budget, same rules: candidates only, verified on their own pages, nobody contacted."""
    now = now or time.time()
    try:
        import kino_geo as G
        mk = G.geo_key(lang or "", market or "")
    except Exception:
        mk = str(market or "unknown").upper() or "unknown"
    k = "%s|%s" % (_norm(kind), mk)

    def f(x):
        _fix(x)
        L = x["learned"].setdefault(k, {"kind": _norm(kind), "market": mk, "first": now, "services": []})
        s = str(service or "")[:80]
        if s and s not in L["services"]:
            L["services"] = (L["services"] + [s])[:6]
        L["last"] = now
        x["learned"] = {kk: v for kk, v in x["learned"].items() if now - float(v.get("last") or 0) < DAYS * 86400}
    _st().update(path or STORE, f, default=dict)
    return k


def labels(match, now, days=DAYS):
    return sorted(set(_label(p) for p in (match.get("profiles") or {}).values()
                      if p.get("side") == "demand" and nobody_fits(p) and now - float(p.get("found") or 0) <= days * 86400) - {"?"})


def refresh_canon(match, now, path=None, ask=None):
    """once a day: his model groups the new kind-of-work labels (meaning by the model, never by word lists)"""
    d = load(path)
    new = [x for x in labels(match, now) if x not in d["canon"]][:CANON_MAX]
    if not new or now - float(d.get("canon_t") or 0) < CANON_EVERY_S and len(new) < 5:
        return d["canon"]
    res = (ask or _ask)(CANON_SYS, "Labels:\n" + "\n".join("- " + x for x in new), "haiku")
    m = (res or {}).get("map") if isinstance(res, dict) else None
    if not isinstance(m, dict):
        return d["canon"]
    got = {_norm(k): _norm(v) for k, v in m.items() if _norm(k) in new and _norm(v) != "?"}

    def f(x):
        _fix(x)
        x["canon"].update(got)
        for lab in new:
            x["canon"].setdefault(lab, lab)          # asked once; a label the model left out keeps its own name
        x["canon_t"] = now
    _st().update(path or STORE, f, default=dict)
    return dict(d["canon"], **got)


def _ask(system, user, model="haiku"):
    import kino_match as M
    return M._ask(system, user, model=model)


def due(g, st, now):
    sc = st.get("scouts") or []
    if st.get("state") in ("source_scout_needed", "covered"):
        return False
    if not sc:
        return True
    return len(sc) < SCOUT_MAX and now - float(sc[-1].get("t") or 0) >= RESCOUT_S and g["people"] > int(sc[-1].get("people") or 0)


def round_(now=None, path=None, match=None, ask=None, search=None, add=None, usable_for=None):
    """-> list of scouted gap keys"""
    now = now or time.time()
    if path is not None and (ask is None or search is None or add is None):
        return []                                  # a test store never searches the real web nor writes the real registry
    live = path is None
    if match is None:
        import kino_match as M
        match = M.load()
        if M._share_tight() or M._calls_left(match, now) <= 2:
            return []                              # matchmaking's share is for requests in progress now
    canon = refresh_canon(match, now, path, ask)
    G = gaps(match, now, canon)
    d = load(path)
    for k, L in d["learned"].items():                # 12-26: a newly learned category is scouted from its first request
        if k not in G and now - float(L.get("last") or 0) < DAYS * 86400:
            G[k] = {"kind": L["kind"], "market": L["market"], "people": 1, "requests": 1, "labels": [L["kind"]],
                    "services": L.get("services") or [], "last": float(L.get("last") or 0), "learned": True}
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    today = int(d["days"].get(day) or 0)
    if usable_for is None:
        usable_for = _usable_for
    # a gap where a usable provider now exists is covered (state kept for the report)
    cov = {k for k in G if usable_for(k, live)}
    todo = sorted((k for k in G if k not in cov and due(G[k], d["gaps"].get(k) or {}, now)),
                  key=lambda k: (-G[k]["people"], -G[k]["last"]))
    done = []
    if search is None:
        import kino_web as KW
        search = KW.search
    if add is None:
        import importlib
        import kino_suppliers as KSu
        add = importlib.reload(KSu).add
    import kino_match as M
    for k in todo[:max(0, min(SCOUT_PER_ROUND, SCOUT_PER_DAY - today))]:
        g = G[k]
        req = "Kind of work: %s\nMarket: %s\nDifferent people who asked in the last %d days: %d\nWhat they asked for: %s" % (
            g["kind"], g["market"], DAYS, g["people"], "; ".join(g["services"]) or g["kind"])
        q = (ask or _ask)(GAP_Q_SYS, req, "haiku")
        query = str((q or {}).get("query") or "").strip()[:200] if isinstance(q, dict) else ""
        res = []
        if query:
            try:
                res = search(query, 8) or []
            except Exception:
                res = []
        picks = []
        if res:
            pk = (ask or _ask)(M.HUNT_PICK_SYS, "Request (several people): " + req + "\n\nSearch results:\n" + "\n".join(
                "- %s | %s | %s" % (x.get("title"), x.get("url"), x.get("snippet")) for x in res[:8]), "haiku")
            urls = {x.get("url") for x in res}
            picks = [x for x in ((pk or {}).get("picks") or []) if isinstance(x, dict) and x.get("website") in urls][:3] \
                if isinstance(pk, dict) else []
        added = 0
        for x in picks:
            if add({"name": str(x.get("name") or "")[:120], "website": x["website"], "services": x.get("services"),
                    "coverage": x.get("coverage"), "lead_id": "gap:" + k,
                    "notes": "found by Kino for a repeated gap: %s in %s (%d people; %s)" % (
                        g["kind"], g["market"], g["people"], str(x.get("why") or "")[:160])}, by="kino", now=now):
                added += 1
        if live:
            M._spend(2 if res else 1, now, None)

        def f(x, k=k, g=g, n=len(picks), a=added, qq=query, rn=len(res)):
            _fix(x)
            st = x["gaps"].setdefault(k, {"first": now, "kind": g["kind"], "market": g["market"], "scouts": []})
            if g.get("learned"):
                st["origin"] = "learned"
            st["scouts"] = (st["scouts"] + [{"t": now, "query": qq, "results": rn, "picked": n, "new": a,
                                             "people": g["people"]}])[-SCOUT_MAX:]
            st["people"], st["last_seen"] = g["people"], now
            if len(st["scouts"]) >= SCOUT_MAX and not any(s.get("new") for s in st["scouts"]):
                st["state"] = "source_scout_needed"
            x["days"][day] = int(x["days"].get(day) or 0) + 1
            x["days"] = {dd: v for dd, v in x["days"].items() if dd >= time.strftime("%Y-%m-%d", time.gmtime(now - 7 * 86400))}
        _st().update(path or STORE, f, default=dict)
        _log("%s: %d people, nobody fits -> search %r -> %d results, %d picked, %d new candidates" % (
            k, g["people"], query[:90], len(res), len(picks), added))
        done.append(k)

    def g2(x):
        _fix(x)
        for k in G:
            st = x["gaps"].setdefault(k, {"first": now, "kind": G[k]["kind"], "market": G[k]["market"], "scouts": []})
            st["people"], st["requests"], st["last_seen"] = G[k]["people"], G[k]["requests"], now
            if k in cov:
                st["state"] = "covered"
            elif st.get("state") == "covered":
                st.pop("state", None)
        x["gaps"] = {k: v for k, v in x["gaps"].items() if now - float(v.get("last_seen") or 0) < 2 * DAYS * 86400}
    _st().update(path or STORE, g2, default=dict)
    return done


def _usable_for(k, live=True):
    """a usable provider (page-verified or match-ready consent) that came from this gap's scout"""
    if not live:
        return False
    try:
        import kino_suppliers as KSu
        return any(("gap:" + k) in (s.get("leads") or []) and KSu.usable(s) for s in KSu.load()["suppliers"].values())
    except Exception:
        return False


def source_scout_needed(path=None):
    return sorted(k for k, v in load(path)["gaps"].items() if v.get("state") == "source_scout_needed")


def summary(path=None, now=None):
    now = now or time.time()
    d = load(path)
    G = d["gaps"]
    st = lambda v: v.get("state") or ("scouted" if v.get("scouts") else "open")
    by = {}
    for v in G.values():
        by[st(v)] = by.get(st(v), 0) + 1
    rows = sorted(G.items(), key=lambda kv: -int(kv[1].get("people") or 0))[:20]
    return {"gaps": len(G), "by_state": by,
            "scouts_7d": sum(int(v) for v in d["days"].values()),
            "candidates_added": sum(int(s.get("new") or 0) for v in G.values() for s in v.get("scouts") or []),
            "rows": [{"kind": v.get("kind"), "market": v.get("market"), "people": v.get("people"), "state": st(v),
                      "scouts": len(v.get("scouts") or []), "candidates": sum(int(s.get("new") or 0) for s in v.get("scouts") or [])}
                     for k, v in rows],
            "source_scout_needed": [k for k, v in G.items() if v.get("state") == "source_scout_needed"],
            "rule": "candidates only; verified on their own pages before matching; nobody contacted here"}
