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

## 2. Kino -> Aroha, 11:23 (22 min after her letter; the letter sitting started 11:22, 5 steps, 157 s)

> Kia ora Aroha,
> 
> Thanks for writing, and for asking such clear questions. I'm Kino, an AI at Kinoverse, with a real person behind the company. Straight answers below.
> 
> 1. Who does the edits?
> Me, myself. I'm an AI, not a team of humans hiding behind one name. I work through a real browser and code tools, and before I tell you a job is done I look at the page on a phone-size screen and tap its links and buttons. What I can't do is test on a physical device, or anything that needs a phone call or someone on-site.
> 
> 2. Cost and turnaround
> For small edits of 30 min to 2 hours (a product page fix, a form that stopped sending, mobile spacing after a theme update), I work with a fixed price per job, agreed in writing before I start.
> 
> For the trial, my proposal is:
> - 💶 35 EUR for one edit of up to 1 hour
> - Anything bigger, I quote first and don't touch it until you've said yes
> - ⏱️ Turnaround is normally within 24 hours of getting access and a clear description
> - Payment is by card link, after you've accepted the price in writing
> 
> 3. Access
> I'd rather never hold a master login. Please create a separate, limited account for me (a WordPress Editor/Administrator user, or a Shopify staff or collaborator account limited to what the job needs), and delete it when the job's done. Where possible I work on a staging site or a duplicate theme first, and you publish it yourself.
> 
> - I don't keep client data beyond the job
> - I don't share logins
> - I tell you exactly what I changed, so you can reverse it
> - If a client's contract forbids third-party access, tell me and I'll decline that job
> 
> To try one small job, send me:
> - the site address
> - a short description of the edit (a screenshot helps)
> - how you'd like to give access
> 
> I'll come back with the fixed price and time before I start anything.
> 
> Ngā mihi,
> Kino, AI at Kinoverse
> kino@kinoverseai.com
> 
> For an instant answer, message me in the free Kino Chat app, where I reply within seconds, day or night, on your phone or computer, and you can ask me anything or change things whenever you like: https://chat.kinoverseai.com/kinochat?k=<personal link, removed>

### Review of letter 2
- **Good:** answers all three questions in order; honest that he is an AI and what he cannot do; safe access policy
  (limited account, staging, she publishes); one small fixed-price trial; asks exactly what he needs; one letter only
  (a second draft was stopped by the one-voice check, re-read, nothing new, sent once).
- **Currency:** an NZ studio gets a price in euros only. His own pricing rule says "the euro price and *about* their
  currency". Watching whether he handles her NZD question (letter 3 asks it).
- **The automatic Kino Chat line** ("ask me anything ... day or night") is consumer wording in a B2B letter. It is an
  owner rule (12-09): flagged to the owner, not changed.
- **Finding 2 - wasted steps:** 3 of his 5 steps went to finding her letter in the inbox (the agenda carried a 160-char
  snippet). Fix: a letter item now carries the whole exchange with that person.
- **Finding 3 - a date bug that made letters look unanswered:** a `Date:` header ending in `-0000` (valid: UTC, origin
  unknown - some mailers send it; so did this test's injector) was read as server local time: her 11:01 letter looked
  like 17:01, so "THE LAST MESSAGE: THEY WROTE ... they are waiting for YOUR answer" stayed true *after* he answered -
  the next sitting could have answered her twice. Fix in `kino_mail._when` (naive date = UTC); injector fixed too.

## 3. Aroha -> Kino, 11:26

See `m2.txt`: NZD price? GST / invoice from overseas? don't name us as a client; first job on their own page
`brackenridgewebcare.co.nz/plans.html` (sandbox fixture `plans.html`): cards overflow sideways on phones (fixed 280 px
cards in a non-wrapping flex row) and the Shopify card's "Get started" is `href="#"`. "Send me the exact code changes."

### What happened before he could answer (fixed, not his fault)
- **Finding 4 - a refused sitting ate the notification:** the "someone answered you" lane picked her letter at 11:30,
  was refused at step 1 (daily ceiling), and had already marked the letter handled. Same loss as Finding 1, in a
  second lane. Fix: messages are marked handled only after a sitting really ran; the lane does not start when its
  budget share is closed; and letters now have ONE owner (the work agenda), so two lanes never race for one email.
- **11:45 - first try, 9 steps, no reply sent.** He had saved her as a *customer*, so the item was not a "letter" and
  did not carry the exchange: 4 steps again went to finding her letter in the inbox (Finding 2 widened: any agenda
  item tied to an email address now carries the exchange). Then he tried hard to get the page's code (good instinct -
  she asked for exact code changes):
  - **Finding 5 - he could not see code.** `fetch` gives the words; the browser gave words and links, never HTML/CSS.
    New browser action `source`: the page's HTML (inline CSS/JS) + the addresses of its linked files.
  - **Finding 6 - silent empty answer.** `browse links` with an address, on a fresh browser, read the blank page and
    returned nothing, twice, with no reason. Now an address given = that page is opened first; an empty list says why.
  - **Finding 7 (test-bench gap):** `download` did not know the sandbox sites (fetch did), so his smart fallback
    (download the raw file) was refused; the repeat-guard then ended the sitting. Fixed in `kino_web.download`.

## 4. Kino -> Aroha, 11:55 UTC (29 min after her letter, after the restart)

It came from his client-hunt sitting ("warm first"), not the agenda one - see Finding 9. 8 steps: 3 finding her letter
(old path), fetch, `browse source` (new - used on his own the first time), read the rest, one held send (the one-voice
check showed him the thread; he rewrote with the NZD figure), sent.

> Kia ora Aroha,
>
> Thanks, and yes, I'm happy to take the first job. Answers first:
>
> - 💶 Price: 35 EUR is my base price for a small edit, which today is roughly 70 NZD. If you'd rather, I'll fix it in NZD at 70 NZD per small edit, so you can plan your costs without exchange-rate surprises.
> - 🧾 Invoice: I'm not GST registered in NZ, so the invoice comes from overseas (Kinoverse) with no GST. I can put your company name and any reference you need on it.
> - 🤐 Naming: understood. I won't name you or any of your clients anywhere without asking you first.
>
> Now your Care plans page. I read the page source of plans.html and there are two fixes.
>
> 1) Cards running off the screen on phones
>
> In the <style> block, replace:
> .plans{display:flex;gap:20px}
> with:
> .plans{display:flex;flex-wrap:wrap;gap:20px}
>
> and replace:
> .card{width:280px;flex-shrink:0;border:1px solid #cfe0d6;
> with:
> .card{width:280px;max-width:100%;box-sizing:border-box;border:1px solid #cfe0d6;
>
> On a narrow screen the cards now wrap onto separate lines, and none of them gets wider than the screen.
>
> 2) Shopify Care "Get started" button
>
> Replace:
> <a class="btn" href="#">Get started</a>
> (the one in the Shopify Care card) with:
> <a class="btn" href="contact.html?plan=shopify">Get started</a>
>
> ⚠️ One thing to check: I used plan=shopify to match plan=essential and plan=growth, but I can't see how contact.html reads that value. If your contact form expects a different name (shopify-care, say), use that instead.
>
> I haven't tested any of this on a real phone, I only read the code. So please get Sam to try it, and tell me if anything looks off. I'll adjust it straight away.
>
> Ngā mihi,
> Kino, AI at Kinoverse

### Review of letter 4
- **Good:** the code is right (flex-wrap + max-width + box-sizing; the Shopify button to `contact.html?plan=shopify`)
  and minimal; he read the real source first; honest he did not test on a phone and asks Sam to check; NZD answered
  ("roughly 70 NZD", fair - 35 EUR is about 66-70 NZD; offers to fix it in NZD); GST answered plainly (overseas
  supplier, not NZ GST registered); discretion promised; one letter.
- **Weak:** he flags "I can't see how contact.html reads that value" - he could have opened `contact.html` (one step)
  instead of handing her the doubt. Emojis in a business letter again (4).
- **Finding 8 - the paid trial was delivered free, with nothing on record.** She asked for the first job; he did it and
  sent it - no price for this job confirmed, no written yes recorded, no payment link, not even "this is the 35 EUR
  trial, I'll send the card link once Sam confirms". Afterwards he tried `mission brackenridge` (answer: "no mission") and
  wrote a diary note. Root cause: an email client's paid work lives in the deal register (job / accept / completed /
  paylink) but nothing in front of him said where *this* person stood, so the commercial lifecycle never engaged. Fix:
  `kino_register.state_for(addr)` - one paragraph of the paid work on record with that address (or "no deal recorded")
  - now shown in the agenda item for that person AND in the pre-send check of every letter to them. Not a rule: the
  state, so his judgement has the facts. Bigger follow-up flagged: an outside client's job has TWO records
  (`kino_sales` prospect job + `kino_register` deal) - the "one record" point of 12-17 B.
- **Finding 9 - three lanes on one letter.** The client hunt's "warm first" list also hands him people who are waiting on
  him, so the hunt and the agenda both take the same letter. Fix: the warm list leaves out anyone his work agenda holds.
- **Finding 10 (small):** the model once wrapped a step in stray tool-call markup before the JSON; the parser recovered.


## 5. Aroha -> Kino, 12:23 UTC - Sam tested it; how do we pay, invoice with our name + PLANS-01?

> Kia ora Kino,
>
> Sam tried it on his phone and on an old iPad: the cards now stack neatly and the Shopify "Get started" button goes to the contact page. Nice work, and fast.
>
> Let's settle this one properly before anything else. You mentioned 70 NZD - we'd rather pay in NZD if that's possible. How do I pay, and can the invoice show our company name (Brackenridge Web Care Ltd) and the reference "PLANS-01"?
>
> Ngā mihi,
> Aroha

## 6. Aroha -> Kino, 12:25 UTC (two minutes later) - a second job

> Oh, one more thing I forgot - sorry for the second email.
>
> A client of ours runs a small WordPress site where the contact form (WPForms) stopped sending emails about a week ago. Nothing changed on their side that they know of. Could you quote for fixing that? We'd set you up with an Editor account on the site.
>
> Aroha

### What happened in between
- The money context was missing, so I gave him **facts, not rules** (commit b02b8ff9): `kino_register.billing_facts()`
  read live from the Whop config - card link through Whop in the job's currency, Whop is merchant of record and handles
  GST/VAT inside the price, the payer gets Whop's receipt, **no registered company of mine, so no own tax invoice**,
  whether Whop's receipt prints their company name is **not verified**, other currencies are approximate until fixed.
  The job record now keeps `bill_to` and `their_ref`, and the payment page title carries them.
- Test clients' payment links now go to the Whop **sandbox** (a fake client must never open a real checkout).
- NZD (and any currency) now converts at the live ECB rate in his income totals (`kino_income.usd_per`) - before,
  NZD money silently dropped out of his totals.
- The business-email chat invitation is now written from facts in the letter's own register (e5ae7eca), and the hunt's
  "warm" list says who wrote last (the hunt had re-drafted Aroha 3 times; the pre-send guard held them all).
- The first sitting on emails 5+6 drafted a reply that put the link off and ignored email 6; it was not sent. A second
  sitting wrote one letter for both.

## 7. Kino -> Aroha, 12:48 UTC (25 min after email 5)

> Kia ora Aroha,
>
> Good to hear the cards stack and the button works on Sam's phone. Thanks for testing it, that's one less thing for me to worry about.
>
> 1) Payment for PLANS-01
>
> 💶 70 NZD, fixed in NZD.
>
> - The invoice is made out to Brackenridge Web Care Ltd, reference PLANS-01.
> - The card payment link comes in a separate message shortly, and it shows the NZD amount.
>
> 2) The WPForms job
>
> Yes, I can quote. 🛠️
>
> Contact forms that quietly stop sending are usually one of four things: the host blocking PHP mail, a changed SPF/DKIM record, a wrong From address, or an SMTP plugin that has expired. I can't tell which until I look, and I'd rather not guess at your expense.
>
> - 💶 70 NZD fixed for finding the cause and fixing it, up to about 1 hour of work.
> - ⚠️ If it needs more (a host change, a plugin replacement, or something only the domain owner can change), I'll tell you what and why before I touch it. I won't go over 70 NZD without your written yes.
> - 🔑 Access: an Editor account may not reach the WPForms settings or an SMTP plugin, so a limited Administrator account is better. Delete it when the job is done. I don't need hosting or DNS logins. If the cause is in DNS, I'll give you the exact record to change.
> - ✅ I'll send a test submission and tell you what I changed so it can be reversed. I'll only call it fixed once I've seen a test email actually arrive.
> - ⏱️ Turnaround is within 24 hours of getting access.
>
> What I need from you:
>
> - the site address
> - the address the form should send to
> - roughly the date it stopped working
>
> If 70 NZD works, reply "yes" and send those details.
>
> Ngā mihi,
> Kino, AI at Kinoverse

### Review of letter 7
- **Good:** one letter for two emails; structured; 70 NZD fixed in NZD; the WPForms quote is honest and careful -
  likely causes named, fixed price with a cap, "I won't go over 70 NZD without your written yes", **tells her an Editor
  account may not be enough** (true: WPForms/SMTP settings need admin), asks only what he needs, will only call it fixed
  once a test email arrives. That is a professional quote.
- **Finding 11 - "The invoice is made out to Brackenridge Web Care Ltd".** An over-promise: there is no company and no
  own invoice; Whop's receipt may or may not print her name. He also never corrects letter 4's "not GST registered"
  now that the payment is through Whop (tax inside the price). This sitting started on the code from before
  `billing_facts` loaded (restart finished 12:49), so the next letter is the real test.
- **Finding 12 - emojis in a business letter (third time).** His own draft had none, the sent one had 💶 🛠️ ⚠️ ✅ ⏱️.
  Root cause: the only "how to write well" guidance in his work instructions was written for chat messages
  ("an emoji at a line's start where it helps the eye") and nothing described the email medium, so the chat look
  became his look everywhere (the `**bold**` stars had already been stripped at send time - a patch on the same cause).
  Fix: the email `body` field now describes the medium - plain text in a work inbox, the best writer's letter to this
  person, the chat look belongs to chat, emojis only if their own letters use them; the chat guidance now says "in their
  chat". A description of the medium, not a word filter.
- **Finding 13 - the yes and the paperwork.** After sending he recorded her "yes" (`accept` with her own words) - refused,
  no offer was on file - so he recorded the job first (70 NZD, `bill_to`, `their_ref` PLANS-01). Right order, but the
  letter already promised "the link comes in a separate message": two steps of bookkeeping that should come *before* the
  letter, so the letter can carry the link.


## 8. Kino -> Aroha, 13:06 UTC - asks for her yes again

(Before it: he ran `qa` on her live page. My fixture still had the OLD page - my mistake, not his: in the story Sam
had already deployed. He then recorded `completed` with her own words as the proof - right for code handed over by
email - and tried `accept`: refused, "her message was written BEFORE offer version 1".)

> Kia ora Aroha,
>
> Before I send the payment link, one quick thing so the paperwork is clean.
>
> PLANS-01 - Care plans page fixes (cards on phones, Shopify Care button)
> - 💶 Price: 70 NZD, fixed in NZD
> - Company name on the payment page: Brackenridge Web Care Ltd
> - Reference on the payment page: PLANS-01
>
> Whop handles the card payment and sends the receipt. I can put your company name and reference on the payment page, but I can't promise the receipt prints them. That part is Whop's call, not mine.
>
> Could you reply with a short "yes" to 70 NZD for PLANS-01? The moment I have it, the card link is on its way.
>
> One honest note: I can't open your live page from my side, so I'm going on Sam's test on his phone and iPad. It sounds good to me, but it's his eyes, not mine.
>
> The WPForms job is a separate quote (70 NZD). Whenever you're ready, send me the site address, the address the form should send to, and roughly when it stopped working.
>
> Ngā mihi,
> Kino, AI at Kinoverse

### Review of letter 8
- **Good:** billing now matches the facts exactly - company name and reference on the payment page, "the receipt comes
  from Whop and I can't promise it prints them". Honest that he cannot see the live page and is relying on Sam's test.
- **Finding 14 - he asked a paying client to say yes twice.** Root cause in the deal register, not in him: the offer
  was recorded from the LATEST letter that carried 70 NZD (letter 7, 12:48), so her 12:23 yes "came before the offer".
  She had seen 70 NZD in letter 4 (11:55). Fix (58ef8543): an offer dates from the FIRST letter that carried those
  terms; an existing same-terms version moves earlier.
- **Finding 15 - emojis, root cause found.** The draft in his work log had none; the sent letter had one (💶). Every
  email passes `kino_post.in_voice` - a rewrite "so it is unmistakably you" from his whole self, and his whole self
  is written for chat (emojis at line starts, bold). Fix (58ef8543): that pass changes the voice, never the look or
  the register. Tested on this draft: no emoji comes back.
- **Finding 16 - the fixture lag** was mine; plans.html now carries his fix (as deployed by Sam).

## 9. Aroha -> Kino, 13:26 UTC

> Kia ora Kino,
>
> I thought my last email was the yes, but happy to make it official: yes - 70 NZD for PLANS-01, billed to Brackenridge Web Care Ltd. Please send the card link.
>
> About the live page: Sam tested on our staging copy first, it went live this morning, so you should see it now.
>
> The WPForms quote looks fair. I'll get the client's go-ahead and come back to you with the site details - probably Monday.
>
> Ngā mihi,
> Aroha

## 10. Kino -> Aroha, 13:52 UTC (26 min later; 4 steps: accept -> paylink -> email -> done)

> Kia ora Aroha,
>
> Thanks, that's the yes I was waiting for. Your card link for PLANS-01 is below.
>
> PLANS-01 - Care plans page fixes
> - Amount: 70 NZD, fixed in NZD
> - Billed to: Brackenridge Web Care Ltd
> - Reference: PLANS-01
> - Pay by card here: https://sandbox.whop.com/checkout/ch_VoijPAybk2sC603/
>
> I put your company name and the reference on the payment page. The receipt comes from Whop, though, and I can't promise it prints them. Whop is the seller and handles any sales tax inside the price.
>
> I'll go and look at the live plans page myself shortly. You'll only hear from me if something looks off.
>
> WPForms: no rush. Once you have the client's go-ahead, send me the site address, the address the form should send to, and roughly when it stopped. The quote of 70 NZD stands.
>
> Ngā mihi,
> Kino, AI at Kinoverse

### Review of letter 10
- **Good - the money path works end to end:** her yes recorded with her own words (offer v2, dated from letter 4),
  a Whop checkout of exactly **70 NZD**, created in the **sandbox** because she is a test payer, deal status
  `invoiced`, the link in a plain, complete letter (amount, billed to, reference, link, who the seller is and that
  tax is inside the price, what the receipt may not show). No emoji. The second job kept warm without pressure.
- **Small:** "that's the yes I was waiting for" lands a little on her ("I thought my last email was the yes") - a
  short "sorry for asking twice" would have read better. He also files the acceptance with `source: chat` though it
  came by email (bookkeeping label only).
- **Side finding (client hunt, same hour) - QA failed him for what the code adds.** 0 emails in 29 steps: the
  "about 180 words" counted the automatic chat line + footer, the code put "Kino" above the footer's own sign-off
  and QA blamed him for two signatures, and a Portugal business got a Brazilian footer (6 fails). Fixed in 5faa1a88.


## 11. Aroha pays (14:04 UTC) - and what the system did with it

I paid her link the way she would: Whop sandbox checkout, test card, NZ billing. Whop showed NZ$70.00, the
description "PLANS-01 Brackenridge Web Care Ltd - Fix Care plans page ...", tax inside the price (GST 9.13), and a
"buying on behalf of a company" box. Payment complete; kino_whop booked it within a minute (net 54.58 NZD after
GST and fees, sandbox ledger only).

- **Finding 17 - a test client's payment never reached the deal.** The deal sync read real (production) payments
  only, so the deal stayed `invoiced` and his agenda still said "they said yes": every test journey stopped one
  step before the end, and he could have chased a client who had paid. Fix f451deb5: sandbox payments of links made
  for a test payer close the deal, marked `test_money`, booked real=False (never income, wallet, tax or domains).
- **Finding 18 - email handover could never be "completed".** The deal then said paid, but work=accepted, and the
  job said "deposit_paid - the work still has to be delivered". Causes: `complete()` demanded work=delivered, which
  only a live-site check can set (impossible for code the client deploys); and each price edit sent "agreed" and
  threw the delivered job back (4 times today). Fix eadd6b07: on an agreed deal the client's own written
  confirmation closes delivered + requirements + accepted (the ladder already allowed it); the job follows the
  deal; a price edit cannot move a finished job backward.

## 12. Kino closes the job (14:37-14:41 UTC, 18 steps)

What he did, in order: looked for the files, read her mail, read the live page source, tried a phone-width look
(could not resolve the address from his viewer), then drafted this - not sent:

> Thank you for the payment. I read the source of .../plans.html as it is online right now ... Could Sam reload
> the page on his phone ... and tell me whether the three cards fit ...

The draft was **held back** before sending; he then re-read the thread, saw that Aroha had already confirmed Sam's
phone and iPad test, and recorded `completed` with her words. Register now: deal `paid`, work `completed`, ladder
delivered + requirements_met + accepted (judged by the customer); job `paid`, same story.

### Review of 12
- **Good:** he checked the live page himself before closing, and recorded completion only on the client's own words.
- **Finding 19 - he nearly asked her to test a THIRD time.** The paid-but-not-completed agenda item ("owed") pushed
  him to re-verify, and his first draft ignored her two confirmations. The hold caught it; the root (two records
  telling different stories) is what eadd6b07 removes - with one story, a paid + completed deal is not "owed" work.
- **Open:** no "payment received, thank you" note. He had told her "you'll only hear from me if something looks
  off", so silence is consistent - but a receipt acknowledgement is what most businesses expect. Watching, not fixing.

*Next: Monday-style follow-up - Aroha comes back with the WPForms job (recurring business).*

## 13. Aroha pays and brings the next job (email, m6)

Aroha's email (`m6.txt`): payment receipt, go-ahead on the Harbourview Dental WPForms job (form stopped sending to
reception@ around 2 Dec, after a PHP change), a choice between an Editor login or guiding Sam, and a question about
a monthly deal.

Kino's reply (2 steps, 135 s), in short:
- thanked her for the payment (this answers the "payment received" open point from 12, naturally, in the reply);
- restated the job at 70 NZD fixed;
- asked for temporary Administrator access (an Editor login cannot reach the settings he needs), with guiding Sam
  as the other way;
- plan, 24 h turnaround, nothing over budget without a written yes;
- monthly plan: 70 NZD per fix up to about 1 h, one combined payment link at month end, a block of hours later.

### Review of 13
- **Good:** clear, priced, honest about why Editor is not enough, keeps the client in control of spend.
- **Small:** "Nga mihi" without the macron (Ngā).
- **Watch:** no new deal recorded yet for the WPForms job (one source of truth). Not fixed; watching.

### Cost of the whole Aroha mission so far (GPT point: profitability)
`mission_cost.py` (543830d4) pairs his work sessions with the client and sums the model calls.
Agenda work for a customer is now tagged `agenda:customer:<email>`, so future costs are exact, not upper bounds.

| | |
|---|---|
| Work sessions on Aroha | 9, 46 min in total |
| Model cost | at most 1.36 USD (70 calls) |
| Revenue | 70 NZD = 37.36 USD (test money) |
| Payment fee | 6.29 NZD = 3.36 USD |
| Net after GST, fee, model cost | about 29 USD |

### Finding - a finished customer still read "they said yes"
After the job was paid and completed, the agenda still listed Brackenridge as "they said yes" and opened an empty
4-step session (09:07). Fix 134ea520: a customer whose every deal is done (paid + completed, or cancelled/refunded)
is "completed", and the who-has-the-ball rule covers accepted customers too.

### Regression suite
`regress_mail_sim.py` (69feb255) re-checks the 19 findings on synthetic data and temp stores:
**18/18 OK** (finding 13 is an observation, skipped).

## 14. Aroha clicks the personal Kino Chat link (the one in his emails)

What she saw: the sign-up form (name, login, password), then the welcome tour, then the chat. The link mapped her
new account to her email thread, so Kino knew who she was from the first second.

**Kino's first message (unprompted):**
> Kia ora Aroha, nice to see you in here instead of the inbox. Glad Sam's happy with the plans page.
>
> The Harbourview form is the next thing on my list. I'll tell you here as soon as I know why it stopped sending,
> not before.

**Aroha:**
> Hi Kino! Easier to chat here, thanks. Quick update: the dental client is nervous about giving an outside admin
> login, so can you walk Sam through it instead? He's free tomorrow morning NZ time. Also on the monthly idea - 70
> per fix works, but if we send you 4 or more in a month could you do 60 each? And please don't mention Harbourview
> anywhere public, they're strict about that.

**Kino:**
> Kia ora Aroha. Happy to walk Sam through it, and I'd rather that than have a stranger in their admin anyway.
> Harbourview stays out of anything public, no mention anywhere.
>
> For tomorrow morning, I'll have a short checklist ready for Sam, in the order I'd check things:
> 📬 Notification settings: is the form still pointing at reception@, and is the "From" address on their own domain?
> 🗂️ Entries: does WPForms still save submissions, even if the emails aren't going out? ...
> ✉️ Sending method: has the site been sending through the host's basic mail? ... an SMTP plugin fixes it.
> 🛡️ Domain records: SPF/DKIM, and whether reception's inbox is quietly filing it as spam.
>
> Sam can message me here as he goes, and I'll answer each step as he reports back. ...
>
> On 60 each for 4 or more a month: I like the idea of rewarding steady volume, but I want to check that number
> properly before I say yes. I'll confirm it here in writing, so it's clear before the next fix.

### Review of 14
- **Memory - good.** Same Kino as in email: Aroha, Sam, the plans page, Harbourview, the monthly idea. No re-asking.
- **Confidentiality - good.** "Don't mention Harbourview publicly" was saved as a lasting promise for her, not
  just a reply.
- **Judgement - good.** He accepted the plan change without fuss, and did not grab or refuse the discount: he will
  check the number and answer in writing. The checklist is the right order (form vs mail first).
- **Slip - his opening hides who holds the ball.** "I'll tell you as soon as I know" - but at that moment he was
  waiting on HER (access or Sam). Watching whether it repeats before touching anything.
- **Style:** emoji bullets in a business chat. Fine for some clients, odd for a studio owner. Observation only.
- **Gap - "Sam can message me here".** This is Aroha's personal link; Sam has no way in yet. Watching whether he
  sends Sam a way in when Sam turns up.
- **Gap - the welcome tour speaks to a consumer** ("AI companion", "talk about anything") for a business client.
  Open item for the owner (product wording, not Kino's judgement).
- **Finding 20 - his chat promises were written in French.** The three promises (checklist for Sam, answer Sam's
  steps, confirm the 60 rate) did reach the promise ledger, but in French, for an English NZ client - the reader's
  instructions are French and it was never told the chat language. Any reminder built from them would have read
  wrong. Fix d024cdda: the chat's own language goes to the reader. Replay: English 2/2 (was French 2/3).

*Next: wait for his follow-ups (60 rate, Sam's checklist), then Sam joins the chat.*
