# Live demand stream (Bluesky Jetstream) - benchmark before deployment, 2026-12-19

Machine: the production VPS (8 cores, ~38 % busy from Kino's other work during the tests, 16 GB RAM, ~5.5 GB free).
No new paid API: Jetstream is free and public; both models are free downloads run locally.
Aggregate numbers only. No post text from real people is kept in this repo.

## 1. The stream (probe_jetstream.py, 30 s; bench_stream.py, 5 and 12 min)

| measure | value |
|---|---|
| new posts received | 35-43 / s (~3.1-3.7 million / day) |
| of which replies | 42 % |
| new top-level posts (what can be a request) | 15-16 / s (~1.3 million / day) |
| median delay, post written -> received | 1.6 s |
| languages of top-level posts | en 59 %, ja 16-17 %, untagged 15 %, pt 3.7 %, ko 1.1-1.4 %, es 1.2 %, fr 0.7 %, de 0.4 %, nl, zh, th, tr, ar ... |
| reconnects needed in 17 min | 0 |

## 2. Why two stages

| model | speed on this VPS | verdict |
|---|---|---|
| multilingual-e5-small (int8 ONNX), 1 thread | 3 posts / s | too slow for 15 posts/s alone |
| multilingual-e5-small, 2-4 threads | 5 posts / s | too slow, and takes cores from conversations |
| potion-multilingual-128M (static, model2vec) | 2 167 posts / s | stage 1: every top-level post |

So the static model reads everything, and e5-small (1 thread, below-normal priority) re-reads only the best ~2 %.

## 3. The classifier

- First version (closeness to 18 written examples): ran fast, but its top picks were ordinary chat. Rejected.
- Final version: a small logistic classifier on each embedding. It learns:
  - from customer requests Kino's model writes once a day from his own catalogue (100 requests in ~17 languages, plus 60 lookalikes that are not customers; ~0.06 USD);
  - against a random sample of the ordinary stream;
  - from his own verdicts on the posts it sends him (a real request becomes a yes example, a seller or nothing becomes a no example).
- No keyword lists and no language filters.

## 4. Running it live with no forwarding (bench_stream.py, 12 min)

| measure | value |
|---|---|
| top-level posts scored | 15.2 / s (all of them, none dropped) |
| delay, post written -> scored | median 3.0 s, p95 9-10 s |
| CPU of the process (share of the whole machine) | median 1.1-3.1 %, max 10 % (while training) |
| memory (private) | ~1.0 GB |
| times it backed off because the machine was over 85 % busy | 34 in 12 min (it slows itself down; conversations go first) |
| stage 1 pass rate | 2 % (running quantile) |

## 5. Precision check: one real read by Kino (offline sample of 12 000 top-level posts, ~13 min of the stream)

- Trained on 4 000 posts, tested on the other 8 000.
- His cheap model (haiku) read the fine model's top 24 once: 0.0012 USD.
- Result of that read: 1 "would pay", 4 "asks for help", 3 "advice", 16 nothing; 6 were sellers.
  - The "would pay" post was a real commissioning request in a field outside his catalogue.
  - His second read (sonnet, buyer / feasibility / price) is the step that drops personal "help" posts.
- Real buyers are rare, around one in several thousand top-level posts. The local model only ranks. His own reads decide.

## 6. Settings chosen for deployment

| setting | value |
|---|---|
| a judgement round | every 300 s, up to 24 posts (one cheap read per round) |
| budget | at most 70 % of his demand share (demand_usd_day), spread over the day; when full, candidates wait (max 3 h) |
| hourly quota | counted as customer search ("hunt" class), so it gives way to people's work |
| duplicates | one ledger with the search hunt (same url = same lead, one contact) and one cross-process lock per round |
| contact | unchanged gates (kino_income / agenda / friends); the stream adds no new way to write to anyone |
| recovery | 4 servers, backoff 1-120 s, resumes from its cursor (up to 1 h back); the app supervisor restarts it after a crash |
| switch | robots/workers/jetstream.on (off: remove it, or robots/JETSTREAM_OFF.flag pauses it) |

Live observation results: see OBSERVATION_*.md (output of jetstream_report.py).
