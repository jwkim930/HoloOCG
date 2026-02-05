import random
from dataclasses import dataclass, field
from typing import TypedDict

from src.backend.cards import Card


class HolomemSlot(TypedDict):
    """A slot on the field containing a holomem and attached cheers/supports."""
    card: Card
    attached_cheers: list[Card]
    attached_supports: list[Card]  # tool, mascot, fan cards
    face_up: bool
    stacked_cards: list[Card]


class BackHolomemSlot(HolomemSlot):
    """
    A back row slot.

    Back holomems cannot use arts or be targeted for arts.
    When a holomem returns from collab to back row, it becomes resting
    (deactivated for one turn).
    """
    resting: bool  # deactivated for one turn after returning from collab


@dataclass
class PlayerZone:
    """One player's side of the board."""

    # oshi card slot
    _oshi: Card | None = field(default=None, repr=False)

    # stage slots
    _center: HolomemSlot | None = field(default=None, repr=False)
    _collab: HolomemSlot | None = field(default=None, repr=False)
    _back: list[BackHolomemSlot] = field(default_factory=list)

    # card piles
    main_deck: list[Card] = field(default_factory=list)
    cheer_deck: list[Card] = field(default_factory=list)
    archive: list[Card] = field(default_factory=list)
    life: list[Card] = field(default_factory=list)
    holo_power: list[Card] = field(default_factory=list)
    support_in_effect: list[Card] = field(default_factory=list)

    @property
    def oshi(self) -> Card | None:
        return self._oshi

    @oshi.setter
    def oshi(self, card: Card | None) -> None:
        if card is not None and card.card_type != "oshi":
            raise ValueError(f"only oshi cards can be placed in oshi slot, got {card.card_type}")
        self._oshi = card

    @property
    def center(self) -> HolomemSlot | None:
        return self._center

    @center.setter
    def center(self, value: Card | HolomemSlot | None) -> None:
        if value is None:
            self._center = None
        elif isinstance(value, dict):
            # already a HolomemSlot
            self._center = value
        else:
            # it's a Card
            if value.card_type != "holomem":
                raise ValueError(f"only holomem cards can be placed in center, got {value.card_type}")
            self._center = HolomemSlot(card=value, attached_cheers=[], attached_supports=[], face_up=True, stacked_cards=[])

    @property
    def collab(self) -> HolomemSlot | None:
        return self._collab

    @collab.setter
    def collab(self, value: Card | HolomemSlot | None) -> None:
        if value is None:
            self._collab = None
        elif isinstance(value, dict):
            # already a HolomemSlot
            self._collab = value
        else:
            # it's a Card
            if value.card_type != "holomem":
                raise ValueError(f"only holomem cards can be placed in collab, got {value.card_type}")
            self._collab = HolomemSlot(card=value, attached_cheers=[], attached_supports=[], face_up=True, stacked_cards=[])

    @property
    def back(self) -> list[BackHolomemSlot]:
        """Return the back row slots. Use add_to_back/remove_from_back to modify."""
        return list(self._back)

    def add_to_back(self, value: Card | BackHolomemSlot, resting: bool = False) -> int:
        """
        Add a holomem to the back row.

        :param value: The holomem card/slot to add.
        :param resting: Whether the holomem is resting. Ignored if value is BackHolomemSlot.
        :return: The slot index where the card was placed, or -1 if field is full.
        :raises ValueError: If card is not a holomem.
        """
        if isinstance(value, Card):
            if value.card_type != "holomem":
                raise ValueError(f"only holomem cards can be placed in back row, got {value.card_type}")
            value = BackHolomemSlot(card=value, attached_cheers=[], attached_supports=[], face_up=True, stacked_cards=[], resting=resting)
        if isinstance(value, dict) and "resting" in value.keys():
            if "resting" in value.keys():
                # it's BackHolomemSlot
                # there can be up to 6 holomems on the field
                holomem_count = len(self._back)
                if self.center is not None:
                    holomem_count += 1
                if self.collab is not None:
                    holomem_count += 1
                if holomem_count >= 6:
                    return -1
                self._back.append(value)
        else:
            raise TypeError(f"only BackHolomemSlot or Card can be added in back row, got {type(value)}")
        return len(self._back) - 1

    def remove_from_back(self, card: Card) -> BackHolomemSlot | None:
        """
        Remove a holomem from the back row by card reference.

        Note: Remaining cards will shift to fill the gap (indices change).

        :param card: The card to remove.
        :return: The removed slot, or None if not found.
        """
        for i, slot in enumerate(self._back):
            if slot["card"] is card:
                return self._back.pop(i)
        return None

    def remove_from_main(self, card: Card) -> Card | None:
        for i, c in enumerate(self.main_deck):
            if c is card:
                return self.main_deck.pop(i)
        return None

    def pop_from_back(self, back_index: int) -> BackHolomemSlot | None:
        """
        Remove a holomem from the back row by index.

        Note: Remaining cards will shift to fill teh gap (indiecs change).

        :param back_index: The index of the card to remove.
        :return: The removed slot, or None if not found.
        """
        if back_index in range(len(self._back)):
            return self._back.pop(back_index)
        return None

    def find_in_back(self, card: Card) -> BackHolomemSlot | None:
        """
        Find a card in the back row.

        :param card: The card to find.
        :return: Tuple of (index, slot) if found, None otherwise.
        """
        for slot in self._back:
            if slot["card"] is card:
                return slot
        return None

    @staticmethod
    def attach_cheer(slot: HolomemSlot | BackHolomemSlot, card: Card) -> None:
        """Attach a cheer card to a holomem."""
        if card.card_type != "cheer":
            raise ValueError(f"only cheer cards can be attached, got {card.card_type}")
        slot["attached_cheers"].append(card)

    def add_cheer_to_life(self, count: int):
        """Add the top [count] cheer cards to the life pile."""
        if not self.cheer_deck:
            return
        for _ in range(count):
            cheer = self.cheer_deck.pop()
            self.life.append(cheer)

    @staticmethod
    def can_attach_support(slot: HolomemSlot | BackHolomemSlot, card: Card) -> bool:
        """
        Check if a support card can be attached to the holomem.

        Rules:
        - Only tool, mascot, and fan subtypes can be attached
        - Each holomem can have at most 1 tool
        - Each holomem can have at most 1 mascot
        - Each holomem can have any number of fans
        """
        if card.card_type != "support":
            return False
        subtype = card.data.get("subtype", "")
        if subtype not in ("tool", "mascot", "fan"):
            return False

        attached = slot.get("attached_supports", [])
        if subtype == "fan":
            return True  # unlimited fans
        # Check if already has a tool or mascot
        for attached_card in attached:
            if attached_card.data.get("subtype", "") == subtype:
                return False
        return True

    @staticmethod
    def attach_support(slot: HolomemSlot | BackHolomemSlot, card: Card) -> bool:
        """
        Attach a support card to a holomem if allowed.

        Returns True if attached successfully, False otherwise.
        """
        if not PlayerZone.can_attach_support(slot, card):
            return False
        # Ensure the field exists (for backward compatibility)
        if "attached_supports" not in slot:
            slot["attached_supports"] = []
        slot["attached_supports"].append(card)
        return True

    # ========== Pile Operations ==========

    def move_deck_to_holo_power(self) -> bool:
        """Move top card from main_deck to holo_power.

        :return: True if a card was moved, False if deck was empty.
        """
        if not self.main_deck:
            return False
        self.holo_power.append(self.main_deck.pop(0))
        return True

    def move_holo_power_to_archive(self, count: int = 1) -> int:
        """Move cards from holo_power to archive.

        :param count: Number of cards to move.
        :return: Actual number of cards moved.
        """
        moved = 0
        for _ in range(count):
            if self.holo_power:
                self.archive.append(self.holo_power.pop())
                moved += 1
        return moved

    def archive_support_in_effect(self, card: Card) -> bool:
        """Move a support card from support_in_effect to archive.

        :param card: The card to archive.
        :return: True if the card was found and archived, False otherwise.
        """
        if card in self.support_in_effect:
            self.support_in_effect.remove(card)
            self.archive.append(card)
            return True
        return False

    def archive_slot(self, slot_data: HolomemSlot) -> None:
        """Archive a holomem slot with all its attachments.

        Archives in order: stacked cards, attached cheers, attached supports, main card.

        :param slot_data: The slot data to archive.
        """
        # Archive stacked cards
        for stacked in slot_data.get("stacked_cards", []):
            self.archive.append(stacked)
        # Archive attached cheers
        for cheer in slot_data.get("attached_cheers", []):
            self.archive.append(cheer)
        # Archive attached supports
        for support in slot_data.get("attached_supports", []):
            self.archive.append(support)
        # Archive main card
        self.archive.append(slot_data["card"])

    def send_archive_to_deck(self, card: Card):
        """Move a card from archive to the appropriate deck and shuffle.

        Cheer cards go to cheer_deck, all others go to main_deck.

        :param card: The card to move from archive.
        """
        if card in self.archive:
            self.archive.remove(card)
            if card.card_type == "cheer":
                self.cheer_deck.append(card)
            else:
                self.main_deck.append(card)

    def send_life_to_deck(self):
        """Move a cheer from LIFE to cheer deck (mostly for reverting during setup)."""
        if not self.life:
            return
        cheer = self.life.pop()
        self.cheer_deck.append(cheer)


@dataclass
class Board:
    """The game board containing both players' zones."""
    player_zone: PlayerZone = field(default_factory=PlayerZone)
    opponent_zone: PlayerZone = field(default_factory=PlayerZone)
