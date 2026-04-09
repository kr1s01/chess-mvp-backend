from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class RatingHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    game_id: uuid.UUID
    before_rating: int
    after_rating: int
    delta: int
    reason: str
    created_at: datetime