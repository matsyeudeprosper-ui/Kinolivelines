"""kino_ops - the ledger of consequential external actions (12-11 production review, owner point 4).

Every action that leaves a mark outside (an email, a post, a deploy, a helper asked, a payment link, a purchase request...) is
ONE operation with a persistent id, tied to its mission and to the parameters that make it that action (recipient,
destination, content, attachments by content hash). Its state is explicit:

    authorised   - someone with the right said yes (an owner card, the customer's go) - recorded, not yet tried
    claimed      - a step took it (the id is reserved; a second step / sitting / process sees it)
    in_progress  - the call to the outside has STARTED (from here a crash means: we do not know)
    succeeded    - the outside confirmed it (the call returned its success); evidence kept
    failed       - confirmed not done (refused before sending, or the outside said no) - a retry may run
    uncertain    - started and then broke (crash, timeout, a worker that died) - NO automatic retry: reconcile first

Rules (code, not judgement): a succeeded op is never repeated (the step is told when and with what evidence); an op in
progress in a live process is never started twice; an uncertain op is retried only after reconciliation - an automatic
check when one exists for that kind, else Kino looks (sent box, the page, the chat) and says what he saw ("checked").
Nothing is ever marked succeeded because it was attempted. A crashed process's in-progress ops become uncertain.
Store: robots/kino_ops.json (runtime, never committed), own cross-process lock (kino_state.xlock "kino_ops").
"""
import hashlib
import json
import os
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_ops.json")
LOCK_NAME = "kino_ops"
KEEP_S = 30 * 86400                    # succeeded ops are remembered 30 days (a repeat after that is a new decision)
FAILED_KEEP_S = 7 * 86400
STATES = ("authorised", "claimed", "in_progress", "succeeded", "failed", "uncertain")
_TL = threading.local()


def _norm(v):
    if isinstance(v, str):
        return " ".join(v.split())
    if isinstance(v, (list, tuple)):
        return [_norm(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _norm(x) for k, x in sorted(v.items())}
    return v


def file_sig(path):
    """an attachment counts by its content, not its name"""
    try:
        h = hashlib.sha1()
        with open(path, "rb") as f:
            for b in iter(lambda: f.read(1 << 16), b""):
                h.update(b)
        return h.hexdigest()[:16]
    except Exception:
        return "missing:" + os.path.basename(str(path))


def op_id(kind, params, mission=""):
    """the id is the action itself (kind + what makes it this action); the mission is LINKED on the op, not hashed - the set
    of jobs a sitting holds changes between a try and its retry, the action does not"""
    raw = json.dumps({"k": kind, "p": _norm(params or {})}, sort_keys=True, ensure_ascii=False)
    return "op" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:18]


def _pid_alive(pid):
    try:
        import kino_missions as KM
        return KM._pid_alive(pid)
    except Exception:
        return True


def _xl():
    import kino_state as KS
    return KS.xlock(LOCK_NAME, 20)


def _load():
    try:
        d = json.load(open(STORE, encoding="utf-8"))
        return d if isinstance(d, dict) and isinstance(d.get("ops"), dict) else {"ops": {}}
    except Exception:
        return {"ops": {}}


def _save(d):
    tmp = STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, STORE)


def _mut(fn):
    with _xl():
        d = _load()
        r = fn(d)
        now = time.time()
        for k in [k for k, o in d["ops"].items()
                  if (o["state"] == "succeeded" and now - float(o.get("t") or 0) > KEEP_S)
                  or (o["state"] in ("failed", "authorised") and now - float(o.get("t") or 0) > FAILED_KEEP_S)]:
            d["ops"].pop(k, None)
        _save(d)
        return r


def _ev(o, state, note=""):
    o["state"] = state
    o["t"] = time.time()
    o.setdefault("hist", []).append([int(o["t"]), state, str(note or "")[:300]])
    o["hist"] = o["hist"][-12:]


def current_mission():
    """the mission(s) the running sitting holds (kino_missions thread-local), for linking an op"""
    try:
        import kino_missions as KM
        if getattr(KM._SES, "kind", None) not in ("missions", "quick") or not getattr(KM._SES, "owner", None):
            return ""                          # outside a sitting that holds a person: his own action, no job
        return ",".join(KM.session_ids()[:4])
    except Exception:
        return ""


def get(oid):
    return _load()["ops"].get(oid)


def authorise(kind, params, mission="", by="", note=""):
    """someone with the right said yes to this exact action"""
    oid = op_id(kind, params, mission)

    def f(d):
        o = d["ops"].setdefault(oid, {"id": oid, "kind": kind, "mission": mission, "params": _norm(params)})
        if o.get("state") not in ("succeeded", "in_progress"):
            o["authorised_by"] = str(by)[:80]
            _ev(o, "authorised", note)
        return o["state"]
    return oid, _mut(f)


def claim(kind, params, mission="", checked=""):
    """-> (oid, None) when this step may do it now (state claimed), else (oid, reason it may not).
    checked: what Kino saw when he looked whether an uncertain earlier try went out (his reconciliation)"""
    oid = op_id(kind, params, mission)
    me = "%d:%d" % (os.getpid(), threading.get_ident())

    def f(d):
        o = d["ops"].get(oid)
        if o:
            st = o["state"]
            if st == "succeeded":
                return "already done at %s UTC (%s) - not done twice" % (
                    time.strftime("%d/%m %H:%M", time.gmtime(float(o["t"]))), str(o.get("evidence") or "confirmed")[:160])
            if st in ("claimed", "in_progress"):
                if _pid_alive(str(o.get("by") or "0:").split(":")[0]) and time.time() - float(o["t"]) < 1800:
                    return "another step is doing this exact action right now - wait for its result"
                _ev(o, "uncertain", "its process stopped while %s" % st)
                st = "uncertain"
            if st == "uncertain":
                rec = _reconcile(o)
                if rec == "succeeded":
                    return "already done (confirmed on reconciliation: %s) - not done twice" % str(o.get("evidence") or "")[:160]
                if rec != "not_done" and not str(checked or "").strip():
                    return ("an earlier try of this exact action broke off and nobody knows if it went out (%s). Look first "
                            "(your sent mail, the page, their chat); if it did NOT go out, do it again with \"checked\": what "
                            "you saw. If it did, do not repeat it." % (o.get("hist") or [[0, "", "?"]])[-1][2][:120])
                if str(checked or "").strip():
                    o["reconciled"] = "Kino looked: " + str(checked)[:200]
        o = d["ops"].setdefault(oid, {"id": oid, "kind": kind, "mission": mission, "params": _norm(params)})
        o["by"] = me
        o["tries"] = int(o.get("tries") or 0) + 1
        _ev(o, "claimed")
        return None
    try:
        return oid, _mut(f)
    except Exception as e:
        return oid, "the action ledger could not be read (%s) - try again in a moment" % str(e)[:80]


def started(oid):
    """the outside call begins now: from here a break = uncertain"""
    _set(oid, "in_progress")


def succeeded(oid, evidence=""):
    _set(oid, "succeeded", evidence, evidence=str(evidence)[:300])


def failed(oid, why=""):
    _set(oid, "failed", why)


def uncertain(oid, why=""):
    _set(oid, "uncertain", why)


def _set(oid, state, note="", **kw):
    def f(d):
        o = d["ops"].get(oid)
        if o:
            o.update(kw)
            _ev(o, state, note)
    try:
        _mut(f)
    except Exception:
        pass


# ---- automatic reconciliation per kind (None = no automatic check: Kino looks) -------------------------------------
def _reconcile(o):
    fn = RECONCILE.get(o.get("kind"))
    if not fn:
        return None
    try:
        r = fn(o)
    except Exception:
        return None
    if r == "succeeded":
        o["evidence"] = "found on reconciliation"
        _ev(o, "succeeded", "reconciled: it did go out")
    elif r == "not_done":
        _ev(o, "failed", "reconciled: it did not go out")
    return r


def _rec_idempotent(o):
    return "not_done"                  # repeating it changes nothing (a deploy of the same folder): retry is safe


def _rec_email(o):
    """his sent list (kino_mail.json "sent", written right after the mail service took the letter): found -> it went;
    not found -> unknown (the break may have come between the hand-over and the list) - Kino looks in his sent mail"""
    import kino_mail as KM
    p = o.get("params") or {}
    t0 = min([h[0] for h in o.get("hist") or [] if h[1] == "claimed"] or [0]) - 5
    for x in reversed((KM._load().get("sent") or [])[-300:]):
        if float(x.get("t") or 0) < t0:
            break
        if str(x.get("to") or "").lower() == p.get("to") and " ".join(str(x.get("subject") or "").split()) == p.get("subject"):
            return "succeeded"
    return None


RECONCILE = {"deploy": _rec_idempotent, "publish": _rec_idempotent, "email": _rec_email}


def sweep():
    """reconciliation pass (missions tick / start-up): in-progress ops of dead processes become uncertain, then are
    reconciled automatically where a check exists -> number changed"""
    n = [0]

    def f(d):
        for o in d["ops"].values():
            if o["state"] in ("claimed", "in_progress") and not _pid_alive(str(o.get("by") or "0:").split(":")[0]):
                _ev(o, "uncertain" if o["state"] == "in_progress" else "failed", "its process stopped")
                n[0] += 1
            if o["state"] == "uncertain" and o.get("kind") in RECONCILE:
                _reconcile(o)
    try:
        _mut(f)
    except Exception:
        pass
    return n[0]


# 12-25 (acceptance gaps, point 3): the same post was tried 61 times in a day and 92 times over 4 days - every try new words,
# so a new op, each refused by the same rule. A place that refused his reply PLACE_CAP times in PLACE_WINDOW_S is left alone
# (no new try, no review call): the rule did not change, more words will not change it.
PLACE_CAP = 3
PLACE_WINDOW_S = 48 * 3600


def place_refusals(kind, url, now=None, ops=None):
    """how many recent ops of this kind at this url ended failed (a refusal or an error answer) - read only"""
    if not url:
        return 0
    now = now or time.time()
    ops = _load()["ops"] if ops is None else ops
    return sum(1 for o in ops.values() if o.get("kind") == kind and o.get("state") == "failed"
               and str((o.get("params") or {}).get("url") or "") == str(url) and (o.get("t") or 0) >= now - PLACE_WINDOW_S)


def open_for(mission):
    """ops of a mission that are not settled (in progress / uncertain) - shown to the sitting"""
    m = str(mission or "")
    return [o for o in _load()["ops"].values() if m and m in str(o.get("mission") or "").split(",")
            and o["state"] in ("claimed", "in_progress", "uncertain")]


class Op:
    """with Op(kind, params, mission) as op: if op.refused: return op.refused; op.started(); ...; op.ok(evidence)
    An exception after started() -> uncertain; before -> failed. Leaving the block without ok()/fail() after started()
    -> uncertain (never succeeded by default)."""

    def __init__(self, kind, params, mission=None, checked=""):
        self.kind, self.params = kind, params
        self.mission = current_mission() if mission is None else str(mission)
        self.checked = checked
        self.oid, self.refused, self._started, self._end = None, None, False, False

    def __enter__(self):
        self.oid, self.refused = claim(self.kind, self.params, self.mission, self.checked)
        return self

    def started(self):
        self._started = True
        started(self.oid)

    def ok(self, evidence=""):
        self._end = True
        succeeded(self.oid, evidence)

    def fail(self, why=""):
        self._end = True
        failed(self.oid, why)

    def unsure(self, why=""):
        self._end = True
        uncertain(self.oid, why)

    def __exit__(self, et, ev, tb):
        if self.refused or self._end or not self.oid:
            return False
        if et is not None:
            (uncertain if self._started else failed)(self.oid, "%s: %s" % (et.__name__, str(ev)[:200]))
        else:
            (uncertain if self._started else failed)(self.oid, "the step ended without a confirmed result")
        return False
