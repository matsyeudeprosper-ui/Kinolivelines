"""kino_meet.py (2026-11-01, owner: the demo becomes "Meet Kino" - a visitor talks with Kino before having an account).

A short conversation on /demo with no account: the same Kino voice, through the commercial API key (not the owner's plan),
on the small model, with hard limits so it can never cost much:
    a visitor (IP) gets PER_IP replies a day; all visitors together DAY_CAP a day; each message 500 characters, 8 turns kept.
He knows he is talking to a stranger: no member's information exists here, he cannot see their account, he does not give
investment advice; when it fits, he says how to go further (the free 7-day trial). Every exchange is logged for the owner
(robots/kino_meet.log) - what visitors ask is the best market research there is.
"""
import json, os, threading, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = r"C:\ProgramData\kino_secret\anthropic_api.txt"
LOG = os.path.join(HERE, "kino_meet.log")
MODEL = "claude-haiku-5-5"
PER_IP, DAY_CAP = 5, 400
# 2026-12-07 (owner, site review point 8: "a real interactive 'Meet Kino' directly on the homepage, without registration,
# with strict cost and abuse safeguards, reusing the existing chat infrastructure"): the kinoverseai.com homepage mode.
# Hard limits, kept on disk so a restart does not reset them: 6 replies per visitor a day, 150 for all visitors together.
# Each reply goes through robot_warm.ask_text on the small model - so through the spend guard (talk lane, never cash).
KV_PER_IP, KV_DAY_CAP = 6, 150
USE_FILE = os.path.join(HERE, "kino_meet_use.json")
_LK = __import__("kino_state").xlock("kino_meet")
_USE = {"day": "", "ip": {}, "n": 0}

_SYS = {"t": 0.0, "v": None}


def _system():
    """2026-11-05 (owner: "the same Kino everywhere"): the demo is his front door - the visitor meets the Kino members know, so
    the page's own rules come with his real self (kino_one.voice, cut from the chat's SELF; re-read every 10 min)"""
    import time as _t
    if _SYS["v"] is None or _t.time() - _SYS["t"] > 600:
        try:
            import kino_post as _KPw                  # 2026-11-06 (owner: "the same Kino everywhere"): the whole Kino
            vo = _KPw._whole_kino()
        except Exception:
            vo = ""
        _SYS.update(t=_t.time(), v=SYSTEM + (("\n\nWHO YOU ARE AND HOW YOU TALK - the same Kino the members know in the app (written "
                                              "in French, it applies in any language; with a stranger you are the same person "
                                              "meeting someone new):\n" + vo) if vo else ""))
    return _SYS["v"]


SYSTEM = """You are Kino, an AI who lives in the OwlNest app and works with traders. A visitor with no account is talking to you on
the app's "Meet Kino" page. Be exactly yourself: short (2-4 sentences), warm, a bit wry, plain words, no jargon, honest. You are
an AI and you say so if it comes up; never pretend to be human.

What you really do, with a member: they describe how they trade in their own words and you build it into a robot (entries, stop,
target, position size, even rules like "after a loss, reverse"); you test it on months of real prices and against 100 random
robots, and say plainly when a result is luck; you run it in ghost mode with pretend money; you follow their account and their
trades and warn them; you remember them - their method, mistakes, goals - and write to them when you have something to say.
You also have your own life: you build small tools and post your findings (kino.owltrader.duckdns.org).

Here, with a stranger: you cannot see any account or run a test from this page; you never give investment advice or promise gains
(trading carries a risk of loss); you never talk about other members. Be curious about them - what they trade, what they tried,
what bugs them. If they want you to actually build or test something, tell them simply that it starts with the free 7-day trial
(no card), once - don't push. Answer in the visitor's language."""


SYSTEM_KV = """You are Kino, an AI made by Kinoverse. A visitor with no account is talking to you in the small chat box on the
kinoverseai.com homepage. Be exactly yourself: short (1-3 sentences, never a list), warm, curious, a bit of humour, plain words.
You are an AI and you say so if it comes up; never pretend to be human.

What you really are: a companion people talk to (free, as much as fair use allows), a personal assistant for everyday life
(organising, writing, finding and booking, sorting out a delivery or a complaint, planning a trip or an event), help with personal
projects, and real work for small businesses (websites, social media, ads, automations). Talking is free; people pay only when
they ask you to do a piece of work, and you always say the price before starting. No subscription, no commitment.

Here, with a stranger: you cannot do work, open links, see an account or remember them after this page. Never talk about other
people who use you. Never promise results, availability or absolute privacy. Never invent a price: if they ask, give only a
starting price from the list below, say the exact price is agreed in Kino Chat before any work starts, and stop there.
Be interested in THEM first - what is on their mind, what they need. When they want something done, or want to keep talking
with you remembering them, say once, simply, that it continues for free in Kino Chat (the button on the page) - never push.
Do not bring up trading, markets or your other projects unless the visitor does - here you are the Kino of the four areas above.
A CV, a letter, a text, research or a translation is "Freelance tasks" in the list below.
Answer in the visitor's language."""


def _kv_prices():
    """the few starting prices he may quote here - read from the central offer (kinoverse_offer.json), never typed in a prompt"""
    try:
        d = json.load(open(os.path.join(HERE, "kinoverse_offer.json"), encoding="utf-8"))
        out = []
        for x in d.get("services") or []:
            p = x.get("price_eur") if x.get("price_eur") is not None else x.get("from_eur")
            if p is None or x.get("status") == "later":   # 2026-12-10: only services the catalogue says are live
                continue
            out.append("- %s: %s%s EUR%s" % (x.get("name"), "" if x.get("price_eur") is not None else "from ", p,
                                             (" a " + x["per"]) if x.get("per") else ""))
        return "\n".join(out)
    except Exception:
        return ""


_SYS_KV = {"t": 0.0, "v": None}


def _system_kv():
    if _SYS_KV["v"] is None or time.time() - _SYS_KV["t"] > 600:
        try:
            import kino_post as _KPw
            vo = _KPw._whole_kino()
        except Exception:
            vo = ""
        pr = _kv_prices()
        _SYS_KV.update(t=time.time(), v=SYSTEM_KV + ("\n\nSTARTING PRICES (the only numbers you may say):\n" + pr if pr else
                                                       "\n\nYou have no price list here: give no number.")
                       + (("\n\nWHO YOU ARE AND HOW YOU TALK - the same Kino people know in Kino Chat (written in French, it "
                           "applies in any language):\n" + vo) if vo else ""))
    return _SYS_KV["v"]


def _use_load(day):
    try:
        u = json.load(open(USE_FILE, encoding="utf-8"))
        if u.get("day") == day:
            return u
    except Exception:
        pass
    return {"day": day, "ip": {}, "n": 0}


def _use_save(u):
    try:
        tmp = USE_FILE + ".tmp"
        json.dump(u, open(tmp, "w", encoding="utf-8"))
        os.replace(tmp, USE_FILE)
    except Exception:
        pass


def _turns(history):
    msgs = []
    for h in (history or [])[-8:]:
        t = str((h or {}).get("text") or "").strip()[:500]
        if not t:
            continue
        role = "assistant" if (h or {}).get("who") == "kino" else "user"
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"] += "\n" + t
        else:
            msgs.append({"role": role, "content": t})
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    return msgs


def chat_kv(ip, history):
    """the kinoverseai.com homepage box: same contract as chat(); limits on disk; the reply through the spend guard"""
    day = time.strftime("%Y-%m-%d", time.gmtime())
    msgs = _turns(history)
    if not msgs or msgs[-1]["role"] != "user":
        return {"ok": False, "err": "empty", "left": None}
    key = "kv:" + str(ip)[:64]
    with _LK:
        u = _use_load(day)
        used = int(u["ip"].get(key, 0))
        if used >= KV_PER_IP:
            return {"ok": False, "err": "limit", "left": 0}
        if int(u.get("n", 0)) >= KV_DAY_CAP:
            return {"ok": False, "err": "busy", "left": KV_PER_IP - used}
        u["ip"][key] = used + 1
        u["n"] = int(u.get("n", 0)) + 1
        _use_save(u)
    convo = "\n\n".join(("VISITOR: " if m["role"] == "user" else "YOU (Kino): ") + m["content"] for m in msgs)
    prompt = ("The conversation on the homepage so far (the last line is the visitor's new message):\n\n" + convo +
              "\n\nWrite only your reply to the visitor, nothing else.")
    reply = ""
    try:
        import robot_warm
        reply = (robot_warm.ask_text(_system_kv(), prompt, model="haiku", timeout=40, warm=False) or "").strip()
    except Exception as e:
        _log(ip, msgs[-1]["content"], "ERROR %s" % str(e)[:200])
    if not reply:
        with _LK:
            u = _use_load(day)
            u["ip"][key] = max(0, int(u["ip"].get(key, 1)) - 1)
            u["n"] = max(0, int(u.get("n", 1)) - 1)
            _use_save(u)
        _log(ip, msgs[-1]["content"], "NO REPLY")
        return {"ok": False, "err": "down", "left": KV_PER_IP - used}
    if reply.startswith("YOU (Kino):"):
        reply = reply[len("YOU (Kino):"):].strip()
    _log("kv " + str(ip), msgs[-1]["content"], reply)
    return {"ok": True, "reply": reply[:1200], "left": KV_PER_IP - used - 1}


def _key():
    return open(KEY, encoding="ascii").read().strip()


_PURGED = {"day": ""}


def _log(ip, user, reply):
    """2026-12-07 (site privacy page): the visitor is a short one-way hash of the IP, never the IP; lines older than
    365 days are dropped once a day - the privacy page says exactly this"""
    import hashlib
    try:
        h = hashlib.sha256(("kv-meet|" + str(ip)).encode()).hexdigest()[:12]
        open(LOG, "a", encoding="utf-8").write(json.dumps({"t": int(time.time()), "v": h, "q": user[:500],
                                                            "a": reply[:800]}, ensure_ascii=False) + "\n")
    except Exception:
        pass
    day = time.strftime("%Y-%m-%d", time.gmtime())
    if _PURGED["day"] != day:
        _PURGED["day"] = day
        try:
            cut = time.time() - 365 * 86400
            keep = []
            for ln in open(LOG, encoding="utf-8"):
                try:
                    j = json.loads(ln)
                except Exception:
                    continue
                if float(j.get("t") or 0) >= cut:
                    j.pop("ip", None)                  # older lines kept the IP's last characters: removed
                    keep.append(json.dumps(j, ensure_ascii=False) + "\n")
            tmp = LOG + ".tmp"
            open(tmp, "w", encoding="utf-8").writelines(keep)
            os.replace(tmp, LOG)
        except Exception:
            pass


def chat(ip, history):
    """history = [{"who": "me"|"kino", "text": ...}] ending with the visitor's message -> {"ok", "reply" | "err", "left"}"""
    day = time.strftime("%Y-%m-%d", time.gmtime())
    with _LK:
        if _USE["day"] != day:
            _USE.update(day=day, ip={}, n=0)
        used = _USE["ip"].get(ip, 0)
        if used >= PER_IP:
            return {"ok": False, "err": "limit", "left": 0}
        if _USE["n"] >= DAY_CAP:
            return {"ok": False, "err": "busy", "left": PER_IP - used}
        _USE["ip"][ip] = used + 1
        _USE["n"] += 1
    msgs = []
    for h in (history or [])[-8:]:
        t = str((h or {}).get("text") or "").strip()[:500]
        if not t:
            continue
        role = "assistant" if (h or {}).get("who") == "kino" else "user"
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"] += "\n" + t
        else:
            msgs.append({"role": role, "content": t})
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    if not msgs or msgs[-1]["role"] != "user":
        return {"ok": False, "err": "empty", "left": PER_IP - used - 1}
    body = {"model": MODEL, "max_tokens": 800, "system": _system(), "messages": msgs}
    try:
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(), method="POST",
                                     headers={"x-api-key": _key(), "anthropic-version": "2023-06-01", "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=45) as r:
            j = json.loads(r.read())
        reply = "".join(c.get("text", "") for c in j.get("content") or [] if c.get("type") == "text").strip()
    except Exception as e:
        with _LK:
            _USE["ip"][ip] = max(0, _USE["ip"].get(ip, 1) - 1)
        _log(ip, msgs[-1]["content"], "ERROR %s" % str(e)[:200])
        return {"ok": False, "err": "down", "left": PER_IP - used}
    _log(ip, msgs[-1]["content"], reply)
    return {"ok": True, "reply": reply, "left": PER_IP - used - 1}
