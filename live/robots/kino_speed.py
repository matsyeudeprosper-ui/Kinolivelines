"""12-23 (owner pt 10: "Record the time spent at every stage, identify the exact blocking condition, and report real unique
people contacted, replies, bookings and revenue"). Read-only over his books: for every request found in the window, the time
from one stage to the next - posted -> found -> assessed -> in matchmaking -> read -> routed -> matched -> offered -> first
contact -> reply - with medians against the owner's targets, and what each hot request is waiting for right now.
The people / replies / bookings / revenue counts come from kino_funnel (verified evidence only, one person once).
Published beside the funnel: KinoLab-Bridge radar/kino-speed.json (no names, no addresses, no text)."""
import json
import os
import statistics
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = "radar/kino-speed.json"
WINDOW_S = 24 * 3600
TARGETS = {"assess_s": 60, "first_contact_s": 120, "reply_seen_s": 60}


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
            "p90_s": round(sorted(xs)[int(0.9 * (len(xs) - 1))], 1) if xs else None}


def build(now=None, leads=None, match=None, opps=None, people=None, fast=None, window_s=WINDOW_S):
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
                          "first_contact_s", "reply_seen_s")}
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
        for o in os_:
            if o.get("answered_at") and o.get("applied"):
                st["reply_seen_s"].append(_d(o["applied"], o["answered_at"]))
    stages = {k: _med(v) for k, v in st.items()}
    for k, t in TARGETS.items():
        stages[k]["target_s"] = t
        stages[k]["met"] = None if stages[k]["median_s"] is None else stages[k]["median_s"] <= t
    # what every hot request waits for now (kino_match's own view of the next step) + the opportunities not yet sent
    blocking = {}
    try:
        import kino_match as M
        for k, step in M.hot_work(match, now).items():
            blocking[step] = blocking.get(step, 0) + 1
        for p in match.get("profiles", {}).values():
            s = str((p.get("route") or {}).get("state") or "")
            if M.is_hot(p, now) and s.startswith("his own job - waiting"):
                blocking["own job: no permitted door yet"] = blocking.get("own job: no permitted door yet", 0) + 1
    except Exception:
        pass
    waiting_send = sum(1 for o in opps.values() if o.get("status") == "lead_act" and now - float(o.get("first") or 0) < window_s)
    if waiting_send:
        blocking["first contact queued, not sent yet"] = waiting_send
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
            "requests_found": rows, "stages": stages, "blocking_now": blocking, "fast_lane_last": fast,
            "people": people,
            "note": "medians over requests found in the window; reply_seen_s = their reply noticed after his first "
                    "contact (mail); stages with n=0 have no measured case yet"}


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
