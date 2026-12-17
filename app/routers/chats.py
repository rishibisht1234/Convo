from urllib import response

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from uuid import UUID
from app.database.connection import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.models.chat import Chat
from app.models.chat_participant import (
    ChatParticipant,
    ParticipantRole
)
from app.schemas.chat import (
    ChatCreate,
    ChatResponse,
    ParticipantAdd,
    AdminTransfer
)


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
            select(Chat).options(selectinload(Chat.participants).selectinload(ChatParticipant.user))
            .where(Chat.id == new_chat.id)
        )

        new_chat = result.scalar_one()

    except Exception:
        await db.rollback()
        raise

    return new_chat


@router.get('', response_model = list[ChatResponse])
async def get_user_chats(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    statement = select(Chat).where(
        Chat.participants.any(ChatParticipant.user_id == current_user.id)
    ).options(selectinload(Chat.participants).selectinload(ChatParticipant.user)).order_by(Chat.created_at.desc())
    result = await db.execute(statement)

    chats = result.scalars().all()

    return chats



@router.get('/{chat_id}', response_model=ChatResponse)
async def get_chat_by_id(
    chat_id: UUID,
    current_user: User = Depends(get_current_user),
    db : AsyncSession = Depends(get_db)
):
    statement = select(Chat).where(
        Chat.id == chat_id
    ).options(selectinload(Chat.participants).selectinload(ChatParticipant.user))
    result = await db.execute(statement)
    chat = result.scalar_one_or_none()

    if chat is None:
        raise HTTPException(
            status_code=404,
            detail = 'Chat does not exist'
        )
    
    is_participant = any(
        participant.user_id == current_user.id 
        for participant in chat.participants
    )

    if not is_participant:
        raise HTTPException(
            status_code= 403,
            detail = 'You are not a participant of this chat'
        )
    
    return chat


@router.post('/{chat_id}/participants', response_model = ChatResponse)
async def add_participants(
    chat_id: UUID,
    participant_data: ParticipantAdd,
    current_user : User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Chat).where(
        Chat.id == chat_id
    ).options(selectinload(Chat.participants).selectinload(ChatParticipant.user)))

    chat = result.scalar_one_or_none()

    if chat is None:
        raise HTTPException(
            status_code=404,
            detail='Chat does not exist'
        )
    if not chat.is_group:
        raise HTTPException(
            status_code=400,
            detail='Cannot add participants to private chat'
        )

    admin = next(
        (p for p in chat.participants if p.user_id == current_user.id and p.role == ParticipantRole.ADMIN),
        None
    )
    if admin is None:
        raise HTTPException(
            status_code=403,
            detail='Only admins can add participants'
        )

    if any(
        p.user_id == participant_data.user_id
        for p in chat.participants
    ):
        raise HTTPException(
            status_code=400,
            detail='participant already present'
        )

    result = await db.execute(select(User).where(
        User.id == participant_data.user_id,
        User.is_active.is_(True)
    ))

    target_user = result.scalar_one_or_none()

    if target_user is None:
        raise HTTPException(
            status_code = 404,
            detail='User does not exist or is inactive'
        )

    new_participant = ChatParticipant(
        user_id = participant_data.user_id,
        chat_id = chat.id,
        role = ParticipantRole.MEMBER
    )

    chat.participants.append(new_participant)

    try:
        await db.commit()
        result = await db.execute(select(Chat).where(
            Chat.id == chat_id
        ).options(selectinload(Chat.participants).selectinload(ChatParticipant.user)))
        chat = result.scalar_one_or_none()

    except Exception:
        await db.rollback()
        raise

    return chat



@router.delete('/{chat_id}/participants/{user_id}')
async def remove_participant(
    chat_id : UUID,
    user_id : UUID,
    current_user : User = Depends(get_current_user),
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
    if not chat.is_group:
        raise HTTPException(
            status_code=400,
            detail='Cannot remove participants from private chat'
        )

    if user_id == current_user.id:
        raise HTTPException(
            status_code=400,
            detail="Use the leave group endpoint to remove yourself"
        )
    
    admin = next(
        (p for p in chat.participants if p.user_id == current_user.id and p.role == ParticipantRole.ADMIN),
        None
    )
    if admin is None:
        raise HTTPException(
            status_code=403,
            detail='Only admins can remove participants'
        )

    participant_to_remove = next(
        (p for p in chat.participants if p.user_id == user_id),
        None
    )
    if participant_to_remove is None:
        raise HTTPException(
            status_code=404,
            detail='Participant not found in this chat'
        )

    if participant_to_remove.role == ParticipantRole.ADMIN:
        raise HTTPException(
            status_code=403,
            detail='Cannot remove an admin from the chat'
        )

    chat.participants.remove(participant_to_remove)

    try:
        await db.commit()
    except Exception:
        await db.rollback()
        raise

    return {"detail": "Participant removed successfully"}


@router.delete('/{chat_id}/leave')
async def leave_group(
    chat_id: UUID,
    current_user: User = Depends(get_current_user),
    db:  AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Chat).where(
        Chat.id == chat_id
    ).options(selectinload(Chat.participants)))
    chat = result.scalar_one_or_none()

    if chat is None:
        raise HTTPException(
            status_code=404,
            detail='chat does not exist'
        )

    if not chat.is_group:
        raise HTTPException(
            status_code=400,
            detail='Cannot leave a private chat'
        )

    is_participant = next(
        (p for p in chat.participants if p.user_id == current_user.id),
        None
    )
    if is_participant is None:
        raise HTTPException(
            status_code=403,
            detail='You are not a participant of this chat'
        )
    
    admins = [p for p in chat.participants if p.role == ParticipantRole.ADMIN]

    if len(admins) == 1 and admins[0].user_id == current_user.id:
        raise HTTPException(
            status_code=403,
            detail='Only admin cannot leave the group. Transfer admin privileges before leaving.'
        )


    chat.participants.remove(is_participant)

    try:
        await db.commit()

    except Exception:
        await db.rollback()
        raise

    return {"detail": "You have left the group successfully"}


@router.patch('/{chat_id}/admin')
async def transfer_admin(
    chat_id: UUID,
    transfer_data: AdminTransfer,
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
            detail='chat does not exist'
        )

    if not chat.is_group:
        raise HTTPException(
            status_code=400,
            detail='Cannot transfer admin in a private chat'
        )

    
    current_admin = next(
        (p for p in chat.participants if p.user_id == current_user.id and p.role == ParticipantRole.ADMIN),
        None
    )
    if current_admin is None:
        raise HTTPException(
            status_code=403,
            detail='Only admins can transfer admin privileges'
        )
    
    if transfer_data.user_id == current_user.id:
        raise HTTPException(
            status_code=400,
            detail="You are already the admin"
        )

    new_admin = next(
        (p for p in chat.participants if p.user_id == transfer_data.user_id),
        None
    )
    if new_admin is None:
        raise HTTPException(
            status_code=404,
            detail='The specified user is not a participant of this chat'
        )

    current_admin.role = ParticipantRole.MEMBER
    new_admin.role = ParticipantRole.ADMIN

    try:
        await db.commit()
    except Exception:
        await db.rollback()
        raise

    return {"detail": "Admin privileges transferred successfully"}

    