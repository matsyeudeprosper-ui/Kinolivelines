"""kino_jetstream - 2026-12-19 (owner: "move from periodically searching for customers to continuously detecting genuine
commercial demand as it appears worldwide"): every new Bluesky post, in every language, read live from the free public
Jetstream; a light local multilingual model on this VPS picks the few that may be someone asking for paid help; those go to
his own judgement (kino_demand.hunt: cheap read, then his real qualification against the catalogue, the money check, the
lead store) at once - not at the next 15-min search round.

Design (measured on this VPS 12-19, see review/stream/BENCHMARK.md):
  - the stream: ~43 posts/s (3.7 M/day), ~25/s top-level with text. A transformer on each post is too heavy here
    (multilingual-e5-small int8: 5 posts/s on 4 threads), so two stages:
      1. a STATIC multilingual embedding (model2vec potion-multilingual-128M: token vectors averaged, no network) on every
         top-level post - meaning, any language, ~1 ms of CPU a post. Kept: the top S1_RATE of the running score.
      2. multilingual-e5-small (1 thread) re-reads only those - the best go to his judgement, at the pace his reading
         budget allows (the demand lane ceiling, shared with the search hunt).
  - meaning is never matched by words (owner rule 11-22): scores are closeness to examples of what a customer's post and a
    non-customer's post look like - examples HIS model writes from the catalogue (refreshed daily, any language) plus the
    posts he himself judged (learned: a real request becomes an example of one, a seller/no a counter-example).
  - the search hunt keeps running (kino_demand.loop): the same `seen` ledger and the same opp ids (kino_demand._to_income)
    mean a post is judged once and offered once, whichever way it was found. Every communication gate stays where it was
    (kino_income / kino_agenda / kino_friends): this only finds.
  - its own process (BELOW_NORMAL priority, 1 thread each for numpy/onnx), started and restarted by the app's supervisor
    while robots/workers/jetstream.on exists; reconnects by itself (backoff, 4 servers, resumes from its cursor); bounded
    queues (oldest dropped and counted); slows itself when the machine is busy - never in the way of a conversation.
  - measures: received, top-level, scored, passed each stage, dropped, forwarded, judged maybe, qualified, put on his
    agenda, latency (posted -> scored -> judged), CPU, RAM, languages, its share of the cost -> kino_jetstream_stats.json;
    review/stream/jetstream_report.py compares it with the search hunt.
"""
import os
import sys

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import collections   # noqa: E402
import ctypes        # noqa: E402
import heapq         # noqa: E402
import json          # noqa: E402
import random        # noqa: E402
import struct        # noqa: E402
import threading     # noqa: E402
import time          # noqa: E402
import urllib.parse  # noqa: E402
import urllib.request  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
STORE = os.path.join(HERE, "kino_jetstream.json")             # anchors, learned examples, cursor
STATS = os.path.join(HERE, "kino_jetstream_stats.json")       # hourly counters (7 days) + live health
MODEL = os.path.join(HERE, "kino_jetstream_model.npz")        # 12-19: the live classifiers + threshold (validation reads it)
SAMPLE = os.path.join(HERE, "kino_jetstream_sample.json")     # 12-19: random stream posts + filter verdicts (local only, audits)
LOG = os.path.join(HERE, "kino_jetstream.log")
OFF = os.path.join(HERE, "JETSTREAM_OFF.flag")               # pause (it stays connected=no: reader stops too)
WORKERS = os.path.join(HERE, "workers")
STOP = os.path.join(WORKERS, "jetstream.stop")
MODELS = os.environ.get("KINO_MODELS", "C:/ProgramData/kino_models")
STATIC_DIR = os.path.join(MODELS, "potion_ml")
FINE_DIR = os.path.join(MODELS, "me5small")

HOSTS = ["jetstream2.us-east.bsky.network", "jetstream1.us-east.bsky.network",
         "jetstream1.us-west.bsky.network", "jetstream2.us-west.bsky.network"]
RAW_MAX = 20000          # posts waiting to be scored (oldest dropped when the machine cannot keep up - counted)
S1_RATE = 0.02           # share of top-level posts the static model passes on (running quantile of its own scores)
S2_MAX = 3000            # candidates waiting for the fine model
PEND_MAX = 400           # scored candidates waiting for his judgement (best kept)
CAND_KEEP_S = 3 * 3600   # a request older than this is no longer "as it appears"
FORWARD_EVERY_S = 300    # the longest a candidate waits for his judgement
FORWARD_TICK_S = 15      # 12-23 (owner: no artificial waiting): a full batch of fresh candidates goes at once ...
FORWARD_GAP_S = 60       # ... at most once a minute; the money pacing (_room) is unchanged
FRESH_PEND_S = 600
FORWARD_MAX = 24         # posts a judgement round (kino_demand.READ_MAX is 24)
STREAM_SHARE = 0.7       # share of the demand lane ceiling the stream may pace itself to (the search hunt keeps the rest)
MIN_FINE = 0.25          # fine classifier probability below which a candidate is never forwarded
TRAIN_EVERY_S = 1800     # the classifiers retrain on the newest stream sample and his newest judgements
CPU_BUSY = 85.0          # machine CPU % above which scoring slows down
LEARN_MAX = 300          # learned examples kept per side
ANCHOR_EVERY_S = 24 * 3600
CURSOR_MAX_GAP_S = 3600  # after a longer outage it resumes live (older posts are no longer fresh)

_LOCK = threading.Lock()
_RAW = collections.deque()
_S2 = collections.deque()
_PEND = []                                                   # heap of (-score, n, post)
_SCORES = collections.deque(maxlen=20000)
_FSCORES = collections.deque(maxlen=5000)
_LIVE = {"t0": time.time(), "connected": False, "host": "", "cursor": 0, "reconnects": 0, "thr": None, "busy_slow": 0,
         "cpu_sys": None, "cpu_proc": None, "rss_mb": None, "lag_s": None, "raw_q": 0, "s2_q": 0, "pend": 0, "err": ""}
_N = [0]
SAMPLE_P, SAMPLE_P2, SAMPLE_MAX = 0.002, 0.05, 1500         # ~1 in 500 top-level posts; 1 in 20 the fine model turned down
_SAMP = {"rand": collections.deque(maxlen=SAMPLE_MAX), "s2_drop": collections.deque(maxlen=500)}


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), line))
    except Exception:
        pass


def _st():
    return __import__("kino_state")


# ------------------------------------------------------------------------------------------------ counters
_C = collections.Counter()
_LANG = collections.Counter()           # top-level posts by language
_LANG_C = collections.Counter()         # forwarded candidates by language
_LAT = collections.defaultdict(list)    # latency samples (s)


def _bump(k, n=1):
    with _LOCK:
        _C[k] += n


def _flush_stats():
    """hourly buckets (7 days) + the live state -> STATS"""
    with _LOCK:
        c, l1, l2, lat = dict(_C), dict(_LANG), dict(_LANG_C), {k: list(v) for k, v in _LAT.items()}
        _C.clear(), _LANG.clear(), _LANG_C.clear(), _LAT.clear()
    hour = time.strftime("%Y-%m-%d %H", time.gmtime())

    def f(d):
        H = d.setdefault("hours", {})
        b = H.setdefault(hour, {"c": {}, "lang": {}, "lang_fwd": {}, "lat": {}})
        for k, v in c.items():
            b["c"][k] = b["c"].get(k, 0) + v
        for k, v in l1.items():
            b["lang"][k] = b["lang"].get(k, 0) + v
        for k, v in l2.items():
            b["lang_fwd"][k] = b["lang_fwd"].get(k, 0) + v
        for k, v in lat.items():
            b["lat"][k] = (b["lat"].get(k, []) + v)[-400:]
        b["cpu_proc"] = (b.get("cpu_proc") or []) + ([round(_LIVE["cpu_proc"], 1)] if _LIVE["cpu_proc"] is not None else [])
        b["cpu_sys"] = (b.get("cpu_sys") or []) + ([round(_LIVE["cpu_sys"], 1)] if _LIVE["cpu_sys"] is not None else [])
        b["rss_mb"] = max(b.get("rss_mb") or 0, _LIVE["rss_mb"] or 0)
        for k in sorted(H)[:-24 * 7]:
            H.pop(k, None)
        d["live"] = dict(_LIVE, t=time.time(), thr=_LIVE["thr"])
    _st().update(STATS, f, default=dict)
    with _LOCK:
        smp = {k: list(v) for k, v in _SAMP.items()}

    def g(d):                                   # merged with what an earlier run kept, newest SAMPLE_MAX per kind
        for k, v in smp.items():
            have = {x.get("url") for x in d.get(k) or []}
            d[k] = ((d.get(k) or []) + [x for x in v if x.get("url") not in have])[-(SAMPLE_MAX if k == "rand" else 500):]
        d["t"] = time.time()
    if any(smp.values()):
        _st().update(SAMPLE, g, default=dict)


# ------------------------------------------------------------------------------------------------ machine
class _FT(ctypes.Structure):
    _fields_ = [("lo", ctypes.c_ulong), ("hi", ctypes.c_ulong)]


def _ft(x):
    return (x.hi << 32) | x.lo


def _sys_times():
    i, k, u = _FT(), _FT(), _FT()
    ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u))
    return _ft(i), _ft(k) + _ft(u)


def _rss_mb():
    try:
        class PMC(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong), ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t), ("a", ctypes.c_size_t), ("b", ctypes.c_size_t),
                        ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                        ("e", ctypes.c_size_t)]
        c = PMC()
        c.cb = ctypes.sizeof(PMC)
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
        ctypes.windll.psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb)
        return round(c.PagefileUsage / 1048576.0, 1)       # private bytes (the mapped model file is shared, not counted)
    except Exception:
        return None


def _below_normal():
    try:
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32.SetPriorityClass(ctypes.c_void_p(k32.GetCurrentProcess()), 0x00004000)   # BELOW_NORMAL_PRIORITY_CLASS
    except Exception:
        pass


def _machine_loop():
    last_s, last_p, last_t = _sys_times(), time.process_time(), time.time()
    ncpu = os.cpu_count() or 1
    while True:
        time.sleep(5)
        try:
            s, p, t = _sys_times(), time.process_time(), time.time()
            di, dt = s[0] - last_s[0], s[1] - last_s[1]
            _LIVE["cpu_sys"] = 100.0 * (1 - di / dt) if dt > 0 else None
            _LIVE["cpu_proc"] = 100.0 * (p - last_p) / max(1e-6, (t - last_t) * ncpu)    # % of the whole machine
            last_s, last_p, last_t = s, p, t
            _LIVE["rss_mb"] = _rss_mb()
            _LIVE["raw_q"], _LIVE["s2_q"], _LIVE["pend"] = len(_RAW), len(_S2), len(_PEND)
        except Exception:
            pass


# ------------------------------------------------------------------------------------------------ the two local models
class Static(object):
    """model2vec: mean of the token vectors (memory-mapped, shared by the OS cache), normalised"""

    def __init__(self, d=STATIC_DIR):
        import numpy as np
        from tokenizers import Tokenizer
        self.np = np
        self.tok = Tokenizer.from_file(os.path.join(d, "tokenizer.json"))
        self.tok.no_padding()
        self.tok.enable_truncation(256)
        p = os.path.join(d, "model.safetensors")
        with open(p, "rb") as f:
            n = struct.unpack("<Q", f.read(8))[0]
            h = json.loads(f.read(n))
        e = h["embeddings"]
        self.E = np.memmap(p, dtype=np.float32, mode="r", offset=8 + n + e["data_offsets"][0], shape=tuple(e["shape"]))
        self.unk = self.tok.token_to_id("<unk>")

    def enc(self, texts):
        np = self.np
        out = np.zeros((len(texts), self.E.shape[1]), dtype=np.float32)
        for i, e in enumerate(self.tok.encode_batch([str(t) for t in texts], add_special_tokens=False)):
            ids = [x for x in e.ids if x != self.unk]
            if ids:
                v = self.E[ids].mean(0)
                out[i] = v / (np.linalg.norm(v) + 1e-9)
        return out


class Fine(object):
    """multilingual-e5-small (int8 ONNX, one thread), mean pooling over the attention mask, normalised"""

    def __init__(self, d=FINE_DIR):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.np = np
        so = ort.SessionOptions()
        so.intra_op_num_threads, so.inter_op_num_threads = 1, 1
        self.s = ort.InferenceSession(os.path.join(d, "model_quantized.onnx"), so, providers=["CPUExecutionProvider"])
        self.names = [i.name for i in self.s.get_inputs()]
        self.tok = Tokenizer.from_file(os.path.join(d, "tokenizer.json"))
        self.tok.enable_truncation(128)

    def enc(self, texts, B=8):
        np = self.np
        texts = ["query: " + str(t) for t in texts]
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))   # similar lengths together: less padding
        out = np.zeros((len(texts), 384), dtype=np.float32)
        for k in range(0, len(order), B):
            idx = order[k:k + B]
            self.tok.enable_padding()
            e = self.tok.encode_batch([texts[i] for i in idx])
            ids = np.array([x.ids for x in e], dtype=np.int64)
            am = np.array([x.attention_mask for x in e], dtype=np.int64)
            feed = {"input_ids": ids, "attention_mask": am}
            if "token_type_ids" in self.names:
                feed["token_type_ids"] = np.zeros_like(ids)
            h = self.s.run(None, feed)[0]
            m = am[:, :, None].astype(np.float32)
            v = (h * m).sum(1) / np.maximum(m.sum(1), 1e-9)
            out[idx] = v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-9)
        return out


# ------------------------------------------------------------------------------------------------ what a customer looks like
# The SEED: a few examples in several languages so it works before his model has written its own. Examples of MEANING for
# a closeness score (the multilingual model places any language near them) - never words looked for in a post.
SEED_POS = [
    "I need someone to build a website for my small business, will pay",
    "Can anyone fix my website? The contact form stopped working",
    "Looking for someone to design a flyer for our event, paid",
    "Need help cleaning up a messy Excel spreadsheet, happy to pay",
    "Who can make me a simple landing page this week?",
    "I'll pay someone to automate this boring task for me",
    "Need a freelancer to fix a bug in my app",
    "Can someone help me fill in this online form? I'm lost",
    "Looking for someone to find suppliers for my shop",
    "My site looks broken on mobile, anyone can fix it?",
    "ホームページを作ってくれる人を探しています。有償でお願いします",
    "サイトの不具合を直せる方いませんか？謝礼お支払いします",
    "Preciso de alguém para criar um site para o meu negócio",
    "Busco a alguien que me haga una página web, pago",
    "Je cherche quelqu'un pour refaire mon site, rémunéré",
    "Suche jemanden, der mir eine Webseite erstellt, gegen Bezahlung",
    "웹사이트 만들어 주실 분 구합니다 (유료)",
    "Butuh jasa buat website untuk usaha saya",
]
SEED_NEG = [
    "I build websites for small businesses, DM me for a quote",
    "Commissions open! Price list in my bio",
    "We're hiring a full-time senior software engineer, apply on our site",
    "Just launched my new website, check it out",
    "What a beautiful sunset today",
    "Breaking news: the government announced new measures",
    "Anyone else think this movie was overrated?",
    "Need a hug today honestly",
    "Here is a thread on how to build your first website",
    "Follow for daily tips about marketing",
    "依頼受付中です！お気軽にどうぞ",
    "Vendo meus serviços de design, chama no direct",
]

ANCHOR_SYS = (
    "You are Kino, an AI who sells small digital services to anyone in the world. Your services (key: what, price):\n%s\n\n"
    "Write examples of short social-media posts, the way real people write them in their own language and culture:\n"
    "pos: 100 posts by someone who wants to HIRE or PAY someone (or asks who could do it for them) for one of these "
    "services - casual, short, as on Bluesky; varied services, varied ways of asking; many languages: about 40 English, "
    "15 Japanese, and the rest Portuguese, Spanish, German, French, Korean, Indonesian, Chinese, Thai, Turkish, Italian, "
    "Dutch, Polish, Arabic, Hindi, Tagalog, Vietnamese.\n"
    "neg: 60 posts that are NOT customers but could look close: people SELLING these services, salaried job ads, people "
    "sharing their own new site, tutorials, complaints with no wish to hire, art commissions open, asking for advice only, "
    "jokes - same languages.\n"
    "Answer ONLY JSON: {\"pos\": [\"...\"], \"neg\": [\"...\"]}")


def _ask_anchors():
    import re
    import kino_demand as KD
    import robot_warm as W
    raw = W.ask_text(ANCHOR_SYS % KD._catalogue(), "Write them now.", model="sonnet", timeout=180, log=LOG, warm=False) or ""
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        j = json.loads(m.group(0)) if m else {}
    except Exception:
        j = {}
    pos = [str(x)[:300] for x in j.get("pos") or [] if isinstance(x, str) and x.strip()]
    neg = [str(x)[:300] for x in j.get("neg") or [] if isinstance(x, str) and x.strip()]
    return (pos, neg) if len(pos) >= 15 and len(neg) >= 15 else None


def _logreg(X, y, w_pos, l2=1e-3, steps=400, lr=0.5):
    """a small logistic regression (numpy, full batch): the classifier on top of the embedding - learned from examples
    of meaning (his written customer posts, his own judgements) against the ordinary stream, never from words"""
    import numpy as np
    n, d = X.shape
    w, b = np.zeros(d, dtype=np.float32), 0.0
    sw = np.where(y > 0, w_pos, 1.0).astype(np.float32)
    sw = sw / sw.mean()
    for _ in range(steps):
        z = X @ w + b
        p = 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))
        g = (p - y) * sw
        w -= lr * (X.T @ g / n + l2 * w)
        b -= lr * float(g.mean())
    return w, b


class Scorer(object):
    """closeness to customer posts minus closeness to non-customer posts (mean of the 3 closest on each side)"""

    def __init__(self, static, fine=None, store=None, ask=None):
        self.S, self.F, self.store = static, fine, store or STORE
        self.ask = ask or _ask_anchors
        self.np = static.np
        self.v = 0
        self.bg_s = []                  # static vectors of random stream posts (the ordinary stream, the "no" side)
        self.bg_f = []                  # fine vectors of a smaller random sample
        self.lr_s = self.lr_f = None    # trained (w, b) once the background is big enough
        self.trained_t = 0
        self.rebuild()

    def _texts(self):
        d = _st().read(self.store, default=dict) or {}
        a = d.get("anchors") or {}
        L = d.get("learned") or {}
        pos = SEED_POS + list(a.get("pos") or []) + [x["text"] for x in L.get("pos") or []]
        neg = SEED_NEG + list(a.get("neg") or []) + [x["text"] for x in L.get("neg") or []]
        return pos, neg

    def rebuild(self):
        pos, neg = self._texts()
        self.sp, self.sn = self.S.enc(pos), self.S.enc(neg)
        if self.F is not None:
            self.fp, self.fn = self.F.enc(pos), self.F.enc(neg)
        self.v += 1
        self.sizes = (len(pos), len(neg))
        if getattr(self, "bg_s", None) and len(self.bg_s) >= 1000:
            self.train()

    BG_S, BG_F = 6000, 800

    def add_bg(self, Xs=None, texts_f=None):
        """keep a random sample of the ordinary stream (vectors only, no text)"""
        if Xs is not None:
            for v in Xs:
                if len(self.bg_s) < self.BG_S:
                    self.bg_s.append(v)
                else:
                    self.bg_s[random.randrange(self.BG_S)] = v
        if texts_f and self.F is not None:
            for v in self.F.enc(texts_f):
                if len(self.bg_f) < self.BG_F:
                    self.bg_f.append(v)
                else:
                    self.bg_f[random.randrange(self.BG_F)] = v

    def train(self):
        """the two classifiers: customer examples (+ learned) = yes; counter-examples, learned no's and the random stream = no"""
        np = self.np
        if len(self.bg_s) >= 1000:
            X = np.vstack([self.sp, self.sn, np.array(self.bg_s)])
            y = np.concatenate([np.ones(len(self.sp)), np.zeros(len(self.sn) + len(self.bg_s))]).astype(np.float32)
            self.lr_s = _logreg(X, y, w_pos=len(y) / max(1, len(self.sp)) * 0.5)
        if self.F is not None and len(self.bg_f) >= 300:
            X = np.vstack([self.fp, self.fn, np.array(self.bg_f)])
            y = np.concatenate([np.ones(len(self.fp)), np.zeros(len(self.fn) + len(self.bg_f))]).astype(np.float32)
            self.lr_f = _logreg(X, y, w_pos=len(y) / max(1, len(self.fp)) * 0.5)
        self.trained_t = time.time()

    def _lr(self, X, m):
        np = self.np
        w, b = m
        return 1.0 / (1.0 + np.exp(-np.clip(X @ w + b, -30, 30)))

    def _score(self, X, P, N, k=3):
        np = self.np
        if not len(X):
            return np.zeros(0)
        a = np.sort(X @ P.T, axis=1)[:, -k:].mean(1)
        b = np.sort(X @ N.T, axis=1)[:, -k:].mean(1)
        return a - b

    def s1(self, texts, X=None):
        X = self.S.enc(texts) if X is None else X
        return self._lr(X, self.lr_s) if self.lr_s is not None else self._score(X, self.sp, self.sn)

    def s2(self, texts):
        if self.F is None:
            return self.s1(texts)
        X = self.F.enc(texts)
        return self._lr(X, self.lr_f) if self.lr_f is not None else self._score(X, self.fp, self.fn)

    def refresh_anchors(self, now=None, force=False):
        now = now or time.time()
        d = _st().read(self.store, default=dict) or {}
        if not force and now - float((d.get("anchors") or {}).get("t") or 0) < ANCHOR_EVERY_S:
            return False
        got = self.ask()
        if not got:
            _log("ANCHORS his model gave none - keeping the old ones")
            _st().update(self.store, lambda x: (x.setdefault("anchors", {}).update(t=now - ANCHOR_EVERY_S + 3600)), default=dict)
            return False
        _st().update(self.store, lambda x: x.update(anchors={"t": now, "pos": got[0][:120], "neg": got[1][:120]}), default=dict)
        _log("ANCHORS his model wrote %d customer / %d non-customer examples" % (len(got[0]), len(got[1])))
        self.rebuild()
        return True

    def learn(self, pos=(), neg=()):
        """posts he judged become examples (a real request -> customer side; seller / nothing -> the other side)"""
        if not pos and not neg:
            return

        def f(d):
            L = d.setdefault("learned", {"pos": [], "neg": []})
            have = {x["text"] for x in L.get("pos", []) + L.get("neg", [])}
            for side, items in (("pos", pos), ("neg", neg)):
                for t in items:
                    if t and t not in have:
                        L.setdefault(side, []).append({"text": str(t)[:400], "t": time.time()})
                L[side] = L.get(side, [])[-LEARN_MAX:]
        _st().update(self.store, f, default=dict)
        self.rebuild()


def save_model(sc, thr, path=None):
    """the live classifiers and the stage-1 threshold they run with -> npz (local; validate_leads.py scores with exactly these)"""
    try:
        np = sc.np
        kw = {"thr": np.array([thr if thr is not None else np.inf]), "min_fine": np.array([MIN_FINE]), "t": np.array([time.time()])}
        if sc.lr_s is not None:
            kw["ws"], kw["bs"] = sc.lr_s[0], np.array([sc.lr_s[1]])
        if sc.lr_f is not None:
            kw["wf"], kw["bf"] = sc.lr_f[0], np.array([sc.lr_f[1]])
        tmp = (path or MODEL) + ".tmp.npz"
        np.savez(tmp, **kw)
        os.replace(tmp, path or MODEL)
    except Exception as e:
        _log("model save failed: %s" % str(e)[:120])


def examples(posts, leads):
    """what his judgement teaches the local model -> (pos, neg) texts.
    12-19 (owner): only a request his careful read AND the context check CONFIRMED as a paying customer teaches the customer
    side. A cheap 'help/pay' guess that the careful read turned down is never a positive; 'uncertain' teaches nothing."""
    pos, neg = [], []
    for p in posts:
        r = leads.get(p["url"]) or {}
        if str(r.get("klass") or "").startswith("confirmed"):
            pos.append(p["text"])
        elif r.get("klass") in ("noncommercial", "rejected") or r.get("scan") == "none" or r.get("seller"):
            neg.append(p["text"])
    return pos, neg


def purge_positives(store=None, leads=None):
    """12-19: drop every learned customer example that is not a CONFIRMED lead (the old loop let cheap guesses in) -> kept"""
    ok = {str(r.get("text") or "")[:400] for r in (leads or {}).values() if str(r.get("klass") or "").startswith("confirmed")}
    out = {}

    def f(d):
        L = d.setdefault("learned", {"pos": [], "neg": []})
        before = len(L.get("pos") or [])
        L["pos"] = [x for x in L.get("pos") or [] if str(x.get("text") or "")[:400] in ok]
        out.update(before=before, kept=len(L["pos"]), purged_t=time.time())
        d["purged"] = dict(out)
    _st().update(store or STORE, f, default=dict)
    return out


# ------------------------------------------------------------------------------------------------ the stream
def _post_of(m):
    """a Jetstream message -> a top-level post dict, or None (deletes, replies, empty) - structure only, never meaning"""
    if m.get("kind") != "commit":
        return None
    c = m.get("commit") or {}
    if c.get("operation") != "create" or c.get("collection") != "app.bsky.feed.post":
        return None
    r = c.get("record") or {}
    _bump("posts")
    if r.get("reply"):
        return None
    txt = str(r.get("text") or "").strip()
    if len(txt) < 20:
        return None
    did, rk = m.get("did"), c.get("rkey")
    try:
        import kino_demand as KD
        posted = KD._ts(r.get("createdAt")) or m["time_us"] / 1e6
    except Exception:
        posted = m.get("time_us", 0) / 1e6
    posted = min(posted, m.get("time_us", 0) / 1e6 or posted)      # a future createdAt never makes a post look fresher
    return {"src": "demand_stream", "where": "bluesky", "did": did, "who": "", "text": txt[:1500],
            "url": "at://%s/app.bsky.feed.post/%s" % (did, rk), "cid": c.get("cid"), "posted": posted,
            "seen_t": time.time(), "replies": 0, "q": "jetstream", "channel": "bsky_reply",
            "lang": str((r.get("langs") or [""])[0] or "")[:8].lower()}


def _push_raw(p):
    with _LOCK:
        if len(_RAW) >= RAW_MAX:
            _RAW.popleft()
            _C["dropped_raw"] += 1
        _RAW.append(p)
        _C["toplevel"] += 1
        _LANG[(p.get("lang") or "?")[:2]] += 1


def _reader():
    import asyncio
    import websockets
    d = _st().read(STORE, default=dict) or {}
    _LIVE["cursor"] = int(d.get("cursor") or 0)
    back = 1.0
    k = 0

    async def run(host):
        cur = _LIVE["cursor"]
        q = "wantedCollections=app.bsky.feed.post"
        if cur and time.time() - cur / 1e6 < CURSOR_MAX_GAP_S:
            q += "&cursor=%d" % (cur - 5 * 1000000)          # 5 s overlap: the seen ledger drops the doubles
        async with websockets.connect("wss://%s/subscribe?%s" % (host, q), max_size=2 ** 21, ping_interval=20,
                                      ping_timeout=30, open_timeout=20, close_timeout=5) as ws:
            _LIVE.update(connected=True, host=host, err="")
            _log("CONNECTED %s%s" % (host, " (resuming)" if "cursor" in q else ""))
            last_save = time.time()
            while True:
                if os.path.exists(OFF) or os.path.exists(STOP):
                    return
                raw = await asyncio.wait_for(ws.recv(), timeout=60)
                m = json.loads(raw)
                tu = int(m.get("time_us") or 0)
                if tu:
                    _LIVE["cursor"] = tu
                    _LIVE["lag_s"] = round(time.time() - tu / 1e6, 1)
                p = _post_of(m)
                if p:
                    _push_raw(p)
                if time.time() - last_save > 10:
                    last_save = time.time()
                    c = _LIVE["cursor"]
                    _st().update(STORE, lambda x: x.update(cursor=c), default=dict)

    while not os.path.exists(STOP):
        if os.path.exists(OFF):
            _LIVE["connected"] = False
            time.sleep(30)
            continue
        host = HOSTS[k % len(HOSTS)]
        t0 = time.time()
        try:
            asyncio.run(run(host))
        except Exception as e:
            _LIVE.update(err=str(e)[:150])
            _log("STREAM lost (%s): %s" % (host, str(e)[:150]))
        _LIVE["connected"] = False
        _LIVE["reconnects"] += 1
        _bump("reconnects")
        back = 1.0 if time.time() - t0 > 300 else min(120.0, back * 2)   # a long healthy run resets the backoff
        k += 1                                                           # next server
        time.sleep(back + random.random())


# ------------------------------------------------------------------------------------------------ scoring
def _thr(scores, rate):
    if len(scores) < 500:
        return float("inf") if not scores else sorted(scores)[int(len(scores) * (1 - max(rate, 0.1)))]
    s = sorted(scores)
    return s[min(len(s) - 1, int(len(s) * (1 - rate)))]


def _score_loop(sc):
    last_thr = 0
    while not os.path.exists(STOP):
        busy = (_LIVE["cpu_sys"] or 0) > CPU_BUSY
        with _LOCK:
            B = [_RAW.popleft() for _ in range(min(256, len(_RAW)))]
        if not B:
            time.sleep(0.5)
            continue
        t0 = time.time()
        Xs = sc.S.enc([p["text"] for p in B])
        sc.add_bg(Xs[[i for i in range(len(B)) if random.random() < 0.15]])
        if sc.F is not None and len(sc.bg_f) < sc.BG_F and random.random() < 0.2:
            sc.add_bg(texts_f=[B[random.randrange(len(B))]["text"]])
        if len(sc.bg_s) >= 1000 and (time.time() - sc.trained_t > TRAIN_EVERY_S
                                     or (sc.lr_f is None and sc.F is not None and len(sc.bg_f) >= 300)):   # fine ready: at once
            sc.train()
            _SCORES.clear()                                  # a new classifier: its own running threshold
            _LIVE["thr"] = None
            _log("TRAINED on %d customer / %d other examples + %d stream posts (fine %d)"
                 % (sc.sizes[0], sc.sizes[1], len(sc.bg_s), len(sc.bg_f)))
            sc.need_save = True
        sc_ = sc.s1(None, X=Xs)
        _bump("scored", len(B))
        _SCORES.extend(float(x) for x in sc_)
        if time.time() - last_thr > 30:
            last_thr = time.time()
            _LIVE["thr"] = _thr(list(_SCORES), S1_RATE)
            if getattr(sc, "need_save", False) and len(_SCORES) >= 500:
                sc.need_save = False
                save_model(sc, _LIVE["thr"])
        thr = _LIVE["thr"] if _LIVE["thr"] is not None else float("inf")
        now = time.time()
        with _LOCK:
            for p, s in zip(B, sc_):
                _LAT["score_s"].append(round(now - p["posted"], 1))
                if random.random() < SAMPLE_P:              # what the filters see, to measure what they miss (12-19)
                    _SAMP["rand"].append({"text": p["text"][:600], "url": p.get("url"), "posted": p["posted"], "lang": p.get("lang"),
                                          "s1": round(float(s), 4), "thr": None if thr == float("inf") else round(float(thr), 4),
                                          "pass1": bool(s >= thr)})
                if s >= thr:
                    p["s1"] = round(float(s), 4)
                    if len(_S2) >= S2_MAX:
                        _S2.popleft()
                        _C["dropped_s2"] += 1
                    _S2.append(p)
                    _C["s1_pass"] += 1
        # the fine model on what passed (a few a second at most)
        with _LOCK:
            C2 = [_S2.popleft() for _ in range(min(16, len(_S2)))]
        if C2:
            f2 = sc.s2([p["text"] for p in C2])
            _FSCORES.extend(float(x) for x in f2)
            _bump("s2_scored", len(C2))
            with _LOCK:
                for p, s in zip(C2, f2):
                    p["s2"] = round(float(s), 4)
                    if s < MIN_FINE:
                        if random.random() < SAMPLE_P2:
                            _SAMP["s2_drop"].append({"text": p["text"][:600], "url": p.get("url"), "posted": p["posted"],
                                                     "lang": p.get("lang"), "s1": p.get("s1"), "s2": p["s2"]})
                        continue
                    _C["s2_pass"] += 1
                    _N[0] += 1
                    heapq.heappush(_PEND, (-float(s), _N[0], p))
                    if len(_PEND) > PEND_MAX:
                        _PEND[:] = heapq.nsmallest(PEND_MAX, _PEND)
                        heapq.heapify(_PEND)
                        _C["dropped_pend"] += 1
        took = time.time() - t0
        # the machine is busy (a conversation, a mission): rest as long again as this batch took (posts wait; the oldest are
        # dropped and counted if it lasts) - a reply is never slowed by the stream
        if busy:
            _LIVE["busy_slow"] += 1
            time.sleep(max(1.0, took * 2))


# ------------------------------------------------------------------------------------------------ to his judgement
def _handle(did):
    try:
        r = json.load(urllib.request.urlopen(urllib.request.Request(
            "https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor=" + urllib.parse.quote(did),
            headers={"User-Agent": "KinoStream/1.0 (+https://kinoverseai.com)"}), timeout=10))
        return "@" + r["handle"], r.get("displayName") or ""
    except Exception:
        return "", ""


def _own_today(now=None):
    """what the stream ITSELF spent today (USD): its hourly cost counters + the hour not flushed yet"""
    day = time.strftime("%Y-%m-%d", time.gmtime(now or time.time()))
    try:
        H = (json.load(open(STATS, encoding="utf-8")).get("hours") or {})
    except Exception:
        H = {}
    m = sum(int((v.get("c") or {}).get("cost_musd") or 0) for k, v in H.items() if k.startswith(day))
    with _LOCK:
        m += int(_C.get("cost_musd") or 0)
    return m / 1000.0


def _room(now=None, own=None):
    """how many posts his budget allows now: the stream paces ITS OWN spend to STREAM_SHARE of the demand ceiling over the
    day. 2026-12-19 (owner: "judgements stuck at 2,009 for hours"): it used to compare the WHOLE lane's spend (the search hunt
    and supplier checks too) with its own share - a busy hunt starved the stream from 13:00 UTC on. The lane ceiling itself
    still holds (the guard refuses past it; the posts then wait)."""
    try:
        import kino_spend_guard as SG
        C = SG.cfg()
        CE = C.get("ceilings") or {}
        cap = float(CE.get("demand_usd_day") or C.get("demand_usd_day") or 3.0)
        st = SG._load()
        used = SG._used(st, "demand_usd_day")
        # 12-19 (owner: "Split please"): the stream has its own share of the lane now - pace on it, check it
        scap = float(CE.get("demand_stream_usd_day") or 0)
        sused = SG._used(st, "demand_stream_usd_day") if scap else None
    except Exception:
        return FORWARD_MAX, None, None
    mine = _own_today(now) if own is None else own
    t = time.gmtime(now or time.time())
    frac = (t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec) / 86400.0
    if scap:
        allow = scap * max(frac, 1 / 24.0) + 0.10                      # a little ahead of the clock, never ahead of the day
        return (FORWARD_MAX if mine < allow and sused < scap and used < cap else 0), sused, scap
    allow = cap * STREAM_SHARE * max(frac, 1 / 24.0) + 0.10          # a little ahead of the clock, never ahead of the day
    return (FORWARD_MAX if mine < allow and used < cap else 0), used, cap


def _judge_ask(system, user, model):
    """12-19 (owner: "split" the demand budget): his judgement of the stream's posts, asked under the stream's own name so
    it is booked to the stream's own share (demand_stream_usd_day), not the search hunt's"""
    import kino_demand as KD
    import robot_warm as W
    return KD.parse_list(W.ask_text(system, user, model=model, timeout=120, log=KD.LOG, warm=False) or "")


def forward_once(now=None, hunt=None, handle=None, room=None, sc=None):
    """the best waiting candidates -> kino_demand.hunt (his cheap read, his qualification, the lead store) -> what he
    decided comes back as learned examples. hunt/handle/room are for tests."""
    import kino_demand as KD
    now = now or time.time()
    k, used0, cap = (room or _room)(now)
    with _LOCK:
        while _PEND and now - _PEND[0][2]["posted"] > CAND_KEEP_S:   # best first; the stale best are dropped
            heapq.heappop(_PEND)
            _C["expired"] += 1
        if not k:
            return {"waiting_budget": len(_PEND)}
        # newest-first tie: score x freshness (a post an hour old weighs 0.75 of one just written)
        items = sorted(_PEND, key=lambda x: x[0] * (1.0 - 0.25 * min(3.0, (now - x[2]["posted"]) / 3600.0)))
        take = [x for x in items[:k]]
        for x in take:
            _PEND.remove(x)
        heapq.heapify(_PEND)
    posts = [x[2] for x in take]
    seen = KD._j().get("seen") or {}
    posts = [p for p in posts if p["url"] not in (seen or {})]
    if not posts:
        return {"forwarded": 0}
    for p in posts:
        p["who"], p["name"] = (handle or _handle)(p["did"])
        if not p["who"]:
            p["who"] = p["did"]
    _bump("forwarded", len(posts))
    with _LOCK:
        for p in posts:
            _LANG_C[(p.get("lang") or "?")[:2]] += 1
            _LAT["forward_s"].append(round(now - p["posted"], 1))
    R = (hunt or (lambda **kw: KD.hunt(brain=_judge_ask, **kw)))(now=now, readers=[(lambda P=list(posts): P, {"platform": "jetstream", "lang": "", "q": "jetstream"})],
                                              tag="stream")
    R = R or {}
    if R.get("note") == "scan refused":                      # budget or model said no: they wait for the next round
        with _LOCK:
            for x in take:
                heapq.heappush(_PEND, x)
        _bump("refused")
        _log("FORWARD refused (%s) - %d posts wait" % (R["note"], len(posts)))
        return dict(R, forwarded=0)
    _bump("judged_read", R.get("new", 0))
    _bump("maybe", R.get("maybe", 0))
    _bump("qualified", R.get("qualified", 0))
    _bump("acted", R.get("acted", 0))
    if used0 is not None:
        try:
            import kino_spend_guard as SG
            _bump("cost_musd", int(round(1000 * max(0.0, SG._used(SG._load(), "demand_usd_day") - used0))))
        except Exception:
            pass
    # what he decided teaches the local model (his judgement, not words)
    if hunt is None and sc is not None:
        L = KD._j().get("leads") or {}
        for p in posts:
            if (L.get(p["url"]) or {}).get("scan"):
                _LAT["judged_s"].append(round(time.time() - p["posted"], 1))
        pos, neg = examples(posts, L)
        try:
            sc.learn(pos[:6], neg[:6])
        except Exception as e:
            _log("learn failed: %s" % str(e)[:120])
    _log("FORWARD %d posts (best fine %.3f) -> %d maybe, %d qualified, %d to his agenda%s"
         % (len(posts), max(p.get("s2", 0) for p in posts), R.get("maybe", 0), R.get("qualified", 0), R.get("acted", 0),
            (" - " + R["note"]) if R.get("note") else ""))
    return dict(R, forwarded=len(posts))


def forward_due(now, last, pend=None):
    """12-23: forward when a full batch of fresh candidates waits (and a minute passed), or the longest wait is reached"""
    pend = _PEND if pend is None else pend
    if now - last < FORWARD_GAP_S:
        return False
    if now - last >= FORWARD_EVERY_S:
        return True
    with _LOCK:
        fresh = sum(1 for x in pend if now - x[2].get("posted", 0) < FRESH_PEND_S)
    return fresh >= FORWARD_MAX


def _forward_loop(sc):
    last, anchors = time.time(), time.time()
    while not os.path.exists(STOP):
        time.sleep(FORWARD_TICK_S)
        if os.path.exists(OFF):
            continue
        now = time.time()
        if not forward_due(now, last):
            continue
        last = now
        try:
            forward_once(sc=sc)
        except Exception as e:
            _log("FORWARD failed: %s" % str(e)[:200])
        if now - anchors >= FORWARD_EVERY_S:
            anchors = now
            try:
                sc.refresh_anchors()
            except Exception as e:
                _log("ANCHORS failed: %s" % str(e)[:150])


# ------------------------------------------------------------------------------------------------ the process
def main():
    K = _st()
    L = K.lease("svc_jetstream")
    if not L.take(wait=5):
        print("already running")
        return
    try:
        os.remove(STOP)
    except Exception:
        pass
    _below_normal()
    me = os.path.abspath(__file__)
    mt = os.path.getmtime(me)
    t0 = time.time()
    st = Static()
    try:
        fi = Fine()
    except Exception as e:
        _log("fine model not loaded (%s) - the static model alone decides" % str(e)[:120])
        fi = None
    sc = Scorer(st, fi)
    _log("START pid %d, models in %.1f s, examples %d/%d" % (os.getpid(), time.time() - t0, sc.sizes[0], sc.sizes[1]))
    for fn, a in ((_machine_loop, ()), (_reader, ()), (_score_loop, (sc,)), (_forward_loop, (sc,))):
        threading.Thread(target=fn, args=a, daemon=True).start()
    while True:
        time.sleep(60)
        try:
            _flush_stats()
        except Exception as e:
            _log("stats failed: %s" % str(e)[:120])
        if os.path.exists(STOP):
            _log("EXIT stop asked")
            break
        try:
            if os.path.getmtime(me) != mt:
                _log("EXIT code changed - the supervisor starts the new one")
                break
        except Exception:
            pass
    _flush_stats()
    os._exit(0)


if __name__ == "__main__":
    if sys.argv[1:2] == ["run"]:
        main()
