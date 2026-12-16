"""W1A 합성 상담 턴 API."""

from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException

from app.auth import get_current_user

from .schemas import TurnIn
from .service import DEMO_SESSION_ID, DEMO_TURNS, stream_turn


def counsel_error(status_code: int, code: str) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None
    return JSONResponse(
        status_code=status_code,
        content={"code": code, "trace_id": str(uuid4())},
        headers=headers,
    )


class DemoTurnRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError:
                return counsel_error(422, "INVALID_INPUT")
            except HTTPException as exc:
                # The existing HTTPBearer dependency returns 403 for missing credentials.
                if exc.status_code in (401, 403):
                    return counsel_error(401, "UNAUTHENTICATED")
                raise

        return handle


router = APIRouter(prefix="/v1", tags=["counsel"], route_class=DemoTurnRoute)


@router.post(
    "/sessions/{id}/turns",
    dependencies=[Depends(get_current_user)],
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def post_turn(id: str, body: TurnIn) -> Response:
    if id != DEMO_SESSION_ID:
        return counsel_error(404, "SESSION_NOT_FOUND")

    turn = DEMO_TURNS.get(body.text)
    if turn is None:
        return counsel_error(422, "INVALID_INPUT")

    return StreamingResponse(stream_turn(body.turn_id, turn), media_type="text/event-stream")
