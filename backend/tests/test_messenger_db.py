import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID, uuid4

import bcrypt
import pytest
from fastapi import WebSocketDisconnect
from sqlalchemy import text

from app.db import SessionLocal, redis
from app.main import app
from app.messenger.exceptions import MessageConflictError
from app.messenger.pubsub import RedisRoomPubSub
from app.messenger.repository import SqlAlchemyMessengerRepository
from app.messenger.router import get_chat_pair_checker
from app.messenger.service import MessengerService
from app.messenger.ws import handle_room_websocket
from app.messenger.ws_auth import WsAuthResult

pytestmark = pytest.mark.db


async def _ensure_test_users() -> None:
    pw = bcrypt.hashpw(b"lon-test-db", bcrypt.gensalt()).decode()
    async with SessionLocal() as session:
        for uid, email, nick in (
            (7, "tester7@example.com", "테스터7"),
            (8, "tester8@example.com", "테스터8"),
        ):
            await session.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, nickname) "
                    "VALUES (:id, :email, :pw, :nick) ON CONFLICT DO NOTHING"
                ),
                {"id": uid, "email": email, "pw": pw, "nick": nick},
            )
        await session.commit()


async def _ensure_match(
    match_id: UUID,
    user_a: int = 7,
    user_b: int = 8,
    can_chat: bool = True,
) -> None:
    async with SessionLocal() as session:
        await session.execute(
            text(
                "INSERT INTO matches (id, user_a, user_b, can_chat) "
                "VALUES (:id, :user_a, :user_b, :can_chat) ON CONFLICT DO NOTHING"
            ),
            {"id": match_id, "user_a": user_a, "user_b": user_b, "can_chat": can_chat},
        )
        await session.commit()


async def test_rooms_and_messages_postgres_roundtrip(client, users, login_as):
    await _ensure_test_users()
    match_id = uuid4()
    await _ensure_match(match_id)

    async def allow_pair(actor_id: int, mid: UUID) -> tuple[int, int]:
        assert mid == match_id
        assert actor_id in (7, 8)
        return (7, 8)

    app.dependency_overrides[get_chat_pair_checker] = lambda: allow_pair
    try:
        login_as(users[7])
        r1, r2 = await asyncio.gather(
            client.post("/v1/rooms", json={"match_id": str(match_id)}),
            client.post("/v1/rooms", json={"match_id": str(match_id)}),
        )
        assert {r1.status_code, r2.status_code} == {200, 201}
        room_id = UUID(r1.json()["id"])
        assert r2.json()["id"] == str(room_id)

        async with SessionLocal() as session:
            service = MessengerService(
                repo=SqlAlchemyMessengerRepository(session),
                get_chat_pair=allow_pair,
            )
            m1, c1 = await service.save_message(7, room_id, "db-m1", "첫 메시지")
            assert (m1.seq, c1) == (1, True)
            m1_dup, c1_dup = await service.save_message(7, room_id, "db-m1", "첫 메시지")
            assert (m1_dup.seq, c1_dup) == (1, False)
            with pytest.raises(MessageConflictError):
                await service.save_message(7, room_id, "db-m1", "다른 내용")
            m2, c2 = await service.save_message(8, room_id, "db-m2", "둘째 메시지")
            assert (m2.seq, c2) == (2, True)

        login_as(users[8])
        hist = await client.get(f"/v1/rooms/{room_id}/messages?after=1")
        assert hist.status_code == 200
        body = hist.json()
        assert body["has_more"] is False
        assert len(body["items"]) == 1
        assert body["items"][0]["seq"] == 2
        assert body["items"][0]["text"] == "둘째 메시지"
    finally:
        app.dependency_overrides.pop(get_chat_pair_checker, None)


class _SessionFakeWebSocket:
    def __init__(self) -> None:
        self.headers: dict[str, str] = {}
        self.incoming: asyncio.Queue[str | None] = asyncio.Queue()
        self.outgoing: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.accepted = False
        self.closed_code: int | None = None

    async def accept(self) -> None:
        self.accepted = True

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed_code = code
        await self.incoming.put(None)

    async def receive_text(self) -> str:
        item = await self.incoming.get()
        if item is None:
            raise WebSocketDisconnect(code=self.closed_code or 1000)
        return item

    async def send_json(self, data: dict[str, Any]) -> None:
        await self.outgoing.put(data)


async def test_ws_postgres_redis_roundtrip(client, users, login_as):
    await _ensure_test_users()
    match_id = uuid4()
    await _ensure_match(match_id)

    async def allow_pair(actor_id: int, mid: UUID) -> tuple[int, int]:
        assert mid == match_id
        assert actor_id in (7, 8)
        return (7, 8)

    @asynccontextmanager
    async def factory() -> AsyncIterator[MessengerService]:
        async with SessionLocal() as session:
            yield MessengerService(
                repo=SqlAlchemyMessengerRepository(session),
                get_chat_pair=allow_pair,
            )

    app.dependency_overrides[get_chat_pair_checker] = lambda: allow_pair
    try:
        login_as(users[7])
        room_res = await client.post("/v1/rooms", json={"match_id": str(match_id)})
        assert room_res.status_code == 201
        room_id = UUID(room_res.json()["id"])

        pubsub = RedisRoomPubSub(redis)
        ws7 = _SessionFakeWebSocket()
        ws8 = _SessionFakeWebSocket()

        async def auth7(_ws):
            return WsAuthResult(user=users[7], exp=None)

        async def auth8(_ws):
            return WsAuthResult(user=users[8], exp=None)

        t7 = asyncio.create_task(
            handle_room_websocket(
                ws7,  # type: ignore[arg-type]
                room_id,
                authenticate=auth7,
                service_factory=factory,
                pubsub=pubsub,
            )
        )
        t8 = asyncio.create_task(
            handle_room_websocket(
                ws8,  # type: ignore[arg-type]
                room_id,
                authenticate=auth8,
                service_factory=factory,
                pubsub=pubsub,
            )
        )
        for _ in range(50):
            if ws7.accepted and ws8.accepted:
                break
            await asyncio.sleep(0.02)
        assert ws7.accepted and ws8.accepted

        await ws7.incoming.put('{"type":"send","client_message_id":"db-ws-1","text":"실제 레디스 테스트"}')
        ack7 = await asyncio.wait_for(ws7.outgoing.get(), timeout=3.0)
        recv8 = await asyncio.wait_for(ws8.outgoing.get(), timeout=3.0)
        assert ack7["seq"] == 1
        assert recv8 == ack7

        await ws7.incoming.put(None)
        await ws8.incoming.put(None)
        await asyncio.gather(t7, t8)
    finally:
        app.dependency_overrides.pop(get_chat_pair_checker, None)
