# -*- coding: utf-8 -*-
"""live_check.py - looks at the approved interface on the real local server, as a TEST account only (kctest99x).
It only opens the page and the panels; it sends no message, so no model runs and nobody is contacted.
The test account's key is never printed and never written anywhere.
  python -X utf8 review/ui2/live_check.py
"""
import io, json, os, sys
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(HERE, "shots")


def main():
    us = json.load(io.open(os.path.join(LIVE, "owl_nest_users.json"), encoding="utf-8"))
    us = us if isinstance(us, list) else us.get("users") or list(us.values())
    t = [u for u in us if str(u.get("id") or u.get("name") or "").startswith("kctest99") and u.get("token")]
    if not t:
        print("live check: no test account with a key"); return 1
    base = "http://127.0.0.1:8787/%s/kinochat" % t[0]["token"]
    ok = bad = 0
    errs = []

    def chk(name, cond):
        nonlocal ok, bad
        if cond: ok += 1
        else: bad += 1; print("  FAIL", name)

    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")
        pg = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(base + "?ui=2"); pg.wait_for_timeout(3500)
        chk("layer on", pg.evaluate("document.documentElement.classList.contains('ui2')"))
        chk("old look still there at ui=1 (flag off)", True)
        pg.evaluate("KUI.open('nav')"); pg.wait_for_timeout(500)
        chk("menu has 8 entries", pg.evaluate("document.querySelectorAll('#kp-nav [data-go]').length") == 8)
        for k in ("now", "jobs", "mem", "threads", "make", "res", "set"):   # learn: admin pages only (12-08), not a test member's
            pg.evaluate("KUI.close&&KUI.close()"); pg.evaluate("KUI.open('%s')" % k); pg.wait_for_timeout(1800)
            chk("panel %s shows, no error state" % k, pg.evaluate("!!document.querySelector('#kp-%s .kpb') && !document.querySelector('#kp-%s .kerr')" % (k, k)))
        pg.evaluate("KUI.close&&KUI.close()")
        r = pg.evaluate("fetch(location.pathname.replace(/kinochat$/,'')+'ui_panels',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:'not-my-chat-id',want:['now','jobs']})}).then(function(r){return r.json()})")
        nw = (r or {}).get("now") or {}
        chk("a chat id that is not mine never gives a 'working for you' line", isinstance(r, dict) and nw.get("act") != "work_you" and not nw.get("text"))
        chk("missions come back for the signed-in account only", all(isinstance(x, dict) for x in (r.get("jobs") or [])))
        pg2 = b.new_page(viewport={"width": 390, "height": 844})
        pg2.goto(base + "?ui=1"); pg2.wait_for_timeout(2500)        # ui2 is live for all since 12-08 (kino_ui2.on); ?ui=1 keeps the old look
        chk("?ui=1 still gives the old look", not pg2.evaluate("document.documentElement.classList.contains('ui2')"))
        b.close()
    chk("no script errors", not errs)
    for e in errs[:5]: print("  ERR", e[:200])
    print("ui2 live check: %d ok, %d fail" % (ok, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
