"""demand_report.py - the owner's 48 h demand test, in numbers (2026-12-18).

Reads only: robots/kino_demand.json (rounds + every post judged), robots/brain_costs.jsonl (its model calls), robots/
kino_friends.json (social contacts, kept SEPARATE). Prints: searches made, posts read, fresh, judged, leads by level and
freshness, messages sent, answers, quotes (his reply text - read it), response times, cost.
Usage: python -X utf8 demand_report.py [--leads]   (--leads lists each qualified request; it names people: private use only)
"""
import json
import os
import sys
import time

R = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "robots")


def _rd(name, default):
    try:
        return json.load(open(os.path.join(R, name), encoding="utf-8"))
    except Exception:
        return default


def _min(s):
    return "-" if s is None else "%d min" % round(s / 60.0) if s < 5400 else "%.1f h" % (s / 3600.0)


def _med(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2] if xs else None


def main(show=False):
    d = _rd("kino_demand.json", {})
    start = float(d.get("start") or 0)
    if not start:
        print("demand hunt has not run yet")
        return
    now = time.time()
    rounds = [r for r in d.get("rounds") or [] if float(r.get("t") or 0) >= start]
    S = lambda k: sum(int(r.get(k) or 0) for r in rounds)
    print("DEMAND HUNT since %s UTC (%.1f h, runs 24/7)" % (time.strftime("%m-%d %H:%M", time.gmtime(start)), (now - start) / 3600))
    P = d.get("plan") or {}
    if P.get("q"):
        print("search plan: %d searches in %d languages, written by %s %s UTC" % (len(P["q"]), len(set(x.get("lang") or "?" for x in P["q"])),
              P.get("by", "?"), time.strftime("%m-%d %H:%M", time.gmtime(float(P.get("t") or 0)))))
    M = d.get("markets") or {}
    if M:
        print("BY MARKET (platform|language): searches / read / maybe / qualified / answered")
        for k, v in sorted(M.items(), key=lambda kv: (-kv[1].get("qualified", 0), -kv[1].get("read", 0)))[:40]:
            print("  %-16s %5d %5d %4d %4d %4d" % (k, v.get("searches", 0), v.get("read", 0), v.get("maybe", 0), v.get("qualified", 0), v.get("answered", 0)))
    _C = {}
    for x in (d.get("leads") or {}).values():
        if x.get("qualified"):
            c = x.get("country") or "unknown"
            _C[c] = _C.get(c, 0) + 1
    if _C:
        print("qualified by country (only when reliably shown): " + ", ".join("%s %d" % kv for kv in sorted(_C.items(), key=lambda kv: -kv[1])))
    print("rounds %d | searches %d (errors %d) | posts read %d | fresh under 3 h %d | gone cold %d | sent to the model %d"
          % (len(rounds), S("searches"), S("errors"), S("read"), S("fresh"), S("cold"), S("scanned")))
    print("refused rounds (budget/model): %d" % sum(1 for r in rounds if r.get("note")))
    L = [x for x in (d.get("leads") or {}).values() if float(x.get("found") or 0) >= start]
    lv = {}
    for x in L:
        k = x.get("level") or ("scan:" + str(x.get("scan") or "?"))
        lv[k] = lv.get(k, 0) + 1
    print("posts judged %d | by level: %s" % (len(L), ", ".join("%s %d" % kv for kv in sorted(lv.items()))))
    Q = [x for x in L if x.get("qualified")]
    fr = {}
    for x in Q:
        fr[x.get("fresh")] = fr.get(x.get("fresh"), 0) + 1
    print("QUALIFIED LEADS %d (%s) | pay %d, help %d | to his agenda %d"
          % (len(Q), ", ".join("%s %d" % kv for kv in sorted(fr.items())) or "-", sum(1 for x in Q if x.get("level") == "pay"),
             sum(1 for x in Q if x.get("level") == "help"), sum(1 for x in Q if x.get("income_status") in ("lead_act", "applied", "answered"))))
    sent = [x for x in Q if x.get("replied")]
    ans = [x for x in sent if x.get("answered")]
    print("messages sent %d | customer answers %d | quotes = sent replies (read below with --leads)" % (len(sent), len(ans)))
    print("time post -> found (median) %s | found -> his reply %s | his reply -> their answer %s"
          % (_min(_med([float(x["found"]) - float(x["posted"]) for x in Q if x.get("posted")])),
             _min(_med([float(x["replied"]) - float(x["found"]) for x in sent])),
             _min(_med([float(x["answered"]) - float(x["replied"]) for x in ans]))))
    usd, n, by = 0.0, 0, {}
    try:
        for line in open(os.path.join(R, "brain_costs.jsonl"), encoding="utf-8"):
            if '"kino_demand:' not in line:
                continue
            j = json.loads(line)
            if float(j.get("t") or 0) >= start and str(j.get("src", "")).startswith("kino_demand:"):
                usd += float(j.get("usd") or 0)
                n += 1
                by[j.get("m")] = by.get(j.get("m"), 0) + 1
    except Exception:
        pass
    print("cost (plan-equivalent) %.3f USD in %d calls (%s) = %.3f USD/day; budget 3.00/day"
          % (usd, n, ", ".join("%s %d" % kv for kv in by.items()), usd / max(1.0 / 24, (now - start) / 86400)))
    F = _rd("kino_friends.json", {})
    met = [m for m in F.get("met") or [] if float(m.get("t") or 0) >= start]
    dem = {x["url"] for x in Q}
    print("SOCIAL (kino_friends, apart): people met %d (asked for help %d, not from the demand hunt %d)"
          % (len(met), sum(1 for m in met if m.get("asked")), sum(1 for m in met if m.get("url") not in dem)))
    if show:
        for x in sorted(Q, key=lambda x: float(x.get("found") or 0)):
            print("\n- %s %s %s | %s | %s | found %s, posted %s before" % (x.get("fresh"), x.get("level"), x.get("buyer"),
                  x.get("service"), x.get("url"), time.strftime("%m-%d %H:%M", time.gmtime(float(x["found"]))),
                  _min(float(x["found"]) - float(x["posted"])) if x.get("posted") else "?"))
            print("  request: %s" % str(x.get("text") or "")[:240].replace("\n", " "))
            print("  language %s | country %s | currency %s | search: %s" % (x.get("lang") or "?", x.get("country") or "unknown",
                                                                           x.get("currency") or "?", x.get("q") or x.get("qid") or "?"))
            print("  why: %s | status: %s" % (x.get("why"), x.get("income_status")))
            if x.get("reply"):
                print("  his reply (%s after found): %s" % (_min(float(x["replied"]) - float(x["found"])), x["reply"][:300]))
            if x.get("answer"):
                print("  their answer: %s" % x["answer"][:300])


COMMERCIAL_T = 1797676800.0   # 2026-12-19 10:40 UTC (11:40 Paris): classes, buying intent, context check live (owner 8 points)


def funnel(since=None):
    """12-19 (owner): the commercial funnel, each step counted apart - verified leads, contacts, replies, negotiations, paid
    missions, acquisition cost. Search and stream together and apart. No names printed."""
    since = float(since or COMMERCIAL_T)
    d = _rd("kino_demand.json", {})
    now = time.time()
    L = [x for x in (d.get("leads") or {}).values() if float(x.get("found") or 0) >= since]
    print("\nCOMMERCIAL FUNNEL since %s UTC (%.1f h)" % (time.strftime("%m-%d %H:%M", time.gmtime(since)), (now - since) / 3600))
    dl = _rd("kino_deals.json", {})
    offers, deals = dl.get("offers") or [], dl.get("deals") or []
    if isinstance(deals, dict):
        deals = list(deals.values())
    usd = 0.0
    try:
        for line in open(os.path.join(R, "brain_costs.jsonl"), encoding="utf-8"):
            if '"kino_demand:' in line:
                j = json.loads(line)
                if float(j.get("t") or 0) >= since and str(j.get("src", "")).startswith("kino_demand:"):
                    usd += float(j.get("usd") or 0)
    except Exception:
        pass
    tot = {}
    for src in ("search", "stream", "all"):
        X = [x for x in L if src == "all" or (x.get("via") or "search") == src]
        K = {}
        for x in X:
            k = x.get("klass") or ("not judged (cheap read: %s)" % (x.get("scan") or "?") if not x.get("level") else "legacy")
            K[k] = K.get(k, 0) + 1
        V = [x for x in X if str(x.get("klass") or "").startswith("confirmed")]
        sent = [x for x in V if x.get("replied")]
        ans = [x for x in sent if x.get("answered")]
        who = lambda x: str(x.get("contact") or x.get("who") or "").lstrip("@").lower()  # noqa: E731
        neg = [x for x in V if who(x) and any(who(x) in str(o.get("to") or "").lower() for o in offers)]
        paid = [x for x in V if who(x) and any(str(g.get("status")) == "paid" and not g.get("test_money")
                                               and who(x) in (str(g.get("name") or "") + str(g.get("ref") or "") + str(g.get("note") or "")).lower()
                                               for g in deals)]
        tot[src] = (K, V, sent, ans, neg, paid)
        print("  %-6s posts judged %d | %s" % (src, len(X), ", ".join("%s %d" % kv for kv in sorted(K.items())) or "-"))
    K, V, sent, ans, neg, paid = tot["all"]
    print("  VERIFIED LEADS %d (hot %d, warm %d) | uncertain kept, not contacted %d"
          % (len(V), sum(1 for x in V if x["klass"] == "confirmed_hot"), sum(1 for x in V if x["klass"] == "confirmed_warm"),
             K.get("uncertain", 0)))
    print("  CONTACTS (his replies sent) %d | REPLIES from them %d | NEGOTIATIONS (a price offered) %d | PAID MISSIONS %d"
          % (len(sent), len(ans), len(neg), len(paid)))
    print("  ACQUISITION COST (model, plan-equivalent) %.3f USD | per verified lead %s | per contact %s | per paid mission %s"
          % (usd, ("%.3f" % (usd / len(V))) if V else "-", ("%.3f" % (usd / len(sent))) if sent else "-",
             ("%.2f" % (usd / len(paid))) if paid else "- (none yet)"))


if __name__ == "__main__":
    main("--leads" in sys.argv)
    funnel()
