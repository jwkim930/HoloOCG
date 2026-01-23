import pygame
import os

from definitions import ROOT_DIR

class GameDisplay:
    def __init__(self, width: int, height: int, lang: str, fps: int):
        if width < 1280 or height < 720:
            raise ValueError(f"size ({width}, {height}) is below minimum")
        lang = lang.upper()
        if lang not in ["EN", "JP"]:
            raise ValueError(f"invalid language: {lang}")
        if fps > 0:
            raise ValueError("negative fps")
        self.width = width
        self.height = height
        self.lang = lang
        self.fps = fps

    def reset_screen(self):
        pygame.init()
        screen = pygame.display.set_mode((self.width, self.height))
        clock = pygame.time.Clock()
        running = True

        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
            screen.fill('white')
            board_image = pygame.image.load(
                os.path.join(ROOT_DIR, "data", "other_images", f"{self.lang}_board.jpg")
            ).convert_alpha()
            screen.blit(
                pygame.transform.flip(pygame.transform.scale(board_image, (self.height, self.height / 2)), True,
                                      True), (0, 0))
            screen.blit(pygame.transform.scale(board_image, (self.height, self.height / 2)), (0, self.height / 2))

            pygame.display.update()
            clock.tick(self.fps)