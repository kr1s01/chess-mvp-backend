from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.tournament import TournamentCreate, TournamentRead
from app.tournaments.service import TournamentsService


class TournamentParticipantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tournament_id: uuid.UUID
    user_id: uuid.UUID


router = APIRouter(prefix="/tournaments", tags=["tournaments"])


@router.post("", response_model=TournamentRead)
async def create_tournament(
    payload: TournamentCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TournamentRead:
    tournament = await TournamentsService(db).create_tournament(current_user, payload)
    return TournamentRead.model_validate(tournament)


@router.get("", response_model=list[TournamentRead])
async def list_tournaments(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[TournamentRead]:
    tournaments = await TournamentsService(db).list_tournaments(limit=limit, offset=offset)
    return [TournamentRead.model_validate(tournament) for tournament in tournaments]


@router.post("/{tournament_id}/join", response_model=TournamentParticipantRead)
async def join_tournament(
    tournament_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TournamentParticipantRead:
    participant = await TournamentsService(db).join_tournament(tournament_id, current_user)
    return TournamentParticipantRead.model_validate(participant)


@router.get("/{tournament_id}/participants", response_model=list[TournamentParticipantRead])
async def list_tournament_participants(
    tournament_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> list[TournamentParticipantRead]:
    participants = await TournamentsService(db).list_participants(tournament_id)
    return [TournamentParticipantRead.model_validate(participant) for participant in participants]