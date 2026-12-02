"""Dedicated single-owner Lab launcher, never imports the production server.

Real mode requires a local, ACL-protected configuration and explicit operator
activation after OS/network isolation. No implicit credentials, production
fallback, service installation or external calls on startup.
"""
import argparse
import ctypes
import json
import os
from pathlib import Path
import secrets
import sys
import threading
import urllib.request

from kino_lab_model import LabModel
from kino_lab_pipe import PipeModel
from kino_lab_server import create_server, PORT, WEB
from kino_lab_production_ui import ProductionUI
from kino_lab_dialogue import _load_history, _save_history

ROOT = Path(r"C:\KinoLab\runtime")


def read_config(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError("Dedicated Lab configuration required")
    with path.open("rb") as fh:
        raw = fh.read(16385)
    if len(raw) > 16384:
        raise ValueError("Lab configuration too large")
    config = json.loads(raw)
    if not isinstance(config, dict):
        raise ValueError("Unexpected Lab configuration fields")
    if config.get("provider") == "local_free_broker":
        if set(config) != {"token", "provider", "broker_key", "timezone", "reader"}:
            raise ValueError("Unexpected Lab broker configuration fields")
        key = config["broker_key"]
        if not isinstance(key, str) or len(key) != 64 or any(c not in "0123456789abcdefABCDEF" for c in key):
            raise ValueError("Invalid Lab IPC credential")
    elif set(config) != {"token", "api_key", "model", "timezone", "max_calls", "reader"}:
        raise ValueError("Unexpected Lab configuration fields")
    if (not isinstance(config["token"], str) or not 32 <= len(config["token"]) <= 256
            or not config["token"].isascii() or not config["token"].isalnum()):
        raise ValueError("Invalid Lab access token")
    if config["timezone"] is not None and not isinstance(config["timezone"], str):
        raise ValueError("Invalid timezone")
    if type(config["reader"]) is not bool:
        raise ValueError("Invalid reader setting")
    return config


def require_windows_identity(account_name):
    if account_name not in ("kinolab", "kinolabbroker"):
        raise ValueError("Unexpected dedicated runtime identity")
    if os.name != "nt":
        raise RuntimeError("Real Lab runtime requires the prepared Windows identity")
    # Windows identity is checked through the process access token, not an
    # environment variable. This is an additional guard, not an ACL sandbox.
    from ctypes import wintypes as w
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel.GetCurrentProcess.restype = w.HANDLE
    kernel.GetComputerNameW.argtypes = [w.LPWSTR, ctypes.POINTER(w.DWORD)]
    kernel.GetComputerNameW.restype = w.BOOL
    kernel.CloseHandle.argtypes = [w.HANDLE]
    adv.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
    adv.GetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                      w.DWORD, ctypes.POINTER(w.DWORD)]
    adv.LookupAccountNameW.argtypes = [w.LPCWSTR, w.LPCWSTR, ctypes.c_void_p,
                                      ctypes.POINTER(w.DWORD), w.LPWSTR,
                                      ctypes.POINTER(w.DWORD), ctypes.POINTER(w.DWORD)]
    adv.EqualSid.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    token = w.HANDLE()
    if not adv.OpenProcessToken(kernel.GetCurrentProcess(), 8, ctypes.byref(token)):
        raise RuntimeError("Cannot inspect process identity")
    try:
        needed = w.DWORD()
        adv.GetTokenInformation(token, 1, None, 0, ctypes.byref(needed))
        if not needed.value:
            raise RuntimeError("Cannot inspect token user")
        buf = ctypes.create_string_buffer(needed.value)
        if not adv.GetTokenInformation(token, 1, buf, needed, ctypes.byref(needed)):
            raise RuntimeError("Cannot read token user")
        actual_sid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]
        computer = ctypes.create_unicode_buffer(256)
        size = w.DWORD(len(computer))
        if not kernel.GetComputerNameW(computer, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        qualified = computer.value + "\\" + account_name
        sid_size, domain_size, use = w.DWORD(), w.DWORD(), w.DWORD()
        adv.LookupAccountNameW(None, qualified, None, ctypes.byref(sid_size),
                               None, ctypes.byref(domain_size), ctypes.byref(use))
        if not sid_size.value or not domain_size.value:
            raise RuntimeError("Cannot locate dedicated Lab account (Windows error %d)" % ctypes.get_last_error())
        expected = ctypes.create_string_buffer(sid_size.value)
        domain = ctypes.create_unicode_buffer(domain_size.value)
        if not adv.LookupAccountNameW(None, qualified, expected, ctypes.byref(sid_size),
                                       domain, ctypes.byref(domain_size), ctypes.byref(use)):
            raise RuntimeError("Cannot resolve Lab identity")
        if use.value != 1 or domain.value.casefold() != computer.value.casefold():
            raise RuntimeError("Expected local Lab user account")
        if not adv.EqualSid(actual_sid, expected) or ctypes.windll.shell32.IsUserAnAdmin():
            raise RuntimeError("Refusing to run outside the non-admin " + account_name + " identity")
        adv.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
        adv.ConvertSidToStringSidW.restype = w.BOOL
        kernel.LocalFree.argtypes = [ctypes.c_void_p]
        kernel.LocalFree.restype = ctypes.c_void_p
        sid_text = ctypes.c_void_p()
        if not adv.ConvertSidToStringSidW(actual_sid, ctypes.byref(sid_text)):
            raise RuntimeError("Cannot format dedicated account SID")
        try:
            return ctypes.wstring_at(sid_text.value)
        finally:
            kernel.LocalFree(sid_text)
    finally:
        kernel.CloseHandle(token)


def require_windows_lab():
    return require_windows_identity("kinolab")


def run(config_path, root=ROOT):
    require_windows_lab()
    if config_path != root / "config.json":
        raise ValueError("Unexpected Lab config path")
    data = root / "data"
    if not data.is_dir() or data.is_symlink() or root.is_symlink():
        raise RuntimeError("Dedicated Lab data path is missing or linked")
    c = read_config(config_path)
    if c.get("provider") == "local_free_broker":
        adapter = PipeModel(bytes.fromhex(c["broker_key"]))
    else:
        adapter = LabModel(c["api_key"], c["model"], max_calls=c["max_calls"],
                           attempt_store=data / "model-attempts.sqlite")
    # Keep the original v1 history intact for rollback. Copy only Lab state,
    # never production memory. Subsequent candidate runs reuse their own state.
    state = data / "history-parity-v1.json"
    if not state.exists():
        _save_history(state, _load_history(data / "history.json"))
    with create_server(c["token"], adapter, PORT, state_path=state,
                       timezone=c["timezone"], reader=adapter if c["reader"] else None,
                       production_ui=ProductionUI(WEB), receipt_path=data / "parity-receipts-v1.json",
                       episode_path=data / "episodes-parity-v1.json") as http:
        http.serve_forever()


def smoke():
    # An explicit offline smoke mode; no real provider or persistent state.
    token = secrets.token_hex(32)
    with create_server(token, lambda *_: "Synthetic Lab response", port=0) as http:
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            url = "http://127.0.0.1:%s/api/chat" % http.server_address[1]
            req = urllib.request.Request(url, data=b'{"message":"fixture"}',
                      headers={"Authorization":"Bearer " + token, "Content-Type":"application/json"})
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5) as r:
                reply = json.load(r)
            if reply.get("reply") != "Synthetic Lab response" or reply.get("external_actions") != 0:
                raise RuntimeError("Lab smoke failed")
        finally:
            http.shutdown()
            thread.join(5)
    print("OFFLINE_SMOKE_OK")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--offline-smoke", action="store_true")
    p.add_argument("--activate-reviewed-runtime", action="store_true")
    a = p.parse_args()
    if a.offline_smoke and not a.activate_reviewed_runtime:
        smoke()
    elif a.activate_reviewed_runtime and not a.offline_smoke:
        try:
            run(ROOT / "config.json")
        except Exception as e:
            # Do not log configuration or provider error contents.
            print("LAB_STOPPED:", type(e).__name__, file=sys.stderr)
            sys.exit(1)
    else:
        p.error("Select an explicit mode")
