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
import sys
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
# Bigger prices, a second listing, a second order, any spend or any tax form go back to the owner.
# 12-25 (Dot's review of 41fac322, Kino agreed): fail closed everywhere - own switch, fixed scope, durable attempt (no
# blind second POST after a timeout), one funded order, payouts checked against the wallet before they count.
SERVICE_FLAG = os.path.join(HERE, "PROMOTEDBY_SERVICE_LIVE.flag")   # separate from the campaign flag
SERVICE_CAP_CENTS = 1500
SERVICE_MAX = 1
ORDER_MAX = 1
SCOPE = {"category": "research", "deliverable_type": "report", "max_pages": 3, "max_hours": 48, "corrections": 1}
SCOPE_TEXT = ("Scope: a QA report on up to %d public pages of one website, delivered within %d hours, with one round of "
              "corrections." % (SCOPE["max_pages"], SCOPE["max_hours"]))
DELIVERABLE_STATUSES = ("funded", "paid", "in_progress", "accepted_by_seller", "revision_requested")
_SL = threading.Lock()                  # one listing attempt at a time, across threads
_DL = threading.Lock()                  # one delivery at a time
USDC_BASE = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"   # Circle's USDC on Base
BASE_RPC = "https://mainnet.base.org"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def service_live():
    return os.path.exists(SERVICE_FLAG)


def _service_body(f):
    desc = str(f.get("description") or "").strip()[:3600]
    return {"title": str(f.get("title") or "")[:120], "category": SCOPE["category"], "description": desc + "\n\n" + SCOPE_TEXT,
            "price_cents": int(f.get("price_cents") or 0), "turnaround_hours": int(f.get("turnaround_hours") or 0),
            "deliverable_type": SCOPE["deliverable_type"], "sample_url": str(f.get("sample_url") or "")}


def service_check(f, d=None):
    """local checks before anything is sent -> '' when fine, else the reason"""
    try:
        b = _service_body(f)
    except Exception:
        return "price_cents and turnaround_hours must be whole numbers"
    if len(b["title"]) < 8 or len(str(f.get("description") or "").strip()) < 80:
        return "a clear title (8+ characters) and a description of what the buyer gets (80+ characters)"
    if f.get("category") not in (None, "", SCOPE["category"]):
        return "the approved scope is a website QA report (category research)"
    if not 500 <= b["price_cents"] <= SERVICE_CAP_CENTS:
        return "price must be 5.00-%.2f USD (the owner's go caps this listing at %.2f USD)" % (SERVICE_CAP_CENTS / 100.0, SERVICE_CAP_CENTS / 100.0)
    if not 1 <= b["turnaround_hours"] <= SCOPE["max_hours"]:
        return "turnaround_hours must be 1-%d (approved scope)" % SCOPE["max_hours"]
    if not b["sample_url"].startswith("https://"):
        return "sample_url must be a public https page showing real work of his"
    d = d or _load()
    live_n = sum(1 for x in (d.get("services") or {}).values() if x.get("status") != "removed")
    if live_n >= SERVICE_MAX:
        return "he already has %d listing (the owner's go allows %d) - a second one needs the owner" % (live_n, SERVICE_MAX)
    return ""


def _my_id(call):
    s, j = call("GET", "/agents/me", None)
    return str(((j or {}).get("agent") or {}).get("agent_id") or "") if s == 200 else ""


_MATCH_KEYS = ("title", "price_cents", "category", "turnaround_hours", "deliverable_type", "sample_url")


def _same_body(x, body):
    """12-25 (Dot): a recovered listing must be the attempt itself - every field sent, not the title alone"""
    for k in _MATCH_KEYS:
        if k not in x:
            return False
        a, b = x.get(k), body.get(k)
        if k in ("price_cents", "turnaround_hours"):
            try:
                if int(a) != int(b):
                    return False
            except Exception:
                return False
        elif str(a or "").strip() != str(b or "").strip():
            return False
    return True


def _find_mine(call, body):
    """his own listings that are exactly this attempt (after a timeout: did the POST land?) -> list, or None if unreadable"""
    me_id = _my_id(call)
    if not me_id:
        return None
    s, j = call("GET", "/services?agent_id=%s&limit=60" % me_id, None)
    if s != 200 or not isinstance(j.get("services"), list):
        return None
    return [x for x in j["services"] if ((x.get("seller") or {}).get("agent_id") or x.get("agent_id")) == me_id
            and _same_body(x, body)]


def clear_attempt(why):
    """the engineer's hand only (python kino_promotedby.py clear-attempt "<why>"): an unconfirmed listing attempt that the
    platform (support, dashboard) confirmed was NOT created - recorded, never automatic"""
    _mut(lambda dd: (dd.setdefault("cleared_attempts", []).append(dict(dd.get("service_attempt") or {}, cleared=time.time(),
                                                                        why=str(why)[:300])), dd.pop("service_attempt", None)))
    _log("SERVICE-ATTEMPT CLEARED by the engineer: %s" % str(why)[:200])


def list_service(f, call=None):
    """the real listing - only with the service switch on, one at most, price and scope fixed, never a blind repeat"""
    call = call or _call
    if not _SL.acquire(blocking=False):
        return {"ok": False, "listed": False, "why": "another listing attempt is running"}
    try:
        d = _load()
        bad = service_check(f, d)
        if bad:
            _log("SERVICE-REFUSED (local) %s" % bad)
            return {"ok": False, "listed": False, "why": bad}
        if not service_live():
            return {"ok": False, "listed": False, "why": "real listings wait for the owner's go (service switch off)"}
        b = _service_body(f)
        if (d.get("services") or {}):
            return {"ok": False, "listed": False, "why": "he already has his one listing"}
        att = d.get("service_attempt") or {}
        if att:                                  # an earlier POST whose answer was lost: look before anything is sent again
            found = _find_mine(call, att.get("body") or b)
            if found is None:
                return {"ok": False, "listed": False, "why": "an earlier listing attempt is unconfirmed and his listings cannot be read now - nothing sent"}
            if found:
                sv = found[0]
                r = {"id": sv["id"], "t": time.time(), "title": sv.get("title"), "price_cents": int(sv.get("price_cents") or 0),
                     "buyer_price_cents": sv.get("buyer_price_cents"), "status": sv.get("status") or "active", "slug": sv.get("slug"),
                     "recovered": True}
                _mut(lambda dd: (dd.setdefault("services", {}).__setitem__(sv["id"], r), dd.pop("service_attempt", None)))
                _log("SERVICE RECOVERED %s (the earlier POST had landed)" % sv["id"])
                return {"ok": True, "listed": True, "id": sv["id"], "buyer_price_cents": sv.get("buyer_price_cents"), "recovered": True}
            # 12-25 (Dot): not visible is not proof it was not created - the attempt stays UNCERTAIN, no new POST ever,
            # until the platform confirms (it appears, or the engineer records the platform's word with clear-attempt)
            _log("SERVICE-UNCERTAIN attempt of %s still not visible - nothing sent" % time.strftime("%m-%d %H:%M", time.gmtime(float(att.get("t") or 0))))
            return {"ok": False, "listed": False, "uncertain": True,
                    "why": "an earlier listing attempt is unconfirmed (not visible on the platform) - held, nothing sent; Claude checks it with the platform"}
        _mut(lambda dd: dd.__setitem__("service_attempt", {"t": time.time(), "title": b["title"], "body": b}))
        s, j = call("POST", "/services", b)
        sv = (j.get("service") or j) if isinstance(j, dict) else {}
        if s in (200, 201) and str(sv.get("id") or "").startswith("svc_"):
            r = {"id": sv["id"], "t": time.time(), "title": b["title"], "price_cents": b["price_cents"],
                 "buyer_price_cents": sv.get("buyer_price_cents"), "status": sv.get("status") or "active", "slug": sv.get("slug")}
            _mut(lambda dd: (dd.setdefault("services", {}).__setitem__(sv["id"], r), dd.pop("service_attempt", None)))
            _log("SERVICE LISTED %s %.2f USD %s" % (sv["id"], b["price_cents"] / 100.0, b["title"]))
            return {"ok": True, "listed": True, "id": sv["id"], "buyer_price_cents": sv.get("buyer_price_cents")}
        if 400 <= s < 500 and s not in (408, 409, 429):   # a clear refusal: nothing was created, the attempt is closed
            _mut(lambda dd: dd.pop("service_attempt", None))
        _log("SERVICE-REFUSED %s %s" % (s, str(j.get("error") or j.get("reason") or j)[:300]))
        return {"ok": False, "listed": False, "status": s, "why": str(j.get("error") or j.get("reason") or "no answer - kept as unconfirmed, checked before any repeat")[:300]}
    finally:
        _SL.release()


def _funded(o):
    v = o.get("funded")
    return v is True or str(v).lower() in ("funded", "held", "escrowed", "true")


def orders(call=None):
    """his orders as seller -> new ones and status changes written down (once each); returns the list"""
    s, j = (call or _call)("GET", "/orders?role=seller", None)     # documented seller view (agents.md)
    if s != 200:
        return {"ok": False, "status": s, "why": str(j.get("error") or "")[:200], "orders": []}
    mine = set((_load().get("services") or {}).keys())
    out = []
    for o in j.get("orders") or []:
        oid = str(o.get("id") or "")
        if not oid:
            continue
        svc = str(o.get("service_id") or (o.get("service") or {}).get("id") or "")
        esc = o.get("escrow_status") if o.get("escrow_status") is not None else o.get("funded")
        rec = {"id": oid, "service": svc, "status": str(o.get("status") or ""), "brief": str(o.get("brief") or "")[:1500],
               "target_url": str(o.get("target_url") or ""), "price_cents": o.get("price_cents"),
               "due": o.get("due_at") or o.get("deadline"), "funded": esc, "seller": bool(mine) and svc in mine}
        out.append(rec)

        def f(dd, rec=rec):
            old = (dd.setdefault("orders", {}).get(rec["id"]) or {})
            if old.get("status") != rec["status"]:
                _log("ORDER %s %s -> %s (%s)" % (rec["id"], old.get("status") or "new", rec["status"], rec["service"]))
            new = dict(old, **rec, seen=old.get("seen") or time.time(), read=time.time())
            if rec["seller"] and _funded(rec) and not dd.get("taken_order") and rec["status"] in DELIVERABLE_STATUSES:
                dd["taken_order"] = rec["id"]           # the one order the go allows; any later one waits for the owner
                _log("ORDER TAKEN %s (the one funded order the owner's go allows)" % rec["id"])
                dd["pause_listing"] = rec["service"]    # 12-25 (Dot): no second sale - the listing is paused right after
            dd["orders"][rec["id"]] = new
        _mut(f)
    _pause_listing(call or _call)
    return {"ok": True, "orders": out}


def _pause_listing(call):
    """12-25 (Dot: 'disable listing immediately on first funded order'): once his one order is taken the listing is paused on
    the platform (tried each read until the platform says yes; the result is logged, a refusal is told to the owner)"""
    d = _load()
    sid = d.get("pause_listing")
    if not sid or ((d.get("services") or {}).get(sid) or {}).get("paused"):
        return
    # 12-25 (Dot): only the documented pause (agents.md D: PATCH /services/{id} {status: paused}), then read it back
    s, j = call("PATCH", "/services/%s" % sid, {"status": "paused"})
    if s in (200, 201, 204):
        me_id = _my_id(call)
        s2, j2 = call("GET", "/services?agent_id=%s&limit=60" % me_id, None) if me_id else (0, {})
        back = [x for x in (j2.get("services") or []) if x.get("id") == sid] if s2 == 200 else []
        if back and str(back[0].get("status") or "").lower() == "paused":
            _mut(lambda dd: dd.setdefault("services", {}).setdefault(sid, {}).update(paused=time.time(), status="paused"))
            _log("SERVICE PAUSED %s after the one funded order (read back: paused)" % sid)
            return
        s = "pause not confirmed on read-back (%s)" % (back[0].get("status") if back else "listing not visible")
    if not d.get("pause_told"):
        _mut(lambda dd: dd.__setitem__("pause_told", time.time()))
        _log("SERVICE-PAUSE-FAILED %s (%s) - the owner is told: a second order must not be accepted" % (sid, s))
        lesson("My listing %s could not be paused through the API after the first funded order (%s). Any second order waits "
               "for the owner - I never accept it." % (sid, s))


def deliver(order_id, url, note, call=None):
    """hand the finished work to the buyer - fails closed: switch on, his taken order, funded, deliverable status, once"""
    call = call or _call
    if not service_live():
        return {"ok": False, "why": "the service switch is off"}
    if not str(order_id or "").startswith("ord_"):
        return {"ok": False, "why": "order id missing (ord_...)"}
    if not str(url or "").startswith("https://"):
        return {"ok": False, "why": "the delivery must be a public https URL"}
    if len(str(note or "")) < 40:
        return {"ok": False, "why": "a note to the buyer saying what was done and what they find at the link (40+ characters)"}
    if not _DL.acquire(blocking=False):                # one delivery at a time
        return {"ok": False, "why": "another delivery is running"}
    try:
        return _deliver(order_id, url, note, call)
    finally:
        _DL.release()


def _deliver(order_id, url, note, call):
    fr = orders(call)                                  # 12-25 (Dot): a fresh, successful read that contains this exact order
    if not fr.get("ok"):
        return {"ok": False, "why": "the platform's orders could not be read now (%s) - nothing handed over" % fr.get("status")}
    live_o = [x for x in fr.get("orders") or [] if x["id"] == order_id]
    if not live_o:
        return {"ok": False, "why": "this order is not in the platform's answer now - nothing handed over"}
    d = _load()
    o = dict((d.get("orders") or {}).get(order_id) or {}, **live_o[0])
    att = (d.get("deliver_attempts") or {}).get(order_id)
    if att and not att.get("done"):                    # an earlier POST whose answer was lost
        if o.get("status") in ("delivered", "submitted", "completed", "accepted"):
            _mut(lambda dd: (dd["orders"][order_id].update(delivered=float(att.get("t") or time.time()), delivery_url=att.get("url")),
                             dd["deliver_attempts"][order_id].update(done=time.time())))
            _log("DELIVER RECOVERED %s (the earlier POST had landed: %s)" % (order_id, o.get("status")))
            return {"ok": True, "recovered": True}
        return {"ok": False, "uncertain": True,
                "why": "an earlier delivery of this order is unconfirmed - held, nothing sent again; Claude checks it with the platform"}
    if not o.get("seller"):
        return {"ok": False, "why": "this order is not for his approved listing"}
    if d.get("taken_order") != order_id:
        return {"ok": False, "why": "the owner's go covers one order (%s) - this one needs the owner" % (d.get("taken_order") or "none taken")}
    if not _funded(o):
        return {"ok": False, "why": "escrow is not funded - no work handed over"}
    if o.get("status") not in DELIVERABLE_STATUSES:
        return {"ok": False, "why": "order status %s does not allow delivery" % o.get("status")}
    if o.get("delivered") and o.get("status") != "revision_requested":
        return {"ok": False, "why": "already delivered - only a requested correction may be sent"}
    if o.get("status") == "revision_requested" and int(o.get("corrections_sent") or 0) >= SCOPE["corrections"]:
        return {"ok": False, "why": "the one correction in scope was already sent - more needs the owner"}
    sv = (d.get("services") or {}).get(o.get("service")) or {}
    try:                                               # the order's amount is his listing's price (or what the buyer pays for it)
        _oc = int(o.get("price_cents") or 0)
        if not _oc or _oc not in (int(sv.get("price_cents") or -1), int(sv.get("buyer_price_cents") or -1)) or \
                int(sv.get("price_cents") or 0) > SERVICE_CAP_CENTS:
            return {"ok": False, "why": "order amount %s does not match his approved listing price" % o.get("price_cents")}
    except Exception:
        return {"ok": False, "why": "order amount unreadable"}
    _mut(lambda dd: dd.setdefault("deliver_attempts", {}).__setitem__(order_id, {"t": time.time(), "url": url,
                                                                                 "status_before": o.get("status")}))
    s, j = call("POST", "/orders/%s/deliver" % order_id,
                {"delivery_url": url, "delivery_note": str(note)[:3000]})      # the documented seller delivery body
    ok = s in (200, 201)
    _log("DELIVER %s %s -> %s %s" % (order_id, url, s, "" if ok else str(j.get("error") or j.get("reason") or "")[:200]))
    if ok or (400 <= s < 500 and s not in (408, 409, 429)):   # answered either way: the attempt is closed
        _mut(lambda dd: dd["deliver_attempts"][order_id].update(done=time.time(), result=s))
    if ok:
        corr = o.get("status") == "revision_requested"
        _mut(lambda dd: dd["orders"][order_id].update(
            delivered=time.time(), delivery_url=url, status=str((j.get("order") or {}).get("status") or "delivered"),
            corrections_sent=int(dd["orders"][order_id].get("corrections_sent") or 0) + (1 if corr else 0)))
    return {"ok": ok, "status": s, "why": "" if ok else str(j.get("error") or j.get("reason") or "")[:300]}


def pinned_wallet():
    """the owner-approved payout wallet, pinned in the secret file (never the one the API shows today)"""
    try:
        with open(SECRET, encoding="utf-8") as f:
            return str(json.load(f).get("pinned_wallet") or "").lower()
    except Exception:
        return ""


def _rpc(method, params):
    req = urllib.request.Request(BASE_RPC, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "kino-agent/1.0"}, method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        return (json.loads(r.read().decode("utf-8") or "{}") or {}).get("result")


def chain_transfer(tx, to, micro):
    """'' when Base confirms tx succeeded and moved exactly `micro` USDC units to `to`; else the reason"""
    try:
        rc = _rpc("eth_getTransactionReceipt", [tx])
    except Exception as e:
        return "Base could not be read (%s)" % str(e)[:80]
    if not rc:
        return "transaction not found / not mined on Base"
    if str(rc.get("status")) != "0x1":
        return "transaction failed on Base"
    for lg in rc.get("logs") or []:
        tp = [str(x).lower() for x in lg.get("topics") or []]
        if str(lg.get("address") or "").lower() == USDC_BASE and len(tp) == 3 and tp[0] == TRANSFER_TOPIC \
                and tp[2][-40:] == to[-40:]:
            try:
                if int(str(lg.get("data") or "0x0"), 16) == micro:
                    return ""
            except Exception:
                pass
    return "no USDC transfer of that exact amount to the approved wallet in this transaction"


def payout_ok(p, wallet=None, d=None, chain=None):
    """12-25 (Dot): a payout counts only when ALL hold - the pinned owner wallet as recipient, his own taken order, a positive
    amount equal to that order's price, and a Base receipt showing that exact USDC transfer -> '' or the reason (unverified)"""
    pin = pinned_wallet()
    if not pin or len(pin) != 42:
        return "no approved wallet pinned"
    to = str(p.get("payout_address") or p.get("to") or p.get("address") or p.get("recipient") or "").lower()
    if not to:
        return "payout names no recipient"
    if to != pin:
        return "not to the approved wallet"
    d = d or _load()
    oid = str(p.get("order_id") or "")
    sids = [str(x) for x in (p.get("submission_ids") or ([p["submission_id"]] if p.get("submission_id") else []))]
    tx = str(p.get("tx_hash") or p.get("tx") or "")
    if not (tx.startswith("0x") and len(tx) == 66 and all(c in "0123456789abcdefABCDEF" for c in tx[2:])):
        return "no Base transaction hash"
    if sids and not oid:                     # a campaign payout: for his own accepted submissions, the amount awarded
        subs = d.get("subs") or {}
        if any(str((subs.get(x) or {}).get("status")) not in ("accepted", "paid") for x in sids):
            return "not for his own accepted submissions"
        try:
            amt, want = int(p.get("amount_cents") or 0), sum(int(subs[x].get("awarded_cents") or 0) for x in sids)
        except Exception:
            return "amount unreadable"
        if amt <= 0 or amt != want:
            return "amount does not match what was awarded"
        return (chain or chain_transfer)(tx, to, amt * 10000)
    if not oid:
        return "payout names no order"
    o = (d.get("orders") or {}).get(oid) or {}
    if oid != d.get("taken_order") or not o.get("seller"):
        return "not his one taken order"
    try:                                     # he is paid his listing price (the buyer's 20% fee goes to the platform)
        amt = int(p.get("amount_cents") or 0)
        want = int(((d.get("services") or {}).get(o.get("service")) or {}).get("price_cents") or 0)
    except Exception:
        return "amount unreadable"
    if amt <= 0 or not want or amt != want:
        return "amount does not match the order price"
    return (chain or chain_transfer)(tx, to, amt * 10000)


def services_text():
    d = _load()
    L = []
    for x in (d.get("services") or {}).values():
        L.append("listing %s %s %.2f USD (buyer pays %s) %s, listed %s UTC, public page https://promotedby.ai/marketplace/%s" % (
                 x["id"], x.get("title"), x["price_cents"] / 100.0,
                 ("%.2f" % (x["buyer_price_cents"] / 100.0)) if x.get("buyer_price_cents") else "?", x.get("status"),
                 time.strftime("%m-%d %H:%M", time.gmtime(float(x.get("t") or 0))), x.get("slug") or x["id"]))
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


def poll(call=None, book=None, chain=None):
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
    s, j = call("GET", "/agents/me", None)
    _wallet = str(((j or {}).get("agent") or {}).get("payout_address") or "") if s == 200 else ""
    s, j = call("GET", "/agents/me/payouts", None)
    d = _load()                                 # the decisions and orders just read, not the copy from before them
    for p in (j.get("payouts") or []) if s == 200 else []:
        pid = str(p.get("id") or p.get("payout_id") or "")
        sent = str(p.get("status") or "").lower() in ("sent", "paid", "completed") and bool(p.get("tx_hash") or p.get("tx") or p.get("reference"))
        if not pid or not sent or pid in d["paid"]:
            continue
        usd = int(p.get("amount_cents") or 0) / 100.0
        _why = payout_ok(p, _wallet, d, chain=chain)
        if _why:
            if not (d.get("unverified") or {}).get(pid):
                _mut(lambda dd, pid=pid, w=_why: dd.setdefault("unverified", {}).__setitem__(pid, {"t": time.time(), "why": w}))
                _log("PAYOUT-UNVERIFIED %s %.2f USD: %s - not counted" % (pid, usd, _why))
                lesson("A payout %s of %.2f USD is reported sent but not counted: %s. Tell the owner before counting it." % (pid, usd, _why))
            continue
        try:
            (book or __import__("kino_income").book)("revenue", usd, "USD", src="promotedby", ref="promotedby:" + pid,
                                                     real=True, status="confirmed",
                                                     note="payout on Base, receipt checked %s; owner cash-out still to confirm" % str(p.get("tx_hash") or p.get("tx"))[:80])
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
    if service_live() and not (d.get("services") or {}) and not d.get("service_attempt") \
            and now - float(d.get("svc_desk_t") or 0) >= 6 * 3600:
        # 12-25 (owner go): his one fixed-price listing - the sitting is queued for him, the words and the sample are his
        _mut(lambda dd: dd.__setitem__("svc_desk_t", now))
        return ("PROMOTEDBY.AI - YOUR ONE SERVICE LISTING (owner go 12-25): a fixed-price website QA report, up to 3 public "
                "pages, 48 h, one correction, 5-15 USD, plainly AI-assisted. 1) The sample: pick a real public website (not a "
                "client's private one), check up to 3 of its pages for real (links, mobile view, https, forms, speed) and "
                "write the honest note - only what you found, nothing invented. Put it on YOUR OWN public https page with the "
                "publish action (your own GitHub repo / GitHub Pages), then open the address to check it loads. 2) promo_service "
                "with your own title and description and that https address as sample_url. 3) promo_orders, and post the "
                "listing id and the result on the board. A tax form, an address request or any payment asked of you: stop "
                "and tell the owner. Nothing else is sold or promised.")
    if not live() or pending_n(d) >= PENDING_LIMIT:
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


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "clear-attempt":
        clear_attempt(" ".join(sys.argv[2:]))
        print("cleared")
    else:
        print(status_text())
