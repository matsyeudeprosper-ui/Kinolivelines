"""customer_e2e_transcript.py (2026-12-10) - writes the raw conversation of one test account exactly as the app stores it.

No summarising, no rewriting: every message of every role (ai / user / pay / sys / file / result), in order, its text
verbatim, its time (UTC and the app's local clock), and the raw JSON of the whole chat beside it.
    python customer_e2e_transcript.py --uid kctest998
"""
import io, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import customer_e2e as E

OUT = os.path.join(E.LIVE, "review", "eval", "results", sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "customer_e2e_20261210")
WHO = sys.argv[sys.argv.index("--who") + 1] if "--who" in sys.argv else "CAMILLE (customer)"


def main():
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    cid = E.st()["cid"]
    c = E.call("chat_get?id=" + cid)
    os.makedirs(OUT, exist_ok=True)
    json.dump(c, open(os.path.join(OUT, "transcript_raw.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    who = {"ai": "KINO", "user": WHO, "pay": "PAYMENT CARD", "sys": "SYSTEM LINE", "file": "FILE", "result": "RESULT"}
    L = ["# Raw conversation - test account %s, chat %s" % (E.UID, cid), "",
         "Written by customer_e2e_transcript.py straight from the app's chat_get (the same data the app shows).",
         "Texts are verbatim. Nothing removed or rewritten. Times: UTC, then the app's local clock (UTC-6) as shown in the bubbles.",
         "Fields other than the text (links, cards, flags) are shown under each message as raw JSON.", "",
         "Written at %s UTC. Chat status: %s. Messages: %d." % (time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()),
                                                                 c.get("status"), len(c.get("msgs") or [])), ""]
    prev = None
    for i, m in enumerate(c.get("msgs") or [], 1):
        t = float(m.get("t") or 0)
        gap = (" (+%.0f s)" % (t - prev)) if prev and m.get("role") != "user" else ""
        prev = t
        L.append("---")
        L.append("**%d. %s** - %s UTC / %s app%s" % (i, who.get(m.get("role"), str(m.get("role")).upper()),
                 time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(t)), time.strftime("%H:%M", time.gmtime(t - 6 * 3600)), gap))
        L.append("")
        if m.get("text"):
            L.append("\n".join("> " + x if x else ">" for x in str(m["text"]).split("\n")))
            L.append("")
        extra = {k: v for k, v in m.items() if k not in ("text", "t", "role")}
        if extra:
            L.append("```json\n" + json.dumps(extra, ensure_ascii=False, indent=1) + "\n```")
            L.append("")
    open(os.path.join(OUT, "TRANSCRIPT.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("messages", len(c.get("msgs") or []), "status", c.get("status"))


if __name__ == "__main__":
    main()
