import asyncio

from app.core.pubsub import subscribe
from app.websocket.broadcaster import RedisBroadcaster
from app.core.pubsub import subscribe_all
import logging
from datetime import datetime, timezone
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    WebSocket,
    WebSocketDisconnect,
    WebSocketException,
    status,
)
from pydantic import ValidationError, TypeAdapter
from sqlalchemy import select

from app.database.connection import SessionLocal
from app.models.chat_participant import ChatParticipant
from app.models.message import Message
from app.models.message_receipt import MessageReceipt
from app.models.user import User
from app.schemas.message import WebSocketEvent
from app.websocket.auth import get_websocket_user
from app.websocket.manager import ConnectionManager


logger = logging.getLogger(__name__)

router = APIRouter()
manager = ConnectionManager()
broadcaster = RedisBroadcaster(manager)
evemt_adapter = TypeAdapter(WebSocketEvent)


async def redis_listener():
    await subscribe_all(broadcaster.handle_event)


@router.websocket("/ws/{chat_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    chat_id: UUID,
    current_user: User = Depends(get_websocket_user),
):
    chat_id_str = str(chat_id)
    user_id_str = str(current_user.id)

    # ==========================================
    # 1. VERIFY CHAT MEMBERSHIP
    # ==========================================

    async with SessionLocal() as db:
        result = await db.execute(
            select(ChatParticipant).where(
                ChatParticipant.chat_id == chat_id,
                ChatParticipant.user_id == current_user.id,
            )
        )

        participant = result.scalar_one_or_none()

    if participant is None:
        raise WebSocketException(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="Not authorized to access this chat",
        )

    # ==========================================
    # 2. REGISTER CONNECTION
    # ==========================================

    await manager.connect(
        chat_id_str,
        user_id_str,
        websocket,
    )

    try:
        while True:

            # ==========================================
            # 3. RECEIVE JSON
            # ==========================================

            try:
                data = await websocket.receive_json()

            except ValueError:
                await websocket.send_json({
                    "event": "error",
                    "detail": "Invalid JSON",
                })
                continue

            # ==========================================
            # 4. VALIDATE EVENT
            # ==========================================

            try:
                event_data = evemt_adapter.validate_python(data)
            except ValidationError:
                await websocket.send_json({
                    "event": "error",
                    "detail": "Invalid event format",
                })
                continue

            # ==========================================
            # EVENT 1: SEND MESSAGE
            # ==========================================

            if event_data.event == "send_message":

                try:
                    async with SessionLocal() as db:

                        # Create message
                        new_message = Message(
                            chat_id=chat_id,
                            sender_id=current_user.id,
                            content=event_data.data.content,
                        )

                        db.add(new_message)

                        # Generate message ID
                        await db.flush()

                        # Get other participants
                        result = await db.execute(
                            select(ChatParticipant.user_id).where(
                                ChatParticipant.chat_id == chat_id,
                                ChatParticipant.user_id != current_user.id,
                            )
                        )

                        recipient_ids = result.scalars().all()

                        # Create pending delivery receipts
                        for recipient_id in recipient_ids:
                            db.add(
                                MessageReceipt(
                                    message_id=new_message.id,
                                    recipient_id=recipient_id,
                                )
                            )

                        # Commit message and receipts together
                        await db.commit()
                        await db.refresh(new_message)

                        await websocket.send_json({
                            'event': 'message_sent',
                            'data':{
                                'message_id': str(new_message.id),
                                'chat_id': chat_id_str
                            },
                        })

                        saved_message = {
                            "event": "new_message",
                            "data": {
                                "id": str(new_message.id),
                                "chat_id": str(new_message.chat_id),
                                "sender_id": str(new_message.sender_id),
                                "username": current_user.username,
                                "content": new_message.content,
                                "created_at": (
                                    new_message.created_at.isoformat()
                                ),
                            },
                        }

                except Exception:
                    logger.exception(
                        "Failed to persist WebSocket message"
                    )

                    await websocket.send_json({
                        "event": "error",
                        "detail": "Could not save message",
                    })
                    continue

                # Broadcast after successful database commit
                await broadcaster.publish(
                    chat_id_str,
                    saved_message,
                )

            # ==========================================
            # EVENT 2: TYPING INDICATOR
            # ==========================================

            elif event_data.event in (
                "typing_start",
                "typing_stop",
            ):

                typing_event = {
                    "event": event_data.event,
                    "data": {
                        "user_id": user_id_str,
                        "username": current_user.username,
                    },
                }

                # Exclude sender's own connections
                await broadcaster.publish(
                    chat_id_str,
                    typing_event,
                    exclude_user_id=user_id_str,
                )

            # ==========================================
            # EVENT 3: MESSAGE DELIVERED
            # ==========================================

            elif event_data.event == "message_delivered":

                message_id = event_data.data.message_id

                async with SessionLocal() as db:

                    # Find message in the requested chat
                    result = await db.execute(
                        select(Message).where(
                            Message.id == message_id,
                            Message.chat_id == chat_id,
                        )
                    )

                    message = result.scalar_one_or_none()

                    if message is None:
                        await websocket.send_json({
                            "event": "error",
                            "detail": "Message not found",
                        })
                        continue

                    # Sender cannot acknowledge own message
                    if message.sender_id == current_user.id:
                        await websocket.send_json({
                            "event": "error",
                            "detail": (
                                "You cannot acknowledge your own message"
                            ),
                        })
                        continue

                    # Find recipient receipt
                    result = await db.execute(
                        select(MessageReceipt).where(
                            MessageReceipt.message_id == message_id,
                            MessageReceipt.recipient_id == current_user.id,
                        )
                    )

                    receipt = result.scalar_one_or_none()

                    if receipt is None:
                        await websocket.send_json({
                            "event": "error",
                            "detail": "Delivery receipt not found",
                        })
                        continue

                    # Update delivery timestamp once
                    if receipt.delivered_at is None:
                        receipt.delivered_at = datetime.now(timezone.utc)
                        await db.commit()

                    sender_id = str(message.sender_id)
                    delivered_at = receipt.delivered_at.isoformat()

                # Notify original sender
                delivery_event = {
                    "event": "message_status",
                    "data": {
                        "message_id": str(message_id),
                        "recipient_id": user_id_str,
                        "status": "delivered",
                        "delivered_at": delivered_at,
                    },
                }

                await broadcaster.publish(
                    chat_id=chat_id_str,
                    message=delivery_event,
                    target_user_id=sender_id,
                )

            # ==========================================
            # EVENT 4: MARK MESSAGE AS READ
            # ==========================================

            elif event_data.event == "mark_read":

                message_id = event_data.data.message_id

                async with SessionLocal() as db:

                    # Find message in this chat
                    result = await db.execute(
                        select(Message).where(
                            Message.id == message_id,
                            Message.chat_id == chat_id,
                        )
                    )

                    message = result.scalar_one_or_none()

                    if message is None:
                        await websocket.send_json({
                            "event": "error",
                            "detail": "Message not found",
                        })
                        continue

                    # Sender cannot read own message
                    if message.sender_id == current_user.id:
                        await websocket.send_json({
                            "event": "error",
                            "detail": (
                                "You cannot mark your own message as read"
                            ),
                        })
                        continue

                    # Find recipient receipt
                    result = await db.execute(
                        select(MessageReceipt).where(
                            MessageReceipt.message_id == message_id,
                            MessageReceipt.recipient_id == current_user.id,
                        )
                    )

                    receipt = result.scalar_one_or_none()

                    if receipt is None:
                        await websocket.send_json({
                            "event": "error",
                            "detail": "Read receipt not found",
                        })
                        continue

                    # Update read timestamp once
                    if receipt.read_at is None:

                        now = datetime.now(timezone.utc)

                        receipt.read_at = now

                        # Reading implies delivery
                        if receipt.delivered_at is None:
                            receipt.delivered_at = now

                        await db.commit()

                    sender_id = str(message.sender_id)
                    read_at = receipt.read_at.isoformat()

                # Notify original sender
                read_event = {
                    "event": "message_status",
                    "data": {
                        "message_id": str(message_id),
                        "recipient_id": user_id_str,
                        "status": "read",
                        "read_at": read_at,
                    },
                }

                await broadcaster.publish(
                    chat_id=chat_id_str,
                    message=read_event,
                    target_user_id=sender_id,
                )

    except WebSocketDisconnect:
        logger.info(
            "WebSocket disconnected: user=%s chat=%s",
            user_id_str,
            chat_id_str,
        )

    finally:
        # ==========================================
        # 5. CLEAN UP CONNECTION
        # ==========================================

        manager.disconnect(
            chat_id_str,
            user_id_str,
            websocket,
        )

