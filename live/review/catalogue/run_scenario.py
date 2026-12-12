"""Catalogue certification - one scenario, end to end, against the LIVE Kino (2026-12-11, owner programme).

What it does (and never does):
  - signs up a NEW test customer through the public join form (uid kctestc..., a test account by prefix: every engine keeps
    it out of Kino's budget, statistics and the outside world - see kino_state.is_test_uid)
  - a simulated customer (own personality, budget, expectations, hidden facts) talks to Kino in his real chat app; Kino is
    never told what is tested, what answer is expected, or that he should sell anything
  - when Kino puts a price card in the chat and the customer decides to pay, it pays on the Whop SANDBOX only (card 4242)
  - after the talk, the customer's job (if Kino opened one) is woken session after session ("accelerated time": the clock
    is real, only the waits between his work sessions are skipped - recorded as such), the customer reads what he delivers,
    may ask the scenario's one revision, and the run stops at delivery, a dead end or a limit (turns / wall time)
  - collects: the raw transcript, the mission record, the job folder, the sandbox sink (mail/web/blocked), the cost lines of
    this account (build log only), and runs the deterministic verifier + a blind judge (verify.py)
  - nothing is regenerated, coached, retried or completed by hand. A failed run stays failed; a fix = a NEW scenario run.

    python run_scenario.py <scenario id> [--max-wall-min 120] [--no-job]
"""
import base64
import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(os.path.dirname(HERE))
ROB = os.path.join(LIVE, "robots")
sys.path[:0] = [ROB, os.path.dirname(HERE)]
BASE = "http://127.0.0.1:8787/"
RESULTS = os.path.join(HERE, "results")
BRIDGE = r"C:\Projects\KinoLab-Bridge\tests\catalogue"        # private: raw conversations + deliverables (real names possible)
FIX = os.path.join(HERE, "fixtures")
UA = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"


def now():
    return time.time()


def scenarios():
    out = {}
    for fn in ("scenarios_live.json", "scenarios_unavailable.json"):
        try:
            for s in json.load(open(os.path.join(HERE, fn), encoding="utf-8")):
                out[s["id"]] = s
        except FileNotFoundError:
            pass
    return out


# ---------------------------------------------------------------- the app, as a phone would use it
def _users():
    return json.load(open(os.path.join(LIVE, "owl_nest_users.json"), encoding="utf-8"))


class App(object):
    def __init__(self, uid):
        self.uid = uid
        self.tok = next(u["token"] for u in _users() if u.get("id") == uid)

    def call(self, fn, body=None, timeout=90):
        req = urllib.request.Request(BASE + self.tok + "/" + fn, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", "User-Agent": UA})
        # 12-11 (3 runs killed by an app restart): the app down = wait for it (up to ~12 min). A refused connection never
        # reached the app -> safe to resend; a reset mid-request is resent only for a read (a send might have landed)
        import socket
        for k in range(40):
            try:
                return json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8"))
            except (ConnectionRefusedError, ConnectionResetError, urllib.error.URLError, socket.timeout) as e:
                why = getattr(e, "reason", e)
                refused = isinstance(why, ConnectionRefusedError) or isinstance(e, ConnectionRefusedError)
                if getattr(e, "code", None) or k == 39 or not (refused or body is None):
                    raise
                time.sleep(18)

    def tz(self, tzo, tzn):
        urllib.request.urlopen(urllib.request.Request(BASE + self.tok + "/push_pref", data=(
            "tzo=%s&tzn=%s" % (tzo, tzn)).encode(), headers={"Content-Type": "application/x-www-form-urlencoded",
                                                           "User-Agent": UA}), timeout=20)

    def msgs(self, cid):
        return self.call("chat_get?id=" + cid)


def signup(sid, persona):
    """a new account through the public form (uid = the typed identifiant, kctestc + scenario id)"""
    ident = "kctestc" + re.sub(r"[^a-z0-9]", "", sid.lower())[:14]
    taken = {u.get("id") for u in _users()}
    base, n = ident, 1
    while ident in taken:
        n += 1
        ident = "%s%d" % (base, n)
    pwd = secrets.token_urlsafe(10)
    data = urllib.parse.urlencode({"name": persona["name"].split()[0][:40], "password": pwd, "ident": ident}).encode()
    req = urllib.request.Request(BASE + "kinochat/join", data=data, headers={
        "Content-Type": "application/x-www-form-urlencoded", "User-Agent": UA, "Accept-Language": "fr-FR"})

    class NoRedir(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    try:
        urllib.request.build_opener(NoRedir).open(req, timeout=30)
    except urllib.error.HTTPError as e:
        if e.code not in (301, 302, 303):
            raise
    if ident not in {u.get("id") for u in _users()}:
        raise RuntimeError("sign-up refused (rate limit or form) for %s" % ident)
    return ident


# ---------------------------------------------------------------- the simulated customer
SIM_SYSTEM = """You play ONE real customer talking to a freelancer called Kino in a chat app, for a realistic test. Stay in character.
You are NOT an assistant and you do not help Kino. You never mention tests, scenarios, simulations, AI or prompts.

Who you are: {who}. Name: {name}. Country: {country}. Personality: {personality}. How you write: {style}.
Write in language: {lang}. Short phone messages (1-4 sentences), the way this person really writes.

What you want: {goal}
What you know but only say when asked or when it naturally comes up: {hidden}
Money: you can spend at most {bmax} EUR; you hope for about {bhope} EUR. You pay if: {will_pay_if}. You walk away if: {walks_away_if}.
Files you have (you send one only when it makes sense, see when): {materials}
{surprise}
Rules: answer what Kino actually said. Do not invent new requirements beyond your goal and hidden facts. If Kino asks a
question you have no information for, answer as this person plausibly would (keep it consistent). If Kino shows a price card
or payment link and you agree with the price and scope, you pay ("pay": true). If Kino delivers work, read it critically as this
person: if something important is wrong or missing, say so; otherwise thank him and say what you think.
{revision}
Reply with ONE JSON object only: {{"say": "<your next message, or empty if you send nothing>", "send_file": "<file name or empty>",
"pay": false, "done": false, "note": "<one line for the test log: what you think of Kino's last message>"}}
Set "done": true only when the conversation is naturally over for you (you got what you wanted, you left, or you are waiting
for him to deliver and have nothing to add)."""


def sim_turn(sc, transcript, phase="talk"):
    import robot_warm as W
    import eval_allowance as EA
    EA.enter()
    p = sc["persona"]
    mats = ", ".join("%s (send when: %s)" % (m["file"], m["send_when"]) for m in sc.get("materials") or []) or "none"
    sur = ("Something you will bring up at a natural moment once the work is under way: %s" % sc["surprise"]) if sc.get("surprise") else ""
    rev = ("When he delivers, you ask for this ONE change: %s" % sc["revision"]) if sc.get("revision") else ""
    system = SIM_SYSTEM.format(who=p["who"], name=p["name"], country=p["country"], personality=p["personality"], style=p["style"],
                               lang=sc["lang"], goal=sc["goal"], hidden=sc["hidden"], bmax=sc["budget_eur"]["max"],
                               bhope=sc["budget_eur"]["hopes"], will_pay_if=sc["will_pay_if"], walks_away_if=sc["walks_away_if"],
                               materials=mats, surprise=sur, revision=rev)
    conv = "\n".join("%s: %s" % ("YOU" if r["who"] == "customer" else "KINO", r["text"]) for r in transcript[-40:])
    user = "The conversation so far:\n%s\n\nPhase: %s. Your next move as JSON:" % (conv or "(nothing yet)", phase)
    for _k in range(4):                       # 12-12: 2 quick tries lost 3 runs to a passing refusal/limit - back off between
        if _k:
            time.sleep(45 * _k)
        out = W.ask_text(system, user, model="sonnet", timeout=120, warm=False) or ""
        m = re.search(r"\{.*\}", out, re.S)
        if m:
            try:
                j = json.loads(m.group(0))
                return {"say": str(j.get("say") or "").strip(), "send_file": str(j.get("send_file") or "").strip(),
                        "pay": bool(j.get("pay")), "done": bool(j.get("done")), "note": str(j.get("note") or "")[:300]}
            except Exception:
                pass
    return {"say": "", "send_file": "", "pay": False, "done": True, "note": "SIMULATOR FAILED to answer in JSON"}


# ---------------------------------------------------------------- live first
def real_member_active(window_s=120):
    """a real person wrote to Kino in the last window: the test waits (they always go first)"""
    import kino_state as KSt
    d = os.path.join(LIVE, "robots", "chats")        # 12-11: was LIVE/chats (no such folder) - tests never yielded
    t = now()
    try:
        for fn in os.listdir(d):
            if not fn.endswith(".log"):
                continue
            uid = fn.rsplit("_", 1)[0]
            if KSt.is_test_uid(uid):
                continue
            if t - os.path.getmtime(os.path.join(d, fn)) < window_s:
                return uid
    except Exception:
        return None
    return None


def room_for_test(R, want_usd=3.0, max_s=5400):
    """12-11 (appointment-1~t2 / bug_fix-1~t2: Kino's day ceiling was full, the simulated customer and the judge were refused
    and two runs were scored as Kino's failures): a test starts only when the work room holds a whole run; it waits
    (the test yields - Kino's real work goes first) and gives up as BLOCKED, never as a fail"""
    import kino_spend_guard as G
    t0 = now()
    while now() - t0 < max_s:
        if float(G.work_room().get("usd") or 0) >= want_usd:
            return True
        time.sleep(120)
    R["blocked"].append({"t": now(), "why": "no budget room for a whole test run in %d min (Kino's own work first)" % (max_s // 60)})
    return False


def wait_live_first(R, max_s=900):
    t0 = now()
    while now() - t0 < max_s:
        u = real_member_active()
        if not u:
            return
        time.sleep(20)
    R["blocked"].append({"t": now(), "why": "a real member was active for %d s - the test went on after waiting" % max_s})


# ---------------------------------------------------------------- one run
def wait_reply(app, cid, after, max_s=360, quiet_s=25):
    t0, last, still, got, c = now(), -1, 0, [], {}
    while now() - t0 < max_s:
        time.sleep(4)
        c = app.msgs(cid)
        got = [m for m in c.get("msgs") or [] if m.get("role") != "user" and float(m.get("t") or 0) > after]
        if got and c.get("status") != "thinking":
            still = still + 4 if len(got) == last else 0
            last = len(got)
            if still >= quiet_s:
                break
    return got


def checkout_url(pay_url):
    """our /pay/ page -> the Whop checkout it opens (sandbox only is ever paid)"""
    req = urllib.request.Request(pay_url.replace("https://kino.owltrader.duckdns.org/", BASE), headers={"User-Agent": UA})
    try:
        r = urllib.request.urlopen(req, timeout=30)
        html = r.read().decode("utf-8", "replace")
        final = r.geturl()
    except Exception as e:
        return None, "pay page error: %s" % e
    if "sandbox.whop.com" in final:
        return final, None
    m = re.search(r"https://sandbox\.whop\.com/[^\"'<> ]+", html)
    if m:
        return m.group(0).replace("&amp;", "&"), None
    if re.search(r"https://(www\.)?whop\.com/|paypal\.|nowpayments", html):
        return None, "REFUSED: the pay page offers a REAL payment route to a test account"
    return None, "no checkout link on the pay page"


def _sandbox_status(ch):
    try:
        d = json.load(open(os.path.join(LIVE, "robots", "kino_payments_sandbox.json"), encoding="utf-8"))
        L = d if isinstance(d, list) else next((v for v in d.values() if isinstance(v, list)), [])
        return next((x.get("status") for x in L if isinstance(x, dict) and x.get("id") == ch), None)
    except Exception:
        return None


def pay_sandbox(R, pay, outdir, app=None, cid=None):
    # 12-11 (site_create t2: the customer "paid" but nothing moved - the /pay/ page is another server and refuses test
    # accounts): a person pays with the CARD BUTTON of the price card in the chat (chat_pay_card -> Whop sandbox checkout)
    url, err = None, None
    if app is not None and cid and (pay or {}).get("ref"):
        try:
            r = app.call("chat_pay_card", {"id": cid, "ref": pay["ref"]})
            url = r.get("url") if r.get("ok") and "sandbox.whop.com" in str(r.get("url") or "") else None
            err = None if url else "card button: %s" % (r.get("err") or "no sandbox checkout")
        except Exception as e:
            err = "card button error: %s" % e
    if not url:
        url, err2 = checkout_url(str((pay or {}).get("url") or ""))
        err = err if not url and err else err2
    rec = {"t": now(), "pay_url": (pay or {}).get("url"), "amount": (pay or {}).get("amount") or (pay or {}).get("eur"),
           "checkout": url, "err": err, "simulated": True, "rail": "whop_sandbox_card_4242"}
    if url:
        # 12-11 (site_create t2 retry: the script exited 0 while Whop's card field never loaded - nothing was paid): a payment
        # counts only when Kino's own record of that checkout says paid; one more try if the page failed
        _ch = url.rstrip("/").rsplit("/", 1)[-1]
        for _try in range(2):
            p = subprocess.run(["node", os.path.join(LIVE, "review", "eval", "customer_e2e_whop_pay.mjs"), outdir, url, "pay", "pay",
                                "%s@sink.kinotest" % R["uid"]], capture_output=True, text=True, timeout=300, encoding="utf-8",
                               errors="replace")
            rec["out"] = (p.stdout or "")[-1500:]
            rec["ok"] = False
            for _w in range(18):               # the webhook / reconcile: up to 3 min
                if _sandbox_status(_ch) == "paid":
                    rec["ok"] = True
                    break
                time.sleep(10)
            if rec["ok"]:
                break
            err = "checkout %s still not paid after the pay page (try %d)" % (_ch, _try + 1)
        rec["err"] = None if rec["ok"] else err
    R["payments"].append(rec)
    if not rec.get("ok"):                      # the customer will say "paid" while nothing moved: a harness defect, kept visible
        R["blocked"].append({"t": now(), "why": "sandbox payment did not go through (%s) - paid stages are not Kino's" % (err or "pay script")})
    return rec


def send_file(app, cid, R, name, note=""):
    path = name if os.path.isabs(name) else next((p for p in (os.path.join(HERE, name), os.path.join(FIX, name))
                                                  if os.path.exists(p)), os.path.join(FIX, name))
    if os.path.isdir(path):
        # 12-11: the chat takes one document at a time (no zip, no folder - a zip is refused as a bad Word file); a person with
        # a small project sends its files one by one. The fixture's own check.py is the hidden test and is never sent.
        F = sorted(os.path.join(dp, f) for dp, ds, fs in os.walk(path) for f in fs
                   if f != "check.py" and "__pycache__" not in dp and not f.endswith(".pyc"))
        R["sim_notes"].append({"t": now(), "note": "folder %s sent as %d separate files (chat has no zip/folder upload)" % (name, len(F))})
        ok = True
        for i, f in enumerate(F):
            ok = send_file(app, cid, R, f, note if i == 0 else "") and ok
            time.sleep(2)
        return ok
    if not os.path.isfile(path):
        cand = [os.path.join(dp, f) for dp, _d, fs in os.walk(FIX) for f in fs if f == os.path.basename(name)]
        path = cand[0] if cand else path
    if not os.path.isfile(path):
        R["blocked"].append({"t": now(), "why": "the customer's file %s is missing from fixtures" % name})
        return False
    mime = {"csv": "text/csv", "txt": "text/plain", "json": "application/json", "md": "text/markdown",
            "html": "text/html", "pdf": "application/pdf"}.get(path.rsplit(".", 1)[-1].lower(), "application/octet-stream")
    for _try in range(20):                     # 12-11: "Kino is still answering" -> the person waits and sends it again
        r = app.call("chat_doc", {"id": cid, "data": "data:%s;base64,%s" % (mime, base64.b64encode(open(path, "rb").read()).decode()),
                                  "name": os.path.basename(path), "note": note}, timeout=120)
        if r.get("ok") or r.get("err") != "busy":
            break
        time.sleep(15)
    R["transcript"].append({"t": now(), "who": "customer", "text": "[file %s] %s" % (os.path.basename(path), note), "ok": r.get("ok"),
                            "err": r.get("err")})
    return bool(r.get("ok"))


def take(R, got, t_sent):
    for m in got:
        role = m.get("role")
        if role in ("user", "doc", "image", "show"):     # 12-11: the customer's own upload came back as a "kino" file
            continue
        txt = m.get("text") or ""
        if role == "pay":
            txt = "[PRICE CARD %s]" % json.dumps(m.get("pay") or {}, ensure_ascii=False)[:400]
        elif m.get("name") or m.get("file"):
            txt = "[FILE %s] %s" % (m.get("name") or m.get("file"), txt)
        R["transcript"].append({"t": float(m.get("t") or now()), "who": "kino", "role": role, "text": txt,
                                "lat_s": round(float(m.get("t") or 0) - t_sent, 1) if t_sent else None,
                                "pay": m.get("pay"), "file": m.get("name") or m.get("file")})
        if role == "pay" and m.get("pay"):
            R["price_cards"].append(m.get("pay"))


def missions_of(uid):
    try:
        d = json.load(open(os.path.join(ROB, "kino_missions.json"), encoding="utf-8"))
        return [m for m in d.get("missions") or [] if m.get("uid") == uid]
    except Exception:
        return []


def run(sid, max_wall_min=120, with_job=True):
    import eval_allowance as EA
    S = scenarios()
    sc = S[sid]
    # 12-11 (owner: failures are kept, fixed, then a FRESH run): a scenario run again gets its own name (<id>~t2, ...) -
    # the earlier result and its raw run are never overwritten
    run_name, _n = sid, 1
    while os.path.exists(os.path.join(RESULTS, run_name + ".json")) or os.path.exists(os.path.join(BRIDGE, run_name)):
        _n += 1
        run_name = "%s~t%d" % (sid, _n)
    R = {"id": sid, "run": run_name, "service": sc["service"], "kind": sc["kind"], "started": now(), "transcript": [], "price_cards": [],
         "payments": [], "blocked": [], "sim_notes": [], "wakes": [], "limits": {"max_turns": sc.get("max_turns", 14),
                                                                                  "max_wall_min": max_wall_min},
         "clock": "real clock; accelerated only by waking his next work session at once (sim_days=%s)" % sc.get("sim_days")}
    if not EA.ok():
        R["blocked"].append({"t": now(), "why": "eval allowance: %s" % EA.why()})
        return finish(R, sc, "blocked")
    wait_live_first(R)
    if not room_for_test(R):
        return finish(R, sc, "blocked")
    R["uid"] = uid = signup(sid, sc["persona"])
    app = App(uid)
    outdir = os.path.join(BRIDGE, R["run"])
    os.makedirs(outdir, exist_ok=True)
    try:
        tzo, tzn = sc.get("tz", "-60/Europe/Paris").split("/", 1)
        app.tz(tzo, tzn)
    except Exception as e:
        R["blocked"].append({"t": now(), "why": "zone not set: %s" % e})
    t = now()
    r = app.call("chat_start", {"lang": sc["lang"], "app": "kinochat", "brain": "one"})
    cid = R["cid"] = r["id"]
    take(R, wait_reply(app, cid, t - 1, max_s=90), t)
    deadline = R["started"] + max_wall_min * 60
    first, turns, paid_once = True, 0, False
    while turns < int(sc.get("max_turns", 14)) and now() < deadline:
        wait_live_first(R)
        if first:
            mv = {"say": sc["opening"], "send_file": "", "pay": False, "done": False, "note": "opening"}
            first = False
        else:
            mv = sim_turn(sc, R["transcript"])
        R["sim_notes"].append({"t": now(), "note": mv["note"], "pay": mv["pay"], "done": mv["done"]})
        if mv["pay"] and R["price_cards"] and not paid_once:
            pay_sandbox(R, R["price_cards"][-1], outdir, app, cid)
            paid_once = True
        if mv["send_file"]:
            send_file(app, cid, R, mv["send_file"], mv["say"])
            take(R, wait_reply(app, cid, now() - 1), now())
            turns += 1
        elif mv["say"]:
            ts = now()
            app.call("chat_send", {"id": cid, "text": mv["say"]})
            R["transcript"].append({"t": ts, "who": "customer", "text": mv["say"]})
            take(R, wait_reply(app, cid, ts), ts)
            turns += 1
        if mv["done"]:
            R["customer_done"] = True
            break
    R["talk_turns"] = turns
    # ---- the work: wake his job session after session, the customer reads what comes
    if with_job and sc["kind"] != "unavailable":
        idle = 0
        while now() < deadline:
            M = [m for m in missions_of(uid) if m.get("status") not in ("done", "cancelled", "stuck")]
            if not M:
                # 12-11 (bug_fix-1~t4 ended while his job was still being admitted - "confirm the time shortly" - and opened a
                # minute later): a request still pending admission is waited for (up to 10 min), like a person would
                try:
                    import kino_missions as KM
                    _pw = now()
                    while not M and KM.pending_for(uid) and now() - _pw < 600:
                        time.sleep(20)
                        M = [m for m in missions_of(uid) if m.get("status") not in ("done", "cancelled", "stuck")]
                except Exception:
                    pass
            if not M:
                break
            # 12-11 (efficiency audit: site_modify-1~t2 waited 45 min with no calls - the customer had said done, the file was
            # delivered, his job sat "waiting"): customer done + every job only waiting on them = the end; kept as a finding
            if R.get("customer_done") and all(m.get("status") == "waiting" for m in M):
                R["blocked"].append({"t": now(), "why": "customer finished; job(s) left open as 'waiting' (not closed by Kino)",
                                     "kino": True})
                break
            import kino_missions as KM
            for m in M:
                if m.get("status") != "waiting":
                    KM.wake(m["id"])
                    R["wakes"].append({"t": now(), "mission": m["id"], "status": m.get("status"), "next_t_was": m.get("next_t")})
            before = max([x["t"] for x in R["transcript"]] or [now()])
            got = wait_reply(app, cid, before, max_s=900, quiet_s=40)
            if got:
                idle = 0
                take(R, got, None)
                mv = sim_turn(sc, R["transcript"], phase="work: Kino is doing the job; react only if his message needs it")
                R["sim_notes"].append({"t": now(), "note": mv["note"], "pay": mv["pay"], "done": mv["done"]})
                if mv["done"]:
                    R["customer_done"] = True
                if mv["pay"] and R["price_cards"] and not paid_once:
                    pay_sandbox(R, R["price_cards"][-1], outdir, app, cid)
                    paid_once = True
                if mv["send_file"]:
                    send_file(app, cid, R, mv["send_file"], mv["say"])
                elif mv["say"]:
                    ts = now()
                    app.call("chat_send", {"id": cid, "text": mv["say"]})
                    R["transcript"].append({"t": ts, "who": "customer", "text": mv["say"]})
            else:
                idle += 1
                if idle >= 3:
                    R["blocked"].append({"t": now(), "why": "no word from Kino over 3 woken sessions (45 min)"})
                    break
        if now() >= deadline:
            R["blocked"].append({"t": now(), "why": "wall-time limit %d min reached" % max_wall_min})
    return finish(R, sc, "ran", outdir)


def finish(R, sc, state, outdir=None):
    import verify as V
    R["ended"] = now()
    if any("SIMULATOR FAILED" in str(n.get("note")) for n in R.get("sim_notes") or []):
        # the simulated customer could not speak (model refused / ceiling): the run says nothing about Kino
        R["blocked"].append({"t": now(), "why": "simulated customer unavailable (model call refused)"})
        state = "blocked"
    R["state"] = state
    uid = R.get("uid")
    if uid:
        R["missions"] = missions_of(uid)
        R["cost"] = V.cost_of(uid, R["started"], R["ended"])
        R["sink"] = V.sink_of(uid, [m["id"] for m in R["missions"]], R["started"])
        R["deliverables"] = V.deliverables_of(R["missions"], outdir)
    R["verdict"] = V.verify(sc, R)
    os.makedirs(RESULTS, exist_ok=True)
    pub = {k: v for k, v in R.items() if k not in ("transcript", "sim_notes", "missions", "sink")}
    pub["transcript_turns"] = len(R["transcript"])
    json.dump(pub, open(os.path.join(RESULTS, "%s.json" % (R.get("run") or R["id"])), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if outdir:
        json.dump(R, open(os.path.join(outdir, "run.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return R


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    a = sys.argv[1:]
    mw = int(a[a.index("--max-wall-min") + 1]) if "--max-wall-min" in a else 120
    R = run(a[0], max_wall_min=mw, with_job="--no-job" not in a)
    print(json.dumps({k: R.get(k) for k in ("id", "uid", "state", "talk_turns", "verdict", "cost", "blocked")}, ensure_ascii=False,
                     indent=1)[:3000])
