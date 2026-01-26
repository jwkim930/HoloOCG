import os
import json

from definitions import ROOT_DIR

class Card:
    def __init__(self, card_id: str, rarity: str, cardset: str):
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
        self.rarity = rarity
        self.cardset = cardset

    def get_image(self, lang: str) -> str | None:
        """
        Return the card's image name.

        :param lang: The language for the image.
        :return: The full path for the card image file.
                 None if no image could be found with the criteria
                 (language, rarity, cardset)
        """
        if lang not in ['en', 'jp']:
            raise ValueError(f"invalid language: {lang}")
        rarities = self.data[lang]["rarities"]
        cardsets = self.data[lang]["cardset"]
        images = self.data[lang]["images"]
        for i in range(len(self.data[lang]["rarities"])):
            if self.rarity == rarities[i] and self.cardset == cardsets[i]:
                return os.path.join(ROOT_DIR, images[i])
        return None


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