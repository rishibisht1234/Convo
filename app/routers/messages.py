from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from uuid import UUID

from app.database.connection import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.models.chat import Chat
from app.models.message import Message
from app.models.chat_participant import ChatParticipant

from app.schemas.message import MessageCreate, MessageResponse


router = APIRouter(
    prefix="/chats",
    tags=["Messages"]
)

@router.post("/{chat_id}/messages", response_model=MessageResponse, status_code=201)
async def create_message(
    chat_id: UUID,
    message_data: MessageCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
    ):
    result = await db.execute(select(Chat).where(
        Chat.id == chat_id
    ).options(selectinload(Chat.participants)))

    chat = result.scalar_one_or_none()

    if chat is None:
        raise HTTPException(
            status_code=404,
            detail='Chat does not exist'
        )
    
    is_participant = next((p for p in chat.participants if p.user_id==current_user.id), None)

    if is_participant is None:
        raise HTTPException(
            status_code=403,
            detail='You are not a participant of this chat'
        )

    new_message = Message(
        chat_id = chat_id,
        sender_id = current_user.id,
        content = message_data.content
    )

    db.add(new_message)

    try:
        await db.commit()
        await db.refresh(new_message)
    
    except Exception:
        await db.rollback()
        raise

    return new_message



