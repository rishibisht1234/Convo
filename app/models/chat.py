import uuid
from datetime import datetime

from sqlalchemy import String, Boolean, DateTime, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Chat(Base):
    __tablename__ = "chats"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    name: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    is_group: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    participants = relationship(
        "ChatParticipant",
        back_populates="chat",
        cascade="all, delete-orphan"
    )

    messages = relationship(
        'Message',
        back_populates='chat',
        cascade='all, delete-orphan'
    )