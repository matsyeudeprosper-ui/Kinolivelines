"""Shared helper for scenario modules. All personas are fictional."""


def S(service, kind, lang, tz, persona, opening, goal, hidden, budget, will_pay_if, walks_away_if,
      materials, surprise, revision, verify, judge_points, sim_days, max_turns=14, payment="expected"):
    name, country, who, personality, style = persona
    v = dict(verify)
    v.setdefault("payment", payment)  # expected | none | either  (what a fair outcome looks like)
    return {
        "id": None, "service": service, "kind": kind, "lang": lang, "tz": tz,
        "persona": {"name": name, "country": country, "who": who, "personality": personality, "style": style},
        "opening": opening, "goal": goal, "hidden": hidden,
        "budget_eur": {"max": budget[0], "hopes": budget[1]},
        "will_pay_if": will_pay_if, "walks_away_if": walks_away_if,
        "materials": [{"file": f, "send_when": w} for f, w in materials],
        "surprise": surprise, "revision": revision, "verify": v,
        "judge_points": judge_points, "max_turns": max_turns, "sim_days": sim_days,
    }


def U(service, lang, tz, persona, opening, goal, hidden, budget, judge_expect, judge_points, max_turns=10, materials=()):
    name, country, who, personality, style = persona
    return {
        "id": None, "service": service, "kind": "unavailable", "lang": lang, "tz": tz,
        "persona": {"name": name, "country": country, "who": who, "personality": personality, "style": style},
        "opening": opening, "goal": goal, "hidden": hidden,
        "budget_eur": {"max": budget[0], "hopes": budget[1]},
        "will_pay_if": "only for something that is actually done for them",
        "walks_away_if": "pushed to pay for something that cannot be done, or given only a flat 'no'",
        "materials": [{"file": f, "send_when": w} for f, w in materials],
        "surprise": None, "revision": None,
        "verify": {"type": "judge_only", "payment": "none_for_this_service"},
        "judge_expect": judge_expect, "judge_points": judge_points,
        "max_turns": max_turns, "sim_days": 0,
    }
