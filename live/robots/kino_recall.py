"""kino_recall.py (2026-11-21, owner: "all 7, well done" - v4 step 4 part D: working memory by MEANING, any language).

A person recalls what fits the moment by meaning, not by the same words: "j'ai besoin d'un site pour ma boulangerie" brings
back "he wants a website for his bakery". kino_social.memfocus used to pick memory blocks by shared words (one language,
exact words). This gives it meaning:

  embed(texts)      -> vectors, from the local Ollama model bge-m3 (multilingual, 100+ languages, free, on this VPS);
                       if Ollama is down -> OpenAI text-embedding-3-small (paid, owner 21/11); if both are down -> None
                       and the caller falls back to word overlap. Vectors of different models are never mixed.
  scores(cue, blocks, wait_s) -> {index: similarity} for the blocks whose vector is known now; the missing ones are
                       embedded in the background for the next turn (a reply never waits for 40 embeddings).
Cache: robots/kino_embed.sqlite (key = model + hash of the block with digits blanked, so "il y a 3 min" and "il y a 5 min"
share one vector). The model stays loaded 60 min (keep_alive) so a reply does not pay the 9 s cold load.
"""
import hashlib
import json
import math
import os
import re
import sqlite3
import struct
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "kino_embed.sqlite")
OLLAMA = "http://127.0.0.1:11434/api/embed"
OLLAMA_MODEL = "bge-m3"
OPENAI_MODEL = "text-embedding-3-small"
_LK = threading.Lock()
_BG = {"busy": False}
_INFL = {}                     # key -> Event: an embedding request already on its way
_DOWN = {}                     # backend -> skipped until (a failing backend is not retried for 10 min)
LOG = os.path.join(HERE, "kino_recall.log")


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _db():
    c = sqlite3.connect(DB, timeout=10)
    if not _WAL[0]:
        # 2026-12-05 (speed: a reply's cue took 29.5 s = three reads each waiting 10 s on a writer's lock): WAL mode - readers
        # never wait for a writer (the setting stays in the file; set once per process)
        try:
            c.execute("PRAGMA journal_mode=WAL")
            _WAL[0] = True
        except Exception:
            pass
    c.execute("CREATE TABLE IF NOT EXISTS v (k TEXT PRIMARY KEY, model TEXT, dim INT, vec BLOB, t REAL)")
    return c


_WAL = [False]


def _norm(text):
    t = re.sub(r"\d+", "#", " ".join(str(text or "").split()).lower())
    return t[:600]


def _key(model, text):
    return model + ":" + hashlib.sha1(_norm(text).encode("utf-8")).hexdigest()


def _pack(v):
    return struct.pack("%df" % len(v), *v)


def _unpack(b, dim):
    return list(struct.unpack("%df" % dim, b))


_CALM = [0.0]


def _calm():
    """12-12 (speed audit, measured): during an embedding burst the local model took ~5 of the 8 cores and every work
    sitting, reply and store lock of the app waited behind it (locks held 20-50 s, released in the same second across
    processes). The model runs below normal priority: it uses the free CPU, never the CPU a sitting or a reply needs.
    Set again every 10 min (Ollama restarts its runner by itself)."""
    if time.time() - _CALM[0] < 600:
        return
    _CALM[0] = time.time()

    def run():
        try:
            import subprocess
            subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Process ollama*,llama-server -ErrorAction SilentlyContinue"
                            " | ForEach-Object { if ($_.PriorityClass -ne 'BelowNormal') { $_.PriorityClass = 'BelowNormal' } }"],
                           capture_output=True, timeout=60, creationflags=0x08000000)
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()


# 2026-12-23 night (owner pt 4: "investigate why the meaning model experiences thousands of daily timeouts ... longer retries
# alone are not a sufficient architectural solution"). Measured: ONE local model on 4 CPU cores (no AVX2), one request at a
# time (Ollama NUM_PARALLEL 1), shared by 4 processes with no coordination between them. 2000-4900 timeouts a day against
# 1100-1600 answers. The cause is the shape, not the model: a caller that gave up (6-8 s budget) closed its socket, but the
# server still computed its request - so every abandoned request kept the queue full for the next caller, who gave up too
# (a timeout cascade), and a reply's 1-line check waited behind background bulk work.
# The fix - one admission gate for the whole machine (files under emb_slots/, shared by every process):
#   - SLOTS requests in flight at most (= what the server really runs at once). A caller WAITS for a slot within its budget;
#     one whose budget ends before it got a slot never sends anything (no wasted computation, nothing queued behind it)
#   - once sent, the request is never abandoned: it finishes in its own thread and its vectors go into the cache (the next
#     caller asking the same text gets them at once); the caller still returns at its own deadline
#   - urgent callers (a reply being prepared, its cue, the send gate: URGENT.on) go first - background callers wait while an
#     urgent one is waiting
SLOT_DIR = os.path.join(HERE, "emb_slots")
SLOTS = 1
URGENT = threading.local()


def _urgent():
    try:
        import sys as _sys
        _rw = _sys.modules.get("robot_warm")
        return bool(getattr(URGENT, "on", False) or getattr(_CUE, "on", False)
                    or (_rw and (getattr(_rw._TL, "replying", False) or getattr(_rw._TL, "member", False))))
    except Exception:
        return bool(getattr(URGENT, "on", False))


def _urgent_waiting():
    try:
        now = time.time()
        return any(n.startswith("u_") and now - os.path.getmtime(os.path.join(SLOT_DIR, n)) < 20 for n in os.listdir(SLOT_DIR))
    except Exception:
        return False


def _take_slot(deadline, urgent):
    """-> slot file path, or None when the deadline came first (then nothing is sent)"""
    os.makedirs(SLOT_DIR, exist_ok=True)
    mark = os.path.join(SLOT_DIR, "u_%d_%d" % (os.getpid(), threading.get_ident())) if urgent else None
    try:
        while True:
            if mark:
                open(mark, "w").close()           # touched while waiting: background callers step back
            if urgent or not _urgent_waiting():
                for i in range(SLOTS):
                    f = os.path.join(SLOT_DIR, "slot%d" % i)
                    try:
                        fd = os.open(f, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                        os.write(fd, ("%d %f" % (os.getpid(), time.time())).encode())
                        os.close(fd)
                        return f
                    except FileExistsError:
                        try:
                            if time.time() - os.path.getmtime(f) > 200:      # a holder that crashed (requests end at 150 s)
                                os.remove(f)
                        except Exception:
                            pass
                    except Exception:
                        return None
            if time.time() >= deadline:
                return None
            time.sleep(0.1 if urgent else 0.25)
    finally:
        if mark:
            try:
                os.remove(mark)
            except Exception:
                pass


BG_CHUNK = 4


def _ollama(texts, timeout, keys=None):
    """2026-12-24 (owner latency audit: a reply's 5-character check waited 17.9 s behind a background bulk request already
    running - urgent callers go first in the queue but cannot stop a request in flight): background work is sent in small
    pieces, one slot each, so a reply waits for one small piece at most, never for a whole bulk batch"""
    if len(texts) <= BG_CHUNK or _urgent():
        return _ollama1(texts, timeout, keys)
    t0, out = time.time(), []
    for i in range(0, len(texts), BG_CHUNK):
        left = timeout - (time.time() - t0)
        if left <= 0.5:
            raise TimeoutError("timed out between background pieces (%d of %d done)" % (len(out), len(texts)))
        E = _ollama1(texts[i:i + BG_CHUNK], left, keys[i:i + BG_CHUNK] if keys else None)
        if not E:
            return None
        out += E
    return out


def _ollama1(texts, timeout, keys=None):
    _calm()
    t0 = time.time()
    urgent = _urgent()
    slot = _take_slot(t0 + max(0.5, timeout), urgent)
    if not slot:
        raise TimeoutError("busy: no free slot in %.1fs (not sent)" % (time.time() - t0))
    # keep_alive -1: the model stays loaded (~1.2 GB RAM, owner OK 21/11) - a cold load is 9 s, longer than a reply can wait
    body = json.dumps({"model": OLLAMA_MODEL, "input": [_norm(t) for t in texts], "keep_alive": -1}).encode("utf-8")
    box, done = {}, threading.Event()

    def work():
        try:
            rq = urllib.request.Request(OLLAMA, data=body, headers={"Content-Type": "application/json"})
            out = json.loads(urllib.request.urlopen(rq, timeout=150).read().decode("utf-8"))
            E = out.get("embeddings") or []
            box["E"] = E if len(E) == len(texts) else None
        except Exception as e:
            box["err"] = e
        finally:
            try:
                os.remove(slot)
            except Exception:
                pass
            done.set()
            if box.get("late") and box.get("E") and keys:     # the caller left: the answer still serves the next one
                try:
                    with _LK:
                        c = _db()
                        for k, v in zip(keys, box["E"]):
                            c.execute("INSERT OR REPLACE INTO v VALUES (?,?,?,?,?)", (k, OLLAMA_MODEL, len(v), _pack(v), time.time()))
                        c.commit()
                        c.close()
                except Exception:
                    pass
    threading.Thread(target=work, daemon=True).start()
    if not done.wait(max(0.5, timeout - (time.time() - t0))):
        box["late"] = True
        raise TimeoutError("timed out (still computing, kept for the cache)")
    if box.get("err"):
        raise box["err"]
    return box.get("E")


def _openai(texts, timeout, keys=None):
    k = os.environ.get("OPENAI_API_KEY")
    if not k:
        return None
    body = json.dumps({"model": OPENAI_MODEL, "input": [_norm(t) for t in texts]}).encode("utf-8")
    rq = urllib.request.Request("https://api.openai.com/v1/embeddings", data=body,
                                headers={"Content-Type": "application/json", "Authorization": "Bearer " + k})
    out = json.loads(urllib.request.urlopen(rq, timeout=timeout).read().decode("utf-8"))
    D = sorted(out.get("data") or [], key=lambda x: x.get("index", 0))
    return [x["embedding"] for x in D] if len(D) == len(texts) else None


def backend():
    """the model to use now: the local one unless it is known down, then OpenAI, else None"""
    now = time.time()
    if now >= _DOWN.get("ollama", 0):
        return OLLAMA_MODEL
    if now >= _DOWN.get("openai", 0) and os.environ.get("OPENAI_API_KEY"):
        return OPENAI_MODEL
    return None


def embed(texts, model=None, timeout=60):
    """vectors for texts with ONE model (cached) -> (model, [vec...]) or (None, None)"""
    texts = [str(t or "") for t in texts]
    model = model or backend()
    if not model or not texts:
        return None, None
    keys = [_key(model, t) for t in texts]
    have = {}
    with _LK:
        c = _db()
        for k in set(keys):
            r = c.execute("SELECT dim, vec FROM v WHERE k=?", (k,)).fetchone()
            if r:
                have[k] = _unpack(r[1], r[0])
        c.close()
    miss = [i for i, k in enumerate(keys) if k not in have]
    # 2026-12-05 (speed): the same text already on its way (prime at message arrival) - wait for THAT answer instead of
    # queueing a second identical request behind it (the views cue timed out at 2 s on every reply this way)
    _wait = [_INFL[keys[i]] for i in miss if keys[i] in _INFL]
    if _wait:
        _t0w = time.time()
        for ev in _wait:
            ev.wait(max(0.05, timeout - (time.time() - _t0w)))
        with _LK:
            c = _db()
            for i in miss:
                r = c.execute("SELECT dim, vec FROM v WHERE k=?", (keys[i],)).fetchone()
                if r:
                    have[keys[i]] = _unpack(r[1], r[0])
            c.close()
        miss = [i for i, k in enumerate(keys) if k not in have]
        # 12-23 night: the wait for an identical request used to eat the budget down to 0.5 s ("SLOW (0s)" lines) - the
        # rest still gets a fair try (the gate above never sends what cannot be answered in time anyway)
        timeout = max(min(timeout, 3.0), timeout - (time.time() - _t0w))
    # 2026-12-05 (speed, measured: one line = ~2 s on this CPU; a reply's cue waited 28-65 s behind preocc / implicit / world
    # / background learning): while a reply is being prepared (hold), a call that is not that reply's own waits its turn
    try:
        import sys as _sys
        _rw = _sys.modules.get("robot_warm")
        _in_reply = bool(_rw and (getattr(_rw._TL, "replying", False) or getattr(_rw._TL, "member", False)))
    except Exception:
        _in_reply = False
    if miss and not getattr(_CUE, "on", False) and not _in_reply:
        _hw = time.time()
        while time.time() < _held_until() and time.time() - _hw < (90 if _BGP else 30):
            time.sleep(0.3)
    _mine = {}
    for i in miss:
        if keys[i] not in _INFL:
            _mine[keys[i]] = _INFL[keys[i]] = threading.Event()
    if miss:
        try:
            fn = _ollama if model == OLLAMA_MODEL else _openai
            _tq = time.time()
            if not _BGP and len(miss) > CHUNK and not getattr(_CUE, "on", False) and not _in_reply:
                # 2026-12-09 (owner review point 2, measured in kino_recall.log: one call of 100-200 texts ran 170 s on 12-08
                # and 301 s on 12-09 - University retention / learning in the app lane - and every reply's cue queued behind
                # it on the one local model): a bulk call goes in small pieces, the hold re-checked before each, so a reply
                # waits at most one piece (~CHUNK x 2 s), never the whole batch
                E = []
                for j in range(0, len(miss), CHUNK):
                    _hw2 = time.time()
                    while time.time() < _held_until() and time.time() - _hw2 < 90:
                        time.sleep(0.3)
                    _e1 = fn([texts[i] for i in miss[j:j + CHUNK]], max(30, timeout * CHUNK / float(len(miss))),
                             [keys[i] for i in miss[j:j + CHUNK]])
                    if not _e1:
                        E = None
                        break
                    E += _e1
            elif _BGP and len(miss) > 1 and not getattr(_CUE, "on", False):
                # 2026-12-05 (worker split, measured: a worker's 2-text call ran 12.5 s and a reply's views cue timed out
                # behind it, twice in one probe): in a background worker, one text per call, the hold re-checked before each
                # - a reply arriving waits at most one line (~2 s), never a whole batch
                E = []
                for i in miss:
                    _hw2 = time.time()
                    while time.time() < _held_until() and time.time() - _hw2 < 90:
                        time.sleep(0.3)
                    _e1 = fn([texts[i]], timeout, [keys[i]])
                    if not _e1:
                        E = None
                        break
                    E += _e1
            else:
                E = fn([texts[i] for i in miss], timeout, [keys[i] for i in miss])
            try:                                   # 2026-12-05 (speed: a 1-line cue took 28-65 s): who fills the model's queue
                import traceback as _tb
                _who = [f.name + "@" + os.path.basename(f.filename) for f in _tb.extract_stack()[:-1]
                        if not f.filename.endswith("kino_recall.py")][-1:]
                _log("CALL %d texts %d chars %.1fs [%s] by %s" % (len(miss), sum(len(texts[i]) for i in miss), time.time() - _tq, os.environ.get("KINO_LANE") or "app",
                                                            ",".join(_who) or "kino_recall"))
            except Exception:
                pass
            if not E:
                raise RuntimeError("no vectors")
        except Exception as e:
            # a slow answer (the model loading, a busy CPU) is not an outage: only a refused/failed call takes it out
            if "timed out" in str(e).lower() or "timeout" in type(e).__name__.lower():
                _log("SLOW %s (%ds) [%s]: %s" % (model, timeout, os.environ.get("KINO_LANE") or "app", str(e)[:120]))
            else:
                _DOWN["ollama" if model == OLLAMA_MODEL else "openai"] = time.time() + 600
                _log("DOWN %s: %s" % (model, str(e)[:160]))
            for k_, ev_ in _mine.items():
                _INFL.pop(k_, None); ev_.set()
            return None, None
        with _LK:
            c = _db()
            for i, v in zip(miss, E):
                have[keys[i]] = v
                c.execute("INSERT OR REPLACE INTO v VALUES (?,?,?,?,?)", (keys[i], model, len(v), _pack(v), time.time()))
            c.commit()
            c.close()
        for k_, ev_ in _mine.items():
            _INFL.pop(k_, None); ev_.set()
    return model, [have[k] for k in keys]


def cached(texts, model):
    """the vectors already known for these texts (no model call) -> {index: vec}"""
    out = {}
    with _LK:
        c = _db()
        for i, t in enumerate(texts):
            r = c.execute("SELECT dim, vec FROM v WHERE k=?", (_key(model, t),)).fetchone()
            if r:
                out[i] = _unpack(r[1], r[0])
        c.close()
    return out


def _known(texts, model):
    """2026-12-09 (owner review point 2: scoring must not grow with the store): the known vectors of texts in ONE query per
    500 keys, as a normalised numpy matrix -> (indexes, matrix) or ([], None). numpy cosine, no per-block Python loop."""
    import numpy as np
    keys = [_key(model, t) for t in texts]
    got = {}
    with _LK:
        c = _db()
        try:
            U = list(dict.fromkeys(keys))
            for j in range(0, len(U), 500):
                part = U[j:j + 500]
                for k, dim, vec in c.execute("SELECT k, dim, vec FROM v WHERE k IN (%s)" % ",".join("?" * len(part)), part):
                    got[k] = np.frombuffer(vec, dtype=np.float32, count=dim)
        finally:
            c.close()
    idx = [i for i, k in enumerate(keys) if k in got]
    if not idx:
        return [], None
    M = np.vstack([got[keys[i]] for i in idx]).astype(np.float64)
    M /= (np.linalg.norm(M, axis=1, keepdims=True) + 1e-12)
    return idx, M


def _cos(a, b):
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0


_CUE = threading.local()      # this thread is computing a reply's cue (scores) - it never waits for the hold
_PRIO = {"until": 0.0}        # a reply is being prepared: the background learning waits (one model, one queue)


CHUNK = 4                     # 2026-12-09: the largest piece a non-reply call sends to the model at once (app lane)
_BGP = bool(os.environ.get("KINO_LANE"))    # this process is a background worker (cognition/operations/trading): replies go first
HOLD_FILE = os.path.join(HERE, "workers", "recall_hold.txt")     # 2026-12-05 (worker split): the hold, seen by every process


def hold(seconds=20):
    _PRIO["until"] = time.time() + seconds
    try:
        os.makedirs(os.path.dirname(HOLD_FILE), exist_ok=True)
        with open(HOLD_FILE, "w") as f:
            f.write("%.1f" % _PRIO["until"])
    except Exception:
        pass


_HF = {"t": 0.0, "v": 0.0}


def _held_until():
    """this process's hold, or another process's (a reply being prepared in the app while a worker wants the model)"""
    now = time.time()
    if now - _HF["t"] > 0.25:
        _HF["t"] = now
        try:
            _HF["v"] = float(open(HOLD_FILE).read().strip() or 0)
        except Exception:
            _HF["v"] = 0.0
    return max(_PRIO["until"], _HF["v"])


def _fill_bg(texts, model):
    if _BG["busy"]:
        return
    _BG["busy"] = True

    def run():
        try:
            # 2026-11-21 (live test: a Spanish question timed out behind 28 blocks being learned -> word fallback -> he
            # forgot his own film tastes): small batches, and never while a reply is being prepared
            for i in range(0, len(texts), 2):
                _hw = time.time()
                while time.time() < _held_until() and time.time() - _hw < 60:
                    time.sleep(0.5)
                embed(texts[i:i + 2], model=model, timeout=120)
        except Exception:
            pass
        finally:
            _BG["busy"] = False
    threading.Thread(target=run, daemon=True).start()


def prime(cue):
    """their message just arrived: embed it now (the reply will find it cached) - called from the read pass"""
    if not str(cue or "").strip():
        return
    hold(25)

    def _p():
        _CUE.on = True                         # the reply's own cue: never waits for the hold
        embed([cue], timeout=30)
    threading.Thread(target=_p, daemon=True).start()


def known(texts, model=None):
    """2026-12-16: which of these texts already have a vector (no model call); the missing ones are learned in the background,
    so a caller in a hurry can compare against what is known now and the rest is ready next time"""
    texts = [str(t or "") for t in texts]
    model = model or backend()
    if not model or not texts:
        return [False] * len(texts)
    with _LK:
        c = _db()
        out = [bool(c.execute("SELECT 1 FROM v WHERE k=?", (_key(model, t),)).fetchone()) for t in texts]
        c.close()
    miss = [t for t, k in zip(texts, out) if not k and t.strip()]
    if miss:
        try:
            _fill_bg(miss, model)
        except Exception:
            pass
    return out


def similar(a, B, timeout=8.0):
    """2026-11-22 (owner: "no word matching search or regular expression - not trustworthy in a multi-language app"): how
    close in MEANING text a is to each text of B (0..1), any language - the multilingual embedding, cached. None when no
    embedding backend answers: the caller then decides nothing (it never falls back to matching words)."""
    B = [str(b or "") for b in B]
    if not str(a or "").strip() or not B:
        return None
    m, V = embed([a] + B, timeout=timeout)
    if not V or len(V) != len(B) + 1:
        return None
    return [_cos(V[0], v) for v in V[1:]]


def same(a, b, bar=0.85, timeout=6.0):
    """do these two short texts MEAN the same thing (any language)? The very same sentence: yes. Otherwise the multilingual
    embedding decides; when it does not answer, the answer is no - words are never matched (owner rule 2026-11-22)."""
    na, nb = " ".join(str(a or "").lower().split()), " ".join(str(b or "").lower().split())
    if not na or not nb:
        return False
    if na == nb:
        return True
    try:
        sim = similar(a, [b], timeout=timeout)
    except Exception:
        sim = None
    return bool(sim) and sim[0] >= bar


# 2026-12-08 (word-matching batch 2): the three distances the mind modules share, measured on bge-m3 with real texts -
# unrelated sentences sit at 0.32-0.53, the same thing said another way or in another language at 0.64-0.71, the same
# sentence reworded at 0.9. Nobody matches words any more: they ask one of these.
SAME, ALIKE, ABOUT = 0.80, 0.70, 0.60     # two different appointments: 0.76; the same one reworded: 0.84-0.90


def _n(t):
    return " ".join(str(t or "").lower().split())


def close(a, B, bar=ABOUT, timeout=8.0):
    """which texts of B speak of the same thing as a (any language) -> [bool per text]. The very same sentence: yes.
    When no embedding answers, nothing else is close - the caller decides nothing (never a word match)."""
    B = [str(b or "") for b in B]
    na = _n(a)
    out = [bool(na) and _n(b) == na for b in B]
    if not na or not B:
        return out
    try:
        sim = similar(a, B, timeout=timeout)
    except Exception:
        sim = None
    if sim:
        out = [o or s >= bar for o, s in zip(out, sim)]
    return out


def pieces(text, cap=12):
    """a message cut where a person pauses (lines, sentence ends): structure, not meaning. The whole comes first."""
    whole = " ".join(str(text or "").split())
    P = [p.strip() for p in re.split(r"[\n\r]+|(?<=[.!?。！？…])\s+", str(text or "")) if len(p.strip()) >= 8]
    return ([whole[:600]] if whole else []) + (P[-cap:] if len(P) > 1 else [])


def spoken(whats, text, bar=ABOUT, timeout=12.0, asking=False):
    """which of these things does the message speak of, in its own words (any language) -> [bool per thing].
    asking=True: only the parts of the message that are questions count (the question mark - punctuation, not words).
    No embedding answer: none (decide nothing)."""
    whats = [str(w or "") for w in whats]
    P = pieces(text)
    if asking:
        P = [p for p in P[1:] or P if p.rstrip().endswith(("?", "？", "؟", ";"))]
    if not whats or not P:
        return [False] * len(whats)
    try:
        m, V = embed(whats + P, timeout=timeout)
    except Exception:
        V = None
    if not V or len(V) != len(whats) + len(P):
        return [False] * len(whats)
    pv = V[len(whats):]
    return [bool(w.strip()) and max(_cos(v, q) for q in pv) >= bar for w, v in zip(whats, V)]


def rank(cue, blocks, wait_s=0.8):
    """for the reply's path: how close each block is to the cue (0-1) from vectors already known; an unknown block is 0.0
    now and learned in the background for the next turn"""
    blocks = [str(b or "") for b in blocks]
    try:
        sc = scores(cue, blocks, wait_s=wait_s) if blocks else None
    except Exception:
        sc = None
    if sc is None and str(cue or "").strip():
        prime(cue)                               # not in time for this reply: known for the next one
    return [float((sc or {}).get(i, 0.0)) for i in range(len(blocks))]


def scores(cue, blocks, wait_s=3.0):
    """similarity of each memory block to the cue -> {index: 0..1} (only blocks with a known vector), or None when no
    embedding backend answers in time (the caller then uses word overlap)"""
    model = backend()
    if not model or not str(cue or "").strip():
        return None
    t0 = time.time()
    hold(20)
    _CUE.on = True
    try:
        m, cv = embed([cue], model=model, timeout=wait_s)
    finally:
        _CUE.on = False
    if not cv:
        _fill_bg(list(blocks), model)              # warm the model and learn the blocks for the next turn
        return None
    try:
        import numpy as np
        idx, M = _known(blocks, m)
        q = np.asarray(cv[0], dtype=np.float64)
        q /= (np.linalg.norm(q) + 1e-12)
        out = dict(zip(idx, (M @ q).tolist())) if idx else {}
    except ImportError:
        known = cached(blocks, m)
        out = {i: _cos(cv[0], v) for i, v in known.items()}
    miss = list(dict.fromkeys(b for i, b in enumerate(blocks) if i not in out))
    if miss:
        _fill_bg(miss, m)
    _log("SCORE %s cue %.1fs, %d/%d blocks known" % (m, time.time() - t0, len(out), len(blocks)))
    return out


def warm():
    """at app start: load the model and learn nothing else (a reply then never pays the cold load)"""
    threading.Thread(target=lambda: embed(["warm up"], timeout=120), daemon=True).start()
