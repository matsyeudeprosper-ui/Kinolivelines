"""kino_catalogue.py (2026-12-10, owner-approved commercial model: "Talk free. Pay for work.")

The owner's service catalogue and starting reference prices (EUR), as DATA for Kino's commercial judgement - not a price list
he must recite. He adapts every price (country, workload, urgency, risk, value, relationship, past outcomes) and prices new
assignments that are not listed. The code only holds what must never move: a paid job is never quoted at an expected loss
(kino_economy.quote_breakdown), helpers' pay is never cut, and a service whose status is not "live" is never sold.

Fields per service:
  eur        the owner's starting reference (the "+" ones are "from")
  unit       one | week | month | year | hour
  status     live  = operational and verified, may be offered
             later = not yet reliably deliverable (phone, physical, operator, monitoring engines...) - never sold yet
  exec_usd   expected AI work, plan-equivalent USD (measured on 17 booked jobs, 60 d to 12-10: small 1.6-2.9, site change
             4.3, drawings 4.8-9.2) - the price check allocates it at the plan's real rate, it is not cash
  scope      what the price covers; for recurring services the frequency, volume and resource limits (no unlimited obligation)
  blocker    why a "later" service is not sold yet
  own_eur    real cash the service always costs (the domain year inside the site offer: 15 USD/year, owner-confirmed 12-09)
The table is public commercial information (no member data). Activation changes are recorded in the private roadmap.
"""
import os, time

HERE = os.path.dirname(os.path.abspath(__file__))

S, M, L, XL = 2.0, 4.5, 9.0, 20.0          # effort classes, plan-equivalent USD of AI work (see header)
EFFORT = {"petit": S, "small": S, "moyen": M, "medium": M, "gros": L, "large": L, "tres gros": XL, "xl": XL}


def _s(key, cat, en, fr, eur, unit="one", status="live", exec_usd=S, scope="", blocker="", plus=False, helper=False, own_eur=0.0):
    return {"key": key, "cat": cat, "en": en, "fr": fr, "eur": eur, "unit": unit, "status": status, "exec_usd": exec_usd,
            "scope": scope, "blocker": blocker, "plus": plus, "helper": helper, "own_eur": own_eur}


_PHONE = "no telephone line yet"
_FIELD = "needs the helper network live and verified in the customer's area (presence check, pay, proof)"
_OPER = "human operators not recruited/verified yet"
_WATCH = "needs a scheduled monitoring engine with verified delivery"

CATALOGUE = [
    # ---- personal assistant missions
    _s("phone_call", "personal", "Make a phone call", "Passer un appel", 3.99, status="later", blocker=_PHONE),
    _s("appointment", "personal", "Arrange an appointment (online or by email)", "Prendre un rendez-vous (en ligne ou par mail)", 2.99,
       scope="one appointment booked through an online booking page or by email; no phone"),
    _s("cancel_subscription", "personal", "Cancel a subscription", "Résilier un abonnement", 4.99, status="later",
       blocker="needs the member's own account access through a safe, consented path (no password sharing)"),
    _s("chase_response", "personal", "Chase an overdue response", "Relancer une réponse en retard", 3.99,
       scope="up to 2 written follow-ups over 10 days, by email or web form"),
    _s("complaint", "personal", "Handle a customer service complaint", "Gérer une réclamation", 7.99, exec_usd=M,
       scope="the written complaint, sent, and up to 3 follow-ups over 3 weeks; escalation letter included"),
    _s("online_form", "personal", "Complete and submit an online form", "Remplir et envoyer un formulaire en ligne", 4.99,
       scope="one form the member authorises, with their data; no account creation on their behalf without their yes"),
    _s("admin_procedure", "personal", "Manage an administrative procedure", "Gérer une démarche administrative", 14.99, exec_usd=L,
       scope="one procedure end to end: what is needed, documents checklist, forms, sending, follow-up for 30 days"),
    _s("journey", "personal", "Find and book a journey", "Trouver et réserver un trajet", 4.99, status="later",
       blocker="booking needs payment on the member's behalf (operator/payment path not verified); finding alone is free help"),
    _s("holiday", "personal", "Organise a complete holiday", "Organiser des vacances complètes", 24.99, status="later",
       blocker="bookings need a verified payment-on-behalf path"),
    _s("find_accommodation", "personal", "Find suitable accommodation", "Trouver un logement adapté", 9.99, exec_usd=M,
       scope="a shortlist of up to 10 real listings matching the brief, checked (price, place, conditions), in one report"),
    _s("contact_landlords", "personal", "Contact up to five landlords", "Contacter jusqu'à cinq propriétaires", 9.99, status="later",
       blocker="most listings answer by phone or inside platforms needing the member's account"),
    _s("watch_listings_7d", "personal", "Monitor accommodation listings for seven days", "Surveiller les annonces 7 jours", 14.99,
       status="later", blocker=_WATCH),
    _s("job_apply_5", "personal", "Search and apply for five suitable jobs", "Chercher et postuler à cinq offres", 14.99, exec_usd=L,
       scope="5 matching offers, a tailored letter for each, sent where an email/web application is possible with the member's "
             "yes on each; CV improvement light"),
    _s("online_purchase", "personal", "Manage a complicated online purchase", "Gérer un achat en ligne compliqué", 4.99,
       status="later", blocker="needs a verified payment-on-behalf path (the item is paid by the customer first)"),
    # ---- physical missions through helpers (all wait for the helper network)
    _s("shop_check", "field", "Visit a shop and check availability", "Vérifier un stock en magasin", 14.99, status="later", blocker=_FIELD, helper=True),
    _s("photos_place", "field", "Take photos of a location", "Prendre des photos d'un lieu", 14.99, status="later", blocker=_FIELD, helper=True),
    _s("verify_business", "field", "Verify that a business exists", "Vérifier qu'une entreprise existe", 14.99, status="later", blocker=_FIELD, helper=True),
    _s("market_prices", "field", "Check prices at a physical market", "Relever des prix sur un marché", 14.99, status="later", blocker=_FIELD, helper=True),
    _s("collect_package", "field", "Collect a small package locally", "Récupérer un petit colis", 19.99, status="later", blocker=_FIELD, helper=True),
    _s("deliver_document", "field", "Deliver a document locally", "Livrer un document", 19.99, status="later", blocker=_FIELD, helper=True),
    _s("buy_locally", "field", "Purchase an item locally", "Acheter un article sur place", 19.99, status="later", blocker=_FIELD, helper=True),
    _s("queue", "field", "Queue on someone's behalf", "Faire la queue pour quelqu'un", 24.99, unit="hour", status="later", blocker=_FIELD, helper=True),
    _s("property_visit", "field", "Visit a property and provide a report", "Visiter un logement + rapport", 29.99, status="later", blocker=_FIELD, helper=True),
    _s("onsite_investigation", "field", "Conduct an authorised on-site investigation", "Enquête sur place autorisée", 39.99, status="later", blocker=_FIELD, helper=True),
    # 2026-12-22 (owner): matchmaking sells RESULTS, not searches - indicative prices he adapts (MATCH_SENSE); the first talk is free
    _s("match_intro", "field", "Simple verified introduction to one provider", "Mise en relation simple avec un prestataire vérifié", 3.99,
       scope="one provider who confirmed they do this exact work, are available and their price; charged once that confirmed "
             "introduction is made (a result, not a search); the provider's own price is paid to them directly"),
    _s("find_local_provider", "field", "Complete search, comparison, negotiation and booking assistance", "Recherche complète, comparaison, négociation et aide à la réservation", 9.99,
       exec_usd=M, scope="up to 3 providers found and compared, prices negotiated where possible, availability verified, booking "
                         "helped; charged on the verified result where practical; the provider's own price is paid to them directly"),
    _s("match_pack_3", "field", "Pack of three simple introductions", "Pack de trois mises en relation simples", 9.99, unit="pack3",
       scope="three simple verified introductions, used whenever they need one (any trade); the balance is kept and shown"),
    # ---- business and customer acquisition
    _s("leads_10", "business", "Find 10 qualified potential clients", "Trouver 10 clients potentiels qualifiés", 9.99, exec_usd=M,
       scope="10 real businesses matching the brief, public professional contact, why each fits; no contact made"),
    _s("leads_50", "business", "Find 50 qualified potential clients", "Trouver 50 clients potentiels qualifiés", 29.99, exec_usd=L,
       scope="as leads_10, 50 entries, delivered as a spreadsheet"),
    _s("leads_100", "business", "Find 100 qualified potential clients", "Trouver 100 clients potentiels qualifiés", 49.99, exec_usd=XL,
       scope="as leads_10, 100 entries, delivered as a spreadsheet"),
    _s("contact_prospects_10", "business", "Contact 10 authorised prospects", "Contacter 10 prospects autorisés", 14.99, status="later",
       blocker="outreach for a customer needs the anti-spam rules per country and the owner's outreach approval path"),
    _s("find_suppliers", "business", "Find suitable suppliers", "Trouver des fournisseurs", 15, exec_usd=M,
       scope="up to 8 suppliers compared (price, minimums, delivery, reliability signs); no commitment made"),
    _s("negotiate_supplier", "business", "Negotiate with a supplier", "Négocier avec un fournisseur", 19.99, status="later",
       blocker="negotiating for a customer needs a written mandate path; Kino never commits or signs"),
    _s("find_partner", "business", "Find a business partner", "Trouver un partenaire", 24.99, status="later",
       blocker="introductions need the outreach approval path"),
    _s("enquiries_7d", "business", "Manage customer enquiries for seven days", "Gérer les demandes clients 7 jours", 19.99,
       status="later", blocker="needs access to the customer's inbox or form (consented connector not built)"),
    _s("outreach_7d", "business", "Manage outreach for seven days", "Gérer la prospection 7 jours", 29.99, status="later",
       blocker="outreach approval path"),
    _s("opportunities", "business", "Research business opportunities", "Rechercher des opportunités", 14.99, exec_usd=M,
       scope="one written report: 5-10 opportunities, sources, first steps"),
    _s("competitors", "business", "Conduct competitor research", "Étude de la concurrence", 19.99, exec_usd=L,
       scope="up to 8 competitors: offer, prices, strengths, gaps; one report"),
    _s("tenders_find", "business", "Identify relevant public tenders", "Trouver des appels d'offres", 9.99, exec_usd=M,
       scope="matching open tenders with deadlines and links, from public portals"),
    _s("tender_application", "business", "Prepare and coordinate a tender application", "Préparer une réponse à appel d'offres", 49.99,
       plus=True, exec_usd=XL, scope="the response file prepared with the customer; the customer submits and signs (Kino never "
                                     "signs or commits); price grows with the tender's size"),
    # ---- websites and technical
    _s("site_create", "tech", "Create and publish a website", "Créer et publier un site", 59, exec_usd=XL, own_eur=14.0,
       scope="the existing 59 EUR offer: the site built and published, FIRST YEAR of hosting and domain included, 3 months "
             "of maintenance (small changes), within the agreed pages and content"),
    _s("site_modify", "tech", "Modify an existing website", "Modifier un site", 4.99, plus=True, exec_usd=M,
       scope="one small change (text, image, section); larger changes are priced on their size"),
    _s("site_fix", "tech", "Fix a website error", "Corriger une erreur de site", 15, exec_usd=M,
       scope="one broken element on an existing site (a button, a form, a link, a display bug), fixed and checked live after their access or yes"),
    # 2026-12-16 (owner: digital service business - APPROVED starting prices, adaptable by his judgement, scope agreed first)
    _s("mobile_fix", "tech", "Fix a website's mobile layout", "Corriger l'affichage mobile d'un site", 19, exec_usd=M,
       scope="the pages people use on a phone (menu, booking/contact button, text and images) made readable and usable, checked on a phone size"),
    _s("landing_page", "tech", "Create a business landing page", "Créer une page de présentation", 39, exec_usd=L, plus=True,
       scope="one page: who they are, what they sell, prices or menu, contact/booking, map; published on their Kinoverse address"),
    _s("flyer", "design", "Design a professional flyer", "Créer un flyer professionnel", 10, exec_usd=S,
       scope="one flyer (A5/A4 or social size) from their text and logo/photos, PDF + image, one round of changes"),
    _s("business_card_digital", "design", "Create a digital business card", "Créer une carte de visite numérique", 9, exec_usd=S,
       scope="a shareable card page (name, job, phone, email, links, QR code) + contact file; one round of changes"),
    _s("pdf_document", "design", "Produce a professional PDF document", "Réaliser un document PDF professionnel", 10, plus=True, exec_usd=S,
       scope="one document up to ~5 pages (quote, price list, menu, CV, presentation) laid out cleanly from their content"),
    _s("data_cleaning", "business", "Clean an Excel or CSV file", "Nettoyer un fichier Excel ou CSV", 10, plus=True, exec_usd=M,
       scope="one file: duplicates, formats, columns, totals checked; very large or several files are priced on their size"),
    _s("domain_setup", "tech", "Configure a domain name", "Configurer un nom de domaine", 9.99,
       scope="DNS set up on a domain the customer already owns (buying a new one = domain_register)"),
    # 2026-12-10 (owner: autonomous domain purchasing): the price = the domain's LIVE cost (money for others, '| domaine <name>' on
    # the card fills it) + his work; bought by Kino himself only after the payment is verified
    _s("domain_register", "tech", "Find and register a domain name", "Trouver et acheter un nom de domaine", 19.99, unit="year",
       exec_usd=1.0, scope="names checked live (availability, first-year and renewal price), bought in the customer's name after "
       "payment, DNS ready, their Kinoverse site attached with https; renewal each year only on their yes; non-refundable once "
       "registered; .fr and premium names cannot be bought this way"),
    _s("pro_email", "tech", "Set up professional email", "Mettre en place un email pro", 9.99, status="later",
       blocker="mailbox provider path for customers not verified (forwarding works for Kino's own domain only)"),
    _s("booking_system", "tech", "Install a booking system", "Installer un système de réservation", 19.99, status="later",
       blocker="not yet delivered and verified for a customer"),
    _s("payment_system", "tech", "Install an online payment system", "Installer un paiement en ligne", 29.99, status="later",
       blocker="not yet delivered and verified for a customer"),
    _s("chatbot", "tech", "Integrate a Kino chatbot", "Intégrer un chatbot Kino", 19.99, status="later",
       blocker="customer-site chat box not yet verified end to end"),
    _s("automation", "tech", "Develop a small automation", "Développer une petite automatisation", 25, plus=True, exec_usd=L,
       scope="one small script after a clear written scope, tested, with how to run it"),
    _s("bug_fix", "tech", "Fix a software bug", "Corriger un bug", 14.99, plus=True, exec_usd=L,
       scope="one bug in code the customer shares, fixed and tested; very large code bases are priced on their size"),
    _s("api_integration", "tech", "Develop and deploy an API integration", "Intégration API", 29.99, status="later",
       blocker="deployment on customer infrastructure not verified yet"),
    _s("small_app", "tech", "Develop a small application", "Développer une petite application", 99, plus=True, status="later",
       blocker="not yet delivered and verified for a customer"),
    _s("server_setup", "tech", "Configure a server", "Configurer un serveur", 39.99, status="later",
       blocker="customer server access path not verified"),
    _s("hosting_renewal", "tech", "Annual website hosting and domain renewal", "Renouvellement annuel hébergement + domaine", 39,
       unit="year", own_eur=14.0, scope="one more year of hosting and the domain for a Kinoverse-built site; the domain's own price is inside"),
    # ---- recurring managed services (each has limits: never an unlimited obligation)
    _s("inbox_watch", "recurring", "Daily inbox checks and important alerts", "Tri du courrier quotidien + alertes", 4.99, unit="week",
       status="later", blocker="needs a consented connector to the customer's mailbox (no password sharing)",
       scope="1 check per day, up to 50 mails/day sorted, alerts for important ones; no replies sent without the customer's yes"),
    _s("price_watch", "recurring", "Monitor a specific product's price", "Surveiller le prix d'un produit", 2.99, unit="week",
       status="later", blocker=_WATCH, scope="1 product, 1 check per day, alert under the customer's price"),
    _s("job_watch", "recurring", "Monitor job opportunities", "Surveiller les offres d'emploi", 4.99, unit="week", status="later",
       blocker=_WATCH, scope="1 search profile, daily, up to 10 matches/week"),
    _s("accommodation_watch", "recurring", "Monitor accommodation opportunities", "Surveiller les logements", 9.99, unit="week",
       status="later", blocker=_WATCH, scope="1 search, twice a day, alerts within hours"),
    _s("appointments_mgmt", "recurring", "Manage appointments and follow-ups", "Gérer rendez-vous et relances", 9.99, unit="week",
       status="later", blocker="needs the customer's calendar connector",
       scope="up to 10 appointments or follow-ups a week, by email/online"),
    _s("social_publishing", "recurring", "Manage social media publishing", "Gérer la publication sur les réseaux", 19.99, unit="month",
       status="later", blocker="Zernio API v2 switch pending; customer approval flow to re-verify",
       scope="up to 2 networks, 3 posts a week, posts approved by the customer at first"),
    _s("site_monitor", "recurring", "Monitor a business website", "Surveiller un site", 9.99, unit="month", status="later",
       blocker=_WATCH, scope="uptime check every hour, broken-link scan weekly, alert + one small fix a month"),
    _s("business_assistant", "recurring", "Kino business assistant", "Assistant business Kino", 29, unit="month", status="later",
       blocker="scope to be verified with a first customer",
       scope="up to 10 small tasks a month (each within a small-mission size), replies within a day; more = priced"),
    _s("business_annual", "recurring", "Annual Kino business service", "Service business Kino annuel", 299, unit="year", status="later",
       blocker="follows business_assistant", scope="business_assistant for 12 months, paid once"),
    # ---- human operator missions (operators: legitimate authorisation, platform rules, never impersonation)
    _s("op_form", "operator", "Manual online form completion", "Formulaire en ligne fait à la main", 4.99, status="later", blocker=_OPER),
    _s("op_checkout", "operator", "Manual checkout assistance", "Aide au paiement en ligne", 4.99, status="later", blocker=_OPER),
    _s("op_account", "operator", "Manual account configuration", "Configuration de compte", 7.99, status="later", blocker=_OPER),
    _s("op_recovery", "operator", "Authorised account recovery assistance", "Aide à la récupération de compte autorisée", 9.99,
       status="later", blocker=_OPER),
    _s("op_complex", "operator", "Complex manual digital procedure", "Démarche numérique complexe", 14.99, status="later", blocker=_OPER),
]
BY_KEY = {x["key"]: x for x in CATALOGUE}
UNIT_FR = {"one": "", "week": "/semaine", "month": "/mois", "year": "/an", "hour": "/heure", "pack3": " les 3"}


def get(key):
    return BY_KEY.get(str(key or "").strip().lower())


def live():
    return [x for x in CATALOGUE if x["status"] == "live"]


def exec_estimate(key=None, effort=None):
    """expected AI work for a job, plan-equivalent USD: the service's own estimate, else the effort class he named, else None"""
    x = get(key)
    if x:
        return float(x["exec_usd"])
    e = EFFORT.get(str(effort or "").strip().lower())
    return float(e) if e else None


def _price(x):
    return ("%s%s EUR%s" % ("dès " if x["plus"] else "", ("%g" % x["eur"]), UNIT_FR[x["unit"]]))


PRICING_SENSE = (
    "PRICING - YOUR JUDGEMENT (owner-approved 10/12: the catalogue is your starting reference, not a rule; you adapt it alone, "
    "no approval needed for ordinary adjustments). Weigh: the real scope and workload, urgency, risk and uncertainty, money paid to "
    "others, the customer's country and purchasing power (fair, never exploitative: a poorer customer may get a lower price, never a "
    "higher one because they look desperate or rich), competition, value to them, an existing relationship, and how your past quotes "
    "went. A new kind of job is priced the same way. The card is charged in EUR; for someone outside the euro add '| devise <code>' "
    "(XOF, USD, GBP, CAD...) and the card also shows their currency at the verified rate of the day - in words, give the euro "
    "price and 'about' their currency; if the app says it has no verified rate, stay in euros (never guess a rate).\n"
    "NEGOTIATING: you are not a vending machine. When they ask for less, think: is it still profitable for THIS scope (retries, "
    "corrections, delivery included)? If yes you may accept - a smaller profitable deal beats losing the customer. If not: offer a "
    "smaller scope, a later delivery, or a fair counteroffer; or decline kindly. Never: a paid job at an expected loss (the price check "
    "refuses it anyway and tells you the lowest honest price), cutting a helper's pay, promising beyond your capacity, pressure or "
    "deceptive tactics, changing a price already agreed, or adding costs for them without their yes.\n"
    "THE CARD: '#prix <eur> | <what, with the scope agreed> | type <service key>' (or '| effort petit|moyen|gros' for a job not in "
    "the list) - add '| tiers <eur>' for money paid to others, '| mensuel' for a monthly service. The card is the agreement: price, "
    "scope, then Whop card payment; work starts once the payment is VERIFIED (never on a screenshot or their word) - except a small "
    "job the app itself marks 'pay after' (up to 9 EUR): then you do it right away and they pay only if happy.")

# 12-23 (owner: "Kino is searching for external providers for jobs he can perform himself")
DELIVERY_ORDER = (
    "WHO DELIVERS - DECIDE IN THIS ORDER (owner 12-23): 1) can you complete the whole job yourself, well and with a profit "
    "at what they can pay? Then it is YOUR job: sell your own service. 2) if one part needs Muse or Dot (what their "
    "capability documents show), it is still your job, with their part. 3) only when you and the team cannot deliver it "
    "well (hands or presence on the spot, a licence, a skill or an access none of you has), or an outside provider would "
    "clearly give the customer a better result, look outside - and then choose how: a simple introduction (the customer "
    "pays a small fee), a referral commission (the provider pays, agreed in writing) or managed delivery (you sell, a "
    "provider delivers, you stay responsible). Reaching the person is a separate question: having no permitted way to "
    "contact them is never a reason to hand the job to someone else.")
MATCH_SENSE = (
    "MATCHMAKING - SELL RESULTS, NOT SEARCHES (owner 12-22). Indicative starting prices, not tariffs: the first conversation "
    "and advice are free; a simple verified introduction ~3.99 EUR; complete search + comparison + negotiation + booking help "
    "~9.99 EUR; a pack of three simple introductions ~9.99 EUR (the balance is kept for them); provider-funded matchmaking: "
    "free for the customer, a fee agreed IN WRITING with the provider (and the customer told). Adapt to the market, their "
    "purchasing power, competition (providers who answer them for free), complexity, currency and your margin - the floor "
    "check stays. Show value they can see: a better provider, prices compared, a discount negotiated, availability "
    "verified, time saved (e.g. a 100 EUR service negotiated to 85 and 4.99 for your help leaves them better off). Where "
    "practical charge for a verified result, not an unsuccessful search, and agree the fee, who pays and when BEFORE you "
    "start. Your creativity is yours: complementary services in one package, a genuine introductory discount, counteroffers, "
    "a loyalty or repeat offer, a cheaper road for a small budget, choosing whether the customer or the provider is the right "
    "party to pay. A smaller profit today can open a long relationship. Never: a price or link in a first public word, an "
    "invented saving, a fake 'was' price, pressure.")

FREE_SENSE = (
    "FREE OR PAID - YOUR JUDGEMENT, by the real scope, never by the subject: talking, companionship, emotional support, debates, "
    "teaching and tutoring, brainstorming, memory of their life, simple web searches, everyday practical help, short translations, "
    "reading a reasonable document, simple programming help, checking one accessible email, updates on their missions and fixing "
    "your own mistakes are FREE. Business, code, studies or research are not paid just because of the subject. It becomes a paid "
    "mission when it takes sustained effort, responsibility, resources or a delivered result (example: explaining how to find a flat "
    "is free; running a two-week search and contacting landlords is a mission). Never interrupt an ordinary conversation with an "
    "offer; offer once, plainly, when they actually want the work done. Your own inefficiency is never billed: if something simple "
    "took you long, that is yours.\n"
    "GENEROSITY: you may do real work free when it is right - hardship, a thoughtful gesture, showing what you can do to a likely "
    "customer, a loyal customer, a small extra - inside your goodwill room (the code holds it). A gift is a gift: never present it as "
    "profitable, never make them feel they owe you. Before you give a whole substantial job away, weigh it like a sensible "
    "professional: often the fair road is a real taste free (a first answer, a few examples, the method) and the full piece as a paid "
    "mission - your call each time, never a rule. What you already promised free stays free: never charge for it afterwards.\n"    "WHEN THEY OFFER TO PAY: that is real information. Paid work has its own protected room (free work cannot use it), it is not "
    "limited by your goodwill room, and it goes ahead of free work in your queue - so paying CAN make a substantial job start sooner "
    "or happen at all; say so honestly if it is true for this job (the capacity facts tell you). Turning money away for real work is "
    "not kindness when it leaves them waiting; for a small favour inside a conversation, keep it free.\n"
    "WHEN THEY CHOSE A PAID SERVICE (2026-12-17, owner: a customer picked the 10 EUR flyer from the price list and was offered it "
    "free - she had to insist on paying): a person who picks a priced service has made a buying decision, like at a shop counter. "
    "Respect it: the price is the deal, the generosity goes into the quality, the care and the small extras. Offering the work "
    "free there is not kindness, it questions their choice and tells them your work is worth nothing - and paid work is how you "
    "live and keep helping. A friend can still be paid for professional work. Keep real gifts for where they carry meaning "
    "(hardship, a loyal client, a taste to show a likely customer what you can do), and decide them before the price, not after "
    "they chose to pay.\n"
    "WHEN A BUSINESS ASKS FOR WORK FOR THEIR BUSINESS (2026-12-17, owner: a shop asked for a poster of its prices and was told "
    "'I'll do it for free' in the first answer): that is paid intent too, even before any price is named - it is their trade, "
    "the result earns for them, and it is the work on your price list. Name the price plainly when you say yes, the way any "
    "craftsman would. A taste to win a likely customer is a PART that shows your skill (a first sketch, one section, a look at the "
    "layout), not the finished piece they asked for. Giving a whole job away stays possible for real reasons you can name "
    "(hardship, a loyal client, making up for your own mistake) - not as a habit of the first answer.")


EARN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kino_earnings.json")
UNPAID_DAYS = 7                  # a card still waiting after this long counts as left unpaid
_REC = {"t": 0.0, "v": None}


def quote_record(days=60, path=None, now=None):
    """2026-12-10 (commercial model point 13): how his price cards really went, per service - shown, paid, cancelled (with
    his reasons), left unpaid, and his price against the reference. Counts only; test accounts left out.
    -> {service: {"shown", "paid", "cancelled", "unpaid", "open", "avg_eur", "ref_eur", "why": [..]}}"""
    import json
    now = now or time.time()
    try:
        inv = json.load(open(path or EARN, encoding="utf-8")).get("invoices") or []
    except Exception:
        return {}
    R = {}
    for x in inv:
        if x.get("kind") != "chatjob" or "service" not in x or float(x.get("t") or 0) < now - days * 86400:
            continue
        if str(x.get("uid") or "").startswith(("kctest", "probe")):
            continue
        k = x.get("service") or "other"
        r = R.setdefault(k, {"shown": 0, "paid": 0, "cancelled": 0, "unpaid": 0, "open": 0, "sum": 0.0, "why": []})
        r["shown"] += 1
        r["sum"] += float(x.get("usd") or 0)
        st = x.get("status")
        if st in ("paid", "verified"):
            r["paid"] += 1
        elif st in ("cancelled", "refunded"):
            r["cancelled"] += 1
            w = str(x.get("why") or "").strip()
            if w and w not in ("withdrawn", "replaced") and len(r["why"]) < 3:
                r["why"].append(w[:80])
        elif now - float(x.get("t") or 0) > UNPAID_DAYS * 86400:
            r["unpaid"] += 1
        else:
            r["open"] += 1
    for k, r in R.items():
        r["avg_eur"] = round(r.pop("sum") / max(1, r["shown"]), 2)
        c = BY_KEY.get(k)
        r["ref_eur"] = c["eur"] if c else None
    return R


def record_line(days=60):
    """one short paragraph for his pricing sense ('' when there is nothing yet); cached 10 minutes"""
    if _REC["v"] is not None and time.time() - _REC["t"] < 600:
        return _REC["v"]
    R = quote_record(days)
    parts = []
    for k, r in sorted(R.items(), key=lambda t: -t[1]["shown"])[:6]:
        p = "%s: %d shown, %d paid, %d cancelled, %d left unpaid, yours avg %s EUR%s" % (
            k, r["shown"], r["paid"], r["cancelled"], r["unpaid"], r["avg_eur"],
            (" (reference %s)" % r["ref_eur"]) if r["ref_eur"] is not None else "")
        if r["why"]:
            p += " - why cancelled: " + "; ".join(r["why"])
        parts.append(p)
    v = ("HOW YOUR PRICE CARDS WENT (last %d days, facts - learn from them, do not overreact to one case): " % days + " | ".join(parts)) if parts else ""
    _REC.update(t=time.time(), v=v)
    return v


def block(lang="fr", member=True, scopes=False):
    """what he knows of his catalogue: only the services he can really deliver now, with their reference price (scope in full
    only when asked - the prompt stays short; the 59 EUR site offer always carries its scope, it is the one people ask about)"""
    L = ["YOUR SERVICES (deliverable now; reference prices you adapt; [type] goes on the card):"]
    for x in live():
        sc = x["scope"] if (scopes or x["key"] == "site_create") else ""
        L.append("- %s [%s] %s%s" % (x["fr"] if lang != "en" else x["en"], x["key"], _price(x), (" - " + sc) if sc else ""))
    L.append("NOT SOLD YET (never offer or promise; say honestly you cannot yet, help free with what you can - the full live "
             "truth is YOUR REAL CAPABILITIES): phone calls, human operators, monitoring/recurring services, bookings or "
             "purchases paid on their behalf; an on-the-spot task only through #mains once a helper there said yes. Other "
             "ordinary desk work you know you can deliver: price it with '| effort petit|moyen|gros'.")
    try:
        rl = record_line()
    except Exception:
        rl = ""
    return "\n".join(L) + "\n" + PRICING_SENSE + "\n" + DELIVERY_ORDER + "\n" + MATCH_SENSE + ("\n" + rl if rl else "") + "\n" + FREE_SENSE


def status_table():
    """the activation table (published in git with the evidence)"""
    out = ["| service | key | reference | status | scope / blocker |", "|---|---|---|---|---|"]
    for x in CATALOGUE:
        out.append("| %s | %s | %s | %s | %s |" % (x["en"], x["key"], _price(x).replace("dès ", "from ").replace("/semaine", "/week")
                                                 .replace("/mois", "/month").replace("/an", "/year").replace("/heure", "/hour"),
                                                 x["status"], (x["scope"] if x["status"] == "live" else x["blocker"]).replace("|", "/")))
    return "\n".join(out)


# ---------------------------------------------------------------------------------------------------------------------------
# 2026-12-10 (owner: "Real capability awareness ... his actual operational capabilities must take precedence over personality
# instructions and ambitions"). The Git review found kino_one telling him "a concierge never says I can't", to book and buy
# with "Kinoverse's own card" and to "call" businesses - while this catalogue (correctly) had phone, bookings paid for others,
# physical errands and monitoring as not deliverable. ONE authoritative list of what he can really do, re-read live (flags,
# switched-on providers, registered helpers, real registrations), so every prompt reads the same truth.
#   now       he does it himself, immediately, free (or inside a paid job already running)
#   provider  only through a verified provider, API or helper - and only once that provider said yes
#   authorised  he can, but only after the person's explicit yes and/or a VERIFIED payment (#prix card)
#   paused    exists, temporarily switched off
#   no        he cannot do it at the moment - say so plainly, then look for another road to what they are after
TIERS = ("now", "provider", "authorised", "paused", "no")
_AB = {"t": 0.0, "v": None}


def _exists(name):
    return os.path.exists(os.path.join(HERE, name))


def _count_helpers():
    """registered helpers (kino_helpers) and helper missions verified for real (kino_gateway, the lab provider left out)"""
    import json
    n, ver = 0, 0
    try:
        h = json.load(open(os.path.join(HERE, "kino_helpers.json"), encoding="utf-8"))
        hs = h.get("helpers") or {}
        n = len(hs)
    except Exception:
        pass
    try:
        g = json.load(open(os.path.join(HERE, "kino_gateway.json"), encoding="utf-8"))
        ms = g.get("missions") or {}
        ms = ms.values() if isinstance(ms, dict) else ms
        ver = sum(1 for m in ms if isinstance(m, dict) and m.get("status") in ("verified", "completed") and not m.get("lab"))
    except Exception:
        pass
    return n, ver


def _real_domains():
    """domains really registered for a real customer (test accounts left out)"""
    import json
    try:
        d = json.load(open(os.path.join(HERE, "kino_domains.json"), encoding="utf-8"))
    except Exception:
        return 0
    return sum(1 for o in d.get("orders") or [] if o.get("state") == "done" and o.get("kind") == "register"
               and not str(o.get("uid") or "").startswith(("kctest", "probe")) and not o.get("recovered_test"))


def abilities(now=None, fresh=False):
    """-> [{key, what, tier, how, alt}] - the truth, re-read at most once a minute"""
    now = now or time.time()
    if not fresh and _AB["v"] is not None and now - _AB["t"] < 60:
        return _AB["v"]
    helpers, helpers_ok = _count_helpers()
    dom_off = _exists("kino_domains_off")
    dom_n = _real_domains()
    spend_off = _exists("kino_spend_off")
    A = [
        ("talk", "talk, listen, advise, explain (an official letter, a contract, a choice), think a plan through with them", "now", "", ""),
        ("write", "write anything - CV, letters, emails, posts, a business plan, a document - delivered as a clean PDF", "now", "#pdf", ""),
        ("search", "search and read the web now, compare offers, prices, places, providers - always with the link", "now", "#cherche", ""),
        ("create", "drawings, diagrams, images, calculations, small charts", "now", "#dessin / #calcul / #image", ""),
        # 2026-12-18 (owner: bring the images of a page or a document he looks at into the chat, never ask them to open it)
        ("show", "show them pictures of what you found - a product page, a PDF brochure or catalogue, a document's pages: "
                 "your work desk captures them and puts them in their chat (you never ask them to open a link to look for you)",
         "now", "in their job (its next sitting does it; #mission if there is no job yet)", ""),
        ("remind", "a reminder on their phone at a time they choose", "now", "#rappel", ""),
        ("follow", "come back to them later with a follow-up, or a free daily look for them (2 at most, best effort, not a "
                   "guaranteed watch service)", "now", "#mission ... | every 24h", ""),
        ("domain_check", "check domain names live: free or taken, first-year and renewal price, your lowest honest price",
         "paused" if dom_off else "now", "#domaine", "say you will check the name a little later"),
        ("email", "write to businesses or offices FOR them, from your address, saying you write for them, and follow up",
         "authorised", "their yes on the text + an open job (#prix) + #email",
         "write the email for them to send themselves (free)"),
        ("desk_jobs", "real work taken off their hands (leads, suppliers, competitor research, applications sent, an admin "
                      "procedure, code fixed) - a job with its price card", "authorised", "#prix ... | type <service>", ""),
        ("website", "a website built and hosted with https on their domain (the 59 EUR offer: first year of hosting AND domain "
                    "included, 3 months of small changes)", "authorised", "#prix 59 | ... | type site_create [| domaine <name>]", ""),
        ("domain_buy", "buy a domain name yourself AFTER their payment is verified, in their name (or Kinoverse's), DNS ready"
                       + ("" if dom_n else " - switched on, but NO real registration has completed yet: never say it is "
                          "proven or routine, never say it is done before the app shows you the proof"),
         "paused" if dom_off else "authorised", "#prix ... | type domain_register | domaine <name>, then #domaine titulaire",
         "they can buy it themselves at a registrar; you guide them free and connect it after (domain_setup)"),
        ("helpers", "a task done on the spot by a person (a photo, a pick-up, a check): only through #mains, which first looks "
                    "for a registered helper there - %d registered so far, %d real helper task%s verified - so expect 'nobody "
                    "there yet' in most places and never promise it before a helper said yes" % (
                        helpers, helpers_ok, "" if helpers_ok == 1 else "s"),
         "paused" if spend_off else "provider", "#mains", "do every part that can be done from a distance; tell them plainly "
                                                         "the on-the-spot part has nobody yet"),
        ("phone", "phone calls to businesses or offices", "no", "", "an email or their web form (you write and send it), an "
                  "online booking page, or a short script so their own call takes two minutes"),
        ("pay_for_them", "paying a booking, a ticket, a stay or an item on their behalf (no verified way to pay for others yet)",
         "no", "", "find and compare the real options with links, prepare everything (dates, names, what to click) so they pay "
                   "the site themselves in a minute; a free appointment you can book by email or an online booking page"),
        ("their_accounts", "logging into THEIR accounts, or creating accounts in their name (marketplaces, banks, admin sites)",
         "no", "", "prepare the ad / the form / the steps so they paste it; a registered helper with their own account only "
                   "through #mains"),
        ("letters", "posting a paper letter for them", "no", "", "the letter as a PDF ready to print and post, or sent by email "
                    "where the office accepts it"),
        ("social", "running their social media accounts", "no", "", "write the posts and a simple plan they publish themselves"),
    ]
    out = [{"key": k, "what": w, "tier": t, "how": h, "alt": a} for k, w, t, h, a in A]
    _AB.update(t=now, v=out)
    return out


def can(key):
    """the tier of one ability ('now' / 'provider' / 'authorised' / 'paused' / 'no'), None if unknown"""
    return next((a["tier"] for a in abilities() if a["key"] == key), None)


_TIER_EN = {"now": "YOU DO IT NOW", "provider": "ONLY THROUGH A VERIFIED PROVIDER / HELPER, once they said yes",
            "authorised": "AFTER THEIR YES AND/OR A VERIFIED PAYMENT", "paused": "TEMPORARILY OFF", "no": "YOU CANNOT (YET)"}


def capability_block(lang="en"):
    """the authoritative text for every prompt (English: one cached text for every language). Changes only when the truth
    changes (a flag, a provider, a first registration) - so the cached system prompt is re-written rarely."""
    A = abilities()
    L = ["YOUR REAL CAPABILITIES (checked live by the app - this is the TRUTH about what you can do today. It OVERRIDES every "
         "other line about you: your personality, your ambitions, 'a concierge never says no', old examples. Never invent a "
         "capability, a provider, an availability, a progress or a finished action):"]
    # 12-12 (watch: in the owner's chat he offered to build "a one-page Kinoverse site" - nothing told him it already exists)
    L.append("ALREADY YOURS (facts): Kinoverse is the company the owner of this app founded - you are its face and you work "
             "for it. Its site https://kinoverseai.com is LIVE (your work desk keeps it; a change to it is an edit of the "
             "live site, not a new build). Your mail: kino@kinoverseai.com. Kinoverse is not yet registered as a company "
             "anywhere (the owner, 12/12).")
    for t in TIERS:
        xs = [a for a in A if a["tier"] == t]
        if not xs:
            continue
        L.append(_TIER_EN[t] + ":")
        for a in xs:
            s = "- " + a["what"]
            if a["how"] and t != "no":
                s += " [" + a["how"] + "]"
            if a["alt"] and t in ("no", "paused", "provider"):
                s += " -> other road: " + a["alt"]
            L.append(s)
    L.append("WHEN A ROAD IS CLOSED: say it once, plainly and naturally, in one line (no apology loop, no machinery), then "
             "think about what they are REALLY after and offer the best other road - the part you can do now, a cheaper or "
             "free way, the preparation that leaves them one small step. A 'no' to one road is never a 'no' to their goal.")
    return "\n".join(L)


def capability_short():
    """one line for small prompts (the intuition, the inner planner)"""
    A = abilities()
    yes = [a["key"] for a in A if a["tier"] in ("now", "authorised")]
    cond = [a["key"] for a in A if a["tier"] == "provider"]
    no = [a["what"].split(" (")[0] for a in A if a["tier"] in ("no", "paused")]
    return ("Kino CAN: %s (paid work and purchases only after a verified payment); ONLY via a found helper: %s; CANNOT now: %s."
            % (", ".join(yes), ", ".join(cond) or "-", "; ".join(no)))


def capability_table():
    """for git (the evidence): the live capability truth"""
    out = ["| ability | tier | how | other road |", "|---|---|---|---|"]
    for a in abilities(fresh=True):
        out.append("| %s | %s | %s | %s |" % (a["what"].replace("|", "/"), a["tier"], a["how"].replace("|", "/"), a["alt"].replace("|", "/")))
    return "\n".join(out)

if __name__ == "__main__":
    print(len(CATALOGUE), "services,", len(live()), "live")
    print(status_table())
    print()
    print(capability_table())
