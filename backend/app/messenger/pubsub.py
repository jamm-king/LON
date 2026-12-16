"""방별 실시간 메시지 전파를 위한 Redis Pub/Sub 추상화."""
import json
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any, Protocol
from uuid import UUID

from redis.asyncio import Redis

ROOM_CHANNEL_PREFIX = "messenger:room:"


class RoomPubSub(Protocol):
    async def publish(
        self,
        room_id: UUID,
        payload: dict[str, Any],
        *,
        origin_conn_id: str,
    ) -> None: ...

    def subscribe(
        self,
        room_id: UUID,
        *,
        conn_id: str,
    ) -> AbstractAsyncContextManager[AsyncIterator[dict[str, Any]]]: ...


class RedisRoomPubSub:
    """Redis Pub/Sub 기반 방 브로드캐스트."""

    def __init__(self, redis_client: Redis) -> None:
        self.redis = redis_client

    @staticmethod
    def _channel(room_id: UUID) -> str:
        return f"{ROOM_CHANNEL_PREFIX}{room_id}"

    async def publish(
        self,
        room_id: UUID,
        payload: dict[str, Any],
        *,
        origin_conn_id: str,
    ) -> None:
        raw = json.dumps({"origin": origin_conn_id, "payload": payload})
        await self.redis.publish(self._channel(room_id), raw)

    @asynccontextmanager
    async def subscribe(
        self,
        room_id: UUID,
        *,
        conn_id: str,
    ) -> AsyncIterator[AsyncIterator[dict[str, Any]]]:
        channel = self._channel(room_id)
        pubsub = self.redis.pubsub()
        await pubsub.subscribe(channel)

        async def _iter_messages() -> AsyncIterator[dict[str, Any]]:
            async for event in pubsub.listen():
                if event.get("type") != "message":
                    continue
                envelope = json.loads(event["data"])
                if envelope.get("origin") == conn_id:
                    continue
                yield envelope["payload"]

        try:
            yield _iter_messages()
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()
