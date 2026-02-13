"""Unified menu management for the game display."""

from dataclasses import dataclass, field
from typing import Callable, Optional, TYPE_CHECKING
import pygame

if TYPE_CHECKING:
    from src.ui.display import GameDisplay

from src.backend.actions import GameAction, ActionParams
from src.backend.board import PlayerZone
from src.backend.cards import Card, Deck
from src.backend.engine import GameEngine
from src.ui.context_menu import (
    ContextMenu, MenuButton, MenuConfig, ContextData, MenuId
)


@dataclass
class MenuDef:
    """Single source of truth for a menu's registration metadata."""
    config: MenuConfig = field(default_factory=MenuConfig)
    parent: Optional[MenuId] = None
    is_input: bool = False
    confirm_action: Optional[str] = None
    is_top_level: bool = False
    draw_priority: int = 0


class MenuManager:
    """
    Manages all context menus in the game.

    Uses a registry-based approach: menus are stored in a dict keyed by MenuId.
    Generic methods handle state queries, closing, click handling, drawing, and
    text input — eliminating the need for per-menu boilerplate methods.

    Domain-specific open_* methods are kept because they contain real logic
    (button configs, conditional visibility, positioning).
    """

    # Single source of truth for all menu registrations
    _MENU_DEFS: dict[MenuId, MenuDef] = {
        MenuId.DECK_DROPDOWN:            MenuDef(config=MenuConfig(width=160), is_top_level=True, draw_priority=0),
        MenuId.DECK_DROPDOWN_DRAW_INPUT: MenuDef(parent=MenuId.DECK_DROPDOWN, is_input=True, confirm_action="deck_draw_n_confirm", draw_priority=1),
        MenuId.DECK_DROPDOWN_PEEK_INPUT: MenuDef(parent=MenuId.DECK_DROPDOWN, is_input=True, confirm_action="peek_deck_confirm", draw_priority=2),
        MenuId.PEEK_DECK_CONTEXT_MENU:   MenuDef(draw_priority=3),
        MenuId.HOLO_POWER_MENU:          MenuDef(is_input=True, confirm_action="holo_power_archive_confirm", is_top_level=True, draw_priority=4),
        MenuId.HAND_MENU:                MenuDef(config=MenuConfig(width=160), is_top_level=True, draw_priority=5),
        MenuId.BOARD_MENU:               MenuDef(is_top_level=True, draw_priority=6),
        MenuId.BOARD_MENU_DAMAGE_INPUT:  MenuDef(parent=MenuId.BOARD_MENU, is_input=True, confirm_action="board_damage_confirm", draw_priority=7),
        MenuId.BOARD_MENU_RECOVER_INPUT: MenuDef(parent=MenuId.BOARD_MENU, is_input=True, confirm_action="board_recover_confirm", draw_priority=8),
        MenuId.CHEER_MENU:               MenuDef(is_top_level=True, draw_priority=9),
        MenuId.CHEER_MENU_INPUT:         MenuDef(parent=MenuId.CHEER_MENU, is_input=True, confirm_action="cheer_to_life_confirm", draw_priority=10),
        MenuId.LIFE_MENU:                MenuDef(draw_priority=11),
    }

    def __init__(self, engine: GameEngine, locale_func: Callable[[str], str]):
        self._engine = engine
        self._t = locale_func

        # Derive all registries from _MENU_DEFS
        self._menus: dict[MenuId, ContextMenu] = {
            mid: ContextMenu(defn.config, self._t)
            for mid, defn in self._MENU_DEFS.items()
        }
        self._children: dict[MenuId, list[MenuId]] = {}
        for mid, defn in self._MENU_DEFS.items():
            if defn.parent is not None:
                self._children.setdefault(defn.parent, []).append(mid)
        self._parent_of: dict[MenuId, MenuId] = {
            child: parent
            for parent, children in self._children.items()
            for child in children
        }
        sorted_ids = sorted(self._MENU_DEFS.keys(), key=lambda m: self._MENU_DEFS[m].draw_priority)
        self._draw_order: list[MenuId] = sorted_ids
        self._input_menus: list[MenuId] = [mid for mid in sorted_ids if self._MENU_DEFS[mid].is_input]
        self._confirm_actions: dict[MenuId, str] = {
            mid: defn.confirm_action
            for mid, defn in self._MENU_DEFS.items()
            if defn.confirm_action is not None
        }
        self._top_level: list[MenuId] = [mid for mid in sorted_ids if self._MENU_DEFS[mid].is_top_level]

    # ========== Generic State Queries ==========

    def is_open(self, menu_id: MenuId) -> bool:
        return self._menus[menu_id].is_open()

    def is_any_menu_open(self) -> bool:
        return any(self._menus[mid].is_open() for mid in self._top_level)

    # ========== Generic Close ==========

    def close(self, menu_id: MenuId):
        """Close a single menu."""
        self._menus[menu_id].close()

    def close_group(self, menu_id: MenuId):
        """Close menu + all children. If menu_id is a child, finds parent first."""
        root = self._parent_of.get(menu_id, menu_id)
        self._menus[root].close()
        for child in self._children.get(root, []):
            self._menus[child].close()

    # ========== Generic Click Handling ==========

    def handle_menu_click(self, menu_id: MenuId, pos: tuple[int, int]) -> Optional[str]:
        """Generic click handler. Checks input children first, then main menu.

        Returns action string, or None (already handled outside/close).
        """
        # Check input children first
        for child_id in self._children.get(menu_id, []):
            child = self._menus[child_id]
            if child.is_open():
                result = child.handle_click(pos)
                if result == "input_confirm":
                    return self._confirm_actions.get(child_id)
                elif result == "input_activate":
                    return None
                elif result == "outside":
                    child.close()
                    return None

        # Check main menu
        menu = self._menus[menu_id]
        result = menu.handle_click(pos)
        if result == "input_confirm":
            return self._confirm_actions.get(menu_id)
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

    # ========== Input Menu Support ==========

    def get_active_input_menu(self) -> Optional[MenuId]:
        """Return the MenuId of the currently active input menu, or None."""
        for menu_id in self._input_menus:
            menu = self._menus[menu_id]
            if menu.is_open() and menu.input_active:
                return menu_id
        return None

    def handle_text_input(self, char: str):
        """Handle text input for the active input menu."""
        for menu_id in self._input_menus:
            if self._menus[menu_id].input_active:
                self._menus[menu_id].append_input_char(char)
                return

    def handle_backspace(self):
        """Handle backspace for the active input menu."""
        for menu_id in self._input_menus:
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
            display.dispatch(GameAction("draw_cards", ActionParams(count=count)))
        elif menu_id == MenuId.DECK_DROPDOWN_PEEK_INPUT:
            to_peek = int(self.get_input_text(MenuId.DECK_DROPDOWN_PEEK_INPUT))
            display.enter_peek_mode(display.engine.board.player_zone.main_deck.peek(to_peek), "deck")
        elif menu_id == MenuId.HOLO_POWER_MENU:
            display.dispatch(GameAction("holo_power_to_archive", ActionParams(count=count)))
        elif menu_id == MenuId.CHEER_MENU_INPUT:
            display.dispatch(GameAction("cheer_to_life", ActionParams(count=count)))
        elif menu_id == MenuId.BOARD_MENU_DAMAGE_INPUT:
            ctx = self._menus[MenuId.BOARD_MENU].context
            if ctx and ctx.slot_name and ctx.zone:
                display.dispatch(GameAction("damage", ActionParams(
                    slot=ctx.slot_name, back_index=ctx.back_index, amount=count)))
        elif menu_id == MenuId.BOARD_MENU_RECOVER_INPUT:
            ctx = self._menus[MenuId.BOARD_MENU].context
            if ctx and ctx.slot_name and ctx.zone:
                display.dispatch(GameAction("reset_damage", ActionParams(
                    slot=ctx.slot_name, back_index=ctx.back_index, amount=count)))

    # ========== Drawing ==========

    def draw_all(self, screen: pygame.Surface):
        """Draw all open menus in correct z-order."""
        for menu_id in self._draw_order:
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
            MenuButton("to_deck_bottom", "to_deck_bottom", (80, 80, 100), (110, 110, 130)),
            MenuButton("all_to_deck", "all_to_deck", (100, 80, 80), (130, 110, 110)),
            MenuButton("to_archive", "to_archive", (100, 70, 70), (130, 100, 100)),
            MenuButton("show_card", "show_card", (80, 100, 120), (110, 130, 150)),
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

    def open_board_damage_input(self):
        """Open the damage input submenu."""
        menu_rect = self._menus[MenuId.BOARD_MENU].get_menu_rect()
        pos = (menu_rect.right + 5, menu_rect.top) if menu_rect else (0, 0)
        self._menus[MenuId.BOARD_MENU_DAMAGE_INPUT].open_with_input(pos, "damage")

    def open_board_recover_input(self):
        """Open the recover input submenu."""
        menu_rect = self._menus[MenuId.BOARD_MENU].get_menu_rect()
        pos = (menu_rect.right + 5, menu_rect.top) if menu_rect else (0, 0)
        self._menus[MenuId.BOARD_MENU_RECOVER_INPUT].open_with_input(pos, "reset_damage")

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