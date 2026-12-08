"""kino_ablate.py (2026-12-08, owner: "Run ablations ... Every additional intelligence must demonstrate its contribution.")

One switch per mind part, so a test can turn ONE part off and measure what Kino loses without it. Nothing is off unless a test
asks: env KINO_ABLATE="understanding,move_route" (a run) or robots/kino_ablate.json {"off": [...]} (the live app - empty by
default; the owner/a test sets it, never Kino). Unknown names are ignored.

    import kino_ablate as KA
    if KA.on("understanding"): ...
"""
import json, os, time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_ablate.json")
PARTS = ("understanding", "move_route", "deep", "route", "caps", "skills", "authority_brief", "operators", "treasury",
         "on_demand")        # on_demand (12-08, kino_effort): off = every after-thought runs on every moment, as before
_C = {"t": 0.0, "off": frozenset()}


def off():
    if time.time() - _C["t"] > 30:
        s = set(x.strip() for x in os.environ.get("KINO_ABLATE", "").split(",") if x.strip())
        try:
            s |= set(json.load(open(STORE, encoding="utf-8")).get("off") or [])
        except Exception:
            pass
        _C.update(t=time.time(), off=frozenset(x for x in s if x in PARTS))
    return _C["off"]


def on(part):
    return part not in off()
