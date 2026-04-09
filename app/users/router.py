from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.user import UserLeaderboardEntry, UserRead
from app.users.service import UsersService

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/leaderboard/top", response_model=list[UserLeaderboardEntry])
async def leaderboard(
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> list[UserLeaderboardEntry]:
    users = await UsersService(db).leaderboard(limit=limit)
    return [UserLeaderboardEntry.model_validate(user) for user in users]


@router.get("/{user_id}", response_model=UserRead)
async def get_user(user_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> UserRead:
    user = await UsersService(db).get_by_id(user_id)
    return UserRead.model_validate(user)
