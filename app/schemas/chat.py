
from uuid import UUID
from datetime import datetime

from pydantic import BaseModel, Field, ConfigDict

from app.models.chat_participant import ParticipantRole


class ChatCreate(BaseModel):
    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100
    )

    participant_ids: list[UUID] = Field(
        min_length=1
    )
    is_group: bool = False


class ParticipantUserResponse(BaseModel):
    id: UUID
    username: str
    model_config = ConfigDict(from_attributes= True)


class ParticipantResponse(BaseModel):
    user_id: UUID
    role: ParticipantRole
    joined_at: datetime
    user: ParticipantUserResponse

    model_config = ConfigDict(from_attributes=True)


class ChatResponse(BaseModel):
    id: UUID
    name: str | None
    is_group: bool
    created_at: datetime
    participants: list[ParticipantResponse]

    model_config = ConfigDict(from_attributes=True)


class ParticipantAdd(BaseModel):
    user_id: UUID

class AdminTransfer(BaseModel):
    user_id : UUID