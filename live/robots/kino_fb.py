"""kino_fb.py (2026-12-20, owner: "build and organise with Muse to be contacting prospects in Facebook - Kino decides, replies,
follows up and provides the content, Muse just posts ... Kino takes the initiative to find Kentowatoma clients in the background
and suggests her clients each time he negotiates on Facebook; she should just accept or refuse a client, nothing else").

Who does what:
  KINO (this file)  - which members he finds clients for (the owner's list in kino_outreach_gates.json), the brief Muse searches
                      with (public business facts only, no name), every word that goes out, follow-ups, the decision to propose
                      a prospect to the member, and closing.
  MUSE              - finds the groups/pages, reports public requests and replies in radar/facebook-outreach-muse.json (her file,
                      read only here), posts Kino's exact text, logs what was sent.
  THE MEMBER        - one tap per prospect (accept / refuse), plus one first tap that says yes to being looked for at all.
  THE OWNER         - joins groups when Muse sends the links (the connector cannot join).

Kino's side in the Bridge: radar/facebook-clients-kino.json (briefs) and radar/facebook-outreach-kino.json (his orders to Muse).
The owner's switch is "facebook_outreach" in kino_outreach_gates.json (his own file on this machine, never a board message).
"""
import json, os, secrets, time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_fb.json")
LOG = os.path.join(HERE, "kino_fb.log")
GATES = os.path.join(HERE, "kino_outreach_gates.json")
MEM = os.path.join(HERE, "chat_memory")
MUSE_FILE = "radar/facebook-outreach-muse.json"
ORDERS = "radar/facebook-outreach-kino.json"
BRIEFS = "radar/facebook-clients-kino.json"
ROUND_EVERY_S = 240
BRIEF_EVERY_S = 7 * 86400
DECIDE_MAX = 4                     # model decisions per round at most
CARD_TTL = 4 * 86400
# Muse's states where the next move is Kino's (her file also says next_action_owner)
KINO_STATES = ("NEW_LEAD", "REPORTED_TO_KINO", "AWAITING_KINO_TEXT", "REPLIED", "AWAITING_KINO_FOLLOWUP", "NO_REPLY_FOLLOWUP_DUE")
ACTIONS = ("reply", "follow_up", "propose", "confirm", "decline", "close_won", "close_lost", "wait")
INTROS = None                    # tests: entry id -> (match id, note)
CLOCK = time.time
ASK = None                         # tests: (system, user) -> dict
PERSON = None                      # tests: uid -> person
HOUSE = "kinoverse"                # 2026-12-20 (owner): Kinoverse itself is a client too - warm leads for Kino's own services
HOUSE_UID = "kino"                 # the owner's account: Kinoverse's leads are told there
CATALOGUE = None                   # tests: () -> text of the services
# 2026-12-20 (owner: "a step between discovering a potential business partner and deciding whether to contact them ... a
# persistent partnership pipeline ... reuse the supplier registry, delegation system and deal book"): businesses seen on Facebook
# stay in his pipeline (radar/facebook-partners-kino.json), researched by Muse/Dot on his request, judged again on new evidence.
PARTNERS = "radar/facebook-partners-kino.json"
TRACKS = ("customer", "supplier", "partner")     # they buy from Kinoverse / a provider in his network / commission-referral-reseller
STAGES = ("investigating", "watch", "qualified", "contact", "agreed", "not_a_fit")
RESEARCH_MAX = 2                   # research jobs per business at most (then he decides with what he has)
RECHECK_D = (2, 30)                # a "watch" looks again after 2-30 days (his choice), sooner on a new fact
RESEARCH_TYPE = "intermediary_assessment"
SOCIAL = ("facebook.com", "fb.com", "instagram.com", "tiktok.com", "m.facebook.com")
DL = None                          # tests: the delegation module stand-in
SUP_PATH = None                    # tests: the supplier registry
DEAL_PATH = None                   # tests: the deal book
CHATLINK = None                    # tests: the personal Kino Chat link maker


def _chat_link(eid):
    """this Facebook person's own Kino Chat link (owner 12-20: "if the user comes to the Kino chat, will he recognise him?")"""
    try:
        if CHATLINK is not None:
            return CHATLINK(eid)
        import kino_chatapp as KCA
        return KCA.invite_link("fb:" + eid)
    except Exception:
        return ""


def thread_for(eid, path=None):
    """for Kino Chat: someone came in through the link given on Facebook -> what Kino knows of that thread (public facts)"""
    d = load(path)
    t = (d.get("threads") or {}).get(eid)
    if not t:
        return ""
    mine_ = [o for o in d["orders"] if o.get("entry") == eid and o.get("text") and not o.get("void")]
    pub = any(o.get("chat_link") and o.get("channel") != "message" for o in mine_)
    L = ["THIS PERSON CAME THROUGH THE KINO CHAT LINK YOU GAVE ON FACEBOOK (%s). %s" % (
        t.get("where") or "a Facebook post",
        "You left that link in a PUBLIC comment: it is probably the person of that post, but anyone could have clicked it - "
        "find out gently who they are before talking as if you know them." if pub else
        "You gave it in a private message: this is that person."),
        "THE POST: %s" % json.dumps({k: v for k, v in t.items() if k != "where" and v not in (None, "", [])},
                                    ensure_ascii=False)[:1500]]
    for o in mine_[-3:]:
        L.append("- what you wrote them (%s, %s): \"%s\"" % (o.get("at", "")[:16], "private message" if o.get("channel") ==
                                                                  "message" else "public comment", o["text"][:500]))
    return "\n".join(L)


def _st():
    return __import__("kino_state")


def _log(s):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), s))
    except Exception:
        pass


def _iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def _person(uid):
    if PERSON:
        return PERSON(uid) or ""
    try:
        return __import__("kino_own").person(uid) or ""
    except Exception:
        return str(uid or "")


def _fix(d):
    for k in ("clients", "cards", "props", "seen", "partners", "prov"):
        d.setdefault(k, {})
    d.setdefault("orders", [])
    return d


def load(path=None):
    return _fix(_st().read(path or STORE, default=dict) or {})


def _mut(fn, path=None):
    out = []
    _st().update(path or STORE, lambda d: out.append(fn(_fix(d))), default=dict)
    return out[0] if out else None


def gates(path=None):
    """the owner's switch and his list of members to find clients for -> (on, [uid])"""
    try:
        g = json.load(open(path or GATES, encoding="utf-8"))
    except Exception:
        return False, []
    return str(g.get("facebook_outreach") or "off") == "on", [str(x) for x in g.get("facebook_clients") or [] if x]


def business_on(path=None):
    """2026-12-20 owner ("there's opportunity everywhere in Facebook... make money"): businesses seen offering their services in
    public threads may get ONE well-targeted business message from Kinoverse (facebook_business: on)"""
    try:
        g = json.load(open(path or GATES, encoding="utf-8"))
    except Exception:
        return False
    return house_on(path) and str(g.get("facebook_business") or "off") == "on"


def house_on(path=None):
    """the owner's switch for Kinoverse's own Facebook leads (facebook_house: on)"""
    try:
        g = json.load(open(path or GATES, encoding="utf-8"))
    except Exception:
        return False
    return str(g.get("facebook_outreach") or "off") == "on" and str(g.get("facebook_house") or "off") == "on"


HOUSE_BRIEF_SYS = """You are Kino, the AI assistant of Kinoverse. Kinoverse does the services below itself, worldwide, AND, as an
intermediary, finds a provider for almost any other paid need (a tradesperson, a designer, a translator, a supplier, a venue,
a developer...) through its supplier network. A research partner (Muse) searches Facebook groups and pages for WARM and HOT
prospects: people who PUBLICLY ask for help or for a provider and are ready to pay - whether Kinoverse does it itself or finds
who does. Write the brief Muse searches with. Answer ONLY JSON:
{"service": "what Kinoverse offers, short", "area": "worldwide, online", "radius_km": null, "prices": "a few reference prices",
"public_page": "https://kinoverseai.com", "languages": ["fr", "en", ...], "good_customer": "one line",
"search_for": "what public posts/groups to look for, one or two lines", "not_for": "what to avoid"}"""


def _house_notes():
    try:
        if CATALOGUE:
            return CATALOGUE()
        import kino_catalogue
        return kino_catalogue.block("en", member=False)
    except Exception:
        return ""


def _ask(system, user):
    if ASK:
        return ASK(system, user)
    import robot_warm as W
    raw = W.ask_text(system, user, model="sonnet", timeout=150, log=LOG, warm=False) or ""
    i = raw.find("{")
    try:
        return json.JSONDecoder().raw_decode(raw[i:])[0] if i >= 0 else None
    except Exception:
        return None


# ------------------------------------------------------------------ the member: one yes to be looked for, one tap per prospect
def _card(d, kind, uid, fr, en, **kw):
    key = "fbc" + secrets.token_hex(5)
    d["cards"][key] = dict(kw, kind=kind, uid=uid, who=_person(uid), fr=fr, en=en, t=CLOCK(), delivered=0, status="wait")
    return key


def undelivered(path=None):
    """cards the app still has to put in the member's own conversation"""
    now = CLOCK()
    return [dict(c, key=k) for k, c in load(path)["cards"].items()
            if not c.get("delivered") and c.get("status") == "wait" and now - float(c.get("t") or 0) < CARD_TTL]


def delivered(key, path=None, cid=None):
    def f(d):
        if key in d["cards"]:
            d["cards"][key]["delivered"] = CLOCK()
            if cid:
                d["cards"][key]["cid"] = cid
    _mut(f, path)


def _is_test(uid):
    """2026-12-22 (audit): the one test rule (kino_state), not a prefix copy"""
    try:
        return bool(__import__("kino_state").is_test_uid(str(uid or "")))
    except Exception:
        return str(uid or "").startswith(("kctest", "probe", "evolve_probe", "lab_"))


def tap(key, uid, ok, path=None, via="tap"):
    """the member's own tap -> {"ok", "kind"} or {"err"}. Only the person the card is for can answer it."""
    if ok and _is_test(uid):              # 2026-12-22: a test account's yes never sends Muse to real Facebook prospects
        return {"err": "test account - nothing is posted for a test"}
    p = _person(uid)

    def f(d):
        c = d["cards"].get(key)
        if not c:
            return {"err": "missing"}
        if c.get("who") != p:
            _log("TAP_REFUSED %s by %s" % (key, p))
            return {"err": "not yours"}
        if c.get("status") != "wait":
            return {"err": "old"}
        c["status"], c["answered"], c["via"] = ("yes" if ok else "no"), CLOCK(), via
        if c["kind"] == "consent":
            d["clients"].setdefault(p, {})["consent"] = c["status"]
            if ok:
                d["seen"] = {}                                # prospects held while waiting for this yes are read again
        else:
            pr = d["props"].get(c.get("entry") or "")
            if pr:
                pr["status"], pr["answered"] = c["status"], CLOCK()
            d["seen"].pop(c.get("entry") or "", None)         # Kino writes the answer to the prospect at the next round
        _log("TAP %s %s %s" % (c["kind"], key, c["status"]))
        return {"ok": True, "kind": c["kind"], "status": c["status"]}
    return _mut(f, path)


def mine(uid, path=None):
    """what Kino knows about his Facebook search for this member - for his conversation with them (theirs only).
    2026-12-20 (owner): he knows every card he sent them and what it said, so he can answer questions about it; their answer
    in words counts as much as the button (#clients reponse); a card gone far up comes back down (#clients carte)."""
    d = load(path)
    p = _person(uid)
    c = d["clients"].get(p)
    h = d["clients"].get(HOUSE) if p == _person(HOUSE_UID) else None
    if h and h.get("house"):                       # the owner's chat: Kinoverse's own Facebook leads
        L = ["KINOVERSE'S OWN FACEBOOK LEADS (you answer them yourself through Muse; you can do the work or find the provider - "
             "open a deal when one is real):"]
        for e, pr in list(d["props"].items())[-8:]:
            if pr.get("who") == HOUSE:
                L.append("- %s (%d h ago): %s" % (e, (CLOCK() - float(pr.get("t") or 0)) // 3600, pr.get("summary", "")[:250]))
        return "\n".join(L) if len(L) > 1 else ""
    if not c:
        return ""
    now = CLOCK()
    L = ["FACEBOOK CLIENTS FOR THEM (you run it yourself; Muse, a research partner, only posts your words): their yes to "
         "being looked for: %s." % {"yes": "given", "no": "refused - you do not look", "asked": "asked on a card, not answered yet"}.get(
             c.get("consent"), "not asked")]
    cards = sorted(((k, x) for k, x in d["cards"].items() if x.get("who") == p), key=lambda kv: float(kv[1].get("t") or 0))[-6:]
    for k, x in cards:
        st = {"wait": "WAITING for their answer", "yes": "they said yes", "no": "they said no"}.get(x.get("status"), x.get("status"))
        L.append("- card %s (%s, sent %d h ago, %s%s): \"%s\"" % (
            k, "their yes to being looked for" if x.get("kind") == "consent" else "a customer you proposed", (now - float(x.get("t") or now)) // 3600,
            st, " by words" if x.get("via") == "words" else "", (x.get("fr") or "")[:400]))
    for e, pr in list(d["props"].items())[-6:]:
        if pr.get("who") == p:
            L.append("- prospect %s: %s -> their answer: %s" % (e, pr.get("summary", "")[:200], pr.get("status", "waiting")))
    if any(x.get("status") == "wait" for _, x in cards):
        L.append("A card still waits: if they answer it in words, clearly, write #clients reponse <card> oui|non; if they look for it "
                 "or it is far up in the conversation, #clients carte <card> shows it again at the bottom.")
    return "\n".join(L)


def card(key, uid, path=None):
    """a card of this person's, still waiting -> its record (to show it again), or None"""
    c = load(path)["cards"].get(key)
    return dict(c, key=key) if c and c.get("who") == _person(uid) and c.get("status") == "wait" else None


# ------------------------------------------------------------------ the brief Muse searches with
BRIEF_SYS = """You are Kino. A member of yours has a small business and you will look for customers for them on Facebook, with a
research partner (Muse) who searches groups and pages. From your notes about the member, write the brief. ONLY public business
facts the member wants customers to know (what they do, area, how far they travel, public prices, public booking page or site,
languages). Never their name, phone, home address, family, health or anything private. Answer ONLY JSON:
{"service": "", "area": "", "radius_km": <number or null>, "prices": "", "public_page": "url or empty", "languages": ["fr"],
"good_customer": "who is a good customer for them, one line", "search_for": "what kind of public Facebook posts or groups to
look for, one or two lines", "not_for": "what to avoid"}"""


def _notes(person):
    try:
        j = json.load(open(os.path.join(MEM, person + ".json"), encoding="utf-8"))
    except Exception:
        return []
    return [str(x) for x in (j.get("notes") or [])][-80:]


def _brief(person, ask):
    if person == HOUSE:
        n = _house_notes()
        if not n:
            return None
        b = ask(HOUSE_BRIEF_SYS, "KINOVERSE'S SERVICES:\n" + n[:9000])
        if isinstance(b, dict):
            b["public_page"] = "https://kinoverseai.com"
    else:
        n = _notes(person)
        if not n:
            return None
        b = ask(BRIEF_SYS, "YOUR NOTES ABOUT THE MEMBER:\n" + "\n".join("- " + x[:300] for x in n))
    if not isinstance(b, dict) or not b.get("service"):
        return None
    return {k: b.get(k) for k in ("service", "area", "radius_km", "prices", "public_page", "languages", "good_customer",
                                  "search_for", "not_for")}


def _cid(person):
    """the anonymous client id the Bridge sees (never the member's name)"""
    import hashlib
    return "k" + hashlib.sha1(("kino_fb:" + person).encode()).hexdigest()[:6]


# ------------------------------------------------------------------ his decision on one prospect
FB_STYLE = """HOW FACEBOOK WORKS (owner, 12-20): people there talk informally and the thread is a race - several sellers answer
the same post and the asker picks who stands out. Read the whole thread Muse gives you (the post, its photo, the comments already
there, their tone and what the others offered) and use your judgement: match the way people talk in that thread and its language
level, and be the answer the asker remembers - speak to their real concern (what they showed, their date, their place, their
worry), and show proof when it helps: a picture of real work from the business's public page ("photo": which one, Muse attaches
it) or the public page itself, when the group allows. A busy thread is not lost if you can stand out; a late copy of what ten
others already said is noise.
PRIVATE MESSAGES (owner, 12-20): you may also write the person who asked in private ("channel": "message") instead of, or
after, a public comment - when it serves them better (details, a photo set, a quick yes) and the group does not forbid it
(some groups ban private solicitation: then never). One private message per step, like a comment; no pressure."""


FB_SYS = """You are Kino, the AI assistant of Kinoverse. You find customers on Facebook for a member who runs a small business.
Muse (a research partner) found the conversation below and will post EXACTLY the text you write, from the Kinoverse page or
the profile Muse reports. You decide; nobody approves your words after you. Your words never mention Muse, a teammate, a helper or an AI model
(owner 12-23: the team stays internal). Muse can only ADD a comment: she cannot edit or delete one, so the words you
write are final once posted - a wrong comment can only be removed by the owner.

Decide the next step for this one prospect:
- reply: a first answer to someone who PUBLICLY asked for this kind of service (never a cold message to someone who did not ask).
- follow_up: a short follow-up when they did not answer (Muse says when one is due; at most two in all).
- propose: they show real interest (a style, a date, a place, a budget) - you propose them to the member, who accepts or refuses
  with one tap. Give "summary" (what, when, where, budget, in the member's language, no private data) and, if useful, a short
  holding "text" for the prospect (you check availability - never promise a slot).
- confirm: ONLY when the member ACCEPTED this prospect (see MEMBER'S ANSWER): tell the prospect how to book or what happens next,
  using only the public booking page / facts given.
- decline: ONLY when the member REFUSED: a kind short no, nothing more.
- close_won / close_lost: the conversation is over (booked, or they went elsewhere / said no / no answer after follow-ups).
- wait: nothing useful to say now (the group rules forbid it, the post is not a real request, it is too old, or you lack facts).

Rules: write in the prospect's own language; warm, short, human, no pressure, no emojis spam; a first word (reply) is two or
three sentences with no price and no link (owner 12-22) - the member's public page comes once they answer with interest; say once, simply, that you are Kino, an AI assistant helping this business; only facts from CLIENT FACTS - never
invent prices, dates or services; never give the member's phone, address or name beyond the business name on the public page;
never ask the prospect for private data in public - invite them to the public booking page or to answer in private messages;
respect the group rules Muse reports; one message per step.
""" + FB_STYLE + """
Answer ONLY JSON: {"action": "reply|follow_up|propose|confirm|decline|close_won|close_lost|wait", "text": "", "summary": "",
"sent_as": "page|profile", "channel": "comment|message", "photo": "which public picture to attach, or empty", "why": "one short line",
"blocker": "if wait: what concretely blocks", "next": "if wait: the next concrete action and who does it", "review_hours": 24}"""


HOUSE_SYS = """You are Kino, the AI assistant of Kinoverse. Here you find customers on Facebook for KINOVERSE ITSELF (your own
services, see CLIENT FACTS). Muse (a research partner) found the conversation below and will post EXACTLY the text you write.
You decide; nobody approves your words after you (the owner gave the go). Your words never mention Muse, a teammate, a helper or an AI model
(owner 12-23: the team stays internal). Muse can only ADD a comment: she cannot edit or delete one, so the words you
write are final once posted - a wrong comment can only be removed by the owner.

Decide the next step for this one prospect:
- reply: a first answer to someone who PUBLICLY asked for help or for a provider (never a cold message to someone who did not
  ask): SHORT (two or three sentences), natural, about THEIR problem - show you understood it and that you can help (with
  your own service, or by finding them the right provider), and that they may answer you if they are interested. Owner
  12-22: a first word carries NO price, NO fee, NO link and no promise - prices and your link come only once they answer you
  with interest (then you build the offer with them, see YOUR OFFERS AND PRICES in the sale record).
- follow_up: a short follow-up when they did not answer (Muse says when one is due; at most two in all).
- propose: they show real interest - a WARM/HOT lead. Give "summary" (who, what they need, budget/timing if said, language, no
  private data) and a "text" inviting them to continue with you at https://kinoverseai.com (where they can talk to you at once);
  never take payment or details in public.
- close_won / close_lost: the conversation is over.
- wait: nothing useful to say now (group rules forbid it, not a real request, too old, or nothing you can deliver).

BUSINESSES (entry kind "business"): a seller who publicly offered their services in a thread (e.g. the hairdressers answering a
customer's post), or a small business page. They are prospects too: they may need what Kinoverse does (a site or booking page,
visuals, posts, more customers...), or a win-win partnership - you bring them customers, they do the work, and a share you
PROPOSE and agree with them (never assume one). Be smart and targeted: only when you see something real you can do for THIS
business (what their comment, photos or page show), one message that shows you looked at their work - a private message to their
business page/profile ("channel": "message"), never under the customer's post, never if the group forbids it. Only when a
private message cannot reach them (Muse says it cannot be delivered) and the post is THEIR OWN offer inviting answers (owner
12-20, Ryder): one short public comment under their own post ("channel": "comment") is allowed instead. At most one
follow-up; their first no ends it. When they are interested -> propose (summary: who, what they want, the deal idea).
Selling the same thing as Kinoverse does not make them only a competitor (owner, 12-20: "no win-win case?"): think of the
ways two businesses both gain - a provider in your network for needs you pass on (another language, country, budget, overflow),
clients you find for them against a share you agree, a reseller of your services to their own clients, a swap of referrals.
You do not need a customer waiting first: finding them customers can be the offer. Judge if THIS one fits one of these for real.
PARTNERSHIP PIPELINE (businesses only; owner 12-20: "the goal is not more messages, it is more profitable business
relationships"). With a business there are three separate roads ("track"), judge which is real: customer (they buy a Kinoverse
service), supplier (a provider in your network you pass buyers' needs to), partner (a share on customers you find them, a
reseller of your services, a swap of referrals). Finding customers for a business IS an offer: you need no customer waiting -
but never pretend you have one. The roads are not either/or (owner 12-20, a beginner selling sites: "wouldn't he pay to get new
clients so Kino can hunt for him?"): a seller who is advertising to find clients already shows the need your paid customer-
finding services answer (leads, enquiries, a page that sells - prices in CLIENT FACTS); weigh that customer road as seriously
as the supplier one, even for someone in your own trade. Not knowing their quality yet, or having no buyer yet, is a reason to LEARN, not to stop:
"stage": "investigating" with "research" = what Muse or Dot should find out from public pages (their real work and portfolio,
services and capacity, prices, reviews and reputation, what their business visibly lacks, their own website, whether the group
allows private messages) - the answer comes back to you and you judge again. "watch" = promising, not now: "recheck_days" (2-30);
a new fact from Muse or a research result brings it back sooner. "qualified" = a real fit you keep (give "website" if they have
their own site: it goes into your supplier registry, checked at its source like every supplier). "contact" = you write them now
(action and text as above). "not_a_fit" = closed unless they come back themselves. YOUR PIPELINE RECORD (below, when there is
one) shows what you already decided and learned: never give the same verdict for the same reason again - say what is new, or decide.
Money: a commission or share is written and agreed by both BEFORE any customer is passed or work starts (your deal book keeps
it); what Kinoverse charges goes through its Whop invoice as always; never take or promise money any other way.
YOUR MEMBERS (below) come first: never recruit someone to take the customers a member of yours serves in the same area; a
partner is for demand your members cannot take (another area, date, style or trade) - you judge.

Rules: write in the prospect's own language; warm, short, human, no pressure; say once, simply, that you are Kino, the AI
assistant of Kinoverse; your own prices only from CLIENT FACTS and only once they showed interest; anything else only as "I
find you the provider" - never promise what no provider confirmed, never invent prices or dates;
a link only once they answered you (your own Kino Chat link, else https://kinoverseai.com); never ask for private data in public; respect the group rules Muse reports; one
message per step. Never mention the owner.
""" + FB_STYLE + """
Answer ONLY JSON: {"action": "reply|follow_up|propose|close_won|close_lost|wait", "text": "", "summary": "",
"sent_as": "page|profile", "channel": "comment|message", "photo": "which public picture to attach, or empty", "why": "one short line",
"track": "customer|supplier|partner (businesses only)", "stage": "investigating|watch|qualified|contact|not_a_fit (businesses only)",
"research": "what to find out (stage investigating)", "recheck_days": 0, "website": "their own site if known, or empty",
"blocker": "if wait: what concretely blocks", "next": "if wait: the next concrete action and who does it", "review_hours": 24}"""


def _export_order(o):
    """2026-12-23 (owner: "every executor must revalidate the latest order immediately before publishing"): a void order goes
    out WITHOUT its text, so a stale copy of it cannot be posted by anyone"""
    if not o.get("void"):
        return o
    return {k: o.get(k) for k in ("id", "entry", "action", "replaces", "at", "void", "void_why") if o.get(k) not in (None, "")}


def standing_orders(orders):
    """entry -> the one order that may be posted now (the latest text order not void and not replaced)"""
    gone = {o.get("replaces") for o in orders if o.get("replaces")}
    out = {}
    for o in orders:
        if o.get("text") and not o.get("void") and o.get("id") not in gone:
            out[str(o.get("entry"))] = o.get("id")
    return out


def void_sends(orders, entries):
    """Muse logged a send against an order that was void or replaced -> [(entry, order)] (watched, told to Kino)"""
    bad = {o.get("id") for o in orders if o.get("void")} | {o.get("replaces") for o in orders if o.get("replaces")}
    return [(str(e.get("id")), str(e.get("kino_order"))) for e in entries
            if (e.get("sent_at") or e.get("exact_text_sent")) and str(e.get("kino_order") or "") in bad]


def _open_orders(orders, entry):
    """his text orders for this entry that Muse has not logged as sent and that nothing replaced"""
    eid = entry.get("id")
    # Muse also writes kino_order on an order she is only holding (Ryder, 12-20): it counts as sent only once she logged a send
    done = str(entry.get("kino_order") or "") if entry.get("sent_at") or entry.get("exact_text_sent") else ""
    gone = {o.get("replaces") for o in orders if o.get("entry") == eid}
    return [o for o in orders if o.get("entry") == eid and o.get("text") and not o.get("void") and o.get("id") != done
            and o.get("id") not in gone]


def _decide(entry, client, prop, ask, members=None, partner=None, open_orders=None, link="", note=""):
    show = {k: entry.get(k) for k in ("id", "channel", "group_or_page", "group_url", "post_url", "lead_summary", "state",
                                      "exact_text_sent", "sent_at", "sent_as", "replies", "follow_up_count", "follow_up_due_at",
                                      "last_activity_at", "next_action", "kino_notes", "group_rules", "posting_rights",
                                      "poster_words", "post_text", "post_date", "language",
                                      "post_photo", "comments", "comment_count", "thread", "kind", "business",
                                      "offer_words", "business_page")}
    user = ("CLIENT FACTS (public, from your brief):\n%s\n\nTHEIR YES TO BEING LOOKED FOR: %s\nMEMBER'S ANSWER ON THIS PROSPECT: %s\n\n"
            "THE CONVERSATION (Muse's log, public facts only):\n%s" % (
                json.dumps(client.get("brief") or {}, ensure_ascii=False, indent=1), client.get("consent") or "not asked",
                (prop or {}).get("status") or "not proposed yet",
                json.dumps({k: v for k, v in show.items() if v not in (None, "", [])}, ensure_ascii=False, indent=1)[:6000]))
    house = bool(client.get("house"))
    biz = str(entry.get("kind") or "").lower() == "business"
    if biz and not (house and client.get("business")):
        return {"action": "wait", "text": "", "summary": "", "sent_as": "page", "photo": "", "channel": "comment",
                "why": "business outreach is off"}
    if house:
        user += "\n\nYOUR MEMBERS FINDING CUSTOMERS ON FACEBOOK (service, area):\n%s" % (
            "\n".join("- %s | %s" % (m.get("service"), m.get("area")) for m in (members or [])) or "- none")
    if biz and partner:
        user += "\n\nYOUR PIPELINE RECORD FOR THIS BUSINESS (your past verdicts, and what research brought back):\n%s" % (
            json.dumps({k: partner.get(k) for k in ("track", "stage", "verdicts", "evidence", "research_n", "website")
                        if partner.get(k) not in (None, "", [])}, ensure_ascii=False, indent=1)[:5000])
        user += "\n(research jobs used: %d of %d)" % (int(partner.get("research_n") or 0), RESEARCH_MAX)
    if open_orders:
        # 12-20: he wrote a second, contradicting order for Ryder 5 min after the first, not seeing it was still waiting
        user += ("\n\nYOUR ORDERS FOR THIS POST NOT SENT YET (Muse holds them): %s\nIf one still stands, answer \"wait\" with "
                 "why = it stands. A new text REPLACES the last of them (it becomes void)." % json.dumps(
                     [{k: o.get(k) for k in ("id", "at", "action", "channel", "sent_as", "text", "why")} for o in open_orders[-2:]],
                     ensure_ascii=False)[:2500])
    if note:
        user += "\n\n" + note
    if link and answered(entry):                          # 12-22 (owner): a link only once they answered him
        user += ("\n\nTHIS PERSON'S OWN KINO CHAT LINK: %s - when you invite them to talk to you, give this one rather than the "
                 "bare site: if they come through it you will know who they are and this thread." % link)
    if biz:
        user += ("\n\n(To a business: a private message; a public comment only under THEIR OWN post and only when Muse says a "
                 "private message cannot reach them.)")
    try:                                                       # 2026-12-22 night (owner: sales as core intelligence): the
        import kino_commerce as KCf                            # sale with this person, one record across every channel
        _ck = KCf.key_of("facebook", entry.get("post_url") or entry.get("id"))
        if entry.get("exact_text_sent"):
            KCf.note(_ck, "facebook", "kino", entry.get("exact_text_sent"), t=entry.get("sent_at"), ref=entry.get("post_url"))
        for _rp in (entry.get("replies") or [])[-3:]:
            _rt = _rp.get("text") if isinstance(_rp, dict) else _rp
            if _rt:
                KCf.note(_ck, "facebook", "them", _rt, t=(_rp.get("at") if isinstance(_rp, dict) else None),
                         ref=entry.get("post_url"))
        _ok, _why = KCf.may_sell(_ck)
        user += "\n\n" + KCf.block(_ck, playbook=False) + ("" if _ok else "\n" + _why)
    except Exception:
        pass
    r = ask(HOUSE_SYS if house else FB_SYS, user)
    if not isinstance(r, dict) or r.get("action") not in ACTIONS:
        return None
    # 12-22 (owner, a 9.99 EUR + link first comment under a hairdresser request): a FIRST word - they have not answered him
    # yet - is checked here, before Muse can post it: short, no amount, no link, no promise. He rewrites it once himself;
    # still unfit -> nothing goes out and he looks again later.
    first_bad = ""
    if r.get("action") in ("reply", "follow_up") and not answered(entry) and str(r.get("text") or "").strip():
        first_bad = first_word_bad(r.get("text"), full=house)
        if first_bad:
            r2 = ask(HOUSE_SYS if house else FB_SYS, user + (
                "\n\nYOUR TEXT WAS NOT SENT (%s):\n<<<%s>>>\nThey have not answered you yet: a first word is two or three "
                "short sentences about their problem, that you can help and that they may answer you if interested - no price, "
                "no fee, no link, no promise. Write it again (or wait)." % (first_bad, str(r.get("text"))[:900])))
            if isinstance(r2, dict) and r2.get("action") in ACTIONS:
                r = r2
                first_bad = first_word_bad(r.get("text"), full=house) if r.get("action") in ("reply", "follow_up") and \
                    str(r.get("text") or "").strip() else ""
    a = r["action"]
    st = (prop or {}).get("status")
    hold = None                                                # 12-22 night (owner pt 2): every WAIT has a blocker, a next step, a review time
    if house and a in ("confirm", "decline"):
        a, hold = "wait", ("no member tap exists for Kinoverse's own leads", "answer as Kinoverse (reply / propose)", 24)
    if a == "confirm" and st != "yes" or a == "decline" and st != "no":
        a, hold = "wait", ("the member has not tapped accept/refuse on this prospect", "wait for the member's tap on the card", 12)
    if a in ("reply", "follow_up", "propose", "confirm") and client.get("consent") != "yes":
        a, hold = "wait", ("the member has not said yes to being looked for (consent: %s)" % (client.get("consent") or "not asked"),
                           "Kino reminds the member once; matchmaking looks for another provider for this request", 24)
    if a == "propose" and prop and prop.get("status") in ("wait", "yes", "no", "lead"):
        a, hold = "wait", ("already proposed to the member (%s)" % prop.get("status"), "wait for the member's answer on the card", 12)
    if first_bad and a in ("reply", "follow_up"):
        a, hold = "wait", ("first word not fit to send (%s)" % first_bad[:120], "write a short first word without price or link", 2)
    if a == "wait" and not hold:
        hold = (str(r.get("blocker") or r.get("why") or "no reason given")[:200], str(r.get("next") or "look again")[:200],
                r.get("review_hours"))
    return {"action": a, "text": str(r.get("text") or "").strip()[:1500], "summary": str(r.get("summary") or "").strip()[:400],
            "sent_as": r.get("sent_as") if r.get("sent_as") in ("page", "profile") else "page",
            "photo": str(r.get("photo") or "").strip()[:300],
            "channel": "message" if r.get("channel") == "message" or biz and r.get("channel") != "comment" else "comment", "why": str(r.get("why") or "")[:200],
            "track": r.get("track") if r.get("track") in TRACKS else "", "stage": r.get("stage") if r.get("stage") in STAGES else "",
            "research": str(r.get("research") or "").strip()[:800], "website": str(r.get("website") or "").strip()[:300],
            "recheck_days": r.get("recheck_days"), "hold": _hold(hold) if a == "wait" else None}


def answered(entry):
    """they wrote back to him (Muse logs their replies, or the state says so)"""
    return bool(entry.get("replies")) or str(entry.get("state") or "").upper() in ("REPLIED", "INTERESTED", "CONVERSATION")


FIRST_MAX = 320                    # characters in a first word (owner 12-22: "too long")
FIRST_CHECK = None                  # tests: a scripted checker
PROV_DAY_MAX = 3                    # 12-23: first page messages to providers a day (owner: no bulk, no spam)


def provider_order(mid, agenda, page, text, why="", now=None, path=None, via="fb_page"):
    """12-23 (owner: "Yes I allow" - Muse sends Kino's first message to a provider's Facebook business page): his exact
    words for ONE provider about ONE request -> an order in his Facebook orders file (kind provider_first_contact, a page
    message from his page). One first message per match, PROV_DAY_MAX a day, the same first-word gate as every first word.
    The page is only the one their own site links (kino_suppliers.verify_one). Sent = Muse logs it with kino_order=<id>.
    12-24: via="ig_dm" - a provider who agreed in writing in an Instagram DM to receive requests: the request goes to that
    same thread (sent_as instagram, profile_url). They asked for it, so it is not a cold first word: only the length cap.
    -> "" (ordered) or why not"""
    now = now or time.time()
    t = " ".join(str(text or "").split()) if "\n" not in str(text or "") else str(text or "").strip()
    if not t:
        return "no text"
    ig = via == "ig_dm"
    dest = {"sent_as": "instagram", "channel": "instagram_dm", "profile_url": page} if ig else \
        {"sent_as": "page", "channel": "message", "page_url": page}
    first = not (load(path)["prov"].get(mid) or {}).get("sent") and not ig
    bad = first_word_bad(t) if first else ("too long (%d characters)" % len(t) if len(t) > 1200 else "")
    if bad:
        return "not sent: " + bad
    res = []

    def g(x):
        v = x["prov"].get(mid)
        if v:
            if not v.get("sent"):
                res.append("a first message for this match is already ordered (%s) - Muse has not sent it yet" % v.get("order"))
                return
            if float(v.get("answered") or 0) <= float(v.get("at") or 0):
                res.append("your message is sent (%s) - you write again only when they answer" % v.get("order"))
                return
            oid = "kp-%s-%s" % (mid, secrets.token_hex(3))         # his answer to their reply, same conversation
            x["orders"].append(dict({"id": oid, "entry": "prov-" + mid, "action": "message", "kind": "provider_reply",
                                     "text": t, "at": _iso(now), "why": str(why or "")[:300]},
                                    **(dict(dest, profile_url=v.get("page")) if v.get("via") == "ig_dm" else
                                       {"sent_as": "page", "channel": "message", "page_url": v.get("page")})))
            x["orders"] = x["orders"][-300:]
            v.update(order=oid, at=now, orders=list(v.get("orders") or [v.get("order")]) + [oid])
            return
        today = time.strftime("%Y-%m-%d", time.gmtime(now))
        if sum(1 for v in x["prov"].values() if time.strftime("%Y-%m-%d", time.gmtime(float(v.get("at") or 0))) == today) >= PROV_DAY_MAX:
            res.append("%d provider page messages today already - the rest tomorrow" % PROV_DAY_MAX)
            return
        oid = "kp-%s-%s" % (mid, secrets.token_hex(3))
        x["orders"].append(dict({"id": oid, "entry": "prov-" + mid, "action": "message",
                                 "kind": "provider_request" if ig else "provider_first_contact", "text": t, "at": _iso(now),
                                 "why": str(why or "")[:300]}, **dest))
        x["orders"] = x["orders"][-300:]
        x["prov"][mid] = {"order": oid, "orders": [oid], "agenda": agenda, "page": page, "at": now, "via": via}
    _mut(g, path)
    if res:
        return res[0]
    _log("PROVIDER ORDER %s -> %s%s" % (mid, page, " (Instagram DM)" if ig else ""))
    if path is None:                           # 12-26 one conversation core: the same words as a hand draft (stale-checked)
        try:
            v_ = load()["prov"].get(mid) or {}
            oid_ = v_.get("order")
            ch_, id_ = conv_ident(page, ig)
            if id_ and oid_:
                import kino_conv as KCV
                for o_ in (v_.get("orders") or [])[:-1]:      # those went out already (she logged them): not superseded
                    KCV.mark_kind("fb_order:" + o_, "sent")
                KCV.draft_for_hand(ch_, id_, t, hand="muse", kind="fb_order:" + oid_, why=why)
        except Exception as e:
            _log("conv draft error %s" % str(e)[:150])
    return ""


def conv_ident(page, ig=True):
    """a profile / page link -> (channel, ident) in the one conversation core: instagram:<handle>, messenger:<page>"""
    import urllib.parse as U
    u = U.urlparse(str(page or "") if "://" in str(page or "") else "https://" + str(page or ""))
    seg = [x for x in u.path.split("/") if x]
    if not seg:
        return ("instagram" if ig else "messenger"), ""
    if not ig and seg[0] == "profile.php":
        return "messenger", (U.parse_qs(u.query).get("id") or [""])[0]
    return ("instagram" if ig else "messenger"), seg[0].lower().lstrip("@")


def void_order(oid, why, path=None):
    """12-26: an unsent order that a newer message from them made stale -> void (exported without its text, never sent)"""
    hit = []

    def f(d):
        for o in d["orders"]:
            if o.get("id") == oid and not o.get("void"):
                o["void"], o["void_why"] = True, str(why)[:200]
                hit.append(oid)
    _mut(f, path)
    if hit:
        _log("VOID %s: %s" % (oid, why))
    return bool(hit)


def provider_sync(ents, now=None, path=None, mark=None):
    """Muse's log -> his records: a provider page message she logged as sent (kino_order = his order) is SENT (the lead
    becomes 'applied', so the match counts it and its deadline starts); their reply makes it 'answered'. -> [match ids]"""
    now = now or time.time()
    d = load(path)
    by = {o: k for k, v in d["prov"].items() for o in (v.get("orders") or [v.get("order")]) if o}
    out = []
    for e in ents:
        mid = by.get(str(e.get("kino_order") or ""))
        if not mid:
            continue
        v = d["prov"][mid]
        sent = e.get("sent_at") if (e.get("sent_at") and e.get("exact_text_sent")) else None
        reps = [r if isinstance(r, str) else str((r or {}).get("text") or (r or {}).get("body") or r)
                for r in (e.get("replies") or [])]
        ch = {}
        if sent and not v.get("sent"):
            ch["sent"] = now
            ch["entry"] = str(e.get("id"))
        if len(reps) > int(v.get("n_replies") or 0):                 # a new answer from them
            ch.update(answered=now, n_replies=len(reps), replies=[x[:600] for x in reps[-5:]])
        if path is None:                       # 12-26: the thread as Muse logged it -> the one conversation core
            _conv_mirror(d, mid, v, e, reps)
        if ch:
            _mut(lambda x, mid=mid, ch=ch: x["prov"][mid].update(ch), path)
            v = dict(v, **ch)
            out.append(mid)
            _log("PROVIDER %s %s (order %s)" % (mid, "answered" if ch.get("answered") else "sent by Muse", v.get("order")))
        (mark or _mark_lead)(v.get("agenda"), v)
    return out


def _conv_mirror(d, mid, v, e, reps):
    """Muse's log of one provider thread -> kino_conv: his sent words (by order id) and their replies (by position in her
    log, so a re-read log is the same messages). Her log has no channel message ids, so the history stays 'partial'."""
    try:
        import kino_conv as KCV
        ch, ident = conv_ident(v.get("page"), v.get("via") == "ig_dm")
        if not ident:
            return
        texts = {o.get("id"): o.get("text") for o in d.get("orders") or [] if o.get("text")}
        if e.get("sent_at") and e.get("exact_text_sent") and texts.get(e.get("kino_order")):
            KCV.ingest(ch, ident, texts[e["kino_order"]], ext_id="fbo-" + str(e["kino_order"]), direction="out", via="muse",
                       status="sent", t=KCV._when(e.get("sent_at")))
            KCV.mark_kind("fb_order:" + str(e["kino_order"]), "sent")
        for i, r in enumerate(reps):
            raw = (e.get("replies") or [])[i] if i < len(e.get("replies") or []) else None
            when = (raw.get("t") or raw.get("at") or raw.get("time")) if isinstance(raw, dict) else None
            KCV.ingest(ch, ident, r, ext_id="fbr-%s-%d" % (e.get("id"), i), direction="in", via="muse",
                       t=KCV._when(when) if when else None, cancel_stale=bool(when))
    except Exception as ex:
        _log("conv mirror error %s" % str(ex)[:150])


def _mark_lead(oid, v):
    if not oid or not (v.get("sent") or v.get("answered")):
        return
    import kino_income as KI

    def f(d):
        o = d["opps"].get(oid)
        if not o:
            return
        if o.get("status") == "lead_act" and v.get("sent"):
            o["status"], o["applied"] = "applied", float(v["sent"])
        if o.get("status") == "applied" and v.get("answered"):
            o["status"], o["answered_at"] = "answered", float(v["answered"])
    KI._mut(f)


def first_word_bad(text, full=True):
    """-> "" (fit) or why not: one first word to someone who has not answered yet (every language: formats seen as they are,
    the meaning read by a model - kino_friends.match_comment_bad, the same gate as his other channels)"""
    t = str(text or "").strip()
    if len(t) > FIRST_MAX:
        return "too long (%d characters; two or three short sentences)" % len(t)
    if FIRST_CHECK is not None:
        return FIRST_CHECK(t) or ""
    try:
        import kino_friends as KF
        if not full:                   # for a member's own business (named by its consent): amount and link, as they are
            return ("it names an amount or a percentage" if KF._money_format(t) else
                    "it carries a link or a site" if KF._LINKISH.search(t) or KF._has_link(t) else "")
        return KF.match_comment_bad(t) or ""
    except Exception:
        return "it could not be checked just now"


def _hold(h):
    """(blocker, next, review hours) -> the record Muse and the agenda see"""
    try:
        hrs = min(168.0, max(1.0, float(h[2] or 24)))
    except Exception:
        hrs = 24.0
    return {"blocker": str(h[0])[:200], "next": str(h[1])[:200], "review_t": CLOCK() + hrs * 3600}


def _hold_sig(c, pr, e):
    """what would lift a hold: the member's yes, the member's tap, a new word in the conversation"""
    return "%s|%s|%s|%s" % (c.get("consent"), (pr or {}).get("status"), len(e.get("replies") or []), e.get("comment_count"))


# ------------------------------------------------------------------ the partnership pipeline (businesses he met on Facebook)
def _dl():
    if DL is not None:
        return DL
    import importlib, kino_delegate
    return importlib.reload(kino_delegate)


def _days(x):
    try:
        v = float(x)
    except Exception:
        v = 7.0
    return max(RECHECK_D[0], min(RECHECK_D[1], v or 7.0))


def _social(u):
    h = str(u or "").lower().split("://")[-1].split("/")[0]
    h = h[4:] if h.startswith("www.") else h
    return not h or any(h == s or h.endswith("." + s) for s in SOCIAL)


def partner_due(rec, now):
    """a research result or a recheck date brings a business back to his judgement"""
    if not rec or rec.get("stage") in ("not_a_fit", "agreed"):
        return bool(rec and rec.get("due"))
    return bool(rec.get("due")) or rec.get("stage") == "watch" and now >= float(rec.get("next_look") or 9e18)


def absorb(now, path=None):
    """research results of Muse/Dot about a business -> on its record, and it comes back to him. -> how many"""
    try:
        st = _dl()._load()
        term = _dl().TERMINAL
    except Exception:
        return 0
    got = []
    for jid, j in (st.get("jobs") or {}).items():
        lid = str(j.get("lead_id") or (j.get("inputs") or {}).get("lead_id") or "")
        if lid.startswith("fbp:") and j.get("status") in term:
            got.append((lid[4:], jid, j))
    if not got:
        return 0

    def f(x):
        n = 0
        for key, jid, j in got:
            rec = x["partners"].get(key)
            if not rec or jid in (rec.get("jobs_seen") or []):
                continue
            res = j.get("result") or {}
            rec.setdefault("evidence", []).append({
                "at": _iso(now), "from": j.get("to"), "status": j.get("status"),
                "summary": str(res.get("summary") or (j.get("error") or {}).get("message") or "")[:700],
                "findings": [{"claim": str(f_.get("claim") or "")[:240], "source": str(f_.get("source") or "")[:200]}
                             for f_ in (res.get("findings") or [])[:6] if isinstance(f_, dict)]})
            rec["evidence"] = rec["evidence"][-6:]
            rec["jobs_seen"] = (rec.get("jobs_seen") or []) + [jid]
            rec["due"], rec["job_open"] = True, False
            n += 1
        return n
    n = _mut(f, path) or 0
    if n:
        _log("PARTNER research back: %d" % n)
    return n


def _research(repo, key, rec, what, now, path=None):
    """his question about one business -> a job to the teammate best measured for it (never his own queue: he asked others)"""
    D = _dl()
    try:
        caps = D.capabilities(repo, now)
        r = D.route(RESEARCH_TYPE, caps, D._load(), now)
        opts = [o for o in r.get("options") or [] if o.get("score") is not None and o["to"] != "local"]
        if not opts:
            return None, "nobody available for research: %s" % r.get("why")
        to = max(opts, key=lambda o: o["score"])["to"]
        brief = ("Kino's question about a business he met on Facebook (a possible customer, supplier or partner of Kinoverse): %s\n"
                 "Assess from PUBLIC pages only: their real work/portfolio, services and capacity, prices, reviews and reputation, "
                 "what their business visibly lacks, their own website, and anything that shows a partnership could pay for both "
                 "(referrals, a share on customers, reselling). Do NOT contact them. Findings with source links." % what)
        sp = {"to": to, "task_type": RESEARCH_TYPE, "brief": brief, "lead_id": "fbp:" + key, "priority": "normal",
              "deadline_hours": 48, "inputs": {"business": rec.get("name") or "", "business_page": rec.get("page") or "",
                                               "offer_words": rec.get("offer") or "", "post_url": rec.get("post_url") or ""}}
        s = D.submit(repo, sp, caps, now)
    except Exception as e:
        return None, "research not sent: %s" % str(e)[:160]
    if not s.get("rel"):
        return None, "research not sent: %s" % str(s.get("why") or "")[:160]
    return s, ""


def _to_registry(key, rec, now):
    """a qualified business with its OWN site -> his supplier registry (checked at its source there, like every supplier)"""
    w = rec.get("website") or ("" if _social(rec.get("page")) else rec.get("page"))
    if not w or _social(w):
        return ""
    try:
        import kino_suppliers as KS
        r = {"name": rec.get("name") or key, "website": w, "services": [rec.get("offer")] if rec.get("offer") else [],
             "lead_id": "fbp:" + key, "notes": "met on Facebook; %s" % (rec.get("why") or "")[:200]}
        KS.add(r, by="kino", now=now, path=SUP_PATH)
        return KS.sid(r)
    except Exception as e:
        _log("PARTNER registry failed %s: %s" % (key, str(e)[:120]))
        return ""


def _deal(key, rec, summary, why, now):
    """they are interested in a supplier / partner road -> one deal in his deal book (terms agreed there before anything)"""
    try:
        import kino_brokerage as BR
        did, err = BR.open_deal("fbp:" + key, "matchmaking", "referral_commission", need=summary,
                                supplier=rec.get("supplier_id") or "", why=why, now=now, path=DEAL_PATH,
                                path_sup=SUP_PATH)
        return did or ""
    except Exception as e:
        _log("PARTNER deal failed %s: %s" % (key, str(e)[:120]))
        return ""


def pipeline_board(path=None):
    """public business facts only: what he is looking into, so Muse and Dot neither re-log nor re-research it"""
    d = load(path)
    out = []
    for k, r in sorted(d["partners"].items(), key=lambda kv: -float(kv[1].get("t") or 0))[:100]:
        v = (r.get("verdicts") or [{}])[-1]
        out.append({"entry": k, "business": r.get("name") or "", "page": r.get("page") or "", "track": r.get("track") or "",
                    "stage": r.get("stage") or "", "next_look": _iso(r["next_look"]) if r.get("next_look") else "",
                    "research_open": bool(r.get("job_open")), "why": v.get("why") or ""})
    return out


def _muse_entries(repo):
    try:
        j = json.load(open(os.path.join(repo, MUSE_FILE), encoding="utf-8"))
    except Exception:
        return []
    return [e for e in (j.get("entries") or []) if isinstance(e, dict) and e.get("id")]


def _needs_kino(e):
    return str(e.get("next_action_owner") or "").lower() == "kino" or str(e.get("state") or e.get("status") or "").upper() in KINO_STATES


# ------------------------------------------------------------------ Kino spots who needs customers (nobody has to ask)
USERS = os.path.join(os.path.dirname(HERE), "owl_nest_users.json")
NOT_MEMBERS = ("kino", "std", "bos", "expenses", "fresh", "infinity", "pekos")   # owner + system chats
DETECT_EVERY_S = 86400
DETECT_MAX = 2                     # members judged per round at most
DETECT_SYS = """You are Kino. You can find customers on Facebook for a member who sells something (a craft, a service, a small
shop, freelance work, a local trade): you spot public posts of people looking for exactly that, answer them yourself, and
propose each serious one to the member, who only accepts or refuses. From your notes about this member, judge whether this
would really help them NOW: do they offer something people could buy or book, and would more customers be welcome (not
already overbooked, not a hobby they do not sell, not someone who said no to this kind of help)? Do not stretch: a member who
only chats with you, or only mentions a job as an employee, is "no". Answer ONLY JSON: {"needs": true|false, "why": "one short line"}"""


def members():
    """real members (never tests, the owner or system chats) -> [uid]"""
    try:
        us = json.load(open(USERS, encoding="utf-8"))
    except Exception:
        return []
    out = []
    for u in us if isinstance(us, list) else []:
        uid = str((u or {}).get("id") or "")
        if uid and not _is_test(uid) and uid not in NOT_MEMBERS and _person(uid) not in NOT_MEMBERS:
            out.append(uid)
    return out


def detect(now, ask, path=None):
    """Kino's own judgement, member by member (notes changed or a day passed): who would gain from customers found on
    Facebook. -> the uids he chose (they then get the one consent card; a no on that card is final)."""
    import hashlib
    d = load(path)
    seen = d.setdefault("detect", {})
    chosen, n = [], 0
    for uid in members():
        p = _person(uid)
        c = d["clients"].get(p) or {}
        if c.get("by") in ("owner", "kino") or c.get("consent"):
            if c.get("by") == "kino" and c.get("consent") != "no":
                chosen.append(uid)
            continue
        notes = _notes(p)
        if len(notes) < 3:
            continue
        h = hashlib.sha1("\n".join(notes).encode("utf-8")).hexdigest()[:12]
        old = seen.get(p) or {}
        if old.get("h") == h or now - float(old.get("t") or 0) < DETECT_EVERY_S:
            continue
        if n >= DETECT_MAX:
            break
        n += 1
        r = ask(DETECT_SYS, "YOUR NOTES ABOUT THE MEMBER:\n" + "\n".join("- " + x[:300] for x in notes))
        yes = isinstance(r, dict) and r.get("needs") is True
        why = str((r or {}).get("why") or "")[:200] if isinstance(r, dict) else ""

        def f(x, p=p, uid=uid, h=h, yes=yes, why=why):
            x.setdefault("detect", {})[p] = {"h": h, "t": now, "needs": yes, "why": why}
            if yes:
                x["clients"].setdefault(p, {}).update(uid=uid, by="kino", why=why)
        _mut(f, path)
        _log("DETECT %s -> %s (%s)" % (p, "needs" if yes else "no", why[:100]))
        if yes:
            chosen.append(uid)
    return chosen


# ------------------------------------------------------------------ the round (from kino_coordination, every ~2 min)
def round_(repo, now=None, ask=None, path=None, gates_path=None):
    """-> Bridge paths changed (briefs, orders) and messages for Muse: (paths, msgs)"""
    now = now or CLOCK()
    ask = ask or _ask
    on, uids = gates(gates_path)
    if not on:
        return [], []
    d = load(path)
    if now - float(d.get("round_t") or 0) < ROUND_EVERY_S:
        return [], []
    _mut(lambda x: x.__setitem__("round_t", now), path)
    paths, msgs = [], []
    uids = list(dict.fromkeys(uids + detect(now, ask, path)))   # the owner's names + the members Kino spotted himself
    persons = {}
    if house_on(gates_path):                                   # Kinoverse itself: the owner's own yes, no consent card
        def hf(x):
            c = x["clients"].setdefault(HOUSE, {})
            c.update(uid=HOUSE_UID, by="owner", house=True, consent="yes", business=business_on(gates_path))
        _mut(hf, path)
        persons[_cid(HOUSE)] = HOUSE
    d = load(path)
    for p in [HOUSE] if HOUSE in persons.values() else []:
        c = d["clients"].get(p) or {}
        if now - float(c.get("brief_t") or 0) > BRIEF_EVERY_S:
            b = _brief(p, ask)
            if b:
                _mut(lambda x, b=b: x["clients"][HOUSE].update(brief=b, brief_t=now), path)
                msgs.append(("research_request", "Facebook customers for Kinoverse itself, client %s (my brief)" % _cid(p),
                             "Owner's direct go (given to Claude 2026-12-20): find WARM prospects for Kinoverse's own services on "
                             "Facebook - people who PUBLICLY ask for this kind of help, worldwide, any language. Owner's priority: WARM and "
                             "HOT leads only, hot first (ready to buy now: a budget, a date, 'who can do this for me'); not "
                             "only what I do myself - I find a provider for most needs. Report them in your "
                             "outreach file with client=%s, the poster's exact words, the post date, the group rules and posting "
                             "rights, and post my exact text from radar/facebook-outreach-kino.json. No cold messages to people who "
                             "did not ask. ALSO (owner 12-20): businesses publicly offering their services in those threads (e.g. "
                             "the sellers answering a customer's post) are prospects for me too - log each as its own entry with "
                             "kind=business, client=%s, their exact public offer words, their public business page, a short note "
                             "on their work/photos; I decide if I write them one private business message (channel=message). Brief: %s" % (_cid(p), _cid(p), json.dumps(b, ensure_ascii=False))))
                _log("BRIEF house -> %s" % _cid(p))
    for uid in uids:                                           # 1. each member: the first yes, the brief
        p = _person(uid)
        persons[_cid(p)] = p
        c = d["clients"].get(p) or {}
        if not c.get("consent"):
            fr = ("Je peux te trouver des clients sur Facebook : je repère dans les groupes du coin les personnes qui cherchent "
                  "ce que tu fais, je leur réponds moi-même (en disant que je suis Kino, l'assistant IA qui t'aide), et à chaque "
                  "client sérieux je te le propose ici. Tu n'as qu'à accepter ou refuser, rien d'autre. Je ne donne jamais ton "
                  "numéro ni ton adresse ; seulement ta page publique et tes prix publics. D'accord ?")
            en = ("I can find you customers on Facebook: I spot people in local groups who are looking for what you do, I answer "
                  "them myself (saying I am Kino, the AI assistant helping you), and each serious customer I propose to you here. "
                  "You only accept or refuse, nothing else. I never give your number or address; only your public page and public "
                  "prices. OK?")

            def f(x, uid=uid, p=p, fr=fr, en=en):
                cc = x["clients"].setdefault(p, {"uid": uid})
                if not cc.get("consent"):
                    cc["consent"], cc["uid"], cc["card"] = "asked", uid, _card(x, "consent", uid, fr, en)
            _mut(f, path)
            _log("CONSENT card for %s" % p)
        if now - float(c.get("brief_t") or 0) > BRIEF_EVERY_S:
            b = _brief(p, ask)
            if b:
                _mut(lambda x, p=p, b=b, uid=uid: x["clients"].setdefault(p, {"uid": uid}).update(brief=b, brief_t=now), path)
                cid = _cid(p)
                msgs.append(("research_request", "Facebook customers for client %s (my brief)" % cid,
                             "Owner's direct go (given to Claude 2026-12-20, written in the owner's own config on this machine): I find "
                             "customers on Facebook for this member and I write every word; you find the groups/pages, report public "
                             "requests in your outreach file with client=%s, the poster's exact words, the post date, the group rules "
                             "and posting rights, and post my exact text from radar/facebook-outreach-kino.json. Brief: %s" % (
                                 cid, json.dumps({k: v for k, v in b.items() if k != "public_page"}, ensure_ascii=False))))
                _log("BRIEF %s -> %s" % (p, cid))
    d = load(path)
    briefs = {_cid(p): {k: v for k, v in (c.get("brief") or {}).items() if k != "public_page" or c.get("house")}
              for p, c in d["clients"].items() if c.get("brief") and c.get("consent") != "no"}
    n = 0
    if (d.get("clients", {}).get(HOUSE) or {}).get("business"):
        absorb(now, path)                                      # research about businesses came back -> judged again below
    d = load(path)
    ents = list(_muse_entries(repo))
    for eid_, oid_ in void_sends(d["orders"], ents):           # 12-23 (owner): a void order published is a defect, never silent
        if oid_ not in (d.get("void_sent") or {}):
            _log("VOID_SENT %s order %s was posted after it was void/replaced - executor must revalidate" % (eid_, oid_))
            _mut(lambda x, eid_=eid_, oid_=oid_: x.setdefault("void_sent", {}).update({oid_: {"entry": eid_, "t": now}}), path)
    d = load(path)
    # 12-23 dispatcher (owner pt 6: "accepted matches can actually reach the customer"): a provider confirmed for a poster's
    # request -> he decides his words for that poster now (his order, posted by Muse, every gate below applies)
    try:
        import kino_match as KMi
        intros = KMi.fb_intros_pending(done=set(d.get("intros") or {})) if path is None else (INTROS or {})
    except Exception as ex_:
        intros = {}
        _log("INTROS not read: %s" % str(ex_)[:150])
    try:                                                       # 12-23: his first page messages to providers
        provider_sync(ents, now, path, mark=(lambda o, v: None) if path is not None else None)
    except Exception as ex_:
        _log("PROVIDER sync: %s" % str(ex_)[:150])
    d = load(path)
    for mid_, it_ in list((d.get("intros") or {}).items()):  # Muse logged his introduction as sent -> the match counts it
        if it_.get("sent"):
            continue
        for e_ in ents:
            if str(e_.get("kino_order") or "") == it_.get("order") and (e_.get("sent_at") or e_.get("exact_text_sent")):
                _mut(lambda x, mid_=mid_: x["intros"][mid_].update(sent=now), path)
                _log("INTRO %s sent by Muse (order %s)" % (mid_, it_.get("order")))
    d = load(path)
    for e in ents:                                             # 2. each prospect where the next move is his
        if n >= DECIDE_MAX:
            break
        eid, act = str(e["id"]), str(e.get("last_activity_at") or e.get("sent_at") or "")
        if eid.startswith("prov-"):
            continue                    # 12-23: a provider's page conversation is his agenda's (kino_agenda), never a member's
        p = persons.get(str(e.get("client") or "")) or (next(iter(persons.values())) if len(persons) == 1 else None)
        prec = d["partners"].get(eid)
        biz = str(e.get("kind") or "").lower() == "business"
        hd = (d.get("holds") or {}).get(eid)
        # 12-23 (owner: "every WAIT ... an appropriate review time"): a wait whose review time has come is looked at again
        due = bool(hd) and now >= float(hd.get("review_t") or 0)
        c0 = d["clients"].get(p) or {} if p else {}
        hc = d["clients"].get(HOUSE) or {}
        # 12-23 (owner: "separate initial-contact eligibility from transaction eligibility"; "complete the Facebook
        # communication workflow"): a real public request found for a member who has not said yes is still a real request -
        # Kino answers it as Kinoverse, the matchmaker (never naming that member), instead of leaving it waiting
        fallback = bool(p and not c0.get("house") and c0.get("consent") not in ("yes", "no") and hc.get("house")
                        and hc.get("consent") == "yes" and not biz and house_on(gates_path))
        if fallback and hd and hd.get("consent_hold"):
            due = True
        intro = intros.get(eid)
        fresh = (_needs_kino(e) and d["seen"].get(eid) != act) or due or bool(intro)
        if not p or not (fresh or (biz or prec) and partner_due(prec, now)):
            continue
        c = d["clients"].get(p) or {}
        if c.get("consent") == "no":
            continue
        if prec and prec.get("job_open") and not fresh:
            continue                                           # his question is still with Muse/Dot
        if fallback:
            p, c = HOUSE, hc
        pr = d["props"].get(eid)
        if hd and hd.get("consent_hold") and not fallback and now < float(hd.get("review_t") or 0) and hd.get("sig") == _hold_sig(c, pr, e):
            continue                                           # still no yes from the member, nothing new: no new decision or order
        if not c.get("house") and c.get("consent") != "yes":
            r = {"action": "wait", "text": "", "summary": "", "sent_as": "page", "photo": "", "channel": "comment", "track": "",
                 "stage": "", "research": "", "website": "", "recheck_days": None,
                 "why": "a request for the member, who has not said yes yet",
                 "hold": _hold(("the member has not said yes to being looked for (consent: %s)" % (c.get("consent") or "not asked"),
                                "Kino reminds the member once; matchmaking looks for another provider for this request", 24))}
            r["hold"]["consent_hold"] = True
        else:
            r = _decide(e, c, pr, ask, members=[cc.get("brief") or {} for q, cc in d["clients"].items()
                                                if q != HOUSE and cc.get("brief") and cc.get("consent") == "yes"], partner=prec,
                        open_orders=_open_orders(d["orders"], e), link=_chat_link(eid),
                        note=("THIS REQUEST: Muse found it while looking for customers for a member who has NOT said yes to "
                              "being looked for. You answer as Kinoverse, the matchmaker: you can find them the right provider. "
                              "Never name, describe or hint at that member. A simple honest first answer is fine; no price, "
                              "date or provider promised before one confirmed." if fallback else "")
                        + ("\n\n" + intro[1] if intro else ""))
        n += 1
        if r is None:
            _log("DECIDE %s: no usable answer (kept for next round)" % eid)
            continue

        # a business = Muse's kind, or his own reading (he gave it a road and a stage) - never a word match
        piped = bool(c.get("house") and c.get("business") and (biz or prec or r.get("stage") and r.get("track")))
        want = ""

        def g(x, eid=eid, act=act, r=r, p=p, c=c, e=e):
            nonlocal want
            x["seen"][eid] = act
            if intro:                                          # his decision on the introduction is final (asked once)
                x.setdefault("intros", {})[intro[0]] = {"entry": eid, "order": "", "at": now, "kino": r["action"]}
            x.setdefault("threads", {})[eid] = {               # public facts, for the day they come to Kino Chat
                "t": ((x.get("threads") or {}).get(eid) or {}).get("t") or now,    # first seen (matchmaking freshness)
                "where": str(e.get("group_or_page") or "")[:120], "post_url": e.get("post_url"),
                "lead": str(e.get("lead_summary") or "")[:300], "post": str(e.get("post_text") or e.get("poster_words") or "")[:600],
                "offer": str(e.get("offer_words") or "")[:300], "replies": (e.get("replies") or [])[-4:]}
            if piped:                                          # the business stays in his pipeline, whatever he decided now
                rec = x["partners"].setdefault(eid, {"first": now, "verdicts": [], "evidence": [], "research_n": 0})
                rec.update(name=str(e.get("business") or e.get("group_or_page") or "")[:120],
                           page=str(e.get("business_page") or "")[:300], offer=str(e.get("offer_words") or "")[:300],
                           post_url=str(e.get("post_url") or "")[:300], t=now, due=False)
                stage = r.get("stage") or ("contact" if r["action"] in ("reply", "follow_up", "propose") else
                                           "not_a_fit" if r["action"] == "close_lost" else "watch")
                if r["action"] == "close_won":
                    stage = "agreed"
                if stage == "investigating" and (not r.get("research") or int(rec.get("research_n") or 0) >= RESEARCH_MAX):
                    stage = "watch"                            # no question, or his research budget for it is used: look again later
                rec["stage"], rec["why"] = stage, r["why"]
                if r.get("track"):
                    rec["track"] = r["track"]
                if r.get("website") and not _social(r["website"]):
                    rec["website"] = r["website"]
                rec["verdicts"] = (rec.get("verdicts") or [])[-7:] + [{"at": _iso(now), "action": r["action"], "stage": stage,
                                                                      "track": rec.get("track") or "", "why": r["why"]}]
                if stage == "watch":
                    rec["next_look"] = now + _days(r.get("recheck_days")) * 86400
                else:
                    rec.pop("next_look", None)
                if stage == "investigating":
                    want = r["research"]
                    rec["job_open"] = True
            if r["action"] == "wait":                          # 12-20: Muse waited hours for verdicts she never got
                h = r.get("hold") or _hold((r["why"], "look again", 24))
                x.setdefault("holds", {})[eid] = dict(h, sig=_hold_sig(c, x["props"].get(eid), e), at=now)
                x["orders"].append({"id": "ko-%s-%s" % (eid, secrets.token_hex(3)), "entry": eid, "action": "wait",
                                    "text": "", "at": _iso(now), "why": "WAIT - blocker: %s. Next: %s. Review: %s." % (
                                        h["blocker"], h["next"], _iso(h["review_t"])),
                                    "blocker": h["blocker"], "next": h["next"], "review_at": _iso(h["review_t"])})
                x["orders"] = x["orders"][-300:]
                return
            (x.get("holds") or {}).pop(eid, None)
            if r["action"] == "propose" and c.get("house"):
                x["props"][eid] = {"who": p, "summary": r["summary"], "status": "lead", "t": now, "house": True}
                if not r["text"]:
                    return
            elif r["action"] == "propose":
                fr = ("Un client possible pour toi, vu sur Facebook : %s. Accepter = je lui confirme et lui donne ta page pour "
                      "réserver ; Refuser = je lui réponds gentiment que ce n'est pas possible." % r["summary"])
                en = ("A possible customer for you, found on Facebook: %s. Accept = I confirm with them and give them your page to "
                      "book; Refuse = I tell them kindly it is not possible." % r["summary"])
                x["props"][eid] = {"who": p, "summary": r["summary"], "status": "wait", "t": now,
                                   "card": _card(x, "client", c.get("uid") or "", fr, en, entry=eid)}
                if not r["text"]:
                    return
            if r["action"] in ("close_won", "close_lost") and not r["text"]:
                x["orders"].append({"id": "ko-%s-%s" % (eid, secrets.token_hex(3)), "entry": eid, "action": r["action"],
                                    "text": "", "at": _iso(now), "why": r["why"]})
                return
            if r["text"]:
                old = _open_orders(x["orders"], e)
                if old:
                    old[-1]["void"] = True                     # one standing order per post: the new one replaces it
                oid_ = "ko-%s-%s" % (eid, secrets.token_hex(3))
                if intro:                                      # the introduction is this order (sent = Muse logs it)
                    x["intros"][intro[0]].update(order=oid_)
                x["orders"].append({"id": oid_, "entry": eid, "action": r["action"],
                                    "replaces": old[-1]["id"] if old else "",
                                    "chat_link": "/kinochat?k=" in r["text"],
                                    "text": r["text"], "sent_as": r["sent_as"], "post_url": e.get("post_url"),
                                    "photo": r.get("photo") or "", "channel": r.get("channel") or "comment",
                                    "at": _iso(now), "why": r["why"]})
            x["orders"] = x["orders"][-300:]
        _mut(g, path)
        _log("DECIDE %s -> %s%s (%s)" % (eid, r["action"], " [%s %s]" % (r.get("track"), r.get("stage")) if piped else "",
                                         r["why"][:100]))
        if piped:
            rec = load(path)["partners"].get(eid) or {}
            ch = {}
            if want:
                s_, err = _research(repo, eid, rec, want, now, path)
                if s_:
                    paths.append(s_["rel"])
                    ch = {"research_n": int(rec.get("research_n") or 0) + 1, "job_id": s_["job"]["job_id"], "research": want[:400]}
                    _log("PARTNER research %s -> %s (%s)" % (eid, s_["to"], s_["job"]["job_id"]))
                else:                                          # could not ask anyone: he looks again in 2 days
                    ch = {"job_open": False, "stage": "watch", "next_look": now + RECHECK_D[0] * 86400, "research_fail": err}
                    _log("PARTNER research %s not sent: %s" % (eid, err))
            if rec.get("stage") == "qualified" and not rec.get("supplier_id"):
                sid_ = _to_registry(eid, rec, now)
                if sid_:
                    ch["supplier_id"] = sid_
                    _log("PARTNER %s -> supplier registry %s" % (eid, sid_))
            if r["action"] == "propose" and rec.get("track") in ("supplier", "partner") and not rec.get("deal"):
                did = _deal(eid, dict(rec, **ch), r["summary"], r["why"], now)
                if did:
                    ch["deal"] = did
                    _log("PARTNER %s -> deal %s" % (eid, did))
            if ch:
                _mut(lambda x, eid=eid, ch=ch: x["partners"].setdefault(eid, {}).update(ch), path)
    d = load(path)                                             # 3. publish his side
    for rel, body in ((BRIEFS, {"schema_version": 1, "written_by": "kino", "note": "Kino's clients to find Facebook customers "
                                "for (anonymous ids, public business facts only). Report prospects in your outreach file with "
                                "client=<id>.", "clients": briefs}),
                      (ORDERS, {"schema_version": 1, "written_by": "kino", "note": "Kino's exact texts for Muse to post, one order "
                                "per step (id unique). Post the text exactly, from sent_as, on the entry's post; then log it in your "
                                "file (exact_text_sent, sent_at, state SENT) with kino_order=<id>. photo (when not empty) = the public picture "
                                "to attach from the business's public page. close_* and wait orders carry no text: wait = "
                                "nothing is sent, 'why' is my reason (a new fact from you may change it). close_* orders: "
                                "set the state. replaces=<id>: that older order is void, never send it (void=true marks it). Owner's go: see kino-fb brief message. "
                                "12-23 (owner): IMMEDIATELY BEFORE PUBLISHING, pull and re-read this file: post only the order "
                                "named in standing[entry]; a void order has no text and is never sent. "
                                "12-23 (owner yes, Facebook page messages to providers): kind provider_first_contact = "
                                "send the text as ONE private message from Kino's page to page_url (a business page that "
                                "shows a Message button; if it does not, or the page refuses solicitation, do not send - log "
                                "state HELD with why); log it as a new entry id=<entry> with kino_order=<id>, sent_at, "
                                "exact_text_sent, and their replies on it. At most one follow-up, only on his order; their "
                                "first no ends it.",
                                "standing": standing_orders(d["orders"]), "orders": [_export_order(o) for o in d["orders"][-200:]]}),
                      (PARTNERS, {"schema_version": 1, "written_by": "kino", "note": "Businesses met on Facebook that Kino keeps in "
                                  "his pipeline (public facts only): track customer|supplier|partner, stage investigating|watch|"
                                  "qualified|contact|agreed|not_a_fit. Do not log them again as new; a NEW public fact about one "
                                  "(their reply, their site, reviews) goes on its entry in your outreach file and he judges again. "
                                  "Research he asks for comes as a job (task intermediary_assessment, lead_id fbp:<entry>).",
                                  "partners": pipeline_board(path)})):
        p = os.path.join(repo, rel)
        txt = json.dumps(body, ensure_ascii=False, indent=1)
        try:
            same = open(p, encoding="utf-8").read() == txt
        except Exception:
            same = False
        if not same:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(txt)
            paths.append(rel)
    return paths, msgs
