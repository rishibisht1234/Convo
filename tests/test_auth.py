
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


async def login_user(
    client,
    email="testuser@example.com",
    password="testpassword123",
):
    return await client.post(
        "/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )


# --------------------------------------------------
# Registration tests
# --------------------------------------------------

@pytest.mark.asyncio
async def test_register_user(client):
    response = await register_user(client)

    assert response.status_code == 201

    data = response.json()

    assert data["username"] == "testuser"
    assert data["email"] == "testuser@example.com"
    assert "id" in data
    assert "is_active" in data
    assert "hashed_password" not in data


@pytest.mark.asyncio
async def test_register_duplicate_email(client):
    first_response = await register_user(client)

    assert first_response.status_code == 201

    second_response = await register_user(
        client,
        username="anotheruser",
        email="testuser@example.com",
    )

    assert second_response.status_code == 409
    assert second_response.json()["detail"] == "Email already registered"


@pytest.mark.asyncio
async def test_register_duplicate_username(client):
    first_response = await register_user(client)

    assert first_response.status_code == 201

    second_response = await register_user(
        client,
        username="testuser",
        email="another@example.com",
    )

    assert second_response.status_code == 409
    assert second_response.json()["detail"] == "Username already exists"


# --------------------------------------------------
# Login tests
# --------------------------------------------------

@pytest.mark.asyncio
async def test_login_success(client):
    await register_user(client)

    response = await login_user(client)

    assert response.status_code == 200

    data = response.json()

    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_wrong_password(client):
    await register_user(client)

    response = await login_user(
        client,
        password="wrongpassword",
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


@pytest.mark.asyncio
async def test_login_unknown_email(client):
    response = await login_user(
        client,
        email="unknown@example.com",
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


# --------------------------------------------------
# Refresh token tests
# --------------------------------------------------

@pytest.mark.asyncio
async def test_refresh_token_rotation(client):
    await register_user(client)

    login_response = await login_user(client)

    assert login_response.status_code == 200

    old_refresh_token = login_response.json()["refresh_token"]

    refresh_response = await client.post(
        "/auth/refresh",
        json={
            "refresh_token": old_refresh_token,
        },
    )

    assert refresh_response.status_code == 200

    new_tokens = refresh_response.json()

    assert new_tokens["access_token"]
    assert new_tokens["refresh_token"]
    assert new_tokens["token_type"] == "bearer"

    # The new refresh token must be different.
    assert new_tokens["refresh_token"] != old_refresh_token

    # The old refresh token must no longer work.
    replay_response = await client.post(
        "/auth/refresh",
        json={
            "refresh_token": old_refresh_token,
        },
    )

    assert replay_response.status_code == 401


# --------------------------------------------------
# Logout tests
# --------------------------------------------------

@pytest.mark.asyncio
async def test_logout_revokes_refresh_token(client):
    await register_user(client)

    login_response = await login_user(client)

    assert login_response.status_code == 200

    refresh_token = login_response.json()["refresh_token"]

    logout_response = await client.post(
        "/auth/logout",
        json={
            "refresh_token": refresh_token,
        },
    )

    assert logout_response.status_code == 200

    assert logout_response.json() == {
        "message": "Successfully logged out"
    }

    # A revoked refresh token cannot be reused.
    refresh_response = await client.post(
        "/auth/refresh",
        json={
            "refresh_token": refresh_token,
        },
    )

    assert refresh_response.status_code == 401
