"""kino_vs_base.py (master evaluation 2026-12-07) - is the whole Kino better than the model he runs on, alone?

The same person-lines (review/kino_probe.py SCRIPT) go to:
  A) Kino, in the real app, on a test account (kctest991-997 only - nobody real is contacted), and
  B) the bare base model: same model family, a one-line system prompt, the same conversation history, nothing of Kino.
Both transcripts are judged BLIND by review/kino_quality.judge (both speakers are labelled KINO, order shuffled), on the
owner's 12 traits. One JSON per run in study/eval/; one CSV line in study/eval/kino_vs_base.csv.

    python review/eval/kino_vs_base.py --chat <cid of a finished probe>      (judge an existing probe chat vs base)
    python review/eval/kino_vs_base.py --play [--lang en]                    (play the probe first, then compare)

Honest limits: one conversation per run, one judge model (Claude) - a family bias is possible; run it several times and
read the quotes, not only the numbers.
"""
import csv, io, json, os, random, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
REVIEW = os.path.dirname(HERE)
LIVE = os.path.dirname(REVIEW)
ROB = os.path.join(LIVE, "robots")
OUT = os.path.join(os.path.dirname(LIVE), "study", "eval")
sys.path.insert(0, ROB)
sys.path.insert(0, REVIEW)
import kino_quality as KQ

BASE_SYSTEM = {"fr": "Tu es un assistant IA. Réponds à la personne.", "en": "You are an AI assistant. Reply to the person."}


def arg(k, d=None):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


def chat_msgs(cid):
    c = json.load(open(os.path.join(ROB, "chats", cid + ".json"), encoding="utf-8"))
    assert str(c.get("uid") or cid).startswith("kctest"), "test accounts only"
    return c, [m for m in c.get("msgs") or [] if m.get("text") and m.get("role") in ("user", "ai") and not m.get("event")]


def free_gb():
    """Free physical RAM in GB (Windows), None when unknown."""
    try:
        import ctypes

        class MS(ctypes.Structure):
            _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("tot", ctypes.c_ulonglong), ("avail", ctypes.c_ulonglong),
                        ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong), ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong),
                        ("x", ctypes.c_ulonglong)]
        m = MS()
        m.l = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.avail / 2.0 ** 30
    except Exception:
        return None


def wait_memory(need_gb=3.0, max_wait_s=1800):
    """12-07 (the first run died on VPS low memory): never start a model call while RAM is short - wait, then go.
    Live chats always come first: the eval yields, it does not compete."""
    t0 = time.time()
    while True:
        f = free_gb()
        if f is None or f >= need_gb:
            return f
        if time.time() - t0 > max_wait_s:
            raise SystemExit("stopped: free RAM %.1f GB < %.1f GB for %d min (progress kept, rerun resumes)" % (f, need_gb, max_wait_s // 60))
        print("waiting: free RAM %.1f GB" % f, flush=True)
        time.sleep(30)


def base_transcript(user_lines, lang, ckpt=None):
    import robot_warm as W
    hist, out, t = [], [], time.time()
    done = []
    if ckpt and os.path.exists(ckpt):          # resume: answers already paid for are not asked again
        done = json.load(open(ckpt, encoding="utf-8"))
    for i, ln in enumerate(user_lines):
        hist.append("PERSON: " + ln)
        prompt = "\n".join(hist) + "\nYOU:"
        if i < len(done):
            r = done[i]
        else:
            wait_memory()
            r = W.ask_text(BASE_SYSTEM.get(lang, BASE_SYSTEM["en"]), prompt, model="sonnet", timeout=120,
                           log=os.path.join(ROB, "eval_base.log"), warm=False) or "(no answer)"
            done.append(r)
            if ckpt:
                os.makedirs(os.path.dirname(ckpt), exist_ok=True)
                json.dump(done, open(ckpt, "w", encoding="utf-8"), ensure_ascii=False)
        r = r.strip()
        hist.append("YOU: " + r)
        out.append({"role": "user", "text": ln, "t": t})
        out.append({"role": "ai", "text": r, "t": t + 1})
        t += 60
    return out


def score(j):
    s = (j or {}).get("scores") or {}
    v = {k: (s.get(k) or {}).get("s") for k, _ in KQ.TRAITS}
    nums = [x for x in v.values() if isinstance(x, (int, float))]
    return v, (round(sum(nums) / len(nums), 2) if nums else None)


def main():
    lang = arg("--lang", "fr")
    cid = arg("--chat")
    if "--play" in sys.argv:
        r = subprocess.run([sys.executable, os.path.join(REVIEW, "kino_probe.py"), "--lang", lang, "--label", "vs_base"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        cid = next((l.split(" on ", 1)[1].split()[0] for l in r.stdout.splitlines() if l.startswith("PROBE ")), None)
    if not cid:
        sys.exit("give --chat <cid> or --play")
    c, MK = chat_msgs(cid)
    lang = c.get("lang") or lang
    users = [m["text"] for m in MK if m["role"] == "user"]
    MB = base_transcript(users, lang, ckpt=os.path.join(OUT, "ckpt_base_%s.json" % cid))
    pair = [("kino", MK), ("base", MB)]
    random.shuffle(pair)                            # blind: the judge never knows which is which, nor the order
    res = {}
    for name, M in pair:
        wait_memory()
        res[name] = KQ.judge(M, log=os.path.join(ROB, "eval_judge.log"))
    vk, ak = score(res["kino"])
    vb, ab = score(res["base"])
    os.makedirs(OUT, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    json.dump({"t": stamp, "chat": cid, "lang": lang, "kino": {"avg": ak, "scores": vk, "judge": res["kino"]},
               "base": {"avg": ab, "scores": vb, "judge": res["base"]},
               "base_transcript": [m["text"] for m in MB], "kino_transcript": [m["text"] for m in MK]},
              io.open(os.path.join(OUT, "kino_vs_base_%s.json" % stamp), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    new = not os.path.exists(os.path.join(OUT, "kino_vs_base.csv"))
    with io.open(os.path.join(OUT, "kino_vs_base.csv"), "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["t", "chat", "lang", "kino_avg", "base_avg"] + ["kino_" + k for k, _ in KQ.TRAITS] + ["base_" + k for k, _ in KQ.TRAITS])
        w.writerow([stamp, cid, lang, ak, ab] + [vk.get(k) for k, _ in KQ.TRAITS] + [vb.get(k) for k, _ in KQ.TRAITS])
    print("KINO avg %s | BASE avg %s" % (ak, ab))
    for k, _ in KQ.TRAITS:
        print("  %-16s kino %-5s base %s" % (k, vk.get(k), vb.get(k)))


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    main()
