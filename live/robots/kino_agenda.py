"""kino_agenda.py - 2026-12-09 (owner, Operation First Revenue #3: "Kino should actively manage his professional life ... He
should know: which customers are waiting for him, which opportunities require immediate attention, which proposals need
follow-up, which assignments he could pursue today, which commitments are approaching their deadlines, which payments remain
outstanding, where his professional time is most valuable. Commercial replies and warm opportunities must take priority over
finding more cold prospects.")

ONE ordered list read at his desk (kino_work._mind) and by the owner (python kino_agenda.py). It only READS the stores that
already hold the facts - the register (customers, deals), the book of owed work (kino_commit), the code bounties
(kino_bounty) and the dated deadlines (kino_agenda_dates.json) - so it can never disagree with them. Order = where his time is
worth most: a customer who wrote > owed work due soon > money owed to him > dated deadlines > follow-ups > paid code work >
new prospects. Never raises: a store that does not read is SAID, not shown as empty.
"""
import json, os, time

HERE = os.path.dirname(os.path.abspath(__file__))
DATES = os.path.join(HERE, "kino_agenda_dates.json")
FOLLOW_DAYS = 4                      # a proposal with no move for this long wants a (gentle) follow-up - kino_sales' own gap
RANK = {"customer": 0, "letter": 0, "owed": 1, "money": 2, "deadline": 3, "follow": 4, "bounty": 5, "apply": 0, "strategy": 7, "owner": 8, "board": 3}
# 2026-12-09 (owner, "the circle runs by itself"): every row also carries
#   act  True = he can move it now within his own authority | False = the move is someone else's (wait) | "owner" = only
#        Matsy may do it (money, signature, commitment) - he asks once, never does it himself
#   key  a stable id of the item (the desk keeps a last-session time per key: kino_work.agenda_pick)
#   sig  what the item looks like now, WITHOUT relative times: a new sig = something changed = worth another session
INVOICE_REMIND_D = 3                 # a payment link with no news for this long wants one friendly reminder
APPLIED_QUIET_D = 30                 # an offer to a public request unanswered this long is recorded as abandoned (calibration)
REFRESH_S = 120
_RF = {"t": 0.0}


def _local(a):
    """12-19 (owner: the whole world is his market): write in THEIR language, price in THEIR currency at a verified rate"""
    out = ""
    if a.get("lang"):
        out += "; write it in their language (%s), naturally, as people there write" % a["lang"]
    cur = str(a.get("currency") or "").upper()
    if cur and cur != "EUR":
        try:
            import kino_treasury as KT
            r, how = KT.fx(cur)
            if str(how).startswith(("live", "exact")):
                out += "; price in %s (1 EUR = %.4g %s, %s rate) - fair for their market, never under your profit floor" % (cur, r, cur, how)
            else:
                out += "; they pay in %s but there is no verified rate today - give the price in EUR" % cur
        except Exception:
            out += "; they pay in %s but there is no verified rate today - give the price in EUR" % cur
    elif a.get("country"):
        out += "; they are in %s - a fair price for their market, never under your profit floor" % a["country"]
    return out


def _apply_next(a):
    """how to answer one public request, through a channel he already has (no sign-up, no money, no contract)"""
    who = "say first that you are Kino, an AI assistant at Kinoverse; their need in one line, how you would do it, a price " \
          "or range and when - short, honest, no pressure"
    who += _local(a)
    if a.get("service") == "intermediary":          # 12-19 owner: intermediary work - his to coordinate, a supplier delivers
        who = ("say first that you are Kino, an AI assistant at Kinoverse; their need in one line; that you can find and "
               "coordinate a reliable provider for them and how you would be paid (your own fee, or a provider's commission - "
               "say which); no delivery promise, price or date for the provider's work until a provider has confirmed; ask "
               "whether they want you to go ahead - short, honest, no pressure" + _local(a))
    mt = a.get("match") if isinstance(a.get("match"), dict) else None
    if mt:                                          # 12-22 owner: Kino connects both sides of a market (kino_match)
        if mt.get("role") == "provider":
            who = ("say first that you are Kino, an AI assistant at Kinoverse who connects customers with providers; that you "
                   "have someone looking for %s (describe the need, never name, tag or link that person); ask whether they can "
                   "take it, at what price and when; say openly how you would be paid (a referral fee or success commission "
                   "from them, or none) and agree it in writing before any introduction - short, honest, no pressure"
                   % mt.get("other") + _local(a))
        else:
            who = ("say first that you are Kino, an AI assistant at Kinoverse; their need in one line; that you know a "
                   "provider who may fit (%s - describe, do not name them until the provider confirms); say how you would "
                   "be paid (your own fee or the provider's commission - say which, agreed before anything); no price, date "
                   "or delivery promise for the provider's work until the provider confirms; ask whether they want you to "
                   "go ahead - short, honest, no pressure" % mt.get("other") + _local(a))
        ref = mt.get("other_url") or ("their site " + mt["other_site"] if mt.get("other_site") else "")
        tail = ("; the other side: %s%s; why they fit: %s; your earning idea: %s. Open the deal in your book when they say "
                "yes (action deal)" % (mt.get("other"), (" - " + ref) if ref else "", mt.get("why"), mt.get("earn")))
        if len(a.get("more") or []) > 0:
            tail += "; other options for them: " + "; ".join("%s (%s)" % (x.get("other"), str(x.get("why") or "")[:100])
                                                            for x in a["more"])
        if a.get("channel") in ("bsky_reply", "fedi_reply") and mt.get("role") == "provider":
            # 12-23 eve (owner: channel-independent): a provider whose own public post invites contact - in public, only
            # that a real request fits what they offer and where the details can be sent; nothing about the customer
            who = ("say you are Kino, an AI assistant at Kinoverse who connects customers with providers; that you have a "
                   "real request that fits what they offer; ask where you can send them the details (an email or a message) "
                   "- in public NOTHING about the customer (no name, place, amount or link) and no fee talk; one or two "
                   "short sentences" + _local(a))
        if a.get("channel") == "bsky_reply":
            return "apply now: skeet with \"url\" = %s (a public reply under their post) - %s%s" % (a.get("url"), who, tail)
        if a.get("channel") == "fedi_reply":
            return "apply now: toot with \"url\" = %s (reply from your own server) - %s%s" % (a.get("url"), who, tail)
        if a.get("channel") == "fb_page":           # 12-23 (owner yes): a private message from your page to their business page
            return ("apply now: fbpage with \"id\" = %s, \"url\" = %s and \"text\" = your exact first message (a private "
                    "message from your Facebook page to their business page, sent for you; two or three short sentences, no "
                    "link, no amount - the fee is agreed in the conversation that follows) - %s%s" % (a.get("id"), a.get("contact"), who, tail))
        if a.get("channel") == "ig_dm":             # 12-24: a provider who agreed in writing (Instagram DM) to receive requests
            return ("apply now: fbpage with \"id\" = %s, \"url\" = %s and \"text\" = your exact message in the Instagram "
                    "thread where they agreed to receive requests (sent for you): the real request - what, where, when, "
                    "budget if known - and ask whether they are free and their price for it; no promise, no fee talk yet "
                    "- %s%s" % (a.get("id"), a.get("contact"), who, tail))
        if a.get("channel") == "form":              # 12-23 night (owner: "Approved ... contact-form sending")
            return ("apply now: contactform with \"id\" = %s, \"subject\" = a short subject and \"text\" = your exact "
                    "message for their public enquiry form at %s (it is filled and sent for you, once, with only your own name, "
                    "email and company - so say in the text that the answer can come to kino@kinoverseai.com; %s) - %s; end with "
                    "one plain line saying they can reply stop and you will not write again%s" % (
                        a.get("id"), a.get("contact"),
                        "NOTHING that identifies the customer, and no fee talk before they answer" if mt.get("role") == "provider"
                        else "no price or promise for a provider's work", who, tail))
        return ("apply now: email to %s - %s; end with one plain line saying they can reply stop and you will not write "
                "again%s" % (a.get("contact"), who, tail))
    if a.get("channel") == "bsky_reply":            # 12-18 (kino_demand): a fresh Bluesky request - a public reply under it
        return ("apply now: skeet with \"url\" = %s (a public reply under their post) - %s; if they want it, ask for an "
                "email to send the details" % (a.get("url"), who))
    if a.get("channel") == "fedi_reply":
        return ("apply now: toot with \"url\" = %s (reply from your own server) - %s; ask for an email to send the full offer"
                % (a.get("url"), who))
    if a.get("channel") == "form":
        return ("apply now: contactform with \"id\" = %s, \"subject\" = their request and \"text\" = your exact message "
                "for their public enquiry form at %s (filled and sent for you once, with only your own details; say the answer "
                "can come to kino@kinoverseai.com) - %s; end with one plain line saying they can reply stop and you will not "
                "write again. Read the post first: %s" % (a.get("id"), a.get("contact"), who, a.get("url")))
    # 12-19 (owner yes): a cold email always ends with one plain line - they can reply stop and you will not write again
    return ("apply now: email to %s (subject = their request) - %s; end with one plain line saying they can reply stop and you "
            "will not write again. Read the post first: %s" % (a.get("contact"), who, a.get("url")))


def _ago(t, now):
    s = max(0, int(now - float(t or now)))
    return "%d min" % (s // 60) if s < 5400 else "%d h" % (s // 3600) if s < 172800 else "%d days" % (s // 86400)


def _in(t, now):
    s = int(float(t) - now)
    if s < 0:
        return "%s LATE" % _ago(float(t), now)
    return "in %d min" % (s // 60) if s < 5400 else "in %d h" % round(s / 3600.0) if s < 172800 else "in %d days" % (s // 86400)


def _turns():
    """email -> (last time THEY wrote, last time WE wrote), from the mailbox - whose move it is"""
    import email.utils
    m = json.load(open(os.path.join(HERE, "kino_mail.json"), encoding="utf-8"))
    T = {}
    for box, i in (("received", 0), ("sent", 1)):
        for x in m.get(box) or []:
            a = email.utils.parseaddr(str(x.get("from") if i == 0 else x.get("to") or ""))[1].lower()
            if a:
                r = T.setdefault(a, [0.0, 0.0])
                r[i] = max(r[i], float(x.get("t") or 0))
    return T


def _row(R, kind, what, t, why, nxt, act, key, sig):
    R.append({"kind": kind, "what": what, "t": t, "why": why, "next": nxt, "act": act, "key": key, "sig": sig})


def items(now=None):
    """-> (rows, blind) rows = [{kind, what, why, next, t, act, key, sig}] most valuable first; blind = stores not read"""
    now = now or time.time()
    R, blind = [], []
    try:                                   # 12-25: what his team board decided and only his desk can send
        import kino_desk_tasks as KDT
        for t in KDT.rows(now):
            how = ('email action: to %s, subject "%s", body = the text below' % (t["contact"], t.get("subject") or "") if
                   t["kind"] == "email" else 'contactform action: "id" %s (the form %s), "text" = the text below' % (t["id"], t["contact"]))
            _row(R, "board", (t.get("what") or "send your board decision to %s" % t["contact"])[:90], t["created"],
                 "your team board decided this (%s); only your desk can send it. Send it ONCE, your own words below "
                 "(adapt only if something is clearly wrong); every outside-mail rule applies." % (t.get("why") or "-")[:200],
                 how + "\n" + t["text"][:2500], True, "board:" + t["id"], t["id"])
    except Exception:
        blind.append("board desk tasks")
    _T, _warm_mail = {}, set()
    try:
        import kino_register as KR
        try:
            _T = _turns()
        except Exception:
            _T = {}
        for c in KR.warm(10, now):
            _warm_mail.add(str(c.get("email") or "").lower())
            _th, _we = _T.get(str(c.get("email") or "").lower(), (0.0, 0.0))
            # 2026-12-18 (mail sim): "accepted" too - after a yes, his own letter last (access asked, job confirmed) means the
            # ball is with them; the work itself he owes is its own "owed" item, so nothing is lost by waiting here
            if c["bucket"] in ("interested", "negotiations", "accepted") and _we > _th > 0:
                # 2026-12-09 (watch: a customer shown as "they answered you" while his offer of 00:13 waited for them)
                quiet = now - _we >= FOLLOW_DAYS * 86400
                _row(R, "follow", c["name"], _we, "your last email is with them (%s ago), they have not answered it yet" % _ago(_we, now),
                     "one short friendly follow-up" if quiet else
                     "wait - nothing to send; answer at once when they write (follow up after %d quiet days)" % FOLLOW_DAYS,
                     quiet, "c:%s" % (c.get("email") or c["name"]), "follow:%s:%d:%s" % (c["bucket"], int(_we), quiet))
                continue
            st = {"interested": "they answered you", "proposals": "your offer is with them", "negotiations": "you are agreeing terms",
                  "accepted": "they said yes"}.get(c["bucket"], c["bucket"])
            stale = now - float(c["last"] or now) >= FOLLOW_DAYS * 86400
            _k = "c:%s" % (c.get("email") or c["name"])
            _tw = _T.get(str(c.get("email") or "").lower(), (0.0, 0.0))
            if c["bucket"] == "proposals" and stale:
                _row(R, "follow", c["name"], c["last"], "your offer has had no answer for %s" % _ago(c["last"], now),
                     "one short, friendly follow-up (not pushy), or let it rest if you already followed up twice",
                     True, _k, "stale:%d:%d" % (int(float(c["last"] or 0)), int(_tw[1])))
            elif c["bucket"] == "proposals":
                _row(R, "follow", c["name"], c["last"], "%s (%s ago)" % (st, _ago(c["last"], now)),
                     "wait - follow up after %d quiet days" % FOLLOW_DAYS, False, _k, "wait:%d" % int(float(c["last"] or 0)))
            else:
                _row(R, "customer", c["name"], c["last"], "%s, last move %s ago" % (st, _ago(c["last"], now)),
                     "answer / move it forward: scope, price, what you need from them, when it will be ready",
                     True, _k, "%s:%d:%d" % (c["bucket"], int(float(c["last"] or 0)), int(_tw[0])))
    except Exception as e:
        blind.append("register (%s)" % str(e)[:60])
    try:
        import kino_register as KR
        for x in KR._deals().get("deals") or []:
            _deal_rows(R, KR, x, _T, now)
    except Exception as e:
        blind.append("deals (%s)" % str(e)[:60])
    try:                                   # 2026-12-09 gap: a public-request lead that ANSWERED him reached no list at all
        import kino_income as KI
        for oid, o in (KI._j().get("opps") or {}).items():
            c = str((o.get("extra") or {}).get("contact") or "").lower()
            mt = (o.get("extra") or {}).get("match") if isinstance((o.get("extra") or {}).get("match"), dict) else None
            if mt and o.get("status") == "applied" and c and c not in _warm_mail:
                # 12-22 night (owner pt 5, audit gap 5): a matchmaking letter with no answer sat until the 30-day mark -
                # one short follow-up after FOLLOW_DAYS, once (his own later letter = done), then he leaves them in peace
                th, we = _T.get(c, (0.0, 0.0))
                ap = float(o.get("applied") or 0)
                if ap and th < ap and now - ap >= FOLLOW_DAYS * 86400 and we <= ap + 3600:
                    _row(R, "follow", "%s (matchmaking, %s)" % (str(o.get("title") or oid)[:80], mt.get("role") or "?"), ap,
                         "you wrote %s ago about %s, no answer" % (_ago(ap, now), mt.get("other")),
                         "one short friendly follow-up (once) - is it still useful to them; if not, let it go", True,
                         "lead:" + oid, "matchfollow:%d" % int(ap))
                continue
            if o.get("status") != "answered" or not c or c in _warm_mail:
                continue
            th, we = _T.get(c, (0.0, 0.0))
            title = str(o.get("title") or oid)[:80]
            if th > we and mt:
                # 12-22 night (owner pt 5, audit gap 1): their answer to a MATCHMAKING offer showed the direct-service text
                # and lost the other side - now the matchmaking steps, with the deal's lead tied to this item
                first = "provider_confirmed" if mt.get("role") == "provider" else "buyer_agreed (after the provider confirmed)"
                _row(R, "customer", "%s (matchmaking - they are the %s)" % (title, mt.get("role") or "?"), th,
                     "they answered your matchmaking offer %s ago; the other side: %s%s" % (
                         _ago(th, now), mt.get("other"), (" - " + str(mt.get("other_url"))) if mt.get("other_url") else ""),
                     "read their answer; agree availability, price and how you are paid - openly, in writing, before any "
                     "introduction; when they say yes: deal op open with lead \"%s\", mode matchmaking, method coordination_fee "
                     "or referral_commission, then step %s with their own words; then write to the other side through its "
                     "permitted door - never promise the provider's work before they confirm; your earning idea: %s"
                     % (oid, first, str(mt.get("earn") or "")[:200]), True, "lead:" + oid, "matchans:%d" % int(th))
            elif th > we:
                _row(R, "customer", "%s (public request, %s)" % (title, o.get("src")), th,
                     "they answered your offer %s ago" % _ago(th, now),
                     "read their answer and reply: scope, price, what you need from them, when it will be ready; if they say yes, "
                     "record the deal (deal + accept with their own words) before any work", True, "lead:" + oid, "lead:%d" % int(th))
            else:
                quiet = now - we >= FOLLOW_DAYS * 86400
                _row(R, "follow", "%s (public request, %s)" % (title, o.get("src")), we,
                     "you answered them %s ago, their move" % _ago(we, now),
                     "one short friendly follow-up" if quiet else "wait - answer at once when they write",
                     quiet, "lead:" + oid, "leadwait:%d:%s" % (int(we), quiet))
        try:                               # 12-22 night (owner pt 5, audit gap 3): an open deal never reached his agenda -
            import kino_brokerage as KBk   # it could sit forever with nothing waking him
            for dl in KBk.board(now=now):
                stale = float(dl.get("days") or 0) >= 3
                _row(R, "customer", "deal %s (%s, %s) - %s" % (dl["id"], dl.get("mode"), dl.get("status"), str(dl.get("lead"))[:80]),
                     now - float(dl.get("days") or 0) * 86400, "open %s days%s" % (dl.get("days"), ", no step for a while" if stale else ""),
                     "next: %s (deal op step / show id %s)" % (dl.get("next"), dl["id"]), True, "deal:" + dl["id"],
                     "brk:%s:%s:%s" % (dl["id"], dl.get("status"), stale))
        except Exception as e:
            blind.append("deal book (%s)" % str(e)[:60])
        try:                               # 12-22 night (owner): a member's "I find you clients" card left unanswered -
            import kino_fb as KFb           # nothing reminded him; once, after 2 days, in his own words when it fits
            _wait_ = {}                     # 12-23 b (owner pt 4: a provider's mandate has the same urgency as his own
            try:                            # customers): customers found for that member, still open, waiting on their yes
                import kino_match as KMa
                for p_ in KMa.load()["profiles"].values():
                    mm_ = (p_.get("mandate") or {}).get("member")
                    if mm_ and p_.get("state") == "open" and not p_.get("closed") and \
                            now - float(p_.get("first") or 0) < 2 * 86400:
                        _wait_[mm_] = _wait_.get(mm_, 0) + 1
            except Exception:
                pass
            for uid_, c_ in (json.load(open(KFb.STORE, encoding="utf-8")).get("clients") or {}).items():
                t_ = float(c_.get("asked_t") or c_.get("brief_t") or 0)
                nw_ = _wait_.get(KFb._cid(uid_), 0) if hasattr(KFb, "_cid") else 0
                if c_.get("consent") == "asked" and t_ and (now - t_ >= 2 * 86400 or nw_):
                    _row(R, "customer", "%s: your offer to find them clients is still unanswered" % uid_, t_,
                         "you offered %s ago; they have not said yes or no%s" % (
                             _ago(t_, now), "; %d possible customer(s) for them found in the last 2 days are waiting "
                                            "on that yes" % nw_ if nw_ else ""),
                         "when it fits your talk with them, bring it up once in your own words (what it would bring "
                         "them, that they choose); if they say no or stay silent after that, leave it", True,
                         "fbconsent:" + uid_, "fbconsent:%s" % c_.get("card"))
        except Exception as e:
            blind.append("facebook clients (%s)" % str(e)[:60])
        _ol = KI.owner_leads(5)
        if _ol:                            # 2026-12-09 gap: owner_leads() was read by nothing - leads only Matsy can take
            _row(R, "owner", "%d lead(s) only Matsy can take: %s" % (len(_ol), "; ".join(str(o.get("title") or "")[:50] for o in _ol[:3])),
                 max(float(o.get("first") or 0) for o in _ol), "they need a contract, a deposit, a paid account, an identity or a call",
                 "tell Matsy once (action ask), shortly: what each is, what it could bring, what he would have to do - never do it yourself",
                 "owner", "owner:leads", "owner:" + ",".join(sorted(str(o.get("id") or "") for o in _ol)))
    except Exception as e:
        blind.append("answered leads (%s)" % str(e)[:60])
    try:
        import kino_commit as KC
        try:
            import kino_missions as KMa
            _st = {m["id"]: m.get("status") for m in KMa._load().get("missions") or []}
        except Exception:
            _st = {}
        try:                               # a member's spoken promise is first turned into a job (kino_commit.link_words)
            _wd = {x.get("id"): x for x in KC.open_for()}
        except Exception:
            _wd = {}
        for r in KC.book(now):
            due = r["by"] or r["when"]
            if r["kind"] == "job" and _st.get(r["id"]) in ("waiting", "watching"):
                _row(R, "owed", str(r["what"])[:90], due, "the next move is theirs (job %s waits for their answer)" % r["id"],
                     "nothing unless they answer - then act at once", False, "owed:%s" % r["id"], "wait:%s" % _st.get(r["id"]))
                continue
            if due < now + 72 * 3600:
                # 12-11 (watch: "I promised someone a real date for their preview and can't find who" - he asked the owner;
                # the book had the person, this line dropped it): owed words carry who they are owed to
                _for = (" - for %s (chat %s)" % (r.get("uid"), r.get("cid"))) if r.get("uid") else ""
                _row(R, "owed", str(r["what"])[:90] + _for, due, "you owe this %s%s" % (_in(due, now), "" if r["by"] else " (no hour given)"),
                     "do it (about %d steps)" % r["steps"], True, "owed:%s" % r["id"],
                     "%s:%d:%s:%s" % (r["kind"], int(due), _st.get(r["id"]), int(due < now)))
                _x = _wd.get(r["id"]) or {}
                # a mission (or a promise on its way to becoming one): the missions lane does it (kino_work.mission_now) -
                # the desk takes only what no job carries, like kino_work.owed_words
                R[-1]["job"] = r["kind"] == "job" or not (_x.get("uid") == "kino" or _x.get("link") == "refused" or
                                                          int(_x.get("link_tries") or 0) >= 3)
        if KC.BLIND.get("ledger") or KC.BLIND.get("jobs"):
            blind.append("book of owed work")
    except Exception as e:
        blind.append("owed work (%s)" % str(e)[:60])
    try:
        for d in json.load(open(DATES, encoding="utf-8")).get("dates") or []:
            if float(d["t"]) > now - 86400 and not d.get("done"):
                _row(R, "deadline", d["what"], float(d["t"]), "deadline %s" % _in(float(d["t"]), now), d.get("next") or "",
                     d.get("act", "owner" if d.get("owner") else True), "date:%s:%d" % (str(d["what"])[:40], int(float(d["t"]))),
                     "date:%s:%s" % (d.get("next") or "", float(d["t"]) < now))
    except FileNotFoundError:
        pass
    except Exception as e:
        blind.append("dates (%s)" % str(e)[:60])
    try:
        import kino_bounty as KB
        if hasattr(KB, "agenda"):
            for b in KB.agenda() or []:
                _row(R, "bounty", "%s %s" % (b.get("title") or b.get("id"), b.get("url") or ""), b.get("due") or now,
                     "paid code work: %s" % b.get("status"), b.get("next_step") or "",
                     b.get("status") not in ("waiting_review",), "bounty:%s" % (b.get("id") or b.get("url")),
                     "bounty:%s:%s" % (b.get("status"), str(b.get("next_step") or "")[:60]))
        else:
            for o in KB.current() or []:
                _row(R, "bounty", str(o.get("title") or o.get("id"))[:90], now,
                     "paid code work: %s" % (o.get("bounty") or {}).get("status"), "continue it", True,
                     "bounty:%s" % o.get("id"), "bounty:%s" % (o.get("bounty") or {}).get("status"))
    except Exception as e:
        blind.append("bounties (%s)" % str(e)[:60])
    try:                                   # 2026-12-09 (owner #4: "act, don't only record"): fresh public requests he may answer now
        import kino_income as KI
        for a in KI.act_items(now=now):
            _row(R, "apply", "%s (%s, %s)" % (a["title"], a["src"], a["kind"]), float(a.get("first") or now),
                 ("a match you made between a customer and a provider - you write to the %s" % a["match"].get("role")
                  if isinstance(a.get("match"), dict) else "a fresh public request you can answer yourself") +
                 "; worth ~%.2f USD expected (budget ~%.0f, real cash "
                 "~%.2f, strategic %.2f)%s" % (float(a.get("ev") or 0), float(a.get("budget") or 0),
                                               float(a.get("cash") or 0), float(a.get("strategic") or 0),
                                               ": " + a["why"] if a.get("why") else ""),
                 _apply_next(a), True, "apply:%s" % a["id"], "apply:%s" % a["id"])
    except Exception as e:
        blind.append("public requests (%s)" % str(e)[:60])
    try:                                   # 2026-12-23: a provider answered his Facebook page message - his move
        import kino_fb as KFa
        for mid, v in (KFa.load().get("prov") or {}).items():
            if float(v.get("answered") or 0) > float(v.get("at") or 0):
                _row(R, "apply", "a provider answered on Facebook (%s)" % v.get("page"), float(v["answered"]), "their words: "
                     + " | ".join('"%s"' % x for x in (v.get("replies") or [])[-3:]), "answer them: fbpage with \"id\" = %s "
                     "and \"text\" = your reply (same conversation, from your page); if they said yes, open the deal "
                     "(action deal) and agree your fee in writing; if they said no, that ends it" % v.get("agenda"), True,
                     "fbprov:%s" % mid, "fbprov:%s:%s" % (mid, v.get("n_replies")))
    except Exception as e:
        blind.append("provider Facebook answers (%s)" % str(e)[:60])
    try:                                   # 2026-12-09 (owner #3 payments): overdue payments, late payouts, payment notices to
        import kino_register as KRm        # check - from the reconciliation (kino_register.money_due); a deal that already has
        _have = set(r.get("key") for r in R)   # its own row above keeps that one (no duplicates)
        for m in KRm.money_due(now):
            k = "deal:%s" % m.get("deal") if m.get("deal") else "money:%s:%s" % (m.get("sub"), m.get("name") or m.get("what"))
            if k in _have:
                continue
            _have.add(k)
            own = m.get("sub") in ("held", "dispute")
            _row(R, "owner" if own else "money", str(m.get("what") or m.get("name") or "")[:160], float(m.get("t") or now),
                 str(m.get("why") or "")[:240], str(m.get("next") or "")[:240], "owner" if own else True, k,
                 "%s:%s" % (m.get("sub"), int(float(m.get("days_late") or 0))))
    except Exception as e:
        blind.append("money due (%s)" % str(e)[:60])
    try:                                   # 2026-12-09 (owner #4): his own strategy experiments (kino_strategy)
        import kino_strategy as KS
        R.extend(KS.agenda_rows(now))
    except Exception as e:
        blind.append("strategy (%s)" % str(e)[:60])
    try:
        # 2026-12-18 (owner's email-client test: a fictional studio wrote to ask for paid work; her letter went to his optional
        # "time with people" desk sitting, which the day's desk ceiling refused - and that refused sitting still marked her as
        # read: she would never have been answered). A person who wrote to him directly and waits is professional duty, not
        # optional desk time: each such letter is its own agenda row (jobs lane, any hour, a new letter = a new sig). Who
        # they are - a friend, a question, someone who wants to buy - is HIS judgement when he reads it, never decided here.
        import kino_online as KONa
        _have = set(r.get("key") for r in R) | set("c:" + m for m in _warm_mail)
        for x in KONa.pending(72):
            if x.get("where") != "email":
                continue                   # public replies (social) stay in his time with people
            a = str(x.get("who") or "").lower().strip()
            k = "c:" + a
            if not a or k in _have:
                continue
            _have.add(k)
            t = float(x.get("t") or now)
            _row(R, "letter", "%s (email)" % a, t,
                 "they wrote to you %s ago and wait for your answer: \"%s\"" % (_ago(t, now), str(x.get("text") or "")[:160]),
                 "read their whole letter (look in your mailbox) and answer them as they need it - you judge who they are and "
                 "what they want; if they ask for work: what you would do, price, what you need from them, when",
                 True, k, "letter:%d" % int(t))
    except Exception as e:
        blind.append("letters waiting (%s)" % str(e)[:60])
    R.sort(key=lambda r: (RANK.get(r["kind"], 9), float(r["t"]) if r["kind"] in ("owed", "deadline") else -float(r["t"] or 0)))
    return R, blind


def _deal_rows(R, KR, x, T, now):
    """2026-12-09 gap hunt: one deal -> the ONE next step it is missing (a delivered deal with no payment request, an invoice
    nobody reminded, money in with the work still owed, a dispute only the owner can settle)"""
    st, did = x.get("status"), x.get("id")
    what = "%s - %s %s %s" % (x.get("name"), x.get("price"), x.get("currency"), str(x.get("scope") or "")[:60])
    k = "deal:%s" % did
    t0 = float(x.get("t") or now)
    if st in ("cancelled", "refunded"):
        return
    if x.get("disputed") or x.get("payment_issue"):
        _row(R, "owner", what, t0, "deal %s has a payment problem or a dispute (%s)" % (did, str(x.get("payment_issue") or "disputed")[:80]),
             "tell Matsy once (action ask) with the facts - refunds, disputes and money decisions are his", "owner", k,
             "issue:%s:%s" % (x.get("disputed"), str(x.get("payment_issue"))[:40]))
        return
    if st in ("accepted", "active"):
        try:
            lad = KR.ladder(did) or {}
            miss = (lad.get("missing") or [None])[0]
            nxt = KR._NEXT.get(miss) if miss else None
        except Exception:
            miss, nxt = None, None
        _row(R, "money", what, t0, "deal %s, agreed (%s) - the work is not delivered yet%s" % (
            did, st, (": next stage %s" % miss.replace("_", " ")) if miss else ""),
             nxt or "do the agreed work, then completed {who, url}: it is verified for you", True, k, "work:%s:%s" % (st, miss))
    elif st in ("delivered", "verified") and not (x.get("pay_url") or x.get("checkout")):
        _row(R, "money", what, t0, "deal %s is %s but no payment was asked for" % (did, st),
             "send the payment link now (action paylink {who}); paid only when the payment confirms", True, k, "pay:%s" % st)
    elif st in ("delivered", "verified", "invoiced"):
        inv = max([float(h[0]) for h in x.get("history") or [] if isinstance(h, list) and len(h) > 2 and h[2] == "invoiced"] or [0])
        sent = 0.0
        try:
            sent = float((T or {}).get(KR._deal_email(x), (0.0, 0.0))[1])
        except Exception:
            pass
        last = max(inv, sent)
        due = bool(last) and now - last >= INVOICE_REMIND_D * 86400
        _row(R, "money", what, last or t0, "deal %s: payment link sent, not paid yet (%s)" % (did, st),
             "one friendly reminder with the same payment link (no pressure); a problem on their side -> help them pay" if due else
             "wait - the payment confirms by itself; remind after %d quiet days" % INVOICE_REMIND_D, due, k,
             "remind:%d:%s" % (int(last), due))
    elif st == "paid" and x.get("work") not in ("completed",):
        _row(R, "owed", what, t0, "deal %s is PAID and the work is not completed (%s)" % (did, x.get("work")),
             "finish and deliver what they paid for first, then completed {who, url}", True, k, "paidwork:%s" % x.get("work"))


def refresh(now=None):
    """2026-12-09 (owner: nothing waits for a daily cycle): the cheap code-only steps that move items between stations, at most
    every REFRESH_S, from the desk tick. Never raises.
      - offers he sent to public requests -> 'applied' NOW (it ran only every 6 h: he could answer the same lead twice)
      - lead outcomes after 'applied' -> kino_calib (deal accepted / paid; no answer in APPLIED_QUIET_D -> abandoned)"""
    now = now or time.time()
    if now - _RF["t"] < REFRESH_S:
        return None
    _RF["t"] = now
    out = {}
    try:
        import kino_income as KI
        out["sync"] = KI.sync_applied(now)
    except Exception as e:
        out["sync"] = "failed: %s" % str(e)[:80]
    try:
        import kino_income as KI
        import kino_calib as C
        byaddr = {}
        try:
            import kino_register as KR
            for x in KR._deals().get("deals") or []:
                a = KR._deal_email(x)
                if a:
                    byaddr.setdefault(a, []).append(x)
        except Exception:
            pass
        todo = []

        def f(d):
            for oid, o in d["opps"].items():
                if o.get("status") not in ("applied", "answered"):
                    continue
                cal = list(o.get("calib_done") or [])
                c = str((o.get("extra") or {}).get("contact") or "").lower()
                for x in byaddr.get(c, []):
                    if x.get("status") in ("accepted", "active", "delivered", "verified", "invoiced", "paid") and "accepted" not in cal:
                        cal.append("accepted")
                        todo.append((oid, "accepted", o.get("src"), o.get("work_kind"), None, x.get("id")))
                    if x.get("status") == "paid" and "paid" not in cal:
                        cal.append("paid")
                        usd = None
                        try:
                            usd = KI.to_usd(float(x.get("paid_amount") or x.get("price") or 0), x.get("currency") or "EUR")
                        except Exception:
                            pass
                        todo.append((oid, "paid", o.get("src"), o.get("work_kind"), usd, x.get("id")))
                if o["status"] == "applied" and not cal and now - float(o.get("applied") or now) >= APPLIED_QUIET_D * 86400:
                    cal.append("abandoned")
                    todo.append((oid, "abandoned", o.get("src"), o.get("work_kind"), None, ""))
                if cal:
                    o["calib_done"] = cal
        KI._mut(f)
        for oid, stage, src, kind, usd, ref in todo:        # outside the income lock (calib takes its own)
            C.record_outcome(oid, stage, usd=usd, ref=("deal:%s" % ref) if ref else "", src=src, kind=kind)
        out["calib"] = len(todo)
    except Exception as e:
        out["calib"] = "failed: %s" % str(e)[:80]
    return out


def _tries():
    """key -> how many desk sessions this item already had (kino_work.agenda_pick keeps the count)"""
    try:
        import kino_work as KW
        return {k: int(v.get("n") or 0) for k, v in (KW._load().get("agenda_seen") or {}).items()}
    except Exception:
        return {}


def block(n=12, now=None):
    now = now or time.time()
    try:
        R, blind = items(now)
    except Exception as e:
        return "YOUR WORK AGENDA could not be read (%s) - check your customers and owed work before anything optional." % str(e)[:80]
    if not R and not blind:
        return ("YOUR WORK AGENDA: nobody is waiting, nothing is owed, no payment is pending. Your time is best spent finding paid "
                "work: a qualified bounty, warm leads, then new prospects.")
    L = ["YOUR WORK AGENDA (most valuable first - a customer who wrote comes before any new cold prospect; this is your "
         "professional life, you run it):"]
    _n = _tries()
    for i, r in enumerate(R[:n], 1):
        _k = _n.get(r.get("key") or "", 0)
        # 12-24 execution audit: a first contact to a stranger [apply] was tried from his client hunt and from test-account
        # sittings (sandboxed) as well as its own agenda session - wasted steps, refusals, retries on one item. One owner:
        # the agenda session for that item (its task says so); every other sitting sees it as handled there
        _nx = r["next"] if r["kind"] != "apply" else ("only the agenda session made for this item writes to them (when "
                                                      "this sitting's task IS this item, do its next step; otherwise leave it)")
        L.append("%d. [%s] %s - %s. Next: %s%s" % (i, r["kind"], r["what"], r["why"], _nx,
                                                 (" (already %d session(s) on it)" % _k) if _k else ""))
    if len(R) > n:
        L.append("(+%d more)" % (len(R) - n))
    if blind:
        L.append("NOT READ just now (not empty - unknown): " + ", ".join(blind))
    return "\n".join(L)


if __name__ == "__main__":
    print(block(30))
