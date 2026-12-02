"""Produce and verify a source-only Lab release. No execution or deployment.

A trusted local release approval must pin the manifest SHA256. A digest supplied
by the same untrusted download is not authorization. Never use as an admin
code-execution service. No secrets, production data or repository hooks included.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

FILES = (
    "kino_one.py", "kino_places.py", "kino_read.py", "kino_episodes.py",
    "kino_lab_dialogue.py", "kino_lab_server.py", "kino_lab_model.py",
    "kino_lab_launcher.py", "kino_lab_assets.py",
    "kino_lab_broker.py", "kino_lab_pipe.py", "kino_lab_broker_host.py",
    "kinolab_web/index.html", "kinolab_web/lab.css", "kinolab_web/lab.js",
    "kino_lab_shared_turn.py", "kino_lab_chat_contract.py", "kino_lab_production_ui.py",
    "kinolab_web/parity_index.html", "kinolab_web/parity_parent.js", "kinolab_web/parity.css",
    "kinolab_web/production_child.js", "kinolab_web/production.html",
    "kinolab_web/production-avatar.png", "kinolab_web/production-round.png",
)
SHARED_SOURCES = {
    "kinolab_web/production.html": "kinochat_page.html",
    "kinolab_web/production-avatar.png": "static/kino_avatar.png",
    "kinolab_web/production-round.png": "static/kinochat_round.png",
}
MANIFEST = "release.json"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def build(source, target, revision):
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("Invalid source revision")
    target.mkdir(parents=False, exist_ok=False)
    entries = {}
    for rel in FILES:
        root, name = (source.parent, SHARED_SOURCES[rel]) if rel in SHARED_SOURCES else (source, rel)
        p = root / name
        if not p.is_file() or p.is_symlink() or p.resolve() != root.resolve() / name:
            raise ValueError("Unexpected release file")
        raw = p.read_bytes()
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        entries[rel] = digest(raw)
    manifest = json.dumps({"schema": 1, "revision": revision, "files": entries},
                          sort_keys=True, indent=2).encode("utf-8")
    (target / MANIFEST).write_bytes(manifest)
    return digest(manifest)


def verify(target, approved_digest):
    if not re.fullmatch(r"[a-f0-9]{64}", approved_digest):
        raise ValueError("Invalid approved manifest digest")
    if target.is_symlink():
        raise ValueError("Unexpected release root")
    for p in target.rglob("*"):
        if p.is_symlink() or p.resolve() != target.resolve() / p.relative_to(target):
            raise ValueError("Unexpected linked path")
    actual = {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()}
    if actual != set(FILES) | {MANIFEST}:
        raise ValueError("Release file set differs")
    raw = (target / MANIFEST).read_bytes()
    if digest(raw) != approved_digest:
        raise ValueError("Unapproved manifest")
    record = json.loads(raw)
    if (record.get("schema") != 1 or not re.fullmatch(r"[a-f0-9]{40}", record.get("revision", ""))
            or set(record.get("files", {})) != set(FILES)):
        raise ValueError("Invalid release manifest")
    for rel in FILES:
        if digest((target / rel).read_bytes()) != record["files"][rel]:
            raise ValueError("Release content differs")
    return record["revision"]


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("target", type=Path)
    p.add_argument("revision")
    a = p.parse_args()
    approved = build(a.source, a.target, a.revision)
    assert verify(a.target, approved) == a.revision
    print("Release manifest SHA256:", approved)
