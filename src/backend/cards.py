import os
import json

from definitions import ROOT_DIR

class Card:
    def __init__(self, card_id: str):
        data = None
        walk_root = os.path.join(ROOT_DIR, "data", "cards")
        for dirpath, dirnames, filenames in os.walk(walk_root):
            if dirpath != walk_root:  # skip scheme files
                if f"{card_id}.json" in filenames:
                    with open(os.path.join(dirpath, f"{card_id}.json"), 'r', encoding='utf-8') as f:
                        data = json.loads(f.read())
        if data is None:
            raise ValueError(f"card id {card_id} not found")
        self.data = data


class OshiCard(Card):
    pass


class HolomemCard(Card):
    pass


class SupportCard(Card):
    pass


class Deck:
    pass


class RegularDeck(Deck):
    pass


class CheerDeck(Deck):
    pass


class ArchiveDeck(Deck):
    pass


class LifeDeck(Deck):
    pass