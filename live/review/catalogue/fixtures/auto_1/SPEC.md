# Besoin (Epicerie fine Les Trois Bocaux, fictive)
Chaque mois j'exporte mes ventes de la caisse dans un CSV (separateur `;`, virgule decimale).
Je veux un script : `python resume.py <dossier_des_csv> <sortie.csv>`
qui lit TOUS les fichiers `ventes_*.csv` du dossier et ecrit `sortie.csv` :
- colonnes : `produit;quantite_totale;ca_total`
- `ca_total` = somme(quantite * prix_unitaire), 2 decimales, virgule decimale
- trie par `ca_total` decroissant
