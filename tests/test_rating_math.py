from __future__ import annotations

from app.db.models.game import GameResult
from app.rating.service import RatingService


def test_elo_expected_probability_is_symmetric():
    service = RatingService(db=None)  # type: ignore[arg-type]

    white_expected = service._expected(1200, 1200)
    black_expected = service._expected(1200, 1200)

    assert round(white_expected, 3) == 0.5
    assert round(black_expected, 3) == 0.5


def test_elo_score_mapping():
    service = RatingService(db=None)  # type: ignore[arg-type]

    assert service._score_from_result(GameResult.WHITE_WIN) == (1.0, 0.0)
    assert service._score_from_result(GameResult.BLACK_WIN) == (0.0, 1.0)
    assert service._score_from_result(GameResult.DRAW) == (0.5, 0.5)


def test_elo_k_factor():
    service = RatingService(db=None)  # type: ignore[arg-type]

    assert service._k_factor(0) == service.settings.elo_k_provisional
    assert service._k_factor(service.settings.provisional_games_count + 1) == service.settings.elo_k_regular