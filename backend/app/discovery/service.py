"""W1D 모의 추천·매칭. 함수 이름과 반환 형식은 실제 구현에서도 유지한다."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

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


async def search_cards(kind: CardKind, keyword: str, provider: Provider = demo_provider) -> list[Card]:
    """결과가 없으면 빈 목록, 실패나 시간 초과면 ProviderUnavailable."""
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
ALLOWED_MATCH_ID = UUID("11111111-1111-4111-8111-111111111111")
FORBIDDEN_MATCH_ID = UUID("22222222-2222-4222-8222-222222222222")
SECOND_ALLOWED_MATCH_ID = UUID("33333333-3333-4333-8333-333333333333")  # 서로 다른 두 방 시험용

# shortcut: 매칭을 메모리 고정값으로 둔다. matches 테이블 마이그레이션이 머지되면 DB 조회로 바꾼다.
DEMO_MATCHES = (
    DemoMatch(id=ALLOWED_MATCH_ID, user_a=7, user_b=8, can_chat=True),
    DemoMatch(id=FORBIDDEN_MATCH_ID, user_a=7, user_b=8, can_chat=False),
    DemoMatch(id=SECOND_ALLOWED_MATCH_ID, user_a=7, user_b=8, can_chat=True),
)
DEMO_NICKNAMES = {7: "테스터7", 8: "테스터8", 9: "테스터9"}


async def list_matches(actor_id: int) -> list[MatchItem]:
    items = []
    for match in DEMO_MATCHES:
        if actor_id not in (match.user_a, match.user_b):
            continue
        partner = match.user_b if actor_id == match.user_a else match.user_a
        items.append(MatchItem(id=match.id, nickname=DEMO_NICKNAMES[partner], can_chat=match.can_chat))
    return items


async def get_chat_pair(actor_id: int, match_id: UUID) -> tuple[int, int]:
    """C 공개 함수. actor 가 참여자이고 can_chat 이 참이면 (user_a, user_b).

    없는 매칭·비참여자는 MatchNotFound, 대화 불허는 ChatNotAllowed.
    비참여자에게 매칭 존재 여부를 알리지 않으려고 두 경우를 같은 예외로 묶는다.
    """
    match = next((m for m in DEMO_MATCHES if m.id == match_id), None)
    if match is None or actor_id not in (match.user_a, match.user_b):
        raise MatchNotFound
    if not match.can_chat:
        raise ChatNotAllowed
    return match.user_a, match.user_b
