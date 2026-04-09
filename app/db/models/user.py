from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.db.models.club import Club, ClubMember
    from app.db.models.game import Game, Move
    from app.db.models.rating import RatingHistory
    from app.db.models.tournament import Tournament, TournamentParticipant


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "users"

    username: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    rating: Mapped[int] = mapped_column(Integer, default=1200, nullable=False)
    rated_games_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    refresh_tokens: Mapped[list[RefreshToken]] = relationship(back_populates="user", cascade="all, delete-orphan")

    games_as_white: Mapped[list[Game]] = relationship(
        back_populates="white_player",
        foreign_keys="Game.white_user_id",
    )
    games_as_black: Mapped[list[Game]] = relationship(
        back_populates="black_player",
        foreign_keys="Game.black_user_id",
    )
    moves: Mapped[list[Move]] = relationship(back_populates="user")

    rating_history: Mapped[list[RatingHistory]] = relationship(back_populates="user")

    clubs_created: Mapped[list[Club]] = relationship(back_populates="created_by")
    club_memberships: Mapped[list[ClubMember]] = relationship(back_populates="user")

    tournaments_created: Mapped[list[Tournament]] = relationship(back_populates="created_by")
    tournament_entries: Mapped[list[TournamentParticipant]] = relationship(back_populates="user")


class RefreshToken(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "refresh_tokens"
    __table_args__ = (UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user: Mapped[User] = relationship(back_populates="refresh_tokens")
