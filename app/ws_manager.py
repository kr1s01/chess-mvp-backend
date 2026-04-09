from __future__ import annotations

import asyncio
import uuid
from collections import defaultdict

from fastapi import WebSocket


class ConnectionManager:
    """In-process WebSocket connection manager for MVP (single app instance)."""

    def __init__(self) -> None:
        self._game_connections: dict[uuid.UUID, set[WebSocket]] = defaultdict(set)
        self._socket_games: dict[WebSocket, set[uuid.UUID]] = defaultdict(set)
        self._socket_user: dict[WebSocket, uuid.UUID] = {}
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, user_id: uuid.UUID) -> None:
        await websocket.accept()
        async with self._lock:
            self._socket_user[websocket] = user_id

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            games = list(self._socket_games.get(websocket, set()))
            for game_id in games:
                self._game_connections[game_id].discard(websocket)
                if not self._game_connections[game_id]:
                    self._game_connections.pop(game_id, None)
            self._socket_games.pop(websocket, None)
            self._socket_user.pop(websocket, None)

    async def subscribe(self, websocket: WebSocket, game_id: uuid.UUID) -> None:
        async with self._lock:
            self._game_connections[game_id].add(websocket)
            self._socket_games[websocket].add(game_id)

    async def unsubscribe(self, websocket: WebSocket, game_id: uuid.UUID) -> None:
        async with self._lock:
            self._game_connections[game_id].discard(websocket)
            if not self._game_connections[game_id]:
                self._game_connections.pop(game_id, None)
            self._socket_games[websocket].discard(game_id)

    async def send_json(self, websocket: WebSocket, payload: dict) -> None:
        await websocket.send_json(payload)

    async def broadcast_game(self, game_id: uuid.UUID, payload: dict) -> None:
        async with self._lock:
            targets = list(self._game_connections.get(game_id, set()))

        stale_sockets: list[WebSocket] = []
        for socket in targets:
            try:
                await socket.send_json(payload)
            except Exception:
                stale_sockets.append(socket)

        for socket in stale_sockets:
            await self.disconnect(socket)


ws_manager = ConnectionManager()