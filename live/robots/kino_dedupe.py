"""kino_dedupe.py - 2026-12-26 (owner-confirmed global acquisition spec, phase 3 pt 1: "Same lead appears via three sources
-> one lead / one person-level contact workflow; all provenance preserved, no duplicate message or sale count, restrictive
provenance is honored").

One request can reach the hunt several times: the Bluesky search and the Jetstream stream, a teammate's radar file, a
cross-post on Mastodon, the same Facebook post under two link shapes. The demand round asks this module, BEFORE any model
reads a post, whether the post is a copy of a request already in his ledger (or earlier in the same round):

  keys(p)     identity keys of a post: its link in every shape we know (Bluesky at:// and bsky.app, Facebook
              permalink/posts/story ids) and a fingerprint of its normalised text
              (case, links, @handles and spacing removed; at least MIN_TOKENS tokens, else no text key). Structure only -
              a hash of the words as written, never a judgement of what they mean.
  Round       one demand round: dup_of(p) -> the url of the first copy (in the ledger or this round) or None;
              commit(recs) registers the kept leads and merges every copy's provenance onto its first copy.

A copy is never judged, never becomes a lead, an opportunity, a match or a message: one lead, one contact workflow.
Its provenance (source, link, how it came, when) is kept on the first copy - and only that: a copy's contact details are
never merged, so a door that a more restrictive source gave cannot be used through the other copy. Copies from a source
that is blocked or registry-only are marked 'restricted' in the provenance, so anyone reading the lead sees it.

Store robots/kino_dedupe.json (keys -> first copy, provenance per first copy), KEEP_S long. Tests pass their own path."""
import hashlib
import os
import re
import time
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_dedupe.json")
KEEP_S = 14 * 86400            # a copy found within two weeks of the first is the same request
MIN_TOKENS = 8                 # shorter texts ("need a plumber asap") are too common to identify one request
PROV_MAX = 12                  # provenance entries kept per lead

_URL = re.compile(r"https?://\S+|www\.\S+")
_HANDLE = re.compile(r"(?<![\w])@[\w.\-]+")
_WORD = re.compile(r"\w+", re.U)
_BSKY_AT = re.compile(r"^at://([^/]+)/app\.bsky\.feed\.post/([\w]+)")
_BSKY_WEB = re.compile(r"bsky\.app/profile/([^/]+)/post/([\w]+)")
_FB = re.compile(r"(?:-post-|/permalink/|/posts/|story_fbid=)(\d{6,})")


def _st():
    return __import__("kino_state")


def text_fp(text):
    """a fingerprint of the words as written (normalised), '' when the text is too short to identify one request"""
    t = unicodedata.normalize("NFKC", str(text or "")).lower()
    t = _HANDLE.sub(" ", _URL.sub(" ", t))
    toks = _WORD.findall(t)
    if len(toks) < MIN_TOKENS:
        return ""
    return hashlib.sha1(" ".join(toks[:80]).encode("utf-8")).hexdigest()[:20]


def url_keys(u):
    u = str(u or "").strip()
    if not u:
        return set()
    out = {"u:" + u}
    m = _BSKY_AT.match(u) or _BSKY_WEB.search(u)
    if m:
        out.add("bsky:%s/%s" % (m.group(1).lower(), m.group(2)))
    m = _FB.search(u)
    if m and ("facebook.com" in u or u.startswith("fb:")):
        out.add("fbpost:" + m.group(1))
    return out


def keys(p):
    p = p or {}
    out = url_keys(p.get("url")) | url_keys(p.get("radar_url"))
    f = text_fp(p.get("text"))
    if f:
        out.add("t:" + f)
    return out


def _restricted(p):
    """the copy's source may not become a contact (registry: read-only, permission not a written yes, revoked, owner block)
    - its provenance says so, and the lead keeps the stricter rule. Unknown / error -> restricted (fail closed)."""
    try:
        import kino_source_registry as SR
        return bool(SR.contact_block(dict(p, research_only=None)) or SR.stopped(p))
    except Exception:
        return True


def prov_of(p, now):
    return {"url": str(p.get("url") or "")[:300], "src": p.get("src") or "", "where": p.get("where") or "",
            "via": p.get("via") or p.get("radar_by") or "", "t": now,
            "restricted": _restricted(p)}


def _fix(d):
    d.setdefault("keys", {})
    d.setdefault("leads", {})
    d.setdefault("stats", {"copies": 0, "leads": 0})
    return d


def load(path=None):
    return _fix(_st().read(path or STORE, default=dict) or {})


class Round:
    """one demand round: a snapshot of the ledger's keys + the keys seen so far this round"""

    def __init__(self, path=None, now=None):
        self.path, self.now = path, now or time.time()
        d = load(path)
        self.K = {k: v for k, v in d["keys"].items() if self.now - float((v or {}).get("t") or 0) < KEEP_S}
        self.mine = {}            # key -> url of the first copy seen this round
        self.copies = []          # (first copy url, provenance of the copy)

    def dup_of(self, p):
        """the url of the first copy of this request (ledger or this round), else None (and this post becomes a first copy)"""
        u = p.get("url")
        ks = keys(p)
        for k in sorted(ks):
            first = (self.K.get(k) or {}).get("lead") or self.mine.get(k)
            if first and first != u:
                self.copies.append((first, prov_of(p, self.now)))
                return first
        for k in ks:
            self.mine.setdefault(k, u)
        return None

    def commit(self, recs, leads=None):
        """register the kept leads' keys; merge each copy's provenance onto its first copy -> {first url: provenance list}.
        `leads` (the demand store's leads, optional) gets the provenance written on the lead record itself."""
        now, kept = self.now, dict(recs or {})
        out = {}

        def f(d):
            _fix(d)
            for u, rec in kept.items():
                for k in keys(rec):
                    if k not in d["keys"] or now - float(d["keys"][k].get("t") or 0) >= KEEP_S:
                        d["keys"][k] = {"lead": u, "t": now}
                if u not in d["leads"]:
                    d["leads"][u] = {"t": now, "prov": [prov_of(rec, now)]}
                    d["stats"]["leads"] = int(d["stats"].get("leads", 0)) + 1
            for first, pv in self.copies:
                L = d["leads"].get(first)
                if L is None:
                    continue                                # its first copy was not kept this round: both come again
                if any(x.get("url") == pv["url"] for x in L["prov"]):
                    continue
                L["prov"] = (L["prov"] + [pv])[-PROV_MAX:]
                L["copies"] = int(L.get("copies", 0)) + 1
                L["last_copy"] = now
                d["stats"]["copies"] = int(d["stats"].get("copies", 0)) + 1
                out[first] = L["prov"]
            d["keys"] = {k: v for k, v in d["keys"].items() if now - float(v.get("t") or 0) < KEEP_S}
            live = set(v["lead"] for v in d["keys"].values())
            d["leads"] = {u: v for u, v in d["leads"].items() if u in live or now - float(v.get("t") or 0) < KEEP_S}
        _st().update(self.path or STORE, f, default=dict)
        if leads is not None:
            for u, pv in out.items():
                if u in leads:
                    leads[u]["provenance"] = pv
                    leads[u]["sources"] = sorted(set(x.get("where") or "?" for x in pv))
        return out


def summary(path=None, now=None, days=7):
    """report: leads with more than one source, copies merged, which source pairs overlap (counts only, no links)"""
    now = now or time.time()
    d = load(path)
    multi, pairs, restricted = 0, {}, 0
    for v in d["leads"].values():
        if now - float(v.get("last_copy") or v.get("t") or 0) > days * 86400:
            continue
        src = sorted(set(x.get("where") or "?" for x in v.get("prov") or []))
        if len(v.get("prov") or []) > 1:
            multi += 1
            k = "+".join(src)
            pairs[k] = pairs.get(k, 0) + 1
        restricted += 1 if any(x.get("restricted") for x in v.get("prov") or []) else 0
    return {"leads_indexed": len(d["leads"]), "leads_with_copies": multi, "copies_merged_total": int(d["stats"].get("copies", 0)),
            "source_overlap": dict(sorted(pairs.items(), key=lambda kv: -kv[1])[:12]),
            "leads_with_restricted_provenance": restricted,
            "rule": "a copy is never judged, messaged or counted; provenance only, never a copy's contact details"}
