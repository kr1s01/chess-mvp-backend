from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.db.models.game import GameResult, GameStatus, GameTermination


class GameCreateRequest(BaseModel):
    color_preference: Literal["white", "black", "random"] = "random"
    rated: bool = True
    time_initial_ms: int = Field(default=300000, ge=1000)
    time_increment_ms: int = Field(default=0, ge=0)


class GameJoinRequest(BaseModel):
    pass


class MoveCreateRequest(BaseModel):
    uci: str = Field(min_length=4, max_length=8)
    client_move_id: str | None = Field(default=None, max_length=64)


class DrawReplyRequest(BaseModel):
    accept: bool


class GameRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_by_user_id: uuid.UUID
    white_user_id: uuid.UUID | None
    black_user_id: uuid.UUID | None
    winner_user_id: uuid.UUID | None
    status: GameStatus
    result: GameResult
    termination: GameTermination | None
    current_fen: str
    rated: bool
    time_initial_ms: int
    time_increment_ms: int
    white_time_ms: int
    black_time_ms: int
    started_at: datetime | None
    ended_at: datetime | None
    created_at: datetime


class MoveRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    game_id: uuid.UUID
    by_user_id: uuid.UUID
    ply: int
    uci: str
    san: str
    fen_after: str
    spent_ms: int
    created_at: datetime


class GameSnapshot(BaseModel):
    game_id: uuid.UUID
    status: GameStatus
    fen: str
    white_user_id: uuid.UUID | None
    black_user_id: uuid.UUID | None
    white_time_ms: int
    black_time_ms: int
    turn: Literal["white", "black"]
    seq: int


class WSMessageIn(BaseModel):
    event: str
    request_id: str | None = None
    data: dict = Field(default_factory=dict)


class WSMessageOut(BaseModel):
    event: str
    request_id: str | None = None
    data: dict