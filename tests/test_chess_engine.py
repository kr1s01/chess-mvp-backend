from __future__ import annotations

import pytest

from app.db.models.game import GameResult, GameTermination
from app.games.chess_engine import IllegalMoveError


def test_chess_engine_accepts_legal_move(chess_engine):
    board = chess_engine.create_board()
    result = chess_engine.apply_uci_move(board, "e2e4")

    assert result.uci == "e2e4"
    assert result.san == "e4"
    assert result.game_over is False


def test_chess_engine_rejects_illegal_move(chess_engine):
    board = chess_engine.create_board()

    with pytest.raises(IllegalMoveError):
        chess_engine.apply_uci_move(board, "e2e5")


def test_chess_engine_detects_checkmate(chess_engine):
    board = chess_engine.create_board()

    chess_engine.apply_uci_move(board, "f2f3")
    chess_engine.apply_uci_move(board, "e7e5")
    chess_engine.apply_uci_move(board, "g2g4")
    result = chess_engine.apply_uci_move(board, "d8h4")

    assert result.game_over is True
    assert result.result == GameResult.BLACK_WIN
    assert result.termination == GameTermination.CHECKMATE