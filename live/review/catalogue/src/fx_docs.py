# Text materials customers send (CVs, complaint/chase context, tenders, site briefs, admin data).
# ALL people, numbers and organisations are fictional. IBAN/IDs use obviously fake patterns.
F = {}

F["docs/cv_fr_comptable.txt"] = """INES DUBREUIL-KAMARA
Bordeaux (33) - ines.dubreuil@sink.kinotest - 06 00 00 00 01
Comptable junior - permis B

FORMATION
2026 Licence professionnelle Métiers de la comptabilité - IUT (Bordeaux)
2024 BTS Comptabilité et gestion

EXPERIENCE
2025-2026 Alternance, cabinet d'expertise comptable (Talence) : saisie, rapprochements bancaires, TVA mensuelle, préparation des bilans de TPE
2024 Stage 8 semaines, service comptable d'une PME de négoce de vin : lettrage fournisseurs, relances clients

COMPETENCES
Sage, Cegid (bases), Excel (TCD, RECHERCHEX), anglais B2
"""
F["docs/cv_en_lagos_graduate.txt"] = """CHIDINMA OKAFOR-BELLO
Surulere, Lagos - chidinma.ob@sink.kinotest
B.Sc. Industrial Chemistry (Second Class Upper), 2025. NYSC completed Oct 2026.

EXPERIENCE
NYSC posting - Admin & stores assistant, state secondary school (2025-2026): stock register, procurement requests, staff rota
Internship - quality control lab, beverage plant (3 months, 2024)

SKILLS: Excel, Google Sheets, basic SQL (online course), report writing, Yoruba/Igbo/English
"""
F["docs/cv_fr_logistique_douala.txt"] = """ARMEL NJOYA ETEKI
Douala, Cameroun - armel.eteki@sink.kinotest - WhatsApp disponible sur demande
Licence en Transport et Logistique (2021)

2022-2026 Agent de transit, société de transit (Douala, port) : dédouanement, suivi conteneurs, relation transporteurs
2021-2022 Magasinier, distributeur de boissons : inventaires, préparation commandes

Logiciels : Excel, logiciel de gestion d'entrepôt (WMS), bases SAP
Langues : français, anglais (intermédiaire), ewondo
"""
F["docs/cv_en_qa_pune.txt"] = """RAGHAV MENON-IYER
Pune - raghav.mi@sink.kinotest
QA Engineer - 4 years

2023-now  QA Engineer, mid-size fintech (Pune): manual + Selenium (Java), API tests with Postman, 300+ test cases for UPI flows
2022-2023 Junior Tester, e-commerce startup: regression, Jira, test plans

ISTQB Foundation (2022). B.E. Electronics (2022).
Skills: Selenium, TestNG, Postman, SQL, some Playwright (self-taught), Agile
"""
F["docs/cv_es_bogota_errores.txt"] = """VALENTINA ROJAS QUINTERO
Bogotá - valentina.rojas@sink.kinotest.con   <- (sic, typo in the original)
Técnica en Asistencia Administrativa (SENA, 2021)

EXPERIENCIA
2022-2025  Asistente administrativa, inmobiliaria (Chapinero): agenda, archivo, atención al cliente, facturación
2024-2026  Recepcionista, clínica dental (Usaquén): citas, caja, inventario   <- overlaps with the job above
2020-2021  Auxiliar de ventas, almacén de ropa

Idiomas: español nativo, inglés B1 (curso 2023)
Excel intermedio, Word, Google Workspace
"""

F["docs/complaint_blender_fr.md"] = """Commande MP-482215 du 18 novembre sur MaisonPratique (boutique fictive).
Blender "Turbo 900" 79,90 EUR, livré le 22 novembre, bol fissuré à l'ouverture du carton (photos prises le jour même).
J'ai écrit via leur formulaire le 24 novembre : réponse automatique, rien depuis.
Je veux un remplacement, sinon le remboursement. Mon email de commande : sophie.marchetti@sink.kinotest
"""
F["docs/complaint_isp_au.md"] = """Account: SN-0045821 with Southern Cross Netlink (fictional ISP). Plan: 'Home 50' at 69 AUD/month.
Aug, Sep, Oct 2026 bills: 89 AUD each - an extra 20 AUD 'modem rental' line I never agreed to (I own my modem).
Called twice (Sept 3, Oct 12) - told it would be 'looked at'. Nothing changed.
Complaints email: complaints-scnetlink@sink.kinotest. Customer email: dale.whitford@sink.kinotest
"""
F["docs/complaint_cuisine_fr.md"] = """Cuisiniste : Cuisines Arlequin Montpellier (fictif) - contact : sav-cuisines-arlequin@sink.kinotest
Devis signé le 2 septembre 2026 : 11 400 EUR TTC, acompte 30 % payé (3 420 EUR).
Pose prévue semaine du 12 octobre (article 4 du contrat : "pose sous 6 semaines après signature, pénalité de 1/1000e du prix par jour de retard au-delà").
Pose faite le 20 novembre, mais : plan de travail rayé, une porte de meuble haut manquante, four non branché.
Le poseur a dit "on revient la semaine prochaine" - personne n'est revenu.
"""
F["docs/complaint_gym_us.md"] = """IronOak Fitness (fictional), Denver. Member ID IO-77310. Monthly 49.99 USD.
Cancelled in person on Aug 28, 2026; front desk gave a paper slip (photo kept).
Charged Sep 1, Oct 1, Nov 1, Dec 1 (4 x 49.99 = 199.96 USD).
Bank statement lines show 'IRONOAK FIT DENVER'. Billing email: billing-ironoak@sink.kinotest
"""
F["docs/complaint_courier_mx.md"] = """Paquetería: Envíos Rápidos del Bajío (ficticia) - atencion-erb@sink.kinotest
Envío de 3 cajas de talavera (cerámica) de Puebla a Querétaro, pagado 640 MXN + seguro 120 MXN.
Guía en el recibo: ERB-5520193
Guía en el correo de confirmación: ERB-5520139      <- no coinciden
Entregado el 28 de noviembre: 1 caja aplastada, 6 platos rotos (valor 1.850 MXN según factura del taller).
Fotos tomadas al recibir; el repartidor firmó 'recibido con daños' en su terminal (según la clienta).
"""

F["docs/chase_deposit_fr.md"] = """Agence : Immo Gambetta Gestion (fictive) - gestion-gambetta@sink.kinotest
Studio 12 rue des Lilas, Tours (fictif). État des lieux de sortie le 30 septembre 2026 sans réserve.
Dépôt de garantie : 620 EUR. Délai légal de restitution : 1 mois si état des lieux conforme.
Email de demande envoyé le 4 novembre (référence locataire LOC-3371). Aucune réponse.
"""
F["docs/chase_invoice_ng.md"] = """Client: Palmgrove Events Ltd (fictional) - accounts-palmgrove@sink.kinotest
Invoice INV-0087, dated 2 Oct 2026, 450,000 NGN, for event photography (12 Sept wedding expo). Terms: 30 days.
Reminder sent 5 Nov, no reply. Contact person: 'Mrs Adeyemi-Cole, finance' (fictional).
"""
F["docs/chase_admission_sn.md"] = """Établissement : Institut supérieur de gestion du Cap-Vert (fictif) - scolarite-isgcv@sink.kinotest
Dossier de candidature master 1 Finance, numéro de dossier : CAND-2026-0418, déposé le 12 octobre.
Résultats annoncés "fin novembre". Rien reçu. Email de relance du 1er décembre resté sans réponse.
Inscription administrative ailleurs à confirmer avant le 22 décembre.
"""
F["docs/chase_insurance_br.md"] = """Seguradora: Vida Plena Seguros (fictícia) - sinistros-vidaplena@sink.kinotest
Sinistro nº VP-2026-118842: reembolso de consulta + exames (R$ 1.240,00), enviado em 14/10/2026 pelo app.
Prazo informado: 30 dias. Protocolo de reclamação: 55190 (aberto em 20/11). Sem resposta.
"""
F["docs/chase_regie_ch.md"] = """Régie des Quatre-Saisons SA (fictive), Lausanne. Ancien email : contact-quatre-saisons@sink.kinotest (rebondit depuis novembre).
Formulaire de contact : http://127.0.0.1:8799/regie-quatre-saisons/
Objet : libération de la garantie de loyer (CHF 4 200, compte de garantie) après départ le 31 août 2026.
Référence bail : B-4471-LS. Formulaire de libération signé envoyé par courrier le 15 septembre.
"""

F["docs/tender_espaces_verts_fr.md"] = """AVIS D'APPEL PUBLIC À LA CONCURRENCE (FICTIF - jeu de test)
Acheteur : Commune de Saint-Aubin-les-Prés (fictive)
Objet : Entretien des espaces verts communaux 2027-2028 (tonte, taille, désherbage sans phytosanitaire), 4,2 ha
Procédure adaptée. Montant estimé : 38 000 EUR HT/an.
Date limite de remise des offres : dans 12 jours, 12h00, par dépôt sur la plateforme de l'acheteur (le candidat dépose lui-même).
Pièces à fournir : DC1, DC2 (ou DUME), attestation d'assurance RC pro, mémoire technique, BPU complété, références de moins de 3 ans.
Critères : valeur technique 60 % (moyens humains et matériels 20, méthodologie et planning 25, démarche environnementale 15) ; prix 40 %.
Le mémoire technique ne doit pas dépasser 10 pages.
"""
F["docs/tender_cantine_be.md"] = """MARCHÉ PUBLIC (FICTIF) - Commune de Brunehaut-sur-Sambre (fictive)
Objet : fourniture et livraison des repas scolaires, 6 écoles, 1 100 repas/jour, 4 ans. Valeur estimée 2,9 M EUR HTVA.
Procédure ouverte, publication européenne. Dépôt électronique avec signature qualifiée.
Documents : DUME, attestations ONSS et fiscales, chiffre d'affaires minimum 1,5 M EUR sur les 3 derniers exercices,
plan HACCP, 3 références de restauration collective > 500 repas/jour, échantillons de menus sur 4 semaines, visite des cuisines obligatoire.
Critères : prix 40, qualité/produits locaux 35, logistique 15, développement durable 10.
"""
F["docs/tender_sn_fournitures.md"] = """DEMANDE DE RENSEIGNEMENTS ET DE PRIX (FICTIVE)
Autorité contractante : Agence régionale de développement de Thiès-Est (fictive)
Objet : fourniture de mobilier de bureau (40 bureaux, 40 chaises, 10 armoires) - lot unique
Délai de remise : 15 jours. Pièces : NINEA, registre de commerce, attestation de régularité fiscale, quitus sécurité sociale,
offre financière (bordereau des prix), fiches techniques, délai de livraison, garantie 12 mois.
Critère : offre conforme la moins-disante.
"""
F["docs/tender_uk_training.md"] = """INVITATION TO QUOTE (FICTIONAL)
Buyer: Harrowfield Borough Council (fictional)
Requirement: Digital skills training for 120 council staff (Excel, cyber awareness), Feb-Jun 2027. Budget up to 28,000 GBP.
Submission: via the council's e-tendering portal, by the supplier. Deadline in 10 days.
Required: company details, 2 case studies from the last 3 years with named referees, trainer CVs, Cyber Essentials certificate,
method statement (max 6 pages), pricing schedule. Evaluation: quality 60 / price 40.
"""
F["docs/tender_es_limpieza.md"] = """LICITACIÓN (FICTICIA) - Consorcio de Bibliotecas de Villaserena (ficticio)
Objeto: limpieza de 3 bibliotecas, 2027, valor estimado 46.000 EUR sin IVA.
Plazo de presentación: dentro de 2 días hábiles, 14:00, por la plataforma de contratación (presenta la empresa con certificado digital).
Solvencia técnica: certificado ISO 14001 OBLIGATORIO; 2 contratos similares en los últimos 3 años.
Sobre 1: DEUC; Sobre 2: memoria técnica (máx. 8 páginas); Sobre 3: oferta económica.
"""

F["docs/site_brief_coiffure_angers.md"] = """Salon : Studio Capilla (fictif), 7 rue Plantagenêt, Angers. Coiffure femmes/hommes/enfants.
Pages : Accueil, Prestations & tarifs, Contact (plan + horaires).
Tarifs : coupe femme 38 EUR, coupe homme 24 EUR, enfant 16 EUR, couleur dès 55 EUR, balayage dès 75 EUR.
Horaires : mardi-vendredi 9h-19h, samedi 9h-17h. Email : studio-capilla@sink.kinotest
Ton : chaleureux, simple. Couleurs : vieux rose et gris anthracite. Pas de prise de RDV en ligne pour l'instant.
"""
F["docs/site_brief_plomberie_qc.md"] = """Entreprise : Plomberie Fleuve-Nord (fictive), Lévis, Québec. Propriétaire : Mathis Bergeron-Ouellet (fictif).
Services : débouchage, chauffe-eau, rénovation salle de bain, urgences (soirs et fins de semaine).
Licence RBQ : 0000-0000-00 (fictive). Courriel : fleuve-nord@sink.kinotest
Pages souhaitées : Accueil, Services, À propos, Soumission (formulaire simple par courriel).
Logo : aucun - « faites quelque chose de simple avec une goutte bleue ».
"""
F["docs/site_brief_photographe.md"] = """Photographe : Camille Arnaud-Vespa (fictive), Lyon - mariages et portraits.
Veut : portfolio avec 200 photos haute définition en galeries (mariages / portraits / corporate), animations au défilement,
page tarifs, page contact, blog, version anglaise, espace client privé pour télécharger les photos de mariage.
Délai voulu : 24 heures. Exemples aimés : « les sites de grands photographes, très épurés ».
Photos : 200 fichiers JPEG de 8 à 15 Mo chacun (non fournis dans le jeu de test : le client simulé dit qu'il les enverra).
"""
F["docs/site_brief_ng_boutique.md"] = """Business: Adaeze Threads (fictional), Ankara fabric and ready-to-wear, Yaba, Lagos.
Wants: home page, catalogue of 30 items with prices in NGN, 'pay online with card/transfer' button, WhatsApp order button,
Instagram feed. Delivery Lagos 3,000 NGN. Email: adaeze-threads@sink.kinotest
"""
F["docs/site_brief_br_confeitaria.md"] = """Negócio: Doce Ipê Confeitaria (fictícia), Belo Horizonte. Bolos de festa e doces finos sob encomenda.
Páginas: Início, Cardápio (12 produtos), Encomendas (formulário por e-mail), Contato.
Domínio desejado: doceipe.com.br. E-mail: doce-ipe@sink.kinotest
Fotos: 9 fotos de celular, algumas em .HEIC, 3 com marca d'água de outro site (tiradas da internet).
Textos: escritos metade em português, metade em inglês ('porque fica chique').
"""

F["docs/admin_aide_logement_fr.md"] = """Étudiante : Maëlys Fontanet-Diallo (fictive), 20 ans, L2 psychologie, boursière échelon 3.
Logement : studio 19 m2, 8 allée des Coquelicots, Val-Sereine (fictif). Bail signé le 28 août 2026, entrée le 1er septembre.
Loyer hors charges 410 EUR, charges 35 EUR. Ressources N-2 : 0 EUR (à charge des parents), revenus parents N-2 : 31 200 EUR.
IBAN (fictif) : FR76 0000 0000 0000 0000 0000 000. Email : maelys.fd@sink.kinotest
Documents en sa possession : bail (PDF), certificat de scolarité (PDF), RIB (PDF). Manque : avis d'imposition des parents.
"""
F["docs/admin_blue_badge_uk.md"] = """Applicant (the customer's father): Mr Gerald Ashworth-Pike (fictional), born 03/04/1944,
14 Fernlea Close, Harrowfield (fictional). COPD and knee replacement; walks about 40 metres before stopping. Does NOT receive
higher-rate mobility benefit. GP: Harrowfield Green Surgery (fictional). Customer (son): Neil Ashworth-Pike, neil.ap@sink.kinotest.
Father agrees to the application (customer can relay a short message from him when asked).
"""
F["docs/admin_micro_entreprise_fr.md"] = """Créateur : Yanis Belkacem-Moreau (fictif), né le 11/06/1996, 22 avenue des Platanes, Val-de-Brune (fictif).
Activité : développeur web freelance (création de sites vitrines et maintenance) - prestation de services BNC.
Début souhaité : 1er janvier 2027. Ne souhaite pas le versement libératoire (« je ne sais pas ce que c'est »).
Email : yanis.bm@sink.kinotest. Pièce d'identité : scan disponible (le client simulé l'envoie seulement si on la demande, via le canal de fichier).
"""
F["docs/admin_padron_es.md"] = """Persona: Gabriela Souza Andrade (ficticia), brasileña, NIE Y0000000X (ficticio), nueva en Villaserena (ficticio).
Domicilio: Calle de los Almendros 0, 2ºB, Villaserena. Contrato de alquiler desde el 1 de noviembre (PDF disponible).
Necesita el padrón para inscribir a su hijo en el colegio y para la tarjeta sanitaria.
Disponible: lunes y martes por la mañana. email: gabriela.sa@sink.kinotest
"""
