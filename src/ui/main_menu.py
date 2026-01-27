import json
import os
from typing import Optional

import pygame

from definitions import ROOT_DIR


class MainMenu:
    """Main menu UI for the game."""

    WINDOW_WIDTH = 1920
    WINDOW_HEIGHT = 1080

    def __init__(self, lang: str):
        self.lang = lang
        self._load_locale()

        # UI state
        self._button_rects: dict[str, pygame.Rect] = {}

        # Cached assets
        self._logo: Optional[pygame.Surface] = None
        self._font_name = "Meiryo"
        self._font = pygame.font.SysFont(self._font_name, 40)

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
        """Load menu assets."""
        logo_path = os.path.join(ROOT_DIR, "data", "other_images", "game_logo.png")
        self._logo = pygame.image.load(logo_path).convert_alpha()

    def _render_text_fit(self, text: str, max_width: int, color: tuple) -> pygame.Surface:
        """Render text, shrinking font size if needed to fit within max_width."""
        surface = self._font.render(text, True, color)
        if surface.get_width() <= max_width:
            return surface

        # Shrink font until it fits
        for size in range(38, 10, -2):
            font = pygame.font.SysFont(self._font_name, size)
            surface = font.render(text, True, color)
            if surface.get_width() <= max_width:
                return surface

        return surface

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        """Handle events. Returns button name if clicked, None otherwise."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            x, y = event.pos
            for key, rect in self._button_rects.items():
                if rect.collidepoint(x, y):
                    return key
        return None

    def draw(self, screen: pygame.Surface):
        """Draw the main menu screen."""
        # Background
        screen.fill((30, 30, 40))

        # Draw logo centered in upper portion
        if self._logo:
            logo_scale = min(800 / self._logo.get_width(), 400 / self._logo.get_height())
            scaled_width = int(self._logo.get_width() * logo_scale)
            scaled_height = int(self._logo.get_height() * logo_scale)
            scaled_logo = pygame.transform.scale(self._logo, (scaled_width, scaled_height))
            logo_x = (self.WINDOW_WIDTH - scaled_width) // 2
            logo_y = 100
            screen.blit(scaled_logo, (logo_x, logo_y))

        # Menu buttons
        button_width = 300
        button_height = 60
        button_spacing = 20
        button_x = (self.WINDOW_WIDTH - button_width) // 2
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
            self._button_rects[key] = button_rect

            # Draw button background
            pygame.draw.rect(screen, (60, 60, 70), button_rect)
            pygame.draw.rect(screen, (100, 100, 120), button_rect, 2)

            # Draw button text
            text = self._render_text_fit(label, button_width - 20, (255, 255, 255))
            text_rect = text.get_rect(center=button_rect.center)
            screen.blit(text, text_rect)
