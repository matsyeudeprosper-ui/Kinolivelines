"""customer_e2e.py (2026-12-10) - one real customer conversation with the running app, driven by hand, one line at a time.

The owner asked to watch Kino as a new customer meets him: a fresh test account, the real app, no guidance. The customer's
lines are typed one by one by the person playing the customer (they read his answers first); this tool only sends the line,
waits until Kino has finished answering, prints his bubbles and keeps everything (times, latencies) in a JSONL log.

    python customer_e2e.py --uid kctest998 start            open a Kino Chat conversation (his greeting, if any)
    python customer_e2e.py --uid kctest998 say "text"       send one line, wait for his answer
    python customer_e2e.py --uid kctest998 wait [secs]      wait for anything new from him (after payment, during the job)
    python customer_e2e.py --uid kctest998 dump             the whole conversation, every role, as JSON
"""
import io, json, os, sys, time, urllib.request

LIVE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = "http://127.0.0.1:8787/"
UID = sys.argv[sys.argv.index("--uid") + 1] if "--uid" in sys.argv else "kctest998"
STATE = os.path.join(LIVE, "review", "eval", "results", "customer_e2e_state_%s.json" % UID)   # git-ignored by name below
LOG = os.path.join(LIVE, "review", "eval", "results", "customer_e2e_%s_log.jsonl" % UID)


def token():
    us = json.load(open(os.path.join(LIVE, "owl_nest_users.json"), encoding="utf-8"))
    return next(u["token"] for u in us if u.get("id") == UID)


def call(fn, body=None, timeout=60):
    url = BASE + token() + "/" + fn
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8"))


def st():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except Exception:
        return {}


def log(rec):
    open(LOG, "a", encoding="utf-8").write(json.dumps(rec, ensure_ascii=False) + "\n")


def ts(t):
    return time.strftime("%H:%M:%S", time.gmtime(float(t)))


def new_since(cid, after):
    c = call("chat_get?id=" + cid)
    return c, [m for m in c.get("msgs") or [] if m.get("role") != "user" and float(m.get("t") or 0) > after]


def wait(cid, after, max_s=300, quiet_s=20):
    """his answer is complete when something of his came after `after`, he is not thinking, and nothing new came for quiet_s"""
    t0, last, still = time.time(), -1, 0
    c, got = None, []
    while time.time() - t0 < max_s:
        time.sleep(3)
        c, got = new_since(cid, after)
        if got and c.get("status") != "thinking":
            still = still + 3 if len(got) == last else 0
            last = len(got)
            if still >= quiet_s:
                break
    return c, got


def show(got, t_sent):
    for m in got:
        lat = float(m.get("t") or 0) - t_sent if t_sent else None
        txt = m.get("text") or json.dumps({k: v for k, v in m.items() if k not in ("text", "t")}, ensure_ascii=False)[:400]
        print("%s KINO[%s]%s: %s" % (ts(m["t"]), m.get("role"), (" +%.1fs" % lat) if lat is not None else "", txt))


def main():
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    a = [x for x in sys.argv[1:] if x not in ("--uid", UID)]
    cmd = a[0]
    s = st()
    if cmd == "start":
        t = time.time()
        try:                       # 2026-12-11: a real phone reports its zone when the chat opens - so does the test customer
            tzo = a[a.index("--tz") + 1] if "--tz" in a else "-60/Europe/Paris"
            urllib.request.urlopen(urllib.request.Request(BASE + token() + "/push_pref", data=(
                "tzo=%s&tzn=%s" % tuple(tzo.split("/", 1))).encode(), headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/131 Mobile Safari/537.36"}), timeout=20)
        except Exception as e:
            print("(zone not set: %s)" % e)
        r = call("chat_start", {"lang": "fr", "app": "kinochat", "brain": "one"})
        s = {"cid": r["id"], "t0": t}
        json.dump(s, open(STATE, "w", encoding="utf-8"))
        log({"t": t, "ev": "start", "cid": r["id"]})
        print("chat", r["id"])
        c, got = wait(r["id"], t - 1, max_s=90)
        show(got, t)
        for m in got:
            log({"t": m["t"], "ev": "kino", "role": m.get("role"), "text": m.get("text"), "lat": m["t"] - t})
    elif cmd == "say":
        text = a[1]
        t = time.time()
        r = call("chat_send", {"id": s["cid"], "text": text})
        log({"t": t, "ev": "me", "text": text, "ok": r.get("ok", True)})
        print("%s ME: %s" % (ts(t), text))
        c, got = wait(s["cid"], t, max_s=int(a[2]) if len(a) > 2 else 300)
        show(got, t)
        for m in got:
            log({"t": m["t"], "ev": "kino", "role": m.get("role"), "text": m.get("text"), "lat": m["t"] - t,
                 "pay": m.get("pay"), "file": m.get("name") or m.get("file")})
        if not got:
            print("(nothing from him in the wait window)")
    elif cmd == "doc":                               # 2026-12-10: a file sent like the page's Document button (chat_doc)
        import base64
        path, note = a[1], (a[2] if len(a) > 2 else "")
        t = time.time()
        r = call("chat_doc", {"id": s["cid"], "data": "data:text/csv;base64," + base64.b64encode(open(path, "rb").read()).decode(),
                              "name": os.path.basename(path), "note": note}, timeout=120)
        log({"t": t, "ev": "me_doc", "file": os.path.basename(path), "note": note, "ok": r.get("ok"), "err": r.get("err")})
        print("%s ME (document %s): %s -> %s" % (ts(t), os.path.basename(path), note, r))
        if r.get("ok"):
            c, got = wait(s["cid"], t, max_s=300)
            show(got, t)
            for m in got:
                log({"t": m["t"], "ev": "kino", "role": m.get("role"), "text": m.get("text"), "lat": m["t"] - t, "pay": m.get("pay")})
    elif cmd == "wait":
        t = time.time()
        last = max([float(x.get("t") or 0) for x in call("chat_get?id=" + s["cid"]).get("msgs") or []] or [t])
        c, got = wait(s["cid"], last, max_s=int(a[1]) if len(a) > 1 else 600, quiet_s=20)
        show(got, None)
        for m in got:
            log({"t": m["t"], "ev": "kino", "role": m.get("role"), "text": m.get("text"), "lat": None, "pay": m.get("pay")})
        if not got:
            print("(nothing new)")
    elif cmd == "dump":
        print(json.dumps(call("chat_get?id=" + s["cid"]), ensure_ascii=False, indent=1))
    elif cmd == "api":
        print(json.dumps(call(a[1], json.loads(a[2]) if len(a) > 2 else None), ensure_ascii=False, indent=1)[:4000])


if __name__ == "__main__":
    main()
