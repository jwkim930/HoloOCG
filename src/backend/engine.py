from src.backend.player import Player
from src.backend.board import Board, PlayerZone


class GameEngine:
    """Manages game state and turn tracking."""

    def __init__(self, player: Player, opponent: Player):
        self.player = player
        self.opponent = opponent
        self.board = Board()
        self.current_turn: str = "player"  # "player" or "opponent"

    def switch_turn(self) -> None:
        """Switch to the other player's turn."""
        if self.current_turn == "player":
            self.current_turn = "opponent"
        else:
            self.current_turn = "player"

    def get_current_player(self) -> Player:
        """Get the player whose turn it is."""
        if self.current_turn == "player":
            return self.player
        return self.opponent

    def get_current_zone(self) -> PlayerZone:
        """Get the board zone for the current player."""
        if self.current_turn == "player":
            return self.board.player_zone
        return self.board.opponent_zone
