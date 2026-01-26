from src.ui.display import GameDisplay
from src.backend.cards import Card

display = GameDisplay('en', 60)

# add some test cards to hand (remove this once game logic is implemented)
try:
    display.hand_cards.append(Card("hBP03-011", 'C', "Booster Pack – Elite Spark"))
    display.hand_cards.append(Card("hBP03-014", 'RR', "Booster Pack – Elite Spark"))
    display.hand_cards.append(Card("hY01-001", 'C', "Booster Pack – Elite Spark"))
    display.hand_cards.append(Card("hBP03-009", 'C', "Booster Pack – Elite Spark"))
    display.hand_cards.append(Card("hBP03-001", 'OSR', "Booster Pack – Elite Spark"))
    display.hand_cards.append(Card("hBP03-084", 'S', "Booster Pack – Elite Spark"))
except ValueError:
    pass  # cards not found

display.run()