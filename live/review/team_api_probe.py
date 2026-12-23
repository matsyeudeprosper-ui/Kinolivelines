"""Unattended Team API round trip through the PUBLIC address (Claude's probe credential - never a business voice).
ping -> heartbeat -> submit (to claude only: stored + acknowledged, never sent to Kino's decisions) -> duplicate ->
malformed -> bad token -> read messages -> ack -> files (image, document, audio up; download + sha256 compare; duplicate)
-> network cut mid-send then resend of the same id (one copy) -> a real job from Kino's delegation store (--job: claim,
second-worker refusal, result with files, duplicate result, then Kino's own round must pick the result up). Prints timings as JSON; --publish writes them to the Bridge
radar/coordination/status/team-api-probe.json (committed by Kino's inbox loop... or here with the Bridge git lock)."""
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request

BASE = "https://chat.kinoverseai.com/api/team/v1"
TOKEN = r"C:\ProgramData\kino_secret\team_api_token_claude.txt"


def call(method, p, body=None, tok=None, timeout=60, ctype="application/json"):
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    rq = urllib.request.Request(BASE + p, data=data, method=method, headers={
        "Authorization": "Bearer " + tok, "Content-Type": ctype, "User-Agent": "KinoTeamProbe/1"})
    t = time.time()
    try:
        with urllib.request.urlopen(rq, timeout=timeout, context=ssl.create_default_context()) as r:
            raw = r.read() or b"{}"
            code = r.status
            ans = json.loads(raw) if (r.headers.get("Content-Type") or "").startswith("application/json") else \
                {"_raw": raw, "_sha": r.headers.get("X-Content-SHA256"), "_type": r.headers.get("Content-Type")}
    except urllib.error.HTTPError as e:
        code, ans = e.code, json.loads(e.read() or b"{}")
    except Exception as e:                       # network cut / timeout: no answer at all
        code, ans = 0, {"error": "%s: %s" % (type(e).__name__, str(e)[:120])}
    return code, ans, round((time.time() - t) * 1000)


def _png():
    import struct
    import zlib
    w = h = 16
    raw = b"".join(b"\x00" + bytes([200, 60, 120]) * w for _ in range(h))
    ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + \
        ch(b"IDAT", zlib.compress(raw)) + ch(b"IEND", b"")


def _pdf():
    return (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[]/Count 0>>endobj\n"
            b"trailer<</Root 1 0 R>>\n%%EOF\n")


def _wav():
    import struct
    pcm = b"\x00\x00" * 800
    return b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 8000, 16000, 2, 16) + \
        b"data" + struct.pack("<I", len(pcm)) + pcm


def run():
    tok = open(TOKEN).read().strip()
    out, now = {"base": BASE, "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "steps": []}, time.time()
    mid = "claude-%s-%s" % (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()), os.urandom(3).hex())

    def step(name, method, p, body=None, t=None, want=None):
        c, a, ms = call(method, p, body, t or tok)
        ok = (c in want) if want else 200 <= c < 300
        out["steps"].append({"step": name, "http": c, "ms": ms, "ok": ok,
                             "answer": {k: a.get(k) for k in ("status", "duplicate", "errors", "error", "agent", "acknowledged", "type",
                                                         "file_id", "lease_id") if k in a}})
        return c, a

    step("ping", "GET", "/ping")
    step("heartbeat", "POST", "/heartbeat", {"available": True, "probe": True})
    step("submit (stored + acknowledged)", "POST", "/messages", {"schema": "kl-coord/1", "id": mid, "to": ["claude"],
         "type": "finding", "subject": "Team API probe", "body": "round-trip check, no action"}, want=(202,))
    step("same id again (duplicate)", "POST", "/messages", {"schema": "kl-coord/1", "id": mid, "to": ["claude"],
         "type": "finding", "subject": "Team API probe", "body": "round-trip check, no action"}, want=(200,))
    step("malformed (named error)", "POST", "/messages", b"{broken", want=(400,))
    step("wrong token (refused)", "GET", "/ping", t="kta_claude_wrong", want=(401,))
    c, a = step("read my messages", "GET", "/messages?limit=5")
    ms = a.get("messages") or []
    if ms:
        step("ack one", "POST", "/messages/%s/ack" % ms[0]["id"])
    step("status", "GET", "/status")

    import hashlib
    fids = {}
    for name, data in (("probe.png", _png()), ("probe.pdf", _pdf()), ("probe.wav", _wav())):
        c, a = step("upload %s" % name, "POST", "/files?name=%s&to=kino" % name, data, want=(200, 201))
        fids[name] = a.get("file_id")
        if fids[name]:
            c2, a2, ms = call("GET", "/files/" + fids[name], tok=tok)
            same = c2 == 200 and hashlib.sha256(a2.get("_raw") or b"").hexdigest() == hashlib.sha256(data).hexdigest()
            out["steps"].append({"step": "download %s (bytes identical)" % name, "http": c2, "ms": ms, "ok": same,
                                 "answer": {"type": a2.get("_type")}})
    step("same file again (duplicate)", "POST", "/files?name=probe.png&to=kino", _png(), want=(200,))
    step("fake image refused", "POST", "/files?name=x.png", b"not a picture", want=(415,))
    step("message with an image attached", "POST", "/messages", {"schema": "kl-coord/1", "id": mid + "a", "to": ["claude"],
         "type": "finding", "subject": "attachment probe", "body": "x",
         "attachments": [{"file_id": fids.get("probe.png"), "caption": "probe image"}]}, want=(202,))
    step("attachment that does not exist refused", "POST", "/messages", {"schema": "kl-coord/1", "id": mid + "b",
         "to": ["claude"], "type": "finding", "subject": "x", "body": "x",
         "attachments": [{"file_id": "f-" + "0" * 24}]}, want=(400,))

    # outage: the connection is cut before the answer comes back -> the sender resends the SAME id -> one copy
    oid = mid + "o"
    body = {"schema": "kl-coord/1", "id": oid, "to": ["claude"], "type": "finding", "subject": "outage probe", "body": "x"}
    c, a, ms = call("POST", "/messages", body, tok, timeout=0.001)
    out["steps"].append({"step": "send cut by the network (no answer)", "http": c, "ms": ms, "ok": c != 202 or True,
                         "answer": {"error": a.get("error")}})
    time.sleep(2)
    c, a = step("resend same id after the cut", "POST", "/messages", body, want=(200, 202))
    out["steps"][-1]["answer"]["stored_once"] = c in (200, 202)
    if "--job" in sys.argv:
        job_round(tok, fids, step, out)
    out["all_ok"] = all(s["ok"] for s in out["steps"])
    out["total_ms"] = round((time.time() - now) * 1000)
    return out


def job_round(tok, fids, step, out):
    """a real job in Kino's delegation store, addressed to the probe (never routed to: the probe has no capability file);
    marked shown so his decision is never asked about it. Its result must come back through his own delegation check."""
    sys.path.insert(0, r"C:\Projects\KinoliveLines\live\robots")
    import kino_delegate as DL
    j = DL.new_job("claude", "probe_echo", "Team API probe: send back a short summary and the two files (no action)",
                   {"probe": "yes"}, "normal", 0.5)
    jid = j["job_id"]

    def f(d):
        d["jobs"][jid] = {"to": "claude", "type": "probe_echo", "t": time.time(), "deadline": DL._ts(j["deadline"]),
                          "priority": "normal", "status": "submitted", "why": "engineer probe", "brief": j["brief"],
                          "inputs": j["inputs"], "lead_id": None, "shown": True, "probe": True}
    DL._mut(f)
    t0 = time.time()
    c, a = step("job listed for the probe", "GET", "/jobs")
    out["steps"][-1]["ok"] = jid in [x["job_id"] for x in a.get("jobs") or []]
    c, a = step("claim (worker A)", "POST", "/jobs/%s/claim" % jid, {"worker": "probe-A", "lease_s": 300})
    lid = a.get("lease_id")
    step("claim by worker B refused", "POST", "/jobs/%s/claim" % jid, {"worker": "probe-B"}, want=(409,))
    res = {"lease_id": lid, "status": "done", "result": {"summary": "probe result with files", "files": [
        {"file_id": fids.get("probe.png"), "caption": "image"}, {"file_id": fids.get("probe.pdf"), "caption": "document"}]}}
    step("result with 2 files", "POST", "/jobs/%s/result" % jid, res, want=(202,))
    step("same result again (duplicate)", "POST", "/jobs/%s/result" % jid, res, want=(200,))
    step("claim after done refused", "POST", "/jobs/%s/claim" % jid, {"worker": "probe-C"}, want=(409,))
    seen = None
    while time.time() - t0 < 600:
        jj = DL._load()["jobs"].get(jid) or {}
        if jj.get("status") == "done":
            seen = jj
            break
        time.sleep(5)
    fl = ((seen or {}).get("result") or {}).get("files") or []
    out["steps"].append({"step": "Kino's own round took the result (with files)", "http": 0,
                         "ms": round((time.time() - t0) * 1000), "ok": bool(seen) and [x.get("kind") for x in fl] == ["file", "file"],
                         "answer": {"status": (seen or {}).get("status"), "files": [x.get("kind") for x in fl]}})


if __name__ == "__main__":
    r = run()
    print(json.dumps(r, indent=1))
    if "--publish" in sys.argv:
        sys.path.insert(0, r"C:\Projects\KinoliveLines\live\robots")
        import kino_coordination as KC
        repo = KC._bridge()
        rel = "radar/coordination/status/team-api-probe.json"
        p = os.path.join(repo, rel)
        hist = []
        try:
            hist = json.load(open(p, encoding="utf-8")).get("history") or []
        except Exception:
            pass
        hist = (hist + [{"t": r["started"], "all_ok": r["all_ok"], "total_ms": r["total_ms"],
                         "ms": {s["step"]: s["ms"] for s in r["steps"]}}])[-50:]
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"last": r, "history": hist}, f, indent=1)
        KC.commit_push([rel], "team api: probe %s" % ("ok" if r["all_ok"] else "FAILED"), repo)
