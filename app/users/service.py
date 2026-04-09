from __future__ import annotations

import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.user import User


class UsersService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(self, user_id: uuid.UUID) -> User:
        user = await self.db.get(User, user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        return user

    async def leaderboard(self, limit: int = 20) -> list[User]:
        limit = max(1, min(limit, 100))
        stmt = select(User).order_by(desc(User.rating), desc(User.rated_games_count), User.username).limit(limit)
        result = await self.db.scalars(stmt)
        return list(result)