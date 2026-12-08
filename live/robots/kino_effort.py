# -*- coding: utf-8 -*-
"""kino_effort.py (2026-12-08, owner: "Intelligence on demand, not intelligence everywhere. A simple question should receive
a simple intelligent response ... a genuinely complex problem should mobilise deeper understanding" - and "the decision should
emerge from an understanding of the situation, uncertainty, complexity, consequences", never from keywords).

A person does not replay every "ok, thanks" in his head. After an exchange he thinks back on it - how did that land, what did
it do to me, did what I said about myself ring true - about as much as the moment weighed; and when he has not really taken
the moment in yet, he stays careful.

Measured before this (review/intelligence_audit.py, 7 days): after almost every reply the same after-thoughts each spent a
model call whatever the moment - picturing how it landed (5.9 % of 2,699 pictures found anything to act on), checking what he
said about himself (76 % of 1,297 checks: he had said nothing about himself), noticing what the moment did to him - about a
fifth of all his AI spending, while his own read called 26 of 30 moments low-stakes.

Here: the weight of a moment is HIS OWN read of it (kino_read "weight": the same intuition call that already runs - no new
analyser, no word list). Each after-thought asks worth(...) before it spends a call:
  - he has not read the moment (no fresh read came)  -> he thinks it over, as before (not understood = careful)
  - a heavy moment                                   -> always
  - a light one                                      -> now and then (people do muse on small things), so that what the
                                                        after-thoughts find at every weight stays measured (kino_effort.jsonl)
What NEVER passes through here: authority, money, privacy and consent gates, the misquote check, the verification of paid
or consequential work, the reply itself. Those do not depend on how he routes his thinking.
Switch: kino_ablate part "on_demand" off -> every after-thought runs as it did (the comparison arm).
"""
import json, os, random, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
LOG = os.path.join(HERE, "kino_effort.jsonl")
FLOOR = 0.10                 # a moment of no weight at all is still thought back on this often
SLOPE = 1.5                  # chance = FLOOR + SLOPE x weight: 0.1 -> 0.25, 0.3 -> 0.55, 0.6 and above -> always
FRESH_S = 5.0                # the read counts for this moment when it was made after their message (clock slack)
_LK = threading.Lock()


def _reads():
    import kino_person as KP
    return KP._load_ro()


def weight(uid, cid, since=0.0, wait_s=0.0, reads=None, sleep=time.sleep, now=time.time):
    """how much this moment weighs, by his own read of it (0-1) - or None when he has not read it (no read made after
    `since`, even after waiting `wait_s`: the read runs beside the reply and usually lands a little after it)"""
    end = now() + max(0.0, wait_s)
    while True:
        try:
            r = (((reads or _reads)().get(uid) or {}).get("read") or {}).get(cid) or {}
        except Exception:
            r = {}
        if r and float(r.get("upto") or r.get("t") or 0) >= float(since or 0) - FRESH_S:    # 12-08: the message it read
            w = r.get("weight")
            if isinstance(w, (int, float)) and not isinstance(w, bool):
                return max(0.0, min(1.0, float(w)))
            return None                                # read, but he gave the moment no weight: not understood
        if now() >= end:
            return None
        sleep(1.0)


def chance(w):
    """how likely he is to think back on a moment of weight w"""
    return 1.0 if w is None else round(max(0.0, min(1.0, FLOOR + SLOPE * float(w))), 4)


def _write(row):
    try:
        with _LK:
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass


def worth(kind, uid, cid, since=0.0, wait_s=30.0, rnd=random.random, **kw):
    """is this after-thought worth a model call for this moment? -> a ticket {"run": bool, "w", "p", "kind", ...}.
    Call it from the after-thought's own background thread (it may wait for his read); never from the reply's path."""
    try:
        import kino_ablate as KA
        gated = KA.on("on_demand")
    except Exception:
        gated = True
    try:
        w = weight(uid, cid, since, wait_s if gated else 0.0, **kw)
    except Exception:
        w = None
    p = chance(w) if gated else 1.0
    tk = {"t": round(time.time()), "kind": str(kind), "cid": str(cid), "w": w, "p": round(p, 2), "run": bool(p >= 1.0 or rnd() < p),
          "gated": gated}
    _write(tk)
    return tk


def found(tk, yes, what=""):
    """what the after-thought brought back (anything he then acts on or keeps = yes) - the measure of whether it was worth it"""
    if isinstance(tk, dict) and tk.get("run"):
        _write({"t": round(time.time()), "kind": tk.get("kind"), "cid": tk.get("cid"), "w": tk.get("w"), "found": bool(yes),
                "what": str(what)[:80]})


def report(days=7.0, path=None):
    """-> per kind: moments, after-thoughts run / spared, and how often a run found something, by weight band"""
    out, t0 = {}, time.time() - days * 86400
    try:
        rows = [json.loads(l) for l in open(path or LOG, encoding="utf-8") if l.strip()]
    except Exception:
        rows = []
    band = lambda w: "unread" if w is None else ("light" if w < 0.3 else ("middle" if w < 0.6 else "heavy"))
    for r in rows:
        if float(r.get("t") or 0) < t0:
            continue
        k = out.setdefault(r.get("kind") or "?", {})
        b = k.setdefault(band(r.get("w")), {"moments": 0, "run": 0, "spared": 0, "found": 0, "found_of": 0})
        if "found" in r:
            b["found_of"] += 1
            b["found"] += bool(r["found"])
        else:
            b["moments"] += 1
            b["run" if r.get("run") else "spared"] += 1
    return out


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "report":
        print(json.dumps(report(float(sys.argv[2]) if len(sys.argv) > 2 else 7.0), indent=1))
        raise SystemExit
    import tempfile
    LOG = os.path.join(tempfile.mkdtemp(prefix="effort_"), "e.jsonl")
    os.environ.pop("KINO_ABLATE", None)
    import kino_ablate as _KA
    _KA.STORE = os.path.join(os.path.dirname(LOG), "none.json")
    _KA._C["t"] = 0.0
    ok = [0, 0]

    def t(c, name):
        ok[0 if c else 1] += 1
        print(("ok   " if c else "FAIL ") + name)
    clock = [1000.0]
    R = {"u1": {"read": {"c1": {"t": 990.0, "weight": 0.8}, "c2": {"t": 1002.0, "weight": 0.1}, "c3": {"t": 1002.0, "stakes": "low"}}}}
    kw = dict(reads=lambda: R, sleep=lambda s: clock.__setitem__(0, clock[0] + s), now=lambda: clock[0])
    t(weight("u1", "c1", since=1000.0, **kw) is None, "a read made before their message is not a read of this moment")
    t(weight("u1", "c2", since=1000.0, **kw) == 0.1, "his read of this moment gives its weight")
    t(weight("u1", "c3", since=1000.0, **kw) is None and weight("u9", "c1", since=0, **kw) is None, "no weight given = not understood")
    clock[0] = 1000.0
    t(weight("u1", "c1", since=1000.0, wait_s=10, **kw) is None and clock[0] >= 1010.0, "he waits for the read, then goes without it")
    t(chance(None) == 1.0 and chance(1.0) == 1.0 and chance(0.6) == 1.0 and abs(chance(0.1) - 0.25) < 1e-9 and chance(0.0) == FLOOR,
      "not understood or heavy: always; light: now and then")
    a = worth("landing", "u1", "c1", since=1000.0, wait_s=0, rnd=lambda: 0.99, **kw)
    t(a["run"] and a["w"] is None and a["p"] == 1.0, "a moment he has not read is thought over (careful)")
    b = worth("landing", "u1", "c2", since=1000.0, wait_s=0, rnd=lambda: 0.99, **kw)
    c = worth("landing", "u1", "c2", since=1000.0, wait_s=0, rnd=lambda: 0.01, **kw)
    t(not b["run"] and c["run"] and b["p"] == 0.25, "a light moment is thought back on only now and then")
    R["u1"]["read"]["c2"]["weight"] = 0.7
    t(worth("landing", "u1", "c2", since=1000.0, wait_s=0, rnd=lambda: 0.99, **kw)["run"], "a heavy moment always")
    R["u1"]["read"]["c2"]["weight"] = 0.1
    os.environ["KINO_ABLATE"] = "on_demand"
    _KA._C["t"] = 0.0
    d = worth("landing", "u1", "c2", since=1000.0, wait_s=30, rnd=lambda: 0.99, **kw)
    t(d["run"] and d["gated"] is False and "on_demand" in _KA.PARTS, "switched off (the comparison arm): everything runs as before")
    os.environ.pop("KINO_ABLATE", None)
    _KA._C["t"] = 0.0
    found(c, True, "they may take it badly")
    found(b, True)                                        # a spared after-thought cannot have found anything
    rp = report(days=36500, path=LOG)
    L = rp.get("landing") or {}
    t(L.get("light", {}).get("spared") == 1 and L.get("light", {}).get("found") == 1 and L.get("light", {}).get("found_of") == 1
      and L.get("unread", {}).get("run") == 1, "what was spared and what the runs found is counted, by weight")
    print("%d ok, %d failed" % tuple(ok))
    raise SystemExit(1 if ok[1] else 0)
