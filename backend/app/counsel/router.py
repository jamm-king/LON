"""상담 세션과 SSE 턴 API."""

from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException

from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from app.auth import get_current_user
from app.models import User

from .schemas import SessionIn, SessionOut, TurnIn
from .service import create_session, resolve_turn, stream_turn
from .store import CounselError


def counsel_error(status_code: int, code: str) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None
    return JSONResponse(
        status_code=status_code,
        content={"code": code, "trace_id": str(uuid4())},
        headers=headers,
    )


class CounselRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except CounselError as exc:
                return counsel_error(exc.status, exc.code)
            except (RedisError, SQLAlchemyError, OSError):
                return counsel_error(503, "COUNSEL_UNAVAILABLE")
            except RequestValidationError:
                return counsel_error(422, "INVALID_INPUT")
            except HTTPException as exc:
                # The existing HTTPBearer dependency returns 403 for missing credentials.
                if exc.status_code in (401, 403):
                    return counsel_error(401, "UNAUTHENTICATED")
                raise

        return handle


router = APIRouter(prefix="/v1", tags=["counsel"], route_class=CounselRoute)


@router.post("/sessions", status_code=201, response_model=SessionOut)
async def post_session(
    body: SessionIn, user: User = Depends(get_current_user)
) -> SessionOut | Response:
    session = await create_session(user.id, body.persona_id, body.analysis_id)
    return SessionOut(id=session.id)


@router.post(
    "/sessions/{id}/turns",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def post_turn(
    id: str, body: TurnIn, user: User = Depends(get_current_user)
) -> Response:
    turn = await resolve_turn(user.id, id, body.text, body.turn_id)
    return StreamingResponse(stream_turn(body.turn_id, turn), media_type="text/event-stream")
