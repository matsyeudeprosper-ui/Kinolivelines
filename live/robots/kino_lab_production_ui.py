"""Serve the shared production page in a capability-restricted opaque frame."""
import base64
import hashlib
from pathlib import Path
import re

SOURCE_BLOBS = {
    "production.html": "c7e5162895aa224eabbe817a94f011668bff572c",
    "production-avatar.png": "849881eec6b5fa099fde512c1b6b0435bae8626a",
    "production-round.png": "49c166a248665190bcc518c633aab17a22c96fe3",
}

def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def one(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Shared production UI contract changed")
    return text.replace(old, new)

class ProductionUI:
    def __init__(self, web):
        web = Path(web)
        data = {}
        for name, blob in SOURCE_BLOBS.items():
            raw = (web / name).read_bytes()
            if git_blob(raw) != blob:
                raise ValueError("Production UI source fingerprint changed")
            data[name] = raw
        html = data["production.html"].decode("utf-8").replace("\r\n","\n").replace("\r","\n")
        # Only environment-specific asset references and unavailable
        # background/notification features are changed at render time.
        for path, name in (("/kinochat.png","production-avatar.png"),
                           ("/kinochat_round.png","production-round.png")):
            uri = "data:image/png;base64," + base64.b64encode(data[name]).decode()
            html = html.replace(path, uri)
        html = one(html, '<link rel="manifest" href="/kinochat.webmanifest">', "")
        html = one(html, "function nOffer(){", "function nOffer(){return;")
        html = one(html, "function nSync(){", "function nSync(){return;")
        html = one(html, "function tourMaybe(){", "function tourMaybe(){return;")
        html = one(html, "function dayOf(t){", "function dayOf(t){if(!t)return T('Date inconnue','Date unknown');")
        child = (web / "production_child.js").read_text(encoding="utf-8")
        if "</script" in child.lower():
            raise ValueError("Unexpected inline adapter")
        html = one(html, "<script>", "<script>"+child+"</script><script>")
        scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
        if len(scripts) != 2:
            raise ValueError("Unexpected shared script structure")
        hashes = " ".join("'sha256-"+base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()+"'" for s in scripts)
        self.body = html.encode("utf-8")
        self.csp = ("sandbox allow-scripts; default-src 'none'; script-src "+hashes+
                    "; style-src 'unsafe-inline'; img-src data: blob:; connect-src 'none'; "
                    "form-action 'none'; base-uri 'none'; frame-ancestors 'self'; worker-src 'none'; object-src 'none'; frame-src 'none'")
        self.parent = (web/"parity_index.html").read_bytes()
        self.js = (web/"parity_parent.js").read_bytes()
        self.css = (web/"parity.css").read_bytes()
