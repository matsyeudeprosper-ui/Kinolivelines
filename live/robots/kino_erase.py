"""2026-12-09 (owner review point 5: privacy, correction and deletion across every store, with no accidental resurrection).

One erase path for one member, over EVERYTHING Kino keeps - not only the life memory:
  - every robots/kino_*.json store: a top-level or nested key that IS the member (uid or person name), and list items whose
    owner field (uid / person / cid / who / with / ref / member / user) is the member or one of their chats; each store is
    rewritten under its own engine lock (kino_state.xlock(<store name>)) when the engine has one
  - the life memory (kino_lifemem.forget_person), chats/<cid>.json + .log and their _trash copies, chat_memory/<uid>.json,
    persons.json, the leaked kino_*.json.*.tmp copies, the last prompt dumps
  - the meaning cache (kino_embed.sqlite): the vector of every string removed above, then a WAL checkpoint + VACUUM so the
    words do not stay in free pages
  - an erasure register (kino_erased.json, hashes only) so a later import / replay can refuse the old identity
Kept, by design (named in the report): money records (ledger, payments, wallet, treasury, deals, income - accounting and
refund duty) and the trial's audit trail. Free-text journals (dreams, diary, wisdom) have no owner field: the report counts
literal mentions of the member's identifiers left there, so a person decides (no meaning is guessed by words here).

  erase(uid, person=None, dry=True) -> report dict      (dry=True changes nothing: what WOULD go)
"""
import glob, hashlib, io, json, os, re, sqlite3, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = HERE                                            # tests point this at a temp copy
KEEP = ("kino_ledger", "kino_pay", "kino_payouts", "kino_paynotice", "kino_treasury", "kino_wallet", "kino_whop",
        "kino_income", "kino_deals", "kino_economy_config", "kino_spend", "kino_register_pay", "kino_trial",
        "kino_interventions", "kino_deploys", "kino_fixed_costs", "kino_erased")
OWNER_FIELDS = ("uid", "person", "cid", "who", "with", "ref", "member", "user", "chat", "chat_id")
NEVER = ("", "kino", "__kino__", "self", "owner", "them", "all", "none", "system", "ai", "user")
REGISTER = "kino_erased.json"


def _h(s):
    return hashlib.sha256(str(s).encode("utf-8")).hexdigest()[:24]


def _strings(x, out):
    if isinstance(x, str):
        if len(x) >= 3:
            out.append(x)
    elif isinstance(x, dict):
        for k, v in x.items():
            _strings(v, out)
    elif isinstance(x, (list, tuple)):
        for v in x:
            _strings(v, out)
    return out


def _owned(item, ids):
    if not isinstance(item, dict):
        return False
    for f in OWNER_FIELDS:
        v = item.get(f)
        if isinstance(v, str) and v in ids:
            return True
    return False


def _strip(x, ids, gone, depth=0):
    """-> x without the member: keys that are the member, list items owned by the member (recursively, depth 4)"""
    if depth > 4:
        return x
    if isinstance(x, dict):
        out = {}
        for k, v in x.items():
            if k in ids:
                gone.append(v)
                continue
            out[k] = _strip(v, ids, gone, depth + 1)
        return out
    if isinstance(x, list):
        out = []
        for v in x:
            if _owned(v, ids):
                gone.append(v)
                continue
            out.append(_strip(v, ids, gone, depth + 1))
        return out
    return x


def _lock(stem):
    try:
        import kino_state as KS
        return KS.xlock(stem)
    except Exception:
        return None


def _chat_ids(uid, person):
    cids = []
    for d in ("chats", os.path.join("chats", "_trash"), os.path.join("quarantine", "chats")):
        for p in glob.glob(os.path.join(ROOT, d, "*.json")):
            try:
                c = json.load(io.open(p, encoding="utf-8"))
            except Exception:
                continue
            if isinstance(c, dict) and c.get("uid") in (uid, person):
                cids.append((c.get("id") or os.path.basename(p)[:-5], p))
    return cids


def _rm(p, dry, rep, key):
    if os.path.exists(p):
        rep[key] = rep.get(key, 0) + 1
        if not dry:
            os.remove(p)


def erase(uid, person=None, dry=True, now=None):
    uid = str(uid or "").strip()
    if uid in NEVER:
        raise ValueError("refused: not a member id")
    now = float(now or time.time())
    pfile = os.path.join(ROOT, "persons.json")
    try:
        P = json.load(io.open(pfile, encoding="utf-8"))
    except Exception:
        P = {}
    person = str(person or P.get(uid) or uid).strip()
    ids = set(x for x in (uid, person) if x and x not in NEVER)
    cids = _chat_ids(uid, person)
    ids_all = ids | set(c for c, p in cids)
    rep = {"uid_hash": _h(uid), "dry": dry, "t": now, "stores": {}, "files": {}, "kept": [], "mentions_left": {}}
    gone_strings = []
    # 1. every json store
    for p in sorted(glob.glob(os.path.join(ROOT, "kino_*.json"))):
        stem = os.path.basename(p)[:-5]
        if stem.startswith(KEEP):
            rep["kept"].append(stem)
            continue
        lk = _lock(stem) if (not dry and ROOT == HERE) else None      # tests never take a live lock
        try:
            if lk is not None:
                lk.__enter__()
            try:
                d = json.load(io.open(p, encoding="utf-8"))
            except Exception:
                continue
            gone = []
            d2 = _strip(d, ids_all, gone)
            if gone:
                rep["stores"][stem] = len(gone)
                _strings(gone, gone_strings)
                if not dry:
                    tmp = p + ".erase.tmp"
                    io.open(tmp, "w", encoding="utf-8").write(json.dumps(d2, ensure_ascii=False, indent=1))
                    for _i in range(10):       # 12-11: a live reader can hold the file a moment (Windows) - retry
                        try:
                            os.replace(tmp, p)
                            break
                        except PermissionError:
                            if _i == 9:
                                raise
                            time.sleep(0.1 * (_i + 1))
        finally:
            if lk is not None:
                lk.__exit__(None, None, None)
    # 2. the life memory (its own forget: tombstones, history, links, people, vectors)
    try:
        import kino_lifemem as LM
        if not dry:
            for x in ids:
                LM.forget_person(x)
        rep["files"]["lifemem"] = "forgotten" if not dry else "would forget"
    except Exception as e:
        rep["files"]["lifemem"] = "error %s" % type(e).__name__
    # 3. chats, memory notes, persons map, leaked temp copies, prompt dumps
    for cid, p in cids:
        try:
            c = json.load(io.open(p, encoding="utf-8"))
            _strings(c.get("msgs") or [], gone_strings)
        except Exception:
            pass
        _rm(p, dry, rep["files"], "chats")
        _rm(p[:-5] + ".log", dry, rep["files"], "chat_logs")
    for x in ids:
        for mp in (os.path.join(ROOT, "chat_memory", "%s.json" % x), os.path.join(ROOT, "quarantine", "chat_memory", "%s.json" % x)):
            if os.path.exists(mp):
                try:
                    _strings(json.load(io.open(mp, encoding="utf-8")), gone_strings)
                except Exception:
                    pass
            _rm(mp, dry, rep["files"], "chat_memory")
    if uid in P:
        rep["files"]["persons"] = 1
        if not dry:
            P.pop(uid, None)
            io.open(pfile + ".tmp", "w", encoding="utf-8").write(json.dumps(P, ensure_ascii=False, indent=1))
            os.replace(pfile + ".tmp", pfile)
    for p in glob.glob(os.path.join(ROOT, "kino_*.json.*.tmp")):
        if now - os.path.getmtime(p) > 600:            # a live writer's temp file is seconds old; these are leftovers
            _rm(p, dry, rep["files"], "stale_tmp_copies")
    for p in ("last_reply_prompt.txt", "last_watch_prompt.txt", "last_watch_full.json"):
        _rm(os.path.join(ROOT, p), dry, rep["files"], "prompt_dumps")
    # 3b. logs: a line that names the member (their exact id, as a whole word) goes - identity, not meaning
    pat = re.compile(r"(?<![A-Za-z0-9_])(%s)(?![A-Za-z0-9_])" % "|".join(re.escape(x) for x in sorted(ids_all, key=len, reverse=True) if len(x) >= 4))         if any(len(x) >= 4 for x in ids_all) else None
    for p in (glob.glob(os.path.join(ROOT, "kino_*.log")) + glob.glob(os.path.join(ROOT, "*.log"))) if pat else []:
        try:
            L = io.open(p, encoding="utf-8", errors="ignore").read().splitlines(True)
        except Exception:
            continue
        keep = [l for l in L if not pat.search(l)]
        if len(keep) != len(L):
            rep["logs"] = rep.get("logs", {})
            rep["logs"][os.path.basename(p)] = len(L) - len(keep)
            if not dry:
                io.open(p + ".erase.tmp", "w", encoding="utf-8").write("".join(keep))
                try:
                    os.replace(p + ".erase.tmp", p)
                except PermissionError:
                    # 12-11 (test retirement: kino_one.log held open by the live server - Windows refuses the rename):
                    # the same lines rewritten in place; if even that is refused the log is named in the report
                    try:
                        with io.open(p, "w", encoding="utf-8") as fh:
                            fh.write("".join(keep))
                    except Exception:
                        rep.setdefault("logs_locked", []).append(os.path.basename(p))
                    try:
                        os.remove(p + ".erase.tmp")
                    except Exception:
                        pass
    # 4. the meaning cache: every removed string's vector, then no free-page copies
    rep["vectors_removed"] = _purge(gone_strings, dry)
    # 5. what is left in free text (journals without an owner field): counted, not guessed
    for p in glob.glob(os.path.join(ROOT, "kino_*.json")) + glob.glob(os.path.join(ROOT, "kino_*.log")):
        try:
            s = io.open(p, encoding="utf-8", errors="ignore").read()
        except Exception:
            continue
        n = len(pat.findall(s)) if pat else 0
        if n:
            rep["mentions_left"][os.path.basename(p)] = n
    if not dry:
        _register(uid, person, now)
    return rep


def _purge(texts, dry):
    T = list(dict.fromkeys(t for t in texts if t))
    try:
        import kino_recall as KR
        db = os.path.join(ROOT, "kino_embed.sqlite") if ROOT != HERE else KR.DB
        if not T or not os.path.exists(db):
            return 0
        c = sqlite3.connect(db, timeout=20)
        n = 0
        try:
            models = [r[0] for r in c.execute("SELECT DISTINCT model FROM v")]
            K = [KR._key(m, t) for t in T for m in models]             # exact keys: the primary-key index, no scan
            for i in range(0, len(K), 500):
                q = ",".join("?" * len(K[i:i + 500]))
                if dry:
                    n += c.execute("SELECT COUNT(*) FROM v WHERE k IN (%s)" % q, K[i:i + 500]).fetchone()[0]
                else:
                    n += c.execute("DELETE FROM v WHERE k IN (%s)" % q, K[i:i + 500]).rowcount
            if not dry:
                c.commit()
                c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                c.execute("VACUUM")
        finally:
            c.close()
        return n
    except Exception:
        return -1


def _register(uid, person, now):
    p = os.path.join(ROOT, REGISTER)
    try:
        R = json.load(io.open(p, encoding="utf-8"))
    except Exception:
        R = {}
    for x in set((uid, person)):
        R[_h(x)] = now
    io.open(p + ".tmp", "w", encoding="utf-8").write(json.dumps(R, indent=1))
    os.replace(p + ".tmp", p)


def erased(x):
    """was this identity erased (a replay / import of old data must not bring it back)"""
    try:
        return _h(x) in json.load(io.open(os.path.join(ROOT, REGISTER), encoding="utf-8"))
    except Exception:
        return False


if __name__ == "__main__":                              # admin only: python kino_erase.py <uid> [--go]   (default: dry)
    go = "--go" in sys.argv
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if not a:
        print(__doc__)
        sys.exit(1)
    print(json.dumps(erase(a[0], dry=not go), indent=1, ensure_ascii=False))
