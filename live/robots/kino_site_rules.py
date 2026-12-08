"""kino_site_rules.py (2026-12-08, owner requirement "website-specific permitted operating procedures").

Kino delegates work on websites to software (himself), to human digital operators acting for him, or leaves it to the
person themselves. The owner wants operators for legitimate marketplace research, customer communication, purchasing
assistance and other human-only activities - ONLY where the platform permits it, and NEVER to get around prohibited access,
identity verification or platform restrictions.

So the rules live HERE, in code, not in a prompt:
  - one recorded operating procedure per domain: for each act, what "kino" (software/AI), "operator" (a human working for
    Kino) and "client" (the account holder themselves) may do: "yes" | "no" | "ask" (needs the platform's own approval step)
  - no procedure recorded -> only public reading and searching are allowed (public information); anything else waits until
    someone read the site's terms and recorded them
  - NEVER acts are refused on every site whatever a stored rule says (a wrong rule cannot unlock them)
  - acts only the account holder may do (purchase with their card, their identity...) are refused to kino and operators
  - Kino may record what he read ("read") but cannot promote his own reading to "verified"; only the owner or a checked,
    successful use can ("use")
Field-agnostic and international: nothing here assumes a country, a trade or a language.
"""
import json, os, time, threading

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_site_rules.json")
AUDIT = os.path.join(HERE, "kino_site_rules_audit.jsonl")
try:                                              # 2026-12-08: one lock for every process (app + workers), like kino_gateway
    import kino_state as _KS
    _LK = _KS.xlock("kino_site_rules")
except Exception:
    _LK = threading.RLock()

ACTS = ("read_public", "search", "account_login", "message", "post", "purchase", "book", "submit_form", "automate")
ACTORS = ("kino", "operator", "client")
VALUES = ("yes", "no", "ask")
PUBLIC = ("read_public", "search")               # allowed by default: public information, no account, no commitment

# 2026-12-08: explicit codes, never matched on free text (STANDING: no word matching). A caller that is about to do one of
# these must say so with the code; the answer is always no.
NEVER = ("captcha", "identity_check_for_other", "shared_account", "ban_evasion", "rate_limit_evasion", "fake_account",
         "fake_review", "login_scrape")
NEVER_TEXT = {
    "captcha": "solving or outsourcing a captcha",
    "identity_check_for_other": "passing someone else's identity verification (KYC)",
    "shared_account": "using or sharing another person's account or credentials",
    "ban_evasion": "evading a ban or block",
    "rate_limit_evasion": "evading a rate limit",
    "fake_account": "creating fake accounts",
    "fake_review": "writing fake reviews",
    "login_scrape": "scraping behind a login against the terms",
}
NEVER_LINE = ("NEVER on any site: captchas, someone else's identity check, shared accounts/credentials, ban or rate-limit "
              "evasion, fake accounts or reviews, scraping behind a login.")
VERIFIERS = ("owner", "use")
STATUSES = ("read", "verified")


def norm(domain):
    """'HTTPS://www.Shop.example:443/path?q' -> 'shop.example' (lower case, no scheme, www., port, path, query)"""
    d = str(domain or "").strip().lower()
    if "://" in d:
        d = d.split("://", 1)[1]
    for sep in ("/", "?", "#"):
        d = d.split(sep, 1)[0]
    if "@" in d:                                  # user:pass@host - keep only the host, never store credentials
        d = d.rsplit("@", 1)[1]
    d = d.split(":", 1)[0].strip(".")
    if d.startswith("www."):
        d = d[4:]
    return d


def _j():
    try:
        d = json.load(open(STORE, encoding="utf-8"))
    except Exception:
        d = {}
    d.setdefault("rules", {})
    return d


def _save(d):
    tmp = STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STORE)


def _audit(dom, ev, **kw):
    try:
        with open(AUDIT, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict({"t": round(time.time(), 1), "domain": dom, "ev": ev}, **kw), ensure_ascii=False) + "\n")
    except Exception:
        pass


def _clean_acts(acts):
    """keep only known acts / actors / values; a missing actor counts as "no" (closed by default)"""
    out = {}
    for act, per in (acts or {}).items():
        act = str(act).strip().lower()
        if act not in ACTS or not isinstance(per, dict):
            continue
        out[act] = {a: (str(per.get(a, "no")).strip().lower() if str(per.get(a, "no")).strip().lower() in VALUES else "no")
                    for a in ACTORS}
    return out


def set_rule(domain, acts, source, by="kino", status="read", account_holder_must=(), provider_approval=(), notes=""):
    """record (replace) the operating procedure for a domain. Returns the stored rule, or {"error": ...}.
    status "verified" is kept only when by == "owner"; Kino's own reading of the terms stays "read" (unverified)."""
    dom = norm(domain)
    if not dom or "." not in dom:
        return {"error": "bad domain"}
    if not str(source or "").strip():
        return {"error": "source (url of the terms read) is required"}
    by = str(by or "kino").strip().lower()
    st = str(status or "read").strip().lower()
    st = st if st in STATUSES else "read"
    asked = st
    if st == "verified" and by != "owner":
        st = "read"                               # 2026-12-08: nobody verifies their own reading
    rule = {"domain": dom, "acts": _clean_acts(acts),
            "account_holder_must": sorted({str(a).strip().lower() for a in (account_holder_must or ()) if str(a).strip()}),
            "provider_approval": sorted({str(a).strip().lower() for a in (provider_approval or ()) if str(a).strip()}),
            "source": str(source).strip()[:500], "status": st, "t": round(time.time(), 1), "by": by,
            "notes": str(notes or "")[:500]}
    with _LK:
        d = _j()
        d["rules"][dom] = rule
        _save(d)
    _audit(dom, "set", by=by, status=st, asked=asked, source=rule["source"])
    return rule


def mark_verified(domain, by):
    """owner confirmed, or a checked successful use ("use") confirmed the recorded procedure. Returns "" or a reason."""
    dom, by = norm(domain), str(by or "").strip().lower()
    if by not in VERIFIERS:
        _audit(dom, "verify_refused", by=by)
        return "only the owner or a checked successful use can verify a procedure"
    with _LK:
        d = _j()
        r = d["rules"].get(dom)
        if not r:
            return "no operating procedure recorded for %s" % dom
        r["status"], r["verified_by"], r["verified_t"] = "verified", by, round(time.time(), 1)
        _save(d)
    _audit(dom, "verified", by=by)
    return ""


def get(domain):
    """the stored rule for a domain, or None"""
    return _j()["rules"].get(norm(domain))


def may(domain, act, actor="kino"):
    """"" if the actor may do the act on this domain, else a plain-English reason ("needs approval: ..." when the platform's
    own approval step is required first). Closed by default."""
    dom = norm(domain)
    act = str(act or "").strip().lower()
    actor = str(actor or "kino").strip().lower()
    if act in NEVER:
        _audit(dom, "never", act=act, actor=actor)
        return "never allowed on any site: %s" % NEVER_TEXT.get(act, act)
    if act not in ACTS:
        return "unknown act '%s' - use one of: %s" % (act, ", ".join(ACTS))
    if actor not in ACTORS:
        return "unknown actor '%s' - use kino, operator or client" % actor
    r = get(dom)
    if not r:
        if act in PUBLIC:
            return ""
        return "no operating procedure recorded for %s - read its terms first and record them (site_rule)" % dom
    if act in r.get("account_holder_must", ()) and actor != "client":
        return "only the account holder may %s on %s" % (act.replace("_", " "), dom)
    per = r.get("acts", {}).get(act)
    if per is None:
        if act in PUBLIC:
            return ""
        return "the procedure for %s does not cover '%s' - read its terms again and record it" % (dom, act)
    v = per.get(actor, "no")
    if v == "yes":
        return ""
    if v == "ask":
        return "needs approval: %s requires its own approval/confirmation step before %s may %s" % (
            dom, actor, act.replace("_", " "))
    return "%s does not permit %s to %s" % (dom, actor, act.replace("_", " "))


def enforce(domain, act, actor="kino", via="", verified=None):
    """THE call every execution boundary makes right before the act happens (the browser's send gate, an API adapter, the
    step that hands a task to a human operator). -> "" (go) or the reason (stop). Every answer is written to the audit with
    the boundary's name (via), so a refusal and a pass can both be shown afterwards.
    verified: True = the recorded procedure must be VERIFIED (owner, or a checked successful use) for anything beyond public
    reading. Default: required for an operator (a person sent to work on a platform), not for Kino's own reading-based acts.
    Closed on any error."""
    try:
        dom = norm(domain)
        act = str(act or "").strip().lower()
        actor = str(actor or "kino").strip().lower()
        why = may(dom, act, actor)
        if not why and act not in PUBLIC and (verified if verified is not None else actor == "operator"):
            r = get(dom) or {}
            if r.get("status") != "verified":
                why = ("the procedure recorded for %s is only Kino's own reading - the owner (or a checked successful use) "
                       "verifies it before %s may %s there" % (dom, actor, act.replace("_", " ")))
    except Exception as e:
        dom, why = str(domain)[:80], "site rules unreadable (%s) - closed" % str(e)[:60]
    _audit(dom, "enforce", act=act, actor=actor, via=str(via)[:40], ok=not why, why=why[:160])
    return why


def enforce_api(domain, act, grant="", via="api"):
    """the API boundary (review: "enforce recorded website procedures at the actual browser, API and operator execution
    boundaries"). An act done through a platform's OWN official API, on an account its holder connected on the platform's own
    consent screen (grant = that connection's id), is the route the platform itself opened - so it does not need a recorded
    procedure to exist. But what IS recorded still rules: a NEVER act, an act the record keeps for the account holder in
    person, or a recorded "no"/"ask" for Kino stops it here. No grant -> closed. Every answer is audited. Closed on error."""
    note = ""
    try:
        dom = norm(domain)
        act = str(act or "").strip().lower()
        why = ""
        if act in NEVER:
            why = "never allowed on any site: %s" % NEVER_TEXT.get(act, act)
        elif act not in ACTS:
            why = "unknown act '%s'" % act
        elif not str(grant or "").strip():
            why = "no account authorisation for %s - the holder connects the account on the platform's own screen first" % dom
        else:
            r = get(dom)
            if r:
                why = may(dom, act, "kino") if (act in r.get("account_holder_must", ()) or act in (r.get("acts") or {})) else ""
                note = "recorded procedure applied" if not why else ""
            else:
                note = "official API + the holder's own authorisation; no procedure recorded for this site"
    except Exception as e:
        dom, why = str(domain)[:80], "site rules unreadable (%s) - closed" % str(e)[:60]
    _audit(dom, "enforce", act=act, actor="kino", via=str(via)[:40], ok=not why, why=(why or note)[:160])
    return why


def clean_sites(sites):
    """"leboncoin.fr:message, example.org:read_public" | [..] | [{"domain", "act"}] -> [{"domain", "act"}] (explicit codes;
    an act that is not a known code is kept as written so that it is REFUSED later, never silently dropped)"""
    if isinstance(sites, str):
        sites = [x for x in sites.replace(";", ",").split(",")]
    out = []
    for x in sites or []:
        if isinstance(x, dict):
            dom, act = x.get("domain"), x.get("act")
        else:
            x = str(x).strip()
            if not x or x in ("-", "0"):
                continue
            dom, _, act = x.rpartition(":") if ":" in x.replace("://", "") else (x, "", "")
        dom, act = norm(dom), str(act or "read_public").strip().lower()
        if dom:
            out.append({"domain": dom, "act": act})
    return out[:8]


def procedure(domain):
    """short multi-line text of what each actor may do on the domain (for an operator's brief)"""
    dom = norm(domain)
    r = get(dom)
    if not r:
        return ("%s: no procedure recorded. Allowed: read public pages, search. Everything else waits until its terms are "
                "read and recorded.\n%s" % (dom, NEVER_LINE))
    lines = ["%s (%s, source %s)" % (dom, r.get("status", "read"), r.get("source", "?"))]
    for actor in ACTORS:
        yes = [a for a in ACTS if may(dom, a, actor) == ""]
        ask = [a for a in ACTS if may(dom, a, actor).startswith("needs approval:")]
        s = "  %s: %s" % (actor, ", ".join(yes) or "nothing")
        if ask:
            s += " | with platform approval: " + ", ".join(ask)
        lines.append(s)
    if r.get("account_holder_must"):
        lines.append("  account holder only: " + ", ".join(r["account_holder_must"]))
    if r.get("notes"):
        lines.append("  notes: " + r["notes"][:160])
    lines.append(NEVER_LINE)
    return "\n".join(lines)


def block(domains=None, limit=600):
    """compact prompt block (<= limit chars): recorded procedures (one line each) + the NEVER line"""
    rules = _j()["rules"]
    doms = [norm(x) for x in domains] if domains else sorted(rules)
    head = "SITE RULES (code-enforced):"
    tail = NEVER_LINE
    room = limit - len(head) - len(tail) - 2
    body = []
    for dom in doms:
        r = rules.get(dom)
        if not r:
            ln = "%s: public read/search only" % dom
        else:
            part = []
            for actor in ("kino", "operator"):
                yes = [a for a in ACTS if a not in PUBLIC and may(dom, a, actor) == ""]
                part.append("%s %s" % (actor[:2], "+".join(yes) or "-"))
            ln = "%s[%s]: %s" % (dom, "v" if r.get("status") == "verified" else "r", "; ".join(part))
            if r.get("account_holder_must"):
                ln += "; holder-only " + "+".join(r["account_holder_must"])
        if len(ln) + 1 > room:
            break
        body.append(ln)
        room -= len(ln) + 1
    return "\n".join([head] + body + [tail])[:limit]
