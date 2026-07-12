import json
import os
from typing import Optional

import pygame

from definitions import ROOT_DIR, FONT_NAME
from src.backend.cards import Card
from src.ui.display_util import render_text_fit, render_text_wrapped, find_consistent_font_size


class CardInfoPanel:
    """Reusable card info panel component for displaying card details.

    Supports two modes:
    - Popup mode: Centered overlay with dimmed background (for deck builder)
    - Embedded mode: Fixed position panel (for game display)
    """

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

    def __init__(self, lang: str, screen_width: int = 0, screen_height: int = 0,
                 panel_x: int = 0, panel_y: int = 0,
                 panel_width: int = 1000, panel_height: int = 700,
                 card_width: int = 200, card_height: int = 280):
        self.lang = lang
        self.screen_width = screen_width
        self.screen_height = screen_height

        # Panel position and dimensions
        self.panel_x = panel_x
        self.panel_y = panel_y
        self.panel_width = panel_width
        self.panel_height = panel_height
        self.card_width = card_width
        self.card_height = card_height

        # State
        self._visible = False
        self._card: Optional[Card] = None

        # Fonts
        self._font_size = 32
        self._small_font_size = 24
        self._font = pygame.font.SysFont(FONT_NAME, self._font_size)
        self._small_font = pygame.font.SysFont(FONT_NAME, self._small_font_size)

        # Load locale
        self._load_locale()

        # Load card back images
        self._card_back: Optional[pygame.Surface] = None
        self._cheer_back: Optional[pygame.Surface] = None
        self._load_assets()

        # Card image cache
        self._card_image_cache: dict[str, pygame.Surface] = {}

        # Store info card rect for click detection
        self._info_card_rect: Optional[pygame.Rect] = None

    def _load_locale(self):
        """Load locale file based on language."""
        locale_path = os.path.join(ROOT_DIR, "src", "ui", f"{self.lang.lower()}_locale.json")
        with open(locale_path, 'r', encoding='utf-8') as f:
            self._locale: dict[str, str] = json.load(f)

    def set_language(self, lang: str):
        """Update the panel's language."""
        if lang != self.lang:
            self.lang = lang
            self._load_locale()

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

    def get_card_rect(self) -> Optional[pygame.Rect]:
        """Get the rect of the card image (for click detection)."""
        return self._info_card_rect

    def show(self, card: Card):
        """Show the info panel for the given card (popup mode)."""
        self._card = card
        self._visible = True

    def hide(self):
        """Hide the info panel (popup mode)."""
        self._visible = False
        self._card = None

    def is_visible(self) -> bool:
        """Check if the panel is currently visible (popup mode)."""
        return self._visible

    def handle_click(self, button: int) -> bool:
        """Handle a mouse click. Returns True if the panel consumed the click (popup mode)."""
        if self._visible:
            self.hide()
            return True
        return False

    def draw(self, screen: pygame.Surface):
        """Draw the card info panel as a popup overlay (for deck builder)."""
        if not self._visible or self._card is None:
            return

        # Dim background
        overlay = pygame.Surface((self.screen_width, self.screen_height), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        screen.blit(overlay, (0, 0))

        # Panel position (centered)
        panel_x = (self.screen_width - self.panel_width) // 2
        panel_y = (self.screen_height - self.panel_height) // 2

        # Panel background
        panel_rect = pygame.Rect(panel_x, panel_y, self.panel_width, self.panel_height)
        pygame.draw.rect(screen, (240, 240, 245), panel_rect)
        pygame.draw.rect(screen, (100, 100, 110), panel_rect, 3)

        self._draw_card_content(screen, self._card, panel_x, panel_y)

    def draw_embedded(self, screen: pygame.Surface, card: Optional[Card]):
        """Draw the card info panel embedded at panel_x, panel_y (for game display)."""
        if card is None:
            return

        self._draw_card_content(screen, card, self.panel_x, self.panel_y)

    def _draw_card_content(self, screen: pygame.Surface, card: Card, panel_x: int, panel_y: int):
        """Draw the card content (shared between popup and embedded modes)."""
        data = card.data
        lang_data = data.get(self.lang.lower(), data.get("en", {}))
        y_offset = panel_y + 10

        # Card image
        card_img = self._get_card_image(card, self.card_width, self.card_height)
        self._info_card_rect = pygame.Rect(panel_x + 10, y_offset, self.card_width, self.card_height)
        if card_img:
            screen.blit(card_img, (panel_x + 10, y_offset))
        else:
            # Show card back as placeholder
            is_cheer = card.card_type == "cheer"
            back_img = self._cheer_back if is_cheer else self._card_back
            scaled = pygame.transform.scale(back_img, (self.card_width, self.card_height))
            screen.blit(scaled, (panel_x + 10, y_offset))

        info_x = panel_x + self.card_width + 20
        text_max_width = self.panel_width - self.card_width - 30

        # Card name (colored by card color)
        color = data.get("color", "")
        name_color = self.COLOR_RGB_MAP.get(color, (0, 0, 0))
        name = lang_data.get("name", "Unknown")
        name_text = render_text_fit(name, text_max_width, FONT_NAME, self._font_size, name_color)
        screen.blit(name_text, (info_x, y_offset))
        y_offset += 50

        # Card type
        card_type_key = data.get("type", "")
        card_type = self._t(f"type_{card_type_key}") if card_type_key else ""
        type_text = render_text_fit(card_type, text_max_width, FONT_NAME, self._small_font_size, (80, 80, 80))
        screen.blit(type_text, (info_x, y_offset))
        y_offset += 40

        # Type-specific info
        if data.get("type") == "holomem":
            y_offset = self._draw_holomem_header(screen, info_x, y_offset, text_max_width, data, lang_data)
        elif data.get("type") == "oshi":
            y_offset = self._draw_oshi_header(screen, info_x, y_offset, text_max_width, data)
        elif data.get("type") == "support":
            y_offset = self._draw_support_header(screen, info_x, y_offset, text_max_width, data)

        # Below card image - arts, skills, or effects
        y_offset = max(y_offset, panel_y + self.card_height + 20)
        full_width = self.panel_width - 20

        if data.get("type") == "holomem":
            self._draw_holomem_arts(screen, panel_x, panel_y, y_offset, full_width, data, lang_data)
        elif data.get("type") == "oshi":
            self._draw_oshi_skills(screen, panel_x, panel_y, y_offset, full_width, data, lang_data)
        else:
            # Support and cheer cards - effect text
            effect = lang_data.get("effect", "")
            if effect:
                available_height = panel_y + self.panel_height - y_offset - 10
                effect_lines, effect_line_height = render_text_wrapped(
                    effect, full_width, (60, 60, 60), FONT_NAME,
                    max_height=available_height, font_size=self._font_size)
                for line_surface in effect_lines:
                    screen.blit(line_surface, (panel_x + 10, y_offset))
                    y_offset += effect_line_height

    def _draw_holomem_header(self, screen: pygame.Surface, info_x: int, y_offset: int,
                              text_max_width: int, data: dict, lang_data: dict) -> int:
        """Draw holomem-specific header info. Returns new y_offset."""
        hp = data.get("hp", 0)
        level = data.get("level", "")
        hp_text = render_text_fit(f"HP: {hp}  |  {level.capitalize()}", text_max_width, FONT_NAME, self._font_size, (0, 0, 0))
        screen.blit(hp_text, (info_x, y_offset))
        y_offset += 40

        # Baton cost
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

        # Tags
        tags = [f"#{tag}" for tag in lang_data.get("tags", [])]
        if tags:
            tag_lines, tag_line_height = render_text_wrapped(
                ', '.join(tags), text_max_width, (100, 100, 100), FONT_NAME, font_size=self._small_font_size)
            for line_surface in tag_lines:
                screen.blit(line_surface, (info_x, y_offset))
                y_offset += tag_line_height

        return y_offset

    def _draw_oshi_header(self, screen: pygame.Surface, info_x: int, y_offset: int,
                           text_max_width: int, data: dict) -> int:
        """Draw oshi-specific header info. Returns new y_offset."""
        life = data.get("life", 0)
        life_text = render_text_fit(f"LIFE: {life}", text_max_width, FONT_NAME, self._small_font_size, (0, 0, 0))
        screen.blit(life_text, (info_x, y_offset))
        return y_offset + 40

    def _draw_support_header(self, screen: pygame.Surface, info_x: int, y_offset: int,
                              text_max_width: int, data: dict) -> int:
        """Draw support-specific header info. Returns new y_offset."""
        subtype_key = data.get("subtype", "")
        subtype = self._t(f"subtype_{subtype_key}") if subtype_key else ""
        limited = self._t("limited") if data.get("limited") else ""
        sub_text = render_text_fit(subtype, text_max_width, FONT_NAME, self._font_size, (80, 80, 80))
        screen.blit(sub_text, (info_x, y_offset))
        if limited:
            limited_text = render_text_fit(limited, text_max_width, FONT_NAME, self._font_size, (150, 30, 30))
            screen.blit(limited_text, (info_x, y_offset + self._font_size + 10))
        return y_offset + 80

    def _draw_holomem_arts(self, screen: pygame.Surface, panel_x: int, panel_y: int,
                           y_offset: int, full_width: int, data: dict, lang_data: dict):
        """Draw holomem arts section in info panel."""
        arts = data.get("arts", [])
        lang_arts = lang_data.get("arts", [])
        keywords = lang_data.get("keywords", [])
        extra = lang_data.get("extra", "")

        circle_radius = 10
        circle_spacing = 24

        # Find header font size that fits
        all_headers_with_widths = []
        for kw in keywords:
            all_headers_with_widths.append((f"[{kw.get('type', '').capitalize()}] {kw.get('name', '')}", full_width))
        for i, art in enumerate(arts):
            art_name = lang_arts[i].get("name", f"Art {i+1}") if i < len(lang_arts) else f"Art {i+1}"
            damage = str(art.get("damage", 0))
            if art.get("bonus", False):
                damage += '+'
            cost = art.get("cost", {})
            total_circles = sum(cost.values())
            circles_width = circle_radius + (total_circles * circle_spacing) + 5 if total_circles > 0 else 0
            tokkou = art.get("tokkou", {})
            tokkou_width = self._font.size(f" +{tokkou['damage']}")[0] if tokkou.get("damage") else 0
            all_headers_with_widths.append((f"{art_name}: {damage}", full_width - circles_width - tokkou_width))
        if extra:
            all_headers_with_widths.append(("[Extra]", full_width))

        header_font_size = self._font_size
        for header, max_w in all_headers_with_widths:
            test_surface = self._font.render(header, True, (0, 0, 0))
            if test_surface.get_width() > max_w:
                for size in range(self._font_size - 2, 16, -2):
                    font = pygame.font.SysFont(FONT_NAME, size)
                    if all(font.size(h)[0] <= max_w for h, max_w in all_headers_with_widths):
                        header_font_size = size
                        break
                break
        header_font = pygame.font.SysFont(FONT_NAME, header_font_size)

        # Collect effects for consistent font size
        all_effects = []
        all_effects.extend(kw.get("effect", "") for kw in keywords)
        all_effects.extend(lang_arts[i].get("effect", "") if i < len(lang_arts) else "" for i in range(len(arts)))
        if extra:
            all_effects.append(extra)

        header_count = len(arts) + len(keywords) + (1 if extra else 0)
        header_height = header_font.get_linesize() + 5
        available_height = panel_y + self.panel_height - y_offset - 10
        effect_font_size = find_consistent_font_size(
            all_effects, full_width, available_height, FONT_NAME, self._small_font_size,
            header_count=header_count, header_height=header_height, spacing=10)

        # Render keywords
        for kw in keywords:
            kw_type = kw.get("type", "").capitalize()
            kw_name = kw.get("name", "")
            kw_header = header_font.render(f"[{kw_type}] {kw_name}", True, (0, 0, 100))
            screen.blit(kw_header, (panel_x + 10, y_offset))
            y_offset += header_height

            kw_effect = kw.get("effect", "")
            if kw_effect:
                effect_lines, effect_line_height = render_text_wrapped(
                    kw_effect, full_width, (60, 60, 60), FONT_NAME, font_size=effect_font_size)
                for line_surface in effect_lines:
                    screen.blit(line_surface, (panel_x + 10, y_offset))
                    y_offset += effect_line_height
                y_offset += 10

        # Render arts
        for i, art in enumerate(arts):
            cost = art.get("cost", {})
            circle_x = panel_x + 10 + circle_radius
            circle_y = y_offset + header_height // 2
            for color_name, count in cost.items():
                rgb = self.COLOR_RGB_MAP.get(color_name, (140, 140, 140))
                for _ in range(count):
                    pygame.draw.circle(screen, rgb, (circle_x, circle_y), circle_radius)
                    pygame.draw.circle(screen, (60, 60, 60), (circle_x, circle_y), circle_radius, 2)
                    circle_x += circle_spacing

            art_name = lang_arts[i].get("name", f"Art {i+1}") if i < len(lang_arts) else f"Art {i+1}"
            damage = str(art.get("damage", 0))
            if art.get("bonus", False):
                damage += '+'
            art_header = header_font.render(f"{art_name}: {damage}", True, (0, 0, 0))
            text_x = circle_x + 5 if cost else panel_x + 10
            screen.blit(art_header, (text_x, y_offset))

            # Tokkou (color critical)
            tokkou = art.get("tokkou", {})
            if tokkou.get("damage"):
                tokkou_color = self.COLOR_RGB_MAP.get(tokkou.get("color", ""), (140, 140, 140))
                tokkou_text = header_font.render(f" +{tokkou['damage']}", True, tokkou_color)
                screen.blit(tokkou_text, (text_x + art_header.get_width(), y_offset))

            y_offset += header_height

            art_effect = lang_arts[i].get("effect", "") if i < len(lang_arts) else ""
            if art_effect:
                effect_lines, effect_line_height = render_text_wrapped(
                    art_effect, full_width, (60, 60, 60), FONT_NAME, font_size=effect_font_size)
                for line_surface in effect_lines:
                    screen.blit(line_surface, (panel_x + 10, y_offset))
                    y_offset += effect_line_height
                y_offset += 10

        # Extra info
        if extra:
            extra_header = header_font.render("[Extra]", True, (239, 168, 65))
            screen.blit(extra_header, (panel_x + 10, y_offset))
            y_offset += header_height

            effect_lines, effect_line_height = render_text_wrapped(
                extra, full_width, (60, 60, 60), FONT_NAME, font_size=effect_font_size)
            for line_surface in effect_lines:
                screen.blit(line_surface, (panel_x + 10, y_offset))
                y_offset += effect_line_height

    def _draw_oshi_skills(self, screen: pygame.Surface, panel_x: int, panel_y: int,
                          y_offset: int, full_width: int, data: dict, lang_data: dict):
        """Draw oshi skills section in info panel."""
        skills = lang_data.get("skills", {})
        skill_powers = data.get("skill_powers", {})

        skill_effects = [skills.get(st, {}).get("effect", "") for st in ["oshi", "sp", "stage"] if st in skills]
        available_height = panel_y + self.panel_height - y_offset - 10
        effect_font_size = find_consistent_font_size(
            skill_effects, full_width, available_height, FONT_NAME, self._small_font_size,
            header_count=2, header_height=45, spacing=10)

        for skill_type in ["stage", "oshi", "sp"]:
            if skill_type not in skills:
                continue
            skill = skills.get(skill_type, {})
            skill_name = skill.get("name", skill_type.upper())
            skill_power = skill_powers.get(skill_type, 0)
            if skill_power == 0:
                skill_header = render_text_fit(skill_name, full_width, FONT_NAME, self._font_size, (0, 0, 0))
            else:
                skill_header = render_text_fit(f"{skill_name} ({skill_power})", full_width, FONT_NAME, self._font_size, (0, 0, 0))
            screen.blit(skill_header, (panel_x + 10, y_offset))
            y_offset += 45

            skill_effect = skill.get("effect", "")
            if skill_effect:
                effect_lines, effect_line_height = render_text_wrapped(
                    skill_effect, full_width, (60, 60, 60), FONT_NAME, font_size=effect_font_size)
                for line_surface in effect_lines:
                    screen.blit(line_surface, (panel_x + 10, y_offset))
                    y_offset += effect_line_height
                y_offset += 10
