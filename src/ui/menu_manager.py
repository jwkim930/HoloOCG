"""Unified menu management for the game display."""

from typing import Any, Callable, Optional, TYPE_CHECKING
import pygame

if TYPE_CHECKING:
    from src.ui.display import GameDisplay

from src.backend.board import PlayerZone
from src.backend.cards import Card, Deck
from src.backend.engine import GameEngine
from src.ui.context_menu import (
    ContextMenu, MenuButton, MenuConfig, DynamicListMenu, ContextData, MenuId
)


class MenuManager:
    """
    Manages all context menus in the game.

    Uses a registry-based approach: menus are stored in a dict keyed by MenuId.
    Generic methods handle state queries, closing, click handling, drawing, and
    text input — eliminating the need for per-menu boilerplate methods.

    Domain-specific open_* methods are kept because they contain real logic
    (button configs, conditional visibility, positioning).
    """

    # Parent-child relationships for close_group
    _CHILDREN: dict[MenuId, list[MenuId]] = {
        MenuId.DECK_DROPDOWN: [MenuId.DECK_DROPDOWN_DRAW_INPUT, MenuId.DECK_DROPDOWN_PEEK_INPUT],
        MenuId.BOARD_MENU: [MenuId.STACK_MENU, MenuId.BOARD_MENU_DAMAGE_INPUT],
        MenuId.SUPPORT_MENU: [MenuId.SUPPORT_SUBMENU],
        MenuId.CHEER_MENU: [MenuId.CHEER_MENU_INPUT],
        MenuId.ARCHIVE_MENU: [MenuId.ARCHIVE_SUBMENU],
    }
    _PARENT_OF: dict[MenuId, MenuId] = {
        child: parent
        for parent, children in _CHILDREN.items()
        for child in children
    }

    # Menus that have text input
    _INPUT_MENUS = [
        MenuId.DECK_DROPDOWN_DRAW_INPUT, MenuId.DECK_DROPDOWN_PEEK_INPUT,
        MenuId.HOLO_POWER_MENU,
        MenuId.CHEER_MENU_INPUT,
        MenuId.BOARD_MENU_DAMAGE_INPUT
    ]

    # Confirm action strings returned by handle_menu_click for input menus
    _CONFIRM_ACTIONS: dict[MenuId, str] = {
        MenuId.DECK_DROPDOWN_DRAW_INPUT: "deck_draw_n_confirm",
        MenuId.DECK_DROPDOWN_PEEK_INPUT: "peek_deck_confirm",
        MenuId.HOLO_POWER_MENU: "holo_power_archive_confirm",
        MenuId.CHEER_MENU_INPUT: "cheer_to_life_confirm",
        MenuId.BOARD_MENU_DAMAGE_INPUT: "board_damage_confirm",
    }

    # Draw order (z-order)
    _DRAW_ORDER = [
        MenuId.DECK_DROPDOWN, MenuId.DECK_DROPDOWN_DRAW_INPUT, MenuId.DECK_DROPDOWN_PEEK_INPUT,
        MenuId.PEEK_DECK_CONTEXT_MENU,
        MenuId.HOLO_POWER_MENU,
        MenuId.HAND_MENU,
        MenuId.BOARD_MENU, MenuId.STACK_MENU, MenuId.BOARD_MENU_DAMAGE_INPUT,
        MenuId.SUPPORT_MENU, MenuId.SUPPORT_SUBMENU,
        MenuId.CHEER_MENU, MenuId.CHEER_MENU_INPUT,
        MenuId.ARCHIVE_MENU, MenuId.ARCHIVE_SUBMENU,
        MenuId.LIFE_MENU
    ]

    # Top-level menus (for is_any_menu_open)
    _TOP_LEVEL_MENUS = [
        MenuId.DECK_DROPDOWN, MenuId.HAND_MENU, MenuId.BOARD_MENU,
        MenuId.SUPPORT_MENU, MenuId.CHEER_MENU, MenuId.HOLO_POWER_MENU,
        MenuId.ARCHIVE_MENU,
    ]

    def __init__(self, engine: GameEngine, locale_func: Callable[[str], str],
                 card_display_func: Callable[[Card], str],
                 support_display_func: Callable[[Card], str]):
        self._engine = engine
        self._t = locale_func
        self._get_card_display_name = card_display_func
        self._get_support_card_name = support_display_func

        # Registry of all menus
        self._menus: dict[MenuId, ContextMenu | DynamicListMenu] = {
            MenuId.DECK_DROPDOWN: ContextMenu(MenuConfig(width=160), self._t),
            MenuId.DECK_DROPDOWN_DRAW_INPUT: ContextMenu(MenuConfig(), self._t),
            MenuId.DECK_DROPDOWN_PEEK_INPUT: ContextMenu(MenuConfig(), self._t),
            MenuId.PEEK_DECK_CONTEXT_MENU: ContextMenu(MenuConfig(), self._t),
            MenuId.HAND_MENU: ContextMenu(MenuConfig(width=160), self._t),
            MenuId.BOARD_MENU: ContextMenu(MenuConfig(), self._t),
            MenuId.STACK_MENU: DynamicListMenu(
                MenuConfig(width=180), self._t,
                display_func=lambda card: self._get_card_display_name(card)
            ),
            MenuId.BOARD_MENU_DAMAGE_INPUT: ContextMenu(MenuConfig(), self._t),
            MenuId.CHEER_MENU: ContextMenu(MenuConfig(), self._t),
            MenuId.CHEER_MENU_INPUT: ContextMenu(MenuConfig(), self._t),
            MenuId.SUPPORT_MENU: ContextMenu(MenuConfig(), self._t),
            MenuId.SUPPORT_SUBMENU: DynamicListMenu(
                MenuConfig(width=200), self._t,
                display_func=lambda card: self._get_support_card_name(card)
            ),
            MenuId.HOLO_POWER_MENU: ContextMenu(MenuConfig(), self._t),
            MenuId.ARCHIVE_MENU: ContextMenu(MenuConfig(), self._t),
            MenuId.ARCHIVE_SUBMENU: DynamicListMenu(
                MenuConfig(width=200), self._t,
                display_func=lambda card: self._get_card_display_name(card)
            ),
            MenuId.LIFE_MENU: ContextMenu(MenuConfig(), self._t)
        }

        # Support menu uses built-in submenu support for draw/click delegation
        self._menus[MenuId.SUPPORT_MENU].set_submenu(self._menus[MenuId.SUPPORT_SUBMENU])

    # ========== Generic State Queries ==========

    def is_open(self, menu_id: MenuId) -> bool:
        return self._menus[menu_id].is_open()

    def is_any_menu_open(self) -> bool:
        return any(self._menus[mid].is_open() for mid in self._TOP_LEVEL_MENUS)

    # ========== Generic Close ==========

    def close(self, menu_id: MenuId):
        """Close a single menu."""
        self._menus[menu_id].close()

    def close_group(self, menu_id: MenuId):
        """Close menu + all children. If menu_id is a child, finds parent first."""
        root = self._PARENT_OF.get(menu_id, menu_id)
        self._menus[root].close()
        for child in self._CHILDREN.get(root, []):
            self._menus[child].close()

    # ========== Generic Click Handling ==========

    def handle_menu_click(self, menu_id: MenuId, pos: tuple[int, int]) -> Optional[str]:
        """Generic click handler. Checks input children first, then main menu.

        Returns action string, or None (already handled outside/close).
        """
        # Check input children first
        for child_id in self._CHILDREN.get(menu_id, []):
            child = self._menus[child_id]
            if child.is_open():
                result = child.handle_click(pos)
                if result == "input_confirm":
                    return self._CONFIRM_ACTIONS.get(child_id)
                elif result == "input_activate":
                    return None
                elif result == "outside":
                    child.close()
                    return None

        # Check main menu
        menu = self._menus[menu_id]
        result = menu.handle_click(pos)
        if result == "input_confirm":
            return self._CONFIRM_ACTIONS.get(menu_id)
        elif result == "input_activate":
            return None
        elif result == "outside":
            self.close_group(menu_id)
            return None
        return result

    # ========== Generic Accessors ==========

    def get_context(self, menu_id: MenuId) -> Optional[ContextData]:
        return self._menus[menu_id].context

    def get_input_text(self, menu_id: MenuId) -> str:
        return self._menus[menu_id].input_text

    def get_clicked_item(self, menu_id: MenuId, result: str) -> Optional[Any]:
        menu = self._menus[menu_id]
        if isinstance(menu, DynamicListMenu):
            return menu.get_clicked_item(result)
        return None

    # ========== Input Menu Support ==========

    def get_active_input_menu(self) -> Optional[MenuId]:
        """Return the MenuId of the currently active input menu, or None."""
        for menu_id in self._INPUT_MENUS:
            menu = self._menus[menu_id]
            if menu.is_open() and menu.input_active:
                return menu_id
        return None

    def handle_text_input(self, char: str):
        """Handle text input for the active input menu."""
        for menu_id in self._INPUT_MENUS:
            if self._menus[menu_id].input_active:
                self._menus[menu_id].append_input_char(char)
                return

    def handle_backspace(self):
        """Handle backspace for the active input menu."""
        for menu_id in self._INPUT_MENUS:
            if self._menus[menu_id].input_active:
                self._menus[menu_id].backspace_input()
                return

    def execute_input_confirm(self, display: 'GameDisplay', menu_id: MenuId):
        """Execute the confirm action for an input menu."""
        text = self.get_input_text(menu_id)
        if not text.isdigit():
            return
        count = int(text)
        if count <= 0:
            return
        if menu_id == MenuId.DECK_DROPDOWN_DRAW_INPUT:
            self._engine.draw_cards(count)
        elif menu_id == MenuId.DECK_DROPDOWN_PEEK_INPUT:
            to_peek = int(self.get_input_text(MenuId.DECK_DROPDOWN_PEEK_INPUT))
            display.enter_peek_mode(display.engine.board.player_zone.main_deck.peek(to_peek), "deck")
        elif menu_id == MenuId.HOLO_POWER_MENU:
            self._engine.board.player_zone.move_holo_power_to_archive(count)
        elif menu_id == MenuId.CHEER_MENU_INPUT:
            self._engine.board.player_zone.add_cheer_to_life(count)
        elif menu_id == MenuId.BOARD_MENU_DAMAGE_INPUT:
            ctx = self._menus[MenuId.BOARD_MENU].context
            if ctx and ctx.slot_name and ctx.zone:
                from src.ui.board_modes import BoardModeHandler
                slot_data = BoardModeHandler.get_slot_data(
                    ctx.slot_name, ctx.zone, back_index=ctx.back_index)
                if slot_data:
                    slot_data["damage"] = slot_data.get("damage", 0) + count

    # ========== Drawing ==========

    def draw_all(self, screen: pygame.Surface):
        """Draw all open menus in correct z-order."""
        for menu_id in self._DRAW_ORDER:
            self._menus[menu_id].draw(screen)

    # ========== Domain-Specific Open Methods ==========

    def open_deck_dropdown(self, pos: tuple[int, int], zone: PlayerZone):
        """Open the deck action dropdown at the given position."""
        buttons = [
            MenuButton("draw_1", "draw_1", (70, 70, 80), (100, 100, 110)),
            MenuButton("draw_n", "draw_n", (70, 80, 70), (100, 110, 100)),
            MenuButton("shuffle", "shuffle", (100, 80, 80), (130, 110, 110)),
            MenuButton("to_holo_power", "to_holo_power", (80, 70, 90), (110, 100, 120)),
            MenuButton("peek_deck", "peek_deck", (80, 80, 100), (110, 110, 130))
        ]
        self._menus[MenuId.DECK_DROPDOWN].open(pos, buttons, context=ContextData(zone=zone))

    def open_deck_draw_n_input(self):
        """Open the Draw N input submenu."""
        menu_rect = self._menus[MenuId.DECK_DROPDOWN].get_menu_rect()
        pos = (menu_rect.right + 5, menu_rect.top) if menu_rect else (0, 0)
        self._menus[MenuId.DECK_DROPDOWN_DRAW_INPUT].open_with_input(pos, "draw_count")

    def open_peek_deck_input(self):
        """Open the Peek Deck input submenu."""
        menu_rect = self._menus[MenuId.DECK_DROPDOWN].get_menu_rect()
        pos = (menu_rect.right + 5, menu_rect.top) if menu_rect else (0, 0)
        self._menus[MenuId.DECK_DROPDOWN_PEEK_INPUT].open_with_input(pos, "draw_count")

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
        self._menus[MenuId.HAND_MENU].open(pos, buttons, context=ContextData(card=card))

    def open_board_menu(self, pos: tuple[int, int], slot: str, zone: PlayerZone,
                        back_index: Optional[int] = None, has_stack: bool = False,
                        is_back: bool = False, is_resting: bool = False):
        """Open the board card context menu."""
        buttons = [
            MenuButton("move", "move", (70, 100, 130), (100, 130, 160)),
            MenuButton("flip", "flip", (100, 100, 70), (130, 130, 100)),
            MenuButton("view_stack", "view_stack", (100, 80, 120), (130, 110, 150), visible=has_stack),
            MenuButton("rest", "rest", (100, 80, 100), (130, 110, 130), visible=is_back and not is_resting),
            MenuButton("wake", "wake", (80, 100, 100), (110, 130, 130), visible=is_back and is_resting),
            MenuButton("damage", "damage", (130, 70, 70), (160, 100, 100)),
            MenuButton("reset_damage", "reset_damage", (70, 130, 70), (100, 160, 100)),
            MenuButton("to_archive", "to_archive", (100, 70, 70), (130, 100, 100)),
            MenuButton("to_hand", "to_hand", (70, 100, 70), (100, 130, 100)),
        ]
        self._menus[MenuId.BOARD_MENU].open(
            pos, buttons, context=ContextData(slot_name=slot, zone=zone, back_index=back_index))

    def open_stack_menu(self, stacked_cards: Deck):
        """Open the stack submenu showing stacked cards."""
        if not stacked_cards:
            return
        menu_rect = self._menus[MenuId.BOARD_MENU].get_menu_rect()
        pos = (menu_rect.right + 5, menu_rect.top) if menu_rect else (0, 0)
        menu = self._menus[MenuId.STACK_MENU]
        if isinstance(menu, DynamicListMenu):
            menu.open_with_items(pos, stacked_cards.cards)

    def open_board_damage_input(self):
        """Open the damage input submenu."""
        menu_rect = self._menus[MenuId.BOARD_MENU].get_menu_rect()
        pos = (menu_rect.right + 5, menu_rect.top) if menu_rect else (0, 0)
        self._menus[MenuId.BOARD_MENU_DAMAGE_INPUT].open_with_input(pos, "damage")

    def open_support_menu(self, pos: tuple[int, int], cards: Deck, is_opponent: bool = False):
        """Open the support in effect menu."""
        has_attachable = any(
            card.data.get("subtype", "") in ("tool", "mascot", "fan")
            for card in cards.cards
        )

        buttons = [
            MenuButton("view_info", "view_info", (80, 100, 100), (110, 130, 130)),
        ]
        if not is_opponent:
            if has_attachable:
                buttons.append(MenuButton("attach_support", "attach_support", (80, 100, 80), (110, 130, 110)))
            buttons.append(MenuButton("to_archive", "to_archive", (100, 80, 80), (130, 110, 110)))

        self._menus[MenuId.SUPPORT_MENU].open(
            pos, buttons, context=ContextData(cards=cards.copy(), is_opponent=is_opponent))

    def open_support_submenu(self, action: str):
        """Open the support submenu for card selection."""
        context = self._menus[MenuId.SUPPORT_MENU].context
        if not context:
            return
        cards = context.cards.cards
        if action == "attach":
            cards = [c for c in cards if c.data.get("subtype", "") in ("tool", "mascot", "fan")]

        if action == "archive":
            bg_color = (90, 70, 70)
            border_color = (120, 100, 100)
        elif action == "attach":
            bg_color = (70, 90, 70)
            border_color = (100, 120, 100)
        else:  # view
            bg_color = (70, 90, 90)
            border_color = (100, 120, 120)

        menu_rect = self._menus[MenuId.SUPPORT_MENU].get_menu_rect()
        pos = (menu_rect.right + 5, menu_rect.top) if menu_rect else (0, 0)

        menu = self._menus[MenuId.SUPPORT_SUBMENU]
        if isinstance(menu, DynamicListMenu):
            menu.open_with_items(pos, cards, context=ContextData(
                action=action, item_bg_color=bg_color, item_border_color=border_color
            ))

    def open_cheer_menu(self, pos: tuple[int, int]):
        """Open the cheer deck context menu."""
        buttons = [
            MenuButton("view_top", "view_top", (80, 100, 100), (110, 130, 130)),
            MenuButton("to_holomem", "to_holomem", (100, 80, 120), (130, 110, 150)),
            MenuButton("to_life", "to_life", (120, 100, 80), (150, 130, 110)),
        ]
        self._menus[MenuId.CHEER_MENU].open(pos, buttons)

    def open_cheer_add_life_dropdown(self):
        """Open the cheer-to-life input submenu."""
        menu_rect = self._menus[MenuId.CHEER_MENU].get_menu_rect()
        pos = (menu_rect.right + 5, menu_rect.top) if menu_rect else (0, 0)
        self._menus[MenuId.CHEER_MENU_INPUT].open_with_input(pos, "draw_count")

    def open_holo_power_menu(self, pos: tuple[int, int]):
        """Open the holo power context menu with input."""
        self._menus[MenuId.HOLO_POWER_MENU].open_with_input(pos, "power_archive")

    def open_archive_menu(self, pos: tuple[int, int], cards: Deck, is_opponent: bool = False):
        """Open the archive context menu."""
        buttons = [
            MenuButton("view_info", "view_info", (80, 100, 100), (110, 130, 130)),
        ]
        if not is_opponent:
            buttons += [
                MenuButton("to_deck", "to_deck", (70, 70, 100), (100, 100, 130)),
                MenuButton("to_hand", "to_hand", (70, 100, 70), (100, 130, 100)),
                MenuButton("to_stage", "to_stage", (90, 70, 100), (120, 100, 130)),
            ]
        self._menus[MenuId.ARCHIVE_MENU].open(
            pos, buttons, context=ContextData(cards=cards.copy(), is_opponent=is_opponent))

    def open_archive_submenu(self, action: str):
        """Open the archive submenu for card selection."""
        context = self._menus[MenuId.ARCHIVE_MENU].context
        if not context:
            return
        cards = context.cards
        if action == "to_hand":
            cards = [c for c in cards.cards if c.card_type != "cheer"]

        if action == "to_deck":
            bg_color = (70, 70, 90)
            border_color = (100, 100, 120)
        elif action == "to_hand":
            bg_color = (70, 90, 70)
            border_color = (100, 120, 100)
        elif action == "to_stage":
            bg_color = (80, 70, 90)
            border_color = (110, 100, 120)
        else:  # view
            bg_color = (70, 90, 90)
            border_color = (100, 120, 120)

        menu_rect = self._menus[MenuId.ARCHIVE_MENU].get_menu_rect()
        pos = (menu_rect.right + 5, menu_rect.top) if menu_rect else (0, 0)

        menu = self._menus[MenuId.ARCHIVE_SUBMENU]
        if isinstance(menu, DynamicListMenu):
            menu.open_with_items(pos, cards.cards, context=ContextData(
                action=action, item_bg_color=bg_color, item_border_color=border_color
            ))

    def open_life_menu(self, pos: tuple[int, int], life_pile: Deck):
        """Open the life context menu."""
        buttons = [
            MenuButton("view_top", "view_top", (80, 100, 100), (110, 130, 130)),
            MenuButton("to_holomem", "to_holomem", (80, 70, 90), (110, 100, 120)),
            MenuButton("to_deck", "to_deck", (70, 70, 100), (100, 100, 130))
        ]
        self._menus[MenuId.LIFE_MENU].open(pos, buttons, context=ContextData(cards=life_pile))

    def open_peek_context_menu(self, pos: tuple[int, int], card: Card, buttons: list[MenuButton]):
        """Open a context menu for a card in peek mode."""
        self._menus[MenuId.PEEK_DECK_CONTEXT_MENU].open(pos, buttons, context=ContextData(card=card))