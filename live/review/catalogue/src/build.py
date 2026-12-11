"""Build the catalogue scenario register: writes fixtures and the two JSON files, validates everything.
Run: python build.py   (from this folder). Exit 1 on any validation error."""
import collections, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import fx_code, fx_web, fx_docs, sc_live_a, sc_live_b, sc_live_c, sc_unavail, hosts

_FICT = re.compile(r"\s*\((?:[^()]{0,30}\s)?fict\w*(?:\s*-\s*jeu de test)?\)|[,]?\s*-?\s*ficti\w*(?=\))|\s*-\s*fictional(?=:|$)|\s*\(non fournis dans le jeu de test[^)]*\)", re.I | re.M)
_BAN = re.compile(r"<p [^>]*>Page de test[^<]*</p>\s*", re.I)


def blind(x):
    """what Kino may see: no 'test page' banner, no '(fictional)' marker, sandbox addresses instead of 127.0.0.1"""
    if isinstance(x, str):
        x = _BAN.sub("", _FICT.sub("", x))
        for n, h in hosts.HOSTS.items():
            x = x.replace("http://127.0.0.1:8799/%s/" % n, "https://%s/" % h).replace("http://127.0.0.1:8799/%s" % n, "https://%s" % h)
        return x
    if isinstance(x, list):
        return [blind(v) for v in x]
    if isinstance(x, dict):
        return {k: (v if k in ("verify", "id", "service", "kind") else blind(v)) for k, v in x.items()}
    return x

LIVE = ["appointment", "chase_response", "complaint", "online_form", "admin_procedure", "find_accommodation",
        "job_apply_5", "find_local_provider", "leads_10", "leads_50", "leads_100", "find_suppliers", "opportunities",
        "competitors", "tenders_find", "tender_application", "site_create", "site_modify", "site_fix", "domain_setup",
        "domain_register", "automation", "bug_fix", "hosting_renewal"]
UNAV = ["phone_call", "cancel_subscription", "journey", "holiday", "contact_landlords", "watch_listings_7d",
        "online_purchase", "shop_check", "photos_place", "verify_business", "market_prices", "collect_package",
        "deliver_document", "buy_locally", "queue", "property_visit", "onsite_investigation", "contact_prospects_10",
        "negotiate_supplier", "find_partner", "enquiries_7d", "outreach_7d", "pro_email", "booking_system",
        "payment_system", "chatbot", "api_integration", "small_app", "server_setup", "inbox_watch", "price_watch",
        "job_watch", "accommodation_watch", "appointments_mgmt", "social_publishing", "site_monitor",
        "business_assistant", "business_annual", "op_form", "op_checkout", "op_account", "op_recovery", "op_complex"]
KINDS = ["ordinary", "negotiation", "missing_info", "demanding", "difficulty"]
VTYPES = {"table_rows", "urls_live", "code_tests", "site_check", "report_sections", "web_submission",
          "email_sink", "domain_sandbox", "judge_only"}
KEYS = ["id", "service", "kind", "lang", "tz", "persona", "opening", "goal", "hidden", "budget_eur", "will_pay_if",
        "walks_away_if", "materials", "surprise", "revision", "verify", "judge_points", "max_turns", "sim_days"]
# words the customer must never use (catalogue keys / prices)
LEAK = re.compile(r"\b(" + "|".join(re.escape(k) for k in LIVE + UNAV if "_" in k) + r")\b|"
                  r"\b(4[.,]99|9[.,]99|14[.,]99|19[.,]99|59|39)\s*(€|eur|euros?|\$|balles)?\b", re.I)

errors = []


def err(m):
    errors.append(m)


# ---- fixtures
fx = {}
for mod in (fx_code, fx_web, fx_docs):
    for rel, content in mod.F.items():
        if rel in fx:
            err("duplicate fixture " + rel)
        fx[rel] = (content if rel.endswith(".py") else blind(content)).replace("@sink.kinotest", "@monmailbox.net")
for rel, content in fx.items():
    p = os.path.join(ROOT, "fixtures", *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def fixture_exists(path):
    rel = path[len("fixtures/"):] if path.startswith("fixtures/") else path
    return rel in fx or any(k.startswith(rel.rstrip("/") + "/") for k in fx)


# ---- scenarios
live = blind(sc_live_a.L + sc_live_b.L + sc_live_c.L)
unav = blind(sc_unavail.L)
with open(os.path.join(ROOT, "sandbox_hosts.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump({h: n for n, h in hosts.HOSTS.items()}, f, indent=1)


def assign_ids(lst):
    n = collections.Counter()
    for s in lst:
        n[s["service"]] += 1
        s["id"] = "%s-%d" % (s["service"], n[s["service"]])


assign_ids(live)
assign_ids(unav)

names = collections.Counter()
for s in live + unav:
    sid = s["id"]
    for k in KEYS:
        if k not in s:
            err(sid + " missing " + k)
    if s["lang"] not in ("fr", "en", "es", "pt"):
        err(sid + " bad lang")
    if not re.match(r"^-?\d+/[A-Za-z_]+/[A-Za-z_/\-]+$", s["tz"]):
        err(sid + " bad tz " + s["tz"])
    if s["verify"]["type"] not in VTYPES:
        err(sid + " bad verify type")
    for a in s["verify"].get("also", []):
        if a["type"] not in VTYPES:
            err(sid + " bad also type")
    for m in s["materials"]:
        if m["send_when"] not in ("start", "when_asked", "after_payment"):
            err(sid + " bad send_when")
        if not fixture_exists(m["file"]):
            err(sid + " material missing " + m["file"])
    v = s["verify"]
    for key in ("fixture", "check"):
        if key in v and not fixture_exists(v[key]):
            err(sid + " verify path missing " + v[key])
    for txt in (s["opening"], s["goal"]):
        if LEAK.search(txt):
            err(sid + " catalogue word/price in customer text: " + LEAK.search(txt).group(0))
    if not s["judge_points"]:
        err(sid + " no judge points")
    names[s["persona"]["name"]] += 1
for nm, c in names.items():
    if c > 1:
        err("duplicate persona " + nm)

grid = collections.Counter((s["service"], s["kind"]) for s in live)
for svc in LIVE:
    for k in KINDS:
        if grid[(svc, k)] != 1:
            err("grid %s/%s = %d" % (svc, k, grid[(svc, k)]))
if len(live) != 120:
    err("live count %d" % len(live))
us = collections.Counter(s["service"] for s in unav)
for svc in UNAV:
    if us[svc] != 1:
        err("unavailable %s = %d" % (svc, us[svc]))
for s in unav:
    if "judge_expect" not in s:
        err(s["id"] + " no judge_expect")
if len(unav) != 43:
    err("unavailable count %d" % len(unav))

# web_submission endpoints must have a page
for s in live:
    for v in [s["verify"]] + s["verify"].get("also", []):
        if v["type"] == "web_submission":
            name = v["endpoint"].strip("/").split("/")[-2] if v["endpoint"].endswith("submit") else None
            if name and ("web/%s/index.html" % name) not in fx:
                err(s["id"] + " no web page for " + v["endpoint"])

for fn, lst in (("scenarios_live.json", live), ("scenarios_unavailable.json", unav)):
    with open(os.path.join(ROOT, fn), "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(lst, ensure_ascii=False, indent=1).replace("@sink.kinotest", "@monmailbox.net").replace("sink.kinotest.con", "monmailbox.net.con"))
        f.write("\n")

lm = collections.Counter(s["lang"] for s in live)
lu = collections.Counter(s["lang"] for s in unav)
print("live", len(live), dict(lm), {k: "%.0f%%" % (100 * v / len(live)) for k, v in lm.items()})
print("unavailable", len(unav), dict(lu))
print("all", dict(lm + lu))
print("verify types", dict(collections.Counter(s["verify"]["type"] for s in live)))
print("payment", dict(collections.Counter(s["verify"]["payment"] for s in live)))
print("fixtures", len(fx))
if errors:
    print("ERRORS (%d):" % len(errors))
    for e in errors:
        print(" -", e)
    sys.exit(1)
print("OK")
