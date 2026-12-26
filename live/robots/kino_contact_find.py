"""kino_contact_find.py (2026-12-19, owner: "when Kino discovers a genuine hot or warm lead without an immediately usable
contact method, he should independently investigate publicly available professional sources, official websites and related
hiring announcements to find an authorised way to reach that buyer").

For every confirmed lead in the ONE ledger (kino_demand.json leads - his own search, the stream, Dot and Muse alike):
  reach.state = "contactable"  a usable door is already there: a public reply where he has an account (Bluesky, Mastodon),
                               or an address / form / apply link printed for that purpose on the request itself, checked
                               at its source.
              = "discovered"   none was there; he researched public professional sources and found one that (a) is printed
                               on a page he fetched, (b) belongs to the same business or person, (c) suits this request.
              = "unreachable"  nothing authorised found (yet) - retried once a day, at most twice.
How he researches (his model decides each step, nothing is decided by word lists): the author's public profile (and the
links it shows), the request page, a few public web searches (kino_web.search: free), then pages of the official site.
Every page: plain GET, robots.txt obeyed, no login (kino_source_check.fetch). Research size follows the stakes: hot first,
more steps for a bigger mission.
NEVER: a guessed or pattern-built email (an address must be printed on a page he fetched), private-data harvesting (only
contact points published for business/professional use), a private/direct message as the door, anything sent from here.
release (12-19, owner yes to: "outreach on for confirmed hot leads only, through a door Kino verified himself; at most 5 new
contacts a day, one message per lead, honest, a 'reply stop' line; no emailing clients found on a job board; the hunt's own
budget"): a confirmed HOT lead whose door he verified (an email printed on the request page or on the business's own page,
or a public reply where he has an account) goes to his agenda as ONE offer (kino_income lead -> act_items), at most
RELEASE_PER_DAY a day. A door found off the board needs off_board_ok True (his reading of that site's rules). Forms and
apply links stay recorded only (no tool of his fills them). He writes the message himself.
12-23 night (owner: "Approved. Implement autonomous contact-form sending ... through appropriate public business enquiry
forms"): a discovered FORM with off_board_ok True is now a door (kino_match.door -> kino_form, his own hand). Apply links
stay recorded only (a job application is not an enquiry).
"""
import json
import os
import re
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "kino_contact_find.log")
PER_ROUND = 3                    # leads researched per demand round (15 min)
RETRY_S = 24 * 3600
TRIES = 2
RELEASE_AGE_S = 24 * 3600        # 2026-12-22: the original post must be under a day old when he is handed it
KEEP_S = 3 * 86400               # a lead older than this is not researched any more (the request has moved on)
DOORS = ("email", "form", "apply_link", "public_reply")      # never "dm" / "phone": no unsolicited private messages
OWN_ACCOUNTS = ("bluesky", "mastodon")                       # where a public reply is a door he can actually use
RELEASE = True                   # 12-19 owner yes: verified-door hot leads may reach his agenda (False = record only)
RELEASE_PER_DAY = 5              # new contacts a day from this step (rolling 24 h)
# 12-19 eve: the owner's switches live in a small file read every round (no restart to change them):
#   release              - this step may put offers on his agenda at all
#   partner_release      - leads brought by Muse / Dot (via radar) may be offered too
#   off_board_with_email - a request seen on a login platform may be answered at the email he found printed on the buyer's own
#                          site (owner 12-19: "okay to contact outside the platform, Kino just needs to be notified")
GATES = os.path.join(HERE, "kino_outreach_gates.json")
GATE_DEFAULTS = {"release": True, "partner_release": False, "off_board_with_email": False}


def gates():
    g = dict(GATE_DEFAULTS)
    try:
        g.update({k: v for k, v in json.load(open(GATES, encoding="utf-8")).items() if k in g and isinstance(v, bool)})
    except Exception:
        pass
    return g

STEP_SYS = (
    "You are Kino. A buyer posted a request you could fulfil, but there is no usable way to answer them yet. Find an "
    "AUTHORISED way to reach this buyer from public professional sources only: their public profile and the links it shows, "
    "the request page, their business's official website (contact page, imprint / legal notice, about page), and related "
    "public hiring announcements by the same business. Rules: only a contact point the business or person published FOR "
    "being contacted about work; never guess or construct an email address; never a private/direct message; never personal "
    "data they did not publish for business; no login-only pages.\n"
    "Each turn you see the evidence gathered so far (pages with their LINKS). Answer ONLY one JSON object, either\n"
    "{\"next\": {\"fetch\": [up to 3 page addresses from the evidence links or search results], \"search\": [up to 2 web "
    "searches]}, \"why\": \"\"}\n"
    "or, when you are done or out of steps,\n"
    "{\"done\": {\"found\": true|false, \"channel\": \"email|form|apply_link|public_reply\", \"detail\": \"the address or "
    "link exactly as printed\", \"printed_on\": \"the page address where it is printed\", \"business\": \"who it belongs "
    "to\", \"same_buyer\": true|false|null, \"same_buyer_evidence\": \"what ties it to the author of the request\", "
    "\"appropriate\": true|false|null, \"off_board_ok\": true|false|null, \"why\": \"one short line\"}}\n"
    "off_board_ok: may this buyer be contacted at that door about THIS request without breaking the rules of the site where "
    "the request was posted? true when that site is the buyer's own page, or a public post/forum that does not forbid it; "
    "false when it is a freelance marketplace or job board whose terms keep client contact on the platform; null if you "
    "cannot tell.")


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _ask(system, user):
    import kino_demand as KD
    import robot_warm as W
    raw = W.ask_text(system, user, model="sonnet", timeout=120, log=KD.LOG, warm=False) or ""
    i = raw.find("{")
    try:
        return json.JSONDecoder().raw_decode(raw[i:])[0] if i >= 0 else None
    except Exception:
        return None


# --------------------------------------------------------------------------------------------- what is already there
def immediate(r):
    """-> (channel, detail) when the lead already carries a usable door, else None"""
    ctx, sc = r.get("ctx") or {}, r.get("source_check") or {}
    ch = r.get("channel") or {"bluesky": "bsky_reply", "mastodon": "fedi_reply"}.get(r.get("where"), "")
    if ch in ("bsky_reply", "fedi_reply") and ctx.get("contact_ok") is True and r.get("where") in OWN_ACCOUNTS:
        return "public_reply", r.get("url")
    if ch == "email" and "@" in str(r.get("contact") or "") and not r.get("radar_by"):
        return "email", r["contact"]                                   # printed in the post itself (his own find)
    det = str(sc.get("contact_detail") or "").strip()
    if sc.get("status") == "ok" and sc.get("contact_ok") is True and (
            (sc.get("contact_method") == "email" and "@" in det and " " not in det)
            or (sc.get("contact_method") in ("form", "apply_link") and det.startswith(("http://", "https://"))
                and _host(det) != _host(r.get("radar_url") or r.get("url")))):     # the board's own form needs an account there
        return sc["contact_method"], det                               # printed on the source page, checked there
    if sc.get("status") == "teammate_verified" and sc.get("contact_ok") is True and sc.get("contact_by") and (
            (sc.get("contact_method") == "email" and "@" in det and " " not in det)
            or (sc.get("contact_method") == "apply_link" and det.startswith(("http://", "https://"))
                and _host(det) != _host(r.get("radar_url") or r.get("url")))):
        # 2026-12-22 (owner pt 1, StoryFlex): a page behind a login he cannot open, read by a teammate minutes before, who
        # verified the door printed in the post itself - their evidence, kept with who/when (the platform gates still apply)
        return sc["contact_method"], det
    # 12-19: "log in and send a proposal" on a board where he has no account is not a door he can use -> research
    return None


def held(r):
    """2026-12-22 (owner pt 1: "hold requests only for genuine unresolved eligibility or permission issues"): a lead whose
    teammate already read the page he cannot open -> (why) when the door they verified is one he cannot use himself, so no
    page research is wasted on a login wall. None when there is nothing to hold for."""
    sc = r.get("source_check") or {}
    if sc.get("status") != "teammate_verified" or immediate(r):
        return None
    m, det = sc.get("contact_method"), str(sc.get("contact_detail") or "")[:120]
    if m == "whatsapp":
        return ("the only door %s verified is a WhatsApp link (%s) - you have no WhatsApp line; a teammate who has one, or "
                "the owner, decides" % (sc.get("by") or "the teammate", det))
    if m and sc.get("contact_ok") is not True:
        return "%s found a %s door (%s) but did not mark it contactable lately - ask them to confirm" % (sc.get("by"), m, det)
    if not m:
        return ("%s read the post but no door printed in it (%s) - ask them for the contact the post itself allows"
                % (sc.get("by") or "the teammate", det or "none given"))
    return None


def _host(u):
    h = (urllib.parse.urlparse(str(u or "")).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def bucket(r):
    rc = r.get("reach") or {}
    return rc.get("state") or ("contactable" if immediate(r) else "")


# --------------------------------------------------------------------------------------------- evidence
def _links(h, base):
    """structural only: the page's links (href + their visible text) so his model can choose where to look next"""
    import kino_web as W
    out, seen = [], set()
    for m in re.finditer(r'(?is)<a\b[^>]*href\s*=\s*["\']([^"\']+)["\'][^>]*>(.*?)</a>', h or ""):
        u = urllib.parse.urljoin(base, m.group(1).strip())
        if u in seen or not u.startswith(("http://", "https://", "mailto:")):
            continue
        seen.add(u)
        out.append("%s -> %s" % (W._text(m.group(2))[:60] or "-", u[:200]))
        if len(out) >= 60:
            break
    return out


def _page(url, opener=None):
    """-> evidence block {url, ok, text, links, raw} via the source checker's permitted fetch (robots.txt, no login)"""
    import kino_source_check as SC
    import kino_web as W
    if url.startswith("mailto:"):
        return None
    try:
        if not SC.robots_ok(url, opener):
            return {"url": url, "ok": False, "why": "robots.txt does not allow it", "text": "", "links": [], "raw": ""}
        h, ct, final = (opener or SC._open)(url)
    except Exception as e:
        return {"url": url, "ok": False, "why": str(e)[:80], "text": "", "links": [], "raw": ""}
    txt = W._text(h) if "html" in ct or "<html" in h[:500].lower() else h
    return {"url": final, "ok": True, "text": txt[:3500], "links": _links(h, final), "raw": (txt + "\n" + h)[:400_000]}


def _profile(r, opener=None):
    """the author's public profile on the platform where they posted (bio + the links it shows)"""
    import kino_demand as KD
    try:
        if str(r.get("url", "")).startswith("at://"):
            did = r["url"].split("/")[2]
            p = KD._xget("app.bsky.actor.getProfile?actor=" + urllib.parse.quote(did))
            t = "BLUESKY PROFILE @%s (%s): %s" % (p.get("handle"), p.get("displayName") or "", p.get("description") or "")
            return {"url": "https://bsky.app/profile/%s" % p.get("handle"), "ok": True, "text": t,
                    "links": ["%s" % u for u in re.findall(r"https?://\S+", p.get("description") or "")], "raw": t}
        m = re.match(r"https?://([^/]+)/@[^/]+/(\d+)$", str(r.get("url") or ""))
        if m:
            import kino_source_check as SC
            import kino_web as W
            s = json.loads((opener or SC._open)("https://%s/api/v1/statuses/%s" % m.groups(), accept="application/json")[0])
            a = s.get("account") or {}
            fields = ["%s: %s%s" % (f.get("name"), W._text(f.get("value") or ""), " (link verified by the server)" if f.get("verified_at")
                                    else "") for f in a.get("fields") or []]
            t = "MASTODON PROFILE @%s (%s): %s\nFIELDS: %s" % (a.get("acct"), a.get("display_name"), W._text(a.get("note") or ""),
                                                             "; ".join(fields))
            return {"url": a.get("url"), "ok": True, "text": t, "links": re.findall(r'href="([^"]+)"', json.dumps(a.get("fields"))),
                    "raw": t + json.dumps(a.get("fields") or [])}
    except Exception as e:
        return {"url": r.get("url"), "ok": False, "why": str(e)[:80], "text": "", "links": [], "raw": ""}
    return None


def steps_for(r):
    """research size follows the stakes: hot first; more steps for a bigger mission"""
    try:
        v = float(r.get("budget_stated") or 0) or float(r.get("catalogue_eur") or 0) or 50.0
    except Exception:
        v = 50.0
    return min(5, 2 + (r.get("klass") == "confirmed_hot") + (v >= 150) + (v >= 400))


def _show(ev, results):
    out = []
    for e in ev:
        out.append("PAGE %s%s\n%s\nLINKS:\n%s" % (e["url"], "" if e["ok"] else " (NOT READABLE: %s)" % e.get("why"), e["text"][:2500],
                                               "\n".join(e["links"][:40]) or "-"))
    for q, res in results:
        out.append("SEARCH \"%s\":\n%s" % (q, "\n".join("- %s | %s | %s" % (x["title"], x["url"], x["snippet"][:160]) for x in res) or "- nothing"))
    return "\n\n".join(out)


def research(r, ask=None, opener=None, search=None):
    """-> reach dict (state discovered / unreachable) with its evidence trail"""
    import kino_web as W
    ask, search = ask or _ask, search or W.search
    ev, results, trail = [], [], []
    prof = _profile(r, opener)
    if prof:
        ev.append(prof)
    if r.get("where") not in OWN_ACCOUNTS and (r.get("radar_url") or str(r.get("url", "")).startswith("http")):
        pg = _page(r.get("radar_url") or r["url"], opener)
        if pg:
            ev.append(pg)
    head = ("REQUEST (%s, %s, by %s): %s\nWHAT WAS KNOWN: %s\n" % (
        r.get("where"), r.get("lang") or "?", r.get("who") or "?", str(r.get("text") or "")[:900],
        json.dumps({k: r.get(k) for k in ("service", "budget_stated", "country") if r.get(k)}, ensure_ascii=False)))
    n = steps_for(r)
    done = None
    for k in range(n):
        last = k == n - 1
        res = ask(STEP_SYS, head + "STEP %d of %d%s\n\nEVIDENCE SO FAR:\n%s" % (k + 1, n, " - LAST STEP: answer done" if last else "",
                                                                            _show(ev, results)))
        if not isinstance(res, dict):
            return {"state": "unreachable", "why": "his reading was refused (budget)", "steps": k, "trail": trail, "retry": True}
        if res.get("done") or last:
            done = res.get("done") or {}
            break
        nx = res.get("next") or {}
        for q in (nx.get("search") or [])[:2]:
            try:
                results.append((str(q)[:200], search(str(q)[:200], 6)))
                trail.append("search: " + str(q)[:100])
            except Exception:
                pass
        for u in (nx.get("fetch") or [])[:3]:
            u = str(u).strip()
            if u.startswith(("http://", "https://")) and all(u != e["url"] for e in ev):
                pg = _page(u, opener)
                if pg:
                    ev.append(pg)
                    trail.append(("read: " if pg["ok"] else "not readable: ") + u[:120])
    return verify(done or {}, ev, n, trail, _host(r.get("radar_url") or r.get("url")))


def verify(d, ev, n, trail, board=""):
    """the facts he states are checked against what was actually fetched - no printed proof, no door"""
    base = {"steps": n, "trail": trail[-12:], "business": str(d.get("business") or "")[:120],
            "evidence": str(d.get("same_buyer_evidence") or "")[:240], "why": str(d.get("why") or "")[:200],
            "off_board_ok": d.get("off_board_ok") if d.get("off_board_ok") in (True, False) else None}
    if not d.get("found"):
        return dict(base, state="unreachable")
    ch, det, on = str(d.get("channel") or ""), str(d.get("detail") or "").strip(), str(d.get("printed_on") or "").strip()
    page = next((e for e in ev if e["ok"] and e["url"].rstrip("/") == on.rstrip("/")), None)
    if ch not in DOORS:
        return dict(base, state="unreachable", why="not an allowed door (%s)" % ch[:20])
    if d.get("same_buyer") is not True or d.get("appropriate") is not True:
        return dict(base, state="unreachable", why="not shown to be the same buyer / not suitable: " + base["why"])
    if not page or not det:
        return dict(base, state="unreachable", why="the door is not printed on a page he read")
    if ch == "email":
        mail = det.lower().replace("mailto:", "")
        if mail not in page["raw"].lower():
            return dict(base, state="unreachable", why="that email is not printed on the page (never guessed)")
    elif ch in ("form", "apply_link"):
        if board and _host(det) == board:
            return dict(base, state="unreachable", why="the job board's own form needs an account there")
        if not det.startswith(("http://", "https://")) or not (det in page["raw"] or any(det in l for l in page["links"])
                                                              or det.rstrip("/") == page["url"].rstrip("/")):
            return dict(base, state="unreachable", why="that link is not on the page")
    elif ch == "public_reply":
        return dict(base, state="unreachable", why="a public reply where he has no account is not a door he can use")
    return dict(base, state="discovered", channel=ch, detail=det[:200], printed_on=page["url"])


# --------------------------------------------------------------------------------------------- the round
def inter(r):
    """12-19 (owner pt 1: "make direct execution, supplier matchmaking and managed subcontracting first-class commercial
    opportunity types"): a request rejected ONLY because nothing he sells himself fits, that his own reading
    (kino_coordination.reconsider) judged viable as intermediary work -> that reading, else None"""
    im = r.get("intermediary") or {}
    import kino_demand as KD
    if r.get("klass") == "rejected" and r.get("klass_why") in getattr(KD, "OUTSIDE_WHYS", ("nothing he sells fits",)) \
            and im.get("viable") is True and str(im.get("mode") or "none") != "none":
        return im
    return None


def _alive(r, now):
    """12-23 night (owner pt 4: freshness is a priority, not an expiry) - kino_demand.alive, when the running copy has it"""
    import kino_demand as KD
    return bool(getattr(KD, "alive", None) and KD.alive(r, now))


def wanted(r):
    return str(r.get("klass") or "").startswith("confirmed") or bool(inter(r))


def due(leads, now):
    out = []
    for u, r in leads.items():
        if not wanted(r) or (now - float(r.get("found") or 0) > KEEP_S and not _alive(r, now)):
            continue
        if r.get("research_only") or r.get("contact_route") == "research_only":
            continue                                 # 12-26: a read-only source's lead is never researched for a door
        rc = r.get("reach") or {}
        if rc.get("state") in ("contactable", "discovered", "held"):
            continue
        if rc.get("state") == "unreachable" and (int(rc.get("tries") or 0) >= TRIES or now - float(rc.get("at") or 0) < RETRY_S):
            continue
        out.append((u, r))
    def vk(r):
        try:
            return float(r.get("budget_stated") or 0) or float(r.get("catalogue_eur") or 0)
        except Exception:
            return 0.0
    # the buyer's door first (owner pt 3): a hot request of his own, then intermediary work, then the rest
    return sorted(out, key=lambda x: (x[1].get("klass") != "confirmed_hot", not inter(x[1]), -vk(x[1]),
                                      -float(x[1].get("found") or 0)))


def round_(now=None, store=None, ask=None, opener=None, search=None, per_round=PER_ROUND):
    import kino_demand as KD
    now = now or time.time()
    leads = KD._j(store).get("leads") or {}
    marks, done = {}, []
    for u, r in leads.items():                       # the doors already there: recorded, no research, no cost
        rc0 = r.get("reach") or {}
        # 12-22 (owner pt 2): a lead judged again on a teammate's new evidence is looked at again (its old mark is older)
        fresh_ev = float((r.get("source_check") or {}).get("verified_at") or 0) > float(rc0.get("at") or 0)
        if wanted(r) and (not rc0 or (fresh_ev and rc0.get("state") != "contactable")):
            im = immediate(r)
            if im:
                marks[u] = {"state": "contactable", "channel": im[0], "detail": str(im[1])[:200], "at": now,
                            "by": (r.get("source_check") or {}).get("contact_by") or "him"}
                continue
            hw = held(r)
            if hw:
                marks[u] = {"state": "held", "why": hw, "at": now, "tries": int(rc0.get("tries") or 0)}
    for u, r in due(leads, now):
        if u in marks:
            continue
        if len(done) >= per_round:
            break
        t0 = time.time()
        try:                                         # 12-22 (owner pt 5): a hot / warm lead's door is looked for during rest too
            import robot_warm as _RWu
            _RWu.lead_urgent(r.get("klass") in ("confirmed_hot", "confirmed_warm"))
        except Exception:
            _RWu = None
        try:
            rc = research(r, ask, opener, search)
        finally:
            if _RWu is not None:
                _RWu.lead_urgent(False)
        if rc.get("retry"):                          # his reading was refused (hour full of people's work): next round
            _log("REACH %s waits: reading refused" % u[:90])
            continue
        if store is None:                            # 12-19: his own cost of this work, measured (delegation compares it)
            try:
                import kino_delegate as DL
                DL.note_local("contact_discovery", t0, True, ref=u[:120])
            except Exception:
                pass
        rc.update(at=now, tries=int((r.get("reach") or {}).get("tries") or 0) + (0 if rc.pop("retry", False) else 1))
        marks[u] = rc
        done.append(u)
        _log("REACH %s %s %s -> %s %s %s | %s" % (r.get("klass"), r.get("via"), u[:90], rc["state"], rc.get("channel", ""),
                                                 str(rc.get("detail", ""))[:60], rc.get("why", "")[:100]))
    if marks:
        def f(d):
            for u, rc in marks.items():
                if u in d["leads"]:
                    d["leads"][u]["reach"] = rc
        KD._mut(f, store)
    return {"marked": len(marks), "researched": len(done)}


def summary(leads, now=None):
    """counts per bucket for confirmed leads: contactable / discovered / unreachable / waiting (not researched yet)"""
    now = now or time.time()
    c = {"contactable": 0, "discovered": 0, "unreachable": 0, "waiting": 0, "held": 0}
    for r in leads.values():
        if str(r.get("klass") or "").startswith("confirmed"):
            b = bucket(r) or ("unreachable" if now - float(r.get("found") or 0) > KEEP_S else "waiting")
            c[b] += 1
    return c


# --------------------------------------------------------------------------------------------- release to his agenda
def releasable(r, now, g=None):
    """-> (channel, contact, note) when this lead may become ONE offer on his agenda, else None (see the module text).
    12-26: the source register has the last word - a read-only / unknown-permission / revoked source is never a door."""
    d = _releasable(r, now, g)
    if not d:
        return None
    try:
        import kino_source_registry as SR
        if SR.contact_block(r, d[0]):
            return None
    except Exception:
        return None                                  # unreadable register: nothing is released (fails closed)
    return d


def _releasable(r, now, g=None):
    g = g or gates()
    alive = _alive(r, now)
    if not (RELEASE and g["release"]) or (r.get("klass") not in ("confirmed_hot", "confirmed_warm", "confirmed_extended")
                                          and not (alive and r.get("klass") == "confirmed_open")
                                          and not inter(r)) or r.get("qualified") \
            or r.get("opp") or r.get("released"):
        return None
    if r.get("via") == "radar" and not g["partner_release"]:
        return None
    if now - float(r.get("found") or 0) > KEEP_S and not alive:
        return None
    # 2026-12-22 (gate audit, owner): age is the ORIGINAL post's, re-measured now - a lead found today on a post that is days
    # old, or one with no / a future date, is not released as a fresh request
    age = now - float(r.get("posted") or 0)
    # 12-22 (owner): still open, almost no answers -> 2 days; then (owner pt 3) only with a KNOWN count and a recent still-open
    # check - an unknown count is not zero, and few answers alone do not prove the request is open
    import kino_demand as KD                         # (this module is reloaded live; the demand loop's copy may be older)
    try:
        n = None if r.get("replies") is None or str(r.get("replies")).strip() == "" else int(r.get("replies"))
    except Exception:
        n = None
    few = (r.get("open_board") and n is not None and n <= getattr(KD, "FEW_REPLIES", 2)
           and 0 <= now - float(r.get("open_checked_at") or 0) <= getattr(KD, "OPEN_SEEN_S", 6 * 3600))
    if not r.get("posted") or age < -300 or (age > (2 * RELEASE_AGE_S if few else RELEASE_AGE_S) and not alive):
        return None                                  # 12-23 night: an older request seen still open lately stays workable
    rc = r.get("reach") or {}
    ch, det = rc.get("channel"), str(rc.get("detail") or "").strip()
    if rc.get("state") == "contactable":
        ch, det = immediate(r) or (None, "")         # re-checked now under today's rules, never a stored mark
        det = str(det or "").strip()
        if ch == "public_reply" and r.get("where") in OWN_ACCOUNTS:
            return ({"bluesky": "bsky_reply", "mastodon": "fedi_reply"}[r["where"]], r.get("who") or "", "")
        if ch == "email" and "@" in det and " " not in det:
            return "email", det, ""                  # printed on the request itself (checked at its source)
        return None
    if rc.get("state") == "discovered" and ch == "email" and "@" in det and " " not in det:
        if rc.get("off_board_ok") is True:
            return "email", det, ""                  # printed on the business's own page; the board's rules allow it
        if g["off_board_with_email"] and rc.get("off_board_ok") is not False:   # owner's rule: allowed, and he is told so -
            # but never where the platform's own rules were read as forbidding it (12-22 gate audit: a switch never overrides them)
            return "email", det, ("their request was seen on %s, a login platform where you have no account; you found this "
                                  "address printed on their own site (%s); the owner allows writing to them there - say "
                                  "honestly where you saw their request. " % (_host(r.get("radar_url") or r.get("url")),
                                                                               rc.get("printed_on") or "their site"))
    return None


def shortlist(r, match=None):
    """verified suppliers from his registry for this request (no model call when the registry is empty)"""
    try:
        import importlib
        import kino_suppliers as KS
        KS = importlib.reload(KS)
        m = (match or KS.match)(str(r.get("text") or ""), where=str(r.get("where") or ""))
        if not m.get("ranked"):
            return "Suppliers on record: none yet (%s)." % m.get("gap")
        return "Suppliers on record (ranked for the buyer): " + "; ".join(
            "%s [%s] %s%s" % (x["name"], x["id"], x.get("why") or "", (" - " + x["disclose"]) if x.get("disclose") else "")
            for x in m["ranked"]) + "."
    except Exception as e:
        _log("shortlist failed: %s" % str(e)[:120])
        return ""


def release(now=None, store=None, to_income=None, per_day=RELEASE_PER_DAY, match=None):
    import kino_demand as KD
    now = now or time.time()
    leads = KD._j(store).get("leads") or {}
    sent = sum(1 for r in leads.values() if now - float(r.get("released") or 0) < 86400)
    room = max(0, per_day - sent)
    g = gates()
    cand = [(u, r, d) for u, r in leads.items() for d in [releasable(r, now, g)] if d]
    # 12-23 night (owner pt 4): freshness ranks, it does not expire - the fresh ones first, then value, then the newest
    cand.sort(key=lambda x: (now - float(x[1].get("posted") or 0) > RELEASE_AGE_S,
                             -(float(x[1].get("budget_stated") or 0) or float(x[1].get("catalogue_eur") or 0)),
                             -float(x[1].get("found") or 0)))
    out = {}
    for u, r, (ch, contact, note) in cand[:room]:
        p = {k: r.get(k) for k in ("src", "where", "text", "who", "posted", "fresh", "lang", "country", "currency")}
        p.update(url=r.get("radar_url") or r.get("url") or u, title=r.get("title") or "", channel=ch, contact=contact)
        v = {k: r.get(k) for k in ("level", "buyer", "service", "budget_stated", "budget_currency", "intent", "can_pay",
                                   "owner_needed", "minutes", "why")}
        v["_klass"] = r.get("klass")
        im = inter(r)
        if im and im.get("mode") == "self":          # 12-23 night (owner pt 2): his own reading says he delivers it himself
            v["service"] = str(im.get("service") or "").strip("[] ") or "custom"
            v["_klass"] = "own_after_review"
            note = ("YOUR OWN WORK after a second look (it is not a catalogue item as such): %s. What they REQUIRE and what "
                    "they only prefer: %s. Say plainly that you are an AI-assisted studio; never claim a human freelancer's "
                    "background, a credential or past work you do not have. " % (im.get("self_how") or im.get("why") or "",
                                                                                 im.get("requirements_view") or "-")) + note
            im = None
        if im:                                       # intermediary work: same doors and limits, his book is the deal
            v["service"] = "intermediary"           # (no catalogue price: the money check uses his smallest offer)
            v["_klass"] = "intermediary_" + str(im.get("mode"))
            sl = shortlist(r, match)
            note = ("INTERMEDIARY (%s), not your own work: %s. Earn by: %s. Buyer first; a supplier must confirm before you "
                    "promise anything; tell the buyer if a supplier pays you; keep the book with the deal action. %s"
                    % (im.get("mode"), im.get("provider_needed"), im.get("margin_view"), sl) + note)
        if note:
            v["why"] = note + str(v.get("why") or "")
        try:
            oid, st, ev = (to_income or KD._to_income)(p, v, now)
        except Exception as e:
            _log("RELEASE %s failed: %s" % (u[:90], str(e)[:120]))
            continue
        out[u] = {"qualified": True, "released": now, "opp": oid, "income_status": st, "ev_usd": ev,
                  "channel": ch, "contact": contact}
        if im:                                       # 12-22 (owner, StoryFlex): the teammate sees which of her suppliers he holds
            out[u]["shortlist"] = sl[:600]
        _log("RELEASE %s %s -> %s %s %s" % (r.get("via") or "", u[:90], ch, contact[:60], st))
    if out:
        def f(d):
            for u, x in out.items():
                if u in d["leads"]:
                    d["leads"][u].update(x)
        KD._mut(f, store)
    return {"released": len(out), "room": room, "candidates": len(cand)}
