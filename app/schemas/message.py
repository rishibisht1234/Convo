from pydantic import BaseModel, Field, ConfigDict
from uuid import UUID
from datetime import datetime
from typing import Annotated, Literal, Union


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=10000)
    
class MessageUpdate(BaseModel):
    content: str = Field(min_length=1, max_length=10000)
    

class MessageResponse(BaseModel):
    id: UUID
    chat_id: UUID
    sender_id: UUID
    content: str
    created_at: datetime
    updated_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class WebSocketMessageEvent(BaseModel):
    event: Literal["send_message"]
    data: MessageCreate


class TypingEvent(BaseModel):
    event: Literal["typing_start", "typing_stop"]




class MessageDeliveredData(BaseModel):
    message_id: UUID


class MessageDeliveredEvent(BaseModel):
    event: Literal["message_delivered"]
    data: MessageDeliveredData



class MessageReadData(BaseModel):
    message_id: UUID


class MessageReadEvent(BaseModel):
    event: Literal["mark_read"]
    data: MessageReadData




WebSocketEvent = Annotated[
    Union[
        WebSocketMessageEvent,
        TypingEvent,
        MessageDeliveredEvent,
        MessageReadEvent,
    ],
    Field(discriminator="event"),
]
