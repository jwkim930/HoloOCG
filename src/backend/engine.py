import random

from src.backend.player import Player
from src.backend.board import Board, HolomemSlot
from src.backend.cards import Card


class GameEngine:
    """Manages game state and turn tracking."""

    def __init__(self, player: Player, opponent: Player, test_mode: bool = False):
        self.player = player
        self.opponent = opponent
        self.board = Board()
        self.current_turn: Player = player  # reference to the player whose turn it is
        self.test_mode = test_mode

    def switch_turn(self) -> None:
        """Switch to the other player's turn.

        In test mode, also swaps the player/opponent perspectives so both
        sides can be played from one device.
        """
        # switch turn to the other player
        if self.current_turn is self.player:
            self.current_turn = self.opponent
        else:
            self.current_turn = self.player

        if self.test_mode:
            self._swap_players()

    def _swap_players(self) -> None:
        """Swap player and opponent (for test mode)."""
        self.player, self.opponent = self.opponent, self.player
        self.board.player_zone, self.board.opponent_zone = (
            self.board.opponent_zone, self.board.player_zone
        )

    # ========== Hand Operations ==========

    def draw_cards(self, count: int = 1) -> int:
        """Draw cards from player's main_deck to hand.

        :param count: Number of cards to draw.
        :return: Actual number of cards drawn.
        """
        zone = self.board.player_zone
        drawn = 0
        for _ in range(count):
            if zone.main_deck:
                self.player.hand.append(zone.main_deck.pop(0))
                drawn += 1
        return drawn

    def send_hand_to_deck(self, card: Card = None, shuffle: bool = True) -> bool:
        """Send card (or all cards if None) from hand to main_deck.

        :param card: The card to send, or None to send all cards.
        :param shuffle: Whether to shuffle the deck after adding cards.
        :return: True if operation succeeded, False if card was not in hand.
        """
        zone = self.board.player_zone
        if card is None:
            zone.main_deck.extend(self.player.hand)
            self.player.hand.clear()
        elif card in self.player.hand:
            self.player.hand.remove(card)
            zone.main_deck.append(card)
        else:
            return False
        if shuffle:
            random.shuffle(zone.main_deck)
        return True

    def send_hand_to_archive(self, card: Card) -> bool:
        """Send a card from hand to archive.

        :param card: The card to send.
        :return: True if card was found and archived, False otherwise.
        """
        zone = self.board.player_zone
        if card in self.player.hand:
            self.player.hand.remove(card)
            zone.archive.append(card)
            return True
        return False

    def play_support_from_hand(self, card: Card) -> bool:
        """Play a support card from hand to support_in_effect.

        :param card: The support card to play.
        :return: True if card was played, False if not in hand or not a support card.
        """
        if card not in self.player.hand or card.card_type != "support":
            return False
        self.player.hand.remove(card)
        self.board.player_zone.support_in_effect.append(card)
        return True

    def move_slot_to_hand(self, slot_data: HolomemSlot) -> Card:
        """Move holomem from slot to hand, archive attachments.

        Stacked cards, attached cheers, and attached supports all go to archive.
        The main holomem card goes to hand.

        :param slot_data: The slot data containing the holomem.
        :return: The main holomem card that was moved to hand.
        """
        zone = self.board.player_zone
        # Stacked and attached cards go to archive
        for stacked in slot_data.get("stacked_cards", []):
            zone.archive.append(stacked)
        for cheer in slot_data.get("attached_cheers", []):
            zone.archive.append(cheer)
        for support in slot_data.get("attached_supports", []):
            zone.archive.append(support)
        # Main card goes to hand
        card = slot_data["card"]
        self.player.hand.append(card)
        return card

    # ========== Archive Operations ==========

    def send_archive_to_hand(self, card: Card):
        """Move a non-cheer card from archive to hand.

        :param card: The card to move from archive.
        """
        zone = self.board.player_zone
        if card in zone.archive and card.card_type != "cheer":
            zone.archive.remove(card)
            self.player.hand.append(card)
