"""customer_e2e_metrics.py (2026-12-10) - response times and running costs of one test customer, written beside the transcript.

Read-only. Sources, all from the live app:
  - the chat itself (chat_get): when each customer line was sent and when each of Kino's messages appeared
  - robots/kino_stages.jsonl: where the seconds of each reply went (stage marks, ms from the customer's message)
  - robots/brain_costs.jsonl: every model call; a call counts for this customer when its tag is his chat or its job is one
    of his missions. "cash" = paid per token; "plan" = API-price estimate of calls covered by the subscription.
    python customer_e2e_metrics.py --uid kctest989 --out customer_e2e_20261210b
"""
import io, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import customer_e2e as E

R = os.path.join(E.LIVE, "robots")
OUT = os.path.join(E.LIVE, "review", "eval", "results", sys.argv[sys.argv.index("--out") + 1])


def lines(p):
    try:
        with open(p, encoding="utf-8") as f:
            for x in f:
                try:
                    yield json.loads(x)
                except Exception:
                    pass
    except Exception:
        return


def main():
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    s = E.st()
    cid, t0 = s["cid"], float(s.get("t0") or 0)
    c = E.call("chat_get?id=" + cid)
    msgs = c.get("msgs") or []
    L = ["# Response times and costs - test account %s, chat %s" % (E.UID, cid), "",
         "Written by customer_e2e_metrics.py at %s UTC, from the live app (chat, kino_stages.jsonl, brain_costs.jsonl)." %
         time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), "", "## Reply times", "",
         "first = his first message after the customer's line (or after the chat opened); all = his last message before the next line.",
         "", "| # | customer line (start) | sent UTC | first (s) | last (s) | his messages |", "|---|---|---|---|---|---|"]
    firsts = []
    turns, cur = [], {"line": "(chat opened)", "t": t0, "his": []}
    for m in msgs:
        if m.get("role") == "user":
            turns.append(cur)
            cur = {"line": str(m.get("text") or "")[:50].replace("|", "/").replace("\n", " "), "t": float(m.get("t") or 0), "his": []}
        else:
            cur["his"].append(float(m.get("t") or 0))
    turns.append(cur)
    for i, tr in enumerate(turns):
        if not tr["his"] or not tr["t"]:
            L.append("| %d | %s | %s | - | - | 0 |" % (i, tr["line"], time.strftime("%H:%M:%S", time.gmtime(tr["t"])) if tr["t"] else "-"))
            continue
        f, la = tr["his"][0] - tr["t"], tr["his"][-1] - tr["t"]
        firsts.append(f)
        L.append("| %d | %s | %s | %.1f | %.1f | %d |" % (i, tr["line"], time.strftime("%H:%M:%S", time.gmtime(tr["t"])), f, la, len(tr["his"])))
    if firsts:
        fs = sorted(firsts)
        L += ["", "Replies: %d. First message: average %.1f s, median %.1f s, max %.1f s." % (
            len(fs), sum(fs) / len(fs), fs[len(fs) // 2], fs[-1]), ""]
    L += ["## Where the seconds went (stage marks, seconds spent in each stage)", ""]
    for r in lines(os.path.join(R, "kino_stages.jsonl")):
        if cid not in str(r.get("cid") or r.get("tag") or "") and cid not in json.dumps(r)[:400]:
            continue
        p, out = 0, []
        for a, b in r.get("marks") or []:
            d = (b - p) / 1000.0
            if d >= 0.5:
                out.append("%s %.1f" % (a, d))
            p = b
        L.append("- %s %s: %s" % (time.strftime("%H:%M:%S", time.gmtime(float(r.get("t") or 0))) if r.get("t") else "",
                                  r.get("ev") or "reply", " | ".join(out)))
    jobs = set()
    try:
        md = json.load(open(os.path.join(R, "kino_missions.json"), encoding="utf-8"))
        mine = [m for m in md.get("missions") or [] if str(m.get("uid") or "") == E.UID]
        jobs = {str(m.get("id")) for m in mine}
    except Exception:
        mine = []
    tot = {"talk": [0.0, 0.0, 0], "jobs": [0.0, 0.0, 0]}
    try:
        sys.path.insert(0, R)
        import kino_spend_guard as SG
    except Exception:
        SG = None
    for j in lines(os.path.join(R, "brain_costs.jsonl")):
        if float(j.get("t") or 0) < t0 - 5:
            continue
        tag, job = str(j.get("tag") or ""), str(j.get("job") or "")
        lane = "jobs" if job and any(x in jobs for x in job.split(",")) else ("talk" if tag.startswith(E.UID + "_") or cid in tag else None)
        if not lane:
            continue
        u = float(j.get("usd") or 0)
        cash = (SG.payer_of(j.get("m"), j.get("api")) == "cash") if SG else False
        tot[lane][0 if cash else 1] += u
        tot[lane][2] += 1
    L += ["", "## Costs since the chat opened (USD)", "", "| lane | calls | cash (paid per token) | plan (estimate, subscription) |", "|---|---|---|---|"]
    for k, (ca, pl, n) in tot.items():
        L.append("| %s | %d | %.3f | %.3f |" % (k, n, ca, pl))
    L += ["", "Missions of this account: %d" % len(mine)]
    for m in mine:
        L.append("- %s | %s | paid %s | eur %s | %s" % (m.get("id"), m.get("status"), m.get("paid"), m.get("eur"), str(m.get("what") or "")[:90]))
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "METRICS.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n".join(L[-12:]))


if __name__ == "__main__":
    main()
