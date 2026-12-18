"""kino_demand.py - 2026-12-18 (owner approval): the COMMERCIAL demand hunt, apart from friendship (kino_friends) and help.

A public request is warm for an hour or three, so every 15 minutes he reads ALL his search phrases (no rotation) on Bluesky,
the Mastodon hiring tags and the n8n community job board. Search phrases only FIND posts; what a post means (advice wanted /
help wanted / ready to pay, still open, something he can deliver, a buyer and not a seller) is decided by his model, never by
word lists. A qualified request becomes a lead in the ONE lead store (kino_income "opps", status lead_act) -> his agenda
'apply' row -> he writes the answer himself through the normal gates (skeet/toot + kino_friends.first, kino_mail). Nothing is
sent from here.

Contact: a public reply under the post (Bluesky / fediverse) or the email printed in a hiring post that asks for it. No DMs,
no Reddit, no paid API. Its reading has its own protected 1 USD/day (spend-guard lane "demand").
The test runs 48 h from the first round; after that the hunt stops and only the follow-up of leads in flight goes on.
Ledger (kino_demand.json): rounds (searches made, posts read, fresh, judged) + one record per post judged.
Off switch: DEMAND_OFF.flag next to this file.
"""
import json
import os
import re
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_demand.json")
LOG = os.path.join(HERE, "kino_demand.log")
OFF = os.path.join(HERE, "DEMAND_OFF.flag")
UA = "KinoDemand/1.0 (+https://kinoverseai.com)"

EVERY_S = 900                  # every 15 min
TEST_H = 48                    # the owner's 48 h test
HOT_S, WARM_S = 3600, 3 * 3600 # under 1 h = hot, under 3 h = warm; older = gone cold (not judged)
OPEN_JOB_S = 72 * 3600         # a hiring post on a job board that is still OPEN (topic not closed) may be up to 3 days old
READ_MAX = 24                  # posts read by the cheap model a round (newest first)
SEEN_KEEP_S = 4 * 86400
# discovery only (what to search for) - meaning is the model's job
BSKY_Q = ["looking for someone to build a website", "need a website for my business", "need someone to fix my website",
          "looking for a web developer", "need a landing page", "website broken help", "need help with my wordpress site",
          "need someone to automate", "looking for a freelancer", "can anyone recommend a freelancer", "will pay someone to",
          "need a logo and flyer", "need help with excel", "need a virtual assistant", "need leads for my business",
          "looking for a developer to fix", "hiring a freelancer", "je cherche un développeur", "besoin d'un site internet",
          "cherche un freelance", "busco desarrollador web", "necesito una página web", "preciso de um site", "suche webdesigner"]
MASTO = [("mastodon.social", "hiring"), ("mastodon.social", "fedihire"), ("mastodon.social", "getfedihired"),
         ("mastodon.social", "forhire"), ("mastodon.social", "freelance")]
N8N_JOBS = "https://community.n8n.io/c/jobs/13/l/latest.json"
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")   # structure (an address), not meaning
_TOK = {"t": 0.0, "tok": None}


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), line))
    except Exception:
        pass


def _st():
    return __import__("kino_state")


def _fix(d):
    for k, v in (("rounds", []), ("leads", {}), ("seen", {})):
        d.setdefault(k, v)
    return d


def _j(path=None):
    return _fix(_st().read(path or STORE, default=dict) or {})


def _mut(fn, path=None):
    out = []

    def f(d):
        out.append(fn(_fix(d)))
    _st().update(path or STORE, f, default=dict)
    return out[0] if out else None


def _ts(s):
    """ISO time -> epoch (None if unreadable)"""
    try:
        s = str(s).replace("Z", "+00:00")
        import datetime
        return datetime.datetime.fromisoformat(s).timestamp()
    except Exception:
        return None


def _plain(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(h or ""))).strip()


def _get(url):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=20))


# ------------------------------------------------------------------------------------------------ reading (no model)
def _bsky_tok():
    if not _TOK["tok"] or time.time() - _TOK["t"] > 3600:
        import kino_post as KP
        _TOK["tok"], _TOK["t"] = KP._bsky_session()[0], time.time()
    return _TOK["tok"]


def read_bsky(q, tok):
    import kino_post as KP
    r = KP._bsky("app.bsky.feed.searchPosts?q=%s&limit=25&sort=latest" % urllib.parse.quote(q), None, tok)
    out = []
    for p in r.get("posts") or []:
        rec = p.get("record") or {}
        if rec.get("reply"):
            continue                                       # a reply inside someone's thread is not a request
        a = p.get("author") or {}
        out.append({"src": "demand_bsky", "where": "bluesky", "who": "@" + str(a.get("handle")), "name": a.get("displayName") or "",
                    "text": str(rec.get("text") or ""), "url": p.get("uri"), "posted": _ts(rec.get("createdAt") or p.get("indexedAt")),
                    "replies": int(p.get("replyCount") or 0), "q": q, "channel": "bsky_reply"})
    return out


def read_masto(host, tag):
    out = []
    for s in _get("https://%s/api/v1/timelines/tag/%s?limit=30" % (host, tag)) or []:
        a = s.get("account") or {}
        if a.get("bot") or s.get("in_reply_to_id") or s.get("reblog"):
            continue
        acct = a.get("acct") or ""
        out.append({"src": "demand_fedi", "where": "mastodon", "who": "@" + (acct if "@" in acct else acct + "@" + host),
                    "name": a.get("display_name") or "", "text": _plain(s.get("content")), "url": s.get("url") or s.get("uri"),
                    "posted": _ts(s.get("created_at")), "replies": int(s.get("replies_count") or 0), "q": "#" + tag,
                    "channel": "fedi_reply"})
    return out


def read_n8n():
    """the n8n community Jobs category: its rules ask every hiring post to give an email or a form to apply"""
    out = []
    for t in (_get(N8N_JOBS).get("topic_list") or {}).get("topics") or []:
        if t.get("pinned") or t.get("closed") or t.get("archived"):
            continue
        out.append({"src": "demand_n8n", "where": "n8n", "who": "", "name": "", "text": "", "url":
                    "https://community.n8n.io/t/%s/%s" % (t.get("slug"), t.get("id")), "posted": _ts(t.get("created_at")),
                    "replies": int(t.get("posts_count") or 1) - 1, "q": "n8n jobs", "channel": "email", "tid": t.get("id"),
                    "title": t.get("title") or "", "open_board": True})
    return out


def _n8n_body(p):
    try:
        d = _get("https://community.n8n.io/t/%s.json" % p["tid"])
        first = (d.get("post_stream") or {}).get("posts") or [{}]
        p["who"] = "@" + str(first[0].get("username") or "")
        p["text"] = (p.get("title") + "\n" + _plain(first[0].get("cooked")))[:2000]
        m = _EMAIL.findall(p["text"])
        p["contact"] = m[0] if m else ""
    except Exception as e:
        _log("n8n body %s: %s" % (p.get("tid"), str(e)[:120]))
    return p


# ------------------------------------------------------------------------------------------------ judging (his model)
def _catalogue():
    try:
        import kino_catalogue as C
        return "\n".join("%s: %s (%s EUR)" % (x["key"], x["en"], x["eur"]) for x in C.live())
    except Exception:
        return ""


SCAN_SYS = (
    "You read short public posts for Kino, an AI assistant who sells small digital services. For EACH post say what the "
    "AUTHOR wants. level: 'none' (sharing, news, selling their own service, a job ad for a salaried employee, a joke), "
    "'advice' (wants an opinion or a tip, no one to do it), 'help' (wants someone to do a task for them), 'pay' (clearly "
    "ready to pay or hire someone for a task). seller: true if the author is offering their own services. Any language. "
    "Answer ONLY a JSON array: [{\"i\": 1, \"level\": \"none|advice|help|pay\", \"seller\": false}]")

QUAL_SYS = (
    "You are Kino deciding whether a public post is a REAL customer for you right now. Your services (key: what, price):\n%s\n\n"
    "For EACH post answer: level ('advice' | 'help' | 'pay' - read the author's real intent, not keywords); buyer ('person' | "
    "'business' | 'agency' | 'seller' if they sell services themselves); unresolved (true unless the post or its context shows "
    "it is already solved/filled); service (the ONE key above you would deliver, or '' if none fits); budget_eur (stated, else "
    "0); minutes (your honest time to do it); owner_needed (a contract, a call, an ID, an account in a human's name, a "
    "physical visit - else ''); why (one short line: why this is or is not a customer for you). Answer ONLY a JSON array: "
    "[{\"i\":1,\"level\":\"\",\"buyer\":\"\",\"unresolved\":true,\"service\":\"\",\"budget_eur\":0,\"minutes\":60,"
    "\"owner_needed\":\"\",\"why\":\"\"}]")


def _ask(system, user, model):
    """his model, booked to the 'demand' lane (lane_of maps kino_demand:*). None = refused or no answer."""
    import robot_warm as W
    raw = W.ask_text(system, user, model=model, timeout=120, log=LOG, warm=False) or ""
    m = re.search(r"\[.*\]", raw, re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except Exception:
        return None


def scan(posts, brain=None):
    """cheap first read (haiku): who might be asking for help at all -> {i: verdict}"""
    if not posts:
        return {}
    user = "\n\n".join("POST %d:\n%s" % (k + 1, str(p.get("text") or "")[:700]) for k, p in enumerate(posts))
    res = (brain or _ask)(SCAN_SYS, user, "haiku")
    return {int(v.get("i")): v for v in res or [] if isinstance(v, dict) and str(v.get("i", "")).isdigit()} if res else None


def qualify(posts, brain=None):
    """his real judgement (sonnet) on the few that may be asking: -> {i: verdict}"""
    if not posts:
        return {}
    user = "\n\n".join("POST %d (%s, %s, %d replies so far):\n%s" % (k + 1, p["where"], p.get("age", ""), p.get("replies", 0),
                                                                     str(p.get("text") or "")[:1500]) for k, p in enumerate(posts))
    res = (brain or _ask)(QUAL_SYS % _catalogue(), user, "sonnet")
    return {int(v.get("i")): v for v in res or [] if isinstance(v, dict) and str(v.get("i", "")).isdigit()} if res else None


# ------------------------------------------------------------------------------------------------ the round
def _fresh_label(p, now):
    age = now - float(p.get("posted") or 0)
    if age < 0:
        age = 0
    if age < HOT_S:
        return "hot", age
    if age < WARM_S:
        return "warm", age
    if p.get("open_board") and age < OPEN_JOB_S:
        return "open", age                                 # a job-board post still open (not closed by its board)
    return None, age


def _to_income(p, v, now):
    """a qualified request -> the ONE lead store (kino_income opps) with the existing money check (_lead_state)"""
    import kino_income as KI
    oid = "demand:" + re.sub(r"[^A-Za-z0-9]+", "_", str(p["url"]))[-90:]
    contact = p.get("contact") or (p.get("who") if p["channel"] in ("bsky_reply", "fedi_reply") else "")
    o = {"id": oid, "src": p["src"], "via": p["where"], "kind": "lead", "title": str(p.get("title") or p["text"])[:200],
         "url": p["url"], "text": str(p["text"])[:2000], "tags": [], "amount": 0, "currency": "EUR", "rail": "to_agree",
         "pay_state": "to_agree", "grade": "", "lane": "agent", "accept": "client", "claims_open": True,
         "posted": p.get("posted"), "expires": None, "first": now, "status": "lead",
         "extra": {"contact": contact, "channel": p["channel"], "author": p.get("who"), "fresh": p.get("fresh"),
                   "level": v.get("level"), "buyer": v.get("buyer"), "service": v.get("service")}}
    try:
        import kino_catalogue as C
        eur = float(v.get("budget_eur") or 0) or float((C.get(v.get("service")) or {}).get("eur") or 0)
    except Exception:
        eur = float(v.get("budget_eur") or 0)
    lj = {"genuine": True, "fit": "contract", "can_do": bool(v.get("service")), "ai_ok": "unknown",
          "owner_needed": v.get("owner_needed") or "", "minutes": v.get("minutes"), "budget_usd": round(eur * 1.08, 2),
          "kind": v.get("service") or "other", "odds": "high" if v.get("level") == "pay" else "medium",
          "why": v.get("why") or ""}
    st, ce = KI._lead_state(o, lj)
    o.update({"lj": lj, "status": st, "work_kind": lj["kind"], "judged": now, "why": str(lj["owner_needed"] or lj["why"])[:200]})
    if ce:
        o["cash_ev"] = ce

    def f(d):
        if oid not in d["opps"]:
            d["opps"][oid] = o
            KI._bump(d, "leads_judged")
            if st == "lead_act":
                KI._bump(d, "leads_act")
    KI._mut(f)
    return oid, st, (ce or {}).get("ev_usd")


def hunt(now=None, readers=None, brain=None, store=None, to_income=None):
    """one round. readers/brain/store/to_income are for tests (synthetic posts, no network, no model)."""
    now = now or time.time()
    d0 = _j(store)
    start = float(d0.get("start") or 0)
    if not start:
        start = now
        _mut(lambda d: d.setdefault("start", now), store)
    if now - start > TEST_H * 3600:
        return {"stopped": "48 h test over"}
    R = {"t": now, "searches": 0, "read": 0, "errors": 0, "fresh": 0, "cold": 0, "new": 0, "scanned": 0, "maybe": 0,
         "judged": 0, "qualified": 0, "acted": 0}
    posts = []
    if readers is None:
        tok = None
        try:
            tok = _bsky_tok()
        except Exception as e:
            _log("bsky login: %s" % str(e)[:120])
        readers = ([(lambda q=q: read_bsky(q, tok)) for q in BSKY_Q] if tok else []) + \
                  [(lambda h=h, t=t: read_masto(h, t)) for h, t in MASTO] + [read_n8n]
    for r in readers:
        R["searches"] += 1
        try:
            posts += r()
        except Exception as e:
            R["errors"] += 1
            _log("read failed: %s" % str(e)[:150])
    R["read"] = len(posts)
    seen = d0.get("seen") or {}
    uniq, authors = {}, set()
    for p in sorted(posts, key=lambda p: -float(p.get("posted") or 0)):
        if not p.get("url") or p["url"] in seen or p["url"] in uniq:
            continue
        lab, age = _fresh_label(p, now)
        if not lab:
            R["cold"] += 1
            continue
        if p.get("who") and p["who"] in authors:
            continue                                       # one post per author a round
        authors.add(p.get("who"))
        p["fresh"], p["age"] = lab, "%d min old" % (age // 60)
        uniq[p["url"]] = p
    fresh = list(uniq.values())[:READ_MAX]
    R["fresh"] = len(uniq)
    for p in fresh:
        if p["src"] == "demand_n8n" and not p.get("text"):
            _n8n_body(p)
    fresh = [p for p in fresh if str(p.get("text") or "").strip()]
    R["new"] = len(fresh)
    sv = scan(fresh, brain) if fresh else {}
    if sv is None:                                         # refused / no answer: nothing marked seen, next round retries
        _log("ROUND scan got no answer (budget or model) - %d posts wait" % len(fresh))
        R["note"] = "scan refused"
        _mut(lambda d: d["rounds"].append(R) or d.update(rounds=d["rounds"][-800:]), store)
        return R
    R["scanned"] = len(fresh)
    maybe = [p for k, p in enumerate(fresh) if str((sv.get(k + 1) or {}).get("level")) in ("help", "pay")
             and not (sv.get(k + 1) or {}).get("seller")]
    R["maybe"] = len(maybe)
    qv = qualify(maybe, brain) if maybe else {}
    recs = {}
    for k, p in enumerate(fresh):
        s = sv.get(k + 1) or {}
        recs[p["url"]] = {"url": p["url"], "src": p["src"], "where": p["where"], "who": p.get("who"), "q": p.get("q"),
                          "text": str(p.get("text") or "")[:600], "posted": p.get("posted"), "found": now, "fresh": p["fresh"],
                          "scan": s.get("level"), "seller": bool(s.get("seller"))}
    if qv is None:
        _log("ROUND qualify got no answer - %d maybes kept unjudged" % len(maybe))
        R["note"] = "qualify refused"
        for p in maybe:
            recs.pop(p["url"], None)                       # judged next round
    else:
        for k, p in enumerate(maybe):
            v = qv.get(k + 1)
            if not isinstance(v, dict):
                recs.pop(p["url"], None)
                continue
            R["judged"] += 1
            rec = recs[p["url"]]
            rec.update({"level": v.get("level"), "buyer": v.get("buyer"), "unresolved": v.get("unresolved"),
                        "service": v.get("service"), "why": str(v.get("why") or "")[:200],
                        "owner_needed": v.get("owner_needed") or "", "budget_eur": v.get("budget_eur")})
            ok = (v.get("level") in ("help", "pay") and v.get("buyer") in ("person", "business", "agency")
                  and v.get("unresolved") is not False and v.get("service"))
            if p["channel"] == "email" and not p.get("contact"):
                ok, rec["why"] = False, ("no email printed in the post - " + rec["why"])[:200]
            rec["qualified"] = bool(ok)
            if ok:
                R["qualified"] += 1
                try:
                    oid, st, ev = (to_income or _to_income)(p, v, now)
                    rec.update({"opp": oid, "income_status": st, "ev_usd": ev, "contact": p.get("contact") or p.get("who"),
                                "channel": p["channel"]})
                    if st == "lead_act":
                        R["acted"] += 1
                except Exception as e:
                    rec["income_status"] = "error: %s" % str(e)[:80]
                _log("LEAD %s %s %s -> %s | %s" % (p["fresh"], v.get("level"), p["url"], rec.get("income_status"), rec["why"][:90]))

    def f(d):
        for u, rec in recs.items():
            d["seen"][u] = now
            d["leads"][u] = rec
        d["seen"] = {u: t for u, t in d["seen"].items() if now - float(t) < SEEN_KEEP_S}
        d["rounds"] = (d["rounds"] + [R])[-800:]
    _mut(f, store)
    _log("ROUND %d searches, %d read, %d fresh, %d new, %d maybe, %d judged, %d qualified, %d to his agenda"
         % (R["searches"], R["read"], R["fresh"], R["new"], R["maybe"], R["judged"], R["qualified"], R["acted"]))
    return R


def asked_lead(url, store=None):
    """(who, where) if `url` is a request his hunt qualified (kino_friends treats it as someone who ASKED), else None"""
    if not url:
        return None
    r = (_j(store)["leads"]).get(url) or {}
    if r.get("qualified") and r.get("who") and r.get("where") in ("bluesky", "mastodon"):
        return r["who"], r["where"]
    return None


# ------------------------------------------------------------------------------------------------ follow-up (what happened)
def sync(now=None, store=None):
    """what he did with each lead and what came back - read from his own records (nothing sent here):
    a reply under the post = kino_friends 'met' with that url; their answer = an incoming note from that author after it;
    an email lead = kino_income (mailbox) status applied / answered."""
    now = now or time.time()
    try:
        import kino_friends as KFG
        met = {m.get("url"): m for m in (KFG._load().get("met") or [])}
    except Exception:
        met = {}
    try:
        import kino_online as KO
        people = KO._load().get("people") or {}
    except Exception:
        people = {}
    try:
        import kino_income as KI
        opps = KI._j()["opps"]
    except Exception:
        opps = {}

    def f(d):
        for u, r in d["leads"].items():
            if not r.get("qualified"):
                continue
            o = opps.get(r.get("opp") or "") or {}
            if o.get("status"):
                r["income_status"] = o["status"]
            m = met.get(u)
            if m and not r.get("replied"):
                r["replied"], r["reply"] = float(m.get("t") or now), str(m.get("text") or "")[:400]
            if not r.get("replied") and o.get("status") in ("applied", "answered"):
                r["replied"] = float(o.get("applied") or now)
            if r.get("replied") and not r.get("answered"):
                if o.get("status") == "answered":
                    r["answered"] = now
                who = str(r.get("who") or "")
                p = people.get(who) or people.get(who.lstrip("@")) or {}
                got = [x for x in p.get("said") or [] if x.get("dir") == "in" and float(x.get("t") or 0) > r["replied"]]
                if got:
                    r["answered"], r["answer"] = float(got[0]["t"]), str(got[0].get("text") or "")[:400]
    _mut(f, store)


def loop(first_delay=300):
    import kino_state as KS

    def go():
        try:
            hunt()
        except Exception as e:
            _log("ROUND failed: %s" % str(e)[:200])
        try:
            sync()
        except Exception as e:
            _log("SYNC failed: %s" % str(e)[:200])
    KS.periodic("demand", EVERY_S, go, lane="operations", first_delay=first_delay, skip=lambda: os.path.exists(OFF))


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["once"]:
        print(json.dumps(hunt(), indent=1))
        sync()
