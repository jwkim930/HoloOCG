from dataclasses import dataclass, field
from typing import TypedDict

from src.backend.cards import Card


class HolomemSlot(TypedDict):
    """A slot on the field containing a holomem and attached cheers/supports."""
    card: Card
    attached_cheers: list[Card]
    attached_supports: list[Card]  # tool, mascot, fan cards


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
    back: list[BackHolomemSlot | None] = field(default_factory=lambda: [None] * 6)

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
            self._center = HolomemSlot(card=value, attached_cheers=[], attached_supports=[])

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
            self._collab = HolomemSlot(card=value, attached_cheers=[], attached_supports=[])

    @property
    def back_holomems(self) -> list[tuple[int, BackHolomemSlot]]:
        """Return list of (index, slot) for filled back row slots."""
        return [(i, slot) for i, slot in enumerate(self.back) if slot is not None]

    def add_to_back(self, card: Card, resting: bool = False) -> int:
        """
        Add a holomem to the first available back row slot.

        :param card: The holomem card to add.
        :param resting: Whether the holomem is resting.
        :return: The slot index where the card was placed.
        :raises ValueError: If card is not a holomem or back row is full.
        """
        if card.card_type != "holomem":
            raise ValueError(f"only holomem cards can be placed in back row, got {card.card_type}")
        # there can be up to 6 holomems in field
        holomem_count = 0
        if self.center is not None:
            holomem_count += 1
        if self.collab is not None:
            holomem_count += 1
        empty_i = -1
        for i, slot in enumerate(self.back):
            if slot is None:
                if empty_i < 0:
                    empty_i = i
            else:
                holomem_count += 1
        if empty_i < 0 or holomem_count >= 6:
            raise ValueError("back row is full")
        else:
            self.back[empty_i] = BackHolomemSlot(card=card, attached_cheers=[], attached_supports=[], resting=resting)
            return empty_i

    def remove_from_back(self, card: Card) -> BackHolomemSlot | None:
        """
        Remove a holomem from the back row by card reference.

        :param card: The card to remove.
        :return: The removed slot, or None if not found.
        """
        for i, slot in enumerate(self.back):
            if slot is not None and slot["card"] is card:
                removed = self.back[i]
                self.back[i] = None
                return removed
        return None

    def find_in_back(self, card: Card) -> tuple[int, BackHolomemSlot] | None:
        """
        Find a card in the back row.

        :param card: The card to find.
        :return: Tuple of (index, slot) if found, None otherwise.
        """
        for i, slot in enumerate(self.back):
            if slot is not None and slot["card"] is card:
                return (i, slot)
        return None

    def place_back(self, card: Card, slot_index: int, resting: bool = False) -> None:
        """Place a holomem in a specific back row slot."""
        if card.card_type != "holomem":
            raise ValueError(f"only holomem cards can be placed in back row, got {card.card_type}")
        if slot_index < 0 or slot_index >= 5:
            raise ValueError(f"back row slot index must be 0-4, got {slot_index}")
        self.back[slot_index] = BackHolomemSlot(card=card, attached_cheers=[], attached_supports=[], resting=resting)

    @staticmethod
    def attach_cheer(slot: HolomemSlot | BackHolomemSlot, card: Card) -> None:
        """Attach a cheer card to a holomem."""
        if card.card_type != "cheer":
            raise ValueError(f"only cheer cards can be attached, got {card.card_type}")
        slot["attached_cheers"].append(card)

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


@dataclass
class Board:
    """The game board containing both players' zones."""
    player_zone: PlayerZone = field(default_factory=PlayerZone)
    opponent_zone: PlayerZone = field(default_factory=PlayerZone)
