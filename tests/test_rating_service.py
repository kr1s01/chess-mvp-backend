from app.db.models.game import GameResult
from app.rating.service import RatingService


class DummySession:
    pass


def test_score_from_result() -> None:
    assert RatingService._score_from_result(GameResult.WHITE_WIN) == (1.0, 0.0)
    assert RatingService._score_from_result(GameResult.BLACK_WIN) == (0.0, 1.0)
    assert RatingService._score_from_result(GameResult.DRAW) == (0.5, 0.5)


def test_expected_score_is_symmetric() -> None:
    expected_a = RatingService._expected(1500, 1300)
    expected_b = RatingService._expected(1300, 1500)

    assert round(expected_a + expected_b, 10) == 1.0


def test_k_factor_provisional_and_regular() -> None:
    service = RatingService(DummySession())
    assert service._k_factor(0) == service.settings.elo_k_provisional
    assert service._k_factor(service.settings.provisional_games_count) == service.settings.elo_k_regular