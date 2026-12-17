
import pytest


# --------------------------------------------------
# Helper functions
# --------------------------------------------------

async def register_user(
    client,
    username="testuser",
    email="testuser@example.com",
    password="testpassword123",
):
    return await client.post(
        "/auth/register",
        json={
            "username": username,
            "email": email,
            "password": password,
        },
    )


async def get_access_token(
    client,
    email="testuser@example.com",
    password="testpassword123",
):
    response = await client.post(
        "/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )

    assert response.status_code == 200
    return response.json()["access_token"]


async def create_user_and_authenticate(
    client,
    username="testuser",
    email="testuser@example.com",
):
    response = await register_user(
        client,
        username=username,
        email=email,
    )

    assert response.status_code == 201

    token = await get_access_token(client, email=email)

    return {"Authorization": f"Bearer {token}"}


# --------------------------------------------------
# GET /users/me
# --------------------------------------------------

@pytest.mark.asyncio
async def test_get_my_profile(client):
    headers = await create_user_and_authenticate(client)

    response = await client.get(
        "/users/me",
        headers=headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["username"] == "testuser"
    assert data["email"] == "testuser@example.com"
    assert "id" in data
    assert "is_active" in data
    assert "hashed_password" not in data


@pytest.mark.asyncio
async def test_get_profile_unauthenticated(client):
    response = await client.get("/users/me")

    assert response.status_code in (401, 403)


# --------------------------------------------------
# PATCH /users/me
# --------------------------------------------------

@pytest.mark.asyncio
async def test_update_username(client):
    headers = await create_user_and_authenticate(client)

    response = await client.patch(
        "/users/me",
        headers=headers,
        json={"username": "updateduser"},
    )

    assert response.status_code == 200
    assert response.json()["username"] == "updateduser"


@pytest.mark.asyncio
async def test_update_email(client):
    headers = await create_user_and_authenticate(client)

    response = await client.patch(
        "/users/me",
        headers=headers,
        json={"email": "updated@example.com"},
    )

    assert response.status_code == 200
    assert response.json()["email"] == "updated@example.com"


@pytest.mark.asyncio
async def test_update_profile_unauthenticated(client):
    response = await client.patch(
        "/users/me",
        json={"username": "updateduser"},
    )

    assert response.status_code in (401, 403)


@pytest.mark.asyncio
async def test_update_profile_with_empty_data(client):
    headers = await create_user_and_authenticate(client)

    response = await client.patch(
        "/users/me",
        headers=headers,
        json={},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "No fields provided for update"


@pytest.mark.asyncio
async def test_update_duplicate_username(client):
    headers = await create_user_and_authenticate(client)

    await register_user(
        client,
        username="existinguser",
        email="existing@example.com",
    )

    response = await client.patch(
        "/users/me",
        headers=headers,
        json={"username": "existinguser"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Username already exist"


@pytest.mark.asyncio
async def test_update_duplicate_email(client):
    headers = await create_user_and_authenticate(client)

    await register_user(
        client,
        username="existinguser",
        email="existing@example.com",
    )

    response = await client.patch(
        "/users/me",
        headers=headers,
        json={"email": "existing@example.com"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Email already registered"


@pytest.mark.asyncio
async def test_update_invalid_username(client):
    headers = await create_user_and_authenticate(client)

    response = await client.patch(
        "/users/me",
        headers=headers,
        json={"username": "ab"},
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_update_invalid_email(client):
    headers = await create_user_and_authenticate(client)

    response = await client.patch(
        "/users/me",
        headers=headers,
        json={"email": "not-an-email"},
    )

    assert response.status_code == 422


# --------------------------------------------------
# GET /users/search
# --------------------------------------------------

@pytest.mark.asyncio
async def test_search_users_by_username(client):
    headers = await create_user_and_authenticate(client)

    await register_user(
        client,
        username="alice_smith",
        email="alice@example.com",
    )

    response = await client.get(
        "/users/search",
        params={"q": "alice"},
        headers=headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 1
    assert data[0]["username"] == "alice_smith"


@pytest.mark.asyncio
async def test_search_users_by_email(client):
    headers = await create_user_and_authenticate(client)

    await register_user(
        client,
        username="alice",
        email="alice@example.com",
    )

    response = await client.get(
        "/users/search",
        params={"q": "alice@example"},
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["email"] == "alice@example.com"


@pytest.mark.asyncio
async def test_search_excludes_current_user(client):
    headers = await create_user_and_authenticate(client)

    response = await client.get(
        "/users/search",
        params={"q": "testuser"},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_search_query_too_short(client):
    headers = await create_user_and_authenticate(client)

    response = await client.get(
        "/users/search",
        params={"q": "a"},
        headers=headers,
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "search query must contain at least 2 characters"
    )


@pytest.mark.asyncio
async def test_search_users_unauthenticated(client):
    response = await client.get(
        "/users/search",
        params={"q": "alice"},
    )

    assert response.status_code in (401, 403)
