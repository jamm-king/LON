from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from .exceptions import MessageConflictError, RoomNotFoundError
from .models import Message, Room


class MessengerRepository(Protocol):
    async def get_room_by_id(self, room_id: UUID) -> Room | None: ...

    async def get_room_by_match_id(self, match_id: UUID) -> Room | None: ...

    async def get_or_create_room(self, match_id: UUID) -> tuple[Room, bool]: ...

    async def list_messages(self, room_id: UUID, after: int, limit: int) -> list[Message]: ...

    async def get_messages_by_seqs(
        self,
        room_id: UUID,
        seqs: Sequence[int],
    ) -> list[Message]: ...

    async def save_message(
        self,
        room_id: UUID,
        sender_id: int,
        client_message_id: str,
        text: str,
    ) -> tuple[Message, bool]: ...


class SqlAlchemyMessengerRepository:
    """PostgreSQL 기반 방·메시지 저장소."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_room_by_id(self, room_id: UUID) -> Room | None:
        return await self.db.get(Room, room_id)

    async def get_room_by_match_id(self, match_id: UUID) -> Room | None:
        return await self.db.scalar(select(Room).where(Room.match_id == match_id))

    async def get_or_create_room(self, match_id: UUID) -> tuple[Room, bool]:
        existing = await self.get_room_by_match_id(match_id)
        if existing is not None:
            return existing, False

        room = Room(match_id=match_id)
        try:
            async with self.db.begin_nested():
                self.db.add(room)
                await self.db.flush()
            await self.db.commit()
            await self.db.refresh(room)
            return room, True
        except IntegrityError:
            await self.db.rollback()
            existing = await self.get_room_by_match_id(match_id)
            if existing is not None:
                return existing, False
            raise

    async def list_messages(self, room_id: UUID, after: int, limit: int) -> list[Message]:
        stmt = (
            select(Message)
            .where(Message.room_id == room_id, Message.seq > after)
            .order_by(Message.seq.asc())
            .limit(limit)
        )
        return list(await self.db.scalars(stmt))

    async def get_messages_by_seqs(
        self,
        room_id: UUID,
        seqs: Sequence[int],
    ) -> list[Message]:
        if not seqs:
            return []
        stmt = (
            select(Message)
            .where(Message.room_id == room_id, Message.seq.in_(seqs))
            .order_by(Message.seq.asc())
        )
        return list(await self.db.scalars(stmt))

    async def save_message(
        self,
        room_id: UUID,
        sender_id: int,
        client_message_id: str,
        text: str,
    ) -> tuple[Message, bool]:
        room = await self.db.scalar(
            select(Room).where(Room.id == room_id).with_for_update()
        )
        if room is None:
            raise RoomNotFoundError("room not found")

        existing = await self.db.scalar(
            select(Message).where(
                Message.room_id == room_id,
                Message.sender_id == sender_id,
                Message.client_message_id == client_message_id,
            )
        )
        if existing is not None:
            if existing.text == text:
                return existing, False
            raise MessageConflictError("client_message_id reused with different text")

        room.last_seq += 1
        message = Message(
            room_id=room.id,
            seq=room.last_seq,
            sender_id=sender_id,
            client_message_id=client_message_id,
            text=text,
        )
        self.db.add(message)
        await self.db.commit()
        await self.db.refresh(message)
        return message, True
