"""
MediPick Core — Order chat schemas (shared by both backends).

The same ChatMessageOut shape is returned by REST and pushed over Socket.IO as
the `new_message` event (see medipick_core.realtime and contracts/types.ts).
Schemas never do I/O: attachment existence is checked when a message is sent.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from medipick_core import storage
from medipick_core.models.chat import ChatMessage, SenderRole
from medipick_core.utils.timeutil import format_local_clock

CHAT_HISTORY_MAX = 500


class ChatMessageOut(BaseModel):
    id: str
    orderId: str
    senderRole: SenderRole
    senderName: str
    text: str
    attachmentUrl: str | None = None
    timestamp: str
    createdAt: datetime
    isRead: bool = False

    @staticmethod
    def from_message(m: ChatMessage, order_id: uuid.UUID) -> "ChatMessageOut":
        download_url: str | None = None
        if m.attachment_url:
            key = storage.extract_file_key(m.attachment_url)
            download_url = storage.create_download_url(key) if key else m.attachment_url
        return ChatMessageOut(
            id=str(m.id),
            orderId=str(order_id),
            senderRole=m.sender_role,
            senderName=m.sender_name,
            text=m.message_body,
            attachmentUrl=download_url,
            timestamp=format_local_clock(m.sent_at),
            createdAt=m.sent_at,
            isRead=m.is_read,
        )


class SendMessageBody(BaseModel):
    text: str = Field("", max_length=2000)
    attachmentUrl: str | None = Field(None, max_length=500)

    @field_validator("text", mode="before")
    @classmethod
    def _clean_msg(cls, v: object) -> str:
        from medipick_core.utils.sanitizer import sanitize_html
        return sanitize_html(str(v)) if v is not None else ""

    @model_validator(mode="after")
    def check_non_empty(self) -> "SendMessageBody":
        if not self.text.strip() and not self.attachmentUrl:
            raise ValueError("Message must contain text or an attachment.")
        return self


class MarkMessagesReadResponse(BaseModel):
    markedCount: int


class MessagesReadEvent(BaseModel):
    """Payload of the Socket.IO `messages_read` event."""
    orderId: str
    readerRole: str
    markedCount: int
