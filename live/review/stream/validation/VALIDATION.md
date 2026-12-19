# Lead judgement - validation

Synthetic set: `leads_validation.json` (written by hand, 18 languages; no real person). Real discarded posts: aggregates only.

## Synthetic set (114 posts) - run 2026-12-19 11:01 UTC

| stage | precision | recall (real customers kept) | wrongly answered | missed |
|---|---|---|---|---|
| his model chain alone | 1.0 | 0.979 | 0 | 1 |
| local filters alone (pass both stages) | 0.49 | 1.0 | 50 | 0 |
| full chain (filters, then model) | 1.0 | 0.979 | 0 | 1 |

Local filters (live weights saved 2026-12-19 10:57 UTC, stage-1 threshold 0.329, stage-2 min 0.25) let through: confirmed 48/48, uncertain 8/12, noncommercial 27/36, rejected 15/18

Confusion (gold -> his class): confirmed -> confirmed_hot: 47; confirmed -> uncertain: 1; noncommercial -> noncommercial: 34; noncommercial -> rejected: 2; rejected -> rejected: 18; uncertain -> noncommercial: 4; uncertain -> uncertain: 8

Real customers found, by language: ar 1/1, de 4/4, en 13/13, es 5/5, fr 5/5, hi 1/1, id 1/1, it 3/3, ja 3/3, ko 1/1, nl 1/1, pl 1/1, pt 3/4, ru 1/1, sw 1/1, tr 1/1, vi 1/1, zh 1/1

Wrongly answered, by kind: none

Missed, by reason: context unclear 1

## Real posts the local filters threw away - run 2026-12-19 10:57 UTC

57 sampled (of 57 kept locally) through his full judgement:

- stage1_drop: 29 read -> noncommercial 26, rejected 3 (0 confirmed: true miss rate < 10.3% at 95%)
- stage2_drop: 28 read -> noncommercial 25, rejected 3 (0 confirmed: true miss rate < 10.7% at 95%)
