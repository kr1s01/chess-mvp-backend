from __future__ import annotations

import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.club import Club, ClubMember, ClubRole
from app.db.models.user import User
from app.schemas.club import ClubCreate


class ClubsService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create_club(self, creator: User, payload: ClubCreate) -> Club:
        club = Club(name=payload.name, description=payload.description, created_by_user_id=creator.id)
        self.db.add(club)

        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Club name already exists") from exc

        self.db.add(ClubMember(club_id=club.id, user_id=creator.id, role=ClubRole.OWNER))
        await self.db.commit()
        await self.db.refresh(club)
        return club

    async def list_clubs(self, limit: int = 50, offset: int = 0) -> list[Club]:
        stmt = select(Club).order_by(Club.created_at.desc()).limit(max(1, min(limit, 100))).offset(max(0, offset))
        rows = await self.db.scalars(stmt)
        return list(rows)

    async def join_club(self, club_id: uuid.UUID, user: User) -> ClubMember:
        club = await self.db.get(Club, club_id)
        if not club:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Club not found")

        existing = await self.db.scalar(
            select(ClubMember).where(ClubMember.club_id == club_id, ClubMember.user_id == user.id)
        )
        if existing:
            return existing

        member = ClubMember(club_id=club_id, user_id=user.id, role=ClubRole.MEMBER)
        self.db.add(member)
        try:
            await self.db.commit()
            await self.db.refresh(member)
            return member
        except IntegrityError:
            await self.db.rollback()
            existing_after_race = await self.db.scalar(
                select(ClubMember).where(ClubMember.club_id == club_id, ClubMember.user_id == user.id)
            )
            if existing_after_race:
                return existing_after_race
            raise

    async def list_members(self, club_id: uuid.UUID) -> list[ClubMember]:
        club = await self.db.get(Club, club_id)
        if not club:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Club not found")

        rows = await self.db.scalars(
            select(ClubMember).where(ClubMember.club_id == club_id).order_by(ClubMember.joined_at.asc())
        )
        return list(rows)
