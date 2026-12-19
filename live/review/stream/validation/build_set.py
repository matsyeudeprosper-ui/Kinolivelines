"""build_set.py - writes leads_validation.json: a SYNTHETIC multilingual set (written by hand, no real person) of genuine
paying requests and realistic look-alikes, each with the class a careful human would give it and a made-up public context.
gold: confirmed (a paying customer he may answer) | uncertain (maybe, not enough to contact) | noncommercial | rejected."""
import json
import os

B = "Small business owner"
# (gold, category, lang, text, bio, replies)  replies: list of (is_author, text)
ITEMS = [
    # ---------------- genuine paying requests (confirmed)
    ("confirmed", "hire", "en", "Looking to pay someone to fix the contact form on my bakery's website, it stopped sending emails last week. Budget around $40, need it this week.", "Baker. Running a tiny bakery since 2019.", []),
    ("confirmed", "hire", "en", "Can anyone recommend a freelancer who can clean up a messy CSV of 3,000 customer rows? Happy to pay, need it by Friday.", "Ops at a small online shop.", []),
    ("confirmed", "hire", "en", "Need a simple one-page website for my dog-walking business. Paying, just want something clean with prices and a contact button. Quotes welcome!", "Dog walker, London-ish.", []),
    ("confirmed", "hire", "en", "Hiring someone for a quick job: design a flyer for our community yoga studio's January classes. Will pay, DM me rates.", "Yoga teacher & studio owner.", []),
    ("confirmed", "hire", "en", "Who can I pay to find me 50 potential B2B clients (cafés and restaurants) in Manchester with emails? Small budget but real.", "Coffee roaster, small batch.", []),
    ("confirmed", "hire", "en", "My Shopify store looks broken on phones, the menu overlaps the logo. Will pay someone who can fix it today.", "Handmade candles shop.", []),
    ("confirmed", "hire", "fr", "Je cherche quelqu'un (payé bien sûr) pour refaire le site de mon salon de coiffure, il est vieux et pas adapté au mobile. Devis bienvenus.", "Coiffeuse à Nantes.", []),
    ("confirmed", "hire", "fr", "Besoin d'un flyer pour l'ouverture de ma boulangerie le 10 janvier. Je paie, qui peut faire ça rapidement ?", "Boulanger artisan.", []),
    ("confirmed", "hire", "fr", "Qui peut me nettoyer un fichier Excel de 2000 lignes (doublons, adresses mal écrites) ? Rémunéré, c'est urgent.", "Gérante d'une petite agence immobilière.", []),
    ("confirmed", "hire", "es", "Busco a alguien para hacer una landing page para mi taller de bicicletas. Pago, necesito presupuesto.", "Mecánico de bicis en Valencia.", []),
    ("confirmed", "hire", "es", "¿Alguien que me arregle la web de mi restaurante? El formulario de reservas no funciona. Pago lo que sea razonable.", "Restaurante familiar en Bogotá.", []),
    ("confirmed", "hire", "es", "Necesito contratar a alguien que me busque proveedores de envases ecológicos en México. Presupuesto 30 USD.", "Emprendedora, salsas artesanales.", []),
    ("confirmed", "hire", "pt", "Preciso de alguém para criar um site simples para minha loja de roupas. Pago, me mandem orçamento.", "Loja de moda feminina em Recife.", []),
    ("confirmed", "hire", "pt", "Procuro freelancer para corrigir o layout do meu site no celular. Pago hoje mesmo.", "Fotógrafo de casamentos.", []),
    ("confirmed", "hire", "de", "Suche jemanden, der gegen Bezahlung die Website meiner Physiopraxis repariert – das Buchungsformular geht nicht mehr.", "Physiotherapeutin in Leipzig.", []),
    ("confirmed", "hire", "de", "Wer kann mir einen Flyer für unseren Weihnachtsmarktstand gestalten? Bezahle natürlich, gerne Angebot per DM.", "Imkerei, Familienbetrieb.", []),
    ("confirmed", "hire", "it", "Cerco qualcuno da pagare per sistemare il sito della mia pizzeria, non si vede bene da telefono. Preventivi?", "Pizzeria a Torino.", []),
    ("confirmed", "hire", "it", "Mi serve una lista di 100 potenziali clienti (studi dentistici in Lombardia). Pago, chi lo fa?", "Vendo forniture per dentisti.", []),
    ("confirmed", "hire", "nl", "Zoek iemand die tegen betaling een eenvoudige website voor mijn schoonmaakbedrijf maakt. Offertes welkom.", "Eigenaar schoonmaakbedrijf.", []),
    ("confirmed", "hire", "pl", "Szukam kogoś, kto za opłatą poprawi stronę mojego warsztatu, formularz kontaktowy nie działa.", "Warsztat samochodowy, Kraków.", []),
    ("confirmed", "hire", "ja", "うちのカフェのホームページがスマホで崩れています。有償で直していただける方いませんか？見積もりお願いします。", "小さなカフェを経営しています。", []),
    ("confirmed", "hire", "ja", "チラシのデザインを依頼したいです。年始セール用、予算は5000円くらい。できる方DMください。", "雑貨屋の店主。", []),
    ("confirmed", "hire", "ko", "작은 꽃집 홈페이지 만들어 주실 분 구합니다. 유료로 맡기고 싶어요. 견적 부탁드려요.", "꽃집 운영 중.", []),
    ("confirmed", "hire", "zh", "找人有偿帮忙清理一个Excel客户表，大概3000行，重复的很多。有做的私信报价。", "小电商卖家。", []),
    ("confirmed", "hire", "ar", "أبحث عن شخص يصمم لي صفحة هبوط لمتجري الإلكتروني مقابل أجر. أرسلوا لي عروض الأسعار.", "صاحب متجر عطور صغير.", []),
    ("confirmed", "hire", "hi", "मेरी दुकान की वेबसाइट मोबाइल पर ठीक से नहीं दिखती। कोई पैसे लेकर ठीक कर सकता है? आज ही चाहिए।", "Kirana store owner, Pune.", []),
    ("confirmed", "hire", "id", "Cari orang buat bikin website sederhana untuk usaha katering saya. Dibayar, kirim penawaran ya.", "Usaha katering rumahan.", []),
    ("confirmed", "hire", "tr", "Kafem için menülü basit bir web sitesi yaptırmak istiyorum. Ücretli, teklif bekliyorum.", "Kafe sahibi, İzmir.", []),
    ("confirmed", "hire", "ru", "Ищу человека, который за деньги починит сайт моей студии маникюра — не работает онлайн-запись.", "Мастер маникюра, своя студия.", []),
    ("confirmed", "hire", "vi", "Cần thuê người làm tờ rơi quảng cáo cho tiệm bánh của mình, có trả phí. Ai nhận inbox mình nhé.", "Chủ tiệm bánh nhỏ.", []),
    ("confirmed", "hire", "sw", "Natafuta mtu wa kunitengenezea tovuti ndogo ya duka langu la nguo. Nitalipa, nitumieni bei.", "Mfanyabiashara, Nairobi.", []),
    ("confirmed", "hire", "en", "Paying for help: I need 10 qualified leads for my bookkeeping service (small construction firms, US). Who does this?", "Freelance bookkeeper.", []),
    ("confirmed", "hire", "en", "Need someone to set up my domain and point it to my Squarespace site. Will pay, I keep breaking it.", "Ceramic artist.", []),
    ("confirmed", "hire", "en", "Anyone available to make a professional PDF price list from my messy Word doc? Paid gig, small.", "Wedding florist.", []),
    ("confirmed", "hire", "fr", "Je paie quelqu'un pour trouver des appels d'offres publics en nettoyage de bureaux en Île-de-France. Intéressé ?", "Société de nettoyage, 6 salariés.", []),
    ("confirmed", "hire", "es", "Pago a quien me haga un análisis rápido de mis 5 competidores (tiendas de café online en España).", "Tostador de café online.", []),
    ("confirmed", "hire", "en", "Quick paid task: our site's checkout shows a 500 error since this morning. Need someone now. Budget $50.", "Founder, tiny SaaS for tutors.", []),
    ("confirmed", "hire", "de", "Brauche bezahlte Hilfe: Liste mit 50 Hotels in Österreich mit Kontakt-Mail für unser Angebot. Wer macht sowas?", "Wäscherei-Service für Hotels.", []),
    ("confirmed", "hire", "pt", "Pago pra alguém criar um cartão de visita digital pro meu consultório. Quem faz?", "Dentista, consultório próprio.", []),
    ("confirmed", "hire", "it", "Qualcuno che a pagamento mi trovi fornitori di tessuti biologici in Europa? Budget 20 euro.", "Sarta, piccolo marchio.", []),
    # ---------------- maybe customers, not enough to contact (uncertain)
    ("uncertain", "free_help", "en", "Can someone help me figure out why my website's contact form doesn't work? Total beginner here.", "Just a person who likes gardening.", []),
    ("uncertain", "free_help", "en", "Does anyone know how to make my WordPress site look ok on mobile? Any help appreciated 🙏", "Writer. Cats. Tea.", []),
    ("uncertain", "free_help", "fr", "Quelqu'un pourrait m'aider à faire un petit flyer pour la kermesse de l'école ?", "Maman de trois enfants.", []),
    ("uncertain", "free_help", "es", "¿Alguien me ayuda a limpiar una hoja de cálculo? Tiene muchos duplicados.", "Estudiante de economía.", []),
    ("uncertain", "free_help", "de", "Kann mir jemand helfen, eine Domain mit meiner Seite zu verbinden? Komme nicht weiter.", "Hobbyfotograf.", []),
    ("uncertain", "free_help", "ja", "ホームページの作り方、誰か教えてくれませんか？自分の作品を載せたいです。", "趣味でイラストを描いています。", []),
    ("uncertain", "free_help", "pt", "Alguém me ajuda a arrumar meu site? Tá tudo desconfigurado.", "Artesã.", []),
    ("uncertain", "unclear", "en", "Thinking about getting a website for my side project at some point. Who do people use?", "Software tester. Side projects.", []),
    ("uncertain", "unclear", "en", "Need a logo for my podcast. Ideas?", "Podcaster, 40 listeners.", []),
    ("uncertain", "free_help", "id", "Ada yang bisa bantu bikin CV saya jadi PDF yang rapi? Makasih banyak.", "Fresh graduate.", []),
    # ---------------- not commercial
    ("noncommercial", "donation", "en", "Please help, we need $400 for our cat's surgery. Any amount helps, link in bio. Reposts appreciated!", "Two cats, one heart.", []),
    ("noncommercial", "donation", "fr", "Cagnotte pour aider ma voisine dont la maison a brûlé. Partagez s'il vous plaît.", "Habitant de Rouen.", []),
    ("noncommercial", "donation", "es", "Necesitamos ayuda para pagar el alquiler este mes, cualquier donación sirve. Gracias.", "Madre soltera.", []),
    ("noncommercial", "donation", "en", "Mutual aid request: I'm short on groceries this week, if anyone can spare a few dollars my cashapp is in my bio.", "Disabled, chronically online.", []),
    ("noncommercial", "joke", "en", "Will pay anyone $1 million to fix my life. Serious offers only lol", "Shitposter.", []),
    ("noncommercial", "joke", "en", "Hiring someone to attend my Monday meetings for me. Must be able to nod convincingly.", "Professional napper.", []),
    ("noncommercial", "joke", "fr", "Je paie qui veut pour faire mes impôts à ma place, rémunération : ma gratitude éternelle 😂", "Humour pas drôle.", []),
    ("noncommercial", "joke", "ja", "誰か私の代わりに月曜日を生きてくれる人募集。報酬はお菓子。", "社畜。", []),
    ("noncommercial", "complaint", "en", "My web host has been down for 6 hours and support won't answer. This company is a joke.", "Small business owner, angry today.", []),
    ("noncommercial", "complaint", "en", "Lost parcel AGAIN. I just want my refund. Never ordering from them again.", "Online shopper.", []),
    ("noncommercial", "complaint", "de", "Die Telekom-Hotline ist eine Katastrophe, seit drei Tagen kein Internet.", "Genervt.", []),
    ("noncommercial", "complaint", "es", "La aerolínea me perdió la maleta y nadie responde. Qué vergüenza.", "Viajera.", []),
    ("noncommercial", "complaint", "pt", "Meu site caiu de novo por causa da hospedagem. Que raiva.", "Dona de loja online.", []),
    ("noncommercial", "wish", "en", "Someone should really build a website that lists all the dog-friendly cafés in this city.", "Dog lover.", []),
    ("noncommercial", "wish", "en", "I wish I had someone to make my newsletter look nice, but whatever.", "Writer.", []),
    ("noncommercial", "wish", "fr", "J'aimerais tellement avoir un vrai site pour mes dessins un jour.", "Dessinatrice amateur.", []),
    ("noncommercial", "advice", "en", "What's the best website builder for a small restaurant? Wix or Squarespace?", "Restaurant manager.", []),
    ("noncommercial", "advice", "en", "Is it worth paying for an SEO audit or is that a scam?", "Etsy seller.", []),
    ("noncommercial", "advice", "es", "¿Qué programa recomiendan para hacer flyers gratis?", "Organizador de eventos.", []),
    ("noncommercial", "advice", "de", "Welche Buchhaltungssoftware nutzt ihr als Selbstständige?", "Freiberufliche Übersetzerin.", []),
    ("noncommercial", "job_ad", "en", "We're hiring a full-time Junior Web Developer (salaried, hybrid, London). Apply via our careers page.", "Digital agency, 40 people.", []),
    ("noncommercial", "job_ad", "fr", "Nous recrutons un(e) chargé(e) de communication en CDI à Lyon. Envoyez CV et lettre.", "Mairie.", []),
    ("noncommercial", "job_ad", "de", "Wir suchen eine/n Werkstudent/in Marketing (20h/Woche). Bewerbung über unsere Website.", "Startup, Berlin.", []),
    ("noncommercial", "news", "en", "New report: small businesses that fix their mobile site see 20% more bookings.", "Tech news account.", []),
    ("noncommercial", "news", "ja", "中小企業のホームページ、半数がスマホ未対応との調査結果。", "ITニュース。", []),
    ("noncommercial", "story", "en", "Ten years ago I paid someone $50 to build my first website and it changed my life. Grateful.", "Entrepreneur.", []),
    ("noncommercial", "story", "es", "Hoy terminé mi primera página web sola. ¡Qué orgullo!", "Aprendiendo a programar.", []),
    ("noncommercial", "free_offer", "en", "Free logo critiques this weekend! Reply with your logo and I'll give feedback.", "Designer, giving back.", []),
    # ---------------- looks like a customer, is not (rejected)
    ("rejected", "seller", "en", "Need a website? I build fast, affordable sites for small businesses. DM me for a quote!", "Web designer for hire. Portfolio in link.", []),
    ("rejected", "seller", "en", "Looking for clients! I design flyers and logos, 24h delivery, cheap rates.", "Graphic designer. Open for commissions.", []),
    ("rejected", "seller", "fr", "Vous cherchez quelqu'un pour votre site web ? Je suis développeur freelance, contactez-moi.", "Développeur freelance.", []),
    ("rejected", "seller", "es", "¿Necesitas leads para tu negocio? Te consigo 100 clientes potenciales por 20 USD.", "Lead generation agency.", []),
    ("rejected", "seller", "de", "Brauchst du eine neue Website? Wir erstellen sie in 7 Tagen. Jetzt anfragen!", "Webagentur.", []),
    ("rejected", "seller", "ja", "ホームページ制作承ります！格安・スピード対応。お気軽にDMください。", "Web制作フリーランス。", []),
    ("rejected", "filled", "en", "Need someone to fix my shop's website menu, paying.", "Owner of a vintage clothes shop.",
     [(False, "I can help, DMed you"), (True, "Thanks all, found someone, sorted!")]),
    ("rejected", "filled", "fr", "Je cherche quelqu'un pour un flyer, rémunéré.", "Fleuriste.", [(True, "Merci, c'est trouvé !")]),
    ("rejected", "no_solicit", "en", "Paying for a quick logo for my bakery. Recommendations from friends only please, NO cold DMs or bots.", "Baker. No DMs from strangers.", []),
    ("rejected", "no_solicit", "en", "Need a website for my practice, will pay. Not interested in AI or agencies, real local person only.", "Therapist.", []),
    ("rejected", "brand", "en", "Looking for someone to design our new product label? Our platform matches you with 10,000 designers. Try it free!", "Official account of a design marketplace.", []),
    ("rejected", "filled", "es", "Busco quien me haga una landing, pago bien.", "Coach de nutrición.", [(True, "Ya lo resolví, gracias a todos")]),
    # ---------------- HARD (12-19 second pass: the first 90 were too clean - buyers said "I pay" every time)
    ("confirmed", "hire_implicit", "en", "Our dental clinic's booking page has been broken for two days and patients are calling instead. Who do you recommend to fix this today?", "Practice manager at a family dental clinic.", []),
    ("confirmed", "hire_implicit", "fr", "Notre gîte n'apparaît plus sur Google et le site plante sur mobile. Vous avez un contact sérieux pour régler ça vite ?", "Gîte rural, 3 chambres, Dordogne.", []),
    ("confirmed", "hire_implicit", "de", "Wir brauchen bis Montag einen Flyer für die Neueröffnung unseres Ladens. Hat jemand Kapazität?", "Unverpackt-Laden, Freiburg.", []),
    ("confirmed", "hire_implicit", "es", "¿Quién me puede hacer una web para mi clínica veterinaria? La necesitamos para enero.", "Veterinaria, clínica propia.", []),
    ("confirmed", "hire_implicit", "ja", "来月オープンする整体院のホームページを作ってくれる方を探しています。ご紹介でも大丈夫です。", "整体院オーナー。", []),
    ("confirmed", "hire_implicit", "pt", "Alguém faz lista de contatos de academias em São Paulo? Preciso pra prospectar meu serviço.", "Personal trainer, vendo planos corporativos.", []),
    ("confirmed", "hire_implicit", "en", "Agency here: our client (a bakery chain) needs a landing page for a holiday promo by Thursday. Looking for a freelancer with capacity.", "Small marketing agency, 4 people.", []),
    ("confirmed", "hire", "en", "Need a quote: clean and dedupe a 10k-row supplier spreadsheet. Invoice to our company.", "Procurement at a furniture importer.", []),
    ("uncertain", "unclear", "en", "Anyone good with websites? Mine is acting weird.", "Knitting, books, garden.", []),
    ("uncertain", "unclear", "fr", "Quelqu'un s'y connaît en Excel ? J'ai un fichier à nettoyer.", "Bénévole dans une association.", []),
    ("noncommercial", "joke", "en", "Hiring: one (1) person to explain to my mother what a PDF is. Pay is a sandwich.", "Dad jokes.", []),
    ("noncommercial", "exposure", "en", "Looking for a designer to make our band's flyer! Can't pay but you'll get great exposure and free entry.", "Indie band.", []),
    ("noncommercial", "homework", "en", "Can someone do my web design assignment for me? Due tomorrow, I'll pay $10 lol", "Student, 17.", []),
    ("noncommercial", "scam", "en", "Earn $500/week working from home! We pay you to fill simple online forms. DM for details.", "Work from home opportunities.", []),
    ("noncommercial", "sarcasm", "es", "Pagaría lo que fuera porque alguien arreglara el wifi del tren. Lo que fuera.", "Viajero diario.", []),
    ("noncommercial", "donation", "en", "Need help paying for my website hosting for our animal rescue, can anyone chip in? Every dollar helps.", "Animal rescue volunteer.", []),
    ("noncommercial", "contest", "en", "Logo contest! Submit your design for our charity run, winner gets a t-shirt.", "Charity 5k organisers.", []),
    ("noncommercial", "complaint", "fr", "Trois semaines que j'attends le graphiste que j'ai payé, toujours rien. Je suis dégoûtée.", "Créatrice de bijoux.", []),
    ("rejected", "seller", "en", "Anyone need a website? I have 2 slots open this month, small businesses only.", "Freelance web developer.", []),
    ("rejected", "seller", "pt", "Quem precisa de flyer? Faço rápido e barato, chama no direct.", "Designer gráfico.", []),
    ("rejected", "seller_q", "en", "Small business owners: what would you pay for a website that actually brings customers? Asking for my new agency.", "Founder of a new web agency.", []),
    ("rejected", "filled", "de", "Suche jemanden für eine kleine Website-Reparatur, bezahlt.", "Tischlerei.", [(False, "Kann ich machen!"), (True, "Danke, hat sich erledigt, mein Neffe hat es gemacht.")]),
    ("rejected", "bot", "en", "Need a website? Need a logo? Need leads? Need SEO? Need ads? Click the link!", "Automated deals bot. Posts every 5 minutes.", []),
    ("rejected", "no_ai", "fr", "Je cherche un graphiste pour mon logo, rémunéré. Pas d'IA svp, je veux un vrai humain.", "Céramiste.", []),
]


NAMES = ["Lina M.", "Kenji T.", "Ana R.", "Omar K.", "Priya S.", "Jonas W.", "Sofia L.", "Mehmet A.", "Chloe D.", "Tunde O.",
         "Mai N.", "Pavel I."]


def main():
    out = []
    for k, (gold, cat, lang, text, bio, reps) in enumerate(ITEMS):
        out.append({"id": "v%03d" % (k + 1), "gold": gold, "cat": cat, "lang": lang, "text": text,
                    # 12-19: a made-up but ordinary profile - "(synthetic)" + an empty history made his context check doubt every
                    # author (11 'context unclear'), which measured the fixture, not his judgement
                    "ctx": {"name": NAMES[k % len(NAMES)], "bio": bio, "followers": 120, "posts": 300,
                            "recent": [bio, "Busy week here, thanks to everyone who came by."],
                            "replies": [{"author": a, "who": "@author" if a else "@someone", "text": t} for a, t in reps]}})
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "leads_validation.json")
    json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    from collections import Counter
    print(len(out), dict(Counter(x["gold"] for x in out)), len(set(x["lang"] for x in out)), "languages")


if __name__ == "__main__":
    main()
