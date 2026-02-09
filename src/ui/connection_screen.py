import json
import os
from typing import Optional

import pygame

from definitions import ROOT_DIR, WINDOW_WIDTH, WINDOW_HEIGHT, FONT_NAME
from src.backend.network import NetworkManager, ConnectionState
from src.ui.display_util import render_text_fit


class ConnectionScreen:
    """Host/Join UI for LAN multiplayer connection setup."""

    def __init__(self, lang: str, network: NetworkManager):
        self.lang = lang
        self.network = network
        self._load_locale()

        # UI state
        self._mode: Optional[str] = None  # None = choose, "host", "join"
        self._ip_text: str = ""
        self._ip_active: bool = False
        self._ip_composition: str = ""

        # UI rects
        self._host_rect: Optional[pygame.Rect] = None
        self._join_rect: Optional[pygame.Rect] = None
        self._back_rect: Optional[pygame.Rect] = None
        self._connect_rect: Optional[pygame.Rect] = None
        self._ip_rect: Optional[pygame.Rect] = None

        # Fonts
        self._font = pygame.font.SysFont(FONT_NAME, 40)
        self._small_font = pygame.font.SysFont(FONT_NAME, 28)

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

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        """Handle events. Returns 'back' or 'connected', or None."""
        # Handle IP text input when active
        if self._ip_active:
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self._ip_active = False
                    self._ip_composition = ""
                    pygame.key.stop_text_input()
                    return None
                elif event.key == pygame.K_RETURN:
                    self._ip_active = False
                    self._ip_composition = ""
                    pygame.key.stop_text_input()
                    if self._ip_text:
                        self.network.join_game(self._ip_text)
                    return None
                elif event.key == pygame.K_BACKSPACE:
                    if self._ip_composition:
                        return None
                    elif self._ip_text:
                        self._ip_text = self._ip_text[:-1]
                    return None
            elif event.type == pygame.TEXTEDITING:
                self._ip_composition = event.text
                return None
            elif event.type == pygame.TEXTINPUT:
                self._ip_composition = ""
                self._ip_text += event.text
                return None

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            x, y = event.pos

            # Back button
            if self._back_rect and self._back_rect.collidepoint(x, y):
                if self._mode is not None:
                    # Go back to choose screen, cancel any pending connection
                    if self.network.state in (ConnectionState.HOSTING, ConnectionState.CONNECTING):
                        self.network.disconnect()
                    self._mode = None
                    self._ip_text = ""
                    self._ip_active = False
                    self._ip_composition = ""
                    return None
                return "back"

            if self._mode is None:
                # Choose mode
                if self._host_rect and self._host_rect.collidepoint(x, y):
                    self._mode = "host"
                    self.network.host_game()
                    return None
                if self._join_rect and self._join_rect.collidepoint(x, y):
                    self._mode = "join"
                    return None
            elif self._mode == "join":
                # IP input click
                if self._ip_rect and self._ip_rect.collidepoint(x, y):
                    self._ip_active = True
                    pygame.key.start_text_input()
                    pygame.key.set_text_input_rect(self._ip_rect)
                    return None
                else:
                    if self._ip_active:
                        self._ip_active = False
                        self._ip_composition = ""
                        pygame.key.stop_text_input()

                # Connect button
                if self._connect_rect and self._connect_rect.collidepoint(x, y):
                    if self._ip_text and self.network.state == ConnectionState.DISCONNECTED:
                        self.network.join_game(self._ip_text)
                    return None

        # Check for connection state change
        if self.network.state == ConnectionState.CONNECTED:
            return "connected"

        # Check for error → allow retry
        if self.network.state == ConnectionState.ERROR:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                # Reset to allow retry
                self.network.disconnect()
                if self._mode == "host":
                    self.network.host_game()
                elif self._mode == "join":
                    self.network.state = ConnectionState.DISCONNECTED

        return None

    def draw(self, screen: pygame.Surface):
        """Draw the connection screen."""
        screen.fill((30, 30, 40))

        # Title
        title = render_text_fit(self._t("connection_title"), 600, FONT_NAME, 48, (255, 255, 255))
        title_rect = title.get_rect(centerx=WINDOW_WIDTH // 2, y=40)
        screen.blit(title, title_rect)

        if self._mode is None:
            self._draw_choose_mode(screen)
        elif self._mode == "host":
            self._draw_host_screen(screen)
        elif self._mode == "join":
            self._draw_join_screen(screen)

        # Back button
        back_width = 200
        back_height = 60
        back_x = (WINDOW_WIDTH - back_width) // 2
        back_y = WINDOW_HEIGHT - 120
        self._back_rect = pygame.Rect(back_x, back_y, back_width, back_height)
        pygame.draw.rect(screen, (80, 60, 60), self._back_rect)
        pygame.draw.rect(screen, (140, 100, 100), self._back_rect, 2)
        back_text = render_text_fit(self._t("connection_back"), back_width - 20, FONT_NAME, 32, (255, 255, 255))
        back_text_rect = back_text.get_rect(center=self._back_rect.center)
        screen.blit(back_text, back_text_rect)

    def _draw_choose_mode(self, screen: pygame.Surface):
        """Draw the host/join choice screen."""
        center_x = WINDOW_WIDTH // 2
        button_width = 300
        button_height = 80
        spacing = 40

        # Host button
        host_y = WINDOW_HEIGHT // 2 - button_height - spacing // 2
        self._host_rect = pygame.Rect(center_x - button_width // 2, host_y, button_width, button_height)
        pygame.draw.rect(screen, (60, 80, 60), self._host_rect)
        pygame.draw.rect(screen, (100, 140, 100), self._host_rect, 2)
        host_text = render_text_fit(self._t("connection_host"), button_width - 20, FONT_NAME, 36, (255, 255, 255))
        host_text_rect = host_text.get_rect(center=self._host_rect.center)
        screen.blit(host_text, host_text_rect)

        # Join button
        join_y = WINDOW_HEIGHT // 2 + spacing // 2
        self._join_rect = pygame.Rect(center_x - button_width // 2, join_y, button_width, button_height)
        pygame.draw.rect(screen, (60, 60, 80), self._join_rect)
        pygame.draw.rect(screen, (100, 100, 140), self._join_rect, 2)
        join_text = render_text_fit(self._t("connection_join"), button_width - 20, FONT_NAME, 36, (255, 255, 255))
        join_text_rect = join_text.get_rect(center=self._join_rect.center)
        screen.blit(join_text, join_text_rect)

    def _draw_host_screen(self, screen: pygame.Surface):
        """Draw the host waiting screen."""
        center_x = WINDOW_WIDTH // 2
        y = WINDOW_HEIGHT // 2 - 80

        # Show local IP
        ip_text = render_text_fit(
            self._t("connection_your_ip", ip=self.network.local_ip),
            600, FONT_NAME, 36, (200, 200, 200)
        )
        ip_rect = ip_text.get_rect(centerx=center_x, y=y)
        screen.blit(ip_text, ip_rect)
        y += 60

        # Show port
        port_text = render_text_fit(
            self._t("connection_port", port=str(NetworkManager.PORT)),
            600, FONT_NAME, 32, (160, 160, 160)
        )
        port_rect = port_text.get_rect(centerx=center_x, y=y)
        screen.blit(port_text, port_rect)
        y += 80

        # Status
        if self.network.state == ConnectionState.HOSTING:
            status = self._t("connection_waiting")
            status_color = (180, 180, 100)
        elif self.network.state == ConnectionState.CONNECTED:
            status = self._t("connection_connected")
            status_color = (100, 255, 100)
        elif self.network.state == ConnectionState.ERROR:
            status = self._t("connection_error")
            status_color = (255, 100, 100)
        else:
            status = ""
            status_color = (200, 200, 200)

        if status:
            status_surface = render_text_fit(status, 600, FONT_NAME, 32, status_color)
            status_rect = status_surface.get_rect(centerx=center_x, y=y)
            screen.blit(status_surface, status_rect)

    def _draw_join_screen(self, screen: pygame.Surface):
        """Draw the join screen with IP input."""
        center_x = WINDOW_WIDTH // 2
        y = WINDOW_HEIGHT // 2 - 100

        # IP label
        label = render_text_fit(self._t("connection_ip_label"), 400, FONT_NAME, 32, (200, 200, 200))
        label_rect = label.get_rect(centerx=center_x, y=y)
        screen.blit(label, label_rect)
        y += 50

        # IP input field
        input_width = 400
        input_height = 50
        self._ip_rect = pygame.Rect(center_x - input_width // 2, y, input_width, input_height)
        if self._ip_active:
            pygame.draw.rect(screen, (70, 70, 80), self._ip_rect)
            pygame.draw.rect(screen, (120, 120, 150), self._ip_rect, 2)
        else:
            pygame.draw.rect(screen, (50, 50, 60), self._ip_rect)
            pygame.draw.rect(screen, (80, 80, 90), self._ip_rect, 2)

        # IP text
        if self._ip_text or self._ip_composition:
            text_x = self._ip_rect.x + 10
            if self._ip_text:
                ip_surface = self._font.render(self._ip_text, True, (255, 255, 255))
                screen.blit(ip_surface, (text_x, self._ip_rect.centery - ip_surface.get_height() // 2))
                text_x += ip_surface.get_width()
            if self._ip_composition:
                comp_surface = self._font.render(self._ip_composition, True, (200, 200, 100))
                screen.blit(comp_surface, (text_x, self._ip_rect.centery - comp_surface.get_height() // 2))
        else:
            placeholder = self._small_font.render("192.168.x.x", True, (100, 100, 100))
            screen.blit(placeholder, (self._ip_rect.x + 10, self._ip_rect.centery - placeholder.get_height() // 2))

        y += input_height + 30

        # Connect button
        btn_width = 200
        btn_height = 50
        self._connect_rect = pygame.Rect(center_x - btn_width // 2, y, btn_width, btn_height)

        can_connect = bool(self._ip_text) and self.network.state == ConnectionState.DISCONNECTED
        if can_connect:
            pygame.draw.rect(screen, (60, 80, 60), self._connect_rect)
            pygame.draw.rect(screen, (100, 140, 100), self._connect_rect, 2)
            text_color = (255, 255, 255)
        else:
            pygame.draw.rect(screen, (50, 50, 50), self._connect_rect)
            pygame.draw.rect(screen, (80, 80, 80), self._connect_rect, 2)
            text_color = (120, 120, 120)

        connect_text = render_text_fit(self._t("connection_connect"), btn_width - 20, FONT_NAME, 30, text_color)
        connect_text_rect = connect_text.get_rect(center=self._connect_rect.center)
        screen.blit(connect_text, connect_text_rect)

        y += btn_height + 30

        # Status
        if self.network.state == ConnectionState.CONNECTING:
            status = self._t("connection_connecting")
            status_color = (180, 180, 100)
        elif self.network.state == ConnectionState.CONNECTED:
            status = self._t("connection_connected")
            status_color = (100, 255, 100)
        elif self.network.state == ConnectionState.ERROR:
            status = self._t("connection_error")
            status_color = (255, 100, 100)
        else:
            status = ""
            status_color = (200, 200, 200)

        if status:
            status_surface = render_text_fit(status, 600, FONT_NAME, 30, status_color)
            status_rect = status_surface.get_rect(centerx=center_x, y=y)
            screen.blit(status_surface, status_rect)
