"""test_100k.py - Project 100K research engine offline: temp store, fake search/brain/web. No network, no contact.
    python review/eval/test_100k.py
"""
import os, sys, tempfile, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_100k as H
import kino_state as KS

tmp = tempfile.mkdtemp()
KS.LOCK_DIR = tmp
H.STORE = os.path.join(tmp, "100k.json")
H.LOG = os.path.join(tmp, "100k.log")
H.RESEARCH_OK = os.path.join(tmp, "OK.flag")
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok += bool(cond)
    fail += not cond
    print(("  ok    " if cond else "  FAIL  ") + name)


def item(**k):
    b = {"name": "n", "country": "France", "city": "Lyon", "sector": "Bistro", "site": "", "channel": "", "opportunity": "menu",
         "stage": "Review", "cleared_to_contact": False, "in_kino_crm": False}
    b.update(k)
    return b


json.dump({"items": {
    "K-000001": item(site="https://www.cafe-a.fr/", channel="a@cafe-a.fr"),
    "K-000002": item(site="http://cafe-a.fr/contact"),                       # same business, other page -> duplicate
    "K-000003": item(site="https://x.eatbu.com/?lang=fr"),
    "K-000004": item(site="https://y.eatbu.com/"),                           # same host platform, different business
    "K-000005": item(site="https://b.fr", channel="stop@b.fr"),              # opted out
    "K-000006": item(site="https://c.fr"),                                   # already in Kino's sales list
    "K-000007": item(site="https://d.fr", stage="Exclude"),
}, "runs": []}, open(H.STORE, "w"))

check("no permission file -> the engine does nothing", H.run() == {"skipped": "no research permission"})
open(H.RESEARCH_OK, "w").close()

c = H._mut(lambda d: H.tidy(d, crm=({"c.fr"}, set()), opted=lambda a: a == "stop@b.fr"))
I = H._j()["items"]
check("same website = one business (duplicate marked)", I["K-000002"].get("dup_of") == "K-000001")
check("shared site platform: two sub-domains stay two businesses", not I["K-000004"].get("dup_of"))
check("opted-out address is excluded", I["K-000005"]["research"] == "excluded")
check("already in Kino's sales list is marked", I["K-000006"]["in_kino_crm"] and I["K-000006"]["research"] == "in_crm")
check("owner's Exclude stage stays excluded", I["K-000007"]["research"] == "excluded")

calls = []
r = H.recheck(n=3, get=lambda u: calls.append(u) or (("<html>" + "x" * 300) if "cafe-a" in u else ""))
r2 = H.recheck(n=10, get=lambda u: "")
I = H._j()["items"]
check("recheck skips duplicates and excluded", not any("cafe-a.fr/contact" in u for u in calls))
check("two failed checks in a row = site down", (H._mut(lambda d: H.tidy(d, crm=(set(), set()), opted=lambda a: False)) or True)
      and H._j()["items"]["K-000003"]["research"] == "site_down")

res = [{"title": "Le Petit Zinc - bistrot Namur", "url": "https://petitzinc.be/", "snippet": "carte sur photo"},
       {"title": "Top 10 bistrots de Namur", "url": "https://guide.example/top10", "snippet": "liste"},
       {"title": "Café A Lyon", "url": "https://cafe-a.fr/", "snippet": "déjà connu"}]
brain = lambda s, u: ({"queries": ["bistrot Namur"]} if "propose" in s else
                      {"items": [{"i": 0, "name": "Le Petit Zinc", "country": "Belgium", "city": "Namur", "sector": "Bistro",
                                  "gap": "menu only as a photo"},
                                 {"i": 2, "name": "Café A", "country": "France"},
                                 {"i": 9, "name": "Invented", "country": "France"}]})
dr = H.discover(brain=brain, search=lambda q, n: res)
I = H._j()["items"]
new = [it for it in I.values() if it.get("found_by") == "kino"]
check("a real business from the results is added: %s" % dr, len(new) == 1 and new[0]["site"] == "https://petitzinc.be/")
check("a business already listed is not added twice", sum("cafe-a.fr" in (it.get("site") or "") for it in I.values()) == 2)
check("a result index the search never returned is ignored (no invented link)", not any(it["name"] == "Invented" for it in I.values()))
check("a found business is never cleared to contact", new[0]["cleared_to_contact"] is False)
check("evidence points at the search result", new[0]["evidence"].startswith("https://petitzinc.be/"))

rep = H.run(brain=brain, search=lambda q, n: res, get=lambda u: "<html>" + "x" * 300)
check("a full run records its report", H._j()["runs"] and H._j()["runs"][-1].get("recheck", {}).get("checked", 0) > 0)
check("the module has no way to send anything", not any(w in open(H.__file__.replace(".pyc", ".py"), encoding="utf-8").read()
                                                       for w in ("smtplib", "send_mail", "kino_mail", ".send(")))

import kino_radar as R
R.STORE = os.path.join(tmp, "radar.json")
R.LOG = os.path.join(tmp, "radar.log")
rows = R.feed_100k()
check("radar gets research records with contact refused", rows and all(x["may"] is False for x in rows))
R.sync({"100k": rows})
oid = R.key("100k:research", rows[0]["url"])
check("radar never says go on a research record", R.may_contact(oid)[0] is False)

print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
sys.exit(1 if fail else 0)
