import pygame
import os

WINDOW_SIZE_X = 1280
WINDOW_SIZE_Y = 720
LANGUAGE = "EN"

pygame.init()
screen = pygame.display.set_mode((WINDOW_SIZE_X, WINDOW_SIZE_Y))
center = pygame.Vector2(WINDOW_SIZE_X / 2, WINDOW_SIZE_Y / 2)
clock = pygame.time.Clock()
running = True

while running:
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
    screen.fill('white')
    board_image = pygame.image.load(os.path.join(os.getcwd(), os.pardir, os.pardir, "data", "other_images", f"{LANGUAGE}_board.jpg")).convert_alpha()
    screen.blit(pygame.transform.flip(pygame.transform.scale(board_image, (WINDOW_SIZE_Y, WINDOW_SIZE_Y / 2)), True, True), (0, 0))
    screen.blit(pygame.transform.scale(board_image, (WINDOW_SIZE_Y, WINDOW_SIZE_Y / 2)), (0, WINDOW_SIZE_Y / 2))

    pygame.display.update()
    clock.tick(60)