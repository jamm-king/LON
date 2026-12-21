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

from .ai_runner import ChatAiRunner, default_run_chat_ai
from .exceptions import (
    AiUnavailableError,
    ChatNotAllowedError,
    InvalidInputError,
    MessageConflictError,
    RoomNotFoundError,
)
from .pubsub import RoomPubSub
from .schemas import WsAiRequestIn, WsAiResultOut, WsErrorOut, WsMessageOut, WsSendIn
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
    ai_runner: ChatAiRunner = default_run_chat_ai,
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
        ai_tasks: set[asyncio.Task[None]] = set()

        async def _process_ai_request(frame: WsAiRequestIn, req_trace_id: str) -> None:
            try:
                async with service_factory() as service:
                    messages = await service.get_messages_for_ai(
                        auth.user.id,
                        room_id,
                        frame.seqs,
                    )
            except (RoomNotFoundError, ChatNotAllowedError):
                await close_once(WS_CLOSE_FORBIDDEN, "FORBIDDEN")
                return
            except InvalidInputError:
                await safe_send(
                    _make_error_frame("INVALID_INPUT", req_trace_id, request_id=frame.request_id)
                )
                return

            try:
                text = await ai_runner(auth.user.id, frame.mode, messages)
            except InvalidInputError:
                await safe_send(
                    _make_error_frame("INVALID_INPUT", req_trace_id, request_id=frame.request_id)
                )
                return
            except AiUnavailableError:
                logger.warning(
                    "trace_id=%s module=messenger code=AI_UNAVAILABLE",
                    req_trace_id,
                )
                await safe_send(
                    _make_error_frame("AI_UNAVAILABLE", req_trace_id, request_id=frame.request_id)
                )
                return
            except Exception:
                logger.warning(
                    "trace_id=%s module=messenger code=AI_UNAVAILABLE",
                    req_trace_id,
                )
                await safe_send(
                    _make_error_frame("AI_UNAVAILABLE", req_trace_id, request_id=frame.request_id)
                )
                return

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

            result_frame = WsAiResultOut(
                request_id=frame.request_id,
                room_id=room_id,
                text=text,
            ).model_dump(mode="json")
            await safe_send(result_frame)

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
                    req_id = (
                        raw_req_id
                        if isinstance(raw_req_id, str) and raw_req_id.strip()
                        else None
                    )
                    try:
                        ai_frame = WsAiRequestIn.model_validate(data)
                    except ValidationError:
                        await safe_send(
                            _make_error_frame("INVALID_INPUT", trace_id, request_id=req_id)
                        )
                        continue
                    if not ai_frame.request_id.strip():
                        await safe_send(
                            _make_error_frame("INVALID_INPUT", trace_id, request_id=req_id)
                        )
                        continue
                    if not ai_frame.confirmed:
                        await safe_send(
                            _make_error_frame(
                                "CONFIRMATION_REQUIRED",
                                trace_id,
                                request_id=ai_frame.request_id,
                            )
                        )
                        continue

                    task = asyncio.create_task(_process_ai_request(ai_frame, trace_id))
                    ai_tasks.add(task)
                    task.add_done_callback(ai_tasks.discard)
                else:
                    await safe_send(_make_error_frame("UNSUPPORTED_EVENT", trace_id))
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            pending_tasks = [forward_task, *ai_tasks]
            for task in pending_tasks:
                task.cancel()
            for task in pending_tasks:
                with contextlib.suppress(asyncio.CancelledError):
                    await task
