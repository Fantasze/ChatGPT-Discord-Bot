"""Core Tetris game logic used by the Discord bot.

This module implements a light-weight version of the Tetris rules that is
sufficient for a text based battle experience.  The game logic keeps track of
piece rotation, collision, line clears and garbage handling.  It purposely does
not try to emulate every nuance of modern Tetris rule sets (wall kicks are only
approximated) but it provides deterministic behaviour that can easily be unit
tested.
"""
from __future__ import annotations

from dataclasses import dataclass
import random
from typing import Iterable, List, Optional, Sequence, Tuple

# Board configuration constants
BOARD_WIDTH = 10
BOARD_HEIGHT = 20

# Tetrimino definitions.  The coordinates are expressed inside a 4x4 bounding
# box where (0, 0) represents the top-left corner.  Each rotation state contains
# four (x, y) tuples describing the squares occupied by the piece.
PIECE_SHAPES = {
    "I": (
        ((0, 1), (1, 1), (2, 1), (3, 1)),
        ((2, 0), (2, 1), (2, 2), (2, 3)),
        ((0, 2), (1, 2), (2, 2), (3, 2)),
        ((1, 0), (1, 1), (1, 2), (1, 3)),
    ),
    "O": (
        ((1, 0), (2, 0), (1, 1), (2, 1)),
        ((1, 0), (2, 0), (1, 1), (2, 1)),
        ((1, 0), (2, 0), (1, 1), (2, 1)),
        ((1, 0), (2, 0), (1, 1), (2, 1)),
    ),
    "T": (
        ((1, 0), (0, 1), (1, 1), (2, 1)),
        ((1, 0), (1, 1), (2, 1), (1, 2)),
        ((0, 1), (1, 1), (2, 1), (1, 2)),
        ((1, 0), (0, 1), (1, 1), (1, 2)),
    ),
    "S": (
        ((1, 0), (2, 0), (0, 1), (1, 1)),
        ((1, 0), (1, 1), (2, 1), (2, 2)),
        ((1, 1), (2, 1), (0, 2), (1, 2)),
        ((0, 0), (0, 1), (1, 1), (1, 2)),
    ),
    "Z": (
        ((0, 0), (1, 0), (1, 1), (2, 1)),
        ((2, 0), (1, 1), (2, 1), (1, 2)),
        ((0, 1), (1, 1), (1, 2), (2, 2)),
        ((1, 0), (0, 1), (1, 1), (0, 2)),
    ),
    "J": (
        ((0, 0), (0, 1), (1, 1), (2, 1)),
        ((1, 0), (2, 0), (1, 1), (1, 2)),
        ((0, 1), (1, 1), (2, 1), (2, 2)),
        ((1, 0), (1, 1), (0, 2), (1, 2)),
    ),
    "L": (
        ((2, 0), (0, 1), (1, 1), (2, 1)),
        ((1, 0), (1, 1), (1, 2), (2, 2)),
        ((0, 1), (1, 1), (2, 1), (0, 2)),
        ((0, 0), (1, 0), (1, 1), (1, 2)),
    ),
}

ALL_PIECES = tuple(PIECE_SHAPES.keys())


class PieceGenerator:
    """Generates tetriminos using the 7-bag system or a fixed sequence."""

    def __init__(self, seed: Optional[int] = None, sequence: Optional[Sequence[str]] = None) -> None:
        self.random = random.Random(seed)
        self._bag: List[str] = []
        self._sequence = list(sequence) if sequence else None

    def next_piece(self) -> str:
        if self._sequence:
            return self._sequence.pop(0)
        if not self._bag:
            self._bag = list(ALL_PIECES)
            self.random.shuffle(self._bag)
        return self._bag.pop()


@dataclass
class ActionResult:
    lines_cleared: int
    piece_locked: bool
    game_over: bool
    invalid_actions: List[str]
    board: str


class TetrisPiece:
    def __init__(self, name: str) -> None:
        if name not in PIECE_SHAPES:
            raise ValueError(f"Unknown piece: {name}")
        self.name = name
        self.rotation = 0

    @property
    def states(self) -> Tuple[Tuple[Tuple[int, int], ...], ...]:
        return PIECE_SHAPES[self.name]

    def cells(self, rotation: Optional[int] = None) -> Tuple[Tuple[int, int], ...]:
        index = (rotation if rotation is not None else self.rotation) % len(self.states)
        state = self.states[index]
        min_x = min(x for x, _ in state)
        min_y = min(y for _, y in state)
        return tuple((x - min_x, y - min_y) for x, y in state)

    def width(self, rotation: Optional[int] = None) -> int:
        cells = self.cells(rotation)
        return max(x for x, _ in cells) + 1

    def height(self, rotation: Optional[int] = None) -> int:
        cells = self.cells(rotation)
        return max(y for _, y in cells) + 1


class TetrisGame:
    """Single player Tetris game logic."""

    def __init__(self, *, seed: Optional[int] = None, piece_sequence: Optional[Sequence[str]] = None) -> None:
        self.width = BOARD_WIDTH
        self.height = BOARD_HEIGHT
        self.grid: List[List[Optional[str]]] = [[None for _ in range(self.width)] for _ in range(self.height)]
        self.pending_garbage = 0
        self.game_over = False
        self.generator = PieceGenerator(seed=seed, sequence=piece_sequence)
        self.random = random.Random(seed)
        self.current_piece: Optional[TetrisPiece] = None
        self.current_position: Tuple[int, int] = (0, 0)
        self.spawn_piece()

    def spawn_piece(self) -> None:
        if self.game_over:
            self.current_piece = None
            return
        self._apply_pending_garbage()
        piece_name = self.generator.next_piece()
        piece = TetrisPiece(piece_name)
        spawn_x = (self.width - piece.width()) // 2
        spawn_y = 0
        self.current_piece = piece
        self.current_position = (spawn_x, spawn_y)
        if not self._is_valid_position(piece, spawn_x, spawn_y, piece.rotation):
            # Cannot spawn a new piece -> game over
            self.game_over = True
            self.current_piece = None

    # ------------------------------------------------------------------
    # Movement helpers
    # ------------------------------------------------------------------
    def move(self, dx: int) -> bool:
        if not self.current_piece:
            return False
        x, y = self.current_position
        nx = x + dx
        if self._is_valid_position(self.current_piece, nx, y, self.current_piece.rotation):
            self.current_position = (nx, y)
            return True
        return False

    def rotate(self, direction: int) -> bool:
        if not self.current_piece:
            return False
        piece = self.current_piece
        new_rotation = (piece.rotation + direction) % len(piece.states)
        x, y = self.current_position
        # Basic wall kick tests
        kicks = [(0, 0), (1, 0), (-1, 0), (2, 0), (-2, 0), (0, -1)]
        for dx, dy in kicks:
            if self._is_valid_position(piece, x + dx, y + dy, new_rotation):
                piece.rotation = new_rotation
                self.current_position = (x + dx, y + dy)
                return True
        return False

    def soft_drop(self) -> Tuple[bool, int]:
        if not self.current_piece:
            return False, 0
        x, y = self.current_position
        if self._is_valid_position(self.current_piece, x, y + 1, self.current_piece.rotation):
            self.current_position = (x, y + 1)
            return True, 0
        lines = self._lock_piece()
        return False, lines

    def hard_drop(self) -> int:
        if not self.current_piece:
            return 0
        x, y = self.current_position
        while self._is_valid_position(self.current_piece, x, y + 1, self.current_piece.rotation):
            y += 1
        self.current_position = (x, y)
        return self._lock_piece()

    def queue_garbage(self, amount: int) -> None:
        self.pending_garbage += amount

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def apply_actions(self, actions: Iterable[str]) -> ActionResult:
        lines_cleared = 0
        invalid: List[str] = []
        piece_locked = False
        for raw_action in actions:
            action = raw_action.strip().lower()
            if not action:
                continue
            if action == "left":
                if not self.move(-1):
                    invalid.append(raw_action)
            elif action == "right":
                if not self.move(1):
                    invalid.append(raw_action)
            elif action in {"down", "soft_drop"}:
                moved, cleared = self.soft_drop()
                lines_cleared += cleared
                if cleared:
                    piece_locked = True
                    break
                if not moved:
                    piece_locked = True
                    break
            elif action == "hard_drop":
                cleared = self.hard_drop()
                lines_cleared += cleared
                piece_locked = True
                break
            elif action in {"rotate", "rotate_cw", "cw"}:
                if not self.rotate(1):
                    invalid.append(raw_action)
            elif action in {"rotate_ccw", "ccw"}:
                if not self.rotate(-1):
                    invalid.append(raw_action)
            else:
                invalid.append(raw_action)
        board = self.render()
        return ActionResult(
            lines_cleared=lines_cleared,
            piece_locked=piece_locked,
            game_over=self.game_over,
            invalid_actions=invalid,
            board=board,
        )

    def render(self) -> str:
        board = self._build_board_matrix()
        border = "+" + "-" * self.width + "+"
        lines = [border]
        for row in board:
            lines.append("|" + "".join(row) + "|")
        lines.append(border)
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _lock_piece(self) -> int:
        lines_cleared = 0
        if not self.current_piece:
            return lines_cleared
        for x, y in self._current_piece_cells():
            if 0 <= y < self.height:
                self.grid[y][x] = self.current_piece.name
            else:
                # A block locked above the play field, the player tops out.
                self.game_over = True
        self.current_piece = None
        lines_cleared = self._clear_full_lines()
        self.spawn_piece()
        return lines_cleared

    def _current_piece_cells(self, rotation: Optional[int] = None) -> List[Tuple[int, int]]:
        if not self.current_piece:
            return []
        px, py = self.current_position
        rotation = self.current_piece.rotation if rotation is None else rotation
        return [(px + x, py + y) for x, y in self.current_piece.cells(rotation)]

    def _build_board_matrix(self) -> List[List[str]]:
        board = [["·" for _ in range(self.width)] for _ in range(self.height)]
        for y in range(self.height):
            for x in range(self.width):
                if self.grid[y][x]:
                    board[y][x] = self.grid[y][x]
        for x, y in self._current_piece_cells():
            if 0 <= y < self.height:
                board[y][x] = self.current_piece.name.lower() if self.current_piece else "·"
        return board

    def _clear_full_lines(self) -> int:
        remaining = [row for row in self.grid if not all(cell is not None for cell in row)]
        cleared = self.height - len(remaining)
        for _ in range(cleared):
            remaining.insert(0, [None for _ in range(self.width)])
        self.grid = remaining
        return cleared

    def _apply_pending_garbage(self) -> None:
        while self.pending_garbage > 0:
            hole = self.random.randrange(self.width)
            garbage_row = ["#" for _ in range(self.width)]
            garbage_row[hole] = None
            self.grid.pop(0)
            self.grid.append(garbage_row)
            self.pending_garbage -= 1

    def _is_valid_position(
        self,
        piece: TetrisPiece,
        px: int,
        py: int,
        rotation: Optional[int] = None,
    ) -> bool:
        for x, y in [(px + dx, py + dy) for dx, dy in piece.cells(rotation)]:
            if x < 0 or x >= self.width:
                return False
            if y >= self.height:
                return False
            if y >= 0 and self.grid[y][x] is not None:
                return False
        return True


def lines_to_garbage(lines_cleared: int) -> int:
    """Translate cleared lines to garbage lines sent to the opponent."""
    if lines_cleared <= 0:
        return 0
    attack_table = {1: 0, 2: 1, 3: 2, 4: 4}
    return attack_table.get(lines_cleared, 0)
