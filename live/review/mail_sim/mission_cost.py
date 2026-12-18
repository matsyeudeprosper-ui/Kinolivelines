"""What one client's work cost in model calls, against what it earned (net).

usage: python mission_cost.py <client key part, e.g. brackenridge> [<agenda key part, e.g. aroha@>]

- exact: calls whose job tag names the client (agenda:<kind>:<key>, since 2026-12-18)
- window (upper bound): older calls tagged agenda:* inside the client's own work sessions (START..DONE in kino_work.log);
  another agenda session running at the same moment would be counted too, so this is a ceiling, not a measure
Net revenue comes from kino_register (deals of that client): paid amount minus the payment fee and tax. Test money is shown
but marked: it is never income.
"""
import json, os, re, sys, time, datetime

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots")
sys.path.insert(0, R)


def sessions(name):
    """(start, end) epoch pairs of work sessions about the client. Sessions run in parallel and their lines interleave, so a
    session is read from its DONE line (end time, "N steps Xs" -> start = end - X), kept when its START (same start, +-10 s)
    or its DONE summary names the client"""
    year = datetime.date.today().year
    names = [n.strip().lower() for n in name.split(",") if n.strip()]
    starts, out = [], []
    for line in open(os.path.join(R, "kino_work.log"), encoding="utf-8", errors="replace"):
        m = re.match(r"(\d\d-\d\d \d\d:\d\d:\d\d) kino (START|DONE)(?: \d+ steps (\d+)s)?", line)
        if not m:
            continue
        t = time.mktime(time.strptime("%d-%s" % (year, m.group(1)), "%Y-%m-%d %H:%M:%S"))
        ours = any(n in line.lower() for n in names)
        if m.group(2) == "START":
            if ours:
                starts.append(t)
        elif m.group(3):
            t0 = t - int(m.group(3))
            if ours or any(abs(t0 - s) <= 10 for s in starts):
                out.append((t0, t))
    return out


def main(name, key):
    win = sessions(name)
    exact = window = 0.0; ne = nw = 0
    lo = min([a for a, _ in win] or [time.time()]) - 60
    for line in open(os.path.join(R, "brain_costs.jsonl"), encoding="utf-8", errors="replace"):
        try:
            j = json.loads(line)
        except Exception:
            continue
        t = float(j.get("t") or 0)
        if t < lo:
            continue
        job, usd = str(j.get("job") or ""), float(j.get("usd") or 0)
        if key and job.startswith("agenda:") and key.lower() in job.lower():
            exact += usd; ne += 1
        elif job.startswith("agenda:") and job.count(":") == 1 and any(a <= t <= b + 5 for a, b in win):
            window += usd; nw += 1
    import kino_register as KR
    deals = [x for x in (KR._deals().get("deals") or []) if any(n.strip() and n.strip().lower() in json.dumps(x).lower() for n in name.split(","))]
    import kino_income as KI
    led = [r for r in (json.load(open(KI.STORE, encoding="utf-8")).get("ledger") or [])
           if any(str(x.get("id")) in json.dumps(r) for x in deals)]
    print("client:", name, "| work sessions:", len(win), "| minutes:", round(sum(b - a for a, b in win) / 60, 1))
    print("model cost exact  : %.2f USD (%d calls)" % (exact, ne))
    print("model cost window : <= %.2f USD (%d calls, older untagged calls - ceiling)" % (window, nw))
    for x in deals:
        amt = float(x.get("price") or x.get("amount") or 0)
        print("deal %s: %s %s, status %s, work %s%s" % (x.get("id"), amt, x.get("currency"), x.get("status"), x.get("work"),
                                                        " - TEST money, not income" if x.get("test_money") else ""))
    for r in led:
        print("  ledger:", {k: r.get(k) for k in ("kind", "amount", "currency", "usd", "eur", "real", "note") if k in r})


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "")
