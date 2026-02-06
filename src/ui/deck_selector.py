import json
import os
import sys
from typing import Optional

# Fix tkinter in venv on Windows - set TCL/TK paths before import
if sys.platform == 'win32':
    python_dir = os.path.dirname(sys.base_prefix)
    if 'AppData' in sys.base_prefix:  # User install
        python_dir = sys.base_prefix
    tcl_path = os.path.join(python_dir, 'tcl', 'tcl8.6')
    tk_path = os.path.join(python_dir, 'tcl', 'tk8.6')
    if os.path.exists(tcl_path):
        os.environ['TCL_LIBRARY'] = tcl_path
        os.environ['TK_LIBRARY'] = tk_path

import tkinter as tk
from tkinter import filedialog

import pygame

from definitions import ROOT_DIR
from src.backend.deck import DeckBuild
from src.ui.display_util import render_text_fit


class DeckSelector:
    """Deck selection UI for choosing decks before starting a game."""

    WINDOW_WIDTH = 1920
    WINDOW_HEIGHT = 1080

    # Layout
    PANEL_WIDTH = 600
    PANEL_HEIGHT = 600
    PANEL_SPACING = 100
    LIST_ITEM_HEIGHT = 50
    VISIBLE_ITEMS = 8

    def __init__(self, lang: str):
        self.lang = lang
        self._load_locale()

        # Selected decks
        self.player_deck: Optional[DeckBuild] = None
        self.player_deck_name: str = ""
        self.opponent_deck: Optional[DeckBuild] = None
        self.opponent_deck_name: str = ""

        # Deck list from directory
        self._deck_files: list[str] = []
        self._scan_deck_directory()

        # Scroll state for each panel
        self._player_scroll = 0
        self._opponent_scroll = 0

        # UI rects
        self._player_panel_rect: Optional[pygame.Rect] = None
        self._opponent_panel_rect: Optional[pygame.Rect] = None
        self._player_list_rects: list[tuple[pygame.Rect, str]] = []
        self._opponent_list_rects: list[tuple[pygame.Rect, str]] = []
        self._player_browse_rect: Optional[pygame.Rect] = None
        self._opponent_browse_rect: Optional[pygame.Rect] = None
        self._back_rect: Optional[pygame.Rect] = None
        self._start_rect: Optional[pygame.Rect] = None

        # Fonts
        self._font_name = "Meiryo"
        self._font = pygame.font.SysFont(self._font_name, 40)
        self._small_font = pygame.font.SysFont(self._font_name, 28)
        self._list_font = pygame.font.SysFont(self._font_name, 24)

    def _load_locale(self):
        """Load locale file based on language."""
        locale_path = os.path.join(ROOT_DIR, "src", "ui", f"{self.lang.lower()}_locale.json")
        with open(locale_path, 'r', encoding='utf-8') as f:
            self._locale: dict[str, str] = json.load(f)

    def _t(self, key: str, **kwargs) -> str:
        """Get localized text with optional format arguments."""
        text = self._locale.get(key, key)
        if kwargs:
            text = text.format(**kwargs)
        return text

    def _scan_deck_directory(self):
        """Scan data/decks/ for available deck files."""
        deck_dir = os.path.join(ROOT_DIR, "data", "decks")
        if not os.path.exists(deck_dir):
            os.makedirs(deck_dir, exist_ok=True)
            self._deck_files = []
            return

        self._deck_files = sorted([
            f for f in os.listdir(deck_dir)
            if f.endswith(".json")
        ])

    @staticmethod
    def _browse_deck() -> tuple[Optional[DeckBuild], str]:
        """Open file dialog and load a deck. Returns (deck, filename)."""
        root = tk.Tk()
        root.withdraw()

        default_dir = os.path.join(ROOT_DIR, "data", "decks")
        os.makedirs(default_dir, exist_ok=True)

        filepath = filedialog.askopenfilename(
            initialdir=default_dir,
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )

        root.destroy()

        if filepath:
            try:
                deck = DeckBuild.load(filepath)
                filename = os.path.basename(filepath)
                return deck, filename
            except Exception:
                return None, ""
        return None, ""

    @staticmethod
    def _load_deck_from_list(filename: str) -> tuple[Optional[DeckBuild], str]:
        """Load a deck from the deck directory."""
        filepath = os.path.join(ROOT_DIR, "data", "decks", filename)
        try:
            deck = DeckBuild.load(filepath)
            return deck, filename
        except Exception:
            return None, ""

    def can_start(self) -> bool:
        """Check if both decks are selected and valid."""
        if not self.player_deck or not self.opponent_deck:
            return False
        return self.player_deck.is_valid()[0] and self.opponent_deck.is_valid()[0]

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        """Handle events. Returns 'back', 'start', or None."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            x, y = event.pos

            # Check back button
            if self._back_rect and self._back_rect.collidepoint(x, y):
                return "back"

            # Check start button
            if self._start_rect and self._start_rect.collidepoint(x, y):
                if self.can_start():
                    return "start"

            # Check player browse button
            if self._player_browse_rect and self._player_browse_rect.collidepoint(x, y):
                deck, name = self._browse_deck()
                if deck:
                    self.player_deck = deck
                    self.player_deck_name = name

            # Check opponent browse button
            if self._opponent_browse_rect and self._opponent_browse_rect.collidepoint(x, y):
                deck, name = self._browse_deck()
                if deck:
                    self.opponent_deck = deck
                    self.opponent_deck_name = name

            # Check player deck list
            for rect, filename in self._player_list_rects:
                if rect.collidepoint(x, y):
                    deck, name = self._load_deck_from_list(filename)
                    if deck:
                        self.player_deck = deck
                        self.player_deck_name = name

            # Check opponent deck list
            for rect, filename in self._opponent_list_rects:
                if rect.collidepoint(x, y):
                    deck, name = self._load_deck_from_list(filename)
                    if deck:
                        self.opponent_deck = deck
                        self.opponent_deck_name = name

        # Handle scroll wheel
        elif event.type == pygame.MOUSEWHEEL:
            x, y = pygame.mouse.get_pos()
            max_scroll = max(0, len(self._deck_files) - self.VISIBLE_ITEMS)

            if self._player_panel_rect and self._player_panel_rect.collidepoint(x, y):
                self._player_scroll = max(0, min(max_scroll, self._player_scroll - event.y))

            if self._opponent_panel_rect and self._opponent_panel_rect.collidepoint(x, y):
                self._opponent_scroll = max(0, min(max_scroll, self._opponent_scroll - event.y))

        return None

    def draw(self, screen: pygame.Surface):
        """Draw the deck selection screen."""
        # Background
        screen.fill((30, 30, 40))

        # Title
        title = render_text_fit(self._t("deck_select_title"), 600, self._font_name, 48, (255, 255, 255))
        title_rect = title.get_rect(centerx=self.WINDOW_WIDTH // 2, y=40)
        screen.blit(title, title_rect)

        # Calculate panel positions
        total_width = 2 * self.PANEL_WIDTH + self.PANEL_SPACING
        start_x = (self.WINDOW_WIDTH - total_width) // 2
        panel_y = 120

        # Draw player panel
        player_x = start_x
        self._draw_deck_panel(
            screen, player_x, panel_y,
            self._t("deck_select_player"),
            self.player_deck_name,
            self.player_deck.lang if self.player_deck else "",
            self._player_scroll,
            is_player=True
        )

        # Draw opponent panel
        opponent_x = start_x + self.PANEL_WIDTH + self.PANEL_SPACING
        self._draw_deck_panel(
            screen, opponent_x, panel_y,
            self._t("deck_select_opponent"),
            self.opponent_deck_name,
            self.opponent_deck.lang if self.opponent_deck else "",
            self._opponent_scroll,
            is_player=False
        )

        # Draw bottom buttons
        self._draw_bottom_buttons(screen)

    def _draw_deck_panel(self, screen: pygame.Surface, x: int, y: int,
                          title: str, selected_name: str, selected_lang: str, scroll: int, is_player: bool):
        """Draw a deck selection panel."""
        # Panel background
        panel_rect = pygame.Rect(x, y, self.PANEL_WIDTH, self.PANEL_HEIGHT)
        pygame.draw.rect(screen, (50, 50, 60), panel_rect)
        pygame.draw.rect(screen, (100, 100, 120), panel_rect, 2)

        # Store panel rect for scroll detection
        if is_player:
            self._player_panel_rect = panel_rect
        else:
            self._opponent_panel_rect = panel_rect

        # Title
        title_surface = render_text_fit(title, self.PANEL_WIDTH - 20, self._font_name, 36, (255, 255, 255))
        title_rect = title_surface.get_rect(centerx=x + self.PANEL_WIDTH // 2, y=y + 15)
        screen.blit(title_surface, title_rect)

        # Selected deck indicator
        selected_y = y + 60
        if selected_name:
            # Show name with language tag
            display_text = selected_name
            if selected_lang:
                display_text = f"{selected_name} [{selected_lang.upper()}]"
            selected_text = render_text_fit(display_text, self.PANEL_WIDTH - 40, self._font_name, 28, (100, 255, 100))
        else:
            selected_text = render_text_fit(self._t("deck_select_none"), self.PANEL_WIDTH - 40, self._font_name, 28, (150, 150, 150))
        selected_rect = selected_text.get_rect(centerx=x + self.PANEL_WIDTH // 2, y=selected_y)
        screen.blit(selected_text, selected_rect)

        # Deck list
        list_y = y + 110
        list_height = self.LIST_ITEM_HEIGHT * self.VISIBLE_ITEMS
        list_rect = pygame.Rect(x + 20, list_y, self.PANEL_WIDTH - 40, list_height)
        pygame.draw.rect(screen, (40, 40, 50), list_rect)
        pygame.draw.rect(screen, (80, 80, 90), list_rect, 1)

        # Clear old rects
        if is_player:
            self._player_list_rects = []
        else:
            self._opponent_list_rects = []

        # Draw visible deck files
        visible_files = self._deck_files[scroll:scroll + self.VISIBLE_ITEMS]
        for i, filename in enumerate(visible_files):
            item_y = list_y + i * self.LIST_ITEM_HEIGHT
            item_rect = pygame.Rect(x + 20, item_y, self.PANEL_WIDTH - 40, self.LIST_ITEM_HEIGHT)

            # Highlight if selected
            is_selected = (filename == selected_name)
            if is_selected:
                pygame.draw.rect(screen, (70, 100, 70), item_rect)

            # Hover effect
            mouse_pos = pygame.mouse.get_pos()
            if item_rect.collidepoint(mouse_pos) and not is_selected:
                pygame.draw.rect(screen, (60, 60, 70), item_rect)

            # Draw filename (without .json)
            display_name = filename[:-5] if filename.endswith(".json") else filename
            name_surface = render_text_fit(display_name, self.PANEL_WIDTH - 60, self._font_name, 22, (255, 255, 255))
            name_rect = name_surface.get_rect(midleft=(x + 30, item_y + self.LIST_ITEM_HEIGHT // 2))
            screen.blit(name_surface, name_rect)

            # Store rect for click detection
            if is_player:
                self._player_list_rects.append((item_rect, filename))
            else:
                self._opponent_list_rects.append((item_rect, filename))

        # Scrollbar if needed
        if len(self._deck_files) > self.VISIBLE_ITEMS:
            scrollbar_x = x + self.PANEL_WIDTH - 30
            scrollbar_height = list_height
            scrollbar_rect = pygame.Rect(scrollbar_x, list_y, 8, scrollbar_height)
            pygame.draw.rect(screen, (60, 60, 70), scrollbar_rect)

            # Scrollbar thumb
            max_scroll = len(self._deck_files) - self.VISIBLE_ITEMS
            thumb_height = max(30, scrollbar_height * self.VISIBLE_ITEMS // len(self._deck_files))
            thumb_y = list_y + (scrollbar_height - thumb_height) * scroll // max_scroll if max_scroll > 0 else list_y
            thumb_rect = pygame.Rect(scrollbar_x, thumb_y, 8, thumb_height)
            pygame.draw.rect(screen, (120, 120, 130), thumb_rect)

        # Browse button
        browse_y = list_y + list_height + 20
        browse_rect = pygame.Rect(x + self.PANEL_WIDTH // 2 - 80, browse_y, 160, 45)
        pygame.draw.rect(screen, (70, 70, 80), browse_rect)
        pygame.draw.rect(screen, (120, 120, 140), browse_rect, 2)

        browse_text = render_text_fit(self._t("deck_select_browse"), 140, self._font_name, 26, (255, 255, 255))
        browse_text_rect = browse_text.get_rect(center=browse_rect.center)
        screen.blit(browse_text, browse_text_rect)

        if is_player:
            self._player_browse_rect = browse_rect
        else:
            self._opponent_browse_rect = browse_rect

    def _draw_bottom_buttons(self, screen: pygame.Surface):
        """Draw the Back and Start buttons."""
        button_y = self.WINDOW_HEIGHT - 100
        button_width = 200
        button_height = 60
        button_spacing = 100

        # Back button
        back_x = self.WINDOW_WIDTH // 2 - button_width - button_spacing // 2
        self._back_rect = pygame.Rect(back_x, button_y, button_width, button_height)
        pygame.draw.rect(screen, (80, 60, 60), self._back_rect)
        pygame.draw.rect(screen, (140, 100, 100), self._back_rect, 2)

        back_text = render_text_fit(self._t("deck_back"), button_width - 20, self._font_name, 32, (255, 255, 255))
        back_text_rect = back_text.get_rect(center=self._back_rect.center)
        screen.blit(back_text, back_text_rect)

        # Start button
        start_x = self.WINDOW_WIDTH // 2 + button_spacing // 2
        self._start_rect = pygame.Rect(start_x, button_y, button_width, button_height)

        # Disable style if can't start
        if self.can_start():
            bg_color = (60, 100, 60)
            border_color = (100, 180, 100)
            text_color = (255, 255, 255)
        else:
            bg_color = (50, 50, 50)
            border_color = (80, 80, 80)
            text_color = (120, 120, 120)

        pygame.draw.rect(screen, bg_color, self._start_rect)
        pygame.draw.rect(screen, border_color, self._start_rect, 2)

        start_text = render_text_fit(self._t("deck_select_start"), button_width - 20, self._font_name, 32, text_color)
        start_text_rect = start_text.get_rect(center=self._start_rect.center)
        screen.blit(start_text, start_text_rect)
