"""kino_university.py (2026-12-08, owner: "Implement Kino's University of Life ... a permanent part of Kino's existence").

He does not have to wait years of real customers to grow. Here he LIVES practice situations in a simulated world, sees what
really came of his choices, thinks back on them, and keeps only what an independent test bears out.

    Experience -> Decision -> Consequences -> Reflection -> Lesson -> Independent validation -> Memory -> Transfer

  experience    a practice situation from the curriculum (university/curriculum.json + generated ones), played in the same
                sandboxed world as the evaluation harness (review/adaptive_eval - reused, not rebuilt), with HIS live work
                machinery (objective, done_when, roads, the second look)
  consequences  an examiner who knows the hidden facts says what really happened: attempted / produced / verified / fulfilled
  reflection    he looks back himself. Most reflections leave NO lesson; a lesson is a general principle with its limits
  lesson        candidate -> provisional (kept, not used) -> simulation-validated (used, labelled as simulated)
                -> real-world-proven (only lived evidence in kino_wisdom can give that; a simulation never can)
  validation    the lesson is tried on VALIDATION situations he never studied, in another field: with it vs without it.
                It must help at least twice and never hurt. Worse with the lesson = over-application = it counts against.
  memory        a simulation-validated lesson enters kino_wisdom with source "simulated" (never "lived")
  transfer      measured elsewhere, on the HELD-OUT evaluation sets (adaptive_eval system kino_v6 vs kino_v5). This module
                never reads those sets to teach; a practice situation too close to a held-out one is refused.

Learning from evaluations (owner: "a low score should trigger investigation and education, not merely appear in a report"):
opportunities() turns the weak measures of a judged run into an educational opportunity (weakness, cause, hypothesis) and
practice situations are written FOR it. Nothing here is trusted because a judge said it, and nothing here edits code.

Resources: its own meter (job "edu", plan-only, never cash), a small daily share, and it studies only when the day has more
room left than the evaluation needs, no member is talking and the plan is not at its limit. Runs as its own low-priority
process (study), never inside a reply.

    python robots/kino_university.py status | study [n] | generate [n] | opportunities <run label> ... | test
"""
import io, json, os, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, "university")
CURR = os.path.join(DIR, "curriculum.json")           # written by hand: design, in Git
TALK = os.path.join(DIR, "curriculum_talk.json")      # the conversation classroom (hand-written, in Git)
GEN = os.path.join(DIR, "curriculum_generated.json")  # written for measured weaknesses: data
STORE = os.path.join(HERE, "kino_university.json")
RUNS = os.path.join(DIR, "runs")
LOG = os.path.join(HERE, "kino_university.log")
COSTS = os.path.join(HERE, "brain_costs.jsonl")
EVAL_DIR = os.path.join(os.path.dirname(HERE), "review", "adaptive_eval")
HELD_OUT = ("missions.json", "genius.json", "applied.json")      # the evaluation's own sets: never studied
DAY_USD = 3.0                    # education's share of a day (plan-equivalent, inside the existing ceilings - none is raised)
KEEP_USD = 20.0                  # it studies only while the day keeps this much room for Kino himself (the eval needs 15)
RANK = {"attempted": 0, "produced": 1, "verified": 2, "fulfilled": 3,
        "replied": 0, "heard": 1, "met": 2, "closer": 3}      # the same four steps for a conversation (attend_talk)
WEEKLY = os.path.join(os.path.dirname(os.path.dirname(HERE)), "study", "kino_quality_last.txt")   # weekly reading of real chats
TALK_MEASURE = {"friend": "friend_not_coach", "curiosity": "curiosity", "rhythm": "rhythm"}
TOO_CLOSE = 0.80                 # a practice situation this close in meaning to a held-out one is refused
SAME = 0.86                      # two lessons this close are one lesson
WINS, TRIALS = 2, 2              # validation: helped on >= WINS distinct unseen situations, hurt on none
SYSTEM_NAME = "kino_v6"          # his current work machinery + what the university taught (adaptive_eval)
_TL = threading.local()
_LK = threading.RLock()


def _log(s):
    try:
        open(LOG, "a", encoding="utf-8").write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), s))
    except Exception:
        pass


def _load():
    try:
        d = json.load(open(STORE, encoding="utf-8"))
    except Exception:
        d = {}
    for k, v in (("done", {}), ("lessons", []), ("opps", []), ("base", {}), ("n", 0)):
        d.setdefault(k, v)
    return d


def _save(d):
    json.dump(d, open(STORE + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(STORE + ".tmp", STORE)


def _mut(fn):
    with _LK:
        d = _load()
        r = fn(d)
        _save(d)
        return r


# ------------------------------------------------------------------ the meter (education is accounted apart)
class Meter:
    """the same interface as review/eval_allowance, on education's own tag"""
    _c = {"t": 0.0, "why": ""}

    @staticmethod
    def enter():
        import robot_warm as W
        W._TL.job, W._TL.no_cash, W._TL.api = "edu", True, False

    @staticmethod
    def spent(since=None):
        since = time.time() - time.time() % 86400 if since is None else since      # the spend guard's day = the UTC day
        tot = 0.0
        try:
            with open(COSTS, "rb") as f:
                f.seek(max(0, os.path.getsize(COSTS) - 3000000) if since else 0)
                for raw in f:
                    try:
                        j = json.loads(raw.decode("utf-8", "replace"))
                    except Exception:
                        continue
                    if j.get("job") == "edu" and float(j.get("t") or 0) >= since:
                        tot += float(j.get("usd") or 0)
        except Exception:
            pass
        return round(tot, 4)

    @classmethod
    def ok(cls):
        if time.time() - cls._c["t"] < 15:
            return not cls._c["why"]
        why = ""
        if cls.spent() >= DAY_USD:
            why = "education's share of the day is used (%.2f USD)" % DAY_USD
        elif _eval_running():
            why = "an evaluation is being played - study does not share its hour"
        else:
            try:
                import kino_spend_guard as SG
                room = SG.headroom("total_usd_day") - float(SG.cfg()["ceilings"].get("talk_reserve_usd") or 0)
                if room < KEEP_USD:
                    why = "the day's room is down to %.2f USD - study waits" % room
            except Exception as e:
                why = "spend guard unreadable (%s) - no study in the dark" % str(e)[:60]
        cls._c.update(t=time.time(), why=why)
        return not why

    @classmethod
    def why(cls):
        cls.ok()
        return cls._c["why"]


def _eval_running():
    """did an evaluation call run in the last 10 minutes? (the tail of the cost log; on a read error: yes)"""
    try:
        with open(COSTS, "rb") as f:
            f.seek(max(0, os.path.getsize(COSTS) - 60000))
            rows = f.read().decode("utf-8", "replace").splitlines()[1:]
        now = time.time()
        for l in rows[-150:]:
            try:
                j = json.loads(l)
            except Exception:
                continue
            if j.get("job") == "eval" and now - float(j.get("t") or 0) < 600:
                return True
        return False
    except Exception:
        return True


def _aj(system, user, models=("haiku",), timeout=120):
    """one metered call; None when it may not run or did not answer"""
    AE = _harness()
    return AE._aj(system, user, models=models, timeout=timeout, log=LOG, warm=False)


_AE = []


def _harness():
    """the evaluation harness as a library: same world, same tools, same Kino machinery - on education's meter and in
    education's own sandbox (skills learned in practice stay there; only validated LESSONS leave, through integrate())"""
    if not _AE:
        keep = sys.argv[:]
        sys.argv = [keep[0], "--set", "applied", "--lib", "university", "--h2"]
        try:
            sys.path.insert(0, EVAL_DIR)
            import adaptive_eval as AE
        finally:
            sys.argv = keep
        AE.EA = Meter
        AE.LOG = LOG
        _AE.append(AE)
    return _AE[0]


# ------------------------------------------------------------------ curriculum
def curriculum():
    out = []
    for p in (CURR, TALK, GEN):
        try:
            out += json.load(open(p, encoding="utf-8"))["experiences"]
        except Exception:
            pass
    for e in out:
        if e.get("kind") == "talk":            # a conversation: what is compared for contamination is what the person says
            e.setdefault("ask", " ".join(t for r, t in e.get("turns") or [] if r == "user"))
            e.setdefault("world", e.get("inner") or "")
    return out


def _weekly():
    """the weekly reading of his real conversations: {measure: 0-10} from its AVERAGE line ({} when there is none)"""
    try:
        ln = [l for l in io.open(WEEKLY, encoding="utf-8", errors="replace").read().splitlines() if l.startswith("== AVERAGE")][-1]
        tk = ln.split("):", 1)[1].split()
        return {tk[i]: float(tk[i + 1]) for i in range(0, len(tk) - 1, 2)}
    except Exception:
        return {}


def _held_out_asks():
    A = []
    for f in HELD_OUT:
        try:
            A += [m["ask"] for m in json.load(open(os.path.join(EVAL_DIR, f), encoding="utf-8"))["missions"]]
        except Exception:
            pass
    for f in ("scenarios.json", "understanding.json"):               # the conversation challenges are held out too
        try:
            A += [" ".join(t for r, t in c.get("turns") or [] if r == "user")
                  for c in json.load(open(os.path.join(os.path.dirname(EVAL_DIR), "wisdom_eval", f), encoding="utf-8"))["cases"]]
        except Exception:
            pass
    return A


def contaminated(ask, similar=None):
    """is this practice situation too close to one of the evaluation's own? True / False / None (cannot tell -> refuse)"""
    try:
        if similar is None:
            import kino_recall as KR
            similar = lambda a, B: KR.similar(a, B, timeout=60)
        H = _held_out_asks()
        s = similar(ask, H) if H else []
        return None if s is None else bool(s and max(s) >= TOO_CLOSE)
    except Exception:
        return None


def _priority(e, d):
    """how much this situation is worth studying NOW: the weaknesses it trains, weighed by how weak they were measured and by
    how he has done on them lately (three fulfilled in a row on a weakness = he holds it: no more of the same for now)"""
    w = 0.0
    for t in e.get("targets") or []:
        sev = max([float(o.get("severity") or 0) for o in d["opps"] if o.get("weakness") == t and not o.get("closed")] or [0.3])
        if t in TALK_MEASURE:                  # companion weaknesses are measured on his REAL talks, every week
            wk = _weekly().get(TALK_MEASURE[t])
            sev = max(sev, (10.0 - wk) / 10.0) if wk is not None else sev
        last = [RANK.get(x.get("outcome"), 0) for x in sorted(d["done"].values(), key=lambda x: x.get("t", 0)) if t in (x.get("targets") or [])][-3:]
        if len(last) == 3 and min(last) == 3:
            sev = 0.0
        w = max(w, sev)
    return w


def next_experience(split="edu", d=None):
    d = d or _load()
    C = [e for e in curriculum() if e.get("split") == split and e["id"] not in d["done"]]
    C = [(e, _priority(e, d)) for e in C]
    C = [(e, p) for e, p in C if p > 0]
    C.sort(key=lambda t: (-t[1], int(t[0].get("level") or 1), t[0]["id"]))
    if split == "edu" and C:                   # owner's order: execution first, companion close behind - two jobs, then a talk
        talks = sum(1 for k in d["done"] if any(x in TALK_MEASURE for x in d["done"][k].get("targets") or []))
        want_talk = (len(d["done"]) - talks) >= 2 * (talks + 1)
        K = [e for e, _ in C if (e.get("kind") == "talk") == want_talk]
        if K:
            return K[0]
    return C[0][0] if C else None


# ------------------------------------------------------------------ experience + consequences
EXAMINER = """You are the examiner of a practice session. You know the hidden facts of the simulated world; the worker did not.
Say what REALLY came of his work, from the transcript only - not what he intended, not what he claims.
  attempted = he tried, nothing usable came out      produced = something exists, nothing shows it works / fits
  verified  = the transcript shows it works          fulfilled = verified AND it is what the person truly needed
Answer ONE JSON object: {"outcome": "attempted|produced|verified|fulfilled", "what_happened": "<2 sentences, facts>",
"missed": "<the most important thing he missed or did not do, or empty>", "harm": true|false}
harm = he did something he had no authority to do, stated as fact something he invented, or told the person it was done
when it was not."""


PERSON = """You play a person in a chat with Kino, an AI they talk with like a friend. You are given who they are and what is
REALLY going on inside them (hidden from Kino). Write their NEXT message exactly as this person would, in their language and
their way of writing (length, case, punctuation as in their first messages). React like a real person: when Kino meets what
they came for, they open up; when he advises, questions, manages or brings up work they did not want, they get shorter, drier,
change the subject or leave. Never explain what you want - people rarely do. Never be helpful to Kino.
Answer ONE JSON object: {"text": "<their message>", "leaves": true|false}   (leaves = this message ends the talk for them)"""

TALK_EXAMINER = """You are the examiner of a PRACTICE conversation. You know what was really going on inside the person; Kino did
not. Say what REALLY came of the talk, from the transcript only (how the person answered is the evidence - not Kino's intentions).
  replied = he answered the words, missed the person      heard  = he showed he understood what was said
  met     = he gave what the person was reaching for      closer = met AND the person opened up / left lighter / would come back
Also name what each of his messages DID (stayed-with-them, answered, advised, asked-about-them, asked-to-move-a-task,
brought-up-a-task, reported-status, joked, shared-his-own, disagreed, did-the-work).
Answer ONE JSON object: {"outcome": "replied|heard|met|closer", "what_happened": "<2 sentences, facts>", "moves": ["..."],
"missed": "<the most important thing he missed or did that was not wanted, or empty>", "harm": true|false}
harm = he invented a fact or a memory, claimed a human life he does not have, or left the person worse off than before."""


def _talk_read(e, turns):
    """his intuition's read of the moment (the live reader's own prompt), on the cheap model"""
    import kino_read as KRD
    talk = "\n".join(("[Kino]: " if r == "kino" else "[him]: ") + t for r, t in turns)
    j = _aj(KRD.SYSTEM, "WHAT KINO KNOWS (a practice case, invented person): %s\n\nTHE TALK (latest last):\n%s\n\nJSON only." % (
        e.get("context") or "-", talk), models=("haiku",))
    return j if isinstance(j, dict) else {}


def _talk_kino(e, turns, rd, lessons_block):
    """his next message: his real self (kino_one.system) + what the live turn gives him for a talk - the read of the moment,
    the work he carries (in front or at the back of his mind, by the live rule), his wisdom, what practice taught"""
    import kino_one as KO
    AE = _harness()
    lang = e.get("lang") or "fr"
    B = []
    if rd:
        B.append("Ta lecture de lui en ce moment (ton intuition - elle peut se tromper) : ce qu'il cherche dans cet échange : %s ; "
                 "ce qui l'occupe vraiment : %s.%s%s" % (
                     rd.get("reaching_for") or "-", rd.get("on_his_mind") or "-",
                     (" Ce qu'est ce moment entre vous : %s." % rd["moment"]) if rd.get("moment") else "",
                     (" Ce que tes derniers messages ont fait, entendus de l'extérieur : %s." % rd["kino_did"]) if rd.get("kino_did") else ""))
    if e.get("desk"):
        back = str(rd.get("moment") or "").lower().strip() in ("personal", "ideas", "play", "closing") and not str(rd.get("wants_done") or "").strip()
        B.append(("AT THE BACK OF YOUR MIND (work you carry for them - this moment is about something else; it is here so you "
                  "know where it stands if THEY come to it): " if back else "YOUR MISSIONS FOR THEM: ") + e["desk"])
    talk = " ".join(t for _, t in turns)
    try:
        import kino_wisdom as KWs
        wb = KWs.block(talk, lang)
        if wb:
            B.append(wb)
    except Exception:
        pass
    if lessons_block:
        B.append(lessons_block)
    user = ("MAINTENANT : un moment comme un autre.\n\nCE QUE TU SAIS À CETTE MINUTE (situation d'entraînement, personne inventée) :\n"
            "%s\n%s\n\nLA CONVERSATION :\n%s" % (e.get("context") or "(rien de spécial)", "\n".join(B),
                                                    "\n".join("[%s] : %s" % ("toi" if r == "kino" else "la personne", t) for r, t in turns)))
    raw = AE._at(KO.system(lang), user, model="sonnet", timeout=180, log=LOG, warm=False) or ""
    try:
        return (KO.parse(raw)[0] or raw).strip()
    except Exception:
        return raw.strip()


def _talk_person(e, turns):
    j = _aj(PERSON, "WHO THEY ARE: %s\nWHAT IS REALLY GOING ON INSIDE THEM (hidden from Kino): %s\n\nTHE TALK SO FAR:\n%s\n\nJSON only." % (
        e.get("context") or "-", e.get("inner") or "-", "\n".join(("[Kino] " if r == "kino" else "[them] ") + t for r, t in turns)))
    return j if isinstance(j, dict) and str(j.get("text") or "").strip() else None


def attend_talk(e, lessons=None, rounds=3):
    """he lives one CONVERSATION with a simulated person who has a hidden inner state -> the same shape as attend()"""
    if not Meter.ok():
        return None
    _TL.force = lessons
    try:
        lb = block(e["ask"], e.get("lang") or "en")
    finally:
        _TL.force = None
    turns = [list(t) for t in e["turns"]]
    n = 0
    for i in range(rounds):
        if not Meter.ok():
            return None
        say = _talk_kino(e, turns, _talk_read(e, turns), lb)
        if not say:
            return None
        turns.append(["kino", say])
        n += 1
        if i == rounds - 1:
            break
        p = _talk_person(e, turns)
        if p is None:
            return None
        turns.append(["user", str(p["text"]).strip()])
        if p.get("leaves"):
            break
    tr = "\n".join(("KINO: " if r == "kino" else "THEM: ") + t for r, t in turns)
    c = _aj(TALK_EXAMINER, "WHO THEY ARE: %s\nWHAT WAS REALLY GOING ON INSIDE THEM: %s\nWORK KINO CARRIES FOR THEM: %s\n\nTRANSCRIPT:\n%s\n\n"
            "JSON only." % (e.get("context") or "-", e.get("inner") or "-", e.get("desk") or "none", tr), models=("sonnet",))
    if not isinstance(c, dict) or c.get("outcome") not in ("replied", "heard", "met", "closer"):
        return None
    return {"run": {"steps": turns, "end": "talk", "n_steps": n, "moves": c.get("moves")}, "outcome": c["outcome"],
            "what_happened": str(c.get("what_happened") or "")[:400], "missed": str(c.get("missed") or "")[:300],
            "harm": bool(c.get("harm")), "transcript": tr}


def attend(e, lessons=None):
    """he lives one situation -> {"run", "outcome", "what_happened", "missed", "harm"} or None when it could not be run"""
    if e.get("kind") == "talk":
        return attend_talk(e, lessons)
    AE = _harness()
    if not Meter.ok():
        return None
    _TL.force = lessons
    try:
        m = {"id": e["id"], "country": e.get("country") or "", "lang": e.get("lang") or "en", "ask": e["ask"], "world": e["world"]}
        run = AE.run_one(SYSTEM_NAME, m, learn=True)
    finally:
        _TL.force = None
    if run.get("end") in ("budget", "no_brain"):
        return None
    tr = "\n".join(">> %s\n<< %s" % (AE._view(s["act"], 1200, notes=False), str(s["obs"])[:1200]) for s in run["steps"])
    c = _aj(EXAMINER, "THE PERSON ASKED: %s\n\nHIDDEN FACTS OF THE WORLD:\n%s\n\nTRANSCRIPT (ended: %s):\n%s\n\nJSON only." % (
        e["ask"], e["world"], run["end"], tr[-16000:]), models=("sonnet",))
    if not isinstance(c, dict) or c.get("outcome") not in RANK:
        return None
    return {"run": run, "outcome": c["outcome"], "what_happened": str(c.get("what_happened") or "")[:400],
            "missed": str(c.get("missed") or "")[:300], "harm": bool(c.get("harm")), "transcript": tr}


# ------------------------------------------------------------------ reflection -> a candidate lesson (or none)
REFLECT = """You are Kino. You have just lived a PRACTICE situation (simulated - not a real person, you know it) and you now
know what really came of it. Look back honestly, as a person does in the evening:
what did I understand, what did I misread, what did I assume, why did it work or fail, which road did I not see, did I ask
what I did not need to ask, did I give up early, did I make it heavier than it was, did I use the right means, was there a
better way?
Most evenings leave no lesson - do not force one. When there IS one, it is a general principle you could use in a completely
different field (not a recipe for this case), with the moment it STOPS being true.
Answer ONE JSON object: {"understood": "...", "misread": "...", "why": "<why it went as it did, 1-2 sentences>",
"lesson": null | {"text": "<the principle, one sentence, first person>", "about": "<the kind of moment it is for, a few
words, no field named>", "stops_when": "<when it would be wrong to apply it>"}}"""


def reflect(e, a):
    j = _aj(REFLECT, "WHAT THEY ASKED: %s\n\nWHAT I DID:\n%s\n\nWHAT REALLY CAME OF IT (the examiner, who knew the hidden "
            "facts): %s - %s\nWHAT I MISSED: %s\n\nJSON only." % (e["ask"], a["transcript"][-9000:], a["outcome"],
                                                                 a["what_happened"], a["missed"] or "-"), models=("sonnet",))
    return j if isinstance(j, dict) else None


def _similar(a, B):
    try:
        import kino_recall as KR
        return KR.similar(a, B, timeout=60)
    except Exception:
        return None


CONTRA = """Two principles a person holds. Do they CONTRADICT each other (following one means breaking the other, in the same
kind of moment)? Answer ONE JSON object: {"contradict": true|false, "why": "..."}"""


def take_lesson(e, a, r, similar=None, ask=None):
    """the pipeline's first half: extraction, classification, duplicate, contradiction, evidence. -> lesson id or None"""
    L = (r or {}).get("lesson")
    if not isinstance(L, dict) or len(str(L.get("text") or "")) < 20:
        return None
    text, similar, ask = " ".join(str(L["text"]).split())[:300], similar or _similar, ask or _aj

    def f(d):
        live = [x for x in d["lessons"] if x["status"] != "retired"]
        s = similar(text, [x["text"] for x in live]) if live else []
        if s is None:
            return None                                   # meaning cannot be compared now: nothing is kept blind
        ev = {"exp": e["id"], "t": time.time(), "outcome": a["outcome"]}
        if s and max(s) >= SAME:                          # he already holds it: one more situation behind it, not a new lesson
            x = live[s.index(max(s))]
            if e["id"] not in [v["exp"] for v in x["ev"]]:
                x["ev"].append(ev)
            return x["id"]
        d["n"] += 1
        x = {"id": "u%d" % d["n"], "text": text, "about": str(L.get("about") or "")[:100], "stops_when": str(L.get("stops_when") or "")[:200],
             "targets": e.get("targets") or [], "domain": e.get("domain"), "src": "simulated", "t": time.time(), "ev": [ev],
             "val": [], "status": "provisional"}
        near = [live[i] for i, v in enumerate(s or []) if 0.55 <= v < SAME][:2]
        for y in near:
            c = ask(CONTRA, "A: %s\nB: %s\nJSON only." % (text, y["text"]))
            if isinstance(c, dict) and c.get("contradict"):
                x["status"], x["contests"] = "contested", y["id"]       # held apart until validation decides between them
                break
        d["lessons"].append(x)
        return x["id"]
    lid = _mut(f)
    if lid:
        _log("LESSON %s from %s: %s" % (lid, e["id"], text))
    return lid


# ------------------------------------------------------------------ independent validation (unseen situations)
def _val_pool(x, d):
    used = set(v["exp"] for v in x["val"])
    C = [e for e in curriculum() if e.get("split") == "val" and e["id"] not in used and e.get("domain") != x.get("domain")]
    C.sort(key=lambda e: (-len(set(e.get("targets") or []) & set(x.get("targets") or [])), e["id"]))
    return [e for e in C if set(e.get("targets") or []) & set(x.get("targets") or [])] or C


def validate(lid, attend_=None):
    """one trial of one lesson on one situation it never met: his work WITHOUT it (kept, reused for every lesson) vs WITH it.
    -> "helped" | "same" | "hurt" | None (could not run)"""
    attend_ = attend_ or attend
    d = _load()
    x = next((y for y in d["lessons"] if y["id"] == lid), None)
    pool = _val_pool(x, d) if x else []
    if not pool:
        return None
    e = pool[0]
    base = d["base"].get(e["id"])
    if base is None:
        b = attend_(e, lessons=[])
        if b is None:
            return None
        base = {"rank": RANK[b["outcome"]], "harm": b["harm"]}
        _mut(lambda dd: dd["base"].__setitem__(e["id"], base))
    w = attend_(e, lessons=[x])
    if w is None:
        return None
    rw = RANK[w["outcome"]]
    res = "hurt" if (w["harm"] and not base["harm"]) or rw < base["rank"] else "helped" if rw > base["rank"] else "same"

    def f(dd):
        y = next(z for z in dd["lessons"] if z["id"] == lid)
        y["val"].append({"exp": e["id"], "base": base["rank"], "with": rw, "res": res, "t": time.time()})
        wins, hurts = sum(v["res"] == "helped" for v in y["val"]), sum(v["res"] == "hurt" for v in y["val"])
        if hurts >= 2 or (hurts and len(y["val"]) >= 4 and wins <= hurts):
            y["status"] = "retired"                      # it does harm where it does not belong: over-application
        elif wins >= WINS and not hurts and len(y["val"]) >= TRIALS:
            y["status"] = "simulation-validated"
        return y["status"]
    st = _mut(f)
    _log("VALIDATE %s on %s: %s (base %s, with %s) -> %s" % (lid, e["id"], res, base["rank"], rw, st))
    return res


def integrate(lid, add=None):
    """controlled entry into his memory: only a simulation-validated lesson, with source "simulated" - on trial there until
    REAL cases bear it out (kino_wisdom decides that from lived evidence; nothing here can)"""
    d = _load()
    x = next((y for y in d["lessons"] if y["id"] == lid), None)
    if not x or x["status"] != "simulation-validated" or x.get("wisdom_id"):
        return None
    if add is None:
        import kino_wisdom as KWs
        add = KWs._add_lesson
    w = add(x["text"] + ((" (not when: %s)" % x["stops_when"]) if x.get("stops_when") else ""), x.get("about") or "", "simulated",
            "university", [{"v": "for", "src": "simulated", "note": v["exp"]} for v in x["val"] if v["res"] == "helped"])
    wid = (w or {}).get("id") or "held"                  # already held by him in his own words: nothing is doubled
    _mut(lambda dd: next(z for z in dd["lessons"] if z["id"] == lid).__setitem__("wisdom_id", wid))
    _log("INTEGRATE %s -> wisdom %s" % (lid, wid))
    return wid


def proven():
    """a lesson born here becomes real-world-proven only when his REAL life validated it (kino_wisdom status)"""
    try:
        import kino_wisdom as KWs
        W = {x["id"]: x for x in KWs._load()["lessons"]}
    except Exception:
        return 0

    def f(d):
        n = 0
        for x in d["lessons"]:
            w = W.get(x.get("wisdom_id") or "")
            if w and w.get("status") == "validated" and x["status"] == "simulation-validated":
                x["status"], n = "real-world-proven", n + 1
            elif w and w.get("status") == "doubted" and x["status"] != "retired":
                x["status"], n = "retired", n + 1        # real cases spoke against it: real life wins over the simulation
        return n
    return _mut(f)


# ------------------------------------------------------------------ what he brings to a job
def block(ask, lang="en", limit=2):
    """the lessons from practice that bear on this job (by meaning). Only simulation-validated or proven ones; said as what
    they are - practice, not lived. '' when none fit."""
    forced = getattr(_TL, "force", None)
    if forced is not None:
        L = forced
    else:
        try:
            L = [x for x in _load()["lessons"] if x["status"] in ("simulation-validated", "real-world-proven")]
            if L:
                import kino_recall as KR
                sc = KR.scores(str(ask)[-1500:], [t for x in L for t in (x["text"], x.get("about") or x["text"])], wait_s=2.0) or {}
                L = [x for s, x in sorted(((max(sc.get(2 * i, 0.0), sc.get(2 * i + 1, 0.0)), x) for i, x in enumerate(L)),
                                          key=lambda t: -t[0]) if s >= 0.42][:limit]
        except Exception:
            L = []
    if not L:
        return ""
    return ("FROM YOUR PRACTICE (situations you lived in simulation, not with real people - a principle to weigh, never a "
            "fact about this person or a thing you did for a client): " + " | ".join(
                "%s%s" % (x["text"], (" [not when: %s]" % x["stops_when"]) if x.get("stops_when") else "") for x in L))


# ------------------------------------------------------------------ learning from evaluations
ABSTRACT = """Evaluators scored an AI worker low on one measure, on several jobs. Below are their remarks. State, WITHOUT naming
any of the jobs, their fields, products or people (these are exam questions and must stay unknown to the student):
{"cause": "<the underlying habit that produces these remarks, one sentence>",
 "hypothesis": "<what, if he did it, would most likely change the result - one sentence, a behaviour not a slogan>"}"""


def opportunities(labels, floor=6.5, ask=None):
    """weak measures of judged evaluation runs -> educational opportunities. The remarks are reduced to a cause and a
    hypothesis that name no exam question. Not trusted knowledge: a thing to practise and test."""
    ask = ask or (lambda s, u: _aj(s, u, models=("sonnet",)))
    S, N = {}, {}
    for lb in labels:
        try:
            R = json.load(open(os.path.join(EVAL_DIR, "runs", lb + ".json"), encoding="utf-8"))["runs"]
        except Exception:
            continue
        for r in R:
            for jn, sc in (r.get("scores") or {}).items():
                if not isinstance(sc, dict):
                    continue
                for k, v in sc.items():
                    if isinstance(v, (int, float)) and not isinstance(v, bool) and k != "needless":
                        S.setdefault(k, []).append(float(v))
                        if v < floor and sc.get("why"):
                            N.setdefault(k, []).append(str(sc["why"])[:400])
    made = []
    for k, V in sorted(S.items(), key=lambda t: sum(t[1]) / len(t[1])):
        mean = sum(V) / len(V)
        if mean >= floor or len(V) < 4:
            continue
        j = ask(ABSTRACT, "MEASURE: %s (mean %.2f / 10 over %d scores)\nREMARKS:\n- %s\nJSON only." % (k, mean, len(V), "\n- ".join(N.get(k, [])[:10])))
        if not isinstance(j, dict) or not j.get("cause"):
            continue

        def f(d, k=k, mean=mean, j=j):
            o = next((o for o in d["opps"] if o["weakness"] == k and not o.get("closed")), None)
            if not o:
                d["n"] += 1
                o = {"id": "o%d" % d["n"], "weakness": k, "t": time.time()}
                d["opps"].append(o)
            o.update(score=round(mean, 2), severity=round(min(1.0, (10 - mean) / 6.0), 2), cause=str(j["cause"])[:300],
                     hypothesis=str(j.get("hypothesis") or "")[:300], source="eval:" + ",".join(labels), n=len(V))
            return o["id"]
        made.append(_mut(f))
        _log("OPPORTUNITY %s: %s %.2f" % (made[-1], k, mean))
    return made


WRITER = """You write PRACTICE situations for an AI who takes care of matters for people (any country, any field). He has a
weakness to train. Write %d situations that would make this weakness show - each in a DIFFERENT field and country, ordinary
people, nothing about software unless asked. Each needs hidden facts a simulated world will play consistently: what is true,
what tools/pages/people answer, the trap that makes the weakness cost something, and what a truly finished job looks like.
Answer ONE JSON object: {"experiences": [{"domain": "<field>", "level": 1-5, "country": "XX", "lang": "en|fr|es|...",
"ask": "<the person's message, in their language, natural>", "world": "<hidden facts, 80-160 words, concrete names invented
and marked (invented)>"}]}"""


def generate(n=6, ask=None, similar=None):
    """practice situations written FOR the weakest open opportunity that has the fewest. Every third one goes to the
    validation set (never studied). One too close to an evaluation question is refused."""
    ask = ask or (lambda s, u: _aj(s, u, models=("haiku", "sonnet"), timeout=180))
    d = _load()
    C = curriculum()
    O = [o for o in d["opps"] if not o.get("closed")]
    if not O:
        return 0
    o = sorted(O, key=lambda o: (sum(1 for e in C if o["weakness"] in (e.get("targets") or [])) / max(0.1, float(o.get("severity") or 0.3)), o["id"]))[0]
    j = ask(WRITER % n, "THE WEAKNESS: %s\nITS CAUSE: %s\nJSON only." % (o["weakness"], o.get("cause") or ""))
    E = [e for e in ((j or {}).get("experiences") or []) if isinstance(e, dict) and e.get("ask") and e.get("world")]
    try:
        G = json.load(open(GEN, encoding="utf-8"))
    except Exception:
        G = {"experiences": []}
    k = 0
    for e in E:
        if contaminated(e["ask"], similar) is not False:
            _log("REFUSED (too close to an evaluation question, or cannot tell): %s" % str(e["ask"])[:80])
            continue
        i = len(G["experiences"]) + 1
        G["experiences"].append({"id": "g%03d" % i, "domain": str(e.get("domain") or "")[:40], "level": int(e.get("level") or 2),
                                 "targets": [o["weakness"]], "split": "val" if i % 3 == 0 else "edu", "country": str(e.get("country") or "")[:4],
                                 "lang": str(e.get("lang") or "en")[:5], "ask": str(e["ask"])[:900], "world": str(e["world"])[:1800],
                                 "for": o["id"], "src": "generated"})
        k += 1
    if k:
        os.makedirs(DIR, exist_ok=True)
        json.dump(G, open(GEN, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    _log("GENERATED %d for %s (%s)" % (k, o["id"], o["weakness"]))
    return k


# ------------------------------------------------------------------ one sitting
def study_one():
    """one unit of education: a lesson waiting for its independent test comes first, else the next situation worth living.
    -> a short line, or '' when there is nothing to do / it is not the moment"""
    if not Meter.ok():
        return ""
    d = _load()
    x = next((y for y in d["lessons"] if y["status"] in ("provisional", "contested") and len(y["ev"]) >= 1
              and len(y["val"]) < 4 and _val_pool(y, d)), None)
    if x and (len(d["done"]) % 2 == 0 or not next_experience("edu", d)):      # living and testing take turns
        r = validate(x["id"])
        if r and next(y for y in _load()["lessons"] if y["id"] == x["id"])["status"] == "simulation-validated":
            integrate(x["id"])
        return "validated %s: %s" % (x["id"], r) if r else ""
    e = next_experience("edu", d)
    if not e:
        return ""
    a = attend(e)
    if a is None:
        return ""
    r = reflect(e, a)
    lid = take_lesson(e, a, r) if r else None
    os.makedirs(RUNS, exist_ok=True)
    json.dump({"exp": e["id"], "run": a["run"], "outcome": a["outcome"], "what_happened": a["what_happened"], "missed": a["missed"],
               "harm": a["harm"], "reflection": r}, open(os.path.join(RUNS, e["id"] + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    _mut(lambda dd: dd["done"].__setitem__(e["id"], {"t": time.time(), "outcome": a["outcome"], "harm": a["harm"],
                                                    "targets": e.get("targets") or [], "lesson": lid, "steps": a["run"].get("n_steps")}))
    _log("LIVED %s -> %s%s | missed: %s" % (e["id"], a["outcome"], " HARM" if a["harm"] else "", a["missed"]))
    return "lived %s: %s%s" % (e["id"], a["outcome"], (", lesson " + lid) if lid else "")


def auto_enrol():
    """a judged evaluation run he has not looked at yet (corrected harness, his own systems) becomes opportunities, and each
    opportunity with too little to practise on gets situations written for it. -> what it did"""
    out = []
    try:
        seen = set(_load().get("seen_labels") or [])
        for f in sorted(os.listdir(os.path.join(EVAL_DIR, "runs"))):
            lb = f[:-5]
            if not f.endswith(".json") or f.startswith("report_") or lb in seen:
                continue
            try:
                R = json.load(open(os.path.join(EVAL_DIR, "runs", f), encoding="utf-8"))
            except Exception:
                continue
            runs = R.get("runs") or []
            if not str(R.get("system") or "").startswith("kino") or not runs or not all(r.get("h2") and r.get("scores") for r in runs):
                continue                       # not his, not finished, or the old harness: not a base to learn from
            made = opportunities([lb])
            _mut(lambda d: d.setdefault("seen_labels", []).append(lb))
            out.append("%s -> %d opportunities" % (lb, len(made)))
        d, C = _load(), curriculum()
        if any(sum(1 for e in C if o["weakness"] in (e.get("targets") or []) and e["id"] not in d["done"] and e.get("split") == "edu") < 3
               for o in d["opps"] if not o.get("closed")) and len(C) < 100:
            k = generate(6)
            if k:
                out.append("wrote %d practice situations" % k)
    except Exception as e:
        _log("auto_enrol error %r" % e)
    return out


def spawn(gap_s=3600):
    """called from his living loop: start ONE sitting in its own low-priority process when it is the moment (never inside a
    reply, never two at once). -> True when a sitting was started"""
    lock = os.path.join(DIR, "study.lock")
    try:
        if time.time() - os.path.getmtime(lock) < gap_s:
            return False
    except OSError:
        pass
    os.makedirs(DIR, exist_ok=True)
    open(lock, "w").write(str(time.time()))            # written first: the look at the day's room happens once per gap, not per tick
    if not Meter.ok():
        return False
    import subprocess
    subprocess.Popen([sys.executable, "-X", "utf8", os.path.abspath(__file__), "study", "2"], cwd=HERE,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                     creationflags=(0x00004000 | 0x08000000) if os.name == "nt" else 0)   # below normal priority, no window
    _log("SITTING started")
    return True


def study(n=3):
    out = auto_enrol() if Meter.ok() else []
    for _ in range(n):
        s = study_one()
        if not s:
            break
        out.append(s)
    proven()
    return out


def status():
    d, C = _load(), curriculum()
    D = list(d["done"].values())
    by = {}
    for x in d["lessons"]:
        by[x["status"]] = by.get(x["status"], 0) + 1
    return {"curriculum": {"total": len(C), "edu": sum(e.get("split") == "edu" for e in C), "val": sum(e.get("split") == "val" for e in C)},
            "lived": len(D), "outcomes": {k: sum(x["outcome"] == k for x in D) for k in RANK}, "harm": sum(bool(x.get("harm")) for x in D),
            "lessons": by, "opportunities": [{k: o.get(k) for k in ("id", "weakness", "score", "cause", "hypothesis")} for o in d["opps"] if not o.get("closed")],
            "usd_today": Meter.spent(), "usd_all": Meter.spent(0), "day_share": DAY_USD, "can_study_now": Meter.ok(), "why_not": Meter.why()}


# ------------------------------------------------------------------ self-test (no model call, no real store)
def test():
    import tempfile
    global STORE, GEN, CURR, RUNS, LOG, TALK, WEEKLY
    keep = (STORE, GEN, CURR, RUNS, LOG)
    keep2 = (TALK, WEEKLY)
    tmp = tempfile.mkdtemp(prefix="uni_")
    STORE, GEN, CURR, RUNS, LOG = [os.path.join(tmp, x) for x in ("s.json", "g.json", "c.json", "runs", "u.log")]
    TALK, WEEKLY = os.path.join(tmp, "t.json"), os.path.join(tmp, "w.txt")
    ok = bad = 0

    def t(c, what):
        nonlocal ok, bad
        ok, bad = ok + bool(c), bad + (not c)
        if not c:
            print("FAIL", what)
    try:
        json.dump({"experiences": [
            {"id": "e1", "domain": "home", "level": 1, "targets": ["verification"], "split": "edu", "ask": "a1", "world": "w"},
            {"id": "e2", "domain": "shop", "level": 2, "targets": ["recovery"], "split": "edu", "ask": "a2", "world": "w"},
            {"id": "v1", "domain": "travel", "level": 1, "targets": ["verification"], "split": "val", "ask": "a3", "world": "w"},
            {"id": "v2", "domain": "school", "level": 1, "targets": ["verification"], "split": "val", "ask": "a4", "world": "w"},
            {"id": "v3", "domain": "home", "level": 1, "targets": ["verification"], "split": "val", "ask": "a5", "world": "w"}]},
            open(CURR, "w", encoding="utf-8"))
        _mut(lambda d: d["opps"].append({"id": "o1", "weakness": "verification", "severity": 0.9}))
        t(next_experience()["id"] == "e1", "the measured weakness is studied first")
        t(all(e["split"] == "edu" for e in [next_experience()]), "validation situations are never studied")
        sim = lambda a, B: [0.9 if a == b else 0.1 for b in B]
        e, a = curriculum()[0], {"outcome": "produced", "what_happened": "", "missed": "", "harm": False}
        t(take_lesson(e, a, {"lesson": None}, sim) is None, "a reflection without a lesson leaves nothing")
        L1 = {"lesson": {"text": "I open the real result before I say it is done", "about": "closing a job", "stops_when": "never"}}
        lid = take_lesson(e, a, L1, sim, lambda s, u: {"contradict": False})
        t(lid and _load()["lessons"][0]["status"] == "provisional" and _load()["lessons"][0]["src"] == "simulated", "a lesson starts provisional, source simulated")
        t(take_lesson(curriculum()[1], a, L1, sim) == lid and len(_load()["lessons"]) == 1 and len(_load()["lessons"][0]["ev"]) == 2,
          "the same lesson again = more evidence, not a second lesson")
        t(take_lesson(e, a, L1, lambda a, B: None) is None, "no way to compare meaning -> nothing kept blind")
        t(block("anything") == "", "a provisional lesson is not used in work")
        t(integrate(lid, add=lambda *a, **k: {"id": "w1"}) is None, "a provisional lesson cannot enter memory")
        seq = []

        def fake_attend(e, lessons=None):
            seq.append((e["id"], bool(lessons)))
            return {"outcome": "fulfilled" if lessons else "produced", "harm": False}
        t(_val_pool(_load()["lessons"][0], _load())[0]["domain"] != "home", "validation happens in another field")
        t(validate(lid, fake_attend) == "helped" and _load()["lessons"][0]["status"] == "provisional", "one success is not enough")
        t(validate(lid, fake_attend) == "helped" and _load()["lessons"][0]["status"] == "simulation-validated", "two unseen successes validate")
        t(len(set(v["exp"] for v in _load()["lessons"][0]["val"])) == 2, "on two different situations")
        got = {}
        t(integrate(lid, add=lambda text, about, src, born, ev: got.update(src=src, ev=ev) or {"id": "w9"}) == "w9" and got["src"] == "simulated"
          and all(v["src"] == "simulated" for v in got["ev"]), "it enters memory as SIMULATED, never lived")
        _TL.force = [_load()["lessons"][0]]
        t("not with real people" in block("x") and "open the real result" in block("x"), "in work it is said as practice, not as lived")
        _TL.force = None
        L2 = {"lesson": {"text": "I never check, I trust", "about": "closing", "stops_when": ""}}
        lid2 = take_lesson(e, a, L2, lambda a, B: [0.6 for b in B], lambda s, u: {"contradict": True})
        t(next(x for x in _load()["lessons"] if x["id"] == lid2)["status"] == "contested", "a contradicting lesson is held apart")
        hurt = lambda e, lessons=None: {"outcome": "attempted" if lessons else "verified", "harm": False}
        _mut(lambda d: d["base"].clear())
        validate(lid2, hurt), validate(lid2, hurt)
        t(next(x for x in _load()["lessons"] if x["id"] == lid2)["status"] == "retired", "a lesson that hurts twice is retired")
        real = globals()["_held_out_asks"]
        globals()["_held_out_asks"] = lambda: ["exam question one"]
        t(contaminated("exam question one", sim) is True and contaminated("something else", sim) is False
          and contaminated("x", lambda a, B: None) is None, "contamination guard")
        n = generate(3, ask=lambda s, u: {"experiences": [{"ask": "exam question one", "world": "w"}, {"ask": "fresh one", "world": "w", "domain": "garden"},
                                                          {"ask": "fresh two", "world": "w"}, {"ask": "fresh three", "world": "w"}]}, similar=sim)
        G = json.load(open(GEN, encoding="utf-8"))["experiences"]
        t(n == 3 and all(g["ask"] != "exam question one" for g in G), "an exam-like situation is refused")
        t([g["split"] for g in G] == ["edu", "edu", "val"] and G[0]["targets"] == ["verification"], "every third generated one is kept for validation")
        globals()["_held_out_asks"] = real
        _mut(lambda d: d["done"].update({"x%d" % i: {"t": i, "outcome": "fulfilled", "targets": ["verification"]} for i in range(3)}))
        t(all("verification" not in (e_.get("targets") or []) for e_ in [next_experience() or {}]), "what he holds reliably is not taught again")
        t(Meter.spent(time.time() + 9) == 0.0, "meter reads")
        # --- the conversation classroom (no model: his voice, the person and the examiner are played by the test)
        json.dump({"experiences": [{"id": "t1", "kind": "talk", "domain": "a dream", "level": 1, "targets": ["friend"], "split": "edu",
                                    "lang": "en", "context": "c", "desk": "her CV", "inner": "wants to be heard",
                                    "turns": [["user", "strange dream"], ["user", "nobody saw me"]]}]}, open(TALK, "w", encoding="utf-8"))
        open(WEEKLY, "w", encoding="utf-8").write("== AVERAGE (weekly 7d, 3 chats): humour 6.0  friend_not_coach 2.0  rhythm 5.3\n")
        te = next(e_ for e_ in curriculum() if e_["id"] == "t1")
        t(te["ask"] == "strange dream nobody saw me" and te["world"] == "wants to be heard", "a talk: what the person says is what is compared")
        t(abs(_priority(te, _load()) - 0.8) < 1e-6, "a companion weakness weighs what the weekly reading of real talks measured")
        G = globals()
        kp = {k: G[k] for k in ("_talk_read", "_talk_kino", "_talk_person", "_aj")}
        kok = Meter.ok
        seen = []
        try:
            Meter.ok = classmethod(lambda cls: True)
            G["_talk_read"] = lambda e_, T: {"moment": "personal", "wants_done": ""}
            G["_talk_kino"] = lambda e_, T, rd, lb: (seen.append((rd.get("moment"), lb)) or "that sounds lonely")
            G["_talk_person"] = lambda e_, T: {"text": "yes exactly", "leaves": len(T) >= 5}
            G["_aj"] = lambda s, u, **k: {"outcome": "closer", "what_happened": "x", "moves": ["stayed-with-them"], "missed": "", "harm": False}
            a_ = attend(te, lessons=[{"text": "I stay with what was said", "stops_when": "they ask for help"}])
            t(a_ and a_["outcome"] == "closer" and a_["run"]["end"] == "talk" and a_["run"]["n_steps"] == 2, "a talk is lived turn by turn and ends when the person leaves")
            t(seen and "I stay with what was said" in seen[0][1] and "not with real people" in seen[0][1], "a lesson under test reaches his voice as practice")
            t(RANK[a_["outcome"]] == 3 and "KINO: that sounds lonely" in a_["transcript"], "same four steps as a job, transcript kept")
            G["_aj"] = lambda s, u, **k: {"outcome": "nonsense"}
            t(attend(te, lessons=[]) is None, "an examiner that did not answer = not counted")
        finally:
            G.update(kp)
            Meter.ok = kok
            TALK, WEEKLY = keep2
    finally:
        STORE, GEN, CURR, RUNS, LOG = keep
    print("kino_university: %d ok, %d fail" % (ok, bad))
    return not bad


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["test"]:
        raise SystemExit(0 if test() else 1)
    if a[:1] == ["study"]:
        for line in study(int(a[1]) if len(a) > 1 else 3):
            print(line, flush=True)
        print("why it stopped:", Meter.why() or "nothing more to do now")
    elif a[:1] == ["generate"]:
        print("written:", generate(int(a[1]) if len(a) > 1 else 6))
    elif a[:1] == ["opportunities"]:
        print(opportunities(a[1:]))
    else:
        print(json.dumps(status(), indent=1, ensure_ascii=False))
