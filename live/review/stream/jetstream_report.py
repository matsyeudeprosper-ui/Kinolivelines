"""jetstream_report.py - 2026-12-19 (owner pt 7): what the live stream really did, next to the search hunt.
Counts only (no post text, no names): received, top-level, scored, passed each stage, forwarded, his reads, qualified,
put on his agenda; latency; CPU / memory; languages; cost. Usage: python jetstream_report.py [hours=24]"""
import json
import os
import sys
import time

R = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots")
hours = float(sys.argv[1]) if len(sys.argv) > 1 else 24.0
now = time.time()
since = now - hours * 3600


def load(n):
    try:
        return json.load(open(os.path.join(R, n), encoding="utf-8"))
    except Exception:
        return {}


def med(L):
    L = sorted(L)
    return L[len(L) // 2] if L else None


def p95(L):
    L = sorted(L)
    return L[min(len(L) - 1, int(len(L) * 0.95))] if L else None


S = load("kino_jetstream_stats.json")
c, lang, langf, lat, cpu_p, cpu_s, rss, nh = {}, {}, {}, {}, [], [], 0, 0
for h, b in sorted((S.get("hours") or {}).items()):
    t = time.mktime(time.strptime(h, "%Y-%m-%d %H")) - time.timezone
    if t + 3600 < since:
        continue
    nh += 1
    for k, v in (b.get("c") or {}).items():
        c[k] = c.get(k, 0) + v
    for k, v in (b.get("lang") or {}).items():
        lang[k] = lang.get(k, 0) + v
    for k, v in (b.get("lang_fwd") or {}).items():
        langf[k] = langf.get(k, 0) + v
    for k, v in (b.get("lat") or {}).items():
        lat.setdefault(k, []).extend(v)
    cpu_p += b.get("cpu_proc") or []
    cpu_s += b.get("cpu_sys") or []
    rss = max(rss, b.get("rss_mb") or 0)
live = S.get("live") or {}
top = c.get("toplevel", 0)
print("LIVE STREAM - last %.0f h (%d hourly buckets)  [%s UTC]" % (hours, nh, time.strftime("%m-%d %H:%M", time.gmtime())))
print("  connected %s, server %s, reconnects %s, stream lag %s s, stage-1 gate %s"
      % (live.get("connected"), live.get("host"), live.get("reconnects"), live.get("lag_s"),
         round(live["thr"], 4) if isinstance(live.get("thr"), float) else live.get("thr")))
rows = [("posts received (all new posts)", c.get("posts", 0)), ("new top-level posts (not replies)", top),
        ("scored by the local model", c.get("scored", 0)), ("passed stage 1 (static, multilingual)", c.get("s1_pass", 0)),
        ("passed stage 2 (e5, multilingual)", c.get("s2_pass", 0)), ("dropped: queue full", c.get("dropped_raw", 0) + c.get("dropped_s2", 0)),
        ("expired before his turn (3 h)", c.get("expired", 0)), ("sent to his judgement", c.get("forwarded", 0)),
        ("  his cheap read: new", c.get("judged_read", 0)), ("  maybe a request", c.get("maybe", 0)),
        ("  qualified (buyer, feasible, priced)", c.get("qualified", 0)), ("  on his agenda", c.get("acted", 0)),
        ("  budget said wait", c.get("refused", 0))]
for k, v in rows:
    print("  %-40s %10d" % (k, v))
if top:
    print("  rate: %.1f top-level posts/s; %.3f%% reach his judgement" % (top / max(1, nh * 3600.0) if nh else 0,
                                                                         100.0 * c.get("forwarded", 0) / top))
print("  cost (his demand share, model reads of stream posts): %.3f USD" % (c.get("cost_musd", 0) / 1000.0))
print("  latency median / p95 (s): post -> scored %s / %s; post -> sent %s / %s; post -> judged %s / %s"
      % (med(lat.get("score_s", [])), p95(lat.get("score_s", [])), med(lat.get("forward_s", [])), p95(lat.get("forward_s", [])),
         med(lat.get("judged_s", [])), p95(lat.get("judged_s", []))))
print("  CPU (share of the whole machine) median %s%%, max %s%%; machine median %s%%; memory max %s MB"
      % (med(cpu_p), max(cpu_p or [None]), med(cpu_s), rss))
tl = sorted(lang.items(), key=lambda x: -x[1])[:12]
print("  languages, top-level: " + ", ".join("%s %.1f%%" % (k, 100.0 * v / max(1, top)) for k, v in tl))
print("  languages, sent to him: " + ", ".join("%s %d" % (k, v) for k, v in sorted(langf.items(), key=lambda x: -x[1])[:12]))

D = load("kino_demand.json")
print("\nSEARCH HUNT vs STREAM - rounds and leads since then")
agg = {}
for r in D.get("rounds") or []:
    if float(r.get("t") or 0) < since:
        continue
    a = agg.setdefault(r.get("src") or "search", {"rounds": 0, "read": 0, "fresh": 0, "new": 0, "maybe": 0, "qualified": 0, "acted": 0, "refused": 0})
    a["rounds"] += 1
    for k in ("read", "fresh", "new", "maybe", "qualified", "acted"):
        a[k] += int(r.get(k) or 0)
    a["refused"] += r.get("note") == "scan refused"
for k, a in sorted(agg.items()):
    print("  %-7s rounds %d, posts read %d, fresh %d, new %d, maybe %d, qualified %d, agenda %d, refused %d"
          % (k, a["rounds"], a["read"], a["fresh"], a["new"], a["maybe"], a["qualified"], a["acted"], a["refused"]))
lv = {}
for u, r in (D.get("leads") or {}).items():
    if float(r.get("found") or 0) < since:
        continue
    v = lv.setdefault(r.get("via") or "search", {"leads": 0, "maybe": 0, "qualified": 0})
    v["leads"] += 1
    v["maybe"] += r.get("scan") in ("help", "pay")
    v["qualified"] += bool(r.get("qualified"))
for k, v in sorted(lv.items()):
    print("  leads via %-7s %d judged, %d maybe, %d qualified" % (k, v["leads"], v["maybe"], v["qualified"]))
print("  (one url = one lead whichever way it came: the stream and the search share one ledger, one contact)")
