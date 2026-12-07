"""owl_plans.py - the plans (owner 2026-10-27: "Kino part of the product on any package; get people attached from day one").

One place for what each plan gives, what it costs and what a member has used. The server asks:
    plan_of(user, ent, now)        -> "owner" | "premium" | "pro" | "essentiel" | "decouverte_trial" | "decouverte"
    info(plan)                     -> PLAN_INFO row (label, price, Kino replies a day, robot tests a month, call minutes, ...)
    kino_left(uid, plan)           -> Kino replies left today (None = unlimited)
    note_reply(uid) / note_test(uid)
    tests_left(uid, plan)          -> robot tests left this month (None = unlimited)
Entitlement keys (owl_entitlements.json, unchanged): manual_until = Essentiel (was "Signal"), strategy_until = Pro (was
"Stratégie"), premium_until = Premium (new), family = Automatique (invitation; Kino at the Pro level).
Découverte = every registered member with no running paid plan: Kino FULL for TRIAL_DAYS from the account's start, then
light. Nothing is cut when a paid plan ends - the member falls back to Découverte; memory and conversations stay.
"""
import json
import os
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
USAGE = os.path.join(HERE, "robots", "plan_usage.json")
TRIAL_DAYS = 7                       # 2026-11-01 (owner: plans that never lose money): was 14
_LOCK = threading.Lock()

# price: USD per 30 days (NOWPayments invoices are in USD, like every page of the app)
# 2026-11-01 (owner: "only if the business is not making me lose money"): paid plans count Kino's replies per MONTH ("month"),
# sized so a member who uses all of them still leaves a margin (measured: ~0.11 $ a message on Sonnet, ~0.02-0.03 on the small
# model the plans below Premium use once the owner's blind lean test passed). Free tiers keep a small daily allowance.
# Bought message packs ("extra") come on top of the month and do not expire.
# 2026-11-04 (owner: "both" - cut the cost AND price it in): "auto_h" = hours a month Kino may trade on his own for the member.
# Watching a chart is his most expensive work (measured ~1.3 $ an hour after the 11-04 cuts, ~2.5-3 $ before), so it is sized
# per plan to leave a margin: 0 below Pro (1 h to try it during the trial), 10 h on Pro, 40 h on Premium, the owner unlimited.
# 2026-11-04 (owner: "our custom chart behind a pay wall ... maybe this way it won't take days for backtesting"): "custom_chart" =
# the silence filter, the pullback chart, the higher charts and the structure drawn on them (Pro, Premium); below, plain candles.
# "custom_tests" = robot tests a month that use the pullback chart (its states are the slow part of a test: ~50 ms a bar).
# 2026-11-07 (owner: Kino Chat / Telegram calls): free plans get 5 call minutes a month (~0.25 $ each).
PLAN_INFO = {
    # 2026-12-07 MONETISATION V2 (owner: "Don't sell access to Kino. Sell what Kino can accomplish."): ONE universal account.
    # Every feature is ON for everyone (no membership gate); the numbers below are only fair-use quantities sized on cost
    # (experimental, to be re-sized on measured costs - kino_economy). 30 replies a day; past them the chat moves to the
    # economical model while the budget allows (owl_app_server _fair_use), it never forces a purchase. The key stays
    # "decouverte" so old records keep working; "decouverte_trial" is the same thing (no trial any more).
    "decouverte":       {"label": "Kino", "label_en": "Kino", "usd": 0, "replies": 30, "tests": 5, "voice": 5,
                         "markets": True, "background": True, "auto_h": 1, "custom_chart": True, "custom_tests": 2},
    "decouverte_trial": {"label": "Kino", "label_en": "Kino", "usd": 0, "replies": 30, "tests": 5, "voice": 5,
                         "markets": True, "background": True, "auto_h": 1, "custom_chart": True, "custom_tests": 2},
    "essentiel":        {"label": "Essentiel", "label_en": "Essential", "usd": 19, "replies": None, "month": 400, "tests": 5, "voice": 5,
                         "markets": True, "background": True, "auto_h": 1, "custom_chart": True, "custom_tests": 2},   # 12-07: never below the free account
    "pro":              {"label": "Pro", "label_en": "Pro", "usd": 49, "replies": None, "month": 1200, "tests": None, "voice": 30,
                         "markets": True, "background": True, "auto_h": 10, "custom_chart": True, "custom_tests": 10},
    "premium":          {"label": "Premium", "label_en": "Premium", "usd": 119, "replies": None, "month": 600, "tests": None, "voice": 60,
                         "markets": True, "background": True, "own_broker": True, "auto_h": 40, "custom_chart": True, "custom_tests": 40},
    "owner":            {"label": "Propriétaire", "label_en": "Owner", "usd": 0, "replies": None, "tests": None, "voice": None,
                         "markets": True, "background": True, "auto_h": None, "custom_chart": True, "custom_tests": None},
}
ORDER = ("decouverte", "decouverte_trial", "essentiel", "pro", "premium", "owner")
# 2026-12-07 V2: no plan and no pack is SOLD any more (SOLD empty). The paid entries stay only so a member who already paid keeps
# exactly what they bought until it ends, and an invoice paid before the switch is still credited (PACK).
SOLD = ()
LEGACY_PAID = ("essentiel", "pro", "premium")
PACK = {"msgs-300": {"usd": 9, "n": 300}}       # legacy: credited if an old invoice is paid, never offered


def _start(user):
    """when the account began (the trial counts from here)"""
    u = user or {}
    for k in ("created", "pending_since"):
        try:
            if u.get(k):
                return float(u[k])
        except Exception:
            pass
    try:
        from datetime import datetime
        return datetime.fromisoformat(str(u.get("era_start")).replace("Z", "+00:00")).timestamp()
    except Exception:
        return 0.0


def trial_end(user):
    s = _start(user)
    return s + TRIAL_DAYS * 86400 if s else 0.0


def plan_of(user, e, now=None, owner=False, family=False):
    """the plan running now. e = the member's entitlement record; owner / family = what the server already knows"""
    now = now or time.time()
    if owner:
        return "owner"
    e = e or {}
    if float(e.get("premium_until") or 0) > now:
        return "premium"
    if float(e.get("strategy_until") or 0) > now or family:
        return "pro"
    if float(e.get("manual_until") or 0) > now:
        return "essentiel"
    return "decouverte"                   # 2026-12-07 V2: one universal account (no trial tier any more)


def info(plan):
    return PLAN_INFO.get(plan) or PLAN_INFO["decouverte"]


def rank(plan):
    return ORDER.index(plan) if plan in ORDER else 0


# ---------------------------------------------------------------- usage (per member, per day / per month)
def _load():
    try:
        return json.load(open(USAGE, encoding="utf-8"))
    except Exception:
        return {}


def _save(d):
    tmp = USAGE + ".%d.tmp" % threading.get_ident()
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f)
    for _ in range(5):
        try:
            os.replace(tmp, USAGE)
            return
        except PermissionError:
            time.sleep(0.1)
    os.replace(tmp, USAGE)


def _day(tz_off_min=0, now=None):
    return time.strftime("%Y-%m-%d", time.gmtime((now or time.time()) - int(tz_off_min or 0) * 60))


def _month(now=None):
    return time.strftime("%Y-%m", time.gmtime(now or time.time()))


def auto_used_h(uid):
    """hours Kino traded on his own for this member this month"""
    return float(((_load().get(uid) or {}).get("auto") or {}).get(_month(), 0)) / 3600.0


def note_auto(uid, seconds):
    with _LOCK:
        d = _load()
        r = d.setdefault(uid, {})
        a = r.setdefault("auto", {})
        a[_month()] = float(a.get(_month(), 0)) + float(seconds)
        _save(d)


def auto_left_h(uid, plan):
    """hours of auto-trading left this month (None = unlimited)"""
    cap = info(plan).get("auto_h")
    if cap is None:
        return None
    return max(0.0, float(cap) - auto_used_h(uid))


def custom_tests_used(uid):
    return int(((_load().get(uid) or {}).get("ctests") or {}).get(_month(), 0))


def note_custom_test(uid):
    with _LOCK:
        d = _load()
        T = d.setdefault(uid, {}).setdefault("ctests", {})
        T[_month()] = int(T.get(_month(), 0)) + 1
        for old in sorted(T)[:-3]:
            T.pop(old, None)
        _save(d)


def custom_tests_left(uid, plan):
    """robot tests on the pullback chart left this month (None = unlimited)"""
    cap = info(plan).get("custom_tests")
    if cap is None:
        return None
    return max(0, int(cap) - custom_tests_used(uid))


def replies_today(uid, tz_off_min=0):
    r = _load().get(uid) or {}
    return int((r.get("days") or {}).get(_day(tz_off_min), 0))


def replies_month(uid):
    return int(((_load().get(uid) or {}).get("months") or {}).get(_month(), 0))


def extra(uid):
    return int((_load().get(uid) or {}).get("extra") or 0)


def add_extra(uid, n):
    """a message pack bought: n replies on top of the month, never expiring"""
    with _LOCK:
        d = _load()
        r = d.setdefault(uid, {})
        r["extra"] = int(r.get("extra") or 0) + int(n)
        _save(d)
        return r["extra"]


def note_reply(uid, tz_off_min=0, plan=None):
    """one member message answered by Kino (counted when it is sent) - per day, per month, and from a pack once the month's
    allowance is used up"""
    with _LOCK:
        d = _load()
        r = d.setdefault(uid, {})
        D = r.setdefault("days", {})
        k = _day(tz_off_min)
        dcap = info(plan).get("replies") if plan and info(plan).get("month") is None else None
        if dcap is not None and int(D.get(k, 0)) >= int(dcap) and int(r.get("extra") or 0) > 0:
            r["extra"] = int(r["extra"]) - 1         # 2026-11-08: past the daily allowance, a gift/pack message is spent (once)
        D[k] = int(D.get(k, 0)) + 1
        for old in sorted(D)[:-8]:
            D.pop(old, None)
        M = r.setdefault("months", {})
        mk = _month()
        cap = info(plan).get("month") if plan else None
        if cap is not None and int(M.get(mk, 0)) >= int(cap) and int(r.get("extra") or 0) > 0:
            r["extra"] = int(r["extra"]) - 1
        else:
            M[mk] = int(M.get(mk, 0)) + 1
        for old in sorted(M)[:-3]:
            M.pop(old, None)
        _save(d)
        return D[k]


def overflow_today(uid, tz_off_min=0):
    """2026-12-07 V2: replies answered today past the free ones, on the economical model (kino_economy.overflow_ok)"""
    return int(((_load().get(uid) or {}).get("over") or {}).get(_day(tz_off_min), 0))


def note_overflow(uid, tz_off_min=0):
    with _LOCK:
        d = _load()
        O = d.setdefault(uid, {}).setdefault("over", {})
        k = _day(tz_off_min)
        O[k] = int(O.get(k, 0)) + 1
        for old in sorted(O)[:-8]:
            O.pop(old, None)
        _save(d)
        return O[k]


def media_today(uid, tz_off_min=0):
    """2026-12-07 V2: images / documents sent today - not replies (owner); only a technical daily limit"""
    return int(((_load().get(uid) or {}).get("media") or {}).get(_day(tz_off_min), 0))


def note_media(uid, tz_off_min=0):
    with _LOCK:
        d = _load()
        O = d.setdefault(uid, {}).setdefault("media", {})
        k = _day(tz_off_min)
        O[k] = int(O.get(k, 0)) + 1
        for old in sorted(O)[:-8]:
            O.pop(old, None)
        _save(d)
        return O[k]


def kino_left(uid, plan, tz_off_min=0):
    I = info(plan)
    if I.get("month") is not None:
        return max(0, int(I["month"]) - replies_month(uid)) + extra(uid)
    cap = I.get("replies")
    if cap is None:
        return None
    return max(0, int(cap) - replies_today(uid, tz_off_min)) + extra(uid)


def tests_this_month(uid):
    return int(((_load().get(uid) or {}).get("tests") or {}).get(_month(), 0))


def note_test(uid):
    with _LOCK:
        d = _load()
        r = d.setdefault(uid, {})
        T = r.setdefault("tests", {})
        k = _month()
        T[k] = int(T.get(k, 0)) + 1
        for old in sorted(T)[:-3]:
            T.pop(old, None)
        _save(d)
        return T[k]


def tests_left(uid, plan):
    cap = info(plan).get("tests")
    if cap is None:
        return None
    return max(0, int(cap) - tests_this_month(uid))


def describe(plan, uid=None, tz_off_min=0, user=None, lang="fr"):
    """2026-12-07 MONETISATION V2: one plain sentence for Kino's facts - no plan (one account for all), what is left of today's
    talk. Never a sales line."""
    if plan == "owner" or not uid:
        return ""
    kl = kino_left(uid, plan, tz_off_min) or 0
    try:
        import sys as _s
        _s.path.insert(0, os.path.join(HERE, "robots")) if os.path.join(HERE, "robots") not in _s.path else None
        import kino_economy as _KE
        room = max(0, int(_KE.cfg()["overflow_replies_person_day"]) - overflow_today(uid, tz_off_min))
    except Exception:
        room = 0
    if lang == "en":
        return ("Talking with you is free for everyone (no subscription; work is hired apart). Today: %d standard replies left, "
                "then about %d more on a lighter model" % (kl, room))
    return ("Parler avec toi est gratuit pour tout le monde (pas d'abonnement ; le travail se paie à part). Aujourd'hui : encore "
            "%d réponses normales, puis environ %d sur un modèle plus léger" % (kl, room))


def total_room(uid, plan, tz_off_min=0):
    """replies he can still answer today, free + economical (the global budget may end it sooner)"""
    try:
        import kino_economy as _KE
        room = max(0, int(_KE.cfg()["overflow_replies_person_day"]) - overflow_today(uid, tz_off_min))
    except Exception:
        room = 0
    return (kino_left(uid, plan, tz_off_min) or 0) + room


if __name__ == "__main__":
    import tempfile
    USAGE = os.path.join(tempfile.mkdtemp(), "u.json")
    now = time.time()
    u_new = {"created": now - 86400}
    u_old = {"created": now - 30 * 86400}
    # 2026-12-07 V2: one universal account - everyone is the same "decouverte" record (30 free replies); the owner stays owner
    assert plan_of(u_new, {}) == "decouverte"
    assert plan_of(u_old, {}) == "decouverte"
    assert plan_of(u_old, {"premium_until": now + 100}) == "premium"     # a paid legacy entitlement is kept until it ends
    assert plan_of(u_old, {}, owner=True) == "owner"
    assert kino_left("x", "decouverte") == 30
    assert kino_left("x", "essentiel") == 400
    for _ in range(400):
        note_reply("y", 0, "essentiel")
    assert kino_left("y", "essentiel") == 0
    add_extra("y", 300)
    assert kino_left("y", "essentiel") == 300
    note_reply("y", 0, "essentiel")
    assert kino_left("y", "essentiel") == 299
    for _ in range(3):
        note_reply("x")
    assert kino_left("x", "decouverte") == 27 and kino_left("x", "owner") is None
    note_test("x")
    assert tests_left("x", "decouverte") == 4 and tests_left("x", "pro") is None
    assert custom_tests_left("x", "essentiel") == 2 and custom_tests_left("x", "owner") is None
    note_custom_test("x")
    assert custom_tests_left("x", "pro") == 9
    assert overflow_today("x") == 0 and note_overflow("x") == 1 and overflow_today("x") == 1
    assert note_media("x") == 1 and media_today("x") == 1 and kino_left("x", "decouverte") == 27   # media never a reply
    print(describe("decouverte", "x", user=u_new))
    print("ok")
