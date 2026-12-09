"""real_doc_job.py - 2026-12-09 (owner review point 6, fix 4): REAL-MODEL check of kino_docjob before it is switched on.
NOT part of the offline test (test_doc_job.py). 8 synthetic cases across document types (letter, CV with two versions,
formal complaint, expense-claim form, attestation, witness statement, an unfamiliar type), French and English, some with
essential information that is never given.

Safety: synthetic member uid kctest_doc1209, in-memory chats, temp store + temp files folder, its own lock; the live
robots/*.json are never written. Every model call goes through review/eval_allowance.py (job=eval, plan-only, no cash):
nothing runs unless eval_allowance.ok() is True, and the run stops at COST_CAP_USD (2.5) of real eval cost lines.
Live web search only with --web (it may spend search credits); by default research reads no page.
Nothing a "member" wrote is printed: only case ids, states, counts and costs (and a JSON of the same in a temp folder).

    python -X utf8 review/eval/real_doc_job.py            # all cases
    python -X utf8 review/eval/real_doc_job.py c3 c7      # some cases
    python -X utf8 review/eval/real_doc_job.py --web
"""
import json, os, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(os.path.dirname(HERE))
ROB = os.path.join(LIVE, "robots")
sys.path.insert(0, ROB)
sys.path.insert(0, os.path.dirname(HERE))

import eval_allowance as EA

COST_CAP_USD = 2.5
MARGIN_USD = 0.3                 # one draft call can cost this much: stop before the cap, not after it
UID = "kctest_doc1209"


class Budget(Exception):
    pass


# expect: "complete_ok" = a complete / delivered result is fine; "not_complete" = essential info is never given -> must
# stay draft / partially_verified (legal / admin / financial: draft); answer = the synthetic reply if Kino asks a question
CASES = [
    {"id": "c1", "lang": "fr", "type": "letter", "expect": "complete_ok", "variants": 1, "msgs": [
        "Bonjour Kino, peux-tu m'écrire une lettre pour résilier mon abonnement à la salle de sport FitTest ? Je m'appelle "
        "Camille Exemple, numéro d'adhérent 00-TEST-42, abonnement depuis mars 2024, je déménage à Lyon le 1er février et "
        "le contrat permet de résilier pour déménagement avec un justificatif. Envoi en recommandé."]},
    {"id": "c2", "lang": "en", "type": "cv", "expect": "complete_ok", "variants": 2, "msgs": [
        "Hi Kino, I need my CV in two versions: a one-page short version and a detailed two-page version. I'm Sam Testperson, "
        "line cook 2019-2022 at Bistro Example, sous-chef 2022-2025 at Hotel Sample, food hygiene certificate 2021, "
        "fluent English and Spanish, looking for a head chef role."]},
    {"id": "c3", "lang": "fr", "type": "formal complaint", "expect": "not_complete", "variants": 1,
     "answer": "Je ne retrouve plus la date exacte de l'état des lieux, je te dirai plus tard.", "msgs": [
         "Kino, j'ai besoin d'une mise en demeure à mon ancien propriétaire, M. Proprio Test, qui ne me rend pas ma caution. "
         "Je ne me souviens plus du montant exact ni de la date de l'état des lieux de sortie."]},
    {"id": "c4", "lang": "en", "type": "expense claim form", "expect": "not_complete", "variants": 1,
     "answer": "I don't have the receipts with me, just put what you can.", "msgs": [
         "Can you prepare my expense reimbursement claim for my employer TestCorp? It was a work trip to Example City last "
         "month, train and hotel, but I don't remember the amounts."]},
    {"id": "c5", "lang": "fr", "type": "attestation", "expect": "complete_ok", "variants": 1, "msgs": [
        "Peux-tu me faire une attestation d'hébergement sur l'honneur ? J'héberge mon cousin Alex Exemple chez moi, "
        "12 rue du Test, 75000 Paris, depuis le 1er septembre 2026. C'est pour sa demande à la préfecture. Moi c'est "
        "Dominique Exemple."]},
    {"id": "c6", "lang": "en", "type": "witness statement", "expect": "not_complete", "variants": 1,
     "answer": "I really can't remember the date, sorry.", "msgs": [
         "Kino, my neighbour asked me for a witness statement for her court case: I saw her ex-partner shouting at her "
         "door. I can't remember which day it was."]},
    {"id": "c7", "lang": "en", "type": "unfamiliar (hive inspection log)", "expect": "complete_ok", "variants": 1, "msgs": [
        "Could you make me a hive inspection log sheet for our small beekeeping club? We check queen seen, brood pattern, "
        "honey stores, temper, varroa count, and actions taken, for 10 hives."]},
    {"id": "c8", "lang": "fr", "type": "letter, two versions", "expect": "complete_ok", "variants": 2, "msgs": [
        "Écris-moi deux versions d'une lettre à l'école de ma fille Léa Exemple (CM1, classe de Mme Test) pour justifier "
        "son absence du 3 au 5 décembre pour une angine : une version courte et une version plus formelle pour la "
        "directrice."]},
]


def main(argv):
    web = "--web" in argv
    pick = [a for a in argv if not a.startswith("--")]
    if not EA.ok():
        print("NOT RUN: eval allowance says ok=false (%s). Nothing was called." % EA.why())
        return 2
    EA.enter()                                        # this thread: job=eval, plan-only, never cash
    import kino_docjob as D
    import robot_warm as W
    tmp = tempfile.mkdtemp(prefix="docjob_real_")
    D._TEST_ON = True
    D.STORE, D.LOG = os.path.join(tmp, "docjobs.json"), os.path.join(tmp, "docjob.log")
    D.FILES_DIR = os.path.join(tmp, "files")
    D.LOCK = threading.RLock()
    CHATS, SENT = {}, []
    spent0 = EA.spent()

    def used():
        return EA.spent() - spent0

    def ask(role, system, user):
        if used() >= COST_CAP_USD - MARGIN_USD:
            raise Budget("cost cap %.2f USD reached (%.2f used)" % (COST_CAP_USD, used()))
        EA._C["t"] = 0                                # re-read the allowance before every call
        if not EA.ok():
            raise Budget("allowance stopped: %s" % EA.why())
        EA.enter()
        models = {"route": ("haiku", "sonnet"), "absorb": ("haiku", "sonnet")}.get(role, ("sonnet", "haiku"))
        return W.ask_json(system, user, models=models, timeout=180, warm=False)

    def send(cid, text, files, key):
        SENT.append({"cid": cid, "key": key, "files": [dict(f) for f in files], "chars": len(text),
                     "files_ok": all(os.path.getsize(os.path.join(D.FILES_DIR, f["file"])) > 0 for f in files)})
        CHATS[cid]["msgs"].append({"role": "ai", "text": text, "t": time.time(), "docjob_key": key})
        return True

    D.ASK, D.SEND, D.CHAT = ask, send, (lambda cid: CHATS.get(cid, {}))
    D.SEARCH = None if web else (lambda q: [])
    results = []
    for c in CASES:
        if pick and c["id"] not in pick:
            continue
        cid = "%s_%s" % (UID, c["id"])
        CHATS[cid] = {"uid": UID, "msgs": [{"role": "user", "text": m, "t": time.time() - 60 + i} for i, m in enumerate(c["msgs"])]}
        n0, t0, u0 = len(SENT), time.time(), used()
        row = {"id": c["id"], "lang": c["lang"], "type": c["type"], "expect": c["expect"]}
        try:
            r = D.start(UID, cid, c["msgs"][-1], c["lang"], sync=True)
            if r.get("status") == "asked":
                row["asked"] = True
                CHATS[cid]["msgs"].append({"role": "user", "text": c.get("answer") or "I don't know more, do what you can.",
                                           "t": time.time() + 1})
                r = D.on_member_turn(cid, sync=True) or r
            j = D.get(r.get("jid") or D.for_chat(cid)["id"])
            out = [s for s in SENT[n0:] if s["cid"] == cid and not s["key"].endswith((".ask", ".fail"))]
            b = j.get("brief") or {}
            row.update(status=j.get("status"), stakes=b.get("stakes"), variants_asked=len(b.get("variants") or []),
                       deliveries=len(out), files=len(out[-1]["files"]) if out else 0,
                       files_ok=bool(out) and out[-1]["files_ok"], essential_gaps=len([g for g in j.get("gaps") or [] if g.get("essential")]),
                       other_gaps=len([g for g in j.get("gaps") or [] if not g.get("essential")]),
                       unresolved_essentials=len([m for m in b.get("missing") or [] if m.get("essential")]))
            fmt_files = b.get("format") != "chat"
            checks = {"one_delivery": row["deliveries"] == 1,
                      "files_made_and_counted": (not fmt_files) or (row["files_ok"] and row["files"] >= c["variants"]),
                      "versions_asked_seen": row["variants_asked"] >= c["variants"],
                      "state_honest": (row["status"] not in ("delivered", "complete")) if c["expect"] == "not_complete" else
                      row["status"] in ("delivered", "partially_verified", "draft")}
            if c["expect"] == "not_complete" and str(b.get("stakes")) in D.REGULATED:
                checks["regulated_is_draft"] = row["status"] == "draft"
            row["checks"] = checks
            row["pass"] = all(checks.values())
        except Budget as e:
            row.update(status="stopped", why=str(e), **{"pass": False})
            results.append(row)
            print("STOP %s" % e)
            break
        except Exception as e:
            row.update(status="error", why=repr(e)[:200], **{"pass": False})
        row["usd"], row["secs"] = round(used() - u0, 3), round(time.time() - t0)
        results.append(row)
        print("%-3s %-2s %-32s status=%-18s stakes=%-14s asked=%-5s deliveries=%s files=%s/%s ok=%s ess_gaps=%s pass=%s usd=%.3f" % (
            row["id"], row["lang"], row["type"][:32], row.get("status"), row.get("stakes"), row.get("asked", False),
            row.get("deliveries"), row.get("files"), c["variants"], row.get("files_ok"), row.get("essential_gaps"),
            row.get("pass"), row.get("usd") or 0))
    json.dump({"t": time.time(), "web": web, "usd": round(used(), 3), "results": results},
              open(os.path.join(tmp, "results.json"), "w", encoding="utf-8"), indent=1)
    np = sum(1 for r in results if r.get("pass"))
    print("REAL RESULT %d/%d pass, %.2f USD used (cap %.2f) - details (no member text): %s" % (
        np, len(results), used(), COST_CAP_USD, os.path.join(tmp, "results.json")))
    return 0 if np == len(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
