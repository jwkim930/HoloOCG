from src.ui.display import GameDisplay
from src.backend.player import Player
from src.backend.engine import GameEngine

# create players
player = Player("Main Player", "jp")
opponent = Player("Opponent Player", "en")

# create game engine (test_mode=True allows playing both sides from one device)
engine = GameEngine(player, opponent)

display = GameDisplay(engine, 30)
display.run()
