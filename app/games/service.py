from __future__ import annotations

import asyncio
import random
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

import chess
from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionFactory
from app.db.models.game import Game, GameEvent, GameResult, GameStatus, GameTermination, Move
from app.db.models.user import User
from app.games.chess_engine import ChessEngine, IllegalMoveError
from app.games.schemas import GameCreateRequest, MoveCreateRequest
from app.ws_manager import ConnectionManager, ws_manager


@dataclass(slots=True)
class ActiveGameState:
    game_id: uuid.UUID
    board: chess.Board
    white_user_id: uuid.UUID | None
    black_user_id: uuid.UUID | None
    white_time_ms: int
    black_time_ms: int
    increment_ms: int
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    turn_started_monotonic: float = field(default_factory=time.monotonic)
    draw_offer_by_user_id: uuid.UUID | None = None
    seq: int = 0
    timer_task: asyncio.Task | None = None


@dataclass(slots=True)
class MoveExecutionResult:
    game: Game
    move: Move


class GamesService:
    _active_games: dict[uuid.UUID, ActiveGameState] = {}
    _store_lock = asyncio.Lock()

    def __init__(self, db: AsyncSession, manager: ConnectionManager | None = None) -> None:
        self.db = db
        self.manager = manager or ws_manager
        self.engine = ChessEngine()

    async def create_game(self, user: User, payload: GameCreateRequest) -> Game:
        white_user_id: uuid.UUID | None = None
        black_user_id: uuid.UUID | None = None

        if payload.color_preference == "white":
            white_user_id = user.id
        elif payload.color_preference == "black":
            black_user_id = user.id
        else:
            if random.choice([True, False]):
                white_user_id = user.id
            else:
                black_user_id = user.id

        game = Game(
            created_by_user_id=user.id,
            white_user_id=white_user_id,
            black_user_id=black_user_id,
            rated=payload.rated,
            status=GameStatus.WAITING,
            time_initial_ms=payload.time_initial_ms,
            time_increment_ms=payload.time_increment_ms,
            white_time_ms=payload.time_initial_ms,
            black_time_ms=payload.time_initial_ms,
            current_fen=chess.STARTING_FEN,
        )
        self.db.add(game)
        await self.db.flush()

        self.db.add(
            GameEvent(
                game_id=game.id,
                seq=1,
                event_type="game.created",
                payload={"created_by_user_id": str(user.id)},
            )
        )
        await self.db.commit()
        await self.db.refresh(game)

        await self._sync_state_from_game(game)
        return game

    async def list_games(
        self,
        status_filter: GameStatus | None = None,
        user_id: uuid.UUID | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Game]:
        limit = max(1, min(limit, 100))
        stmt = select(Game).order_by(Game.created_at.desc()).limit(limit).offset(max(0, offset))
        if status_filter:
            stmt = stmt.where(Game.status == status_filter)
        if user_id:
            stmt = stmt.where(or_(Game.white_user_id == user_id, Game.black_user_id == user_id))

        rows = await self.db.scalars(stmt)
        return list(rows)

    async def get_game(self, game_id: uuid.UUID) -> Game:
        game = await self.db.get(Game, game_id)
        if not game:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Game not found")
        return game

    async def list_moves(self, game_id: uuid.UUID, limit: int = 200) -> list[Move]:
        await self.get_game(game_id)
        stmt = select(Move).where(Move.game_id == game_id).order_by(Move.ply.asc()).limit(max(1, min(limit, 400)))
        rows = await self.db.scalars(stmt)
        return list(rows)

    async def join_game(self, game_id: uuid.UUID, user: User) -> Game:
        now = datetime.now(UTC)
        async with self.db.begin():
            game = await self.db.scalar(select(Game).where(Game.id == game_id).with_for_update())
            if not game:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Game not found")

            if game.status != GameStatus.WAITING:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Game is not joinable")

            if user.id in {game.white_user_id, game.black_user_id}:
                return game

            if game.white_user_id is None:
                game.white_user_id = user.id
            elif game.black_user_id is None:
                game.black_user_id = user.id
            else:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Game already has two players")

            if game.white_user_id and game.black_user_id:
                game.status = GameStatus.ACTIVE
                game.started_at = now
                game.last_move_at = now
                game.version += 1
                seq = await self._next_event_seq_locked(game.id)
                self.db.add(
                    GameEvent(
                        game_id=game.id,
                        seq=seq,
                        event_type="game.started",
                        payload={
                            "white_user_id": str(game.white_user_id),
                            "black_user_id": str(game.black_user_id),
                        },
                    )
                )

        await self.db.refresh(game)
        state = await self._sync_state_from_game(game)

        if game.status == GameStatus.ACTIVE and state:
            await self._restart_timer(state)
            await self._broadcast_snapshot(game.id)
        return game

    async def ensure_participant(self, game_id: uuid.UUID, user_id: uuid.UUID) -> Game:
        game = await self.get_game(game_id)
        if user_id not in {game.white_user_id, game.black_user_id}:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User is not a participant")
        return game

    async def make_move(self, game_id: uuid.UUID, user: User, payload: MoveCreateRequest) -> MoveExecutionResult:
        state = await self._ensure_active_state(game_id)

        async with state.lock:
            game = await self.db.scalar(select(Game).where(Game.id == game_id).with_for_update())
            if not game:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Game not found")
            if game.status != GameStatus.ACTIVE:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Game is not active")

            if user.id not in {game.white_user_id, game.black_user_id}:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User is not a participant")

            is_white_turn = state.board.turn == chess.WHITE
            turn_user_id = game.white_user_id if is_white_turn else game.black_user_id
            if turn_user_id != user.id:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Not your turn")

            spent_ms, timed_out = self._consume_clock(state, is_white_turn)
            if timed_out:
                await self._finish_timeout_locked(game, state, timed_out_user_id=user.id)
                await self.db.commit()
                await self._remove_state(game.id)
                await self._apply_rating_if_needed(game.id)
                await self._broadcast_game_ended(game)
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Clock has expired")

            try:
                engine_result = self.engine.apply_uci_move(state.board, payload.uci)
            except IllegalMoveError as exc:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

            if is_white_turn:
                state.white_time_ms += state.increment_ms
            else:
                state.black_time_ms += state.increment_ms

            now = datetime.now(UTC)
            state.turn_started_monotonic = time.monotonic()

            move = Move(
                game_id=game.id,
                by_user_id=user.id,
                ply=engine_result.ply,
                uci=engine_result.uci,
                san=engine_result.san,
                fen_after=engine_result.fen,
                spent_ms=spent_ms,
            )
            self.db.add(move)

            game.current_fen = engine_result.fen
            game.white_time_ms = state.white_time_ms
            game.black_time_ms = state.black_time_ms
            game.last_move_at = now
            game.version += 1

            seq = await self._next_event_seq_locked(game.id)
            state.seq = seq
            self.db.add(
                GameEvent(
                    game_id=game.id,
                    seq=seq,
                    event_type="move.accepted",
                    payload={
                        "ply": move.ply,
                        "uci": move.uci,
                        "san": move.san,
                        "fen": move.fen_after,
                        "by_user_id": str(user.id),
                        "white_time_ms": state.white_time_ms,
                        "black_time_ms": state.black_time_ms,
                    },
                )
            )

            if engine_result.game_over:
                game.status = GameStatus.FINISHED
                game.result = engine_result.result
                game.termination = engine_result.termination
                game.ended_at = now
                game.winner_user_id = self._winner_id_from_result(game, engine_result.result)

                seq += 1
                state.seq = seq
                self.db.add(
                    GameEvent(
                        game_id=game.id,
                        seq=seq,
                        event_type="game.ended",
                        payload={
                            "result": game.result.value,
                            "termination": game.termination.value if game.termination else None,
                            "winner_user_id": str(game.winner_user_id) if game.winner_user_id else None,
                        },
                    )
                )

            await self.db.commit()
            await self.db.refresh(game)
            await self.db.refresh(move)

            if game.status == GameStatus.FINISHED:
                await self._cancel_timer(state)
                await self._remove_state(game.id)
                await self._apply_rating_if_needed(game.id)
                await self._broadcast_move(game.id, move, state)
                await self._broadcast_game_ended(game)
            else:
                await self._restart_timer(state)
                await self._broadcast_move(game.id, move, state)

            return MoveExecutionResult(game=game, move=move)

    async def resign(self, game_id: uuid.UUID, user: User) -> Game:
        state = await self._ensure_active_state(game_id)
        async with state.lock:
            game = await self.db.scalar(select(Game).where(Game.id == game_id).with_for_update())
            if not game:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Game not found")
            if game.status != GameStatus.ACTIVE:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Game is not active")
            if user.id not in {game.white_user_id, game.black_user_id}:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User is not a participant")

            winner_id = game.black_user_id if user.id == game.white_user_id else game.white_user_id
            game.status = GameStatus.FINISHED
            game.result = GameResult.BLACK_WIN if winner_id == game.black_user_id else GameResult.WHITE_WIN
            game.termination = GameTermination.RESIGNATION
            game.winner_user_id = winner_id
            game.ended_at = datetime.now(UTC)

            seq = await self._next_event_seq_locked(game.id)
            self.db.add(
                GameEvent(
                    game_id=game.id,
                    seq=seq,
                    event_type="game.ended",
                    payload={
                        "result": game.result.value,
                        "termination": game.termination.value,
                        "winner_user_id": str(game.winner_user_id),
                    },
                )
            )
            await self.db.commit()
            await self.db.refresh(game)

        await self._cancel_timer(state)
        await self._remove_state(game.id)
        await self._apply_rating_if_needed(game.id)
        await self._broadcast_game_ended(game)
        return game

    async def offer_draw(self, game_id: uuid.UUID, user: User) -> None:
        state = await self._ensure_active_state(game_id)
        async with state.lock:
            game = await self.db.scalar(select(Game).where(Game.id == game_id).with_for_update())
            if not game or game.status != GameStatus.ACTIVE:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Game is not active")
            if user.id not in {game.white_user_id, game.black_user_id}:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User is not a participant")
            if state.draw_offer_by_user_id and state.draw_offer_by_user_id != user.id:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Draw offer already pending")

            state.draw_offer_by_user_id = user.id
            seq = await self._next_event_seq_locked(game.id)
            self.db.add(
                GameEvent(
                    game_id=game.id,
                    seq=seq,
                    event_type="draw.offered",
                    payload={"by_user_id": str(user.id)},
                )
            )
            await self.db.commit()

        await self.manager.broadcast_game(
            game_id,
            {
                "event": "draw.offered",
                "data": {
                    "game_id": str(game_id),
                    "by_user_id": str(user.id),
                },
            },
        )

    async def reply_draw(self, game_id: uuid.UUID, user: User, accept: bool) -> Game | None:
        state = await self._ensure_active_state(game_id)
        async with state.lock:
            game = await self.db.scalar(select(Game).where(Game.id == game_id).with_for_update())
            if not game or game.status != GameStatus.ACTIVE:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Game is not active")
            if user.id not in {game.white_user_id, game.black_user_id}:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User is not a participant")

            if not state.draw_offer_by_user_id:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No draw offer to respond")
            if state.draw_offer_by_user_id == user.id:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot accept your own draw offer")

            if accept:
                game.status = GameStatus.FINISHED
                game.result = GameResult.DRAW
                game.termination = GameTermination.DRAW_AGREEMENT
                game.winner_user_id = None
                game.ended_at = datetime.now(UTC)

                seq = await self._next_event_seq_locked(game.id)
                self.db.add(
                    GameEvent(
                        game_id=game.id,
                        seq=seq,
                        event_type="game.ended",
                        payload={
                            "result": game.result.value,
                            "termination": game.termination.value,
                            "winner_user_id": None,
                        },
                    )
                )
                await self.db.commit()
                await self.db.refresh(game)
                state.draw_offer_by_user_id = None
            else:
                state.draw_offer_by_user_id = None
                seq = await self._next_event_seq_locked(game.id)
                self.db.add(
                    GameEvent(
                        game_id=game.id,
                        seq=seq,
                        event_type="draw.declined",
                        payload={"by_user_id": str(user.id)},
                    )
                )
                await self.db.commit()
                game = None

        if accept and game:
            await self._cancel_timer(state)
            await self._remove_state(game_id)
            await self._apply_rating_if_needed(game_id)
            await self._broadcast_game_ended(game)
            return game

        await self.manager.broadcast_game(
            game_id,
            {
                "event": "draw.resolved",
                "data": {
                    "game_id": str(game_id),
                    "accepted": accept,
                    "by_user_id": str(user.id),
                },
            },
        )
        return None

    async def abort(self, game_id: uuid.UUID, user: User) -> Game:
        async with self.db.begin():
            game = await self.db.scalar(select(Game).where(Game.id == game_id).with_for_update())
            if not game:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Game not found")
            if game.status != GameStatus.WAITING:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only waiting game can be aborted")
            if user.id != game.created_by_user_id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only creator can abort the game")

            game.status = GameStatus.ABORTED
            game.termination = GameTermination.ABORT
            game.ended_at = datetime.now(UTC)

            seq = await self._next_event_seq_locked(game.id)
            self.db.add(
                GameEvent(
                    game_id=game.id,
                    seq=seq,
                    event_type="game.aborted",
                    payload={"by_user_id": str(user.id)},
                )
            )

        await self._remove_state(game_id)
        await self.manager.broadcast_game(
            game_id,
            {
                "event": "game.aborted",
                "data": {
                    "game_id": str(game_id),
                    "by_user_id": str(user.id),
                },
            },
        )
        game = await self.get_game(game_id)
        return game

    async def game_snapshot(self, game_id: uuid.UUID) -> dict:
        game = await self.get_game(game_id)
        if game.status in {GameStatus.FINISHED, GameStatus.ABORTED}:
            board = self.engine.create_board(game.current_fen)
            return {
                "game_id": str(game_id),
                "status": game.status.value,
                "fen": game.current_fen,
                "white_user_id": str(game.white_user_id) if game.white_user_id else None,
                "black_user_id": str(game.black_user_id) if game.black_user_id else None,
                "white_time_ms": game.white_time_ms,
                "black_time_ms": game.black_time_ms,
                "turn": "white" if board.turn else "black",
                "seq": await self._current_event_seq(game_id),
            }

        state = await self._ensure_active_state(game_id)
        return {
            "game_id": str(game_id),
            "status": game.status.value,
            "fen": state.board.fen(),
            "white_user_id": str(state.white_user_id) if state.white_user_id else None,
            "black_user_id": str(state.black_user_id) if state.black_user_id else None,
            "white_time_ms": state.white_time_ms,
            "black_time_ms": state.black_time_ms,
            "turn": "white" if state.board.turn else "black",
            "seq": state.seq,
        }

    async def timeout_game(self, game_id: uuid.UUID, expected_turn_white: bool) -> None:
        state = await self._get_state(game_id)
        if not state:
            return

        async with state.lock:
            # The turn guard prevents stale timer tasks from finishing a game after a move happened.
            if state.board.turn != expected_turn_white:
                return

            game = await self.db.scalar(select(Game).where(Game.id == game_id).with_for_update())
            if not game or game.status != GameStatus.ACTIVE:
                return

            timed_out_user_id = game.white_user_id if expected_turn_white else game.black_user_id
            await self._finish_timeout_locked(game, state, timed_out_user_id=timed_out_user_id)
            await self.db.commit()
            await self.db.refresh(game)

        await self._remove_state(game_id)
        await self._apply_rating_if_needed(game_id)
        await self._broadcast_game_ended(game)

    async def _finish_timeout_locked(self, game: Game, state: ActiveGameState, timed_out_user_id: uuid.UUID | None) -> None:
        winner_id = None
        if timed_out_user_id:
            winner_id = game.black_user_id if timed_out_user_id == game.white_user_id else game.white_user_id

        game.status = GameStatus.FINISHED
        game.termination = GameTermination.TIMEOUT
        game.winner_user_id = winner_id
        game.result = GameResult.DRAW
        if winner_id == game.white_user_id:
            game.result = GameResult.WHITE_WIN
        elif winner_id == game.black_user_id:
            game.result = GameResult.BLACK_WIN

        game.ended_at = datetime.now(UTC)

        seq = await self._next_event_seq_locked(game.id)
        state.seq = seq
        self.db.add(
            GameEvent(
                game_id=game.id,
                seq=seq,
                event_type="game.ended",
                payload={
                    "result": game.result.value,
                    "termination": game.termination.value,
                    "winner_user_id": str(game.winner_user_id) if game.winner_user_id else None,
                },
            )
        )

    async def _broadcast_snapshot(self, game_id: uuid.UUID) -> None:
        snapshot = await self.game_snapshot(game_id)
        await self.manager.broadcast_game(game_id, {"event": "game.snapshot", "data": snapshot})

    async def _broadcast_move(self, game_id: uuid.UUID, move: Move, state: ActiveGameState) -> None:
        await self.manager.broadcast_game(
            game_id,
            {
                "event": "move.accepted",
                "data": {
                    "game_id": str(game_id),
                    "ply": move.ply,
                    "uci": move.uci,
                    "san": move.san,
                    "fen": move.fen_after,
                    "by_user_id": str(move.by_user_id),
                    "white_time_ms": state.white_time_ms,
                    "black_time_ms": state.black_time_ms,
                    "turn": "white" if state.board.turn else "black",
                },
            },
        )

    async def _broadcast_game_ended(self, game: Game) -> None:
        await self.manager.broadcast_game(
            game.id,
            {
                "event": "game.ended",
                "data": {
                    "game_id": str(game.id),
                    "result": game.result.value,
                    "termination": game.termination.value if game.termination else None,
                    "winner_user_id": str(game.winner_user_id) if game.winner_user_id else None,
                },
            },
        )

    def _consume_clock(self, state: ActiveGameState, is_white_turn: bool) -> tuple[int, bool]:
        elapsed_ms = int((time.monotonic() - state.turn_started_monotonic) * 1000)
        elapsed_ms = max(0, elapsed_ms)

        if is_white_turn:
            before = state.white_time_ms
            state.white_time_ms = max(0, before - elapsed_ms)
            return min(elapsed_ms, before), state.white_time_ms <= 0

        before = state.black_time_ms
        state.black_time_ms = max(0, before - elapsed_ms)
        return min(elapsed_ms, before), state.black_time_ms <= 0

    async def _ensure_active_state(self, game_id: uuid.UUID) -> ActiveGameState:
        state = await self._get_state(game_id)
        if state:
            return state

        game = await self.get_game(game_id)
        if game.status not in {GameStatus.WAITING, GameStatus.ACTIVE}:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Game is not active in memory")

        state = await self._sync_state_from_game(game)
        if not state:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Could not load game state")
        return state

    async def _sync_state_from_game(self, game: Game) -> ActiveGameState | None:
        if game.status in {GameStatus.FINISHED, GameStatus.ABORTED}:
            await self._remove_state(game.id)
            return None

        had_existing_state = False
        async with self._store_lock:
            existing = self._active_games.get(game.id)
            if existing:
                had_existing_state = True
                existing.board = self.engine.create_board(game.current_fen)
                existing.white_user_id = game.white_user_id
                existing.black_user_id = game.black_user_id
                existing.white_time_ms = game.white_time_ms
                existing.black_time_ms = game.black_time_ms
                existing.increment_ms = game.time_increment_ms
                existing.turn_started_monotonic = time.monotonic()
                state = existing
            else:
                state = ActiveGameState(
                    game_id=game.id,
                    board=self.engine.create_board(game.current_fen),
                    white_user_id=game.white_user_id,
                    black_user_id=game.black_user_id,
                    white_time_ms=game.white_time_ms,
                    black_time_ms=game.black_time_ms,
                    increment_ms=game.time_increment_ms,
                )
                self._active_games[game.id] = state

        state.seq = await self._current_event_seq(game.id)
        if had_existing_state:
            await self._cancel_timer(state)
        if game.status == GameStatus.ACTIVE:
            await self._restart_timer(state)
        else:
            await self._cancel_timer(state)
        return state

    async def _get_state(self, game_id: uuid.UUID) -> ActiveGameState | None:
        async with self._store_lock:
            return self._active_games.get(game_id)

    async def _remove_state(self, game_id: uuid.UUID) -> None:
        async with self._store_lock:
            state = self._active_games.pop(game_id, None)
        if state:
            await self._cancel_timer(state)

    async def _restart_timer(self, state: ActiveGameState) -> None:
        await self._cancel_timer(state)

        remaining_ms = state.white_time_ms if state.board.turn == chess.WHITE else state.black_time_ms
        expected_turn_white = state.board.turn == chess.WHITE
        state.timer_task = asyncio.create_task(self._timer_worker(state.game_id, expected_turn_white, remaining_ms))

    async def _cancel_timer(self, state: ActiveGameState) -> None:
        if state.timer_task and not state.timer_task.done():
            state.timer_task.cancel()
            try:
                await state.timer_task
            except asyncio.CancelledError:
                pass
            finally:
                state.timer_task = None

    async def _timer_worker(self, game_id: uuid.UUID, expected_turn_white: bool, remaining_ms: int) -> None:
        if remaining_ms <= 0:
            sleep_seconds = 0
        else:
            sleep_seconds = remaining_ms / 1000

        try:
            await asyncio.sleep(sleep_seconds)
        except asyncio.CancelledError:
            return

        async with AsyncSessionFactory() as session:
            service = GamesService(session, manager=self.manager)
            await service.timeout_game(game_id=game_id, expected_turn_white=expected_turn_white)

    async def _current_event_seq(self, game_id: uuid.UUID) -> int:
        max_seq = await self.db.scalar(select(func.max(GameEvent.seq)).where(GameEvent.game_id == game_id))
        return int(max_seq or 0)

    async def _next_event_seq_locked(self, game_id: uuid.UUID) -> int:
        max_seq = await self.db.scalar(select(func.max(GameEvent.seq)).where(GameEvent.game_id == game_id))
        return int(max_seq or 0) + 1

    @staticmethod
    def _winner_id_from_result(game: Game, result: GameResult) -> uuid.UUID | None:
        if result == GameResult.WHITE_WIN:
            return game.white_user_id
        if result == GameResult.BLACK_WIN:
            return game.black_user_id
        return None

    async def _apply_rating_if_needed(self, game_id: uuid.UUID) -> None:
        from app.rating.service import RatingService

        async with AsyncSessionFactory() as session:
            await RatingService(session).apply_rating_for_game(game_id)
