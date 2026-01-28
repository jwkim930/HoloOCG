import json
import os
import sys
from typing import Literal, Optional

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
from src.backend.cards import Card
from src.backend.deck import DeckBuild, DeckEntry
from src.ui.card_info_panel import CardInfoPanel
from src.ui.display_util import render_text_fit


FilterType = Literal["all", "oshi", "holomem", "support", "cheer"]
DeckPanelTab = Literal["main", "cheer"]


class DeckBuilder:
    """Deck builder UI for creating and editing decks."""

    # Layout constants
    WINDOW_WIDTH = 1920
    WINDOW_HEIGHT = 1080
    DECK_PANEL_WIDTH = 1000
    FILTER_BAR_HEIGHT = 60
    BOTTOM_BAR_HEIGHT = 60
    CARD_WIDTH = 130
    CARD_HEIGHT = 182

    # Grid layout for card browser
    GRID_COLS = 6
    GRID_ROWS = 4
    CARDS_PER_PAGE = GRID_COLS * GRID_ROWS
    GRID_PADDING = 20
    CARD_SPACING = 15

    # Deck panel layout
    DECK_PANEL_CARD_WIDTH = 180
    DECK_PANEL_CARD_HEIGHT = 252
    DECK_PANEL_COLS = 5
    DECK_PANEL_ROWS = 2
    DECK_PANEL_CARDS_PER_PAGE = DECK_PANEL_COLS * DECK_PANEL_ROWS

    # Color constants
    COLOR_RGB_MAP = {
        "white": (180, 180, 180),
        "green": (0, 140, 0),
        "red": (180, 0, 0),
        "blue": (0, 60, 180),
        "purple": (120, 0, 160),
        "yellow": (180, 160, 0),
        "neutral": (80, 80, 80),
    }

    def __init__(self, screen: pygame.Surface, lang: str):
        self.screen = screen
        self.lang = lang
        self._load_locale()

        # Deck state
        self.deck = DeckBuild()

        # Card catalog
        self.all_cards: list[Card] = []
        self._load_all_cards()

        # Filter and pagination state
        self.current_filter: FilterType = "all"
        self.filtered_cards: list[Card] = []
        self.current_page = 0
        self._apply_filter()

        # UI state
        self._filter_buttons: dict[FilterType, pygame.Rect] = {}
        self._card_rects: list[tuple[pygame.Rect, Card]] = []
        self._nav_buttons: dict[str, pygame.Rect] = {}
        self._deck_card_rects: list[tuple[pygame.Rect, str, str]] = []  # (rect, card_id, section)

        # Deck panel state
        self._deck_panel_tab: DeckPanelTab = "main"
        self._deck_panel_page = 0
        self._deck_tab_buttons: dict[DeckPanelTab, pygame.Rect] = {}
        self._deck_panel_nav_buttons: dict[str, pygame.Rect] = {}
        self._oshi_rect: Optional[pygame.Rect] = None

        # Info panel
        self._info_panel = CardInfoPanel(lang, self.WINDOW_WIDTH, self.WINDOW_HEIGHT)

        # Cached images
        self._card_back: Optional[pygame.Surface] = None
        self._cheer_back: Optional[pygame.Surface] = None
        self._card_image_cache: dict[str, pygame.Surface] = {}

        # Fonts
        self._font_name = "Meiryo"
        self._font_size = 32
        self._small_font_size = 24
        self._tiny_font_size = 18
        self._font = pygame.font.SysFont(self._font_name, self._font_size)
        self._small_font = pygame.font.SysFont(self._font_name, self._small_font_size)
        self._tiny_font = pygame.font.SysFont(self._font_name, self._tiny_font_size)

        self._load_assets()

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

    def _load_assets(self):
        """Load card back images."""
        card_back_path = os.path.join(ROOT_DIR, "data", "other_images", "card_back.png")
        cheer_back_path = os.path.join(ROOT_DIR, "data", "other_images", "cheer_back.png")
        self._card_back = pygame.image.load(card_back_path).convert_alpha()
        self._cheer_back = pygame.image.load(cheer_back_path).convert_alpha()

    def _load_all_cards(self):
        """Load all cards from data/cards/ subdirectories."""
        cards_root = os.path.join(ROOT_DIR, "data", "cards")
        subdirs = ["oshi", "cheer", "debut", "1st", "2nd", "spot", "support"]

        for subdir in subdirs:
            subdir_path = os.path.join(cards_root, subdir)
            if not os.path.isdir(subdir_path):
                continue

            for filename in os.listdir(subdir_path):
                if filename.endswith(".json"):
                    card_id = filename[:-5]  # remove .json
                    try:
                        # Load with default rarity/cardset for browsing
                        with open(os.path.join(subdir_path, filename), 'r', encoding='utf-8') as f:
                            data = json.load(f)
                        # Get first available rarity/cardset
                        lang_data = data.get(self.lang.lower(), data.get("en", {}))
                        rarities = lang_data.get("rarities", [""])
                        cardsets = lang_data.get("cardset", [""])
                        rarity = rarities[0] if rarities else ""
                        cardset = cardsets[0] if cardsets else ""
                        card = Card(card_id, rarity, cardset)
                        self.all_cards.append(card)
                    except (ValueError, json.JSONDecodeError):
                        continue

    def _apply_filter(self):
        """Filter cards based on current filter."""
        if self.current_filter == "all":
            self.filtered_cards = self.all_cards[:]
        elif self.current_filter == "oshi":
            self.filtered_cards = [c for c in self.all_cards if c.card_type == "oshi"]
        elif self.current_filter == "holomem":
            self.filtered_cards = [c for c in self.all_cards if c.card_type == "holomem"]
        elif self.current_filter == "support":
            self.filtered_cards = [c for c in self.all_cards if c.card_type == "support"]
        elif self.current_filter == "cheer":
            self.filtered_cards = [c for c in self.all_cards if c.card_type == "cheer"]

        # Reset to first page when filter changes
        self.current_page = 0

    def _get_page_cards(self) -> list[Card]:
        """Get cards for current page."""
        start = self.current_page * self.CARDS_PER_PAGE
        end = start + self.CARDS_PER_PAGE
        return self.filtered_cards[start:end]

    def _get_total_pages(self) -> int:
        """Get total number of pages."""
        if not self.filtered_cards:
            return 1
        return (len(self.filtered_cards) + self.CARDS_PER_PAGE - 1) // self.CARDS_PER_PAGE

    def _get_card_image(self, card: Card, width: int, height: int) -> Optional[pygame.Surface]:
        """Load and cache a scaled card image."""
        card_id = card.data.get("id", "")
        cache_key = f"{card_id}_{card.rarity}_{card.cardset}_{width}_{height}"

        if cache_key in self._card_image_cache:
            return self._card_image_cache[cache_key]

        # Try to get image path
        langs_to_try = [self.lang.lower(), "en" if self.lang.upper() == "JP" else "jp"]
        for lang in langs_to_try:
            img_path = card.get_image(lang)
            if img_path and os.path.exists(img_path):
                img = pygame.image.load(img_path).convert_alpha()
                scaled = pygame.transform.scale(img, (width, height))
                self._card_image_cache[cache_key] = scaled
                return scaled

        return None

    def _get_deck_panel_entries(self) -> list[DeckEntry]:
        """Get the deck entries for the current tab."""
        if self._deck_panel_tab == "main":
            return self.deck.main
        else:
            return self.deck.cheer

    def _get_deck_panel_page_entries(self) -> list[DeckEntry]:
        """Get deck entries for current page of deck panel."""
        entries = self._get_deck_panel_entries()
        start = self._deck_panel_page * self.DECK_PANEL_CARDS_PER_PAGE
        end = start + self.DECK_PANEL_CARDS_PER_PAGE
        return entries[start:end]

    def _get_deck_panel_total_pages(self) -> int:
        """Get total pages for deck panel."""
        entries = self._get_deck_panel_entries()
        if not entries:
            return 1
        return (len(entries) + self.DECK_PANEL_CARDS_PER_PAGE - 1) // self.DECK_PANEL_CARDS_PER_PAGE

    def _draw_deck_panel(self):
        """Draw the deck panel on the left side with tabs and card images."""
        panel_rect = pygame.Rect(0, 0, self.DECK_PANEL_WIDTH, self.WINDOW_HEIGHT)
        pygame.draw.rect(self.screen, (50, 50, 60), panel_rect)
        pygame.draw.rect(self.screen, (80, 80, 90), panel_rect, 2)

        y_offset = 15
        self._deck_card_rects = []

        # Title
        title = render_text_fit(self._t("deck_builder_title"), self.DECK_PANEL_WIDTH - 40, self._font_name, self._font_size, (255, 255, 255))
        self.screen.blit(title, (20, y_offset))
        y_offset += 50

        # Oshi card display
        oshi_card_width = 220
        oshi_card_height = 308
        self._oshi_rect = pygame.Rect(20, y_offset, oshi_card_width, oshi_card_height)

        if self.deck.oshi:
            card = self._find_card_by_id(self.deck.oshi.id)
            if card:
                card_img = self._get_card_image(card, oshi_card_width, oshi_card_height)
                if card_img:
                    self.screen.blit(card_img, self._oshi_rect.topleft)
                self._deck_card_rects.append((self._oshi_rect, self.deck.oshi.id, "oshi"))
        else:
            # Draw empty slot placeholder
            pygame.draw.rect(self.screen, (40, 40, 50), self._oshi_rect)
            pygame.draw.rect(self.screen, (70, 70, 80), self._oshi_rect, 2)

        # Oshi label
        oshi_label = self._t("deck_oshi")
        oshi_count = "1/1" if self.deck.oshi else "0/1"
        oshi_text = render_text_fit(f"{oshi_label}: {oshi_count}", self.DECK_PANEL_WIDTH - 40, self._font_name, self._small_font_size, (200, 200, 200))
        self.screen.blit(oshi_text, (self._oshi_rect.right + 20, y_offset))

        y_offset += oshi_text.get_size()[1] + 5

        # Oshi name
        if self.deck.oshi:
            card = self._find_card_by_id(self.deck.oshi.id)
            if card:
                name = card.data.get(self.lang.lower(), {}).get("name", "")
                if name:
                    oshi_name_text = render_text_fit(name, self.DECK_PANEL_WIDTH - 10, self._font_name, self._font_size, (255, 255, 255))
                    self.screen.blit(oshi_name_text, (self._oshi_rect.right + 20, y_offset))

        y_offset += oshi_card_height + 5 - oshi_text.get_size()[1]

        # Tabs for Main/Cheer deck
        tab_width = (self.DECK_PANEL_WIDTH - 60) // 2
        tab_height = 35

        main_count = self.deck.main_count()
        cheer_count = self.deck.cheer_count()

        tabs: list[tuple[DeckPanelTab, str]] = [
            ("main", f"{self._t('deck_main')} ({main_count}/50)"),
            ("cheer", f"{self._t('deck_cheer')} ({cheer_count}/20)"),
        ]

        for i, (tab_type, label) in enumerate(tabs):
            tab_x = 20 + i * (tab_width + 10)
            tab_rect = pygame.Rect(tab_x, y_offset, tab_width, tab_height)
            self._deck_tab_buttons[tab_type] = tab_rect

            # Highlight selected tab
            if self._deck_panel_tab == tab_type:
                pygame.draw.rect(self.screen, (70, 70, 90), tab_rect)
                pygame.draw.rect(self.screen, (100, 100, 130), tab_rect, 2)
            else:
                pygame.draw.rect(self.screen, (55, 55, 65), tab_rect)
                pygame.draw.rect(self.screen, (80, 80, 90), tab_rect, 2)

            text = render_text_fit(label, tab_width - 10, self._font_name, self._tiny_font_size, (200, 200, 200))
            text_rect = text.get_rect(center=tab_rect.center)
            self.screen.blit(text, text_rect)

        y_offset += tab_height + 10

        # Card grid for current tab
        grid_start_y = y_offset
        grid_height = self.DECK_PANEL_ROWS * (self.DECK_PANEL_CARD_HEIGHT + 10)
        card_spacing = 8
        grid_x_start = 15

        page_entries = self._get_deck_panel_page_entries()

        if not page_entries:
            # Empty message
            empty_text = render_text_fit(self._t("deck_no_cards"), self.DECK_PANEL_WIDTH - 40, self._font_name, self._small_font_size, (100, 100, 100))
            empty_rect = empty_text.get_rect(center=(self.DECK_PANEL_WIDTH // 2, grid_start_y + grid_height // 2))
            self.screen.blit(empty_text, empty_rect)
        else:
            for i, entry in enumerate(page_entries):
                row = i // self.DECK_PANEL_COLS
                col = i % self.DECK_PANEL_COLS

                card_x = grid_x_start + col * (self.DECK_PANEL_CARD_WIDTH + card_spacing)
                card_y = grid_start_y + row * (self.DECK_PANEL_CARD_HEIGHT + card_spacing + 20)

                card_rect = pygame.Rect(card_x, card_y, self.DECK_PANEL_CARD_WIDTH, self.DECK_PANEL_CARD_HEIGHT)

                card = self._find_card_by_id(entry.id)
                if card:
                    card_img = self._get_card_image(card, self.DECK_PANEL_CARD_WIDTH, self.DECK_PANEL_CARD_HEIGHT)
                    if card_img:
                        self.screen.blit(card_img, card_rect.topleft)
                    else:
                        is_cheer = self._deck_panel_tab == "cheer"
                        back_img = self._cheer_back if is_cheer else self._card_back
                        scaled = pygame.transform.scale(back_img, (self.DECK_PANEL_CARD_WIDTH, self.DECK_PANEL_CARD_HEIGHT))
                        self.screen.blit(scaled, card_rect.topleft)

                    section = "cheer" if self._deck_panel_tab == "cheer" else "main"
                    self._deck_card_rects.append((card_rect, entry.id, section))

                    # Draw count badge
                    if entry.count > 1:
                        count_text = self._tiny_font.render(f"x{entry.count}", True, (255, 255, 255))
                        count_bg = pygame.Rect(card_x + self.DECK_PANEL_CARD_WIDTH - 28, card_y + 7, count_text.get_width(), 18)
                        pygame.draw.rect(self.screen, (0, 0, 0), count_bg)
                        self.screen.blit(count_text, (card_x + self.DECK_PANEL_CARD_WIDTH - 26, card_y + 3))

        y_offset = grid_start_y + grid_height + 30

        # Deck panel pagination
        total_pages = self._get_deck_panel_total_pages()
        if total_pages > 1:
            nav_y = y_offset
            center_x = self.DECK_PANEL_WIDTH // 2

            # Page indicator
            page_text = f"{self._deck_panel_page + 1}/{total_pages}"
            page_surface = self._small_font.render(page_text, True, (180, 180, 180))
            page_rect = page_surface.get_rect(center=(center_x, nav_y + 15))
            self.screen.blit(page_surface, page_rect)

            # Prev button
            prev_rect = pygame.Rect(center_x - 80, nav_y, 30, 30)
            pygame.draw.rect(self.screen, (60, 60, 70), prev_rect)
            pygame.draw.rect(self.screen, (90, 90, 100), prev_rect, 2)
            prev_text = self._small_font.render("<", True, (255, 255, 255))
            prev_text_rect = prev_text.get_rect(center=prev_rect.center)
            self.screen.blit(prev_text, prev_text_rect)
            self._deck_panel_nav_buttons["deck_prev"] = prev_rect

            # Next button
            next_rect = pygame.Rect(center_x + 50, nav_y, 30, 30)
            pygame.draw.rect(self.screen, (60, 60, 70), next_rect)
            pygame.draw.rect(self.screen, (90, 90, 100), next_rect, 2)
            next_text = self._small_font.render(">", True, (255, 255, 255))
            next_text_rect = next_text.get_rect(center=next_rect.center)
            self.screen.blit(next_text, next_text_rect)
            self._deck_panel_nav_buttons["deck_next"] = next_rect

            y_offset += 40

        # Clear button at bottom of panel
        clear_rect = pygame.Rect(20, self.WINDOW_HEIGHT - 50, self.DECK_PANEL_WIDTH - 40, 40)
        pygame.draw.rect(self.screen, (100, 50, 50), clear_rect)
        pygame.draw.rect(self.screen, (150, 80, 80), clear_rect, 2)
        clear_text = render_text_fit(self._t("deck_clear"), clear_rect.width - 10, self._font_name, self._small_font_size, (255, 255, 255))
        text_rect = clear_text.get_rect(center=clear_rect.center)
        self.screen.blit(clear_text, text_rect)
        self._nav_buttons["clear"] = clear_rect

    def _draw_filter_bar(self):
        """Draw the filter buttons bar."""
        bar_x = self.DECK_PANEL_WIDTH
        bar_rect = pygame.Rect(bar_x, 0, self.WINDOW_WIDTH - self.DECK_PANEL_WIDTH, self.FILTER_BAR_HEIGHT)
        pygame.draw.rect(self.screen, (40, 40, 50), bar_rect)

        filters: list[tuple[FilterType, str]] = [
            ("all", self._t("deck_filter_all")),
            ("oshi", self._t("type_oshi")),
            ("holomem", self._t("type_holomem")),
            ("support", self._t("type_support")),
            ("cheer", self._t("type_cheer")),
        ]

        button_width = 150
        button_height = 40
        button_spacing = 10
        start_x = bar_x + 20

        for i, (filter_type, label) in enumerate(filters):
            button_x = start_x + i * (button_width + button_spacing)
            button_rect = pygame.Rect(button_x, 10, button_width, button_height)
            self._filter_buttons[filter_type] = button_rect

            # Highlight selected filter
            if self.current_filter == filter_type:
                pygame.draw.rect(self.screen, (80, 80, 100), button_rect)
                pygame.draw.rect(self.screen, (120, 120, 150), button_rect, 2)
            else:
                pygame.draw.rect(self.screen, (60, 60, 70), button_rect)
                pygame.draw.rect(self.screen, (90, 90, 100), button_rect, 2)

            text = render_text_fit(label, button_width - 10, self._font_name, self._small_font_size, (255, 255, 255))
            text_rect = text.get_rect(center=button_rect.center)
            self.screen.blit(text, text_rect)

    def _draw_card_grid(self):
        """Draw the card grid with current page of cards."""
        grid_x = self.DECK_PANEL_WIDTH + self.GRID_PADDING
        grid_y = self.FILTER_BAR_HEIGHT + self.GRID_PADDING
        grid_width = self.WINDOW_WIDTH - self.DECK_PANEL_WIDTH - 2 * self.GRID_PADDING
        grid_height = self.WINDOW_HEIGHT - self.FILTER_BAR_HEIGHT - self.BOTTOM_BAR_HEIGHT - 2 * self.GRID_PADDING

        # Background
        grid_rect = pygame.Rect(self.DECK_PANEL_WIDTH, self.FILTER_BAR_HEIGHT,
                                self.WINDOW_WIDTH - self.DECK_PANEL_WIDTH,
                                self.WINDOW_HEIGHT - self.FILTER_BAR_HEIGHT - self.BOTTOM_BAR_HEIGHT)
        pygame.draw.rect(self.screen, (35, 35, 45), grid_rect)

        self._card_rects = []
        page_cards = self._get_page_cards()

        if not page_cards:
            # No cards message
            no_cards = render_text_fit(self._t("deck_no_cards"), grid_width, self._font_name, self._font_size, (128, 128, 128))
            text_rect = no_cards.get_rect(center=(self.DECK_PANEL_WIDTH + (self.WINDOW_WIDTH - self.DECK_PANEL_WIDTH) // 2,
                                                   self.FILTER_BAR_HEIGHT + grid_height // 2))
            self.screen.blit(no_cards, text_rect)
            return

        # Calculate card positions
        for i, card in enumerate(page_cards):
            row = i // self.GRID_COLS
            col = i % self.GRID_COLS

            card_x = grid_x + col * (self.CARD_WIDTH + self.CARD_SPACING)
            card_y = grid_y + row * (self.CARD_HEIGHT + self.CARD_SPACING + 30)  # Extra space for name

            card_rect = pygame.Rect(card_x, card_y, self.CARD_WIDTH, self.CARD_HEIGHT)
            self._card_rects.append((card_rect, card))

            # Draw card image
            card_img = self._get_card_image(card, self.CARD_WIDTH, self.CARD_HEIGHT)
            if card_img:
                self.screen.blit(card_img, (card_x, card_y))
            else:
                # Draw card back as placeholder
                is_cheer = card.card_type == "cheer"
                back_img = self._cheer_back if is_cheer else self._card_back
                scaled = pygame.transform.scale(back_img, (self.CARD_WIDTH, self.CARD_HEIGHT))
                self.screen.blit(scaled, (card_x, card_y))

            # Show count in deck
            count = self._get_deck_count(card)
            if count > 0:
                count_text = self._small_font.render(f"x{count}", True, (255, 255, 255))
                count_bg = pygame.Rect(card_x + self.CARD_WIDTH - 30, card_y + 5, count_text.get_width() + 2, count_text.get_height() - 10)
                pygame.draw.rect(self.screen, (0, 0, 0, 180), count_bg)
                self.screen.blit(count_text, (card_x + self.CARD_WIDTH - 28, card_y))

            # Draw card name below
            lang_data = card.data.get(self.lang.lower(), card.data.get("en", {}))
            name = lang_data.get("name", card.data.get("id", ""))
            name_text = render_text_fit(name, self.CARD_WIDTH, self._font_name, self._tiny_font_size, (200, 200, 200))
            self.screen.blit(name_text, (card_x, card_y + self.CARD_HEIGHT + 5))

    def _draw_bottom_bar(self):
        """Draw the bottom bar with navigation and action buttons."""
        bar_y = self.WINDOW_HEIGHT - self.BOTTOM_BAR_HEIGHT
        bar_rect = pygame.Rect(self.DECK_PANEL_WIDTH, bar_y,
                               self.WINDOW_WIDTH - self.DECK_PANEL_WIDTH, self.BOTTOM_BAR_HEIGHT)
        pygame.draw.rect(self.screen, (40, 40, 50), bar_rect)

        # Page navigation
        total_pages = self._get_total_pages()
        page_text = self._t("deck_page", page=self.current_page + 1, total=total_pages)
        page_surface = render_text_fit(page_text, 200, self._font_name, self._small_font_size, (200, 200, 200))

        center_x = self.DECK_PANEL_WIDTH + (self.WINDOW_WIDTH - self.DECK_PANEL_WIDTH) // 2
        page_rect = page_surface.get_rect(center=(center_x, bar_y + self.BOTTOM_BAR_HEIGHT // 2))
        self.screen.blit(page_surface, page_rect)

        # Prev button
        prev_rect = pygame.Rect(center_x - 150, bar_y + 10, 40, 40)
        pygame.draw.rect(self.screen, (60, 60, 70), prev_rect)
        pygame.draw.rect(self.screen, (90, 90, 100), prev_rect, 2)
        prev_text = self._font.render("<", True, (255, 255, 255))
        prev_text_rect = prev_text.get_rect(center=prev_rect.center)
        self.screen.blit(prev_text, prev_text_rect)
        self._nav_buttons["prev"] = prev_rect

        # Next button
        next_rect = pygame.Rect(center_x + 110, bar_y + 10, 40, 40)
        pygame.draw.rect(self.screen, (60, 60, 70), next_rect)
        pygame.draw.rect(self.screen, (90, 90, 100), next_rect, 2)
        next_text = self._font.render(">", True, (255, 255, 255))
        next_text_rect = next_text.get_rect(center=next_rect.center)
        self.screen.blit(next_text, next_text_rect)
        self._nav_buttons["next"] = next_rect

        # Back button (left side)
        back_rect = pygame.Rect(self.DECK_PANEL_WIDTH + 20, bar_y + 10, 100, 40)
        pygame.draw.rect(self.screen, (70, 60, 60), back_rect)
        pygame.draw.rect(self.screen, (100, 90, 90), back_rect, 2)
        back_text = render_text_fit(self._t("deck_back"), 90, self._font_name, self._small_font_size, (255, 255, 255))
        back_text_rect = back_text.get_rect(center=back_rect.center)
        self.screen.blit(back_text, back_text_rect)
        self._nav_buttons["back"] = back_rect

        # Save button (right side)
        save_rect = pygame.Rect(self.WINDOW_WIDTH - 130, bar_y + 10, 100, 40)
        pygame.draw.rect(self.screen, (60, 70, 60), save_rect)
        pygame.draw.rect(self.screen, (90, 100, 90), save_rect, 2)
        save_text = render_text_fit(self._t("deck_save"), 90, self._font_name, self._small_font_size, (255, 255, 255))
        save_text_rect = save_text.get_rect(center=save_rect.center)
        self.screen.blit(save_text, save_text_rect)
        self._nav_buttons["save"] = save_rect

        # Load button
        load_rect = pygame.Rect(self.WINDOW_WIDTH - 240, bar_y + 10, 100, 40)
        pygame.draw.rect(self.screen, (60, 60, 70), load_rect)
        pygame.draw.rect(self.screen, (90, 90, 100), load_rect, 2)
        load_text = render_text_fit(self._t("deck_load"), 90, self._font_name, self._small_font_size, (255, 255, 255))
        load_text_rect = load_text.get_rect(center=load_rect.center)
        self.screen.blit(load_text, load_text_rect)
        self._nav_buttons["load"] = load_rect

    def _find_card_by_id(self, card_id: str) -> Optional[Card]:
        """Find a card in the catalog by ID."""
        for card in self.all_cards:
            if card.data.get("id") == card_id:
                return card
        return None

    def _get_deck_count(self, card: Card) -> int:
        """Get the count of a card in the current deck."""
        card_id = card.data.get("id", "")
        card_type = card.card_type

        if card_type == "oshi":
            return 1 if self.deck.oshi and self.deck.oshi.id == card_id else 0
        elif card_type == "cheer":
            for entry in self.deck.cheer:
                if entry.id == card_id:
                    return entry.count
        else:  # holomem or support
            return self.deck.get_main_card_count(card_id)
        return 0

    def _add_card_to_deck(self, card: Card):
        """Add a card to the appropriate deck section."""
        card_id = card.data.get("id", "")
        card_type = card.card_type

        if card_type == "oshi":
            self.deck.set_oshi(card_id, card.rarity, card.cardset)
        elif card_type == "cheer":
            self.deck.add_to_cheer(card_id, card.rarity, card.cardset)
        else:  # holomem or support
            self.deck.add_to_main(card_id, card.rarity, card.cardset)

    def _remove_card_from_deck(self, card_id: str, section: str):
        """Remove a card from the deck."""
        if section == "oshi":
            self.deck.clear_oshi()
        elif section == "main":
            self.deck.remove_from_main(card_id)
        elif section == "cheer":
            self.deck.remove_from_cheer(card_id)

    def _save_deck(self):
        """Open save dialog and save deck to selected file."""
        root = tk.Tk()
        root.withdraw()

        default_dir = os.path.join(ROOT_DIR, "data", "decks")
        os.makedirs(default_dir, exist_ok=True)

        filepath = filedialog.asksaveasfilename(
            initialdir=default_dir,
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )

        root.destroy()

        if filepath:
            self.deck.save(filepath)

    def load_deck(self):
        """Open load dialog and load deck from selected file. Public for use by main game."""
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
            self.deck = DeckBuild.load(filepath)
            self._deck_panel_page = 0

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        """Handle events. Returns 'back' to exit builder."""
        if event.type == pygame.MOUSEBUTTONDOWN:
            x, y = event.pos

            # If info panel is shown, any click dismisses it
            if self._info_panel.is_visible():
                self._info_panel.hide()
                return None

            # Handle right-click to show info panel
            if event.button == 3:
                # Check if right-clicking on a card in the choose panel
                for card_rect, card in self._card_rects:
                    if card_rect.collidepoint(x, y):
                        self._info_panel.show(card)
                        return None

                # Check if right-clicking on a card in the deck panel
                for card_rect, card_id, section in self._deck_card_rects:
                    if card_rect.collidepoint(x, y):
                        card = self._find_card_by_id(card_id)
                        if card:
                            self._info_panel.show(card)
                        return None

                return None

            # Left-click handling (button == 1)
            if event.button != 1:
                return None

            # Check deck panel tab buttons
            for tab_type, rect in self._deck_tab_buttons.items():
                if rect.collidepoint(x, y):
                    if self._deck_panel_tab != tab_type:
                        self._deck_panel_tab = tab_type
                        self._deck_panel_page = 0
                    return None

            # Check deck panel navigation buttons
            for button_name, rect in self._deck_panel_nav_buttons.items():
                if rect.collidepoint(x, y):
                    if button_name == "deck_prev":
                        if self._deck_panel_page > 0:
                            self._deck_panel_page -= 1
                    elif button_name == "deck_next":
                        if self._deck_panel_page < self._get_deck_panel_total_pages() - 1:
                            self._deck_panel_page += 1
                    return None

            # Check filter buttons
            for filter_type, rect in self._filter_buttons.items():
                if rect.collidepoint(x, y):
                    self.current_filter = filter_type
                    self._apply_filter()
                    return None

            # Check navigation buttons
            for button_name, rect in self._nav_buttons.items():
                if rect.collidepoint(x, y):
                    if button_name == "back":
                        return "back"
                    elif button_name == "prev":
                        if self.current_page > 0:
                            self.current_page -= 1
                    elif button_name == "next":
                        if self.current_page < self._get_total_pages() - 1:
                            self.current_page += 1
                    elif button_name == "clear":
                        self.deck.clear()
                        self._deck_panel_page = 0
                    elif button_name == "save":
                        self._save_deck()
                    elif button_name == "load":
                        self.load_deck()
                    return None

            # Check card grid clicks
            for card_rect, card in self._card_rects:
                if card_rect.collidepoint(x, y):
                    self._add_card_to_deck(card)
                    return None

            # Check deck card clicks (to remove)
            for card_rect, card_id, section in self._deck_card_rects:
                if card_rect.collidepoint(x, y):
                    self._remove_card_from_deck(card_id, section)
                    return None

        return None

    def draw(self):
        """Draw the deck builder interface."""
        self._draw_deck_panel()
        self._draw_filter_bar()
        self._draw_card_grid()
        self._draw_bottom_bar()
        self._info_panel.draw(self.screen)
