"""kino_quarantine.py (2026-12-08, owner: "quarantine historical records whose ownership cannot be reliably established").

A record put here is OUT of everything Kino reads (robots/quarantine/ is read by no engine) and is not destroyed: the
owner can look and decide. Every move is written in manifest.jsonl (when, from where, why) - never the content itself.

  chat(cid, why)            a conversation file (and its log)
  key(store, key, why)      one top-level entry of a json store
  rows(store, lst, pred, why)   the rows of a list in a store for which pred(row) is true -> how many
"""
import json, os, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROB = os.path.join(os.path.dirname(HERE), "robots")
Q = os.path.join(ROB, "quarantine")
sys.path.insert(0, ROB)


def _note(kind, where, why, n=1):
    os.makedirs(Q, exist_ok=True)
    with open(os.path.join(Q, "manifest.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"t": int(time.time()), "kind": kind, "from": where, "n": n, "why": why}, ensure_ascii=False) + "\n")


def _keep(name, obj):
    os.makedirs(os.path.join(Q, "records"), exist_ok=True)
    with open(os.path.join(Q, "records", name + ".jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"t": int(time.time()), "rec": obj}, ensure_ascii=False) + "\n")


def chat(cid, why):
    n = 0
    for ext in (".json", ".log"):
        p = os.path.join(ROB, "chats", cid + ext)
        if os.path.exists(p):
            os.makedirs(os.path.join(Q, "chats"), exist_ok=True)
            shutil.move(p, os.path.join(Q, "chats", cid + ext))
            n += 1
    if n:
        _note("chat", "chats/" + cid, why, n)
    return n


def key(store, k, why):
    import kino_state as KS
    p, got = os.path.join(ROB, store), []
    if not os.path.exists(p):
        return 0

    def f(d):
        if isinstance(d, dict) and k in d:
            got.append(d.pop(k))
    KS.update(p, f)
    if got:
        _keep(store.replace(".json", ""), {"key": k, "value": got[0]})
        _note("key", "%s/%s" % (store, k), why)
    return len(got)


def rows(store, lst, pred, why):
    import kino_state as KS
    p, got = os.path.join(ROB, store), []
    if not os.path.exists(p):
        return 0

    def f(d):
        L = d.get(lst) if isinstance(d, dict) else None
        if isinstance(L, list):
            keep = []
            for x in L:
                (got if pred(x) else keep).append(x)
            d[lst] = keep
    KS.update(p, f)
    for x in got:
        _keep(store.replace(".json", ""), {"list": lst, "value": x})
    if got:
        _note("rows", "%s/%s" % (store, lst), why, len(got))
    return len(got)
