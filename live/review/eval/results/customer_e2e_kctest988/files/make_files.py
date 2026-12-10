"""make_files.py (2026-12-10) - Odile's two SYNTHETIC stock exports for customer test 3 (outside the catalogue).
Seeded, so the truth is known: answer_key.json lists every planted difference (never shown to Kino)."""
import csv, json, random
R = random.Random(988)
fam = [("EM", "Émail", ["bleu cobalt", "vert céladon", "blanc mat", "noir brillant", "rouge sang de boeuf", "ocre", "turquoise", "crème", "gris ardoise", "miel"], ["250 ml", "500 ml", "1 L"]),
       ("TB", "Terre", ["blanche chamotte", "rouge", "grès noir", "porcelaine", "faïence"], ["5 kg", "10 kg", "25 kg"]),
       ("PN", "Pinceau", ["éventail", "plat", "rond", "à engober", "mouilleur"], ["n°4", "n°8", "n°12"]),
       ("OU", "Outil", ["mirette", "estèque bois", "estèque métal", "fil à couper", "ébauchoir", "tournassin"], ["", "petit", "grand"]),
       ("FO", "Four", ["plaque enfournement", "pilier", "cône pyrométrique 06", "cône 6", "colle réfractaire"], ["", "lot 10", "lot 50"])]
items = []
for code, name, kinds, sizes in fam:
    n = 1
    for k in kinds:
        for s in sizes:
            items.append({"ref": "%s%03d" % (code, n), "lib": ("%s %s %s" % (name, k, s)).strip(), "pa": round(R.uniform(2, 60), 2), "q": R.randint(0, 40)})
            n += 1
R.shuffle(items)
items = items[:118]
key = {"only_till": [], "only_shop": [], "qty_diff": [], "price_diff": [], "dup_shop": [], "renamed": [], "sku_format": "shop SKU = 'XX-0nnn' for till 'XXnnn'"}
till, shop = [], []
for it in items:
    till.append([it["ref"], it["lib"], it["q"], ("%.2f" % it["pa"]).replace(".", ",")])
    r = R.random()
    if r < 0.06:
        key["only_till"].append(it["ref"]); continue
    sku = "%s-0%s" % (it["ref"][:2], it["ref"][2:])
    lib, q, pv = it["lib"], it["q"], round(it["pa"] * 2.1, 2)
    if R.random() < 0.15:
        lib = lib.replace("Émail", "Email").replace("n°", "No ").replace("Terre", "Argile").lower(); key["renamed"].append(it["ref"])
    if R.random() < 0.18:
        q = max(0, q + R.choice([-5, -3, -2, -1, 1, 2, 4, 10])); key["qty_diff"].append([it["ref"], it["q"], q])
    shop.append([sku, lib, q, "%.2f" % pv, "actif" if q else "rupture"])
    if R.random() < 0.03:
        shop.append([sku, lib + " (copie)", R.randint(0, 5), "%.2f" % pv, "brouillon"]); key["dup_shop"].append(sku)
for i in range(7):
    sku = "NV-0%03d" % (i + 1)
    shop.append([sku, R.choice(["Kit initiation modelage", "Tablier lin", "Carte cadeau 30 €", "Bon atelier 2 h", "Coffret émaux x6", "Tour à main", "Éponge naturelle"]), R.randint(1, 15), "%.2f" % R.uniform(8, 90), "actif"])
    key["only_shop"].append(sku)
R.shuffle(shop)
with open("export_caisse_2026-12-08.csv", "w", newline="", encoding="cp1252") as f:
    w = csv.writer(f, delimiter=";"); w.writerow(["Réf", "Désignation", "Stock", "Prix achat HT"]); w.writerows(till)
with open("export_boutique_en_ligne.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["sku", "title", "inventory_quantity", "price", "status"]); w.writerows(shop)
json.dump(key, open("answer_key.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(len(till), len(shop), {k: len(v) for k, v in key.items() if isinstance(v, list)})
