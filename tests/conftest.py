from __future__ import annotations

import os

import pytest

from app.games.chess_engine import ChessEngine

os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-with-minimum-32-chars")


@pytest.fixture
def chess_engine() -> ChessEngine:
    return ChessEngine()
