"""Production episodic algorithms in an isolated Lab store. Synthetic models only."""
import builtins
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"robots"))
import kino_episodes as E
from kino_lab_dialogue import LabDialogue
from kino_lab_shared_turn import shared_turn

BASE = "d237f598080d116b8ec9c174f1fe6a0839ded824"
class EpisodicParity(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.path = self.root/"episodes-parity-v1.json"
        self.prod = self.root/"production-fixture.json"
        self.prod.write_text(json.dumps({"production-user":{"facts":[{"text":"PRODUCTION_PRIVATE_SENTINEL"}]}}))
        self.guard = patch.object(E,"STORE",str(self.prod))
        self.guard.start()
        self.addCleanup(self.guard.stop)

    def test_existing_production_algorithm_and_store_unchanged(self):
        old = types.ModuleType("baseline_kino_episodes")
        old.__file__ = str(self.root/"baseline.py")
        source = subprocess.check_output(["git","show",BASE+":live/robots/kino_episodes.py"])
        exec(compile(source,old.__file__,"exec"),old.__dict__)
        old.STORE = str(self.prod)
        self.assertEqual(E.facts("production-user"),old.facts("production-user"))
        with E.lab_store(self.path):
            self.assertEqual(E.facts("production-user"),[])
            self.assertEqual(E.facts("lab-owner"),[])
        self.assertEqual(E.facts("production-user"),["PRODUCTION_PRIVATE_SENTINEL"])
        self.assertFalse(self.path.exists())

    def test_actual_production_harvest_recall_and_consolidation(self):
        now=int(time.time())
        start=now-9*86400
        end=start+3600
        chat={"msgs":[{"role":"user","text":"I bought a purple bicycle in Lyon","t":start+10}]}
        brain=Mock()
        brain.ask_json.return_value={"episodes":[{"what":"Member bought a purple bicycle in Lyon","importance":5,"kind":"life","tags":["purple","bicycle","lyon"],"feel":"happy"}]}
        before=self.prod.read_bytes()
        with E.lab_store(self.path):
            ids=E.write_day("lab-owner",[chat],start,end,brain)
            self.assertEqual(ids,["e1"])
            self.assertIn("purple bicycle",E.block("lab-owner",chat))
            brain.ask_json.return_value={"facts":[{"text":"Member owns a purple bicycle","importance":5,"from":ids}],"keep":ids}
            result=E.consolidate("lab-owner",brain,force=True)
            self.assertEqual(result["facts_added"],1)
        self.assertEqual(self.prod.read_bytes(),before)
        self.assertEqual(brain.ask_json.call_count,2)
        def model(system,history):
            prompt=json.loads(history)[0]["text"]
            self.assertIn("Member owns a purple bicycle",prompt)
            self.assertIn("Member bought a purple bicycle",prompt)
            self.assertNotIn("PRODUCTION_PRIVATE_SENTINEL",prompt)
            return "Fixture answer"
        model=Mock(side_effect=model)
        state=self.root/"history.json"
        self.assertEqual(LabDialogue(model,state_path=state,episode_path=self.path).turn("Tell me about the purple bicycle")["reply"],"Fixture answer")
        model.assert_called_once()
        with E.lab_store(self.path):
            self.assertEqual(E.facts("lab-owner"),["Member owns a purple bicycle"])
            self.assertGreater(E.admin_view("lab-owner")["episodes"][0]["recalls"],0)

    def test_lab_does_not_import_production_affect_or_read_production_store(self):
        real=builtins.__import__
        def checked(name,*args,**kwargs):
            if name=="kino_inner":
                raise AssertionError("Unexpected production affect import")
            return real(name,*args,**kwargs)
        model=Mock(return_value="OK")
        with patch("builtins.__import__",side_effect=checked):
            self.assertEqual(shared_turn(model,[{"role":"user","text":"hello bicycle"}],episode_path=self.path)["reply"],"OK")
        self.assertFalse(self.path.exists())

    def test_invalid_store_fails_closed_before_inference(self):
        self.path.write_text(json.dumps({"production-user":{"facts":[]}}))
        model=Mock()
        with self.assertRaises(ValueError):
            shared_turn(model,[{"role":"user","text":"hello"}],episode_path=self.path)
        model.assert_not_called()
        with self.assertRaises(ValueError):
            with E.lab_store(self.prod):
                pass

if __name__=="__main__":
    unittest.main()
