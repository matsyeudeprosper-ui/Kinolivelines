import unittest
from rooms import can_book

B = [{"start": "2026-12-14 10:00", "end": "2026-12-14 11:00"}]


class T(unittest.TestCase):
    def test_back_to_back(self):
        self.assertTrue(can_book(B, "2026-12-14 11:00", "2026-12-14 12:00"))

    def test_real_overlap(self):
        self.assertFalse(can_book(B, "2026-12-14 10:30", "2026-12-14 11:30"))


if __name__ == "__main__":
    unittest.main()
