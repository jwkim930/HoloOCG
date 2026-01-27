from src.backend.cards import Card


class Player:
    """Represents a player with their hand."""

    def __init__(self, name: str, lang: str):
        lang = lang.upper()
        if lang not in ["EN", "JP"]:
            raise ValueError("invalid language: " + lang)
        self.name = name
        self.lang = lang
        self.hand: list[Card] = []
