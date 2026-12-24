"""kino_missions.py (2026-11-08, owner: "Kino s'en occupe - users come to Kino because he is known for taking care of almost any
matter; he never limits himself, he always finds a way").

A MISSION = something Kino does FOR a person over time, in the world: contact businesses, chase an answer, post a letter, send
a helper, watch the job offers / flats / appointment slots every day... It is opened by a paid job (kino_pay ON_PAID / a
pay-after job) or by Kino himself from the chat (#mission), carried out in his work sessions (kino_work: due() calls him when
one is due, action "mission"), and every report he writes for the person lands in their chat with a push (OUTBOX, drained by
the app every 30 s).

Store robots/kino_missions.json {"missions": [...]}:
  {id, uid, cid, name, lang, what, ref, eur, paid, status open|working|waiting|watching|done|stuck|cancelled, t, next_t,
   repeat_h, log:[{t, kind note|tell|status, text}]}
"""
import io
import json
import os
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_missions.json")
OUTBOX = os.path.join(HERE, "kino_missions_out.json")
_LK = __import__("kino_state").xlock("kino_missions")   # 2026-11-22: re-entrant - remember_options() inside the outbox lock deadlocked every report with cards (since 15/11)
OPEN = ("open", "working", "waiting", "watching")
MAX_OPEN_PER_PERSON = 8          # 2026-12-07 V2: a TECHNICAL workload limit on jobs active at once (idle ones do not count)
IDLE_RELEASE_S = 48 * 3600       # a job waiting on the person with no move for 48 h releases its place (resumes when they speak)
REVISIONS_INCLUDED = 3           # 2026-12-07 V2: agreed revisions of a PAID job are in its price (owner: "included in the mission price")
REVISION_DAYS = 30               # ... asked within 30 days of delivery


def _load():
    # 12-12: a read at the instant another process swaps the file in (os.replace) can fail on Windows ("Permission denied",
    # or a half-seen file). It answered "no jobs" - one reader then marked a word "its job is gone". Now a failed read is
    # retried (~1 s); only a missing file, or a store still unreadable after that, reads as empty.
    for _i in range(12):
        try:
            with open(STORE, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return {"missions": []}
        except Exception:
            time.sleep(0.02 * (_i + 1))
    return {"missions": []}


def _save(d):
    tmp = STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as _f:    # closed before the rename (an open handle = "Access is denied")
        json.dump(d, _f, ensure_ascii=False, indent=1)
    for _i in range(24):                 # 2026-12-07: Windows can hold the file a moment (scanner, a reader) - retry, never lose a write
        try:                             # 12-11: 8 tries (1.8 s) were not enough once (catalogue run, a reader held it) - now ~9 s
            os.replace(tmp, STORE)
            return
        except PermissionError:
            time.sleep(min(0.05 * (_i + 1), 0.5))
    os.replace(tmp, STORE)


def _mut(fn):
    with _LK:
        d = _load()
        r = fn(d)
        _save(d)
        return r


def _alike(a, b, bar):
    """do the two texts ask or say the same thing - by meaning, any language (2026-12-08: kino_recall, no shared-word
    count); no answer from the embedding = no"""
    try:
        return __import__("kino_recall").same(a, b, bar=bar, timeout=4.0)
    except Exception:
        return False


def join_or_create(uid, cid, what, **kw):
    """2026-12-16 (owner pt 1: "job creation coordinated at every entry point"): an entry point that opened a job straight
    (a search still wanted after the chat's last look) now asks the same project judge admit() asks first: the same open,
    unpaid job of this chat takes the request as a note (one job, one result); otherwise a new job, as before. Paid jobs and
    widened scope keep their own path (admit / their yes). A refused judge call -> create() (it still merges near-copies)."""
    info = {}
    try:
        same = which_job(uid, cid, what, info=info)
    except Exception:
        same = None
    m0 = get(same) if same else None
    if m0 and m0.get("status") in OPEN and not m0.get("paid") and not m0.get("ref") and not str(info.get("widens") or "").strip():
        update(same, note="New request in the chat, same project: " + " ".join(str(what).split())[:900], status="open", next_h=0)
        wake(same)
        return same
    return create(uid, cid, what, **kw)

def create(uid, cid, what, name="", lang="fr", ref="", eur=0.0, paid=False, repeat_h=None, budget=0.0, est=None, pre=None, quick=False):
    """budget (12/11) = the part of a paid job the client prepaid for others (provider, helper, item) - Kino may spend up to it
    quick (2026-12-09 quick lane): a small, clear job read as ready now - marked for the quick lane at birth; it does not wait
    behind the workload limit, but a person never has more than one quick job at a time (checked here, under the lock)
    est (2026-12-09, owner: capacity by the job's real nature): the estimate admit() already made and checked; without one
    (a paid card, a promise turned job) it is made in the background and the room reserved from it"""
    what = " ".join(str(what or "").split())[:600]
    if not what or not uid or not cid:
        return None
    took = {}                                  # 12-09 review #3: the pre-check hold this job takes over (precheck / precheck_bind)

    def f(d):
        M = d["missions"]
        if ref and any(m.get("ref") == ref for m in M):
            return next(m["id"] for m in M if m.get("ref") == ref)
        # 2026-11-08 (owner's screenshot: two reports for one job): the price card and his "#travail" in the SAME reply opened
        # two missions. A mission for the same person opened in the last 3 minutes is the same work - merge into it.
        # 2026-12-07 V2b (owner point 3: "two requests from the same chat are not necessarily related"): by time alone only a
        # PAID card landing on the job just opened from the same reply merges; two different asks minutes apart stay two jobs
        # (kino_missions.admit already asked the project judge before creating)
        _same = next((m for m in reversed(M) if ref and m["uid"] == uid and m["cid"] == cid and m["status"] in OPEN
                      and time.time() - m["t"] < 180 and not m.get("ref")), None)
        # 2026-11-12 (a member chat): the same "find the two replies, word for word" was opened 4 min apart (outside the 3-min
        # merge), both waited 3.5 h for a work session and BOTH delivered. An open, unpaid mission in this chat asking the
        # same thing (most of its words) is that mission, whatever its age.
        if _same is None and not ref:
            _same = next((m for m in reversed(M) if m["uid"] == uid and m["cid"] == cid and m["status"] in OPEN
                          and not m.get("ref") and _alike(what, m["what"], 0.70)), None)
        if _same is not None:
            if ref:
                _same.update(ref=ref, eur=float(eur or 0), paid=bool(paid), budget_eur=float(budget or 0))
            if what not in _same["what"]:
                _same["what"] = (_same["what"] + " | " + what)[:900]
            return _same["id"]
        _q = bool(quick) and not any(m["uid"] == uid and _quick_live(m) for m in M)
        if sum(1 for m in M if m["uid"] == uid and active(m)) >= MAX_OPEN_PER_PERSON and not _q:
            return None
        mid = "m" + os.urandom(4).hex()
        M.append({"id": mid, "uid": uid, "cid": cid, "name": str(name)[:60], "lang": lang, "what": what, "ref": ref,
                  "eur": float(eur or 0), "paid": bool(paid), "status": "open", "t": time.time(), "next_t": time.time(),
                  "repeat_h": float(repeat_h) if repeat_h else None, "log": [], "budget_eur": float(budget or 0)})
        if _q:
            M[-1]["quick"] = {"t": time.time(), "by": "estimate", "tries": 0}
        pk = (est or {}).get("fit", {}).get("pre") if isinstance((est or {}).get("fit"), dict) else None
        p = _pre_take(d, pre=pre or pk, ref=ref) if (pre or pk or ref) else None
        e2 = est
        if p:
            took.update(key=p["key"])
            if not e2 and p.get("est"):
                e2 = dict(p["est"])
                if str(e2.get("deadline_basis") or "").startswith("default"):     # a card paid later: its default from now
                    e2["deadline"] = round(float(e2["deadline"]) + max(0.0, time.time() - float(p.get("t") or time.time())))
        if e2:
            M[-1]["cap"] = dict(e2)
        d["missions"] = M[-500:]
        return mid
    mid = _mut(f)
    if mid and took.get("key") and _guard_ok():
        try:
            import kino_spend_guard as _Gp
            _Gp.mission_rename("pre_" + took["key"], mid, expires=None)
        except Exception:
            pass
        est = est or (get(mid) or {}).get("cap")
    if mid:
        threading.Thread(target=_name_it, args=(mid, what, lang), daemon=True).start()
        if est and (get(mid) or {}).get("cap"):
            _reserve(mid)                  # no model call: done before the caller says yes
        else:
            threading.Thread(target=_reserve, args=(mid,), daemon=True).start()
    return mid


def _guard_ok():
    """the live reservations are touched only by the live job store - a test's temp store may reach a guard whose own files
    were moved to a temp folder too, never the live one"""
    # 2026-12-10 (watch: 25 holds of missions that exist nowhere, ~100 USD of the mission room): a test that moved HERE to its
    # temp folder (test_quick_lane: M.HERE = tmp) passed this check and reserved in the LIVE guard. The live place is where
    # this file really is - never the patchable HERE.
    _home = os.path.dirname(os.path.abspath(__file__))
    if os.path.normcase(os.path.abspath(STORE)) == os.path.normcase(os.path.join(_home, "kino_missions.json")):
        return True
    try:
        import kino_spend_guard as _G
        return os.path.normcase(os.path.abspath(_G._f("RES_FILE"))) != os.path.normcase(os.path.join(_home, "kino_reservations.json"))
    except Exception:
        return False


def _reserve(mid, by=None):
    """2026-12-09 (owner #2): each accepted mission holds its own room - execution + verification + dependencies + recovery -
    until its REAL deadline; nobody else may use it. The numbers are the job's own estimate (estimate(): its kind, complexity,
    dependencies, verification), not a generic sitting. Shadow while capacity_mode is not "on" (recorded, never blocks)."""
    if by:
        _mut(lambda d: [x.__setitem__("by", min(float(x.get("by") or 9e18), float(by))) for x in d["missions"] if x["id"] == mid])
    try:
        return _replan(mid)
    except Exception:
        return None


def _release(mid, why):
    if not _guard_ok():
        return
    try:
        import kino_spend_guard as _G
        _G.mission_release(mid, why)
    except Exception:
        pass


# ------------------------------------------------------------------ 2026-12-09 MISSION CAPACITY (owner: "a five-minute research
# task, a website development project and a complicated software integration must not receive the same capacity allocation";
# "use the mission's real deadline"; "reservations must be enforceable BEFORE Kino commits"; "recalculate as work progresses").
# One cheap model reading says what KIND of job it is (meaning, any language - never word lists); the numbers come from what
# finished jobs of that kind really took (their own count of desk steps, kept by progress()), and until 3 of a kind are
# finished, from the table below - MEASURED 12-09 on kino_work.log: every missions sitting from START CLIENT MISSIONS to its
# DONE line, its steps split over the job ids named in it (63 jobs, 19 finished):
#   quick        weather 2, tie-knot tutorial 7, eclipse video 7, shop count 7, Bluesky replies 6-7  -> 8
#   research     trains 10, flights 10, group dinner 19, tower photo 30, shops to revive 47           -> 20
#   creative     Taco Loco poster 6, bottle drawing 22, self-portrait 36, labels 56, two bottles 58   -> 40
#   website      site name 23, logo+colours 38, photos 81, gallery 91 / 170                            -> 60
#   outreach     washing-machine repairers 60, toy lot sale 66, washing machine delivered 209          -> 60
#   integration  food-truck location study 117, XAUUSD hourly spread study 242                          -> 120
#   watch        one round of a recurring watch (job offers: 78-80 over 7-14 rounds ~ 6-11 a round)   -> 15 a round
# verify = the independent look + corrections (kino_commit.VERIFY_STEPS = 2 is one look and one fix; a design or a site gets
# two rounds). deadline = what the PERSON asked, else the time he gave (promised_by), else this kind's default, stated here.
KINDS = ("quick", "research", "creative", "website", "outreach", "integration", "watch")
KIND_TABLE = {                    # kind: (desk steps for the whole job, verification steps, default deadline in hours)
    "quick": (8, 1, 4), "research": (20, 2, 24), "creative": (40, 4, 48), "website": (60, 4, 72),
    "outreach": (60, 2, 72), "integration": (120, 6, 168), "watch": (15, 1, 24)}
UNKNOWN_EST = (60, 4, 72)         # the reading failed: a conservative LARGE job (more room held, never a refusal)
DEP_STEPS = 3                     # each outside dependency (a reply, a helper, a supplier): a look, a reminder, reading it
RECOVERY = 0.3                    # = kino_commit.RECOVERY - 1 (measured retry share)
GROW = 0.8                        # done steps past this share of the plan with the job still open -> the plan grows
ESTIMATE_SYSTEM = """You size a job an AI assistant will do for a person (any field, any language). Read the request and say:
kind - ONE of: quick (one lookup, one answer, one short message or document), research (find and compare options,
several sources), creative (an image, a design, a text with drafts), website (build or change a website or online page),
outreach (contact businesses or people, negotiate, wait for their replies), integration (software, data, automation,
several systems together, a technical study), watch (look again every day / repeatedly);
complexity 0-1 (0 = the obvious way, 1 = unknown way, costly mistakes); deps = how many outside parties or replies the job
waits on (0 if none); verify = light | normal | strict (strict = money, publishing, something hard to undo);
deadline_h = hours from NOW until the time the PERSON asked for, ONLY if they stated a date, a time or "today"/"tonight"/
"tomorrow" (null if they did not); urgent = true if they said it is urgent without a time;
ready_now = true only if it can be done and finished in a few minutes of work, right now: small and clear, everything needed
is already known or already made, no question to ask anyone and no outside reply to wait for (e.g. change a word or a price
in something that exists, publish or re-send a version that is ready, redraw one small image, a short lookup, a go-ahead to
do or publish what was already prepared) - false for anything larger, unclear, or that waits on someone.
JSON only: {"kind": "...", "complexity": 0.0, "deps": 0, "verify": "normal", "deadline_h": null, "urgent": false, "ready_now": false, "why": "few words"}"""
_HIST = {"t": 0.0, "by": {}}
_OFFERS = {}                      # (uid, cid) -> the later time offered for an ask that did not fit (their yes brings it back)


def _cap_log(line):
    try:
        with io.open(os.path.join(HERE, "kino_missions.log"), "a", encoding="utf-8") as f:
            f.write("%s CAPACITY %s\n" % (time.strftime("%m-%d %H:%M:%S"), str(line)[:600]))
    except Exception:
        pass


def _kind_history():
    """the median desk steps of FINISHED jobs of each kind (their own count, kept by progress()) - 3 or more of a kind"""
    if time.time() - _HIST["t"] > 3600:
        by = {}
        for m in _load()["missions"][-300:]:
            c = m.get("cap") or {}
            if m.get("status") == "done" and c.get("kind") in KIND_TABLE and float(c.get("done_steps") or 0) >= 1:
                by.setdefault(c["kind"], []).append(float(c["done_steps"]))
        _HIST.update(t=time.time(), by={k: sorted(v[-20:])[len(v[-20:]) // 2] for k, v in by.items() if len(v) >= 3})
    return _HIST["by"]


def estimate(what, kind=None, ask=None, paid=False, deadline=None, now=None):
    """-> {kind, steps, verify_steps, deps, deadline (epoch s), deadline_basis, basis, c, read}. ONE cheap model reading (kind,
    complexity, dependencies, verification, the person's own deadline); numbers from measured history of that kind, else
    KIND_TABLE. deadline (a time already given, e.g. a promise's due) wins over everything. Model down -> UNKNOWN_EST."""
    now = now or time.time()
    j = None
    try:
        if ask is None:
            import robot_warm as W
            def _estimate_read(s, u):            # named: the spend guard books this reading to the conversation (talk lane)
                return W.ask_json(s, u, models=("haiku",), timeout=30, log=os.path.join(HERE, "kino_missions.log"), warm=False)
            ask = _estimate_read
        j = ask(ESTIMATE_SYSTEM, "NOW: %s UTC\nTHE REQUEST: %s" % (time.strftime("%A %d %B %Y %H:%M", time.gmtime(now)), str(what)[:800]))
        if not isinstance(j, dict):
            j = None
    except Exception:
        j = None
    k = kind if kind in KIND_TABLE else (str((j or {}).get("kind") or "").strip().lower() if j else "")
    if k in KIND_TABLE:
        steps, vs, dh = KIND_TABLE[k]
        hist = _kind_history().get(k)
        basis = ("median of finished %s jobs (%d steps)" % (k, hist)) if hist else ("table for %s (measured 12-09)" % k)
        steps = hist or steps
    else:
        k, (steps, vs, dh) = "unknown", UNKNOWN_EST
        basis = "no reading - conservative large job"
    try:
        c = max(0.0, min(1.0, float((j or {}).get("complexity"))))
    except Exception:
        c = 0.5
    try:
        deps = max(0, min(6, int((j or {}).get("deps") or 0)))
    except Exception:
        deps = 0
    steps = int(round(steps * (0.75 + 0.5 * c)))           # complexity 0.5 = the typical job of its kind
    v = str((j or {}).get("verify") or "normal").lower()
    vs = max(1, vs // 2) if v == "light" else (vs * 2 if v == "strict" else vs)
    if paid:
        vs = max(vs, 2)
    dl_basis = "default for %s (%d h)" % (k, dh)
    dl = now + dh * 3600
    try:
        ah = (j or {}).get("deadline_h")
        if ah not in (None, "", False):
            dl, dl_basis = now + max(0.5, min(60 * 24.0, float(ah))) * 3600, "asked by the person"
        elif (j or {}).get("urgent") is True:
            dl, dl_basis = now + max(1.0, dh / 2.0) * 3600, "urgent, no time given (half the %s default)" % k
    except Exception:
        pass
    if deadline:
        dl, dl_basis = float(deadline), "the time already given"
    return {"kind": k, "steps": max(1, steps), "verify_steps": vs, "deps": deps, "deadline": round(dl), "deadline_basis": dl_basis,
            "basis": basis, "c": round(c, 2), "read": bool(j), "t": round(now), "done_steps": 0.0,
            "quick": bool(j and j.get("ready_now") is True and deps == 0), "paid": bool(paid)}     # 12-09 quick lane: the same reading, no extra call


def _usd(est):
    import kino_spend_guard as _G
    return (float(est["steps"]) * _G.STEP_USD, float(est.get("verify_steps") or 0) * _G.STEP_USD,
            float(est.get("deps") or 0) * DEP_STEPS * _G.STEP_USD)


def _room(deadline, exclude=None, now=None, paid=True, who=None):
    """USD of plan room missions can still hold before this deadline (read only). Asks the guard's mission_room() when it
    has one; else the same arithmetic as kino_spend_guard.mission_reserve, read from its public state."""
    import kino_spend_guard as _G
    now = now or time.time()
    if hasattr(_G, "mission_room"):
        return float(_G.mission_room(deadline, exclude=exclude))
    L, C = _G.learned(), _G.capcfg()
    lim = _G._active_limit("claude_plan", now)
    if lim and float(deadline) <= float(lim["until"]):
        return 0.0
    days = max(1.0, (float(deadline) - now) / 86400.0)
    cap = float(L["24h"]) * (1.0 - float(C["margin"])) * float(C["mission_share"]) * days
    pr = None
    if not paid:                                # 12-10: the same protected paid slice as mission_reserve
        if hasattr(_G, "free_cap"):             # 2026-12-10 (owner: dynamic capacity): "fixed" = cap x (1 - paid_share) as before
            cap, _pi = _G.free_cap(cap, deadline, now, who=who, exclude=exclude)
            pr = _pi.get("person_room")
        else:
            cap *= 1.0 - float(C.get("paid_share") or 0.0)
    S = _G.mission_status() or {}
    others = sum(float(r.get("remaining") or 0) for k, r in S.items()
                 if isinstance(r, dict) and k != exclude and r.get("payer", "plan") == "plan")
    return cap - others if pr is None else min(cap - others, pr)


def fit(est, mid=None, now=None, who=None):
    """does this job fit before its deadline, next to every job already holding room? -> {"ok", "need", "room", "why",
    "offer": None | {"later_by": epoch or None, "first_part": share 0-1 that fits by the deadline, "queue": bool}}"""
    now = now or time.time()
    try:
        e, v, dp = _usd(est)
        need = (e + v + dp) * (1.0 + RECOVERY)
        dl = float(est["deadline"])
        pd = bool(est.get("paid", True))
        room = _room(dl, exclude=mid, now=now, paid=pd, who=who)
    except Exception as x:                      # 12-09 review #2: "unknown" - with capacity_mode "on" never read as a yes
        return {"ok": True, "unknown": True, "need": 0, "room": None, "why": "not measurable (%s)" % str(x)[:60], "offer": None}
    if need <= room:
        return {"ok": True, "need": round(need, 3), "room": round(room, 3), "why": "", "offer": None}
    later = None
    for i in range(1, 29):                         # every 12 h for two weeks: the first time it would fit
        t = dl + i * 12 * 3600
        try:
            if _room(t, exclude=mid, now=now, paid=pd, who=who) >= need:
                later = t
                break
        except Exception:
            break
    part = max(0.0, min(1.0, room / need)) if need else 0.0
    return {"ok": False, "need": round(need, 3), "room": round(room, 3),
            "why": "needs about %.2f USD of work room before %s, %.2f is free then" % (need, _hhmm(dl), max(0.0, room)),
            "offer": {"later_by": later, "first_part": round(part, 2) if part >= 0.2 else 0.0, "queue": later is None}}


def _hhmm(t):
    return time.strftime("%a %d %b %H:%M UTC", time.gmtime(float(t)))


def _offer_facts(est, F):
    """the facts of a counter-offer, for his own words (never a sentence for the person)"""
    o = F.get("offer") or {}
    L = ["it does not fit before %s (%s)" % (_hhmm(est["deadline"]), est["deadline_basis"])]
    if o.get("later_by"):
        L.append("it fits if it is ready by %s" % _hhmm(o["later_by"]))
    if o.get("first_part"):
        L.append("a smaller first delivery (about %d%% of it) fits by the original time" % int(100 * o["first_part"]))
    if o.get("queue"):
        L.append("no time in the next two weeks fits: it can wait in line and start when room frees - say so plainly")
    return "; ".join(L) + " - offer them that and ask which they prefer; never say yes to the original time"


_SWEPT = [0.0]


def sweep_orphan_holds(now=None, min_age_s=600):
    """2026-12-10: a hold whose job exists nowhere in the live store (and is not a pre-check hold) goes back to everyone -
    leaked holds from a past test filled the mission room. Live store only; at most once per 10 min per process."""
    now = now or time.time()
    if now - _SWEPT[0] < 600 or not _guard_ok() or os.path.normcase(os.path.abspath(STORE)) != os.path.normcase(
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "kino_missions.json")):
        return []
    _SWEPT[0] = now
    try:
        import kino_spend_guard as _G
        ids = {x["id"] for x in _load().get("missions") or []}
        gone = [k for k, r in (_G.mission_status() or {}).items() if isinstance(r, dict) and not k.startswith("pre_")
                and k not in ids and now - float(r.get("t") or now) > min_age_s]
        for k in gone:
            _G.mission_release(k, "orphan (no such job)")
        if gone:
            _cap_log("SWEPT %d orphan hold(s): %s" % (len(gone), ",".join(gone)[:300]))
        return gone
    except Exception:
        return []


def _replan(mid, now=None):
    """(re)reserve a job's room from its estimate and its real deadline (the earliest time given, else its estimate's).
    The guard keeps what is already consumed. -> the guard's answer {"ok", "would_refuse", "remaining"} or None"""
    now = now or time.time()
    m = get(mid)
    sweep_orphan_holds(now)
    if not m or m.get("status") not in OPEN or not _guard_ok():
        return None
    c = m.get("cap")
    if not c:
        c = estimate(m.get("what") or "", paid=bool(m.get("paid") or m.get("ref")), deadline=m.get("by"), now=now)
        _mut(lambda d: [x.__setitem__("cap", dict(c)) for x in d["missions"] if x["id"] == mid and not x.get("cap")])
        c = (get(mid) or {}).get("cap") or c
    import kino_spend_guard as _G
    dl = float(m.get("by") or c["deadline"])
    if m.get("repeat_h") and dl < now:
        dl = now + float(m["repeat_h"]) * 3600          # a recurring watch: the next round
    elif dl < now:
        dl = now + 12 * 3600                            # late and still open: its room stays held while it is finished
    e, v, dp = _usd(c)
    for _i in range(4):                        # a guard file held a moment by a reader (Windows) is not a refusal
        ok, rec = _G.mission_reserve(mid, exec_usd=e, verify_usd=v, deps_usd=dp, recovery=RECOVERY, deadline=dl, payer="plan",
                                     lane="jobs", note="%s %d+%d steps" % (c["kind"], c["steps"], c.get("verify_steps") or 0),
                                     paid=bool(m.get("paid") or m.get("ref") or m.get("pre")), who=m.get("uid"))
        if ok or not str(rec).startswith("guard error"):
            break
        time.sleep(0.1 * (_i + 1))
    r = {"ok": bool(ok), "t": round(now), "deadline": round(dl)}
    if not ok and str(rec).startswith("guard error"):
        r["unknown"] = True                    # 12-09 review #2: not a refusal, not a yes - the room is unknown (admit says so)
    if ok and isinstance(rec, dict):
        r.update(total=rec.get("total"), consumed=rec.get("consumed"), remaining=rec.get("remaining"), would_refuse=rec.get("would_refuse"))
    else:
        r["refused"] = str(rec)[:160]
    _mut(lambda d: [x["cap"].__setitem__("reserved", r) for x in d["missions"] if x["id"] == mid and x.get("cap")])
    if r.get("would_refuse") and _G.capacity_mode() == "shadow":
        _cap_log("SHADOW %s would not fit: %s" % (mid, r["would_refuse"]))
    return r


def progress(ids, steps, now=None):
    """2026-12-09 (owner: "recalculate as work progresses ... re-estimate upward and continue"): after a work session on these
    jobs - its steps are counted on them, the plan grows when it proves too small, the room is re-reserved (the guard keeps
    what was consumed: real calls with the job's id are booked automatically), and a deadline the remaining work can no
    longer meet is brought to him ONCE a day, early, to tell the person honestly."""
    now = now or time.time()
    ids = [i for i in (ids or []) if i]
    if not ids:
        return []
    share = float(steps or 0) / len(ids)
    out = []
    for mid in ids:
        m = get(mid)
        if not m:
            continue
        if not m.get("cap"):
            _replan(mid, now)                      # an older job: sized now (one reading), then counted
        grew = {}

        def f(d, mid=mid, grew=grew):
            for x in d["missions"]:
                c = x.get("cap")
                if x["id"] != mid or not c:
                    continue
                c["done_steps"] = round(float(c.get("done_steps") or 0) + share, 2)
                c["sittings"] = int(c.get("sittings") or 0) + 1
                if x["status"] in OPEN and c["done_steps"] >= GROW * float(c["steps"]):
                    new = int(max(float(c["steps"]) * 1.5, c["done_steps"] + 2 * share) + 0.999)
                    c.setdefault("revisions", []).append({"t": round(now), "from": c["steps"], "to": new,
                                                          "why": "%.0f steps done, still open" % c["done_steps"]})
                    c["revisions"] = c["revisions"][-10:]
                    grew.update(old=c["steps"], new=new)
                    c["steps"] = new
        _mut(f)
        r = _replan(mid, now) if (get(mid) or {}).get("status") in OPEN else None
        if grew:
            _cap_log("GREW %s %s -> %s steps" % (mid, grew["old"], grew["new"]))
        _risk(mid, r, now)
        out.append((mid, grew or None, r))
    return out


def _risk(mid, r, now=None):
    """a deadline the job can no longer meet - by its own remaining work at his real pace, or (capacity_mode on) by the
    room he has - reaches his journal for this person once a day, with the facts; his own words tell them"""
    now = now or time.time()
    m = get(mid) or {}
    c = m.get("cap") or {}
    if m.get("status") not in OPEN or not c:
        return False
    dl = float(m.get("by") or c.get("deadline") or 0)
    left = max(0.0, float(c["steps"]) + float(c.get("verify_steps") or 0) - float(c.get("done_steps") or 0))
    try:
        import kino_commit as _KCp
        P = _KCp.pace()
        sit = max(1, int(_KCp.sitting_steps()))
        eta = now + left * P["step_s"] + (left / sit) * P["gap_s"]
    except Exception:
        eta = now
    told_as = m.get("by") or c.get("deadline_basis") in ("asked by the person", "the time already given")
    late = bool(dl) and eta > dl and told_as
    try:
        import kino_spend_guard as _G
        tight = bool(r and (not r.get("ok") or r.get("would_refuse"))) and _G.capacity_mode() == "on"
    except Exception:
        tight = False
    if not (late or tight):
        return False
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    if c.get("risk_day") == day:
        return False
    _mut(lambda d: [x["cap"].__setitem__("risk_day", day) for x in d["missions"] if x["id"] == mid and x.get("cap")])
    _cap_log("AT RISK %s late=%s tight=%s eta=%s by=%s" % (mid, late, tight, _hhmm(eta), _hhmm(dl) if dl else "-"))
    feedback(m.get("uid"), "The job \"%s\" is bigger than planned: about %d steps of work are left (%d done). %s Do not leave "
                           "them waiting and do not drop it: tell them now, plainly, with the real time - or a smaller first "
                           "piece sooner - and keep going." % (
                               str(m.get("title") or m.get("what"))[:80], left, float(c.get("done_steps") or 0),
                               ("At my real pace it would be ready about %s, after the time they expect (%s)." % (_hhmm(eta), _hhmm(dl)))
                               if late else ("My work room before %s is already held by other jobs." % _hhmm(dl))))
    return True


def choices(lines):
    """2026-11-15 (owner: 'lists to pick from should look premium'): '<option> | <details> | <price> | ★' -> choice cards"""
    out = []
    for ln in lines or []:
        if isinstance(ln, dict):
            parts = [ln.get("title"), ln.get("detail") or ln.get("sub"), ln.get("price"), "★" if ln.get("pick") else ""]
        else:
            parts = [x.strip() for x in str(ln).split("|")]
        if isinstance(ln, dict):
            parts = parts + [ln.get("url") or ""]
        parts = (parts + ["", "", "", "", ""])[:5]
        t = str(parts[0] or "").strip()
        if not t:
            continue
        _u = next((x for x in parts[3:] if str(x or "").strip().startswith("http")), "")     # 15/11: the option's link
        out.append({"title": t[:80], "sub": str(parts[1] or "").strip()[:120], "price": str(parts[2] or "").strip()[:30],
                    "pick": "★" in str(parts[3] or "") or "★" in t, "img": [], "url": str(_u).strip()[:400]})
    try:                                     # the photos his look already has for these links (no new cost)
        import kino_crawl as KCp
        L_ = (KCp.latest(6 * 3600) or {}).get("items") or []
        for o in out:
            m_ = next((x for x in L_ if o["url"] and x.get("url") and (x["url"] in o["url"] or o["url"] in x["url"])), None)
            if m_:
                o["img"] = m_.get("img") or []
    except Exception:
        pass
    for o in out:
        o["title"] = o["title"].replace("★", "").strip()
    return out[:8]


def remember_options(mid, items):
    """the options shown to the client for this job, kept on it (title, url, price, sub)"""
    keep = [{k: o.get(k) for k in ("title", "url", "price", "sub", "pick")} for o in items or [] if isinstance(o, dict)][:8]
    if not keep:
        return

    def f(d):
        for m in d["missions"]:
            if m["id"] == mid:
                m["options"] = keep
    _mut(f)


def their_lang(m, chat=None):
    """12-12: the language their words reach them in - the model's reading of their last message (any ISO code). The app's
    member_lang folds everything into en/fr for its templates: a Spanish speaker's job news was translated into French."""
    try:
        import kino_ear as _KEt
        _cd = _KEt.member_code(m.get("uid"), m.get("cid"))
        if _cd:
            return _cd
    except Exception:
        pass
    _lg = m.get("lang")
    try:
        import robot_chat as RCl
        chat = chat if chat is not None else json.load(open(os.path.join(HERE, "chats", m["cid"] + ".json"), encoding="utf-8"))
        _lg = RCl.member_lang(chat, _lg or "fr")
    except Exception:
        pass
    return _lg


def _in_their_lang(text, lang):
    """2026-11-21 (watch: a member writes English, his washing-machine update went out in French - the desk ran on a backup brain
    that ignored 'their language'): an update in the wrong language is translated before it lands; on any doubt, as written"""
    want = str(lang or "").strip()
    if not want or not str(text or "").strip():
        return text
    try:                                       # owner 22/11: no word counting - the model sees the language, any language
        import robot_warm as _W
        out = _W.ask_text("You receive a short message for a person whose language is '%s' (ISO code). If the message is already "
                          "in that language, answer with it EXACTLY as it is. Otherwise translate it into that language, same tone, "
                          "names, prices, links and line breaks, and the same form of address the message uses (formal stays formal, "
                          "informal stays informal; with none, the informal one). Answer with the message only." % want, str(text), model="haiku",
                          timeout=60, warm=False)
        if out and len(out.strip()) > 0.5 * len(str(text)):
            return out.strip()
    except Exception:
        pass
    return text


def wake(mid):
    """2026-11-15 (watch: 'confirmed times in about 10 minutes' - joining the promise pushed the train job to +15 min): a
    promise about a job brings it forward, never back"""
    def f(d):
        for m in d["missions"]:
            if m["id"] == mid and m["status"] in OPEN:
                m["woke_t"] = time.time()      # 12-11 event scheduler: the desk serves a woken job without the person spacing
                if float(m.get("next_t") or 0) > time.time():
                    m["next_t"] = time.time()
    _mut(f)


def event_wake(uid, why=""):
    """12-11 (scheduler step 3, owner point 4: "work ready = execute"): something arrived for this person from outside the
    chat (a helper's proof or failure, a payment) -> their open jobs are due now and their waits are read again at once,
    instead of sleeping until a timer. One person only; nothing else moves."""
    now = time.time()
    W, ids = [], []

    def f(d):
        for m in d["missions"]:
            if m["uid"] == uid and m["status"] in OPEN and not m.get("pending_verify"):
                ids.append(m["id"])
                m["woke_t"] = now
                if m["status"] == "waiting":
                    W.append(m["id"])
                elif float(m.get("next_t") or 0) > now:
                    m["next_t"] = now
                sc = m.get("sched") or {}
                if sc.get("state") == "backoff":
                    m["sched"] = dict(sc, state="ready", idle=0, why=("event: " + str(why))[:120], t=now)
        return True
    try:
        _mut(f)
    except Exception:
        return []
    if W:
        threading.Thread(target=lambda: recheck_waits(only=set(W), again=True), daemon=True).start()
    return ids


def promised_by(mid, due):
    """2026-12-08 (owner review, point 6: "what he has promised, to whom, by when"): the time he gave in the chat for this job
    stays ON the job (the earliest one said and still ahead of the job's end) - the book in kino_commit counts from it.
    2026-12-11: None (he gave no time) changes nothing."""
    if not due:
        return

    def f(d):
        for m in d["missions"]:
            if m["id"] == mid and m["status"] in OPEN:
                # 12-11 (owner point 3: a paid list, 2 of 25, the time moved again and again on the same road): a NEW time
                # given after the told one passed is a move - kept on the job, so the next one is seen for what it is
                _b0 = float(m.get("by") or 0)
                if _b0 and _b0 < time.time() and float(due) > time.time():
                    _mv = m.setdefault("by_moves", [])
                    if not _mv or abs(float(_mv[-1].get("to") or 0) - float(due)) > 600:
                        _mv.append({"t": time.time(), "to": float(due)})
                    m["by_moves"] = _mv[-8:]
                m["by"] = min(float(m.get("by") or 9e18), float(due))
    try:
        _mut(f)
        threading.Thread(target=_replan, args=(mid,), daemon=True).start()     # 12-09: the room is held until THAT time
    except Exception:
        pass


def last_touch(m):
    """when anything last happened on a job (a note, a report, a status change, its creation)"""
    return max([float(x.get("t") or 0) for x in m.get("log") or []] + [float(m.get("t") or 0)])


def active(m, now=None):
    """2026-12-07 V2: a job that holds a place - open and moved in the last 48 h, or being worked on right now"""
    if m.get("status") not in OPEN:
        return False
    return m.get("status") == "working" or (now or time.time()) - last_touch(m) < IDLE_RELEASE_S


def feedback(uid, text):
    """what really happened to a job, in his own journal for this person - his next turn reads it (never a made-up progress)"""
    try:
        import kino_life as KL
        KL.add_entry(str(text)[:380], "work", uid=uid)
    except Exception:
        pass


def _refund_failed(m, status, why=""):
    """2026-12-07 V2b (owner point 10, failure handling): a paid job closed stuck/cancelled with nothing delivered -> the full
    price is owed back. Kino only asks (kino_pay.refund_due tells the owner); he tells the person honestly."""
    try:
        # delivered = its quality check passed (a "verify" in its history) or it was closed done before - a progress report
        # that landed ("still waiting") is not a delivery
        if any(x.get("kind") == "verify" or (x.get("kind") == "status" and x.get("text") == "done") for x in m.get("log") or []):
            feedback(m.get("uid"), "The paid job \"%s\" closed %s after its delivery landed: no automatic refund. If they are not "
                                   "satisfied, a fair partial or full refund is possible - write #rembourse with what and why."
                                   % (str(m.get("title") or m.get("what"))[:80], status))
            return None
        import kino_pay as KP
        r = KP.refund_due(m["ref"], None, "paid job %s closed %s before delivery: %s" % (m["id"], status, str(why or "")[:120]), by="kino_missions")
        if r.get("ok") and not r.get("again"):
            feedback(m.get("uid"), "The paid job \"%s\" closed %s before I delivered it: a full refund (%.2f) is owed to them and "
                                   "Matsy is told to send it. Tell them plainly and kindly; never say it is refunded until it is."
                                   % (str(m.get("title") or m.get("what"))[:80], status, float(r.get("usd") or 0)))
        return r
    except Exception:
        return None


def admit(uid, cid, what, name="", lang="fr", judge=None, goodwill=None, deadline=None, ask=None):
    """2026-12-07 MONETISATION V2 (owner: "Never promise execution unless the mission has actually been accepted by the execution
    system"; "replace the three-free-mission restriction with intelligent resource-based management"): the ONE door a job
    promised in chat goes through.
      1. the same deliverable (her logo and its colours; NOT her logo and her bottle - V2b: separate projects keep their own
         scope) -> joins that open job of this chat, reopened and woken;
      2. the technical workload limit (jobs active at once) -> held, he is told;
      3. an unpaid job needs the goodwill budget (kino_economy.goodwill_ok) -> if spent, he is told to quote or wait;
      4. otherwise a new job.
      5. (2026-12-09, owner: "reservations must be enforceable BEFORE Kino commits") the job is sized (estimate: its kind,
         complexity, dependencies, verification, real deadline) and must FIT the work room before that deadline. With
         capacity_mode "on" a job that does not fit is not opened: he gets the facts of a counter-offer (the time it fits,
         a smaller first delivery, or waiting in line) in "why" / "offer" and in his journal - never a silent yes, never a
         silent no. Otherwise (shadow / off) what would have happened is only logged and the job opens as before.
    deadline: a time already given for it (a promise's due). -> {"ok", "mid", "joined", "why", ("offer")}. Every refusal
    reaches his journal; nothing is ever refused for being free alone."""
    what = " ".join(str(what or "").split())
    if not what:
        return {"ok": False, "why": "empty"}
    _eb = {}
    _et = threading.Thread(target=lambda: _eb.update(e=estimate(what, ask=ask, deadline=deadline)), daemon=True)
    _et.start()                                # sized while the project judge reads (no added wait in the reply)
    info = {}
    try:
        same = (judge or (lambda u, c, t: which_job(u, c, t, delivered_paid=True, info=info)))(uid, cid, what)
    except Exception:
        same = None
    if isinstance(same, dict):                  # a judge may answer {"id", "widens", "kind"}
        info, same = same, same.get("id")
    if same:
        m0 = get(same) or {}
        # 2026-12-08 DEEP UNDERSTANDING (owner: "obtain renewed approval when scope, costs or permissions materially change"):
        # more than what was agreed on a QUOTED or PAID job in progress -> their yes first. The change is kept as waiting; when
        # he brings the same addition back after telling them (their yes), it is approved and joins the job.
        wid = str(info.get("widens") or "").strip()
        if wid and m0.get("status") != "done" and (m0.get("paid") or m0.get("eur") or m0.get("ref")):
            wait = [c for c in (m0.get("changes") or []) if c.get("approved") is False and time.time() - c["t"] < 48 * 3600]
            if wait and time.time() - wait[-1]["t"] > 60:
                def _ok(d):
                    for x in d["missions"]:
                        if x["id"] == same:
                            for c in x.get("changes") or []:
                                if c.get("approved") is False:
                                    c["approved"], c["by"] = True, "their yes in the chat"
                _mut(_ok)
                update(same, note="SCOPE CHANGE AGREED by them: " + what[:600], status="open", next_h=0)
                wake(same)
                _quick_join(same, _et, _eb, "their go in the chat")
                return {"ok": True, "mid": same, "joined": True, "why": "change agreed"}
            if not wait:
                update(same, change={"what": wid, "kind": info.get("kind"), "approved": False, "by": "asked in the chat"})
            feedback(uid, "They asked for more than was agreed on \"%s\" (%s: %s). Before any work or charge on it: tell them "
                          "plainly what it changes (price, time) and get their yes - then it joins the job."
                     % (str(m0.get("title") or m0.get("what"))[:80], info.get("kind") or "scope", wid))
            return {"ok": False, "mid": same, "joined": False, "why": "scope change needs their yes"}
        if m0.get("status") == "done" and m0.get("paid"):        # 2026-12-07 V2: a change to a delivered PAID job = a revision
            n = int(m0.get("revisions") or 0)
            if n >= REVISIONS_INCLUDED:
                feedback(uid, "A change was asked on the paid job \"%s\" but its %d included revisions are used: agree the new scope "
                              "with them and quote it (their yes before any extra charge) - never say I am working on it before."
                              % (str(m0.get("title") or m0.get("what"))[:80], REVISIONS_INCLUDED))
                return {"ok": False, "mid": None, "joined": False, "why": "revisions used"}
            _mut(lambda d: [x.update(revisions=n + 1, reopened_t=time.time()) for x in d["missions"] if x["id"] == same])
            update(same, note="REVISION %d of %d (included in the price): %s" % (n + 1, REVISIONS_INCLUDED, what[:900]), status="open", next_h=0)
            wake(same)
            _quick_join(same, _et, _eb, "follow-up in the chat")
            return {"ok": True, "mid": same, "joined": True, "why": "revision %d" % (n + 1)}
        update(same, note="New request in the chat, same project: " + what[:900], status="open", next_h=0)
        wake(same)
        _quick_join(same, _et, _eb, "follow-up in the chat")
        return {"ok": True, "mid": same, "joined": True, "why": "same project"}

    def no(why, offer=None):
        # 12-23 (test isolation review): the instruction first - a long reason (goodwill spent, ~600 chars) cut it off at 380
        feedback(uid, "I could NOT start a job I offered - I must say so plainly and never say I am working on it. Job: \"%s\". "
                      "Why: %s" % (what[:160], why))
        r = {"ok": False, "mid": None, "joined": False, "why": why}
        if offer:
            r["offer"] = offer
        return r

    if sum(1 for m in for_uid(uid) if active(m)) >= MAX_OPEN_PER_PERSON:
        _et.join(20)                           # 12-09 quick lane: a small job ready now does not wait behind the workload limit
        if not (quick_on() and (_eb.get("e") or {}).get("quick") and not has_quick(uid)):   # (one quick job per person at most)
            return no("%d jobs already active for this person - technical workload limit, one must finish first" % MAX_OPEN_PER_PERSON)
    if goodwill is None:
        try:
            import kino_economy as KE
            goodwill = KE.goodwill_ok
        except Exception:
            goodwill = lambda u: (True, "")
    try:
        ok, why = goodwill(uid)
    except Exception:
        ok, why = True, ""
    if not ok:
        # 2026-12-10 (owner e2e test): he was told "offer a fair quote" but not WHEN free help returns nor that a paid job
        # really starts sooner - he promised "tomorrow", took it back, gave two different reasons and refused her money.
        # Now the plain facts: the true reason, the time free help comes back, and the paid road (his catalogue price) as real.
        back = None
        try:
            import kino_economy as KE
            back = KE.goodwill_back_at()
        except Exception:
            pass
        when = (" Free help comes back around %s UTC." % time.strftime("%a %d %b %H:%M", time.gmtime(back))) if back else ""
        paidfit = ""
        try:                                   # 2026-12-10 (review #3): the paid road CHECKED against real capacity, not assumed
            _et.join(20)
            _pe = _eb.get("e")
            if _pe:
                _pf = fit(dict(_pe, paid=True))
                if _pf.get("ok") and not _pf.get("unknown"):
                    paidfit = " Checked now: as a paid job it fits before %s (%s, %s)." % (
                        _hhmm(_pe["deadline"]), _pe.get("kind") or "job", _pe.get("deadline_basis") or "")
                elif (_pf.get("offer") or {}).get("later_by"):
                    paidfit = " Checked now: even paid it would only fit by %s - say that time, not sooner." % _hhmm(_pf["offer"]["later_by"])
                elif _pf.get("offer"):
                    paidfit = " Checked now: even paid there is no room in the next two weeks - do not offer the paid road as faster."
        except Exception:
            pass
        when += paidfit
        return no("my free-help room for everyone is used up for now (it is NOT a workload or capacity problem; it is not "
                  "about this person).%s Two honest roads, say both plainly once: (1) I do it free after that time; "
                  "(2) as a paid job it starts as soon as the payment is verified - the matching service of YOUR SERVICES at its "
                  "reference price, on a price card (#prix ... | type <key>). If they offer to pay, that road is real: send the "
                  "card. Never promise a free date earlier than that time." % when)
    _et.join(20)                               # never a long wait in the reply: no reading yet -> the large default now,
    est = _eb.get("e") or estimate(what, ask=lambda s, u: None, deadline=deadline)    # the real size when it lands (below)
    late_read = not _eb.get("e")
    of = _offer_get(uid, cid)
    if of and time.time() - of["t"] < 48 * 3600 and not deadline and (of["what"] == what or _alike(what, of["what"], 0.70)):
        if of.get("later_by") and of["later_by"] >= est["deadline"]:  # the later time he offered, brought back = their yes
            est.update(deadline=round(of["later_by"]), deadline_basis="the later time offered to them")
    mode = _mode()
    F = fit(est, who=uid) if (_guard_ok() and mode != "off") else {"ok": True, "offer": None}
    if not F["ok"]:
        _cap_log("%s %s/%s %s %d+%d steps by %s: %s | offer %s" % ("REFUSED" if mode == "on" else "WOULD_REFUSE (shadow)", uid, cid,
                 est["kind"], est["steps"], est["verify_steps"], _hhmm(est["deadline"]), F["why"], json.dumps(F["offer"])))
        if mode == "on":
            _offer_set(uid, cid, {"t": time.time(), "what": what, "later_by": (F["offer"] or {}).get("later_by")})
            return no("no work room for it in time: " + _offer_facts(est, F), offer=dict(F["offer"] or {}, need=F["need"], deadline=est["deadline"]))
    # 12-09 review #2: with capacity_mode "on" a guess is never a yes - the room unknown (guard error, time-out), or the size
    # unread (the large default) with no later time of his brought back -> "I will confirm a time shortly" and a re-check
    if mode == "on" and _guard_ok() and (F.get("unknown") or (_vague(est) and est.get("deadline_basis") != "the later time offered to them")):
        _wt = (lambda: (_et.join(90), _eb.get("e"))[1]) if late_read else None
        return _pend(uid, cid, what, name, lang, deadline, est,
                     "the work room could not be measured" if F.get("unknown") else "the job's size could not be read", waiter=_wt)
    est["fit"] = {"ok": F["ok"], "mode": mode, "why": F.get("why") or ""}
    mid = create(uid, cid, what, name=name, lang=lang, est=est, quick=bool(est.get("quick") and quick_on()))
    if not mid:
        return no("the job system did not accept it")
    _offer_pop(uid, cid)
    if late_read:
        def _later(mid=mid):
            _et.join(90)
            e2 = _eb.get("e")
            if e2:
                _mut(lambda d: [x.__setitem__("cap", dict(e2, done_steps=float((x.get("cap") or {}).get("done_steps") or 0)))
                                for x in d["missions"] if x["id"] == mid])
                _replan(mid)
                if e2.get("quick"):            # 12-09 quick lane: read late as small and ready -> the quick lane takes it
                    mark_quick(mid, "estimate")
        threading.Thread(target=_later, daemon=True).start()
    rr = ((get(mid) or {}).get("cap") or {}).get("reserved") or {}
    if rr and rr.get("unknown") and mode == "on":   # 12-09 review #2: the guard stayed in error at the hold - no firm time
        _cap_log("RESERVE UNKNOWN after the fit %s: %s" % (mid, rr.get("refused")))
        feedback(uid, "The job \"%s\" is open but its work room could not be measured just now: give them no firm time yet - "
                      "say I will confirm the time shortly." % what[:80])
    elif rr and not rr.get("ok"):               # the room went to another job in the same second: said, not hidden
        _cap_log("RESERVE FAILED after the fit %s: %s" % (mid, rr.get("refused")))
        feedback(uid, "The job \"%s\" is open but its work room could not be held (%s): give them no firm time yet - say when "
                      "you will come back with a real one." % (what[:80], rr.get("refused")))
    threading.Thread(target=_know_it, args=(mid, uid, what), daemon=True).start()
    return {"ok": True, "mid": mid, "joined": False, "why": "new"}


# ------------------------------------------------------------------ 2026-12-09 (review #2 + #3): never a silent yes on a guess
# capacity_mode "on": a job whose size could not be read, or whose room could not be measured (guard error, time-out), is NOT
# opened on the big default with a yes to the time they asked. He tells them he will confirm a time shortly; the job waits here
# ("pending", in the job store) and is re-checked within minutes (its own thread, and kino_work's circle tick). Sized and
# fitting -> opened, the confirmed time reaches his journal; sized and not fitting -> the counter-offer; still blind after the
# last try -> the SAFE time (the first time the large unknown-size default fits), never the time first asked.
PENDING_WAIT = (120, 180, 240)   # re-checked ~2, ~5 and ~9 min after (his "I will confirm shortly" is due at 10 min)
PRE_HOLD_S = 1800                # a pre-check hold (before a price card) lasts 30 min unless a card takes it
PRE_BOUND_S = 48 * 3600          # ... a card waiting for payment keeps it 48 h
PRE_CACHE_S = 600                # the same ask checked twice within 10 min (before sending, then at the card) = one check


def _mode():
    try:
        import kino_spend_guard as _Gm
        return _Gm.capacity_mode()
    except Exception:
        return "off"


def _vague(est):
    """the size is the unknown-size default, not a reading of this job"""
    return not (est or {}).get("read") or (est or {}).get("kind") == "unknown"


def _offer_key(uid, cid):
    return "%s|%s" % (uid, cid)


def _offer_get(uid, cid):
    of = _OFFERS.get((uid, cid))
    if of:
        return of
    try:
        return (_load().get("offers") or {}).get(_offer_key(uid, cid))
    except Exception:
        return None


def _offer_set(uid, cid, rec):
    _OFFERS[(uid, cid)] = rec                 # in this process, and in the store (the re-check may run in another process)

    def f(d):
        O = d.setdefault("offers", {})
        O[_offer_key(uid, cid)] = rec
        for k in sorted(O, key=lambda k: float(O[k].get("t") or 0))[:max(0, len(O) - 100)]:
            O.pop(k, None)
    try:
        _mut(f)
    except Exception:
        pass


def _offer_pop(uid, cid):
    _OFFERS.pop((uid, cid), None)
    try:
        if _offer_key(uid, cid) in (_load().get("offers") or {}):
            _mut(lambda d: (d.get("offers") or {}).pop(_offer_key(uid, cid), None))
    except Exception:
        pass


def _safe_time(est, now=None):
    """the first time this job - sized as the large unknown default when its size is unknown - fits next to every hold,
    never earlier than the unknown default's own deadline. None = the room cannot be measured at all."""
    now = now or time.time()
    e = dict(est or {})
    if _vague(e):
        e.update(steps=UNKNOWN_EST[0], verify_steps=UNKNOWN_EST[1])
    t0 = max(float(e.get("deadline") or 0), now + UNKNOWN_EST[2] * 3600)
    for i in range(0, 29):
        t = t0 + i * 12 * 3600
        F = fit(dict(e, deadline=t), now=now)
        if F.get("unknown"):
            return None
        if F["ok"]:
            return round(t)
    return None


def _pend(uid, cid, what, name, lang, deadline, est, why, waiter=None):
    """queue a job whose time cannot be confirmed now -> admit()'s answer for the reply (never ok)"""
    now = time.time()
    safe = _safe_time(est, now)
    key = "p" + os.urandom(4).hex()

    dup = {}
    # 2026-12-10 (owner e2e test): "send the comparison she asked for" queued beside "comparison of 5 to 10 bakers" - the same
    # job twice. The same job by MEANING (read outside the store lock: the embedding can take seconds) is the one waiting.
    same = None
    try:
        for p in pending_for(uid):
            if p.get("cid") == cid and p.get("what") != what and _alike(what, p.get("what") or "", 0.70):
                same = p.get("key")
                break
    except Exception:
        same = None

    def f(d):
        P = d.setdefault("pending", [])
        for p in P:
            if p["uid"] == uid and p["cid"] == cid and (p["what"] == what or p["key"] == same):
                dup.update(p)
                return p["key"]
        P.append({"key": key, "uid": uid, "cid": cid, "what": what, "name": str(name)[:60], "lang": lang,
                  "deadline": float(deadline) if deadline else None, "t": now, "tries": 0, "safe_by": safe,
                  "next_t": now + PENDING_WAIT[0], "why": str(why)[:160]})
        d["pending"] = P[-50:]
        return key
    k = _mut(f)
    if dup:                                    # already waiting for its confirmed time: said once, re-checked by its own thread
        return {"ok": False, "mid": None, "joined": False, "pending": True, "key": k,
                "why": "its time is being confirmed (already said): no yes to the time they asked yet",
                "offer": {"confirm_soon": True, "later_by": dup.get("safe_by")}}
    _cap_log("PENDING %s %s/%s (%s): %s" % (k, uid, cid, why, what[:100]))
    feedback(uid, "I could not confirm a time for the job \"%s\" yet (%s). I must NOT say yes to the time they asked: I tell them "
                  "I will confirm the time within 10 minutes%s - the answer comes to my journal." % (
                      what[:120], why, ("; if they need a time right now, the safe one is %s" % _hhmm(safe)) if safe else ""))
    threading.Thread(target=_pend_bg, args=(k, waiter), daemon=True, name="kino-pending").start()
    return {"ok": False, "mid": None, "joined": False, "pending": True, "key": k,
            "why": "cannot confirm a time yet (%s): say I will confirm the time shortly - never a yes to the time they asked%s" % (
                why, ("; the safe time if they need one now: %s" % _hhmm(safe)) if safe else ""),
            "offer": {"confirm_soon": True, "later_by": safe}}


def _pend_bg(key, waiter=None):
    try:
        if waiter:
            e = waiter()                       # the reading that was still on its way (at most 90 s)
            if e:
                recheck_pending(time.time(), only=key, est=e)
        for w in PENDING_WAIT:
            if not any(p.get("key") == key for p in (_load().get("pending") or [])):
                return
            time.sleep(w)
            recheck_pending(time.time(), only=key)
    except Exception:
        pass


def pending_for(uid=None):
    return [p for p in (_load().get("pending") or []) if uid is None or p.get("uid") == uid]


def _pend_drop(key):
    _mut(lambda d: d.__setitem__("pending", [p for p in d.get("pending") or [] if p.get("key") != key]))


def pend_withdraw(uid, cid, what, why=""):
    """2026-12-16 (ONE KINO #7; 12-15 test: the promise reader judged a sentence "not a commitment", but the same words were
    already waiting in the capacity queue and became a job 16 min later - a meeting nobody asked for): one verdict per promise.
    The ledger's "not work" withdraws the waiting entry made from the same words. -> number withdrawn"""
    n = []

    def f(d):
        P = d.get("pending") or []
        keep = [p for p in P if not (p.get("uid") == uid and p.get("cid") == cid and p.get("what") == what)]
        n.append(len(P) - len(keep))
        d["pending"] = keep
    _mut(f)
    if n and n[0]:
        _cap_log("PENDING withdrawn (%s): %s" % (str(why)[:80], str(what)[:100]))
    return n[0] if n else 0


def recheck_pending(now=None, only=None, ask=None, est=None):
    """re-check the jobs waiting for a confirmed time (cheap when none wait: one read of the store) -> [(key, outcome)]"""
    now = now or time.time()
    try:
        if not (_load().get("pending")):
            return []
    except Exception:
        return []
    todo = []

    def pick(d):
        for p in d.get("pending") or []:
            if only and p.get("key") != only:
                continue
            if est is None and float(p.get("next_t") or 0) > now:
                continue
            if float(p.get("claim") or 0) > now:
                continue                       # another thread / process is on it
            p["claim"] = now + 120
            todo.append(dict(p))
    _mut(pick)
    out = []
    for p in todo:
        try:
            out.append(_recheck_one(p, now, ask, est))
        except Exception as x:
            _mut(lambda d, k=p["key"]: [q.update(claim=0) for q in d.get("pending") or [] if q.get("key") == k])
            out.append((p["key"], "error %s" % str(x)[:60]))
    return out


def _recheck_one(p, now, ask=None, est=None):
    uid, cid, what = p["uid"], p["cid"], p["what"]
    _t_read = time.time()
    e = dict(est) if est else estimate(what, ask=ask, deadline=p.get("deadline"), now=now)
    mode = _mode()
    F = fit(e, now=now) if (mode != "off" and _guard_ok()) else {"ok": True, "offer": None}
    # 2026-12-17 (watch): a reading REFUSED by the hourly quota is not "the job cannot be sized" - during a 15-min failure pause
    # a 10-minute poster used its 3 tries and was pushed to a safe time 3 days later. A refusal does not use a try (3 h at most).
    _refused = False
    if not est and ask is None:
        try:
            _ls = getattr(__import__("robot_warm")._TL, "last_skip", None)
            _refused = bool(_ls and _ls[0] >= _t_read - 1)
        except Exception:
            pass
    tries = int(p.get("tries") or 0) + (0 if _refused and now - float(p.get("t") or now) < 3 * 3600 else 1)
    if mode != "on" or (F["ok"] and not F.get("unknown") and not _vague(e)):
        # 12-11 (bug_fix t5: 2 of 3 jobs were born here minutes after the same promise had joined the open job): before a
        # parked ask is opened, is it now part of an open job of this chat? no answer -> it stays parked, asked again later
        _wi = {}
        _jm = which_job(uid, cid, what, info=_wi)
        if _jm:
            _pend_drop(p["key"])
            update(_jm, note="also asked in the chat: %s" % what[:200])
            wake(_jm)
            _cap_log("PENDING %s -> joined open job %s" % (p["key"], _jm))
            return (p["key"], _jm)
        if _wi.get("unknown"):
            _mut(lambda d, k=p["key"]: [q.update(claim=0, next_t=now + 300) for q in d.get("pending") or [] if q.get("key") == k])
            return (p["key"], "waiting")
        e["fit"] = {"ok": F["ok"], "mode": mode, "why": F.get("why") or "", "confirmed_after": "pending %d min" % ((now - p["t"]) // 60)}
        _pend_drop(p["key"])
        mid = create(uid, cid, what, name=p.get("name") or "", lang=p.get("lang") or "fr", est=e)
        if mid:
            _cap_log("PENDING %s -> job %s by %s" % (p["key"], mid, _hhmm(e["deadline"])))
            feedback(uid, "CONFIRMED: the job \"%s\" is accepted and its work room is held - it will be ready by %s. I said I "
                          "would confirm the time: tell them this time now." % (what[:120], _hhmm(e["deadline"])))
            threading.Thread(target=_know_it, args=(mid, uid, what), daemon=True).start()
            return (p["key"], mid)
        feedback(uid, "The job \"%s\" I said I would confirm could not be opened (the job system refused it): tell them plainly, "
                      "no time promised." % what[:120])
        return (p["key"], "not opened")
    if not F.get("unknown") and not F["ok"] and not _vague(e):
        _pend_drop(p["key"])
        _offer_set(uid, cid, {"t": time.time(), "what": what, "later_by": (F.get("offer") or {}).get("later_by")})
        _cap_log("PENDING %s -> counter-offer: %s" % (p["key"], F.get("why")))
        feedback(uid, "The job \"%s\" I said I would confirm: %s" % (what[:120], _offer_facts(e, F)))
        return (p["key"], "offer")
    if tries > len(PENDING_WAIT):
        safe = _safe_time(e, now) or p.get("safe_by")
        _pend_drop(p["key"])
        if safe:
            _offer_set(uid, cid, {"t": time.time(), "what": what, "later_by": safe})
            feedback(uid, "I still cannot size the job \"%s\" exactly. Tell them honestly: the time I can safely promise is %s - if "
                          "they agree, it starts; never the time they first asked." % (what[:120], _hhmm(safe)))
        else:
            feedback(uid, "I still cannot measure my work room for the job \"%s\". Tell them honestly it waits in line and I will "
                          "come back with a real time - no time promised now." % what[:120])
        _cap_log("PENDING %s -> safe time %s" % (p["key"], _hhmm(safe) if safe else "none"))
        return (p["key"], "safe time")
    _mut(lambda d, k=p["key"]: [q.update(tries=tries, claim=0, next_t=now + PENDING_WAIT[min(tries, len(PENDING_WAIT) - 1)])
                                for q in d.get("pending") or [] if q.get("key") == k])
    return (p["key"], "waiting")


# ---- review #3: paid / committed jobs are checked and their room HELD before the yes (a price card, a recurring watch)
_QUOTE_RE = r"\s*(\d+(?:[.,]\d{1,2})?)\s*(?:€|eur|euros?)?\s*\|?\s*(.*)$"


def quote_what(v):
    """the job a "#prix <eur> | <job> [| tiers N] [| mensuel] [| geste]" text is about - the same reading as the app's price
    card (owl_app_server._chat_job_quote) -> (eur, what, monthly) or None (a cancel, or no price)"""
    import re
    if re.match(r"\s*(annul|cancel)", str(v), re.I):
        return None
    m = re.match(_QUOTE_RE, str(v), re.I)
    if not m:
        return None
    what = (m.group(2) or "").strip(" |")[:160] or "Kino"
    for pat in (r"\|?\s*(?:tiers|others?|third[- ]?part(?:y|ies)|pour d'autres|prestataire)\s*:?\s*(\d+(?:[.,]\d{1,2})?)",
                r"\|\s*(?:mensuel|monthly)\s*(?=\||$)", r"\|\s*(?:geste|gesture|remise|discount|cadeau|gift)\s*(?=\||$)"):
        mm = re.search(pat, what, re.I)
        if mm:
            what = (what[:mm.start()] + what[mm.end():]).strip(" |")[:120] or "Kino"
    monthly = bool(re.search(r"\|\s*(?:mensuel|monthly)\s*(?=\||$)", str(v), re.I))
    return float(m.group(1).replace(",", ".")), what, monthly


def _norm(what):
    return " ".join(str(what or "").lower().split())[:300]


def precheck(uid, what, deadline=None, price=None, cid=None, ask=None, repeat_h=None, now=None):
    """2026-12-09 (review #3): BEFORE a paid or committed job is promised (a price card, a recurring watch): its size, its
    deadline and the room for it. capacity_mode "on": it fits -> its room is HELD now (a pre-check hold, kept 30 min, 48 h once
    a card is bound to it, taken over by the job when it opens); it does not fit / cannot be sized -> ok False with the
    counter-offer facts in `why` (for his own words) and `offer`. shadow: sized and logged, never blocks; off: nothing.
    The same ask checked again within 10 min returns the first answer (before sending, then at the card).
    -> {"ok", "offer", "why", "est", "key", "mode"}"""
    now = now or time.time()
    what = " ".join(str(what or "").split())[:600]
    mode = _mode()
    out = {"ok": True, "offer": None, "why": "", "est": None, "key": None, "mode": mode}
    if not what or not uid or mode == "off" or not _guard_ok():
        return out
    nw = _norm(what)
    for p in _load().get("pre") or []:
        if p.get("uid") == uid and p.get("n") == nw and now - float(p.get("t") or 0) < PRE_CACHE_S and not p.get("ref"):
            return dict(p.get("answer") or out)
    _eb = {}
    kind = "watch" if repeat_h else None
    if repeat_h and not deadline:
        deadline = now + float(repeat_h) * 3600         # a watch holds one round at a time
    _et = threading.Thread(target=lambda: _eb.update(e=estimate(what, kind=kind, ask=ask, paid=price is not None,
                                                                deadline=deadline, now=now)), daemon=True)
    _et.start()
    _et.join(20)
    est = _eb.get("e") or estimate(what, kind=kind, ask=lambda s, u: None, paid=price is not None, deadline=deadline, now=now)
    of = _offer_get(uid, cid) if cid else None
    if of and time.time() - float(of.get("t") or 0) < 48 * 3600 and (of.get("what") == what or _alike(what, of.get("what") or "", 0.70)):
        if of.get("later_by") and float(of["later_by"]) >= float(est["deadline"]):
            est.update(deadline=round(of["later_by"]), deadline_basis="the later time offered to them")
    offered_back = est.get("deadline_basis") == "the later time offered to them"
    F = fit(est, now=now, who=uid)
    key = "q" + os.urandom(4).hex()
    out.update(est=est, key=key)
    if mode != "on":
        if not F["ok"] or F.get("unknown"):
            _cap_log("PRECHECK WOULD_REFUSE (shadow) %s %s %d+%d steps by %s: %s" % (uid, est["kind"], est["steps"],
                     est["verify_steps"], _hhmm(est["deadline"]), F.get("why")))
        _pre_keep(key, uid, nw, now, est, out, price)
        return out
    if F.get("unknown"):
        out.update(ok=False, why="my work room cannot be measured right now (%s): give no time or card yet - say I will confirm "
                                 "it shortly" % F.get("why"), offer={"confirm_soon": True, "later_by": None})
    elif _vague(est) and not offered_back and (deadline or not F["ok"]):
        safe = _safe_time(est, now)
        out.update(ok=False, why="I cannot size this job yet: never a yes to the time they asked - %s" % (
            ("the safe time I can promise is %s" % _hhmm(safe)) if safe else "say I will confirm a time shortly"),
            offer={"later_by": safe, "confirm_soon": not safe})
        if safe and cid:
            _offer_set(uid, cid, {"t": time.time(), "what": what, "later_by": safe})
    elif not F["ok"]:
        out.update(ok=False, why="no work room for it in time: " + _offer_facts(est, F),
                   offer=dict(F.get("offer") or {}, need=F.get("need"), deadline=est["deadline"]))
        if cid:
            _offer_set(uid, cid, {"t": time.time(), "what": what, "later_by": (F.get("offer") or {}).get("later_by")})
    if not out["ok"]:
        _cap_log("PRECHECK REFUSED %s %s %d+%d steps by %s: %s" % (uid, est["kind"], est["steps"], est["verify_steps"],
                 _hhmm(est["deadline"]), out["why"][:200]))
        _pre_keep(key, uid, nw, now, est, out, price, hold=False)
        return out
    import kino_spend_guard as _G
    e, v, dp = _usd(est)
    ok, rec = False, "guard error"
    for _i in range(4):
        ok, rec = _G.mission_reserve("pre_" + key, exec_usd=e, verify_usd=v, deps_usd=dp, recovery=RECOVERY, deadline=est["deadline"],
                                     payer="plan", lane="jobs", note="pre-check %s %d+%d" % (est["kind"], est["steps"], est["verify_steps"]),
                                     expires=now + PRE_HOLD_S)
        if ok or not str(rec).startswith("guard error"):
            break
        time.sleep(0.1 * (_i + 1))
    if not ok:
        out.update(ok=False, why="its work room could not be held (%s): give no card or time yet - say I will confirm it shortly"
                   % str(rec)[:100], offer={"confirm_soon": True, "later_by": None})
        _cap_log("PRECHECK HOLD FAILED %s: %s" % (uid, str(rec)[:160]))
        _pre_keep(key, uid, nw, now, est, out, price, hold=False)
        return out
    est["fit"] = {"ok": True, "mode": mode, "why": "", "pre": key}
    out["est"] = est
    _cap_log("PRECHECK HELD pre_%s %s %s %d+%d steps by %s" % (key, uid, est["kind"], est["steps"], est["verify_steps"], _hhmm(est["deadline"])))
    _pre_keep(key, uid, nw, now, est, out, price, hold=True)
    return out


def _pre_keep(key, uid, nw, now, est, answer, price, hold=False):
    rec = {"key": key, "uid": uid, "n": nw, "t": now, "est": est, "answer": dict(answer, est=est), "price": price,
           "hold": bool(hold), "expires": now + (PRE_HOLD_S if hold else PRE_CACHE_S)}

    def f(d):
        P = [p for p in d.get("pre") or [] if float(p.get("expires") or 0) > now]
        P.append(rec)
        d["pre"] = P[-100:]
    _mut(f)


def precheck_quote(uid, v, cid=None, ask=None, now=None):
    """precheck() for the text of a "#prix" act (the job named in the card); a cancel or no price -> ok, nothing done"""
    q = quote_what(v)
    if not q:
        return {"ok": True, "offer": None, "why": "", "est": None, "key": None, "mode": _mode()}
    return precheck(uid, q[1], price=q[0], cid=cid, ask=ask, now=now)


def precheck_bind(key, ref, now=None):
    """the price card `ref` was made from pre-check `key`: its hold waits 48 h for the payment, and the job opened for that
    card (create(ref=...)) takes it over - no second sizing, no second reservation"""
    now = now or time.time()
    if not key or not ref:
        return False
    hit = {}

    def f(d):
        for p in d.get("pre") or []:
            if p.get("key") == key:
                p.update(ref=str(ref), expires=now + PRE_BOUND_S)
                hit["hold"] = p.get("hold")
    _mut(f)
    if hit.get("hold") and _guard_ok():
        try:
            import kino_spend_guard as _G
            _G.mission_rename("pre_" + key, "pre_" + key, expires=now + PRE_BOUND_S)
        except Exception:
            pass
    return bool(hit)


def _pre_take(d, pre=None, ref=None, now=None):
    """inside create()'s store change: the pre-check entry this new job comes from (by its key or its card's ref), removed"""
    now = now or time.time()
    P = d.get("pre") or []
    for p in P:
        if float(p.get("expires") or 0) <= now or not p.get("hold"):
            continue
        if (pre and p.get("key") == pre) or (ref and p.get("ref") == ref):
            d["pre"] = [x for x in P if x is not p]
            return p
    return None


DEPTH_SYSTEM = """Rate a task someone asked for, any field of life. complexity 0-1: 0 = a simple thing anyone does the
obvious way (a poem, a reminder, a quick fact); 0.5 = several steps or a choice of approach; 1 = the cause or the way is
unknown, several plausible approaches compete, mistakes are costly, or nothing ready-made exists. importance 0-1: what is at
stake for the person. Also, from the request alone: facts it states, what one would be ASSUMING to start, and what is
missing that only the person knows (budget, deadline, place, what they tried...) - empty lists when none.
JSON only: {"complexity": 0.0, "importance": 0.0, "why": "a few words", "facts": [], "assumptions": [], "missing": []}"""
DEEP = 0.6                                     # at or above: root cause + competing strategies + experiment in his brief


def depth_of(what, ask=None):
    """2026-12-08 GENIUS (owner: "deep reasoning proportional to the complexity and importance of the problem; simple
    requests stay fast and inexpensive"): one cheap model judgement when a job is accepted -> {"c", "i", "why"} or None"""
    try:
        if ask is None:
            import robot_warm as W
            ask = lambda s, u: W.ask_json(s, u, models=("haiku",), timeout=60, log=os.path.join(HERE, "kino_missions.log"), warm=False)
        j = ask(DEPTH_SYSTEM, "THE TASK: " + str(what)[:800])
        out = {"c": max(0.0, min(1.0, float(j.get("complexity")))), "i": max(0.0, min(1.0, float(j.get("importance") or 0))),
               "why": " ".join(str(j.get("why") or "").split())[:120]}
        seed = {k: j.get(k) for k in ("facts", "assumptions", "missing") if isinstance(j.get(k), list) and j.get(k)}
        if seed:                               # 12-08 understanding seeded from the request, same call
            out["seed"] = seed
        return out
    except Exception:
        return None


def deep_block(m, lang="en"):
    """the genius step in his brief - only for a job judged complex (or one where a road already failed): what he has
    found so far + what is still missing, + lessons from ANY field that bear on it (transfer, kino_wisdom by meaning)"""
    dp = m.get("depth") or {}
    if float(dp.get("c") or 0) < DEEP and not m.get("failed") and not m.get("strategies"):
        return ""
    L = []
    if m.get("root_cause"):
        L.append("ROOT CAUSE (as I see it now): " + m["root_cause"])
    if m.get("strategies"):
        L.append("STRATEGIES I COMPARED: " + " | ".join(m["strategies"]))
    if m.get("experiment"):
        L.append("TEST THAT TELLS THEM APART: " + m["experiment"])
    miss = [k for k, v in (("root_cause", "the root cause (why it is like this, not only what it looks like)"),
                           ("strategies", "2-3 truly different strategies - at least one unconventional or borrowed from another "
                                          "field - each with evidence for it, cost, risk, expected result"),
                           ("experiment", "the cheapest quick test that would show which one works")) if not m.get(k)]
    if miss:
        L.append("THIS JOB DESERVES REAL THINKING%s - before committing, give in your mission action: %s. Question the usual "
                 "way and the person's assumption; look for the simpler / cheaper / faster road; if a test or a result goes "
                 "against your favourite, drop it." % ((" (" + dp["why"] + ")") if dp.get("why") else "",
                                                       "; ".join(v for k, v in (("root_cause", "\"root_cause\""),
                                                                                ("strategies", "\"strategies\" (list)"),
                                                                                ("experiment", "\"experiment\"")) if k in miss)))
    try:
        import kino_wisdom as KW
        w = KW.block((m.get("objective") or "") + " " + m.get("what", ""), lang)
        if w:
            L.append(w)
    except Exception:
        pass
    return "\n".join(L)


def _know_it(mid, uid, what):
    """2026-12-07 ADAPTIVE INTELLIGENCE (metacognition): a job just accepted - has he done this kind before, how did it go?
    Kept on the job (his brief shows it); a kind of job that FAILED before, with its limits, reaches his journal for this
    person so what he promises them stays honest. Meaning only (kino_skills); nothing known -> nothing said."""
    try:
        import kino_skills as KS
        c = KS.competence(what)
        _mut(lambda d: [x.__setitem__("competence", c) for x in d["missions"] if x["id"] == mid])
        dp = depth_of(what)                    # 12-08 genius: how much thinking this job deserves
        if dp:
            seed = dp.pop("seed", None)
            _mut(lambda d: [x.__setitem__("depth", dp) for x in d["missions"] if x["id"] == mid])
            if seed and not (get(mid) or {}).get("understanding"):
                update(mid, understanding=seed)
        if c["level"] == "shaky":
            s = next((x for x in KS._load()["skills"] if x["id"] == c["skill"]), {})
            feedback(uid, "This kind of job (%s) has gone wrong for me before (%d tries, reliability %.0f%%)%s - promise them only "
                          "what I can really control, and say early if it needs something I do not have." % (
                              s.get("task", "?"), c["n"], 100 * (c["rel"] or 0),
                              (": " + "; ".join(s.get("limits", [])[-3:])) if s.get("limits") else ""))
    except Exception:
        pass


# ------------------------------------------------------------------ 2026-12-07 V2: monthly service contracts
CONTRACT_DAYS = 30
CONTRACT_GRACE_DAYS = 14


def contract_open(mid, eur, what, ref):
    t = time.time()
    _mut(lambda d: [x.update(contract={"eur": float(eur), "what": str(what)[:120], "since": t, "next_t": t + CONTRACT_DAYS * 86400,
                                       "paid_refs": [ref], "bill_t": 0, "active": True})
                    for x in d["missions"] if x["id"] == mid])
    update(mid, note="MONTHLY CONTRACT %.2f EUR a month - paid for the first month; the next card goes out in %d days" % (eur, CONTRACT_DAYS))


def contract_paid(mid, ref):
    def f(d):
        for x in d["missions"]:
            k = x.get("contract")
            if x["id"] == mid and k and ref not in k["paid_refs"]:
                k["paid_refs"].append(ref)
                k["next_t"] = float(k["next_t"]) + CONTRACT_DAYS * 86400     # the month just paid -> the next one
                k["bill_t"], k["active"] = 0, True
    _mut(f)
    update(mid, note="MONTHLY CONTRACT: this month is paid (%s) - the service goes on" % ref, status="open", next_h=0)
    wake(mid)


def contract_billed(mid):
    _mut(lambda d: [x["contract"].update(bill_t=time.time()) for x in d["missions"] if x["id"] == mid and x.get("contract")])


def contract_end(mid, why):
    m = get(mid) or {}
    _mut(lambda d: [x["contract"].update(active=False, ended_t=time.time(), why=why) for x in d["missions"] if x["id"] == mid and x.get("contract")])
    update(mid, note="MONTHLY CONTRACT ENDED: %s" % why)
    feedback(m.get("uid"), "The monthly service \"%s\" ended: %s. I stop that work and tell them simply, with no pressure - they can "
                           "restart it any time." % (str(m.get("title") or m.get("what"))[:80], why))


def contracts_due(now=None):
    """-> [(mission, "bill" | "end")]: a month due with no card out yet -> bill; a card out and unpaid past the grace -> end"""
    now = now or time.time()
    out = []
    for m in _load()["missions"]:
        k = m.get("contract")
        if not k or not k.get("active") or m["status"] == "cancelled":
            continue
        if k.get("bill_t") and now - float(k["bill_t"]) > CONTRACT_GRACE_DAYS * 86400:
            out.append((m, "end"))
        elif not k.get("bill_t") and now >= float(k["next_t"]):
            out.append((m, "bill"))
    return out


def which_job(uid, cid, text, delivered_paid=False, info=None):
    """2026-11-15 (owner's panel: the restaurant promise joined the Airbnb job, the Airbnb order paired with the restaurant
    jobs - word matching mixes things that share a town): which open job of this chat a promise or an order is really about
    -> its id, or None (a new thing). Decided the way a person files a note in the right folder.
    delivered_paid (2026-12-07 V2): also the PAID jobs delivered in the last 30 days - a change to one is a revision of it."""
    J = [m for m in for_uid(uid) if m.get("cid") == cid and not m.get("repeat_h") and (
        m["status"] in OPEN or (delivered_paid and m.get("paid") and m["status"] == "done"
                                and time.time() - float(m.get("closed_t") or m["t"]) < REVISION_DAYS * 86400))]
    if not J:
        return None
    try:
        import robot_warm as RW
        lines = "\n".join("%s: %s - %s" % (m["id"], m.get("title") or "", m["what"][:220]) for m in J)
        # 2026-12-07 V2b (owner: "use semantic project understanding. Two requests from the same chat are not necessarily
        # related. Preserve independent projects and their respective scopes"): one job = one deliverable and its own scope
        raw = RW.ask_text("You file a client's requests into projects. Is the NEW ITEM part of one of these open jobs - the SAME "
                          "deliverable: a change, a correction, a detail, a next step or a continuation of it (a restaurant list "
                          "and booking that restaurant are one job; new colours for the logo being made is that logo job)? "
                          "A DIFFERENT deliverable is a separate project even for the same person, the same brand, the same town "
                          "or the same day (a logo and a bottle design are two jobs; a website and its social posts are two jobs) "
                          "- its scope and price are its own. But the steps of ONE outcome are one job: sending the result, "
                          "answering a question about it, a fix after it was delivered, a check it works, the next piece of the "
                          "same result (fixing her site's files, telling her what to rename, sending her the corrected files and "
                          "checking the site works = one job). Separate only for a genuinely different result. "
                          "If it is the same job, also say whether the new item WIDENS what was agreed - more work, a higher "
                          "cost, a shorter deadline or a new permission (a detail or a correction inside the agreed work does "
                          "not widen it). "
                          "Reply ONLY JSON {\"id\": \"<job id>\" or null, \"widens\": \"what it adds, few words\" or \"\", "
                          "\"kind\": \"scope|cost|deadline|permission\"}.", "JOBS:\n%s\n\nNEW ITEM: %s" % (lines, str(text)[:400]),
                          model="sonnet", timeout=40)
        i = str(raw or "").find("{")
        if i < 0 and info is not None:         # 12-11 (bug_fix t5: a refused call read as "a new job" -> 2 duplicate jobs)
            info["unknown"] = True
        j = json.JSONDecoder().raw_decode(raw[i:])[0] if i >= 0 else {}
        mid = j.get("id")
        if not any(m["id"] == mid for m in J):
            return None
        if info is not None:
            info["widens"] = " ".join(str(j.get("widens") or "").split())[:200]
            info["kind"] = str(j.get("kind") or "scope").strip().lower()[:12]
        return mid
    except Exception:
        if info is not None:
            info["unknown"] = True
        return None


_TIDY = {}
# the notes this module itself writes when a request JOINS a job (our own markers, not a reading of anyone's words)
_JOIN_MARKS = ("New request in the chat, same project:", "also asked in the chat:", "asked in the chat:", "REVISION ",
               "SCOPE CHANGE AGREED")


def _last_join(m):
    """-> (t, text) of the newest request joined to this job, or (0, "")"""
    for x in reversed(m.get("log") or []):
        if x.get("kind") == "note" and str(x.get("text") or "").startswith(_JOIN_MARKS):
            return float(x.get("t") or 0), str(x.get("text") or "")
    return 0.0, ""


def _join_unanswered(m):
    """a request joined this job AFTER its last report or check: the job is not finished (12-11 review point 4)"""
    tj, _ = _last_join(m)
    if not tj:
        return False
    tl = max([float(x.get("t") or 0) for x in m.get("log") or [] if x.get("kind") in ("tell", "verify")] or [0])
    return tj > tl


def tidy(uid, cid, convo):
    """2026-11-15 (owner: 'yes' - close what was replaced or is finished): after an exchange, he looks over the open jobs of
    this chat the way a person reviews a to-do list -> [(id, status, why)] closed. Judgment, not rules: replaced by a newer
    request, done, given up, or its date has passed."""
    if time.time() - _TIDY.get(cid, 0) < 600:
        return []
    _TIDY[cid] = time.time()
    J = [m for m in for_uid(uid) if m.get("cid") == cid and m["status"] in OPEN and not m.get("paid") and not m.get("repeat_h")]
    if len(J) < 2:
        return []
    try:
        import robot_warm as RW
        # 12-11 review point 4: the judge saw only each job's FIRST request - a job whose newer request (joined minutes before)
        # was still undone read as finished and was closed; the promise then opened a duplicate job. It now sees the latest
        # request joined to each job, and code keeps open any job with a joined request newer than its last report.
        lines = "\n".join("%s: %s | %s | opened %s | %s%s" % (m["id"], m.get("title") or "", m.get("stage") or "", _ago(m["t"]),
                                                            m["what"][:200], (" | LATEST REQUEST JOINED: " + _last_join(m)[1][:200])
                                                            if _last_join(m)[1] else "") for m in J)
        raw = RW.ask_text("You keep a client's to-do list honest. Given the open jobs and the latest conversation, which jobs are "
                          "clearly no longer needed: REPLACED by a newer request for the same need, DONE, GIVEN UP by the "
                          "client, or their DATE HAS PASSED? Only clear cases; when unsure, keep it. Today is %s. Reply ONLY "
                          "JSON {\"close\": [{\"id\": \"...\", \"status\": \"done\"|\"cancelled\", \"why\": \"a few words\"}]}." %
                          time.strftime("%A %d %B %Y %H:%M UTC"), "OPEN JOBS:\n%s\n\nLATEST CONVERSATION:\n%s" % (lines, str(convo)[-2500:]),
                          model="sonnet", timeout=60)
        i = str(raw or "").find("{")
        j = json.JSONDecoder().raw_decode(raw[i:])[0] if i >= 0 else {}
    except Exception:
        return []
    out = []
    ids = {m["id"] for m in J}
    for x in j.get("close") or []:
        if x.get("id") in ids and x.get("status") in ("done", "cancelled"):
            if x["status"] == "done" and _join_unanswered(get(x["id"]) or {}):
                _cap_log("TIDY kept %s open: a request joined it after its last report" % x["id"])
                continue
            update(x["id"], status=x["status"], note="closed on review: %s" % str(x.get("why") or "")[:160])
            out.append((x["id"], x["status"], str(x.get("why") or "")[:160]))
    return out


_RESTAGED = {}


def restage(mid, convo, lang="fr"):
    """2026-11-14 (owner: 'why is the card always saying options envoyées - à toi de choisir, never changing?'): after an
    exchange about the job, its card says where it really stands now - the way a person updates the to-do in their head"""
    if time.time() - _RESTAGED.get(mid, 0) < 60:
        return
    _RESTAGED[mid] = time.time()
    try:
        m = get(mid)
        if not m or m["status"] not in OPEN:
            return
        import robot_warm as RW
        raw = RW.ask_text("A job card in a chat app shows where a job stands. From the job and the latest messages, reply ONLY "
                          "JSON {\"stage\": \"2-6 words, where it stands NOW, from the client's side\"} in %s - e.g. waiting for "
                          "their choice, chosen - waiting for payment, paid - booking it, booked - confirmation sent." % (
                              "French" if lang != "en" else "English"),
                          "JOB: %s\nCURRENT STAGE: %s\nLATEST MESSAGES:\n%s" % (m["what"][:400], m.get("stage") or "-", str(convo)[-1500:]),
                          model="haiku", timeout=40)
        i = str(raw or "").find("{")
        j = json.JSONDecoder().raw_decode(raw[i:])[0] if i >= 0 else {}
        st = str(j.get("stage") or "").strip()[:60]
        if st and st != m.get("stage"):
            update(mid, stage=st)
    except Exception:
        pass


def _name_it(mid, what, lang):
    """2026-11-14 (owner: 'what's wrong with the Ta demande / En cours panel'): a new job shows what it is at once - a short
    title and first stage in the person's language - instead of 'Ta demande' until the desk first works on it"""
    try:
        m = get(mid)
        if not m or m.get("title"):
            return
        import robot_warm as RW
        # 2026-12-08 (owner: "we don't know what he is on exactly - no plan, nothing coming"): a first plan too, the steps
        # he expects - written as a plan (what will be done), never as progress; the work session corrects it as it learns
        raw = RW.ask_text("You name a task for its card in a chat app. Reply ONLY JSON {\"title\": \"3-7 words\", \"stage\": "
                          "\"2-6 words, honest: not started yet\", \"plan\": [\"3 to 5 short steps, in order, the way it will be "
                          "done, each 2-7 words\"]} in %s, friendly, no ids, no 'for <name>', nothing claimed as already done." % (
                              "French" if lang != "en" else "English"), str(what)[:500], model="haiku", timeout=40)
        i = str(raw or "").find("{")
        j = json.JSONDecoder().raw_decode(raw[i:])[0] if i >= 0 else {}
        if j.get("title"):
            def f(d):
                for mm in d["missions"]:
                    if mm["id"] == mid and not mm.get("title"):
                        mm["title"] = str(j["title"])[:60]
                        if not mm.get("stage"):
                            mm["stage"] = str(j.get("stage") or "")[:60] or None
                        _pl = [str(x)[:70] for x in (j.get("plan") or []) if str(x).strip()][:5] if isinstance(j.get("plan"), list) else []
                        if len(_pl) >= 2 and not mm.get("plan"):
                            mm["plan"], mm["step"] = _pl, 0
            _mut(f)
    except Exception:
        pass


def get(mid):
    return next((m for m in _load()["missions"] if m["id"] == mid), None)


def lifecycle_set(mid, brief=None, objective_if_missing="", done_when_if_missing=None, evidence=None, stall="", trail=None):
    """2026-12-09 (kino_lifecycle, owner: one Executive lifecycle): what the lifecycle keeps ON the job. Never called under
    _LK by the lifecycle (it takes it itself, once)."""
    def f(d):
        m = next((x for x in d["missions"] if x["id"] == mid), None)
        if m is None:
            return False
        if brief is not None:
            m["brief"] = brief
        if str(objective_if_missing or "").strip() and not m.get("objective"):
            m["objective"] = " ".join(str(objective_if_missing).split())[:300]
            m["log"].append({"t": time.time(), "kind": "note", "text": "objective set from the brief: " + m["objective"][:200]})
        _nd = [" ".join(str(x).split())[:160] for x in (done_when_if_missing or []) if str(x).strip()][:5]
        if _nd and not m.get("done_when"):
            m["done_when"], m["done_when_src"] = _nd, "brief"
        elif _nd and m.get("done_when_src") == "brief" and brief is not None and _nd != m.get("done_when"):
            # 2026-12-17 (audit, owner review pt 2 "agreed information forgotten": the close was judged against the first
            # criteria, without the date and town agreed later): criteria that came from the brief follow the newer brief
            m["done_when"] = _nd
            m["log"].append({"t": time.time(), "kind": "note", "text": "what done means, updated from the newer brief: " +
                             "; ".join(_nd)[:240]})
        if evidence:
            m["evidence"] = ((m.get("evidence") or []) + list(evidence))[-14:]
        if stall and isinstance(m.get("brief"), dict):
            m["brief"]["stalls"] = ((m["brief"].get("stalls") or []) + [str(stall)[:220]])[-6:]
        if trail and isinstance(m.get("brief"), dict):     # 2026-12-18: what each earlier sitting on the job did (kino_lifecycle)
            m["brief"]["trail"] = ((m["brief"].get("trail") or []) + [trail])[-3:]
        return True
    return _mut(f)


def for_uid(uid):
    return [m for m in _load()["missions"] if m["uid"] == uid and (m["status"] in OPEN or time.time() - m["t"] < 14 * 86400)]


_PSYNC = {"t": 0.0}


def sync_paused(now=None, force=False):
    """2026-12-11 (owner): a job waiting on its person holds no room meanwhile (kino_spend_guard "paused"); at most once a
    minute, read the missions (no guard lock held), then one guard write if something changed"""
    now = now or time.time()
    if not force and now - _PSYNC["t"] < 60:
        return
    _PSYNC["t"] = now
    # 12-24 (audit): set_paused wakes every paused hold NOT in the list - a test store reaching the live guard, or an
    # unreadable store read as empty, would wake them all. Same guard as the reservations; no file -> no list, no write.
    if not _guard_ok() or not os.path.exists(STORE):
        return
    try:
        with open(STORE, encoding="utf-8") as f:
            ms = json.load(f)["missions"]
    except Exception as e:
        print("sync_paused: store unreadable, holds left as they are: %s" % str(e)[:120])
        return
    try:
        import kino_spend_guard as _G
        _G.set_paused([m["id"] for m in ms if m.get("status") == "waiting"])
    except Exception as e:
        print("sync_paused failed: %s" % str(e)[:150])


def due(now=None):
    now = now or time.time()
    sync_paused(now)
    _qo = quick_on()
    D = [m for m in _load()["missions"] if m["status"] in OPEN and float(m.get("next_t") or 0) <= now
         and not (_qo and quick_held(m, now))]     # 12-09: a job the quick lane holds is not the missions lane's
    try:                                       # 12-11 step 3: they answered a waiting job -> read again (background)
        word_back_check(now)
    except Exception:
        pass
    try:                                       # 12-12: words queued under a report that never landed are owed again
        reconcile_held(now)
    except Exception:
        pass
    try:                                       # 12-18 (owner, one voice): unsent letters nobody holds go back to their job
        __import__("kino_mail").revisit_intents(now)
    except Exception:
        pass
    try:                                       # 12-11: they came back while words were held for them -> due now, once
        _hb = held_back_due(now)
        if _hb:
            _ids = {m["id"] for m in D}
            with _LK:
                D0 = _load()
                for x in D0["missions"]:
                    if x["id"] in {m["id"] for m in _hb}:
                        x["held_woke_t"] = now
                _save(D0)
            D += [m for m in _hb if m["id"] not in _ids]
    except Exception:
        pass
    return gw_hold_back(D, now)


# ------------------------------------------------------------------ 2026-12-10 GOODWILL PAUSE (goodwill overshoot audit:
# 11.01 of 6.00 USD free-help budget spent on 12-10 - the door was asked once, at admission, and free jobs then ran step after
# step for days with nothing looking at the budget again). Now, once today's free spend reaches the budget, a FREE job of a
# limited person (kino_economy.goodwill_limited) is PAUSED, never dropped: it keeps its status, its hold and its promise; its
# next time moves to when budget room comes back (kino_economy.goodwill_back_at - an honest time, not a guess), he is told
# once (his journal: the job, the new time, and the time he gave if it can no longer be kept), and it resumes by itself.
# Paid work (paid / a price card / a pre-check / a contract) is never paused by goodwill. Arithmetic only, no model.
def gw_free(m):
    """a job the free-help budget limits: unpaid (no payment, no price card, no pre-check hold, no contract) and its person
    limited (not the owner; a guest only with "goodwill_guests": "inside")"""
    if not m or m.get("paid") or m.get("ref") or m.get("pre") or m.get("contract"):
        return False
    try:
        import kino_economy as KE
        return KE.goodwill_limited(m.get("uid"))
    except Exception:
        return False


def gw_pause_state(now=None):
    """-> None (free work may run) or {"until", "why", ...} (kino_economy.goodwill_day_over)"""
    try:
        import kino_economy as KE
        return KE.goodwill_day_over(now)
    except Exception:
        return None


def gw_hold_back(D, now=None):
    """the due list without the free jobs paused for the budget; the newly paused ones are marked (one store write, outside
    any other lock of this module) and he is told once per pause"""
    now = now or time.time()
    # 2026-12-11 (owner: "budget restrictions should primarily determine whether Kino accepts a new assignment, not whether
    # he completes an assignment he has already accepted" - "free does not mean disposable"): the free-help budget decides at
    # the door (kino_economy admission) only. An ACCEPTED free job is never paused because shared goodwill was used
    # elsewhere; hard limits (provider, money, the spend guard's windows) still apply to every call. Old behaviour only with
    # "goodwill_pause_accepted": "on" in kino_economy_config.json.
    if not _cfg_on("goodwill_pause_accepted"):
        return D
    F = [m for m in D if gw_free(m)]
    if not F:
        return D
    st = gw_pause_state(None if abs(now - time.time()) < 5 else now)
    if not st:
        return D
    ids = set(m["id"] for m in F)
    try:
        gw_pause(ids, st["until"], st.get("why") or "", now)
    except Exception:
        pass
    return [m for m in D if m["id"] not in ids]


def _cfg_on(key):
    try:
        return str((json.load(open(CONFIG, encoding="utf-8")) or {}).get(key) or "").lower() == "on"
    except Exception:
        return False


WAIT_FLOOR_H = 12                # 2026-12-11: a job waiting on its person looks again at most twice a day by itself


def gw_pause(ids, until, why, now=None):
    """mark these free jobs paused until `until` (their next time moves there, never earlier than it was). -> the ids told"""
    now = now or time.time()
    until = float(until)
    told = []

    def f(d):
        for x in d["missions"]:
            if x["id"] not in ids or x["status"] not in OPEN or float(x.get("next_t") or 0) >= until - 1:
                continue
            p = x.get("gw_pause") or {}
            again = bool(p) and abs(float(p.get("until") or 0) - until) < 1800 and now - float(p.get("t") or 0) < 86400
            x["next_t"] = until
            x["gw_pause"] = {"t": p.get("t") if again else now, "until": until, "why": str(why)[:120]}
            if again:                          # woken again (a new word of theirs) inside the same pause: no second note
                continue
            x.setdefault("log", []).append({"t": now, "kind": "note", "text": (
                "PAUSED, not dropped: %s. The job, its plan and what is done are kept; it resumes by itself around %s." % (
                    why or "today's free-help budget is used up", _hhmm(until)))[:800]})
            x["log"] = x["log"][-60:]
            told.append((x.get("uid"), str(x.get("title") or x.get("what") or "")[:80], x.get("by")))
    try:
        _mut(f)                                # one write under the store lock; the journal notes after it (no lock held)
    except Exception:
        return []
    for uid, title, by in told:
        late = ((" The time I gave them (%s) can no longer be kept: tell them the new time honestly, once." % _hhmm(by))
                if by and float(by) < until else "")
        feedback(uid, "My free job \"%s\" is PAUSED, not dropped: the free-help budget shared by everyone is used up for "
                      "today. It resumes by itself around %s.%s Never say I am working on it before then; if they want it "
                      "sooner, the paid road is real (a price card)." % (title, _hhmm(until), late))
    return [t[1] for t in told]


# ------------------------------------------------------------------ 2026-12-09 QUICK LANE (owner: "a small client request
# should feel like ask -> done within minutes"). Measured before: the missions lane ran one sitting at a time, at least 600 s
# apart, with every due job in one block - small asks drifted (an avatar, polishing a local copy, never publishing). Now a job
# read as small and ready NOW (the same estimate reading admit() already makes - its "ready_now", never words matched) is
# marked "quick" and done by its own lane (kino_work.quick_now / the "quick" care): ONE job, a few steps, finished only when
# the result is seen at its real destination, else handed back to the missions lane with notes. Switch "quick_lane" in
# kino_economy_config.json ("on" / "off", read at call time; absent = off - nothing here changes behaviour while off).
CONFIG = os.path.join(HERE, "kino_economy_config.json")
QUICK_HOLD_S = 1200              # a quick sitting holds its job at most 20 min (a crash frees it after that)
QUICK_COOLDOWN_S = 900           # a job handed back by the quick lane is not taken by it again for 15 min
QUICK_MAX_TRIES = 2              # ... and at most twice in all; after that it is the missions lane's only
QUICK_ACCEPT = ("the result is seen at its real destination (the live page fetched and showing the change, the file posted "
                "in their chat, the email in the sent box) - a changed local copy alone is not done")


def quick_on():
    try:
        return str(json.load(io.open(CONFIG, encoding="utf-8")).get("quick_lane") or "off").strip().lower() == "on"
    except Exception:
        return False


def _quick_live(m):
    """marked quick, still open, and not handed back (the quick lane's to do, or doing)"""
    q = m.get("quick") or {}
    return bool(q) and m.get("status") in OPEN and int(q.get("tries") or 0) < QUICK_MAX_TRIES


def quick_running(m, now=None):
    q = m.get("quick_run") or {}
    return bool(q) and (now or time.time()) - float(q.get("t") or 0) < QUICK_HOLD_S


def quick_held(m, now=None):
    """the quick lane holds this job: it is doing it, or it is marked and the quick lane may still take it"""
    if m.get("status") not in OPEN:
        return False
    if quick_running(m, now):
        return True
    q = m.get("quick") or {}               # never starves: a mark the quick lane did not take in 20 min is everyone's again
    return bool(q) and int(q.get("tries") or 0) < QUICK_MAX_TRIES and not m.get("pending_verify") \
        and (now or time.time()) - float(q.get("t") or 0) < QUICK_HOLD_S


def has_quick(uid):
    """anti-abuse: one quick job per person at a time"""
    return any(m["uid"] == uid and _quick_live(m) for m in _load()["missions"])


def mark_quick(mid, by="estimate"):
    """a job becomes the quick lane's and due now (a follow-up read as small and ready, or their go). -> True if marked"""
    if not quick_on():
        return False
    def f(d):
        m = next((x for x in d["missions"] if x["id"] == mid), None)
        if m is None or m["status"] not in OPEN or m.get("pending_verify"):
            return False
        if any(x["uid"] == m["uid"] and x["id"] != mid and _quick_live(x) for x in d["missions"]):
            return False                       # this person already has a quick job: this one stays in the missions lane
        m["quick"] = {"t": time.time(), "by": str(by)[:60], "tries": 0}     # each new ask of theirs is a new try (the
        if not quick_running(m):                                          # 15-min cool-down after a hand-back still holds)
            m.pop("quick_run", None)
        if m["status"] == "waiting":           # their go / their new ask is the answer the job was waiting for
            m["status"] = "open"
        m["next_t"] = min(float(m.get("next_t") or 0), time.time())
        m["log"].append({"t": time.time(), "kind": "note", "text": "quick lane: small and ready now (%s)" % str(by)[:60]})
        m["log"] = m["log"][-60:]
        return True
    try:
        return bool(_mut(f))
    except Exception:
        return False


def _quick_join(mid, et, eb, by):
    """a joined ask (same project, revision, agreed change): its estimate is already running - when it reads small and ready,
    the job goes to the quick lane (no extra model call; its own thread, never in the reply's path)"""
    if not quick_on():
        return

    def w():
        et.join(30)
        if (eb.get("e") or {}).get("quick"):
            mark_quick(mid, by)
    threading.Thread(target=w, daemon=True).start()


ANSWERED_SYSTEM = """A job an assistant does for a person is about to be put on hold, waiting. Below: the job, what it would
wait for (often a question to the person), its recent history, and the conversation with the person (most recent last; any
language). Say whether the person ALREADY gave that answer, that information or that decision in the conversation, or
already told the assistant to go ahead (do it / publish it / send it) - so there is nothing to wait for from them.
A person who asked for a change to their OWN thing (their site, page, document, image, file) has already given the go to
make it and put it in place there - asking them again for a yes to publish it is waiting for nothing. What still needs
their own clear yes: spending money, a commitment to someone else, contacting someone in their name, sharing their details. A wait
for someone else (a supplier, a helper, a payment not made yet, a reply not received) is answered only if the conversation
shows it came. When unsure: false.
"accepted": true only when the job's result has already been put in front of them and their words after it take it as
finished - satisfied with it as it is, asking for nothing more on it (a thank-you while still asking for a change is not
acceptance; a yes to a step or a draft is not acceptance of the whole job).
JSON only: {"answered": false, "go": false, "accepted": false, "quote": "their own words that settle it, or empty"}"""
_ANSWERED_ASK = None             # tests put a stub here


def answered(mid, waits_for, ask=None):
    """-> {"answered", "go", "quote"}; nothing readable or no reply = {} (the wait stands). One haiku reading, no lock held."""
    m = get(mid) or {}
    if not m.get("cid"):
        return {}
    try:
        msgs = (json.load(io.open(os.path.join(HERE, "chats", m["cid"] + ".json"), encoding="utf-8")).get("msgs") or [])[-14:]
    except Exception:
        return {}
    if not any(x.get("role") == "user" for x in msgs):
        return {}
    try:
        conv = __import__("kino_one").transcript(msgs, n=14, lang=m.get("lang") or "fr")
    except Exception:
        conv = "\n".join("%s: %s" % (x.get("role"), " ".join(str(x.get("text") or "").split())[:400]) for x in msgs)
    hist = "\n".join("[%s] %s" % (x.get("kind"), str(x.get("text") or "")[:240]) for x in (m.get("log") or [])[-5:])
    ask = ask or _ANSWERED_ASK
    try:
        if ask is None:
            import robot_warm as W
            ask = lambda s, u: W.ask_json(s, u, models=("haiku",), timeout=30, log=os.path.join(HERE, "kino_missions.log"), warm=False)
        j = ask(ANSWERED_SYSTEM, "THE JOB: %s\n\nWHAT IT WOULD WAIT FOR: %s\n\nITS RECENT HISTORY:\n%s\n\nTHE CONVERSATION:\n%s" % (
            str(m.get("what") or "")[:700], " ".join(str(waits_for or "(not said)").split())[:600], hist or "(none)", str(conv)[-5000:]))
    except Exception:
        return {}
    if not isinstance(j, dict):
        return {}
    return {"answered": j.get("answered") is True, "go": j.get("go") is True, "accepted": j.get("accepted") is True,
            "quote": " ".join(str(j.get("quote") or "").split())[:300]}


_WB = {"busy": False}


def word_back_check(now=None):
    """12-11 scheduler step 3 (owner: "a customer supplies missing information: resume the relevant mission"). Before, a
    waiting job slept until its own time (up to 12 h) even when the person had answered. Now: a waiting job whose person wrote
    or sent a file AFTER the job's last move is read again (the same answered() reading, one cheap call, in the background);
    answered or a go -> the wait is lifted and the job is ready now. Once per new word; a word that answers nothing changes
    nothing. Called from due() - reconciliation, so a restart or a missed hook loses nothing."""
    now = now or time.time()
    if _WB["busy"]:
        return []
    cand, cache = [], {}
    for m in _load()["missions"]:
        if m["status"] != "waiting" or not m.get("cid") or m.get("pending_verify"):
            continue
        if m["cid"] not in cache:
            try:
                c = json.load(open(os.path.join(HERE, "chats", m["cid"] + ".json"), encoding="utf-8"))
                cache[m["cid"]] = max([float(x.get("t") or 0) for x in c.get("msgs") or []
                                       if x.get("role") in ("user", "doc", "image", "show")] or [0])
            except Exception:
                cache[m["cid"]] = 0.0
        wt = cache[m["cid"]]
        moved = max([float(e.get("t") or 0) for e in m.get("log") or [] if e.get("kind") in ("tell", "status")] or [0])
        if wt > moved and wt > float(m.get("word_seen_t") or 0) and now - float(m.get("word_try_t") or 0) >= WORD_RETRY_S:
            cand.append((m["id"], wt))
    if not cand:
        return []
    W = dict(cand)
    # 12-11 (owner point 5): the word counts as SEEN only once its reading succeeded (recheck_waits sets word_seen_t); a reading
    # that failed (provider down, bad answer) is tried again for THAT job after WORD_RETRY_S - other people are not held back
    _mut(lambda d: [x.__setitem__("word_try_t", now) for x in d["missions"] if x["id"] in W])

    def run():
        try:
            recheck_waits(only=set(W), again=True, seen=W)
        except Exception:
            pass
        finally:
            _WB["busy"] = False
    _WB["busy"] = True
    import threading
    threading.Thread(target=run, daemon=True).start()
    return list(W)


WORD_RETRY_S = 600


def recheck_waits(only=None, again=False, seen=None):
    """2026-12-09: jobs put in "waiting" BEFORE the answered() reading existed (or before its own-thing rule) are read once
    the same way - a wait for a go they already gave is lifted (status open, their words in a note). Each job read once
    ("wait_rechecked" mark). -> [(mid, lifted, quote)]"""
    out = []
    for m in [x for x in _load()["missions"] if x["status"] == "waiting" and (again or not x.get("wait_rechecked"))
              and (only is None or x["id"] in only)]:
        # what it waits for = the question he put to them (as update() reads it), never the old refusal reason (that one
        # carries the earlier verdict - "refused by authority" - and the reading just repeated it)
        why = next((str(e.get("text") or "") for e in reversed(m.get("log") or []) if e.get("kind") == "tell"), "") or next(
            (str(e.get("why") or "") for e in reversed(m.get("log") or []) if e.get("kind") == "status"), "")
        aw = answered(m["id"], why)
        if not aw:                             # 12-11 (owner point 5): the reading failed - nothing is marked, it is read again
            out.append((m["id"], None, ""))    # later (word_back_check's retry for this job only)
            continue

        def mark(d, mid=m["id"]):
            for x in d["missions"]:
                if x["id"] == mid:
                    x["wait_rechecked"] = time.time()
                    if seen and mid in seen:
                        x["word_seen_t"] = max(float(x.get("word_seen_t") or 0), float(seen[mid]))
        _mut(mark)
        lift = bool(aw.get("answered") or aw.get("go") or aw.get("accepted"))
        if aw.get("accepted"):
            # 2026-12-17 (owner review pt 2: "close the mission after acceptance and stop discussing it"; a sim job got
            # "parfait, c'est exactement ca", was read as "go on", and the same picture went out 5 more times). One record:
            # the acceptance sits on the job itself; the next sitting closes it with their words as the evidence.
            _q = str(aw.get("quote") or "")[:300]
            _mut(lambda d, mid=m["id"]: [x.__setitem__("accepted", {"t": time.time(), "quote": _q}) for x in d["missions"]
                                         if x["id"] == mid])
            update(m["id"], status="open", next_h=0, note="THEY ACCEPTED IT: \"%s\". In their eyes the job is finished. Close "
                   "it now (done) with their words as the evidence - send nothing more about it, no new copy of what they have "
                   "already, unless they ask for something new." % _q)
        elif lift:
            update(m["id"], status="open", next_h=0, note="the wait is lifted - they already said it in the conversation: \"%s\". "
                   "Do not ask them again; go on with the job now." % str(aw.get("quote") or "")[:300])
        out.append((m["id"], lift, aw.get("quote") or ""))
    return out


def quick_due(now=None, skip=()):
    """the quick jobs the quick lane can take now, oldest mark first"""
    now = now or time.time()
    if not quick_on():
        return []
    Q = [m for m in _load()["missions"] if m.get("quick") and m["status"] in ("open", "working")
         and float(m.get("next_t") or 0) <= now and not quick_running(m, now) and not m.get("pending_verify")
         and int((m.get("quick") or {}).get("tries") or 0) < QUICK_MAX_TRIES
         and now - float(m.get("quick_back_t") or 0) >= QUICK_COOLDOWN_S and m["id"] not in set(skip or ())]
    Q = gw_hold_back(Q, now)                   # 2026-12-10: a free job paused for the budget waits here too
    return sorted(Q, key=lambda m: float((m.get("quick") or {}).get("t") or 0))


def quick_claim(mid, now=None):
    """the quick sitting takes its one job (under the lock: never two sittings on it). -> True if taken"""
    now = now or time.time()

    tok = _sit_token()

    def f(d):
        m = next((x for x in d["missions"] if x["id"] == mid), None)
        if m is None or not m.get("quick") or m["status"] not in ("open", "working") or quick_running(m, now) \
                or int(m["quick"].get("tries") or 0) >= QUICK_MAX_TRIES:
            return False
        # 12-11 review point 2: ONE ownership rule for both lanes. 12-12 (owner point 4): the rule is per JOB - the quick
        # sitting claims this job; another sitting may work on the same person's OTHER jobs at the same time
        o = _who(m)
        C = _live_claims(d, now)
        if not o or (mid in C and C[mid].get("tok") != tok) or _waits_on(m, d):
            return False
        C[mid] = {"t": now, "tok": tok, "o": o, "quick": mid}
        d["sit_claims"] = C
        m["quick_run"] = {"t": now}
        m["quick"]["tries"] = int(m["quick"].get("tries") or 0) + 1
        return True
    try:
        return bool(_mut(f))
    except Exception:
        return False


def quick_renew(mid):
    """12-11 (concurrency audit): the quick hold (20 min) was never renewed - a long sitting lost it and the missions lane
    could take the job while it was still being worked. Each step renews it; a crash still frees it 20 min after the last step.
    12-11 review point 2: renews the PERSON claim too -> False when either hold was lost (the sitting stops at once)"""
    tok = _sit_token()

    def f(d):
        m = next((x for x in d["missions"] if x["id"] == mid), None)
        if m is None or not m.get("quick_run"):
            return False
        o = _who(m)
        C = d.setdefault("sit_claims", {})
        c = C.get(mid)
        if not o or (c and c.get("tok") != tok and _claim_live(c)):
            return False
        C[mid] = {"t": time.time(), "tok": tok, "o": o, "quick": mid}
        m["quick_run"] = {"t": time.time()}
        return True
    try:
        return bool(_mut(f))
    except Exception:
        return False                           # fail closed: a hold that cannot be renewed is not assumed


def quick_end(mid, steps=None, why=""):
    """the quick sitting ends. Closed done (its checks passed in update) -> nothing more. Still open -> handed back to the
    missions lane, due now, with what this sitting did - it never says done for it. -> "done" | "handed back" | "" """
    now = time.time()
    S = [s for s in (steps or []) if isinstance(s, dict)]
    did = "; ".join("%s %s -> %s" % (s.get("action"), str(s.get("detail") or "")[:70], str(s.get("seen") or "")[:90].replace("\n", " "))
                    for s in S[-6:])

    def f(d):
        m = next((x for x in d["missions"] if x["id"] == mid), None)
        if m is None:
            return ""
        m.pop("quick_run", None)
        if m["status"] not in OPEN:
            m.pop("quick", None)
            return "done" if m["status"] == "done" else str(m["status"])
        if m.get("pending_verify"):            # finished work waits for its independent look: kept as it is
            m.pop("quick", None)
            return "pending verification"
        m["quick_back_t"] = now
        m["quick"] = dict(m.get("quick") or {}, back=round(now), tries=QUICK_MAX_TRIES)   # the missions lane carries it from
        #                                                        here (a new ask of theirs can mark it again, after the cool-down)
        if m["status"] != "waiting":
            m["next_t"] = now
        m["log"].append({"t": now, "kind": "note", "text": ("quick lane handed it back, NOT done (%s, %d steps): %s" % (
            str(why or "not finished and verified at its destination")[:120], len(S), did or "nothing done"))[:800]})
        m["log"] = m["log"][-60:]
        return "handed back"
    try:
        return _mut(f) or ""
    except Exception:
        return ""


LEVELS = ("attempted", "produced", "verified", "fulfilled", "delivered")
VERIFY_RETRY_H = 0.5


def _ask_now(m):
    """2026-12-16 (ONE KINO #4: the independent look judged work against the FIRST ask - a job asked for "just a few ideas"
    later would pass with the full list): the ask as it stands now - the first words, the agreed changes and understanding,
    and their words since the job began (newest wins)"""
    s = str(m.get("what") or "")[:1200]
    try:
        _ub = understanding_block(m)
        if _ub:
            s += "\nAS IT STANDS NOW (agreed changes, understanding): " + _ub[:1200]
    except Exception:
        pass
    try:
        c = json.load(open(os.path.join(HERE, "chats", m.get("cid", "") + ".json"), encoding="utf-8")).get("msgs") or []
        w = [str(x.get("text") or "")[:200] for x in c if x.get("role") == "user" and float(x.get("t") or 0) >= float(m.get("t") or 0) - 1800]
        if w:
            s += "\nTHEIR WORDS SINCE THE JOB BEGAN (oldest first; a later wish replaces an earlier one): " + " | ".join(w[-6:])
    except Exception:
        pass
    return s


def must_verify(m):
    """2026-12-08 (owner: "for paid, consequential or complex missions, mandatory verification must fail closed"): the jobs
    whose close NEEDS the independent look - money is involved, other hands work on it, or it is a job of several steps /
    several things to see. Read from the job's own facts, never from its words."""
    m = m or {}
    return bool(m.get("paid") or m.get("eur") or m.get("ref") or m.get("budget_eur") or m.get("contract") or m.get("route")
                or float((m.get("depth") or {}).get("c") or 0) >= 0.5
                or len(m.get("plan") or []) >= 4 or len(m.get("done_when") or []) >= 2
                or _quick_live(m) or bool(m.get("quick_run")))      # 12-09 quick lane: "done in minutes" is always looked at


def level_of(m):
    """where a job REALLY stands - five different things, never mixed up:
    attempted (he tried) < produced (something exists) < verified (an independent look saw it work) < fulfilled (verified AND
    it is what the person wanted) < delivered (fulfilled, closed, and proven in the person's hands)."""
    m = m or {}
    lv = m.get("level") if m.get("level") in LEVELS else ""
    if not lv:
        lv = "produced" if any(x.get("kind") in ("verify", "tell") for x in m.get("log") or []) else "attempted"
    if lv == "fulfilled" and m.get("status") == "done" and delivered(m.get("id")):
        lv = "delivered"
    return lv


RUNGS = ("nothing yet", "prepared", "completed", "verified", "queued for their chat", "held for their return", "reported in their chat",
         "delivered in their chat", "opened by them")


def job_items(mid, msgs):
    """2026-12-17 (customer test 4): everything of this job that reached their chat - file messages AND pictures sent as media
    on his own message (job-tagged, or within 30 s of a file of the job). Seeing only file messages, he apologised three times
    for a Facebook square she already had and sent it again after her goodnight. Never raises."""
    try:
        fs = [x for x in msgs or [] if x.get("role") == "file" and x.get("for_mission") == mid]
        _ft = [float(x.get("t") or 0) for x in fs]
        for x in msgs or []:
            if x.get("role") == "ai" and isinstance(x.get("media"), list) and x["media"] and (
                    x.get("mission") == mid or any(abs(float(x.get("t") or 0) - t) < 30 for t in _ft)):
                fs = fs + [{"t": x.get("t"), "sha": md.get("sha") or "", "name": ("picture %s" % str(md.get("src") or md.get("title"))[:60]) if (
                    md.get("src") or md.get("title")) else "picture %sx%s shown in your message" % (md.get("w") or "?", md.get("h") or "?")}
                           for md in x["media"] if isinstance(md, dict)]
        return sorted(fs, key=lambda x: float(x.get("t") or 0))
    except Exception:
        return []


def given_before(mid, sha):
    """2026-12-17 (owner review pt 2: the same picture went out 5 times): -> the time this exact file (by content) already
    reached their chat for this job, or 0. Read from the chat itself (job_items), the one record of what was delivered."""
    if not sha:
        return 0
    m = get(mid) or {}
    try:
        msgs = json.load(open(os.path.join(HERE, "chats", m.get("cid", "") + ".json"), encoding="utf-8")).get("msgs") or []
    except Exception:
        return 0
    return next((float(x.get("t") or 0) or 1.0 for x in job_items(mid, msgs) if x.get("sha") == sha), 0)


def evidence_rung(m, msgs=None):
    """2026-12-16 (owner #7 "his words must reflect verified operational reality"; 12-15 a queued word the app then held was
    read as "already in your chat"): ONE answer, read only from structured records, to "how far did this job's result really
    get?" - shared by the chat prompt (chat_line), the claim check (kino_work.acts_check) and the desk. -> (rung, proof).
    prepared = something exists (a file, a log step) | completed = he closed it | verified = an independent look saw it |
    queued / held = words on their way or kept back | delivered = a report or a file of the job proven in their chat (rid
    landed / file message) | seen = they opened the chat after it landed. Never raises."""
    m = m or {}
    mid = m.get("id") or ""
    rung, proof = "nothing yet", "no step logged"
    try:
        L = m.get("log") or []
        if L or os.path.isdir(os.path.join(HERE, "jobs", mid)):
            rung, proof = "prepared", "work logged (%d steps)" % len(L)
        if m.get("status") == "done":
            rung, proof = "completed", "closed by him"
        if (m.get("level") or "") in ("verified", "fulfilled", "delivered"):
            rung, proof = "verified", "independent look: %s" % m.get("level")
        _H = [h for h in m.get("held_tells") or [] if h.get("state") in ("pending", "queued", "held")]
        if _H:
            rung, proof = ("held for their return", "%d word(s) kept back, not told yet" % len(_H))
        if msgs is None:
            try:
                msgs = json.load(open(os.path.join(HERE, "chats", m.get("cid", "") + ".json"), encoding="utf-8")).get("msgs") or []
            except Exception:
                msgs = []
        fs = job_items(mid, msgs)
        land = delivered(mid)
        t_user = max([float(x.get("t") or 0) for x in msgs if x.get("role") == "user"] or [0.0])
        extra = []
        if land:
            extra.append("a report of this job landed in their chat (a report is the result only if it carried it)")
        if fs:
            t_in = max(float(x.get("t") or 0) for x in fs)
            rung, proof = "delivered in their chat", "%d file(s) of this job in their chat: %s" % (
                len(fs), ", ".join(str(x.get("name") or "?")[:40] for x in fs[-3:]))
            _op = [x for x in fs if x.get("opened_t")]   # 12-16 (owner): a later message is NOT proof the file was opened
            if _op:
                rung, proof = "opened by them", proof + " - their app fetched it (%s %s)" % (
                    _op[-1].get("opened_how") or "opened", _ago(float(_op[-1]["opened_t"])))
            elif t_user > t_in:
                proof += " - they wrote after it, but no record shows they opened it"
        elif land and not _H and rung != "verified":
            rung = "reported in their chat"
            proof = "progress/report words landed, no file"
        elif not _H and not land and any(x.get("kind") == "tell" for x in L[-6:]):
            rung, proof = "queued for their chat", "sent to the app, not yet proven in their chat"
        if _H and rung not in ("held for their return",):
            extra.append("%d later word(s) kept back, not told yet" % len(_H))
        if rung == "reported in their chat":
            extra = [x for x in extra if not x.startswith("a report of this job landed")]
        if extra:
            proof += "; " + "; ".join(extra)
    except Exception as e:
        proof = "evidence not read (%s)" % str(e)[:40]
    return rung, proof


def evidence_line(uid):
    """every job of this person with its evidence rung - for any faculty about to speak of their work"""
    out = []
    for m in (for_uid(uid) or [])[-8:]:
        r, p = evidence_rung(m)
        out.append("%s \"%s\": %s (%s)" % (m.get("id"), str(m.get("what") or "")[:70], r, p))
    return ("WHAT REALLY REACHED THEM, per job (from the app's records - speak of a result only up to its rung; prepared is "
            "not sent, queued is not received): " + " | ".join(out)) if out else ""


def success(m):
    """a job counts as a success ONLY when an independent look saw it (verified / fulfilled / delivered) and it is closed done.
    'done' on his own word is not a success."""
    return (m or {}).get("status") == "done" and level_of(m) in ("verified", "fulfilled", "delivered")


def _chat_files_line(m):
    """12-11 review point 4 (a site fix delivered as a zip in the chat; the second look kept asking for 'proof the zip is
    attached' it could not see): the files the APP put in this person's chat since the job opened - a fact from the chat
    store, not his words - go into the record the second look reads"""
    try:
        c = json.load(open(os.path.join(HERE, "chats", m["cid"] + ".json"), encoding="utf-8"))
        t0 = float(m.get("t") or 0)
        fs = []
        for x in c.get("msgs") or []:
            if x.get("role") != "file":
                continue
            fm = str(x.get("for_mission") or "")
            tx = float(x.get("t") or x.get("ts") or 0)
            tx = tx / 1000.0 if tx > 1e11 else tx
            if fm == m.get("id") or (tx and tx >= t0):
                fs.append("%s%s" % (x.get("name") or "?", "" if fm in ("", m.get("id")) else " (sent for job %s)" % fm))
        fs += [x["name"] for x in job_items(m.get("id"), c.get("msgs") or []) if str(x.get("name") or "").startswith("picture")]
        fs = list(dict.fromkeys(fs))           # 12-17 (customer test 4): pictures he showed too - this look missed the square
                                               # and sent it back to be given a fifth time
        return ["FILES IN THEIR CHAT since this job opened (the app put them there): " + ", ".join(fs[-10:])] if fs else []
    except Exception:
        return []


def retry_pending(now=None):
    """the jobs whose finished work waits for its independent look (it could not run): the look is tried again, WITHOUT redoing
    the work. -> [(mission id, answer)]"""
    now = now or time.time()
    out = []
    for m in _load()["missions"]:
        pv = m.get("pending_verify")
        if not pv or m.get("status") not in OPEN or float(pv.get("next") or 0) > now:
            continue
        n = int(pv.get("tries") or 0) + 1
        r = update(m["id"], status="done", tell=pv.get("tell") or "", note="independent look tried again (try %d)" % n)
        out.append((m["id"], r))
        # 12-11 review point 4 (a job's close was refused - its checks were logged on a sibling record - and retried every
        # minute for an hour): still open after the try -> the next try waits longer; after 3 the job goes back to his desk
        m2 = get(m["id"]) or {}
        if m2.get("status") in OPEN and (m2.get("pending_verify") or {}).get("t") == pv.get("t"):
            def f(d, mid=m["id"], n=n):
                for x in d["missions"]:
                    if x["id"] == mid and x.get("pending_verify"):
                        if n >= 3:
                            x.pop("pending_verify", None)
                            x["next_t"] = now
                        else:
                            x["pending_verify"]["tries"] = n
                            x["pending_verify"]["next"] = now + (600, 1800)[min(n, 2) - 1]
            _mut(f)
            if n >= 3:
                update(m["id"], note="its close was refused 3 times (%s) - back on the desk: check it yourself and close it "
                                     "with what you saw, or say what is missing" % str(r)[:160], keep_time=True)
    return out


def delivered(mid):
    """2026-12-07: True when a report of this job is proven in the member's chat (kino_missions_delivery.log says LANDED)"""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "kino_missions_delivery.log"), encoding="utf-8",
                  errors="replace") as f:
            return any((" %s LANDED" % mid) in ln for ln in f)
    except Exception:
        return False


# 2026-12-08 DEEP UNDERSTANDING (owner: "dynamic problem representation" - original request, objective, confirmed facts,
# assumptions, requirements, constraints, people/resources, capabilities, risks/permissions, deliverables, success criteria,
# changes, evidence; "extend the existing mission and memory architecture rather than introduce duplicate project stores").
# Already on the job: what (the original request), objective, done_when (success), log verify lines (evidence), road/failed.
# New here, one dict: the rest. confirmed vs assumed are kept apart; an assumption he checks moves to facts.
U_KEYS = {"facts": "confirmed by them or by evidence", "assumptions": "my guesses, not confirmed yet",
          "requirements": "what they want / prefer", "constraints": "money, time, means, rules, dependencies",
          "people": "people, places, accounts, resources involved", "missing": "what I lack (information they surely have, "
          "a tool, a permission)", "risks": "what could go wrong, permissions needed", "deliverables": "what I agreed to hand over"}


def confirmed_guesses(old, new):
    """the assumptions that a confirmed fact now settles - by meaning (kino_recall), computed OUTSIDE the store lock"""
    A = list((new.get("assumptions") if isinstance(new.get("assumptions"), list) else None) or (old or {}).get("assumptions") or [])
    F = new.get("facts") if isinstance(new.get("facts"), list) else (old or {}).get("facts") or []
    if not A or not F:
        return set()
    try:
        import kino_recall as _R
        out = set()
        for a in A:
            sc = _R.similar(a, F)
            if sc and max(sc) >= 0.8:
                out.add(" ".join(str(a).split())[:180])
        return out
    except Exception:
        return set()


def merge_understanding(old, new, drop=()):
    out = dict(old or {})
    for k in U_KEYS:
        v = new.get(k)
        if isinstance(v, str) and v.strip():
            v = [v]
        if isinstance(v, list):
            vv = [" ".join(str(x).split())[:180] for x in v if str(x).strip()][:8]
            if vv:
                out[k] = vv
    if drop:                                              # a guess now confirmed is no longer a guess
        out["assumptions"] = [a for a in out.get("assumptions") or [] if a not in drop]
    out["t"] = time.time()
    return out


def _change(c):
    k = str(c.get("kind") or "scope").strip().lower()
    return {"t": time.time(), "what": " ".join(str(c.get("what")).split())[:240],
            "kind": k if k in ("scope", "cost", "deadline", "permission", "objective") else "scope",
            "approved": c.get("approved") if isinstance(c.get("approved"), bool) else None,
            "by": str(c.get("by") or "")[:40]}


def understanding_block(m):
    """the job as he understands it now - confirmed apart from guessed, what is missing, changes still waiting for a yes"""
    u, L = m.get("understanding") or {}, []
    for k, lab in (("facts", "CONFIRMED"), ("assumptions", "MY ASSUMPTIONS (check before they matter)"),
                   ("requirements", "THEY WANT"), ("constraints", "CONSTRAINTS"), ("people", "PEOPLE/RESOURCES"),
                   ("deliverables", "AGREED DELIVERABLES"), ("risks", "RISKS/PERMISSIONS")):
        if u.get(k):
            L.append("%s: %s" % (lab, "; ".join(u[k])))
    if u.get("missing"):
        L.append("MISSING: %s - what only they know: ONE plain question in your tell beats a long search; what is public: look "
                 "it up; a small reversible guess: make it and say so." % "; ".join(u["missing"]))
    wait = [c for c in (m.get("changes") or []) if c.get("approved") is False]
    if wait:
        L.append("CHANGES WAITING FOR THEIR YES (do not work on them, do not charge for them until they agree): " +
                 "; ".join("%s (%s)" % (c["what"], c["kind"]) for c in wait[-3:]))
    if not u and float((m.get("depth") or {}).get("c") or 0) >= 0.5:
        L.append("(no understanding written yet: in your mission action give \"understanding\" {facts, assumptions, "
                 "requirements, constraints, people, missing, risks, deliverables} - only what you know)")
    return "\n".join(L)


def update(mid, tell="", status=None, note="", next_h=None, title="", stage="", plan=None, step=None, cards=False,
           choices_=None, verified="", objective="", done_when=None, road="", failed="", root_cause="", strategies=None,
           experiment="", understanding=None, change=None, route=None, give=None, later=False, held_said=False, terms="", keep_time=False, now_=False,
           lang_ok=False, after=None, team=None):
    """his step on a mission -> a sentence for him. tell = words for the person (their chat + a push).
    title / stage (2026-11-12, owner: "the client has no estimate, it leaves him with questions"): the job card they see -
    a short name of the job and where it stands, in their language; next_t is the "next update around" time on it."""
    if getattr(_SES, "kind", None) in ("missions", "quick"):   # 12-11 isolation audit: a second line of defence - another
        _o, _m = getattr(_SES, "owner", None), get(str(mid or ""))   # person's job is never changed from a sitting that does
        if _m and (not _o or _who(_m) != _o):                 # not hold them
            return "not done: %s is another person's job - it has its own session" % mid
        if _m and _held_other(_m["id"]):
            return "not done: another sitting of yours is working on %s right now - leave it to that sitting" % mid
    if after is not None:                      # 12-12 (owner point 4): this job waits until those of theirs are finished
        _A = [str(a).strip() for a in (after if isinstance(after, list) else [after]) if str(a or "").strip()]

        def _af(d):
            M = {x["id"]: x for x in d["missions"]}
            me = M.get(mid)
            if not me:
                return
            me["after"] = [a for a in _A if a in M and a != mid and _who(M[a]) == _who(me)][:4]
        _mut(_af)
    if str(terms or "").strip():               # 12-11 (owner: free must be a choice, not what happens when nobody decided)
        _tw = str(terms).strip()
        _mut(lambda d: [x.__setitem__("terms", {"said": _tw[:200], "t": time.time()}) for x in d["missions"] if x["id"] == mid])
    # plan / step (2026-11-12, owner: "a check list - what is already done and what is left"): the job's 3-6 steps in
    # their words, and how many are done
    # objective / done_when / road / failed (2026-12-07, owner: ARCHITECTURE OF ADAPTIVE INTELLIGENCE - "understand the objective
    # -> ... -> verify -> adapt if necessary -> retain validated skills"): the job's REAL objective and how he will SEE it worked,
    # the road he is on now, and each road that failed with why - kept as data on the job, so the next session switches road
    # instead of retrying the same one, the close is checked against done_when, and kino_skills learns from it
    if objective or done_when or road or failed or root_cause or strategies or experiment:
        def _ad(d):
            m = next((x for x in d["missions"] if x["id"] == mid), None)
            if m is None:
                return
            if objective:
                m["objective"] = " ".join(str(objective).split())[:300]
            if isinstance(done_when, list) and done_when:
                m["done_when"] = [" ".join(str(p).split())[:140] for p in done_when if str(p).strip()][:6]
                m["done_when_src"] = "him"
            if failed:
                m["failed"] = ((m.get("failed") or []) + [{"road": m.get("road") or "", "why": " ".join(str(failed).split())[:200],
                                                           "t": time.time()}])[-8:]
                m["road"] = ""
            if road:
                m["road"] = " ".join(str(road).split())[:200]
            # 2026-12-08 GENIUS (owner: root causes not symptoms, competing strategies compared by evidence/cost/risk, an
            # experiment, abandon his own idea when evidence says so) - kept as data so the next session builds on it
            if root_cause:
                m["root_cause"] = " ".join(str(root_cause).split())[:300]
            if isinstance(strategies, list) and strategies:
                m["strategies"] = [" ".join(str(x).split())[:220] for x in strategies if str(x).strip()][:4]
            if experiment:
                m["experiment"] = " ".join(str(experiment).split())[:240]
        _mut(_ad)
    _tm_said = ""
    if team:                                   # 12-19 (owner: "delegate client builds to Muse and Dot"): parts to the team
        _tm_said = team_send(mid, team)
    if isinstance(route, list) and route:
        _rt = clean_route(route)

        def _ro(d):                            # 2026-12-08 APPLIED + DELEGATION: which means does which part of the job
            m = next((x for x in d["missions"] if x["id"] == mid), None)
            if m is not None and _rt:
                m["route"] = _rt
        _mut(_ro)
    if isinstance(understanding, dict) or isinstance(change, dict):
        _drop = confirmed_guesses((get(mid) or {}).get("understanding"), understanding) if isinstance(understanding, dict) else set()

        def _un(d):                            # 2026-12-08 DEEP UNDERSTANDING: the job's living representation
            m = next((x for x in d["missions"] if x["id"] == mid), None)
            if m is not None:
                if isinstance(understanding, dict):
                    m["understanding"] = merge_understanding(m.get("understanding"), understanding, _drop)
                if isinstance(change, dict) and str(change.get("what") or "").strip():
                    m["changes"] = ((m.get("changes") or []) + [_change(change)])[-12:]
        _mut(_un)
    if title or stage or plan or step is not None:
        def _ts(d):
            m = next((x for x in d["missions"] if x["id"] == mid), None)
            if m is not None:
                if title:
                    m["title"] = " ".join(str(title).split())[:60]
                if stage:
                    m["stage"] = " ".join(str(stage).split())[:110]
                if isinstance(plan, list) and plan:
                    m["plan"] = [" ".join(str(p).split())[:70] for p in plan if str(p).strip()][:6]
                if step is not None:
                    try:
                        m["step"] = max(0, min(int(step), len(m.get("plan") or [])))
                    except Exception:
                        pass
        _mut(_ts)
    _wait_msg = ""
    if status == "waiting" and quick_on() and not give:   # 12-11 (bug_fix t5): a delivery with a file is never erased as a question
        # 2026-12-09 (measured: a job went to "waiting", next news in 24 h, over a question the person had ALREADY answered):
        # before a job waits on them, one cheap reading of the conversation - answered already, or they said go -> no wait,
        # no question sent; he is told their words and goes on now (outside every lock; any doubt = the wait stands)
        _aw = answered(mid, tell or note)
        # 2026-12-18 (watch: one Providence job was forced back open 16 times in a day by this reading - each time the desk found
        # no yes, asked again, was overruled again: 56 sittings re-checking the same page, other jobs late): after 2 overrides in
        # 12 h with the job still asking, the reading has not helped - the wait stands
        _ovr = sum(1 for h in ((get(mid) or {}).get("log") or [])
                   if time.time() - float(h.get("t") or 0) < 12 * 3600 and "question NOT sent, already answered" in str(h.get("text") or ""))
        if _ovr >= 2:
            _aw = {}
        if _aw.get("answered") or _aw.get("go"):
            status = "open"
            if tell:
                note = ((note + " | ") if note else "") + "question NOT sent, already answered: " + str(tell)[:300]
                tell = ""
            if next_h is None or float(next_h or 0) > 0.25:
                next_h = 0.25
            _wait_msg = (" - NOT put in waiting and nothing asked: in the conversation they already %s: \"%s\". Use it and go on "
                         "with the job now." % ("said go" if _aw.get("go") and not _aw.get("answered") else "answered",
                                                str(_aw.get("quote") or "")[:300]))
    _held_msg = ""
    if later and tell:                         # 12-11 (owner): what never waits - a delivery, an ending, a time already due
        _mh = get(mid) or {}
        _byh = float(_mh.get("by") or 0)
        if give or status in ("done", "stuck", "cancelled") or (_byh and _byh - time.time() < 3600):
            later = False
            _held_msg = " - NOT held: %s never waits for their return, it went out now" % (
                "a delivery" if give else ("the end of the job" if status in ("done", "stuck", "cancelled")
                                           else "news at the time you gave them"))
    if later and tell and not give:            # 12-11 (owner): a word that can wait for them is kept for their return
        with _LK:
            D0 = _load()
            for m in D0["missions"]:
                if m["id"] == mid:
                    m.setdefault("held_tells", []).append({"t": time.time(), "text": str(tell)[:1500], "hid": _hid(),
                                                           "kind": "his", "state": "pending"})
                    m["held_tells"] = _held_trim(m["held_tells"])
                    m["log"].append({"t": time.time(), "kind": "held", "text": str(tell)[:300]})
                    _save(D0)
                    _held_msg = " - your words are HELD for their return (not sent); your chat sees them when they come back"
                    tell = ""
                    break
    _owed = bool((get(mid) or {}).get("held_tells")) or bool(held_said)
    # 2026-12-12 (review of 81b69d26: "held information can be marked as communicated before the message has reached the
    # customer"): owed words are never cleared on intent. A report that carries them gets an id (rid); they become "queued"
    # under it, and end only when that report LANDS in their chat (report_landed). A report that never lands gives them back
    # (report_failed / reconcile_held). What carries them: held_said (his message covers the person's owed words, all jobs),
    # the job's end (its final report), and - for ORDINARY progress kept by the app - a later word of the same job. His own
    # "later" words (a warning, a decision, a question) are never replaced by mere progress: they wait for held_said.
    _rid = __import__("uuid").uuid4().hex[:12]
    _covers = []
    if held_said and not tell:                 # his word: the conversation itself already told them
        with _LK:
            D0 = _load()
            _m0 = next((x for x in D0["missions"] if x["id"] == mid), None)
            if _m0 is not None:
                _ch = False
                for x in D0["missions"]:
                    if x.get("cid") != _m0.get("cid"):
                        continue
                    _pend = [h for h in x.get("held_tells") or [] if h.get("state", "pending") == "pending"]
                    if _pend:
                        x["log"].append({"t": time.time(), "kind": "note", "text": "owed words covered in the conversation "
                                         "(his word): " + " | ".join(str(h.get("text"))[:120] for h in _pend)[:400]})
                        x["held_past"] = (x.get("held_past") or [])[-5:] + [{"t": time.time(), "text": str(h.get("text"))[:300],
                                                                             "how": "conversation"} for h in _pend][-6:]
                        x["held_tells"] = [h for h in x.get("held_tells") or [] if h not in _pend]
                        _ch = True
                if _ch:
                    _save(D0)
    elif tell and not later:
        with _LK:
            D0 = _load()
            _m0 = next((x for x in D0["missions"] if x["id"] == mid), None)
            if _m0 is not None:
                _end = status in ("done", "stuck", "cancelled")
                _ch = False
                for x in D0["missions"]:
                    if x.get("cid") != _m0.get("cid"):
                        continue
                    for h in x.get("held_tells") or []:
                        if h.get("state", "pending") != "pending":
                            continue
                        if held_said or (x["id"] == mid and (_end or h.get("kind") == "progress")):
                            h.update(state="queued", rid=_rid, qt=time.time(),
                                     how="told" if (held_said or _end) else "superseded")
                            h.setdefault("hid", _hid())
                            if held_said or _end:      # only words it TELLS make it a "brings owed words" report; replaced
                                _covers.append([x["id"], h["hid"]])     # progress rides on its rid (landed/held/failed)
                            _ch = True
                if _ch:
                    _save(D0)
    out = {}
    _dupmsg = _held_msg
    if tell and not give:                      # 12-11 (file test): files handed over are news - never held as a repeat
        _m0 = get(mid)
        if _m0 is not None:
            # 2026-11-12 (a member chat): two missions for one ask -> the same replies pasted twice, 4 min apart. A report that
            # repeats the one still showing in this chat (each mission's LAST report - a newer one within 15 min replaces
            # the older bubble) in the last 6 h does not go out again, and is not logged as told.
            _lasts = []
            for m in _load()["missions"]:
                if m["cid"] == _m0["cid"]:
                    T = [x for x in m["log"] if x["kind"] == "tell"]
                    if T:
                        _lasts.append(dict(T[-1], _mid=m["id"]))
            # 2026-11-22 (watch: a member's 13:54 "still waiting, update around 17:00" was blocked as a repeat of 11:51 and he
            # missed the promised 14:30 news): the guard is for TWO jobs pasting the same text; the same job saying "still
            # waiting" again later, with a new time, is news - only a near-copy within 30 min of its own last report is held
            _dup = next((x for x in _lasts if _alike(tell, x["text"], 0.90) and (
                (x["_mid"] != mid and time.time() - x["t"] < 6 * 3600) or (x["_mid"] == mid and time.time() - x["t"] < 1800))), None)
            if _dup is not None:
                _dupmsg = " - NOT sent: this chat already has the same report (%s), no need to say it twice" % _ago(_dup["t"])
                note = ((note + " | ") if note else "") + "unsent repeat: " + str(tell)[:300]
                tell = ""
    if tell and not give and status not in ("done", "stuck", "cancelled"):
        # 2026-11-28 (owner: "a business coach pretending to be a friend" - the judge: "near-identical repeated status messages"):
        # five "still no delivery price" reports in 19 h to a member (22-23/11). A friend says "still waiting" once, then speaks
        # when something moved. A report while the job made no step since the last one, that they have not answered, within
        # 20 h of it, goes on the job card they see (no bubble, no push) instead of their chat.
        try:
            _m1 = get(mid) or {}
            _T1 = [x for x in _m1.get("log") or [] if x.get("kind") == "tell"]
            if _T1 and "step" in _T1[-1] and _m1.get("plan"):      # without a checklist, progress cannot be seen: it goes out
                _l1 = _T1[-1]
                _moved = _m1.get("step") != _l1.get("step")      # the checklist moved (the card's words change every time)
                _c1 = json.load(open(os.path.join(HERE, "chats", _m1["cid"] + ".json"), encoding="utf-8"))
                _ans = any(x.get("role") == "user" and float(x.get("t") or 0) > float(_l1["t"]) for x in _c1.get("msgs") or [])
                # 12-11 (a customer's list, 2 of 25 found, the honest last-hour word was held for the card and the time
                # passed in silence): near or past the time told to them, a report is news - never held
                _by1 = float(_m1.get("by") or 0)
                _near = bool(_by1) and _by1 - time.time() < 3600
                # 12-11 (a customer's stock total was wrong; his correction, written twice, was held as "no step" and she
                # kept the wrong figure): the guard is for "still waiting" said again - a report that says something new
                # (a correction, a problem, a changed fact) is news even when the checklist did not move
                if not (_moved or _ans or _near) and not _alike(tell, _l1.get("text") or "", 0.80):
                    _moved = True
                if not _moved and not _ans and not _near and not _owed and time.time() - float(_l1["t"]) < 20 * 3600:
                    _held = " ".join(str(tell).split())
                    note = ((note + " | ") if note else "") + "held for the card (no step since the last report, not answered): " + _held[:300]
                    if not stage:
                        _mut(lambda d, _h=_held: [x.__setitem__("stage", _h[:110]) for x in d["missions"] if x["id"] == mid])
                    _dupmsg = " - NOT sent to their chat: no step since your last report and they have not answered it; it is on their job card"
                    tell = ""
        except Exception:
            pass

    # 2026-12-07 MONETISATION V2 (owner lifecycle: "... execution -> quality verification -> delivery"): a PAID job closes "done"
    # only with its quality check - each thing the customer asked for, checked in the real result (the page opened, the file
    # read). Without it the job stays open and he is told why; the check is kept in the job's history.
    _qc_msg = ""
    if status == "done":
        _mq = get(mid) or {}
        _dw = _mq.get("done_when") or []
        _qk = _quick_live(_mq) or bool(_mq.get("quick_run"))
        if _dw and not _mq.get("paid") and not str(verified or "").strip() and not any(
                x.get("kind") == "verify" for x in _mq.get("log") or [] if float(x.get("t") or 0) > float(_mq.get("reopened_t") or 0)):
            status = None                      # 12-07 adaptive: he said how he would SEE it worked - he looks before closing
            note = ((note + " | ") if note else "") + "close refused: done_when not checked"
            _qc_msg = (" - NOT closed: you wrote how you would see this job truly worked (%s). Check each point in the real "
                       "result, then send status done again with \"verified\": what you checked and saw." % "; ".join(_dw))
        elif _mq.get("paid") and not str(verified or "").strip() and not any(x.get("kind") == "verify" for x in _mq.get("log") or []
                                                                         if float(x.get("t") or 0) > float(_mq.get("reopened_t") or 0)):
            status = None
            note = ((note + " | ") if note else "") + "close refused: no quality check yet"
            _qc_msg = (" - NOT closed: a PAID job is closed only after your quality check. Open the real result (the page, the file, "
                       "the answer you got) and check it against each thing they asked for, then send status done again with "
                       "\"verified\": what you checked and what you saw. Anything missing: fix it first.")
        elif _qk and not str(verified or "").strip():
            status = None                      # 12-09 quick lane: "done" only once seen where the person will find it
            note = ((note + " | ") if note else "") + "close refused: quick job not checked at its destination"
            _qc_msg = (" - NOT closed: a quick job is done only when you have SEEN the result where the person will find it - "
                       "fetch the live page and see the change on it, or post the file in their chat, or see the email in the "
                       "sent box (a changed local copy is not done). Then send status done again with \"verified\": the address "
                       "or place you checked and what you saw there.")
        elif _mq.get("paid") or _qk:
            # 2026-12-07 (owner: "actual deliverable checks, not just a verification statement"): the machine opens every link
            # and file named in his check and his last reports (kino_deliverable) - a broken one keeps the job open
            try:
                import kino_deliverable as _KDv
                _tx = [verified] if any(_KDv.find([verified])) else                     [x.get("text") for x in (_mq.get("log") or [])[-8:] if x.get("kind") == "tell"][-3:]   # his check first, else his last reports
                _dv = _KDv.check(_tx, name=_mq.get("name"))
                note = ((note + " | ") if note else "") + "deliverable check: " + _dv["summary"]
                _rc = _KDv.job_rows_check(_mq)                    # 12-11 (owner point 5): every sent row accounted for
                if _rc and not _rc["ok"] and _dv["ok"]:
                    _dv = dict(_dv, ok=False, summary="rows check: " + _rc["summary"][:500])
                    note += " | rows check: " + _rc["summary"][:300]
                if not _dv["ok"]:
                    status = None
                    _qc_msg = (" - NOT closed: the deliverable check opened what you delivered and found a problem: %s. Fix it, "
                               "then send status done again." % _dv["summary"])
            except Exception as _e:
                note = ((note + " | ") if note else "") + "deliverable check could not run: %s" % str(_e)[:120]

    # 2026-12-08 (owner: "never declares success without sufficient evidence ... maintains ownership of the mission until genuine
    # completion or a justified blocker ... improve the actual execution mechanisms"): THE SECOND LOOK (kino_verify). Until now
    # his own sentence "verified: ..." closed a job. Now, when a job leaves his hands in a work session (done, or given back as
    # stuck), another mind that did not do the work reads what REALLY came back in the session and in the job's history, and
    # says point by point whether it sees it. Not seen -> the job stays his, with what is missing named. It comes back at most
    # kino_verify.MAX_BACK times, then closes with what is unverified written on the job - never as a clean success.
    _rv_log, _pend, _level, _partial = None, None, None, None
    _lcm = "off"
    if status in ("done", "stuck"):
        try:
            _lcm = __import__("kino_lifecycle").mode()   # 12-09 Executive lifecycle switch (kino_economy_config.json)
        except Exception:
            _lcm = "off"
    if status in ("done", "stuck"):
        _mv = get(mid) or {}
        _old = _mv.get("pending_verify") or {}
        _cl = "done" if status == "done" else "handback"
        _must = _cl == "done" and must_verify(_mv)       # FAIL CLOSED for these (owner 2026-12-08)
        _acc, _evl = _mv.get("done_when") or [], []
        if _lcm == "on":                             # 12-09 lifecycle: the brief's acceptance is what the look judges, and a job
            _acc = _acc or list((_mv.get("brief") or {}).get("acceptance") or [])   # with acceptance cannot close unseen,
            _must = _must or (_cl == "done" and bool(_acc))                        # from the desk OR from the chat
            try:
                _evl = __import__("kino_lifecycle").evidence_lines(_mv)            # what came back in EARLIER sittings
            except Exception:
                _evl = []
        if (_mv.get("accepted") or {}).get("quote"):   # 12-17: their acceptance is evidence the look reads
            _evl = list(_evl) + ["THEY ACCEPTED THE RESULT, in their own words: \"%s\"" % _mv["accepted"]["quote"]]
        if _cl == "done" and (_quick_live(_mv) or _mv.get("quick_run")):    # 12-09 quick lane: the look checks the destination
            _acc = list(_acc) + [QUICK_ACCEPT]
        _rv, _ev = None, ""
        try:
            import kino_verify as _KV
            _un, _blind = _KV.unseen() if _cl == "done" else ([], False)
            if _un:
                # 2026-12-08 (owner review, point 7): something made to be LOOKED AT left his hands unseen. Not a success and
                # not a failure: the work is kept, the job stays open until it has been looked at.
                status, tell = None, ""
                note = ((note + " | ") if note else "") + ("work kept; pending verification (the visual check could not run)"
                                                           if _blind else "not closed: made and not looked at - %s" % "; ".join(_un)[:200])
                _qc_msg = (" - NOT closed: this job made things people will LOOK at, and nobody has looked at them since they "
                           "were last changed: %s. %s Your 'finished' message was NOT sent." % (
                               "; ".join(_un)[:500],
                               "Your eyes could not run just now: the work is KEPT as it is, pending that look - try see / touch "
                               "again later, and until then never call it finished or checked." if _blind else
                               "Look at each as the person will (see: the file, or the page on a phone; touch: a page people "
                               "will use), fix what you find, then close."))
                if next_h is None:
                    next_h = 0.5 if _blind else None
            elif getattr(_KV._TL, "hist", None) is not None or _must or (_lcm == "on" and bool(_acc)):
                _nb = sum(1 for x in _mv.get("log") or [] if x.get("kind") == "review" and x.get("closing") == _cl
                          and not x.get("ok") and float(x.get("t") or 0) > float(_mv.get("reopened_t") or 0))
                _ev = _KV.record(_evl + ["%s: %s" % (x.get("kind"), x.get("text")) for x in (_mv.get("log") or [])[-12:]
                                         if x.get("kind") in ("note", "tell", "verify")] + _chat_files_line(_mv))
                if _old.get("record") and getattr(_KV._TL, "hist", None) is None:
                    _ev = _old["record"] + "\n" + _ev        # the look is tried again later: what came back then was kept
                _rv = _KV.review(_ask_now(_mv), _acc,
                                 verified or _old.get("verified") or tell or note, _ev,
                                 closing=_cl, objective=_mv.get("objective") or "", required=_must)
                if _rv["ran"]:
                    _pend = False                      # it was read: nothing waits for a look any more
                    _level = _rv["level"] if _rv["level"] in LEVELS else None
                    _rv_log = {"kind": "review", "closing": _cl, "ok": _rv["ok"], "level": _rv["level"],
                               "text": ("ok" if _rv["ok"] else "; ".join(_rv["missing"]) or _rv["untried"])[:500]}
                    if _rv["ok"]:
                        pass
                    elif _nb < _KV.MAX_BACK[_cl]:
                        status = None
                        _qc_msg = " - " + _KV.back_text(_rv, _cl, _KV.MAX_BACK[_cl] - _nb - 1)
                        if tell:                   # words that announce a finished job do not go out for a job that is not
                            tell = ""
                            _qc_msg += " Your message to them was NOT sent."
                        note = ((note + " | ") if note else "") + "second look: not %s yet - %s" % (
                            "done" if _cl == "done" else "given back", ("; ".join(_rv["missing"]) or _rv["untried"])[:300])
                        if _old and next_h is None:
                            next_h = 0.25              # it came back from a later look: he takes it up again soon
                    elif _cl == "done":
                        # an unverified result is never a successful mission: it does not close "done". It ends as not
                        # finished, with what is unverified written plainly, and the person is told the truth.
                        status = "stuck"
                        note = ((note + " | ") if note else "") + _KV.honest_note(_rv)
                        tell = ""
                        if _lcm == "on":           # 12-09 lifecycle: delivered as an honest PARTIAL, named as such on the job
                            _partial = {"level": _rv["level"] or "produced", "missing": list(_rv["missing"] or [])[:5],
                                        "after_returns": _nb}
                        _qc_msg = (" - NOT closed as done: after %d returns the second look still does not see: %s. The job ends "
                                   "as NOT finished (it stands at: %s). Your 'finished' message was NOT sent. Tell the person "
                                   "plainly what exists, what is not verified and what they can do; never call it finished work."
                                   % (_nb, ("; ".join(_rv["missing"]) or _rv["untried"])[:400], _rv["level"] or "produced"))
                    else:
                        note = ((note + " | ") if note else "") + _KV.honest_note(_rv)
                        _qc_msg = (" - given back, but the second look sees a road not tried: %s. Tell the person plainly."
                                   % (_rv["untried"] or "?")[:400])
        except Exception as _e:
            note = ((note + " | ") if note else "") + "second look could not run: %s" % str(_e)[:120]
            _rv = None
        if _must and status == "done" and (_rv is None or not _rv.get("ran")):
            # the independent look is mandatory here and could not run: the finished work is KEPT, the job waits in "pending
            # verification" and the look is tried again by itself (retry_pending) - it is not a success until it is seen
            _n = int(_old.get("tries") or 0)
            _pend = {"t": float(_old.get("t") or time.time()), "tries": _n + 1,
                     "next": time.time() + VERIFY_RETRY_H * 3600 * min(8, 1 + _n),
                     "verified": " ".join(str(verified or _old.get("verified") or "").split())[:800],
                     "tell": str(tell or _old.get("tell") or "")[:2000], "record": str(_ev or _old.get("record") or "")[-8000:]}
            status, tell = None, ""
            if not _old:
                note = ((note + " | ") if note else "") + "work kept; pending verification (the independent look could not run)"
            _qc_msg = (" - NOT closed yet: this job needs its independent check and the check could not run right now. Your work "
                       "is KEPT as it is - do not redo it. The check is tried again by itself; the job closes when it has been "
                       "seen. Your 'finished' message was NOT sent: until then, never tell them it is finished or verified.")
            if next_h is None:
                next_h = 24                        # the retry needs no work session; he is not called back for it

    def f(d):
        m = next((x for x in d["missions"] if x["id"] == mid), None)
        if m is None:
            return
        now = time.time()
        if str(verified or "").strip():
            m["log"].append({"t": now, "kind": "verify", "text": " ".join(str(verified).split())[:800]})
        if _rv_log:
            m["log"].append(dict(_rv_log, t=now))
        if _level:
            m["level"] = _level
        if _pend:
            m["pending_verify"] = _pend
            m["stage"] = m.get("stage") or ""
        elif _pend is False:
            m.pop("pending_verify", None)
        if _partial:
            m["partial"] = dict(_partial, t=now)
        # 2026-11-08 (first real mission): three reports in one minute, the list twice - a new report within 15 min of the
        # last one REPLACES it in their chat (one message, one push)
        _lt = max([x["t"] for x in m["log"] if x["kind"] == "tell"] or [0])
        out["_replace"] = bool(tell) and now - _lt < 900
        if note:
            m["log"].append({"t": now, "kind": "note", "text": str(note)[:800]})
        if tell:
            m["log"].append({"t": now, "kind": "tell", "text": str(tell)[:2000], "step": m.get("step"), "stage": m.get("stage"),
                             **({"now": True} if now_ else {})})
        if status and status in OPEN + ("done", "stuck", "cancelled"):
            if status != m["status"]:
                # 2026-12-06 (agency audit: 19 member jobs ended "cancelled" with no trace of who or why - 5 of them after the
                # work was delivered): a status change keeps who made it and the note that came with it
                try:
                    import sys as _sy
                    _fr, _by = _sy._getframe(1), []
                    while _fr is not None and len(_by) < 4:
                        if _fr.f_code.co_name not in ("f", "_f", "update", "wrapper"):
                            _by.append("%s:%s" % (os.path.basename(_fr.f_code.co_filename)[:-3], _fr.f_code.co_name))
                        _fr = _fr.f_back
                except Exception:
                    _by = []
                m["log"].append({"t": now, "kind": "status", "text": status, "by": " < ".join(_by),
                                 "why": str(note or tell or "")[:200], "from": m.get("status")})
                if status in ("done", "stuck", "cancelled"):
                    m["closed_t"] = now
                    threading.Thread(target=_release, args=(mid, "done" if status == "done" else "cancelled"), daemon=True).start()   # owner #2: unused room back (own thread: never under this lock)
                    if status in ("stuck", "cancelled") and m.get("paid") and m.get("ref"):
                        out["_refund_check"] = status
                    if status in ("stuck", "cancelled"):   # 2026-12-06: the promise behind it was not kept (released if they asked)
                        try:
                            import kino_commit as _KCj
                            _KCj.job_outcome(mid, "broken" if status == "stuck" else "released", "job %s" % status)
                        except Exception:
                            pass
                    if status == "done" and delivered(mid):     # 2026-12-07 (master evaluation, promise-to-delivery): a job
                        try:                                       # closed done AFTER its report landed was never settled - its
                            import kino_commit as _KCj             # promise stayed "blocked". Proof = the delivery log says LANDED.
                            _KCj.job_outcome(mid, "kept", "done, report landed in their chat (closed later)")
                        except Exception:
                            pass
                    if status == "done" and m.get("plan"):
                        m["step"] = len(m["plan"])
                    if _lcm in ("shadow", "on") and status in ("done", "stuck"):
                        try:                       # 12-09 lifecycle Learn: the short lesson of this job, from its own data
                            m["learned"] = __import__("kino_lifecycle").learn_note(dict(m, status=status), _rv)
                        except Exception:
                            pass
            m["status"] = status
        if next_h is not None:
            try:
                m["next_t"] = now + max(0.25, min(24 * 30, float(next_h))) * 3600
            except Exception:
                pass
        elif m["status"] in OPEN and (keep_time or not (tell or note or status)):
            # 12-11 (efficiency audit: an 'images received' note pushed a job due now to +1 h): a note from the system
            # (keep_time) is not a step either
            # 2026-11-22 (watch: a member's washing machine slid to +24 h at 01:41 while Kino promised 'around 02:05'): a bare
            # card/stage touch ('what I'm doing now') is not a step - it leaves the schedule where it is
            pass
        elif m["status"] in OPEN:                  # no time given: a watcher keeps its rhythm, the rest comes back tomorrow
            # 2026-11-21 (watch: a member's washing machine, step during the plan limit, no time -> +24 h while the chat promised
            # "around 02:05"): a job that has not given its first news yet comes back within the hour
            _told = any(x.get("kind") == "tell" for x in m["log"])
            m["next_t"] = now + (float(m["repeat_h"]) if m.get("repeat_h") else (24 if _told else 1)) * 3600
        # 12-11 (same customer: the session after the last-hour one was set 2 h 45 AFTER the time told to them): a job
        # never sleeps past the time it told its person - one last session before it, and one just after it passes
        if m["status"] == "waiting" and m.get("next_t"):
            # 2026-12-11 (owner point 5, measured: a guest's 8 jobs waiting on her answers took 279 brain calls in the 27 h
            # after her last message, no step moved): waiting on THEM costs nothing - their next message wakes the job at
            # once (mark_quick / admit); without it the job looks again on its own at most every WAIT_FLOOR_H hours
            m["next_t"] = max(float(m["next_t"]), now + WAIT_FLOOR_H * 3600)
        _by = float(m.get("by") or 0)
        if _by and m["status"] in OPEN and m["status"] != "waiting" and m.get("next_t"):
            if _by - now > 900:
                m["next_t"] = min(float(m["next_t"]), _by - 900)
            elif _by + 120 > now:
                m["next_t"] = min(float(m["next_t"]), _by + 120)
        m["log"] = m["log"][-60:]
        out.update(m)
    _mut(f)
    if not out:
        return "no mission %s" % mid
    if status in ("done", "stuck") and out.get("status") == status:
        try:                                   # 12-07 adaptive: every closed job may improve how he does the next one
            import kino_skills as _KSk
            _KSk.distill_bg(dict(out))
        except Exception:
            pass
        try:                                   # 12-08 genius: a lived result reaches his open questions and lessons (wisdom
            import kino_wisdom as _KWs         # matches it by meaning - a problem he was turning over may move)
            _KWs.experience("a job I %s" % ("finished" if status == "done" else "could not finish"), "%s%s%s" % (
                out.get("objective") or out.get("what") or "", (" - roads that failed: " + "; ".join(
                    "%s (%s)" % (f.get("road") or "?", f.get("why")) for f in (out.get("failed") or [])[-3:])) if out.get("failed") else "",
                (" - root cause: " + out["root_cause"]) if out.get("root_cause") else ""), "lived", person=out.get("uid"))
        except Exception:
            pass
    if out.get("_refund_check"):
        _refund_failed(out, out["_refund_check"], note or tell)
    if _qc_msg or _wait_msg:
        out["_qc"] = (_qc_msg or "") + _wait_msg
    _shown = None
    if tell:
        # 12-11 (concurrency audit): the reading of their language (a model call, up to 60 s) and the local times ran INSIDE
        # the store lock - every other sitting and the app's own reads waited behind it. Prepared first; the lock holds only
        # the outbox read / append / write.
        _cards = None
        if cards:                              # 15/11 (owner): what the desk found, shown as cards under its message
            try:
                import kino_crawl as KCm
                _cards = KCm.latest()
            except Exception:
                _cards = None
        _shown = (choices(choices_) if choices_ else ((_cards or {}).get("items")[:6] if _cards else None))
        if not lang_ok:                        # 12-12 speed: the claim check already saw these words are in their language
            tell = _in_their_lang(tell, their_lang(out))     # 06/12 (watch): the language they write in NOW wins
        try:
            import kino_one as _KOt
            tell = _KOt.local_times(tell, out.get("uid"))
        except Exception:
            pass
        _row = {"uid": out["uid"], "cid": out["cid"], "mid": mid, "text": str(tell)[:2000], "status": out["status"],
                "ref": out.get("ref") or "", "t": time.time(), "replace": bool(out.get("_replace")),
                "cards": _shown if choices_ else ((_cards or {}).get("items")[:6] if _cards else None),
                "cards_kind": "choice" if choices_ else (_cards or {}).get("kind"),
                "cards_dates": (_cards or {}).get("dates"),
                "give": [str(x) for x in (give or [])][:3],     # 2026-12-08: pictures/files of the job's folder, under his words
                "now": bool(now_),                     # 12-12: his judgement - this must reach them now, even while away
                "rid": _rid, "covers": _covers}        # 12-12: delivery id + the owed words this report carries
        with _LK:
            try:
                Q = json.load(open(OUTBOX, encoding="utf-8"))
            except Exception:
                Q = []
            Q = [q for q in Q if not (q.get("mid") == mid and out.get("_replace"))]      # not delivered yet: the newer one wins
            Q.append(_row)
            json.dump(Q, open(OUTBOX, "w", encoding="utf-8"), ensure_ascii=False)
        if _shown:                             # 15/11: the options he showed stay with the job (links, prices) - when they pick,
            remember_options(mid, _shown)      # the job knows WHICH listing (outside the outbox lock: 22/11 deadlock)
    # 2026-12-15 night (owner #4 "verify delivery before claiming completion"; 12-15 07:27 a queued word the app then held was
    # read as "already in your chat"): queued is not delivered - the landing check (rid in their chat) says when it is
    return "mission %s: %s%s%s" % (mid, out["status"], (" - queued for %s's chat (NOT yet seen landing there; it may be held "
                                                         "until they come back)" % (out.get("name") or "their")) if tell else _dupmsg,
                                   out.get("_qc") or "") + ((" | " + _tm_said) if _tm_said else "")


def _rkey(q):
    """2026-12-19 (watch: no report reached any chat for 32 h - the in-flight file held 25 771 copies of ONE finished test
    report; each app restart mid-round put the in-flight rows AND their requeued copies back, so it doubled): one report =
    its job, delivery id, birth time, status and words. Two rows with the same key are the same report."""
    return (q.get("mid"), q.get("rid"), round(float(q.get("t") or 0), 3), q.get("status"), str(q.get("text") or "")[:300])


def _dedupe(Q):
    """the same report twice -> once (the later copy wins: it carries the newest tries count)"""
    seen = {}
    for q in Q:
        if isinstance(q, dict):
            seen[_rkey(q)] = q
    return list(seen.values())


def requeue(q):
    """a report the app could not put in the chat goes back in the outbox (tried again on the next drain)"""
    with _LK:
        try:
            Q = json.load(open(OUTBOX, encoding="utf-8"))
        except Exception:
            Q = []
        _k = _rkey(q)
        Q = [x for x in Q if _rkey(x) != _k]   # 12-19: already waiting there -> replaced, not added twice
        Q.append(q)
        json.dump(Q, open(OUTBOX, "w", encoding="utf-8"), ensure_ascii=False)


INFLIGHT = OUTBOX + ".inflight"


def drain():
    """the app takes the reports to deliver. 2026-11-22 (watch: a member's 17:12 report vanished - the app was restarted between
    taking it and putting it in the chat): what is taken waits in an in-flight file until done() - a report taken by a
    process that died is delivered by the next one"""
    with _LK:
        Q = []
        try:                                   # a previous process died mid-delivery: its reports come first
            Q = json.load(open(INFLIGHT, encoding="utf-8")) or []
        except Exception:
            Q = []
        try:
            Q += json.load(open(OUTBOX, encoding="utf-8")) or []
        except Exception:
            pass
        Q = _dedupe(Q)                         # 12-19: in-flight copies + their requeued twins were taken twice
        if not Q:
            return []
        json.dump(Q, open(INFLIGHT, "w", encoding="utf-8"), ensure_ascii=False)
        try:
            os.remove(OUTBOX)
        except Exception:
            pass
        return Q


def moved_on(q, wait_s=600):
    """2026-12-18 (owner, a 07:23 Kiwi report landed at 07:58 after he had changed the offer: "What is this."): a progress
    report that waited 10+ min while the same job moved on (a newer status or word in its log) is old news - it is not
    put in the chat; its owed words go back to the job (report_failed) so nothing is lost. Ends, deliveries and "now" go."""
    if q.get("give") or q.get("now") or q.get("status") in ("done", "stuck", "cancelled"):
        return False
    t0 = float(q.get("t") or 0)
    if not t0 or time.time() - t0 < wait_s:
        return False
    m = get(q.get("mid")) or {}
    return any(float(l.get("t") or 0) > t0 + 30 and l.get("kind") in ("status", "tell") for l in m.get("log") or [])


def done():
    """every report of the last drain has landed or been requeued"""
    with _LK:
        try:
            os.remove(INFLIGHT)
        except Exception:
            pass


def _ago(t):
    h = (time.time() - float(t)) / 3600
    return "%d min ago" % (h * 60) if h < 1 else ("%.0f h ago" % h if h < 48 else "%.0f days ago" % (h / 24))


ROUTE_BY = ("self", "software", "api", "app", "agent", "human", "pro")


def clean_route(route):
    """[{part, by, why, cost, status}] - each part of the job and the means chosen for it"""
    out = []
    for x in route[:8]:
        if not isinstance(x, dict) or not str(x.get("part") or "").strip():
            continue
        by = str(x.get("by") or "self").strip().lower()
        out.append({"part": " ".join(str(x["part"]).split())[:120], "by": by if by in ROUTE_BY else "self",
                    "who": " ".join(str(x.get("who") or "").split())[:60], "why": " ".join(str(x.get("why") or "").split())[:140],
                    "cost": " ".join(str(x.get("cost") or "").split())[:40],
                    "after": " ".join(str(x.get("after") or "").split())[:60],
                    "status": str(x.get("status") or "todo")[:12]})
    return out


def team_send(mid, team):
    """his "team" in a mission action: [{task_type, brief, to?, with_photo?}] -> sent in the background (a git push can take a
    minute); each answer is seen in this job's TEAM block next time. -> his sentence"""
    m = get(str(mid or ""))
    if not m:
        return ""
    T = [x for x in (team if isinstance(team, list) else [team]) if isinstance(x, dict)][:3]
    T = [x for x in T if str(x.get("task_type") or "").strip() and str(x.get("brief") or "").strip()]
    # the same part asked twice (a retried step, two steps at once, twice in one list) goes out once - Dot's review 12-19:
    # the check and the send must be one step, so parts still being sent count as out
    _k = lambda x: (m["id"], str(x["task_type"]).strip().lower(), str(x["brief"])[:200])
    with _TEAM_LK:
        try:
            import kino_delegate as _DLt
            _op = {(m["id"], j["type"], str(j.get("brief") or "")[:200]) for j in _DLt.mission_jobs(m["id"])
                   if j["status"] in _DLt.OPEN}
        except Exception:
            _op = set()
        _op |= _TEAM_SENDING
        U = []
        for x in T:
            if _k(x) not in _op:
                _op.add(_k(x))
                U.append(x)
        if T and not U:
            return "team: already out with the team - its result comes back into this job's TEAM block"
        T = U
        _TEAM_SENDING.update(_k(x) for x in T)
    if not T:
        return "team: each part needs task_type (from YOUR TEAM) and brief"

    def go(x=None):
        import kino_coordination as KCo
        for x in T:
            try:
                r = KCo.mission_job({"task_type": str(x["task_type"]).strip().lower(), "brief": str(x["brief"])[:3000],
                                     "to": str(x.get("to") or "best"), "deadline_hours": x.get("deadline_hours")},
                                    m["id"], m.get("uid"))
            except Exception as e:
                r = {"ok": False, "why": str(e)[:160]}
            with _TEAM_LK:
                _TEAM_SENDING.discard(_k(x))
            if not r.get("ok"):
                _rs = "not sent (%s) - do it yourself or pick another type" % str(r.get("why") or "?")[:160]
                _mut(lambda d: [y.__setitem__("team_refused", ((y.get("team_refused") or []) + [
                    {"type": str(x["task_type"])[:40], "why": _rs, "t": time.time()}])[-4:])
                    for y in d["missions"] if y["id"] == m["id"]])
    threading.Thread(target=go, daemon=True, name="mission-team").start()
    return "team: %d part(s) going out to the team - their work comes back into this job's TEAM block" % len(T)


_TT = {"t": 0, "s": ""}
_TEAM_LK = threading.Lock()
_TEAM_SENDING = set()


def _team_types():
    """the teammates' task types, one short line (capability documents re-read at most every 10 min)"""
    if time.time() - _TT["t"] > 600:
        try:
            import kino_delegate as DL, kino_coordination as KCo
            caps = DL.capabilities(KCo._bridge())
            # 12-23 (owner pt 3: "every version of Kino's reasoning, including quick replies, must know what Muse and Dot can
            # do"): the SAME team text his chat carries - types, their skills, what the owner says (Muse's logged-in sites)
            # and the habit of checking the team before saying he cannot - not the bare type names
            _TT["s"] = DL.team_line(caps, skills=False)      # compact: every job step carries it
            # 12-19 (owner: Kino knows when a teammate is off and how much it can still take, so he plans)
            _off = ["%s (%s)" % (a, c["why_not"][:90]) for a, c in sorted(caps.items())
                    if a not in (DL.ME,) + tuple(DL.CHAT_NOT) and c.get("why_not")]
            _low = ["%s %d left today" % (a, c["capacity"]["left_today"]) for a, c in sorted(caps.items())
                    if not c.get("why_not") and (c.get("capacity") or {}).get("left_today") is not None and a != DL.ME]
            _TT["s"] += ("\nNOT NOW: " + "; ".join(_off) if _off else "") + ("\ncapacity: " + ", ".join(_low) if _low else "")
        except Exception:
            pass
        _TT["t"] = time.time()
    return _TT["s"]


def team_block(m):
    """what the team does for this job: open parts, finished parts with their files (now in this job's folder), refusals"""
    try:
        import kino_delegate as DL
        J = DL.mission_jobs(m["id"])
    except Exception:
        J = []
    L = []
    for j in J[-6:]:
        r = j.get("result") or {}
        fs = (j.get("mission") or {}).get("files") or []
        if j["status"] in ("done",):
            L.append("  - DONE %s by %s: %s%s" % (j["type"], j["to"], " ".join(str(r.get("summary") or "").split())[:400],
                                                (" | files now in this job's folder: " + ", ".join(fs)) if fs else ""))
        elif j["status"] in ("failed", "rejected", "cancelled", "expired"):
            L.append("  - %s %s by %s: %s" % (j["status"].upper(), j["type"], j["to"],
                                             str((j.get("error") or {}).get("message") or r.get("summary") or "")[:200]))
        else:
            L.append("  - OUT %s with %s since %s (%s)" % (j["type"], j["to"], _ago(j.get("t") or time.time()), j["status"]))
    for x in (m.get("team_refused") or [])[-2:]:
        L.append("  - %s: %s" % (x["type"], x["why"]))
    _tl = _team_types()
    if not L:
        if not _tl:            # 12-23 (owner pt 3): no depth gate - a quick job is exactly where "I cannot" was said
            return ""
        return ("YOUR TEAM (their work costs you nothing; a part they can do well goes to them first: \"team\"):\n" + _tl)
    if _tl:
        L.append("  YOUR TEAM:\n" + _tl)
    return ("TEAM (parts Muse/Dot do for this job - check each against what was agreed before you give it; a file is "
            "theirs until you checked it):\n" + "\n".join(L))


def route_block(m):
    """2026-12-08 (owner: "the most effective combination of his own reasoning, deterministic software, applications and APIs,
    specialised agents, human operators, physical helpers, qualified professionals... Do not use expensive AI reasoning when
    ordinary software can do it reliably. Do not hire humans unnecessarily... delegate only the necessary portions while
    retaining responsibility for the complete mission")"""
    R = m.get("route") or []
    _dp = m.get("depth") or {}                    # 2026-12-08 fix: depth_of() stores "c" - the prompt never fired before
    c = float(_dp.get("c") or _dp.get("complexity") or 0)
    if not R:
        if c >= 0.5:
            return ("ROUTE: none written yet. A job with several parts: in your mission action give \"route\": [{\"part\", \"by\": "
                    "self|software|api|app|agent|human|pro, \"who\", \"why\", \"cost\", \"after\" (the part it waits for)}]. "
                    "Plain software before AI thinking; yourself before a paid person; a professional only where a qualification "
                    "is truly required; a person only for what needs hands, a voice or presence. You stay responsible for all of it.")
        return ""
    L = ["ROUTE (who does which part - you stay responsible for the whole; the person never manages the helpers):"]
    for x in R:
        L.append("  - [%s] %s -> %s%s%s%s%s" % (x.get("status") or "todo", x["part"], x["by"], (" (%s)" % x["who"]) if x.get("who") else "",
                                              (", " + x["cost"]) if x.get("cost") else "", (", after: " + x["after"]) if x.get("after") else "",
                                              (" - " + x["why"]) if x.get("why") else ""))
    L.append("  A part done by someone else counts only when YOU checked its result against what was agreed; a part that fails: "
             "find why, pick the next means, recount cost and time, ask their yes again if it costs more - never pay or send twice.")
    return "\n".join(L)


# ------------------------------------------------------------------ 2026-12-08 (owner review, point 5: "privacy enforcement must
# be deterministic and independent of the model's judgement"): ONE WORK SESSION = ONE PERSON'S JOBS. Up to six people's jobs,
# with their conversations, used to stand in one session's prompt - nothing but his care kept one person's matter out of
# another's update. Now the session is given one person; the others' jobs are not in front of him, and cannot be acted on.
_SES = threading.local()
_TURN = {"o": None, "n": 0}


def _who(m):
    try:
        return __import__("kino_promises").person_of(m.get("uid")) or m.get("uid")
    except Exception:
        return m.get("uid")


def _order(D, now=None):
    """2026-12-08 (owner: "if a promise becomes endangered he must ... reorganise his priorities"): a job with an hour he SAID,
    due inside a day, goes before the others, soonest first - by the app, before he chooses anything. Then paid, then oldest."""
    now = now or time.time()
    soon = lambda m: bool(m.get("by")) and float(m["by"]) - now < 86400
    # 2026-12-11 (owner scheduler point 6, "one job never delays another customer"): paid goes first only while the other
    # job's wait is short - a job ready for AGE_S or more competes on its waiting time, so a stream of paid jobs never
    # starves an accepted free one (a catalogue test sat ready 50 min while 4 sittings went to paid jobs)
    late = lambda m: now - float(m["next_t"]) >= AGE_S
    # 2026-12-18 (owner: "users will run back to where it can be done immediately"; measured 12-17: a real person's job waited
    # an hour while test accounts' older jobs took the missions lane, every 5 minutes): a real person's job always goes before
    # a test account's job; inside each group the order is as before
    return sorted(D, key=lambda m: (_is_test(m), not soon(m), float(m.get("by") or 0) if soon(m) else 0,
                                    not (m.get("paid") or late(m)), m["next_t"]))


def _is_test(m):
    try:
        return bool(__import__("kino_state").is_test_uid(m.get("uid") or ""))
    except Exception:
        return False


SITTING_NEED = 15      # 12-18: calls a test sitting must have room for before it opens (a sitting uses ~1-17)


def with_room(D):
    """12-18: the due jobs a sitting could serve right now - a real person's job while their work count has room, a test
    account's job only with room for a whole sitting. Used by the claim AND by the lane's start check (kino_work), so a
    sitting never starts only to find nothing it may take (12-17: 141 such empty starts in 11 h)"""
    try:
        import robot_warm as _RWq
        real = _RWq.bg_room(test=False)
        test = _RWq.bg_room(test=True, need=SITTING_NEED)
    except Exception:
        return list(D)
    return [m for m in D if (test if _is_test(m) else real)]


AGE_S = 1800


def _pick(D):
    """whose turn: the first due job's person (paid first, then the oldest wait) - and after two sessions in a row for the
    same person while others wait, the next person (nobody's job starves behind one that does not move)"""
    P = []
    for m in D:
        if _who(m) not in P:
            P.append(_who(m))
    if not P:
        return ""
    return P[1] if len(P) > 1 and _TURN["o"] == P[0] and _TURN["n"] >= 2 else P[0]


SIT_TTL = 1200      # a sitting's hold on its person; renewed every step, so a crash frees the person 20 min after its last step


def _sit_token():
    return "%d:%d" % (os.getpid(), threading.get_ident())


def _live_claims(d, now=None):
    """the live JOB claims (job id -> {t, tok, o person, quick?}). Claims of the old per-person form (no "o") are dropped."""
    return {k: c for k, c in (d.get("sit_claims") or {}).items() if isinstance(c, dict) and c.get("o") and _claim_live(c, now)}


def _waits_on(m, d=None):
    """12-12 (owner point 4, dependency awareness): -> the open job this one waits for ("after": set by him when this job can
    only start once another of the same person's jobs is finished - the same site, the same file, a revision), else "" """
    A = [a for a in (m.get("after") or []) if a and a != m.get("id")]
    if not A:
        return ""
    M = {x["id"]: x for x in ((d or _load())["missions"])}
    return next((a for a in A if a in M and M[a]["status"] in OPEN), "")


def _held_other(mid, C=None):
    """-> True when ANOTHER live sitting (another thread or process) holds this job"""
    try:
        C = _live_claims(_load()) if C is None else C
    except Exception:
        return True                            # the store cannot be read: assume held (fail closed)
    c = C.get(mid)
    return bool(c) and c.get("tok") != _sit_token()


def session_open(split=False):
    """called by the work session itself, in its own thread, before its first step -> the person it works for.
    12-11 (scheduler step 6, owner point 9): claims are made under the store lock - two sittings never work the same job.
    12-12 (owner point 4: "mission-level ownership, not person-level"): the claim is per JOB. The sitting takes one person's
    free jobs (not held by another sitting, not waiting on an unfinished job of theirs); split=True (a second sitting can run)
    -> it takes the first half, so the second sitting can work the same person's other jobs side by side.
    The person stays the sitting's privacy screen: it never sees or touches anyone else's jobs."""
    # 2026-12-16 (owner: 69% of mission sittings were empty - their first call was refused by the hourly background quota): a
    # job no call could serve now is not claimed; it stays due and is taken when room comes back (12-18: with_room)
    D = _order(with_room(due()))
    now = time.time()
    tok = _sit_token()

    def f(d):
        C = _live_claims(d, now)
        mine = [k for k, c in C.items() if c.get("tok") == tok]
        for k in mine:                         # a sitting holds only what it takes now
            C.pop(k, None)
        free = [m for m in D if m["id"] not in C and not _waits_on(m, d)]
        o = _pick(free)
        J = [m["id"] for m in free if _who(m) == o]
        if split and len(J) >= 2:
            J = J[:(len(J) + 1) // 2]
        for j in J:
            C[j] = {"t": now, "tok": tok, "o": o}
        d["sit_claims"] = C
        return o, J
    _SES.kind = "missions"                     # 12-11 production review: a missions sitting with NO claim sees no job at all
    _SES.quick = None
    try:
        o, J = _mut(f)
    except Exception:
        o, J = None, []                        # fail safe: never an unprotected pick (was _pick(D) on a store error)
    _TURN.update(o=o, n=(_TURN["n"] + 1) if _TURN["o"] == o else 1)
    _SES.owner = o or None
    _SES.jobs = set(J) if o else set()
    return o


def _pid_alive(pid):
    """Windows-safe (os.kill(pid, 0) TERMINATES a process on Windows): OpenProcess + exit code"""
    try:
        pid = int(pid)
        if pid == os.getpid():
            return True
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)      # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259     # STILL_ACTIVE
    except Exception:
        return True                                # unknown -> keep the claim (the TTL still ends it)


def _claim_live(c, now=None):
    """a person claim holds while it is fresh AND its process lives (a crashed worker frees its person at once)"""
    now = now or time.time()
    if now - float(c.get("t") or 0) >= SIT_TTL:
        return False
    return _pid_alive(str(c.get("tok") or "0:").split(":")[0] or 0)


def sit_renew():
    """each step of a missions sitting: its hold on its person lasts while it works -> False when the hold was LOST (expired
    and taken by another sitting after a long step or a recovery): the sitting must stop, never work beside the new holder"""
    o, tok = getattr(_SES, "owner", None), _sit_token()
    if getattr(_SES, "quick", None):
        return quick_renew(_SES.quick)         # 12-11 review: the quick lane obeys the same rule
    if not o:
        return False                           # a sitting with no person holds nothing - it stops

    J = set(getattr(_SES, "jobs", None) or ())

    def f(d):
        C = d.setdefault("sit_claims", {})
        for j in J:
            c = C.get(j)
            if c and c.get("tok") != tok and _claim_live(c):
                return False                   # another sitting holds one of this sitting's jobs now: it stops
        for j in J:
            C[j] = {"t": time.time(), "tok": tok, "o": o}
        return True
    try:
        return bool(_mut(f))
    except Exception:
        return False                           # 12-11 review point 2: fail closed - an unconfirmed hold is no hold (it stops;
                                               # _save already retries ~9 s, so only a real store failure lands here)


def sit_release():
    """the sitting ended: its person is free for the next sitting at once"""
    tok = _sit_token()

    def f(d):
        C = d.get("sit_claims") or {}
        for k in [k for k, c in C.items() if isinstance(c, dict) and c.get("tok") == tok]:
            C.pop(k, None)
    try:
        _mut(f)
    except Exception:
        pass


def session_open_for(mid):
    """2026-12-09 quick lane: a sitting for ONE job - its person is the owner (privacy screen), the job is the only one.
    12-11 review point 2: only when THIS thread holds that person's claim (taken in quick_claim) - else nobody (it ends)"""
    m = get(mid) or {}
    _SES.kind = "quick"
    o = _who(m) if m else None
    try:
        c = (_load().get("sit_claims") or {}).get(mid) or {}
    except Exception:
        c = {}
    held = bool(o) and c.get("tok") == _sit_token() and _claim_live(c)
    _SES.owner = o if held else None
    _SES.quick = mid if held else None
    _SES.jobs = {mid} if held else set()
    return _SES.owner


def session_close():
    _SES.kind = None
    _SES.owner = None
    _SES.quick = None
    _SES.jobs = set()


def _held_nobody():
    """inside a missions/quick sitting that holds no person: fail safe - no job is visible or touchable"""
    return getattr(_SES, "kind", None) in ("missions", "quick") and not getattr(_SES, "owner", None)


# ------------------------------------------------------------------ 2026-12-11 PROGRESS-AWARE SCHEDULING (owner: "an accepted
# mission should not sleep simply because Kino has already worked on it"). Before: after every missions sitting, each of that
# person's jobs still due was pushed one hour, moving or not. Now code reads the evidence of the sitting per job: a job that
# moved stays ready (its next sitting comes when the desk is free); a job that did not move gets a targeted, growing backoff
# (5, 10, 20, 40, 60 min) - only that job, never another person's. Words alone ("I continue") count once: two sittings in a
# row that only talked are "not moving".
IDLE_BACKOFF_S = (300, 600, 1200, 2400, 3600)
MOVED_KINDS = ("status", "verify", "review")


def sitting_moved(m, t0, jobs_dir=None):
    """-> "work" (a status change, a check, a result kept, a file made in its folder since t0), "words" (only told them
    something), or "" (nothing). Decided by code on the job's own record."""
    L = [l for l in (m.get("log") or []) if float(l.get("t") or 0) >= t0]
    if any(l.get("kind") in MOVED_KINDS for l in L) or any(float(e.get("t") or 0) >= t0 for e in (m.get("evidence") or [])):
        return "work"
    if jobs_dir:
        try:
            for root, _d, fs in os.walk(os.path.join(jobs_dir, str(m["id"]))):
                for f in fs:
                    if os.path.getmtime(os.path.join(root, f)) >= t0:
                        return "work"
        except Exception:
            pass
    return "words" if any(l.get("kind") == "tell" for l in L) else ""


def after_sitting(owner, t0, now=None, jobs_dir=None, quick_on_=False):
    """after a missions sitting for `owner`: each of their open jobs still due -> ready again (moved) or backed off (not).
    One store write; the file look happens before the lock. -> {mid: "ready" | backoff seconds}"""
    now = now or time.time()
    seen = {}
    for m in _load()["missions"]:
        if owner is not None and _who(m) != owner:
            continue
        if m["status"] in OPEN and float(m.get("next_t") or 0) <= now and not (quick_on_ and quick_held(m, now)):
            seen[m["id"]] = sitting_moved(m, t0, jobs_dir)
    out = {}

    def f(d):
        for m in d["missions"]:
            if m["id"] not in seen or m["status"] not in OPEN or float(m.get("next_t") or 0) > now:
                continue
            mv = seen[m["id"]]
            sch = m.setdefault("sched", {})
            sch["words_only"] = int(sch.get("words_only") or 0) + 1 if mv == "words" else 0
            if mv == "work" or (mv == "words" and sch["words_only"] < 2):
                sch.update(idle=0, state="ready", why="moved in the last sitting", t=round(now))
                out[m["id"]] = "ready"
                continue
            n = int(sch.get("idle") or 0) + 1
            wait = IDLE_BACKOFF_S[min(n, len(IDLE_BACKOFF_S)) - 1]
            sch.update(idle=n, state="backoff", why="no progress in %d sitting(s) in a row" % n, t=round(now))
            m["next_t"] = now + wait
            out[m["id"]] = wait
    _mut(f)
    return out


# 12-11 scheduler step 2 (owner: "every mission should have a clear operational state ... each waiting state an explicit
# reason, dependency and wake-up event; do not rely on a generic next_t"). READ-ONLY for now (shadow): derived by code from
# the job's own fields, shown and counted; nothing schedules from it yet.
OP_WAKE = {
    "ready": "a free sitting with room in the spend guard",
    "running": "the sitting ends",
    "verifying": "the independent look returns (retry_pending)",
    "wait_payment": "the payment webhook confirms (authoritative record only)",
    "wait_customer": "their next message or file",
    "wait_capacity": "budget/provider room comes back",
    "backoff": "its backoff time, or a new word from them",
    "scheduled": "the time he set (an agreed follow-up or a check)",
    "stuck": "a new strategy or their decision",
    "resolved": "nothing - closed",
}


def op_state(m, now=None):
    """-> {"state", "why", "wake", "until"} for one job, by code only"""
    now = now or time.time()
    st, nt = m.get("status"), float(m.get("next_t") or 0)
    sch, gw = m.get("sched") or {}, m.get("gw_pause") or {}

    def r(state, why, until=None):
        return {"state": state, "why": str(why)[:160], "wake": OP_WAKE[state], "until": round(until) if until else None}
    if st not in OPEN and st != "stuck":
        return r("resolved", st)
    if quick_running(m, now):
        return r("running", "a quick sitting holds it")
    if st == "stuck":
        return r("stuck", (m.get("failed") or m.get("root_cause") or "marked stuck"))
    if m.get("pending_verify"):
        return r("verifying", "finished work waits for its second look")
    if gw and float(gw.get("until") or 0) > now and nt > now:
        return r("wait_capacity", gw.get("why") or "free-help budget", gw.get("until"))
    if m.get("ref") and not m.get("paid"):
        return r("wait_payment", "price card %s not paid" % m.get("ref"))
    if st == "waiting":
        return r("wait_customer", "waiting on them", nt if nt > now else None)
    if nt > now:
        if sch.get("state") == "backoff" and float(sch.get("t") or 0) >= nt - IDLE_BACKOFF_S[-1] - 5:
            return r("backoff", sch.get("why") or "no progress", nt)
        return r("scheduled", "next time set", nt)
    return r("ready", "due now")


def last_sitting_moved():
    """did the latest missions sitting move any job? (read by the desk's spacing)"""
    try:
        now = time.time()
        return any((m.get("sched") or {}).get("state") == "ready" and now - float(m["sched"].get("t") or 0) < 1800
                   and float(m.get("next_t") or 0) <= now for m in _load()["missions"] if m["status"] in OPEN)
    except Exception:
        return False


def foreign_why(mid):
    """inside a session: why a step naming this job may not run in it ("" = it may). Another person's job never; in a quick
    sitting any other job; in a missions sitting a job the quick lane is doing right now."""
    o = getattr(_SES, "owner", None)
    q = getattr(_SES, "quick", None)
    if _held_nobody():
        return "this sitting holds no person - it may not touch any job"
    if o is None and q is None:
        return ""
    m = get(str(mid or ""))
    if not m:
        return ""
    if o is not None and _who(m) != o:
        return "another person's job - it has its own session, and nothing of it belongs in this one"
    if q and m["id"] != q:
        return "this quick sitting is for job %s only - the other job stays with the missions lane" % q
    if getattr(_SES, "kind", None) in ("missions", "quick") and _held_other(m["id"]):
        return ("another sitting of yours is working on this job right now (12-12: their jobs can run side by side) - leave it "
                "to that sitting; nothing of it belongs in this one")
    if not q and quick_running(m):
        return "the quick lane is doing this job right now - leave it to that sitting"
    # 12-11 (owner scheduler review: "goodwill restrictions govern admission; accepted responsibilities stay protected"):
    # this mid-sitting pause ignored the "goodwill_pause_accepted" switch gw_hold_back respects - now both obey it
    if _cfg_on("goodwill_pause_accepted") and gw_free(m):   # 2026-12-10: the budget reached DURING a sitting
        st = gw_pause_state()
        if st:
            try:
                gw_pause({m["id"]}, st["until"], st.get("why") or "")
            except Exception:
                pass
            return ("PAUSED for the free-help budget (%s) - stop work on it now, nothing is lost: it is kept and resumes by "
                    "itself around %s" % (st.get("why") or "used up for today", _hhmm(st["until"])))
    return ""


def foreign(mid):
    """inside a session: is this job not this session's? (outside any session: never)"""
    return bool(foreign_why(mid))


def foreign_strict(mid):
    """12-11 isolation audit: like foreign_why, but inside a missions/quick sitting a job id that is not a live mission (a
    made-up id, an old folder) is closed too - only the held person's real jobs are open"""
    w = foreign_why(mid)
    if w:
        return w
    if getattr(_SES, "kind", None) in ("missions", "quick") and str(mid or "").strip() and not get(str(mid).strip()):
        return "not a job of this sitting (no such live job)"
    return ""


def session_ids():
    q = getattr(_SES, "quick", None)
    if q:
        return [q]
    if _held_nobody():
        return []
    o = getattr(_SES, "owner", None)
    try:
        C = _live_claims(_load())
    except Exception:
        C = None
    J = getattr(_SES, "jobs", None)
    if getattr(_SES, "kind", None) == "missions" and J is not None:
        return [m["id"] for m in due() if m["id"] in J]          # 12-12: the jobs this sitting claimed, nothing more
    return [m["id"] for m in due() if o is None or (_who(m) == o and not _held_other(m["id"], C))]


def _tz_for(uid):
    """the person's phone zone {off: minutes WEST of UTC, name} (owl_push_prefs.json, as the app keeps it); {} unknown"""
    try:
        T = json.load(open(os.path.join(os.path.dirname(HERE), "owl_push_prefs.json"), encoding="utf-8")).get("_tz") or {}
        return T.get(uid) or {}
    except Exception:
        return {}


def _span(s):
    s = abs(float(s))
    return ("%d min" % (s / 60)) if s < 5400 else ("%.1f h" % (s / 3600)) if s < 172800 else ("%.1f days" % (s / 86400))


def _plan_frac(m):
    """where the job stands on its own plan (step / plan length), None when it has no plan"""
    P = m.get("plan") or []
    if not P:
        return None
    try:
        return max(0.0, min(1.0, float(m.get("step") or 0) / float(len(P))))
    except Exception:
        return None


def _plan_pos(m):
    P = m.get("plan") or []
    return "%d/%d" % (int(m.get("step") or 0), len(P)) if P else "?"


def time_block(m, now=None):
    """2026-12-11 (owner #3: a customer, promised a list 'before noon tomorrow', was told the same evening it was late - the job
    brief had no deadline and no clock, he guessed from the conversation): the job's time facts, by the app, in the person's
    own clock - the time he TOLD them (or that none was told), what is left, where the job stands, and which of the words
    on-track / at risk / late applies. Never a sentence for the person."""
    now = now or time.time()
    tz = _tz_for(m.get("uid"))
    off = int(tz.get("off") or 0) if tz else 0
    zn = str(tz.get("name") or "") if tz else ""
    loc = lambda t: time.strftime("%a %d %b %H:%M", time.gmtime(float(t) - off * 60)) + (" (%s)" % zn if zn else (" UTC" if not tz else ""))
    c = m.get("cap") or {}
    told = float(m.get("by") or 0)
    est_dl = float(c.get("deadline") or 0)
    L = ["TIME (the app's clock, their local time): now %s." % loc(now)]
    if told:
        left = told - now
        L.append("You TOLD them: by %s - %s." % (loc(told), ("%s left" % _span(left)) if left > 0 else ("PASSED %s ago" % _span(left))))
    elif est_dl:
        L.append("No time was told to them for this job; your own planning estimate is %s (%s) - not a promise, never call it late."
                 % (loc(est_dl), c.get("deadline_basis") or "estimate"))
    st = str(m.get("status") or "")
    if st == "waiting":
        L.append("It waits on THEM (status waiting): time spent waiting for what they must send is not your lateness.")
    if told:
        left = told - now
        _mv = [x for x in m.get("by_moves") or [] if float(x.get("t") or 0) >= told]
        if left <= 0 and _mv:
            _nx = max(float(x.get("to") or 0) for x in _mv)
            L.append("Word: LATE, TIME ALREADY MOVED %d time(s) since %s (latest new time you gave: %s). Another new time on the "
                     "same road is not an answer. Decide which this is: a WEAK SEARCH (the roads used so far could not see what "
                     "exists - change them: other terms, other languages, registries and directories, official data, "
                     "publications, people who would know) or REAL SCARCITY (what they asked for barely exists - then the full "
                     "count cannot be promised). Either way, hand over now what is VERIFIED with its sources and its limits, "
                     "and let them choose: a new road with a reason to expect results, a smaller scope at an adjusted price, "
                     "or a refund. The scope changes only with their yes." % (len(_mv), loc(told), loc(_nx)))
        elif left <= 0:
            L.append("Word: LATE - the time you told them has passed. Say so plainly once, with the new honest time - and if "
                     "the road you are on is what made it late, say what you change, not only when.")
        elif st != "waiting" and left < 6 * 3600 and (_plan_frac(m) < 0.5 if _plan_frac(m) is not None else
                                                     float(c.get("done_steps") or 0) < 0.5 * float(c.get("steps") or 1)):
            # 12-11 (a paid list job: 1 of 25 found, 56 min left, the word said ON TRACK - steps SPENT were read as progress): progress
            # is where the job stands on its own plan; in the last hour an unfinished job needs a decision, not more search
            if left < 3600:
                L.append("Word: AT RISK, LAST HOUR - the job is at step %s of its plan and the time you told them comes in %s. "
                         "Decide now, before it passes: deliver what is VERIFIED so far with its limits said plainly, and "
                         "offer them a choice (a new time you can keep, a smaller scope at an adjusted price, or a refund) - "
                         "never let the time pass in silence." % (_plan_pos(m), _span(left)))
            else:
                L.append("Word: AT RISK - still ahead of the time, but less than half the job's plan is done (step %s). Not "
                         "late: no apology for lateness; say it only if it changes what they should expect." % _plan_pos(m))
        else:
            L.append("Word: ON TRACK - the time has not come. Do not apologise or call it late; a progress note is optional.")
    return " ".join(L)


def _held_open(m, msgs=None):
    """12-11 (owner: "held messages remain outstanding responsibilities until their information has actually been
    communicated - an unrelated conversation must not count"): held words stay owed until a word of his to them about that
    job goes out (it supersedes them) or he says, in a mission action, that his message covered them (held_said)"""
    return [h for h in m.get("held_tells") or [] if h.get("state", "pending") in ("pending", "queued")]


def _back_t(cid):
    """when they last showed up: their last message or the last time they opened the chat"""
    try:
        c = json.load(open(os.path.join(HERE, "chats", cid + ".json"), encoding="utf-8"))
    except Exception:
        return 0.0
    lu = max([float(x.get("t") or 0) for x in c.get("msgs") or [] if x.get("role") in ("user", "doc", "image", "show")] or [0])
    return max(lu, float(c.get("seen_t") or 0))


def _hid():
    return __import__("uuid").uuid4().hex[:10]


def _held_trim(H):
    """at most 10 owed words per job - his own ("his") are kept before app-kept progress"""
    H = list(H or [])
    while len(H) > 10:
        _pg = [h for h in H if h.get("kind") == "progress" and h.get("state", "pending") == "pending"]
        H.remove(_pg[0] if _pg else H[0])
    return H


def report_landed(q, folded=(), held=False):
    """2026-12-12: a report is in their chat (checked by its rid) - the owed words it carried are told (or, for app-kept
    progress replaced by a later word of the job, superseded). Kept in held_past + the log: history is never erased."""
    rids = {x.get("rid") for x in [q] + list(folded or []) if x.get("rid")}
    if not rids:
        return 0
    n = 0
    with _LK:
        D0 = _load()
        for m in D0["missions"]:
            H = m.get("held_tells") or []
            done_ = [h for h in H if h.get("state") == "queued" and h.get("rid") in rids]
            if not done_:
                continue
            m["held_tells"] = [h for h in H if h not in done_]
            m["held_past"] = ((m.get("held_past") or []) + [{"t": time.time(), "text": str(h.get("text"))[:300],
                                                            "how": h.get("how") or "told", "rid": h.get("rid")} for h in done_])[-6:]
            m["log"].append({"t": time.time(), "kind": "note", "text": "owed words %s (report %s %s): %s" % (
                "told" if any(h.get("how") != "superseded" for h in done_) else "replaced by a later word",
                ",".join(sorted(rids)), "HELD at delivery, not delivered" if held else "landed",
                " | ".join(str(h.get("text"))[:100] for h in done_))[:500]})
            n += len(done_)
        if n:
            _save(D0)
    return n


def report_failed(q):
    """a report that will not land (given up / dropped): the owed words it carried are owed again"""
    rid = q.get("rid")
    if not rid:
        return 0
    n = 0
    with _LK:
        D0 = _load()
        for m in D0["missions"]:
            for h in m.get("held_tells") or []:
                if h.get("state") == "queued" and h.get("rid") == rid:
                    h["state"] = "pending"
                    h.pop("rid", None)
                    n += 1
        if n:
            _save(D0)
    return n


def reconcile_held(now=None):
    """restart / lost-report recovery: words queued under a report for 15+ min - landed (its rid is in their chat) -> told;
    still in the outbox -> wait; nowhere (process died, the report was diverted to the card, a repeat) -> owed again"""
    now = now or time.time()
    try:
        D = _load()
    except Exception:
        return
    Q = []
    for f in (OUTBOX, INFLIGHT):
        try:
            Q += json.load(open(f, encoding="utf-8")) or []
        except Exception:
            pass
    inq = {x.get("rid") for x in Q if x.get("rid")}
    chats = {}
    for m in D["missions"]:
        for h in m.get("held_tells") or []:
            if h.get("state") != "queued" or now - float(h.get("qt") or 0) < 900 or h.get("rid") in inq:
                continue
            if m["cid"] not in chats:
                try:
                    chats[m["cid"]] = {x.get("rid") for x in json.load(open(os.path.join(HERE, "chats", m["cid"] + ".json"),
                                                                            encoding="utf-8")).get("msgs") or [] if x.get("rid")}
                except Exception:
                    chats[m["cid"]] = set()
            if h.get("rid") in chats[m["cid"]]:
                report_landed({"rid": h["rid"]})
            else:
                report_failed({"rid": h["rid"]})


def now_count(uid, span=86400):
    """how many of his reports to this person carried "now" in the last span seconds"""
    t0 = time.time() - span
    return sum(1 for m in _load()["missions"] if m.get("uid") == uid
               for x in m.get("log") or [] if x.get("kind") == "tell" and x.get("now") and float(x.get("t") or 0) > t0)


def hold_at_delivery(q):
    """2026-12-12 (owner, communication programme point 1/4/6: judgement, not a timer; holding a word never stops the work):
    called by the app when a job report is about to land while the person has not opened the chat since his last message.
    Ordinary progress becomes OWED words on the job (held_tells) - the same store his own "later" uses - so his chat sees
    them, his desk folds them into ONE message when they come back (person_now / held_said), and the job's next word
    supersedes them. What goes anyway (returns ""): his own "now" mark, files, a price/ref, choices, a finished / stuck /
    cancelled job, a job waiting on THEM, or a time told to them within 3 h or passed. Facts only, no model call."""
    if q.get("now") or q.get("give") or q.get("ref") or q.get("cards") or q.get("covers") or \
            q.get("status") in ("done", "stuck", "cancelled", "waiting"):
        return ""
    now = time.time()
    with _LK:
        D0 = _load()
        for m in D0["missions"]:
            if m["id"] != q.get("mid"):
                continue
            if m["status"] not in OPEN or m["status"] == "waiting":
                return ""
            _by = float(m.get("by") or 0)
            if _by and _by - now < 3 * 3600:
                return ""
            txt = str(q.get("text") or "")[:1500]
            m.setdefault("held_tells", []).append({"t": now, "text": txt, "at": "delivery", "hid": _hid(), "kind": "progress",
                                                   "state": "pending", "from_rid": q.get("rid")})
            m["held_tells"] = _held_trim(m["held_tells"])
            qt = float(q.get("t") or now)
            for x in reversed(m["log"]):       # the person was not told: the log says so (truth for "no news yet" checks)
                if x.get("kind") == "tell" and 0 <= qt - float(x.get("t") or 0) < 900:
                    x["kind"] = "held"
                    x["held_at"] = "delivery"
                    break
            else:
                m["log"].append({"t": now, "kind": "held", "text": txt[:300]})
            m["log"].append({"t": now, "kind": "note", "text": "progress words kept for their return - they had not opened "
                             "the chat since my last message; the job card keeps showing the work"})
            m["log"] = m["log"][-60:]
            _save(D0)
            break
        else:
            return ""
    report_landed(q, held=True)                # the progress this one replaced is superseded (it is now the owed word)
    return "held"


def held_back_due(now=None):
    """jobs whose person came back after words were held for them: due now, once per return"""
    # 2026-12-16 (owner: "not 4 messages dumped at once, one consolidated message"): ONE job per person wakes for a return -
    # the one with the newest held word; its sitting sees every job's held words (person_now) and covers them in one message.
    # A sibling never wakes for the same return (its words are covered or still listed for the next one).
    out, cache, pick = [], {}, {}
    M = _load()["missions"]
    woke = {}
    for m in M:
        woke[m.get("cid")] = max(woke.get(m.get("cid"), 0.0), float(m.get("held_woke_t") or 0))
    for m in M:
        _pd = [h for h in m.get("held_tells") or [] if h.get("state", "pending") == "pending"]
        if m["status"] in OPEN and _pd:
            if m["cid"] not in cache:
                cache[m["cid"]] = _back_t(m["cid"])
            bt = cache[m["cid"]]
            if bt > min(float(h.get("t") or 0) for h in _pd) and bt > woke.get(m["cid"], 0.0):
                _nt = max(float(h.get("t") or 0) for h in _pd)
                if m["cid"] not in pick or _nt > pick[m["cid"]][0]:
                    pick[m["cid"]] = (_nt, m)
    out = [v[1] for v in pick.values()]
    return out


def person_now(cid, name=""):
    """12-11 (owner: "he doesn't care if the user is absent or not"): each job saw only itself, so 8 jobs sent 7 reports in 25 h
    to a member who had not written or opened the chat. The person as a friend would see them, across all their jobs: when
    they last wrote, what of his waits unanswered, whether they even opened it. Facts only - what to do with them is his."""
    try:
        c = json.load(open(os.path.join(HERE, "chats", cid + ".json"), encoding="utf-8"))
    except Exception:
        return ""
    msgs = c.get("msgs") or []
    lu = max([float(x.get("t") or 0) for x in msgs if x.get("role") == "user"] or [0])
    mine = [x for x in msgs if x.get("role") in ("ai", "file") and float(x.get("t") or 0) > lu and str(x.get("text") or x.get("name") or "").strip()]
    seen = float(c.get("seen_t") or 0)
    unseen = [x for x in mine if float(x.get("t") or 0) > seen]
    who = name or "they"
    if not lu:
        head = "%s has never written in this chat." % who
    else:
        head = "%s last wrote %s." % (who, _ago(lu))
    if not mine:
        head += " Nothing of yours waits after their last word."
    else:
        head += " Since then you sent %d message(s) they have not answered%s:" % (
            len(mine), (", %d of them after the last time they opened the chat (%s)" % (len(unseen), _ago(seen) if seen else "never"))
            if unseen else ", they have opened the chat since")
        for x in mine[-5:]:
            head += "\n    [%s] %s" % (_ago(float(x["t"])), str(x.get("text") or x.get("name") or "")[:160].replace("\n", " "))
    held, past = [], []
    for m in _load()["missions"]:
        if m.get("cid") == cid and m["status"] in OPEN:
            held += [dict(h, _mid=m["id"]) for h in _held_open(m) if h.get("state", "pending") == "pending"]
            past += [dict(h, _mid=m["id"]) for h in m.get("held_past") or []
                     if h.get("how") == "superseded" and time.time() - float(h.get("t") or 0) < 48 * 3600]
    if past:
        head += ("\n  EARLIER WORDS OF YOURS REPLACED BY A LATER UPDATE (they never saw these; if one held something that still "
                 "matters - a warning, a discovery, a question, a commitment - it belongs in your next message): " + " ; ".join(
                     "[%s %s] %s" % (h["_mid"], _ago(float(h["t"])), str(h["text"])[:160]) for h in past[-4:]))
    try:
        import kino_voice_gate as _KVGr
        head += "\n  " + _KVGr.reach_text(c.get("uid") or "")
    except Exception:
        pass
    try:                                       # 2026-12-12 (one voice, point 5): the same book of promised work his chat sees
        _ow = __import__("kino_commit").owed_line(c.get("uid"))
        if _ow:
            head += "\n  " + _ow.replace("\n", "\n  ")
    except Exception:
        pass
    if held:
        _bk = max(lu, seen) > min(float(h["t"]) for h in held)
        head += ("\n  WORDS YOU HELD FOR THEM, STILL OWED (%s): " % (
            "THEY ARE BACK - these are still not told; tell them now, the ones still true, together in one message; once your "
            "message covers them (or the conversation already did), add \"held_said\": true to that mission action"
            if _bk else "they have not been back since")) + " ; ".join(
            "[%s %s] %s" % (h["_mid"], _ago(float(h["t"])), str(h["text"])[:200]) for h in held[-8:])
    head += ("\n  Whatever you send now lands on top of this, in their chat and as a push on their phone. While they are away, "
             "a word that can wait may be kept for their return: \"later\": true with the tell. What never waits for them: "
             "a finished deliverable, a change to a time you gave them, a real problem, a payment, a decision that has a "
             "deadline - those go now, even if they are away. Ordinary progress sent while they have not opened the chat "
             "since your last message is kept for their return by itself; when YOU judge a word must reach them now (a "
             "discovery that changes things, a problem, something they would want to know at once), add \"now\": true.")
    return "THE PERSON NOW (all their jobs together, not just this one): " + head


def situation(m, msgs=None):
    """2026-12-16 (owner "ONE KINO - one authoritative shared understanding"; 12-15 tests: a job asked a child's age the chat
    already knew, kept a goal the person had changed, two jobs on one sum used 2300 and 1500 of costs, and a job's words
    switched from tu to vous). What the chat side already knows, read LIVE from the same stores the chat prompt reads - never
    a copy made when the job began: their memory (portrait, goal, asked-once-for-all, decisions, life), their life threads,
    EVERY word they wrote since this job began, the other jobs for them with their results and how far each got, and the
    voice of the chat. Facts only; what to do with them is his."""
    m = m or {}
    cid, uid = m.get("cid") or "", m.get("uid") or ""
    L = []
    if msgs is None:
        try:
            msgs = json.load(open(os.path.join(HERE, "chats", cid + ".json"), encoding="utf-8")).get("msgs") or []
        except Exception:
            msgs = []
    try:
        P = json.load(open(os.path.join(HERE, "persons.json"), encoding="utf-8")) or {}
    except Exception:
        P = {}
    person = P.get(uid) or uid
    try:
        mm = json.load(open(os.path.join(HERE, "chat_memory", "".join(ch for ch in person if ch.isalnum() or ch == "_")
                                         + ".json"), encoding="utf-8")) or {}
    except Exception:
        mm = {}
    if (mm.get("portrait") or {}).get("text"):
        L.append("WHO THEY ARE (your portrait): " + str(mm["portrait"]["text"])[:500])
    if (mm.get("their_goal") or {}).get("text"):
        L.append("THEIR AIM: " + str(mm["their_goal"]["text"])[:200])
    st_ = [str(x.get("text") or "") for x in mm.get("standing") or [] if isinstance(x, dict)][-5:]
    if st_:
        L.append("WHAT THEY ASKED OF YOU ONCE FOR ALL (holds for this job too): " + " | ".join(x[:160] for x in st_))
    dc = [x for x in mm.get("decisions") or [] if isinstance(x, dict)][-4:]
    if dc:
        L.append("DECIDED TOGETHER: " + " | ".join(str(x.get("what"))[:140] for x in dc))
    lf = [str(x.get("fact") or "") for x in mm.get("life") or [] if isinstance(x, dict)][-4:]
    if lf:
        L.append("THEIR LIFE (facts they told you): " + " | ".join(x[:160] for x in lf))
    try:
        import kino_lifemem as _KLMs
        if _KLMs.mode() == "on":
            _lb = _KLMs.block(person, str(m.get("what") or "")[:300])
            if _lb:
                L.append(_lb[:1600])
    except Exception:
        pass
    t0 = float(m.get("t") or 0)
    said = [x for x in msgs if x.get("role") == "user" and float(x.get("t") or 0) >= t0 - 1800]
    if said:
        L.append("EVERY WORD THEY WROTE SINCE THIS JOB BEGAN (oldest first - the newest wins; what they already told you is "
                 "known: never ask it again; if they changed what they want, the job follows the change): " + " | ".join(
                     "[%s] %s" % (_ago(float(x.get("t") or 0)), str(x.get("text") or "")[:220].replace("\n", " "))
                     for x in said[-14:]))
    # 2026-12-16 (owner V2 pt 7, florist: the chat handed over the finished listing, then the job sent its older version
    # and asked again for the address): what his chat already gave them since this job began - the job builds on it
    gave = [x for x in msgs if x.get("role") == "ai" and float(x.get("t") or 0) >= t0 and x.get("mission") != m.get("id")
            and str(x.get("text") or "").strip()]
    if gave:
        L.append("WHAT YOU ALREADY GAVE THEM IN THE CHAT SINCE THIS JOB BEGAN (oldest first; it is in their hands - this job "
                 "builds on it, never sends an older version or asks again for what it used): " + " || ".join(
                     "[%s%s] %s" % (_ago(float(x.get("t") or 0)), (", job " + str(x.get("mission"))) if x.get("mission") else "",
                                    str(x.get("text") or "")[:600].replace("\n", " ")) for x in gave[-5:]))
    sib = []
    for o in _load()["missions"]:
        if o.get("cid") != cid or o.get("id") == m.get("id"):
            continue
        if o["status"] not in OPEN and time.time() - max([float(o.get("t") or 0)] + [float(x.get("t") or 0)
                                                           for x in o.get("log") or [] if isinstance(x, dict)]) > 48 * 3600:
            continue
        res = next((str(x.get("text") or "") for x in reversed(o.get("log") or []) if x.get("kind") in ("verify", "tell", "step")), "")
        r_, p_ = evidence_rung(o, msgs)
        sib.append("%s \"%s\" %s - %s (%s)%s" % (o["id"], str(o.get("what") or "")[:90], o["status"], r_, p_[:80],
                                                (" | last: " + res[:260]) if res else ""))
    try:                                       # 2026-12-16 (owner pt 1: questions coordinated, not merely delayed): what your
        _QQ = []                               # other jobs already wrote to them that is still on its way (not in the chat yet)
        for _f in (OUTBOX, INFLIGHT):
            try:
                _QQ += json.load(open(_f, encoding="utf-8")) or []
            except Exception:
                pass
        _QQ = [q for q in _QQ if q.get("cid") == cid and q.get("mid") != m.get("id") and str(q.get("text") or "").strip()]
        if _QQ:
            L.append("ALREADY ON ITS WAY TO THEM from your other jobs (written, not in their chat yet - %s waiting for them to "
                     "see your last message): %s. They will read these too: do not ask again what these already ask, and "
                     "an answer to them may answer this job." % (
                         "a question" if any(q.get("status") == "waiting" for q in _QQ) else "nothing",
                         " || ".join("[%s, %s, %s] %s" % (q.get("mid"), q.get("status"), _ago(float(q.get("t") or 0)),
                                                           str(q.get("text"))[:240].replace("\n", " ")) for q in _QQ[-4:])))
    except Exception:
        pass
    if sib:
        L.append("YOUR OTHER JOBS FOR THEM (one mind: the same figures, the same assumptions, no double work - if another "
                 "job already covers this, build on its result or say so; a number you use must match the one already "
                 "given unless you say why it changed): " + " || ".join(sib[-6:]))
    L.append("YOUR VOICE: you are the same Kino who talks with them in the chat above - the same way of addressing them "
             "(tu or vous exactly as the chat does), the same warmth and length. A job update is you talking, not a report.")
    return "WHAT YOU ALREADY KNOW (live, shared with your chat):\n  " + "\n  ".join(L)


def owed_brief(cid):
    """2026-12-12 (one voice, point 5): one short line for his unprompted moments (inner voice): the words about their jobs
    he still owes them, so a quiet moment can be the right time to bring them - or clearly not. Facts only."""
    H = []
    for m in _load()["missions"]:
        if m.get("cid") == cid and m["status"] in OPEN:
            H += [(m.get("what") or m["id"], h) for h in _held_open(m) if h.get("state", "pending") == "pending"]
    if not H:
        return ""
    return ("WORDS YOU STILL OWE THEM about their jobs (%d, oldest %s; your work desk tells them together when they are back): %s"
            % (len(H), _ago(min(float(h["t"]) for _, h in H)), " ; ".join("[%s] %s" % (str(w)[:40], str(h["text"])[:140]) for w, h in H[-4:])))


def block(limit=6, only=None):
    """for his work session: the missions due now, with their history - one person's only (only = ONE job, 12-09 quick lane)"""
    if only:
        _m1 = get(only)
        D, _rest = ([_m1] if _m1 and _m1["status"] in OPEN else []), 0
    else:
        if _held_nobody():
            return ""
        D = _order(due())
        o = getattr(_SES, "owner", None)
        if o is None:
            o = _pick(D)
        _rest = len([m for m in D if _who(m) != o])
        try:
            _C = _live_claims(_load())
        except Exception:
            _C = None
        _J = getattr(_SES, "jobs", None)
        D = [m for m in D if _who(m) == o and not _held_other(m["id"], _C)
             and (_J is None or getattr(_SES, "kind", None) != "missions" or m["id"] in _J)][:limit]   # 12-12: its own jobs
    if not D:
        return ""
    L = []
    try:
        _pn = person_now(D[0]["cid"], D[0].get("name") or "")
        if _pn:
            L.append(_pn)
    except Exception:
        pass
    for m in D:
        try:                                   # 13/11 (watch): a member switched to French, the job kept writing English - the
            import robot_chat as RCl           # language is the one they write in NOW, not the one at the job's start
            _c = json.load(open(os.path.join(HERE, "chats", m["cid"] + ".json"), encoding="utf-8"))
            m = dict(m, lang=RCl.member_lang(_c, m.get("lang") or "fr"))
        except Exception:
            pass
        hist ="; ".join("[%s %s] %s" % (_ago(x["t"]), x["kind"], x["text"][:220]) for x in m["log"][-8:]) or "nothing done yet"
        if m.get("options"):                   # 15/11: what they were shown, with the links - their pick is one of these
            hist += "\n  OPTIONS YOU SHOWED THEM: " + " ; ".join("%s%s (%s)%s" % (
                "★ " if o.get("pick") else "", o.get("title"), o.get("price") or "?", (" " + o["url"]) if o.get("url") else "")
                for o in m["options"])
        _conv = ""
        try:                                   # 15/11 (watch): two sessions told a member opposite things 12 min apart ("I'll
            import kino_one as K1              # book Hippopotamus" / "confirm when you book") - each knew only its own job.
            _conv = K1.transcript((_c.get("msgs") or [])[-8:], n=8, lang=m.get("lang") or "fr")   # The conversation as it is
        except Exception:
            pass
        try:
            _adp = "\n  " + time_block(m)
        except Exception:
            _adp = ""
        try:                                   # 12-07 adaptive: what this job is FOR, the road now, the roads that failed,
            import kino_skills as _KSb         # and how he did this kind of job before (or that it is new to him)
            if m.get("objective"):
                _adp += "\n  OBJECTIVE: %s" % m["objective"]
            if m.get("done_when"):
                _adp += "\n  DONE WHEN: %s" % "; ".join(m["done_when"])
            if m.get("road"):
                _adp += "\n  ROAD NOW: %s" % m["road"]
            if m.get("failed"):
                _adp += "\n  ROADS THAT FAILED (do not retry them as they were): " + "; ".join(
                    "%s (%s)" % (f.get("road") or "?", f.get("why")) for f in m["failed"][-5:])
            if not m.get("objective"):
                _adp += "\n  (no objective written yet: in your mission action give \"objective\" and \"done_when\")"
            try:                               # 2026-12-16 (owner programme pt 6, completion instinct): where THIS job really
                _rr, _rp = evidence_rung(m, (_c.get("msgs") or []) if isinstance(_c, dict) else None)   # stands, on one
                _adp += ("\n  WHERE IT REALLY STANDS: %s (%s)%s. Thinking, researching, progress, finished, delivered, opened "
                         "and paid are different rungs - before this sitting ends, know what done means here, what remains, "
                         "the next action, whether it can happen now, and whether it is still wanted." % (
                             _rr, _rp[:200], "; paid" if m.get("paid") else ""))
            except Exception:
                pass
            try:                               # 12-11 (owner point 5): rows of the tables they sent missing from his result
                _rc = __import__("kino_deliverable").job_rows_check(m)
                if _rc and not _rc["ok"]:
                    _adp += ("\n  ROWS CHECK (the machine compared the tables they sent with the tables in your job folder): %s. "
                             "Anything you have told them that was computed from these tables may be wrong - check it again, "
                             "and tell them plainly if a figure you gave changes. A row left out on purpose: write it in the "
                             "delivered file with the reason." % _rc["summary"][:900])
            except Exception:
                pass
            try:                               # 12-11 (owner point 6): a job woke with others and its room did not fit
                _sq = __import__("kino_spend_guard").squeezed(m["id"])
                if _sq:
                    _adp += ("\n  ROOM: this job came back from waiting, but its room did not fit next to the jobs already "
                             "running (%s). Jobs already promised keep their room. Agree a later time with them before you "
                             "work on it, and tell them the time (a paid job may also be refunded if they cannot wait)." % _sq)
            except Exception:
                pass
            try:                               # 12-16 ONE KINO: the shared situation, read live
                _adp += "\n  " + situation(m, _c.get("msgs") or []).replace("\n", "\n  ")
            except Exception:
                pass
            _ub = understanding_block(m)       # 12-08 deep understanding: the job as he understands it now
            if _ub:
                _adp += "\n  " + _ub.replace("\n", "\n  ")
            _dpb = deep_block(m, "fr" if m.get("lang") == "fr" else "en")
            if _dpb:
                _adp += "\n  " + _dpb.replace("\n", "\n  ")
            _rb = route_block(m)               # 12-08 applied + delegation: the means for each part
            if _rb:
                _adp += "\n  " + _rb.replace("\n", "\n  ")
            _tb = team_block(m)                # 12-19: what Muse/Dot do for this job
            if _tb:
                _adp += "\n  " + _tb.replace("\n", "\n  ")
            _adp += "\n  " + _KSb.block((m.get("objective") or "") + " " + m["what"], "fr" if m.get("lang") == "fr" else "en").replace("\n", "\n  ")
            _unb = __import__("kino_university").block((m.get("objective") or "") + " " + m["what"])   # 12-08 University of Life:
            if _unb:                           # only lessons an independent test bore out, said as practice - never as lived
                _adp += "\n  " + _unb
        except Exception:
            pass
        L.append("- %s for %s (%s%s, opened %s, status %s%s): %s%s\n  so far: %s%s" % (
            m["id"], m.get("name") or m["uid"], ("PAID %.0f EUR" % m["eur"]) if m.get("paid") else (
                ("free (%s)" % m["terms"]["said"][:80]) if m.get("terms") else "unpaid, terms not settled"),
            (", repeats every %.0f h" % m["repeat_h"]) if m.get("repeat_h") else "", _ago(m["t"]), m["status"],
            ", THEY WRITE IN %s - every tell and every choice to them in %s, whatever language this brief is in" % (
                {"en": "ENGLISH", "fr": "FRENCH"}.get(m.get("lang", "fr"), str(m.get("lang")).upper()),
                {"en": "ENGLISH", "fr": "FRENCH"}.get(m.get("lang", "fr"), str(m.get("lang")).upper())), m["what"], _adp, hist,
            ("\n  THE CONVERSATION NOW (what you - chat or another job - already told them; stay consistent, never "
             "contradict it, never repeat it):\n  " + _conv.replace("\n", "\n  ")[-2500:]) if _conv else "") + terms_line(m))
    if D:
        L.append("Each job has a folder of its own for its files: C:\\KinoWorld\\jobs\\<job id>\\ (these: %s). What you make for a "
                 "job goes there." % ", ".join(m["id"] for m in D))
    if _rest:
        L.append("(%d more job(s), of other people, wait for a session of their own - they are not part of this one.)" % _rest)
    return "\n".join(L)


def terms_line(m):
    """12-11 (owner: two technical jobs done free, no terms ever set - "free" was what happened when nobody decided; keep his
    generosity, no forced charging): an open unpaid job whose terms he never settled shows him the plain facts - nearest
    service of his catalogue and its price - and that free is his to choose. Facts, not an instruction."""
    if m.get("status") not in OPEN or m.get("paid") or float(m.get("eur") or 0) > 0 or m.get("terms"):
        return ""
    ref = m.get("terms_ref")
    if ref is None:
        ref = ""
        try:
            import kino_catalogue as KC
            L = KC.live()
            sc = __import__("kino_recall").similar(m.get("what") or "", [x["en"] for x in L], timeout=4.0)
            if sc:
                i = max(range(len(sc)), key=lambda k: sc[k])
                if sc[i] >= 0.45:
                    ref = "%s, %s" % (L[i]["en"], KC._price(L[i]))
            _mut(lambda d, _r=ref: [x.__setitem__("terms_ref", _r) for x in d["missions"] if x["id"] == m["id"]])
        except Exception:
            ref = ""
    return (" | TERMS NOT SETTLED: you never said free or paid for this job%s%s. Free is yours to choose when you mean it; "
            "whatever you decide, say it to them once and record it in a mission action as \"terms\": \"free - <why>\" or "
            "\"quoted <price>\"" % (" (it opened from your own words, by your promise keeper)" if m.get("opened_by") == "promise" else "",
                                   ("; nearest service in your catalogue: " + ref) if ref else ""))


def _queue_fact(m):
    """2026-12-18 (owner: "doing jobs later is really an issue"; 12-17 he promised "around 21:15" from a guess and missed it):
    where the job really stands in his work queue right now - a fact for the chat, so a time he gives is one the queue can
    keep. Read from the claims and the due list, never from words."""
    try:
        if m.get("status") not in OPEN or m.get("status") == "waiting":
            return ""
        now = time.time()
        d = _load()
        if m["id"] in _live_claims(d, now):
            return " | QUEUE: a work sitting is on it RIGHT NOW"
        if float(m.get("next_t") or 0) > now + 120:
            return ""
        D = _order(due(now), now)
        ids = [x["id"] for x in D]
        if m["id"] not in ids:
            return ""
        ahead = len({_who(x) for x in D[:ids.index(m["id"])] if _who(x) != _who(m) and not _is_test(x)})
        # (the hourly room is counted per process - the chat's process cannot see the work worker's count, so it is not said)
        return " | QUEUE: due now, not started yet - %s" % (
            "%d other person(s)' job(s) before it" % ahead if ahead else "first in line")
    except Exception:
        return ""


def chat_line(uid):
    """for the chat prompt: what he is doing for this person"""
    M = for_uid(uid)
    if not M:
        return ""
    # 2026-11-12 (a member chat): "open" read as "my desk is opening the files now" four times while the job sat untouched
    # for 3.5 h. A mission nobody has worked on yet says so.
    # 2026-11-14 (watch: Matsy had accepted the Leboncoin gig, the chat side did not know and "corrected" a true message
    # three times in the night, offering a member to paste the ad himself): the helper tasks of each job, as they stand
    try:
        import kino_helpers as KHc
        _T = KHc._j().get("tasks") or []
    except Exception:
        _T = []

    def _hp(m):
        L = []
        for t in _T:
            if m["id"] in (t.get("mission"), t.get("for_mission")):
                who = t.get("helper") or "nobody yet"
                L.append("HELPER TASK %s %s (%s)%s" % (t["id"], t["status"], who, " - proof received" if t.get("proofs_in") else
                                                      (" - proof pending, it is being done: do not offer them to do it themselves"
                                                       if t["status"] == "accepted" else "")))
        return (" | " + "; ".join(L)) if L else ""

    # 2026-11-20 (v4 step 3, watch: three cancelled missions read under "MISSIONS YOU ARE CARRYING OUT"): an ended mission is
    # remembered for two days as ended, then it is the past
    def _end_t(m):
        return max([float(m.get("t") or 0)] + [float(x.get("t") or 0) for x in m.get("log") or [] if isinstance(x, dict)])
    _ended = [x for x in M if x["status"] not in OPEN and time.time() - _end_t(x) < 48 * 3600]

    # 2026-11-12: their job card shows the stage and "next update around HH:MM" - what he says matches it
    def _nx(m):
        if m["status"] not in OPEN:
            return _hp(m)
        mins = (float(m.get("next_t") or 0) - time.time()) / 60
        # 2026-11-12 (watch): "nothing is running" while a 'waiting' job sat on a member's card - open = still yours, still on their card
        return (" | STILL OPEN, its card shows in their chat: \"%s\", next update %s" % (m.get("stage") or "in progress",
                                                               "in about %d min" % mins if mins > 2 else "now")) + _queue_fact(m) + _hp(m)
    _heldtxt = ""
    try:
        _cc = None
        for m in M:
            if m["status"] in OPEN and m.get("held_tells"):
                if _cc is None:
                    _cc = (json.load(open(os.path.join(HERE, "chats", m["cid"] + ".json"), encoding="utf-8")).get("msgs") or [])
                for h in _held_open(m):
                    _heldtxt += " [%s, %s%s] %s;" % (m["id"], _ago(float(h["t"])), ", on its way to them now"
                                                     if h.get("state") == "queued" else "", str(h["text"])[:300])
    except Exception:
        _heldtxt = ""
    return ("WORDS STILL OWED TO THEM about their jobs (kept while they were away, not told yet; your work desk brings them "
            "together in ONE message after they come back, and sees this conversation). If they came for something else, "
            "answer that first - weave one in only when it fits or truly matters now; never recite the list:" + _heldtxt + "\n" if _heldtxt else "") + "; ".join("%s%s \"%s\" - %s%s%s" % ("" if m["status"] in OPEN else "ENDED ", m["id"], m["what"][:120], m["status"],
                                            (", last: " + m["log"][-1]["text"][:140]) if m["log"] else
                                            (" - JUST RECEIVED, starts within minutes (nothing found or sent yet - say what comes "
                                             "next and when, never that it is done)" if m["status"] in OPEN else ""),
                                            _nx(m) + ((" | " + time_block(m) + terms_line(m)) if m["status"] in OPEN else "")
                                            + " | EVIDENCE: %s (%s)" % evidence_rung(m)) for m in ([x for x in M if x["status"] in OPEN] + _ended[-3:])[:8])
