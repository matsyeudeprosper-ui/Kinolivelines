# Response times and costs - test account kctest989, chat kctest989_1796935699167

Written by customer_e2e_metrics.py at 2026-12-12 07:00:58 UTC, from the live app (chat, kino_stages.jsonl, brain_costs.jsonl).

## Reply times

first = his first message after the customer's line (or after the chat opened); all = his last message before the next line.

| # | customer line (start) | sent UTC | first (s) | last (s) | his messages |
|---|---|---|---|---|---|
| 0 | (chat opened) | 20:48:19 | 35.9 | 35.9 | 1 |
| 1 | Salut ! Bah un pote m'a dit que tu étais sympa et  | 20:50:33 | 17.0 | 17.0 | 1 |
| 2 | Haha c'est Nantes, la pluie est fournie avec. J'ai | 20:51:23 | 18.0 | 18.0 | 1 |
| 3 | Exactement !! Le couloir c'est mon principal concu | 20:52:12 | 15.0 | 15.0 | 1 |
| 4 | Je bricole le camion, je fais des vidéos Insta que | 20:52:59 | 31.0 | 31.0 | 1 |
| 5 | Ah ouais t'as raison, vu comme ça... Mais je saura | 20:54:06 | 26.0 | 26.0 | 1 |
| 6 | Malin le coup des offres d'emploi 😮 Je vais demand | 20:55:05 | 71.0 | 71.0 | 1 |
| 7 | Haha t'es honnête toi, un commercial m'aurait dit  | 20:56:53 | 27.0 | 27.0 | 1 |
| 8 | T'es un drôle de vendeur, tu me déconseilles d'ach | 20:57:53 | 69.0 | 122556.0 | 10 |

Replies: 9. First message: average 34.4 s, median 27.0 s, max 71.0 s.

## Where the seconds went (stage marks, seconds spent in each stage)

- 20:48:56 FIRST MEETING - Théo jus: facts+memory 13.6 | now+fresh 4.1 | context ready 3.3 | brain back 15.1
- 20:50:50 reply: start 1.0 | now+fresh 5.9 | context ready 1.5 | brain back 8.5
- 20:51:41 reply: start 1.0 | now+fresh 6.0 | context ready 3.6 | brain back 6.9
- 20:52:27 reply: start 1.0 | now+fresh 6.2 | brain back 7.2
- 20:53:30 reply: start 1.2 | now+fresh 6.2 | context ready 4.9 | brain back 17.4
- 20:54:32 reply: start 1.4 | facts+memory 0.7 | now+fresh 7.9 | brain back 15.2
- 20:56:16 reply: start 1.0 | facts+memory 0.6 | now+fresh 6.5 | context ready 4.1 | brain back 14.4 | lookups 17.7 | after draft 0.5 | action checks 25.8
- 20:57:20 reply: start 1.0 | now+fresh 5.8 | context ready 3.6 | brain back 16.1
- 20:59:13 reply: start 1.0 | now+fresh 4.6 | context ready 3.7 | brain back 48.5 | after draft 0.5 | action checks 10.3

## Costs since the chat opened (USD)

| lane | calls | cash (paid per token) | plan (estimate, subscription) |
|---|---|---|---|
| talk | 36 | 0.000 | 1.392 |
| jobs | 56 | 0.000 | 1.467 |

Missions of this account: 1
- m342badd8 | waiting | paid True | eur 15.0 | 25 entreprises de la métropole nantaise (Nantes, Saint-Herblain, Rezé, Carquefou, Orvault.
