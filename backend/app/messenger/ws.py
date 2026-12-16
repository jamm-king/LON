"""WebSocket 채팅방 연결·송수신·재전송·권한 종료 처리."""
import asyncio
import contextlib
import json
import logging
import time
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Any
from uuid import UUID, uuid4

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from .exceptions import (
    ChatNotAllowedError,
    InvalidInputError,
    MessageConflictError,
    RoomNotFoundError,
)
from .pubsub import RoomPubSub
from .schemas import WsErrorOut, WsMessageOut, WsSendIn
from .service import MessengerService
from .ws_auth import WsAuthenticator

WS_CLOSE_UNAUTHENTICATED = 4401
WS_CLOSE_FORBIDDEN = 4403

logger = logging.getLogger("app.messenger")

ServiceFactory = Callable[[], AbstractAsyncContextManager[MessengerService]]


def _is_expired(exp: float | None) -> bool:
    return exp is not None and time.time() >= exp


def _make_error_frame(
    code: str,
    trace_id: str,
    *,
    request_id: str | None = None,
    client_message_id: str | None = None,
) -> dict[str, Any]:
    return WsErrorOut(
        code=code,
        trace_id=trace_id,
        request_id=request_id,
        client_message_id=client_message_id,
    ).to_frame()


async def handle_room_websocket(
    websocket: WebSocket,
    room_id: UUID,
    *,
    authenticate: WsAuthenticator,
    service_factory: ServiceFactory,
    pubsub: RoomPubSub,
) -> None:
    auth = await authenticate(websocket)
    if auth is None or _is_expired(auth.exp):
        trace_id = str(uuid4())
        await websocket.accept()
        await websocket.close(code=WS_CLOSE_UNAUTHENTICATED, reason="UNAUTHENTICATED")
        logger.info("trace_id=%s module=messenger code=UNAUTHENTICATED", trace_id)
        return

    try:
        async with service_factory() as service:
            await service.verify_room_access(auth.user.id, room_id)
    except (RoomNotFoundError, ChatNotAllowedError):
        trace_id = str(uuid4())
        await websocket.accept()
        await websocket.close(code=WS_CLOSE_FORBIDDEN, reason="FORBIDDEN")
        logger.info("trace_id=%s module=messenger code=FORBIDDEN", trace_id)
        return

    await websocket.accept()
    conn_id = str(uuid4())
    send_lock = asyncio.Lock()
    closed_by_server = asyncio.Event()

    async def safe_send(data: dict[str, Any]) -> None:
        async with send_lock:
            if closed_by_server.is_set():
                return
            await websocket.send_json(data)

    async def close_once(code: int, reason: str) -> None:
        if closed_by_server.is_set():
            return
        closed_by_server.set()
        async with send_lock:
            with contextlib.suppress(WebSocketDisconnect, RuntimeError):
                await websocket.close(code=code, reason=reason)

    async with pubsub.subscribe(room_id, conn_id=conn_id) as stream:
        async def _forward_pubsub() -> None:
            try:
                async for payload in stream:
                    if closed_by_server.is_set():
                        return
                    if _is_expired(auth.exp):
                        await close_once(WS_CLOSE_UNAUTHENTICATED, "UNAUTHENTICATED")
                        return
                    try:
                        async with service_factory() as service:
                            await service.verify_room_access(auth.user.id, room_id)
                    except (RoomNotFoundError, ChatNotAllowedError):
                        await close_once(WS_CLOSE_FORBIDDEN, "FORBIDDEN")
                        return
                    await safe_send(payload)
            except (WebSocketDisconnect, RuntimeError):
                return

        forward_task = asyncio.create_task(_forward_pubsub())
        try:
            while not closed_by_server.is_set():
                raw = await websocket.receive_text()
                if closed_by_server.is_set():
                    break
                trace_id = str(uuid4())
                if _is_expired(auth.exp):
                    await close_once(WS_CLOSE_UNAUTHENTICATED, "UNAUTHENTICATED")
                    break

                try:
                    data = json.loads(raw)
                except json.JSONDecodeError:
                    await safe_send(_make_error_frame("INVALID_INPUT", trace_id))
                    continue

                if not isinstance(data, dict):
                    await safe_send(_make_error_frame("INVALID_INPUT", trace_id))
                    continue

                msg_type = data.get("type")
                if msg_type == "send":
                    try:
                        frame = WsSendIn.model_validate(data)
                    except ValidationError:
                        await safe_send(_make_error_frame("INVALID_INPUT", trace_id))
                        continue

                    try:
                        async with service_factory() as service:
                            message, created = await service.save_message(
                                auth.user.id,
                                room_id,
                                frame.client_message_id,
                                frame.text,
                            )
                    except (RoomNotFoundError, ChatNotAllowedError):
                        await close_once(WS_CLOSE_FORBIDDEN, "FORBIDDEN")
                        break
                    except InvalidInputError:
                        await safe_send(_make_error_frame("INVALID_INPUT", trace_id))
                        continue
                    except MessageConflictError:
                        await safe_send(
                            _make_error_frame(
                                "MESSAGE_CONFLICT",
                                trace_id,
                                client_message_id=frame.client_message_id,
                            )
                        )
                        continue

                    message_frame = WsMessageOut.model_validate(message).model_dump(mode="json")
                    await safe_send(message_frame)

                    if created:
                        try:
                            await pubsub.publish(room_id, message_frame, origin_conn_id=conn_id)
                        except Exception:
                            logger.warning(
                                "trace_id=%s module=messenger code=PUBSUB_PUBLISH_FAILED",
                                trace_id,
                            )
                elif msg_type == "ai.request":
                    raw_req_id = data.get("request_id")
                    req_id = raw_req_id if isinstance(raw_req_id, str) else None
                    await safe_send(
                        _make_error_frame("AI_UNAVAILABLE", trace_id, request_id=req_id)
                    )
                else:
                    await safe_send(_make_error_frame("UNSUPPORTED_EVENT", trace_id))
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            forward_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await forward_task
