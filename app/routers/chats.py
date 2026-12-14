from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.database.connection import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.models.chat import Chat
from app.models.chat_participant import (
    ChatParticipant,
    ParticipantRole
)
from app.schemas.chat import ChatCreate, ChatResponse


router = APIRouter(
    prefix="/chats",
    tags=["Chats"]
)


@router.post('', response_model = ChatResponse, status_code = status.HTTP_201_CREATED)
async def create_chat(
    chat_data: ChatCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    participant_ids = chat_data.participant_ids


    if len(participant_ids) != len(set(participant_ids)):
        raise HTTPException(
            status_code=400,
            detail= 'Duplicate participant IDs are not allowed'
        )

    if current_user.id in participant_ids:
        raise HTTPException(
            status_code=400,
            detail='You cannot add yourself as another participant'
        )

    if not chat_data.is_group:
        if len(participant_ids) != 1:
            raise HTTPException(
                status_code=400,
                detail = 'Private chats must have exactly one other participant'
            )

    else:
        if len(participant_ids)<2:
            raise HTTPException(
                status_code=400,
                detail='Group chats require atleast two other participants'
            )
        if not chat_data.name or not chat_data.name.strip():
            raise HTTPException(
                status_code=400,
                detail='Group chat name is required'
            )

    result = await db.execute(
        select(User).where(
            User.id.in_(participant_ids),
            User.is_active.is_(True)
        )
    )

    users = result.scalars().all()

    if len(users) != len(participant_ids):
        raise HTTPException(
            status_code=404,
            detail='One or more participants do not exists or are inactive'
        )

    new_chat = Chat(
        name = chat_data.name.strip() if chat_data.is_group else None,
        is_group = chat_data.is_group
    )

    db.add(new_chat)

    new_chat.participants.append(
        ChatParticipant(
            user_id = current_user.id,
            role = (
                ParticipantRole.ADMIN if chat_data.is_group else ParticipantRole.MEMBER
            )
        )
    )

    for user in users:
        new_chat.participants.append(
            ChatParticipant(
                user_id = user.id,
                role = ParticipantRole.MEMBER
            )
        )

    try:
        await db.commit()

        result = await db.execute(
            select(Chat).options(selectinload(Chat.participants))
            .where(Chat.id == new_chat.id)
        )

        new_chat = result.scalar_one()

    except Exception:
        await db.rollback()
        raise

    return new_chat