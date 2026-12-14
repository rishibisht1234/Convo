
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from datetime import datetime, timezone
from uuid import UUID


from jwt.exceptions import InvalidTokenError

from app.core.security import (
    decode_refresh_token,
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_password
)
from app.database.connection import get_db
from app.models.user import User
from app.models.refresh_token import RefreshToken
from app.schemas.user import UserCreate, UserResponse, UserLogin, Token, RefreshRequest, LogoutRequest


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED
)
async def register_user(
    user_data: UserCreate,
    db: AsyncSession = Depends(get_db)
):
    # Check whether username already exists
    result = await db.execute(
        select(User).where(
            User.username == user_data.username
        )
    )

    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=409,
            detail="Username already exists"
        )

    # Check whether email already exists
    result = await db.execute(
        select(User).where(
            User.email == user_data.email
        )
    )

    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=409,
            detail="Email already registered"
        )

    # Hash password
    hashed_password = hash_password(user_data.password)

    # Create user object
    new_user = User(
        username=user_data.username,
        email=user_data.email,
        hashed_password=hashed_password
    )

    # Save user
    db.add(new_user)

    try:
        await db.commit()
        await db.refresh(new_user)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Username or email already exists"
        )

    return new_user




@router.post("/login", response_model=Token)
async def login(
    user_data: UserLogin,
    db: AsyncSession = Depends(get_db)
):
    # Find user by email
    result = await db.execute(
        select(User).where(
            User.email == user_data.email
        )
    )

    user = result.scalar_one_or_none()

    # Check user existence and password
    if (
        user is None
        or not verify_password(
            user_data.password,
            user.hashed_password
        )
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"}
        )

    if not user.is_active:
        raise HTTPException(
            status_code=403,
            detail="Account is inactive"
        )

    # Generate access token
    access_token,_,_ = create_access_token(
        subject=str(user.id)
    )
    # Generate refresh token
    refresh_token, jti, expires_at = create_refresh_token(subject=str(user.id))

    db_token = RefreshToken(
        jti= jti,
        user_id = user.id,
        expires_at= expires_at
    )

    db.add(db_token)
    await db.commit()


    return {
        "access_token": access_token,
        'refresh_token': refresh_token,
        "token_type": "bearer"
    }



@router.post('/refresh', response_model = Token)
async def refresh_token(
    data: RefreshRequest,
    db: AsyncSession = Depends(get_db)
):
    try:
        payload = decode_refresh_token(data.refresh_token)

        user_id = UUID(payload['sub'])
        jti = payload['jti']

    except (InvalidTokenError, ValueError, TypeError, KeyError):
        raise HTTPException(
            status_code = 401,
            detail = 'invalid or expired refresh token'
        )

    result = await db.execute(
        select(RefreshToken).where(RefreshToken.jti==jti,
                                   RefreshToken.user_id==user_id,
                                   RefreshToken.revoked_at.is_(None)).with_for_update()
    )

    stored_token = result.scalar_one_or_none()

    if stored_token is None:
        raise HTTPException(
            status_code = 401,
            detail = 'refresh token revoked or not found'
        )

    now  = datetime.now(timezone.utc)

    if stored_token.expires_at <= now:
        raise HTTPException(
            status_code = 401,
            detail = 'refresh token expired' 
        )

    result = await db.execute(
        select(User).where(User.id == user_id)
    )
    user = result.scalar_one_or_none()

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=401,
            detail='user unavailable'
        )

    stored_token.revoked_at = now

    access_token,_,_ = create_access_token(subject=str(user.id))

    refresh_token, new_jti, new_expiry = create_refresh_token(subject=str(user.id))

    new_db_token = RefreshToken(
        jti= new_jti,
        user_id = user.id,
        expires_at = new_expiry
    )

    db.add(new_db_token)

    await db.commit()

    return {
        'access_token': access_token,
        'refresh_token': refresh_token,
        'token_type': 'bearer'
    }


@router.post("/logout")
async def logout(
    data: LogoutRequest,
    db: AsyncSession = Depends(get_db)
):
    try:
        payload = decode_refresh_token(data.refresh_token)

        jti = payload["jti"]
        user_id = UUID(payload["sub"])

    except (InvalidTokenError, ValueError, TypeError, KeyError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired refresh token"
        )

    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.jti == jti,
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None)
        )
    )

    stored_token = result.scalar_one_or_none()

    if stored_token is None:
        raise HTTPException(
            status_code=401,
            detail="Refresh token already revoked or not found"
        )

    stored_token.revoked_at = datetime.now(timezone.utc)

    await db.commit()

    return {"message": "Successfully logged out"}

