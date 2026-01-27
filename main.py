from src.ui.display import GameDisplay
from src.backend.cards import Card
from src.backend.player import Player
from src.backend.engine import GameEngine

# create players
player = Player("Player 1", "jp")
opponent = Player("Opponent", "en")

# create game engine (test_mode=True allows playing both sides from one device)
engine = GameEngine(player, opponent, test_mode=True)

# add some test cards to hand (remove this once game logic is implemented)
try:
    player.hand.append(Card("hBP03-011", 'C', "ブースターパック「エリートスパーク」"))
    player.hand.append(Card("hBP03-014", 'RR', "ブースターパック「エリートスパーク」"))
    player.hand.append(Card("hBP03-009", 'C', "ブースターパック「エリートスパーク」"))
    player.hand.append(Card("hBP03-084", 'S', "ブースターパック「エリートスパーク」"))

    engine.board.player_zone.cheer_deck.append(Card("hY01-001", 'C', "ブースターパック「エリートスパーク」"))
    engine.board.player_zone.cheer_deck.append(Card("hY01-001", 'C', "ブースターパック「エリートスパーク」"))
    engine.board.player_zone.main_deck.append(Card("hBP03-084", 'S', "ブースターパック「エリートスパーク」"))
    engine.board.player_zone.main_deck.append(Card("hBP03-084", 'S', "ブースターパック「エリートスパーク」"))
    engine.board.player_zone.archive.append(Card("hBP03-084", 'S', "ブースターパック「エリートスパーク」"))
    engine.board.player_zone.archive.append(Card("hBP03-084", 'S', "ブースターパック「エリートスパーク」"))

    engine.board.player_zone.life.append(Card("hY01-001", 'C', "ブースターパック「エリートスパーク」"))
    engine.board.player_zone.life.append(Card("hY01-001", 'C', "ブースターパック「エリートスパーク」"))
    engine.board.player_zone.life.append(Card("hY01-001", 'C', "ブースターパック「エリートスパーク」"))
    engine.board.player_zone.life.append(Card("hY01-001", 'C', "ブースターパック「エリートスパーク」"))
    engine.board.player_zone.life.append(Card("hY01-001", 'C', "ブースターパック「エリートスパーク」"))

    engine.board.player_zone.holo_power.append(Card("hBP03-084", 'S', "ブースターパック「エリートスパーク」"))
    engine.board.player_zone.holo_power.append(Card("hBP03-084", 'S', "ブースターパック「エリートスパーク」"))
    engine.board.player_zone.holo_power.append(Card("hBP03-084", 'S', "ブースターパック「エリートスパーク」"))

    engine.board.player_zone.oshi = Card("hBP03-001", 'OSR', "ブースターパック「エリートスパーク」")
    engine.board.player_zone.center = Card("hBP03-011", 'C', "ブースターパック「エリートスパーク」")
    engine.board.player_zone.collab = Card("hBP03-014", 'RR', "ブースターパック「エリートスパーク」")
    engine.board.player_zone.add_to_back(Card("hBP03-009", 'C', "ブースターパック「エリートスパーク」"))
    engine.board.player_zone.add_to_back(Card("hBP03-009", 'C', "ブースターパック「エリートスパーク」"), True)
    engine.board.player_zone.add_to_back(Card("hBP03-009", 'C', "ブースターパック「エリートスパーク」"))

    engine.board.player_zone.attach_cheer(engine.board.player_zone.center, Card("hY01-001", 'C', "ブースターパック「エリートスパーク」"))


    engine.board.opponent_zone.cheer_deck.append(Card("hY01-001", 'C', "Booster Pack – Elite Spark"))
    engine.board.opponent_zone.main_deck.append(Card("hBP03-084", 'S', "Booster Pack – Elite Spark"))
    engine.board.opponent_zone.archive.append(Card("hBP03-084", 'S', "Booster Pack – Elite Spark"))

    engine.board.opponent_zone.life.append(Card("hY01-001", 'C', "Booster Pack – Elite Spark"))
    engine.board.opponent_zone.life.append(Card("hY01-001", 'C', "Booster Pack – Elite Spark"))
    engine.board.opponent_zone.life.append(Card("hY01-001", 'C', "Booster Pack – Elite Spark"))
    engine.board.opponent_zone.life.append(Card("hY01-001", 'C', "Booster Pack – Elite Spark"))
    engine.board.opponent_zone.life.append(Card("hY01-001", 'C', "Booster Pack – Elite Spark"))

    engine.board.opponent_zone.holo_power.append(Card("hBP03-084", 'S', "Booster Pack – Elite Spark"))
    engine.board.opponent_zone.holo_power.append(Card("hBP03-084", 'S', "Booster Pack – Elite Spark"))
    engine.board.opponent_zone.holo_power.append(Card("hBP03-084", 'S', "Booster Pack – Elite Spark"))

    engine.board.opponent_zone.oshi = Card("hBP03-001", 'OSR', "Booster Pack – Elite Spark")
    engine.board.opponent_zone.center = Card("hBP03-011", 'C', "Booster Pack – Elite Spark")
    engine.board.opponent_zone.collab = Card("hBP03-014", 'RR', "Booster Pack – Elite Spark")
    engine.board.opponent_zone.add_to_back(Card("hBP03-009", 'C', "Booster Pack – Elite Spark"))
    engine.board.opponent_zone.add_to_back(Card("hBP03-009", 'C', "Booster Pack – Elite Spark"), True)
    engine.board.opponent_zone.add_to_back(Card("hBP03-009", 'C', "Booster Pack – Elite Spark"))

    engine.board.opponent_zone.attach_cheer(engine.board.player_zone.center, Card("hY01-001", 'C', "Booster Pack – Elite Spark"))
except ValueError:
    pass  # cards not found

display = GameDisplay(engine, 60)
display.run()
