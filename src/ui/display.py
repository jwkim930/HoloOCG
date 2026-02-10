import json
import math
import os
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Literal, Optional
import ctypes

import pygame

from definitions import ROOT_DIR, WINDOW_WIDTH, WINDOW_HEIGHT, FONT_NAME
from src.backend.actions import GameAction, ActionParams, ActionDispatcher
from src.backend.cards import Card, Deck
from src.backend.board import Board, PlayerZone, HolomemSlot, BackHolomemSlot
from src.backend.engine import GameEngine
from src.backend.network import NetworkManager, ConnectionState
from src.ui.card_info_panel import CardInfoPanel
from src.ui.connection_screen import ConnectionScreen
from src.ui.deck_builder import DeckBuilder
from src.ui.deck_selector import DeckSelector
from src.ui.main_menu import MainMenu
from src.ui.display_util import render_text_fit, calc_centered_spacing,get_rotated_surface, draw_card_highlight
from src.ui.board_modes import BoardModeHandler
from src.ui.context_menu import MenuId, MenuButton
from src.ui.menu_manager import MenuManager


class GameState(Enum):
    """Current state of the game display."""
    MENU = auto()
    CONNECTION = auto()
    DECK_SELECT = auto()
    GAME = auto()
    DECK_BUILDER = auto()


SlotType = Literal[
    "oshi", "center", "collab", "back",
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
    attached_cheers: Deck = field(default_factory=Deck)
    back_index: Optional[int] = None  # for back row cards
    resting: bool = False  # for back row cards
    face_up: bool = True  # for holomem slots

    # For pile clicks
    pile: Optional[Deck] = None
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
    BOARD_WIDTH = WINDOW_HEIGHT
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
        self.width = WINDOW_WIDTH
        self.height = WINDOW_HEIGHT
        self.lang = engine.player.lang
        self.fps = fps

        # load locale
        self._load_locale()

        # ui state only
        self.selected_card: Optional[Card] = None
        self.selected_card_hidden: bool = False  # True if opponent's face-down card
        self.selected_pile: Optional[PileType] = None  # "main_deck", "cheer_deck", "life", "holo_power"
        self.selected_pile_cards: Optional[Deck] = None  # reference to the selected pile
        self._show_enlarged_card: bool = False
        self._turn_button_rect: Optional[pygame.Rect] = None
        self._die_button_rect: Optional[pygame.Rect] = None
        self._show_mode: bool = False
        self._show_selected: set[int] = set()
        self._show_confirm_rect: Optional[pygame.Rect] = None
        self._show_cancel_rect: Optional[pygame.Rect] = None

        # game state
        self._state: GameState = GameState.MENU
        self._main_menu: Optional[MainMenu] = None
        self._deck_builder: Optional[DeckBuilder] = None
        self._deck_selector: Optional[DeckSelector] = None
        self._connection_screen: Optional[ConnectionScreen] = None

        # Network / action dispatch
        self._network: Optional[NetworkManager] = None
        self._dispatcher = ActionDispatcher(engine)

        # Opponent action notification
        self._opponent_notification: str = ""
        self._opponent_notification_timer: float = 0.0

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

        # Peek mode
        self.peek_mode: bool = False
        self.peek_cards: Optional[Deck] = None
        self._peek_cards_rects: Optional[list[pygame.Rect]] = None   # updated by draw_peek_mode
        self._peek_scroll: int = 0
        self._peek_source: Optional[str] = None   # "deck", "archive", "support", "stack"
        self._peek_is_opponent: bool = False
        self._peek_slot_data: Optional[HolomemSlot] = None  # for stack peek: reference to the slot

        # Unified menu manager for all context menus
        self._menu_manager = MenuManager(self.engine, self._t)

        # Board mode handler (consolidated mode handling)
        self._board_mode_handler = BoardModeHandler(self, self._menu_manager)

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

    # ========== Network / Dispatch ==========

    # action_type -> locale key (uses new action_* keys for ambiguous ones, existing keys otherwise)
    _ACTION_LOCALE_MAP = {
        "hand_to_deck": "action_hand_to_deck",
        "hand_to_deck_bottom": "to_deck_bottom",
        "all_hand_to_deck": "all_to_deck",
        "hand_to_archive": "action_hand_to_archive",
        "play_support": "action_play_support",
        "support_to_archive": "to_archive",
        "archive_to_support_in_effect": "to_stage",
        "slot_to_archive": "action_slot_to_archive",
        "slot_to_hand": "action_slot_to_hand",
        "flip_card": "flip",
        "deck_peek_to_hand": "action_deck_to_hand",
        "archive_to_hand": "action_archive_to_hand",
        "stack_to_hand": "action_stack_to_hand",
        "deck_peek_to_archive": "action_deck_to_archive",
        "stack_to_archive": "action_stack_to_archive",
        "deck_peek_to_bottom": "to_deck_bottom",
        "archive_to_deck": "action_archive_to_deck",
        "stack_to_deck": "action_stack_to_deck",
        "draw_cards": "action_draw",
        "shuffle_deck": "shuffle",
        "deck_to_holo_power": "to_holo_power",
        "reset_damage": "reset_damage",
        "rest_wake": "rest",
        "life_to_deck": "to_deck",
        "switch_turn": "turn_end",
        "bloom": "bloom",
        "move_holomem": "move",
        "attach_cheer": "action_attach_cheer",
        "attach_support": "action_attach_support",
        "place_holomem": "action_place",
        "holo_power_to_archive": "action_holo_power_to_archive",
        "cheer_to_life": "to_life",
        "damage": "damage",
    }

    def _action_label(self, action: GameAction) -> str:
        """Get localized label for an action."""
        key = self._ACTION_LOCALE_MAP.get(action.action_type)
        if key:
            # Pass params for keys that use format args (e.g. action_draw uses {count})
            count = action.params.count
            if count is not None:
                return self._t(key, count=count)
            return self._t(key)
        return action.action_type.replace("_", " ").capitalize()

    def _dispatch(self, action: GameAction):
        """Execute a game action locally (and send to peer if in network mode)."""
        self._dispatcher.execute(action)

    def _process_network_messages(self):
        """Process incoming network messages. Called each frame when in network mode."""
        if not self._network:
            return

        # Check for connection loss (detected by recv thread)
        if self._network.state in (ConnectionState.DISCONNECTED, ConnectionState.ERROR):
            self._opponent_notification = self._t("network_disconnected")
            self._opponent_notification_timer = float('inf')   # notification stays on
            self._network = None
            self._dispatcher.network = None
            return

        for msg in self._network.poll_messages():
            msg_type = msg.get("type")
            if msg_type == "action":
                action = GameAction.from_dict(msg["action"])
                self._dispatcher.execute_remote(action)
                # Show opponent notification
                self._opponent_notification = f"{self._network.peer_name}: {self._action_label(action)}"
                self._opponent_notification_timer = 2.0
            elif msg_type == "show_card":
                uids = msg.get("uids", [])
                cards = []
                for uid in uids:
                    card = self.engine.opponent.hand.find_by_uid(uid)
                    if card:
                        cards.append(card)
                if cards:
                    self.enter_peek_mode(cards, "hand", is_opponent=True)
                self._opponent_notification = self._t("show_card_notify", name=self._network.peer_name)
                self._opponent_notification_timer = 3.0
            elif msg_type == "die_roll":
                name = msg.get("name", self._network.peer_name)
                result = msg.get("result", "?")
                self._opponent_notification = self._t("die_result", name=name, result=result)
                self._opponent_notification_timer = 3.0
            elif msg_type == "peek":
                source_label = msg.get("source", "")
                self._opponent_notification = f"{self._network.peer_name}: {self._t('peek_deck')} ({source_label})"
                self._opponent_notification_timer = 2.0
            elif msg_type == "disconnect":
                self._network.disconnect()
                self._network = None
                self._dispatcher.network = None
                self._opponent_notification = self._t("network_disconnected")
                self._opponent_notification_timer = float('inf')   # notification stays on
                return

    def _draw_opponent_notification(self, screen: pygame.Surface, dt: float):
        """Draw opponent action notification banner if active."""
        if self._opponent_notification_timer <= 0:
            return
        self._opponent_notification_timer -= dt
        if self._opponent_notification_timer <= 0:
            self._opponent_notification = ""
            return

        text = render_text_fit(self._opponent_notification, 500, FONT_NAME, 28, (255, 255, 255))
        padding = 10
        bg_width = text.get_width() + padding * 2
        bg_height = text.get_height() + padding * 2
        bg_x = (self.BOARD_WIDTH - bg_width) // 2
        bg_y = 30

        bg_rect = pygame.Rect(bg_x, bg_y, bg_width, bg_height)
        pygame.draw.rect(screen, (50, 40, 40), bg_rect)
        pygame.draw.rect(screen, (120, 80, 80), bg_rect, 2)
        text_rect = text.get_rect(center=bg_rect.center)
        screen.blit(text, text_rect)

    # ========== Mode State Properties ==========

    @property
    def cheer_mode(self) -> bool:
        """Whether cheer attachment mode is active."""
        return self._board_mode_handler.cheer_mode

    @property
    def support_attach_mode(self) -> bool:
        """Whether support attachment mode is active."""
        return self._board_mode_handler.support_attach_mode

    @property
    def move_mode(self) -> bool:
        """Whether move mode is active."""
        return self._board_mode_handler.move_mode

    @property
    def bloom_mode(self) -> bool:
        """Whether bloom mode is active."""
        return self._board_mode_handler.bloom_mode

    @property
    def placement_mode(self) -> bool:
        """Whether placement mode is active."""
        return self._board_mode_handler.placement_mode

    @property
    def support_attach_card(self) -> Optional['Card']:
        """The card being attached in support attachment mode."""
        return self._board_mode_handler.support_attach_card

    @property
    def show_mode(self) -> bool:
        """Whether show-to-opponent mode is active."""
        return self._show_mode

    # ========== Card Display Helpers ==========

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
        self._font_size = 40
        self._small_font_size = 28
        self._font = pygame.font.SysFont(FONT_NAME, self._font_size)
        self._small_font = pygame.font.SysFont(FONT_NAME, self._small_font_size)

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
        return None


    def _draw_card_back(self, screen: pygame.Surface, x: int, y: int,
                         width: int, height: int, is_cheer: bool = False,
                         sideways: bool = False, upsidedown: bool = False):
        """Draw a face-down card (card back image)."""
        back_img = self._cheer_back if is_cheer else self._card_back
        transformed = get_rotated_surface(back_img, width, height, sideways, upsidedown)
        screen.blit(transformed, (x, y))

    def transform_zone_pos(self, zone_rect: tuple, y_base: int, flipped: bool) -> tuple:
        """Transform zone position for player or opponent half."""
        zx, zy, zw, zh = zone_rect
        if flipped:
            zx = self.BOARD_WIDTH - zx - zw
            zy = self.BOARD_HALF_HEIGHT - zy - zh
        return zx, y_base + zy, zw, zh

    def _draw_pile_with_count(self, screen: pygame.Surface, cards: Deck,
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
            top_card = cards.peek()[0]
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
            draw_card_highlight(screen, x, y, width, height, "selection")

        # draw count if more than 1
        if len(cards) > 1:
            count_font = pygame.font.SysFont(FONT_NAME, 24)
            count_text = count_font.render(str(len(cards)), True, (255, 255, 255))
            # background circle for count
            count_x = x + width - 12
            count_y = y + height - 12
            pygame.draw.circle(screen, (0, 0, 0), (count_x, count_y), 15)
            text_rect = count_text.get_rect(center=(count_x, count_y))
            screen.blit(count_text, text_rect)

    def _draw_holomem_slot(self, screen: pygame.Surface, slot: HolomemSlot | None,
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
            draw_card_highlight(screen, x, y, width, height, "selection")
        # highlight valid bloom targets in pink (only for player's cards)
        elif self.bloom_mode and is_player and self._board_mode_handler.can_bloom_onto(slot):
            draw_card_highlight(screen, x, y, width, height, "bloom")
        # highlight valid cheer targets in orange (only for player's cards)
        elif self.cheer_mode and is_player and slot is not None:
            draw_card_highlight(screen, x, y, width, height, "cheer")
        # highlight valid support attachment targets in green (only for player's cards)
        elif self.support_attach_mode and is_player and slot is not None:
            from src.backend.board import PlayerZone
            if self.support_attach_card and PlayerZone.can_attach_support(slot, self.support_attach_card):
                draw_card_highlight(screen, x, y, width, height, "support")

        # draw resting indicator (dimmed overlay)
        if resting:
            overlay = pygame.Surface((width, height), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 100))
            screen.blit(overlay, (x, y))
            # resting indicator
            rest_text = render_text_fit(self._locale["resting"], self.ZONE_CARD_SIZE[0] - 15, FONT_NAME, self._small_font_size, (255, 255, 255))
            if is_player:
                screen.blit(rest_text, (x + 12, y + 30))
            else:
                screen.blit(rest_text, (x + 12, y + 30))

        # draw attached cheers as colored circles at bottom of card
        attached = slot.get("attached_cheers", Deck())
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

            for i, cheer in enumerate(attached.cards):
                circle_x = start_x + i * spacing
                cheer_color = cheer.data.get("color", "white")
                rgb = self.COLOR_RGB_MAP.get(cheer_color, (180, 180, 180))
                pygame.draw.circle(screen, rgb, (circle_x, circle_y), circle_radius)
                pygame.draw.circle(screen, (60, 60, 60), (circle_x, circle_y), circle_radius, 2)

        # draw attached supports as small squares at top of card
        attached_supports = slot.get("attached_supports", Deck())
        if attached_supports:
            square_size = 14
            square_y = y + 4  # 4px from top edge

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

            for i, support in enumerate(attached_supports.cards):
                square_x = start_x + i * spacing
                subtype = support.data.get("subtype", "")
                rgb = support_colors.get(subtype, (150, 150, 150))
                rect = pygame.Rect(square_x, square_y, square_size, square_size)
                pygame.draw.rect(screen, rgb, rect)
                pygame.draw.rect(screen, (60, 60, 60), rect, 2)

        # draw damage indicator (play button triangle)
        damage = slot.get("damage", 0)
        if damage > 0:
            if damage >= 150:
                tri_color = (209, 64, 64)
            elif damage >= 100:
                tri_color = (62, 114, 183)
            elif damage >= 50:
                tri_color = (243, 211, 69)
            else:
                tri_color = (142, 192, 114)

            tri_size = 46
            tri_cx = x + width // 2
            tri_cy = y + height // 2
            h = int(tri_size * 0.866)
            r = 6  # corner rounding radius

            # Equilateral triangle vertices pointing right
            pts = [
                (tri_cx + h * 2 // 3, tri_cy),                   # right tip
                (tri_cx - h // 3, tri_cy - tri_size // 2),        # top-left
                (tri_cx - h // 3, tri_cy + tri_size // 2),        # bottom-left
            ]

            # Inset circle centers (shrink each vertex toward centroid by r)
            cx_avg = sum(p[0] for p in pts) / 3
            cy_avg = sum(p[1] for p in pts) / 3
            centers = []
            for px, py in pts:
                dx, dy = px - cx_avg, py - cy_avg
                dist = (dx ** 2 + dy ** 2) ** 0.5
                if dist > 0:
                    centers.append((px - r * dx / dist, py - r * dy / dist))
                else:
                    centers.append((px, py))

            # 1) Inner triangle connecting circle centers
            pygame.draw.polygon(screen, tri_color, [(int(c[0]), int(c[1])) for c in centers])

            # 2) Rectangles between each pair of adjacent circle centers
            for i in range(3):
                c1 = centers[i]
                c2 = centers[(i + 1) % 3]
                edx, edy = c2[0] - c1[0], c2[1] - c1[1]
                length = (edx ** 2 + edy ** 2) ** 0.5
                if length == 0:
                    continue
                nx, ny = -edy / length * r, edx / length * r
                rect_pts = [
                    (int(c1[0] + nx), int(c1[1] + ny)),
                    (int(c2[0] + nx), int(c2[1] + ny)),
                    (int(c2[0] - nx), int(c2[1] - ny)),
                    (int(c1[0] - nx), int(c1[1] - ny)),
                ]
                pygame.draw.polygon(screen, tri_color, rect_pts)

            # 3) Circles at each corner
            for c in centers:
                pygame.draw.circle(screen, tri_color, (int(c[0]), int(c[1])), r)

            # 4) Outline: arcs at corners + straight lines between them
            border_color = (40, 40, 40)
            # Compute outward normal angle (pygame arc convention) for each edge
            edge_angles = []
            for i in range(3):
                c1 = centers[i]
                c2 = centers[(i + 1) % 3]
                edx, edy = c2[0] - c1[0], c2[1] - c1[1]
                length = (edx ** 2 + edy ** 2) ** 0.5
                # Outward normal candidates (screen coords, y-down)
                n1 = (-edy / length, edx / length)
                n2 = (edy / length, -edx / length)
                # Pick the one pointing away from centroid
                mid_x, mid_y = (c1[0] + c2[0]) / 2, (c1[1] + c2[1]) / 2
                to_mid = (mid_x - cx_avg, mid_y - cy_avg)
                nx, ny = n1 if n1[0] * to_mid[0] + n1[1] * to_mid[1] > 0 else n2
                # Convert to pygame arc angle (math convention, y-up)
                edge_angles.append(math.atan2(-ny, nx))

            for i in range(3):
                # Arc at corner i: from incoming edge normal to outgoing edge normal
                start_angle = edge_angles[(i - 1) % 3]
                stop_angle = edge_angles[i]
                if stop_angle < start_angle:
                    stop_angle += 2 * math.pi
                arc_rect = pygame.Rect(int(centers[i][0]) - r, int(centers[i][1]) - r, 2 * r, 2 * r)
                pygame.draw.arc(screen, border_color, arc_rect, start_angle, stop_angle, 2)

                # Straight line for edge i
                angle = edge_angles[i]
                c1 = centers[i]
                c2 = centers[(i + 1) % 3]
                p1 = (int(c1[0] + r * math.cos(angle)), int(c1[1] - r * math.sin(angle)))
                p2 = (int(c2[0] + r * math.cos(angle)), int(c2[1] - r * math.sin(angle)))
                pygame.draw.line(screen, border_color, p1, p2, 2)

            text_color = (255, 255, 255) if damage >= 100 else (0, 0, 0)
            font = pygame.font.SysFont(FONT_NAME, 18)
            text_surface = font.render(str(damage), True, text_color)
            text_rect = text_surface.get_rect(center=(int(cx_avg + h // 9), tri_cy))
            screen.blit(text_surface, text_rect)

    def _draw_back_row(self, screen: pygame.Surface, back_slots: list[BackHolomemSlot],
                       zone_x: int, zone_y: int, zone_width: int, zone_height: int, is_player: bool):
        """Draw the back row holomems with overlap if needed."""
        if not back_slots:
            return

        card_width, card_height = self.ZONE_CARD_SIZE
        num_cards = len(back_slots)

        # Calculate centered positions with overlap if needed
        offset, spacing = calc_centered_spacing(zone_width, card_width, num_cards, max_no_overlap=3)
        start_x = zone_x + offset
        card_y = zone_y + (zone_height - card_height) // 2

        for idx, slot in enumerate(back_slots):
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

        text = render_text_fit(self._t("turn_indicator"), 100, FONT_NAME, self._small_font_size, (120, 114, 85))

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
        """Draw the turn switch button and die toss button at the center of the board."""
        button_width = 120
        button_height = 40
        gap = 10
        total_width = button_width * 2 + gap
        start_x = (self.BOARD_WIDTH - total_width) // 2
        button_y = self.BOARD_HALF_HEIGHT - button_height // 2

        # Turn end button
        self._turn_button_rect = pygame.Rect(start_x, button_y, button_width, button_height)
        pygame.draw.rect(screen, (60, 60, 60), self._turn_button_rect)
        pygame.draw.rect(screen, (200, 200, 200), self._turn_button_rect, 2)
        text = render_text_fit(self._t("turn_end"), button_width - 10, FONT_NAME, self._small_font_size, (255, 255, 255))
        text_rect = text.get_rect(center=self._turn_button_rect.center)
        screen.blit(text, text_rect)

        # Die toss button
        die_x = start_x + button_width + gap
        self._die_button_rect = pygame.Rect(die_x, button_y, button_width, button_height)
        pygame.draw.rect(screen, (60, 60, 60), self._die_button_rect)
        pygame.draw.rect(screen, (200, 200, 200), self._die_button_rect, 2)
        die_text = render_text_fit(self._t("die_toss"), button_width - 10, FONT_NAME, self._small_font_size, (255, 255, 255))
        die_text_rect = die_text.get_rect(center=self._die_button_rect.center)
        screen.blit(die_text, die_text_rect)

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
        name_text = render_text_fit(pile_name, text_max_width, FONT_NAME, self._font_size, (0, 0, 0))
        screen.blit(name_text, (info_x, y_offset))
        y_offset += 50

        # Card count
        count_text = self._t("pile_count", count=len(self.selected_pile_cards))
        count_surface = render_text_fit(count_text, text_max_width, FONT_NAME, self._small_font_size, (80, 80, 80))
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
            text = render_text_fit(self._t("select_card"), self.panel_width - 20, FONT_NAME, self._font_size, (128, 128, 128))
            text_rect = text.get_rect(center=(panel_x + self.panel_width // 2, self.info_panel_height // 2))
            screen.blit(text, text_rect)
            return

        # For face-down piles (except support_in_effect and archive), show pile info
        if (self.selected_card is None
            and self.selected_pile is not None
            and self.selected_pile not in ["support_in_effect", "archive"]):
            self._draw_pile_info_panel(screen, panel_x)
            return

        # If card is hidden (opponent's face-down holomem), show limited info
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
            name_text = render_text_fit(self._t("type_holomem"), text_max_width, FONT_NAME, self._font_size, (0, 0, 0))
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
        for i, card in enumerate(self.engine.player.hand.cards):
            card_x = start_x + i * spacing
            card_y = hand_y + self.HAND_PADDING

            # get card image or draw card back as placeholder
            card_img = self._get_card_image(card, card_width, card_height)
            if card_img:
                screen.blit(card_img, (card_x, card_y))
            else:
                self._draw_card_back(screen, card_x, card_y, card_width, card_height)

            # highlight selected card
            if self._show_mode and card.uid in self._show_selected:
                draw_card_highlight(screen, card_x, card_y, card_width, card_height, "show")
            elif card is self.selected_card:
                draw_card_highlight(screen, card_x, card_y, card_width, card_height, "selection")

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

    _PEEK_SOURCE_LOCALE = {
        "deck": "pile_main_deck",
        "archive": "pile_archive",
        "support": "pile_support_in_effect",
        "stack": "view_stack",
    }

    def enter_peek_mode(self, cards: list[Card], source: str, is_opponent: bool = False,
                        slot_data: HolomemSlot = None):
        """Enter peek mode with the given cards."""
        self.peek_mode = True
        self.peek_cards = Deck(cards)
        self._peek_scroll = 0
        self._peek_source = source
        self._peek_is_opponent = is_opponent
        self._peek_slot_data = slot_data

        # Notify opponent when peeking at own cards
        if not is_opponent and self._network and self._network.state == ConnectionState.IN_GAME:
            label = self._t(self._PEEK_SOURCE_LOCALE.get(source, source))
            if source == "deck":
                label = f"{label} ({len(cards)})"
            self._network.send_message({"type": "peek", "source": label})

    def close_peek_mode(self):
        """Exit peek mode and clear all peek state."""
        self.peek_mode = False
        self.peek_cards = None
        self._peek_source = None
        self._peek_is_opponent = False
        self._peek_slot_data = None

    def enter_show_mode(self):
        """Enter show mode with the currently selected card pre-toggled."""
        self._show_mode = True
        self._show_selected = set()
        if self.selected_card:
            self._show_selected.add(self.selected_card.uid)

    def exit_show_mode(self):
        """Exit show mode without sending."""
        self._show_mode = False
        self._show_selected.clear()

    def _confirm_show_mode(self):
        """Send selected cards to opponent and exit show mode."""
        if not self._show_selected:
            self.exit_show_mode()
            return
        uids = [c.uid for c in self.engine.player.hand.cards if c.uid in self._show_selected]
        self._opponent_notification = self._t("show_card_notify", name=self.engine.player.name)
        self._opponent_notification_timer = 3.0
        if self._network and self._network.state == ConnectionState.IN_GAME:
            self._network.send_message({"type": "show_card", "uids": uids})
        self.exit_show_mode()

    def _handle_show_mode_hand_click(self, x: int, y: int):
        """Toggle card selection in show mode."""
        hand_y = self.info_panel_height
        if y < hand_y or not self.engine.player.hand:
            return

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

        for i in range(num_cards - 1, -1, -1):
            card_x = start_x + i * spacing
            card_y = hand_y + self.HAND_PADDING
            card_rect = pygame.Rect(card_x, card_y, card_width, card_height)
            if card_rect.collidepoint(x, y):
                uid = self.engine.player.hand.cards[i].uid
                if uid in self._show_selected:
                    self._show_selected.discard(uid)
                else:
                    self._show_selected.add(uid)
                return

    def _peek_stack_slot_name(self) -> Optional[str]:
        """Get the slot name for the current stack peek slot_data."""
        if not self._peek_slot_data:
            return None
        zone = self.engine.board.player_zone
        if self._peek_slot_data is zone.center:
            return "center"
        if self._peek_slot_data is zone.collab:
            return "collab"
        for i, slot in enumerate(zone.back):
            if self._peek_slot_data is slot:
                return "back"
        return None

    def _peek_stack_back_index(self) -> Optional[int]:
        """Get the back index for the current stack peek slot_data."""
        if not self._peek_slot_data:
            return None
        zone = self.engine.board.player_zone
        for i, slot in enumerate(zone.back):
            if self._peek_slot_data is slot:
                return i
        return None

    def _draw_peek_mode(self, screen: pygame.Surface):
        """Draw the peek mode overlay."""
        if not self.peek_mode or not self.peek_cards:
            return

        # dim board area
        overlay = pygame.Surface((self.BOARD_WIDTH, self.height), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        screen.blit(overlay, (0, 0))

        # grid layout: max 4 columns
        cols = 3
        padding = 20
        card_width = int((self.BOARD_WIDTH - (cols + 1) * padding) / cols)
        card_ratio = 400 / 559
        card_height = int(card_width / card_ratio)

        # clamp scroll
        num_cards = len(self.peek_cards)
        rows = (num_cards + cols - 1) // cols
        total_content_height = rows * (card_height + padding) + padding
        max_scroll = max(0, total_content_height - self.height)
        self._peek_scroll = max(0, min(self._peek_scroll, max_scroll))

        # draw cards in grid
        self._peek_cards_rects = []
        for i, card in enumerate(self.peek_cards.cards):
            col = i % cols
            row = i // cols
            card_x = (col + 1) * padding + col * card_width
            card_y = padding + row * (card_height + padding) - self._peek_scroll

            rect = pygame.Rect(card_x, card_y, card_width, card_height)
            self._peek_cards_rects.append(rect)

            # skip drawing if off-screen
            if card_y + card_height < 0 or card_y > self.height:
                continue

            card_img = self._get_card_image(card, card_width, card_height)
            if card_img:
                screen.blit(card_img, (card_x, card_y))
            else:
                self._draw_card_back(screen, card_x, card_y, card_width, card_height)

            # draw highlight if selected
            if card is self.selected_card:
                draw_card_highlight(screen, card_x, card_y, card_width, card_height, "selection")

    def _get_hand_menu_card(self) -> Optional[Card]:
        """Get the card from the hand menu context."""
        ctx = self._menu_manager.get_context(MenuId.HAND_MENU)
        return ctx.card if ctx else None

    def enter_placement_mode(self, face_up: bool):
        """Enter placement mode with the selected card."""
        self._board_mode_handler.enter_placement_mode(
            face_up, self._get_hand_menu_card(), source=self.engine.player.hand)
        self._menu_manager.close_group(MenuId.HAND_MENU)

    def enter_bloom_mode(self):
        """Enter bloom mode with the selected card."""
        self._board_mode_handler.enter_bloom_mode(self._get_hand_menu_card())
        self._menu_manager.close_group(MenuId.HAND_MENU)

    def _send_hand_card_to_deck(self):
        """Send the selected hand card to the main deck and shuffle."""
        card = self._get_hand_menu_card()
        if card is None:
            return
        self._dispatch(GameAction("hand_to_deck", ActionParams(uid=card.uid)))
        self.selected_card = None
        self._menu_manager.close_group(MenuId.HAND_MENU)

    def _send_hand_card_to_deck_bottom(self):
        """Send the selected hand card to the bottom of the main deck."""
        card = self._get_hand_menu_card()
        if card is None:
            return
        self._dispatch(GameAction("hand_to_deck_bottom", ActionParams(uid=card.uid)))
        self.selected_card = None
        self._menu_manager.close_group(MenuId.HAND_MENU)

    def _send_all_hand_to_deck(self):
        """Send all hand cards to the main deck and shuffle."""
        self._dispatch(GameAction("all_hand_to_deck"))
        self.selected_card = None
        self._menu_manager.close_group(MenuId.HAND_MENU)

    def _send_hand_card_to_archive(self):
        """Send the selected hand card to the archive."""
        card = self._get_hand_menu_card()
        if card is None:
            return
        self._dispatch(GameAction("hand_to_archive", ActionParams(uid=card.uid)))
        self.selected_card = None
        self._menu_manager.close_group(MenuId.HAND_MENU)

    def _play_support_card(self):
        """Play the selected support card to the support in effect pile."""
        card = self._get_hand_menu_card()
        if card is None:
            return
        self._dispatch(GameAction("play_support", ActionParams(uid=card.uid)))
        self.selected_card = None
        self._menu_manager.close_group(MenuId.HAND_MENU)

    def _archive_support_card(self, card: Card):
        """Move a support card from the support in effect pile to the archive."""
        self._dispatch(GameAction("support_to_archive", ActionParams(uid=card.uid)))
        self.selected_card = None
        self.selected_pile = None
        self.selected_pile_cards = None

    def _archive_card_to_stage(self, card: Card):
        """Move a card from archive to the stage, entering the appropriate mode."""
        zone = self.engine.board.player_zone
        if card not in zone.archive.cards:
            return
        if card.card_type == "cheer":
            self._board_mode_handler.enter_cheer_mode(card=card, source=zone.archive)
        elif card.card_type == "support":
            subtype = card.data.get("subtype", "")
            if subtype in ("tool", "mascot", "fan"):
                self._board_mode_handler.enter_support_attach_mode(
                    card, source=zone.archive)
            else:
                self._dispatch(GameAction("archive_to_support_in_effect", ActionParams(uid=card.uid)))
        elif card.card_type == "holomem":
            self._board_mode_handler.enter_placement_mode(
                face_up=True, card=card, source=zone.archive, allow_any_level=True)
        self.selected_pile = None
        self.selected_pile_cards = None

    def _open_board_menu(self, pos: tuple[int, int], slot: str, zone: PlayerZone,
                          back_index: Optional[int] = None):
        """Open the board card context menu."""
        slot_data = self._board_mode_handler.get_slot_data(slot, zone, back_index=back_index)
        has_stack = False
        is_back = slot == "back"
        is_resting = False
        if slot_data:
            has_stack = (len(slot_data.get("stacked_cards", Deck()))
                        + len(slot_data.get("attached_supports", Deck()))
                        + len(slot_data.get("attached_cheers", Deck()))) > 0
            is_resting = slot_data.get("resting", False)
        self._menu_manager.open_board_menu(pos, slot, zone, back_index, has_stack, is_back, is_resting)

    @staticmethod
    def _remove_from_stack(slot_data: HolomemSlot, card: Card):
        """Remove a card from a slot's stacked_cards, attached_supports, or attached_cheers."""
        removed = slot_data.get("stacked_cards", Deck()).remove(card)
        if removed is None:
            removed = slot_data.get("attached_supports", Deck()).remove(card)
        if removed is None:
            slot_data.get("attached_cheers", Deck()).remove(card)

    def _open_stack_peek(self):
        """Open peek mode showing stacked/attached cards."""
        context = self._menu_manager.get_context(MenuId.BOARD_MENU)
        if not context or not context.slot_name or not context.zone:
            return
        slot_data = self._board_mode_handler.get_slot_data(context.slot_name, context.zone, back_index=context.back_index)
        if not slot_data:
            return
        stacked = slot_data.get("stacked_cards", Deck()).copy()
        stacked.add_to_top(slot_data.get("attached_supports", Deck()))
        stacked.add_to_top(slot_data.get("attached_cheers", Deck()))
        if stacked:
            self.enter_peek_mode(stacked.cards, "stack", slot_data=slot_data)
        self._menu_manager.close_group(MenuId.BOARD_MENU)

    def enter_move_mode(self):
        """Enter move mode with the selected slot."""
        self._board_mode_handler.enter_move_mode()
        self._menu_manager.close_group(MenuId.BOARD_MENU)

    def enter_cheer_mode(self):
        """Enter cheer attachment mode."""
        self._board_mode_handler.enter_cheer_mode()
        self._menu_manager.close_group(MenuId.CHEER_MENU)

    def _move_to_archive(self) -> bool:
        """Move card from source slot to archive."""
        context = self._menu_manager.get_context(MenuId.BOARD_MENU)
        if not context or not context.slot_name or not context.zone:
            return False
        slot_data = self._board_mode_handler.get_slot_data(
            context.slot_name, context.zone, back_index=context.back_index)
        if not slot_data:
            return False
        self._dispatch(GameAction("slot_to_archive", ActionParams(
            slot=context.slot_name, back_index=context.back_index)))
        self._menu_manager.close_group(MenuId.BOARD_MENU)
        self.selected_card = None
        return True

    def _move_to_hand(self) -> bool:
        """Move card from source slot to hand."""
        context = self._menu_manager.get_context(MenuId.BOARD_MENU)
        if not context or not context.slot_name or not context.zone:
            return False
        slot_data = self._board_mode_handler.get_slot_data(
            context.slot_name, context.zone, back_index=context.back_index)
        if not slot_data:
            return False
        self._dispatch(GameAction("slot_to_hand", ActionParams(
            slot=context.slot_name, back_index=context.back_index)))
        self._menu_manager.close_group(MenuId.BOARD_MENU)
        self.selected_card = None
        return True

    def _flip_board_card(self):
        """Flip the face up/down state of a card on the board."""
        context = self._menu_manager.get_context(MenuId.BOARD_MENU)
        if not context or not context.slot_name or not context.zone:
            return
        self._dispatch(GameAction("flip_card", ActionParams(
            slot=context.slot_name, back_index=context.back_index)))
        self._menu_manager.close_group(MenuId.BOARD_MENU)

    def _draw_placement_prompt(self, screen: pygame.Surface):
        """Draw the placement, bloom, or move mode prompt."""
        if self.placement_mode:
            prompt_text = self._t("place_prompt")
            bg_color = (40, 40, 50)
            border_color = (80, 80, 100)
        elif self.bloom_mode:
            prompt_text = self._t("bloom_prompt")
            bg_color = (80, 40, 60)
            border_color = (150, 80, 120)
        elif self.move_mode:
            prompt_text = self._t("move_prompt")
            bg_color = (40, 60, 80)
            border_color = (80, 100, 130)
        elif self.cheer_mode:
            prompt_text = self._t("cheer_prompt")
            bg_color = (80, 60, 40)
            border_color = (130, 100, 80)
        elif self.support_attach_mode:
            prompt_text = self._t("attach_prompt")
            bg_color = (40, 80, 40)
            border_color = (80, 130, 80)
        elif self._show_mode:
            prompt_text = self._t("show_card_prompt")
            bg_color = (40, 60, 80)
            border_color = (80, 110, 150)
        else:
            return

        # Draw prompt at top of board
        text = render_text_fit(prompt_text, 500, FONT_NAME, self._font_size, (255, 255, 255))
        text_rect = text.get_rect(center=(self.BOARD_WIDTH // 2, 30))

        # Background
        bg_rect = text_rect.inflate(20, 10)
        pygame.draw.rect(screen, bg_color, bg_rect)
        pygame.draw.rect(screen, border_color, bg_rect, 2)
        screen.blit(text, text_rect)

        # Draw confirm/cancel buttons for show mode
        if self._show_mode:
            btn_w, btn_h = 80, 30
            btn_gap = 20
            btn_y = bg_rect.bottom + 8
            center_x = self.BOARD_WIDTH // 2

            # Confirm button
            self._show_confirm_rect = pygame.Rect(center_x - btn_w - btn_gap // 2, btn_y, btn_w, btn_h)
            pygame.draw.rect(screen, (60, 100, 60), self._show_confirm_rect)
            pygame.draw.rect(screen, (100, 180, 100), self._show_confirm_rect, 2)
            confirm_text = render_text_fit(self._t("draw_confirm"), btn_w - 10, FONT_NAME, self._small_font_size, (255, 255, 255))
            screen.blit(confirm_text, confirm_text.get_rect(center=self._show_confirm_rect.center))

            # Cancel button
            self._show_cancel_rect = pygame.Rect(center_x + btn_gap // 2, btn_y, btn_w, btn_h)
            pygame.draw.rect(screen, (100, 60, 60), self._show_cancel_rect)
            pygame.draw.rect(screen, (180, 100, 100), self._show_cancel_rect, 2)
            cancel_text = render_text_fit(self._t("deck_back"), btn_w - 10, FONT_NAME, self._small_font_size, (255, 255, 255))
            screen.blit(cancel_text, cancel_text.get_rect(center=self._show_cancel_rect.center))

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
            zx, zy, zw, zh = self.transform_zone_pos(zone_rect, y_base, flipped)
            card_x = zx + (zw - small_w) // 2
            card_y = zy + (zh - small_h) // 2
            rect = pygame.Rect(card_x, card_y, small_w, small_h)
            return rect.collidepoint(x, y)

        def check_pile_click(zone_rect: tuple, sideways: bool = False) -> bool:
            """Check if click hits a pile area."""
            zx, zy, zw, zh = self.transform_zone_pos(zone_rect, y_base, flipped)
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
        if zone.back:
            card_width, card_height = self.ZONE_CARD_SIZE
            zone_x, zone_y, zone_w, zone_h = self.transform_zone_pos(self.ZONE_BACK, y_base, flipped)
            num_cards = len(zone.back)

            if num_cards <= 3:
                total_width = num_cards * card_width
                start_x = zone_x + (zone_w - total_width) // 2
                spacing = card_width
            else:
                start_x = zone_x
                spacing = (zone_w - card_width) // (num_cards - 1) if num_cards > 1 else 0

            card_y = zone_y + (zone_h - card_height) // 2

            for idx in range(num_cards - 1, -1, -1):
                slot = zone.back[idx]
                card_x = start_x + idx * spacing
                rect = pygame.Rect(card_x, card_y, card_width, card_height)
                if rect.collidepoint(x, y):
                    return BoardClickResult(
                        slot="back", is_opponent=is_opponent, zone=zone,
                        card=slot["card"], attached_cheers=slot["attached_cheers"],
                        back_index=idx, resting=slot.get("resting", False),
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

    def handle_peek_mode_click(self, x: int, y: int) -> str | Card:
        """Handle mouse click in peek mode."""
        if x > self.BOARD_WIDTH or self._menu_manager.is_open(MenuId.PEEK_DECK_CONTEXT_MENU):
            # ignore card click when context menu is already open
            return "ignore"
        if self._peek_cards_rects is not None:
            for i, card_rect in enumerate(self._peek_cards_rects):
                if card_rect.collidepoint(x, y):
                    return f"card:{i}"
        # close it on board click (excluding info panel)
        return "close"

    def _handle_click(self, pos: tuple[int, int]):
        """Handle mouse click to select cards or toggle enlarged view."""
        x, y = pos

        # if enlarged view is open, close it on any click
        if self._show_enlarged_card:
            self._show_enlarged_card = False
            return

        # handle peek mode click
        if self.peek_mode:
            result = self.handle_peek_mode_click(x, y)
            if result == "close":
                if self._menu_manager.is_open(MenuId.PEEK_DECK_CONTEXT_MENU):
                    self._menu_manager.close(MenuId.PEEK_DECK_CONTEXT_MENU)
                else:
                    self.close_peek_mode()
                    # clear info panel
                    self.selected_card = None
                    self.selected_card_hidden = False
                    self.selected_pile = None
                    self.selected_pile_cards = None
                return
            elif result.startswith("card:"):
                i = int(result.split(':')[1])
                card = self.peek_cards.cards[i]
                # first click should select and show info
                if card is not self.selected_card:
                    self.selected_card = card
                    self.selected_card_hidden = False
                    return
                else:
                    # second click — open context menu based on source
                    if self._peek_is_opponent:
                        return  # no actions for opponent view
                    if self._peek_source == "stack":
                        is_cheer = card.card_type == "cheer"
                        buttons = [
                            MenuButton("to_hand", "to_hand", (70, 100, 70), (100, 130, 100),
                                       visible=not is_cheer),
                            MenuButton("to_deck", "to_deck", (70, 70, 100), (100, 100, 130)),
                            MenuButton("to_archive", "to_archive", (100, 70, 70), (130, 100, 100)),
                        ]
                    elif self._peek_source == "deck":
                        buttons = [
                            MenuButton("to_hand", "to_hand", (70, 100, 70), (100, 130, 100)),
                            MenuButton("to_archive", "to_archive", (100, 70, 70), (130, 100, 100)),
                            MenuButton("to_deck_bottom", "to_deck_bottom", (70, 70, 100), (100, 100, 130)),
                        ]
                    elif self._peek_source == "archive":
                        buttons = [
                            MenuButton("to_deck", "to_deck", (70, 70, 100), (100, 100, 130)),
                        ]
                        if card.card_type != "cheer":
                            buttons.append(
                                MenuButton("to_hand", "to_hand", (70, 100, 70), (100, 130, 100)))
                        buttons.append(
                            MenuButton("to_stage", "to_stage", (90, 70, 100), (120, 100, 130)))
                    elif self._peek_source == "support":
                        buttons = [
                            MenuButton("to_archive", "to_archive", (100, 70, 70), (130, 100, 100)),
                        ]
                        if card.data.get("subtype", "") in ("tool", "mascot", "fan"):
                            buttons.append(
                                MenuButton("attach_support", "attach_support",
                                           (80, 100, 80), (110, 130, 110)))
                    else:
                        return
                    self._menu_manager.open_peek_context_menu((x, y), card, buttons)
                    return
            elif result == "ignore":
                # do nothing (let code below handle click)
                pass

        # handle peek context menu clicks
        if self._menu_manager.is_open(MenuId.PEEK_DECK_CONTEXT_MENU):
            result = self._menu_manager.handle_menu_click(MenuId.PEEK_DECK_CONTEXT_MENU, (x, y))
            ctx = self._menu_manager.get_context(MenuId.PEEK_DECK_CONTEXT_MENU)
            if result == "outside":
                pass
            elif result == "to_hand":
                card = ctx.card
                if self._peek_source == "deck":
                    self._dispatch(GameAction("deck_peek_to_hand", ActionParams(uid=card.uid)))
                elif self._peek_source == "archive":
                    self._dispatch(GameAction("archive_to_hand", ActionParams(uid=card.uid)))
                elif self._peek_source == "stack" and self._peek_slot_data:
                    slot_name = self._peek_stack_slot_name()
                    back_idx = self._peek_stack_back_index()
                    self._dispatch(GameAction("stack_to_hand", ActionParams(
                        uid=card.uid, slot=slot_name, back_index=back_idx)))
                self.peek_cards.remove(card)
                self.selected_card = None
            elif result == "to_archive":
                card = ctx.card
                if self._peek_source == "deck":
                    self._dispatch(GameAction("deck_peek_to_archive", ActionParams(uid=card.uid)))
                elif self._peek_source == "support":
                    self._archive_support_card(card)
                elif self._peek_source == "stack" and self._peek_slot_data:
                    slot_name = self._peek_stack_slot_name()
                    back_idx = self._peek_stack_back_index()
                    self._dispatch(GameAction("stack_to_archive", ActionParams(
                        uid=card.uid, slot=slot_name, back_index=back_idx)))
                self.peek_cards.remove(card)
                self.selected_card = None
            elif result == "to_deck_bottom":
                card = ctx.card
                self._dispatch(GameAction("deck_peek_to_bottom", ActionParams(uid=card.uid)))
                self.peek_cards.remove(card)
                self.selected_card = None
            elif result == "to_deck":
                card = ctx.card
                if self._peek_source == "archive":
                    self._dispatch(GameAction("archive_to_deck", ActionParams(uid=card.uid)))
                elif self._peek_source == "stack" and self._peek_slot_data:
                    slot_name = self._peek_stack_slot_name()
                    back_idx = self._peek_stack_back_index()
                    self._dispatch(GameAction("stack_to_deck", ActionParams(
                        uid=card.uid, slot=slot_name, back_index=back_idx)))
                self.peek_cards.remove(card)
                self.selected_card = None
            elif result == "to_stage":
                card = ctx.card
                self._archive_card_to_stage(card)
                self.close_peek_mode()
                self._menu_manager.close(MenuId.PEEK_DECK_CONTEXT_MENU)
                return
            elif result == "attach_support":
                card = ctx.card
                zone = self.engine.board.player_zone
                self._board_mode_handler.enter_support_attach_mode(
                    card, source=zone.support_in_effect)
                self.close_peek_mode()
                self._menu_manager.close(MenuId.PEEK_DECK_CONTEXT_MENU)
                return
            self._menu_manager.close(MenuId.PEEK_DECK_CONTEXT_MENU)
            return

        # handle deck dropdown clicks
        if self._menu_manager.is_open(MenuId.DECK_DROPDOWN):
            result = self._menu_manager.handle_menu_click(MenuId.DECK_DROPDOWN, (x, y))
            if result == "deck_draw_n_confirm":
                self._menu_manager.execute_input_confirm(self, MenuId.DECK_DROPDOWN_DRAW_INPUT)
                self._menu_manager.close_group(MenuId.DECK_DROPDOWN)
            elif result == "draw_1":
                self._dispatch(GameAction("draw_cards", ActionParams(count=1)))
                self._menu_manager.close_group(MenuId.DECK_DROPDOWN)
            elif result == "draw_n":
                self._menu_manager.open_deck_draw_n_input()
            elif result == "shuffle":
                deck = self.engine.board.player_zone.main_deck
                deck.shuffle()
                order = [c.uid for c in deck.cards]
                self._dispatch(GameAction("shuffle_deck", ActionParams(order=order)))
                self._menu_manager.close_group(MenuId.DECK_DROPDOWN)
            elif result == "to_holo_power":
                self._dispatch(GameAction("deck_to_holo_power"))
                self._menu_manager.close_group(MenuId.DECK_DROPDOWN)
            elif result == "peek_deck":
                self._menu_manager.open_peek_deck_input()
            elif result == "peek_deck_confirm":
                self._menu_manager.execute_input_confirm(self, MenuId.DECK_DROPDOWN_PEEK_INPUT)
                self._menu_manager.close_group(MenuId.DECK_DROPDOWN)
            return

        # handle holo power menu clicks
        if self._menu_manager.is_open(MenuId.HOLO_POWER_MENU):
            result = self._menu_manager.handle_menu_click(MenuId.HOLO_POWER_MENU, (x, y))
            if result == "holo_power_archive_confirm":
                self._menu_manager.execute_input_confirm(self, MenuId.HOLO_POWER_MENU)
                self._menu_manager.close_group(MenuId.HOLO_POWER_MENU)
            return

        # handle hand menu clicks
        if self._menu_manager.is_open(MenuId.HAND_MENU):
            result = self._menu_manager.handle_menu_click(MenuId.HAND_MENU, (x, y))
            if result == "place_face_up":
                self.enter_placement_mode(face_up=True)
            elif result == "place_face_down":
                self.enter_placement_mode(face_up=False)
            elif result == "bloom":
                self.enter_bloom_mode()
            elif result == "to_deck":
                self._send_hand_card_to_deck()
            elif result == "to_deck_bottom":
                self._send_hand_card_to_deck_bottom()
            elif result == "all_to_deck":
                self._send_all_hand_to_deck()
            elif result == "to_archive":
                self._send_hand_card_to_archive()
            elif result == "play_support":
                self._play_support_card()
            elif result == "show_card":
                self._menu_manager.close_group(MenuId.HAND_MENU)
                self.enter_show_mode()
            return

        # handle board menu clicks
        if self._menu_manager.is_open(MenuId.BOARD_MENU):
            result = self._menu_manager.handle_menu_click(MenuId.BOARD_MENU, (x, y))
            if result == "move":
                self.enter_move_mode()
            elif result == "flip":
                self._flip_board_card()
            elif result == "view_stack":
                self._open_stack_peek()
            elif result == "damage":
                self._menu_manager.open_board_damage_input()
            elif result == "board_damage_confirm":
                self._menu_manager.execute_input_confirm(self, MenuId.BOARD_MENU_DAMAGE_INPUT)
                self._menu_manager.close_group(MenuId.BOARD_MENU)
            elif result == "reset_damage":
                ctx = self._menu_manager.get_context(MenuId.BOARD_MENU)
                if ctx and ctx.slot_name and ctx.zone:
                    self._dispatch(GameAction("reset_damage", ActionParams(
                        slot=ctx.slot_name, back_index=ctx.back_index)))
                self._menu_manager.close_group(MenuId.BOARD_MENU)
            elif result in ("rest", "wake"):
                ctx = self._menu_manager.get_context(MenuId.BOARD_MENU)
                if ctx and ctx.slot_name and ctx.zone:
                    self._dispatch(GameAction("rest_wake", ActionParams(
                        slot=ctx.slot_name, back_index=ctx.back_index,
                        resting=(result == "rest"))))
                self._menu_manager.close_group(MenuId.BOARD_MENU)
            elif result == "to_archive":
                self._move_to_archive()
            elif result == "to_hand":
                self._move_to_hand()
            return

        # handle cheer menu clicks
        if self._menu_manager.is_open(MenuId.CHEER_MENU):
            result = self._menu_manager.handle_menu_click(MenuId.CHEER_MENU, (x, y))
            if result == "to_holomem":
                self.enter_cheer_mode()
            elif result == "to_life":
                self._menu_manager.open_cheer_add_life_dropdown()
            elif result == "cheer_to_life_confirm":
                self._menu_manager.execute_input_confirm(self, MenuId.CHEER_MENU_INPUT)
                self._menu_manager.close_group(MenuId.CHEER_MENU)
            elif result == "view_top":
                self._board_mode_handler.view_cheer_top()
                self._menu_manager.close_group(MenuId.CHEER_MENU)
            return

        # handle life menu clicks
        if self._menu_manager.is_open(MenuId.LIFE_MENU):
            result = self._menu_manager.handle_menu_click(MenuId.LIFE_MENU, (x, y))
            if result == "view_top":
                self._board_mode_handler.view_life_top()
                self._menu_manager.close(MenuId.LIFE_MENU)
            elif result == "to_holomem":
                life_pile = self._menu_manager.get_context(MenuId.LIFE_MENU).cards
                card = life_pile.peek()[0]
                self._board_mode_handler.enter_cheer_mode(card, life_pile)
                self._menu_manager.close(MenuId.LIFE_MENU)
            elif result == "to_deck":
                self._dispatch(GameAction("life_to_deck"))
                self._menu_manager.close(MenuId.LIFE_MENU)
            elif result == "outside":
                self._menu_manager.close(MenuId.LIFE_MENU)
            return

        # handle board interaction modes (cheer, support attach, move, bloom, placement)
        if self._board_mode_handler.handle_current_mode_click(x, y):
            return

        # handle show mode clicks
        if self._show_mode:
            # Check confirm/cancel buttons
            if self._show_confirm_rect and self._show_confirm_rect.collidepoint(x, y):
                self._confirm_show_mode()
                return
            if self._show_cancel_rect and self._show_cancel_rect.collidepoint(x, y):
                self.exit_show_mode()
                return
            # Check hand area for toggling cards
            self._handle_show_mode_hand_click(x, y)
            return

        # check if click is on info panel card image
        if hasattr(self, '_info_card_rect') and self._info_card_rect.collidepoint(x, y):
            if self.selected_card is not None and not self.selected_card_hidden:
                self._show_enlarged_card = True
            return

        # check if click is on turn button
        if self._turn_button_rect and self._turn_button_rect.collidepoint(x, y):
            self._dispatch(GameAction("switch_turn"))
            self._update_language()
            return

        # check if click is on die toss button
        if self._die_button_rect and self._die_button_rect.collidepoint(x, y):
            import random
            result = random.randint(1, 6)
            msg = self._t("die_result", name=self.engine.player.name, result=result)
            self._opponent_notification = msg
            self._opponent_notification_timer = 3.0
            if self._network and self._network.state == ConnectionState.IN_GAME:
                self._network.send_message({"type": "die_roll", "name": self.engine.player.name, "result": result})
            return

        # check if click is on board area
        if x < self.BOARD_WIDTH:
            click_result = self._handle_board_click(x, y)
            if click_result:
                if click_result.is_card:
                    if click_result.card is self.selected_card:
                        if not click_result.is_opponent and click_result.slot != "oshi":
                            # Re-click on player's card: open board menu
                            self._open_board_menu((x + 10, y + 10), click_result.slot, click_result.zone,
                                                 back_index=click_result.back_index)
                        elif click_result.is_opponent:
                            # Re-click on opponent's card: show stacked cards if any
                            slot_data = self._board_mode_handler.get_slot_data(
                                click_result.slot, click_result.zone,
                                back_index=click_result.back_index)
                            if slot_data:
                                stacked = slot_data.get("stacked_cards", Deck()).copy()
                                stacked.add_to_top(slot_data.get("attached_supports", Deck()))
                                stacked.add_to_top(slot_data.get("attached_cheers", Deck()))
                                if stacked:
                                    self.enter_peek_mode(stacked.cards, "stack", is_opponent=True)
                        return
                    self.selected_card = click_result.card
                    self.selected_card_hidden = click_result.is_opponent and not click_result.face_up
                    self.selected_pile = None
                    self.selected_pile_cards = None
                elif click_result.is_pile:
                    # open dropdown for player's main deck
                    if click_result.pile_name == "main_deck" and not click_result.is_opponent:
                        # position dropdown below the deck
                        deck_x, deck_y, deck_w, deck_h = self.transform_zone_pos(
                            self.ZONE_DECK, self.BOARD_HALF_HEIGHT, False)
                        dropdown_x = deck_x + deck_w // 2 - 80  # center dropdown
                        dropdown_y = deck_y + deck_h + 5
                        self._menu_manager.open_deck_dropdown((dropdown_x, dropdown_y), click_result.zone)
                        return
                    # open context menu for player's holo Power
                    if click_result.pile_name == "holo_power" and not click_result.is_opponent:
                        self._menu_manager.open_holo_power_menu((x + 10, y + 10))
                        return
                    # open menu for player's cheer deck (to the right of the pile)
                    if click_result.pile_name == "cheer_deck" and not click_result.is_opponent:
                        cheer_x, cheer_y, cheer_w, cheer_h = self.transform_zone_pos(
                            self.ZONE_CHEER_DECK, self.BOARD_HALF_HEIGHT, False)
                        menu_x = cheer_x + cheer_w + 5
                        menu_y = cheer_y + cheer_h // 2 - 40
                        self._menu_manager.open_cheer_menu((menu_x, menu_y))
                        return
                    # handle support in effect pile
                    if click_result.pile_name == "support_in_effect":
                        pile = click_result.pile
                        if pile:
                            if (self.selected_pile == "support_in_effect" and
                                self.selected_pile_cards is pile):
                                is_opp = click_result.is_opponent
                                self.enter_peek_mode(pile.cards, "support", is_opp)
                                return
                            # First click - show top card
                            self.selected_card = pile.peek()[0]
                            self.selected_card_hidden = False
                            self.selected_pile = "support_in_effect"
                            self.selected_pile_cards = pile
                        return
                    # handle archive pile (two-click pattern)
                    if click_result.pile_name == "archive":
                        pile = click_result.pile
                        if pile:
                            if (self.selected_pile == "archive" and
                                self.selected_pile_cards is pile):
                                is_opp = click_result.is_opponent
                                self.enter_peek_mode(pile.cards, "archive", is_opp)
                                return
                            # First click - show top card
                            self.selected_card = pile.peek()[0]
                            self.selected_card_hidden = False
                            self.selected_pile = "archive"
                            self.selected_pile_cards = pile
                        return
                    # handle life pile
                    if click_result.pile_name == "life" and not click_result.is_opponent:
                        pile = click_result.pile
                        if pile:
                            ax, ay, aw, ah = self.transform_zone_pos((self.ZONE_LIFE[1], self.ZONE_LIFE[0],
                                                                      self.ZONE_LIFE[3], self.ZONE_LIFE[2]),
                                                                     self.BOARD_HALF_HEIGHT, False)
                            menu_x = ax + aw - 10
                            menu_y = ay + 20
                            self._menu_manager.open_life_menu((menu_x, menu_y), pile)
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
                clicked_card = self.engine.player.hand.cards[i]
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
                    self._menu_manager.open_hand_menu((menu_x, menu_y), clicked_card)
                    return
                self.selected_card = clicked_card
                self.selected_card_hidden = False
                self.selected_pile = None
                self.selected_pile_cards = None
                return

    def _draw_loading_screen(self, screen: pygame.Surface, current: int, total: int):
        """Draw a loading screen with progress bar during deck builder initialization."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                raise SystemExit

        screen.fill((30, 30, 40))

        # Loading text
        loading_text = self._font.render(self._t("loading_cards"), True, (255, 255, 255))
        text_rect = loading_text.get_rect(center=(WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2 - 50))
        screen.blit(loading_text, text_rect)

        # Progress count
        progress_text = self._small_font.render(f"{current}/{total}", True, (180, 180, 180))
        progress_rect = progress_text.get_rect(center=(WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2 + 10))
        screen.blit(progress_text, progress_rect)

        # Progress bar
        bar_width = 400
        bar_height = 20
        bar_x = (WINDOW_WIDTH - bar_width) // 2
        bar_y = WINDOW_HEIGHT // 2 + 40

        pygame.draw.rect(screen, (60, 60, 70), (bar_x, bar_y, bar_width, bar_height))
        pygame.draw.rect(screen, (100, 100, 120), (bar_x, bar_y, bar_width, bar_height), 2)

        if total > 0:
            fill_width = int((current / total) * (bar_width - 4))
            pygame.draw.rect(screen, (100, 160, 255), (bar_x + 2, bar_y + 2, fill_width, bar_height - 4))

        pygame.display.update()

    def _handle_menu_action(self, action: str):
        """Handle menu button action."""
        if action == "start_game":
            if self.engine.test_mode:
                # Local mode: pick both decks
                self._deck_selector = DeckSelector(self.lang)
                self._state = GameState.DECK_SELECT
            else:
                # Network mode: go to connection screen
                self._network = NetworkManager()
                self._connection_screen = ConnectionScreen(self.lang, self._network)
                self._state = GameState.CONNECTION
        elif action == "build_deck":
            screen = pygame.display.get_surface()
            loading_callback = lambda cur, tot: self._draw_loading_screen(screen, cur, tot)
            self._deck_builder = DeckBuilder(screen, self.lang, progress_callback=loading_callback)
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

        # Reset board and UID counter so both peers produce identical UIDs
        self.engine.board = Board()
        self.engine.player.hand.clear()
        self.engine.opponent.hand.clear()
        Card.reset_uid_counter()

        # Both peers must construct cards in the same absolute order so UIDs match.
        # Convention: host's deck first, then joiner's deck.
        if self._network and not self._network.is_host:
            first_deck, second_deck = opponent_deck, player_deck
            first_zone, second_zone = self.engine.board.opponent_zone, self.engine.board.player_zone
        else:
            first_deck, second_deck = player_deck, opponent_deck
            first_zone, second_zone = self.engine.board.player_zone, self.engine.board.opponent_zone

        if first_deck.oshi:
            first_zone.oshi = first_deck.oshi.card.copy()
        if second_deck.oshi:
            second_zone.oshi = second_deck.oshi.card.copy()
        first_zone.main_deck = Deck([e.card.copy() for e in first_deck.main for _ in range(e.count)])
        first_zone.cheer_deck = Deck([e.card.copy() for e in first_deck.cheer for _ in range(e.count)])
        second_zone.main_deck = Deck([e.card.copy() for e in second_deck.main for _ in range(e.count)])
        second_zone.cheer_deck = Deck([e.card.copy() for e in second_deck.cheer for _ in range(e.count)])

        # Shuffle all decks
        if self._network and self._network.game_seed is not None:
            # Network mode: use shared seed so both machines produce identical shuffles.
            # Must shuffle in the same absolute order (host's zone first) on both machines.
            import random
            rng = random.Random(self._network.game_seed)
            if self._network.is_host:
                host_zone = self.engine.board.player_zone
                join_zone = self.engine.board.opponent_zone
            else:
                host_zone = self.engine.board.opponent_zone
                join_zone = self.engine.board.player_zone
            rng.shuffle(host_zone.main_deck._cards)
            rng.shuffle(host_zone.cheer_deck._cards)
            rng.shuffle(join_zone.main_deck._cards)
            rng.shuffle(join_zone.cheer_deck._cards)
        else:
            self.engine.board.player_zone.main_deck.shuffle()
            self.engine.board.player_zone.cheer_deck.shuffle()
            self.engine.board.opponent_zone.main_deck.shuffle()
            self.engine.board.opponent_zone.cheer_deck.shuffle()

        # Auto-load LIFE from cheer deck based on oshi's life value
        for zone in (self.engine.board.player_zone, self.engine.board.opponent_zone):
            if zone.oshi and "life" in zone.oshi.data:
                zone.add_cheer_to_life(zone.oshi.data["life"])

        # Clear selection state
        self.selected_card = None
        self.selected_pile = None
        self.selected_pile_cards = None

        # In network mode, host always goes first
        if self._network:
            if self._network.is_host:
                self.engine.current_turn = self.engine.player
            else:
                self.engine.current_turn = self.engine.opponent
            self._network.set_in_game()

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
        pygame.display.set_icon(pygame.image.load(os.path.join(ROOT_DIR, "data", "other_images", "game_mark.png")))
        screen = pygame.display.set_mode((self.width, self.height))
        pygame.display.set_caption(self._t("window_title"))
        clock = pygame.time.Clock()

        self._load_assets()
        self._main_menu = MainMenu(self.lang)

        running = True
        while running:
            dt = clock.tick(self.fps) / 1000.0  # seconds since last frame

            # Process network messages each frame
            if self._state == GameState.GAME and self._network:
                self._process_network_messages()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    if self._network:
                        self._network.disconnect()
                    running = False
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    if self._state == GameState.MENU:
                        if event.button == 1:  # Left click only for menu
                            action = self._main_menu.handle_event(event)
                            if action:
                                self._handle_menu_action(action)
                    elif self._state == GameState.CONNECTION:
                        if self._connection_screen:
                            result = self._connection_screen.handle_event(event)
                            if result == "back":
                                if self._network:
                                    self._network.disconnect()
                                    self._network = None
                                self._connection_screen = None
                                self._state = GameState.MENU
                            elif result == "connected":
                                # Exchange handshake then go to deck select
                                self._network.send_handshake(self.engine.player.name, self.lang)
                                self._deck_selector = DeckSelector(self.lang, self._network)
                                self._dispatcher.network = self._network
                                self._connection_screen = None
                                self._state = GameState.DECK_SELECT
                    elif self._state == GameState.DECK_SELECT:
                        if self._deck_selector:
                            result = self._deck_selector.handle_event(event)
                            if result == "back":
                                self._state = GameState.MENU
                                if self._network:
                                    self._network.disconnect()
                                    self._network = None
                                    self._dispatcher.network = None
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
                    if self._state == GameState.GAME and self.peek_mode:
                        self._peek_scroll -= event.y * 40
                    elif self._state == GameState.DECK_SELECT:
                        if self._deck_selector:
                            self._deck_selector.handle_event(event)
                elif event.type == pygame.KEYDOWN:
                    if self._state == GameState.CONNECTION:
                        if self._connection_screen:
                            self._connection_screen.handle_event(event)
                    elif self._state == GameState.GAME:
                        if self._show_mode:
                            if event.key == pygame.K_ESCAPE:
                                self.exit_show_mode()
                            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                                self._confirm_show_mode()
                        elif (active_input := self._menu_manager.get_active_input_menu()) is not None:
                            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                                self._menu_manager.execute_input_confirm(self, active_input)
                                self._menu_manager.close_group(active_input)
                            elif event.key == pygame.K_ESCAPE:
                                self._menu_manager.close_group(active_input)
                            elif event.key == pygame.K_BACKSPACE:
                                self._menu_manager.handle_backspace()
                    elif self._state == GameState.DECK_BUILDER:
                        if self._deck_builder:
                            self._deck_builder.handle_event(event)
                elif event.type == pygame.TEXTINPUT:
                    if self._state == GameState.CONNECTION:
                        if self._connection_screen:
                            self._connection_screen.handle_event(event)
                    elif self._state == GameState.GAME:
                        active_input = self._menu_manager.get_active_input_menu()
                        if active_input is not None and event.text.isdigit():
                            self._menu_manager.handle_text_input(event.text)
                    elif self._state == GameState.DECK_BUILDER:
                        if self._deck_builder:
                            self._deck_builder.handle_event(event)
                elif event.type == pygame.TEXTEDITING:
                    if self._state == GameState.CONNECTION:
                        if self._connection_screen:
                            self._connection_screen.handle_event(event)
                    elif self._state == GameState.DECK_BUILDER:
                        if self._deck_builder:
                            self._deck_builder.handle_event(event)

            if self._state == GameState.MENU:
                self._main_menu.draw(screen)
            elif self._state == GameState.CONNECTION:
                if self._connection_screen:
                    self._connection_screen.draw(screen)
                    # Check for state transition (non-click connection events)
                    if self._network and self._network.state == ConnectionState.CONNECTED:
                        self._network.send_handshake(self.engine.player.name, self.lang)
                        self._deck_selector = DeckSelector(self.lang, self._network)
                        self._dispatcher.network = self._network
                        self._connection_screen = None
                        self._state = GameState.DECK_SELECT
            elif self._state == GameState.DECK_SELECT:
                if self._deck_selector:
                    result = self._deck_selector.update()
                    if result == "back":
                        self._state = GameState.MENU
                        if self._network:
                            self._network.disconnect()
                            self._network = None
                            self._dispatcher.network = None
                        self._deck_selector = None
                    elif result == "start":
                        self._load_decks_and_start_game()
                    else:
                        self._deck_selector.draw(screen)
            elif self._state == GameState.GAME:
                screen.fill((255, 255, 255))
                self._draw_board(screen)
                self._draw_info_panel(screen)
                self._draw_hand(screen)
                self._draw_peek_mode(screen)
                self._menu_manager.draw_all(screen)
                self._draw_placement_prompt(screen)
                self._draw_enlarged_card(screen)
                self._draw_opponent_notification(screen, dt)
            elif self._state == GameState.DECK_BUILDER:
                if self._deck_builder:
                    self._deck_builder.screen = screen
                    self._deck_builder.draw()

            pygame.display.update()

        pygame.quit()
