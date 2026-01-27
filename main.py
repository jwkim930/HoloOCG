from src.ui.display import GameDisplay
from src.backend.cards import Card
from src.backend.player import Player
from src.backend.engine import GameEngine

# create players
player = Player("Player 1", "en")
opponent = Player("Opponent", "en")

# create game engine
engine = GameEngine(player, opponent)

# add some test cards to hand (remove this once game logic is implemented)
try:
    player.hand.append(Card("hBP03-011", 'C', "Booster Pack – Elite Spark"))
    player.hand.append(Card("hBP03-014", 'RR', "Booster Pack – Elite Spark"))
    player.hand.append(Card("hBP03-009", 'C', "Booster Pack – Elite Spark"))
    player.hand.append(Card("hBP03-084", 'S', "Booster Pack – Elite Spark"))

    engine.board.player_zone.cheer_deck.append(Card("hY01-001", 'C', "Booster Pack – Elite Spark"))
    engine.board.player_zone.main_deck.append(Card("hBP03-084", 'S', "Booster Pack – Elite Spark"))
    engine.board.player_zone.archive.append(Card("hBP03-084", 'S', "Booster Pack – Elite Spark"))

    engine.board.player_zone.life.append(Card("hY01-001", 'C', "Booster Pack – Elite Spark"))
    engine.board.player_zone.life.append(Card("hY01-001", 'C', "Booster Pack – Elite Spark"))
    engine.board.player_zone.life.append(Card("hY01-001", 'C', "Booster Pack – Elite Spark"))
    engine.board.player_zone.life.append(Card("hY01-001", 'C', "Booster Pack – Elite Spark"))
    engine.board.player_zone.life.append(Card("hY01-001", 'C', "Booster Pack – Elite Spark"))

    engine.board.player_zone.holo_power.append(Card("hBP03-084", 'S', "Booster Pack – Elite Spark"))
    engine.board.player_zone.holo_power.append(Card("hBP03-084", 'S', "Booster Pack – Elite Spark"))
    engine.board.player_zone.holo_power.append(Card("hBP03-084", 'S', "Booster Pack – Elite Spark"))

    engine.board.player_zone.oshi = Card("hBP03-001", 'OSR', "Booster Pack – Elite Spark")
    engine.board.player_zone.center = Card("hBP03-011", 'C', "Booster Pack – Elite Spark")
    engine.board.player_zone.collab = Card("hBP03-014", 'RR', "Booster Pack – Elite Spark")
    engine.board.player_zone.add_to_back(Card("hBP03-009", 'C', "Booster Pack – Elite Spark"))
    engine.board.player_zone.add_to_back(Card("hBP03-009", 'C', "Booster Pack – Elite Spark"), True)
    engine.board.player_zone.add_to_back(Card("hBP03-009", 'C', "Booster Pack – Elite Spark"))

    engine.board.player_zone.attach_cheer(engine.board.player_zone.center, Card("hY01-001", 'C', "Booster Pack – Elite Spark"))
except ValueError:
    pass  # cards not found

display = GameDisplay(engine, 60)
display.run()
