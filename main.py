from src.ui.display import GameDisplay
from src.backend.player import Player
from src.backend.engine import GameEngine

# create players
player = Player("My Player", "jp")
opponent = Player("Opponent Player", "en")

# create game engine (test_mode=True allows playing both sides from one device)
engine = GameEngine(player, opponent, test_mode=False)

display = GameDisplay(engine, 30)
display.run()
