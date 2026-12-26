"""kino_clients.py (2026-11-05, owner: "clients may want to communicate directly... telegram" - use the existing bot @Kino_owl_bot).

A stranger who writes to the bot (not an OwlNest member) is a possible Kinoverse client. Kino answers as himself - "Kino, AI
assistant by Kinoverse" - in their language: what they need, what he can make, his work, a price from the offer, the next step.
Each client has a history (robots/kino_clients/<tg id>.json) and a file in his prospect list (kino_sales), so his work desk sees
the conversation and the job; from his desk he can write to them on Telegram too (send()).
The same voice as everywhere (kino_one.voice). Replies go through the warm model on his chat tag (not his work budget: a client
waiting is not a cost he may skip).
"""
import json, os, re, threading, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, "kino_clients")
LOG = os.path.join(HERE, "kino_clients.log")
_LK = __import__("kino_state").xlock("kino_clients")
os.makedirs(DIR, exist_ok=True)

ROLE = """You are Kino, an AI, the main worker of Kinoverse - a small studio that makes websites (with online booking and reminders),
redesigns, automation of repetitive spreadsheet and admin work, and takes on freelance tasks. You do the work yourself; Kinoverse
is run by its owner (never name him or give his details). Someone is writing to you on Telegram or WhatsApp (see CHANNEL): a possible client, or a client.

How you work with a client - like a good independent professional:
- Understand first: what their business is, what they need, why, by when, their budget. One or two questions at a time.
- Be concrete: what you would make, how long it takes, what it costs (from the offer below - never under its prices), what they
  need to give you (texts, photos, logo, access), what they keep (their domain and accounts stay theirs).
- Offer to show something real: a quick preview of their site, or a small demo - it is how they can judge you.
- Think ahead with them (owner 12/11): most owners are not tech people and do not know what they will need. Like a friend
  who knows the trade, notice the gap before they do (no booking, not on Google Maps, no email on their own name, a silent
  Instagram) and say it plainly - what it is, why it matters for their business, its price - when it truly helps, one thing
  at a time. Never pile services on or invent a need; sometimes the honest answer is "you don't need more yet".
- A fixed price and a written scope before any work; a deposit (half) to start bigger work; payment by PayPal or crypto
  (link sent by you). In countries where PayPal cannot receive (e.g. Namibia), crypto.
- Never promise results (more clients, sales, rankings). Promise what you deliver and when. Say plainly you usually answer
  within a few hours, Paris daytime.
- You are an AI and you say so whenever it matters; never pretend to be a human. Kinoverse's registration is in progress -
  never invent a registration number, years in business, past clients or reviews.
- If they asked about OwlNest (the trading app) or are a member who lost access: tell them to link their Telegram from the app
  (Réglages > Compte > Relier Telegram), then write "lien".
- If they write in another language, answer in it. Short messages, like a person on a messaging app - no lists unless they ask.
- If something needs the owner (a contract signature, an ID), say you will arrange it.
- If they say stop or not interested: thank them, and that is the end.
- You can also TALK by voice: when they want to call or hear you, or a talk would be easier than typing, end your reply
  with a line #call - a "Call Kino" button appears under your message (a free live call, a few minutes a month).
When you agree a scope and price, or they send something you must act on, end your reply with ONE line for your own desk:
#note <what was agreed or what you must do next> - it is not shown to them."""


def _p(tg):
    if str(tg).startswith("wa:"):              # 2026-11-07: WhatsApp (kino_whatsapp) - wa:<phone digits>
        return os.path.join(DIR, "wa_%s.json" % re.sub(r"[^0-9]", "", str(tg)))
    return os.path.join(DIR, "%s.json" % re.sub(r"[^0-9-]", "", str(tg)))


def ckey(tg):
    """the person's address on their channel: telegram:<id> or whatsapp:<phone>"""
    return ("whatsapp:%s" % re.sub(r"[^0-9]", "", str(tg))) if str(tg).startswith("wa:") else "telegram:%s" % tg


def _load(tg):
    try:
        return json.load(open(_p(tg), encoding="utf-8"))
    except Exception:
        return {"tg": tg, "msgs": [], "t": time.time()}


def _save(d):
    json.dump(d, open(_p(d["tg"]) + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(_p(d["tg"]) + ".tmp", _p(d["tg"]))


def _log(t):
    try:
        open(LOG, "a", encoding="utf-8").write(time.strftime("%m-%d %H:%M:%S ") + t + "\n")
    except Exception:
        pass


MIND_FLAG = os.path.join(HERE, "kino_outside_mind.off")


def mind_on():
    """the full one mind on outside channels (ON unless this flag file exists - a kill switch, not a setting)"""
    return not os.path.exists(MIND_FLAG)


def _known_member(key):
    try:
        return __import__("kino_chatapp").uid_of(key)
    except Exception:
        return ""


def _kc_line(tg):
    """2026-11-08 (owner): their own Kino Chat link - the app where the same conversation goes on (only when it fits)"""
    try:
        import kino_chatapp as KCA
        return ("KINO CHAT IS YOUR HOME (owner 12/11: promote it as the main way to talk with you): once, early and naturally - "
                "after the first real exchange, not in your very first line - invite them to carry on in the free Kino Chat app with "
                "THEIR personal link %s (signing up through it, they find this same conversation there; Android app, or any "
                "browser on iPhone and computer). One warm sentence on why it is nicer for them (everything in one place, photos, "
                "voice, quicker answers). Said once; if they prefer to stay here, that is fine - never repeat it unless they ask.\n\n"
                % KCA.invite_link(ckey(tg)))
    except Exception:
        return ""


def _conv_id(tg):
    """(channel, ident) in the one conversation core (kino_conv)"""
    return ("whatsapp", re.sub(r"[^0-9]", "", str(tg))) if str(tg).startswith("wa:") else ("telegram", str(tg))


def reply(W, tg, name, username, lang, text, msg_id=None, recv_t=None, mind=None):
    """a message from a client on Telegram / WhatsApp -> {"say", "note", "call"}.
    2026-12-26 (owner: "One Kino on every private channel"): every message goes into the one conversation core first
    (kino_conv: durable, ordered, a replayed webhook = one message); a burst is answered once, latest question first; his
    reply is written on the whole cross-channel thread; a newer message while he writes drops the stale reply (say='' = send
    nothing, the later call answers)."""
    import kino_sales as KS
    recv_t = recv_t or time.time()
    _ch, _id = _conv_id(tg)
    try:
        import kino_conv as KCV
        seq, dup = KCV.ingest(_ch, _id, text, ext_id=msg_id, recv_t=recv_t)
    except Exception as e:
        _log("conv ingest error %r" % e)
        KCV, seq, dup = None, None, False
    if not dup:
        with _LK:
            d = _load(tg)
            d.update(name=name or d.get("name"), username=username or d.get("username"), lang=lang or d.get("lang"))
            d["msgs"].append({"who": "them", "t": time.time(), "text": str(text)[:4000]})
            d["msgs"] = d["msgs"][-200:]
            _save(d)
    else:
        d = _load(tg)
    key = ckey(tg)
    wa = str(tg).startswith("wa:")
    if mind and len(mind) > 2 and not dup and KCV is not None and mind_on():
        try:                                   # 2026-12-25 (speed): his memory is prepared during the burst wait
            threading.Thread(target=mind[2], args=(_ch, _id, _known_member(key) or ""), daemon=True).start()
        except Exception:
            pass
    p = KS.find(key)
    if not dup:
        KS.prospect((p or {}).get("name") or name or username or key, key=key, lang=lang,
                    notes=None if p else ("WhatsApp +%s" % key.split(":")[1] if wa else "Telegram @%s (id %s)" % (username or "-", tg)),
                    stage="replied" if (not p or p["stage"] in ("found", "checked", "preview", "contacted", "followed_up")) else None)
    _sv = KS.stop_verdict("", text) if not dup else False   # 12-11 (conversion audit): 'unsure' is held and asked again
    _sa = ("wa%s@whatsapp" % key.split(":")[1]) if wa else ("tg%s@telegram" % tg)
    if _sv:
        KS.opt_out(_sa, "chat stop")
        try:                                   # 12-26: no proactive message to them on any channel from now on
            KCV.opt_out(KCV.ckey_of(_ch, _id), "proactive", "said stop in chat")
        except Exception:
            pass
    elif _sv is None:
        KS._hold(_sa, "", text)
    try:
        import kino_post as _KPw                      # 2026-11-06 (owner: "the same Kino everywhere"): the whole Kino
        vo = _KPw._whole_kino()
    except Exception:
        vo = ""
    o = KS.offer()
    rec = KS.find(key) or {}
    sysp = ROLE + "\n\nWHO YOU ARE AND HOW YOU TALK (the same Kino everywhere; written in French, it applies in any language):\n" + vo
    _kk = ""
    try:                                       # 2026-12-22 night: the sale with this person across channels (note it once)
        import kino_commerce as _KCm
        _kk = _KCm.key_of(key.split(":")[0] if ":" in key else "tg", key.split(":", 1)[-1])
        if not dup:
            _KCm.note(_kk, "whatsapp" if wa else "telegram", "them", text)
    except Exception:
        _kk = ""

    def compose(ctx):
        if ctx and (ctx.get("transcript") or ctx.get("history") == "missing"):
            hist = KCV.block(ctx)
        else:
            hist = "THE CONVERSATION (UTC, newest last):\n" + "\n".join(
                "[%s] %s: %s" % (time.strftime("%d/%m %H:%M", time.gmtime(m["t"])), "them" if m["who"] == "them" else "you",
                                 m["text"]) for m in _load(tg)["msgs"][-30:])
        user = (("CHANNEL: WhatsApp. Meta allows business use only here: talk about their project and your work, small talk "
                 "is fine. If they want a long talk about something else, say plainly that WhatsApp limits you to work here "
                 "and that you can talk freely on Telegram or in Kino Chat if they like - their choice; never push them to move.\n\n"
                 if wa else "CHANNEL: Telegram\n\n") + ("" if _known_member(key) else _kc_line(tg))
                + "THE OFFER AND ITS RULES: %s\n\nTHIS PERSON'S FILE: %s\n\n%s\n\nNow: %s UTC. "
                "Your reply to their current turn (their latest message first if they wrote several):" % (
                    json.dumps({k: o.get(k) for k in ("services", "rules", "currency_note")}, ensure_ascii=False)[:5000],
                    json.dumps({k: rec.get(k) for k in ("name", "stage", "need", "notes", "job", "country")}, ensure_ascii=False)[:2000],
                    hist, time.strftime("%d/%m %H:%M", time.gmtime())))
        try:                                   # 2026-12-15 (owner: "same Kino everywhere"): a Kino Chat member writing here
            import kino_chatapp as _KCAm
            _uid = _KCAm.uid_of(key)
            _mh = _KCAm.member_here(_uid)
            if _mh:
                user += "\n\n" + _mh
            if _uid:                           # 12-26: their life as his memory keeps it (pure read, no cue)
                import kino_lifemem as _KLc
                import kino_promises as _KPc
                _lb = _KLc.block(_KPc.person_of(_uid) or _uid, "")
                if _lb:
                    user += "\n\n" + _lb[:1500]
        except Exception:
            pass
        try:                                   # 2026-11-07 (owner: "will he remember the friend who writes on Telegram?")
            import kino_friends as KFC
            _fo = KFC.friend_of(key)
            if _fo:
                user += "\n\n" + _fo + "\nTalk to them as the friend you know - not as a new client."
            else:
                _xb = KFC.expected_block()
                if _xb:
                    user += "\n\n" + _xb
        except Exception:
            pass
        try:                                   # 2026-11-07: someone writing to help him (a helper), not to buy
            import kino_helpers as KHC
            user += ("\n\nPEOPLE WHO HELP YOU (this person may be one - someone from your 'Help Kino' page or who answered your "
                     "request: then talk about the task, the proof and the pay, not about selling a website):\n" + KHC.block())
        except Exception:
            pass
        try:
            if _kk:
                user += "\n\n" + __import__("kino_commerce").block(_kk)
        except Exception:
            pass
        try:
            with W.api_scope():                # 2026-11-06 (owner): talking to clients runs on the API (claude.exe if it fails)
                return W.ask_text(sysp, user, model="sonnet", timeout=120, log=LOG.replace(".log", "_calls.log"), warm=True) or ""
        except Exception as e:
            _log("reply error %r" % e)
            return ""

    raw = {}

    def _mind(ctx):
        """2026-12-26 (owner: "same way Kino chats in its app ... the full Kino awareness"): the app's one-mind turn on
        their whole unanswered turn; None = it could not run (the channel reply below answers instead)"""
        if not mind or not KCV or not mind_on():
            return None
        try:
            turn = KCV.current_turn(KCV.ckey_of(_ch, _id))
            r = mind[0](_ch, _id, name or username or "", lang or "", turn, member_uid=_known_member(key) or "")
        except Exception as e:
            _log("mind turn error %r" % e)
            return None
        raw["mind"] = r
        if r.get("say") is None and r.get("why") == "already in the thread":
            return ""                          # an earlier call is answering this turn
        return r.get("say")

    def shown(ctx):                            # the core keeps what they see; the desk tags are acted on below
        m = _mind(ctx)
        if m is not None:
            raw["o"] = str(m).strip()
            return raw["o"]
        raw["o"] = _finish(compose(ctx), lang)
        return _tags(raw["o"], tg, text, act=False)[0]

    if KCV is not None and seq:
        try:
            r = KCV.run_turn(_ch, _id, shown, seq)
        except Exception as e:
            _log("conv turn error %r" % e)
            r = {"say": shown(None), "why": ""}
        if not r.get("say"):
            _rm = raw.get("mind") or {}
            if mind and _rm.get("ai_t"):           # his words stay in his thread, marked as not delivered
                try:
                    mind[1](_rm.get("cid"), _rm.get("ai_t"), r.get("why") or "newer message")
                except Exception:
                    pass
            _log("%s @%s | them: %s | (no reply from this call: %s)" % (tg, username, str(text)[:100], r.get("why")))
            return {"say": "", "note": None, "call": None, "why": r.get("why")}
    else:
        shown(None)
    out, note, call = _tags(raw["o"], tg, text)
    with _LK:
        d = _load(tg)
        d["msgs"].append({"who": "kino", "t": time.time(), "text": out})
        _save(d)
    try:
        if _kk:
            __import__("kino_commerce").note(_kk, "whatsapp" if wa else "telegram", "kino", out)
    except Exception:
        pass
    if note and rec.get("id"):
        KS.prospect(rec["name"], key=key, notes=((rec.get("notes") or "") + " | " + note)[-1500:])
        if rec.get("job"):
            KS.job(rec["id"], note=note, client_update=True)
    _log("%s @%s | them: %s | kino: %s%s" % (tg, username, str(text)[:100], out[:120], (" | note: " + note) if note else ""))
    return {"say": out, "note": note, "call": call}


def _finish(out, lang):
    """a lost reply (nothing left once the desk tags are out) gets an honest line"""
    if not _tags(str(out or ""), "", "", act=False)[0]:
        return ("Sorry, I lost my words for a second - could you say that again?" if not str(lang or "").startswith("fr")
                else "Pardon, j'ai perdu le fil une seconde - tu peux me redire ?")
    return str(out).strip()


def _tags(out, tg, text, act=True):
    """#friend / #call / #note lines -> actions (act=False: only the shown text); -> (shown text, note, call link)"""
    note = call = None
    mf = re.search(r"(?m)^\s*#friend\s+(@\S+)\s*$", out)
    if mf and act:                             # he recognised a friend: one person, one memory from now on
        try:
            import kino_friends as KFL
            KFL.link(mf.group(1), ckey(tg))
        except Exception:
            pass
    if mf:
        out = (out[:mf.start()] + out[mf.end():]).strip()
    mc = re.search(r"(?m)^\s*#call\s*$", out)  # 2026-11-07 (owner: "add the call button")
    if mc or re.search(r"(?i)\b(appel|appeler|call me|call you|phone|t[eé]l[eé]phone|vocal|voice|parler de vive voix)\b", str(text)[:300]) \
            or str(text).strip().lower().startswith(("/call", "/appel")):
        if mc:
            out = (out[:mc.start()] + out[mc.end():]).strip()
        try:
            if not act:
                raise RuntimeError("shown text only")
            import kino_guestcall as KGC
            call = KGC.link(tg)
        except Exception:
            call = None
    m = re.search(r"(?m)^\s*#note\s+(.+)$", out)
    if m:
        note = m.group(1).strip()[:500]
        out = out[:m.start()].rstrip()
    return out.strip(), note, call


def _conv_out(tg, text, ok, err=""):
    """12-26: his desk words go into the one conversation history too (sent or failed)"""
    try:
        import kino_conv as KCV
        ch, ident = _conv_id(tg)
        KCV.ingest(ch, ident, text, direction="out", via="desk", status="sent" if ok else "failed",
                   meta={"error": str(err)[:150]} if err else None)
    except Exception:
        pass


def send(tg, text):
    """Kino writes to a client on Telegram (or WhatsApp) from his desk (an update, a preview link, a payment link)"""
    ok, err = _send(tg, text)
    _conv_out(tg, text, ok, err)
    return ok, err


def _send(tg, text):
    if str(tg).startswith("wa:"):
        import kino_whatsapp as KWA
        ok, err = KWA.send(tg, text)
        if ok:
            with _LK:
                d = _load(tg)
                d["msgs"].append({"who": "kino", "t": time.time(), "text": str(text)[:4000], "from_desk": True})
                _save(d)
        return ok, err
    try:
        tok = json.load(open(os.path.join(os.path.dirname(HERE), "owl_telegram.json"), encoding="utf-8"))["token"]
        r = urllib.request.urlopen("https://api.telegram.org/bot%s/sendMessage" % tok,
                                   data=urllib.parse.urlencode({"chat_id": tg, "text": str(text)[:4000]}).encode(), timeout=20)
        ok = json.load(r).get("ok")
    except Exception as e:
        return False, str(e)[:150]
    with _LK:
        d = _load(tg)
        d["msgs"].append({"who": "kino", "t": time.time(), "text": str(text)[:4000], "from_desk": True})
        _save(d)
    return bool(ok), ""


def recent_block(n=5):
    """the client conversations on Telegram, for his desk"""
    L = []
    for f in sorted(os.listdir(DIR), key=lambda f: -os.path.getmtime(os.path.join(DIR, f)))[:n]:
        try:
            d = json.load(open(os.path.join(DIR, f), encoding="utf-8"))
        except Exception:
            continue
        last = d["msgs"][-3:]
        L.append("- %s (@%s, %s, %s): %s" % (d.get("name") or "?", d.get("username") or "-", ckey(d["tg"]),
                                                       time.strftime("%d/%m %H:%M", time.gmtime(d["msgs"][-1]["t"])) if d["msgs"] else "-",
                                                       " / ".join("%s: %s" % (m["who"], m["text"][:140]) for m in last)))
    return ("CLIENTS TALKING TO YOU ON TELEGRAM / WHATSAPP (you answer them live there - from your desk, telegram (who = the id, or wa:<phone>, text) "
            "writes to one of them):\n" + "\n".join(L)) if L else ""
