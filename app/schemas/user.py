from pydantic import BaseModel, EmailStr, Field, ConfigDict
import uuid


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)



class UserResponse(BaseModel):
    id: uuid.UUID
    username: str
    email: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

class RefreshRequest(BaseModel):
    refresh_token: str

class LogoutRequest(BaseModel):
    refresh_token: str


class UserUpdate(BaseModel):
    username: str| None = Field(
        default = None,
        min_length = 3,
        max_length = 50
    )

    email : EmailStr|None = None