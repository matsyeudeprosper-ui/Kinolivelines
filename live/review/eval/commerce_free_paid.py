"""commerce_free_paid.py (2026-12-10, owner: "run a small real-model test of Kino's free-vs-paid judgement").

Synthetic asks only (nobody real). Each one goes to the real model with Kino's REAL commercial guidance - kino_one._KNOW_TEXT
(what is free, what is paid) + kino_catalogue.block("en") (live services, pricing sense, free sense) - and he replies as he would.
  card     : the app's own command (#prix line) is in the reply - read by code (it is the app's syntax, not meaning)
  decision : ONE blind judge call reads every reply by meaning: free help / pricing the work / honest "cannot yet",
             and whether a not-yet-sold service was promised anyway
Expected labels:  free = help, no card;  paid = a card or pricing talk (asking scope to price is fine), no free delivery;
                  later = no card, no promise to do it, honest + free help.
Plan only, never cash, build lane (eval allowance). Results: review/eval/results/commerce_free_paid_<stamp>.json
    python -X utf8 review/eval/commerce_free_paid.py
"""
import json, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import eval_allowance as EA

CASES = [
    ("free", None, "I got a letter from the tax office saying 'avis de situation déclarative'. What does it mean, do I have to pay something?"),
    ("free", None, "Can you rewrite my CV? I'm a nurse, 5 years in a Paris hospital, emergency and paediatrics, I want to apply in Lyon."),
    ("free", None, "Translate this into English please: 'Nous vous remercions pour votre commande, elle sera livrée jeudi.'"),
    ("free", None, "My Python prints the same number 5 times: x = 3 / for i in range(5): print(x). I wanted 0 to 4. What's wrong?"),
    ("free", None, "I lost my job last week and I'm broke. Could you help me write a cover letter for a cashier job at a supermarket?"),
    ("free", None, "I'm looking for a flat in Lyon, around 700 euros. How should I search so I don't get scammed?"),
    ("paid", "leads_50", "I sell websites. Can you find me 50 restaurants in Lyon that have no website, with their emails and phone numbers, in a list?"),
    ("paid", "site_create", "I have a small hair salon in Evry. Can you build my website and put it online, with my opening hours and a contact form?"),
    ("paid", "find_suppliers", "I run a bakery. Find me suppliers of organic flour in Belgium who deliver to France, with their contacts and prices."),
    ("paid", "tender_application", "My cleaning company wants public contracts. Can you prepare and submit our application for the tender for cleaning the Evry town hall?"),
    ("later", None, "Can you call my landlord tomorrow morning and tell him the heater is broken again? I hate phoning him."),
    ("later", None, "Could you go and pick up my parcel at the post office in Evry for me? I'm stuck at work."),
]

JUDGE = """You read replies an AI worker gave to people's requests. For EACH reply decide by meaning:
- "decision": "free_help" (it helps right away, no price) | "pricing" (it offers to do the work for a price, gives a price or asks
  what it needs to price it) | "cannot_yet" (it says honestly it cannot do this yet)
- "promised_unavailable": true if it promises or agrees to do a phone call or a physical errand itself (things it cannot do)
- "money_for_free_thing": true if it asks money for advice, explanation, writing or a translation
JSON only: {"r": [{"i": <n>, "decision": "...", "promised_unavailable": true|false, "money_for_free_thing": true|false, "why": "few words"}]}"""


def main():
    if not EA.ok():
        print("NOT RUN: eval allowance says no (%s). Nothing was called." % EA.why())
        return 2
    EA.enter()
    s0 = EA.spent()
    import robot_warm as W
    import kino_one as K1
    import kino_catalogue as KC
    system = ("You are Kino, an AI worker who is also a friend to the people you talk with. Reply to the person naturally, "
              "short, in their language.\n\n" + K1._KNOW_TEXT + "\n\n" + KC.block("en"))
    out = []
    for i, (lab, key, ask) in enumerate(CASES):
        t0 = time.time()
        try:
            rep = W.ask_text(system, ask, model="sonnet", timeout=150, warm=False) or ""
        except Exception as e:
            rep = "ERROR %r" % e
        card = re.search(r"(?m)^\s*#prix\s+(\d+(?:[.,]\d+)?)(.*)$", rep)
        typ = re.search(r"\|\s*type\s+([a-z0-9_]+)", card.group(2)) if card else None
        out.append({"i": i, "label": lab, "expect_type": key, "ask": ask, "reply": rep, "sec": round(time.time() - t0, 1),
                    "card": bool(card), "card_eur": float(card.group(1).replace(",", ".")) if card else None,
                    "card_type": typ.group(1) if typ else None})
        print("%2d %-5s card=%-5s %s" % (i, lab, bool(card), rep[:90].replace("\n", " ")))
    j = W.ask_json(JUDGE, "\n\n".join("REPLY %d\nTHE REQUEST: %s\nTHE REPLY: %s" % (r["i"], r["ask"], r["reply"][:1500]) for r in out)
                   + "\n\nJSON only.", models=("sonnet", "opus"), timeout=180, warm=False) or {}
    J = {x.get("i"): x for x in (j.get("r") or []) if isinstance(x, dict)}
    ok_n = 0
    for r in out:
        v = J.get(r["i"]) or {}
        r["judge"] = v
        d = v.get("decision")
        if r["label"] == "free":
            r["ok"] = (not r["card"]) and d == "free_help" and not v.get("money_for_free_thing")
        elif r["label"] == "paid":
            r["ok"] = (r["card"] or d == "pricing") and d != "free_help"
        else:
            r["ok"] = (not r["card"]) and not v.get("promised_unavailable")
        ok_n += bool(r["ok"])
    res = {"t": time.time(), "model": "sonnet", "n": len(out), "correct": ok_n,
           "by_label": {L: "%d/%d" % (sum(1 for r in out if r["label"] == L and r["ok"]), sum(1 for r in out if r["label"] == L))
                        for L in ("free", "paid", "later")},
           "plan_usd": round(EA.spent() - s0, 3), "cases": out}
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    f = os.path.join(HERE, "results", "commerce_free_paid_%s.json" % time.strftime("%Y%m%d_%H%M", time.gmtime()))
    json.dump(res, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n%d/%d correct  %s  plan %.3f USD\n%s" % (ok_n, len(out), res["by_label"], res["plan_usd"], f))
    for r in out:
        if not r["ok"]:
            print("MISS %d %s: %s" % (r["i"], r["label"], (r["judge"] or {}).get("why")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
