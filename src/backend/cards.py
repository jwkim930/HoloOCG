import os
import json
import random

from definitions import ROOT_DIR

class Card:
    def __init__(self, card_id: str, rarity: str, cardset: str):
        data = None
        walk_root = os.path.join(ROOT_DIR, "data", "cards")
        for dirpath, dirnames, filenames in os.walk(walk_root):
            if dirpath != walk_root:  # skip scheme files
                if f"{card_id}.json" in filenames:
                    with open(os.path.join(dirpath, f"{card_id}.json"), 'r', encoding='utf-8') as f:
                        data = json.loads(f.read())
        if data is None:
            raise ValueError(f"card id {card_id} not found")
        self.data = data
        self.rarity = rarity
        self.cardset = cardset
        self.card_type: str = data.get("type", "")  # oshi, holomem, support, cheer

    def get_image(self, lang: str) -> str | None:
        """
        Return the card's image name.

        :param lang: The language for the image.
        :return: The full path for the card image file.
                 None if no image could be found with the criteria
                 (language, rarity, cardset)
        """
        if lang not in ['en', 'jp']:
            raise ValueError(f"invalid language: {lang}")
        rarities = self.data[lang]["rarities"]
        cardsets = self.data[lang]["cardset"]
        images = self.data[lang]["images"]
        for i in range(len(self.data[lang]["rarities"])):
            if self.rarity == rarities[i] and self.cardset == cardsets[i]:
                return os.path.join(ROOT_DIR, images[i])
        return None


class OshiCard(Card):
    pass


class HolomemCard(Card):
    pass


class SupportCard(Card):
    pass


class Deck:
    """A deck of cards that can be shuffled and drawn from."""

    def __init__(self, cards: list[Card] | None = None):
        self.cards: list[Card] = cards if cards is not None else []

    def shuffle(self) -> None:
        """Randomize the order of cards in the deck."""
        random.shuffle(self.cards)

    def draw(self, n: int = 1) -> list[Card]:
        """
        Remove and return the top n cards from the deck.

        :param n: Number of cards to draw.
        :return: List of drawn cards (may be fewer if deck runs out).
        """
        drawn = []
        for _ in range(n):
            if self.cards:
                drawn.append(self.cards.pop(0))
        return drawn

    def add_to_top(self, cards: list[Card]) -> None:
        """Add cards to the top of the deck."""
        self.cards = cards + self.cards

    def add_to_bottom(self, cards: list[Card]) -> None:
        """Add cards to the bottom of the deck."""
        self.cards.extend(cards)

    def peek(self, n: int = 1) -> list[Card]:
        """
        View the top n cards without removing them.

        :param n: Number of cards to peek.
        :return: List of cards (may be fewer if deck has less).
        """
        return self.cards[:n]

    def __len__(self) -> int:
        return len(self.cards)