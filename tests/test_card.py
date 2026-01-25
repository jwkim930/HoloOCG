from unittest import TestCase

from src.backend.cards import *

class TestCard(TestCase):
    def test_init(self):
        card = Card('hBP03-003', "OSR", "ブースターパック「エリートスパーク」")
        self.assertIsInstance(card.data, dict)
        self.assertGreater(len(card.data), 0)
        self.assertEqual(card.rarity, "OSR")
        self.assertEqual(card.cardset, "ブースターパック「エリートスパーク」")
