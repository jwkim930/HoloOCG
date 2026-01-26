from dataclasses import dataclass, field
from typing import TypedDict

from src.backend.cards import Card


class HolomemSlot(TypedDict):
    """A slot on the field containing a holomem and attached cheers."""
    card: Card
    attached_cheers: list[Card]


class BackHolomemSlot(TypedDict):
    """
    A back row slot.

    Back holomems cannot use arts or be targeted for arts.
    When a holomem returns from collab to back row, it becomes resting
    (deactivated for one turn).
    """
    card: Card
    attached_cheers: list[Card]
    resting: bool  # deactivated for one turn after returning from collab


@dataclass
class PlayerZone:
    """One player's side of the board."""

    # oshi card slot
    oshi: Card | None = None

    # stage slots
    center: HolomemSlot | None = None
    collab: HolomemSlot | None = None
    back: list[BackHolomemSlot | None] = field(default_factory=lambda: [None] * 5)

    # card piles
    main_deck: list[Card] = field(default_factory=list)
    cheer_deck: list[Card] = field(default_factory=list)
    archive: list[Card] = field(default_factory=list)
    life: list[Card] = field(default_factory=list)
    holo_power: list[Card] = field(default_factory=list)


@dataclass
class Board:
    """The game board containing both players' zones."""
    player_zone: PlayerZone = field(default_factory=PlayerZone)
    opponent_zone: PlayerZone = field(default_factory=PlayerZone)
