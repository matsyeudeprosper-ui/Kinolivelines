"""2026-12-09 latency harness for the meaning layer (kino_recall) - owner review point 2 ("some calls exceeded 100 s: find the
cause; measure cold/warm, concurrency, embedding availability, timeouts, growing stores; degrade gracefully").

Temp cache db, temp log, temp hold file - nothing live is written. The local model (bge-m3) is used for real in part C only
(a few dozen synthetic lines, in pieces). OPENAI_API_KEY is removed for this process (no paid fallback is called).
  A  scoring cost vs store size (vectors known): 100 .. 5000 blocks, the reply's path (numpy, one query per 500)
  B  embedding unavailable: model refused (port closed) and model hanging (accepts, never answers) - how long the reply's cue
     waits, and that the caller gets None (it then keeps the time route: what is due / important, no meaning)
  C  a bulk background job (University-style, 40 lines in one call) running while a reply's cue arrives: the cue's wait
     with the 12-09 chunking (the job yields between pieces of 4)
  python -X utf8 review/eval/recall_latency.py
"""
import json, os, random, socket, statistics, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
os.environ.pop("OPENAI_API_KEY", None)
os.environ.pop("KINO_LANE", None)
import kino_recall as KR

T = tempfile.mkdtemp(prefix="recall_lat_")
KR.DB, KR.LOG, KR.HOLD_FILE = os.path.join(T, "e.sqlite"), os.path.join(T, "r.log"), os.path.join(T, "hold.txt")
OUT = {}


def fake_vectors(n, dim=1024, seed=1):
    r = random.Random(seed)
    return [[r.gauss(0, 1) for _ in range(dim)] for _ in range(n)]


def put(texts, vecs, model=KR.OLLAMA_MODEL):
    c = KR._db()
    for t, v in zip(texts, vecs):
        c.execute("INSERT OR REPLACE INTO v VALUES (?,?,?,?,?)", (KR._key(model, t), model, len(v), KR._pack(v), time.time()))
    c.commit()
    c.close()


# ---------------------------------------------------------------- A: store size
cue = "how is your mother after the operation"
V = fake_vectors(5001)
blocks = ["synthetic memory block number %d" % i for i in range(5000)]
put(blocks + [cue], V[:5000] + [V[5000]])
A = {}
for n in (100, 500, 1000, 2000, 5000):
    lat = []
    for _ in range(5):
        t0 = time.perf_counter()
        s = KR.scores(cue, blocks[:n], wait_s=0.8)
        lat.append(time.perf_counter() - t0)
        assert s and len(s) == n
    A[n] = {"median_ms": round(1000 * statistics.median(lat), 1), "max_ms": round(1000 * max(lat), 1)}
    print("A  %5d blocks known: median %.1f ms, max %.1f ms" % (n, A[n]["median_ms"], A[n]["max_ms"]), flush=True)
OUT["A_store_size"] = A

# ---------------------------------------------------------------- B: embedding unavailable
B = {}
real = KR.OLLAMA
s0 = socket.socket()
s0.bind(("127.0.0.1", 0))
closed_port = s0.getsockname()[1]
s0.close()
KR.OLLAMA = "http://127.0.0.1:%d/api/embed" % closed_port
KR._DOWN.clear()
t0 = time.perf_counter()
r = KR.scores("a brand new cue never seen %f" % time.time(), blocks[:500], wait_s=0.8)
B["refused"] = {"ms": round(1000 * (time.perf_counter() - t0), 1), "result": r, "marked_down": bool(KR._DOWN.get("ollama"))}
t0 = time.perf_counter()
r2 = KR.scores("another new cue %f" % time.time(), blocks[:500], wait_s=0.8)
B["after_down"] = {"ms": round(1000 * (time.perf_counter() - t0), 1), "result": r2}
print("B  refused: %.0f ms -> %s, marked down %s; next call %.0f ms -> %s" % (B["refused"]["ms"], r, B["refused"]["marked_down"],
                                                                          B["after_down"]["ms"], r2), flush=True)
KR._DOWN.clear()
hang = socket.socket()
hang.bind(("127.0.0.1", 0))
hang.listen(5)
held = []
threading.Thread(target=lambda: [held.append(hang.accept()) for _ in range(5)], daemon=True).start()
KR.OLLAMA = "http://127.0.0.1:%d/api/embed" % hang.getsockname()[1]
t0 = time.perf_counter()
r3 = KR.scores("a hanging cue %f" % time.time(), blocks[:500], wait_s=0.8)
B["hanging"] = {"ms": round(1000 * (time.perf_counter() - t0), 1), "result": r3, "marked_down": bool(KR._DOWN.get("ollama"))}
print("B  hanging model: %.0f ms -> %s (slow is not an outage: marked down %s)" % (B["hanging"]["ms"], r3,
                                                                                 B["hanging"]["marked_down"]), flush=True)
OUT["B_unavailable"] = B
KR.OLLAMA = real
KR._DOWN.clear()
time.sleep(1.0)

# ---------------------------------------------------------------- C: a bulk job beside a reply (real local model)
C = {}
bulk = ["synthetic university lesson line %d about cells and energy %f" % (i, time.time()) for i in range(40)]
done = {}


def job():
    t0 = time.time()
    KR.embed(bulk, timeout=900)
    done["s"] = time.time() - t0


th = threading.Thread(target=job, daemon=True)
th.start()
time.sleep(6.0)                                   # the job is well under way
KR.hold(25)                                       # a member's message arrives: the reply's hold
t0 = time.perf_counter()
KR._CUE.on = True
m, cv = KR.embed(["the reply's cue %f" % time.time()], timeout=60)
KR._CUE.on = False
C["cue_wait_s"] = round(time.perf_counter() - t0, 2)
C["cue_ok"] = bool(cv)
KR._PRIO["until"] = 0
open(KR.HOLD_FILE, "w").write("0")
th.join(600)
C["bulk_total_s"] = round(done.get("s", -1), 1)
calls = [ln for ln in open(KR.LOG, encoding="utf-8") if " CALL " in ln]
C["calls"] = [ln.strip()[15:60] for ln in calls]
print("C  cue beside a 40-line bulk job: waited %.2f s (ok %s); bulk finished in %.1f s in %d model calls" %
      (C["cue_wait_s"], C["cue_ok"], C["bulk_total_s"], len(calls)), flush=True)
OUT["C_concurrency"] = C
p = os.path.join(HERE, "results", "recall_latency_%s.json" % time.strftime("%Y%m%d_%H%M"))
json.dump(OUT, open(p, "w"), indent=1)
print("WROTE", p)
