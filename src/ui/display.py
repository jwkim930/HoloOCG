import json
import os
import random
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Literal, Optional
import ctypes

import pygame

from definitions import ROOT_DIR
from src.backend.cards import Card
from src.backend.board import Board, PlayerZone
from src.backend.engine import GameEngine
from src.ui.card_info_panel import CardInfoPanel
from src.ui.deck_builder import DeckBuilder
from src.ui.deck_selector import DeckSelector
from src.ui.main_menu import MainMenu
from src.ui.display_util import render_text_fit, find_consistent_font_size, render_text_wrapped


class GameState(Enum):
    """Current state of the game display."""
    MENU = auto()
    DECK_SELECT = auto()
    GAME = auto()
    DECK_BUILDER = auto()


SlotType = Literal[
    "oshi", "center", "collab",
    "back_0", "back_1", "back_2", "back_3", "back_4",
    "archive", "main_deck", "cheer_deck", "life", "holo_power", "support_in_effect"
]
PileType = Literal["main_deck", "cheer_deck", "life", "holo_power", "archive", "support_in_effect"]


@dataclass
class BoardClickResult:
    """Result of clicking on the board area."""
    slot: SlotType
    is_opponent: bool
    zone: PlayerZone

    # For card clicks
    card: Optional[Card] = None
    attached_cheers: list[Card] = field(default_factory=list)
    back_index: Optional[int] = None  # for back row cards
    resting: bool = False  # for back row cards
    face_up: bool = True  # for holomem slots

    # For pile clicks
    pile: Optional[list[Card]] = None
    pile_name: Optional[PileType] = None

    @property
    def is_card(self) -> bool:
        """True if this click result represents a card."""
        return self.card is not None

    @property
    def is_pile(self) -> bool:
        """True if this click result represents a face-down pile."""
        return self.pile_name is not None


class GameDisplay:
    # layout constants
    WINDOW_SIZE_X = 1920
    WINDOW_SIZE_Y = 1080
    BOARD_WIDTH = WINDOW_SIZE_Y
    BOARD_HALF_HEIGHT = BOARD_WIDTH // 2
    HAND_HEIGHT = 225
    HAND_CARD_WIDTH = 140
    HAND_PADDING = 15
    INFO_CARD_WIDTH = 240
    INFO_CARD_HEIGHT = 336

    # board zone card sizes (width, height)
    ZONE_CARD_SIZE = (114, 171)

    # color map for card colors (used for cheers, costs, etc.)
    COLOR_RGB_MAP = {
        "white": (180, 180, 180),
        "green": (0, 140, 0),
        "red": (180, 0, 0),
        "blue": (0, 60, 180),
        "purple": (120, 0, 160),
        "yellow": (180, 160, 0),
        "neutral": (80, 80, 80),
    }

    # zone positions relative to player's half (x, y, width, height)
    # y=0 is top of player's board half
    ZONE_LIFE = (56, 45, 114, 171)
    ZONE_CHEER_DECK = (31, 345, 114, 171)
    ZONE_SUPPORT_EFFECT = (200, 345, 114, 171)  # right of cheer deck, face-up
    ZONE_COLLAB = (293, 54, 114, 171)
    ZONE_CENTER = (498, 54, 114, 171)
    ZONE_OSHI = (712, 57, 114, 171)
    ZONE_BACK = (445, 368, 342, 100)  # area for up to 6 back holomems
    ZONE_HOLO_POWER = (911, -1, 114, 171)
    ZONE_DECK = (935, 165, 114, 171)
    ZONE_ARCHIVE = (935, 348, 114, 171)

    def __init__(self, engine: GameEngine, fps: int):
        if fps <= 0:
            raise ValueError("nonpositive fps")
        self.engine = engine
        self.width = self.WINDOW_SIZE_X
        self.height = self.WINDOW_SIZE_Y
        self.lang = engine.player.lang
        self.fps = fps

        # load locale
        self._load_locale()

        # ui state only
        self.selected_card: Optional[Card] = None
        self.selected_card_hidden: bool = False  # True if opponent's face-down card
        self.selected_pile: Optional[PileType] = None  # "main_deck", "cheer_deck", "life", "holo_power"
        self.selected_pile_cards: Optional[list[Card]] = None  # reference to the selected pile
        self._show_enlarged_card: bool = False
        self._turn_button_rect: Optional[pygame.Rect] = None

        # game state
        self._state: GameState = GameState.MENU
        self._main_menu: Optional[MainMenu] = None
        self._deck_builder: Optional[DeckBuilder] = None
        self._deck_selector: Optional[DeckSelector] = None

        # calculated dimensions
        self.panel_width = self.width - self.BOARD_WIDTH
        self.info_panel_height = self.height - self.HAND_HEIGHT

        # cached surfaces (loaded once)
        self._board_image: Optional[pygame.Surface] = None
        self._card_back: Optional[pygame.Surface] = None
        self._cheer_back: Optional[pygame.Surface] = None
        self._card_image_cache: dict[str, pygame.Surface] = {}
        self._font: Optional[pygame.font.Font] = None
        self._small_font: Optional[pygame.font.Font] = None

        # Card info panel (initialized after pygame.init in _load_assets)
        self._card_info_panel: Optional[CardInfoPanel] = None

        # Deck action dropdown state
        self._deck_dropdown_open: bool = False
        self._deck_dropdown_zone: Optional[PlayerZone] = None
        self._deck_dropdown_pos: tuple[int, int] = (0, 0)
        self._deck_dropdown_input_active: bool = False
        self._deck_dropdown_input_text: str = ""
        self._deck_dropdown_draw1_rect: Optional[pygame.Rect] = None
        self._deck_dropdown_input_rect: Optional[pygame.Rect] = None
        self._deck_dropdown_confirm_rect: Optional[pygame.Rect] = None
        self._deck_dropdown_holopower_rect: Optional[pygame.Rect] = None

        # Hand card context menu state
        self._hand_menu_open: bool = False
        self._hand_menu_pos: tuple[int, int] = (0, 0)
        self._hand_menu_card: Optional[Card] = None
        self._hand_menu_faceup_rect: Optional[pygame.Rect] = None
        self._hand_menu_facedown_rect: Optional[pygame.Rect] = None
        self._hand_menu_to_deck_rect: Optional[pygame.Rect] = None
        self._hand_menu_all_to_deck_rect: Optional[pygame.Rect] = None
        self._hand_menu_archive_rect: Optional[pygame.Rect] = None
        self._hand_menu_play_rect: Optional[pygame.Rect] = None

        # Placement mode state
        self._placement_mode: bool = False
        self._placement_face_up: bool = True
        self._placement_card: Optional[Card] = None

        # Bloom mode state
        self._bloom_mode: bool = False
        self._bloom_card: Optional[Card] = None
        self._hand_menu_bloom_rect: Optional[pygame.Rect] = None

        # Board card context menu state
        self._board_menu_open: bool = False
        self._board_menu_pos: tuple[int, int] = (0, 0)
        self._board_menu_slot: Optional[str] = None
        self._board_menu_zone: Optional[PlayerZone] = None
        self._board_menu_move_rect: Optional[pygame.Rect] = None
        self._board_menu_archive_rect: Optional[pygame.Rect] = None
        self._board_menu_hand_rect: Optional[pygame.Rect] = None
        self._board_menu_flip_rect: Optional[pygame.Rect] = None
        self._board_menu_stack_rect: Optional[pygame.Rect] = None

        # Stack submenu state
        self._stack_menu_open: bool = False
        self._stack_menu_pos: tuple[int, int] = (0, 0)
        self._stack_menu_cards: list = []
        self._stack_menu_rects: list[pygame.Rect] = []

        # Move mode state
        self._move_mode: bool = False
        self._move_source_slot: Optional[str] = None
        self._move_source_zone: Optional[PlayerZone] = None

        # Cheer deck menu state
        self._cheer_menu_open: bool = False
        self._cheer_menu_pos: tuple[int, int] = (0, 0)
        self._cheer_menu_holomem_rect: Optional[pygame.Rect] = None
        self._cheer_menu_life_rect: Optional[pygame.Rect] = None
        self._cheer_menu_view_rect: Optional[pygame.Rect] = None

        # Cheer attachment mode state
        self._cheer_mode: bool = False
        self._cheer_card: Optional[Card] = None

        # Support in effect menu state
        self._support_menu_open: bool = False
        self._support_menu_pos: tuple[int, int] = (0, 0)
        self._support_menu_cards: list = []
        self._support_menu_is_opponent: bool = False
        self._support_menu_view_rect: Optional[pygame.Rect] = None
        self._support_menu_archive_rect: Optional[pygame.Rect] = None
        self._support_menu_attach_rect: Optional[pygame.Rect] = None
        # Support submenu state (card selection)
        self._support_submenu_open: bool = False
        self._support_submenu_action: str = ""  # "view", "archive", or "attach"
        self._support_submenu_rects: list[pygame.Rect] = []

        # Support attachment mode state
        self._support_attach_mode: bool = False
        self._support_attach_card: Optional[Card] = None

        # holo Power menu
        self._holo_power_menu_open: bool = False
        self._holo_power_menu_pos: tuple[int, int] = (0, 0)
        self._holo_power_menu_archive_rect: Optional[pygame.Rect] = None
        self._holo_power_menu_input_active: bool = False
        self._holo_power_menu_input_text: str = ""
        self._holo_power_menu_input_rect: Optional[pygame.Rect] = None
        self._holo_power_menu_confirm_rect: Optional[pygame.Rect] = None

    def _load_locale(self):
        """Load locale file based on current language."""
        locale_path = os.path.join(ROOT_DIR, "src", "ui", f"{self.lang.lower()}_locale.json")
        with open(locale_path, 'r', encoding='utf-8') as f:
            self._locale: dict[str, str] = json.load(f)

    def _update_language(self):
        """Update language from current player and reload locale if changed."""
        new_lang = self.engine.player.lang
        if new_lang != self.lang:
            self.lang = new_lang
            self._load_locale()
            if self._card_info_panel:
                self._card_info_panel.set_language(new_lang)

    def _t(self, key: str, **kwargs) -> str:
        """Get localized text with optional format arguments."""
        text = self._locale.get(key, key)
        if kwargs:
            text = text.format(**kwargs)
        return text

    def _load_assets(self):
        """Load images and fonts once."""
        # load board image
        board_path = os.path.join(ROOT_DIR, "data", "other_images", f"{self.lang}_board.jpg")
        self._board_image = pygame.image.load(board_path).convert_alpha()

        # load card back images
        card_back_path = os.path.join(ROOT_DIR, "data", "other_images", "card_back.png")
        cheer_back_path = os.path.join(ROOT_DIR, "data", "other_images", "cheer_back.png")
        self._card_back = pygame.image.load(card_back_path).convert_alpha()
        self._cheer_back = pygame.image.load(cheer_back_path).convert_alpha()

        # initialize fonts - meiryo supports both Japanese and English characters
        pygame.font.init()
        self._font_name = "Meiryo"
        self._font_size = 40
        self._small_font_size = 28
        self._font = pygame.font.SysFont(self._font_name, self._font_size)
        self._small_font = pygame.font.SysFont(self._font_name, self._small_font_size)

        # initialize card info panel for embedded mode
        self._card_info_panel = CardInfoPanel(
            lang=self.lang,
            panel_x=self.BOARD_WIDTH,
            panel_y=0,
            panel_width=self.panel_width,
            panel_height=self.info_panel_height,
            card_width=self.INFO_CARD_WIDTH,
            card_height=self.INFO_CARD_HEIGHT
        )

    def _split_text_for_wrap(self, text: str) -> list[str]:
        """Split text into wrappable units (words for English, characters for Japanese)."""
        units = []
        current_word = []

        for char in text:
            # newline - flush current word and add newline marker
            if char == '\n':
                if current_word:
                    units.append(''.join(current_word))
                    current_word = []
                units.append('\n')
            # check if character is CJK (Japanese/Chinese/Korean)
            elif '\u4e00' <= char <= '\u9fff' or \
                 '\u3040' <= char <= '\u309f' or \
                 '\u30a0' <= char <= '\u30ff' or \
                 '\uff00' <= char <= '\uffef':
                # CJK character - flush current word and add char separately
                if current_word:
                    units.append(''.join(current_word))
                    current_word = []
                units.append(char)
            elif char == ' ':
                # space - flush current word
                if current_word:
                    units.append(''.join(current_word))
                    current_word = []
                units.append(' ')
            else:
                # regular character - add to current word
                current_word.append(char)

        if current_word:
            units.append(''.join(current_word))

        return units


    def _get_card_image(self, card: Card, width: int, height: int) -> Optional[pygame.Surface]:
        """Load and cache a scaled card image."""
        card_id = card.data.get("id", "")
        cache_key = f"{card_id}_{card.rarity}_{card.cardset}_{card.image_lang}_{width}_{height}"

        if cache_key in self._card_image_cache:
            return self._card_image_cache[cache_key]

        img_path = card.get_image(self.lang)   # fall back to player language if not found
        if img_path and os.path.exists(img_path):
            img = pygame.image.load(img_path).convert_alpha()
            scaled = pygame.transform.scale(img, (width, height))
            self._card_image_cache[cache_key] = scaled
            return scaled


    def _draw_card_back(self, screen: pygame.Surface, x: int, y: int,
                         width: int, height: int, is_cheer: bool = False,
                         sideways: bool = False, upsidedown: bool = False):
        """Draw a face-down card (card back image)."""
        back_img = self._cheer_back if is_cheer else self._card_back
        if sideways and upsidedown:
            # scale to rotated dimensions, then rotate 270 degrees
            scaled = pygame.transform.scale(back_img, (height, width))
            rotated = pygame.transform.rotate(scaled, 270)
            screen.blit(rotated, (x, y))
        elif sideways:
            # scale to rotated dimensions, then rotate 90 degrees
            scaled = pygame.transform.scale(back_img, (height, width))
            rotated = pygame.transform.rotate(scaled, 90)
            screen.blit(rotated, (x, y))
        elif upsidedown:
            # scale to original dimensions, then rotate 180 degrees
            scaled = pygame.transform.scale(back_img, (width, height))
            rotated = pygame.transform.rotate(scaled, 180)
            screen.blit(rotated, (x, y))
        else:
            scaled = pygame.transform.scale(back_img, (width, height))
            screen.blit(scaled, (x, y))

    def _transform_zone_pos(self, zone_rect: tuple, y_base: int, flipped: bool) -> tuple:
        """Transform zone position for player or opponent half."""
        zx, zy, zw, zh = zone_rect
        if flipped:
            zx = self.BOARD_WIDTH - zx - zw
            zy = self.BOARD_HALF_HEIGHT - zy - zh
        return (zx, y_base + zy, zw, zh)

    def _draw_pile_with_count(self, screen: pygame.Surface, cards: list,
                               x: int, y: int, width: int, height: int,
                               face_down: bool = True, is_cheer: bool = False,
                               sideways: bool = False, upsidedown: bool = False):
        """Draw a pile of cards with count overlay."""
        if not cards:
            return

        selected = False
        if face_down:
            self._draw_card_back(screen, x, y, width, height, is_cheer, sideways, upsidedown)
            # check if this pile is selected (by reference)
            if cards is self.selected_pile_cards:
                selected = True
        else:
            # show top card face-up
            top_card = cards[-1]
            if sideways and upsidedown:
                card_img = self._get_card_image(top_card, height, width)
                if card_img:
                    rotated = pygame.transform.rotate(card_img, 270)
                    screen.blit(rotated, (x, y))
                else:
                    self._draw_card_back(screen, x, y, width, height, is_cheer, sideways, upsidedown)
            if sideways:
                card_img = self._get_card_image(top_card, height, width)
                if card_img:
                    rotated = pygame.transform.rotate(card_img, 90)
                    screen.blit(rotated, (x, y))
                else:
                    self._draw_card_back(screen, x, y, width, height, is_cheer, sideways, upsidedown)
            elif upsidedown:
                card_img = self._get_card_image(top_card, width, height)
                if card_img:
                    rotated = pygame.transform.rotate(card_img, 180)
                    screen.blit(rotated, (x, y))
                else:
                    self._draw_card_back(screen, x, y, width, height, is_cheer, sideways, upsidedown)
            else:
                card_img = self._get_card_image(top_card, width, height)
                if card_img:
                    screen.blit(card_img, (x, y))
                else:
                    self._draw_card_back(screen, x, y, width, height)

            # highlight if this pile or top card is selected
            if cards is self.selected_pile_cards or top_card is self.selected_card:
                selected = True

        # highlight selected pile/card
        if selected:
            highlight_rect = pygame.Rect(x - 2, y - 2, width + 4, height + 4)
            pygame.draw.rect(screen, (255, 200, 0), highlight_rect, 3)

        # draw count if more than 1
        if len(cards) > 1:
            count_font = pygame.font.SysFont(self._font_name, 24)
            count_text = count_font.render(str(len(cards)), True, (255, 255, 255))
            # background circle for count
            count_x = x + width - 12
            count_y = y + height - 12
            pygame.draw.circle(screen, (0, 0, 0), (count_x, count_y), 15)
            text_rect = count_text.get_rect(center=(count_x, count_y))
            screen.blit(count_text, text_rect)

    def _draw_holomem_slot(self, screen: pygame.Surface, slot: dict | None,
                           x: int, y: int, width: int, height: int, is_player: bool, resting: bool = False):
        """Draw a holomem in a stage slot with attached cheers."""
        if slot is None:
            return

        card = slot.get("card")
        if card is None:
            return

        face_up = slot.get("face_up", True)

        if face_up:
            card_img = self._get_card_image(card, width, height)
            if card_img:
                if is_player:
                    screen.blit(card_img, (x, y))
                else:
                    screen.blit(pygame.transform.rotate(card_img, 180), (x, y))
            else:
                self._draw_card_back(screen, x, y, width, height, upsidedown=not is_player)
        else:
            # Draw card back for face-down cards
            self._draw_card_back(screen, x, y, width, height, upsidedown=not is_player)

        # highlight selected card
        if card is self.selected_card:
            highlight_rect = pygame.Rect(x - 2, y - 2, width + 4, height + 4)
            pygame.draw.rect(screen, (255, 200, 0), highlight_rect, 3)
        # highlight valid bloom targets in pink (only for player's cards)
        elif self._bloom_mode and is_player and self._can_bloom_onto(slot):
            highlight_rect = pygame.Rect(x - 2, y - 2, width + 4, height + 4)
            pygame.draw.rect(screen, (255, 100, 150), highlight_rect, 3)
        # highlight valid cheer targets in orange (only for player's cards)
        elif self._cheer_mode and is_player and slot is not None:
            highlight_rect = pygame.Rect(x - 2, y - 2, width + 4, height + 4)
            pygame.draw.rect(screen, (255, 180, 100), highlight_rect, 3)
        # highlight valid support attachment targets in green (only for player's cards)
        elif self._support_attach_mode and is_player and slot is not None:
            from src.backend.board import PlayerZone
            if self._support_attach_card and PlayerZone.can_attach_support(slot, self._support_attach_card):
                highlight_rect = pygame.Rect(x - 2, y - 2, width + 4, height + 4)
                pygame.draw.rect(screen, (100, 255, 100), highlight_rect, 3)

        # draw resting indicator (dimmed overlay)
        if resting:
            overlay = pygame.Surface((width, height), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 100))
            screen.blit(overlay, (x, y))
            # resting indicator
            rest_text = render_text_fit(self._locale["resting"], self.ZONE_CARD_SIZE[0] - 15, self._font_name, self._small_font_size, (255, 255, 255))
            if is_player:
                screen.blit(rest_text, (x + 12, y + 30))
            else:
                screen.blit(rest_text, (x + 12, y + 30))

        # draw attached cheers as colored circles at bottom of card
        attached = slot.get("attached_cheers", [])
        if attached:
            circle_radius = 10
            circle_y = y + height - circle_radius - 4  # 4px from bottom edge
            padding = 3
            available_width = width - 2 * padding

            num_cheers = len(attached)
            if num_cheers <= 3:
                # no overlap - center the circles
                spacing = 23  # center-to-center
                total_width = (num_cheers - 1) * spacing
                start_x = x + width // 2 - total_width // 2
            else:
                # overlap circles
                start_x = x + padding + circle_radius
                spacing = (available_width - 2 * circle_radius) // (num_cheers - 1)

            for i, cheer in enumerate(attached):
                circle_x = start_x + i * spacing
                cheer_color = cheer.data.get("color", "white")
                rgb = self.COLOR_RGB_MAP.get(cheer_color, (180, 180, 180))
                pygame.draw.circle(screen, rgb, (circle_x, circle_y), circle_radius)
                pygame.draw.circle(screen, (60, 60, 60), (circle_x, circle_y), circle_radius, 2)

        # draw attached supports as small squares at top of card
        attached_supports = slot.get("attached_supports", [])
        if attached_supports:
            square_size = 14
            square_y = y + 4  # 4px from top edge
            padding = 3

            # Color map for support subtypes
            support_colors = {
                "tool": (100, 100, 200),    # blue
                "mascot": (200, 150, 50),   # gold
                "fan": (200, 100, 150),     # pink
            }

            num_supports = len(attached_supports)
            spacing = square_size + 4
            total_width = num_supports * square_size + (num_supports - 1) * 4
            start_x = x + width // 2 - total_width // 2

            for i, support in enumerate(attached_supports):
                square_x = start_x + i * spacing
                subtype = support.data.get("subtype", "")
                rgb = support_colors.get(subtype, (150, 150, 150))
                rect = pygame.Rect(square_x, square_y, square_size, square_size)
                pygame.draw.rect(screen, rgb, rect)
                pygame.draw.rect(screen, (60, 60, 60), rect, 2)

    def _draw_back_row(self, screen: pygame.Surface, back_slots: list,
                       zone_x: int, zone_y: int, zone_width: int, zone_height: int, is_player: bool):
        """Draw the back row holomems with overlap if needed."""
        # filter out empty slots
        filled_slots = [(i, slot) for i, slot in enumerate(back_slots) if slot is not None]
        if not filled_slots:
            return

        card_width, card_height = self.ZONE_CARD_SIZE
        num_cards = len(filled_slots)
        max_no_overlap = 3

        # Use consistent max width (3 cards) for all cases
        max_width = max_no_overlap * card_width
        if num_cards <= max_no_overlap:
            # no overlap needed - center the cards
            total_width = num_cards * card_width
            start_x = zone_x + (zone_width - total_width) // 2
            spacing = card_width
        else:
            # overlap cards within max_width, centered in zone
            start_x = zone_x + (zone_width - max_width) // 2
            spacing = (max_width - card_width) // (num_cards - 1) if num_cards > 1 else 0

        card_y = zone_y + (zone_height - card_height) // 2
        for idx, (slot_idx, slot) in enumerate(filled_slots):
            card_x = start_x + idx * spacing
            resting = slot.get("resting", False)
            self._draw_holomem_slot(screen, slot, card_x, card_y, card_width, card_height, is_player, resting)

    def _draw_player_zones(self, screen: pygame.Surface, zone, y_base: int, flipped: bool = False):
        """Draw all zones for one player."""
        small_w, small_h = self.ZONE_CARD_SIZE
        med_w, med_h = self.ZONE_CARD_SIZE

        def get_pos(zone_rect):
            """Convert zone position, flipping if needed for opponent."""
            zx, zy, zw, zh = zone_rect
            if flipped:
                # flip horizontally and vertically
                zx = self.BOARD_WIDTH - zx - zw
                zy = self.BOARD_HALF_HEIGHT - zy - zh
            return zx, y_base + zy, zw, zh

        # face-down piles
        # life and holo_power are displayed sideways (rotated 90 degrees)
        lx, ly, lw, lh = get_pos(self.ZONE_LIFE)
        self._draw_pile_with_count(screen, zone.life, lx + (lw - small_h) // 2,
                                   ly + (lh - small_w) // 2, small_h, small_w, face_down=True, is_cheer=True,
                                   sideways=True, upsidedown=flipped)

        cx, cy, cw, ch = get_pos(self.ZONE_CHEER_DECK)
        self._draw_pile_with_count(screen, zone.cheer_deck, cx + (cw - small_w) // 2,
                                   cy + (ch - small_h) // 2, small_w, small_h, face_down=True, is_cheer=True,
                                   upsidedown=flipped)

        # support in effect (face-up)
        sx, sy, sw, sh = get_pos(self.ZONE_SUPPORT_EFFECT)
        self._draw_pile_with_count(screen, zone.support_in_effect, sx + (sw - small_w) // 2,
                                   sy + (sh - small_h) // 2, small_w, small_h, face_down=False, upsidedown=flipped)

        dx, dy, dw, dh = get_pos(self.ZONE_DECK)
        self._draw_pile_with_count(screen, zone.main_deck, dx + (dw - small_w) // 2,
                                   dy + (dh - small_h) // 2, small_w, small_h, face_down=True, upsidedown=flipped)

        hx, hy, hw, hh = get_pos(self.ZONE_HOLO_POWER)
        self._draw_pile_with_count(screen, zone.holo_power, hx + (hw - small_h) // 2,
                                   hy + (hh - small_w) // 2, small_h, small_w, face_down=True,
                                   sideways=True, upsidedown=flipped)

        # archive (face-up)
        ax, ay, aw, ah = get_pos(self.ZONE_ARCHIVE)
        self._draw_pile_with_count(screen, zone.archive, ax + (aw - small_w) // 2,
                                   ay + (ah - small_h) // 2, small_w, small_h, face_down=False, upsidedown=flipped)

        # stage positions
        collab_x, collab_y, collab_w, collab_h = get_pos(self.ZONE_COLLAB)
        self._draw_holomem_slot(screen, zone.collab,
                                collab_x + (collab_w - med_w) // 2,
                                collab_y + (collab_h - med_h) // 2, med_w, med_h, not flipped)

        center_x, center_y, center_w, center_h = get_pos(self.ZONE_CENTER)
        self._draw_holomem_slot(screen, zone.center,
                                center_x + (center_w - med_w) // 2,
                                center_y + (center_h - med_h) // 2, med_w, med_h, not flipped)

        # oshi (no attached cheers, just show the card)
        oshi_x, oshi_y, oshi_w, oshi_h = get_pos(self.ZONE_OSHI)
        if zone.oshi:
            oshi_img = self._get_card_image(zone.oshi, med_w, med_h)
            draw_x = oshi_x + (oshi_w - med_w) // 2
            draw_y = oshi_y + (oshi_h - med_h) // 2
            if oshi_img:
                if flipped:
                    screen.blit(pygame.transform.rotate(oshi_img, 180), (draw_x, draw_y))
                else:
                    screen.blit(oshi_img, (draw_x, draw_y))
            # highlight selected oshi
            if zone.oshi is self.selected_card:
                highlight_rect = pygame.Rect(draw_x - 2, draw_y - 2, med_w + 4, med_h + 4)
                pygame.draw.rect(screen, (255, 200, 0), highlight_rect, 3)

        # back row
        back_x, back_y, back_w, back_h = get_pos(self.ZONE_BACK)
        self._draw_back_row(screen, zone.back, back_x, back_y, back_w, back_h, not flipped)

    def _draw_board(self, screen: pygame.Surface):
        """Draw the game board on the left side."""
        board_half_height = self.height // 2
        scaled_board = pygame.transform.scale(self._board_image, (self.BOARD_WIDTH, board_half_height))

        # opponent board (flipped)
        flipped_board = pygame.transform.flip(scaled_board, True, True)
        screen.blit(flipped_board, (0, 0))

        # player board
        screen.blit(scaled_board, (0, board_half_height))

        # draw zones
        board = self.engine.board
        self._draw_player_zones(screen, board.opponent_zone, 0, flipped=True)
        self._draw_player_zones(screen, board.player_zone, board_half_height, flipped=False)

        # draw turn button and indicator
        self._draw_turn_button(screen)
        self._draw_turn_indicator(screen)

    def _draw_turn_indicator(self, screen: pygame.Surface):
        """Draw a turn indicator label next to the current player's main deck."""
        is_player_turn = self.engine.current_turn is self.engine.player

        # get deck zone position
        deck_x, deck_y, deck_w, deck_h = self.ZONE_DECK

        text = render_text_fit(self._t("turn_indicator"), 100, self._font_name, self._small_font_size, (120, 114, 85))

        if is_player_turn:
            # player's deck: indicator to the left
            y_base = self.BOARD_HALF_HEIGHT
            indicator_x = deck_x - 20
            indicator_y = y_base + deck_y + deck_h // 2 + 30
            text_rect = text.get_rect(midright=(indicator_x, indicator_y))
        else:
            # opponent's deck (flipped): indicator to the right
            flipped_x = self.BOARD_WIDTH - deck_x - deck_w
            indicator_x = flipped_x + deck_w + 20
            indicator_y = (self.BOARD_HALF_HEIGHT - deck_y - deck_h) + deck_h // 2 - 30
            text_rect = text.get_rect(midleft=(indicator_x, indicator_y))

        # draw ellipse background
        padding_x = 10
        padding_y = 5
        ellipse_rect = text_rect.inflate(padding_x * 2, padding_y * 2)
        pygame.draw.ellipse(screen, (24, 20, 10), ellipse_rect)
        pygame.draw.ellipse(screen, (0, 0, 0), ellipse_rect, 2)

        screen.blit(text, text_rect)

    def _draw_turn_button(self, screen: pygame.Surface):
        """Draw the turn switch button at the center of the board."""
        button_width = 120
        button_height = 40
        button_x = (self.BOARD_WIDTH - button_width) // 2
        button_y = self.BOARD_HALF_HEIGHT - button_height // 2

        self._turn_button_rect = pygame.Rect(button_x, button_y, button_width, button_height)

        # draw button background and border
        pygame.draw.rect(screen, (60, 60, 60), self._turn_button_rect)
        pygame.draw.rect(screen, (200, 200, 200), self._turn_button_rect, 2)

        # draw button text
        text = render_text_fit(self._t("turn_end"), button_width - 10, self._font_name, self._small_font_size, (255, 255, 255))
        text_rect = text.get_rect(center=self._turn_button_rect.center)
        screen.blit(text, text_rect)

    def _draw_pile_info_panel(self, screen: pygame.Surface, panel_x: int):
        """Draw info panel content for a selected pile."""
        is_cheer = self.selected_pile in ("cheer_deck", "life")  # archive, main_deck, holo_power use regular card back

        y_offset = 10

        # Draw card back image
        back_img = self._cheer_back if is_cheer else self._card_back
        scaled_back = pygame.transform.scale(back_img, (self.INFO_CARD_WIDTH, self.INFO_CARD_HEIGHT))
        screen.blit(scaled_back, (panel_x + 10, y_offset))

        # Info area to the right of card back
        info_x = panel_x + self.INFO_CARD_WIDTH + 20
        text_max_width = self.panel_width - self.INFO_CARD_WIDTH - 30

        # Pile name
        pile_name = self._t(f"pile_{self.selected_pile}")
        name_text = render_text_fit(pile_name, text_max_width, self._font_name, self._font_size, (0, 0, 0))
        screen.blit(name_text, (info_x, y_offset))
        y_offset += 50

        # Card count
        count_text = self._t("pile_count", count=len(self.selected_pile_cards))
        count_surface = render_text_fit(count_text, text_max_width, self._font_name, self._small_font_size, (80, 80, 80))
        screen.blit(count_surface, (info_x, y_offset))

    def _draw_info_panel(self, screen: pygame.Surface):
        """Draw the info panel showing selected card details."""
        panel_x = self.BOARD_WIDTH
        panel_rect = pygame.Rect(panel_x, 0, self.panel_width, self.info_panel_height)

        # background
        pygame.draw.rect(screen, (240, 240, 240), panel_rect)
        pygame.draw.rect(screen, (200, 200, 200), panel_rect, 2)

        if self.selected_card is None and self.selected_pile is None:
            # no card or pile selected
            text = render_text_fit(self._t("select_card"), self.panel_width - 20, self._font_name, self._font_size, (128, 128, 128))
            text_rect = text.get_rect(center=(panel_x + self.panel_width // 2, self.info_panel_height // 2))
            screen.blit(text, text_rect)
            return

        # For face-down piles E(except support_in_effect), show pile info
        if self.selected_pile is not None and self.selected_pile != "support_in_effect":
            self._draw_pile_info_panel(screen, panel_x)
            return

        # If card is hidden (opponent's face-down card), show limited info
        if self.selected_card_hidden:
            y_offset = 10
            # Draw card back image
            scaled_back = pygame.transform.scale(self._card_back, (self.INFO_CARD_WIDTH, self.INFO_CARD_HEIGHT))
            screen.blit(scaled_back, (panel_x + 10, y_offset))
            self._info_card_rect = pygame.Rect(panel_x + 10, y_offset, self.INFO_CARD_WIDTH, self.INFO_CARD_HEIGHT)

            # Info area to the right of card back
            info_x = panel_x + self.INFO_CARD_WIDTH + 20
            text_max_width = self.panel_width - self.INFO_CARD_WIDTH - 30

            # Just show "Holomem"
            name_text = render_text_fit(self._t("type_holomem"), text_max_width, self._font_name, self._font_size, (0, 0, 0))
            screen.blit(name_text, (info_x, y_offset))
            return

        # Draw card content using CardInfoPanel
        self._card_info_panel.draw_embedded(screen, self.selected_card)
        self._info_card_rect = self._card_info_panel.get_card_rect()

    def _draw_hand(self, screen: pygame.Surface):
        """Draw the player's hand at the bottom right."""
        hand_y = self.info_panel_height
        hand_rect = pygame.Rect(self.BOARD_WIDTH, hand_y, self.panel_width, self.HAND_HEIGHT)

        # background
        pygame.draw.rect(screen, (220, 220, 230), hand_rect)
        pygame.draw.rect(screen, (180, 180, 190), hand_rect, 2)

        if not self.engine.player.hand:
            text = self._small_font.render(self._t("hand_empty"), True, (128, 128, 128))
            text_rect = text.get_rect(center=(self.BOARD_WIDTH + self.panel_width // 2, hand_y + self.HAND_HEIGHT // 2))
            screen.blit(text, text_rect)
            return

        # calculate card dimensions (fit 6 cards)
        card_height = self.HAND_HEIGHT - 2 * self.HAND_PADDING
        card_width = int(card_height * 400 / 559)  # Maintain aspect ratio

        # calculate spacing
        num_cards = len(self.engine.player.hand)
        total_cards_width = num_cards * card_width
        available_width = self.panel_width - 2 * self.HAND_PADDING

        if total_cards_width <= available_width:
            # cards fit without overlap - center them
            start_x = self.BOARD_WIDTH + self.HAND_PADDING + (available_width - total_cards_width) // 2
            spacing = card_width
        else:
            # overlap cards
            start_x = self.BOARD_WIDTH + self.HAND_PADDING
            spacing = (available_width - card_width) // (num_cards - 1) if num_cards > 1 else 0

        # draw each card
        for i, card in enumerate(self.engine.player.hand):
            card_x = start_x + i * spacing
            card_y = hand_y + self.HAND_PADDING

            # get card image or draw card back as placeholder
            card_img = self._get_card_image(card, card_width, card_height)
            if card_img:
                screen.blit(card_img, (card_x, card_y))
            else:
                self._draw_card_back(screen, card_x, card_y, card_width, card_height)

            # highlight selected card
            if card is self.selected_card:
                highlight_rect = pygame.Rect(card_x - 2, card_y - 2, card_width + 4, card_height + 4)
                pygame.draw.rect(screen, (255, 200, 0), highlight_rect, 3)

    def _draw_enlarged_card(self, screen: pygame.Surface):
        """Draw the enlarged card overlay."""
        if not self._show_enlarged_card or self.selected_card is None:
            return

        # dim background
        overlay = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        screen.blit(overlay, (0, 0))

        # calculate enlarged size (fit within screen with padding)
        padding = 40
        max_width = self.width - 2 * padding
        max_height = self.height - 2 * padding

        # card aspect ratio is 400:559
        card_ratio = 400 / 559
        if max_width / max_height > card_ratio:
            # height is the constraint
            enlarged_height = max_height
            enlarged_width = int(enlarged_height * card_ratio)
        else:
            # width is the constraint
            enlarged_width = max_width
            enlarged_height = int(enlarged_width / card_ratio)

        # get enlarged card image
        card_img = self._get_card_image(self.selected_card, enlarged_width, enlarged_height)
        card_x = (self.width - enlarged_width) // 2
        card_y = (self.height - enlarged_height) // 2
        self._enlarged_card_rect = pygame.Rect(card_x, card_y, enlarged_width, enlarged_height)

        if card_img:
            screen.blit(card_img, (card_x, card_y))
        else:
            # show card back as placeholder
            self._draw_card_back(screen, card_x, card_y, enlarged_width, enlarged_height)

    def _draw_cards_from_deck(self, count: int):
        """Draw cards from player's main deck to hand."""
        if self._deck_dropdown_zone is None:
            return
        zone = self._deck_dropdown_zone
        player = self.engine.player
        for _ in range(count):
            if zone.main_deck:
                card = zone.main_deck.pop(0)
                player.hand.append(card)

    def _move_deck_to_holo_power(self):
        """Move top card from main deck to holo power."""
        if self._deck_dropdown_zone is None:
            return
        zone = self._deck_dropdown_zone
        if zone.main_deck:
            card = zone.main_deck.pop(0)
            zone.holo_power.append(card)

    def _open_deck_dropdown(self, pos: tuple[int, int], zone: PlayerZone):
        """Open the deck action dropdown at the given position."""
        self._deck_dropdown_open = True
        self._deck_dropdown_zone = zone
        self._deck_dropdown_pos = pos
        self._deck_dropdown_input_active = False
        self._deck_dropdown_input_text = ""

    def _close_deck_dropdown(self):
        """Close the deck action dropdown."""
        self._deck_dropdown_open = False
        self._deck_dropdown_zone = None
        self._deck_dropdown_input_active = False
        self._deck_dropdown_input_text = ""
        pygame.key.stop_text_input()

    def _draw_deck_dropdown(self, screen: pygame.Surface):
        """Draw the deck action dropdown menu."""
        if not self._deck_dropdown_open:
            return

        x, y = self._deck_dropdown_pos
        width = 160
        row_height = 36
        padding = 5

        # Background
        dropdown_height = row_height * 3 + padding * 4
        dropdown_rect = pygame.Rect(x, y, width, dropdown_height)
        pygame.draw.rect(screen, (50, 50, 60), dropdown_rect)
        pygame.draw.rect(screen, (90, 90, 100), dropdown_rect, 2)

        # "Draw 1" button
        self._deck_dropdown_draw1_rect = pygame.Rect(x + padding, y + padding, width - padding * 2, row_height)
        pygame.draw.rect(screen, (70, 70, 80), self._deck_dropdown_draw1_rect)
        pygame.draw.rect(screen, (100, 100, 110), self._deck_dropdown_draw1_rect, 1)
        draw1_text = render_text_fit(self._t("draw_1"), width - padding * 4, self._font_name, 24, (255, 255, 255))
        text_rect = draw1_text.get_rect(center=self._deck_dropdown_draw1_rect.center)
        screen.blit(draw1_text, text_rect)

        # "Draw N" row: label + input + OK button
        row_y = y + padding * 2 + row_height
        label_width = 45
        input_width = 50
        button_width = 40

        # Label
        draw_label = render_text_fit(self._t("draw_n"), label_width, self._font_name, 20, (200, 200, 200))
        screen.blit(draw_label, (x + padding + 2, row_y + (row_height - draw_label.get_height()) // 2))

        # Input field
        input_x = x + padding + label_width + 5
        self._deck_dropdown_input_rect = pygame.Rect(input_x, row_y + 2, input_width, row_height - 4)
        input_bg_color = (90, 90, 100) if self._deck_dropdown_input_active else (60, 60, 70)
        pygame.draw.rect(screen, input_bg_color, self._deck_dropdown_input_rect)
        border_color = (150, 150, 200) if self._deck_dropdown_input_active else (80, 80, 90)
        pygame.draw.rect(screen, border_color, self._deck_dropdown_input_rect, 2)

        # Input text
        if self._deck_dropdown_input_text:
            input_text = render_text_fit(self._deck_dropdown_input_text, input_width - 8, self._font_name, 20, (255, 255, 255))
            input_text_rect = input_text.get_rect(center=self._deck_dropdown_input_rect.center)
            screen.blit(input_text, input_text_rect)

        # OK button
        ok_x = input_x + input_width + 5
        self._deck_dropdown_confirm_rect = pygame.Rect(ok_x, row_y + 2, button_width, row_height - 4)
        pygame.draw.rect(screen, (70, 100, 70), self._deck_dropdown_confirm_rect)
        pygame.draw.rect(screen, (100, 130, 100), self._deck_dropdown_confirm_rect, 1)
        ok_text = render_text_fit(self._t("draw_confirm"), button_width - 6, self._font_name, 18, (255, 255, 255))
        ok_rect = ok_text.get_rect(center=self._deck_dropdown_confirm_rect.center)
        screen.blit(ok_text, ok_rect)

        # "To Holo Power" button
        row3_y = y + padding * 3 + row_height * 2
        self._deck_dropdown_holopower_rect = pygame.Rect(x + padding, row3_y, width - padding * 2, row_height)
        pygame.draw.rect(screen, (80, 70, 90), self._deck_dropdown_holopower_rect)
        pygame.draw.rect(screen, (110, 100, 120), self._deck_dropdown_holopower_rect, 1)
        hp_text = render_text_fit(self._t("to_holo_power"), width - padding * 4, self._font_name, 24, (255, 255, 255))
        hp_rect = hp_text.get_rect(center=self._deck_dropdown_holopower_rect.center)
        screen.blit(hp_text, hp_rect)

    def _move_holo_power_to_archive(self, count: int):
        """Move top card from holo Power pile to archive."""
        if (not self.engine.board.player_zone
                or not self.engine.board.player_zone.holo_power
                or len(self.engine.board.player_zone.holo_power) < count):
            return
        zone = self.engine.board.player_zone
        for _ in range(count):
            card = zone.holo_power.pop(len(zone.holo_power) - 1)
            self.engine.board.player_zone.archive.append(card)

    def _open_holo_power_menu(self, pos: tuple[int, int]):
        """Open the holo Power context menu at the given position."""
        self._holo_power_menu_open = True
        self._holo_power_menu_pos = pos
        self._holo_power_menu_input_active = False
        self._holo_power_menu_input_text = ""

    def _close_holo_power_menu(self):
        """Close the holo Power context menu."""
        self._holo_power_menu_open = False
        self._holo_power_menu_pos = None
        self._holo_power_menu_input_active = False
        self._holo_power_menu_input_text = ""
        pygame.key.stop_text_input()

    def _draw_holo_power_menu(self, screen: pygame.Surface):
        """Draw the holo Power context menu."""
        if not self._holo_power_menu_open:
            return

        x, y = self._holo_power_menu_pos
        width = 200
        row_height = 36
        padding = 5

        # Background
        dropdown_height = row_height + padding * 2
        dropdown_rect = pygame.Rect(x, y, width, dropdown_height)
        pygame.draw.rect(screen, (50, 50, 60), dropdown_rect)
        pygame.draw.rect(screen, (90, 90, 100), dropdown_rect, 2)

        # "Archive N" row: label + input + OK button
        row_y = y + padding
        label_width = 85
        input_width = 50
        button_width = 40

        # Label
        draw_label = render_text_fit(self._t("power_archive"), label_width, self._font_name, 20, (200, 200, 200))
        screen.blit(draw_label, (x + padding + 2, row_y + (row_height - draw_label.get_height()) // 2))

        # Input field
        input_x = x + padding + label_width + 5
        self._holo_power_menu_input_rect = pygame.Rect(input_x, row_y + 2, input_width, row_height - 4)
        input_bg_color = (90, 90, 100) if self._holo_power_menu_input_active else (60, 60, 70)
        pygame.draw.rect(screen, input_bg_color, self._holo_power_menu_input_rect)
        border_color = (150, 150, 200) if self._holo_power_menu_input_active else (80, 80, 90)
        pygame.draw.rect(screen, border_color, self._holo_power_menu_input_rect, 2)

        # Input text
        if self._holo_power_menu_input_text:
            input_text = render_text_fit(self._holo_power_menu_input_text, input_width - 8, self._font_name, 20, (255, 255, 255))
            input_text_rect = input_text.get_rect(center=self._holo_power_menu_input_rect.center)
            screen.blit(input_text, input_text_rect)

        # OK button
        ok_x = input_x + input_width + 5
        self._holo_power_menu_confirm_rect = pygame.Rect(ok_x, row_y + 2, button_width, row_height - 4)
        pygame.draw.rect(screen, (70, 100, 70), self._holo_power_menu_confirm_rect)
        pygame.draw.rect(screen, (100, 130, 100), self._holo_power_menu_confirm_rect, 1)
        ok_text = render_text_fit(self._t("draw_confirm"), button_width - 6, self._font_name, 18, (255, 255, 255))
        ok_rect = ok_text.get_rect(center=self._holo_power_menu_confirm_rect.center)
        screen.blit(ok_text, ok_rect)

    def _open_hand_menu(self, pos: tuple[int, int], card: Card):
        """Open the hand card context menu."""
        self._hand_menu_open = True
        self._hand_menu_pos = pos
        self._hand_menu_card = card

    def _close_hand_menu(self):
        """Close the hand card context menu."""
        self._hand_menu_open = False
        self._hand_menu_card = None

    def _enter_placement_mode(self, face_up: bool):
        """Enter placement mode with the selected card."""
        self._placement_mode = True
        self._placement_face_up = face_up
        self._placement_card = self._hand_menu_card
        self._close_hand_menu()

    def _exit_placement_mode(self):
        """Exit placement mode."""
        self._placement_mode = False
        self._placement_card = None

    def _enter_bloom_mode(self):
        """Enter bloom mode with the selected card."""
        self._bloom_mode = True
        self._bloom_card = self._hand_menu_card
        self._close_hand_menu()

    def _exit_bloom_mode(self):
        """Exit bloom mode."""
        self._bloom_mode = False
        self._bloom_card = None

    def _send_hand_card_to_deck(self):
        """Send the selected hand card to the main deck and shuffle."""
        if self._hand_menu_card is None:
            return
        card = self._hand_menu_card
        hand = self.engine.player.hand
        if card in hand:
            hand.remove(card)
            zone = self.engine.board.player_zone
            zone.main_deck.append(card)
            random.shuffle(zone.main_deck)
        self.selected_card = None
        self._close_hand_menu()

    def _send_all_hand_to_deck(self):
        """Send all hand cards to the main deck and shuffle."""
        hand = self.engine.player.hand
        zone = self.engine.board.player_zone
        zone.main_deck.extend(hand)
        hand.clear()
        random.shuffle(zone.main_deck)
        self.selected_card = None
        self._close_hand_menu()

    def _send_hand_card_to_archive(self):
        """Send the selected hand card to the archive."""
        if self._hand_menu_card is None:
            return
        card = self._hand_menu_card
        hand = self.engine.player.hand
        if card in hand:
            hand.remove(card)
            zone = self.engine.board.player_zone
            zone.archive.append(card)
        self.selected_card = None
        self._close_hand_menu()

    def _play_support_card(self):
        """Play the selected support card to the support in effect pile."""
        if self._hand_menu_card is None:
            return
        card = self._hand_menu_card
        if card.card_type != "support":
            return
        hand = self.engine.player.hand
        if card in hand:
            hand.remove(card)
            zone = self.engine.board.player_zone
            zone.support_in_effect.append(card)
        self.selected_card = None
        self._close_hand_menu()

    def _archive_support_card(self, card: Card):
        """Move a support card from the support in effect pile to the archive."""
        zone = self.engine.board.player_zone
        if card in zone.support_in_effect:
            zone.support_in_effect.remove(card)
            zone.archive.append(card)
        self.selected_card = None
        self.selected_pile = None
        self.selected_pile_cards = None

    def _attach_support_to_slot(self, slot: dict) -> bool:
        """Attach the support card to a holomem slot."""
        if self._support_attach_card is None or slot is None:
            return False

        from src.backend.board import PlayerZone
        if not PlayerZone.can_attach_support(slot, self._support_attach_card):
            # Can't attach (already has tool/mascot of this type)
            return False

        # Remove from support_in_effect pile and attach to holomem
        zone = self.engine.board.player_zone
        card = self._support_attach_card
        if card in zone.support_in_effect:
            zone.support_in_effect.remove(card)
            PlayerZone.attach_support(slot, card)
            self._exit_support_attach_mode()
            self.selected_card = None
            self.selected_pile = None
            self.selected_pile_cards = None
            return True
        return False

    def _can_bloom_onto(self, slot: dict) -> bool:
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

    def _perform_bloom(self, slot: dict, zone: PlayerZone) -> bool:
        """Perform bloom on the given slot. Returns True if successful."""
        if self._bloom_card is None:
            return False

        if not self._can_bloom_onto(slot):
            return False

        # Stack the old card under the new one
        old_card = slot["card"]
        stacked = slot.get("stacked_cards", [])
        stacked.append(old_card)

        # Replace with new card, inheriting cheers and stacked cards
        slot["card"] = self._bloom_card
        slot["stacked_cards"] = stacked
        slot["face_up"] = True  # Bloomed card is always face-up
        # Cheers are already in slot["attached_cheers"], they stay

        # Remove bloom card from hand
        self.engine.player.hand.remove(self._bloom_card)
        self._exit_bloom_mode()
        self.selected_card = None
        return True

    def _get_slot_data(self, slot: str, zone: PlayerZone) -> Optional[dict]:
        """Get slot data for the given slot name."""
        if slot == "center":
            return zone.center
        elif slot == "collab":
            return zone.collab
        elif slot.startswith("back_"):
            idx = int(slot.split("_")[1])
            return zone.back[idx]
        return None

    def _set_slot_data(self, slot: str, zone: PlayerZone, data: Optional[dict]):
        """Set slot data for the given slot name."""
        if slot == "center":
            zone.center = data
        elif slot == "collab":
            zone.collab = data
        elif slot.startswith("back_"):
            idx = int(slot.split("_")[1])
            zone.back[idx] = data

    def _open_board_menu(self, pos: tuple[int, int], slot: str, zone: PlayerZone):
        """Open the board card context menu."""
        self._board_menu_open = True
        self._board_menu_pos = pos
        self._board_menu_slot = slot
        self._board_menu_zone = zone

    def _close_board_menu(self):
        """Close the board card context menu."""
        self._board_menu_open = False
        self._board_menu_slot = None
        self._board_menu_zone = None
        self._close_stack_menu()

    def _open_stack_menu(self):
        """Open the stack submenu showing stacked cards."""
        if not self._board_menu_slot or not self._board_menu_zone:
            return
        slot_data = self._get_slot_data(self._board_menu_slot, self._board_menu_zone)
        if not slot_data:
            return
        stacked = slot_data.get("stacked_cards", []) + slot_data.get("attached_supports", [])
        if not stacked:
            return
        # Position to the right of the board menu
        menu_x, menu_y = self._board_menu_pos
        self._stack_menu_pos = (menu_x + 145, menu_y)
        self._stack_menu_cards = list(stacked)
        self._stack_menu_open = True

    def _close_stack_menu(self):
        """Close the stack submenu."""
        self._stack_menu_open = False
        self._stack_menu_cards = []
        self._stack_menu_rects = []

    def _open_support_menu(self, pos: tuple[int, int], cards: list, is_opponent: bool = False):
        """Open the support in effect menu with View Info and Archive options."""
        self._support_menu_open = True
        self._support_menu_pos = pos
        self._support_menu_cards = list(cards)
        self._support_menu_is_opponent = is_opponent
        self._support_menu_view_rect = None
        self._support_menu_archive_rect = None
        self._support_menu_attach_rect = None

    def _close_support_menu(self):
        """Close the support in effect menu and submenu."""
        self._support_menu_open = False
        self._support_menu_cards = []
        self._support_menu_is_opponent = False
        self._support_menu_view_rect = None
        self._support_menu_archive_rect = None
        self._support_menu_attach_rect = None
        self._support_submenu_open = False
        self._support_submenu_action = ""
        self._support_submenu_rects = []

    def _open_support_submenu(self, action: str):
        """Open the support submenu for card selection."""
        self._support_submenu_open = True
        self._support_submenu_action = action
        self._support_submenu_rects = []

    def _close_support_submenu(self):
        """Close only the support submenu, keeping main menu open."""
        self._support_submenu_open = False
        self._support_submenu_action = ""
        self._support_submenu_rects = []

    def _enter_support_attach_mode(self, card: Card):
        """Enter support attachment mode with the selected card."""
        self._support_attach_mode = True
        self._support_attach_card = card
        self._close_support_menu()

    def _exit_support_attach_mode(self):
        """Exit support attachment mode."""
        self._support_attach_mode = False
        self._support_attach_card = None

    def _enter_move_mode(self):
        """Enter move mode with the selected slot."""
        self._move_mode = True
        self._move_source_slot = self._board_menu_slot
        self._move_source_zone = self._board_menu_zone
        self._close_board_menu()

    def _exit_move_mode(self):
        """Exit move mode."""
        self._move_mode = False
        self._move_source_slot = None
        self._move_source_zone = None

    def _open_cheer_menu(self, pos: tuple[int, int]):
        """Open the cheer deck context menu."""
        self._cheer_menu_open = True
        self._cheer_menu_pos = pos

    def _close_cheer_menu(self):
        """Close the cheer deck context menu."""
        self._cheer_menu_open = False

    def _enter_cheer_mode(self):
        """Enter cheer attachment mode."""
        zone = self.engine.board.player_zone
        if not zone.cheer_deck:
            return
        self._cheer_card = zone.cheer_deck.pop()
        self._cheer_mode = True
        self._close_cheer_menu()

    def _exit_cheer_mode(self):
        """Exit cheer attachment mode."""
        # Return cheer card to deck if cancelled
        if self._cheer_card:
            self.engine.board.player_zone.cheer_deck.append(self._cheer_card)
        self._cheer_mode = False
        self._cheer_card = None

    def _attach_cheer_to_slot(self, slot_data: dict) -> bool:
        """Attach the cheer card to a holomem slot."""
        if not self._cheer_card or not slot_data:
            return False
        if "attached_cheers" not in slot_data:
            slot_data["attached_cheers"] = []
        slot_data["attached_cheers"].append(self._cheer_card)
        self._cheer_card = None
        self._cheer_mode = False
        return True

    def _add_cheer_to_life(self):
        """Add the top cheer card to the life pile."""
        zone = self.engine.board.player_zone
        if not zone.cheer_deck:
            return
        cheer = zone.cheer_deck.pop()
        zone.life.append(cheer)
        self._close_cheer_menu()

    def _view_cheer_top(self):
        """View the top card of the cheer deck in the info panel."""
        zone = self.engine.board.player_zone
        if not zone.cheer_deck:
            return
        self.selected_card = zone.cheer_deck[-1]
        self.selected_card_hidden = False
        self._close_cheer_menu()

    def _perform_move(self, dest_slot: str) -> bool:
        """Move card from source slot to destination. Returns True if successful."""
        if not self._move_source_slot or not self._move_source_zone:
            return False

        source_data = self._get_slot_data(self._move_source_slot, self._move_source_zone)
        if not source_data:
            return False

        # For back row, find first empty slot
        if dest_slot == "back_0":
            empty_idx = None
            for i, back_slot in enumerate(self._move_source_zone.back):
                if back_slot is None:
                    empty_idx = i
                    break
            if empty_idx is None:
                return False
            dest_slot = f"back_{empty_idx}"

        # Check destination is empty
        dest_data = self._get_slot_data(dest_slot, self._move_source_zone)
        if dest_data is not None:
            return False

        # Move the card
        self._set_slot_data(self._move_source_slot, self._move_source_zone, None)
        self._set_slot_data(dest_slot, self._move_source_zone, source_data)

        self._exit_move_mode()
        self.selected_card = None
        return True

    def _move_to_archive(self) -> bool:
        """Move card from source slot to archive."""
        if not self._board_menu_slot or not self._board_menu_zone:
            return False

        source_data = self._get_slot_data(self._board_menu_slot, self._board_menu_zone)
        if not source_data:
            return False

        card = source_data["card"]
        zone = self._board_menu_zone

        # Archive stacked cards first
        for stacked_card in source_data.get("stacked_cards", []):
            zone.archive.append(stacked_card)

        # Archive attached cheers
        for cheer in source_data.get("attached_cheers", []):
            zone.archive.append(cheer)

        # Archive main card
        zone.archive.append(card)

        self._set_slot_data(self._board_menu_slot, zone, None)
        self._close_board_menu()
        self.selected_card = None
        return True

    def _move_to_hand(self) -> bool:
        """Move card from source slot to hand."""
        if not self._board_menu_slot or not self._board_menu_zone:
            return False

        source_data = self._get_slot_data(self._board_menu_slot, self._board_menu_zone)
        if not source_data:
            return False

        card = source_data["card"]
        zone = self._board_menu_zone

        # Stacked cards go to archive
        for stacked_card in source_data.get("stacked_cards", []):
            zone.archive.append(stacked_card)

        # Attached cheers go to archive
        for cheer in source_data.get("attached_cheers", []):
            zone.archive.append(cheer)

        # Main card goes to hand
        self.engine.player.hand.append(card)

        self._set_slot_data(self._board_menu_slot, zone, None)
        self._close_board_menu()
        self.selected_card = None
        return True

    def _flip_board_card(self):
        """Flip the face up/down state of a card on the board."""
        if not self._board_menu_slot or not self._board_menu_zone:
            return
        source_data = self._get_slot_data(self._board_menu_slot, self._board_menu_zone)
        if not source_data:
            return
        source_data["face_up"] = not source_data.get("face_up", True)
        self._close_board_menu()

    def _place_card_on_zone(self, slot: str, zone: PlayerZone) -> bool:
        """Place the placement card on the specified zone.

        Returns True if placement was successful.
        """
        if self._placement_card is None:
            return False

        card = self._placement_card

        # Check if card is holomem
        if card.card_type != "holomem":
            return False

        # Only debut and spot can be placed directly from hand
        level = card.data.get("level", "")
        if level not in ("debut", "spot"):
            return False

        # Create slot data
        slot_data = {
            "card": card,
            "attached_cheers": [],
            "attached_supports": [],
            "face_up": self._placement_face_up,
            "resting": False
        }

        if slot == "center":
            if zone.center is not None:
                return False  # Center already occupied
            zone.center = slot_data
        elif slot.startswith("back_"):
            # Find empty back slot
            empty_idx = None
            for i, back_slot in enumerate(zone.back):
                if back_slot is None:
                    empty_idx = i
                    break
            if empty_idx is None:
                return False  # No empty back slot
            zone.back[empty_idx] = slot_data
        else:
            return False  # Invalid slot

        # Remove card from hand
        self.engine.player.hand.remove(card)
        self._exit_placement_mode()
        self.selected_card = None
        return True

    def _draw_hand_menu(self, screen: pygame.Surface):
        """Draw the hand card context menu."""
        if not self._hand_menu_open or not self._hand_menu_card:
            return

        x, y = self._hand_menu_pos
        width = 160
        row_height = 36
        padding = 5

        card = self._hand_menu_card
        level = card.data.get("level", "")
        is_bloom_card = level in ("1st", "2nd")
        is_placeable = card.card_type == "holomem" and level in ("debut", "spot")
        is_support_card = card.card_type == "support"

        # Reset rects
        self._hand_menu_faceup_rect = None
        self._hand_menu_facedown_rect = None
        self._hand_menu_bloom_rect = None
        self._hand_menu_to_deck_rect = None
        self._hand_menu_all_to_deck_rect = None
        self._hand_menu_archive_rect = None
        self._hand_menu_play_rect = None

        # Count options
        num_options = 3  # To Deck, All to Deck, To Archive always shown
        if is_bloom_card:
            num_options += 1
        if is_placeable:
            num_options += 2
        if is_support_card:
            num_options += 1

        dropdown_height = row_height * num_options + padding * (num_options + 1)
        dropdown_rect = pygame.Rect(x, y, width, dropdown_height)
        pygame.draw.rect(screen, (50, 50, 60), dropdown_rect)
        pygame.draw.rect(screen, (90, 90, 100), dropdown_rect, 2)

        current_row = 0

        # "Bloom" button (for 1st/2nd)
        if is_bloom_card:
            row_y = y + padding + current_row * (row_height + padding)
            self._hand_menu_bloom_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
            pygame.draw.rect(screen, (180, 100, 140), self._hand_menu_bloom_rect)
            pygame.draw.rect(screen, (200, 130, 170), self._hand_menu_bloom_rect, 1)
            bloom_text = render_text_fit(self._t("bloom"), width - padding * 4, self._font_name, 22, (255, 255, 255))
            screen.blit(bloom_text, bloom_text.get_rect(center=self._hand_menu_bloom_rect.center))
            current_row += 1

        # "Face Up" and "Face Down" buttons (for debut/spot)
        if is_placeable:
            row_y = y + padding + current_row * (row_height + padding)
            self._hand_menu_faceup_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
            pygame.draw.rect(screen, (70, 80, 70), self._hand_menu_faceup_rect)
            pygame.draw.rect(screen, (100, 110, 100), self._hand_menu_faceup_rect, 1)
            faceup_text = render_text_fit(self._t("place_face_up"), width - padding * 4, self._font_name, 22, (255, 255, 255))
            screen.blit(faceup_text, faceup_text.get_rect(center=self._hand_menu_faceup_rect.center))
            current_row += 1

            row_y = y + padding + current_row * (row_height + padding)
            self._hand_menu_facedown_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
            pygame.draw.rect(screen, (70, 70, 80), self._hand_menu_facedown_rect)
            pygame.draw.rect(screen, (100, 100, 110), self._hand_menu_facedown_rect, 1)
            facedown_text = render_text_fit(self._t("place_face_down"), width - padding * 4, self._font_name, 22, (255, 255, 255))
            screen.blit(facedown_text, facedown_text.get_rect(center=self._hand_menu_facedown_rect.center))
            current_row += 1

        # "Play" button (for support cards)
        if is_support_card:
            row_y = y + padding + current_row * (row_height + padding)
            self._hand_menu_play_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
            pygame.draw.rect(screen, (100, 130, 80), self._hand_menu_play_rect)
            pygame.draw.rect(screen, (130, 160, 110), self._hand_menu_play_rect, 1)
            play_text = render_text_fit(self._t("play_support"), width - padding * 4, self._font_name, 22, (255, 255, 255))
            screen.blit(play_text, play_text.get_rect(center=self._hand_menu_play_rect.center))
            current_row += 1

        # "To Deck" button
        row_y = y + padding + current_row * (row_height + padding)
        self._hand_menu_to_deck_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
        pygame.draw.rect(screen, (80, 80, 100), self._hand_menu_to_deck_rect)
        pygame.draw.rect(screen, (110, 110, 130), self._hand_menu_to_deck_rect, 1)
        to_deck_text = render_text_fit(self._t("to_deck"), width - padding * 4, self._font_name, 22, (255, 255, 255))
        screen.blit(to_deck_text, to_deck_text.get_rect(center=self._hand_menu_to_deck_rect.center))
        current_row += 1

        # "All to Deck" button
        row_y = y + padding + current_row * (row_height + padding)
        self._hand_menu_all_to_deck_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
        pygame.draw.rect(screen, (100, 80, 80), self._hand_menu_all_to_deck_rect)
        pygame.draw.rect(screen, (130, 110, 110), self._hand_menu_all_to_deck_rect, 1)
        all_to_deck_text = render_text_fit(self._t("all_to_deck"), width - padding * 4, self._font_name, 22, (255, 255, 255))
        screen.blit(all_to_deck_text, all_to_deck_text.get_rect(center=self._hand_menu_all_to_deck_rect.center))
        current_row += 1

        # "To Archive" button
        row_y = y + padding + current_row * (row_height + padding)
        self._hand_menu_archive_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
        pygame.draw.rect(screen, (100, 70, 70), self._hand_menu_archive_rect)
        pygame.draw.rect(screen, (130, 100, 100), self._hand_menu_archive_rect, 1)
        archive_text = render_text_fit(self._t("to_archive"), width - padding * 4, self._font_name, 22, (255, 255, 255))
        screen.blit(archive_text, archive_text.get_rect(center=self._hand_menu_archive_rect.center))

    def _draw_board_menu(self, screen: pygame.Surface):
        """Draw the board card context menu."""
        if not self._board_menu_open:
            return

        x, y = self._board_menu_pos
        width = 140
        row_height = 36
        padding = 5

        # Reset rects
        self._board_menu_flip_rect = None
        self._board_menu_stack_rect = None

        # Check if there are stacked cards
        has_stack = False
        if self._board_menu_slot and self._board_menu_zone:
            slot_data = self._get_slot_data(self._board_menu_slot, self._board_menu_zone)
            if slot_data:
                has_stack = len(slot_data.get("stacked_cards", []) + slot_data.get("attached_supports")) > 0

        # Count options
        num_options = 4  # Move, Flip, To Archive, To Hand
        if has_stack:
            num_options += 1

        # Background
        dropdown_height = row_height * num_options + padding * (num_options + 1)
        dropdown_rect = pygame.Rect(x, y, width, dropdown_height)
        pygame.draw.rect(screen, (50, 50, 60), dropdown_rect)
        pygame.draw.rect(screen, (90, 90, 100), dropdown_rect, 2)

        current_row = 0

        # "Move" button
        row_y = y + padding + current_row * (row_height + padding)
        self._board_menu_move_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
        pygame.draw.rect(screen, (70, 100, 130), self._board_menu_move_rect)
        pygame.draw.rect(screen, (100, 130, 160), self._board_menu_move_rect, 1)
        move_text = render_text_fit(self._t("move"), width - padding * 4, self._font_name, 22, (255, 255, 255))
        screen.blit(move_text, move_text.get_rect(center=self._board_menu_move_rect.center))
        current_row += 1

        # "Flip" button
        row_y = y + padding + current_row * (row_height + padding)
        self._board_menu_flip_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
        pygame.draw.rect(screen, (100, 100, 70), self._board_menu_flip_rect)
        pygame.draw.rect(screen, (130, 130, 100), self._board_menu_flip_rect, 1)
        flip_text = render_text_fit(self._t("flip"), width - padding * 4, self._font_name, 22, (255, 255, 255))
        screen.blit(flip_text, flip_text.get_rect(center=self._board_menu_flip_rect.center))
        current_row += 1

        # "View Stack" button (only if there are stacked cards)
        if has_stack:
            row_y = y + padding + current_row * (row_height + padding)
            self._board_menu_stack_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
            pygame.draw.rect(screen, (100, 80, 120), self._board_menu_stack_rect)
            pygame.draw.rect(screen, (130, 110, 150), self._board_menu_stack_rect, 1)
            stack_text = render_text_fit(self._t("view_stack"), width - padding * 4, self._font_name, 22, (255, 255, 255))
            screen.blit(stack_text, stack_text.get_rect(center=self._board_menu_stack_rect.center))
            current_row += 1

        # "To Archive" button
        row_y = y + padding + current_row * (row_height + padding)
        self._board_menu_archive_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
        pygame.draw.rect(screen, (100, 70, 70), self._board_menu_archive_rect)
        pygame.draw.rect(screen, (130, 100, 100), self._board_menu_archive_rect, 1)
        archive_text = render_text_fit(self._t("to_archive"), width - padding * 4, self._font_name, 22, (255, 255, 255))
        screen.blit(archive_text, archive_text.get_rect(center=self._board_menu_archive_rect.center))
        current_row += 1

        # "To Hand" button
        row_y = y + padding + current_row * (row_height + padding)
        self._board_menu_hand_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
        pygame.draw.rect(screen, (70, 100, 70), self._board_menu_hand_rect)
        pygame.draw.rect(screen, (100, 130, 100), self._board_menu_hand_rect, 1)
        hand_text = render_text_fit(self._t("to_hand"), width - padding * 4, self._font_name, 22, (255, 255, 255))
        screen.blit(hand_text, hand_text.get_rect(center=self._board_menu_hand_rect.center))

    def _draw_stack_menu(self, screen: pygame.Surface):
        """Draw the stack submenu showing stacked cards."""
        if not self._stack_menu_open or not self._stack_menu_cards:
            return

        x, y = self._stack_menu_pos
        width = 180
        row_height = 32
        padding = 5

        num_cards = len(self._stack_menu_cards)
        dropdown_height = row_height * num_cards + padding * (num_cards + 1)
        dropdown_rect = pygame.Rect(x, y, width, dropdown_height)
        pygame.draw.rect(screen, (50, 50, 60), dropdown_rect)
        pygame.draw.rect(screen, (90, 90, 100), dropdown_rect, 2)

        self._stack_menu_rects = []
        for i, card in enumerate(self._stack_menu_cards):
            row_y = y + padding + i * (row_height + padding)
            item_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
            self._stack_menu_rects.append(item_rect)

            pygame.draw.rect(screen, (70, 70, 90), item_rect)
            pygame.draw.rect(screen, (100, 100, 120), item_rect, 1)

            # Display level and name
            level = card.data.get("level", "")
            lang_data = card.data.get(self.lang.lower(), card.data.get("en", {}))
            name = lang_data.get("name", "Unknown")
            display_text = f"{level} - {name}" if level else name
            text_surf = render_text_fit(display_text, width - padding * 4, self._font_name, 18, (255, 255, 255))
            screen.blit(text_surf, text_surf.get_rect(center=item_rect.center))

    def _draw_support_menu(self, screen: pygame.Surface):
        """Draw the support in effect menu with View Info and Archive options."""
        if not self._support_menu_open or not self._support_menu_cards:
            return

        x, y = self._support_menu_pos
        width = 140
        row_height = 36
        padding = 5

        # Check if there are attachable cards (tool, mascot, fan)
        has_attachable = any(
            card.data.get("subtype", "") in ("tool", "mascot", "fan")
            for card in self._support_menu_cards
        )

        # Main menu: View Info, optionally To Holomem, and Archive (if player's pile)
        num_options = 1  # View Info always
        if not self._support_menu_is_opponent:
            num_options += 1  # Archive
            if has_attachable:
                num_options += 1  # To Holomem
        dropdown_height = row_height * num_options + padding * (num_options + 1)
        dropdown_rect = pygame.Rect(x, y, width, dropdown_height)
        pygame.draw.rect(screen, (50, 50, 60), dropdown_rect)
        pygame.draw.rect(screen, (90, 90, 100), dropdown_rect, 2)

        current_row = 0

        # "View Info" button
        row_y = y + padding + current_row * (row_height + padding)
        self._support_menu_view_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
        pygame.draw.rect(screen, (80, 100, 100), self._support_menu_view_rect)
        pygame.draw.rect(screen, (110, 130, 130), self._support_menu_view_rect, 1)
        view_text = render_text_fit(self._t("view_info"), width - padding * 4, self._font_name, 22, (255, 255, 255))
        screen.blit(view_text, view_text.get_rect(center=self._support_menu_view_rect.center))
        current_row += 1

        # "To Holomem" button (only for player's pile with attachable cards)
        if not self._support_menu_is_opponent and has_attachable:
            row_y = y + padding + current_row * (row_height + padding)
            self._support_menu_attach_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
            pygame.draw.rect(screen, (80, 100, 80), self._support_menu_attach_rect)
            pygame.draw.rect(screen, (110, 130, 110), self._support_menu_attach_rect, 1)
            attach_text = render_text_fit(self._t("attach_support"), width - padding * 4, self._font_name, 22, (255, 255, 255))
            screen.blit(attach_text, attach_text.get_rect(center=self._support_menu_attach_rect.center))
            current_row += 1
        else:
            self._support_menu_attach_rect = None

        # "Archive" button (only for player's pile)
        if not self._support_menu_is_opponent:
            row_y = y + padding + current_row * (row_height + padding)
            self._support_menu_archive_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
            pygame.draw.rect(screen, (100, 80, 80), self._support_menu_archive_rect)
            pygame.draw.rect(screen, (130, 110, 110), self._support_menu_archive_rect, 1)
            archive_text = render_text_fit(self._t("to_archive"), width - padding * 4, self._font_name, 22, (255, 255, 255))
            screen.blit(archive_text, archive_text.get_rect(center=self._support_menu_archive_rect.center))
        else:
            self._support_menu_archive_rect = None

        # Draw submenu if open
        if self._support_submenu_open:
            self._draw_support_submenu(screen, x + width + 5, y)

    def _get_support_submenu_cards(self) -> list:
        """Get filtered card list for the current submenu action."""
        if self._support_submenu_action == "attach":
            # Only show attachable cards (tool, mascot, fan)
            return [c for c in self._support_menu_cards
                    if c.data.get("subtype", "") in ("tool", "mascot", "fan")]
        return self._support_menu_cards

    def _draw_support_submenu(self, screen: pygame.Surface, x: int, y: int):
        """Draw the support submenu showing card list."""
        width = 200
        row_height = 32
        padding = 5

        cards = self._get_support_submenu_cards()
        num_cards = len(cards)
        if num_cards == 0:
            return

        dropdown_height = row_height * num_cards + padding * (num_cards + 1)
        dropdown_rect = pygame.Rect(x, y, width, dropdown_height)
        pygame.draw.rect(screen, (50, 50, 60), dropdown_rect)
        pygame.draw.rect(screen, (90, 90, 100), dropdown_rect, 2)

        self._support_submenu_rects = []
        for i, card in enumerate(cards):
            row_y = y + padding + i * (row_height + padding)
            item_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
            self._support_submenu_rects.append(item_rect)

            # Different colors for view vs archive vs attach
            if self._support_submenu_action == "archive":
                pygame.draw.rect(screen, (90, 70, 70), item_rect)
                pygame.draw.rect(screen, (120, 100, 100), item_rect, 1)
            elif self._support_submenu_action == "attach":
                pygame.draw.rect(screen, (70, 90, 70), item_rect)
                pygame.draw.rect(screen, (100, 120, 100), item_rect, 1)
            else:
                pygame.draw.rect(screen, (70, 90, 90), item_rect)
                pygame.draw.rect(screen, (100, 120, 120), item_rect, 1)

            # Display name
            lang_data = card.data.get(self.lang.lower(), card.data.get("en", {}))
            name = lang_data.get("name", "Unknown")
            text_surf = render_text_fit(name, width - padding * 4, self._font_name, 18, (255, 255, 255))
            screen.blit(text_surf, text_surf.get_rect(center=item_rect.center))

    def _draw_cheer_menu(self, screen: pygame.Surface):
        """Draw the cheer deck context menu."""
        if not self._cheer_menu_open:
            return

        x, y = self._cheer_menu_pos
        width = 140
        row_height = 36
        padding = 5

        # Background (3 options: To Holomem, To LIFE, View Top)
        dropdown_height = row_height * 3 + padding * 4
        dropdown_rect = pygame.Rect(x, y, width, dropdown_height)
        pygame.draw.rect(screen, (50, 50, 60), dropdown_rect)
        pygame.draw.rect(screen, (90, 90, 100), dropdown_rect, 2)

        current_row = 0

        # "View Top" button
        row_y = y + padding + current_row * (row_height + padding)
        self._cheer_menu_view_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
        pygame.draw.rect(screen, (80, 100, 100), self._cheer_menu_view_rect)
        pygame.draw.rect(screen, (110, 130, 130), self._cheer_menu_view_rect, 1)
        view_text = render_text_fit(self._t("view_top"), width - padding * 4, self._font_name, 22, (255, 255, 255))
        screen.blit(view_text, view_text.get_rect(center=self._cheer_menu_view_rect.center))
        current_row += 1

        # "To Holomem" button
        row_y = y + padding + current_row * (row_height + padding)
        self._cheer_menu_holomem_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
        pygame.draw.rect(screen, (100, 80, 120), self._cheer_menu_holomem_rect)
        pygame.draw.rect(screen, (130, 110, 150), self._cheer_menu_holomem_rect, 1)
        holomem_text = render_text_fit(self._t("to_holomem"), width - padding * 4, self._font_name, 22, (255, 255, 255))
        screen.blit(holomem_text, holomem_text.get_rect(center=self._cheer_menu_holomem_rect.center))
        current_row += 1

        # "To LIFE" button
        row_y = y + padding + current_row * (row_height + padding)
        self._cheer_menu_life_rect = pygame.Rect(x + padding, row_y, width - padding * 2, row_height)
        pygame.draw.rect(screen, (120, 100, 80), self._cheer_menu_life_rect)
        pygame.draw.rect(screen, (150, 130, 110), self._cheer_menu_life_rect, 1)
        life_text = render_text_fit(self._t("to_life"), width - padding * 4, self._font_name, 22, (255, 255, 255))
        screen.blit(life_text, life_text.get_rect(center=self._cheer_menu_life_rect.center))

    def _draw_placement_prompt(self, screen: pygame.Surface):
        """Draw the placement, bloom, or move mode prompt."""
        if self._placement_mode:
            prompt_text = self._t("place_prompt")
            bg_color = (40, 40, 50)
            border_color = (80, 80, 100)
        elif self._bloom_mode:
            prompt_text = self._t("bloom_prompt")
            bg_color = (80, 40, 60)
            border_color = (150, 80, 120)
        elif self._move_mode:
            prompt_text = self._t("move_prompt")
            bg_color = (40, 60, 80)
            border_color = (80, 100, 130)
        elif self._cheer_mode:
            prompt_text = self._t("cheer_prompt")
            bg_color = (80, 60, 40)
            border_color = (130, 100, 80)
        elif self._support_attach_mode:
            prompt_text = self._t("attach_prompt")
            bg_color = (40, 80, 40)
            border_color = (80, 130, 80)
        else:
            return

        # Draw prompt at top of board
        text = render_text_fit(prompt_text, 500, self._font_name, self._font_size, (255, 255, 255))
        text_rect = text.get_rect(center=(self.BOARD_WIDTH // 2, 30))

        # Background
        bg_rect = text_rect.inflate(20, 10)
        pygame.draw.rect(screen, bg_color, bg_rect)
        pygame.draw.rect(screen, border_color, bg_rect, 2)
        screen.blit(text, text_rect)

    def _handle_board_click(self, x: int, y: int) -> BoardClickResult | None:
        """
        Handle click on the board area.

        Returns a BoardClickResult with click info, or None if nothing was clicked.
        """
        # Determine if click is in player zone or opponent zone
        if y >= self.BOARD_HALF_HEIGHT:
            y_base = self.BOARD_HALF_HEIGHT
            flipped = False
            zone = self.engine.board.player_zone
            is_opponent = False
        else:
            y_base = 0
            flipped = True
            zone = self.engine.board.opponent_zone
            is_opponent = True

        small_w, small_h = self.ZONE_CARD_SIZE

        def check_slot_click(zone_rect: tuple) -> bool:
            """Check if click hits a zone area."""
            zx, zy, zw, zh = self._transform_zone_pos(zone_rect, y_base, flipped)
            card_x = zx + (zw - small_w) // 2
            card_y = zy + (zh - small_h) // 2
            rect = pygame.Rect(card_x, card_y, small_w, small_h)
            return rect.collidepoint(x, y)

        def check_pile_click(zone_rect: tuple, sideways: bool = False) -> bool:
            """Check if click hits a pile area."""
            zx, zy, zw, zh = self._transform_zone_pos(zone_rect, y_base, flipped)
            if sideways:
                card_x = zx + (zw - small_h) // 2
                card_y = zy + (zh - small_w) // 2
                rect = pygame.Rect(card_x, card_y, small_h, small_w)
            else:
                card_x = zx + (zw - small_w) // 2
                card_y = zy + (zh - small_h) // 2
                rect = pygame.Rect(card_x, card_y, small_w, small_h)
            return rect.collidepoint(x, y)

        # Check oshi slot (face-up)
        if zone.oshi and check_slot_click(self.ZONE_OSHI):
            return BoardClickResult(slot="oshi", is_opponent=is_opponent, zone=zone,
                                    card=zone.oshi)

        # Check center slot
        if zone.center and check_slot_click(self.ZONE_CENTER):
            return BoardClickResult(slot="center", is_opponent=is_opponent, zone=zone,
                                    card=zone.center["card"],
                                    attached_cheers=zone.center["attached_cheers"],
                                    face_up=zone.center.get("face_up", True))

        # Check collab slot
        if zone.collab and check_slot_click(self.ZONE_COLLAB):
            return BoardClickResult(slot="collab", is_opponent=is_opponent, zone=zone,
                                    card=zone.collab["card"],
                                    attached_cheers=zone.collab["attached_cheers"],
                                    face_up=zone.collab.get("face_up", True))

        # Check back row (face-up, may overlap - check rightmost first)
        filled_slots = [(i, slot) for i, slot in enumerate(zone.back) if slot is not None]
        if filled_slots:
            card_width, card_height = self.ZONE_CARD_SIZE
            zone_x, zone_y, zone_w, zone_h = self._transform_zone_pos(self.ZONE_BACK, y_base, flipped)
            num_cards = len(filled_slots)

            if num_cards <= 3:
                total_width = num_cards * card_width
                start_x = zone_x + (zone_w - total_width) // 2
                spacing = card_width
            else:
                start_x = zone_x
                spacing = (zone_w - card_width) // (num_cards - 1) if num_cards > 1 else 0

            card_y = zone_y + (zone_h - card_height) // 2

            for idx in range(num_cards - 1, -1, -1):
                slot_idx, slot = filled_slots[idx]
                card_x = start_x + idx * spacing
                rect = pygame.Rect(card_x, card_y, card_width, card_height)
                if rect.collidepoint(x, y):
                    slot_name: SlotType = f"back_{slot_idx}"  # type: ignore
                    return BoardClickResult(
                        slot=slot_name, is_opponent=is_opponent, zone=zone,
                        card=slot["card"], attached_cheers=slot["attached_cheers"],
                        back_index=slot_idx, resting=slot.get("resting", False),
                        face_up=slot.get("face_up", True)
                    )

        # Check archive (face-up pile)
        if zone.archive and check_pile_click(self.ZONE_ARCHIVE):
            return BoardClickResult(slot="archive", is_opponent=is_opponent, zone=zone,
                                    pile=zone.archive, pile_name="archive")

        # Check support in effect (face-up pile)
        if zone.support_in_effect and check_pile_click(self.ZONE_SUPPORT_EFFECT):
            return BoardClickResult(slot="support_in_effect", is_opponent=is_opponent, zone=zone,
                                    pile=zone.support_in_effect, pile_name="support_in_effect")

        # Check face-down piles
        if zone.main_deck and check_pile_click(self.ZONE_DECK):
            return BoardClickResult(slot="main_deck", is_opponent=is_opponent, zone=zone,
                                    pile=zone.main_deck, pile_name="main_deck")

        if zone.cheer_deck and check_pile_click(self.ZONE_CHEER_DECK):
            return BoardClickResult(slot="cheer_deck", is_opponent=is_opponent, zone=zone,
                                    pile=zone.cheer_deck, pile_name="cheer_deck")

        if zone.life and check_pile_click(self.ZONE_LIFE, sideways=True):
            return BoardClickResult(slot="life", is_opponent=is_opponent, zone=zone,
                                    pile=zone.life, pile_name="life")

        if zone.holo_power and check_pile_click(self.ZONE_HOLO_POWER, sideways=True):
            return BoardClickResult(slot="holo_power", is_opponent=is_opponent, zone=zone,
                                    pile=zone.holo_power, pile_name="holo_power")

        return None

    def _handle_click(self, pos: tuple[int, int]):
        """Handle mouse click to select cards or toggle enlarged view."""
        x, y = pos

        # if enlarged view is open, close it on any click
        if self._show_enlarged_card:
            self._show_enlarged_card = False
            return

        # handle deck dropdown clicks
        if self._deck_dropdown_open:
            if self._deck_dropdown_draw1_rect and self._deck_dropdown_draw1_rect.collidepoint(x, y):
                self._draw_cards_from_deck(1)
                self._close_deck_dropdown()
                return
            if self._deck_dropdown_input_rect and self._deck_dropdown_input_rect.collidepoint(x, y):
                self._deck_dropdown_input_active = True
                pygame.key.start_text_input()
                pygame.key.set_text_input_rect(self._deck_dropdown_input_rect)
                return
            if self._deck_dropdown_confirm_rect and self._deck_dropdown_confirm_rect.collidepoint(x, y):
                if self._deck_dropdown_input_text.isdigit():
                    count = int(self._deck_dropdown_input_text)
                    if count > 0:
                        self._draw_cards_from_deck(count)
                self._close_deck_dropdown()
                return
            if self._deck_dropdown_holopower_rect and self._deck_dropdown_holopower_rect.collidepoint(x, y):
                self._move_deck_to_holo_power()
                self._close_deck_dropdown()
                return
            # click elsewhere closes dropdown
            self._close_deck_dropdown()
            return

        # handle holo Power menu clicks
        if self._holo_power_menu_open:
            if self._holo_power_menu_input_rect and self._holo_power_menu_input_rect.collidepoint(x, y):
                self._holo_power_menu_input_active = True
                pygame.key.start_text_input()
                pygame.key.set_text_input_rect(self._holo_power_menu_input_rect)
                return
            if self._holo_power_menu_confirm_rect and self._holo_power_menu_confirm_rect.collidepoint(x, y):
                if self._holo_power_menu_input_text.isdigit():
                    count = int(self._holo_power_menu_input_text)
                    if count > 0:
                        self._move_holo_power_to_archive(count)
                self._close_holo_power_menu()
                return
            # click elsewhere closes menu
            self._close_holo_power_menu()
            return
        # handle hand menu clicks
        if self._hand_menu_open:
            if self._hand_menu_faceup_rect and self._hand_menu_faceup_rect.collidepoint(x, y):
                self._enter_placement_mode(face_up=True)
                return
            if self._hand_menu_facedown_rect and self._hand_menu_facedown_rect.collidepoint(x, y):
                self._enter_placement_mode(face_up=False)
                return
            if self._hand_menu_bloom_rect and self._hand_menu_bloom_rect.collidepoint(x, y):
                self._enter_bloom_mode()
                return
            if self._hand_menu_to_deck_rect and self._hand_menu_to_deck_rect.collidepoint(x, y):
                self._send_hand_card_to_deck()
                return
            if self._hand_menu_all_to_deck_rect and self._hand_menu_all_to_deck_rect.collidepoint(x, y):
                self._send_all_hand_to_deck()
                return
            if self._hand_menu_archive_rect and self._hand_menu_archive_rect.collidepoint(x, y):
                self._send_hand_card_to_archive()
                return
            if self._hand_menu_play_rect and self._hand_menu_play_rect.collidepoint(x, y):
                self._play_support_card()
                return
            # click elsewhere closes menu
            self._close_hand_menu()
            return

        # handle stack menu clicks (check before board menu since it's on top)
        if self._stack_menu_open:
            for i, rect in enumerate(self._stack_menu_rects):
                if rect.collidepoint(x, y):
                    # Show the stacked card in info panel
                    self.selected_card = self._stack_menu_cards[i]
                    self.selected_card_hidden = False
                    self._close_stack_menu()
                    return
            # Click elsewhere closes stack menu but keeps board menu open
            self._close_stack_menu()
            return

        # handle support menu clicks
        if self._support_menu_open:
            # Check submenu first (it's on top)
            if self._support_submenu_open:
                cards = self._get_support_submenu_cards()
                for i, rect in enumerate(self._support_submenu_rects):
                    if rect.collidepoint(x, y):
                        card = cards[i]
                        if self._support_submenu_action == "view":
                            # Show the selected card in info panel
                            self.selected_card = card
                            self.selected_card_hidden = False
                            self.selected_pile = None
                            self.selected_pile_cards = None
                            self._close_support_menu()
                        elif self._support_submenu_action == "archive":
                            # Move card to archive
                            self._archive_support_card(card)
                            self._close_support_menu()
                        elif self._support_submenu_action == "attach":
                            # Enter support attachment mode
                            self._enter_support_attach_mode(card)
                        return
                # Click elsewhere closes submenu but keeps main menu
                self._close_support_submenu()
                return

            # Check main menu buttons
            if self._support_menu_view_rect and self._support_menu_view_rect.collidepoint(x, y):
                self._open_support_submenu("view")
                return
            if self._support_menu_attach_rect and self._support_menu_attach_rect.collidepoint(x, y):
                self._open_support_submenu("attach")
                return
            if self._support_menu_archive_rect and self._support_menu_archive_rect.collidepoint(x, y):
                self._open_support_submenu("archive")
                return

            # Click elsewhere closes menu
            self._close_support_menu()
            return

        # handle board menu clicks
        if self._board_menu_open:
            if self._board_menu_move_rect and self._board_menu_move_rect.collidepoint(x, y):
                self._enter_move_mode()
                return
            if self._board_menu_flip_rect and self._board_menu_flip_rect.collidepoint(x, y):
                self._flip_board_card()
                return
            if self._board_menu_stack_rect and self._board_menu_stack_rect.collidepoint(x, y):
                self._open_stack_menu()
                return
            if self._board_menu_archive_rect and self._board_menu_archive_rect.collidepoint(x, y):
                self._move_to_archive()
                return
            if self._board_menu_hand_rect and self._board_menu_hand_rect.collidepoint(x, y):
                self._move_to_hand()
                return
            # click elsewhere closes menu
            self._close_board_menu()
            return

        # handle cheer menu clicks
        if self._cheer_menu_open:
            if self._cheer_menu_holomem_rect and self._cheer_menu_holomem_rect.collidepoint(x, y):
                self._enter_cheer_mode()
                return
            if self._cheer_menu_life_rect and self._cheer_menu_life_rect.collidepoint(x, y):
                self._add_cheer_to_life()
                return
            if self._cheer_menu_view_rect and self._cheer_menu_view_rect.collidepoint(x, y):
                self._view_cheer_top()
                return
            # click elsewhere closes menu
            self._close_cheer_menu()
            return

        # handle cheer mode - click on holomem to attach cheer
        if self._cheer_mode:
            if x < self.BOARD_WIDTH and y >= self.BOARD_HALF_HEIGHT:
                zone = self.engine.board.player_zone
                small_w, small_h = self.ZONE_CARD_SIZE

                # Check center
                if zone.center:
                    cx, cy, cw, ch = self._transform_zone_pos(self.ZONE_CENTER, self.BOARD_HALF_HEIGHT, False)
                    center_rect = pygame.Rect(cx + (cw - small_w) // 2, cy + (ch - small_h) // 2, small_w, small_h)
                    if center_rect.collidepoint(x, y):
                        if self._attach_cheer_to_slot(zone.center):
                            return

                # Check collab
                if zone.collab:
                    cx, cy, cw, ch = self._transform_zone_pos(self.ZONE_COLLAB, self.BOARD_HALF_HEIGHT, False)
                    collab_rect = pygame.Rect(cx + (cw - small_w) // 2, cy + (ch - small_h) // 2, small_w, small_h)
                    if collab_rect.collidepoint(x, y):
                        if self._attach_cheer_to_slot(zone.collab):
                            return

                # Check back slots
                bx, by, bw, bh = self._transform_zone_pos(self.ZONE_BACK, self.BOARD_HALF_HEIGHT, False)
                card_w = self.ZONE_CARD_SIZE[0]
                click_w = card_w * 3
                click_x = bx + (bw - click_w) // 2
                back_rect = pygame.Rect(click_x, by, click_w, bh)
                if back_rect.collidepoint(x, y):
                    # Find which back slot was clicked
                    for i, slot in enumerate(zone.back):
                        if slot:
                            if self._attach_cheer_to_slot(slot):
                                return

            # Click elsewhere cancels cheer mode
            self._exit_cheer_mode()
            return

        # handle support attachment mode - click on holomem to attach support
        if self._support_attach_mode:
            if x < self.BOARD_WIDTH and y >= self.BOARD_HALF_HEIGHT:
                zone = self.engine.board.player_zone
                small_w, small_h = self.ZONE_CARD_SIZE

                # Check center
                if zone.center:
                    cx, cy, cw, ch = self._transform_zone_pos(self.ZONE_CENTER, self.BOARD_HALF_HEIGHT, False)
                    center_rect = pygame.Rect(cx + (cw - small_w) // 2, cy + (ch - small_h) // 2, small_w, small_h)
                    if center_rect.collidepoint(x, y):
                        if self._attach_support_to_slot(zone.center):
                            return

                # Check collab
                if zone.collab:
                    cx, cy, cw, ch = self._transform_zone_pos(self.ZONE_COLLAB, self.BOARD_HALF_HEIGHT, False)
                    collab_rect = pygame.Rect(cx + (cw - small_w) // 2, cy + (ch - small_h) // 2, small_w, small_h)
                    if collab_rect.collidepoint(x, y):
                        if self._attach_support_to_slot(zone.collab):
                            return

                # Check back slots
                bx, by, bw, bh = self._transform_zone_pos(self.ZONE_BACK, self.BOARD_HALF_HEIGHT, False)
                card_w = self.ZONE_CARD_SIZE[0]
                click_w = card_w * 3
                click_x = bx + (bw - click_w) // 2
                back_rect = pygame.Rect(click_x, by, click_w, bh)
                if back_rect.collidepoint(x, y):
                    # Find which back slot was clicked
                    for i, slot in enumerate(zone.back):
                        if slot:
                            if self._attach_support_to_slot(slot):
                                return

            # Click elsewhere cancels support attach mode
            self._exit_support_attach_mode()
            return

        # handle move mode - click on board to move card
        if self._move_mode:
            if x < self.BOARD_WIDTH and y >= self.BOARD_HALF_HEIGHT:
                zone = self.engine.board.player_zone
                small_w, small_h = self.ZONE_CARD_SIZE

                # Check center
                cx, cy, cw, ch = self._transform_zone_pos(self.ZONE_CENTER, self.BOARD_HALF_HEIGHT, False)
                center_rect = pygame.Rect(cx + (cw - small_w) // 2, cy + (ch - small_h) // 2, small_w, small_h)
                if center_rect.collidepoint(x, y):
                    if self._perform_move("center"):
                        return

                # Check collab
                cx, cy, cw, ch = self._transform_zone_pos(self.ZONE_COLLAB, self.BOARD_HALF_HEIGHT, False)
                collab_rect = pygame.Rect(cx + (cw - small_w) // 2, cy + (ch - small_h) // 2, small_w, small_h)
                if collab_rect.collidepoint(x, y):
                    if self._perform_move("collab"):
                        return

                # Check back zone - wider click area to match card positions
                bx, by, bw, bh = self._transform_zone_pos(self.ZONE_BACK, self.BOARD_HALF_HEIGHT, False)
                card_w = self.ZONE_CARD_SIZE[0]
                # Cards can extend beyond zone when not overlapping (3 cards = 342px wide)
                click_w = card_w * 3
                click_x = bx + (bw - click_w) // 2
                back_rect = pygame.Rect(click_x, by, click_w, bh)
                if back_rect.collidepoint(x, y):
                    if self._perform_move("back_0"):
                        return

            # Click elsewhere exits move mode
            self._exit_move_mode()
            return

        # handle bloom mode - click on board to bloom onto a holomem
        if self._bloom_mode:
            if x < self.BOARD_WIDTH and y >= self.BOARD_HALF_HEIGHT:
                zone = self.engine.board.player_zone
                # Check center
                if zone.center and self._can_bloom_onto(zone.center):
                    cx, cy, cw, ch = self._transform_zone_pos(self.ZONE_CENTER, self.BOARD_HALF_HEIGHT, False)
                    small_w, small_h = self.ZONE_CARD_SIZE
                    center_rect = pygame.Rect(cx + (cw - small_w) // 2, cy + (ch - small_h) // 2, small_w, small_h)
                    if center_rect.collidepoint(x, y):
                        if self._perform_bloom(zone.center, zone):
                            return
                # Check collab
                if zone.collab and self._can_bloom_onto(zone.collab):
                    cx, cy, cw, ch = self._transform_zone_pos(self.ZONE_COLLAB, self.BOARD_HALF_HEIGHT, False)
                    small_w, small_h = self.ZONE_CARD_SIZE
                    collab_rect = pygame.Rect(cx + (cw - small_w) // 2, cy + (ch - small_h) // 2, small_w, small_h)
                    if collab_rect.collidepoint(x, y):
                        if self._perform_bloom(zone.collab, zone):
                            return
                # Check back row
                filled_slots = [(i, slot) for i, slot in enumerate(zone.back) if slot is not None]
                if filled_slots:
                    card_width, card_height = self.ZONE_CARD_SIZE
                    zone_x, zone_y, zone_w, zone_h = self._transform_zone_pos(self.ZONE_BACK, self.BOARD_HALF_HEIGHT, False)
                    num_cards = len(filled_slots)
                    if num_cards <= 3:
                        total_width = num_cards * card_width
                        start_x = zone_x + (zone_w - total_width) // 2
                        spacing = card_width
                    else:
                        start_x = zone_x
                        spacing = (zone_w - card_width) // (num_cards - 1) if num_cards > 1 else 0
                    card_y = zone_y + (zone_h - card_height) // 2
                    for idx in range(num_cards - 1, -1, -1):
                        slot_idx, slot = filled_slots[idx]
                        if self._can_bloom_onto(slot):
                            card_x = start_x + idx * spacing
                            rect = pygame.Rect(card_x, card_y, card_width, card_height)
                            if rect.collidepoint(x, y):
                                if self._perform_bloom(slot, zone):
                                    return
            # Click elsewhere exits bloom mode
            self._exit_bloom_mode()
            return

        # handle placement mode - click on board to place card
        if self._placement_mode:
            if x < self.BOARD_WIDTH and y >= self.BOARD_HALF_HEIGHT:
                # Only allow placement on player's side
                zone = self.engine.board.player_zone
                y_base = self.BOARD_HALF_HEIGHT
                small_w, small_h = self.ZONE_CARD_SIZE

                # Check center zone
                cx, cy, cw, ch = self._transform_zone_pos(self.ZONE_CENTER, y_base, False)
                center_rect = pygame.Rect(cx + (cw - small_w) // 2, cy + (ch - small_h) // 2, small_w, small_h)
                if center_rect.collidepoint(x, y):
                    if self._place_card_on_zone("center", zone):
                        return

                # Check back zone area
                bx, by, bw, bh = self._transform_zone_pos(self.ZONE_BACK, y_base, False)
                back_rect = pygame.Rect(bx, by, bw, bh)
                if back_rect.collidepoint(x, y):
                    if self._place_card_on_zone("back_0", zone):  # Will find first empty slot
                        return

            # click elsewhere or invalid placement exits mode
            self._exit_placement_mode()
            return

        # check if click is on info panel card image
        if hasattr(self, '_info_card_rect') and self._info_card_rect.collidepoint(x, y):
            if self.selected_card is not None and not self.selected_card_hidden:
                self._show_enlarged_card = True
            return

        # check if click is on turn button
        if self._turn_button_rect and self._turn_button_rect.collidepoint(x, y):
            self.engine.switch_turn()
            self._update_language()
            return

        # check if click is on board area
        if x < self.BOARD_WIDTH:
            click_result = self._handle_board_click(x, y)
            if click_result:
                if click_result.is_card:
                    # If clicking on already-selected player's card, open board menu
                    if (click_result.card is self.selected_card and
                        not click_result.is_opponent and
                        click_result.slot != "oshi"):  # Can't move oshi
                        self._open_board_menu((x + 10, y + 10), click_result.slot, click_result.zone)
                        return
                    self.selected_card = click_result.card
                    self.selected_card_hidden = click_result.is_opponent and not click_result.face_up
                    self.selected_pile = None
                    self.selected_pile_cards = None
                elif click_result.is_pile:
                    # open dropdown for player's main deck
                    if click_result.pile_name == "main_deck" and not click_result.is_opponent:
                        # position dropdown below the deck
                        deck_x, deck_y, deck_w, deck_h = self._transform_zone_pos(
                            self.ZONE_DECK, self.BOARD_HALF_HEIGHT, False)
                        dropdown_x = deck_x + deck_w // 2 - 80  # center dropdown
                        dropdown_y = deck_y + deck_h + 5
                        self._open_deck_dropdown((dropdown_x, dropdown_y), click_result.zone)
                        return
                    # open context menu for player's holo Power
                    if click_result.pile_name == "holo_power" and not click_result.is_opponent:
                        self._open_holo_power_menu((x + 10, y + 10))
                        return
                    # open menu for player's cheer deck (to the right of the pile)
                    if click_result.pile_name == "cheer_deck" and not click_result.is_opponent:
                        cheer_x, cheer_y, cheer_w, cheer_h = self._transform_zone_pos(
                            self.ZONE_CHEER_DECK, self.BOARD_HALF_HEIGHT, False)
                        menu_x = cheer_x + cheer_w + 5
                        menu_y = cheer_y + cheer_h // 2 - 40
                        self._open_cheer_menu((menu_x, menu_y))
                        return
                    # handle support in effect pile
                    if click_result.pile_name == "support_in_effect":
                        pile = click_result.pile
                        if pile:
                            # If clicking when already selected, open menu
                            if (self.selected_pile == "support_in_effect" and
                                self.selected_pile_cards is pile):
                                is_opp = click_result.is_opponent
                                y_base = 0 if is_opp else self.BOARD_HALF_HEIGHT
                                sx, sy, sw, sh = self._transform_zone_pos(
                                    self.ZONE_SUPPORT_EFFECT, y_base, is_opp)
                                menu_x = sx + sw + 5
                                menu_y = sy
                                self._open_support_menu((menu_x, menu_y), pile, is_opp)
                                return
                            # First click - show top card
                            self.selected_card = pile[-1]
                            self.selected_card_hidden = False
                            self.selected_pile = "support_in_effect"
                            self.selected_pile_cards = pile
                        return
                    self.selected_pile = click_result.pile_name
                    self.selected_pile_cards = click_result.pile
                    self.selected_card = None
            return

        hand_y = self.info_panel_height

        # check if click is in hand area
        if y < hand_y:
            return

        if not self.engine.player.hand:
            return

        # calculate card positions (same logic as _draw_hand)
        card_height = self.HAND_HEIGHT - 2 * self.HAND_PADDING
        card_width = int(card_height * 400 / 559)

        num_cards = len(self.engine.player.hand)
        total_cards_width = num_cards * card_width
        available_width = self.panel_width - 2 * self.HAND_PADDING

        if total_cards_width <= available_width:
            start_x = self.BOARD_WIDTH + self.HAND_PADDING + (available_width - total_cards_width) // 2
            spacing = card_width
        else:
            start_x = self.BOARD_WIDTH + self.HAND_PADDING
            spacing = (available_width - card_width) // (num_cards - 1) if num_cards > 1 else 0

        # check each card (reverse order for overlapping cards - top card first)
        for i in range(num_cards - 1, -1, -1):
            card_x = start_x + i * spacing
            card_y = hand_y + self.HAND_PADDING
            card_rect = pygame.Rect(card_x, card_y, card_width, card_height)

            if card_rect.collidepoint(x, y):
                clicked_card = self.engine.player.hand[i]
                # If clicking on already selected card, open context menu
                if clicked_card is self.selected_card:
                    # Calculate menu height based on card type
                    level = clicked_card.data.get("level", "")
                    is_bloom = level in ("1st", "2nd")
                    is_placeable = clicked_card.card_type == "holomem" and level in ("debut", "spot")
                    is_support = clicked_card.card_type == "support"
                    num_options = 3 + (1 if is_bloom else 0) + (2 if is_placeable else 0) + (1 if is_support else 0)
                    menu_height = 36 * num_options + 5 * (num_options + 1)
                    menu_x = card_x
                    menu_y = card_y - menu_height - 5
                    self._open_hand_menu((menu_x, menu_y), clicked_card)
                    return
                self.selected_card = clicked_card
                self.selected_card_hidden = False
                self.selected_pile = None
                self.selected_pile_cards = None
                return

    def _handle_menu_action(self, action: str):
        """Handle menu button action."""
        if action == "start_game":
            self._deck_selector = DeckSelector(self.lang)
            self._state = GameState.DECK_SELECT
        elif action == "build_deck":
            self._deck_builder = DeckBuilder(None, self.lang)  # screen set later
            self._state = GameState.DECK_BUILDER
        elif action == "language":
            # Toggle between EN and JP
            new_lang = "JP" if self.lang == "EN" else "EN"
            self.lang = new_lang
            self._load_locale()
            self._main_menu.set_language(new_lang)
            if self._card_info_panel:
                self._card_info_panel.set_language(new_lang)
        elif action == "exit":
            pygame.quit()
            raise SystemExit

    def _load_decks_and_start_game(self):
        """Load the selected decks into the game board and start the game."""
        player_deck = self._deck_selector.player_deck
        opponent_deck = self._deck_selector.opponent_deck

        # Reset board
        self.engine.board = Board()
        self.engine.player.hand.clear()
        self.engine.opponent.hand.clear()

        # Load decks (expand entries by count, creating copies for each)
        self.engine.board.player_zone.main_deck = [e.card.copy() for e in player_deck.main for _ in range(e.count)]
        self.engine.board.player_zone.cheer_deck = [e.card.copy() for e in player_deck.cheer for _ in range(e.count)]
        self.engine.board.opponent_zone.main_deck = [e.card.copy() for e in opponent_deck.main for _ in range(e.count)]
        self.engine.board.opponent_zone.cheer_deck = [e.card.copy() for e in opponent_deck.cheer for _ in range(e.count)]

        # Place oshi cards on the board
        if player_deck.oshi:
            self.engine.board.player_zone.oshi = player_deck.oshi.card
        if opponent_deck.oshi:
            self.engine.board.opponent_zone.oshi = opponent_deck.oshi.card

        # Shuffle all decks
        random.shuffle(self.engine.board.player_zone.main_deck)
        random.shuffle(self.engine.board.player_zone.cheer_deck)
        random.shuffle(self.engine.board.opponent_zone.main_deck)
        random.shuffle(self.engine.board.opponent_zone.cheer_deck)

        # Clear selection state
        self.selected_card = None
        self.selected_pile = None
        self.selected_pile_cards = None

        # Switch to game state
        self._deck_selector = None
        self._state = GameState.GAME

    def run(self):
        """Main game loop."""
        if os.name == 'nt':   # ignore zoom level for Windows
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except (AttributeError, OSError):
                try:
                    ctypes.windll.user32.SetProcessDPIAware()
                except (AttributeError, OSError):
                    pass

        pygame.init()
        screen = pygame.display.set_mode((self.width, self.height))
        pygame.display.set_caption(self._t("window_title"))
        clock = pygame.time.Clock()

        self._load_assets()
        self._main_menu = MainMenu(self.lang)

        running = True
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    if self._state == GameState.MENU:
                        if event.button == 1:  # Left click only for menu
                            action = self._main_menu.handle_event(event)
                            if action:
                                self._handle_menu_action(action)
                    elif self._state == GameState.DECK_SELECT:
                        if self._deck_selector:
                            result = self._deck_selector.handle_event(event)
                            if result == "back":
                                self._state = GameState.MENU
                                self._deck_selector = None
                            elif result == "start":
                                self._load_decks_and_start_game()
                    elif self._state == GameState.GAME:
                        if event.button == 1:  # Left click only for game
                            self._handle_click(event.pos)
                    elif self._state == GameState.DECK_BUILDER:
                        if self._deck_builder:
                            result = self._deck_builder.handle_event(event)
                            if result == "back":
                                self._state = GameState.MENU
                                self._deck_builder = None
                elif event.type == pygame.MOUSEWHEEL:
                    if self._state == GameState.DECK_SELECT:
                        if self._deck_selector:
                            self._deck_selector.handle_event(event)
                elif event.type == pygame.KEYDOWN:
                    if self._state == GameState.GAME:
                        if self._deck_dropdown_open and self._deck_dropdown_input_active:
                            if event.key == pygame.K_RETURN or event.key == pygame.K_KP_ENTER:
                                    if self._deck_dropdown_input_text.isdigit():
                                        count = int(self._deck_dropdown_input_text)
                                        if count > 0:
                                            self._draw_cards_from_deck(count)
                                    self._close_deck_dropdown()
                            elif event.key == pygame.K_ESCAPE:
                                self._close_deck_dropdown()
                            elif event.key == pygame.K_BACKSPACE:
                                self._deck_dropdown_input_text = self._deck_dropdown_input_text[:-1]
                        if self._holo_power_menu_open and self._holo_power_menu_input_active:
                            if event.key == pygame.K_RETURN or event.key == pygame.K_KP_ENTER:
                                    if self._holo_power_menu_input_text.isdigit():
                                        count = int(self._holo_power_menu_input_text)
                                        if count > 0:
                                            self._move_holo_power_to_archive(count)
                                    self._close_holo_power_menu()
                            elif event.key == pygame.K_ESCAPE:
                                self._close_holo_power_menu()
                            elif event.key == pygame.K_BACKSPACE:
                                self._holo_power_menu_input_text = self._holo_power_menu_input_text[:-1]
                    elif self._state == GameState.DECK_BUILDER:
                        if self._deck_builder:
                            self._deck_builder.handle_event(event)
                elif event.type == pygame.TEXTINPUT:
                    if self._state == GameState.GAME:
                        if self._deck_dropdown_open and self._deck_dropdown_input_active:
                            # only accept digits
                            if event.text.isdigit():
                                self._deck_dropdown_input_text += event.text
                        if self._holo_power_menu_open and self._holo_power_menu_input_active:
                            # only accept digits
                            if event.text.isdigit():
                                self._holo_power_menu_input_text += event.text
                    elif self._state == GameState.DECK_BUILDER:
                        if self._deck_builder:
                            self._deck_builder.handle_event(event)
                elif event.type == pygame.TEXTEDITING:
                    if self._state == GameState.DECK_BUILDER:
                        if self._deck_builder:
                            self._deck_builder.handle_event(event)

            if self._state == GameState.MENU:
                self._main_menu.draw(screen)
            elif self._state == GameState.DECK_SELECT:
                if self._deck_selector:
                    self._deck_selector.draw(screen)
            elif self._state == GameState.GAME:
                screen.fill((255, 255, 255))
                self._draw_board(screen)
                self._draw_info_panel(screen)
                self._draw_hand(screen)
                self._draw_deck_dropdown(screen)
                self._draw_holo_power_menu(screen)
                self._draw_hand_menu(screen)
                self._draw_board_menu(screen)
                self._draw_stack_menu(screen)
                self._draw_cheer_menu(screen)
                self._draw_support_menu(screen)
                self._draw_placement_prompt(screen)
                self._draw_enlarged_card(screen)
            elif self._state == GameState.DECK_BUILDER:
                if self._deck_builder:
                    self._deck_builder.screen = screen
                    self._deck_builder.draw()

            pygame.display.update()
            clock.tick(self.fps)

        pygame.quit()
