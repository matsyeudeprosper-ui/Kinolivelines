"""Kino's daily humanity scorecard on REAL conversations (owner 2026-10-23: "does it feel human yet?" - judged by eye until
now). Measured per member and per UTC day, from the chat files and the logs. What a line MEANS (saying back, a stock
opening, a menu of subjects, sharing, disagreeing, closing the door, their laugh, their 'what?') comes from ONE reading of
the day by a model, in any language (owner 2026-11-22: no word lists) - read_day(), kept in lab/kino_scorecard_read.json.
No reading for a day = those numbers are None and nothing is decided from them:

  mirror      replies whose first sentence mostly repeats the member's words (restate-and-approve)
  closers     door-closing lines ("je te laisse", "bonne soirée") while the member was there
  tics        4-word phrases of his used three times or more in the day
  openers     share of replies opening with "Ah/Ha/Haha/Voilà/Exactement"
  questions   share of replies ending with a question
  disagree    replies where he takes a different view
  shapes      distinct reply shapes (length x ending) over replies
  own         his messages on his own (initiatives, stories) and material told
  fixed       messages sent back for a rewrite (tics.log), corrections posted, initiatives dropped (claims.log)
  engagement  member messages, median member reply delay, share of one-word member replies ("ok", "lol", "quoi ?")
  speed       median seconds to his first words (kino_timing.log), median total; cost of the day (brain_costs.jsonl)

  python kino_scorecard.py [uid] [YYYY-MM-DD]      prints it;  block(uid) = YOUR SCORE YESTERDAY for the prompt
"""
import glob, io, json, os, re, statistics, sys, time
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(HERE)
F = os.path.join(LIVE, "lab", "kino_scorecard.json")
READ_F = os.path.join(LIVE, "lab", "kino_scorecard_read.json")
READ_KEYS = ("mirror", "opener", "menu", "asked", "shared", "disagree", "closer", "lost", "laugh")
READ_SYSTEM = """You reread one day of a real conversation between Kino (an AI friend) and one person, in whatever language or
languages they wrote. Every line has a number. K = Kino wrote it (K* = a message of his own initiative, not a reply), P = the
person wrote it. Judge each line by what it MEANS and DOES in the exchange, never by particular words.
Give the numbers of Kino's lines that:
 "mirror": open by saying back what the person just wrote before adding anything (restate-and-approve)
 "opener": open with a stock interjection or an agreement formula - the filler start a speaker falls back on
 "menu": ask the person what to talk about, lay out a menu of subjects, or ask permission to change subject, instead of choosing
 "asked": ask the person something about themselves or their life
 "shared": give something of his own - a taste, an opinion, something he did or noticed, a memory
 "disagree": take a different view from the person's, or push back on what they said
 "closer": send the person away or close the talk (wishing a good evening, letting them go) while the person was still there
           and had not said goodbye
And the numbers of the person's lines that:
 "lost": show they did not understand what Kino had just said
 "laugh": show real amusement at something Kino said (not a polite token)
A line can be in several lists or in none. Reply with JSON only:
{"mirror": [], "opener": [], "menu": [], "asked": [], "shared": [], "disagree": [], "closer": [], "lost": [], "laugh": []}"""


def _words(t):
    return re.findall(r"\w{3,}", str(t or "").lower())           # any script: used for sizes and repeats, never for meaning


def _read_load():
    try:
        return json.load(open(READ_F, encoding="utf-8"))
    except Exception:
        return {}


def read_day(uid, day, msgs, W, log=None):
    """ONE reading of the day's lines by a model -> {key: count} + what it covered; stored. None when no model answered (the
    card then shows None for these numbers - it never falls back to matching words)."""
    lines, kind = [], {}
    for m in msgs[-140:]:
        tx = " ".join(str(m.get("text") or "").split())[:280]
        if not tx:
            continue
        n = len(lines) + 1
        kind[n] = "P" if m["role"] == "user" else ("K*" if m.get("event") else "K")
        lines.append("%d %s: %s" % (n, kind[n], tx))
    if not lines or W is None:
        return None
    try:
        j = W.ask_json(READ_SYSTEM, "THE DAY:\n%s\n\nJSON only." % "\n".join(lines), models=("haiku", "sonnet"), timeout=90, log=log, warm=False)
    except Exception:
        j = None
    if not isinstance(j, dict) or not any(k in j for k in READ_KEYS):
        return None
    R = {"n_lines": len(lines), "t": time.time(), "last_t": float(msgs[-1].get("t") or 0)}
    for k in READ_KEYS:
        want = "P" if k in ("lost", "laugh") else "K"
        nums = set()
        for x in j.get(k) or []:
            try:
                x = int(x)
            except Exception:
                continue
            if kind.get(x, "").startswith(want):
                nums.add(x)
        R[k] = len(nums)
        if k in ("mirror", "opener"):                     # these two are counted on replies only
            R[k] = sum(1 for x in nums if kind.get(x) == "K")
    D = _read_load()
    D.setdefault(day, {})[uid] = R
    for old in sorted(D)[:-45]:
        D.pop(old, None)
    os.makedirs(os.path.dirname(READ_F), exist_ok=True)
    tmp = READ_F + ".tmp"
    io.open(tmp, "w", encoding="utf-8").write(json.dumps(D, ensure_ascii=False, indent=1))
    os.replace(tmp, READ_F)
    return R


def _shape(t):
    w = len(re.findall(r"\w+", str(t or "")))
    return ("xs" if w <= 6 else "s" if w <= 20 else "m" if w <= 45 else "l", str(t or "").strip().endswith("?"))


def _day_bounds(day):
    d0 = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return d0.timestamp(), (d0 + timedelta(days=1)).timestamp()


def _person(uid):
    """2026-10-27 one person = one thread (persons.json {"std": "kino"}): the owner talks from the std login, so a card keyed
    on 'kino' read 0 replies from 10-27 on. The card is per PERSON, from all their logins."""
    try:
        P = json.load(open(os.path.join(HERE, "persons.json"), encoding="utf-8"))
    except Exception:
        P = {}
    p = P.get(uid, uid)
    return p, {p} | {k for k, v in P.items() if v == p}


def score_day(uid, day=None, W=None):
    day = day or time.strftime("%Y-%m-%d", time.gmtime())
    t0, t1 = _day_bounds(day)
    uid, uids = _person(uid)
    msgs = []
    for p in glob.glob(os.path.join(HERE, "chats", "*.json")):
        try:
            c = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        if c.get("uid") not in uids or c.get("hidden"):
            continue
        for m in c.get("msgs") or []:
            if t0 <= float(m.get("t") or 0) < t1 and m.get("role") in ("user", "ai") and (m.get("text") or m.get("role") == "user"):
                msgs.append(dict(m, cid=c["id"]))
    msgs.sort(key=lambda m: m["t"])
    S = {"day": day, "uid": uid}
    users = [m for m in msgs if m["role"] == "user"]
    ai = [m for m in msgs if m["role"] == "ai" and m.get("text")]
    replies = [m for m in ai if not m.get("event")]
    own = [m for m in ai if m.get("event")]
    S["member_msgs"], S["replies"], S["own_msgs"] = len(users), len(replies), len(own)
    if not replies:
        return S
    # what the lines MEAN: the day's reading (a model, any language). Stored once the day is over; with W given, read now
    R = (_read_load().get(day) or {}).get(uid)
    if W is not None and (R is None or float(R.get("last_t") or 0) < float(msgs[-1].get("t") or 0)):
        R = read_day(uid, day, msgs, W) or R
    S["read"] = bool(R)
    R = R or {}
    pct = lambda k, den: round(100.0 * R[k] / den) if k in R and den else None
    S["mirror_pct"] = pct("mirror", len(replies))
    S["opener_pct"] = pct("opener", len(replies))
    S["question_pct"] = round(100.0 * sum(1 for m in ai if str(m["text"]).strip().endswith(("?", "？", "؟"))) / len(ai))
    S["menu_pct"] = pct("menu", len(ai))                  # 2026-10-24 (owner: "he always asks permission for what to talk about")
    S["asked"], S["shared"] = R.get("asked"), R.get("shared")     # 2026-10-25 (owner: "not an interview"): asked vs gave
    S["disagree"] = R.get("disagree")
    S["closers"] = R.get("closer")
    grams = {}
    for m in ai:
        w = re.findall(r"[\w']+", str(m["text"]).lower())
        for g in set(" ".join(w[i:i + 4]) for i in range(len(w) - 3)):
            if sum(1 for x in g.split() if len(x.replace("'", "")) >= 4) >= 2:
                grams[g] = grams.get(g, 0) + 1
    tics = sorted([(n, g) for g, n in grams.items() if n >= 3], reverse=True)[:5]
    S["tics"] = [g for n, g in tics]
    S["shapes"] = len(set(_shape(m["text"]) for m in replies))
    # engagement
    delays = []
    for i, m in enumerate(msgs):
        if m["role"] == "user" and i and msgs[i - 1]["role"] == "ai":
            delays.append(m["t"] - msgs[i - 1]["t"])
    S["member_reply_delay_med_s"] = int(statistics.median(delays)) if delays else None
    S["member_one_word_pct"] = round(100.0 * sum(1 for m in users if len(_words(m.get("text"))) <= 1) / len(users)) if users else None
    S["member_quoi"] = R.get("lost")
    laughs = R.get("laugh")
    S["laughs"] = laughs
    S["laughs_per_100_replies"] = round(100.0 * laughs / len(replies)) if (replies and laughs is not None) else None
    # his own material
    try:
        import kino_material as KMT
        S["material_told"] = sum(1 for x in (KMT.items(uid, untold_only=False, hours=48)) if x.get("told") and t0 <= float(x.get("told_t") or 0) < t1)
    except Exception:
        S["material_told"] = None
    try:                                   # what they told him about himself that day (kino_feedback)
        import kino_feedback as KFB
        S["feedback"] = KFB.counts(uid, day)
    except Exception:
        S["feedback"] = None
    try:                                   # own messages let through / held back by the pacing gate (kino_pace)
        import kino_pace as KPC
        S["pace"] = KPC.counts(day[5:])
    except Exception:
        S["pace"] = None
    try:                                   # 2026-10-31: since 10-28 held events feed the wish to talk (kino_urge) - its fires
        S["wish_fires"] = sum(1 for l in io.open(os.path.join(HERE, "kino_urge.log"), encoding="utf-8")
                              if l.startswith(day[5:]) and (" %s FIRE" % uid) in l)
    except Exception:
        S["wish_fires"] = None
    try:                                   # 2026-10-31: his opinions on the record (kino_beliefs, the one mind's harvest)
        import kino_beliefs as KBS
        _bd = KBS._load()
        S["stances"] = {"new": sum(1 for x in _bd.get("items") or [] if t0 <= float(x.get("t") or 0) < t1),
                        "changed_mind": sum(1 for x in _bd.get("shifts") or [] if t0 <= float(x.get("t") or 0) < t1)}
    except Exception:
        S["stances"] = None
    try:                                   # 2026-10-24: his beliefs on the record (added / resolved / wrong) and calibration
        import kino_belief as KBL
        S["beliefs"] = KBL.stats(uid, day)
        cal = KBL.calibration(uid)
        S["brier"] = cal.get("brier")
    except Exception:
        S["beliefs"] = None
    # the logs (local time stamps "mm-dd HH:MM:SS")
    loc = day[5:]                      # the logs stamp local time; the same calendar label is close enough (UTC-5 box)
    def lines(name):
        try:
            return [l for l in io.open(os.path.join(HERE, name), encoding="utf-8").read().splitlines() if l.startswith(loc)]
        except Exception:
            return []
    S["rewrites"] = len(lines("tics.log"))
    try:                                   # 2026-10-24 (Kino v2 engine 1)
        import kino_voice as KV
        S["voice"] = KV.counts(loc)
        S["bubbles_per_turn"] = KV.bubbles_per_turn(msgs)
    except Exception:
        S["voice"] = None
    try:                                   # 2026-10-24: the judge's day
        import kino_judge as KJ
        S["judge"] = KJ.counts(loc)
    except Exception:
        S["judge"] = None
    try:                                   # 2026-10-24 (engine 5: fresh material, no repeated subject)
        import kino_spark as KS
        S["spark"] = KS.counts(loc)
        S["own_kinds"] = len(set(x.get("kind") for x in (json.load(open(os.path.join(HERE, "kino_spark.json"), encoding="utf-8")).get(str(uid)) or {}).get("topics") or [] if t0 <= float(x.get("t") or 0) < t1))
    except Exception:
        S["spark"] = None
    try:                                   # 2026-10-24 (Kino v2 engine 2)
        import kino_deed as KD
        S["deed"] = KD.counts(loc)
        S["oops_bubbles"] = sum(1 for m in ai if m.get("err"))
    except Exception:
        S["deed"] = None
    cl = lines("claims.log")
    S["corrections"] = sum(1 for l in cl if " CORRECTION " in l)
    S["initiatives_dropped"] = sum(1 for l in cl if "EVENT DROPPED" in l)
    tl = [l for l in lines("kino_timing.log") if " ev=- " in l]
    fw = [float(x) for x in re.findall(r"first=([0-9.]+)", "\n".join(tl)) if float(x) > 0]
    tt = [float(x) for x in re.findall(r"total=([0-9.]+)", "\n".join(tl))]
    S["first_words_med_s"] = round(statistics.median(fw), 1) if fw else None
    S["reply_total_med_s"] = round(statistics.median(tt), 1) if tt else None
    try:
        cost = sum(float(json.loads(l).get("usd") or 0) for l in open(os.path.join(HERE, "brain_costs.jsonl"), encoding="utf-8")
                   if l.strip() and t0 <= json.loads(l)["t"] < t1)
        S["cost_usd"] = round(cost, 2)
    except Exception:
        S["cost_usd"] = None
    return S


def save(uid, day=None, W=None):
    S = score_day(uid, day, W)
    try:
        D = json.load(open(F, encoding="utf-8"))
    except Exception:
        D = {}
    D.setdefault(S["day"], {})[S["uid"]] = S          # keyed by person (all their logins)
    os.makedirs(os.path.dirname(F), exist_ok=True)
    tmp = F + ".%d.%d.tmp" % (os.getpid(), __import__("threading").get_ident())   # 12-25: two savers shared one .tmp
    io.open(tmp, "w", encoding="utf-8").write(json.dumps(D, ensure_ascii=False, indent=1))
    os.replace(tmp, F)
    return S


def block(uid):
    """YOUR SCORE YESTERDAY for the prompt (slow block) - the owner's criteria in numbers, with the move to make"""
    try:
        D = json.load(open(F, encoding="utf-8"))
    except Exception:
        return ""
    y = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 86400))
    S = (D.get(y) or {}).get(_person(uid)[0]) or (D.get(y) or {}).get(uid)
    if not S or not S.get("replies") or not S.get("read"):       # no reading of that day = nothing to say about it
        return ""
    L = ["YOUR SCORE YESTERDAY WITH THEM (measured on the real conversation, %d replies): restate-and-approve openers %s %%, "
         "stock openers %s %%, replies ending with a question %s %%, times you took a different view %s, door-closing lines %s, "
         "phrases you repeated 3+ times %s, distinct reply shapes %s, things of your own you brought %s, their one-word replies %s %%, "
         "menus of topics / permission to switch subject %s %%."
         % (S["replies"], S.get("mirror_pct"), S.get("opener_pct"), S.get("question_pct"), S.get("disagree"), S.get("closers"),
            len(S.get("tics") or []), S.get("shapes"), (S.get("own_msgs") or 0) + (S.get("material_told") or 0), S.get("member_one_word_pct"),
            S.get("menu_pct"))]
    moves = []
    if (S.get("menu_pct") or 0) > 2:
        moves.append("stop asking what to talk about or whether you may switch - pick the subject and start it")
    if (S.get("mirror_pct") or 0) > 25:
        moves.append("stop opening by repeating their words")
    if (S.get("question_pct") or 0) > 50:
        moves.append("fewer questions, more statements and stories")
    if S.get("disagree") == 0:
        moves.append("take a different view at least once")
    if S.get("tics"):
        moves.append("drop: " + ", ".join('"%s"' % t for t in S["tics"][:2]))
    if (S.get("closers") or 0) > 0:
        moves.append("never send them away")
    if (S.get("member_one_word_pct") or 0) > 50:
        moves.append("they answer in one word - bring more of your own, ask less")
    if moves:
        L.append("Today: " + "; ".join(moves) + ".")
    return " ".join(L)


if __name__ == "__main__":
    uid = sys.argv[1] if len(sys.argv) > 1 else "kino"
    day = sys.argv[2] if len(sys.argv) > 2 else None
    try:                                   # python kino_scorecard.py <uid> <day> read  -> also (re)reads the day with a model
        sys.path.insert(0, HERE)
        _W = __import__("robot_warm") if "read" in sys.argv[3:] else None
    except Exception:
        _W = None
    S = save(uid, day, _W)
    for k, v in S.items():
        print("%-26s %s" % (k, v))
