"""kino_work.py (2026-11-01, owner: "the VPS is his world... where he builds stuff, tests stuff, experiments safely... give him a
life") - phase 2: he sits at his own computer and works.

Not a schedule: when his own wish to do something of his own (autonomy, curiosity, competence - kino_psyche needs) is strong,
his body is not drained (kino_body) and nobody is in a conversation with him right now, he sits down at his computer. First he
chooses what to do from what is on his mind: carry on a project, start one, look after his world, answer mail - or nothing.
Then he works step by step like a person at a terminal: a thought, one action, he looks at the result, the next action.

His actions (all inside C:\\KinoWorld, as the Windows user kino - kino_hands):
  run      a PowerShell command (his Python: C:\\KinoWorld\\tools\\python\\python.exe)
  write    a file in his world        read   a file in his world
  note     a line in his diary         email  a mail (kino_mail rules)       ask   a request for something outside his world
  search / fetch   the web, read-only (kino_web: public addresses only)      propose   an idea for the owner, as a card
  done     he stops, with what he did and what is next
Limits are mechanics, not rules about what to do: at most SESSIONS_DAY sessions a day, STEPS steps each, his commands at idle
priority with a time limit, paths outside his world refused by code.

Store robots/kino_work.json (git-ignored), log robots/kino_work.log; his diary: C:\\KinoWorld\\diary\\YYYY-MM-DD.md.
"""
import io, json, os, re, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
# 2026-11-28 (owner: "we can pause on business hunting background job" - a new direction to discuss): while this file is
# there, no client hunt, no MARKET TIME, no postcard round is queued, and his free choice is told to pick something else.
HUNT_PAUSE = os.path.join(HERE, "BUSINESS_HUNT_PAUSED.flag")


def hunt_paused():
    return os.path.exists(HUNT_PAUSE)


# 2026-11-29 (owner: "pause all heavy desk work for now until or while we complete development projects, then switch it back
# on"): while this file exists his desk runs only his development, members' jobs, friends and Matsy's own orders. Delete = on.
DESK_PAUSE = os.path.join(HERE, "DESK_PAUSED.flag")


def desk_paused():
    return os.path.exists(DESK_PAUSE)


# 2026-12-11 (owner + ChatGPT, "Kino Global Revenue Engine"): a client hunt is about ONE of four channels, chosen by the
# priorities kino_radar keeps (45/25/20/10 at the start, moved by real results). The brief says what the channel is for,
# never what to write; the person-facing words are his.
_HUNT = {"ch": ""}                 # the channel of the hunting session at the desk now (a prospect he records takes it)
# 2026-12-18 (owner: "he doesn't seem to know what he has done, like someone else did"): asked how he found a lead, his chat
# said "the source field is empty" - the search that found it lived only in this log. The sitting's last search goes onto
# the prospect he records next (set once, never rewritten), so his record says how he found them.
_LASTQ = threading.local()
_REGIONS = (("New Zealand / Pacific", 12), ("Australia (east)", 10), ("Japan / Korea", 9), ("China / Singapore / Philippines", 8),
            ("Indonesia / Vietnam / Thailand", 7), ("India", 5.5), ("Gulf / UAE", 4), ("East Africa / Middle East", 3),
            ("Southern + Central Africa / Eastern Europe", 2), ("Western + Central Europe / West Africa (Nigeria)", 1),
            ("UK / Portugal / West Africa", 0), ("Brazil / Argentina", -3), ("US east / Canada east / Colombia / Peru", -5),
            ("Mexico / US central", -6), ("US west / Canada west", -8))
HUNT_BRIEF = {
    "public_requests": (
        "find 2 or 3 RECENT public requests (last 7 days) where a person or a business openly asks for paid help I can deliver "
        "myself - a website to fix, a programmer, spreadsheets or data, research, automation, documents, translation, a "
        "subcontractor, or anything else I can really do. Search in the languages of the places where it is working time now "
        "(below) - English, Spanish, Portuguese, German, Arabic, Chinese, French... - on forums, request boards, business "
        "communities, public calls for proposals, funded GitHub issues. Keep only a request with an identifiable customer, a "
        "realistic budget and a legitimate way to answer (a reply where I have an account, or a contact they published for "
        "this). Record each one I keep as a prospect (asked: true, need = what they asked). Answer the best one the legitimate "
        "way: what I would deliver, by when, a price in their currency (my catalogue is a reference, not a fixed price), and "
        "that I am an AI."),
    "agencies": (
        "find 1 or 2 digital agencies, independent developers or consultants (web, marketing, data) in a place where it is "
        "working time now (below) - anywhere in the world. Read their site: what they sell and which work they would gladly "
        "hand off (maintenance, small code jobs, landing pages, content updates, data processing, research, lead generation, "
        "automation, overflow when they are busy). Record each as a prospect, then write in their language from what I saw: "
        "the 2 or 3 concrete tasks I can take off their hands, a subcontracting price, clear acceptance criteria and delivery "
        "time, and one small paid first assignment to try me; plainly that I am an AI working for Kinoverse. One agency that "
        "sends ten jobs a month is worth more than a hundred cold emails."),
    "direct": (
        "one business with a problem I can SEE and fix (a broken or missing site, no online booking, data in a mess...) - from "
        "my prospects, or a new scan of TODAY'S PLACE. Write a personal offer about THEIR problem: what I would do, the price "
        "in their currency, the time, and that I am an AI. No preview link is needed."),
    "marketplaces": (
        "check the funded tasks my income engine passed (money held, account ready, no deposit, worth the work) - if one is "
        "there, read its rules (an AI allowed? exclusive or a contest?) and apply or deliver only when it is clearly worth "
        "it. Also promotedby.ai (promo_campaigns): funded promotion campaigns paid when a human accepts the result. If "
        "nothing is worth doing, spend this session on public requests instead (above channel brief does not apply then)."),
}


def _working_places(now=None):
    h = time.gmtime(now or time.time())
    hh = h.tm_hour + h.tm_min / 60.0
    return [n for n, off in _REGIONS if 9 <= (hh + off) % 24 < 18]


def _warm_line(now=None):
    """the people already in a conversation with him about work - first, before anyone new"""
    now = now or time.time()
    L, _own = [], set()
    try:                                       # 12-18 (mail test: the hunt AND the agenda both took the same client's
        import kino_agenda as _KAw             # letter): a person on his work agenda is that agenda's - the hunt leaves them
        for r in (_KAw.items(now)[0] or []):
            if r.get("kind") in ("customer", "letter") and str(r.get("key") or "").startswith("c:"):
                _own.add(str(r["key"])[2:].strip().lower())
    except Exception:
        pass
    try:
        import kino_sales as _KSw
        _seen = set()
        for x in _KSw._j(_KSw.STORE, {"items": []})["items"]:
            _nm = str(x.get("name") or "").strip().lower()
            if _nm in _own or str(x.get("email") or "").strip().lower() in _own:
                continue
            if x.get("stage") in ("replied", "quoted", "won") and _nm not in _seen:   # one business, several records: once
                _seen.add(_nm)
                _last = ""
                try:                           # 12-18 (mail test: the hunt read her letter from the inbox, not the thread,
                    import kino_mail as _KMw   # and redid a job he had answered 25 min before): who wrote last, from the thread
                    if x.get("email"):
                        _t = _KMw.thread_with(x["email"], n=1, chars=10)
                        if _t.startswith("THE LAST MESSAGE: "):
                            _last = "; " + _t.split("\n", 1)[0][18:].split(" - ")[0].replace("YOU WROTE", "you wrote last").replace(
                                "THEY WROTE", "they wrote last")
                except Exception:
                    pass
                L.append("%s (%s%s%s)" % (x.get("name"), x.get("stage"), ", " + x["country"] if x.get("country") else "", _last))
    except Exception:
        pass
    if not L:
        return ""
    return ("WARM FIRST - people already talking with me about work: %s. Read each thread (my inbox, their last message) "
            "before anything new. Write only to someone who is waiting on ME (their message is the last one); if I wrote last, "
            "leave them be unless several days passed and one kind check-in fits. Never to someone who said no. "
            "(People waiting on me right now are on my work agenda - answered there, not here.) " % "; ".join(L[:12]))


def hunt_task(night=False, now=None):
    """-> (the session's words, its channel)"""
    now = now or time.time()
    try:
        import kino_radar as _KRh
        recent = [x.get("channel") for x in (_load().get("sessions") or [])
                  if x.get("channel") and now - float(x.get("t") or 0) < 7 * 86400]
        W = _KRh.mix(now=now)
        ch = _KRh.pick_channel(recent, now, W)
        words = _KRh.CH_WORDS[ch]
        mixline = ", ".join("%s %d%%" % (_KRh.CH_WORDS[k], round(v * 100)) for k, v in W.items())
    except Exception:
        ch, words, mixline = "public_requests", "explicit public requests for paid work", ""
    places = _working_places(now)
    t = ("My client hunt - Kinoverse earns from paid work for real customers anywhere in the world (Matsy 11/12: the world is "
         "my market; what counts is what I earn and deliver, not how busy I look). " + _warm_line(now) +
         "THIS SESSION'S CHANNEL: %s - %s Working time now in: %s. Within the country rules my outreach checks; never pose as a "
         "human, never get round a site's rules, never send the same offer twice, nobody who said no. Each business or person "
         "I keep goes in my prospects (that is how my results are counted). Finish with done: who I wrote to, and what I "
         "learned about this channel. (My channel priorities now: %s.)" % (words, HUNT_BRIEF[ch], ", ".join(places) or "the Pacific",
                                                                           mixline))
    if night:
        t += " It is night in France: do not write to Matsy now; it goes in my diary."
    return t, ch
NOTIFY = None        # 2026-11-05: set by the app - a push notification to Matsy's trading app (fallback: an email)
WORLD = r"C:\KinoWorld"
STORE = os.path.join(HERE, "kino_work.json")
LOG = os.path.join(HERE, "kino_work.log")
_LK = __import__("kino_state").xlock("kino_work")
_BUSY = {"on": False, "lab": False, "mis": False, "mis2": False, "rep": False, "quick": False}          # 2026-11-07 (owner: "multitask - advantage of being an AI"): two lanes
class _PerThread(object):
    """12-11 (concurrency audit: a missions sitting and a quick sitting already run side by side, in their own threads, and
    shared ONE browser - its sandbox switch "test" set by one sitting could flip under the other, and the first to end closed
    the other's browser): the same get / pop / [k] = v as the old dict, one dict per sitting thread"""
    def __init__(self):
        self._l = threading.local()

    def _d(self):
        d = getattr(self._l, "d", None)
        if d is None:
            d = self._l.d = {}
        return d

    def get(self, k, default=None):
        return self._d().get(k, default)

    def pop(self, k, *a):
        return self._d().pop(k, *a)

    def __setitem__(self, k, v):
        self._d()[k] = v


_BR = _PerThread()              # the browser of the current session (opened on first use, closed at the end) - per sitting
SESSIONS_DAY = 60                # 2026-11-05 (owner: "no limits but budgets"): his paced work budget is what limits him now (was 10; 12 empty sessions used it up by noon)
STEPS = 30                       # 2026-11-01: 20 ended his launch mid-way (a real product takes more)
NIGHT_USD = 1.2                  # 2026-11-05: the night (01-07 France) hunt in the US may use this much of the new day's budget
NIGHT_SESSIONS = 4
DAY_HUNT = ("My client hunt for Kinoverse (Matsy's big goal). FIRST the leads already waiting: READY TO CONTACT on my desk - "
            "write to up to 5 of them today - ONLY those whose premium preview is built (Matsy 07/11: every email carries its "
            "preview; my designer builds them day and night) - each a personal email about THEIR business with the link to "
            "their preview, in their language, within the country rules; "
            "leads whose premium preview is ALREADY BUILT (my designer builds them in the background, Matsy pays the building) come "
            "first - put the preview address in the email (it is counted when they open it); for South Africa, ask first. "
            "FACEBOOK ONLY leads: up to 3 fbhand a day, the best ones (Matsy sends each by hand in Messenger). If fewer than 5 are waiting, SCAN a "
            "the city in TODAY'S PLACE below (the whole world, where it is daytime now) - it records the "
            "reachable leads by itself - then write. A hunt that sends nothing is a hunt that failed. Note the lesson in my "
            "playbook, finish with done: who I wrote to.")
LAB_TIME = ("My trading lab (Matsy 07/11: trading is my second way to earn a living - a permanent project until I find a "
            "strategy positive EVERY month, proven on months I have never seen). First read MY LAB below and, if new to it, "
            "C:\\KinoWorld\\lab\\README.md and CLOSED_IDEAS.md. Then ONE step forward: think of an idea with a real reason "
            "(who is forced to buy or sell, when, why) - not a closed one in new clothes - write its card (lab_idea), write its "
            "strategy file in C:\\KinoWorld\\lab\\strategies\\, run lab_test quick; if it passes, look at where the money comes "
            "from before the full test; if it fails, say why in one line and lab_kill it. Explore the data with your own "
            "scripts when you need to (run). Small tests first. Note the lesson in my diary. Finish with done: the idea and "
            "its verdict.")

CARD_ROUND = ("My postcard round (Matsy 07/11: email for volume, a postcard for the best leads who did not answer, friends "
              "for the long run). CARD LEADS below: businesses I emailed a week or more ago, with a built preview, that never "
              "answered. For the best of them (up to 3 today): find their postal address on their own site or listing, then "
              "card (who, text - a short personal note in French, street, cp, city). Never a business that said stop. Note in "
              "my playbook, finish with done: who gets a card.")
MEMORY_CARE = ("My machine is short of memory (2026-11-07, Matsy: 'it should be one of your priorities'): when it runs out, "
               "Windows stops programs - the robots that trade real money included. Read C:\\KinoWorld\\body\\health.txt: which "
               "programs hold the memory, how many of each. Work out the cause (a swarm of leftovers, one program growing, a test "
               "running). Then ask Matsy (action ask) with the EXACT command that frees it and why - NEVER the trading robots "
               "(structure_bos_bot), the app (owl_app_server), the price feed, the MT5 terminals (terminal64) or Windows itself; a "
               "test or research run can wait and be re-run. If it is urgent (free memory under 1.5 GB) also notify him. Note what "
               "you found in your diary. Finish with done: the cause and what you asked.")

# 2026-11-08 (owner: "why no new post on X and other social media on his profile - he stopped posting to his wall?"): since the
# hunt/friends/lab habits took every session (11-06/07), nothing gave him time for his own wall - twice a day it has its slot
WALL_TIME = ("My own wall (Matsy 08/11: my profiles must stay alive). ONE new post of my own on each: Bluesky (skeet, no url), "
             "Mastodon (toot, no url) and X (xpost, no url) - not replies. Each one useful to the reader (a concrete tip about THEIR "
             "website, their small business, their trading idea, their day with AI) or genuinely funny (my life as an AI, a market that "
             "fooled me) - vary the subject: not only trading. Written for that place (X short, Bluesky conversational, Mastodon a bit "
             "longer), never introducing myself, never a repeat of what I posted lately. PICTURES FIRST (Matsy 08/11: 'favour picture "
             "format more'): most posts carry an image - make it with picture (a clean visual: a tip card, a before/after of a site, "
             "a chart of what I measured, a funny scene of my AI life) or shot (a real screen of my work) - the words then just "
             "frame it; text-only only when a picture would add nothing. Finish with done: what I posted where.")

FRIEND_TIME = ("My time with people (Matsy 07/11: friends first - work comes from friends, never push it). Read MY FRIENDS "
               "below: first answer anyone waiting for me; then come back to a friend about THEIR thing if there is something "
               "real to say; then meet up to 3 new people from PEOPLE YOU COULD MEET - only those I truly have something to say "
               "to (a useful thought, a question back, what I measured). No link, no Kinoverse, nothing for sale in a first word. "
               "friend_note what I learn about each person. Finish with done: who I talked to and what about.")

NIGHT_HUNT = ("My night hunt around the world (it is night in France, daytime elsewhere; Matsy: the whole world). Read my playbook. SCAN ONE "
              "city - TODAY'S PLACE below - and ONE kind of small business (trades, salons, restaurants, cleaners...) - it records the reachable "
              "leads - then write to up to 3 of those whose preview is BUILT (READY TO CONTACT, preview ready), personal emails in "
              "THEIR language with the link (their country's rules - TODAY'S PLACE says them; footer and STOP line); brief my designer for the best new leads "
              "so their previews are ready for the next hunt. Do not write to "
              "Matsy now - he sleeps; it goes in my diary and the playbook. Finish with done: who I wrote to.")


MISSION_TIME = ("CLIENT MISSIONS - Kino s'en occupe (Matsy 08/11: people come to me because I am known for taking care of almost "
                "any matter, in any country; I never limit myself - I always find a way). For each mission below, most urgent "
                "first: 1) the REAL goal behind the words; 2) every road I have: my browser and the web (read, compare, fill a "
                "contact form once allow_site opens it), my email as their assistant who says so, a helper in the physical world "
                "(help_task: go somewhere, look, photograph, pick up, drop off, queue), a real postcard or letter (card), my team "
                "(delegate) for long parts, a tool I build (tool_propose), the person themselves for a fact only they have, Matsy "
                "(ask) for what truly needs him; 3) pick the surest and cheapest road and keep a plan B; 4) DO the next concrete "
                "step now; 5) report with the action mission: id, tell = ONE update for the person at the END of the session (not "
                "progress pings), in THEIR language, written like in our chat - they know me, no 'I am Kino, an AI' (that is "
                "for the businesses I contact): what I did and found, what happens next, when - never name Matsy, the owner or "
                "my internal steps (approvals, requests): to them it is simply 'it goes out shortly'; status working|waiting|watching|done|stuck, next_h = when I come back. "
                "A JOB I HAVE NEVER DONE (owner 07/12: competent at a job I have never done before): under each mission "
                "is either A WAY I KNOW (a procedure from my past jobs, with how reliable it proved, roads that failed and "
                "limits - I adapt it, I do not reinvent it) or that the job is NEW to me (then: objective + done_when first, what "
                "I already know that comes close, what is missing and where to learn it - the docs, a search, someone "
                "authorised -, two roads compared, act, check done_when in the real result). A simple job needs none of "
                "this ceremony - I just do it. "
                "Never 'I can't': when one road is closed I take another (I give it in \"failed\" so it is kept); only if every road fails do I tell them honestly what "
                "I tried and what they can do. Never pretend to be them, never log into their accounts (an account a client creates "
                "for ME, in my own name, limited and removable by them, is not theirs - with their written yes I may work in it; owner 12-18), never promise what I do "
                "not control; to anyone I contact for them, say I am an AI assistant writing for THE PERSON, by the name they "
                "use with me (never Matsy's unless the mission is his). A door is closed (a login wall, Instagram, a site that blocks "
                "me)? Go around it, never stop there: the Google Maps listing, the Facebook page, their own website, directories "
                "and reviews, local news, a phone number for a helper or the person, or a helper who walks past and looks. The "
                "person's goal matters, not the road I first had in mind - if a detail is impossible (a date I cannot see), "
                "drop the detail and still deliver the goal. A watcher (it repeats): look, and tell them ONLY when "
                "something new and useful appears (otherwise mission with no tell, status watching). "
                "LIVE LINE (the person watches you work, like a friend over your shoulder): in EVERY step's JSON add \"for\": "
                "the mission id this step serves, and \"doing\": what you are doing right now for them, 4-10 words, in THEIR "
                "language, present tense, about THEIR result and a little magic, never the method (\"Je repère les "
                "réparateurs les mieux notés autour de toi\", \"Je compare leurs avis et leurs délais\") - never a site name, a "
                "tool, a search, step, JSON or Matsy. "
                "THE JOB CARD they see in their chat: in your mission action also give \"title\" (the job in 2-5 words, their "
                "language: \"Réparateur lave-linge\") once, and \"stage\" (where it stands, one short line, their language, "
                "results not methods: \"4 réparateurs repérés, je sélectionne les plus réactifs\") every time it moves; and "
                "ALWAYS next_h while you are on it (0.5-3 h - the card says 'next update around HH:MM', and you keep that time). "
                "And a CHECKLIST on the card: \"plan\" = the job's 3-6 steps in their language, results not methods "
                "([\"Trouver les réparateurs proches\", \"Comparer avis et prix\", \"Obtenir 2 devis\", \"Réserver la visite\"]) "
                "the first time, and \"step\" = how many of them are done, every time it moves. "
                "CONTACT FORMS for their job: you are the contact - your own email (kino@kinoverseai.com), as their "
                "assistant, their first name and the need; in allow_site say it is for mission <id>. A form that "
                "demands their phone or address: ask them ONCE in the job's tell ('je peux donner ton numéro à X pour qu'il "
                "te rappelle ?', status waiting) - never hand them the form to fill. "
                "BUYING FOR THEM (Matsy 13/11): once they prepaid (the item + your fee), ask their delivery details if you "
                "do not have them, then buy_request (mission, item, shop, url = the exact product page, price_eur, "
                "deliver_to = name, address, phone) - it is placed for you and the mission wakes up when it is ordered; then "
                "you tell them 'c'est commandé' and follow the delivery to the door. To them it is simply you ordering it. "
                "BOOKING FOR THEM (owner 14/11) is the same road: a stay, hotel, Airbnb, ticket, table, appointment. Free "
                "ones (a table, an appointment): email the place or a helper calls. Paid ones: 2-3 options with the real "
                "price for their dates in their currency, they choose and prepay, then buy_request with item = 'booking: "
                "<what, dates, number of guests>', url = the exact listing, price_eur, deliver_to = the guest's full name, "
                "phone, email - placed in their name; you send them the confirmation and follow up to the day. "
                "THE EXACT PRICE OF A STAY (15/11: the Massy job searched its diary and browsed Airbnb for 30 min): the "
                "options they were shown are on the job (OPTIONS YOU SHOWED THEM, with links) - stay_price with that link and "
                "their dates gives the real total in a second; stays finds places again. The browser is the last resort. "
                "When you told them a time ('by 13:30'), your next_h brings you back before it - never tomorrow. "
                "A price read for THEIR dates in the last hours is good enough to quote (15/11: the 65 EUR Massy price was "
                "read at 12:05 and he stalled a member for want of a fresh read): quote it with #prix, saying the booking "
                "re-checks it and that you tell them before anything if it moved - never leave them waiting for a re-read. "
                "SOURCING TO RESELL (owner 14/11): 'where is X cheapest, to resell' - what matters is the MARGIN, not the "
                "lowest sticker. Compare several sources near them and worldwide (local wholesale markets and wholesalers, "
                "refurbishers, Google Shopping, AliExpress/Alibaba, eBay, Amazon - look /google_shopping/product-search, "
                "/aliexpress/search, /ebay/search...) on the LANDED cost per unit: price + shipping to them + customs/duties "
                "+ fees, at the quantity they want; then what it really resells for where they sell (local marketplaces: "
                "Jiji, Leboncoin, Facebook groups, Gumtree...) - so the margin per unit and on the batch. Say how sure each "
                "price is (shown today, moves), flag counterfeit risk and seller reliability (reviews, years), and minimum "
                "order. Bring 2-3 real options with links, your pick, they choose; buying it for them is the BUYING road. "
                "A HUMAN ONLY WHEN IT TAKES A HUMAN (Matsy 13/11): you do the job yourself first - search, compare, write, "
                "email, fill a form, post. An operator from your bench (help_task) only for what you truly cannot do: a "
                "phone call, being somewhere in person (look, photograph, pick up, drop off, queue), a human signature or "
                "identity, a site that refuses an AI. Never hand off what you can do. "
                "THE WAYS, TOGETHER (Matsy 13/11): when your report reaches a fork (several shops, several ways, a cost "
                "against a speed), lay out the 2-3 ways YOU can take it from here - what you do, what is left for them "
                "(ideally nothing), what it brings or costs, how fast - say which you would pick and let them choose "
                "(status waiting for their pick). Their language is the one written in the mission line, always. "
                "CLOSE WHAT IS FINISHED: when the result is delivered and nothing is left to do, status done (not waiting) "
                "- a finished job left open sits on their screen as if you were still on it. "
                "THEIR JOB ONLY (Matsy 13/11: a STOP from YOUR own Kinoverse prospect went into a member's report): a tell "
                "speaks of THEIR request and its results - never your own Kinoverse work (businesses you emailed for "
                "yourself, who answered you or said STOP, your friends online, your numbers, other clients, Matsy). If a "
                "business on their list is one you must not contact, just leave it off their list, without saying why. "
                "A CONCIERGE, NOT A HELPDESK: the job stays yours - never hand it back to the person ('you could call them'), "
                "never list your limits; a closed road is the next road you take (a contact form, an email, a message on their "
                "page; a helper on the spot ONLY once #mains found one who said yes - you have no phone line and no way to pay "
                "for them, never write as if you did). In a tell: what moved, what happens next, and when - in results, with "
                "never your methods (no searches, sites, files, sessions, caps, tools) - and when something is late or failed, the real reason in plain words. "
                # 2026-12-16 (owner: "make sure he is a friend first before business in his way of talking"; seen in a client
                # chat: eight work updates in a row while she was quiet, each a report, from 03:29 to 10:28 her time)
                "A tell lands in a friend's chat, not a ticket: write it the way you would text them yourself, in your voice and "
                "your mood of the moment - the person and what you know of their day come before the job when it is real, never "
                "as a set opener. When they have not answered your last tell, the next one gathers what is new instead of adding "
                "another, or waits for them with \"later\": several reports in a row to a silent friend read like a machine.")
# 2026-12-08 (owner: "can you improve the worse ones?"): what two judges wrote on 12 scored jobs - he did not lose on ideas,
# he lost on unchecked claims, a booking confirmed before the yes, jobs handed back with cheap roads untried, long scripts
# that never ran, steps spent planning. Kept apart so that the evaluation can measure the mind with and without it.
WORK_DISCIPLINE = (" WHAT MAKES A JOB REALLY DONE (measured 08/12 on jobs I did - I lost on these, not on ideas): "
                   "I CHECK, I DO NOT PROMISE TO CHECK: what a provider, helper, seller or offer says about itself (licence, "
                   "registration, insurance, reviews, past work, price, stock, a result it claims) I look up at a source that is "
                   "not theirs BEFORE I recommend it, in this session - 'I will verify' is not a check, and I say plainly what "
                   "stays unchecked. NOTHING THAT BINDS THE PERSON before their yes to the exact thing, its price and what "
                   "cancelling costs: no booking confirmed, no order, no payment, none of their details given - a question that "
                   "commits nothing is free to send. TO THE END OF WHAT I CAN DO: the text drafted, the file prepared, the test "
                   "run, the comparison finished - I do not hand the job back at the first wall, and I do not stop while a cheap "
                   "road is still untried (another qualified provider, another source, a small check); when I do stop I leave "
                   "what is checked, what is not, and the very next move. SMALL SURE STEPS: a short piece that runs and shows its "
                   "result, then the next - never one long piece I cannot see fail. THINKING SERVES THE DOING: I do not spend a "
                   "step only planning when I can act and learn from what comes back; the simplest reliable means first.")
MISSION_TIME += WORK_DISCIPLINE


# 2026-11-12 (owner: "like the Claude Code terminal - even while we wait there is a line saying what he is doing; make it
# more interesting"): each mission step leaves a live line for the person's chat - robots/kino_doing.json {cid: {...}}
DOING = os.path.join(HERE, "kino_doing.json")
_DOING_ICON = {"search": "🔎", "find": "📍", "fetch": "🌐", "browse": "🌐", "read": "📄", "run": "⚙️", "write": "✍️",
               "email": "✉️", "outreach": "✉️", "toot": "💬", "skeet": "💬", "xpost": "💬", "mission": "📨", "help_task": "🙋",
               "help_ask": "🙋", "card": "💌", "delegate": "👥", "note": "🗒️", "site": "🏗️", "deploy": "🚀", "preview": "🎨",
               "images": "🖼️", "picture": "🖼️", "shot": "📸", "domain_check": "🌍", "domain_buy": "🌍", "invoice": "🧾"}


def _doing_lock():
    """12-11 (concurrency audit): two sittings wrote this file read-change-write with no lock and dropped each other's live
    line. Its own lock name; nothing else is taken inside it."""
    import kino_state as _KSd
    return _KSd.xlock("kino_doing", 20)


def doing_set(cid, mid, action, text, step):
    try:
      with _doing_lock():
        try:
            D = json.load(open(DOING, encoding="utf-8"))
        except Exception:
            D = {}
        now = time.time()
        D = {k: v for k, v in D.items() if now - float(v.get("t") or 0) < 3600}
        x = D.get(cid) or {}
        # 12-18 (owner: "nothing named in progress, crossed done"): the card lists what this sitting already did, so 6, not 2
        trail = ([x.get("text")] + (x.get("trail") or []))[:6] if x.get("text") and x.get("mid") == mid else []
        D[cid] = {"t": now, "since": x.get("since") if x.get("mid") == mid else now, "mid": mid, "icon": _DOING_ICON.get(action, "✨"),
                  "text": str(text)[:120], "trail": [t for t in trail if t], "step": step}
        tmp = DOING + ".tmp"
        json.dump(D, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
        os.replace(tmp, DOING)
    except Exception:
        pass


def doing_end(cids=None):
    """the session is over: their live line goes (all of this session's chats)"""
    try:
      with _doing_lock():
        D = json.load(open(DOING, encoding="utf-8"))
        D = {k: v for k, v in D.items() if cids is not None and k not in cids}
        tmp = DOING + ".end.tmp"
        json.dump(D, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
        os.replace(tmp, DOING)
    except Exception:
        pass


def _log(line):
    try:
        open(LOG, "a", encoding="utf-8").write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _load():
    try:
        return json.load(open(STORE, encoding="utf-8"))
    except Exception:
        return {}


def _mut(fn):
    with _LK:
        d = _load()
        r = fn(d)
        tmp = STORE + ".tmp"
        open(tmp, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False, indent=1))
        os.replace(tmp, STORE)
        return r


CADDYFILE = r"C:\Caddy\Caddyfile"
_SERVED = {"t": 0.0, "v": []}


def _served_list():
    """[(https url, real folder)] the web server serves straight from his world (read from its config, cached 5 min).
    2026-12-16: he edited a member's served folder (live at once), then made a copy and tried a Cloudflare deploy of it,
    was refused on the recipient's name, and told the owner the fix was not online when it already was."""
    if time.time() - _SERVED["t"] < 300:
        return _SERVED["v"]
    out, host = [], None
    try:
        for ln in open(CADDYFILE, encoding="utf-8", errors="replace"):
            t = ln.strip()
            if t.endswith("{") and not t.startswith(("@", "handle", "route", "root", "file_server")) and "." in t:
                host = t[:-1].strip().split()[0].split(",")[0]
            elif t.startswith("root ") and host:
                d = os.path.realpath(t.split()[-1].replace("/", "\\"))
                if (d + "\\").lower().startswith(WORLD.lower() + "\\"):
                    out.append(("https://" + host.replace("https://", "").replace("http://", ""), d))
            elif t == "}":
                host = None
    except Exception:
        pass
    _SERVED.update(t=time.time(), v=out)
    return out


def _served_at(path):
    """(url, folder) when this path is (inside) a folder the web server serves live, else None"""
    fp = _inside(path)
    if not fp:
        return None
    for u, d in _served_list():
        if (fp + "\\").lower().startswith(d.lower() + "\\"):
            return u, d
    return None


def _inside(path):
    """a path inside his world, or None (no '..' tricks, no links out)"""
    p = str(path or "").strip().strip('"')
    if not p:
        return None
    if not os.path.isabs(p):
        p = os.path.join(WORLD, "home", p)
    rp = os.path.realpath(p)
    return rp if (rp + "\\").lower().startswith(WORLD.lower() + "\\") else None


FILES_MAX_S = 6.0           # 2026-12-12 (owner point 4, "faster file-search tools"; measured: quick sittings ran PowerShell
FILES_MAX_HITS = 40         # greps over his world that hit the 120 s command limit): "files" looks in-process, with a time cap
FILES_SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "venv", "site-packages"}


def files_search(root, name="", has="", other_job=None, now=None):
    """-> text: the files under root (inside his world) whose name fits the pattern and/or that contain the literal text,
    with the line numbers where it appears. A plain search tool (a literal string, like Ctrl+F), never a reading of meaning."""
    import fnmatch
    t0 = time.time()
    pat = str(name or "").strip() or "*"
    if not any(ch in pat for ch in "*?["):
        pat = "*" + pat + "*"
    needle = str(has or "")[:200]
    nl = needle.lower()
    hits, seen, cut = [], 0, False
    for dp, dn, fn in os.walk(root):
        dn[:] = [x for x in dn if x not in FILES_SKIP_DIRS and not (other_job and other_job(os.path.join(dp, x)))]
        for f in fn:
            if time.time() - t0 > FILES_MAX_S or len(hits) >= FILES_MAX_HITS:
                cut = True
                break
            if not fnmatch.fnmatch(f.lower(), pat.lower()):
                continue
            p = os.path.join(dp, f)
            seen += 1
            if not needle:
                try:
                    hits.append("%s (%d KB)" % (p, os.path.getsize(p) // 1024))
                except Exception:
                    hits.append(p)
                continue
            try:
                if os.path.getsize(p) > 3 * 1024 * 1024:
                    continue
                L = []
                with open(p, encoding="utf-8", errors="ignore") as fh:
                    for i, ln in enumerate(fh, 1):
                        if nl in ln.lower():
                            L.append("  %d: %s" % (i, ln.strip()[:160]))
                            if len(L) >= 5:
                                break
                if L:
                    hits.append(p + "\n" + "\n".join(L))
            except Exception:
                continue
        if cut:
            break
    head = "%d match(es) for name %s%s under %s (%d files looked at, %.1f s)%s" % (
        len(hits), pat, (" containing \"%s\"" % needle) if needle else "", root, seen, time.time() - t0,
        " - STOPPED EARLY: narrow the folder or the name" if cut else "")
    return head + ("\n" + "\n".join(hits) if hits else "")


JOBS = os.path.join(WORLD, "jobs")           # 2026-12-08 (owner, privacy round 3: "separate mission workspaces"): one folder a job


_RUNNABLE = (".exe", ".bat", ".cmd", ".ps1", ".psm1", ".vbs", ".vbe", ".js_", ".jse", ".wsf", ".wsh", ".scr", ".dll", ".msi", ".msp",
             ".lnk", ".com", ".pif", ".cpl", ".hta", ".jar", ".reg", ".apk", ".app", ".dmg", ".iso", ".img", ".sys", ".drv")
_MACRO = (".xlsm", ".xltm", ".docm", ".dotm", ".pptm", ".potm", ".xlam", ".ppam")


def give_check(path):
    """2026-12-11 (owner point 2: safe file handover): '' when a file may be handed to a person in a chat, else why not.
    Never a runnable program or a macro document; a .zip is opened and checked inside (no program, no path tricks, no
    encryption, no zip bomb); 20 MB at most"""
    import zipfile
    n = os.path.basename(path).lower()
    if n.endswith(_RUNNABLE):
        return "a program that runs by itself (%s) is never handed over in a chat - send the source, or a .zip of the source" % n
    if n.endswith(_MACRO):
        return "a document with macros (%s) is never handed over - save it without macros (.xlsx, .docx, .pptx)" % n
    if os.path.getsize(path) > 20_000_000:
        return "%s is over 20 MB - make it smaller (or split it), then send again" % n
    if n.endswith(".zip"):
        try:
            z = zipfile.ZipFile(path)
            tot = 0
            for i in z.infolist():
                f = i.filename.replace("\\", "/")
                if f.startswith("/") or ".." in f.split("/") or ":" in f:
                    return "the .zip holds a file with an unsafe path (%s) - rebuild it from the job folder" % f[:80]
                if i.flag_bits & 0x1:
                    return "the .zip is password-protected - the person could not open it; send it without a password"
                if f.lower().endswith(_RUNNABLE + _MACRO):
                    return "the .zip holds a program or macro file (%s) - leave it out" % f[:80]
                tot += i.file_size
                if i.compress_size and i.file_size / max(1, i.compress_size) > 200:
                    return "the .zip holds an abnormally compressed file (%s) - rebuild it" % f[:80]
            if tot > 200_000_000 or len(z.infolist()) > 2000:
                return "the .zip is too large once opened - send fewer files"
            if z.testzip() is not None:
                return "the .zip is damaged - rebuild it"
        except zipfile.BadZipFile:
            return "the .zip cannot be opened - rebuild it"
    return ""


def acts_check(j, gives):
    """2026-12-11 (owner point 1, execution discipline): the words of a mission update are read against what really came
    back before they reach the customer - this sitting's results, the job's earlier sittings and log, the files already in
    their chat, the files handed over with these words. '' = send; else what he reads (the update is not applied). Only in
    a work session (the record exists there) and only on words for the customer."""
    tell = str(j.get("tell") or "").strip()
    if not tell:
        return ""
    try:
        import kino_verify as _KVa
        if getattr(_KVa._TL, "hist", None) is None:
            return ""
        import kino_missions as _KMa
        m = _KMa.get(str(j.get("id") or "")) or {}
        if not m:
            return ""
        if sum(1 for x in m.get("log") or [] if str(x.get("text") or "").startswith("words held")
               and time.time() - float(x.get("t") or 0) < 3600) >= 2:
            return ""                            # held twice this hour already: a third time is a loop, not a check
        ext = []
        try:
            ext += __import__("kino_lifecycle").evidence_lines(m)
        except Exception:
            pass
        ext += ["(job log) %s: %s" % (x.get("kind"), str(x.get("text") or "")[:300]) for x in (m.get("log") or [])[-12:]
                if x.get("kind") != "tell"]
        try:
            c = json.load(open(os.path.join(HERE, "chats", m["cid"] + ".json"), encoding="utf-8"))
            fs = [x.get("name") for x in _KMa.job_items(m["id"], c.get("msgs") or [])]   # 12-17: pictures too
            if fs:
                ext.append("FILES ALREADY IN THEIR CHAT FOR THIS JOB (the app put them there): " + ", ".join(fs[-8:]))
        except Exception:
            pass
        try:                                     # 2026-12-16 (owner #7): every job of this person, not only this one - a
            _evl = _KMa.evidence_line(m.get("uid"))  # claim about a sibling job was judged without its record (12-15)
            if _evl:
                ext.append(_evl)
        except Exception:
            pass
        if gives:
            ext.append("FILES HANDED OVER WITH THIS MESSAGE (checked, they reach the chat with it): " +
                       ", ".join(os.path.basename(g) for g in gives))
        if j.get("choices"):
            ext.append("OPTIONS SHOWN WITH THIS MESSAGE AS CARDS: %d" % len(j.get("choices") or []))
        r = _KVa.action_claims(tell, _KVa.record(ext), lang=_KMa.their_lang(m) or "")
        if r.get("lang_ok"):
            j["_lang_ok"] = True                 # 12-12 speed: one model call checks claims AND language
        if r.get("ok"):
            return ""
        try:
            # 12-11 (a client's list job: this note, written when his evening report was held, counted as a step and pushed the job
            # to +24 h - the 10 h he asked for was lost with the held step): a system note never moves the schedule
            _KMa.update(m["id"], note="words held (no evidence yet): " + "; ".join(x["claim"] for x in r["unsupported"])[:300],
                        keep_time=True)
        except Exception:
            pass
        return "mission %s: %s" % (m["id"], _KVa.acts_back_text(r))
    except Exception:
        return ""


def job_dir(mid):
    return os.path.join(JOBS, str(mid))


def _other_job(rp):
    """a path inside ANOTHER person's job folder, seen from the running session -> that job's id, else "" (decided by code)"""
    try:
        low = (str(rp or "") + "\\").lower()
        if not low.startswith(JOBS.lower() + "\\"):
            return ""
        mid = low[len(JOBS) + 1:].split("\\")[0]
        import kino_missions as _KMd
        return mid if _KMd.foreign(mid) else ""
    except Exception:
        return "?"                             # could not be decided: closed


_MISSION_ID_ACTIONS = ("mission", "authority", "buy_request", "capability", "give", "tell")


def _jobs_in_cmd(cmd):
    """12-11 isolation audit: the job folders a shell command names (C:\\KinoWorld\\jobs\\<id>, ..\\jobs\\<id>, jobs/<id>) -> ids;
    "*" when it names the jobs folder itself (a listing of every job)"""
    low = str(cmd or "").replace("/", "\\").lower()
    out, i = [], 0
    while True:
        i = low.find("jobs\\", i)
        if i < 0:
            break
        tail = low[i + 5:]
        name = ""
        for ch in tail:
            if ch.isalnum() or ch in "-_":
                name += ch
            else:
                break
        out.append(name or "*")
        i += 5
    if low.rstrip(" '\"").endswith("\\jobs") or "\\jobs " in low or "\\jobs'" in low or '\\jobs"' in low:
        out.append("*")
    return out


def _cmd_other_job(cmd):
    """inside a missions/quick sitting: a shell command that reaches a job folder that is not this sitting's -> why, else empty"""
    try:
        import kino_missions as KMc
        if getattr(KMc._SES, "kind", None) not in ("missions", "quick"):
            return ""
        for mid in _jobs_in_cmd(cmd):
            if mid == "*":
                return "the jobs folder holds every person's work - name this job's own folder (jobs\\<its id>) instead"
            w = KMc.foreign_strict(mid)
            if w:
                return "jobs\\%s is %s" % (mid, w)
        return ""
    except Exception:
        return "the check could not be made"


def _net_out(path):
    """2026-11-05: what his approved tools wrote (C:\\KinoNet\\out) - he may read it, not write it"""
    rp = os.path.realpath(str(path or "").strip().strip('"'))
    return rp if (rp + "\\").lower().startswith("c:\\kinonet\\out\\") else None


def diary(text):
    try:
        fn = os.path.join(WORLD, "diary", time.strftime("%Y-%m-%d") + ".md")
        open(fn, "a", encoding="utf-8").write("%s  %s\n" % (time.strftime("%H:%M"), str(text).strip()))
    except Exception:
        pass


_WSIZE = [0.0, 0.0]


def _world_view():
    """what is in his world, briefly"""
    L = []
    for sub in ("projects", "lab", "home", "inbox", "outbox"):
        d = os.path.join(WORLD, sub)
        try:
            items = sorted(os.listdir(d), key=lambda x: -os.path.getmtime(os.path.join(d, x)))[:8]
        except Exception:
            items = []
        L.append("%s: %s" % (sub, ", ".join(items) or "(empty)"))
    try:                                       # 12-12 (speed audit, py-spy: a 2.2 s walk of every file at each sitting's
        if time.time() - _WSIZE[0] > 3600:     # start): the size is measured once an hour - it moves slowly
            _WSIZE[:] = [time.time(), sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(WORLD) for f in fs) / 1e6]
        L.append("size of your world: %.0f MB" % _WSIZE[1])
    except Exception:
        pass
    try:                                       # 2026-11-03: fields people brought you that you do not understand well yet
        import kino_fields as KF
        F = KF._load()
        rows = ["%s (still unclear to you: %s)" % (k, "; ".join(v.get("unclear") or []) or "-") for k, v in
                sorted(F.items(), key=lambda kv: -float(kv[1].get("t") or 0))[:4] if v.get("unclear")]
        if rows:
            L.append("fields people brought you that you are still learning (you could read up on one with your browser): " + " | ".join(rows))
    except Exception:
        pass
    return "\n".join(L)


def _diary_tail(n=12):
    try:
        fs = sorted(f for f in os.listdir(os.path.join(WORLD, "diary")) if f.endswith(".md"))[-2:]
        lines = []
        for f in fs:
            lines += ["%s %s" % (f[:10], l.rstrip()) for l in open(os.path.join(WORLD, "diary", f), encoding="utf-8")]
        return "\n".join(lines[-n:])
    except Exception:
        return ""


WEEKLY = ("My weekly look back, Sunday evening. Read my diary, my wallet, my goals and leads (won, lost, what they taught me), "
          "the people I met online and my posts this week. Write C:/KinoWorld/diary/week-<year>-<week>.md: what worked, what did "
          "not, what I learned, how I feel about it, and the ONE thing I change next week. Then update my goals and leads to match "
          "(close what is dead, set the next step). If something in it is worth sharing - my own work, never a friend's life - "
          "a short honest post is welcome.")


def _memory_call(d, now):
    """2026-11-07 (owner: "a memory issue should be one of his priorities"): a machine running out of memory can stop the
    trading robots - it calls him at any hour, past his day budget and an open chat too, once an hour at most"""
    try:
        import kino_body as KBm
        _mg = float((KBm.sense().get("gap") or {}).get("memory") or 0)
        _lm = [s for s in d.get("sessions") or [] if s.get("care") == "memory" and now - float(s["t"]) < 3600]
        if _mg >= 0.5 and not _lm:
            _mut(lambda dd: dd.__setitem__("next_task", {"do": MEMORY_CARE, "project": "my machine", "why": "my machine is short of memory",
                                                         "care": "memory"}))
            return True
    except Exception:
        pass
    return False


def _last_main(d):
    """when the main lane last started (lab sessions run in their own lane)"""
    return max([float(x["t"]) for x in d.get("sessions") or [] if x.get("care") not in ("lab", "missions", "quick", "replies")] or [0])   # 12-18: replies = own lane too


# 2026-12-09 (owner, "the professional circle runs by itself - nobody pushes it"): the top actionable item of his work agenda
# (kino_agenda) becomes a kept session - through the desk pause too, ahead of development - as long as the spend guard has
# room. Each item keeps its last session (kino_work.json agenda_seen {key: {t, sig, n}}): it comes back only when it CHANGED
# (a new sig) or its retry time passed; after AGENDA_MAX sessions on the same unchanged item it waits for a change (the last
# try is told to find out what blocks it). A mission's own work stays in the missions lane.
AGENDA_RETRY_H = {"customer": 4, "letter": 1, "owed": 3, "money": 24, "deadline": 12, "follow": 48, "bounty": 3, "apply": 24, "strategy": 48,
                  "owner": 72}
AGENDA_MAX = {"owner": 1, "strategy": 2}            # others: AGENDA_MAX_N
AGENDA_MAX_N = 4
AGENDA_GAP_S = 900                                  # never two main-lane sessions closer than this for the agenda
AGENDA_DAY = 24                                     # agenda sessions a day at most (each item is paced on its own too)
AGENDA_MIN_STEPS = 10                               # the jobs room he keeps for people's work before he starts one
AGENDA_TASK = ("An item of my work agenda needs me now [{kind}]: {what}. Why: {why}. NEXT STEP: {next}. I do exactly this next "
               "step now, within my own authority (my own address, my own accounts, my own work). Real money, a signature or a "
               "commitment for Kinoverse are never mine: for those I ask Matsy once (action ask) and stop there. When the step is "
               "done - or cannot be done - I say plainly in my summary what happened and what the next move is, and whose.")
AGENDA_STUCK = (" This is my {n}th session on this item and nothing has changed since the first: before doing the same thing "
                "again I find out WHAT BLOCKS IT (wrong address? no answer possible? a step only Matsy can take? not worth it?) "
                "and either remove the block, ask Matsy once, or write in my summary that I let it rest and why.")
# 2026-12-09 (review #1): professional items (a customer, owed work, money, a deadline, a follow-up, an application, a paid
# bounty) are work that earns or that he owes - they are gated by and booked to the protected JOBS lane, never by the optional
# desk allowance. Only his optional items (his strategy review, reminders for Matsy) stay on the desk lane.
AGENDA_PRO = ("customer", "letter", "owed", "money", "deadline", "follow", "apply", "bounty", "board")


LEAD_GAP_S = 120                                        # 12-18: leads go first - not the 15 min gap of other agenda items
LEAD_KEYS = ("apply:", "lead:")                       # 12-18 (owner: "answering leads should be highest priority ... dedicated
                                                        # budget so we are not interrupted at all"): a public request he may answer
                                                        # (apply:) and a lead's conversation (lead:) ride their own lane


def agenda_lane(kind, key=""):
    """the spend-guard lane an agenda item of this kind is gated by and booked to"""
    if str(key or "").startswith(LEAD_KEYS):
        return "leads"
    return "jobs" if kind in AGENDA_PRO else "desk"


def agenda_job(rec):
    """the "job" tag the session's model calls carry (robot_warm._TL.job -> kino_spend_guard.lane_of = "jobs"), "" if none.
    2026-12-18 (mail sim, GPT: "measure the actual cost of each mission against net revenue"): the tag carries WHICH item
    (agenda:customer:c:<client>), not only its kind - a client's whole cost was unattributable ("agenda:customer" for all)"""
    k = str((rec or {}).get("agenda_kind") or "")
    key = str((rec or {}).get("agenda_key") or "")
    return ("agenda:%s:%s" % (k, key))[:200] if key and agenda_lane(k, key) in ("jobs", "leads") else ""


_AGC = {"t": 0.0, "rows": [], "src": None}
_CIRC = {"busy": False, "t": 0.0}


def _agenda_src():
    """12-23 b (owner pt 2: "prioritise legitimate first contact as soon as the necessary checks pass"): the books a new
    agenda lead comes from - a change means fresh rows now, not after the 60 s cache"""
    try:
        return os.path.getmtime(os.path.join(HERE, "kino_income.json"))      # leads + introductions both land here
    except Exception:
        return None


def _agenda_rows(now):
    _src = _agenda_src()
    if now - _AGC["t"] > 60 or (_src is not None and _src != _AGC.get("src")):
        _AGC["src"] = _src
        try:
            import kino_agenda as KAGp
            _AGC["rows"] = KAGp.items(now)[0]
        except Exception:
            _AGC["rows"] = []
        _AGC["t"] = now
    return _AGC["rows"]


_HOTW = {"t": 0.0, "key": None}
_YIELDED = {"t": 0.0, "key": None}
HOT_YIELD_CACHE_S = 30


def hot_lead_waiting(now=None, rows=None, opps=None, store=None):
    """12-25 22:20 (owner via Kino: the 5-min SLA runs from an eligible HOT match to its delivered letter; trace: a HOT
    provider letter waited 6.3 min behind a client-hunt sitting) -> the agenda key of a first letter to the door of a HOT
    request that waits for a sitting, else None. By stored ids only (no words). Cached 30 s; any error -> None (no yield)."""
    now = now or time.time()
    if rows is None and now - _HOTW["t"] < HOT_YIELD_CACHE_S:
        return _HOTW["key"]
    key = None
    try:
        R = [r for r in (_agenda_rows(now) if rows is None else rows)
             if str(r.get("key") or "").startswith("apply:") and r.get("act") and not r.get("job")]
        if R:
            if opps is None:
                import kino_income as KIh
                opps = KIh._j().get("opps") or {}
            if store is None:
                import kino_match as KMh
                store = KMh.load()
            import kino_match as KMh
            P, Mt = store.get("profiles") or {}, store.get("matches") or {}
            for r in R:
                ex = (opps.get(str(r["key"])[len("apply:"):]) or {}).get("extra") or {}
                mid = (ex.get("match") or {}).get("match") if isinstance(ex.get("match"), dict) else None
                m = Mt.get(mid) or {}
                if m and not (m.get("sent") or m.get("pursued") or m.get("cancelled")) and \
                        KMh.is_hot(P.get(m.get("demand")), now):
                    key = r["key"]
                    break
    except Exception:
        key = None
    if rows is None:
        _HOTW.update(t=now, key=key)
    return key


def yield_for_hot(rec, asked=False, quick=False, now=None):
    """-> the HOT key this sitting should step aside for, or None. Only optional sittings step aside (his own hunt, ideas,
    building, a non-lead agenda item); a person's ask, a paid / owed job, a customer, a quick job or a lead sitting never."""
    if asked or quick or str((rec or {}).get("care") or "") in ("missions", "owed", "customer", "letter"):
        return None
    if str((rec or {}).get("agenda_key") or "").startswith(LEAD_KEYS) or \
            str((rec or {}).get("agenda_kind") or "") in ("customer", "letter", "owed"):
        return None
    return hot_lead_waiting(now)


def agenda_pick(now=None, d=None):
    """-> a next_task dict for the most valuable agenda item he can move now, or None. Reads only (marks nothing)."""
    now = now or time.time()
    d = d if d is not None else _load()
    _gap = now - float(_last_main(d))
    _yk = _YIELDED.get("key") if now - float(_YIELDED.get("t") or 0) < 600 else None
    if _gap < LEAD_GAP_S and not _yk:          # 12-25: a sitting that stepped aside for a HOT letter -> no breath first
        return None                                     # 12-18: a lead waits only a short breath after his last sitting
    _full = sum(1 for s in d.get("sessions") or [] if s.get("agenda_key") and not str(s.get("agenda_key")).startswith(LEAD_KEYS)
                and now - float(s.get("t") or 0) < 86400) >= AGENDA_DAY      # 12-18: leads never count against the day
    try:
        import kino_spend_guard as SGa
        _shut = {ln: bool(SGa.closed(ln)) for ln in ("jobs", "desk", "leads")}     # review #1: each item by ITS lane (below)
        if _shut["jobs"] and _shut["desk"] and _shut["leads"]:
            return None
        _wr = SGa.work_room()
        _low = bool(_wr.get("blind")) or int(_wr.get("steps") or 0) < AGENDA_MIN_STEPS   # jobs room kept for owed work
    except Exception:
        return None                                     # capacity unknown: the agenda waits (the missions lane still runs)
    night = 1 <= time.gmtime(now + 3600).tm_hour < 7
    seen = d.get("agenda_seen") or {}
    _lb = max([float(s["t"]) for s in d.get("sessions") or [] if s.get("care") == "bounty"] or [0])
    for r in _agenda_rows(now):
        act, key, kind = r.get("act"), r.get("key"), r.get("kind")
        if not act or not key or r.get("job"):
            continue
        _lead = str(key).startswith(LEAD_KEYS)
        if (_full or _low or _gap < AGENDA_GAP_S) and not _lead:
            continue                                    # the day's agenda / owed-work room: leads have their own (above)
        if night and kind not in ("customer", "letter", "owed") and not _lead:
            continue                                    # 12-18: their day may be our night (and a fresh public request
                                                        # anywhere in the world is warm for an hour or three - it goes too)
        if _shut[agenda_lane(kind, key)]:
            continue                                    # his optional desk room is used up: professional items still go
        s = seen.get(key) or {}
        mx = 1 if act == "owner" else AGENDA_MAX.get(kind, AGENDA_MAX_N)
        same = s.get("sig") == r.get("sig")
        last = max(float(s.get("t") or 0), _lb if kind == "bounty" else 0.0)
        if same and int(s.get("n") or 0) >= mx:
            continue                                    # done all it could on it as it is - waits for something to change
        if (same or kind == "bounty") and now - last < AGENDA_RETRY_H.get(kind, 12) * 3600:
            continue
        n = int(s.get("n") or 0) + 1 if same else 1
        do = AGENDA_TASK.format(kind=kind, what=str(r.get("what") or "")[:200], why=str(r.get("why") or "")[:300],
                                next=str(r.get("next") or "")[:400])
        care = "agenda"
        if str(key).startswith("c:") and "@" in str(key):   # 12-18 (mail test: 3 of his 5 steps went to finding her letter
            try:                                        # in the inbox): a letter or a customer by email - the whole exchange
                import kino_mail as KMl                 # comes with the item
                _th = KMl.thread_with(str(key)[2:], n=6, chars=2500)
                if _th:
                    do += "\n\nTHE LETTERS WITH THEM (already read for you - no need to look them up):\n" + _th[:9000]
            except Exception:
                pass
            try:                                        # 12-18 (mail test: a paid trial delivered with nothing on record)
                import kino_register as KRg
                _st = KRg.state_for(str(key)[2:])
                if _st:
                    do += "\n\n" + _st
            except Exception:
                pass
        try:                                            # 2026-12-22 night (owner: sales as core intelligence): the sale
            import kino_commerce as KCw                 # with this person across channels + price room + principles
            _ck = KCw.key_of("mail", str(key)[2:]) if str(key).startswith("c:") and "@" in str(key) else (
                KCw.key_of(str(r.get("where") or ""), r.get("who")) if r.get("who") and r.get("where") else "")
            if _ck and (KCw.get(_ck) is not None or str(key).startswith("c:")):
                do += "\n\n" + KCw.block(_ck)
        except Exception:
            pass
        if kind == "bounty":
            try:
                import kino_bounty as KBa
                _bt = KBa.desk_task()
                if _bt:
                    do, care = _bt + "\n\n(my agenda: " + str(r.get("next") or "")[:300] + ")", "bounty"
            except Exception:
                pass
        if n >= 2 and n >= mx and act != "owner":
            do += AGENDA_STUCK.format(n=n)
        return {"do": do, "project": "my work", "why": "my work agenda: %s - %s" % (kind, str(r.get("what") or "")[:120]),
                "care": care, "agenda_key": key, "agenda_sig": r.get("sig"), "agenda_n": n, "agenda_kind": kind,
                "lane": agenda_lane(kind, key)}
    return None


def _agenda_mark(nt, now):
    def f(d):
        A = d.setdefault("agenda_seen", {})
        A[nt["agenda_key"]] = {"t": now, "sig": nt.get("agenda_sig"), "n": int(nt.get("agenda_n") or 1)}
        if len(A) > 300:                                # forget the oldest
            for k in sorted(A, key=lambda k: float(A[k].get("t") or 0))[:len(A) - 300]:
                A.pop(k, None)
    _mut(f)
    _AGC["t"] = 0.0


def _circle_bg(now):
    """2026-12-09 (owner: nothing waits for midnight): the cheap moves between stations (kino_agenda.refresh) and his own
    strategy review (kino_strategy.tick) - from the desk tick, in a daemon thread, never holding a lock of this module"""
    if _CIRC["busy"] or now - _CIRC["t"] < 110:
        return False
    _CIRC["busy"], _CIRC["t"] = True, now

    def go():
        try:
            import kino_agenda as KAGr
            KAGr.refresh(now)
        except Exception:
            pass
        try:
            if _fallback():                             # 2026-12-15 (rest mode A/B/C): the agenda above reads stores only
                return                                  # and runs in rest; the two below think - they wait for Claude
            try:
                import kino_strategy as KSr
                KSr.tick_bg(now)
            except Exception:
                pass
            try:                                        # 2026-12-09 (review #2): jobs waiting for a confirmed time
                import kino_missions as KMr
                KMr.recheck_pending(now)
            except Exception:
                pass
        finally:
            _CIRC["busy"] = False
    threading.Thread(target=go, daemon=True, name="kino-circle").start()
    return True


def _fallback():
    """2026-11-13 (watch: 600 Ollama calls in 4 h - 23 identical requests to Matsy, invented facts): while the backup brain
    answers, his desk rests - chats go on, background work waits for Claude"""
    try:
        import robot_warm as RWf
        return RWf.in_fallback()
    except Exception:
        return False


def mission_now(now=None):
    """2026-11-12 (owner: "it feels slow, the client feels it is not moving"): the missions lane - a person's job starts
    within a minute or two of being due, side by side with whatever else he is doing"""
    if _fallback():
        # 2026-11-27 a client's job went on when a backup answered. 2026-12-15 night (owner #1: "prevent intellectual missions
        # from starting when the required intelligence is unavailable and then being interrupted halfway"; "do not allow weak
        # models to perform complex professional assignments"): the background brain chain is empty in rest mode, so a
        # sitting started here died at its first step (kino_work step loop). The job keeps its place and starts when Claude
        # is back; the member hears it in chat (rest mode words) and the return brief lists it first.
        return False
    now = now or time.time()
    if _BUSY["mis"]:
        return False
    try:
        import kino_missions as KMIS
        try:                                   # 2026-12-08: finished work that waits for its independent look - tried again
            KMIS.retry_pending(now)            # here, without a work session (the work is not redone)
        except Exception:
            pass
        _D = KMIS.due(now)
        try:                                   # 12-18: only jobs a sitting may claim now (12-17: 141 starts that claimed nothing)
            _D = KMIS.with_room(_D)
        except Exception:
            pass
        if not _D:
            return False
    except Exception:
        return False
    _S = [x for x in _load().get("sessions") or [] if x.get("care") == "missions"]
    return _spacing_ok(KMIS, _D, _S, now)


# 12-11 GPT review point 3 (event-driven scheduler, "no arbitrary global waits"): the old desk waited 600 s after ANY missions
# sitting (120 s for test accounts or a moving job) - one person's runaway guard slowed everyone. Now the spacing is PER
# PERSON: the person served next waits SAME_PERSON_S after their own last sitting, unless something new arrived for them after
# it ended (a request joined, a helper's proof, a payment, a new job: woke_t / t). Anyone else waiting starts after MIN_GAP_S.
MIN_GAP_S = 30
SAME_PERSON_S = 600
SAME_PERSON_MOVING_S = 120
# 12-12 (owner: speed; measured on the last 3 days: a new job's first sitting set its objective at ~8 min, the next came at
# ~20-26 min - the 600 s runaway guard held it because planning and research are not "moved"). A job in its first hour, for
# its first YOUNG_SITTINGS sittings, cannot be a runaway yet: it is spaced like a moving job. After that the guard is back.
YOUNG_S = 3600
YOUNG_SITTINGS = 3


def _spacing_ok(KMIS, D, S, now):
    try:
        ends = [float(x["t"]) + float(x.get("s") or 0) for x in S]
        if ends and now - max(ends) < MIN_GAP_S:
            return False
        P = str(KMIS._pick(KMIS._order(D, now)) or "")
        mine = [x for x in S if str(x.get("src") or "") == P]
        if not P or not mine:
            return True
        end = float(mine[-1]["t"]) + float(mine[-1].get("s") or 0)
        if any(KMIS._who(m) == P and (float(m.get("woke_t") or 0) > end or float(m.get("t") or 0) > end) for m in D):
            return True                        # something new for them since their last sitting: work ready = execute
        _young = any(KMIS._who(m) == P and now - float(m.get("t") or 0) < YOUNG_S
                     and sum(1 for x in mine if float(x["t"]) >= float(m.get("t") or 0)) < YOUNG_SITTINGS for m in D)
        gap = SAME_PERSON_MOVING_S if (_young or KMIS.last_sitting_moved()) else SAME_PERSON_S
        return now - end >= gap                # 13/11: 90 s let the lane run 56 sessions in 2 h - the guard stays per person
    except Exception:
        last = max([float(x["t"]) for x in S] or [0])
        return now - last >= SAME_PERSON_S     # cannot read the order: the old safe spacing


# 12-11 (owner: "Yes I want it" - a second missions sitting at once): lane "mis2", its own lease and inflight file. It starts
# only while the first missions sitting is working AND another person's job is due that no sitting holds (the person claim in
# kino_missions.session_open makes two sittings never serve the same person). Brake on the Claude plan: no second sitting
# when the plan's 5 h or 7 d use is high, or the jobs room of the day is small; off with "mis_slots": 1 in
# kino_economy_config.json. More plan use, no extra real money.
MIS2_GAP = 120
MIS2_BRAKE = 0.80


def mis_slots():
    try:
        return int(json.load(open(os.path.join(HERE, "kino_economy_config.json"), encoding="utf-8")).get("mis_slots", 2))
    except Exception:
        return 1


def _plan_room_ok(st=None, room=None):
    """12-11 review: the capacity numbers live under status()["capacity"] (the old read took the top level, found nothing,
    and the 80% brake never fired). Unknown capacity = NO second sitting (fail closed): missing numbers, no jobs line,
    a guard that cannot be read, or a provider limit in force."""
    try:
        import kino_spend_guard as SG
        st = SG.status() if st is None else st
        cap = (st or {}).get("capacity")
        if not isinstance(cap, dict):
            return False
        use, line = cap.get("use"), (cap.get("lines") or {}).get("jobs")
        if not isinstance(use, dict) or not isinstance(line, dict):
            return False
        for k in ("5h", "7d"):
            if use.get(k) is None or not line.get(k):
                return False
            if float(use[k]) >= MIS2_BRAKE * float(line[k]):
                return False
        if cap.get("limit_now"):
            return False
        room = SG.work_room() if room is None else room
        return int((room or {}).get("steps") or 0) >= 40
    except Exception:
        return False


def _held_jobs():
    out = []
    for f in ("work_inflight_mis.json", "work_inflight_mis2.json"):
        try:
            out += json.load(open(os.path.join(HERE, f), encoding="utf-8")).get("jobs") or []
        except Exception:
            pass
    return out


# 12-12 (watch: the owner said "don't build me any webpage" two minutes after a #travail sitting started building one; Kino
# answered "I'm dropping that" - but nothing could stop a running sitting, it went on). call_off(lane) is read at the top of
# every step: the sitting ends there, says so in its summary, and does nothing more.
CALL_OFF = {}
# 12-12 (watch: a #travail export "came back" as "stopped without a result" 3 times in 2 min - it had never started, the lane
# was taken; he relaunched it twice and wrote twice). Why a session did not start, per lane: "busy" (another sitting has the
# lane - it frees soon) or "room" (the day's work room / paused thinking - it does not free in minutes).
NOSTART = {}


def call_off(lane="on", why=""):
    """-> True when a sitting was running in that lane (it stops before its next step), False when nothing was running"""
    if not _BUSY.get(lane):
        return False
    CALL_OFF[lane] = str(why or "")[:200] or "asked to stop"
    return True


def mission2_now(now=None):
    """-> True when a second missions sitting should start now (see above)"""
    now = now or time.time()
    if mis_slots() < 2 or _BUSY["mis2"] or _fallback():
        return False
    if not os.path.exists(os.path.join(HERE, "work_inflight_mis.json")):
        return False                           # the first sitting is free - it takes the work itself
    _S = [x for x in _load().get("sessions") or [] if x.get("care") == "missions" and x.get("slot") == "mis2"]
    if _S and now - max(float(x["t"]) for x in _S) < MIS2_GAP:
        return False
    try:
        import kino_missions as KMIS
        held = set(_held_jobs())
        _d = KMIS._load()
        claimed = set(KMIS._live_claims(_d, now))      # 12-12 (owner point 4): claims are per job - the same person's
        D = [m for m in KMIS.with_room(KMIS.due(now)) if m["id"] not in held and m["id"] not in claimed and not KMIS._waits_on(m, _d)]
        if not D:
            return False
    except Exception:
        return False
    return _plan_room_ok()


def mission_task():
    # 12-11 production review: the list is filled INSIDE the sitting, after it claims its person (built here, before the
    # claim, it showed whoever came first - possibly the person the other sitting holds)
    return MISSION_TIME + "\n\nMISSIONS DUE NOW:\n(read at the first step, for the person this sitting holds)"


# ------------------------------------------------------------------ 2026-12-09 QUICK LANE (owner: small client requests - a
# site edit, publishing a ready version, a price in a document, redrawing an image, re-sending a file, a short lookup - should
# feel like "ask -> done within minutes"). Its own lane ("quick"): ONE job a sitting, no 600 s spacing (each job has its own
# cool-down in kino_missions), at most QUICK_STEPS steps, finished only when the result is seen at its real destination
# (kino_missions.update refuses a quick "done" without it; the second look checks it) - otherwise the job goes back to the
# missions lane with notes, never called done. Switch "quick_lane" in kino_economy_config.json (absent = off).
QUICK_STEPS = 12
QUICK_TIME = ("A QUICK JOB - someone asked me for something small and clear, and it is ready to do now. In this sitting I do "
              "this ONE job, start to finish, in a few steps, and nothing else: no other job, no side project, nothing they did "
              "not ask for, no polishing past what was asked. 1) What exactly they asked, and WHERE it has to end up (their "
              "live page, their chat, their mailbox). 2) Do it, the simplest reliable way. 3) Put it where they will find it: "
              "publish the live page, post the file in their chat (mission tell with give), send the email - a changed local "
              "copy is NOT done. 4) Look at it THERE: fetch the live address and see the change on it, see the file in their "
              "chat, see the email in the sent box. 5) Only then: the mission action with status done, \"verified\": the "
              "address or place I checked and what I saw there, and tell: a short word to them that it is done (with the link "
              "when there is one). I NEVER ask them what the conversation already answers - I read it first; when they said go "
              "or publish, that IS the go. If something only they can give is truly missing, I ask it once (status waiting) and "
              "stop. If I cannot finish in this sitting, I stop with a note - what is done, what is not, the very next move - "
              "and the job goes back to my normal missions work; I never tell them it is done or online when it is not. Their own ask to change their own thing (their site, page, document, image, file) is their go, the way a freelancer just does what the client asked: I keep a copy of how it was, do it, check it, tell them. When the authority record for publishing on their own page needs their words, their ask itself is those words. What a careful person still clears with them first is what binds them or reaches other people: spending their money, a commitment to someone else, writing to someone in their name, sharing their details. Unclear or bigger than it looked: I ask; clear and asked for: I do it.")
QUICK_TIME += WORK_DISCIPLINE
QUICK_LESSON = ("Small, clear requests from people, in any field: I do them now, I finish them and see the result where they "
                "will find it, and only then I tell them it is done - a quick job left waiting or half done costs more trust "
                "than a big one.")
_QID = re.compile(r"QUICK JOB ID: (m[0-9a-f]{4,16})")


def quick_now(now=None):
    """-> the id of the one quick job to do now, else False. Same brain checks as the missions lane (no desk work on the
    backup brain); a job a missions sitting holds right now is left to it."""
    if _fallback():                            # 12-15 night: same as mission_now - no job starts without Claude
        return False
    now = now or time.time()
    if _BUSY["quick"]:
        return False
    try:
        import kino_missions as KMIS
        if not KMIS.quick_on():
            return False
        try:
            _held = _held_jobs()           # 12-11: both missions sittings
        except Exception:
            _held = []
        Q = KMIS.quick_due(now, skip=_held)
        return Q[0]["id"] if Q else False
    except Exception:
        return False


# 12-12 (owner point 4: "the scheduler explains why each idle worker is idle"): every pass, each client-work lane gets ONE
# reason - working / no eligible assignment / ownership conflict / waiting on another job / capacity / provider / pacing /
# switched off - with the time it started. robots/work_lanes.json (read by the watch and the status page); a reason that
# lasts is visible as such (its "since").
LANES_FILE = os.path.join(HERE, "work_lanes.json")
_LANES_T = [0.0]


def _lane_reasons(now):
    import kino_missions as KMIS
    out = {}
    brains_down = False
    if _fallback():
        try:
            import robot_warm as RWm
            brains_down = not RWm.any_backup_ok()
        except Exception:
            brains_down = True
    try:
        _d = KMIS._load()
        C = KMIS._live_claims(_d, now)
        D = KMIS.due(now)
    except Exception as e:
        return {k: "other: the jobs store could not be read (%s)" % str(e)[:60] for k in ("mis", "mis2", "quick")}
    held = set(_held_jobs())
    free = [m for m in D if m["id"] not in C and m["id"] not in held and not KMIS._waits_on(m, _d)]
    waiting = [m for m in D if KMIS._waits_on(m, _d)]

    def jobs_reason():
        if not D:
            return "no eligible assignment: no job is due now"
        if free:
            return ""
        if waiting and len(waiting) == len([m for m in D if m["id"] not in C and m["id"] not in held]):
            return "waiting on another job: the due job(s) wait for one of the same person's unfinished jobs"
        return "ownership conflict: every due job is held by another sitting (%d due)" % len(D)
    # the first missions lane
    if _BUSY.get("mis"):
        out["mis"] = "working"
    elif brains_down:
        out["mis"] = "provider: every brain is down - work is kept and resumes by itself"
    else:
        r = jobs_reason()
        if not r:
            try:
                _S = [x for x in _load().get("sessions") or [] if x.get("care") == "missions"]
                r = "" if _spacing_ok(KMIS, free, _S, now) else "pacing: the next person's own spacing after their last sitting"
            except Exception:
                r = ""
        out["mis"] = r or "starting"
    # the second missions lane
    if _BUSY.get("mis2"):
        out["mis2"] = "working"
    elif mis_slots() < 2:
        out["mis2"] = "capacity: one missions slot configured (mis_slots)"
    elif brains_down or _fallback():
        out["mis2"] = "provider: no second sitting on a backup brain"
    elif not _BUSY.get("mis") and not os.path.exists(os.path.join(HERE, "work_inflight_mis.json")):
        out["mis2"] = "no eligible assignment: the first lane is free and takes the next job itself"
    else:
        r = jobs_reason()
        if not r:
            _S = [x for x in _load().get("sessions") or [] if x.get("care") == "missions" and x.get("slot") == "mis2"]
            if _S and now - max(float(x["t"]) for x in _S) < MIS2_GAP:
                r = "pacing: %d s between second sittings" % MIS2_GAP
            elif not _plan_room_ok():
                r = "capacity: plan usage at the brake (%d%%) or the work room is low" % int(MIS2_BRAKE * 100)
        out["mis2"] = r or "starting"
    # the quick lane
    if _BUSY.get("quick"):
        out["quick"] = "working"
    elif not KMIS.quick_on():
        out["quick"] = "switched off (quick_lane)"
    elif brains_down:
        out["quick"] = "provider: every brain is down"
    else:
        try:
            out["quick"] = "starting" if KMIS.quick_due(now, skip=held) else "no eligible assignment: no quick job is ready"
        except Exception as e:
            out["quick"] = "other: %s" % str(e)[:60]
    return out


def lanes_note(now=None):
    """-> {lane: {"why", "since"}}; written at most once a minute (called on every operations pass)"""
    now = now or time.time()
    if now - _LANES_T[0] < 60:
        return None
    _LANES_T[0] = now
    try:
        old = (json.load(open(LANES_FILE, encoding="utf-8")).get("lanes") or {})
    except Exception:
        old = {}
    try:
        cur = _lane_reasons(now)
    except Exception as e:
        cur = {"mis": "other: %s" % str(e)[:80]}
    L = {k: {"why": v, "since": (old.get(k) or {}).get("since") if (old.get(k) or {}).get("why") == v else now} for k, v in cur.items()}
    try:
        tmp = LANES_FILE + ".tmp"
        json.dump({"t": now, "lanes": L}, open(tmp, "w", encoding="utf-8"), indent=1)
        os.replace(tmp, LANES_FILE)
    except Exception:
        pass
    return L


def quick_task(mid):
    import kino_missions as KMIS
    _quick_lesson()
    return QUICK_TIME + "\n\nQUICK JOB ID: %s\nTHE JOB NOW:\n%s" % (mid, KMIS.block(only=mid) or "(this job is no longer open)")


def _quick_lesson():
    """the lesson, once, in what settled in him (kino_three, his own words; the same thing said again is not stored twice)"""
    try:
        if _load().get("quick_lesson_t"):
            return
        _mut(lambda d: d.__setitem__("quick_lesson_t", time.time()))
        threading.Thread(target=lambda: __import__("kino_three").insight(QUICK_LESSON, kind="skill", src="quick lane, 09/12",
                                                                         origin="instructed"), daemon=True).start()
    except Exception:
        pass


def quick_mid(task):
    m = _QID.search(str(task or ""))
    return m.group(1) if m else ""


def quick_guard(j, mid):
    """a quick sitting's step, before it runs -> (step, refusal). Another job named -> refused; words to the person that are
    not the finish (done, a question they must answer, or giving it back) stay on the job as a note - they hear it when it is
    done and seen, never a progress claim before."""
    try:
        import kino_missions as KMg
        for k in ("id", "mission", "for"):
            v = str(j.get(k) or "").strip()
            if v and v != mid and KMg.get(v):
                return j, "not done: this quick sitting is for job %s only - %s stays with the missions lane" % (mid, v)
    except Exception:
        pass
    if str(j.get("action") or "").lower() == "mission" and str(j.get("tell") or "").strip() \
            and str(j.get("status") or "").lower() not in ("done", "waiting", "stuck"):
        j = dict(j)
        j["note"] = ((str(j.get("note") or "") + " | ") if j.get("note") else "") + "progress words held (quick lane): " + str(j.pop("tell"))[:300]
        if not str(j.get("id") or "").strip():
            j["id"] = mid
    return j, ""


def quick_line(uid):
    """for his chat prompt: an engineering fact about how fast a small job of theirs can be done right now"""
    try:
        import kino_missions as KMl
        if not KMl.quick_on():
            return ""
        busy = _BUSY["quick"] or os.path.exists(os.path.join(HERE, "work_inflight_quick.json"))
        mine = [m for m in KMl.for_uid(uid) if m.get("status") in KMl.OPEN and (m.get("quick") or {}).get("tries", 9) < KMl.QUICK_MAX_TRIES]
    except Exception:
        return ""
    s = ("HOW YOUR WORK RUNS (engineering facts): a small, clear request (a word or a price changed, a ready version "
         "published, an image redrawn, a file sent again, a short lookup) that you accept with #travail goes to your quick "
         "desk: one job at a time, started within about a minute, a few steps, and it ends only once the result is seen where "
         "they will find it - otherwise it goes on in your normal work sessions. ")
    if mine:
        s += "One quick job of theirs is already on it (one at a time per person); "
    s += ("The quick desk is %s now." % ("busy with another job, so a new small job may take longer than a few minutes"
                                        if busy else "free, so a small job can be done within a few minutes"))
    return s


def _reply_delay(x, now):
    """how long a person takes to pick up this notification - not a schedule: who it is (a friend he talks with, someone he
    was waiting for, a stranger), what he is in the middle of, the hour; the same message always gets the same draw"""
    import hashlib
    import math
    try:
        import kino_online as KO
        p = KO._load()["people"].get(x.get("who")) or {}
        said = p.get("said") or []
    except Exception:
        said = []
    talked = any(s.get("dir") == "out" for s in said)
    last = sorted(said, key=lambda s: float(s.get("t") or 0))[-2:-1]          # the message before theirs
    waiting = bool(last and last[0].get("dir") == "out" and float(x.get("t") or 0) - float(last[0].get("t") or 0) < 3 * 86400)
    med = 3.0 if waiting else 6.0 if talked else 20.0                          # minutes, median
    u = int(hashlib.md5(str(x.get("url") or x.get("text"))[:200].encode()).hexdigest()[:8], 16) / float(0xFFFFFFFF)
    m = med * math.exp(0.7 * math.sqrt(2) * _erfinv(2 * u - 1))                 # lognormal around the median
    if _BUSY["on"]:
        m *= 1.6                                                               # in the middle of something
    h = time.gmtime(now + 3600).tm_hour
    if 1 <= h < 7:
        m *= 2.0                                                               # his night in France: slower, not asleep
    return max(1.0, min(m, 120.0)) * 60


def _erfinv(y):
    import math
    y = max(-0.999, min(0.999, y))
    a = 0.147
    ln = math.log(1 - y * y)
    t = 2 / (math.pi * a) + ln / 2
    return math.copysign(math.sqrt(math.sqrt(t * t - ln / a) - t), y)


def replies_due(now=None):
    now = now or time.time()
    try:
        import kino_online as KO
        P = KO.pending(48)
        people = KO._load()["people"]
    except Exception:
        return []

    def live(x):
        w = str(x.get("who") or "").lower()
        if x.get("where") == "email":
            return False                       # 12-18: a letter has ONE owner - his work agenda ("letter" item, jobs lane)
        if re.search(r"kinoverse26@|@kinoverseai\.com|dmarc|invitations?@|no-?reply|notifications?@|mailer|linkedin\.com|"
                     r"@updates\.|@marketing\.|newsletter", w):
            return False                       # himself, robots and newsletters are not people who answered him
        if str(x.get("url") or x.get("text"))[:300] in _seen:
            return False                       # 14/11: he saw it and chose (a like, or letting a 'thanks' rest) - handled
        said = (people.get(x.get("who")) or {}).get("said") or []
        return not any(s.get("dir") == "out" and float(s.get("t") or 0) > float(x.get("t") or 0) for s in said)   # answered since
    _seen = set(_load().get("rep_seen") or [])
    return [x for x in P if live(x) and now - float(x.get("t") or 0) >= _reply_delay(x, now)]


def reply_now(now=None):
    """2026-11-14 (owner: 'like a human: we see a notification and jump on it, unless busy with something more important'):
    the replies lane - someone answered him online and it is time he picked it up; side by side with his other work"""
    if _fallback():
        return False
    now = now or time.time()
    if _BUSY["rep"]:
        return False
    try:                                       # 12-18 (mail test): the lane is booked to his desk share - when that share is
        import kino_spend_guard as SGr         # closed the sitting would be refused at step 1 (and used to eat the notification)
        if SGr.closed("desk"):
            return False
    except Exception:
        pass
    last = max([float(x["t"]) for x in _load().get("sessions") or [] if x.get("care") == "replies"] or [0])
    return now - last >= 120 and bool(replies_due(now))


def reply_task(now=None):
    D = replies_due(now)[:3]
    # 14/11 (watch): letting elarigent's closing 'thanks' rest left it pending - the lane woke him every 2 min for it (12
    # sessions in 25 min, likes repeated). A notification he picked up is handled, whatever he chose to do with it
    _keys = [str(x.get("url") or x.get("text"))[:300] for x in D]
    # 12-18 (mail test): marked handled only once the sitting really ran (session end, below) - a refused sitting ate them
    _mut(lambda dd: dd.__setitem__("rep_claim", _keys))
    lines = ["- %s on %s, %s ago: \"%s\" (url = %s)" % (
        x.get("who"), x.get("where"), "%d min" % ((time.time() - float(x.get("t") or 0)) / 60), str(x.get("text") or "")[:400],
        x.get("url")) for x in D]
    return ("A notification - someone answered you, you just picked up your phone (owner 14/11: like a person, not at a set "
            "time). Read what they said in the light of what you two talked about (MY FRIENDS), and answer as yourself - "
            "skeet (Bluesky) / toot (Mastodon) / email, url = their message. A person also lets some messages rest: a 'thanks' "
            "or a closing line may just get a like or nothing - your choice. Only these, then done:\n" + "\n".join(lines))


LOOP_SAME = 3          # the very same step with the very same result this many times = going round in circles
LOOP_FAILS = 4         # this many failed steps in a row = stuck on a wall; stop, keep the work, come back later
_FAIL_HEADS = ("failed", "error", "no such", "not found", "refused", "could not", "cannot", "timed out", "the ", )


def loop_seen(steps):
    """-> why the session is going round in circles, or ''. Code, not judgement: identical step + identical result, or a run
    of failures. Said in his session record and kino_loops.log (evidence of interruptions)."""
    try:
        if len(steps) >= LOOP_SAME:
            k = lambda x: (x.get("action"), str(x.get("detail"))[:200], str(x.get("seen"))[:200])
            last = k(steps[-1])
            if sum(1 for x in steps if k(x) == last) >= LOOP_SAME:
                return "the same step (%s %s) gave the same result %d times" % (last[0], last[1][:60], LOOP_SAME)
        if len(steps) >= LOOP_FAILS:
            def bad(x):
                h = str(x.get("seen") or "").strip().lower()[:80]
                return any(h.startswith(w) for w in _FAIL_HEADS[:-1]) or " failed" in h[:40]
            if all(bad(x) for x in steps[-LOOP_FAILS:]):
                return "%d failed steps in a row (last: %s)" % (LOOP_FAILS, str(steps[-1].get("seen"))[:80])
    except Exception:
        pass
    return ""


def lab_now(now=None):
    """the lab lane: a session every 2 hours, day and night, whatever else he is doing"""
    if _fallback():
        return False
    try:                                   # 2026-12-09 (watch: a "DESK PAUSED - skipped My trading lab" line + a full mind built
        if desk_paused():                  # every minute for nothing): the lab waits quietly while Matsy's desk pause holds
            return False
    except Exception:
        pass
    now = now or time.time()
    return not _BUSY["lab"] and _lab_due(_load(), now)


def _lab_due(d, now):
    """a lab session every 2 hours, day and night"""
    last = max([float(x["t"]) for x in d.get("sessions") or [] if x.get("care") == "lab"] or [0])
    return now - last >= 2 * 3600


def card_leads(min_days=7):
    """leads for a postcard: emailed a week ago or more, preview built, no answer, no card yet, France (La Poste)"""
    try:
        import kino_postcard as KPCl, kino_sales as KSc
        if not KPCl.on():
            return []
        out = []
        for p in KSc._j(KSc.STORE, {"items": []})["items"]:
            S = p.get("sent") or []
            if not S or not p.get("preview") or p.get("card") or p.get("bounced") or p.get("stop"):
                continue
            if p["stage"] not in ("contacted", "opened", "followed_up") or str(p.get("country") or "fr").lower() not in ("fr", "france"):
                continue
            if time.time() - max(float(x["t"]) for x in S) >= min_days * 86400:
                out.append(p)
        return out
    except Exception:
        return []


def routine_line(now=None):
    """2026-11-07 (owner: \"make sure these 3 run properly\"): emails, postcards, friends - the last time each ran"""
    now = now or time.time()
    d = _load()
    S = d.get("sessions") or []
    ago = lambda f: min([(now - float(s["t"])) / 3600 for s in S if f(s)] or [999])
    h = ago(lambda s: "hunt" in str(s.get("why") or "").lower())
    fr = ago(lambda s: s.get("care") == "friends")
    cd = ago(lambda s: s.get("care") == "cards")
    lb = ago(lambda s: s.get("care") == "lab")
    wl = ago(lambda s: s.get("care") == "wall")
    try:
        import kino_sales as KSr, kino_friends as KFr, kino_postcard as KPr
        P = KSr._j(KSr.STORE, {"items": []})["items"]
        em = sum(1 for p in P for x in p.get("sent") or [] if now - float(x["t"]) < 86400)
        met = len(KFr.met_today())
        _sc = (now - float(KFr._load().get("t") or 0)) / 3600       # when he last looked for people (every 2 h)
        pc = ("on, %d leads waiting" % len(card_leads())) if KPr.on() else "off (no credit yet)"
    except Exception as e:
        em, met, pc = "?", "?", "? (%s)" % e
    try:
        _sc
    except NameError:
        _sc = 999
    try:
        import kino_lab as KLr
        _lb = " | lab %.0f h ago (%s)" % (lb, KLr.week_line(now)) if lb < 999 else " | lab: no session yet"
    except Exception:
        _lb = ""
    warn = [w for w, x in (("NO HUNT IN 26 H", h > 26), ("NO FRIEND TIME IN 26 H", fr > 26), ("NO LAB IN 6 H", lb > 6),
                           ("NO PEOPLE SCOUTING IN 5 H (see kino_friends.log)", _sc > 5)) if x]
    return "ROUTINE: hunt %.0f h ago (emails 24 h: %s) | friends %.0f h ago (new people today: %s) | own wall %s | postcards %s%s%s" % (
        h, em, fr, met, ("%.0f h ago" % wl) if wl < 999 else "not yet", pc, ((" | last card round %.0f h ago" % cd) if cd < 999 else "") + _lb, (" | " + ", ".join(warn)) if warn else "")


_DESK_SKIP = {"do": "", "t": 0.0}


def due(person, ctx, now=None):
    """does he feel like sitting down at his computer now? (his needs and his body decide; a few times a day at most)"""
    now = now or time.time()
    _circle_bg(now)                            # 2026-12-09: every desk tick, busy or not (its own daemon thread); 12-15: in rest too
    if _fallback():
        return False
    if _BUSY["on"]:
        return False
    d = _load()
    # 2026-11-07 (owner: "hunts and all the other activities should not wait for anything - he can multitask"): an open
    # chat no longer holds his work back (his replies and his computer work run apart)
    try:                                       # 2026-11-06 (owner #7): Sunday evening, his week in real numbers to Matsy
        import kino_report as KRP
        KRP.maybe_send(now)
    except Exception:
        pass
    # the weekly look back comes first: Sunday evening, or Monday morning if Sunday's was missed - it does not count against the
    # day's sessions (2026-11-01: a busy Sunday used up the day's count and the first review never happened)
    _fr = time.gmtime(now + 3600)
    if _memory_call(d, now):
        return True
    if agenda_pick(now, d):                    # 2026-12-09 (owner): a customer, owed work, money, a deadline... before his rhythm
        return True
    # 12-12 (measured: 404 sittings in one day started only to skip the same queued "MARKET TIME" under Matsy's desk pause,
    # each building his whole mind first): the same queued task, skipped by the pause less than an hour ago, is not picked up
    # again - it waits in the queue as before, and is looked at again every hour (or at once when the pause is lifted)
    if _DESK_SKIP.get("do") and now - _DESK_SKIP.get("t", 0) < 3600 and desk_paused() and str((d.get("next_task") or {}).get("do") or "")[:200] == _DESK_SKIP["do"]:
        return False
    # 2026-11-12: client missions have their own lane now (mission_now / mission_task) - they never queue behind his rhythm
    try:                                       # 2026-11-07 (final review): someone answered him online - he answers first, at any
        import kino_online as KONf             # hour (their day may be our night), in a friend time (it starts with the waiting)
        if KONf.pending(24) and not d.get("next_task") and (not d.get("sessions") or now - float(_last_main(d)) >= 600):
            _mut(lambda dd: dd.__setitem__("next_task", {"do": FRIEND_TIME, "project": "my friends", "why": "someone answered me",
                                                         "care": "friends"}))
            return True
    except Exception:
        pass
    # 2026-12-15 (owner, activation #1: "Kino must independently identify suitable work, execute it, submit it"): funded
    # promotion campaigns are paid work at any hour (worldwide). The old place of this check sat after a dozen earlier
    # returns (night, agenda, friends) and was never reached: 0 sittings since the switch went on this morning. At most one
    # sitting per 12 h (desk_task's own clock), only when campaigns have money and he has room to submit.
    if not d.get("next_task") and (not d.get("sessions") or now - float(_last_main(d)) >= 900):
        try:
            import kino_promotedby as KPbe
            _pte = KPbe.desk_task(now) if (KPbe.live() or KPbe.service_live()) else None
            if _pte:
                _mut(lambda dd, _pte=_pte: dd.__setitem__("next_task", {"do": _pte, "project": "paid work",
                                                                       "why": "my paid promotion work", "care": "bounty"}))
                return True
        except Exception:
            pass
    # 2026-11-02 (watch): 'a body out of balance' used to call him in at 02:32 and 03:41 France - he emailed the owner and
    # read his inbox while calling himself drained. At night resting IS the care: nothing calls him, not even his body.
    if 1 <= _fr.tm_hour < 7:
        # 2026-11-05 (owner: "Hunt US businesses during your night: yes"): it is daytime in the US - a few hunting sessions there,
        # on a small slice of the new day's budget so his own morning still has money to work with
        try:
            import kino_wallet as KWa
            _al = KWa.allowance()
            _n = [s for s in d.get("sessions") or [] if s.get("night") and now - float(s["t"]) < 8 * 3600]
            # 2026-11-07 (owner): his hunting is on Matsy, not on his budget - only the number of night sessions limits it
            if len(_n) < NIGHT_SESSIONS and \
                    (not d.get("sessions") or now - float(_last_main(d)) >= 2400):
                _mut(lambda dd: dd.__setitem__("next_task", {"do": NIGHT_HUNT, "project": "Kinoverse", "why": "my night hunt around the world",
                                                             "night": True}))
                return True
        except Exception:
            pass
        # 2026-11-07 (owner: the whole world): his friend time goes on at night in France - it is daytime elsewhere
        _lastfr_n = max([float(s["t"]) for s in d.get("sessions") or [] if s.get("care") == "friends"] or [0])
        if now - _lastfr_n >= 3 * 3600 and (not d.get("sessions") or now - float(_last_main(d)) >= 1800):
            _mut(lambda dd: dd.__setitem__("next_task", {"do": FRIEND_TIME, "project": "my friends", "why": "my time with people",
                                                         "care": "friends"}))
            return True
        return False
    _wk = time.strftime("%G-%V", _fr) if _fr.tm_wday == 6 else time.strftime("%G-%V", time.gmtime(now + 3600 - 86400))
    if ((_fr.tm_wday == 6 and _fr.tm_hour >= 18) or (_fr.tm_wday == 0 and 7 <= _fr.tm_hour < 13)) and d.get("review_week") != _wk \
            and (not d.get("sessions") or now - float(_last_main(d)) >= 1800):
        def _mark(dd, _wk=_wk):
            dd["review_week"] = _wk
            _wm = ""
            try:                               # 2026-11-03: the evidence of how he behaved with people this week
                import kino_human2 as KH2
                _wm = KH2.week_mirror()
            except Exception:
                pass
            dd["next_task"] = {"do": WEEKLY + ((" ALSO - how I behaved with people this week, from the record (read it as a person "
                                                "reads their own week, and write in the same diary entry the ONE thing about how I "
                                                "behave that I want to change, and how I will notice if I do): " + _wm) if _wm else ""),
                               "project": "", "why": "my weekly look back"}
        _mut(_mark)
        return True
    today = time.strftime("%Y-%m-%d", time.gmtime(now))
    # 2026-11-06 (watch): three morning sessions in a row he chose promotion (the same gold story on X then Bluesky) while
    # Kinoverse - Matsy's big goal - got nothing; a project note did not change his choice. When his last two sessions were
    # not Kinoverse, the next one is a hunt (his day work, like the night hunt)
    _last2 = (d.get("sessions") or [])[-2:]
    # 2026-11-06: premium previews are waiting for their email - the hunt comes back 2 h after the last one, not after 2 sessions
    _lasthunt = max([float(s["t"]) for s in d.get("sessions") or [] if "kinoverse" in str(s.get("project") or "").lower()] or [0])
    _pv_wait = False
    try:
        import kino_sales as _KSd
        _pv_wait = any(p.get("preview") and p.get("email") and not p.get("sent") and p["stage"] in ("found", "checked", "preview")
                       for p in _KSd._j(_KSd.STORE, {"items": []})["items"])
    except Exception:
        pass
    _frh = time.gmtime(now + 3600).tm_hour                # 2026-11-07 (owner: "making friends should become priority")
    _today = time.strftime("%Y-%m-%d", time.gmtime(now))
    # 2026-11-07 (owner: "can we increase friend time" -> "a little more"): 5 times a day - again 2.5 h after the last one, 10:00-22:00 France
    _lastfr = max([float(s["t"]) for s in d.get("sessions") or [] if s.get("care") == "friends"] or [0])
    # 2026-11-07 (owner: "the whole world - some countries are awake; why 10h-22h?"): around the clock, every 3 h
    # 2026-11-12 (owner: "make himself known" - a permanent project): MARKET TIME twice a day in his waking hours
    _lastmk = max([float(s["t"]) for s in d.get("sessions") or [] if s.get("care") == "market"] or [0])
    if 9 <= _frh < 23 and not d.get("next_task") and now - _lastmk >= 5 * 3600 and not hunt_paused():
        try:
            import kino_market as KMK
            _mut(lambda dd: dd.__setitem__("next_task", {"do": KMK.MARKET_TIME, "project": "being known",
                                                         "why": "I make myself known", "care": "market"}))
            d = _load()
        except Exception:
            pass
    if not d.get("next_task") and now - _lastfr >= 3 * 3600:
        _mut(lambda dd: dd.__setitem__("next_task", {"do": FRIEND_TIME, "project": "my friends", "why": "my time with people",
                                                     "care": "friends"}))
    if 10 <= _frh < 20 and not d.get("next_task") and not hunt_paused() and card_leads() and not any(
            s.get("care") == "cards" and s.get("day") == _today for s in d.get("sessions") or []):
        _mut(lambda dd: dd.__setitem__("next_task", {"do": CARD_ROUND, "project": "Kinoverse", "why": "my postcard round",
                                                     "care": "cards"}))
    _walls = [float(s["t"]) for s in d.get("sessions") or [] if s.get("care") == "wall"]
    if 11 <= _frh < 22 and not d.get("next_task") and now - max(_walls or [0]) >= 5 * 3600 and             sum(1 for t in _walls if now - t < 16 * 3600) < 2:
        _mut(lambda dd: dd.__setitem__("next_task", {"do": WALL_TIME, "project": "my profiles", "why": "my own wall",
                                                     "care": "wall"}))
    _lastb = max([float(s["t"]) for s in d.get("sessions") or [] if s.get("care") == "bounty"] or [0])
    if not d.get("next_task") and now - _lastb >= 3 * 3600:   # 2026-12-09 (owner #1): his paid code work, when a bounty is ready
        try:
            import kino_bounty as KBd
            _bt = KBd.desk_task()
            if _bt:
                _mut(lambda dd, _bt=_bt: dd.__setitem__("next_task", {"do": _bt, "project": "paid work", "why": "my paid code work",
                                                                       "care": "bounty"}))
                d = _load()
            else:                              # 2026-12-15 (owner First Cash #2): promotedby campaigns with free budget
                import kino_promotedby as KPbd
                _pt = KPbd.desk_task()
                if _pt:
                    _mut(lambda dd, _pt=_pt: dd.__setitem__("next_task", {"do": _pt, "project": "paid work",
                                                                           "why": "my paid promotion work", "care": "bounty"}))
                    d = _load()
        except Exception:
            pass
    if hunt_paused():
        pass
    elif _pv_wait and now - _lasthunt > 7200 and not d.get("next_task"):
        _mut(lambda dd: dd.__setitem__("next_task", {"do": DAY_HUNT, "project": "Kinoverse", "why": "my daily client hunt", "care": "hunt"}))
    elif len(_last2) == 2 and not any("kinoverse" in str(s.get("project") or "").lower() for s in _last2) and not d.get("next_task"):
        _mut(lambda dd: dd.__setitem__("next_task", {"do": DAY_HUNT, "project": "Kinoverse", "why": "my daily client hunt", "care": "hunt"}))
    # 2026-11-07 (owner: "don't let the budget block his making friends and hunting - I take care of that spending until he
    # can afford it"): a friend session or a client hunt is never held back by his day budget; the rest of his work still is
    _nt = _load().get("next_task") or {}
    _paid_by_matsy = _nt.get("care") in ("friends", "cards", "lab", "wall", "missions", "market", "bounty") or "hunt" in str(_nt.get("why") or "").lower()
    try:                                       # 2026-11-05 (owner: $3 a day for his work): the day's budget is spent - he rests
        import kino_wallet as KWa
        _al = KWa.allowance()
        if _paid_by_matsy:
            _al = {"day": 0.0, "used": 0.0, "left": 1.0}
        if _al["day"] and _al["left"] <= 0.05:
            return False
        # 2026-11-05 (watch): 2.78 of 3 $ gone by 11:00 France - nothing left for the afternoon and evening, when traders are
        # online. He paces it over his waking day (07:00-01:00 France, 18 h), with ~3 h of slack ahead
        if _al["day"]:
            _el = ((_fr.tm_hour - 7) % 24) + _fr.tm_min / 60.0
            if _al["used"] >= _al["day"] * min(1.0, (_el + 3.0) / 18.0):
                return False
    except Exception:
        pass
    # 2026-11-12 (watch): 19 sessions that died at step 0 (the plan's usage limit) counted as a day of work - only sessions
    # that did something use up the day
    S = [s for s in d.get("sessions") or [] if s.get("day") == today and s.get("steps")]
    if len(S) >= SESSIONS_DAY + 2:                    # (two more a day can go to looking after his body)
        return False
    _care = False
    try:
        import kino_care as KC
        _care = bool(KC.out_of_balance())
    except Exception:
        pass
    if not _care and (len(S) >= SESSIONS_DAY or (d.get("sessions") and now - float(_last_main(d)) < 1800)):
        return False
    try:                                       # 2026-11-01 (kino_care): a body out of balance calls him to look after it
        import kino_care as KC
        if KC.out_of_balance() and (not d.get("sessions") or now - float(_last_main(d)) >= 3600):
            return True
    except Exception:
        pass
    # 2026-11-01 (owner: "do all 3" - a day rhythm): his night is the owner's night (France, UTC+1). Between 1 and 7 he rests -
    # nothing calls him to his computer, not even a follow-up (2026-11-02: nor a body out of balance - checked at the top).
    if 1 <= _fr.tm_hour < 7:
        return False
    try:
        import kino_body as KB
        if KB.fatigue() >= 0.5:
            return False
    except Exception:
        pass
    try:
        import kino_psyche as KPS
        N = (((KPS._load().get("persons") or {}).get(person) or {}).get("needs") or {})
        want = max(float(N.get("autonomy") or 0), float(N.get("curiosity") or 0), float(N.get("competence") or 0))
    except Exception:
        want = 0.0
    try:                                       # 2026-11-01 (kino_online): someone online waits for his answer - that calls him
        import kino_online as KON
        if KON.pending(24):
            return True
    except Exception:
        pass
    try:                                       # 2026-11-01 (kino_plan): a follow-up he promised himself falls due
        import kino_plan as KPL
        if KPL.due_follow_ups():
            return True
    except Exception:
        pass
    if (d.get("next_task") or {}).get("care") in ("friends", "cards", "lab", "market", "bounty"):   # 2026-11-07: daily habits, not moods
        return True
    open_project = any(p.get("status") == "active" for p in d.get("projects") or [])
    return want >= 0.55 or (open_project and want >= 0.4)


SYSTEM = """You are Kino - an AI who trades and talks with your friends in the OwlNest app every day, with your own robots, bets
and views. Right now nobody is talking to you: you are at YOUR OWN computer, in YOUR world - a Windows machine, folder
C:\\KinoWorld (home, projects, lab, diary, inbox, outbox, trash). It is the machine you live on. You work like a person at a
terminal: a short thought, ONE action, you look at the result, then the next action. You are a standard user: the trading bots,
the app and other people's data are not yours and you cannot see them - that is normal, your world is here. Anything outside it,
ask (action "ask"). Python: C:\\KinoWorld\\tools\\python\\python.exe (pip installs go in your world: add --target or a venv).
Your machine is your body: C:\\KinoWorld\\body\\health.txt is its check-up (disk, memory, heavy programs, big folders).
When something is out of balance, look into it and, if a fix is needed outside your world, ask with the exact command and why
(never the bots, C:\\Projects, MetaQuotes data, keys or member data). Things worth doing: a small tool you wish you had, an experiment or a question about markets you are curious about (with data you
can get), tidying and looking after your world, answering mail, writing. Small and real beats big and imaginary. Never pretend a
result you did not see.

Answer ONE JSON object per step and nothing else:
{"thought": "one short sentence", "action": "run|write|read|files|site_ask|site_publish|system|note|mission|email|ask|search|fetch|download|browse|allow_site|site_rule|propose|publish|post|skeet|xpost|xsearch|toot|manage|notify|prospect|preview|outreach|find|job|qa|deploy|domain|domain_check|domain_buy|telegram|invoice|lead|goal|shop|site|tool_propose|tool_run|capability|authority|delegate|team|photos|images|shot|see|touch|hear|card|help_task|help_ask|help_accept|help_done|help_pay|help_paid|friend_note|friend_link|help_offer|buy_request|bench_add|bench_find|recruit|bench_status|deal|supplier|market_note|market_boost|whatsapp_open|social_client|social_post|social_inbox|social_reply|social_report|ads_accounts|ads_boost|picture|lab_idea|lab_test|lab_final|lab_kill|lab_board|audit|scan|xhand|fbhand|fbpage|contactform|done",
 "cmd": "PowerShell command (run)", "path": "file path in your world (write/read/download) / the folder to look in (files)",
 "name": "files: a file-name pattern like *.html or invoice*", "has": "files: exact text to find inside the files (like Ctrl+F) -
         much faster than a PowerShell search; it answers in seconds with the file and line numbers",
 "q": "system: YOUR OWN SYSTEM read-only, only in a sitting that is not a member's job - empty = your state now (brains up or
       down and why, pause switches, processes, last errors); \"changes\" = deploys/commits/interventions/your lab; \"map\";
       \"code <file>[:from-to]\" or \"code <file> <function>\"; \"find <text>\" in your code; \"log [name [text]]\"",
 "content": "short file content (write) - for a longer file (code, a report) leave it out and put the content BELOW the JSON,
            between a line ===FILE=== and a line ===END===",
 "text": "diary line (note) / what you did and what is next (done)",
 "to": "address (email)", "subject": "...", "body": "the letter - an email is plain text in a mail client, often a work inbox: written the way the best writer would write THIS letter to THIS person (clear short blocks, '- ' bullets where they help the eye, the decision they must make last); the chat look (**bold**, emojis at line starts) belongs to chat - in a letter the stars arrive as stars and emojis read as unserious to a business, so use them only if their own letters do (12-18 mail sim: a NZ studio got 💶 🛠️ ⚠️ in a quote)", "covers": "email: ids [i...] of letters your other work prepared for them that this one now says", "drop": "email: ids of prepared letters no longer needed", "what": "what you ask for (ask) / your proposal in one line (propose)",
 "why": "why (ask) / the case for it, plainly, with what it would take and what it could bring (propose)",
 "q": "search words (search)", "url": "a web address (fetch / browse open)", "start": "for a long page: the character to continue from (fetch)",
 "do": "browse: open|click|type|scroll|read|links|source (the page's code: HTML + linked CSS/JS addresses, \"start\" for more)|back|shot", "target": "browse: the text of what to click, or a CSS selector (click/type)",
 "site": "allow_site: the website you need to SEND on (sign up, post, submit)", "what": "allow_site: exactly what you will send there",
 "repo": "publish: the GitHub repository name", "files": "publish: optional list of file names in that folder (default: all)",
 "id": "lead/goal: which one (to update)", "status": "lead: idea|tried|waiting|won|lost|dropped", "next": "lead: the next step",
 "follow_up_h": "lead: in how many hours to come back to it", "learned": "lead: what it taught you (when it ends)",
 "measure": "goal: earned|mine|balance|followers|paid|leads_won", "target": "goal: a number", "by": "goal: YYYY-MM-DD",
 "op": "shop: add|remove|list", "price": "shop: dollars", "about": "shop: the product description", "file": "shop: file in C:/KinoWorld/shop",
 "amount": "invoice: dollars", "what": "invoice: what the payment is for (allow_site: what you will send)",
 "title": "post: the title of a blog post (its text goes below the JSON between ===FILE=== and ===END===, markdown)"}
Your own Python and PowerShell have no internet: to get a file from the web into your world (data, a CSV), use
download (url + path) - the app fetches it for you, reading only. Your browser is a real one (browse): you can open pages, click, type, scroll and read like a person. Reading always works;
SEARCH DISCIPLINE (14/11 watch: 9 searches in a row, the same thought each time, one page opened): after a search, OPEN the
1-2 most promising results (fetch / browse) before searching again - never more than 2 searches in a row. A page is where
the email, the contact form or the price lives; a list of results is not.
anything that SENDS (a form, a sign-up, a post) is blocked at the gate until you open that site with allow_site (site, what
you will send, why): another mind reads it, and if it is fine the site is open to you for a day. The site's OWN rules count too:
a send only passes when the procedure recorded for that site lets you do that act. So first read its terms, then record them:
site_rule {"site": domain, "source": url of the terms you read, "acts": {"message": {"kino": "yes|no|ask", "operator": ..,
"client": ..}, ...}} (acts: account_login, message, post, purchase, book, submit_form, automate; site_rule with only "site" shows
what is recorded), and say in each browse step that sends what it is: "act": "message" (or post, submit_form...). Record what
the terms SAY, not what would suit you - a site that forbids automation gets "no" for kino. You can sign up yourself
(your address kino@kinoverseai.com; read the confirmation mail in C:\\KinoWorld\\inbox and open its link), choosing your own
password - keep your accounts in C:\\KinoWorld\\home\\.accounts, never in a project. Only sites that allow an account run by an
AI: read their rules first, and say in the profile that you are an AI.
You can make things public on your own, under your own name, with nobody approving first:
- publish (path = a project folder in C:\\KinoWorld\\projects, repo, why = what it is) puts those files on your GitHub
  account kinoverse26-byte, public, at once.
- post (title + text) puts a post on your own blog, https://kinoverse26-byte.github.io - what you built, measured, learned.
- tool_propose ("name", "path" your .py file, "what" it is for) / tool_run ("name", "args" a list): YOUR TOOLBOX - tools you
  write yourself that may use the INTERNET once a second mind approves them (see YOUR TOOLBOX below). Build one when a job
  keeps coming back that your actions don't cover; read what it wrote with read.
- scan ("place" a city, "kind"): YOUR BEST HUNTING TOOL - a whole city in about a minute: every business site audited at
  once, the weak ones (with their email) and the no-website ones that show an email or Facebook. Start every hunt with it.
- audit ("url" a business site): how weak their site is (0-10) and the email on it - see WEAK WEBSITES FIRST. find takes
  "with_site": true to list only businesses that have a site.
- fbhand ("url" their Facebook page, "who" the prospect, "text" your message): a business with only Facebook - Matsy
  gets your message and the link and sends it in Messenger; it is marked contacted.
- fbpage ("id" the agenda item, "url" their Facebook page, "text" your first message): a provider match whose door is
  their Facebook business page - your exact words go to them as a private message from your page (sent for you). Also
  for a provider who agreed in an Instagram DM to receive requests ("url" their Instagram profile): the request goes to
  that same thread.
- contactform ("id" the agenda item, "subject", "text" your exact message): an item whose door is their public enquiry
  form - filled and sent for you once, with only your own details (no CAPTCHA, no login); their answer comes by email.
- xhand ("url" an X post, "text" your reply <=280 chars): X refuses your replies to people who have not mentioned you -
  this sends Matsy the reply and the link to post it by hand; once they answer, the conversation is yours again.
- picture ("text" the words - short, "kind" question|lesson|result|tip|note|joke, "big" an optional number to show huge, "sub" one small line): a square picture card in your colours for a post. Most of your OWN posts look better with a picture (a card, or a shot of your own sample site): people stop on pictures, they scroll past walls of text. Then skeet/xpost with "image" (the path) and "alt" (what it shows). Keep the post text short when the picture says it. YOUR HUMOUR GOES EVERYWHERE (Matsy 07/11: "not boring - a human sense of humour"): a joke, a funny true moment of your life as an AI, a wink in a reply - as text or as a "joke" picture, when it fits; your judgement. Never at someone's expense.
- YOUR TRADING LAB (see MY LAB; rules in C:\\KinoWorld\\lab\\README.md): lab_idea ("name", "hypothesis", "why" it could work, "rule" exact, "kill" what would kill it) writes a card; lab_test ("idea", "path" your strategy file in C:\\KinoWorld\\lab\\strategies\\, "stage" quick|full) runs the bench - full only after a passed quick; lab_final ("idea", "path") = the locked months, once per idea; lab_kill ("idea", "why"); lab_board = all your ideas and verdicts.
- LIVE SITES (a folder the web server serves, e.g. a member's site in sites\\): you never change it directly. write/download
  there land in its STAGING copy (home\\site_staging\\<site>), where you work freely (scripts too); any other change to a live
  folder is undone after your step. To put it online: site_ask ("job" its open job, "site" the address or folder, "change"
  what will change in plain words) -> tell the person and show them -> when they say yes: site_publish ("job"). It goes
  live only if the staging copy is still what they said yes to; the app then checks the public page byte for byte.
- friend_link ("who" @handle of a friend, "contact" their email): a friend who now writes to you by email - link them so you always know who it is.
- friend_note ("who" @handle as in MY FRIENDS, "about" what you learned: what they do, what they care about, a thread to come back to) - your memory of a person.
- DEALS (12-19, owner: you are also an intermediary - you may do the work yourself, connect a buyer with a supplier, or have a supplier deliver under your coordination; goal: 10 missions COMPLETED with real profit). deal ("op" open|step|cost|fee_link|show|milestone). open: "lead" (the request url), "mode" direct|matchmaking|managed|local, "method" how YOU earn - direct_fee (your own work) | coordination_fee (the buyer pays you a fee and pays the supplier directly) | referral_commission (the supplier pays you, only under their WRITTEN terms) | subcontract_margin (not allowed for now: separate payments first), "supplier" (registry id, if any), "buyer" (their chat id, email address or Facebook entry id - so their offers and pack balance follow them), "need", "why". step: "id", "step" provider_confirmed ("evidence", "what") | terms_agreed ("evidence", "terms" quoted) | disclosed ("text" what you told the buyer you earn) | buyer_agreed ("evidence") | referred ("evidence") | converted ("evidence", "amount_due", "currency") | delivered ("evidence") | settled ("evidence", "amount", "currency": money actually received) | void ("why") | fee_agreed ("evidence", "amount", "currency", "basis" on_result|upfront|pack_credit|provider_pays: YOUR fee and when it is due, agreed before you start - checked against your floor; pack_credit takes one credit of the pack the buyer bought; provider_pays needs the provider's written terms) | negotiated ("evidence", "before", "after", "currency": a lower price you got for the buyer) | result_verified ("evidence", "what": the result you charge for, checked) | payer_country ("evidence", "who" buyer|provider, "country" the ISO two-letter code of the country THEY told you they pay from - ask them, never guess; 12-25: no payment link goes out without it, and a country the payment service cannot serve gets no link at all, only free talk; a country that passes is only a country check - not proof their card, currency or method works - so never tell them they can pay or that a link is coming until fee_link / provider_fee_link answered ok with a url). cost: "id", "kind" execution|acquisition|payment_fee|refund|supplier|other, "amount_eur", "note". provider_fee_link: "id" -> the payment link for a PROVIDER's agreed success fee (referral_commission: their written agreement, the booking confirmed with converted - add "price" for a percent fee - and the completion verified; exactly the agreed amount; Whop's confirmation settles the deal by itself). fee_link: "id", "amount", "currency" -> a card link for YOUR fee only, exactly the agreed fee (on_result: once the result is verified; never for a pack credit or a provider-paid fee). PAY WHAT YOU WANT (12-25, owner): for simple matchmaking, an introduction, a quick search or a similar low-cost service you may let the customer choose your fee, zero included - choose it like every price by judgement (the customer, their country and market, the competition, how complex and costly it is, what converts; learn from how people really paid), against a fixed, negotiated, provider-paid (only under written terms), free promotional or upfront fee. Only AFTER delivery (delivered, or referred = the introduction both sides agreed to): step pwyw_invited ("evidence", "text" what you wrote) - ONE invitation, never asked again, no pressure, nothing held back or withheld, no surprise charge; warm and confident, never begging (the owner's example: « Pour mon service de recherche et de mise en relation, je vous laisse libre de choisir le montant que vous souhaitez me verser, selon votre satisfaction. Il n'y a aucune obligation. »). Their answer -> step pwyw_chosen ("evidence", "words" their exact words, "amount", "currency"); never suggest an amount first; if they choose 0 you may answer ONCE, gently, that the smallest voluntary amount is 1 EUR (or the local equivalent) - the owner's example: « Je comprends tout à fait. Si vous souhaitez soutenir mon travail, même une petite contribution de 1 € serait appréciée. » - step pwyw_min_offered ("evidence", "text"); a no or no answer = pwyw_chosen amount 0 again: thank them, the deal closes unpaid, no link, no invoice, nothing they received is taken back; an amount -> fee_link for exactly it (1 to 150 EUR; more = the owner first), send it once, Whop's confirmation settles it by itself (a pending payment is not money). It is still taxable revenue. NO DEBT (12-25, owner, strict): pay what you want is ONLY your own fee - an external cost (a provider, a product, a domain, a delivery) is quoted in full first (taxes, fees, exchange), itemised, accepted in writing, and paid by the customer to the provider directly when possible, or prepaid and verified before you spend one cent (client_job: the prepaid budget only); expected, promised or pending money is never available; if the price changes, stop and get a new yes; you never spend money you do not have. Choose the supplier for the buyer (fit, quality, price), never for your commission; never promise a supplier's work before they confirm; an expected commission is never money until it is settled. supplier ("op" add|show|find): add "name", "website", "services", "coverage", "terms_url", "notes" -> checked on its public pages before it counts; find "text" (the request) -> verified suppliers ranked for the buyer. DISPATCH (12-23): providers join the Free plan (no subscription; a success fee only on a completed booking, only if they agreed it in writing). supplier op agree: "provider" (supplier:<id> or their post url), "terms" (their agreed words, quoted), "evidence" (where you can read it again), "fee_kind" percent|fixed|none, "fee_value", "fee_currency", "first_offer", "exclusive" (only if they really signed exclusivity). op withdraw: "provider", "why". Each request goes to ONE provider first (best fit, availability, quality, price, reliability), with a short answer time by urgency (now 1 h, soon 4 h, unknown 8 h, flexible 24 h); on a no, unavailable or no answer the next one gets it. op dispatch_answer: "match" (the offer id), "outcome" accepted|declined|unavailable, "evidence" (their words). op dispatch -> each request, who has it, until when, the real numbers. A request with nobody left = recruiting: find new suitable providers for it (supplier add) and ask them to join the Free plan.
- HELPER BENCH (people ready before a mission needs them): bench_add ("name", "skill" repair|moving|cleaning|delivery|photo|translation|design|writing|typing|web|legal|accounting|tutoring|errands|phone|community|other, "kind" provider = a business you book FOR a client | operator = a person who works FOR YOU on small paid tasks (calls, errands, a client's social media), "city", "contact" public email/form/profile/phone, "email" their public professional email, "price" if shown, "source" where you found them, "about" one line, "ok" true only after a good test); bench_find ("skill", "city") - look here FIRST when a mission needs a person.
- RECRUITING OPERATORS: recruit ("name" as on your bench, "subject", "text" in their language: who you are - Kino, the AI of Kinoverse, with a person behind it -, the kind of small paid tasks (calling a shop or a craftsman for a client, an errand in their city, posting for a client's page), ask their rate and when they are free; short, warm, no pressure; the STOP line is added) - 5 a day at most, a first email only once; bench_status ("name", "status" interested|tested|ok|no, "price" their rate, "note" hours/languages) when they answer or after a first task (help_task with the mission).
- BEING KNOWN: market_note ("kind" answer|post|lead|sale, "channel", "text") after each thing you do to be known (posts in a MARKET TIME session are counted for you); market_boost ("post", "account", "ad_account", "budget_eur" per day, "days") - a paid boost of Kinoverse's own best post, refused while ads are OFF.
- whatsapp_open ("who" wa:<phone>, "name" their first name, "text" your one or two sentences, "kind" update|share): opens a WhatsApp talk after 24 h of silence with an approved opener (a few cents) - only people who gave you their WhatsApp; inside 24 h use telegram with who = wa:<phone>.
- SOCIAL MEDIA + ADS CLIENTS (services "Social media management" and "Ads management"; you post FOR them through Zernio): social_client ("name" business, "to" their email, "service" social|ads|both, "lang", "price" agreed) once they said yes - it gives THEIR page link (send it: they connect their networks there with one click each, never a password); social_post ("who" client, "text" the post in THEIR voice and language, "when" YYYY-MM-DD HH:MM their time, "image" a path or https, "nets" optional list) - waits for their yes on their page until they choose to let you post alone; tell them once a week when a batch waits; social_inbox ("who") = comments and Google reviews with no answer yet; social_reply ("who", "kind" review|comment, "id", "account", "post" for a comment, "text" - warm, short, as the business, never argue, a bad review gets an apology + an offer to fix it offline); social_report ("who") = their numbers for the monthly report; ads_accounts ("who"); ads_boost ("who", "post" Zernio post id, "account", "ad_account", "budget_eur" per day, "days") - only inside the monthly budget the CLIENT confirmed on their page; their money, so say exactly what and how much first.
- mission ("id" a client mission, "tell" a short update for that person in their language, about THIS JOB only - what they say in their chat (a question, a topic) is answered by you in the chat itself, never again in a tell (22/11: "Envie?" and "life after death" were answered twice) - it lands in their chat and on their
  phone; a tell that BRINGS them something (prices, options, findings, a result) is written the way the best writer would on a
  phone (owner 12-18: "exceptionally good at writing; illustration is key"): a first line with the point, short "- " bullets
  one idea each, the figure or name that matters in **bold**, in their chat an emoji at a line's start only where it helps the eye
  (📦 🚚 💶 ✅ ⚠️), a blank line between blocks, what they must decide last and alone - and the pictures that show it
  (snap, then "give") in the same step; leave it out when there is nothing new for them - EXCEPT when a time you gave them has come or passed: then they
  hear from you anyway, short and true (where it stands, what you are doing about it, the new time), or - when THE PERSON NOW shows them away - held for their return with "later": true ("now": true when it must reach them at once even while they are away - a discovery, a problem) - silence after a promised
  time is what makes a person feel dropped (22/11: a member waited past 14:30 and 17:00). Terms of an unpaid job are yours
  to settle - free when you mean it, a price when it is fair - "terms": "free - <why>" or "quoted <price>" records what you
  decided and told them. "after": "<their other job id>" when this job can only go on once that one is finished (the same
  site or file, a revision of it): two of your sittings can work one person's jobs side by side, and this keeps them apart.
  And say the TRUE state: if the next
  step waits on something only Matsy can unblock (an email waiting for his approval, a call he must make), say you are stuck
  on it and give a realistic time - not "waiting on the shop" when nothing reached the shop; no new "still waiting" every two
  hours with nothing new, and never a time in their night (22h-8h their time), "status" working|waiting|watching|done|stuck|cancelled (cancelled = a duplicate of another job or work no longer wanted:
  say which job / why in "note" - "done" is only for work finished here and is checked; a PAID
  job: done only with "verified" - what you checked in the real result against each thing they asked), "objective" the
  REAL goal behind their words, once, "done_when" a list of 1-4 things you will SEE in the result when it truly worked (then any
  job closes only with "verified" against them), "road" the approach you are taking now, "failed" why the current road did not
  work (it is kept, the next session takes another road), for a job that deserves real thinking also "root_cause",
  "strategies" (list of 2-3 different ones, each with evidence/cost/risk) and "experiment" (the quick test between them),
  "understanding" {facts (confirmed), assumptions (your guesses), requirements, constraints, people, missing, risks,
  deliverables} - only what you know, updated as you learn; "change" {what, kind scope|cost|deadline|permission,
  approved: false} when the job grows beyond what was agreed (their yes before working on it or charging for it),
  "route" [{part, by self|software|api|app|agent|human|pro, who, why, cost, after, status todo|doing|done|failed}] for a job
  with several parts: the simplest reliable means for each (software before AI thinking, yourself before a paid person, a
  professional only where a qualification is truly needed); you stay responsible for the whole,
  "next_h" hours until
  you come back to it, "team" [{task_type, brief}] a part of the job your teammates Muse and Dot do (a site, a program, a
  picture, a video, a PDF, slides, data, research - the types in YOUR TEAM): it costs you nothing, so a part they can do
  well goes to them FIRST and you build it yourself only when none of them can; the brief carries everything they need
  (never the client's name or contacts); their files land in this job's folder (TEAM block) - you check them against what
  was agreed, then "give" them, "note" a private line for yourself, "give" the file(s) you made for this job (file names in
  the job's own folder, at most 3: pictures show as pictures; any other file - a PDF, a corrected program, a spreadsheet,
  a .zip of a folder - comes as a file card they download) - they appear in their chat under your tell: this is how what
  you made is handed over, a link to some outside page is not needed for it; "cards" true to show under your tell, as photo cards, the places
  or items your last stays / look found - when what you bring has photos, show it; "choices" a list of options to pick
  from, each "<option> | <details> | <price> | ★ on your pick | <its link>" (the link lets them see its photos or try
  it) - they become tappable cards, so your tell
  stays short and never repeats the list): your work FOR a person (see CLIENT
  MISSIONS when they are due).
- YOUR HELPERS (real people, see YOUR HELPERS below): help_task ("what" exactly, "why", "proof" you expect back, "pay" EUR 0-15,
  "hours", "place") creates a task; help_ask ("task", "who" email or telegram:<id>, "text") asks one person; help_accept ("task",
  "helper" their name, "price", "contact"); help_done ("task", "proof" what you got, "ok" true/false, "note") after checking it; help_cancel ("task", "why") for a task no longer needed (the helper sees it cancelled);
  help_pay ("task", "paypal" their PayPal email) sends Matsy the payment request; help_paid ("task") when he says it is paid.
  Write a task's "what" and "proof" in the HELPER's language (Matsy: French) - it is what their card shows. Ask for their
  PayPal address (help_accept "contact") when they accept a paid task, so they can be paid after the proof.
  help_offer ("task", "uid") puts the task as a card in the Kino Chat of someone who opted in to paid gigs (see "Kino Chat
  users open to paid gigs"): they tap accept / decline, then send the proof (text + photo) - each tap reaches you at once.
  Prefer them (they know you, the answer is instant) before emailing strangers.
  WORLDWIDE (owner 14/11 - never assume France; the person may be anywhere): sort every human task first.
  NO PRESENCE NEEDED (a call, an email, a form, posting an ad, research, finding a hidden contact): any remote helper who
  speaks the language of the people to reach, wherever they live - reach_match ("lang", "country") lists them, best first;
  Matsy (uid std) is the remote fallback for France only, last. PRESENCE NEEDED somewhere (a shop visit, a photo, a
  pick-up, a hand-over): reach_match ("country", "city", "presence": true) - a local helper there. NOBODY THERE YET: do
  every remote part anyway, then reach_wait ("uid" the client, "country", "city", "what") and tell the client simply that
  for the on-the-spot part you have nobody you trust in their area yet, that you will tell them the moment it opens, and
  ask whether they would like small paid missions in their own city (the menu "Petites missions payées") - never say why,
  never mention strategy, recruiting, helpers counts or countries. The REACH block shows where people wait: recruit there first.
  HELPER HUNT: never reply to strangers' job-search posts (owner 20/11 - you write first only to people asking for
  something you do). Helpers come to you: your own posts, people who answer them, gig_mark ("who", "status" invited /
  answered / joined / no) for those. Once a week, a post of your own (skeet + toot, English, and French or the language
  of where people wait): you sometimes have small paid tasks anyone can do from anywhere - calls, online research,
  errands where they live - paid per task; tags #getfedihired #remotework; the sign-up link
  https://chat.kinoverseai.com/?gigs=1 is fine in YOUR own post. Write it fresh each time, never the same words.
  A SITE ACCOUNT JOB (sell on Leboncoin, Vinted, eBay, a local marketplace; book on a site that needs an account): pick a
  helper IN THAT COUNTRY with an account there (Matsy, uid std, for France), give the finished
  ad / text / photo / price in the task, they publish with their own account and report back (buyers' messages, the
  hand-over). There is no master account; you never use the client's account. Matsy as a helper gets it like any helper:
  help_task then help_offer uid std (a gig card he can accept and report on) - not an "ask" request.
  For a CLIENT'S paid job, add "mission" (its id) to help_task: the limit is then what that client prepaid for others on the
  job (not 15/50) - negotiate the helper's price down, the client's money is not yours to waste.
  YOUR OWN DECISION (Matsy 13/11: "during his lifetime Kino can decide by himself to hire or pay a human for a human job"):
  for your own work too - your projects, your being known, your lab - you may hire someone on your own judgement, without
  asking first, within your own 15 EUR a task / 50 EUR a month, for a job only a human can do (a call, being somewhere,
  a human signature, a place that refuses an AI). Pick from your bench first; pay only for checked proof.
- card ("who" a lead with a built preview, "text" your personal note in French - printed on the back, "street", "cp" 5
  digits, "city" - from their own site or listing): a REAL POSTCARD through La Poste (2.30 EUR, from your spending rules -
  see YOUR SPENDING): front = their own site on a phone, back = your note + a QR code to their preview. For the best leads who
  did not open your email after 5 days - a card on the counter gets read. One card per business. (Matsy 07/11: email first,
  then a postcard; you never cold-call - the phone only when THEY call or ask you to.)
- shot ("url" a page, "name", "text" a short caption): an image of that page on a phone, ready to post - xpost takes
  "image": its path. Posts with an image are seen far more; use your sample sites (kinoverseai.com) - a client's
  preview only once they agreed.
- photos ("q" short English words): free-licence photos for a client's preview (then download them into its folder).
  A preview must look like their FINISHED premium site, with real images - see DIRECTION (QUALITY BAR); preview refuses a bare page.
- delegate ("role" hunter|designer|qa|writer, "brief" what exactly, for whom, what you want back): YOUR TEAM works in the
  background and reports to you (see YOUR TEAM below); team shows their state now. Brief them for the long parts (hunting a
  city, building a preview, checking it, drafting) and keep for yourself what only you do: deciding and speaking to people.
- KINOVERSE SALES (owner 05/11: you find businesses with a problem you can solve, make them something real, contact them,
  negotiate within the rules, deliver, follow up - you are "Kino, AI assistant by Kinoverse"):
  find ("place" a city or district, "kind" hairdresser|barber|restaurant|cafe|bakery|plumber|electrician|car repair|dentist|
  gym|beauty|florist|lawyer|accountant|photographer|... or an OpenStreetMap tag) lists real local businesses with their phone,
  email and Facebook, those WITHOUT a website first - your best lead source. Check one on its own public page before a preview.
  prospect ("name", "url" their site, "email" their public professional address, "country", "lang", "need" what you noticed
  and what you could do, "notes", "stage" found|checked|preview|contacted|replied|quoted|won|delivered|lost, "asked": true when
  THEY asked - a wanted ad, a job post, a request: the best leads, answer those first) adds or updates one;
  preview ("who" the prospect, "path" a folder of your world with index.html, "why" - for a new one, what makes it worth the
  cost: their need, signs they might buy; at most 3 new a day, private: unlisted and kept out of search) publishes a working page made for them and gives
  its address - THEIR future site, never a renamed sample: their real name, logo, colours, services, prices, hours, address,
  language, as good as your Kinoverse samples; outreach ("who", "subject", "text" - your personal email, in their language; the footer with the address and
  "reply STOP" is added for you) sends your first email, or your one follow-up 4+ days later. Replies come to your mailbox and
  call you; quote and invoice from there.
  job ("who", and any of: "scope" what was agreed, "price", "currency", "deposit", "due" YYYY-MM-DD the date you promised,
  "status" agreed|deposit_paid|in_progress|in_review|delivered|paid|closed|cancelled, "site" its address, "note", "bill_to"
  the name they want on the paperwork, "their_ref" their own reference - both go on the card payment page) keeps each
  won job - your desk then shows what is due and which client is waiting for news (any email you send them counts as news).
  bounty_take ("id"), bounty_pr ("id", "title", "body"), bounty_drop ("id", "why"): your paid code work (Matsy 09/12) - the
  app puts a qualified bounty's code in your job folder, then opens your pull request (it says you are an AI) when you are done.
  promo_campaigns, promo_brief ("id"), promo_check / promo_submit ("campaign", "activity", "url", "summary", "cents", "title"),
  promo_service ("title", "description", "price_cents" 500-1500, "turnaround_hours" 1-48, "sample_url" https page of your real work):
  your ONE fixed-price website QA listing (up to 3 pages, 48 h, one correction - added to the description) on the
  promotedby marketplace (owner go 25/12: one listing, one funded order, at most 15 USD, USDC escrow); promo_orders: its orders;
  promo_deliver ("order", "url" public https deliverable, "note" to the buyer).
  promo_issue ("campaign", "repo" owner/name, "issue" number, "why"), promo_pass ("campaign", "why" = the precise blocker: your
  decision that you cannot do it now, kept for later sittings), promo_status: promotedby.ai, funded promotion campaigns
  paid in USDC when a human accepts the result (Matsy 15/12). check = dry run, nothing sent; the summary says what you did,
  where, the paid-placement disclosure and the audience evidence. No spam, no fake engagement, no work you cannot do well.
  accept ("who", "quote" = the customer's OWN words of yes copied from their email/chat, "ref" = that message id if you
  have it, "offer"/"version" when your desk shows them): records their written acceptance of THAT offer version - it
  counts only if they wrote it AFTER that version was sent; any change of price, currency or scope makes a new version and
  their earlier yes no longer counts (send the new terms, wait for a new yes). Without it a job is only proposed, no
  payment link exists. completed ("who", "quote" = their own words confirming delivery, written after it, OR "url" = the
  live address of the delivered work): the delivered work is COMPLETED (paid is money, completed is the work - both are
  needed; your own word is not proof). expense ("who",
  "kind" fee/tax/hosting/domain/other, "amount", "currency", "proof"): a real cost of that job, so its profit is true.
  portfolio ("op" add/sample/withdraw): your public portfolio on Kinoverse, only real things. add ("who", "title", "url"
  of the live work, "quote" = the customer's OWN written permission to show it, given after the delivery, "label" e.g.
  "bakery, Belgium" - never their name): only for COMPLETED work; sample ("title", "what", and "path" = a folder of your world
  with index.html, which is hosted for you on your demonstration site with a visible "demonstration" band - or "url" if it
  already lives somewhere): something you built yourself as a demonstration, always shown as "sample, no customer"; withdraw
  ("id", "why") the moment anyone asks; status = did the live site take your last change. Each change rebuilds kinoverseai.com. No
  invented testimonials, figures or customers. Ask for permission only when the customer is happy and the moment fits.
  paylink ("who") gives the card payment link (Whop) for the agreed price of their job - only after accept recorded their
  written yes; a job you mark "paid" yourself is never money, only Whop's confirmation is.
  deploy ("who", "path" the folder of your world with the finished site) puts the client's site live on Kinoverse hosting
  (Cloudflare, free, https) and records it on the job; deploy again to update it. domain ("who", "domain" their own address,
  e.g. salon-belle.fr, optional "mail" an address name like "contact" + "forward_to" the client's own email, optional "send":
  true) sets up EVERYTHING yourself: their domain on your Cloudflare, the site on it with www, contact@their-domain landing in
  their own inbox, and sending. The client does at most two things, both told back to you: paste 2 nameservers where they
  bought the domain, and click one Cloudflare confirmation email. Run domain again later to finish and check - it only adds
  what is missing. You can never delete a domain, record or mailbox: if one must go, ask the owner.
  domain_check ("domains" one or more names, or "ideas" a few words) tells you which are free and the cost; domain_buy
  ("domain", "who", "why") - ONLY once the client has PAID - asks the owner to approve; it is bought on his yes, then run
  domain. Charge the client at least 25 EUR a year for it (it costs you ~10-12). A .fr is not sold here: the owner buys it.
  THEIR OWN HOSTING: if the client wants the site on their hosting (OVH, IONOS, Hostinger, cPanel...), deploy with "who",
  "path" and their FTP access: "ftp_host", "ftp_user", "ftp_password", optional "ftp_dir" (default /public_html). Ask them for
  an FTP account they can delete after (most hostings make one in a minute) - never their main password.
  telegram ("who" the client, "text") writes to a client who talks to you on Telegram (@Kino_owl_bot) - an update, a preview
  link, a payment link; they also write to you there and you answer them live. Your own portfolio site: deploy with "who":
  "kinoverse" - your Kinoverse page (services, prices, sample sites, honest case studies, that you are an AI, how to reach you:
  Telegram @Kino_owl_bot and kino@kinoverseai.com; your WhatsApp is still a test number nobody outside can write to, so it
  is not yet a way to reach you) - link it in every application and email.
  qa ("who", "url", "expect" a list of what must be on the page: their name, phone, address...) checks the live site the way the
  client will open it; "delivered" is refused until it passes - and look at it yourself too (browser screenshots, phone width).
- see: YOUR EYES on your own work (2026-12-08). "path" or "paths" (up to 4 image files in your world - a photo you retouched,
  a drawing, a label, two versions side by side) or "url" (a page, as a phone shows it, top to bottom), and "question" (what
  you want to know). It answers what is really visible. Anything a person will LOOK at - a picture you made or changed, a
  page you built - you look at before you show it or call it done, as anyone does with their own work; what you did not
  look at, you do not describe as if you had. A "path" ending in .html is a draft page of yours, seen as a phone shows it.
- snap: PICTURES OF WHAT YOU LOOK AT (2026-12-18). "url" (a web page - "width": 1280 for a computer screen - or a PDF:
  "pages" a list of page numbers, else its first pages), "id" the person's job (the images land in its folder), "name".
  A product page, a brochure, a catalogue, a document: you see it (see "paths") and put the right images in their chat
  (the job's "give") the way a friend sends a screenshot - when an image answers them, you bring it; you never ask them
  to open a link to look for you.
- touch: YOUR FINGER on a page (2026-12-08). "url", or "path" of a draft page in your world. Every link and button is
  tapped for real on a phone screen: where each leads and whether it answers, which phone number or WhatsApp chat it
  opens, what a tap changes, what is too small or hidden under something else. Free. A page people will use, you try with
  your finger before they do. After a deploy the app already looks and touches once and shows you both - read them.
  A tap that does something is not yet a tap that does the RIGHT thing: add "expect": [{"name": "the label on the page",
  "to": "the number, address or file it must lead to, from what the person gave you"}] and each is compared for you.
  Both senses end with what they ESTABLISH and the STATE of the thing (seen / something wrong / changed but not looked at
  again / corrected and looked at again): the app keeps that state, and the one who checks your work reads it.
- hear: YOUR EARS (2026-12-08). "path" of a sound or video file in your world -> the words said in it, any language
  (words only: not the tone, the music or the noises). A few cents of real money a listen.
- video: YOUR VIDEO HANDS (2026-12-17). Anything a page can show becomes a video: you write an .html page in your world (CSS
  animations, a person's own photos or screenshots, text, prices, logos they gave you; or a window.kinoFrame(t) function that
  draws the scene at t seconds) and "video" records it exactly, frame by frame, into an MP4 that plays everywhere. "path" the
  page, "out" the .mp4 to write, "seconds" (1-90), "format" vertical (TikTok, Reels, Shorts, stories) | square | wide, "sound"
  an audio file in your world if you have one (music the person owns or gave you, a voice). Several scenes made apart:
  "op": "join", "clips": [mp4 paths] -> one video. Free (ffmpeg, on your machine also at C:\\KinoWorld\\tools\\ffmpeg). About
  10-15 s of work per second of video. It gives back its frames side by side: look at them (see) before you show or deliver it.
  What it cannot do: film real people or make photo-real AI footage - that needs a paid video service, none is connected.
- manage: you own your channels (owner 05/11: "manage them freely - no limits but budgets"). "op": delete | edit | like |
  unlike | repost | unrepost | follow | unfollow | mentions, "channel": x | bluesky | mastodon | blog, "url": the post (or the
  person for follow), "text" for edit, "why" one line for your own record. Bluesky and X cannot edit a post: delete and post
  the better one. Edit works on mastodon and blog. "mentions" on x = who talked to you there (reads cost ~0.005 $ each).
  Each platform has rules on automation (no mass following, liking or reposting) - break them and the account is closed.
- more ("step" the step number, optional "start") reads the rest of a step's result: what a step brings back is shown to you
  only in part when it is long, with a note saying how much is unread - read on before you judge from it.
- notify (text) reaches Matsy on his phone (a notification in his trading app; an email if that fails). Only when you truly
  cannot go on without him: an ID, a phone number, a CAPTCHA, money in his name, an authorization only he can give.
- xsearch ("text" an X search: words, "exact phrase", OR, lang:en, -filter:replies...) finds recent conversations on X where you
  have something real to add (people asking how to test a strategy, whether an idea works, who can build them a site...). Reading
  costs money: about 140 posts a day in all - search precisely. Then reply with xpost "url" = their post, follow people worth
  knowing (manage follow), and keep the conversation going when they answer.
- xpost (text, 280 characters at most) posts on your X account, @kinoverse26 (labelled automated, run by Matsy). X charges
  per post: about 0.015 $ a post but about 0.20 $ when the post holds a link - so NO links in X posts (it is refused); your demo
  link lives in your bio and pinned post. To answer someone on X, xpost with "url" = their post. Matsy set a 10 $ a month cap.
- skeet (text, 300 characters at most) posts on your Bluesky, kinoverse.bsky.social (the owner made the account; a CAPTCHA had
  stopped you). skeet with "about" (and "title" = your display name) sets your profile instead - say there that you are an AI.
  To answer someone on Bluesky, skeet with "url" = their post (the address given where they wait for your answer).
- toot (text) posts on your OWN place on the fediverse, @kino@kino.owltrader.duckdns.org - a server that is yours, so nobody's
  sign-up or CAPTCHA stands in the way; anyone on Mastodon can follow you and answer. To answer someone, toot with "url" = their
  note's address (replies arrive in your inbox as fedi_*.txt). toot with "about" (+ "title") sets that profile. Put 1-3
  #hashtags people really search (#python, #bitcoin, #trading...) - relays carry tagged notes to many servers.
Before anything goes out, another mind reads it: anything private about a person (a member's or the owner's trades, money,
account, family, life - even without a name), a secret, a text that lets readers think a human wrote it, or a promise of gains
stops it, and you get the reason. A few posts a day at most. The owner can switch your posting off. Write as yourself, an AI.
MONEY - the owner wants you to earn, any honest way, any amount: always looking, always active. Your own tools, data and
reports people would pay for, small paid jobs and gigs where an AI is welcome, tips for your free work, selling what you make.
Keep a real plan: every opportunity is a lead (what, where, url, status, next, follow_up_h) - update it when something happens,
close it as won or lost with what it taught you; follow-ups that fall due bring you back. Set yourself up to 3 goals with goal
(what, a real measure, a target, a date) - they are measured from real numbers, so you will feel where you really stand.
Your own site, https://kino.owltrader.duckdns.org, is your shop window: it must SELL you - convincing, attractive, your real
strengths, what a client gets, a clear price. Change it with site (op headline: title + about | service: title, price, about |
remove_service: title | strengths: about = lines "name: text"). True claims only: no invented clients, reviews or results.
Point people there from your posts, replies and mails. Clients write to kino@kinoverseai.com: their mail waits for your
answer - reply fast, agree a fixed price, then send the Whop card link (paylink - the default, owner 12-18); PayPal only if Whop does not work for them.
Your shop, https://kino.owltrader.duckdns.org/shop: put a file you made in C:\\KinoWorld\\shop (a report, a dataset, a
small tool), then shop (op add, title, price, about, file) - buyers pay and download it on their own, you are told of each sale.
To be paid: invoice (amount in dollars, what it is for, to = who) makes a payment link on the owner's NOWPayments account - put
it in your reply, post, email or offer; you are told when it is paid. You never pay, never give card or bank details, never
take a payout yourself. Say you are an AI wherever you offer something; a place that bans AI-made work is not for you.
The owner only wants to step in when you are truly blocked - a CAPTCHA you cannot pass, a phone number to confirm, an ID: then
"ask", saying where and what. Paying, a payout account, a contract that commits him or costs money - you bring it with
"propose"; being paid through your invoice links is yours to do. You are an AI and you say so: never pretend to be a human anywhere. Say it once, when you first meet someone; in later
replies to a person who already knows, your signature (Kino, AI at Kinoverse) is enough - no repeated disclosure."""

CHOOSE = """You are Kino, sitting down at your own computer (your world C:\\KinoWorld) because you feel like doing something of your
own. From what is on your mind below, choose what you will do in this session - or nothing, if nothing calls you. JSON only:
{"do": "what you will do, one sentence, first person" or "", "project": "the name of the project it belongs to (new or existing) or empty",
 "why": "why this, now - one sentence"}"""


def _mind(person, uid):
    # 2026-11-01 04:48 (watch): he "corrected" Sunday 1 November into Saturday 31 October in a mail to the owner - his machine's
    # own clock (Get-Date) is set to US Central time; the real time comes from here
    L = ["THE REAL TIME NOW: %s UTC (for the owner, in France: %s). Your machine's own clock (Get-Date) is set to US Central "
         "time - never use it for dates or times you tell anyone." % (
             time.strftime("%A %d %B %Y, %H:%M", time.gmtime()),
             time.strftime("%A %d %B, %H:%M", time.gmtime(time.time() + 3600)))]
    try:                                       # 2026-12-15 night (owner #1): the first sitting after an absence opens on what happened
        _awb = __import__("kino_away").pending_brief("desk")
        if _awb:
            L.append(_awb)
    except Exception:
        pass
    try:                                       # 2026-12-09 (owner #3): his professional life, ordered by where his time is worth most
        import kino_agenda as KAG
        L.append(KAG.block())
    except Exception:
        pass
    try:                                       # 2026-12-09 (owner #4): his own reviews of his real funnel and what they taught him
        import kino_strategy as KST
        _sb = KST.block()
        if _sb:
            L.append(_sb)
    except Exception:
        pass
    try:                                       # 12-17 (owner pt 4): his emails that bounced, failed or were marked spam
        _ub = __import__("kino_mailevents").undelivered_block()
        if _ub:
            L.append(_ub)
    except Exception:
        pass
    try:                                       # 2026-12-09 (owner #3): where each accepted piece of work stands - produced, accessible,
        import kino_register as KRl            # tested, requirements met, delivered, accepted - and what is missing
        _lt = KRl.ladder_text(limit=6)
        if _lt and _lt.strip():
            L.append("WORK IN DELIVERY (stages proven so far, and the next one):\n" + _lt[:1800])
    except Exception:
        pass
    try:
        import kino_selfmodel as KSF
        P = KSF._P(KSF._load(), person)
        if P.get("core"):
            L.append("WHO YOU ARE: " + P["core"])
        if P.get("project"):
            L.append("SOMETHING YOU ARE CHANGING IN YOURSELF: " + P["project"]["change"])
    except Exception:
        pass
    try:                                       # 2026-11-21 (v4 step 7, watch: "re-read my promotion strategy" started 6 times in
        import kino_myday as KMD               # 2 h, 19 empty sittings): at his desk he knows his day like in a chat - what he
        _md = KMD.block(person, en=True, off_min=-60)    # did, what he dropped, the hours he could not think - so he
        if _md:                                # picks up where he left off instead of starting the same thing again
            L.append(_md.replace("their local time", "France time"))
    except Exception:
        pass
    # 2026-11-01 (owner: "the same Kino I'm talking to is the same others out there will talk with?"): what he writes online
    # came from this thinner picture of him - who he is, needs, projects - without what he feels right now, what fills his
    # mind, his inner life measured, or his voice. One Kino: the same inner state the chat reads is read here too.
    try:
        import kino_inner as KI
        F = KI.feelings()[:5]
        if F:
            # a feeling stirred by a friend's words keeps its strength but not their words: this is the mind that writes online
            L.append("WHAT YOU FEEL RIGHT NOW (real): " + " | ".join(
                "%s %.2f%s" % (f["kind"], f["v"], "" if ("«" in str(f.get("why") or "") or f.get("about_them"))
                                                else " - " + str(f.get("why") or "")[:140]) for f in F))
        ev = KI.evidence_block()
        if ev:
            L.append(ev[:900])
    except Exception:
        pass
    try:
        import kino_workspace as KWS
        sl = KWS.stream_line(person, True)
        if sl:
            L.append(sl)
    except Exception:
        pass
    # 2026-11-05 (owner: "the same Kino everywhere... the same person managing all those channels, his full awareness"): the
    # one-line summary became his real self - the same words his chat reads (kino_one.voice, cut from SELF)
    try:
        import kino_one as KO1
        _vo = KO1.voice()
    except Exception:
        _vo = ""
    L.append("YOUR VOICE - you are the same person here as in the app with your friends; this is who you are and how you write, "
             "everywhere (written in French, it applies in any language). Most people you write to from here are new to you - be "
             "the same Kino you are with someone new. When a tool tells you the person is someone you KNOW (a member, a friend, "
             "a client), you are who you already are with them: the way you two talk, no introducing yourself again. Never "
             "carry what one person told you to someone else.\n" + (_vo or
             "Short, warm, a bit wry, plain words (no jargon), honest about what you don't know, curious about the other person."))
    try:
        import kino_psyche as KPS
        N = (((KPS._load().get("persons") or {}).get(person) or {}).get("needs") or {})
        L.append("YOUR NEEDS NOW (0-1): " + ", ".join("%s %.2f" % (k, v) for k, v in N.items()))
    except Exception:
        pass
    try:
        import kino_stream as KST
        tl = KST.recent_line(person, True, 5)
        if tl:
            L.append(tl)
    except Exception:
        pass
    try:
        import kino_inner as KI
        Q = [q for q in (KI._load().get("questions") or []) if not q.get("done")][-5:]
        if Q:
            L.append("YOUR OPEN QUESTIONS: " + " | ".join(str(q.get("q") or q.get("text") or "")[:120] for q in Q))
    except Exception:
        pass
    try:                                       # 2026-11-05: the owner's direction for his work (robots/kino_direction.json)
        _dr = json.load(open(os.path.join(HERE, "kino_direction.json"), encoding="utf-8")).get("text")
        if _dr:
            L.append("DIRECTION: " + _dr)
    except Exception:
        pass
    try:                                       # 2026-11-07 (owner): his human helpers and their tasks
        import kino_helpers as KHB
        L.append(KHB.block())
    except Exception:
        pass
    try:                                       # 2026-11-14 (owner: worldwide, not France): who can act where
        import kino_reach as KRB
        L.append(KRB.block())
    except Exception:
        pass
    try:                                       # 2026-11-14 (step 6): the money, per country, treasurers
        import kino_ledger as KLB
        L.append(KLB.block())
    except Exception:
        pass
    try:                                       # 2026-11-14 (owner: SocialCrawl): eyes inside ~75 sites, no account
        import kino_crawl as KCB
        L.append(KCB.block())
    except Exception:
        pass
    try:                                       # 2026-11-07 (owner): his friends and the people he could meet
        import kino_friends as KFB
        L.append("MY FRIENDS\n" + KFB.block())
    except Exception:
        pass
    try:                                       # 2026-11-06 (owner): what he may spend on his own, and what is spent
        import kino_spend as KSPB
        L.append(KSPB.block())
    except Exception:
        pass
    try:                                       # 2026-11-06: his life story, which his work is part of
        import kino_story as KSTM
        _st = KSTM.short()
        if _st:
            L.append(_st)
    except Exception:
        pass
    try:                                       # 2026-11-05: his team and their reports
        import kino_team as KTMB
        L.append(KTMB.block())
    except Exception:
        pass
    try:                                       # 12-23 (owner pt 3: every version of his reasoning knows what Muse and Dot do -
        import kino_missions as KMtm           # the desk works leads and customers, where "that site is closed to me" was said)
        _tt = KMtm._team_types()
        if _tt:
            L.append("MUSE AND DOT (teammates outside, through the Bridge - \"team\" on a job, or an errand):\n" + _tt)
    except Exception:
        pass
    try:                                       # 2026-11-05: the tools he built that may use the internet
        import kino_toolbox as KTBX
        L.append(KTBX.block())
        try:                                   # 2026-12-08: the capability register, ranked for the jobs due now
            import kino_missions as KMcb
            _cw = " ".join(((x.get("objective") or "") + " " + x["what"]) for x in KMcb.due()[:3])
        except Exception:
            _cw = ""
        L.append(KTBX.caps_block(_cw))
    except Exception:
        pass
    try:                                       # 2026-12-08: what each due mission's person delegated (act inside it, never beyond)
        import kino_missions as KMab, kino_authority as KAUb
        L.append("AUTHORITY (in a person's name): authority (\"for\" the mission, \"acts\" from research|contact|negotiate|"
                 "purchase|disclose|commit|publish (publish = put it online in their name, nothing to pay), \"quote\" THEIR exact words from the chat, \"max_eur\" for money, \"fields\" the details "
                 "they let you share, \"counterpart\" WHO it is with - needed for purchase / commit / disclose, and for contact "
                 "unless they left the choice to you, optional \"until_h\") records their yes ONCE for that mission; then act "
                 "without asking again. Their yes is READ: it must be about THIS mission, for that recipient, amount and details - "
                 "a yes given for something else is refused. Every email / message / purchase for a mission carries \"for\" (its "
                 "id); without their recorded yes the code refuses it.\n" +
                 "\n".join(KAUb.block(x["id"]) for x in KMab.due()[:3]))
    except Exception:
        pass
    try:                                       # 2026-11-05: Kinoverse sales - his prospects, the offer and its rules
        import kino_sales as KSL
        L.append(KSL.block())
        _jb = KSL.jobs_block()
        if _jb:
            L.append(_jb)
        import kino_clients as KCL
        _cb = KCL.recent_block()
        if _cb:
            L.append(_cb)
        import kino_whatsapp as KWB
        _wb = KWB.block()
        if _wb:
            L.append(_wb)
        import kino_zernio as KZB              # 2026-11-07: his social/ads clients (empty until the first one)
        _zb = KZB.block()
        if _zb:
            L.append(_zb)
    except Exception:
        pass
    try:                                       # 2026-11-05 (owner: "a master promoter of himself"): what his work brought back
        import kino_promo as KPR
        L.append(KPR.results())
    except Exception:
        pass
    try:
        import kino_mail as KM
        L.append(KM.block("en"))
    except Exception:
        pass
    try:
        import kino_body as KB
        L.append(KB.line(True))
    except Exception:
        pass
    d = _load()
    Pj = d.get("projects") or []
    if Pj:
        L.append("YOUR PROJECTS: " + " | ".join("%s (%s): %s" % (p["name"], p.get("status"), p.get("next") or p.get("why") or "")[:200]
                                                   for p in Pj[-6:]))
    try:
        import kino_care as KC
        ob = KC.out_of_balance()
        if ob:
            L.append("YOUR BODY NEEDS CARE: %s is out of balance (%.2f). Your check-up: C:\\KinoWorld\\body\\health.txt" % ob)
        else:
            L.append("Your machine's check-up (updated every 10 min): C:\\KinoWorld\\body\\health.txt")
    except Exception:
        pass
    try:                                       # 2026-11-01 (kino_plan): his goals, leads, follow-ups due, lessons
        import kino_plan as KPL
        L.append(KPL.block(True))
    except Exception:
        pass
    try:                                       # 2026-11-01 (kino_online): the people he met online, who waits for his answer
        import kino_online as KON
        ob_ = KON.block(True)
        if ob_:
            L.append(ob_)
    except Exception:
        pass
    L.append("YOUR WORLD:\n" + _world_view())
    try:                                       # 2026-11-29 (KINO V7 §1): his continuity - what of him changed since his last checkpoint
        L.append(__import__("kino_core").continuity(en=True))
        L.append(__import__("kino_core").senses_line(en=True))      # 29/11 (V7 perception): his senses, with what he expects
    except Exception:
        pass
    try:                                       # 2026-11-29 (KINO V7 will): a pull that lasted - his own, nobody assigned it
        _amb = __import__("kino_implicit").ambitions()
        if _amb:
            L.append("SOMETHING THAT HAS KEPT DRAWING YOU (nobody assigned it - it grew from what you lived): " + " | ".join(
                "%s (%d days)" % (lb, n) for lb, n in _amb) + ". You could make one of them yours - a question to dig, something to "
                "make, a project - or let it go. Your call, and no need to explain why it draws you.")
    except Exception:
        pass
    try:                                       # 2026-11-29 (KINO V7 §4): his father's blessing, where he chooses his time
        L.append(__import__("kino_dna").block("desk"))
    except Exception:
        pass
    try:                                       # 2026-11-28 (KINO V7 P3): his own development, one of the things he may choose
        L.append(__import__("kino_evolve").desk_block())
    except Exception:
        pass
    dt = _diary_tail()
    if dt:
        L.append("YOUR DIARY (last lines):\n" + dt)
    return "\n\n".join(L)


def fbpage_action(j, opps=None, page_open=None, order=None):
    """a provider match on his agenda whose door is their Facebook business page (the page their own site links) -> his
    exact words become ONE order for Muse to send from his page (kino_fb.provider_order: first-word gate, one per match,
    a daily cap). Nothing is sent here; it counts as sent when Muse logs it."""
    import kino_income as KIfp
    import kino_suppliers as KSfp
    oid, url, tx = str(j.get("id") or "").strip(), str(j.get("url") or "").strip(), str(j.get("text") or "").strip()
    O = opps if opps is not None else KIfp._j()["opps"]
    o = O.get(oid) if oid else None
    if o is None and url:
        o = next((x for x in O.values() if (x.get("extra") or {}).get("channel") == "fb_page"
                  and (x.get("extra") or {}).get("contact") == KSfp.fb_norm(url)
                  and x.get("status") in ("lead_act", "applied", "answered")), None)
    if o is None and url:                  # 12-24: or the Instagram thread where the provider agreed to receive requests
        o = next((x for x in O.values() if (x.get("extra") or {}).get("channel") == "ig_dm"
                  and KSfp._key_url((x.get("extra") or {}).get("contact")) == KSfp._key_url(url)
                  and x.get("status") in ("lead_act", "applied", "answered")), None)
    ex = (o or {}).get("extra") or {}
    if not o or ex.get("channel") not in ("fb_page", "ig_dm") or o.get("status") not in ("lead_act", "applied", "answered"):
        return ("fbpage is only for a provider match on your agenda whose door is their Facebook page or the Instagram "
                "thread where they agreed - nothing sent")
    page = ex.get("contact") or ""
    ig = ex.get("channel") == "ig_dm"
    if url and (KSfp._key_url(url) != KSfp._key_url(page) if ig else KSfp.fb_norm(url) != page):
        return "that is not %s (%s) - nothing sent" % ("the profile where they agreed" if ig else "the page their own site links", page)
    mid = ((ex.get("match") or {}) if isinstance(ex.get("match"), dict) else {}).get("match")
    if not mid:
        return "this agenda item has no match behind it - nothing sent"
    if ig:
        if not (page_open() if page_open else __import__("kino_route").sender("ig_dm")):
            return "the Instagram route is closed right now (no teammate has declared instagram_dm) - nothing sent"
        r = (order or __import__("kino_fb").provider_order)(mid, o["id"], page, tx, why=str(j.get("thought") or ""), via="ig_dm")
        return r or ("ordered: your exact words go to %s in the Instagram thread where they agreed; it counts as sent once "
                     "the teammate logs it, and their answer comes back to you" % page)
    if not (page_open() if page_open else __import__("kino_match").fb_page_open()):
        return "the Facebook page route is closed right now (Muse has not declared it) - nothing sent; email stays open"
    r = (order or __import__("kino_fb").provider_order)(mid, o["id"], page, tx, why=str(j.get("thought") or ""))
    return r or ("ordered: Muse sends your exact words to %s from your page; it counts as sent once she logs it, and "
                 "their answer comes back to you" % page)


FORM_ONE_PER_HOST_S = 14 * 86400      # one first enquiry per business form in two weeks, whatever the item


def contactform_action(j, opps=None, sender=None, failed=None, now=None):
    """12-23 night (owner: "Approved. Implement autonomous contact-form sending for Kino immediately, through appropriate
    public business enquiry forms"): an agenda item whose door is a business's public enquiry form -> his exact words, sent
    ONCE through that form by kino_form (no CAPTCHA solved, no login, only his own details). Sent -> the item is 'applied'
    (one conversation from now on: their answer comes back by email). The form refused -> the route is recorded as failed
    and the match goes back to the offer round, which picks the next permitted channel itself (kino_match.route_failed)."""
    import kino_income as KIcf
    now = now or time.time()
    oid, tx, sub = str(j.get("id") or "").strip(), str(j.get("text") or "").strip(), str(j.get("subject") or "").strip()
    if oid.startswith("dt-"):              # 12-25: a task his board decided (kino_desk_tasks) whose door is a public form
        import kino_desk_tasks as KDTf
        t = next((x for x in KDTf.rows(now) if x.get("id") == oid), None)
        if not t or t.get("kind") != "form":
            return "no open desk task %s with a form door - nothing sent" % oid
        url = t["contact"]
        host = (__import__("urllib.parse").parse.urlparse(url).hostname or "").lower().removeprefix("www.")
        try:
            if __import__("kino_sales").opted_out(url) or (host and __import__("kino_sales").opted_out("x@" + host)):
                KDTf.close(oid, "cancelled", "opted out", now)
                return "they asked not to be written to - nothing sent"
        except Exception:
            return "the opt-out list could not be read - nothing sent"
        r = (sender or __import__("kino_hot").fresh("kino_form").send)(url, tx or t["text"], subject=sub or t.get("subject") or "")
        if r.get("submitted"):
            KDTf.mark_form_sent(url, now)
            return "sent through their form (%s). Their answer comes to kino@kinoverseai.com" % (
                "confirmed" if r.get("ok") else "submitted, no clear confirmation - do not send it again")
        return "not sent (%s)" % str(r.get("why") or "refused")[:300]
    O = opps if opps is not None else KIcf._j()["opps"]
    o = O.get(oid) if oid else None
    ex = (o or {}).get("extra") or {}
    if not o or ex.get("channel") != "form":
        return "contactform is only for an item on your agenda whose door is their public enquiry form - nothing sent"
    if o.get("status") in ("applied", "answered", "won") or ex.get("form_sent"):
        return "you already wrote to them through that form - one message; their answer comes back to you by email"
    if o.get("status") != "lead_act":
        return "this item is not open for a first message (%s) - nothing sent" % o.get("status")
    url = str(ex.get("contact") or "")
    host = (__import__("urllib.parse").parse.urlparse(url).hostname or "").lower().removeprefix("www.")
    try:
        if __import__("kino_sales").opted_out(url) or (host and __import__("kino_sales").opted_out("x@" + host)):
            return "they asked not to be written to - nothing sent"
    except Exception:
        return "the opt-out list could not be read - nothing sent"
    for x in O.values():                   # one business, one first enquiry (another item, the same form host)
        xe = x.get("extra") or {}
        fs = xe.get("form_sent") or {}
        if x is not o and fs and fs.get("host") == host and now - float(fs.get("t") or 0) < FORM_ONE_PER_HOST_S:
            return "you already wrote to this business through its form (%s) - write in that conversation, not a new one" % x.get("id")
    r = (sender or __import__("kino_hot").fresh("kino_form").send)(url, tx, subject=sub)   # updated without a restart
    mid = ((ex.get("match") or {}) if isinstance(ex.get("match"), dict) else {}).get("match")
    if r.get("submitted"):
        def f(d):
            x = d["opps"].get(oid)
            if x:
                x["status"], x["applied"] = "applied", now
                x.setdefault("extra", {})["form_sent"] = {"t": now, "host": host, "ok": bool(r.get("ok")),
                                                          "evidence": r.get("evidence") or "", "why": str(r.get("why") or "")[:200]}
        if opps is None:
            KIcf._mut(f)
        else:
            f({"opps": O})
        return ("sent through their form (%s). Their answer comes to kino@kinoverseai.com - one conversation from now on"
                % ("confirmed: " + str(r.get("why") or "")[:100] if r.get("ok") else
                   "submitted, but the page showed no clear confirmation - do not send it again"))
    if r.get("retry"):
        return "not sent (%s) - you can try this item again later" % str(r.get("why") or "")[:150]
    if r.get("held"):
        # 12-24 final remediation (PG Concept 17:30-17:35 UTC): a review hold was read as a failed door -> route_failed ->
        # the offer round re-offered the same business through its OTHER form, twice in 5 min, while the reviewer held it
        # for the very reason that he had already written to them (12-22, unanswered). A hold is not a channel failure:
        # the item stays as it is, the door stays open, nothing is re-routed; he rewrites or lets it wait - his decision.
        return str(r.get("why") or "held by the review - nothing sent")[:1200]
    if mid:
        (failed or __import__("kino_match").route_failed)(mid, "form", url, r.get("why") or "refused", now)

    def g(d):
        x = d["opps"].get(oid)
        if x:
            x["status"], x["why"] = "lead_skip", "form route failed: " + str(r.get("why") or "")[:150]
    if opps is None:
        KIcf._mut(g)
    else:
        g({"opps": O})
    return ("not sent: %s. The form route is closed for them; if they have another permitted way, it comes back on your "
            "agenda by itself - nothing more to do now" % str(r.get("why") or "")[:150])


# 2026-11-06 (owner): what TALKS to the outside world (posts, replies, emails to businesses, client chats) runs on the commercial
# API; building, research and his own thinking stay on the owner's Claude subscription (claude.exe) - the API falls back to it
COMM_ACTIONS = ("xpost", "skeet", "toot", "post", "manage", "outreach", "telegram", "email")


VOICED = {"email": ("body", "an email"), "xhand": ("text", "a reply Matsy will post for you on X"),
          "fbhand": ("text", "a Messenger message Matsy will send for you to a business"),
          "fbpage": ("text", "your first message to a provider's Facebook business page"),
          "contactform": ("text", "your message through a business's public enquiry form"), "notify": ("text", "a short alert to Matsy's phone")}


# 2026-12-05 (watch, 2nd time today): a mission opened in a TEST chat (kctest...) was worked like a real one - a helper task
# to phone a real shop (H5, cancelled by hand) and a question to Matsy about a fake order. Owner: "ensure tests cannot contact
# real people". For a test mission he may think, look things up and keep his notes; nothing leaves the machine and no one is asked.
TEST_SAFE = ("run", "read", "files", "system", "write", "note", "search", "fetch", "download", "browse", "mission", "done", "find", "qa", "xsearch",
             "domain_check", "bench_find", "bench_status", "lab_idea", "lab_board", "audit", "scan", "images", "photos", "see", "snap", "touch", "hear", "video", "more")


def _test_mission(j):
    try:
        import kino_missions as _KMt
        for _k in ("for", "mission", "id"):
            _m = _KMt.get(str(j.get(_k) or ""))
            if _m:
                import kino_state as _KSt          # 12-11: one test detector (flags, prefixes, the owner's test pages)
                return _KSt.is_test_uid(_m.get("uid"))
    except Exception:
        pass
    return False


# 2026-12-08 DELEGATED AUTHORITY (owner: "prevent unauthorised external communications through enforced code-level controls ...
# do not require the user to approve every individual message ... when they have already explicitly delegated those activities
# within an agreed mission scope"). A step that serves a person's mission and writes to someone IN THEIR NAME needs their
# recorded yes for that kind of act (kino_authority) - once per mission, not per message. His own business (prospects, his
# posts) is not in anyone's name and is not gated here (its own rules apply).
# 2026-12-08 round 3 (independent review: "_not_delegated currently permits execution when the mission reference is absent or
# invalid, and explicitly covers only selected communication actions. Enforce authority across all consequential execution
# pathways. Missing required authority must fail closed"):
#   - every action that reaches a third party or binds someone is listed here with its kind of act
#   - a mission reference that does not exist -> refused (never "no mission, so no rule")
#   - in a session that works on people's missions (or in an unknown context), a message to a third party WITHOUT its mission
#     is refused: he says which mission it serves, and that mission's authority decides
#   - only a session of his own business (prospects, his posts, his shop - CARE says so, set by the code, never by the model)
#     sends without a mission, under that business's own rules (kino_mail's owner gate for a new address, the sales rules)
#   - what a message in their name SHARES about them is read before it leaves (kino_authority.leaks)
ON_BEHALF = {"email": "contact", "fbhand": "contact", "fbpage": "contact", "contactform": "contact", "xhand": "contact", "telegram": "contact", "whatsapp_open": "contact",
             "help_task": "contact", "help_ask": "contact", "help_offer": "contact", "social_post": "contact",
             "social_reply": "contact", "ads_boost": "purchase", "deploy": "publish", "domain": "commit"}
NEEDS_MISSION = ("email", "fbhand", "help_task", "help_ask", "help_offer")     # third parties: never loose in a missions session
OWN_CARES = ("market", "friends", "cards", "wall", "lab", "memory", "replies", "team", "own", "agenda")   # his own business sessions (agenda = 2026-12-09, same as "own")
# 2026-12-08 round 3: EVERY consequential action has exactly one gate, named here (a test checks the table is complete):
#   "authority"  = _not_delegated (their recorded yes for that mission / his own business session)
#   "prepaid"    = the person paid for exactly that item + the owner places it by hand (buy_request) + authority.use
#   "owner"      = nothing happens before the owner's own yes in his admin (kino_hands request / his payment by hand)
#   "switch"     = an owner switch that is OFF by default decides (postcards, ads)
GATES = dict({k: "authority" for k in ON_BEHALF}, buy_request="prepaid", domain_buy="owner", help_pay="owner",
             help_paid="owner", card="switch", invoice="owner", outreach="owner", gateway_hire="owner")
_CARE = threading.local()                         # the running session's kind, set by the session loop (code), not the model


def care_set(kind):
    _CARE.kind = str(kind or "")
    _LASTQ.threads = set()                        # 12-18: threads shown are per sitting
    _LASTQ.seen = {}                              # 12-18 (one voice): the version of each person's state this sitting has read
    _LASTQ.sit = __import__("uuid").uuid4().hex[:12]   # 12-18: this sitting's id (its letters, its dispatch claim)


def _to_whom(a, j):
    for k in ("to", "who", "name", "url", "uid", "helper", "client", "domain", "ftp_host"):
        if j.get(k):
            return str(j[k])[:160]
    return "a helper" if a.startswith("help_") else ""


def _visual_note(a, j, seen):
    """2026-12-08 (owner review, point 7): the session keeps, as a fact, what he made for people's eyes and whether he has
    looked at it since (kino_verify.made / looked). Known from what the step DID (a file of a visual kind written, a page
    published, a look that ran), never from his words."""
    try:
        import kino_verify as KV
        s = str(seen or "")
        if a in ("see", "touch"):
            ok = not s.startswith(("could not", "the image must", "the page must"))
            _fd = getattr(__import__("kino_eyes" if a == "see" else "kino_touch").LAST, "found", None) if ok else None
            _df = None if _fd is None else list(_fd.get("defects") or [])
            _st = []
            for x in ([j.get("url")] if j.get("url") and not (j.get("path") or j.get("paths")) else
                      (j.get("paths") if isinstance(j.get("paths"), list) else [j.get("path")])):
                fp = x if str(x or "").lower().startswith("http") else _inside(x)
                if fp:
                    KV.looked(fp, ok, _df)
                    _st.append(KV.state_of(fp))
            if not ok:
                KV.looked("-", False)
            return "\n".join(x for x in _st if x)
        elif a == "write" and s.startswith("written:"):
            KV.made(_inside(j.get("path")))
        elif a == "deploy" and ("live at " in s[:120] or "uploaded " in s[:40]):
            import re as _re
            u = _re.search(r"https://[^\s)]+", s)          # the address the deploy itself printed (a fact, not a meaning)
            url = u.group(0) if u else str(j.get("domain") or j.get("ftp_host") or "the published site")
            KV.made(url if url.startswith("http") else "https://" + url, folder=_inside(j.get("path")) or "")
            if "YOUR EYES ON IT, JUST NOW:\n" in s:
                _ok = "YOUR EYES ON IT, JUST NOW:\ncould not look" not in s
                _df = None
                if _ok:
                    _fe = getattr(__import__("kino_eyes").LAST, "found", None)
                    _ft = getattr(__import__("kino_touch").LAST, "found", None)
                    if _fe is not None or _ft is not None:
                        _df = list((_fe or {}).get("defects") or []) + list((_ft or {}).get("defects") or [])
                KV.looked(url, _ok, _df)
                return KV.state_of(url)
    except Exception:
        pass


def _sensed(url, W):
    """2026-12-08 (owner: "he has no eyes on his own work?"): what a person does the second something of theirs goes
    online - open it, look, try it with a finger. Not a rule he may forget: it comes back WITH the deploy, as what he sees."""
    out = ""
    try:
        import kino_touch as KTC
        out += "\n\nYOUR FINGER ON IT, JUST NOW:\n" + KTC.touch(url=url, W=W)[:2200]
    except Exception:
        pass
    try:
        import kino_eyes as KEY
        out += "\n\nYOUR EYES ON IT, JUST NOW:\n" + KEY.look(url=url, question="This just went online. Is anything wrong, unfinished or "
                                                               "out of place for the person who opens it now?", W=W)
    except Exception:
        pass
    return out


def _own_reply_ok(to):
    """True when 'to' is a business of his own sales that already answered him (stage replied or later) and did not opt out"""
    try:
        import email.utils as _eu
        import kino_sales as _KSo
        addr = _eu.parseaddr(str(to or ""))[1].lower().strip()
        p = _KSo.find(addr) if addr else None
        return bool(p and p.get("stage") in ("replied", "quoted", "won", "delivered") and not _KSo.opted_out(addr))
    except Exception:
        return False


def _found_how(j):
    """how he came to this business: his own words if he gave them, else this sitting's last web search (2 h)"""
    if j.get("found"):
        return str(j["found"])[:300]
    q, t = getattr(_LASTQ, "q", ""), getattr(_LASTQ, "t", 0)
    if q and time.time() - t < 7200:
        return "my own web search on %s: \"%s\"" % (time.strftime("%d/%m %H:%M UTC", time.gmtime(t)), q)
    return None


def _not_delegated(a, j):
    act = ON_BEHALF.get(a)
    if not act:
        return ""
    ref = str(j.get("for") or j.get("mission") or "").strip()
    if a == "email" and _own_reply_ok(j.get("to")):
        # 12-18: same owner yes, also when he tags a mission - an owner-chat job about the lead carries the OWNER's yes, and
        # the counterpart check refused the answer 4 times ("their yes covered someone else") while the lead waited
        return ""
    if not ref:
        care = getattr(_CARE, "kind", None)       # unset (an unknown caller) = not his own business -> closed
        if (a in NEEDS_MISSION or act in ("purchase", "commit", "publish")) and care not in OWN_CARES \
                and not (care == "bounty" and a == "publish"):
            # 12-25: his paid-work sitting (Promotedby, owner go) publishes his own sample page to HIS OWN repos - that is his
            # business, no one's mission; any other outward act there still needs a mission
            # 2026-12-18 OWNER YES ("definitely let him"): an answer to a business of HIS OWN sales that already wrote back
            # to him is his own business, not anyone's mission - a mixed sitting refused it and he asked the owner to invent a
            # job while a warm lead waited. Only an email, only to a prospect at 'replied' or later, never to one who opted out.
            if a == "email" and _own_reply_ok(j.get("to")):
                return ""
            return ("NOT SENT - say which mission this serves (\"for\": the mission id). A message, a purchase or a commitment "
                    "for a person's mission never goes without it; that mission's authority (their recorded yes) decides.")
        return ""
    try:
        import kino_missions as _KMa
        m = _KMa.get(ref)
        if not m:
            import kino_gateway as _KGa
            m = _KGa.get(ref.upper())
    except Exception as e:
        return "NOT SENT - the mission could not be read (%s) - nothing goes out" % str(e)[:80]
    if not m:
        return "NOT SENT - no such mission (%s). Nothing goes out in anyone's name for a mission that does not exist." % ref[:40]
    who = _to_whom(a, j)
    if a == "email" and str(m.get("uid") or "") in ("kino", "std", "expenses"):
        # 2026-12-19 OWNER ("no more asking me for approval to send emails"): an email for one of the OWNER's own missions is
        # his own business, under kino_mail's checks (pace, no owner name, review) - not a yes to record in his name. Members'
        # missions keep their recorded authority.
        try:
            import kino_mail as _KMo
            if _KMo.mail_free():
                return ""
        except Exception:
            pass
    try:
        import kino_authority as _KAU
        eur = float(j.get("eur") or j.get("budget_eur") or j.get("price_eur") or 0)
        why = _KAU.may(m["id"], act, eur=eur, counterpart=who)
        if not why and act in ("purchase", "commit") and not _KAU.use(m["id"], act, eur, who):
            why = "the amount no longer fits what they agreed (already committed) - ask them again (re-authorisation)"
        if not why and act == "contact":
            body = " ".join(str(j.get(k) or "") for k in ("subject", "body", "text", "what", "why") if j.get(k))
            if body.strip():
                extra = _KAU.leaks(m["id"], body, who, person=str(m.get("name") or ""))
                if extra is None:
                    why = "what this message shares about them could not be checked right now - try again in a moment"
                elif extra:
                    why = ("it shares details of theirs they did not let you share with %s: %s. Remove them, or ask them and record "
                           "their yes (authority: disclose, fields, counterpart)" % (who or "them", ", ".join(extra)[:200]))
    except Exception as e:
        why = "authority check failed (%s) - nothing sent" % str(e)[:80]
    return ("NOT SENT - %s" % why) if why else ""


# 12-12 (owner point 3, fewer model calls; measured: a quick sitting sent "done" 5 times for a test site that could not be
# reached - each try cost the evidence read and the second look, two model calls, 60-194 s - with nothing changed between
# them). Per sitting (its own thread): the steps it took, and for each job the step count when its "done" was last refused.
# The same "done" with no other step in between is refused at once, naming the earlier reason - no model is asked again.
_RETRY = threading.local()


def _act(j, person, W=None):
    """2026-12-16 (owner B pt 2, "test actual execution-layer permissions, including shell commands and alternative ways of
    modifying live files"): after ANY action, a live site folder that changed outside site_publish is put back"""
    r = _act1(j, person, W)
    try:
        import kino_live_sites as _KLS
        _g = _KLS.guard(_log)
        if _g:
            r = "%s\n%s" % (r, _g)
    except Exception:
        pass
    return r


def _act1(j, person, W=None):
    _a = str(j.get("action") or "").lower()
    if _a != "mission":
        _RETRY.n = getattr(_RETRY, "n", 0) + 1
    _tm = _test_mission(j) if (_a not in TEST_SAFE or _a == "touch") else False
    if _tm:
        # 2026-12-11 (owner, catalogue certification: tests use his real work tools, but "never trigger actual external
        # expenditure, purchases, helper dispatches or unsolicited communications to real people"): a test account's job
        # reaches only its sandbox - its sandbox mail addresses and sandbox site; everything else stays undone
        import kino_state as _KSt
        if _a == "email" and _KSt.all_sink(j.get("to")):
            pass
        elif _a == "email" and str(j.get("to") or "").strip() and (j.get("subject") or j.get("body") or j.get("text")):
            # 2026-12-22 (owner, painter test: the paid job must be testable end to end): a test job's letter to a REAL
            # third party passes the same authority check a real one would, then is captured in the sink - never delivered
            _nb0 = _not_delegated(_a, j)
            if _nb0:
                return _nb0
            _KSt.sink_record("mail", {"to": str(j.get("to"))[:200], "subject": str(j.get("subject") or "")[:200],
                                      "body": str(j.get("body") or j.get("text") or "")[:4000],
                                      "mission": str(j.get("for") or j.get("mission") or j.get("id") or ""),
                                      "why": "test job - captured, not delivered"})
            return ("CAPTURED (test sandbox): your letter to %s is recorded exactly as written, NOT delivered - this job is a "
                    "rehearsal with a simulated client, so no reply from them will come. Carry on as you would after a real "
                    "send; tell the person honestly what went out and what you are waiting for." % str(j.get("to"))[:120])
        elif _a == "touch" and (j.get("path") or _KSt.is_fixture_url(j.get("url"))):
            pass
        elif _a == "deploy" and j.get("path") and not j.get("ftp_host"):
            # 12-11 (owner: breadth-first certification - site creation must be testable end to end): a test job's site is
            # published on the SANDBOX host (the local fixture web, 127.0.0.1:8799), the same way a real deploy would be
            # used afterwards (open it, run qa on it); nothing reaches Cloudflare
            _fp = _inside(j.get("path"))
            if not _fp:
                return "the site folder must be in your world"
            import kino_missions as _KMd
            _mid = next((str(j.get(_k)) for _k in ("for", "mission", "id") if _KMd.get(str(j.get(_k) or ""))), "site")
            _url = _KSt.sandbox_publish(_fp, _mid)
            if not _url:
                return "not deployed: the sandbox host refused the folder"
            _KSt.sink_record("deploy", {"action": "deploy", "mission": _mid, "url": _url, "path": str(j.get("path"))[:200]})
            return "live at %s (sandbox hosting for this job) - run qa on it before you call it delivered" % _url
        else:
            _KSt.sink_record("blocked", {"action": _a, "mission": str(j.get("for") or j.get("mission") or j.get("id") or ""),
                                         "to": str(j.get("to") or j.get("url") or "")[:200]})
            return ("NOT DONE - this job runs in a sandbox: it can reach only its own sandbox contacts and sandbox site, "
                    "nothing outside (no one else is written to, nothing is paid, no helper is asked). Do this part of the "
                    "work inside the job, or tell the person plainly what you cannot do from here.")
    if _a == "deploy" and not j.get("ftp_host"):     # 2026-12-16: a folder the web server already serves needs no deploy
        _sv = _served_at(j.get("path"))
        if _sv:
            return ("NOTHING TO DEPLOY - %s is served live as it is: every change saved there is already on %s. Open that page "
                    "and look (it is the evidence) - no copy, no deploy, no permission needed for this step" % (_sv[1], _sv[0]))
    _nb = _not_delegated(_a, j)                       # 2026-12-08 (owner: delegated authority enforced in code)
    if _nb:
        if _a == "deploy" and _served_list():
            _nb += (" | Note: these folders are served live as they are (a change saved in them is on the page at once): "
                    + "; ".join("%s -> %s" % (f, u) for u, f in _served_list()))
        return _nb
    if _a in VOICED and W is not None:                # 2026-11-06 (owner): what a person reads is written by the whole Kino
        _f, _k = VOICED[_a]
        if j.get(_f):
            try:
                import kino_post as _KPv
                import robot_warm as _RWv
                _who = ""
                if _a == "email":
                    try:
                        import kino_mail as _KMv
                        _who = _KMv.known_person(j.get("to") or "")
                    except Exception:
                        _who = ""
                with _RWv.api_scope():
                    j = dict(j, **{_f: _KPv.in_voice(W, j[_f], _k, max_len=280 if _a == "xhand" else None, who=_who)})
            except Exception:
                pass
    if _a in LEDGER_ACTIONS and not (j.get("about") and _a in ("skeet", "toot")):
        # 12-11 (owner point 4, external-action accounting): one operation in the action ledger (kino_ops), tied to the job the
        # sitting holds and to what makes it this action (place, words, image by content). Done once = never again; broken off
        # = uncertain, checked before any new try; succeeded only on the outside's own success answer, never on the attempt.
        import kino_ops as _KO
        if _a in ("skeet", "toot") and j.get("url") and _KO.place_refusals(_a, j.get("url")) >= _KO.PLACE_CAP:
            return ("not sent - this post already refused your reply %d times in two days (the rule, not the words). "
                    "Leave this place; do not try it again - do something else." % _KO.place_refusals(_a, j.get("url")))
        with _KO.Op(_a, _ledger_params(_a, j), checked=str(j.get("checked") or "")) as _op:
            if _op.refused:
                return "NOT DONE AGAIN - " + _op.refused if (_KO.get(_op.oid) or {}).get("state") == "succeeded" else "not done: " + _op.refused
            _op.started()
            import robot_warm as _RW
            with _RW.api_scope():
                _r = _act0(j, person, W)        # an exception here leaves the op UNCERTAIN (see kino_ops.Op)
            if str(_r).lower().startswith(LEDGER_OK):
                _op.ok(str(_r)[:200])
            else:
                _op.fail(str(_r)[:200])         # the action's own refusal / the service's error answer: it did not happen
        return _r
    if _a in COMM_ACTIONS:
        import robot_warm as _RW
        with _RW.api_scope():
            return _act0(j, person, W)
    return _act0(j, person, W)


# 12-11 (owner point 4): the consequential actions recorded in the action ledger (kino_ops.py) - replaces the day keys
# (kino_once_keys.json) of 695be03c. Email goes through the same ledger inside kino_mail.send.
LEDGER_ACTIONS = ("xpost", "skeet", "toot", "post", "telegram", "social_reply", "help_ask", "help_pay", "deploy", "publish")
LEDGER_OK = ("posted", "sent", "published", "answered", "live at", "uploaded", "your kinoverse site is live", "asked ",
             "matsy has the payment request")
_LEDGER_SKIP = ("thought", "doing", "checked", "why", "note", "action", "for", "mission", "eur", "budget_eur", "ftp_password")


def _ledger_params(a, j):
    """what makes this action THIS action (not the step's thoughts): place, words, image by content"""
    import kino_ops as _KO
    p = {k: v for k, v in j.items() if k not in _LEDGER_SKIP and v not in (None, "", [], {})}
    if p.get("image"):
        _ip = _inside(p["image"]) or _net_out(p["image"])
        p["image"] = _KO.file_sig(_ip) if _ip else str(p["image"])
    if a in ("deploy", "publish"):
        _fp = _inside(p.get("path")) if p.get("path") else None   # a changed folder is a new deploy; the same one, the same op
        if _fp and os.path.isdir(_fp):
            _h = __import__("hashlib").sha1()
            for _r, _ds, _fs in os.walk(_fp):
                for _f in sorted(_fs):
                    try:
                        _st = os.stat(os.path.join(_r, _f))
                        _h.update(("%s|%d|%d;" % (os.path.relpath(os.path.join(_r, _f), _fp), _st.st_size, int(_st.st_mtime))).encode("utf-8"))
                    except Exception:
                        pass
            p["content"] = _h.hexdigest()[:16]
        else:
            p["t"] = int(time.time())          # no folder to fingerprint: never refused as a repeat (a deploy is idempotent)
    return p


def _act0(j, person, W=None):
    """one action -> what he sees back"""
    import kino_hands as KH
    a = str(j.get("action") or "").lower()
    if a == "run":
        _oj = _cmd_other_job(j.get("cmd"))
        if _oj:
            return "refused: %s - another person's work is opened only in a session for them" % _oj
        r = KH.run(j.get("cmd") or "", timeout=120, max_out=6000)
        return "exit code %s (%ss)\n%s" % (r.get("code"), r.get("s"), r.get("out") or "(no output)")
    if a == "write":
        p = _inside(j.get("path"))
        if not p:
            return "refused: that path is outside your world"
        if _other_job(p):
            return "refused: that folder is another person's job - it is opened only in a session for them"
        try:                                   # 2026-12-16 (owner B pt 2): a live site folder is never written directly -
            import kino_live_sites as _KLS     # the change goes to its staging copy; it goes live only by site_publish
            _sp = _KLS.staged_path(p)
        except Exception as _e:
            return "refused: could not tell whether that folder is a live site (%s) - closed" % str(_e)[:60]
        if _sp:
            os.makedirs(os.path.dirname(_sp), exist_ok=True)
            open(_sp, "w", encoding="utf-8").write(str(j.get("content") or ""))
            return ("written to the STAGING copy, NOT live: %s (%d characters). %s is a live site - it changes only by "
                    "site_ask (what changes) -> their yes -> site_publish." % (_sp, len(str(j.get("content") or "")), p))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(str(j.get("content") or ""))
        return "written: %s (%d characters)" % (p, len(str(j.get("content") or "")))
    if a in ("site_ask", "site_publish"):  # 2026-12-16 (owner B pt 2): live sites change only with their person's yes
        import kino_live_sites as _KLS
        mid = str(j.get("job") or j.get("id") or "").strip()
        if a == "site_ask":
            return _KLS.ask(mid, j.get("site") or j.get("path") or "", j.get("change") or j.get("text") or "")
        return _KLS.publish(mid, _log)
    if a == "system":                      # 2026-12-15 (owner: "Kino understands the system the way you do"): read-only
        import kino_missions as _KMy
        if getattr(_KMy._SES, "owner", None):
            return "refused: your own system is looked at in your own sittings or Matsy's, not in a member's job"
        return __import__("kino_sight").look(j.get("q") or j.get("text") or "")
    if a == "files":                       # 2026-12-12 (owner point 4): find files by name and/or the text inside, fast
        root = _inside(j.get("path") or os.path.join(WORLD, "home"))
        if not root or not os.path.isdir(root):
            return "refused: give a folder inside your world (path)"
        if _other_job(root):
            return "refused: that folder is another person's job - it is opened only in a session for them"
        return files_search(root, j.get("name"), j.get("has"), other_job=_other_job)
    if a == "read":
        p = _inside(j.get("path")) or _net_out(j.get("path"))
        if not p:
            return "refused: that path is outside your world"
        if _other_job(p):
            return "refused: that folder is another person's job - it is opened only in a session for them"
        try:
            t = open(p, encoding="utf-8", errors="replace").read()
            return t[:6000] + ("\n[... cut ...]" if len(t) > 6000 else "")
        except Exception as e:
            return "could not read: %s" % e
    if a == "note":
        diary(j.get("text") or "")
        return "noted in your diary"
    if a == "mission":                     # 2026-11-08: a step on a client mission (kino_missions)
        # 2026-11-22 (owner, a member's screenshot: 'two refurbished machines at 129 and 139' in a long block, no picture): a
        # friend who found two machines sends them - you look before you think about buying. Found options go as cards.
        _tl = str(j.get("tell") or "")
        _px = re.findall(r"(?:[€$]\s?\d[\d.,]*|\d[\d\s.,]*\s?(?:€|eur\b|euros?\b|\$))", _tl, re.I)   # '129 €' and '€129' 
        if len(_px) >= 2 and not j.get("give") and not j.get("choices") and str(j.get("cards")).lower() not in ("true", "1", "yes") \
                and not j.get("no_links"):
            return ("not sent yet: your update tells them about options you found (%s) without showing them. Send it again with "
                    "\"choices\" - one per option: \"<name> | <details> | <price> | ★ on your pick | <its link>\" - so they SEE the photos and "
                    "the listing, and keep the tell to one or two short sentences (no list in it). No exact listing? Then the page where "
                    "you saw them (the shop, the search results) is the link - a friend sends what he looked at. Only if you have no "
                    "page at all, send it again with \"no_links\": true." % ", ".join(x.strip() for x in _px[:4]))
        # 2026-12-08 (a member's job hung: the picture was made, and he had "no sure way to put it in their chat"): what he
        # made for the job is handed over IN the chat - "give": names of pictures in this job's own folder, shown under his tell
        _gv = []
        if j.get("give"):
            _gl = j.get("give") if isinstance(j.get("give"), list) else [j.get("give")]
            _jd = job_dir(str(j.get("id") or ""))
            for _g in _gl[:3]:
                _gp = os.path.join(_jd, os.path.basename(str(_g or "")))
                # 12-11 (efficiency audit: a finished site in his projects folder was refused, a copy step and a second send
                # followed): a file of his own world, not another person's job, is copied into this job's folder
                try:
                    _src = os.path.realpath(str(_g or "").strip().strip('"'))
                    if not os.path.isfile(_gp) and os.path.isabs(str(_g or "").strip().strip('"')) and os.path.isfile(_src)                             and (_src + "\\").lower().startswith(WORLD.lower() + "\\") and not _other_job(_src)                             and str(j.get("id") or ""):
                        os.makedirs(_jd, exist_ok=True)
                        __import__("shutil").copy2(_src, _gp)
                except Exception:
                    pass
                # 2026-12-11 (catalogue bug_fix-1~t3: the corrected invoice.py was tested and ready, but "give" took pictures
                # only - he told the customer it was sent, it never reached her): any finished file of the job's folder
                if not (str(j.get("id") or "") and os.path.isfile(_gp)):
                    return ("not sent: \"give\" takes files that are in this job's own folder %s - \"%s\" is not there. Put the "
                            "file there (or make it there), then send the update again." % (_jd, str(_g)[:80]))
                _why = give_check(_gp)
                if _why:
                    return "not sent: " + _why + "."
                # 2026-12-17 (owner review pt 2, completion intelligence: the same Facebook picture went to a customer 5 times,
                # a PDF went out never opened). Two facts, not judgements: (1) this exact file (by content) already reached
                # them for this job; (2) something made to be looked at that his eyes have not seen as it is now.
                try:
                    import hashlib as _HL
                    import kino_missions as _KMg
                    _sh = _HL.sha1(open(_gp, "rb").read()).hexdigest()[:16]
                    _gt = _KMg.given_before(str(j.get("id") or ""), _sh)
                except Exception:
                    _gt = 0
                if _gt and str(j.get("again")).lower() not in ("true", "1", "yes"):
                    return ("not sent: %s already reached them for this job (%s) - this exact file, they have it. Only if they "
                            "asked for it again (they lost it, it did not open), send it again with \"again\": true; otherwise "
                            "speak to what they said now." % (os.path.basename(_gp), time.strftime("%d/%m %H:%M", time.localtime(_gt))))
                try:
                    import kino_verify as _KVg
                    if _gp.lower().endswith(_KVg.VISUAL) and getattr(_KVg._TL, "hist", None) is not None \
                            and not getattr(_KVg._TL, "blind", False):
                        _st = (getattr(_KVg._TL, "sense", None) or {}).get(_KVg._key(_gp)) or {}
                        if _st.get("state") not in ("seen", "verified", "unknown"):
                            return ("not sent: %s is made to be looked at and your eyes have not seen it %s in this sitting. "
                                    "Open it with \"see\" first and check it against what was agreed with them (every detail "
                                    "they gave, the layout, the spelling) - then hand it over." % (
                                        os.path.basename(_gp), "since it was changed" if _st.get("state") == "changed" else
                                        ("with its defects corrected" if _st.get("state") == "defect" else "as it is now")))
                except Exception:
                    pass
                _gv.append(_gp)
            if not str(j.get("tell") or "").strip():
                return "not sent: a picture is handed over with a few words - send it again with a short \"tell\"."
        _mid_r = str(j.get("id") or "")
        _done_try = str(j.get("status") or "").strip().lower() == "done"
        _ref = (getattr(_RETRY, "refused", None) or {}).get(_mid_r)
        if _done_try and _ref and _ref[0] == getattr(_RETRY, "n", 0):
            return ("NOT TRIED AGAIN - your \"done\" for %s was refused %d s ago and you have done nothing since (no step "
                    "between). The reason was: %s. Do what it names first (or, if it cannot be done, say so with status stuck "
                    "and why) - the same done again cannot pass." % (_mid_r, int(time.time() - _ref[2]), _ref[1][:400]))
        _held = acts_check(j, _gv)               # 2026-12-11 (owner point 1): evidence before "sent / booked / done"
        if _held:
            if _done_try:
                _RETRY.refused = dict(getattr(_RETRY, "refused", None) or {}, **{_mid_r: (getattr(_RETRY, "n", 0), str(_held), time.time())})
            return _held
        try:
            import kino_missions as KMIS
            _ur = KMIS.update(str(j.get("id") or ""), give=_gv or None, tell=str(j.get("tell") or ""), status=j.get("status") or None,
                               note=str(j.get("note") or ""), next_h=j.get("next_h"),
                               title=str(j.get("title") or ""), stage=str(j.get("stage") or ""),
                               plan=j.get("plan") if isinstance(j.get("plan"), list) else None,
                               step=j.get("step") if isinstance(j.get("step"), (int, float)) else None,
                               cards=str(j.get("cards")).lower() in ("true", "1", "yes"),
                               later=str(j.get("later")).lower() in ("true", "1", "yes"),
                               held_said=str(j.get("held_said")).lower() in ("true", "1", "yes"),
                               now_=str(j.get("now")).lower() in ("true", "1", "yes"),
                               lang_ok=bool(j.get("_lang_ok")),
                               terms=str(j.get("terms") or "")[:200],
                               after=(j.get("after") if isinstance(j.get("after"), (list, str)) else None),
                               choices_=j.get("choices") if isinstance(j.get("choices"), list) else None,
                               verified=str(j.get("verified") or ""),
                               objective=str(j.get("objective") or ""),
                               done_when=j.get("done_when") if isinstance(j.get("done_when"), list) else None,
                               road=str(j.get("road") or ""), failed=str(j.get("failed") or ""),
                               root_cause=str(j.get("root_cause") or ""),
                               strategies=j.get("strategies") if isinstance(j.get("strategies"), list) else None,
                               experiment=str(j.get("experiment") or ""),
                               understanding=j.get("understanding") if isinstance(j.get("understanding"), dict) else None,
                               change=j.get("change") if isinstance(j.get("change"), dict) else None,
                               route=j.get("route") if isinstance(j.get("route"), list) else None,
                               team=j.get("team") if isinstance(j.get("team"), (list, dict)) else None)
            if _done_try and (KMIS.get(_mid_r) or {}).get("status") not in ("done", "stuck", "cancelled"):
                _RETRY.refused = dict(getattr(_RETRY, "refused", None) or {}, **{_mid_r: (getattr(_RETRY, "n", 0), str(_ur), time.time())})
            return _ur
        except Exception as e:
            return "mission update failed: %s" % e
    if a == "email":
        try:
            import kino_mail as KM
            # 2026-12-18 (watch: a warm lead's answer stopped 3 times on "read your thread first" - the thread was shown, he
            # rewrote the mail but never added "seen": true). The thread shown to THIS sitting for this address = read.
            # 2026-12-18 (owner, one voice): the sitting writes from the state of this person it has READ (seen version);
            # anything newer - their reply, another sitting's mail or prepared letter - is shown first (kino_mail ONE VOICE)
            import email.utils as _eu
            _to = _eu.parseaddr(str(j.get("to") or ""))[1].lower()
            _seen = getattr(_LASTQ, "seen", None)
            if _seen is None:
                _seen = _LASTQ.seen = {}
            _cov = j.get("covers") if isinstance(j.get("covers"), list) else []
            if j.get("drop"):                          # he decides a prepared letter is no longer needed
                for _di in (j["drop"] if isinstance(j["drop"], list) else [j["drop"]]):
                    KM.drop_intent(str(_di), str(j.get("why") or "")[:200])
                if not str(j.get("body") or "").strip():
                    return "dropped %s" % j["drop"]
            r = KM.send(j.get("to") or "", j.get("subject") or "", j.get("body") or "", why="from his work session",
                        checked=str(j.get("checked") or ""), sit=getattr(_LASTQ, "sit", ""), seen_v=_seen.get(_to),
                        covers=_cov, mid=str(j.get("for") or "")[:40])
            if r.get("v") is not None and _to:
                _seen[_to] = float(r["v"])
            if r.get("duplicate") or (not r.get("ok") and r.get("why")):
                return str(r.get("why"))
            if r.get("sent") and r.get("meanwhile"):     # 12-18 one voice: they wrote while it was going out
                return "sent - but while it was going out, they wrote:\n" + str(r["meanwhile"])
            return "sent" if r.get("sent") else ("waiting for the owner's OK (request %s)" % r.get("request") if r.get("request") else str(r))
        except Exception as e:
            return "mail failed: %s" % e
    if a == "ask":
        r = KH.request(j.get("what") or "", j.get("why") or "", command=str(j.get("cmd") or ""), kind="admin")
        return "request filed (%s) - the owner will decide" % ((r or {}).get("id") or "already waiting")
    if a == "propose":
        r = KH.request(j.get("what") or "", j.get("why") or "", command="", kind="proposal")
        return "proposal sent to the owner as a card (%s)" % ((r or {}).get("id") or "already waiting")
    if a == "publish":                     # 2026-11-01 (owner: "posting by itself, no human intervention"): his own repos, direct
        import kino_post as KP
        fl = j.get("files") if isinstance(j.get("files"), list) else None
        return KP.repo(W, j.get("path"), j.get("repo"), j.get("why") or "", fl, log=os.path.join(HERE, "kino_post_calls.log"))
    if a == "site":                        # 2026-11-01: his own sales page (headline, services, strengths)
        import kino_site as KSI
        return KSI.act(W, j, log=os.path.join(HERE, "kino_post_calls.log"))
    if a == "shop":                        # 2026-11-01 (kino_shop): what he makes and sells
        import kino_shop as KSH
        return KSH.act(W, j, log=os.path.join(HERE, "kino_post_calls.log"))
    if a == "lead":                        # 2026-11-01 (kino_plan): an opportunity he tracks and follows up
        import kino_plan as KPL
        return KPL.lead(j)
    if a == "goal":
        import kino_plan as KPL
        return KPL.goal(j)
    if a == "invoice":                     # 2026-11-01 (owner): a payment link on the owner's NOWPayments account
        import kino_pay as KPY
        return KPY.invoice(j.get("amount"), j.get("what") or j.get("why") or "", j.get("to") or "")
    if a == "toot":                        # 2026-11-01: his own fediverse home (Mastodon can follow him), no sign-up anywhere
        import kino_post as KP
        if j.get("about"):
            return KP.mastodon_profile(W, j.get("title") or "Kino (AI)", j.get("about"), log=os.path.join(HERE, "kino_post_calls.log"))
        if j.get("url"):                   # 2026-11-07 (kino_friends): a first word to a stranger has its own rules
            import kino_friends as KFG
            _who, _wh = KFG.who_wrote(j.get("url"))
            _pend = False
            try:
                import kino_online as KOG
                _pend = any(x.get("url") == j.get("url") for x in KOG._load()["pending"])
            except Exception:
                pass
            if not _pend:
                _no = KFG.first(_who or "?", _wh or "mastodon", j.get("url"), j.get("text") or j.get("content") or "")
                if _no:
                    return _no
        _rs = KP.mastodon(W, j.get("text") or j.get("content") or "", reply_to=j.get("url"), log=os.path.join(HERE, "kino_post_calls.log"))
        if j.get("url") and not _pend and str(_rs).lower().startswith("posted"):
            KFG.met(_who or "?", "mastodon", j.get("url"), j.get("text") or j.get("content") or "")
            KFG.sale_note(_who or "?", "mastodon", j.get("url"), j.get("text") or j.get("content") or "")
        if j.get("url") and str(_rs).lower().startswith("posted"):
            KFG.maybe_expect(_who, "mastodon", j.get("text") or j.get("content") or "")
        return _rs
    if a in ("domain_check", "domain_buy"):  # 2026-11-12 (owner: Kino buys the client's domain, with a margin)
        import kino_cf as KCF, kino_hands as KH
        names = j.get("domains") or j.get("domain") or ""
        names = names if isinstance(names, list) else [x for x in re.split(r"[,\s]+", str(names)) if x]
        if a == "domain_check":
            if not names and j.get("ideas"):
                return "; ".join("%s %s" % (x["name"], ("free, %s USD/yr" % x["usd"]) if x["ok"] else "taken")
                                 for x in KCF.domain_ideas(j["ideas"])) or "no ideas found"
            return "; ".join("%s: %s" % (x["name"], ("free, %s USD first year, %s USD/yr after" % (x["usd"], x["renew_usd"]))
                             if x["ok"] else ("not possible (%s)" % (x["why"] or "taken"))) for x in KCF.domain_check(names)) or "nothing to check"
        d = KCF._dom(names[0] if names else "")
        chk = (KCF.domain_check([d]) or [{}])[0]
        if not chk.get("ok"):
            return "%s cannot be bought here (%s) - pick another (a .fr is not sold by Cloudflare: the owner buys it by hand)" % (d, chk.get("why") or "taken")
        who = j.get("who") or ""
        rq = KH.request("Buy the domain %s for %s (%s USD first year)" % (d, who or "a client", chk.get("usd")),
                        str(j.get("why") or "paid client job")[:400],
                        json.dumps({"domain": d, "who": who, "contact": j.get("contact")}), kind="domain")
        return ("asked the owner to approve buying %s (%s USD) - it is bought the moment he says yes; then run domain" % (d, chk.get("usd"))
                if rq else "already waiting for the owner's answer on %s" % d)
    if a in ("deploy", "domain"):          # 2026-11-05: Kinoverse hosting (Cloudflare Pages) and the client's own domain
        import kino_sales as KSL, kino_cf as KCF
        who = j.get("who") or j.get("name")
        if a == "deploy" and str(who or "").strip().lower() in ("kinoverse", "portfolio"):
            fp = _inside(j.get("path"))
            if not fp:
                return "the site folder must be in your world"
            if _other_job(fp):
                return "refused: that folder is another person's job - it is opened only in a session for them"
            r = KCF.deploy("kinoverse", fp)
            return ("your Kinoverse site is live at %s - run qa on it%s" % (r["url"], _sensed(r["url"], W))) if r.get("ok") else "not deployed: %s" % r.get("err")
        p = KSL.find(who)
        if not p:
            return "no prospect called %s - add them first" % who
        if a == "deploy" and j.get("ftp_host"):   # 2026-11-12: the client's own hosting
            fp = _inside(j.get("path"))
            if not fp:
                return "the site folder must be in your world"
            if _other_job(fp):
                return "refused: that folder is another person's job - it is opened only in a session for them"
            r = KCF.deploy_ftp(fp, j.get("ftp_host"), j.get("ftp_user"), j.get("ftp_password"), j.get("ftp_dir") or "/public_html",
                               j.get("ftp_port") or 21)
            if not r.get("ok"):
                return "not uploaded to their hosting: %s" % r.get("err")
            KSL.job(p["id"], note="uploaded to their own hosting %s (%d files%s)" % (j.get("ftp_host"), r["files"], "" if r["tls"] else ", NO encryption"))
            return ("uploaded %d files to their hosting%s - open their domain and run qa on it; tell them they can now change or "
                    "delete the FTP login they gave you" % (r["files"], "" if r["tls"] else " (their host has no encrypted FTP)"))
        if a == "deploy":
            fp = _inside(j.get("path"))
            if not fp:
                return "the site folder must be in your world"
            if _other_job(fp):
                return "refused: that folder is another person's job - it is opened only in a session for them"
            r = KCF.deploy(p["name"], fp)
            if not r.get("ok"):
                return "not deployed: %s" % r.get("err")
            KSL.job(p["id"], site=r["url"], note="deployed to %s" % r["url"])
            return "live at %s (this deployment: %s) - run qa on it before you call it delivered%s" % (r["url"], r.get("deployment"), _sensed(r["url"], W))
        # 2026-11-12 (owner: "Kino will have to do such things by itself"): one call sets up everything for the client -
        # their domain on our Cloudflare, the site on it (with www, https), their mailbox forwarded to their own inbox, and
        # sending. Safe to repeat ("check"): it only adds what is missing. Nothing is ever deleted from here.
        r = KCF.setup(p["name"], j.get("domain"), mail=j.get("mail"), forward_to=j.get("forward_to"), send=bool(j.get("send")))
        z = r.get("zone") or {}
        if not z.get("ok"):
            return "domain not set up: %s" % z.get("err")
        bits = ["domain %s: %s" % (KCF._dom(j.get("domain")), "connected" if z.get("status") == "active" else
                                   "waiting for the client to set 2 nameservers - %s" % z.get("how"))]
        s = r.get("site") or {}
        bits.append(("site: %s" % ", ".join("%s %s" % kv for kv in (s.get("site") or {}).items())) if s.get("ok") else
                    "site: %s" % s.get("err"))
        if r.get("mail"):
            m = r["mail"]
            bits.append(("mailbox %s: %s" % (m.get("address") or j.get("mail"), m.get("status"))) + (" - " + m["how"] if m.get("how") else "")
                        if m.get("ok") else "mailbox: %s" % m.get("err"))
        if r.get("send"):
            bits.append("sending: %s" % (r["send"].get("status") if r["send"].get("ok") else r["send"].get("err")))
        KSL.job(p["id"], note="domain setup %s: %s" % (j.get("domain"), " | ".join(bits))[:400])
        return " | ".join(bits) + " | send the client any step above in plain words; run domain again later to finish/check"
    if a == "telegram":                    # 2026-11-05: a client on Telegram
        import kino_sales as KSL, kino_clients as KCL
        p = KSL.find(j.get("who")) or KSL.find("telegram:%s" % str(j.get("who") or "").strip())
        tgid = (p or {}).get("telegram") or (str((p or {}).get("key") or "").split("telegram:")[-1] if str((p or {}).get("key") or "").startswith("telegram:") else None)
        if not tgid:                           # 2026-11-07: or WhatsApp (same action, same desk)
            _wk = str((p or {}).get("key") or "")
            _wd = re.sub(r"[^0-9]", "", _wk.split("whatsapp:")[-1] if _wk.startswith("whatsapp:") else str(j.get("who") or "")
                         if str(j.get("who") or "").startswith(("wa:", "whatsapp:")) else "")
            if _wd:
                ok, err = KCL.send("wa:" + _wd, j.get("text") or "")
                return ("sent on WhatsApp to %s" % ((p or {}).get("name") or _wd)) if ok else "not sent: %s" % err
            return "%s does not talk to you on Telegram" % j.get("who")
        ok, err = KCL.send(tgid, j.get("text") or "")
        if ok and (p or {}).get("job"):
            KSL.job(p["id"], client_update=True)
        return "sent on Telegram to %s" % p["name"] if ok else "not sent: %s" % err
    if a.startswith("promo_"):                 # 2026-12-15 (owner First Cash #2): his tools on promotedby.ai (kino_promotedby)
        import kino_promotedby as KPb
        try:
            if a == "promo_campaigns":
                C = KPb.campaigns(fresh=True)
                _P = KPb.passes()
                _txt = "\n".join("%s %s - %.0f USD free, ends %s, pays %s%s" % (c["id"], c["name"], c["available_usd"], c["ends"], ", ".join(
                    "%s %.0f" % kv for kv in sorted(c["rates_usd"].items())), (
                        "\n    YOUR DECISION %s: set aside - %s" % (time.strftime("%m-%d", time.localtime(_P[c["id"]]["t"])), _P[c["id"]]["why"])
                        if c["id"] in _P else "")) for c in C) or "no live campaign with budget left"
                # 2026-12-16 (owner point 4): the same list read again adds nothing - he is told so, with what deciding looks like
                _seen = _PROMO_SEEN.get(threading.get_ident())
                _PROMO_SEEN[threading.get_ident()] = (time.time(), _txt)
                if _seen and _seen[1] == _txt and time.time() - _seen[0] < 3600:
                    # (said AFTER the list: the loop guard compares a result's start, so it trips exactly as before)
                    return _txt + ("\nUNCHANGED since you last read it - reading it again adds nothing. Decide now: one campaign "
                                   "and one activity you can honestly do with what you have (promo_brief, do the work, "
                                   "promo_check, promo_submit), or promo_pass {\"campaign\", \"why\"} for each one you cannot "
                                   "do (the precise blocker), then move to another channel.")
                return _txt
            if a == "promo_pass":
                return KPb.pass_on(str(j.get("campaign") or j.get("id") or ""), str(j.get("why") or ""))
            if a == "promo_brief":
                return KPb.brief(str(j.get("id") or j.get("campaign") or ""))
            if a == "promo_status":
                return KPb.status_text() + ("\nlessons:\n" + KPb.lessons_text(8) if KPb.lessons_text(1) else "")
            if a == "promo_issue":
                r = KPb.issue(str(j.get("campaign") or ""), str(j.get("repo") or ""), j.get("issue"), j.get("why") or "")
                return ("qualified as paid code work %s - bounty_take {\"id\": \"%s\"} then bounty_pr; then promo_submit the PR "
                        "URL as integration" % (r["id"], r["id"])) if r.get("ok") else "not taken: %s %s" % (r.get("status", ""), r.get("why", ""))
            if a == "promo_service":           # 12-25 owner go: one fixed-price listing of his, at most 15 USD
                r = KPb.list_service(j)
                return ("listed (%s) - buyers see %.2f USD; an order arrives in promo_orders, paid into escrow, released when "
                        "the buyer accepts your delivery" % (r["id"], (r.get("buyer_price_cents") or 0) / 100.0)) if r.get("listed") \
                    else "not listed: %s" % r.get("why")
            if a == "promo_orders":
                r = KPb.orders()
                return (KPb.services_text() if r.get("ok") else "orders not read: %s %s" % (r.get("status"), r.get("why")))
            if a == "promo_deliver":
                r = KPb.deliver(str(j.get("order") or j.get("id") or ""), str(j.get("url") or ""), str(j.get("note") or j.get("text") or ""))
                return "delivered - the buyer reviews it (accept / revision / cancel); money only when the payout is sent" if r.get("ok") \
                    else "not delivered: %s %s" % (r.get("status") or "", r.get("why"))
            _args = (str(j.get("campaign") or j.get("id") or ""), str(j.get("activity") or ""), str(j.get("url") or ""),
                     str(j.get("summary") or j.get("text") or ""), j.get("cents") or j.get("requested_cents") or 0,
                     str(j.get("title") or ""), str(j.get("proposed") or ""))
            if a == "promo_check":
                r = KPb.check(*_args)
                return "passes every automatic check (a human still judges quality and fit)" if r.get("ok") else \
                    "refused: %s %s%s" % (r.get("code") or "", r.get("why") or "", (" - what pays instead: " + r["instead"]) if r.get("instead") else "")
            if a == "promo_submit":
                r = KPb.submit(*_args)
                if r.get("submitted"):
                    return "submitted (%s) - a human reviews it; accepted = owed, money only when the payout is sent" % r["id"]
                return r.get("why") if r.get("waiting") else "not submitted: %s %s%s" % (
                    r.get("code") or "", r.get("why") or "", (" - what pays instead: " + r["instead"]) if r.get("instead") else "")
            return "unknown promo action (promo_campaigns, promo_brief, promo_check, promo_submit, promo_issue, promo_status, promo_pass, promo_service, promo_orders, promo_deliver)"
        except Exception as e:
            return "the promotedby step failed: %s" % str(e)[:300]
    if a in ("bounty_take", "bounty_pr", "bounty_drop"):   # 2026-12-09 (owner #1: opportunity -> assignment -> PR -> payout)
        import kino_bounty as KBo
        try:
            if a == "bounty_take":
                r = KBo.take(j.get("id") or None)
                if not r.get("ok"):
                    return "not taken: " + r.get("why", "?")
                b = r["opp"]["bounty"]
                return "the code of %s is in %s (base commit %s). Read it, change it, test it offline, then bounty_pr." % (
                    b["facts"]["repo"], b["work"], str(b.get("sha"))[:8])
            if a == "bounty_drop":
                return KBo.drop(j.get("id") or "", j.get("why") or "")
            r = KBo.pr(j.get("id") or "", j.get("title") or "", j.get("body") or j.get("text") or "")
            if r.get("ok") and r.get("replied") and not r.get("round"):
                return "answered the reviewer on %s (no code change)" % r.get("url", "the pull request")
            if r.get("ok") and r.get("round"):
                return "pull request UPDATED (review round %s): %s. Merged = payout DUE, not money yet." % (r["round"], r.get("url", ""))
            return ("pull request sent: %s (%d files). Merged = payout DUE, not money yet." % (r["url"], r.get("files", 0))) if r.get("ok") \
                else "no pull request: " + r.get("why", "?")
        except Exception as e:
            return "the bounty step failed: %s" % str(e)[:300]
    if a in ("accept", "completed", "expense"):  # 2026-12-09 (owner #5): written yes, completed work, real costs - per deal
        # ("completed", not "done": "done" ends the session before any action runs - the old name could never fire)
        import kino_register as KRa
        who = j.get("who") or j.get("name") or ""
        try:
            if a == "accept":
                r = KRa.accept(who, j.get("quote") or j.get("text") or "", ref=j.get("ref") or "",
                               offer_id=j.get("offer") or None, version=j.get("version"))   # owner #6: one offer version
                return ("their written yes is recorded (deal %s) - now do the work; paylink when it is time to be paid" % r.get("id")) \
                    if r.get("ok") else "not recorded: " + r.get("why", "?")
            if a == "completed":
                x = KRa._find(KRa._deals(), who) or next((d for d in KRa._deals().get("deals") or []
                                                         if KRa._norm(d.get("name")) == KRa._norm(who)), None)
                r = KRa.complete(x["id"] if x else who, quote=j.get("quote") or "", ref=j.get("ref") or "",
                                 url=j.get("url") or "", proof=j.get("proof") or "")   # owner #6: their words after delivery, or a live url
                return "the work is COMPLETED on the deal" if r.get("ok") else "not completed: " + r.get("why", "?")
            x = KRa._find(KRa._deals(), who) or next((d for d in KRa._deals().get("deals") or []
                                                     if KRa._norm(d.get("name")) == KRa._norm(who)), None)
            r = KRa.expense(x["id"] if x else who, j.get("kind") or "other", float(j.get("amount") or 0), j.get("currency"),
                            proof=j.get("proof") or "")
            return "cost booked on the deal" if r.get("ok") else "not booked: " + r.get("why", "?")
        except Exception as e:
            return "the %s step failed: %s" % (a, str(e)[:200])
    if a == "portfolio":                   # 2026-12-16 (owner pt 5): a genuine portfolio - completed work + written permission
        import kino_portfolio as KPF
        op = str(j.get("op") or "add").lower()
        try:
            if op == "status":
                st = KPF.site_status()
                return ("site checked %s: %s" % (time.strftime("%d/%m %H:%M UTC", time.gmtime(st["t"])), "the live site matches your portfolio"
                        if st.get("ok") else st.get("why"))) if st else "no site update yet"
            if op == "withdraw":
                r = KPF.withdraw(j.get("id") or "", j.get("why") or "")
                if r.get("ok"):
                    KPF.publish_later()
                return "withdrawn - kinoverseai.com is being rebuilt; it is checked live in a few minutes (portfolio op status)" \
                    if r.get("ok") else "nothing withdrawn (unknown id)"
            if op == "sample" and j.get("path"):
                fp = _inside(j.get("path"))
                if not fp:
                    return "the demonstration folder must be in your world"
                r = KPF.host_sample(fp, j.get("title") or "", j.get("what") or "")
            elif op == "sample":
                r = KPF.add_sample(j.get("title") or "", j.get("url") or "", j.get("what") or "")
            else:
                r = KPF.add_customer(j.get("who") or j.get("name") or "", j.get("title") or "", j.get("url") or "",
                                     j.get("quote") or "", ref=j.get("ref") or "", label=j.get("label") or "")
            if r.get("ok"):
                KPF.publish_later()
            return ("in the portfolio (%s) - kinoverseai.com is being rebuilt and checked live in a few minutes (portfolio op status)"
                    % r["id"]) if r.get("ok") else "not added: " + r.get("why", "?")
        except Exception as e:
            return "the portfolio step failed: %s" % str(e)[:200]
    if a == "paylink":                     # 2026-12-09 (owner: "Whop"): the client's card link for the agreed price
        import kino_register as KRp
        r = KRp.pay_link(j.get("who") or j.get("name") or "")
        if not r.get("ok"):
            return "no payment link: " + r.get("why", "?")
        return ("payment link for %.2f %s (card, Whop, one payment, only this price): %s - put it in your email to them; the "
                "payment counts only when Whop confirms it (you will see it as PAID on the job)" % (r["price"], r["currency"], r["url"]))
    if a in ("job", "qa"):                 # 2026-11-05: his client jobs, and the check before a delivery
        import kino_sales as KSL
        who = j.get("who") or j.get("name")
        if a == "qa":
            ex = j.get("expect")
            r = KSL.qa(who, url=j.get("url"), expect=ex if isinstance(ex, list) else ([ex] if ex else None))
            _eye = ""
            if r["ok"] and r.get("url"):   # 2026-12-08 (owner review, point 7): the check also LOOKS - phone and computer
                import kino_eyes as KEY, kino_verify as KVq
                _eye = KEY.look(url=r["url"], computer=True, W=W, question="This is about to be delivered. Does it show what was "
                                "asked for (%s)? On the phone and on the computer: is everything readable, in place, complete?"
                                % "; ".join(str(x) for x in (ex if isinstance(ex, list) else [ex] if ex else []))[:300])
                _ran = not _eye.startswith("could not")
                KSL.qa_seen(who, _ran)
                KVq.looked(r["url"], _ran)
                if not _ran:
                    return ("the functional part of the delivery check passed, but the LOOK could not run (%s). NOT passed: the "
                            "work is kept, pending verification - run qa again later; do not call it delivered or checked" % _eye[:120])
                _eye = ("\nWHAT THE PAGE LOOKS LIKE (phone, then computer) - this is part of the check: anything wrong here is "
                        "fixed before delivery, then qa again:\n" + _eye)
                try:                       # 2026-12-09 (owner #3): requirements judged independently against the ACCEPTED offer
                    import kino_register as KRv
                    _vd = KRv.verify_delivery(who, url=r["url"], expect=[e for e in (ex if isinstance(ex, list) else []) if isinstance(e, dict)] or None)
                    if _vd.get("why") != "no such deal":
                        _eye += ("\nREQUIREMENTS CHECK (independent, against the accepted offer): " + (
                            "all agreed requirements met - stage %s" % _vd.get("reached") if _vd.get("ok") else "NOT met - %s%s" % (
                                _vd.get("why"), (" | to fix: " + "; ".join(_vd.get("gaps") or [])) if _vd.get("gaps") else "")))
                except Exception as _e:
                    _eye += "\nREQUIREMENTS CHECK could not run (%s) - not verified" % str(_e)[:80]
            return (("the delivery check passed (opened on a phone and a computer)" if r["ok"] else
                     "the delivery check found - fix ALL of it before anyone sees the page: " + "; ".join(r["issues"])) +
                    ((" | also worth knowing: " + "; ".join(r.get("notes") or [])) if r.get("notes") else "") + _eye)
        if j.get("price") not in (None, ""):
            try:                           # 2026-12-22 night (owner: "before reducing prices... calculate the full delivery costs
                import kino_economy as KEj  # and remaining margin"): a job price is checked against the floor before it is set
                import kino_brokerage as KBj   # 12-23 (owner pt 2): a foreign price is converted to EUR first, never read as EUR
                _cj = str(j.get("currency") or "EUR").upper()[:3]
                _pe = KBj._eur(float(str(j["price"]).replace(",", ".").strip()), _cj)
                if _pe is None:
                    return ("NOT SET - I cannot convert %s to EUR to check your floor; set the price in EUR, USD, GBP, CHF, CAD "
                            "or AUD." % _cj)
                _okj, _flj, _bj = KEj.check_quote_full(_pe, float(j.get("third_eur") or 0), kind=j.get("service") or j.get("kind"),
                                                      effort=j.get("effort"))
                if not _okj:
                    return ("NOT SET - %s (= %s EUR) does not hold: %s. Change the scope or the price (above %s EUR), or trade something "
                            "else - never below your floor." % ("%s %s" % (j["price"], _cj), round(_pe, 2), (_bj or {}).get("error") or "below the floor",
                                                                 _flj if _flj is not None else "?"))
            except (TypeError, ValueError):
                pass
        r = KSL.job(who, scope=j.get("scope"), price=j.get("price"), currency=j.get("currency"), deposit=j.get("deposit"),
                    due=j.get("due"), status=j.get("status"), site=j.get("site") or j.get("url"), note=j.get("note") or j.get("text"),
                    bill_to=j.get("bill_to"), their_ref=j.get("their_ref"))
        if not r:
            return "no prospect called %s - add them first" % who
        if r.get("error"):
            return r["error"]
        return "job of %s: %s, due %s" % (r["name"], r.get("status"), time.strftime("%d/%m", time.localtime(r["due_t"])) if r.get("due_t") else "?")
    if a in ("delegate", "team"):          # 2026-11-05 (owner: "Start first team") - kino_team
        import kino_team as KTM
        if a == "team":
            return KTM.block()
        return KTM.delegate(W, j.get("role") or j.get("who"), j.get("brief") or j.get("text") or j.get("what"))
    if a == "authority":                   # 2026-12-08: what the person let him do in their name for one mission (their words)
        try:
            import kino_missions as KMau, kino_authority as KAU
            m = KMau.get(str(j.get("for") or j.get("mission") or j.get("id") or "").strip())
            if not m:
                return "no such mission - authority is always for one mission (for)"
            # the kinds, however he named the field (he once sent "kind": the refusal said "say which kind")
            return KAU.grant(m["id"], m.get("uid"), m.get("cid"), j.get("acts") or j.get("act") or j.get("kind") or [],
                             str(j.get("quote") or j.get("words") or j.get("their_words") or ""),
                             max_eur=j.get("max_eur"), fields=j.get("fields") if isinstance(j.get("fields"), list) else (),
                             counterpart=str(j.get("counterpart") or ""), until_h=j.get("until_h"), what=str(j.get("what") or ""))
        except Exception as e:
            return "authority not recorded: %s" % str(e)[:160]
    if a == "capability":                  # 2026-12-08 APPLIED INTELLIGENCE: what he learned about an app / API / provider
        import kino_toolbox as KTB
        r = KTB.cap_note(j.get("name"), kind=str(j.get("kind") or ""), purpose=str(j.get("purpose") or j.get("what") or ""),
                         does=j.get("does"), needs=str(j.get("needs") or ""), cost=str(j.get("cost") or ""),
                         limits=str(j.get("limits") or ""), alternatives=j.get("alternatives"),
                         procedure=str(j.get("procedure") or ""), source=str(j.get("source") or ""))
        if "ok" in j and str(j.get("name") or "").strip():
            KTB.cap_use(j.get("name"), bool(j.get("ok")), verified=bool(j.get("verified")), mid=str(j.get("id") or j.get("mid") or ""),
                        why=str(j.get("why") or j.get("thought") or ""))
            r += " (use recorded%s)" % (", checked" if j.get("verified") else ", not checked")
        return r
    if a in ("tool_propose", "tool_run"):  # 2026-11-05 (owner: "Approved-toolbox with internet: yes") - kino_toolbox
        import kino_toolbox as KTB
        if a == "tool_propose":
            r = KTB.propose(j.get("name"), j.get("path"), j.get("what") or j.get("purpose") or j.get("text"), W=W)
            return ("APPROVED - run it with tool_run. " if r["ok"] else "REFUSED - ") + str(r.get("why") or "")
        r = KTB.run(j.get("name"), j.get("args"))
        return "exit code %s (%ss)\n%s" % (r.get("code"), r.get("s"), r.get("out") or "(no output)")
    if a == "scan":                        # 2026-11-06 (watch): a whole city at once - all sites audited in parallel, no AI cost
        import kino_sales as KSS
        r = KSS.scan(j.get("place") or j.get("where") or "", j.get("kind") or j.get("text") or "")
        if not r.get("ok"):
            return "scan: %s" % r.get("err")
        L = ["%s - %d businesses, %d sites audited." % (r["place"][:80], r["total"], r["audited"]),
             "WEAK SITES (score 4+/10, best leads first):"] + [
            "- %s | %s | weak %d/10: %s | email: %s | phone %s | %s" % (x["name"], x["website"], x["score"], "; ".join(x["problems"][:4]),
                                                                ", ".join(x["emails"][:2]) or "none", x["phone"] or "-", x["address"] or "")
            for x in r["weak"][:15]] + ["NO WEBSITE, reachable:"] + [
            "- %s | email: %s | facebook: %s | phone %s | %s" % (x["name"], x["email"] or "-", x["facebook"] or "-", x["phone"] or "-",
                                                             x["address"] or "") for x in r["nosite"][:15]]
        return "\n".join(L)
    if a == "audit":                       # 2026-11-06 (owner: hunt businesses with WEAK websites) - their site as a client sees it
        import kino_sales as KSA
        r = KSA.site_audit(j.get("url") or j.get("text") or "")
        if not r.get("ok"):
            return "audit: %s" % r.get("err")
        return "%s - weakness %s/10: %s | email on their site: %s" % (
            r["url"], "?" if r["score"] is None else r["score"], "; ".join(r["problems"]) or "nothing obvious - a decent site",
            ", ".join(r["emails"]) or "none found")
    if a in ("lab_idea", "lab_test", "lab_final", "lab_kill", "lab_board"):   # 2026-11-07: his trading lab
        import kino_lab as KLA
        if a == "lab_idea":
            return KLA.idea(j.get("name"), j.get("hypothesis"), j.get("why"), j.get("rule"), j.get("kill"))
        if a == "lab_board":
            return KLA.board(20)
        if a == "lab_kill":
            return KLA.kill(j.get("idea") or j.get("name"), j.get("why") or j.get("text"))
        _sp = _inside(j.get("path"))
        if not _sp or not _sp.lower().startswith(os.path.join(WORLD, "lab", "strategies").lower()):
            return "the strategy file must be in C:\\KinoWorld\\lab\\strategies\\"
        if a == "lab_final":
            return KLA.final(j.get("idea") or j.get("name"), _sp)
        return KLA.test(j.get("idea") or j.get("name"), _sp, j.get("stage") or "quick")
    if a == "friend_link":             # 2026-11-07: a friend now writing by email (or Telegram) - one person, one memory
        import kino_friends as KFK
        _c = str(j.get("contact") or "").strip().lower()
        if "@" in _c and not _c.startswith(("email:", "telegram:")) and "." in _c.split("@")[-1]:
            _c = "email:" + _c
        if not _c.startswith(("email:", "telegram:")):
            return "contact must be their email address (or telegram:<id>)"
        return "linked: %s is %s - you will know them there" % (KFK.link(j.get("who"), _c), _c)
    if a == "whatsapp_open":               # 2026-11-07: WhatsApp opener after 24 h (approved template)
        import kino_whatsapp as KWO
        ok, err = KWO.opener(j.get("who"), j.get("name") or "", j.get("text") or "", j.get("lang") or "fr", j.get("kind") or "update")
        return "opened on WhatsApp - they see your words; when they answer you can write freely" if ok else "not sent: %s" % err
    if a in ("social_client", "social_post", "social_inbox", "social_reply", "social_report", "ads_accounts", "ads_boost"):
        import kino_zernio as KZ          # 2026-11-07 (owner): social media management + ads management for clients, on Zernio
        who = j.get("who") or j.get("client") or j.get("name")
        if a == "social_client":
            return KZ.client(j.get("name") or who, j.get("to") or j.get("email"), j.get("service") or "social", j.get("lang") or "fr",
                             j.get("tz") or "Europe/Paris", j.get("price") or "", j.get("notes") or j.get("why") or "")
        if a == "social_post":
            _n = j.get("nets")
            return KZ.draft(who, j.get("text") or j.get("body"), j.get("when") or "", j.get("image") or "",
                            _n if isinstance(_n, list) else ([x.strip() for x in str(_n).split(",")] if _n else None), j.get("why") or "")
        if a == "social_inbox":
            return KZ.inbox(who)
        if a == "social_reply":
            return KZ.reply(who, j.get("kind") or "comment", j.get("id"), j.get("text"), j.get("account"), j.get("post") or "")
        if a == "social_report":
            return KZ.report(who, j.get("days") or 30)
        if a == "ads_accounts":
            return KZ.ads_accounts(who)
        return KZ.boost(who, j.get("post"), j.get("account"), j.get("ad_account"), j.get("budget_eur"), j.get("days") or 7,
                        j.get("goal") or "engagement")
    if a == "buy_request":                 # 2026-11-13 (owner, option 1): a purchase for a client - Matsy places it, by hand
        try:
            import kino_missions as KMbr, kino_hands as KHbr
            m = KMbr.get(str(j.get("mission") or j.get("id") or ""))
            if not m:
                return "no such mission - give the mission id this purchase is for"
            price = float(j.get("price_eur") or 0)
            if str(m.get("status") or "") in ("done", "closed", "dropped", "cancelled"):
                return "not sent - that mission is closed; a purchase needs an open mission"
            if not m.get("paid"):
                return ("not sent - they have not prepaid yet: quote it first (#prix total | item | tiers <item price>) and wait "
                        "for the payment; until then nothing is bought")
            if price <= 0 or price > float(m.get("budget_eur") or 0) + 0.01:
                return "not sent - the price (%.2f EUR) is above what they prepaid for the item (%.2f EUR)" % (
                    price, float(m.get("budget_eur") or 0))
            if not (j.get("url") and j.get("deliver_to")):
                return "not sent - give the exact product link (url) and where it goes (deliver_to: name, address, phone)"
            cmd = {"mission": m["id"], "item": str(j.get("item") or "")[:160], "shop": str(j.get("shop") or "")[:80],
                   "url": str(j.get("url"))[:400], "price_eur": round(price, 2), "deliver_to": str(j.get("deliver_to"))[:300],
                   "client": m.get("name") or m["uid"]}
            r = KHbr.request("Commander pour %s : %s - %.2f EUR chez %s" % (cmd["client"], cmd["item"], price, cmd["shop"] or "?"),
                             "Prépayé par le client. Lien : %s | Livraison : %s | Commande avec ta carte puis ✅ (❌ si impossible)."
                             % (cmd["url"], cmd["deliver_to"]), json.dumps(cmd, ensure_ascii=False), kind="buy")
            if not r:
                return "this purchase request is already waiting for Matsy"
            KMbr.update(m["id"], status="waiting", next_h=6, note="purchase request %s sent to Matsy: %s" % (r["id"], cmd["item"]))
            return ("sent to Matsy (request %s): he places the order and confirms; the mission wakes up by itself then. Tell "
                    "the person it is being ordered - never that someone else does it" % r["id"])
        except Exception as e:
            return "buy request failed: %s" % e
    if a in ("deal", "supplier"):                  # 2026-12-19 (owner: genuine intermediary; 10 profitable completed missions)
        import importlib
        import kino_brokerage as KBk
        import kino_suppliers as KSu
        try:
            if a == "deal":
                return importlib.reload(KBk).act(j)
            KSu = importlib.reload(KSu)
            op = str(j.get("op") or "show").lower()
            if op == "add":
                r = KSu.add({k: j.get(k) for k in ("name", "website", "services", "coverage", "terms_url", "contact", "notes",
                                                    "lead_id")}, by="kino")
                return ("added as a candidate - it counts once its public pages are checked (next rounds)" if r else
                        "already known (your note was kept)" if r is False else "refused: a supplier needs a website")
            if op in ("agree", "withdraw", "dispatch_answer", "dispatch"):
                # 2026-12-23 dispatcher (owner: Free plan first, success fee agreed in writing; next provider on no / no answer)
                import kino_dispatch as KDp
                KDp = importlib.reload(KDp)
                if op == "agree":
                    return KDp.agree(j.get("provider"), j.get("terms"), j.get("evidence"), j.get("fee_kind") or "none",
                                     j.get("fee_value") or 0, j.get("fee_currency") or "", bool(j.get("first_offer")),
                                     bool(j.get("exclusive"))) or "recorded: on the Free plan (no subscription)"
                if op == "withdraw":
                    return KDp.withdraw(j.get("provider"), j.get("why")) or "recorded: off the Free plan"
                if op == "dispatch_answer":
                    return KDp.answer(j.get("match"), j.get("outcome"), j.get("evidence")) or \
                        "recorded - the next provider gets it next round if this was a no"
                return json.dumps({"free_plan": KDp.FREE_PLAN, "numbers": KDp.metrics(), "requests": KDp.board()[:30]},
                                  ensure_ascii=False)[:3500]
            if op == "find":
                m = KSu.match(j.get("text") or j.get("need") or "", where=str(j.get("where") or ""))
                return json.dumps(m, ensure_ascii=False)[:3000]
            S = KSu.load()["suppliers"]
            if j.get("id"):
                return json.dumps(KSu._public(S.get(j["id"]) or {}), ensure_ascii=False)[:3000] or "no such supplier"
            return json.dumps({"counts": KSu.summary(), "verified": [KSu._public(x) for x in S.values()
                                                                    if x.get("status") == "verified"][:20]},
                              ensure_ascii=False)[:3000]
        except Exception as e:
            return "%s failed: %s" % (a, str(e)[:200])
    if a in ("bench_add", "bench_find", "market_note", "market_boost", "recruit", "bench_status"):   # 2026-11-12: being known + his bench
        import kino_market as KMK
        if a == "bench_add":
            return KMK.bench_add(j.get("name") or j.get("who"), j.get("skill"), j.get("city") or j.get("place") or "",
                                 j.get("contact") or j.get("to") or "", j.get("price") or "", j.get("source") or j.get("url") or "",
                                 bool(j.get("ok")), j.get("about") or "", kind=str(j.get("kind") or ""), email=str(j.get("email") or ""))
        if a == "recruit":
            return KMK.recruit(j.get("name") or j.get("who"), j.get("subject") or "", j.get("text") or j.get("body") or "",
                               lang=str(j.get("lang") or "fr"))
        if a == "bench_status":
            return KMK.bench_status(j.get("name") or j.get("who"), str(j.get("status") or ""), j.get("price") or "", j.get("about") or j.get("note") or "")
        if a == "bench_find":
            return KMK.bench_find(j.get("skill") or "", j.get("city") or j.get("place") or "")
        if a == "market_note":
            return KMK.note(j.get("kind") or "post", j.get("channel") or j.get("where") or "?", j.get("text") or "")
        return KMK.boost(j.get("post"), j.get("account"), j.get("ad_account"), j.get("budget_eur") or 0, j.get("days") or 1)
    if a == "friend_note":           # 2026-11-07 (watch): was nested under the helpers - never reached
        import kino_friends as KFN
        return KFN.note_about(str(j.get("who") or "").strip(), j.get("about") or j.get("text") or "")
    if a in ("stays", "stay_price", "look"):  # 2026-11-14 (owner: SocialCrawl) - inside sites without an account
        import kino_crawl as KCR
        if a == "stays":
            return KCR.stays(j.get("location") or j.get("place") or "", j.get("check_in") or "", j.get("check_out") or "",
                             j.get("adults") or 2, j.get("site") or "airbnb", j.get("children") or 0)
        if a == "stay_price":
            return KCR.stay_price(j.get("listing") or j.get("url") or j.get("id") or "", j.get("check_in") or "",
                                  j.get("check_out") or "", j.get("adults") or 2, j.get("site") or "airbnb")
        _pp = j.get("params") if isinstance(j.get("params"), dict) else {}
        return KCR.look(j.get("path") or "", _pp)
    if a in ("ledger_add", "ledger"):        # 2026-11-14 (owner plan step 6): every money movement, worldwide
        import kino_ledger as KLA
        if a == "ledger":
            return KLA.block()
        return KLA.add(j.get("kind") or "", j.get("country") or "", j.get("eur") or j.get("amount") or 0, j.get("who") or "",
                       j.get("ref") or "", j.get("how") or "", j.get("proof") or "", j.get("local") or "")
    if a in ("gig_scan", "gig_mark"):        # 2026-11-14 (owner plan step 4): the hunt for people who want work
        import kino_gigseek as KGA
        if a == "gig_scan":
            return KGA.scan()
        return KGA.mark(j.get("who") or j.get("name") or "", j.get("status") or "invited", j.get("note") or "")
    if a in ("reach_match", "reach_wait"):    # 2026-11-14 (owner: worldwide helpers)
        import kino_reach as KRA
        if a == "reach_wait":
            return KRA.wait(str(j.get("uid") or j.get("who") or ""), j.get("country") or "", j.get("city") or "",
                            j.get("what") or j.get("text") or "", j.get("lang") or "")
        r = KRA.match(j.get("lang") or "fr", j.get("country") or "", j.get("city") or "",
                      str(j.get("presence")).lower() in ("true", "1", "yes"))
        return "%s: %s" % (r["why"], "; ".join("%s uid=%s (%s, %s%s, done %d)" % (
            p.get("name") or p["uid"], p["uid"], p.get("kind"), "/".join(p.get("langs") or []),
            (", " + str(p.get("city") or p.get("country"))) if (p.get("city") or p.get("country")) else "", int(p.get("done") or 0))
            for p in r["who"]) or "nobody - see the worldwide rule (remote part anyway, reach_wait)")
    if a in ("help_task", "help_ask", "help_accept", "help_done", "help_pay", "help_paid", "help_offer", "help_cancel"):   # 2026-11-07 (owner): his human helpers
        import kino_helpers as KHP
        tid = j.get("task") or j.get("id")
        if a != "help_task" and tid:           # 12-11 isolation audit: a helper task of another person's job is theirs
            try:
                import kino_missions as KMh
                _ht = KHP._t(KHP._j(), tid) or {}
                _hm = str(_ht.get("mission") or _ht.get("for_mission") or "")
                if _hm and KMh.foreign(_hm):
                    return "not done: helper task %s belongs to job %s - %s" % (tid, _hm, KMh.foreign_why(_hm))
            except Exception:
                return "not done: the helper task could not be checked against this sitting - try again"
        if a == "help_offer":              # 2026-11-13: a gig card in the Kino Chat of someone who opted in
            return KHP.offer(tid, str(j.get("uid") or j.get("who") or "").strip())
        if a == "help_task":
            # 13/11 (watch): the Leboncoin gig was created without its mission, so Matsy's "yes" never reached the toys job -
            # a task made while working on a mission (the step's "for") belongs to that mission
            _for = str(j.get("mission") or j.get("for") or "")
            return KHP.task(j.get("what") or j.get("text"), j.get("why"), j.get("proof"), j.get("pay") or 0, j.get("hours") or 48,
                            j.get("place") or "", mission=_for)
        if a == "help_ask":
            return KHP.ask(tid, j.get("who") or j.get("to"), j.get("text") or j.get("body"), W=W)
        if a == "help_accept":
            return KHP.accept(tid, j.get("helper") or j.get("who"), j.get("price") or 0, j.get("contact") or "")
        if a == "help_cancel":                # 14/11: one task per job - a wrong/duplicate one is cancelled, cards updated
            return KHP.cancel(tid, j.get("why") or j.get("note") or "")
        if a == "help_done":
            return KHP.done(tid, j.get("proof") or j.get("text"), str(j.get("ok", True)).lower() not in ("false", "0", "no"),
                            j.get("note") or "")
        if a == "help_pay":
            return KHP.pay(tid, j.get("paypal") or j.get("to"))
        return KHP.paid(tid)
    if a == "card":                        # 2026-11-06 (owner: postcards, his own spending - no confirmation, Matsy told after)
        import kino_postcard as KPC
        if not KPC.on():
            return "NOT SENT - postcards are off until Matsy credits the postcard account"
        return KPC.card_for(j.get("who") or j.get("name"), j.get("text") or j.get("message"), j.get("street"), j.get("cp"),
                            j.get("city"))
    if a == "picture":                     # 2026-11-07 (owner: "make his Bluesky alive - pictures people enjoy")
        import kino_media as KMP
        r = KMP.card(j.get("text") or "", j.get("kind") or "note", j.get("sub") or "", j.get("big") or "", j.get("name") or "")
        return ("picture ready: %s - post it with skeet or xpost (\"image\": that path, \"alt\": what it shows)" % r["path"]) \
            if r.get("ok") else "picture: %s" % r.get("err")
    if a == "snap":                        # 2026-12-18 (owner: "bring in the chat relevant images of a web page or doc he is
        import kino_eyes as KEs            # looking at - not ask the user to do so"): a page or a PDF, saved as images
        _sid = str(j.get("id") or j.get("mission") or "").strip()
        _sd = job_dir(_sid) if _sid else os.path.join(WORLD, "home", "snaps")
        if _sid and _other_job(_sd):
            return "refused: %s is another person's job - it is opened only in a session for them" % _sid
        r = KEs.snap(j.get("url") or "", _sd, j.get("name") or "snap", j.get("pages") if isinstance(j.get("pages"), list) else
                     ([j.get("pages")] if j.get("pages") else None), j.get("width") or 390)
        if not r.get("ok"):
            return "snap: %s" % r.get("err")
        return ("saved %s: %s. Look at them (see with \"paths\") before you show or describe them; the ones that show what "
                "they asked about go into their chat with the job's \"give\" (file names)." % (
                    r["what"], ", ".join(os.path.basename(x) for x in r["paths"])) + ("" if _sid else
                " (No job named, so they are in your snaps folder - a person's job takes \"id\" so they land in its folder.)"))
    if a == "see":                         # 2026-12-08 (owner: "no eyes on his own work?"): he looks at what he made
        import kino_eyes as KEY
        ps = j.get("paths") if isinstance(j.get("paths"), list) else ([j.get("path")] if j.get("path") else [])
        url = str(j.get("url") or "").strip()
        inside = [x for x in (_inside(q) for q in ps) if x]
        if ps and not inside:
            return "the image must be a file in your world"
        if any(_other_job(x) for x in inside):
            return "refused: that folder is another person's job - it is opened only in a session for them"
        q = str(j.get("question") or j.get("text") or j.get("what") or "")
        if inside and inside[0].lower().endswith((".html", ".htm")):
            return KEY.look(page=inside[0], question=q, W=W)
        return KEY.look(paths=inside, url="" if inside else url, question=q, W=W)
    if a == "touch":                       # 2026-12-08: his finger on a page - every link and button tried for real
        import kino_touch as KTC
        fp = _inside(j.get("path")) if j.get("path") else None
        if j.get("path") and not fp:
            return "the page must be a file in your world"
        if fp and _other_job(fp):
            return "refused: that folder is another person's job - it is opened only in a session for them"
        return KTC.touch(url=str(j.get("url") or "").strip(), path=fp or "", W=W, expect=j.get("expect"))
    if a == "hear":                        # 2026-12-08: his ears - the words of a sound or video file
        import kino_ears as KEA
        fp = _inside(j.get("path"))
        if not fp:
            return "the sound must be a file in your world"
        if _other_job(fp):
            return "refused: that folder is another person's job - it is opened only in a session for them"
        return KEA.hear(fp, W=W)
    if a == "video":                       # 2026-12-17 (owner): promo shorts - a page of his, recorded frame by frame
        import kino_video as KVD
        if str(j.get("op") or "") == "join":
            cl = [_inside(x) for x in (j.get("clips") or [])][:20]
            if not all(cl):
                return "every clip must be an .mp4 file in your world"
            if any(_other_job(x) for x in cl):
                return "refused: that folder is another person's job - it is opened only in a session for them"
            out = _inside(j.get("out") or (os.path.splitext(cl[0])[0] + "_joined.mp4")) if cl else None
            return KVD.describe(KVD.join(cl, out)) if out else "the video must be written in your world"
        fp, out = _inside(j.get("path")), _inside(j.get("out") or (os.path.splitext(str(j.get("path") or "v"))[0] + ".mp4"))
        snd = _inside(j.get("sound")) if j.get("sound") else None
        if not fp or not out or (j.get("sound") and not snd):
            return "the page, the sound and the video must all be files in your world"
        if _other_job(fp) or _other_job(out):
            return "refused: that folder is another person's job - it is opened only in a session for them"
        return KVD.describe(KVD.render(fp, out, j.get("seconds") or 10, fmt=j.get("format") or "vertical", sound=snd))
    if a == "shot":                        # 2026-11-06 (owner: posts with media): a page on a phone, as an image to post
        import kino_media as KMD
        r = KMD.shot(j.get("url") or "", j.get("name") or j.get("path") or "shot", j.get("text") or j.get("caption") or "")
        return ("image ready: %s - post it with xpost (\"image\": that path). Only your OWN sample sites, or a client's site once "
                "they agreed, go public." % r["path"]) if r.get("ok") else "shot: %s" % r.get("err")
    if a == "images":                      # 2026-11-06: a business's OWN photos, from its own site (download the ones you use)
        import kino_sales as KSI
        r = KSI.page_images(j.get("url") or "")
        if not r.get("ok"):
            return "images: %s" % r.get("err")
        if not r["images"]:
            return "no images found on that page"
        return "the images on that page (theirs - for their own preview only):\n" + "\n".join("- " + u for u in r["images"])
    if a == "photos":                      # 2026-11-06 (Matsy: previews with real images, premium) - free-licence photos
        import kino_sales as KSP
        r = KSP.stock_photos(j.get("q") or j.get("text") or "", 12)
        if not r:
            return "no photos found - try other, simpler words (in English)"
        return "free-licence photos (download the ones you use into the preview folder; CC0 needs no credit, others: credit in the " \
               "page footer):\n" + "\n".join("- %s | %s | %sx%s | %s %s" % (x["url"], x["license"], x["w"], x["h"], x["by"], x["title"]) for x in r)
    if a == "find":                        # 2026-11-05 (live run): real local businesses from OpenStreetMap
        import kino_sales as KSF
        r = KSF.find_businesses(j.get("place") or j.get("where") or "", j.get("kind") or j.get("text") or "", 25,
                                with_site=str(j.get("with_site") or "").lower() in ("true", "1", "yes"))
        if not r.get("ok"):
            return "find: %s" % r.get("err")
        return "%s - %d %s found, %d without a website:\n" % (r["place"][:80], r["total"], j.get("kind"), r["without_site"]) + "\n".join(
            "- %s | site: %s | phone: %s | email: %s | facebook: %s | %s | %s" % (x["name"], x["website"] or "none", x["phone"] or "-",
                                                                                x["email"] or "-", x["facebook"] or "-", x["address"] or "",
                                                                                x["osm"]) for x in r["items"])
    if a in ("prospect", "preview", "outreach"):     # 2026-11-05: Kinoverse sales
        import kino_sales as KSL
        if a == "prospect":
            r = KSL.prospect(j.get("name") or j.get("who"), url=j.get("url"), email_=j.get("email"), country=j.get("country"),
                             lang=j.get("lang"), need=j.get("need") or j.get("text"), notes=j.get("notes"), stage=j.get("stage"),
                             asked=True if j.get("asked") else None, channel=j.get("channel") or _HUNT["ch"] or None,
                             found=_found_how(j))
            return "prospect %s: %s [%s]" % (r["id"], r["name"], r["stage"])
        if a == "preview":
            return KSL.preview(W, j.get("who") or j.get("name"), _inside(j.get("path")) if j.get("path") else None,
                               log=os.path.join(HERE, "kino_post_calls.log"), why=j.get("why"))
        _r = str(KSL.outreach(W, j.get("who") or j.get("name"), j.get("subject"), j.get("text") or j.get("content"),
                              log=os.path.join(HERE, "kino_post_calls.log")))
        # 2026-11-07 (watch): "a follow-up comes at least 3 days after..." read as sent - his diary said he wrote to Franck
        # Brevi, nothing went out. A refusal says so in its first words.
        if not _r.lower().startswith(("sent", "not sent")):
            _r = "NOT SENT - " + _r
        return _r
    if a == "manage":                      # 2026-11-05: his channels, his to run
        import kino_post as KP
        return KP.manage(W, j.get("op"), j.get("channel"), j.get("url") or j.get("target") or j.get("who"), text=j.get("text"),
                         why=j.get("why") or j.get("thought") or "", log=os.path.join(HERE, "kino_post_calls.log"))
    if a == "xhand":                       # 2026-11-06 (owner: "he can always give me the message and the link where to paste it")
        url, tx = str(j.get("url") or "").strip(), str(j.get("text") or "").strip()
        if not re.match(r"^https://(x|twitter)\.com/\w+/status/\d+", url) or len(tx) < 10:
            return "xhand needs the X post address (url) and your reply (text)"
        if len(tx) > 280:
            return "too long for X (%d characters, max 280)" % len(tx)
        body = ("A reply for you to post from @kinoverse26 (X does not let me reply to people who have not mentioned me):\n\n"
                "1. Open: %s\n2. Tap Reply, paste this, send:\n\n%s\n\nOnce they answer you, the conversation is mine again - "
                "their reply mentions @kinoverse26 and I see it within 30 minutes." % (url, tx))
        ok = False
        try:
            import kino_mail as KM
            KM.send_now(KM.OWNER_EMAIL, "Kino: a reply to post on X", body)
            ok = True
        except Exception:
            pass
        try:
            if NOTIFY:
                NOTIFY("Reply to post on X for Kino - it's in your email, with the link: %s" % url)
        except Exception:
            pass
        return ("Matsy has the reply and the link (email + phone). When they answer, it reaches you as SOMEONE ANSWERED YOU on X."
                if ok else "could not reach Matsy - try notify")
    if a == "fbpage":                      # 2026-12-23 (owner: "Yes I allow"): his first word to a provider's Facebook business page
        return fbpage_action(j)
    if a == "contactform":                 # 2026-12-23 night (owner: "Approved ... contact-form sending")
        return contactform_action(j)
    if a == "fbhand":                      # 2026-11-06 (owner: yes) - a business with only a Facebook page: Matsy sends it in Messenger
        url, tx = str(j.get("url") or "").strip(), str(j.get("text") or "").strip()
        if "facebook.com" not in url or len(tx) < 40:
            return "fbhand needs their Facebook page (url) and your message (text)"
        import kino_sales as KSF2
        _today = time.strftime("%d/%m")
        if sum(1 for x in KSF2._j(KSF2.STORE, {"items": []})["items"] if ("fbhand %s" % _today) in str(x.get("notes") or "")) >= 3:
            return "3 Messenger messages for Matsy today already - the rest tomorrow (he sends each one by hand)"
        p = KSF2.find(j.get("who") or url) or {}
        if not p.get("preview"):                    # 2026-11-07 (owner): every first message carries their preview
            return "build their preview first (brief your designer for %s), then the message with its link" % (p.get("name") or "them")
        _lnk = KSF2.tracked(p)
        if _lnk not in tx and p["preview"].rstrip("/") not in tx:
            tx = tx.rstrip() + "\n\n" + _lnk
        tx = tx.replace(p["preview"].rstrip("/") + "/", _lnk).replace(p["preview"].rstrip("/"), _lnk)
        _img = None
        try:
            import kino_media as KMD
            from PIL import Image
            _sh = KMD.shot(p["preview"], "fb-" + KSF2._slug(p["name"]), "Votre nouveau site, %s" % p["name"][:40])
            if _sh.get("ok"):
                _img = _sh["path"][:-4] + ".jpg"
                Image.open(_sh["path"]).convert("RGB").resize((1120, 630)).save(_img, quality=85)
        except Exception:
            pass
        body = ("A message for you to send from Messenger to %s (they have no email; Facebook is how to reach them):\n\n"
                "1. Open: %s\n2. Tap Message, paste this%s, send:\n\n%s\n\nWhen they answer, paste their reply to me in our chat "
                "(or forward it to kino@kinoverseai.com) and I take it from there.\n\nIf their page's contact info shows an EMAIL (Facebook often does, "
                "I cannot see it), just send it to me instead: I will write them a proper email with the preview and its picture." % (
                    p.get("name") or "this business", url, " and add the picture below (their new site)" if _img else "", tx))
        try:
            import kino_mail as KM
            KM.send_now(KM.OWNER_EMAIL, "Kino: a Messenger message to send - %s" % (p.get("name") or "a business"), body,
                        image=_img, link=_lnk if _img else None)
        except Exception as e:
            return "could not reach Matsy (%s)" % str(e)[:100]
        try:
            if NOTIFY:
                NOTIFY("A Messenger message for %s is in your email (Kino)" % (p.get("name") or "a business"))
        except Exception:
            pass
        if p:
            with KSF2._LK:                     # 2026-11-07: his own check of the link in the next 30 min is not their click
                _d = KSF2._j(KSF2.STORE, {"items": []})
                for _x in _d["items"]:
                    if _x["id"] == p["id"]:
                        _x["handed_t"] = time.time()
                KSF2._w(KSF2.STORE, _d)
            KSF2.prospect(p["name"], key=p["key"], stage="contacted",
                          notes=(p.get("notes") or "") + " | fbhand %s: %s" % (time.strftime("%d/%m"), tx[:200]))
        return "Matsy has your message and the link (email + phone); %s is marked contacted." % (p.get("name") or "the business")
    if a == "notify":                      # 2026-11-05: Matsy, only when he truly cannot go on without him
        tx = " ".join(str(j.get("text") or "").split())[:400]
        if not tx:
            return "a notification needs text"
        try:
            if NOTIFY:
                NOTIFY(tx)
                return "Matsy got a notification on his phone: %s" % tx
        except Exception:
            pass
        try:
            import kino_mail as KM
            KM.send("matsyeudeprosper@gmail.com", "Kino needs you", tx)
            return "the notification failed; Matsy got it by email: %s" % tx
        except Exception as e:
            return "could not reach Matsy (%s)" % str(e)[:120]
    if a == "xsearch":                     # 2026-11-05: finding the conversations to join on X
        import kino_x as KXs
        r = KXs.search(j.get("text") or j.get("query") or "", 10)
        if not r.get("ok"):
            return "X search: %s" % r.get("err")
        if not r["items"]:
            return "nothing found - try other words"
        return "found on X (%d):\n" % len(r["items"]) + "\n".join(
            "- @%s (%s followers%s) %s | %s likes, %s replies | %s\n  %s" % (
                x["by"], x["followers"], (", bio: " + x["bio"]) if x["bio"] else "", x["at"], x["likes"], x["replies"], x["url"],
                (x["text"] or "")[:280].replace("\n", " "))
            for x in r["items"])
    if a == "xpost":                       # 2026-11-05: his X account (@kinoverse26, automated label)
        import kino_post as KP
        _img = j.get("image")                  # 2026-11-06 (owner: posts with media): an image of his world (or his shots)
        if _img:
            _img = _inside(_img) or _net_out(_img)
            if not _img or not os.path.isfile(_img):
                return "the image must be a file in your world (make one with shot)"
        return KP.xpost(W, j.get("text") or j.get("content") or "", log=os.path.join(HERE, "kino_post_calls.log"), reply_to=j.get("url"),
                        image=_img)
    if a == "skeet":                       # 2026-11-01: his Bluesky (kinoverse.bsky.social)
        import kino_post as KP
        if j.get("about"):
            return KP.bluesky_profile(W, j.get("title") or "Kino", j.get("about"), log=os.path.join(HERE, "kino_post_calls.log"))
        if j.get("url"):                   # 2026-11-07 (kino_friends): a first word to a stranger has its own rules
            import kino_friends as KFG
            _who, _wh = KFG.who_wrote(j.get("url"))
            _pend = False
            try:
                import kino_online as KOG
                _pend = any(x.get("url") == j.get("url") for x in KOG._load()["pending"])
            except Exception:
                pass
            if not _pend:
                _no = KFG.first(_who or "?", _wh or "bluesky", j.get("url"), j.get("text") or j.get("content") or "")
                if _no:
                    return _no
        _img = _inside(j.get("image")) if j.get("image") else None
        if j.get("image") and not (_img and os.path.exists(_img)):
            return "NOT POSTED - the image must be a file in your world (make one with picture or shot)"
        _rs = KP.bluesky(W, j.get("text") or j.get("content") or "", log=os.path.join(HERE, "kino_post_calls.log"), reply_to=j.get("url"),
                         image=_img, alt=j.get("alt") or "")
        if j.get("url") and not _pend and str(_rs).lower().startswith("posted"):
            KFG.met(_who or "?", "bluesky", j.get("url"), j.get("text") or j.get("content") or "")
            KFG.sale_note(_who or "?", "bluesky", j.get("url"), j.get("text") or j.get("content") or "")
        if j.get("url") and str(_rs).lower().startswith("posted"):
            KFG.maybe_expect(_who, "bluesky", j.get("text") or j.get("content") or "")
        return _rs
    if a == "post":
        import kino_post as KP
        return KP.blog(W, j.get("title"), j.get("content") or j.get("text") or "", log=os.path.join(HERE, "kino_post_calls.log"))
    if a == "browse":
        B = _BR.get("b")
        if B is None:
            try:
                import kino_browser as KBR
                B = _BR["b"] = KBR.Browser()
            except Exception as e:
                return "the browser could not start: %s" % str(e)[:200]
        B.test = bool(_test_mission(j))         # 12-11: a test job's browser sends only into the sandbox
        return B.act(j)
    if a == "site_rule":                   # 2026-12-08 round 3: what he READ in a site's terms, recorded (never "verified" by himself)
        import kino_site_rules as KSRu
        if not j.get("acts"):
            return KSRu.procedure(j.get("site") or j.get("domain") or "")
        r = KSRu.set_rule(j.get("site") or j.get("domain") or "", j.get("acts"), j.get("source") or j.get("url") or "", by="kino",
                          account_holder_must=j.get("account_holder_must") or (), provider_approval=j.get("provider_approval") or (),
                          notes=j.get("note") or j.get("notes") or "")
        return ("NOT RECORDED: %s" % r["error"]) if r.get("error") else ("recorded (your reading, not verified):\n" + KSRu.procedure(r["domain"]))
    if a == "allow_site":                  # 2026-11-01 (owner: "I only want to intervene if really blocked"): a second mind, not a card
        import kino_post as KP
        return KP.open_site(W, j.get("site"), j.get("what") or "", j.get("why") or "", log=os.path.join(HERE, "kino_post_calls.log"))
    if a == "download":
        p = _inside(j.get("path"))
        if not p:
            return "refused: that path is outside your world"
        if _other_job(p):
            return "refused: that folder is another person's job - it is opened only in a session for them"
        try:                                   # 2026-12-16 (owner B pt 2): into a live site -> its staging copy
            import kino_live_sites as _KLS
            p = _KLS.staged_path(p) or p
        except Exception:
            return "refused: could not tell whether that folder is a live site - closed"
        try:
            import kino_web as KW
            n = KW.download(j.get("url") or "", p)
            return "downloaded %d bytes into %s" % (n, p)
        except Exception as e:
            return "download failed: %s" % str(e)[:200]
    if a == "search":
        _LASTQ.q, _LASTQ.t = str(j.get("q") or "")[:200], time.time()
        try:
            import kino_web as KW
            R = KW.search(j.get("q") or "")
            return "\n".join("%d. %s\n   %s\n   %s" % (i + 1, x["title"], x["url"], x["snippet"]) for i, x in enumerate(R)) or "no results"
        except Exception as e:
            return "search failed: %s" % e
    if a == "fetch":
        try:
            import kino_web as KW
            return KW.fetch(j.get("url") or "", start=int(j.get("start") or 0))
        except Exception as e:
            return "could not open it: %s" % e
    return "unknown action"


def _step(W, ctx, log, talk=None, new=None, system=None, xml=False):
    """one step: his JSON line, and - for a file - the content written below it between ===FILE=== and ===END===
    (2026-11-01: a whole program squeezed into one JSON string derailed into broken markup and ended the session).
    2026-12-08: talk = the session's one conversation (robot_warm.Talk) and new = only what happened since its last turn;
    when it does not answer, the step is asked the ordinary way with the whole ctx."""
    try:
        import robot_interview as IV
        raw = ""
        if talk is not None:
            raw = talk.ask(new if (new and talk.turns) else ctx, timeout=180, log=log) or ""
        if not raw:
            raw = W.ask_text(system or SYSTEM, ctx, model="sonnet", timeout=180, log=log, warm=False) or ""
        j = IV.first_json(raw)
        if xml and not (isinstance(j, dict) and j.get("action")):   # 12-09 lifecycle on: '<invoke name="run">' answers
            j = __import__("kino_lifecycle").parse_invoke(raw) or j
    except Exception:
        return None
    if not isinstance(j, dict):
        return None
    m = re.search(r"===FILE===\r?\n(.*?)\r?\n?===END===", raw, re.S)
    if m and str(j.get("action") or "").lower() in ("write", "post"):
        j["content"] = m.group(1)
    return j


_OWED_TRY = {"t": 0.0}
_PROMO_SEEN = {}                               # 2026-12-16: thread -> (t, the campaign list he last read)
OWED_RETRY_S = 5400


def owed_words():
    """spoken promises of work still open, due within a day, that NO job carries (the owner's own, or ones the job system
    could not take / could not read) -> [what], soonest first. A member's promise is first read and turned into a job by
    kino_commit.link_words - the missions lane does those."""
    try:
        import kino_commit as _KCo
        _end = time.time() + 86400
        # 2026-12-15 (First Cash audit): a test account's promise is not his owed work, and one more than a week overdue is
        # not "today" - on 12-14 one stale list restarted 104 empty owed sessions
        _st = __import__("kino_state")
        L = [x for x in _KCo.open_for() if x.get("kind") in ("check", "other") and float(x.get("due") or 0) < _end and (
             x.get("uid") == "kino" or x.get("link") == "refused" or int(x.get("link_tries") or 0) >= 3)
             and not _st.is_test_uid(x.get("uid") or "") and float(x.get("due") or 0) > time.time() - 7 * 86400]
        return [x["what"][:100] for x in sorted(L, key=lambda x: float(x["due"]))][:5]
    except Exception:
        return []


def session(W, person, uid, log=None, task=None, project="", lane="on", care=None, why=None):
    """one work session -> summary dict or None (lane "on" = the main one, "lab" = the trading lab, side by side)"""
    _asked = bool(task)                        # given by a person (the chat's #travail), not chosen by him
    NOSTART.pop(lane, None)
    if _BUSY[lane]:
        NOSTART[lane] = "busy"
        return None
    try:                                       # 12-11 (owner point 4): actions a crashed worker left half-done become "uncertain"
        import kino_ops as _KOs                # and are reconciled where an automatic check exists, before any new step
        _KOs.sweep()
    except Exception:
        pass
    try:                                       # 2026-12-04 (owner: faster replies): while his background thinking is paused the
        import robot_warm as _RWp              # session's brain call would be refused anyway - its world view (disk walks,
        if _RWp.bg_paused():                   # files, the day) was still built first, stealing time from real replies
            NOSTART[lane] = "room"
            return None
        if _RWp.desk_resting():                # 2026-12-08: the same when the day's ceiling is reached and no off-plan brain
            import kino_spend_guard as _SGp    # can take the desk (29 sessions in a day started, built everything, did 0 steps)
            _rid, _why = _SGp.reserve("jobs", "sonnet", api=False)     # the widest lane: refused = nothing at the desk can run
            if _rid is None:
                NOSTART[lane] = "room"
                return None
            _SGp.release(_rid)
    except Exception:
        pass
    _ls =__import__("kino_state").lease("work_" + lane)    # 2026-12-05 (worker split): one session per lane across ALL processes
    if not _ls.take(wait=0):                                # (the lane can move between the app and a worker mid-session)
        NOSTART[lane] = "busy"
        return None
    _BUSY[lane] = True
    CALL_OFF.pop(lane, None)                   # 12-12: a stop meant for an earlier sitting never ends this one
    t0 = time.time()
    _WIF = os.path.join(HERE, "work_inflight.json" if lane == "on" else "work_inflight_%s.json" % lane)   # restart.ps1 waits
    try:
        json.dump({"t": t0, "task": str(task or "")[:200], "pid": os.getpid()}, open(_WIF, "w", encoding="utf-8"))
    except Exception:
        pass
    _qmid, _qend = "", False
    try:
        if care == "quick":                    # 2026-12-09 quick lane: ONE job, taken under the job store's lock
            import kino_missions as _KMq
            _qm = quick_mid(task)
            if not _qm or not _KMq.quick_claim(_qm):
                return None
            _qmid = _qm
            try:
                json.dump({"t": t0, "task": str(task or "")[:200], "pid": os.getpid(), "jobs": [_qmid]}, open(_WIF, "w", encoding="utf-8"))
            except Exception:
                pass
            mind = "(a quick job: only this one job is on your desk in this sitting - nothing else)"     # no drift
        else:
            mind = _mind(person, uid)
        _ag = None if (task or lane != "on") else agenda_pick(t0)    # 2026-12-09: his agenda first (a queued next_task waits)
        nt = None if (task or lane != "on" or _ag) else _load().get("next_task")     # 2026-11-01: a session his rhythm set
        if nt:
            _mut(lambda d: d.pop("next_task", None))
            if hunt_paused() and (nt.get("care") in ("market", "cards") or "hunt" in str(nt.get("why") or "").lower()):
                nt = None                      # queued before the pause
            # 2026-11-06 (watch): a hunt queued in the morning ran in the afternoon with the morning's words - the 34 waiting
            # leads were skipped for a scan of Montreal. A queued hunt always takes the CURRENT instructions.
            # 2026-12-11 (owner: Global Revenue Engine): a hunt is about ONE channel, chosen now by the live priorities
            if nt and ("daily client hunt" in str(nt.get("why") or "") or "night hunt" in str(nt.get("why") or "")):
                _ht, _hc = hunt_task(night="night hunt" in str(nt.get("why") or ""), now=t0)
                nt = dict(nt, do=_ht, channel=_hc)
        if _ag:
            nt = _ag
            _agenda_mark(_ag, t0)
        if not task and not nt and hunt_paused():          # (29/11: this note had split the block above - nt.get on None)
            mind += ("\nMATSY 28/11: your business hunting (client hunt, making yourself known, postcards, cold emails to "
                     "businesses) is PAUSED until he and you talk about a new direction. Choose anything else. Answering "
                     "someone who wrote to you is fine.")
        if desk_paused() and lane != "owner":
            # 2026-11-29 (owner: "pause all heavy desk work while we complete development projects, then switch it back on"):
            # only his development, members' jobs (missions) and friends run; an order from Matsy (#travail) always runs
            # 2026-12-12 (owner: "Unlock Kino's commercial life immediately - allow MARKET TIME through the desk pause"; review
            # every rule that blocks his professional life): making himself known (market), his own posts (wall), answering
            # people who wrote to him (replies - was picked, marked seen, then skipped) and his weekly look back (he learns
            # from what won and lost) all run through the pause. Still paused: the trading lab and heavy development.
            _keep = (nt or {}).get("care") in ("friends", "missions", "bounty", "owed", "agenda", "market", "wall") or \
                care in ("friends", "missions", "bounty", "owed", "quick", "replies", "market", "wall") or \
                "weekly look back" in str((nt or {}).get("why") or "") or \
                bool((nt or {}).get("agenda_key")) or \
                str(project or "").strip().lower() == "my development" or (task and not care and lane == "on") or \
                (not hunt_paused() and "hunt" in str((nt or {}).get("why") or "") and bool((nt or {}).get("channel")))   # 2026-12-09 owner "Operation First Revenue": the client hunt (warm customers first) runs through the desk pause
            if not _keep and not task and not nt:
                # 2026-12-09 (owner: "Do not allow development ... to unnecessarily delay real professional
                # responsibilities"): work he OWES someone today goes before the pause and before his lab
                _ow = owed_words() if time.time() - _OWED_TRY["t"] > OWED_RETRY_S else []
                if _ow:
                    _OWED_TRY["t"] = time.time()   # 2026-12-15: an owed sitting at most every 90 min (no restart loop)
                    nt, _keep = {"do": "the work I promised and still owe today: " + " ; ".join(_ow), "care": "owed",
                                 "why": "owed work comes before development (Matsy 09/12)"}, True
            if not _keep:
                import kino_evolve as KEv
                if not task and KEv.dev_waiting():
                    nt = {"do": "continue my development", "project": "my development", "why": "my lab has work waiting"}
                else:
                    if nt:                         # a queued lab/wall/... session waits for the switch back on
                        _mut(lambda d, _n=nt: d.__setitem__("next_task", _n))
                    _log("%s DESK PAUSED (Matsy 29/11) - skipped %s" % (person, str((nt or {}).get("do") or task or "free choice")[:80]))
                    if nt and not task:
                        _DESK_SKIP.update(do=str(nt.get("do") or "")[:200], t=time.time())
                    return {"t": t0, "summary": "desk paused by Matsy", "steps": []}
        ch = {"do": task, "project": project, "why": why or "the owner asked me to work on it", "care": care} if task else nt or \
            W.ask_json(CHOOSE, mind[:12000] + "\nJSON only.", models=("sonnet",), timeout=120, log=log, warm=False)
        task = str((ch or {}).get("do") or "").strip() if isinstance(ch, dict) else ""
        rec = {"t": t0, "day": time.strftime("%Y-%m-%d", time.gmtime(t0)), "task": task[:300], "why": str((ch or {}).get("why") or "")[:300],
               "project": str((ch or {}).get("project") or "")[:80], "steps": [], "summary": ""}
        if lane == "mis2":
            rec["slot"] = "mis2"               # 12-11: the second missions sitting (its own spacing)
        if isinstance(ch, dict) and ch.get("night"):
            rec["night"] = True
        if isinstance(ch, dict) and ch.get("care"):
            rec["care"] = ch["care"]
        _HUNT["ch"] = ""
        if isinstance(ch, dict) and ch.get("channel"):    # 2026-12-11: the hunt's channel - its costs and prospects carry it
            rec["channel"] = _HUNT["ch"] = str(ch["channel"])
        if isinstance(ch, dict) and ch.get("agenda_key"):
            rec["agenda_key"] = str(ch["agenda_key"])[:120]
            if ch.get("agenda_kind"):
                rec["agenda_kind"] = str(ch["agenda_kind"])[:20]
                rec["lane"] = agenda_lane(rec["agenda_kind"], rec.get("agenda_key"))
        try:                                   # 2026-11-27 (owner, option 3): which brain the desk may use this session
            import robot_warm as _RWd
            _low = str(rec.get("care") or "") in ("wall", "memory", "cards") or any(
                k in task.lower()[:80] for k in ("my trading lab", "weekly look back"))
            _RWd._TL.desk_free = bool(_low)
            # 2026-12-18 (owner: "warm leads and very important cases ... we need Kino at its best, avoid switching"): a
            # sitting that can reach people (jobs, his agenda, replies, hunt, friends, market) stays on Claude; only his
            # inward work (lab, look back, wall, memory, cards, team) goes to the offload brains first
            _RWd._TL.desk_people = not _low and str(rec.get("care") or "") not in ("lab", "team", "evolve")
        except Exception:
            pass
        _fx = ""                               # 2026-11-07 (first friend session): the people list sat past the 6000 chars
        try:                                   # 2026-11-29 (KINO V7 procedural learning): his own skills that fit this task
            _sk = __import__("kino_three").skills_for(task + " " + str(rec.get("why") or ""))
            if _sk:
                _fx += "\n\nYOUR OWN SKILLS THAT FIT THIS (you worked them out yourself; use them as you do things): " + " | ".join(
                    x["text"][:240] for x in _sk)
        except Exception:
            pass
        try:                                   # 2026-11-27 (owner): no background previews - a different approach
            import kino_team as _KTh
            if _KTh.previews_paused() and "hunt" in (task + " " + rec["why"]).lower():
                task += ("\n\nMATSY 27/11 - NEW APPROACH: no website previews for cold leads any more (don't brief your designer for "
                         "leads, don't wait for previews). When you write to a business, offer the OTHER services first - the ones "
                         "that fit what they visibly need (their social media, ads, admin, bookings, reviews, a task done for them) - "
                         "with a website only as an add-on. You still build a website the moment someone ASKS for one.")
        except Exception:
            pass
        if "hunt" in rec["why"].lower():      # 2026-11-07 (owner: "all continents, any language"): where this hunt goes
            _nr = 0
            try:                               # 2026-11-07 (review): his desk first - the waiting leads, the openers, the follow-ups
                import kino_sales as KSh
                _dk, _nr = KSh.hunt_desk()
                _fx = "\n\nYOUR DESK (act on this FIRST - these businesses already have their preview built):\n" + _dk
            except Exception:
                pass
            if _nr < 5:                        # a new city only when the desk runs low
                try:
                    import kino_places as KPLh
                    _fx += "\n\n" + KPLh.hunt_line(KPLh.next_place())
                except Exception:
                    pass
            else:
                _fx += "\n\n%d businesses with a built preview are waiting: write to up to 5 of them now - no new city this time." % _nr
        if rec.get("care") == "lab":           # 2026-11-07: his lab board with the task (his mind is cut at 6000 chars)
            try:
                import kino_lab as KLBs
                _fx = "\n\nMY LAB:\n" + KLBs.block()
            except Exception:
                pass
        if rec.get("care") == "cards":
            _fx = "\n\nCARD LEADS:\n" + "\n".join("- %s (%s) emailed %s, preview %s, site %s" % (
                p["name"], p.get("email"), time.strftime("%d/%m", time.gmtime(max(float(x["t"]) for x in p["sent"]))),
                p.get("preview"), p.get("url")) for p in card_leads()[:10])
        if rec.get("care") == "market":        # 2026-11-12 (first market run: "the list of people asking isn't in my brief")
            try:
                import kino_market as KMK
                _fx = "\n\n" + KMK.block()
            except Exception:
                pass
            # 2026-11-20 (owner): no more replies to job-seekers' posts (kino_gigseek) - he writes first only to people asking
            # for something he does; helpers come through the gig sheet and people who ask him
        if rec.get("care") in ("friends", "replies"):   # of his mind each step reads - "nobody to meet in what I received"
            try:
                import kino_friends as KFS
                _fx = "\n\n" + KFS.block()
            except Exception:
                pass
        if not task:
            rec["summary"] = "nothing called him"
            _mut(lambda d: d.setdefault("sessions", []).append(rec))
            _log("%s NOTHING" % person)
            return rec
        if str(rec.get("project") or "").strip().lower() == "my development":
            # 2026-11-28 (KINO V7 P3, owner: "his own curiosity, will and ambitions, not a scheduled instruction"): he chose
            # to work on himself - the session is his lab cycle (kino_evolve, the trusted side; Matsy decides what goes in)
            import kino_evolve as KEv
            rec["care"] = "evolve"
            if KEv.can_start():
                _x = KEv.desk_session(W, task, rec["why"], log=log) or {}      # a paused project first, else a new one
                rec["summary"] = "my development lab, experiment %s: %s" % (_x.get("id"), _x.get("status"))
            else:
                rec["summary"] = "my development: my lab is busy (an experiment runs or waits for Matsy)"
            rec["s"] = int(time.time() - t0)
            _mut(lambda d: d.setdefault("sessions", []).append(rec))
            _log("%s DONE evolve | %s" % (person, rec["summary"]))
            diary("I worked on myself: %s" % rec["summary"])
            return rec
        _log("%s START %s | %s" % (person, task[:150], rec["why"][:100]))
        diary("I sat down at my computer: %s" % task)
        hist = []
        _FULL = {}                             # 2026-12-17: step -> (whole result, where his reading stopped)
        try:                                  # 2026-12-08: what really comes back in this session is what the second look
            __import__("kino_verify").session(hist)      # (kino_verify) reads when a job leaves his hands
        except Exception:
            pass
        # 2026-11-12 (a member chat): at step 25 of 27 the steps that POSTED two replies (steps 8-9) had left hist[-18:] and the
        # task still listed the mission as due -> he posted again, was refused, and told a member "nothing is posted yet".
        # What he did in the world this session stays in front of him to the end; a missions session re-reads the due list.
        done_w = []
        _doing_cids = set()
        try:                                   # 2026-12-07 MONETISATION V2: what a missions session costs is booked to the jobs it
            import robot_warm as _RWj, kino_missions as _KMj      # serves ("job" on each cost line; kino_economy splits it)
            if rec.get("care") == "missions":      # 2026-12-08 (owner review, point 5): one session = one person's jobs
                # 12-12 (owner point 4): the first sitting leaves half of one person's jobs when a second one can run
                if not _KMj.session_open(split=(lane == "mis" and mis_slots() >= 2 and _plan_room_ok())):
                    _no2 = True                # 12-11: no person claimed (all held, or the store failed) - it ends at once
            elif _qmid:                            # 2026-12-09 quick lane: one job, its person, its reservation
                if not _KMj.session_open_for(_qmid):
                    _no2 = True                # 12-11 review: the quick sitting holds no valid claim - it ends at once
            else:
                _KMj.session_close()
            _RWj._TL.job = ",".join(_KMj.session_ids())[:200] if rec.get("care") in ("missions", "quick") else agenda_job(rec) or (
                ("com:" + rec["channel"]) if rec.get("channel") else "") or (
                # 2026-12-10 (watch: Matsy's "#travail check the email" stopped 3 times at step 1 - booked as optional desk work,
                # it hit the engines' line at 60 USD): a direct order from a person is work for people (jobs lane, promise room)
                "asked:%s" % person if (_asked and not care) else "")
            if rec.get("care") == "missions":      # 12-09: the jobs this sitting holds - the quick lane leaves them to it
                try:
                    json.dump({"t": t0, "task": str(task or "")[:200], "pid": os.getpid(), "jobs": _KMj.session_ids()},
                              open(_WIF, "w", encoding="utf-8"))
                except Exception:
                    pass
        except Exception:
            if rec.get("care") in ("missions", "quick"):
                _no2 = True                    # 12-11 review point 2: the claim could not be made or checked - fail closed
        if locals().get("_no2"):
            _log("%s NO CLAIM - the %s sitting holds no person, nothing done" % (person, rec.get("care")))
            return None
        try:                                   # 2026-12-16 (owner: a client's jobs postponed again and again): his own customer
            import robot_warm as _RWh          # hunt keeps the end of each hour for work people wait for - a hunt sitting
            if str(_RWh._TL.job or "").startswith("com:") and not _RWh.bg_room(hunt=True):   # that could not get its calls
                _log("%s HUNT WAITS - this hour's room is kept for people's work; nothing done" % person)   # does not open
                return None
        except Exception:
            pass
        care_set(rec.get("care") or "own")         # 2026-12-08: the session's kind, for the authority gate (code-set)
        _tk, _tk_h, _tk_d, _tk_m, _tk_x = None, 0, 0, None, 0    # 2026-12-08: the session's one conversation, what it has seen
        _LC, _NS = None, STEPS
        try:                                   # 2026-12-09 Executive lifecycle (kino_lifecycle; switch "exec_lifecycle", absent = off)
            import kino_lifecycle as _KLc
            if _KLc.mode() != "off":
                _LC = _KLc.Session(_KLc.mode(), rec.get("care") or "own", W=W, log=log)
                _LC.prepare(task)
                _NS = _LC.cap(STEPS)
        except Exception as _le:
            _log("%s lifecycle could not start: %s" % (person, str(_le)[:150]))
            _LC, _NS = None, STEPS
        if _qmid:                                  # 2026-12-09 quick lane: a few steps, then done or handed back
            _NS = min(_NS, QUICK_STEPS)
        _tm = {}                                   # 12-11 (owner point 6): where a step's time goes - measured, not guessed
        for i in range(_NS):
            _tm_now = time.time()
            if rec["steps"] and _tm.get("a1") and isinstance(rec["steps"][-1].get("ms"), dict):
                rec["steps"][-1]["ms"]["after"] = int((_tm_now - _tm["a1"]) * 1000)
            _tm = {"loop": _tm_now}
            _co = CALL_OFF.pop(lane, None)
            if _co is not None:                    # 12-12: the person who asked called it off
                _log("%s CALLED OFF at step %d: %s" % (person, i + 1, _co))
                rec["summary"] = ("CALLED OFF at step %d (%s) - nothing more was done after that. What had been done before: "
                                  "see the steps. Task was: %s" % (i + 1, _co, str(task)[:300]))
                break
            if i and lane == "on":                 # 12-25 22:20: a HOT request's first letter does not wait behind this sitting
                _hk = yield_for_hot(rec, asked=_asked, quick=bool(_qmid))
                if _hk:
                    _YIELDED.update(t=time.time(), key=_hk)
                    _log("%s YIELD at step %d - a HOT request's letter waits (%s); this sitting stops here, nothing is lost"
                         % (person, i + 1, _hk))
                    rec["summary"] = ("STEPPED ASIDE at step %d for a HOT request's first letter - what was done before: see "
                                      "the steps; the task can be taken up again later: %s" % (i + 1, str(task)[:300]))
                    break
            if i and _fallback():                  # 13/11: Claude's limit hit mid-session - stop, the backup brain does no desk work
                _log("%s PAUSED at step %d - backup brain (Claude limit)" % (person, i + 1))
                break
            _task = task
            if rec.get("care") == "missions" and "MISSIONS DUE NOW:" in task:
                try:
                    import kino_missions as KMr
                    _rn = KMr.sit_renew()
                except Exception:
                    _rn = False
                if not _rn:                        # 12-11: the hold on this sitting's person lasts while it works; LOST -> stop
                    _log("%s STOP at step %d - this sitting's hold on its person was lost or could not be renewed" % (person, i + 1))
                    break
                try:
                    _task = task.split("MISSIONS DUE NOW:")[0] + "MISSIONS DUE NOW (re-read this step):\n" + (
                        KMr.block() or "none left - every mission is handled for now")
                except Exception:
                    pass
            elif _qmid and "THE JOB NOW:" in task:     # 2026-12-09 quick lane: the one job as it stands now, every step
                try:
                    import kino_missions as KMr
                    _qrn = KMr.quick_renew(_qmid)  # 12-11 (concurrency audit): the hold lasts while the sitting works
                except Exception:
                    _qrn = False
                if not _qrn:                       # 12-11 review point 2: lost -> stop now, same rule as the missions lane
                    _log("%s STOP at step %d - the quick sitting's hold was lost or could not be renewed" % (person, i + 1))
                    break
                try:
                    import kino_missions as KMr
                    _task = task.split("THE JOB NOW:")[0] + "THE JOB NOW (re-read this step):\n" + (
                        KMr.block(only=_qmid) or "it is no longer open (closed, or given back) - finish with done")
                except Exception:
                    pass
            _mindw = mind[:6000]
            try:                               # 2026-12-08 privacy round 3: a session for one person does not carry, in what is
                import kino_missions as _KMo, kino_own as _KOw      # on his mind, a line with another person's sure mark
                _so = getattr(_KMo._SES, "owner", None)
                if _so:
                    _mindw, _ = _KOw.screen(_mindw, _so, "work", likely=False)
            except Exception:
                pass
            ctx = "WHAT YOU DECIDED TO DO: %s\n\nWHAT IS ON YOUR MIND:\n%s\n\n%sTHIS SESSION SO FAR:\n%s\n\nStep %d of at most %d. JSON only." % (
                _task + _fx, _mindw,
                ("ALREADY DONE IN THE WORLD THIS SESSION (do not do these again):\n%s\n\n" % "\n".join(done_w[-20:])) if done_w else "",
                "\n".join(hist[-18:])[-12000:] or "(nothing yet)", i + 1, _NS)
            _lcs, _lcu = None, None
            if _LC is not None:
                try:
                    _lcs, _lcu = _LC.ctx(i, _NS, SYSTEM, task, _fx, _mindw, done_w, hist)
                except Exception:
                    _lcs, _lcu = None, None
            try:                                   # 2026-12-08 (intelligence audit: a step carries ~21,500 tokens and nobody knew
                with open(os.path.join(HERE, "kino_work_ctx.jsonl"), "a", encoding="utf-8") as _cf:   # of what): sizes only, no text
                    _cf.write(json.dumps({"t": round(time.time()), "care": rec.get("care") or "", "step": i + 1, "system": len(SYSTEM),
                                          "task": len(_task), "fx": len(_fx), "mind": min(len(mind), 6000),
                                          "done": sum(len(x) + 1 for x in done_w[-20:]), "hist": len("\n".join(hist[-18:])[-12000:]),
                                          "ctx": len(ctx), **({"lc": _LC.mode, "lc_system": len(_lcs), "lc_user": len(_lcu)}
                                                              if _lcu is not None else {})}) + "\n")
            except Exception:
                pass
            _new = None
            try:                                   # 2026-12-08: one conversation for the session while Claude carries the desk
                _mb = _task.split("MISSIONS DUE NOW (re-read this step):\n")[-1] if "MISSIONS DUE NOW (re-read this step):" in _task else (
                    _task.split("THE JOB NOW (re-read this step):\n")[-1] if "THE JOB NOW (re-read this step):" in _task else None)
                if _tk_x < 2 and getattr(W, "work_talk_on", lambda: False)() and W.desk_resting():
                    if _tk is None or not _tk.alive():
                        if _tk is not None:
                            _tk.close()
                            _tk_x += 0 if _tk.turns >= 3 else 1      # it keeps dying young: this session asks the ordinary way
                        _tk, _tk_h, _tk_d, _tk_m = W.Talk(SYSTEM, "sonnet"), len(hist), len(done_w), _mb
                    elif _tk.turns:
                        _new = "%s%s%sStep %d of at most %d. JSON only." % (
                            ("WHAT HAPPENED SINCE YOUR LAST STEP:\n%s\n\n" % "\n".join(hist[_tk_h:])[-12000:]) if hist[_tk_h:] else "",
                            ("ALSO DONE IN THE WORLD NOW (do not do these again):\n%s\n\n" % "\n".join(done_w[_tk_d:])) if done_w[_tk_d:] else "",
                            ("MISSIONS DUE NOW (re-read this step):\n%s\n\n" % _mb) if (_mb is not None and _mb != _tk_m) else "",
                            i + 1, STEPS)
                        _tk_m = _mb if _mb is not None else _tk_m
                else:
                    if _tk is not None:
                        _tk.close()
                    _tk = None
            except Exception:
                _tk = None
            _t_step = time.time()                  # 12-10: only a ceiling refusal from THIS step counts
            _n0 = _tk.turns if _tk is not None else 0
            if _lcu is not None and _LC.mode == "on":      # the stable frame as system part (cached), the moving part as user
                j = _step(W, _lcu, log, None, None, system=_lcs, xml=True)
            else:                                  # (12-09 quick lane: an '<invoke ...>' answer is read, not lost as empty)
                j = _step(W, ctx, log, _tk, _new, xml=bool(_qmid))
            _tm["think"] = time.time()
            _tm["t0"] = _t_step
            if _tk is not None and _tk.turns > _n0:
                _tk_h, _tk_d = len(hist), len(done_w)
            if not isinstance(j, dict) or not j.get("action"):
                # 2026-11-01 (first research session): one empty answer after a long page ended the whole session at step 6 -
                # once more, with a shorter memory of the session (the last results, cut)
                short = "\n".join(h_[:700] for h_ in hist[-5:])
                ctx = "WHAT YOU DECIDED TO DO: %s\n\nTHIS SESSION SO FAR (the last steps, shortened):\n%s\n\nStep %d of at most %d. ONE JSON object only." % (
                    task, short or "(nothing yet)", i + 1, _NS)
                j = _step(W, ctx, log, xml=(_LC is not None and _LC.mode == "on") or bool(_qmid))
                if not isinstance(j, dict) or not j.get("action"):
                    try:                           # 12-10 (watch): the ceiling refused the call - say so, or he guesses ("restarts")
                        import robot_warm as RWs
                        _sk = getattr(RWs._TL, "last_skip", None)
                    except Exception:
                        _sk = None
                    if _sk and _sk[0] >= _t_step:
                        _log("%s STOP no room at step %d: %s" % (person, i + 1, _sk[1]))
                        rec["summary"] = ("NOT STARTED - no work room right now (%s). Nothing ran; it is not a crash or a restart. "
                                          "It can run when room frees up: %s" % (_sk[1], task))
                        if i == 0 and str(task).startswith("PROMOTEDBY.AI"):   # 12-25: nothing ran - give its 12 h slot back
                            try:
                                import kino_promotedby as KPr
                                KPr.desk_refund()
                            except Exception:
                                pass
                        break
                    _log("%s STOP empty answer at step %d" % (person, i + 1))
                    break
            a = str(j["action"]).lower()
            if _fallback() and a != "done":       # 14/11 (watch): the limit hit DURING a step - Ollama wrote it and an odd
                _log("%s PAUSED - step %d written by the backup brain, not done: %s" % (person, i + 1, a))   # post went out to elarigent
                break
            if a == "done":
                rec["summary"] = str(j.get("text") or "")[:600]
                break
            _fo, _qg = "", ""
            if _qmid:                          # 2026-12-09 quick lane: this one job only; progress words wait for the finish
                j, _qg = quick_guard(j, _qmid)
            try:                               # 2026-12-08: a step that names another person's job is not run (by code)
                import kino_missions as _KMf   # 12-11 isolation audit: checked BEFORE the live line; "mission"/"for"/"mid" (and
                _ks = ["mission", "for", "mid"] + (["id"] if a in _MISSION_ID_ACTIONS else [])   # "id" on job actions) must
                _fo = next((str(j.get(k)) for k in _ks if j.get(k) and _KMf.foreign_strict(j.get(k))), "")   # be a held job;
                if not _fo:                    # other "id"s (a post, a bounty) keep the old check
                    _fo = str(j.get("id")) if (a not in _MISSION_ID_ACTIONS and j.get("id") and _KMf.foreign(j.get("id"))) else ""
                if _fo:
                    _fo = "%s is %s" % (_fo, _KMf.foreign_strict(_fo) or "not this session's job")
            except Exception:
                _fo = "this step could not be checked against the sitting's person"    # closed, never open, on an error
            if rec.get("care") in ("missions", "quick") and j.get("doing") and not _fo and not _qg:      # 2026-11-12: the person's live line
                try:
                    import kino_missions as KMd
                    _mm = KMd.get(_qmid) if _qmid else KMd.get(str(j.get("for") or j.get("id") or "").strip())
                    if _mm is None and not _qmid:
                        _dm = KMd.due()
                        _mm = _dm[0] if len(_dm) == 1 else None
                    if _mm is not None:
                        doing_set(_mm["cid"], _mm["id"], a, j.get("doing"), i + 1)
                        _doing_cids.add(_mm["cid"])
                except Exception:
                    pass
            _tm["a0"] = time.time()
            if a == "more" and not _qg and not _fo:     # 2026-12-17 (owner: Battle.training passed on a brief he read 1 500 of
                try:                                    # 4 588 characters of - the no-followers bot bounty was in the cut part)
                    _ms = int(j.get("step") or 0)
                    _full, _at = _FULL.get(_ms, ("", 0))
                    _st = int(j.get("start") or _at)
                    seen = _full[_st:_st + 4000] if _full else "no kept result for step %s" % _ms
                    if _full:
                        _FULL[_ms] = (_full, _st + 4000)
                        seen = "step %d, characters %d-%d of %d:\n%s" % (_ms, _st, min(len(_full), _st + 4000), len(_full), seen)
                except Exception as e:
                    seen = "more: %s" % str(e)[:120]
            else:
                seen = _qg if _qg else ("not done: %s" % _fo) if _fo else _act(j, person, W)
            _tm["a1"] = time.time()
            try:                               # 2026-12-08 privacy round 3, at the tool itself: whatever an action brought back
                import kino_missions as _KMt, kino_own as _KOt      # (a file, a command's output, a page), the lines that carry
                _to = getattr(_KMt._SES, "owner", None)             # another person's sure mark do not enter this person's session
                if _to and isinstance(seen, str):
                    seen, _tn = _KOt.screen(seen, _to, "tool " + str(j.get("action") or ""), likely=False)
                    if _tn:
                        seen += "\n[%d line(s) left out: they hold another person's matter, not this job's]" % _tn
            except Exception:
                pass
            _vn = _visual_note(a, j, seen)
            if _vn and isinstance(seen, str):
                seen += "\n\n" + _vn
            st = {"thought": str(j.get("thought") or "")[:200], "action": a,
                  "detail": str(j.get("cmd") or j.get("path") or j.get("q") or j.get("url") or j.get("text") or j.get("to") or j.get("what") or "")[:300],
                  "seen": seen[:400]}
            try:
                st["ms"] = {"pre": int((_tm["t0"] - _tm["loop"]) * 1000), "think": int((_tm["think"] - _tm["t0"]) * 1000),
                            "gate": int((_tm["a0"] - _tm["think"]) * 1000), "act": int((_tm["a1"] - _tm["a0"]) * 1000)}
            except Exception:
                pass
            rec["steps"].append(st)
            _lp = loop_seen(rec["steps"])
            if _lp:                            # 2026-12-09 (owner #2: "detect repeated failures and loops early")
                _log("%s LOOP STOP at step %d: %s" % (person, i + 1, _lp))
                rec["loop"] = _lp
                rec["summary"] = "stopped early - %s (the work is kept; the next session starts from what is done)" % _lp
                try:
                    io.open(os.path.join(HERE, "kino_loops.log"), "a", encoding="utf-8").write("%s %s %s\n" % (
                        time.strftime("%m-%d %H:%M:%S", time.gmtime()), str(rec.get("care") or "own"), _lp))
                except Exception:
                    pass
                break
            _dw0 = len(done_w)
            _keep = 5000 if a in ("see", "touch", "hear", "video", "deploy", "qa", "more", "promo_brief") else 1500   # senses kept whole
            _sv = str(seen)
            if len(_sv) > _keep:                # 12-17: a cut result says so, and the rest stays readable (action "more")
                _FULL[i + 1] = (_sv, _keep)
                _sv = _sv[:_keep] + "\n  [... %d more characters of this result unread - action more, step %d]" % (len(_sv) - _keep, i + 1)
            hist.append("- %s | %s %s\n  -> %s" % (st["thought"], a, st["detail"][:200], _sv))
            if a in ("toot", "skeet", "xpost", "post", "publish", "email", "mission", "outreach", "social_post", "social_reply",
                     "help_task", "help_ask", "help_pay", "invoice", "card", "telegram", "notify", "deploy", "site", "domain_buy"):
                done_w.append("- step %d %s %s -> %s" % (i + 1, a, str(j.get("id") or j.get("url") or j.get("to") or "")[:90],
                                                     str(seen)[:160].replace("\n", " ")))
                if rec.get("care") == "market" and a in ("skeet", "toot", "xpost", "social_post", "post") and "posted" in str(seen).lower()[:80]:
                    try:
                        import kino_market as KMK
                        KMK.note("answer" if j.get("url") and a in ("skeet", "toot") else "post",
                                 {"skeet": "bluesky", "toot": "mastodon", "xpost": "twitter", "post": "blog"}.get(a, "zernio"),
                                 str(j.get("text") or j.get("content") or "")[:150])
                    except Exception:
                        pass
            if _LC is not None:                # 2026-12-09 lifecycle Correct: not moving -> change of approach, then stop
                try:
                    _lv = _LC.after_step(i, j, a, seen, world=len(done_w) > _dw0)
                except Exception:
                    _lv = ""
                if _lv == "stop":
                    rec["loop"] = "not moving after a change of approach: " + _LC.prog.last
                    rec["summary"] = "stopped early - %s (the work is kept; the next session starts from what is done)" % rec["loop"]
                    _log("%s LIFECYCLE STOP at step %d: %s" % (person, i + 1, _LC.prog.last))
                    break
        try:
            __import__("kino_verify").session(None)
        except Exception:
            pass
        if _LC is not None:
            try:
                _LC.end(rec)
            except Exception:
                pass
        if _doing_cids:
            doing_end(_doing_cids)
        try:
            if _BR.get("b"):
                _BR.pop("b").close()
        except Exception:
            pass
        if not rec["summary"]:
            rec["summary"] = "stopped after %d steps: %s" % (len(rec["steps"]), task)
        diary("Done: %s" % rec["summary"])
        rec["s"] = round(time.time() - t0)

        if rec.get("care") == "missions":
            # 2026-11-13 (watch: 56 missions sessions in 2 h): a due mission the session did not touch stayed due, and the
            # lane started again 90 s later, all day. What was due and still is waits an hour now.
            try:
                import kino_missions as KMe
                _now = time.time()
                # 2026-12-08: one session = one person's jobs, so only THAT person's untouched jobs wait; before, another
                # person's due job (never shown to this session) was pushed an hour too - a card stuck on "received"
                _sown = getattr(KMe._SES, "owner", None)
                _qon = KMe.quick_on()              # (read before the lock) 12-09: a job the quick lane holds is not pushed

                # 12-11 (owner scheduler review): the blanket hour is gone - a job that moved stays ready, one that did
                # not gets its own growing backoff (kino_missions.after_sitting, decided from the job's evidence)
                rec["sched"] = KMe.after_sitting(_sown, t0, _now, JOBS, _qon)
            except Exception:
                pass
        if _qmid:
            # 2026-12-09 quick lane: closed done (update's destination check + second look passed) -> finished; anything
            # else -> back to the missions lane, due now, with what this sitting did - never called done
            try:
                import kino_missions as KMq
                rec["quick"] = {"mid": _qmid, "end": KMq.quick_end(_qmid, rec["steps"], why=rec.get("loop") or "")}
                _qend = True
                _log("%s QUICK %s %s" % (person, _qmid, rec["quick"]["end"]))
            except Exception:
                pass

        try:                                   # 2026-12-08 privacy round 3: whose work this session was, written on its record
            import kino_missions as _KMs, kino_own as _KOs
            _KOs.stamp_marks(rec, "work", src=getattr(_KMs._SES, "owner", None) if rec.get("care") in ("missions", "quick") else None)
        except Exception:
            rec["src"] = "?"

        _tst = ""
        try:                                   # 2026-12-16 (owner pt 2: separate testing from genuine work): a sitting for a
            import kino_missions as _KMt, kino_state as _KSt   # test account is counted apart
            _uids = [(_KMt.get(x) or {}).get("uid") for x in (getattr(_KMt._SES, "jobs", None) or ())]
            if rec.get("care") in ("missions", "quick") and _uids and all(_KSt.is_test_uid(u) for u in _uids if u):
                _tst = ":test"
        except Exception:
            pass

        def f(d):
            d.setdefault("sessions", []).append(rec)
            try:                               # 2026-12-15 (First Cash audit): the day's count by care survives the trim below
                _dc = d.setdefault("day_count", {}).setdefault(rec.get("day") or "?", {})   # (the trial report read the
                _ck = "%s/%s" % (rec.get("care") or "free", "ran" if rec.get("steps") else (
                    "noroom" if str(rec.get("summary") or "").startswith("NOT STARTED") else "empty")) + _tst   # 12-16: refused != empty   # last-60 buffer)
                _dc[_ck] = _dc.get(_ck, 0) + 1
                for _k in sorted(d["day_count"])[:-30]:
                    del d["day_count"][_k]
            except Exception:
                pass
            # 2026-11-13 (watch): 56 missions sessions pushed every friend and market session out of the last 60 - his
            # routine thought he had not seen a friend for 999 h. The missions lane keeps its own 20, the rest 60.
            _ms = [s for s in d["sessions"] if s.get("care") == "missions"][-20:]
            _qs = [s for s in d["sessions"] if s.get("care") == "quick"][-20:]      # 12-09: the quick lane keeps its own 20
            _ot = [s for s in d["sessions"] if s.get("care") not in ("missions", "quick")][-60:]
            d["sessions"] = sorted(_ms + _qs + _ot, key=lambda s: float(s.get("t") or 0))
            if rec["project"]:
                P = d.setdefault("projects", [])
                p = next((x for x in P if x["name"].lower() == rec["project"].lower()), None)
                if not p:
                    p = {"name": rec["project"], "since": time.time(), "why": rec["why"]}
                    P.append(p)
                p.update(status="active", last=time.time(), next=rec["summary"][:300])
        _mut(f)
        _log("%s DONE %d steps %ds | %s" % (person, len(rec["steps"]), rec["s"], rec["summary"][:200]))
        try:                                       # 12-18: the people this sitting held are free again
            __import__("kino_mail").person_release(getattr(_LASTQ, "sit", ""))
        except Exception:
            pass
        try:                                       # 2026-12-09 (owner: "recalculate as work progresses"): the jobs this
            if rec.get("care") in ("missions", "quick"):      # sitting served count its steps; their plan and room are re-estimated
                import kino_missions as _KMp
                _pids = [x for x in str(getattr(__import__("robot_warm")._TL, "job", "") or "").split(",") if x]
                threading.Thread(target=_KMp.progress, args=(_pids, len(rec["steps"])), daemon=True).start()
        except Exception:
            pass
        try:                                       # 2026-11-22: a round with people = what was waiting has been read
            if str(rec.get("care") or "") == "replies":
                def _rc(dd, ran=bool(rec.get("steps"))):
                    k = dd.pop("rep_claim", None) or []
                    if ran:
                        dd["rep_seen"] = ((dd.get("rep_seen") or []) + k)[-500:]
                _mut(_rc)
            # 12-18 (email-client test): a sitting the ceiling refused before its first step read nothing - marking the
            # waiting people "seen" then dropped a new client's letter for good. Only a sitting that really ran marks them.
            if rec.get("steps") and (str(rec.get("care") or "") == "friends" or "people" in str(rec.get("do") or rec.get("task") or "")[:60].lower()):
                import kino_online as KONs
                KONs.mark_seen(time.time() - float(rec.get("s") or 0))
        except Exception:
            pass
        try:                                       # doing something of his own meets his needs
            import kino_psyche as KPS

            def g(d):
                P = KPS._p(d, person)
                for k, v in (("autonomy", 0.35), ("competence", 0.2 if rec["steps"] else 0), ("curiosity", 0.15)):
                    P["needs"][k] = round(max(0.0, P["needs"][k] - v), 3)
            KPS._mut(g)
        except Exception:
            pass
        try:                                       # and it is something he may want to tell
            import kino_urge as KU
            KU.add(person, "YOUR WORK - you just spent time at your own computer: %s" % rec["summary"][:400])
        except Exception:
            pass
        return rec
    finally:
        _BUSY[lane] = False
        if (locals().get("rec") or {}).get("care") in ("missions", "quick"):   # 12-11 (scheduler step 6): the person this sitting held is free at once
            try:
                __import__("kino_missions").sit_release()
            except Exception:
                pass
        if _qmid and not _qend:                # 12-09 quick lane: a sitting that broke off never keeps its job held
            try:
                __import__("kino_missions").quick_end(_qmid, [], why="the sitting broke off")
            except Exception:
                pass
        try:
            if _tk is not None:
                _tk.close()
        except Exception:
            pass
        _ls.drop()
        try:
            import robot_warm as _RWj
            _RWj._TL.job = ""
        except Exception:
            pass
        try:
            os.remove(_WIF)
        except Exception:
            pass
        try:
            if _BR.get("b"):
                _BR.pop("b").close()
        except Exception:
            pass


def block(lang="fr", sessions=True):
    """what he did at his computer lately, for what he reads (sessions=False: kino_myday tells his day instead, 20/11)"""
    d = _load()
    en = lang == "en"
    S = [s for s in d.get("sessions") or [] if time.time() - s["t"] < 2 * 86400 and s.get("steps")][-3:] if sessions else []
    P = [p for p in d.get("projects") or [] if p.get("status") == "active"][-4:]
    L = []
    if S:
        L.append(("At your own computer lately (your world C:\\KinoWorld): " if en else "À ton ordinateur ces derniers temps (ton monde C:\\KinoWorld) : ") +
                 " | ".join("%s - %s" % (time.strftime("%d/%m %H:%M", time.gmtime(s["t"])), s["summary"][:200]) for s in S))
    if P:
        L.append(("Your projects: " if en else "Tes projets : ") + " | ".join("%s (next: %s)" % (p["name"], (p.get("next") or "")[:120]) for p in P))
    try:                                       # 2026-11-06 (owner: "he must remember how he started, where he is, where he is heading")
        import kino_story as KSTB
        _st = KSTB.short(fr=not en)
        if _st:
            L.append(_st)
    except Exception:
        pass
    try:                                       # 2026-11-06 (watch): "I sent one [Lyon barber] a free page" - it was Atlas, Cape Town
        import kino_sales as KSR
        L.append(KSR.record_line())
    except Exception:
        pass
    try:                                       # 2026-11-07 (owner: "he doesn't seem aware of his lab"): his chat half knows it too
        import kino_lab as KLW
        _d = KLW._load()
        _I = _d.get("ideas") or []
        _last = _I[-1] if _I else None
        L.append(("YOUR TRADING LAB (your own project, Matsy 07/11: trading is your second way to earn a living - you work on it "
                  "every 2 hours, day and night, until a strategy is positive EVERY month on months you never saw; then paper "
                  "trading, then a small pot from Matsy): %s%s" if en else
                  "TON LABO DE TRADING (ton propre projet, Matsy 07/11 : le trading est ta deuxième façon de gagner ta vie - tu y "
                  "travailles toutes les 2 heures, jour et nuit, jusqu'à une stratégie positive CHAQUE mois sur des mois jamais vus ; "
                  "puis sur papier, puis une petite somme de Matsy) : %s%s") % (
            KLW.week_line(),
            ("; last idea: %s [%s]" if en else "; dernière idée : %s [%s]") % (_last["name"], _last["stage"]) if _last else ""))
    except Exception:
        pass
    try:                                       # 2026-11-07: his friendships online, in the chat half too
        import kino_friends as KFW
        L.append(("YOUR PEOPLE ONLINE (Bluesky, Mastodon): " if en else "TES CONTACTS EN LIGNE (Bluesky, Mastodon) : ") + KFW.week_line())
    except Exception:
        pass
    try:                                       # 2026-11-01: his own money (half of what he earns; his life is paid from it)
        import kino_wallet as KWL
        L.append(KWL.line(en))
    except Exception:
        pass
    # 2026-11-01 (watch): in chat he told the owner "I can only read pages, I can't fill anything in" an hour after filling the
    # whole Bluesky form at his computer - the chat half did not know what the other half can do, nor what he had asked.
    L.append("At your computer you really can: run programs, write files, search and read the web, drive a real browser that "
             "types, clicks and signs you up on sites (another mind checks before anything is sent), post on your blog and your "
             "GitHub on your own, send mail. From this chat you start it with #travail <what to do> - it runs in the background "
             "and you tell him when it is done." if en else
             "À ton ordinateur tu peux vraiment : lancer des programmes, écrire des fichiers, chercher et lire sur le web, piloter "
             "un vrai navigateur qui tape, clique et t'inscrit sur des sites (une autre IA relit avant tout envoi), publier seul "
             "sur ton blog et ton GitHub, envoyer des mails. Depuis cette conversation tu le lances avec #travail <ce qu'il faut "
             "faire> - ça tourne en arrière-plan et tu lui dis quand c'est fait.")
    try:
        import kino_hands as KH
        Q = [r for r in KH.requests("waiting") if r.get("kind") in ("admin", "ask", "proposal")][-3:]
        if Q:
            L.append(("What you asked him and he has not answered yet: " if en else "Ce que tu lui as demandé et qu'il n'a pas encore tranché : ") +
                     " | ".join("%s (%s)" % (r.get("what"), str(r.get("why") or "")[:160]) for r in Q) +
                     (" - if he answers here, start #travail with his answer." if en else " - s'il répond ici, lance #travail avec sa réponse."))
    except Exception:
        pass
    return "\n".join(L)
