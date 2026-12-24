"""kino_route.py (2026-12-23 evening, owner: "Communication must be channel-independent ... Replace email-only and
platform-specific restrictions throughout the dispatcher with a universal contact-routing system based on verified,
appropriate channels and actual team capabilities").

ONE place decides how Kino may reach a business or a person, whatever platform the opportunity was found on:

  channels      every way of contact a verified page shows for that business (its own site, its listing): email, contact
                form, Facebook business page, WhatsApp Business, phone, a booking platform's messages, a public reply where
                their own post invites contact. Each one is recorded with the page that prints it and the words that invite it.
  who can send  Kino himself (email from his own address, public replies from his own Bluesky / Mastodon accounts), or a
                teammate whose OWN capability document declares the task type "provider_first_contact" with that channel
                (read every 10 min - Muse, Dot or any assistant that joins later; nothing here names one).
  choice        the fastest channel that is open; when it is not, the next one - no waiting for the owner. A channel nobody
                can use yet is recorded as such (what is missing, so a teammate can be asked to research another one).
  one history   every first contact goes through history(): one business = one conversation, whatever the channel. Its
                identities (website, emails, pages, phone) are pooled, so the same business is never contacted twice for the
                same request by a second channel, and a "stop" on any channel stops all of them.

What this never does: a guessed address (every detail is printed on a page he read), a private profile, a private person's
other accounts (only BUSINESS channels the business itself publishes), anything past a platform's own contact rules.
No model call here - only reads of what was verified and declared.
"""
import json
import os
import re
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))

# channel -> (who sends: "kino" or the teammate channel name a capability must declare, speed rank: lower = faster)
CHANNELS = {
    "email": ("kino", 1),
    "bsky_reply": ("kino", 2),
    "fedi_reply": ("kino", 2),
    "fb_page": ("facebook_page_message", 3),
    "ig_dm": ("instagram_dm", 3),    # 12-24: a provider who said yes in an Instagram DM is answered in that same thread
    "whatsapp": ("whatsapp_business_message", 3),
    "form": ("kino", 4),             # 12-23 night (owner: "Approved ... contact-form sending"): his own hand, kino_form
    "booking_message": ("booking_platform_message", 4),
    "phone": ("phone_call", 5),
}
# how a page's contact is called (the verify step's words, and the names teammates use) -> one channel name
ALIASES = {"email": "email", "facebook_page": "fb_page", "fb_page": "fb_page", "facebook": "fb_page",
           "form": "form", "contact_form": "form", "booking": "booking_message", "booking_message": "booking_message",
           "booking_platform": "booking_message", "whatsapp": "whatsapp", "whatsapp_business": "whatsapp",
           "phone": "phone", "telephone": "phone", "instagram": "ig_dm", "instagram_dm": "ig_dm", "ig_dm": "ig_dm"}
# the channels his own hands can carry out today (kino_agenda: email, skeet, toot, fbpage). A channel a teammate declares
# but Kino has no send path for yet stays closed, named in missing() - never sent as if it were an email
EXECUTABLE = ("email", "bsky_reply", "fedi_reply", "fb_page", "form", "ig_dm")
TEAM_TYPE = "provider_first_contact"
TEAM_OPEN = None                 # tests: {channel name: [agents]}
_TC = globals().get("_TC") or [0.0, {}]      # kept across reloads (kino_match reloads this module each wake)
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}")


def channel_of(name):
    return ALIASES.get(str(name or "").strip().lower(), "")


def team_channels(now=None):
    """-> {teammate channel name: [agents]} from the capability documents (each one declares what it may send)"""
    if TEAM_OPEN is not None:
        return TEAM_OPEN
    now = now or time.time()
    if now - _TC[0] < 600:
        return _TC[1]
    out = {}
    try:
        import kino_coordination as KC
        import kino_delegate as D
        for a, c in (D.capabilities(KC._bridge(), now) or {}).items():
            if c.get("why_not"):
                continue
            for t in c.get("task_types") or []:
                if str(t.get("type")) == TEAM_TYPE:
                    for ch in t.get("channels") or []:
                        out.setdefault(str(ch), []).append(a)
    except Exception:
        out = {}
    _TC[:] = [now, out]
    return out


def sender(channel, now=None):
    """-> "kino", a teammate's name, or "" (nobody can send on this channel today)"""
    who = (CHANNELS.get(channel) or ("", 9))[0]
    if who == "kino":
        return "kino"
    if not who:
        return ""
    ag = team_channels(now).get(who) or []
    return ag[0] if ag else ""


def _host(u):
    try:
        return urllib.parse.urlparse(str(u or "")).netloc.lower().removeprefix("www.")
    except Exception:
        return ""


def _key_of(p):
    """registry key -> (host, path): 'planity.com/nexy-hair-75012-paris' = one salon's page on a marketplace"""
    k = str(p.get("url") or "")[len("supplier:"):].strip().lower().removeprefix("www.").rstrip("/")
    h, _, rest = k.partition("/")
    return h, rest


def identities(p):
    """every public identity of one business: its site, printed emails, pages, phone digits.
    12-23 night (owner pt 3: "different providers on the same marketplace must remain separate businesses"): a business
    known by its page ON a shared site (a path under the host) is that page, never the whole host - and an address or form
    on the marketplace's own domain is the marketplace's, not theirs, so it identifies nobody"""
    out = set()
    if not isinstance(p, dict):
        return out
    url = str(p.get("url") or "")
    h, rest = _key_of(p) if url.startswith("supplier:") else ("", "")
    if h:
        out.add("site:" + (h + "/" + rest if rest else h))

    def shared(x):
        return bool(rest) and (x == h or x.endswith("." + h))
    for c in contacts(p):
        det, u = str(c.get("detail") or ""), str(c.get("url") or "")
        if c["channel"] == "email" and EMAIL_RE.fullmatch(det):
            if not shared(det.lower().rsplit("@", 1)[-1]):
                out.add("email:" + det.lower())
        elif c["channel"] in ("form", "booking_message") and u.startswith(("http://", "https://")):
            uh = _host(u)
            if not shared(uh):
                out.add("form:" + uh + urllib.parse.urlparse(u).path.rstrip("/").lower())
        elif c["channel"] == "fb_page" and (u or det):
            out.add("fb:" + (u or det).lower().rstrip("/"))
        elif c["channel"] in ("phone", "whatsapp"):
            dg = re.sub(r"\D", "", det)[-9:]
            if len(dg) == 9:
                out.add("tel:" + dg)
    return out


def contacts(p):
    """the verified channels on a registry profile: the main contact first, then the others its pages show"""
    out, seen = [], set()
    for c in [p.get("contact")] + list(p.get("contacts") or []):
        if not isinstance(c, dict):
            continue
        ch = channel_of(c.get("channel"))
        if not ch:
            continue
        k = (ch, str(c.get("detail") or "").strip().lower(), str(c.get("url") or "").strip().lower())
        if k in seen:
            continue
        seen.add(k)
        out.append(dict(c, channel=ch))
    return out


def options(p, opted=None, now=None, can=None):
    """registry profile -> every channel with its state, fastest first:
    [{channel, contact, note, open, by, why}] (open = someone may send there now)"""
    opted = opted or (lambda a: False)
    ap = p.get("approach") if isinstance(p.get("approach"), dict) else {}
    out = []
    for c in contacts(p):
        ch, det = c["channel"], str(c.get("detail") or "").strip()
        inv = c.get("invites") if isinstance(c.get("invites"), dict) else ap
        r = {"channel": ch, "contact": det, "url": str(c.get("url") or ""), "open": False, "by": "", "why": "",
             "rank": (CHANNELS.get(ch) or ("", 9))[1]}
        if ch == "email":
            if not EMAIL_RE.fullmatch(det):
                r["why"] = "no address printed"
        elif ch == "fb_page":
            import kino_suppliers as KS
            r["contact"] = KS.fb_norm(c.get("url") or det)
            if not r["contact"]:
                r["why"] = "no page address"
        elif ch == "ig_dm":
            r["contact"] = str(c.get("url") or det)
            if not r["contact"]:
                r["why"] = "no profile address"
        elif ch in ("form", "booking_message"):
            r["contact"] = str(c.get("url") or "")
            if not r["contact"].startswith(("http://", "https://")):
                r["why"] = "no page address"
        failed = (p.get("route_failed") or {}).get(ch) if isinstance(p.get("route_failed"), dict) else None
        if not r["why"] and failed and (not failed.get("contact") or failed.get("contact") == r["contact"]):
            r["why"] = "tried and failed: %s" % str(failed.get("why") or "")[:100]   # owner pt 2: the next channel
        if not r["why"] and not inv.get("ok"):
            r["why"] = "their page does not invite enquiries there"
        if not r["why"] and c.get("purpose") == "customer_support":
            r["why"] = "a customer-support door, not for an approach"      # 12-24 (Dot, Zenaba support form)
        if not r["why"] and (opted(r["contact"]) or any(opted(i.split(":", 1)[1]) for i in identities(p))):
            r["why"] = "they asked not to be contacted"
        if not r["why"] and ch not in EXECUTABLE:
            r["why"] = "no send path for %s in Kino yet" % ch
        if not r["why"]:
            r["by"] = (can or (lambda c: sender(c, now)))(ch)
            if not r["by"]:
                r["why"] = "nobody on the team can send on %s yet" % ch
        r["open"] = not r["why"]
        r["note"] = ("%s, printed on %s; their page invites it: \"%s\"" % (
            {"email": "their address", "fb_page": "their Facebook business page, linked from their own site",
             "form": "their contact form", "whatsapp": "their WhatsApp Business number", "phone": "their phone",
             "booking_message": "their booking page's messages"}.get(ch, ch),
            r["url"] or "their own site", str(inv.get("quote") or "")[:120]))
        out.append(r)
    out.sort(key=lambda r: (not r["open"], r["rank"]))
    return out


def best(p, opted=None, now=None, can=None):
    """-> (channel, contact, note) the fastest open channel, else None"""
    for r in options(p, opted, now, can):
        if r["open"]:
            return r["channel"], r["contact"], r["note"]
    return None


def missing(p, opted=None, now=None, can=None):
    """what is closed and why (for the teammates' research and his own view): [(channel, why)]"""
    return [(r["channel"], r["why"]) for r in options(p, opted, now, can) if not r["open"]]


def same_business(a, b):
    return bool(identities(a) & identities(b)) or (a.get("url") and a.get("url") == b.get("url"))


def history(matches, profiles, target, demand=None):
    """one business = one conversation: every offer already made to it (any channel, any duplicate record of it) ->
    [{match, demand, channel, contact, offered, sent, replied}] oldest first"""
    ids = identities(target)
    out = []
    for m in (matches or {}).values():
        if not m.get("offered") or m.get("to") != "provider":
            continue
        s = (profiles or {}).get(m.get("supply")) or {}
        if s.get("id") != target.get("id") and not (ids and ids & identities(s)):
            continue
        if demand is not None and m.get("demand") != demand:
            continue
        out.append({"match": m.get("id"), "demand": m.get("demand"), "channel": m.get("channel"),
                    "contact": m.get("contact"), "offered": m.get("offered"), "sent": m.get("sent"),
                    "replied": m.get("replied"), "cancelled": bool(m.get("cancelled"))})
    return sorted(out, key=lambda x: float(x.get("offered") or 0))


def found_line(target, other, demand_where=""):
    """pt 4: how he came to write to them, said naturally in his first message"""
    if target.get("src") == "registry":
        site = str(target.get("url") or "").split(":", 1)[-1]
        return ("HOW YOU FOUND THEM (say it simply in your first words, in their language): you found their business "
                "through its public pages (%s) while looking for someone for a real request %s; you write to them because "
                "that request fits what they offer." % (site, ("seen on %s" % demand_where) if demand_where else "you have"))
    return ("HOW YOU FOUND THEM (say it simply): you saw their public post on %s offering this kind of work, and you have a "
            "real request that fits." % (target.get("where") or "the web"))
