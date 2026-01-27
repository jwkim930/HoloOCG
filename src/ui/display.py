import json
import os
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Literal, Optional
import ctypes

import pygame

from definitions import ROOT_DIR
from src.backend.cards import Card
from src.backend.board import PlayerZone
from src.backend.engine import GameEngine


class GameState(Enum):
    """Current state of the game display."""
    MENU = auto()
    GAME = auto()


SlotType = Literal[
    "oshi", "center", "collab",
    "back_0", "back_1", "back_2", "back_3", "back_4",
    "archive", "main_deck", "cheer_deck", "life", "holo_power"
]
PileType = Literal["main_deck", "cheer_deck", "life", "holo_power", "archive"]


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
    ZONE_COLLAB = (293, 54, 114, 171)
    ZONE_CENTER = (498, 54, 114, 171)
    ZONE_OSHI = (712, 57, 114, 171)
    ZONE_BACK = (445, 368, 270, 100)  # area for up to 5 back holomems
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
        self.selected_pile: Optional[PileType] = None  # "main_deck", "cheer_deck", "life", "holo_power"
        self.selected_pile_cards: Optional[list[Card]] = None  # reference to the selected pile
        self._show_enlarged_card: bool = False
        self._turn_button_rect: Optional[pygame.Rect] = None

        # game state
        self._state: GameState = GameState.MENU
        self._menu_button_rects: dict[str, pygame.Rect] = {}

        # calculated dimensions
        self.panel_width = self.width - self.BOARD_WIDTH
        self.info_panel_height = self.height - self.HAND_HEIGHT

        # cached surfaces (loaded once)
        self._board_image: Optional[pygame.Surface] = None
        self._card_back: Optional[pygame.Surface] = None
        self._cheer_back: Optional[pygame.Surface] = None
        self._logo: Optional[pygame.Surface] = None
        self._card_image_cache: dict[str, pygame.Surface] = {}
        self._font: Optional[pygame.font.Font] = None
        self._small_font: Optional[pygame.font.Font] = None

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

        # load logo
        logo_path = os.path.join(ROOT_DIR, "data", "other_images", "game_logo.png")
        self._logo = pygame.image.load(logo_path).convert_alpha()

        # initialize fonts - meiryo supports both Japanese and English characters
        pygame.font.init()
        self._font_name = "Meiryo"
        self._font_size = 40
        self._small_font_size = 28
        self._font = pygame.font.SysFont(self._font_name, self._font_size)
        self._small_font = pygame.font.SysFont(self._font_name, self._small_font_size)

    def _render_text_fit(self, text: str, max_width: int, color: tuple, use_small: bool = True) -> pygame.Surface:
        """Render text, shrinking font size if needed to fit within max_width."""
        base_size = self._small_font_size if use_small else self._font_size
        font = self._small_font if use_small else self._font

        surface = font.render(text, True, color)
        if surface.get_width() <= max_width:
            return surface

        # shrink font until it fits
        for size in range(base_size - 2, 10, -2):
            font = pygame.font.SysFont(self._font_name, size)
            surface = font.render(text, True, color)
            if surface.get_width() <= max_width:
                return surface

        return surface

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

    def _calc_wrapped_height(self, text: str, max_width: int, font_size: int) -> int:
        """Calculate the height needed for wrapped text at a given font size."""
        font = pygame.font.SysFont(self._font_name, font_size)
        line_height = font.get_linesize()

        units = self._split_text_for_wrap(text)
        num_lines = 1
        current_line = ""

        for unit in units:
            if unit == '\n':
                # explicit newline - start new line
                num_lines += 1
                current_line = ""
                continue
            test_line = current_line + unit
            test_width = font.size(test_line)[0]
            if test_width <= max_width:
                current_line = test_line
            else:
                if current_line:
                    num_lines += 1
                current_line = unit.lstrip()

        return num_lines * line_height

    def _find_consistent_font_size(self, texts: list[str], max_width: int, max_height: int,
                                    header_count: int = 0, header_height: int = 45,
                                    spacing: int = 10) -> int:
        """Find the largest font size that fits all texts within max_height.

        Args:
            texts: list of effect/skill texts to display
            max_width: maximum width for text
            max_height: maximum total height available
            header_count: number of headers (art/skill names) that take fixed space
            header_height: height per header
            spacing: spacing between sections
        """
        base_size = self._small_font_size
        min_size = 12

        # height used by headers and spacing
        fixed_height = header_count * header_height + (len(texts) - 1) * spacing

        for font_size in range(base_size, min_size - 1, -2):
            total_text_height = sum(self._calc_wrapped_height(t, max_width, font_size) for t in texts if t)
            if fixed_height + total_text_height <= max_height:
                return font_size

        return min_size

    def _render_text_wrapped(self, text: str, max_width: int, color: tuple,
                              use_small: bool = True, max_height: int = 0,
                              font_size: int = 0) -> tuple[list[pygame.Surface], int]:
        """Render text wrapped to multiple lines, shrinking font if needed.

        Returns a tuple of (list of line surfaces, line height).
        If font_size is specified, uses that size directly without auto-shrinking.
        """
        if font_size > 0:
            # use specified font size
            font = pygame.font.SysFont(self._font_name, font_size)
            line_height = font.get_linesize()

            units = self._split_text_for_wrap(text)
            lines = []
            current_line = ""

            for unit in units:
                if unit == '\n':
                    # explicit newline - flush current line and start new
                    if current_line:
                        lines.append(font.render(current_line.strip(), True, color))
                    else:
                        lines.append(font.render("", True, color))
                    current_line = ""
                    continue
                test_line = current_line + unit
                test_surface = font.render(test_line, True, color)
                if test_surface.get_width() <= max_width:
                    current_line = test_line
                else:
                    if current_line:
                        lines.append(font.render(current_line.strip(), True, color))
                    current_line = unit.lstrip()

            if current_line:
                lines.append(font.render(current_line.strip(), True, color))

            return lines, line_height

        # auto-shrink mode
        base_size = self._small_font_size if use_small else self._font_size
        min_size = 12

        for size in range(base_size, min_size - 1, -2):
            font = pygame.font.SysFont(self._font_name, size)
            line_height = font.get_linesize()

            units = self._split_text_for_wrap(text)
            lines = []
            current_line = ""

            for unit in units:
                if unit == '\n':
                    # explicit newline - flush current line and start new
                    if current_line:
                        lines.append(font.render(current_line.strip(), True, color))
                    else:
                        lines.append(font.render("", True, color))
                    current_line = ""
                    continue
                test_line = current_line + unit
                test_surface = font.render(test_line, True, color)
                if test_surface.get_width() <= max_width:
                    current_line = test_line
                else:
                    if current_line:
                        lines.append(font.render(current_line.strip(), True, color))
                    current_line = unit.lstrip()

            if current_line:
                lines.append(font.render(current_line.strip(), True, color))

            total_height = len(lines) * line_height
            if max_height <= 0 or total_height <= max_height:
                return lines, line_height

        return lines, line_height

    def _get_card_image(self, card: Card, width: int, height: int) -> Optional[pygame.Surface]:
        """Load and cache a scaled card image."""
        card_id = card.data.get("id", "")
        cache_key = f"{card_id}_{card.rarity}_{card.cardset}_{width}_{height}"

        if cache_key in self._card_image_cache:
            return self._card_image_cache[cache_key]

        # try to get image path, fall back to other language if not found
        langs_to_try = [self.lang.lower(), "en" if self.lang.upper() == "JP" else "jp"]
        for lang in langs_to_try:
            img_path = card.get_image(lang)
            if img_path and os.path.exists(img_path):
                img = pygame.image.load(img_path).convert_alpha()
                scaled = pygame.transform.scale(img, (width, height))
                self._card_image_cache[cache_key] = scaled
                return scaled

        return None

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
            if cards is self.selected_pile_cards or top_card == self.selected_card:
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

        card_img = self._get_card_image(card, width, height)
        if card_img:
            if is_player:
                screen.blit(card_img, (x, y))
            else:
                screen.blit(pygame.transform.rotate(card_img, 180), (x, y))
        else:
            self._draw_card_back(screen, x, y, width, height, upsidedown=not is_player)

        # highlight selected card
        if card == self.selected_card:
            highlight_rect = pygame.Rect(x - 2, y - 2, width + 4, height + 4)
            pygame.draw.rect(screen, (255, 200, 0), highlight_rect, 3)

        # draw resting indicator (dimmed overlay)
        if resting:
            overlay = pygame.Surface((width, height), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 100))
            screen.blit(overlay, (x, y))
            # resting indicator
            rest_text = self._render_text_fit(self._locale["resting"], self.ZONE_CARD_SIZE[0] - 15, (255, 255, 255))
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

        if num_cards <= max_no_overlap:
            # no overlap needed - center the cards
            total_width = num_cards * card_width
            start_x = zone_x + (zone_width - total_width) // 2
            spacing = card_width
        else:
            # overlap cards
            start_x = zone_x
            spacing = (zone_width - card_width) // (num_cards - 1) if num_cards > 1 else 0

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
            if zone.oshi == self.selected_card:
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

        text = self._render_text_fit(self._t("turn_indicator"), 100, (120, 114, 85))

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
        text = self._render_text_fit(self._t("turn_end"), button_width - 10, (255, 255, 255))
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
        name_text = self._render_text_fit(pile_name, text_max_width, (0, 0, 0), use_small=False)
        screen.blit(name_text, (info_x, y_offset))
        y_offset += 50

        # Card count
        count_text = self._t("pile_count", count=len(self.selected_pile_cards))
        count_surface = self._render_text_fit(count_text, text_max_width, (80, 80, 80))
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
            text = self._render_text_fit(self._t("select_card"), self.panel_width - 20, (128, 128, 128), use_small=False)
            text_rect = text.get_rect(center=(panel_x + self.panel_width // 2, self.info_panel_height // 2))
            screen.blit(text, text_rect)
            return

        if self.selected_pile is not None:
            self._draw_pile_info_panel(screen, panel_x)
            return

        data = self.selected_card.data
        lang_data = data.get(self.lang.lower(), data.get("en", {}))
        y_offset = 10

        # card image
        card_img = self._get_card_image(self.selected_card, self.INFO_CARD_WIDTH, self.INFO_CARD_HEIGHT)
        self._info_card_rect = pygame.Rect(panel_x + 10, y_offset, self.INFO_CARD_WIDTH, self.INFO_CARD_HEIGHT)
        if card_img:
            screen.blit(card_img, self._info_card_rect.topleft)
        else:
            # show card back as placeholder
            self._draw_card_back(screen, self._info_card_rect.x, self._info_card_rect.y,
                                 self.INFO_CARD_WIDTH, self.INFO_CARD_HEIGHT)
        info_x = panel_x + self.INFO_CARD_WIDTH + 20
        text_max_width = self.panel_width - self.INFO_CARD_WIDTH - 30

        # card name (colored by card color)
        color = data.get("color", "")
        name_color = self.COLOR_RGB_MAP.get(color, (0, 0, 0))
        name = lang_data.get("name", "Unknown")
        name_text = self._render_text_fit(name, text_max_width, name_color, use_small=False)
        screen.blit(name_text, (info_x, y_offset))
        y_offset += 50

        # card type
        card_type_key = data.get("type", "")
        card_type = self._t(f"type_{card_type_key}") if card_type_key else ""
        type_text = self._render_text_fit(card_type, text_max_width, (80, 80, 80))
        screen.blit(type_text, (info_x, y_offset))
        y_offset += 40

        # type-specific info (side panel area)
        if data.get("type") == "holomem":
            hp = data.get("hp", 0)
            level = data.get("level", "")
            hp_text = self._render_text_fit(f"HP: {hp}  |  {level.capitalize()}", text_max_width, (0, 0, 0))
            screen.blit(hp_text, (info_x, y_offset))
            y_offset += 40

            # baton cost
            baton = data.get("baton", {})
            if baton:
                baton_label = self._small_font.render(self._t("baton"), True, (80, 80, 80))
                screen.blit(baton_label, (info_x, y_offset))
                circle_x = info_x + baton_label.get_width() + 10
                circle_y = y_offset + baton_label.get_height() // 2
                circle_radius = 8
                circle_spacing = 20
                for color_name, count in baton.items():
                    rgb = self.COLOR_RGB_MAP.get(color_name, (140, 140, 140))
                    for _ in range(count):
                        pygame.draw.circle(screen, rgb, (circle_x, circle_y), circle_radius)
                        pygame.draw.circle(screen, (60, 60, 60), (circle_x, circle_y), circle_radius, 2)
                        circle_x += circle_spacing
                y_offset += 35

            # tags (wrapped if too long)
            tags = [f"#{tag}" for tag in lang_data.get("tags", [])]
            if tags:
                tag_lines, tag_line_height = self._render_text_wrapped(
                    ', '.join(tags), text_max_width, (100, 100, 100))
                for line_surface in tag_lines:
                    screen.blit(line_surface, (info_x, y_offset))
                    y_offset += tag_line_height

        elif data.get("type") == "oshi":
            life = data.get("life", 0)
            life_text = self._render_text_fit(f"LIFE: {life}", text_max_width, (0, 0, 0))
            screen.blit(life_text, (info_x, y_offset))
            y_offset += 40

        elif data.get("type") == "support":
            subtype_key = data.get("subtype", "")
            subtype = self._t(f"subtype_{subtype_key}") if subtype_key else ""
            limited = self._t("limited") if data.get("limited") else ""
            sub_text = self._render_text_fit(subtype, text_max_width, (80, 80, 80))
            limited_text = self._render_text_fit(limited, text_max_width, (150, 30, 30))
            screen.blit(sub_text, (info_x, y_offset))
            screen.blit(limited_text, (info_x, y_offset + self._font_size))
            y_offset += 80

        # below card image area - arts, skills, or effects
        y_offset = max(y_offset, self.INFO_CARD_HEIGHT + 20)
        full_width = self.panel_width - 20

        if data.get("type") == "holomem":
            # collect arts, keywords, and extra
            arts = data.get("arts", [])
            lang_arts = lang_data.get("arts", [])
            keywords = lang_data.get("keywords", [])
            extra = lang_data.get("extra", "")

            # circle dimensions for cost display
            circle_radius = 10
            circle_spacing = 24

            # collect all header texts with their available widths
            # (art headers have less space due to cost circles)
            all_headers_with_widths = []
            for kw in keywords:
                all_headers_with_widths.append((f"[{kw.get('type', '').capitalize()}] {kw.get('name', '')}", full_width))
            for i, art in enumerate(arts):
                art_name = lang_arts[i].get("name", f"Art {i+1}") if i < len(lang_arts) else f"Art {i+1}"
                damage = str(art.get("damage", 0))
                if art.get("bonus", False):
                    damage += '+'
                # calculate width taken by cost circles
                cost = art.get("cost", {})
                total_circles = sum(cost.values())
                if total_circles > 0:
                    circles_width = circle_radius + (total_circles * circle_spacing) + 5
                else:
                    circles_width = 0
                # calculate width taken by tokkou text
                tokkou = art.get("tokkou", {})
                tokkou_width = 0
                if tokkou.get("damage"):
                    # estimate tokkou text width ("+XX" plus spacing)
                    tokkou_width = self._font.size(f" +{tokkou['damage']}")[0]
                all_headers_with_widths.append((f"{art_name}: {damage}", full_width - circles_width - tokkou_width))
            if extra:
                all_headers_with_widths.append(("[Extra]", full_width))

            # find header font size that fits all headers within their available widths
            header_font_size = self._font_size
            needs_shrink = False
            for header, max_w in all_headers_with_widths:
                test_surface = self._font.render(header, True, (0, 0, 0))
                if test_surface.get_width() > max_w:
                    needs_shrink = True
                    break
            if needs_shrink:
                for size in range(self._font_size - 2, 16, -2):
                    font = pygame.font.SysFont(self._font_name, size)
                    if all(font.size(h)[0] <= max_w for h, max_w in all_headers_with_widths):
                        header_font_size = size
                        break
            header_font = pygame.font.SysFont(self._font_name, header_font_size)

            # collect all effect texts to find consistent effect font size
            all_effects = []
            all_effects.extend(kw.get("effect", "") for kw in keywords)
            all_effects.extend(lang_arts[i].get("effect", "") if i < len(lang_arts) else "" for i in range(len(arts)))
            if extra:
                all_effects.append(extra)

            header_count = len(arts) + len(keywords) + (1 if extra else 0)
            header_height = header_font.get_linesize() + 5
            available_height = self.info_panel_height - y_offset - 10
            effect_font_size = self._find_consistent_font_size(
                all_effects, full_width, available_height,
                header_count=header_count, header_height=header_height, spacing=10)

            # render keywords first (bloom/collab/gift)
            for kw in keywords:
                kw_type = kw.get("type", "").capitalize()
                kw_name = kw.get("name", "")
                kw_header = header_font.render(f"[{kw_type}] {kw_name}", True, (0, 0, 100))
                screen.blit(kw_header, (panel_x + 10, y_offset))
                y_offset += header_height

                kw_effect = kw.get("effect", "")
                if kw_effect:
                    effect_lines, effect_line_height = self._render_text_wrapped(
                        kw_effect, full_width, (60, 60, 60), font_size=effect_font_size)
                    for line_surface in effect_lines:
                        screen.blit(line_surface, (panel_x + 10, y_offset))
                        y_offset += effect_line_height
                    y_offset += 10

            # render arts
            for i, art in enumerate(arts):
                # draw cost circles
                cost = art.get("cost", {})
                circle_x = panel_x + 10 + circle_radius
                circle_y = y_offset + header_height // 2
                for color_name, count in cost.items():
                    rgb = self.COLOR_RGB_MAP.get(color_name, (140, 140, 140))
                    for _ in range(count):
                        pygame.draw.circle(screen, rgb, (circle_x, circle_y), circle_radius)
                        pygame.draw.circle(screen, (60, 60, 60), (circle_x, circle_y), circle_radius, 2)
                        circle_x += circle_spacing

                # render art name and damage after circles
                art_name = lang_arts[i].get("name", f"Art {i+1}") if i < len(lang_arts) else f"Art {i+1}"
                damage = str(art.get("damage", 0))
                if art.get("bonus", False):
                    damage += '+'
                art_header = header_font.render(f"{art_name}: {damage}", True, (0, 0, 0))
                text_x = circle_x + 5 if cost else panel_x + 10
                screen.blit(art_header, (text_x, y_offset))

                # render tokkou (color critical) after damage
                tokkou = art.get("tokkou", {})
                if tokkou.get("damage"):
                    tokkou_color = self.COLOR_RGB_MAP.get(tokkou.get("color", ""), (140, 140, 140))
                    tokkou_text = header_font.render(f" +{tokkou['damage']}", True, tokkou_color)
                    screen.blit(tokkou_text, (text_x + art_header.get_width(), y_offset))

                y_offset += header_height

                art_effect = lang_arts[i].get("effect", "") if i < len(lang_arts) else ""
                if art_effect:
                    effect_lines, effect_line_height = self._render_text_wrapped(
                        art_effect, full_width, (60, 60, 60), font_size=effect_font_size)
                    for line_surface in effect_lines:
                        screen.blit(line_surface, (panel_x + 10, y_offset))
                        y_offset += effect_line_height
                    y_offset += 10

            # render extra info at the bottom
            if extra:
                extra_header = header_font.render("[Extra]", True, (239, 168, 65))
                screen.blit(extra_header, (panel_x + 10, y_offset))
                y_offset += header_height

                effect_lines, effect_line_height = self._render_text_wrapped(
                    extra, full_width, (60, 60, 60), font_size=effect_font_size)
                for line_surface in effect_lines:
                    screen.blit(line_surface, (panel_x + 10, y_offset))
                    y_offset += effect_line_height

        elif data.get("type") == "oshi":
            # oshi and sp skills displayed below card image
            skills = lang_data.get("skills", {})
            skill_powers = data.get("skill_powers", {})

            # collect all skill effects to find consistent font size
            skill_effects = [skills.get(st, {}).get("effect", "") for st in ["oshi", "sp"]]
            available_height = self.info_panel_height - y_offset - 10
            effect_font_size = self._find_consistent_font_size(
                skill_effects, full_width, available_height,
                header_count=2, header_height=45, spacing=10)

            for skill_type in ["oshi", "sp"]:
                skill = skills.get(skill_type, {})
                skill_name = skill.get("name", skill_type.upper())
                skill_power = skill_powers.get(skill_type, 0)
                # skill name + power (larger)
                skill_header = self._render_text_fit(f"{skill_name} ({skill_power})", full_width, (0, 0, 0), use_small=False)
                screen.blit(skill_header, (panel_x + 10, y_offset))
                y_offset += 45

                # skill effect (smaller, consistent size)
                skill_effect = skill.get("effect", "")
                if skill_effect:
                    effect_lines, effect_line_height = self._render_text_wrapped(
                        skill_effect, full_width, (60, 60, 60), font_size=effect_font_size)
                    for line_surface in effect_lines:
                        screen.blit(line_surface, (panel_x + 10, y_offset))
                        y_offset += effect_line_height
                    y_offset += 10  # spacing between skills

        else:
            # support and cheer cards - effect text
            effect = lang_data.get("effect", "")
            if effect:
                available_height = self.info_panel_height - y_offset - 10
                effect_lines, effect_line_height = self._render_text_wrapped(
                    effect, full_width, (60, 60, 60), max_height=available_height)
                for line_surface in effect_lines:
                    screen.blit(line_surface, (panel_x + 10, y_offset))
                    y_offset += effect_line_height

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
            if card == self.selected_card:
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

        # Check center slot (face-up)
        if zone.center and check_slot_click(self.ZONE_CENTER):
            return BoardClickResult(slot="center", is_opponent=is_opponent, zone=zone,
                                    card=zone.center["card"],
                                    attached_cheers=zone.center["attached_cheers"])

        # Check collab slot (face-up)
        if zone.collab and check_slot_click(self.ZONE_COLLAB):
            return BoardClickResult(slot="collab", is_opponent=is_opponent, zone=zone,
                                    card=zone.collab["card"],
                                    attached_cheers=zone.collab["attached_cheers"])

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
                        back_index=slot_idx, resting=slot.get("resting", False)
                    )

        # Check archive (face-up pile)
        if zone.archive and check_pile_click(self.ZONE_ARCHIVE):
            return BoardClickResult(slot="archive", is_opponent=is_opponent, zone=zone,
                                    pile=zone.archive, pile_name="archive")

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

        # check if click is on info panel card image
        if hasattr(self, '_info_card_rect') and self._info_card_rect.collidepoint(x, y):
            if self.selected_card is not None:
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
                    self.selected_card = click_result.card
                    self.selected_pile = None
                    self.selected_pile_cards = None
                elif click_result.is_pile:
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
                self.selected_card = self.engine.player.hand[i]
                self.selected_pile = None
                self.selected_pile_cards = None
                return

    def _draw_menu(self, screen: pygame.Surface):
        """Draw the main menu screen."""
        # background
        screen.fill((30, 30, 40))

        # draw logo centered in upper portion
        if self._logo:
            logo_scale = min(800 / self._logo.get_width(), 400 / self._logo.get_height())
            scaled_width = int(self._logo.get_width() * logo_scale)
            scaled_height = int(self._logo.get_height() * logo_scale)
            scaled_logo = pygame.transform.scale(self._logo, (scaled_width, scaled_height))
            logo_x = (self.width - scaled_width) // 2
            logo_y = 100
            screen.blit(scaled_logo, (logo_x, logo_y))

        # menu buttons
        button_width = 300
        button_height = 60
        button_spacing = 20
        button_x = (self.width - button_width) // 2
        start_y = 550

        buttons = [
            ("start_game", self._t("menu_start_game")),
            ("build_deck", self._t("menu_build_deck")),
            ("settings", self._t("menu_settings")),
            ("exit", self._t("menu_exit")),
        ]

        for i, (key, label) in enumerate(buttons):
            button_y = start_y + i * (button_height + button_spacing)
            button_rect = pygame.Rect(button_x, button_y, button_width, button_height)
            self._menu_button_rects[key] = button_rect

            # draw button background
            pygame.draw.rect(screen, (60, 60, 70), button_rect)
            pygame.draw.rect(screen, (100, 100, 120), button_rect, 2)

            # draw button text
            text = self._render_text_fit(label, button_width - 20, (255, 255, 255), use_small=False)
            text_rect = text.get_rect(center=button_rect.center)
            screen.blit(text, text_rect)

    def _handle_menu_click(self, pos: tuple[int, int]):
        """Handle mouse click on the menu screen."""
        x, y = pos

        for key, rect in self._menu_button_rects.items():
            if rect.collidepoint(x, y):
                if key == "start_game":
                    self._state = GameState.GAME
                elif key == "build_deck":
                    pass  # placeholder
                elif key == "settings":
                    pass  # placeholder
                elif key == "exit":
                    pygame.quit()
                    raise SystemExit
                return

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

        running = True
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    if event.button == 1:  # Left click
                        if self._state == GameState.MENU:
                            self._handle_menu_click(event.pos)
                        elif self._state == GameState.GAME:
                            self._handle_click(event.pos)

            if self._state == GameState.MENU:
                self._draw_menu(screen)
            elif self._state == GameState.GAME:
                screen.fill((255, 255, 255))
                self._draw_board(screen)
                self._draw_info_panel(screen)
                self._draw_hand(screen)
                self._draw_enlarged_card(screen)

            pygame.display.update()
            clock.tick(self.fps)

        pygame.quit()
