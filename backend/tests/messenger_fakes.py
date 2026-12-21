"""DB·Redis 없이 메신저 단위·WebSocket 테스트를 돌리기 위한 인메모리 대역."""
import asyncio
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from app.messenger.exceptions import MessageConflictError
from app.messenger.models import Message, Room


class InMemoryMessengerRepository:
    def __init__(self) -> None:
        self.rooms_by_id: dict[UUID, Room] = {}
        self.rooms_by_match: dict[UUID, Room] = {}
        self.messages: list[Message] = []
        self._lock: asyncio.Lock | None = None

    def _get_lock(self) -> asyncio.Lock:
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    async def get_room_by_id(self, room_id: UUID) -> Room | None:
        return self.rooms_by_id.get(room_id)

    async def get_room_by_match_id(self, match_id: UUID) -> Room | None:
        return self.rooms_by_match.get(match_id)

    async def get_or_create_room(self, match_id: UUID) -> tuple[Room, bool]:
        # 동시 요청 경합을 재현하기 위해 락 획득 전에 이벤트 루프를 양보한다.
        await asyncio.sleep(0)
        async with self._get_lock():
            existing = self.rooms_by_match.get(match_id)
            if existing is not None:
                return existing, False
            room = Room(
                id=uuid4(),
                match_id=match_id,
                last_seq=0,
                created_at=datetime.now(timezone.utc),
            )
            self.rooms_by_id[room.id] = room
            self.rooms_by_match[match_id] = room
            return room, True

    async def list_messages(self, room_id: UUID, after: int, limit: int) -> list[Message]:
        filtered = [m for m in self.messages if m.room_id == room_id and m.seq > after]
        filtered.sort(key=lambda m: m.seq)
        return filtered[:limit]

    async def get_messages_by_seqs(
        self,
        room_id: UUID,
        seqs: Sequence[int],
    ) -> list[Message]:
        if not seqs:
            return []
        seq_set = set(seqs)
        filtered = [m for m in self.messages if m.room_id == room_id and m.seq in seq_set]
        filtered.sort(key=lambda m: m.seq)
        return filtered

    async def save_message(
        self,
        room_id: UUID,
        sender_id: int,
        client_message_id: str,
        text: str,
    ) -> tuple[Message, bool]:
        async with self._get_lock():
            room = self.rooms_by_id[room_id]
            for msg in self.messages:
                if (
                    msg.room_id == room_id
                    and msg.sender_id == sender_id
                    and msg.client_message_id == client_message_id
                ):
                    if msg.text == text:
                        return msg, False
                    raise MessageConflictError("client_message_id reused with different text")

            room.last_seq += 1
            msg = Message(
                room_id=room.id,
                seq=room.last_seq,
                sender_id=sender_id,
                client_message_id=client_message_id,
                text=text,
                created_at=datetime.now(timezone.utc),
            )
            self.messages.append(msg)
            return msg, True


class InMemoryRoomPubSub:
    def __init__(self) -> None:
        self.subscribers: dict[UUID, dict[str, asyncio.Queue[dict[str, Any]]]] = {}
        self.fail_next_publish: bool = False

    async def publish(
        self,
        room_id: UUID,
        payload: dict[str, Any],
        *,
        origin_conn_id: str,
    ) -> None:
        if self.fail_next_publish:
            self.fail_next_publish = False
            raise RuntimeError("simulated redis publish failure")

        for conn_id, queue in list(self.subscribers.get(room_id, {}).items()):
            if conn_id == origin_conn_id:
                continue
            await queue.put(payload)

    @asynccontextmanager
    async def subscribe(
        self,
        room_id: UUID,
        *,
        conn_id: str,
    ) -> AsyncIterator[AsyncIterator[dict[str, Any]]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        room_subs = self.subscribers.setdefault(room_id, {})
        room_subs[conn_id] = queue

        async def _iter_messages() -> AsyncIterator[dict[str, Any]]:
            while True:
                yield await queue.get()

        try:
            yield _iter_messages()
        finally:
            room_subs.pop(conn_id, None)
            if not room_subs:
                self.subscribers.pop(room_id, None)
