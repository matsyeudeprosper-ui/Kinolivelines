"""Unattended Team API round trip through the PUBLIC address (Claude's probe credential - never a business voice).
ping -> heartbeat -> submit (to claude only: stored + acknowledged, never sent to Kino's decisions) -> duplicate ->
malformed -> bad token -> read messages -> ack. Prints timings as JSON; --publish writes them to the Bridge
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


def call(method, p, body=None, tok=None):
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    rq = urllib.request.Request(BASE + p, data=data, method=method, headers={
        "Authorization": "Bearer " + tok, "Content-Type": "application/json", "User-Agent": "KinoTeamProbe/1"})
    t = time.time()
    try:
        with urllib.request.urlopen(rq, timeout=30, context=ssl.create_default_context()) as r:
            code, ans = r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        code, ans = e.code, json.loads(e.read() or b"{}")
    return code, ans, round((time.time() - t) * 1000)


def run():
    tok = open(TOKEN).read().strip()
    out, now = {"base": BASE, "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "steps": []}, time.time()
    mid = "claude-%s-%s" % (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()), os.urandom(3).hex())

    def step(name, method, p, body=None, t=None, want=None):
        c, a, ms = call(method, p, body, t or tok)
        ok = (c in want) if want else 200 <= c < 300
        out["steps"].append({"step": name, "http": c, "ms": ms, "ok": ok,
                             "answer": {k: a.get(k) for k in ("status", "duplicate", "errors", "agent", "acknowledged") if k in a}})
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
    out["all_ok"] = all(s["ok"] for s in out["steps"])
    out["total_ms"] = round((time.time() - now) * 1000)
    return out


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
