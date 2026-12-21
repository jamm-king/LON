"""D 담당 · 매칭·추천. 경로는 docs/contracts.md 기준으로 /v1 아래에 추가한다."""

from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException

from app.auth import get_current_user
from app.db import get_db
from app.models import User

from . import service
from .schemas import MatchesOut, RecommendationIn, RecommendationOut


def discovery_error(status_code: int, code: str) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None
    return JSONResponse(status_code=status_code, content={"code": code, "trace_id": str(uuid4())}, headers=headers)


class DiscoveryRoute(APIRoute):
    """신규 오류를 {code, trace_id} 형식으로 맞춘다 (counsel 라우터와 같은 방식)."""

    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError:
                return discovery_error(422, "INVALID_INPUT")
            except HTTPException as exc:
                # 기존 HTTPBearer 는 토큰이 없으면 403 을 낸다.
                if exc.status_code in (401, 403):
                    return discovery_error(401, "UNAUTHENTICATED")
                raise

        return handle


router = APIRouter(prefix="/v1", tags=["discovery"], route_class=DiscoveryRoute)


@router.post("/recommendations", response_model=RecommendationOut, dependencies=[Depends(get_current_user)])
async def post_recommendations(body: RecommendationIn):
    try:
        cards = await service.search_cards(body.kind, body.keyword)
    except service.ProviderUnavailable:
        return discovery_error(503, "RECOMMENDATION_UNAVAILABLE")
    return RecommendationOut(cards=cards)


@router.get("/matches", response_model=MatchesOut)
async def get_matches(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return MatchesOut(items=await service.list_matches(db, user.id))
