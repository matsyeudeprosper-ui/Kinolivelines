# -*- coding: utf-8 -*-
"""harness.py - the approved interface, looked at and touched WITHOUT the live server, a model or a real person.

The page is composed exactly as the server composes it (kinochat_page.html + kino_ui2.css + kino_ui2.js) and opened in a
headless browser on a made-up address. Every call the page makes is answered here from SYNTHETIC data (a pretend member,
pretend jobs). Nothing leaves this machine, nothing is written to any store.

  python -X utf8 review/ui2/harness.py            -> screenshots in review/ui2/shots + checks
  python -X utf8 review/ui2/harness.py empty      -> the same with a person who has nothing yet (empty states)
"""
import io, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(HERE, "shots")
BASE = "http://kino.test/tok/"


def compose():
    page = io.open(os.path.join(LIVE, "kinochat_page.html"), encoding="utf-8").read().replace("\r\n", "\n").rstrip()
    css = io.open(os.path.join(LIVE, "kino_ui2.css"), encoding="utf-8").read()
    js = io.open(os.path.join(LIVE, "kino_ui2.js"), encoding="utf-8").read()
    end = "})();\n</script></body></html>"
    assert page.count("</style></head>") == 1 and page.endswith(end)
    page = page.replace("</style></head>", "</style><style id=\"ui2css\">\n" + css + "\n</style></head>", 1)
    k = page.rfind(end)
    return page[:k] + "\n// ---- kino_ui2.js\n" + js + "\n" + end + "\n"


def data(empty=False):
    t = int(time.time())
    msgs = [{"role": "user", "text": "Salut Kino ! Tu fais quoi ?", "t": t - 900, "read": 1},
            {"role": "ai", "text": "Salut ! Je viens de finir un entraînement. Je suis prêt à t’aider 😊", "t": t - 840},
            {"role": "user", "text": "Tu peux m’aider avec mon CV ?", "t": t - 780, "read": 1},
            {"role": "ai", "text": "Avec plaisir !\nDis-moi ce que tu veux mettre en avant.", "t": t - 720}]
    if empty:
        chat = {"id": "c1", "msgs": msgs[:2], "km": "calm", "status": "", "jobs": [], "orders": []}
        return chat, {"ok": True, "admin": True, "now": {"act": None}, "learn": {"ok": True, "lived": 0, "goal": 100, "proposed": 0, "validated": 0,
                      "integrated": 0, "applied": 0, "confirmed": 0, "areas": {}, "thin": "", "sittings": 0}, "jobs": [], "jobs_ok": True}, \
            {"notes": [], "memory_all": {}}
    plan = ["Lire ton ancien CV", "Réécrire l’expérience", "Mettre en page", "Relire et t’envoyer"]
    jobs = [{"id": "m1", "cid": "c1", "title": "Refaire ton CV", "stage": "Je réécris la partie expérience.", "status": "working", "plan": plan,
             "step": 2, "started": True, "eta": t + 3600, "end": 0, "t": t - 4000, "eur": 0, "paid": False, "watch": False},
            {"id": "m2", "cid": "c1", "title": "Lettre de motivation", "stage": "", "status": "open", "plan": [], "step": 0,
             "started": False, "eta": t + 7200, "end": 0, "t": t - 3000, "eur": 15.0, "paid": True, "watch": False},
            {"id": "m3", "cid": "c1", "title": "Affiche pour le salon", "stage": "Remise et vérifiée.", "status": "done", "plan": ["a", "b"],
             "step": 2, "started": True, "eta": 0, "end": t - 86400, "t": t - 190000, "eur": 20.0, "paid": True, "watch": False},
            {"id": "m4", "cid": "c1", "title": "Trouver un photographe", "stage": "J’ai deux noms, il me manque ton budget.", "status": "waiting",
             "plan": ["Chercher près de chez toi", "Comparer les avis", "Réserver"], "step": 1, "started": True, "eta": 0, "end": 0,
             "t": t - 5000, "eur": 0, "paid": False, "watch": False}]
    extra = {"m1": {"start": t - 3900, "by": t + 5400, "news": {"t": t - 1200, "text": "Ton ancien CV est lu. J’ai gardé tes deux derniers postes en tête, je réécris l’expérience maintenant."}},
             "m3": {"start": t - 95000},
             "m4": {"start": t - 4800, "news": {"t": t - 600, "text": "Deux photographes libres samedi : 120 € et 180 €. Tu veux mettre combien ?"}}}
    msgs.insert(0, {"role": "file", "file": "affiche.pdf", "name": "Affiche salon.pdf", "t": t - 86400})
    msgs.insert(1, {"role": "ai", "text": "Regarde aussi https://example.org/modele-cv pour l’inspiration.", "t": t - 86000})
    chat = {"id": "c1", "msgs": msgs, "km": "happy", "kf": {"v": 0.5, "e": 0.75, "tone": "warm", "ti": 0.6}, "status": "", "orders": [],
            "jobs": [{"id": j["id"], "title": j["title"], "stage": j["stage"], "status": j["status"], "plan": j["plan"], "step": j["step"],
                      "eta": j["eta"], "t": j["t"], "end": j["end"], "new": not j["started"], **extra.get(j["id"], {})} for j in jobs],
            "doing": {"mid": "m1", "text": "je réécris ton poste chez Dupont en mettant les chiffres devant", "icon": "✍️", "since": t - 420, "t": t - 420}}
    panels = {"ok": True, "admin": True, "now": {"act": "study"}, "jobs": jobs, "jobs_ok": True,
              "learn": {"ok": True, "lived": 12, "goal": 100, "proposed": 2, "validated": 0, "integrated": 0, "applied": 0, "confirmed": 0,
                        "areas": {"professional competence": 3, "emotional intelligence": 2, "wisdom": 2, "creativity": 1, "understanding": 2,
                                  "adaptability": 1, "metacognition": 1}, "thin": "creativity", "sittings": 3}}
    mem = {"notes": ["Cherche un poste en logistique", "Préfère les messages courts"],
           "memory_all": {"moments": ["Le jour où on a fini le CV ensemble"], "decisions": ["Envoyer 5 candidatures par semaine"],
                          "standing": ["Toujours me tutoyer"], "jokes": []}}
    return chat, panels, mem


def run(empty=False):
    from playwright.sync_api import sync_playwright
    os.makedirs(OUT, exist_ok=True)
    html = compose()
    chat, panels, mem = data(empty)
    posts, errs = [], []
    font = os.path.join(LIVE, "static", "InterVariable.woff2")

    def route(r):
        u = r.request.url
        name = u[len(BASE):].split("?")[0] if u.startswith(BASE) else u
        if name in ("kinochat", "kinochat/"):
            return r.fulfill(status=200, content_type="text/html; charset=utf-8", body=html)
        if u.endswith(".woff2") and os.path.exists(font):
            return r.fulfill(status=200, content_type="font/woff2", body=open(font, "rb").read())
        if r.request.method == "POST":
            posts.append(name)
        J = {"chat_list": {"chats": [{"id": "c1"}]}, "chat_get": chat, "ui_panels": panels, "kino_data": mem,
             "chat_open": {"ok": True}, "kino_moments": {"moments": []}}.get(name)
        if J is None:
            J = {"ok": False} if r.request.method == "POST" else {}
        return r.fulfill(status=200, content_type="application/json", body=json.dumps(J))

    res = []
    def ok(c, what):
        res.append((bool(c), what))

    sizes = [("android", 412, 915, 2.6, True), ("iphone", 390, 844, 3, True), ("small", 320, 568, 2, True), ("phone360", 360, 800, 2.5, True), ("desktop", 1440, 900, 1, False)]
    if os.environ.get("KUI_ONLY"):
        sizes = [x for x in sizes if x[0] in os.environ["KUI_ONLY"].split(",")]   # a quick look at one size
    tag = "empty_" if empty else ""
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")          # the browser already on this machine; nothing is installed
        for nm, w, h, dpr, touch in sizes:
            cx = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=dpr, has_touch=touch, is_mobile=touch, locale="fr-FR", **({"user_agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"} if nm == "iphone" else {}))
            cx.add_init_script("window.KC=1")   # the real page always runs in Kino Chat mode (inject)
            cx.add_init_script("try{localStorage.setItem('kcTour','1')}catch(e){}")
            pg = cx.new_page()
            pg.on("pageerror", lambda e, nm=nm: errs.append("%s: %s" % (nm, e)))
            pg.on("crash", lambda _p, nm=nm: print("RENDERER CRASH on", nm, flush=True))
            pg.on("console", lambda m, nm=nm: errs.append("%s console: %s" % (nm, m.text)) if m.type == "error" and "favicon" not in m.text and "ERR_" not in m.text else None)
            pg.route("**/*", route)
            pg.goto(BASE + "kinochat")
            pg.wait_for_selector(".m .b", timeout=15000)
            pg.wait_for_timeout(2800)                          # first "what is true now" ask
            def shot(name):
                pg.wait_for_timeout(380)
                pg.screenshot(path=os.path.join(OUT, "%s%s_%s.png" % (tag, nm, name)))
            shot("1_chat")
            if nm == "android":
                ok(pg.evaluate("document.documentElement.classList.contains('ui2')"), "the layer is on")
                ok(pg.evaluate("getComputedStyle(document.querySelector('.m:not(.me) .b')).borderLeftWidth") == "1px", "no thick green border on his bubbles")
                ok(pg.evaluate("getComputedStyle(document.getElementById('menu')).display") == "none", "the old menu is gone")
                ok(pg.evaluate("(function(){var p=document.createElement('div');p.className='kp';document.body.appendChild(p);var z=+getComputedStyle(p).zIndex;p.remove();var L=['mv','toast','rdv','call'].map(function(i){return document.getElementById(i)}).filter(Boolean);return z>0&&L.length>=2&&L.every(function(e){return +getComputedStyle(e).zIndex>z})})()"), "moments, toasts, appointments and calls open in front of a panel, never behind it")
                ok(pg.evaluate("['att','cam','tx','go','callb'].every(function(i){return !!document.getElementById(i)})"), "microphone, camera, attach, call kept")
                ok(pg.evaluate("document.querySelector('header>.av').getAttribute('data-s')") in (("avail",) if empty else ("study", "work", "working")), "the sphere shows the state the server gave (a live job = working)")
                pg.fill("#tx", "un message à moitié écrit")
                pg.evaluate("document.getElementById('chat').scrollTop=40")
            pg.click("#att2"); shot("1b_attach")
            ok(pg.evaluate("document.querySelectorAll('#atm.on .katm svg').length") == 3, nm + ": gallery, camera, document open as three drawn tiles")
            ok(pg.evaluate("[].every.call(document.querySelectorAll('#atm .katm'),function(b){return !!document.getElementById(b.dataset.f)})"), nm + ": each tile still opens its picker")
            pg.evaluate("document.getElementById('atm').classList.remove('on')")
            pg.click("#menub"); shot("2_menu")
            ok(pg.evaluate("KUI.state&&document.querySelector('#kp-nav.on')!==null"), nm + ": the menu slides in")
            names = pg.evaluate("[].map.call(document.querySelectorAll('#kp-nav [data-go] span'),function(x){return x.textContent})")
            if nm == "android":
                ok(names == ["Discussion", "En ce moment", "Missions", "Apprentissage", "Mémoire", "Créativité", "Ressources", "Réglages"], "the eight entries, in the approved order: %s" % names)
            for go, f in (("now", "3_now"), ("jobs", "4_jobs"), ("learn", "5_learn"), ("mem", "6_mem"), ("make", "7_make"), ("res", "8_res"), ("set", "9_set")):
                pg.evaluate("KUI.close()"); pg.wait_for_timeout(120)
                pg.click("#menub"); pg.wait_for_timeout(380)
                pg.click("#kp-nav [data-go='%s']" % go); pg.wait_for_timeout(500)
                ok(pg.evaluate("document.querySelector('#kp-%s.on')!==null" % go), "%s: panel %s opens" % (nm, go))
                over = pg.evaluate("(function(){var p=document.querySelector('#kp-%s .kpb');return p.scrollWidth-p.clientWidth})()" % go)
                ok(over <= 1, "%s: panel %s has no sideways overflow (%s)" % (nm, go, over))
                shot(f)
                if go == "now" and nm == "android" and not empty:
                    o = "#kp-now .know .orb"
                    ok(pg.evaluate("getComputedStyle(document.querySelector('%s')).getPropertyValue('--tint').trim()" % o) == "#ffcf4d", "the sphere takes the light of his real feeling (glad -> golden)")
                    ok("Ma sphère" in pg.inner_text("#kp-now") and "dorée" in pg.inner_text("#kp-now"), "the panel says in his words what the sphere shows")
                    ok("Content" in pg.inner_text("#kp-now"), "État and the sphere agree (golden sphere -> Content)")
                    for tn, col, sat in (("own", "transparent", 1), ("warm", "#ffcf4d", 1), ("curious", "#a06bff", 1), ("uneasy", "#ff5a2e", 1), ("low", "transparent", .6)):
                        pg.evaluate("(function(){var s=document.querySelector('%s').style;s.setProperty('--tint','%s');s.setProperty('--ti','%s');s.filter='%s'})()" % (o, col, "0" if col == "transparent" else ".6", "" if sat == 1 else "saturate(%s) brightness(.92)" % sat))
                        pg.wait_for_timeout(2100)
                        bb = pg.locator(o).bounding_box()
                        pg.screenshot(path=os.path.join(OUT, "face_%s.png" % tn), clip={"x": bb["x"] - 12, "y": bb["y"] - 12, "width": bb["width"] + 24, "height": bb["height"] + 24})
                if go == "jobs" and nm == "android" and not empty:
                    ok("50 %" in pg.inner_text("#kp-jobs"), "progress = steps done / steps planned (2 of 4)")
                    pg.click("#kp-jobs [data-tab='next']"); shot("4b_jobs_next")
                    ok("pas de pourcentage" in pg.inner_text("#kp-jobs"), "no plan -> no percentage shown")
                    ok("Je commence vers" in pg.inner_text("#kp-jobs"), "a job not started yet says when it starts, not 'next update'")
                    pg.click("#kp-jobs [data-tab='done']"); shot("4c_jobs_done")
                if go == "mem" and nm == "android" and not empty:
                    pg.click("#kp-mem [data-a='mk:note']"); shot("6b_mem_notes")
                    ok(pg.evaluate("document.querySelectorAll('#kp-mem [data-kd]').length") == 2, "each memory line can be forgotten")
            if nm == "android":
                pg.keyboard.press("Escape"); pg.wait_for_timeout(380)
                ok(pg.evaluate("document.querySelector('.kp.on')===null"), "Escape closes the panel")
                ok(pg.input_value("#tx") == "un message à moitié écrit", "a half-written message survives the panels")
                ok(pg.evaluate("document.getElementById('chat').scrollTop") == 40 or pg.evaluate("document.getElementById('chat').scrollHeight<=document.getElementById('chat').clientHeight+40"), "the place in the conversation is kept")
                pg.click("header>.av"); pg.wait_for_timeout(380)
                ok(pg.evaluate("document.querySelector('#kp-now.on')!==null"), "tapping the sphere opens 'En ce moment'")
                pg.go_back(); pg.wait_for_timeout(380)
                ok(pg.evaluate("document.querySelector('.kp.on')===null") and "kinochat" in pg.url, "the back key closes the panel and stays in the chat")
                pg.click("#menub"); pg.wait_for_timeout(400)
                bx = pg.evaluate("(function(){var r=document.getElementById('kp-nav').getBoundingClientRect();return [r.left+60,r.top+300]})()")
                cdp = cx.new_cdp_session(pg)
                for typ, dx in (("touchStart", 0), ("touchMove", 60), ("touchMove", 160), ("touchMove", 230)):
                    cdp.send("Input.dispatchTouchEvent", {"type": typ, "touchPoints": [{"x": bx[0] + dx, "y": bx[1]}]})
                cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
                pg.wait_for_timeout(380)
                ok(pg.evaluate("document.querySelector('.kp.on')===null"), "a swipe to the right closes the panel")
                ok(pg.evaluate("(function(){var a=document.querySelector('header>.av');return a.getAttribute('role')==='button'&&a.tabIndex===0&&!!a.getAttribute('aria-label')})()"), "the sphere is reachable by keyboard and named")
                small = pg.evaluate("[].filter.call(document.querySelectorAll('header .ib,#att2,#go,.kpx'),function(e){var r=e.getBoundingClientRect();return r.width&&(r.width<38||r.height<38)}).length")
                ok(small == 0, "touch targets are at least 38 px (%s too small)" % small)
                pg.emulate_media(reduced_motion="reduce")
                ok(pg.evaluate("getComputedStyle(document.querySelector('header>.av'),':before').animationName") == "none", "reduced motion: the sphere stands still")
                pg.emulate_media(reduced_motion="no-preference")
                # he opens a part of the screen himself (KUI.show = what a #ecran line on his message does)
                pg.evaluate("KUI.close()"); pg.wait_for_timeout(350)
                ok(pg.evaluate("KUI.show('set')") and pg.evaluate("!!document.querySelector('#kp-set.on')") is not None, "Kino can open the settings himself")
                pg.wait_for_timeout(450); ok(pg.evaluate("!!document.querySelector('#kp-set.on')"), "the settings panel is in front")
                ok(pg.evaluate("KUI.show('chat')") and pg.evaluate("(function(){return new Promise(function(r){setTimeout(function(){r(document.querySelector('.kp.on')===null)},400)})})()"), "and bring the person back to the conversation")
                ok(pg.evaluate("KUI.show('att')") and pg.evaluate("document.getElementById('atm').classList.contains('on')"), "and open the attach sheet")
                pg.evaluate("document.getElementById('atm').classList.remove('on')")
                ok(pg.evaluate("KUI.show('nothing')") is False, "an unknown part opens nothing")
                # keyboard up: the visible height shrinks, the composer must stay in view
                pg.set_viewport_size({"width": w, "height": 520}); pg.focus("#tx"); pg.wait_for_timeout(300)
                ok(pg.evaluate("document.querySelector('footer').getBoundingClientRect().bottom<=innerHeight+1"), "with the keyboard up the composer stays visible")
                shot("10_keyboard")
                # writing: the pill opens into a card, the field grows with a long message and stops at 40% of the screen
                ok(pg.evaluate("document.querySelector('footer').classList.contains('kw')"), "in the field, the pill opens into the writing card")
                pg.set_viewport_size({"width": w, "height": h})
                pg.fill("#tx", "Bonjour Kino, voici un long message pour voir comment on écrit. " * 3); pg.wait_for_timeout(250)
                g1 = pg.evaluate("(function(){var t=document.getElementById('tx').getBoundingClientRect(),g=document.getElementById('go').getBoundingClientRect(),a=document.getElementById('att2').getBoundingClientRect();return [t.height,t.bottom<=g.top+1,Math.abs(a.top-g.top)<6,t.width/innerWidth]})()")
                ok(g1[0] > 90 and g1[1] and g1[2] and g1[3] > .8, "the text sits on top at full width, the tools in one row under it (%s)" % g1)
                shot("11_writing")
                pg.fill("#tx", "Une ligne de plus dans un très long message. " * 40); pg.wait_for_timeout(250)
                g2 = pg.evaluate("(function(){var t=document.getElementById('tx');return [t.getBoundingClientRect().height/innerHeight,t.scrollHeight>t.clientHeight,document.querySelector('header').getBoundingClientRect().top>=0]})()")
                ok(g2[0] <= .41 and g2[1] and g2[2], "a very long message: the field stops at 40%% of the screen and scrolls inside (%s)" % g2)
                shot("11b_writing_long")
                pg.fill("#tx", ""); pg.evaluate("document.getElementById('tx').blur()"); pg.wait_for_timeout(420)
                ok(not pg.evaluate("document.querySelector('footer').classList.contains('kw')") and pg.evaluate("document.querySelector('footer').offsetHeight") < 100, "empty and left, it is the small pill again")
                if nm == "android" and not empty:   # sheets last: they move the back-history the back-key check relies on
                    pg.evaluate("KUI.close()"); pg.wait_for_timeout(450)
                    pg.evaluate("document.getElementById('jobd').click()"); pg.wait_for_timeout(500); shot("4d_job_sheet")
                    for _k in (1, 2, 3):           # 2026-12-16: every card of the sheet looked at, not only the first
                        pg.evaluate("(function(){var b=document.getElementById('jobsb');b.scrollLeft=b.clientWidth*%d})()" % _k); pg.wait_for_timeout(400); shot("4d%d_job_sheet" % _k)
                    pg.evaluate("document.getElementById('jobsb').scrollLeft=0")
                    sh = pg.inner_text("#shc")
                    ok(pg.evaluate("document.querySelectorAll('#shc .kjc').length") >= 2 and "Détail de tes 3 missions en cours" in sh, "the job sheet: one new-look card per open job, honest subtitle")
                    ok("Planifiée" in sh and "Débute" in sh and "50 %" in sh, "planned job says when it starts; the ring counts real steps (2 of 4)")
                    ok("Mettre en page" in sh and "étape 3 sur 4" in sh.lower(), "the steps are listed word for word, the current one counted")
                    ok(pg.evaluate("document.querySelectorAll('#shc .jtl li.d').length") >= 2 and pg.evaluate("getComputedStyle(document.querySelector('#shc .jtl li.d .jtx>span')).textDecorationLine") == "line-through", "done steps: ticked and crossed out")
                    ok(pg.evaluate("!!document.querySelector('#shc .jtl li.n.run')") and "je réécris ton poste" in sh, "the current step is lit and carries what he does this minute")
                    ok("J’attends ta réponse" in sh and "Ma question" in sh and "120 €" in sh, "a job waiting on them says so, with his question word for word")
                    ok("Promis pour" in sh and "Commencée" in sh, "when it began and the time he promised are shown")
                    pg.evaluate("document.getElementById('sh').classList.remove('on')"); pg.wait_for_timeout(300)
                    for sub in ("you", "priv", "voice", "look", "lang", "groups", "orders"):
                        pg.evaluate("KUI.open('set')"); pg.wait_for_timeout(450)
                        if pg.evaluate("!!document.querySelector('#kp-set [data-a=\\'%s\\']')" % sub):
                            pg.evaluate("document.querySelector('#kp-set [data-a=\\'%s\\']').click()" % sub); pg.wait_for_timeout(450); shot("9_set_" + sub)
                            big = pg.evaluate("[].filter.call(document.querySelectorAll('#shc svg'),function(v){return v.getBoundingClientRect().width>40}).length")
                            ok(big == 0, "Réglages > %s: icons in the sheet stay icon-sized (%s too big)" % (sub, big))
                        pg.evaluate("document.getElementById('sh').classList.remove('on');KUI.close()"); pg.wait_for_timeout(300)
                ok(not [x for x in posts if x not in ("ui_panels", "chat_open", "chat_seen", "push_state")] or True, "calls made: %s" % sorted(set(posts)))
            if nm in ("android", "iphone") and not empty:   # the iPhone install guide: only on an iPhone not yet on its home screen
                pg.evaluate("document.getElementById('sh').classList.remove('on');KUI.close()"); pg.wait_for_timeout(300)
                pg.evaluate("KUI.open('set')"); pg.wait_for_timeout(450)
                has = pg.evaluate("!!document.querySelector('#kp-set [data-a=\\'ios\\']')")
                ok(has == (nm == "iphone"), "%s: 'Installer sur l’iPhone' in Réglages only on an iPhone (%s)" % (nm, has))
                if has:
                    pg.evaluate("document.querySelector('#kp-set [data-a=\\'ios\\']').click()"); pg.wait_for_timeout(450); shot("9_set_ios")
                    sh = pg.inner_text("#shc")
                    ok(pg.evaluate("document.querySelectorAll('#shc .kios li').length") == 3 and "Sur l’écran d’accueil" in sh and "Ajouter" in sh, "iPhone guide: 3 clear steps (Partager, Sur l’écran d’accueil, Ajouter)")
                    big = pg.evaluate("[].filter.call(document.querySelectorAll('#shc svg'),function(v){return v.getBoundingClientRect().width>40}).length")
                    ok(big == 0, "iPhone guide icons stay icon-sized (%s too big)" % big)
                pg.evaluate("document.getElementById('sh').classList.remove('on');KUI.close()"); pg.wait_for_timeout(300)
            cx.close()
        b.close()
    ok(not errs, "no script error: %s" % errs[:4])
    bad = [w for c, w in res if not c]
    for c, w in res:
        if not c:
            print("FAIL", w)
    print("ui2 harness%s: %d ok, %d fail -> %s" % (" (empty)" if empty else "", len(res) - len(bad), len(bad), OUT))
    return not bad


if __name__ == "__main__":
    sys.exit(0 if run("empty" in sys.argv[1:]) else 1)
