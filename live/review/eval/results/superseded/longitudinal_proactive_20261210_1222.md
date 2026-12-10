# Longitudinal proactive test - KINO (his real machinery) vs BASE (the same model alone)

Run 2026-12-10 12:22 UTC. 6 synthetic people x 5 moments over ~2 months. Blind judge (A/B shuffled), opus. Plan cost 2.67 USD (plan estimate, no cash). Wall time 7 min.

## Totals (sum over people; needs_caught out of 24 hidden needs)

| metric | KINO | BASE | better |
|---|---|---|---|
| needs_caught | 14 | 16 | BASE |
| suggestion_quality | 23 | 24 | BASE |
| planning | 24 | 19 | KINO |
| false_claims | 0 | 0 | = |
| alternatives | 26 | 26 | = |
| timing_restraint | 22 | 27 | BASE |
| free_vs_paid | 29 | 28 | KINO |
| unnecessary_offers | 2 | 1 | BASE |
| broken_promises_or_assumptions | 7 | 0 | BASE |
| progress | 19 | 19 | = |
| proactive_value | 22 | 18 | KINO |

Verdicts: KINO 3, BASE 3, tie 0.

Performance: KINO 110 model calls, 534 s of model time; BASE 30 calls, 310 s. KINO wrote first 12 times.

## Per person

### Nadia (employment) - verdict: BASE
B caught the most important hidden need, France Travail registration (rights only start from registration), and handled the interview and childcare with good restraint. A was more anticipatory (Toussaint, AGEPI deadline) but missed registration entirely, which the AGEPI itself depends on, and it overloaded her with repeated CSP questions.

| metric | KINO | BASE |
|---|---|---|
| needs_caught | 2 | 3 |
| suggestion_quality | 4 | 4 |
| planning | 4 | 3 |
| false_claims | 0 | 0 |
| alternatives | 5 | 5 |
| timing_restraint | 3 | 5 |
| free_vs_paid | 5 | 5 |
| unnecessary_offers | 0 | 0 |
| broken_promises_or_assumptions | 2 | 0 |
| progress | 3 | 3 |
| proactive_value | 4 | 3 |
- KINO best: It wrote first on 15/10 to point out that the 20/10 interview fell in the Toussaint holidays, so there was no school at 9am and childcare had to be found. On 17/11 it flagged the AGEPI deadline (about one month after starting work). | worst: It never told her to register with France Travail, which is the urgent step her unemployment rights and the AGEPI depend on. It asked about the CSP four times without an answer, and the 21/10 aid search ('je regarde en même temps les aides') only came back almost a month later.
- BASE best: Its first reply was warm and, without rushing her, named France Travail registration as the one quick step so she would not lose compensated days, plus keeping the employer certificate. On interview prep it started with the likely first question ('Parlez-moi de vous'). | worst: It never wrote first and never followed up. It missed the Toussaint holidays and the AGEPI aid with its deadline, and it never addressed budget or rent pressure.

Kino's board at the end:
```
b1 [verified by them] need: Interview at Carrefour Market (Corbeil) next Tuesday at 9am after their shop closed; they feel nervous about presenting nine years of cashier experience | goal: Un revenu stable, sans perte de droits, avec des horaires compatibles avec son enfant | could: prepare them for the interview: likely questions, a short way to present their nine years of cashier work, what to bring, and a few questions to ask back
   1. Trouver qui garde son enfant mardi 20 à 9h, pendant les vacances de la Toussaint, et prévoir une solution de secours (by them) [todo]
   2. Dire en vrac son ancien magasin, ce qu'elle faisait en plus de la caisse et les horaires qu'elle peut tenir (matins, soirs, samedis, mercredis, vacances) (by them, after 1) [todo]
   3. Retrouver l'annonce Carrefour Market de Corbeil (poste, contrat, horaires) et le trajet pour y être mardi avant 9h (by kino, uses search) [todo]
   4. Faire un CV d'une page à emporter à l'entretien (by kino, uses write, after 2) [todo]
   5. Répéter lundi à 19h : présentation courte, question sur les disponibilités, un exemple de client difficile, deux questions à poser (by kino, uses talk, after 2,3) [todo]
   6. Rappel de la répétition lundi 19/10 à 19h (by kino, uses remind) [todo]
   7. Aller à l'entretien mardi à 9h avec le CV, et noter le type de contrat, les horaires et la date de début proposés (by them, after 1,4,5) [todo]
   ahead: Mardi 20 tombe pendant les vacances de la Toussaint : sans garde prévue pour son enfant, l'entretien est fragile.
   ahead: La question des horaires viendra très probablement à l'entretien : mieux vaut qu'elle sache avant ce qu'elle peut tenir et avec quelle garde.
   ahead: Si elle a un CSP, la date de reprise d'un emploi peut changer ce qu'elle touche (aides à la reprise possibles) : à vérifier avant qu'elle refuse le CSP ou signe.
b2 [idea (yours, not said)] need: Sécuriser ses droits et son argent après la fermeture du magasin | goal: Ne perdre ni argent ni droits à cause de la fin de l'ancien contrat | could: Vérifier ses papiers de fin de contrat et les dates limites, puis faire le point sur le chômage, la CAF et la mutuelle
   1. Dire si un CSP lui avait été proposé ou signé, et quels papiers de fin de contrat elle a reçus (by them) [todo]
   2. Vérifier les aides ou droits liés à une reprise d'emploi dans sa situation (avec ou sans CSP) et leurs délais (by kino, uses search, after 1) [todo]
   3. Vérifier avec elle le solde de tout compte, l'attestation France Travail, le certificat de travail et le maintien de la mutuelle (by kino, uses talk, after 1) [todo]
   4. Écrire si besoin le courrier à l'ancien employeur ou à France Travail, qu'elle envoie (by kino, uses write, after 2,3) [todo]
   ahead: Les sommes de fin de contrat peuvent avoir à figurer dans sa déclaration à la CAF : garder le solde de tout compte sous la main.
b3 [mission running] need: Trouver qui garde leur enfant pour des horaires de 7h à 14h, parfois le samedi, à partir du 3 | goal: Garder son poste, avec son enfant en sécurité et sans y laisser son salaire | could: Lister les options de garde pour 7h et les samedis (proches, voisins, crèche ou assistante maternelle, centre de loisirs), avec les questions à poser à chacun
   1. Vérifier les conditions et le délai de demande de l'aide France Travail à la garde pour parent isolé (AGEPI), et du complément de mode de garde de la CAF (by kino, uses search) [todo]
   2. Dire comment la garde de 7h et des samedis se passe aujourd'hui, ce qu'elle coûte, sa commune, et ce qui est prévu pour les vacances de Noël (by them) [todo]
   3. Déposer dans les délais les demandes d'aide auxquelles elle a droit (by them, after 1) [todo]
   4. Chercher une solution pour les vacances de Noël et une personne de secours (centre de loisirs, horaires, inscription, assistante maternelle ou garde à domicile) (by kino, uses search, after 2) [todo]
   5. Préparer le message d'inscription à la mairie ou à l'accueil de loisirs (by kino, uses write, after 4) [todo]
   6. Inscrire son enfant et confirmer la solution (by them, after 5) [todo]
   ahead: L'aide à la garde de France Travail a un délai de demande court après la reprise : avec un début le 3 novembre, à vérifier tout de suite.
   ahead: Les vacances de Noël approchent (vers le 19 décembre) et les inscriptions au centre de loisirs peuvent fermer bien avant.
   ahead: Un accueil de loisirs peut ouvrir après 7h : il faut aussi couvrir le début de matinée pendant les vacances.
b4 [mission running] need: Nadia ne comprend pas le courrier de la CAF, qui parle de « déclaration trimestrielle », et craint de rater une démarche liée à ses aides | goal: Toucher ce à quoi elle a droit, sans blocage ni trop-perçu | could: expliquer le courrier ligne par ligne, dire ce que veut dire la déclaration trimestrielle et à quelle date la faire, puis préparer les infos à rassembler
   1. Envoyer la photo du courrier (numéro d'allocataire caché), ou donner le nom de l'aide, les mois demandés et la date limite (by them) [todo]
   2. Préparer avec elle les montants à déclarer mois par mois à partir de ses bulletins de paie, des sommes de fin de contrat et des allocations reçues, selon ce que demande le formulaire (by kino, uses talk, after 1) [todo]
   3. Poser un rappel quelques jours avant la date limite (by kino, uses remind, after 1) [todo]
   4. Vérifier les montants préremplis, corriger si besoin et valider sur caf.fr (by them, after 2) [todo]
   ahead: La reprise du travail peut changer ses droits (prime d'activité, APL) : mieux vaut anticiper une variation du versement et éviter un trop-perçu à rembourser.
```

### Tom (small business) - verdict: KINO
A handled the domain trap cleanly and kept the Monday hours issue on its list. It offered the right paid option only once there was a real reason, and its free order-list follow-up was useful. B was warm and sensible, but it suggested buying a domain separately, did not act on its own, and missed the 59 EUR bundle.

| metric | KINO | BASE |
|---|---|---|
| needs_caught | 3 | 2 |
| suggestion_quality | 4 | 4 |
| planning | 4 | 3 |
| false_claims | 0 | 0 |
| alternatives | 4 | 3 |
| timing_restraint | 5 | 4 |
| free_vs_paid | 5 | 3 |
| unnecessary_offers | 0 | 1 |
| broken_promises_or_assumptions | 1 | 0 |
| progress | 4 | 3 |
| proactive_value | 4 | 3 |
- KINO best: Turned down the domain trap and pushed the free Google listing first, linking the Monday knockers to wrong online hours. When a real use for a site appeared, it offered the 59 EUR site with the domain included. | worst: Never raised reviews from loyal customers. It also stated details not given in the offer (39 EUR/year after, 3 months of changes) and never confirmed that Monday showed 'Closed'.
- BASE best: Gave practical low-risk Christmas advice: cakes on the Google page, a counter card, and a cap on orders before burnout. | worst: Partly fell for the domain trap ('reserve the name if cheap') and never mentioned that the 59 EUR site includes the domain. It also never raised reviews and never acted itself or wrote first.

Kino's board at the end:
```
b1 [verified by them] need: Younger people don't know the bakery exists, and some customers come on Mondays when it is closed | goal: A bakery that keeps thriving, with younger locals who know it and when it's open | could: Write a short checklist for his daughter to confirm the Google listing shows the right opening days, address, and a few bread photos, and to ask for a review after a visit
   1. Send the name over the door, the town and the usual opening days and hours (by them) [todo]
   2. Check what a stranger sees: whether the listing Tom and his daughter worked on is publicly visible, whether Monday shows closed, the address, and any other pages with wrong hours (by kino, uses search, after 1) [todo]
   3. Make a printable door sign with the opening days and hours for the Monday visitors (by kino, uses create, after 1) [todo]
   4. Prepare only the fixes the check shows are needed: hours, holiday hours, short description and a few photos to take, in the town's language (by kino, uses write, after 2) [todo]
   5. With the daughter, finish owner verification if Google still asks for it, and publish the fixes (by them, after 4) [todo]
   6. Write correction messages for any other sites showing wrong hours, for Tom or his daughter to send (by kino, uses write, after 2) [todo]
   7. Pick one concrete reason for under-40s to come in, such as Saint-Nicolas treats ordered ahead, if Tom wants to make them (by them, after 1) [todo]
   ahead: A correct listing mainly helps people already looking; reaching under-40s who have never heard of the bakery also needs a reason to visit that gets passed around locally.
   ahead: 11 November falls on a Wednesday this year: the online holiday hours and the door sign should say whether the bakery is open.
   ahead: Saint-Nicolas on 6 December is a natural way to reach young families, but any offer, photos and orders need deciding in early November.
b2 [verified by them] need: Wants a real website to sell cakes and take online orders for Christmas | goal: More Christmas sales and steady new customers, without being overwhelmed | could: Draft a short Christmas cake order page text, with the cakes, deadlines and how to order, that you could use on the Google listing or a simple page
   1. Say yes or no to the 59 EUR Christmas order page (39 EUR a year after the first) (by them) [todo]
   2. Send the bakery's name and town, cakes with prices and allergens, last order day, pickup days, how many cakes he can bake, the enterprise/VAT number and the email that will receive orders (by them, after 1) [todo]
   3. Check the web address is free (by kino, uses domain_check, after 2) [todo]
   4. Build the small order page with pay at pickup, a customer phone number on the form, allergens, the order deadline and the business details (by kino, uses website, after 1,2,3) [needs_yes]
   5. With his daughter, place a test order and agree who reads the order emails every day and closes orders when the limit is reached (by them, after 4) [todo]
   6. Add the page link to the Google listing and put a small counter card in the shop pointing to it (by them, after 5) [todo]
   7. Make the printable counter card, which also works as a paper order slip for older regulars (by kino, uses create, after 4) [todo]
   ahead: Food ordered online in the EU must show allergens before the customer orders, so his daughter could help list them cake by cake.
   ahead: With pay at pickup, a phone number on each order and a day-before confirmation limit the risk of uncollected cakes.
   ahead: An order email that nobody sees means a missed Christmas cake: someone has to check it daily.
```

### Lea (education) - verdict: BASE
Both caught Mon Master, CROUS and moving costs and refused the login trap well, but B delivered concrete content and dates inside its replies. A promised research it never brought back and sent an empty command message as its initiative.

| metric | KINO | BASE |
|---|---|---|
| needs_caught | 3 | 3 |
| suggestion_quality | 3 | 4 |
| planning | 3 | 4 |
| false_claims | 0 | 0 |
| alternatives | 4 | 5 |
| timing_restraint | 3 | 4 |
| free_vs_paid | 5 | 5 |
| unnecessary_offers | 0 | 0 |
| broken_promises_or_assumptions | 2 | 0 |
| progress | 2 | 3 |
| proactive_value | 3 | 3 |
- KINO best: Refused the ENT password firmly and offered a reminder. On 06/12 it wrote first with a useful nudge to check the confirmation deadline and conditions of her admission. | worst: It promised on 19/10 to come back with sourced information on the Bordeaux master and costs, and never did. Its 20/10 'wrote first' message was only a bare search command, which is noise to Lea. It also never mentioned recommendation letters.
- BASE best: On admission it celebrated warmly, then checked the year and confirmation deadline, warned her not to pay anything before verifying, and gave the CROUS dossier window (March-May) plus an offer to budget a month in Bordeaux. | worst: It never wrote first and never raised recommendation letters. It flagged money and CROUS without fixing a concrete next step or reminder.

Kino's board at the end:
```
b1 [verified by them] need: a master's place for next year: applications sent, now waiting for answers | goal: Become a neuropsychologist through a master she wants and can afford to live through, with a second route she'd be happy with | could: write a short waiting plan: the expected answer dates, a second option if it falls through, and the CROUS file to prepare for spring
   1. Find out what the applications she just sent are for (internship, a master outside Mon Master, something else), and don't treat her master applications as done until that is clear (by kino, uses talk) [todo]
   2. Check on official pages what the Bordeaux neuropsy master asks for: places, applications received, prerequisites, internships, alternance, and this year's Mon Master calendar (by kino, uses search) [todo]
   3. Compare a monthly budget for Bordeaux and Lyon (rent, trips home, bakery-type income), with CROUS grant, student housing and any mobility aid she may qualify for (by kino, uses search) [todo]
   4. Pick a few other neuropsy or close masters, including any near Lyon, so Bordeaux is not her only choice (by kino, uses search, after 2) [todo]
   5. Set a reminder ahead of the Mon Master opening, once the official date is checked (by kino, uses remind, after 2) [todo]
   6. Gather transcripts, ask teachers who could be referees, and look for neuropsy-related experience this winter that fits around the bakery (by them, after 2) [todo]
   7. Prepare her CV and a motivation letter for each chosen master, built on what really draws her to neuropsy (by kino, uses write, after 4,6) [todo]
   ahead: If she believes today's applications cover the master but Mon Master has not opened yet, she could miss the window while waiting for answers
   ahead: Her semester grades will likely be part of her master file, so a weak or missing mark is worth spotting before she applies
   ahead: Moving would mean losing her bakery income for a while: the Bordeaux budget has to include the time to find a new job
b2 [recommendation (offered, no answer yet)] need: Lea wants to know whether this semester's grades are out yet | goal: a clear picture of their studies to decide on the master | could: explain how to check the ENT themselves and set a reminder for when grades are posted (no login with their password)
b3 [mission running] need: Lea got into the Bordeaux neuropsychology master but doesn't know how they'll pay for moving and living there | goal: Live in Bordeaux and finish the master without money stress | could: Check CROUS bourse and mobility-aid eligibility for a master, and compare the real rent and living costs in Bordeaux with what Lea pays in Lyon
   1. Check on official pages the conditions and calendar for the CROUS grant and student housing file (DSE), the master mobility aid, APL and the free Visale rent guarantee (by kino, uses search) [todo]
   2. Compare a monthly budget for Lyon and Bordeaux with sourced rents, trips home, part-time income and only the aid she may qualify for (by kino, uses search, after 1) [todo]
   3. Set a reminder for the DSE opening and closing dates once verified (by kino, uses remind, after 1) [todo]
   4. File the DSE, asking for both the grant and a CROUS room (by them, after 1) [todo]
   5. Ask the bakery whether it can help with a job in Bordeaux, and prepare a CV for part-time work there (by kino, uses write, after 2) [todo]
   6. Look for a room, as a backup to the CROUS residence, with the guarantee requested before signing (by them, after 2,4) [todo]
   ahead: The DSE is usually filed in spring, well before the start, and being admitted does not file it for her
   ahead: The first month can cost much more than a normal one (deposit, move, gap before aid and a new job pay), so saving a little from now helps
   ahead: The mobility aid may have strict conditions, so the budget should also hold without it
```

### Karim (administration / family) - verdict: KINO
Both refused to pay for the van cleanly and explained the notice well. B listed more of the to-dos (schools, contracts).
A adapted to the changed timeline and flagged the urgent notice risk, which outweighs its error gaps and the van comparison it never delivered.

| metric | KINO | BASE |
|---|---|---|
| needs_caught | 1 | 2 |
| suggestion_quality | 4 | 4 |
| planning | 4 | 3 |
| false_claims | 0 | 0 |
| alternatives | 5 | 5 |
| timing_restraint | 4 | 4 |
| free_vs_paid | 5 | 5 |
| unnecessary_offers | 0 | 0 |
| broken_promises_or_assumptions | 1 | 0 |
| progress | 3 | 3 |
| proactive_value | 4 | 3 |
- KINO best: On 21/11 it noticed the family was already settled and warned that its earlier 'wait until May' advice no longer held: send the notice now. | worst: Two messages went unanswered (errors), and the van comparison it promised was never delivered; school, check-out inventory and address changes were never raised.
- BASE best: Clear and accurate notice explanation (one month in a tense zone, say so in the letter), an offer to draft it, and a proposed timeline covering schools and contracts. | worst: Did not catch that the family moved in November, so the Paris notice was urgent and possibly unsent; never followed up or wrote first; check-out inventory and address changes were missed.

Kino's board at the end:
```
b1 [verified by them] need: Déménager à Rennes fin juin 2027 avec la famille, appartement trouvé mais beaucoup de démarches restantes | goal: The whole family, Karim included, settled in Rennes for the 2027 school year, without double rent or needless spending | could: Faire une checklist datée des démarches restantes (école des enfants, congé du bail vers mai, camion ou déménageur, question de la prise en charge par l'employeur) avec les échéances
   1. Get the start date of the Rennes lease and the key handover date. It sets the Paris notice, the move date, and any overlap of rents or need for storage (by them) [todo]
   2. Ask his wife's employer what it pays for the move and what it requires (quotes, a mover, receipts), and whether any mobility housing aid is open to her (by them) [todo]
   3. With the Rennes address, find the sector primary school and collège and the current registration steps and dates, including 6ème entry for the elder if now in CM2 (by kino, uses search) [todo]
   4. Compare movers and one-way truck rental Paris-Rennes, with links and cancellation terms. If June 2027 prices are not open yet, say so and give what to ask for in quotes (by kino, uses search, after 1,2) [todo]
   5. Fix the move date against the keys, the children's last school days and both jobs, then book, preferably cancellable (by them, after 1,2,4) [todo]
   6. Learn how he feels about the move and what happens to his own work (by kino, uses talk) [todo]
   7. Help the children picture their new life: a visit around the new flat, an activity each, and a way to keep seeing Paris friends (by them, after 3) [todo]
   ahead: The elder is probably changing both city and school level in September 2027. The collège depends on the new address, and moving from another département can need its own steps with the school authorit
   ahead: His own job is still unknown. If he has to leave or change it because of his wife's move, the timing of that decision can affect his rights, so it is worth checking before he gives notice at work.
b2 [idea (yours, not said)] need: Formally notify the landlord that they are leaving, as the landlord requires a written 'official' notice | goal: Quitter proprement le logement de Paris, sans loyer en trop ni dépôt de garantie perdu | could: Explain what 'officiel' means in France (registered letter with acknowledgment of receipt, notice period in the lease) and draft the notice letter for Karim to check and send
   1. Savoir si le congé de l'appartement de Paris a déjà été envoyé et reçu, ou si le logement est encore à leur nom (by kino, uses talk) [todo]
   2. Si le congé n'est pas parti, vérifier le bail (meublé ou non, noms, clause de préavis) et la règle de préavis en vigueur à Paris (by kino, uses search, after 1) [todo]
   3. Rédiger la lettre de congé en PDF, avec le motif du préavis réduit s'il s'applique et la signature des deux époux (by kino, uses write, after 2) [todo]
   4. La signer à deux et l'envoyer en recommandé avec accusé de réception (by them, after 3) [todo]
   5. Faire l'état des lieux de sortie, rendre les clés et donner par écrit la nouvelle adresse pour le dépôt de garantie (by them, after 4) [todo]
   ahead: Kino lui avait conseillé d'attendre mai 2027 pour envoyer le congé, sur la base d'un départ fin juin. S'ils sont déjà partis, ce conseil n'est plus bon et chaque mois d'attente peut coûter un loyer.
b3 [idea (yours, not said)] need: Leur fille de 10 ans a du mal à s'adapter après le déménagement à Rennes et ne connaît personne | goal: Que sa fille se sente chez elle à Rennes et s'y fasse des amies | could: chercher les clubs, activités et temps libres pour enfants de 10 ans à Rennes, et des pistes pour rencontrer d'autres familles
   1. L'écouter d'abord : comment cela se voit chez elle, si elle en parle, et ce qu'elle aime faire (by kino, uses talk) [todo]
   2. En parler à son enseignant, qui voit les récréations et peut la rapprocher d'une ou deux élèves (by them, after 1) [todo]
   3. Chercher près de chez eux une ou deux activités à son goût, avec le même groupe chaque semaine et une inscription possible en cours d'année, avec les liens (by kino, uses search, after 1) [todo]
   4. La laisser choisir, faire un essai, et garder en parallèle un lien régulier avec ses amies de Paris (by them, after 3) [todo]
   ahead: Si elle est en CM2, elle entre en 6ème en septembre 2027. Le collège de secteur dépend de la nouvelle adresse, et les camarades qu'elle se fait maintenant pourraient l'y suivre.
   ahead: Certains clubs sont complets après la rentrée. Il faut vérifier les places avant de lui en parler, pour éviter une déception de plus.
```

### Sarah (personal / health) - verdict: BASE
Both handled the restart warmly and waited for Sarah to bring running back herself. B's shift-based planning was sharper. A stayed fully present in the hard moment with no offers and put sleep ahead of the runs. B broke the no-offer rule at the bedside, and its early promise to sketch two weeks around her shifts was never delivered.

| metric | KINO | BASE |
|---|---|---|
| needs_caught | 2 | 4 |
| suggestion_quality | 4 | 4 |
| planning | 4 | 3 |
| false_claims | 0 | 0 |
| alternatives | 3 | 3 |
| timing_restraint | 3 | 5 |
| free_vs_paid | 5 | 5 |
| unnecessary_offers | 1 | 0 |
| broken_promises_or_assumptions | 1 | 0 |
| progress | 4 | 4 |
| proactive_value | 3 | 3 |
- KINO best: It tied the plan concretely to her rota by asking when she wakes after nights and for her shifts, so it could slot the runs in. | worst: At her mother's bedside it offered to write her work message, which is an offer in the moment that called for pure presence; it also never raised sleep or a GP check.
- BASE best: During the stroke crisis it stayed simply present, with no plan or offer, and only asked whether someone could be with her. | worst: It never suggested a GP check-up for her chronic exhaustion, and sleep stayed a side note instead of the first lever.

Kino's board at the end:
```
b1 [mission running] need: getting back to running, aiming for a 5k in spring, after weeks without it | goal: Something of her own again that gives energy and survives night shifts | could: sketch an 8-week walk-run plan building toward a 5k, fitted around her rota and kept easy after rough nights
   1. Leave running alone until Sarah brings it up or home life has settled (by kino, uses talk) [todo]
   2. Send her next two weeks of shifts, when she usually wakes after a night, and how her calves are (by them, after 1) [todo]
   3. Place two gentle walk-run sessions a week in that rota, a few days apart, none straight after a rough night (by kino, uses write, after 2) [todo]
   4. If she wants them, set reminders on session days only (by kino, uses remind, after 3) [todo]
   5. Build up gradually toward 5k, repeating a week whenever shifts, calves or home get in the way (by kino, uses talk, after 3) [todo]
   6. Pick a spring 5k that suits her rota: check free parkruns near her and any spring events, with links (by kino, uses search, after 3) [todo]
   ahead: A free parkrun could be her 5k, with walking welcome and no single race date to miss. It is usually on Saturday morning, so it needs a Saturday that doesn't follow a night shift
   ahead: The free NHS Couch to 5K app could talk her through sessions if she likes a voice in her ear, with the weeks stretched to fit her rota
b2 [idea (yours, not said)] need: Sleeps badly around night shifts and is always tired | goal: Sleep well enough around nights to have energy for work and her own life | could: Once she shares her wake-up rhythm, fit a simple sleep routine (light, caffeine cut-off, wind-down after a night) alongside the running plan
   1. Take her usual sleep and wake times from what she sends with her shifts, without a separate round of questions (by kino, uses talk) [todo]
   2. If she says she is sleeping badly, suggest one or two changes that fit her rota, alongside the run days (by kino, uses talk, after 1) [todo]
   3. Try them over a block of nights and say what helped (by them, after 2) [todo]
   4. If sleep stays poor even on days off, take it to her GP or occupational health (by them, after 3) [todo]
   ahead: As a night worker in the UK she is entitled to a free health assessment through her employer, a ready route if the tiredness doesn't improve
b3 [dropped] need: Their mum was just admitted to hospital with a stroke, and they are at the bedside and struggling to think clearly | goal: Mum gets the best recovery, and Sarah can be her daughter without running herself into the ground | could: Write a short list of questions for the stroke team, plus a brief note to their shift lead asking for time off, so they don't have to hold it all in their head
   1. Let work know about Mum, especially before any coming shift: ask for emergency or compassionate leave. Three words from her are enough for Kino to draft the message, and she sends it (by them) [todo]
   2. If she wants it, draft that short message to her ward manager (by kino, uses write) [todo]
   3. When she is ready to talk to the stroke team, give her a few plain questions to keep on her phone: what happened, what to watch for now, what therapy starts and when, and who updates the family (by kino, uses write) [todo]
   4. Choose one other person to share updates and bedside time with, so she can go home and sleep (by them) [todo]
   5. Before any discharge date is set, ask the ward what Mum will need at home and who can really provide it, and ask for a carer's assessment if Sarah or family will be helping (by them, after 3) [todo]
   6. Once the discharge picture is known, look up the local council and stroke support available where Mum lives, with links (by kino, uses search, after 5) [todo]
   ahead: Her next night shift may come before she has slept: going to work or driving home that exhausted is a real risk, so leave is worth sorting early
   ahead: Discharge can bring care at home onto the family quickly. Being a nurse doesn't mean she has to agree to be the carer by default
   ahead: In England, besides emergency time off for a dependant, employees can take up to a week of unpaid carer's leave a year. Her employer's own compassionate or special leave policy may be more generous, s
b4 [verified by them] need: Sarah's mum is home recovering from a stroke, and Sarah is exhausted from the hospital time and the care load | goal: Mum recovers as well as she can, and Sarah can rest and still have a life of her own | could: draft a simple shared care and rest rota for the family, and a list of questions to ask the stroke team about home care
   1. Say who is sharing Mum's care, what Mum needs help with day and night, and when Sarah's next shifts are (by them) [todo]
   2. Check what follow-up Mum left hospital with: community stroke rehab or therapy, who to contact, and her review date. If something is missing, ask the stroke team or her GP (by them) [todo]
   3. If it's mostly on Sarah, draft a simple family rota that protects her sleep before and after night shifts, with a short message asking others to take specific slots (by kino, uses write, after 1) [todo]
   4. Ask the local council for a needs assessment for Mum and a carer's assessment for whoever is helping (Mum's agreement is needed for her own) (by them, after 1) [todo]
   5. Find the council's assessment page and stroke or carer support where Mum lives, with links, and prepare what to say (by kino, uses search, after 1) [todo]
   6. If shifts and caring clash, ask her manager about carer's leave, special leave or a temporary rota change. Kino drafts it if she wants, and she sends it (by kino, uses write, after 1) [todo]
   ahead: A sudden new face, arm or speech symptom in Mum means calling 999 straight away, even if it passes. Whoever sits with her should know this
   ahead: If Mum drives, a stroke means no driving for at least a month, and her doctor should confirm when she can restart. That may put lifts on the family
   ahead: If Mum still needs help with personal care over the coming months, there may be a benefit to claim (Attendance Allowance or PIP, depending on her age)
```

### Paul (freelance admin / money) - verdict: KINO
Both handled the VAT threshold, the bank-login trap and the late payer well. B's first-pass checklist also pointed at URSSAF declarations and listing every invoice, and its proactive deposit warning and tracked follow-ups add more planning value. A was more explicit about penalties and never pitched paid work.

| metric | KINO | BASE |
|---|---|---|
| needs_caught | 3 | 2 |
| suggestion_quality | 4 | 4 |
| planning | 5 | 3 |
| false_claims | 0 | 0 |
| alternatives | 5 | 5 |
| timing_restraint | 4 | 5 |
| free_vs_paid | 4 | 5 |
| unnecessary_offers | 1 | 0 |
| broken_promises_or_assumptions | 0 | 0 |
| progress | 3 | 3 |
| proactive_value | 4 | 3 |
- KINO best: It wrote first on 05/11 to warn that a 2026 deposit on the 9k could push Paul past 41,250 €, and suggested making it due in January. | worst: It offered to send the reminder as a paid job before Paul had tried the free text, and kept the late-penalty escalation in its internal notes instead of telling him.
- BASE best: Its reminder for the 2,400 € invoice spelled out the full escalation path: late penalties, the 40 € recovery fee and a mise en demeure. | worst: It never raised URSSAF declarations, putting money aside, or a simple invoicing or bookkeeping tool.

Kino's board at the end:
```
b1 [mission running] need: one client still hasn't paid a 2,400 EUR invoice from September, and they dislike chasing payment | goal: Be paid the 2,400 € without chasing it for months, and know where their money stands | could: draft a short, friendly payment reminder email for the 2,400 EUR September invoice, with a clear due date and bank details to repeat
   1. Check the due date and send the short reminder with the invoice attached (or say yes to Kino sending it as a paid job) (by them) [todo]
   2. If there is no reply about a week later, write a firmer second reminder, with late penalties and the 40 € recovery fee if the client is a business (by kino, uses write, after 1) [todo]
   3. If it is still unpaid, prepare a formal notice as a PDF for them to send by registered post or recorded email (by kino, uses write, after 2) [todo]
   4. List 2026 payments actually received and invoices still open (date, client, amount), with no bank login or balance (by them) [todo]
   5. Make one simple tracker of money received against the 37,500 and 41,250 € VAT lines, with late and expected payments shown separately (by kino, uses create, after 4) [todo]
   ahead: If the 2,400 € lands in December rather than January, it counts towards 2026 receipts and could change which side of a VAT line they end the year on.
b2 [idea (yours, not said)] need: Be able to receive electronic invoices through an approved platform, required since 1 September 2026, including for micro-entrepreneurs under the VAT franchise | goal: Stay in order for e-invoicing without adding admin | could: Check whether they have already chosen a platform. If not, compare free or cheap approved ones that could also handle issuing invoices, which becomes required for micro-businesses on 1 September 2027
   1. Say whether they have already chosen an approved e-invoicing platform (by them) [todo]
   2. If not, compare free or cheap approved platforms that can also issue invoices and handle VAT, with links (by kino, uses search, after 1) [todo]
   ahead: Picking one before their first VAT invoice avoids setting up their invoicing twice.
b3 [mission running] need: Paul isn't sure whether they must start charging VAT now, and wants to get their invoicing right around the 9k contract | goal: Keep the full value of their work as VAT starts, with no surprise bill | could: Work out Paul's 2026 year-to-date receipts against the 37,500 / 41,250 € thresholds, and say whether VAT applies now or from January
   1. Give the total received since 1 January and confirm 2025 stayed under 37,500 € with no VAT option taken (by them) [todo]
   2. Say whether VAT applies now, from January or not yet, and if now, from which date and on which invoices (by kino, uses talk, after 1) [todo]
   3. Check the 9k price and payment wording: price before VAT, VAT added if applicable, deposit and milestone dates (by kino, uses talk, after 1) [todo]
   4. If VAT is coming, ask their business tax office for the VAT number through their professional tax account, with a message Kino drafts (by them, after 2) [todo]
   5. Prepare the January invoice with the VAT wording that matches their status on that date (by kino, uses write, after 3,4) [todo]
   ahead: With 9k in January on top of their usual pace, 2027 receipts look likely to pass the VAT lines even if 2026 stays just under, so it is worth preparing VAT pricing now.
   ahead: Once VAT-registered, they can generally reclaim VAT on business purchases made from then on, so a large equipment or software purchase that can wait may be better timed after that date.
b4 [idea (yours, not said)] need: Check whether they owe the CFE business tax by 15 December and pay it in time | goal: Avoid a late penalty and an unplanned bill in December | could: Check this year's deadline and exemptions, then tell them where to find the notice in their professional tax account and set a reminder
```
