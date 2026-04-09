from __future__ import annotations

from app.games.schemas import WSMessageIn


def test_ws_message_defaults_data_to_empty_dict():
    msg = WSMessageIn.model_validate({"event": "ping"})

    assert msg.event == "ping"
    assert msg.data == {}