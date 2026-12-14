
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_
from sqlalchemy.exc import IntegrityError

from app.models.user import User
from app.schemas.user import UserResponse, UserUpdate
from app.core.dependencies import get_current_user
from app.database.connection import get_db

router = APIRouter(
    prefix="/users",
    tags=["Users"]
)


@router.get('/search', response_model=list[UserResponse])
async def search_users(
    q: str,
    db: AsyncSession = Depends(get_db),
    current_user : User = Depends(get_current_user)
):
    if len(q.strip())<2:
        raise HTTPException(
            status_code=400,
            detail='search query must contain at least 2 characters'
        )

    search_term = f'%{q.strip()}%'

    result = await db.execute(
        select(User).where(
            User.is_active.is_(True),
            User.id != current_user.id,
            or_(
                User.username.ilike(search_term),
                User.email.ilike(search_term)
            )
        ).limit(20)
    )
    users = result.scalars().all()
    
    return users



@router.get("/me", response_model=UserResponse)
async def get_me(
    current_user: User = Depends(get_current_user)
):
    return current_user




@router.patch('/me', response_model=UserResponse)
async def update_me(
    user_data: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    updates = user_data.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=401,
            detail= 'No fields provided for update'
        )
    if 'username' in updates:
        result = await db.execute(
            select(User).where(User.username==updates['username'],
                               User.id != current_user.id)
        )

        if result.scalar_one_or_none():
            raise HTTPException(
                status_code=409,
                detail='Username already exist'
            )

    if 'email' in updates:
        result = await db.execute(
            select(User).where(User.email==updates['email'],
                               User.id != current_user.id)
        )
        if result.scalar_one_or_none():
            raise HTTPException(
                status_code=409,
                detail='Email already registered'
            )

        for field, value in updates.items():
            setattr(current_user,field,value)

        try:
            await db.commit()
            await db.refresh(current_user)

        except IntegrityError:
            await db.rollback()
            raise HTTPException(
                status_code=409,
                detail='Username or email already exists'
            )
        return current_user

    
    
 