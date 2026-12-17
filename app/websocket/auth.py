from uuid import UUID

from fastapi import WebSocket, WebSocketException, status
from sqlalchemy import select

from app.core.security import decode_access_token
from app.database.connection import SessionLocal
from app.models.user import User


async def get_websocket_user(
    websocket: WebSocket,
    token: str,
):
    try:
        payload = decode_access_token(token)
        user_id = UUID(payload["sub"])

    except Exception:
        raise WebSocketException(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="Invalid or Expired token",
        )

    async with SessionLocal() as db:
        result = await db.execute(
            select(User).where(
                User.id == user_id,
                User.is_active.is_(True),
            )
        )
        user = result.scalar_one_or_none()

    if user is None:
        raise WebSocketException(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="User not found or inactive",
        )

    return user