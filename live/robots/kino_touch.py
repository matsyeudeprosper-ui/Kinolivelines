"""kino_touch.py (2026-12-08, owner: "Build those eyes ears touch... now").

Kino built pages and never put a finger on them: a WhatsApp button with a wrong number, a photo that does not open, a
link that leads nowhere - he could only learn it from the person. This is his finger: the page is opened as on a phone and
EVERYTHING that can be tapped is tapped, and what happened is written down.

  touch(url=..., path=..., W=None) -> a plain report (or "could not touch: why")

- every link: where it leads, and whether that place answers (a phone number, a WhatsApp chat, a mail are read out so he
  can check them against what the person gave him)
- every button / tappable thing that is not a link: tapped for real; what changed on the page (or "nothing happened")
- what a finger notices: a target too small, a target hidden under something else, a page that slides sideways,
  a picture that did not load, script errors

Reading only: anything the page tries to SEND (a form, a sign-up) is stopped and reported, never sent. No model call - free.
The browser runs in its own process (a work session may already hold one browser in its thread).
"""
import json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "kino_touch.log")
BASE = r"C:\ProgramData\kino_browser"
MAX_TAPS = 30
MAX_LINKS = 40
RUN = None                       # tests may set (target) -> the dict _probe returns

FIND = r"""() => {
  const seen = new Set(), out = [];
  const lab = e => ((e.innerText || '').trim() || e.getAttribute('aria-label') || e.getAttribute('alt') || e.getAttribute('title') ||
                    (e.querySelector && e.querySelector('img') && e.querySelector('img').getAttribute('alt')) || e.value || '').replace(/\s+/g, ' ').slice(0, 60);
  let n = 0;
  for (const e of document.querySelectorAll('a[href], button, [onclick], [role=button], input[type=submit], input[type=button], summary, select, img, [tabindex]')) {
    const cs = getComputedStyle(e), r = e.getBoundingClientRect();
    if (r.width < 2 || r.height < 2 || cs.visibility === 'hidden' || cs.display === 'none') continue;
    const link = e.closest('a[href]');
    const tap = e.matches('a[href], button, [onclick], [role=button], input, summary, select') || cs.cursor === 'pointer';
    if (!tap) continue;
    const owner = link || e;
    if (seen.has(owner)) continue;
    let inside = false;
    for (const s of seen) if (s.contains(owner)) inside = true;
    if (inside) continue;
    seen.add(owner);
    owner.setAttribute('data-kt', String(n));
    const rr = owner.getBoundingClientRect();
    out.push({i: n++, tag: owner.tagName.toLowerCase(), label: lab(owner), href: link ? link.getAttribute('href') : '', abs: link ? link.href : '',
              blank: link ? link.target === '_blank' : false, w: Math.round(rr.width), h: Math.round(rr.height),
              pic: owner.tagName === 'IMG' || !!(owner.querySelector && owner.querySelector('img')) && !lab(owner)});
  }
  return out;
}"""

STATE = r"""() => {
  let vis = 0, fixed = 0;
  for (const e of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(e);
    if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity === 0) continue;
    const r = e.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) continue;
    vis++;
    if ((cs.position === 'fixed' || cs.position === 'absolute') && r.width * r.height > innerWidth * innerHeight * 0.3) fixed++;
  }
  return {vis, fixed, y: Math.round(scrollY), text: (document.body.innerText || '').length, url: location.href};
}"""

COVER = r"""(i) => {
  const e = document.querySelector('[data-kt="' + i + '"]');
  if (!e) return 'gone';
  e.scrollIntoView({block: 'center'});
  const r = e.getBoundingClientRect();
  const t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  if (!t || e.contains(t) || t.contains(e)) return '';
  return ((t.innerText || '').trim() || t.getAttribute('aria-label') || t.tagName.toLowerCase()).replace(/\s+/g, ' ').slice(0, 40) || t.tagName.toLowerCase();
}"""


def _log(s):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), s))
    except Exception:
        pass


def _probe(target):
    """runs in its own process: open, find, tap -> a dict of plain facts"""
    import urllib.parse
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", os.path.join(BASE, "browsers"))
    from playwright.sync_api import sync_playwright
    import kino_web as KW
    local = target.startswith("file:///")
    root = os.path.dirname(urllib.parse.unquote(target[8:].split("?")[0])).replace("\\", "/").lower() if local else ""
    out = {"links": [], "taps": [], "sends": [], "errors": [], "broken": [], "wide": False, "more": 0}
    pub = {}

    def public(u):
        h = urllib.parse.urlparse(u).hostname or ""
        if h not in pub:
            pub[h] = KW._public(u)
        return pub[h]

    def gate(route, request):
        u, m = request.url, request.method.upper()
        if u.startswith(("data:", "blob:", "about:")):
            return route.continue_()
        if u.startswith("file:///"):               # a draft in his world: only files of that very folder
            ok = local and urllib.parse.unquote(u[8:]).replace("\\", "/").lower().startswith(root)
            return route.continue_() if ok else route.abort()
        if not u.startswith(("http://", "https://")) or not public(u):
            return route.abort()
        if m in ("GET", "HEAD", "OPTIONS"):
            return route.continue_()
        out["sends"].append("%s to %s" % (m, urllib.parse.urlparse(u).hostname))
        return route.abort()

    with sync_playwright() as pw:
        br = pw.chromium.launch(headless=True)
        ctx = br.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, user_agent=KW.UA, accept_downloads=False)
        ctx.set_default_timeout(15000)
        ctx.route("**/*", gate)
        page = ctx.new_page()
        page.on("pageerror", lambda e: out["errors"].append(str(e)[:140]))
        page.on("dialog", lambda d: (out.setdefault("dialogs", []).append(d.message[:120]), d.dismiss()))

        def load():
            page.goto(target, wait_until="domcontentloaded")
            try:
                page.wait_for_load_state("networkidle", timeout=8000)
            except Exception:
                pass
            page.wait_for_timeout(600)
            return page.evaluate(FIND)

        items = load()
        out["title"] = page.title()[:120]
        out["wide"] = bool(page.evaluate("document.documentElement.scrollWidth > innerWidth + 4"))
        out["still"] = page.evaluate("[...document.images].filter(i => { const r = i.getBoundingClientRect(); return r.width > 110 && r.height > 110 && !i.closest('a[href], button, [onclick], [role=button]') && getComputedStyle(i).cursor !== 'pointer'; }).length")
        out["broken"] = page.evaluate("[...document.images].filter(i => !i.complete || i.naturalWidth === 0).map(i => i.getAttribute('src') || '').slice(0, 10)")
        links = [x for x in items if x["href"]]
        taps = [x for x in items if not x["href"]]
        out["more"] = max(0, len(links) - MAX_LINKS) + max(0, len(taps) - MAX_TAPS)
        here = page.url.split("#")[0]
        answered = {}
        for x in links[:MAX_LINKS]:
            h, a = x["href"].strip(), x["abs"]
            d = {"label": x["label"], "small": min(x["w"], x["h"]) < 36, "pic": x["pic"]}
            try:
                d["under"] = page.evaluate(COVER, x["i"])
            except Exception:
                d["under"] = ""
            low = h.lower()
            if low.startswith("#") or a.split("#")[0] == here and "#" in a:
                frag = a.split("#", 1)[1]
                d["kind"], d["to"] = "same page", "#" + frag
                d["ok"] = (not frag) or bool(page.evaluate("f => !!(document.getElementById(f) || document.getElementsByName(f).length)", frag))
            elif low.startswith(("tel:", "sms:", "mailto:")):
                d["kind"], d["to"], d["ok"] = low.split(":")[0], urllib.parse.unquote(h.split(":", 1)[1])[:200], True
            elif low.startswith("javascript:") or not h:
                d["kind"], d["to"], d["ok"] = "script", "", None
            elif a.startswith(("http://", "https://")):
                u = urllib.parse.urlparse(a)
                d["kind"], d["to"] = ("other site" if u.hostname != urllib.parse.urlparse(here).hostname else "own page"), a[:300]
                if u.hostname in ("wa.me", "api.whatsapp.com", "web.whatsapp.com"):
                    q = urllib.parse.parse_qs(u.query)
                    d["kind"] = "whatsapp"
                    d["to"] = "number %s%s" % (u.path.strip("/").replace("send", "") or (q.get("phone") or ["?"])[0],
                                               (", message ready: \"%s\"" % (q.get("text") or [""])[0][:160]) if q.get("text") else "")
                    d["ok"] = True
                else:
                    k = a.split("#")[0]
                    if k not in answered:
                        try:
                            answered[k] = ctx.request.get(k, timeout=12000, max_redirects=5).status if public(k) else 0
                        except Exception:
                            answered[k] = -1
                    d["status"], d["ok"] = answered[k], 200 <= answered[k] < 400
            elif a.startswith("file:///"):
                fp = urllib.parse.unquote(a[8:].split("#")[0].split("?")[0])
                d["kind"], d["to"], d["ok"] = "own page", os.path.basename(fp), os.path.exists(fp)
            else:
                d["kind"], d["to"], d["ok"] = "other", h[:120], None
            out["links"].append(d)
        for n, x in enumerate(taps[:MAX_TAPS]):
            d = {"label": x["label"], "tag": x["tag"], "small": min(x["w"], x["h"]) < 36, "pic": x["pic"]}
            try:
                if n:
                    page.evaluate(FIND)                      # the marks, again (the page may have been redrawn)
                d["under"] = page.evaluate(COVER, x["i"])
                if d["under"] == "gone":
                    d["what"] = "no longer on the page after the earlier taps"
                    out["taps"].append(d)
                    continue
                b, pages, sends = page.evaluate(STATE), len(ctx.pages), len(out["sends"])
                loc = page.locator('[data-kt="%d"]' % x["i"]).first
                try:
                    loc.tap(timeout=4000)
                except Exception as e:
                    d["what"] = "the finger could not reach it (%s)" % ("something is in front of it" if "intercept" in str(e) else str(e).split("\n")[0][:80])
                    out["taps"].append(d)
                    continue
                page.wait_for_timeout(700)
                what = []
                if len(ctx.pages) > pages:
                    what.append("opened a new window: %s" % ctx.pages[-1].url[:160])
                    for p2 in ctx.pages[1:]:
                        p2.close()
                a_ = page.evaluate(STATE)
                if a_["url"].split("#")[0] != b["url"].split("#")[0]:
                    what.append("went to %s" % a_["url"][:160])
                elif a_["url"] != b["url"]:
                    what.append("moved to %s on the page" % ("#" + a_["url"].split("#", 1)[1]))
                if a_["fixed"] > b["fixed"]:
                    what.append("something opened over the page (a large view, a menu or a window)")
                elif a_["fixed"] < b["fixed"]:
                    what.append("what was open over the page closed")
                elif abs(a_["vis"] - b["vis"]) > 0 or abs(a_["text"] - b["text"]) > 0:
                    what.append("the page changed (%+d things shown)" % (a_["vis"] - b["vis"]))
                elif abs(a_["y"] - b["y"]) > 40 and not what:
                    what.append("the page slid to another place")
                if len(out["sends"]) > sends:
                    what.append("it tried to SEND something (%s) - stopped here, nothing was sent" % out["sends"][-1])
                d["what"] = "; ".join(what) or "nothing happened"
                if a_["url"].split("#")[0] != b["url"].split("#")[0]:
                    load()
                elif a_["fixed"] > b["fixed"]:                # close what opened, the way a person does, else start again
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(300)
                    if page.evaluate(STATE)["fixed"] > b["fixed"]:
                        d["what"] += " - and Escape does not close it"
                        load()
            except Exception as e:
                d["what"] = "could not try it (%s)" % str(e).split("\n")[0][:80]
            out["taps"].append(d)
        br.close()
    return out


LAST = __import__("threading").local()                                                               # .found of this thread's last touch


def _digits(s):
    return "".join(c for c in str(s or "") if c.isdigit())


def _sum(r, expect=None):
    """the three different facts about a thing on a page, counted by code from what the finger really met:
       tried (it was tapped or its address was asked) / an effect was seen / the effect is the one that was MEANT.
    "meant" is known only when he says what each thing should do (expect: [{"name": its label, "to": where it must lead -
    a number, an address, a file}]): compared here, never judged. -> {"tried", "effect", "nothing": [..], "broken": [..],
    "meant_ok": [..], "meant_bad": [..], "defects": [..]}"""
    S = {"tried": 0, "effect": 0, "nothing": [], "broken": [], "meant_ok": [], "meant_bad": [], "defects": []}
    nm = lambda d: str(d.get("label") or ("a %s with no name" % d.get("tag", "link")))[:60]
    for d in r.get("links") or []:
        S["tried"] += 1
        if d.get("ok") is False:
            S["broken"].append(nm(d))
        elif d.get("ok") is None or d.get("kind") == "script":
            S["nothing"].append(nm(d))
        else:
            S["effect"] += 1
    for d in r.get("taps") or []:
        S["tried"] += 1
        w = str(d.get("what") or "")
        if w == "nothing happened":                # the probe's own constant for "no change of any kind was measured"
            S["nothing"].append(nm(d))
        elif w.startswith(("the finger could not reach", "could not try", "no longer on the page")):
            S["broken"].append(nm(d))
        else:
            S["effect"] += 1
    every = list(r.get("links") or []) + list(r.get("taps") or [])
    for x in (expect or [])[:20]:
        if not isinstance(x, dict):
            continue
        name, to = " ".join(str(x.get("name") or x.get("label") or "").split()).lower(), str(x.get("to") or "").strip()
        hit = [d for d in every if " ".join(str(d.get("label") or "").split()).lower() == name] if name else []
        if not hit:
            S["meant_bad"].append("\"%s\": no such thing on the page" % (x.get("name") or x.get("label") or "?"))
            continue
        d = hit[0]
        got = "%s %s" % (d.get("to") or "", d.get("what") or "")
        same = (_digits(to)[-9:] in _digits(got)) if len(_digits(to)) >= 6 and len(_digits(to)) >= len(to) * 0.6 else (to.lower().rstrip("/") in got.lower())
        if to and same and d.get("ok") is not False:
            S["meant_ok"].append("\"%s\" -> %s" % (nm(d), to[:80]))
        else:
            S["meant_bad"].append("\"%s\" should lead to %s - it %s" % (nm(d), to[:80] or "(not said)", (
                "does not answer" if d.get("ok") is False else "leads to %s" % (str(d.get("to") or d.get("what") or "nothing"))[:100])))
    S["defects"] = (["\"%s\" does not work" % x for x in S["broken"]] + S["meant_bad"]
                    + ["\"%s\" is hidden under something" % nm(d) for d in every if d.get("under") and d["under"] != "gone"]
                    + (["the page slides sideways on a phone"] if r.get("wide") else [])
                    + ["picture not loaded: %s" % b for b in (r.get("broken") or [])[:4]]
                    + ["script error: %s" % x for x in sorted(set(r.get("errors") or []))[:2]])[:10]
    return S


def _tell(r, target, expect=None):
    L = ["TOUCHED on a phone: %s%s" % (target, (" (\"%s\")" % r["title"]) if r.get("title") else "")]

    def extra(d):
        e = []
        if d.get("under") and d["under"] != "gone":
            e.append("HIDDEN UNDER \"%s\" - a finger hits that instead" % d["under"])
        if d.get("small"):
            e.append("small for a finger")
        return (" [" + "; ".join(e) + "]") if e else ""

    def name(d):
        return ("\"%s\"" % d["label"]) if d.get("label") else ("a picture with no name" if d.get("pic") else "a %s with no name" % d.get("tag", "link"))

    if r["links"]:
        L.append("LINKS (%d):" % len(r["links"]))
        for d in r["links"]:
            k = d["kind"]
            if k in ("tel", "sms", "mailto", "whatsapp"):
                s = "%s -> %s" % ({"tel": "calls", "sms": "texts", "mailto": "writes to", "whatsapp": "opens WhatsApp"}[k], d["to"])
            elif k == "same page":
                s = "jumps to %s%s" % (d["to"], "" if d["ok"] else " - NOTHING THERE, the jump goes nowhere")
            elif k == "script" or d["ok"] is None:
                s = "a link that leads nowhere by itself (%s)" % (d["to"] or "script")
            elif "status" in d:
                s = "%s -> %s" % (d["to"], "answers" if d["ok"] else "DOES NOT ANSWER (%s)" % ("no reply" if d["status"] <= 0 else d["status"]))
            else:
                s = "%s%s" % (d["to"], "" if d["ok"] else " - THAT FILE IS NOT THERE")
            L.append("- %s: %s%s" % (name(d), s, extra(d)))
    if r["taps"]:
        L.append("BUTTONS AND TAPPABLE THINGS (%d), each tapped:" % len(r["taps"]))
        for d in r["taps"]:
            L.append("- %s: %s%s" % (name(d), d.get("what") or "?", extra(d)))
    if not r["links"] and not r["taps"]:
        L.append("Nothing on this page can be tapped.")
    if r.get("more"):
        L.append("(%d more tappable things were not tried - the page has many)" % r["more"])
    if r.get("still"):
        L.append("%d picture(s) do nothing when tapped (they do not open larger)." % r["still"])
    if r.get("wide"):
        L.append("THE PAGE SLIDES SIDEWAYS on a phone (something is wider than the screen).")
    if r.get("broken"):
        L.append("PICTURES THAT DID NOT LOAD: %s" % ", ".join(r["broken"]))
    if r.get("sends"):
        L.append("The page tried to send data (%s): stopped, nothing left this machine." % ", ".join(sorted(set(r["sends"]))[:4]))
    if r.get("dialogs"):
        L.append("A message box appeared: %s" % " | ".join(r["dialogs"][:3]))
    if r.get("errors"):
        L.append("SCRIPT ERRORS: %s" % " | ".join(sorted(set(r["errors"]))[:4]))
    S = _sum(r, expect)
    LAST.found = S
    L.append("WHAT THIS TOUCH ESTABLISHES - three different things:")
    L.append("  1. TRIED: %d thing(s) were tapped or asked for." % S["tried"])
    L.append("  2. AN EFFECT WAS SEEN for %d of them%s%s." % (
        S["effect"], ("; NOTHING happened for: %s" % ", ".join("\"%s\"" % x for x in S["nothing"][:6])) if S["nothing"] else "",
        ("; DOES NOT WORK: %s" % ", ".join("\"%s\"" % x for x in S["broken"][:6])) if S["broken"] else ""))
    if expect:
        L.append("  3. DOES WHAT WAS MEANT (compared with what you said each must do): %d confirmed%s%s." % (
            len(S["meant_ok"]), (" - " + "; ".join(S["meant_ok"][:6])) if S["meant_ok"] else "",
            (" | NOT AS MEANT: " + "; ".join(S["meant_bad"][:6])) if S["meant_bad"] else ""))
    else:
        L.append("  3. DOES WHAT WAS MEANT: NOT CONFIRMED for any of them - an effect is not yet the right effect. To confirm, touch "
                 "again with \"expect\": [{\"name\": \"the label\", \"to\": \"the number, address or file it must lead to\"}] taken "
                 "from what the person gave you; it is compared for you.")
    return "\n".join(L)[:7000]


def touch(url="", path="", W=None, expect=None):
    LAST.found = None
    try:
        if path:
            target = "file:///" + os.path.abspath(path).replace("\\", "/")
        else:
            target = str(url or "").strip()
            if not target.lower().startswith("https://"):
                return "could not touch: an https address, or the path of a page in your world"
        if RUN:
            r = RUN(target)
        else:
            p = subprocess.run([sys.executable, "-X", "utf8", os.path.abspath(__file__), target], capture_output=True, timeout=240, cwd=HERE)
            txt = (p.stdout or b"").decode("utf-8", "replace").strip()
            if not txt.startswith("{"):
                raise RuntimeError(((p.stderr or b"").decode("utf-8", "replace").strip().split("\n") or ["no answer"])[-1][:160])
            r = json.loads(txt)
        _log("TOUCH %s | %d links, %d taps" % (target[:120], len(r["links"]), len(r["taps"])))
        return _tell(r, url or os.path.basename(path), expect if isinstance(expect, list) else None)
    except Exception as e:
        _log("TOUCH failed: %s" % str(e)[:160])
        return "could not touch: %s" % str(e)[:160]


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    print(json.dumps(_probe(sys.argv[1])))
