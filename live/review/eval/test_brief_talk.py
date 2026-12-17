"""2026-12-17 (customer test 4): the job brief reads the conversation, so a date agreed after the price card reaches the work.
Synthetic chat in a temp folder; no live store, no model call."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_lifecycle as L

tmp = tempfile.mkdtemp()
os.makedirs(os.path.join(tmp, "chats"))
msgs = [{"t": 1, "role": "user", "text": "A flyer for my tasting on Saturday 20th please."},
        {"t": 2, "role": "ai", "text": "Saturday is the 19th - shall I write Saturday 19 December?"},
        {"t": 3, "role": "pay", "text": ""},
        {"t": 4, "role": "user", "text": "Yes, Saturday 19, town is Sampletown-QX7."}]
json.dump({"msgs": msgs}, open(os.path.join(tmp, "chats", "c1.json"), "w", encoding="utf-8"))
L.HERE = tmp
seen = {}
b = L.build_brief({"id": "m1", "cid": "c1", "what": "Flyer A5, 10h-13h", "status": "open", "log": [], "lang": "en"}, "",
                  lambda s, u: seen.setdefault("u", u) and {"objective": "flyer", "acceptance": ["date shown"]})
F = 0
for ok, what in [("Sampletown-QX7" in seen.get("u", ""), "agreed town reaches the brief prompt"),
                 ("THE CONVERSATION WITH THEM" in seen.get("u", ""), "conversation block present"),
                 (b.get("objective") == "flyer", "model brief kept")]:
    print("OK " if ok else "FAIL", what)
    F += not ok
none = L.job_talk({"cid": "nope"})
print("OK " if none == "" else "FAIL", "missing chat -> empty"); F += none != ""
print("FAILS", F)
