"""kino_operators.py (2026-12-08, owner: "Unified helper and operator register ... Individual helper performance records ...
International digital operator discovery ... Verify that the selected individual meets ALL mandatory requirements. Different
helpers collectively possessing the required skills does not make an individual helper eligible. Distinguish verified
qualifications from self-declared competence.")

ONE view over every person, operator, agent and platform Kino can hand work to. It does not copy the stores (each keeps its
own life: kino_helpers workers + people who did tasks, kino_market bench, kino_team agents, kino_gateway platforms) - it reads
them, merges the same person seen in two places (same email / same chat id, exact data, never a guess on names), and adds:
  - per INDIVIDUAL: skills they declared vs skills proven by a result Kino checked himself (verified evidence)
  - per INDIVIDUAL: a performance record (verified good, failed, unverified, last results)
  - eligible(): each person checked against EVERY must-have alone - a team is never one qualified person
  - discover(): who could do a part anywhere in the world (remote digital work has no border), and the honest gap when nobody
    can - the gap goes to a "wanted" list the existing recruiting (bench / help-hunt) reads; nobody is contacted from here
Digital operators: people who work FOR Kino on a screen (marketplace research, customer messages, purchase help, calls) - each
of their tasks on a website stays inside that site's recorded procedure (kino_site_rules), never around a platform's limits.
"""
import json, os, time, threading

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_operators.json")
try:
    import kino_state as _KS
    _LK = _KS.xlock("kino_operators")
except Exception:
    _LK = threading.RLock()
SIM = 0.75                                        # meaning match for a skill (kino_recall.similar), same bar as the gateway


def _j():
    try:
        d = json.load(open(STORE, encoding="utf-8"))
    except Exception:
        d = {}
    d.setdefault("wanted", [])
    return d


def _save(d):
    tmp = STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STORE)


def _n(s):
    return " ".join(str(s or "").lower().split())


def _perf(ev):
    E = ev or []
    return {"verified_ok": sum(1 for e in E if e.get("ok") and e.get("verified")), "failed": sum(1 for e in E if not e.get("ok")),
            "unverified_ok": sum(1 for e in E if e.get("ok") and not e.get("verified")),
            "last": [("ok " if e.get("ok") else "failed ") + str(e.get("why") or "")[:60] for e in E[-2:]]}


def everyone():
    """-> {id: record}. Kinds: physical (on the ground), digital (remote screen work), both, agent (an AI worker), platform,
    business (a provider Kino books FOR a client, not someone who works for him)"""
    out, by_mail = {}, {}

    def add(rid, r):
        mail = _n(r.get("email"))
        if mail and mail in by_mail:              # the same person seen twice (same address) -> one record
            o = out[by_mail[mail]]
            o["sources"] = sorted(set(o["sources"]) | set(r["sources"]))
            o["declared"] = list(dict.fromkeys(o["declared"] + r["declared"]))
            o["ev"] = (o.get("ev") or []) + (r.get("ev") or [])
            for k in ("city", "country", "langs", "kind"):
                o[k] = o.get(k) or r.get(k)
            return
        out[rid] = r
        if mail:
            by_mail[mail] = rid
    try:
        import kino_helpers as KH
        d = KH._j()
        for uid, w in (d.get("workers") or {}).items():
            add("w:" + uid, {"id": "w:" + uid, "name": w.get("name") or uid, "uid": uid, "on": bool(w.get("on")),
                             "kind": {"local": "physical", "remote": "digital", "both": "both"}.get(w.get("kind"), "physical" if w.get("city") else "digital"),
                             "declared": [x.strip() for x in str(w.get("skills") or "").replace(";", ",").split(",") if x.strip()],
                             "city": w.get("city") or "", "country": w.get("country") or "", "langs": w.get("langs") or [],
                             "email": w.get("email") or "", "ev": list(w.get("ev") or []), "sources": ["kino_helpers.workers"]})
        for key, h in (d.get("helpers") or {}).items():
            c = str(h.get("contact") or "")
            if c.startswith("chat:") and ("w:" + c[5:]) in out:      # the same Kino Chat member who also did a task
                o = out["w:" + c[5:]]
                o["ev"] = (o.get("ev") or []) + list(h.get("ev") or [])
                o["sources"] = sorted(set(o["sources"]) | {"kino_helpers.helpers"})
                continue
            add("h:" + key, {"id": "h:" + key, "name": h.get("name") or key, "on": True, "kind": "physical",
                             "declared": [x for x in [h.get("notes")] if x], "city": "", "country": "", "langs": [],
                             "email": c if "@" in c else "", "ev": list(h.get("ev") or []), "sources": ["kino_helpers.helpers"]})
    except Exception:
        pass
    try:
        import kino_market as KMK
        for b in KMK._load().get("bench") or []:
            add("b:" + _n(b["name"]) + "|" + _n(b.get("city")), {
                "id": "b:" + _n(b["name"]) + "|" + _n(b.get("city")), "name": b["name"], "on": b.get("status") not in ("no",),
                "kind": "digital" if b.get("kind") == "operator" and not b.get("city") else ("business" if b.get("kind") == "provider" else "physical"),
                "declared": [b.get("skill") or "other"] + ([b["about"]] if b.get("about") else []), "city": b.get("city") or "",
                "country": "", "langs": [], "email": b.get("email") or "", "untested": not b.get("ok"),
                "ev": [{"ok": True, "verified": True, "why": "tested ok: " + (b.get("skill") or "")}] if b.get("ok") else [],
                "sources": ["kino_market.bench"]})
    except Exception:
        pass
    try:
        import kino_team as KTM
        for role in getattr(KTM, "ROLES", {}) or {}:
            add("agent:" + role, {"id": "agent:" + role, "name": role, "on": True, "kind": "agent", "declared": [role],
                                  "city": "", "country": "", "langs": [], "email": "", "ev": [], "sources": ["kino_team"]})
    except Exception:
        pass
    try:
        import kino_gateway as G
        for name, p in G.providers().items():
            if name == "lab":
                continue
            add("platform:" + name, {"id": "platform:" + name, "name": p.label, "on": G.enabled(name), "kind": "platform",
                                     "declared": [p.kind], "city": "", "country": "", "regions": p.regions, "langs": [],
                                     "email": "", "ev": [], "sources": ["kino_gateway"],
                                     "state": "switched on" if G.enabled(name) else ("adapter built, off" if p.implemented else "placeholder")})
    except Exception:
        pass
    for r in out.values():
        r["perf"] = _perf(r.get("ev"))
    return out


def proven(r, need):
    """'verified' if one of this person's CHECKED good results matches the need, 'declared' if only their own word does,
    '' if neither (meaning, not words)"""
    need = str(need or "").rstrip("!").strip()
    if not need:
        return ""
    try:
        import kino_recall as KRC
        V = [str(e.get("why") or "") for e in r.get("ev") or [] if e.get("ok") and e.get("verified") and e.get("why")]
        if V and max(KRC.similar(need, V)) >= SIM:
            return "verified"
        D = [x for x in r.get("declared") or [] if x]
        if D and max(KRC.similar(need, D)) >= SIM:
            return "declared"
    except Exception:
        pass
    return ""


def needs_proof(need):
    n = str(need or "").strip().lower()
    return n.endswith("!") or n.startswith(("proof:", "preuve:", "!"))


def check(r, musts):
    """one person against EVERY must-have -> {"ok", "meets" {need: verified|declared}, "missing" [...]}. A must marked '!' needs
    'verified' from THIS person's own record"""
    meets, miss = {}, []
    for need in musts or []:
        how = proven(r, need)
        if not how or (needs_proof(need) and how != "verified"):
            miss.append(need + ("" if not how else " (only declared)"))
        else:
            meets[need] = how
    return {"ok": not miss, "meets": meets, "missing": miss}


def eligible(candidates, musts):
    """candidates: records (or ids) -> [(record, meets)] of the individuals who meet ALL musts on their own"""
    E = everyone()
    out = []
    for c in candidates:
        r = E.get(c) if isinstance(c, str) else c
        if not r:
            continue
        k = check(r, musts)
        if k["ok"]:
            out.append((r, k["meets"]))
    return out


def discover(need, country="", city="", presence=False, lang="", musts=None, note_gap=True):
    """who could do this part, anywhere: physical work needs someone in that place; digital work can come from any country
    (language and the site's rules matter, not borders). -> {"people": [...], "platforms": [...], "gap": str}"""
    E = everyone()
    P = []
    for r in E.values():
        if not r.get("on") or r["kind"] in ("platform", "agent"):
            continue
        if presence:
            if r["kind"] not in ("physical", "both", "business"):
                continue
            if city and _n(r.get("city")) != _n(city) and not (country and _n(r.get("country")) == _n(country)):
                continue
        else:
            if r["kind"] not in ("digital", "both"):
                continue
            if lang and r.get("langs") and lang[:2] not in r["langs"]:
                continue
        k = check(r, list(musts or []) + ([need] if need and not musts else []))
        P.append({"id": r["id"], "name": r["name"], "kind": r["kind"], "where": ", ".join(x for x in (r.get("city"), r.get("country")) if x),
                  "ok": k["ok"], "meets": k["meets"], "missing": k["missing"], "perf": r["perf"], "untested": bool(r.get("untested"))})
    P.sort(key=lambda x: (not x["ok"], -x["perf"]["verified_ok"], x["perf"]["failed"]))
    plats = [{"name": r["name"], "state": r.get("state"), "regions": r.get("regions")} for r in E.values() if r["kind"] == "platform"]
    gap = ""
    if not any(x["ok"] for x in P):
        gap = "nobody registered can do it alone%s" % ((" in " + (city or country)) if presence and (city or country) else "")
        if note_gap:
            want(need, country, city, presence, lang, musts)
    return {"people": P[:8], "platforms": plats, "gap": gap}


def want(need, country="", city="", presence=False, lang="", musts=None):
    """an honest gap -> the wanted list (recruiting reads it; nothing is sent to anyone from here). Same gap twice = one entry"""
    key = "|".join(_n(x) for x in (need, country, city if presence else "", "p" if presence else "d", lang))
    with _LK:
        d = _j()
        for w in d["wanted"]:
            if w["key"] == key:
                w["n"] += 1
                w["t"] = round(time.time())
                _save(d)
                return w
        w = {"key": key, "need": str(need)[:160], "country": country, "city": city if presence else "", "presence": bool(presence),
             "lang": lang, "musts": list(musts or [])[:6], "n": 1, "t": round(time.time())}
        d["wanted"] = (d["wanted"] + [w])[-200:]
        _save(d)
    return w


def wanted(limit=8):
    return sorted(_j()["wanted"], key=lambda w: (-w["n"], -w["t"]))[:limit]


def performance(rid):
    r = everyone().get(rid)
    if not r:
        return "no such person"
    p = r["perf"]
    return "%s: %d verified good, %d failed, %d unverified%s" % (r["name"], p["verified_ok"], p["failed"], p["unverified_ok"],
                                                                (" - last: " + "; ".join(p["last"])) if p["last"] else "")


def block(limit=600):
    E = everyone()
    k = {}
    for r in E.values():
        if r.get("on"):
            k[r["kind"]] = k.get(r["kind"], 0) + 1
    W = wanted(3)
    s = ("WHO CAN WORK WITH YOU (one register): %s. Choose ONE person who meets every must-have alone (verified beats declared); "
         "a team is never one qualified person." % (", ".join("%d %s" % (v, kk) for kk, v in sorted(k.items())) or "nobody yet"))
    if W:
        s += " Wanted (no one yet): " + "; ".join("%s%s" % (w["need"][:50], (" in " + (w["city"] or w["country"])) if w["presence"] else " (remote)") for w in W)
    return s[:limit]
