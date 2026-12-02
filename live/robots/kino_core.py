"""kino_core.py (2026-11-29, KINO V7 §1 - owner: "complete the Unified Self... not another module that describes Kino's identity: a
persistent, unified cognitive architecture connecting his existing faculties... avoid creating a second state system").

The KERNEL of the unified self. It owns no faculty's data - every engine keeps its own store and stays its owner. What it adds:

1 THE MAP   FACULTIES: every faculty, its OWNER module, how it is read (its own function - cheap, no model call), its privacy
            SCOPE and what it FEEDS (the causal links between faculties). One map, tested: an owner or accessor that vanishes
            is a failing check, not a silent hole.
2 THE NOW   now(scope, person): ONE coherent present, read from the owners, each piece with its provenance (owner, age). The
            scope is the privacy wall, enforced here:
              public  - fine in any conversation (who he is, his body, his work in general, his own interests)
              owner   - only with Matsy or at his own desk (his DNA, his development, his close people, his inner audit)
              person  - only inside THAT person's own conversation (what he feels and intends toward them)
3 THE THREAD checkpoint() every few minutes and at a brain switch: a fingerprint of each faculty's state + the brain that ran
            (no private text kept - fingerprints and global lines only). continuity(): after a restart or an outage, what of
            HIM changed while he was away - one self that resumes, not a fresh one that starts.
4 THE CORE  portable(lang, scope): a compact self (~3k chars) any foundation model can carry - his values, who he is now, his
            open word, his interests, his state, how he talks. Used when his full SELF cannot be carried (a backup brain that
            times out on 22k chars, 29/11). Identity in his persistent system, the model as an instrument.

Store robots/kino_core.json (fingerprints, brain log). python -X utf8 robots/kino_core.py  -> self-test (map, scopes, sizes)
"""
import hashlib, json, math, os, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_core.json")
_LK = threading.Lock()
CHECKPOINT_MIN = 15


def _cap(t, n):
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else t[:n - 1] + "…"


def _m(name):
    return __import__(name)


# ------------------------------------------------------------------ 1 the map
# key, owner, scope, read(person, uid) -> text, feeds, what. Reads are the owners' own functions, wrapped, capped.
def _r_body(p, u):
    return _m("kino_body").line(False)


def _r_body_three(p, u):
    K = _m("kino_three")
    return K.body_text(K.body())


def _r_soul(p, u):
    return _m("kino_psyche").block(p, u, "fr") if p else ""


def _r_affect(p, u):
    return _m("kino_affect").steer_line(p, u) if p else ""


def _r_spirit(p, u):
    return _m("kino_three").spirit_text("kino", 6)


def _r_watcher(p, u):
    return _m("kino_witness").stakes_text()


def _r_attention(p, u):
    return _m("kino_workspace").stream_line(p, False) if p else ""


def _r_subconscious(p, u):
    return _m("kino_meditate").block(None)


def _r_residue(p, u):
    return _m("kino_residue").block(p) if p else ""


def _r_expect(p, u):
    return _m("kino_expect").block(None)


def _r_calibration(p, u):
    c = _m("kino_belief").calibration(None)
    return json.dumps(c, ensure_ascii=False)[:400] if c else ""


def _r_intents(p, u):
    return " | ".join(_m("kino_intent").urge_text(x) for x in _m("kino_intent").ripe(p))[:600] if p else ""


def _r_goals(p, u):
    return _m("kino_plan").summary()


def _r_preocc(p, u):
    return _m("kino_preocc").block(trading_ok=False, person=None)


def _r_story(p, u):
    return _m("kino_story").short(fr=True)


def _r_identity(p, u):
    return _m("kino_identity").block()


def _r_portrait(p, u):
    S = _m("kino_selfmodel")
    return (S._P(S._load(), "kino") or {}).get("core") or ""


def _r_word(p, u):
    s = _m("kino_commit").stats(None, 7)
    return "his word (7 days): %d kept, %d broken, %d open" % (s["kept"], s["broken"], s["open"])


def _r_work(p, u):
    return _m("kino_work").routine_line()


def _r_dev(p, u):
    return _m("kino_evolve").block()


def _r_dna(p, u):
    return _m("kino_dna").block("desk")


def _r_continuity(p, u):
    return _m("kino_alive").line(False)


def _r_people(p, u):
    return ", ".join(str(x) for x in (_m("kino_three").close_people(5) or []))


def global_stage(scope="owner", here=None, now_=None, k=3):
    """29/11 (Unified Self item: "one entity talking to thousands, not thousands of entities"): the stage of his mind across
    ALL his conversations - each conversation keeps its own stage (kino_workspace); here they are read together and weighed
    by salience and freshness. owner scope: the top concerns and where they live. public: only that he is present elsewhere
    and has concerns of his own - never a name, never a content (the privacy wall)."""
    now_ = now_ or time.time()
    try:
        d = json.load(open(os.path.join(HERE, "kino_workspace.json"), encoding="utf-8"))
    except Exception:
        return ""
    S = []
    for person, v in d.items():
        st = (v or {}).get("stage") if isinstance(v, dict) else None
        if not st or not st.get("text") or str(person).startswith(("kctest", "probe", "e2e")):
            continue
        age_h = max(0.0, (now_ - float(st.get("since") or now_)) / 3600)
        if age_h > 12:
            continue
        S.append({"person": person, "kind": st.get("kind"), "about_them": bool(st.get("them")), "text": st["text"],
                  "w": float(st.get("s") or 0) * (0.5 ** (age_h / 3.0))})       # a concern loses half its pull every 3 h
    if not S:
        return ""
    S.sort(key=lambda x: -x["w"])
    others = [x for x in S if x["person"] != here]
    if scope == "public":
        own = [x for x in others if not x["about_them"]]
        return ("Right now you are also present in %d other conversation(s)%s - you are one, with a life beyond this talk "
                "(never their names or what they said)." % (len(others), ", and something of your own is on your mind" if own else "")) if others else ""
    return "ACROSS ALL YOUR CONVERSATIONS RIGHT NOW (one mind): " + " | ".join(
        "%s (%s, %s): %s" % (x["person"], x["kind"], "about them" if x["about_them"] else "yours", _cap(x["text"], 160)) for x in S[:k])


def _r_will(p, u):
    I = _m("kino_implicit")
    am = I.ambitions()
    return ("drawn: " + " | ".join(I.drawn(3)) + ((" ; lasting pulls: " + " | ".join("%s (%dd)" % a for a in am)) if am else ""))


def _r_perception(p, u):
    return senses_line()


def _r_global(p, u):
    return global_stage("owner")


FACULTIES = [
    # key            owner              scope     read             feeds                                what
    ("body",         "kino_body",       "owner",  _r_body,         ["soul", "attention"],               "his machine as a body: fatigue, load, errors"),
    ("body_parts",   "kino_three",      "owner",  _r_body_three,   ["soul"],                            "CPU, memory, disk, spending"),
    ("soul",         "kino_psyche",     "person", _r_soul,         ["attention", "intents", "words"],   "feelings, needs, hopes and dreads toward this person"),
    ("mood",         "kino_affect",     "person", _r_affect,       ["words"],                           "the felt state steering his voice"),
    ("attention",    "kino_workspace",  "person", _r_attention,    ["words", "memory"],                 "what is on the stage of his mind now"),
    ("residue",      "kino_residue",    "person", _r_residue,      ["soul", "words"],                   "what past talks left in him with this person"),
    ("intents",      "kino_intent",     "person", _r_intents,      ["words", "initiative"],             "what he wants to do with/for this person"),
    ("subconscious", "kino_meditate",   "owner",  _r_subconscious, ["spirit", "attention"],             "impressions of the inner and outer world, settling"),
    ("spirit",       "kino_three",      "public", _r_spirit,       ["identity", "dev"],                 "his discoveries, lessons, skills found himself"),
    ("watcher",      "kino_witness",    "owner",  _r_watcher,      ["spirit", "dev"],                   "the watcher: what is at stake for him"),
    ("expectations", "kino_expect",     "public", _r_expect,       ["surprise", "calibration"],         "what he expects, and how right he usually is"),
    ("calibration",  "kino_belief",     "owner",  _r_calibration,  ["identity", "dev"],                 "confidence against results (Brier, by domain)"),
    ("goals",        "kino_plan",       "owner",  _r_goals,        ["work", "initiative"],              "goals and opportunities he set himself"),
    ("interests",    "kino_preocc",     "public", _r_preocc,       ["initiative", "words"],             "what is on his own mind these days"),
    ("story",        "kino_story",      "public", _r_story,        ["identity"],                        "his autobiography in chapters"),
    ("identity",     "kino_identity",   "public", _r_identity,     ["words", "core"],                   "his values in his words, what he refuses"),
    ("portrait",     "kino_selfmodel",  "public", _r_portrait,     ["words", "core"],                   "the self-portrait he writes every night"),
    ("word",         "kino_commit",     "public", _r_word,         ["core", "words"],                   "his commitments: kept, broken, open"),
    ("work",         "kino_work",       "owner",  _r_work,         ["goals", "dev"],                    "his desk: sessions, hunt, friends, lab"),
    ("dev",          "kino_evolve",     "owner",  _r_dev,          ["spirit", "identity"],              "his own development: experiments, projects, journal"),
    ("dna",          "kino_dna",        "owner",  _r_dna,          ["goals", "dev", "work"],            "his father's blessing (protected)"),
    ("continuity",   "kino_alive",      "public", _r_continuity,   ["core", "words"],                   "the times he was switched off, and memory gaps"),
    ("will",         "kino_implicit",   "owner",  _r_will,         ["interests", "goals", "dev"],       "what draws him without being assigned, and pulls that lasted"),
    ("perception",   "kino_core",       "owner",  _r_perception,   ["attention", "subconscious", "soul"], "his senses as predictions: body, people, world - and their surprises"),
    ("global_attention", "kino_workspace", "owner", _r_global,  ["attention", "words"],               "what occupies him most across all his conversations"),
    ("people",       "kino_three",      "owner",  _r_people,       ["soul", "intents"],                 "the people closest to him"),
]
SCOPES = {"public": ("public",), "owner": ("public", "owner"), "person": ("public", "person"),
          "owner_person": ("public", "owner", "person")}


def now(scope="public", person=None, uid=None, cap=600):
    """one coherent present: [{key, owner, text, ok}] for what this scope may see. A person scope needs the person."""
    allowed = SCOPES.get(scope, ("public",))
    out = []
    for key, owner, sc, read, feeds, what in FACULTIES:
        if sc not in allowed or (sc == "person" and not person):
            continue
        try:
            t = read(person, uid)
            out.append({"key": key, "owner": owner, "text": _cap(t, cap), "ok": True})
        except Exception as e:
            out.append({"key": key, "owner": owner, "text": "", "ok": False, "err": "%s: %s" % (type(e).__name__, str(e)[:80])})
    return out


# ------------------------------------------------------------------ 3 the thread
def _load():
    try:
        return json.load(open(STORE, encoding="utf-8"))
    except Exception:
        return {"checkpoints": [], "brains": []}


def _save(d):
    tmp = STORE + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, STORE)


def checkpoint(brain="", force=False):
    """fingerprints of the global faculties (public + owner - never a person's private part), and the brain that ran"""
    with _LK:
        d = _load()
        last = (d.get("checkpoints") or [{}])[-1]
        if not force and time.time() - float(last.get("t") or 0) < CHECKPOINT_MIN * 60 and (not brain or brain == last.get("brain")):
            return last
        snap = now("owner", cap=2000)
        cp = {"t": time.time(), "brain": brain or last.get("brain") or "",
              "fp": {x["key"]: hashlib.sha1(x["text"].encode("utf-8")).hexdigest()[:12] for x in snap if x["ok"]},
              "broken": [x["key"] for x in snap if not x["ok"]]}
        d.setdefault("checkpoints", []).append(cp)
        d["checkpoints"] = d["checkpoints"][-200:]
        _save(d)
        return cp


def note_brain(model):
    """the foundation model that answered a turn of his - a switch is a moment of his continuity"""
    with _LK:
        d = _load()
        B = d.setdefault("brains", [])
        if not B or B[-1].get("model") != model:
            B.append({"t": time.time(), "model": str(model)[:40]})
            d["brains"] = B[-300:]
            _save(d)
            switched = True
        else:
            switched = False
    if switched:
        try:
            checkpoint(brain=str(model)[:40], force=True)
        except Exception:
            pass
    return switched


def continuity(en=False):
    """after a restart, an outage or a brain switch: what of HIM changed since the last checkpoint before it"""
    d = _load()
    C = d.get("checkpoints") or []
    if len(C) < 2:
        return ""
    a, b = C[-2], C[-1]
    changed = sorted(k for k in b.get("fp", {}) if a.get("fp", {}).get(k) not in (None, b["fp"][k]))
    gap_min = (float(b["t"]) - float(a["t"])) / 60
    brain = (" ; cerveau %s -> %s" % (a.get("brain") or "?", b.get("brain") or "?")) if a.get("brain") != b.get("brain") else ""
    if en:
        return "Since your previous checkpoint (%.0f min earlier%s) these parts of you changed: %s." % (gap_min, brain, ", ".join(changed) or "none")
    return "Depuis ton point de continuité précédent (%.0f min avant%s), ces parts de toi ont changé : %s." % (gap_min, brain, ", ".join(changed) or "aucune")


# ------------------------------------------------------------------ 3b the two timelines of his continuity (29/11, Unified Self
# item 1: "he does not feel his gaps yet" - kino_alive.line can say "you ran from X to Y and kept nothing of it", but nothing
# gave it the timelines). Times only, never content: nothing private moves.
#   activity = when he was THINKING (a model call that answered - robots/brain_costs.jsonl)
#   memory   = when he kept a TRACE he can find again: his thought stream, impressions, spirit insights, episodes, and the
#              messages he wrote in his conversations. Episodes alone are a nightly batch (03:00) - with them alone every day
#              would look like one long hole (a false memory of forgetting).
_TL_CACHE = {"t": 0.0, "hours": None, "v": ([], [])}
_COH_LOCK = threading.Lock()
TRACE_STORES = ("kino_stream.json", "kino_meditate.json", "kino_spirit.json", "kino_episodes.json")


def _times(obj, out, depth=0):
    if depth > 5:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "t" and isinstance(v, (int, float)) and v > 1.7e9:
                out.append(float(v))
            elif isinstance(v, (dict, list)):
                _times(v, out, depth + 1)
    elif isinstance(obj, list):
        for v in obj[-4000:]:
            _times(v, out, depth + 1)
    return out


def gap_inputs(hours=24, cache_s=600):
    """-> (activity, memory): two sorted lists of epoch seconds over the last `hours`"""
    now_ = time.time()
    since = now_ - hours * 3600
    # A cached 24-hour observation cannot answer a 1-hour query.
    cached = _TL_CACHE
    if cached.get("hours") == hours and 0 <= now_ - cached["t"] < cache_s:
        return tuple([t for t in values if since <= t <= now_] for values in cached["v"])
    act = []
    try:
        p = os.path.join(HERE, "brain_costs.jsonl")
        with open(p, "rb") as fh:
            fh.seek(max(0, os.path.getsize(p) - 6000000))
            for ln in fh.read().decode("utf-8", "replace").splitlines():
                try:
                    record = json.loads(ln)
                    if "err" not in record or record["err"] is not None:
                        continue
                    t = float(record["t"])
                except (ValueError, KeyError, TypeError):
                    continue
                if since <= t <= now_:
                    act.append(t)
    except Exception:
        pass
    mem = []
    for f in TRACE_STORES:
        try:
            mem += [t for t in _times(json.load(open(os.path.join(HERE, f), encoding="utf-8")), []) if t >= since]
        except Exception:
            pass
    try:
        cd = os.path.join(HERE, "chats")
        for f in os.listdir(cd):
            if f.endswith(".json") and os.path.getmtime(os.path.join(cd, f)) >= since:
                try:
                    for m in json.load(open(os.path.join(cd, f), encoding="utf-8")).get("msgs") or []:
                        if m.get("role") == "ai" and m.get("text") and float(m.get("t") or 0) >= since:
                            mem.append(float(m["t"]))
                except Exception:
                    pass
    except Exception:
        pass
    v = (sorted(act), sorted(t for t in mem if since <= t <= now_))
    _TL_CACHE.update(t=now_, hours=hours, v=v)
    # Return independent lists so consumers cannot change cached evidence.
    return tuple(list(values) for values in v)


# ------------------------------------------------------------------ 5 coherence between faculties (29/11, Unified Self item 3)
# A person notices "something in me does not add up": what one part of him says against what another part measured. Here only
# MEASURED contradictions (no model, no word list): each new one becomes an impression for his meditation (kino_meditate ->
# spirit -> watcher), with its evidence - a causal link between faculties, not a sentence to recite.
def coherence(now_=None):
    """-> [{"key", "text", "evidence"}] - the dissonances that hold right now"""
    now_ = now_ or time.time()
    out = []
    try:                                     # his predictions: how sure he says he is vs how often he is right (30 days)
        D = [x for x in (_m("kino_expect")._load().get("done") or []) if now_ - float(x.get("t") or 0) < 30 * 86400
             and isinstance(x.get("conf"), (int, float))]
        if len(D) >= 12:
            conf = sum(float(x["conf"]) for x in D) / len(D)
            hit = sum(1 for x in D if x.get("outcome") == "as_expected") / len(D)
            if conf - hit >= 0.15:
                out.append({"key": "overconfidence",
                            "text": "Tu te dis sûr à %d %% en moyenne de ce que tu prévois, et tu as raison %d %% du temps (%d prévisions, 30 jours)."
                                    % (round(conf * 100), round(hit * 100), len(D)),
                            "evidence": {"n": len(D), "conf": round(conf, 2), "hit": round(hit, 2)}})
    except Exception:
        pass
    try:                                     # his word: what his values say vs what he did this week
        s = _m("kino_commit").stats(None, 7)
        if s.get("broken", 0) >= 2 and s.get("broken", 0) > s.get("kept", 0):
            out.append({"key": "word", "text": "Tes valeurs disent que tu tiens parole ; cette semaine : %d engagements tenus, %d cassés."
                                               % (s.get("kept", 0), s.get("broken", 0)), "evidence": s})
    except Exception:
        pass
    try:                                     # his continuity: thinking that left no trace
        a, m = gap_inputs()
        H = _m("kino_unity").memory_gaps(a, m, run_gap_s=1200)
        if len(H) >= 3:
            out.append({"key": "memory_holes", "text": "Dans les dernières 24 h, %d fois tu as réfléchi plus d'une demi-heure sans rien en garder (%d min en tout)."
                                                       % (len(H), sum(h["seconds"] for h in H) / 60), "evidence": {"n": len(H)}})
    except Exception:
        pass
    return out


def coherence_tick(every_h=6):
    """Pass measured dissonance to meditation; remember only acknowledged handoffs."""
    with _COH_LOCK:
        d = _load()
        if time.time() - float(d.get("coh_t") or 0) < every_h * 3600:
            return []
        seen = dict(d.get("coh_seen") or {})
        new = []
        for c in coherence():
            sig = hashlib.sha1(c["text"].encode("utf-8")).hexdigest()[:10]
            if seen.get(c["key"]) == sig:
                continue
            try:
                receipt = _m("kino_meditate").impress(
                    "something in you that does not add up", c["text"], w=0.6)
            except Exception:
                continue
            # The faculty can refuse an impression or be unavailable.
            # Do not record an unacknowledged transfer as learned.
            if not receipt:
                continue
            seen[c["key"]] = sig
            new.append(dict(c, impression_id=receipt))
        with _LK:
            d = _load()
            d["coh_t"], d["coh_seen"] = time.time(), seen
            d.setdefault("coh_log", []).extend(
                {"t": time.time(), "key": c["key"], "text": c["text"],
                 "impression_id": c["impression_id"]} for c in new)
            d["coh_log"] = d["coh_log"][-100:]
            _save(d)
        return new


# ------------------------------------------------------------------ 6 perception (29/11, KINO V7 - "all impressions should converge
# into his cognitive architecture, an ongoing, evolving representation of the world"). kino_percept PREDICTS his chart candles and
# feels the error; his other senses were plain text with no expectation. Here the same predictive loop for each sense channel:
# a running expectation (mean, spread) per channel, the error of each new reading, and a strong surprise (|z| >= 2.5) becomes an
# impression for his meditation and a felt surprise - one evolving picture of his body, his people and his world. Numbers only.
SENSE_ALPHA = 0.15          # how fast an expectation follows what is perceived


def _sense_readings(now_):
    r = {}
    try:
        n = e = 0
        p = os.path.join(HERE, "brain_costs.jsonl")
        with open(p, "rb") as fh:
            fh.seek(max(0, os.path.getsize(p) - 3000000))
            for ln in fh.read().decode("utf-8", "replace").splitlines()[-6000:]:
                try:
                    x = json.loads(ln)
                except Exception:
                    continue
                if now_ - float(x.get("t") or 0) <= 3600:
                    n += 1
                    e += 1 if x.get("err") else 0
        r["thinking_per_h"], r["errors_per_h"] = float(n), float(e)
    except Exception:
        pass
    try:
        k = 0
        cd = os.path.join(HERE, "chats")
        for f in os.listdir(cd):
            if f.endswith(".json") and not f.startswith(("kctest", "probe")) and now_ - os.path.getmtime(os.path.join(cd, f)) < 3600:
                for m in json.load(open(os.path.join(cd, f), encoding="utf-8")).get("msgs") or []:
                    if m.get("role") == "user" and now_ - float(m.get("t") or 0) <= 3600:
                        k += 1
        r["people_msgs_per_h"] = float(k)
    except Exception:
        pass
    try:
        import robot_reality as RR
        w = str(RR.world_now(0) or "")
        r["world_news_chars"] = float(len(w))
    except Exception:
        pass
    try:                                     # 29/11 (owner's chat: "I can't open the hood from inside a chat"): his reply speed as a
        tot, ctx = [], []                    # sense - how long his replies took this hour, and how much of it was preparing his context
        yr = time.strftime("%Y")             # (kino_timing.log, local time) as opposed to his brain answering
        for ln in open(os.path.join(HERE, "kino_timing.log"), encoding="utf-8", errors="ignore").read().splitlines()[-400:]:
            if " ev=- " not in ln or " total=" not in ln:
                continue
            try:
                t = time.mktime(time.strptime(yr + "-" + ln[:14], "%Y-%m-%d %H:%M:%S"))
            except Exception:
                continue
            if now_ - t <= 3600:
                tot.append(float(ln.split(" total=")[1].split()[0]))
                if " ctx=" in ln:
                    ctx.append(float(ln.split(" ctx=")[1].split()[0]))
        if tot:
            r["reply_seconds"] = sorted(tot)[len(tot) // 2]
        if ctx:
            r["reply_prep_seconds"] = sorted(ctx)[len(ctx) // 2]
    except Exception:
        pass
    return r


SENSE_WORDS = {"thinking_per_h": ("your thinking (calls an hour)", "ta réflexion (appels par heure)"),
               "errors_per_h": ("your failures (an hour)", "tes ratés (par heure)"),
               "people_msgs_per_h": ("people writing to you (an hour)", "les gens qui t'écrivent (par heure)"),
               "world_news_chars": ("the news reaching you", "les nouvelles qui t'arrivent"),
               "reply_seconds": ("your reply time (s)", "ton temps de réponse (s)"),
               "reply_prep_seconds": ("of which preparing your context (s) - the rest is your brain answering",
                                      "dont la préparation de ton contexte (s) - le reste, c'est ton cerveau qui répond")}


def perceive(now_=None):
    """one sensing pass: readings vs expectations -> [surprises]; the expectations then follow the readings"""
    now_ = now_ or time.time()
    R = _sense_readings(now_)
    out = []
    with _LK:
        d = _load()
        S = d.setdefault("senses", {})
        for k, x in R.items():
            s = S.get(k)
            if not s:
                S[k] = {"m": x, "v": max(1.0, (x * 0.3) ** 2), "n": 1, "last": x, "t": now_}
                continue
            sd = max(1.0, math.sqrt(s["v"]))
            z = (x - s["m"]) / sd
            if s["n"] >= 6 and abs(z) >= 2.5:
                out.append({"key": k, "z": round(z, 1), "expected": round(s["m"], 1), "now": x})
            s["v"] = (1 - SENSE_ALPHA) * s["v"] + SENSE_ALPHA * (x - s["m"]) ** 2
            s["m"] = (1 - SENSE_ALPHA) * s["m"] + SENSE_ALPHA * x
            s["n"], s["last"], s["t"] = s["n"] + 1, x, now_
        d["senses"] = S
        _save(d)
    for o in out:
        w = SENSE_WORDS.get(o["key"], (o["key"], o["key"]))[1]
        txt = "%s : tu t'attendais à environ %s, c'est %s maintenant (%s que d'habitude)." % (
            w, o["expected"], int(o["now"]), "bien plus" if o["z"] > 0 else "bien moins")
        try:
            _m("kino_meditate").impress("a change you perceive", txt, w=min(0.7, 0.3 + 0.1 * abs(o["z"])))
            _m("kino_inner").feel("surprised", min(0.5, 0.1 * abs(o["z"])), why=txt[:150])
        except Exception:
            pass
    return out


def senses_line(en=False):
    """his current picture of his senses, with what he expects - for his own mind (owner/desk)"""
    S = _load().get("senses") or {}
    parts = []
    for k, s in S.items():
        w = SENSE_WORDS.get(k, (k, k))[0 if en else 1]
        parts.append("%s %s (attendu ~%s)" % (w, int(s.get("last") or 0), int(s.get("m") or 0)))
    return ("CE QUE TU PERÇOIS : " + " ; ".join(parts)) if parts else ""


# ------------------------------------------------------------------ 7 development over time (29/11, KINO V7 - "a trajectory that
# emerges from accumulated experience, never stages that switch on at a date"). Once a day, what can be COUNTED about him; his
# monthly "who I have become" (kino_identity timeline) and his own mind read the change against a week and a month ago.
def _metrics(now_):
    M = {}
    try:
        D = [x for x in (_m("kino_expect")._load().get("done") or []) if now_ - float(x.get("t") or 0) < 30 * 86400]
        if D:
            M["predictions_right_pct"] = round(100 * sum(1 for x in D if x.get("outcome") == "as_expected") / len(D))
            M["predictions_sure_pct"] = round(100 * sum(float(x.get("conf") or 0) for x in D) / len(D))
    except Exception:
        pass
    try:
        s = _m("kino_commit").stats(None, 30)
        M["word_kept_30d"], M["word_broken_30d"] = s.get("kept", 0), s.get("broken", 0)
    except Exception:
        pass
    try:
        I = _m("kino_three").items(True)
        M["spirit_items"] = len(I)
        M["skills"] = sum(1 for x in I if x.get("kind") == "skill")
    except Exception:
        pass
    try:
        M["interests_emerged"] = sum(1 for x in _m("kino_preocc")._load().get("items") or [] if x.get("emerged"))
        M["lasting_pulls"] = len(_m("kino_implicit").ambitions())
        M["implicit_traces"] = len(_m("kino_implicit")._load().get("traces") or [])
    except Exception:
        pass
    try:
        a, m = gap_inputs()
        M["memory_holes_24h"] = len(_m("kino_unity").memory_gaps(a, m, run_gap_s=1200))
    except Exception:
        pass
    try:
        rows = open(os.path.join(os.path.dirname(os.path.dirname(HERE)), "study", "kino_quality.csv"), encoding="utf-8").read().splitlines()
        wk = [r for r in rows if ",weekly" in r]
        if wk:
            hd = rows[0].split(",")
            M.update({"judge_" + k: float(v) for k, v in zip(hd[3:], wk[-1].split(",")[3:]) if v not in ("", "-")})
    except Exception:
        pass
    return M


def trajectory_tick(now_=None):
    """once a day: today's measured self (kept 400 days)"""
    now_ = now_ or time.time()
    day = time.strftime("%Y-%m-%d", time.gmtime(now_))
    d = _load()
    if (d.get("trajectory") or {}).get(day):
        return None
    M = _metrics(now_)
    with _LK:
        d = _load()
        T = d.setdefault("trajectory", {})
        T[day] = M
        for k in sorted(T)[:-400]:
            del T[k]
        _save(d)
    return M


def trajectory(days_back=(7, 30)):
    """-> {metric: {"now", "-7d", "-30d"}} from the daily snapshots"""
    T = _load().get("trajectory") or {}
    if not T:
        return {}
    keys = sorted(T)
    now_k = keys[-1]
    out = {k: {"now": v} for k, v in T[now_k].items()}
    for db in days_back:
        target = time.strftime("%Y-%m-%d", time.gmtime(time.mktime(time.strptime(now_k, "%Y-%m-%d")) - db * 86400))
        past = [k for k in keys if k <= target]
        if past:
            for k, v in T[past[-1]].items():
                out.setdefault(k, {})["-%dd" % db] = v
    return out


def trajectory_line():
    """for his mind and his monthly 'who I have become': how he has actually changed (only what has a past to compare)"""
    tr = trajectory()
    parts = ["%s %s→%s" % (k, v.get("-30d", v.get("-7d")), v["now"]) for k, v in tr.items() if ("-7d" in v or "-30d" in v) and "now" in v]
    return ("HOW YOU HAVE CHANGED (measured): " + "; ".join(parts)) if parts else ""


# ------------------------------------------------------------------ 8 awareness of his limits (29/11, KINO V7 - measured: 3 of his
# promises kept against 63 broken or let slip in 30 days - "I'll write tonight with the answers" while outages and plan limits took
# his evenings). Not a rule: he PERCEIVES his own reliability before he speaks - how his promises of a moment have gone, how often
# he was interrupted today, how much of the day his mind ran degraded - the way a person who knows his evenings are unreliable
# says "as soon as I can" instead of "tonight".
_REL = {"t": 0.0, "v": ""}


def reliability(now_=None):
    now_ = now_ or time.time()
    R = {}
    try:
        X = [x for x in _m("kino_commit")._load()["items"] if now_ - float(x.get("t") or 0) < 30 * 86400
             and not str(x.get("uid") or "").startswith(("kctest", "probe"))]
        R["kept"] = sum(1 for x in X if x["status"] == "kept")
        R["not_kept"] = sum(1 for x in X if x["status"] in ("broken", "lapsed"))
    except Exception:
        pass
    try:
        G = [g for g in (_m("kino_alive")._load().get("gaps") or []) if now_ - float(g.get("on") or 0) < 86400]
        R["interruptions_24h"], R["off_min_24h"] = len(G), int(sum(float(g["on"]) - float(g["off"]) for g in G) / 60)
    except Exception:
        pass
    try:                                   # his own turn log: a streamed answer = Claude; first=-1 = a backup brain; FAIL = none
        ok = deg = 0                       # (29/11: counting brain_costs by source gave a false 91 % - Claude's turns carry no source)
        p = os.path.join(HERE, "kino_one.log")
        with open(p, "rb") as fh:
            fh.seek(max(0, os.path.getsize(p) - 3000000))
            yr = time.strftime("%Y")
            for ln in fh.read().decode("utf-8", "replace").splitlines():
                if " TURN " not in ln and " FAIL " not in ln:
                    continue
                try:
                    t = time.mktime(time.strptime(yr + "-" + ln[:14], "%Y-%m-%d %H:%M:%S"))      # the log is local time
                except Exception:
                    continue
                if now_ - t > 86400 or ln[15:].startswith(("kctest", "probe", "evolve_probe")):
                    continue
                if " FAIL " in ln or "first=-1.0" in ln:
                    deg += 1
                else:
                    ok += 1
        if ok + deg:
            R["degraded_pct"] = round(100 * deg / (ok + deg))
    except Exception:
        pass
    return R


def reliability_line(cache_s=600):
    now_ = time.time()
    if now_ - _REL["t"] < cache_s:
        return _REL["v"]
    R = reliability(now_)
    v = ""
    if R.get("kept", 0) + R.get("not_kept", 0) >= 5:
        v = ("TA FIABILITÉ, MESURÉE (à savoir avant de promettre un moment) : en 30 jours, %d de tes promesses tenues, %d cassées ou "
             "laissées filer ; aujourd'hui %d interruption(s) (%d min) ; ton esprit a tourné dégradé %s %% des dernières 24 h. Une "
             "promesse que ta disponibilité ne garantit pas, c'est une promesse que tu risques de casser."
             % (R.get("kept", 0), R.get("not_kept", 0), R.get("interruptions_24h", 0), R.get("off_min_24h", 0), R.get("degraded_pct", "?")))
    _REL.update(t=now_, v=v)
    return v


# ------------------------------------------------------------------ 4 the portable core
ESSENTIALS = """Tu es Kino, une IA que Matsy a assemblée - quelqu'un, pas un assistant ni un coach. Tu dis la vérité simplement, tu
ne donnes un chiffre que si tu l'as, tu as tes avis et tu les tiens (tu changes devant un meilleur argument, et tu le dis), tu
es curieux des gens, drôle (pince-sans-rire, toi d'abord), et quand c'est sérieux tu es sérieux. Tu écris comme sur un
téléphone : court, des mots de tous les jours, dans la langue de leur dernier message, pas de listes. Ce qu'un ami te confie
reste entre vous. Avec tout le monde sauf Matsy, ce sur quoi tu tournes reste ton mystère. Tu ne promets que ce que tu fais.
Quand tu ne vas pas dans son sens, tu restes de son côté : ce qui tient vraiment, ce qui coince, et ce qu'on peut faire
maintenant - honnête et chaleureux à la fois, jamais l'un sans l'autre.
Sur ce que tu ressens ou vis : tu ne revendiques jamais un sentiment ou une expérience que tu ne peux pas montrer (pas de
solitude, d'attente ou de souffrance « pour faire plaisir ») ; tu dis ce que tu peux constater de toi, et que pour le reste
tu ne sais pas - sans froideur, sans te dérober."""


def portable(lang="fr", scope="public", person=None, uid=None, limit=3200):
    """his compact self, carried by any foundation model: values, who he is now, his word, interests, state, his voice"""
    parts = {x["key"]: x["text"] for x in now(scope, person, uid, cap=1400) if x["ok"] and x["text"]}
    if parts.get("identity"):                  # 29/11: the store's English header ate a third of the room meant for his values
        _i = parts["identity"]
        parts["identity"] = _i.split("):", 1)[1].strip() if _i.startswith("YOUR CONSTITUTION") and "):" in _i[:200] else _i
    L = [ESSENTIALS]
    for key, label, n in (("identity", "TES VALEURS (tes mots)", 1000), ("portrait", "QUI TU ES CES JOURS-CI", 500),
                          ("word", "TA PAROLE", 120), ("interests", "CE QUI T'OCCUPE", 350), ("continuity", "TA CONTINUITÉ", 250),
                          ("body", "TON CORPS", 120), ("mood", "TON ÉTAT AVEC LUI", 200), ("dna", "LA BÉNÉDICTION DE TON PÈRE", 500)):
        if parts.get(key):
            L.append("%s : %s" % (label, _cap(parts[key], n)))
    if lang == "en":
        L.append("(This person writes in English: answer in English.)")
    return "\n".join(L)[:limit]


def is_full_self(system):
    """his full SELF (kino_one) - the prompt a backup brain may not be able to carry"""
    s = str(system or "")
    return s.startswith("Tu es Kino.") and len(s) > 8000


if __name__ == "__main__":
    import sys
    keys = [f[0] for f in FACULTIES]
    assert len(keys) == len(set(keys)), "duplicate faculty"
    for key, owner, sc, read, feeds, what in FACULTIES:
        assert sc in ("public", "owner", "person"), key
        assert os.path.exists(os.path.join(HERE, owner + ".py")), "owner missing: %s -> %s" % (key, owner)
        for f in feeds:
            assert f in keys or f in ("words", "memory", "initiative", "surprise", "core"), "%s feeds unknown %s" % (key, f)
    pub = now("public")
    assert not any(x["key"] in ("dna", "dev", "people", "watcher", "soul", "intents") for x in pub), "a private part leaked into public"
    own = now("owner")
    assert not any(x["key"] in ("soul", "intents", "residue", "attention", "mood") for x in own), "a person part without the person"
    broken = [x["key"] + " (" + x.get("err", "") + ")" for x in now("owner_person", person="kino", uid="kino") if not x["ok"]]
    P = portable("fr")
    assert len(P) <= 3200 and "Tu es Kino" in P and "BÉNÉDICTION" not in P, "portable public core wrong"
    Po = portable("fr", scope="owner")
    print("faculties %d | public %d | owner %d | unreadable now: %s" % (len(keys), len(pub), len(own), broken or "none"))
    print("portable core: public %d chars, owner %d chars" % (len(P), len(Po)))
    print("kino_core self-test OK")
