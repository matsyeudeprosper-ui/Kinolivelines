"""Shared production turn / Lab transport regression; no network or private state."""
import builtins
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"robots"))
import kino_one
from kino_lab_model import free_router_payload
from kino_lab_dialogue import LabDialogue
from kino_lab_shared_turn import shared_turn

BASE = "d237f598080d116b8ec9c174f1fe6a0839ded824"
CHAT = {"id":"fixture","uid":"fixture-user","app":"kinochat","msgs":[{"role":"user","text":"Bonjour","t":1760000000}]}

class SharedTurnTests(unittest.TestCase):
    def test_default_production_prompt_unchanged(self):
        old = types.ModuleType("baseline_kino_one")
        old.__file__ = str(Path(tempfile.gettempdir())/"baseline_kino_one.py")
        source = subprocess.check_output(["git","show",BASE+":live/robots/kino_one.py"])
        exec(compile(source,old.__file__,"exec"),old.__dict__)
        # Deterministic production dependencies, never real services.
        modules = {
            "kino_missions": types.SimpleNamespace(chat_line=lambda _: "fixture mission", OPEN=("open",), for_uid=lambda _: []),
            "kino_person": types.SimpleNamespace(_load=lambda: {}),
            "kino_chatapp": types.SimpleNamespace(elsewhere=lambda _: "fixture other channel"),
        }
        with patch.dict(sys.modules,modules):
            self.assertEqual(old.prompt(CHAT,"facts","memory","time"),kino_one.prompt(CHAT,"facts","memory","time"))
            self.assertEqual(old.system(),kino_one.system())
            self.assertEqual(old.parse("Bonjour\n#fil suite"),kino_one.parse("Bonjour\n#fil suite"))

    def test_lab_uses_production_turn_and_real_broker_wire(self):
        def broker(system,history):
            self.assertTrue(system.startswith(kino_one.system()))
            self.assertIn(kino_one.LAB_TURN_BOUNDARY,system)
            payload=json.loads(free_router_payload(system,history,"auto:kinolab"))
            self.assertEqual(payload["model"],"auto:kinolab")
            self.assertNotIn("tools",payload)
            self.assertIn("你好",payload["messages"][1]["content"])
            return "#message\nBonjour\n#email test@example.invalid\n#fil private"
        model=Mock(side_effect=broker)
        forbidden={"kino_missions","kino_person","kino_chatapp","kino_core","kino_debate","kino_helpers"}
        real_import=builtins.__import__
        def checked_import(name,*args,**kwargs):
            if name in forbidden:
                raise AssertionError("Unexpected production dependency: "+name)
            return real_import(name,*args,**kwargs)
        with patch("builtins.__import__",side_effect=checked_import), patch("builtins.open",side_effect=AssertionError("unexpected file access")), patch.object(kino_one,"_log",side_effect=AssertionError("unexpected log")), patch.object(kino_one,"local_times",side_effect=AssertionError("unexpected production time context")), patch.object(kino_one,"turn",wraps=kino_one.turn) as turn:
            result=shared_turn(model,[{"role":"user","text":"你好"}])
            turn.assert_called_once()
        model.assert_called_once()
        self.assertEqual(result["reply"],"Bonjour")
        self.assertEqual(result["external_actions"],0)
        self.assertEqual(result["action_requests_blocked"],1)

    def test_failure_does_not_retry_or_fall_back(self):
        model=Mock(return_value=None)
        with self.assertRaises(RuntimeError):
            shared_turn(model,[{"role":"user","text":"Hello"}])
        model.assert_called_once()

    def test_long_history_fits_real_broker_without_losing_latest(self):
        def broker(system,history):
            p=json.loads(free_router_payload(system,history,"auto:kinolab"))
            self.assertIn("latest",p["messages"][1]["content"])
            return "OK"
        h=[]
        for _ in range(9):
            h += [{"role":"user","text":"界"*4000},{"role":"assistant","text":"界"*12000}]
        h.append({"role":"user","text":"latest"})
        self.assertEqual(shared_turn(broker,h)["reply"],"OK")

    def test_dialogue_persists_shared_turn_and_silence(self):
        model=Mock(side_effect=["Reply","…","Next"])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"history.json"
            self.assertEqual(LabDialogue(model,state_path=p).turn("First")["reply"],"Reply")
            self.assertEqual(LabDialogue(model,state_path=p).turn("Second")["reply"],"")
            self.assertEqual(LabDialogue(model,state_path=p).turn("Third")["reply"],"Next")
            self.assertEqual(len(json.loads(p.read_text())),6)
            self.assertIn("First",json.loads(model.call_args.args[1])[0]["text"])

    def test_invalid_isolated_context_rejected_before_provider(self):
        model=Mock()
        with self.assertRaises(ValueError):
            kino_one.turn(model,CHAT,"","","",model="lab",environment="lab")
        model.assert_not_called()

if __name__=="__main__":
    unittest.main()
