from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.clubs.service import ClubsService
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.club import ClubCreate, ClubMemberRead, ClubRead

router = APIRouter(prefix="/clubs", tags=["clubs"])


@router.post("", response_model=ClubRead)
async def create_club(
    payload: ClubCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ClubRead:
    club = await ClubsService(db).create_club(current_user, payload)
    return ClubRead.model_validate(club)


@router.get("", response_model=list[ClubRead])
async def list_clubs(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[ClubRead]:
    clubs = await ClubsService(db).list_clubs(limit=limit, offset=offset)
    return [ClubRead.model_validate(club) for club in clubs]


@router.post("/{club_id}/join", response_model=ClubMemberRead)
async def join_club(
    club_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ClubMemberRead:
    member = await ClubsService(db).join_club(club_id, current_user)
    return ClubMemberRead.model_validate(member)


@router.get("/{club_id}/members", response_model=list[ClubMemberRead])
async def list_members(
    club_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> list[ClubMemberRead]:
    members = await ClubsService(db).list_members(club_id)
    return [ClubMemberRead.model_validate(member) for member in members]