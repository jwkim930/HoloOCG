import os
import json
import random
from typing import Self

from definitions import ROOT_DIR

class Card:
    _next_uid: int = 0

    def __init__(self, card_id: str, rarity: str, cardset: str, image_lang: str = ""):
        self.uid: int = Card._next_uid
        Card._next_uid += 1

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

    @classmethod
    def reset_uid_counter(cls):
        """Reset the UID counter. Called before network deck construction."""
        cls._next_uid = 0

    def copy(self) -> "Card":
        """Create a copy of this card (shares the same data dict, gets new uid)."""
        new_card = object.__new__(Card)
        new_card.uid = Card._next_uid
        Card._next_uid += 1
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
        for lang in ['en', 'jp']:
            if lang not in self.data:
                continue
            rarities = self.data[lang]["rarities"]
            cardsets = self.data[lang]["cardset"]
            images = self.data[lang]["images"]
            for i in range(len(rarities)):
                if self.rarity == rarities[i] and self.cardset == cardsets[i]:
                    return os.path.join(ROOT_DIR, images[i])

        # Fallback to first image in lang
        for lang in ['en', 'jp']:
            if lang not in self.data:
                continue
            images = self.data[lang]["images"]
            if images:
                return os.path.join(ROOT_DIR, images[0])

        return None


class Deck:
    """A deck of cards that can be shuffled and drawn from."""

    def __init__(self, cards: list[Card] | None = None):
        self._cards: list[Card] = cards if cards is not None else []

    @property
    def cards(self) -> list[Card]:
        return list(self._cards)

    def copy(self) -> Self:
        """Return a shallow copy of this deck."""
        return self.__class__(self.cards)

    def shuffle(self) -> None:
        """Randomize the order of cards in the deck."""
        random.shuffle(self._cards)

    def draw(self, n: int = 1) -> list[Card]:
        """
        Remove and return the top n cards from the deck.

        :param n: Number of cards to draw.
        :return: List of drawn cards (may be fewer if deck runs out).
        """
        drawn = []
        for _ in range(n):
            if self._cards:
                drawn.append(self._cards.pop(0))
        return drawn

    def add_to_top(self, cards: list[Card] | Self) -> None:
        """Add cards to the top of the deck."""
        if isinstance(cards, self.__class__):
            cards = cards._cards
        self._cards = cards + self._cards

    def add_to_bottom(self, cards: list[Card] | Self) -> None:
        """Add cards to the bottom of the deck."""
        if isinstance(cards, self.__class__):
            cards = cards._cards
        self._cards.extend(cards)

    def peek(self, n: int = 1) -> list[Card]:
        """
        View the top n cards without removing them.

        :param n: Number of cards to peek.
        :return: List of cards (may be fewer if deck has less).
        """
        return self._cards[:n]

    def remove(self, card: Card) -> Card | None:
        """Remove a card from the deck, and return the removed card (or None if not found)."""
        for i, c in enumerate(self._cards):
            if c is card:
                return self._cards.pop(i)
        return None

    def clear(self) -> list[Card]:
        """Remove all cards from the deck and return the content."""
        to_return = list(self._cards)
        self._cards.clear()
        return to_return

    def find_by_uid(self, uid: int) -> Card | None:
        """Find a card in the deck by its unique instance ID."""
        for card in self._cards:
            if card.uid == uid:
                return card
        return None

    def __len__(self) -> int:
        return len(self._cards)
