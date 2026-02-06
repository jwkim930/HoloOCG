"""Board interaction mode handlers for various modes."""

from typing import Callable, Optional, TYPE_CHECKING
import pygame

if TYPE_CHECKING:
    from src.ui.display import GameDisplay

from src.backend.board import PlayerZone, HolomemSlot, BackHolomemSlot
from src.backend.cards import Card, Deck
from src.ui.menu_manager import MenuManager, MenuId


class BoardModeHandler:
    """
    Handles all special board interaction modes and their state.

    Consolidates slot detection logic and mode state management.
    """

    def __init__(self, display: 'GameDisplay', menu_manager: MenuManager):
        self._display = display
        self._menu_manager = menu_manager

        # Placement mode state
        self._placement_mode: bool = False
        self._placement_face_up: bool = True
        self._placement_card: Optional[Card] = None
        self._placement_source: Optional[Deck] = None
        self._placement_allow_any_level: bool = False

        # Bloom mode state
        self._bloom_mode: bool = False
        self._bloom_card: Optional[Card] = None

        # Move mode state
        self._move_mode: bool = False
        self._move_source_slot: Optional[str] = None
        self._move_source_zone: Optional[PlayerZone] = None
        self._move_source_back_index: Optional[int] = None

        # Cheer mode state
        self._cheer_mode: bool = False
        self._cheer_card: Optional[Card] = None
        self._cheer_source: Optional[Deck] = None

        # Support attach mode state
        self._support_attach_mode: bool = False
        self._support_attach_card: Optional[Card] = None
        self._support_source: Optional[Deck] = None

        # Main deck peek mode
        self._peek_mode: bool = False
        self._peek_cards: Optional[Deck] = None

    # ========== Mode State Properties ==========

    @property
    def placement_mode(self) -> bool:
        """Whether placement mode is active."""
        return self._placement_mode

    @property
    def placement_card(self) -> Optional[Card]:
        """The card being placed in placement mode."""
        return self._placement_card

    @property
    def placement_face_up(self) -> bool:
        """Whether the placement card should be face-up."""
        return self._placement_face_up

    @property
    def bloom_mode(self) -> bool:
        """Whether bloom mode is active."""
        return self._bloom_mode

    @property
    def bloom_card(self) -> Optional[Card]:
        """The card being used to bloom in bloom mode."""
        return self._bloom_card

    @property
    def move_mode(self) -> bool:
        """Whether move mode is active."""
        return self._move_mode

    @property
    def cheer_mode(self) -> bool:
        """Whether cheer attachment mode is active."""
        return self._cheer_mode

    @property
    def cheer_card(self) -> Optional[Card]:
        """The cheer card being attached."""
        return self._cheer_card

    @property
    def support_attach_mode(self) -> bool:
        """Whether support attachment mode is active."""
        return self._support_attach_mode

    @property
    def support_attach_card(self) -> Optional[Card]:
        """The support card being attached."""
        return self._support_attach_card

    @property
    def peek_mode(self) -> bool:
        return self._peek_mode

    @property
    def peek_cards(self) -> Deck:
        return self._peek_cards.copy()

    # ========== Mode Enter/Exit Methods ==========

    def enter_placement_mode(self, face_up: bool, card: Card,
                             source: Deck = None, allow_any_level: bool = False):
        """Enter placement mode with the given card.

        Args:
            face_up: Whether the card should be placed face-up.
            card: The card to place.
            source: The list to remove the card from when placed.
            allow_any_level: If True, skip the debut/spot level check.
        """
        self._placement_mode = True
        self._placement_face_up = face_up
        self._placement_card = card
        self._placement_source = source
        self._placement_allow_any_level = allow_any_level

    def exit_placement_mode(self):
        """Exit placement mode."""
        self._placement_mode = False
        self._placement_card = None
        self._placement_source = None
        self._placement_allow_any_level = False

    def enter_bloom_mode(self, card: Card):
        """Enter bloom mode with the given card."""
        self._bloom_mode = True
        self._bloom_card = card

    def exit_bloom_mode(self):
        """Exit bloom mode."""
        self._bloom_mode = False
        self._bloom_card = None

    def enter_move_mode(self):
        """Enter move mode with the given source slot."""
        context = self._menu_manager.get_context(MenuId.BOARD_MENU)
        if context:
            self._move_mode = True
            self._move_source_slot = context.slot_name
            self._move_source_zone = context.zone
            self._move_source_back_index = context.back_index

    def exit_move_mode(self):
        """Exit move mode."""
        self._move_mode = False
        self._move_source_slot = None
        self._move_source_zone = None
        self._move_source_back_index = None

    def enter_cheer_mode(self, card: Card = None, source: Deck = None):
        """Enter cheer attachment mode.

        Args:
            card: The cheer card to attach. If None, pops from cheer deck.
            source: The list the card resides in (removed on attach).
                    If None and card is None, defaults to cheer deck.
        """
        zone = self._display.engine.board.player_zone
        if card is not None:
            self._cheer_card = card
            self._cheer_source = source
        else:
            if not zone.cheer_deck:
                return
            self._cheer_card = zone.cheer_deck.draw()[0]
            self._cheer_source = zone.cheer_deck
        self._cheer_mode = True

    def exit_cheer_mode(self):
        """Exit cheer attachment mode, returning card to source if cancelled."""
        if self._cheer_card and self._cheer_source is not None:
            # Only return if card was removed from source (e.g. drawn from cheer deck)
            if self._cheer_card not in self._cheer_source.cards:
                self._cheer_source.add_to_top([self._cheer_card])
        self._cheer_mode = False
        self._cheer_card = None
        self._cheer_source = None

    def enter_support_attach_mode(self, card: Card, source: Deck = None):
        """Enter support attachment mode with the given card.

        Args:
            card: The support card to attach.
            source: The list the card currently resides in (removed on attach).
        """
        self._support_attach_mode = True
        self._support_attach_card = card
        self._support_source = source

    def exit_support_attach_mode(self):
        """Exit support attachment mode."""
        self._support_attach_mode = False
        self._support_attach_card = None
        self._support_source = None

    def enter_peek_mode(self, to_peek: Deck):
        """Enter peek deck mode with the given cards."""
        self._peek_mode = True
        self._peek_cards = to_peek

    def exit_peek_mode(self):
        """Exit peek deck mode."""
        self._peek_mode = False
        self._peek_cards = None

    # ========== Slot Data Helpers ==========

    @staticmethod
    def find_slot_name(slot: HolomemSlot, zone: PlayerZone) -> str | None:
        """Get the name of the slot, back is just called 'back' with no index."""
        if slot is zone.center:
            return "center"
        elif slot is zone.collab:
            return "collab"
        elif slot in zone.back:
            return "back"
        return None

    @staticmethod
    def get_slot_data(slot: str, zone: PlayerZone,
                      back_index: Optional[int] = None) -> Optional[HolomemSlot]:
        """Get slot data for the given slot name."""
        if slot == "center":
            return zone.center
        elif slot == "collab":
            return zone.collab
        elif slot == "back" and back_index is not None:
            if back_index < len(zone.back):
                return zone.back[back_index]
            return None
        return None

    @staticmethod
    def set_slot_data(slot: str, zone: PlayerZone,
                      data: Optional[HolomemSlot], back_index: Optional[int] = None):
        """Set slot data for the given slot name."""
        if slot == "back":
            if data is None and back_index is not None:
                # Remove from back at index
                if back_index < len(zone.back):
                    zone.pop_from_back(back_index)
            elif data is not None:
                # Append to back
                zone.add_to_back(data)
        else:
            if slot == "center":
                zone.center = data
            elif slot == "collab":
                zone.collab = data

    def remove_peek_card(self, card: Card) -> Card | None:
        """Remove a card from the peek list."""
        if not self._peek_mode:
            return None
        return self._peek_cards.remove(card)

    # ========== Mode Action Methods ==========

    def can_bloom_onto(self, slot: HolomemSlot) -> bool:
        """Check if the bloom card can bloom onto the given slot."""
        if self._bloom_card is None or slot is None:
            return False

        # Must be face-up to bloom onto
        if not slot.get("face_up", True):
            return False

        target_card = slot.get("card")
        if target_card is None:
            return False

        bloom_level = self._bloom_card.data.get("level", "")
        target_level = target_card.data.get("level", "")

        # 1st can bloom onto debut or 1st
        if bloom_level == "1st":
            return target_level in ("debut", "1st")
        # 2nd can bloom onto 1st or 2nd
        elif bloom_level == "2nd":
            return target_level in ("1st", "2nd")

        return False

    def perform_bloom(self, slot: HolomemSlot) -> bool:
        """Perform bloom on the given slot. Returns True if successful."""
        if self._bloom_card is None:
            return False

        if not self.can_bloom_onto(slot):
            return False

        # Stack the old card under the new one
        old_card = slot["card"]
        slot.get("stacked_cards", Deck()).add_to_bottom([old_card])

        # Replace with new card
        slot["card"] = self._bloom_card

        # Remove bloom card from hand
        self._display.engine.player.hand.remove(self._bloom_card)
        self.exit_bloom_mode()
        self._display.selected_card = None
        return True

    def can_move_onto(self, dest_slot: str) -> bool:
        """Check if the source holomem card can move onto the given slot. """
        if not self._move_source_slot or not self._move_source_zone:
            return False

        source_data = self.get_slot_data(self._move_source_slot, self._move_source_zone, back_index=self._move_source_back_index)

        if not source_data:
            return False   # can't move from nothing

        if dest_slot == self._move_source_slot:
            return False   # can't move onto itself

        if dest_slot != "back":
            dest_data = self.get_slot_data(dest_slot, self._move_source_zone)
            return dest_data is None

        return True   # moving to back is always possible

    def perform_move(self, dest_slot: str) -> bool:
        """Move card from source slot to destination. Returns True if successful."""
        if not self.can_move_onto(dest_slot):
            return False

        source_data = self.get_slot_data(self._move_source_slot, self._move_source_zone,
                                         back_index=self._move_source_back_index)

        # Remove from source
        self.set_slot_data(self._move_source_slot, self._move_source_zone, None,
                           back_index=self._move_source_back_index)

        # Add to destination
        self.set_slot_data(dest_slot, self._move_source_zone, source_data)

        self.exit_move_mode()
        self._display.selected_card = None
        return True

    def attach_cheer_to_slot(self, slot_data: HolomemSlot) -> bool:
        """Attach the cheer card to a holomem slot."""
        if not self._cheer_card or not slot_data:
            return False
        # Remove from source if still there (e.g. archive)
        if self._cheer_source is not None:
            self._cheer_source.remove(self._cheer_card)
        PlayerZone.attach_cheer(slot_data, self._cheer_card)
        self._cheer_card = None
        self._cheer_source = None
        self._cheer_mode = False
        return True

    def attach_support_to_slot(self, slot: HolomemSlot) -> bool:
        """Attach the support card to a holomem slot."""
        if self._support_attach_card is None or slot is None:
            return False

        if not PlayerZone.can_attach_support(slot, self._support_attach_card):
            return False

        # Remove from source pile and attach to holomem
        card = self._support_attach_card
        if self._support_source is not None:
            removed = self._support_source.remove(card)
            if removed is None:
                return False
            PlayerZone.attach_support(slot, removed)
            self.exit_support_attach_mode()
            self._display.selected_card = None
            self._display.selected_pile = None
            self._display.selected_pile_cards = None
            return True
        return False

    def view_cheer_top(self):
        """View the top card of the cheer deck in the info panel."""
        zone = self._display.engine.board.player_zone
        if not zone.cheer_deck:
            return
        self._display.selected_card = zone.cheer_deck.peek()[0]
        self._display.selected_card_hidden = False

    def view_life_top(self):
        """View the top card of the LIFE pile in the info panel"""
        zone = self._display.engine.board.player_zone
        if not zone.life:
            return
        self._display.selected_card = zone.life.peek()[0]
        self._display.selected_card_hidden = False

    def place_card_on_zone(self, slot: str, zone: PlayerZone) -> bool:
        """Place a card from placement mode onto the board."""
        card = self._placement_card
        if card is None:
            return False

        # Only debut and spot can be placed directly (unless allow_any_level)
        if not self._placement_allow_any_level:
            level = card.data.get("level", "")
            if level not in ("debut", "spot"):
                return False

        # Create slot data
        slot_data = BackHolomemSlot(
            card=card, attached_cheers=Deck(), attached_supports=Deck(),
            face_up=self._placement_face_up, stacked_cards=Deck(), resting=False
        )

        if slot == "center":
            if zone.center is not None:
                return False  # Center already occupied
            zone.center = slot_data
        elif slot == "back":
            # Append to back row
            zone.add_to_back(slot_data)
        else:
            return False  # Invalid slot

        # Remove card from source
        if self._placement_source is not None:
            self._placement_source.remove(card)
        self.exit_placement_mode()
        self._display.selected_card = None
        return True

    # ========== Slot Detection Helpers ==========

    def _get_slot_rect(self, zone_rect: tuple, y_base: int, flipped: bool) -> pygame.Rect:
        """Get the clickable rect for a slot zone."""
        d = self._display
        zx, zy, zw, zh = d.transform_zone_pos(zone_rect, y_base, flipped)
        small_w, small_h = d.ZONE_CARD_SIZE
        card_x = zx + (zw - small_w) // 2
        card_y = zy + (zh - small_h) // 2
        return pygame.Rect(card_x, card_y, small_w, small_h)

    def _check_slot_at(self, x: int, y: int, zone_rect: tuple,
                       y_base: int, flipped: bool) -> bool:
        """Check if click is within a slot area."""
        rect = self._get_slot_rect(zone_rect, y_base, flipped)
        return rect.collidepoint(x, y)

    def _get_back_row_layout(self, zone: PlayerZone, y_base: int, flipped: bool
                             ) -> tuple[list[HolomemSlot], int, int, int, int, int]:
        """
        Calculate back row layout for slot detection.

        Returns:
            (slots, start_x, card_y, card_width, card_height, spacing)
        """
        d = self._display
        if not zone.back:
            return [], 0, 0, 0, 0, 0

        card_width, card_height = d.ZONE_CARD_SIZE
        zone_x, zone_y, zone_w, zone_h = d.transform_zone_pos(d.ZONE_BACK, y_base, flipped)

        num_cards = len(zone.back)
        max_no_overlap = 3

        if num_cards <= max_no_overlap:
            # No overlap - center cards
            total_width = num_cards * card_width
            start_x = zone_x + (zone_w - total_width) // 2
            spacing = card_width
        else:
            # Overlap cards
            max_width = max_no_overlap * card_width
            start_x = zone_x + (zone_w - max_width) // 2
            spacing = (max_width - card_width) // (num_cards - 1) if num_cards > 1 else 0

        card_y = zone_y + (zone_h - card_height) // 2

        return zone.back, start_x, card_y, card_width, card_height, spacing

    def _check_back_row_click(self, x: int, y: int, zone: PlayerZone,
                              y_base: int, flipped: bool,
                              slot_callback: Callable[[HolomemSlot], bool]) -> bool:
        """
        Check back row for clicks and call callback on matching slot.

        Args:
            x, y: Click position
            zone: PlayerZone to check
            y_base: Y base for zone transformation
            flipped: Whether zone is flipped
            slot_callback: Function to call with clicked slot, returns True if handled

        Returns:
            True if a slot was clicked and callback succeeded
        """
        slots, start_x, card_y, card_w, card_h, spacing = self._get_back_row_layout(zone, y_base, flipped)

        if not slots:
            return False

        # Check slots from right to left (topmost first for overlapping)
        for idx in range(len(slots) - 1, -1, -1):
            slot = slots[idx]
            card_x = start_x + idx * spacing
            rect = pygame.Rect(card_x, card_y, card_w, card_h)
            if rect.collidepoint(x, y):
                if slot_callback(slot):
                    return True

        return False

    def _check_back_zone_area(self, x: int, y: int, y_base: int, flipped: bool) -> bool:
        """Check if click is within the back zone area (for placement/move)."""
        d = self._display
        bx, by, bw, bh = d.transform_zone_pos(d.ZONE_BACK, y_base, flipped)
        # Use wider click area (3 cards width) for better UX
        card_w = d.ZONE_CARD_SIZE[0]
        click_w = card_w * 3
        click_x = bx + (bw - click_w) // 2
        back_rect = pygame.Rect(click_x, by, click_w, bh)
        return back_rect.collidepoint(x, y)

    # ========== Generic Attachment Mode Handler ==========

    def handle_attachment_mode(self, x: int, y: int,
                               attach_func: Callable[[HolomemSlot], bool],
                               exit_func: Callable[[], None],
                               filter_func: Callable[[HolomemSlot], bool] = None) -> bool:
        """
        Generic handler for attachment modes (cheer, support).

        Args:
            x: Click position
            y: Click position
            attach_func: Function to attach item to slot, returns True if successful
            exit_func: Function to exit the mode
            filter_func: Optional filter for valid slots (e.g., can_attach_support check)

        Returns:
            True (always consumes the click in attachment mode)
        """
        d = self._display

        # Only check player's side
        if x >= d.BOARD_WIDTH or y < d.BOARD_HALF_HEIGHT:
            exit_func()
            return True

        zone = d.engine.board.player_zone
        y_base = d.BOARD_HALF_HEIGHT

        # Check center
        if zone.center:
            if filter_func is None or filter_func(zone.center):
                if self._check_slot_at(x, y, d.ZONE_CENTER, y_base, False):
                    if attach_func(zone.center):
                        return True

        # Check collab
        if zone.collab:
            if filter_func is None or filter_func(zone.collab):
                if self._check_slot_at(x, y, d.ZONE_COLLAB, y_base, False):
                    if attach_func(zone.collab):
                        return True

        # Check back slots
        def back_slot_callback(slot):
            if filter_func is None or filter_func(slot):
                return attach_func(slot)
            return False

        if self._check_back_row_click(x, y, zone, y_base, False, back_slot_callback):
            return True

        # Click elsewhere exits mode
        exit_func()
        return True

    # ========== Specific Mode Handlers ==========

    def handle_cheer_mode_click(self, x: int, y: int) -> bool:
        """Handle click in cheer attachment mode."""
        return self.handle_attachment_mode(
            x, y,
            self.attach_cheer_to_slot,
            self.exit_cheer_mode
        )

    def handle_support_attach_mode_click(self, x: int, y: int) -> bool:
        """Handle click in support attachment mode."""
        def can_attach(slot):
            return self._support_attach_card and PlayerZone.can_attach_support(slot, self._support_attach_card)

        return self.handle_attachment_mode(
            x, y,
            self.attach_support_to_slot,
            self.exit_support_attach_mode,
            filter_func=can_attach
        )

    def handle_move_mode_click(self, x: int, y: int) -> bool:
        """Handle click in move mode."""
        d = self._display

        if x >= d.BOARD_WIDTH or y < d.BOARD_HALF_HEIGHT:
            self.exit_move_mode()
            return True

        y_base = d.BOARD_HALF_HEIGHT

        # Check center
        if self._check_slot_at(x, y, d.ZONE_CENTER, y_base, False):
            if self.perform_move("center"):
                return True

        # Check collab
        if self._check_slot_at(x, y, d.ZONE_COLLAB, y_base, False):
            if self.perform_move("collab"):
                return True

        # Check back zone area
        if self._check_back_zone_area(x, y, y_base, False):
            if self.perform_move("back"):
                return True

        self.exit_move_mode()
        return True

    def handle_bloom_mode_click(self, x: int, y: int) -> bool:
        """Handle click in bloom mode."""
        d = self._display

        if x >= d.BOARD_WIDTH or y < d.BOARD_HALF_HEIGHT:
            self.exit_bloom_mode()
            return True

        zone = d.engine.board.player_zone
        y_base = d.BOARD_HALF_HEIGHT

        # Check center
        if zone.center and self.can_bloom_onto(zone.center):
            if self._check_slot_at(x, y, d.ZONE_CENTER, y_base, False):
                if self.perform_bloom(zone.center):
                    return True

        # Check collab
        if zone.collab and self.can_bloom_onto(zone.collab):
            if self._check_slot_at(x, y, d.ZONE_COLLAB, y_base, False):
                if self.perform_bloom(zone.collab):
                    return True

        # Check back row
        def bloom_callback(slot):
            if self.can_bloom_onto(slot):
                return self.perform_bloom(slot)
            return False

        if self._check_back_row_click(x, y, zone, y_base, False, bloom_callback):
            return True

        self.exit_bloom_mode()
        return True

    def handle_placement_mode_click(self, x: int, y: int) -> bool:
        """Handle click in placement mode."""
        d = self._display

        if x >= d.BOARD_WIDTH or y < d.BOARD_HALF_HEIGHT:
            self.exit_placement_mode()
            return True

        zone = d.engine.board.player_zone
        y_base = d.BOARD_HALF_HEIGHT

        # Check center zone
        if self._check_slot_at(x, y, d.ZONE_CENTER, y_base, False):
            if self.place_card_on_zone("center", zone):
                return True

        # Check back zone area (entire area, not individual slots)
        bx, by, bw, bh = d.transform_zone_pos(d.ZONE_BACK, y_base, False)
        back_rect = pygame.Rect(bx, by, bw, bh)
        if back_rect.collidepoint(x, y):
            if self.place_card_on_zone("back", zone):
                return True

        self.exit_placement_mode()
        return True

    # ========== Mode State Helpers ==========

    def is_any_mode_active(self) -> bool:
        """Check if any board interaction mode is currently active."""
        return (self._cheer_mode or self._support_attach_mode or
                self._move_mode or self._bloom_mode or self._placement_mode)

    def handle_current_mode_click(self, x: int, y: int) -> bool:
        """
        Handle click for whichever mode is currently active.

        Returns:
            True if a mode handled the click, False if no mode is active
        """
        if self._cheer_mode:
            return self.handle_cheer_mode_click(x, y)
        if self._support_attach_mode:
            return self.handle_support_attach_mode_click(x, y)
        if self._move_mode:
            return self.handle_move_mode_click(x, y)
        if self._bloom_mode:
            return self.handle_bloom_mode_click(x, y)
        if self._placement_mode:
            return self.handle_placement_mode_click(x, y)

        return False
