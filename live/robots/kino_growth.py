"""
kino_growth.py (2026-12-07, owner: Business Growth Engine - "universal, not hairdressing only"; first pilot = a member).

Kino helps a professional (any trade, any country) get and keep customers:
  businesses   one profile per professional: trade, area, services/prices (only what SHE confirmed), site, channels,
               consents (what Kino may publish / who he may answer), what is still unconfirmed
  leads        per business, deduplicated: A = an active public request (someone publicly asking for the service nearby),
               B = interest from Kino-owned promotion, C = past customers (retention / repeat)
               each lead keeps source, url, evidence, first/last seen, status history; opt-outs are final
  bookings     per business; NO double booking; a booking is only "confirmed" when the professional confirmed it
  metrics      qualified, contacted, responses, enquiries, confirmed, completed, revenue, cost, repeat - real events only
                (a site click is NOT a customer; nothing is promised or guaranteed)
Isolation: a business's data is shown only in its owner's chat (and the creator's), never to another member.
Imports from the external (ChatGPT) radar go through import_signals(): same key = same lead, never contacted twice.
Store: kino_growth.json
"""
import hashlib
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_growth.json")
LOG = os.path.join(HERE, "kino_growth.log")
STATUSES = ("new", "qualified", "contacted", "replied", "enquiry", "booked", "completed", "lost", "opted_out")
FLOW = {"new": ("qualified", "lost", "opted_out"), "qualified": ("contacted", "lost", "opted_out"),
        "contacted": ("replied", "lost", "opted_out"), "replied": ("enquiry", "lost", "opted_out"),
        "enquiry": ("booked", "lost", "opted_out"), "booked": ("completed", "lost", "opted_out"),
        "completed": ("booked",), "lost": ("qualified",), "opted_out": ()}
METRIC_OF = {"qualified": "qualified", "contacted": "contacted", "replied": "responses", "enquiry": "enquiries",
             "booked": "confirmed", "completed": "completed"}


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _st():
    return __import__("kino_state")


def _j():
    d = _st().read(STORE, default=dict) or {}
    for k in ("biz", "leads", "bookings", "days"):
        d.setdefault(k, {})
    return d


def _mut(fn):
    out = []

    def f(d):                                   # always returns None: kino_state.update REPLACES the file on a non-None return
        for k in ("biz", "leads", "bookings", "days"):
            d.setdefault(k, {})
        out.append(fn(d))
    _st().update(STORE, f, default=dict)
    return out[0] if out else None


def _bump(d, bid, key, n=1):
    dd = d["days"].setdefault(bid, {}).setdefault(time.strftime("%Y-%m-%d", time.gmtime()), {})
    dd[key] = round(dd.get(key, 0) + n, 2)


# ------------------------------------------------------------------------------------------------ businesses
def upsert_business(bid, owner_uid, **fields):
    """fields: name, trade, city, area (list), country, site, services [{name, price, minutes}], hours, channels {},
    consent {publish, answer_requests, contact_past_clients}, unconfirmed [..], notes"""
    def f(d):
        b = d["biz"].setdefault(bid, {"owner_uid": owner_uid, "created": time.time(), "consent": {}, "unconfirmed": []})
        if b.get("owner_uid") != owner_uid:
            return "not your business"
        for k, v in fields.items():
            if v is not None:
                b[k] = v
        b["updated"] = time.time()
        return "ok"
    r = _mut(f)
    _log("BIZ %s %s %s" % (bid, r, sorted(fields)))
    return r


def business(bid):
    return _j()["biz"].get(bid)


def businesses_of(uid):
    return {k: v for k, v in _j()["biz"].items() if v.get("owner_uid") == uid}


def confirm(bid, what, value, by_uid):
    """the professional confirms a fact (city, a price, a service, consent) -> it leaves the unconfirmed list"""
    def f(d):
        b = d["biz"].get(bid)
        if not b or b.get("owner_uid") != by_uid:
            return "not your business"
        if what.startswith("consent."):
            b.setdefault("consent", {})[what[8:]] = value
        else:
            b[what] = value
        b["unconfirmed"] = [u for u in b.get("unconfirmed") or [] if u.split(":")[0] != what]
        return "ok"
    return _mut(f)


# ------------------------------------------------------------------------------------------------ leads
def _key(source, url="", text=""):
    base = (url or "").strip().lower().split("#")[0].rstrip("/") or " ".join(str(text).lower().split())[:300]
    return hashlib.sha1(("%s|%s" % (source if not url else "", base)).encode("utf-8")).hexdigest()[:16]


def add_lead(bid, kind, source, url="", text="", who="", place="", evidence="", found_by="kino"):
    """kind A/B/C. Returns (lead_id, new?). Same url (or same text when no url) = the same lead, whoever found it."""
    if kind not in ("A", "B", "C"):
        return None, False
    k = _key(source, url, text)

    def f(d):
        if bid not in d["biz"]:
            return None, False
        L = d["leads"].setdefault(bid, {})
        if k in L:
            L[k]["last_seen"] = time.time()
            if found_by not in L[k].setdefault("found_by", []):
                L[k]["found_by"].append(found_by)
            return k, False
        L[k] = {"kind": kind, "source": source, "url": url, "text": str(text)[:600], "who": who[:80], "place": place[:80],
                "evidence": evidence[:300], "first_seen": time.time(), "last_seen": time.time(), "found_by": [found_by],
                "status": "new", "hist": [[time.time(), "new", found_by]]}
        _bump(d, bid, "signals")
        return k, True
    return _mut(f)


def move(bid, lid, status, note="", by="kino"):
    if status not in STATUSES:
        return "bad status"

    def f(d):
        x = (d["leads"].get(bid) or {}).get(lid)
        if not x:
            return "no such lead"
        if status not in FLOW.get(x["status"], ()):
            return "cannot go %s -> %s" % (x["status"], status)
        x["status"] = status
        x["hist"].append([time.time(), status, (note or by)[:160]])
        if status in METRIC_OF:
            _bump(d, bid, METRIC_OF[status])
        return "ok"
    r = _mut(f)
    _log("LEAD %s %s -> %s %s" % (bid, lid, status, r))
    return r


def may_contact(bid, lid):
    """never twice, never after an opt-out, never without the business's consent for that channel of work"""
    d = _j()
    x = (d["leads"].get(bid) or {}).get(lid)
    b = d["biz"].get(bid) or {}
    if not x:
        return False, "no such lead"
    if x["status"] == "opted_out":
        return False, "opted out"
    if any(h[1] == "contacted" for h in x["hist"]):
        return False, "already contacted"
    if not (b.get("consent") or {}).get("answer_requests"):
        return False, "the professional has not said yes to Kino answering requests for her"
    return True, ""


def import_signals(bid, rows, found_by="chatgpt_radar"):
    """rows: [{kind?, source, url, text, place, evidence, status?}] from the external radar. Dedup by key.
    A row the radar already contacted keeps that history, so Kino never contacts the same person again."""
    new = dup = 0
    for r in rows:
        lid, is_new = add_lead(bid, r.get("kind") or "A", r.get("source") or "radar", r.get("url") or "", r.get("text") or "",
                               place=r.get("place") or "", evidence=r.get("evidence") or "", found_by=found_by)
        if not lid:
            continue
        new += is_new
        dup += not is_new
        if r.get("status") in ("contacted", "replied", "opted_out"):
            def f(d, lid=lid, st=r["status"]):
                x = d["leads"][bid][lid]
                if not any(h[1] == st for h in x["hist"]):
                    x["hist"].append([time.time(), st, found_by])
                    x["status"] = st
            _mut(f)
    _log("IMPORT %s from %s: %d new, %d already known" % (bid, found_by, new, dup))
    return {"new": new, "known": dup}


# ------------------------------------------------------------------------------------------------ bookings
def book(bid, start, minutes, service, client_ref, confirmed_by=""):
    """start: unix time. Refuses overlaps with any held/confirmed booking. Without confirmed_by = the professional's uid,
    it is only 'held' (Kino never confirms an appointment on her behalf)."""
    end = start + minutes * 60

    def f(d):
        b = d["biz"].get(bid)
        if not b:
            return {"err": "no business"}
        B = d["bookings"].setdefault(bid, [])
        for x in B:
            if x["status"] in ("held", "confirmed") and start < x["end"] and x["start"] < end:
                return {"err": "overlaps %s" % x["id"]}
        ok = confirmed_by and confirmed_by == b.get("owner_uid")
        _n = max([int(str(y.get("id", "k0"))[1:] or 0) for y in B if str(y.get("id", "")).startswith("k")
                  and str(y.get("id"))[1:].isdigit()] + [0]) + 1     # 2026-12-07: never reuses an id, even after a removal
        x = {"id": "k%d" % _n, "start": start, "end": end, "service": service[:80], "client": client_ref[:80],
             "status": "confirmed" if ok else "held", "t": time.time()}
        B.append(x)
        if ok:
            _bump(d, bid, "confirmed")
        return x
    return _mut(f)


BOOKING_NEXT = {"held": ("confirmed", "completed", "cancelled", "no_show"), "confirmed": ("completed", "cancelled", "no_show")}


def set_booking(bid, bk, status, by_uid, price=0.0):
    """confirmed / completed (with the real price paid) / cancelled / no_show - only by the professional"""
    def f(d):
        b = d["biz"].get(bid)
        if not b or b.get("owner_uid") != by_uid:
            return "only the professional"
        x = next((x for x in d["bookings"].get(bid) or [] if x["id"] == bk), None)
        if not x:
            return "no such booking"
        # 2026-12-07 (master evaluation: "repeated booking completion inflates revenue"): a booking moves forward once.
        # Same status again = nothing counted twice; a finished booking (completed / cancelled / no_show) never reopens;
        # a held booking is re-checked for overlaps before it is confirmed.
        if status not in BOOKING_NEXT.get(x["status"], ()):
            return "already %s" % x["status"] if status == x["status"] else "cannot go from %s to %s" % (x["status"], status)
        if status == "confirmed":
            for y in d["bookings"][bid]:
                if y is not x and y["status"] in ("held", "confirmed") and x["start"] < y["end"] and y["start"] < x["end"]:
                    return "overlaps %s" % y["id"]
        x["status"] = status
        x.setdefault("history", []).append([time.time(), status])
        if status == "confirmed":
            _bump(d, bid, "confirmed")
        if status == "completed":
            _bump(d, bid, "completed")
            if price and float(price) > 0:
                x["price"] = round(float(price), 2)
                _bump(d, bid, "revenue", x["price"])
            if any(y is not x and y["client"] == x["client"] and y["status"] == "completed" for y in d["bookings"][bid]):
                _bump(d, bid, "repeat")
        return "ok"
    return _mut(f)


# ------------------------------------------------------------------------------------------------ metrics / One Mind
def metrics(bid, days=30):
    cut = time.strftime("%Y-%m-%d", time.gmtime(time.time() - days * 86400))
    tot = {}
    for day, v in (_j()["days"].get(bid) or {}).items():
        if day >= cut:
            for k, n in v.items():
                tot[k] = round(tot.get(k, 0) + n, 2)
    return tot


def block(uid, lang="fr"):
    """what Kino knows about the business(es) of the person he is talking to - only theirs"""
    out = []
    for bid, b in businesses_of(uid).items():
        L = (_j()["leads"].get(bid) or {})
        st = {}
        for x in L.values():
            st[x["status"]] = st.get(x["status"], 0) + 1
        m = metrics(bid)
        svc = "; ".join("%s %s" % (s.get("name"), ("%s EUR" % s["price"]) if s.get("price") else "(price not confirmed)")
                        for s in b.get("services") or []) or "not confirmed yet"
        out.append(
            "HER/HIS BUSINESS YOU ARE GROWING (%s, %s): %s in %s (area: %s). Site: %s. Services: %s. Consent: %s. "
            "STILL TO CONFIRM WITH THEM before promoting: %s. Leads: %s. Last 30 days (real events only): %s. "
            "You DO the work for them (write the posts, improve the site, find the requests, prepare the replies); you "
            "never promise a number of customers, never invent prices or reviews, never confirm an appointment they did "
            "not confirm." % (
                b.get("name") or bid, b.get("trade") or "?", b.get("name") or bid, b.get("city") or "?",
                ", ".join(b.get("area") or []) or "?", b.get("site") or "none", svc,
                ", ".join("%s=%s" % kv for kv in (b.get("consent") or {}).items()) or "nothing given yet",
                "; ".join(b.get("unconfirmed") or []) or "nothing", st or "none yet", m or "nothing yet"))
    return "\n".join(out)


if __name__ == "__main__":
    import json
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    d = _j()
    print(json.dumps({bid: {"biz": b.get("name"), "leads": len(d["leads"].get(bid) or {}), "m": metrics(bid)}
                      for bid, b in d["biz"].items()}, ensure_ascii=False, indent=1))
