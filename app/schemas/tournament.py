from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.db.models.tournament import TournamentStatus


class TournamentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    time_initial_ms: int = Field(default=300000, ge=0)
    time_increment_ms: int = Field(default=0, ge=0)


class TournamentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    status: TournamentStatus
    created_by_user_id: uuid.UUID
    time_initial_ms: int
    time_increment_ms: int
    starts_at: datetime | None
    ends_at: datetime | None
    created_at: datetime