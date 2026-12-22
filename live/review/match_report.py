"""Kino matchmaking (kino_match, 12-22): the scoreboard and the latest matches. python match_report.py [n]"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "robots"))
import kino_match as M

n = int(sys.argv[1]) if len(sys.argv) > 1 else 15
d = M.load()
P = d["profiles"]
print("scoreboard:", M.scoreboard())
for m in sorted(d["matches"].values(), key=lambda m: -m["found"])[:n]:
    a, b = P.get(m["demand"]) or {}, P.get(m["supply"]) or {}
    stage = ("settled" if m.get("settled") else "deal" if m.get("deal") else "pursued" if m.get("pursued")
             else "offered to %s" % m.get("to") if m.get("offered") else m.get("skip") or "found")
    print("%s  %-6s %-28s | %s (%s)  <->  %s (%s)" % (time.strftime("%m-%d %H:%M", time.gmtime(m["found"])), m["fit"], stage[:28],
          ((a.get("read") or {}).get("service") or "?")[:40], M._place(a), ((b.get("read") or {}).get("service") or "?")[:40], M._place(b)))
print("research asks:", len(d["asks"]))
for k, x in sorted(d["asks"].items(), key=lambda kv: -kv[1]["t"])[:8]:
    print("  %s -> %s %s" % (k, x["to"], x["msg"]))
