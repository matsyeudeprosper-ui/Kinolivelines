"""synthetic test: portfolio entries need completed work + the customer's written permission after delivery (temp stores)"""
import os, sys, tempfile, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "robots"))
import kino_portfolio as P

P.STORE = os.path.join(tempfile.mkdtemp(), "pf.json")
P.FETCH = lambda u: 200 if "ok" in u else 404
P.JUDGE = lambda words, terms: "yes you can show it" in words
R = types.ModuleType("kino_register")
DEALS = {"deals": [{"id": "d1", "name": "Shop A", "ref": "a@example.invalid", "work": "completed",
                    "history": [[1000, "work", "delivered"]]},
                   {"id": "d2", "name": "Shop B", "ref": "b@example.invalid", "work": "delivered",
                    "history": [[1000, "work", "delivered"]]}]}
MSG = {"a@example.invalid": [{"t": 900, "ref": "m0", "source": "email", "text": "early words", "body": "early words"},
                             {"t": 2000, "ref": "m1", "source": "email", "text": "yes you can show it", "body": "yes you can show it"}]}
R._deals = lambda: DEALS
R._find = lambda D, k: next((d for d in D["deals"] if d["id"] == k), None)
R._norm = lambda s: " ".join(str(s or "").lower().split())
R._deal_email = lambda d: d["ref"]
R._delivered_t = lambda d: max([h[0] for h in d["history"] if h[2] == "delivered"] or [0])
R._their_messages = lambda a: MSG.get(a, [])
R._own_words = lambda t: t
sys.modules["kino_register"] = R
F = 0
F += P.add_customer("d2", "Fix", "https://ok.example", "yes you can show it")["ok"]            # not completed
F += P.add_customer("d1", "Fix", "https://bad.example", "yes you can show it")["ok"]           # link does not open
F += P.add_customer("d1", "Fix", "https://ok.example", "words never sent")["ok"]               # not their words
F += P.add_customer("d1", "Fix", "https://ok.example", "early words")["ok"]                    # before delivery
r = P.add_customer("d1", "Site fix", "https://ok.example", "yes you can show it", label="bakery, France")
F += not r["ok"]
F += not P.add_sample("Demo landing page", "https://ok.example/demo", "built as a demonstration")["ok"]
F += len(P.public()) != 2
P.withdraw(r["id"], "customer asked")
F += [x["kind"] for x in P.public()] != ["sample"]
print("FAILS", F)
