"""Battle mode utilities built on top of :mod:`src.tetris.game`."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence

from .game import ActionResult, TetrisGame, lines_to_garbage


def render_boards(left_board: str, right_board: str) -> str:
    left_lines = left_board.splitlines()
    right_lines = right_board.splitlines()
    if not left_lines or not right_lines:
        return ""
    title_width = len(left_lines[0])
    header = "Player 1".ljust(title_width + 3) + "Player 2"
    combined: List[str] = [header]
    for l_line, r_line in zip(left_lines, right_lines):
        combined.append(f"{l_line}   {r_line}")
    return "\n".join(combined)


@dataclass
class BattleTurnResult:
    player_index: int
    lines_cleared: int
    garbage_sent: int
    piece_locked: bool
    invalid_actions: List[str]
    board: str
    opponent_board: str
    winner: Optional[int]
    next_player: Optional[int]


class TetrisBattle:
    """Manage two :class:`TetrisGame` instances in a versus mode."""

    def __init__(
        self,
        *,
        seed: Optional[int] = None,
        piece_sequences: Optional[Sequence[Sequence[str]]] = None,
    ) -> None:
        seed_a = seed
        seed_b = seed + 1 if seed is not None else None
        sequences = list(piece_sequences) if piece_sequences else []
        seq_a = sequences[0] if len(sequences) > 0 else None
        seq_b = sequences[1] if len(sequences) > 1 else None
        self.games = [
            TetrisGame(seed=seed_a, piece_sequence=seq_a),
            TetrisGame(seed=seed_b, piece_sequence=seq_b),
        ]
        self.current_player = 0
        self.winner: Optional[int] = None

    def take_turn(self, player_index: int, actions: Iterable[str]) -> BattleTurnResult:
        if self.winner is not None:
            raise ValueError("The battle has already finished")
        if player_index != self.current_player:
            raise ValueError("It is not this player's turn")
        game = self.games[player_index]
        result: ActionResult = game.apply_actions(actions)
        lines = result.lines_cleared
        garbage = 0
        winner: Optional[int] = None
        next_player: Optional[int] = self.current_player
        if result.piece_locked:
            garbage = lines_to_garbage(lines)
            opponent_index = 1 - player_index
            if garbage:
                self.games[opponent_index].queue_garbage(garbage)
            if result.game_over:
                winner = opponent_index
                self.winner = winner
                next_player = None
            else:
                self.current_player = opponent_index
                next_player = self.current_player
        opponent_board = self.games[1 - player_index].render()
        return BattleTurnResult(
            player_index=player_index,
            lines_cleared=lines,
            garbage_sent=garbage,
            piece_locked=result.piece_locked,
            invalid_actions=result.invalid_actions,
            board=result.board,
            opponent_board=opponent_board,
            winner=winner,
            next_player=next_player,
        )

    def render(self) -> str:
        return render_boards(self.games[0].render(), self.games[1].render())

    def is_active(self) -> bool:
        return self.winner is None
