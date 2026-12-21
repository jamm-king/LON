"""C 담당 · 채팅방·메시지·WebSocket. 경로는 docs/contracts.md 기준으로 /v1 아래에 추가한다."""
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request, Response, WebSocket
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException

from app.auth import get_current_user
from app.db import SessionLocal, get_db, redis
from app.models import User

from .ai_runner import ChatAiRunner, default_run_chat_ai
from .exceptions import (
    ChatNotAllowedError,
    InvalidInputError,
    MatchNotFoundError,
    MessageConflictError,
    RoomNotFoundError,
)
from .match_access import ChatPairChecker, discovery_checker
from .pubsub import RedisRoomPubSub, RoomPubSub
from .repository import MessengerRepository, SqlAlchemyMessengerRepository
from .schemas import MessageListOut, MessageOut, RoomOpenIn, RoomOut
from .service import MessengerService
from .ws import ServiceFactory, handle_room_websocket
from .ws_auth import WsAuthenticator, authenticate_ws_connection

logger = logging.getLogger("app.messenger")

_ERROR_MAP: tuple[tuple[type[Exception], int, str], ...] = (
    (InvalidInputError, 422, "INVALID_INPUT"),
    (ChatNotAllowedError, 403, "CHAT_NOT_ALLOWED"),
    (MatchNotFoundError, 404, "MATCH_NOT_FOUND"),
    (RoomNotFoundError, 404, "ROOM_NOT_FOUND"),
    (MessageConflictError, 409, "MESSAGE_CONFLICT"),
)


def messenger_error(
    status_code: int,
    code: str,
    trace_id: str | None = None,
) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None
    return JSONResponse(
        status_code=status_code,
        content={"code": code, "trace_id": trace_id or str(uuid4())},
        headers=headers,
    )


class MessengerRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            trace_id = str(uuid4())
            started = time.perf_counter()
            status_code = 500
            result_code = "INTERNAL_ERROR"
            try:
                response = await handler(request)
                status_code = response.status_code
                result_code = "OK"
                return response
            except RequestValidationError:
                status_code, result_code = 422, "INVALID_INPUT"
                return messenger_error(status_code, result_code, trace_id)
            except HTTPException as exc:
                # HTTPBearer 는 자격 증명이 없을 때 403("Not authenticated")을 반환한다.
                if exc.status_code == 401 or (
                    exc.status_code == 403 and exc.detail == "Not authenticated"
                ):
                    status_code, result_code = 401, "UNAUTHENTICATED"
                    return messenger_error(status_code, result_code, trace_id)
                status_code = exc.status_code
                result_code = "HTTP_ERROR"
                raise
            except tuple(err for err, _, _ in _ERROR_MAP) as exc:
                for err_cls, mapped_status, mapped_code in _ERROR_MAP:
                    if isinstance(exc, err_cls):
                        status_code, result_code = mapped_status, mapped_code
                        return messenger_error(status_code, result_code, trace_id)
                raise
            finally:
                elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
                logger.info(
                    "trace_id=%s module=messenger status_code=%s code=%s elapsed_ms=%.2f",
                    trace_id,
                    status_code,
                    result_code,
                    elapsed_ms,
                )

        return handle


router = APIRouter(prefix="/v1", tags=["messenger"], route_class=MessengerRoute)


def get_messenger_repository(
    db: AsyncSession = Depends(get_db),
) -> MessengerRepository:
    return SqlAlchemyMessengerRepository(db)


def get_chat_pair_checker(db: AsyncSession = Depends(get_db)) -> ChatPairChecker:
    # 같은 요청 안의 get_db 는 한 번만 열리므로 저장소와 같은 세션을 쓴다.
    return discovery_checker(db)


def get_messenger_service(
    repo: MessengerRepository = Depends(get_messenger_repository),
    checker: ChatPairChecker = Depends(get_chat_pair_checker),
) -> MessengerService:
    return MessengerService(repo=repo, get_chat_pair=checker)


def get_room_pubsub() -> RoomPubSub:
    return RedisRoomPubSub(redis)


def get_chat_ai_runner() -> ChatAiRunner:
    return default_run_chat_ai


def get_ws_authenticator() -> WsAuthenticator:
    return authenticate_ws_connection


def get_ws_service_factory() -> ServiceFactory:
    # WebSocket 은 연결 내내 세션을 잡지 않도록 메시지마다 세션을 열고, 권한 확인도 그 세션으로 한다.
    @asynccontextmanager
    async def _factory() -> AsyncIterator[MessengerService]:
        async with SessionLocal() as session:
            yield MessengerService(
                repo=SqlAlchemyMessengerRepository(session),
                get_chat_pair=discovery_checker(session),
            )

    return _factory


@router.post(
    "/rooms",
    response_model=RoomOut,
    responses={200: {"model": RoomOut}, 201: {"model": RoomOut}},
)
async def open_room(
    body: RoomOpenIn,
    response: Response,
    user: User = Depends(get_current_user),
    service: MessengerService = Depends(get_messenger_service),
) -> RoomOut:
    room, created = await service.open_room(user.id, body.match_id)
    response.status_code = 201 if created else 200
    return RoomOut(id=room.id)


@router.get("/rooms/{id}/messages", response_model=MessageListOut)
async def list_room_messages(
    id: UUID,
    after: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    service: MessengerService = Depends(get_messenger_service),
) -> MessageListOut:
    items, has_more = await service.get_room_messages(user.id, id, after=after)
    return MessageListOut(
        items=[MessageOut.model_validate(item) for item in items],
        has_more=has_more,
    )


@router.websocket("/rooms/{id}/ws")
async def room_websocket(
    websocket: WebSocket,
    id: UUID,
    authenticate: WsAuthenticator = Depends(get_ws_authenticator),
    service_factory: ServiceFactory = Depends(get_ws_service_factory),
    pubsub: RoomPubSub = Depends(get_room_pubsub),
    ai_runner: ChatAiRunner = Depends(get_chat_ai_runner),
) -> None:
    await handle_room_websocket(
        websocket,
        id,
        authenticate=authenticate,
        service_factory=service_factory,
        pubsub=pubsub,
        ai_runner=ai_runner,
    )
