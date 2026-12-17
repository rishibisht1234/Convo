import asyncio
import sys


# Must run before application/database imports
if sys.platform == "win32":
    asyncio.set_event_loop_policy(
        asyncio.WindowsSelectorEventLoopPolicy()
    )

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    create_async_engine,
    async_sessionmaker,
    AsyncSession,
)
from sqlalchemy.pool import NullPool

from app.main import app
from app.database.base import Base
from app.database.connection import get_db
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

import app.main as main_module
import app.websocket.auth as websocket_auth
import app.websocket.routes as websocket_routes



TEST_DATABASE_URL = (
    "postgresql+psycopg://convo_test:test_password"
    "@localhost:5433/convo_test"
)

test_engine = create_async_engine(TEST_DATABASE_URL, poolclass = NullPool)

TestingSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

@pytest.fixture
def websocket_client(setup_database, monkeypatch):

    print("\n>>> WEBSOCKET CLIENT FIXTURE EXECUTED")

    app.dependency_overrides[get_db] = override_get_db

    monkeypatch.setattr(websocket_auth, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(websocket_routes, "SessionLocal", TestingSessionLocal)

    monkeypatch.setattr(
        main_module.redis_client, "ping", AsyncMock(return_value=True)
    )
    async def fake_listener():
        await asyncio.Event().wait()

    monkeypatch.setattr(main_module, "redis_listener", fake_listener)
    monkeypatch.setattr(main_module, "close_redis", AsyncMock())

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


async def override_get_db():
    print("\n>>> TEST DATABASE SESSION USED")

    async with TestingSessionLocal() as session:
        yield session


@pytest.fixture
async def setup_database():
    print("\n>>> SETUP_DATABASE FIXTURE EXECUTED")

    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)

    yield

    print("\n>>> CLEANING TEST DATABASE")

    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)


@pytest.fixture
async def client(setup_database):
    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)

    async with AsyncClient(
        transport=transport,
        base_url="http://test"
    ) as test_client:
        yield test_client

    app.dependency_overrides.clear()


