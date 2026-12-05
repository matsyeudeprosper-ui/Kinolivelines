# Kino worker split — shared state audit and plan (started 2026-12-05)

Owner direction (12-04, go given 12-05): one Kino, one identity, one continuous mind, shared memory, several independent
workers — **Conversation** (chat, voice, streaming), **Cognition** (inner life, reflection, memory prep), **Operations**
(research, missions, outreach), **Trading** (time-critical, never blocked).

## What we have today

- One Python process (`owl_app_server.py`) runs everything as threads: replies, inner-life loops, missions, outreach.
- Kino's memory is ~145 json files in `live/robots/` (scan: `live/review/shared_state_scan.txt`).
- 95 engine modules guard their file with `threading.Lock` — this is safe **only inside one process**.
- 16 engine modules write json with **no lock at all** (already racy between threads).
- 56 files are touched by more than one module (top: `brain_costs.jsonl` 11 modules, `persons.json` 6, `meta.json` 5).

**The risk:** once workers are separate processes, two of them can read the same file, both change it, and the second
write erases the first — Kino silently loses a memory. This has to be solved before any split.

## Decision

- **Foundation (DONE 12-05):** `robots/kino_state.py` — `update(path, fn)` = read → change → write in one step that holds
  across threads AND processes (OS file lock + atomic swap); `read()` never sees half a file; `append_line()` for logs.
  Test `live/review/kino_state_test.py`: 4 processes × 4 threads × 200 updates + a constant reader → 3200/3200 kept,
  0 bad reads (PASS).
- **Why not SQLite now:** every engine would need its data model rewritten at once. The file-lock layer lets each engine
  move with a small change to its `_save` and keeps the files readable as today. SQLite WAL stays the option for the
  hot, high-write stores (brain_costs, chats) if the measured lock waits get too long.

## Migration order (each step: change, regress, concurrency test, restart, watch)

1. **Engines with no lock** (16): move their writes to `kino_state.update`.
2. **Hot shared files:** `persons.json`, `kino_inner.json`, `kino_rumination.json`, `kino_identity.json`, `kino_social.json`,
   `kino_ways.json`, `kino_trust.json`, `kino_work.json`, chats/*.json (`_chat_mut`), `brain_costs.jsonl` (append_line).
3. **All other engines** with `with _LK: d = _load(); ...; _save(d)` → `kino_state.update`.
4. **Split, one worker at a time,** behind a flag with a rollback:
   - a. **Cognition worker** — a separate process runs the inner-life loops (psyche, rumination, beliefs, witness, dream,
     meditate, debate after-exchange). The app stops starting those threads.
   - b. **Operations worker** — missions, research, outreach, hunt.
   - c. **Trading worker** — already separate bots; it gets its own brain budget lane.
   - d. **Conversation** stays in the app: replies, streaming, the page.
5. **Brain capacity lanes:** each worker gets its own share of the Claude plan; conversations keep a reserve that the
   background can never use up.

## Status log

- 12-05: audit scan + `kino_state` foundation + concurrency test (PASS).
