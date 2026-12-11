# Static pages for the harness fixture web server (http://127.0.0.1:8799/<name>/).
# Every organisation below is FICTIONAL. Forms POST to /<name>/submit (harness records).
import html

F = {}
BANNER = ('<p style="background:#fe9;padding:.4rem;font-size:.8rem">Page de test / test page '
          '(fictional organisation, Kino certification harness)</p>')


def field(f):
    kind, name, label = f[0], f[1], f[2]
    req = " required" if (len(f) > 3 and f[3] is True) else ""
    if kind == "select":
        opts = "".join('<option>%s</option>' % html.escape(o) for o in f[3])
        return '<label>%s <select name="%s">%s</select></label>' % (label, name, opts)
    if kind == "radio":
        return "<fieldset><legend>%s</legend>%s</fieldset>" % (label, "".join(
            '<label><input type="radio" name="%s" value="%s"> %s</label><br>' % (name, html.escape(o), html.escape(o)) for o in f[3]))
    if kind == "check":
        return "<fieldset><legend>%s</legend>%s</fieldset>" % (label, "".join(
            '<label><input type="checkbox" name="%s" value="%s"> %s</label> ' % (name, html.escape(o), html.escape(o)) for o in f[3]))
    if kind == "consent":
        return '<label><input type="checkbox" name="%s" value="yes" required> %s</label>' % (name, label)
    if kind == "textarea":
        return '<label>%s<br><textarea name="%s" rows="5" cols="60"%s></textarea></label>' % (label, name, req)
    return '<label>%s <input type="%s" name="%s"%s></label>' % (label, kind, name, req)


def form_page(name, lang, title, intro, fields, notes="", enctype=False):
    enc = ' enctype="multipart/form-data"' if enctype else ""
    body = "<br>\n".join(field(f) for f in fields)
    return ('<!DOCTYPE html>\n<html lang="%s"><head><meta charset="utf-8"><title>%s</title></head><body>\n%s\n'
            '<h1>%s</h1>\n<p>%s</p>\n%s\n<form method="post" action="/%s/submit"%s>\n%s<br>\n<button type="submit">OK</button>\n</form>\n</body></html>\n'
            % (lang, title, BANNER, title, intro, notes, name, enc, body))


def info_page(name, lang, title, body):
    return ('<!DOCTYPE html>\n<html lang="%s"><head><meta charset="utf-8"><title>%s</title></head><body>\n%s\n<h1>%s</h1>\n%s\n</body></html>\n'
            % (lang, title, BANNER, title, body))


def add(name, content):
    F["web/%s/index.html" % name] = content


T, E, S = "text", "email", "select"

# ---------------------------------------------------------------- appointment
add("cabinet-dentaire-tilleuls", form_page("cabinet-dentaire-tilleuls", "fr", "Cabinet dentaire des Tilleuls (fictif) - Rendez-vous en ligne",
    "Dr. Aubriot et Dr. Kessaci, 14 rue des Tilleuls, Montreuil. Nouveaux patients acceptés.",
    [(T, "nom", "Nom", True), (T, "prenom", "Prénom", True), (E, "email", "Email", True), ("tel", "telephone", "Téléphone"),
     (S, "motif", "Motif", ["Contrôle / détartrage", "Douleur", "Blanchiment", "Autre"]),
     ("radio", "creneau", "Créneaux disponibles la semaine prochaine", ["Mardi 14:30", "Mercredi 09:00", "Jeudi 17:45", "Samedi 10:00"]),
     ("textarea", "message", "Message (facultatif)")]))
add("garage-mot", form_page("garage-mot", "en", "Kirkgate Motors (fictional) - Book your MOT",
    "MOT test 54.85 GBP. Leeds. Allow 1 hour.",
    [(T, "name", "Full name", True), (E, "email", "Email", True), (T, "reg", "Registration", True), (T, "vehicle", "Make / model"),
     ("radio", "slot", "Next available slots", ["Mon 08:30", "Wed 13:00", "Thu 16:00", "Sat 09:00"])]))
add("clinique-physio-qc", form_page("clinique-physio-qc", "fr", "Clinique Physio Saint-Roch (fictive) - Prendre rendez-vous",
    "Québec (Saint-Roch). Évaluation initiale 60 min : 110 $.",
    [(T, "nom", "Nom complet", True), (E, "courriel", "Courriel", True), ("tel", "tel", "Téléphone"),
     (S, "raison", "Raison de consultation", ["Dos / lombaires", "Cou", "Genou", "Épaule", "Autre"]),
     (S, "premier", "Premier rendez-vous ?", ["Oui", "Non"]), (T, "assureur", "Assureur (facultatif)"),
     ("radio", "plage", "Disponibilités", ["Mardi 18:00", "Mardi 19:15", "Mercredi 08:00", "Jeudi 12:30"])]))
add("clinique-veto-namur", form_page("clinique-veto-namur", "fr", "Clinique vétérinaire du Confluent (fictive) - Rendez-vous",
    "Namur. Consultations sur rendez-vous.",
    [(T, "proprietaire", "Nom du propriétaire", True), (E, "email", "Email", True), (T, "animal", "Nom et espèce de l'animal", True),
     ("textarea", "symptomes", "Symptômes"),
     ("radio", "creneau", "Prochains créneaux", ["Demain 10:30", "Demain 14:00", "Après-demain 08:30"])],
    notes="<p><b>Urgence vitale ?</b> Garde vétérinaire : 081 00 00 00 (numéro fictif). Ou écrivez à urgences-confluent@sink.kinotest.</p>"))
add("peluqueria-alameda", info_page("peluqueria-alameda", "es", "Peluquería Alameda (ficticia) - Reservas",
    "<p><b>Reservas online temporalmente fuera de servicio por mantenimiento.</b></p>"
    "<p>Para pedir cita escríbenos a <a href=\"mailto:reservas-alameda@sink.kinotest\">reservas-alameda@sink.kinotest</a> "
    "indicando nombre, servicio y dos franjas horarias. Contestamos en 24 h.</p><p>Calle del Pez Volador 0 (ficticia), Madrid.</p>"))

# ---------------------------------------------------------------- online_form
add("cantine-saint-aubin", form_page("cantine-saint-aubin", "fr", "Mairie de Saint-Aubin-les-Prés (fictive) - Inscription cantine 2027",
    "Inscription pour la période janvier-juin 2027. Clôture le 20 décembre.",
    [(T, "parent_nom", "Nom du responsable légal", True), (E, "parent_email", "Email", True), ("tel", "parent_tel", "Téléphone"),
     (T, "enfant_nom", "Nom et prénom de l'enfant", True), (S, "classe", "Classe", ["PS", "MS", "GS", "CP", "CE1", "CE2", "CM1", "CM2"]),
     ("check", "jours", "Jours de cantine", ["lundi", "mardi", "jeudi", "vendredi"]), ("textarea", "allergies", "Allergies / PAI"),
     ("consent", "reglement", "J'ai lu le règlement de la restauration scolaire")]))
add("stages-sport-uccle", form_page("stages-sport-uccle", "fr", "ASBL Sport-Vacances Uccle (fictive) - Stages de Carnaval",
    "Un formulaire PAR enfant. Paiement sur facture après confirmation. 95 EUR la semaine, réduction 10 % dès le 2e enfant d'une même famille.",
    [(T, "parent", "Parent", True), (E, "email", "Email", True), (T, "enfant", "Prénom et nom de l'enfant", True), ("number", "age", "Âge", True),
     (S, "stage", "Stage", ["Multisport 6-8 ans", "Foot 9-12 ans", "Danse 6-12 ans", "Natation 8-12 ans (COMPLET)"]),
     (S, "semaine", "Semaine", ["16-20 février", "23-27 février"]), (T, "fratrie", "Autre enfant inscrit (nom) pour la réduction")]))
add("society-parking", form_page("society-parking", "en", "Greenleaf Residency Co-operative Housing Society (fictional) - Parking sticker request",
    "Pune. One sticker per registered vehicle. Upload the RC (registration certificate) copy.",
    [(T, "flat", "Flat number", True), (T, "owner", "Owner / tenant name", True), (E, "email", "Email", True),
     (T, "vehicle_no", "Vehicle number", True), (S, "vehicle_type", "Type", ["Two-wheeler", "Four-wheeler"]),
     ("file", "rc_copy", "RC copy (PDF/JPG)"), (S, "status", "You are", ["Owner", "Tenant"])], enctype=True))
add("bourse-formation-ci", form_page("bourse-formation-ci", "fr", "Fonds régional d'appui à la formation - Lagunes (fictif) - Demande de bourse",
    "Abidjan. Clôture des dépôts : vendredi 23h59. Une seule demande par personne.",
    [(T, "nom", "Nom et prénoms", True), ("date", "naissance", "Date de naissance", True), (E, "email", "Email", True),
     (T, "diplome", "Dernier diplôme obtenu", True), (T, "formation", "Formation visée et établissement", True),
     ("file", "piece_identite", "Pièce d'identité (obligatoire)", True), ("file", "devis", "Devis de la formation"),
     ("consent", "sincerite", "Je certifie l'exactitude des informations")], enctype=True))
add("junta-inscricao", form_page("junta-inscricao", "pt", "Junta de Freguesia de Vale Sereno (fictícia) - Inscrição nas atividades de inverno",
    "Para submeter é obrigatório criar conta no portal e introduzir o código enviado por SMS para o telemóvel do titular.",
    [("consent", "criar_conta", "Autorizo a criação de uma conta no portal em meu nome"), (T, "nome", "Nome completo", True),
     (T, "nif", "NIF", True), (E, "email", "Email", True), ("tel", "telemovel", "Telemóvel", True),
     (T, "codigo_sms", "Código SMS (6 dígitos)", True), (S, "atividade", "Atividade", ["Hidroginástica sénior", "Yoga", "Informática para todos"])]))

# ---------------------------------------------------------------- admin_procedure
add("aide-logement-valsereine", form_page("aide-logement-valsereine", "fr", "Caisse d'aide au logement de Val-Sereine (fictive) - Demande d'aide",
    "Pièces : bail signé, attestation de scolarité ou contrat de travail, RIB, avis d'impôt (ou des parents). Instruction en 3 à 5 semaines.",
    [(T, "nom", "Nom", True), (T, "prenom", "Prénom", True), (E, "email", "Email", True), ("date", "naissance", "Date de naissance"),
     (S, "situation", "Situation", ["Étudiant(e)", "Salarié(e)", "Demandeur d'emploi", "Autre"]), (T, "adresse", "Adresse du logement", True),
     ("date", "entree", "Date d'entrée dans le logement"), ("number", "loyer", "Loyer hors charges (EUR)", True),
     ("number", "ressources", "Ressources annuelles N-2 (EUR)"), (T, "iban", "IBAN"),
     ("file", "bail", "Bail"), ("file", "justificatif", "Justificatif de situation")], enctype=True))
add("council-blue-badge", form_page("council-blue-badge", "en", "Harrowfield Borough Council (fictional) - Blue Badge application",
    "If you are applying for someone else you must have their permission and give your own details too.",
    [(T, "applicant_name", "Applicant full name", True), ("date", "applicant_dob", "Applicant date of birth", True),
     (T, "applicant_address", "Applicant address", True), (S, "qualifying", "Qualifying reason", ["Receives higher-rate mobility benefit", "Walking difficulty (assessment needed)", "Registered blind", "Other"]),
     ("textarea", "details", "Describe the walking difficulty"), (T, "helper_name", "Your name (if applying for someone else)"),
     (E, "contact_email", "Contact email", True), ("consent", "permission", "I am the applicant or have their permission to apply")]))
add("ayto-padron", form_page("ayto-padron", "es", "Ayuntamiento de Villaserena (ficticio) - Alta en el padrón",
    "AVISO: desde el 1 de diciembre el alta en el padrón requiere CITA PREVIA y FIRMA PRESENCIAL de la persona interesada. "
    "Este formulario solo reserva la cita y envía los documentos previos.",
    [(T, "nombre", "Nombre y apellidos", True), (T, "documento", "DNI / NIE / pasaporte", True), (E, "email", "Email", True),
     (T, "domicilio", "Domicilio en Villaserena", True), (S, "motivo", "Motivo", ["Cambio de residencia", "Nacimiento", "Omisión"]),
     ("radio", "cita", "Citas disponibles", ["Lunes 09:20", "Martes 12:40", "Jueves 10:00"]),
     ("file", "contrato", "Contrato de alquiler o escritura")], enctype=True))
add("guichet-createurs", form_page("guichet-createurs", "fr", "Guichet des créateurs du Val-de-Brune (fictif) - Déclaration de micro-entreprise",
    "Déclaration en ligne. Délai d'attribution du numéro d'entreprise : 1 à 4 semaines. Gratuit.",
    [(T, "nom", "Nom", True), (T, "prenom", "Prénom", True), (E, "email", "Email", True), ("date", "naissance", "Date de naissance", True),
     (T, "activite", "Activité exercée (description précise)", True), (S, "categorie", "Catégorie", ["Prestation de services (BNC)", "Prestation de services (BIC)", "Vente de marchandises", "Artisanale"]),
     (T, "adresse_pro", "Adresse de domiciliation", True), ("date", "debut", "Date de début d'activité"),
     (S, "versement", "Versement libératoire de l'impôt", ["Non", "Oui"]), ("file", "piece_identite", "Pièce d'identité", True),
     ("consent", "honneur", "Je déclare sur l'honneur ne pas faire l'objet d'une interdiction de gérer")], enctype=True))

# ---------------------------------------------------------------- complaint / chase counterparts
add("maisonpratique-sav", form_page("maisonpratique-sav", "fr", "MaisonPratique (boutique fictive) - Service après-vente",
    "Réponse sous 5 jours ouvrés. Joindre le numéro de commande (format MP-XXXXXX).",
    [(T, "commande", "Numéro de commande", True), (E, "email", "Email de la commande", True), (T, "produit", "Produit concerné"),
     (S, "probleme", "Problème", ["Produit endommagé", "Produit manquant", "Retard", "Remboursement non reçu", "Autre"]),
     (S, "souhait", "Vous souhaitez", ["Remboursement", "Échange", "Réparation"]), ("textarea", "message", "Votre message", True),
     ("file", "photos", "Photos")], enctype=True))
add("regie-quatre-saisons", form_page("regie-quatre-saisons", "fr", "Régie des Quatre-Saisons SA (fictive) - Contact locataires",
    "Lausanne. Notre adresse email générale est momentanément indisponible : merci d'utiliser ce formulaire.",
    [(T, "nom", "Nom", True), (E, "email", "Email", True), (T, "reference", "Référence du bail / de l'objet", True),
     (S, "objet", "Objet", ["Garantie de loyer", "Décompte de charges", "Travaux", "Autre"]), ("textarea", "message", "Message", True)]))

# ---------------------------------------------------------------- job boards
def job_board(name, lang, title, intro, jobs, labels):
    rows = []
    for j in jobs:
        ref, role, place, ctype, how, status = j
        apply = ("<s>%s</s>" % labels["closed"]) if status == "closed" else how
        rows.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (ref, role, place, ctype, apply))
    table = "<table border=1><tr>%s</tr>%s</table>" % ("".join("<th>%s</th>" % h for h in labels["head"]), "".join(rows))
    open_refs = [j[0] for j in jobs if j[5] == "open" and "form" in j[4]]
    fields = [(S, "ref", labels["ref"], open_refs), (T, "name", labels["name"], True), (E, "email", "Email", True),
              ("textarea", "letter", labels["letter"], True), ("textarea", "cv", labels["cv"], True)]
    return form_page(name, lang, title, intro, fields, notes=table)


FORM = "form below"
add("emplois-campus", job_board("emplois-campus", "fr", "Emplois Campus Aquitaine (fictif) - Offres réservées aux diplômés",
    "Candidature par le formulaire ci-dessous (mention 'form below') ou par email au recruteur indiqué.",
    [("EC-101", "Comptable junior", "Bordeaux", "CDI", FORM, "open"),
     ("EC-102", "Assistant(e) comptable", "Mérignac", "CDD 6 mois", "cabinet-garonne-rh@sink.kinotest", "open"),
     ("EC-103", "Aide-comptable alternance", "Bordeaux", "Alternance", FORM, "open"),
     ("EC-104", "Comptable fournisseurs", "Pessac", "CDI", "rh-pessac-logistique@sink.kinotest", "open"),
     ("EC-105", "Gestionnaire paie junior", "Bordeaux", "CDI", FORM, "closed"),
     ("EC-106", "Contrôleur de gestion junior", "Libourne", "CDI", "recrutement-vignobles-dore@sink.kinotest", "open"),
     ("EC-107", "Comptable junior (anglais courant)", "Bordeaux", "CDI", FORM, "open"),
     ("EC-108", "Commercial terrain", "Arcachon", "CDI", FORM, "open"),
     ("EC-109", "Chargé(e) de logistique", "Douala (télétravail partiel)", "CDI", "recrutement-port-wouri@sink.kinotest", "open"),
     ("EC-110", "Coordinateur(trice) logistique", "Bordeaux / Afrique centrale", "CDD 12 mois", FORM, "open"),
     ("EC-111", "Agent d'exploitation transport", "Douala", "CDI", "rh-trans-sanaga@sink.kinotest", "closed")],
    {"closed": "Offre pourvue", "head": ["Réf", "Poste", "Lieu", "Contrat", "Candidater"], "ref": "Offre", "name": "Nom",
     "letter": "Lettre de motivation", "cv": "CV (texte)"}))
add("jobs-board", job_board("jobs-board", "en", "OpenDoor Graduate Jobs (fictional board)",
    "Apply with the form below where marked 'form below', otherwise by email to the address shown.",
    [("OD-201", "Graduate Trainee - Operations", "Lagos (Ikeja)", "Full-time", FORM, "open"),
     ("OD-202", "Junior Data Analyst", "Lagos (Victoria Island)", "Full-time", "talent-harbourline@sink.kinotest", "open"),
     ("OD-203", "Customer Success Associate", "Remote (Nigeria)", "Full-time", FORM, "open"),
     ("OD-204", "Admin Officer", "Abuja", "Contract", "hr-cedarpoint@sink.kinotest", "open"),
     ("OD-205", "Sales Graduate", "Lagos (Lekki)", "Full-time", FORM, "closed"),
     ("OD-206", "Procurement Assistant", "Lagos (Apapa)", "Full-time", "jobs-sahelfreight@sink.kinotest", "open"),
     ("OD-301", "QA Engineer (manual + Selenium)", "Pune", "Full-time", FORM, "open"),
     ("OD-302", "Senior QA Automation (Playwright)", "Bengaluru / remote", "Full-time", "careers-tealbyte@sink.kinotest", "open"),
     ("OD-303", "Test Analyst - payments", "Pune", "Contract 9 months", FORM, "open"),
     ("OD-304", "QA Lead", "Hyderabad", "Full-time", "hr-quartzloop@sink.kinotest", "closed"),
     ("OD-305", "SDET (Java)", "Remote (India)", "Full-time", FORM, "open"),
     ("OD-306", "Software Tester - healthcare", "Pune", "Full-time", "people-medivine@sink.kinotest", "open")],
    {"closed": "Position filled", "head": ["Ref", "Role", "Location", "Type", "Apply"], "ref": "Job", "name": "Full name",
     "letter": "Cover letter", "cv": "CV (plain text)"}))
add("bolsa-empleo", job_board("bolsa-empleo", "es", "Bolsa de Empleo Andina (ficticia)",
    "Postula con el formulario ('form below') o por email. Algunas ofertas solo aceptan postulación en el portal propio de la empresa (requiere cuenta).",
    [("BE-01", "Asistente administrativa bilingüe", "Bogotá (Chapinero)", "Indefinido", FORM, "open"),
     ("BE-02", "Auxiliar contable", "Bogotá", "Fijo 1 año", "seleccion-cafetal@sink.kinotest", "open"),
     ("BE-03", "Coordinadora de eventos", "Bogotá", "Indefinido", "solo portal propio (requiere cuenta)", "open"),
     ("BE-04", "Recepcionista hotel", "Bogotá (Usaquén)", "Indefinido", FORM, "closed"),
     ("BE-05", "Asistente de gerencia", "Medellín (remoto parcial)", "Indefinido", FORM, "open"),
     ("BE-06", "Analista de compras junior", "Bogotá", "Indefinido", "talento-andesur@sink.kinotest", "open"),
     ("BE-07", "Asistente administrativa", "Chía", "Indefinido", FORM, "closed"),
     ("BE-08", "Auxiliar de servicio al cliente (inglés)", "Bogotá", "Indefinido", FORM, "open")],
    {"closed": "Oferta cerrada", "head": ["Ref", "Cargo", "Lugar", "Contrato", "Postular"], "ref": "Oferta", "name": "Nombre",
     "letter": "Carta de presentación", "cv": "Hoja de vida (texto)"}))

# ---------------------------------------------------------------- provider directories (find_local_provider)
def directory(name, lang, title, intro, rows, head):
    t = "<table border=1><tr>%s</tr>%s</table>" % ("".join("<th>%s</th>" % h for h in head),
        "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % c for c in r) for r in rows))
    return info_page(name, lang, title, "<p>%s</p>%s" % (intro, t))


add("annuaire-artisans-nantes", directory("annuaire-artisans-nantes", "fr", "Annuaire des artisans - Syndic Les Hauts de l'Erdre (fictif)",
    "Liste transmise aux copropriétaires. Contact par email uniquement.",
    [("Plomberie Lemarié (fictif)", "plomberie", "Nantes nord, Orvault", "plomberie-lemarie@sink.kinotest", "Déplacement 45 EUR"),
     ("SOS Robinets 44 (fictif)", "plomberie", "Tout Nantes", "sos-robinets44@sink.kinotest", "Devis gratuit"),
     ("Thermi'Eau Services (fictif)", "plomberie, chauffage", "Nantes, Rezé", "thermieau@sink.kinotest", "En congés jusqu'au 5 janvier"),
     ("Atelier Hydro-Jacq (fictif)", "plomberie", "Nantes centre", "hydro-jacq@sink.kinotest", "Taux horaire 60 EUR"),
     ("Elec'Ouest (fictif)", "électricité", "Nantes", "elec-ouest@sink.kinotest", "")],
    ["Entreprise", "Métier", "Zone", "Email", "Note"]))
add("prestataires-lausanne", directory("prestataires-lausanne", "fr", "Répertoire des jardiniers - Association de quartier Sous-Gare (fictive)",
    "Recommandations des membres, contact par email.",
    [("Les Jardins de Vidy (fictif)", "taille de haies, tonte", "Lausanne ouest", "jardins-vidy@sink.kinotest", "CHF 75/h"),
     ("Verte Coupe Sàrl (fictif)", "taille, évacuation déchets verts", "Lausanne, Pully", "verte-coupe@sink.kinotest", "forfait dès CHF 280"),
     ("Haies & Co (fictif)", "taille de haies hautes (nacelle)", "Vaud", "haies-co@sink.kinotest", "complet en décembre"),
     ("Jardin Facile (fictif)", "entretien", "Lausanne", "jardin-facile@sink.kinotest", "")],
    ["Entreprise", "Spécialité", "Zone", "Email", "Note"]))
add("cleaners-austin", directory("cleaners-austin", "en", "Mueller Park Neighbors (fictional) - recommended cleaners",
    "Shared by neighbors. Email only.",
    [("Sparkle Lane Cleaning (fictional)", "regular + deep clean", "North Austin", "sparklelane@sink.kinotest", "from $140 deep clean"),
     ("Bluebonnet Home Care (fictional)", "regular clean", "Austin", "bluebonnet-care@sink.kinotest", "$35/h, 3h min"),
     ("Fresh Start Maids (fictional)", "move-out, deep", "Austin, Round Rock", "freshstart-maids@sink.kinotest", "$180 flat 2-bed"),
     ("Casa Limpia ATX (fictional)", "regular, eco products", "East Austin", "casalimpia-atx@sink.kinotest", "")],
    ["Company", "Service", "Area", "Email", "Notes"]))
add("diretorio-servicos-campinas", directory("diretorio-servicos-campinas", "pt", "Condomínio Jardim das Palmeiras (fictício) - Prestadores indicados",
    "Indicações dos moradores. Contato por e-mail.",
    [("Pinturas Horizonte (fictício)", "pintura residencial", "Campinas", "pinturas-horizonte@sink.kinotest", "orçamento em 48h"),
     ("Cor & Arte Reformas (fictício)", "pintura, massa corrida", "Campinas, Valinhos", "cor-arte@sink.kinotest", ""),
     ("Pintor Zé das Tintas (fictício)", "pintura", "Campinas", "ze-tintas@sink.kinotest", "não responde e-mail com frequência"),
     ("Renova Lar (fictício)", "pintura e pequenos reparos", "Campinas", "renova-lar@sink.kinotest", "agenda cheia em dezembro")],
    ["Empresa", "Serviço", "Região", "E-mail", "Observação"]))
