"""D 추천·매칭 업무 규칙. 매칭은 matches 테이블, 추천은 공급자(합성 또는 외부 검색)를 쓴다."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import case, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import SessionLocal
from app.models import User

from . import providers, settings
from .models import Match
from .schemas import Card, CardKind, MatchItem

# NF-05: 추천 공급자가 응답하지 않으면 3초 안에 대기를 끝낸다.
PROVIDER_TIMEOUT_SECONDS = 3.0

Provider = Callable[[CardKind, str], Awaitable[list[Card]]]


class ProviderUnavailable(Exception):
    """외부 검색 실패 또는 시간 초과. 라우터가 503 으로 바꾼다."""


class MatchNotFound(Exception):
    """매칭이 없거나 actor 가 참여자가 아니다. C 는 404 로 처리한다."""


class ChatNotAllowed(Exception):
    """참여자지만 can_chat 이 거짓이다. C 는 403 으로 처리한다."""


DEMO_CARDS: dict[str, list[Card]] = {
    "성수동 디저트": [
        Card(
            kind="place",
            title="오후의 정원",
            subtitle="성수동 · 디저트 카페",
            description="햇살이 드는 창가에서 케이크를 나눠 먹으며 여유롭게 대화하기 좋은 곳이에요.",
            url="https://example.org/place/1",
            lat=37.5446,
            lng=127.0559,
        ),
    ],
    "화해 꽃다발": [
        Card(
            kind="gift",
            title="봄빛 미니 꽃다발",
            subtitle="꽃 · 미니 꽃다발",
            description="연분홍 튤립과 크림색 라넌큘러스를 한 손에 쏙 들어오는 크기로 묶었어요.",
            url="https://example.org/gift/1",
        ),
    ],
}

# 시연·시험용 키워드. 실제 공급자에서는 쓰지 않는다.
DEMO_SLOW_KEYWORD = "지연 시연"
DEMO_FAIL_KEYWORD = "장애 시연"


async def demo_provider(kind: CardKind, keyword: str) -> list[Card]:
    if keyword == DEMO_SLOW_KEYWORD:
        await asyncio.sleep(10)
    if keyword == DEMO_FAIL_KEYWORD:
        raise ConnectionError("합성 공급자 장애")
    return [card for card in DEMO_CARDS.get(keyword, []) if card.kind == kind]


async def default_provider(kind: CardKind, keyword: str) -> list[Card]:
    """DISCOVERY_PROVIDER=live 이고 해당 종류의 키가 있으면 외부 검색, 아니면 합성 결과."""
    if settings.PROVIDER == "live" and providers.live_configured(kind):
        return await providers.live_provider(kind, keyword)
    return await demo_provider(kind, keyword)


async def search_cards(kind: CardKind, keyword: str, provider: Provider | None = None) -> list[Card]:
    """결과가 없으면 빈 목록, 실패나 시간 초과면 ProviderUnavailable."""
    provider = provider or default_provider
    try:
        async with asyncio.timeout(PROVIDER_TIMEOUT_SECONDS):
            return await provider(kind, keyword)
    except Exception as exc:  # TimeoutError 포함
        raise ProviderUnavailable from exc


@dataclass(frozen=True)
class DemoMatch:
    id: UUID
    user_a: int  # 작은 사용자 ID (docs/table-specification.md matches)
    user_b: int
    can_chat: bool


# docs/verification.md: 참가자 7·8, 비참여자 9. ID 는 C 의 messenger/match_access.py 고정 매칭과 같다.
# scripts/seed_test_matches.py 가 이 값을 matches 에 넣는다.
ALLOWED_MATCH_ID = UUID("11111111-1111-4111-8111-111111111111")
FORBIDDEN_MATCH_ID = UUID("22222222-2222-4222-8222-222222222222")
SECOND_ALLOWED_MATCH_ID = UUID("33333333-3333-4333-8333-333333333333")  # 서로 다른 두 방 시험용
DEMO_MATCHES = (
    DemoMatch(id=ALLOWED_MATCH_ID, user_a=7, user_b=8, can_chat=True),
    DemoMatch(id=FORBIDDEN_MATCH_ID, user_a=7, user_b=8, can_chat=False),
    DemoMatch(id=SECOND_ALLOWED_MATCH_ID, user_a=7, user_b=8, can_chat=True),
)


async def list_matches(db: AsyncSession, actor_id: int) -> list[MatchItem]:
    """actor 가 참여한 매칭을 최신순으로. nickname 은 상대방 것이다."""
    partner_id = case((Match.user_a == actor_id, Match.user_b), else_=Match.user_a)
    rows = await db.execute(
        select(Match.id, User.nickname, Match.can_chat)
        .join(User, User.id == partner_id)
        .where(or_(Match.user_a == actor_id, Match.user_b == actor_id))
        .order_by(Match.created_at.desc(), Match.id)
    )
    return [MatchItem(id=row.id, nickname=row.nickname, can_chat=row.can_chat) for row in rows]


async def get_chat_pair(actor_id: int, match_id: UUID, db: AsyncSession | None = None) -> tuple[int, int]:
    """C 공개 함수. actor 가 참여자이고 can_chat 이 참이면 (user_a, user_b).

    없는 매칭·비참여자는 MatchNotFound, 대화 불허는 ChatNotAllowed.
    비참여자에게 매칭 존재 여부를 알리지 않으려고 두 경우를 같은 예외로 묶는다.
    C 는 세션 없이 (actor_id, match_id) 로 부르므로 db 를 생략하면 자체 세션을 연다.
    """
    if db is None:
        async with SessionLocal() as own:
            return await get_chat_pair(actor_id, match_id, own)
    match = await db.get(Match, match_id)
    if match is None or actor_id not in (match.user_a, match.user_b):
        raise MatchNotFound
    if not match.can_chat:
        raise ChatNotAllowed
    return match.user_a, match.user_b
