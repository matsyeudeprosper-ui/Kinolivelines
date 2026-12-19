"""benchmark before deployment (owner 12-19 pt 8): the real stream + both local models, NO model calls, for N minutes.
Prints throughput, CPU (process / machine), memory, the stage-1 threshold, pass rates, languages; writes the top
candidates' TEXT to the scratch path given (never to the repo - public posts may carry names)."""
import os, sys, time, json, threading, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_jetstream as KS

mins = float(sys.argv[1]) if len(sys.argv) > 1 else 5
out_txt = sys.argv[2] if len(sys.argv) > 2 else ""
KS.STORE = os.path.join(os.environ.get("TEMP", "."), "bench_stream_store.json")   # own store (cursor), never the live one
KS.LOG = os.path.join(os.environ.get("TEMP", "."), "bench_stream.log")
KS.STOP = os.path.join(os.environ.get("TEMP", "."), "bench_stream.stop")
KS.OFF = os.path.join(os.environ.get("TEMP", "."), "bench_stream.off")
for f in (KS.STORE, KS.STOP):
    try: os.remove(f)
    except Exception: pass
if os.environ.get("ANCHORS"):        # examples his model wrote (synthetic texts), so the bench makes no model call
    A = json.load(open(os.environ["ANCHORS"], encoding="utf-8"))
    json.dump({"anchors": {"t": time.time(), "pos": A["pos"], "neg": A["neg"]}}, open(KS.STORE, "w", encoding="utf-8"))
KS._below_normal()
t0 = time.time(); st = KS.Static(); fi = KS.Fine(); t_load = time.time() - t0
sc = KS.Scorer(st, fi, store=KS.STORE, ask=lambda: None)
for fn, a in ((KS._machine_loop, ()), (KS._reader, ()), (KS._score_loop, (sc,))):
    threading.Thread(target=fn, args=a, daemon=True).start()
cpu_p, cpu_s, rss = [], [], []
T0 = time.time(); p0 = time.process_time()
while time.time() - T0 < mins * 60:
    time.sleep(10)
    if KS._LIVE["cpu_proc"] is not None:
        cpu_p.append(KS._LIVE["cpu_proc"]); cpu_s.append(KS._LIVE["cpu_sys"]); rss.append(KS._LIVE["rss_mb"] or 0)
open(KS.STOP, "w").write("x")
dt = time.time() - T0; C = dict(KS._C)
lat = sorted(KS._LAT["score_s"]) or [0]
med = lambda L: sorted(L)[len(L) // 2] if L else None
res = {"minutes": round(dt / 60, 1), "load_s": round(t_load, 1), "posts_per_s": round(C.get("posts", 0) / dt, 1),
       "toplevel_per_s": round(C.get("toplevel", 0) / dt, 1), "scored_per_s": round(C.get("scored", 0) / dt, 1),
       "dropped_raw": C.get("dropped_raw", 0), "s1_pass": C.get("s1_pass", 0), "s2_scored": C.get("s2_scored", 0),
       "s2_pass": C.get("s2_pass", 0), "pending": len(KS._PEND), "dropped_s2": C.get("dropped_s2", 0),
       "s1_threshold": KS._LIVE["thr"], "score_latency_s_median": med(lat), "score_latency_s_p95": lat[int(len(lat) * .95)],
       "cpu_process_pct_machine_median": round(med(cpu_p) or 0, 1), "cpu_process_pct_machine_max": round(max(cpu_p or [0]), 1),
       "cpu_machine_pct_median": round(med(cpu_s) or 0, 1), "rss_private_mb_max": max(rss or [0]),
       "cpu_seconds": round(time.process_time() - p0, 1), "busy_slowdowns": KS._LIVE["busy_slow"],
       "reconnects": KS._LIVE["reconnects"], "trained": bool(sc.lr_s is not None), "trained_fine": bool(sc.lr_f is not None),
       "background_static": len(sc.bg_s), "background_fine": len(sc.bg_f), "examples": list(sc.sizes),
       "lang_toplevel_pct": {k: round(100 * v / max(1, C.get("toplevel", 0)), 1) for k, v in KS._LANG.most_common(12)}}
print(json.dumps(res, indent=1))
if out_txt:
    best = sorted(KS._PEND)[:60]
    with open(out_txt, "w", encoding="utf-8") as f:
        for s, n, p in best:
            f.write("%.3f %.3f [%s] %s\n" % (-s, p.get("s1", 0), p.get("lang"), p["text"].replace("\n", " ")[:220]))
