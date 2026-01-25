from src.ui.display import GameDisplay
from src.backend.cards import Card

display = GameDisplay('en', 60)

# add some test cards to hand (remove this once game logic is implemented)
try:
    display.hand_cards.append(Card("hBP03-027"))
    display.hand_cards.append(Card("hBP03-003"))
    display.hand_cards.append(Card("hBP03-099"))
    display.hand_cards.append(Card("hBP01-050"))
    display.hand_cards.append(Card("hBP01-099"))
except ValueError:
    pass  # cards not found

display.run()