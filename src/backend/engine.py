from src.backend.player import Player
from src.backend.board import Board, PlayerZone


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
