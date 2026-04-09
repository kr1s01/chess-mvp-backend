from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.core.database import AsyncSessionFactory
from app.core.security import SecurityError, decode_token
from app.db.models.user import User
from app.games.schemas import MoveCreateRequest, WSMessageIn
from app.games.service import GamesService
from app.ws_manager import ws_manager

router = APIRouter(tags=["games-ws"])


@router.websocket("/ws/games/{game_id}")
async def games_websocket(websocket: WebSocket, game_id: uuid.UUID) -> None:
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4401, reason="Missing token")
        return

    try:
        payload = decode_token(token, expected_type="access")
        user_id = uuid.UUID(payload["sub"])
    except (SecurityError, ValueError):
        await websocket.close(code=4401, reason="Invalid token")
        return

    await ws_manager.connect(websocket, user_id)
    await ws_manager.subscribe(websocket, game_id)

    try:
        async with AsyncSessionFactory() as db:
            service = GamesService(db)
            try:
                await service.ensure_participant(game_id, user_id)
                snapshot = await service.game_snapshot(game_id)
            except HTTPException as exc:
                await websocket.close(code=4403, reason=str(exc.detail))
                return

        await ws_manager.send_json(
            websocket,
            {
                "event": "auth.ok",
                "data": {"user_id": str(user_id), "game_id": str(game_id)},
            },
        )
        await ws_manager.send_json(websocket, {"event": "game.snapshot", "data": snapshot})

        while True:
            try:
                message = WSMessageIn.model_validate(await websocket.receive_json())
            except ValidationError:
                await ws_manager.send_json(
                    websocket,
                    {
                        "event": "error",
                        "data": {"code": "INVALID_PAYLOAD", "message": "Malformed websocket payload"},
                    },
                )
                continue
            event = message.event
            data = message.data

            if event == "ping":
                await ws_manager.send_json(websocket, {"event": "pong", "data": {"nonce": data.get("nonce")}})
                continue

            if event == "game.subscribe":
                await ws_manager.subscribe(websocket, game_id)
                async with AsyncSessionFactory() as db:
                    snapshot = await GamesService(db).game_snapshot(game_id)
                await ws_manager.send_json(websocket, {"event": "game.snapshot", "data": snapshot})
                continue

            if event == "game.unsubscribe":
                await ws_manager.unsubscribe(websocket, game_id)
                await ws_manager.send_json(websocket, {"event": "unsubscribed", "data": {"game_id": str(game_id)}})
                continue

            async with AsyncSessionFactory() as db:
                service = GamesService(db)
                user = await db.get(User, user_id)
                if not user:
                    await ws_manager.send_json(
                        websocket,
                        {
                            "event": "error",
                            "request_id": message.request_id,
                            "data": {"code": "UNAUTHORIZED", "message": "User not found"},
                        },
                    )
                    continue

                try:
                    if event == "move.make":
                        payload_obj = MoveCreateRequest(
                            uci=str(data.get("uci", "")),
                            client_move_id=data.get("client_move_id"),
                        )
                        await service.make_move(game_id, user, payload_obj)
                    elif event == "game.resign":
                        await service.resign(game_id, user)
                    elif event == "draw.offer":
                        await service.offer_draw(game_id, user)
                    elif event == "draw.reply":
                        accept = bool(data.get("accept", False))
                        await service.reply_draw(game_id, user, accept)
                    else:
                        await ws_manager.send_json(
                            websocket,
                            {
                                "event": "error",
                                "request_id": message.request_id,
                                "data": {"code": "UNKNOWN_EVENT", "message": f"Unknown event: {event}"},
                            },
                        )
                except HTTPException as exc:
                    await ws_manager.send_json(
                        websocket,
                        {
                            "event": "error",
                            "request_id": message.request_id,
                            "data": {"code": "REQUEST_REJECTED", "message": str(exc.detail)},
                        },
                    )
                except Exception:
                    await ws_manager.send_json(
                        websocket,
                        {
                            "event": "error",
                            "request_id": message.request_id,
                            "data": {"code": "INTERNAL_ERROR", "message": "Unexpected server error"},
                        },
                    )

    except WebSocketDisconnect:
        pass
    finally:
        await ws_manager.disconnect(websocket)
