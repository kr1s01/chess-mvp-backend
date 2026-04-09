from __future__ import annotations

import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.tournament import Tournament, TournamentParticipant
from app.db.models.user import User
from app.schemas.tournament import TournamentCreate


class TournamentsService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create_tournament(self, creator: User, payload: TournamentCreate) -> Tournament:
        tournament = Tournament(
            name=payload.name,
            description=payload.description,
            created_by_user_id=creator.id,
            time_initial_ms=payload.time_initial_ms,
            time_increment_ms=payload.time_increment_ms,
        )
        self.db.add(tournament)
        await self.db.flush()

        self.db.add(TournamentParticipant(tournament_id=tournament.id, user_id=creator.id))
        await self.db.commit()
        await self.db.refresh(tournament)
        return tournament

    async def list_tournaments(self, limit: int = 50, offset: int = 0) -> list[Tournament]:
        stmt = (
            select(Tournament)
            .order_by(Tournament.created_at.desc())
            .limit(max(1, min(limit, 100)))
            .offset(max(0, offset))
        )
        rows = await self.db.scalars(stmt)
        return list(rows)

    async def join_tournament(self, tournament_id: uuid.UUID, user: User) -> TournamentParticipant:
        tournament = await self.db.get(Tournament, tournament_id)
        if not tournament:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tournament not found")

        existing = await self.db.scalar(
            select(TournamentParticipant).where(
                TournamentParticipant.tournament_id == tournament_id,
                TournamentParticipant.user_id == user.id,
            )
        )
        if existing:
            return existing

        participant = TournamentParticipant(tournament_id=tournament_id, user_id=user.id)
        self.db.add(participant)
        try:
            await self.db.commit()
            await self.db.refresh(participant)
            return participant
        except IntegrityError:
            await self.db.rollback()
            existing_after_race = await self.db.scalar(
                select(TournamentParticipant).where(
                    TournamentParticipant.tournament_id == tournament_id,
                    TournamentParticipant.user_id == user.id,
                )
            )
            if existing_after_race:
                return existing_after_race
            raise

    async def list_participants(self, tournament_id: uuid.UUID) -> list[TournamentParticipant]:
        tournament = await self.db.get(Tournament, tournament_id)
        if not tournament:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tournament not found")

        rows = await self.db.scalars(
            select(TournamentParticipant)
            .where(TournamentParticipant.tournament_id == tournament_id)
            .order_by(TournamentParticipant.joined_at.asc())
        )
        return list(rows)
