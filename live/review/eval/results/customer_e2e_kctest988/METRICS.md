# Response times and costs - test account kctest988, chat kctest988_1796944031563

Written by customer_e2e_metrics.py at 2026-12-10 23:17:18 UTC, from the live app (chat, kino_stages.jsonl, brain_costs.jsonl).

## Reply times

first = his first message after the customer's line (or after the chat opened); all = his last message before the next line.

| # | customer line (start) | sent UTC | first (s) | last (s) | his messages |
|---|---|---|---|---|---|
| 0 | (chat opened) | 23:07:11 | 52.5 | 52.5 | 1 |
| 1 | Bonsoir. Ni l'un ni l'autre, je fais mes comptes.  | 23:09:12 | 50.0 | 50.0 | 1 |
| 2 | On peut se vouvoyer, si ça ne vous dérange pas. Ce | 23:10:47 | 28.0 | 28.0 | 1 |
| 3 | Ils ne se parlent pas, non. Mon neveu a monté le s | 23:11:58 | 91.0 | 276.0 | 5 |
| 4 | Attendez, avant d'aller dormir. Ça me coûte combie | 23:17:12 | - | - | 0 |

Replies: 4. First message: average 55.4 s, median 52.5 s, max 91.0 s.

## Where the seconds went (stage marks, seconds spent in each stage)

- 23:08:04 FIRST MEETING - Odile ju: facts+memory 5.5 | now+fresh 14.3 | model route 12.9 | context ready 3.1 | brain back 16.5
- 23:10:02 reply: start 1.1 | now+fresh 37.0 | context ready 1.1 | brain back 9.6 | after draft 0.5
- 23:11:16 reply: start 0.9 | now+fresh 7.6 | context ready 2.5 | brain back 15.6 | after draft 0.7
- 23:13:31 reply: start 3.6 | facts+memory 3.5 | now+fresh 26.0 | context ready 0.9 | brain back 55.7 | after draft 0.5 | shown 1.4
- 23:15:38 reply: start 0.9 | facts+memory 0.5 | now+fresh 4.2 | context ready 1.3 | brain back 38.2
- 23:16:35 reply: start 0.9 | now+fresh 1.5 | brain back 15.7

## Costs since the chat opened (USD)

| lane | calls | cash (paid per token) | plan (estimate, subscription) |
|---|---|---|---|
| talk | 19 | 0.000 | 0.893 |
| jobs | 1 | 0.000 | 0.002 |

Missions of this account: 1
- m8cc3f626 | open | paid False | eur 0.0 | rapprocher les deux fichiers et rendre une liste des écarts caisse/site | Préparer la list
