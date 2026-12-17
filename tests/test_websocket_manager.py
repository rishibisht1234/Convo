
from unittest.mock import AsyncMock

import pytest

from app.websocket.manager import ConnectionManager


@pytest.fixture
def manager():
    return ConnectionManager()


@pytest.fixture
def websocket():
    ws = AsyncMock()
    return ws


@pytest.mark.asyncio
async def test_connect_accepts_and_stores_websocket(manager, websocket):
    await manager.connect("chat-1", "user-1", websocket)

    websocket.accept.assert_awaited_once()

    assert websocket in manager.active_connections["chat-1"]["user-1"]


@pytest.mark.asyncio
async def test_multiple_connections_for_same_user(manager):
    ws1 = AsyncMock()
    ws2 = AsyncMock()

    await manager.connect("chat-1", "user-1", ws1)
    await manager.connect("chat-1", "user-1", ws2)

    connections = manager.active_connections["chat-1"]["user-1"]

    assert len(connections) == 2
    assert ws1 in connections
    assert ws2 in connections


@pytest.mark.asyncio
async def test_broadcast_sends_to_all_except_sender(manager):
    sender_ws = AsyncMock()
    receiver_ws = AsyncMock()

    await manager.connect("chat-1", "user-1", sender_ws)
    await manager.connect("chat-1", "user-2", receiver_ws)

    message = {"event": "new_message", "content": "Hello"}

    await manager.broadcast(
        chat_id="chat-1",
        message=message,
        exclude_user_id="user-1",
    )

    sender_ws.send_json.assert_not_awaited()
    receiver_ws.send_json.assert_awaited_once_with(message)


@pytest.mark.asyncio
async def test_broadcast_sends_to_multiple_devices(manager):
    ws1 = AsyncMock()
    ws2 = AsyncMock()
    ws3 = AsyncMock()

    await manager.connect("chat-1", "user-1", ws1)
    await manager.connect("chat-1", "user-1", ws2)
    await manager.connect("chat-1", "user-2", ws3)

    message = {"event": "typing_start"}

    await manager.broadcast("chat-1", message)

    ws1.send_json.assert_awaited_once_with(message)
    ws2.send_json.assert_awaited_once_with(message)
    ws3.send_json.assert_awaited_once_with(message)


@pytest.mark.asyncio
async def test_send_personal_message(manager):
    ws1 = AsyncMock()
    ws2 = AsyncMock()

    await manager.connect("chat-1", "user-1", ws1)
    await manager.connect("chat-1", "user-2", ws2)

    message = {"event": "message_status", "status": "read"}

    await manager.send_personal_message(
        "chat-1",
        "user-1",
        message,
    )

    ws1.send_json.assert_awaited_once_with(message)
    ws2.send_json.assert_not_awaited()


@pytest.mark.asyncio
async def test_disconnect_removes_connection(manager):
    ws1 = AsyncMock()
    ws2 = AsyncMock()

    await manager.connect("chat-1", "user-1", ws1)
    await manager.connect("chat-1", "user-1", ws2)

    manager.disconnect("chat-1", "user-1", ws1)

    connections = manager.active_connections["chat-1"]["user-1"]

    assert ws1 not in connections
    assert ws2 in connections


@pytest.mark.asyncio
async def test_disconnect_removes_empty_user_and_chat(manager):
    ws = AsyncMock()

    await manager.connect("chat-1", "user-1", ws)

    manager.disconnect("chat-1", "user-1", ws)

    assert "chat-1" not in manager.active_connections


@pytest.mark.asyncio
async def test_broadcast_removes_failed_connection(manager):
    failed_ws = AsyncMock()
    working_ws = AsyncMock()

    failed_ws.send_json.side_effect = RuntimeError("Connection closed")

    await manager.connect("chat-1", "user-1", failed_ws)
    await manager.connect("chat-1", "user-2", working_ws)

    message = {"event": "new_message"}

    await manager.broadcast("chat-1", message)

    assert "user-1" not in manager.active_connections["chat-1"]
    working_ws.send_json.assert_awaited_once_with(message)
