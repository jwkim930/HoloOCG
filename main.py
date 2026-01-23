from src.ui.display import GameDisplay

WINDOW_SIZE_X = 1280
WINDOW_SIZE_Y = 720
LANGUAGE = "JP"

display = GameDisplay(WINDOW_SIZE_X, WINDOW_SIZE_Y, LANGUAGE)
display.reset_screen()