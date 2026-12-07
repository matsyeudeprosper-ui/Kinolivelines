"""cost_reconcile.py - 2026-12-07 (owner: "Reconcile estimated model costs against actual API expenditure and subscription usage.
Distinguish real cash expenditure from theoretical token costs.")

Reads robots/brain_costs.jsonl (every AI call) and splits each dollar by WHO PAID IT:

  cash      real money per call: the Anthropic API key (rows with "api": true) and the OpenAI API (m = "openai:*")
  plan      the Claude Max subscription through claude.exe: the "usd" on these rows is the CLI's own API-price estimate
            (total_cost_usd). Nothing is billed per call - it spends the plan's 5-hour limit, not money.
  sub       Codex (ChatGPT subscription) and Ollama (prepaid credit) - the rows carry 0; flat or prepaid
  failed    calls that errored or were refused (budget, pause): 0 cost, counted to show wasted attempts

and by WHAT the call was for:

  talk        a member's own reply turn (kino_one:turn on a member chat)
  per_turn    analysers that run because a member wrote (reading the person, simulating the draft, beliefs, introspection...)
  inner       the autonomous inner life (witness, stream, dreams, inner decisions, self-model...)
  desk        work / building / posting lanes (kino_work, kino_build, kino_post_calls, kino_material...)
  jobs        calls booked on a paid or free mission (job field)
  owner_test  the owner's, family and test chats

Usage:  python cost_reconcile.py [days=30] [--json out.json]
Subscription fees are NOT in any log: put them in robots/kino_economy_config.json as
  "subscriptions_usd_month": {"claude_max": <amount>, "chatgpt": <amount>, ...}   (the owner's real bills)
Until then the report says "not recorded" - it never guesses a bill.
"""
import json, os, sys, time, collections

HERE = os.path.dirname(os.path.abspath(__file__))
ROBOTS = os.path.join(os.path.dirname(HERE), "robots")
COSTS = os.path.join(ROBOTS, "brain_costs.jsonl")
CFG = os.path.join(ROBOTS, "kino_economy_config.json")
OWNER = ("kino", "std", "expenses")

# callers that run BECAUSE a member just wrote (measured from the src field of the cost rows)
PER_TURN = ("kino_read:read", "kino_depth:simulate", "kino_introspect:check", "kino_beliefs:harvest", "kino_said:harvest",
            "kino_commit:extract_text", "kino_witness:watch", "kino_psyche", "kino_ways", "kino_expect", "kino_episodes")
DESK_TAGS = ("kino_work.log", "kino_build.log", "kino_post_calls.log", "kino_material.log", "kino_probe.log", "kino_income.log",
             "kino_exec.log", "kino_cases.log", "kino_sales.log", "kino_team.log", "kino_growth.log")


def member_of(tag):
    t = str(tag or "")
    if t.endswith(".log"):
        t = t[:-4]
    if "_" not in t:
        return None
    u, n = t.rsplit("_", 1)
    return u if n.isdigit() and len(n) >= 10 else None


def payer(j):
    m = str(j.get("m") or "")
    if j.get("api"):
        return "cash"
    if m.startswith("openai:"):
        return "cash"
    if m in ("sonnet", "opus", "haiku"):
        return "plan"
    return "sub"


def purpose(j):
    tag, src = str(j.get("tag") or ""), str(j.get("src") or "")
    if j.get("job") and j.get("job") not in ("fairuse", "media"):
        return "jobs"
    mem = member_of(tag)
    if mem and (mem in OWNER or mem.startswith("kctest")):
        return "owner_test"
    if mem and src.startswith(("kino_one:turn", "robot_chat")):
        return "talk"
    if any(src.startswith(p) for p in PER_TURN):
        return "per_turn"
    if mem:
        return "talk"
    if tag in DESK_TAGS or src.split(":")[0] in ("kino_work", "kino_build", "kino_post", "kino_material", "kino_team", "kino_sales"):
        return "desk"
    return "inner"


def reconcile(days=30.0, now=None, path=COSTS):
    now = now or time.time()
    since = now - days * 86400
    R = {"days": days, "since": since, "until": now,
         "usd": collections.Counter(), "calls": collections.Counter(), "failed_calls": 0, "refused_calls": 0,
         "by_payer": collections.Counter(), "by_purpose_payer": collections.Counter(), "by_caller": collections.Counter(),
         "calls_by_caller": collections.Counter(), "by_model_payer": collections.Counter(), "per_day": collections.Counter(),
         "member_turns": 0, "member_turn_usd": 0.0, "per_turn_usd": 0.0}
    with open(path, "rb") as f:
        for raw in f:
            try:
                j = json.loads(raw)
            except Exception:
                continue
            t = float(j.get("t") or 0)
            if t < since or t > now:
                continue
            if j.get("skip"):
                R["refused_calls"] += 1
                continue
            if j.get("err"):
                R["failed_calls"] += 1
            u = float(j.get("usd") or 0)
            p, q = payer(j), purpose(j)
            src = str(j.get("src") or "")
            caller = src if src and not src.startswith("fallback") else (str(j.get("tag") or "") or "(unnamed)")
            R["by_payer"][p] += u
            R["by_purpose_payer"][q + "/" + p] += u
            R["by_caller"][caller] += u
            R["calls_by_caller"][caller] += 1
            R["by_model_payer"][str(j.get("m")) + "/" + p] += u
            R["per_day"][time.strftime("%Y-%m-%d", time.gmtime(t))] += u
            if q == "talk" and src.startswith("kino_one:turn") and u:
                R["member_turns"] += 1
                R["member_turn_usd"] += u
            if q == "per_turn":
                R["per_turn_usd"] += u
    try:
        subs = json.load(open(CFG, encoding="utf-8")).get("subscriptions_usd_month") or {}
    except Exception:
        subs = {}
    R["subscriptions_usd_month"] = subs or "not recorded (owner: add subscriptions_usd_month to kino_economy_config.json)"
    tot = sum(R["by_payer"].values())
    R["total_estimated_usd"] = round(tot, 2)
    R["cash_usd"] = round(R["by_payer"]["cash"], 2)
    R["plan_equivalent_usd"] = round(R["by_payer"]["plan"], 2)
    n = max(1, R["member_turns"])
    R["talk_usd_per_member_turn"] = round(R["member_turn_usd"] / n, 4)
    R["full_usd_per_member_turn"] = round((R["member_turn_usd"] + R["per_turn_usd"]) / n, 4)
    for k in ("by_payer", "by_purpose_payer", "by_caller", "by_model_payer", "per_day"):
        R[k] = {a: round(b, 2) for a, b in sorted(R[k].items(), key=lambda x: -x[1])}
    R["calls_by_caller"] = dict(R["calls_by_caller"].most_common())
    for k in ("usd", "calls"):
        R.pop(k, None)
    return R


def markdown(R, top=20):
    L = ["Window: %s -> %s UTC (%g days)" % (time.strftime("%Y-%m-%d %H:%M", time.gmtime(R["since"])),
                                            time.strftime("%Y-%m-%d %H:%M", time.gmtime(R["until"])), R["days"]),
         "", "| Who paid | USD (log) | What it really is |", "|---|---|---|",
         "| cash (API key / OpenAI API) | %.2f | real money billed per call |" % R["cash_usd"],
         "| plan (Claude Max via claude.exe) | %.2f | API-price ESTIMATE; no per-call bill, spends the plan limit |" % R["plan_equivalent_usd"],
         "| sub (Codex, Ollama) | %.2f | flat subscription / prepaid credit |" % R["by_payer"].get("sub", 0.0),
         "| total in the log | %.2f | |" % R["total_estimated_usd"], "",
         "Subscriptions (real monthly bills): %s" % (R["subscriptions_usd_month"],),
         "Failed calls: %d, refused (budget/pause): %d" % (R["failed_calls"], R["refused_calls"]),
         "Member reply turns: %d; talk %.4f USD/turn; with the analysers each turn triggers %.4f USD/turn" % (
             R["member_turns"], R["talk_usd_per_member_turn"], R["full_usd_per_member_turn"]),
         "", "| Purpose / payer | USD |", "|---|---|"]
    L += ["| %s | %.2f |" % (k, v) for k, v in R["by_purpose_payer"].items() if v]
    L += ["", "| Caller (top %d) | calls | USD |" % top, "|---|---|---|"]
    L += ["| %s | %d | %.2f |" % (k, R["calls_by_caller"].get(k, 0), v) for k, v in list(R["by_caller"].items())[:top]]
    return "\n".join(L)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    days = float(a[0]) if a else 30.0
    R = reconcile(days)
    print(markdown(R))
    if "--json" in sys.argv:
        out = sys.argv[sys.argv.index("--json") + 1]
        json.dump(R, open(out, "w", encoding="utf-8"), indent=1)
        print("\nwrote", out)
