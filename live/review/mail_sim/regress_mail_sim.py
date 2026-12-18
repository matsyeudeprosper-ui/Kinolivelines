"""Mail sim regression (2026-12-18): one check per finding of TRANSCRIPT.md (F1-F19) - the code fixes still hold.

Synthetic data only (fictional sink.kinotest people). Every store a module writes is pointed at a tempfile.mkdtemp();
every cross-process lock (_LK ...) is replaced by a thread lock; robot_warm / kino_spend_guard / kino_online and a few
helper modules are fakes - no model, no network, no email, no live store, no live lock. time.time is never patched.
Run:  python -X utf8 regress_mail_sim.py      (exit 1 on any FAIL)
"""
import calendar, contextlib, inspect, json, os, shutil, sys, tempfile, threading, time, traceback, types

ROBOTS = r"C:/Projects/KinoliveLines/live/robots"
LIVE = os.path.dirname(ROBOTS)
sys.path.insert(0, ROBOTS)
TMP = tempfile.mkdtemp(prefix="mailsim_regress_")
T = lambda n: os.path.join(TMP, n)


# ---------------------------------------------------------------- fakes installed BEFORE any Kino import
class _NoModel(Exception):
    pass


def _no_model(*a, **k):
    raise _NoModel("a model call was attempted in a unit test")


RW = types.ModuleType("robot_warm")                 # no model can ever be called from here
RW.ask_json = RW.ask_text = RW.ask = _no_model
RW.in_fallback = lambda: False
RW._TL = threading.local()
sys.modules["robot_warm"] = RW

SG = types.ModuleType("kino_spend_guard")           # the spend guard's live state is never read nor taken
SG.SHUT = {"jobs": False, "desk": False}
SG.closed = lambda ln: SG.SHUT.get(ln, False)
SG.work_room = lambda: {"steps": 50}
sys.modules["kino_spend_guard"] = SG

KO = types.ModuleType("kino_online")                # the live kino_online.json is never read
KO.PENDING = []
KO.pending = lambda max_age_h=72: list(KO.PENDING)
KO._load = lambda: {"people": {}, "pending": list(KO.PENDING)}
KO.MARKED = []
KO.mark_seen = lambda t=None: KO.MARKED.append(t)
sys.modules["kino_online"] = KO

import kino_state as KS
import kino_register as R
import kino_sales as S
import kino_work as KW
import kino_agenda as KA
import kino_mail as KM
import kino_browser as KB
import kino_web as KWB
import kino_whop as KWH
import kino_income as KI
import kino_post as KP
import robot_interview as RI

# ---------------------------------------------------------------- every store / log -> temp, every lock -> thread lock
R.DEALS, R.PAYOUTS = T("deals.json"), T("payouts.json")          # not "kino_deals.json": no kino_trial stamp
R._LK, R._PAYLK, R._POLK = threading.RLock(), threading.RLock(), threading.RLock()
R.JUDGE = lambda kind, words, terms: True                        # meaning is a model's - here a fixed verdict
S.STORE, S.OPTOUT, S.LOG, S.FOOTER_TR = T("prospects.json"), T("optout.json"), T("sales.log"), T("footer_tr.json")
S._LK = threading.RLock()
KW.STORE, KW.LOG, KW.DOING = T("work.json"), T("work.log"), T("doing.json")
KW._LK = threading.RLock()
KM.STORE, KM.LOG = T("mail.json"), T("mail.log")
KM._LK = threading.RLock()
if hasattr(KM, "VSTORE"):
    KM.VSTORE = T("mail_v.json")
if hasattr(KM, "_VLK"):
    KM._VLK = threading.RLock()
KWB.LOG = T("web.log")
KB.LOG, KB.PERMITS = T("browser.log"), T("permits.json")
KI.STORE, KI.LOG = T("income.json"), T("income.log")
KP.STORE = T("posts.json")
KA.DATES = T("agenda_dates.json")
KWH.LOG, KWH.INBOX = T("whop.log"), T("whop_inbox.jsonl")
KWH._LK = threading.RLock()
if hasattr(KWH, "_CKLK"):
    KWH._CKLK = threading.RLock()


@contextlib.contextmanager
def patch(obj, **kw):
    old = {k: getattr(obj, k) for k in kw}
    for k, v in kw.items():
        setattr(obj, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            setattr(obj, k, v)


@contextlib.contextmanager
def mods(**fake):
    old = {k: sys.modules.get(k) for k in fake}
    sys.modules.update(fake)
    try:
        yield
    finally:
        for k, v in old.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


def fake(name, **attrs):
    m = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(m, k, v)
    return m


def wj(p, d):
    json.dump(d, open(p, "w", encoding="utf-8"))


def deals(*L):
    wj(R.DEALS, {"deals": [dict(x) for x in L]})


def prospects(*L):
    wj(S.STORE, {"items": [dict(x) for x in L]})


class Fail(Exception):
    pass


def ok(cond, why):
    if not cond:
        raise Fail(why)


RESULTS = []


def check(n, fn):
    try:
        r = fn()
        if isinstance(r, tuple) and r[0] == "SKIP":
            RESULTS.append((n, "SKIP", r[1]))
        else:
            RESULTS.append((n, "PASS", r or "ok"))
    except Fail as e:
        RESULTS.append((n, "FAIL", str(e)))
    except Exception as e:
        RESULTS.append((n, "FAIL", "crashed: %s: %s | %s" % (type(e).__name__, str(e)[:160],
                                                             traceback.format_exc().strip().splitlines()[-3][:160])))
    print("F%d %s %s" % RESULTS[-1], flush=True)


NIGHT = calendar.timegm((2026, 12, 18, 2, 0, 0))     # gmtime(now+3600) = 03h -> his night
DAY = calendar.timegm((2026, 12, 18, 11, 0, 0))
CLIENT = "aroha@sink.kinotest"                        # a sandbox address (fictional catalogue person)


def _row(kind, key, act=True, what="x", sig="s"):
    return {"kind": kind, "what": what, "why": "w", "next": "n", "t": DAY, "act": act, "key": key, "sig": sig}


# ======================================================================================================== checks
def f1():
    """a new client's letter is never lost: letter row, jobs lane at any hour, a refused sitting marks no one read"""
    ok(KA.RANK.get("letter") == 0, "kino_agenda.RANK has no top 'letter' kind")
    ok(KW.AGENDA_RETRY_H.get("letter") == 1 and "letter" in KW.AGENDA_PRO and KW.agenda_lane("letter") == "jobs",
       "'letter' is not a professional jobs-lane agenda kind")
    # the agenda turns a waiting email into its own 'letter' row (a social reply stays out)
    KO.PENDING = [{"where": "email", "who": CLIENT, "t": DAY - 600, "text": "We need help with our plans page"},
                  {"where": "bluesky", "who": "someone.bsky", "t": DAY - 300, "text": "nice post"}]
    fakes = dict(kino_commit=fake("kino_commit", book=lambda now=None: [], BLIND={}, open_for=lambda *a, **k: []),
                 kino_missions=fake("kino_missions", _load=lambda: {"missions": []}),
                 kino_bounty=fake("kino_bounty", agenda=lambda: []),
                 kino_strategy=fake("kino_strategy", agenda_rows=lambda now=None: []))
    deals()
    try:
        with mods(**fakes), patch(KA, _turns=lambda: {}), patch(R, warm=lambda n=10, now=None: [], money_due=lambda now=None: []), \
                patch(KI, _j=lambda: {"opps": {}}, owner_leads=lambda n=5: [], act_items=lambda now=None: []):
            rows, blind = KA.items(DAY)
    finally:
        KO.PENDING = []
    lt = [r for r in rows if r["kind"] == "letter"]
    ok(len(lt) == 1 and lt[0]["key"] == "c:" + CLIENT and lt[0]["act"] is True and lt[0]["sig"] == "letter:%d" % (DAY - 600),
       "no single acting 'letter' row for the waiting email (rows %s, blind %s)" % ([(r["kind"], r["key"]) for r in rows], blind))
    ok(not any("letters waiting" in b for b in blind), "letters source blind: %s" % blind)
    # the pick: at night with the desk share closed, the letter still goes - on the jobs lane; the follow-up waits
    SG.SHUT = {"jobs": False, "desk": True}
    try:
        with patch(KM, thread_with=lambda *a, **k: ""), patch(R, state_for=lambda a: ""):
            KW._AGC.update(t=NIGHT, rows=[_row("follow", "c:other@sink.kinotest"), _row("strategy", "strat:1"),
                                          _row("letter", "c:" + CLIENT)])
            nt = KW.agenda_pick(NIGHT, {})
            KW._AGC.update(t=DAY, rows=[_row("strategy", "strat:1"), _row("letter", "c:" + CLIENT)])
            nd = KW.agenda_pick(DAY, {})
    finally:
        SG.SHUT = {"jobs": False, "desk": False}
        KW._AGC.update(t=0.0, rows=[])
    ok(nt and nt["agenda_kind"] == "letter" and nt["lane"] == "jobs", "night pick with desk closed is not the letter: %s" % (nt and nt.get("agenda_kind")))
    ok(nd and nd["agenda_kind"] == "letter", "day pick with desk closed did not skip the desk-lane item for the letter")
    ok(KW.agenda_job(nt) == "agenda:letter:c:" + CLIENT, "agenda_job tag wrong: %r" % KW.agenda_job(nt))
    src = inspect.getsource(KW.session)
    ok('rec.get("steps") and (str(rec.get("care") or "") == "friends"' in src,
       "session end marks people seen without checking that the sitting ran a step")
    return "letter row + jobs lane at night with desk closed + mark_seen only after a real step"


def f2():
    """an email agenda item carries the whole exchange"""
    th = "THE LAST MESSAGE: THEY WROTE on 18/12 11:01 - can you fix the plans page\n\n[1] them: can you fix..."
    got = {}

    def tw(addr, n=6, chars=2500):
        got.update(addr=addr, n=n)
        return th
    with patch(KM, thread_with=tw), patch(R, state_for=lambda a: ""):
        KW._AGC.update(t=DAY, rows=[_row("customer", "c:" + CLIENT)])
        try:
            nt = KW.agenda_pick(DAY, {})
        finally:
            KW._AGC.update(t=0.0, rows=[])
    ok(nt and "THE LETTERS WITH THEM" in nt["do"] and th in nt["do"], "the thread is not in the agenda task")
    ok(got.get("addr") == CLIENT, "thread_with asked for %r" % got.get("addr"))
    return "thread_with(%s) inlined under THE LETTERS WITH THEM" % got.get("addr")


def f3():
    """a '-0000' Date header is UTC, not the server's local time"""
    x = {"date": "Fri, 18 Dec 2026 11:01:00 -0000", "file": "x"}
    w = KM._when(x)
    exp = calendar.timegm((2026, 12, 18, 11, 1, 0))
    ok(abs(w - exp) < 1, "-0000 read as %s, expected %s (off by %+.0f s)" % (w, exp, w - exp))
    ok(abs(KM._when({"date": "Fri, 18 Dec 2026 11:01:00 +1300", "file": "x"}) - (exp - 13 * 3600)) < 1, "+1300 offset broken")
    return "-0000 = UTC (and +1300 still offset)"


def f4():
    """replies lane: no emails, never starts with the desk closed, marks handled only after a real run"""
    now = time.time()
    KO.PENDING = [{"where": "email", "who": CLIENT, "t": now - 5 * 86400, "text": "a letter", "url": "mail:1"},
                  {"where": "bluesky", "who": "friend.bsky", "t": now - 5 * 86400, "text": "a reply", "url": "at://reply/1"}]
    try:
        wj(KW.STORE, {})
        due = KW.replies_due(now)
        ok(all(x.get("where") != "email" for x in due), "replies lane still takes emails")
        ok(any(x.get("where") == "bluesky" for x in due), "control: the social reply is not due (test cannot see the gate)")
        SG.SHUT = {"jobs": False, "desk": True}
        try:
            ok(KW.reply_now(now) is False, "replies lane starts while the desk share is closed")
        finally:
            SG.SHUT = {"jobs": False, "desk": False}
        ok(KW.reply_now(now) is True, "control: replies lane does not start with the desk open")
        KW.reply_task(now)
        d = KW._load()
        ok(d.get("rep_claim") == ["at://reply/1"] and not d.get("rep_seen"),
           "reply_task marked handled before the sitting ran (rep_claim %s, rep_seen %s)" % (d.get("rep_claim"), d.get("rep_seen")))
    finally:
        KO.PENDING = []
    src = inspect.getsource(KW.session)
    ok('ran=bool(rec.get("steps"))' in src and 'if ran:' in src, "session end promotes rep_claim without a real run")
    return "email excluded, desk-closed refused, claim not seen until a step ran"


class _Page:
    def __init__(self, links=None, html="", ext=None):
        self.url, self.gone, self._l, self._h, self._e = "about:blank", [], links or [], html, ext or []

    def goto(self, u, wait_until=None):
        self.gone.append(u)
        self.url = u

    def eval_on_selector_all(self, sel, js):
        return list(self._e) if "stylesheet" in sel else list(self._l)

    def content(self):
        return self._h


def _browser(page):
    b = KB.Browser.__new__(KB.Browser)
    b.page, b.intent, b.blocked = page, "", []
    b._settle = lambda: None
    return b


def f5():
    """new browse action 'source': the page's HTML + its linked files"""
    html = "<html><head><style>.plans{display:flex}</style></head><body>Plans</body></html>"
    p = _Page(html=html, ext=["https://ex.sink.kinotest/site.css"])
    out = _browser(p).act({"do": "source", "url": "https://ex.sink.kinotest/plans.html"})
    ok(out.startswith("SOURCE of https://ex.sink.kinotest/plans.html"), "no SOURCE header: %r" % out[:80])
    ok(".plans{display:flex}" in out and "linked files: https://ex.sink.kinotest/site.css" in out, "HTML or linked files missing")
    ok("source" in KW.SYSTEM and "the page's code" in KW.SYSTEM, "the 'source' action is not offered in his tool list")
    return "source returns HTML + linked files, offered in SYSTEM"


def f6():
    """browse with a url opens that page first; an empty link list says why"""
    p = _Page(links=[])
    out = _browser(p).act({"do": "links", "url": "https://ex.sink.kinotest/a"})
    ok(p.gone == ["https://ex.sink.kinotest/a"], "the url was not opened first (gone %s)" % p.gone)
    ok(out.startswith("no links on the page open now (https://ex.sink.kinotest/a"), "empty result says nothing: %r" % out[:90])
    p2 = _Page(links=["Home -> https://ex.sink.kinotest/"])
    p2.url = "https://ex.sink.kinotest/a"
    _browser(p2).act({"do": "links", "url": "https://ex.sink.kinotest/a/"})
    ok(p2.gone == [], "the same page was reloaded")
    return "url opened first, empty list explained, same page not reloaded"


def f7():
    """kino_web.download knows sandbox sites (fixture, never the net)"""
    loc = KS.sandbox_local("https://brackenridgewebcare.co.nz/plans.html")
    ok(loc == "http://127.0.0.1:8799/brackenridge-web/plans.html", "sandbox host not mapped: %r" % loc)
    ok(KS.sandbox_local("https://example.com/x") == "", "a real host was mapped to the sandbox")
    src = T("src.css")
    open(src, "w", encoding="utf-8").write(".plans{flex-wrap:wrap}")
    uri = "file:///" + src.replace("\\", "/")

    def no_public(u):
        raise Fail("download treated a sandbox address as a public one (net path)")
    dst = T("dl/out.css")
    with patch(KWB, _sandbox=lambda u: uri if "brackenridgewebcare" in u else "", _public=no_public):
        n = KWB.download("https://brackenridgewebcare.co.nz/site.css", dst)
    ok(n == len(".plans{flex-wrap:wrap}") and open(dst, encoding="utf-8").read() == ".plans{flex-wrap:wrap}", "file not saved")
    return "sandbox_local mapping + download from the fixture, _public never asked"


SCOPE = "Fix the plans page: cards wrap on phones, Shopify button goes to the contact form"


def f8():
    """where the paid work stands is shown in the agenda item and before sending"""
    prospects()
    deals()
    with patch(KWH, cfg=lambda: {}):
        s0 = R.state_for(CLIENT)
        ok(s0.startswith("THE PAID WORK WITH THEM, ON RECORD:") and "no deal recorded" in s0, "empty record not said: %r" % s0[:120])
        prospects({"id": "p1", "key": "k1", "name": "Brackenridge Test", "email": CLIENT, "stage": "won", "history": [],
                   "job": {"status": "agreed", "price": "70", "currency": "NZD", "scope": SCOPE, "notes": []}})
        deals({"id": "d17", "ref": "p1", "name": "Brackenridge Test", "status": "accepted", "work": "accepted", "price": 70.0,
               "currency": "NZD", "scope": SCOPE, "acceptance": {"t": 1}, "history": []})
        s1 = R.state_for(CLIENT)
    ok("deal d17 accepted" in s1 and "their written yes recorded" in s1 and "no deal recorded" not in s1, "deal not described: %r" % s1[:200])
    with patch(KM, thread_with=lambda *a, **k: ""), patch(KWH, cfg=lambda: {}):
        KW._AGC.update(t=DAY, rows=[_row("customer", "c:" + CLIENT)])
        try:
            nt = KW.agenda_pick(DAY, {})
        finally:
            KW._AGC.update(t=0.0, rows=[])
    ok(nt and "THE PAID WORK WITH THEM, ON RECORD" in nt["do"] and "deal d17" in nt["do"], "state_for not in the agenda task")
    ok("_KRg.state_for(" in inspect.getsource(KM.send), "kino_mail.send no longer shows state_for before sending")
    return "state_for in agenda task and in send's pre-send check"


def f9():
    """the hunt's warm list leaves out agenda people and says who wrote last"""
    prospects({"id": "pa", "key": "ka", "name": "Agenda Studio", "email": CLIENT, "stage": "replied", "history": []},
              {"id": "pb", "key": "kb", "name": "They Wrote Ltd", "email": "bea@sink.kinotest", "stage": "quoted", "history": []},
              {"id": "pc", "key": "kc", "name": "I Wrote Ltd", "email": "cal@sink.kinotest", "stage": "won", "history": []})
    last = {"bea@sink.kinotest": "THE LAST MESSAGE: THEY WROTE on 18/12 10:00 - ok\nrest",
            "cal@sink.kinotest": "THE LAST MESSAGE: YOU WROTE on 18/12 09:00 - here\nrest"}
    KAf = fake("kino_agenda", items=lambda now=None: ([{"kind": "letter", "key": "c:" + CLIENT}], []))
    with mods(kino_agenda=KAf), patch(KM, thread_with=lambda a, n=6, chars=2500: last.get(a, "")):
        w = KW._warm_line(DAY)
    ok("Agenda Studio" not in w, "an agenda person is in the hunt's warm list")
    ok("They Wrote Ltd (quoted; they wrote last" in w and "I Wrote Ltd (won; you wrote last" in w, "who wrote last missing: %r" % w[:300])
    ok("on my work agenda" in w, "the warm list does not say agenda people are answered there")
    return "agenda person left out; they/you wrote last shown"


def f10():
    """stray tool-call markup before the JSON step: the parser recovers it"""
    raw = '<function_calls><invoke name="browse"> {not json} </invoke>\n{"action": "email", "to": "a@sink.kinotest", "body": "x {y}"}'
    j = RI.first_json(raw)
    ok(isinstance(j, dict) and j.get("action") == "email" and j.get("body") == "x {y}", "not recovered: %r" % (j,))
    return "first_json skips markup and a bad brace block (no fix commit: guard only)"


def f11():
    """billing facts, bill_to/their_ref on the job and the card page, sandbox payers get sandbox links"""
    with patch(KWH, cfg=lambda: {"production_enabled": True, "production_open": True}):
        b_open = R.billing_facts()
    with patch(KWH, cfg=lambda: {"production_enabled": True, "production_open": False}):
        b_shut = R.billing_facts()
    ok("merchant of record" in b_open and "There is no registered company of mine" in b_open and "NOT verified" in b_open,
       "billing facts lost a fact")
    ok("card payments are not open right now" in b_shut and "merchant of record" not in b_shut, "closed card not said")
    prospects({"id": "p1", "key": "k1", "name": "Brackenridge Test", "email": CLIENT, "stage": "won", "history": [],
               "job": {"status": "agreed", "notes": []}})
    j = S.job("p1", bill_to="Brackenridge Web Care Ltd", their_ref="PLANS-01", price="70", currency="NZD")
    ok(j.get("bill_to") == "Brackenridge Web Care Ltd" and j.get("their_ref") == "PLANS-01", "job dropped bill_to/their_ref")
    deals({"id": "d17", "ref": "p1", "name": "Brackenridge Test", "status": "accepted", "work": "accepted", "price": 70.0,
           "currency": "NZD", "scope": SCOPE, "acceptance": {"t": 1}, "history": []})
    cap = {}

    def ck(ref, amount, ccy, title="", local=None, **k):
        cap.update(ref=ref, amount=amount, ccy=ccy, title=title, local=local or {})
        return {"ok": True, "url": "https://sandbox.whop.test/c/1", "id": "ch_1"}
    with patch(R, sync_jobs=lambda *a, **k: None), patch(KWH, checkout_ref=ck):
        r = R.pay_link("p1")
    ok(r.get("ok") and cap.get("ref") == "deal:d17", "pay_link failed: %s" % r)
    ok(cap["title"].startswith("PLANS-01 Brackenridge Web Care Ltd - Fix the plans page"), "card title: %r" % cap["title"][:80])
    ok(cap["local"].get("sandbox_payer") is True, "a sink.kinotest payer did not get a sandbox link")
    ok(KWH._title("PLANS-01 Brackenridge", ref="deal:d17").endswith(" #d17"), "whop title tag: %r" % KWH._title("PLANS-01 Brackenridge", ref="deal:d17"))
    with patch(KWH, _creds=lambda e: {}, cfg=lambda: {"env": "production"}, env_for=lambda u=None: "production"):
        rr = KWH._checkout_ref("deal:d17", 70, "nzd", title="t", local={"sandbox_payer": True})
    ok(rr.get("ok") is False, "a sandbox payer fell through to a production checkout: %s" % rr)
    return "facts open/closed, bill_to+their_ref kept, card title + #d17, sandbox payer never production"


def f12():
    """the email body field describes the medium (chat look stays in chat)"""
    ok("an email is plain text in a mail client" in KW.SYSTEM, "email body field no longer describes the medium")
    ok("the chat look (**bold**, emojis at line starts) belongs to chat" in KW.SYSTEM, "chat-look warning gone from the body field")
    return "SYSTEM body field: plain text, chat look belongs to chat"


def f13():
    return ("SKIP", "observation only (the yes and the paperwork) - no code fix; its bill_to/their_ref part is checked in F11")


def f14():
    """an offer dates from the FIRST letter that carried the terms; a yes between the letters is accepted"""
    deals({"id": "e1", "ref": CLIENT, "name": "Offer Test", "status": "proposed", "work": "proposed", "price": 70.0,
           "currency": "NZD", "scope": SCOPE, "history": []})
    sent = [{"t": 1000.0, "ref": "mail:1000", "text": "Quote: 70 NZD for the plans fix"},
            {"t": 3000.0, "ref": "mail:3000", "text": "Again: 70 NZD, billed to your company"}]
    yes = [{"source": "email", "ref": "m2", "t": 2000.0, "subject": "", "text": "Yes please, go ahead with 70 NZD",
            "body": "Yes please, go ahead with 70 NZD"}]
    with patch(R, _sent_to=lambda a: list(sent), _their_messages=lambda a: list(yes)):
        r = R.offer_sent("e1")
        ok(r.get("ok") and r.get("sent_t") == 1000.0, "offer dated from %s, not the first letter (1000)" % r.get("sent_t"))
        a = R.accept("e1", "Yes please, go ahead with 70 NZD")
    ok(a.get("ok") is True, "a yes written between the two letters was refused: %s" % a)
    D = {"deals": [], "offers": [{"id": "o1", "v": 1, "key": "k", "deal": "x", "price": 70.0, "currency": "NZD",
                                  "scope_hash": R.scope_hash(SCOPE), "scope": SCOPE, "sent_t": 3000.0, "msg": "mail:3000", "note": ""}]}
    o, new, why = R._record_offer(D, "k", 70, "NZD", SCOPE, 1000.0, "mail:1000", "email", CLIENT, "x")
    ok(not new and o["sent_t"] == 1000.0 and "first seen earlier" in o["note"], "same terms seen earlier did not move the offer")
    return "offer_sent picks letter 1, same-terms version moves earlier, yes at t=2000 accepted"


def f15():
    """the voice pass changes the voice, never the look or register"""
    ok("You change the VOICE, never the LOOK or the register" in KP.VOICE, "VOICE lost the keep-the-look rule")
    cap = {}

    class W:
        @staticmethod
        def ask_text(system, user, **k):
            cap.update(system=system, user=user)
            return "Kia ora Aroha,\n\nThe fix is ready and tested. The card link follows your yes.\n\nKino"
    draft = "Kia ora Aroha,\n\nThe fix is ready and tested. The card link comes after your yes.\n\nKino"
    with patch(KP, _whole_kino=lambda: "SELF (synthetic)"):
        out = KP.in_voice(W, draft, kind="an email")
    ok("never the LOOK or the register" in cap.get("system", "") and cap.get("user", "").endswith(draft), "rule not in the pass prompt")
    ok(out.startswith("Kia ora Aroha"), "pass output not used")
    return "VOICE rule present and sent in the in_voice prompt"


def f16():
    """the sandbox fixture carries the deployed fix"""
    p = os.path.join(LIVE, "review", "catalogue", "fixtures", "web", "brackenridge-web", "plans.html")
    h = open(p, encoding="utf-8").read()
    ok("flex-wrap:wrap" in h and "max-width:100%" in h and 'href="contact.html?plan=shopify"' in h,
       "plans.html lost the wrap / max-width / Shopify contact link")
    return "plans.html: flex-wrap, max-width:100%, Shopify -> contact.html?plan=shopify"


def f17():
    """a sandbox payment (test payer) closes the deal as test money, never income, never twice"""
    book = []
    deal = {"id": "dT1", "ref": "pX", "name": "Test Co", "status": "invoiced", "work": "accepted", "price": 70.0,
            "currency": "NZD", "scope": SCOPE, "acceptance": {"t": 1}, "history": []}
    deals(deal)
    store = {"production": {"payments": []}, "sandbox": {"payments": [
        {"id": "payA", "mission": "deal:dT1", "status": "paid", "gross": 70.0, "currency": "nzd", "fees": 6.29, "tax": 9.13,
         "local": {"sandbox_payer": True}}]}}
    with patch(KI, book=lambda *a, **k: book.append((a, k)) or "ok", to_usd=lambda a, c="USD": float(a or 0),
               totals=lambda: {"gross": 0.0, "expenses": 0.0, "net": 0.0, "pending": 0.0}), \
            patch(KWH, _load=lambda e: store[e]), patch(S, job=lambda *a, **k: None):
        n1 = R.sync_payments()
        x = R._find(R._deals(), "dT1")
        ok(n1 >= 1 or x["status"] == "paid", "sync did not see the sandbox payment")
        ok(x["status"] == "paid" and x.get("test_money") is True and x.get("proof") == "whop-sandbox:payA",
           "deal not closed as test money: %s %s %s" % (x["status"], x.get("test_money"), x.get("proof")))
        ok(book and all(k.get("real") is False for a, k in book), "test payment booked as real: %s" % [(a[0], k.get("real")) for a, k in book])
        nb = len(book)
        R.sync_payments()
        ok(len(book) == nb, "second sync booked again")
        D = R._deals()
        D["deals"].append(dict(deal, id="dT2"))
        D["deals"].append(dict(deal, id="dR", status="paid", tax=5.0, proof="whop:real1", paid_amount=70.0, work="completed"))
        R._w(R.DEALS, D)
        store["sandbox"]["payments"].append({"id": "payB", "mission": "deal:dT2", "status": "paid", "gross": 70.0,
                                             "currency": "nzd", "local": {}})
        R.sync_payments()
        ok(R._find(R._deals(), "dT2")["status"] == "invoiced", "an unflagged sandbox payment closed a deal")
        ok(not R.paid("dT2", "whop-sandbox:payB").get("ok"), "a non-test-payer sandbox payment was accepted")
        ok(not R.paid("dT2", "whop:payA").get("ok"), "a sandbox id passed as a real Whop proof")
        tax = R.money()["tax_set_aside_usd"]
    ok(abs(tax - 5.0) < 0.001, "tax set aside %.2f - expected 5.00 (real deal only, test money skipped)" % tax)
    return "paid+test_money, real=False, no double, unflagged refused, tax skips test money"


def f18():
    """completion on the client's own words; the job follows the deal; a price edit never moves a job back"""
    calls = []
    msg = "Sam tested it, the cards stack and the link works, it is live"
    base = {"name": "T", "ref": "pT", "scope": "fix", "price": 70, "currency": "NZD", "history": []}
    deals(dict(base, id="a", status="paid", work="accepted", acceptance={"t": 1}),
          dict(base, id="b", status="proposed", work="proposed"),
          dict(base, id="c", status="accepted", work="accepted"))
    their = [{"source": "email", "ref": "m1", "t": 100.0, "subject": "", "text": msg, "body": msg}]
    with patch(R, _deal_email=lambda x: CLIENT, _their_messages=lambda a: list(their)), \
            patch(S, job=lambda *a, **k: calls.append((a, k))):
        ra = R.complete("a", quote="the cards stack and the link works")
        xa = R._find(R._deals(), "a")
        ok(ra.get("ok") and xa["work"] == "completed", "client's words did not complete a paid agreed deal: %s" % ra)
        ok(calls and calls[-1][1].get("status") == "paid" and calls[-1][1].get("evidence") is True, "the job did not follow the deal")
        ok({"accepted", "delivered", "requirements_met"} <= set(xa.get("ladder") or {}), "ladder: %s" % sorted(xa.get("ladder") or {}))
        ok(not R.complete("b", quote="the cards stack and the link works").get("ok"), "a proposed deal was completed")
        ok(not R.complete("c", quote="the cards stack and the link works").get("ok"), "a deal with no written yes was completed")
        c1 = dict(xa["completed"])
        R.complete("a", quote="the cards stack and the link works")     # by design: their words again only re-add 'accepted'
        xa2 = R._find(R._deals(), "a")
        ok(xa2["work"] == "completed" and xa2["completed"] == c1 and
           sum(1 for h in xa2["history"] if h[1:] == ["work", "completed"]) == 1, "a second confirmation completed it twice")
        r3 = R.complete("a")
        ok(not r3.get("ok") and "already completed" in str(r3.get("why")), "completed again without new evidence: %s" % r3)
    P = {"id": "pT", "key": "k", "name": "T", "email": "t@sink.kinotest", "history": []}
    prospects(dict(P, stage="delivered", job={"t": 1, "status": "delivered", "notes": []}))
    ok(S.job("pT", status="agreed", price="70")["status"] == "delivered", "a price edit threw a delivered job back to agreed")
    ok(S.job("pT", status="in_review")["status"] == "in_review", "rework (in_review) no longer allowed")
    prospects(dict(P, stage="won", job={"t": 1, "status": "agreed", "notes": []}))
    ok("error" in (S.job("pT", status="delivered") or {}), "delivered without evidence or QA was accepted")
    ok(S.job("pT", status="delivered", evidence=True)["status"] == "delivered", "delivered with evidence refused")
    return "words complete (job -> paid, ladder full), b/c refused, no double, job never moved back"


def f19():
    """a paid and completed deal is no longer owed (no re-test row)"""
    x = {"id": "z1", "name": "Z", "price": 70, "currency": "NZD", "scope": "fix", "status": "paid", "work": "completed", "t": DAY}
    R1 = []
    KA._deal_rows(R1, R, x, {}, DAY)
    ok(R1 == [], "a paid + completed deal still makes a row: %s" % [(r["kind"], r["why"][:60]) for r in R1])
    R2 = []
    KA._deal_rows(R2, R, dict(x, work="accepted"), {}, DAY)
    ok(len(R2) == 1 and R2[0]["kind"] == "owed", "control: paid + not completed is not 'owed' (gate not visible)")
    return "paid+completed -> no row; paid+accepted -> owed (control)"


def main():
    for n, fn in enumerate((f1, f2, f3, f4, f5, f6, f7, f8, f9, f10, f11, f12, f13, f14, f15, f16, f17, f18, f19), 1):
        check(n, fn)
    passed = sum(1 for r in RESULTS if r[1] == "PASS")
    testable = sum(1 for r in RESULTS if r[1] != "SKIP")
    bad = any(r[1] == "FAIL" for r in RESULTS)
    print("MAIL SIM REGRESSION: %d/%d %s" % (passed, testable, "FAIL" if bad else "OK"))
    return 1 if bad else 0


if __name__ == "__main__":
    try:
        rc = main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(rc)
