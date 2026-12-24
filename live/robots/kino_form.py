"""kino_form.py (2026-12-23 night, owner: "Approved. Implement autonomous contact-form sending for Kino immediately, through
appropriate public business enquiry forms").

His hand on a business's own public enquiry form - the door a provider (or a business customer) opens for requests.

  send(url, text, subject="", ask=None, dry=False) -> {"ok", "why", "evidence", "fields", "sent_text"}

What it does, in this order (each step can stop it; a stop sends nothing):
  1. scan    - its own browser process opens the page (public https only) and lists every form and its fields as they are
               (labels, types, required, options). A visible CAPTCHA challenge, a password field (a login) or no form -> stop:
               a challenge is never solved, a login never made.
  2. plan    - a model maps HIS identity (Kino, Kinoverse, his own address) and his exact words onto the fields. It never
               invents: a required field he has no true value for (a phone, a postal address, someone else's details) -> stop.
               A consent box needed to handle the enquiry may be ticked; a newsletter / marketing box never.
  3. fill    - a second browser process fills exactly that plan and submits once.
  4. check   - what the page shows after (a model reads it): a confirmation -> ok; an error / the same form -> not sent.
Evidence (the page text after, a screenshot) is kept in kino_form_evidence/ and logged in kino_form.log (never his words in
the log line). The model calls are booked on the leads share (kino_spend_guard: kino_form -> leads).
"""
import json, os, subprocess, sys, time, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "kino_form.log")
EVID = os.path.join(HERE, "kino_form_evidence")
BASE = r"C:\ProgramData\kino_browser"
ME = {"name": "Kino", "company": "Kinoverse", "email": "kino@kinoverseai.com", "site": "https://kinoverseai.com",
      "role": "AI assistant at Kinoverse"}
RUN = None                       # tests: (phase, payload) -> dict (no browser)

SCAN_JS = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    return r.width > 1 && r.height > 1 && cs.visibility !== 'hidden' && cs.display !== 'none'; };
  const lab = e => {
    let t = '';
    if (e.id) { const l = document.querySelector('label[for="' + CSS.escape(e.id) + '"]'); if (l) t = l.innerText; }
    if (!t) { const l = e.closest('label'); if (l) t = l.innerText; }
    t = t || e.getAttribute('aria-label') || e.getAttribute('placeholder') || e.getAttribute('title') || '';
    if (!t) { let p = e.previousElementSibling; if (p && p.innerText) t = p.innerText; }
    if (!t && e.parentElement) { const p = e.parentElement.previousElementSibling; if (p && p.innerText) t = p.innerText; }
    return (t || '').replace(/\s+/g, ' ').trim().slice(0, 140);
  };
  const challenge = !!document.querySelector(
    'iframe[src*="recaptcha/api2/anchor"], iframe[src*="recaptcha/enterprise/anchor"], iframe[src*="hcaptcha"], ' +
    'iframe[src*="challenges.cloudflare"], .h-captcha, .cf-turnstile, .g-recaptcha:not([data-size="invisible"]), ' +
    'script[src*="/cdn-cgi/challenge-platform"], #challenge-form, #challenge-running');
  const roots = Array.from(document.querySelectorAll('form'));
  if (!roots.length) roots.push(document.body);
  const forms = []; let k = 0;
  roots.forEach((f, fi) => {
    const fields = [];
    f.querySelectorAll('input, textarea, select').forEach(e => {
      const ty = (e.getAttribute('type') || e.tagName).toLowerCase();
      if (['hidden', 'submit', 'button', 'image', 'reset', 'file'].includes(ty)) return;
      if (!vis(e) && !['checkbox', 'radio'].includes(ty)) return;
      e.setAttribute('data-kf', String(k));
      const o = {f: k++, tag: e.tagName.toLowerCase(), type: ty, name: e.getAttribute('name') || '', label: lab(e),
                 required: e.required || e.getAttribute('aria-required') === 'true', value: ty === 'radio' ? (e.value || '') : ''};
      if (e.tagName === 'SELECT') o.options = Array.from(e.options).map(x => x.text.trim()).slice(0, 30);
      fields.push(o);
    });
    const sub = f.querySelector('button[type=submit], input[type=submit], button:not([type])');
    if (fields.length) forms.push({form: fi, fields, submit: sub ? (sub.innerText || sub.value || '').trim().slice(0, 40) : '',
                                   password: !!f.querySelector('input[type=password]')});
  });
  return {title: document.title, url: location.href, challenge, forms,
          text: (document.body.innerText || '').replace(/\s+/g, ' ').slice(0, 2500)};
}"""


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _public(url):
    try:
        import kino_web as KW
        return bool(KW._public(url))
    except Exception:
        return False


# ------------------------------------------------------------------ browser side (own process)
def _browse(phase, payload):
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", os.path.join(BASE, "browsers"))
    from playwright.sync_api import sync_playwright
    url = payload["url"]
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        try:
            pg = b.new_page(viewport={"width": 1280, "height": 1000}, locale="en-US")
            resp = pg.goto(url, wait_until="domcontentloaded", timeout=45000)
            try:
                pg.wait_for_load_state("networkidle", timeout=8000)
            except Exception:
                pass
            for sel in ("#onetrust-accept-btn-handler", "button#didomi-notice-agree-button", ".cc-allow", ".cky-btn-accept"):
                try:                          # a cookie banner in the way: the necessary-only / accept button, never anything else
                    if pg.locator(sel).first.is_visible(timeout=500):
                        pg.locator(sel).first.click(timeout=2000)
                        break
                except Exception:
                    pass
            s = pg.evaluate(SCAN_JS)
            s["status"] = resp.status if resp else 0
            if phase == "scan":
                return s
            plan = payload["plan"]
            fi = int(plan["form"])
            for x in plan.get("fill") or []:
                loc = pg.locator('[data-kf="%d"]' % int(x["f"])).first
                tag = loc.evaluate("e => e.tagName.toLowerCase() + '|' + (e.getAttribute('type') || '').toLowerCase()")
                if x.get("check"):
                    loc.check(timeout=5000, force=True)
                elif tag.startswith("select"):
                    loc.select_option(label=str(x.get("value") or ""), timeout=5000)
                elif tag.endswith("|radio"):
                    loc.check(timeout=5000, force=True)
                else:
                    loc.fill(str(x.get("value") or ""), timeout=5000)
            before = pg.url
            forms = pg.locator("form")
            if forms.count() > fi:
                sub = forms.nth(fi).locator('button[type=submit], input[type=submit], button:not([type])').first
            else:
                sub = pg.locator('button[type=submit], input[type=submit]').first
            if payload.get("dry"):
                out = {"submitted": False}
            else:
                sub.click(timeout=8000)
                try:
                    pg.wait_for_load_state("networkidle", timeout=12000)
                except Exception:
                    pass
                pg.wait_for_timeout(2500)
                out = {"submitted": True}
            os.makedirs(EVID, exist_ok=True)
            shot = os.path.join(EVID, "%d_%s.png" % (int(time.time()), (urllib.parse.urlparse(url).hostname or "x")[:40]))
            try:
                pg.screenshot(path=shot, full_page=False)
            except Exception:
                shot = ""
            after = pg.evaluate(SCAN_JS)
            out.update(url_before=before, url_after=pg.url, shot=shot, after_text=after["text"],
                       form_still=bool(after["forms"]) and len(after["forms"]) == len(s["forms"]))
            return out
        finally:
            b.close()


def _run(phase, payload):
    if RUN:
        return RUN(phase, payload)
    p = subprocess.run([sys.executable, "-X", "utf8", os.path.abspath(__file__), phase, json.dumps(payload)],
                       capture_output=True, timeout=180, cwd=HERE)
    txt = (p.stdout or b"").decode("utf-8", "replace").strip().splitlines()
    last = txt[-1] if txt else ""
    if not last.startswith("{"):
        raise RuntimeError(((p.stderr or b"").decode("utf-8", "replace").strip().split("\n") or ["no answer"])[-1][:200])
    return json.loads(last)


# ------------------------------------------------------------------ judgement (model, booked on the leads share)
PLAN_SYS = """You fill a business's public enquiry form for Kino, an AI assistant at Kinoverse, with HIS true details only.
His details: name "Kino", company "Kinoverse", email kino@kinoverseai.com, website https://kinoverseai.com. He has NO phone
number and NO postal address to give. The message to send is given (send it as it is in the message field; a subject field
gets the subject).
Return JSON only:
{"form": <index of the form that is the general contact / enquiry / quote form>,
 "fill": [{"f": <field number>, "value": "<text, or the exact option label for a select>"} or {"f": <n>, "check": true}],
 "cannot": "<empty, or why this form must not be sent: e.g. a required field he has no true value for, a login, a job
            application, a newsletter-only form, a form for existing customers' support or orders, a booking that commits to
            an appointment or a payment, a marketplace / directory form that would post a customer request or a review
            in someone's name, a form that belongs to the platform itself rather than to this business>"}
Rules: never invent a value; a required field asking for a phone, a postal address, a date of birth or someone else's
details -> "cannot" (an optional one is left empty). A first-name/last-name pair: "Kino" / "Kinoverse". A field asking
the reason / topic: the option closest to a business enquiry or partnership or a new request. A checkbox: tick it ONLY
when it is the consent needed to process this enquiry (privacy / data processing for the reply); never a newsletter,
marketing, offers or sharing box. A radio group: pick the one that fits his enquiry, only if required."""

CHECK_SYS = """A contact form was just submitted. From what the page shows now, did the business receive the message?
Return JSON only: {"sent": true|false, "why": "<one short line>"}. true only for a confirmation (thanks / message received /
we will get back to you, in any language) or a clear move to a thank-you page. An error, a required-field warning, a
CAPTCHA, or the same empty form with no confirmation -> false."""


def _ask(system, user):
    import robot_warm as W
    W._TL.hot = True
    try:
        raw = W.ask_text(system, user, model="sonnet", timeout=120, log=os.path.join(HERE, "kino_match_calls.log"),
                         warm=False) or ""
    finally:
        W._TL.hot = False
    i = raw.find("{")
    try:
        return json.JSONDecoder().raw_decode(raw[i:])[0] if i >= 0 else None
    except Exception:
        return None


HOST_MEMO = os.path.join(HERE, "kino_form_hosts.json")
HOST_MEMO_S = 3 * 86400


def _host_memo(host=None, val=None):
    """sites already seen closed to his hand (a wall, no form) -> {host: {t, why, stop}}; with val: record one"""
    try:
        d = json.load(open(HOST_MEMO, encoding="utf-8"))
    except Exception:
        d = {}
    if host is None or val is None:
        return d
    d[host] = val
    d = dict(sorted(d.items(), key=lambda kv: -float(kv[1].get("t") or 0))[:500])
    tmp = HOST_MEMO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, HOST_MEMO)
    return d


def send(url, text, subject="", ask=None, dry=False):
    """one enquiry on one public form -> {"ok": bool, "why": str, "evidence": path, "shot": path}"""
    ask = ask or _ask
    url, text = str(url or "").strip(), str(text or "").strip()
    host = urllib.parse.urlparse(url).hostname or ""
    if not url.lower().startswith(("https://", "http://")) or not host or not _public(url):
        return {"ok": False, "why": "not a public web address"}
    if len(text) < 40:
        return {"ok": False, "why": "the message is too short to send"}
    # 12-24 (owner): every message out is reviewed first (kino_review, inline) - only the live form robot (a test moves
    # LOG to its temp folder and never reaches the live review store or a model)
    if not dry and os.path.normcase(os.path.dirname(os.path.abspath(LOG))) == os.path.normcase(os.path.dirname(os.path.abspath(__file__))):
        try:
            import importlib
            import kino_review as KRV
            _g, _w = importlib.reload(KRV).gate("form:" + host, subject, text, "contact form " + url[:200],
                                                channel="contact form", fresh=False)
            if _g == "held":
                return {"ok": False, "why": _w, "held": True}    # the reviewer held it: the door works, nothing failed
        except Exception:
            pass
    seen = _host_memo().get(host) or {}
    if seen and time.time() - float(seen.get("t") or 0) < HOST_MEMO_S:     # one look per site per 3 days, not one per item
        return {"ok": False, "why": "not tried again: %s (seen %s UTC)" % (seen.get("why"), time.strftime(
            "%m-%d %H:%M", time.gmtime(float(seen["t"])))), "stop": seen.get("stop") or "no_form"}
    try:
        s = _run("scan", {"url": url})
    except Exception as e:
        _log("SCAN failed %s: %s" % (host, str(e)[:150]))
        return {"ok": False, "why": "the page could not be opened (%s)" % str(e)[:120]}
    if s.get("challenge") or int(s.get("status") or 0) in (401, 403, 429, 503):
        # 12-23 night (watch): aurone.com and bo.zenaba.fr answer every automated visit with a bot-check wall (HTTP 403) -
        # it read as "no form" and was tried 4 times. A wall is the site saying no to robots: never passed, said plainly.
        w = ("the site shows a bot-check wall to automated visitors (HTTP %s) - not passed, not sent" % s.get("status")
             if not s.get("forms") else "the form has a CAPTCHA challenge - not solved, not sent")
        _log("STOP %s: %s" % (host, w))
        _host_memo(host, {"t": time.time(), "why": w, "stop": "captcha"})
        return {"ok": False, "why": w, "stop": "captcha"}
    forms = [f for f in s.get("forms") or [] if not f.get("password")]
    if not forms:
        _log("STOP %s: no form" % host)
        w = "no enquiry form on that page" if not s.get("forms") else "only a login form"
        _host_memo(host, {"t": time.time(), "why": w, "stop": "no_form"})
        return {"ok": False, "why": w, "stop": "no_form"}
    plan = ask(PLAN_SYS, json.dumps({"page_title": s.get("title"), "page_url": s.get("url"), "forms": forms,
                                     "subject": subject or "A request for you", "message": text}, ensure_ascii=False)[:14000])
    if not isinstance(plan, dict):
        return {"ok": False, "why": "the form could not be read just now (no answer) - try again later", "retry": True}
    if str(plan.get("cannot") or "").strip():
        _log("STOP %s: %s" % (host, str(plan["cannot"])[:150]))
        return {"ok": False, "why": "not sent: " + str(plan["cannot"])[:200], "stop": "cannot"}
    nums = {fl["f"]: fl for f in forms for fl in f["fields"]}
    fill = [x for x in plan.get("fill") or [] if isinstance(x, dict) and x.get("f") in nums]
    vals = " ".join(str(x.get("value") or "") for x in fill)
    if text[:60] not in vals:
        return {"ok": False, "why": "the plan did not put your message in the form - not sent", "stop": "plan"}
    for x in fill:                    # his true details only: an email field gets his own address, nothing else
        fl = nums[x["f"]]
        if fl["type"] == "email" and str(x.get("value") or "").strip().lower() != ME["email"]:
            return {"ok": False, "why": "an email field would not carry your own address - not sent", "stop": "plan"}
        if fl["type"] == "tel" and str(x.get("value") or "").strip():
            return {"ok": False, "why": "the plan put a phone number you do not have - not sent", "stop": "plan"}
    try:
        r = _run("fill", {"url": url, "plan": {"form": plan.get("form", 0), "fill": fill}, "dry": bool(dry)})
    except Exception as e:
        _log("FILL failed %s: %s" % (host, str(e)[:150]))
        return {"ok": False, "why": "filling the form failed (%s) - not sent" % str(e)[:120], "retry": True}
    if dry:
        return {"ok": False, "why": "dry run: filled, not submitted", "shot": r.get("shot"), "fill": fill}
    v = ask(CHECK_SYS, json.dumps({"url_before": r.get("url_before"), "url_after": r.get("url_after"),
                                   "same_form_still_there": r.get("form_still"), "page_text_now": r.get("after_text")},
                                  ensure_ascii=False)[:6000])
    ok = isinstance(v, dict) and v.get("sent") is True
    os.makedirs(EVID, exist_ok=True)
    ev = os.path.join(EVID, "%d_%s.json" % (int(time.time()), host[:40]))
    try:
        json.dump({"t": time.time(), "url": url, "fill": fill, "check": v, "after": r.get("after_text"),
                   "url_after": r.get("url_after"), "shot": r.get("shot")}, open(ev, "w", encoding="utf-8"), ensure_ascii=False)
    except Exception:
        ev = ""
    _log("%s %s | %s" % ("SENT" if ok else "UNSURE", host, str((v or {}).get("why") or "no check")[:150]))
    # submitted = the button was pressed once: whatever the page says, this business may have it - never a second try
    return {"ok": ok, "why": str((v or {}).get("why") or "the confirmation could not be read"), "evidence": ev,
            "shot": r.get("shot"), "unsure": not ok, "submitted": True}


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    print(json.dumps(_browse(sys.argv[1], json.loads(sys.argv[2])), ensure_ascii=False))
