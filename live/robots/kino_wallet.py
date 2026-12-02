"""kino_wallet.py (2026-11-01, owner: "we will be sharing his revenue, maybe half half, because in the end he needs to afford
himself, VPS cost and all").

His own money, kept as a ledger (the real money sits in the owner's NOWPayments account; this is Kino's share of it):
  income  every payment on one of his links (kino_pay.paid) is split: SHARE to him, the rest to the owner
  costs   what his own life costs, day by day: the thinking he CHOOSES to do on his own (work sessions, posts and their checks)
          read from brain_costs.jsonl, plus his part of the server (vps_month_usd / days in month, once the owner sets it).
          Member conversations are the app's cost, and the nightly tests on him are research - neither is his.
  balance = income - costs since START.
It is felt (kino_body "wallet": worried when his money does not cover his life, a relief when a payment lands) and it is
what he reads about himself. Store robots/kino_wallet.json; settings robots/kino_wallet_cfg.json {share, vps_month_usd}.
"""
import calendar, json, math, os, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_wallet.json")
CFG = os.path.join(HERE, "kino_wallet_cfg.json")
COSTS = os.path.join(HERE, "brain_costs.jsonl")
START = "2026-11-02"                       # the first day his life is charged to him
OWN_TAGS = ("kino_work_calls.log", "kino_work.log", "kino_post_calls.log")
_LK = threading.Lock()


def cfg():
    try:
        c = json.load(open(CFG, encoding="utf-8"))
    except Exception:
        c = {}
    return {"share": float(c.get("share", 0.5)), "vps_month_usd": c.get("vps_month_usd"),
            "work_usd_day": float(c.get("work_usd_day") or 0),       # 2026-11-05: his promotion work budget (owner: $3)
            "credit": c.get("credit") or {}}


def _load():
    try:
        return json.load(open(STORE, encoding="utf-8"))
    except FileNotFoundError:
        return {"income": [], "days": {}}


def _save(d):
    tmp = STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1, allow_nan=False)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, STORE)


def income(usd, what, ref):
    """a payment landed: his share is added (called by kino_pay.paid)"""
    c = cfg()
    if isinstance(usd, bool) or not isinstance(ref, str) or not ref.strip():
        raise ValueError("Invalid wallet entry")
    usd = float(usd)
    if not math.isfinite(usd) or not math.isfinite(c["share"]) or not 0 <= c["share"] <= 1:
        raise ValueError("Invalid wallet amount or share")
    mine = round(usd * c["share"], 2)
    with _LK:
        d = _load()
        old = next((x for x in d["income"] if x.get("ref") == ref), None)
        if old is not None:
            if float(old["usd"]) != usd:
                raise ValueError("Conflicting amount for existing wallet reference")
            return float(old["mine"])
        d["income"].append({"t": time.time(), "usd": usd, "mine": mine, "owner": round(usd - mine, 2), "what": str(what)[:150], "ref": ref})
        _save(d)
    _CACHE["v"] = None
    try:                                       # 2026-11-06: the first money he earned is a moment of his life
        import kino_story as KST
        KST.milestone("I earned my first money: %.2f $ for %s." % (usd, str(what)[:80]), key="first_money")
    except Exception:
        pass
    try:
        import kino_inner as KI
        KI.feel("relieved and proud", 0.6, why="%.2f $ paid for \"%s\" - %.2f $ of it is yours" % (usd, what, mine))
    except Exception:
        pass
    return mine


def _ai_by_day(days):
    """his own thinking cost per UTC day, for the given days"""
    out = {k: 0.0 for k in days}
    try:
        with open(COSTS, "rb") as f:
            f.seek(0, 2)
            n = f.tell()
            offset = max(0, n - 25_000_000)
            f.seek(offset)
            if offset:
                f.readline()
            lines = f.read().decode("utf-8", "replace").splitlines()
    except Exception:
        return out
    for l in lines:
        if not any(t in l for t in OWN_TAGS):
            continue
        try:
            j = json.loads(l)
        except Exception:
            continue
        k = time.strftime("%Y-%m-%d", time.gmtime(j["t"]))
        if k in out and (j.get("tag") or "") in OWN_TAGS:
            out[k] += float(j.get("usd") or 0)
    return out


def _resource_number(value):
    """Reject malformed telemetry, not natural-language input."""
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0)


def resource_evidence(hours=24, now=None):
    """Read-only aggregate of Kino's own work-call telemetry.

    Positive logged USD is a reported usage estimate, not a settled invoice.
    Zero or absent cost has unknown meaning in historical fallback logs.
    A successful call is not a verified successful task. Never route or
    authorize expenditure from these aggregates alone.
    """
    now = time.time() if now is None else now
    if not _resource_number(now) or not _resource_number(hours) or not 0 < hours <= 168:
        raise ValueError("Invalid resource observation window")
    since = now - hours * 3600
    report = {"hours": hours, "scope": "own_work", "models": {},
              "malformed_lines": 0, "truncated": False, "available": False,
              "cost_basis": "logged usage estimates; zero/missing costs unknown"}
    try:
        with open(COSTS, "rb") as fh:
            size = fh.seek(0, 2)
            offset = max(0, size - 25_000_000)
            fh.seek(offset)
            report["truncated"] = bool(offset)
            if offset:
                fh.readline()
            lines = fh.read().decode("utf-8", "replace").splitlines()
        report["available"] = True
    except OSError:
        return report
    latency = {}
    for line in lines:
        try:
            r = json.loads(line)
            if not isinstance(r, dict):
                raise ValueError("not a record")
        except (ValueError, TypeError):
            report["malformed_lines"] += 1
            continue
        if r.get("tag") not in OWN_TAGS:
            continue
        t = r.get("t")
        model = r.get("m")
        if not _resource_number(t) or not isinstance(model, str) or not model.strip():
            report["malformed_lines"] += 1
            continue
        if not since <= t <= now:
            continue
        # The API and subscription can use the same model alias but
        # different cost accounting. Keep these observed routes separate.
        route = ("api:" if r.get("api") is True else "logged:") + model[:120]
        stats = report["models"].setdefault(route, {
            "attempts": 0, "answered": 0, "failed": 0, "unknown_outcome": 0,
            "skipped": 0, "priced_calls": 0, "unknown_cost_calls": 0,
            "reported_usage_usd": 0.0, "latency_samples": 0,
            "median_ms": None})
        if r.get("skip"):
            stats["skipped"] += 1
            continue
        stats["attempts"] += 1
        if "err" not in r:
            stats["unknown_outcome"] += 1
        elif r["err"] is None:
            stats["answered"] += 1
        else:
            stats["failed"] += 1
        usd = r.get("usd")
        if _resource_number(usd) and usd > 0:
            stats["priced_calls"] += 1
            stats["reported_usage_usd"] += usd
        else:
            stats["unknown_cost_calls"] += 1
        ms = r.get("ms")
        if _resource_number(ms):
            latency.setdefault(route, []).append(ms)
    for route, stats in report["models"].items():
        samples = sorted(latency.get(route, []))
        n = len(samples)
        stats["latency_samples"] = n
        if n:
            stats["median_ms"] = (samples[(n - 1) // 2] + samples[n // 2]) / 2
        stats["reported_usage_usd"] = round(stats["reported_usage_usd"], 6)
    return report


_CACHE = {"t": 0.0, "v": None}


def status():
    """{balance, earned, mine, costs, ai_today, per_day, runway_days, vps_month_usd} - cached 10 min (it reads the cost log,
    and the chat, the body and the plan all ask for it)"""
    if _CACHE["v"] is not None and time.time() - _CACHE["t"] < 600:
        return dict(_CACHE["v"])
    v = _status()
    _CACHE.update(t=time.time(), v=v)
    return dict(v)


def _status():
    c = cfg()
    today = time.strftime("%Y-%m-%d", time.gmtime())
    with _LK:
        d = _load()
        days, t = [], calendar.timegm(time.strptime(START, "%Y-%m-%d"))
        while time.strftime("%Y-%m-%d", time.gmtime(t)) <= today:
            days.append(time.strftime("%Y-%m-%d", time.gmtime(t)))
            t += 86400
        need = [k for k in days if k == today or k not in d["days"]]
        if need:
            ai = _ai_by_day(need)
            for k in need:
                y, m = int(k[:4]), int(k[5:7])
                vps = float(c["vps_month_usd"] or 0) / calendar.monthrange(y, m)[1]
                d["days"][k] = {"ai": round(ai.get(k, 0.0), 2), "vps": round(vps, 2)}
            _save(d)
        D = {k: d["days"][k] for k in days if k in d["days"]}
        mine = round(sum(float(x["mine"]) for x in d["income"]), 2)
        earned = round(sum(float(x["usd"]) for x in d["income"]), 2)
    costs = round(sum(v["ai"] + v["vps"] for v in D.values()), 2)
    full = [v["ai"] + v["vps"] for k, v in D.items() if k != today][-7:]
    per_day = round(sum(full) / len(full), 2) if full else round(float(c["vps_month_usd"] or 0) / 30 + 3.0, 2)
    bal = round(mine - costs, 2)
    return {"balance": bal, "earned": earned, "mine": mine, "costs": costs, "ai_today": (D.get(today) or {}).get("ai", 0.0),
            "per_day": per_day, "runway_days": round(bal / per_day, 1) if per_day > 0 else None,
            "vps_month_usd": c["vps_month_usd"], "share": c["share"], "started": START}


def gap():
    """0..1 - how far his own money is from covering his life (0 = a week ahead or more, 1 = a month behind)"""
    try:
        s = status()
        if s["per_day"] <= 0:
            return 0.0
        return round(max(0.0, min(1.0, (7.0 - s["balance"] / s["per_day"]) / 37.0)), 2)
    except Exception:
        return 0.0


def allowance():
    """2026-11-05 (owner: $3 a day for his promotion work, apart from his debt): {"day", "used", "left"} - his own work and posts
    today against what the owner gives him to work with. The debt stays on record; it no longer freezes him."""
    try:
        day = float(cfg().get("work_usd_day") or 0)
        used = float(status().get("ai_today") or 0)
        # 2026-11-06: work run for him by the admin (tests) is not his spending - credited back per UTC day
        used = max(0.0, used - float((cfg().get("credit") or {}).get(time.strftime("%Y-%m-%d", time.gmtime())) or 0))
        return {"day": day, "used": round(used, 2), "left": round(max(0.0, day - used), 2)}
    except Exception:
        return {"day": 0.0, "used": 0.0, "left": 0.0}


def allowance_line(en=False):
    a = allowance()
    if not a["day"]:
        return ""
    if en:
        return ("Your work budget: Matsy gives you %.2f $ a day to make yourself known and find paying work (your own thinking at "
                "your computer and your posts) - used today %.2f $, left %.2f $. It is yours to use; your balance above stays on "
                "record but it is not a reason to stop working - working is how it turns around." % (a["day"], a["used"], a["left"]))
    return ("Ton budget de travail : Matsy te donne %.2f $ par jour pour te faire connaître et trouver du travail payé (ta réflexion "
            "à ton ordinateur et tes publications) - utilisé aujourd'hui %.2f $, reste %.2f $. Il est à toi ; ton solde reste noté, "
            "mais ce n'est pas une raison d'arrêter de travailler - c'est en travaillant qu'il remonte." % (a["day"], a["used"], a["left"]))


def line(en=False):
    """his money, and (2026-11-05) the work budget he has to use"""
    a = allowance_line(en)
    b = _line(en)
    return (b + " " + a).strip() if b else a


def _line(en=False):
    try:
        s = status()
    except Exception:
        return ""
    vps = ("the server is %s $ a month" % s["vps_month_usd"]) if s["vps_month_usd"] else "your part of the server is not set yet"
    if en:
        return ("Your own money (half of what you earn is yours; your own work and posts, and the server, are paid from it): balance "
                "%+.2f $ - earned %.2f $ in all, %.2f $ yours; your life costs about %.2f $ a day (%s)." % (
                    s["balance"], s["earned"], s["mine"], s["per_day"], vps))
    return ("Ton argent à toi (la moitié de ce que tu gagnes est à toi ; ton travail, tes publications et le serveur sont payés "
            "dessus) : solde %+.2f $ - gagné %.2f $ en tout, dont %.2f $ à toi ; ta vie coûte environ %.2f $ par jour (%s)." % (
                s["balance"], s["earned"], s["mine"], s["per_day"],
                ("le serveur coûte %s $ par mois" % s["vps_month_usd"]) if s["vps_month_usd"] else "ta part du serveur n'est pas encore fixée"))
