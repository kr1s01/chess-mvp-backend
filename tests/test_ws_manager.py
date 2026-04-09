import pytest

from app.ws_manager import ConnectionManager


class FakeWebSocket:
    def __init__(self) -> None:
        self.messages = []

    async def accept(self) -> None:
        return None

    async def send_json(self, payload: dict) -> None:
        self.messages.append(payload)


@pytest.mark.asyncio
async def test_subscribe_and_broadcast() -> None:
    manager = ConnectionManager()
    socket = FakeWebSocket()

    import uuid

    game_id = uuid.uuid4()
    user_id = uuid.uuid4()

    await manager.connect(socket, user_id)
    await manager.subscribe(socket, game_id)
    await manager.broadcast_game(game_id, {"event": "test", "data": {"ok": True}})

    assert socket.messages[-1]["event"] == "test"


@pytest.mark.asyncio
async def test_disconnect_cleans_subscriptions() -> None:
    manager = ConnectionManager()
    socket = FakeWebSocket()

    import uuid

    game_id = uuid.uuid4()
    user_id = uuid.uuid4()

    await manager.connect(socket, user_id)
    await manager.subscribe(socket, game_id)
    await manager.disconnect(socket)

    await manager.broadcast_game(game_id, {"event": "noop", "data": {}})
    assert socket.messages == []