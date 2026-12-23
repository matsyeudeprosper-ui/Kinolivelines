"""2026-12-23 (owner: "introduce project-wide mandatory test isolation, automatic backups and recovery checks so no test can
modify production data again"). Kino's own books (live/robots/*.json) had no backup at all - owl_backup.py covers owl_* only.

  python kino_backup.py snap      -> one zip of every robots/*.json in live/backups/kino (keeps 48 hourly + 14 daily)
  python kino_backup.py check     -> compare the books with the last snapshot; a sudden loss is an ALARM
  python kino_backup.py restore <zip> <file.json>   -> put one book back (the current one is kept as .pre_restore)
  python kino_backup.py hourly    -> snap + check (the scheduled task)

The check is bookkeeping only (sizes and record counts, no meaning read): a book that vanished, shrank by more than half,
or lost more than a third of its records, or saw at least half its records change status the same way (mass
status change, 12-23), since the last snapshot is reported in kino_backup_alarm.json and the log, which
kino_watch reads. Nothing is restored automatically - a person (or I) decides with the alarm in hand."""
import glob, json, os, sys, time, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(os.path.dirname(HERE), "backups", "kino")
LOG = os.path.join(HERE, "kino_backup.log")
ALARM = os.path.join(HERE, "kino_backup_alarm.json")
KEEP_HOURLY = 48
KEEP_DAILY = 14
MIN_BYTES = 4096                 # tiny books swing too much to judge
SKIP = ("kino_backup_alarm.json",)


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _books(src=None):
    src = src or HERE
    return sorted(f for f in glob.glob(os.path.join(src, "*.json")) if os.path.basename(f) not in SKIP)


def _count(raw):
    """records in a book: the biggest list/dict at the top or one level down"""
    try:
        j = json.loads(raw)
    except Exception:
        return None
    if isinstance(j, list):
        return len(j)
    if not isinstance(j, dict):
        return 1
    best = len(j)
    for v in j.values():
        if isinstance(v, (list, dict)):
            best = max(best, len(v))
    return best


def snap(src=None, dst=None, now=None):
    now = now or time.time()
    dst = dst or DIR
    os.makedirs(dst, exist_ok=True)
    fn = os.path.join(dst, "kino_%s.zip" % time.strftime("%Y%m%d_%H%M%S", time.gmtime(now)))
    n = 0
    with zipfile.ZipFile(fn + ".tmp", "w", zipfile.ZIP_DEFLATED) as z:
        for f in _books(src):
            try:
                z.write(f, os.path.basename(f))
                n += 1
            except Exception as e:                    # a book being rewritten this second: next hour
                _log("snap skip %s: %s" % (os.path.basename(f), str(e)[:80]))
    os.replace(fn + ".tmp", fn)
    prune(dst)
    _log("SNAP %s: %d books, %d KB" % (os.path.basename(fn), n, os.path.getsize(fn) // 1024))
    return fn


def prune(dst=None):
    """48 newest kept; older ones: the first of each day kept for 14 days"""
    dst = dst or DIR
    zs = sorted(glob.glob(os.path.join(dst, "kino_2*.zip")), reverse=True)
    keep, days = set(zs[:KEEP_HOURLY]), {}
    for z in zs[KEEP_HOURLY:]:
        day = os.path.basename(z)[5:13]
        days[day] = z                                 # reverse order -> ends on the day's first snapshot
    keep |= set(sorted(days.values(), reverse=True)[:KEEP_DAILY])
    for z in zs:
        if z not in keep:
            try:
                os.remove(z)
            except Exception:
                pass


def last(dst=None):
    zs = sorted(glob.glob(os.path.join(dst or DIR, "kino_2*.zip")))
    return zs[-1] if zs else None


STATE_KEYS = ("status", "state", "stage")
FLAG_KEYS = ("cancelled", "void", "deleted", "skip", "withdrawn", "closed")
MASS_MIN, MASS_SHARE, MASS_SAME = 10, 0.5, 0.8


def _records(j):
    """the biggest collection of records (dicts) at the top or one level down -> {id: record}"""
    best = {}
    cands = [j] + (list(j.values()) if isinstance(j, dict) else [])
    for c in cands:
        if isinstance(c, dict):
            recs = {str(k): v for k, v in c.items() if isinstance(v, dict)}
        elif isinstance(c, list):
            recs = {str(v.get("id") or i): v for i, v in enumerate(c) if isinstance(v, dict)}
        else:
            continue
        if len(recs) > len(best):
            best = recs
    return best


def _sig(r):
    return tuple([str(r.get(k)) for k in STATE_KEYS if k in r] + ["%s:%s" % (k, bool(r.get(k))) for k in FLAG_KEYS if k in r])


def mass_change(old_raw, new_raw):
    """12-23 (owner pt 6: "detect mass status changes, such as the previous incident where all matches were marked
    cancelled without being deleted"): -> "" or what happened. Alarm when at least half of the records present in both
    (10 or more) changed status since the last snapshot and most of them went the SAME way"""
    try:
        jo, jn = json.loads(old_raw), json.loads(new_raw)
    except Exception:
        return ""
    # every collection of records in the book (the 12-22 incident was in "matches", not the bigger "profiles")
    cols = [("", jo, jn)] + ([(k, jo[k], jn.get(k)) for k in jo if isinstance(jn, dict) and k in jn]
                              if isinstance(jo, dict) else [])
    for name, co, cn in cols:
        o, n = _recs_at(co), _recs_at(cn)
        why = _mass(o, n)
        if why:
            return (name + ": " if name else "") + why
    return ""


def _recs_at(c):
    if isinstance(c, dict):
        return {str(k): v for k, v in c.items() if isinstance(v, dict)}
    if isinstance(c, list):
        return {str(v.get("id") or i): v for i, v in enumerate(c) if isinstance(v, dict)}
    return {}


def _mass(o, n):
    both = [k for k in o if k in n]
    ch = [k for k in both if _sig(o[k]) != _sig(n[k])]
    if len(both) < MASS_MIN or len(ch) < MASS_MIN or len(ch) < len(both) * MASS_SHARE:
        return ""
    to = {}
    for k in ch:
        to[_sig(n[k])] = to.get(_sig(n[k]), 0) + 1
    sig, cnt = max(to.items(), key=lambda x: x[1])
    if cnt < len(ch) * MASS_SAME:
        return ""
    return "%d of %d records changed status the same way (now %s)" % (cnt, len(both), ", ".join(sig)[:120])


def check(src=None, dst=None, ref=None, now=None):
    """-> list of problems (empty = fine); writes the alarm file either way"""
    now = now or time.time()
    ref = ref or last(dst)
    probs = []
    if not ref:
        probs.append({"book": "*", "what": "no snapshot exists yet"})
    else:
        cur = {os.path.basename(f): f for f in _books(src)}
        with zipfile.ZipFile(ref) as z:
            for name in z.namelist():
                old = z.read(name)
                if len(old) < MIN_BYTES:
                    continue
                if name not in cur:
                    probs.append({"book": name, "what": "vanished since the last snapshot"})
                    continue
                try:
                    new = open(cur[name], "rb").read()
                except Exception as e:
                    probs.append({"book": name, "what": "unreadable: %s" % str(e)[:80]})
                    continue
                if len(new) < len(old) * 0.5:
                    probs.append({"book": name, "what": "shrank from %d to %d bytes" % (len(old), len(new))})
                    continue
                co, cn = _count(old), _count(new)
                if cn is None and co is not None:
                    probs.append({"book": name, "what": "no longer valid JSON"})
                elif co and cn is not None and co >= 6 and cn < co * 0.66:
                    probs.append({"book": name, "what": "records fell from %d to %d" % (co, cn)})
                else:
                    mc = mass_change(old, new)
                    if mc:
                        probs.append({"book": name, "what": mc})
    out = {"t": now, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
           "ref": os.path.basename(ref) if ref else None, "ok": not probs, "problems": probs}
    tmp = ALARM + ".tmp" if src is None else os.path.join(src, "kino_backup_alarm.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    os.replace(tmp, tmp[:-4])
    for p in probs:
        _log("ALARM %s: %s (vs %s)" % (p["book"], p["what"], out["ref"]))
    if not probs:
        _log("CHECK ok vs %s" % out["ref"])
    return probs


def restore(zpath, book, src=None):
    src = src or HERE
    target = os.path.join(src, os.path.basename(book))
    with zipfile.ZipFile(zpath) as z:
        data = z.read(os.path.basename(book))
    if os.path.exists(target):
        os.replace(target, target + ".pre_restore")
    with open(target + ".tmp", "wb") as f:
        f.write(data)
    os.replace(target + ".tmp", target)
    _log("RESTORE %s from %s" % (os.path.basename(book), os.path.basename(zpath)))
    return target


if __name__ == "__main__":
    a = sys.argv[1:] or ["hourly"]
    if a[0] == "snap":
        print(snap())
    elif a[0] == "check":
        p = check()
        print("OK" if not p else "ALARM\n" + "\n".join("%s: %s" % (x["book"], x["what"]) for x in p))
    elif a[0] == "restore" and len(a) == 3:
        print(restore(a[1], a[2]))
    else:                                             # hourly: check against the last snapshot, THEN snap
        p = check()                                   # (a loss is found before the next snapshot hides it)
        snap()
        print("OK" if not p else "ALARM %d" % len(p))
