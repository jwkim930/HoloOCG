import os
import json
import random

from definitions import ROOT_DIR

class Card:
    def __init__(self, card_id: str, rarity: str, cardset: str, image_lang: str = ""):
        data = None
        walk_root = os.path.join(ROOT_DIR, "data", "cards")
        for dirpath, dirnames, filenames in os.walk(walk_root):
            if dirpath != walk_root:  # skip scheme files
                if f"{card_id}.json" in filenames:
                    with open(os.path.join(dirpath, f"{card_id}.json"), 'r', encoding='utf-8') as f:
                        data = json.loads(f.read())
        if data is None:
            raise ValueError(f"card id {card_id} not found")
        self.data: dict[str, dict | list | str | int | float | bool | None] = data
        self.rarity: str = rarity
        self.cardset: str = cardset
        self.image_lang: str = image_lang
        self.card_type: str = data.get("type", "")  # oshi, holomem, support, cheer

    def copy(self) -> "Card":
        """Create a copy of this card (shares the same data dict)."""
        new_card = object.__new__(Card)
        new_card.data = self.data
        new_card.rarity = self.rarity
        new_card.cardset = self.cardset
        new_card.image_lang = self.image_lang
        new_card.card_type = self.card_type
        return new_card

    def get_image(self, lang: str = "") -> str | None:
        """
        Return the card's image name.

        :param lang: Fallback language if self.image_lang doesn't match.
        :return: The full path for the card image file.
                 Uses self.image_lang first, falls back to lang parameter,
                 then falls back to first image if no rarity/cardset match.
        """
        # Try self.image_lang first
        if self.image_lang in ['en', 'jp']:
            rarities = self.data[self.image_lang]["rarities"]
            cardsets = self.data[self.image_lang]["cardset"]
            images = self.data[self.image_lang]["images"]
            for i in range(len(rarities)):
                if self.rarity == rarities[i] and self.cardset == cardsets[i]:
                    return os.path.join(ROOT_DIR, images[i])

        # Fallback to lang parameter
        if lang in ['en', 'jp']:
            rarities = self.data[lang]["rarities"]
            cardsets = self.data[lang]["cardset"]
            images = self.data[lang]["images"]
            for i in range(len(rarities)):
                if self.rarity == rarities[i] and self.cardset == cardsets[i]:
                    return os.path.join(ROOT_DIR, images[i])

        # Fallback to first image in lang
        if lang in ['en', 'jp']:
            images = self.data[lang]["images"]
            if images:
                return os.path.join(ROOT_DIR, images[0])

        return None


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