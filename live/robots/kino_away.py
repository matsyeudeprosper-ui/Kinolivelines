"""kino_away.py - 2026-12-15 night (owner #1: "When Kino wakes up, he should already know what happened during his absence,
what requires his attention, what opportunities appeared, which customers are waiting and what decisions are urgent. All
deterministic operations must continue without consuming LLM tokens.")

Two small things, no model call anywhere:
  - the record of his absences (his Claude mind out on its limit or its login), shared by every process: robot_warm marks
    each failure / each answer of his own mind (mark), the first answer after an absence of AWAY_MIN or more closes it
  - the return brief for that absence, built from the stores that already hold the facts (mail received, people waiting
    for an answer, payment notices waiting, new paid opportunities, then his work agenda) - read once at his desk and once
    in his own chat with the owner (pending_brief)
The stores keep everything durably (mail copies, received list, kino_online pending, paynotice notices); this only points
him back to what arrived while he was away, so nothing falls out of his attention behind a short queue.
"""
import json, os, time

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "kino_away.json")
AWAY_MIN = 20 * 60          # shorter than this is a hiccup, not an absence
BRIEF_KEEP = 12 * 3600      # a brief not read within this is stale (the agenda itself is always fresh at his desk)
TOUCH_S = 60                # "still out" is written at most once a minute per process
_P = {"t": 0.0, "out": None}


def _read():
    try:
        return json.load(open(FILE, encoding="utf-8"))
    except Exception:
        return {}


def _mut(fn):
    import kino_state as KS
    with KS.xlock("kino_away"):
        d = _read()
        r = fn(d)
        KS.write(FILE, d)
        return r


def mark(out, now=None):
    """out=True: his own mind just failed on its limit/login; out=False: it just answered. Never raises."""
    now = float(now or time.time())
    if _P["out"] is bool(out) and now - _P["t"] < TOUCH_S:
        return None
    _P["out"], _P["t"] = bool(out), now
    try:
        def f(d):
            o = d.get("open")
            if out:
                if o:
                    o["last"] = now
                else:
                    d["open"] = {"since": now, "last": now}
                return None
            if not o:
                return None
            d.pop("open", None)
            p = {"since": float(o["since"]), "until": now}
            d["periods"] = (d.get("periods") or [])[-30:] + [p]
            if now - p["since"] >= AWAY_MIN:
                d["brief"] = {"t": now, "since": p["since"], "until": now, "text": build(p["since"], now), "seen": []}
                return p
            return None
        return _mut(f)
    except Exception:
        return None


def away_now():
    """the open absence {since, last} or None"""
    return _read().get("open")


def _hm(t):
    return time.strftime("%d/%m %H:%M UTC", time.gmtime(t))


def build(since, until, now=None):
    """the return brief: what arrived while he was away, then what waits now. Code only."""
    L = ["WHILE YOU WERE AWAY (your own mind was out from %s to %s, %.1f h - backups only kept the talk going, no work ran). "
         "This is what arrived and what waits; read it before choosing what to do first:" % (_hm(since), _hm(until),
                                                                                              (until - since) / 3600.0)]
    try:
        import kino_mail as KM
        R = [x for x in KM._load().get("received") or [] if since - 60 <= float(x.get("t") or 0) <= until + 60]
        if R:
            L.append("- MAIL that arrived (%d): " % len(R) + " | ".join(
                "%s from %s: %s" % (time.strftime("%H:%M", time.gmtime(x["t"])), str(x.get("from"))[:60], str(x.get("subject"))[:90])
                for x in R[-10:]) + ((" (+%d older)" % (len(R) - 10)) if len(R) > 10 else ""))
        else:
            L.append("- MAIL: nothing arrived.")
    except Exception as e:
        L.append("- MAIL: not read (%s)." % str(e)[:60])
    try:
        import kino_online as KON
        W = KON.pending(72)
        if W:
            L.append("- PEOPLE WAITING for your answer online/by mail (%d): " % len(W) + " | ".join(
                "%s (%s)" % (str(x.get("who") or x.get("key") or "?")[:50], str(x.get("text") or "")[:80]) for x in W[:6]))
    except Exception:
        pass
    try:
        import kino_paynotice as KPN
        N = [n for n in KPN._load().get("notices") or [] if n.get("state") in ("new",) + tuple(KPN.OPEN)]
        if N:
            L.append("- PAYMENT NOTICES waiting to be read or checked (%d): " % len(N) + " | ".join(
                "%s %s (%s)" % (n.get("provider"), str(n.get("subject") or "")[:60], n.get("state")) for n in N[:5]))
    except Exception:
        pass
    try:
        import kino_bounty as KB
        O = [o for o in KB._opps()._j().get("opps", {}).values()
             if since <= float(o.get("first") or 0) <= until and o.get("status") in ("qualified", "ready_to_apply", "eligible")]
        if O:
            L.append("- NEW PAID OPPORTUNITIES found (%d): " % len(O) + " | ".join(
                "%s %s %.0f %s (%s)" % (o.get("src"), str(o.get("title") or "")[:60], float(o.get("amount") or 0),
                                         o.get("currency") or "", o.get("status")) for o in O[:5]))
    except Exception:
        pass
    try:
        import kino_promotedby as KP
        if KP.live():
            C = KP.campaigns()
            if C:
                L.append("- FUNDED PROMOTION CAMPAIGNS open now: %d, %.0f USD unclaimed." % (
                    len(C), sum(float(c.get("available_usd") or 0) for c in C)))
    except Exception:
        pass
    try:
        import kino_agenda as KAG
        L.append(KAG.block(8, now))
    except Exception:
        pass
    return "\n".join(L)


def pending_brief(reader, now=None):
    """the return brief for this reader ("desk", "owner_chat") once, while it is fresh -> text or ''"""
    now = float(now or time.time())
    d = _read()
    b = d.get("brief") or {}
    if not b or reader in (b.get("seen") or []) or now - float(b.get("t") or 0) > BRIEF_KEEP:
        return ""
    try:
        def f(dd):
            bb = dd.get("brief") or {}
            if bb.get("t") == b.get("t"):
                bb["seen"] = (bb.get("seen") or []) + [reader]
        _mut(f)
    except Exception:
        pass
    return b.get("text") or ""


if __name__ == "__main__":
    d = _read()
    print("open:", d.get("open"))
    print("periods:", [(_hm(p["since"]), round((p["until"] - p["since"]) / 3600.0, 1)) for p in (d.get("periods") or [])[-5:]])
    print(build(time.time() - 6 * 3600, time.time()))
