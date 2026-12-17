
import pytest
from uuid import uuid4


# --------------------------------------------------
# Helper functions
# --------------------------------------------------

async def register_user(client, username, email):
    response = await client.post(
        "/auth/register",
        json={
            "username": username,
            "email": email,
            "password": "testpassword123",
        },
    )

    assert response.status_code == 201
    return response.json()


async def create_user(client, username):
    email = f"{username}@example.com"

    user = await register_user(client, username, email)

    login_response = await client.post(
        "/auth/login",
        json={
            "email": email,
            "password": "testpassword123",
        },
    )

    assert login_response.status_code == 200

    token = login_response.json()["access_token"]

    return {
        "id": user["id"],
        "headers": {
            "Authorization": f"Bearer {token}"
        },
    }


async def create_private_chat(client, user1, user2):
    response = await client.post(
        "/chats",
        headers=user1["headers"],
        json={
            "participant_ids": [user2["id"]],
            "is_group": False,
        },
    )

    assert response.status_code == 201
    return response.json()


async def send_message(client, chat_id, user, content="Hello"):
    return await client.post(
        f"/chats/{chat_id}/messages",
        headers=user["headers"],
        json={"content": content},
    )


async def create_message_test_setup(client):
    user1 = await create_user(client, "message_sender")
    user2 = await create_user(client, "message_receiver")

    chat = await create_private_chat(client, user1, user2)

    return user1, user2, chat["id"]


# --------------------------------------------------
# Create message tests
# --------------------------------------------------

@pytest.mark.asyncio
async def test_send_message(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    response = await send_message(
        client, chat_id, user1, "Hello there!"
    )

    assert response.status_code == 201

    data = response.json()

    assert data["content"] == "Hello there!"
    assert data["chat_id"] == chat_id
    assert data["sender_id"] == user1["id"]
    assert "id" in data
    assert "created_at" in data


@pytest.mark.asyncio
async def test_send_multiple_messages(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    response1 = await send_message(
        client, chat_id, user1, "First message"
    )

    response2 = await send_message(
        client, chat_id, user2, "Second message"
    )

    assert response1.status_code == 201
    assert response2.status_code == 201

    assert response1.json()["content"] == "First message"
    assert response2.json()["content"] == "Second message"


@pytest.mark.asyncio
async def test_send_message_to_nonexistent_chat(client):
    user = await create_user(client, "missingchat_sender")

    response = await send_message(
        client, str(uuid4()), user, "Hello"
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_nonparticipant_cannot_send_message(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    outsider = await create_user(client, "message_outsider")

    response = await send_message(
        client, chat_id, outsider, "Unauthorized message"
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_send_message_unauthenticated(client):
    response = await client.post(
        f"/chats/{uuid4()}/messages",
        json={"content": "Hello"},
    )

    assert response.status_code in (401, 403)


# --------------------------------------------------
# Get message history tests
# --------------------------------------------------

@pytest.mark.asyncio
async def test_get_messages(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    await send_message(client, chat_id, user1, "Message one")
    await send_message(client, chat_id, user2, "Message two")

    response = await client.get(
        f"/chats/{chat_id}/messages",
        headers=user1["headers"],
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data["messages"]) == 2
    assert "has_more" in data
    assert "next_cursor" in data
    assert "previous_cursor" in data


@pytest.mark.asyncio
async def test_get_messages_empty_chat(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    response = await client.get(
        f"/chats/{chat_id}/messages",
        headers=user1["headers"],
    )

    assert response.status_code == 200

    data = response.json()

    assert data["messages"] == []
    assert data["has_more"] is False
    assert data["next_cursor"] is None
    assert data["previous_cursor"] is None


@pytest.mark.asyncio
async def test_nonparticipant_cannot_get_messages(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    outsider = await create_user(client, "history_outsider")

    response = await client.get(
        f"/chats/{chat_id}/messages",
        headers=outsider["headers"],
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_get_messages_from_nonexistent_chat(client):
    user = await create_user(client, "history_missing")

    response = await client.get(
        f"/chats/{uuid4()}/messages",
        headers=user["headers"],
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_messages_unauthenticated(client):
    response = await client.get(
        f"/chats/{uuid4()}/messages"
    )

    assert response.status_code in (401, 403)


# --------------------------------------------------
# Pagination tests
# --------------------------------------------------

@pytest.mark.asyncio
async def test_message_pagination_limit(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    for i in range(5):
        response = await send_message(
            client, chat_id, user1, f"Message {i}"
        )
        assert response.status_code == 201

    response = await client.get(
        f"/chats/{chat_id}/messages",
        params={"limit": 2},
        headers=user1["headers"],
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data["messages"]) == 2
    assert data["has_more"] is True
    assert data["next_cursor"] is not None
    assert data["previous_cursor"] is not None


@pytest.mark.asyncio
async def test_message_pagination_before_cursor(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    for i in range(3):
        await send_message(
            client, chat_id, user1, f"Message {i}"
        )

    all_response = await client.get(
        f"/chats/{chat_id}/messages",
        headers=user1["headers"],
    )

    all_messages = all_response.json()["messages"]
    cursor = all_messages[0]["id"]

    response = await client.get(
        f"/chats/{chat_id}/messages",
        params={
            "before": cursor,
            "limit": 2,
        },
        headers=user1["headers"],
    )

    assert response.status_code == 200
    assert len(response.json()["messages"]) == 2


@pytest.mark.asyncio
async def test_message_pagination_after_cursor(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    for i in range(3):
        await send_message(
            client, chat_id, user1, f"Message {i}"
        )

    all_response = await client.get(
        f"/chats/{chat_id}/messages",
        headers=user1["headers"],
    )

    all_messages = all_response.json()["messages"]
    cursor = all_messages[-1]["id"]

    response = await client.get(
        f"/chats/{chat_id}/messages",
        params={
            "after": cursor,
            "limit": 2,
        },
        headers=user1["headers"],
    )

    assert response.status_code == 200
    assert len(response.json()["messages"]) == 2


@pytest.mark.asyncio
async def test_before_and_after_cannot_be_used_together(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    response = await client.get(
        f"/chats/{chat_id}/messages",
        params={
            "before": str(uuid4()),
            "after": str(uuid4()),
        },
        headers=user1["headers"],
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Use either before or after, not both"
    )


@pytest.mark.asyncio
async def test_pagination_invalid_limit(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    response = await client.get(
        f"/chats/{chat_id}/messages",
        params={"limit": 0},
        headers=user1["headers"],
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_pagination_limit_above_maximum(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    response = await client.get(
        f"/chats/{chat_id}/messages",
        params={"limit": 101},
        headers=user1["headers"],
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_pagination_invalid_cursor(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    response = await client.get(
        f"/chats/{chat_id}/messages",
        params={"before": str(uuid4())},
        headers=user1["headers"],
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Cursor message not found"


# --------------------------------------------------
# Edit message tests
# --------------------------------------------------

@pytest.mark.asyncio
async def test_edit_own_message(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    message_response = await send_message(
        client, chat_id, user1, "Original message"
    )

    message_id = message_response.json()["id"]

    response = await client.patch(
        f"/chats/{chat_id}/messages/{message_id}",
        headers=user1["headers"],
        json={"content": "Updated message"},
    )

    assert response.status_code == 200
    assert response.json()["content"] == "Updated message"


@pytest.mark.asyncio
async def test_cannot_edit_other_users_message(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    message_response = await send_message(
        client, chat_id, user1, "Original message"
    )

    message_id = message_response.json()["id"]

    response = await client.patch(
        f"/chats/{chat_id}/messages/{message_id}",
        headers=user2["headers"],
        json={"content": "Trying to edit"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "You can only edit your own messages"
    )


@pytest.mark.asyncio
async def test_edit_message_nonparticipant(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    message_response = await send_message(
        client, chat_id, user1, "Original message"
    )

    outsider = await create_user(client, "edit_outsider")

    response = await client.patch(
        f"/chats/{chat_id}/messages/{message_response.json()['id']}",
        headers=outsider["headers"],
        json={"content": "Unauthorized edit"},
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_edit_nonexistent_message(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    response = await client.patch(
        f"/chats/{chat_id}/messages/{uuid4()}",
        headers=user1["headers"],
        json={"content": "Updated"},
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_edit_message_in_wrong_chat(client):
    user1 = await create_user(client, "wrongchat_user1")
    user2 = await create_user(client, "wrongchat_user2")
    user3 = await create_user(client, "wrongchat_user3")

    chat1 = await create_private_chat(client, user1, user2)
    chat2 = await create_private_chat(client, user1, user3)

    message_response = await send_message(
        client, chat1["id"], user1, "Original message"
    )

    response = await client.patch(
        f"/chats/{chat2['id']}/messages/{message_response.json()['id']}",
        headers=user1["headers"],
        json={"content": "Updated"},
    )

    assert response.status_code == 404


# --------------------------------------------------
# Delete message tests
# --------------------------------------------------

@pytest.mark.asyncio
async def test_delete_own_message(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    message_response = await send_message(
        client, chat_id, user1, "Message to delete"
    )

    message_id = message_response.json()["id"]

    response = await client.delete(
        f"/chats/{chat_id}/messages/{message_id}",
        headers=user1["headers"],
    )

    assert response.status_code == 200
    assert response.json()["detail"] == "Message deleted successfully"

    history_response = await client.get(
        f"/chats/{chat_id}/messages",
        headers=user1["headers"],
    )

    assert all(
        message["id"] != message_id
        for message in history_response.json()["messages"]
    )


@pytest.mark.asyncio
async def test_cannot_delete_other_users_message(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    message_response = await send_message(
        client, chat_id, user1, "Original message"
    )

    message_id = message_response.json()["id"]

    response = await client.delete(
        f"/chats/{chat_id}/messages/{message_id}",
        headers=user2["headers"],
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "You can only delete your own messages"
    )


@pytest.mark.asyncio
async def test_delete_message_nonparticipant(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    message_response = await send_message(
        client, chat_id, user1, "Original message"
    )

    outsider = await create_user(client, "delete_outsider")

    response = await client.delete(
        f"/chats/{chat_id}/messages/{message_response.json()['id']}",
        headers=outsider["headers"],
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_delete_nonexistent_message(client):
    user1, user2, chat_id = await create_message_test_setup(client)

    response = await client.delete(
        f"/chats/{chat_id}/messages/{uuid4()}",
        headers=user1["headers"],
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_delete_message_in_wrong_chat(client):
    user1 = await create_user(client, "deletewrong_user1")
    user2 = await create_user(client, "deletewrong_user2")
    user3 = await create_user(client, "deletewrong_user3")

    chat1 = await create_private_chat(client, user1, user2)
    chat2 = await create_private_chat(client, user1, user3)

    message_response = await send_message(
        client, chat1["id"], user1, "Original message"
    )

    response = await client.delete(
        f"/chats/{chat2['id']}/messages/{message_response.json()['id']}",
        headers=user1["headers"],
    )

    assert response.status_code == 404
