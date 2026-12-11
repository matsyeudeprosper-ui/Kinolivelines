import csv
import sys


def load(path):
    stock = {}
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f, delimiter=";")
        next(reader)
        for row in reader:
            ref, name, qty = row
            stock[ref] = stock.get(ref, 0) + int(qty)
    return stock


def low_stock(stock, threshold=5):
    """References a recommander : 5 ou moins."""
    return sorted(ref for ref, q in stock.items() if q <= threshold)


if __name__ == "__main__":
    s = load(sys.argv[1] if len(sys.argv) > 1 else "inventaire.csv")
    print("Stock bas :", ", ".join(low_stock(s)))
