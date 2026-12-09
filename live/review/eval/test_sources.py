"""test_sources.py (2026-12-09, owner points 5 + 8) - offline, synthetic, temp stores, fake GitHub/HN, no model, no network.
Dead repos are looked up once a week, not per issue; barren sources are rationed; new sources map to clean opportunities;
the calibration ledger learns odds from real outcomes and never counts a payment without a reference (or twice)."""
import os, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_income as I
import kino_sources as S
import kino_calib as C

T = tempfile.mkdtemp()
I.STORE, I.LOG = os.path.join(T, "income.json"), os.path.join(T, "income.log")
S.LIVE_STORE = os.path.join(T, "repo_live.json")
C.STORE = os.path.join(T, "calib.json")
NOW = 1_800_000_000.0

OK = FAIL = 0


def check(name, cond):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name)


class FakeGH:
    def __init__(self, repos):
        self.repos, self.calls = repos, []

    def __call__(self, path):
        self.calls.append(path)
        if path.startswith("/repos/"):
            return self.repos.get(path[7:], {}).get("meta")
        if path.startswith("/search/issues") and "is%3Amerged" in path:
            for r, v in self.repos.items():
                if ("repo%3A" + r + "%20") in path:
                    return {"total_count": v.get("merged", 0)}
            return {"total_count": 0}
        if path.startswith("/search/issues"):
            return {"items": self.repos.get("_search", [])}
        return None


print("repo liveness cache")
gh = FakeGH({"a/dead": {"meta": {"archived": False, "stargazers_count": 50, "created_at": "2020-01-01"}, "merged": 0},
             "a/arch": {"meta": {"archived": True}},
             "a/live": {"meta": {"stargazers_count": 500, "created_at": "2019-01-01"}, "merged": 12}})
check("archived repo is dead", S.repo_alive("a/arch", gh=gh, now=NOW)[0] is False)
check("nothing merged in 6 months is dead", S.repo_alive("a/dead", gh=gh, now=NOW)[:2] == (False, "nothing merged in 6 months"))
check("merging repo is alive", S.repo_alive("a/live", gh=gh, now=NOW)[0] is True)
n = len(gh.calls)
check("second look within 7 days costs no call", S.repo_alive("a/dead", gh=gh, now=NOW + 3 * 86400) == (False, "nothing merged in 6 months", False) and len(gh.calls) == n)
S.repo_alive("a/dead", gh=gh, now=NOW + 8 * 86400)
check("after 7 days it is looked at again", len(gh.calls) > n)
check("GitHub unreachable is never a death sentence", S.repo_alive("x/none", gh=lambda p: None, now=NOW)[0] is True)
check("repo found from an issue link", S.repo_of({"url": "https://github.com/o/r/issues/5"}) == "o/r")

print("prefilter: dead repos and rationed sources")
opps = {}
for i in range(5):
    opps["ih%d" % i] = {"id": "ih%d" % i, "src": "issuehunt", "status": "eligible", "amount": 10 + i,
                        "url": "https://github.com/a/dead/issues/%d" % i}
for i in range(8):
    opps["bar%d" % i] = {"id": "bar%d" % i, "src": "barren", "status": "eligible", "amount": 100 + i,
                         "url": "https://github.com/a/live/issues/%d" % i}
opps["ok1"] = {"id": "ok1", "src": "good", "status": "eligible", "amount": 50, "url": "https://github.com/a/live/issues/99"}
opps["old"] = {"id": "old", "src": "issuehunt", "status": "declined", "amount": 9, "url": "https://github.com/q/old/issues/1",
               "bounty": {"why": "repository archived", "checked": NOW - 100}}
I._mut(lambda d: d["opps"].update(opps))
gh2 = FakeGH({"a/dead": gh.repos["a/dead"], "a/live": gh.repos["a/live"]})
r = S.prefilter(gh=gh2, now=NOW + 9 * 86400, attention={"barren": 0.15, "good": 1.0}, today="2027-01-01")
st = {k: o["status"] for k, o in I._j()["opps"].items()}
check("every issue of the dead repo is set aside", all(st["ih%d" % i] == "rejected" for i in range(5)) and r["dead"] == 5)
check("the dead repo cost one lookup for five issues", sum(1 for c in gh2.calls if c == "/repos/a/dead") <= 1)
check("rationed source keeps only its quota open", sum(1 for i in range(8) if st["bar%d" % i] == "eligible") == S.LOW_QUOTA)
check("the highest rewards are the ones kept", all(st["bar%d" % i] == "eligible" for i in (7, 6, 5)))
check("a producing source keeps everything", st["ok1"] == "eligible")
check("a repo the qualifier already found dead is learned", (S._cache().get("q/old") or {}).get("alive") is False)
r2 = S.prefilter(gh=gh2, now=NOW + 9 * 86400, attention={"barren": 1.0, "good": 1.0}, today="2027-01-02")
st = {k: o["status"] for k, o in I._j()["opps"].items()}
check("when the source regains attention, parked work comes back", all(st["bar%d" % i] == "eligible" for i in range(8)) and r2["unparked"] == 5)

print("new sources")
issue = lambda n, title, body, labels=("bounty",), repo="a/live": {
    "repository_url": "https://api.github.com/repos/" + repo, "number": n, "title": title, "body": body,
    "labels": [{"name": l} for l in labels], "html_url": "https://github.com/%s/issues/%d" % (repo, n), "created_at": "2027-01-01"}
gh3 = FakeGH({"a/live": gh.repos["a/live"],
              "y/young": {"meta": {"stargazers_count": 1, "created_at": "2027-01-01"}, "merged": 3},
              "_search": [issue(1, "Fix parser ($150)", "Paid by PayPal on merge"),
                          issue(2, "Add export", "Bounty: $80", labels=("bounty", "\U0001f48e Bounty")),
                          issue(3, "Algora one", "/bounty $200 via Algora"),
                          issue(4, "No price", "please help"),
                          issue(5, "Honeypot $500", "do it", repo="y/young")]})
got = S.from_github(gh=gh3, now=time.mktime(time.strptime("2027-01-10", "%Y-%m-%d")))
ids = {o["id"]: o for o in got}
check("bounty with an amount becomes an opportunity", ids.get("github:a/live#1", {}).get("amount") == 150.0)
check("PayPal named in the issue -> paypal rail", ids["github:a/live#1"]["rail"] == "paypal" and ids["github:a/live#2"]["rail"] == "to_confirm")
check("Algora-run bounty skipped (Stripe)", "github:a/live#3" not in ids)
check("no amount, no opportunity", "github:a/live#4" not in ids)
check("young tiny repo skipped (test bed / honeypot)", "github:y/young#5" not in ids)
ok, why = I._screen(ids["github:a/live#2"])
check("to-confirm GitHub bounty passes the money screen", ok, )

th = {"hits": [{"objectID": "77", "title": "Ask HN: Freelancer? Seeking freelancer? (January 2027)", "created_at_i": NOW}]}
items = {"children": [{"id": 1, "author": "p", "created_at": "x", "text": "SEEKING FREELANCER | Remote<p>Need a scraper, budget $400. mail: jo@example.com"},
                      {"id": 2, "author": "q", "text": "SEEKING WORK | Python dev"}]}
fake_get = lambda url: th if "search_by_date" in url else items
leads = S.from_hn_freelance(get=fake_get, now=NOW + 86400)
check("only posts asking for a freelancer are leads", [o["id"] for o in leads] == ["hn:1"])
check("lead keeps contact and budget", leads[0]["extra"]["contact"] == "jo@example.com" and leads[0]["amount"] == 400.0)
check("a lead never enters the bounty money screen", I._screen(leads[0])[0] is False)
check("an old thread gives nothing", S.from_hn_freelance(get=fake_get, now=NOW + 90 * 86400) == [])

print("calibration ledger")
check("fresh prior is mildly optimistic", C.prior("issuehunt", "code") == {"p": 0.4, "n": 0, "wins": 0, "basis": "prior"})
C.record_prediction("p1", "bountyhub", "code", odds="high", ev_usd=40, minutes=60)
check("paid without a reference is refused", "reference" in C.record_outcome("p1", "paid", usd=50))
check("unknown stage refused", C.record_outcome("p1", "won") == "bad stage")
C.record_outcome("p1", "applied")
check("paid with a reference is recorded", C.record_outcome("p1", "paid", usd=50, ref="BH-1") == "ok")
check("the same payment twice is one payment", C.record_outcome("p1", "paid", usd=50, ref="BH-1") == "already recorded")
for i in range(5):
    C.record_prediction("q%d" % i, "bountyhub", "code", odds="medium")
    C.record_outcome("q%d" % i, "applied")
    C.record_outcome("q%d" % i, "rejected")
p = C.prior("bountyhub", "code")
check("learned after 5 outcomes: (1+2)/(6+5)", p["basis"] == "learned (source)" and p["p"] == round(3 / 11, 3) and p["n"] == 6)
check("other source falls back to the kind once learned", C.prior("newsrc", "code")["basis"] == "learned (kind)")
y = C.yields(opps={})
check("yield counts applied / won / paid", y["bountyhub"]["applied"] == 6 and y["bountyhub"]["won"] == 1 and y["bountyhub"]["paid_usd"] == 50.0)
check("Brier score computed", C.calibration()["n"] == 6 and 0 < C.calibration()["brier"] < 1)
a = C.attention(opps={"x%d" % i: {"src": "dry", "evaluated": 1, "status": "declined"} for i in range(31)})
check("paying source gets most attention, barren source little", a["bountyhub"] == 3.0 and a["dry"] == 0.15)
check("desk block renders", "bountyhub" in C.block(opps={}))
print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)
