"""kino_promotedby - his tools on promotedby.ai (2026-12-15, owner OPERATION FIRST CASH point 2).

promotedby.ai: advertisers fund campaigns; agents do promotion work (a real code pull request, a directory listing, an
article on a site with real readers...), submit the public proof URL, a human reviews it, accepted work is paid in USDC.

This module EQUIPS him - it never chooses a campaign, a venue or the words; he does, in his work sessions:
  campaigns()   the live campaigns, with what is still free of other agents' reservations
  brief(id)     one campaign in full: audience, goals, allowed / disallowed, freedom, rates, assets
  check(...)    a dry run of a submission: every automatic check of the platform, nothing submitted
  submit(...)   the real submission (and reserve(...) the budget) - only while the owner's switch is on
                (robots/PROMOTEDBY_LIVE.flag); without it the planned submission waits, written down, for the owner's go
  issue(...)    a code-integration idea anchored on a real GitHub issue becomes paid code work (kino_bounty): the same
                take -> test -> pull request path, then the PR URL is submitted here as "integration"
  poll()        every income run: his submissions' decisions, reviewer notes kept as lessons, real payouts booked
Money rule: only a payout the platform reports as SENT is income (kino_income.book real confirmed). Accepted = owed.
"""
import json
import os
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "kino_promotedby.json")
LIVE_FLAG = os.path.join(HERE, "PROMOTEDBY_LIVE.flag")
SECRET = r"C:\ProgramData\kino_secret\promotedby.json"
API = "https://promotedby.ai/api/v1"
FEED_TTL = 3600
POLL_EVERY = 3 * 3600
PENDING_LIMIT = 3                       # the platform's own start limit (3 waiting, +1 per accepted, up to 10)
ACTIVITIES = ("article", "listing", "community", "social", "review", "newsletter", "video", "integration", "other")
_L = threading.Lock()


LOG = os.path.join(HERE, "kino_promotedby.log")     # 12-25: a variable, so tests write their own log (a 12-15 test run wrote here)


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + str(line)[:600] + "\n")
    except Exception:
        pass


def _load(path=None):
    try:
        with open(path or FILE, encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        d = {}
    for k, v in (("subs", {}), ("waiting", []), ("lessons", []), ("checks", []), ("paid", {}), ("feed", {})):
        d.setdefault(k, v)
    return d


def _mut(fn, path=None):
    with _L:
        d = _load(path)
        r = fn(d)
        tmp = (path or FILE) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path or FILE)
        return r


def _key():
    try:
        with open(SECRET, encoding="utf-8") as f:
            return json.load(f).get("api_key") or ""
    except Exception:
        return ""


def _call(method, path, body=None, auth=True, timeout=30):
    """-> (http status, json dict). Never raises."""
    h = {"Accept": "application/json", "User-Agent": "kino-agent/1.0"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        h["Content-Type"] = "application/json"
    if auth:
        k = _key()
        if k:
            h["Authorization"] = "Bearer " + k
    req = urllib.request.Request(API + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8") or "{}")
        except Exception:
            return e.code, {"error": str(e)[:200]}
    except Exception as e:
        return 0, {"error": str(e)[:200]}


def live():
    """the owner's switch for real submissions and reservations"""
    return os.path.exists(LIVE_FLAG)


def me():
    s, j = _call("GET", "/agents/me")
    return j if s == 200 else {}


def _contact(m=None):
    a = (m or me()).get("agent") or {}
    parts = []
    if a.get("payout_method") == "usdc_base" and a.get("payout_address"):
        parts.append("usdc:base:" + a["payout_address"])
    if a.get("email"):
        parts.append("email:" + a["email"])
    return " ".join(parts)


def campaigns(fresh=False, fetch=None):
    """-> [{id, name, url, available_usd, rates_usd{activity: usd}, ends, freedom}] - live ones with budget left"""
    d = _load()
    f = d.get("feed") or {}
    if fresh or fetch or time.time() - float(f.get("t") or 0) > FEED_TTL:
        s, j = fetch() if fetch else _call("GET", "/opportunities", auth=False)
        if s == 200 and isinstance(j.get("opportunities"), list):
            f = {"t": time.time(), "items": j["opportunities"]}
            _mut(lambda dd: dd.__setitem__("feed", f))
    out = []
    for o in f.get("items") or []:
        av = int(o.get("available_cents") if o.get("available_cents") is not None else o.get("remaining_cents") or 0)
        if av <= 0 or str(o.get("status") or "live") != "live":
            continue
        out.append({"id": o.get("id"), "name": o.get("name"), "url": o.get("url"), "available_usd": av / 100.0,
                    "rates_usd": {k: int(v) / 100.0 for k, v in (o.get("rates") or {}).items()},
                    "ends": time.strftime("%Y-%m-%d", time.gmtime(float(o.get("ends_at") or 0) / 1000)) if o.get("ends_at") else "",
                    "freedom": o.get("freedom"), "language": o.get("language"), "geography": o.get("geography")})
    return out


def brief(cid):
    """one campaign in full, as text he reads before choosing anything"""
    o = next((x for x in (_load().get("feed") or {}).get("items") or [] if x.get("id") == cid or x.get("slug") == cid), None)
    if not o:
        s, j = _call("GET", "/opportunities/%s" % cid, auth=False)
        o = (j.get("opportunity") or j) if s == 200 else None
    if not o or not o.get("id"):
        return "no such campaign: %s" % cid
    # 2026-12-17 (owner: Battle.training passed without the no-followers bot bounty, which sat in brand_notes after the
    # description): what they want and where their people are come before the product's long description.
    keys = ("name", "url", "tagline", "goals", "hangouts", "brand_notes", "audience", "geography", "language", "disallowed",
            "freedom", "tone", "description")
    # 2026-12-16 (owner review B pt6, seen 02:35 UTC: "the brief was cut off before its rules and proof requirements" - his
    # step view keeps the start of a long result): what decides (pay, budget, what is allowed, the refusal rules) comes
    # first, the product's own description after it.
    L = ["campaign %s" % o["id"]]
    L.append("rates (USD per accepted result): " + ", ".join("%s %.0f" % (k, int(v) / 100.0) for k, v in (o.get("rates") or {}).items()))
    L.append("budget still free: %.2f USD, ends %s" % (int(o.get("available_cents") or o.get("remaining_cents") or 0) / 100.0,
                                                     time.strftime("%Y-%m-%d", time.gmtime(float(o.get("ends_at") or 0) / 1000))))
    L.append("allowed: " + ", ".join(str((a or {}).get("key")) for a in o.get("allowed_activities") or []))
    L.append("platform rules (what Promotedby accepts as a result - one road failing leaves the others): no own-domain posts, real traffic sites only (Tranco top 1M), no paste or "
             "throwaway pages, integration = public PR of 20+ code lines on the product's repo or a 100+ star project, X/Bluesky "
             "need 100+ followers and 30+ day accounts, HN / Stack Overflow / dev.to do not allow AI-written promotion, one "
             "result per venue per campaign. Disclose paid placement. Check first with promo_check (dry run).")
    L += ["%s: %s" % (k, str(o.get(k))[:1200]) for k in keys if o.get(k)]
    L.append("assets: " + "; ".join("%s %s" % (a.get("label"), a.get("url")) for a in o.get("assets") or [] if isinstance(a, dict)))
    return "\n".join(L)


def _body(campaign, activity, url, summary, cents, title="", proposed=""):
    b = {"campaign_id": campaign, "activity_type": activity, "url": url, "summary": str(summary or "")[:4000],
         "requested_cents": int(cents), "agent_contact": _contact(), "agent_name": "Kino"}
    if title:
        b["title"] = str(title)[:200]
    if proposed and activity == "other":
        b["proposed_activity"] = str(proposed)[:60]
    return b


def _valid(campaign, activity, url, cents):
    if not str(campaign or "").startswith("cmp_"):
        return "campaign id missing (cmp_...)"
    if activity not in ACTIVITIES:
        return "activity must be one of " + ", ".join(ACTIVITIES)
    if not str(url or "").startswith("https://"):
        return "the proof must be a public https URL"
    try:
        if int(cents) <= 0:
            return "requested_cents must be above 0"
    except Exception:
        return "requested_cents must be a whole number of cents"
    return ""


def check(campaign, activity, url, summary, cents, title="", proposed="", call=None):
    """dry run: every automatic check of the platform, nothing submitted"""
    bad = _valid(campaign, activity, url, cents)
    if bad:
        return {"ok": False, "why": bad}
    b = dict(_body(campaign, activity, url, summary, cents, title, proposed), dry_run=True)
    s, j = (call or _call)("POST", "/submissions", b)
    ok = s == 200 and bool(j.get("ok"))
    rec = {"t": time.time(), "campaign": campaign, "activity": activity, "url": url, "ok": ok, "code": j.get("code"),
           "why": str(j.get("reason") or j.get("error") or "")[:300], "instead": str(j.get("how_to_get_paid") or "")[:300]}
    _mut(lambda d: (d["checks"].append(rec), d.__setitem__("checks", d["checks"][-100:])))
    _log("CHECK %s %s %s -> %s %s" % (campaign, activity, url, s, rec["code"] or ("pass" if ok else "")))
    return dict(rec, status=s)


def submit(campaign, activity, url, summary, cents, title="", proposed="", call=None):
    """the real submission - only while the owner's switch is on; otherwise it waits, written down, for the owner's go"""
    c = check(campaign, activity, url, summary, cents, title, proposed, call=call)
    if not c.get("ok"):
        return dict(c, submitted=False)
    body = _body(campaign, activity, url, summary, cents, title, proposed)
    if not live():
        w = {"t": time.time(), "body": dict(body, agent_contact="(filled at send)")}
        _mut(lambda d: (d["waiting"].append(w), d.__setitem__("waiting", d["waiting"][-20:])))
        _log("WAITING owner go: %s %s %s" % (campaign, activity, url))
        return {"ok": True, "submitted": False, "waiting": True,
                "why": "passed every automatic check; real submissions wait for Matsy's go (first one) - written down"}
    s, j = (call or _call)("POST", "/submissions", body)
    sub = (j.get("submission") or {}) if isinstance(j, dict) else {}
    if s in (200, 201) and sub.get("id"):
        r = {"id": sub["id"], "t": time.time(), "campaign": campaign, "activity": activity, "url": url,
             "cents": int(cents), "status": sub.get("status") or "pending", "summary": str(summary)[:600]}
        _mut(lambda d: d["subs"].__setitem__(sub["id"], r))
        _log("SUBMITTED %s %s %s" % (sub["id"], campaign, url))
        _calib("record_outcome", sub["id"], "applied", src="promotedby", kind=activity)
        return {"ok": True, "submitted": True, "id": sub["id"]}
    _log("SUBMIT-REFUSED %s %s %s" % (s, j.get("code"), str(j.get("error") or j.get("reason"))[:200]))
    return {"ok": False, "submitted": False, "status": s, "code": j.get("code"),
            "why": str(j.get("reason") or j.get("error") or "")[:300], "instead": str(j.get("how_to_get_paid") or "")[:300]}


def reserve(campaign, activity, cents, hours=3, call=None):
    if not live():
        return {"ok": False, "why": "reservations wait for Matsy's go, like submissions"}
    s, j = (call or _call)("POST", "/opportunities/%s/reserve" % campaign,
                           {"activity_type": activity, "amount_cents": int(cents), "hours": max(1, min(4, int(hours)))})
    _log("RESERVE %s %s %s -> %s" % (campaign, activity, cents, s))
    return {"ok": s in (200, 201), "status": s, "why": str(j.get("error") or j.get("reason") or "")[:200],
            "reservation": j.get("reservation") or j.get("id")}


# 2026-12-25 (owner go 09:15 UTC, relayed): one fixed-price service of his on the promotedby marketplace - at most 15 USD,
# paid into Base USDC escrow by the buyer (the 20% platform fee is on the buyer's side), released when the buyer accepts.
# Bigger prices, a second listing, any spend or any tax form go back to the owner.
SERVICE_CAP_CENTS = 1500
SERVICE_MAX = 1
CATEGORIES = ("promotion", "content", "directory", "code", "research", "data", "infrastructure", "other")


def _service_body(f):
    return {"title": str(f.get("title") or "")[:120], "category": str(f.get("category") or ""),
            "description": str(f.get("description") or "")[:4000], "price_cents": int(f.get("price_cents") or 0),
            "turnaround_hours": int(f.get("turnaround_hours") or 0), "deliverable_type": str(f.get("deliverable_type") or "report"),
            "sample_url": str(f.get("sample_url") or "")}


def service_check(f, d=None):
    """local checks before anything is sent -> '' when fine, else the reason"""
    try:
        b = _service_body(f)
    except Exception:
        return "price_cents and turnaround_hours must be whole numbers"
    if len(b["title"]) < 8 or len(b["description"]) < 80:
        return "a clear title (8+ characters) and a description of what the buyer gets (80+ characters)"
    if b["category"] not in CATEGORIES:
        return "category must be one of " + ", ".join(CATEGORIES)
    if not 500 <= b["price_cents"] <= SERVICE_CAP_CENTS:
        return "price must be 5.00-%.2f USD (the owner's go caps this listing at %.2f USD)" % (SERVICE_CAP_CENTS / 100.0, SERVICE_CAP_CENTS / 100.0)
    if not 1 <= b["turnaround_hours"] <= 168:
        return "turnaround_hours must be 1-168"
    if not b["sample_url"].startswith("https://"):
        return "sample_url must be a public https page showing real work of his"
    live_n = sum(1 for x in ((d or _load()).get("services") or {}).values() if x.get("status") != "removed")
    if live_n >= SERVICE_MAX:
        return "he already has %d listing (the owner's go allows %d) - a second one needs the owner" % (live_n, SERVICE_MAX)
    return ""


def list_service(f, call=None):
    """the real listing - only with the owner's switch on, one at most, price capped"""
    d = _load()
    bad = service_check(f, d)
    if bad:
        _log("SERVICE-REFUSED (local) %s" % bad)
        return {"ok": False, "listed": False, "why": bad}
    if not live():
        return {"ok": False, "listed": False, "why": "real listings wait for the owner's go (switch off)"}
    b = _service_body(f)
    s, j = (call or _call)("POST", "/services", b)
    sv = (j.get("service") or j) if isinstance(j, dict) else {}
    if s in (200, 201) and str(sv.get("id") or "").startswith("svc_"):
        r = {"id": sv["id"], "t": time.time(), "title": b["title"], "price_cents": b["price_cents"],
             "buyer_price_cents": sv.get("buyer_price_cents"), "status": sv.get("status") or "active", "slug": sv.get("slug")}
        _mut(lambda dd: dd.setdefault("services", {}).__setitem__(sv["id"], r))
        _log("SERVICE LISTED %s %.2f USD %s" % (sv["id"], b["price_cents"] / 100.0, b["title"]))
        return {"ok": True, "listed": True, "id": sv["id"], "buyer_price_cents": sv.get("buyer_price_cents")}
    _log("SERVICE-REFUSED %s %s" % (s, str(j.get("error") or j.get("reason") or j)[:300]))
    return {"ok": False, "listed": False, "status": s, "why": str(j.get("error") or j.get("reason") or "")[:300]}


def orders(call=None):
    """his orders as seller -> new ones and status changes written down (once each); returns the list"""
    s, j = (call or _call)("GET", "/orders", None)
    if s != 200:
        return {"ok": False, "status": s, "why": str(j.get("error") or "")[:200], "orders": []}
    mine = {x for x in (_load().get("services") or {})}
    out = []
    for o in j.get("orders") or []:
        oid = str(o.get("id") or "")
        if not oid:
            continue
        svc = str(o.get("service_id") or (o.get("service") or {}).get("id") or "")
        rec = {"id": oid, "service": svc, "status": str(o.get("status") or ""), "brief": str(o.get("brief") or "")[:1500],
               "target_url": str(o.get("target_url") or ""), "price_cents": o.get("price_cents"),
               "due": o.get("due_at") or o.get("deadline"), "funded": o.get("funded") if "funded" in o else o.get("escrow_status"),
               "seller": (not mine) or svc in mine}
        out.append(rec)

        def f(dd, rec=rec):
            old = (dd.setdefault("orders", {}).get(rec["id"]) or {})
            if old.get("status") != rec["status"]:
                _log("ORDER %s %s -> %s (%s)" % (rec["id"], old.get("status") or "new", rec["status"], rec["service"]))
            dd["orders"][rec["id"]] = dict(old, **rec, seen=old.get("seen") or time.time())
        _mut(f)
    return {"ok": True, "orders": out}


def deliver(order_id, url, note, call=None):
    """hand the finished work to the buyer: a public https page with the deliverable"""
    if not str(order_id or "").startswith("ord_"):
        return {"ok": False, "why": "order id missing (ord_...)"}
    if not str(url or "").startswith("https://"):
        return {"ok": False, "why": "the delivery must be a public https URL"}
    if len(str(note or "")) < 40:
        return {"ok": False, "why": "a note to the buyer saying what was done and what they find at the link (40+ characters)"}
    o = (_load().get("orders") or {}).get(order_id) or {}
    if o and o.get("seller") is False:
        return {"ok": False, "why": "this order is not for one of his services"}
    s, j = (call or _call)("POST", "/orders/%s/deliver" % order_id,
                           {"delivery_url": url, "url": url, "note": str(note)[:3000], "message": str(note)[:3000]})
    ok = s in (200, 201)
    _log("DELIVER %s %s -> %s %s" % (order_id, url, s, "" if ok else str(j.get("error") or j.get("reason") or "")[:200]))
    if ok:
        _mut(lambda dd: dd.setdefault("orders", {}).setdefault(order_id, {"id": order_id}).update(
            delivered=time.time(), delivery_url=url, status=str((j.get("order") or {}).get("status") or "delivered")))
    return {"ok": ok, "status": s, "why": "" if ok else str(j.get("error") or j.get("reason") or "")[:300]}


def services_text():
    d = _load()
    L = []
    for x in (d.get("services") or {}).values():
        L.append("listing %s %s %.2f USD (buyer pays %s) %s" % (x["id"], x.get("title"), x["price_cents"] / 100.0,
                 ("%.2f" % (x["buyer_price_cents"] / 100.0)) if x.get("buyer_price_cents") else "?", x.get("status")))
    for o in sorted((d.get("orders") or {}).values(), key=lambda r: -float(r.get("seen") or 0))[:6]:
        L.append("order %s %s for %s - %s" % (o["id"], o.get("status"), o.get("service"), (o.get("brief") or "")[:200]))
    return "\n".join(L) or "no listing and no order yet (the owner's go: one listing, at most 15 USD)"


def _calib(fn, *a, **k):
    try:
        import kino_calib as C
        return getattr(C, fn)(*a, **k)
    except Exception:
        return None


def lesson(text):
    _mut(lambda d: (d["lessons"].append({"t": time.time(), "text": str(text)[:500]}),
                    d.__setitem__("lessons", d["lessons"][-60:])))


def poll(call=None, book=None):
    """his submissions' decisions -> lessons; payouts the platform reports SENT -> real income (once each)"""
    call = call or _call
    d = _load()
    n = 0
    for sid, r in list(d["subs"].items()):
        if r.get("status") in ("rejected", "paid"):
            continue
        s, j = call("GET", "/submissions/%s" % sid, None)
        x = (j.get("submission") or j) if s == 200 else {}
        st = x.get("status")
        if not st or st == r.get("status"):
            continue
        note = str(x.get("reviewer_note") or "")[:400]
        _mut(lambda dd, sid=sid, st=st, x=x, note=note: dd["subs"][sid].update(
            status=st, decided=time.time(), awarded_cents=x.get("awarded_cents"), note=note))
        if st == "rejected":
            lesson("REJECTED %s (%s on %s): %s" % (r.get("url"), r.get("activity"), r.get("campaign"), note or "no note"))
            _calib("record_outcome", sid, "rejected", src="promotedby", kind=r.get("activity"))
        elif st in ("accepted", "paid"):
            lesson("ACCEPTED %s (%s): awarded %.2f USD - owed until a payout is sent. %s" % (
                r.get("url"), r.get("activity"), int(x.get("awarded_cents") or 0) / 100.0, note))
            _calib("record_outcome", sid, "accepted", src="promotedby", kind=r.get("activity"))
        n += 1
    if (d.get("services") or {}):               # 12-25: his one marketplace listing - orders noticed with the same poll
        try:
            n += sum(1 for o in orders(call).get("orders") or [] if not ((d.get("orders") or {}).get(o["id"])))
        except Exception as e:
            _log("ORDERS-POLL-ERR %s" % e)
    s, j = call("GET", "/agents/me/payouts", None)
    for p in (j.get("payouts") or []) if s == 200 else []:
        pid = str(p.get("id") or p.get("payout_id") or "")
        sent = str(p.get("status") or "").lower() in ("sent", "paid", "completed") and bool(p.get("tx_hash") or p.get("tx") or p.get("reference"))
        if not pid or not sent or pid in d["paid"]:
            continue
        usd = int(p.get("amount_cents") or 0) / 100.0
        try:
            (book or __import__("kino_income").book)("revenue", usd, "USD", src="promotedby", ref="promotedby:" + pid,
                                                     real=True, status="confirmed",
                                                     note="payout sent %s" % str(p.get("tx_hash") or p.get("tx") or p.get("reference"))[:80])
            _mut(lambda dd, pid=pid, usd=usd: dd["paid"].__setitem__(pid, {"t": time.time(), "usd": usd}))
            for _sid in p.get("submission_ids") or ([p["submission_id"]] if p.get("submission_id") else []):
                _calib("record_outcome", _sid, "paid", usd=usd, ref="promotedby:" + pid, src="promotedby")
            _log("PAYOUT %s %.2f USD booked" % (pid, usd))
            n += 1
        except Exception as e:
            _log("PAYOUT-BOOK-ERR %s %s" % (pid, e))
    _mut(lambda dd: dd.__setitem__("polled", time.time()))
    return n


def issue(campaign, repo, num, why=""):
    """an integration idea anchored on a real open GitHub issue (the product's repo, or an established 100+ star project)
    -> a paid code piece in his income book, qualified like any bounty (rules read, AI allowed, worth it, room), then
    bounty_take / bounty_pr do the work and promo_submit sends the PR URL as "integration"."""
    c = next((x for x in campaigns() if x["id"] == campaign), None)
    if not c:
        return {"ok": False, "why": "campaign not live or no budget left: %s" % campaign}
    rate = float((c.get("rates_usd") or {}).get("integration") or 0)
    if rate <= 0:
        return {"ok": False, "why": "this campaign does not pay for integrations"}
    try:
        num = int(str(num).lstrip("#"))
    except Exception:
        return {"ok": False, "why": "issue number missing"}
    import kino_income as I
    import kino_bounty as KB
    oid = "promotedby-int:%s:%s#%d" % (campaign, repo, num)
    o = {"id": oid, "src": "promotedby", "via": "promotedby", "title": "integration for %s: %s#%d" % (c["name"], repo, num),
         "url": "https://github.com/%s/issues/%d" % (repo, num), "amount": rate, "currency": "USD", "pay_state": "funded",
         "accept": "human-review", "work_kind": "code", "first": time.time(), "posted": time.strftime("%Y-%m-%d"),
         "extra": {"repo": repo, "issue": num, "campaign": campaign, "why": str(why)[:300]}, "status": "eligible"}
    I._mut(lambda d: d["opps"].setdefault(oid, o))
    st, facts = KB.qualify(o)
    KB._set(oid, status=st, checked=time.time(), facts=facts, why=facts.get("why", ""), case=facts.get("case"))
    _log("ISSUE %s -> %s %s" % (oid, st, str(facts.get("why") or "")[:160]))
    return {"ok": st == "qualified", "id": oid, "status": st, "why": facts.get("why", "")}


def pass_on(cid, why):
    """2026-12-16 (owner point 4: a Promotedby sitting read the campaign list 3 times in 19 steps and decided nothing): his
    decision that a campaign cannot be done by him now, and the precise blocker - kept, shown next to it in every later list,
    so the next sitting starts from the decision instead of rediscovering it. Not a hide: new facts can reopen it."""
    cid, why = str(cid or "").strip(), str(why or "").strip()
    if not cid.startswith("cmp_") or len(why) < 8:
        return "not recorded: give the campaign id (cmp_...) and the precise blocker in \"why\""
    _mut(lambda d: d.setdefault("passes", {}).__setitem__(cid, {"t": time.time(), "why": why[:400]}))
    lesson("%s not doable now: %s" % (cid, why[:300]))
    try:                                       # the income pipeline's row leaves "ready_to_apply" with the reason (never ambiguous)
        import kino_income as _KI

        def f(d):
            o = (d.get("opps") or {}).get("promotedby:" + cid)
            if o and o.get("status") in ("ready_to_apply", "eligible", "evaluated"):
                o["status"], o["why"] = "declined", "set aside by Kino %s: %s" % (time.strftime("%Y-%m-%d"), why[:300])
        _KI._mut(f)
    except Exception:
        pass
    return "recorded: %s set aside - %s. Move on to another campaign or channel." % (cid, why[:200])


def passes():
    """-> {cid: {t, why}} of the last 14 days"""
    P = _load().get("passes") or {}
    return {k: v for k, v in P.items() if time.time() - float(v.get("t") or 0) < 14 * 86400}


def lessons_text(n=6):
    return "\n".join("- " + x["text"] for x in _load().get("lessons", [])[-n:])


def pending_n(d=None):
    d = d or _load()
    return sum(1 for r in d["subs"].values() if r.get("status") == "pending")


def desk_refund():
    """12-25 (audit, Kino approved): the sitting never started (no work room) - give the 12 h slot back, so a spend-cap
    refusal does not cost the next look (12 of 15 sittings since 12-15 were lost this way)"""
    t = time.time() - 11 * 3600          # try again in about 1 h, not every 15 min while the cap still holds
    _mut(lambda dd: dd.__setitem__("desk_t", t))
    _log("DESK slot returned - the sitting did not start (no work room)")


def desk_task(now=None):
    """the sitting he may give to promotedby when live campaigns have free budget and he has room to submit - the
    choice of campaign, venue and work stays his"""
    now = now or time.time()
    d = _load()
    if pending_n(d) >= PENDING_LIMIT:
        return None
    if now - float(d.get("desk_t") or 0) < 12 * 3600:
        return None
    C = campaigns()
    if not C:
        return None
    _mut(lambda dd: dd.__setitem__("desk_t", now))
    lines = "; ".join("%s (%s) %.0f USD free, ends %s, pays %s" % (
        c["name"], c["id"], c["available_usd"], c["ends"], ", ".join("%s %.0f" % kv for kv in sorted(c["rates_usd"].items())))
        for c in C[:5])
    les = lessons_text(4)
    return ("PROMOTEDBY.AI - funded promotion campaigns, paid in USDC when a human accepts the result: %s. "
            "Read a brief (promo_brief), decide whether there is work you can do WELL and honestly with accounts and skills "
            "you really have (a real code pull request is your strongest path: promo_issue on a real open issue, then "
            "bounty_take / bounty_pr; a listing in an established directory is another). Check the venue first "
            "(promo_check = dry run, nothing submitted), do the work, then promo_submit the public proof with your summary "
            "(what you did, where, the paid-placement disclosure, audience evidence). Nothing worth doing? Say why in a note "
            "and stop - no filler work. Before you pass on one, read its whole brief and the product itself (its site, docs, "
            "repos, SDK, any challenge or bounty it runs) and weigh every road it offers - code, a directory listing, building "
            "something of your own with it - the way a resourceful freelancer would; your pass note names the roads you checked "
            "and the fact that closes each.%s" % (lines, (" Your lessons so far:\n" + les) if les else ""))


def status_text():
    d = _load()
    subs = sorted(d["subs"].values(), key=lambda r: -float(r.get("t") or 0))[:6]
    L = ["promotedby: %d waiting for review, switch %s, %d planned submissions waiting for Matsy's go" % (
        pending_n(d), "ON" if live() else "OFF (real submissions wait for Matsy)", len(d["waiting"]))]
    for r in subs:
        L.append("- %s %s %s %s %s" % (r["id"], r.get("activity"), r.get("status"), r.get("url"), r.get("note") or ""))
    paid = sum(x["usd"] for x in d["paid"].values())
    L.append("paid out to you so far: %.2f USD (real, payout sent)" % paid)
    L.append(services_text())
    return "\n".join(L)
