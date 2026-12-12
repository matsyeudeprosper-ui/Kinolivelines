# Response times and costs - test account kctest988, chat kctest988_1796944031563

Written by customer_e2e_metrics.py at 2026-12-12 07:26:02 UTC, from the live app (chat, kino_stages.jsonl, brain_costs.jsonl).

## Reply times

first = his first message after the customer's line (or after the chat opened); all = his last message before the next line.

| # | customer line (start) | sent UTC | first (s) | last (s) | his messages |
|---|---|---|---|---|---|
| 0 | (chat opened) | 23:07:11 | 52.5 | 52.5 | 1 |
| 1 | Bonsoir. Ni l'un ni l'autre, je fais mes comptes.  | 23:09:12 | 50.0 | 50.0 | 1 |
| 2 | On peut se vouvoyer, si ça ne vous dérange pas. Ce | 23:10:47 | 28.0 | 28.0 | 1 |
| 3 | Ils ne se parlent pas, non. Mon neveu a monté le s | 23:11:58 | 91.0 | 276.0 | 5 |
| 4 | Attendez, avant d'aller dormir. Ça me coûte combie | 23:17:12 | 85.0 | 85.0 | 1 |
| 5 | Vendredi après-midi, c'est le pire moment, j'aurai | 23:20:06 | 76.0 | 244.0 | 6 |
| 6 | Merci pour la liste, c'est déjà plus clair que ce  | 23:30:45 | 74.0 | 74.0 | 1 |
| 7 | Bon. Avant de payer, dites-moi exactement ce que j | 23:32:31 | 43.0 | 33743.0 | 8 |
| 8 | Deux tas différents, une petite et une grande épon | 08:55:33 | 28.0 | 80971.0 | 10 |

Replies: 9. First message: average 58.6 s, median 52.5 s, max 91.0 s.

## Where the seconds went (stage marks, seconds spent in each stage)

- 23:08:04 FIRST MEETING - Odile ju: facts+memory 5.5 | now+fresh 14.3 | model route 12.9 | context ready 3.1 | brain back 16.5
- 23:10:02 reply: start 1.1 | now+fresh 37.0 | context ready 1.1 | brain back 9.6 | after draft 0.5
- 23:11:16 reply: start 0.9 | now+fresh 7.6 | context ready 2.5 | brain back 15.6 | after draft 0.7
- 23:13:31 reply: start 3.6 | facts+memory 3.5 | now+fresh 26.0 | context ready 0.9 | brain back 55.7 | after draft 0.5 | shown 1.4
- 23:15:38 reply: start 0.9 | facts+memory 0.5 | now+fresh 4.2 | context ready 1.3 | brain back 38.2
- 23:16:35 reply: start 0.9 | now+fresh 1.5 | brain back 15.7
- 23:18:38 reply: start 0.9 | now+fresh 10.6 | context ready 12.9 | brain back 15.9 | action checks 44.2
- 23:18:49 reply: start 65.1 | facts+memory 1.9 | now+fresh 7.1 | brain back 22.1
- 23:21:38 reply: start 27.3 | now+fresh 7.8 | context ready 3.8 | brain back 20.0 | action checks 15.9 | shown 4.0
- 23:32:00 reply: start 0.9 | facts+memory 40.7 | now+fresh 4.0 | context ready 3.2 | brain back 23.8 | after draft 0.6 | introspect 0.9 | shown 0.6
- 23:33:14 reply: start 1.1 | now+fresh 7.6 | brain back 32.7 | after draft 1.1
- 08:52:43 reply: start 0.5 | now+fresh 4.0 | model route 6.6 | context ready 36.1 | brain back 32.9
- 08:53:39 reply: start 0.7 | now+fresh 3.0 | brain back 10.9
- 08:54:55 reply: now+fresh 2.4 | brain back 33.3 | intent 1.0 | action checks 12.6
- 08:56:03 reply: start 1.1 | now+fresh 7.4 | context ready 3.2 | brain back 16.5

## Costs since the chat opened (USD)

| lane | calls | cash (paid per token) | plan (estimate, subscription) |
|---|---|---|---|
| talk | 59 | 0.000 | 3.623 |
| jobs | 52 | 0.000 | 1.460 |

Missions of this account: 4
- m8cc3f626 | done | paid False | eur 0.0 | rapprocher les deux fichiers et rendre une liste des écarts caisse/site | Préparer la list
- m9dd6671b | done | paid False | eur 0.0 | Mettre à part les fiches « copie » en brouillon de la liste
- m10f3f3a2 | done | paid False | eur 0.0 | envoyer la liste des écarts d'inventaire, sans prix | envoyer la liste des écarts de stock
- m9029c385 | waiting | paid True | eur 9.0 | détailler les clics d'import Shopify avec le fichier | Tableau du stock valorisé au prix d
