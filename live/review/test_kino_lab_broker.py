"""Offline protocol tests and actual Windows named-pipe transport smoke."""
import csv
import json
import os
from pathlib import Path
import queue
import secrets
import subprocess
import sys
import threading
import unittest
from unittest.mock import Mock, patch
import tempfile
 
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"robots"))
from kino_lab_broker import broker_exchange, client_exchange
from kino_lab_broker_host import read_broker_config, run as run_broker
from kino_lab_pipe import LocalBrokerPipe, PipeModel
from kino_lab_model import FreeRouterBroker

KEY = b"k"*32
HISTORY = json.dumps([{"role":"user","text":"こんにちは"}],ensure_ascii=False)


class MemoryChannel:
    def __init__(self, inbound, outbound):
        self.inbound, self.outbound = inbound, outbound
    def send(self, raw, timeout):
        self.outbound.put(raw,timeout=min(timeout,1))
    def receive(self, maximum, timeout):
        raw = self.inbound.get(timeout=min(timeout,1))
        if len(raw)>maximum:
            raise ValueError("Too large")
        return raw


class BrokerTests(unittest.TestCase):
    def pair(self, key, adapter, history=HISTORY):
        a,b = queue.Queue(),queue.Queue()
        errors = []
        def server():
            try:
                broker_exchange(MemoryChannel(a,b),KEY,adapter)
            except Exception as e:
                errors.append(e)
        t = threading.Thread(target=server,daemon=True)
        t.start()
        try:
            return client_exchange(MemoryChannel(b,a),key,"Kino",history)
        finally:
            t.join(3)
            self.assertFalse(t.is_alive())

    def test_authenticated_multilingual_dialogue(self):
        adapter = Mock(return_value="مرحبا")
        self.assertEqual(self.pair(KEY,adapter),"مرحبا")
        adapter.assert_called_once_with("Kino",HISTORY)

    def test_wrong_secret_never_dispatches(self):
        adapter = Mock()
        with self.assertRaises(ValueError):
            self.pair(b"x"*32,adapter)
        adapter.assert_not_called()

    def test_invalid_roles_never_dispatch(self):
        adapter = Mock()
        with self.assertRaises(ValueError):
            self.pair(KEY,adapter,'[{"role":"tool","text":"bad"}]')
        adapter.assert_not_called()

    def test_provider_failure_has_no_internal_details(self):
        adapter = Mock(side_effect=RuntimeError("secret fixture detail"))
        with self.assertRaisesRegex(RuntimeError,"^Lab model unavailable$"):
            self.pair(KEY,adapter)
        adapter.assert_called_once()

    def test_broker_requires_reviewed_fixed_model_and_distinct_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"config.json"
            config = {"lab_sid":"S-1-5-21-1-2-3-1234","broker_sid":"S-1-5-21-1-2-3-1235",
                      "ipc_key":"ab"*32,"router_key":"fixture","model":"auto:kinolab",
                      "max_calls":20,"free_only_reviewed":True}
            p.write_text(json.dumps(config),encoding="utf-8")
            self.assertEqual(read_broker_config(p),config)
            for change in ({"model":"auto"},{"model":"auto:default"},{"model":"auto:smart"},{"model":"auto:other"},{"model":"gemini-flash"},{"model":"fusion"},{"free_only_reviewed":False},{"broker_sid":config["lab_sid"]}):
                p.write_text(json.dumps(dict(config,**change)),encoding="utf-8")
                with self.assertRaises(ValueError):
                    read_broker_config(p)

    def test_named_chain_catalog_check_is_read_only_and_exact(self):
        with tempfile.TemporaryDirectory() as tmp:
            adapter = FreeRouterBroker("fixture","auto:kinolab",
                attempt_store=Path(tmp)/"attempts.sqlite",max_calls=1)
            response = Mock()
            response.__enter__ = Mock(return_value=response)
            response.__exit__ = Mock(return_value=False)
            with patch.object(adapter._opener,"open",return_value=response) as request:
                response.read.return_value = b'{"data":[{"id":"auto:default"},{"id":"auto:kinolab"}]}'
                adapter.verify_named_chain()
                req = request.call_args.args[0]
                self.assertEqual(req.full_url,"http://127.0.0.1:3001/v1/models")
                self.assertEqual(req.get_method(),"GET")
                self.assertIsNone(req.data)
                response.read.return_value = b'{"data":[{"id":"auto:default"}]}'
                with self.assertRaisesRegex(RuntimeError,"named chain unavailable"):
                    adapter.verify_named_chain()
                response.read.return_value = b'{"data":[{"id":"AUTO:KINOLAB"}]}'
                with self.assertRaises(RuntimeError):
                    adapter.verify_named_chain()
            # Catalog requests did not consume the one inference reservation.
            adapter._reserve()
            with self.assertRaises(RuntimeError):
                adapter._reserve()

    def test_host_refuses_wrong_identity_before_reading_credentials(self):
        with patch("kino_lab_broker_host.require_windows_identity",side_effect=RuntimeError("wrong account")), patch("kino_lab_broker_host.read_broker_config") as read:
            with self.assertRaises(RuntimeError):
                run_broker()
            read.assert_not_called()

    @unittest.skipUnless(os.name=="nt","Windows transport only")
    def test_actual_windows_pipe(self):
        row = next(csv.reader([subprocess.check_output(
            ["whoami","/user","/fo","csv","/nh"],text=True).strip()]))
        sid = row[1]
        suffix = "test-"+secrets.token_hex(8)
        errors = []
        with LocalBrokerPipe("S-1-5-21-1-2-3-1234",sid,suffix) as pipe:
            def server():
                try:
                    pipe.serve_one(KEY,lambda *_:"fixture",timeout=10)
                except Exception as e:
                    errors.append(e)
            t=threading.Thread(target=server,daemon=True)
            t.start()
            try:
                self.assertEqual(PipeModel(KEY,suffix)("Kino",HISTORY),"fixture")
            finally:
                t.join(12)
            self.assertFalse(t.is_alive())
            self.assertEqual(errors,[])


if __name__ == "__main__":
    unittest.main()
