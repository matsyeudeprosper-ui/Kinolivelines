"""kino_after - what one sent message did, read ONCE (2026-12-09, roadmap audit item 1).

After a member's reply is shown, up to six inner checks used to make their own model call each, every one re-reading the same
conversation: the watcher (what the moment did to him), introspection (did he describe his inner state truly), the misquote check
(did he restate their rule differently from their newest word), the pictured landing (how will they take it), the beliefs harvest
(what he just said he thinks) and the discussion read. Here they are ONE structured call: one system prompt made of the checks'
own instructions (constant, cached), one message with the conversation once plus each check's own extra input, one JSON answer
keyed by check. Each answer goes through the SAME function the check already used to keep what it found (kino_witness.caught,
kino_introspect.apply, kino_conflict.shape_quote, kino_depth.shape, kino_beliefs.apply, kino_debate.after_read) - nothing that
reads those stores changes.

Switch: kino_economy_config.json "after_merged" = "off" (absent) | "shadow" | "on" (true = "on").
  shadow: on "after_shadow_pct" % of member turns (default 20) the old checks run as before (they keep what they find) AND the
          merged read runs dry; how far they agree is logged to kino_after_shadow.jsonl (numbers and labels, no member text).
  on:     the merged read does it; a check the answer leaves out (or a failed call) falls back to its old call, alone.
Model: "after_models" (default ["sonnet"]). Gates are the same as before (kino_effort tickets, rate limits, lengths).
Kept apart on purpose: the pre-turn appraisal (an event, before the reply), the full read of the member (before the reply,
60 fields), the commit / said harvests (cheap, need the final sent text after the ledger), the discussion's fact VERIFY (needs web
results - it follows from the merged answer as before) and the watcher of his own wandering thoughts (kino_stream, another input).
"""
import hashlib
import io
import json
import os
import random
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "kino_economy_config.json")
SHADOW_LOG = os.path.join(HERE, "kino_after_shadow.jsonl")
LOG = os.path.join(HERE, "kino_after.log")
PARTS = ("witness", "introspect", "misquote", "landing", "beliefs", "debate")
# a part's answer is used when it carries the key its own check needs; otherwise that part falls back to its old call
NEEDS = {"witness": "did", "introspect": "describes", "misquote": "misquote", "landing": "they_feel", "beliefs": "stances",
         "debate": "discussion"}
BAD_LANDING = -0.45
LOGS = {"introspect": "kino_introspect.log", "misquote": "kino_conflict.log", "landing": "kino_depth.log",
        "beliefs": "kino_beliefs.log"}


def _cfg():
    try:
        return json.load(io.open(CONFIG, encoding="utf-8")) or {}
    except Exception:
        return {}


def mode():
    """"on" / "shadow" / None (off)"""
    v = _cfg().get("after_merged")
    if v is True:
        return "on"
    v = str(v or "").strip().lower()
    return v if v in ("on", "shadow") else None


def take(uid, cid, rnd=random.random):
    """does kino_after take this member turn's after-checks? -> "on" / "shadow" / None (the server's old blocks run)"""
    m = mode()
    if m == "on":
        return "on"
    if m == "shadow":
        try:
            pct = float(_cfg().get("after_shadow_pct", 20))
        except Exception:
            pct = 20.0
        return "shadow" if rnd() * 100.0 < pct else None
    return None


def models():
    m = _cfg().get("after_models")
    if isinstance(m, (list, tuple)) and m and all(str(x) in ("haiku", "sonnet", "opus") for x in m):
        return tuple(str(x) for x in m)
    return ("sonnet",)


def _log(line):
    try:
        io.open(LOG, "a", encoding="utf-8").write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), str(line)[:600]))
    except Exception:
        pass


def _klog(cid, kind, msg):
    try:
        __import__("kino_one")._log(cid, kind, msg)
    except Exception:
        pass


def _stir(person, kind, what):
    try:
        __import__("kino_rumination").stir(person, kind, what)
    except Exception:
        pass


def misquote_event(mq):
    """the note that makes him put a misquote right in a short next message (the same words the server used)"""
    return ("YOU MISQUOTED THEM - in the message you just sent you restated their instruction (%s) differently from their newest "
            "word: %s. Their newest wording: \"%s\". Put it right now, briefly and in your own words, then go on. Whatever that "
            "message already did (an email, a post, an order) is done - do not do it again." % (
                mq.get("which"), mq.get("why"), mq.get("theirs")))


_SYS = {}


def system():
    """one constant prompt: each check's own instructions, as a section (built once; cached by the model service)"""
    if "s" in _SYS:
        return _SYS["s"]
    import kino_witness as KWt, kino_introspect as KIp, kino_conflict as KCf, kino_depth as KDa, kino_beliefs as KBl, kino_debate as KDb
    head = ("You are several of Kino's inner checks at once, all about ONE message he just sent. Each PART below is one check with its "
            "own instructions and its own JSON answer. Answer ONLY the parts listed under ANSWER THESE PARTS. Reply with ONE JSON "
            "object whose keys are those part names and whose values are each part's own JSON answer, exactly as its instructions "
            "ask (where a part says \"JSON only\", that is its value inside this object). Judge each part on its own: what one part "
            "finds must not colour another. The message gives the conversation once; KINO'S MESSAGE is the message every part is "
            "about (it is the \"draft\" / \"message\" / \"what he wrote\" the parts speak of); each part may also get its own INPUT.")
    secs = [("witness", KWt.WATCH), ("introspect", KIp.SYSTEM), ("misquote", KCf.QUOTE), ("landing", KDa.SIM),
            ("beliefs", KBl.SYSTEM), ("debate", KDb.READ)]
    _SYS["s"] = head + "\n\n" + "\n\n".join("=== PART %s ===\n%s" % (k, v.strip()) for k, v in secs)
    return _SYS["s"]


def user_text(ctx, parts):
    """the conversation once, his message once, each part's own input"""
    L = ["THE CONVERSATION (latest last; it goes on with KINO'S MESSAGE):\n%s" % str(ctx.get("transcript") or "")[-5500:],
         "KINO'S MESSAGE (just sent, the newest turn of the conversation):\n<<<\n%s\n>>>" % str(ctx.get("say") or "")[:1500]]
    if ctx.get("last_member"):
        L.append("THE MEMBER'S LAST MESSAGE: %s" % str(ctx["last_member"])[:400])
    for p in parts:
        inp = ctx.get("in_" + p)
        if inp:
            L.append("=== INPUT %s ===\n%s" % (p, inp))
    L.append("ANSWER THESE PARTS: %s\nJSON only." % ", ".join(parts))
    return "\n\n".join(L)


def analyse_turn(W, ctx, parts, timeout=90):
    """ONE model call for all due parts -> {part: its answer} (only parts carrying what their check needs), or None (call failed)"""
    if not parts:
        return {}
    j = W.ask_json(system(), user_text(ctx, parts), models=models(), timeout=timeout, log=LOG, warm=True)
    if not isinstance(j, dict):
        return None
    return {p: j[p] for p in parts if isinstance(j.get(p), dict) and NEEDS[p] in j[p]}


def _ticket(kind, uid, cid, since):
    try:
        import kino_effort as KE
        return KE.worth(kind, uid, cid, since)
    except Exception:
        return None


def _found(tk, yes):
    if tk:
        try:
            __import__("kino_effort").found(tk, bool(yes))
        except Exception:
            pass


def _gather(W, uid, person, cid, say, msgs, lang, since, landing, readout, now):
    """which parts are due for this turn (the same gates as the old blocks) + each part's own input"""
    import kino_witness as KWt, kino_conflict as KCf, kino_beliefs as KBl, kino_debate as KDb
    KO = __import__("kino_one")
    msgs = list(msgs or [])
    lm = next((m for m in reversed(msgs) if m.get("role") == "user"), {})
    ctx = {"say": say, "last_member": str(lm.get("text") or ""), "msgs": msgs, "lang": lang,
           "transcript": KO.transcript(msgs, n=15, lang=lang),         # the merged read: his message is given once, after it
           "full": KO.transcript(msgs + [{"role": "ai", "text": say, "t": now}], n=16, lang=lang)}    # the old discussion read
    due, tk = [], {}
    try:
        if KWt.due(person, "talk", now):
            t = _ticket("witness", uid, cid, since)
            if t is None or t.get("run"):
                due.append("witness")
                tk["witness"] = t
                ctx["short"] = KO.transcript(msgs[-6:] + [{"role": "ai", "text": say, "t": now}], n=8, lang=lang)
                ctx["in_witness"] = KWt.moment_input(person, uid, "talk",
                                                     "(the last turns of THE CONVERSATION above, then KINO'S MESSAGE)")
    except Exception as e:
        _log("%s gather witness %r" % (cid, e))
    if len(say) >= 20:
        try:
            t = _ticket("introspect", uid, cid, since)
            if t is None or t.get("run"):
                ctx["ro"] = readout() if callable(readout) else str(readout or "")
                due.append("introspect")
                tk["introspect"] = t
                ctx["in_introspect"] = "READOUT (measured now):\n%s\n(WHAT HE WROTE = KINO'S MESSAGE above)" % ctx["ro"]
        except Exception as e:
            _log("%s gather introspect %r" % (cid, e))
        try:
            book = KCf.notebook(person, say)
            if book:
                due.append("misquote")
                ctx["in_misquote"] = "THEIR NOTEBOOK (newest word per topic):\n%s" % book
        except Exception as e:
            _log("%s gather misquote %r" % (cid, e))
    if landing:
        try:
            t = _ticket("landing", uid, cid, since)
            if t is None or t.get("run"):
                import kino_psyche as KPs
                rd = ((KPs._load().get("persons") or {}).get(person) or {}).get("read") or {}
                ctx["read"] = "; ".join("%s: %s" % (k, v) for k, v in rd.items() if k != "t" and v)
                try:
                    ctx["lived"] = __import__("kino_world").person_record(person)
                except Exception:
                    ctx["lived"] = ""
                due.append("landing")
                tk["landing"] = t
                ctx["in_landing"] = "HOW THEY SEEM RIGHT NOW: %s%s" % (ctx["read"] or "-", (
                    "\n\nWHAT YOU PICTURED OF THEM BEFORE, AND WHAT REALLY CAME (let it correct your picture):\n%s" % ctx["lived"])
                    if ctx["lived"] else "")
        except Exception as e:
            _log("%s gather landing %r" % (cid, e))
    if len(" ".join(say.split())) >= 60:
        try:
            due.append("beliefs")
            ctx["in_beliefs"] = "HIS KNOWN BELIEFS:\n%s\n(HIS MESSAGE = KINO'S MESSAGE above; context = THE MEMBER'S LAST MESSAGE)" % (
                KBl.known_text(person))
        except Exception as e:
            _log("%s gather beliefs %r" % (cid, e))
    try:
        if KDb.wants(cid, ctx["last_member"], now):
            due.append("debate")
    except Exception as e:
        _log("%s gather debate %r" % (cid, e))
    return due, tk, ctx


def _old(W, part, uid, person, cid, ctx, search=None, fetch=None):
    """a part's own old call (fallback, and the 'old' side of shadow) -> its shaped result"""
    say, L = ctx["say"], lambda p: os.path.join(HERE, LOGS[p])
    if part == "witness":
        return __import__("kino_witness").watch(W, person, uid, "talk", ctx.get("short") or ctx["full"])
    if part == "introspect":
        return __import__("kino_introspect").check(W, person, say, ctx.get("ro") or "", log=L(part))
    if part == "misquote":
        return __import__("kino_conflict").misquote(W, person, say, log=L(part))
    if part == "landing":
        return __import__("kino_depth").simulate(W, ctx.get("read") or "", __import__("kino_one").transcript(ctx["msgs"], lang=ctx["lang"]),
                                                 say, log=L(part), lived=ctx.get("lived") or "")
    if part == "beliefs":
        import kino_beliefs as KBl
        n0 = int(KBl._load().get("n") or 0)
        KBl.harvest(W, person, cid, say, ctx["last_member"], log=L(part))
        return {"new": int(KBl._load().get("n") or 0) - n0}
    if part == "debate":
        return __import__("kino_debate").after_exchange(W, cid, ctx["full"], ctx["last_member"], search, fetch)
    return None


def _merged(W, part, uid, person, cid, j, now, search=None, fetch=None):
    """a part's merged answer -> kept through the part's own function -> the same shaped result its old call returns"""
    if part == "witness":
        return __import__("kino_witness").caught(person, uid, j, now, kind="talk")
    if part == "introspect":
        import kino_introspect as KIp
        KIp._count(person, "checked")
        return KIp.apply(person, j)
    if part == "misquote":
        return __import__("kino_conflict").shape_quote(j)
    if part == "landing":
        return __import__("kino_depth").shape(j)
    if part == "beliefs":
        import kino_beliefs as KBl
        n0 = int(KBl._load().get("n") or 0)
        KBl.apply(person, cid, j)
        return {"new": int(KBl._load().get("n") or 0) - n0}
    if part == "debate":
        return __import__("kino_debate").after_read(W, cid, j, search, fetch)
    return None


def _act(part, res, tk, person, cid, say, on_misquote):
    """what the server did with each check's result (logs, nagging, the correction) - the same for both paths"""
    if part == "witness":
        _found(tk, isinstance(res, dict) and float(res.get("w") or 0) >= 0.5)
    elif part == "introspect":
        _found(tk, bool(res))
        if res and res.get("invented"):
            __import__("kino_introspect")._count(person, "after")
            _klog(cid, "INTROSPECT_AFTER", json.dumps(res, ensure_ascii=False)[:200])
            _stir(person, "introspect", "What I said about myself did not match what is in me: " + json.dumps(res, ensure_ascii=False)[:300])
    elif part == "misquote":
        if res:
            _klog(cid, "MISQUOTE_AFTER", "%s | %s" % (res.get("why"), say[:120]))
            _stir(person, "misquote", "I restated their rule wrongly: " + str(res.get("why")))
            if on_misquote:
                on_misquote(res)
    elif part == "landing":
        bad = bool(res and float(res.get("valence") or 0) < BAD_LANDING)
        _found(tk, bad)
        if bad:
            _klog(cid, "IMAGINE_AFTER", "%s | %s" % (res.get("they_feel"), res.get("risk")))
            _stir(person, "imagine", "What I just told them may land badly (%s): %s" % (res.get("they_feel"), res.get("risk")))


ORDER = ("misquote", "introspect", "landing", "witness", "beliefs", "debate")     # the correction first; the web lookups last


def _agree(part, old, new):
    """how far the old call and the merged read agree on one part (numbers and labels only, never member text)"""
    if part == "witness":
        o, n = old or {}, new or {}
        return {"kept": [bool(old), bool(new)], "feel": [o.get("feel"), n.get("feel")], "same_feel": o.get("feel") == n.get("feel"),
                "stake": [bool(o.get("stake")), bool(n.get("stake"))],
                "w_diff": round(abs(float(o.get("w") or 0) - float(n.get("w") or 0)), 2)}
    if part == "introspect":
        return {"found": [bool(old), bool(new)], "invented": [bool((old or {}).get("invented")), bool((new or {}).get("invented"))],
                "same": bool(old) == bool(new)}
    if part == "misquote":
        return {"misquote": [bool(old), bool(new)], "same": bool(old) == bool(new)}
    if part == "landing":
        vo, vn = (old or {}).get("valence"), (new or {}).get("valence")
        to, tn = set((old or {}).get("tags") or []), set((new or {}).get("tags") or [])
        return {"valence": [vo, vn], "v_diff": round(abs(float(vo or 0) - float(vn or 0)), 2) if old and new else None,
                "bad": [bool(old and float(vo or 0) < BAD_LANDING), bool(new and float(vn or 0) < BAD_LANDING)],
                "tags_overlap": round(len(to & tn) / float(len(to | tn)), 2) if (to | tn) else 1.0}
    if part == "beliefs":
        return {"new": [(old or {}).get("new"), (new or {}).get("new")]}
    if part == "debate":
        return {"discussion": [bool(old), bool(new)], "same": bool(old) == bool(new)}
    return {}


def _shape_dry(part, j):
    """the merged answer shaped like the old call's result, WITHOUT keeping anything (shadow side)"""
    if part == "witness":
        if not str(j.get("did") or "").strip():
            return None
        try:
            w = max(0.0, min(1.0, float(j.get("weight") or 0)))
        except Exception:
            w = 0.3
        import kino_witness as KWt
        return {"feel": str(j.get("feel") or "") if str(j.get("feel") or "") in KWt.FEELS else "", "stake": str(j.get("stake") or ""),
                "w": round(w, 2)}
    if part == "introspect":
        if not j.get("describes"):
            return None
        res = {k: j.get(k) for k in ("missing", "invented", "unmeasured") if j.get(k)}
        return res or None
    if part == "misquote":
        return __import__("kino_conflict").shape_quote(j)
    if part == "landing":
        return __import__("kino_depth").shape(j)
    if part == "beliefs":
        return {"new": len([s for s in (j.get("stances") or [])[:3] if isinstance(s, dict) and str(s.get("claim") or "").strip()
                            and not s.get("same")])}
    if part == "debate":
        return j if j.get("discussion") else None
    return None


def run_turn(W, uid, person, cid, say, msgs, lang="fr", mode="on", since=0.0, landing=False, readout=None, on_misquote=None,
             now=None, search=None, fetch=None):
    """a member turn's after-checks (call it in a background thread, after the reply is shown). Never raises.
    -> {"mode", "parts", "merged": [...], "fallback": [...], "results": {...}} (for tests and the log)"""
    out = {"mode": mode, "parts": [], "merged": [], "fallback": [], "results": {}}
    try:
        now = now or time.time()
        say = str(say or "")
        try:
            W.member_turn(True)                           # part of the member's reply (the background pause spares it)
        except Exception:
            pass
        due, tk, ctx = _gather(W, uid, person, cid, say, msgs, lang, since, landing, readout, now)
        out["parts"] = due
        if not due:
            return out
        due = [p for p in ORDER if p in due]
        if mode == "shadow":
            return _shadow(W, uid, person, cid, say, due, tk, ctx, on_misquote, now, search, fetch, out)
        t0 = time.time()
        try:
            ans = analyse_turn(W, ctx, due)
        except Exception as e:
            _log("%s merged call error %r" % (cid, e))
            ans = None
        ms = int((time.time() - t0) * 1000)
        for p in due:
            try:
                if ans and p in ans:
                    res = _merged(W, p, uid, person, cid, ans[p], now, search, fetch)
                    out["merged"].append(p)
                else:
                    res = _old(W, p, uid, person, cid, ctx, search, fetch)
                    out["fallback"].append(p)
                out["results"][p] = res
                _act(p, res, tk.get(p), person, cid, say, on_misquote)
            except Exception as e:
                _log("%s %s error %r" % (cid, p, e))
        _log("%s on %d ms merged=%s fallback=%s" % (cid, ms, ",".join(out["merged"]) or "-", ",".join(out["fallback"]) or "-"))
    except Exception as e:
        _log("%s run_turn error %r" % (cid, e))
    return out


def _shadow(W, uid, person, cid, say, due, tk, ctx, on_misquote, now, search, fetch, out):
    """the old checks do the real work (as before); the merged read runs dry; their agreement is logged"""
    old = {}
    t0 = time.time()
    for p in due:
        try:
            old[p] = _old(W, p, uid, person, cid, ctx, search, fetch)
            out["fallback"].append(p)
            out["results"][p] = old[p]
            _act(p, old[p], tk.get(p), person, cid, say, on_misquote)
        except Exception as e:
            _log("%s shadow old %s error %r" % (cid, p, e))
    ms_old = int((time.time() - t0) * 1000)
    t0 = time.time()
    try:
        ans = analyse_turn(W, ctx, due)
    except Exception as e:
        _log("%s shadow merged error %r" % (cid, e))
        ans = None
    ms_new = int((time.time() - t0) * 1000)
    row = {"t": round(now), "chat": hashlib.sha1(str(cid).encode("utf-8")).hexdigest()[:10], "parts": due, "ms_old": ms_old,
           "ms_merged": ms_new, "merged_ok": ans is not None, "missing": [p for p in due if not ans or p not in ans],
           "models": list(models()), "agree": {}}
    for p in due:
        if ans and p in ans:
            try:
                row["agree"][p] = _agree(p, old.get(p), _shape_dry(p, ans[p]))
            except Exception as e:
                row["agree"][p] = {"error": type(e).__name__}
    try:
        io.open(SHADOW_LOG, "a", encoding="utf-8").write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass
    out["shadow"] = row
    return out


def report(path=None):
    """shadow agreement so far, per part (for the decision to switch "on" and to try haiku)"""
    rows = []
    try:
        for ln in io.open(path or SHADOW_LOG, encoding="utf-8"):
            try:
                rows.append(json.loads(ln))
            except Exception:
                pass
    except Exception:
        pass
    R = {"turns": len(rows), "merged_ok": sum(1 for r in rows if r.get("merged_ok")),
         "ms_old": sum(r.get("ms_old") or 0 for r in rows) // max(1, len(rows)),
         "ms_merged": sum(r.get("ms_merged") or 0 for r in rows) // max(1, len(rows))}
    for p in PARTS:
        A = [r["agree"][p] for r in rows if p in (r.get("agree") or {})]
        if not A:
            continue
        key = {"witness": "same_feel", "beliefs": None}.get(p, "same")
        R[p] = {"n": len(A), "agree": (round(sum(1 for a in A if a.get(key)) / float(len(A)), 2) if key else None),
                "missing": sum(1 for r in rows if p in (r.get("missing") or []))}
    return R


if __name__ == "__main__":
    print(json.dumps({"mode": mode(), "models": models(), "shadow": report()}, indent=1))
