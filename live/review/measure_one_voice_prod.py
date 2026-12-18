"""2026-12-18 ONE VOICE - read-only production measurements (owner pt 4: real latency, memory, cost).

Reads the live mail copies and the one-voice store; writes NOTHING to any live store, sends nothing, calls no model.
Prints counts and timings only - never an address or a name (this file's output goes to the public repo).

    python -X utf8 review/measure_one_voice_prod.py
"""
import collections
import email.utils
import json
import os
import sys
import time
import tracemalloc

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "robots"))
import kino_mail as KM  # noqa: E402

KM._vmut = lambda fn: (_ for _ in ()).throw(RuntimeError("read-only measurement: no write"))   # hard guard
KM.reconcile_intents = lambda now=None: 0

out = ["ONE VOICE production measurements (read-only) - %s UTC" % time.strftime("%Y-%m-%d %H:%M", time.gmtime())]
t0 = time.time(); ib = KM._copies("inbox"); ob = KM._copies("outbox"); cold = time.time() - t0
t0 = time.time(); KM._copies("inbox"); KM._copies("outbox"); warm = time.time() - t0
out.append("mail copies on file: inbox %d, outbox %d; read cold %.0f ms, cached %.1f ms" % (len(ib), len(ob), cold * 1e3, warm * 1e3))
people = collections.Counter(email.utils.parseaddr(str(x.get("to") or ""))[1].lower() for x in ob)
people.update(email.utils.parseaddr(str(x.get("from") or ""))[1].lower() for x in ib)
top = [a for a, _ in people.most_common(12) if a and "@" in a and a != KM.OWNER_EMAIL][:8]
out.append("distinct correspondents: %d (timings below on the %d busiest)" % (len(people), len(top)))
T = collections.defaultdict(list)
for a in top:
    for name, fn in (("rel_version", lambda: KM.rel_version(a)), ("standing", lambda: KM.standing(a)),
                     ("thread_with", lambda: KM.thread_with(a)), ("they_wait", lambda: KM._they_wait(a))):
        t0 = time.time(); r = fn(); T[name].append(time.time() - t0)
        if name == "thread_with":
            T["thread_chars"].append(len(r or ""))
for k, v in T.items():
    if k == "thread_chars":
        out.append("thread_with size: median %d chars, max %d" % (sorted(v)[len(v) // 2], max(v)))
    else:
        out.append("%-12s median %6.1f ms  max %6.1f ms" % (k, sorted(v)[len(v) // 2] * 1e3, max(v) * 1e3))
tracemalloc.start()                               # memory in a second pass (the tracer slows the timings)
for a in top:
    KM.rel_version(a); KM.standing(a); KM.thread_with(a)
_, peak = tracemalloc.get_traced_memory()
tracemalloc.stop()
out.append("peak Python memory, the same calls again: %.1f MB" % (peak / 1e6))
d = KM._vload()
I = d.get("intents") or []
out.append("one-voice store: %.1f KB, %d intents by state %s, %d live claims" % (
    os.path.getsize(KM.VSTORE) / 1e3 if os.path.exists(KM.VSTORE) else 0, len(I),
    dict(collections.Counter(x.get("state") for x in I)), len(d.get("dispatch") or {})))
try:
    L = open(os.path.join(os.path.dirname(KM.__file__), "kino_mail.log"), encoding="utf-8", errors="replace").read().splitlines()
    days = {time.strftime("%m-%d", time.localtime(time.time() - h * 3600)) for h in (0, 24)}   # log lines: 'MM-DD HH:MM:SS'
    rec = [l for l in L if l[:5] in days]
    c = collections.Counter()
    for l in rec:
        for k in ("NOT SENT YET - something happened", "NOT SENT YET - read where", "could not be coordinated", "queued",
                  "JUST_WROTE", "too soon", "OUT to", "UNCERTAIN"):
            if k.lower() in l.lower():
                c[k] += 1
    out.append("kino_mail.log, last 24 h (%d lines): %s" % (len(rec), dict(c)))
except Exception as e:
    out.append("log not read: %s" % e)
src = open(KM.__file__, encoding="utf-8").read()
blk = src[src.index("2026-12-18 ONE VOICE"):src.index("def _mine():")]
out.append("model calls in the coordination layer: %d" % sum(blk.count(w) for w in ("ask(", "complete(", "anthropic", "openai")))
print("\n".join(out))
open(os.path.join(HERE, "one_voice_prod_measure.txt"), "w", encoding="utf-8").write("\n".join(out) + "\n")
