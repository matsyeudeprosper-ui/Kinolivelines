"""Actual bundled production UI + shared turn + Lab HTTP, no live AI."""
import http.client
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock
from playwright.sync_api import sync_playwright, expect

LIVE = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(LIVE/"robots"))
from kino_lab_release import build, verify
from kino_lab_production_ui import ProductionUI
from kino_lab_server import create_server
from kino_lab_model import free_router_payload
from kino_lab_chat_contract import LabChatContract, CHAT_ID
from kino_lab_dialogue import LabDialogue

TOKEN = "fixture"*9
BASE = "d237f598080d116b8ec9c174f1fe6a0839ded824"
REPLY = "Bonjour, réponse synthétique du vrai moteur partagé."

class ParityApplication(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.model=Mock(side_effect=self.reply)
        self.state=self.root/"history.json"
        self.receipts=self.root/"receipts.json"

    def reply(self,system,history):
        payload=json.loads(free_router_payload(system,history,"auto:kinolab"))
        self.assertIn("ISOLATED LAB ENVIRONMENT",system)
        self.assertNotIn("tools",payload)
        return REPLY

    def test_receipts_and_restart(self):
        body={"op":"send","id":CHAT_ID,"text":"fixture","request_id":"a"*32}
        a=LabChatContract(LabDialogue(self.model,state_path=self.state),self.receipts)
        self.assertEqual(a.dispatch(body),(200,{"ok":True}))
        self.assertEqual(a.dispatch(body),(200,{"ok":True}))
        b=LabChatContract(LabDialogue(self.model,state_path=self.state),self.receipts)
        self.assertEqual(b.dispatch(body),(200,{"ok":True}))
        self.assertEqual(b.dispatch(dict(body,text="different"))[0],409)
        self.model.assert_called_once()
        self.assertEqual(b.dispatch({"op":"get","id":CHAT_ID})[1]["msgs"][-1]["text"],REPLY)
        self.model.side_effect=RuntimeError("fixture failure")
        uncertain=dict(body,request_id="b"*32)
        self.assertEqual(b.dispatch(uncertain)[0],503)
        c=LabChatContract(LabDialogue(self.model,state_path=self.state),self.receipts)
        self.assertEqual(c.dispatch(uncertain)[0],409)
        self.assertEqual(self.model.call_count,2)

    def test_actual_production_ui_with_shared_turn(self):
        release=self.root/"release"
        digest=build(LIVE/"robots",release,BASE)
        self.assertEqual(verify(release,digest),BASE)
        self.assertEqual((release/"kinolab_web/production.html").read_bytes(),
                         (LIVE/"kinochat_page.html").read_bytes())
        ui=ProductionUI(release/"kinolab_web")
        s=create_server(TOKEN,self.model,port=0,state_path=self.state,
                        production_ui=ui,receipt_path=self.receipts)
        t=threading.Thread(target=s.serve_forever,daemon=True)
        t.start()
        self.addCleanup(t.join,5)
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        origin="http://%s:%s"%s.server_address
        def post(body,token=None):
            h={"Content-Type":"application/json"}
            if token:h["Authorization"]="Bearer "+token
            c=http.client.HTTPConnection(*s.server_address,timeout=5)
            try:
                c.request("POST","/api/chat",json.dumps(body),h)
                r=c.getresponse()
                r.read()
                return r.status
            finally:c.close()
        self.assertEqual(post({"op":"list"}),401)
        self.assertEqual(post({"op":"pay"},TOKEN),403)
        self.model.assert_not_called()
        blocked=[]
        with sync_playwright() as p:
            browser=p.chromium.launch(args=["--disable-background-networking"])
            context=browser.new_context(viewport={"width":390,"height":844},is_mobile=True,
                                        has_touch=True,locale="fr-FR",service_workers="block")
            def route(r):
                if not r.request.url.startswith(origin+"/"):
                    blocked.append(r.request.url)
                    r.abort()
                else:r.continue_()
            context.route("**/*",route)
            context.route_web_socket("**/*",lambda ws:ws.close())
            page=context.new_page()
            page.goto(origin+"/kinochat?v=1")
            page.locator("#token").fill(TOKEN)
            page.get_by_role("button",name="Connect").click()
            frame=page.frame_locator("iframe")
            expect(frame.locator("#tx")).to_be_visible(timeout=15000)
            expect(frame.locator("#st")).to_have_text("en ligne",timeout=20000)
            expect(frame.locator("#callb")).to_be_disabled()
            expect(frame.locator("#att")).to_be_disabled()
            frame.locator("#tx").fill("Test de la vraie interface")
            frame.locator("#go").click()
            expect(frame.locator("#chat")).to_contain_text(REPLY,timeout=20000)
            expect(frame.locator("#chat")).to_contain_text("Test de la vraie interface")
            self.model.assert_called_once()
            self.assertIn("Test de la vraie interface",json.loads(self.model.call_args.args[1])[0]["text"])
            page.screenshot(path="kino-lab-integrated-parity.png")
            page.locator("#lock").click()
            expect(page.locator("#token")).to_be_visible()
            context.close()
            browser.close()
        self.assertEqual(blocked,[])
        print("SHARED_PRODUCTION_PAGE_AND_TURN_INTEGRATED_OFFLINE")

if __name__=="__main__":
    unittest.main()
