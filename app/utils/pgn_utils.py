from __future__ import annotations

import io
from collections.abc import Iterable

import chess
import chess.pgn


def moves_to_pgn(uci_moves: Iterable[str], initial_fen: str | None = None) -> str:
    board = chess.Board(initial_fen) if initial_fen else chess.Board()
    game = chess.pgn.Game()
    node = game

    for uci in uci_moves:
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves:
            raise ValueError(f"Illegal move in PGN conversion: {uci}")
        board.push(move)
        node = node.add_variation(move)

    exporter = chess.pgn.StringExporter(headers=True, variations=False, comments=False)
    return game.accept(exporter)


def pgn_to_uci_moves(pgn_text: str) -> list[str]:
    handle = io.StringIO(pgn_text)
    game = chess.pgn.read_game(handle)
    if game is None:
        return []

    board = game.board()
    moves: list[str] = []
    for move in game.mainline_moves():
        if move not in board.legal_moves:
            raise ValueError("PGN contains illegal move")
        moves.append(move.uci())
        board.push(move)
    return moves