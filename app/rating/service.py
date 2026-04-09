from __future__ import annotations

import math
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models.game import Game, GameResult, GameStatus
from app.db.models.rating import RatingHistory
from app.db.models.user import User


class RatingService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.settings = get_settings()

    async def apply_rating_for_game(self, game_id: uuid.UUID) -> None:
        async with self.db.begin():
            game = await self.db.scalar(select(Game).where(Game.id == game_id).with_for_update())
            if not game:
                return
            if game.status != GameStatus.FINISHED or not game.rated or game.rating_applied:
                return
            if not game.white_user_id or not game.black_user_id:
                game.rating_applied = True
                return

            users = await self.db.scalars(
                select(User)
                .where(User.id.in_([game.white_user_id, game.black_user_id]))
                .order_by(User.id.asc())
                .with_for_update()
            )
            locked_users = {user.id: user for user in users}
            white_user = locked_users.get(game.white_user_id)
            black_user = locked_users.get(game.black_user_id)
            if white_user is None or black_user is None:
                return

            white_score, black_score = self._score_from_result(game.result)

            white_expected = self._expected(white_user.rating, black_user.rating)
            black_expected = self._expected(black_user.rating, white_user.rating)

            white_k = self._k_factor(white_user.rated_games_count)
            black_k = self._k_factor(black_user.rated_games_count)

            white_new_rating = int(round(white_user.rating + white_k * (white_score - white_expected)))
            black_new_rating = int(round(black_user.rating + black_k * (black_score - black_expected)))

            self.db.add(
                RatingHistory(
                    user_id=white_user.id,
                    game_id=game.id,
                    before_rating=white_user.rating,
                    after_rating=white_new_rating,
                    delta=white_new_rating - white_user.rating,
                )
            )
            self.db.add(
                RatingHistory(
                    user_id=black_user.id,
                    game_id=game.id,
                    before_rating=black_user.rating,
                    after_rating=black_new_rating,
                    delta=black_new_rating - black_user.rating,
                )
            )

            white_user.rating = white_new_rating
            black_user.rating = black_new_rating
            white_user.rated_games_count += 1
            black_user.rated_games_count += 1

            game.rating_applied = True

    async def user_history(self, user_id: uuid.UUID, limit: int = 50) -> list[RatingHistory]:
        limit = max(1, min(limit, 200))
        stmt = (
            select(RatingHistory)
            .where(RatingHistory.user_id == user_id)
            .order_by(desc(RatingHistory.created_at))
            .limit(limit)
        )
        rows = await self.db.scalars(stmt)
        return list(rows)

    async def user_current_rating(self, user_id: uuid.UUID) -> int:
        user = await self.db.get(User, user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        return user.rating

    def _k_factor(self, rated_games_count: int) -> int:
        if rated_games_count < self.settings.provisional_games_count:
            return self.settings.elo_k_provisional
        return self.settings.elo_k_regular

    @staticmethod
    def _expected(rating_a: int, rating_b: int) -> float:
        return 1 / (1 + math.pow(10, (rating_b - rating_a) / 400))

    @staticmethod
    def _score_from_result(result: GameResult) -> tuple[float, float]:
        if result == GameResult.WHITE_WIN:
            return 1.0, 0.0
        if result == GameResult.BLACK_WIN:
            return 0.0, 1.0
        if result == GameResult.DRAW:
            return 0.5, 0.5
        return 0.0, 0.0
