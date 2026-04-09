from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.db.models.user import User

STARTING_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


class GameStatus(str, enum.Enum):
    WAITING = "waiting"
    ACTIVE = "active"
    FINISHED = "finished"
    ABORTED = "aborted"


class GameResult(str, enum.Enum):
    WHITE_WIN = "1-0"
    BLACK_WIN = "0-1"
    DRAW = "1/2-1/2"
    ONGOING = "*"


class GameTermination(str, enum.Enum):
    CHECKMATE = "checkmate"
    STALEMATE = "stalemate"
    RESIGNATION = "resignation"
    DRAW_AGREEMENT = "draw_agreement"
    INSUFFICIENT_MATERIAL = "insufficient_material"
    THREEFOLD_REPETITION = "threefold_repetition"
    FIFTY_MOVE_RULE = "fifty_move_rule"
    TIMEOUT = "timeout"
    ABORT = "abort"


class Game(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "games"
    __table_args__ = (
        Index("ix_games_status_created", "status", "created_at"),
        CheckConstraint("time_initial_ms >= 0", name="ck_games_time_initial_non_negative"),
        CheckConstraint("time_increment_ms >= 0", name="ck_games_time_increment_non_negative"),
        CheckConstraint("white_time_ms >= 0", name="ck_games_white_time_non_negative"),
        CheckConstraint("black_time_ms >= 0", name="ck_games_black_time_non_negative"),
    )

    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    white_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)
    black_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)
    winner_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    status: Mapped[GameStatus] = mapped_column(Enum(GameStatus, name="game_status"), default=GameStatus.WAITING, nullable=False)
    result: Mapped[GameResult] = mapped_column(Enum(GameResult, name="game_result"), default=GameResult.ONGOING, nullable=False)
    termination: Mapped[GameTermination | None] = mapped_column(Enum(GameTermination, name="game_termination"), nullable=True)

    current_fen: Mapped[str] = mapped_column(Text, default=STARTING_FEN, nullable=False)
    rated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    rating_applied: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    time_initial_ms: Mapped[int] = mapped_column(Integer, default=300000, nullable=False)
    time_increment_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    white_time_ms: Mapped[int] = mapped_column(Integer, default=300000, nullable=False)
    black_time_ms: Mapped[int] = mapped_column(Integer, default=300000, nullable=False)

    version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_move_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_by: Mapped[User] = relationship(foreign_keys=[created_by_user_id])
    white_player: Mapped[User | None] = relationship(foreign_keys=[white_user_id], back_populates="games_as_white")
    black_player: Mapped[User | None] = relationship(foreign_keys=[black_user_id], back_populates="games_as_black")

    moves: Mapped[list[Move]] = relationship(back_populates="game", cascade="all, delete-orphan")
    events: Mapped[list[GameEvent]] = relationship(back_populates="game", cascade="all, delete-orphan")


class Move(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "moves"
    __table_args__ = (
        UniqueConstraint("game_id", "ply", name="uq_moves_game_ply"),
        Index("ix_moves_game_created", "game_id", "created_at"),
    )

    game_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("games.id", ondelete="CASCADE"), nullable=False)
    by_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    ply: Mapped[int] = mapped_column(Integer, nullable=False)
    uci: Mapped[str] = mapped_column(String(8), nullable=False)
    san: Mapped[str] = mapped_column(String(32), nullable=False)
    fen_after: Mapped[str] = mapped_column(Text, nullable=False)
    spent_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    game: Mapped[Game] = relationship(back_populates="moves")
    user: Mapped[User] = relationship(back_populates="moves")


class GameEvent(Base):
    __tablename__ = "game_events"
    __table_args__ = (
        UniqueConstraint("game_id", "seq", name="uq_game_events_game_seq"),
        Index("ix_game_events_game_seq", "game_id", "seq"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    game_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("games.id", ondelete="CASCADE"), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    game: Mapped[Game] = relationship(back_populates="events")
