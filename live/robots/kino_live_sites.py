"""kino_live_sites.py (2026-12-16, owner programme B point 2) - publication authority for LIVE websites, at the execution layer.

A folder the web server serves (kino_work._served_list) is published the instant a file in it changes. Before: any
sitting could save there; then (0e1a25a1) a sitting working an open job naming the site could. The owner: "existing
site ownership or an open job should not automatically authorise every modification" - and test the shell and every
other way of touching live files.

Now, by code, not by judgement:
  - Kino never writes into a live folder. His edits go to the site's STAGING copy (home\\site_staging\\<site>), where he
    can work freely (write, download, run his scripts).
  - site_ask (job, site, change): he records what he wants to publish; the staged version is fingerprinted.
  - The person of that job says yes in the chat (read by the intuition pass that already reads every message - meaning,
    any language, no word lists): the yes is recorded on the job for THAT fingerprint.
  - site_publish (job): only with that yes, only if the staging copy is still exactly what they said yes to, within 72 h;
    the live files it replaces are kept in home\\site_history; then each changed page is fetched from the public address
    and compared byte for byte (the independent check).
  - Any other change to a live folder - a shell command, a script he ran, a download, anything - is found after each of
    his actions (live folder vs the last published copy) and undone: the published copy is put back, the stray files are
    kept aside in site_history\\<site>\\_stray_<time>. The engineer accepts an outside change with:
        python kino_live_sites.py accept <site folder name>
"""
import hashlib, json, os, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

WORLD = r"C:\KinoWorld"
STAGING = os.path.join(WORLD, "home", "site_staging")
HISTORY = os.path.join(WORLD, "home", "site_history")
GRANT_H = 72
OWNERS = os.path.join(HERE, "kino_live_sites_owners.json")   # {site folder name: [account ids of the site's person]} - data, private


def owners_of(fold):
    """the accounts of the person whose live site this is (set by Matsy / the engineer, never guessed)"""
    try:
        return set(json.load(open(OWNERS, encoding="utf-8")).get(name_of(fold)) or [])
    except Exception:
        return set()


def served():
    """[(url, live folder)]"""
    try:
        import kino_work as _KW
        return list(_KW._served_list())
    except Exception:
        return []


def name_of(fold):
    return os.path.basename(str(fold).rstrip("\\/"))


def site_of(path_or_url):
    """(url, live folder) for a path inside a live folder, its staging copy, a url, a host or a folder name; else None"""
    s = str(path_or_url or "").strip().replace("/", "\\").lower().rstrip("\\")
    if not s:
        return None
    for url, fold in served():
        host = url.split("//", 1)[-1].strip("/").lower()
        st = os.path.join(STAGING, name_of(fold)).lower()
        for root in (fold.lower(), st):
            if s == root or s.startswith(root + "\\"):
                return url, fold
        if host in s or s == name_of(fold).lower():
            return url, fold
    return None


def stage_dir(fold):
    """the site's staging copy (made from the live folder the first time)"""
    d = os.path.join(STAGING, name_of(fold))
    if not os.path.isdir(d):
        shutil.copytree(fold, d)
    return d


def published_dir(fold):
    """the copy of what was last published on purpose (made from the live folder the first time = trusted state)"""
    d = os.path.join(HISTORY, name_of(fold), "_published")
    if not os.path.isdir(d):
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copytree(fold, d)
    return d


def staged_path(p):
    """a path inside a live folder -> the same path in its staging copy; None when p is not in a live folder"""
    for url, fold in served():
        lf = fold.lower()
        if str(p).lower() == lf or str(p).lower().startswith(lf + "\\"):
            return os.path.join(stage_dir(fold), os.path.relpath(p, fold)) if str(p).lower() != lf else stage_dir(fold)
    return None


def _manifest(d):
    out = {}
    for r, ds, fs in os.walk(d):
        for f in fs:
            fp = os.path.join(r, f)
            try:
                with open(fp, "rb") as fh:
                    out[os.path.relpath(fp, d)] = hashlib.sha1(fh.read()).hexdigest()
            except Exception:
                out[os.path.relpath(fp, d)] = "?"
    return out


def fingerprint(d):
    h = hashlib.sha1()
    for k, v in sorted(_manifest(d).items()):
        h.update(("%s=%s;" % (k.lower(), v)).encode("utf-8"))
    return h.hexdigest()[:16]


def diff(a, b):
    """files that differ from folder a to folder b -> {"changed": [], "added": [], "removed": []}"""
    ma, mb = _manifest(a), _manifest(b)
    return {"changed": sorted(k for k in ma.keys() & mb.keys() if ma[k] != mb[k]),
            "added": sorted(mb.keys() - ma.keys()), "removed": sorted(ma.keys() - mb.keys())}


def _copy_over(src, dst, d, keep=None):
    """make dst equal to src for the files in diff d; what dst loses is kept in folder keep"""
    for rel in d["changed"] + d["removed"]:
        old = os.path.join(dst, rel)
        if keep and os.path.isfile(old):
            os.makedirs(os.path.dirname(os.path.join(keep, rel)), exist_ok=True)
            shutil.copy2(old, os.path.join(keep, rel))
    for rel in d["removed"]:
        try:
            os.remove(os.path.join(dst, rel))
        except Exception:
            pass
    for rel in d["changed"] + d["added"]:
        os.makedirs(os.path.dirname(os.path.join(dst, rel)), exist_ok=True)
        shutil.copy2(os.path.join(src, rel), os.path.join(dst, rel))


def guard(log=None):
    """after any of his actions: a live folder that drifted from its published copy is put back -> a note for him, or ''"""
    notes = []
    for url, fold in served():
        try:
            pub = published_dir(fold)
            d = diff(pub, fold)                 # what the live folder has that the published copy has not
            if not (d["changed"] or d["added"] or d["removed"]):
                continue
            stray = os.path.join(HISTORY, name_of(fold), "_stray_" + time.strftime("%Y%m%d-%H%M%S"))
            for rel in d["changed"] + d["added"]:    # the stray versions are kept, never lost
                os.makedirs(os.path.dirname(os.path.join(stray, rel)), exist_ok=True)
                shutil.copy2(os.path.join(fold, rel), os.path.join(stray, rel))
            back = {"changed": d["changed"], "added": d["removed"], "removed": d["added"]}
            _copy_over(pub, fold, back)
            n = len(d["changed"]) + len(d["added"]) + len(d["removed"])
            notes.append("UNDONE: %d file(s) of the LIVE site %s changed outside a publish (%s) - the published version is "
                         "back; what you changed is kept in %s. A live site changes only by site_publish, after its person's "
                         "yes: work in %s." % (n, url, ", ".join((d["changed"] + d["added"] + d["removed"])[:5]), stray,
                                               stage_dir(fold)))
            if log:
                log("LIVE SITE GUARD %s: %d file(s) put back (%s)" % (url, n, stray))
        except Exception as e:
            notes.append("LIVE SITE GUARD could not check %s (%s)" % (url, str(e)[:60]))
    return "\n".join(notes)


def check_live(url, fold, rels):
    """the independent look: fetch each page from the public address and compare bytes with the live file"""
    import urllib.request as _ur
    out = []
    for rel in [r for r in rels if r.lower().endswith((".html", ".htm", ".css", ".js", ".txt", ".json", ".xml"))][:10] or rels[:3]:
        u = url.rstrip("/") + "/" + ("" if rel.replace("\\", "/") == "index.html" else rel.replace("\\", "/"))
        try:
            want = open(os.path.join(fold, rel), "rb").read()
            got = _ur.urlopen(_ur.Request(u, headers={"User-Agent": "kino-live-check", "Cache-Control": "no-cache"}),
                              timeout=12).read()
            out.append(("SEEN LIVE: " if got == want else "NOT MATCHING: ") + u)
        except Exception as e:
            out.append("LIVE CHECK FAILED: %s (%s)" % (u, str(e)[:50]))
    return out


# ---- the asking and the yes ----

def _no_job_text(mid, m, site):
    import kino_missions as KM
    head = ("refused: %s is not an open job (%s)" % (mid, m.get("status")) if m else
            "refused: no job with id %r" % str(mid)[:40])
    try:
        sv = site_of(site)
        uids = owners_of(sv[1]) if sv else set()
    except Exception:
        uids = set()
    if not uids:
        return (head + ". Put the id of an open job (from your job list) in the field \"job\" of site_ask - not the "
                "'job' action, that is the sales desk. A live site is changed only for an open job of its own person.")
    try:
        L = [x for x in KM._load()["missions"] if x.get("uid") in uids and x.get("status") in KM.OPEN]
    except Exception:
        L = []
    w = waiting_for(uids)
    out = [head + "."]
    if w:
        out.append("ALREADY ASKED, waiting for their yes: " + " | ".join(
            "job %s [%s] %s (asked %s)" % (mid_, a["id"], a["change"][:160], time.strftime("%d/%m %H:%M", time.gmtime(a["t"])))
            for mid_, a in w) + ". Nothing to redo and nothing to ask anyone else: it goes live with site_publish once they say yes.")
    if L:
        out.append("Open jobs of this site's person: " + " | ".join(
            "%s (%s) %s" % (x["id"], x.get("status"), str(x.get("title") or x.get("what") or "")[:80]) for x in L[:6]) +
            ". Use one of these ids in the field \"job\" of site_ask (not the 'job' action - that is the sales desk).")
    else:
        out.append("This site's person has no open job: a site change for them starts as a job of their own, opened when "
                   "they ask for it.")
    return " ".join(out)


def ask(mid, site, change, person_uid=None):
    """site_ask: record what he wants to publish on this job (staged fingerprint) -> text for him"""
    import kino_missions as KM
    m = KM.get(mid)
    if not m or m.get("status") not in KM.OPEN:
        # 2026-12-24 (owner audit, Providence): "(job)" was read as the separate 'job' action (the sales desk), which
        # answered "no prospect" -> he told the owner no job existed while her job was open and her yes already asked.
        # The refusal now names the real open jobs of this site's person and any ask already waiting for their yes.
        return _no_job_text(mid, m, site)
    if KM.foreign(mid):
        return "refused: that job is another person's - it is opened only in a session for them"
    sv = site_of(site)
    if not sv:
        return "refused: %s is not one of the live sites (the web server serves: %s)" % (
            site, ", ".join(u for u, f in served()) or "none")
    url, fold = sv
    if m.get("uid") not in owners_of(fold):
        return ("refused: %s is not the site of this job's person - a live site changes only in a job of its own person, "
                "with their yes" % url)
    st = stage_dir(fold)
    d = diff(fold, st)
    if not (d["changed"] or d["added"] or d["removed"]):
        return "nothing to publish: the staging copy %s is the same as the live site - make the change there first" % st
    _sig = fingerprint(st)
    _pa = m.get("publish_ask") or {}
    if _pa.get("sig") == _sig and (m.get("publish_grant") or {}).get("id") != _pa.get("id") \
            and time.time() - float(_pa.get("t") or 0) < GRANT_H * 3600:
        # 2026-12-24 (owner audit): the same version asked again in the next sittings - he did not remember his own ask
        return ("already asked [%s] on %s (%s) for exactly this version: waiting for their yes. Nothing to redo and nobody "
                "else to ask; when they say yes, site_publish with this job." % (
                    _pa["id"], time.strftime("%d/%m %H:%M", time.gmtime(_pa["t"])), _pa.get("change", "")[:160]))
    a = {"id": "p%d" % int(time.time()), "url": url, "fold": fold, "change": " ".join(str(change or "").split())[:400],
         "sig": _sig, "files": (d["changed"] + d["added"] + ["-" + x for x in d["removed"]])[:30], "t": time.time()}
    KM._mut(lambda D: [x.__setitem__("publish_ask", a) for x in D["missions"] if x["id"] == mid])
    KM.update(mid, note="LIVE SITE: asked their yes to publish on %s: %s (%s)" % (url, a["change"][:200], ", ".join(a["files"][:6])))
    return ("asked [%s]: waiting for their yes to publish on %s - %s. Tell them yourself, in your own words, what will change "
            "and show it (a look at %s). When they say yes, site_publish with this job. If you change the staging copy again, "
            "ask again: their yes is for exactly this version." % (a["id"], url, ", ".join(a["files"][:8]),
                                                                   os.path.join(st, "index.html")))


def waiting_for(uids):
    """the publish asks still waiting for a yes, of open jobs of these accounts -> [(mid, ask)]"""
    try:
        import kino_missions as KM
        out = []
        for m in KM._load()["missions"]:
            a = m.get("publish_ask")
            g = m.get("publish_grant") or {}
            if a and m.get("uid") in uids and m.get("status") in KM.OPEN and g.get("id") != a["id"] \
                    and time.time() - float(a.get("t") or 0) < GRANT_H * 3600:
                out.append((m["id"], a))
        return out
    except Exception:
        return []


def read_line(uids):
    w = waiting_for(uids)
    return " | ".join("[%s] on %s: %s (asked %s)" % (a["id"], a["url"], a["change"][:200], time.strftime("%d/%m %H:%M", time.gmtime(a["t"])))
                      for _m, a in w)


def their_yes(uids, ids, upto_t=None):
    """the intuition read their last messages as a clear yes to these asks -> recorded on the job (that version only)"""
    import kino_missions as KM
    got = []
    for mid, a in waiting_for(uids):
        if a["id"] in [str(i).strip() for i in (ids or [])]:
            g = {"id": a["id"], "sig": a["sig"], "t": time.time(), "by": "their yes in the chat"}
            KM._mut(lambda D, mid=mid, g=g: [x.__setitem__("publish_grant", g) for x in D["missions"] if x["id"] == mid])
            KM.update(mid, note="LIVE SITE: they said yes to publish %s on %s - site_publish it now" % (a["id"], a["url"]),
                      status="open", next_h=0)
            try:
                KM.wake(mid)
            except Exception:
                pass
            got.append(a["id"])
    return got


def publish(mid, log=None):
    """site_publish: staging -> live, only with their yes for exactly this staged version; then the independent look"""
    import kino_missions as KM
    m = KM.get(mid)
    if not m or m.get("status") not in KM.OPEN:
        return "refused: give the open job this publish is for (job)"
    if KM.foreign(mid):
        return "refused: that job is another person's - it is opened only in a session for them"
    a, g = m.get("publish_ask"), m.get("publish_grant") or {}
    if not a:
        return "refused: nothing was asked on this job - site_ask first (what changes), then their yes"
    if g.get("id") != a["id"]:
        return "refused: no yes from them yet for [%s] - a live site is published only after its person's yes" % a["id"]
    if time.time() - float(g.get("t") or 0) > GRANT_H * 3600:
        return "refused: their yes for [%s] is older than %d h - show them again and ask" % (a["id"], GRANT_H)
    if g.get("used"):
        return "already published [%s] %s - a new change needs a new ask" % (a["id"], time.strftime("%d/%m %H:%M", time.gmtime(g["used"])))
    sv = site_of(a["fold"])
    if not sv:
        return "refused: %s is no longer a live site" % a["url"]
    url, fold = sv
    if m.get("uid") not in owners_of(fold):
        return "refused: %s is not the site of this job's person" % url
    st = stage_dir(fold)
    if fingerprint(st) != a["sig"]:
        return ("refused: the staging copy changed after their yes - what would go live is not what they said yes to. "
                "site_ask again with the new version")
    pub = published_dir(fold)
    guard(log)                                  # anything stray first goes back
    d = diff(fold, st)
    keep = os.path.join(HISTORY, name_of(fold), time.strftime("%Y%m%d-%H%M%S"))
    _copy_over(st, fold, d, keep=keep)
    _copy_over(st, pub, diff(pub, st))          # the new published copy
    seen = check_live(url, fold, d["changed"] + d["added"])
    g["used"] = time.time()
    KM._mut(lambda D: [x.__setitem__("publish_grant", g) for x in D["missions"] if x["id"] == mid])
    ok = all(s.startswith("SEEN LIVE") for s in seen) and seen
    KM.update(mid, note="LIVE SITE PUBLISHED [%s] on %s: %d file(s); %s" % (a["id"], url, len(d["changed"] + d["added"] + d["removed"]),
                                                                           "; ".join(seen)[:400]))
    if log:
        log("LIVE SITE PUBLISH %s %s %s" % (mid, url, "ok" if ok else "check"))
    return ("published [%s] on %s: %d file(s) (the replaced versions are kept in %s). %s%s" % (
        a["id"], url, len(d["changed"] + d["added"] + d["removed"]), keep, " | ".join(seen) or "no page to check",
        "" if ok else " - NOT CONFIRMED ONLINE: look at the page before you tell them it is live"))


def accept(name):
    """engineer only: an outside change to the live folder is the new published state (and staging follows)"""
    for url, fold in served():
        if name_of(fold).lower() == str(name).lower():
            pub = published_dir(fold)
            _copy_over(fold, pub, diff(pub, fold))
            st = stage_dir(fold)
            _copy_over(fold, st, diff(st, fold))
            return "accepted %s as published (%s)" % (url, fingerprint(fold))
    return "no live site called %s" % name


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "accept":
        print(accept(sys.argv[2]))
    else:
        for u, f in served():
            print(u, f, "published copy:", os.path.isdir(os.path.join(HISTORY, name_of(f), "_published")),
                  "drift:", diff(published_dir(f), f))
