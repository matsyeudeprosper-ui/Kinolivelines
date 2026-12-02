"""Separate non-admin model broker host. Never run as Administrator or Lab.

This host does not discover credentials or choose models. The owner must first
verify a free-only route on the existing router, configure its upstream quota,
and supply a separate router access credential in the private broker directory.
The approval flag is an operator attestation, not proof of upstream pricing.
Only the dedicated named chain auto:kinolab is permitted. The upstream router
may perform fallback inside that chain; Lab does not select individual providers.
"""
import argparse
import json
from pathlib import Path
import sys
import time

from kino_lab_launcher import require_windows_identity
from kino_lab_model import FreeRouterBroker
from kino_lab_pipe import LocalBrokerPipe, _sid

ROOT = Path(r"C:\KinoLab\broker")


def read_broker_config(path):
    if not path.is_file() or path.is_symlink() or getattr(path.stat(), "st_file_attributes", 0) & 0x400:
        raise ValueError("Dedicated broker configuration required")
    with path.open("rb") as f:
        raw = f.read(16385)
    if len(raw) > 16384:
        raise ValueError("Broker configuration too large")
    config = json.loads(raw)
    if not isinstance(config, dict) or set(config) != {
        "lab_sid", "broker_sid", "ipc_key", "router_key", "model",
        "max_calls", "free_only_reviewed"
    }:
        raise ValueError("Unexpected broker configuration fields")
    if _sid(config["lab_sid"]) == _sid(config["broker_sid"]):
        raise ValueError("Separate broker identity required")
    key = config["ipc_key"]
    if not isinstance(key, str) or len(key) != 64 or any(c not in "0123456789abcdefABCDEF" for c in key):
        raise ValueError("Invalid IPC key")
    if config["free_only_reviewed"] is not True:
        raise ValueError("Owner must verify free-only router policy")
    model = config["model"]
    if model != "auto:kinolab":
        raise ValueError("Only the explicitly reviewed Kino Lab named chain is permitted")
    return config


def run(root=ROOT):
    actual = require_windows_identity("kinolabbroker")
    for p in (root, root / "data"):
        if not p.is_dir() or p.is_symlink() or getattr(p.stat(), "st_file_attributes", 0) & 0x400:
            raise ValueError("Dedicated private broker directories required")
    c = read_broker_config(root / "config.json")
    if c["broker_sid"] != actual:
        raise RuntimeError("Broker configuration identity mismatch")
    adapter = FreeRouterBroker(c["router_key"], c["model"],
                               attempt_store=root / "data" / "attempts.sqlite",
                               max_calls=c["max_calls"])
    adapter.verify_named_chain()
    with LocalBrokerPipe(c["lab_sid"], actual) as pipe:
        while True:
            try:
                pipe.serve_one(bytes.fromhex(c["ipc_key"]), adapter)
            except TimeoutError:
                continue
            except (ValueError, OSError, RuntimeError, EOFError):
                # No request or credential details in errors. Do not retry
                # upstream calls; the client may submit a new request itself.
                time.sleep(.2)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--activate-reviewed-broker", action="store_true")
    args = p.parse_args()
    if not args.activate_reviewed_broker:
        p.error("Explicit reviewed activation required")
    try:
        run()
    except Exception as e:
        print("LAB_BROKER_STOPPED:", type(e).__name__, file=sys.stderr)
        sys.exit(1)
