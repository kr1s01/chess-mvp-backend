from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.db.models.game import GameStatus
from app.db.models.user import User
from app.db.session import get_db
from app.games.schemas import DrawReplyRequest, GameCreateRequest, GameRead, MoveCreateRequest, MoveRead
from app.games.service import GamesService

router = APIRouter(prefix="/games", tags=["games"])


@router.post("", response_model=GameRead)
async def create_game(
    payload: GameCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GameRead:
    game = await GamesService(db).create_game(current_user, payload)
    return GameRead.model_validate(game)


@router.get("", response_model=list[GameRead])
async def list_games(
    status_filter: GameStatus | None = Query(default=None, alias="status"),
    my: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[GameRead]:
    games = await GamesService(db).list_games(
        status_filter=status_filter,
        user_id=current_user.id if my else None,
        limit=limit,
        offset=offset,
    )
    return [GameRead.model_validate(game) for game in games]


@router.get("/{game_id}", response_model=GameRead)
async def get_game(
    game_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GameRead:
    game = await GamesService(db).ensure_participant(game_id, current_user.id)
    return GameRead.model_validate(game)


@router.post("/{game_id}/join", response_model=GameRead)
async def join_game(
    game_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GameRead:
    game = await GamesService(db).join_game(game_id, current_user)
    return GameRead.model_validate(game)


@router.get("/{game_id}/moves", response_model=list[MoveRead])
async def list_moves(
    game_id: uuid.UUID,
    limit: int = Query(default=200, ge=1, le=400),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MoveRead]:
    service = GamesService(db)
    await service.ensure_participant(game_id, current_user.id)
    moves = await service.list_moves(game_id, limit=limit)
    return [MoveRead.model_validate(move) for move in moves]


@router.post("/{game_id}/moves", response_model=MoveRead)
async def make_move(
    game_id: uuid.UUID,
    payload: MoveCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MoveRead:
    result = await GamesService(db).make_move(game_id, current_user, payload)
    return MoveRead.model_validate(result.move)


@router.post("/{game_id}/resign", response_model=GameRead)
async def resign_game(
    game_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GameRead:
    game = await GamesService(db).resign(game_id, current_user)
    return GameRead.model_validate(game)


@router.post("/{game_id}/draw-offer", status_code=204)
async def offer_draw(
    game_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await GamesService(db).offer_draw(game_id, current_user)


@router.post("/{game_id}/draw-response", response_model=GameRead | None)
async def respond_draw(
    game_id: uuid.UUID,
    payload: DrawReplyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GameRead | None:
    game = await GamesService(db).reply_draw(game_id, current_user, payload.accept)
    if game is None:
        return None
    return GameRead.model_validate(game)


@router.post("/{game_id}/abort", response_model=GameRead)
async def abort_game(
    game_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GameRead:
    game = await GamesService(db).abort(game_id, current_user)
    return GameRead.model_validate(game)