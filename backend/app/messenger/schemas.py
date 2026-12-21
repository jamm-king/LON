from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_serializer


class RoomOpenIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    match_id: UUID


class RoomOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    room_id: UUID
    seq: int
    sender_id: int
    client_message_id: str
    text: str
    created_at: datetime

    @field_serializer("created_at")
    def serialize_created_at(self, dt: datetime) -> str:
        utc_dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        return utc_dt.isoformat().replace("+00:00", "Z")


class MessageListOut(BaseModel):
    items: list[MessageOut]
    has_more: bool


class WsSendIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["send"]
    client_message_id: str
    text: str


class WsMessageOut(MessageOut):
    type: Literal["message"] = "message"


class WsErrorOut(BaseModel):
    type: Literal["error"] = "error"
    code: str
    trace_id: str
    request_id: str | None = None
    client_message_id: str | None = None

    def to_frame(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude_none=True)


class WsAiRequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["ai.request"]
    request_id: str
    mode: Literal["counsel", "dispute"]
    seqs: list[int]
    confirmed: bool


class WsAiResultOut(BaseModel):
    type: Literal["ai.result"] = "ai.result"
    request_id: str
    room_id: UUID
    text: str
