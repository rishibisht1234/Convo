from pydantic import BaseModel, Field, ConfigDict
from uuid import UUID
from datetime import datetime


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=10000)\
    

class MessageResponse(BaseModel):
    id: UUID
    chat_id: UUID
    sender_id: UUID
    content: str
    created_at: datetime
    updated_at: datetime | None

    model_config = ConfigDict(from_attributes=True)