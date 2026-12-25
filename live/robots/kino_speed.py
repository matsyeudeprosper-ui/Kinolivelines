"""12-23 (owner pt 10: "Record the time spent at every stage, identify the exact blocking condition, and report real unique
people contacted, replies, bookings and revenue"). Read-only over his books: for every request found in the window, the time
from one stage to the next - posted -> found -> assessed -> in matchmaking -> read -> routed -> matched -> offered -> first
contact -> reply - with medians against the owner's targets, and what each hot request is waiting for right now.
The people / replies / bookings / revenue counts come from kino_funnel (verified evidence only, one person once).
Published beside the funnel: KinoLab-Bridge radar/kino-speed.json (no names, no addresses, no text)."""
import json
import os
import math
import statistics
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = "radar/kino-speed.json"
WINDOW_S = 24 * 3600
TARGETS = {"assess_s": 60, "first_contact_s": 120, "reply_detect_s": 60}
MAIL = os.path.join(HERE, "kino_mail.json")
ONLINE = os.path.join(HERE, "kino_online.json")
DROPPED = ("rejected", "declined", "gone", "lead_skip", "lead_stale")


def _addr(x):
    import email.utils
    return email.utils.parseaddr(str(x or ""))[1].lower()


def _date(x):
    import email.utils
    try:
        return email.utils.parsedate_to_datetime(str(x)).timestamp()
    except Exception:
        return None


def replies(now, window_s, mail=None, online=None, sup=None):
    """12-23 b (owner pt 3: "measure incoming reply arrival -> detection -> Kino's response, separately"): every reply from
    someone he wrote to first, in the window -> arrival (the platform's own time), detection (when his books recorded it),
    his response (his next message to them). Email: the Date header / the mailbox record / his next sent mail.
    Bluesky / Mastodon: the post's own time / the conversation note / his next note to them."""
    rows = []
    own_data = mail is not None or online is not None
    if mail is None:
        try:
            mail = json.load(open(MAIL, encoding="utf-8"))
        except Exception:
            mail = {}
    arrived = {"mail:" + str(x.get("id")): _date(x.get("date")) for x in mail.get("received") or [] if x.get("id")}
    if online is None:
        try:
            online = json.load(open(ONLINE, encoding="utf-8"))
        except Exception:
            online = {}
    for who, p in (online.get("people") or {}).items():
        said = sorted(p.get("said") or [], key=lambda z: float(z.get("t") or 0))
        for i, z in enumerate(said):
            det = _f(z.get("t"))
            if z.get("dir") != "in" or z.get("kind") not in ("reply", "mention", "quote") or not det or now - det > window_s:
                continue
            if not any(y.get("dir") == "out" and float(y.get("t") or 0) < det for y in said[:i]):
                continue
            resp = next((float(y["t"]) for y in said[i + 1:] if y.get("dir") == "out"), None)
            arr = _f(z.get("at")) or arrived.get(str(z.get("url") or ""))   # older notes: the mailbox's Date header
            rows.append({"ch": p.get("where") or "online", "arrival_to_detect_s": _d(arr, det),
                         "detect_to_response_s": _d(det, resp), "arrival_to_response_s": _d(arr, resp),
                         "answered": bool(resp), "side": "unknown"})
    # 12-24 final remediation (reply counters showed 0 while Siikaa had said yes in writing): a provider's written answer
    # that came through a teammate's channel (Instagram DM via Muse) lives in the registry, not in his mail / notes ->
    # counted here as a provider reply: arrival = her message's own time, detection = when the registry recorded it.
    # His response time to her is not known from the registry -> left out of the response medians (never invented).
    if sup is None and own_data:      # a caller with its own mail / notes (a test) never reads the live registry
        sup = {}
    if sup is None:
        try:
            sup = json.load(open(os.path.join(HERE, "kino_suppliers.json"), encoding="utf-8")).get("suppliers") or {}
        except Exception:
            sup = {}
    for s_ in sup.values():
        c = s_.get("consent") or {}
        arr, det = _f(c.get("at")), _f(s_.get("first"))
        if not c.get("state") or not arr or now - arr > window_s:
            continue
        rows.append({"ch": c.get("channel") or "teammate", "arrival_to_detect_s": _d(arr, det), "detect_to_response_s": None,
                     "arrival_to_response_s": None, "answered": None, "side": "provider"})
    out = {k: _med([r[k] for r in rows]) for k in ("arrival_to_detect_s", "detect_to_response_s", "arrival_to_response_s")}
    out["replies"] = len(rows)
    out["not_answered_yet"] = sum(1 for r in rows if r["answered"] is False)
    out["by_side"] = dict(__import__("collections").Counter(r["side"] for r in rows))
    out["by_channel"] = dict(__import__("collections").Counter(r["ch"] for r in rows))
    return out


def channels(now, window_s, leads, match, opps):
    """12-23 b (owner pt 5: "measure each acquisition channel by qualified reachable customers, actual contacts, replies,
    bookings and revenue"): per channel where the request was found. Qualification accuracy = of the requests he
    qualified, the share NOT dropped later as not real / not a fit (n beside it; None until a case exists)."""
    by_url = {}
    for o in opps.values():
        for k in _keys(o.get("url")):
            by_url.setdefault(k, []).append(o)
    C = {}

    def row(ch):
        return C.setdefault(ch, {"found": 0, "qualified": 0, "qualified_reachable": 0, "contacted": 0, "replied": 0,
                                 "bookings": 0, "revenue": 0.0, "qualified_later_dropped": 0})
    for url, l in leads.items():
        found = _f(l.get("found"))
        if not found or now - found > window_s:
            continue
        r = row(str(l.get("where") or l.get("src") or "other"))
        r["found"] += 1
        q = str(l.get("klass") or "").startswith("confirmed") or bool(l.get("first_contact"))
        os_ = [o for k in _keys(url) for o in by_url.get(k, [])]
        if q:
            r["qualified"] += 1
            if l.get("contact") or l.get("channel"):
                r["qualified_reachable"] += 1
            if os_ and all(str(o.get("status")) in DROPPED for o in os_):
                r["qualified_later_dropped"] += 1
        if any(o.get("applied") for o in os_):
            r["contacted"] += 1
        if any(o.get("answered_at") or o.get("status") in ("answered", "won", "lost") for o in os_):
            r["replied"] += 1
        won = [o for o in os_ if o.get("status") == "won"]
        r["bookings"] += 1 if won else 0
        r["revenue"] += sum(float(o.get("earned") or o.get("paid_usd") or 0) for o in won)
    for p in match.get("profiles", {}).values():          # a member's Facebook customers (found by the team for them)
        if p.get("side") != "demand" or p.get("src") != "fb" or now - float(p.get("first") or 0) > window_s:
            continue
        r = row("facebook (for a member)" if (p.get("mandate") or {}).get("member") else "facebook")
        r["found"] += 1
        if p.get("state") != "unread":
            ok = p.get("state") == "open"
            r["qualified"] += 1 if ok or p.get("state") == "not_commercial" else 0
            r["qualified_reachable"] += 1 if ok else 0
            r["qualified_later_dropped"] += 0 if ok else 1
    for r in C.values():
        r["revenue"] = round(r["revenue"], 2)
        r["qualification_accuracy"] = round(1 - r["qualified_later_dropped"] / r["qualified"], 2) if r["qualified"] else None
    return C


def _f(x):
    try:
        return float(x or 0) or None
    except Exception:
        return None


def _d(a, b):
    a, b = _f(a), _f(b)
    return round(b - a, 1) if a and b and b >= a else None


def _keys(u):
    """a Bluesky post as https://bsky.app/... and as at://... are the same request"""
    u = str(u or "")
    out = {u}
    if u.startswith("at://"):
        p = u[5:].split("/")
        if len(p) >= 3:
            out.add("https://bsky.app/profile/%s/post/%s" % (p[0], p[2]))
    return out


def _med(xs):
    xs = [x for x in xs if x is not None]
    return {"n": len(xs), "median_s": round(statistics.median(xs), 1) if xs else None,
            # 12-25 (ChatGPT: "correct percentile inconsistencies" - offer_s showed p90 564.6 < median 2589.1 with n=2):
            # nearest-rank p90 = the ceil(0.9 n)-th smallest, so it is never below the median
            "p90_s": round(sorted(xs)[max(0, math.ceil(0.9 * len(xs)) - 1)], 1) if xs else None}


def build(now=None, leads=None, match=None, opps=None, people=None, fast=None, window_s=WINDOW_S, mail=None, online=None):
    now = now or time.time()
    if leads is None:
        import kino_demand as KD
        leads = KD._j(None).get("leads") or {}
    if match is None:
        import kino_match as M
        match = M.load()
    if opps is None:
        import kino_income as KI
        try:
            opps = json.load(open(KI.STORE, encoding="utf-8")).get("opps") or {}
        except Exception:
            opps = {}
    by_url = {}
    for o in opps.values():
        for k in _keys(o.get("url")):
            by_url.setdefault(k, []).append(o)
    prof = {}
    for p in match.get("profiles", {}).values():
        if p.get("side") == "demand":
            for k in _keys(p.get("url")):
                prof[k] = p
    mby = {}
    for m in match.get("matches", {}).values():
        mby.setdefault(m.get("demand"), []).append(m)
    st = {k: [] for k in ("found_s", "assess_s", "to_match_s", "read_s", "route_s", "match_s", "offer_s",
                          "first_contact_s")}
    rows = 0
    for url, l in leads.items():
        found = _f(l.get("found"))
        if not found or now - found > window_s:
            continue
        rows += 1
        st["found_s"].append(_d(l.get("posted"), found))
        st["assess_s"].append(_d(found, l.get("klass_t")))
        os_ = [o for k in _keys(url) for o in by_url.get(k, [])]
        p = next((prof[k] for k in _keys(url) if k in prof), None)
        if p:
            st["to_match_s"].append(_d(found, p.get("first")))
            st["read_s"].append(_d(p.get("first"), p.get("read_at")))
            st["route_s"].append(_d(p.get("first"), (p.get("route") or {}).get("t")))
            st["match_s"].append(_d(p.get("first"), p.get("matched_at")))
            ms = mby.get(p.get("id")) or []
            off = [m.get("offered") for m in ms if m.get("offered")]
            if off:
                st["offer_s"].append(_d(found, min(off)))
            for m in ms:
                os_ += [o for o in opps.values() if (o.get("extra") or {}).get("match") == m.get("id")]
        ap = [o.get("applied") for o in os_ if o.get("applied")]
        if ap:
            st["first_contact_s"].append(_d(found, min(ap)))
    stages = {k: _med(v) for k, v in st.items()}
    rp = replies(now, window_s, mail, online)
    stages["reply_detect_s"] = rp.pop("arrival_to_detect_s")
    stages["reply_response_s"] = rp.pop("detect_to_response_s")
    stages["reply_arrival_to_response_s"] = rp.pop("arrival_to_response_s")
    for k, t in TARGETS.items():
        stages[k]["target_s"] = t
        stages[k]["met"] = None if stages[k]["median_s"] is None else stages[k]["median_s"] <= t
    # what every hot request waits for now (kino_match's own view of the next step) + the opportunities not yet sent
    blocking, nexts = {}, {}
    try:
        import kino_match as M
        for k, step in M.hot_work(match, now, "contact", all_due=True).items():
            blocking[step] = blocking.get(step, 0) + 1
        for k, step in M.hot_work(match, now, "research", all_due=True).items():
            blocking["research: " + step] = blocking.get("research: " + step, 0) + 1
        # 12-23 b (owner pt 1 + 4): every open request's persisted next action - counts and oldest wait, by lane and step
        for p in match.get("profiles", {}).values():
            n = p.get("next") or {}
            if p.get("side") != "demand" or p.get("closed") or p.get("state") not in ("unread", "open") or not n:
                continue
            hot = M.is_hot(p, now)
            for lane in ("contact", "research"):
                x = n.get(lane) or {}
                if x.get("step"):
                    key = "%s %s: %s%s" % ("hot" if hot else "background", lane, x["step"],
                                           " (blocked: day share)" if x.get("blocked") else "")
                    e = nexts.setdefault(key, {"n": 0, "oldest_wait_min": 0, "max_tries": 0})
                    e["n"] += 1
                    e["oldest_wait_min"] = max(e["oldest_wait_min"], round((now - float(x.get("since") or now)) / 60))
                    e["max_tries"] = max(e["max_tries"], int(x.get("tries") or 0))
            if n.get("member"):
                key = "member's customer: %s" % n["member"]
                e = nexts.setdefault(key, {"n": 0, "oldest_wait_min": 0})
                e["n"] += 1
                e["oldest_wait_min"] = max(e["oldest_wait_min"], round((now - float(p.get("first") or now)) / 60))
        for p in match.get("profiles", {}).values():
            s = str((p.get("route") or {}).get("state") or "")
            if M.is_hot(p, now) and s.startswith("his own job - waiting"):
                blocking["own job: no permitted door yet"] = blocking.get("own job: no permitted door yet", 0) + 1
    except Exception:
        pass
    # 12-24 (Dot/Kino ticket): "first contact queued" counted every recent lead_act, sent or not, with nobody named. Now
    # split: genuinely queued = an order a teammate must send (named); actionable = Kino's own next step (his door, his
    # words, not written yet); each listed with id, owner, channel, since, next event
    try:
        import kino_fb as KFb
        prov = KFb.load().get("prov") or {}
    except Exception:
        prov = {}
    # 12-25 (Dot ticket: a letter the review HELD and he then dropped still counted as "actionable, 51 min"): the latest
    # review item for the same address decides - waiting = in review, dropped = parked until new evidence (not in the SLA)
    try:
        import kino_review as KRv
        _rv = {}
        for v in (KRv._load().get("items") or {}).values():
            _a = str(v.get("to") or "").lower()
            if _a and float(v.get("t") or 0) >= float((_rv.get(_a) or {}).get("t") or 0):
                _rv[_a] = v
    except Exception:
        _rv = {}
    queue = []
    for k, o in opps.items():
        if o.get("status") != "lead_act" or now - float(o.get("first") or 0) >= window_s:
            continue
        ex = o.get("extra") or {}
        ch = ex.get("channel") or "?"
        po = next((v for v in prov.values() if v.get("agenda") == k), None)
        _st = str((_rv.get(str(ex.get("contact") or "").lower()) or {}).get("state") or "")
        if _st in ("dropped", "stale"):
            kind, owner, nxt = "parked", "kino", "nothing until new evidence (review held it; he dropped the letter)"
        elif _st == "waiting":
            kind, owner, nxt = "in_review", "dot", "the review verdict"
        elif po and not po.get("sent"):
            kind, owner, nxt = "queued", "muse", "teammate sends order %s and logs it" % po.get("order")
        elif po:
            kind, owner, nxt = "sent_awaiting", "kino", "their answer"
        else:
            kind, owner, nxt = "actionable", "kino", "Kino writes and sends via %s (his own door)" % ch
        queue.append({"id": k[:80], "state": kind, "owner": owner, "channel": ch,
                      "since_min": round((now - float(o.get("first") or now)) / 60), "next": nxt,
                      # 12-24 (Kino asked): the original post and its link, so whoever acts reads the request itself
                      "url": str(o.get("url") or "")[:300], "post": " ".join(str(o.get("text") or "").split())[:240]})
    for kind, label in (("queued", "first contact queued for a teammate, not sent yet"),
                        ("actionable", "actionable: Kino's own first contact not written yet")):
        n = sum(1 for q in queue if q["state"] == kind)
        if n:
            blocking[label] = n
    if people is None:
        try:
            import kino_funnel as KF
            F = KF.build(now)
            people = {k: F.get(k) for k in ("messaged", "replied", "verified_bookings", "served", "paid_orders",
                                            "revenue", "settled") if k in F}
        except Exception as e:
            people = {"error": str(e)[:120]}
    if fast is None:
        try:
            fast = json.load(open(os.path.join(HERE, "kino_match_fast.json"), encoding="utf-8")).get("R")
        except Exception:
            fast = None
    return {"updated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(now)), "window_h": window_s / 3600,
            "requests_found": rows, "stages": stages, "blocking_now": blocking, "next_actions": nexts,
            "replies": rp, "channels": channels(now, window_s, leads, match, opps), "fast_lane_last": fast,
            "contact_queue": queue,
            "people": people,
            "note": "medians over requests found in the window; reply_detect_s = the reply's own time -> his books saw it; "
                    "reply_response_s = seen -> his next message to them; stages with n=0 have no measured case yet; "
                    "qualification_accuracy = qualified requests not dropped later (None = no case yet); first_contact_s = "
                    "request found -> his first send recorded (applied), not match -> verified delivery"}


def write(bridge=None, now=None, data=None):
    """-> the Bridge path when the content changed (the caller commits it), else None"""
    if bridge is None:
        import kino_coordination as KCo
        bridge = KCo._bridge()
    data = data or build(now)
    fp = os.path.join(bridge, OUT)
    try:
        old = json.load(open(fp, encoding="utf-8"))
        if {k: v for k, v in old.items() if k not in ("updated", "fast_lane_last")} == \
                {k: v for k, v in data.items() if k not in ("updated", "fast_lane_last")}:
            return None
    except Exception:
        pass
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    with open(fp + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=1))
    os.replace(fp + ".tmp", fp)
    return OUT


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(build(window_s=float(sys.argv[1]) * 3600 if len(sys.argv) > 1 else WINDOW_S), indent=1))
