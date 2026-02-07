"""Unified context menu system for all menus in the game."""

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Callable, Optional, Any
import pygame

from src.backend.board import PlayerZone
from src.backend.cards import Card, Deck
from src.ui.display_util import render_text_fit


class MenuId(Enum):
    """Identifies each menu instance in the menu system."""
    DECK_DROPDOWN = auto()
    DECK_DROPDOWN_DRAW_INPUT = auto()
    DECK_DROPDOWN_PEEK_INPUT = auto()
    PEEK_DECK_CONTEXT_MENU = auto()
    HAND_MENU = auto()
    BOARD_MENU = auto()
    STACK_MENU = auto()
    BOARD_MENU_DAMAGE_INPUT = auto()
    CHEER_MENU = auto()
    CHEER_MENU_INPUT = auto()
    SUPPORT_MENU = auto()
    SUPPORT_SUBMENU = auto()
    HOLO_POWER_MENU = auto()
    ARCHIVE_MENU = auto()
    ARCHIVE_SUBMENU = auto()
    LIFE_MENU = auto()


@dataclass
class MenuButton:
    """Represents a single button in a context menu."""
    key: str                           # Unique identifier
    label_key: str                     # Locale key for button text
    bg_color: tuple[int, int, int]     # Button background color
    border_color: tuple[int, int, int] # Button border color
    visible: bool = True               # Whether button is shown


@dataclass
class MenuConfig:
    """Configuration for a context menu."""
    width: int = 140
    row_height: int = 36
    padding: int = 5
    font_name: str = "Meiryo"
    font_size: int = 22
    bg_color: tuple[int, int, int] = (50, 50, 60)
    border_color: tuple[int, int, int] = (90, 90, 100)


@dataclass
class ContextData:
    """Context data that may be needed for context menu."""
    card: Optional[Card] = None
    cards: Deck = field(default_factory=Deck)
    slot_name: Optional[str] = None
    zone: Optional[PlayerZone] = None
    back_index: Optional[int] = None
    is_opponent: Optional[bool] = None
    # below are for DynamicListMenu
    action: Optional[str] = None
    item_bg_color: Optional[tuple[int, int, int]] = None
    item_border_color: Optional[tuple[int, int, int]] = None


class ContextMenu:
    """
    Unified context menu system for all menus in the game.

    Usage:
        menu = ContextMenu(MenuConfig(), locale_func)
        menu.open((x, y), [MenuButton(...), ...], context={"card": card})
        # In draw loop:
        menu.draw(screen)
        # In click handler:
        result = menu.handle_click(pos)
        if result == "button_key":
            # handle action
    """

    def __init__(self, config: MenuConfig, locale_func: Callable[[str], str]):
        self.config = config
        self._t = locale_func
        self._open = False
        self._pos: tuple[int, int] = (0, 0)
        self._buttons: list[MenuButton] = []
        self._button_rects: dict[str, pygame.Rect] = {}
        self.context: Optional[ContextData] = None

        # For menus with text input (e.g. deck dropdown, holo power)
        self._has_input = False
        self._input_active = False
        self._input_text = ""
        self._input_rect: Optional[pygame.Rect] = None
        self._input_label_key: str = ""
        self._confirm_rect: Optional[pygame.Rect] = None

        # For menus with submenus (e.g. support menu)
        self._submenu: Optional['ContextMenu'] = None

    def open(self, pos: tuple[int, int], buttons: list[MenuButton],
             context: ContextData = None):
        """Open the menu at the given position with specified buttons."""
        self._open = True
        self._pos = pos
        self._buttons = [b for b in buttons if b.visible]
        self.context = context
        self._button_rects.clear()
        self._input_active = False
        self._input_text = ""

    def open_with_input(self, pos: tuple[int, int], label_key: str,
                        context: ContextData = None):
        """Open a menu with just a text input field and OK button."""
        self._open = True
        self._pos = pos
        self._has_input = True
        self._input_label_key = label_key
        self.context = context
        self._buttons = []
        self._button_rects.clear()
        self._input_active = False
        self._input_text = ""

    def close(self):
        """Close the menu and any submenu."""
        self._open = False
        self._buttons = []
        self.context = None
        self._button_rects.clear()
        self._has_input = False
        self._input_active = False
        self._input_text = ""
        self._input_rect = None
        self._confirm_rect = None
        if self._submenu:
            self._submenu.close()
        pygame.key.stop_text_input()

    def is_open(self) -> bool:
        return self._open

    @property
    def input_active(self) -> bool:
        return self._input_active

    @property
    def input_text(self) -> str:
        return self._input_text

    def set_input_text(self, text: str):
        self._input_text = text

    def append_input_char(self, char: str):
        self._input_text += char

    def backspace_input(self):
        self._input_text = self._input_text[:-1]

    def set_submenu(self, submenu: 'ContextMenu'):
        """Set a submenu that can be opened from this menu."""
        self._submenu = submenu

    def get_submenu(self) -> Optional['ContextMenu']:
        return self._submenu

    def draw(self, screen: pygame.Surface):
        """Draw the menu and any submenus."""
        if not self._open:
            return

        if self._has_input:
            self._draw_input_menu(screen)
        else:
            self._draw_button_menu(screen)

        # Draw submenu if open
        if self._submenu and self._submenu.is_open():
            self._submenu.draw(screen)

    def _draw_button_menu(self, screen: pygame.Surface):
        """Draw a menu with buttons."""
        x, y = self._pos
        c = self.config

        # Calculate height based on visible buttons
        num_buttons = len(self._buttons)
        if num_buttons == 0:
            return

        height = c.row_height * num_buttons + c.padding * (num_buttons + 1)

        # Clamp position so menu stays on screen
        screen_w, screen_h = screen.get_size()
        if x + c.width > screen_w:
            x = screen_w - c.width
        if y + height > screen_h:
            y = screen_h - height
        if x < 0:
            x = 0
        if y < 0:
            y = 0
        self._pos = (x, y)

        # Draw background
        menu_rect = pygame.Rect(x, y, c.width, height)
        pygame.draw.rect(screen, c.bg_color, menu_rect)
        pygame.draw.rect(screen, c.border_color, menu_rect, 2)

        # Draw buttons
        self._button_rects.clear()
        for i, button in enumerate(self._buttons):
            row_y = y + c.padding + i * (c.row_height + c.padding)
            btn_rect = pygame.Rect(x + c.padding, row_y,
                                   c.width - c.padding * 2, c.row_height)
            self._button_rects[button.key] = btn_rect

            # Draw button background and border
            pygame.draw.rect(screen, button.bg_color, btn_rect)
            pygame.draw.rect(screen, button.border_color, btn_rect, 1)

            # Draw text
            text = render_text_fit(self._t(button.label_key),
                                   c.width - c.padding * 4,
                                   c.font_name, c.font_size, (255, 255, 255))
            text_rect = text.get_rect(center=btn_rect.center)
            screen.blit(text, text_rect)

    def _draw_input_menu(self, screen: pygame.Surface):
        """Draw a menu with text input field."""
        x, y = self._pos
        c = self.config
        width = 200  # Wider for input menus
        row_height = c.row_height
        padding = c.padding

        # Single row layout: Label | Input | OK
        height = row_height + padding * 2

        # Draw background
        menu_rect = pygame.Rect(x, y, width, height)
        pygame.draw.rect(screen, c.bg_color, menu_rect)
        pygame.draw.rect(screen, c.border_color, menu_rect, 2)

        row_y = y + padding
        label_width = 85
        input_width = 50
        button_width = 40

        # Label
        label_text = render_text_fit(self._t(self._input_label_key),
                                     label_width, c.font_name, 20, (200, 200, 200))
        screen.blit(label_text, (x + padding + 2, row_y + (row_height - label_text.get_height()) // 2))

        # Input field
        input_x = x + padding + label_width + 5
        self._input_rect = pygame.Rect(input_x, row_y + 2, input_width, row_height - 4)
        input_bg = (90, 90, 100) if self._input_active else (60, 60, 70)
        border = (150, 150, 200) if self._input_active else (80, 80, 90)
        pygame.draw.rect(screen, input_bg, self._input_rect)
        pygame.draw.rect(screen, border, self._input_rect, 2)

        # Input text
        if self._input_text:
            input_surf = render_text_fit(self._input_text, input_width - 8,
                                         c.font_name, 20, (255, 255, 255))
            input_text_rect = input_surf.get_rect(center=self._input_rect.center)
            screen.blit(input_surf, input_text_rect)

        # OK button
        ok_x = input_x + input_width + 5
        self._confirm_rect = pygame.Rect(ok_x, row_y + 2, button_width, row_height - 4)
        pygame.draw.rect(screen, (70, 100, 70), self._confirm_rect)
        pygame.draw.rect(screen, (100, 130, 100), self._confirm_rect, 1)
        ok_text = render_text_fit(self._t("draw_confirm"), button_width - 6,
                                  c.font_name, 18, (255, 255, 255))
        ok_rect = ok_text.get_rect(center=self._confirm_rect.center)
        screen.blit(ok_text, ok_rect)

    def handle_click(self, pos: tuple[int, int]) -> Optional[str]:
        """
        Handle click event.

        Returns:
            - Button key if a button was clicked
            - "input_activate" if input field was clicked
            - "input_confirm" if OK button was clicked (check input_text for value)
            - "submenu:<key>" if submenu item was clicked
            - "outside" if clicked outside menu
            - None if menu is not open
        """
        if not self._open:
            return None

        x, y = pos

        # Check submenu first (it's on top)
        if self._submenu and self._submenu.is_open():
            result = self._submenu.handle_click(pos)
            if result and result != "outside":
                return f"submenu:{result}"
            elif result == "outside":
                # Close submenu but not main menu
                self._submenu.close()
                return None

        # Handle input menu
        if self._has_input:
            if self._input_rect and self._input_rect.collidepoint(x, y):
                self._input_active = True
                pygame.key.start_text_input()
                pygame.key.set_text_input_rect(self._input_rect)
                return "input_activate"
            if self._confirm_rect and self._confirm_rect.collidepoint(x, y):
                return "input_confirm"
            return "outside"

        # Check buttons
        for key, rect in self._button_rects.items():
            if rect.collidepoint(x, y):
                return key

        # Click outside closes menu
        return "outside"

    def get_menu_rect(self) -> Optional[pygame.Rect]:
        """Get the bounding rectangle of the menu for positioning submenus."""
        if not self._open:
            return None
        x, y = self._pos
        c = self.config

        if self._has_input:
            return pygame.Rect(x, y, 200, c.row_height + c.padding * 2)

        num_buttons = len(self._buttons)
        if num_buttons == 0:
            return None
        height = c.row_height * num_buttons + c.padding * (num_buttons + 1)
        return pygame.Rect(x, y, c.width, height)


class DynamicListMenu(ContextMenu):
    """
    A context menu that displays a dynamic list of items.
    Used for stack menu, support submenu (card lists).
    """

    def __init__(self, config: MenuConfig, locale_func: Callable[[str], str],
                 display_func: Callable[[Any], str] = None):
        """
        Args:
            config: Menu configuration
            locale_func: Locale translation function
            display_func: Function to convert item to display string (optional)
        """
        super().__init__(config, locale_func)
        self._items: list[Any] = []
        self._item_rects: list[pygame.Rect] = []
        self._display_func = display_func or str

    def open_with_items(self, pos: tuple[int, int], items: list[Any],
                        context: ContextData | None = None):
        """Open menu with a list of items."""
        self._open = True
        self._pos = pos
        self._items = list(items)
        self.context = context
        self._item_rects = []

    def close(self):
        super().close()
        self._items = []
        self._item_rects = []

    def get_items(self) -> list[Any]:
        return self._items

    def draw(self, screen: pygame.Surface):
        """Draw the list menu."""
        if not self._open or not self._items:
            return

        x, y = self._pos
        c = self.config

        num_items = len(self._items)
        row_height = 32  # Slightly smaller for list items
        height = row_height * num_items + c.padding * (num_items + 1)

        # Draw background
        menu_rect = pygame.Rect(x, y, c.width, height)
        pygame.draw.rect(screen, c.bg_color, menu_rect)
        pygame.draw.rect(screen, c.border_color, menu_rect, 2)

        # Draw items
        self._item_rects = []
        for i, item in enumerate(self._items):
            row_y = y + c.padding + i * (row_height + c.padding)
            item_rect = pygame.Rect(x + c.padding, row_y,
                                    c.width - c.padding * 2, row_height)
            self._item_rects.append(item_rect)

            # Draw item background
            bg_color = self.context.item_bg_color if self.context else (70, 70, 90)
            border_color = self.context.item_border_color if self.context else (100, 100, 120)
            pygame.draw.rect(screen, bg_color, item_rect)
            pygame.draw.rect(screen, border_color, item_rect, 1)

            # Draw text
            display_text = self._display_func(item)
            text = render_text_fit(display_text, c.width - c.padding * 4,
                                   c.font_name, 18, (255, 255, 255))
            text_rect = text.get_rect(center=item_rect.center)
            screen.blit(text, text_rect)

    def handle_click(self, pos: tuple[int, int]) -> Optional[str]:
        """
        Handle click event.

        Returns:
            - "item:N" where N is the index of clicked item
            - "outside" if clicked outside
            - None if not open
        """
        if not self._open:
            return None

        x, y = pos

        for i, rect in enumerate(self._item_rects):
            if rect.collidepoint(x, y):
                return f"item:{i}"

        return "outside"

    def get_clicked_item(self, result: str) -> Optional[Any]:
        """Get the item that was clicked based on handle_click result."""
        if result and result.startswith("item:"):
            try:
                index = int(result.split(":")[1])
                if 0 <= index < len(self._items):
                    return self._items[index]
            except (ValueError, IndexError):
                pass
        return None
