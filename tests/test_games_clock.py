from __future__ import annotations

import time
import uuid
from unittest.mock import AsyncMock

import chess

from app.games.service import ActiveGameState, GamesService


def test_consume_clock_decreases_white_time():
    service = GamesService(db=AsyncMock())
    state = ActiveGameState(
        game_id=uuid.uuid4(),
        board=chess.Board(),
        white_user_id=uuid.uuid4(),
        black_user_id=uuid.uuid4(),
        white_time_ms=5000,
        black_time_ms=5000,
        increment_ms=0,
    )
    state.turn_started_monotonic = time.monotonic() - 1.2

    spent_ms, timed_out = service._consume_clock(state, is_white_turn=True)

    assert spent_ms >= 1000
    assert 0 < state.white_time_ms < 5000
    assert timed_out is False


def test_consume_clock_timeout_when_time_reaches_zero():
    service = GamesService(db=AsyncMock())
    state = ActiveGameState(
        game_id=uuid.uuid4(),
        board=chess.Board(),
        white_user_id=uuid.uuid4(),
        black_user_id=uuid.uuid4(),
        white_time_ms=500,
        black_time_ms=5000,
        increment_ms=0,
    )
    state.turn_started_monotonic = time.monotonic() - 1.0

    _, timed_out = service._consume_clock(state, is_white_turn=True)

    assert state.white_time_ms == 0
    assert timed_out is True