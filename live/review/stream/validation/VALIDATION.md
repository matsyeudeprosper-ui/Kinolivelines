# Lead judgement - validation

Synthetic set: `leads_validation.json` (written by hand, 18 languages; no real person). Real discarded posts: aggregates only.

## Synthetic set (114 posts) - run 2026-12-19 10:46 UTC

| stage | precision | recall (real customers kept) | wrongly answered | missed |
|---|---|---|---|---|
| his model chain alone | 1.0 | 0.979 | 0 | 1 |

Local filters: no saved live model yet (the stream saves it after its next training).

Confusion (gold -> his class): confirmed -> confirmed_hot: 47; confirmed -> rejected: 1; noncommercial -> noncommercial: 34; noncommercial -> rejected: 2; rejected -> noncommercial: 2; rejected -> rejected: 16; uncertain -> noncommercial: 4; uncertain -> uncertain: 8

Real customers found, by language: ar 1/1, de 4/4, en 13/13, es 5/5, fr 5/5, hi 1/1, id 1/1, it 3/3, ja 3/3, ko 1/1, nl 1/1, pl 1/1, pt 3/4, ru 1/1, sw 1/1, tr 1/1, vi 1/1, zh 1/1

Wrongly answered, by kind: none

Missed, by reason: context: contact not welcome 1
