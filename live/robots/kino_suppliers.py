"""kino_suppliers.py (2026-12-19, owner: "act as a genuine autonomous commercial intermediary ... a parallel supplier radar ...
a reusable supplier registry with verified terms, service coverage, availability, quality and contact details").

A supplier is a BUSINESS whose work Kino can connect a buyer to, or subcontract: an agency, a studio, a platform with a
partner / referral / affiliate / reseller / wholesale programme, a local firm. (His bench - kino_market.bench_* - stays the
list of individual helpers he hires and pays himself.)

  sources : Muse and Dot write candidates to their own files in the private KinoLab-Bridge (radar/suppliers-muse.json,
            radar/suppliers-dot.json); Kino may add his own (add()). Nobody's word is a fact: every candidate is
  verify  : read AT ITS SOURCE (kino_source_check.fetch: public pages only, robots.txt obeyed, no login) - the business's
            site and, when given, its programme / terms page. His model reads what the pages actually show: does the
            business exist and offer those services, where, the programme's written terms (with a quote), a public business
            contact. Terms not printed on a page he read are NOT verified terms. Unreadable = stays a candidate (3 tries).
  match   : for one buyer's request, the verified suppliers are ranked by what serves the BUYER (fit, coverage, quality,
            availability, price for the buyer). The ranking model never sees commission terms - money for Kino cannot pick
            the supplier; the terms are attached after the choice, with what must be disclosed to the buyer.
  publish : his verified registry (business facts only) to radar/kino-suppliers.json, so Muse and Dot do not research
            the same firm twice.
Nothing here contacts anyone, promises anything or commits money. Meaning is read by the model, never by word lists.
"""
import json
import os
import re
import time
import urllib.parse


def fb_norm(u):
    """a Facebook page address in one spelling (www, no query, no trailing slash, lower case) - or "" """
    u = str(u or "").strip().split("?")[0].split("#")[0].rstrip("/")
    m = re.match(r"https?://(?:www\.|m\.|web\.)?(?:facebook|fb)\.com/(.+)$", u, flags=re.I)
    return ("https://www.facebook.com/" + m.group(1)).lower() if m else ""

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_suppliers.json")
LOG = os.path.join(HERE, "kino_suppliers.log")
PARTNER_FILES = (("muse", "radar/suppliers-muse.json"), ("dot", "radar/suppliers-dot.json"))
PUBLISH = "radar/kino-suppliers.json"
VERIFY_PER_ROUND = 4   # 12-22 night: Kino's own web finds wait here before they can be matched
RETRY_S = 6 * 3600
TRIES = 3
REVERIFY_S = 30 * 86400          # verified terms are read again after this (programmes change)
TERM_TYPES = ("referral", "affiliate", "reseller", "wholesale", "recurring_commission", "subcontract", "partner", "none")

VERIFY_SYS = (
    "You are Kino. You keep a registry of businesses (suppliers) whose work you could connect buyers to or subcontract. "
    "Below: what a research partner claimed about one business, and the text of the public pages you just read yourself. "
    "Record ONLY what the pages actually show - a claim the pages do not support is not verified. Commission or partner "
    "terms count as verified only when they are written on a page you read: quote them word for word.\n"
    "Answer ONLY a JSON object: {\"exists\": true|false, \"name\": \"the business name as shown\", \"services\": [\"what it "
    "offers, short\"], \"coverage\": [\"countries / cities it serves, or 'remote worldwide'\"], \"availability\": \"what the pages "
    "say about taking new work, or unknown\", \"price_for_buyer\": \"prices shown, or unknown\", \"terms\": [{\"type\": \"referral|"
    "affiliate|reseller|wholesale|recurring_commission|subcontract|partner|none\", \"detail\": \"rate, duration, conditions\", "
    "\"quote\": \"exact words from the page\", \"url\": \"the page\"}], \"contact\": {\"channel\": \"email|form|phone|facebook_page|none\", "
    "\"detail\": \"the public business contact exactly as printed\", \"url\": \"page where it is printed\", \"purpose\": \"business|customer_request|customer_support|general\"}, \"contacts\": [every OTHER way of contact the pages print for this business, "
    "same form plus where it is invited: {\"channel\": \"email|form|phone|whatsapp|facebook_page|booking\", \"detail\": \"exactly as "
    "printed\", \"url\": \"page\", \"purpose\": \"business|customer_request|customer_support|general\" (customer_support = help for "
    "existing customers or accounts: never a door for an approach), \"invites\": {\"ok\": true|false, \"quote\": \"exact words "
    "inviting contact there\"}}], \"quality\": "
    "{\"score\": 0-5, \"evidence\": \"what you saw: portfolio, reviews, years, certifications - or why unknown\"}, "
    "\"approach\": {\"ok\": true|false, \"quote\": \"exact words from a page\", \"why\": \"short\"} (12-22 owner: a published "
    "address alone is NOT permission. Kino writes to a business about a REAL customer's request it could take (as that "
    "customer's go-between) or about working together. ok = true when a page itself invites new customers' requests, "
    "bookings or quotes, or business enquiries, to that contact - a booking or quote page counts, because a customer's "
    "request is exactly what it invites - quoted word for word; false when nothing invites it or a page refuses "
    "solicitation / marketing / sales approaches), "
    "\"route\": {\"type\": \"true_supplier|partner_invited_channel|platform_directory|customer_booking|unknown\", \"quote\": "
    "\"exact words from a page\", \"why\": \"short\"} (12-24 Dot + Kino, Zenaba: WHAT this business is to you. true_supplier = "
    "it does the work itself (a salon, a freelancer, a firm). partner_invited_channel = a platform or firm whose pages invite "
    "partners, resellers or business enquiries. platform_directory = a marketplace or directory listing other people's "
    "work, with no partner invitation. customer_booking = a page where a customer books or asks for herself. Only the first "
    "two may receive a commercial approach or a commission ask; for the last two the buyer can book there directly), "
    "\"regulated\": {\"profession\": \"the regulated profession if this business practises one (lawyer, notary, doctor, "
    "pharmacist, financial adviser, insurance broker, real-estate agent...), else empty\", \"jurisdiction\": \"country/state "
    "it practises in\", \"referral_fee\": \"restricted|unknown\", \"why\": \"short\"} (12-24 Dot, a German law "
    "firm: some professions may not pay or receive a fee for a referred client. restricted = their professional rules in "
    "that jurisdiction limit referral fees or commissions; unknown otherwise. Your reading never clears a fee: only a "
    "qualified professional's review of that jurisdiction's rules can. This is a caution flag, not legal advice), "
    "\"concerns\": \"anything doubtful, or empty\", \"why\": \"one short line\"}")
REG_FEES = ("allowed", "restricted", "unknown")


def fee_blocked(reg):
    """12-24 (Dot, then Dot + Kino fail-closed review): -> why no fee may be proposed to / earned from this provider, else "".
    FAILS CLOSED: a missing, malformed or partial classification blocks (older records until re-read). A regulated
    profession blocks whatever the model said ('allowed' is not legal clearance) unless reg["cleared"] records a qualified
    professional's review of that jurisdiction's rules ({by, evidence, at}). Only a well-formed reading with no regulated
    profession lets a fee be asked."""
    if not isinstance(reg, dict) or not isinstance(reg.get("profession"), str) or reg.get("referral_fee") not in REG_FEES:
        return "its professional classification is missing or unreadable (re-read pending) - no fee is proposed until it is known"
    prof = reg["profession"].strip()
    if not prof:
        return ""
    cl = reg.get("cleared")
    if isinstance(cl, dict) and str(cl.get("by") or "").strip() and str(cl.get("evidence") or "").strip():
        return ""
    return ("%s%s: a regulated profession - referral fees %s, and no qualified review has cleared one; no commission, fee "
            "or paid referral of any kind is proposed (held)" % (
                prof, (" (%s)" % reg["jurisdiction"]) if reg.get("jurisdiction") else "",
                "restricted by their professional rules" if reg.get("referral_fee") == "restricted" else "possibly restricted"))


def unclassified(reg):
    """the reading has not given a well-formed classification yet (older record, re-read pending)"""
    return not isinstance(reg, dict) or not isinstance(reg.get("profession"), str) or reg.get("referral_fee") not in REG_FEES


def canon_id(provider):
    """'supplier:Anwalt-KG.de#r=x' / 'https://www.anwalt-kg.de' -> 'anwalt-kg.de' (registry key form); non-registry -> ''"""
    k = str(provider or "").split("#")[0].strip()
    if not k.lower().startswith("supplier:"):
        return ""
    k = k.split(":", 1)[1].strip().lower()
    k = re.sub(r"^https?://", "", k)
    return (k[4:] if k.startswith("www.") else k).rstrip("/")


def fee_check(provider, suppliers=None):
    """12-24 fail closed: a provider key -> why no fee, else "". Unknown identity, a non-registry provider, an unreadable
    registry or a missing classification all block."""
    try:
        if suppliers is None:
            suppliers = load()["suppliers"]
        i = canon_id(provider)
        if not i:
            return "this provider is not a classified registry supplier - no fee is proposed"
        rec = suppliers.get(i) if isinstance(suppliers, dict) else None
        if not isinstance(rec, dict):
            return "supplier %s is not in the registry - no fee is proposed" % i
        return fee_blocked(rec.get("regulated"))
    except Exception as e:
        return "the supplier registry could not be read (%s) - no fee is proposed" % str(e)[:80]


ROUTE_TYPES = ("true_supplier", "partner_invited_channel", "platform_directory", "customer_booking", "unknown")
ROUTE_COMMERCIAL = ("true_supplier", "partner_invited_channel")

MATCH_SYS = (
    "You are Kino. A buyer asked for the work below. You may connect them to a supplier or have one deliver under your "
    "coordination. Rank the suppliers by what serves THE BUYER best: fit to the request, where they work, quality evidence, "
    "availability, likely price for the buyer. You are not shown any commission on purpose - it must not influence the "
    "choice. A supplier that does not fit is left out; an empty list is a fine answer.\n"
    "Answer ONLY a JSON object {\"ranked\": [{\"id\": \"supplier id\", \"fit\": 0-5, \"why\": \"short\"}], \"gap\": \"what kind of "
    "supplier is still missing, or empty\"}")


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _st():
    return __import__("kino_state")


def _fix(d):
    d.setdefault("suppliers", {})
    return d


def load(path=None):
    return _fix(_st().read(path or STORE, default=dict) or {})


def _mut(fn, path=None):
    out = []

    def f(d):
        out.append(fn(_fix(d)))
    _st().update(path or STORE, f, default=dict)
    return out[0] if out else None


def host(u):
    try:
        h = urllib.parse.urlparse(u if "://" in str(u) else "https://" + str(u)).netloc.lower()
        return h[4:] if h.startswith("www.") else h
    except Exception:
        return ""


def sid(rec):
    h = host(rec.get("website") or "")
    base = h or re.sub(r"[^a-z0-9]+", "-", str(rec.get("name") or "").lower()).strip("-")
    return base[:80]


def _path(u):
    """'/a/b' of a page inside a site, '' for its home page"""
    try:
        u = str(u or "")
        seg = [x for x in urllib.parse.urlparse(u if "://" in u else "https://" + u).path.lower().split("/") if x]
        return ("/" + "/".join(seg))[:60] if seg else ""
    except Exception:
        return ""


def add(rec, by="kino", now=None, path=None):
    """a candidate (from a partner file or Kino himself) -> registry; known ids keep their verified facts"""
    now = now or time.time()
    i = sid(rec)
    if not i or not (rec.get("website") or rec.get("terms_url")):
        return None

    def f(d):
        nonlocal i
        s = d["suppliers"].get(i)
        # 12-23 dispatcher (owner pt 2: recruit providers): a host whose record is a page INSIDE it (a booking platform, a
        # directory, a social page) holds many providers - another page there is another provider, not 'already known'.
        # A host whose record is its home page is one business's own site: its other pages stay that business.
        w = str(rec.get("website") or "")
        nm = lambda x: "".join(ch for ch in str(x or "").casefold() if ch.isalnum())
        if s and _path(w) and _path(w) != _path(s.get("website")) and (
                _path(s.get("website")) or (nm(rec.get("name")) and nm(s.get("name"))
                                            and nm(rec.get("name")) not in nm(s.get("name"))
                                            and nm(s.get("name")) not in nm(rec.get("name")))):
            # 12-23 night (watch: bo.zenaba.fr - the marketplace's home record - took every salon page on it as its own
            # claim, so its contact claim flipped and it was re-read 14 times in 3 h): a page inside a host under ANOTHER
            # business name is another business, even when the host's record is its home page
            i = (i + _path(w))[:80]
            s = d["suppliers"].get(i)
        claim = {k: rec.get(k) for k in ("name", "website", "services", "coverage", "programme", "terms_url", "contact",
                                         "availability", "quality_evidence", "lead_id", "notes", "contacts") if rec.get(k)}
        if s:
            # 12-23 b (owner pt 5): a NEW contact claim is read again at source, soon. 12-23 night (watch: bo.zenaba.fr was
            # re-read 14 times in 3 h - a partner file lists several entries on the same page, each with its own contact, so
            # the claim alternated every ingest): only a contact never claimed before triggers it, not one seen already
            hc = json.dumps([rec.get("contact") if isinstance(rec.get("contact"), dict) else None, rec.get("contacts") or None],
                            sort_keys=True, ensure_ascii=False)[:2000]
            if "claims_seen" not in s:          # a record from before: what its partners already claimed counts as seen
                s["claims_seen"] = [json.dumps([c.get("contact") if isinstance(c.get("contact"), dict) else None,
                                                c.get("contacts") or None], sort_keys=True, ensure_ascii=False)[:2000]
                                    for c in (s.get("claims") or {}).values() if isinstance(c, dict)]
            seen = s["claims_seen"]
            if (isinstance(rec.get("contact"), dict) or rec.get("contacts")) and hc not in seen:
                if seen or (s.get("claims") or {}).get(by):
                    s["recheck"] = now
                s["claims_seen"] = (seen + [hc])[-20:]
            s.setdefault("claims", {})[by] = claim
            if rec.get("lead_id"):
                s["leads"] = sorted(set((s.get("leads") or []) + [rec["lead_id"]]))[-50:]
            return False
        d["suppliers"][i] = {"id": i, "name": str(rec.get("name") or i)[:120], "website": rec.get("website") or "",
                             "terms_url": rec.get("terms_url") or (rec.get("programme") or {}).get("terms_url") or "",
                             "status": "candidate", "by": by, "first": now, "claims": {by: claim},
                             "leads": [rec["lead_id"]] if rec.get("lead_id") else [], "tries": 0}
        return True
    return _mut(f, path)


def _items(raw):
    if isinstance(raw, dict):
        raw = raw.get("suppliers") or raw.get("items") or []
    return [x for x in raw or [] if isinstance(x, dict)]


def ingest(bridge, path=None, now=None):
    """partner files in the Bridge -> new candidates"""
    n = 0
    for by, rel in PARTNER_FILES:
        try:
            raw = json.load(open(os.path.join(bridge, rel), encoding="utf-8"))
        except Exception:
            continue
        for x in _items(raw):
            if add(x, by=by, now=now, path=path):
                n += 1
    return n


def _due(s, now):
    if s.get("status") in ("rejected", "consented"):
        return False                  # 12-24: a consented provider (own words, often a social profile only) is not page-read
    if s.get("recheck") and now - float(s.get("tried_at") or 0) > 600:
        return True
    if s.get("status") == "verified":
        # 12-22 night: a record read before the approach question is read again once (permission is now part of it)
        # 12-24 final remediation (my own 673c163a): a failed re-read (quota said no -> "retry") kept a verified record due
        # EVERY round - 4 records read 19 times an hour on the live (match) slice and starved reading/routing/matching.
        # A re-read of a known firm waits RETRY_S after its last try, whatever the reason it is due.
        return (now - float(s.get("verified_at") or 0) > REVERIFY_S or "approach" not in s or "route" not in s
                or "regulated" not in s) \
            and now - float(s.get("tried_at") or 0) > RETRY_S
    return int(s.get("tries") or 0) < TRIES and now - float(s.get("tried_at") or 0) > RETRY_S


def verify_one(s, ask, fetch=None):
    """-> fields to store (status verified / candidate / rejected)"""
    import kino_source_check as SC
    fetch = fetch or SC.fetch
    urls = list(dict.fromkeys(u for u in (s.get("website"), s.get("terms_url")) if u))
    for c in (s.get("claims") or {}).values():
        for x in [c.get("contact")] + list(c.get("contacts") or []):   # every page a claimed channel names
            u = x.get("url") if isinstance(x, dict) else None
            if u and str(u).startswith(("http://", "https://")) and u not in urls:
                urls.append(u)
    pages, blocked, found = [], [], {}
    for u in urls[:4]:
        r = fetch(u)
        if r.get("status") == "ok" and r.get("text"):
            cts = (r.get("facts") or {}).get("contacts") or {}
            found[r.get("final") or u] = cts
            found.setdefault(u, cts)
            pages.append("PAGE %s\n%s%s" % (r.get("final") or u, str(r["text"])[:5000], (
                "\n[contacts printed on this page (whole page, footer included): emails %s; forms on the page: %d; "
                "its own Facebook page linked: %s]"
                % (", ".join(cts.get("emails") or []) or "none", int(cts.get("forms") or 0),
                   ", ".join(cts.get("facebook") or []) or "none")) if cts else ""))
        else:
            blocked.append("%s (%s)" % (u, r.get("why") or r.get("status")))
    if not pages:
        return {"status": "candidate", "why": "no page could be read: " + "; ".join(blocked)[:200], "retry": True}
    res = ask(VERIFY_SYS, "CLAIMED:\n%s\n\n%s" % (json.dumps(s.get("claims") or {}, ensure_ascii=False)[:3000], "\n\n".join(pages)))
    if not isinstance(res, dict):
        return {"status": "candidate", "why": "no answer from the reading", "retry": True}
    if res.get("exists") is not True:
        return {"status": "rejected", "why": str(res.get("why") or "the pages do not show this business")[:200]}
    read = " ".join(pages)
    terms = []
    for t in res.get("terms") or []:
        if not isinstance(t, dict) or str(t.get("type")) not in TERM_TYPES or t.get("type") == "none":
            continue
        q = " ".join(str(t.get("quote") or "").split())
        t2 = {"type": t["type"], "detail": str(t.get("detail") or "")[:240], "quote": q[:300], "url": str(t.get("url") or "")[:300]}
        # a quote that is not in what he read is the model's guess, not a written term
        t2["verified"] = bool(q) and q[:60].lower() in " ".join(read.split()).lower()
        terms.append(t2)
    ct = res.get("contact") if isinstance(res.get("contact"), dict) else {}
    printed = {e for c in found.values() for e in (c.get("emails") or [])}
    formed = {u for u, c in found.items() if int(c.get("forms") or 0)}
    fbs = {fb_norm(u) for c in found.values() for u in (c.get("facebook") or [])}
    flat = " ".join(read.split()).lower()
    ct = _check_contact(ct, flat, printed, formed, fbs) or {"channel": "none", "detail": "", "url": ""}
    q = res.get("quality") if isinstance(res.get("quality"), dict) else {}
    ap = res.get("approach") if isinstance(res.get("approach"), dict) else {}
    aq = " ".join(str(ap.get("quote") or "").split())
    # an invitation counts only when its words are on a page he read (the model's guess is not a permission)
    ap_ok = ap.get("ok") is True and bool(aq) and aq[:60].lower() in flat
    # 12-23 eve (owner: channel-independent): every other channel the pages print, each checked the same way, each with
    # its own invitation (quoted, on a page he read) - the router (kino_route) picks the fastest one someone can use
    others = []
    for c in (res.get("contacts") or [])[:6]:
        c2 = _check_contact(c, flat, printed, formed, fbs) if isinstance(c, dict) else None
        if not c2 or c2["channel"] == "none" or (c2["channel"], c2["detail"]) == (ct.get("channel"), ct.get("detail")):
            continue
        iv = c.get("invites") if isinstance(c.get("invites"), dict) else {}
        iq = " ".join(str(iv.get("quote") or "").split())
        c2["invites"] = {"ok": iv.get("ok") is True and bool(iq) and iq[:60].lower() in flat, "quote": iq[:300]}
        if str(c.get("purpose") or "") in ("business", "customer_request", "customer_support", "general"):
            c2["purpose"] = c["purpose"]
        others.append(c2)
    rt = res.get("route") if isinstance(res.get("route"), dict) else {}
    route = {"type": rt.get("type") if rt.get("type") in ROUTE_TYPES else "unknown",
             "quote": " ".join(str(rt.get("quote") or "").split())[:300], "why": str(rt.get("why") or "")[:200]}
    rg = res.get("regulated") if isinstance(res.get("regulated"), dict) else {}
    _pr = rg.get("profession")
    regulated = {"profession": _pr.strip()[:80] if isinstance(_pr, str) else "(unreadable)",
                 "jurisdiction": str(rg.get("jurisdiction") or "")[:60],
                 "referral_fee": "restricted" if rg.get("referral_fee") == "restricted" else "unknown",   # 'allowed' never kept
                 "why": str(rg.get("why") or "")[:200]} if rg else None   # no reading -> missing -> blocks (fee_blocked)
    return {"status": "verified", "route": route, "regulated": regulated, "approach": {"ok": ap_ok, "quote": aq[:300], "why": str(ap.get("why") or "")[:200]}, "name": str(res.get("name") or s.get("name"))[:120],
            "services": [str(x)[:80] for x in (res.get("services") or [])][:12],
            "coverage": [str(x)[:60] for x in (res.get("coverage") or [])][:12],
            "availability": str(res.get("availability") or "unknown")[:200],
            "price_for_buyer": str(res.get("price_for_buyer") or "unknown")[:200], "terms": terms,
            "contact": dict({"channel": str(ct.get("channel") or "none")[:16], "detail": str(ct.get("detail") or "")[:200],
                             "url": str(ct.get("url") or "")[:300]},
                            **({"purpose": res["contact"]["purpose"]} if isinstance(res.get("contact"), dict) and
                               res["contact"].get("purpose") in ("business", "customer_request", "customer_support", "general")
                               else {})), "contacts": others,
            "quality": {"score": max(0, min(5, int(q.get("score") or 0))) if str(q.get("score") or "0").isdigit() else 0,
                        "evidence": str(q.get("evidence") or "")[:300]},
            "concerns": str(res.get("concerns") or "")[:240], "why": str(res.get("why") or "")[:200]}


CHANNEL_WORDS = ("email", "form", "phone", "whatsapp", "facebook_page", "booking", "none")


def _check_contact(ct, flat, printed, formed, fbs):
    """one claimed contact -> the same contact as printed on a page he read, or None (never a guessed one)"""
    ch = str(ct.get("channel") or "").strip().lower()
    if ch not in CHANNEL_WORDS:
        return None
    det = " ".join(str(ct.get("detail") or "").split()).lower()
    hit = [e for e in printed if e in det]
    if ch == "email" and hit:                               # the address itself, without the words around it
        det = hit[0]
        ct = dict(ct, detail=hit[0])
    ok = (not det or det in flat or det in printed                     # printed on a page he read
          or ch in ("form", "booking") and (str(ct.get("url") or "") in formed or not ct.get("url") and formed))
    if ch in ("phone", "whatsapp"):
        dg = re.sub(r"\D", "", det)
        ok = len(dg) >= 8 and dg[-8:] in re.sub(r"\D", "", flat)
    if ch == "facebook_page":
        # 12-23 (owner yes: Facebook page messages to providers): only the page THEIR OWN SITE links - never one found elsewhere
        fu = fb_norm(ct.get("url") or ct.get("detail"))
        ok = bool(fu) and fu in fbs
        if ok:
            ct = dict(ct, url=fu, detail=fu)
    if not ok:
        return None
    if ch == "form" and not ct.get("url") and formed:
        ct = dict(ct, url=sorted(formed)[0])
    return {"channel": ch[:16], "detail": str(ct.get("detail") or "")[:200], "url": str(ct.get("url") or "")[:300]}


def _sup_ask(system, user):
    """12-19 (owner: "split" the demand budget): supplier work asked under its own name -> its own share
    (demand_suppliers_usd_day), never the customer hunt's or contact research's"""
    import kino_demand as KD
    import robot_warm as W
    raw = W.ask_text(system, user, model="sonnet", timeout=120, log=KD.LOG, warm=False) or ""
    i = raw.find("{")
    try:
        return json.JSONDecoder().raw_decode(raw[i:])[0] if i >= 0 else None
    except Exception:
        return None


def _sup_ask_live(system, user):
    """12-23 b (owner pt 6: "protect sufficient budget and model capacity for active commercial opportunities, including
    provider verification ... moving expenditure to another limited budget must not simply relocate the bottleneck"): a
    provider checked FOR a request already in progress is booked like the other in-progress work (kino_spend_guard.lane_of
    -> the leads share: 30 USD/day, ~2-3 used) - the 0.5 USD registry share stays for the rest. Same call, same rules.
    The model is called HERE (the guard books by the function that calls it); in the hour it rides the hot requests' own
    slice (kino_match_calls.log + _TL.hot, robot_warm.call_class), not the search hunt's."""
    import robot_warm as W
    W._TL.hot = True
    try:
        raw = W.ask_text(system, user, model="sonnet", timeout=120, log=os.path.join(HERE, "kino_match_calls.log"),
                         warm=False) or ""
    finally:
        W._TL.hot = False
    i = raw.find("{")
    try:
        return json.JSONDecoder().raw_decode(raw[i:])[0] if i >= 0 else None
    except Exception:
        return None


def live_urls(mpath=None):
    """the request urls in commercial progress (kino_match.committed_ids + the dispatcher's recruiting) -> set"""
    try:
        import kino_match as KM
        d = KM.load(mpath)
        ids = KM.committed_ids(d, time.time())
        return set().union(set(), *(KM.same_keys(d["profiles"][k].get("url")) for k in ids if k in d["profiles"]))
    except Exception:
        return set()


def round_(now=None, path=None, ask=None, fetch=None, bridge=None, per_round=VERIFY_PER_ROUND, live=None, ask_live=None):
    now = now or time.time()
    if bridge:
        ingest(bridge, path=path, now=now)
        try:
            ingest_consents(bridge, path=path, now=now)
        except Exception as e:
            _log("consent ingest failed: %s" % str(e)[:160])
        if path is None:
            # 12-25 (global PM): the international provider lane - candidates only, never consent; it writes to nobody
            try:
                import kino_provider_hunt as PH
                PH.round_(bridge, now)
            except Exception as e:
                _log("provider hunt failed: %s" % str(e)[:160])
    if ask is None:
        import kino_contact_find as CF
        ask = _sup_ask
    if ask_live is None and path is None:
        # 12-23 eve (live: the team loop passes its own ask, so providers FOR a request in progress were booked on the
        # 1.50 USD research share and refused all afternoon): the live registry's hot checks always use the protected lane
        ask_live = _sup_ask_live
    live = live_urls() if live is None and path is None else (live or set())
    due = [s for s in load(path)["suppliers"].values() if _due(s, now)]
    _keys = getattr(__import__("kino_match"), "same_keys", lambda u: {u})
    hot = lambda s: bool(set().union(set(), *map(_keys, s.get("leads") or [])) & live)
    # a provider for a request in progress first, and on top of the round's normal count (they ARE the bottleneck)
    todo = sorted([s for s in due if hot(s)], key=lambda s: float(s.get("first") or 0))[:per_round * 2] + \
        sorted([s for s in due if not hot(s)], key=lambda s: (-len(s.get("leads") or []), float(s.get("first") or 0)))[:per_round]
    done = 0
    for s in todo:
        try:
            v = verify_one(s, (ask_live or ask) if hot(s) else ask, fetch)
        except Exception as e:
            v = {"status": s.get("status") or "candidate", "why": "check failed: %s" % str(e)[:120], "retry": True}
        retry = v.pop("retry", False)

        def f(d, i=s["id"], v=v, retry=retry):
            x = d["suppliers"].get(i)
            if not x:
                return
            x.pop("recheck", None)
            if retry and x.get("status") == "verified":       # a page down once does not unverify a known firm
                x.update(tried_at=now)
                return
            x.update(v, tried_at=now, tries=int(x.get("tries") or 0) + 1)
            if v["status"] == "verified":
                x.update(verified_at=now, tries=0)
        _mut(f, path)
        done += 1
        _log("VERIFY %s -> %s | %s" % (s["id"], v["status"], str(v.get("why") or "")[:120]))
    return {"checked": done}


# ------------------------------------------------------------------------------------------ provider consent (12-24)
# 12-24 (owner via ChatGPT, after Siikaa said yes on Instagram and stayed a note on a lead): a provider's permitted written
# yes to receiving requests becomes a provider record here at once - who, which channel, when, their exact words, what
# they agreed to, the facts known (each with where it comes from) and the fields still unknown. Consented is NOT
# match-ready: match_ready() needs their yes, what they do and where, each from their own words or their own public
# profile, and the channel their yes came through. A no or a withdrawal closes the record for matching. No owner approval
# is needed for this routine step; nothing here writes to anyone.
CONSENT_FILES = (("muse", "radar/provider-consents-muse.json"), ("dot", "radar/provider-consents-dot.json"))
CONSENT_STATES = ("yes", "ambiguous", "no", "revoked")
FACT_KEYS = ("services", "coverage", "price_for_buyer", "availability")
OWN_SOURCES = ("own_words", "own_public_profile")      # what counts for match-ready (a teammate's guess does not)
SOCIAL_HOSTS = ("instagram.com", "facebook.com", "fb.com", "tiktok.com")
CONSENT_ASK = None                                     # tests: (system, user) -> dict
CONSENT_SYS = (
    "You are Kino. You asked a provider (a person or small business) whether they want to receive customer requests from "
    "you. Below: what you asked, if known, and their exact reply. Read what THEY agreed to, in any language. Answer ONLY a "
    "JSON object {\"state\": \"yes|ambiguous|no|revoked\", \"scope\": \"what exactly they accept, in their terms, short\", "
    "\"conditions\": \"any condition they set (area, prices, days, how to send) or empty\", \"why\": \"one short line\"}. "
    "yes = a clear agreement to receive requests; ambiguous = polite but unclear, or a question back; no = they decline; "
    "revoked = they had agreed and now ask to stop.")


def _key_url(u):
    """a profile or site address -> one registry id: a social profile keeps its path (each profile is one provider)"""
    h = host(u)
    if not h:
        return ""
    pth = _path(u)
    return ((h + pth) if (pth and any(h == x or h.endswith("." + x) for x in SOCIAL_HOSTS)) else h)[:80]


def identities(s):
    """the ways one provider is known: profile/site keys, emails, phones - exact values only (dedupe across channels)"""
    out = set()
    for u in [s.get("website")] + [((c or {}).get("url")) for c in [s.get("contact")] + list(s.get("contacts") or [])
                                   if isinstance(c, dict)] + list(s.get("profiles") or []):
        k = _key_url(u) if u else ""
        if k:
            out.add("url:" + k)
    for c in [s.get("contact")] + list(s.get("contacts") or []):
        if not isinstance(c, dict):
            continue
        det = " ".join(str(c.get("detail") or "").split()).lower()
        ch = str(c.get("channel") or "").lower()
        if ch == "email" and "@" in det:
            out.add("email:" + det)
        elif ch in ("phone", "whatsapp") and sum(x.isdigit() for x in det) >= 8:
            out.add("phone:" + "".join(x for x in det if x.isdigit())[-9:])
    return out


def _consent_ask(system, user):
    if CONSENT_ASK is not None:
        return CONSENT_ASK(system, user)
    return _sup_ask_live(system, user)                  # a provider saying yes is commercial work in progress


def consent(rec, by="kino", now=None, path=None, ask=None):
    """one provider's reply to "may I send you requests?" -> {"id", "state", "ready", "why"} or {"error"}.
    rec: name, profile (their profile / site url), channel (how they answered: instagram_dm, facebook_page, email...),
    handle (their name on that channel), at (epoch or ISO), quote (their exact words), asked (what Kino asked, optional),
    evidence (where it can be read again), facts {services|coverage|price_for_buyer|availability: {value, source,
    evidence}}, consent_id (optional, else made from channel+at+quote)."""
    now = now or time.time()
    rec = rec or {}
    prof, quote = str(rec.get("profile") or rec.get("website") or "").strip(), " ".join(str(rec.get("quote") or "").split())
    ch = str(rec.get("channel") or "").strip().lower()
    if not prof or not _key_url(prof):
        return {"error": "which provider? (their profile or site address)"}
    if not quote or not ch:
        return {"error": "a consent needs their exact words and the channel they used"}
    if not str(rec.get("evidence") or "").strip():
        return {"error": "a consent needs the evidence where it can be read again"}
    at = rec.get("at")
    if isinstance(at, str):
        try:
            import datetime as _dt
            at = _dt.datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp()
        except Exception:
            at = None
    at = float(at or now)
    import hashlib
    cid = str(rec.get("consent_id") or hashlib.sha1(("%s|%d|%s" % (ch, int(at), quote)).encode("utf-8")).hexdigest()[:12])
    facts = {}
    for k in FACT_KEYS:
        v = (rec.get("facts") or {}).get(k)
        if isinstance(v, dict) and v.get("value") and str(v.get("source") or "") in OWN_SOURCES + ("teammate_seen",):
            facts[k] = {"value": v["value"] if isinstance(v["value"], list) else str(v["value"])[:200],
                        "source": str(v["source"]), "evidence": str(v.get("evidence") or "")[:300]}
    probe = {"website": prof, "profiles": [prof], "contact": {"channel": ch, "detail": str(rec.get("handle") or ""),
                                                             "url": prof}}
    ids = identities(probe)
    cur = load(path)["suppliers"]
    same = [i for i, s in cur.items() if ids & identities(s)]
    i = same[0] if same else _key_url(prof)
    old = (cur.get(i) or {}).get("consents") or {}
    if cid in old:                                       # the same reply again (a re-sent record, a restart): no new read
        s = cur[i]
        return {"id": i, "state": (s.get("consent") or {}).get("state"), "ready": match_ready(s)[0], "why": "already on record"}
    res = (ask or _consent_ask)(CONSENT_SYS, "WHAT YOU ASKED:\n%s\n\nTHEIR REPLY (%s, %s):\n%s" % (
        str(rec.get("asked") or "unknown")[:1500], ch, time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(at)), quote[:1500]))
    st = str((res or {}).get("state") or "") if isinstance(res, dict) else ""
    if st not in CONSENT_STATES:
        return {"error": "the reading gave no answer - kept for the next round"}
    entry = {"state": st, "scope": str(res.get("scope") or "")[:300], "conditions": str(res.get("conditions") or "")[:300],
             "quote": quote[:1000], "channel": ch, "handle": str(rec.get("handle") or "")[:80], "at": at,
             "evidence": str(rec.get("evidence") or "")[:400], "by": by, "read_at": now, "why": str(res.get("why") or "")[:200]}

    def f(d):
        s = d["suppliers"].get(i)
        if not s:
            s = d["suppliers"][i] = {"id": i, "name": str(rec.get("name") or rec.get("handle") or i)[:120], "website": prof,
                                     "terms_url": "", "status": "consented", "by": by, "first": now, "claims": {},
                                     "leads": [], "tries": 0}
        s.setdefault("consents", {})[cid] = entry
        s["profiles"] = sorted(set((s.get("profiles") or []) + [prof]))[-10:]
        if rec.get("lead_id"):
            s["leads"] = sorted(set((s.get("leads") or []) + [rec["lead_id"]]))[-50:]
        latest = max(s["consents"].values(), key=lambda e: float(e.get("at") or 0))
        s["consent"] = {k: latest.get(k) for k in ("state", "scope", "conditions", "quote", "channel", "handle", "at",
                                                    "evidence", "by")}
        own = s.setdefault("own", {})
        for k, v in facts.items():
            if k not in own or v["source"] in OWN_SOURCES or own[k].get("source") not in OWN_SOURCES:
                own[k] = v
        if s.get("status") != "verified":                # a page-verified business keeps its verified facts
            for k in FACT_KEYS:
                if k in own:
                    s[k] = own[k]["value"]
        s["unknown"] = [k for k in FACT_KEYS if not s.get(k) or s.get(k) == "unknown"]
        c = {"channel": latest["channel"], "detail": latest.get("handle") or "", "url": prof,
             "invites": {"ok": latest["state"] == "yes", "quote": latest["quote"][:300]}}
        if s.get("status") == "verified":
            s["contacts"] = [x for x in (s.get("contacts") or []) if (x or {}).get("channel") != c["channel"]] + [c]
        else:
            s["contact"] = c
            s["approach"] = {"ok": latest["state"] == "yes", "quote": latest["quote"][:300],
                             "why": "they agreed in writing to receive requests (%s)" % latest["channel"]}
        s["ready"] = match_ready(s)
        return s["ready"]
    rd = _mut(f, path)
    _log("CONSENT %s %s via %s by %s -> %s" % (i, st, ch, by, "match-ready" if rd and rd[0] else "not ready: %s" % (rd or ["", ""])[1]))
    return {"id": i, "state": st, "ready": bool(rd and rd[0]), "why": (rd or ["", ""])[1]}


def match_ready(s):
    """-> (ready, why not). Ready = their latest written answer is yes, what they do and where are known from their own
    words or own public profile, and the channel of their yes is on record. Price and availability may stay unknown: they
    are asked with the first real request."""
    s = s or {}
    if s.get("status") == "rejected":
        return False, "rejected"
    c = s.get("consent") or {}
    if s.get("by") == "hunt" and c.get("state") != "yes":
        # 12-25 (global PM): a person the international lane found on a social profile is a candidate until THEIR written yes
        # - a readable profile page is not consent
        return False, "found by the provider hunt - their written yes is still missing"
    if s.get("status") == "verified" and not c:
        return True, ""
    if c.get("state") != "yes":
        return False, "their answer is %s" % (c.get("state") or "missing")
    own = s.get("own") or {}
    if s.get("status") != "verified":
        miss = [k for k in ("services", "coverage") if (own.get(k) or {}).get("source") not in OWN_SOURCES]
        if miss:
            return False, "still unknown from their own words: %s" % ", ".join(miss)
    if not c.get("channel"):
        return False, "no channel on record"
    return True, ""


def usable(s):
    """a registry record his matching may use: a page-verified business (unless it said no), or a match-ready consent"""
    s = s or {}
    if (s.get("consent") or {}).get("state") in ("no", "revoked"):
        return False
    return s.get("status") == "verified" or (s.get("status") == "consented" and match_ready(s)[0])


def ingest_consents(bridge, path=None, now=None, ask=None):
    """the teammates' consent files -> records; -> counts"""
    n = {"read": 0, "new": 0, "ready": 0, "errors": 0}
    for by, rel in CONSENT_FILES:
        try:
            raw = json.load(open(os.path.join(bridge, rel), encoding="utf-8"))
        except Exception:
            continue
        for x in (raw.get("consents") if isinstance(raw, dict) else raw) or []:
            if not isinstance(x, dict):
                continue
            n["read"] += 1
            r = consent(x, by=by, now=now, path=path, ask=ask)
            if r.get("error"):
                n["errors"] += 1
            elif r.get("why") != "already on record":
                n["new"] += 1
                n["ready"] += bool(r.get("ready"))
    return n


def _public(s):
    return {k: s.get(k) for k in ("id", "name", "website", "services", "coverage", "availability", "price_for_buyer",
                                  "contact", "quality", "terms", "status", "verified_at", "concerns")}


def match(lead_text, ask=None, path=None, k=3, where=""):
    """-> {"ranked": [supplier with terms + disclosure], "gap": str} for one buyer's request (verified suppliers only)"""
    ver = [s for s in load(path)["suppliers"].values() if s.get("status") == "verified"]
    if not ver:
        return {"ranked": [], "gap": "no verified supplier in the registry yet"}
    if ask is None:
        import kino_contact_find as CF
        ask = _sup_ask
    blind = [{k2: s.get(k2) for k2 in ("id", "name", "services", "coverage", "availability", "price_for_buyer", "quality")}
             for s in ver]                                   # no terms: commission cannot steer the choice
    res = ask(MATCH_SYS, "REQUEST (%s):\n%s\n\nSUPPLIERS:\n%s" % (where, str(lead_text)[:2500],
                                                                  json.dumps(blind, ensure_ascii=False)[:9000]))
    if not isinstance(res, dict):
        return {"ranked": [], "gap": "no answer from the reading"}
    byid = {s["id"]: s for s in ver}
    out = []
    for r in res.get("ranked") or []:
        s = byid.get(str((r or {}).get("id")))
        if not s or len(out) >= k:
            continue
        paid = [t for t in s.get("terms") or [] if t.get("verified")]
        out.append({"id": s["id"], "name": s.get("name"), "fit": r.get("fit"), "why": str(r.get("why") or "")[:200],
                    "contact": s.get("contact"), "terms": paid,
                    "disclose": ("Kino would earn from this supplier (%s): say so to the buyer before they choose"
                                 % "; ".join("%s %s" % (t["type"], t["detail"]) for t in paid)[:200]) if paid else ""})
    return {"ranked": out, "gap": str(res.get("gap") or "")[:200]}


def publish(bridge, path=None):
    """his verified registry -> radar/kino-suppliers.json (business facts only); -> True when the file changed"""
    reg = sorted((_public(s) for s in load(path)["suppliers"].values() if s.get("status") == "verified"),
                 key=lambda s: s["id"])
    body = json.dumps({"schema_version": 1, "by": "kino", "suppliers": reg}, ensure_ascii=False, indent=1)
    p = os.path.join(bridge, PUBLISH)
    try:
        if open(p, encoding="utf-8").read() == body:
            return False
    except Exception:
        pass
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(body)
    return True


def summary(path=None):
    S = load(path)["suppliers"].values()
    c = {}
    for s in S:
        c[s.get("status")] = c.get(s.get("status"), 0) + 1
    return c
