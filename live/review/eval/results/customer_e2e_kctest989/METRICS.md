# Response times and costs - test account kctest989, chat kctest989_1796935699167

Written by customer_e2e_metrics.py at 2026-12-10 20:51:45 UTC, from the live app (chat, kino_stages.jsonl, brain_costs.jsonl).

## Reply times

first = his first message after the customer's line (or after the chat opened); all = his last message before the next line.

| # | customer line (start) | sent UTC | first (s) | last (s) | his messages |
|---|---|---|---|---|---|
| 0 | (chat opened) | 20:48:19 | 35.9 | 35.9 | 1 |
| 1 | Salut ! Bah un pote m'a dit que tu étais sympa et  | 20:50:33 | 17.0 | 17.0 | 1 |
| 2 | Haha c'est Nantes, la pluie est fournie avec. J'ai | 20:51:23 | 18.0 | 18.0 | 1 |

Replies: 3. First message: average 23.6 s, median 18.0 s, max 35.9 s.

## Where the seconds went (stage marks, seconds spent in each stage)

- 20:48:56 FIRST MEETING - Théo jus: facts+memory 13.6 | now+fresh 4.1 | context ready 3.3 | brain back 15.1
- 20:50:50 reply: start 1.0 | now+fresh 5.9 | context ready 1.5 | brain back 8.5
- 20:51:41 reply: start 1.0 | now+fresh 6.0 | context ready 3.6 | brain back 6.9

## Costs since the chat opened (USD)

| lane | calls | cash (paid per token) | plan (estimate, subscription) |
|---|---|---|---|
| talk | 7 | 0.000 | 0.139 |
| jobs | 0 | 0.000 | 0.000 |

Missions of this account: 0
