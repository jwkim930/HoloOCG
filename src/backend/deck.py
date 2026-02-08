from dataclasses import dataclass, field
from typing import Optional
import json

from src.backend.cards import Card


class DeckEntry:
    """Represents a card entry in a deck with its count."""

    def __init__(self, card: Card, count: int = 1):
        self.card = card
        self.count = count

    @property
    def card_id(self) -> str:
        """Get the card's ID."""
        return self.card.data.get("id", "")


@dataclass
class DeckBuild:
    """Represents a complete deck configuration for building/saving."""
    oshi: Optional[DeckEntry] = None
    main: list[DeckEntry] = field(default_factory=list)
    cheer: list[DeckEntry] = field(default_factory=list)
    lang: str = ""

    def main_count(self) -> int:
        """Get total number of cards in main deck."""
        return sum(entry.count for entry in self.main)

    def cheer_count(self) -> int:
        """Get total number of cards in cheer deck."""
        return sum(entry.count for entry in self.cheer)

    def is_valid(self) -> tuple[bool, list[str]]:
        """Check if deck is valid.

        Returns:
            Tuple of (is_valid, list of error messages)
        """
        errors = []
        if self.oshi is None:
            errors.append("No Oshi selected")
        if self.main_count() != 50:
            errors.append(f"Main deck has {self.main_count()}/50 cards")
        if self.cheer_count() != 20:
            errors.append(f"Cheer deck has {self.cheer_count()}/20 cards")
        return len(errors) == 0, errors

    def get_main_card_count(self, card_id: str) -> int:
        """Get count of a specific card in main deck."""
        for entry in self.main:
            if entry.card_id == card_id:
                return entry.count
        return 0

    def add_to_main(self, card: Card) -> bool:
        """Add a card to main deck.

        Returns:
            True if card was added, False if at limit (4 copies or 50 total)
        """
        card_id = card.data.get("id", "")
        if self.main_count() >= 50:
            return False
        # check extra text for limit override
        if "en" in card.data:
            no_limit = "anynumber" in "".join(card.data["en"].get("extra", "").split()).lower()
        else:
            no_limit = "何枚でも" in card.data["jp"].get("extra", "")
        if not no_limit and self.get_main_card_count(card_id) >= 4:
            return False

        # Find existing entry or create new one
        for entry in self.main:
            if entry.card_id == card_id:
                entry.count += 1
                return True

        self.main.append(DeckEntry(card=card, count=1))
        return True

    def remove_from_main(self, card_id: str) -> bool:
        """Remove one copy of a card from main deck.

        Returns:
            True if card was removed, False if not found
        """
        for i, entry in enumerate(self.main):
            if entry.card_id == card_id:
                entry.count -= 1
                if entry.count <= 0:
                    self.main.pop(i)
                return True
        return False

    def add_to_cheer(self, card: Card) -> bool:
        """Add a card to cheer deck.

        Returns:
            True if card was added, False if at limit (20 total)
        """
        card_id = card.data.get("id", "")
        if self.cheer_count() >= 20:
            return False

        # Find existing entry or create new one
        for entry in self.cheer:
            if entry.card_id == card_id:
                entry.count += 1
                return True

        self.cheer.append(DeckEntry(card=card, count=1))
        return True

    def remove_from_cheer(self, card_id: str) -> bool:
        """Remove one copy of a card from cheer deck.

        Returns:
            True if card was removed, False if not found
        """
        for i, entry in enumerate(self.cheer):
            if entry.card_id == card_id:
                entry.count -= 1
                if entry.count <= 0:
                    self.cheer.pop(i)
                return True
        return False

    def set_oshi(self, card: Card) -> None:
        """Set the oshi card (replaces any existing)."""
        self.oshi = DeckEntry(card=card, count=1)

    def clear_oshi(self) -> None:
        """Remove the oshi card."""
        self.oshi = None

    def clear(self) -> None:
        """Clear the entire deck."""
        self.oshi = None
        self.main.clear()
        self.cheer.clear()

    def save(self, filepath: str) -> None:
        """Save deck to JSON file."""
        data = {
            "lang": self.lang,
            "oshi": {
                "id": self.oshi.card_id,
                "rarity": self.oshi.card.rarity,
                "cardset": self.oshi.card.cardset,
                "count": self.oshi.count
            } if self.oshi else None,
            "main": [
                {"id": e.card_id, "rarity": e.card.rarity, "cardset": e.card.cardset, "count": e.count}
                for e in self.main
            ],
            "cheer": [
                {"id": e.card_id, "rarity": e.card.rarity, "cardset": e.card.cardset, "count": e.count}
                for e in self.cheer
            ]
        }
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    @classmethod
    def load(cls, filepath: str) -> "DeckBuild":
        """Load deck from JSON file."""
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)

        deck = cls()
        deck.lang = data.get("lang", "")
        if data.get("oshi"):
            oshi_data = data["oshi"]
            card = Card(oshi_data["id"], oshi_data["rarity"], oshi_data["cardset"], deck.lang)
            deck.oshi = DeckEntry(card=card, count=oshi_data["count"])

        deck.main = [
            DeckEntry(card=Card(e["id"], e["rarity"], e["cardset"], deck.lang), count=e["count"])
            for e in data.get("main", [])
        ]
        deck.cheer = [
            DeckEntry(card=Card(e["id"], e["rarity"], e["cardset"], deck.lang), count=e["count"])
            for e in data.get("cheer", [])
        ]
        return deck
