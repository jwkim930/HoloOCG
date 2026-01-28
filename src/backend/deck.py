from dataclasses import dataclass, field
from typing import Optional
import json


@dataclass
class DeckEntry:
    """Represents a card entry in a deck with its count."""
    id: str
    rarity: str
    cardset: str
    count: int


@dataclass
class DeckBuild:
    """Represents a complete deck configuration for building/saving."""
    oshi: Optional[DeckEntry] = None
    main: list[DeckEntry] = field(default_factory=list)
    cheer: list[DeckEntry] = field(default_factory=list)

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
        return (len(errors) == 0, errors)

    def get_main_card_count(self, card_id: str) -> int:
        """Get count of a specific card in main deck."""
        for entry in self.main:
            if entry.id == card_id:
                return entry.count
        return 0

    def add_to_main(self, card_id: str, rarity: str, cardset: str) -> bool:
        """Add a card to main deck.

        Returns:
            True if card was added, False if at limit (4 copies or 50 total)
        """
        if self.main_count() >= 50:
            return False
        if self.get_main_card_count(card_id) >= 4:
            return False

        # Find existing entry or create new one
        for entry in self.main:
            if entry.id == card_id:
                entry.count += 1
                return True

        self.main.append(DeckEntry(id=card_id, rarity=rarity, cardset=cardset, count=1))
        return True

    def remove_from_main(self, card_id: str) -> bool:
        """Remove one copy of a card from main deck.

        Returns:
            True if card was removed, False if not found
        """
        for i, entry in enumerate(self.main):
            if entry.id == card_id:
                entry.count -= 1
                if entry.count <= 0:
                    self.main.pop(i)
                return True
        return False

    def add_to_cheer(self, card_id: str, rarity: str, cardset: str) -> bool:
        """Add a card to cheer deck.

        Returns:
            True if card was added, False if at limit (20 total)
        """
        if self.cheer_count() >= 20:
            return False

        # Find existing entry or create new one
        for entry in self.cheer:
            if entry.id == card_id:
                entry.count += 1
                return True

        self.cheer.append(DeckEntry(id=card_id, rarity=rarity, cardset=cardset, count=1))
        return True

    def remove_from_cheer(self, card_id: str) -> bool:
        """Remove one copy of a card from cheer deck.

        Returns:
            True if card was removed, False if not found
        """
        for i, entry in enumerate(self.cheer):
            if entry.id == card_id:
                entry.count -= 1
                if entry.count <= 0:
                    self.cheer.pop(i)
                return True
        return False

    def set_oshi(self, card_id: str, rarity: str, cardset: str) -> None:
        """Set the oshi card (replaces any existing)."""
        self.oshi = DeckEntry(id=card_id, rarity=rarity, cardset=cardset, count=1)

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
            "oshi": {
                "id": self.oshi.id,
                "rarity": self.oshi.rarity,
                "cardset": self.oshi.cardset,
                "count": self.oshi.count
            } if self.oshi else None,
            "main": [
                {"id": e.id, "rarity": e.rarity, "cardset": e.cardset, "count": e.count}
                for e in self.main
            ],
            "cheer": [
                {"id": e.id, "rarity": e.rarity, "cardset": e.cardset, "count": e.count}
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
        if data.get("oshi"):
            deck.oshi = DeckEntry(
                id=data["oshi"]["id"],
                rarity=data["oshi"]["rarity"],
                cardset=data["oshi"]["cardset"],
                count=data["oshi"]["count"]
            )
        deck.main = [
            DeckEntry(id=e["id"], rarity=e["rarity"], cardset=e["cardset"], count=e["count"])
            for e in data.get("main", [])
        ]
        deck.cheer = [
            DeckEntry(id=e["id"], rarity=e["rarity"], cardset=e["cardset"], count=e["count"])
            for e in data.get("cheer", [])
        ]
        return deck
