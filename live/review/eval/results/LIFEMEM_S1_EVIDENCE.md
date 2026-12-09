# Life memory S1 - retrieval evidence (2026-12-09)

Programme: Long-Term Relationship Continuity (roadmap S1 store + attention, S6 first slice).
Run: `python -X utf8 review/eval/lifemem_longitudinal.py` -> `lifemem_longitudinal_20261209_1439.json`, `lifemem_full_run.out`.
Synthetic people only, temp store, local bge-m3 embeddings. No paid model call.

## What is measured
One simulated person's life, 100 to 2,000 situations over 1 month to 3 years (35% significant, the rest small talk).
Afterwards they mention a subject again **in other words**, weeks or months later.

| column | meaning |
|---|---|
| new top5 | the right situation is among the 5 in Kino's attention (new memory) |
| meaning-only | ranking by meaning alone over the whole store (an upper reference for cued recall, with no time-driven recall) |
| old top5 | kino_human3 rules before 12-09 (12 threads, 30 days, resolved = deleted, top 5 by age) |
| model | the answering model alone, assumed to see the last ~2 days of chat |
| prosp | a development that came due in the last 10 days is in attention, with no cue at all |

## Results (40 cued probes per row)

| span | situations | lang | new top5 | meaning-only | old top5 | model | prosp new / old |
|---|---|---|---|---|---|---|---|
| 1 month | 100 | fr | 0.72 | 0.72 | 0.17 | 0.03 | 1.00 / 0.00 |
| 1 month | 100 | en | 0.59 | 0.59 | 0.17 | 0.03 | 1.00 / 0.00 |
| 6 months | 500 | fr | 0.47 | 0.57 | 0.07 | 0.05 | 1.00 / 0.00 |
| 6 months | 500 | en | 0.30 | 0.50 | 0.07 | 0.05 | 1.00 / 0.00 |
| 1 year | 1000 | fr | 0.38 | 0.47 | 0.03 | 0.00 | 1.00 / 0.00 |
| 1 year | 1000 | en | 0.40 | 0.47 | 0.03 | 0.00 | 0.33 / 0.00 |
| 3 years | 1000 | fr | 0.45 | 0.42 | 0.00 | 0.00 | - |
| 3 years | 1000 | en | 0.35 | 0.45 | 0.00 | 0.00 | - |
| 3 years | 2000 | fr | 0.30 | 0.30 | 0.03 | 0.00 | 1.00 / 0.50 |
| 3 years | 2000 | en | 0.28 | 0.35 | 0.03 | 0.00 | 0.00 / 0.50 |

Privacy isolation: 0 cross-person results. Settled matters in attention with an unrelated moment: 0.
Latency: 55-155 ms median per attention call (local embeddings, cache warm).

## Reading it plainly
- **New vs old:** 5 to 15 times more old situations come back when touched (0.28-0.72 vs 0.00-0.17).
  The old design had already dropped most of them (held 0.07-0.66).
- **New vs model alone:** the model only sees recent chat, so it recalls almost nothing older than 2 days.
- **Due follow-ups with no cue:** usually in attention (1.00 in 6 of 8 rows). Two misses (0.33, 0.00) at 1,000+ situations.
- **Cost of time-driven recall:** at 500+ situations the new memory is 0-20 points under meaning-only.
  One of the 5 places is kept for what is due; that is the price. The en rows pay more than the fr rows.
- **Hard ceiling:** cued recall falls with size even for meaning-only (0.72 -> 0.30). Many situations look alike
  (several relatives with health matters), and a cue of one short sentence is ambiguous. In real chats the reading
  has the whole recent conversation, so these are lower bounds for the cue part.

## Honest limits
- 40 probes a row: about +/-15 points. The prospective rows rest on 1-3 due items: anecdotal.
- The scoring was tuned on seeds 100-101 (1 month/100 and 6 months/500 rows). Seeds 102-104 (1 year and 3 years) were not used for tuning.
- Retrieval level only. Whether Kino uses a recalled situation well, and when, needs model-judged samples
  (S6 next slice, within the spend guard).
- Synthetic corpus: 20 archetypes, 8 small-talk kinds. Real lives are messier.

## Fixes found by this evaluation (before deploy)
1. A fixed similarity bar (0.40) sat under the typical unrelated similarity (~0.46): meaning was ignored. Now relative to the person's own store.
2. A development expected months ago kept a floor score forever and crowded attention. Now "how did it go" fades to 0 by 60 days past due.
3. Settled matters scored too low to come back when talked about. Now same meaning weight, no time terms.
4. Two routes into attention (moment and time): the best time item is never pushed out by the moment alone.

Status: deployed in **shadow** (commit 4c2a4f17). Situations are mirrored silently; replies do not change until the switch is on.
