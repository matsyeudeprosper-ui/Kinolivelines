"""kino_partner_leads.py (2026-12-19) - leads found by the owner's other assistants, read as ONE more source of Kino's hunt.

  where : the private KinoLab-Bridge repo (local checkout), radar/qualified-leads.json (Dot, hourly, "verified") and
          radar/leads-muse.json (Muse, every 15 min, candidates). Each radar writes only its own file; this module only
          reads them (git pull --ff-only) and writes ONE file of its own back: radar/kino-verdicts.json.
  judge : every lead - Dot's too - goes through Kino's own full judgement (kino_demand.hunt, tag "radar"): cheap read,
          careful read (intent, asks, can_pay, budget), context check, class. Deduplicated by the original post URL
          (Bluesky links become the at:// id the stream and the search use), across both files and against everything
          the hunt has already seen.
  send  : NONE. A radar lead is judged, classed and counted; it never reaches his agenda while RADAR_OUTREACH is False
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
PUSH_EVERY_S = 3600
_DID = {}


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _git(*a, timeout=60):
    return subprocess.run(["git", "-C", BRIDGE] + list(a), capture_output=True, text=True, timeout=timeout)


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
    url, where, handle = norm_url(url0, get)
    author = str(x.get("requester") or x.get("author") or "")
    contact = str(x.get("permitted_contact") or x.get("contact") or "")
    email = contact if re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", contact) else ""
    ch = {"bluesky": "bsky_reply", "mastodon": "fedi_reply"}.get(where, "email" if email else "")
    who = ("@" + handle) if handle else (author if author.startswith("@") else ("@" + author if author else ""))
    p = {"src": "radar_" + by, "where": where, "who": who, "name": "", "text": str(text)[:2000], "url": url,
         "posted": _ts(x.get("published_at") or x.get("posted")) or _ts(x.get("verified_at") or x.get("found")) or time.time(),
         "replies": 0, "q": "radar:" + by, "channel": ch, "lang": str(x.get("lang") or "")[:5], "radar_by": [by],
         "radar_url": str(url0)}
    if email:
        p["contact"] = email
    if str(x.get("priority") or "").upper() == "STILL_OPEN" or x.get("open_evidence"):
        p["open_board"] = True                     # a radar that checked it is still open: kept up to 3 days
    return p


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
            else:
                out[p["url"]] = p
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


def round_(now=None):
    """pull, read both radars, judge the new ones through his hunt (no outreach), write his verdicts back"""
    import kino_demand as KD
    now = now or time.time()
    pull()
    posts = read()
    R = {"radar_posts": len(posts)}
    if posts:
        R = KD.hunt(now=now, readers=[(lambda: list(posts), {"platform": "radar", "lang": "", "q": "radar"})], tag="radar")
        _log("ROUND %d radar leads (dot %d, muse %d) -> new %s, classes %s" % (
            len(posts), sum("dot" in p["radar_by"] for p in posts), sum("muse" in p["radar_by"] for p in posts),
            R.get("new"), R.get("classes")))
    try:
        push_verdicts(KD._j().get("leads") or {}, now)
    except Exception as e:
        _log("verdicts: %s" % str(e)[:150])
    _save(last=now, last_n=len(posts))
    return R
