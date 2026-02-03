"""Unified menu management for the game display."""

from typing import Callable, Optional
import pygame

from src.backend.board import PlayerZone
from src.backend.cards import Card
from src.ui.context_menu import ContextMenu, MenuButton, MenuConfig, DynamicListMenu, ContextData


class MenuManager:
    """
    Manages all context menus in the game.

    Consolidates menu creation, opening, closing, drawing, and click handling.
    """

    def __init__(self, locale_func: Callable[[str], str],
                 card_display_func: Callable[[Card], str],
                 support_display_func: Callable[[Card], str]):
        """
        Initialize the menu manager.

        Args:
            locale_func: Function to get localized text (_t)
            card_display_func: Function to get card display name
            support_display_func: Function to get support card display name
        """
        self._t = locale_func
        self._get_card_display_name = card_display_func
        self._get_support_card_name = support_display_func

        # Deck action dropdown menu
        self._deck_dropdown = ContextMenu(MenuConfig(width=160), self._t)
        # Deck dropdown input submenu for "Draw N"
        self._deck_dropdown_input = ContextMenu(MenuConfig(), self._t)

        # Hand card context menu
        self._hand_menu = ContextMenu(MenuConfig(width=160), self._t)

        # Board card context menu
        self._board_menu = ContextMenu(MenuConfig(), self._t)

        # Stack submenu
        self._stack_menu = DynamicListMenu(
            MenuConfig(width=180), self._t,
            display_func=lambda card: self._get_card_display_name(card)
        )

        # Cheer deck menu
        self._cheer_menu = ContextMenu(MenuConfig(), self._t)
        # Deck dropdown input submenu for "To LIFE"
        self._cheer_menu_input = ContextMenu(MenuConfig(), self._t)

        # Support in effect menu
        self._support_menu = ContextMenu(MenuConfig(), self._t)
        # Support submenu for card selection
        self._support_submenu = DynamicListMenu(
            MenuConfig(width=200), self._t,
            display_func=lambda card: self._get_support_card_name(card)
        )
        self._support_menu.set_submenu(self._support_submenu)

        # Holo Power menu
        self._holo_power_menu = ContextMenu(MenuConfig(), self._t)

    # ========== Deck Dropdown ==========

    def open_deck_dropdown(self, pos: tuple[int, int], zone: PlayerZone):
        """Open the deck action dropdown at the given position."""
        buttons = [
            MenuButton("draw_1", "draw_1", (70, 70, 80), (100, 100, 110)),
            MenuButton("draw_n", "draw_n", (70, 80, 70), (100, 110, 100)),
            MenuButton("to_holo_power", "to_holo_power", (80, 70, 90), (110, 100, 120)),
        ]
        self._deck_dropdown.open(pos, buttons, context=ContextData(zone=zone))

    def close_deck_dropdown(self):
        """Close the deck action dropdown."""
        self._deck_dropdown.close()
        self._deck_dropdown_input.close()

    def open_deck_draw_n_input(self):
        """Open the Draw N input submenu."""
        menu_rect = self._deck_dropdown.get_menu_rect()
        pos = (menu_rect.right + 5, menu_rect.top) if menu_rect else (0, 0)
        self._deck_dropdown_input.open_with_input(pos, "draw_count")

    @property
    def deck_dropdown_context(self) -> Optional[ContextData]:
        """Get the deck dropdown context."""
        return self._deck_dropdown.context

    @property
    def deck_dropdown_input_text(self) -> str:
        """Get the deck dropdown input text."""
        return self._deck_dropdown_input.input_text

    # ========== Hand Menu ==========

    def open_hand_menu(self, pos: tuple[int, int], card: Card):
        """Open the hand card context menu."""
        level = card.data.get("level", "")
        is_placeable = level in ("debut", "spot")
        is_bloom_card = level in ("1st", "2nd")
        is_support_card = card.card_type == "support"

        buttons = [
            MenuButton("bloom", "bloom", (180, 100, 140), (200, 130, 170), visible=is_bloom_card),
            MenuButton("place_face_up", "place_face_up", (70, 80, 70), (100, 110, 100), visible=is_placeable),
            MenuButton("place_face_down", "place_face_down", (70, 70, 80), (100, 100, 110), visible=is_placeable),
            MenuButton("play_support", "play_support", (100, 130, 80), (130, 160, 110), visible=is_support_card),
            MenuButton("to_deck", "to_deck", (80, 80, 100), (110, 110, 130)),
            MenuButton("all_to_deck", "all_to_deck", (100, 80, 80), (130, 110, 110)),
            MenuButton("to_archive", "to_archive", (100, 70, 70), (130, 100, 100)),
        ]
        self._hand_menu.open(pos, buttons, context=ContextData(card=card))

    def close_hand_menu(self):
        """Close the hand card context menu."""
        self._hand_menu.close()

    @property
    def hand_menu_card(self) -> Optional[Card]:
        """Get the card from hand menu context."""
        if self._hand_menu.context:
            return self._hand_menu.context.card
        return None

    # ========== Board Menu ==========

    def open_board_menu(self, pos: tuple[int, int], slot: str, zone: PlayerZone,
                        back_index: Optional[int] = None, has_stack: bool = False):
        """Open the board card context menu."""
        buttons = [
            MenuButton("move", "move", (70, 100, 130), (100, 130, 160)),
            MenuButton("flip", "flip", (100, 100, 70), (130, 130, 100)),
            MenuButton("view_stack", "view_stack", (100, 80, 120), (130, 110, 150), visible=has_stack),
            MenuButton("to_archive", "to_archive", (100, 70, 70), (130, 100, 100)),
            MenuButton("to_hand", "to_hand", (70, 100, 70), (100, 130, 100)),
        ]
        self._board_menu.open(pos, buttons, context=ContextData(slot_name=slot, zone=zone, back_index=back_index))

    def close_board_menu(self):
        """Close the board card context menu."""
        self._board_menu.close()
        self._stack_menu.close()

    @property
    def board_menu_context(self) -> Optional[ContextData]:
        """Get the board menu context."""
        return self._board_menu.context

    # ========== Stack Menu ==========

    def open_stack_menu(self, stacked_cards: list[Card]):
        """Open the stack submenu showing stacked cards."""
        if not stacked_cards:
            return
        # Position to the right of the board menu
        menu_rect = self._board_menu.get_menu_rect()
        if menu_rect:
            pos = (menu_rect.right + 5, menu_rect.top)
        else:
            pos = (0, 0)
        self._stack_menu.open_with_items(pos, stacked_cards)

    def close_stack_menu(self):
        """Close the stack submenu."""
        self._stack_menu.close()

    def get_stack_clicked_item(self, result: str) -> Optional[Card]:
        """Get the clicked item from stack menu result."""
        return self._stack_menu.get_clicked_item(result)

    # ========== Support Menu ==========

    def open_support_menu(self, pos: tuple[int, int], cards: list[Card], is_opponent: bool = False):
        """Open the support in effect menu."""
        # Check if there are attachable cards (tool, mascot, fan)
        has_attachable = any(
            card.data.get("subtype", "") in ("tool", "mascot", "fan")
            for card in cards
        )

        # Build buttons dynamically
        buttons = [
            MenuButton("view_info", "view_info", (80, 100, 100), (110, 130, 130)),
        ]
        if not is_opponent:
            if has_attachable:
                buttons.append(MenuButton("attach_support", "attach_support", (80, 100, 80), (110, 130, 110)))
            buttons.append(MenuButton("to_archive", "to_archive", (100, 80, 80), (130, 110, 110)))

        self._support_menu.open(pos, buttons, context=ContextData(cards=list(cards), is_opponent=is_opponent))

    def close_support_menu(self):
        """Close the support in effect menu and submenu."""
        self._support_menu.close()
        self._support_submenu.close()

    def open_support_submenu(self, action: str):
        """Open the support submenu for card selection."""
        if not self._support_menu.context:
            return
        cards = self._support_menu.context.cards
        if action == "attach":
            # Only show attachable cards (tool, mascot, fan)
            cards = [c for c in cards if c.data.get("subtype", "") in ("tool", "mascot", "fan")]

        # Set item colors based on action
        if action == "archive":
            bg_color = (90, 70, 70)
            border_color = (120, 100, 100)
        elif action == "attach":
            bg_color = (70, 90, 70)
            border_color = (100, 120, 100)
        else:  # view
            bg_color = (70, 90, 90)
            border_color = (100, 120, 120)

        # Position submenu to the right of main menu
        menu_rect = self._support_menu.get_menu_rect()
        pos = (menu_rect.right + 5, menu_rect.top) if menu_rect else (0, 0)

        self._support_submenu.open_with_items(pos, cards, context=ContextData(
            action=action, item_bg_color=bg_color, item_border_color=border_color
        ))

    def close_support_submenu(self):
        """Close only the support submenu, keeping main menu open."""
        self._support_submenu.close()

    @property
    def support_menu_cards(self) -> list[Card]:
        """Get the cards from support menu context."""
        if self._support_menu.context:
            return self._support_menu.context.cards
        return []

    @property
    def support_submenu_action(self) -> Optional[str]:
        """Get the action from support submenu context."""
        if self._support_submenu.context:
            return self._support_submenu.context.action
        return None

    def get_support_submenu_clicked_item(self, result: str) -> Optional[Card]:
        """Get the clicked item from support submenu result."""
        return self._support_submenu.get_clicked_item(result)

    # ========== Cheer Menu ==========

    def open_cheer_menu(self, pos: tuple[int, int]):
        """Open the cheer deck context menu."""
        buttons = [
            MenuButton("view_top", "view_top", (80, 100, 100), (110, 130, 130)),
            MenuButton("to_holomem", "to_holomem", (100, 80, 120), (130, 110, 150)),
            MenuButton("to_life", "to_life", (120, 100, 80), (150, 130, 110)),
        ]
        self._cheer_menu.open(pos, buttons)

    def open_cheer_add_life_dropdown(self):
        menu_rect = self._cheer_menu.get_menu_rect()
        pos = (menu_rect.right + 5, menu_rect.top) if menu_rect else (0, 0)
        self._cheer_menu_input.open_with_input(pos, "draw_count")

    def close_cheer_menu(self):
        """Close the cheer deck context menu."""
        self._cheer_menu.close()
        self._cheer_menu_input.close()

    @property
    def cheer_menu_input_text(self) -> str:
        """Get the deck dropdown input text."""
        return self._cheer_menu_input.input_text

    # ========== Holo Power Menu ==========

    def open_holo_power_menu(self, pos: tuple[int, int]):
        """Open the holo power context menu with input."""
        self._holo_power_menu.open_with_input(pos, "power_archive")

    def close_holo_power_menu(self):
        """Close the holo power context menu."""
        self._holo_power_menu.close()

    @property
    def holo_power_input_text(self) -> str:
        """Get the holo power input text."""
        return self._holo_power_menu.input_text

    # ========== State Queries ==========

    def is_deck_dropdown_open(self) -> bool:
        return self._deck_dropdown.is_open()

    def is_deck_dropdown_input_open(self) -> bool:
        return self._deck_dropdown_input.is_open()

    def is_deck_dropdown_input_active(self) -> bool:
        return self._deck_dropdown_input.input_active

    def is_hand_menu_open(self) -> bool:
        return self._hand_menu.is_open()

    def is_board_menu_open(self) -> bool:
        return self._board_menu.is_open()

    def is_stack_menu_open(self) -> bool:
        return self._stack_menu.is_open()

    def is_support_menu_open(self) -> bool:
        return self._support_menu.is_open()

    def is_support_submenu_open(self) -> bool:
        return self._support_submenu.is_open()

    def is_cheer_menu_open(self) -> bool:
        return self._cheer_menu.is_open()

    def is_cheer_menu_input_open(self) -> bool:
        return self._cheer_menu_input.is_open()

    def is_cheer_menu_input_active(self) -> bool:
        return self._cheer_menu_input.input_active

    def is_holo_power_menu_open(self) -> bool:
        return self._holo_power_menu.is_open()

    def is_holo_power_input_active(self) -> bool:
        return self._holo_power_menu.input_active

    def is_any_menu_open(self) -> bool:
        """Check if any menu is currently open."""
        return (self._deck_dropdown.is_open() or
                self._hand_menu.is_open() or
                self._board_menu.is_open() or
                self._stack_menu.is_open() or
                self._support_menu.is_open() or
                self._cheer_menu.is_open() or
                self._holo_power_menu.is_open())

    # ========== Text Input Handling ==========

    def handle_text_input(self, char: str):
        """Handle text input for active menus."""
        if self._deck_dropdown_input.input_active:
            self._deck_dropdown_input.append_input_char(char)
        elif self._holo_power_menu.input_active:
            self._holo_power_menu.append_input_char(char)
        elif self._cheer_menu_input.input_active:
            self._cheer_menu_input.append_input_char(char)

    def handle_backspace(self):
        """Handle backspace for active input menus."""
        if self._deck_dropdown_input.input_active:
            self._deck_dropdown_input.backspace_input()
        elif self._holo_power_menu.input_active:
            self._holo_power_menu.backspace_input()
        elif self._cheer_menu_input.input_active:
            self._cheer_menu_input.backspace_input()

    # ========== Drawing ==========

    def draw_all(self, screen: pygame.Surface):
        """Draw all open menus in correct z-order."""
        # Draw deck dropdown and its input submenu
        self._deck_dropdown.draw(screen)
        self._deck_dropdown_input.draw(screen)

        # Draw holo power menu
        self._holo_power_menu.draw(screen)

        # Draw hand menu
        self._hand_menu.draw(screen)

        # Draw board menu and stack submenu
        self._board_menu.draw(screen)
        self._stack_menu.draw(screen)

        # Draw support menu and submenu
        self._support_menu.draw(screen)
        self._support_submenu.draw(screen)

        # Draw cheer menu
        self._cheer_menu.draw(screen)
        self._cheer_menu_input.draw(screen)

    # ========== Click Handling ==========

    def handle_deck_dropdown_click(self, pos: tuple[int, int]) -> Optional[str]:
        """Handle click on deck dropdown. Returns action string or None."""
        if self._deck_dropdown_input.is_open():
            result = self._deck_dropdown_input.handle_click(pos)
            if result == "input_confirm":
                return "deck_draw_n_confirm"
            elif result == "input_activate":
                return None  # Just activating input
            elif result == "outside":
                self._deck_dropdown_input.close()
                return None

        result = self._deck_dropdown.handle_click(pos)
        if result == "outside":
            self.close_deck_dropdown()
            return None
        return result

    def handle_holo_power_click(self, pos: tuple[int, int]) -> Optional[str]:
        """Handle click on holo power menu. Returns action string or None."""
        result = self._holo_power_menu.handle_click(pos)
        if result == "input_confirm":
            return "holo_power_archive_confirm"
        elif result == "input_activate":
            return None
        elif result == "outside":
            self.close_holo_power_menu()
        return None

    def handle_hand_menu_click(self, pos: tuple[int, int]) -> Optional[str]:
        """Handle click on hand menu. Returns action string or None."""
        result = self._hand_menu.handle_click(pos)
        if result == "outside":
            self.close_hand_menu()
            return None
        return result

    def handle_stack_menu_click(self, pos: tuple[int, int]) -> Optional[str]:
        """Handle click on stack menu. Returns action string or None."""
        result = self._stack_menu.handle_click(pos)
        if result == "outside":
            self.close_stack_menu()
            return None
        return result

    def handle_support_submenu_click(self, pos: tuple[int, int]) -> Optional[str]:
        """Handle click on support submenu. Returns action string or None."""
        result = self._support_submenu.handle_click(pos)
        if result == "outside":
            self.close_support_submenu()
            return None
        return result

    def handle_support_menu_click(self, pos: tuple[int, int]) -> Optional[str]:
        """Handle click on support menu. Returns action string or None."""
        result = self._support_menu.handle_click(pos)
        if result == "outside":
            self.close_support_menu()
            return None
        return result

    def handle_board_menu_click(self, pos: tuple[int, int]) -> Optional[str]:
        """Handle click on board menu. Returns action string or None."""
        result = self._board_menu.handle_click(pos)
        if result == "outside":
            self.close_board_menu()
            return None
        return result

    def handle_cheer_menu_click(self, pos: tuple[int, int]) -> Optional[str]:
        """Handle click on cheer menu. Returns action string or None."""
        if self._cheer_menu_input.is_open():
            result = self._cheer_menu_input.handle_click(pos)
            if result == "input_confirm":
                return "cheer_to_life_confirm"
            elif result == "input_activate":
                return None  # Just activating input
            elif result == "outside":
                self._cheer_menu_input.close()
                return None

        result = self._cheer_menu.handle_click(pos)
        if result == "outside":
            self.close_cheer_menu()
            return None
        return result
