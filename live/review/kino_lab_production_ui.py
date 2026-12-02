"""Offline mobile browser test of the actual production Kino Chat source.

No production server, credentials, data, model or external actions. Every browser
request is intercepted; unsupported endpoints fail closed. This is a contract
fixture, NOT the deployable Lab adapter or an authentication implementation.
"""
import hashlib
import json
from pathlib import Path
import time
from urllib.parse import urlsplit, parse_qs

SOURCE = Path(__file__).resolve().parents[1]
BASELINE = "d237f598080d116b8ec9c174f1fe6a0839ded824"
PAGE_BLOB = "c7e5162895aa224eabbe817a94f011668bff572c"
ORIGIN = "https://kinolab.invalid"
CHAT_ID = "lab-fixture"
REPLY = "Réponse synthétique de Kino Lab."
PAGE = SOURCE / "kinochat_page.html"


def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


class Fixture:
    def __init__(self):
        self.messages = []
        self.denied = []
        self.accepted = []
        self.page = PAGE.read_bytes()
        if git_blob(self.page) != PAGE_BLOB:
            raise RuntimeError("Production UI source changed: review and update baseline lock")

    def state(self):
        return {"id": CHAT_ID, "status": "idle", "msgs": list(self.messages),
                "pins": [], "jobs": [], "km": ""}

    def dispatch(self, method, url, body=None):
        target = urlsplit(url)
        path = target.path
        if target.scheme != "https" or target.netloc != "kinolab.invalid":
            self.denied.append(("external", path))
            return 403, "application/json", b'{"ok":false,"err":"lab_external_blocked"}'
        if method == "GET" and path == "/kinochat" and target.query == "v=1":
            return 200, "text/html; charset=utf-8", self.page
        if method == "GET" and path in ("/kinochat.png", "/kinochat_round.png"):
            return 200, "image/png", (SOURCE / "static/kinochat_round.png").read_bytes()
        if method == "GET" and path == "/kinochat.webmanifest":
            return self.response({"name": "Kino Lab fixture", "start_url": "/kinochat?v=1"})
        if method == "GET" and path == "/chat_list":
            self.accepted.append(path)
            return self.response({"chats": [{"id": CHAT_ID, "archived": False}]})
        if method == "GET" and path == "/chat_get" and parse_qs(target.query).get("id") == [CHAT_ID]:
            self.accepted.append(path)
            return self.response(self.state())
        if method == "POST" and path in ("/chat_open", "/chat_send"):
            try:
                payload = json.loads(body or "")
                if not isinstance(payload, dict) or payload.get("id") != CHAT_ID:
                    raise ValueError()
                if path == "/chat_open" and set(payload) == {"id"}:
                    self.accepted.append(path)
                    return self.response({"ok": True})
                if path != "/chat_send" or set(payload) != {"id", "text"}:
                    raise ValueError()
                msg = payload["text"]
                if not isinstance(msg, str) or not msg.strip() or len(msg) > 4000:
                    raise ValueError()
            except (ValueError, TypeError, KeyError):
                return self.response({"ok": False, "err": "lab_invalid"}, 400)
            t = time.time()
            self.messages.extend([{"role": "user", "text": msg, "t": t},
                                  {"role": "ai", "text": REPLY, "t": t + 0.001}])
            self.accepted.append(path)
            return self.response({"ok": True})
        self.denied.append((method, path))
        return self.response({"ok": False, "err": "lab_not_available"}, 403)

    @staticmethod
    def response(data, status=200):
        return status, "application/json", json.dumps(data, ensure_ascii=False).encode()

    def route(self, route):
        req = route.request
        status, mime, body = self.dispatch(req.method, req.url, req.post_data)
        route.fulfill(status=status, content_type=mime, body=body,
                      headers={"Cache-Control": "no-store"})


def run_browser():
    from playwright.sync_api import sync_playwright, expect
    fixture = Fixture()
    assert fixture.dispatch("GET", ORIGIN + "/kinochat?v=1")[2] == PAGE.read_bytes()
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--disable-background-networking"])
        context = browser.new_context(viewport={"width": 390, "height": 844},
                                      is_mobile=True, has_touch=True, locale="fr-FR",
                                      service_workers="block")
        context.route("**/*", fixture.route)
        context.add_init_script("""try {
            localStorage.setItem('kcTour','1');
            localStorage.setItem('kcNAsk','1');
            localStorage.setItem('owlLang','fr');
        } catch(e) {}""")
        page = context.new_page()
        page.route_web_socket("**/*", lambda ws: ws.close())
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        response = page.goto(ORIGIN + "/kinochat?v=1")
        assert response.status == 200 and response.body() == fixture.page
        page.wait_for_function("document.querySelector('#st').textContent === 'en ligne'")
        expect(page.locator("#callb")).to_be_visible()
        expect(page.locator("#tx")).to_be_visible()
        page.locator("#tx").fill("Test de parité Kino")
        page.locator("#go").click()
        expect(page.locator("#chat")).to_contain_text(REPLY, timeout=15000)
        expect(page.locator("#chat")).to_contain_text("Test de parité Kino")
        assert fixture.accepted.count("/chat_send") == 1
        assert len(fixture.messages) == 2
        # Probe known unsupported capabilities; never allow them to leave the fixture.
        for endpoint in ("chat_pay_card", "chat_pay_crypto", "live_session",
                         "chat_doc", "chat_image", "grp_send", "kino_req", "push_sub"):
            status = page.evaluate("""async path => (await fetch('/'+path, {
                method:'POST', headers:{'Content-Type':'application/json'},body:'{}'
            })).status""", endpoint)
            assert status == 403, endpoint
        assert fixture.dispatch("GET", "https://chat.kinoverseai.com/kinochat")[0] == 403
        assert not errors, errors
        out = Path("kino-lab-production-fixture.png")
        page.screenshot(path=str(out))
        context.close()
        browser.close()
    print("PRODUCTION_SOURCE_BYTES_VERIFIED")
    print("MOBILE_PRODUCTION_CHAT_FIXTURE_PASSED")
    print("UNSUPPORTED_ACTIONS_DENIED")
    print("No live model or deployment. Fixture screenshot:", out)


if __name__ == "__main__":
    run_browser()
