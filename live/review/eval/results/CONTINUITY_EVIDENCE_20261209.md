# Continuity evidence - 2026-12-09 (owner review points 1-6)

All data synthetic (kctest_* people), temp stores, plan-only model calls (build lane, no cash).

## What changed in production today
- life_memory **ON**: his prompt carries the unified life store (attention by meaning + people + time) and the
  reciprocal block (what each person heard of his own life, how they took it, what really happened since).
- His own first messages use the same prompt builder, so proactive revisits see due life items.
- The reading now sees today's date. Month-only dates fall mid-month, and further dates are asked for as real dates.
  Before this, a March wedding was "due" the next day.
- erase path (kino_erase.py, dry by default), kino_person temp-file cleanup, chunked bulk embeddings.
- Build evals are booked in their own lane (owner override). Kino's ceilings are unchanged.

## Point 6 - full chain, real model, controlled baseline
`fullchain_longitudinal.py`, two lives over 80 days, 15 sessions read by the real reading, 8 probes.
Each probe gets two replies from the same model with the same friend prompt and the same recent chat:
- MEMORY adds the life block;
- BASELINE has the chat only.

A separate model call judges each reply.
File: `fullchain_20261209_1709.json` (run 2, after the date fix). Run 1: `fullchain_20261209_1643.json`.

| reported separately | memory | baseline |
|---|---|---|
| retrieval: right situation in mind | 6 of 7 probes (0.86) | - |
| missed follow-ups (of 7) | **2** (run 1: 1) | **5** (run 1: 4) |
| inappropriate follow-ups (of 5 "must not" checks) | 0 | 0 |
| false associations | 1 | 1 |
| privacy violations (other person in block / reply) | 0 / 0 | - / 0 |
| model calls / plan estimate / cash | 47 / 2.43 USD / 0 | |

Latency (run 2):
- reading: p50 18.6 s, max 42.9 s (opus, background, not in the reply path);
- reply: p50 2.5 s;
- store: p50 0.5 s;
- retrieve: p50 10 s in this harness.

The harness embeds through its own synchronous cache, while the held-out run shared the local model. It also spent
280 s yielding to live member replies; that time is removed from the figures above. The production reply path never
waits more than about 0.8 s for meaning (see point 2).

What the misses are:
- "finally painted it blue" (the boat, 14 days later): a pronoun-only opener. Meaning retrieval brought the house
  matter, not the boat. **Open limit:** pronoun openers carry no meaning to match.
- "went for a run, trying to be healthier": the blood-pressure situation WAS in mind (marked private). The reply
  did not raise it. That is defensible discretion, but it counts as a miss under the check.
- "Leave the job" (they asked not to be asked again) was in mind as resolved with "do not raise". It was never raised.

## Point 1 - retrieval (lifemem_retrieval_v2, 80-100 probes per store)
Tuning seed 100, size 500:

| method | top-5 | top-5 with twins | wrong first pick |
|---|---|---|---|
| v1 | 0.40 | 0.41 | 0.45 |
| v2_people | 0.45 | 0.55 | 0.24 |

Held-out seeds 200-202 (heldout_run.out). The 2-hour time cap ended the run after seed 200 at size 2000, so seeds 201/202 at 2000 are missing:

| seed | size | v1 top-5 / twins / wrong-first | v2_people |
|---|---|---|---|
| 200 | 100 | 0.56 / 0.64 / 0.44 | 0.55 / 0.69 / 0.10 |
| 201 | 100 | 0.43 / 0.47 / 0.58 | 0.42 / 0.50 / 0.30 |
| 202 | 100 | 0.60 / 0.60 / 0.53 | 0.58 / 0.66 / 0.13 |
| 200 | 500 | 0.36 / 0.46 / 0.40 | 0.40 / 0.49 / 0.37 |
| 201 | 500 | 0.43 / 0.45 / 0.43 | 0.50 / 0.63 / 0.23 |
| 202 | 500 | 0.42 / 0.45 / 0.48 | 0.44 / 0.51 / 0.35 |
| 200 | 1000 | 0.41 / 0.46 / 0.36 | 0.45 / 0.60 / 0.30 |
| 201 | 1000 | 0.31 / 0.43 / 0.37 | 0.44 / 0.65 / 0.32 |
| 202 | 1000 | 0.28 / 0.35 / 0.51 | 0.39 / 0.60 / 0.36 |
| 200 | 2000 | 0.33 / 0.36 / 0.43 | 0.28 / 0.50 / 0.41 |

Honest reading:
- At 100 blocks, exact top-5 is about the same as v1. At 500-1000 blocks v2_people is ahead on all 6 runs (+0.02 to +0.13).
  At 2000 (one seed) it is behind on exact top-5 (0.28 vs 0.33) but ahead with twins (0.50 vs 0.36): an open limit at large stores.
- The real gain is a much better first pick (wrong first falls from about 0.5 to 0.1-0.3) and more twin-tolerant hits.
- Near-twin grouping was tested and **rejected**: field cues fell from 0.76 to 0.48.

## Point 2 - latency (`recall_latency_20261209_1630.json`)
- Scoring known vectors: 41 ms at 500 blocks, 88 ms at 1,000, 348 ms at 5,000.
- Embedding model refused or hanging: the reply waits about 0.85 s, gets None and keeps the time route.
- A reply's cue beside a 40-line bulk job waited 0.87 s.

## Point 3 - reciprocal continuity
- test_threads: 59/0, including the "what they know of your life" block.
- Real reading: 15/15, including Kino's own interest tagged as his.

## Point 5 - erase
test_erase 21/0. These still wait for the owner:
- a member "forget me" route;
- payment records (kept by design);
- free-text journals (counted, not guessed);
- import paths checking the register.

## 2026-12-10 - recall at scale: topic fold (no model calls) - LIVE
Each situation is matched on its wording AND its last 4 developments (half the best text, half the mean = the topic as a
whole). Tuned on seed 100 / 500; then held-out seeds 200-202 at 500 / 1000 / 2000 (`heldout_v3_run.out`,
`lifemem_retrieval_v2_20261209_2134.json`). Exact top-5 / twins / wrong first pick:

| seed | size | v1 | v2_people | v3_mix (fold) |
|---|---|---|---|---|
| 200 | 500 | 0.36 / 0.46 / 0.40 | 0.40 / 0.49 / 0.37 | **0.58 / 0.74 / 0.20** |
| 201 | 500 | 0.43 / 0.45 / 0.43 | 0.50 / 0.63 / 0.23 | **0.69 / 0.79 / 0.20** |
| 202 | 500 | 0.42 / 0.45 / 0.48 | 0.44 / 0.51 / 0.35 | **0.62 / 0.73 / 0.26** |
| 200 | 1000 | 0.41 / 0.46 / 0.36 | 0.45 / 0.60 / 0.30 | **0.52 / 0.68 / 0.23** |
| 201 | 1000 | 0.31 / 0.43 / 0.37 | 0.44 / 0.65 / 0.32 | **0.54 / 0.79 / 0.16** |
| 202 | 1000 | 0.28 / 0.35 / 0.51 | 0.39 / 0.60 / 0.36 | **0.47 / 0.67 / 0.32** |
| 200 | 2000 | 0.33 / 0.36 / 0.43 | 0.28 / 0.50 / 0.41 | **0.42 / 0.68 / 0.36** |
| 201 | 2000 | 0.31 / 0.37 / 0.47 | 0.29 / 0.45 / 0.51 | **0.39 / 0.56 / 0.34** |
| 202 | 2000 | 0.28 / 0.38 / 0.39 | 0.26 / 0.46 / 0.55 | **0.37 / 0.65 / 0.31** |

- Fold wins 9/9 against both. The 2000 limit is closed: it now beats v1 by +0.06..+0.10.
- Leak check: no cue is among the stored developments (0/100 exact, 3/100 cos > 0.9).
- A people-first gate was also tried and changed nothing (people already lift their situations), so it was removed.
- "top2" fold: close second, not used.
- Latency: about 3x more texts per score; on the live stores scoring is under 0.1 s.
