import pytest
from uuid import UUID
from unittest.mock import AsyncMock

from app.models.message import Message
from app.database.connection import SessionLocal, TestingSessionLocal
from app.websocket.routes import broadcaster

from sqlalchemy import select

from app.models.message_receipt import MessageReceipt


def create_user(client, username, email):
    response = client.post(
        "/auth/register",
        json={
            "username": username,
            "email": email,
            "password": "testpassword123",
        },
    )
    assert response.status_code == 201

    response = client.post(
        "/auth/login",
        json={
            "email": email,
            "password": "testpassword123",
        },
    )
    print("LOGIN STATUS:", response.status_code)
    print("LOGIN RESPONSE:", response.json(    ))
    assert response.status_code == 200

    return response.json()["access_token"]


def create_private_chat(client, token, participant_id):
    response = client.post(
        "/chats",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "participant_ids": [participant_id],
            "is_group": False,
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_websocket_invalid_event(websocket_client):
    client = websocket_client

    token1 = create_user(
        client, "wsuser2343233331", "wsus43er1@example.com"
    )
    token2 = create_user(
        client, "wsuse43343434r2", "wsu43ser2@example.com"
    )

    # Get the second user's ID
    response = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token2}"},
    )
    user2_id = response.json()["id"]

    chat_id = create_private_chat(client, token1, user2_id)

    with client.websocket_connect(
        f"/ws/{chat_id}?token={token1}"
    ) as websocket:
        websocket.send_json({"event": "invalid_event"})

        response = websocket.receive_json()

        assert response == {
            "event": "error",
            "detail": "Invalid event format",
        }


def test_websocket_send_message(websocket_client, monkeypatch):
    client = websocket_client

    token1 = create_user(
        client, "wsuser328734823748", "wsuser3wr343@example.com"
    )
    token2 = create_user(
        client, "wsuse3243323r4", "wsuse3234r4@example.com"
    )

    response = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token2}"},
    )
    user2_id = response.json()["id"]

    chat_id = create_private_chat(client, token1, user2_id)

    # Prevent the test from needing a real Redis publish.
    monkeypatch.setattr(
        broadcaster, "publish", AsyncMock()
    )

    with client.websocket_connect(
        f"/ws/{chat_id}?token={token1}"
    ) as websocket:
        websocket.send_json({
            "event": "send_message",
            "data": {
                "content": "Hello from WebSocket"
            },
        })

        # Wait for server acknowledgement
        acknowledgement = websocket.receive_json()

        assert acknowledgement["event"] == "message_sent"
        assert "message_id" in acknowledgement["data"]

    # Verify that the message was persisted in the database.
    response = client.get(
        f"/chats/{chat_id}/messages",
        headers={"Authorization": f"Bearer {token1}"},
    )

    assert response.status_code == 200

    messages = response.json()["messages"]

    assert any(
        message["content"] == "Hello from WebSocket"
        for message in messages
    )


def test_websocket_invalid_token(websocket_client):
    client = websocket_client

    # Use a random/nonexistent chat ID and an invalid token
    chat_id = "00000000-0000-0000-0000-000000000001"

    with pytest.raises(Exception):
        with client.websocket_connect(
            f"/ws/{chat_id}?token=invalid_token"
        ):
            pass


def test_websocket_non_member(websocket_client):
    client = websocket_client

    # Create three users
    token1 = create_user(
        client, "authuser1", "authuser1@example.com"
    )

    token2 = create_user(
        client, "authuser2", "authuser2@example.com"
    )

    token3 = create_user(
        client, "authuser3", "authuser3@example.com"
    )

    # Get user 2's ID
    response = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token2}"},
    )
    user2_id = response.json()["id"]

    # Create a private chat between user 1 and user 2
    chat_id = create_private_chat(
        client, token1, user2_id
    )

    # User 3 attempts to connect to that chat
    with pytest.raises(Exception):
        with client.websocket_connect(
            f"/ws/{chat_id}?token={token3}"
        ):
            pass

def test_websocket_typing_indicator(websocket_client, monkeypatch):
    client = websocket_client

    token1 = create_user(
        client, "typinguser1", "typinguser1@example.com"
    )
    token2 = create_user(
        client, "typinguser2", "typinguser2@example.com"
    )

    response = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token1}"},
    )
    user1_id = response.json()["id"]

    response = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token2}"},
    )
    user2_id = response.json()["id"]

    chat_id = create_private_chat(client, token1, user2_id)

    publish_mock = AsyncMock()
    monkeypatch.setattr(broadcaster, "publish", publish_mock)

    with client.websocket_connect(
        f"/ws/{chat_id}?token={token1}"
    ) as websocket:

        websocket.send_json({
            "event": "typing_start"
        })

    publish_mock.assert_awaited_once_with(
        str(chat_id),
        {
            "event": "typing_start",
            "data": {
                "user_id": user1_id,
                "username": "typinguser1",
            },
        },
        exclude_user_id=user1_id,
    )


def test_websocket_message_delivered(websocket_client, monkeypatch):
    client = websocket_client

    token1 = create_user(
        client, "deliveryuser1", "deliveryuser1@example.com"
    )
    token2 = create_user(
        client, "deliveryuser2", "deliveryuser2@example.com"
    )

    response = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token2}"},
    )
    user2_id = response.json()["id"]

    chat_id = create_private_chat(client, token1, user2_id)

    # Mock Redis broadcaster
    publish_mock = AsyncMock()
    monkeypatch.setattr(broadcaster, "publish", publish_mock)

    # User 1 sends a message
    with client.websocket_connect(
        f"/ws/{chat_id}?token={token1}"
    ) as websocket:
        websocket.send_json({
            "event": "send_message",
            "data": {"content": "Test delivery receipt"},
        })

        acknowledgement = websocket.receive_json()

        assert acknowledgement["event"] == "message_sent"
        message_id = acknowledgement["data"]["message_id"]

    # User 2 acknowledges delivery
    with client.websocket_connect(
        f"/ws/{chat_id}?token={token2}"
    ) as websocket:
        websocket.send_json({
            "event": "message_delivered",
            "data": {"message_id": message_id},
        })

    # Verify database receipt
    async def verify_receipt():
        async with TestingSessionLocal() as db:
            result = await db.execute(
                select(MessageReceipt).where(
                    MessageReceipt.message_id == message_id,
                    MessageReceipt.recipient_id == user2_id,
                )
            )
            return result.scalar_one_or_none()

    receipt = asyncio.run(verify_receipt())

    assert receipt is not None
    assert receipt.delivered_at is not None

    # Verify notification was targeted to the sender
    publish_mock.assert_any_await(
        chat_id=str(chat_id),
        message=pytest.approx({
            "event": "message_status",
            "data": {
                "message_id": message_id,
                "recipient_id": user2_id,
                "status": "delivered",
                "delivered_at": receipt.delivered_at.isoformat(),
            },
        }),
        target_user_id=pytest.ANY,
    )


def test_websocket_message_read(websocket_client, monkeypatch):
    client = websocket_client

    token1 = create_user(
        client, "readuser1", "readuser1@example.com"
    )
    token2 = create_user(
        client, "readuser2", "readuser2@example.com"
    )

    response = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token2}"},
    )
    user2_id = response.json()["id"]

    chat_id = create_private_chat(client, token1, user2_id)

    publish_mock = AsyncMock()
    monkeypatch.setattr(broadcaster, "publish", publish_mock)

    # User 1 sends a message
    with client.websocket_connect(
        f"/ws/{chat_id}?token={token1}"
    ) as websocket:
        websocket.send_json({
            "event": "send_message",
            "data": {"content": "Test read receipt"},
        })

        acknowledgement = websocket.receive_json()
        assert acknowledgement["event"] == "message_sent"

        message_id = acknowledgement["data"]["message_id"]

    # User 2 marks it as read
    with client.websocket_connect(
        f"/ws/{chat_id}?token={token2}"
    ) as websocket:
        websocket.send_json({
            "event": "mark_read",
            "data": {"message_id": message_id},
        })

    async def verify_receipt():
        async with TestingSessionLocal() as db:
            result = await db.execute(
                select(MessageReceipt).where(
                    MessageReceipt.message_id == message_id,
                    MessageReceipt.recipient_id == user2_id,
                )
            )
            return result.scalar_one_or_none()

    receipt = asyncio.run(verify_receipt())

    assert receipt is not None
    assert receipt.read_at is not None
    assert receipt.delivered_at is not None