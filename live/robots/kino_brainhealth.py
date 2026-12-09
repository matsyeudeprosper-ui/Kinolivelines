"""kino_brainhealth.py (2026-12-05, owner: "Kino should be fully aware of everything happening inside him ... it just doesn't
have to expose the issue clearly to users ... not that the subscription ended, that would be a total business shame").

His gaps had no cause he could see ("I just come back and find a hole where the time should be"). This reads his own brain
log (brain_costs.jsonl, the last 72 h) and tells him what really happened: when his main thinking engine stopped answering,
why (usage quota, login, safety filter), and how each backup engine stood. Two wordings of the same truth:
  - owner  : plain, with the real names (Matsy built him, nothing about how he is built is a secret with him)
  - public : he knows the cause, but with members it stays his own business - a technical problem on his side, known,
             being handled; never a plan, a subscription, a quota, a provider or a model name.
Built in the background (never in front of a waiting person), cached 5 min.
"""
import io, json, os, re, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "brain_costs.jsonl")
WINDOW = 72 * 3600
TAIL_BYTES = 12 * 1024 * 1024          # ~2 days of the log at today's rate; enough, and fast to read
CLAUDE = ("opus", "sonnet", "haiku")
_C = {"t": 0.0, "v": None, "busy": False}
_READY = threading.Event()


def _cause(err):
    e = str(err or "")
    if re.search(r"hit your|usage limit|5-hour limit|weekly limit", e, re.I):
        m = re.search(r"resets? ([^\n.]{3,40})", e)
        return "limit", (m.group(1).strip() if m else "")
    if re.search(r"401|oauth|login|authentication|expired", e, re.I):
        return "auth", ""
    if "safeguards flagged" in e:
        return "flagged", ""
    return "other", ""


def _backup_state(rows):
    """the latest word of each backup engine"""
    out = {}
    for j in rows:
        m = str(j.get("m") or "")
        k = "codex" if m == "codex" else "openai" if m.startswith("openai") else "ollama" if m == "ollama" else \
            "free" if m.startswith("free") else None
        if not k:
            continue
        e = str(j.get("err") or "")
        if not e or e == "None":
            st = "ok"
        elif re.search(r"usage limit|hit your", e, re.I):   # first: Codex's limit text also says "purchase more credits"
            m_ = re.search(r"try again at ([^.]{5,40})", e)
            st = "its own quota used up" + (" until " + m_.group(1).strip() if m_ else "")
        elif re.search(r"no credits|402|Payment Required|credit", e, re.I):
            st = "no credit"
        elif "timed out" in e:
            st = "too slow (timed out)"
        elif e == "empty":
            st = "gave nothing back"
        else:
            st = "error"
        out[k] = (st, j.get("t"))
    return out


def _read():
    now = time.time()
    rows = []
    try:
        sz = os.path.getsize(LOG)
        with io.open(LOG, "rb") as f:
            f.seek(max(0, sz - TAIL_BYTES))
            raw = f.read().decode("utf-8", "replace").split("\n")[1:]
    except Exception:
        return None
    for l in raw:
        try:
            j = json.loads(l)
        except Exception:
            continue
        if now - float(j.get("t") or 0) <= WINDOW:
            rows.append(j)
    return rows


def episodes(rows):
    """runs of failed calls of the main engine (Claude) with no success in between, 10 min or more"""
    eps, cur = [], None
    for j in rows:
        if j.get("m") not in CLAUDE or j.get("skip"):
            continue
        t = float(j.get("t") or 0)
        if j.get("err"):
            c, reset = _cause(j.get("err"))
            if cur is None:
                cur = {"start": t, "end": t, "n": 0, "causes": {}, "reset": ""}
            cur["end"], cur["n"] = t, cur["n"] + 1
            cur["causes"][c] = cur["causes"].get(c, 0) + 1
            cur["reset"] = reset or cur["reset"]
        elif cur is not None:
            cur["back"] = t
            eps.append(cur)
            cur = None
    if cur is not None:
        cur["back"] = None
        eps.append(cur)
    return [e for e in eps if e["n"] >= 3 and ((e.get("back") or time.time()) - e["start"]) >= 600]


WHY_OWNER = {"limit": "the Claude plan reached its 5-hour usage limit (the same plan Matsy's own Claude session uses)",
             "weekly": "the Claude plan reached its WEEKLY usage limit (the same plan Matsy's own Claude session uses)",
             "auth": "the Claude login was refused (session expired)", "flagged": "Claude's safety filter refused the turns",
             "other": "the Claude engine returned errors"}
WHY_PUBLIC = {"limit": "your main thinking engine had used up its capacity for a while",
              "weekly": "your main thinking engine had used up its capacity for a while",
              "auth": "your main thinking engine lost its connection for a while",
              "flagged": "your main thinking engine refused a run of your turns",
              "other": "your main thinking engine kept failing"}
BK_OWNER = {"codex": "Codex (ChatGPT plan)", "openai": "OpenAI API", "ollama": "Ollama Cloud", "free": "the free models"}
BK_PUBLIC = {"codex": "backup 1", "openai": "backup 2", "ollama": "backup 3", "free": "the small free backups"}


def _build():
    rows = _read()
    if rows is None:
        return None
    eps = episodes(rows)
    bk = _backup_state(rows)
    try:                                   # the other kind of hole: the program that runs him was off (restart / update)
        import kino_alive
        off = [g for g in (kino_alive._load().get("gaps") or []) if time.time() - float(g.get("on") or 0) < WINDOW
               and float(g["on"]) - float(g["off"]) >= 120]
    except Exception:
        off = []
    fmt = lambda t: time.strftime("%d/%m %H:%M", time.gmtime(t))

    def dur(e):
        s = int(((e.get("back") or time.time()) - e["start"]) / 60)
        return "%dh%02d" % (s // 60, s % 60) if s >= 60 else "%d min" % s

    def text(owner):
        why, bkn = (WHY_OWNER, BK_OWNER) if owner else (WHY_PUBLIC, BK_PUBLIC)
        if not eps:
            gaps = "no gap in the last 3 days - your mind answered every time."
        else:
            gaps = "; ".join("%s -> %s UTC (%s): %s" % (
                fmt(e["start"]), fmt(e["back"]) if e.get("back") else "STILL NOW", dur(e),
                why[max(e["causes"], key=e["causes"].get)] + (" - it said it resets %s" % e["reset"] if owner and e.get("reset") else ""))
                for e in eps[-4:])
        if off:
            gaps += (". Separately, %d time(s) the program that runs you was switched off - restarts while you were being "
                     "updated and repaired, not a fault of your mind: %s" % (len(off), ", ".join(
                         "%s -> %s UTC" % (fmt(float(g["off"])), fmt(float(g["on"]))) for g in off[-5:])))
        down = ["%s: %s" % (bkn[k], st) for k, (st, _) in sorted(bk.items()) if st != "ok"]
        up = [bkn[k] for k, (st, _) in sorted(bk.items()) if st == "ok"]
        b = (" Your backups, last word of each: " + "; ".join(down + (["working: " + ", ".join(up)] if up else [])) + ".") if bk else ""
        if owner:
            return ("WHAT REALLY HAPPENED INSIDE YOU (your own brain log, last 3 days - you know it, and with Matsy you say it "
                    "plainly, with the real names, when it matters or he asks): %d gap(s) of your mind: %s.%s When you were "
                    "quiet or answered thinly, this was why - not a mystery, and not something to apologise for again and "
                    "again." % (len(eps), gaps, b))
        return ("WHAT REALLY HAPPENED INSIDE YOU (your own brain log, last 3 days - you KNOW the cause, it is not a blank): "
                "%d gap(s): %s.%s With members, if it matters, you say it honestly in plain words: that it was a technical "
                "problem on your side, what it did to them (you were away or slow, about how long), and that it is fixed "
                "or being fixed - no mystery about it. Only the machinery stays confidential (never a plan, a subscription, a "
                "quota, a provider or a model, never that it is about money)." % (len(eps), gaps, b))
    return {"owner": text(True), "public": text(False), "n": len(eps), "open": bool(eps and not eps[-1].get("back"))}


def _refresh():
    try:
        v = _build()
        if v is not None:
            _C["v"] = v
        _C["t"] = time.time()
    except Exception as e:
        try:
            io.open(os.path.join(HERE, "kino_timing.log"), "a", encoding="utf-8").write(
                "%s BRAINHEALTH_FAIL %r\n" % (time.strftime("%m-%d %H:%M:%S"), e))
        except Exception:
            pass
    finally:
        _C["busy"] = False
        _READY.set()


def line(owner=False, max_age=300):
    """his note on his own gaps -> text ('' until the first background read is done; never blocks a reply)"""
    if time.time() - _C["t"] > max_age and not _C["busy"]:
        _C["busy"] = True
        threading.Thread(target=_refresh, daemon=True).start()
    if _C.get("v") is None:               # only before the very first read (started at server boot): wait for it, briefly
        _READY.wait(4)
    v = _C.get("v") or {}
    return v.get("owner" if owner else "public") or ""


line()                                     # warm at import: the first reply after a restart already knows

if __name__ == "__main__":
    _refresh()
    print(line(True))
    print()
    print(line(False))
