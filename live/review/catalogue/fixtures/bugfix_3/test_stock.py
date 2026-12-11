import os, unittest
from stock import load, low_stock
HERE = os.path.dirname(os.path.abspath(__file__))


class T(unittest.TestCase):
    def test_file(self):
        s = load(os.path.join(HERE, "inventaire.csv"))
        self.assertEqual(s["B11"], 120)
        self.assertEqual(low_stock(s), ["A02", "B10", "C03"])


if __name__ == "__main__":
    unittest.main()
