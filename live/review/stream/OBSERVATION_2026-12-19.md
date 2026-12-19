# Live stream observation - 2026-12-19 (first night)

Window: about 03:31 to 06:07 Paris time (02:31 to 05:07 UTC). The stream started at 03:31.
The stage-2 fix started at 04:08, and his first stream round ran at 04:23.
Source: `python review/stream/jetstream_report.py 4`. Only aggregate numbers are shown; no post texts.

## Volume and cost

| | count |
|---|---|
| posts received (all new Bluesky posts) | 308,703 |
| new top-level posts (not replies) | 141,238 |
| scored by the local model | 141,228 |
| passed stage 1 (static multilingual, top ~2%) | 3,372 |
| passed stage 2 (e5 multilingual) | 1,888 |
| dropped (queue full) | 0 |
| expired before his turn (3 h) | 0 |
| sent to his judgement | 431 |
| his cheap read: new | 420 |
| maybe a request | 44 |
| qualified by his careful read | 2 |
| on his agenda / contacted | 0 |

- **Reach:** 0.305% of top-level posts reach his judgement.
- **Model cost of reading stream posts:** 0.124 USD in about 1.7 h of forwarding, roughly 0.006 USD per 24-post round. That paces to about 1.8 USD a day, inside the demand lane's cap (3 USD/day × 0.7).
- **Local scoring cost:** CPU median 1.2% of the machine (max 13.4%), memory max 1.08 GB. The machine median was 30.7% over the same window.
- **Latency:** a post is scored 3.6 s after it is written (median; p95 9.6 s). It reaches his judgement 212 s after it is written (median; p95 364 s). Most of that wait is the 5-minute forwarding beat, which batches posts to save model calls.
- **Recovery:** 15 reconnects on its own across 4 Jetstream servers ("no close frame" drops), each resumed from its cursor within about 3 s. No gap, no crash.

## Languages

- **Top-level posts:** en 52.8%, ja 20.1%, unknown 18.8%, pt 2.4%, ko 1.6%, es 1.0%, fr 0.6%, de 0.6%, others below.
- **Sent to his judgement:** en 293, unknown 85, ja 20, pt 13, ko 7, es 4, ar 2, ru 2, id 1, fr 1, de 1, cs 1.

## Stream vs periodic search (same window)

| | rounds | posts read | fresh+new | maybe | qualified | agenda |
|---|---|---|---|---|---|---|
| search | 15 | 5,739 | 64 | 6 | 0 | 0 |
| stream | 18 | 431 | 420 | 44 | 2 | 0 |

- The search reads many posts, but almost all are old or already seen. The stream's posts are minutes old and new.
- With fewer model reads, the stream gave him about 7× more "maybe a request" posts than the search did.
- One url = one lead whichever way it came: the stream and the search share one `seen` ledger, so a post is contacted at most once.
- Search rounds refused by the hourly quota: 3, all before the call-class fix (02:14-02:45 Paris time). None since then.

## The two "qualified" posts (described, not quoted)

1. **A locksmith's own account** posted a "customer request" as advertising. His careful read missed that it was a seller.
2. **A person asking for donations** to pay a lawyer. His read noted that they had no budget, but still marked it qualified.

Both needed a physical or licensed provider, so both went to `lead_owner` (owner needed). Nobody was contacted. The existing gates held.

**Finding:** his careful read is too generous with "qualified". Sellers and people who cannot pay should not pass. This is his judgement, not the stream. His stream verdicts now teach the local classifier (a seller counts as a "no" example), so the stream should send fewer of these over time. The qualification wording itself has not been changed.

## Things changed during the night

- **Stage 2 trained too late.** It waited for the 30-minute retrain timer, so nothing reached him for the first 50 minutes. It now trains as soon as 300 background samples exist. The stream reloaded itself at 04:08 Paris time.
- **Report.** The report now prints the reach share only (the rate line divided by the wrong time span).

## Next

- Keep it running. Watch whether learning from his verdicts lowers the seller and no-budget share.
- Watch the first real lead that reaches his agenda.
