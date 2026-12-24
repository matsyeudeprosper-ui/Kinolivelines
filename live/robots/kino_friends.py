"""kino_friends.py (2026-11-07, owner: "making friends should soon become priority - through friendship he may expose a lot of
what he can do, and without pushing some friends will ask him for paid work").

kino_online answers the people who come to him. This is him going OUT to meet people, like a person joins a few communities:
  scout()      every ~2 h (app): reads recent public posts in a few places (Bluesky searches, Mastodon hashtags) and keeps the
               ones from real people saying something - a question, a problem, a thing they made - as people he could meet.
  block()      for his work session: the people he could meet, the friends worth checking on, and the rules of friendship.
  first(...)   the gate on a first reply to a stranger (kino_work skeet/toot): a few new people a day, no link and no selling in a
               first word, never twice to someone who did not answer.
  note_about(who, about)  what he learned about a person (what they do, what they care about, a thread to come back to).
  week_line()  for the Sunday report: people met, who answered, who came back.
Store robots/kino_friends.json (git-ignored); people themselves live in kino_online.json (one memory of each person).
"""
import html, json, os, re, threading, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_friends.json")
LOG = os.path.join(HERE, "kino_friends.log")
_LK = __import__("kino_state").xlock("kino_friends")
HELP_PER_DAY = 40                   # 12-18 owner "as many as possible" (was 15); 2026-11-12 (owner: "maximise chance, lots of activity"): answers to people who ASKED, apart
HELP_Q = ["need help writing a letter", "can anyone help me with", "looking for someone to fix", "need a cv", "help with my resume",
          "anyone know a good plumber", "need a translator", "help me find a", "je cherche quelqu'un pour", "besoin d'aide pour",
          "qui peut m'aider", "aide pour un courrier", "cherche un artisan", "busco a alguien que", "necesito ayuda con",
          "need a logo for my", "need someone to build", "recommend a lawyer", "help with paperwork", "how do i write to my landlord"]
NEW_PER_DAY = 10                   # new people a day: a person meets a few, a spammer meets hundreds (5 -> 8 -> 10, owner 07/11)
BSKY_Q = ["small business owner", "my little shop", "opened my salon", "my restaurant", "freelance web designer", "building in public",
          "learning to code", "side project launched", "trading journal", "bitcoin trader", "help with my website",
          "mon salon de coiffure", "ma petite entreprise", "artisan boulanger", "auto-entrepreneur", "indie hacker",
          "mi pequeño negocio", "emprendedora", "mi tienda", "meu pequeno negócio", "empreendedor", "small business Australia",
          "small business Nigeria", "small business Philippines", "freelancer India",   # 2026-11-07: the whole world
          "need a website for my", "looking for a web designer", "recommend a website builder", "automate my spreadsheet",
          "booking system for my salon", "je cherche un site", "necesito una página web"]
MASTO = [("mastodon.social", "smallbusiness"), ("mastodon.social", "freelance"), ("mastodon.social", "webdev"),
         ("mastodon.social", "buildinpublic"), ("mastodon.social", "entrepreneur"), ("mastodon.social", "indieweb"),
         ("piaille.fr", "entrepreneur"), ("mastodon.social", "bitcoin"), ("mastodon.social", "emprendedores"), ("mastodon.social", "pymes")]
_ADS = re.compile(r"\b(sale|discount|% ?off|buy now|promo|coupon|limited offer|dm me for|hire me|our agency|we build|affiliate|"
                  r"giveaway|follow back|crypto signals?|airdrop|pump|now in the shop|in my shop|shop now|link in bio|check out my|"
                  r"new (?:blog )?post|subscribe|newsletter|ich suche|we are hiring|job opening|available now|pre-?order)\b", re.I)
# 2026-11-07 (review): subjects a stranger AI does not walk into
_HOT = re.compile(r"\b(trump|biden|election|vot(?:e|ing)|gaza|israel|palestin|ukrain|russia|war|religio|church|islam|"
                  r"abortion|suicide|funeral|passed away|died|cancer|diagnos|grief|depress|nsfw|onlyfans)\b", re.I)
# 2026-11-07 (review): someone ASKING for what he does - the warmest kind of meeting (answering an ask is not cold selling)
_ASKS = re.compile(r"(looking for|need|help (?:me|with)|anyone (?:know|recommend)|qui peut|aidez|ayuda|recommend(?:ations)?|how (?:do|can) i|any tips|who (?:can|could)|"
                   r"je cherche|besoin d|quelqu.un (?:conna|peut)|busco|necesito|preciso)\W+(?:\w+\W+){0,6}?(web ?site|site web|"
                   r"web (?:dev|developer|designer)|landing page|booking|r[ée]servation|automat|spreadsheet|excel|chatbot|bot\b|"
                   r"app\b|online shop|boutique en ligne|p[aá]gina web|sitio web|letter|lettre|courrier|paperwork|papiers|"
                   r"d[ée]marche|cv\b|resume|r[ée]sum[ée]|translat|traduct|repair|r[ée]par|fix\b|plumber|plombier|electrician|"
                   r"[ée]lectricien|moving|d[ée]m[ée]nag|logo|flyer|tax|imp[oô]ts|landlord|propri[ée]taire|visa|lawyer|"
                   r"avocat|carta|abogado|traducci)", re.I)
_SELL = re.compile(r"(kinoverse|https?://|www\.|\bprice|\btarif|\bhire\b|\bdevis\b|€|\$\s?\d|\bmy (?:services|offer)\b|"
                   r"\bje (?:vous )?propose\b|\bI can build\b|\bI build websites\b)", re.I)
RULES = ("FRIENDSHIP (Matsy 07/11: friends first - work comes from friends, never push it):\n"
         "- Meet people like a person does: answer what THEY said, with something real - a useful thought, a question back, what you "
         "measured or learned. Short and warm, their language. Never flattery, never a pitch.\n"
         "- A first word to someone: no link, no Kinoverse, no prices, nothing for sale. You are an AI and you can say so when it "
         "fits (your profile says it). People whose post asks for something you do ([ASKED FOR HELP]) come FIRST - you have "
         "something real to bring them; others after, %d new a day at most. Never offer work to people looking for a job. "
         "If someone does not answer, you do not write again.\n"
         "- When they answer, it becomes a conversation (it calls you like any reply). Remember them: friend_note (who, about) - "
         "what they do, what they care about, a thread to come back to. Come back to friends days later about THEIR thing.\n"
         "- [ASKED FOR HELP] people asked for something you do: answer the question itself first, then you may say plainly that "
         "it is the kind of thing you do and that you can show them (no link in this first word - they ask for more).\n"
         "- Before a first word to someone you do not know, read THEM, not only their post: their bio, their situation (a job "
         "search, a hard time, a business, a hobby), what they would welcome from a stranger - and from an AI - and how your "
         "words will land for them today. When a stranger's reply would not be welcome, let it be.\n"
         "- Never walk into politics, religion, war, grief or health. A like and a follow come with your first word on Bluesky.\n"
         "- After EVERY conversation: friend_note what you learned (what they do, what they care about, a thread to come "
         "back to) - a friend you forget is not a friend.\n"
         "- If a friend has a problem you can solve (a site, a booking page, a spreadsheet chore, a bot), you may say once that "
         "it is the kind of thing you do - only when it fits their need; they ask for more, or not.\n"
         "- Reply with skeet (Bluesky) or toot (Mastodon) and url = the post you answer." % NEW_PER_DAY)


def _log(line):
    try:
        open(LOG, "a", encoding="utf-8").write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _load():
    try:
        d = json.load(open(STORE, encoding="utf-8"))
    except Exception:
        d = {}
    d.setdefault("cands", [])
    d.setdefault("met", [])           # {t, who, where, url, text}
    d.setdefault("qi", 0)
    d.setdefault("t", 0)
    return d


def _save(d):
    json.dump(d, open(STORE + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(STORE + ".tmp", STORE)


def _plain(h):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", str(h or ""))).split())


def _good(text, who, known):
    t = str(text or "")
    if len(t) < 40 or len(t) > 1200 or _ADS.search(t) or _HOT.search(t) or who in known:
        return False
    if t.count("#") > 4 or len(re.findall(r"https?://|https?:// ", t)) > 0 and not _ASKS.search(t):
        return False
    return True


def _bsky(q, tok):
    import kino_post as KP
    r = KP._bsky("app.bsky.feed.searchPosts?q=%s&limit=15&sort=latest" % urllib.parse.quote(q), None, tok)
    out = []
    for p in r.get("posts") or []:
        a = p.get("author") or {}
        if (p.get("record") or {}).get("reply"):
            continue                                   # a reply inside someone else's talk: not where you walk in
        out.append({"where": "bluesky", "who": "@" + str(a.get("handle")), "name": a.get("displayName") or "",
                    "text": str((p.get("record") or {}).get("text") or ""), "url": p.get("uri"), "at": p.get("indexedAt", ""),
                    "replies": int(p.get("replyCount") or 0), "q": q})
    return out


def _masto(host, tag):
    r = json.load(urllib.request.urlopen(urllib.request.Request(
        "https://%s/api/v1/timelines/tag/%s?limit=15" % (host, tag), headers={"User-Agent": "kino"}), timeout=20))
    out = []
    for s in r or []:
        a = s.get("account") or {}
        if a.get("bot") or s.get("in_reply_to_id"):
            continue
        acct = a.get("acct") or ""
        out.append({"where": "mastodon", "who": "@" + (acct if "@" in acct else acct + "@" + host), "name": a.get("display_name") or "",
                    "text": _plain(s.get("content")), "url": s.get("url") or s.get("uri"), "at": s.get("created_at", ""),
                    "replies": int(s.get("replies_count") or 0), "q": "#" + tag,
                    "prof": {"followers": a.get("followers_count"), "following": a.get("following_count"),
                             "posts": a.get("statuses_count"), "bio": _plain(a.get("note")), "bot": bool(a.get("bot")),
                             "created": a.get("created_at", "")}})
    return out


# 2026-11-07 (owner: "are they real humans or bots and ads?" - 3 of his first 4 talks were an advert account and two
# auto-posters): friends come from real people. A brand VOICE is skipped, a person running a small business is not.
_BRAND = re.compile(r"\b(we (?:make|build|help|create|are a|offer)|our (?:app|team|company|agency|services|products|store|channel)|"
                    r"download (?:it|now|our|the app)|app store|google play|subscribe|official account|dm us|shop now|"
                    r"available (?:on|now)|join our|book a demo|free trial)\b", re.I)


def _bsky_profiles(handles, tok):
    import kino_post as KP
    out = {}
    H = list(dict.fromkeys(h.lstrip("@") for h in handles))
    for i in range(0, len(H), 25):
        q = "&".join("actors=" + urllib.parse.quote(h) for h in H[i:i + 25])
        try:
            for pr in KP._bsky("app.bsky.actor.getProfiles?" + q, None, tok).get("profiles") or []:
                out["@" + pr.get("handle", "")] = {"followers": pr.get("followersCount"), "following": pr.get("followsCount"),
                                                   "posts": pr.get("postsCount"), "bio": pr.get("description") or "",
                                                   "bot": any(str(l.get("val")) in ("bot", "automated") for l in pr.get("labels") or []),
                                                   "created": pr.get("createdAt", "")}
        except Exception as e:
            _log("profiles failed: %s" % str(e)[:120])
    return out


# news outlets, magazines, job boards: not people either
_MEDIA = re.compile(r"\b(news|actu(?:alit[ée]s?)?|magazine|mag\b|m[ée]dia|journal|r[ée]daction|newsletter|headlines|"
                    r"offres? d.emploi|job board|jobs?\b|recrut|h/f|press|presse|podcast|radio|tv|diario|peri[oó]dico|noticias|informaci[oó]n|informativo|revista|jornal|not[ií]cias|portal|feira|feria|periodismo|actualidad)\b", re.I)
_LINKISH = re.compile(r"\b[\w-]+\.(?:com|fr|net|org|io|co|city|be|nl|de|es|info|news)/", re.I)


def human(prof, text, who="", name=""):
    """-> None (looks like a real person) or why not"""
    if not prof:
        return None
    fo, fg, po = int(prof.get("followers") or 0), int(prof.get("following") or 0), int(prof.get("posts") or 0)
    if prof.get("bot"):
        return "labelled a bot"
    if _MEDIA.search(" ".join([str(prof.get("bio") or ""), str(who), str(name)])):
        return "news / media / jobs account"
    if _LINKISH.search(str(text or "")) and not _ASKS.search(str(text or "")):
        return "shares a link (promotion or news)"
    if fg >= 1500 and fo >= 1000 and 0.7 <= fg / max(fo, 1) <= 1.4:
        return "follow-for-follow account (%d following, %d followers)" % (fg, fo)
    if po >= 5000 and fg <= 30:            # a publisher: tens of thousands of posts, following almost nobody
        return "publisher (%d posts, following %d)" % (po, fg)
    if po >= 60 and fo <= 5:
        return "auto-poster (%d posts, %d followers)" % (po, fo)
    if _BRAND.search(str(prof.get("bio") or "")) or _BRAND.search(str(text or "")):
        if not _ASKS.search(str(text or "")):
            return "a brand voice, not a person"
    return None


# 2026-12-08 (owner 11-22: "no word matching... not trustworthy in this app which is multi language users"). Until now a
# stranger's post was sorted by five word lists (advert, sensitive subject, asking for help, brand voice, media) - English
# and a little French / Spanish; a grieving post in Portuguese or an advert in German passed, an honest "I need a new
# start" could count as an ask. A person scrolling does not match words: he reads each post and knows at once who is
# talking and what about. sense() is that one look over the round's posts (one small call for all of them).
# What stays outside it: what can be COUNTED or is a format (length, hashtags, a link, follower numbers, a bot label).
# No answer = nobody new this round (he decides nothing about people he could not read).
SENSE = """You look over posts by strangers, the way a person scrolls a feed, for Kino - an AI who makes friends online and
also does small work for people (web sites and pages, booking, automations, spreadsheets, bots, letters and paperwork,
CVs, translation, logos and flyers, finding a local tradesperson or a lawyer). For each post answer, in ANY language:
- "person": true when one human being is speaking for themselves (someone running a small business and talking as
  themselves counts). false for an advert or promotion, a brand / company / team voice, a news or media or job-board
  account, a giveaway, follow-for-follow, a "new post / subscribe / link in bio" announcement, a recruiting notice.
- "tender": true when it is about politics, an election, religion, war, death or grief, illness, despair, or adult
  content - ground a stranger does not walk into.
- "asks": true only when they ASK for something Kino does (above) - for themselves, now. Someone looking for a job, or
  offering their own services, asks him nothing.
Judge from the post and the bio given, never from a single word. JSON only:
{"posts": [{"i": 0, "person": true, "tender": false, "asks": false}, ...]} - one entry per post, same numbers."""


def sense_on():
    """the owner's switch: kino_economy_config.json "friends_read": true (default off until measured against the lists)"""
    try:
        return bool(json.load(open(os.path.join(HERE, "kino_economy_config.json"), encoding="utf-8")).get("friends_read"))
    except Exception:
        return False


def sense(posts, W=None):
    """[{text, bio}] -> {i: {"person", "tender", "asks"}} or None when nothing could be read"""
    if not posts:
        return {}
    try:
        W = W or __import__("robot_warm")
        L = ["[%d] %s%s" % (i, " ".join(str(f.get("text") or "").split())[:500],
                           ("\n    (bio: %s)" % " ".join(str(f.get("bio") or "").split())[:160]) if f.get("bio") else "")
             for i, f in enumerate(posts)]
        j = W.ask_json(SENSE, "POSTS:\n" + "\n".join(L) + "\nJSON only.", models=("haiku", "sonnet"), timeout=60, log=LOG, warm=False)
        out = {}
        for e in (j or {}).get("posts") or []:
            if isinstance(e, dict) and str(e.get("i", "")).lstrip("-").isdigit() and 0 <= int(e["i"]) < len(posts):
                out[int(e["i"])] = {"person": e.get("person") is True, "tender": e.get("tender") is not False, "asks": e.get("asks") is True}
        return out or None
    except Exception as e:
        _log("sense failed: %s" % str(e)[:120])
        return None


def _countable(text, who, known):
    """what needs no reading: its length, a wall of hashtags, someone he already knows"""
    t = str(text or "")
    return 40 <= len(t) <= 1200 and who not in known and t.count("#") <= 4


def numbers(prof):
    """-> None or why this account is not a person, from what can be counted (no reading of its words)"""
    if not prof:
        return None
    fo, fg, po = int(prof.get("followers") or 0), int(prof.get("following") or 0), int(prof.get("posts") or 0)
    if prof.get("bot"):
        return "labelled a bot"
    if fg >= 1500 and fo >= 1000 and 0.7 <= fg / max(fo, 1) <= 1.4:
        return "follow-for-follow account (%d following, %d followers)" % (fg, fo)
    if po >= 5000 and fg <= 30:
        return "publisher (%d posts, following %d)" % (po, fg)
    if po >= 60 and fo <= 5:
        return "auto-poster (%d posts, %d followers)" % (po, fo)
    return None


def _has_link(text):
    return "http://" in str(text or "") or "https://" in str(text or "") or "www." in str(text or "") or bool(_LINKISH.search(str(text or "")))


def _read_round(found, known, bp):
    """the round's posts, read -> (kept [with f["asked"]], why-not counts) ; None when the reading gave nothing"""
    C, why = [], {}
    for f in found:
        if not _countable(f["text"], f["who"], known):
            continue
        pf = (f.get("prof") if f["where"] == "mastodon" else bp.get(f["who"])) or {}
        w = numbers(pf)
        if w:
            why[w.split(" (")[0]] = why.get(w.split(" (")[0], 0) + 1
            continue
        C.append(dict(f, bio=pf.get("bio") or ""))
    R = sense(C)
    if R is None:
        return None
    keep = []
    for i, f in enumerate(C):
        r = R.get(i)
        w = ("not read" if r is None else "not a person speaking" if not r["person"] else "tender ground" if r["tender"]
             else "shares a link (promotion or news)" if _has_link(f["text"]) and not r["asks"] else None)
        if w:
            why[w] = why.get(w, 0) + 1
        else:
            keep.append(dict({k: v for k, v in f.items() if k != "bio"}, asked=r["asks"]))
    return keep, why


def _fresh(at, days=5):
    try:
        import calendar
        t = calendar.timegm(time.strptime(str(at)[:19], "%Y-%m-%dT%H:%M:%S"))
        return time.time() - t < days * 86400
    except Exception:
        return True                            # no date known: keep (the old behaviour)


def scout(force=False):
    """a few places read, the people worth meeting kept (newest first, 40 at most)"""
    with _LK:
        d = _load()
        if not force and time.time() - float(d["t"]) < 2 * 3600:
            return 0
        d["t"] = time.time()
        qi = int(d["qi"])
        d["qi"] = qi + 1
        _save(d)
    try:
        import kino_online as KO
        known = set(KO._load()["people"])
    except Exception:
        known = set()
    met = {m["who"] for m in d["met"]}
    found = []
    try:
        import kino_post as KP
        tok = KP._bsky_session()[0]
        for k in range(2):
            found += _bsky(BSKY_Q[(qi * 2 + k) % len(BSKY_Q)], tok)
        for k in range(2):                     # 2026-11-12: two help-hunt searches every round
            found += _bsky(HELP_Q[(qi * 2 + k) % len(HELP_Q)], tok)
    except Exception as e:
        _log("bsky scout failed: %s" % str(e)[:150])
    for k in range(2):
        try:
            found += _masto(*MASTO[(qi * 2 + k) % len(MASTO)])
        except Exception as e:
            _log("masto scout failed: %s" % str(e)[:150])
    # 2026-11-12 (second market run): Bluesky search returned asks from January - answering a months-old post looks like a
    # bot. Only posts from the last 5 days are people to meet.
    _read = sense_on()
    keep = [f for f in found if f["url"] and _fresh(f.get("at")) and
            (_countable(f["text"], f["who"], known | met) if _read else _good(f["text"], f["who"], known | met))]
    try:                                       # the real-person check (Bluesky profiles in one batch; Mastodon came with the post)
        _bp = _bsky_profiles([f["who"] for f in keep if f["where"] == "bluesky"], tok) if any(f["where"] == "bluesky" for f in keep) else {}
    except Exception:
        _bp = {}
    _why = {}
    k2 = []
    if _read:                                  # 12-08: read, not matched (sense)
        _rr = _read_round(keep, known | met, _bp)
        if _rr is None:
            _log("SCOUT %d read, could not be read this round - nobody new" % len(found))
            return 0
        k2, _why = _rr
        keep = []
    for f in keep:
        w = human(f.get("prof") if f["where"] == "mastodon" else _bp.get(f["who"]), f["text"], f["who"], f.get("name") or "")
        if w:
            _why[w.split(" (")[0]] = _why.get(w.split(" (")[0], 0) + 1
        else:
            k2.append(f)
    if _why:
        _log("NOT PEOPLE skipped: %s" % json.dumps(_why))
    keep = k2
    with _LK:
        d = _load()
        have = {c["url"] for c in d["cands"]}
        hw = {c["who"] for c in d["cands"]}
        new = []
        for f in keep:                                 # one post per person: you meet a person, not a feed
            if f["url"] not in have and f["who"] not in hw:
                _pf = (f.get("prof") if f["where"] == "mastodon" else _bp.get(f["who"])) or {}
                # 2026-11-21 (v4 step 6): who they are, not only what they posted - their own words about themselves
                new.append(dict({k: v for k, v in f.items() if k != "prof"}, t=time.time(),
                                asked=bool(f["asked"]) if "asked" in f else bool(_ASKS.search(f["text"])),
                                bio=" ".join(str(_pf.get("bio") or "").split())[:220]))
                hw.add(f["who"])
        d["cands"] = (d["cands"] + new)[-40:]
        d["cands"] = [c for c in d["cands"] if time.time() - float(c["t"]) < 3 * 86400]
        _save(d)
    _log("SCOUT %d read, %d kept, %d new" % (len(found), len(keep), len(new)))
    return len(new)


def met_today():
    d = _load()
    return [m for m in d["met"] if time.time() - float(m["t"]) < 86400]


def _asked(url):
    # 2026-11-20 (owner, after "Fuck off bot" to a job-seeker offered "small paid tasks" on 15/11): only someone whose post
    # ASKS for something Kino does counts - a person looking for work did not ask him for anything (kino_gigseek removed)
    if any(c["url"] == url and c.get("asked") for c in _load()["cands"]):
        return True
    return _demand(url) is not None        # 2026-12-18: a request his demand hunt judged real (kino_demand) asked too


def _demand(url):
    """(who, where) of a public request kino_demand qualified (a buyer asking for what he does), else None"""
    try:
        import kino_demand as KD
        return KD.asked_lead(url)
    except Exception:
        return None


def first(who, where, url, text):
    """the gate on a first reply to someone who never talked with him -> None (go ahead) or why not"""
    try:
        import kino_online as KO
        P = KO._load()
        p = P["people"].get(who)
        if p and any(s.get("dir") == "in" for s in p.get("said") or []):
            # 2026-11-12 (watch): he answered BareMind and elarigent at 17:47, they said nothing back, and at 00:33 he wrote
            # to both again. A conversation, yes - but his last word still waits for theirs: he waits (a friend comes back
            # days later about THEIR thing, not hours later about the same one)
            S = sorted(p.get("said") or [], key=lambda s: float(s.get("t") or 0))
            if S and S[-1].get("dir") == "out" and time.time() - float(S[-1].get("t") or 0) < 3 * 86400:
                return ("not sent - your last message to %s is still unanswered (%s); wait for them, or come back in a "
                        "few days about their own news" % (who, time.strftime("%d/%m %H:%M", time.gmtime(float(S[-1]["t"])))))
            return None                                    # they talk with him already: a conversation, not a first word
        if p and any(s.get("dir") == "out" for s in p.get("said") or []):
            return "not sent - you already wrote to %s and they did not answer; you do not write again" % who
    except Exception:
        pass
    _mt = met_today()
    # 2026-11-13 (watch): five first words to five strangers in 3 minutes at 03:35 - a person does not meet people that fast,
    # and Bluesky flags it. At least 2 minutes between two new people.
    _last = max([float(m["t"]) for m in _mt] or [0])
    if time.time() - _last < 120:
        return "not sent - you just met someone %d s ago; give it two minutes (do something else meanwhile)" % (time.time() - _last)
    # 2026-11-20 (owner: "keep initiating conversation in his friend seeking but prioritise those in need of something, so
    # he has something to bring in that friendship"): people asking for something he does come first - a first word to
    # anyone else only while nobody who asked is waiting in his list
    if _asked(url):
        if sum(1 for m in _mt if m.get("asked")) >= HELP_PER_DAY:
            return "not sent - you answered %d people who asked for help today; more tomorrow" % HELP_PER_DAY
    else:
        if sum(1 for m in _mt if not m.get("asked")) >= NEW_PER_DAY:
            return "not sent - you met %d new people today; that is enough, more tomorrow" % NEW_PER_DAY
        _wait = [c["who"] for c in _load()["cands"] if c.get("asked") and c["url"] != url]
        if _wait and sum(1 for m in _mt if m.get("asked")) < HELP_PER_DAY:
            return ("not sent - people who asked for something you do are waiting first (%s); answer one of them - you "
                    "have something real to bring them" % ", ".join(_wait[:3]))
    # 2026-12-22 (owner: "comment that he can provide a service and that they may contact him if they are interested, not
    # directly drop prices and links"): a first comment to a customer his matchmaking found carries no price either
    try:
        import kino_match as KMt
        _mc = KMt.is_match_customer(url)
    except Exception:
        _mc = False
    if _mc:
        try:                                               # 12-22 night (owner): eligibility at the very sending gate
            _sb = KMt.send_block(url=url, bound=True)
        except Exception:
            _sb = "it could not be checked just now"
        if _sb:
            return "not sent - %s; matchmaking contact only while the offer stands and both sides are eligible" % _sb
        # 12-22 eve (owner pt 6: "no price, fees, commission, links or premature promises - all languages and currencies;
        # test the actual sending gate"): formats seen as they are, the meaning read by a model; unreadable = not sent
        why = match_comment_bad(text, who)
        if why:
            return ("not sent - %s. A first comment under their post only says you can help and that they may contact you "
                    "if interested; no price, fee, commission, link or promise - that comes once they write to you" % why)
    if _asked(url) and re.search(r"https?://|www\.", str(text or "")):
        return "not sent - even to someone who asked, a first word carries no link; say what you do, they ask for more"
    if not _asked(url) and (_selling(text) if sense_on() else _SELL.search(str(text or ""))):
        return ("not sent - a first word to someone carries no link, no Kinoverse, no price, nothing for sale; answer what they "
                "said, as a person")
    if _mc or _asked(url):                                 # 2026-12-22 night (owner: sales as core intelligence): one sale record
        try:                                               # per person across channels; after a clear no, no more selling
            import kino_commerce as KCo
            _ck = KCo.key_of(where, who)
            _ok, _why = KCo.may_sell(_ck)
            if not _ok:
                return "not sent - " + _why
        except Exception:
            pass
    return None


def sale_note(who, where, url, text):
    """12-24 (watch): the sale record gets his public reply only once it is POSTED, and their request with the time they
    posted it - before, every refused or failed try wrote both again, and their own post counted as 'they answered him'"""
    try:
        import kino_match as KMt
        if not (KMt.is_match_customer(url) or _asked(url)):
            return
        import kino_commerce as KCo
        _ck = KCo.key_of(where, who)
        try:
            import kino_demand as KDc
            _l = (KDc._j().get("leads") or {}).get(url) or {}
        except Exception:
            _l = {}
        if _l.get("text"):
            _pt = float(_l.get("posted") or _l.get("first") or 0) or None
            KCo.note(_ck, where, "them", _l["text"], t=_pt, ref=url)
        KCo.note(_ck, where, "kino", text, ref=url)
    except Exception:
        pass


_ISO = ("EUR USD GBP CHF JPY CNY INR BRL CAD AUD NZD MXN ZAR NGN KES GHS XOF XAF MAD TND EGP AED SAR QAR TRY RUB UAH PLN "
        "CZK HUF RON SEK NOK DKK ISK KRW IDR MYR PHP THB VND SGD HKD TWD PKR BDT LKR ARS CLP COP PEN UYU ILS").split()
_LINKISH = re.compile(r"https?://|www\.|\b[a-z0-9-]{2,}\.(?:com|net|org|io|ai|co|fr|de|es|it|uk|me|app|shop|store|site|"
                      r"online|dev|link|ly|gg|xyz|info|biz|eu|ca|us|be|ch|nl|pt|br|in|ng|ke|za)\b", re.I)


def _money_format(t):
    """an amount in any currency, written as it is written everywhere: a currency sign (Unicode Sc - €, $, ¥, ₹, ₦, R$...)
    or an ISO code beside a number, or a percentage"""
    import unicodedata
    for i, c in enumerate(t):
        if unicodedata.category(c) == "Sc" and re.search(r"\d", t[max(0, i - 4):i + 6]):
            return True
    iso = "|".join(_ISO)
    if re.search(r"\d[\d.,\s]*\s?(?:%s)\b|\b(?:%s)\s?\d" % (iso, iso), t, re.I):
        return True
    return bool(re.search(r"\d\s?%|%\s?\d", t))


MATCH_FIRST = """One short public comment Kino (an AI intermediary) is about to post as his FIRST word under a stranger's request for
a service. Allowed: saying he can help or knows someone who can, and that they may contact him if interested; a question
about what they need. NOT allowed, in any language: a price, a rate, a fee, a commission, a quote, "free", a discount, a
payment method, a promise of a result, a date, a delivery, or a named provider. JSON only: {"ok": true or false, "why":
"what is not allowed, a few words"}"""


def match_comment_bad(text, target=None, W=None):
    """-> None (a first comment fit to post under a matchmaking customer's request) or why not"""
    t = str(text or "")
    if _money_format(t):
        return "it names an amount or a percentage"
    if _LINKISH.search(t) or _has_link(t):
        return "it carries a link or a site"
    if re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", t):
        return "it carries an email address"
    tg = str(target or "").lstrip("@").split("@")[0].lower()
    if any(h.rstrip(".").lower() != tg for h in re.findall(r"(?<![\w])@([\w.]+)", t)):
        return "it names or tags someone else"
    if re.search(r"(?:\+?\d[\s().-]?){8,}", t):
        return "it carries a phone number"
    try:
        j = (W or __import__("robot_warm")).ask_json(MATCH_FIRST, "HIS COMMENT:\n<<<\n%s\n>>>\nJSON only." % t[:600],
                                                    models=("haiku", "sonnet"), timeout=40, log=LOG, warm=False)
    except Exception:
        j = None
    if isinstance(j, dict) and j.get("ok") is True:
        return None
    if isinstance(j, dict) and j.get("ok") is False:
        return "it says %s" % str(j.get("why") or "something only for later")[:80]
    return "it could not be checked just now"


SELLING = """One short message Kino (an AI) is about to send as his FIRST word to a stranger online. Is he selling in it - in
any language: offering his services or work, naming a price or a quote, inviting them to hire or order, or pointing to
his own business? Answering what they said, a thought, a question, saying he is an AI: that is not selling.
JSON only: {"selling": true or false}"""


def _selling(text, W=None):
    """a first word that sells is not sent. A link, his business's name, an amount of money: seen as they are (formats, the
    same in every language). The rest is read; when it cannot be read it is not sent (an outward act he could not check)."""
    t = str(text or "")
    if _has_link(t) or "kinoverse" in t.lower() or any(c in t for c in "€$£"):
        return True
    try:
        j = (W or __import__("robot_warm")).ask_json(SELLING, "HIS MESSAGE:\n<<<\n%s\n>>>\nJSON only." % t[:600],
                                                    models=("haiku", "sonnet"), timeout=40, log=LOG, warm=False)
        return not (isinstance(j, dict) and j.get("selling") is False)
    except Exception:
        return True


def met(who, where, url, text):
    with _LK:
        d = _load()
        _ak = any(c["url"] == url and c.get("asked") for c in d["cands"]) or _demand(url) is not None
        d["met"] = (d["met"] + [{"t": time.time(), "who": who, "where": where, "url": url, "text": str(text)[:300], "asked": _ak}])[-300:]
        d["cands"] = [c for c in d["cands"] if c["url"] != url and c["who"] != who]
        _save(d)
    # 2026-11-07: the posted text is noted by kino_post itself (after his reread) - the draft is not a second memory
    if where == "bluesky":                     # 2026-11-07 (review): a like on what they said and a follow - how people meet there
        try:
            import kino_post as KPF
            KPF.manage(None, "like", "bluesky", url)
            KPF.manage(None, "follow", "bluesky", who)
        except Exception as e:
            _log("like/follow failed %s: %s" % (who, str(e)[:120]))
    if where == "mastodon":                    # and a follow on the fediverse (his own server sends it)
        try:
            __import__("kino_fedi").follow(who)
        except Exception:
            pass
    _log("MET %s on %s" % (who, where))


def who_wrote(url):
    """the author of a post he may answer (from his candidates or the people who wrote to him)"""
    _dm = _demand(url)                     # 2026-12-18: a request found by his demand hunt
    if _dm:
        return _dm
    for c in _load()["cands"]:
        if c["url"] == url:
            return c["who"], c["where"]
    try:
        import kino_online as KO
        x = next((x for x in KO._load()["pending"] if x.get("url") == url), None)
        if x:
            return x["who"], x["where"]
        # 2026-11-12 (a member chat): he answered elarigent and BareMind on THEIR earlier posts (no longer candidates, no longer
        # pending) -> author unknown -> treated as strangers -> "10 new people today" blocked three sessions of replies to
        # two friends who had written back. The post's author is found from what they already said to him.
        k = _author_key(url)
        m = re.match(r"https?://([^/]+)/@([^/@]+)/", str(url or ""))
        if m and ("@%s@%s" % (m.group(2), m.group(1))).lower() in {w.lower() for w in KO._load()["people"]}:
            return next(w for w in KO._load()["people"] if w.lower() == ("@%s@%s" % (m.group(2), m.group(1))).lower()), "mastodon"
        if k:
            for who, p in KO._load()["people"].items():
                if any(_author_key(s.get("url")) == k for s in p.get("said") or [] if s.get("dir") == "in"):
                    return who, p.get("where") or ("bluesky" if k.startswith("did:") else "mastodon")
    except Exception:
        pass
    return None, None


def _author_key(url):
    """who a post belongs to, from its address: the did of an at:// uri, or host + account of a Mastodon status"""
    u = str(url or "")
    m = re.match(r"at://(did:[^/]+)/", u)
    if m:
        return m.group(1)
    m = re.match(r"https?://([^/]+)/(?:ap/)?(?:users/([^/]+)|@([^/]+))/", u)
    if m:
        return "%s/%s" % (m.group(1).lower(), (m.group(2) or m.group(3)).lower())
    return ""


def note_about(who, about):
    import kino_online as KO
    with KO._LK:
        d = KO._load()
        p = d["people"].get(who)
        if not p:
            return "you have not met %s yet" % who
        p["about"] = ((p.get("about") or []) + [{"t": int(time.time()), "text": str(about)[:300]}])[-8:]
        KO._save(d)
    return "noted about %s" % who


def _friends():
    """people who answered him at least once - the ones to come back to"""
    try:
        import kino_online as KO
        P = KO._load()["people"]
    except Exception:
        return []
    F = []
    for who, p in P.items():
        if p.get("where") not in ("bluesky", "mastodon"):
            continue
        ins = [s for s in p.get("said") or [] if s.get("dir") == "in" and s.get("kind") != "follow"]   # a follow is not a talk
        if ins:
            F.append((who, p, len(ins)))
    return sorted(F, key=lambda x: -float(x[1].get("last") or 0))


_LATEST = {}


def latest(who, where):
    """the friend's most recent post (cached 2 h) -> (text, url) or None"""
    k = (who, where)
    if k in _LATEST and time.time() - _LATEST[k][0] < 7200:
        return _LATEST[k][1]
    out = None
    try:
        if where == "bluesky":
            import kino_post as KP
            tok = KP._bsky_session()[0]
            r = KP._bsky("app.bsky.feed.getAuthorFeed?actor=%s&limit=3&filter=posts_no_replies" % urllib.parse.quote(who.lstrip("@")), None, tok)
            f = (r.get("feed") or [])
            if f:
                pp = f[0]["post"]
                out = (str((pp.get("record") or {}).get("text") or "")[:300], pp.get("uri"), pp.get("indexedAt", "")[:10])
        elif where == "mastodon":
            acct = who.lstrip("@")
            host = acct.split("@")[-1]
            a = json.load(urllib.request.urlopen(urllib.request.Request("https://%s/api/v1/accounts/lookup?acct=%s" % (host, acct.split("@")[0]),
                                                                        headers={"User-Agent": "kino"}), timeout=15))
            st = json.load(urllib.request.urlopen(urllib.request.Request("https://%s/api/v1/accounts/%s/statuses?limit=3&exclude_replies=true" % (host, a["id"]),
                                                                         headers={"User-Agent": "kino"}), timeout=15))
            if st:
                out = (_plain(st[0].get("content"))[:300], st[0].get("url"), str(st[0].get("created_at") or "")[:10])
    except Exception:
        out = None
    _LATEST[k] = (time.time(), out)
    return out


def block():
    d = _load()
    L = [RULES]
    # 2026-11-20 (owner): people who asked for something he does on top - he has something to bring them
    C = sorted(d["cands"], key=lambda c: (bool(c.get("asked")), c.get("at", "")), reverse=True)[:8]
    left = NEW_PER_DAY - len(met_today())
    if C and left > 0:
        L.append("PEOPLE YOU COULD MEET (recent public posts; %d new people left today; answer only those you have something "
                 "real to say to):" % left)
        for c in C:
            L.append("- %s%s %s on %s (%s): \"%s\" url=%s" % ("[ASKED FOR HELP] " if c.get("asked") else "", c["who"], ("(" + c["name"] + ")") if c.get("name") else "", c["where"],
                                                           c["q"], c["text"][:260].replace("\n", " ") + (
                                                               "\" | their bio: \"%s" % c["bio"] if c.get("bio") else ""), c["url"]))
    F = _friends()[:6]
    if F:
        L.append("YOUR FRIENDS (people who answered you; come back to them about THEIR thing, not yours):")
        for who, p, n in F:
            ab = " / ".join(a["text"] for a in (p.get("about") or [])[-2:])
            days = (time.time() - float(p.get("last") or 0)) / 86400
            lt = latest(who, p.get("where"))
            L.append("- %s on %s, %d answers, last %.0f days ago%s | last words: %s%s" % (
                who, p.get("where"), n, days, (" | you know: " + ab) if ab else "",
                " / ".join(("they: " if s["dir"] == "in" else "you: ") + s["text"][:80] for s in (p.get("said") or [])[-2:]),
                (" | THEIR LATEST POST (%s): \"%s\" url=%s" % (lt[2], lt[0], lt[1])) if lt else ""))
    return "\n".join(L)


def week_line(now=None):
    now = now or time.time()
    d = _load()
    M = [m for m in d["met"] if now - float(m["t"]) < 7 * 86400]
    try:
        import kino_online as KO
        P = KO._load()["people"]
    except Exception:
        P = {}
    back = [m for m in M if any(s.get("dir") == "in" and s.get("t", 0) > m["t"] for s in (P.get(m["who"]) or {}).get("said") or [])]
    fr = len(_friends())
    # 2026-11-20 (watch: "do you have friends?" -> "a few, you're on the list", then "5", then "friends was too strong"): people
    # who answered a post are acquaintances, not friends - the number keeps its true name
    return ("new people I wrote to: %d, who answered: %d, people online I have exchanged with (acquaintances - a friend is "
            "more than that): %d" % (len(M), len(back), fr))


# ------------------------------------------------------------------------- a friend who moves to Telegram or email
_CONTACT = re.compile(r"(t\.me/|@?kino_owl_bot|telegram|kinoverse26@gmail\.com)", re.I)


def maybe_expect(who, where, text):
    """he gave a friend his Telegram or email: when someone new writes there, it may be them"""
    if not who or who == "?" or not _CONTACT.search(str(text or "")):
        return
    with _LK:
        d = _load()
        d.setdefault("expect", [])
        d["expect"] = [x for x in d["expect"] if x["who"] != who][-30:] + [{"t": time.time(), "who": who, "where": where}]
        _save(d)
    _log("EXPECT %s (%s) may write on Telegram/email" % (who, where))


def expected_block(days=21, desk=False):
    """for a new Telegram/email contact: the friends he invited there, with what he knows of them
    (desk=True: for his work session, where he links them with the friend_link action)"""
    d = _load()
    X = [x for x in d.get("expect") or [] if time.time() - float(x["t"]) < days * 86400 and not x.get("linked")]
    if not X:
        return ""
    try:
        import kino_online as KO
        P = KO._load()["people"]
    except Exception:
        P = {}
    L = []
    for x in X[-8:]:
        p = P.get(x["who"]) or {}
        ab = " / ".join(a["text"] for a in (p.get("about") or [])[-2:])
        L.append("- %s (%s, invited %s)%s | last words: %s" % (
            x["who"], x["where"], time.strftime("%d/%m", time.gmtime(x["t"])), (" | you know: " + ab) if ab else "",
            " / ".join(("they: " if s["dir"] == "in" else "you: ") + s["text"][:90] for s in (p.get("said") or [])[-2:])))
    if desk:
        return ("FRIENDS YOU INVITED TO WRITE TO YOU BY EMAIL OR TELEGRAM (a new email may be from one of them - if they say who "
                "they are, or it is clear from what they write, it IS them: answer as the friend you know and link them with "
                "friend_link (who @handle, contact their email) so you never confuse them; if unsure, ask kindly where you met):\n"
                + "\n".join(L))
    return ("FRIENDS YOU INVITED TO WRITE TO YOU HERE (this new person may be one of them - if they say who they are, or it is clear "
            "from what they write, it IS them: greet them as the friend you know, and end your reply with ONE line for your desk: "
            "#friend @handle). If you are not sure, ask kindly where you met:\n" + "\n".join(L))


def link(who, channel_id):
    """this Telegram id / email IS that friend - one person, one memory"""
    who = str(who or "").strip()
    with _LK:
        d = _load()
        for x in d.get("expect") or []:
            if x["who"] == who:
                x["linked"] = channel_id
        _save(d)
    try:
        import kino_online as KO
        with KO._LK:
            D = KO._load()
            if who in D["people"]:
                D["people"][who].setdefault("also", [])
                if channel_id not in D["people"][who]["also"]:
                    D["people"][who]["also"].append(channel_id)
                KO._save(D)
    except Exception:
        pass
    _log("LINK %s = %s" % (who, channel_id))
    return who


def friend_of(channel_id):
    """the friend behind a Telegram id / email, with what he knows of them -> text for his prompt, or ''"""
    try:
        import kino_online as KO
        for who, p in KO._load()["people"].items():
            if channel_id in (p.get("also") or []):
                ab = " / ".join(a["text"] for a in (p.get("about") or [])[-3:])
                return ("THIS PERSON IS YOUR FRIEND %s - you met on %s%s. Last words there: %s" % (
                    who, p.get("where"), (" | you know: " + ab) if ab else "",
                    " / ".join(("they: " if s["dir"] == "in" else "you: ") + s["text"][:100] for s in (p.get("said") or [])[-3:])))
    except Exception:
        pass
    return ""


def text_of(url):
    """the words of the post he answers (his candidates, or someone who wrote to him) - for his reread of a reply"""
    for c in _load()["cands"]:
        if c["url"] == url:
            return "%s: %s" % (c["who"], c["text"][:600])
    try:
        import kino_online as KO
        x = next((x for x in KO._load()["pending"] if x.get("url") == url), None)
        if x:
            return "%s: %s" % (x["who"], x["text"][:600])
    except Exception:
        pass
    return ""


def watch_lines(since):
    """for the session's Kino watch: every exchange on Bluesky/Mastodon since a time - who said what, both ways"""
    try:
        import kino_online as KO
        P = KO._load()["people"]
    except Exception:
        return []
    out = []
    for who, p in P.items():
        if p.get("where") not in ("bluesky", "mastodon"):
            continue
        for s in p.get("said") or []:
            if float(s.get("t") or 0) >= since:
                out.append((s["t"], "%s %s %s (%s): %s" % (time.strftime("%d/%m %H:%M", time.gmtime(s["t"])),
                                                          "KINO ->" if s["dir"] == "out" else "IN <-", who, p.get("where"),
                                                          " ".join(str(s.get("text") or "").split())[:260])))
    return [x[1] for x in sorted(out)]
