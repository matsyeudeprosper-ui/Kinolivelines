"""kino_partner_leads.py (2026-12-19) - leads found by the owner's other assistants, read as ONE more source of Kino's hunt.

  where : the private KinoLab-Bridge repo (local checkout), radar/qualified-leads.json (Dot, hourly, "verified") and
          radar/leads-muse.json (Muse, every 15 min, candidates). Each radar writes only its own file; this module only
          reads them (git pull --ff-only) and writes ONE file of its own back: radar/kino-verdicts.json.
  judge : every lead - Dot's too - goes through Kino's own full judgement (kino_demand.hunt, tag "radar"): cheap read,
          careful read (intent, asks, can_pay, budget), context check, class. Deduplicated by the original post URL
          (Bluesky links become the at:// id the stream and the search use), across both files and against everything
          the hunt has already seen.
  source: 12-19 (owner) every lead is first checked AT ITS SOURCE by kino_source_check (any public site, robots.txt obeyed,
          no login): request, date, still open, contact way. Unreadable = never verified (uncertain, retried 3x / 6 h).
          The radars' own evidence is kept as written (radar_evidence), apart from his check (source_check).
  send  : NONE from here. A radar lead is judged, classed and counted; a confirmed hot one reaches his agenda only through
          kino_contact_find.release (a door he verified himself, 5/day, never a job board's client off the board)
          (kino_demand) - owner/Dot 12-19: "No outreach".
"""
import json
import os
import re
import subprocess
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
BRIDGE = os.environ.get("KINO_BRIDGE", "C:/Projects/KinoLab-Bridge")
FILES = (("dot", "radar/qualified-leads.json"), ("muse", "radar/leads-muse.json"))
VERDICTS = "radar/kino-verdicts.json"
STATE = os.path.join(HERE, "kino_partner_leads.json")        # last pull, last verdicts push, counts
LOG = os.path.join(HERE, "kino_partner_leads.log")
FOUND = os.path.join(HERE, "kino_match_found_leads.json")      # customers teammates found FOR providers (kino_match.found_lead); tests point it at a temp file
PUSH_EVERY_S = 3600
_DID = {}


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _git(*a, timeout=60):
    # explicit identity: the Bridge clone has none, and a commit without one fails (12-19: verdicts never left the machine)
    try:                                  # 12-23 (owner pt 8): the one Bridge git lock shared with every writer
        import kino_coordination as KCo
        lk = KCo._gitlock(BRIDGE)
    except Exception:
        import threading
        lk = threading.RLock()
    with lk:
        return _git_run(*a, timeout=timeout)


def _git_run(*a, timeout=60):
    return subprocess.run(["git", "-C", BRIDGE, "-c", "user.name=Kino", "-c", "user.email=matsyeudeprosper@gmail.com"] + list(a),
                          capture_output=True, text=True, timeout=timeout,
                          **({"creationflags": 0x08000000, "stdin": subprocess.DEVNULL} if os.name == "nt" else {}))  # 12-23: no console under pythonw (see kino_coordination.NO_WINDOW)


def pull():
    try:
        r = _git("pull", "-q", "--ff-only")
        if r.returncode:
            _log("pull failed: %s" % (r.stderr or r.stdout)[:200])
        return r.returncode == 0
    except Exception as e:
        _log("pull failed: %s" % str(e)[:200])
        return False


def _ts(s):
    if not s:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    try:
        import datetime
        return datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def _did(handle, get=None):
    if handle.startswith("did:"):
        return handle
    if handle not in _DID:
        try:
            import kino_demand as KD
            _DID[handle] = (get or KD._get)("https://public.api.bsky.app/xrpc/com.atproto.identity.resolveHandle?handle="
                                             + urllib.parse.quote(handle)).get("did")
        except Exception:
            _DID[handle] = None
    return _DID[handle]


def norm_url(u, get=None):
    """the original post's id, the way the stream and the search store it -> (url, where, handle)"""
    u = str(u or "").strip()
    m = re.match(r"https?://(?:www\.)?bsky\.app/profile/([^/]+)/post/([A-Za-z0-9]+)", u)
    if m:
        d = _did(m.group(1), get)
        return ("at://%s/app.bsky.feed.post/%s" % (d, m.group(2)) if d else u), "bluesky", m.group(1)
    if u.startswith("at://"):
        return u, "bluesky", ""
    u = u.split("#")[0]
    if re.match(r"https?://[^/]+/@[^/]+/\d+$", u):
        return u, "mastodon", ""
    if re.match(r"https?://community\.n8n\.io/t/", u):
        return u, "n8n", ""
    return u.rstrip("/"), "web", ""


def _items(by, raw):
    if isinstance(raw, dict):
        raw = raw.get("leads") or raw.get("items") or []
    return [x for x in raw or [] if isinstance(x, dict)]


def to_post(by, x, get=None):
    """one radar entry (Dot's or Muse's field names) -> a hunt post, or None. Text is copied as the radar wrote it."""
    url0 = x.get("source_url") or x.get("url")
    text = x.get("exact_request") or x.get("text")
    if not url0 or not str(text or "").strip():
        return None
    try:                                                   # 12-25: a blocked source (AlloVoisins, Leboncoin) never enters
        import kino_match as _KM
        if _KM.source_blocked({"url": url0, "source_url": x.get("source_url")}):
            return None
    except ImportError:
        pass
    url, where, handle = norm_url(url0, get)
    author = str(x.get("requester") or x.get("author") or "")
    contact = str(x.get("permitted_contact") or x.get("contact") or "")
    # 2026-12-22 (owner, StoryFlex: "Muse's verified evidence is still being lost"): the teammate writes the door as a sentence
    # ("email published in the post itself: a@b.com") - the address is taken out of it (format only, never its meaning)
    _em = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", contact)
    email = _em[0] if len(set(_em)) == 1 else ""
    ch = {"bluesky": "bsky_reply", "mastodon": "fedi_reply"}.get(where, "email" if email else "")
    who = ("@" + handle) if handle else (author if author.startswith("@") else ("@" + author if author else ""))
    p = {"src": "radar_" + by, "where": where, "who": who, "name": "", "text": str(text)[:2000], "url": url,
         # 2026-12-22 (owner pt 3): a missing publication time is NEVER replaced by the discovery time - it stays unknown
         "posted": _ts(x.get("published_at") or x.get("posted")),
         "replies": None, "q": "radar:" + by, "channel": ch, "lang": str(x.get("lang") or "")[:5], "radar_by": [by],
         "radar_url": str(url0)}
    if email:
        p["contact"] = email
    # 12-19 (owner): "preserve the evidence supplied by Dot and Muse" - kept as they wrote it, apart from Kino's own check
    p["radar_evidence"] = {by: {k: (v if isinstance(v, (int, float, bool)) or v is None else str(v)[:600])
                                for k, v in x.items() if k not in ("exact_request", "text")}}
    p["claimed_date"] = str(x.get("published_at") or x.get("posted") or "")[:40]
    p["claimed_contact"] = contact[:200]
    try:
        n = x.get("comment_count") if x.get("comment_count") is not None else x.get("comments")
        p["replies"] = int(n) if n is not None and str(n).strip() != "" else None    # 12-22 (owner): unknown is not zero
    except Exception:
        p["replies"] = None
    closed = x.get("closed") is True or str(x.get("priority") or "").upper() == "CLOSED"
    if not closed and (str(x.get("priority") or "").upper() == "STILL_OPEN" or x.get("open_evidence")):
        p["open_board"] = True                     # a radar that checked it is still open: kept up to 3 days
        p["open_checked_at"] = _ts(x.get("verified_at"))    # WHEN it was seen open (few answers alone prove nothing)
    if closed:
        p["closed_claim"] = True
    p["radar_fp"] = fingerprint(x)
    return p


def fingerprint(x):
    """2026-12-22 (owner pt 2): the teammate's evidence for one lead, as a short hash - a re-verification, a new count of
    comments, a contact found, closed/open - changes it even when the URL is the same"""
    import hashlib
    return hashlib.sha1(json.dumps({k: v for k, v in x.items() if k not in ("age_minutes_at_verification",)},
                                   sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def read(get=None):
    """both files -> hunt posts, deduplicated by the original post URL (Dot first; a lead both found keeps both names)"""
    out = {}
    for by, rel in FILES:
        path = os.path.join(BRIDGE, rel)
        try:
            raw = json.load(open(path, encoding="utf-8"))
        except Exception as e:
            if os.path.exists(path):
                _log("read %s failed: %s" % (rel, str(e)[:120]))
            continue
        for x in _items(by, raw):
            p = to_post(by, x, get)
            if not p:
                continue
            if p["url"] in out:
                out[p["url"]]["radar_by"] = sorted(set(out[p["url"]]["radar_by"] + [by]))
                out[p["url"]]["radar_evidence"].update(p["radar_evidence"])
            else:
                out[p["url"]] = p
    # 2026-12-22 night (owner: the research loop both ways): customers Muse / Dot found FOR a provider, read back by his
    # matchmaking from their answers - the same intake and the same checks as their radar files
    try:
        for x in json.load(open(FOUND, encoding="utf-8")).get("leads") or []:
            by = x.get("by") if x.get("by") in ("muse", "dot") else "muse"
            p = to_post(by, x, get)
            if p and p["url"] not in out:
                p["for_provider"] = x.get("for_provider") or ""
                out[p["url"]] = p
    except FileNotFoundError:
        pass
    except Exception as e:
        _log("read found leads failed: %s" % str(e)[:120])
    return list(out.values())


def verdicts(leads):
    """Kino's class for every radar lead he judged -> list for radar/kino-verdicts.json (no text, no names)"""
    out = []
    for u, r in leads.items():
        if r.get("via") != "radar":
            continue
        out.append({"url": r.get("radar_url") or u, "found_by": r.get("radar_by") or [], "kino_class": r.get("klass") or
                    ("not a request (cheap read)" if r.get("scan") and not r.get("level") else "pending"),
                    "why": str(r.get("klass_why") or r.get("why") or "")[:160], "intent": r.get("intent"),
                    "source": {k: (r.get("source_check") or {}).get(k) for k in ("status", "found", "published", "still_open",
                                                                                   "contact_method", "contact_ok")},
                    "reach": (r.get("reach") or {}).get("state"),
                    "judged_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(float(r.get("found") or 0)))})
    return sorted(out, key=lambda v: v["judged_at"])


def push_verdicts(leads, now=None):
    now = now or time.time()
    st = _state()
    v = verdicts(leads)
    body = json.dumps({"schema_version": 1, "written_by": "kino", "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
                       "note": "Kino's own judgement of each radar lead. Read-only for the radars.", "verdicts": v[-500:]},
                      ensure_ascii=False, indent=1)
    sig = str(hash(json.dumps(v, sort_keys=True)))
    if not v or sig == st.get("sig") or now - float(st.get("pushed") or 0) < PUSH_EVERY_S:
        return False
    path = os.path.join(BRIDGE, VERDICTS)
    try:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(body)
        _git("add", "--", VERDICTS)
        r = _git("commit", "-q", "-m", "radar: Kino verdicts (%d)" % len(v), "--", VERDICTS)
        if r.returncode and "nothing" not in (r.stdout + r.stderr):
            _log("verdicts commit failed: %s" % (r.stderr or r.stdout)[:200])
            return False
        if r.returncode == 0:
            pr = _git("push", "-q", timeout=120)
            if pr.returncode:
                _log("verdicts push failed: %s" % (pr.stderr or "")[:200])
                return False
        _save(sig=sig, pushed=now)
        return True
    except Exception as e:
        _log("verdicts failed: %s" % str(e)[:200])
        return False


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except Exception:
        return {}


def _save(**kw):
    st = _state()
    st.update(kw)
    tmp = STATE + ".tmp"
    json.dump(st, open(tmp, "w", encoding="utf-8"))
    os.replace(tmp, STATE)


CHECK_MAX = 12                   # pages checked at their source per round (one site is read at most every few seconds)
RECHECK_S = 6 * 3600             # a source that could not be read is tried again after this, at most RECHECK_TRIES times
RECHECK_TRIES = 3


def _due(p, led, now):
    """a radar lead not judged yet, or one whose source could not be read and may be tried again"""
    r = led.get(p["url"])
    if not r:
        return True
    sc = r.get("source_check") or {}
    if sc.get("status") == "unread":
        return True                                  # 12-19: his reading was refused (hour full of people's work) - next round
    if sc.get("status") in ("blocked", "error") and r.get("klass") == "uncertain":
        import kino_source_check as SC               # 12-22 (owner): a teammate who re-checked a page he cannot open -> at once
        for ev in (p.get("radar_evidence") or {}).values():
            t = SC._ts((ev or {}).get("verified_at")) if isinstance(ev, dict) else None
            if t and t > float(sc.get("at") or 0) and now - t <= SC.TEAM_FRESH_S:
                return True
    if reverified(p, r, now):
        return True
    return (sc.get("status") in ("blocked", "error", "unread") and int(sc.get("tries") or 1) < RECHECK_TRIES
            and now - float(sc.get("at") or 0) > RECHECK_S)


REJUDGE_S = 6 * 3600             # 12-22: a teammate's new evidence on a lead already judged is read again within this window


def reverified(p, r, now):
    """2026-12-22 (owner pt 2: "when Muse reverifies an existing request, changes its availability or supplies missing
    information, Kino should reconsider it promptly without creating a duplicate lead"): the same URL, judged before, whose
    teammate evidence changed (fingerprint) AND was verified after his judgement -> judged again, in place. Never a lead
    already handed to his agenda (that one moves on through the agenda), never a re-run on old evidence."""
    if not r or r.get("released") or r.get("opp") or not p.get("radar_fp") or p.get("radar_fp") == r.get("radar_fp"):
        return False
    import kino_source_check as SC
    for ev in (p.get("radar_evidence") or {}).values():
        if not isinstance(ev, dict):
            continue
        t = max(SC._ts(ev.get("verified_at")) or 0, SC._ts(ev.get("contact_verified_at")) or 0)
        # a lead judged before fingerprints existed (no radar_fp) never had its teammate's evidence weighed: once, if recent
        if t and (t > float(r.get("found") or 0) or not r.get("radar_fp")) and now - t <= REJUDGE_S:
            return True
    return False


def _settle(settled, now, store=None):
    """leads his source check closed without a judgement (not readable / removed / not on the page) -> the ONE ledger"""
    import kino_demand as KD

    def f(d):
        for p, kl, why, sc in settled:
            old = (d["leads"].get(p["url"]) or {}).get("source_check") or {}
            sc["tries"] = int(old.get("tries") or 0) + (sc.get("status") != "unread")   # a refusal is not the source's fault
            prev = d["leads"].get(p["url"]) or {}
            d["leads"][p["url"]] = {"url": p["url"], "src": p["src"], "where": p["where"], "who": p.get("who"), "q": p.get("q"),
                                    "text": str(p.get("text") or "")[:600], "posted": p.get("posted"), "found": now, "via": "radar",
                                    "lang": p.get("lang") or "", "radar_by": p["radar_by"], "radar_url": p.get("radar_url"),
                                    "radar_evidence": p.get("radar_evidence") or {}, "source_check": sc, "klass": kl,
                                    "klass_why": why, "qualified": False, "radar_fp": p.get("radar_fp"),
                                    "replies": p.get("replies"), "open_board": bool(p.get("open_board")),
                                    "first_found": prev.get("first_found") or prev.get("found") or now}
            for k in ("intermediary", "partner_notes", "rejudged"):
                if prev.get(k) is not None:
                    d["leads"][p["url"]][k] = prev[k]
            if sc.get("status") not in ("blocked", "error", "unread") or sc["tries"] >= RECHECK_TRIES:
                d["seen"][p["url"]] = now                  # settled for good; an unreadable one waits for its retry
    KD._mut(f, store)


def _context(p):
    """what the hunt's context check reads: the platform's own context where there is one + the source page he fetched"""
    import kino_demand as KD
    base = KD.context_of(p) if p.get("where") in ("bluesky", "mastodon", "n8n") else None
    sc = p.get("_ctx")
    if isinstance(base, dict) and isinstance(sc, dict):
        base.update(page=sc.get("page"), source_check=sc.get("source_check"))
        return base
    return base if isinstance(base, dict) else sc


def round_(now=None, brain=None, opener=None, store=None):
    """pull, read both radars, check each new lead AT ITS SOURCE, judge the readable ones through his hunt (no outreach),
    write his verdicts back"""
    import kino_demand as KD
    import kino_source_check as SC
    now = now or time.time()
    pull()
    posts = read()
    led = KD._j(store).get("leads") or {}
    # 2026-12-22 (gate audit): the newest original post first, so a fresh lead never waits behind older ones (undated last)
    due = sorted([p for p in posts if _due(p, led, now)], key=lambda p: -float(p.get("posted") or 0))[:CHECK_MAX]
    R = {"radar_posts": len(posts), "due": len(due)}
    if due:
        ready, settled = SC.check(due, brain=brain, opener=opener, now=now)
        if settled:
            _settle(settled, now, store)
        for p in ready:                                    # a re-check may run the hunt again for this url
            if p["url"] in (KD._j(store).get("seen") or {}):
                KD._mut(lambda d, u=p["url"]: d["seen"].pop(u, None), store)
        R["source"] = {"read": len(ready), "settled": [k for _, k, _, _ in settled]}
        if ready:
            # 12-22 (owner pt 5): a hot / warm one is judged even while Claude rests (free backups, small daily allowance)
            _urg = any((KD._fresh_label(p, now) or ("",))[0] in ("hot", "warm") for p in ready)
            try:
                import robot_warm as _RWu
                _RWu.lead_urgent(_urg)
            except Exception:
                _RWu = None
            try:
                R.update(KD.hunt(now=now, readers=[(lambda: list(ready), {"platform": "radar", "lang": "", "q": "radar"})],
                                 brain=brain, store=store, tag="radar", context=_context))
            finally:
                if _RWu is not None:
                    _RWu.lead_urgent(False)
        _log("ROUND %d radar leads (dot %d, muse %d), %d due -> at source: %d read, settled %s; judged new %s, classes %s" % (
            len(posts), sum("dot" in p["radar_by"] for p in posts), sum("muse" in p["radar_by"] for p in posts), len(due),
            len(ready), R["source"]["settled"], R.get("new"), R.get("classes")))
    try:
        push_verdicts(KD._j(store).get("leads") or {}, now)
    except Exception as e:
        _log("verdicts: %s" % str(e)[:150])
    if store is None and brain is None:
        # 2026-12-22 (owner: "Implement and activate the complete Kino Commercial Matchmaking Engine"): both sides of every
        # market, matched both ways, every round - reloaded here so it runs without a restart
        try:
            import importlib
            import kino_match as KMt
            KMt = importlib.reload(KMt)
            if KMt.loop_alive(now):                          # 12-22 night: its own 24/7 loop runs it (woken by arrivals)
                R["match"] = "own loop"
            else:                                            # recovery: that loop is not beating -> run it here as before
                R["match"] = KMt.round_(now)
            rel = KMt.publish(now=now)
            if rel:
                import kino_coordination as KCo
                KCo.commit_push([rel], "radar: kino matchmaking scoreboard")
        except Exception as e:
            _log("matchmaking: %s" % str(e)[:200])
    _save(last=now, last_n=len(posts))
    return R
