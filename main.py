from src.ui.display import GameDisplay
from src.backend.cards import Card

display = GameDisplay('jp', 60)

# add some test cards to hand (remove this once game logic is implemented)
try:
    display.hand_cards.append(Card("hBP03-011", 'C', "ブースターパック「エリートスパーク」"))
    display.hand_cards.append(Card("hBP03-014", 'RR', "ブースターパック「エリートスパーク」"))
    display.hand_cards.append(Card("hY01-001", 'C', "ブースターパック「エリートスパーク」"))
    display.hand_cards.append(Card("hBP03-009", 'C', "ブースターパック「エリートスパーク」"))
    display.hand_cards.append(Card("hBP03-001", 'OUR', "ブースターパック「エリートスパーク」"))
    display.hand_cards.append(Card("hBP03-084", 'S', "ブースターパック「エリートスパーク」"))
except ValueError:
    pass  # cards not found

display.run()