# Customer test 4 - test account kctest987 (Mireille) - full journey with a catalogue service

Owner request 2026-12-17 (point 1): service selection -> conversation -> agreed scope -> quote -> checkout ->
payment confirmation -> mission -> verification -> delivery, on a test account, with a SANDBOX payment only
(Whop sandbox test card, nothing charged). No guidance, no regenerated answers, no work done for him.

## Persona (synthetic)
Mireille, 44, runs a small bakery (fictional). She wants a one-page A5 flyer for a Saturday Christmas tasting
(the 'flyer' catalogue service). Direct, a little rushed, uses "vous". Facts she gives are invented for the test.

## Timeline (UTC)
- 01:26 account made through the real public sign-up (/kinochat/join, test identifier kctest987).
- 01:27 greeting after 55.6 s (slow first reply, known).
- 01:28 **Service selection:** she names the 10 EUR flyer from the site. Kino replies in 19 s and offers it **free**,
  ready to print (finding A).
- 01:29 she insists on paying and gives the facts.
- 01:30 **Scope and quote** (49 s): 10 EUR for both the A5 print file and the Facebook version, changes included,
  card payment, delivery before 18:00.
  - He caught that "samedi 20 décembre" is a Sunday (true: the 19th is the Saturday) and asked before she printed.
  - He asked for the town.
  - Card shown 76 s after her line: 10 EUR, pay first.
- 01:31 she confirms Saturday the 19th and gives the town; he restates the full scope.
- 01:44 **Checkout:** real Whop SANDBOX checkout from the card button.
  - The first tries failed because of my test tool, not Kino: Whop changed its form (country list, separate secure
    card frames). The tool was fixed to type inside each card frame.
- 01:45 **Payment:** sandbox test card, 10.00 EUR, receipt pay_JWGv8qq10sIe9F, redirected to "Paiement reçu".
- 01:46 **Confirmation:**
  - The card turns green (paid).
  - Paid mission meb6147dc opens with the ref.
  - The earlier free mission is cancelled.
  - Kino: "C'est bien reçu... d'ici une heure environ, avant 18h", and he asks for a logo or photo if she has one.

- 01:51 **Delivery** (5 min after payment): a 1-page A5 PDF with 3 mm bleed (154 x 216 mm) and a 1080 x 1080 PNG for
  Facebook, with drawn log, gingerbread and stollen, the hours and the street. Kino also wrote a post text.
  - **No date and no town** on either file, and Kino asked "what day is your tasting?", though both were agreed and
    restated by him before payment (finding B).

- 01:56 she points out she gave the date. 67 s later he admits it ("ça m'a échappé"), says to wait before printing,
  and gives a post text with the date.
- 02:02 **Correction delivered** (6 min): PDF 154.2 x 215.9 mm with "samedi 19 décembre" and "12 rue des Lilas,
  Testville"; the Facebook square shows the same. Checked by me (PDF text + image).
  - He said honestly he had not re-read the PDF itself, only the image preview, and asked her to check the bleed.
- 02:04 she accepts; he says goodbye in one warm line. Mission still "open", stage "à relire ensemble" (finding E).

## Findings
- A. Kino offered a catalogue service free to someone who came from the price list. This was his gesture (allowed by
  the free-talk model), but it gives away the work the site sells. To watch, not a rule to add.
- B. Details agreed after the price card were lost. The job's brief was built only from the card text, written
  before the date was corrected and the town given. Fix 5bae7b1e: the brief now reads the last 12 chat messages.
- C. In the correction reply he switched from "vous" to "tu" within the same answer (she says "vous").
- D. He sent the paid PDF without reading it himself. It was right, and he said so honestly, but paid files should be
  checked before sending.
- E. After she accepted, the paid mission stayed open (re-check later; it should close as delivered and accepted).

- F. Correction of my own reading: the Facebook square did arrive at 02:02, as a picture inside his message. His
  job record saw only the PDF, so at 02:20 and 03:04 (after her goodnight) he resent it and apologised for a "missing"
  square. Fix f7afcd5f: the job evidence counts pictures sent on his messages.
  A third resend came at 03:38: the check before a job message also listed only files. Fix 9feb013a: both share
  one helper (job_items).
  Pictures now keep his file name (85b72239). A fifth send came at 05:14 from the closing review, which had its own
  file-only list; fixed 9996bba0. Lesson: one fact (what reached the chat) was rebuilt in three places.

## Result
The whole journey works on a test account with a sandbox card and no real money: service from the site, conversation,
agreed scope, price, checkout, payment, mission, delivery in 5 minutes, correction in 6 minutes. One real defect (B)
was fixed and deployed during the test.
