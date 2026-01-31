from src.ui.display import GameDisplay
from src.backend.player import Player
from src.backend.engine import GameEngine

# create players
player = Player("Player 1", "en")
opponent = Player("Player 2", "en")

# create game engine (test_mode=True allows playing both sides from one device)
engine = GameEngine(player, opponent, test_mode=True)

display = GameDisplay(engine, 30)
display.run()
