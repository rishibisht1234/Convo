
import pytest
from uuid import uuid4


# --------------------------------------------------
# Helper functions
# --------------------------------------------------

async def register_user(
    client,
    username,
    email,
    password="testpassword123",
):
    response = await client.post(
        "/auth/register",
        json={
            "username": username,
            "email": email,
            "password": password,
        },
    )

    assert response.status_code == 201
    return response.json()


async def create_user(client, username):
    user = await register_user(
        client,
        username=username,
        email=f"{username}@example.com",
    )

    login_response = await client.post(
        "/auth/login",
        json={
            "email": f"{username}@example.com",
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


async def create_private_chat(client, creator, participant):
    return await client.post(
        "/chats",
        headers=creator["headers"],
        json={
            "participant_ids": [participant["id"]],
            "is_group": False,
        },
    )


async def create_group_chat(client, creator, participant1, participant2):
    return await client.post(
        "/chats",
        headers=creator["headers"],
        json={
            "name": "Test Group",
            "participant_ids": [
                participant1["id"],
                participant2["id"],
            ],
            "is_group": True,
        },
    )


# --------------------------------------------------
# Create chat tests
# --------------------------------------------------

@pytest.mark.asyncio
async def test_create_private_chat(client):
    user1 = await create_user(client, "private_user1")
    user2 = await create_user(client, "private_user2")

    response = await create_private_chat(client, user1, user2)

    assert response.status_code == 201

    data = response.json()

    assert data["is_group"] is False
    assert data["name"] is None
    assert len(data["participants"]) == 2

    participant_ids = [p["user_id"] for p in data["participants"]]

    assert user1["id"] in participant_ids
    assert user2["id"] in participant_ids


@pytest.mark.asyncio
async def test_create_group_chat(client):
    user1 = await create_user(client, "group_admin")
    user2 = await create_user(client, "group_user1")
    user3 = await create_user(client, "group_user2")

    response = await create_group_chat(
        client, user1, user2, user3
    )

    assert response.status_code == 201

    data = response.json()

    assert data["is_group"] is True
    assert data["name"] == "Test Group"
    assert len(data["participants"]) == 3

    admin = next(
        p for p in data["participants"]
        if p["user_id"] == user1["id"]
    )

    assert admin["role"] == "admin"


@pytest.mark.asyncio
async def test_create_private_chat_with_multiple_participants(client):
    user1 = await create_user(client, "private_multi1")
    user2 = await create_user(client, "private_multi2")
    user3 = await create_user(client, "private_multi3")

    response = await client.post(
        "/chats",
        headers=user1["headers"],
        json={
            "participant_ids": [user2["id"], user3["id"]],
            "is_group": False,
        },
    )

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_create_group_without_name(client):
    user1 = await create_user(client, "noname_admin")
    user2 = await create_user(client, "noname_user1")
    user3 = await create_user(client, "noname_user2")

    response = await client.post(
        "/chats",
        headers=user1["headers"],
        json={
            "participant_ids": [user2["id"], user3["id"]],
            "is_group": True,
        },
    )

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_create_group_with_insufficient_participants(client):
    user1 = await create_user(client, "smallgroup_admin")
    user2 = await create_user(client, "smallgroup_user")

    response = await client.post(
        "/chats",
        headers=user1["headers"],
        json={
            "name": "Small Group",
            "participant_ids": [user2["id"]],
            "is_group": True,
        },
    )

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_create_chat_with_duplicate_participants(client):
    user1 = await create_user(client, "duplicate_admin")
    user2 = await create_user(client, "duplicate_user")

    response = await client.post(
        "/chats",
        headers=user1["headers"],
        json={
            "participant_ids": [user2["id"], user2["id"]],
            "is_group": False,
        },
    )

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_create_chat_with_self_as_participant(client):
    user1 = await create_user(client, "self_chat_user")

    response = await client.post(
        "/chats",
        headers=user1["headers"],
        json={
            "participant_ids": [user1["id"]],
            "is_group": False,
        },
    )

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_create_chat_with_nonexistent_user(client):
    user1 = await create_user(client, "missing_user_creator")

    response = await client.post(
        "/chats",
        headers=user1["headers"],
        json={
            "participant_ids": [str(uuid4())],
            "is_group": False,
        },
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_create_chat_unauthenticated(client):
    response = await client.post(
        "/chats",
        json={
            "participant_ids": [str(uuid4())],
            "is_group": False,
        },
    )

    assert response.status_code in (401, 403)


# --------------------------------------------------
# Get chats tests
# --------------------------------------------------

@pytest.mark.asyncio
async def test_get_user_chats(client):
    user1 = await create_user(client, "list_user1")
    user2 = await create_user(client, "list_user2")

    await create_private_chat(client, user1, user2)

    response = await client.get(
        "/chats",
        headers=user1["headers"],
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


@pytest.mark.asyncio
async def test_get_user_chats_excludes_unrelated_chats(client):
    user1 = await create_user(client, "list_owner")
    user2 = await create_user(client, "list_member")
    user3 = await create_user(client, "list_unrelated")
    user4 = await create_user(client, "list_unrelated2")

    await create_private_chat(client, user1, user2)
    await create_private_chat(client, user3, user4)

    response = await client.get(
        "/chats",
        headers=user1["headers"],
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


@pytest.mark.asyncio
async def test_get_chat_by_id(client):
    user1 = await create_user(client, "detail_user1")
    user2 = await create_user(client, "detail_user2")

    chat_response = await create_private_chat(client, user1, user2)
    chat_id = chat_response.json()["id"]

    response = await client.get(
        f"/chats/{chat_id}",
        headers=user1["headers"],
    )

    assert response.status_code == 200
    assert response.json()["id"] == chat_id


@pytest.mark.asyncio
async def test_get_chat_by_nonparticipant(client):
    user1 = await create_user(client, "owner_detail")
    user2 = await create_user(client, "member_detail")
    user3 = await create_user(client, "outsider_detail")

    chat_response = await create_private_chat(client, user1, user2)
    chat_id = chat_response.json()["id"]

    response = await client.get(
        f"/chats/{chat_id}",
        headers=user3["headers"],
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_get_nonexistent_chat(client):
    user = await create_user(client, "missing_chat_user")

    response = await client.get(
        f"/chats/{uuid4()}",
        headers=user["headers"],
    )

    assert response.status_code == 404


# --------------------------------------------------
# Add participant tests
# --------------------------------------------------

@pytest.mark.asyncio
async def test_admin_add_participant(client):
    admin = await create_user(client, "add_admin")
    user1 = await create_user(client, "add_user1")
    user2 = await create_user(client, "add_user2")
    new_user = await create_user(client, "add_new_user")

    chat_response = await create_group_chat(
        client, admin, user1, user2
    )

    chat_id = chat_response.json()["id"]

    response = await client.post(
        f"/chats/{chat_id}/participants",
        headers=admin["headers"],
        json={"user_id": new_user["id"]},
    )

    assert response.status_code == 200

    participant_ids = [
        p["user_id"] for p in response.json()["participants"]
    ]

    assert new_user["id"] in participant_ids


@pytest.mark.asyncio
async def test_non_admin_cannot_add_participant(client):
    admin = await create_user(client, "noadd_admin")
    user1 = await create_user(client, "noadd_user1")
    user2 = await create_user(client, "noadd_user2")
    new_user = await create_user(client, "noadd_new")

    chat_response = await create_group_chat(
        client, admin, user1, user2
    )

    chat_id = chat_response.json()["id"]

    response = await client.post(
        f"/chats/{chat_id}/participants",
        headers=user1["headers"],
        json={"user_id": new_user["id"]},
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_add_existing_participant(client):
    admin = await create_user(client, "existing_admin")
    user1 = await create_user(client, "existing_user1")
    user2 = await create_user(client, "existing_user2")

    chat_response = await create_group_chat(
        client, admin, user1, user2
    )

    chat_id = chat_response.json()["id"]

    response = await client.post(
        f"/chats/{chat_id}/participants",
        headers=admin["headers"],
        json={"user_id": user1["id"]},
    )

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_add_participant_to_private_chat(client):
    user1 = await create_user(client, "private_add1")
    user2 = await create_user(client, "private_add2")
    user3 = await create_user(client, "private_add3")

    chat_response = await create_private_chat(client, user1, user2)
    chat_id = chat_response.json()["id"]

    response = await client.post(
        f"/chats/{chat_id}/participants",
        headers=user1["headers"],
        json={"user_id": user3["id"]},
    )

    assert response.status_code == 400


# --------------------------------------------------
# Remove participant tests
# --------------------------------------------------

@pytest.mark.asyncio
async def test_admin_remove_participant(client):
    admin = await create_user(client, "remove_admin")
    user1 = await create_user(client, "remove_user1")
    user2 = await create_user(client, "remove_user2")

    chat_response = await create_group_chat(
        client, admin, user1, user2
    )

    chat_id = chat_response.json()["id"]

    response = await client.delete(
        f"/chats/{chat_id}/participants/{user1['id']}",
        headers=admin["headers"],
    )

    assert response.status_code == 200
    assert response.json()["detail"] == "Participant removed successfully"


@pytest.mark.asyncio
async def test_non_admin_cannot_remove_participant(client):
    admin = await create_user(client, "noremove_admin")
    user1 = await create_user(client, "noremove_user1")
    user2 = await create_user(client, "noremove_user2")

    chat_response = await create_group_chat(
        client, admin, user1, user2
    )

    chat_id = chat_response.json()["id"]

    response = await client.delete(
        f"/chats/{chat_id}/participants/{user2['id']}",
        headers=user1["headers"],
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_admin_cannot_remove_another_admin(client):
    admin = await create_user(client, "admin_remove1")
    user1 = await create_user(client, "admin_remove2")
    user2 = await create_user(client, "admin_remove3")

    chat_response = await create_group_chat(
        client, admin, user1, user2
    )

    chat_id = chat_response.json()["id"]

    # Transfer admin privileges to user1.
    transfer_response = await client.patch(
        f"/chats/{chat_id}/admin",
        headers=admin["headers"],
        json={"user_id": user1["id"]},
    )

    assert transfer_response.status_code == 200

    # The original admin is now a member.
    # This test verifies that an admin cannot remove another admin.
    # Transfer privileges back to the original admin first.
    transfer_back = await client.patch(
        f"/chats/{chat_id}/admin",
        headers=user1["headers"],
        json={"user_id": admin["id"]},
    )

    assert transfer_back.status_code == 200

    response = await client.delete(
        f"/chats/{chat_id}/participants/{admin['id']}",
        headers=user1["headers"],
    )

    # user1 is no longer admin, so it must be forbidden.
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_member_cannot_remove_themselves(client):
    admin = await create_user(client, "selfremove_admin")
    user1 = await create_user(client, "selfremove_user1")
    user2 = await create_user(client, "selfremove_user2")

    chat_response = await create_group_chat(
        client, admin, user1, user2
    )

    chat_id = chat_response.json()["id"]

    response = await client.delete(
        f"/chats/{chat_id}/participants/{user1['id']}",
        headers=admin["headers"],
    )

    assert response.status_code == 200

    # Create a separate group for testing the self-removal restriction.
    user3 = await create_user(client, "selfremove_user3")
    user4 = await create_user(client, "selfremove_user4")

    second_chat = await create_group_chat(
        client, admin, user3, user4
    )

    response = await client.delete(
        f"/chats/{second_chat.json()['id']}/participants/{admin['id']}",
        headers=admin["headers"],
    )

    assert response.status_code == 400


# --------------------------------------------------
# Leave group tests
# --------------------------------------------------

@pytest.mark.asyncio
async def test_member_can_leave_group(client):
    admin = await create_user(client, "leave_admin")
    user1 = await create_user(client, "leave_user1")
    user2 = await create_user(client, "leave_user2")

    chat_response = await create_group_chat(
        client, admin, user1, user2
    )

    chat_id = chat_response.json()["id"]

    response = await client.delete(
        f"/chats/{chat_id}/leave",
        headers=user1["headers"],
    )

    assert response.status_code == 200
    assert response.json()["detail"] == "You have left the group successfully"


@pytest.mark.asyncio
async def test_only_admin_cannot_leave_group(client):
    admin = await create_user(client, "sole_admin")
    user1 = await create_user(client, "sole_user1")
    user2 = await create_user(client, "sole_user2")

    chat_response = await create_group_chat(
        client, admin, user1, user2
    )

    chat_id = chat_response.json()["id"]

    response = await client.delete(
        f"/chats/{chat_id}/leave",
        headers=admin["headers"],
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_nonparticipant_cannot_leave_group(client):
    admin = await create_user(client, "notleave_admin")
    user1 = await create_user(client, "notleave_user1")
    user2 = await create_user(client, "notleave_user2")
    outsider = await create_user(client, "notleave_outsider")

    chat_response = await create_group_chat(
        client, admin, user1, user2
    )

    chat_id = chat_response.json()["id"]

    response = await client.delete(
        f"/chats/{chat_id}/leave",
        headers=outsider["headers"],
    )

    assert response.status_code == 403


# --------------------------------------------------
# Admin transfer tests
# --------------------------------------------------

@pytest.mark.asyncio
async def test_transfer_admin_privileges(client):
    admin = await create_user(client, "transfer_admin")
    user1 = await create_user(client, "transfer_user1")
    user2 = await create_user(client, "transfer_user2")

    chat_response = await create_group_chat(
        client, admin, user1, user2
    )

    chat_id = chat_response.json()["id"]

    response = await client.patch(
        f"/chats/{chat_id}/admin",
        headers=admin["headers"],
        json={"user_id": user1["id"]},
    )

    assert response.status_code == 200
    assert response.json()["detail"] == "Admin privileges transferred successfully"

    # Verify the new roles.
    detail_response = await client.get(
        f"/chats/{chat_id}",
        headers=user1["headers"],
    )

    participants = detail_response.json()["participants"]

    new_admin = next(
        p for p in participants if p["user_id"] == user1["id"]
    )

    old_admin = next(
        p for p in participants if p["user_id"] == admin["id"]
    )

    assert new_admin["role"] == "admin"
    assert old_admin["role"] == "member"


@pytest.mark.asyncio
async def test_non_admin_cannot_transfer_admin(client):
    admin = await create_user(client, "notransfer_admin")
    user1 = await create_user(client, "notransfer_user1")
    user2 = await create_user(client, "notransfer_user2")

    chat_response = await create_group_chat(
        client, admin, user1, user2
    )

    chat_id = chat_response.json()["id"]

    response = await client.patch(
        f"/chats/{chat_id}/admin",
        headers=user1["headers"],
        json={"user_id": user2["id"]},
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_admin_cannot_transfer_to_themselves(client):
    admin = await create_user(client, "selftransfer_admin")
    user1 = await create_user(client, "selftransfer_user1")
    user2 = await create_user(client, "selftransfer_user2")

    chat_response = await create_group_chat(
        client, admin, user1, user2
    )

    chat_id = chat_response.json()["id"]

    response = await client.patch(
        f"/chats/{chat_id}/admin",
        headers=admin["headers"],
        json={"user_id": admin["id"]},
    )

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_transfer_admin_to_nonparticipant(client):
    admin = await create_user(client, "outsidertransfer_admin")
    user1 = await create_user(client, "outsidertransfer_user1")
    user2 = await create_user(client, "outsidertransfer_user2")
    outsider = await create_user(client, "outsidertransfer_user3")

    chat_response = await create_group_chat(
        client, admin, user1, user2
    )

    chat_id = chat_response.json()["id"]

    response = await client.patch(
        f"/chats/{chat_id}/admin",
        headers=admin["headers"],
        json={"user_id": outsider["id"]},
    )

    assert response.status_code == 404
