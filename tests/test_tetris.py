import pytest

from src.tetris.game import TetrisGame
from src.tetris.battle import TetrisBattle


def test_hard_drop_clears_line():
    game = TetrisGame(piece_sequence=["I", "O"])
    # Prepare the bottom line so that the I piece clears it when dropped.
    for x in range(6):
        game.grid[game.height - 1][x] = "X"
    result = game.apply_actions(["right", "right", "right", "hard_drop"])
    assert result.piece_locked is True
    assert result.lines_cleared == 1
    # After clearing the line the bottom row should be empty again.
    assert all(cell is None for cell in game.grid[game.height - 1])
    assert game.current_piece is not None
    assert game.current_piece.name == "O"


def test_attack_converts_to_garbage():
    # Player 0 will clear a double to send garbage to player 1.
    battle = TetrisBattle(piece_sequences=[["I", "O"], ["O", "O"]])
    player0 = battle.games[0]
    # Fill the bottom two rows except for column 4.
    for y in range(player0.height - 2, player0.height):
        for x in range(player0.width):
            player0.grid[y][x] = "X"
        player0.grid[y][4] = None
    result = battle.take_turn(0, ["right", "rotate", "hard_drop"])
    assert result.garbage_sent == 1
    assert battle.games[1].pending_garbage == 1
    # When the second player locks their piece, the garbage should appear.
    battle.take_turn(1, ["hard_drop"])
    bottom_row = battle.games[1].grid[-1]
    assert bottom_row.count("#") == battle.games[1].width - 1


def test_turn_validation():
    battle = TetrisBattle(piece_sequences=[["O"], ["O"]])
    # Player 1 should not be able to act first.
    with pytest.raises(ValueError):
        battle.take_turn(1, ["hard_drop"])
