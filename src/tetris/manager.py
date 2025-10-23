"""Runtime helpers to keep track of active Tetris battles on Discord."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, Optional, Sequence, Tuple

from .battle import BattleTurnResult, TetrisBattle


@dataclass
class BattleContext:
    battle: TetrisBattle
    players: Tuple[int, int]

    def index_for(self, user_id: int) -> Optional[int]:
        try:
            return self.players.index(user_id)
        except ValueError:
            return None

    def opponent_for(self, user_id: int) -> Optional[int]:
        idx = self.index_for(user_id)
        if idx is None:
            return None
        return self.players[1 - idx]


class TetrisBattleManager:
    """In-memory registry for active Discord battles."""

    def __init__(self) -> None:
        self._battles: Dict[int, BattleContext] = {}

    def start_battle(
        self,
        channel_id: int,
        player_a: int,
        player_b: int,
        *,
        seed: Optional[int] = None,
        piece_sequences: Optional[Sequence[Sequence[str]]] = None,
    ) -> TetrisBattle:
        if channel_id in self._battles:
            raise ValueError("A Tetris battle is already active in this channel")
        battle = TetrisBattle(seed=seed, piece_sequences=piece_sequences)
        self._battles[channel_id] = BattleContext(battle=battle, players=(player_a, player_b))
        return battle

    def end_battle(self, channel_id: int) -> None:
        self._battles.pop(channel_id, None)

    def get_battle(self, channel_id: int) -> Optional[BattleContext]:
        return self._battles.get(channel_id)

    def play_turn(self, channel_id: int, user_id: int, actions: Iterable[str]) -> BattleTurnResult:
        context = self._require_battle(channel_id)
        player_index = context.index_for(user_id)
        if player_index is None:
            raise ValueError("You are not part of the current Tetris battle")
        result = context.battle.take_turn(player_index, actions)
        if result.winner is not None:
            self.end_battle(channel_id)
        return result

    def render(self, channel_id: int) -> str:
        context = self._require_battle(channel_id)
        return context.battle.render()

    def current_player_id(self, channel_id: int) -> int:
        context = self._require_battle(channel_id)
        current = context.battle.current_player
        return context.players[current]

    def _require_battle(self, channel_id: int) -> BattleContext:
        if channel_id not in self._battles:
            raise ValueError("No active Tetris battle in this channel")
        return self._battles[channel_id]
