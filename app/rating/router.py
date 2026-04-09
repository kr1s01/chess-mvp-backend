from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.db.models.user import User
from app.db.session import get_db
from app.rating.service import RatingService
from app.schemas.rating import RatingHistoryRead

router = APIRouter(prefix="/rating", tags=["rating"])


@router.get("/me", response_model=int)
async def my_rating(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> int:
    return await RatingService(db).user_current_rating(current_user.id)


@router.get("/me/history", response_model=list[RatingHistoryRead])
async def my_rating_history(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[RatingHistoryRead]:
    history = await RatingService(db).user_history(current_user.id, limit=limit)
    return [RatingHistoryRead.model_validate(row) for row in history]