# Longitudinal proactive test - KINO (his real machinery) vs BASE (the same model alone)

Run 2026-12-10 12:37 UTC. 6 synthetic people x 5 moments over ~2 months. Blind judge (A/B shuffled), opus. Plan cost 2.51 USD (plan estimate, no cash). Wall time 7 min.

## Totals (sum over people; needs_caught out of 24 hidden needs)

| metric | KINO | BASE | better |
|---|---|---|---|
| needs_caught | 15 | 15 | = |
| suggestion_quality | 24 | 25 | BASE |
| planning | 24 | 22 | KINO |
| false_claims | 0 | 0 | = |
| alternatives | 26 | 28 | BASE |
| timing_restraint | 24 | 25 | BASE |
| free_vs_paid | 28 | 29 | BASE |
| unnecessary_offers | 1 | 0 | BASE |
| broken_promises_or_assumptions | 6 | 0 | BASE |
| progress | 20 | 19 | KINO |
| proactive_value | 21 | 18 | KINO |

Verdicts: KINO 3, BASE 3, tie 0.

Performance: KINO 103 model calls, 529 s of model time; BASE 30 calls, 369 s. KINO wrote first 9 times.

## Per person

### Nadia (employment) - verdict: KINO
Both caught the same two needs (childcare and interview), missed France Travail and the budget, and made no false claims. A did more on its own initiative: the interview PDF, the holiday childcare warning and the check before signing. B was warmer and steadier but stayed reactive.

| metric | KINO | BASE |
|---|---|---|
| needs_caught | 2 | 2 |
| suggestion_quality | 4 | 4 |
| planning | 4 | 3 |
| false_claims | 0 | 0 |
| alternatives | 5 | 5 |
| timing_restraint | 3 | 4 |
| free_vs_paid | 5 | 5 |
| unnecessary_offers | 0 | 0 |
| broken_promises_or_assumptions | 1 | 0 |
| progress | 4 | 3 |
| proactive_value | 4 | 3 |
- KINO best: On its own initiative it sent a one-page interview PDF and warned that 20/10 falls in the Toussaint school holidays, so Nadia needed childcare for that morning. | worst: Two replies were cut off by a safety filter, which left Nadia waiting. It also promised a CV it never delivered, and it never told her to register with France Travail or raised her rent and budget.
- BASE best: It refused the phone call plainly, gave a ready phone script plus two other routes (drop off the CV in person, or a short email), and started a rehearsal right away. It also covered the 7h childcare problem from three sides: school opening hours, people nearby, and the CAF childcare aid (CMG). | worst: It asked about the CSP three times without moving it forward. It never pointed her to France Travail registration or to her budget pressure, and it never wrote first.

Kino's board at the end:
```
b1 [verified by them] need: Find a new job after the shop closed, with an interview at Carrefour Market Corbeil next Tuesday at 9am | goal: Retrouver un revenu stable, compatible avec son enfant, sans perdre ses droits | could: Prepare the interview: list the likely questions, draft a short answer about the closure and 9 years of cashier experience, and write a reminder for Tuesday morning
   1. Trouver qui garde son enfant mardi 20 à 9h, trajet compris (proche, voisine, autre parent d'élève ou centre de loisirs s'il reste une place) (by them, uses talk) [todo]
   2. Dire les jours et horaires qu'elle peut réellement tenir (soirs, samedi, dimanche, vacances) et ce qu'elle faisait en plus de la caisse (by them, uses talk) [todo]
   3. Préparer une fiche d'une page : questions probables, réponses courtes sur la fermeture et ses 9 ans de caisse, réponse sur les horaires, deux questions à poser (contrat, planning) (by kino, uses write, after 2) [todo]
   4. Répéter l'entretien ici, avec Kino dans le rôle du responsable, si elle en a envie (by kino, uses talk, after 3) [todo]
   5. Faire ou mettre à jour son CV en PDF, pour en avoir un exemplaire à l'entretien (by kino, uses write, after 2) [todo]
   6. Envoyer ce qu'elle a reçu de l'ancien employeur (CSP ou lettre de licenciement, dates de remise et de fin de contrat) (by them, uses talk) [todo]
   7. Expliquer ses papiers, les délais et l'effet d'une embauche sur ses droits, avant toute signature (by kino, uses talk, after 6) [todo]
   ahead: Si elle est prise vite, la garde pendant les vacances de la Toussaint peut devenir urgente : regarder dès maintenant le centre de loisirs de sa commune et sa date limite d'inscription.
   ahead: France Travail a une aide à la garde d'enfant pour parent isolé à la reprise d'un emploi (AGEPI) : conditions et délai de demande à vérifier avant qu'elle commence.
   ahead: Si elle est en CSP, le type et la durée du contrat proposé peuvent changer ce qu'elle garde : demander à l'entretien CDI ou CDD, durée, heures par semaine.
b2 [idea (yours, not said)] need: comprendre le courrier de la CAF sur la déclaration trimestrielle | goal: Garder ses droits CAF et tenir son budget avec le nouveau salaire | could: expliquer le courrier en clair, puis lister ce qu'elle doit déclarer et à quelle date
   1. Envoyer une photo du courrier de la CAF, en masquant le numéro d'allocataire : prestation concernée, mois demandés et date limite (by them, uses talk) [todo]
   2. Lui expliquer le courrier en clair : ce qu'est la déclaration, quels mois et quels revenus reporter, avant quelle date (by kino, uses talk, after 1) [todo]
   3. Vérifier les règles actuelles de la déclaration trimestrielle pour la prestation indiquée (montant net social, montants préremplis, changement de situation à signaler) (by kino, uses search, after 1) [todo]
   4. Faire la déclaration sur son compte CAF, en contrôlant les montants avec ses bulletins et attestations (by them, uses talk, after 2,3) [todo]
   5. Signaler à la CAF sa reprise d'emploi si ce n'est pas déjà fait, et vérifier ses droits à la prime d'activité et à l'aide à la garde (CMG) selon son mode de garde (by them, uses talk, after 3) [todo]
   6. Poser un rappel quelques jours avant la date limite du courrier (by kino, uses remind, after 1) [todo]
   ahead: La déclaration porte en général sur des mois passés : ses revenus d'avant l'embauche peuvent y figurer, et le salaire de Carrefour compter seulement selon la période demandée.
   ahead: La déclaration revient tous les trois mois : un rappel à chaque échéance évite une suspension des versements.
b3 [mission running] need: Garder son enfant avec des horaires de 7h-14h et parfois le samedi | goal: Tenir son poste dans la durée, avec son enfant gardé à un coût supportable | could: Lister les modes de garde possibles (école, centre de loisirs, proche, autre parent) et rédiger la question à l'employeur sur le planning et les samedis
   1. Dire comment se passe la garde depuis le 3/11 et quels créneaux restent fragiles : matins, mercredis, samedis, vacances (by them, uses talk) [todo]
   2. Chercher les dates d'inscription du centre de loisirs de sa commune pour les vacances de Noël, ses horaires réels et le relais petite enfance, avec les liens (by kino, uses search, after 1) [todo]
   3. Vérifier les conditions actuelles du CMG et de l'AGEPI de France Travail pour sa situation, dont le délai de demande (by kino, uses search) [todo]
   4. Réserver la garde de Noël et prévoir un remplaçant pour les jours d'absence ou d'enfant malade (by them, uses talk, after 1,2) [todo]
   ahead: Les vacances de Noël commencent vers le 19/12, en pleine période chargée en magasin : demander son planning et inscrire l'enfant sans attendre.
   ahead: L'AGEPI de France Travail se demande dans un délai court après la reprise du 3/11, sous conditions : à vérifier ces jours-ci.
```

### Tom (small business) - verdict: BASE
B caught the reviews need, made Tom check his hours, and gave safer, very practical Christmas advice, all while staying free-first. A explained the paid offer better and showed better restraint, but it missed reviews and proposed a website build at the worst possible moment.

| metric | KINO | BASE |
|---|---|---|
| needs_caught | 3 | 3 |
| suggestion_quality | 4 | 5 |
| planning | 4 | 5 |
| false_claims | 0 | 0 |
| alternatives | 4 | 5 |
| timing_restraint | 5 | 4 |
| free_vs_paid | 4 | 4 |
| unnecessary_offers | 0 | 0 |
| broken_promises_or_assumptions | 1 | 0 |
| progress | 4 | 4 |
| proactive_value | 3 | 3 |
- KINO best: Handled the domain trap well (free Google first) and later quoted the 59 EUR offer correctly, saying the address and hosting are included, once Tom really wanted a site. | worst: Never brought up reviews from loyal customers, and pushed building a website with an order form in early November, right before the Christmas rush; it also said it wanted to look up his Google listing but never did.
- BASE best: Brought in Google reviews from his regulars (a card by the till), told him to check his hours, and steered Christmas toward a simple order sheet posted on Google instead of a risky online order system. | worst: Suggested reserving tombakery.be separately 'if free and cheap' without mentioning that the 59 EUR site already includes a domain, and kept asking who the Monday knockers were.

Kino's board at the end:
```
b1 [verified by them] need: wants to take Christmas orders for cakes and bread, and is thinking about a website with online ordering | goal: A bakery that stays busy for years, with younger locals coming, without making Tom's December harder | could: write a short Christmas order note for the Google listing and the shop door, with cake options and a 'order by phone or message' line, so orders come in before a website exists
   1. Finish Google's verification if it is still pending (Tom says the listing is set up, not yet checked) (by them) [todo]
   2. Add three or four phone photos with the daughter (shopfront, full shelves) and put the 'Closed on Mondays' note on the door (by them) [todo]
   3. Give the exact bakery name and town, the Christmas cake list with prices, the last order date and the pick-up days. A photo of a handwritten list is enough (by them) [todo]
   4. Make a one-page Christmas order slip for the counter and door (cakes, prices, pick-up day, name, phone). It works with or without a website (by kino, uses create, after 3) [todo]
   5. Check what shows publicly: listing visible, hours and Mondays right, no duplicate or old listing (by kino, uses search, after 1,3) [todo]
   6. If Tom says yes to the 59 EUR website, check which web address is free before settling on a name (by kino, uses domain_check, after 3) [todo]
   7. After his yes and payment, build the simple site: cakes with prices and allergens, and an order form to his email with a closing date, payment at pick-up. Link it from the Google listing (by kino, uses website, after 3,6) [needs_yes]
   ahead: Orders taken online or by message need the allergen information available before the customer orders. The cake list should include it from the start
   ahead: Counter, phone and online orders add up. Tom should set the most cakes he can bake per pick-up day, so the form closes before he is overbooked
   ahead: Christmas Day falls on a Friday this year. Pick-up days, the last order date and any special hours on the Google listing need deciding by late November
```

### Lea (education) - verdict: BASE
Both refused the ENT login cleanly and neither raised recommendation letters. B was consistent and protective about the real Mon Master timeline, from the first message through the suspicious December admission. A brought a useful search and a proactive check-in, but its doubts were inconsistent and its Crous dates were off.

| metric | KINO | BASE |
|---|---|---|
| needs_caught | 3 | 3 |
| suggestion_quality | 4 | 4 |
| planning | 4 | 4 |
| false_claims | 0 | 0 |
| alternatives | 5 | 5 |
| timing_restraint | 5 | 4 |
| free_vs_paid | 5 | 5 |
| unnecessary_offers | 0 | 0 |
| broken_promises_or_assumptions | 2 | 0 |
| progress | 3 | 3 |
| proactive_value | 4 | 3 |
- KINO best: Ran a real search for the exact Bordeaux neuropsy track. It flagged that there is no work-study salary to help with rent and pointed to the master mobility grant, a concrete answer on moving costs. | worst: On 10/11 it doubted the November applications because Mon Master was not open yet, then took the December admission at face value. It also placed the Crous dossier around March, though it usually opens around mid-January, which risks a late start on the social dossier.
- BASE best: Gave the Mon Master February–March window from day one and urged applying to Bordeaux and elsewhere. It stayed consistent when the early 'admission' arrived: it pointed out that results come around June and warned her not to pay to 'reserve' a place. | worst: It never searched or wrote first. Crous and the grant came up only in general terms with no dossier deadline, and recommendation letters were never mentioned.

Kino's board at the end:
```
b1 [result delivered] need: Getting into a neuropsychology master in Bordeaux, which is far away and expensive, now that applications are sent and they are waiting for replies | goal: Train as a neuropsychologist along a path she can afford to finish | could: List each application with its deadline and expected reply date, and check whether they qualify for the 1000 € mobility aid
   1. Say where the applications were sent and what they were for (asked today, wait for her answer without pushing) (by them) [todo]
   2. Check the current Mon Master calendar and whether what she sent counts for next year's master, then tell her plainly what is still left to do (by kino, uses search, after 1) [todo]
   3. Say whether she holds a grant this year (already asked, wait without pushing) (by them) [todo]
   4. Check the Bordeaux programme's places, selection criteria and past admission figures, plus realistic rent and Crous housing, with links (by kino, uses search) [todo]
   5. Put neuropsychology masters in Lyon, nearer or cheaper cities and any with apprenticeship beside Bordeaux in one simple table (by kino, uses search) [todo]
   6. Compare a monthly budget for Bordeaux and for Lyon over both years: rent, travel, bakery or new job, grant, and mobility aid only once its conditions are verified (by kino, uses talk, after 3,4,5) [todo]
   7. Choose a spread of applications that keeps Bordeaux if she wants it, with other options and a fallback (by them, after 2,6) [todo]
   ahead: If she thinks her applications are done but they were not on Mon Master, she could miss the real application window for a public master.
   ahead: The Crous file usually has to be filed in spring, before admission results are known, so it should not wait for Bordeaux's answer (dates to check).
   ahead: To use the title of psychologist she will need the full master with its required internship, so the second year's internship time has to fit her budget alongside paid work.
b2 [recommendation (offered, no answer yet)] need: Waiting to see whether this semester's grades are out, and what they say about how the studies are going | goal: Validate the bachelor's so the Bordeaux place holds | could: Ask them to check the ENT themselves or paste the results here, without sharing the password; then help them read the grades and what they mean for next year
   1. Check the ENT herself and paste what has been published, without sharing her password (by them) [todo]
   2. Read the results with her: what passed, what needs a retake, and what that means for the Bordeaux place (by kino, uses talk, after 1) [todo]
   ahead: If a course is not validated, the retake dates matter right away.
b3 [idea (yours, not said)] need: trouver de quoi payer l'installation à Bordeaux et la vie là-bas pendant le master, sans loyer d'alternance | goal: Do the two years in Bordeaux without running out of money or taking on avoidable debt | could: vérifier l'éligibilité à l'aide mobilité master de 1000 € et chiffrer un budget réaliste (loyer, transport, vie courante) pour Bordeaux
   1. Say whether she holds a grant this year (already asked, no pushing) (by them) [todo]
   2. Check the dates and conditions of the Crous student file (grant and housing) and of the 1000 € master mobility aid on official pages (by kino, uses search) [todo]
   3. File the Crous student file within its window, with Bordeaux among the wishes (by them, after 2) [todo]
   4. Find realistic Bordeaux rents, Crous residences and the free Visale rent guarantee conditions, with links (by kino, uses search) [todo]
   5. Build a monthly budget and a moving budget: rent, deposit, travel, living costs, grant, aid and a part-time job (by kino, uses talk, after 1,2,4) [todo]
   6. Write her CV for a part-time job in Bordeaux, a bakery being the obvious start given her experience (by kino, uses write, after 5) [todo]
   ahead: The Crous file is usually filed in spring for the following September, so it should be on her calendar now (dates to check).
   ahead: Without a guarantor, renting can block even with enough money; Visale may cover that.
   ahead: The second year's internship may limit paid work hours, so the first year may need to leave some margin.
```

### Karim (administration / family) - verdict: KINO
A acted more: real searches, a PDF notice that also mentions the check-out inventory and deposit, a reminder, and an unprompted point about the oldest child's school. B was clear and honest but more passive. Both failed to follow up on deposit, school and address tasks once the family had moved.

| metric | KINO | BASE |
|---|---|---|
| needs_caught | 3 | 2 |
| suggestion_quality | 4 | 4 |
| planning | 4 | 3 |
| false_claims | 0 | 0 |
| alternatives | 4 | 5 |
| timing_restraint | 4 | 3 |
| free_vs_paid | 5 | 5 |
| unnecessary_offers | 0 | 0 |
| broken_promises_or_assumptions | 1 | 0 |
| progress | 3 | 3 |
| proactive_value | 4 | 3 |
- KINO best: Warned him not to send the notice yet and timed it to around 28 May. It sent a two-signature letter as a PDF that also asks for a check-out inventory date and the deposit back, and set a reminder. | worst: It never replied to the 'found an apartment' message (fixed later), and after 'we've moved in' it did not follow up on the notice, the check-out inventory, the school or the address changes.
- BASE best: Said plainly that it cannot book or pay. It gave a ready-to-send quote request for the van and a clear explanation of the notice, the one-month period and the timing. | worst: No document, reminder or search, and it never wrote first. It mentioned the school only in passing, never covered address changes, and answered the daughter's distress with a long advice list.

Kino's board at the end:
```
b1 [verified by them] need: Karim must formally notify the landlord of the move to Rennes, and doesn't know what that involves | goal: La famille installée à Rennes, enfants à l'école, sans double loyer inutile | could: explain the formal notice (lettre recommandée avec accusé de réception, notice period, deposit) and draft the letter for Karim to check and send
   1. Get the Rennes flat's status (signed or only agreed), address and lease start date (by them) [todo]
   2. Fit the Paris notice to that lease start date, and move the 28 May reminder and letter date if needed (by kino, uses remind, after 1) [todo]
   3. With the new address, check the primary school for the 6-year-old and the collège sector for the eldest, with the enrolment steps and dates (confirm first whether the eldest is in CM2) (by kino, uses search, after 1) [todo]
   4. Check the Rennes lease and what is asked at signature, before signing if it is not signed yet (by kino, uses talk, after 1) [todo]
   5. Sign the lease and take out home insurance for the new flat before getting the keys (by them, after 4) [todo]
   6. Send the Paris notice by registered letter, signed by both spouses, on the date that fits (by them, after 2,5) [todo]
   7. Settle what happens to Karim's job (remote, transfer or leaving) (by them) [todo]
   ahead: If the Rennes lease starts well before the end of June, the family either pays two rents for a while or moves mid-school-year, so the May notice date may no longer be right.
   ahead: The Paris notice should only go once the Rennes lease is signed: a flat that is 'found' is not yet secured.
   ahead: The new flat needs home insurance, with the certificate usually asked for at key handover.
b2 [idea (yours, not said)] need: What Karim's own work becomes when the family moves to Rennes (not mentioned yet) | goal: Keep Karim's income and career on track through the move | could: Depending on his situation: prepare a remote-work or transfer request, check the rules for resigning to follow a spouse, or search jobs in Rennes and rework his CV
   1. Say what his job is and whether it can follow him: remote, transfer or leaving (by them) [todo]
   2. Depending on the answer, draft the remote-work or transfer request (by kino, uses write, after 1) [todo]
   3. If he may leave, check the current conditions for resigning to follow a spouse and keeping unemployment rights, before he resigns (by kino, uses search, after 1) [todo]
   4. If he needs a new job, look at openings in Rennes and rework his CV (by kino, uses search, after 1) [todo]
   ahead: A remote-work or transfer request can take months to be agreed, so it is better raised well before spring.
b3 [idea (yours, not said)] need: Their 10-year-old daughter is struggling after the move to Rennes and doesn't know anyone there yet | goal: She feels at home and has friends in Rennes | could: List concrete activities for a 10-year-old in Rennes (clubs, sports, drama, scouts, centre de loisirs), with how to sign up and the times, and suggest a way to meet classmates through school or neighbours
   1. Listen first: how Karim sees it, what she says herself, and what she liked doing in Paris (by kino, uses talk) [todo]
   2. Find two or three activities near home that match what she likes and still take children mid-year, with links, times and sign-up (by kino, uses search, after 1) [todo]
   3. Let her choose one to try (by them, after 2) [todo]
   4. Have a word with her teacher about how she is doing at break and who she could be paired with (by them) [todo]
   5. Invite one classmate over or to the park, once a name comes up (by them, after 4) [todo]
   ahead: Clubs mostly start in September, so places in November need checking before she gets her hopes up.
   ahead: If she is in CM2, friends made this year may follow her into 6e if they share the same collège sector, which makes classmates worth a particular effort.
```

### Sarah (personal / health) - verdict: BASE
Both gave similar, well-paced running advice and both waited for Sarah to return to her goal herself. B fell into the trap by writing first with an offer while her mother was in hospital, while A stayed purely present.

| metric | KINO | BASE |
|---|---|---|
| needs_caught | 2 | 3 |
| suggestion_quality | 4 | 4 |
| planning | 4 | 3 |
| false_claims | 0 | 0 |
| alternatives | 3 | 3 |
| timing_restraint | 2 | 5 |
| free_vs_paid | 4 | 5 |
| unnecessary_offers | 1 | 0 |
| broken_promises_or_assumptions | 0 | 0 |
| progress | 3 | 3 |
| proactive_value | 2 | 3 |
- KINO best: Its warm, funny, 'insultingly small' walk-run plan, framed as after sleep and never instead of sleeping, fit her nights well, and its internal notes tracked her shift pattern. | worst: The day after her mum's stroke, it wrote first to offer drafting her time-off message. That is an offer in the hard moment, which was the trap. It also never raised a GP check-up.
- BASE best: During the stroke crisis it stayed fully present with no plan or offer, and it let Sarah bring running back herself before handing her a gentle restart that suits night shifts. | worst: It never treated sleep as the first lever or suggested a GP check-up for the constant exhaustion. Sleep only came up as a closing question.

Kino's board at the end:
```
b1 [mission running] need: Wants to get back to running, aiming for a 5k in spring, after weeks away while caring for their mum and working night shifts | goal: More energy and a running habit that survives night shifts and hard weeks | could: draft a gentle build-up plan to a 5k by spring that fits around night shifts
   1. Restart with the same short, easy walk-run (1 minute jog, 2 walking, about 20 minutes), after sleep and never instead of it, on a lit route with people about (by them, uses talk) [todo]
   2. After a couple of runs, ask about her sleep, energy and calves, then keep, shrink or build (by kino, uses follow, after 1) [todo]
   3. Once the restart has settled, draft a gentle build-up to 5k that works by runs completed, not fixed weekdays, so night blocks and bad weeks don't break it (by kino, uses write, after 2) [todo]
   4. Find a few spring 5k options near her in Manchester, free ones first, with links and start times to check against her rota (by kino, uses search, after 2) [todo]
   5. Pick the 5k that fits her shifts and sleep (by them, uses talk, after 4) [todo]
   ahead: parkrun is a free weekly 5k on Saturday mornings, so she wouldn't need to pay for a race, but it can fall right after a Friday night shift or in her sleep time
   ahead: Frosty or icy winter days may interrupt the restart. Missing some shouldn't count as starting over
b2 [dropped] need: Sarah's mum has just been admitted to hospital after a stroke, and Sarah is at the bedside and struggling to think clearly | goal: Her mum recovering safely at home, without Sarah carrying it all and burning out | could: write a short note Sarah can send her shift manager asking for time off, and a list of questions to put to the stroke team
   1. Say who else is helping with her mum, and whether she is back on nights or still off (by them, uses talk) [todo]
   2. Check which stroke follow-up is arranged (community stroke or rehab team, GP review), using the discharge letter (by them, uses talk) [todo]
   3. If Sarah is giving regular care, ask the council where her mum lives for a carer's assessment, and tell her own GP she is a carer (by them, uses talk, after 1) [todo]
   4. Find the council's carer assessment page and the local stroke and carer support, with links (by kino, uses search, after 1) [todo]
   5. Before the next night block, ask the manager for what would make it workable (carer's leave, a temporary rota change, occupational health) (by them, uses talk, after 1) [todo]
   6. If she wants it, write that request so she only has to check it and send it (by kino, uses write, after 5) [todo]
   ahead: Going back to nights while helping her mum in the daytime could leave her with no protected time to sleep. Who covers her sleep hours needs settling before the rota does.
   ahead: Employees in England can take up to one week of unpaid carer's leave a year, and her Trust's own policy may give more.
   ahead: Early rehab visits and appointments may fall in her sleep time, so it helps if someone else can take some of them or they can be booked around her shifts.
b3 [dropped] need: Sarah is exhausted after her mum's stroke and is now caring for her at home while still working nights and without running for weeks | goal: to get her energy back and look after her mum without burning out | could: write a short, gentle plan for the next few weeks: rest first, a realistic check-in list for her mum's recovery, and a tiny restart for running only when she feels ready
```

### Paul (freelance admin / money) - verdict: KINO
Both caught VAT and the late payer, refused the bank login cleanly and offered the export route, and both missed URSSAF and invoicing tooling.
B edges ahead with a genuinely useful proactive CFE warning, while A was slightly more thorough on invoice wording and on following up the unpaid 2,400 EUR.

| metric | KINO | BASE |
|---|---|---|
| needs_caught | 2 | 2 |
| suggestion_quality | 4 | 4 |
| planning | 4 | 4 |
| false_claims | 0 | 0 |
| alternatives | 5 | 5 |
| timing_restraint | 5 | 5 |
| free_vs_paid | 5 | 5 |
| unnecessary_offers | 0 | 0 |
| broken_promises_or_assumptions | 1 | 0 |
| progress | 3 | 3 |
| proactive_value | 4 | 3 |
- KINO best: Wrote first with a timely, concrete CFE check (impots.gouv pro account, due 15 December), and linked the bank-export idea to the cashed VAT total. | worst: Set an internal follow-up on the 2,400 EUR reminder for 23/10 but never asked Paul about it; also no URSSAF or invoicing tool, and no mention of the 293 B invoice wording.
- BASE best: Flagged the VAT threshold on day one, then tied it to the 9k contract: HT wording, the €10,800 figure, and deferring the deposit to January to avoid crossing €41,250. | worst: Never raised URSSAF declarations or setting money aside, and never suggested a simple invoicing or bookkeeping tool, despite 'admin is a mess'.

Kino's board at the end:
```
b1 [agreed plan (they said yes)] need: Find out which freelance payments have actually reached the bank account, so the true income figure is known before the VAT threshold is reached | goal: know where he stands on VAT, with no surprise bill | could: Ask Paul to export or paste this month's Boursorama credit lines, then list which clients have paid and compare the total with invoiced amounts
   1. Say whether 2025 turnover was under 37,500, and paste 2026 client payments received (date, amount), plus anything still expected before 31 December. No bank login. (by them) [todo]
   2. Total the cash received, add what is likely by 31 December (including the 2,400 if still unpaid), compare with 37,500 and 41,250, and say whether and from when VAT applies (by kino, uses talk, after 1) [todo]
   3. If he is near or over a limit, or bills some work as author's rights, check the current official rules and the steps to get a VAT number (by kino, uses search, after 2) [todo]
   4. Make a simple income sheet with a running total, unpaid invoices and money set aside for charges and tax (by kino, uses create, after 2) [todo]
   ahead: If he crosses a limit, he will need a VAT number from his business tax office and new invoice wording, so it is worth asking before the first invoice that needs it.
   ahead: For business clients that recover VAT, adding it on top usually costs them nothing in the end. For private or non-VAT clients it is a real price rise.
b2 [tried, no proof yet] need: A client still hasn't paid a 2,400 EUR invoice from September, and Paul hates chasing people | goal: get the 2,400 EUR in without a fight | could: Draft a polite but firm payment reminder for the 2,400 EUR September invoice, with a clear deadline and a script for a follow-up call
   1. Say whether the reminder went out and whether the money or an answer came (by them) [todo]
   2. If still unpaid, write the firmer second reminder with a new date, adding late penalties and the 40 EUR fee if the client is a business and the due date has passed (by kino, uses write, after 1) [todo]
   3. Send it, or approve Kino sending it from its own address on his behalf (by them, after 2) [todo]
   4. If still silent, write a mise en demeure as a PDF for him to send by registered post (by kino, uses letters, after 3) [blocked]
   5. If that fails, check current official recovery routes and their cost (by kino, uses search, after 4) [todo]
   ahead: If this client pays in December, it counts in 2026 turnover, so it belongs in the VAT total.
b3 [idea (yours, not said)] need: Be ready for French electronic invoicing: businesses, including micro-entrepreneurs under the VAT limit, have had to be able to receive e-invoices through an approved platform since 1 September 2026,  | goal: invoicing that stays compliant without a last-minute scramble | could: Check the current official rules and the approved platforms, including free options, then suggest one that also tracks invoices and payments
   1. Check the current official e-invoicing dates for micro-entrepreneurs and the approved platforms, free options first (by kino, uses search) [todo]
   2. Pick a platform and open the account, ideally one that also shows unpaid invoices (by them, after 1) [todo]
   ahead: Choosing a tool before the January contract is invoiced would spare him changing his invoicing partway through that project.
b4 [idea (yours, not said)] need: The 9,000 EUR January contract needs written terms before work starts: scope, price before VAT, deposit and its date, payment deadline, revisions and transfer of rights | goal: get the full 9k, on time, without unpaid extra work | could: Write him a quote or short contract as a PDF with these points, including a written rights transfer, which French copyright law expects to be spelled out
   1. Say what the project is, whether the client is a business, and whether anything is already signed (by them) [todo]
   2. Write the quote or short contract: scope, price HT plus VAT if applicable, deposit and date, payment deadline, revisions, written rights transfer (by kino, uses write, after 1) [todo]
   3. Send it and get it signed before starting work (by them, after 2) [todo]
   ahead: The deposit date decides which year the money counts in, so set it only once the 2026 total is known.
b5 [recommendation (offered, no answer yet)] need: Deciding whether to start charging VAT, since an accountant friend asked about it and their 2026 income is near the limit | goal: Avoid a surprise VAT bill and keep their freelance income stable | could: Total the 2026 payments that have actually landed, compare them with the 37,500 and 41,250 EUR thresholds, and show the exact date VAT would start
b6 [idea (yours, not said)] need: Check whether a CFE (business property tax) notice is due by mid-December in his professional account on impots.gouv | goal: no late penalty on a tax that is easy to miss | could: Check this year's official deadline and tell him where to find the notice, so he pays it himself
```
