"""
kino_hunt_mix.py (2026-12-26, owner-approved via Kino/ChatGPT "adaptive multi-sector demand hunting"): the search hunt
covers several service categories in the same round, pivots inside the round when one gives nothing, reads its sources in
parallel (a slow source never blocks the others) and keeps honest numbers per category x source x market.

- 12-26 b (owner LOCKED open-market flow): categories are learned DESCRIPTIVE metadata, NEVER an allowlist or a gate - a
  request in a kind of work nobody planned is judged exactly like the rest (it only lands in its own new bucket, which is
  then learned: words, sources, places). Three objectives run together: his own services, the providers' mandates, and
  open-market exploration (the exploration floor + unlabelled searches are never crowded out).
- Categories are open-ended labels his own model writes (plan: "cat"/"sub"; qualifier: "category"/"subcategory"). Nothing
  here reads meaning from words: a label is only a bucket key. "?" = not labelled yet (the unknown bucket).
- Language is never geography: market = the country/region the plan or the qualifier named, else "?".
- A zero means NO QUALIFIED RESULT IN THE TESTED COVERAGE, never "no demand in the world".
- Caps (search count, reading count, money) are the hunt's existing ones: nothing here raises a ceiling.
"""
import concurrent.futures as _cf
import math
import time

CAT_SHARE_MAX = 0.25        # a labelled category gets at most this share of a round's searches (unlabelled "?" keeps the old order)
CAT_READ_SHARE = 0.34       # ... and of the posts his model reads in a round (HOT posts are never held back by it)
CAT_READ_MIN = 4
EXPLORE_SHARE = 0.2         # searches reserved for categories tried least (exploration floor)
EXPLORE_MIN_RUNS = 8        # a category with fewer runs than this counts as under-tested
WAVE1_SHARE = 0.7           # the first wave of a round; the rest is the in-round pivot budget
READ_WORKERS = 6            # parallel readers (bounded)
ROUND_READ_S = 75           # a wave waits at most this long; a reader still running is abandoned (time_cap)
SKIPS = ("zero_hits", "stale", "blocked", "no_contact", "model_fail", "budget_cap", "time_cap", "read_cap", "seen")
CELLS_KEEP_S = 48 * 3600    # per-round cell detail kept this long (counters in cstats stay)

# where demand can be found. wired = the hunt reads it today with access it already has; registry = described, not read
# (what it would need is said). Blocked sources (kino_match.SOURCE_BLOCKED: Leboncoin, AlloVoisins) are never read.
SOURCES = {
    "bluesky": {"kind": "social search", "wired": True, "access": "public search API with Kino's own Bluesky login",
                "contact": "public reply or the author's own listed contact; one honest touch; reviewed before sending"},
    "mastodon": {"kind": "social hashtags", "wired": True, "access": "public tag timelines (no login), up to 8 servers",
                 "contact": "public reply where the server allows; reviewed"},
    "n8n": {"kind": "community job board", "wired": True, "access": "public forum JSON (n8n community 'Jobs' category)",
            "contact": "forum reply / the poster's own listed contact"},
    "jetstream": {"kind": "social live stream", "wired": True, "access": "public Bluesky firehose (kino_jetstream)",
                  "contact": "as bluesky"},
    "radar": {"kind": "teammate research (Muse/Dot)", "wired": True, "access": "their own permitted accounts and checks",
              "contact": "only the door they verified; blocked sources refused"},
    "hn_freelance": {"kind": "monthly hiring thread", "wired": True, "access": "public HN API (kino_income lane)",
                     "contact": "the poster's own email; first email says he is an AI"},
    "facebook_groups": {"kind": "community groups", "wired": False,
                        "access": "registry only - Muse reads groups the owner's account joined; group rules decide",
                        "contact": "only where the group rules allow; no cold DMs"},
    "reddit_forhire": {"kind": "hiring subreddits", "wired": False,
                       "access": "registry only - needs an approved Reddit API app (owner account); not created",
                       "contact": "per subreddit rules"},
    "craigslist_gigs": {"kind": "public classifieds", "wired": False,
                        "access": "registry only - its terms forbid automated reading", "contact": "-"},
    "upwork_freelancer": {"kind": "marketplaces", "wired": False,
                          "access": "registry only - no permitted API (Freelancer said no 12-25); owner-run only",
                          "contact": "inside the platform, owner's account"},
    "leboncoin": {"kind": "classifieds", "wired": False, "blocked": True, "access": "BLOCKED (owner 12-25)", "contact": "never"},
    "allovoisins": {"kind": "local services", "wired": False, "blocked": True, "access": "BLOCKED (owner)", "contact": "never"},
}


def norm(label):
    """a model-written label -> a short bucket key (shape only, no meaning)"""
    s = " ".join(str(label or "").strip().lower().split())[:40]
    return s or "?"


def cat_of(it):
    return norm((it or {}).get("cat"))


def market_of(x):
    """a plan item or a lead -> its market: a country/region named by the plan or the qualifier, never its language"""
    x = x or {}
    return (str(x.get("country") or x.get("market") or "").strip().upper()[:12]) or "?"


def source_of(it):
    return str((it or {}).get("platform") or (it or {}).get("where") or "?").lower()[:20]


def cell(cat, src, mkt):
    return "%s|%s|%s" % (norm(cat), src or "?", mkt or "?")


def cat_weight(cs, cat):
    """yield per category (all its cells): qualified + contactable count most; never zero; '?' = 1 (no opinion)"""
    if cat == "?":
        return 1.0
    a = {k: 0.0 for k in ("attempts", "fresh", "maybe", "qualified", "contactable", "replied", "paid")}
    for k, v in (cs or {}).items():
        if k.split("|", 1)[0] == cat:
            for f in a:
                a[f] += float(v.get(f, 0) or 0)
    return (1.0 + 4.0 * a["qualified"] + 3.0 * a["contactable"] + 6.0 * a["replied"] + 10.0 * a["paid"] + 0.5 * a["maybe"]
            + 0.1 * a["fresh"]) / (1.0 + a["attempts"] / 20.0)


def cat_runs(cs, cat):
    return sum(int((v or {}).get("attempts", 0) or 0) for k, v in (cs or {}).items() if k.split("|", 1)[0] == cat)


def select(ranked, n, first, cs=None):
    """the round's searches. first = the provider-mandate searches (kept first, as before). Labelled categories: at most
    CAT_SHARE_MAX of n each; EXPLORE_SHARE of n goes to the least-tried labelled categories. '?' items are never capped
    (the old order). Slots a cap leaves empty are filled by the next ranked items (nothing wasted).
    -> (chosen, reserve) - reserve = the rest, in rank order (the pivot budget draws from it)"""
    cap = max(1, int(math.ceil(n * CAT_SHARE_MAX)))
    out, used, cnt = [], set(), {}

    def take(it, force=False):
        c = cat_of(it)
        if id(it) in used or len(out) >= n:
            return False
        if not force and c != "?" and cnt.get(c, 0) >= cap:
            return False
        out.append(it)
        used.add(id(it))
        cnt[c] = cnt.get(c, 0) + 1
        return True
    for it in first:
        take(it, force=True)                         # mandates first, never dropped by the cap
    # exploration floor: least-tried labelled categories, one search each in turn
    cats = []
    for it in ranked:
        c = cat_of(it)
        if c != "?" and c not in cats:
            cats.append(c)
    under = sorted([c for c in cats if cat_runs(cs, c) < EXPLORE_MIN_RUNS], key=lambda c: cat_runs(cs, c))
    k_exp = int(round(n * EXPLORE_SHARE))
    got = 0
    while under and got < k_exp and len(out) < n:
        progressed = False
        for c in list(under):
            it = next((x for x in ranked if id(x) not in used and cat_of(x) == c), None)
            if it is None:
                under.remove(c)
                continue
            if take(it):
                got += 1
                progressed = True
            if got >= k_exp or len(out) >= n:
                break
        if not progressed:
            break
    # the rest in rank order (the rank already carries category yield: kino_demand.pick_queries multiplies by cat_weight)
    rest = [x for x in ranked if id(x) not in used]
    for it in rest:
        take(it)
    for it in rest:                                  # cap left slots empty -> fill in rank order
        if len(out) >= n:
            break
        take(it, force=True)
    return out, [x for x in ranked if id(x) not in used]


def run_parallel(readers, workers=None, wait_s=None):
    """readers [(fn, it)] -> [(it, posts|None, error|None, seconds)] in the same order. Bounded pool; a reader still running
    after wait_s is abandoned ('time_cap') - it never blocks the others or the round."""
    if not readers:
        return []
    workers, wait_s = workers or READ_WORKERS, wait_s or ROUND_READ_S
    t0 = time.time()
    ex = _cf.ThreadPoolExecutor(max_workers=max(1, min(workers, len(readers))), thread_name_prefix="hunt_read")
    futs = []
    for fn, it in readers:
        def job(fn=fn):
            s = time.time()
            return fn(), time.time() - s
        futs.append((ex.submit(job), it))
    _cf.wait([f for f, _ in futs], timeout=wait_s)
    out = []
    for f, it in futs:
        if not f.done():
            f.cancel()
            out.append((it, None, "time_cap", round(time.time() - t0, 1)))
            continue
        try:
            got, secs = f.result()
            out.append((it, list(got or []), None, round(secs, 1)))
        except Exception as e:
            out.append((it, None, str(e)[:150], 0.0))
    ex.shutdown(wait=False, cancel_futures=True)
    return out


def pivot(reserve, wave_cells, k, slow_sources=()):
    # slow_sources: sources that timed out OR failed this round - the pivot tries independent ones (bounded, no retry)
    """the in-round pivot: k more searches from the reserve, away from the categories that gave no fresh post this round
    and from sources that timed out; categories not searched yet this round come first. Bounded: one pivot wave."""
    if k <= 0 or not reserve:
        return [], []
    dead = set(c for c, v in wave_cells.items() if v.get("fresh", 0) == 0)
    tried = set(c for c in wave_cells)
    dead_cats = set(c.split("|")[0] for c in dead) - set(c.split("|")[0] for c in tried - dead) - {"?"}
    ok = [x for x in reserve if source_of(x) not in slow_sources and (cat_of(x) == "?" or cat_of(x) not in dead_cats)]
    tried_cats = set(c.split("|")[0] for c in tried)
    ok.sort(key=lambda x: 0 if cat_of(x) not in tried_cats else 1)   # untried categories first (stable)
    return ok[:k], sorted(dead_cats)


def cap_read(posts, n, hot_bypass=("hot",)):
    """which fresh posts his model reads: the given order (freshness x market), at most CAT_READ_SHARE of n per labelled
    category; HOT posts are never held back by the cap; slots left empty are filled in order. -> (read, held_by_cap)"""
    cap = max(CAT_READ_MIN, int(math.ceil(n * CAT_READ_SHARE)))
    out, cnt, used = [], {}, set()
    for p in posts:
        if len(out) >= n:
            break
        c = norm(p.get("q_cat"))
        if p.get("fresh") in hot_bypass or c == "?" or cnt.get(c, 0) < cap:
            out.append(p)
            used.add(id(p))
            cnt[c] = cnt.get(c, 0) + 1
    for p in posts:
        if len(out) >= n:
            break
        if id(p) not in used:
            out.append(p)
            used.add(id(p))
    return out, [p for p in posts if id(p) not in used]


def bump(cs, key, **inc):
    c = cs.setdefault(key, {})
    for k, v in inc.items():
        if k == "skips":
            sk = c.setdefault("skips", {})
            for s, m in (v or {}).items():
                sk[s] = int(sk.get(s, 0)) + int(m)
        elif k == "last":
            c["last"] = v
        else:
            c[k] = round(float(c.get(k, 0) or 0) + float(v or 0), 2) if isinstance(v, float) else int(c.get(k, 0) or 0) + int(v or 0)
    return c


STAGES = (("raw", "hits"), ("fresh", "fresh"), ("genuine", "genuine"), ("qualified", "qualified"),
          ("contactable", "contactable"))


def diagnose(c):
    """one cell's counts -> (first stage at zero or '', cause). Counted structure only, never words. Causes: blocked_access,
    source_failure (errors/timeouts - access limit or a weak source), inadequate_coverage (too few tries to say anything),
    query_mismatch (the source answered, nothing matched), stale_low_demand (posts, none fresh), classifier_uncertainty
    (the model could not judge: refused / no money), no_genuine, not_qualified, no_contact, '' = produced contactable leads.
    A zero is about THIS coverage only - never 'no demand in the world'."""
    c = c or {}
    sk = c.get("skips") or {}
    att = int(c.get("attempts", 0) or 0)
    fails = int(sk.get("read_error", 0)) + int(sk.get("time_cap", 0))
    zero = next((name for name, f in STAGES if not int(c.get(f, 0) or 0)), "")
    if not zero:
        return "", ""
    if int(sk.get("blocked", 0)) and not int(c.get("hits", 0) or 0):
        return zero, "blocked_access"
    if att and fails * 2 >= att:
        return zero, "source_failure"
    if att < 3 and zero in ("raw", "fresh"):
        return zero, "inadequate_coverage"
    if zero == "raw":
        return zero, "query_mismatch"
    if zero == "fresh":
        return zero, "stale_low_demand"
    if int(sk.get("model_fail", 0)) or int(sk.get("budget_cap", 0)):
        return zero, "classifier_uncertainty"
    return zero, {"genuine": "no_genuine", "qualified": "not_qualified", "contactable": "no_contact"}[zero]


def learn(vocab, rec, plan_q="", now=0):
    """a real judged request teaches its category: the words of the search that found it, its source, place and language.
    A category seen for the first time is CREATED here from market evidence (origin 'evidence')."""
    c = norm(rec.get("category"))
    if c == "?":
        return None
    v = vocab.setdefault(c, {"first": now, "origin": "plan" if norm(rec.get("plan_cat")) == c else "evidence",
                             "requests": 0, "qualified": 0, "queries": [], "sources": {}, "markets": {}, "langs": {},
                             "subs": {}})
    v["requests"] += 1
    v["qualified"] += 1 if rec.get("qualified") else 0
    v["last"] = now
    for k, x in (("sources", rec.get("source") or rec.get("where")), ("markets", rec.get("market")),
                 ("langs", rec.get("lang")), ("subs", norm(rec.get("subcategory")))):
        x = str(x or "?")[:40]
        v[k][x] = int(v[k].get(x, 0)) + 1
        if len(v[k]) > 30:
            v[k] = dict(sorted(v[k].items(), key=lambda kv: -kv[1])[:30])
    q = str(plan_q or "")[:80]
    if q and q not in v["queries"] and (rec.get("qualified") or len(v["queries"]) < 6):
        v["queries"] = (v["queries"] + [q])[-12:]
    return c


def vocab_lines(vocab, n=25):
    rows = sorted((vocab or {}).items(), key=lambda kv: (-kv[1].get("qualified", 0), -kv[1].get("requests", 0)))[:n]
    return "\n".join("%s (%s): %d real requests, %d qualified; places %s; languages %s; words that found them: %s" % (
        c, v.get("origin"), v.get("requests", 0), v.get("qualified", 0), ",".join(list(v.get("markets") or {})[:6]),
        ",".join(list(v.get("langs") or {})[:6]), " / ".join(v.get("queries") or [])[:200]) for c, v in rows)


def coverage_line(R):
    cv = R.get("coverage") or {}
    return ("COVERAGE %d categories, %d sources, %d markets searched | pivot %d searches (from: %s) | skips %s | read cap held %d"
            " | zero-stage causes %s | new categories %s"
            % (len(cv.get("cats") or []), len(cv.get("sources") or []), len(cv.get("markets") or []),
               int(cv.get("pivot", 0)), ",".join(cv.get("pivot_from") or []) or "-",
               {k: v for k, v in (cv.get("skips") or {}).items() if v} or "{}", int(cv.get("read_held", 0)),
               cv.get("causes") or "{}", ",".join(cv.get("new_cats") or []) or "-"))
