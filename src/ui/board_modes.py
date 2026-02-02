"""Board interaction mode handlers for placement, bloom, move, cheer, and support attachment."""

from typing import Callable, TYPE_CHECKING
import pygame

if TYPE_CHECKING:
    from src.ui.display import GameDisplay
    from src.backend.board import PlayerZone, HolomemSlot


class BoardModeHandler:
    """
    Handles all special board interaction modes.

    Consolidates slot detection logic used across multiple modes
    (cheer attachment, support attachment, move, bloom, placement).
    """

    def __init__(self, display: 'GameDisplay'):
        self.display = display

    # ========== Slot Detection Helpers ==========

    def _get_slot_rect(self, zone_rect: tuple, y_base: int, flipped: bool) -> pygame.Rect:
        """Get the clickable rect for a slot zone."""
        d = self.display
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

    def _get_back_row_layout(self, zone: 'PlayerZone', y_base: int, flipped: bool
                             ) -> tuple[list['HolomemSlot'], int, int, int, int, int]:
        """
        Calculate back row layout for slot detection.

        Returns:
            (slots, start_x, card_y, card_width, card_height, spacing)
        """
        d = self.display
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

    def _check_back_row_click(self, x: int, y: int, zone: 'PlayerZone',
                              y_base: int, flipped: bool,
                              slot_callback: Callable[['HolomemSlot'], bool]) -> bool:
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
        d = self.display
        bx, by, bw, bh = d.transform_zone_pos(d.ZONE_BACK, y_base, flipped)
        # Use wider click area (3 cards width) for better UX
        card_w = d.ZONE_CARD_SIZE[0]
        click_w = card_w * 3
        click_x = bx + (bw - click_w) // 2
        back_rect = pygame.Rect(click_x, by, click_w, bh)
        return back_rect.collidepoint(x, y)

    # ========== Generic Attachment Mode Handler ==========

    def handle_attachment_mode(self, x: int, y: int,
                               attach_func: Callable[['HolomemSlot'], bool],
                               exit_func: Callable[[], None],
                               filter_func: Callable[['HolomemSlot'], bool] = None) -> bool:
        """
        Generic handler for attachment modes (cheer, support).

        Args:
            x, y: Click position
            attach_func: Function to attach item to slot, returns True if successful
            exit_func: Function to exit the mode
            filter_func: Optional filter for valid slots (e.g., can_attach_support check)

        Returns:
            True (always consumes the click in attachment mode)
        """
        d = self.display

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
            self.display.attach_cheer_to_slot,
            self.display.exit_cheer_mode
        )

    def handle_support_attach_mode_click(self, x: int, y: int) -> bool:
        """Handle click in support attachment mode."""
        d = self.display

        def can_attach(slot):
            from src.backend.board import PlayerZone
            return d.support_attach_card and PlayerZone.can_attach_support(slot, d.support_attach_card)

        return self.handle_attachment_mode(
            x, y,
            d.attach_support_to_slot,
            d.exit_support_attach_mode,
            filter_func=can_attach
        )

    def handle_move_mode_click(self, x: int, y: int) -> bool:
        """Handle click in move mode."""
        d = self.display

        if x >= d.BOARD_WIDTH or y < d.BOARD_HALF_HEIGHT:
            d.exit_move_mode()
            return True

        y_base = d.BOARD_HALF_HEIGHT

        # Check center
        if self._check_slot_at(x, y, d.ZONE_CENTER, y_base, False):
            if d.perform_move("center"):
                return True

        # Check collab
        if self._check_slot_at(x, y, d.ZONE_COLLAB, y_base, False):
            if d.perform_move("collab"):
                return True

        # Check back zone area
        if self._check_back_zone_area(x, y, y_base, False):
            if d.perform_move("back"):
                return True

        d.exit_move_mode()
        return True

    def handle_bloom_mode_click(self, x: int, y: int) -> bool:
        """Handle click in bloom mode."""
        d = self.display

        if x >= d.BOARD_WIDTH or y < d.BOARD_HALF_HEIGHT:
            d.exit_bloom_mode()
            return True

        zone = d.engine.board.player_zone
        y_base = d.BOARD_HALF_HEIGHT

        # Check center
        if zone.center and d.can_bloom_onto(zone.center):
            if self._check_slot_at(x, y, d.ZONE_CENTER, y_base, False):
                if d.perform_bloom(zone.center, zone):
                    return True

        # Check collab
        if zone.collab and d.can_bloom_onto(zone.collab):
            if self._check_slot_at(x, y, d.ZONE_COLLAB, y_base, False):
                if d.perform_bloom(zone.collab, zone):
                    return True

        # Check back row (need full iteration with bloom check)
        def bloom_callback(slot):
            if d.can_bloom_onto(slot):
                return d.perform_bloom(slot, zone)
            return False

        if self._check_back_row_click(x, y, zone, y_base, False, bloom_callback):
            return True

        d.exit_bloom_mode()
        return True

    def handle_placement_mode_click(self, x: int, y: int) -> bool:
        """Handle click in placement mode."""
        d = self.display

        if x >= d.BOARD_WIDTH or y < d.BOARD_HALF_HEIGHT:
            d.exit_placement_mode()
            return True

        zone = d.engine.board.player_zone
        y_base = d.BOARD_HALF_HEIGHT

        # Check center zone
        if self._check_slot_at(x, y, d.ZONE_CENTER, y_base, False):
            if d.place_card_on_zone("center", zone):
                return True

        # Check back zone area (entire area, not individual slots)
        bx, by, bw, bh = d.transform_zone_pos(d.ZONE_BACK, y_base, False)
        back_rect = pygame.Rect(bx, by, bw, bh)
        if back_rect.collidepoint(x, y):
            if d.place_card_on_zone("back", zone):
                return True

        d.exit_placement_mode()
        return True

    # ========== Mode State Helpers ==========

    def is_any_mode_active(self) -> bool:
        """Check if any board interaction mode is currently active."""
        d = self.display
        return (d.cheer_mode or d.support_attach_mode or
                d.move_mode or d.bloom_mode or d.placement_mode)

    def handle_current_mode_click(self, x: int, y: int) -> bool:
        """
        Handle click for whichever mode is currently active.

        Returns:
            True if a mode handled the click, False if no mode is active
        """
        d = self.display

        if d.cheer_mode:
            return self.handle_cheer_mode_click(x, y)
        if d.support_attach_mode:
            return self.handle_support_attach_mode_click(x, y)
        if d.move_mode:
            return self.handle_move_mode_click(x, y)
        if d.bloom_mode:
            return self.handle_bloom_mode_click(x, y)
        if d.placement_mode:
            return self.handle_placement_mode_click(x, y)

        return False
