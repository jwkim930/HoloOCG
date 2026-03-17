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
from tkinter import filedialog, messagebox

import pygame

from definitions import ROOT_DIR, WINDOW_WIDTH, WINDOW_HEIGHT, FONT_NAME
from src.backend.cards import Card
from src.backend.deck import DeckBuild, DeckEntry
from src.ui.card_info_panel import CardInfoPanel
from src.ui.display_util import render_text_fit


FilterType = Literal["all", "oshi", "holomem", "support", "cheer"]
DeckPanelTab = Literal["main", "cheer"]


class DeckBuilder:
    """Deck builder UI for creating and editing decks."""

    # Layout constants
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

    # Color sort priority (lower = first)
    COLOR_PRIORITY = {
        "white": 0,
        "green": 1,
        "red": 2,
        "blue": 3,
        "purple": 4,
        "yellow": 5,
        "neutral": 6,
    }

    # Bloom level sort priority (lower = first)
    BLOOM_LEVEL_PRIORITY = {
        "spot": 0,
        "debut": 1,
        "1st": 2,
        "2nd": 3,
    }

    # Keyword sort priority (lower = first)
    KEYWORD_PRIORITY = {
        "bloom": 0,
        "collab": 1,
        "gift": 2,
    }

    # Subtype sort priority (lower = first)
    SUBTYPE_PRIORITY = {
        "staff": 0,
        "item": 1,
        "event": 2,
        "tool": 3,
        "mascot": 4,
        "fan": 5,
    }

    def __init__(self, screen: pygame.Surface, lang: str, progress_callback=None):
        self.screen = screen
        self.lang = lang
        self._load_locale()

        # Deck state
        self.deck = DeckBuild()

        # Card catalog
        self.all_cards: list[Card] = []
        self._load_all_cards(progress_callback)

        # Search state (must be before _apply_filter)
        self._search_text: str = ""
        self._search_composition: str = ""  # IME composition text (pre-conversion)
        self._search_active: bool = False
        self._search_rect: Optional[pygame.Rect] = None
        self._search_clear_rect: Optional[pygame.Rect] = None

        # Sort state (must be before _apply_filter)
        self._current_sort: str = "name"
        self._sort_ascending: bool = True
        self._sort_dropdown_open: bool = False
        self._sort_button_rect: Optional[pygame.Rect] = None
        self._sort_option_rects: list[tuple[pygame.Rect, str]] = []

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
        self._info_panel = CardInfoPanel(lang, WINDOW_WIDTH, WINDOW_HEIGHT)

        # Image selector state
        self._image_selector_visible: bool = False
        self._image_selector_card: Optional[Card] = None
        self._image_selector_variants: list[tuple[str, str, str]] = []  # (rarity, cardset, image_path)
        self._image_selector_rects: list[tuple[pygame.Rect, int]] = []  # (rect, variant_index)
        self._image_selector_scroll: int = 0
        self._image_selector_target_section: Optional[str] = None  # "oshi", "main", "cheer", or None for new card
        self._image_selector_selected_idx: int = 0  # Currently selected variant index
        self._image_selector_count: int = 1  # Number of copies to add
        self._image_selector_add_rect: Optional[pygame.Rect] = None  # Add button rect

        # Cached images
        self._card_back: Optional[pygame.Surface] = None
        self._cheer_back: Optional[pygame.Surface] = None
        self._card_image_cache: dict[str, pygame.Surface] = {}

        # Fonts
        self._font_size = 32
        self._small_font_size = 24
        self._tiny_font_size = 18
        self._font = pygame.font.SysFont(FONT_NAME, self._font_size)
        self._small_font = pygame.font.SysFont(FONT_NAME, self._small_font_size)
        self._tiny_font = pygame.font.SysFont(FONT_NAME, self._tiny_font_size)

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

    def _load_all_cards(self, progress_callback=None):
        """Load all cards from data/cards/ subdirectories."""
        cards_root = os.path.join(ROOT_DIR, "data", "cards")
        subdirs = ["oshi", "cheer", "debut", "1st", "2nd", "spot", "support"]

        # Pre-count total files for progress tracking
        total_files = 0
        if progress_callback:
            for subdir in subdirs:
                subdir_path = os.path.join(cards_root, subdir)
                if os.path.isdir(subdir_path):
                    total_files += sum(1 for f in os.listdir(subdir_path) if f.endswith(".json"))

        loaded_count = 0
        for subdir in subdirs:
            subdir_path = os.path.join(cards_root, subdir)
            if not os.path.isdir(subdir_path):
                continue

            for filename in os.listdir(subdir_path):
                if filename.endswith(".json"):
                    card_id = filename[:-5]  # remove .json
                    try:
                        with open(os.path.join(subdir_path, filename), 'r', encoding='utf-8') as f:
                            data = json.load(f)
                        # If lang data doesn't exist, don't load
                        if self.lang.lower() in data:
                            # Load with default rarity/cardset for browsing
                            # Get first available rarity/cardset
                            lang_data = data.get(self.lang.lower(), {})
                            rarities = lang_data.get("rarities", [""])
                            cardsets = lang_data.get("cardset", [""])
                            rarity = rarities[0] if rarities else ""
                            cardset = cardsets[0] if cardsets else ""
                            card = Card(card_id, rarity, cardset, self.lang)
                            self.all_cards.append(card)
                    except (ValueError, json.JSONDecodeError):
                        pass

                    loaded_count += 1
                    if progress_callback and total_files > 0:
                        progress_callback(loaded_count, total_files)

    def _apply_filter(self):
        """Filter cards based on current filter, search text, and sort option."""
        # Step 1: Filter by card type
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

        # Step 2: Filter by search text
        if self._search_text:
            self.filtered_cards = [c for c in self.filtered_cards if self._matches_search(c, self._search_text)]

        # Step 3: Sort by current sort option
        self.filtered_cards.sort(
            key=lambda c: self._get_card_sort_key(c, self._current_sort),
            reverse=not self._sort_ascending
        )

        # Reset to first page when filter changes
        self.current_page = 0

    def _matches_search(self, card: Card, search_text: str) -> bool:
        """Check if card matches search text (case-insensitive)."""
        search_lower = search_text.lower()
        lang_data = card.data.get(self.lang.lower(), card.data.get("en", {}))

        # Search in card name
        name = lang_data.get("name", "")
        if search_lower in name.lower():
            return True

        card_type = card.card_type

        # Holomem: search in tags, arts, and keywords
        if card_type == "holomem":
            tags = lang_data.get("tags", [])
            for tag in tags:
                if search_lower in tag.lower():
                    return True
            arts = lang_data.get("arts", [])
            for art in arts:
                if search_lower in art.get("name", "").lower():
                    return True
                if search_lower in art.get("effect", "").lower():
                    return True
            keywords = lang_data.get("keywords", [])
            for kw in keywords:
                if search_lower in kw.get("name", "").lower():
                    return True
                if search_lower in kw.get("effect", "").lower():
                    return True

        # Oshi: search in skills
        elif card_type == "oshi":
            skills = lang_data.get("skills", {})
            for skill_key in ["oshi", "sp"]:
                skill = skills.get(skill_key, {})
                if search_lower in skill.get("name", "").lower():
                    return True
                if search_lower in skill.get("effect", "").lower():
                    return True

        # Support/Cheer: search in effect
        elif card_type in ("support", "cheer"):
            effect = lang_data.get("effect", "")
            if search_lower in effect.lower():
                return True

        return False

    def _get_color_sort_key(self, color: str) -> tuple:
        """Get sort key for a color (handles multicolor).

        Unicolor cards come first, then multicolor sorted by first color, then second color.
        Returns tuple of same structure for comparison: (is_multicolor, priority1, priority2, color_string)
        """
        if "&" in color:
            # Multicolor: (1, first_color_priority, second_color_priority, color_string)
            colors = color.split("&")
            first_priority = self.COLOR_PRIORITY.get(colors[0], 99)
            second_priority = self.COLOR_PRIORITY.get(colors[1], 99) if len(colors) > 1 else 99
            return (1, first_priority, second_priority, color)
        else:
            # Unicolor: (0, color_priority, 0, color_string) - 0 for second color to match tuple length
            priority = self.COLOR_PRIORITY.get(color, 99)
            return (0, priority, 0, color)

    def _get_sort_options(self) -> list[tuple[str, str]]:
        """Get available sort options based on current filter."""
        options = [("name", self._t("sort_name"))]

        if self.current_filter == "oshi":
            options.extend([
                ("life", self._t("sort_life")),
                ("oshi_cost", self._t("sort_oshi_cost")),
                ("sp_cost", self._t("sort_sp_cost")),
                ("color", self._t("sort_color")),
            ])
        elif self.current_filter == "holomem":
            options.extend([
                ("hp", self._t("sort_hp")),
                ("bloom_level", self._t("sort_bloom_level")),
                ("keyword", self._t("sort_keyword")),
                ("arts_cost", self._t("sort_arts_cost")),
                ("arts_damage", self._t("sort_arts_damage")),
                ("color", self._t("sort_color")),
            ])
        elif self.current_filter == "support":
            options.append(("subtype", self._t("sort_subtype")))
        elif self.current_filter == "cheer":
            options.append(("color", self._t("sort_color")))

        return options

    def _get_card_sort_key(self, card: Card, sort_by: str) -> tuple:
        """Get sort key for a card based on sort criteria."""
        lang_data = card.data.get(self.lang.lower(), card.data.get("en", {}))
        name = lang_data.get("name", "")
        color = card.data.get("color", "neutral")

        if sort_by == "name":
            return (name.lower(),)

        elif sort_by == "color":
            color_key = self._get_color_sort_key(color)
            return color_key + (name.lower(),)

        elif sort_by == "life":
            life = card.data.get("life", 0)
            return (life, name.lower())

        elif sort_by == "oshi_cost":
            skill_powers = card.data.get("skill_powers", {})
            oshi_cost = abs(skill_powers.get("oshi", 0))
            return (oshi_cost, name.lower())

        elif sort_by == "sp_cost":
            skill_powers = card.data.get("skill_powers", {})
            sp_cost = abs(skill_powers.get("sp", 0))
            return (sp_cost, name.lower())

        elif sort_by == "hp":
            hp = card.data.get("hp", 0)
            return (hp, name.lower())

        elif sort_by == "bloom_level":
            level = card.data.get("level", "")
            level_priority = self.BLOOM_LEVEL_PRIORITY.get(level, 99)
            return (level_priority, name.lower())

        elif sort_by == "keyword":
            keywords = lang_data.get("keywords", [])
            if not keywords:
                # No keywords = sort last (99)
                return (99, name.lower())
            # Get lowest priority keyword (keywords are dicts with "type" field)
            min_priority = min(self.KEYWORD_PRIORITY.get(kw.get("type", "").lower(), 99) for kw in keywords)
            return (min_priority, name.lower())

        elif sort_by == "arts_cost":
            arts = card.data.get("arts", [])
            if not arts:
                return (0, (99,), name.lower())
            # Find most expensive art by total cheer cost
            max_cost = 0
            max_cost_colors = (99,)  # Default high value for color sort
            for art in arts:
                cost_dict = art.get("cost", {})
                total_cost = sum(cost_dict.values())
                if total_cost > max_cost:
                    max_cost = total_cost
                    # Get primary colors in cost as nested tuple
                    if cost_dict:
                        cost_colors = sorted(cost_dict.keys(), key=lambda c: self.COLOR_PRIORITY.get(c, 99))
                        max_cost_colors = tuple(self.COLOR_PRIORITY.get(c, 99) for c in cost_colors)
            return (max_cost, max_cost_colors, name.lower())

        elif sort_by == "arts_damage":
            arts = card.data.get("arts", [])
            if not arts:
                return (0, 0, 99, 0, name.lower())
            # Find highest damage art
            max_damage = 0
            tokkou_damage = 0
            tokkou_color_priority = 99  # Default for no tokkou (sort last)
            has_bonus = 0
            for art in arts:
                damage = art.get("damage", 0)
                if damage > max_damage:
                    max_damage = damage
                    tokkou = art.get("tokkou", {})
                    if tokkou:
                        # tokkou has "color" and "damage" fields
                        tokkou_damage = tokkou.get("damage", 0)
                        tokkou_color = tokkou.get("color", "")
                        tokkou_color_priority = self.COLOR_PRIORITY.get(tokkou_color, 99)
                    else:
                        tokkou_damage = 0
                        tokkou_color_priority = 99
                    has_bonus = 1 if art.get("bonus", False) else 0
            # Sort by: damage, tokkou damage (higher first), tokkou color, bonus (has bonus first)
            return (max_damage, -tokkou_damage, tokkou_color_priority, -has_bonus, name.lower())

        elif sort_by == "subtype":
            subtype = card.data.get("subtype", "")
            subtype_priority = self.SUBTYPE_PRIORITY.get(subtype, 99)
            return (subtype_priority, name.lower())

        # Default fallback
        return (name.lower(),)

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
        panel_rect = pygame.Rect(0, 0, self.DECK_PANEL_WIDTH, WINDOW_HEIGHT)
        pygame.draw.rect(self.screen, (50, 50, 60), panel_rect)
        pygame.draw.rect(self.screen, (80, 80, 90), panel_rect, 2)

        y_offset = 15
        self._deck_card_rects = []

        # Title
        title = render_text_fit(self._t("deck_builder_title"), self.DECK_PANEL_WIDTH - 40, FONT_NAME, self._font_size, (255, 255, 255))
        self.screen.blit(title, (20, y_offset))
        y_offset += 50

        # Oshi card display
        oshi_card_width = 220
        oshi_card_height = 308
        self._oshi_rect = pygame.Rect(20, y_offset, oshi_card_width, oshi_card_height)

        if self.deck.oshi:
            card = self.deck.oshi.card
            card_img = self._get_card_image(card, oshi_card_width, oshi_card_height)
            if card_img:
                self.screen.blit(card_img, self._oshi_rect.topleft)
            self._deck_card_rects.append((self._oshi_rect, self.deck.oshi.card_id, "oshi"))

            # Draw image variant indicator if oshi has multiple images
            variants = self._get_image_variants(card)
            if len(variants) > 1:
                indicator_size = 24
                indicator_rect = pygame.Rect(self._oshi_rect.x + 3, self._oshi_rect.y + 3, indicator_size, indicator_size)
                pygame.draw.rect(self.screen, (60, 60, 80), indicator_rect)
                pygame.draw.rect(self.screen, (100, 100, 140), indicator_rect, 1)
                num_text = self._small_font.render(str(len(variants)), True, (200, 200, 255))
                num_rect = num_text.get_rect(center=indicator_rect.center)
                self.screen.blit(num_text, num_rect)
        else:
            # Draw empty slot placeholder
            pygame.draw.rect(self.screen, (40, 40, 50), self._oshi_rect)
            pygame.draw.rect(self.screen, (70, 70, 80), self._oshi_rect, 2)

        # Oshi label
        oshi_label = self._t("deck_oshi")
        oshi_count = "1/1" if self.deck.oshi else "0/1"
        oshi_text = render_text_fit(f"{oshi_label}: {oshi_count}", self.DECK_PANEL_WIDTH - 40, FONT_NAME, self._small_font_size, (200, 200, 200))
        self.screen.blit(oshi_text, (self._oshi_rect.right + 20, y_offset))

        y_offset += oshi_text.get_size()[1] + 5

        # Oshi name
        if self.deck.oshi:
            card = self.deck.oshi.card
            name = card.data.get(self.lang.lower(), {}).get("name", "")
            if name:
                oshi_name_text = render_text_fit(name, self.DECK_PANEL_WIDTH - 10, FONT_NAME, self._font_size, (255, 255, 255))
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

            text = render_text_fit(label, tab_width - 10, FONT_NAME, self._tiny_font_size, (200, 200, 200))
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
            empty_text = render_text_fit(self._t("deck_no_cards"), self.DECK_PANEL_WIDTH - 40, FONT_NAME, self._small_font_size, (100, 100, 100))
            empty_rect = empty_text.get_rect(center=(self.DECK_PANEL_WIDTH // 2, grid_start_y + grid_height // 2))
            self.screen.blit(empty_text, empty_rect)
        else:
            for i, entry in enumerate(page_entries):
                row = i // self.DECK_PANEL_COLS
                col = i % self.DECK_PANEL_COLS

                card_x = grid_x_start + col * (self.DECK_PANEL_CARD_WIDTH + card_spacing)
                card_y = grid_start_y + row * (self.DECK_PANEL_CARD_HEIGHT + card_spacing + 20)

                card_rect = pygame.Rect(card_x, card_y, self.DECK_PANEL_CARD_WIDTH, self.DECK_PANEL_CARD_HEIGHT)

                card = entry.card
                card_img = self._get_card_image(card, self.DECK_PANEL_CARD_WIDTH, self.DECK_PANEL_CARD_HEIGHT)
                if card_img:
                    self.screen.blit(card_img, card_rect.topleft)
                else:
                    is_cheer = self._deck_panel_tab == "cheer"
                    back_img = self._cheer_back if is_cheer else self._card_back
                    scaled = pygame.transform.scale(back_img, (self.DECK_PANEL_CARD_WIDTH, self.DECK_PANEL_CARD_HEIGHT))
                    self.screen.blit(scaled, card_rect.topleft)

                section = "cheer" if self._deck_panel_tab == "cheer" else "main"
                self._deck_card_rects.append((card_rect, entry.card_id, section))

                # Draw count badge
                if entry.count > 1:
                    count_text = self._tiny_font.render(f"x{entry.count}", True, (255, 255, 255))
                    count_bg = pygame.Rect(card_x + self.DECK_PANEL_CARD_WIDTH - 28, card_y + 7, count_text.get_width(), 18)
                    pygame.draw.rect(self.screen, (0, 0, 0), count_bg)
                    self.screen.blit(count_text, (card_x + self.DECK_PANEL_CARD_WIDTH - 26, card_y + 3))

                # Draw image variant indicator if card has multiple images
                variants = self._get_image_variants(card)
                if len(variants) > 1:
                    # Draw small icon in top-left corner
                    indicator_size = 20
                    indicator_rect = pygame.Rect(card_x + 3, card_y + 3, indicator_size, indicator_size)
                    pygame.draw.rect(self.screen, (60, 60, 80), indicator_rect)
                    pygame.draw.rect(self.screen, (100, 100, 140), indicator_rect, 1)
                    # Draw "IMG" or number
                    num_text = self._tiny_font.render(str(len(variants)), True, (200, 200, 255))
                    num_rect = num_text.get_rect(center=indicator_rect.center)
                    self.screen.blit(num_text, num_rect)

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
        clear_rect = pygame.Rect(20, WINDOW_HEIGHT - 50, self.DECK_PANEL_WIDTH - 40, 40)
        pygame.draw.rect(self.screen, (100, 50, 50), clear_rect)
        pygame.draw.rect(self.screen, (150, 80, 80), clear_rect, 2)
        clear_text = render_text_fit(self._t("deck_clear"), clear_rect.width - 10, FONT_NAME, self._small_font_size, (255, 255, 255))
        text_rect = clear_text.get_rect(center=clear_rect.center)
        self.screen.blit(clear_text, text_rect)
        self._nav_buttons["clear"] = clear_rect

    def _draw_filter_bar(self):
        """Draw the filter buttons bar with search and sort controls."""
        bar_x = self.DECK_PANEL_WIDTH
        bar_rect = pygame.Rect(bar_x, 0, WINDOW_WIDTH - self.DECK_PANEL_WIDTH, self.FILTER_BAR_HEIGHT)
        pygame.draw.rect(self.screen, (40, 40, 50), bar_rect)

        filters: list[tuple[FilterType, str]] = [
            ("all", self._t("deck_filter_all")),
            ("oshi", self._t("type_oshi")),
            ("holomem", self._t("type_holomem")),
            ("support", self._t("type_support")),
            ("cheer", self._t("type_cheer")),
        ]

        # Shrink filter buttons to 110px to fit search and sort
        button_width = 110
        button_height = 40
        button_spacing = 6
        start_x = bar_x + 10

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

            text = render_text_fit(label, button_width - 10, FONT_NAME, self._small_font_size, (255, 255, 255))
            text_rect = text.get_rect(center=button_rect.center)
            self.screen.blit(text, text_rect)

        # Draw search input and sort dropdown
        self._draw_search_input()
        self._draw_sort_dropdown()

    def _draw_search_input(self):
        """Draw the search input field."""
        bar_x = self.DECK_PANEL_WIDTH
        # Position after filter buttons: 5 buttons * (110 + 6) + 10 start padding = 590
        search_x = bar_x + 590
        search_width = 200
        search_height = 40

        # Search input background
        self._search_rect = pygame.Rect(search_x, 10, search_width, search_height)
        if self._search_active:
            pygame.draw.rect(self.screen, (70, 70, 80), self._search_rect)
            pygame.draw.rect(self.screen, (120, 120, 150), self._search_rect, 2)
        else:
            pygame.draw.rect(self.screen, (50, 50, 60), self._search_rect)
            pygame.draw.rect(self.screen, (80, 80, 90), self._search_rect, 2)

        # Text or placeholder
        text_x = search_x + 10
        if self._search_text or self._search_composition:
            # Draw confirmed text
            if self._search_text:
                confirmed_surface = self._small_font.render(self._search_text, True, (255, 255, 255))
                self.screen.blit(confirmed_surface, (text_x, self._search_rect.centery - confirmed_surface.get_height() // 2))
                text_x += confirmed_surface.get_width()
            # Draw composition text (underlined to show it's being composed)
            if self._search_composition:
                comp_surface = self._small_font.render(self._search_composition, True, (200, 200, 100))
                comp_y = self._search_rect.centery - comp_surface.get_height() // 2
                self.screen.blit(comp_surface, (text_x, comp_y))
                # Draw underline
                underline_y = comp_y + comp_surface.get_height() - 2
                pygame.draw.line(self.screen, (200, 200, 100), (text_x, underline_y), (text_x + comp_surface.get_width(), underline_y), 2)
        else:
            search_surface = render_text_fit(self._t("search_placeholder"), search_width - 40, FONT_NAME, self._small_font_size, (128, 128, 128))
            text_rect = search_surface.get_rect(midleft=(text_x, self._search_rect.centery))
            self.screen.blit(search_surface, text_rect)

        # Clear button (X) - only show when there's text
        if self._search_text:
            clear_size = 24
            clear_x = search_x + search_width - clear_size - 8
            clear_y = 10 + (search_height - clear_size) // 2
            self._search_clear_rect = pygame.Rect(clear_x, clear_y, clear_size, clear_size)
            pygame.draw.rect(self.screen, (100, 60, 60), self._search_clear_rect)
            pygame.draw.rect(self.screen, (150, 90, 90), self._search_clear_rect, 1)
            x_text = self._small_font.render("X", True, (255, 255, 255))
            x_rect = x_text.get_rect(center=self._search_clear_rect.center)
            self.screen.blit(x_text, x_rect)
        else:
            self._search_clear_rect = None

    def _draw_sort_dropdown(self):
        """Draw the sort dropdown button with arrow indicator."""
        bar_x = self.DECK_PANEL_WIDTH
        # Position after search: 590 + 200 + 10 spacing = 800
        sort_x = bar_x + 800
        sort_width = 110
        sort_height = 40

        # Get current sort label
        sort_options = self._get_sort_options()
        current_label = self._t("sort_name")
        for key, label in sort_options:
            if key == self._current_sort:
                current_label = label
                break

        # Add direction arrow to label
        arrow = "↑" if self._sort_ascending else "↓"
        button_text = f"{current_label} {arrow}"

        # Sort button (shows current sort type and direction)
        self._sort_button_rect = pygame.Rect(sort_x, 10, sort_width, sort_height)
        if self._sort_dropdown_open:
            pygame.draw.rect(self.screen, (80, 80, 100), self._sort_button_rect)
            pygame.draw.rect(self.screen, (120, 120, 150), self._sort_button_rect, 2)
        else:
            pygame.draw.rect(self.screen, (60, 60, 70), self._sort_button_rect)
            pygame.draw.rect(self.screen, (90, 90, 100), self._sort_button_rect, 2)

        text_surface = render_text_fit(button_text, sort_width - 10, FONT_NAME, self._small_font_size, (255, 255, 255))
        text_rect = text_surface.get_rect(center=self._sort_button_rect.center)
        self.screen.blit(text_surface, text_rect)

    def _draw_sort_dropdown_options(self):
        """Draw dropdown options on top of everything else."""
        if not self._sort_dropdown_open:
            self._sort_option_rects = []
            return

        bar_x = self.DECK_PANEL_WIDTH
        sort_x = bar_x + 800
        sort_width = 110
        sort_height = 40

        sort_options = self._get_sort_options()
        self._sort_option_rects = []

        option_y = 10 + sort_height
        for key, label in sort_options:
            option_rect = pygame.Rect(sort_x, option_y, sort_width, sort_height)
            self._sort_option_rects.append((option_rect, key))

            # Highlight current selection
            if key == self._current_sort:
                pygame.draw.rect(self.screen, (70, 90, 70), option_rect)
            else:
                pygame.draw.rect(self.screen, (50, 50, 60), option_rect)
            pygame.draw.rect(self.screen, (80, 80, 90), option_rect, 1)

            option_surface = render_text_fit(label, sort_width - 10, FONT_NAME, self._small_font_size, (255, 255, 255))
            option_text_rect = option_surface.get_rect(center=option_rect.center)
            self.screen.blit(option_surface, option_text_rect)

            option_y += sort_height

    def _draw_card_grid(self):
        """Draw the card grid with current page of cards."""
        grid_x = self.DECK_PANEL_WIDTH + self.GRID_PADDING
        grid_y = self.FILTER_BAR_HEIGHT + self.GRID_PADDING
        grid_width = WINDOW_WIDTH - self.DECK_PANEL_WIDTH - 2 * self.GRID_PADDING
        grid_height = WINDOW_HEIGHT - self.FILTER_BAR_HEIGHT - self.BOTTOM_BAR_HEIGHT - 2 * self.GRID_PADDING

        # Background
        grid_rect = pygame.Rect(self.DECK_PANEL_WIDTH, self.FILTER_BAR_HEIGHT,
                                WINDOW_WIDTH - self.DECK_PANEL_WIDTH,
                                WINDOW_HEIGHT - self.FILTER_BAR_HEIGHT - self.BOTTOM_BAR_HEIGHT)
        pygame.draw.rect(self.screen, (35, 35, 45), grid_rect)

        self._card_rects = []
        page_cards = self._get_page_cards()

        if not page_cards:
            # No cards message
            no_cards = render_text_fit(self._t("deck_no_cards"), grid_width, FONT_NAME, self._font_size, (128, 128, 128))
            text_rect = no_cards.get_rect(center=(self.DECK_PANEL_WIDTH + (WINDOW_WIDTH - self.DECK_PANEL_WIDTH) // 2,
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

            # Draw language warning marker
            other_lang = 'jp' if self.lang.lower() == 'en' else 'en'
            if other_lang not in card.data:
                # Red circle at the centre with black boundary
                centre_x = card_x + self.CARD_WIDTH / 2
                centre_y = card_y + self.CARD_HEIGHT / 2
                pygame.draw.circle(self.screen, (0, 0, 0), (centre_x, centre_y), self.CARD_WIDTH * 0.2)
                pygame.draw.circle(self.screen, (255, 0, 0), (centre_x, centre_y), self.CARD_WIDTH * 0.18)
                lang_warn_text = self._small_font.render("Lg" if self.lang.lower() == 'en' else "語", True, (255, 255, 255))
                lang_warn_rect = lang_warn_text.get_rect(center=(centre_x, centre_y))
                self.screen.blit(lang_warn_text, lang_warn_rect)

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
            name_text = render_text_fit(name, self.CARD_WIDTH, FONT_NAME, self._tiny_font_size, (200, 200, 200))
            self.screen.blit(name_text, (card_x, card_y + self.CARD_HEIGHT + 5))

    def _draw_bottom_bar(self):
        """Draw the bottom bar with navigation and action buttons."""
        bar_y = WINDOW_HEIGHT - self.BOTTOM_BAR_HEIGHT
        bar_rect = pygame.Rect(self.DECK_PANEL_WIDTH, bar_y,
                               WINDOW_WIDTH - self.DECK_PANEL_WIDTH, self.BOTTOM_BAR_HEIGHT)
        pygame.draw.rect(self.screen, (40, 40, 50), bar_rect)

        # Page navigation
        total_pages = self._get_total_pages()
        page_text = self._t("deck_page", page=self.current_page + 1, total=total_pages)
        page_surface = render_text_fit(page_text, 200, FONT_NAME, self._small_font_size, (200, 200, 200))

        center_x = self.DECK_PANEL_WIDTH + (WINDOW_WIDTH - self.DECK_PANEL_WIDTH) // 2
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
        back_text = render_text_fit(self._t("deck_back"), 90, FONT_NAME, self._small_font_size, (255, 255, 255))
        back_text_rect = back_text.get_rect(center=back_rect.center)
        self.screen.blit(back_text, back_text_rect)
        self._nav_buttons["back"] = back_rect

        # Save button (right side)
        save_rect = pygame.Rect(WINDOW_WIDTH - 130, bar_y + 10, 100, 40)
        pygame.draw.rect(self.screen, (60, 70, 60), save_rect)
        pygame.draw.rect(self.screen, (90, 100, 90), save_rect, 2)
        save_text = render_text_fit(self._t("deck_save"), 90, FONT_NAME, self._small_font_size, (255, 255, 255))
        save_text_rect = save_text.get_rect(center=save_rect.center)
        self.screen.blit(save_text, save_text_rect)
        self._nav_buttons["save"] = save_rect

        # Load button
        load_rect = pygame.Rect(WINDOW_WIDTH - 240, bar_y + 10, 100, 40)
        pygame.draw.rect(self.screen, (60, 60, 70), load_rect)
        pygame.draw.rect(self.screen, (90, 90, 100), load_rect, 2)
        load_text = render_text_fit(self._t("deck_load"), 90, FONT_NAME, self._small_font_size, (255, 255, 255))
        load_text_rect = load_text.get_rect(center=load_rect.center)
        self.screen.blit(load_text, load_text_rect)
        self._nav_buttons["load"] = load_rect

    def _get_deck_card(self, card_id: str, section: str) -> Optional[Card]:
        """Get the actual Card from deck entries (with correct rarity/cardset)."""
        if section == "oshi" and self.deck.oshi and self.deck.oshi.card_id == card_id:
            return self.deck.oshi.card
        elif section == "main":
            for entry in self.deck.main:
                if entry.card_id == card_id:
                    return entry.card
        elif section == "cheer":
            for entry in self.deck.cheer:
                if entry.card_id == card_id:
                    return entry.card
        return None

    def _get_image_variants(self, card: Card) -> list[tuple[str, str, str]]:
        """Get all unique image variants for a card.

        Returns list of (rarity, cardset, image_path) tuples.
        Only returns variants with unique images.
        """
        lang_data = card.data.get(self.lang.lower(), card.data.get("en", {}))
        rarities = lang_data.get("rarities", [])
        cardsets = lang_data.get("cardset", [])
        images = lang_data.get("images", [])

        # Collect unique images with their rarity/cardset
        seen_images: set[str] = set()
        variants: list[tuple[str, str, str]] = []

        for i in range(len(images)):
            img_path = images[i] if i < len(images) else ""
            if img_path and img_path not in seen_images:
                seen_images.add(img_path)
                rarity = rarities[i] if i < len(rarities) else ""
                cardset = cardsets[i] if i < len(cardsets) else ""
                full_path = os.path.join(ROOT_DIR, img_path)
                if os.path.exists(full_path):
                    variants.append((rarity, cardset, full_path))

        return variants

    def _show_image_selector(self, card: Card, target_section: Optional[str] = None):
        """Show the image selector popup for a card."""
        variants = self._get_image_variants(card)
        if len(variants) <= 1:
            # Only one image, just add/update directly
            if variants:
                rarity, cardset, _ = variants[0]
                self._apply_image_selection(card, rarity, cardset, target_section)
            return

        self._image_selector_visible = True
        self._image_selector_card = card
        self._image_selector_variants = variants
        self._image_selector_scroll = 0
        self._image_selector_target_section = target_section
        self._image_selector_selected_idx = 0
        self._image_selector_count = 1
        self._image_selector_add_rect = None

    def _hide_image_selector(self):
        """Hide the image selector popup."""
        self._image_selector_visible = False
        self._image_selector_card = None
        self._image_selector_variants = []
        self._image_selector_rects = []
        self._image_selector_target_section = None
        self._image_selector_selected_idx = 0
        self._image_selector_count = 1
        self._image_selector_add_rect = None

    def _apply_image_selection(self, card: Card, rarity: str, cardset: str, target_section: Optional[str], count: int = 1):
        """Apply the selected image variant to the deck."""
        card_id = card.data.get("id", "")
        card_type = card.card_type

        # Create a new Card with the selected rarity/cardset
        new_card = Card(card_id, rarity, cardset, self.lang)

        if target_section == "oshi":
            # Update existing oshi (count ignored for oshi)
            self.deck.set_oshi(new_card)
        elif target_section == "main":
            # Update existing main deck entry's card (count ignored for updates)
            for entry in self.deck.main:
                if entry.card_id == card_id:
                    entry.card = new_card
                    break
        elif target_section == "cheer":
            # Update existing cheer deck entry's card (count ignored for updates)
            for entry in self.deck.cheer:
                if entry.card_id == card_id:
                    entry.card = new_card
                    break
        else:
            # Adding new card(s)
            if card_type == "oshi":
                self.deck.set_oshi(new_card)
            elif card_type == "cheer":
                for _ in range(count):
                    self.deck.add_to_cheer(new_card)
            else:
                for _ in range(count):
                    self.deck.add_to_main(new_card)

    def _get_deck_count(self, card: Card) -> int:
        """Get the count of a card in the current deck."""
        card_id = card.data.get("id", "")
        card_type = card.card_type

        if card_type == "oshi":
            return 1 if self.deck.oshi and self.deck.oshi.card_id == card_id else 0
        elif card_type == "cheer":
            for entry in self.deck.cheer:
                if entry.card_id == card_id:
                    return entry.count
        else:  # holomem or support
            return self.deck.get_main_card_count(card_id)
        return 0

    def _add_card_to_deck(self, card: Card):
        """Add a card to the appropriate deck section."""
        card_id = card.data.get("id", "")
        card_type = card.card_type

        # Check if card is already in deck - if so, add directly using existing variant
        if card_type == "oshi":
            # Check for multiple image variants first
            variants = self._get_image_variants(card)
            if len(variants) > 1:
                self._show_image_selector(card, target_section=None)
                return
            # Single variant - set directly
            self.deck.set_oshi(card)
            return
        elif card_type == "cheer":
            for entry in self.deck.cheer:
                if entry.card_id == card_id:
                    # Already in deck, add using same variant
                    self.deck.add_to_cheer(entry.card)
                    return
        else:  # holomem or support
            for entry in self.deck.main:
                if entry.card_id == card_id:
                    # Already in deck, add using same variant
                    self.deck.add_to_main(entry.card)
                    return

        # Card not in deck - check if it has multiple image variants
        variants = self._get_image_variants(card)
        if len(variants) > 1:
            # Show image selector for new card
            self._show_image_selector(card, target_section=None)
            return

        # Single variant or no variants - add directly
        if card_type == "cheer":
            self.deck.add_to_cheer(card)
        else:
            self.deck.add_to_main(card)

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
            self.deck.lang = self.lang.lower()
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
            loaded_deck = DeckBuild.load(filepath)
            # Only load if deck language matches player language
            if loaded_deck.lang.lower() == self.lang.lower():
                self.deck = loaded_deck
                self._deck_panel_page = 0
            else:
                messagebox.showwarning(
                    self._t("deck_lang_mismatch_title"),
                    self._t("deck_lang_mismatch_message")
                )

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        """Handle events. Returns 'back' to exit builder."""
        # Handle keyboard events for search
        if self._search_active:
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE or event.key == pygame.K_RETURN:
                    self._search_active = False
                    self._search_composition = ""
                    pygame.key.stop_text_input()
                    return None
                elif event.key == pygame.K_BACKSPACE:
                    if self._search_composition:
                        # Let IME handle backspace during composition
                        return None
                    elif self._search_text:
                        self._search_text = self._search_text[:-1]
                        self._apply_filter()
                    return None
            elif event.type == pygame.TEXTEDITING:
                # Show IME composition text (pre-conversion hiragana/etc)
                self._search_composition = event.text
                return None
            elif event.type == pygame.TEXTINPUT:
                # TEXTINPUT fires when composition is complete
                self._search_composition = ""
                self._search_text += event.text
                self._apply_filter()
                return None

        if event.type == pygame.MOUSEBUTTONDOWN:
            x, y = event.pos

            # If image selector is shown, handle it first
            if self._image_selector_visible:
                if event.button == 1:
                    is_new_card = self._image_selector_target_section is None
                    card_type = self._image_selector_card.card_type

                    # Check if clicked on Add button
                    if self._image_selector_add_rect and self._image_selector_add_rect.collidepoint(x, y):
                        rarity, cardset, _ = self._image_selector_variants[self._image_selector_selected_idx]
                        self._apply_image_selection(
                            self._image_selector_card,
                            rarity,
                            cardset,
                            self._image_selector_target_section,
                            self._image_selector_count
                        )
                        self._hide_image_selector()
                        return None

                    # Check if clicked on an image variant
                    for rect, variant_idx in self._image_selector_rects:
                        if rect.collidepoint(x, y):
                            # For updates or oshi, apply immediately
                            if not is_new_card or card_type == "oshi":
                                rarity, cardset, _ = self._image_selector_variants[variant_idx]
                                self._apply_image_selection(
                                    self._image_selector_card,
                                    rarity,
                                    cardset,
                                    self._image_selector_target_section
                                )
                                self._hide_image_selector()
                            else:
                                # For new cards, select variant and increment count
                                if variant_idx == self._image_selector_selected_idx:
                                    # Limit based on card type and existing copies/deck size
                                    existing = self._get_deck_count(self._image_selector_card)
                                    if card_type == "cheer":
                                        max_add = 20 - self.deck.cheer_count()
                                    else:
                                        # Min of (4 - existing copies) and (50 - main deck size)
                                        max_add = min(4 - existing, 50 - self.deck.main_count())
                                    if self._image_selector_count < max_add:
                                        self._image_selector_count += 1
                                else:
                                    self._image_selector_selected_idx = variant_idx
                                    self._image_selector_count = 1
                            return None

                # Any click outside closes the selector
                self._hide_image_selector()
                return None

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
                        card = self._get_deck_card(card_id, section)
                        if card:
                            self._info_panel.show(card)
                        return None

                return None

            # Handle middle-click to change image on deck cards
            if event.button == 2:
                for card_rect, card_id, section in self._deck_card_rects:
                    if card_rect.collidepoint(x, y):
                        card = self._get_deck_card(card_id, section)
                        if card:
                            variants = self._get_image_variants(card)
                            if len(variants) > 1:
                                self._show_image_selector(card, target_section=section)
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
                    old_filter = self.current_filter
                    self.current_filter = filter_type
                    # Always reset to name sort when switching filter types
                    if old_filter != filter_type:
                        self._current_sort = "name"
                        self._sort_ascending = True
                    if self._search_active:
                        self._search_active = False
                        self._search_composition = ""
                        pygame.key.stop_text_input()
                    self._sort_dropdown_open = False
                    self._apply_filter()
                    return None

            # Check search clear button click (must be before search input click)
            if self._search_clear_rect and self._search_clear_rect.collidepoint(x, y):
                self._search_text = ""
                self._search_composition = ""
                self._apply_filter()
                return None

            # Check search input click
            if self._search_rect and self._search_rect.collidepoint(x, y):
                self._search_active = True
                self._sort_dropdown_open = False
                pygame.key.start_text_input()
                pygame.key.set_text_input_rect(self._search_rect)
                return None

            # Check sort button click
            if self._sort_button_rect and self._sort_button_rect.collidepoint(x, y):
                self._sort_dropdown_open = not self._sort_dropdown_open
                if self._search_active:
                    self._search_active = False
                    self._search_composition = ""
                    pygame.key.stop_text_input()
                return None

            # Check sort option clicks
            if self._sort_dropdown_open:
                for option_rect, sort_key in self._sort_option_rects:
                    if option_rect.collidepoint(x, y):
                        if self._current_sort == sort_key:
                            # Toggle direction if clicking same sort
                            self._sort_ascending = not self._sort_ascending
                        else:
                            self._current_sort = sort_key
                            self._sort_ascending = True
                        self._sort_dropdown_open = False
                        self._apply_filter()
                        return None

            # Click elsewhere closes search and dropdown
            if self._search_active or self._sort_dropdown_open:
                if self._search_active:
                    self._search_active = False
                    self._search_composition = ""
                    pygame.key.stop_text_input()
                self._sort_dropdown_open = False
                # Don't return, let click propagate to other elements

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

    def _draw_image_selector(self):
        """Draw the image selector popup."""
        if not self._image_selector_visible or not self._image_selector_card:
            return

        # Dim background
        overlay = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        self.screen.blit(overlay, (0, 0))

        # Check if this is for adding new cards (show count/add button) or updating existing
        is_new_card = self._image_selector_target_section is None
        card_type = self._image_selector_card.card_type

        # Calculate popup size
        card_width = 200
        card_height = 280
        cards_per_row = min(4, len(self._image_selector_variants))
        num_rows = (len(self._image_selector_variants) + cards_per_row - 1) // cards_per_row
        padding = 20
        spacing = 15
        label_height = 30
        button_height = 50 if is_new_card and card_type != "oshi" else 0

        popup_width = padding * 2 + cards_per_row * card_width + (cards_per_row - 1) * spacing
        popup_height = padding * 2 + 60 + num_rows * (card_height + label_height + spacing) + button_height
        popup_height = min(popup_height, WINDOW_HEIGHT - 100)

        popup_x = (WINDOW_WIDTH - popup_width) // 2
        popup_y = (WINDOW_HEIGHT - popup_height) // 2

        # Draw popup background
        popup_rect = pygame.Rect(popup_x, popup_y, popup_width, popup_height)
        pygame.draw.rect(self.screen, (50, 50, 60), popup_rect)
        pygame.draw.rect(self.screen, (100, 100, 120), popup_rect, 3)

        # Title
        card_name = self._image_selector_card.data.get(self.lang.lower(), {}).get("name", "")
        title = render_text_fit(card_name, popup_width - 40, FONT_NAME, self._font_size, (255, 255, 255))
        title_rect = title.get_rect(centerx=popup_x + popup_width // 2, y=popup_y + 15)
        self.screen.blit(title, title_rect)

        # Draw image variants
        self._image_selector_rects = []
        content_y = popup_y + 60

        for i, (rarity, cardset, img_path) in enumerate(self._image_selector_variants):
            row = i // cards_per_row
            col = i % cards_per_row

            img_x = popup_x + padding + col * (card_width + spacing)
            img_y = content_y + row * (card_height + label_height + spacing)

            # Skip if scrolled out of view
            if img_y + card_height + label_height > popup_y + popup_height - padding - button_height:
                continue

            img_rect = pygame.Rect(img_x, img_y, card_width, card_height)
            self._image_selector_rects.append((img_rect, i))

            # Load and draw image
            if os.path.exists(img_path):
                try:
                    cache_key = f"selector_{img_path}_{card_width}_{card_height}"
                    if cache_key in self._card_image_cache:
                        img = self._card_image_cache[cache_key]
                    else:
                        img = pygame.image.load(img_path).convert_alpha()
                        img = pygame.transform.scale(img, (card_width, card_height))
                        self._card_image_cache[cache_key] = img
                    self.screen.blit(img, img_rect.topleft)
                except Exception:
                    pygame.draw.rect(self.screen, (40, 40, 50), img_rect)
            else:
                pygame.draw.rect(self.screen, (40, 40, 50), img_rect)

            # Highlight selected variant or hover
            is_selected = (i == self._image_selector_selected_idx)
            mouse_pos = pygame.mouse.get_pos()
            if is_selected:
                pygame.draw.rect(self.screen, (255, 200, 0), img_rect, 4)
                # Draw count badge on selected variant (for new cards, non-oshi)
                if is_new_card and card_type != "oshi":
                    count_text = self._font.render(f"x{self._image_selector_count}", True, (255, 255, 255))
                    count_bg = pygame.Rect(img_x + card_width - 45, img_y + 5, 40, 40)
                    pygame.draw.rect(self.screen, (0, 0, 0), count_bg)
                    pygame.draw.rect(self.screen, (255, 200, 0), count_bg, 2)
                    self.screen.blit(count_text, (img_x + card_width - 40, img_y + 5))
            elif img_rect.collidepoint(mouse_pos):
                pygame.draw.rect(self.screen, (150, 150, 180), img_rect, 3)
            else:
                pygame.draw.rect(self.screen, (80, 80, 90), img_rect, 2)

            # Rarity label
            rarity_text = render_text_fit(rarity, card_width, FONT_NAME, self._small_font_size, (200, 200, 200))
            rarity_rect = rarity_text.get_rect(centerx=img_x + card_width // 2, y=img_y + card_height + 5)
            self.screen.blit(rarity_text, rarity_rect)

        # Draw Add button (only for new cards, non-oshi)
        if is_new_card and card_type != "oshi":
            add_btn_width = 120
            add_btn_height = 40
            add_btn_x = popup_x + popup_width // 2 - add_btn_width // 2
            add_btn_y = popup_y + popup_height - padding - add_btn_height
            self._image_selector_add_rect = pygame.Rect(add_btn_x, add_btn_y, add_btn_width, add_btn_height)

            pygame.draw.rect(self.screen, (60, 100, 60), self._image_selector_add_rect)
            pygame.draw.rect(self.screen, (100, 180, 100), self._image_selector_add_rect, 2)

            add_text = render_text_fit(f"Add x{self._image_selector_count}", add_btn_width - 10, FONT_NAME, self._small_font_size, (255, 255, 255))
            add_text_rect = add_text.get_rect(center=self._image_selector_add_rect.center)
            self.screen.blit(add_text, add_text_rect)
        else:
            self._image_selector_add_rect = None

    def draw(self):
        """Draw the deck builder interface."""
        self._draw_deck_panel()
        self._draw_filter_bar()
        self._draw_card_grid()
        self._draw_bottom_bar()
        self._draw_sort_dropdown_options()  # Draw dropdown on top of other elements
        self._info_panel.draw(self.screen)
        self._draw_image_selector()
