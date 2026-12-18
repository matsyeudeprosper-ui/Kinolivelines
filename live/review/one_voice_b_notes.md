# One voice B - the autonomous letter queue, long continuity, one Kino on every channel (2026-12-18)

Follows commit 26f96035 (one voice, many activities). Owner review, 6 points. No new brain, no new memory system, no
new store: everything below lives in `kino_mail.py`'s existing one-voice store (`kino_onevoice.json`) and reads the
memory Kino already has (jobs, mail copies, `kino_lifemem`, `kino_promises`, `kino_commit`, `kino_chatapp.elsewhere`).
Zero model calls added.

## 1. Who revisits a letter when its sitting is gone

`kino_mail.revisit_intents(now)` is called by the scheduler (`kino_missions.due()`, next to `reconcile_held`).

* A sitting that ends marks its unsent letters as nobody's (`person_release` -> `ended`). A crashed process leaves them
  stale (older than `INTENT_STALE_S`).
* Such a letter goes back to **the job it serves**. That's the letter's `mid`, or the sitting's own job. If that job is
  closed, it goes to an open job with this exact address; if none, a new job is made with `create()` (no model judge).
  The job gets a dated note (what the letter said, its id) and is woken.
* His next sitting on that job reads it with everything that happened since and decides. He can send it rewritten, fold
  it into another letter (`covers`), wait, or drop it (`drop`). **Never sent by itself**: an old letter is only an input to
  a fresh judgement.
* **Event-driven, no clock.** A letter is brought back again only after a sitting of its job has run since, without
  deciding. After 3 such returns (`REVISIT_MAX`), the owner's chat lists it too (`owner_letters()` next to
  `live_threads()`). Nothing important stays pending forever.
* Urgent first: letters to people waiting for an answer are revisited first.

## 2. Uncertain delivery, crashes, restarts

* A crash in the middle of a hand-over used to leave the letter marked "not sent" when it wasn't in the sent mail.
  **Changed:** a missing sent copy does not prove the letter never left, so it is now **uncertain**.
* An uncertain letter is never re-sent as is. The exact same letter is refused ("may already have reached them"). Every
  other sitting writing to that person is shown it ("may or may not have reached them"). It is brought back to his
  judgement: let it be, or write a short note saying he's not sure his last mail arrived.
* Proven with a **real process kill** during the hand-over (test 14): the letter is recorded as "sending", then becomes
  uncertain and goes back to its job. There is no duplicate, and the dead process's claim expires by itself.

## 3. New message during dispatch; urgent before routine

* If they write while his letter is being handed over, the send result carries `meanwhile` (their new mail), and the
  sitting is told at once ("sent - but while it was going out, they wrote: ...").
* Letters waiting for the same person queue by urgency, then by arrival. Urgent (2) means a fact, not a guess: their
  newest mail is newer than his newest, or the owner asked. An urgent letter never waits behind a routine one (test 17:
  sent in the order A, U, R).

## 4. Weeks, months, years (no new memory)

* `thread_with`: the last 8 mails in full, plus one dated line per older mail ("EARLIER (since ...)").
* `standing`: open jobs, plus **work done with them before, at any age** (date, title, how it ended - what was agreed
  still counts). For members, it adds the open matters of their life from `kino_lifemem` and his promises from
  `kino_promises`. Same privacy boundary as before: only the owner's jobs, this person's, or the calling sitting's.
* Test 18: 300 days of mail and a job closed 200 days ago. The "paid 30 EUR" agreement and the older subjects are
  still in the picture.

## 5. One Kino across channels

* `kino_chatapp.elsewhere(uid)` (Kino Chat, and everywhere it is already used) now also shows a letter he prepared for
  them by mail and did not send, so chat never contradicts or repeats a letter in the making.
* **Voice**: `_live_facts` (the call's fact sheet) now has their other channels (`elsewhere`), what he owes them
  (`owed_line`) and their life as his memory keeps it (`kino_lifemem.block`, with no cue, so no model call). This adds
  about 2 KB to a typical member's call. Before this, the voice saw none of the three.
* WhatsApp/Telegram already feed `elsewhere()` through `kino_clients`: a future WhatsApp channel joins the same picture
  by its key. Cross-channel stays by verified identity only: an exact address, an account, or a linked key.

## 6. Numbers

Synthetic suite `review/test_one_voice.py`: **42/42 PASS** (`one_voice_evidence.txt`). It uses temp stores, its own
locks, a fake mailbox and a fake job store, and sends nothing.

| what | result |
|---|---|
| 40 unrelated clients in parallel | 2.8 s vs 12 s serial |
| coordination overhead per letter | ~47 ms |
| 2000 relationships, 4000 mails on file, per letter | ~65 ms, 0.9 MB peak |
| scheduler sweep, 200 orphaned letters | 0.14 s, store 61 KB |
| model calls in the layer | 0 |

Production, read-only (`review/measure_one_voice_prod.py` -> `one_voice_prod_measure.txt`; it writes nothing, sends
nothing, prints no address). 216 correspondents, 719 mails:

| call | before this change | now |
|---|---|---|
| `_they_wait` (urgency) | 434 ms | 11 ms |
| `rel_version` (state version) | 546 ms | 40 ms |
| `standing` | ~1.5 s (with tracer) | 303 ms |
| `thread_with` | ~1.5 s (with tracer) | 311 ms |

The speed-up came from two caches. Each mail's date is now parsed once and kept on the cached copy. Each address
header is parsed once (`functools.lru_cache`), and a per-address index is rebuilt only when a mail folder changes.

**Not yet proven in production:** no coordinated letter to an outside person has gone out since 26f96035 was deployed
(the last outside mail went at 07:49 UTC, before the deploy). The real-traffic evidence starts with the next letters.

## 7. The 10-minute JUST_WROTE rule - review

* It has fired 0 times since it was added this morning. The case it was made for (two sittings answering one lead within
  a minute with two offers) is now caught earlier and better by the version check. A sitting cannot send without having
  read what the other one just sent.
* **Recommendation:** keep it until real coordinated letters have run. Then turn it from a refusal into a show-once
  judgement: the first try shows "you wrote to them N min ago: <that letter>", and a second try made after that reading
  goes through. `UNANSWERED_MAX` and the 2-unanswered gap stay as they are: those are anti-spam protections, not judgement.
* Loosening a sending gate needs the owner's explicit yes, so it has not been changed.

## Files

`live/robots/kino_mail.py`, `kino_missions.py` (one call in `due()`), `kino_work.py` (`meanwhile`), `kino_chatapp.py`
(`elsewhere`), `kino_one.py` (owner sees the letters), `live/owl_app_server.py` (voice fact sheet),
`live/review/test_one_voice.py`, `live/review/measure_one_voice_prod.py`, evidence `.txt` files, this note.
