from src.backend.player import Player
from src.backend.board import Board, HolomemSlot
from src.backend.cards import Card, Deck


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
            self.swap_players()

    def swap_players(self) -> None:
        """Swap player and opponent perspectives (for test mode and network action replay)."""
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
        drawn = zone.main_deck.draw(count)
        self.player.hand.add_to_bottom(drawn)
        return len(drawn)

    def send_hand_to_deck(self, card: Card = None) -> bool:
        """Send card (or all cards if None) from hand to main_deck.

        :param card: The card to send, or None to send all cards.
        :return: True if operation succeeded, False if card was not in hand.
        """
        zone = self.board.player_zone
        if card is None:
            zone.main_deck.add_to_top(self.player.hand.draw(len(self.player.hand)))
        else:
            removed = self.player.hand.remove(card)
            if removed is None:
                return False
            zone.main_deck.add_to_top([removed])
        return True

    def send_hand_to_deck_bottom(self, card: Card) -> bool:
        """Send a card from hand to the bottom of main_deck.

        :param card: The card to send.
        :return: True if operation succeeded, False if card was not in hand.
        """
        zone = self.board.player_zone
        removed = self.player.hand.remove(card)
        if removed is None:
            return False
        zone.main_deck.add_to_bottom([removed])
        return True

    def send_hand_to_archive(self, card: Card) -> bool:
        """Send a card from hand to archive.

        :param card: The card to send.
        :return: True if card was found and archived, False otherwise.
        """
        zone = self.board.player_zone
        removed = self.player.hand.remove(card)
        if removed is None:
            return False
        zone.archive.add_to_top([removed])
        return True

    def play_support_from_hand(self, card: Card) -> bool:
        """Play a support card from hand to support_in_effect.

        :param card: The support card to play.
        :return: True if card was played, False if not in hand or not a support card.
        """
        if card.card_type != "support":
            return False
        removed = self.player.hand.remove(card)
        if removed is None:
            return False
        self.board.player_zone.support_in_effect.add_to_top([removed])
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
        zone.archive.add_to_top(slot_data.get("stacked_cards", Deck()))
        zone.archive.add_to_top(slot_data.get("attached_cheers", Deck()))
        zone.archive.add_to_top(slot_data.get("attached_supports", Deck()))
        # Main card goes to hand
        card = slot_data["card"]
        self.player.hand.add_to_bottom([card])
        return card

    # ========== Archive Operations ==========

    def send_archive_to_hand(self, card: Card):
        """Move a non-cheer card from archive to hand.

        :param card: The card to move from archive.
        """
        zone = self.board.player_zone
        if card.card_type != "cheer":
            removed = zone.archive.remove(card)
            if removed is None:
                return
            self.player.hand.add_to_bottom([removed])
