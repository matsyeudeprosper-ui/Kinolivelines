"""Windows-only local IPC transport for the Lab model broker.

Explicit DACL, no remote connections, no generic write or create-instance
permission for the Lab client. No pickle. No network or provider access here.
The caller supplies reviewed local user SIDs; installation is a separate step.
"""
import ctypes
import os
import re
import time
from contextlib import contextmanager

from kino_lab_broker import broker_exchange, client_exchange

PREFIX = r"\\.\pipe\KinoLab-Model-"
CLIENT_ACCESS = 0x80000102  # GENERIC_READ, FILE_WRITE_DATA, FILE_WRITE_ATTRIBUTES
CLIENT_ACE = "0x12018b"     # mapped read and individual write rights, not append/create
BUFFER = 262144
PIPE_MODE = 0x0000000e      # message type, message read mode, reject remote clients
OVERLAPPED = 0x40000000
FIRST_INSTANCE = 0x00080000


def _win():
    if os.name != "nt":
        raise RuntimeError("Lab pipe requires Windows")
    import _winapi
    return _winapi


def _address(suffix):
    if not isinstance(suffix, str) or not re.fullmatch(r"[A-Za-z0-9-]{1,48}", suffix):
        raise ValueError("Invalid local Lab pipe name")
    return PREFIX + suffix


def _sid(value):
    if not isinstance(value, str) or not re.fullmatch(r"S-1-5-21-(?:[0-9]{1,10}-){3}[0-9]{1,10}", value):
        raise ValueError("Expected explicit local account SID")
    return value


def _finish(ov, timeout):
    w = _win()
    if w.WaitForSingleObject(ov.event, int(timeout * 1000)) != 0:
        ov.cancel()
        ov.GetOverlappedResult(True)
        raise TimeoutError("Lab pipe operation timed out")
    count, err = ov.GetOverlappedResult(False)
    if err:
        raise OSError("Lab pipe I/O failed (%d)" % err)
    return count


class Channel:
    def __init__(self, handle):
        self.handle = handle

    def send(self, raw, timeout):
        if not isinstance(raw, bytes) or not 1 <= len(raw) <= BUFFER:
            raise ValueError("Invalid pipe message")
        ov, _ = _win().WriteFile(self.handle, raw, overlapped=True)
        if _finish(ov, timeout) != len(raw):
            raise OSError("Incomplete Lab pipe write")

    def receive(self, maximum, timeout):
        if type(maximum) is not int or not 1 <= maximum <= BUFFER:
            raise ValueError("Invalid read limit")
        ov, _ = _win().ReadFile(self.handle, maximum, overlapped=True)
        count = _finish(ov, timeout)
        raw = bytes(ov.getbuffer())
        if not 1 <= count <= maximum or len(raw) != count:
            raise ValueError("Invalid pipe message")
        return raw


class LocalBrokerPipe:
    """Single permanent pipe instance, with one bounded exchange at a time."""
    def __init__(self, lab_sid, broker_sid, suffix="v1"):
        _win()
        from ctypes import wintypes as w
        lab_sid, broker_sid = _sid(lab_sid), _sid(broker_sid)
        if lab_sid == broker_sid:
            raise ValueError("Separate broker identity required")
        self.handle = None
        self.address = _address(suffix)
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        a = ctypes.WinDLL("advapi32", use_last_error=True)

        class SecurityAttributes(ctypes.Structure):
            _fields_ = [("length", w.DWORD), ("descriptor", ctypes.c_void_p), ("inherit", w.BOOL)]

        a.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
            w.LPCWSTR, w.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(w.DWORD)]
        a.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = w.BOOL
        k.LocalFree.argtypes = [ctypes.c_void_p]
        k.LocalFree.restype = ctypes.c_void_p
        k.CreateNamedPipeW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.DWORD,
                                       w.DWORD, w.DWORD, w.DWORD, ctypes.POINTER(SecurityAttributes)]
        k.CreateNamedPipeW.restype = w.HANDLE
        sd = ctypes.c_void_p()
        sddl = "D:P(A;;GA;;;SY)(A;;GA;;;BA)(A;;GA;;;" + broker_sid + ")(A;;" + CLIENT_ACE + ";;;" + lab_sid + ")"
        if not a.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(sd), None):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            sa = SecurityAttributes(ctypes.sizeof(SecurityAttributes), sd, False)
            handle = k.CreateNamedPipeW(self.address, 3 | OVERLAPPED | FIRST_INSTANCE,
                                       PIPE_MODE, 1, BUFFER, BUFFER, 1000, ctypes.byref(sa))
            if handle in (None, ctypes.c_void_p(-1).value):
                raise ctypes.WinError(ctypes.get_last_error())
            self.handle = handle
        finally:
            k.LocalFree(sd)

    def serve_one(self, key, adapter, timeout=30):
        if self.handle is None:
            raise RuntimeError("Broker pipe closed")
        w = _win()
        try:
            try:
                ov = w.ConnectNamedPipe(self.handle, overlapped=True)
            except OSError as e:
                if getattr(e, "winerror", None) != 535:  # ERROR_PIPE_CONNECTED
                    raise
            else:
                _finish(ov, timeout)
            broker_exchange(Channel(self.handle), key, adapter)
        finally:
            # Keep the original instance alive even after malformed input.
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.DisconnectNamedPipe.argtypes = [ctypes.c_void_p]
            k.DisconnectNamedPipe(self.handle)

    def close(self):
        if self.handle is not None:
            _win().CloseHandle(self.handle)
            self.handle = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


@contextmanager
def local_channel(suffix="v1"):
    w = _win()
    address = _address(suffix)
    deadline = time.monotonic() + 5
    while True:
        try:
            # SECURITY_IDENTIFICATION prevents the server impersonating the
            # client for access to unrelated resources.
            handle = w.CreateFile(address, CLIENT_ACCESS, 0, 0, w.OPEN_EXISTING,
                                  OVERLAPPED | 0x00110000, 0)
            break
        except OSError as e:
            if getattr(e, "winerror", None) not in (2, 231) or time.monotonic() >= deadline:
                raise
            time.sleep(.05)
    try:
        w.SetNamedPipeHandleState(handle, 2, None, None)
        yield Channel(handle)
    finally:
        w.CloseHandle(handle)


class PipeModel:
    """Lab-side callable; only a dedicated IPC secret, never the router key."""
    def __init__(self, key, suffix="v1"):
        if not isinstance(key, bytes) or len(key) != 32:
            raise ValueError("Invalid dedicated IPC key")
        _address(suffix)
        self.key = key
        self.suffix = suffix

    def __call__(self, system, history):
        with local_channel(self.suffix) as channel:
            return client_exchange(channel, self.key, system, history)
