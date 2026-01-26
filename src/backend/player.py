from src.backend.cards import Card, Deck


class Player:
    """Represents a player with their hand, decks, and oshi card."""

    def __init__(self, name: str, lang: str):
        lang = lang.upper()
        if lang not in ["EN", "JP"]:
            raise ValueError("invalid language: " + lang)
        self.name = name
        self.lang = lang
        self.hand: list[Card] = []
        self.main_deck: Deck = Deck()
        self.cheer_deck: Deck = Deck()
        self.oshi: Card | None = None

    def draw_card(self, n: int = 1) -> list[Card]:
        """
        Draw cards from main deck to hand.

        :param n: Number of cards to draw.
        :return: List of cards drawn.
        """
        drawn = self.main_deck.draw(n)
        self.hand.extend(drawn)
        return drawn

    def draw_cheer(self, n: int = 1) -> list[Card]:
        """
        Draw cards from cheer deck.

        :param n: Number of cards to draw.
        :return: List of cheer cards drawn.
        """
        return self.cheer_deck.draw(n)
