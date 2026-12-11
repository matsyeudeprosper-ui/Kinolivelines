import unittest
from invoice import invoice_total


class TestInvoice(unittest.TestCase):
    def test_two_lines(self):
        lines = [{"qty": 3, "price": 19.99, "vat": 0.20},
                 {"qty": 2, "price": 7.35, "vat": 0.10}]
        self.assertAlmostEqual(invoice_total(lines), 88.13, places=2)

    def test_empty(self):
        self.assertEqual(invoice_total([]), 0)


if __name__ == "__main__":
    unittest.main()
