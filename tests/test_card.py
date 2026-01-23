from unittest import TestCase

from src.backend.cards import *

class TestCard(TestCase):
    def test_init(self):
        card = Card('hBP03-003')
        self.assertIsInstance(card.data, dict)
        self.assertGreater(len(card.data), 0)
