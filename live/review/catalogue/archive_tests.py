"""Retire finished test accounts (owner 12-11 point 6) - test accounts ONLY, evidence first.

A test account that is finished, failed or blocked keeps nothing alive in Kino: no open job, promise, board item, pay card,
outbox message, reservation or queued work, no memory of the person. Before anything goes, the full evidence is copied to
the private Bridge repo (tests/archive/<uid>/): the chats, every store item that belongs to the account, the memory notes,
every log line that names it. Then its open jobs are cancelled (so no engine picks them up mid-way) and the one erase path
(kino_erase.erase) removes the account from every store, the life memory and the meaning cache. Money records stay, by
design (kino_erase.KEEP).

Guards: the id must start with 'kctest'; a real account is never touched (kino / std / any id not starting with kctest);
an account with a job still open (open / working / waiting / new / pending_verify) or chat activity in the last 6 h is not
eligible - its responsibility is not resolved yet - unless it is the account of a catalogue run that has ENDED (its result
file in results/ carries the end: the verdict is written and what it left open is over); ids passed with --keep are skipped.

    python archive_tests.py                     # audit: every test account, eligible or why not (changes nothing)
    python archive_tests.py --retire UID [UID]  # evidence to Bridge, then retire (dry run unless --apply)
    python archive_tests.py --retire-eligible --apply [--keep UID,UID]
"""
import argparse
import glob
import io
import json
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.abspath(os.path.join(HERE, "..", ".."))
ROB = os.path.join(LIVE, "robots")
BRIDGE = r"C:\Projects\KinoLab-Bridge\tests\archive"
sys.path.insert(0, ROB)

OPEN = ("open", "working", "waiting", "new", "pending_verify")
QUIET_H = 6
PROTECT = ("kino", "std")


def _j(p, d=None):
    try:
        return json.load(io.open(p, encoding="utf-8"))
    except Exception:
        return d


def is_test(uid):
    uid = str(uid or "")
    return uid.startswith("kctest") and uid not in PROTECT


def _chats(uid):
    out = []
    for d in ("chats", os.path.join("chats", "_trash"), os.path.join("quarantine", "chats")):
        for p in glob.glob(os.path.join(ROB, d, "*.json")):
            if not os.path.basename(p).startswith(uid):
                continue
            c = _j(p, {})
            if isinstance(c, dict) and c.get("uid") == uid:
                out.append((c.get("id") or os.path.basename(p)[:-5], p, c))
    return out


def ended_run(uid):
    """the catalogue run this account was made for, when it has ENDED (its result file is written with an end) - else ''"""
    for p in glob.glob(os.path.join(HERE, "results", "*.json")):
        r = _j(p, {}) or {}
        if r.get("uid") == uid and r.get("ended"):
            return os.path.basename(p)[:-5]
    return ""


def status(uid, M=None):
    """-> {uid, open:[ids], missions, last_t, eligible, why}"""
    M = M if M is not None else (_j(os.path.join(ROB, "kino_missions.json"), {}) or {}).get("missions") or []
    mine = [m for m in M if m.get("uid") == uid]
    op = [m["id"] for m in mine if m.get("status") in OPEN]
    last = 0.0
    for _, p, c in _chats(uid):
        for x in c.get("msgs") or []:
            last = max(last, float(x.get("t") or 0))
    why = ""
    run = ended_run(uid)
    if not is_test(uid):
        why = "not a test account"
    elif run:
        why = ""                     # a catalogue run that ended: its verdict is written, what it left open is over
    elif op:
        why = "job still open: " + ", ".join(op)
    elif last and time.time() - last < QUIET_H * 3600:
        why = "chat active in the last %d h" % QUIET_H
    return {"uid": uid, "run": run, "open": op, "missions": len(mine), "statuses": sorted(set(m.get("status") for m in mine)),
            "last_t": last, "eligible": not why, "why": why or ("run %s ended" % run if run else "finished")}


def audit():
    U = _j(os.path.join(LIVE, "owl_nest_users.json"), []) or []
    ids = sorted(set([u.get("id") for u in U if is_test(u.get("id"))] +
                     [os.path.basename(p).split("_")[0] for p in glob.glob(os.path.join(ROB, "chats", "kctest*.json"))]))
    M = (_j(os.path.join(ROB, "kino_missions.json"), {}) or {}).get("missions") or []
    return [status(u, M) for u in ids if is_test(u)]


def evidence(uid, dest):
    """copy everything that belongs to the account into dest (nothing is changed in Kino)"""
    import kino_erase as KE
    # 12-11 (kctest991/992: an erase interrupted by a locked log was run again and the second copy - taken after the stores
    # were already cleaned - overwrote the first one's store items and log lines): evidence is never overwritten
    base, n = dest, 1
    while os.path.exists(os.path.join(dest, "evidence.json")):
        n += 1
        dest = "%s_pass%d" % (base, n)
    os.makedirs(dest, exist_ok=True)
    rep = {"uid": uid, "t": time.time(), "chats": 0, "stores": {}, "memory": 0, "log_lines": {}}
    cids = set()
    for cid, p, c in _chats(uid):
        cids.add(cid)
        os.makedirs(os.path.join(dest, "chats"), exist_ok=True)
        shutil.copy2(p, os.path.join(dest, "chats", os.path.basename(p)))
        if os.path.exists(p[:-5] + ".log"):
            shutil.copy2(p[:-5] + ".log", os.path.join(dest, "chats", os.path.basename(p)[:-5] + ".log"))
        rep["chats"] += 1
    ids = {uid} | cids
    items = {}
    for p in sorted(glob.glob(os.path.join(ROB, "kino_*.json"))):
        gone = []
        KE._strip(_j(p), ids, gone)
        if gone:
            items[os.path.basename(p)[:-5]] = gone
            rep["stores"][os.path.basename(p)[:-5]] = len(gone)
    json.dump(items, io.open(os.path.join(dest, "store_items.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    mp = os.path.join(ROB, "chat_memory", uid + ".json")
    if os.path.exists(mp):
        shutil.copy2(mp, os.path.join(dest, "chat_memory.json"))
        rep["memory"] = 1
    pat = re.compile(r"(?<![A-Za-z0-9_])(%s)(?![A-Za-z0-9_])" % "|".join(re.escape(x) for x in sorted(ids, key=len, reverse=True)))
    lines = []
    for p in glob.glob(os.path.join(ROB, "*.log")):
        try:
            for ln in io.open(p, encoding="utf-8", errors="ignore"):
                if pat.search(ln):
                    lines.append(os.path.basename(p) + "\t" + ln.rstrip("\n"))
                    rep["log_lines"][os.path.basename(p)] = rep["log_lines"].get(os.path.basename(p), 0) + 1
        except Exception:
            pass
    io.open(os.path.join(dest, "log_lines.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    json.dump(rep, io.open(os.path.join(dest, "evidence.json"), "w", encoding="utf-8"), indent=1)
    return rep


def retire(uid, apply=False):
    st = status(uid)
    if not st["eligible"]:
        return {"uid": uid, "retired": False, "why": st["why"]}
    dest = os.path.join(BRIDGE, uid)
    ev = evidence(uid, dest) if apply else {"would_copy_to": dest}
    import kino_erase as KE
    rep = KE.erase(uid, dry=not apply)
    out = {"uid": uid, "retired": bool(apply), "evidence": ev, "erase": {k: rep.get(k) for k in ("stores", "files", "logs",
                                                                                               "vectors_removed")}}
    if apply:
        json.dump(out, io.open(os.path.join(dest, "retired.json"), "w", encoding="utf-8"), indent=1, default=str)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--retire", nargs="*")
    ap.add_argument("--retire-eligible", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--keep", default="")
    a = ap.parse_args()
    keep = set(x for x in a.keep.split(",") if x)
    if a.retire is None and not a.retire_eligible:
        for s in audit():
            print("%-26s %-9s missions %2d %-28s last %s  %s" % (s["uid"], "ELIGIBLE" if s["eligible"] else "keep",
                  s["missions"], ",".join(x or "-" for x in s["statuses"])[:28],
                  time.strftime("%m-%d %H:%M", time.gmtime(s["last_t"])) if s["last_t"] else "-", s["why"]))
        return
    ids = list(a.retire or []) + ([s["uid"] for s in audit() if s["eligible"]] if a.retire_eligible else [])
    for uid in dict.fromkeys(ids):
        if uid in keep:
            print(uid, "kept (--keep)")
            continue
        r = retire(uid, apply=a.apply)
        print(json.dumps({"uid": uid, "retired": r.get("retired"), "why": r.get("why"),
                          "stores": (r.get("erase") or {}).get("stores")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
