from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_
from sqlalchemy.orm import selectinload
from uuid import UUID

from pydantic import Field
from app.database.connection import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.models.chat import Chat
from app.models.message import Message
from app.models.chat_participant import ChatParticipant

from app.schemas.message import MessageUpdate, MessageCreate, MessageResponse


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



@router.get("/{chat_id}/messages")
async def get_messages(
    chat_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    before: UUID | None = None,
    after: UUID | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if before and after:
        raise HTTPException(
            status_code=400,
            detail="Use either before or after, not both"
        )

    # Verify chat exists
    result = await db.execute(
        select(Chat).where(Chat.id == chat_id)
    )
    chat = result.scalar_one_or_none()

    if chat is None:
        raise HTTPException(status_code=404, detail="Chat not found")

    # Verify membership
    result = await db.execute(
        select(ChatParticipant).where(
            ChatParticipant.chat_id == chat_id,
            ChatParticipant.user_id == current_user.id
        )
    )
    participant = result.scalar_one_or_none()

    if participant is None:
        raise HTTPException(status_code=403, detail="Not a member of this chat")

    query = select(Message).where(Message.chat_id == chat_id)

    # Fetch cursor message when provided
    cursor_id = before or after

    if cursor_id:
        result = await db.execute(
            select(Message).where(
                Message.id == cursor_id,
                Message.chat_id == chat_id
            )
        )
        cursor_message = result.scalar_one_or_none()

        if cursor_message is None:
            raise HTTPException(
                status_code=404,
                detail="Cursor message not found"
            )

        if before:
            query = query.where(
                or_(
                    Message.created_at < cursor_message.created_at,
                    and_(
                        Message.created_at == cursor_message.created_at,
                        Message.id < cursor_message.id
                    )
                )
            )
        else:
            query = query.where(
                or_(
                    Message.created_at > cursor_message.created_at,
                    and_(
                        Message.created_at == cursor_message.created_at,
                        Message.id > cursor_message.id
                    )
                )
            )

    # Fetch one extra record to determine whether another page exists
    if before:
        query = query.order_by(
            Message.created_at.desc(),
            Message.id.desc()
        )
    else:
        query = query.order_by(
            Message.created_at.asc(),
            Message.id.asc()
        )

    result = await db.execute(query.limit(limit + 1))
    messages = list(result.scalars().all())

    has_more = len(messages) > limit
    messages = messages[:limit]

    # Older messages are fetched newest-first, so reverse for display
    if before or not cursor_id:
        messages.reverse()

    return {
        "messages": messages,
        "has_more": has_more,
        "next_cursor": str(messages[0].id) if messages else None,
        "previous_cursor": str(messages[-1].id) if messages else None,
    }




@router.patch(
    '/{chat_id}/messages/{message_id}',
    response_model=MessageResponse
)
async def edit_message(
    chat_id: UUID,
    message_id: UUID,
    message_data: MessageUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # 1. Check whether the chat exists
    result = await db.execute(
        select(Chat).where(Chat.id == chat_id)
    )
    chat = result.scalar_one_or_none()

    if chat is None:
        raise HTTPException(
            status_code=404,
            detail="Chat not found"
        )

    # 2. Check whether current user is a participant
    result = await db.execute(
        select(ChatParticipant).where(
            ChatParticipant.chat_id == chat_id,
            ChatParticipant.user_id == current_user.id
        )
    )
    participant = result.scalar_one_or_none()

    if participant is None:
        raise HTTPException(
            status_code=403,
            detail="You are not a participant of this chat"
        )

    # 3. Find the message in this chat
    result = await db.execute(
        select(Message).where(
            Message.id == message_id,
            Message.chat_id == chat_id
        )
    )
    message = result.scalar_one_or_none()

    if message is None:
        raise HTTPException(
            status_code=404,
            detail="Message not found"
        )

    # 4. Only the sender can edit their message
    if message.sender_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only edit your own messages"
        )

    # 5. Update message
    message.content = message_data.content

    try:
        await db.commit()
        await db.refresh(message)
    except Exception:
        await db.rollback()
        raise

    return message



@router.delete("/{chat_id}/messages/{message_id}")
async def delete_message(
    chat_id: UUID,
    message_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # 1. Check if chat exists
    result = await db.execute(
        select(Chat).where(Chat.id == chat_id)
    )
    chat = result.scalar_one_or_none()

    if chat is None:
        raise HTTPException(
            status_code=404,
            detail="Chat not found"
        )

    # 2. Verify chat membership
    result = await db.execute(
        select(ChatParticipant).where(
            ChatParticipant.chat_id == chat_id,
            ChatParticipant.user_id == current_user.id
        )
    )
    participant = result.scalar_one_or_none()

    if participant is None:
        raise HTTPException(
            status_code=403,
            detail="You are not a participant of this chat"
        )

    # 3. Find the message
    result = await db.execute(
        select(Message).where(
            Message.id == message_id,
            Message.chat_id == chat_id
        )
    )
    message = result.scalar_one_or_none()

    if message is None:
        raise HTTPException(
            status_code=404,
            detail="Message not found"
        )

    # 4. Verify message ownership
    if message.sender_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only delete your own messages"
        )

    # 5. Delete message
    try:
        await db.delete(message)
        await db.commit()
    except Exception:
        await db.rollback()
        raise

    return {
        "detail": "Message deleted successfully"
    }
