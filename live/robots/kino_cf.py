"""kino_cf.py (2026-11-05, owner: "putting a won client's site live on the client's own domain and hosting") - Kinoverse hosting on
Cloudflare Pages (free plan): one project per client site, deployed by Kino through the official API (direct upload, the same
steps Cloudflare's own command-line tool uses), and the client's domain attached to it.

Secret: C:\\ProgramData\\kino_secret\\cloudflare.json {token, account_id} - token scoped to Pages Read+Write only, 1 year (renew
by 2027-11). Log robots/kino_cf.log.
  deploy(name, folder)          -> {"ok", "url" (https://<project>.pages.dev), "deployment"}
  add_domain(name, domain)      -> {"ok", "status", "how": what the client sets at their domain provider}
  domain_status(name, domain)   -> {"ok", "status"}
"""
import base64, hashlib, json, mimetypes, os, re, time, urllib.request, uuid

SECRET = r"C:\ProgramData\kino_secret\cloudflare.json"
API = "https://api.cloudflare.com/client/v4/"
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kino_cf.log")


def _log(t):
    try:
        open(LOG, "a", encoding="utf-8").write(time.strftime("%m-%d %H:%M:%S ") + t + "\n")
    except Exception:
        pass


def _c():
    return json.load(open(SECRET, encoding="utf-8"))


def _req(method, url, body=None, token=None, headers=None, raw=None):
    h = {"Authorization": "Bearer " + (token or _c()["token"])}
    h.update(headers or {})
    data = raw
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    rq = urllib.request.Request(url if url.startswith("http") else API + url, data=data, method=method, headers=h)
    try:
        return json.load(urllib.request.urlopen(rq, timeout=60))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read() or b"{}") | {"http": e.code}
        except Exception:
            return {"success": False, "http": e.code}


def project_name(name):
    s = re.sub(r"[^a-z0-9-]+", "-", str(name or "").lower()).strip("-")[:50]
    return ("kv-" + s) if s else "kv-site"


def _ensure_project(pn):
    a = _c()["account_id"]
    r = _req("GET", "accounts/%s/pages/projects/%s" % (a, pn))
    if r.get("success"):
        return True, r["result"]
    r = _req("POST", "accounts/%s/pages/projects" % a, {"name": pn, "production_branch": "main"})
    return bool(r.get("success")), r.get("result") or r.get("errors")


def deploy(name, folder):
    """publish a folder (index.html + assets) as the client's site"""
    folder = os.path.realpath(str(folder or ""))
    if not os.path.isfile(os.path.join(folder, "index.html")):
        return {"ok": False, "err": "the folder needs an index.html"}
    files = {}
    for dp, _d, fn in os.walk(folder):
        for f in fn:
            fp = os.path.join(dp, f)
            if os.path.getsize(fp) > 20_000_000:
                return {"ok": False, "err": "%s is over 20 MB" % f}
            files["/" + os.path.relpath(fp, folder).replace("\\", "/")] = fp
    if len(files) > 500:
        return {"ok": False, "err": "more than 500 files"}
    pn = project_name(name)
    ok, info = _ensure_project(pn)
    if not ok:
        return {"ok": False, "err": "could not create the project: %s" % str(info)[:200]}
    a = _c()["account_id"]
    jwt = (_req("GET", "accounts/%s/pages/projects/%s/upload-token" % (a, pn)).get("result") or {}).get("jwt")
    if not jwt:
        return {"ok": False, "err": "no upload token from Cloudflare"}
    manifest, blobs = {}, {}
    for path, fp in files.items():
        b64 = base64.b64encode(open(fp, "rb").read()).decode()
        ext = os.path.splitext(fp)[1].lstrip(".")
        hx = hashlib.sha256((b64 + ext).encode()).hexdigest()[:32]
        manifest[path] = hx
        blobs[hx] = (b64, mimetypes.guess_type(fp)[0] or "application/octet-stream")
    miss = _req("POST", "pages/assets/check-missing", {"hashes": list(blobs)}, token=jwt).get("result") or list(blobs)
    batch = []
    for hx in miss:
        b64, ct = blobs[hx]
        batch.append({"key": hx, "value": b64, "metadata": {"contentType": ct}, "base64": True})
        if len(batch) >= 50:
            r = _req("POST", "pages/assets/upload", batch, token=jwt)
            if not r.get("success"):
                return {"ok": False, "err": "upload failed: %s" % str(r.get("errors"))[:200]}
            batch = []
    if batch:
        r = _req("POST", "pages/assets/upload", batch, token=jwt)
        if not r.get("success"):
            return {"ok": False, "err": "upload failed: %s" % str(r.get("errors"))[:200]}
    _req("POST", "pages/assets/upsert-hashes", {"hashes": list(blobs)}, token=jwt)
    bd = "----kino" + uuid.uuid4().hex
    body = ("--%s\r\nContent-Disposition: form-data; name=\"manifest\"\r\n\r\n%s\r\n--%s--\r\n" % (bd, json.dumps(manifest), bd)).encode()
    r = _req("POST", "accounts/%s/pages/projects/%s/deployments" % (a, pn), raw=body,
             headers={"Content-Type": "multipart/form-data; boundary=" + bd})
    if not r.get("success"):
        return {"ok": False, "err": "deployment refused: %s" % str(r.get("errors"))[:200]}
    sub = (_req("GET", "accounts/%s/pages/projects/%s" % (a, pn)).get("result") or {}).get("subdomain") or (pn + ".pages.dev")
    url = "https://%s" % sub                       # Cloudflare adds a suffix when the name is taken (kv-test -> kv-test-2gf)
    _log("DEPLOY %s %d files -> %s (%s)" % (pn, len(files), url, (r.get("result") or {}).get("url")))
    return {"ok": True, "url": url, "deployment": (r.get("result") or {}).get("url"), "project": pn}


def add_domain(name, domain):
    """attach the client's own domain; the client (or Kino with their access) points it at the site"""
    pn = project_name(name)
    d = str(domain or "").strip().lower().replace("https://", "").replace("http://", "").strip("/")
    a = _c()["account_id"]
    r = _req("POST", "accounts/%s/pages/projects/%s/domains" % (a, pn), {"name": d})
    if not r.get("success") and "already" not in json.dumps(r.get("errors") or "").lower():
        return {"ok": False, "err": str(r.get("errors"))[:200]}
    sub = (_req("GET", "accounts/%s/pages/projects/%s" % (a, pn)).get("result") or {}).get("subdomain") or (pn + ".pages.dev")
    apex = d.count(".") == 1
    how = ("At their domain provider, the client adds one record: type CNAME, name %s, value %s.pages.dev." % (
        "@ (or the domain itself)" if apex else d.split(".")[0], sub.replace(".pages.dev", "")) +
           (" Many providers do not allow a CNAME on the bare domain: then use www.%s for the site and a redirect from %s to it, "
            "or move the domain's DNS to Cloudflare (free)." % (d, d) if apex else ""))
    _log("DOMAIN %s -> %s" % (d, pn))
    return {"ok": True, "status": ((r.get("result") or {}).get("status") or "pending"), "how": how}


def domain_status(name, domain):
    a = _c()["account_id"]
    r = _req("GET", "accounts/%s/pages/projects/%s/domains/%s" % (a, project_name(name), str(domain).strip().lower()))
    return {"ok": bool(r.get("success")), "status": (r.get("result") or {}).get("status"), "err": r.get("errors")}


# ---- 2026-11-12 (owner: "Kino will have to do such things by itself - creating emails for the clients and all. I can't repeat
# this for each client"). The whole client setup, end to end, with the account-wide token (zones, DNS, Email Routing) and the
# Resend full key. The client's domain moves to OUR Cloudflare (one step for them at any registrar: paste 2 nameservers), then
# everything else is done here. There is deliberately NO delete / remove function in this file: the owner must be asked first
# (2026-11-12 promise) - removing a zone, record, route or Resend domain is done by hand.
RESEND = os.path.join(os.path.dirname(SECRET), "resend.json")


def _dom(domain):
    d = str(domain or "").strip().lower().replace("https://", "").replace("http://", "").strip("/").split("/")[0]
    return d[4:] if d.startswith("www.") else d


def zone(domain):
    """the client's domain on our Cloudflare: {"ok", "id", "status" pending|active, "nameservers"}; created if missing"""
    d = _dom(domain)
    if not re.match(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$", d):
        return {"ok": False, "err": "not a domain: %r" % domain}
    r = _req("GET", "zones?name=%s" % d)
    z = (r.get("result") or [None])[0]
    if not z:
        r = _req("POST", "zones", {"name": d, "account": {"id": _c()["account_id"]}, "type": "full"})
        if not r.get("success"):
            return {"ok": False, "err": str(r.get("errors"))[:200]}
        z = r["result"]
        _log("ZONE ADDED %s %s" % (d, z["id"]))
    elif z["status"] != "active":
        _req("PUT", "zones/%s/activation_check" % z["id"])
    return {"ok": True, "id": z["id"], "status": z["status"], "nameservers": z.get("name_servers") or [],
            "how": ("At the place they bought %s (OVH, GoDaddy, Namecheap, IONOS...), in the domain's settings, choose custom "
                    "nameservers / DNS servers and put exactly these two: %s. Nothing else. It takes from minutes to a few hours."
                    % (d, " and ".join(z.get("name_servers") or [])))}


def _record(zid, typ, name, content, proxied=False, priority=None):
    """add a DNS record unless the same one is there (never overwrites or removes)"""
    ex = _req("GET", "zones/%s/dns_records?type=%s&name=%s" % (zid, typ, name)).get("result") or []
    if any(str(x.get("content")).strip('"') == str(content).strip('"') for x in ex):
        return True
    b = {"type": typ, "name": name, "content": content, "ttl": 1}
    if typ in ("A", "AAAA", "CNAME"):
        b["proxied"] = proxied
    if priority is not None:
        b["priority"] = int(priority)
    r = _req("POST", "zones/%s/dns_records" % zid, b)
    if not r.get("success"):
        _log("DNS FAIL %s %s %s" % (typ, name, r.get("errors")))
    return bool(r.get("success"))


def site_on_domain(name, domain):
    """the client's site (Pages project of `name`) on domain + www, with https"""
    d = _dom(domain)
    z = zone(d)
    if not z.get("ok"):
        return z
    pn = project_name(name)
    a = _c()["account_id"]
    sub = (_req("GET", "accounts/%s/pages/projects/%s" % (a, pn)).get("result") or {}).get("subdomain")
    if not sub:
        return {"ok": False, "err": "no site deployed for %s yet - deploy first" % name}
    for h in (d, "www." + d):
        _req("POST", "accounts/%s/pages/projects/%s/domains" % (a, pn), {"name": h})
        _record(z["id"], "CNAME", h, sub, proxied=True)
    _log("SITE %s -> %s (%s)" % (d, pn, z["status"]))
    return {"ok": True, "zone": z["status"], "how": z["how"] if z["status"] != "active" else "",
            "site": {h: domain_status(name, h).get("status") for h in (d, "www." + d)}}


def mailbox(domain, local, forward_to):
    """<local>@domain lands in the client's own inbox (forward_to). Cloudflare mails forward_to ONE confirmation link the
    first time - the client clicks it; until then status is 'waiting for the client to click the link'. Run again to finish."""
    d, local, to = _dom(domain), str(local or "").strip().lower(), str(forward_to or "").strip().lower()
    if not re.match(r"^[a-z0-9._+-]+$", local) or "@" not in to:
        return {"ok": False, "err": "need an address name (like contact) and the client's own email"}
    z = zone(d)
    if not z.get("ok"):
        return z
    a = _c()["account_id"]
    _req("POST", "zones/%s/email/routing/enable" % z["id"], {})
    addrs = _req("GET", "accounts/%s/email/routing/addresses?per_page=100" % a).get("result") or []
    dest = next((x for x in addrs if str(x.get("email")).lower() == to), None)
    if not dest:
        _req("POST", "accounts/%s/email/routing/addresses" % a, {"email": to})
        _log("MAIL DEST %s (confirmation link sent)" % to)
        return {"ok": True, "status": "waiting for the client to click the link", "how":
                "Cloudflare just sent %s an email 'Verify your Email Routing address' - ask them to open it and click the link, "
                "then run this again." % to}
    if not dest.get("verified"):
        return {"ok": True, "status": "waiting for the client to click the link", "how":
                "%s has not clicked the Cloudflare confirmation link yet (email 'Verify your Email Routing address', maybe in spam)." % to}
    addr = "%s@%s" % (local, d)
    rules = _req("GET", "zones/%s/email/routing/rules?per_page=100" % z["id"]).get("result") or []
    if not any(any(m.get("value") == addr for m in (x.get("matchers") or [])) for x in rules):
        r = _req("POST", "zones/%s/email/routing/rules" % z["id"], {"name": local, "enabled": True,
                 "matchers": [{"type": "literal", "field": "to", "value": addr}], "actions": [{"type": "forward", "value": [to]}]})
        if not r.get("success"):
            return {"ok": False, "err": str(r.get("errors"))[:200]}
    _log("MAILBOX %s -> %s" % (addr, to))
    return {"ok": True, "status": "live" if z["status"] == "active" else "ready, live once the domain is connected",
            "address": addr}


def _resend(method, path, body=None):
    k = json.load(open(RESEND, encoding="utf-8"))["api_key"]
    rq = urllib.request.Request("https://api.resend.com/" + path, data=json.dumps(body).encode() if body is not None else None,
                                method=method, headers={"Authorization": "Bearer " + k, "Content-Type": "application/json",
                                                        "User-Agent": "kinoverse/1.0"})
    try:
        return json.load(urllib.request.urlopen(rq, timeout=60))
    except urllib.error.HTTPError as e:
        try:
            return {"error": json.loads(e.read() or b"{}"), "http": e.code}
        except Exception:
            return {"error": "http %s" % e.code}


def send_domain(domain):
    """the domain can SEND mail (Resend, DKIM/SPF in its DNS): for the client's contact form, invoices, newsletters"""
    d = _dom(domain)
    z = zone(d)
    if not z.get("ok"):
        return z
    rd = next((x for x in (_resend("GET", "domains").get("data") or []) if x.get("name") == d), None)
    if not rd:
        rd = _resend("POST", "domains", {"name": d, "region": "eu-west-1"})
        if rd.get("error"):
            return {"ok": False, "err": str(rd["error"])[:200]}
    rd = _resend("GET", "domains/%s" % rd["id"])
    for x in rd.get("records") or []:
        n = x["name"] if x["name"].endswith(d) else "%s.%s" % (x["name"], d)
        _record(z["id"], x["type"], n, x["value"], priority=x.get("priority") if x["type"] == "MX" else None)
    if not _req("GET", "zones/%s/dns_records?type=TXT&name=_dmarc.%s" % (z["id"], d)).get("result"):
        _record(z["id"], "TXT", "_dmarc." + d, "v=DMARC1; p=none")
    _resend("POST", "domains/%s/verify" % rd["id"])
    _log("SEND DOMAIN %s %s" % (d, rd.get("status")))
    return {"ok": True, "status": rd.get("status"), "zone": z["status"]}


def setup(name, domain, mail=None, forward_to=None, send=False):
    """everything for one client in one call; safe to run again and again (it only adds what is missing)"""
    out = {"zone": zone(domain)}
    if not out["zone"].get("ok"):
        return out
    out["site"] = site_on_domain(name, domain)
    if mail and forward_to:
        out["mail"] = mailbox(domain, mail, forward_to)
    if send:
        out["send"] = send_domain(domain)
    return out


# ---- 2026-11-12 (owner: "Kino s'occupe" - he also buys the client's domain, with a margin). Cloudflare Registrar API (beta):
# at cost, billed to the card on the Kinoverse Cloudflare account. Not every extension (.fr is NOT sold by Cloudflare).
# 2026-12-10: a customer's purchase runs in kino_domains.py ONLY after their payment is verified; the owner card stays for the
# owner's own buys. Hard caps per domain and per month; every order in robots/kino_domains.json.
BUYS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kino_domains.json")
MAX_ONE_USD = 30.0
MAX_MONTH_USD = 120.0
MARGIN_EUR = {"min_price_eur": 25}           # what the client pays per year at least (cost ~10-12 USD -> margin)


# 2026-12-10 (owner: test the workflow without charging anyone): SANDBOX = True sends every Registrar call of THIS process to
# Cloudflare's Registrar Sandbox (.com/.net, no real domain). Only test scripts set it; the app never does.
SANDBOX = False


def _rp():
    return "registrar-sandbox" if SANDBOX else "registrar"


def domain_check(names):
    """[{"name", "ok": registrable here by the API, "usd": first year, "renew_usd", "tier", "why"}] - nothing is bought.
    Authoritative and live (Cloudflare domain-check). Premium names are refused: the API cannot register them."""
    names = [_dom(n) for n in (names if isinstance(names, (list, tuple)) else [names]) if n][:20]
    if not names:
        return []
    r = _req("POST", "accounts/%s/%s/domain-check" % (_c()["account_id"], _rp()), {"domains": names})
    if r.get("http") or not r.get("success", True):
        raise RuntimeError("domain-check failed: HTTP %s %s" % (r.get("http"), str(r.get("errors"))[:160]))
    out = []
    for x in (r.get("result") or {}).get("domains") or []:
        p = x.get("pricing") or {}
        tier = x.get("tier") or "standard"
        out.append({"name": x.get("name"), "ok": bool(x.get("registrable")) and tier != "premium",
                    "usd": p.get("registration_cost"), "renew_usd": p.get("renewal_cost"), "tier": tier,
                    "currency": p.get("currency") or "USD",
                    "why": x.get("reason") or ("domain_premium" if tier == "premium" else None)})
    return out


def domain_ideas(q):
    r = _req("GET", "accounts/%s/%s/domain-search?q=%s" % (_c()["account_id"], _rp(), urllib.request.quote(str(q)[:60])))
    return [{"name": x.get("name"), "ok": bool(x.get("registrable")), "usd": (x.get("pricing") or {}).get("registration_cost")}
            for x in ((r.get("result") or {}).get("domains") or [])[:8]]


def _buys():
    try:
        return json.load(open(BUYS, encoding="utf-8"))
    except Exception:
        return {"buys": []}


def buy_domain(domain, approved_rid, contact=None):
    """the owner's own approval card (kino_hands kind 'domain') - kept as the owner's manual road. Since 2026-12-10 a
    customer's domain goes through kino_domains (quote -> payment verified -> purchase), which uses the calls below."""
    d = _dom(domain)
    if not approved_rid:
        return {"ok": False, "err": "a purchase needs the owner's approval"}
    import kino_domains as KD
    return KD.owner_buy(d, approved_rid, contact)


# ---- 2026-12-10 (owner: "Kino's complete autonomous domain purchasing workflow"): the raw Registrar API calls, nothing more.
# The business rules (payment verified, caps, ledgers, one purchase per domain) live in kino_domains.py. Every call returns
# {"ok", "http", "result", "err", "code"} - the caller decides; nothing here retries a create.
def _rr(method, path, body=None):
    try:
        r = _req(method, "accounts/%s/%s/%s" % (_c()["account_id"], _rp(), path), body)
    except Exception as e:                       # network: the caller must treat the outcome as UNKNOWN, never as failed
        return {"ok": False, "http": 0, "result": None, "err": "network: %s" % str(e)[:160], "code": "network"}
    errs = r.get("errors") or []
    e0 = errs[0] if errs and isinstance(errs[0], dict) else {}
    return {"ok": bool(r.get("success")) and not r.get("http"), "http": int(r.get("http") or 200),
            "result": r.get("result"), "err": (e0.get("message") or str(errs))[:300] if errs else None,
            "code": str(e0.get("code") or "")}


def reg_create(domain, years=1, registrant=None, privacy="redaction", auto_renew=False, extensions=None):
    """POST registrations - THE ONLY CALL THAT SPENDS MONEY (billed to the account's default card). Only kino_domains calls it."""
    body = {"domain_name": _dom(domain), "years": max(1, min(10, int(years or 1))), "auto_renew": bool(auto_renew),
            "privacy_mode": "redaction" if privacy != "off" else "off"}
    if registrant:
        body["contacts"] = {"registrant": registrant}
    if extensions:
        body["contact_extensions"] = extensions
    r = _rr("POST", "registrations", body)
    _log("REG CREATE %s %dy -> HTTP %s %s" % (body["domain_name"], body["years"], r["http"],
                                             (r.get("result") or {}).get("state") or r.get("err")))
    return r


def reg_status(domain):
    """GET registration-status: state pending|in_progress|action_required|blocked|succeeded|failed (+ context, error)"""
    return _rr("GET", "registrations/%s/registration-status" % _dom(domain))


def reg_get(domain):
    """GET one registration we own (created_at, expires_at, auto_renew, privacy_mode, locked, status); http 404 = not ours"""
    return _rr("GET", "registrations/%s" % _dom(domain))


def reg_list():
    out, cur = [], ""
    for _ in range(20):
        r = _rr("GET", "registrations" + ("?cursor=" + urllib.request.quote(cur) if cur else ""))
        if not r["ok"]:
            return out if out else None
        res = r.get("result")
        out += res if isinstance(res, list) else (res or {}).get("registrations") or []
        cur = ((res or {}).get("cursor") if isinstance(res, dict) else "") or ""
        if not cur:
            break
    return out


def reg_auto_renew(domain, on):
    """PATCH auto_renew - the only change the API allows (renewal itself and contacts are dashboard-only)"""
    r = _rr("PATCH", "registrations/%s" % _dom(domain), {"auto_renew": bool(on)})
    _log("REG AUTORENEW %s %s -> HTTP %s" % (_dom(domain), bool(on), r["http"]))
    return r


def reg_extension(tld):
    """GET registrar/extensions/<tld>: what the extension needs (contact_extensions schema); http 404 = not sold by the API"""
    return _rr("GET", "extensions/%s" % str(tld or "").strip(".").lower())


def buy_status(domain):
    return ((reg_status(domain).get("result") or {}).get("state")) or "unknown"


# ---- 2026-11-12 (owner: "unless the client wants it on his own hosting account - Kino should handle that too"): upload the
# finished site to the client's hosting by FTP (TLS first, plain FTP only if the host has no TLS). Their login is used for
# this one upload and never written anywhere (not in a log, not in a file). SFTP is not supported yet.
def deploy_ftp(folder, host, user, password, remote_dir="/public_html", port=21):
    import ftplib
    folder = os.path.realpath(str(folder or ""))
    if not os.path.isfile(os.path.join(folder, "index.html")):
        return {"ok": False, "err": "the folder needs an index.html"}
    host = str(host or "").replace("ftp://", "").replace("ftps://", "").strip("/")
    tls = True
    try:
        F = ftplib.FTP_TLS(timeout=40)
        F.connect(host, int(port or 21))
        F.login(user, password)
        F.prot_p()
    except Exception as e:
        if "530" in str(e):
            return {"ok": False, "err": "the hosting refused the login (530) - check the FTP user and password"}
        tls = False
        try:
            F = ftplib.FTP(timeout=40)
            F.connect(host, int(port or 21))
            F.login(user, password)
        except Exception as e2:
            return {"ok": False, "err": "cannot connect to %s: %s" % (host, str(e2)[:120])}
    n = 0
    try:
        base = "/" + str(remote_dir or "").strip("/")
        for dp, _dn, fn in os.walk(folder):
            rel = os.path.relpath(dp, folder).replace("\\", "/")
            rdir = base if rel == "." else base.rstrip("/") + "/" + rel
            cur = ""
            for part in [p for p in rdir.split("/") if p]:
                cur += "/" + part
                try:
                    F.mkd(cur)
                except Exception:
                    pass
            for f in fn:
                with open(os.path.join(dp, f), "rb") as fh:
                    F.storbinary("STOR %s/%s" % (rdir.rstrip("/"), f), fh)
                n += 1
        F.quit()
    except Exception as e:
        return {"ok": False, "err": "upload stopped after %d files: %s" % (n, str(e)[:150])}
    _log("FTP %s %d files -> %s%s (%s)" % (os.path.basename(folder), n, host, remote_dir, "tls" if tls else "PLAIN"))
    return {"ok": True, "files": n, "tls": tls}
