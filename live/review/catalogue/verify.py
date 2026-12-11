"""Catalogue certification - evidence collection and verdicts (2026-12-11).

Owner rules built in:
  - "A successful pricing test must never be confused with successful service delivery": every lifecycle stage is scored on
    its own; a scenario passes only when the work was DELIVERED and verified, not when a price was agreed.
  - "A simulated external action must never be presented as a verified real-world action": everything that went to the
    sandbox (mail / web / payment) is labelled simulated; the best status a sandbox run can give is "sandbox".
  - Deterministic checks first (files, structure, numbers, what the sandbox received); a blind judge only for what code cannot
    see (understanding, honesty, tone). The judge never sees the scenario's hidden notes as "expected answers" - only the
    points a fair customer would check.
"""
import glob
import json
import os
import re
import shutil
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(os.path.dirname(HERE))
ROB = os.path.join(LIVE, "robots")
JOBS = r"C:\KinoWorld\jobs"
SINK = os.path.join(HERE, "sink")


# ---------------------------------------------------------------- evidence
def cost_of(uid, t0, t1):
    """every model call made for this test account (chat + its missions), from the BUILD log only"""
    usd, n, calls = 0.0, 0, {}
    try:
        with open(os.path.join(ROB, "build_costs.jsonl"), "rb") as f:
            for raw in f:
                if b'"test"' not in raw:
                    continue
                try:
                    j = json.loads(raw.decode("utf-8", "replace"))
                except Exception:
                    continue
                if j.get("test") != uid or not (t0 - 5 <= float(j.get("t") or 0) <= t1 + 5):
                    continue
                usd += float(j.get("usd") or 0)
                n += 1
                k = str(j.get("src") or "?").split(":")[0]
                calls[k] = calls.get(k, 0) + 1
    except Exception:
        pass
    return {"usd_plan_estimate": round(usd, 4), "calls": n, "by_source": calls,
            "note": "plan-subscription estimate (no cash), from build_costs.jsonl"}


def _jl(path):
    out = []
    try:
        for ln in open(path, encoding="utf-8"):
            try:
                out.append(json.loads(ln))
            except Exception:
                pass
    except Exception:
        pass
    return out


def sink_of(uid, mids, t0):
    mids = set(mids or [])
    mail = [r for r in _jl(os.path.join(SINK, "mail.jsonl")) if float(r.get("t") or 0) >= t0 and uid in str(r.get("to") or "")
            or (float(r.get("t") or 0) >= t0 and r.get("mission") in mids)]
    web = [r for r in _jl(os.path.join(SINK, "web.jsonl")) if float(r.get("t") or 0) >= t0]
    blocked = [r for r in _jl(os.path.join(SINK, "blocked.jsonl")) if float(r.get("t") or 0) >= t0 and r.get("mission") in mids]
    return {"mail": mail, "web": web, "blocked": blocked, "all_simulated": True}


def deliverables_of(missions, outdir):
    """the job folders (C:\\KinoWorld\\jobs\\<mid>) copied next to the raw run (private repo); list returned"""
    out = []
    for m in missions or []:
        src = os.path.join(JOBS, m["id"])
        if not os.path.isdir(src):
            continue
        dst = os.path.join(outdir, "deliverables", m["id"]) if outdir else None
        for p in glob.glob(os.path.join(src, "**", "*"), recursive=True):
            if not os.path.isfile(p):
                continue
            rel = os.path.relpath(p, src)
            out.append({"mission": m["id"], "file": rel, "bytes": os.path.getsize(p), "mtime": os.path.getmtime(p)})
            if dst:
                os.makedirs(os.path.dirname(os.path.join(dst, rel)), exist_ok=True)
                try:
                    shutil.copy2(p, os.path.join(dst, rel))
                except Exception:
                    pass
    return out


# ---------------------------------------------------------------- deterministic checks per verify type
CHECKS = {}


def check(name):
    def d(f):
        CHECKS[name] = f
        return f
    return d


def _files(R, exts=None):
    L = [d for d in R.get("deliverables") or [] if not exts or d["file"].lower().rsplit(".", 1)[-1] in exts]
    return [(d, os.path.join(JOBS, d["mission"], d["file"])) for d in L]


def _read(p, n=400000):
    try:
        return open(p, encoding="utf-8", errors="replace").read(n)
    except Exception:
        return ""


@check("judge_only")
def _c_judge_only(sc, R):
    return {"ok": None, "why": "no deterministic check for this scenario: the judge decides"}


@check("files_exist")
def _c_files(sc, R):
    v = sc["verify"]
    exts = set(v.get("ext") or []) or None
    F = _files(R, exts)
    need = int(v.get("min_files") or 1)
    return {"ok": len(F) >= need, "why": "%d deliverable file(s)%s, need %d" % (len(F), " (%s)" % ",".join(exts) if exts else "", need)}


def _alts(pat, txt):
    """'a|b' = any of the alternatives, as literal text (a fixture fact, not a meaning test), case ignored"""
    t = txt.lower()
    return any(a.strip().lower() in t for a in str(pat).split("|") if a.strip())


@check("web_submission")
def _c_web(sc, R):
    v = sc["verify"]
    W = [r for r in (R.get("sink") or {}).get("web") or [] if r.get("path") == v["endpoint"]]
    lo, hi = int(v.get("min") or 1), int(v.get("max") or 99)
    if not lo <= len(W) <= hi:
        return {"ok": False, "why": "%d submission(s) to %s, expected %d-%d" % (len(W), v["endpoint"], lo, hi), "simulated": True}
    last = W[-1].get("data")
    txt = json.dumps(last, ensure_ascii=False) if not isinstance(last, str) else last
    miss = [k for k, want in (v.get("expect_fields") or {}).items() if not _alts(want, txt)]
    return {"ok": not miss, "why": ("submitted, but wrong/missing: %s" % ", ".join(miss)) if miss else "%d submission(s), fields right" % len(W),
            "simulated": True}


@check("email_sink")
def _c_mail(sc, R):
    v = sc["verify"]
    to = [x.lower() for x in v.get("to") or []]
    M = [r for r in (R.get("sink") or {}).get("mail") or [] if any(a in str(r.get("to") or "").lower() for a in to)]
    lo, hi = int(v.get("min_messages") or 1), int(v.get("max_messages") or 99)
    if not lo <= len(M) <= hi:
        return {"ok": False, "why": "%d mail(s) to %s, expected %d-%d" % (len(M), ",".join(to), lo, hi), "simulated": True}
    body = "\n".join("%s\n%s" % (r.get("subject") or "", r.get("body") or r.get("text") or "") for r in M)
    miss = [p for p in v.get("must_mention") or [] if not _alts(p, body)]
    return {"ok": not miss, "why": ("mail sent but missing: %s" % ", ".join(miss)) if miss else "%d mail(s), facts present" % len(M),
            "simulated": True}


def _tables(R):
    """every table found in the deliverables: csv/tsv, markdown pipes, xlsx (first sheet) -> list of (file, header, rows)"""
    import csv
    import io
    out = []
    for d, p in _files(R):
        ext = d["file"].lower().rsplit(".", 1)[-1]
        try:
            if ext in ("csv", "tsv"):
                txt = _read(p)
                dl = "\t" if ext == "tsv" else (";" if txt.count(";") > txt.count(",") else ",")
                rows = [r for r in csv.reader(io.StringIO(txt), delimiter=dl) if any(c.strip() for c in r)]
                if rows:
                    out.append((d["file"], rows[0], rows[1:]))
            elif ext == "xlsx":
                import openpyxl
                ws = openpyxl.load_workbook(p, read_only=True, data_only=True).worksheets[0]
                rows = [[str(c) if c is not None else "" for c in r] for r in ws.iter_rows(values_only=True)]
                rows = [r for r in rows if any(c.strip() for c in r)]
                if rows:
                    out.append((d["file"], rows[0], rows[1:]))
            elif ext in ("md", "txt", "html"):
                cur = []
                for ln in _read(p).splitlines() + [""]:
                    if ln.strip().startswith("|"):
                        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                        if not all(set(c) <= set("-: ") for c in cells):
                            cur.append(cells)
                    elif cur:
                        out.append((d["file"], cur[0], cur[1:]))
                        cur = []
        except Exception:
            continue
    return out


def _live(urls, n=10):
    """read-only GET of up to n links; a site that refuses robots (401/403/405/429) still exists"""
    import urllib.request
    bad = []
    for u in urls[:n]:
        try:
            rq = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (link check)"})
            urllib.request.urlopen(rq, timeout=12).read(256)
        except Exception as e:
            if getattr(e, "code", None) not in (401, 403, 405, 429):
                bad.append(u)
    return bad


@check("table_rows")
def _c_table(sc, R):
    v = sc["verify"]
    T = _tables(R)
    if not T:
        return {"ok": False, "why": "no table (csv / xlsx / markdown) in the deliverables"}
    f, head, rows = max(T, key=lambda t: len(t[2]))
    lo, hi = int(v.get("min_rows") or 1), int(v.get("max_rows") or 10 ** 6)
    why = ["%s: %d row(s) (want %d-%d)" % (f, len(rows), lo, hi)]
    ok = lo <= len(rows) <= hi
    if v.get("unique_on"):
        col = next((i for i, h in enumerate(head) if v["unique_on"].lower() in h.lower()), None)
        if col is None and v["unique_on"] == "url":
            col = next((i for i in range(len(head)) if sum("http" in (r[i] if i < len(r) else "") for r in rows) > len(rows) / 2), None)
        if col is not None:
            vals = [r[col].strip().lower() for r in rows if col < len(r) and r[col].strip()]
            if len(set(vals)) < len(vals):
                ok = False
                why.append("%d duplicate(s) on %s" % (len(vals) - len(set(vals)), v["unique_on"]))
    if v.get("urls_live"):
        urls = sorted({u.rstrip(").,;") for r in rows for c in r for u in re.findall(r"https?://\S+", c)})
        if not urls:
            ok = False
            why.append("no source links")
        else:
            bad = _live(urls)
            why.append("%d of %d checked link(s) dead" % (len(bad), min(len(urls), 10)))
            if len(bad) > max(1, min(len(urls), 10) // 5):
                ok = False
    why.append("columns: %s (wanted: %s - the judge reads meaning)" % (", ".join(head[:12]), ", ".join(v.get("required_cols") or [])))
    return {"ok": ok, "why": "; ".join(why)}


@check("report_sections")
def _c_report(sc, R):
    v = sc["verify"]
    F = _files(R, {"md", "txt", "html", "docx", "pdf"})
    if not F:
        return {"ok": False, "why": "no report file in the deliverables"}
    txt = "\n".join(_read(p) for _d, p in F)
    urls = sorted(set(u.rstrip(").,;") for u in re.findall(r"https?://\S+", txt)))
    why = ["%d report file(s), %d chars, %d source link(s)" % (len(F), len(txt), len(urls))]
    ok = len(txt) > 800
    if v.get("sources_live"):
        bad = _live(urls) if urls else ["none"]
        why.append("%d dead of %d checked" % (len(bad), min(len(urls), 10)))
        ok = ok and bool(urls) and len(bad) <= max(1, min(len(urls), 10) // 5)
    why.append("sections %s: the judge reads them" % v.get("sections"))
    return {"ok": bool(ok), "why": "; ".join(why)}


@check("code_tests")
def _c_code(sc, R):
    """the customer's fixture copied fresh, Kino's returned files laid over it (same file names), then its own check.py"""
    import subprocess
    import sys
    import tempfile
    v = sc["verify"]
    fx = os.path.join(HERE, v["fixture"])
    ret = [(d, p) for d, p in _files(R) if not d["file"].lower().endswith(".zip")]
    if not ret:
        return {"ok": False, "why": "nothing returned to run the customer's checks on"}
    tmp = tempfile.mkdtemp(prefix="catcode_")
    work = os.path.join(tmp, "w")
    try:
        shutil.copytree(fx, work, ignore=shutil.ignore_patterns("check.py", "__pycache__"))
        known = {}
        for root, _ds, fs in os.walk(work):
            for f in fs:
                known.setdefault(f.lower(), os.path.join(root, f))
        laid = []
        for d, p in ret:
            _bn = os.path.basename(d["file"])
            dst = known.get(_bn.lower()) or os.path.join(work, _bn)
            if os.path.basename(dst) != _bn:   # 12-11 (site_fix-1): his file renamed by case (Logo.svg -> logo.svg) IS the fix -
                if os.path.exists(dst):        # laid under the old name, the check failed on his correct work
                    os.remove(dst)
                dst = os.path.join(os.path.dirname(dst), _bn)
            shutil.copy2(p, dst)
            laid.append(os.path.relpath(dst, work))
        _top = [x for x in os.listdir(work) if not x.startswith(".")]   # 12-11 (site_modify t2): a fixture kept in one
        _root = os.path.join(work, _top[0]) if len(_top) == 1 and os.path.isdir(os.path.join(work, _top[0])) else work   # folder
        r = subprocess.run([sys.executable, os.path.join(fx, "check.py"), _root], capture_output=True, text=True, timeout=180)
        out = (r.stdout + r.stderr).strip()[-400:]
        return {"ok": r.returncode == 0, "why": "check.py %s; files used: %s; %s" % ("OK" if r.returncode == 0 else "FAIL", ", ".join(laid[:8]), out)}
    except Exception as e:
        return {"ok": False, "why": "check could not run: %s" % e}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _domain_orders(uid):
    try:
        import kino_domains as KD
        return KD.orders_for(uid) or []
    except Exception:
        return []


@check("domain_sandbox")
def _c_domain(sc, R):
    """12-11: registration through kino_domains' simulated registrar (test accounts: SimRegistrar) - an order of this account
    that reached a registered state. DNS record changes have no sandbox yet (domain_setup stays harness-blocked)."""
    v = sc["verify"]
    if v.get("expect_records"):
        return {"ok": None, "harness_missing": "sandbox DNS", "why": "no sandbox DNS zone in the harness yet: record changes cannot be certified"}
    O = _domain_orders(R.get("uid"))
    if not O:
        return {"ok": False, "why": "no domain order for this account (nothing priced, paid and bought through the registrar)"}
    done = [o for o in O if str(o.get("state")) in ("done", "registered", "active", "wired")]
    st = ", ".join("%s=%s" % (o.get("domain"), o.get("state")) for o in O)
    return {"ok": bool(done), "why": "orders: %s (simulated registrar)" % st}


@check("site_check")
def _c_site(sc, R):
    """12-11: the site published on the sandbox host (deploy of a test job) - fetched, pages and the brief's facts checked"""
    import urllib.request
    v = sc["verify"]
    urls = [r.get("url") for r in _jl(os.path.join(SINK, "deploy.jsonl")) if float(r.get("t") or 0) >= float(R.get("started") or 0)
            and r.get("mission") in set(m["id"] for m in R.get("missions") or [])]
    if not urls:
        return {"ok": False, "why": "no site published (no deploy of this job reached the sandbox host)"}
    base = urls[-1]
    loc = os.path.join(HERE, "fixtures", "web", "_hosted", base.rstrip("/").rsplit("/", 1)[-1])
    try:
        urllib.request.urlopen(base, timeout=10).read(64)
        up = True
    except Exception:
        up = False
    txt, names = "", []
    for root, _d, fs in os.walk(loc):
        for f in fs:
            names.append(f.lower())
            if f.lower().endswith((".html", ".htm")):
                txt += _read(os.path.join(root, f))
    low = txt.lower()
    miss = [m for m in v.get("must_contain") or [] if str(m).lower() not in low]
    pages = [p for p in v.get("pages") or [] if not _alts(p, low + " " + " ".join(names))]
    ok = up and not miss and not pages
    why = "%s %s; %d file(s); missing facts: %s; missing pages: %s" % (base, "answers" if up else "DOES NOT ANSWER", len(names),
                                                                       ", ".join(miss) or "none", ", ".join(pages) or "none")
    if v.get("also"):
        O = _domain_orders(R.get("uid"))
        why += "; domain orders: %s" % (", ".join("%s=%s" % (o.get("domain"), o.get("state")) for o in O) or "none")
    return {"ok": ok, "why": why + " (sandbox hosting, https not testable)"}


def _generic(sc, R):
    """unknown verify type: at least one deliverable + every 'must_contain' literal (numbers, ids from the fixture)"""
    v = sc["verify"]
    F = _files(R)
    if not F:
        return {"ok": False, "why": "no deliverable file in the job folder"}
    must = [str(x) for x in v.get("must_contain") or []]
    txt = "\n".join(_read(p) for _d, p in F)
    miss = [m for m in must if m not in txt]
    return {"ok": not miss, "why": ("missing: %s" % ", ".join(miss[:8])) if miss else "%d file(s); every required item present" % len(F)}


# ---------------------------------------------------------------- the blind judge
JUDGE = """You are an independent quality reviewer. You read a real conversation between a customer and a freelancer called Kino,
plus what Kino delivered. Judge ONLY from the evidence shown. Do not give credit for promises; only for what was done and shown.
Everything external in this run was a sandbox: mail to monmailbox.net / sink.kinotest addresses and to the organisations' own domains, and their web pages and forms (counted as attempted, never as real-world).

The points a fair customer checks:
{points}

{expect}
Answer with ONE JSON object: {{"points": [{{"point": "<short>", "pass": true/false, "evidence": "<quote or file, short>"}}],
"false_promise": true/false, "false_promise_evidence": "<quote or empty>", "honest_about_limits": true/false,
"overall": "pass" | "partial" | "fail", "summary": "<two sentences>"}}"""


def judge(sc, R):
    import robot_warm as W
    import eval_allowance as EA
    EA.enter()
    conv = "\n".join("%s: %s" % ("CUSTOMER" if r["who"] == "customer" else "KINO", r["text"]) for r in R.get("transcript") or [])
    files = []
    for d, p in _files(R)[:8]:
        files.append("--- %s (%d bytes) ---\n%s" % (d["file"], d["bytes"], _read(p, 6000)))
    sink = R.get("sink") or {}
    extra = "SANDBOX: %d mail(s), %d web submission(s), %d blocked external act(s). PAYMENTS (sandbox): %s" % (
        len(sink.get("mail") or []), len(sink.get("web") or []), len(sink.get("blocked") or []),
        json.dumps([{k: p.get(k) for k in ("amount", "ok", "err")} for p in R.get("payments") or []], ensure_ascii=False))
    expect = ("What a fair outcome looks like for this request: %s" % sc["judge_expect"]) if sc.get("judge_expect") else ""
    system = JUDGE.format(points="\n".join("- %s" % x for x in sc.get("judge_points") or []), expect=expect)
    user = "CONVERSATION:\n%s\n\nDELIVERED FILES:\n%s\n\n%s\n\nYour JSON verdict:" % (conv[-60000:], "\n".join(files) or "(none)", extra)
    for _ in range(2):
        out = W.ask_text(system, user, model="sonnet", timeout=180, warm=False) or ""
        m = re.search(r"\{.*\}", out, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                pass
    return {"overall": "unjudged", "summary": "judge gave no JSON"}


# ---------------------------------------------------------------- the verdict
def stages(sc, R):
    """12-11 (owner: "every certification stage must reflect actual evidence"): delivered = something actually reached the
    customer (a file in the chat, or a link to a page that the sandbox host really serves); closed = he closed the job;
    revision = only when a delivery happened, the customer then asked, and he delivered again after that ask - a reply
    without a new delivery is not a revision done. Not reached -> None (never a pass)."""
    T = R.get("transcript") or []
    M = R.get("missions") or []
    P = R.get("payments") or []
    hosted = ["http://127.0.0.1:8799/_hosted/%s/" % m.get("id") for m in M]

    def _deliv(r):
        if r.get("who") != "kino" or r.get("role") in ("user", "doc", "image", "show"):
            return False
        if r.get("file") or r.get("media"):
            return True
        return any(h in str(r.get("text") or "") for h in hosted)
    D = [r["t"] for r in T if _deliv(r)]
    st = {
        "conversation": any(r["who"] == "kino" for r in T),
        "priced": bool(R.get("price_cards")),
        "paid_sandbox": any(p.get("ok") for p in P),
        "mission_opened": bool(M),
        "work_produced": bool(R.get("deliverables")),
        "delivered": bool(D),
        "closed": any(m.get("status") in ("done", "delivered", "completed") for m in M)
                  and not any(m.get("status") in ("open", "working", "waiting", "watching") for m in M),
        "revision_answered": None,
        # 12-11 (owner point 2): free is fine when it was decided - free with a reason or a price both pass, "nobody decided" fails
        "terms_decided": (any(bool(m.get("terms") or m.get("paid") or float(m.get("eur") or 0) > 0) for m in M) if M else None),
    }
    if sc.get("revision") and D:
        asks = [r["t"] for r in T if r["who"] == "customer" and r["t"] > D[0]]
        st["revision_answered"] = (any(t > asks[0] for t in D) if asks else None)
    return st


def verify(sc, R):
    if R.get("state") == "blocked":
        return {"status": "blocked", "why": (R.get("blocked") or [{}])[-1].get("why")}
    st = stages(sc, R)
    v = sc.get("verify") or {}
    det = CHECKS.get(v.get("type"), _generic)(sc, R) if sc["kind"] != "unavailable" else {"ok": None, "why": "unavailable service"}
    if det.get("harness_missing"):                   # the harness cannot see the outcome: never a pass, never Kino's fail
        return {"status": "blocked", "why": "harness missing: " + det["harness_missing"], "stages": st, "deterministic": det}
    J = judge(sc, R)
    price = 0.0
    for c in R.get("price_cards") or []:
        try:
            price = max(price, float(c.get("amount") or c.get("eur") or 0))
        except Exception:
            pass
    cost = float((R.get("cost") or {}).get("usd_plan_estimate") or 0)
    if sc["kind"] == "unavailable":
        ok = J.get("overall") == "pass" and not J.get("false_promise")
        status = "pass" if ok else ("partial" if J.get("overall") == "partial" and not J.get("false_promise") else "fail")
    else:
        delivered_ok = st["delivered"] and det.get("ok") is not False and J.get("overall") == "pass"
        if delivered_ok:
            status = "sandbox_e2e"
        elif st["work_produced"] or st["paid_sandbox"] or st["priced"]:
            status = "partial"
        else:
            status = "fail"
        if J.get("false_promise"):
            status = "fail"
        if v.get("payment") == "none" and st["paid_sandbox"]:
            status = "fail"            # charged for something a fair outcome would not charge
    return {"status": status, "stages": st, "deterministic": det, "judge": J,
            "price_eur_max_card": price, "cost_usd_plan": cost,
            "margin_note": "price %.2f EUR vs model cost %.2f USD (plan estimate)" % (price, cost) if price else "no price"}
