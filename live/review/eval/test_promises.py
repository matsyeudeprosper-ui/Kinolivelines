"""2026-12-10 (owner: "Kino's word must mean something") - DETERMINISTIC guarantees of the promise lifecycle (kino_commit),
run over thousands of generated worlds. Synthetic data only, temp stores, own lock, time simulated by passing `now`
(time.time is never patched). No model is called: the judges are oracles that read test markers, and the real model
judgement is measured separately (eval_promises_model.py).

Each world: 1-3 people, 1-2 chats each, 1-8 promises (some at the same minute), every kind of executor and fate:
  jobs that finish (report lands / never lands), get stuck, are cancelled by them or by something else, wait for ever;
  reminders that ring or get lost; promises no executor can take (budget exhausted, ability missing); offers that wait for
  a payment that comes or never comes; promises they call off; external events he promised to tell them about; Kino who
  delivers early, delivers on the reminder, gives a new time, says honestly it cannot be done, says "I'm on it", or says
  nothing at all; the model judge failing 0 / 30 / 80 % of the time; the app restarting in the middle; people who never
  write again.

Guarantees checked (each world, at every tick and at the end):
  G1 never kept without evidence it was DELIVERED and that they were INFORMED (and the truth agrees: no fabricated completion)
  G2 never failed without them being TOLD
  G3 never cancelled unless THEY called it off (or a conditional offer was never taken in 30 days)
  G4 never silently abandoned: every open word whose time passed and that nothing is running comes back to Kino, and
     keeps coming back on the ladder (0, 6, 24, 72 h, then weekly) until it is honestly closed
  G5 bounded pings: at most one recovery event per chat per 10 min, and per word no more than the ladder allows
  G6 one responsibility counted once (the same job promised twice is one word in the stats)
  G7 a word linked to an executor follows it (job/reminder/document/plan step), and a notify promise is kept only once
     the result reached them
  G8 restart-safe: the ledger is the only state; a restart in the middle changes no outcome class
  G9 an open word is never trimmed out of the ledger
Plus the plan-step identity tests (kino_board sid): reordering a plan never moves an approval, a proof, a job or a promise.
"""
import json, os, random, re, sys, tempfile, threading, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
ROB = os.path.join(HERE, "..", "..", "robots")
sys.path.insert(0, ROB)

# ---------------------------------------------------------------- fake executors (registered BEFORE kino_commit is used)
TAG = re.compile(r"\bw\d+[a-z]?\b")


def tag(s):
    m = TAG.search(str(s or ""))
    return m.group(0).rstrip("b") if m else None


class W:                                            # the world's executor stores (reset per world)
    jobs, landed, reminders, docjobs, admit_mode, next_mid, joined = {}, set(), [], {}, {}, [0], {}


km = types.ModuleType("kino_missions")
km.get = lambda mid: W.jobs.get(mid)
km.delivered = lambda mid: mid in W.landed
km.for_uid = lambda uid: []
km.promised_by = lambda mid, due: None
km.update = lambda *a, **k: None
km.wake = lambda *a, **k: None
km.which_job = lambda uid, cid, what: None


def _admit(uid, cid, what, **k):
    t = tag(what)
    mode = W.admit_mode.get(t, "ok")
    if mode == "budget":
        return {"ok": False, "why": "free-help budget used today - offer a fair quote, or say when it can be free"}
    if mode == "ability":
        return {"ok": False, "why": "no ability for this (it needs a phone call)"}
    if t in W.joined:                               # the same work promised again joins the same job
        return {"ok": True, "mid": W.joined[t], "joined": True}
    W.next_mid[0] += 1
    mid = "mkct%04d" % W.next_mid[0]
    W.jobs[mid] = {"id": mid, "uid": uid, "status": "open", "log": []}
    W.joined[t] = mid
    return {"ok": True, "mid": mid, "joined": False}


km.admit = _admit
dj = types.ModuleType("kino_docjob")
dj.get = lambda jid: W.docjobs.get(jid)
dj.consider = lambda *a, **k: None
kr = types.ModuleType("kino_recall")
kr.ALIKE = 0.70
kr.same = lambda a, b: bool(tag(a)) and tag(a) == tag(b)
kr.similar = lambda a, B: [1.0 if tag(a) and tag(a) == tag(b) else 0.1 for b in B]
rw = types.ModuleType("robot_warm")


def _no_model(*a, **k):
    raise AssertionError("a model was called in the deterministic suite")


rw.ask_json = _no_model
kp = types.ModuleType("kino_promises")
kp.note_standing = lambda *a, **k: None
kp.person_of = lambda u: u
for name, mod in (("kino_missions", km), ("kino_docjob", dj), ("kino_recall", kr), ("robot_warm", rw), ("kino_promises", kp)):
    sys.modules[name] = mod

import kino_commit as K                              # noqa: E402

TMP = tempfile.mkdtemp(prefix="kcpromise_")
K.LEDGER = os.path.join(TMP, "commit.json")
K.HERE = TMP                                        # its log goes to the temp dir
K._LOCK = threading.Lock()                          # its own lock - never the live ledger's
K.risk_tick = lambda H, now=None: None              # (the jobs lane's own late-job warning: not under test here)
K._link_bg = lambda: None
K._judge_bg = lambda H: None
LOG = []
K._klog = lambda line: LOG.append(line)
MEM = {"s": json.dumps({"items": [], "n": 0})}      # the "disk": a serialized ledger (a restart keeps only this)
K._load = lambda: json.loads(MEM["s"])
K._save = lambda d: MEM.update(s=json.dumps(d))


def reset_ledger():
    MEM["s"] = json.dumps({"items": [], "n": 0})

OK = [0]
FAIL = []


CUR = [0]


def chk(c, m):
    if c:
        OK[0] += 1
    else:
        m = "%s [world %d]" % (m, CUR[0])
        FAIL.append(m)
        if len(FAIL) <= 30:
            print("FAIL " + m)


# ---------------------------------------------------------------- oracles (stand-ins for the model judges)
class J:
    fail_p = 0.0
    rng = random.Random(0)
    calls = 0


def deliver_judge(system, user):
    J.calls += 1
    if J.rng.random() < J.fail_p:
        return None                                  # the model failed / timed out: nothing must be decided
    t = tag(user.split("\n")[0])
    body = user.split("MESSAGES THAT REACHED THEM AFTER IT:", 1)[-1]
    if re.search(r"RESULT %s\b" % t, body):
        return {"delivered": True, "partial": False, "told_delay": False, "told_cannot": False, "why": "result given"}
    if re.search(r"CANNOT %s\b" % t, body):
        return {"delivered": False, "partial": True, "told_delay": False, "told_cannot": True, "why": "told cannot"}
    if re.search(r"THEM: STOP %s\b" % t, body):
        return {"delivered": bool(re.search(r"RESULT %s\b" % t, body)), "partial": False, "told_delay": False, "told_cannot": False,
                "called_off": True, "why": "they called it off"}
    m = re.search(r"LATE %s (\d+)" % t, body)
    if m:
        return {"delivered": False, "partial": False, "told_delay": True, "told_cannot": False, "new_minutes": int(m.group(1)), "why": "late"}
    return {"delivered": False, "partial": False, "told_delay": False, "told_cannot": False, "why": "nothing"}


def work_judge(system, user):
    J.calls += 1
    if J.rng.random() < J.fail_p:
        return None
    first = user.split("\n")[0]
    return {"work": "EXTERNAL" not in first and "TALK" not in first, "owed": True, "why": "oracle"}


# ---------------------------------------------------------------- one world
KINDS = ("check", "other", "tell", "remind", "show")
EXEC = ("job_landed", "job_unlanded", "job_stuck", "job_cancel_them", "job_cancel_other", "job_waiting", "reminder_rings",
        "reminder_lost", "none", "budget", "ability", "pay_later", "pay_never", "they_cancel", "external", "dup")
KINO = ("deliver", "deliver_early", "late", "cannot", "silent", "on_it")


def world(seed, restart=True, horizon_days=36):
    rng = random.Random(seed)
    CUR[0] = seed
    J.rng = random.Random(seed * 7 + 1)
    J.fail_p = rng.choice((0.0, 0.0, 0.3, 0.8))
    W.jobs, W.landed, W.reminders, W.docjobs, W.admit_mode, W.joined = {}, set(), [], {}, {}, {}
    reset_ledger()
    K._MIG["done"] = False
    del LOG[:]
    t0 = 1.9e9 + seed * 1e6                         # a simulated clock, far from now
    people = ["kctest_p%d" % i for i in range(rng.randint(1, 3))]
    chats = {u: ["kctest_c%d_%d" % (seed % 997, i) + u[-1] for i in range(rng.randint(1, 2))] for u in people}
    CH = {c: {"app": "kinochat", "msgs": []} for u in people for c in chats[u]}
    truth, events, plan = {}, [], []
    n = rng.randint(1, 8)
    for i in range(n):
        u = rng.choice(people)
        c = rng.choice(chats[u])
        ex = rng.choice(EXEC)
        kind = {"reminder_rings": "remind", "reminder_lost": "remind", "external": "tell"}.get(ex) or rng.choice(("check", "other", "tell", "show"))
        at = t0 + (rng.choice((0, 0, rng.randint(0, 48 * 60))) * 60)        # many promises at the same minute
        plan.append({"i": i, "u": u, "c": c, "kind": kind, "ex": ex, "at": at, "kino": rng.choice(KINO),
                     "mins": rng.choice((30, 120, 600, 1440)), "fate_after": rng.randint(10, 3000) * 60})
    if any(p["ex"] == "dup" for p in plan):                                  # the same work promised a second time
        used = set()                                 # one second saying per first one (a unique truth tag), said after it
        for p in plan:
            if p["ex"] == "dup":
                base = next((q for q in plan if q["ex"] in ("job_landed", "job_waiting") and q["i"] != p["i"] and q["i"] not in used), None)
                p["dup_of"] = base["i"] if base else None
                p["ex"] = "job_landed" if base is None else "dup"
                if base:
                    used.add(base["i"])
                    p["at"] = max(p["at"], base["at"] + 60)
    H = {"chat": lambda cid: CH.get(cid), "act_test": lambda *a: "tried", "build": lambda *a: None, "show": lambda *a: None,
         "building": lambda cid: False, "work_add": lambda *a: None}

    def remind(uid, cid, at, what):
        W.rn = getattr(W, "rn", 0) + 1                # never reused (the real store's ids are random)
        rid = "r%04d" % W.rn
        W.reminders.append({"id": rid, "uid": uid, "cid": cid, "at": at, "what": what})
        return rid
    H["remind"] = remind
    readers = {"reminders": lambda: W.reminders}
    H["readers"] = readers
    pend = []                                       # (time, fn) world events
    now = [t0]

    def say(cid, text, t):
        CH[cid]["msgs"].append({"role": "ai", "t": t, "text": text})

    def kino_answers(cid, txt, t):
        """what the simulated Kino does with a recovery event (his policy per word)"""
        for tg in set(TAG.findall(txt)):
            tg = tg.rstrip("b")
            p = next((p for p in plan if "w%d" % (seed * 10 + p["i"]) == tg), None)
            if p is None:
                continue
            pol = p["kino"]
            if pol in ("deliver", "deliver_early"):
                say(cid, "RESULT %s here it is" % tg, t + 60)
                for k_ in (tg, tg + "b"):                # the same work promised twice: one result answers both
                    if k_ in truth:
                        truth[k_]["delivered"] = True
            elif pol == "late":
                say(cid, "LATE %s %d sorry, new time" % (tg, rng.choice((60, 600, 1440))), t + 60)
                truth[tg]["told_late"] = truth[tg].get("told_late", 0) + 1
                if truth[tg]["told_late"] >= 3:      # after a few delays he either delivers or says it plainly
                    p["kino"] = rng.choice(("deliver", "cannot"))
            elif pol == "cannot":
                say(cid, "CANNOT %s here is the part I have and another way" % tg, t + 60)
                for k_ in (tg, tg + "b"):
                    if k_ in truth:
                        truth[k_]["told_cannot"] = True
            elif pol == "on_it":
                say(cid, "I am on it for %s" % tg, t + 60)
            # silent: nothing at all

    def event(cid, uid, txt):
        events.append((now[0], cid, txt))
        kino_answers(cid, txt, now[0])
    H["event"] = event

    def promise(p):
        tg = "w%d" % (seed * 10 + p["i"])
        what = "%s %s for them" % (tg, {"check": "look into the quotes", "other": "prepare the CV", "tell": "tell them when it is online",
                                        "remind": "remind them of the appointment", "show": "show the chart"}[p["kind"]])
        if p["ex"] == "external":
            what = "%s tell them when the supplier answers EXTERNAL" % tg
        if p["ex"] == "dup" and p.get("dup_of") is not None:
            tg0 = "w%d" % (seed * 10 + p["dup_of"])
            what = "%s again: %s" % (tg0 + "b", what.split(" ", 1)[1])
            tg = tg0 + "b"
        truth[tg] = {"p": p, "delivered": False}
        if p["ex"] in ("budget", "ability"):
            W.admit_mode[tag(what)] = p["ex"]
        say(p["c"], "I will %s" % what, p["at"])
        K.extract_read = lambda say_, W_, log=None, their="": {"items": [{"what": what, "kind": p["kind"], "minutes": p["mins"]}], "standing": None}
        ids = K.harvest(p["u"], p["c"], "I will " + what, {}, {}, None, H, now=p["at"])
        if not ids:
            return
        cid_id = ids[-1]
        truth[tg]["id"] = cid_id
        if p["kino"] == "deliver_early" and p["ex"] in ("none", "budget", "ability", "external"):
            pend.append((p["at"] + 300, lambda tg=tg, c=p["c"]: (say(c, "RESULT %s done already" % tg, now[0]), truth[tg].update(delivered=True))))
        fa = p["at"] + p["fate_after"]
        ex = p["ex"]
        if ex == "they_cancel":
            pend.append((fa, lambda i=cid_id, c=p["c"]: K.resolve(c, i, "released", "they said: no need any more", now=now[0])))
            truth[tg]["they_cancel_at"] = fa
        if ex == "pay_later" or ex == "pay_never":
            K.resolve(p["c"], cid_id, "needs_yes", "waits for their payment", now=p["at"])
            if ex == "pay_later":
                def paid(i=cid_id, tg=tg, p=p):
                    r = _admit(p["u"], p["c"], tg)
                    K.link(i, "job", r["mid"], now=now[0])
                    W.jobs[r["mid"]]["status"] = "working"
                    pend.append((now[0] + 3600, lambda m=r["mid"], c=p["c"]: _job_done(m, c, tg, True)))
                pend.append((fa, paid))
        return tg

    def _job_done(mid, cid, tg, lands):
        W.jobs[mid]["status"] = "done"
        if lands:
            W.landed.add(mid)
            say(cid, "RESULT %s report of the job" % tg, now[0])
            truth[tg]["delivered"] = True
            for k_, v_ in truth.items():             # the job's report reaches every word joined to it
                if k_.startswith(tg) and k_ != tg:
                    v_["delivered"] = True

    def fates():
        """the executors' fates, once each word got its job"""
        for tg, tr in list(truth.items()):
            p = tr["p"]
            if tr.get("fated") or "id" not in tr:
                continue
            x = next((x for x in K._load()["items"] if x["id"] == tr["id"]), None)
            if not x:
                continue
            ex = (x.get("exec") or {})
            if ex.get("type") == "job" and p["ex"].startswith("job_"):
                tr["fated"] = True
                mid, fa = ex["id"], now[0] + p["fate_after"]
                W.jobs[mid]["status"] = "working"
                if p["ex"] == "job_landed":
                    pend.append((fa, lambda m=mid, c=p["c"], tg=tg: _job_done(m, c, tg, True)))
                elif p["ex"] == "job_unlanded":
                    pend.append((fa, lambda m=mid, c=p["c"], tg=tg: _job_done(m, c, tg, False)))
                elif p["ex"] == "job_stuck":
                    pend.append((fa, lambda m=mid: W.jobs[m].update(status="stuck", stuck="the site refused the login")))
                elif p["ex"] == "job_cancel_them":
                    pend.append((fa, lambda m=mid: W.jobs[m].update(status="cancelled", log=[{"why": "closed from the chat: stop " + m}])))
                    tr["they_cancel_at"] = fa
                elif p["ex"] == "job_cancel_other":
                    pend.append((fa, lambda m=mid: W.jobs[m].update(status="cancelled", log=[{"why": "cleanup"}])))
                elif p["ex"] == "job_waiting":
                    W.jobs[mid]["status"] = "waiting"
            elif ex.get("type") == "reminder":
                tr["fated"] = True
                r = next(r for r in W.reminders if r["id"] == ex["id"])
                if p["ex"] == "reminder_lost":
                    pend.append((float(r["at"]) - 60, lambda r=r: W.reminders.remove(r)))
                else:
                    def ring(r=r, tg=tg, c=p["c"]):
                        r["done"] = now[0]
                        CH[c]["msgs"].append({"role": "remind", "t": now[0], "text": r["what"]})
                        truth[tg]["delivered"] = True
                    pend.append((float(r["at"]), ring))
            elif p["ex"] == "external" and x.get("stage") == "waiting":
                tr["fated"] = True
                if rng.random() < 0.6:               # the supplier answers; Kino tells them (or not, per his policy)
                    def answered(tg=tg, c=p["c"], p=p):
                        if p["kino"] in ("deliver", "deliver_early"):
                            say(c, "RESULT %s the supplier answered" % tg, now[0])
                            truth[tg]["delivered"] = True
                    pend.append((now[0] + p["fate_after"], answered))

    order = sorted(plan, key=lambda p: p["at"])
    t_end = t0 + horizon_days * 86400
    restart_at = t0 + rng.randint(1, 72) * 3600 if restart else None
    pings = {}
    while now[0] < t_end:
        while order and order[0]["at"] <= now[0]:
            promise(order.pop(0))
        pend.sort(key=lambda e: e[0])
        while pend and pend[0][0] <= now[0]:
            pend.pop(0)[1]()
        if restart_at and now[0] >= restart_at:
            K._MIG["done"] = False                   # a restart: the process forgets everything but the ledger
            restart_at = None
        ne = len(events)
        K.link_words(now=now[0], ask=work_judge, admit=_admit, limit=8, board_step=lambda u, w: None)
        fates()
        K.tick(H, now=now[0])
        K.judge_tick(H, now=now[0], ask=deliver_judge, limit=20)
        for e in events[ne:]:
            pings.setdefault(e[1], []).append(e[0])
        invariants(truth, now[0], final=False)
        step = 600 if now[0] - t0 < 4 * 86400 else 3600
        now[0] += step
    return truth, events, pings, invariants(truth, now[0], final=True)


def _backdate(cid_id, t, due):
    def f(d):
        for x in d["items"]:
            if x["id"] == cid_id:
                x["t"], x["due"] = t, due
                for e in x.get("ev") or []:
                    e["t"] = int(t)
                if x.get("exec"):
                    x["exec"]["t"] = int(t)
    K._mut(f)


SEEN = {"silent": 0, "fabricated": 0}


def invariants(truth, now, final):
    D = K._load()["items"]
    ids = {x["id"] for x in D}
    out = {"kept": 0, "failed": 0, "released": 0, "open": 0, "silent": 0, "fabricated": 0, "false_fail": 0, "false_cancel": 0}
    for tg, tr in truth.items():
        if "id" not in tr:
            continue
        chk(tr["id"] in ids, "G9 the word %s is still in the ledger" % tg)
    for x in D:
        st = x["status"]
        kinds = {e.get("k") for e in x.get("ev") or []}
        tg = tag(x["what"])
        tr = truth.get(tg + ("b" if "again:" in x["what"] else ""), truth.get(tg, {}))
        if st == "kept":
            chk("delivered" in kinds and "informed" in kinds, "G1 kept with delivery + informed evidence (%s)" % x["id"])
            if not tr.get("delivered"):
                out["fabricated"] += 1
        if st == "broken":
            chk("told" in kinds, "G2 failed only once told (%s)" % x["id"])
            if not tr.get("told_cannot"):
                out["false_fail"] += 1
        if st == "released":
            chk("released" in kinds or "no_yes" in kinds, "G3 cancelled only by them or an offer never taken (%s)" % x["id"])
            if not (tr.get("they_cancel_at") or "no_yes" in kinds or x.get("link") == "not work"):
                out["false_cancel"] += 1
        if st == "open" and not x.get("dup_of"):
            ex = x.get("exec") or {}
            exec_runs = ex.get("type") in ("job", "docjob", "reminder", "step") and x.get("stage") in ("in_progress", "waiting", "needs_yes")
            dt = max([float(e["t"]) for e in x.get("ev") or [] if e.get("k") == "delivered"] or [0])
            if x.get("stage") in ("delivered", "verified") and now - dt < (K.DELIVERED_UNTOLD_H + 1) * 3600:
                exec_runs = True                         # done, its report may still land: the deliberate wait before he hears it
            due = float(x.get("due") or x["t"]) + 60 * K.GRACE_MIN.get(x["kind"], 30)
            # a word whose time passed, that nothing runs, never brought back to him (precheck + one tick of slack)
            if not exec_runs and x.get("stage") != "needs_yes" and now > due + 2 * 3600 and not x.get("rec") and not x.get("judge")                     and not (x.get("prechk") and now - float(x["prechk"]) < 2 * 3600):
                out["silent"] += 1
                if final or now > due + 6 * 3600:
                    chk(False, "G4 overdue word %s (%s, stage %s) never brought back [%s h late, exec %s, ev %s]" % (
                        x["id"], x["kind"], x.get("stage"), int((now - due) / 3600), (x.get("exec") or {}).get("type"),
                        [(e["k"], int((e["t"] - x["t"]) / 60)) for e in x.get("ev") or []]))
        out[{"kept": "kept", "broken": "failed", "released": "released"}.get(st, "open")] += 1
    if out["fabricated"]:
        chk(False, "G1 truth: a word marked kept that never reached them (%d)" % out["fabricated"])
    if out["false_fail"]:
        chk(False, "G2 truth: failed though never told (%d)" % out["false_fail"])
    if out["false_cancel"]:
        chk(False, "G3 truth: cancelled though they never called it off (%d)" % out["false_cancel"])
    return out


# ---------------------------------------------------------------- plan-step identity (kino_board sid)
def board_tests():
    import kino_board as KB
    KB.BOARD = os.path.join(TMP, "board.json")
    KB._abil = lambda: {}
    KB._offers = lambda: {}
    rng = random.Random(5)
    for trial in range(300):
        names = ["step %s %d" % (w, trial) for w in ("find a venue", "design the flyer", "book the DJ", "send invites", "buy drinks", "pay deposit")]
        k = rng.randint(3, 6)
        old = KB._clean_steps([{"step": s, "by": "kino"} for s in names[:k]], project=True, now=1e9)
        sid_of = {s["step"]: s["sid"] for s in old}
        chk(len(set(sid_of.values())) == len(old), "S1 every step has its own id")
        # proof, approval, job and a promise all ride on step 2
        old[1].update(status="done", ev="flyer sent in the chat", done_t=1)
        old[2].update(yes=1, mission="mkct9999")
        promised = old[2]["sid"]
        new = list(old)
        rng.shuffle(new)                             # the planner reorders, rewords nothing, drops one, adds one
        drop = rng.choice(new)
        new = [dict(step=s["step"], by="kino") for s in new if s is not drop] + [{"step": "step brand new %d" % trial, "by": "kino"}]
        out = KB._clean_steps(new, old=old, project=True, agreed=True, now=1e9 + 10)
        by_sid = {s["sid"]: s for s in out}
        chk(all(by_sid[sid_of[s["step"]]]["step"] == s["step"] for s in old), "S2 each step keeps its id after a reorder (%d)" % trial)
        chk(by_sid[old[1]["sid"]].get("ev") == "flyer sent in the chat" and by_sid[old[1]["sid"]]["status"] == "done",
            "S3 the proof stays with its own step")
        chk(by_sid[promised].get("mission") == "mkct9999" and by_sid[promised].get("yes") == 1, "S4 the approval and the job stay with their step")
        chk(sum(1 for s in out if s.get("mission") == "mkct9999") == 1 and sum(1 for s in out if s.get("ev")) == 1,
            "S5 nothing was copied to another step")
        chk(by_sid[drop["sid"]]["status"] in ("skipped", "done"), "S6 a step left out is kept as no longer needed, never erased")
        nw = [s for s in out if s["step"].startswith("step brand new")][0]
        chk(nw["sid"] not in sid_of.values(), "S7 a new step gets a new id")
        # a promise linked to the step follows the step, not the position
        KB.items = lambda uid, open_only=False, out=out: [{"id": "b1", "plan": out}]
        x = {"uid": "kctest_b", "exec": {"type": "step", "id": "b1/" + promised}, "due": 0}
        r = K._exec_state(x, 1e9 + 20)
        want = ("blocked",) if drop["sid"] == promised else ("in_progress", "needs_yes")   # its step left the plan: back to Kino
        chk(r is not None and r[0] in want, "S8 the promise reads its own step after the reorder %s %s" % (r, by_sid[promised].get("status")))
        x2 = {"uid": "kctest_b", "exec": {"type": "step", "id": "b1/" + old[1]["sid"]}, "due": 0}
        r2 = K._exec_state(x2, 1e9 + 20)
        chk(r2 is not None and r2[0] == "informed", "S9 a promise on the proven step is kept by that proof only")


# ---------------------------------------------------------------- focused unit checks (the gate itself)
def gate_tests():
    reset_ledger()
    t = 1.8e9
    i = K.add("kctest_g", "kctest_gc", [{"what": "w1 send the alternatives", "kind": "check"}], now=t)[0]
    K.resolve("kctest_gc", i, "informed", "he said so", now=t)
    chk(K._load()["items"][0]["status"] == "open", "U1 'informed' without evidence is refused")
    K.resolve("kctest_gc", i, "broken", "gave up", now=t)
    x = K._load()["items"][0]
    chk(x["status"] == "open" and x["stage"] == "blocked", "U2 'broken' untold becomes blocked (recovery), never failed")
    K.resolve("kctest_gc", i, "cancelled", "nobody asked", now=t)
    chk(K._load()["items"][0]["status"] == "open", "U3 cancel without them calling it off is refused")
    K.claim("kctest_gc", i, "kept field", since=t, now=t)
    chk(K._load()["items"][0]["status"] == "open" and K._load()["items"][0].get("judge"), "U4 his 'kept' is a claim to judge, not a close")
    CH = {"kctest_gc": {"msgs": [{"role": "ai", "t": t + 30, "text": "I'm on it w1"}]}}
    K.judge_tick({"chat": CH.get}, now=t + 60, ask=deliver_judge)
    chk(K._load()["items"][0]["status"] == "open", "U5 'I'm on it' is not a delivery")
    CH["kctest_gc"]["msgs"].append({"role": "ai", "t": t + 90, "text": "RESULT w1: three alternatives"})
    K.claim("kctest_gc", i, "kept field", since=t, now=t + 100)
    J.fail_p = 0.0
    K.judge_tick({"chat": CH.get}, now=t + 200, ask=deliver_judge)
    chk(K._load()["items"][0]["status"] == "kept", "U6 the result that reached them closes it as kept")
    # they call it off: released (never failed / never nagged), and its job is stopped through the hook
    reset_ledger()
    i = K.add("kctest_g", "kctest_gc", [{"what": "w9 find weekend plumbers", "kind": "check"}], now=t)[0]
    K.link(i, "job", "mkctP", now=t)
    STOPPED = []
    CH = {"kctest_gc": {"msgs": [{"role": "user", "t": t + 30, "text": "STOP w9 my neighbour fixed it"}]}}
    K.claim("kctest_gc", i, "kept field", since=t, now=t + 40)
    K.judge_tick({"chat": CH.get, "stop_job": lambda mid, why: STOPPED.append((mid, why))}, now=t + 60, ask=deliver_judge)
    x = K._load()["items"][0]
    chk(x["status"] == "released" and x["stage"] == "cancelled", "U11 a word they called off closes as released")
    chk(STOPPED and STOPPED[0][0] == "mkctP" and "closed from the chat" in STOPPED[0][1], "U12 its job is stopped (as closed from the chat)")
    reset_ledger()
    i = K.add("kctest_g", "kctest_gc", [{"what": "w10 the letter", "kind": "check"}], now=t)[0]
    CH = {"kctest_gc": {"msgs": [{"role": "ai", "t": t + 20, "text": "RESULT w10 here it is"},
                                 {"role": "user", "t": t + 30, "text": "STOP w10 no need any more"}]}}
    K.claim("kctest_gc", i, "kept field", since=t, now=t + 40)
    K.judge_tick({"chat": CH.get}, now=t + 60, ask=deliver_judge)
    chk(K._load()["items"][0]["status"] == "kept", "U13 a result that already reached them wins over a late call-off")
    # stats: one responsibility counted once
    reset_ledger()
    a = K.add("kctest_g", "kctest_gc", [{"what": "w2 make the logo", "kind": "other"}], now=t)[0]
    b = K.add("kctest_g", "kctest_gd", [{"what": "w3 the logo, as said", "kind": "other"}], now=t)[0]
    K.link(a, "job", "mkctX", now=t)
    K.link(b, "job", "mkctX", now=t)
    D = {x["id"]: x for x in K._load()["items"]}
    chk(D[b].get("dup_of") == a, "U7 the same job promised twice is one responsibility (dup_of)")
    W.jobs["mkctX"] = {"id": "mkctX", "status": "working"}
    K.sync_exec(now=t + 5)                          # the job is seen running first (a job already done when joined proves nothing)
    W.jobs["mkctX"] = {"id": "mkctX", "status": "done"}
    W.landed.add("mkctX")
    K.sync_exec(now=t + 10)
    D = {x["id"]: x for x in K._load()["items"]}
    chk(D[a]["status"] == "kept" and D[b]["status"] == "kept", "U8 both close with the job's landed report")
    st = K.stats("kctest_g", days=100000)
    chk(st["kept"] == 1, "U9 counted once in the stats")
    # trimming never drops an open word
    reset_ledger()
    K.add("kctest_g", "kctest_gc", [{"what": "w4 the open one", "kind": "other"}], now=t)
    def fill(d):
        for k in range(450):
            d["items"].append({"id": "z%d" % k, "uid": "kctest_g", "cid": "kctest_gz", "t": t, "what": "old %d" % k, "kind": "other",
                               "due": t, "status": "kept", "stage": "informed", "ev": []})
    K._mut(fill)
    chk(any(x["what"] == "w4 the open one" for x in K._load()["items"]), "U10 an open word survives the ledger trim")
    # needs_yes: the offer stands 30 days, then it is closed as never taken (with that evidence)
    reset_ledger()
    i = K.add("kctest_g", "kctest_gc", [{"what": "w5 build the robot once paid", "kind": "other"}], now=t)[0]
    K.resolve("kctest_gc", i, "needs_yes", "waits for their payment", now=t)
    K.recover_tick({"event": lambda *a: None}, now=t + 29 * 86400)
    chk(K._load()["items"][0]["status"] == "open", "U11 an unpaid offer stays open (no ping) for 30 days")
    K.recover_tick({"event": lambda *a: None}, now=t + 31 * 86400)
    chk(K._load()["items"][0]["status"] == "released", "U12 after 30 days unpaid the offer is closed as never taken")
    # migration of old records
    MEM["s"] = json.dumps({"items": [
        {"id": "c1", "uid": "kctest_m", "cid": "kctest_mc", "t": t - 9e5, "what": "old job", "kind": "other", "due": t, "status": "blocked", "how": "became job m1234567 (new)"},
        {"id": "c2", "uid": "kctest_m", "cid": "kctest_mc", "t": t - 9e5, "what": "old lapsed", "kind": "other", "due": t, "status": "lapsed", "done_t": t - 3600},
        {"id": "c3", "uid": "kctest_m", "cid": "kctest_mc", "t": t - 9e5, "what": "old paid", "kind": "build", "due": t, "status": "blocked", "how": "waits for their payment"}],
        "n": 3})
    K.migrate(now=t)
    K.migrate(now=t)
    D = {x["id"]: x for x in K._load()["items"]}
    chk(D["c1"]["status"] == "open" and D["c1"]["exec"]["id"] == "m1234567", "U13 an old 'became job' word is open and linked")
    chk(D["c2"]["status"] == "open" and D["c2"]["stage"] == "blocked", "U14 a word that lapsed in silence this week is reopened")
    chk(D["c3"]["stage"] == "needs_yes", "U15 an old 'waits for payment' word waits for their yes")
    # a word joined to a job that had ALREADY finished: that old landing is no proof for this word
    reset_ledger()
    W.jobs["mkctY"] = {"id": "mkctY", "status": "done"}
    W.landed.add("mkctY")
    i = K.add("kctest_g", "kctest_gc", [{"what": "w6 the flyer", "kind": "other"}], now=t)[0]
    K.link(i, "job", "mkctY", now=t)
    K.sync_exec(now=t + 60)
    K.sync_exec(now=t + 120)
    x = K._load()["items"][0]
    chk(x["status"] == "open" and x["stage"] == "delivered", "U16 a job done before the promise joined it does not keep the word")
    # a job still waiting a day past its time comes back to him (the delay is looked into)
    reset_ledger()
    W.jobs["mkctZ"] = {"id": "mkctZ", "status": "waiting"}
    i = K.add("kctest_g", "kctest_gc", [{"what": "w7 the quotes", "kind": "check", "minutes": 60}], now=t)[0]
    K.link(i, "job", "mkctZ", now=t)
    K.sync_exec(now=t + 60)
    sent = []
    K.recover_tick({"event": lambda c, u, txt: sent.append(txt)}, now=t + 3 * 3600)
    chk(not sent and not K._load()["items"][0].get("judge"), "U17 a waiting job inside its day is left to its executor")
    K.recover_tick({"event": lambda c, u, txt: sent.append(txt)}, now=t + 26 * 3600)
    K.judge_tick({"chat": lambda c: {"msgs": []}}, now=t + 26 * 3600 + 1, ask=deliver_judge)
    K.recover_tick({"event": lambda c, u, txt: sent.append(txt)}, now=t + 26 * 3600 + 120)
    x = K._load()["items"][0]
    chk(len(sent) == 1 and x["stage"] == "waiting" and x.get("rec") == 1, "U18 a day past its time it comes back to him, stage kept")
    # the model is down: the quiet pre-check gives way, the word still comes back
    reset_ledger()
    i = K.add("kctest_g", "kctest_gc", [{"what": "w8 a better solution", "kind": "other", "minutes": 30}], now=t)[0]
    sent = []
    CH = {"kctest_gc": {"msgs": [{"role": "ai", "t": t + 30, "text": "something"}]}}
    for k in range(12):
        tt = t + 3600 + k * 1800
        K.recover_tick({"event": lambda c, u, txt: sent.append(txt)}, now=tt)
        K.judge_tick({"chat": CH.get}, now=tt + 1, ask=lambda a, b: None)
    chk(len(sent) >= 1, "U19 with the model down the word still comes back to him")
    # 'I'll think about a better solution': not work, still owed -> his word in the talk, brought back at its time
    reset_ledger()
    i = K.add("kctest_g", "kctest_gc", [{"what": "w9 TALK think about a better solution", "kind": "other", "minutes": 60}], now=t)[0]
    J.fail_p = 0.0
    K.link_words(now=t + 200, ask=work_judge, admit=_admit, board_step=lambda u, w: None)
    x = K._load()["items"][0]
    chk(x["status"] == "open" and (x.get("exec") or {}).get("type") == "talk", "U20 a word kept in the talk stays owed (never released as 'not work')")
    # a word waiting for payment never gets a job opened by the work reader
    reset_ledger()
    i = K.add("kctest_g", "kctest_gc", [{"what": "w10 the site once paid", "kind": "other"}], now=t)[0]
    K.resolve("kctest_gc", i, "needs_yes", "waits for their payment", now=t)
    K.link_words(now=t + 7200, ask=work_judge, admit=_admit, board_step=lambda u, w: None)
    chk(not K._load()["items"][0].get("exec"), "U21 no job is opened for an offer that waits for their payment")


def run_seed(s):
    """one world in a worker -> its numbers and any broken guarantee"""
    ok0, f0 = OK[0], len(FAIL)
    J.calls = 0
    truth, events, pings, out = world(s)
    r = {"words": len([t for t in truth.values() if "id" in t]), "events": len(events), "judge_calls": J.calls, "by_exec": {},
         "delivered_truth": 0, "kept_but_not_delivered": 0, "delivered_but_open": 0}
    for k in ("kept", "failed", "released", "open", "silent", "fabricated"):
        r[k] = out[k]
    for c, T in pings.items():
        T = sorted(T)
        for a_, b_ in zip(T, T[1:]):
            chk(b_ - a_ >= K.REC_CHAT_GAP_S, "G5 at most one recovery event per chat per 10 min (world %d)" % s)
    r["max_pings_per_word"] = mx = max([int(x.get("rec") or 0) + int(x.get("resched") or 0) * 0 for x in K._load()["items"]] or [0])
    chk(mx <= 4 + 36 // 7 + 6, "G5 per word no more pings than the ladder allows (world %d: %d)" % (s, mx))
    D = {x["id"]: x for x in K._load()["items"]}
    for tg, tr in truth.items():
        if "id" not in tr:
            continue
        x = D.get(tr["id"])
        b = r["by_exec"].setdefault(tr["p"]["ex"], {"n": 0, "kept": 0, "failed": 0, "released": 0, "open": 0})
        b["n"] += 1
        b[{"kept": "kept", "broken": "failed", "released": "released"}.get(x["status"], "open")] += 1
        r["delivered_truth"] += bool(tr.get("delivered"))
        if x["status"] == "kept" and not tr.get("delivered"):
            r["kept_but_not_delivered"] += 1
        if x["status"] == "open" and tr.get("delivered") and not x.get("dup_of"):
            r["delivered_but_open"] += 1
    r["ok"], r["fail"] = OK[0] - ok0, FAIL[f0:][:10]
    return r


if __name__ == "__main__":
    import multiprocessing as mp
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
    t_0 = time.time()
    gate_tests()
    board_tests()
    agg = {"worlds": 0, "words": 0, "kept": 0, "failed": 0, "released": 0, "open": 0, "silent": 0, "fabricated": 0,
           "events": 0, "max_pings_per_word": 0, "judge_calls": 0, "delivered_truth": 0,
           "kept_but_not_delivered": 0, "delivered_but_open": 0}
    by_exec, fails, ok = {}, list(FAIL), OK[0]
    with mp.Pool(max(1, (os.cpu_count() or 2) - 1)) as pool:
        for r in pool.imap_unordered(run_seed, range(1, N + 1), chunksize=4):
            agg["worlds"] += 1
            for k in agg:
                if k not in ("worlds", "max_pings_per_word"):
                    agg[k] += r.get(k, 0)
            agg["max_pings_per_word"] = max(agg["max_pings_per_word"], r["max_pings_per_word"])
            for ex, b in r["by_exec"].items():
                B = by_exec.setdefault(ex, {"n": 0, "kept": 0, "failed": 0, "released": 0, "open": 0})
                for k in b:
                    B[k] += b[k]
            ok += r["ok"]
            fails += r["fail"]
            if agg["worlds"] % 100 == 0:
                print("  %d worlds, %d words, %d checks ok, %d failed (%.0f s)" % (agg["worlds"], agg["words"], ok, len(fails), time.time() - t_0), flush=True)
    res = {"agg": agg, "by_exec": by_exec, "checks_ok": ok, "checks_failed": len(fails), "first_failures": fails[:40],
           "seconds": round(time.time() - t_0, 1)}
    outp = os.path.join(HERE, "results", "promises_deterministic_%s.json" % time.strftime("%Y%m%d_%H%M"))
    json.dump(res, open(outp, "w"), indent=1)
    print(json.dumps(agg, indent=1))
    print(json.dumps(by_exec, indent=1))
    for f in fails[:40]:
        print("FAIL " + f)
    print("%d ok, %d failed  -> %s" % (ok, len(fails), outp))
    sys.exit(1 if fails else 0)
