# Simulated email client - live transcript (2026-12-18)

Owner request: a simulated real conversation by email with a Kiwi-Web-Design-type client, to see how Kino handles it.

**Set-up.** The client is fictional: Aroha Bennett, Brackenridge Web Care, a 3-person WordPress/Shopify care-plan studio in
Christchurch (site served by the local sandbox, `fixtures/web/brackenridge-web`). Claude plays the client and writes only her
emails. Her mails enter through Kino's real mailbox path (`mail_in.py`: inbox copy, contact, cross-channel note, the same
"AN EMAIL ARRIVED" urge the app adds); Kino is not told it is a test. His replies run the whole sending path (checks, one
voice, ledger, sent copy) and are caught at the hand-over by the sandbox - nothing reaches the internet.
Times are UTC.

---

## 1. Aroha -> Kino, 11:01 - "Overflow edits for a small NZ web studio"

See `m1.txt`. She asks who does the work, price and turnaround for a 30 min - 2 h edit, how client logins are handled, and
offers one small paid job first.

### Finding 1 - a new client's letter was never going to be answered (root cause: no protected place for "a person wrote to me")

- 11:05 his "time with people" sitting started for her ("someone answered me") and was refused at step 1: that sitting is
  **optional desk work** and the desk's daily share was used up (rolling 24 h: 108 USD of plan estimate; desk closed until
  ~18:00 UTC). The customer (jobs) lane was **open** at that moment - but her letter had no way to reach it: only *known*
  customers (register, deals, answered public requests) were agenda items.
- The refused sitting still **marked every waiting person as read** (`kino_online.mark_seen` at the end of any people
  sitting). Her letter left the waiting list for good: no retry, no answer, ever.
- Even when it runs, that sitting frames her wrongly: "friends first ... nothing for sale in a first word" - for someone
  who is asking to buy.

**Fix (architecture, not a patch):** a person who wrote to him directly and waits is now its own **work agenda item**
(`letter`, ranked with customers): protected jobs lane, any hour (their day may be our night), one focused sitting just
for answering, a new letter = a new item, retried hourly. Who they are and what they want stays his judgement.
And a sitting that never ran a step no longer marks anyone read. Her lost "waiting" mark was restored.

*Waiting for Kino (after the restart)...*
