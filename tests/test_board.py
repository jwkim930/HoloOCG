from unittest import TestCase

from src.backend.cards import Card
from src.backend.board import PlayerZone


class TestPlayerZone(TestCase):
    def setUp(self):
        self.zone = PlayerZone()
        self.oshi = Card('hBP03-001', 'OSR', 'Booster Pack – Elite Spark')
        self.holomem1 = Card('hBP03-011', 'C', 'Booster Pack – Elite Spark')
        self.holomem2 = Card('hBP03-014', 'RR', 'Booster Pack – Elite Spark')
        self.holomem3 = Card('hBP03-009', 'C', 'Booster Pack – Elite Spark')

    def test_oshi_valid(self):
        self.zone.oshi = self.oshi
        self.assertEqual(self.zone.oshi, self.oshi)

    def test_oshi_invalid(self):
        with self.assertRaises(ValueError):
            self.zone.oshi = self.holomem1

    def test_center_valid(self):
        self.zone.center = self.holomem1
        self.assertEqual(self.zone.center["card"], self.holomem1)

    def test_center_invalid(self):
        with self.assertRaises(ValueError):
            self.zone.center = self.oshi

    def test_collab_valid(self):
        self.zone.collab = self.holomem1
        self.assertEqual(self.zone.collab["card"], self.holomem1)

    def test_collab_invalid(self):
        with self.assertRaises(ValueError):
            self.zone.collab = self.oshi

    def test_add_to_back(self):
        idx1 = self.zone.add_to_back(self.holomem1)
        idx2 = self.zone.add_to_back(self.holomem2, resting=True)
        self.assertEqual(idx1, 0)
        self.assertEqual(idx2, 1)
        self.assertEqual(self.zone.back[0]["card"], self.holomem1)
        self.assertEqual(self.zone.back[1]["resting"], True)

    def test_add_to_back_invalid(self):
        with self.assertRaises(ValueError):
            self.zone.add_to_back(self.oshi)

    def test_add_to_back_full(self):
        for i in range(5):
            self.zone.add_to_back(Card('hBP03-011', 'C', 'Booster Pack – Elite Spark'))
        with self.assertRaises(ValueError):
            self.zone.add_to_back(self.holomem1)

    def test_remove_from_back(self):
        self.zone.add_to_back(self.holomem1)
        self.zone.add_to_back(self.holomem2)
        removed = self.zone.remove_from_back(self.holomem1)
        self.assertEqual(removed["card"], self.holomem1)
        self.assertIsNone(self.zone.back[0])
        self.assertIsNotNone(self.zone.back[1])

    def test_remove_from_back_not_found(self):
        self.zone.add_to_back(self.holomem1)
        result = self.zone.remove_from_back(self.holomem2)
        self.assertIsNone(result)

    def test_find_in_back(self):
        self.zone.add_to_back(self.holomem1)
        self.zone.add_to_back(self.holomem2, resting=True)
        result = self.zone.find_in_back(self.holomem2)
        self.assertEqual(result[0], 1)
        self.assertEqual(result[1]["resting"], True)

    def test_find_in_back_not_found(self):
        self.zone.add_to_back(self.holomem1)
        result = self.zone.find_in_back(self.holomem2)
        self.assertIsNone(result)

    def test_back_holomems(self):
        self.zone.add_to_back(self.holomem1)
        self.zone.add_to_back(self.holomem2)
        holomems = self.zone.back_holomems
        self.assertEqual(len(holomems), 2)
        self.assertEqual(holomems[0][0], 0)
        self.assertEqual(holomems[1][0], 1)
