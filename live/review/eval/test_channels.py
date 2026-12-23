"""2026-12-11 (owner + ChatGPT, "Kino Global Revenue Engine"): channels, funnel stages, adaptive mix, hunt brief.
Synthetic data only, temp stores (never the live radar / prospects / deals)."""
import json, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
sys.stdout.reconfigure(encoding="utf-8")
import kino_radar as R
import kino_sales as S

D = tempfile.mkdtemp(prefix="chan_")
R.STORE = os.path.join(D, "radar.json")
R.HERE = D                         # brain_costs.jsonl, kino_deals.json, kino_income.json read from here
S.STORE = os.path.join(D, "prospects.json")
import kino_life as _KL            # 12-23 test isolation: his journal (radar._remember) in temp, with its own lock
_KL.F = os.path.join(D, "life.json")
_KL._LOCK = __import__("kino_state").xlock("kctest_channels_life")
OK = FAIL = 0


def check(name, cond):
    global OK, FAIL
    OK += bool(cond)
    FAIL += not cond
    print(("  ok    " if cond else "  FAIL  ") + name)


now = time.time()
# synthetic costs: 4 USD of marketplace checks, 1 USD of agency hunting, a non-commercial line that must not count
with open(os.path.join(D, "brain_costs.jsonl"), "w", encoding="utf-8") as f:
    for r in ({"t": now - 3600, "usd": 4.0, "src": "kino_income:judge", "job": ""},
              {"t": now - 3600, "usd": 1.0, "src": "kino_work:_step", "job": "com:agencies"},
              {"t": now - 3600, "usd": 9.0, "src": "kino_one:turn", "job": ""},
              {"t": now - 30 * 86400, "usd": 50.0, "src": "kino_income:judge", "job": ""}):
        f.write(json.dumps(r) + "\n")

# prospects: one public request answered and replied, one agency contacted, one direct found
S.prospect("Synthetic Asker", url="https://example.org/ask", need="fix my form", stage="replied", asked=True)
S.prospect("Synthetic Agency", url="https://agency.example", channel="agencies", stage="contacted")
S.prospect("Synthetic Shop", url="https://shop.example", stage="found")
S.prospect("Synthetic Agency", url="https://agency.example", channel="direct")        # channel is set once, never rewritten
check("a prospect keeps the channel it was found by", S.find("Synthetic Agency")["channel"] == "agencies")

rows = R.feed_sales()
R.sync({"sales": rows, "income": [{"source": "income:x", "url": "https://t.example/1", "title": "a funded task",
                                   "division": "funded_work", "intent": "asked", "src_status": "eligible", "eligible": True}]})
d = R._j()
byname = {o["title"]: o for o in d["opps"].values()}
check("an asked prospect is a public request", byname["Synthetic Asker"]["channel"] == "public_requests")
check("an agency stays agencies", byname["Synthetic Agency"]["channel"] == "agencies")
check("a found business is direct", byname["Synthetic Shop"]["channel"] == "direct")
check("a funded task is marketplaces", byname["a funded task"]["channel"] == "marketplaces")
check("the furthest stage is kept (replied)", byname["Synthetic Asker"]["stage_max"] == "replied")

# a reply later goes cold (lost) - the funnel still counts that it reached 'replied'
S.prospect("Synthetic Asker", url="https://example.org/ask", stage="lost")
R.sync({"sales": R.feed_sales()})
F = R.funnel(7)
check("lost after a reply still counts at 'replied'", F["public_requests"]["stages"]["replied"] == 1)
check("costs: marketplaces 4.00 (old line out of window)", abs(F["marketplaces"]["cost_usd"] - 4.0) < 1e-6)
check("costs: agencies 1.00 from the com: job tag", abs(F["agencies"]["cost_usd"] - 1.0) < 1e-6)
check("costs: a conversation never counts as commercial", sum(b["cost_usd"] for b in F.values()) == 5.0)

W = R.mix(F=F)
check("before 10 real contacts the owner's priorities hold", W == {k: round(v, 3) for k, v in R.CHANNELS.items()})

# results move the mix: agencies 12 contacts + 2 contracts, public requests 12 contacts, 0 replies, more cost
F2 = json.loads(json.dumps(F))
F2["agencies"]["stages"].update(contacted=12, replied=4, contract=2)
F2["agencies"]["cost_usd"] = 2.0
F2["public_requests"]["stages"].update(contacted=12, replied=0, contract=0)
F2["public_requests"]["cost_usd"] = 20.0
W2 = R.mix(F=F2)
check("a channel that signs work gains priority", W2["agencies"] > R.CHANNELS["agencies"])
check("a channel that costs without result loses priority", W2["public_requests"] < R.CHANNELS["public_requests"])
check("never below the floor, sums to 1", min(W2.values()) >= R.MIX_FLOOR - 0.01 and abs(sum(W2.values()) - 1) < 0.01)
check("halved at most", W2["public_requests"] >= R.CHANNELS["public_requests"] * 0.5 / 1.3)

W0 = dict(R.CHANNELS)
picks = []
for _ in range(20):
    picks.append(R.pick_channel(picks, W=W0))
cnt = {k: picks.count(k) for k in W0}
check("20 hunts follow 45/25/20/10 (9/5/4/2)", cnt == {"public_requests": 9, "agencies": 5, "direct": 4, "marketplaces": 2})

h = R.dashboard_html()
check("the dashboard renders, with the real-money line", "Real money collected" in h and "Synthetic Agency" not in h)
print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)
