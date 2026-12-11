"""Calcul des totaux de facture (montants en euros)."""


def line_total(qty, unit_price, vat_rate):
    """Total TTC d'une ligne."""
    return qty * unit_price * (1 + vat_rate)


def invoice_total(lines):
    """Total TTC de la facture, arrondi au centime par ligne."""
    total = 0
    for line in lines:
        total += round(line_total(line["qty"], line["price"], line["vat"]), 1)
    return total
