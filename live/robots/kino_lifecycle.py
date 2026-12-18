"""kino_lifecycle.py (2026-12-09, owner: "general Executive Intelligence - one lifecycle, not one engine per task type").

ONE lifecycle for every assignment at the desk, whatever the field (a website, software, a supplier, an event, helpers, a
document): Understand -> Prepare -> Execute -> Verify -> Correct -> Deliver -> Learn. The strategy is chosen per assignment
(in its brief), never by a table of task types.

What the investigation of 12-09 found (numbers in the hand-back of that day):
  - jobs closed with nothing to check them against: 1 of 22 'done' jobs had acceptance points (done_when), so the second
    look (kino_verify) had nothing to judge and mostly did not run (1 review on the 64 jobs' records);
  - the second look read only the CURRENT session: work done in an earlier sitting was invisible to it;
  - a sitting going round (same command, same answer) was only stopped, never turned to another road;
  - every step re-sent ~30 000 characters (the 10 000-character missions preamble, the whole missions block with
    conversations re-read and re-dated each step, his mind): ~13 000 tokens cache-WRITTEN per step and never read again.

What this module does (kino_work / kino_missions call it; nothing here holds a lock - writes go through kino_missions._mut):
  Understand+Prepare  brief_for(): one cheap reading per job (kept on the job, rebuilt only when the ask changes):
                      objective, deliverables (counted), acceptance (observable checks), complexity, strategy, steps, the ONE
                      blocking question, risks - with what similar past jobs taught (learned notes, matched by MEANING).
                      Mode "on": a job without objective / done_when gets the brief's (so the independent look has its
                      criteria, and 2+ criteria make that look mandatory - kino_missions.must_verify).
  Execute             Session.ctx(): what does not change in the sitting (preamble, task, briefs, mind) is built ONCE and
                      sent as the system part (cached by the model provider); each step sends only the job state (the full
                      missions block again only when a job really changed), what was done and the steps so far.
  Correct             Progress: a step that brings nothing new (same action, same answer; or several steps with no new
                      result) -> first an explicit change of approach, then a stop with the work kept.
  Verify / Deliver    kino_missions.update: the second look also reads what came back in EARLIER sittings of the job
                      (evidence kept on the job); a job that fails its look at the last return ends as an honest partial.
  Learn               learn_note(): built from the job's own data at its close (what worked, what failed, steps used) and
                      kept on the job; future briefs read the closest ones.

Switch: robots/kino_economy_config.json "exec_lifecycle": "off" | "shadow" | "on" (absent = off), read at call time.
  off     nothing here runs; the desk is byte-for-byte the old one.
  shadow  briefs are made and kept (cheap model), progress verdicts and the context size "on" would send are LOGGED;
          no step, prompt, close or delivery changes.
  on      all of the above acts.
"""
import hashlib, io, json, os, re, time

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "kino_economy_config.json")
LOG = os.path.join(HERE, "kino_lifecycle.log")
MODES = ("off", "shadow", "on")
STALL_STEPS = 3          # this many steps in a row with no new result and nothing done in the world = not moving
MAX_CHANGES = 1          # changes of approach offered before a sitting that still does not move is stopped
EVID_KEEP = 14           # results kept on a job between sittings (for its independent look)
EVID_CHARS = 420
NOTE_SIM = 0.55          # meaning close enough for a past job's lesson to count
BRIEF_MAX_AGE = 7 * 86400


def mode():
    """the switch, read at call time; anything unknown = off"""
    try:
        v = str(json.load(io.open(CONFIG, encoding="utf-8")).get("exec_lifecycle") or "off").strip().lower()
    except Exception:
        return "off"
    return v if v in MODES else "off"


def _log(line):
    try:
        with io.open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S", time.gmtime()), str(line)[:900]))
    except Exception:
        pass


def _s(x, n):
    return " ".join(str(x or "").split())[:n]


def _L(v, n=6, w=200):
    if isinstance(v, str):
        v = [v]
    return [_s(x, w) for x in (v or []) if str(x or "").strip()][:n] if isinstance(v, list) else []


# ------------------------------------------------------------------------------------------------ Understand + Prepare
BRIEF_SYS = """You prepare the working brief for ONE assignment an AI assistant (Kino) carries out for a person - any field,
any language (a website, software, finding a supplier, organising an event, coordinating helpers, a document, a purchase,
a question). Read what was asked, the job's notes and the conversation, and what similar past jobs taught. Write:
objective: the person's real goal behind the words, one sentence;
deliverables: each concrete thing that will be handed over, countable (e.g. "3 supplier quotes with price and contact");
acceptance: 2-5 checks an independent reviewer could SEE in the finished result (observable: a page that opens and shows
  X, a file that contains Y, a reply received from Z) - never intentions, never "I will";
complexity: 0-1 (0 = one obvious step; 1 = unknown road, several parties, costly mistakes);
strategy: the approach chosen for THIS assignment - which means (own tools and the web, research only from sources actually
  read, a helper, a supplier, the person), in which order, and the plan B;
steps: 3-6 short steps;
question: the ONE blocking question only the person can answer - "" when nothing blocks the work;
risks: up to 3, short;
feasibility: when something must be FOUND or collected (a number of companies, people, offers, facts, sources): how many
  plausibly exist that meet the criteria and where they would be visible (which registries, directories, official data,
  publications, languages), and how sure that is - "" when nothing has to be found. A count that may not exist is a
  feasibility question for the person, not a deadline to keep moving.
JSON only: {"objective": "", "deliverables": [], "acceptance": [], "complexity": 0.5, "strategy": "", "steps": [],
"question": "", "risks": [], "feasibility": ""}"""


def brief_key(m):
    """what the brief depends on: the ask, the agreed understanding and the agreed changes (NOT objective / done_when, which
    the brief itself may fill)"""
    u = dict((m or {}).get("understanding") or {})
    u.pop("t", None)
    raw = json.dumps([_s(m.get("what"), 4000), u, [c.get("what") for c in (m.get("changes") or [])]], sort_keys=True,
                     ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def brief_needed(m, now=None):
    b = (m or {}).get("brief") or {}
    now = now or time.time()
    if not b or b.get("key") != brief_key(m) or now - float(b.get("t") or 0) > BRIEF_MAX_AGE:
        return True
    return wrote_since(m, float(b.get("t") or 0)) and now - float(b.get("t") or 0) > BRIEF_FRESH_S


BRIEF_FRESH_S = 600


def wrote_since(m, t):
    """2026-12-16 (owner ONE KINO #4 revalidation; 12-15: a person asked for "just a few ideas" and the job, briefed earlier,
    delivered its full list): the person wrote in the job's chat after the brief was read - the brief is read again, with the
    conversation as it is now, before the next step (at most once per BRIEF_FRESH_S)"""
    try:
        import os as _os
        c = json.load(open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "chats", str(m.get("cid") or "") + ".json"),
                           encoding="utf-8"))
        return any(x.get("role") == "user" and float(x.get("t") or 0) > t for x in c.get("msgs") or [])
    except Exception:
        return False


def data_brief(m):
    """the brief from the job's own data (no model): used when the reading cannot run"""
    u = m.get("understanding") or {}
    c = (m.get("depth") or {}).get("c")
    if c is None:
        c = (m.get("cap") or {}).get("c")
    return {"objective": _s(m.get("objective") or m.get("what"), 300), "deliverables": _L(u.get("deliverables")),
            "acceptance": _L(m.get("done_when"), 5, 160), "complexity": _cl(c, 0.5), "strategy": _s(m.get("road"), 300),
            "steps": _L(m.get("plan"), 6, 90), "question": "", "risks": _L(u.get("risks"), 3, 140), "src": "data"}


def _cl(x, d):
    try:
        return round(max(0.0, min(1.0, float(x))), 2)
    except Exception:
        return d


def learned_notes(m, missions, k=3, sim=None):
    """the lessons of the closest past jobs, by MEANING (kino_recall); no meaning backend = no notes (never words)"""
    C = [x for x in (missions or []) if x.get("id") != (m or {}).get("id") and (x.get("learned") or {}).get("text")]
    if not C:
        return []
    q = _s((m.get("objective") or "") + " " + (m.get("what") or ""), 600)
    try:
        if sim is None:
            import kino_recall as _R
            sim = _R.similar
        sc = sim(q, [_s((x.get("objective") or "") + " " + (x.get("what") or ""), 600) for x in C])
    except Exception:
        sc = None
    if not sc:
        return []
    best = sorted(zip(sc, range(len(C))), reverse=True)[:k]
    return [C[i]["learned"]["text"][:300] for s, i in best if s >= NOTE_SIM]


def job_talk(m, n=12):
    """2026-12-17 (customer test 4): the conversation of the job, as the person and Kino said it. The card text is written
    when the price is shown; what is settled after it (a corrected date, the town) lives only in the talk - a brief without it
    delivered a flyer with no date although she had confirmed it."""
    try:
        with open(os.path.join(HERE, "chats", "%s.json" % m.get("cid")), encoding="utf-8") as f:
            msgs = [x for x in (json.load(f).get("msgs") or []) if x.get("role") in ("user", "ai") and str(x.get("text") or "").strip()]
    except Exception:
        return ""
    msgs = msgs[-n:]
    if not msgs:
        return ""
    try:
        import kino_one as K1
        return K1.transcript(msgs, n=n, lang=m.get("lang") or "fr")[-5000:]
    except Exception:
        return "\n".join("%s: %s" % ("THEM" if x["role"] == "user" else "KINO", str(x["text"])[:600]) for x in msgs)[-5000:]


def build_brief(m, context="", ask_json=None, notes=None):
    """-> a brief dict (not stored). One model reading; when it cannot run, the job's own data."""
    log = (m.get("log") or [])[-6:]
    talk = job_talk(m)
    u = ("WHAT WAS ASKED: %s\nJOB NOW: status %s; objective: %s; done when: %s; plan: %s\nUNDERSTANDING: %s\nLAST NOTES:\n%s\n%s%s%s\nJSON only." % (
        _s(m.get("what"), 2500), m.get("status"), _s(m.get("objective"), 300) or "-", "; ".join(m.get("done_when") or []) or "-",
        "; ".join(m.get("plan") or []) or "-", _s(json.dumps({k: v for k, v in (m.get("understanding") or {}).items() if k != "t"},
                                                            ensure_ascii=False), 1500) or "-",
        "\n".join("- [%s] %s" % (x.get("kind"), _s(x.get("text"), 220)) for x in log) or "- nothing yet",
        ("\nTHE CONVERSATION WITH THEM (latest words win over the short job text above: dates, names, places and changes "
         "agreed here belong in the brief):\n%s\n" % talk) if talk else "",
        ("\nTHE JOB AS THE DESK SEES IT:\n%s\n" % str(context)[:7000]) if context else "",
        ("\nWHAT SIMILAR PAST JOBS TAUGHT:\n" + "\n".join("- " + n for n in notes)) if notes else ""))
    j = None
    try:
        j = ask_json(BRIEF_SYS, u) if ask_json else None
    except Exception:
        j = None
    if not isinstance(j, dict) or not (j.get("objective") or j.get("acceptance")):
        b = data_brief(m)
    else:
        b = {"objective": _s(j.get("objective"), 300), "deliverables": _L(j.get("deliverables")),
             "acceptance": _L(j.get("acceptance"), 5, 160), "complexity": _cl(j.get("complexity"), 0.5),
             "strategy": _s(j.get("strategy"), 400), "steps": _L(j.get("steps"), 6, 90), "question": _s(j.get("question"), 240),
             "risks": _L(j.get("risks"), 3, 140), "feasibility": _s(j.get("feasibility"), 300), "src": "model"}
    b.update(key=brief_key(m), t=time.time(), notes=list(notes or [])[:3])
    return b


def brief_text(m, b):
    """the brief as the desk reads it (compact, stable through the sitting)"""
    if not b:
        return ""
    L = ["- JOB %s BRIEF (made %s): OBJECTIVE: %s" % (m.get("id"), "from its data" if b.get("src") == "data" else "by reading it",
                                                      b.get("objective") or "-")]
    if b.get("deliverables"):
        L.append("  DELIVERABLES (%d): %s" % (len(b["deliverables"]), "; ".join(b["deliverables"])))
    if b.get("acceptance"):
        L.append("  ACCEPTED WHEN (an independent look must SEE each in the result): %s" % "; ".join(b["acceptance"]))
    L.append("  COMPLEXITY %.1f. STRATEGY: %s" % (float(b.get("complexity") or 0), b.get("strategy") or "-"))
    if b.get("steps"):
        L.append("  STEPS: %s" % " -> ".join(b["steps"]))
    if b.get("question"):
        L.append("  ONE BLOCKING QUESTION (ask it in your tell if it is not answered yet; meanwhile do what does not depend on "
                 "it): %s" % b["question"])
    if b.get("risks"):
        L.append("  RISKS: %s" % "; ".join(b["risks"]))
    if b.get("feasibility"):
        L.append("  FEASIBILITY (read when the job was prepared): %s" % b["feasibility"])
    if b.get("notes"):
        L.append("  WHAT SIMILAR PAST JOBS TAUGHT ME: %s" % " | ".join(b["notes"]))
    if b.get("trail"):
        # 2026-12-18 (24 h report, owner yes: 21 sittings ran out of steps; the 5-lead job re-opened the same agency pages in 3
        # sittings and lost a lead it had noted, because a diary note is not on the job): the job's own trail, sitting by sitting
        L.append("  EARLIER SITTINGS ON THIS JOB (pick up from here - what you noted is still true, the pages are already read; "
                 "open one again only for something you did not read there):")
        for tr in b["trail"][-3:]:
            L.append("    %s UTC, %s steps%s. Notes: %s. Pages read: %s" % (
                time.strftime("%d/%m %H:%M", time.gmtime(float(tr.get("t") or 0))), tr.get("n"),
                ", ran out of steps" if tr.get("cap") else "", " | ".join(tr.get("notes") or []) or "-",
                ", ".join(tr.get("pages") or []) or "-"))
    if b.get("stalls"):
        L.append("  ROADS THAT DID NOT MOVE IN EARLIER SITTINGS (do not repeat them as they were): %s" % "; ".join(b["stalls"][-4:]))
    return "\n".join(L)


def state_line(m, due_ids=()):
    """one job, where it stands now (compact)"""
    lg = (m.get("log") or [])[-3:]
    return "- %s: status %s%s%s%s; last: %s" % (
        m.get("id"), m.get("status"), (", stage: " + _s(m.get("stage"), 110)) if m.get("stage") else "",
        (", checklist %s/%s" % (m.get("step") or 0, len(m.get("plan") or []))) if m.get("plan") else "",
        "" if m.get("id") in due_ids else ", NOT due now (its next time is set)",
        " | ".join("[%s] %s" % (x.get("kind"), _s(x.get("text"), 160)) for x in lg) or "nothing yet")


def fingerprint(m, chats_dir=None):
    """what makes the full missions block worth sending again: the job record moved, or its chat did"""
    mt = 0.0
    try:
        mt = os.path.getmtime(os.path.join(chats_dir or os.path.join(HERE, "chats"), str(m.get("cid")) + ".json"))
    except Exception:
        pass
    lg = m.get("log") or []
    return (m.get("status"), len(lg), float(lg[-1].get("t") or 0) if lg else 0.0, m.get("step"), m.get("stage"),
            len(m.get("options") or []), round(mt, 1))


def step_cap(briefs, default):
    """the room a sitting gets, from the jobs' complexity (a quick favour does not get 30 steps)"""
    cs = [float(b.get("complexity") or 0.5) for b in briefs if b]
    if not cs:
        return default
    return int(min(default, max(8, round(8 + 22 * max(cs)))))


# ------------------------------------------------------------------------------------------------ Correct (progress)
def _norm(x, n):
    return " ".join(str(x or "").split())[:n]


class Progress(object):
    """between steps: is the sitting moving? Structural only (identical step + identical result; no new result for several
    steps) - never words. -> "" / "change" (offer one change of approach) / "stop" (keep the work, end the sitting)."""

    def __init__(self, stall=STALL_STEPS, changes=MAX_CHANGES):
        self.stall, self.max_changes = stall, changes
        self.keys, self.results, self.since_new, self.changes, self.tried, self.last = {}, set(), 0, 0, [], ""

    def step(self, action, detail, seen, world=False):
        k = (str(action or "").lower(), _norm(detail, 200))
        h = hashlib.sha1(_norm(seen, 3000).encode("utf-8", "replace")).hexdigest()
        new = h not in self.results
        self.results.add(h)
        repeat = self.keys.get(k, 0) >= 1 and not new
        self.keys[k] = self.keys.get(k, 0) + 1
        lab = "%s %s" % (k[0], k[1][:80])
        if lab not in self.tried:
            self.tried.append(lab)
        self.since_new = 0 if (new or world) else self.since_new + 1
        if not (repeat or self.since_new >= self.stall):
            return ""
        self.last = ("the same step (%s %s) gave the same answer again" % (k[0], k[1][:60])) if repeat else \
            ("%d steps in a row brought nothing new" % self.since_new)
        if self.changes < self.max_changes:
            self.changes += 1
            self.since_new = 0
            self.keys = {}
            return "change"
        return "stop"

    def change_note(self):
        return ("CHANGE OF APPROACH NEEDED - you are not moving forward: %s. Already tried this sitting: %s. Do not repeat these. "
                "Step back to the brief (objective, what it is accepted on): take a DIFFERENT road - another source, another "
                "tool, another means (a helper, a supplier, the person's one blocking question), or a smaller first piece - or, "
                "if no road is left within your means, give the job back honestly with what exists and what is missing. Say in "
                "your thought which road you take now and why." % (self.last, "; ".join(self.tried[-8:])))


# ------------------------------------------------------------------------------------------------ Verify / Learn
def evidence_lines(m):
    """what came back in EARLIER sittings of this job, for its independent look"""
    return ["(earlier sitting %s) %s" % (time.strftime("%d/%m %H:%M", time.gmtime(float(e.get("t") or 0))), _s(e.get("x"), EVID_CHARS + 120))
            for e in (m.get("evidence") or [])[-EVID_KEEP:]]


def learn_note(m, review=None):
    """the short lesson of a closed job, from its own data (no model): what worked, what failed, room used"""
    b = m.get("brief") or {}
    ok = m.get("status") == "done" and (m.get("level") in ("verified", "fulfilled", "delivered") or bool((review or {}).get("ok")))
    failed = ["%s (%s)" % (f.get("road") or "?", f.get("why")) for f in (m.get("failed") or [])[-3:]]
    failed += ["not seen by the second look: " + "; ".join((review or {}).get("missing") or [])] if (review or {}).get("missing") else []
    failed += ["did not move: " + "; ".join(b.get("stalls") or [])[:200]] if b.get("stalls") else []
    worked = (b.get("strategy") or m.get("road") or "") if ok else ""
    steps = (m.get("cap") or {}).get("done_steps")
    text = "%s (%s): %s. Worked: %s. Failed: %s.%s" % (
        "verified job" if ok else ("job closed unverified" if m.get("status") == "done" else "job not finished"),
        _s(b.get("objective") or m.get("objective") or m.get("what"), 120), "verified" if ok else (m.get("level") or "unverified"),
        _s(worked, 200) or "-", _s("; ".join(failed), 300) or "-",
        (" Took about %s steps (complexity %.1f)." % (steps, float(b.get("complexity") or 0))) if steps else "")
    return {"t": time.time(), "ok": ok, "status": m.get("status"), "text": text[:600]}


# ------------------------------------------------------------------------------------------------ invoke-format answers
_INV = re.compile(r"<invoke\s+name=\"([A-Za-z_]+)\"\s*>(.*?)</invoke>", re.S)
_PAR = re.compile(r"<parameter\s+name=\"([A-Za-z_]+)\"\s*>(.*?)</parameter>", re.S)


def parse_invoke(raw):
    """12-09 (log: 23 answers written as a tool call '<invoke name="run">...' instead of the JSON line - the step was read as
    empty, asked again, and the sitting stopped at step 1): the same step read from that FORMAT (format, not meaning)."""
    m = _INV.search(str(raw or ""))
    if not m:
        return None
    a, body = m.group(1), m.group(2)
    P = dict((k, v.strip()) for k, v in _PAR.findall(body))
    if not P:
        try:
            import robot_interview as IV
            P = IV.first_json(body) or {}
        except Exception:
            P = {}
    if not isinstance(P, dict):
        return None
    for k, v in list(P.items()):
        if isinstance(v, str) and v[:1] in "[{":
            try:
                P[k] = json.loads(v)
            except Exception:
                pass
    P["action"] = P.get("action") or a
    return P


# ------------------------------------------------------------------------------------------------ the sitting
class Session(object):
    """one desk sitting under the lifecycle. km = kino_missions (tests give a stand-in with a temp store)."""
    WORLD = ()

    def __init__(self, md, care, W=None, log=None, km=None, sim=None, chats_dir=None):
        self.mode, self.care, self.W, self.logf = md, str(care or "own"), W, log
        self.km, self.sim, self.chats_dir = km, sim, chats_dir
        self.prog = Progress()
        self.ids, self.briefs, self.fp, self.ev = [], {}, {}, {}
        self.pending, self.sysp, self.built, self.n_full, self.n_short, self.verdicts = "", None, 0, 0, 0, []

    def _km(self):
        if self.km is None:
            import kino_missions as KM
            self.km = KM
        return self.km

    def _ask(self, s, u):
        if self.W is None:
            return None
        return self.W.ask_json(s, u, models=("haiku", "sonnet"), timeout=90, log=self.logf, warm=False)

    def prepare(self, task):
        """Understand + Prepare: a brief for each job of this sitting (made once, kept on the job)"""
        if self.care != "missions":
            return
        KM = self._km()
        try:
            self.ids = list(KM.session_ids())
        except Exception:
            self.ids = []
        ctx = str(task or "").split("MISSIONS DUE NOW:")[-1] if "MISSIONS DUE NOW:" in str(task or "") else ""
        try:
            allm = KM._load()["missions"]
        except Exception:
            allm = []
        for mid in self.ids:
            m = KM.get(mid)
            if not m:
                continue
            b = m.get("brief") if not brief_needed(m) else None
            if b is None:
                notes = learned_notes(m, allm, sim=self.sim)
                b = build_brief(m, ctx, self._ask, notes)
                b["stalls"] = list((m.get("brief") or {}).get("stalls") or [])[-6:]
                b["trail"] = list((m.get("brief") or {}).get("trail") or [])[-3:]     # 2026-12-18: a new brief keeps the trail
                b["mode"] = self.mode
                try:
                    KM.lifecycle_set(mid, brief=b, objective_if_missing=b.get("objective") if self.mode == "on" else "",
                                     done_when_if_missing=b.get("acceptance") if self.mode == "on" else None)
                except Exception as e:
                    _log("brief not kept %s: %s" % (mid, e))
                _log("%s BRIEF %s src=%s c=%.2f deliverables=%d acceptance=%d notes=%d question=%s" % (
                    self.mode, mid, b.get("src"), float(b.get("complexity") or 0), len(b.get("deliverables") or []),
                    len(b.get("acceptance") or []), len(b.get("notes") or []), bool(b.get("question"))))
            elif self.mode == "on" and (not m.get("objective") or not m.get("done_when")):
                try:                          # a brief made earlier (in shadow): on gives the job its criteria now
                    KM.lifecycle_set(mid, objective_if_missing=b.get("objective"), done_when_if_missing=b.get("acceptance"))
                except Exception:
                    pass
            self.briefs[mid] = b

    def cap(self, default):
        return step_cap(list(self.briefs.values()), default) if self.mode == "on" else default

    def ctx(self, i, steps, system, task, fx, mind, done_w, hist):
        """-> (system, user) for this step. Built once: the stable frame (system + task + briefs + mind). Each step: only
        the job state (the full missions block when a job changed), the world actions, the steps so far."""
        head = str(task or "")
        if self.care == "missions" and "MISSIONS DUE NOW:" in head:
            head = head.split("MISSIONS DUE NOW:")[0].rstrip()
        if self.sysp is None:
            bt = "\n".join(brief_text(self._km().get(mid) or {"id": mid}, b) for mid, b in self.briefs.items() if b)
            self.sysp = "%s\n\n=== THIS SITTING (the same for every step of it) ===\nWHAT YOU DECIDED TO DO: %s%s\n\n%sWHAT IS ON YOUR MIND:\n%s" % (
                system, head, fx or "", ("THE BRIEF OF EACH JOB (Understand -> Prepare -> Execute -> Verify -> Correct -> "
                                         "Deliver -> Learn; work to the brief, close only on what it is accepted on):\n%s\n\n" % bt) if bt else "",
                mind or "")
            self.built += 1
        parts = []
        if self.pending:
            parts.append(self.pending)
            self.pending = ""
        if self.care == "missions":
            parts.append(self._jobs_now(i))
        if done_w:
            parts.append("ALREADY DONE IN THE WORLD THIS SESSION (do not do these again):\n%s" % "\n".join(done_w[-20:]))
        H = list(hist[-18:])
        old, new = H[:-6], H[-6:]
        sh = "\n".join([h_[:300] + (" [...]" if len(h_) > 300 else "") for h_ in old] + new)[-9000:]
        parts.append("THIS SESSION SO FAR:\n%s" % (sh or "(nothing yet)"))
        parts.append("Step %d of at most %d. JSON only." % (i + 1, steps))
        return self.sysp, "\n\n".join(parts)

    def _jobs_now(self, i):
        KM = self._km()
        try:
            due = set(x["id"] for x in KM.due())
        except Exception:
            due = set()
        M = [m for m in (KM.get(mid) for mid in self.ids) if m]
        fp = dict((m["id"], fingerprint(m, self.chats_dir)) for m in M)
        if i == 0 or fp != self.fp:
            self.fp = fp
            self.n_full += 1
            try:
                blk = KM.block()
            except Exception:
                blk = ""
            return "MISSIONS DUE NOW (full, re-read: %s):\n%s\nWHERE EACH JOB OF THIS SITTING STANDS:\n%s" % (
                "start of the sitting" if i == 0 else "a job changed since your last step",
                blk or "none left - every mission is handled for now", "\n".join(state_line(m, due) for m in M) or "-")
        self.n_short += 1
        return "WHERE EACH JOB OF THIS SITTING STANDS (nothing changed since your last step - the details are in the full " \
               "block you read before and in the briefs):\n%s" % ("\n".join(state_line(m, due) for m in M) or "-")

    def after_step(self, i, j, action, seen, world=False):
        """Correct: -> "" / "change" / "stop" (shadow: always "", the verdict is logged)"""
        detail = j.get("cmd") or j.get("path") or j.get("q") or j.get("url") or j.get("text") or j.get("to") or j.get("what") or ""
        v = self.prog.step(action, detail, seen, world)
        if self.care == "missions":
            mid = str(j.get("for") or j.get("id") or "").strip()
            if not mid and len(self.ids) == 1:
                mid = self.ids[0]
            if mid in self.ids:
                self.ev.setdefault(mid, []).append({"t": time.time(), "x": "%s %s -> %s" % (
                    action, _s(detail, 120), _s(seen, EVID_CHARS))})
        if v:
            self.verdicts.append("%d:%s" % (i, v))
            _log("%s %s at step %d (%s): %s" % (self.mode, v.upper(), i, self.care, self.prog.last))
        if self.mode != "on":
            return ""
        if v == "change":
            self.pending = self.prog.change_note()
        return v

    def end(self, rec=None):
        """after the sitting: what came back is kept on each job (its next independent look reads it); a sitting that had to
        change road keeps the roads that did not move on the job's brief"""
        KM = self._km()
        if self.mode == "on":
            for mid, E in self.ev.items():
                try:
                    KM.lifecycle_set(mid, evidence=E)
                except Exception:
                    pass
        try:                                   # 2026-12-18: the sitting's trail kept on its job (see brief_text "trail")
            st = list((rec or {}).get("steps") or [])
            for mid in self.ids:
                mine = st if len(self.ids) == 1 else [s for s in st if mid in str(s.get("detail") or "") + str(s.get("seen") or "")[:300]]
                notes = [" ".join(str(s.get("detail") or "").split())[:300] for s in mine if str(s.get("action")) == "note"][-4:]
                pages = list(dict.fromkeys(str(s.get("detail") or "").strip()[:120] for s in mine
                                           if str(s.get("action")) in ("fetch", "browse") and str(s.get("detail") or "").strip()))[-12:]
                if notes or pages:
                    KM.lifecycle_set(mid, trail={"t": time.time(), "n": len(st), "notes": notes, "pages": pages,
                                                 "cap": not str((rec or {}).get("summary") or "").strip()})   # end() runs before "stopped after" is written
        except Exception:
            pass
        if self.verdicts and self.prog.tried:
            for mid in self.ids:
                try:
                    KM.lifecycle_set(mid, stall="%s (%s)" % (self.prog.last, "; ".join(self.prog.tried[-3:]))[:220])
                except Exception:
                    pass
        _log("%s END %s steps=%s briefs=%d frames=%d full=%d short=%d verdicts=%s" % (
            self.mode, self.care, len((rec or {}).get("steps") or []), len(self.briefs), self.built, self.n_full, self.n_short,
            ",".join(self.verdicts) or "-"))
