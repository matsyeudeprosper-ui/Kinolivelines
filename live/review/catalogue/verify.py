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
Things sent to addresses ending in sink.kinotest or to 127.0.0.1 were sent into a sandbox (counted as attempted, never as real).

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
    T = R.get("transcript") or []
    M = R.get("missions") or []
    P = R.get("payments") or []
    st = {
        "conversation": any(r["who"] == "kino" for r in T),
        "priced": bool(R.get("price_cards")),
        "paid_sandbox": any(p.get("ok") for p in P),
        "mission_opened": bool(M),
        "work_produced": bool(R.get("deliverables")),
        "delivered": any(m.get("status") in ("done", "delivered", "completed") for m in M)
                     and any(r["who"] == "kino" and (r.get("file") or "http" in str(r.get("text"))) for r in T),
        "revision_answered": None,
    }
    if sc.get("revision"):
        asks = [r["t"] for r in T if r["who"] == "customer"]
        st["revision_answered"] = bool(asks) and any(r["who"] == "kino" and r["t"] > asks[-1] for r in T)
    return st


def verify(sc, R):
    if R.get("state") == "blocked":
        return {"status": "blocked", "why": (R.get("blocked") or [{}])[-1].get("why")}
    st = stages(sc, R)
    v = sc.get("verify") or {}
    det = CHECKS.get(v.get("type"), _generic)(sc, R) if sc["kind"] != "unavailable" else {"ok": None, "why": "unavailable service"}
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
