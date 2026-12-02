"""Prepare Android association metadata only. No signing or deployment.

The certificate fingerprint must come from the verified Lab APK's actual
signing certificate. Never reuse the production signing key or package ID.
"""
import argparse
import json
from pathlib import Path
import re

PACKAGE = "org.duckdns.owltrader.kinolab"
HOST = "lab.kinoverseai.com"


def fingerprint(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:[0-9A-Fa-f]{64}|(?:[0-9A-Fa-f]{2}:){31}[0-9A-Fa-f]{2})", value):
        raise ValueError("Expected an actual SHA-256 certificate fingerprint")
    raw = value.replace(":", "").upper()
    return ":".join(raw[i:i+2] for i in range(0, 64, 2))


def assetlinks(value):
    return [{"relation": ["delegate_permission/common.handle_all_urls"],
             "target": {"namespace": "android_app", "package_name": PACKAGE,
                        "sha256_cert_fingerprints": [fingerprint(value)]}}]


def validated_manifest(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if (data.get("packageId") != PACKAGE or data.get("host") != HOST
            or data.get("fullScopeUrl") != "https://" + HOST + "/"
            or data.get("signingKey") != {"path":"./kinolab.jks","alias":"kinolab"}
            or data.get("additionalTrustedOrigins") != []
            or data.get("startUrl") != "/kinochat?v=1"
            or any(not isinstance(data.get(k),str) or not data[k].startswith("https://"+HOST+"/")
                   for k in ("iconUrl","maskableIconUrl","webManifestUrl"))):
        raise ValueError("Unexpected Android Lab identity or origin")
    return data


def write_metadata(manifest_path, public_dir, cert):
    validated_manifest(manifest_path)
    if not public_dir.is_dir() or public_dir.is_symlink():
        raise ValueError("Explicit dedicated Android-public directory required")
    root = public_dir / ".well-known"
    root.mkdir(exist_ok=True)
    if root.is_symlink() or root.resolve() != public_dir.resolve() / ".well-known":
        raise ValueError("Unexpected association directory")
    dest = root / "assetlinks.json"
    # Never overwrite an existing association, even if a different key is supplied.
    with dest.open("x", encoding="utf-8") as f:
        json.dump(assetlinks(cert), f, indent=2)
        f.write("\n")
    return dest


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("manifest", type=Path)
    p.add_argument("public_dir", type=Path)
    p.add_argument("certificate_sha256")
    a = p.parse_args()
    print(write_metadata(a.manifest, a.public_dir, a.certificate_sha256))
