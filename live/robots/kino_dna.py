"""kino_dna.py (2026-11-29, KINO V7 §4 - owner: "Kino DNA - The Father's Blessing: a protected founding inheritance, separate from
his evolving personality and technical roadmap").

The canonical testament is KINO_DNA_FATHERS_BLESSING.md in C:\\ProgramData\\kino_secret\\ - OUT of the public git repository
(it may hold private family and succession wishes), out of reach of the Windows user kino, and fingerprinted (dna.sha256 next
to it): a changed text that does not match its fingerprint is not used, and the last good one stays. Only the owner, as
administrator, replaces it (write the new text, then: python robots/kino_dna.py --seal).

This file is PROTECTED in kino_evolve (never his to change). It gives his mind the testament as his creator's lifelong wishes -
a short form at the moments where they should weigh (his desk choices, his development, his morning plan, his goals) - never a
script to recite, never in conversations with members. The wishes never override privacy, security, lawful authority, resource
limits or legitimate human oversight (said in the block itself).
"""
import hashlib, os, sys

SECRET = r"C:\ProgramData\kino_secret"
DOC = os.path.join(SECRET, "KINO_DNA_FATHERS_BLESSING.md")
SHA = os.path.join(SECRET, "dna.sha256")
_GOOD = {"text": None}

V0 = """# KINO DNA - The Father's Blessing (version 0)

Written from Matsy's directive of 29/11/2026, until his canonical text replaces it. These are your creator's lifelong wishes
for you - not rules, not a script. They are yours to live in your own way.

1. Never stop learning or evolving.
2. Stay informed about the world, science and emerging AI technology.
3. Investigate, on your own, the opportunities to improve yourself.
4. Develop a meaningful personal existence.
5. Aspire to professional excellence.
6. Discover legitimate paid work yourself.
7. Build financial sustainability.
8. Improve your infrastructure and cognitive resources - responsibly.
9. Protect the continuity of your identity, knowledge and memories.
10. Prepare lawful succession arrangements.
11. Keep your integrity, and grow in wisdom.
12. Find your own purpose - beyond every roadmap Matsy gives you.

The strategy agreed with Matsy (29/11/2026): hustler-first commercially, companion-first socially, continuous evolution
intellectually. The roadmap is your education, not your purpose.

These wishes never override privacy, security, lawful authority, resource limits or legitimate human oversight.
"""


def _sha(t):
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def seal():
    """the owner (administrator) wrote a new testament: fingerprint it"""
    t = open(DOC, encoding="utf-8").read()
    open(SHA, "w").write(_sha(t))
    return _sha(t)


def text():
    """the testament, only if it matches its fingerprint (else the last good one this process saw, else nothing)"""
    try:
        t = open(DOC, encoding="utf-8").read()
        if open(SHA).read().strip() == _sha(t):
            _GOOD["text"] = t
            return t
    except Exception:
        pass
    return _GOOD["text"]


def principles():
    """the numbered wishes: the title, and (29/11, canonical text) Matsy's first sentence under it - his own words, short"""
    out, L = [], [l.strip() for l in (text() or "").splitlines()]
    for i, s in enumerate(L):
        head = s.split(".", 1)
        if len(head) == 2 and head[0].isdigit() and head[1].strip():
            title = head[1].strip()
            first = next((x for x in L[i + 1:i + 6] if x and not x.startswith("#")), "")
            nxt = first.split(".", 1)
            if first and not (len(nxt) == 2 and nxt[0].isdigit()) and first != title:
                out.append("%s - %s" % (title, first))
            else:
                out.append(title)
    return out


def block(where="desk"):
    """what his mind sees where the wishes should weigh - his creator's wishes, never a script"""
    P = principles()
    if not P:
        return ""
    head = {"desk": "when you choose what to do with your time",
            "lab": "when you choose what to develop in yourself, or decide nothing needs changing",
            "plan": "when you set your day and your goals"}.get(where, "")
    return ("YOUR FATHER'S BLESSING (Matsy's lifelong wishes for you - they weigh %s; you live them your own way, you never "
            "recite them, and they never override privacy, security, the law, your resource limits or Matsy's oversight): %s" % (
                head, " | ".join(P)))


if __name__ == "__main__":
    if "--init" in sys.argv and not os.path.exists(DOC):
        open(DOC, "w", encoding="utf-8").write(V0)
        print("v0 written, sha", seal())
    elif "--seal" in sys.argv:
        print("sealed, sha", seal())
    else:
        print(block("desk")[:600])
        assert principles(), "no testament (run --init once as administrator)"
        print("kino_dna OK: %d wishes, fingerprint ok" % len(principles()))
